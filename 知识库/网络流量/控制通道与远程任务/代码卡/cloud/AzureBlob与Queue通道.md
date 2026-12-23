# Azure Blob Storage/Queue 轮询通道（R-C2X-121）
语言/运行时：Python 3.11+（单文件 `azure_blob_queue_channel.py`；`--selftest` 仅标准库内存桩，`--run` 需 `azure-identity`、`azure-storage-blob`、`azure-storage-queue`） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；默认端点指向本机回环，不写真实 Azure 域名） ｜ 依赖与版本：Python 3.11+ 标准库；`azure-identity` 1.16+、`azure-storage-blob` 12.20+、`azure-storage-queue` 12.10+（均 MIT，离线 wheel 安装前核对 PyPI 公布的 SHA-256；`--selftest` 不导入 SDK） ｜ 前提与权限：仅已授权隔离靶场或 Azure 测试订阅；StorageV2 账户关闭共享密钥（`allowSharedKeyAccess=false`）、最低 TLS 1.2；容器 `<CONTAINER>`、队列 `<QUEUE>`；用户或系统分配托管标识；RBAC 只在容器级授 `Storage Blob Data Contributor`、队列级授 `Storage Queue Data Message Processor`，不授账户 Contributor 或密钥操作；可选私有终结点并禁用公网访问 ｜ 动作：`DefaultAzureCredential` 取托管标识令牌 → Queue `receive_messages(max_messages=10, visibility_timeout=30)` 取唤醒与 `dequeue_count` → `ContainerClient.list_blobs(name_starts_with=<PREFIX>/)` 得 `name`/`etag` 补扫 → `BlobLeaseClient.acquire(lease_duration=30)` 与任务 ID 幂等防重 → `download_blob(offset=<OFFSET>, length=<LENGTH>, etag=<ETAG>, match_condition=IfNotModified)` 校验哈希后下载任务 → 仅执行 `ping`/`echo` → 上传前计算 SHA-256，`upload_blob(data, overwrite=false, metadata={"task_id": ...})` 写 `<PREFIX>/out/`（大结果由 SDK 自动分块）→ 结果持久化后 `delete_message(message)`，失败留待 30 秒可见性超时重投，`dequeue_count > <MAX_DEQUEUE>` 告警；处理 404/409/412/429 ｜ 占位符：`<BLOB_ENDPOINT>`、`<QUEUE_ENDPOINT>`、`<CONTAINER>`、`<QUEUE>`、`<PREFIX>`、`<CLIENT_ID>`、`<MAX_DEQUEUE>`、`<OFFSET>`、`<LENGTH>`、`<ETAG>`、`<TASK_ID>`、`<STATE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-121 的单文件 Python 实现，源文件保存为 `azure_blob_queue_channel.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。代码用最小可运行链路说明「托管标识取令牌 → Blob 列表与条件下载 → 租约与任务 ID 幂等 → 结果哈希与条件上传 → Queue 唤醒确认与可见性重投」，把每一步对应的 Azure 存储诊断日志、Activity Log、Defender for Storage 告警与出站流量特征并列标出，便于离线对照 `T1567.002`（Exfiltration Over Web Service: Exfiltration to Code Repository / 云存储外传形态）与 `T1102.002`（Web Service: Bidirectional Communication）的云存储双向通道观测面。

边界与安全约束：

- **默认只触达本机回环。** `<BLOB_ENDPOINT>` 与 `<QUEUE_ENDPOINT>` 默认指向 `https://127.0.0.1:10000/devstoreaccount1` 与 `https://127.0.0.1:10001/devstoreaccount1`（本地模拟服务的合成路径）；源码与配置示例不写真实 Azure 存储域名、公网 IP、订阅 ID、账户密钥、SAS 或托管标识令牌。只有测试方在获准环境通过 CLI/环境变量/配置显式覆盖端点，程序才会连接测试订阅；明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost`。
- **凭据只在运行时与内存。** `DefaultAzureCredential` 按 SDK 凭据链取 `https://storage.azure.com/.default` 作用域的 OAuth2 令牌，用户分配托管标识时传 `managed_identity_client_id=<CLIENT_ID>`；不读取连接字符串、账户密钥或 SAS，不提供任何凭据类命令行参数或 JSON 字段，日志不记录令牌、授权头、`x-ms-client-request-id` 原文或对象正文。
- **不执行系统命令。** 任务正文是 UTF-8 JSON，仅支持 `ping`（返回 `pong`）与 `echo`（回显不超过 8192 字符）；不支持 shell、`subprocess`、`eval` 或任意命令执行。格式非法时写 `rc=1`/`rc=3` 的拒绝结果并照常确认队列消息，避免毒丸任务反复重投。
- **结果先落盘再确认消息。** 固定顺序为「校验与执行 → 计算 SHA-256 → `upload_blob(overwrite=false)` 成功 → 更新本地状态 → `delete_message`」。任一步在删消息前失败都不删消息，等待 `visibility_timeout=30` 到期重投；这是 at-least-once 语义，重复执行依赖租约、任务 ID 去重、结果键 `overwrite=false` 与本地状态保持幂等。
- **证据状态为 `文档核对`。** 本文按 Azure RBAC/Blob/Queue/存储诊断日志公开 API 语义、D02 约定与 Python 3.11 文档静态编写；未连接 Azure 测试订阅、未启动本地模拟服务、未采集云端日志，因此不写成 `靶场实测`。`校验：` 给出读者在隔离环境可执行的纯内存自检命令与预期结果。

