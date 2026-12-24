# GCP Cloud Storage / PubSub 通道（R-C2X-122）
语言/运行时：Python 3.11+（单文件 `gcs_pubsub_channel.py`；`--selftest` 仅标准库内存桩，`--run` 需 `google-cloud-storage` 与 `google-cloud-pubsub` 2.x） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；默认凭据与端点只指向本机回环模拟器或隔离测试项目） ｜ 依赖与版本：Python 3.11+ 标准库（`hashlib`、`base64`、`json`、`re`、`os`、`tempfile` 等）；`google-cloud-storage` 2.x（≥2.18，`list_blobs(start_offset=...)` 与 `Blob.open("wb", ...)`）、`google-cloud-pubsub` 2.x（≥2.21，`pull`/`acknowledge`/`modify_ack_deadline`/`get_subscription`）与随 SDK 安装的 `google-auth`（Apache-2.0；`python3 -m pip install "google-cloud-storage>=2.18,<3" "google-cloud-pubsub>=2.21,<3"`，离线 wheel 安装前核对 PyPI 公布的 SHA-256；`--selftest` 不导入这些包） ｜ 前提与权限：仅已授权隔离靶场或 GCP 测试项目与计费账号；私有 GCS 桶 `<BUCKET>`、前缀 `<PREFIX>/`；Pub/Sub 主题 `<TOPIC>` 与订阅 `<SUBSCRIPTION>` 配置死信策略指向 `<DLQ_TOPIC>` 与保留期；仅用附加服务账号或 Workload Identity 的 ADC，禁用长期 JSON 密钥；IAM 只授桶级 `roles/storage.objectViewer` 与 `roles/storage.objectCreator`（或仅含 `storage.objects.get`、`list`、`create` 的自定义角色）、订阅级 `roles/pubsub.subscriber`；不授 `storage.admin`、`pubsub.publisher`、项目 Editor ｜ 动作：附加服务账号或 Workload Identity 取 ADC 凭据 → `storage.Client().list_blobs(<BUCKET>, prefix="<PREFIX>/in/", start_offset=<LAST_NAME>)` 得对象与 `etag`/`generation` → `blob.download_as_bytes(if_etag_match=<ETAG>)` 并校验 `md5_hash` 或 `crc32c` → 受限执行 → `blob.upload_from_string(data, content_type="application/json", if_generation_match=0)` 写 `<PREFIX>/out/<TASK_ID>`（大结果用 `blob.open("wb", ...)` 流式分块）→ Pub/Sub 订阅 `<SUBSCRIPTION>` 用 `pull(max_messages=10, timeout=<PULL_TIMEOUT>)` 收唤醒（代码同时说明 `subscribe` 回调形态）→ 结果对象与状态落盘后再 `acknowledge`，长任务 `modify_ack_deadline`，`delivery_attempt` 超限留待死信主题 `<DLQ_TOPIC>`；GCS 用 `generation`/ETag 去重，Pub/Sub 用 `message_id` 幂等 ｜ 占位符：`<PROJECT_ID>`、`<BUCKET>`、`<PREFIX>`、`<TOPIC>`、`<SUBSCRIPTION>`、`<DLQ_TOPIC>`、`<PULL_TIMEOUT>`、`<STATE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-122 的单文件 Python 实现，源文件保存为 `gcs_pubsub_channel.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码演示 GCP 上的双载体控制通道：**GCS 对象承载任务与结果**（`<PREFIX>/in/<TASK_ID>`、`<PREFIX>/out/<TASK_ID>`），**Pub/Sub 订阅承载唤醒**（消息体只带任务 ID 与对象键）。链路为「ADC 取凭据 → `list_blobs` 按前缀与 `start_offset` 列收件箱 → `download_as_bytes(if_etag_match=...)` 条件下载并核对 `md5_hash`/`crc32c` → 受限执行 `ping`/`echo`/`slow` → `upload_from_string(..., if_generation_match=0)` 条件创建结果对象（大结果走 `Blob.open("wb")` 流式分块）→ 保存本地状态 → `acknowledge`」，并保留重投、`modify_ack_deadline` 续期与死信告警三条恢复路径，便于在 Cloud Audit Logs、GCS 访问日志、Pub/Sub 指标与 VPC 流日志中逐项核对观测特征。仓库中另有同构的 [AWS S3 对象轮询 + SQS 队列通道](S3对象与SQS队列通道.md)、[Azure Blob 与 Queue 通道](AzureBlob与Queue通道.md) 与 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）。

边界与安全约束：

- **默认只触达本机回环或隔离测试项目。** 不写真实项目域名、公网 IP、桶名、服务账号邮箱、令牌或密钥。离线验证可用 GCP 官方模拟器指向回环：设置 `STORAGE_EMULATOR_HOST=http://127.0.0.1:4443` 与 `PUBSUB_EMULATOR_HOST=127.0.0.1:8681`（两个同时指向回环时程序才使用匿名凭据；仅设其一时另一组件仍走 ADC）。程序在启动时校验这两个环境变量，只允许 `127.0.0.1`、`localhost`、`::1`，否则按 `E_ARG` 退出 1。
- **凭据只在运行时与内存。** `--run` 使用 `google.auth.default()` 的 ADC（附加服务账号或 Workload Identity 联邦凭据）；发现 `GOOGLE_APPLICATION_CREDENTIALS` 已设置或 ADC 类型为 `google.oauth2.service_account` 的 JSON 密钥时直接按 `E_VERIFY` 退出 3，不接受任何长期 JSON 密钥参数或配置字段。日志不打印访问令牌、服务账号邮箱与请求头，凭据类型只记类名。
- **不执行系统命令。** 程序只解析任务对象 JSON，仅支持 `ping`（返回 `pong`）、`echo`（回显不超过 8192 字符的文本）、`slow`（分片等待 1–120 秒，用于演示 `modify_ack_deadline`）；不支持 shell、`subprocess`、`eval` 或任意命令。非法任务写入 `rc=1/3` 的拒绝结果对象后确认消息，避免毒丸阻塞订阅；完整性校验失败时不执行、不写结果、不确认消息。
- **结果与状态先落盘，再确认消息。** 结果对象写入 `<PREFIX>/out/<TASK_ID>` 且状态文件原子保存成功后，才调用 `acknowledge`。写结果失败、状态保存失败或执行期间异常都保留消息不确认，等 `ack_deadline` 到期重投；代价是 **at-least-once**，重复执行由 `message_id`、`processed`（ETag/generation）与 `if_generation_match=0` 三重去重收敛。
- **死信由订阅策略搬运。** IAM 只授订阅级 `roles/pubsub.subscriber`，不授 `pubsub.publisher`，因此程序不会向 `<DLQ_TOPIC>` 发布消息。死信由订阅的 `dead_letter_policy`（`dead_letter_topic=<DLQ_TOPIC>`、`max_delivery_attempts=5`）负责；程序在 `delivery_attempt` 达到阈值或超限时输出 `dlq.alert` 并保留消息不确认。
- **专有协议边界。** 本卡不采用自研 [D03](../协议与帧格式约定.md) 信封或 [D04](../server/API契约.md) 的 `/register`、`/poll`、`/result` 接口；下行与上行由 GCS 对象与 Pub/Sub 消息自身承载，配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。
- **证据状态为 `文档核对`。** 本文按 GCS/Pub/Sub Python 客户端 2.x 的公开 API 语义、IAM 最小权限与 D02 约定静态编写；未连接 GCP 测试项目、未启动模拟器，未采集云端审计日志与指标，因此不写成 `靶场实测`。`校验：` 给出纯标准库离线自检命令与预期结果。

### 调用链关键约定与易错点

1. **凭据来源与最小权限。** ADC 在 GCE/GKE 上分别由附加服务账号（元数据服务器）或 Workload Identity 联邦（`external_account`）提供，统一通过 `google.auth.default(scopes=ADC_SCOPES)` 取得；`GoogleCloudPort.connect()` 核对 `GOOGLE_APPLICATION_CREDENTIALS` 未设置且返回凭据不是 `google.oauth2.service_account` 文件凭据，否则退出 3（`E_VERIFY`）。IAM 只授桶级 `roles/storage.objectViewer`（含 `storage.objects.list`/`get`）与 `roles/storage.objectCreator`（含 `storage.objects.create`）、订阅级 `roles/pubsub.subscriber`（含 `pubsub.subscriptions.consume`、`get`、`pubsub.snapshots.seek`）；不授 `storage.admin`、`pubsub.publisher`、项目 Editor。OAuth scope `devstorage.read_write` 与 `pubsub` 较宽，但真正生效的权限边界由 IAM 角色决定；需要更细粒度时可改用只含 `storage.objects.get`/`list`/`create` 的自定义角色与仅 `pubsub.subscriptions.consume`+`get` 的自定义订阅角色。预检用 `get_subscription` 只读核对死信配置，若最小角色缺 `pubsub.subscriptions.get` 则记 `sub.preflight_denied` 并按默认 5 次阈值继续。
2. **`list_blobs` 的前缀、`start_offset` 与分页。** `storage.Client().list_blobs(<BUCKET>, prefix="<PREFIX>/in/", start_offset=<LAST_NAME>, max_results=100)` 返回按名称字典序排列的对象，`start_offset` 为**下界且包含边界**；本卡把状态中的 `last_name` 设为「最近一次处理的对象名」，下一轮会重新列出该对象并靠 `state.task_matches`（ETag 与 generation 均一致）跳过，避免边界计算错误导致漏对象。`list_inbox` 每次取 100 个以内，一轮结束后由外层循环再拉；空收件箱与空唤醒时短退避 1 秒避免忙等。对象名必须是 `<PREFIX>/in/<16 位小写十六进制>`，其他名字记 `inbox.skipped` 并推进游标，不下载也不删除。
3. **条件下载与 ETag/generation。** `download_inbox` 对列出的 `etag` 发 `blob.download_as_bytes(if_etag_match=<ETAG>)`（`etag` 按 SDK 返回值原样传回，不自行去引号）；对象在列出与下载之间被覆盖时服务端返回 HTTP 412，适配器转成 `PreconditionFailed`，记录 `task.not_modified` 并跳过本轮，等到下一次唤醒或下一轮扫描处理新版本。下载后还比对 `blob.generation` 与列出时的 `generation`，不一致同样按 412 处理；`etag` 为空时退化为 `if_generation_match=generation`。右键权限模型下本程序不调用 `delete`/`update`，对象生命周期由测试方用带 `storage.admin` 的管理账号或桶规则清理。
4. **两层完整性校验：`md5_hash` 或 `crc32c`。** GCS 对象元数据里 `md5_hash` 是 MD5 摘要的 Base64（16 字节），`crc32c` 是 CRC32C（Castagnoli，多项式 `0x1EDC6F41`，反射实现 `0x82F63B78`）的大端 4 字节 Base64；复合对象通常没有 `md5_hash`。`verify_object_digest` 优先核对 `md5_hash`，缺失时核对 `crc32c`，两者都没有视为无法证明完整性并拒绝。较验用 `hmac.compare_digest` 做常量时间比较；不匹配时记 `task.verify_failed`（`rc=3`，`E_VERIFY`），**不执行、不写结果、不确认唤醒消息**，收件箱扫描则推进游标以防毒丸阻塞后续对象，对应唤醒消息会在重投到死信前持续失败。
5. **任务对象格式与受限执行。** `<PREFIX>/in/<TASK_ID>` 正文为 UTF-8 JSON 对象：`{"v":1,"task_id":"<TASK_ID>","command":"ping"}`、`{"v":1,"task_id":"<TASK_ID>","command":"echo","text":"..."}` 或 `{"v":1,"task_id":"<TASK_ID>","command":"slow","seconds":45}`；`task_id` 必须与对象键 16 位小写十六进制一致，`v` 只接受 1，`echo` 文本 ≤8192 字符，`slow` 秒数为 1–120 的整数（布尔值拒绝）。解析失败按 D02 分类生成拒绝结果（语法/版本/类型 → `rc=3` 与 `E_JSON`/`E_VERSION`/`E_TYPE`；参数越界 → `rc=1` 与 `E_ARG`；任务 ID 不符 → `rc=3` 与 `E_VERIFY`），写入结果对象并确认消息。
6. **结果对象的条件创建与大结果流式上传。** 结果写到 `<PREFIX>/out/<TASK_ID>`，正文为 `{"v":1,"type":"result","task_id":...,"rc":...,"err":...,"data":...,"ts":...}`，`content_type="application/json"`。编码后长度 ≤128 KiB 时用 `blob.upload_from_string(data, content_type="application/json", if_generation_match=0)` 单次写入；超过 128 KiB 时用 `blob.open("wb", chunk_size=65536, ignore_flush=True, content_type="application/json", if_generation_match=0)` 以 64 KiB 分块流式写入（resumable upload，`chunk_size` 为 256 KiB 倍数时效率更高，这里取 64 KiB 仅为教学可读）。`if_generation_match=0` 表示「仅在对象不存在时创建」，已存在时服务端返回 412，适配器转成 `PreconditionFailed`，按「结果已落盘」处理并继续确认，**不覆盖已有结果**。执行前还会用 `bucket.get_blob(name)`（`storage.objects.get`）检查结果是否已存在，存在则记 `task.dedup` 跳过执行。
7. **Pub/Sub 唤醒：`pull` 与 `subscribe` 两种形态。** 本卡主循环用同步 `subscriber.pull(request={"subscription": "projects/<PROJECT_ID>/subscriptions/<SUBSCRIPTION>", "max_messages": 10}, timeout=<PULL_TIMEOUT>)`，`<PULL_TIMEOUT>` 允许 1–60 秒；返回 `received_messages[].ack_id` 与 `message`（`message_id`、`data`、`attributes`、`delivery_attempt`）。`DeadlineExceeded` 视为本轮无消息而非致命错误。另一种写法是异步 `subscriber.subscribe(callback=..., flow_control=..., await_ready=True)`：回调里执行耗时逻辑时必须先调用 `message.modify_ack_deadline(60)` 续期，成功提交后调用 `message.ack()`，退出时 `future.cancel()` 并等待清理；流式连接的重连、流控（`max_messages`/`max_bytes`）由客户端库处理，教学上更贴近生产但难以在同步日志里逐步断言，故卡内实现 `pull`，`subscribe` 的字段与顺序等价关系在检测观测里说明。消息体 JSON 为 `{"task_id":"<16hex>","object":"<PREFIX>/in/<TASK_ID>"}`，`object` 若出现必须与 `task_id` 推导出的键一致，否则按毒丸消息记 `msg.rejected` 并确认。
8. **确认顺序、续期与死信阈值。** 单条消息的固定顺序是「幂等检查 → 定位对象 → 条件下载 → 完整性校验 → 解析 → 检查结果是否已存在 → 执行 → `upload_result` 成功 → 保存状态（`processed`/`message_ids`/游标）→ `acknowledge(ack_ids=[ack_id])`」。任一步在确认前失败都不确认：可见性超时（默认 `ack_deadline_seconds=60`，可在订阅上改）到期后消息重投，`delivery_attempt` 加一；重投先按 `message_id` 查状态，已处理则记 `msg.dedup` 直接确认，未处理但结果已存在则由 `task.dedup` 走 `result_exists` 路径。`slow` 命令超过 40 秒时，每 20 秒调用 `modify_ack_deadline(request={"subscription":..., "ack_ids":[ack_id], "ack_deadline_seconds":60})` 续期，续期失败只记 `ack.extend_failed`，最终靠幂等吸收重复执行。死信由订阅 `dead_letter_policy.max_delivery_attempts`（本卡取 5）与 `dead_letter_topic=projects/<PROJECT_ID>/topics/<DLQ_TOPIC>` 执行；程序在 `delivery_attempt >= 5` 的失败分支记 `dlq.alert`（`WARN`，`rc=2`）并保留消息不确认，`delivery_attempt > 5` 的消息不再执行也不再确认。注意 Pub/Sub 在达到最大投递次数后不再把它投给该订阅，而是转发到死信主题，所以正常只观测到第 1–5 次投递；若看到 6 次以上，先核对订阅死信策略是否生效。
9. **`message_id` 幂等与状态文件。** `<STATE_FILE>` 保存 `last_name`（收件箱游标）、`processed`（任务 ID → `etag`/`generation`，最近 512 条）与 `message_ids`（最近 512 条）；写入使用同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，POSIX 权限 `0600`。文件损坏、BOM、字段类型不符退出 3（`E_JSON`/`E_VERIFY`），不静默归零。同一 `<STATE_FILE>` 只允许一个消费者进程使用，避免互相覆盖；状态记录超过 512 条后淘汰最旧项，旧任务重投时仍可由结果对象存在性（`result_exists`）与 `if_generation_match=0` 兜底去重，但可能多一次 `get_blob` 调用。
10. **错误归类、日志脱敏与自检边界。** 适配器把云端异常按类名/状态码映射为 D02 退出码与短码：412/`FAILED_PRECONDITION` → `PreconditionFailed`；401/`Unauthenticated`/`RefreshError` → `E_AUTH`（4）；403/`PermissionDenied` → `E_PERM`（4）；404/`NotFound` → `E_NOT_FOUND`（1）；429/`ResourceExhausted`/`TooManyRequests` → `E_RATE_LIMIT`（2）；`DeadlineExceeded`/超时 → `E_TIMEOUT`（2）；`Unavailable`/连接/网络/`RetryError` → `E_NET`（2）；其余 5xx/未知 → `E_INTERNAL`（2）。权限类错误直接向上抛出使进程退出 4；单个任务的下载/上传/状态类瞬态失败只记事件、不确认消息；连续 8 轮 `pull`/`list_blobs` 失败退出 2。日志用 `register_secret` 替换已登记密文，不输出 ADC 令牌、对象正文、任务全文或带签名的请求头。`--selftest` 仅用标准库与内存 `FakeCloudPort`/`MemoryStateStore`，不读配置文件、不导入 Google SDK、不打开套接字、不读写磁盘。

## 配置、占位符与日志

占位符只列本卡用到的项。`<BUCKET>`、`<TOPIC>` 沿用 D02 第 2.8 节，`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用第 2.4 节；`<PROJECT_ID>`、`<PREFIX>`、`<SUBSCRIPTION>`、`<DLQ_TOPIC>`、`<PULL_TIMEOUT>`、`<STATE_FILE>` 按交接清单 R-C2X-122 命名，语义与其余占位符一致，按 D02 第 2.1 节同样四层优先级与小写下划线字段名在卡内声明（D02/D18 总表由维护者登记合并，本卡不改公共文件）。调用链表达式中的 `<LAST_NAME>`、`<ETAG>` 是状态与列表返回值，不是占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<PROJECT_ID>` | string，默认 `cskf-lab-project`；正则 `^[a-z][a-z0-9-]{4,28}[a-z0-9]$`（6–30 字符） | `project_id` | `CSKF_PROJECT_ID` | `--project-id` | GCP 测试项目 ID；用于订阅全路径 `projects/<PROJECT_ID>/subscriptions/<SUBSCRIPTION>`、死信主题路径核对与客户端 `project` 参数 |
| `<BUCKET>`（D02 2.8） | string，默认 `cskf-lab-bucket` | `bucket` | `CSKF_BUCKET` | `--bucket` | 私有测试 GCS 桶；3–63 字符小写 `[a-z0-9.-]`、首尾字母数字、无 `..`、非 IPv4 形式；对象键前缀 `<PREFIX>/in/` 与 `<PREFIX>/out/`；桶阻止公共访问并建议开版本控制 |
| `<PREFIX>` | string，默认 `cskf-lab`；1–128 字符 | `prefix` | `CSKF_PREFIX` | `--prefix` | 对象前缀；各段匹配 `[A-Za-z0-9._-]{1,64}` 用 `/` 分隔，禁止前导 `/`、`..`、`//`，末尾 `/` 规范化去掉 |
| `<TOPIC>`（D02 2.8） | string，默认 `cskf-lab-topic`；`^[A-Za-z0-9_-]{1,256}$` | `topic` | `CSKF_TOPIC` | `--topic` | 任务唤醒主题名；控制端（测试操作员）向该主题发布唤醒消息，本程序只消费不发布（无 `pubsub.publisher`） |
| `<SUBSCRIPTION>` | string，默认 `cskf-lab-sub`；同 `<TOPIC>` 字符集 | `subscription` | `CSKF_SUBSCRIPTION` | `--subscription` | 订阅短名，全路径 `projects/<PROJECT_ID>/subscriptions/<SUBSCRIPTION>`；须配置死信策略（`max_delivery_attempts=5` 指向 `<DLQ_TOPIC>`）与保留期（建议 ≥3600 秒） |
| `<DLQ_TOPIC>` | string，默认 `cskf-lab-dlq`；同 `<TOPIC>` 字符集，且不得等于 `<TOPIC>` | `dlq_topic` | `CSKF_DLQ_TOPIC` | `--dlq-topic` | 死信主题短名；预检核对订阅死信主题为 `projects/<PROJECT_ID>/topics/<DLQ_TOPIC>`，不一致记 `dlq.mismatch`、缺失记 `dlq.missing` |
| `<PULL_TIMEOUT>` | uint32，默认 `10`，范围 1–60 | `pull_timeout` | `CSKF_PULL_TIMEOUT` | `--pull-timeout` | `pull(timeout=<秒>)` 每次长轮询等待秒数；不允许 0，避免空轮询忙等 |
| `<STATE_FILE>` | path，默认 `./state/gcs-pubsub-state.json`；≤260 字符、不含 `..` 与 NUL | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `last_name`、`processed`（task_id → etag/generation）与 `message_ids`（各最近 512 条）；原子替换写盘，损坏退出 3 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键与 `NaN/Infinity`；`--selftest` 不读取该文件 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤阈值，低于阈值不写；空轮询、`task.dedup` 明细等高频率事件为 `DEBUG` |