本卡不采用自研 D03 信封或 D04 `/poll`、`/result` 接口：下行与上行由 Blob 对象与 Queue 消息承载，但配置注入、JSON Lines 日志、退出码与错误短码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。同类云通道对照见 [S3对象与SQS队列通道.md](S3对象与SQS队列通道.md)、[Notion数据库页面轮询.md](Notion数据库页面轮询.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **`DefaultAzureCredential` 与托管标识边界。** 用户分配托管标识时构造 `DefaultAzureCredential(managed_identity_client_id=<CLIENT_ID>)`，系统分配时留空 `""`；SDK 按环境变量、工作负载标识、托管标识、Azure CLI 的顺序尝试凭据，在只允托管标识的隔离靶场应先确认 `ManagedIdentityCredential` 成功且不启用共享密钥。令牌作用域固定为 `https://storage.azure.com/.default`，由 SDK 自动附加 `Authorization: Bearer ...`；应用代码既不取原始令牌也不记录令牌长度以外的信息。账户必须设 `allowSharedKeyAccess=false` 与 `minimumTlsVersion=TLS1_2`，否则诊断日志中的 `AuthenticationType` 可能变为 `AccountKey`，使「托管标识最小权限」这一观测前提失效。
2. **RBAC 作用域与拒绝面。** 只在容器 `<CONTAINER>` 级授 `Storage Blob Data Contributor`（覆盖 `list_blobs`/`download_blob`/`upload_blob`/租约），只在队列 `<QUEUE>` 级授 `Storage Queue Data Message Processor`（覆盖 `receive_messages`/`delete_message`，不含 `send_message`）；不授订阅或资源组 `Contributor`、`Storage Account Key Operator Service Role` 或账户级 `Storage Blob Data Owner`。权限不足在服务端返回 403 `AuthorizationFailure`，本卡归 `E_PERM`（退出 4）；若只授 `Storage Blob Data Reader`，`upload_blob` 与 `acquire` 同样 403，不能靠吞掉异常继续运行。程序不自行创建容器、队列或角色分配，预检只做只读列举。
3. **Queue 唤醒与 Blob 补扫的分工。** 每个周期先 `QueueClient.receive_messages(max_messages=10, visibility_timeout=30)` 取唤醒消息（内含 `task_id` 与对象名提示），再 `ContainerClient.list_blobs(name_starts_with=f"{PREFIX}/")` 取权威对象列表与 `etag`；只有 `<PREFIX>/in/` 下键尾为 16 位小写十六进制任务 ID 的对象被当作任务，`<PREFIX>/out/` 的结果对象被排除。这样即使队列消息丢失、延迟或被误删，Blob 列表仍能补扫到任务；反之队列唤醒让任务无需等到下一轮全量列表。两个来源合并后按 `task_id` 去重，且队列提示对应的任务排在列表前面优先处理。
4. **`download_blob` 条件读取与 `<OFFSET>`/`<LENGTH>`/`<ETAG>`。** 下载调用显式传 `offset=<OFFSET>`、`length=<LENGTH>`（`0` 表示不限制长度，由 SDK 读到对象尾）、`etag=<ETAG>`（来自 `list_blobs` 的 `BlobProperties.etag` 或状态中的种子值）与 `match_condition=MatchConditions.IfNotModified`（对应 `If-None-Match`）。对象未变时服务端返回 304，SDK 以 `HttpResponseError` 或空流表现，本卡视作「已去重、无新任务」并只记 `DEBUG`；任务对象被改写导致 ETag 变化时返回 412 `ConditionNotMet`，归 `E_TIMEOUT`（退出分类 2，日志保留 `http_status=412`），不执行旧内容，下一轮重读。`<OFFSET>` 非 0 时只适用于固定帧头/定长任务格式，本卡任务 JSON 默认 `<OFFSET>=0`；下载后仍以元数据 `sha256` 校验实际正文哈希，不把 ETag 当作内容完整性摘要（ETag 可能是弱 ETag 或随加密/分块变化）。
5. **租约与任务 ID 幂等防重。** 同一个任务先尝试 `BlobLeaseClient(blob_client).acquire(lease_duration=30)` 取 30 秒独占租约，租约成功才处理；若返回 409 `LeaseAlreadyPresent`，说明另一消费者正在处理，直接跳过并记 `task.lease_busy`。第二个防重层是本地 `<STATE_FILE>` 中的 `processed` 任务 ID 集合（最近 512 个）与结果键 `<PREFIX>/out/<TASK_ID>` 的 `overwrite=false`：成功后 `release()` 租约并把 `task_id` 写入状态；lease 到期或进程崩溃时由下一轮列表重新拾取，此时 `processed` 或 `BlobAlreadyExists` 保证不会重复产生不同结果。租约持有期间超过 30 秒的长任务需在设计上缩短执行窗口或续租，本卡仅执行 `ping`/`echo`，不触及该限制。
6. **结果上传与大对象自动分块。** 结果写到 `<PREFIX>/out/<TASK_ID>`，上传前先对结果字节计算 SHA-256 并写入 `metadata={"task_id": <TASK_ID>, "sha256": <HEX>}`（Azure 元数据键只支持字母、数字与下划线，值须为 ASCII）。`upload_blob(data, overwrite=False, ...)` 在数据量超过 `max_block_size`（默认 4 MiB）时由 SDK 自动调用 `stage_block` 分块并 `commit_block_list`，调用方无需手写分片；大结果可显式设 `max_concurrency` 限制并发块数。`overwrite=false` 对应 `If-None-Match: *`，同名结果已存在时返回 409 `BlobAlreadyExists`，本卡按「结果已提交」去重并继续确认队列消息；若需覆盖必须先经授权审批并显式改参数，本卡不提供覆盖开关。
7. **确认、可见性重投与 `<MAX_DEQUEUE>` 告警。** 只有结果上传与状态写盘都成功后才调用 `QueueClient.delete_message(message)`（使用消息自带的 `pop_receipt`，重投后旧回执失效）。失败不删消息，30 秒 `visibility_timeout` 到期后 Azure 重新投递并递增 `dequeue_count`；当 `dequeue_count > <MAX_DEQUEUE>`（严格大于，默认 3）时记 `queue.dequeue_alert`（`WARN`，`rc=2`）且不删除、不执行，留待队列死信配置或人工排查。Azure Storage Queue 没有内置 DLQ 搬运，需由测试方在账户侧配置死信/告警规则；本卡不调用 `send_message`（RBAC 亦不授予）。
8. **HTTP 404/409/412/429 与 D02 短码映射。** D02 第 5.2 节未单独定义 Azure 的 412 与 304，本卡在不新增短码的前提下按如下口径归类：`404` → `E_NOT_FOUND`（1，对象/容器不存在，轮询期转为可重试的 `task.missing_object`）；`409` 中 `LeaseAlreadyPresent`/`BlobAlreadyExists` 按业务去重处理，`ConditionNotMet`/其他 409 → `E_FRAG`（3，状态冲突需重读）；`412` → `E_TIMEOUT`（2，`err` 保留 `http_status=412`，表示条件版本冲突需下一轮重读，不伪造 HTTP 409）；`429` → `E_RATE_LIMIT`（2，按 `Retry-After` 或指数退避）；`403` → `E_PERM`（4）；`5xx` → `E_INTERNAL`（2）。`304` 不是错误，只记 `task.not_modified` 去重日志。单个任务的瞬时错误不终止进程，权限类错误在预检或轮询中立即退出 4，连续 8 次周期失败退出 2。
9. **状态文件与命令边界。** `<STATE_FILE>` 保存 `processed`（最近 512 个任务 ID）、`etags`（最近 512 个对象键到 ETag 的映射）与 `last_key`；同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，POSIX 权限 `0600`。文件损坏按 `E_JSON`/`E_VERIFY` 退出 3，不静默清零。`<TASK_ID>` 非空时作为本轮目标过滤器（便于靶场定向验证），为空则处理全部未完成任务；同一状态文件只允许一个消费者进程使用。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<TASK_ID>` 沿用 D02 第 2 节；`<BLOB_ENDPOINT>`、`<QUEUE_ENDPOINT>`、`<CONTAINER>`、`<QUEUE>`、`<PREFIX>`、`<CLIENT_ID>`、`<MAX_DEQUEUE>`、`<OFFSET>`、`<LENGTH>`、`<ETAG>`、`<STATE_FILE>` 按 D02 第 2.1 节同样四层优先级与小写下划线字段名在卡内声明（D02/D18 总表由维护者登记合并，本卡不改公共文件）。D02 2.8 的 `<BUCKET>`、`<QUEUE_URL>`、`<TOPIC>`、`<CLOUD_REGION>` 属 AWS/GCP 语义，本卡不使用。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<BLOB_ENDPOINT>` | url，默认 `https://127.0.0.1:10000/devstoreaccount1` | `blob_endpoint` | `CSKF_BLOB_ENDPOINT` | `--blob-endpoint` | Blob 服务根 URL，≤512，无 userinfo/query/fragment；默认回环合成路径，明文 `http` 仅限回环；测试订阅由测试方显式覆盖 |
| `<QUEUE_ENDPOINT>` | url，默认 `https://127.0.0.1:10001/devstoreaccount1` | `queue_endpoint` | `CSKF_QUEUE_ENDPOINT` | `--queue-endpoint` | Queue 服务根 URL，约束同上；与 Blob 端点分开配置以适配不同私有终结点 |
| `<CONTAINER>` | string，默认 `cskf-lab-container` | `container` | `CSKF_CONTAINER` | `--container` | 私有测试容器名，3–63 位小写字母/数字/连字符，首尾为字母或数字；RBAC 授权粒度 |
| `<QUEUE>` | string，默认 `cskf-lab-queue` | `queue` | `CSKF_QUEUE` | `--queue` | 私有测试队列名，格式同 `<CONTAINER>`；RBAC 授权粒度 |
| `<PREFIX>` | string，默认 `cskf-lab`，1–128 字符 | `prefix` | `CSKF_PREFIX` | `--prefix` | 逻辑通道前缀，规范化去掉首尾 `/`，禁 `..` 与 `//`；任务键 `<PREFIX>/in/<TASK_ID>`、结果键 `<PREFIX>/out/<TASK_ID>` |
| `<CLIENT_ID>` | string，默认 `""`（系统分配托管标识） | `client_id` | `CSKF_CLIENT_ID` | `--client-id` | 用户分配托管标识的客户端 ID（UUID 形式，≤64）；传给 `DefaultAzureCredential(managed_identity_client_id=...)`；非 UUID 或含敏感字符拒绝 |
| `<MAX_DEQUEUE>` | uint32，默认 `3`，范围 1–100 | `max_dequeue` | `CSKF_MAX_DEQUEUE` | `--max-dequeue` | 重投告警阈值，`dequeue_count > <MAX_DEQUEUE>` 时告警并留消息；建议与队列死信策略的 `maxDequeueCount` 对齐 |
| `<OFFSET>` | uint32，默认 `0`，范围 0–10485760 | `offset` | `CSKF_OFFSET` | `--offset` | `download_blob(offset=...)` 的起始字节偏移；本卡任务 JSON 须从 0 开始，非 0 仅用于定长帧调试 |
| `<LENGTH>` | uint32，默认 `0`（不限制），范围 0–10485760 | `length` | `CSKF_LENGTH` | `--length` | `download_blob(length=...)` 的读取长度上限；`0` 表示读到对象尾 |
| `<ETAG>` | string，默认 `""`（取 `list_blobs` 结果） | `etag` | `CSKF_ETAG` | `--etag` | `download_blob(etag=..., match_condition=IfNotModified)` 的种子 ETag，≤120 可打印字符；无种子时用列表返回的 `etag` |
| `<TASK_ID>`（D02 2.2） | string，默认 `""` | `task_id` | `CSKF_TASK_ID` | `--task-id` | 16 位小写十六进制或空串；非空时只处理该任务，便于靶场定向验证 |
| `<STATE_FILE>` | path，默认 `./state/azure-blob-queue-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `processed`/`etags`/`last_key`；≤260 字符、不含 `..` 与 NUL；损坏退出 3 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；显式指定但不存在退出 1 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写；304 去重与空轮询为 `DEBUG` |

本卡自有命令行开关（非 D02 占位符）：`--run`（经 `DefaultAzureCredential` 连接配置端点）、`--selftest`（纯标准库内存自检，不导入 Azure SDK、不联网、不读写磁盘）二选一，未选或多选按 `E_ARG` 退出 1；`--max-cycles <N>`（`0` 表示持续轮询到 Ctrl+C，正数为周期上限）；`--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」。错误归类：未知参数、缺值、CLI 数值语法错、范围/格式/URL/路径/枚举非法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型或环境变量整数解析失败退出 3（`E_VERIFY`）；配置或状态文件读取被拒退出 4（`E_PERM`）。JSON 未知字段忽略并在 `config.loaded` 前记一次 `WARN` 数量，不打印键名或字段值。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成测试值；不含凭据）：

```json
{
  "blob_endpoint": "https://127.0.0.1:10000/devstoreaccount1",
  "queue_endpoint": "https://127.0.0.1:10001/devstoreaccount1",
  "container": "cskf-lab-container",
  "queue": "cskf-lab-queue",
  "prefix": "cskf-lab",
  "client_id": "",
  "max_dequeue": 3,
  "offset": 0,
  "length": 0,
  "etag": "",
  "task_id": "",
  "state_file": "./state/azure-blob-queue-state.json",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；托管标识令牌由 SDK 在运行时获取，不写进该文件；用完删除配置、状态文件与测试容器/队列对象，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生 Azure API 调用；配置文件若误写账户密钥或 SAS 会被磁盘审计看到，故本卡不接受任何凭据类配置字段。

对象与消息格式（隔离靶场示例）：

- 任务对象键 `<PREFIX>/in/<TASK_ID>`，例如 `cskf-lab/in/0f1e2d3c4b5a6978`；内容 `{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"echo","text":"azure-blob-queue lab ok"}`；元数据须带 `sha256`（对象字节的 64 位小写十六进制 SHA-256）与 `task_id`。
- Queue 唤醒消息体 `{"task_id":"0f1e2d3c4b5a6978","key":"cskf-lab/in/0f1e2d3c4b5a6978"}`；`key` 可省略，出现时必须等于对象键；`dequeue_count` 由队列消息系统属性提供，不由消息正文伪造。
- 结果对象键 `<PREFIX>/out/<TASK_ID>`，内容 `{"v":1,"type":"result","task_id":"0f1e2d3c4b5a6978","rc":0,"err":"E_OK","data":"azure-blob-queue lab ok","ts":1797984000000}`，元数据 `{"task_id":"0f1e2d3c4b5a6978","sha256":"<结果摘要>"}`。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `azblobq`）、`event`、`session_id`（固定 `""`）、`task_id`（16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行 ≤4 KiB。主要事件：`config.loaded`、`creds.ready`、`queue.received`、`queue.dequeue_alert`、`blob.listed`、`task.lease_busy`、`task.leased`、`task.downloaded`、`task.not_modified`、`task.missing_object`、`task.verify_failed`、`task.rejected`、`result.uploaded`、`result.exists`、`lease.released`、`state.saved`、`msg.deleted`、`msg.delete_failed`、`cycle.tick`、`cycle.backoff`、`cycle.done`、`selftest.ok`、`fatal`。以下为虚构时间戳与示意数值的成功/告警日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"azblobq","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=run container=cskf-lab-container queue=cskf-lab-queue prefix=cskf-lab max_dequeue=3 log_level=INFO blob_endpoint=https://127.0.0.1:10000/devstoreaccount1 queue_endpoint=https://127.0.0.1:10001/devstoreaccount1 client_id_set=0"}
{"ts":"2026-12-23T08:00:00.250Z","level":"INFO","component":"azblobq","event":"creds.ready","session_id":"","task_id":"","rc":0,"msg":"DefaultAzureCredential initialized managed_identity_client_id_set=0 scope=storage"}
{"ts":"2026-12-23T08:00:00.400Z","level":"INFO","component":"azblobq","event":"queue.received","session_id":"","task_id":"","rc":0,"msg":"wakeups=1 dequeue_max=1"}
{"ts":"2026-12-23T08:00:00.430Z","level":"INFO","component":"azblobq","event":"blob.listed","session_id":"","task_id":"","rc":0,"msg":"prefix=cskf-lab/ candidates=1"}
{"ts":"2026-12-23T08:00:00.600Z","level":"INFO","component":"azblobq","event":"result.uploaded","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result committed task_rc=0 task_err=E_OK overwrite=false","bytes":138,"duration_ms":6}
{"ts":"2026-12-23T08:00:00.620Z","level":"INFO","component":"azblobq","event":"msg.deleted","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"message deleted reason=result_persisted"}
{"ts":"2026-12-23T08:00:40.800Z","level":"WARN","component":"azblobq","event":"queue.dequeue_alert","session_id":"","task_id":"1a2b3c4d5e6f7081","rc":2,"msg":"dequeue_count=4 exceeds max_dequeue=3; left for visibility redelivery","err":"E_NET: dequeue threshold exceeded"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。示例中的字节数与耗时均为示意值。
检测/噪声：本卡 JSONL 是进程自产记录而非 Azure 侧遥测；行内不含 OAuth 令牌、授权头、`x-ms-client-request-id` 原文、对象正文或 SAS。自产日志无告警不表示云端未被记录：存储诊断日志、Activity Log 与 Defender for Storage 仍各自留有服务端记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--run` 达到 `--max-cycles` 正常结束或收到 Ctrl+C（状态文件已保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选运行模式；未知参数或缺值；任何占位符格式/范围/URL/路径/枚举非法；显式 `--config` 不存在；预检容器或队列返回 404 `ResourceNotFoundError`（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | SDK 网络错误或超时、429 `TooManyRequests`（`E_RATE_LIMIT`）、412 `ConditionNotMet`（`E_TIMEOUT`，日志保留 `http_status=412`）、5xx（`E_INTERNAL`）；连续 8 次周期失败退出 2；单个任务瞬时错误不退出，留待可见性重投；状态文件原子写失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAG` | 配置或状态 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超 1 MiB（`E_JSON`）；字段类型不符、环境变量整数解析失败、任务元数据哈希不符或任务 JSON 非法（`E_VERIFY`）；409 `ConditionNotMet`/`LeaseIdMismatchWithBlobOperation`（`E_FRAG`）；`--run` 缺少 `azure-identity`/`azure-storage-blob`/`azure-storage-queue`；`--selftest` 断言失败退出 3 |
| 4 | `E_PERM` / `E_AUTH` | 403 `AuthorizationFailure`/`AuthenticationFailed`（缺容器或队列级 RBAC、共享密钥被禁用而仍用密钥、令牌无效）归 `E_PERM`/`E_AUTH`；配置或状态文件读写 `PermissionError`；预检或轮询中遇权限错误立即退出 4 |

构建：`python3 -m py_compile azure_blob_queue_channel.py`（Python 3.11+；`py_compile` 仅用标准库检查 14 段拼合后的语法，不要求本机安装 Azure SDK；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile`）。

校验：`python3 azure_blob_queue_channel.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 Azure SDK、不打开套接字、不读写磁盘、不需要任何 Azure 凭据；用内存 `FakeCloudPort` 验证四层配置合并、严格 JSON 拒绝、`DefaultAzureCredential` 参数传递、列表与条件下载参数、租约与任务 ID 幂等、SHA-256 校验、`upload_blob(overwrite=false)` 先于 `delete_message`、404/409/412/429 映射与 `dequeue_count` 告警；预期 `stdout` 输出 `self-check ok`、退出码 0，证据状态保持 `文档核对`）。

## 代码单元

源码按职责分为 14 段，文件名 `azure_blob_queue_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/14 段」的 `#` 注释即可，保留为普通注释同样可运行）即得完整单文件程序；所有段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码与级别常量、编译期默认配置字典、占位符字段类型表、ID/摘要正则以及 `CardError`、`AzureStatusError`、`NotModified`、`SkipTask` 与两个数据类。顶层不导入 Azure SDK，保证 `--selftest` 在只装 Python 3.11+ 的离线机器可运行。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# azure_blob_queue_channel.py 第 1/14 段：文件头、导入、常量与受控错误类型
"""Azure Blob Storage/Queue 轮询通道（R-C2X-121，仅隔离靶场教学）。

模式：
  --selftest  纯标准库内存自检（FakeCloudPort），不导入 Azure SDK、不联网、不读写磁盘；
  --run       azure-identity 1.16+ / azure-storage-blob 12.20+ / azure-storage-queue 12.10+
              经 DefaultAzureCredential 访问测试方显式配置的回环或测试订阅端点。

安全边界：默认端点指向本机回环；不读取连接串、账户密钥或 SAS；
任务只执行 ping/echo；日志不记录 OAuth 令牌、授权头、x-ms-client-request-id 原文或对象正文。
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

# D02 第 5.1 节进程退出码分类；所有失败分支统一经 CardError 回到 main。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# D02 第 4.1 节日志级别阈值，低于配置级别的消息不写出。
LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
COMPONENT = "azblobq"  # 同一张卡内 component 固定，便于聚合日志过滤。
MAX_CFG_BYTES = 1048576  # D02 第 2.4 节：配置文件上限 1 MiB。
MAX_LOG_MSG = 256  # D02 第 4.1 节：msg 单行限长 256 字符。
MAX_STATE_IDS = 512  # 状态去重窗口；超窗后仍靠 overwrite=false 与 ETag 兜底。
MAX_CONSECUTIVE_FAIL = 8  # 连续周期失败上限，超过后按 E_INTERNAL 退出 2。
BACKOFF_BASE, BACKOFF_CAP = 1.0, 30.0  # 指数退避基数与上限（秒）。
LEASE_DURATION = 30  # 清单固定租约秒数；仅执行短任务。
RECEIVE_MAX_MESSAGES = 10  # 清单固定单次出队上限。
VISIBILITY_TIMEOUT = 30  # 清单固定消息不可见秒数。
SCOPE_STORAGE = "https://storage.azure.com/.default"  # SDK 取令牌的固定作用域。
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}  # 允许明文 http 的主机白名单。

# 编译期默认宏（对应 D02 第 6 节 CSKF_<NAME>_DEFAULT）；全部为隔离靶场合成值。
DEFAULTS: dict[str, Any] = {
    "blob_endpoint": "https://127.0.0.1:10000/devstoreaccount1",
    "queue_endpoint": "https://127.0.0.1:10001/devstoreaccount1",
    "container": "cskf-lab-container",
    "queue": "cskf-lab-queue",
    "prefix": "cskf-lab",
    "client_id": "",
    "max_dequeue": 3,
    "offset": 0,
    "length": 0,
    "etag": "",
    "task_id": "",
    "state_file": "./state/azure-blob-queue-state.json",
    "log_level": "INFO",
}
# 每个配置字段的预期类型；用于 JSON 字段与环境变量的类型校验（E_VERIFY）。
FIELD_TYPES: dict[str, str] = {
    "blob_endpoint": "str", "queue_endpoint": "str", "container": "str",
    "queue": "str", "prefix": "str", "client_id": "str", "etag": "str",
    "task_id": "str", "state_file": "str", "log_level": "str",
    "max_dequeue": "int", "offset": "int", "length": "int",
}
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")  # D02 <TASK_ID>：16 位小写十六进制。
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")  # 元数据 sha256 的固定格式。
CONTAINER_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{1,61}[a-z0-9])?$")  # Azure 容器/队列命名约束。


class CardError(Exception):
    """受控错误：code 为 D02 退出码 0-4，short 为第 5.2 节错误短码，detail 写入 fatal 日志。"""

    def __init__(self, code: int, short: str, detail: str):
        super().__init__(detail)
        self.code, self.short, self.detail = code, short, detail


class AzureStatusError(Exception):
    """Azure SDK 错误归一类型：保留原始 HTTP 状态码与 error_code 供映射，不携带请求头。"""

    def __init__(self, status_code: int, error_code: str, message: str):
        super().__init__(message)
        self.status_code, self.error_code = status_code, error_code


class NotModified(Exception):
    """download_blob 的 304 条件未变更信号；不是失败，只用于任务去重。"""


class SkipTask(Exception):
    """单任务跳过信号：租约冲突、权限之外的事业态冲突等，不终止整个轮询周期。"""


@dataclass
class BlobItem:
    """list_blobs 返回的最小投影：仅保留 name/etag/size/metadata，不持有完整 BlobProperties。"""

    name: str
    etag: str
    size: int = 0
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass
class QueueMsg:
    """Queue 消息投影：id 与 pop_receipt 用于 delete_message，dequeue_count 用于告警。"""

    id: str
    content: bytes
    pop_receipt: str
    dequeue_count: int = 1
```
条件：见卡头前提；本段为纯声明与标准库导入，不导入 Azure SDK，也不接触网络或磁盘。
检测/噪声：无独立行为，随主流程（配置合并、日志输出、Azure 调用）触发；本段不产生任何可观测事件。

### 2. D02 JSON Lines 日志与脱敏辅助

本段实现 RFC 3339 UTC 毫秒时间戳、`redact_text` 脱敏（剥离 `Bearer`、`sig=`、`sv=` 等可能含令牌或签名的片段）、`emit_log` 按 D02 第 4 节输出固定字段行，以及 `split_short_err` 把 `CardError`/`AzureStatusError` 转成单行 `err` 文本。日志不写令牌、请求 ID 原文、授权头、对象正文与完整 URL 查询串。

```python
# azure_blob_queue_channel.py 第 2/14 段：D02 JSON Lines 日志与脱敏辅助
g_log_level = LEVELS["INFO"]  # 由配置合并后覆盖；模块级变量供全部 emit_log 共享。


def utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入为系统时钟，返回字符串，无失败分支。"""
    now = time.time()
    ms = int(now * 1000)
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms // 1000)) + f".{ms % 1000:03d}Z"


def redact_text(text: str) -> str:
    """把 err 文本中的 Bearer 令牌、SAS 签名参数与查询串替换为 ***；输入任意字符串，返回脱敏文本。"""
    # 只保留错误类别与原因，避免 SDK 异常信息带出 Authorization 或 SAS 查询串。
    s = re.sub(r"(?i)Bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer ***", text)
    s = re.sub(r"(?i)([?&](?:sig|signature|sv|se|spr|sip|skoid)=)[^&\s]+", r"\1***", s)
    s = re.sub(r"(?i)(accountkey|sharedaccesssignature|access_token)\s*[:=]\s*\S+", r"\1=***", s)
    return s.replace("\r", " ").replace("\n", " ")


def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, bytes_: int | None = None,
             duration_ms: int | None = None, task_id: str = "") -> None:
    """按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 g_log_level 直接返回，写失败不改变退出码。"""
    if LEVELS.get(level, 1) < g_log_level:
        return
    # 固定字段每行必出；session_id 恒空串，task_id 仅在合法 16 位十六进制时填入。
    rec: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": COMPONENT,
        "event": event, "session_id": "",
        "task_id": task_id if TASK_ID_RE.fullmatch(task_id) else "",
        "rc": rc, "msg": redact_text(msg)[:MAX_LOG_MSG],
    }
    # 可选字段不适用时省略，不写 null；所有文本字段均经脱敏与长度限制。
    if err:
        rec["err"] = redact_text(err)[:MAX_LOG_MSG]
    if bytes_ is not None and bytes_ >= 0:
        rec["bytes"] = int(bytes_)
    if duration_ms is not None and duration_ms >= 0:
        rec["duration_ms"] = int(duration_ms)
    # ensure_ascii=False 保留中文短句；单行 JSON 不含换行与尾随逗号。
    sys.stderr.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def split_short_err(exc: BaseException) -> tuple[int, str]:
    """把受控异常归类为 (rc, err 短句)；不输出异常对象中的令牌或完整请求头。"""
    if isinstance(exc, CardError):
        return exc.code, f"{exc.short}: {exc.detail}"
    if isinstance(exc, AzureStatusError):
        # 保留原始 HTTP 状态码帮助关联诊断日志，短码由 status_to_short 统一归类。
        return status_to_short(exc)[0], f"http_status={exc.status_code} {exc.error_code}: {exc}"
    return EXIT_NET, f"E_INTERNAL: {type(exc).__name__}"