本卡自有命令行开关（非占位符）：`--run`（建立真实 GCP 适配器并轮询）与 `--selftest`（纯标准库内存自检）二选一，未选或多选按 `E_ARG` 退出 1；`--max-polls <N>`（仅 `--run`，0 表示持续轮询到 Ctrl+C，正数表示最多执行 N 轮，1–100000）；`--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」。错误归类：未知参数、缺值、模式冲突、`--max-polls` 语法/范围、占位符格式/范围/URL/路径/枚举非法、CLI `pull_timeout` 非十进制、显式配置不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符或环境变量整数解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）。JSON 未知字段忽略并记一次 `WARN` 数量，不打印键名或字段值。环境变量 `STORAGE_EMULATOR_HOST`、`PUBSUB_EMULATOR_HOST` 若设置，只允许回环地址（`127.0.0.1`、`localhost`、`::1`），否则退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成测试值；不含凭据）：

```json
{
  "project_id": "cskf-lab-project",
  "bucket": "cskf-lab-bucket",
  "prefix": "cskf-lab",
  "topic": "cskf-lab-topic",
  "subscription": "cskf-lab-sub",
  "dlq_topic": "cskf-lab-dlq",
  "pull_timeout": 10,
  "state_file": "./state/gcs-pubsub-state.json",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录或本地 GCP 模拟器（`STORAGE_EMULATOR_HOST=http://127.0.0.1:4443`、`PUBSUB_EMULATOR_HOST=127.0.0.1:8681` 同时指向回环）使用；若用真实测试项目，ADC 由附加服务账号或 Workload Identity 提供，不把任何凭据或服务账号 JSON 密钥放进该文件；用完删除配置、状态文件与测试桶对象，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生 GCP API 调用；配置文件本身若误存凭据会被磁盘审计或备份看到，故本卡不允许把令牌、密钥或服务账号 JSON 放进 JSON 配置。

对象与消息格式（隔离靶场示例）：

- 输入对象键 `<PREFIX>/in/<TASK_ID>`（如 `cskf-lab/in/0f1e2d3c4b5a6978`）；内容 `{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"echo","text":"gcs-pubsub lab ok"}`；`md5_hash`/`crc32c` 由 GCS 在写入时生成，程序以 `list_blobs` 返回的元数据核对下载内容。
- Pub/Sub 唤醒消息体 `{"task_id":"0f1e2d3c4b5a6978","object":"cskf-lab/in/0f1e2d3c4b5a6978"}`；`attributes` 可省略；`delivery_attempt` 由服务端在配置死信策略后填入，客户端库暴露为消息字段（部分版本或模拟器只在 `attributes["delivery_attempt"]` 中给出，适配器两者都读）。
- 输出对象键 `<PREFIX>/out/<TASK_ID>`，内容 `{"v":1,"type":"result","task_id":"0f1e2d3c4b5a6978","rc":0,"err":"E_OK","data":"gcs-pubsub lab ok","ts":1797984000000}`；`Content-Type` 为 `application/json`，条件创建 `if_generation_match=0`。
- 订阅侧配置（在隔离测试项目中由管理员/操作员创建，本卡不写 `gcloud` 执行步骤）：主题 `<TOPIC>`；订阅 `<SUBSCRIPTION>`，`ack_deadline_seconds=60`，`message_retention_duration` 建议 3600 秒以上（Pub/Sub 最短 600 秒），`dead_letter_policy.dead_letter_topic=projects/<PROJECT_ID>/topics/<DLQ_TOPIC>`，`max_delivery_attempts=5`；可用 `gcloud pubsub subscriptions describe <SUBSCRIPTION> --project=<PROJECT_ID>` 只读核对，输出不写入日志或入库。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `gcpchan`）、`event`、`session_id`（固定 `""`）、`task_id`（16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行 ≤4 KiB。主要事件：`config.loaded`、`config.unknown_fields`、`state.load`、`adc.ready`、`adc.project_mismatch`、`sub.preflight`、`sub.preflight_denied`、`dlq.configured`、`dlq.mismatch`、`dlq.missing`、`poll.tick`、`poll.backoff`、`poll.done`、`poll.stop`、`msg.rejected`、`msg.dedup`、`msg.acked`、`ack.extended`、`ack.extend_failed`、`ack.failed`、`wake.lookup_failed`、`task.missing_object`、`task.not_modified`、`task.verify_failed`、`task.dedup`、`task.rejected`、`task.download_failed`、`task.stage_failed`、`inbox.skipped`、`inbox.list_failed`、`result.exists`、`result.uploaded`、`result.failed`、`result.persisted`、`result.exists_check_failed`、`dlq.alert`、`state.save_failed`、`selftest.ok`、`fatal`。以下为虚构时间戳与示意数值的成功/告警日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"gcpchan","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=run project_id=cskf-lab-project bucket=cskf-lab-bucket prefix=cskf-lab topic=cskf-lab-topic subscription=cskf-lab-sub dlq_topic=cskf-lab-dlq pull_timeout=10 state_file=./state/gcs-pubsub-state.json log_level=INFO"}
{"ts":"2026-12-23T08:00:00.240Z","level":"INFO","component":"gcpchan","event":"adc.ready","session_id":"","task_id":"","rc":0,"msg":"credentials ready type=compute_engine.Credentials storage_emulator=0 pubsub_emulator=0"}
{"ts":"2026-12-23T08:00:00.320Z","level":"INFO","component":"gcpchan","event":"dlq.configured","session_id":"","task_id":"","rc":0,"msg":"dead letter topic ok max_delivery_attempts=5"}
{"ts":"2026-12-23T08:00:00.900Z","level":"INFO","component":"gcpchan","event":"result.persisted","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result written task_rc=0 digest=md5 elapsed_ms=4","bytes":126,"duration_ms":4}
{"ts":"2026-12-23T08:00:00.910Z","level":"INFO","component":"gcpchan","event":"msg.acked","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"acknowledged reason=result_persisted"}
{"ts":"2026-12-23T08:00:40.500Z","level":"WARN","component":"gcpchan","event":"dlq.alert","session_id":"","task_id":"1a2b3c4d5e6f7081","rc":2,"msg":"delivery_attempt=5 reached max=5; left unacked for DLQ routing","err":"E_NET: E_VERIFY"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。示例中的字节数、耗时与时间戳均为示意值。
检测/噪声：本卡 JSONL 是进程自产记录而非 GCP 侧遥测；行内不含 ADC 访问令牌、服务账号邮箱、对象正文、完整请求 URL 或带签名的请求头。自产日志无告警不表示未被记录：Cloud Audit Logs、GCS 访问日志、Pub/Sub 指标与 VPC 流日志仍各自留有服务端记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--run` 达到 `--max-polls` 正常结束或收到 Ctrl+C（状态已保存） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选运行模式；未知参数或缺值；`--max-polls` 语法/范围非法；占位符格式/范围/路径/枚举非法；CLI `pull_timeout` 非十进制；显式 `--config` 不存在；模拟器端点非回环；订阅或对象不存在（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | `pull`/`list_blobs`/`download`/`upload`/`acknowledge` 网络错误、超时、限流或 5xx/未知错误；连续 8 轮轮询失败退出 2；状态文件原子写失败（`E_INTERNAL`）；单任务瞬态失败不退出，记 `result.failed`/`task.download_failed` 后不确认等重投；死信阈值告警记 `dlq.alert`（`WARN`，`rc=2`）但不退出 |
| 3 | `E_JSON` / `E_VERIFY` | 配置或状态 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超限（`E_JSON`）；JSON 字段类型不符或环境变量整数解析失败（`E_VERIFY`）；`--run` 环境缺少 Google Cloud SDK 或设置 `GOOGLE_APPLICATION_CREDENTIALS`/使用长期服务账号 JSON 密钥；状态字段结构非法；`--selftest` 断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | GCS/Pub/Sub 返回 403 `PermissionDenied`（含缺 `storage.objects.create`、订阅消费权限）、配置或状态文件读写 `PermissionError`（`E_PERM`）；ADC 不可用、刷新失败或 401/`Unauthenticated`（`E_AUTH`）；`--run` 在预检或轮询中遇权限错误立即退出 4 |

构建：`python3 -m py_compile gcs_pubsub_channel.py`（Python 3.11+；`py_compile` 仅用标准库检查 12 段拼合后的语法，不要求本机安装 Google Cloud SDK；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile`）。

校验：`python3 gcs_pubsub_channel.py --selftest`（Python 3.11+ 纯标准库离线自检：不读取配置文件、不导入 `google-cloud-*`、不打开套接字、不读写磁盘、不需要 GCP 凭据；用内存 `FakeCloudPort`/`MemoryStateStore` 验证四层配置合并与模拟器回环校验、MD5/CRC32C 校验、任务解析与受限执行、`if_etag_match` 条件下载、`if_generation_match=0` 条件创建与流式路径、`result.persisted` 早于 `msg.acked`、长任务 `modify_ack_deadline`、重投与死信阈值、`message_id` 幂等、`start_offset` 游标与日志脱敏；预期 `stdout` 输出 `self-check ok`、退出码 0，证据状态保持 `文档核对`）。

## 代码单元

源码按职责分为 12 段，文件名 `gcs_pubsub_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。单段源码超过 200 行的在同一小节内拆为「（上）」「（下）」两个连续代码块（块间不插正文，拼合时按顺序拼接），单块均在 200 行以内；各代码块首行注释标注「第 n/12 段」与职责，按源码顺序拼合（去掉段标注注释或保留为普通注释均可运行）即得完整单文件程序；所有段边界落在常量、函数或类边界，同一函数不跨块。

### 1. 文件头、导入、常量默认值与受控类型

本段给出模块说明、纯标准库顶层导入（不导入 Google SDK）、D02 退出码、GCS/PubSub 固定参数、占位符默认值、格式校验正则、`CliOptions`/`Task`/`ObjectRef`/`UploadInfo`/`WakeMessage`/`ExecOutcome` 数据类与三个受控异常类型。`CardError` 携带退出码与短码，`PreconditionFailed` 对应条件请求 412，`DigestMismatch` 对应完整性校验失败，`TaskRejected` 携带任务级 `rc` 与短码。

```python
#!/usr/bin/env python3
# gcs_pubsub_channel.py 第 1/12 段：文件头、导入、常量默认值与受控类型
"""GCP Cloud Storage / PubSub 通道（R-C2X-122，仅隔离靶场）。

用途：演示「ADC 取凭据 -> GCS 条件读取任务对象并核对 md5/crc32c -> 受限执行 ->
      GCS 条件创建结果对象 -> Pub/Sub 确认」链路，以及重投、续期与死信阈值语义。
输入：命令行、CSKF_* 环境变量、JSON 配置（四层优先级）。
依赖：--selftest 仅 Python 3.11+ 标准库；--run 需 google-cloud-storage 2.x 与
      google-cloud-pubsub 2.x，使用附加服务账号或 Workload Identity 的 ADC。
输出：stderr 上 D02 JSON Lines 日志；退出码 0-4 与 E_* 短码。
边界：不执行 shell/任意命令，只支持 ping/echo/slow；不写真实密钥与凭据。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

# D02 第 5.1 节退出码：0 成功、1 参数错误、2 网络/远端不可用、3 校验失败、4 权限不足
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 日志组件短名（D02 第 4 节 component），同一张卡内保持一致
COMPONENT = "gcpchan"
# 配置、状态与结果对象上限：超限按各自错误分类拒绝，避免内存与状态文件失控
MAX_CONFIG_BYTES = 1_048_576
MAX_STATE_BYTES = 262_144
# Pub/Sub pull 参数：每次最多 10 条，与交接清单一致
PULL_MAX_MESSAGES = 10
# 订阅死信策略默认最大投递次数；预检读取订阅配置后以服务端值为准
DEFAULT_MAX_DELIVERY_ATTEMPTS = 5
# modify_ack_deadline 续期值（秒）；长任务阈值与分片等待秒数用于演示续期节奏
ACK_DEADLINE_SECONDS = 60
LONG_TASK_EXTEND_THRESHOLD = 40
ACK_EXTEND_CHUNK_SECONDS = 20
# 大结果阈值与流式分块大小：128 KiB 以内单次上传，超过后走 Blob.open("wb") 分块
STREAM_THRESHOLD_BYTES = 131_072
STREAM_CHUNK_BYTES = 65_536
# 受限执行参数：echo 文本上限与 slow 秒数上限，避免长时间占用测试订阅
MAX_ECHO_CHARS = 8_192
MAX_SLOW_SECONDS = 120
# 状态中 processed 与 message_ids 的保留条数（LRU 窗口）
STATE_LRU_LIMIT = 512

# 名称与格式校验正则：task_id 固定 16 位小写十六进制；项目 ID 6-30 位
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
PREFIX_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}

# 占位符默认值（D02 第 2 节口径，仅用于隔离靶场与回环模拟器）
DEFAULTS: dict[str, Any] = {
    "project_id": "cskf-lab-project",
    "bucket": "cskf-lab-bucket",
    "prefix": "cskf-lab",
    "topic": "cskf-lab-topic",
    "subscription": "cskf-lab-sub",
    "dlq_topic": "cskf-lab-dlq",
    "pull_timeout": 10,
    "state_file": "./state/gcs-pubsub-state.json",
    "log_level": "INFO",
}
# 每个占位符对应的环境变量（CSKF_ + 字段名大写）与命令行参数（--字段名连字符）
ENV_NAMES = {name: "CSKF_" + name.upper() for name in DEFAULTS}
CLI_FLAGS = {name: "--" + name.replace("_", "-") for name in DEFAULTS}
# 官方 ADC OAuth scope；实际权限边界由桶级/订阅级 IAM 角色收窄
ADC_SCOPES = (
    "https://www.googleapis.com/auth/devstorage.read_write",
    "https://www.googleapis.com/auth/pubsub",
)


@dataclass(frozen=True)
class CliOptions:
    """命令行解析结果：模式、轮询轮次上限、配置路径与各字段的 CLI 覆盖值。"""

    mode: str  # "run" | "selftest" | "help"
    max_polls: int = 0
    config_path: str = ""
    explicit_config: bool = False
    overrides: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Task:
    """解析后的受限任务：task_id 为 16 位小写十六进制，command 仅 ping/echo/slow。"""

    task_id: str
    command: str
    text: str = ""
    seconds: int = 0


@dataclass(frozen=True)
class ObjectRef:
    """list_blobs 返回的对象引用：名称、ETag、generation 与 GCS 生成的完整性元数据。"""

    name: str
    etag: str
    generation: int
    size: int
    md5_hash: str
    crc32c: str


@dataclass(frozen=True)
class UploadInfo:
    """结果对象写入结果：新 generation 与是否走流式分块上传。"""

    generation: int
    streamed: bool


@dataclass(frozen=True)
class WakeMessage:
    """一条 Pub/Sub 唤醒消息：ack_id 用于确认/续期，message_id 幂等，delivery_attempt 判死信。"""

    ack_id: str
    message_id: str
    data: bytes
    attributes: dict[str, str]
    delivery_attempt: int


@dataclass(frozen=True)
class ExecOutcome:
    """受限执行结果：rc 与 err 取 D02 分类，data 写入结果对象的 data 字段。"""

    rc: int
    err: str
    data: str


class CardError(Exception):
    """携带 D02 退出码（0–4）与短码（E_*）的受控错误。"""

    def __init__(self, code: int, short: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.short = short


class PreconditionFailed(Exception):
    """条件请求失败：ETag/generation 不匹配，或 if_generation_match=0 时对象已存在。"""


class DigestMismatch(Exception):
    """对象内容与 GCS 元数据中的 md5_hash/crc32c 不一致。"""


class TaskRejected(Exception):
    """任务对象可解析但不合法，需要写拒绝结果后确认消息。"""

    def __init__(self, rc: int, short: str, message: str) -> None:
        super().__init__(message)
        self.rc = rc
        self.short = short
        self.message = message
```
条件：见卡头前提；本段只有导入、常量、数据类与异常类型定义，Python 3.11+ 可直接解析；顶层不导入 `google-cloud-*`，保证 `--selftest` 在仅装标准库的离线机器可运行。
检测/噪声：无独立行为，随主流程（配置合并、日志、适配器或内存桩、工作器与自检）触发；不产生文件、网络或 GCP API 调用。

### 2. 脱敏、JSON Lines 日志与原子状态存储

本段实现 `redact`/`log_event` 输出与 `ChannelState`/`StateStore`：日志固定字段按 D02 第 4 节，`task_id` 非 16 位小写十六进制时落为空串，单行超 4 KiB 时先截断 `msg` 再序列化；状态文件读取限制 256 KiB 并逐字段做类型校验，写入用同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，权限错误与写盘失败分别归 `E_PERM`/`E_INTERNAL`。

```python
# gcs_pubsub_channel.py 第 2/12 段（上）：脱敏与 JSON Lines 日志
# 运行时登记需要脱敏的密文；本卡不读取 ADC 令牌，保留接口供测试与未来扩展。
_SECRETS: set[str] = set()
# 日志级别阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR，由 set_log_level_from 更新。
_LOG_LEVEL = 1
# 测试接缝：非 None 时日志对象追加到该列表而不写 stderr，供 --selftest 断言事件顺序。
_LOG_SINK: list[dict[str, Any]] | None = None


def register_secret(value: str) -> None:
    """登记需脱敏的运行时密文；长度不足 6 的短串不登记，避免误替换正常文本。"""
    # 空值与过短值不登记，防止把普通单词替换成 ***
    if value and len(value) >= 6:
        _SECRETS.add(value)


def redact(text: str) -> str:
    """把已登记密文替换为 ***；未登记内容由调用方保证不写进日志。"""
    out = text
    # 逐一替换所有已登记密文，顺序不影响结果
    for secret in _SECRETS:
        if secret in out:
            out = out.replace(secret, "***")
    return out


def set_log_sink(sink: list[dict[str, Any]] | None) -> None:
    """切换日志输出目标；None 恢复写 stderr，非 None 时只追加内存对象。"""
    global _LOG_SINK
    _LOG_SINK = sink


def set_log_level_from(name: str) -> None:
    """按已校验的级别名更新全局日志阈值。"""
    global _LOG_LEVEL
    _LOG_LEVEL = LOG_LEVELS[name]


def utc_now_ms() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z），用于 JSON Lines 的 ts 字段。"""
    now = datetime.now(timezone.utc)
    # strftime 负责秒级部分，微秒整除得到毫秒并固定 3 位
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def log_event(
    level: str,
    event: str,
    rc: int,
    msg: str,
    *,
    task_id: str = "",
    err: str | None = None,
    bytes: int = -1,
    duration_ms: int | None = None,
) -> None:
    """按 D02 第 4 节输出单行 JSON Lines；低于阈值的日志直接丢弃。"""
    # 阈值过滤：DEBUG 事件在轮询循环中频率高，默认不落盘
    if LOG_LEVELS[level] < _LOG_LEVEL:
        return
    # 固定字段按 D02 4.1；task_id 非 16 位小写十六进制时回落为空串
    record: dict[str, Any] = {
        "ts": utc_now_ms(),
        "level": level,
        "component": COMPONENT,
        "event": event,
        "session_id": "",
        "task_id": task_id if isinstance(task_id, str) and TASK_ID_RE.fullmatch(task_id) else "",
        "rc": int(rc),
        "msg": redact(msg)[:256],
    }
    # 可选字段不适用时省略，不写 null 占位
    if err is not None:
        record["err"] = redact(err)[:256]
    if bytes >= 0:
        record["bytes"] = int(bytes)
    if duration_ms is not None:
        record["duration_ms"] = max(0, int(duration_ms))
    # 测试模式只追加对象供断言，不产生 stderr 噪声
    if _LOG_SINK is not None:
        _LOG_SINK.append(record)
        return
    # 单行不超过 4 KiB；超长时截断 msg 并重新序列化，保留数值字段
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    if len(line.encode("utf-8")) > 4096:
        record["msg"] = record["msg"][:64]
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    # 写 stderr 并立即刷新，避免进程退出时丢失最后一条日志
    sys.stderr.write(line + "\n")
    sys.stderr.flush()
```
```python
# gcs_pubsub_channel.py 第 2/12 段（下）：ChannelState 与原子状态存储
@dataclass
class ChannelState:
    """持久化状态：游标 last_name、已处理任务映射 processed 与最近 message_id 列表。"""

    last_name: str = ""
    processed: dict[str, dict[str, Any]] = field(default_factory=dict)
    message_ids: list[str] = field(default_factory=list)

    def seen_message(self, message_id: str) -> bool:
        """判断 message_id 是否在最近 512 条记录内（Pub/Sub 幂等键）。"""
        # 空 message_id 永远不算已见，避免把缺失字段误判为重复
        return bool(message_id) and message_id in self.message_ids

    def remember_message(self, message_id: str) -> None:
        """记录 message_id 并移到末尾；超过 512 条时淘汰最旧项。"""
        if not message_id:
            return
        # 已存在先移除再追加，维持最近使用的顺序
        if message_id in self.message_ids:
            self.message_ids.remove(message_id)
        self.message_ids.append(message_id)
        # 超出 LRU 窗口只保留末尾 512 条
        if len(self.message_ids) > STATE_LRU_LIMIT:
            del self.message_ids[: len(self.message_ids) - STATE_LRU_LIMIT]

    def task_matches(self, task_id: str, etag: str, generation: int) -> bool:
        """判断任务已处理且对象 ETag/generation 均未变，用于收件箱扫描去重。"""
        entry = self.processed.get(task_id)
        # 未记录或 etag 为空时不做匹配，回到下载与 result_exists 路径
        if not entry or not etag:
            return False
        return entry.get("etag") == etag and int(entry.get("generation", 0)) == int(generation)

    def remember_task(self, task_id: str, etag: str, generation: int) -> None:
        """记录任务已处理（含对象 ETag/generation）；超过 512 条时淘汰最旧项。"""
        # 先移除已有键再写入，把最近处理的任务放到字典末尾
        if task_id in self.processed:
            self.processed.pop(task_id)
        self.processed[task_id] = {"etag": etag, "generation": int(generation)}
        # 超过窗口时淘汰最早插入的一项
        if len(self.processed) > STATE_LRU_LIMIT:
            oldest = next(iter(self.processed))
            self.processed.pop(oldest)


class StateStore:
    """状态文件读写：≤256 KiB JSON、字段校验、同目录临时文件 + fsync + os.replace 原子替换。"""

    def __init__(self, path: str) -> None:
        self.path = path
        self.state = ChannelState()

    def load(self) -> ChannelState:
        """读取状态文件；不存在视为首次运行，损坏或字段非法按 D02 退出 3。"""
        try:
            # 多读 1 字节，用于判断是否超过 256 KiB 上限
            with open(self.path, "rb") as handle:
                raw = handle.read(MAX_STATE_BYTES + 1)
        except FileNotFoundError:
            # 首次运行：返回空状态，由调用方决定是否后续写入
            return self.state
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "state file read denied") from exc
        except OSError as exc:
            raise CardError(EXIT_NET, "E_INTERNAL", "state file read failed") from exc
        # 大小保护：超出上限不尝试解析
        if len(raw) > MAX_STATE_BYTES:
            raise CardError(EXIT_VERIFY, "E_JSON", "state exceeds 256 KiB")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", "state is not UTF-8") from exc
        # UTF-8 BOM 会使 strict_json_loads 拒绝，这里提前给出明确错误
        if text.startswith("\ufeff"):
            raise CardError(EXIT_VERIFY, "E_JSON", "state BOM not allowed")
        try:
            obj = strict_json_loads(text)
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", f"state json invalid: {exc}") from exc
        if not isinstance(obj, dict):
            raise CardError(EXIT_VERIFY, "E_JSON", "state top-level must be object")
        # 逐字段核对类型，拒绝 bool 混充 int 与非法 task_id 键
        last_name = obj.get("last_name", "")
        processed_raw = obj.get("processed", {})
        message_ids_raw = obj.get("message_ids", [])
        if not isinstance(last_name, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "state last_name must be string")
        if not isinstance(processed_raw, dict):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "state processed must be object")
        if not isinstance(message_ids_raw, list) or not all(isinstance(item, str) for item in message_ids_raw):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "state message_ids must be string list")
        processed: dict[str, dict[str, Any]] = {}
        # 每个 processed 条目须为合法 task_id 且含字符串 etag、非负整数 generation
        for task_id, entry in processed_raw.items():
            if not valid_task_id(task_id) or not isinstance(entry, dict):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "state processed entry invalid")
            etag = entry.get("etag", "")
            generation = entry.get("generation", 0)
            if (
                not isinstance(etag, str)
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 0
            ):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "state processed fields invalid")
            processed[task_id] = {"etag": etag, "generation": generation}
        # 只保留最近 512 条 message_ids，与内存 LRU 窗口一致
        self.state = ChannelState(
            last_name=last_name,
            processed=processed,
            message_ids=list(message_ids_raw[-STATE_LRU_LIMIT:]),
        )
        return self.state

    def save(self) -> None:
        """原子写入状态文件；写盘失败按权限或其他系统错误归类，不静默吞掉。"""
        # 序列化为紧凑 JSON 并按字节数核对上限
        payload = {
            "last_name": self.state.last_name,
            "processed": self.state.processed,
            "message_ids": self.state.message_ids,
        }
        encoded = (
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        ).encode("utf-8")
        if len(encoded) > MAX_STATE_BYTES:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "state exceeds 256 KiB")
        # 临时文件必须与目标同目录，保证 os.replace 在同文件系统原子生效
        parent = os.path.dirname(os.path.abspath(self.path)) or "."
        try:
            os.makedirs(parent, exist_ok=True)
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "state directory denied") from exc
        except OSError as exc:
            raise CardError(EXIT_NET, "E_INTERNAL", "state directory failed") from exc
        tmp_path = ""
        try:
            # mkstemp 生成 0600 临时文件，写入后 fsync 再原子替换目标文件
            fd, tmp_path = tempfile.mkstemp(prefix=".gcs-pubsub-", suffix=".tmp", dir=parent)
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            # POSIX 收紧为仅当前用户可读写；Windows 无此权限位时忽略失败
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            os.replace(tmp_path, self.path)
        except PermissionError as exc:
            # 失败时清理临时文件，避免残留半截状态
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            raise CardError(EXIT_PERM, "E_PERM", "state file write denied") from exc
        except OSError as exc:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            raise CardError(EXIT_NET, "E_INTERNAL", "state file write failed") from exc