```
条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变程序退出码。
检测/噪声：无独立行为，随主流程各阶段触发；JSONL 是程序自产记录而非 Azure 侧遥测，行内不含令牌、请求 ID 原文与对象正文。

### 3. 严格 JSON 解析与四层配置合并

本段实现 `strict_json_loads`（拒绝 BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象与尾随内容）和 `build_config`（命令行 > `CSKF_*` 环境变量 > JSON 字段 > `DEFAULTS`），以及 `coerce_value` 类型校验。显式 `--config` 或 `CSKF_CONFIG` 不存在按 `E_ARG` 退出 1，默认配置不存在跳过文件层；类型不符退出 3（`E_VERIFY`）。

```python
# azure_blob_queue_channel.py 第 3/14 段：严格 JSON 解析与四层配置合并
def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：检测重复键并抛 ValueError，避免静默覆盖配置字段。"""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key}")
        out[key] = value
    return out


def _reject_constant(token: str) -> Any:
    """parse_constant：拒绝 JSON 标准之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"invalid JSON constant: {token}")


def strict_json_loads(raw: bytes, where: str) -> dict[str, Any]:
    """解析 UTF-8 无 BOM 的严格 JSON 对象；语法/编码/重复键错误统一抛 CardError(3, E_JSON)。"""
    if len(raw) > MAX_CFG_BYTES or not raw:
        raise CardError(EXIT_VERIFY, "E_JSON", f"{where}: empty or exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{where}: UTF-8 BOM not allowed")
    try:
        text = raw.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"{where}: {exc}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{where}: top-level must be an object")
    return obj


def load_config_file(path: str, explicit: bool) -> dict[str, Any]:
    """读取 JSON 配置层；显式指定但不存在退出 1，读取被拒退出 4，其余失败退出 2。"""
    try:
        with open(path, "rb") as fh:
            return strict_json_loads(fh.read(), "config")
    except FileNotFoundError as exc:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit --config not found") from exc
        emit_log("WARN", "config.load", 1, "default config missing; skipped")
        return {}
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", "config open failed") from exc


def coerce_value(key: str, raw: Any) -> Any:
    """按 FIELD_TYPES 校验单个字段类型；整数只接受十进制字符串或 int（拒绝 bool）。"""
    expected = FIELD_TYPES[key]
    if expected == "int":
        if isinstance(raw, bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key}: bool is not int")
        if isinstance(raw, int):
            return raw
        if isinstance(raw, str) and re.fullmatch(r"[+-]?[0-9]+", raw.strip()):
            return int(raw.strip(), 10)
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key}: not a decimal integer")
    if not isinstance(raw, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key}: expected string")
    return raw


def build_config(args: argparse.Namespace, json_layer: dict[str, Any] | None = None) -> dict[str, Any]:
    """合并 CLI > CSKF_* > JSON > DEFAULTS 四层配置；未知 JSON 键仅记一次 WARN 数量。

    json_layer 仅供 --selftest 注入内存 JSON 层，使自检不读写磁盘。
    """
    explicit = bool(args.config or os.environ.get("CSKF_CONFIG"))
    cfg_path = args.config or os.environ.get("CSKF_CONFIG") or "./cskf.json"
    json_cfg = json_layer if json_layer is not None else load_config_file(cfg_path, explicit)
    unknown = [k for k in json_cfg if k not in FIELD_TYPES]
    if unknown:
        emit_log("WARN", "config.unknown_fields", 0, f"ignored_json_field_count={len(unknown)}")
    cfg = dict(DEFAULTS)
    # 文件层：仅提取已知字段并做类型校验。
    for key, value in json_cfg.items():
        if key in FIELD_TYPES:
            cfg[key] = coerce_value(key, value)
    # 环境变量层：CSKF_ + 字段名大写；空串按未设置处理。
    for key in FIELD_TYPES:
        env_val = os.environ.get("CSKF_" + key.upper())
        if env_val is not None and env_val != "":
            cfg[key] = coerce_value(key, env_val)
    # 命令行层：仅覆盖显式提供的选项。
    for key in FIELD_TYPES:
        cli_val = getattr(args, key, None)
        if cli_val is not None:
            cfg[key] = coerce_value(key, cli_val)
    return cfg
```
条件：见卡头前提；`build_config` 须在 `argparse` 解析之后调用；配置文件 ≤1 MiB 且仅当前用户可读写。
检测/噪声：命令行读取与配置文件打开可由主机文件审计/终端记录看到；无 Azure API 调用；`config.unknown_fields` 只记忽略的字段数量，不打印键名或字段值。

### 4. 配置校验与端点安全约束

本段实现 `validate_config`：校验两个端点 URL（仅回环允许明文 `http`，拒绝 userinfo/query/fragment）、容器与队列命名、`<PREFIX>` 规范化、`<CLIENT_ID>` UUID 格式、`<STATE_FILE>` 路径与数值范围，并设定全局 `g_log_level`。任何非法值在连接 Azure 前退出 1（`E_ARG`）。

```python
# azure_blob_queue_channel.py 第 4/14 段：配置校验与端点安全约束
global g_log_level


def validate_endpoint(url: str, name: str) -> str:
    """校验 Blob/Queue 服务根 URL：绝对 URL、无凭据与查询串、非回环必须 https；返回去尾斜杠的 URL。"""
    from urllib.parse import urlsplit
    if len(url) > 512:
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: URL exceeds 512 chars")
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: malformed URL") from exc
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: scheme must be http(s) with host")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: userinfo/query/fragment forbidden")
    if parts.path.rstrip("/") and not parts.path.startswith("/devstoreaccount1"):
        # 合成回环路径允许 /devstoreaccount1；其他路径可能是伪装的服务根，拒绝。
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: unexpected path")
    host = (parts.hostname or "").lower()
    if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
        # 明文 http 只允许回环；真实测试订阅必须显式使用 https 与最低 TLS 1.2。
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: plaintext http only allowed on loopback")
    return url.rstrip("/")


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """校验并规范化全部最终配置；返回同一字典，非法项抛 CardError(1, E_ARG)。"""
    global g_log_level
    cfg["blob_endpoint"] = validate_endpoint(cfg["blob_endpoint"], "blob_endpoint")
    cfg["queue_endpoint"] = validate_endpoint(cfg["queue_endpoint"], "queue_endpoint")
    # 容器与队列名是 RBAC 授权粒度，必须符合 Azure 命名规则。
    for key in ("container", "queue"):
        if not CONTAINER_RE.fullmatch(cfg[key]):
            raise CardError(EXIT_ARG, "E_ARG", f"{key}: invalid Azure resource name")
    # <PREFIX> 规范化去掉首尾 /，禁止 .. 与 //，防止越出逻辑通道命名空间。
    prefix = cfg["prefix"].strip("/")
    if not 1 <= len(prefix) <= 128 or ".." in prefix or "//" in prefix:
        raise CardError(EXIT_ARG, "E_ARG", "prefix: length 1-128 and no '..' or '//'")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", prefix):
        raise CardError(EXIT_ARG, "E_ARG", "prefix: illegal characters")
    cfg["prefix"] = prefix
    # <CLIENT_ID> 留空表示系统分配托管标识；非空时须为 UUID。
    cid = cfg["client_id"].strip()
    if cid and not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", cid):
        raise CardError(EXIT_ARG, "E_ARG", "client_id: expected UUID or empty")
    cfg["client_id"] = cid
    # 数值范围校验：限制单次读取长度与重投阈值，防止误配置引发大对象拉取或无限重投。
    for key, lo, hi in (("max_dequeue", 1, 100), ("offset", 0, 10485760), ("length", 0, 10485760)):
        if not lo <= cfg[key] <= hi:
            raise CardError(EXIT_ARG, "E_ARG", f"{key}: out of range {lo}-{hi}")
    # <ETAG> 为可选种子；只允许可打印 ASCII，不允许换行与引号以外的控制字符。
    if len(cfg["etag"]) > 120 or any(ord(c) < 32 or ord(c) > 126 for c in cfg["etag"]):
        raise CardError(EXIT_ARG, "E_ARG", "etag: invalid printable string")
    # <TASK_ID> 非空时须符合 D02 16 位小写十六进制格式。
    if cfg["task_id"] and not TASK_ID_RE.fullmatch(cfg["task_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "task_id: expected 16 lowercase hex chars or empty")
    # 状态文件路径限制 ≤260 字符、禁 .. 与 NUL，避免越出工作目录。
    sp = cfg["state_file"]
    if not sp or len(sp) > 260 or ".." in sp or "\x00" in sp:
        raise CardError(EXIT_ARG, "E_ARG", "state_file: invalid path")
    # <LOG_LEVEL> 非枚举按参数错误退出 1，而不是写日志时静默降级。
    if cfg["log_level"] not in LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level: expected DEBUG|INFO|WARN|ERROR")
    g_log_level = LEVELS[cfg["log_level"]]
    return cfg


def emit_config_loaded(cfg: dict[str, Any]) -> None:
    """输出一行 config.loaded；只记非敏感配置字段与 client_id 是否设置，不打印令牌。"""
    emit_log("INFO", "config.loaded", 0,
             "mode=configured container=" + cfg["container"] + " queue=" + cfg["queue"] +
             " prefix=" + cfg["prefix"] + " max_dequeue=" + str(cfg["max_dequeue"]) +
             " blob_endpoint=" + cfg["blob_endpoint"] + " queue_endpoint=" + cfg["queue_endpoint"] +
             " client_id_set=" + ("1" if cfg["client_id"] else "0") +
             " log_level=" + cfg["log_level"])
```
条件：见卡头前提；本段为纯内存配置校验，须在 `build_config` 之后、创建任何云客户端之前执行。
检测/噪声：无独立行为，随主流程触发；`config.loaded` 不打印 `<CLIENT_ID>` 具体值、端点查询串或任何凭据。

### 5. 状态文件读写与原子替换

本段实现 `default_state`、`load_state` 与 `save_state`：保存 `processed`（最近 512 个任务 ID）、`etags`（最近 512 个对象键到 ETag）与 `last_key`。写盘采用同目录临时文件 + `flush`/`fsync` + `os.replace`，并尽力设置 POSIX 0600；状态损坏按 `E_JSON`/`E_VERIFY` 退出 3，不静默归零。

```python
# azure_blob_queue_channel.py 第 5/14 段：状态文件读写与原子替换
def default_state(cfg: dict[str, Any]) -> dict[str, Any]:
    """构造初始状态；<ETAG> 与 <TASK_ID> 仅作可选种子，不把凭据或对象正文放入状态。"""
    return {"v": 1, "processed": [], "etags": {}, "last_key": "", "etag_seed": cfg["etag"]}


def load_state(path: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """读取并严格校验状态文件；不存在返回 default_state，损坏按 E_JSON/E_VERIFY 退出 3。"""
    try:
        with open(path, "rb") as fh:
            obj = strict_json_loads(fh.read(), "state")
    except FileNotFoundError:
        return default_state(cfg)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "state read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", "state open failed") from exc
    # 字段逐一核对类型，避免半损坏状态被当作空集引发重复执行。
    if obj.get("v") != 1 or not isinstance(obj.get("processed"), list) or not isinstance(obj.get("etags"), dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state structure invalid")
    if not all(isinstance(x, str) and TASK_ID_RE.fullmatch(x) for x in obj["processed"]):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state.processed contains invalid task_id")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in obj["etags"].items()):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state.etags contains invalid entry")
    return {"v": 1, "processed": obj["processed"][-MAX_STATE_IDS:],
            "etags": dict(list(obj["etags"].items())[-MAX_STATE_IDS:]),
            "last_key": obj.get("last_key", "") if isinstance(obj.get("last_key", ""), str) else "",
            "etag_seed": cfg["etag"]}


def save_state(path: str, state: dict[str, Any]) -> None:
    """原子写盘状态文件；先截断窗口再序列化，失败抛 E_PERM/E_INTERNAL。"""
    parent = os.path.dirname(os.path.abspath(path))
    payload = json.dumps({
        "v": 1,
        "processed": state["processed"][-MAX_STATE_IDS:],
        "etags": dict(list(state["etags"].items())[-MAX_STATE_IDS:]),
        "last_key": state.get("last_key", ""),
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp = os.path.join(parent, "." + os.path.basename(path) + "." + uuid.uuid4().hex + ".tmp")
    try:
        os.makedirs(parent, exist_ok=True)
        # 临时文件仅当前用户可读写；先写后 flush+fsync，最后原子替换目标路径。
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        emit_log("DEBUG", "state.saved", 0, "state persisted", bytes_=len(payload))
    except PermissionError as exc:
        _unlink_quiet(tmp)
        raise CardError(EXIT_PERM, "E_PERM", "state write denied") from exc
    except OSError as exc:
        _unlink_quiet(tmp)
        raise CardError(EXIT_NET, "E_INTERNAL", "state write failed") from exc


def _unlink_quiet(path: str) -> None:
    """清理失败写盘残留的临时文件；忽略清理异常以避免掩盖原始错误。"""
    try:
        os.unlink(path)
    except OSError:
        pass
```
条件：见卡头前提；本段另需 `<STATE_FILE>` 父目录可写；`--selftest` 不调用本段任何函数。
检测/噪声：主机侧产生状态文件的创建/替换与 `fsync`；文件仅当前用户可读写，不含令牌、SAS、对象正文或完整请求 URL。

### 6. 云端口接口与 `DefaultAzureCredential` 实现

本段定义 `CloudPort` 抽象接口与 `AzureCloudPort`：`connect()` 延迟导入 SDK，用 `DefaultAzureCredential(managed_identity_client_id=<CLIENT_ID>)` 构造 `ContainerClient` 与 `QueueClient`，所有调用经 `_wrap` 把 SDK 异常归一为 `AzureStatusError`（304 转为 `NotModified`）。本段只传作用域给 SDK，不读取或打印令牌。

```python
# azure_blob_queue_channel.py 第 6/14 段：云端口接口与 DefaultAzureCredential 实现
def status_to_short(exc: AzureStatusError) -> tuple[int, str]:
    """把 Azure HTTP 状态码归一到 D02 退出码与短码；不新增短码，412 归入 E_TIMEOUT。"""
    code = exc.error_code.lower()
    if exc.status_code == 404:
        return EXIT_ARG, "E_NOT_FOUND"
    if exc.status_code == 403:
        return EXIT_PERM, "E_AUTH" if "authenticationfailed" in code else "E_PERM"
    if exc.status_code == 429:
        return EXIT_NET, "E_RATE_LIMIT"
    if exc.status_code == 412:
        return EXIT_NET, "E_TIMEOUT"  # D02 未列 412；按条件版本冲突重试归类，日志保留原始状态码。
    if exc.status_code == 409:
        return EXIT_VERIFY, "E_FRAG"  # 租约/条件冲突由上层按 error_code 细分处理。
    if exc.status_code >= 500 or exc.status_code == 0:
        return EXIT_NET, "E_INTERNAL"
    return EXIT_VERIFY, "E_VERIFY"


class CloudPort:
    """自检桩与真实 SDK 共用的最小接口；所有方法在失败时抛 AzureStatusError/NotModified。"""

    def list_blobs(self, prefix: str) -> list[BlobItem]:
        raise NotImplementedError

    def acquire_lease(self, name: str, duration: int = LEASE_DURATION) -> str:
        raise NotImplementedError

    def release_lease(self, name: str, lease_id: str) -> None:
        raise NotImplementedError

    def download_blob(self, name: str, offset: int, length: int, etag: str) -> bytes:
        raise NotImplementedError

    def upload_blob(self, name: str, data: bytes, metadata: dict[str, str], overwrite: bool = False) -> None:
        raise NotImplementedError

    def receive_messages(self, max_messages: int, visibility_timeout: int) -> list[QueueMsg]:
        raise NotImplementedError

    def delete_message(self, message: QueueMsg) -> None:
        raise NotImplementedError

    def close(self) -> None:
        """释放凭据等资源；默认无操作，由子类按需覆盖。"""


class AzureCloudPort(CloudPort):
    """使用 azure-identity 与 azure-storage-* 的真实云端端口；延迟导入以便 --selftest 离线运行。"""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.credential: Any = None
        self.container_client: Any = None
        self.queue_client: Any = None
        self._http_error: Any = None

    def connect(self) -> None:
        """按清单构造 DefaultAzureCredential 与两个客户端；缺依赖或初始化失败按 E_VERIFY/E_AUTH 退出。"""
        try:
            from azure.core.exceptions import HttpResponseError
            from azure.core.match_condition import MatchConditions
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import ContainerClient
            from azure.storage.queue import QueueClient
        except ImportError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "Azure SDK packages missing") from exc
        self._http_error = HttpResponseError
        self._if_not_modified = MatchConditions.IfNotModified
        kwargs = {"managed_identity_client_id": self.cfg["client_id"]} if self.cfg["client_id"] else {}
        # 令牌由 SDK 按需获取并缓存；应用不接触原始 Bearer 值。
        self.credential = DefaultAzureCredential(**kwargs)
        self.container_client = ContainerClient(
            account_url=self.cfg["blob_endpoint"], container_name=self.cfg["container"],
            credential=self.credential)
        self.queue_client = QueueClient(
            account_url=self.cfg["queue_endpoint"], queue_name=self.cfg["queue"],
            credential=self.credential)
        emit_log("INFO", "creds.ready", 0,
                 "DefaultAzureCredential initialized managed_identity_client_id_set=" +
                 ("1" if self.cfg["client_id"] else "0") + " scope=storage")

    def _wrap(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """统一捕获 HttpResponseError：304 转 NotModified，其余保留 status_code/error_code。"""
        try:
            return fn(*args, **kwargs)
        except self._http_error as exc:
            status = exc.status_code or 0
            if status == 304:
                raise NotModified("blob not modified") from exc
            raise AzureStatusError(status, exc.error_code or "", str(exc)) from exc

    def list_blobs(self, prefix: str) -> list[BlobItem]:
        """按 name_starts_with 列举容器对象，投影为 name/etag/size 三字段。"""
        items = self._wrap(self.container_client.list_blobs, name_starts_with=prefix)
        return [BlobItem(b.name, b.etag, getattr(b, "size", 0) or 0,
                         dict(getattr(b, "metadata", {}) or {})) for b in items]

    def acquire_lease(self, name: str, duration: int = LEASE_DURATION) -> str:
        """对任务对象取 30 秒独占租约；409 LeaseAlreadyPresent 由上层按忙处理。"""
        from azure.storage.blob import BlobLeaseClient
        lease = BlobLeaseClient(client=self.container_client.get_blob_client(name))
        return self._wrap(lease.acquire, lease_duration=duration)

    def release_lease(self, name: str, lease_id: str) -> None:
        """使用同一 lease_id 释放租约，避免等待 30 秒自动过期阻塞下一消费者。"""
        from azure.storage.blob import BlobLeaseClient
        lease = BlobLeaseClient(client=self.container_client.get_blob_client(name), lease_id=lease_id)
        self._wrap(lease.release)

    def download_blob(self, name: str, offset: int, length: int, etag: str) -> bytes:
        """条件下载：传 offset/length/etag 与 IfNotModified，304 无正文时抛 NotModified。"""
        if not etag:
            # 条件请求必须带 ETag；列表未返回 etag 时不发无条件下载，避免读到已变更任务。
            raise CardError(EXIT_VERIFY, "E_VERIFY", "download requires non-empty etag")
        client = self.container_client.get_blob_client(name)
        dl = self._wrap(client.download_blob, offset=offset, length=length or None,
                        etag=etag, match_condition=self._if_not_modified)
        return self._wrap(dl.readall)

    def upload_blob(self, name: str, data: bytes, metadata: dict[str, str], overwrite: bool = False) -> None:
        """写结果对象：overwrite=false 对应 If-None-Match:*；大结果由 SDK 自动分块提交。"""
        client = self.container_client.get_blob_client(name)
        self._wrap(client.upload_blob, data=data, overwrite=overwrite, metadata=metadata)

    def receive_messages(self, max_messages: int, visibility_timeout: int) -> list[QueueMsg]:
        """取唤醒消息并投影 id/content/pop_receipt/dequeue_count；不调用 send_message。"""
        msgs = self._wrap(self.queue_client.receive_messages,
                          max_messages=max_messages, visibility_timeout=visibility_timeout)
        return [QueueMsg(m.id, m.content or b"", m.pop_receipt, getattr(m, "dequeue_count", 1) or 1)
                for m in msgs]

    def delete_message(self, message: QueueMsg) -> None:
        """使用最新 pop_receipt 删除消息；失败留待可见性超时重投。"""
        self._wrap(self.queue_client.delete_message, message.id, message.pop_receipt)

    def close(self) -> None:
        """关闭凭据对象；SDK 客户端复用 HTTP 会话，进程退出时随凭据释放。"""
        if self.credential is not None and hasattr(self.credential, "close"):
            self.credential.close()
```
条件：见卡头前提；`--run` 另需安装 `azure-identity` 1.16+、`azure-storage-blob` 12.20+、`azure-storage-queue` 12.10+ 且账户关闭共享密钥、最低 TLS 1.2；`<CLIENT_ID>` 非空时托管标识须已分配并获 RBAC。
检测/噪声：真实调用产生出站 443 到 Blob/Queue 终结点、OAuth2 令牌请求（托管标识 IMDS 或工作负载标识端点）、存储诊断日志的 Blob Read/Write/Delete 与 Queue Get/Delete 及 `callerObjectId`；SDK 默认 User-Agent 与 `x-ms-client-request-id` 可在诊断日志中按请求关联，本卡日志不打印后者原文。

### 7. 内存云桩：Blob 存储与故障注入

本段实现 `FakeCloudPort` 的 Blob 侧：`list_blobs`、`acquire_lease`、`release_lease`、`download_blob` 与 `upload_blob`，并在 `self.calls` 中记录调用顺序供自检断言「结果上传早于删消息」。桩内所有对象与 ETag 均为内存合成值，支持通过 `faults` 注入 404/409/412/429 与 304，不联网、不读写磁盘。

```python
# azure_blob_queue_channel.py 第 7/14 段：内存云桩：Blob 存储与故障注入
class FakeCloudPort(CloudPort):
    """纯标准库内存桩；模拟 Blob/Queue 语义与 HTTP 错误，供 --selftest 离线验证全链路。"""

    def __init__(self, cfg: dict[str, Any], faults: dict[str, list[Any]] | None = None):
        self.cfg = cfg
        self.faults: dict[str, list[Any]] = {k: list(v) for k, v in (faults or {}).items()}
        self.calls: list[str] = []  # 顺序账本：list/acquire/download/upload/delete 等。
        self.blobs: dict[str, dict[str, Any]] = {}
        self.queue: list[dict[str, Any]] = []
        self.clock = 1000.0  # 固定虚拟时钟，使可见性超时测试可重复。
        self._seed_demo()

    def _seed_demo(self) -> None:
        """构造一个合法 ping 任务、一条唤醒消息与一个同前缀的结果对象用于排除测试。"""
        prefix = self.cfg["prefix"]
        tid = "0f1e2d3c4b5a6978"
        body = json.dumps({"v": 1, "task_id": tid, "command": "ping"},
                          separators=(",", ":")).encode("utf-8")
        name = f"{prefix}/in/{tid}"
        self.blobs[name] = {"data": body, "etag": '"etag-v1"', "metadata": {
            "task_id": tid, "sha256": hashlib.sha256(body).hexdigest()}, "lease": None}
        self.blobs[f"{prefix}/out/1111111111111111"] = {
            "data": b"{}", "etag": '"etag-out"', "metadata": {"task_id": "1111111111111111"}, "lease": None}
        self.enqueue({"task_id": tid, "key": name}, dequeue_count=1)

    def take_fault(self, key: str) -> Any | None:
        """按操作名取出一条预置故障；返回 int 状态码或 None（无故障）。"""
        bucket = self.faults.get(key) or []
        return bucket.pop(0) if bucket else None

    def _status(self, key: str, default_code: str) -> None:
        """把预置的 int 状态码转成 AzureStatusError；不影响真实 cloud 路径。"""
        status = self.take_fault(key)
        if status is not None:
            raise AzureStatusError(int(status), default_code, f"injected fault {status} on {key}")

    def list_blobs(self, prefix: str) -> list[BlobItem]:
        """模拟 name_starts_with 列举；按名称排序保证自检输出稳定。"""
        self.calls.append("list_blobs")
        self._status("list_blobs", "AuthorizationFailure")
        return [BlobItem(name, b["etag"], len(b["data"]), dict(b["metadata"]))
                for name, b in sorted(self.blobs.items()) if name.startswith(prefix)]

    def acquire_lease(self, name: str, duration: int = LEASE_DURATION) -> str:
        """模拟 BlobLeaseClient.acquire；租约被占用时返回 409 LeaseAlreadyPresent。"""
        self.calls.append("acquire_lease")
        self._status("acquire_lease", "LeaseAlreadyPresent")
        item = self.blobs.get(name)
        if item is None:
            raise AzureStatusError(404, "BlobNotFound", "blob missing")
        lease = item["lease"]
        if lease is not None and lease[1] > self.clock:
            raise AzureStatusError(409, "LeaseAlreadyPresent", "lease held")
        lease_id = uuid.uuid4().hex
        item["lease"] = (lease_id, self.clock + duration)
        return lease_id

    def release_lease(self, name: str, lease_id: str) -> None:
        """释放自己持有的租约；lease_id 不匹配时返回 409 LeaseIdMismatchWithBlobOperation。"""
        self.calls.append("release_lease")
        item = self.blobs.get(name)
        if item is None or item["lease"] is None or item["lease"][0] != lease_id:
            raise AzureStatusError(409, "LeaseIdMismatchWithBlobOperation", "lease id mismatch")
        item["lease"] = None

    def download_blob(self, name: str, offset: int, length: int, etag: str) -> bytes:
        """模拟条件下载：核对 ETag，处理 304 去重与 offset/length 切片。"""
        self.calls.append("download_blob")
        self._status("download_blob", "ConditionNotMet")
        if name in (self.faults.get("not_modified") or []):
            raise NotModified("blob not modified")
        item = self.blobs.get(name)
        if item is None:
            raise AzureStatusError(404, "BlobNotFound", "blob missing")
        if not etag or etag != item["etag"]:
            # 服务端看到 If-None-Match 与当前 ETag 不一致时返回 412。
            raise AzureStatusError(412, "ConditionNotMet", "etag mismatch")
        end = None if length <= 0 else offset + length
        return item["data"][offset:end]

    def upload_blob(self, name: str, data: bytes, metadata: dict[str, str], overwrite: bool = False) -> None:
        """模拟 upload_blob(overwrite=false)；同名已存在返回 409 BlobAlreadyExists。"""
        self.calls.append("upload_blob")
        self._status("upload_blob", "BlobAlreadyExists")
        if name in self.blobs and not overwrite:
            raise AzureStatusError(409, "BlobAlreadyExists", "result already exists")
        self.blobs[name] = {"data": bytes(data), "etag": '"etag-' + uuid.uuid4().hex[:8] + '"',
                            "metadata": dict(metadata), "lease": None}
```
条件：见卡头前提；本桩仅用于 `--selftest`，不导入 Azure SDK、不产生网络或磁盘事件。
检测/噪声：无独立行为，随 `--selftest` 触发；`self.calls` 只在内存中用于断言调用顺序，不写入日志或文件。

### 8. 内存云桩：Queue 唤醒与重投语义

本段补齐 `FakeCloudPort` 的队列侧：`enqueue`、`receive_messages`（按 `visibility_timeout` 设不可见、递增 `dequeue_count`、返回 `pop_receipt`）与 `delete_message`（校验回执后移除），并在 `receive_messages` 支持注入 429/404/403 以核对错误归类。

```python
# azure_blob_queue_channel.py 第 8/14 段：内存云桩：Queue 唤醒与重投语义
    def enqueue(self, payload: dict[str, Any], dequeue_count: int = 1) -> QueueMsg:
        """向内存队列追加一条唤醒消息；dequeue_count 用于模拟已重投次数。"""
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        msg = {"id": uuid.uuid4().hex, "content": body, "pop_receipt": uuid.uuid4().hex,
               "dequeue_count": dequeue_count, "visible_at": self.clock}
        self.queue.append(msg)
        return QueueMsg(msg["id"], msg["content"], msg["pop_receipt"], msg["dequeue_count"])

    def receive_messages(self, max_messages: int, visibility_timeout: int) -> list[QueueMsg]:
        """模拟 receive_messages：只取可见消息，置不可见并递增 dequeue_count。"""
        self.calls.append("receive_messages")
        self._status("receive_messages", "TooManyRequests")
        out: list[QueueMsg] = []
        for msg in self.queue:
            if len(out) >= max_messages:
                break
            if msg["visible_at"] > self.clock:
                continue
            msg["pop_receipt"] = uuid.uuid4().hex  # 重投会产生新回执，旧回执失效。
            msg["dequeue_count"] += 1 if msg.get("attempted") else 0
            msg["attempted"] = True
            msg["visible_at"] = self.clock + visibility_timeout
            out.append(QueueMsg(msg["id"], msg["content"], msg["pop_receipt"], msg["dequeue_count"]))
        return out

    def advance(self, seconds: float) -> None:
        """推进虚拟时钟，使不可见消息在 visibility_timeout 后重新可见。"""
        self.clock += seconds

    def delete_message(self, message: QueueMsg) -> None:
        """模拟 delete_message：按 id 与最新 pop_receipt 删除；回执失效时返回 404。"""
        self.calls.append("delete_message")
        self._status("delete_message", "PopReceiptMismatch")
        for idx, msg in enumerate(self.queue):
            if msg["id"] == message.id and msg["pop_receipt"] == message.pop_receipt:
                self.queue.pop(idx)
                return
        raise AzureStatusError(404, "MessageNotFound", "message or pop receipt not found")

    def close(self) -> None:
        """内存桩无外部资源可释放；保留接口以与 AzureCloudPort 对齐。"""


def make_port(cfg: dict[str, Any], *, fake: bool, faults: dict[str, list[Any]] | None = None) -> CloudPort:
    """按运行模式选择真实云端端口或内存桩；--run 时才构造 AzureCloudPort。"""
    if fake:
        return FakeCloudPort(cfg, faults)
    port = AzureCloudPort(cfg)
    port.connect()
    return port
```
条件：见卡头前提；`FakeCloudPort` 仅用于 `--selftest`，`make_port(fake=False)` 仅在 `--run` 且已安装 Azure SDK 时调用。
检测/噪声：无独立行为，随 `--selftest` 或 `--run` 触发；内存桩不产生任何出站连接与云端诊断日志。

### 9. 任务/结果编解码、哈希校验与受限执行

本段实现键名构造、SHA-256 摘要与 `hmac.compare_digest` 恒定时间比对、队列唤醒解析、任务 JSON 解析与元数据校验，以及仅支持 `ping`/`echo` 的受限执行函数 `execute_task`。任何格式或摘要异常生成 `rc=1`/`rc=3` 的拒绝结果而不抛给进程顶层。

```python
# azure_blob_queue_channel.py 第 9/14 段：任务/结果编解码、哈希校验与受限执行
def sha256_hex(data: bytes) -> str:
    """计算正文 SHA-256 小写十六进制；用于任务完整性校验与结果上传前元数据。"""
    return hashlib.sha256(data).hexdigest()


def task_key(prefix: str, task_id: str) -> str:
    """构造任务对象键 <PREFIX>/in/<TASK_ID>；调用方须先校验 task_id 格式。"""
    return f"{prefix}/in/{task_id}"


def result_key(prefix: str, task_id: str) -> str:
    """构造结果对象键 <PREFIX>/out/<TASK_ID>；与任务键分目录，避免误覆盖。"""
    return f"{prefix}/out/{task_id}"


def parse_queue_hint(content: bytes) -> dict[str, Any]:
    """解析队列唤醒消息 JSON；格式非法返回空字典，由调用方忽略并留待可见性重投。"""
    try:
        obj = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {}
    return obj if isinstance(obj, dict) else {}


def verify_task_bytes(data: bytes, metadata: dict[str, str], name: str, task_id: str) -> None:
    """核对任务元数据 sha256/task_id 与正文一致；不符抛 CardError(3, E_VERIFY)。"""
    digest = metadata.get("sha256", "")
    meta_tid = metadata.get("task_id", "")
    if not SHA256_RE.fullmatch(digest) or not hmac.compare_digest(digest, sha256_hex(data)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"task sha256 mismatch: {name}")
    if meta_tid != task_id or not TASK_ID_RE.fullmatch(meta_tid):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"task_id mismatch: {name}")


def parse_task(data: bytes, task_id: str) -> dict[str, Any]:
    """解析任务正文 JSON 并核对 v/command/text；非法抛 CardError(1/3)。"""
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "task body is not valid UTF-8 JSON") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "task body must be an object")
    if obj.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "unsupported task version")
    if obj.get("task_id") != task_id or not TASK_ID_RE.fullmatch(str(obj.get("task_id", ""))):
        raise CardError(EXIT_ARG, "E_ARG", "task_id mismatch with object key")
    cmd = obj.get("command")
    if cmd not in ("ping", "echo"):
        raise CardError(EXIT_ARG, "E_ARG", "unsupported command")
    if cmd == "echo" and (not isinstance(obj.get("text"), str) or len(obj["text"]) > 8192):
        raise CardError(EXIT_ARG, "E_ARG", "echo text must be string <= 8192 chars")
    return obj