```
条件：见卡头前提；本段另需 `stderr` 可写（`--selftest` 用内存 sink 时不写 `stderr`）；`<STATE_FILE>` 所在目录可创建或已存在；状态损坏、BOM、非 UTF-8 退出 3（`E_JSON`/`E_VERIFY`），读取/写盘被拒退出 4（`E_PERM`）。
检测/噪声：本段自身不发起网络请求；`log_event` 为本程序自产 JSON Lines，重定向到文件时由调用方 shell 创建与写入；`StateStore.save` 在 `<STATE_FILE>` 同目录产生临时文件并重命名，文件系统审计/Sysmon 11 可见文件创建与覆盖。

### 3. 严格 JSON 解析、命令行解析与用法文本

本段提供 `strict_json_loads`（拒绝 BOM、重复键与 `NaN`/`Infinity`）、`parse_decimal_strict`（仅接受十进制数字串）、`parse_args`（解析 `--run`/`--selftest` 二选一、`--max-polls`、`--config` 与全部占位符命令行参数）和 `usage_text`。未知参数、缺值、模式冲突与 CLI 数值语法错误按 `E_ARG` 抛出；`--help` 直接返回 `help` 模式。

```python
# gcs_pubsub_channel.py 第 3/12 段：严格 JSON 解析、命令行解析与用法文本
def strict_json_loads(text: str) -> Any:
    """按 RFC 8259 严格解析 JSON：拒绝 BOM、重复键与 NaN/Infinity，语法错误抛 ValueError。"""
    # BOM 不在 JSON 文本允许范围内，提前拒绝避免解析器给出含混位置
    if text.startswith("\ufeff"):
        raise ValueError("UTF-8 BOM not allowed")

    def no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        """object_pairs_hook：逐对构造对象，发现重复键立即抛 ValueError。"""
        obj: dict[str, Any] = {}
        # 同一对象内键名重复时拒绝，防止后者覆盖前者造成配置/状态歧义
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key: {key[:32]}")
            obj[key] = value
        return obj

    def reject_constant(name: str) -> Any:
        """parse_constant：拒绝 Python json 默认接受的 NaN、Infinity、-Infinity。"""
        raise ValueError(f"non-standard JSON constant: {name}")

    # 同时启用重复键钩子与常量拒绝钩子
    return json.loads(text, object_pairs_hook=no_dup_pairs, parse_constant=reject_constant)


def parse_decimal_strict(text: str) -> int:
    """把十进制数字串解析为非负整数；空串、符号、空格或超过 10 位抛 ValueError。"""
    # 只接受 1-10 位纯数字，避免 int() 接受空白、正负号与超大数
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,10}", text):
        raise ValueError("not a decimal integer")
    return int(text, 10)


def parse_args(argv: list[str]) -> CliOptions:
    """解析命令行参数；未知参数、缺值、模式冲突或数值非法抛 CardError(1,"E_ARG")。"""
    mode = ""
    max_polls = 0
    max_polls_set = False
    overrides: dict[str, str] = {}
    config_path = ""
    explicit = False
    # 反向映射 --field 到 JSON 字段名，供占位符覆盖项复用
    flag_to_field = {CLI_FLAGS[name]: name for name in DEFAULTS}

    def take_value(flag: str) -> str:
        """读取当前选项的下一参数；缺少值时抛 E_ARG 并前移游标。"""
        nonlocal index
        if index + 1 >= len(argv):
            raise CardError(EXIT_ARG, "E_ARG", f"{flag} requires a value")
        index += 1
        return argv[index]

    index = 0
    while index < len(argv):
        arg = argv[index]
        # --help 优先于其他参数，直接返回 help 模式由 main 打印用法并退出 0
        if arg in ("--help", "-h"):
            return CliOptions(mode="help", max_polls=0)
        if arg in ("--run", "--selftest"):
            new_mode = "run" if arg == "--run" else "selftest"
            # 两种模式互斥，重复指定同一模式允许
            if mode and mode != new_mode:
                raise CardError(EXIT_ARG, "E_ARG", "--run and --selftest are mutually exclusive")
            mode = new_mode
        elif arg == "--max-polls":
            raw = take_value(arg)
            try:
                max_polls = parse_decimal_strict(raw)
            except ValueError as exc:
                raise CardError(EXIT_ARG, "E_ARG", "--max-polls must be decimal") from exc
            # 上界限制防止一次运行在本机挂太久
            if max_polls > 100_000:
                raise CardError(EXIT_ARG, "E_ARG", "--max-polls out of range")
            max_polls_set = True
        elif arg == "--config":
            config_path = take_value(arg)
            explicit = True
        elif arg in flag_to_field:
            # 占位符命令行覆盖项统一按字符串取出，类型解析留给 merge_config 分流
            overrides[flag_to_field[arg]] = take_value(arg)
        else:
            # 未知参数立即拒绝，避免拼写错误被静默忽略
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg[:64]}")
        index += 1
    if not mode:
        raise CardError(EXIT_ARG, "E_ARG", "choose --run or --selftest")
    # --max-polls 只对 --run 有意义，--selftest 携带时报参数错误
    if mode == "selftest" and max_polls_set:
        raise CardError(EXIT_ARG, "E_ARG", "--max-polls is only valid with --run")
    return CliOptions(
        mode=mode,
        max_polls=max_polls,
        config_path=config_path,
        explicit_config=explicit,
        overrides=overrides,
    )


def usage_text() -> str:
    """返回 --help 用法文本，只描述本卡选项与四层配置顺序。"""
    return (
        "GCP Cloud Storage / PubSub channel (R-C2X-122, isolated lab only)\n"
        "  --run | --selftest         choose exactly one mode\n"
        "  --max-polls <N>            --run only: stop after N cycles (0=continuous)\n"
        "  --config <file>            JSON config (CLI > CSKF_* env > JSON > default)\n"
        "  --project-id/--bucket/--prefix/--topic/--subscription/--dlq-topic\n"
        "  --pull-timeout/--state-file/--log-level\n"
        "  --help                     print this message\n"
    )
```
条件：见卡头前提；本段为纯内存字符串与 argv 处理；`parse_args` 在读取配置与网络之前执行，非法参数退出 1 且不触碰状态文件、桶或订阅；`--help` 退出 0。
检测/噪声：无独立行为，随主流程（`main` 启动）触发；只读 argv 与内存，不产生文件、网络或云端请求。

### 4. 配置文件读取、四层合并、占位符校验与模拟器边界

本段实现 `read_config_file`、`merge_config`、`validate_config`、`validate_emulator_env` 与 `load_config`：配置文件读取限制 1 MiB 并要求 UTF-8 无 BOM、顶层对象、无重复键；`merge_config` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并并区分来源错误（CLI 数值错 `E_ARG`、环境变量与 JSON 字段类型错 `E_VERIFY`）；`validate_config` 校验项目 ID、桶名、前缀、主题名、路径并核对 `dlq_topic != topic`；`validate_emulator_env` 限制 `STORAGE_EMULATOR_HOST`/`PUBSUB_EMULATOR_HOST` 只能指向回环地址。`load_config` 在 `--selftest` 下跳过文件读取，保证自检不触达磁盘。

```python
# gcs_pubsub_channel.py 第 4/12 段（上）：配置文件读取与四层合并
def read_config_file(path: str, explicit: bool) -> tuple[dict[str, Any], int]:
    """读取 JSON 配置并返回 (对象, 未知字段数)；显式指定但不存在按 E_ARG 退出 1。"""
    try:
        # 多读 1 字节用于判断是否超过 1 MiB 上限
        with open(path, "rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        # 显式 --config/CSKF_CONFIG 不存在属参数错误；默认路径不存在跳过文件层
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found") from exc
        return {}, 0
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", "config read failed") from exc
    # 配置超限不尝试解码或解析
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config is not UTF-8") from exc
    # BOM 会干扰 JSON 解析，按 D02 归 E_JSON
    if text.startswith("\ufeff"):
        raise CardError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM not allowed")
    try:
        obj = strict_json_loads(text)
    except ValueError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid config json: {exc}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top-level must be an object")
    # 未知字段只统计数量，不打印键名与值
    unknown = sum(1 for key in obj if key not in DEFAULTS)
    return obj, unknown


def merge_config(
    cli: CliOptions,
    json_obj: dict[str, Any],
    environ: Any,
) -> tuple[dict[str, Any], int]:
    """按四层优先级合并配置并做类型转换；返回 (配置字典, 未知字段数)。"""
    def env_value(name: str) -> str | None:
        """读取环境变量；空串按未设置处理，保持与 D02 第 3.2 节一致。"""
        raw = environ.get(name)
        return raw if isinstance(raw, str) and raw != "" else None

    cfg: dict[str, Any] = {}
    unknown = sum(1 for key in json_obj if key not in DEFAULTS)
    for name, default in DEFAULTS.items():
        # 记录取值来源，决定类型错误归 E_ARG 还是 E_VERIFY
        source = "default"
        value: Any = default
        if name in cli.overrides:
            source, value = "cli", cli.overrides[name]
        elif env_value(ENV_NAMES[name]) is not None:
            source, value = "env", env_value(ENV_NAMES[name])
        elif name in json_obj:
            source, value = "json", json_obj[name]
        if name == "pull_timeout":
            # JSON 必须是整数（bool 不算）；CLI/环境变量字符串按十进制严格解析
            if source == "json":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "pull_timeout must be an integer")
                parsed = value
            elif source in ("cli", "env"):
                try:
                    parsed = parse_decimal_strict(str(value).strip())
                except ValueError as exc:
                    # CLI 语法错误按 E_ARG；环境变量解析失败按 D02 归 E_VERIFY
                    code = EXIT_ARG if source == "cli" else EXIT_VERIFY
                    short = "E_ARG" if source == "cli" else "E_VERIFY"
                    raise CardError(code, short, "pull_timeout is not a decimal integer") from exc
            else:
                parsed = int(default)
            cfg[name] = parsed
            continue
        # 其余字段均为字符串；JSON 中类型不符按 E_VERIFY 拒绝
        if not isinstance(value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} must be a string")
        # state_file 保留原样（仅去首尾空白），其余字段也做轻度去空白
        cfg[name] = value.strip()
    return cfg, unknown
```
```python
# gcs_pubsub_channel.py 第 4/12 段（下）：占位符校验、模拟器边界与 load_config
def valid_bucket(name: str) -> bool:
    """核对 GCS 桶名：3-63 位小写字母/数字/点/连字符，首尾字母数字，无 ..、非 IP 形式。"""
    # 正则先约束字符集与首尾字符，再检查 .. 与 IPv4 形式
    if not BUCKET_RE.fullmatch(name):
        return False
    if ".." in name:
        return False
    # 形如 192.168.1.1 的名称会被 GCS 拒绝，提前拦截
    if IPV4_RE.fullmatch(name):
        return False
    return True


def normalize_prefix(raw: str) -> str:
    """规范化对象前缀：去除末尾 /，拒绝前导 /、空段、.. 与非法字符。"""
    prefix = raw.strip()
    # 前导 / 会使对象键变成绝对风格，直接拒绝
    if not prefix or prefix.startswith("/"):
        raise CardError(EXIT_ARG, "E_ARG", "prefix must not start with /")
    # 仅去掉末尾 /（调用方常写 <PREFIX>/），其余结构保持原样校验
    prefix = prefix.rstrip("/")
    if not 1 <= len(prefix) <= 128 or "//" in prefix:
        raise CardError(EXIT_ARG, "E_ARG", "prefix length or separator invalid")
    # 逐段核对字符集并拒绝 . 与 .. 段，防止拼接出越界键
    for segment in prefix.split("/"):
        if segment in (".", "..") or not PREFIX_SEGMENT_RE.fullmatch(segment):
            raise CardError(EXIT_ARG, "E_ARG", "prefix segment invalid")
    return prefix


def validate_config(cfg: dict[str, Any], environ: Any = None) -> dict[str, Any]:
    """校验并规范化最终配置；失败按 D02 退出 1（E_ARG），返回同一字典便于链式调用。"""
    # 项目 ID、桶名格式核对
    if not PROJECT_ID_RE.fullmatch(str(cfg["project_id"])):
        raise CardError(EXIT_ARG, "E_ARG", "project_id invalid")
    if not valid_bucket(str(cfg["bucket"])):
        raise CardError(EXIT_ARG, "E_ARG", "bucket invalid")
    # 前缀可能含末尾 /，校验后写回规范化值
    cfg["prefix"] = normalize_prefix(str(cfg["prefix"]))
    # 主题、订阅、死信主题共用字符集；死信主题不能与任务主题同名
    for key in ("topic", "subscription", "dlq_topic"):
        if not TOPIC_RE.fullmatch(str(cfg[key])):
            raise CardError(EXIT_ARG, "E_ARG", f"{key} invalid")
    if cfg["dlq_topic"] == cfg["topic"]:
        raise CardError(EXIT_ARG, "E_ARG", "dlq_topic must differ from topic")
    # pull_timeout 必须在 1-60 秒，避免 0 造成忙等或超过服务端上限
    try:
        timeout = int(cfg["pull_timeout"])
    except (TypeError, ValueError) as exc:
        raise CardError(EXIT_ARG, "E_ARG", "pull_timeout invalid") from exc
    if not 1 <= timeout <= 60:
        raise CardError(EXIT_ARG, "E_ARG", "pull_timeout must be 1..60")
    cfg["pull_timeout"] = timeout
    # 日志级别必须是四种枚举之一
    if cfg["log_level"] not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    # 状态文件路径：长度、NUL 与 .. 段限制，避免越出工作目录
    state_path = str(cfg["state_file"])
    if not state_path or len(state_path) > 260 or "\x00" in state_path:
        raise CardError(EXIT_ARG, "E_ARG", "state_file invalid")
    if ".." in re.split(r"[\\/]+", state_path):
        raise CardError(EXIT_ARG, "E_ARG", "state_file must not contain ..")
    # 模拟器环境变量只允许回环，防止误把流量发往外部地址
    validate_emulator_env(environ if environ is not None else os.environ)
    return cfg


def validate_emulator_env(environ: Any) -> None:
    """校验 GCS/Pub/Sub 模拟器环境变量：只允许回环主机与可解析端口。"""
    for env_name in ("STORAGE_EMULATOR_HOST", "PUBSUB_EMULATOR_HOST"):
        raw = environ.get(env_name)
        if raw in (None, ""):
            continue
        hostport = str(raw).strip()
        # 仅接受 http:// 前缀（模拟器不启用 TLS）；https 的其他主机直接拒绝
        if hostport.startswith("https://"):
            raise CardError(EXIT_ARG, "E_ARG", f"{env_name} must be loopback emulator endpoint")
        if hostport.startswith("http://"):
            hostport = hostport[len("http://") :]
        # 去掉路径部分，拒绝 userinfo，防止把凭据写进环境变量
        hostport = hostport.split("/", 1)[0]
        if "@" in hostport:
            raise CardError(EXIT_ARG, "E_ARG", f"{env_name} must not contain userinfo")
        if hostport.startswith("["):
            # IPv6 字面量形如 [::1]:8681
            host, _, rest = hostport.partition("]")
            host = host[1:]
            port = rest[1:] if rest.startswith(":") else ""
        elif ":" in hostport:
            host, port = hostport.split(":", 1)
        else:
            host, port = hostport, ""
        if host.lower() not in ("127.0.0.1", "localhost", "::1"):
            raise CardError(EXIT_ARG, "E_ARG", f"{env_name} must target loopback only")
        if port and (not port.isdigit() or not 1 <= int(port) <= 65535):
            raise CardError(EXIT_ARG, "E_ARG", f"{env_name} port invalid")


def load_config(
    cli: CliOptions,
    environ: Any = None,
    *,
    read_file: bool = True,
) -> tuple[dict[str, Any], int]:
    """确定配置路径、读取文件层、合并四层取值并校验；返回 (配置, 未知字段数)。"""
    env = environ if environ is not None else os.environ
    config_path = cli.config_path
    explicit = cli.explicit_config
    # 路径优先级：--config > CSKF_CONFIG > 编译默认 ./cskf.json
    if not config_path:
        env_cfg = env.get("CSKF_CONFIG")
        if isinstance(env_cfg, str) and env_cfg != "":
            config_path = env_cfg
            explicit = True
        else:
            config_path = "./cskf.json"
    json_obj: dict[str, Any] = {}
    unknown = 0
    # --selftest 跳过文件层，保证自检不读写磁盘
    if read_file:
        json_obj, unknown = read_config_file(config_path, explicit)
    cfg, unknown = merge_config(cli, json_obj, env)
    cfg = validate_config(cfg, env)
    return cfg, unknown
```
条件：见卡头前提；仅 `--run` 读取 `<CONFIG_FILE>`，`--selftest` 只合并命令行与环境变量；默认 `./cskf.json` 不存在时跳过文件层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1；JSON 语法/编码错误退出 3（`E_JSON`），字段类型或环境变量整数解析失败退出 3（`E_VERIFY`），配置读取被拒退出 4（`E_PERM`）。
检测/噪声：`--run` 启动时按配置路径打开本地文件，文件系统审计可见读取；`--selftest` 不触达磁盘；配置内容不写日志，`config.loaded` 只记最终非敏感字段与未知字段数量。

### 5. 对象键派生、任务与结果模型、CRC32C/MD5 校验与受限执行

本段实现对象键派生（`inbox_prefix`/`inbox_name`/`outbox_name`/`parse_task_id_from_name`）、CRC32C（Castagnoli）纯 Python 表、`md5_b64`/`crc32c_b64` 与 `verify_object_digest`（优先 `md5_hash`，缺失时 `crc32c`，两者全无拒绝）、`parse_task`/`build_result` 与受限执行器 `execute_task`。`slow` 命令超过 40 秒时在每个 20 秒分片前调用一次 `extend_ack` 回调，该回调由工作器接到 `modify_ack_deadline`。

```python
# gcs_pubsub_channel.py 第 5/12 段：对象键派生、任务/结果模型、摘要校验与受限执行
def inbox_prefix(prefix: str) -> str:
    """返回收件箱对象键前缀 `<PREFIX>/in/`。"""
    return f"{prefix}/in/"


def inbox_name(prefix: str, task_id: str) -> str:
    """返回任务对象键 `<PREFIX>/in/<TASK_ID>`。"""
    return f"{prefix}/in/{task_id}"


def outbox_name(prefix: str, task_id: str) -> str:
    """返回结果对象键 `<PREFIX>/out/<TASK_ID>`。"""
    return f"{prefix}/out/{task_id}"


def valid_task_id(value: Any) -> bool:
    """核对 task_id 是否为 16 位小写十六进制字符串。"""
    return isinstance(value, str) and bool(TASK_ID_RE.fullmatch(value))


def parse_task_id_from_name(prefix: str, name: str) -> str | None:
    """从收件箱对象键提取 task_id；键不在 `<PREFIX>/in/` 下或尾段非法返回 None。"""
    head = inbox_prefix(prefix)
    # 前缀不匹配或目录结构不是 in/ 时不处理
    if not name.startswith(head):
        return None
    tail = name[len(head) :]
    # 尾段必须恰好是 16 位小写十六进制，不能再带子路径或后缀
    return tail if valid_task_id(tail) else None


def _build_crc32c_table() -> list[int]:
    """生成 CRC32C（Castagnoli，反射多项式 0x82F63B78）256 项查表。"""
    table: list[int] = []
    for byte in range(256):
        crc = byte
        # 每字节做 8 轮条件异或，生成查表项
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
        table.append(crc)
    return table


# 模块加载时一次性建表；标准校验值 crc32c(b"123456789") == 0xE3069283
CRC32C_TABLE = _build_crc32c_table()