def execute_task(task: dict[str, Any]) -> dict[str, Any]:
    """受限执行：ping 回 pong，echo 回显文本；不调用 shell/subprocess/eval。"""
    if task["command"] == "ping":
        return {"v": 1, "type": "result", "task_id": task["task_id"],
                "rc": 0, "err": "E_OK", "data": "pong", "ts": int(time.time() * 1000)}
    return {"v": 1, "type": "result", "task_id": task["task_id"],
            "rc": 0, "err": "E_OK", "data": task["text"], "ts": int(time.time() * 1000)}


def reject_result(task_id: str, code: int, short: str, detail: str) -> dict[str, Any]:
    """生成毒丸任务的拒绝结果；不含异常原文中的对象正文或凭据。"""
    return {"v": 1, "type": "result", "task_id": task_id, "rc": code,
            "err": short, "data": redact_text(detail)[:256], "ts": int(time.time() * 1000)}


def result_payload(result: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    """序列化结果并计算上传前 SHA-256 与 task_id 元数据；供 upload_blob 使用。"""
    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return raw, {"task_id": result["task_id"], "sha256": sha256_hex(raw)}
```
条件：见卡头前提；任务对象元数据须含 `sha256` 与 `task_id`；`echo` 文本 ≤8192 字符，不支持任何命令执行。
检测/噪声：无独立行为，随单任务处理触发；哈希校验失败只产生 `task.verify_failed` 日志与拒绝结果，不写对象正文到日志。

### 10. 单任务处理：租约、条件下载、上传与幂等

本段实现 `process_one_task`：先按任务 ID 与状态去重，再 `acquire(lease_duration=30)` → `download_blob(offset, length, etag, IfNotModified)` → 元数据 SHA-256 与正文校验 → 受限执行 → 上传前摘要 → `upload_blob(overwrite=false, metadata=...)` → 状态写盘 → 释放租约 → `delete_message`。任何一步在结果提交前失败都不删消息，留待可见性超时重投；`BlobAlreadyExists` 与 `NotModified` 按幂等成功处理。

```python
# azure_blob_queue_channel.py 第 10/14 段：单任务处理：租约、条件下载、上传与幂等
def _delete_hints(port: CloudPort, hints: list[QueueMsg], task_id: str) -> None:
    """结果持久化后逐条确认队列唤醒消息；删除失败只告警，不回滚已提交的结果。"""
    for msg in hints:
        try:
            port.delete_message(msg)
            emit_log("INFO", "msg.deleted", 0, "message deleted reason=result_persisted", task_id=task_id)
        except AzureStatusError as exc:
            rc, short = status_to_short(exc)
            emit_log("WARN", "msg.delete_failed", rc, "message left for visibility redelivery",
                     err=split_short_err(exc)[1] if rc == 2 else f"{short}: http_status={exc.status_code}",
                     task_id=task_id)


def process_one_task(port: CloudPort, cfg: dict[str, Any], state: dict[str, Any],
                     item: BlobItem, hints: list[QueueMsg]) -> bool:
    """处理单个任务对象；返回 True 表示已去重或结果已提交，False 表示需下一轮重投。"""
    name = item.name
    task_id = name.rsplit("/", 1)[-1]
    if not TASK_ID_RE.fullmatch(task_id):
        emit_log("DEBUG", "task.ignored", 0, "object key suffix is not a task_id", task_id="")
        return True
    if cfg["task_id"] and cfg["task_id"] != task_id:
        return True  # 定向验证模式：只处理指定 <TASK_ID>。
    # 第一层幂等：本地状态已记录该任务 ID，直接补删可能残留的唤醒消息。
    if task_id in state["processed"]:
        emit_log("DEBUG", "task.dedup", 0, "task_id already in processed state", task_id=task_id)
        _delete_hints(port, hints, task_id)
        return True
    started = time.monotonic()
    lease_id = ""
    try:
        # 第二层防重：30 秒独占租约，409 LeaseAlreadyPresent 表示另一消费者在处理。
        lease_id = port.acquire_lease(name, LEASE_DURATION)
        emit_log("INFO", "task.leased", 0, "lease acquired duration=30", task_id=task_id)
        # 条件下载：清单指定 offset/length/etag 与 IfNotModified；304 表示对象未变。
        raw = port.download_blob(name, cfg["offset"], cfg["length"], item.etag)
        emit_log("INFO", "task.downloaded", 0, "task object downloaded", task_id=task_id,
                 bytes_=len(raw), duration_ms=int((time.monotonic() - started) * 1000))
        # 元数据哈希核对失败时不执行、不写结果、不删消息，避免污染结果对象。
        verify_task_bytes(raw, item.metadata, name, task_id)
        task = parse_task(raw, task_id)
        result = execute_task(task)
    except NotModified:
        emit_log("DEBUG", "task.not_modified", 0, "IfNotModified returned 304; skipped", task_id=task_id)
        _release_quiet(port, name, lease_id, task_id)
        return True
    except AzureStatusError as exc:
        rc, short = status_to_short(exc)
        if exc.status_code == 409 and exc.error_code.lower() == "leasealreadypresent":
            emit_log("WARN", "task.lease_busy", 2, "another consumer holds the lease", task_id=task_id)
            return False
        if exc.status_code == 404:
            emit_log("WARN", "task.missing_object", rc, "blob not found; retry next cycle",
                     err=f"{short}: http_status=404", task_id=task_id)
            return False
        if exc.status_code == 429:
            raise CardError(EXIT_NET, "E_RATE_LIMIT", "throttled on task read") from exc
        emit_log("WARN", "task.stage_failed", rc, "task read/lease failed; message not deleted",
                 err=split_short_err(exc)[1], task_id=task_id)
        _release_quiet(port, name, lease_id, task_id)
        return False
    except CardError as exc:
        if exc.code == EXIT_PERM:
            raise
        if exc.short == "E_VERIFY" and ("sha256 mismatch" in exc.detail or "task_id mismatch" in exc.detail):
            # 完整性校验失败：不执行、不写结果、不删消息，等待授权方修正对象或人工处理。
            emit_log("WARN", "task.verify_failed", exc.code, "metadata verification failed; not executed",
                     err=f"{exc.short}: {exc.detail}", task_id=task_id)
            _release_quiet(port, name, lease_id, task_id)
            return False
        # 毒丸任务：生成拒绝结果并照常提交，避免队列消息反复重投。
        result = reject_result(task_id, exc.code, exc.short, exc.detail)
        emit_log("WARN", "task.rejected", exc.code, "task rejected by validation",
                 err=f"{exc.short}: {exc.detail}", task_id=task_id)
    # 上传前计算 SHA-256 并写入元数据；overwrite=false 使重复提交返回 409 去重。
    body, metadata = result_payload(result)
    try:
        port.upload_blob(result_key(cfg["prefix"], task_id), body, metadata, overwrite=False)
        emit_log("INFO", "result.uploaded", 0, "result committed task_rc=" + str(result["rc"]) +
                 " task_err=" + str(result["err"]) + " overwrite=false", task_id=task_id,
                 bytes_=len(body), duration_ms=int((time.monotonic() - started) * 1000))
    except AzureStatusError as exc:
        if exc.status_code == 409 and exc.error_code.lower() == "blobalreadyexists":
            emit_log("INFO", "result.exists", 0, "result object already exists; treated as done", task_id=task_id)
        else:
            rc, _ = status_to_short(exc)
            if rc == EXIT_PERM:
                raise CardError(EXIT_PERM, "E_PERM", "result upload denied") from exc
            emit_log("WARN", "result.upload_failed", rc, "result not committed; message not deleted",
                     err=split_short_err(exc)[1], task_id=task_id)
            _release_quiet(port, name, lease_id, task_id)
            return False
    # 结果已落盘：先写状态，再释放租约，最后确认队列消息。
    state["processed"] = (state["processed"] + [task_id])[-MAX_STATE_IDS:]
    state["etags"][name] = item.etag
    state["last_key"] = name
    save_state(cfg["state_file"], state)
    _release_quiet(port, name, lease_id, task_id)
    _delete_hints(port, hints, task_id)
    return True


def _release_quiet(port: CloudPort, name: str, lease_id: str, task_id: str) -> None:
    """尽力释放租约；释放失败只记 WARN，租约 30 秒后自动过期，不掩盖原始错误。"""
    if not lease_id:
        return
    try:
        port.release_lease(name, lease_id)
    except AzureStatusError as exc:
        emit_log("WARN", "lease.release_failed", 2, "lease will expire after 30s",
                 err=split_short_err(exc)[1], task_id=task_id)
```
条件：见卡头前提；本段另需 `<STATE_FILE>` 可写、租约与 RBAC 允许；`--selftest` 以内存桩运行本段，不连接 Azure。
检测/噪声：云端依次产生 Blob Lease acquire/release、Blob Read（`If-None-Match`）、Blob Write（`x-ms-blob-condition: If-None-Match *`）、Queue Delete 与诊断日志中的 `callerObjectId`；`412`/`409`/`404` 与 `x-ms-client-request-id` 可在存储诊断日志中按 OperationResult 关联。

### 11. 轮询周期：队列唤醒、Blob 补扫与告警

本段实现 `poll_cycle`：一轮先 `receive_messages(max_messages=10, visibility_timeout=30)` 取唤醒并检查 `dequeue_count > <MAX_DEQUEUE>`，再 `list_blobs(name_starts_with=<PREFIX>/)` 补扫权威对象列表；合并两个来源后逐个调用 `process_one_task`，并清理已处理任务的残留唤醒消息。限流 429 抛 `E_RATE_LIMIT` 由外层退避，权限 403 直接上抛退出 4。

```python
# azure_blob_queue_channel.py 第 11/14 段：轮询周期：队列唤醒、Blob 补扫与告警
def poll_cycle(port: CloudPort, cfg: dict[str, Any], state: dict[str, Any]) -> int:
    """执行一个完整轮询周期，返回本轮提交结果的条数；权限/限流类错误向上抛出。"""
    started = time.monotonic()
    hints: dict[str, list[QueueMsg]] = {}
    try:
        messages = port.receive_messages(RECEIVE_MAX_MESSAGES, VISIBILITY_TIMEOUT)
    except AzureStatusError as exc:
        rc, _ = status_to_short(exc)
        if rc == EXIT_PERM:
            raise CardError(EXIT_PERM, "E_PERM", "queue receive denied") from exc
        if exc.status_code == 429:
            raise CardError(EXIT_NET, "E_RATE_LIMIT", "queue receive throttled") from exc
        raise CardError(rc, status_to_short(exc)[1], "queue receive failed") from exc
    emit_log("INFO", "queue.received", 0, "wakeups=" + str(len(messages)),
             bytes_=sum(len(m.content) for m in messages))
    # 唤醒消息只作提示；超过 <MAX_DEQUEUE> 不执行、不删除，留待可见性重投或人工处置。
    for msg in messages:
        hint = parse_queue_hint(msg.content)
        tid = hint.get("task_id", "")
        if not isinstance(tid, str) or not TASK_ID_RE.fullmatch(tid):
            emit_log("DEBUG", "queue.orphan_hint", 0, "invalid wakeup payload; left for redelivery")
            continue
        if msg.dequeue_count > cfg["max_dequeue"]:
            emit_log("WARN", "queue.dequeue_alert", EXIT_NET,
                     "dequeue_count=" + str(msg.dequeue_count) + " exceeds max_dequeue=" +
                     str(cfg["max_dequeue"]) + "; left for visibility redelivery",
                     err="E_NET: dequeue threshold exceeded", task_id=tid)
            continue
        hints.setdefault(tid, []).append(msg)
    # 补齐已处理任务的残留唤醒消息删除（例如上次 delete_message 失败）。
    for tid, msgs in list(hints.items()):
        if tid in state["processed"]:
            emit_log("DEBUG", "task.dedup", 0, "hint already processed", task_id=tid)
            _delete_hints(port, msgs, tid)
            hints.pop(tid, None)
    # Blob 列表是权威任务来源；name_starts_with 覆盖 <PREFIX>/ 以包含 in/ 与 out/。
    try:
        items = port.list_blobs(cfg["prefix"] + "/")
    except AzureStatusError as exc:
        rc, _ = status_to_short(exc)
        if rc == EXIT_PERM:
            raise CardError(EXIT_PERM, "E_PERM", "blob list denied") from exc
        if exc.status_code == 429:
            raise CardError(EXIT_NET, "E_RATE_LIMIT", "blob list throttled") from exc
        raise CardError(rc, status_to_short(exc)[1], "blob list failed") from exc
    in_prefix = cfg["prefix"] + "/in/"
    candidates = [it for it in items if it.name.startswith(in_prefix)
                  and TASK_ID_RE.fullmatch(it.name.rsplit("/", 1)[-1])]
    emit_log("INFO", "blob.listed", 0, "prefix=" + cfg["prefix"] + "/ candidates=" + str(len(candidates)))
    # 唤醒提示的任务排在列表前面，其余任务靠列表补扫兜底。
    ordered = [it for it in candidates if it.name.rsplit("/", 1)[-1] in hints]
    seen = {it.name for it in ordered}
    ordered.extend(it for it in candidates if it.name not in seen)
    committed = 0
    for it in ordered:
        tid = it.name.rsplit("/", 1)[-1]
        try:
            if process_one_task(port, cfg, state, it, hints.get(tid, [])):
                committed += 1
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            emit_log("WARN", "task.stage_failed", exc.code, "task left for redelivery",
                     err=f"{exc.short}: {exc.detail}", task_id=tid)
    emit_log("INFO", "cycle.tick", 0, "committed=" + str(committed),
             duration_ms=int((time.monotonic() - started) * 1000))
    return committed


def run_loop(port: CloudPort, cfg: dict[str, Any], state: dict[str, Any], max_cycles: int) -> None:
    """按 max_cycles 运行轮询；0 表示持续到 Ctrl+C，连续 8 次失败按 E_INTERNAL 退出 2。"""
    cycles = 0
    failures = 0
    while max_cycles == 0 or cycles < max_cycles:
        cycles += 1
        try:
            poll_cycle(port, cfg, state)
            failures = 0
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            failures += 1
            delay = min(BACKOFF_BASE * (2 ** min(failures - 1, 5)), BACKOFF_CAP)
            emit_log("WARN", "cycle.backoff", exc.code, "backoff_seconds=" + f"{delay:.1f}",
                     err=f"{exc.short}: {exc.detail}")
            if failures >= MAX_CONSECUTIVE_FAIL:
                raise CardError(EXIT_NET, "E_INTERNAL", "consecutive cycle failures reached limit") from exc
            if max_cycles == 0 or cycles < max_cycles:
                time.sleep(delay)
        except KeyboardInterrupt:
            emit_log("INFO", "cycle.stop", 0, "polling stopped by operator")
            return
    emit_log("INFO", "cycle.done", 0, "cycles=" + str(cycles))
```
条件：见卡头前提；本段另需队列消息含 `task_id` 提示（无提示时仍由 Blob 列表补扫）；`max_cycles=0` 仅用于 `--run` 长驻模式。
检测/噪声：队列侧可见 `Get Messages`/`Delete Message` 周期与 `dequeueCount` 增长；Blob 侧可见 `List Blobs` 与后续 Read/Write；`429` 与 `412` 在诊断日志 OperationResult 中可统计，规则名与阈值**写卡时回填**。

### 12. 离线自检：配置合并、严格 JSON 与错误映射

本段实现 `selftest_config_and_errors`：在纯内存中断言严格 JSON 拒绝规则、四层配置优先级、端点与占位符校验、HTTP 状态码到 D02 短码映射以及日志脱敏。全部断言不导入 Azure SDK、不联网、不读写磁盘。

```python
# azure_blob_queue_channel.py 第 12/14 段：离线自检：配置合并、严格 JSON 与错误映射
def _assert(cond: bool, message: str) -> None:
    """自检断言；失败抛 E_VERIFY(3)，由 main 写 fatal 日志并返回退出码 3。"""
    if not cond:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "selftest: " + message)


def selftest_config_and_errors() -> dict[str, Any]:
    """核对严格 JSON、四层合并、配置校验、状态码映射与脱敏；返回合并后的配置供通道自检复用。"""
    # 1) 严格 JSON：BOM、空文件、重复键、NaN、顶层非对象、尾随内容均须按 E_JSON 拒绝。
    for bad in (b"", b"\xef\xbb\xbf{\"a\":1}", b"{\"a\":1,\"a\":2}",
                b"{\"a\":NaN}", b"[1,2]", b"{\"a\":1} trailing"):
        try:
            strict_json_loads(bad, "selftest")
            _assert(False, "strict_json_loads accepted invalid JSON")
        except CardError as exc:
            _assert(exc.short == "E_JSON", "invalid JSON returned wrong short code")
    good = strict_json_loads(b'{"prefix":"cskf-lab","log_level":"DEBUG"}', "selftest")
    _assert(good["prefix"] == "cskf-lab", "valid JSON rejected")
    # 2) 字段类型校验：布尔不得当整数，整数字符串应被接受。
    _assert(coerce_value("max_dequeue", "3") == 3, "decimal string coercion failed")
    for bad_val in (True, "1.5", "abc"):
        try:
            coerce_value("max_dequeue", bad_val)
            _assert(False, "coerce_value accepted invalid int")
        except CardError as exc:
            _assert(exc.short == "E_VERIFY", "coerce_value wrong short code")
    # 3) 四层优先级：CLI > CSKF_* > JSON > DEFAULTS；注入内存 JSON 层，不读磁盘，环境变量在 finally 恢复。
    saved = os.environ.get("CSKF_PREFIX")
    try:
        os.environ["CSKF_PREFIX"] = "env-prefix"
        ns = argparse.Namespace(config=None, prefix="cli-prefix")
        merged = build_config(ns, json_layer={"prefix": "json-prefix", "max_dequeue": "7"})
        _assert(merged["prefix"] == "cli-prefix", "CLI must override env")
        _assert(merged["max_dequeue"] == 7, "JSON integer coercion failed")
        ns = argparse.Namespace(config=None, prefix=None)
        merged = build_config(ns, json_layer={"prefix": "json-prefix"})
        _assert(merged["prefix"] == "env-prefix", "env must override JSON")
        os.environ.pop("CSKF_PREFIX", None)
        merged = build_config(ns, json_layer={"prefix": "json-prefix"})
        _assert(merged["prefix"] == "json-prefix", "JSON must override default")
        merged = build_config(ns, json_layer={})
        _assert(merged["prefix"] == DEFAULTS["prefix"], "default layer mismatch")
    finally:
        if saved is None:
            os.environ.pop("CSKF_PREFIX", None)
        else:
            os.environ["CSKF_PREFIX"] = saved
    # 4) 占位符与端点校验：非回环明文 http、非 UUID 客户端 ID、越界数值均须退出 1。
    cfg = validate_config(dict(DEFAULTS))
    _assert(cfg["prefix"] == "cskf-lab", "prefix normalization failed")
    for key, bad in (("blob_endpoint", "http://127.0.0.2:10000"), ("client_id", "not-a-uuid"),
                     ("prefix", "a/../b"), ("max_dequeue", 0), ("log_level", "TRACE"),
                     ("state_file", "../escape.json"), ("container", "Upper_Case")):
        broken = dict(DEFAULTS)
        broken[key] = bad
        try:
            validate_config(broken)
            _assert(False, f"validate_config accepted bad {key}")
        except CardError as exc:
            _assert(exc.code == EXIT_ARG, f"bad {key} must exit 1")
    # 5) 状态码映射：404/403/429/412/409/503 与 D02 退出码/短码表一致。
    for status, code, short in ((404, 1, "E_NOT_FOUND"), (403, 4, "E_PERM"),
                                (429, 2, "E_RATE_LIMIT"), (412, 2, "E_TIMEOUT"),
                                (409, 3, "E_FRAG"), (503, 2, "E_INTERNAL")):
        got_code, got_short = status_to_short(AzureStatusError(status, "TestError", "test"))
        _assert((got_code, got_short) == (code, short), f"status {status} mapped incorrectly")
    # 6) 日志脱敏：Bearer 令牌与 SAS 签名参数必须以 *** 替代。
    _assert("Bearer ***" in redact_text("Authorization: Bearer abc.def-123"), "Bearer not redacted")
    _assert("sig=***" in redact_text("https://127.0.0.1/blob?sig=deadbeef&sv=2026"), "SAS not redacted")
    return cfg