def crc32c(data: bytes) -> int:
    """计算 CRC32C 无符号 32 位值；输入任意字节串，返回整数值。"""
    crc = 0xFFFFFFFF
    # 逐字节异或后按低 8 位查表并右移，最后取反
    for byte in data:
        crc = CRC32C_TABLE[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


def crc32c_b64(data: bytes) -> str:
    """返回 GCS 元数据使用的 crc32c 形式：4 字节大端整数的 Base64。"""
    return base64.b64encode(crc32c(data).to_bytes(4, "big")).decode("ascii")


def md5_b64(data: bytes) -> str:
    """返回 GCS 元数据使用的 md5_hash 形式：16 字节 MD5 摘要的 Base64。"""
    # 仅用于完整性核对，不用于安全用途；usedforsecurity=False 兼容 FIPS 模式
    return base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode("ascii")


def verify_object_digest(data: bytes, md5_hash: str, crc32c_hash: str) -> str:
    """核对下载内容与 GCS 元数据；返回命中的摘要类型，失败抛 DigestMismatch。"""
    # 优先核对 md5_hash（单段对象都有；复合对象通常没有）
    if md5_hash:
        if not hmac.compare_digest(md5_b64(data), md5_hash):
            raise DigestMismatch("md5_hash mismatch")
        return "md5"
    # md5_hash 缺失时核对 crc32c；两者都没有视为无法证明完整性
    if crc32c_hash:
        if not hmac.compare_digest(crc32c_b64(data), crc32c_hash):
            raise DigestMismatch("crc32c mismatch")
        return "crc32c"
    raise DigestMismatch("object has neither md5_hash nor crc32c metadata")


def parse_task(body: bytes, expected_task_id: str) -> Task:
    """解析任务对象 JSON；非法输入抛 TaskRejected，携带任务级 rc 与 D02 短码。"""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TaskRejected(EXIT_VERIFY, "E_JSON", "task object is not UTF-8") from exc
    # BOM 与严格 JSON 规则同配置：拒绝重复键与 NaN/Infinity
    if text.startswith("\ufeff"):
        raise TaskRejected(EXIT_VERIFY, "E_JSON", "task BOM not allowed")
    try:
        obj = strict_json_loads(text)
    except ValueError as exc:
        raise TaskRejected(EXIT_VERIFY, "E_JSON", f"task json invalid: {exc}") from exc
    if not isinstance(obj, dict):
        raise TaskRejected(EXIT_VERIFY, "E_JSON", "task top-level must be object")
    # 版本字段只接受整数 1（排除 True 与字符串 "1"）
    if isinstance(obj.get("v"), bool) or obj.get("v") != 1:
        raise TaskRejected(EXIT_VERIFY, "E_VERSION", "task v must be 1")
    task_id = obj.get("task_id")
    # task_id 必须合法且与对象键中的任务 ID 一致，防止跨对象引用
    if not valid_task_id(task_id):
        raise TaskRejected(EXIT_VERIFY, "E_VERIFY", "task_id invalid")
    if task_id != expected_task_id:
        raise TaskRejected(EXIT_VERIFY, "E_VERIFY", "task_id mismatches object key")
    command = obj.get("command")
    if not isinstance(command, str):
        raise TaskRejected(EXIT_VERIFY, "E_TYPE", "command missing")
    # ping：无参数，返回 pong
    if command == "ping":
        return Task(task_id, "ping")
    # echo：文本必须为字符串且不超过 8192 字符
    if command == "echo":
        text_value = obj.get("text")
        if not isinstance(text_value, str):
            raise TaskRejected(EXIT_ARG, "E_ARG", "echo text must be string")
        if len(text_value) > MAX_ECHO_CHARS:
            raise TaskRejected(EXIT_ARG, "E_ARG", "echo text too long")
        return Task(task_id, "echo", text=text_value)
    # slow：秒数必须为 1-120 的整数（排除 bool），用于演示 ack 续期
    if command == "slow":
        seconds = obj.get("seconds")
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise TaskRejected(EXIT_ARG, "E_ARG", "slow seconds must be integer")
        if not 1 <= seconds <= MAX_SLOW_SECONDS:
            raise TaskRejected(EXIT_ARG, "E_ARG", "slow seconds out of range")
        return Task(task_id, "slow", seconds=seconds)
    # 未知命令按 E_TYPE 拒绝并写入拒绝结果，不执行任何动作
    raise TaskRejected(EXIT_VERIFY, "E_TYPE", f"unsupported command: {command[:32]}")


def build_result(task_id: str, rc: int, err: str, data: str) -> bytes:
    """构造结果对象正文：紧凑 UTF-8 JSON，ts 为当前 UTC 毫秒。"""
    # data 截断到 16000 字符，防止异常长文本撑大结果对象
    payload = {
        "v": 1,
        "type": "result",
        "task_id": task_id,
        "rc": int(rc),
        "err": err,
        "data": data[:16000],
        "ts": int(time.time() * 1000),
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def execute_task(
    task: Task,
    extend_ack: Callable[[], None] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> ExecOutcome:
    """执行受限任务；slow 长任务按分片等待并调用 extend_ack 延长 ack 期限。"""
    # ping 与 echo 不阻塞，直接返回结果
    if task.command == "ping":
        return ExecOutcome(EXIT_OK, "E_OK", "pong")
    if task.command == "echo":
        return ExecOutcome(EXIT_OK, "E_OK", task.text)
    # slow：按 20 秒一片等待，总时长超过 40 秒时每片前续期一次 ack
    remaining = task.seconds
    while remaining > 0:
        if extend_ack is not None and task.seconds > LONG_TASK_EXTEND_THRESHOLD:
            extend_ack()
        chunk = min(ACK_EXTEND_CHUNK_SECONDS, remaining)
        sleep_fn(chunk)
        remaining -= chunk
    return ExecOutcome(EXIT_OK, "E_OK", f"slow done seconds={task.seconds}")
```
条件：见卡头前提；本段为纯内存计算与受限执行，`slow` 在 `--selftest` 中通过 `sleep_fn` 注入假等待不实际睡眠；`verify_object_digest` 失败抛 `DigestMismatch`，`parse_task` 失败抛 `TaskRejected`，由工作器转换为拒绝结果或 `task.verify_failed` 日志。
检测/噪声：无独立行为，随主流程（收件箱扫描、唤醒处理）触发；`execute_task` 不创建子进程、不访问文件或网络，`slow` 在 `--run` 下表现为进程内等待与周期性 `modify_ack_deadline` 调用。

### 6. 远端错误归类与真实适配器：凭据建立、列表与条件下载

本段实现 `is_precondition_error`/`classify_remote_error`（按异常类名与状态码映射 D02 退出码与短码，不导入云端 SDK，供自检直接用假异常验证）与 `GoogleCloudPort` 前半部分：`connect` 延迟导入 Google SDK、核对 ADC 类型并拒绝文件型服务账号密钥、刷新过期凭据、创建 storage/pubsub 客户端；`list_inbox`/`lookup_inbox` 调 `list_blobs` 取 `etag`/`generation`/`md5_hash`/`crc32c`；`download_inbox` 用 `download_as_bytes(if_etag_match=<ETAG>)` 条件下载并复核 generation；`_wrap` 把 412 转成 `PreconditionFailed`，其余转成 `CardError`。

```python
# gcs_pubsub_channel.py 第 6/12 段（上）：远端异常归类（is_precondition_error / classify_remote_error）
def is_precondition_error(exc: BaseException) -> bool:
    """判断异常是否为 GCS 条件请求失败（HTTP 412 或 gRPC FAILED_PRECONDITION）。"""
    raw_code = getattr(exc, "code", None)
    # gRPC 的 RpcError.code 是方法而非属性，调用一次取 StatusCode
    if callable(raw_code):
        try:
            raw_code = raw_code()
        except Exception:
            raw_code = None
    # google.api_core 的 HTTP 错误码是整数 412
    if isinstance(raw_code, int) and raw_code == 412:
        return True
    # gRPC 状态枚举的 name 为 FAILED_PRECONDITION
    if raw_code is not None and not isinstance(raw_code, int):
        if str(getattr(raw_code, "name", "")) == "FAILED_PRECONDITION":
            return True
    return "precondition" in exc.__class__.__name__.lower()


def classify_remote_error(exc: BaseException) -> tuple[int, str, bool]:
    """把远端异常归类为 (退出码, D02 短码, 是否可重试)，只依据类名与状态码。"""
    name = exc.__class__.__name__
    lower_name = name.lower()
    raw_code = getattr(exc, "code", None)
    # gRPC 方法形态先取值；随后统一提取整数状态码与枚举名
    if callable(raw_code):
        try:
            raw_code = raw_code()
        except Exception:
            raw_code = None
    code_int: int | None = raw_code if isinstance(raw_code, int) else None
    code_name = ""
    if raw_code is not None and not isinstance(raw_code, int):
        code_name = str(getattr(raw_code, "name", raw_code))
        value = getattr(raw_code, "value", None)
        # grpc.StatusCode.value 形如 (code_int, name)，取第一个元素
        if isinstance(value, tuple) and value and isinstance(value[0], int):
            code_int = value[0]
    probe = f"{lower_name} {code_name.lower()}"
    # 鉴权失败（401/Unauthenticated/令牌刷新失败）归 E_AUTH 退出 4
    if "unauthenticated" in probe or "unauthorized" in probe or "refresherror" in lower_name or code_int == 401:
        return (EXIT_PERM, "E_AUTH", False)
    # 权限不足（403/PermissionDenied/Forbidden）归 E_PERM 退出 4
    if "permission" in probe or "forbidden" in probe or code_int == 403:
        return (EXIT_PERM, "E_PERM", False)
    # 资源不存在（404/NotFound/NoSuchKey）归 E_NOT_FOUND 退出 1
    compact_probe = probe.replace("_", "").replace(" ", "")
    if "notfound" in compact_probe or "nosuch" in compact_probe or code_int == 404:
        return (EXIT_ARG, "E_NOT_FOUND", False)
    # 条件请求失败（412/FAILED_PRECONDITION）归 E_VERIFY 退出 3
    if "precondition" in probe or code_int == 412:
        return (EXIT_VERIFY, "E_VERIFY", False)
    # 限流与配额（429/ResourceExhausted/TooManyRequests）可重试
    if "toomany" in probe or "resourceexhausted" in probe or code_int == 429:
        return (EXIT_NET, "E_RATE_LIMIT", True)
    # 超时（DeadlineExceeded/TimeoutError/408/504）可重试
    if "deadline" in probe or "timeout" in probe or code_int in (408, 504):
        return (EXIT_NET, "E_TIMEOUT", True)
    # 服务不可用、连接/网络与重试包装类归 E_NET，可重试
    if code_int == 503 or "unavailable" in probe or "connection" in probe or "network" in probe or "transport" in probe or "retry" in lower_name:
        return (EXIT_NET, "E_NET", True)
    # 其余 5xx、内部错误与未知异常归 E_INTERNAL，按可重试处理
    if (code_int is not None and code_int >= 500) or "internal" in probe or "unknown" in probe:
        return (EXIT_NET, "E_INTERNAL", True)
    return (EXIT_NET, "E_INTERNAL", True)
```
```python
# gcs_pubsub_channel.py 第 6/12 段（下）：GoogleCloudPort 凭据建立、列表与条件下载
class GoogleCloudPort:
    """真实 GCP 适配器：--run 时延迟导入 google-cloud-storage / pubsub 与 google-auth。"""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self._storage: Any = None
        self._subscriber: Any = None
        self._credentials: Any = None

    def _subscription_path(self) -> str:
        """返回订阅全路径 projects/<PROJECT_ID>/subscriptions/<SUBSCRIPTION>。"""
        return f"projects/{self.cfg['project_id']}/subscriptions/{self.cfg['subscription']}"

    def _wrap(self, exc: BaseException, op: str) -> Exception:
        """把 SDK 异常转换为适配器内部异常：412 -> PreconditionFailed，其余 -> CardError。"""
        # 已转换的受控错误直接返回，避免二次包装
        if isinstance(exc, (CardError, PreconditionFailed)):
            return exc
        # 条件请求先做专门判断，保留 PreconditionFailed 语义给工作器去重
        if is_precondition_error(exc):
            return PreconditionFailed(f"{op}: {type(exc).__name__}")
        code, short, _retry = classify_remote_error(exc)
        # 只记录操作名与异常类名，不带 SDK 的完整错误文本（可能含资源路径或邮箱）
        return CardError(code, short, f"{op} failed: {type(exc).__name__}")

    def connect(self) -> None:
        """建立真实客户端：延迟导入 SDK、核对 ADC 类型、刷新凭据并初始化 storage/pubsub。"""
        try:
            import google.auth
            from google.auth.credentials import AnonymousCredentials
            from google.auth.transport.requests import Request
            from google.cloud import pubsub_v1, storage
        except ImportError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"missing google cloud sdk: {exc.name}") from exc
        # 拒绝长期服务账号 JSON 密钥：GOOGLE_APPLICATION_CREDENTIALS 一旦设置即退出
        if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip():
            raise CardError(
                EXIT_VERIFY,
                "E_VERIFY",
                "GOOGLE_APPLICATION_CREDENTIALS is forbidden; use attached SA or Workload Identity",
            )
        credentials: Any = None
        cred_type = "emulator-anonymous"
        storage_emulator = bool(os.environ.get("STORAGE_EMULATOR_HOST", "").strip())
        pubsub_emulator = bool(os.environ.get("PUBSUB_EMULATOR_HOST", "").strip())
        # 两个模拟器均指向回环时才允许匿名凭据；否则走 ADC（附加 SA 或 Workload Identity）
        if storage_emulator and pubsub_emulator:
            credentials = AnonymousCredentials()
        else:
            try:
                adc_creds, detected_project = google.auth.default(scopes=list(ADC_SCOPES))
            except Exception as exc:
                # 无可用 ADC 默认凭据归 E_AUTH，其余按通用规则归类
                if "DefaultCredentials" in type(exc).__name__:
                    raise CardError(EXIT_PERM, "E_AUTH", "ADC unavailable: attach service account or Workload Identity") from exc
                raise self._wrap(exc, "adc") from exc
            cls = type(adc_creds)
            # 文件型服务账号密钥的模块名为 google.oauth2.service_account，按策略拒绝
            if cls.__module__.startswith("google.oauth2.service_account"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "service account JSON key credentials are forbidden")
            credentials = adc_creds
            cred_type = cls.__name__
            # ADC 自动探测到的项目与配置不一致时告警，不中止（可能是测试配额项目）
            if detected_project and detected_project != self.cfg["project_id"]:
                log_event("WARN", "adc.project_mismatch", EXIT_ARG, f"adc project differs configured project_id={self.cfg['project_id']}")
            # 附加 SA 令牌通常由 BeforeRequest 自动刷新；已过期或无效时显式刷新
            if getattr(credentials, "expired", False) or not getattr(credentials, "valid", True):
                try:
                    credentials.refresh(Request())
                except Exception as exc:
                    raise CardError(EXIT_PERM, "E_AUTH", f"ADC refresh failed: {type(exc).__name__}") from exc
        # 初始化客户端：storage 与 pubsub 共用同一凭据对象
        try:
            self._storage = storage.Client(project=self.cfg["project_id"], credentials=credentials)
            self._subscriber = pubsub_v1.SubscriberClient(credentials=credentials)
        except Exception as exc:
            raise self._wrap(exc, "client_init") from exc
        self._credentials = credentials
        log_event(
            "INFO",
            "adc.ready",
            EXIT_OK,
            f"credentials ready type={cred_type} storage_emulator={int(storage_emulator)} pubsub_emulator={int(pubsub_emulator)}",
        )

    @staticmethod
    def _object_ref(blob: Any) -> ObjectRef:
        """把 SDK Blob 元数据转换为 ObjectRef；etag 保持原样供 if_etag_match 使用。"""
        return ObjectRef(
            name=str(blob.name),
            etag=str(blob.etag or ""),
            generation=int(blob.generation or 0),
            size=int(blob.size or 0),
            md5_hash=str(blob.md5_hash or ""),
            crc32c=str(blob.crc32c or ""),
        )

    def list_inbox(self, start_offset: str) -> list[ObjectRef]:
        """按 prefix 与 start_offset 列出收件箱对象（最多 100 个），返回元数据引用。"""
        kwargs: dict[str, Any] = {"prefix": inbox_prefix(self.cfg["prefix"]), "max_results": 100}
        # start_offset 自状态游标传入；为空时不传，首次从桶内前缀起点开始
        if start_offset:
            kwargs["start_offset"] = start_offset
        try:
            iterator = self._storage.list_blobs(self.cfg["bucket"], **kwargs)
            # 迭代列出对象并逐个转换；迭代器惰性分页，max_results 限制单轮数量
            return [self._object_ref(blob) for blob in iterator]
        except Exception as exc:
            raise self._wrap(exc, "list_blobs") from exc

    def lookup_inbox(self, task_id: str) -> ObjectRef | None:
        """按精确对象键查找任务对象元数据；不存在返回 None（用于 Pub/Sub 唤醒路径）。"""
        name = inbox_name(self.cfg["prefix"], task_id)
        try:
            iterator = self._storage.list_blobs(self.cfg["bucket"], prefix=name, max_results=2)
            # prefix 是前缀匹配，必须再核对名称完全相等，避免匹配到带后缀的键
            for blob in iterator:
                if blob.name == name:
                    return self._object_ref(blob)
            return None
        except Exception as exc:
            raise self._wrap(exc, "lookup_inbox") from exc

    def download_inbox(self, ref: ObjectRef) -> tuple[bytes, int]:
        """按列出时的 ETag 条件下载对象；412 转 PreconditionFailed，并复核 generation。"""
        try:
            blob = self._storage.bucket(self.cfg["bucket"]).blob(ref.name)
            # 优先 if_etag_match：对象在列出后被覆盖时服务端返回 412
            if ref.etag:
                data = blob.download_as_bytes(if_etag_match=ref.etag)
            else:
                # 缺少 etag 的极端情况退化为 generation 条件请求
                data = blob.download_as_bytes(if_generation_match=ref.generation)
        except Exception as exc:
            raise self._wrap(exc, "download") from exc
        returned_generation = int(blob.generation or 0)
        # 复核 generation：即使 ETag 相同也不允许跨版本读取
        if ref.generation and returned_generation != ref.generation:
            raise PreconditionFailed("generation changed between list and download")
        return bytes(data), returned_generation
```
条件：见卡头前提；本段仅在 `--run` 下由 `GoogleCloudPort.connect` 导入 Google SDK 并发起请求；真实测试项目需附加服务账号或 Workload Identity 的 ADC 与桶级 `roles/storage.objectViewer`（`storage.objects.list`/`get`）；缺失 SDK 或设置长期 JSON 密钥退出 3（`E_VERIFY`），ADC 不可用或刷新失败退出 4（`E_AUTH`），403 退出 4（`E_PERM`），404 退出 1（`E_NOT_FOUND`）。
检测/噪声：本段发起 `storage.objects.list`（`list_blobs`/`lookup_inbox`）与 `storage.objects.get`（`download_as_bytes`）数据访问请求，Cloud Audit Logs 数据访问日志与 GCS 服务器访问日志可见调用者主体、桶名、对象键与状态码；412 条件失败会在访问日志/审计记录中表现为 412 响应，不产生下载数据。

### 7. 真实适配器：结果条件创建、流式上传、Pub/Sub 唤醒与确认

本段实现 `GoogleCloudPort` 后半部分：`result_exists` 用 `bucket.get_blob` 核对结果对象是否已存在；`upload_result` 在 ≤128 KiB 时用 `upload_from_string(data, content_type="application/json", if_generation_match=0)`，超过阈值时用 `blob.open("wb", chunk_size=65536, ignore_flush=True, ...)` 分块写入；`pull_wakeups` 调 `pull(max_messages=10, timeout=<PULL_TIMEOUT>)` 并把 `delivery_attempt` 归一；`acknowledge` 与 `modify_ack_deadline` 封装确认与续期；`get_subscription_info` 只读读取死信主题、最大投递次数与保留期，供预检核对。

```python
# gcs_pubsub_channel.py 第 7/12 段：真实适配器：结果条件创建、流式上传、Pub/Sub 唤醒与确认
    # 以下方法均属于 GoogleCloudPort（续上段类定义）
    def result_exists(self, task_id: str) -> bool:
        """检查结果对象是否已存在（storage.objects.get）；404 时 SDK 返回 None。"""
        name = outbox_name(self.cfg["prefix"], task_id)
        try:
            blob = self._storage.bucket(self.cfg["bucket"]).get_blob(name)
        except Exception as exc:
            raise self._wrap(exc, "result_exists") from exc
        return blob is not None

    def upload_result(self, task_id: str, data: bytes) -> UploadInfo:
        """条件创建结果对象：小结果单次上传，超过 128 KiB 走 Blob.open 流式分块。"""
        name = outbox_name(self.cfg["prefix"], task_id)
        bucket = self._storage.bucket(self.cfg["bucket"])
        blob = bucket.blob(name)
        blob.content_type = "application/json"
        try:
            if len(data) <= STREAM_THRESHOLD_BYTES:
                # 单次上传：if_generation_match=0 仅在对象不存在时创建，已存在返回 412
                blob.upload_from_string(data, content_type="application/json", if_generation_match=0)
                streamed = False
            else:
                # 流式上传：chunk_size 控制 resumable upload 分片，条件参数转发到 upload_from_file
                with blob.open(
                    "wb",
                    chunk_size=STREAM_CHUNK_BYTES,
                    ignore_flush=True,
                    content_type="application/json",
                    if_generation_match=0,
                ) as writer:
                    # 每 64 KiB 写一片，避免一次构造超大内存缓冲
                    for offset in range(0, len(data), STREAM_CHUNK_BYTES):
                        writer.write(data[offset : offset + STREAM_CHUNK_BYTES])
                streamed = True
        except Exception as exc:
            raise self._wrap(exc, "upload") from exc
        return UploadInfo(generation=int(blob.generation or 0), streamed=streamed)

    def pull_wakeups(self, max_messages: int, timeout: int) -> list[WakeMessage]:
        """同步 pull 拉取唤醒消息；DeadlineExceeded 视为本轮无消息，其他异常归类抛出。"""
        try:
            response = self._subscriber.pull(
                request={"subscription": self._subscription_path(), "max_messages": max_messages},
                timeout=timeout,
            )
        except Exception as exc:
            # pull 等待超时并非订阅故障：返回空列表，由外层短退避继续下一轮
            if "DeadlineExceeded" in type(exc).__name__ or "RetryError" in type(exc).__name__:
                return []
            raise self._wrap(exc, "pull") from exc
        messages: list[WakeMessage] = []
        # 逐条归一 received_messages：delivery_attempt 优先 proto 字段，缺失时看 attributes
        for received in getattr(response, "received_messages", []) or []:
            message = received.message
            attributes = dict(getattr(message, "attributes", {}) or {})
            attempt_raw = getattr(message, "delivery_attempt", None)
            if attempt_raw in (None, 0, "0"):
                attempt_raw = attributes.get("delivery_attempt", 0)
            try:
                attempt = int(attempt_raw or 0)
            except (TypeError, ValueError):
                attempt = 0
            messages.append(
                WakeMessage(
                    ack_id=str(received.ack_id),
                    message_id=str(message.message_id),
                    data=bytes(message.data or b""),
                    attributes=attributes,
                    delivery_attempt=attempt,
                )
            )
        return messages

    def acknowledge(self, ack_ids: list[str]) -> None:
        """确认一组 ack_id；空列表直接返回，其他异常归类抛出由工作器处理。"""
        if not ack_ids:
            return
        try:
            self._subscriber.acknowledge(
                request={"subscription": self._subscription_path(), "ack_ids": list(ack_ids)}
            )
        except Exception as exc:
            raise self._wrap(exc, "acknowledge") from exc

    def modify_ack_deadline(self, ack_id: str) -> None:
        """延长单条消息的 ack 期限到 ACK_DEADLINE_SECONDS（60 秒）。"""
        try:
            self._subscriber.modify_ack_deadline(
                request={
                    "subscription": self._subscription_path(),
                    "ack_ids": [ack_id],
                    "ack_deadline_seconds": ACK_DEADLINE_SECONDS,
                }
            )
        except Exception as exc:
            raise self._wrap(exc, "modify_ack_deadline") from exc

    def get_subscription_info(self) -> dict[str, Any]:
        """只读读取订阅配置：死信主题、最大投递次数、保留期与主题路径。"""
        try:
            subscription = self._subscriber.get_subscription(
                request={"subscription": self._subscription_path()}
            )
        except Exception as exc:
            raise self._wrap(exc, "get_subscription") from exc
        dead_letter_topic = ""
        max_attempts = 0
        policy = getattr(subscription, "dead_letter_policy", None)
        # 未配置死信策略时 policy 为空，返回空主题让预检记 dlq.missing
        if policy is not None:
            dead_letter_topic = str(getattr(policy, "dead_letter_topic", "") or "")
            max_attempts = int(getattr(policy, "max_delivery_attempts", 0) or 0)
        retention = 0
        duration = getattr(subscription, "message_retention_duration", None)
        if duration is not None:
            try:
                retention = int(duration.total_seconds())
            except Exception:
                # 部分实现只给 protobuf Duration 的 seconds 字段
                retention = int(getattr(duration, "seconds", 0) or 0)
        return {
            "dead_letter_topic": dead_letter_topic,
            "max_delivery_attempts": max_attempts,
            "retention_seconds": retention,
            "topic": str(getattr(subscription, "topic", "") or ""),
        }
```
条件：见卡头前提；需桶级 `roles/storage.objectViewer` 与 `roles/storage.objectCreator`（`storage.objects.get`/`create`）及订阅级 `roles/pubsub.subscriber`；`retention_seconds` 在无权限读取 `get_subscription` 时由预检降级为警告；`pull_wakeups` 需 `<PULL_TIMEOUT>` 在 1–60 秒；结果对象创建遇 412 转 `PreconditionFailed` 由工作器按幂等处理。
检测/噪声：`result_exists`/`upload_result` 产生 `storage.objects.get`/`create` 审计与 GCS 访问日志记录；大结果流式上传表现为一次 `storage.objects.create` 或 resumable 会话对应的对象写入（按 `content-type` 与对象大小可识别）；`pull` 周期性产生 `pull_message_operation_count`，`modify_ack_deadline` 对应 `ModifyAckDeadline` 调用（Pub/Sub 数据面审计支持有限），`acknowledge` 对应 `Acknowledge`。

### 8. 自检用内存桩：FakeCloudPort 与 MemoryStateStore

本段实现 `--selftest` 使用的内存桩：`FakeCloudPort` 模拟 GCS 对象存储（对象表、ETag/generation 递增、按 `etag`/`generation` 条件下载、`if_generation_match=0` 条件创建、可注入上传失败次数、流式判定）与 Pub/Sub 订阅（可见队列、in-flight、ack、`modify_ack_deadline` 记录、`expire_inflight` 重投与超过 `max_attempts` 转死信列表），并记录所有调用参数供断言；`MemoryStateStore` 提供与 `StateStore` 相同接口但不读写磁盘。桩的字段名与 `GoogleCloudPort` 返回值一一对应，便于对照真实行为。

```python
# gcs_pubsub_channel.py 第 8/12 段（上）：FakeBlob/FakeMessage 与 FakeCloudPort 对象/条件读写
@dataclass
class FakeBlob:
    """内存对象：正文、ETag、generation 与写入时计算的 md5/crc32c 元数据。"""

    data: bytes
    etag: str
    generation: int
    md5_hash: str
    crc32c: str


@dataclass
class FakeMessage:
    """内存 Pub/Sub 消息：投递次数随重投递增，超过阈值进入 dead_letters。"""

    message_id: str
    data: bytes
    attributes: dict[str, str]
    delivery_attempt: int = 0
    ack_id: str = ""


class FakeCloudPort:
    """内存模拟 GCS 条件读写 + Pub/Sub pull/ack/deadline/死信；只供 --selftest 使用。"""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.objects: dict[str, FakeBlob] = {}
        self._etag_seq = 0
        self._generation_seq = 0
        self._ack_seq = 0
        self.list_calls: list[dict[str, Any]] = []
        self.downloads: list[str] = []
        self.uploads: list[dict[str, Any]] = []
        self.acked: list[str] = []
        self.extended: list[str] = []
        self.pull_calls: list[dict[str, Any]] = []
        self.dead_letters: list[str] = []
        # 注入项：>0 时下一次 upload_result 失败并递减，用于模拟瞬态上传错误
        self.fail_upload_times = 0
        self.max_attempts = DEFAULT_MAX_DELIVERY_ATTEMPTS
        # 订阅预检信息默认指向配置中的死信主题并带 5 次阈值
        self.subscription_info: dict[str, Any] = {
            "dead_letter_topic": f"projects/{cfg['project_id']}/topics/{cfg['dlq_topic']}",
            "max_delivery_attempts": DEFAULT_MAX_DELIVERY_ATTEMPTS,
            "retention_seconds": 604_800,
            "topic": f"projects/{cfg['project_id']}/topics/{cfg['topic']}",
        }
        self._visible: list[FakeMessage] = []
        self._inflight: dict[str, FakeMessage] = {}

    def connect(self) -> None:
        """桩连接：只发一条 adc.ready 日志，不做任何网络或 SDK 操作。"""
        log_event("INFO", "adc.ready", EXIT_OK, "credentials ready type=fake storage_emulator=1 pubsub_emulator=1")

    def _next_etag(self) -> str:
        """生成递增 ETag 字符串，模拟对象每次覆盖后 ETag 变化。"""
        self._etag_seq += 1
        return f"e{self._etag_seq}"

    def _next_generation(self) -> int:
        """生成递增 generation 整数，模拟 GCS 对象版本号单调递增。"""
        self._generation_seq += 1
        return self._generation_seq

    def put_object(self, name: str, data: bytes) -> FakeBlob:
        """写入新对象或覆盖已有对象，自动生成新 ETag/generation 与真实摘要元数据。"""
        blob = FakeBlob(
            data=data,
            etag=self._next_etag(),
            generation=self._next_generation(),
            md5_hash=md5_b64(data),
            crc32c=crc32c_b64(data),
        )
        self.objects[name] = blob
        return blob

    def corrupt_object(self, name: str) -> None:
        """翻转对象首字节但保留旧 ETag/generation/摘要，模拟下载内容与元数据不一致。"""
        blob = self.objects[name]
        # 首字节取反保证内容变化，摘要仍为写入时的值
        mutated = bytes([blob.data[0] ^ 0xFF]) + blob.data[1:] if blob.data else b"\x00"
        self.objects[name] = FakeBlob(mutated, blob.etag, blob.generation, blob.md5_hash, blob.crc32c)

    def bump_etag(self, name: str) -> None:
        """只更换 ETag 不改正文，模拟列出后下载前对象被并发改写。"""
        blob = self.objects[name]
        self.objects[name] = FakeBlob(blob.data, self._next_etag(), blob.generation, blob.md5_hash, blob.crc32c)

    @staticmethod
    def _ref_from(name: str, blob: FakeBlob) -> ObjectRef:
        """把内存对象转换为 ObjectRef，字段与 GoogleCloudPort._object_ref 对齐。"""
        return ObjectRef(
            name=name,
            etag=blob.etag,
            generation=blob.generation,
            size=len(blob.data),
            md5_hash=blob.md5_hash,
            crc32c=blob.crc32c,
        )

    def list_inbox(self, start_offset: str) -> list[ObjectRef]:
        """记录 start_offset 并按字典序返回前缀下对象（start_offset 含边界）。"""
        prefix = inbox_prefix(self.cfg["prefix"])
        self.list_calls.append({"prefix": prefix, "start_offset": start_offset})
        # 名称排序模拟 GCS 列表顺序；空 start_offset 表示从头开始
        names = sorted(
            name
            for name in self.objects
            if name.startswith(prefix) and (not start_offset or name >= start_offset)
        )
        return [self._ref_from(name, self.objects[name]) for name in names[:100]]

    def lookup_inbox(self, task_id: str) -> ObjectRef | None:
        """按精确键查找任务对象，不存在返回 None。"""
        name = inbox_name(self.cfg["prefix"], task_id)
        blob = self.objects.get(name)
        return self._ref_from(name, blob) if blob is not None else None

    def download_inbox(self, ref: ObjectRef) -> tuple[bytes, int]:
        """按 ETag/generation 条件读取；不匹配抛 PreconditionFailed，成功记录下载键。"""
        blob = self.objects.get(ref.name)
        if blob is None:
            raise CardError(EXIT_ARG, "E_NOT_FOUND", "object missing")
        # 先核对 ETag，再核对 generation 是否在列出后变化
        if ref.etag and blob.etag != ref.etag:
            raise PreconditionFailed("etag mismatch")
        if ref.generation and blob.generation != ref.generation:
            raise PreconditionFailed("generation changed")
        self.downloads.append(ref.name)
        return blob.data, blob.generation

    def result_exists(self, task_id: str) -> bool:
        """结果对象存在性检查：对应 bucket.get_blob 的布尔结果。"""
        return outbox_name(self.cfg["prefix"], task_id) in self.objects

    def upload_result(self, task_id: str, data: bytes) -> UploadInfo:
        """条件创建结果对象：已存在抛 PreconditionFailed，按大小标记 streamed。"""
        # 注入的失败优先于条件检查，用于验证失败不确认、重投后成功
        if self.fail_upload_times > 0:
            self.fail_upload_times -= 1
            raise CardError(EXIT_NET, "E_NET", "simulated upload failure")
        name = outbox_name(self.cfg["prefix"], task_id)
        if name in self.objects:
            raise PreconditionFailed("object already exists (if_generation_match=0)")
        streamed = len(data) > STREAM_THRESHOLD_BYTES
        # 模拟 if_generation_match=0 创建：只在不存在时分配新 generation 与 ETag
        blob = FakeBlob(
            data=data,
            etag=self._next_etag(),
            generation=self._next_generation(),
            md5_hash=md5_b64(data),
            crc32c=crc32c_b64(data),
        )
        self.objects[name] = blob
        self.uploads.append({"name": name, "size": len(data), "streamed": streamed})
        return UploadInfo(generation=blob.generation, streamed=streamed)
```
```python
# gcs_pubsub_channel.py 第 8/12 段（下）：FakeCloudPort 消息/确认/死信与 MemoryStateStore
    def publish_wakeup(
        self,
        task_id: str,
        message_id: str | None = None,
        *,
        body: bytes | None = None,
        attributes: dict[str, str] | None = None,
    ) -> FakeMessage:
        """构造一条可见的 Pub/Sub 消息；未给 body 时按 task_id 生成标准唤醒 JSON。"""
        payload = (
            json.dumps(
                {"task_id": task_id, "object": inbox_name(self.cfg["prefix"], task_id)},
                separators=(",", ":"),
            ).encode("utf-8")
            if body is None
            else body
        )
        # message_id 可由调用方指定，用于验证重复投递的幂等分支
        mid = message_id or f"m{len(self._visible) + len(self._inflight) + len(self.acked) + 1:04d}"
        message = FakeMessage(message_id=mid, data=payload, attributes=dict(attributes or {}))
        self._visible.append(message)
        return message

    def pull_wakeups(self, max_messages: int, timeout: int) -> list[WakeMessage]:
        """从可见队列取最多 max_messages 条转为 in-flight，并返回 WakeMessage 快照。"""
        self.pull_calls.append({"max_messages": max_messages, "timeout": timeout})
        out: list[WakeMessage] = []
        while self._visible and len(out) < max_messages:
            message = self._visible.pop(0)
            # 每次投递分配新 ack_id，模拟服务端每次重投的新凭据
            self._ack_seq += 1
            message.ack_id = f"ack-{self._ack_seq}"
            self._inflight[message.ack_id] = message
            out.append(
                WakeMessage(
                    ack_id=message.ack_id,
                    message_id=message.message_id,
                    data=message.data,
                    attributes=dict(message.attributes),
                    delivery_attempt=message.delivery_attempt,
                )
            )
        return out

    def acknowledge(self, ack_ids: list[str]) -> None:
        """确认 in-flight 消息并记录 message_id，重复确认忽略。"""
        for ack_id in ack_ids:
            message = self._inflight.pop(ack_id, None)
            if message is not None:
                self.acked.append(message.message_id)

    def modify_ack_deadline(self, ack_id: str) -> None:
        """记录续期调用；in-flight 中不存在时同样记录，模拟异步 RPC 成功返回。"""
        self.extended.append(ack_id)

    def expire_inflight(self) -> None:
        """模拟 ack 期限到期：in-flight 消息投递次数加一并重新可见，超限转死信。"""
        # 遍历当前 in-flight 集合快照，清空后按投递次数重新分流
        pending = list(self._inflight.values())
        self._inflight.clear()
        for message in pending:
            message.delivery_attempt += 1
            if message.delivery_attempt > self.max_attempts:
                # 达到最大投递次数后由 Pub/Sub 转发到死信主题，不再对本订阅可见
                self.dead_letters.append(message.message_id)
            else:
                self._visible.append(message)

    def get_subscription_info(self) -> dict[str, Any]:
        """返回预检信息副本，供工作器核对死信主题与保留期。"""
        return dict(self.subscription_info)


class MemoryStateStore:
    """自检用内存状态存储：接口与 StateStore 一致，load 返回当前状态，save 只计数。"""

    def __init__(self) -> None:
        self.state = ChannelState()
        self.saves = 0

    def load(self) -> ChannelState:
        """返回内存中的当前状态（不读磁盘）。"""
        return self.state

    def save(self) -> None:
        """记录保存次数（不写磁盘）。"""
        self.saves += 1
```
条件：见卡头前提；仅 `--selftest` 使用本段桩对象；`expire_inflight` 只在超过 `max_attempts` 时把消息移入 `dead_letters`（与 Pub/Sub 死信策略一致），桩不模拟网络延迟、签名或真实 ACL，因此不能替代隔离靶场的云端实测。
检测/噪声：本段为纯内存代码，不产生网络、文件或进程事件；桩记录的 `list_calls`/`downloads`/`uploads`/`acked`/`extended`/`dead_letters` 只存在于自检进程内存，用于断言调用顺序与参数。

### 9. ChannelWorker：预检、确认辅助与单任务处理

本段实现 `ChannelWorker` 的初始化与预检（调用 `port.connect()` 建立凭据/客户端，再读订阅信息核对死信主题、最大投递次数与保留期）、确认与状态保存辅助（`_ack`/`_save_state`/`_remember_and_ack`/`_record_and_ack`/`_stage_failed`/`_upload_result`）以及核心 `_process_task`：按「状态去重 → `if_etag_match` 条件下载 → `md5_hash`/`crc32c` 校验 → 任务解析（拒绝则写结果并确认）→ 结果存在性去重 → 执行（长任务通过 `extend_ack` 调用 `modify_ack_deadline`）→ 条件创建结果对象 → 记录状态 → 确认」的固定顺序处理单个任务，任何瞬态失败都返回 False 且不确认消息；权限类错误直接向上抛出。

```python
# gcs_pubsub_channel.py 第 9/12 段（上）：ChannelWorker 初始化、预检与确认/状态辅助
class ChannelWorker:
    """单消费者工作器：预检订阅、处理唤醒与收件箱对象，保证结果与状态先落盘再确认。"""

    def __init__(
        self,
        cfg: dict[str, Any],
        port: Any,
        store: Any,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self.port = port
        self.store = store
        self.state: ChannelState = store.state
        self.sleep_fn = sleep_fn
        # 预检前使用默认 5 次阈值，预检读到订阅配置后更新
        self.max_attempts = DEFAULT_MAX_DELIVERY_ATTEMPTS
        self.backoff = 1.0
        self.consecutive_errors = 0

    def preflight(self) -> None:
        """建立适配器并只读核对订阅死信配置；权限不足读取元数据时降级为警告。"""
        # connect 在真实适配器里延迟导入 SDK、核对 ADC 类型并初始化客户端
        self.port.connect()
        try:
            info = self.port.get_subscription_info()
        except CardError as exc:
            # 最小角色若缺少 pubsub.subscriptions.get，不因预检失败退出，按默认阈值继续
            if exc.code == EXIT_PERM:
                log_event(
                    "WARN",
                    "sub.preflight_denied",
                    EXIT_PERM,
                    "subscription metadata read denied; using default max attempts",
                    err=f"{exc.short}: {exc}",
                )
                return
            raise
        # 最大投递次数必须在 1-100，否则回落默认值
        attempts = int(info.get("max_delivery_attempts") or DEFAULT_MAX_DELIVERY_ATTEMPTS)
        self.max_attempts = attempts if 1 <= attempts <= 100 else DEFAULT_MAX_DELIVERY_ATTEMPTS
        # 期望死信主题全路径，与配置中的 <DLQ_TOPIC> 对齐
        expected = f"projects/{self.cfg['project_id']}/topics/{self.cfg['dlq_topic']}"
        dead_letter = str(info.get("dead_letter_topic") or "")
        if not dead_letter:
            log_event("WARN", "dlq.missing", EXIT_ARG, "subscription has no dead_letter_policy; failed messages will not be routed to DLQ")
        elif dead_letter != expected:
            log_event("WARN", "dlq.mismatch", EXIT_ARG, f"dead letter topic mismatch expected={expected} actual={dead_letter}")
        else:
            log_event("INFO", "dlq.configured", EXIT_OK, f"dead letter topic ok max_delivery_attempts={self.max_attempts}")
        # 保留期低于 1 小时给出警告（重投窗口过短时失败消息可能早于处理被清理）
        retention = int(info.get("retention_seconds") or 0)
        healthy = retention >= 3600
        log_event(
            "INFO" if healthy else "WARN",
            "sub.preflight",
            EXIT_OK if healthy else EXIT_ARG,
            f"subscription preflight retention_seconds={retention} max_delivery_attempts={self.max_attempts}",
        )

    def _ack(self, ack_id: str | None, task_id: str, reason: str) -> None:
        """确认一条消息；权限错误向上抛出，其他失败只记 WARN 由重投幂等去重。"""
        # 扫描路径没有 ack_id，直接返回不调用 Pub/Sub
        if not ack_id:
            return
        try:
            self.port.acknowledge([ack_id])
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            log_event("WARN", "ack.failed", EXIT_NET, f"acknowledge failed; redelivery dedupes reason={reason}", task_id=task_id, err=f"{exc.short}: {exc}")
            return
        log_event("INFO", "msg.acked", EXIT_OK, f"acknowledged reason={reason}", task_id=task_id)

    def _save_state(self, task_id: str) -> bool:
        """保存状态文件；失败时权限错误上抛，其他错误记 WARN 并返回 False 阻止确认。"""
        try:
            self.store.save()
            return True
        except CardError as exc:
            log_event("WARN", "state.save_failed", exc.code, "state save failed; message left unacked", task_id=task_id, err=f"{exc.short}: {exc}")
            if exc.code == EXIT_PERM:
                raise
            return False

    def _remember_and_ack(self, message_id: str, ack_id: str | None, task_id: str, reason: str) -> None:
        """只记录 message_id 并保存状态后确认（用于消息去重与毒丸拒绝路径）。"""
        if message_id:
            self.state.remember_message(message_id)
        # 状态保存失败不确认，重投时可再次走幂等分支
        if not self._save_state(task_id):
            return
        self._ack(ack_id, task_id, reason)

    def _record_and_ack(
        self,
        task_id: str,
        etag: str,
        generation: int,
        message_id: str,
        ack_id: str | None,
        reason: str,
    ) -> None:
        """记录任务与消息幂等状态并原子保存，保存成功后才确认消息。"""
        # 任务映射用于后续收件箱扫描按 ETag/generation 去重
        self.state.remember_task(task_id, etag, generation)
        if message_id:
            self.state.remember_message(message_id)
        # 状态未落盘不确认，重投时用 task_matches/result_exists 再次收敛
        if not self._save_state(task_id):
            return
        self._ack(ack_id, task_id, reason)

    def _stage_failed(self, task_id: str, attempt: int, event: str, short: str, message: str) -> None:
        """记录阶段失败；达到最大投递次数时改记 dlq.alert，提示消息将留待死信路由。"""
        if attempt >= self.max_attempts:
            log_event("WARN", "dlq.alert", EXIT_NET, f"delivery_attempt={attempt} reached max={self.max_attempts}; left unacked for DLQ routing", task_id=task_id, err=f"E_NET: {short}")
            return
        log_event("WARN", event, EXIT_NET, message, task_id=task_id, err=f"{short}: {message}")

    def _upload_result(self, task_id: str, data: bytes, attempt: int) -> bool:
        """条件创建结果对象；412 视为已落盘，其他 CardError 按瞬态失败返回 False。"""
        try:
            info = self.port.upload_result(task_id, data)
        except PreconditionFailed:
            # if_generation_match=0 失败说明结果对象已存在，按幂等继续记录与确认
            log_event("INFO", "result.exists", EXIT_OK, "result object already exists; treating as persisted", task_id=task_id)
            return True
        except CardError as exc:
            # 权限错误会改变运行条件，直接向上抛出使进程退出 4
            if exc.code == EXIT_PERM:
                raise
            self._stage_failed(task_id, attempt, "result.failed", exc.short, "result upload failed; message left unacked")
            return False
        log_event(
            "DEBUG",
            "result.uploaded",
            EXIT_OK,
            f"result object written generation={info.generation} streamed={int(info.streamed)}",
            task_id=task_id,
            bytes=len(data),
        )
        return True
```
```python
# gcs_pubsub_channel.py 第 9/12 段（下）：ChannelWorker 单任务处理（_process_task）
    def _process_task(
        self,
        task_id: str,
        ref: ObjectRef,
        *,
        ack_id: str | None,
        message_id: str,
        attempt: int,
    ) -> bool:
        """处理单个任务对象；返回 True 表示扫描游标可推进，False 表示瞬态失败需下轮重试。"""
        # 1) 已处理任务且 ETag/generation 未变：按状态去重，必要时补确认消息
        if self.state.task_matches(task_id, ref.etag, ref.generation):
            log_event("INFO", "task.dedup", EXIT_OK, "task already processed with same etag/generation", task_id=task_id)
            self._remember_and_ack(message_id, ack_id, task_id, "task_dedup")
            return True
        # 2) 条件下载：if_etag_match 不匹配（412）说明对象已换版本，下轮再取
        try:
            data, generation = self.port.download_inbox(ref)
        except PreconditionFailed as exc:
            log_event("INFO", "task.not_modified", EXIT_OK, "object changed before download; retry on next listing or delivery", task_id=task_id, err=f"E_VERIFY: {exc}")
            return True
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            self._stage_failed(task_id, attempt, "task.download_failed", exc.short, "download failed; message left unacked")
            return False
        # 3) 完整性校验：以列出时的 md5_hash/crc32c 对照下载内容，失败不执行不写结果
        try:
            digest_kind = verify_object_digest(data, ref.md5_hash, ref.crc32c)
        except DigestMismatch as exc:
            log_event("WARN", "task.verify_failed", EXIT_VERIFY, "digest mismatch; task not executed", task_id=task_id, err=f"E_VERIFY: {exc}")
            # 达到最大投递次数时额外告警，消息不确认将留待死信主题
            if attempt >= self.max_attempts:
                log_event("WARN", "dlq.alert", EXIT_NET, f"delivery_attempt={attempt} reached max={self.max_attempts}; left for DLQ routing", task_id=task_id, err="E_NET: E_VERIFY")
            return True
        # 4) 解析受限任务；非法任务写拒绝结果并确认，避免毒丸任务阻塞订阅
        try:
            task = parse_task(data, task_id)
        except TaskRejected as rejected:
            result_bytes = build_result(task_id, rejected.rc, rejected.short, rejected.message)
            if not self._upload_result(task_id, result_bytes, attempt):
                return False
            log_event("WARN", "task.rejected", rejected.rc, f"task rejected short={rejected.short}", task_id=task_id, err=f"{rejected.short}: {rejected.message}")
            self._record_and_ack(task_id, ref.etag, generation, message_id, ack_id, "task_rejected")
            return True
        # 5) 结果对象已存在（历史成功或并发写入）：GCS 条件创建去重，跳过执行
        try:
            result_present = self.port.result_exists(task_id)
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            self._stage_failed(task_id, attempt, "result.exists_check_failed", exc.short, "result existence check failed")
            return False
        if result_present:
            log_event("INFO", "task.dedup", EXIT_OK, "result object already exists; skipped execution", task_id=task_id)
            self._record_and_ack(task_id, ref.etag, generation, message_id, ack_id, "result_exists")
            return True
        # 6) 执行期间的长任务通过 modify_ack_deadline 延长 ack 期限
        extend_cb: Callable[[], None] | None = None
        if ack_id:
            def extend_cb() -> None:
                """向 Pub/Sub 续期当前消息的 ack 期限；失败只记 WARN 不中断执行。"""
                try:
                    self.port.modify_ack_deadline(ack_id)
                    log_event("DEBUG", "ack.extended", EXIT_OK, "ack deadline extended", task_id=task_id)
                except CardError as exc:
                    # 权限问题使进程退出；其他错误留给幂等重投吸收
                    if exc.code == EXIT_PERM:
                        raise
                    log_event("WARN", "ack.extend_failed", EXIT_NET, "modify_ack_deadline failed", task_id=task_id, err=f"{exc.short}: {exc}")
        started = time.monotonic()
        outcome = execute_task(task, extend_ack=extend_cb, sleep_fn=self.sleep_fn)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        # 7) 写结果（if_generation_match=0）；成功后先保存状态再确认消息
        result_bytes = build_result(task_id, outcome.rc, outcome.err, outcome.data)
        if not self._upload_result(task_id, result_bytes, attempt):
            return False
        log_event(
            "INFO",
            "result.persisted",
            EXIT_OK,
            f"result written task_rc={outcome.rc} digest={digest_kind} elapsed_ms={elapsed_ms}",
            task_id=task_id,
            bytes=len(result_bytes),
            duration_ms=elapsed_ms,
        )
        self._record_and_ack(task_id, ref.etag, generation, message_id, ack_id, "result_persisted")
        return True
```
条件：见卡头前提；本段在 `--run` 与 `--selftest` 共用；`preflight` 在真实适配器下需 ADC 与订阅读取权限，权限不足时阅读订阅元数据只记警告，其余错误向上抛出；瞬态下载/上传/状态失败返回 False 且不确认消息，权限错误使进程退出 4。
检测/噪声：成功路径依次产生 `result.persisted`（带 `bytes`/`duration_ms`）与 `msg.acked` 自产日志；失败路径产生 `task.verify_failed`/`task.rejected`/`result.failed`/`task.dedup`/`dlq.alert`/`ack.failed` 等事件；云端对应 `storage.objects.get`/`create` 与 Pub/Sub `Acknowledge`/`ModifyAckDeadline`，本段不直接写文件，状态文件写入由 `_save_state` 触发。

### 10. ChannelWorker：唤醒消息处理、收件箱扫描与轮询主循环

本段续写 `ChannelWorker` 后半部分：`process_wake_message` 先按 `message_id` 幂等检查，再以 `delivery_attempt` 判定死信阈值，解析唤醒 JSON（毒丸消息按 `msg.rejected` 确认），用 `lookup_inbox` 定位对象后交给 `_process_task`，对象缺失但结果已存在时按去重确认；`scan_inbox` 按 `start_offset` 遍历 `list_blobs` 结果、跳过非法名称对象、在瞬态失败处停止且不推进游标；`run_cycle` 合并「一次 pull + 一次收件箱扫描」；`run` 实现指数退避、连续 8 轮失败退出 2 与 Ctrl+C 保存退出 0。

```python
# gcs_pubsub_channel.py 第 10/12 段：ChannelWorker：唤醒消息处理、收件箱扫描与轮询主循环
    # 以下方法均属于 ChannelWorker（续上段类定义）
    def process_wake_message(self, msg: WakeMessage) -> None:
        """处理一条 Pub/Sub 唤醒消息：幂等检查、投递次数判定、对象定位、任务处理与确认。"""
        # 1) message_id 幂等：重复投递直接确认，避免重复执行
        if self.state.seen_message(msg.message_id):
            log_event("INFO", "msg.dedup", EXIT_OK, "message_id already handled")
            self._remember_and_ack(msg.message_id, msg.ack_id, "", "message_dedup")
            return
        # 2) delivery_attempt 兜底：优先 proto 字段，缺失时读 attributes
        attempt = msg.delivery_attempt
        if attempt <= 0:
            raw_attempt = msg.attributes.get("delivery_attempt", "")
            try:
                attempt = int(raw_attempt) if raw_attempt != "" else 0
            except ValueError:
                attempt = 0
        # 3) 超过最大投递次数不再执行也不确认，交由死信策略处理
        if attempt > self.max_attempts:
            log_event("WARN", "dlq.alert", EXIT_NET, f"delivery_attempt={attempt} exceeds max={self.max_attempts}; left for DLQ", err="E_NET: delivery_attempt exceeds max")
            return
        # 4) 解析唤醒消息体：{"task_id":"<16hex>","object":"<PREFIX>/in/<TASK_ID>"}
        task_id = ""
        try:
            text = msg.data.decode("utf-8")
            if text.startswith("\ufeff"):
                raise ValueError("BOM not allowed")
            body = strict_json_loads(text)
            if not isinstance(body, dict):
                raise ValueError("message body must be object")
            candidate = body.get("task_id")
            if not valid_task_id(candidate):
                raise ValueError("task_id must be 16 lowercase hex")
            task_id = str(candidate)
            object_name = body.get("object")
            # object 字段可选，但出现时必须与 task_id 推导出的对象键一致
            if object_name is not None and object_name != inbox_name(self.cfg["prefix"], task_id):
                raise ValueError("object key does not match task_id")
        except (UnicodeDecodeError, ValueError) as exc:
            # 毒丸消息：记录后确认，防止无限重投；错误文本只含固定校验短语
            log_event("WARN", "msg.rejected", EXIT_ARG, "malformed wakeup body acknowledged as poison", err=f"E_ARG: {exc}")
            self._remember_and_ack(msg.message_id, msg.ack_id, "", "msg_rejected")
            return
        # 5) 对象定位：不存在时检查结果是否已落盘，否则保留消息等重投
        try:
            ref = self.port.lookup_inbox(task_id)
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            self._stage_failed(task_id, attempt, "wake.lookup_failed", exc.short, "inbox lookup failed; message left unacked")
            return
        if ref is None:
            try:
                result_present = self.port.result_exists(task_id)
            except CardError as exc:
                if exc.code == EXIT_PERM:
                    raise
                self._stage_failed(task_id, attempt, "wake.lookup_failed", exc.short, "result existence check failed")
                return
            if result_present:
                log_event("INFO", "task.dedup", EXIT_OK, "result already exists for wakeup without inbox object", task_id=task_id)
                self._record_and_ack(task_id, "", 0, msg.message_id, msg.ack_id, "result_exists")
                return
            # 对象尚未到达或已被清理：不确认消息，等待重投；达到阈值记 dlq.alert
            self._stage_failed(task_id, attempt, "task.missing_object", "E_NOT_FOUND", "inbox object not found; message left unacked")
            return
        # 6) 交给统一的单任务处理；返回值对唤醒路径无额外含义
        self._process_task(task_id, ref, ack_id=msg.ack_id, message_id=msg.message_id, attempt=attempt)

    def scan_inbox(self) -> int:
        """按 start_offset 列出收件箱并处理新对象；返回本轮游标推进的对象数。"""
        prefix = inbox_prefix(self.cfg["prefix"])
        try:
            refs = self.port.list_inbox(self.state.last_name)
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            # 列表失败由 run 的退避逻辑处理：记录后向上抛出计入连续错误
            self._stage_failed("", 0, "inbox.list_failed", exc.short, "list_blobs failed")
            raise
        advanced = 0
        cursor_changed = False
        for ref in refs:
            # 防御性核对：结果必须同时满足前缀与 start_offset 下界
            if not ref.name.startswith(prefix):
                break
            if self.state.last_name and ref.name < self.state.last_name:
                continue
            task_id = parse_task_id_from_name(self.cfg["prefix"], ref.name)
            if task_id is None:
                # 非法名称对象不下载，推进游标避免长期阻塞后续任务
                log_event("WARN", "inbox.skipped", EXIT_ARG, f"unexpected inbox name skipped len={len(ref.name)}", err="E_ARG: inbox name is not <PREFIX>/in/<16hex>")
                self.state.last_name = ref.name
                cursor_changed = True
                advanced += 1
                continue
            proceed = self._process_task(task_id, ref, ack_id=None, message_id="", attempt=0)
            if not proceed:
                # 瞬态失败停在当前对象：游标不越过它，下一轮从同一位置重试
                break
            # 成功、去重、毒丸拒绝或纯校验失败都推进游标（start_offset 含边界，下轮重列时去重）
            self.state.last_name = ref.name
            cursor_changed = True
            advanced += 1
        if cursor_changed and not self._save_state(""):
            # 状态保存失败时游标可能回退，靠 processed 去重与 result_exists 兜底
            pass
        return advanced

    def run_cycle(self) -> tuple[int, int]:
        """执行一轮：一次 pull 拉取唤醒并逐条处理，再执行一次收件箱扫描。"""
        msgs = self.port.pull_wakeups(PULL_MAX_MESSAGES, self.cfg["pull_timeout"])
        for msg in msgs:
            self.process_wake_message(msg)
        scanned = self.scan_inbox()
        return len(msgs), scanned

    def _save_cursor(self) -> None:
        """保存当前状态（含游标）；失败按 _save_state 的规则告警，权限错误上抛。"""
        self._save_state("")

    def run(self, max_polls: int) -> int:
        """运行轮询主循环；max_polls>0 时最多执行 N 轮，Ctrl+C 保存状态后返回 0。"""
        cycles = 0
        try:
            # max_polls<=0 表示持续轮询到人工中断
            while max_polls <= 0 or cycles < max_polls:
                cycles += 1
                try:
                    wakes, scanned = self.run_cycle()
                    # 本轮成功：清零连续错误计数与退避
                    self.consecutive_errors = 0
                    self.backoff = 1.0
                except CardError as exc:
                    # 权限错误不可恢复，直接向上抛出使进程退出 4
                    if exc.code == EXIT_PERM:
                        raise
                    self.consecutive_errors += 1
                    log_event("WARN", "poll.backoff", exc.code, f"cycle failed consecutive_errors={self.consecutive_errors}", err=f"{exc.short}: {exc}")
                    # 连续 8 轮失败视为远端不可用，退出 2
                    if self.consecutive_errors >= 8:
                        raise
                    # 指数退避，单次等待不超过 30 秒
                    self.sleep_fn(min(self.backoff, 30.0))
                    self.backoff = min(self.backoff * 2.0, 30.0)
                    continue
                log_event("DEBUG", "poll.tick", EXIT_OK, f"cycle done wakes={wakes} scanned={scanned}")
                # 本轮既无唤醒也无新对象时短退避 1 秒，避免空订阅时忙等
                if wakes == 0 and scanned == 0:
                    self.sleep_fn(1.0)
        except KeyboardInterrupt:
            # 人工中断：保存游标与已处理状态后正常退出
            self._save_cursor()
            log_event("INFO", "poll.stop", EXIT_OK, "interrupted; state saved")
            return EXIT_OK
        self._save_cursor()
        log_event("INFO", "poll.done", EXIT_OK, f"polling finished cycles={cycles}")
        return EXIT_OK
```
条件：见卡头前提；`run_cycle` 每轮固定一次 `pull` 与一次 `list_blobs`，`max_polls=1` 即一轮；`--selftest` 用假 `sleep_fn` 使空转退避不真实等待；`pull`/`list_blobs` 连续失败 8 轮退出 2，权限错误退出 4 或 3；Ctrl+C 时保存状态并退出 0。
检测/噪声：轮询循环产生周期性的 Pub/Sub `Pull` 调用与 GCS `storage.objects.list` 调用（Cloud Audit Logs 数据访问 `storage.objects.list`，GCS 访问日志可见 `GET /storage/v1/b/<BUCKET>/o?prefix=...&startOffset=...` 类请求）；空轮询为 `poll.tick`（DEBUG，默认不落盘），退避为 `poll.backoff`（WARN），结束时 `poll.done`/`poll.stop`（INFO）。

### 11. 自检前段：断言辅助、配置/参数/摘要/任务模型与执行器

本段开始 `run_selftest`：定义 `_check`、`_expect_card_error`、`_expect_digest_mismatch`、`_task_body` 四个断言辅助，并把日志接到内存 `sink`；随后验证四层配置合并与来源错误归类、占位符与模拟器边界校验、`parse_args` 模式/数值错误、CRC32C 标准校验值与 MD5 夹具、`verify_object_digest` 的 MD5→CRC32C 回退与缺失拒绝、`parse_task` 各类拒绝分支、`execute_task` 的 `slow` 续期节奏（45 秒 → 20+20+5，三次 `extend_ack`）以及日志脱敏与 `task_id` 归一。

```python
# gcs_pubsub_channel.py 第 11/12 段：自检前段：断言辅助、配置/参数/摘要/任务模型与执行器
_CHECK_COUNT = 0


def _check(cond: bool, message: str) -> None:
    """断言条件成立；失败抛 CardError(3,"E_VERIFY")，由 main 记录 fatal 并退出 3。"""
    global _CHECK_COUNT
    if not cond:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"selftest assertion failed: {message}")
    _CHECK_COUNT += 1


def _expect_card_error(fn: Callable[[], Any], code: int, short: str, label: str) -> None:
    """断言调用抛出指定退出码与短码的 CardError，并给出可读标签。"""
    try:
        fn()
    except CardError as exc:
        _check(exc.code == code and exc.short == short, f"{label}: expected {short}({code}) got {exc.short}({exc.code})")
        return
    _check(False, f"{label}: expected CardError not raised")


def _expect_digest_mismatch(fn: Callable[[], Any], label: str) -> None:
    """断言调用抛出 DigestMismatch。"""
    try:
        fn()
    except DigestMismatch:
        return
    _check(False, f"{label}: expected DigestMismatch")


def _task_body(task_id: str, **overrides: Any) -> bytes:
    """构造自检任务对象 JSON；overrides 可覆盖字段或注入非法值。"""
    body: dict[str, Any] = {"v": 1, "task_id": task_id, "command": "ping"}
    body.update(overrides)
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def run_selftest(cfg: dict[str, Any]) -> None:
    """纯内存自检：覆盖配置、摘要、任务、执行器、工作器顺序/重投/死信/去重与错误归类。"""
    global _CHECK_COUNT
    sink: list[dict[str, Any]] = []
    # 日志改为写入内存 sink，避免自检输出大量 JSON Lines 到 stderr
    set_log_sink(sink)
    # 自检需要观察 INFO 事件顺序，临时把阈值设为 INFO（仅影响自检阶段）
    set_log_level_from("INFO")
    _CHECK_COUNT = 0
    tid = "0f1e2d3c4b5a6978"

    # A. 四层配置合并：CLI > CSKF_* 环境变量 > JSON 字段 > 默认值
    cli = CliOptions(mode="selftest", max_polls=0, overrides={"bucket": "cli-bucket", "pull_timeout": "15"})
    merged, unknown = merge_config(
        cli,
        {"bucket": "json-bucket", "pull_timeout": 7, "extra": 1},
        {"CSKF_BUCKET": "env-bucket", "CSKF_PREFIX": "env-prefix"},
    )
    _check(merged["bucket"] == "cli-bucket", "CLI overrides env and JSON")
    _check(merged["prefix"] == "env-prefix", "env overrides default")
    _check(merged["topic"] == DEFAULTS["topic"], "default fallback")
    _check(merged["pull_timeout"] == 15, "CLI pull_timeout parsed")
    _check(unknown == 1, "unknown field count")
    # 环境变量优先于 JSON 字段，JSON 整数取值保持原类型
    merged2, unknown2 = merge_config(
        CliOptions(mode="selftest", max_polls=0),
        {"bucket": "json-bucket", "pull_timeout": 7},
        {"CSKF_BUCKET": "env-bucket"},
    )
    _check(merged2["bucket"] == "env-bucket" and merged2["pull_timeout"] == 7 and unknown2 == 0, "env over JSON")
    # 来源不同，类型错误归不同短码
    _expect_card_error(lambda: merge_config(CliOptions("selftest", 0), {"pull_timeout": "7"}, {}), 3, "E_VERIFY", "JSON pull_timeout string")
    _expect_card_error(lambda: merge_config(CliOptions("selftest", 0), {}, {"CSKF_PULL_TIMEOUT": "x"}), 3, "E_VERIFY", "env pull_timeout invalid")
    _expect_card_error(lambda: merge_config(CliOptions("selftest", 0, overrides={"pull_timeout": "x"}), {}, {}), 1, "E_ARG", "CLI pull_timeout syntax")

    # B. 占位符校验与模拟器回环边界
    base = validate_config(dict(cfg), {})
    _check(validate_config(dict(base, prefix="lab/"), {})["prefix"] == "lab", "prefix normalized")
    _expect_card_error(lambda: validate_config(dict(base, bucket="Bad_Bucket"), {}), 1, "E_ARG", "bad bucket")
    _check(validate_config(dict(base, prefix="lab/part/"), {})["prefix"] == "lab/part", "prefix trailing slash trimmed")
    _expect_card_error(lambda: validate_config(dict(base, prefix="../x"), {}), 1, "E_ARG", "prefix dotdot")
    _expect_card_error(lambda: validate_config(dict(base, dlq_topic=base["topic"]), {}), 1, "E_ARG", "dlq equals topic")
    _expect_card_error(lambda: validate_config(dict(base, state_file="../state.json"), {}), 1, "E_ARG", "state_file dotdot")
    _expect_card_error(lambda: validate_config(merge_config(CliOptions("selftest", 0, overrides={"pull_timeout": "0"}), {}, {})[0], {}), 1, "E_ARG", "pull_timeout range")
    validate_emulator_env({"STORAGE_EMULATOR_HOST": "http://127.0.0.1:4443", "PUBSUB_EMULATOR_HOST": "127.0.0.1:8681"})
    _expect_card_error(lambda: validate_emulator_env({"PUBSUB_EMULATOR_HOST": "10.0.0.5:8681"}), 1, "E_ARG", "non-loopback emulator")
    _expect_card_error(lambda: validate_emulator_env({"STORAGE_EMULATOR_HOST": "http://user:pass@127.0.0.1:4443"}), 1, "E_ARG", "emulator userinfo")

    # C. 命令行解析：模式互斥、数值语法与未知参数
    parsed = parse_args(["--run", "--max-polls", "2", "--bucket", "b123"])
    _check(parsed.mode == "run" and parsed.max_polls == 2 and parsed.overrides.get("bucket") == "b123", "parse_args run")
    _check(parse_args(["--help"]).mode == "help", "parse_args help")
    _expect_card_error(lambda: parse_args(["--run", "--selftest"]), 1, "E_ARG", "mutually exclusive modes")
    _expect_card_error(lambda: parse_args(["--run", "--max-polls", "x"]), 1, "E_ARG", "max-polls syntax")
    _expect_card_error(lambda: parse_args(["--run", "--unknown"]), 1, "E_ARG", "unknown argument")

    # D. 摘要算法：CRC32C 标准校验值 0xE3069283 与 MD5 空串夹具
    _check(crc32c(b"123456789") == 0xE3069283, "crc32c check value")
    _check(md5_b64(b"") == "1B2M2Y8AsgTpgAmY7PhCfg==", "md5 empty fixture")
    sample = b"hello gcs object"
    _check(verify_object_digest(sample, md5_b64(sample), crc32c_b64(sample)) == "md5", "md5 verify")
    _check(verify_object_digest(sample, "", crc32c_b64(sample)) == "crc32c", "crc32c fallback verify")
    _expect_digest_mismatch(lambda: verify_object_digest(sample + b"x", md5_b64(sample), ""), "md5 mismatch")
    _expect_digest_mismatch(lambda: verify_object_digest(sample, "", ""), "no digest metadata")

    # E. 任务解析与拒绝分支（任务级 rc/短码与 D02 分类一致）
    task = parse_task(_task_body(tid, command="echo", text="gcs-pubsub ok"), tid)
    _check(task.command == "echo" and task.text == "gcs-pubsub ok", "task echo parse")
    _check(parse_task(_task_body(tid, command="slow", seconds=45), tid).seconds == 45, "task slow parse")

    def rejected(body: bytes, expected: str, code: int, short: str, label: str) -> None:
        """断言 parse_task 抛 TaskRejected 且 rc/短码匹配。"""
        try:
            parse_task(body, expected)
        except TaskRejected as exc:
            _check(exc.rc == code and exc.short == short, f"{label}: expected {short}({code}) got {exc.short}({exc.rc})")
            return
        _check(False, f"{label}: TaskRejected not raised")

    rejected(b"{not json", tid, 3, "E_JSON", "task syntax")
    rejected(b"\xff\xfe", tid, 3, "E_JSON", "task non-utf8")
    rejected(_task_body(tid, v=2), tid, 3, "E_VERSION", "task version")
    rejected(_task_body("1111111111111111"), tid, 3, "E_VERIFY", "task id mismatch")
    rejected(_task_body(tid, command="shell"), tid, 3, "E_TYPE", "task command type")
    rejected(_task_body(tid, command="echo", text="x" * (MAX_ECHO_CHARS + 1)), tid, 1, "E_ARG", "task echo too long")
    rejected(_task_body(tid, command="slow", seconds=True), tid, 1, "E_ARG", "task slow bool")
    rejected(b'{"v":1,"v":1,"task_id":"0f1e2d3c4b5a6978","command":"ping"}', tid, 3, "E_JSON", "task duplicate key")

    # F. 受限执行：ping/echo 直接返回，slow 45 秒按 20+20+5 分片并续期 3 次
    sleeps: list[float] = []
    extensions: list[int] = []
    outcome = execute_task(Task(tid, "ping"))
    _check(outcome.rc == 0 and outcome.err == "E_OK" and outcome.data == "pong", "exec ping")
    outcome = execute_task(Task(tid, "echo", text="hi"), sleep_fn=sleeps.append)
    _check(outcome.data == "hi", "exec echo")
    outcome = execute_task(Task(tid, "slow", seconds=45), extend_ack=lambda: extensions.append(1), sleep_fn=sleeps.append)
    _check(sleeps == [20, 20, 5] and len(extensions) == 3, "exec slow extend cadence")

    # G. 日志脱敏与 task_id 归一（非 16 位小写十六进制落为空串）
    register_secret("lab-fake-token-12345")
    sink.clear()
    log_event("ERROR", "test.redact", 0, "value lab-fake-token-12345 end", task_id="bad")
    _check(
        len(sink) == 1 and "***" in sink[0]["msg"] and "lab-fake-token-12345" not in sink[0]["msg"] and sink[0]["task_id"] == "",
        "log redaction and task_id sanitize",
    )
```
条件：见卡头前提；本段仅内存运算，`run_selftest` 不读取配置文件、不访问网络、不写磁盘；任何断言失败抛 `CardError(3,"E_VERIFY")` 由 `main` 退出 3；自检断言的是文档核对口径的桩语义，不等价于云端实测。
检测/噪声：本段不产生网络、文件或进程行为；日志写入内存 `sink`，不落到 `stderr` 或文件。

### 12. 自检后段：工作器顺序/重投/死信/去重、入口函数与 main

本段续写 `run_selftest`：用内存 `FakeCloudPort` 与 `MemoryStateStore` 验证正常链路（`result.persisted` 严格早于 `msg.acked`、扫描去重只下载一次）、无唤醒的纯扫描任务、摘要篡改不执行不确认、上传失败不确认且重投后成功、`if_generation_match=0` 与流式上传路径、ETag 条件下载 412、结果已存在时跳过执行、`message_id` 幂等、毒丸唤醒消息确认、`slow` 任务三次续期、投递达到上限后的 `dlq.alert` 与死信分流、`start_offset` 下界含边界、远端错误归类；随后给出 `run_live`、`main` 与脚本入口。

```python
# gcs_pubsub_channel.py 第 12/12 段（上）：自检后段的工作器/死信/去重/错误归类断言
    # H. 工作器：正常顺序（结果与状态落盘早于确认）、扫描去重与无唤醒扫描
    test_cfg = validate_config(dict(cfg), {})
    prefix = test_cfg["prefix"]

    def make_worker(port: Any, store: Any = None) -> ChannelWorker:
        """构造使用假 sleep 的工作器；默认新建 MemoryStateStore。"""
        return ChannelWorker(test_cfg, port, store or MemoryStateStore(), sleep_fn=lambda _seconds: None)

    port = FakeCloudPort(test_cfg)
    worker = make_worker(port)
    worker.preflight()
    port.put_object(inbox_name(prefix, tid), _task_body(tid, command="echo", text="gcs-pubsub ok"))
    port.publish_wakeup(tid, "mid-1")
    sink.clear()
    wakes, scanned = worker.run_cycle()
    _check(wakes == 1 and scanned >= 1, "cycle pulls wakeup and scans inbox")
    _check(port.acked == ["mid-1"], "wakeup acked after result persisted")
    result_obj = json.loads(port.objects[outbox_name(prefix, tid)].data.decode("utf-8"))
    _check(
        result_obj["rc"] == 0 and result_obj["err"] == "E_OK" and result_obj["data"] == "gcs-pubsub ok" and result_obj["type"] == "result",
        "result object content",
    )
    events = [item["event"] for item in sink]
    _check("result.persisted" in events and "msg.acked" in events, "result and ack events present")
    _check(events.index("result.persisted") < events.index("msg.acked"), "ack strictly after result persisted")
    _check(len(port.downloads) == 1, "single download after scan dedup")

    # I. 无唤醒消息时由收件箱扫描处理，状态记录 ETag/generation
    tid2 = "1111111111111112"
    port.put_object(inbox_name(prefix, tid2), _task_body(tid2))
    sink.clear()
    wakes, scanned = worker.run_cycle()
    _check(wakes == 0 and scanned >= 1, "scan-only cycle")
    _check(port.result_exists(tid2), "scan-only task result written")
    blob2 = port.objects[inbox_name(prefix, tid2)]
    _check(worker.state.task_matches(tid2, blob2.etag, blob2.generation), "state records etag/generation")

    # J. 摘要篡改：不执行、不写结果、不确认唤醒消息
    tid3 = "2222222222222223"
    port.put_object(inbox_name(prefix, tid3), _task_body(tid3))
    port.corrupt_object(inbox_name(prefix, tid3))
    port.publish_wakeup(tid3, "mid-bad")
    sink.clear()
    worker.run_cycle()
    events = [item["event"] for item in sink]
    _check(not port.result_exists(tid3), "corrupted task must not produce result")
    _check("mid-bad" not in port.acked, "corrupted task message not acked")
    _check("task.verify_failed" in events, "verify_failed logged")

    # K. 上传瞬态失败：消息不确认；到期重投后成功并确认
    tid4 = "3333333333333334"
    port.put_object(inbox_name(prefix, tid4), _task_body(tid4))
    port.publish_wakeup(tid4, "mid-retry")
    port.fail_upload_times = 10
    sink.clear()
    worker.run_cycle()
    _check(not port.result_exists(tid4) and "mid-retry" not in port.acked, "failed upload leaves message unacked")
    port.fail_upload_times = 0
    port.expire_inflight()
    sink.clear()
    worker.run_cycle()
    _check(port.result_exists(tid4), "redelivered task result persisted")
    _check("mid-retry" in port.acked, "message acked after retry succeeds")

    # L. 结果条件创建与流式判断：重复创建抛 PreconditionFailed，大结果标记 streamed
    big_payload = b"x" * (STREAM_THRESHOLD_BYTES + 1024)
    upload_info = port.upload_result("5555555555555556", big_payload)
    _check(
        upload_info.streamed and len(port.objects[outbox_name(prefix, "5555555555555556")].data) == len(big_payload),
        "streaming upload path",
    )
    try:
        port.upload_result("5555555555555556", big_payload)
    except PreconditionFailed:
        pass
    else:
        _check(False, "if_generation_match=0 must reject existing object")

    # M. if_etag_match 条件下载：ETag 变化抛 PreconditionFailed；结果已存在时跳过执行
    port4 = FakeCloudPort(test_cfg)
    tid_ref = "6666666666666667"
    port4.put_object(inbox_name(prefix, tid_ref), _task_body(tid_ref))
    stale_ref = port4.lookup_inbox(tid_ref)
    _check(stale_ref is not None, "lookup returns ref")
    port4.bump_etag(inbox_name(prefix, tid_ref))
    try:
        port4.download_inbox(stale_ref)
    except PreconditionFailed:
        pass
    else:
        _check(False, "etag mismatch must raise PreconditionFailed")
    port4.put_object(outbox_name(prefix, tid_ref), b'{"v":1}')
    port4.publish_wakeup(tid_ref, "mid-exists")
    uploads_before = len(port4.uploads)
    sink.clear()
    worker4 = make_worker(port4)
    worker4.run_cycle()
    events = [item["event"] for item in sink]
    _check("mid-exists" in port4.acked and len(port4.uploads) == uploads_before, "existing result skips execution and ack")
    _check("task.dedup" in events, "result_exists dedup logged")

    # N. message_id 幂等与毒丸唤醒消息
    uploads_before = len(port.uploads)
    downloads_before = len(port.downloads)
    port.publish_wakeup(tid, message_id="mid-1")
    sink.clear()
    worker.run_cycle()
    events = [item["event"] for item in sink]
    _check("msg.dedup" in events and "mid-1" in port.acked, "duplicate message_id acked without execution")
    _check(len(port.uploads) == uploads_before and len(port.downloads) == downloads_before, "duplicate message_id skips download/upload")
    port.publish_wakeup("", message_id="mid-bad-body", body=b'{"task_id":"not-hex"}')
    sink.clear()
    worker.run_cycle()
    events = [item["event"] for item in sink]
    _check("msg.rejected" in events and "mid-bad-body" in port.acked, "poison wakeup acknowledged")

    # O. slow 长任务：三次 modify_ack_deadline 后写结果并确认
    port3 = FakeCloudPort(test_cfg)
    worker3 = make_worker(port3)
    tid_slow = "6666666666666666"
    port3.put_object(inbox_name(prefix, tid_slow), _task_body(tid_slow, command="slow", seconds=45))
    port3.publish_wakeup(tid_slow, "mid-slow")
    sink.clear()
    worker3.run_cycle()
    _check(len(port3.extended) == 3, "slow task extends ack deadline three times")
    _check("mid-slow" in port3.acked and port3.result_exists(tid_slow), "slow task completes and ack")

    # P. 死信阈值：连续失败达到最大投递次数后告警，到期转死信且从未确认
    port5 = FakeCloudPort(test_cfg)
    worker5 = make_worker(port5)
    worker5.max_attempts = DEFAULT_MAX_DELIVERY_ATTEMPTS
    tid_dlq = "7777777777777778"
    port5.put_object(inbox_name(prefix, tid_dlq), _task_body(tid_dlq))
    port5.publish_wakeup(tid_dlq, "mid-dlq")
    port5.fail_upload_times = 100
    saw_dlq_alert = False
    for _round in range(DEFAULT_MAX_DELIVERY_ATTEMPTS + 2):
        sink.clear()
        worker5.run_cycle()
        if any(item["event"] == "dlq.alert" for item in sink):
            saw_dlq_alert = True
        if port5.dead_letters:
            break
        port5.expire_inflight()
    _check(saw_dlq_alert, "dlq.alert emitted at max attempts")
    _check("mid-dlq" in port5.dead_letters and "mid-dlq" not in port5.acked, "message dead-lettered without ack")
    _check(not port5.result_exists(tid_dlq), "dead-lettered task has no result")

    # Q. start_offset 下界含边界与远端异常归类
    cursor_name = inbox_name(prefix, tid2)
    port6 = FakeCloudPort(test_cfg)
    port6.put_object(inbox_name(prefix, tid), _task_body(tid))
    port6.put_object(cursor_name, _task_body(tid2))
    refs = port6.list_inbox(cursor_name)
    _check(len(refs) == 1 and refs[0].name == cursor_name and port6.list_calls[-1]["start_offset"] == cursor_name, "start_offset lower bound inclusive")

    class ForbiddenError(Exception):
        """自检假异常：模拟 HTTP 403 权限不足。"""

        code = 403

    class NotFoundError(Exception):
        """自检假异常：模拟 HTTP 404 资源不存在。"""

        code = 404

    class FailedPreconditionError(Exception):
        """自检假异常：模拟 HTTP 412 条件请求失败。"""

        code = 412

    class UnauthenticatedError(Exception):
        """自检假异常：模拟鉴权失败（无状态码字段，靠类名分类）。"""
    class TooManyRequestsError(Exception):
        """自检假异常：模拟 HTTP 429 限流。"""

        code = 429

    class DeadlineExceededError(Exception):
        """自检假异常：模拟调用超时（无状态码字段，靠类名分类）。"""
    class ServiceUnavailableError(Exception):
        """自检假异常：模拟 HTTP 503 服务不可用。"""

        code = 503

    _check(classify_remote_error(ForbiddenError())[:2] == (4, "E_PERM"), "403 -> E_PERM")
    _check(classify_remote_error(NotFoundError())[:2] == (1, "E_NOT_FOUND"), "404 -> E_NOT_FOUND")
    _check(classify_remote_error(UnauthenticatedError())[:2] == (4, "E_AUTH"), "unauthenticated -> E_AUTH")
    _check(classify_remote_error(TooManyRequestsError())[:2] == (2, "E_RATE_LIMIT"), "429 -> E_RATE_LIMIT")
    _check(classify_remote_error(DeadlineExceededError())[:2] == (2, "E_TIMEOUT"), "deadline -> E_TIMEOUT")
    _check(classify_remote_error(ServiceUnavailableError())[:2] == (2, "E_NET"), "503 -> E_NET")
    _check(
        is_precondition_error(FailedPreconditionError()) and classify_remote_error(FailedPreconditionError())[:2] == (3, "E_VERIFY"),
        "412 precondition",
    )

    # 恢复日志输出并打印自检摘要；main 随后输出 self-check ok
    set_log_sink(None)
    print(f"selftest: {_CHECK_COUNT} checks passed; events collected={len(sink)}")
```
```python
# gcs_pubsub_channel.py 第 12/12 段（下）：run_live、main 与脚本入口
def run_live(cfg: dict[str, Any], max_polls: int) -> int:
    """--run 入口：加载状态、建立真实 GCP 适配器、预检订阅并进入轮询主循环。"""
    store = StateStore(cfg["state_file"])
    state = store.load()
    log_event("INFO", "state.load", EXIT_OK, f"processed={len(state.processed)} messages={len(state.message_ids)} has_cursor={int(bool(state.last_name))}")
    port = GoogleCloudPort(cfg)
    worker = ChannelWorker(cfg, port, store)
    worker.preflight()
    log_event("INFO", "run.start", EXIT_OK, f"max_polls={max_polls} bucket={cfg['bucket']} prefix={cfg['prefix']} subscription={cfg['subscription']}")
    return worker.run(max_polls)


def main(argv: list[str]) -> int:
    """程序入口：解析参数、加载配置（自检跳过文件）、分发 run/selftest，统一转 D02 退出码。"""
    try:
        cli = parse_args(argv)
    except CardError as exc:
        # 参数解析失败时日志级别尚未配置，按默认 INFO 输出 fatal
        log_event("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc}")
        return exc.code
    # --help 只打印用法，不读配置、不建连接、不读写状态
    if cli.mode == "help":
        print(usage_text())
        return EXIT_OK
    try:
        # --selftest 不读取配置文件，避免自检触达磁盘；--run 读取配置
        cfg, unknown = load_config(cli, read_file=(cli.mode == "run"))
        set_log_level_from(cfg["log_level"])
        if unknown:
            log_event("WARN", "config.unknown_fields", EXIT_ARG, f"ignored {unknown} unknown config field(s)")
        log_event(
            "INFO",
            "config.loaded",
            EXIT_OK,
            f"mode={cli.mode} project_id={cfg['project_id']} bucket={cfg['bucket']} prefix={cfg['prefix']} topic={cfg['topic']} subscription={cfg['subscription']} dlq_topic={cfg['dlq_topic']} pull_timeout={cfg['pull_timeout']} state_file={cfg['state_file']} log_level={cfg['log_level']}",
        )
        if cli.mode == "selftest":
            run_selftest(cfg)
            print("self-check ok")
            return EXIT_OK
        return run_live(cfg, cli.max_polls)
    except CardError as exc:
        log_event("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc}")
        return exc.code
    except KeyboardInterrupt:
        # 在 run_live 之前的中断（例如 ADC 初始化阶段）按网络类退出
        log_event("WARN", "fatal", EXIT_NET, "interrupted")
        return EXIT_NET


# 仅在作为脚本执行时进入 main；被导入时只暴露函数与常量
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；本段仅内存自检与入口编排；`--selftest` 成功时 `stdout` 输出自检摘要行与 `self-check ok`、退出码 0；`--run` 需 ADC、可读写的 `<STATE_FILE>` 与可用的 `<CONFIG_FILE>`（默认缺失可跳过），状态或配置非法退出 3、文件被拒退出 4、连续 8 轮轮询失败退出 2、Ctrl+C 保存状态退出 0。
检测/噪声：`--selftest` 不产生网络、文件、注册表或云端调用；`--run` 在 `main` 内输出 `config.loaded`/`state.load`/`run.start`/`fatal` 等自产 JSON Lines 到 `stderr`，并在此后由适配器与工作器产生 GCS/PubSub 调用与对应云端审计/访问日志。

## 预期行为与失败分支

正常链路（唤醒 + 扫描）：`pull` 取到唤醒消息 `{"task_id":"<16hex>","object":"<PREFIX>/in/<TASK_ID>"}` → `lookup_inbox` 用 `list_blobs(prefix=<键>, max_results=2)` 核对精确对象 → 状态未命中 → `download_as_bytes(if_etag_match=<ETAG>)` 取回正文并复核 generation → 核对 `md5_hash`/`crc32c` → 解析任务 → 结果对象不存在 → 执行 `ping`/`echo`/`slow` → `upload_from_string(..., if_generation_match=0)`（>128 KiB 改走 `blob.open("wb")` 分块）→ 保存 `processed`（task_id/etag/generation）、`message_ids` 与 `last_name` → `acknowledge`；同一轮的 `scan_inbox` 会再次列出边界对象，由状态去重跳过，不重复下载或上传。无唤醒消息的收件箱对象由 `scan_inbox` 处理，结果写入 `out/` 后只推进本地游标、不做任何确认（没有 `ack_id`）。

| 场景 | 预期行为或失败结果 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法文本，不读配置、不读状态、不建连接 | 0 | `E_OK` |
| `--selftest` | 纯内存桩断言全部通过，`stdout` 输出 `selftest: N checks passed; ...` 与 `self-check ok` | 0 | `E_OK` |
| 正常唤醒链路 | 条件下载、校验、执行、条件创建结果对象、保存状态后再 `acknowledge`；`result.persisted` 严格早于 `msg.acked` | 0 | `E_OK`（`result.persisted`/`msg.acked`） |
| 纯扫描链路（无唤醒） | `start_offset=last_name` 列出对象，校验并写结果，游标推进到当前对象名并保存；不调用 `acknowledge` | 0 | `E_OK`（`task.dedup`/`result.persisted`） |
| 列出后对象换版本（412/ETag 不符） | `PreconditionFailed` → `task.not_modified`，不执行、不写结果、不确认消息；下轮列出或重投时取新版本 | 0 | `task.not_modified` |
| 摘要与元数据不符或元数据缺失 | `DigestMismatch` → `task.verify_failed`（`rc=3`），不执行、不写结果、不确认消息；扫描路径推进游标防止阻塞后续对象 | 0（单任务）/ 3（直接校验失败） | `task.verify_failed`（`E_VERIFY`） |
| 任务 JSON 非法/版本不符/类型不符/ID 不符/参数越界 | 写 `rc=1` 或 `rc=3` 的拒绝结果对象（`if_generation_match=0`），保存状态并确认消息，避免毒丸循环 | 0 | `task.rejected` |
| 结果对象已存在（`get_blob` 命中） | 记 `task.dedup` 跳过执行，保存状态并确认消息 | 0 | `task.dedup` |
| 上传结果遇 412（`if_generation_match=0`） | 视为结果已落盘（`result.exists`），继续保存状态并确认消息，不覆盖已有对象 | 0 | `result.exists` |
| 下载/上传/存在性检查瞬态失败 | 记 `task.download_failed`/`result.failed`/`result.exists_check_failed`，不确认消息；等 `ack_deadline` 到期重投；同一任务重复执行由幂等去重收敛 | 0（单任务重试） | 对应事件（`E_NET`/`E_INTERNAL` 等） |
| 状态保存失败 | 记 `state.save_failed`，不确认消息；权限错误上抛退出 4，其他错误等重投后用 `result_exists` 重新确认 | 2 或 4 | `E_INTERNAL` / `E_PERM` |
| `slow` 长任务（>40 秒） | 每 20 秒调用 `modify_ack_deadline(ack_deadline_seconds=60)`，每次成功记 `ack.extended`（DEBUG） | 0 | `E_OK` |
| `message_id` 重复或重投已完成任务 | 已见 `message_id` 记 `msg.dedup` 直接确认；已完成任务可按状态、`result_exists` 或上传 412 去重 | 0 | `msg.dedup`/`task.dedup` |
| 唤醒消息体非法（非 UTF-8、非对象、task_id 非 16 位十六进制、object 不匹配） | 记 `msg.rejected`（`E_ARG`），记录 `message_id` 后确认消息，避免毒丸无限重投 | 0 | `msg.rejected` |
| 唤醒指向的对象不存在但结果已存在 | 记 `task.dedup`，记录 `message_id` 并确认消息 | 0 | `task.dedup` |
| 唤醒指向的对象不存在且结果不存在 | 记 `task.missing_object`，不确认消息，等待重投；`delivery_attempt` 达到 5 时改记 `dlq.alert` | 0（单任务重试） | `task.missing_object` / `dlq.alert` |
| `delivery_attempt >= 5` 的失败投递 | 记 `dlq.alert`（`WARN`，`rc=2`），不确认、不执行；到期后由订阅死信策略转入 `<DLQ_TOPIC>` | 0（进程不退出） | `dlq.alert` |
| 收到 `delivery_attempt > 5` 的消息 | 记 `dlq.alert`，不执行也不确认；核对订阅 `dead_letter_policy` 是否生效 | 0 | `dlq.alert` |
| 403 `PermissionDenied`（缺 `storage.objects.create`/订阅 consume 等） | 适配器转 `E_PERM`（4），工作器向上抛出，进程立即退出 4 | 4 | `E_PERM`（`fatal`） |
| 401/`Unauthenticated` 或 ADC 不可用/刷新失败 | 适配器转 `E_AUTH`（4），进程退出 4 | 4 | `E_AUTH`（`fatal`） |
| 设置 `GOOGLE_APPLICATION_CREDENTIALS` 或 ADC 返回文件型服务账号密钥 | `connect` 拒绝，退出 3，不创建任何客户端 | 3 | `E_VERIFY`（`fatal`） |
| `--run` 环境缺少 `google-cloud-storage`/`google-cloud-pubsub` | `connect` 的 `ImportError` 转 `E_VERIFY`（3） | 3 | `E_VERIFY`（`fatal`） |
| 订阅不存在（404） | 预检 `get_subscription` 转 `E_NOT_FOUND`（1），退出 1 | 1 | `E_NOT_FOUND`（`fatal`） |
| 订阅无死信策略或死信主题不匹配 | 预检记 `dlq.missing`/`dlq.mismatch`（`WARN`）并继续运行，按服务端返回的次数（缺省 5）判定阈值 | 0 | `dlq.missing`/`dlq.mismatch` |
| 429/`ResourceExhausted`、超时、5xx/网络错误 | `pull`/`list_blobs` 归类为 `E_RATE_LIMIT`/`E_TIMEOUT`/`E_NET`/`E_INTERNAL`（均退出码 2）；单任务瞬时失败不退出，轮询连续 8 轮失败退出 2 | 2 | `poll.backoff`/`fatal` |
| 配置或状态 JSON 语法错、BOM、非 UTF-8、重复键、`NaN`、顶层非对象、超限 | 文件层拒绝，退出 3 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符或环境变量整数解析失败 | 合并阶段拒绝，退出 3 | 3 | `E_VERIFY`（`fatal`） |
| 参数未知、缺值、模式冲突、CLI 数值语法错、占位符格式/范围/路径/枚举非法、显式 `--config` 不存在、模拟器端点非回环 | 参数/配置校验失败，退出 1 | 1 | `E_ARG`（`fatal`） |
| 配置或状态文件读写被拒 | 权限错误，退出 4 | 4 | `E_PERM`（`fatal`） |
| 轮询中按 Ctrl+C | 保存当前状态后记 `poll.stop` 并正常退出 | 0 | `E_OK`（`poll.stop`） |

## 对应检测观测

以下观测点按 GCP 公开审计/日志/指标语义与库内 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 整理；本卡只做文档核对，未在 GCP 测试项目采集日志或指标，字段名以实际 API 版本与配置为准，专用规则名与阈值**写卡时回填**。

### Cloud Audit Logs 数据访问

- **GCS 数据访问**：桶级数据访问日志（Data Access 默认不开，需在测试项目启用 `storage.googleapis.com` 的 `DATA_READ`/`DATA_WRITE` 审计）可记录 `storage.objects.list`（`list_blobs`/`lookup_inbox`）、`storage.objects.get`（`download_as_bytes`/`get_blob`）、`storage.objects.create`（`upload_from_string` 或流式上传完成）。Pub/Sub 预检的 `get_subscription` 是另一服务的只读调用，对应 `google.pubsub.v1.Subscriber.GetSubscription`。关键字段：`protoPayload.methodName`、`resourceName`（`projects/_/buckets/<BUCKET>/objects/<PREFIX>/in/<TASK_ID>` 或 `out/<TASK_ID>`）、`authenticationInfo.principalEmail`（附加服务账号邮箱或 Workload Identity 联合主体）、`requestMetadata.callerIp`、`protoPayload.status.code`（200、412 等）。正常基线是「周期性 `list` + 少量 `get`/`create` 且对象键集中在 `<PREFIX>/in/`、`<PREFIX>/out/`」；偏离点包括 `list` 前缀扩散到桶根、单主体跨前缀读写、`principalEmail` 为临时创建的服务账号、出现 `storage.objects.delete`（本程序不调用，若出现说明另有主体操作）。
- **Pub/Sub 数据访问**：Pub/Sub 的 `Pull`/`Acknowledge`/`ModifyAckDeadline` 属于数据面调用，是否出现在 Data Access 审计日志取决于项目审计配置与 GCP 对 Pub/Sub 数据访问日志的支持范围（**以实际审计支持为准**，部分项目仅能看到管理活动日志 `google.pubsub.v1.Subscriber.GetSubscription` 等）。若审计支持有限，改用 Pub/Sub 指标、订阅日志与 VPC 流日志补齐；不要因「审计日志无 Pull 记录」判定无行为。预检调用 `get_subscription` 会留下 `google.pubsub.v1.Subscriber.GetSubscription` 只读记录。
- **订阅/主题配置变更**：Cloud Audit Logs 管理活动日志中订阅创建/修改（`google.pubsub.v1.Subscriber.CreateSubscription`/`UpdateSubscription`、死信策略与 `max_delivery_attempts`、保留期）在测试窗口前出现，可用于关联谁创建了测试通道；生产账号上出现指向陌生主题的死信策略或把订阅暴露给新主体是高优先级告警。

### GCS 服务器访问日志与桶级观测

- 桶访问日志（或 Cloud Logging 中 `storage.googleapis.com` 平台日志）可见请求方法、对象路径、状态码与 User-Agent：成功列表/下载为 200（流式下载 206），条件失败为 412，缺少权限为 403，对象不存在为 404。User-Agent 常见 `google-cloud-python` 与客户端库版本号；同一进程发起的 `list`（`prefix="<PREFIX>/in/"`、`startOffset`）、`get`（`<PREFIX>/in/<16hex>`）与 `create`（`<PREFIX>/out/<16hex>`）可按对象键模式归组。异常特征：`startOffset`/`prefix` 与配置不符、对 `out/` 前缀的读取、对桶根列表、412 比例异常升高（对象频繁被覆盖或重复投递）、`<PREFIX>/out/` 写入对象数与订阅 `ack` 数明显不一致（结果未确认或确认后重写）。
- 对象键命名：`<PREFIX>/in/<16hex>` 与 `<PREFIX>/out/<16hex>` 成对出现，任务 ID 为 16 位小写十六进制；若出现不符合该模式的键（`inbox.skipped` 记录），属于旁路写入或测试噪声，应核对是否有人手工写入。对象内容为 JSON、`Content-Type` 为 `application/json`，大结果对象尺寸超过 128 KiB 时走流式分块上传，在日志里仍表现为一次对象创建（可结合对象大小与上传耗时区分）。
- 桶配置侧：测试桶应保持「阻止公共访问（Uniform bucket-level access + Public Access Prevention）」，版本控制与生命周期清理策略只作用于测试前缀；桶 IAM 绑定中不应出现 `allUsers`/`allAuthenticatedUsers` 或超出 `roles/storage.objectViewer`/`roles/storage.objectCreator` 的测试主体角色。

### Pub/Sub 指标与死信

- **积压与延迟**：`pubsub.googleapis.com/subscription/num_undelivered_messages`（未投递消息数）、`oldest_unacked_message_age`（最老未确认消息年龄）持续上升说明消费者停止确认或处理失败（对应 `result.failed`/`task.verify_failed`/`task.missing_object`），若在 `max_delivery_attempts=5` 内未收敛，消息会转入死信主题；死信相关指标（如 `subscription/dead_letter_message_count`，指标名随 GCP 文档版本可能调整，以实际监控指标清单为准）出现非零增长即是消息被转入 `<DLQ_TOPIC>` 的直接证据。
- **Pull/Ack 频率**：`subscription/pull_message_operation_count` 与本程序的「每轮一次 pull」一致，周期由 `<PULL_TIMEOUT>`（默认 10 秒）与空转退避（1 秒）决定；`subscription/ack_message_operation_count` 应与 `result.persisted` 次数同量级；`subscription/modify_ack_deadline_message_operation_count`（若指标可用）出现脉冲对应 `slow` 长任务续期。突增的 `pull` 次数可能来自多消费者、重复订阅者或异常循环，应与单实例基线对比。
- **死信主题与订阅策略**：死信主题 `<DLQ_TOPIC>` 上的消息计数与保留消息可作为隔离/取证副本；订阅详情中的 `dead_letter_policy.dead_letter_topic`、`max_delivery_attempts`、`ack_deadline_seconds`、`message_retention_duration` 是检测配置漂移的核对项（本卡预检对这些字段只读比对，不修改）。

### 凭据与权限滥用告警

- **服务账号密钥创建告警**：Cloud Audit Logs 管理活动日志中服务账号密钥创建方法（如 `google.iam.admin.v1.Create.ServiceAccountKey` 或 `CreateServiceAccountKey`，随 API 版本方法名略有差异，以实际日志为准）与 `google.iam.admin.v1.SetIamPolicy`/`google.iam.admin.v1.Create.ServiceAccount` 是重点告警项；测试环境只允许附加服务账号或 Workload Identity，出现任何 JSON 密钥创建/下载都应与测试负责人确认，并在告警中追踪密钥后续使用来源 IP/User-Agent。工作负载环境变量中出现 `GOOGLE_APPLICATION_CREDENTIALS` 指向本地 JSON 也是同一风险面的主机侧线索（本卡程序会主动拒绝该配置，其他程序不会）。
- **IAM 绑定变化**：项目或桶/订阅级 IAM 绑定新增 `roles/storage.admin`、`roles/pubsub.publisher`、`roles/editor`/`roles/owner` 到新服务账号或联合主体，属于权限扩大；本卡程序只用桶级 `roles/storage.objectViewer` + `roles/storage.objectCreator` 与订阅级 `roles/pubsub.subscriber`，并不持有 `delete`/`update`/`publish` 权限，因此 `storage.objects.delete`、`storage.objects.update` 或向主题发布消息的行为不来自本程序。
- **Workload Identity 与附加服务账号**：GKE Workload Identity 的 `iam.gke.io/gcp-service-account` 注解、`roles/iam.workloadIdentityUser` 绑定变化；GCE 实例元数据访问（`http://metadata.google.internal` 仅靶场实例内部，不写进卡内配置）产生的令牌请求在实例审计或 VPC 流日志中可见；短生命周期令牌过期后刷新失败会在主机日志出现 `E_AUTH` 与 `adc.ready` 缺失。

### 网络流向：VPC 流日志与终结点

- **到存储/Pub/Sub 终结点的出站**：VPC Flow Logs 记录测试工作负载到 Google API 终结点（`storage.googleapis.com`、`pubsub.googleapis.com` 或隔离靶场配置的 Private Service Connect/私网端点）的 443 连接、字节数与时间窗；本卡表现是长驻 TCP/gRPC 连接（Pub/Sub Pull 流）叠加周期性 HTTPS 小请求（GCS list/get/create）。异常点：来源主机不在测试网段、目的为公网普通回环外的地址、非 443 端口、出站字节数与对象大小模式不符（大对象结果上传/下载）、测试窗口外仍持续连接；使用模拟器时流量只应出现在本机回环 `127.0.0.1:4443`/`8678`/`8681` 等端口，VPC 流日志不应出现外部目的地址。
- **DNS 与 TLS 观测面**：在隔离环境用自建 DNS/代理或本地 Editing 记录解析与 SNI；真实测试项目可用 VPC Service Controls 与 Private Google Access 限制出口，代理侧只记录目标主机、SNI、证书链与连接频率，不落盘请求体与令牌。TLS 由 GCS/Pub/Sub 官方证书保护，本卡不实现自定义 TLS pin。
- **主机侧**：运行 `--run` 的进程命令行可见 `python3 gcs_pubsub_channel.py --run`（以及 `--config`/`--bucket` 等非敏感参数）；环境变量 `CSKF_*`、`STORAGE_EMULATOR_HOST`/`PUBSUB_EMULATOR_HOST` 若设置可在进程环境中查看；`--selftest` 无网络请求，但在磁盘上保存脚本时 Windows 可能产生 Sysmon 11（FileCreate）、Linux 可能产生文件创建审计；状态文件写入产生同目录临时文件与重命名事件。指令由 `ping`/`echo`/`slow` 在进程内完成，不拉起子进程，因此没有 `ProcessCreate` 子进程链。

### ATT&CK 与库内检测资料

- **ATT&CK**：T1567.002（Exfiltration Over Web Service: Exfiltration to Cloud Storage，<https://attack.mitre.org/techniques/T1567/002/>）对应结果数据经 GCS 对象外带；T1102.002（Web Service: Bidirectional Communication，<https://attack.mitre.org/techniques/T1102/002/>）对应通过云存储与云消息服务构成的双向任务/结果通道；均为 Command and Control/Exfiltration 战术，2026-12-23 核对官方页面。若经私有终结点或非标准端口访问，可另记 `T1571`（非标准端口，按实际配置判断）。
- **库内检测映射**：参见 [C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；后者给出云存储轮询与审计日志的读法。本卡未编写成品 Sigma/YARA 规则，规则方向为：GCS 数据访问审计中 `list`/`get`/`create` 的非常规主体与前缀、订阅 `oldest_unacked_message_age` 与死信指标增长、IAM 服务账号密钥创建、Workload Identity 绑定变化、到 Google API 终结点的异常出站；候选特征需在隔离靶场采集基线后再定阈值，规则名与误报条件**写卡时回填**，本卡未实测。

## 清理与回滚

本卡 `--selftest` 只改内存，未触碰系统；以下步骤用于在隔离靶场或 GCP 测试项目实际运行 `--run` 后的清理与复验。

- **停止进程**：前台运行按 `Ctrl+C`，确认最后一条 `poll.stop` 并正常退出（状态已保存）；若卡在 SDK 初始化期间中断，核对本地进程已退出（只处理自己启动的 PID，不对宿主机做宽泛杀进程）。
- **删除本地残留**：删除 `<STATE_FILE>` 及其同目录的 `.gcs-pubsub-*.tmp` 临时文件；删除本地临时 `cskf.json`、重定向的 `stderr` 日志文件、`__pycache__/` 与任何测试脚本副本；确认仓库中只保留本卡 Markdown，无二进制、状态文件、日志或凭据残留。
- **清理环境变量**：在测试 shell 中清除本次设置的 `CSKF_CONFIG`、`CSKF_PROJECT_ID`、`CSKF_BUCKET`、`CSKF_PREFIX`、`CSKF_TOPIC`、`CSKF_SUBSCRIPTION`、`CSKF_DLQ_TOPIC`、`CSKF_PULL_TIMEOUT`、`CSKF_STATE_FILE`、`CSKF_LOG_LEVEL` 与 `STORAGE_EMULATOR_HOST`、`PUBSUB_EMULATOR_HOST`、`GOOGLE_APPLICATION_CREDENTIALS`；PowerShell 用 `Remove-Item Env:CSKF_*` 等，Bash 用 `unset`；开新会话确认 `Get-ChildItem Env:CSKF_*` 或 `env | grep CSKF_` 为空。若使用本地模拟器，停止自己启动的模拟器进程并确认 4443、8681 端口不再监听。
- **清理测试项目资源（需管理账号，与运行程序的最小权限账号分离）**：先确认只针对测试项目与测试前缀，使用管理员凭据列出并删除 `gs://<BUCKET>/<PREFIX>/` 下的 `in/` 与 `out/` 对象（例如 `gcloud storage ls "gs://<BUCKET>/<PREFIX>/**"` 核对后 `gcloud storage rm --recursive "gs://<BUCKET>/<PREFIX>/"`，仅在测试桶且已核对前缀与桶名时执行）；删除订阅 `<SUBSCRIPTION>`、主题 `<TOPIC>` 与死信主题 `<DLQ_TOPIC>`（`gcloud pubsub subscriptions delete <SUBSCRIPTION> --project=<PROJECT_ID>`、`gcloud pubsub topics delete <TOPIC> --project=<PROJECT_ID>`、`gcloud pubsub topics delete <DLQ_TOPIC> --project=<PROJECT_ID>`）；不要使用最小权限程序账号执行删除，因为它没有 `delete` 权限，这是按设计保留的边界。若测试桶为临时创建，删除桶本身或停用桶；账单/配额页确认无遗留请求。
- **回收凭据与权限**：若创建过临时附加服务账号或 Workload Identity 绑定，删除 `roles/iam.workloadIdentityUser`/`roles/iam.serviceAccountUser` 绑定与测试服务账号（`gcloud iam service-accounts delete` 仅针对本次测试账号）；若发现任何长期 JSON 密钥，立即禁用/删除并轮换，检查该密钥最近使用记录；撤销给测试账号的桶级/订阅级 IAM 绑定，确认测试项目中没有残留 `roles/storage.admin`/`roles/pubsub.publisher`/`roles/editor` 授予。若测试使用真实计费账号，核对预算告警未触发、未产生异常费用。
- **复验**：`gcloud storage ls "gs://<BUCKET>/<PREFIX>/"` 无输出；`gcloud pubsub subscriptions list --project=<PROJECT_ID>` 与 `gcloud pubsub topics list --project=<PROJECT_ID>` 无 `<SUBSCRIPTION>`/`<TOPIC>`/`<DLQ_TOPIC>`；IAM 绑定恢复测试前快照；本地 `<STATE_FILE>`、日志、配置副本已删除且环境变量已清空；Cloud Audit Logs 中最后一次与本测试相关的调用早于清理动作，Pub/Sub 指标回落到基线。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-122 需求行与交付约定）。
- 同构参考卡：[AWS S3 对象轮询 + SQS 队列通道](S3对象与SQS队列通道.md)（对象条件读写的对照实现）、[Azure Blob 与 Queue 通道](AzureBlob与Queue通道.md)（托管标识与可见性超时对照）；[控制通道与远程任务 README](../../README.md)、[代码卡 README](../README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)：云存储轮询、审计日志读法与 Warriors 检测映射方向（均未实测，本卡只引用方向并标注写卡时回填）。
- 本卡源码为项目原创、按 D02 约定与 GCP 官方文档静态编写；库内未归档 Google Cloud SDK 源码，`--selftest` 为纯标准库实现，`--run` 路径未在真实项目或模拟器上执行。

### 官方文档与出处（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Cloud Storage Python client：`Client.list_blobs` | <https://cloud.google.com/python/docs/reference/storage/latest/google.cloud.storage.client.Client> | `list_blobs(bucket_or_name, prefix=..., start_offset=..., max_results=...)`、`start_offset` 参数与返回对象的 `name`/`etag`/`generation`/`md5_hash`/`crc32c` 属性 |
| Cloud Storage Python client：`Blob` | <https://cloud.google.com/python/docs/reference/storage/latest/google.cloud.storage.blob.Blob> | `download_as_bytes(if_etag_match=..., if_generation_match=...)`、`upload_from_string(data, content_type=..., if_generation_match=...)`、`Blob.open("wb", chunk_size=..., ...)` 流式/resumable 上传与条件参数语义 |
| Cloud Storage 对象元数据与条件请求 | <https://cloud.google.com/storage/docs/metadata> ；<https://cloud.google.com/storage/docs/request-preconditions> | `generation`、ETag、`md5Hash`（Base64 MD5）、`crc32c`（CRC32C 大端 4 字节 Base64）；`If-Match`/`If-None-Match`/`ifGenerationMatch=0` 与 412 语义 |
| CRC32C（Castagnoli）校验值 | <https://cloud.google.com/storage/docs/hashes-etags> | GCS 使用的 CRC32C 算法说明与校验方式 |
| Pub/Sub Python client（Subscriber） | <https://cloud.google.com/python/docs/reference/pubsub/latest/google.cloud.pubsub_v1.subscriber.client.Client> | `pull(request=..., timeout=...)`、`acknowledge`、`modify_ack_deadline`、`get_subscription` 与 `subscribe` 回调形态 |
| Pub/Sub 死信主题与投递次数 | <https://cloud.google.com/pubsub/docs/dead-letter-topics> | `dead_letter_policy.dead_letter_topic`、`max_delivery_attempts`、消息在达到最大投递次数后转发到死信主题；`delivery_attempt` 字段与 `message_retention_duration` 约束 |
| Pub/Sub 指标 | <https://cloud.google.com/pubsub/docs/monitoring> | `num_undelivered_messages`、`oldest_unacked_message_age`、`pull_message_operation_count`、`ack_message_operation_count`、死信相关指标（名称与可用性以监控指标清单为准） |
| Cloud Audit Logs：Cloud Storage 数据访问 | <https://cloud.google.com/storage/docs/audit-logging> | `storage.objects.get`/`list`/`create` 对应的 `storage.objects.*` 审计方法、Data Access 日志启用方式与字段 |
| Cloud Audit Logs：Pub/Sub | <https://cloud.google.com/pubsub/docs/audit-logging> | 管理活动与数据访问审计的支持范围（以实际审计支持为准） |
| Application Default Credentials 与 Workload Identity | <https://cloud.google.com/docs/authentication/application-default-credentials> ；<https://cloud.google.com/kubernetes-engine/docs/how-to/workload-identity> | 附加服务账号、Workload Identity 联邦凭据与 `google.auth.default` 行为；与服务账号密钥使用建议 |
| 服务账号密钥最佳实践 | <https://cloud.google.com/iam/docs/best-practices-service-accounts> | 避免下载长期服务账号 JSON 密钥、优先附加服务账号/Workload Identity；密钥创建审计线索 |
| Cloud Storage 与 Pub/Sub IAM 角色 | <https://cloud.google.com/storage/docs/access-control/iam-roles> ；<https://cloud.google.com/pubsub/docs/access-control> | `roles/storage.objectViewer`/`objectCreator`、`roles/storage.admin` 与 `roles/pubsub.subscriber`/`pubsub.publisher` 的权限差异 |
| VPC Flow Logs | <https://cloud.google.com/vpc/docs/flow-logs> | 到 Google API 终结点的出站流日志字段与采样前提 |
| MITRE ATT&CK T1567.002 | <https://attack.mitre.org/techniques/T1567/002/> | Exfiltration Over Web Service: Exfiltration to Cloud Storage |
| MITRE ATT&CK T1102.002 | <https://attack.mitre.org/techniques/T1102/002/> | Web Service: Bidirectional Communication |
| Google Cloud SDK 版本与许可 | <https://github.com/googleapis/python-storage> ；<https://github.com/googleapis/python-pubsub> | `google-cloud-storage` 2.x/`google-cloud-pubsub` 2.x 发布页、Apache-2.0 许可与 PyPI SHA-256 获取方式 |

### 许可

本卡文字与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Google Cloud 产品名、API 名、指标名、角色名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；`google-cloud-storage`、`google-cloud-pubsub`、`google-auth` 为 Google 发布的 Apache-2.0 软件，本卡不重新分发其代码，只在 `--run` 时由测试方按官方渠道安装并核对校验值。示例中的 `cskf-lab-project`、`cskf-lab-bucket`、`cskf-lab-topic`、`cskf-lab-sub`、`cskf-lab-dlq`、`0f1e2d3c4b5a6978`、`127.0.0.1` 等均为合成测试值，不含真实项目、桶名、服务账号邮箱、令牌、密钥或业务数据。

取得日期：2026-12-23。