```
条件：见卡头前提；本段只操作内存与 `os.environ`（在 `finally` 中恢复原值），不导入 Azure SDK、不读写磁盘。
检测/噪声：无独立行为，随 `--selftest` 触发；不产生 Azure API 调用或主机文件改动。

### 13. 离线自检：全链路顺序与失败分支

本段实现 `selftest_channel`：用 `FakeCloudPort` 依次验证正常提交与「结果上传早于删消息」顺序、二次去重、304/409 租约冲突/412/429/404、元数据哈希不符不执行不删消息、`dequeue_count > <MAX_DEQUEUE>` 告警、毒丸任务拒绝结果与 `BlobAlreadyExists` 幂等。

```python
# azure_blob_queue_channel.py 第 13/14 段：离线自检：全链路顺序与失败分支
def selftest_channel(cfg: dict[str, Any]) -> None:
    """在内存桩上跑通主链路与全部关键失败分支；任一断言失败抛 E_VERIFY(3)。"""
    tid = "0f1e2d3c4b5a6978"
    in_name, out_name = task_key(cfg["prefix"], tid), result_key(cfg["prefix"], tid)
    # 1) 正常链路：租约 → 条件下载 → 结果上传 → 状态写盘 → 释放租约 → 删消息。
    port = FakeCloudPort(cfg)
    state = default_state(cfg)
    _assert(poll_cycle(port, cfg, state) == 1, "happy path did not commit one task")
    _assert(tid in state["processed"], "processed state missing task_id")
    _assert(port.blobs[out_name]["metadata"]["task_id"] == tid, "result metadata missing task_id")
    _assert("acquire_lease" in port.calls and "release_lease" in port.calls, "lease calls missing")
    _assert(port.calls.index("upload_blob") < port.calls.index("delete_message"),
            "result upload must precede message deletion")
    # 2) 二次轮询：任务 ID 已在 processed，不再上传对象。
    _assert(poll_cycle(port, cfg, state) == 1, "dedup cycle should report handled task")
    _assert(port.calls.count("upload_blob") == 1, "duplicate result upload detected")
    # 3) 304 条件未变：跳过下载正文，不执行、不上传、不删消息。
    port = FakeCloudPort(cfg, {"not_modified": [in_name]})
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 0, "304 should not commit")
    _assert(port.calls.count("upload_blob") == 0 and port.calls.count("delete_message") == 0,
            "304 must not upload or delete")
    # 4) 409 租约被占用：跳过本任务，留待下一轮。
    port = FakeCloudPort(cfg, {"acquire_lease": [409]})
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 0, "busy lease should not commit")
    _assert(port.calls.count("upload_blob") == 0, "busy lease must not upload")
    # 5) 412 ETag 条件冲突：不执行、不删消息。
    port = FakeCloudPort(cfg, {"download_blob": [412]})
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 0, "412 should not commit")
    _assert(port.calls.count("upload_blob") == 0 and port.calls.count("delete_message") == 0,
            "412 must not upload or delete")
    # 6) 429 限流与 404 列表失败：周期抛 E_RATE_LIMIT / E_NOT_FOUND 交外层退避。
    for key, short in (("receive_messages", "E_RATE_LIMIT"), ("list_blobs", "E_NOT_FOUND")):
        port = FakeCloudPort(cfg, {key: [429 if short == "E_RATE_LIMIT" else 404]})
        try:
            poll_cycle(port, cfg, default_state(cfg))
            _assert(False, f"{key} fault did not raise")
        except CardError as exc:
            _assert(exc.short == short, f"{key} mapped to wrong short code")
    # 7) 元数据哈希不符：不执行、不写结果、不删消息。
    port = FakeCloudPort(cfg)
    port.blobs[in_name]["data"] = b'{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"ping"}'
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 0, "hash mismatch should not commit")
    _assert(port.calls.count("upload_blob") == 0 and port.calls.count("delete_message") == 0,
            "hash mismatch must not upload or delete")
    # 8) dequeue_count > <MAX_DEQUEUE>：告警并留消息，不执行新任务。
    cfg_alert = dict(cfg, max_dequeue=3)
    port = FakeCloudPort(cfg_alert)
    port.queue.clear()
    port.enqueue({"task_id": tid, "key": in_name}, dequeue_count=5)
    _assert(poll_cycle(port, cfg_alert, default_state(cfg_alert)) == 0, "alert cycle should not commit")
    _assert(port.calls.count("upload_blob") == 0 and port.calls.count("delete_message") == 0,
            "dequeue alert must leave message untouched")
    # 9) 毒丸任务：写 rc=1/E_ARG 拒绝结果并确认消息，避免永久重投。
    port = FakeCloudPort(cfg)
    bad = json.dumps({"v": 1, "task_id": tid, "command": "shell"}, separators=(",", ":")).encode("utf-8")
    port.blobs[in_name]["data"] = bad
    port.blobs[in_name]["metadata"]["sha256"] = sha256_hex(bad)
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 1, "poison task should commit rejection")
    rej = json.loads(port.blobs[out_name]["data"].decode("utf-8"))
    _assert(rej["rc"] == 1 and rej["err"] == "E_ARG", "poison result rc/err mismatch")
    # 10) 结果对象已存在（409 BlobAlreadyExists）：按幂等成功并确认消息。
    port = FakeCloudPort(cfg)
    port.blobs[out_name] = {"data": b"{}", "etag": '"etag-prev"',
                            "metadata": {"task_id": tid, "sha256": sha256_hex(b"{}")}, "lease": None}
    _assert(poll_cycle(port, cfg, default_state(cfg)) == 1, "existing result should be treated as done")
    _assert(port.calls.count("delete_message") == 1, "existing result must delete wakeup message")
```
条件：见卡头前提；本段仅操作内存桩，不导入 Azure SDK、不联网、不读写磁盘。
检测/噪声：无独立行为，随 `--selftest` 触发；全部断言在内存中完成，不产生 Azure 侧遥测。

### 14. 命令行解析与程序入口

本段定义 `LabParser`（把 argparse 错误统一为 `E_ARG`/退出 1）与 `main`：`--selftest` 只运行第 12、13 段并输出 `self-check ok`；`--run` 按状态加载、配置记录、凭据初始化、轮询循环的顺序执行，所有 `CardError` 由 `finally` 关闭端口后写 `fatal` 并返回 0–4 退出码。

```python
# azure_blob_queue_channel.py 第 14/14 段：命令行解析与程序入口
class LabParser(argparse.ArgumentParser):
    """覆盖 argparse.error 以符合 D02：参数错误写 E_ARG 并退出 1，而非 argparse 默认退出 2。"""

    def error(self, message: str) -> None:
        raise CardError(EXIT_ARG, "E_ARG", message)


def build_parser() -> LabParser:
    """构造命令行解析器；所有占位符均可用 --<snake_case 转 kebab-case> 覆盖。"""
    parser = LabParser(description="Azure Blob Storage/Queue polling channel (R-C2X-121, lab only)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="connect via DefaultAzureCredential")
    mode.add_argument("--selftest", action="store_true", help="offline stdlib-only in-memory self-check")
    parser.add_argument("--config", default=None, help="optional JSON config path")
    parser.add_argument("--max-cycles", type=int, default=0, help="0 = run until Ctrl+C")
    for key in FIELD_TYPES:
        parser.add_argument("--" + key.replace("_", "-"), default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """程序入口；解析配置、分派自检或云端轮询，返回 D02 退出码 0-4。"""
    try:
        args = build_parser().parse_args(argv)
        cfg = validate_config(build_config(args))
        if args.max_cycles < 0:
            raise CardError(EXIT_ARG, "E_ARG", "max_cycles must be >= 0")
        if args.selftest:
            checked = selftest_config_and_errors()
            selftest_channel(checked)
            emit_log("INFO", "selftest.ok", 0, "self-check ok")
            print("self-check ok")
            return EXIT_OK
        emit_config_loaded(cfg)
        state = load_state(cfg["state_file"], cfg)
        port = make_port(cfg, fake=False)
        try:
            run_loop(port, cfg, state, args.max_cycles)
        finally:
            port.close()
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except Exception as exc:
        # 未预期异常不输出堆栈或请求头，统一按 E_INTERNAL(2) 收束。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    raise SystemExit(main())
```
条件：见卡头前提；`--run` 仅在已授权隔离靶场或 Azure 测试订阅运行；`--selftest` 可完全离线执行。
检测/噪声：成功运行产生 `config.loaded`、`creds.ready` 与 `cycle.done` 日志及云端诊断日志；`fatal` 日志按 D02 退出码 0–4 与短码收束，不含令牌、请求 ID 原文、对象正文或 SAS。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不创建凭据、不访问 Azure | 0 | `E_OK` |
| `--selftest` | 纯标准库内存桩跑通严格 JSON、四层合并、状态码映射、租约/条件下载/上传/删消息顺序与全部失败分支，`stdout` 输出 `self-check ok` | 0 | `E_OK`（`selftest.ok`） |
| 正常单任务 | `receive_messages` → `list_blobs` → `acquire(30)` → `download_blob(IfNotModified)` → 哈希校验 → 受限执行 → `upload_blob(overwrite=false)` → 状态写盘 → `release` → `delete_message` | 0 | `E_OK`（`result.uploaded`/`msg.deleted`/`cycle.done`） |
| `download_blob` 返回 304 或结果对象已存在（409 `BlobAlreadyExists`） | 视为幂等去重，不执行、不重复写结果；304 留消息待重投，409 确认消息 | 0 | `E_OK`（`task.not_modified`/`result.exists`） |
| 租约被占用（409 `LeaseAlreadyPresent`） | 跳过该任务，不执行、不删消息，下一轮重试 | 0（周期继续） | `E_NET`（`task.lease_busy`） |
| 412 `ConditionNotMet`、404 `BlobNotFound`、任务瞬时 5xx | 不执行、不写结果、不删消息；等 30 秒可见性超时重投，连续失败进入指数退避 | 0（周期继续） | `E_TIMEOUT` / `E_NOT_FOUND` / `E_INTERNAL`（`task.stage_failed`） |
| 429 `TooManyRequests` | 周期抛 `E_RATE_LIMIT` 并按指数退避；连续 8 次周期失败退出 2 | 2（达上限时） | `E_RATE_LIMIT` → `E_INTERNAL`（`cycle.backoff`/`fatal`） |
| `dequeue_count > <MAX_DEQUEUE>` | 记录告警，不执行、不删消息，留待可见性重投或队列死信策略处置 | 0（周期继续） | `E_NET`（`queue.dequeue_alert`） |
| 任务元数据 `sha256`/`task_id` 不符 | 不执行、不写结果、不删消息，释放租约并记告警 | 0（周期继续） | `E_VERIFY`（`task.verify_failed`） |
| 任务 JSON 非法、版本不符或命令不支持 | 写 `rc=1`/`rc=3` 的拒绝结果并提交，标记已处理与确认消息，避免毒丸循环 | 0（周期继续） | `E_ARG`/`E_JSON`/`E_VERSION`（`task.rejected`） |
| 403 `AuthorizationFailure`、缺 RBAC 或凭据无效 | 预检或轮询中立即停止，不重试 | 4 | `E_PERM` / `E_AUTH`（`fatal`） |
| 容器/队列不存在（预检 404）、显式 `--config` 不存在 | 启动阶段拒绝，不进入循环 | 1 | `E_NOT_FOUND` / `E_ARG`（`fatal`） |
| 配置/状态 JSON 语法错、BOM、重复键、顶层非对象、超 1 MiB、类型不符 | 文件层或状态层拒绝，不静默归零 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 命令行参数非法、占位符越界/格式错、`--run` 与 `--selftest` 未选或多选 | 参数校验失败 | 1 | `E_ARG`（`fatal`） |
| 配置或状态文件读写被拒 | 权限错误，不继续运行 | 4 | `E_PERM`（`fatal`） |
| Ctrl+C 或达到 `--max-cycles` | 正常结束并保留状态文件与租约释放结果 | 0 | `E_OK`（`cycle.stop`/`cycle.done`） |

## 对应检测观测

以下观测点按 Azure 存储诊断日志、Azure Activity Log、Defender for Storage 与出站网络遥测的公开字段整理；本卡只做文档核对，未在实机或测试订阅采集事件，规则名与阈值**写卡时回填**，误报条件逐项列出。

- **Azure 存储诊断日志（Blob Data Events / Queue Data Events）**：在测试存储账户启用 `StorageBlobLogs` 与 `StorageQueueLogs` 类别后，重点核对操作 `ListBlobs`、`GetBlob`（Blob Read）、`PutBlob`/`PutBlock`/`PutBlockList`（Blob Write，大结果自动分块时会出现 `PutBlock` + `PutBlockList`）、`AcquireBlobLease`/`ReleaseBlobLease`、`GetMessages`（Queue Get）、`DeleteMessage`（Queue Delete）；关键字段 `OperationName`、`OperationResult`、`StatusCode`、`StatusText`、`CallerObjectId`（托管标识的对象 ID，可与 `<CLIENT_ID>` 关联）、`AuthenticationType`（应为 `OAuth`，而非 `AccountKey`/`SAS`）、`UserAgentHeader`、`RequestHeader.x-ms-client-request-id`、`Uri`、`ObjectKey`、`ClientIP`。异常组合包括：同一 `CallerObjectId` 周期性 `GetMessages` + `ListBlobs` + `GetBlob` + `PutBlob` + `DeleteMessage` 的固定顺序；`StatusCode` 404/409/412/429 集中出现；`x-ms-client-request-id` 由单一进程连续生成且 `UserAgentHeader` 与常规应用/SDK 版本不符；`ObjectKey` 集中在 `<PREFIX>/in/` 与 `<PREFIX>/out/`。误报来自合法使用同一 SDK 的备份、同步与批处理作业，需结合 `CallerObjectId`、RBAC 范围与对象前缀基线降噪。
- **Azure Activity Log 与账户配置变更**：核对 `Microsoft.Authorization/roleAssignments/write|delete`（谁在容器级授予 `Storage Blob Data Contributor`、队列级授予 `Storage Queue Data Message Processor`）、`Microsoft.Storage/storageAccounts/write`（`allowSharedKeyAccess`、`minimumTlsVersion`、网络规则、`allowBlobPublicAccess`、私有终结点变更）与 `Microsoft.Storage/storageAccounts/listKeys/action`（应为零或仅授权管理员操作；出现即提示共享密钥被取用）。若托管标识被额外授予 `Contributor`、账户级数据所有者或生成 SAS/密钥，应作为高优先级排查项。误报来自正常 IaC 部署与定期密钥轮换，需与变更单比对。
- **Defender for Storage 告警**：启用 Defender for Storage 后关注异常存储访问、可疑 SAS/签名、恶意文件上传扫描结果与访问模式突变告警；本卡使用 OAuth 托管标识、关闭共享密钥，因此任何针对该账户的 `AccountKey`/SAS 告警或账户外 `CallerObjectId` 访问都值得核查。告警触发条件、灵敏度与抑制窗口**写卡时回填**，未在本卡实测。
- **出站网络与终结点观测**：客户端侧可见到 Blob/Queue 终结点的出站 443 周期连接（私有终结点场景为专用链路，无公网出口）；代理/TLS 终止侧可见 SNI、HTTP 方法 `GET`/`PUT`、状态码 404/412/429、`Authorization: Bearer` 与 SDK User-Agent（`azure-storage-python`/`azure-identity` 系列）、`x-ms-client-request-id` 与固定 `<PREFIX>/in/`、`/<CONTAINER>/<PREFIX>/out/` 路径。启用「禁用公网访问 + 私有终结点」时，任何来自公网 IP 的 Blob/Queue 请求都是基线偏离。误报来自其他合法 Azure SDK 客户端，需结合 `CallerObjectId` 与请求路径前缀过滤。
- **ATT&CK 与库内检测资料**：`T1567.002`（Exfiltration Over Web Service: Exfiltration to Code Repository，对应把结果写入云存储对象外传的形态）与 `T1102.002`（Web Service: Bidirectional Communication，对应 Blob 下行 + Queue 唤醒的双向通道）；编号与名称仅作出处标注，详见 [MITRE ATT&CK T1567.002](https://attack.mitre.org/techniques/T1567/002/) 与 [T1102.002](https://attack.mitre.org/techniques/T1102/002/)。库内相关资料见 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[区分 Azure Blob 账号开关与容器匿名级别.md](../../../../云与容器/Azure云服务/区分 Azure Blob 账号开关与容器匿名级别.md) 与 [来源说明：Azure Storage、RBAC 与 Monitor 工程文档选集](../../../../参考资料/来源说明/Azure%20Storage、RBAC%20与%20Monitor%20工程文档选集.md)；本卡专属 Azure 检测规则名与阈值**写卡时回填**，未实测告警命中与误报率。

## 清理与回滚

本卡静态撰写阶段未改动云资源；以下步骤供读者在隔离靶场或 Azure 测试订阅实际验证后执行，写卡时未执行。

- **停止进程与本地产物**：在运行 `azure_blob_queue_channel.py --run` 的终端按 Ctrl+C，确认自建进程已退出；删除临时 `cskf.json`、`<STATE_FILE>`、`stderr` 日志、`__pycache__/` 与 `--selftest` 产生的任何临时文件；清除当前 shell 中的 `CSKF_*` 环境变量（Bash `unset CSKF_BLOB_ENDPOINT CSKF_QUEUE_ENDPOINT CSKF_CONTAINER CSKF_QUEUE CSKF_PREFIX CSKF_CLIENT_ID CSKF_MAX_DEQUEUE CSKF_OFFSET CSKF_LENGTH CSKF_ETAG CSKF_TASK_ID CSKF_STATE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`；PowerShell `Remove-Item Env:CSKF_*`），并在新会话复验为空。
- **清理队列与容器对象**：先核对测试账户与容器/队列确为一次性靶场资源，再用授权账户删除 `<PREFIX>/in/` 与 `<PREFIX>/out/` 下的测试对象（例如 `az storage blob delete-batch --account-name <测试账户> --container-name <CONTAINER> --source <PREFIX>` 与 `az storage message clear --account-name <测试账户> --queue-name <QUEUE>`，若启用托管标识 OAuth 需加 `--auth-mode login`）；不要删除非测试前缀的对象。完成后可删除自建测试容器与队列，或整组删除一次性测试资源组（由测试方按自有命名执行，不在此硬编码订阅或资源组名）。
- **回滚 RBAC 与账户配置**：删除为本卡授予的角色分配（容器级 `Storage Blob Data Contributor`、队列级 `Storage Queue Data Message Processor`），例如按 `<CLIENT_ID>` 与 `<CONTAINER>`/`<QUEUE>` 的作用域用 `az role assignment delete` 逐条移除；恢复测试账户的 `allowSharedKeyAccess`、`minimumTlsVersion`、网络规则、诊断设置与 Defender for Storage 配置到测试前备份值。若诊断日志曾导出到日志分析工作区或存储账户，按测试方保留策略删除仅含本次测试数据的表/行，不删除他人日志。
- **轮换与复验**：测试期间如生成过用户分配托管标识、测试证书或临时凭据，按测试订阅策略禁用或轮换；复验 `az role assignment list --assignee <CLIENT_ID>` 无本卡测试角色、`<CONTAINER>`/`<QUEUE>` 无残留测试对象、`stderr` 日志状态文件与 `CSKF_*` 环境变量已清除，且账户诊断设置与网络规则与测试前一致；恢复一次性虚拟机快照可覆盖上述本地改动。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-121 需求行与交付约定）。
- [S3对象与SQS队列通道.md](S3对象与SQS队列通道.md)（同类云通道的凭据最小化、先落盘再确认与重投语义对照）、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[区分 Azure Blob 账号开关与容器匿名级别.md](../../../../云与容器/Azure云服务/区分 Azure Blob 账号开关与容器匿名级别.md)、[来源说明：Azure Storage、RBAC 与 Monitor 工程文档选集](../../../../参考资料/来源说明/Azure%20Storage、RBAC%20与%20Monitor%20工程文档选集.md)。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Azure SDK for Python：azure-identity | <https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.defaultazurecredential> | `DefaultAzureCredential(managed_identity_client_id=...)` 与托管标识凭据链 |
| Azure Storage Blobs client library for Python | <https://learn.microsoft.com/en-us/python/api/azure-storage-blob/azure.storage.blob.containerclient> | `list_blobs(name_starts_with=...)`、`BlobClient.download_blob(offset, length, etag, match_condition)`、`upload_blob(overwrite, metadata)`、`BlobLeaseClient.acquire` |
| Azure Storage Queues client library for Python | <https://learn.microsoft.com/en-us/python/api/azure-storage-queue/azure.storage.queue.queueclient> | `receive_messages(max_messages, visibility_timeout)`、`QueueMessage.dequeue_count`/`pop_receipt`、`delete_message` |
| Azure Storage RBAC 与共享密钥开关 | <https://learn.microsoft.com/en-us/azure/storage/blobs/anonymous-read-access-prevent> ；<https://learn.microsoft.com/en-us/azure/storage/common/storage-auth-aad-rbac-portal> | `allowSharedKeyAccess=false`、容器级 `Storage Blob Data Contributor` 与队列级 `Storage Queue Data Message Processor` |
| Azure Monitor 诊断设置与存储资源日志 | <https://learn.microsoft.com/en-us/azure/azure-monitor/essentials/diagnostic-settings> ；<https://learn.microsoft.com/en-us/azure/storage/common/monitor-storage> | `StorageBlobLogs`/`StorageQueueLogs`、`CallerObjectId`、`OperationResult`、`x-ms-client-request-id`、`UserAgentHeader` |
| RFC 9110 / RFC 6585 | <https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | 404/409/412/429 状态码语义（412 为 Azure 条件头语义，D02 未单列短码） |
| MITRE ATT&CK T1567.002 / T1102.002 | <https://attack.mitre.org/techniques/T1567/002/> ；<https://attack.mitre.org/techniques/T1102/002/> | 云服务外传与双向 Web 服务通信编号与名称 |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、RBAC 角色名、日志字段名、Azure 文档（库内来源说明记录为 CC-BY-4.0，代码示例另查 LICENSE-CODE）、RFC 与 MITRE ATT&CK 编号及 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 Azure 订阅 ID、存储账户名、域名、托管标识令牌、SAS、账户密钥或真实恶意代码；配置示例与日志示例中的端点、容器、队列、ETag、任务 ID、时间戳与摘要均为回环靶场合成值或虚构示意值。
