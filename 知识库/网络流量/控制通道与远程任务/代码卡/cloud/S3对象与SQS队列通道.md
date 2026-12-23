# AWS S3 对象轮询 + SQS 队列通道（R-C2X-120）
语言/运行时：Python 3.11+（单文件 `s3_sqs_channel.py`；`--selftest` 仅标准库内存桩，`--run` 需 `boto3` 1.34+） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；默认端点与队列指向回环 `127.0.0.1:4566`） ｜ 依赖与版本：Python 3.11+ 标准库（`hashlib`、`hmac`、`json`、`urllib.parse` 等）；`boto3` 1.34+ 与 `botocore`（AWS SDK for Python，Apache-2.0，`python3 -m pip install "boto3>=1.34,<2"`，离线 wheel 安装前核对 PyPI 公布的 SHA-256；`--selftest` 不导入 `boto3`） ｜ 前提与权限：仅已授权隔离靶场或 AWS 测试账号；IAM 角色最小权限为 `s3:ListBucket`（带 `<PREFIX>/in/` 前缀条件）、`s3:GetObject`/`s3:PutObject` 仅限 `<BUCKET>/<PREFIX>/*`、`sqs:ReceiveMessage`/`sqs:DeleteMessage`/`sqs:GetQueueAttributes` 仅限 `<QUEUE_URL>` 对应队列、`sts:AssumeRole` 仅限 `<ROLE_ARN>`；使用 SSE-KMS 另授 `<KMS_KEY_ID>` 的 `kms:Decrypt`、`kms:GenerateDataKey`；不授 `s3:*`、`sqs:SendMessage` 与桶/队列管理权限；源队列已配置 DLQ 重驱策略；桶阻止公共访问并开版本控制 ｜ 动作：STS `AssumeRole` 取临时凭据 → SQS `ReceiveMessage`（`MaxNumberOfMessages=10`、`WaitTimeSeconds=20`、`VisibilityTimeout=30`、`AttributeNames=All`）→ `GetObject(<BUCKET>, <PREFIX>/in/<TASK_ID>, IfNoneMatch=<ETAG>)` 并核对元数据 SHA-256 → 仅执行 `ping`/`echo` → `PutObject(<PREFIX>/out/<TASK_ID>, ServerSideEncryption=aws:kms, SSEKMSKeyId=<KMS_KEY_ID>)` → 状态持久化后 `DeleteMessage`；失败不删、可见性超时重投，`ApproximateReceiveCount > <MAX_RECEIVE>` 告警留待 DLQ；空队列时 `ListObjectsV2(Prefix=<PREFIX>/in/, StartAfter=<LAST_KEY>)` 补扫并按任务 ID 与 `IfNoneMatch` 去重 ｜ 占位符：`<AWS_REGION>`、`<BUCKET>`、`<PREFIX>`、`<QUEUE_URL>`、`<KMS_KEY_ID>`、`<MAX_RECEIVE>`、`<ETAG>`、`<LAST_KEY>`、`<ROLE_ARN>`、`<ROLE_SESSION_NAME>`、`<ENDPOINT_URL>`、`<STATE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-120 的单文件 Python 实现，源文件保存为 `s3_sqs_channel.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码演示「工作负载角色取临时凭据 → SQS 长轮询取任务通知 → S3 条件读取任务对象并校验元数据哈希 → 受限执行 → KMS 加密写回结果对象 → 持久化后删除消息」的完整链路，并保留可见性超时重投、DLQ 阈值告警与 `ListObjectsV2` 补扫三条恢复路径，便于在 CloudTrail、S3 服务器访问日志、SQS 指标与 VPC 流日志中逐项核对观测特征。

边界与安全约束：

- **默认只触达本机回环。** `<ENDPOINT_URL>` 与 `<QUEUE_URL>` 默认指向 `http://127.0.0.1:4566`（全零测试账号），代码与配置示例不写真实 AWS 域名、公网 IP、真实账号 ID、真实 KMS 密钥或凭据。明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost`；使用真实测试账号时由测试方在获准环境显式配置 HTTPS 端点与队列 URL，本卡源码不写这些常量。
- **凭据只在运行时与内存。** 临时凭据由 `boto3` 默认凭据链（会话环境变量、测试实例角色等）调用 `sts.assume_role` 取得，`SecretAccessKey` 与 `SessionToken` 在取得时登记到日志脱敏表，不写入日志、状态文件、命令行或对象内容；不提供任何凭据类命令行参数或 JSON 字段。示例中的角色 ARN、桶名、队列 URL 与 KMS 别名均为合成测试值。
- **不执行系统命令。** 程序只解析对象正文中的 JSON 任务，仅执行 `ping`（返回 `pong`）与 `echo`（回显不超过 8192 字符的文本）；不支持 shell、`subprocess`、`eval` 或任意命令执行。任务格式非法时写入 `rc=1/3` 的拒绝结果后删除消息，避免毒丸任务阻塞队列；对象完整性校验失败时不执行、不写结果、不删除消息。
- **结果必须落盘再删消息。** 结果对象写入 `<PREFIX>/out/<TASK_ID>` 并保存本地状态成功后才调用 `DeleteMessage`。写结果失败或状态保存失败不删除消息，等待可见性超时重投；代价是 **at-least-once**：结果覆盖同一键，重复执行内容确定，消息去重依赖任务 ID 与 `IfNoneMatch`/304。
- **DLQ 由队列配置搬运。** IAM 不授予 `sqs:SendMessage`，程序不会把消息主动发送到 DLQ；源队列必须配置 RedrivePolicy。程序在 `ApproximateReceiveCount > <MAX_RECEIVE>` 时输出告警并保留消息不删除，由 SQS 重驱策略转入 DLQ。
- **证据状态为 `文档核对`。** 本文按 AWS STS/S3/SQS/KMS/CloudTrail 公开 API 语义、D02 约定与 Python 3.11 文档静态编写；未连接 AWS 测试账号、未运行本地模拟端点，因此不写成 `靶场实测`。`校验：` 给出读者在隔离环境应执行的纯内存自检命令与预期结果。

本卡不采用自研 D03 信封或 D04 `/poll`、`/result` 接口：下行与上行由 SQS 消息和 S3 对象自身承载，但配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡：[云SaaS轮询.md](../channel/云SaaS轮询.md)（通用 SaaS 信箱轮询，含 S3 单对象覆盖模式）、[TelegramBot轮询通道.md](TelegramBot轮询通道.md)、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **临时凭据与刷新。** `Boto3CloudPort.ensure_credentials()` 在首次调用或距到期不足 300 秒时（`CRED_REFRESH_MARGIN_SEC`）重建客户端：用会话默认凭据链创建 `sts` 客户端调用 `AssumeRole(RoleArn=<ROLE_ARN>, RoleSessionName=<ROLE_SESSION_NAME>, DurationSeconds=3600)`，再用返回的 `AccessKeyId`、`SecretAccessKey`、`SessionToken` 创建独立 `boto3.session.Session`，派生 `s3` 与 `sqs` 客户端。`AssumeRole` 本身需要调用方对 `<ROLE_ARN>` 有 `sts:AssumeRole` 权限，角色再持有 S3/SQS/KMS 最小权限；临时凭据到期前刷新可避免长轮询或大对象传输中途出现 `ExpiredToken`。日志 `creds.assumed` 只记 `expires_at` 与是否刷新，不记任何密钥字段。角色会话名固定为测试用的 `<ROLE_SESSION_NAME>`，在 CloudTrail `userIdentity.sessionContext.sessionIssuer` 与 `role-session-name` 中可直接过滤异常会话。
2. **IAM 最小权限、桶与队列配置。** 角色策略只允许：`s3:ListBucket` 限定 `<BUCKET>` 且条件 `s3:prefix` 为 `<PREFIX>/in/*` 或 `<PREFIX>/in/`；`s3:GetObject` 与 `s3:PutObject` 限定 `<BUCKET>/<PREFIX>/*`；`sqs:ReceiveMessage`、`sqs:DeleteMessage`、`sqs:GetQueueAttributes` 限定该队列 ARN；`kms:Decrypt` 与 `kms:GenerateDataKey` 限定 `<KMS_KEY_ID>`。不授 `s3:*`、`sqs:SendMessage`、`sqs:SetQueueAttributes`、`s3:DeleteObject` 或桶/队列管理权限，防止被利用为删改或横向扩散。桶必须开启「阻止公共访问」的账号级与桶级 Block Public Access 并启用版本控制（便于回滚被覆盖的结果对象），核对方法见 [同时核对 S3 账号与桶级 Block Public Access](../../../../云与容器/AWS云服务/同时核对%20S3%20账号与桶级%20Block%20Public%20Access.md)；SQS 源队列配置 `RedrivePolicy` 指向 DLQ，且 `maxReceiveCount` 应与 `<MAX_RECEIVE>` 一致（预检发现不一致记 `dlq.threshold_mismatch`）。**权限最小化导致程序无法自行把消息发到 DLQ**，DLQ 搬运完全由队列配置执行，程序只做阈值告警与留消息。
3. **`ReceiveMessage` 四个参数与长轮询。** 请求固定 `QueueUrl=<QUEUE_URL>`、`MaxNumberOfMessages=10`、`WaitTimeSeconds=20`、`VisibilityTimeout=30`、`AttributeNames=All`（boto3 旧式参数；新版 API 另有 `MessageSystemAttributeNames`，本卡按交接清单使用 `AttributeNames`）。`AttributeNames=All` 才会返回消息系统的 `ApproximateReceiveCount`、`SentTimestamp` 等属性；没有它就无法判断 DLQ 阈值。`WaitTimeSeconds=20` 是服务端长轮询：无消息时请求挂起至多 20 秒再返回空 `Messages`，此时才触发一次补扫，因此正常空闲周期约为「长轮询等待 + 一次 `ListObjectsV2`」。`VisibilityTimeout=30` 秒超过本卡 `ping`/`echo` 的执行时间，但真实慢任务若超过 30 秒未删消息会被并行投递两次，所以本卡先写结果与状态、再删消息，并用任务 ID 去重。
4. **`GetObject` 条件请求与两层摘要的区别。** `IfNoneMatch` 传最近一次该对象键的 S3 `ETag`（带双引号的字符串，来自上次 `GetObject` 响应或 `ListObjectsV2` 的 `Contents[].ETag`）。对象未变更时 S3 返回 HTTP `304 Not Modified`（boto3 以 `ClientError`、`Error.Code="304"` 抛出，本卡转换为 `not_modified`），不传回正文；对象变更时返回新正文与新 `ETag`。`ETag` 是 S3 的对象标识（单段上传常为 MD5，分段上传带 `-N` 后缀），不能当作内容完整性哈希；任务完整性由写入方设置的 `x-amz-meta-sha256`（响应 `Metadata["sha256"]`，64 位小写十六进制）与正文实际 SHA-256 用 `hmac.compare_digest` 核对。元数据缺失、格式非法或摘要不符抛 `VerifyError`：不执行、不写结果、不删消息、不更新 ETag。把 `<ETAG>` 先写入配置种子或状态时，同一未变对象在补扫与重投中都会在读取前被 304 去重。
5. **任务对象格式与受限执行。** `<PREFIX>/in/<TASK_ID>` 正文为 UTF-8 JSON 对象：`{"v":1,"task_id":"<TASK_ID>","command":"ping"}` 或 `{"v":1,"task_id":"<TASK_ID>","command":"echo","text":"..."}`。`task_id` 必须等于对象键与 SQS 消息中的 16 位小写十六进制 ID；`v` 只接受 1；`echo` 文本不超过 8192 字符。解析失败、版本不符、任务 ID 不符或命令不支持时生成 `rc=1`（`E_JSON`/`E_ARG`）或 `rc=3`（`E_VERSION`）的拒绝结果并照常持久化、删除消息，防止毒丸循环。对象正文只用于教学回显，不含可执行脚本或 shell 命令。
6. **`PutObject` 写结果与 KMS 参数。** 结果写到 `<PREFIX>/out/<TASK_ID>`，请求显式带 `ServerSideEncryption="aws:kms"`、`SSEKMSKeyId=<KMS_KEY_ID>`、`ContentType="application/json"` 与 `Metadata={"sha256": <结果正文 SHA-256>, "task_id": <TASK_ID>}`；桶默认加密不能代替这两个显式参数，否则对象可能未按指定密钥加密。SSE-KMS 下 `GetObject` 自动解密需 `kms:Decrypt`、`PutObject` 需 `kms:GenerateDataKey`，缺任一权限表现为 403 `AccessDenied` 或 `KMS.AccessDeniedException`（退出 4），不是对象不存在。结果对象与输入对象分属 `out/` 与 `in/` 前缀，写入覆盖同名键，重复执行结果一致。
7. **写入顺序与重投语义。** 单条消息的固定顺序是「校验并执行 → `PutObject` 成功 → 更新本地状态（`processed`、`etags`、原子写盘）→ `DeleteMessage(ReceiptHandle)`」。任一步在删消息前失败都不删消息：可见性 30 秒到期后消息重新可见，`ApproximateReceiveCount` 加一。重投时若本地状态已含该任务 ID（或对象 ETag 命中 `IfNoneMatch` 返回 304），视为已完成，只补删消息不重复写结果；若上次 `DeleteMessage` 本身失败，结果已持久化且状态已记录，下次投递直接走去重删除。`DeleteMessage` 只需 `ReceiptHandle`，重投后旧回执失效、必须使用最新消息中的回执。
8. **DLQ 阈值与告警。** 判定条件是 `ApproximateReceiveCount > <MAX_RECEIVE>`（严格大于，不是大于等于）。达到阈值的那次投递仍可能被处理并成功删消息；若处理失败未删，下一次投递计数变为 `<MAX_RECEIVE>+1`，程序记 `dlq.alert`（`WARN`，`rc=2`）且**不删除、不执行**，消息维持不可见直到超时，由 SQS `RedrivePolicy` 转入 DLQ。程序不调用 `SendMessage`，因此 IAM 无需也不授予该权限。阈值应小于或等于队列 `maxReceiveCount`，预检在 `GetQueueAttributes` 读取 `RedrivePolicy` 后比对并记 `dlq.configured` 或 `dlq.threshold_mismatch`。
9. **`ListObjectsV2` 补扫与去重。** 只有当 `ReceiveMessage` 返回空列表时才执行一次补扫，用于 SQS 通知缺失、队列重建或唤醒丢失时兜底。请求 `Bucket=<BUCKET>`、`Prefix=<PREFIX>/in/`、`StartAfter=<LAST_KEY>`（首次页）、`MaxKeys=100`，沿 `NextContinuationToken` 最多翻 20 页；每个键尾部必须是 16 位小写十六进制任务 ID。已处理任务 ID 直接跳过；未处理的按状态中的 ETag 发 `GetObject(IfNoneMatch=...)`，304 视为已去重；校验、执行、`PutObject` 成功后记录状态并把 `LAST_KEY` 推进到该键。补扫没有 `ReceiptHandle`，不删除任何消息；对应 SQS 消息之后到达时由任务 ID 去重后删除。瞬时失败（网络/写结果失败）停在失败键之前，下次补扫重试；校验失败不执行但游标越过，避免毒丸永久阻塞补扫（该任务在 SQS 侧仍由 DLQ 承接）。
10. **状态文件、去重窗口与恢复。** `<STATE_FILE>` 保存 `processed`（最近 512 个任务 ID）、`etags`（最近 512 个对象键到 ETag 的映射）与 `last_key`；同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，POSIX 权限 `0600`。文件损坏、字段类型不符时按 `E_JSON`/`E_VERIFY` 退出 3，不静默归零；文件不存在时用 `<ETAG>` 与 `<LAST_KEY>` 种子初始化。`processed` 超出 512 条会淘汰最旧 ID，之后同一旧任务若被再次投递，仍可通过 `IfNoneMatch` 304 或覆盖写结果保持幂等；超过 512 的 `etags` 同理失去条件请求保护。同一 `<STATE_FILE>` 只能由一个消费者进程使用，避免两个进程互相覆盖状态。
11. **错误归类与日志脱敏。** boto3 `ClientError` 统一经 `translate_client_error`：304/`NotModified` 走特殊分支；`AccessDenied`/403 归 `E_PERM`（退出 4），`ExpiredToken`/`InvalidClientTokenId` 归 `E_AUTH`（退出 4），`NoSuchKey`/`NoSuchQueue`/404 归 `E_NOT_FOUND`（退出 1，预检队列不存在直接退出，轮询阶段按可重试错误退避），`Throttling`/`SlowDown` 归 `E_RATE_LIMIT`（退出 2），5xx 归 `E_INTERNAL`（退出 2），其余校验类归 `E_VERIFY`（退出 3）。单个任务的 `PutObject`/`GetObject` 瞬时失败不中断进程，记 `task.stage_failed` 并不删消息；权限类错误直接向上抛出使进程退出 4；连续 8 次轮询失败退出 2。日志用 `SECRETS` 表替换临时 `SecretAccessKey`/`SessionToken`，不输出对象正文、完整 URL 查询串或签名头。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<BUCKET>`、`<QUEUE_URL>` 沿用 D02 第 2 节；`<AWS_REGION>` 按交接清单命名（语义对应 D02 `<CLOUD_REGION>` 的 AWS 区域，字段名 `aws_region`、环境变量 `CSKF_AWS_REGION`）；其余 9 个为本卡通道占位符，按 D02 第 2.1 节同样四层优先级与小写下划线字段名在卡内声明（D02/D18 总表由维护者登记合并，本卡不改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<AWS_REGION>` | string，默认 `us-east-1` | `aws_region` | `CSKF_AWS_REGION` | `--aws-region` | AWS 区域，`^[a-z]{2}-[a-z]+-[0-9]$`；用于 STS/S3/SQS 客户端区域与签名范围 |
| `<BUCKET>`（D02 2.8） | string，默认 `cskf-lab-bucket` | `bucket` | `CSKF_BUCKET` | `--bucket` | 私有测试 S3 桶，3–63 位小写字母/数字/点/连字符，非 IP 形式、无 `..`；桶开版本控制与阻止公共访问 |
| `<PREFIX>` | string，默认 `cskf-lab`，1–128 字符 | `prefix` | `CSKF_PREFIX` | `--prefix` | 对象前缀，规范化去掉末尾 `/`；禁 `..` 与 `//`；对象键 `<PREFIX>/in/<TASK_ID>`、`<PREFIX>/out/<TASK_ID>` |
| `<QUEUE_URL>`（D02 2.8） | url，默认 `http://127.0.0.1:4566/000000000000/cskf-lab-queue` | `queue_url` | `CSKF_QUEUE_URL` | `--queue-url` | 标准 SQS 源队列 URL，≤1024；含队列路径，禁 userinfo/query/fragment；明文 http 仅限回环 |
| `<KMS_KEY_ID>` | string，默认 `alias/cskf-lab-objects` | `kms_key_id` | `CSKF_KMS_KEY_ID` | `--kms-key-id` | 结果对象 SSE-KMS 密钥：`alias/...`、密钥 UUID 或 KMS key ARN；仅测试账号 |
| `<MAX_RECEIVE>` | uint32，默认 `3`，范围 1–100 | `max_receive` | `CSKF_MAX_RECEIVE` | `--max-receive` | 接收次数告警阈值；`ApproximateReceiveCount > <MAX_RECEIVE>` 时告警并留待 DLQ；应与队列 `maxReceiveCount` 一致 |
| `<ETAG>` | string，默认空串（无条件请求） | `etag` | `CSKF_ETAG` | `--etag` | 种子/上次对象 ETag（自动补双引号，≤120 可打印字符）；写入状态前用于 `IfNoneMatch` 去重 |
| `<LAST_KEY>` | string，默认空串 | `last_key` | `CSKF_LAST_KEY` | `--last-key` | 补扫起始游标，须以 `<PREFIX>/in/` 开头且 ≤512 字符；写入状态 `last_key` |
| `<ROLE_ARN>` | string，默认 `arn:aws:iam::000000000000:role/cskf-lab-workload` | `role_arn` | `CSKF_ROLE_ARN` | `--role-arn` | 工作负载角色 ARN，合成全零测试账号；`AssumeRole` 目标 |
| `<ROLE_SESSION_NAME>` | string，默认 `cskf-s3sqs-lab` | `role_session_name` | `CSKF_ROLE_SESSION_NAME` | `--role-session-name` | 临时凭据会话名，规则 `^[A-Za-z0-9+=,.@_-]{2,64}$`；CloudTrail 可按其检索异常会话 |
| `<ENDPOINT_URL>` | url，默认 `http://127.0.0.1:4566` | `endpoint_url` | `CSKF_ENDPOINT_URL` | `--endpoint-url` | AWS 兼容端点（本地模拟器或测试账号端点），≤512，无路径；明文 http 仅限回环 |
| `<STATE_FILE>` | path，默认 `./state/s3-sqs-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `processed`/`etags`/`last_key`；≤260 字符、不含 `..` 与 NUL；损坏退出 3 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；显式指定但不存在退出 1 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写；空轮询与 304 去重等高频事件为 `DEBUG` |

本卡自有命令行开关（非 D02 占位符）：`--run`（经 STS 取临时凭据并连接配置端点）、`--selftest`（纯标准库内存自检，不导入 boto3、不联网、不读写磁盘）二选一，未选或多选按 `E_ARG` 退出 1；`--max-polls <N>`（0 表示 `--run` 持续轮询到 Ctrl+C，正数为轮询轮次上限）；`--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」。错误归类：未知参数、缺值、CLI 数值语法错、范围/格式/URL/枚举/路径非法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型或环境变量整数解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）。JSON 未知字段忽略并在 `config.loaded` 前记一次 `WARN` 数量，不打印键名或字段值。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成测试值；不含凭据）：

```json
{
  "aws_region": "us-east-1",
  "bucket": "cskf-lab-bucket",
  "prefix": "cskf-lab",
  "queue_url": "http://127.0.0.1:4566/000000000000/cskf-lab-queue",
  "kms_key_id": "alias/cskf-lab-objects",
  "max_receive": 3,
  "etag": "",
  "last_key": "",
  "role_arn": "arn:aws:iam::000000000000:role/cskf-lab-workload",
  "role_session_name": "cskf-s3sqs-lab",
  "endpoint_url": "http://127.0.0.1:4566",
  "state_file": "./state/s3-sqs-state.json",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；凭据由测试方经 `boto3` 默认凭据链（如会话环境变量或测试实例角色）注入，不写进该文件；用完删除配置、状态文件与测试桶对象，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生 AWS API 调用；配置文件本身若误存凭据会被磁盘审计或备份看到，故本卡不允许把 AccessKey/SecretKey/SessionToken 放入 JSON。

对象与消息格式（隔离靶场示例）：

- 输入对象键 `<PREFIX>/in/<TASK_ID>`，例如 `cskf-lab/in/0f1e2d3c4b5a6978`；内容 `{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"echo","text":"s3-sqs lab ok"}`；元数据必须带 `sha256` 等于该对象字节的 SHA-256 十六进制小写值（对象写入后可用 `sha256sum` 或 `Get-FileHash` 计算）。
- SQS 消息体 `{"task_id":"0f1e2d3c4b5a6978","key":"cskf-lab/in/0f1e2d3c4b5a6978"}`；`key` 可省略但若出现必须等于 `<PREFIX>/in/<TASK_ID>`。
- 输出对象键 `<PREFIX>/out/<TASK_ID>`，内容 `{"v":1,"type":"result","task_id":"0f1e2d3c4b5a6978","rc":0,"err":"E_OK","data":"s3-sqs lab ok","ts":1797984000000}`，具有 `ServerSideEncryption=aws:kms` 与 `SSEKMSKeyId=<KMS_KEY_ID>`。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `cloudsqs`）、`event`、`session_id`（固定 `""`）、`task_id`（16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行 ≤4 KiB。主要事件：`config.loaded`、`creds.assumed`、`queue.preflight`、`dlq.configured`、`dlq.no_redrive`、`dlq.threshold_mismatch`、`dlq.alert`、`msg.rejected`、`task.dedup`、`task.not_modified`、`task.missing_object`、`task.verify_failed`、`task.stage_failed`、`result.persisted`、`msg.deleted`、`msg.delete_failed`、`backfill.task_done`、`backfill.list_failed`、`backfill.stage_failed`、`backfill.summary`、`poll.tick`、`poll.backoff`、`poll.done`、`poll.stop`、`selftest.ok`、`fatal`。以下为虚构时间戳与示意数值的成功/告警日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"cloudsqs","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=run region=us-east-1 bucket=cskf-lab-bucket prefix=cskf-lab max_receive=3 kms_key_id=alias/cskf-lab-objects log_level=INFO queue_url=http://127.0.0.1:4566/000000000000/cskf-lab-queue etag_seed=0 last_key_seed=0"}
{"ts":"2026-12-23T08:00:00.250Z","level":"INFO","component":"cloudsqs","event":"creds.assumed","session_id":"","task_id":"","rc":0,"msg":"temporary workload credentials ready expires_at=2026-12-23T09:00:00Z refreshed=1"}
{"ts":"2026-12-23T08:00:00.400Z","level":"INFO","component":"cloudsqs","event":"queue.preflight","session_id":"","task_id":"","rc":0,"msg":"visible=1 not_visible=0 delayed=0"}
{"ts":"2026-12-23T08:00:00.600Z","level":"INFO","component":"cloudsqs","event":"result.persisted","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result written task_rc=0 task_err=E_OK","bytes":118,"duration_ms":5}
{"ts":"2026-12-23T08:00:00.620Z","level":"INFO","component":"cloudsqs","event":"msg.deleted","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"message deleted reason=result_persisted"}
{"ts":"2026-12-23T08:00:40.800Z","level":"WARN","component":"cloudsqs","event":"dlq.alert","session_id":"","task_id":"1a2b3c4d5e6f7081","rc":2,"msg":"receive_count=4 exceeds max_receive=3; left for redrive to DLQ","err":"E_NET: dlq threshold exceeded"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。示例中的字节数与耗时均为示意值。
检测/噪声：本卡 JSONL 是进程自产记录而非 AWS 侧遥测；行内不含临时 `SecretAccessKey`/`SessionToken`、`Authorization` 签名、对象正文或完整请求 URL。自产日志无告警不表示未被记录：CloudTrail、S3 服务器访问日志、SQS 指标与 VPC 流日志仍各自留有服务端记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--run` 达到 `--max-polls` 正常结束或收到 Ctrl+C（状态文件已保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选运行模式；未知参数或缺值；任何占位符格式/范围/URL/路径/枚举非法；显式 `--config` 不存在；预检 `GetQueueAttributes` 返回 `NoSuchQueue`/`QueueDoesNotExist` 或桶不存在（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | `AssumeRole`/SQS/S3 网络错误或超时、`Throttling`/`SlowDown`/429（`E_RATE_LIMIT`）、5xx（`E_INTERNAL`）；连续 8 次轮询失败退出 2；消息处理阶段单个任务的瞬时错误不退出，记 `task.stage_failed` 后留待重投；状态文件原子写失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或状态 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空或超 1 MiB（`E_JSON`）；JSON 类型不符或环境变量整数解析失败（`E_VERIFY`）；`--run` 环境缺少 `boto3` 1.34+；状态字段结构非法；对象元数据哈希不符只影响单个任务（记 `task.verify_failed` 不退出，`--selftest` 断言失败退出 3） |
| 4 | `E_PERM` / `E_AUTH` | `AssumeRole`/S3/SQS/KMS 返回 403 `AccessDenied`（含缺 `s3:PutObject`、`kms:GenerateDataKey`、桶策略拒绝）记 `E_PERM`；401/`ExpiredToken`/`InvalidClientTokenId` 记 `E_AUTH`；配置/状态文件读写 `PermissionError`；`--run` 在预检或轮询中遇权限错误立即退出 4 |

构建：`python3 -m py_compile s3_sqs_channel.py`（Python 3.11+；`py_compile` 仅用标准库检查 12 段拼合后的语法，不要求本机安装 `boto3`；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile`）。

校验：`python3 s3_sqs_channel.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 `boto3`、不打开套接字、不读写磁盘、不需要 AWS 凭据；用内存 `FakeCloudPort` 验证四层配置合并、键与哈希校验、`ReceiveMessage` 参数、`PutObject` KMS 参数与「写结果早于删消息」顺序、失败不删与 DLQ 告警、`ListObjectsV2` 补扫与 `IfNoneMatch`/304 去重、日志脱敏；预期 `stdout` 输出 `self-check ok`、退出码 0，证据状态保持 `文档核对`）。

## 代码单元

源码按职责分为 12 段，文件名 `s3_sqs_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/12 段」的 `#` 注释即可，保留为普通注释也同样可运行）即得完整单文件程序；所有段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码、SQS/S3 固定参数、占位符默认值、格式校验正则、字段规范表与 `CardError`/`VerifyError`。顶层不导入 `boto3`，保证 `--selftest` 在只装 Python 3.11+ 的离线机器可运行；`CardError` 携带退出码与短码，`VerifyError` 专用于对象元数据哈希校验失败。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# s3_sqs_channel.py 第 1/12 段：文件头、导入、常量与受控错误类型
"""AWS S3 对象轮询 + SQS 队列通道（R-C2X-120，仅隔离靶场教学）。

模式：
  --selftest  纯标准库内存自检（FakeCloudPort），不导入 boto3、不联网、不读写磁盘；
  --run       boto3 1.34+ 经 STS 取工作负载角色临时凭据，访问配置的测试账号或本地模拟端点。

安全边界：默认队列与端点指向回环 127.0.0.1:4566；任务只执行 ping/echo 教学动作；
日志不记录临时凭据、会话令牌、对象正文或完整签名；失败的 SQS 消息不删除，由可见性超时重投。
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional

# D02 第 5.1 节退出码：0 成功、1 参数、2 网络/远端、3 校验、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 日志组件短名与级别阈值；默认 INFO=1，运行前由 build_config 按 log_level 覆盖。
COMPONENT = "cloudsqs"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_LEVEL_THRESHOLD = 1
# selftest 时指向 io.StringIO 捕获日志；正常运行时为 None 即写 stderr。
LOG_STREAM: Optional[Any] = None

# SQS 接收参数按交接清单固定：一次 10 条、长轮询 20 秒、可见性超时 30 秒。
SQS_MAX_MESSAGES = 10
SQS_WAIT_SECONDS = 20
SQS_VISIBILITY_TIMEOUT = 30
# ListObjectsV2 单页 100 个对象、单次补扫最多 20 页，防止异常桶无限翻页。
LIST_MAX_KEYS = 100
LIST_MAX_PAGES = 20
# 状态文件保留最多 512 个已处理任务与 ETag 记录，避免无限增长。
STATE_MAX_ITEMS = 512
MAX_CONFIG_BYTES = 1024 * 1024
# 临时凭据到期前 300 秒刷新，避免对象读写中途凭据过期。
CRED_REFRESH_MARGIN_SEC = 300
MAX_OBJECT_BYTES = 4 * 1024 * 1024
MAX_ECHO_CHARS = 8192
# 连续网络失败上限与退避上限（秒）。
MAX_NET_FAILURES = 8
MAX_BACKOFF_SEC = 30

# 第 4 层默认值（占位符默认）：全部只指向回环或合成测试值，不含真实账号与凭据。
DEFAULT_AWS_REGION = "us-east-1"
DEFAULT_BUCKET = "cskf-lab-bucket"
DEFAULT_PREFIX = "cskf-lab"
DEFAULT_QUEUE_URL = "http://127.0.0.1:4566/000000000000/cskf-lab-queue"
DEFAULT_KMS_KEY_ID = "alias/cskf-lab-objects"
DEFAULT_MAX_RECEIVE = 3
DEFAULT_ROLE_ARN = "arn:aws:iam::000000000000:role/cskf-lab-workload"
DEFAULT_ROLE_SESSION_NAME = "cskf-s3sqs-lab"
DEFAULT_ENDPOINT_URL = "http://127.0.0.1:4566"
DEFAULT_STATE_FILE = "./state/s3-sqs-state.json"
DEFAULT_CONFIG_FILE = "./cskf.json"

# 输入校验正则：任务 ID 为 16 位小写十六进制，对象哈希为 64 位小写十六进制。
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REGION_RE = re.compile(r"^[a-z]{2}-[a-z]+-[0-9]$")
BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
PREFIX_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
KMS_KEY_RE = re.compile(
    r"^(?:alias/[A-Za-z0-9/_-]{1,128}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|arn:aws[a-z-]*:kms:[a-z0-9-]+:\d{12}:key/[0-9a-f-]+)$")
ROLE_ARN_RE = re.compile(r"^arn:aws[a-z-]*:iam::\d{12}:role/[A-Za-z0-9+=,.@_/-]{1,128}$")
SESSION_NAME_RE = re.compile(r"^[A-Za-z0-9+=,.@_-]{2,64}$")
ETAG_RE = re.compile(r'^"[\x21-\x7e]{1,120}"$')
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# 字段规范：(JSON 键, CSKF_ 环境变量, 第 4 层默认值)；命令行键名与 JSON 键一致。
FIELD_SPECS: dict[str, tuple[str, str, Any]] = {
    "aws_region": ("aws_region", "CSKF_AWS_REGION", DEFAULT_AWS_REGION),
    "bucket": ("bucket", "CSKF_BUCKET", DEFAULT_BUCKET),
    "prefix": ("prefix", "CSKF_PREFIX", DEFAULT_PREFIX),
    "queue_url": ("queue_url", "CSKF_QUEUE_URL", DEFAULT_QUEUE_URL),
    "kms_key_id": ("kms_key_id", "CSKF_KMS_KEY_ID", DEFAULT_KMS_KEY_ID),
    "max_receive": ("max_receive", "CSKF_MAX_RECEIVE", DEFAULT_MAX_RECEIVE),
    "etag": ("etag", "CSKF_ETAG", ""),
    "last_key": ("last_key", "CSKF_LAST_KEY", ""),
    "role_arn": ("role_arn", "CSKF_ROLE_ARN", DEFAULT_ROLE_ARN),
    "role_session_name": ("role_session_name", "CSKF_ROLE_SESSION_NAME", DEFAULT_ROLE_SESSION_NAME),
    "endpoint_url": ("endpoint_url", "CSKF_ENDPOINT_URL", DEFAULT_ENDPOINT_URL),
    "state_file": ("state_file", "CSKF_STATE_FILE", DEFAULT_STATE_FILE),
    "log_level": ("log_level", "CSKF_LOG_LEVEL", "INFO"),
}


class CardError(Exception):
    """受控错误：code 为 D02 退出码，short 为 E_* 短码，detail 已压成单行且不含密钥。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        text = str(detail).replace("\r", " ").replace("\n", " ")[:240]
        super().__init__(text)
        self.code = code if code in (0, 1, 2, 3, 4) else EXIT_NET
        self.short = short
        self.detail = text


class VerifyError(Exception):
    """对象完整性校验失败：元数据 sha256 缺失或与对象正文摘要不一致。"""
```
条件：见卡头前提；本段仅用 Python 3.11+ 标准库，拼接后作为整个文件头部生效；`--selftest` 不导入 boto3，`--run` 才在 `Boto3CloudPort` 内延迟导入。
检测/噪声：纯常量、正则与异常类型声明，不产生文件、进程或网络行为；所有默认值只指向回环或合成测试账号。

### 2. 脱敏、D02 JSON Lines 日志、原子写盘与 StateStore

本段实现日志脱敏表 `SECRETS`、`clean_text`/`emit_log`（D02 第 4 节固定字段与级别过滤）、`atomic_write_json`（同目录临时文件 + `fsync` + `os.replace`）和 `StateStore`（`processed`/`etags`/`last_key` 的读取、校验、保存与去重接口）。`StateStore` 在 `path=None` 时退化为纯内存模式，供自检使用；状态损坏按 `E_JSON`/`E_VERIFY` 拒绝，不静默归零。

```python
# s3_sqs_channel.py 第 2/12 段：脱敏、D02 JSON Lines 日志、原子写盘与 StateStore

SECRETS: list[str] = []  # 运行时登记的临时凭据值，只用于日志替换


def register_secret(value: Any) -> None:
    """把一个敏感字符串登记到全局替换表；空值或过短值忽略，防止误替换普通文本。"""
    if isinstance(value, str) and len(value) >= 8 and value not in SECRETS:
        SECRETS.append(value)


def clean_text(value: Any, limit: int = 256) -> str:
    """脱敏并压成单行：替换已登记凭据、去掉 C0 控制字符并截断，供 msg/err 字段使用。"""
    text = "" if value is None else str(value)
    # 先做字面替换，防止临时凭据原文随异常文本进入日志。
    for secret in SECRETS:
        text = text.replace(secret, "***")
    # 所有控制字符压成空格，保证单行 JSON 与 D02 约束。
    text = "".join(" " if ord(ch) < 0x20 else ch for ch in text)
    return text[:limit]


def emit_log(level: str, event: str, rc: int, msg: str, *, task_id: str = "",
             err: Optional[str] = None, bytes_count: Optional[int] = None,
             duration_ms: Optional[int] = None, stream: Any = None) -> None:
    """按 D02 第 4 节写一行 JSON Lines；低于阈值丢弃，写失败不影响退出码。"""
    threshold = LEVEL_NUM.get(level, 1)
    if threshold < LOG_LEVEL_THRESHOLD:
        return
    # ts 固定为 UTC 毫秒带 Z；session_id 本通道不建立会话故恒为空串。
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    obj: dict[str, Any] = {
        "ts": ts, "level": level if level in LEVEL_NUM else "INFO", "component": COMPONENT,
        "event": clean_text(event, 64), "session_id": "",
        "task_id": task_id if TASK_ID_RE.fullmatch(task_id or "") else "",
        "rc": rc if rc in (0, 1, 2, 3, 4) else 0, "msg": clean_text(msg, 256),
    }
    # 可选字段只在有值时出现，整行控制在 4 KiB 内。
    if err is not None:
        obj["err"] = clean_text(err, 240)
    if bytes_count is not None and bytes_count >= 0:
        obj["bytes"] = int(bytes_count)
    if duration_ms is not None and duration_ms >= 0:
        obj["duration_ms"] = int(duration_ms)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    try:
        target = stream if stream is not None else (LOG_STREAM if LOG_STREAM is not None else sys.stderr)
        target.write(line + "\n")
        target.flush()
    except Exception:
        # BrokenPipeError 或编码异常不掩盖主流程返回码与状态持久化。
        pass


def atomic_write_json(path: Path, obj: Mapping[str, Any]) -> None:
    """同目录临时文件 → flush/fsync → os.replace 原子写 JSON；POSIX 下权限 0600。"""
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        with open(tmp, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            # Windows 无 POSIX 权限位时静默忽略；POSIX 阻止其他用户读状态/游标。
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise CardError(EXIT_PERM, "E_PERM", "state file write permission denied") from None
    except OSError:
        # 尽力清理临时文件，失败归类 E_INTERNAL(2)。
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise CardError(EXIT_NET, "E_INTERNAL", "state file atomic write failed") from None


class StateStore:
    """持久化已处理 task_id、对象 ETag 与补扫游标 last_key；path=None 时仅内存模式。"""

    def __init__(self, path: Optional[Path], seed_etag: str = "", seed_last_key: str = "") -> None:
        self.path = path
        self.processed: list[str] = []
        self.etags: dict[str, str] = {}
        self.last_key = seed_last_key
        self.seed_etag = seed_etag
        self.loaded = False

    def load(self) -> None:
        """读取状态文件；不存在时采用种子值，存在但损坏时抛 E_JSON/E_VERIFY 不静默归零。"""
        if self.loaded:
            return
        if self.path is not None and self.path.exists():
            try:
                raw = self.path.read_bytes()
            except PermissionError:
                raise CardError(EXIT_PERM, "E_PERM", "state file read permission denied") from None
            except OSError:
                raise CardError(EXIT_NET, "E_INTERNAL", "state file read failed") from None
            data = parse_json_object(raw, "state")
            processed = data.get("processed", [])
            etags = data.get("etags", {})
            last_key = data.get("last_key", "")
            # 逐项校验类型与取值，避免损坏状态导致错误去重或越界游标。
            if (not isinstance(processed, list)
                    or not all(isinstance(x, str) and TASK_ID_RE.fullmatch(x) for x in processed)
                    or not isinstance(etags, dict)
                    or not all(isinstance(k, str) and isinstance(v, str) for k, v in etags.items())
                    or not isinstance(last_key, str) or len(last_key) > 512):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "state file fields invalid")
            self.processed = processed[-STATE_MAX_ITEMS:]
            self.etags = dict(list(etags.items())[-STATE_MAX_ITEMS:])
            self.last_key = last_key
        self.loaded = True

    def save(self) -> None:
        """原子保存状态；失败按 atomic_write_json 的 E_PERM/E_INTERNAL 抛出。"""
        if self.path is None:
            return
        atomic_write_json(self.path, {
            "v": 1, "processed": self.processed[-STATE_MAX_ITEMS:],
            "etags": dict(list(self.etags.items())[-STATE_MAX_ITEMS:]),
            "last_key": self.last_key,
        })

    def is_processed(self, task_id: str) -> bool:
        return task_id in self.processed

    def etag_for(self, key: str) -> str:
        """取对象键的条件请求 ETag；无键记录时回退到配置种子 ETag（空串表示无条件）。"""
        return self.etags.get(key) or self.seed_etag

    def mark_done(self, task_id: str, key: str, etag: str) -> None:
        """记录任务完成与对象 ETag；两个列表均裁剪到最近 512 条。"""
        if task_id in self.processed:
            self.processed.remove(task_id)
        self.processed.append(task_id)
        self.etags[key] = etag
        self.processed = self.processed[-STATE_MAX_ITEMS:]
        self.etags = dict(list(self.etags.items())[-STATE_MAX_ITEMS:])

    def advance(self, key: str) -> None:
        """推进补扫游标；只在当前键大于既有游标时前移，防止空列表回退。"""
        if key and key > self.last_key:
            self.last_key = key
```
条件：见卡头前提；写入 `<STATE_FILE>` 所在目录须允许当前用户创建子目录与原子替换；同一状态文件只应由一个消费者进程使用；`StateStore.load` 依赖第 3 段的 `parse_json_object`（调用时已定义）。
检测/噪声：正常轮询仅在结果持久化、去重推进或补扫推进时改写状态文件，主机侧表现为临时文件创建、写入与重命名（POSIX 可用 auditd `openat`/`rename`，Windows 可用 Sysmon 11 `FileCreate`）；状态文件不含对象正文、凭据或临时令牌。

### 3. 严格 JSON 解析、命令行解析与配置文件读取

本段实现 `parse_json_object`（拒绝 BOM、重复键、`NaN/Infinity`、非 UTF-8、空文件或超 1 MiB）、`parse_args`（手动解析 argv，参数错误退出 1 而非 argparse 的 2）与 `load_config_file`（按 `--config > CSKF_CONFIG > ./cskf.json` 读取，显式路径不存在退出 1、拒绝访问退出 4）。命令行不提供任何凭据类选项。

```python
# s3_sqs_channel.py 第 3/12 段：严格 JSON 解析、命令行解析与配置文件读取

def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook：拒绝重复键，防止后者静默覆盖前者。"""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate object key")
        out[key] = value
    return out


def _reject_constant(name: str) -> Any:
    """json.loads 的 parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity 常量。"""
    raise ValueError(f"non-finite constant {name}")


def parse_json_object(raw: bytes, label: str = "config") -> dict[str, Any]:
    """把原始字节解析为严格 JSON 对象；BOM、重复键、NaN、非 UTF-8、空/超限统一 E_JSON。"""
    if len(raw) == 0 or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: empty or exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8", errors="strict")
        data = json.loads(text, object_pairs_hook=_no_duplicate_pairs, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        # 不回显原文片段，防止配置或对象中的敏感文本进入日志。
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: invalid UTF-8 JSON or duplicate keys") from None
    if not isinstance(data, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: top-level JSON must be an object")
    return data


# 带一个值的命令行选项映射到内部键名；不提供任何凭据类选项。
VALUE_FLAGS = {
    "--config": "config", "--aws-region": "aws_region", "--bucket": "bucket",
    "--prefix": "prefix", "--queue-url": "queue_url", "--kms-key-id": "kms_key_id",
    "--max-receive": "max_receive", "--etag": "etag", "--last-key": "last_key",
    "--role-arn": "role_arn", "--role-session-name": "role_session_name",
    "--endpoint-url": "endpoint_url", "--state-file": "state_file",
    "--log-level": "log_level", "--max-polls": "max_polls",
}


def parse_args(argv: list[str]) -> dict[str, Any]:
    """手动解析 argv：未知参数/缺值/模式不互斥抛 E_ARG；--help 单独返回 help=True。"""
    opts: dict[str, Any] = {}
    modes: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--help":
            opts["help"] = True
            i += 1
            continue
        if arg in ("--run", "--selftest"):
            modes.append(arg[2:])
            i += 1
            continue
        if arg in VALUE_FLAGS:
            # 下一个参数缺失或看起来像另一个选项时拒绝，避免把 "--run" 误当路径值。
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            opts[VALUE_FLAGS[arg]] = argv[i + 1]
            i += 2
            continue
        raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
    if opts.get("help"):
        return opts
    if len(modes) != 1:
        raise CardError(EXIT_ARG, "E_ARG", "choose exactly one of --run or --selftest")
    opts["mode"] = modes[0]
    return opts


def load_config_file(cli: Mapping[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    """按 --config > CSKF_CONFIG > ./cskf.json 读取 JSON 配置；显式指定缺失退出 1。"""
    cli_cfg = str(cli.get("config", "") or "").strip()
    env_cfg = str(env.get("CSKF_CONFIG", "") or "").strip()
    explicit = bool(cli_cfg or env_cfg)
    chosen = cli_cfg or env_cfg or DEFAULT_CONFIG_FILE
    path = Path(chosen)
    if not path.exists():
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file does not exist")
        emit_log("WARN", "config.load", 1, "default config missing; skipped", err="E_ARG: default missing")
        return {}
    try:
        raw = path.read_bytes()
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "config read permission denied") from None
    except OSError:
        raise CardError(EXIT_ARG, "E_ARG", "config path unreadable") from None
    return parse_json_object(raw, "config")
```
条件：见卡头前提；`parse_args` 接收 `sys.argv[1:]`；`--help` 与其它参数同时出现时只返回帮助标记，不读配置、不联网；`--selftest` 不调用 `load_config_file`，不触碰磁盘。
检测/噪声：只读内存 argv 与（`--run` 时）配置文件；命令行参数会进入操作系统进程审计，因此本卡不在命令行传任何凭据；配置文件读取为只读访问。

### 4. 四层配置合并与占位符校验

本段实现 `build_config` 及其辅助 `_as_int`、`_as_str`、`_validate_url`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并，按来源区分类型错误（`E_VERIFY`）与取值错误（`E_ARG`），校验区域、桶名、前缀、队列 URL、KMS 标识、ETag、补扫游标、角色 ARN、会话名、端点、状态路径与日志级别，并把未知 JSON 字段数量记一次 `WARN`（不打印键名与值）。

```python
# s3_sqs_channel.py 第 4/12 段：四层配置合并与占位符校验

def _as_int(raw: Any, source: str, name: str) -> int:
    """按来源解析十进制整数：CLI 失败 E_ARG(1)，环境变量/JSON 类型或语法失败 E_VERIFY(3)。"""
    code, short = (EXIT_ARG, "E_ARG") if source == "cli" else (EXIT_VERIFY, "E_VERIFY")
    if isinstance(raw, bool):
        raise CardError(code, short, f"{name} must be an integer, not bool")
    if isinstance(raw, int):
        return raw
    if source in ("cli", "env") and isinstance(raw, str) and re.fullmatch(r"[+-]?\d+", raw.strip()):
        return int(raw.strip(), 10)
    raise CardError(code, short, f"{name} decimal integer parse/type failed")


def _as_str(raw: Any, source: str, name: str) -> str:
    """校验字符串字段；JSON 非字符串归 E_VERIFY，其余来源按字符串处理。"""
    if isinstance(raw, str):
        return raw.strip()
    code, short = (EXIT_ARG, "E_ARG") if source == "cli" else (EXIT_VERIFY, "E_VERIFY")
    raise CardError(code, short, f"{name} must be a string")


def _validate_url(raw: str, name: str, max_len: int, allow_path: bool) -> str:
    """校验 http(s) URL：禁 userinfo/query/fragment，明文 http 仅允许回环主机。"""
    if not raw or len(raw) > max_len or any(ch.isspace() for ch in raw):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must be a non-empty URL <= {max_len} chars")
    try:
        parts = urllib.parse.urlsplit(raw)
        _ = parts.port  # 触发非法端口（如 :99999）的 ValueError
    except ValueError:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} URL/port syntax invalid") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} requires http(s) scheme and host")
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must not contain userinfo, query or fragment")
    # 明文 http 只允许回环；真实测试账号须显式配置 https。
    if parts.scheme == "http" and parts.hostname.lower() not in LOOPBACK_HOSTS:
        raise CardError(EXIT_ARG, "E_ARG", f"{name}: plaintext http is allowed only for loopback")
    path = parts.path.rstrip("/")
    if allow_path and not path:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must include a queue path")
    if not allow_path and path:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must not include a path")
    return f"{parts.scheme}://{parts.netloc}{path}"


def build_config(cli: Mapping[str, Any], file_cfg: Mapping[str, Any],
                 env: Mapping[str, str]) -> dict[str, Any]:
    """按「命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值」合并并校验全部占位符。"""
    known = {spec[0] for spec in FIELD_SPECS.values()}
    unknown = sum(1 for key in file_cfg if key not in known)

    def pick(key: str) -> tuple[Any, str]:
        """取出某字段原始值与来源标签；空 env 视为未设置，空 ETag/LAST_KEY 允许空串。"""
        json_key, env_key, default_val = FIELD_SPECS[key]
        if key in cli:
            return cli[key], "cli"
        if env.get(env_key):
            return env[env_key], "env"
        if json_key in file_cfg and not (key in ("etag", "last_key") and file_cfg[json_key] == ""):
            return file_cfg[json_key], "json"
        return default_val, "default"

    cfg: dict[str, Any] = {}
    # 先合并字符串字段与整数字段；来源标签用于区分 E_ARG 与 E_VERIFY。
    for name in ("aws_region", "bucket", "prefix", "queue_url", "kms_key_id", "etag",
                 "last_key", "role_arn", "role_session_name", "endpoint_url",
                 "state_file", "log_level"):
        raw, source = pick(name)
        cfg[name] = _as_str(raw, source, name)
    raw_mr, src_mr = pick("max_receive")
    cfg["max_receive"] = _as_int(raw_mr, src_mr, "max_receive")
    cfg["max_polls"] = _as_int(cli.get("max_polls", 0), "cli", "max_polls")
    cfg["mode"] = cli.get("mode", "run")

    # 区域、桶名、前缀与 KMS 标识按 AWS 命名规则约束。
    if not REGION_RE.fullmatch(cfg["aws_region"]):
        raise CardError(EXIT_ARG, "E_ARG", "aws_region must match ^[a-z]{2}-[a-z]+-[0-9]$")
    if (not BUCKET_RE.fullmatch(cfg["bucket"]) or ".." in cfg["bucket"]
            or re.fullmatch(r"\d+\.\d+\.\d+\.\d+", cfg["bucket"])):
        raise CardError(EXIT_ARG, "E_ARG", "bucket name is not a valid S3 bucket identifier")
    raw_prefix = cfg["prefix"]
    prefix = raw_prefix.rstrip("/")
    if (raw_prefix.startswith("/") or not prefix or len(prefix) > 128 or ".." in prefix
            or "//" in prefix or not PREFIX_RE.fullmatch(prefix)):
        raise CardError(EXIT_ARG, "E_ARG", "prefix must be relative, have no '..' or '//' and <=128 chars")
    cfg["prefix"] = prefix
    if not 1 <= cfg["max_receive"] <= 100:
        raise CardError(EXIT_ARG, "E_ARG", "max_receive must be in 1..100")
    if not KMS_KEY_RE.fullmatch(cfg["kms_key_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "kms_key_id must be alias/..., key UUID or KMS key ARN")

    # ETag 统一补双引号；LAST_KEY 必须落在 <PREFIX>/in/ 内，避免误扫其它前缀。
    etag = cfg["etag"]
    if etag and not ETAG_RE.fullmatch(etag):
        etag = f'"{etag}"'
        if not ETAG_RE.fullmatch(etag):
            raise CardError(EXIT_ARG, "E_ARG", "etag must be an opaque value <=120 printable chars")
    cfg["etag"] = etag
    if len(cfg["last_key"]) > 512 or any(ord(ch) < 0x20 for ch in cfg["last_key"]):
        raise CardError(EXIT_ARG, "E_ARG", "last_key too long or contains control characters")
    if cfg["last_key"] and not cfg["last_key"].startswith(f"{cfg['prefix']}/in/"):
        raise CardError(EXIT_ARG, "E_ARG", "last_key must start with <PREFIX>/in/")
    if not ROLE_ARN_RE.fullmatch(cfg["role_arn"]):
        raise CardError(EXIT_ARG, "E_ARG", "role_arn must be an IAM role ARN with 12-digit account id")
    if not SESSION_NAME_RE.fullmatch(cfg["role_session_name"]):
        raise CardError(EXIT_ARG, "E_ARG", "role_session_name must match ^[A-Za-z0-9+=,.@_-]{2,64}$")
    cfg["queue_url"] = _validate_url(cfg["queue_url"], "queue_url", 1024, allow_path=True)
    cfg["endpoint_url"] = _validate_url(cfg["endpoint_url"], "endpoint_url", 512, allow_path=False)
    if (len(cfg["state_file"]) > 260 or "\x00" in cfg["state_file"] or not cfg["state_file"]
            or ".." in Path(cfg["state_file"]).parts):
        raise CardError(EXIT_ARG, "E_ARG", "state_file must be a safe path without '..' and <=260 chars")
    if cfg["log_level"] not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")
    if cfg["max_polls"] < 0:
        raise CardError(EXIT_ARG, "E_ARG", "max_polls must be >= 0")

    # 校验全部通过后再设置日志阈值，避免非法级别影响错误日志输出。
    global LOG_LEVEL_THRESHOLD
    LOG_LEVEL_THRESHOLD = LEVEL_NUM[cfg["log_level"]]
    if unknown:
        emit_log("WARN", "config.load", 0, f"ignored unknown json fields count={unknown}")
    return cfg
```
条件：见卡头前提；`--selftest` 用合成字典直接调用 `build_config` 验证优先级与拒绝分支；`--run` 由 `load_config_file` 提供 JSON 字段层；所有占位符默认值只用于回环或合成测试账号。
检测/噪声：纯内存合并与校验；未知 JSON 字段仅记数量，不输出键名与字段值；校验失败抛 `CardError`，由 `main` 写 `fatal` 并按退出码 1/3 结束。

### 5. 对象键派生、消息/任务解析、哈希校验与受限执行

本段给出 `<PREFIX>/in/<TASK_ID>` 与 `<PREFIX>/out/<TASK_ID>` 的键派生、`parse_message_body`（解析 SQS 消息 `task_id`/`key`）、`verify_object_hash`（核对 `x-amz-meta-sha256` 与正文 SHA-256）、`execute_task_object`（仅 `ping`/`echo`，非法任务返回拒绝结果对象）与 `serialize_result`。本段只做纯内存计算，不调用 AWS API。

```python
# s3_sqs_channel.py 第 5/12 段：对象键派生、消息/任务解析、完整性校验与教学执行

def input_prefix(prefix: str) -> str:
    return f"{prefix}/in/"


def output_prefix(prefix: str) -> str:
    return f"{prefix}/out/"


def input_key(prefix: str, task_id: str) -> str:
    return f"{prefix}/in/{task_id}"


def output_key(prefix: str, task_id: str) -> str:
    return f"{prefix}/out/{task_id}"


def task_id_from_key(prefix: str, key: str) -> Optional[str]:
    """从 <PREFIX>/in/<TASK_ID> 提取任务 ID；不符合时返回 None。"""
    head = input_prefix(prefix)
    if not key.startswith(head):
        return None
    suffix = key[len(head):]
    return suffix if TASK_ID_RE.fullmatch(suffix) else None


def parse_message_body(raw_body: str, prefix: str) -> tuple[str, str]:
    """解析 SQS 消息体 JSON {"task_id","key"}，返回 (task_id, object_key)；非法抛 ValueError。"""
    try:
        obj = parse_json_object(raw_body.encode("utf-8", errors="strict"), "sqs-message")
    except (CardError, UnicodeEncodeError):
        raise ValueError("message body is not a strict JSON object") from None
    tid = obj.get("task_id")
    if not isinstance(tid, str) or not TASK_ID_RE.fullmatch(tid):
        raise ValueError("message task_id must be 16 lowercase hex chars")
    # key 可省略；若提供必须等于 <PREFIX>/in/<TASK_ID>，防止消息诱导读取任意对象。
    key = obj.get("key", input_key(prefix, tid))
    if not isinstance(key, str) or key != input_key(prefix, tid):
        raise ValueError("message key must equal <PREFIX>/in/<TASK_ID>")
    return tid, key


def verify_object_hash(metadata: Mapping[str, Any], body: bytes) -> None:
    """核对对象元数据 sha256 与正文 SHA-256；缺失、格式错或不符抛 VerifyError。"""
    declared = None
    for k, v in metadata.items():
        if str(k).lower() == "sha256":
            declared = str(v).strip().lower()
            break
    if not declared or not SHA256_RE.fullmatch(declared):
        raise VerifyError("metadata sha256 missing or malformed")
    actual = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(declared, actual):
        raise VerifyError("metadata sha256 mismatch with object body")


def make_result(task_id: str, rc: int, err: str, data: str = "") -> dict[str, Any]:
    """构造结果对象；rc 复用 D02 分类（0 成功、1 参数、3 校验），err 用 E_* 短码。"""
    return {"v": 1, "type": "result", "task_id": task_id, "rc": rc, "err": err,
            "data": data, "ts": int(time.time() * 1000)}


def serialize_result(result: Mapping[str, Any]) -> bytes:
    return (json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def execute_task_object(body: bytes, expected_task_id: str) -> dict[str, Any]:
    """解析任务 JSON 并执行受限教学动作（仅 ping/echo）；非法任务返回拒绝结果对象。"""
    try:
        task = parse_json_object(body, "task-object")
    except CardError:
        return make_result(expected_task_id, EXIT_VERIFY, "E_JSON", "")
    # 版本与任务 ID 必须与路径/消息一致，防止对象串号或未知格式。
    version = task.get("v", 1)
    if isinstance(version, bool) or version != 1:
        return make_result(expected_task_id, EXIT_VERIFY, "E_VERSION", "")
    if task.get("task_id") != expected_task_id:
        return make_result(expected_task_id, EXIT_ARG, "E_ARG", "")
    command = task.get("command")
    if command == "ping":
        return make_result(expected_task_id, EXIT_OK, "E_OK", "pong")
    if command == "echo":
        payload = task.get("text", "")
        if not isinstance(payload, str) or len(payload) > MAX_ECHO_CHARS:
            return make_result(expected_task_id, EXIT_ARG, "E_ARG", "")
        return make_result(expected_task_id, EXIT_OK, "E_OK", payload)
    # 仅接受 ping/echo；其它命令写拒绝结果而不执行 shell、子进程或 eval。
    return make_result(expected_task_id, EXIT_ARG, "E_ARG", "")
```
条件：见卡头前提；对象正文须不超过 4 MiB（由端口读取上限保证）且为严格 JSON；`echo` 文本上限 8192 字符；本段不产生网络、磁盘或进程行为。
检测/噪声：纯内存解析与哈希计算；拒绝结果对象 `rc=1/3` 也会照常写入 `out/` 并删除消息，因此异常的 `result.err` 可作为任务来源格式错误的观测线索。

### 6. 错误归类与 boto3 适配器（STS 临时凭据 + S3/SQS 调用）

本段实现 `translate_client_error`、`_iso_from_datetime` 与 `Boto3CloudPort`：在首次使用或距到期不足 300 秒时调用 `sts.assume_role(RoleArn=<ROLE_ARN>, RoleSessionName=<ROLE_SESSION_NAME>, DurationSeconds=3600)`，登记临时 `SecretAccessKey`/`SessionToken` 到脱敏表，并用临时凭据创建 S3/SQS 客户端；各方法按交接清单传固定参数（`ReceiveMessage` 五项、`GetObject` 条件请求、`PutObject` 的 `aws:kms` 与 `SSEKMSKeyId`、`ListObjectsV2` 的 `Prefix`/`StartAfter`/分页）。

```python
# s3_sqs_channel.py 第 6/12 段：错误归类与 boto3 适配器（STS 临时凭据 + S3/SQS 调用）

def translate_client_error(exc: Exception, operation: str) -> CardError:
    """把 botocore ClientError 归类为 D02 短码与退出码；不拼接凭据或请求头。"""
    response = getattr(exc, "response", {}) or {}
    err = response.get("Error", {}) or {}
    code = str(err.get("Code", ""))
    status = int((response.get("ResponseMetadata") or {}).get("HTTPStatusCode", 0) or 0)
    detail = f"{operation}: {code or 'ClientError'} HTTP={status}"
    if status == 304 or code in ("304", "NotModified"):
        return CardError(EXIT_VERIFY, "E_NOT_FOUND", detail)
    if code in ("AccessDenied", "AllAccessDisabled", "UnauthorizedOperation") or status in (401, 403):
        return CardError(EXIT_PERM, "E_PERM", detail)
    if code in ("ExpiredToken", "ExpiredTokenException", "InvalidClientTokenId", "InvalidAccessKeyId"):
        return CardError(EXIT_PERM, "E_AUTH", detail)
    if code in ("NoSuchBucket", "NoSuchQueue", "QueueDoesNotExist", "NoSuchKey") or status == 404:
        return CardError(EXIT_ARG, "E_NOT_FOUND", detail)
    if code in ("Throttling", "ThrottlingException", "SlowDown", "RequestLimitExceeded") or status == 429:
        return CardError(EXIT_NET, "E_RATE_LIMIT", detail)
    if status >= 500:
        return CardError(EXIT_NET, "E_INTERNAL", detail)
    return CardError(EXIT_VERIFY, "E_VERIFY", detail)


def _iso_from_datetime(value: Any) -> str:
    """把 boto3 返回的 Expiration（datetime 或字符串）转为 UTC ISO 文本供日志显示。"""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return str(value)


class Boto3CloudPort:
    """boto3 1.34+ 实现：STS AssumeRole 取临时凭据，到期前刷新，封装 S3/SQS 调用。"""

    def __init__(self, cfg: Mapping[str, Any]) -> None:
        try:
            import boto3
            from botocore.config import Config
            from botocore.exceptions import ClientError
        except ImportError:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "boto3>=1.34 required for --run") from None
        self._boto3 = boto3
        self._config_cls = Config
        self._client_error = ClientError
        self.cfg = cfg
        self._session = boto3.session.Session()
        self._s3 = None
        self._sqs = None
        self._expiry = 0.0
        self._expires_at = ""

    def ensure_credentials(self) -> dict[str, Any]:
        """凭据缺失或距到期不足 300 秒时 AssumeRole 并重建 S3/SQS 客户端。"""
        now = time.time()
        if self._s3 is not None and now + CRED_REFRESH_MARGIN_SEC < self._expiry:
            return {"refreshed": False, "expires_at": self._expires_at}
        try:
            sts_args = {"region_name": self.cfg["aws_region"], "endpoint_url": self.cfg["endpoint_url"]}
            sts = self._session.client("sts", **sts_args)
            resp = sts.assume_role(RoleArn=self.cfg["role_arn"], RoleSessionName=self.cfg["role_session_name"],
                                   DurationSeconds=3600)
        except self._client_error as exc:
            raise translate_client_error(exc, "AssumeRole") from None
        creds = resp["Credentials"]
        # 只登记临时 secret/token 用于日志替换，绝不写入日志或状态文件。
        register_secret(creds.get("SecretAccessKey"))
        register_secret(creds.get("SessionToken"))
        expiration = creds["Expiration"]
        self._expiry = expiration.timestamp() if isinstance(expiration, datetime) else time.time() + 3600
        self._expires_at = _iso_from_datetime(expiration)
        kwargs = {"region_name": self.cfg["aws_region"],
                  "aws_access_key_id": creds["AccessKeyId"],
                  "aws_secret_access_key": creds["SecretAccessKey"],
                  "aws_session_token": creds["SessionToken"]}
        client_session = self._boto3.session.Session(**kwargs)
        # 自定义端点常为本地模拟器；使用 path-style 避免把测试桶名解析成虚拟主机。
        s3_cfg = self._config_cls(s3={"addressing_style": "path"})
        self._s3 = client_session.client("s3", endpoint_url=self.cfg["endpoint_url"], config=s3_cfg)
        self._sqs = client_session.client("sqs", endpoint_url=self.cfg["endpoint_url"])
        return {"refreshed": True, "expires_at": self._expires_at}

    def get_queue_attributes(self, queue_url: str) -> dict[str, str]:
        """GetQueueAttributes(All)：预检队列可见数、DLQ RedrivePolicy 是否配置。"""
        try:
            resp = self._sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["All"])
        except self._client_error as exc:
            raise translate_client_error(exc, "GetQueueAttributes") from None
        return {str(k): str(v) for k, v in (resp.get("Attributes") or {}).items()}

    def receive_message(self, queue_url: str) -> list[dict[str, Any]]:
        """ReceiveMessage：固定 10 条、20 秒长轮询、30 秒可见性超时、AttributeNames=All。"""
        try:
            resp = self._sqs.receive_message(
                QueueUrl=queue_url, MaxNumberOfMessages=SQS_MAX_MESSAGES,
                WaitTimeSeconds=SQS_WAIT_SECONDS, VisibilityTimeout=SQS_VISIBILITY_TIMEOUT,
                AttributeNames=["All"])
        except self._client_error as exc:
            raise translate_client_error(exc, "ReceiveMessage") from None
        return list(resp.get("Messages", []) or [])

    def delete_message(self, queue_url: str, receipt_handle: str) -> None:
        try:
            self._sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt_handle)
        except self._client_error as exc:
            raise translate_client_error(exc, "DeleteMessage") from None

    def get_object(self, bucket: str, key: str, if_none_match: str = "") -> dict[str, Any]:
        """GetObject：带 IfNoneMatch 条件请求；304 返回 not_modified，404 返回 missing。"""
        params = {"Bucket": bucket, "Key": key}
        if if_none_match:
            params["IfNoneMatch"] = if_none_match
        try:
            resp = self._s3.get_object(**params)
            body = resp["Body"].read(MAX_OBJECT_BYTES + 1)
        except self._client_error as exc:
            # 304/404 在 boto3 中均可能以 ClientError 抛出，单独识别为去重/缺失标记。
            response = getattr(exc, "response", {}) or {}
            status = int((response.get("ResponseMetadata") or {}).get("HTTPStatusCode", 0) or 0)
            code = str((response.get("Error") or {}).get("Code", ""))
            if status == 304 or code in ("304", "NotModified"):
                return {"not_modified": True, "missing": False}
            if status == 404 or code in ("NoSuchKey", "NoSuchBucket"):
                return {"not_modified": False, "missing": True}
            raise translate_client_error(exc, "GetObject") from None
        if len(body) > MAX_OBJECT_BYTES:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "object body exceeds 4 MiB cap")
        metadata = {str(k).lower(): str(v) for k, v in (resp.get("Metadata") or {}).items()}
        return {"not_modified": False, "missing": False, "body": body, "metadata": metadata,
                "etag": str(resp.get("ETag", "")), "sse": str(resp.get("ServerSideEncryption", ""))}

    def put_object(self, bucket: str, key: str, body: bytes, *, server_side_encryption: str,
                   sse_kms_key_id: str, content_type: str = "application/json",
                   metadata: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
        """PutObject：显式 SSE-KMS 与密钥 ID，返回 ETag。"""
        params = {
            "Bucket": bucket, "Key": key, "Body": body,
            "ServerSideEncryption": server_side_encryption, "SSEKMSKeyId": sse_kms_key_id,
            "ContentType": content_type,
            "Metadata": {str(k): str(v) for k, v in (metadata or {}).items()},
        }
        try:
            resp = self._s3.put_object(**params)
        except self._client_error as exc:
            raise translate_client_error(exc, "PutObject") from None
        return {"etag": str(resp.get("ETag", ""))}

    def list_objects_v2(self, bucket: str, prefix: str, start_after: str = "",
                        continuation_token: str = "", max_keys: int = LIST_MAX_KEYS) -> dict[str, Any]:
        """ListObjectsV2：Prefix=<PREFIX>/in/ 与 StartAfter 补扫，支持 ContinuationToken 翻页。"""
        params: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix, "MaxKeys": int(max_keys)}
        if start_after:
            params["StartAfter"] = start_after
        if continuation_token:
            params["ContinuationToken"] = continuation_token
        try:
            resp = self._s3.list_objects_v2(**params)
        except self._client_error as exc:
            raise translate_client_error(exc, "ListObjectsV2") from None
        return resp
```
条件：见卡头前提；仅 `--run` 实例化本类，需要 `boto3>=1.34,<2` 与 `botocore`；调用方凭据链需有 `sts:AssumeRole` 权限且角色已按最小权限配置；自定义端点使用 path-style；`GetObject` 正文上限 4 MiB。
检测/噪声：`--run` 会在约 300 秒前刷新临时凭据，CloudTrail 管理事件中可见周期性 `AssumeRole`（`eventName=AssumeRole`、`requestParameters.roleArn`、`roleSessionName=<ROLE_SESSION_NAME>`）；客户端 `User-Agent` 为 boto3 默认格式（含 Python/boto3/botocore 版本），若进程注入自定义 UA 可结合基线比对；本段不写日志、不输出凭据，网络目标仅为配置的 `<ENDPOINT_URL>`。

### 7. selftest 用内存 FakeCloudPort

本段实现与 `Boto3CloudPort` 同签名的 `FakeCloudPort`，完全在内存中模拟 STS `AssumeRole`、`GetQueueAttributes`、`ReceiveMessage`（计数与可见性）、`DeleteMessage`、`GetObject`（`IfNoneMatch`/304/缺失）、`PutObject`（记录 KMS 参数并保存对象）与 `ListObjectsV2`（排序、`StartAfter` 与分页令牌），并支持注入下一次 `PutObject`/`DeleteMessage` 失败与错误元数据哈希。调用序列记录在 `calls`，供自检断言「先写结果后删消息」与固定 SQS 参数。

```python
# s3_sqs_channel.py 第 7/12 段：selftest 用内存 FakeCloudPort

class FakeCloudPort:
    """内存模拟 STS/SQS/S3：记录调用顺序，支持注入 Put/Delete 失败与元数据哈希错误。"""

    def __init__(self, cfg: Mapping[str, Any]) -> None:
        self.cfg = cfg
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.objects: dict[str, dict[str, Any]] = {}
        self.messages: list[dict[str, Any]] = []
        self.queue_attrs: dict[str, str] = {
            "ApproximateNumberOfMessages": "0",
            "ApproximateNumberOfMessagesNotVisible": "0",
            "ApproximateNumberOfMessagesDelayed": "0",
            "VisibilityTimeout": str(SQS_VISIBILITY_TIMEOUT),
            "RedrivePolicy": json.dumps({
                "deadLetterTargetArn": "arn:aws:sqs:us-east-1:000000000000:cskf-lab-dlq",
                "maxReceiveCount": int(cfg["max_receive"]),
            }),
        }
        self.fail_put_next = False
        self.fail_delete_next = False
        self._rh_seq = 0
        self._cred_calls = 0

    def ensure_credentials(self) -> dict[str, Any]:
        """模拟 AssumeRole：首次调用返回 refreshed=1，之后在有效期内返回 0。"""
        self._cred_calls += 1
        self.calls.append(("AssumeRole", {"role_arn": self.cfg["role_arn"]}))
        return {"refreshed": self._cred_calls == 1, "expires_at": "2026-12-23T00:00:00Z"}

    def get_queue_attributes(self, queue_url: str) -> dict[str, str]:
        self.calls.append(("GetQueueAttributes", {"QueueUrl": queue_url}))
        return dict(self.queue_attrs)

    def receive_message(self, queue_url: str) -> list[dict[str, Any]]:
        """模拟 ReceiveMessage：仅返回未删除且可见的消息，递增接收计数并发放新回执。"""
        self.calls.append(("ReceiveMessage", {
            "QueueUrl": queue_url, "MaxNumberOfMessages": SQS_MAX_MESSAGES,
            "WaitTimeSeconds": SQS_WAIT_SECONDS, "VisibilityTimeout": SQS_VISIBILITY_TIMEOUT,
            "AttributeNames": ["All"],
        }))
        out: list[dict[str, Any]] = []
        for msg in self.messages:
            if msg["deleted"] or not msg["visible"]:
                continue
            msg["visible"] = False
            msg["count"] += 1
            self._rh_seq += 1
            msg["rh"] = f"rh-{self._rh_seq}"
            out.append({"Body": msg["Body"], "ReceiptHandle": msg["rh"],
                        "Attributes": {"ApproximateReceiveCount": str(msg["count"])}})
            if len(out) >= SQS_MAX_MESSAGES:
                break
        return out

    def release_all(self) -> None:
        """模拟可见性超时到期：把未删除消息重新置为可见。"""
        for msg in self.messages:
            if not msg["deleted"]:
                msg["visible"] = True

    def delete_message(self, queue_url: str, receipt_handle: str) -> None:
        self.calls.append(("DeleteMessage", {"QueueUrl": queue_url, "ReceiptHandle": receipt_handle}))
        if self.fail_delete_next:
            self.fail_delete_next = False
            raise CardError(EXIT_NET, "E_INTERNAL", "injected DeleteMessage failure")
        for msg in self.messages:
            if msg["rh"] == receipt_handle:
                msg["deleted"] = True

    def put_input_object(self, task_id: str, task_obj: Mapping[str, Any], *,
                         sha_override: Optional[str] = None,
                         metadata: Optional[Mapping[str, Any]] = None) -> str:
        """写入 <PREFIX>/in/<TASK_ID> 对象并返回 ETag；sha_override 用于注入哈希不匹配。"""
        key = input_key(self.cfg["prefix"], task_id)
        body = json.dumps(dict(task_obj), separators=(",", ":")).encode("utf-8")
        meta = {"sha256": sha_override if sha_override is not None else hashlib.sha256(body).hexdigest()}
        if metadata:
            meta.update(metadata)
        return self._store(key, body, meta)

    def _store(self, key: str, body: bytes, metadata: Optional[Mapping[str, Any]] = None) -> str:
        """内部写入对象：ETag 取正文 SHA-256 前 32 位加双引号模拟 S3 配额，元数据键小写。"""
        etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
        self.objects[key] = {
            "body": bytes(body), "etag": etag,
            "metadata": {str(k).lower(): str(v) for k, v in (metadata or {}).items()},
            "sse": "", "kms": "",
        }
        return etag

    def enqueue(self, task_id: str, key: str = "", body: Optional[bytes] = None) -> dict[str, Any]:
        """向内存队列追加消息；默认消息体为 {"task_id","key"}。"""
        payload = body if body is not None else json.dumps(
            {"task_id": task_id, "key": key or input_key(self.cfg["prefix"], task_id)},
            separators=(",", ":")).encode("utf-8")
        msg = {"Body": payload, "deleted": False, "visible": True, "count": 0, "rh": None}
        self.messages.append(msg)
        return msg

    def get_object(self, bucket: str, key: str, if_none_match: str = "") -> dict[str, Any]:
        """模拟条件读取：ETag 命中 IfNoneMatch 返回 not_modified，缺失返回 missing。"""
        self.calls.append(("GetObject", {"Bucket": bucket, "Key": key, "IfNoneMatch": if_none_match}))
        obj = self.objects.get(key)
        if obj is None:
            return {"not_modified": False, "missing": True}
        if if_none_match and if_none_match == obj["etag"]:
            return {"not_modified": True, "missing": False}
        return {"not_modified": False, "missing": False, "body": obj["body"],
                "metadata": dict(obj["metadata"]), "etag": obj["etag"], "sse": obj["sse"]}

    def put_object(self, bucket: str, key: str, body: bytes, *, server_side_encryption: str,
                   sse_kms_key_id: str, content_type: str = "application/json",
                   metadata: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
        """模拟 PutObject：记录 KMS/ContentType/Metadata 参数；可注入一次失败。"""
        self.calls.append(("PutObject", {
            "Bucket": bucket, "Key": key, "ServerSideEncryption": server_side_encryption,
            "SSEKMSKeyId": sse_kms_key_id, "ContentType": content_type,
            "metadata": dict(metadata or {}),
        }))
        if self.fail_put_next:
            self.fail_put_next = False
            raise CardError(EXIT_NET, "E_INTERNAL", "injected PutObject failure")
        etag = self._store(key, body, metadata)
        self.objects[key]["sse"] = server_side_encryption
        self.objects[key]["kms"] = sse_kms_key_id
        return {"etag": etag}

    def list_objects_v2(self, bucket: str, prefix: str, start_after: str = "",
                        continuation_token: str = "", max_keys: int = LIST_MAX_KEYS) -> dict[str, Any]:
        """模拟 ListObjectsV2：按键排序，支持 StartAfter 首页与数字下标 ContinuationToken。"""
        self.calls.append(("ListObjectsV2", {
            "Bucket": bucket, "Prefix": prefix, "StartAfter": start_after,
            "ContinuationToken": continuation_token, "MaxKeys": int(max_keys),
        }))
        keys = sorted(k for k in self.objects if k.startswith(prefix))
        if continuation_token:
            start = int(continuation_token) if continuation_token.isdigit() else 0
        else:
            start = 0
            if start_after:
                while start < len(keys) and keys[start] <= start_after:
                    start += 1
        page = keys[start:start + max_keys]
        truncated = start + len(page) < len(keys)
        contents = [{"Key": k, "ETag": self.objects[k]["etag"],
                     "Size": len(self.objects[k]["body"])} for k in page]
        return {"Contents": contents, "IsTruncated": truncated,
                "NextContinuationToken": str(start + len(page)) if truncated else ""}
```
条件：见卡头前提；本段仅在 `--selftest` 使用，纯内存、不打开套接字、不读写磁盘；模拟的 `ReceiveMessage` 不等待 20 秒，可见性由 `release_all()` 显式模拟超时。
检测/噪声：无真实 AWS API 调用与网络流量；仅记录内存调用序列供自检断言，不产生系统遥测。

### 8. ChannelWorker：预检、单条消息处理与「结果持久化后删除」

本段实现 `ChannelWorker` 的预检与单条消息处理：`preflight` 记录凭据到期时间、队列可见/不可见/延迟计数与 DLQ `RedrivePolicy`；`process_message` 先解析消息，按「任务 ID 去重删除 → 接收次数超过 `<MAX_RECEIVE>` 告警留待 DLQ → `GetObject(IfNoneMatch)` → 元数据哈希 → 受限执行 → `PutObject(aws:kms)` → 更新状态 → `DeleteMessage`」顺序处理。任何在删消息前的失败都不删除、不标记完成；权限错误向上抛出，其余单任务瞬时失败记 `WARN` 后继续。

```python
# s3_sqs_channel.py 第 8/12 段：ChannelWorker 预检、单条消息处理与结果持久化后删除

class ChannelWorker:
    """通道主逻辑：预检 → ReceiveMessage → GetObject/校验/执行 → PutObject → DeleteMessage；空队列补扫。"""

    def __init__(self, cfg: Mapping[str, Any], port: Any, state: StateStore,
                 sleep_fn: Any = time.sleep) -> None:
        self.cfg = cfg
        self.port = port
        self.state = state
        self.sleep_fn = sleep_fn

    def preflight(self) -> None:
        """预检：确保临时凭据就绪，读取队列属性并核对 DLQ RedrivePolicy 阈值。"""
        info = self.port.ensure_credentials()
        emit_log("INFO", "creds.assumed", 0,
                 f"temporary workload credentials ready expires_at={info['expires_at']} "
                 f"refreshed={int(info['refreshed'])}")
        attrs = self.port.get_queue_attributes(self.cfg["queue_url"])
        emit_log("INFO", "queue.preflight", 0,
                 f"visible={attrs.get('ApproximateNumberOfMessages', '0')} "
                 f"not_visible={attrs.get('ApproximateNumberOfMessagesNotVisible', '0')} "
                 f"delayed={attrs.get('ApproximateNumberOfMessagesDelayed', '0')}")
        raw = attrs.get("RedrivePolicy")
        if not raw:
            emit_log("WARN", "dlq.no_redrive", 2,
                     "RedrivePolicy missing; messages keep redelivering instead of moving to DLQ")
            return
        try:
            policy = json.loads(raw)
            max_rc = int(str(policy.get("maxReceiveCount", "0")))
        except (ValueError, TypeError):
            emit_log("WARN", "dlq.no_redrive", 2, "RedrivePolicy unparseable; cannot confirm DLQ redrive")
            return
        # 工作负载告警阈值与队列重驱阈值不一致时告警，两者共同决定 DLQ 行为。
        if max_rc != int(self.cfg["max_receive"]):
            emit_log("WARN", "dlq.threshold_mismatch", 2,
                     f"queue RedrivePolicy maxReceiveCount={max_rc} differs from "
                     f"worker max_receive={self.cfg['max_receive']}")
        else:
            emit_log("INFO", "dlq.configured", 0, f"redrive policy maxReceiveCount={max_rc}")

    def _delete_after_done(self, receipt_handle: str, task_id: str, reason: str) -> None:
        """结果/状态已持久化或已去重后删除消息；失败仅告警，权限错误向上抛出。"""
        try:
            self.port.delete_message(self.cfg["queue_url"], receipt_handle)
            emit_log("INFO", "msg.deleted", 0, f"message deleted reason={reason}", task_id=task_id)
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            emit_log("WARN", "msg.delete_failed", exc.code,
                     "DeleteMessage failed; result kept, redelivery will dedupe",
                     task_id=task_id, err=f"{exc.short}: {exc.detail}")

    def _receive_count(self, msg: Mapping[str, Any]) -> int:
        """读取 ApproximateReceiveCount；属性缺失或非正整数时按 1 处理。"""
        raw = (msg.get("Attributes") or {}).get("ApproximateReceiveCount")
        try:
            return max(1, int(str(raw)))
        except (TypeError, ValueError):
            return 1

    def process_message(self, msg: Mapping[str, Any]) -> str:
        """处理一条 SQS 消息；返回 done/dedup/dlq/verify_failed/failed/rejected/not_modified/missing。"""
        receipt = str(msg.get("ReceiptHandle", ""))
        count = self._receive_count(msg)
        try:
            task_id, key = parse_message_body(str(msg.get("Body", "")), self.cfg["prefix"])
        except ValueError as exc:
            # 格式非法的消息永不成功；不删除，交给可见性超时与 DLQ，避免无限重试风暴。
            emit_log("WARN", "msg.rejected", 1,
                     "SQS message format invalid; left for visibility timeout or DLQ",
                     err=f"E_ARG: {exc}")
            return "rejected"
        # 已完成任务的重投直接补删消息，避免已持久化结果在计数超阈值时误入 DLQ。
        if self.state.is_processed(task_id):
            emit_log("DEBUG", "task.dedup", 0, "task already processed; deleting duplicate delivery",
                     task_id=task_id)
            self._delete_after_done(receipt, task_id, "dedup")
            return "dedup"
        if count > int(self.cfg["max_receive"]):
            # 严格大于阈值即告警；不删除消息，由源队列 RedrivePolicy 转入 DLQ。
            emit_log("WARN", "dlq.alert", 2,
                     f"receive_count={count} exceeds max_receive={self.cfg['max_receive']}; "
                     "left for redrive to DLQ",
                     task_id=task_id, err="E_NET: dlq threshold exceeded")
            return "dlq"
        started = time.monotonic()
        try:
            etag = self.state.etag_for(key)
            obj = self.port.get_object(self.cfg["bucket"], key, if_none_match=etag)
            if obj.get("not_modified"):
                emit_log("DEBUG", "task.not_modified", 0, "IfNoneMatch returned 304; object unchanged",
                         task_id=task_id)
                return "not_modified"
            if obj.get("missing"):
                emit_log("WARN", "task.missing_object", 1, "input object missing; left for redelivery",
                         task_id=task_id, err="E_NOT_FOUND: input object missing")
                return "missing"
            # 先核对 x-amz-meta-sha256，不符时不执行、不写结果、不删消息。
            verify_object_hash(obj.get("metadata") or {}, obj["body"])
            result = execute_task_object(obj["body"], task_id)
            result_body = serialize_result(result)
            result_sha = hashlib.sha256(result_body).hexdigest()
            self.port.put_object(
                self.cfg["bucket"], output_key(self.cfg["prefix"], task_id), result_body,
                server_side_encryption="aws:kms", sse_kms_key_id=self.cfg["kms_key_id"],
                content_type="application/json",
                metadata={"sha256": result_sha, "task_id": task_id})
            # 结果对象写入成功后才记录状态并删除消息；顺序不可颠倒。
            self.state.mark_done(task_id, key, obj.get("etag", ""))
            self.state.save()
            emit_log("INFO", "result.persisted", 0,
                     f"result written task_rc={result['rc']} task_err={result['err']}",
                     task_id=task_id, bytes_count=len(result_body),
                     duration_ms=int((time.monotonic() - started) * 1000))
            self._delete_after_done(receipt, task_id, "result_persisted")
            return "done"
        except VerifyError as exc:
            emit_log("WARN", "task.verify_failed", 3,
                     "object metadata hash check failed; not executed",
                     task_id=task_id, err=f"E_VERIFY: {exc}")
            return "verify_failed"
        except CardError as exc:
            if exc.code == EXIT_PERM:
                raise
            emit_log("WARN", "task.stage_failed", exc.code, "stage failure; message not deleted",
                     task_id=task_id, err=f"{exc.short}: {exc.detail}")
            return "failed"
```
条件：见卡头前提；`preflight` 需队列已存在且可 `GetQueueAttributes`（缺权限退出 4，队列不存在退出 1）；单条消息处理期间若 `PutObject`、状态保存、`GetObject` 或 `DeleteMessage` 出现权限错误立即退出 4，其余瞬时错误保持消息不删并返回失败；`VerifyError` 仅记录告警，消息等待重投或 DLQ。
检测/噪声：每条成功消息对应一次 `GetObject`、一次 `PutObject`、一次 `DeleteMessage`；失败重投使 `ApproximateReceiveCount` 递增且无 `PutObject`；`dlq.alert` 后程序不发起任何 SQS 写调用；日志不含对象正文与凭据，`result.persisted` 只记任务结果码、字节数与耗时。

### 9. ChannelWorker：`ListObjectsV2` 补扫与轮询主循环

本段实现 `_backfill_one`、`backfill_scan`、`poll_once` 与 `run_loop`：`ReceiveMessage` 返回空时按 `<PREFIX>/in/` 与 `StartAfter=<LAST_KEY>` 补扫，沿分页令牌最多 20 页，任务 ID 已处理或 `IfNoneMatch` 304 跳过，其余执行与写结果并推进游标；瞬时失败停在当前键之前，校验失败记录后越过。`run_loop` 负责预检、轮询次数上限、网络错误退避与 Ctrl+C 收尾。

```python
# s3_sqs_channel.py 第 9/12 段：ListObjectsV2 补扫与轮询主循环

    def _backfill_one(self, task_id: str, key: str) -> str:
        """补扫单个对象：IfNoneMatch → 哈希校验 → 执行 → Put；无回执可删，不调用 DeleteMessage。"""
        etag = self.state.etag_for(key)
        obj = self.port.get_object(self.cfg["bucket"], key, if_none_match=etag)
        if obj.get("not_modified"):
            emit_log("DEBUG", "task.not_modified", 0, "backfill: IfNoneMatch 304; unchanged", task_id=task_id)
            return "not_modified"
        if obj.get("missing"):
            return "missing"
        verify_object_hash(obj.get("metadata") or {}, obj["body"])
        result = execute_task_object(obj["body"], task_id)
        result_body = serialize_result(result)
        self.port.put_object(
            self.cfg["bucket"], output_key(self.cfg["prefix"], task_id), result_body,
            server_side_encryption="aws:kms", sse_kms_key_id=self.cfg["kms_key_id"],
            content_type="application/json",
            metadata={"sha256": hashlib.sha256(result_body).hexdigest(), "task_id": task_id})
        self.state.mark_done(task_id, key, obj.get("etag", ""))
        emit_log("INFO", "backfill.task_done", 0,
                 f"backfill result persisted task_rc={result['rc']}",
                 task_id=task_id, bytes_count=len(result_body))
        return "done"

    def backfill_scan(self) -> int:
        """空队列时补扫 <PREFIX>/in/：支持分页，按任务 ID/IfNoneMatch 去重，返回新完成数。"""
        prefix_in = input_prefix(self.cfg["prefix"])
        state = self.state
        token = ""
        done_count = 0
        stop = False
        for page in range(LIST_MAX_PAGES):
            try:
                resp = self.port.list_objects_v2(
                    self.cfg["bucket"], prefix_in,
                    start_after=(state.last_key if page == 0 else ""),
                    continuation_token=token, max_keys=LIST_MAX_KEYS)
            except CardError as exc:
                if exc.code == EXIT_PERM:
                    raise
                emit_log("WARN", "backfill.list_failed", exc.code, "ListObjectsV2 failed",
                         err=f"{exc.short}: {exc.detail}")
                state.save()
                return done_count
            contents = resp.get("Contents", []) or []
            for item in contents:
                key = str(item.get("Key", ""))
                if not key.startswith(prefix_in):
                    continue
                tid = key[len(prefix_in):]
                if not TASK_ID_RE.fullmatch(tid):
                    # 非任务对象（如目录占位或临时文件）只推进游标，不报错。
                    state.advance(key)
                    continue
                if state.is_processed(tid):
                    state.advance(key)
                    continue
                try:
                    outcome = self._backfill_one(tid, key)
                except VerifyError as exc:
                    # 校验失败不执行也不删 SQS 消息；补扫游标越过以免永久阻塞后续对象。
                    emit_log("WARN", "task.verify_failed", 3,
                             "backfill: metadata hash check failed; skipped",
                             task_id=tid, err=f"E_VERIFY: {exc}")
                    state.advance(key)
                    state.save()
                    continue
                except CardError as exc:
                    if exc.code == EXIT_PERM:
                        raise
                    # 瞬时失败保留游标在失败键之前，下次补扫重试同一对象。
                    emit_log("WARN", "backfill.stage_failed", exc.code,
                             "backfill stage failed; cursor kept before key",
                             task_id=tid, err=f"{exc.short}: {exc.detail}")
                    stop = True
                    break
                if outcome == "done":
                    done_count += 1
                state.advance(key)
                state.save()
            state.save()
            if stop:
                break
            if resp.get("IsTruncated"):
                token = str(resp.get("NextContinuationToken", ""))
                if not token:
                    break
                continue
            break
        emit_log("INFO", "backfill.summary", 0,
                 f"backfill pass done new_results={done_count} last_key_set={int(bool(state.last_key))}")
        return done_count

    def poll_once(self) -> list[str]:
        """一轮轮询：有消息则逐条处理，空结果时执行一次补扫。"""
        msgs = self.port.receive_message(self.cfg["queue_url"])
        if not msgs:
            self.backfill_scan()
            return []
        return [self.process_message(msg) for msg in msgs]

    def run_loop(self, max_polls: int = 0) -> int:
        """轮询主循环：空队列补扫；网络错误指数退避，连续 8 次失败退出 2，Ctrl+C 退出 0。"""
        self.preflight()
        polls = 0
        net_failures = 0
        try:
            while max_polls == 0 or polls < max_polls:
                polls += 1
                try:
                    outcomes = self.poll_once()
                    net_failures = 0
                    emit_log("DEBUG", "poll.tick", 0,
                             f"poll={polls} outcomes={','.join(outcomes) if outcomes else 'empty'}")
                except CardError as exc:
                    if exc.code == EXIT_PERM:
                        raise
                    net_failures += 1
                    emit_log("WARN", "poll.backoff", exc.code,
                             f"poll failed ({net_failures}/{MAX_NET_FAILURES}); backing off",
                             err=f"{exc.short}: {exc.detail}")
                    if net_failures >= MAX_NET_FAILURES:
                        raise CardError(EXIT_NET, exc.short or "E_NET",
                                        f"poll failed {net_failures} consecutive times") from None
                    # 退避不超过 30 秒，切成 1 秒小段以便 Ctrl+C 及时中断。
                    delay = min(2.0 ** net_failures, float(MAX_BACKOFF_SEC))
                    deadline = time.monotonic() + delay
                    while time.monotonic() < deadline:
                        self.sleep_fn(min(1.0, max(0.0, deadline - time.monotonic())))
        except KeyboardInterrupt:
            emit_log("INFO", "poll.stop", 0, "interrupted by user")
            return EXIT_OK
        emit_log("INFO", "poll.done", 0, f"polling finished polls={polls}")
        return EXIT_OK
```
条件：见卡头前提；补扫只在 `ReceiveMessage` 返回空消息时执行；单次补扫最多 20 页、每页 100 个对象；`state.last_key` 须维护为 `<PREFIX>/in/` 下的键，否则配置校验阶段拒绝；`run_loop` 的 `max_polls=0` 表示持续轮询，`--selftest` 不调用 `run_loop`。
检测/噪声：补扫对应 CloudTrail S3 数据事件 `ListObjectsV2`（及可能的 `GetObject`）；`StartAfter` 推进导致列表请求触发后续页时带 `continuation-token`；空队列后的补扫在没有新对象时只产生一次 `ListObjectsV2` 与 `backfill.summary`，不会发送 SQS 请求以外的写操作。

### 10. 自检前段：配置合并、参数解析、键与任务模型

本段为 `--selftest` 的第一部分：断言四层配置优先级与错误归类、严格 JSON 拒绝分支、`parse_args` 互斥与缺值处理、对象键派生、SQS 消息体校验、元数据哈希核对与 `ping`/`echo` 任务执行/拒绝分支。全部断言仅用内存值与 `FakeCloudPort`，失败抛 `CardError(3, "E_VERIFY")`。

```python
# s3_sqs_channel.py 第 10/12 段：自检前段（配置合并、参数解析、键与任务模型）

def _assert(cond: bool, message: str) -> None:
    """自检断言：失败时以退出码 3 / E_VERIFY 中止，消息不含敏感值。"""
    if not cond:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"selftest: {message}")


def _expect_error(fn: Any, code: int, short: str, label: str) -> None:
    """断言 fn() 抛出指定退出码与短码的 CardError。"""
    try:
        fn()
    except CardError as exc:
        _assert(exc.code == code and exc.short == short,
                f"{label}: expected {code}/{short}, got {exc.code}/{exc.short}")
        return
    raise CardError(EXIT_VERIFY, "E_VERIFY", f"selftest: {label} did not raise")


def _selftest_config() -> None:
    """验证四层合并优先级、ETag 规范化与参数/格式拒绝分支。"""
    env = {"CSKF_BUCKET": "env-bucket", "CSKF_MAX_RECEIVE": "5", "CSKF_LOG_LEVEL": "DEBUG"}
    file_cfg = {"bucket": "json-bucket", "prefix": "json-prefix", "max_receive": 7,
                "etag": "abc123", "last_key": "json-prefix/in/0123456789abcdef"}
    cli = {"mode": "run", "bucket": "cli-bucket", "aws_region": "us-east-1", "log_level": "INFO"}
    cfg = build_config(cli, file_cfg, env)
    _assert(cfg["bucket"] == "cli-bucket", "cli should override env and json")
    _assert(cfg["max_receive"] == 5, "env should override json and default")
    _assert(cfg["prefix"] == "json-prefix", "json prefix should be used")
    _assert(cfg["etag"] == '"abc123"', "etag should be quoted")
    _assert(cfg["last_key"] == "json-prefix/in/0123456789abcdef", "last_key seed")
    defaults = build_config({"mode": "run"}, {}, {})
    _assert(defaults["queue_url"] == DEFAULT_QUEUE_URL
            and defaults["max_receive"] == DEFAULT_MAX_RECEIVE, "defaults should match test values")
    # 参数与格式错误统一 E_ARG(1)；JSON 类型错误统一 E_VERIFY(3)。
    _expect_error(lambda: build_config({"mode": "run", "aws_region": "US"}, {}, {}),
                  1, "E_ARG", "bad region")
    _expect_error(lambda: build_config({"mode": "run", "bucket": "Bad_Bucket"}, {}, {}),
                  1, "E_ARG", "bad bucket")
    _expect_error(lambda: build_config({"mode": "run", "prefix": "a/../b"}, {}, {}),
                  1, "E_ARG", "dotdot prefix")
    _expect_error(lambda: build_config({"mode": "run", "max_receive": "0"}, {}, {}),
                  1, "E_ARG", "max_receive zero")
    _expect_error(lambda: build_config({"mode": "run"}, {"max_receive": True}, {}),
                  3, "E_VERIFY", "bool max_receive")
    _expect_error(lambda: build_config({"mode": "run", "queue_url": "http://10.0.0.5:4566/q"}, {}, {}),
                  1, "E_ARG", "plaintext non-loopback queue_url")
    _expect_error(lambda: build_config({"mode": "run", "endpoint_url": "http://127.0.0.1:4566/x"}, {}, {}),
                  1, "E_ARG", "endpoint with path")
    _expect_error(lambda: build_config({"mode": "run", "state_file": "../state.json"}, {}, {}),
                  1, "E_ARG", "state path traversal")
    _expect_error(lambda: build_config({"mode": "run", "log_level": "TRACE"}, {}, {}),
                  1, "E_ARG", "bad log level")
    _expect_error(lambda: build_config({"mode": "run", "last_key": "other/in/0123456789abcdef"}, {}, {}),
                  1, "E_ARG", "last_key outside prefix")
    # JSON 严格解析：BOM、重复键、非对象与 NaN 均 E_JSON(3)。
    _expect_error(lambda: parse_json_object(b"\xef\xbb\xbf{}"), 3, "E_JSON", "BOM")
    _expect_error(lambda: parse_json_object(b'{"a":1,"a":2}'), 3, "E_JSON", "duplicate key")
    _expect_error(lambda: parse_json_object(b"[]"), 3, "E_JSON", "non-object top level")
    _expect_error(lambda: parse_json_object(b'{"a":NaN}'), 3, "E_JSON", "NaN constant")
    # 命令行模式互斥、未知参数与缺值。
    _assert(parse_args(["--selftest"])["mode"] == "selftest", "selftest mode")
    _assert(parse_args(["--help"]).get("help") is True, "help flag")
    _expect_error(lambda: parse_args([]), 1, "E_ARG", "missing mode")
    _expect_error(lambda: parse_args(["--run", "--selftest"]), 1, "E_ARG", "both modes")
    _expect_error(lambda: parse_args(["--run", "--bucket"]), 1, "E_ARG", "missing value")
    _expect_error(lambda: parse_args(["--run", "--bogus"]), 1, "E_ARG", "unknown flag")


def _selftest_task_model() -> None:
    """验证键派生、消息解析、元数据 SHA-256 校验与 ping/echo/拒绝结果。"""
    tid = "0f1e2d3c4b5a6978"
    prefix = DEFAULT_PREFIX
    _assert(input_key(prefix, tid) == f"{prefix}/in/{tid}", "input key")
    _assert(output_key(prefix, tid) == f"{prefix}/out/{tid}", "output key")
    _assert(task_id_from_key(prefix, input_key(prefix, tid)) == tid, "extract task id")
    _assert(task_id_from_key(prefix, f"{prefix}/in/not-a-task") is None, "reject bad key")
    tid2, key2 = parse_message_body(json.dumps({"task_id": tid, "key": input_key(prefix, tid)}), prefix)
    _assert((tid2, key2) == (tid, input_key(prefix, tid)), "message parse")
    for bad in (b"not-json", json.dumps({"task_id": "XYZ"}).encode(),
                json.dumps({"task_id": tid, "key": f"{prefix}/out/{tid}"}).encode()):
        try:
            parse_message_body(bad.decode(), prefix)
            _assert(False, "bad message accepted")
        except ValueError:
            pass
    task = {"v": 1, "task_id": tid, "command": "echo", "text": "hello"}
    body = json.dumps(task, separators=(",", ":")).encode()
    digest = hashlib.sha256(body).hexdigest()
    verify_object_hash({"sha256": digest}, body)  # 正确摘要应通过
    for meta in ({}, {"sha256": "0" * 64}, {"sha256": "short"}):
        try:
            verify_object_hash(meta, body)
            _assert(False, "bad metadata hash accepted")
        except VerifyError:
            pass
    result = execute_task_object(body, tid)
    _assert(result["rc"] == 0 and result["data"] == "hello" and result["err"] == "E_OK", "echo result")
    ping = execute_task_object(json.dumps({"v": 1, "task_id": tid, "command": "ping"}).encode(), tid)
    _assert(ping["data"] == "pong", "ping result")
    unsupported = execute_task_object(json.dumps({"v": 1, "task_id": tid, "command": "sh"}).encode(), tid)
    _assert(unsupported["rc"] == 1 and unsupported["err"] == "E_ARG", "unsupported command rejected")
    bad_version = execute_task_object(json.dumps({"v": 2, "task_id": tid, "command": "ping"}).encode(), tid)
    _assert(bad_version["err"] == "E_VERSION", "bad version rejected")
    wrong_tid = execute_task_object(
        json.dumps({"v": 1, "task_id": "1" * 16, "command": "ping"}).encode(), tid)
    _assert(wrong_tid["rc"] == 1 and wrong_tid["err"] == "E_ARG", "task id mismatch rejected")
```
条件：见卡头前提；本段仅供 `--selftest`，不触碰 `boto3`、网络或磁盘；`parse_json_object` 的 1 MiB 上限也适用于任务对象与 SQS 消息体。
检测/噪声：无系统行为；自检只操作合成任务 ID、合成对象内容与内存异常，不包含真实桶名、凭据或密钥。

### 11. 自检后段：通道成功与失败场景

本段为 `--selftest` 的第二部分：用 `FakeCloudPort` 跑通成功路径（断言 `PutObject` 早于 `DeleteMessage`、KMS 参数与 SQS 固定参数、重复消息去重）、`PutObject` 失败不删与超阈值 DLQ 告警、`DeleteMessage` 失败后的重投去重、哈希不符不执行不删；同时构造自检环境与日志捕获辅助函数。

```python
# s3_sqs_channel.py 第 11/12 段：自检后段（成功与失败场景）

def _new_worker(max_receive: int = 3, seed_etag: str = "",
                seed_last_key: str = "") -> tuple[dict[str, Any], FakeCloudPort, StateStore, ChannelWorker]:
    """构造内存测试环境：默认配置 + FakeCloudPort + 内存 StateStore（不读写磁盘）。"""
    cfg = build_config({"mode": "run", "max_receive": str(max_receive),
                        "etag": seed_etag, "last_key": seed_last_key,
                        "log_level": "DEBUG"}, {}, {})
    fake = FakeCloudPort(cfg)
    state = StateStore(None, seed_etag=cfg["etag"], seed_last_key=cfg["last_key"])
    state.load()
    return cfg, fake, state, ChannelWorker(cfg, fake, state)


def _log_text() -> str:
    """返回当前 selftest 捕获的日志文本；未设置捕获流时返回空串。"""
    return LOG_STREAM.getvalue() if hasattr(LOG_STREAM, "getvalue") else ""


def _selftest_success_path() -> None:
    """成功路径：严格检查调用顺序、SQS 参数、KMS 参数、结果内容与重复消息去重。"""
    cfg, fake, state, worker = _new_worker()
    tid = "0f1e2d3c4b5a6978"
    fake.put_input_object(tid, {"v": 1, "task_id": tid, "command": "ping"})
    fake.enqueue(tid)
    worker.preflight()
    _assert(worker.poll_once() == ["done"], "successful message should finish")
    out = fake.objects[output_key(cfg["prefix"], tid)]
    _assert(out["sse"] == "aws:kms" and out["kms"] == DEFAULT_KMS_KEY_ID, "KMS params on result")
    verify_object_hash(out["metadata"], out["body"])
    result = json.loads(out["body"].decode("utf-8"))
    _assert(result["rc"] == 0 and result["err"] == "E_OK" and result["data"] == "pong", "result content")
    _assert(fake.messages[0]["deleted"] and state.is_processed(tid), "message deleted and state saved")
    ops = [name for name, _ in fake.calls]
    _assert(ops.index("PutObject") < ops.index("DeleteMessage"), "PutObject must precede DeleteMessage")
    recv = [p for name, p in fake.calls if name == "ReceiveMessage"][0]
    _assert(recv["MaxNumberOfMessages"] == 10 and recv["WaitTimeSeconds"] == 20
            and recv["VisibilityTimeout"] == 30 and recv["AttributeNames"] == ["All"], "fixed SQS params")
    get_call = [p for name, p in fake.calls if name == "GetObject"][0]
    _assert(get_call["Bucket"] == cfg["bucket"] and get_call["Key"] == input_key(cfg["prefix"], tid)
            and get_call["IfNoneMatch"] == "", "first GetObject should be unconditional")
    # 同任务重复投递：命中 processed，只补删消息，不第二次写结果。
    fake.enqueue(tid)
    puts_before = sum(1 for name, _ in fake.calls if name == "PutObject")
    worker.poll_once()
    _assert(sum(1 for name, _ in fake.calls if name == "PutObject") == puts_before, "dedup no extra put")
    _assert(fake.messages[-1]["deleted"], "duplicate message deleted")


def _selftest_failure_paths() -> None:
    """失败路径：Put 失败不删、超阈值 DLQ 告警不删、Delete 失败重投去重、哈希错不执行。"""
    tid = "1a2b3c4d5e6f7081"
    cfg, fake, state, worker = _new_worker(max_receive=1)
    fake.put_input_object(tid, {"v": 1, "task_id": tid, "command": "ping"})
    fake.enqueue(tid)
    fake.fail_put_next = True
    _assert(worker.poll_once() == ["failed"], "put failure should return failed")
    _assert(not fake.messages[0]["deleted"] and not state.is_processed(tid), "put failure keeps message")
    fake.release_all()
    _assert(worker.poll_once() == ["dlq"], "second receive over threshold should alert")
    _assert(not fake.messages[0]["deleted"], "dlq alert must not delete message")
    _assert(sum(1 for name, _ in fake.calls if name == "PutObject") == 1, "over threshold must not retry put")
    _assert("dlq.alert" in _log_text(), "dlq.alert log expected")
    # DeleteMessage 失败：结果已持久化，重投按任务 ID 去重并补删，不重复写结果。
    cfg, fake, state, worker = _new_worker()
    fake.put_input_object(tid, {"v": 1, "task_id": tid, "command": "ping"})
    fake.enqueue(tid)
    fake.fail_delete_next = True
    _assert(worker.poll_once() == ["done"], "result persisted despite delete failure")
    _assert(not fake.messages[0]["deleted"] and state.is_processed(tid), "delete failure keeps message")
    fake.release_all()
    puts_before = sum(1 for name, _ in fake.calls if name == "PutObject")
    worker.poll_once()
    _assert(fake.messages[0]["deleted"], "redelivery should delete duplicate")
    _assert(sum(1 for name, _ in fake.calls if name == "PutObject") == puts_before, "no duplicate result put")
    # 元数据哈希不符：不执行、不写结果、不删消息。
    cfg, fake, state, worker = _new_worker()
    fake.put_input_object(tid, {"v": 1, "task_id": tid, "command": "ping"}, sha_override="0" * 64)
    fake.enqueue(tid)
    _assert(worker.poll_once() == ["verify_failed"], "hash mismatch should fail verification")
    _assert(output_key(cfg["prefix"], tid) not in fake.objects and not fake.messages[0]["deleted"],
            "hash mismatch must not write result or delete")


```
条件：见卡头前提；本段仅供 `--selftest`，只用内存 `FakeCloudPort` 与内存 `StateStore`，不导入 `boto3`、不打开套接字、不读写磁盘；成功路径依赖 `_new_worker` 传入 `log_level=DEBUG` 以捕获 `task.dedup`、`task.not_modified` 等调试事件。
检测/噪声：无系统行为；仅内存调用序列与日志流捕获，不产生网络、文件或进程遥测。

### 12. 自检后段：补扫去重、脱敏、CLI 与 main

本段为 `--selftest` 的第三部分与程序入口：验证空队列触发的 `ListObjectsV2` 补扫、`StartAfter` 游标推进、按任务 ID 与 `IfNoneMatch` 304 去重，验证脱敏函数对 AccessKey、密钥、令牌与签名的掩码，随后是 `run_selftest` 汇总、`usage`、`load_config`、`main`（退出码映射与 `fatal`）及标准入口 `if __name__ == "__main__"`。

```python
# s3_sqs_channel.py 第 12/12 段：补扫去重、脱敏、CLI 与 main


def _selftest_backfill() -> None:
    """补扫：空队列触发 ListObjectsV2，StartAfter 推进，任务 ID 与 IfNoneMatch 304 去重。"""
    tid = "0f1e2d3c4b5a6978"
    cfg, fake, state, worker = _new_worker()
    fake.put_input_object(tid, {"v": 1, "task_id": tid, "command": "echo", "text": "lab backfill"})
    worker.poll_once()  # ReceiveMessage 空 → 自动补扫
    _assert(output_key(cfg["prefix"], tid) in fake.objects, "backfill should write result")
    _assert(state.last_key == input_key(cfg["prefix"], tid) and state.is_processed(tid),
            "backfill cursor/state")
    first_list = [p for name, p in fake.calls if name == "ListObjectsV2"][0]
    _assert(first_list["Prefix"] == input_prefix(cfg["prefix"]) and first_list["StartAfter"] == "",
            "backfill Prefix/StartAfter")
    puts_before = sum(1 for name, _ in fake.calls if name == "PutObject")
    _assert(worker.backfill_scan() == 0, "second backfill should find nothing new")
    _assert(sum(1 for name, _ in fake.calls if name == "PutObject") == puts_before,
            "no duplicate backfill put")
    last_list = [p for name, p in fake.calls if name == "ListObjectsV2"][-1]
    _assert(last_list["StartAfter"] == input_key(cfg["prefix"], tid), "second StartAfter uses last_key")
    # IfNoneMatch 304：种子 ETag 命中未变对象时直接跳过，不执行、不写结果。
    tid2 = "1a2b3c4d5e6f7081"
    cfg2, fake2, state2, worker2 = _new_worker()
    etag = fake2.put_input_object(tid2, {"v": 1, "task_id": tid2, "command": "ping"})
    state2.seed_etag = etag
    worker2.poll_once()
    _assert(output_key(cfg2["prefix"], tid2) not in fake2.objects and not state2.is_processed(tid2),
            "IfNoneMatch 304 must not execute")
    get_call = [p for name, p in fake2.calls if name == "GetObject"][0]
    _assert(get_call["IfNoneMatch"] == etag, "GetObject should carry seed ETag")
    _assert("task.not_modified" in _log_text(), "not_modified log expected")
    # ListObjectsV2 分页：3 个对象、每页 2 个，第二页带令牌并返回剩余 1 个。
    fake3 = FakeCloudPort(build_config({"mode": "run"}, {}, {}))
    for i in range(3):
        fake3._store(f"{DEFAULT_PREFIX}/in/{i:016x}", b"{}",
                     {"sha256": hashlib.sha256(b"{}").hexdigest()})
    page1 = fake3.list_objects_v2(DEFAULT_BUCKET, input_prefix(DEFAULT_PREFIX), max_keys=2)
    _assert(len(page1["Contents"]) == 2 and page1["IsTruncated"], "first page truncated")
    page2 = fake3.list_objects_v2(DEFAULT_BUCKET, input_prefix(DEFAULT_PREFIX),
                                  continuation_token=page1["NextContinuationToken"], max_keys=2)
    _assert(len(page2["Contents"]) == 1 and not page2["IsTruncated"], "second page complete")


def _selftest_redaction() -> None:
    """日志脱敏与 D02 字段：登记 secret 后输出日志应替换为 *** 且每行可解析。"""
    register_secret("S3cr3tSessionTokenValue")
    emit_log("WARN", "selftest.redact", 2,
             "token=S3cr3tSessionTokenValue with\nnewline",
             err="E_VERIFY: S3cr3tSessionTokenValue")
    lines = _log_text().splitlines()
    _assert(lines and "S3cr3tSessionTokenValue" not in lines[-1] and "***" in lines[-1],
            "secret must be redacted")
    obj = json.loads(lines[-1])
    for key in ("ts", "level", "component", "event", "session_id", "task_id", "rc", "msg"):
        _assert(key in obj, f"missing log field {key}")
    for line in lines:
        json.loads(line)  # 任一非 JSON 行都应抛异常


def run_selftest() -> None:
    """纯标准库内存自检入口：捕获日志、依次运行各场景、校验全部日志行并输出结果。"""
    global LOG_STREAM
    old_stream = LOG_STREAM
    capture = io.StringIO()
    LOG_STREAM = capture
    try:
        _selftest_config()
        _selftest_task_model()
        _selftest_success_path()
        _selftest_failure_paths()
        _selftest_backfill()
        _selftest_redaction()
        emit_log("INFO", "selftest.ok", 0, "all in-memory assertions passed")
        _assert("selftest.ok" in capture.getvalue(), "selftest.ok log missing")
    finally:
        LOG_STREAM = old_stream
    print("self-check ok")


def usage() -> None:
    """向 stdout 打印模式与占位符命令行选项（不含任何凭据选项）。"""
    print("S3 object polling + SQS queue channel (R-C2X-120, isolated lab only)\n"
          "  --run | --selftest        choose one mode (selftest is offline, memory only)\n"
          "  --config <file>           JSON config (--config > CSKF_CONFIG > ./cskf.json)\n"
          "  --aws-region <r>          e.g. us-east-1\n"
          "  --bucket <name>           private test bucket\n"
          "  --prefix <prefix>         object prefix for in/ and out/\n"
          "  --queue-url <url>         standard SQS source queue URL\n"
          "  --kms-key-id <id>         alias/..., key UUID or KMS key ARN\n"
          "  --max-receive <n>         DLQ alert threshold 1..100 (default 3)\n"
          "  --etag <value>            seed ETag for IfNoneMatch dedupe\n"
          "  --last-key <key>          seed ListObjectsV2 StartAfter cursor\n"
          "  --role-arn <arn>          workload role ARN for STS AssumeRole\n"
          "  --role-session-name <n>   STS session name\n"
          "  --endpoint-url <url>      AWS compatible endpoint (loopback default)\n"
          "  --state-file <path>       local dedupe/cursor state JSON\n"
          "  --log-level <level>       DEBUG|INFO|WARN|ERROR\n"
          "  --max-polls <n>           poll rounds (0 = until Ctrl+C)\n"
          "  --help                    print this message\n")


def load_config(cli: Mapping[str, Any], env: Optional[Mapping[str, str]] = None) -> dict[str, Any]:
    """读取配置文件、合并并校验，输出 config.loaded 日志（不打印凭据与对象正文）。"""
    environment = os.environ if env is None else env
    file_cfg = load_config_file(cli, environment)
    cfg = build_config(cli, file_cfg, environment)
    emit_log("INFO", "config.loaded", 0,
             f"mode={cfg['mode']} region={cfg['aws_region']} bucket={cfg['bucket']} "
             f"prefix={cfg['prefix']} max_receive={cfg['max_receive']} kms_key_id={cfg['kms_key_id']} "
             f"log_level={cfg['log_level']} queue_url={cfg['queue_url']} "
             f"etag_seed={int(bool(cfg['etag']))} last_key_seed={int(bool(cfg['last_key']))}")
    return cfg


def main(argv: list[str]) -> int:
    """程序入口：分层捕获 CardError/KeyboardInterrupt/未预期异常，统一写 fatal 并返回 D02 退出码。"""
    try:
        opts = parse_args(argv)
        if opts.get("help"):
            usage()
            return EXIT_OK
        if opts["mode"] == "selftest":
            run_selftest()
            return EXIT_OK
        cfg = load_config(opts)
        port = Boto3CloudPort(cfg)
        state = StateStore(Path(cfg["state_file"]), seed_etag=cfg["etag"], seed_last_key=cfg["last_key"])
        state.load()
        worker = ChannelWorker(cfg, port, state)
        return worker.run_loop(cfg["max_polls"])
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        emit_log("INFO", "poll.stop", 0, "interrupted by user")
        return EXIT_OK
    except Exception as exc:
        # 未知异常不泄漏敏感内容，只记录异常类名并按 E_INTERNAL(2) 兜底。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只用内存 `FakeCloudPort` 与内存 `StateStore`，不导入 `boto3`、不打开套接字、不读写磁盘；`--run` 需要 `boto3>=1.34,<2` 与可用的 `sts:AssumeRole`/S3/SQS/KMS 权限；`main` 的 `fatal` 与 `poll.stop` 按 D02 输出，`CardError.code` 直接作为进程退出码。
检测/噪声：`--selftest` 本身无网络与文件行为；`--run` 启动时产生一次 `AssumeRole` 与一次 `GetQueueAttributes`，随后进入 `ReceiveMessage`（长轮询 20 秒）；`config.loaded` 只含合成配置与队列 URL，不含凭据字段；`--help` 只打印用法并退出 0，不读配置、不联网。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印模式与选项，不解析配置、不联网、不读写文件 | 0 | `E_OK` |
| `--selftest` | 纯内存跑通配置合并、任务/哈希校验、成功链路、失败/DLQ、补扫/304、脱敏断言，`stdout` 输出 `self-check ok` | 0 | `E_OK`（`selftest.ok`） |
| 正常消息 `ping`/`echo` | 预检凭据与队列 → `ReceiveMessage` → `GetObject(IfNoneMatch)` → 元数据哈希通过 → 执行 → `PutObject(aws:kms, SSEKMSKeyId)` → 状态保存 → `DeleteMessage` | 0（单轮后继续轮询） | `E_OK`（`result.persisted`、`msg.deleted`） |
| 同任务重投或重复消息 | 任务 ID 命中 `processed` → 只补删消息，不重复写结果；不命中时 `IfNoneMatch` 304 跳过执行 | 0 | `E_OK`（`task.dedup`/`task.not_modified`，DEBUG） |
| `PutObject`/状态保存瞬时失败（非权限） | 不删消息、不标记完成，记 `WARN`；可见性 30 秒超时后重投，`ApproximateReceiveCount` 递增 | 0（进程继续） | `E_INTERNAL`/`E_NET`（`task.stage_failed`） |
| 接收次数严格大于 `<MAX_RECEIVE>` | 不执行、不写结果、不删消息，记告警；消息等待 RedrivePolicy 转入 DLQ（程序不调用 `SendMessage`） | 0（进程继续） | `E_NET`（`dlq.alert`，`rc=2`） |
| 对象元数据 `sha256` 缺失/格式错/不符 | 不执行、不写结果、不更新 ETag、不删消息，记告警；重投或由 DLQ 承接 | 0（进程继续） | `E_VERIFY`（`task.verify_failed`，`rc=3`） |
| 任务 JSON 非法、版本/任务 ID 不符、命令不支持 | 生成 `rc=1/3` 的拒绝结果对象并持久化、保存状态、删除消息，避免毒丸循环 | 0（进程继续） | `E_JSON`/`E_ARG`/`E_VERSION`（结果对象 `err`） |
| `DeleteMessage` 失败 | 结果与状态已持久化，记 `WARN`；重投按任务 ID 去重并补删 | 0（进程继续；权限错误则 4） | `E_INTERNAL`（`msg.delete_failed`） |
| 队列为空（SQS 通知缺失或唤醒丢失） | 执行 `ListObjectsV2(Prefix=<PREFIX>/in/, StartAfter=<LAST_KEY>)` 补扫，按任务 ID/304 去重，写结果并推进游标；补扫不删除消息 | 0 | `E_OK`（`backfill.task_done`/`backfill.summary`） |
| `AssumeRole`/S3/SQS/KMS 返回 403 或 401 | 权限/鉴权错误立即退出，不继续轮询、不写对象 | 4 | `E_PERM`/`E_AUTH`（`fatal`） |
| 队列不存在（预检或 `QueueDoesNotExist`） | 预检阶段退出 1；轮询阶段按可重试错误退避，连续 8 次退出 2 | 1（预检）/2 | `E_NOT_FOUND`（`fatal`/`poll.backoff`） |
| `Throttling`/`SlowDown`/5xx/网络超时 | 单任务失败不删消息；轮询失败指数退避，连续 8 次退出 2 | 2 | `E_RATE_LIMIT`/`E_INTERNAL`/`E_NET`（`poll.backoff`、`fatal`） |
| 配置/状态 JSON 损坏、BOM、重复键、超 1 MiB、字段非法 | 启动即拒绝，不进入轮询；状态文件不静默归零 | 3 | `E_JSON`/`E_VERIFY`（`fatal`） |
| 占位符格式/范围错误、显式 `--config` 不存在、缺少 `boto3` | 参数/配置层拒绝；`--run` 缺 `boto3` 归校验失败 | 1 或 3 | `E_ARG`/`E_VERIFY`（`fatal`） |
| Ctrl+C 中断 `--run` | 记录 `poll.stop`，已保存的 `processed`/`etags`/`last_key` 保留，未删消息等待重投 | 0 | `E_OK`（`poll.stop`） |

## 对应检测观测

以下观测面向防守方在 AWS 测试账号或本地模拟环境中采集与核对；本卡未在真实账号采集事件，字段以 CloudTrail 事件参考、S3 服务器访问日志格式与 SQS CloudWatch 指标文档为准，规则名与阈值**写卡时回填**。

- **CloudTrail 管理事件与 `AssumeRole`。** 临时凭据获取在 CloudTrail 管理事件中表现为 `eventName=AssumeRole`（`eventSource=sts.amazonaws.com`），字段含 `requestParameters.roleArn`（对应 `<ROLE_ARN>`）、`roleSessionName`（对应 `<ROLE_SESSION_NAME>`）、`responseElements.assumedRoleUser.arn` 与 `expiration`；`GetQueueAttributes` 属 SQS 管理调用，可能以管理事件记录（不同账号的 CloudTrail 事件类型筛选会影响可见性），而 `ReceiveMessage`/`DeleteMessage`/`SendMessage` 等 SQS 数据面调用不在 CloudTrail 中。关注异常角色会话：非预期 `roleSessionName`、非工作负载来源 IP 或 VPC 端点的 `AssumeRole`、同一会话短时间内大量 `AssumeRole`、会话过期前后的失败调用（`AccessDenied`/`ExpiredToken`）。
- **CloudTrail S3 数据事件。** 桶需在 Trail 上启用 S3 数据事件（`GetObject`、`PutObject`、`ListObjectsV2`，按前缀 `<PREFIX>/in/` 与 `<PREFIX>/out/` 过滤），否则只能看到管理事件而看不到对象读写；核对 Trail 是否选择目标 S3 对象数据事件的方法见 [检查 CloudTrail 是否选择了目标 S3 对象数据事件](../../../../云与容器/AWS云服务/检查%20CloudTrail%20是否选择了目标%20S3%20对象数据事件.md)。事件关键字段：`eventName`、`requestParameters.bucketName`、`requestParameters.key`（`<PREFIX>/in/<TASK_ID>` 与 `<PREFIX>/out/<TASK_ID>`）、`userIdentity.sessionContext.sessionIssuer.arn` 与 `role-session-name`、`sourceIPAddress`、`userAgent`、`additionalEventData`（含 `x-amz-auth`、TLS 版本等，视配置）、`errorCode`/`errorMessage`。本通道典型序列是 `ListObjectsV2(Prefix=<PREFIX>/in/)`、`GetObject(<PREFIX>/in/<TASK_ID>)`、`PutObject(<PREFIX>/out/<TASK_ID>)`，KMS 加密还会触发 `Decrypt`/`GenerateDataKey`（`eventSource=kms.amazonaws.com`，通常记入管理或审计事件）。`GetObject` 带 `IfNoneMatch` 命中 304 时在数据事件与访问日志中可能只有请求记录而无响应体；`PutObject` 的 `ServerSideEncryption=aws:kms` 与 `SSEKMSKeyId` 常见于请求参数或 `additionalEventData`，需结合账号基线核对。
- **S3 服务器访问日志与对象存储端点。** 启用 S3 服务器访问日志后，每条请求含 `owner`、`bucket`、`time`、`remote_ip`、`requester`、`request_id`、`operation`（`REST.GET.OBJECT`、`REST.PUT.OBJECT`、`REST.GET.BUCKET`）、`key`、`request_uri`、`http_status`（`200`/`304`/`403`）、`error_code`（`NoSuchKey`/`AccessDenied`）、`bytes_sent`、`object_size`、`total_time`、`user_agent`、`version_id`、`host_header`、`tls_details` 等。`remote_ip` 多为工作负载经网关端点或 NAT 出口地址；如使用 S3 网关 VPC 端点，VPC 流日志可看到工作负载到端点弹性网络接口的 443 连接（目的地址随区域与端点变化，不写真实地址）。关注 `304` 比例升高（去重命中）、`403` 激增（IAM 或 KMS 权限配置漂移、探测）、`operation=REST.PUT.OBJECT` 写入 `out/` 后紧跟 `GET` 核对结果，以及 `tls_details`/`user_agent` 与正常应用不一致。
- **SQS 指标与 DLQ。** SQS 数据面不在 CloudTrail，需用 CloudWatch 指标与队列属性：`NumberOfMessagesReceived`（每 30 秒窗口内 `ReceiveMessage` 返回的消息数，注意长轮询空响应不计数）、`NumberOfEmptyReceives`、`NumberOfMessagesDeleted`、`NumberOfMessagesSent`、`ApproximateNumberOfMessagesVisible`、`ApproximateNumberOfMessagesNotVisible`（长轮询与可见性超时造成的不可见积压）、`ApproximateAgeOfOldestMessage`（最旧消息年龄，持续升高表示消费停滞或持续失败重投）、`NumberOfMessagesDelayed`；源队列的 DLQ 指标（DLQ 的 `NumberOfMessagesReceived`/`ApproximateNumberOfMessagesVisible`）出现非零说明消息被重驱。排查方向：`NumberOfMessagesReceived > 0` 而 `NumberOfMessagesDeleted` 明显偏低、`ApproximateNumberOfMessagesNotVisible` 长期接近 10（一批长轮询占满）或 `ApproximateAgeOfOldestMessage` 单调上升；`NumberOfMessagesSent` 在源队列上出现非预期增长提示有其它主体拥有 `sqs:SendMessage`（本卡角色无此权限，需核对是否权限漂移或外部写入）。
- **VPC 流日志与网络出口。** VPC 流日志记录 `srcaddr`、`dstaddr`、`srcport`、`dstport`（443）、`protocol`（6）、`packets`、`bytes`、`action`、`flowlogstatus`；工作负载经 S3 网关端点或接口端点访问时，可关联到端点 ENI、子网网络 ACL 与安全组；经公网端点时需经 NAT 网关或代理出口。关注工作负载非预期地跨 VPC/跨子网访问 S3/SQS 端点、非工作负载时段的持续长连接（长轮询 20 秒周期常表现为连接复用但每 20 秒一次的请求节奏，仍可从代理或端点日志看出），以及访问未在资产清单中的桶/队列/区域。若使用代理或出口防火墙，还可看 `CONNECT` 目标与 SNI 是否属于预期区域端点（此处不写真实域名，按测试账号实际端点核对）。
- **异常角色会话、User-Agent、跨账号与 4xx 激增。** 角色会话名固定为 `<ROLE_SESSION_NAME>` 时，偏离该前缀的会话名、来自非工作负载角色 ARN 的 `AssumeRole`、或同一会话同时从多个源 IP 发请求属高价值线索；`userAgent` 若为 `Boto3/<version>` 需与测试账号中其它自动化基线比对，非预期 UA（如 curl、自定义脚本或其他 SDK）说明有其它客户端使用同一角色或桶；`userIdentity.accountId` 与桶/队列所有者账号不一致、或 `invokedBy`/`sourceIPAddress` 异常的值指示跨账号访问模式。4xx 激增（`403 AccessDenied`/`KMS.AccessDeniedException`、`404 NoSuchKey`、`400` 签名错误、`429 Throttling`/`503 SlowDown`）既可能是权限漂移、对象被提前删除，也可能是凭据探测或错误配置；结合 `errorCode` 与主体、对象键前缀、时间窗口做基线判定。`GetObject` 404 持续出现而 SQS 仍有投递，提示通知与对象生命周期不同步或对象被清理。
- **GuardDuty 与 ATT&CK 回填。** GuardDuty 的 S3 防护与云凭据/角色异常 findings（如 `UnauthorizedAccess`/`AnomalousBehavior`、S3 恶意或异常访问、IAM 角色异常使用，具体类型名随 GuardDuty 版本与功能启用状态变化）可作为告警源，需确认 S3 Protection 与对应数据源已启用；GuardDuty 告警不能替代 CloudTrail 原始事件核对。ATT&CK 对应 `T1567.002`（Exfiltration Over Web Service: Exfiltration to Cloud Storage，<https://attack.mitre.org/techniques/T1567/002/>；结果对象写入云存储与数据外带形态）与 `T1102.002`（Web Service: One-Way Communication，<https://attack.mitre.org/techniques/T1102/002/>；经云服务拉取指令的轮询形态），另可参考双向通信子技术 `T1102.003` 对照 S3 写结果与 SQS 通知方向。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**，检测总体框架与隔离条件见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- **程序内正常清理与异常清理**：每条成功消息在 `PutObject` 与状态保存之后 `DeleteMessage`；失败消息保留在队列由可见性超时重投或 RedrivePolicy 转入 DLQ。进程退出时不需要额外线程或后台任务清理；`Ctrl+C` 只记 `poll.stop` 并保留已写入的状态与结果对象。若发生 `CardError(4)` 权限错误，按日志中 `err` 定位缺失的 IAM/KMS 权限，补齐后重跑；不要为了绕过失败而删除消息或给角色授予 `s3:*`/`sqs:SendMessage`。
- **回滚状态文件**：状态文件是去重与补扫游标的唯一本地来源；正常结束时无残留临时文件（`atomic_write_json` 使用 `.<pid>.tmp` 并在成功后 `os.replace`）。怀疑状态损坏时先备份原文件，检查 JSON 字段 `processed`/`etags`/`last_key`；若要重放任务可删除或归档状态文件，并按需用 `--etag`/`--last-key` 重新播种；不要手工修成非法结构，否则启动按 `E_JSON`/`E_VERIFY` 退出 3。复验：用 `jq -e . <STATE_FILE>` 校验 JSON，确认 `processed` 与 `etags` 均为字符串数组/对象且 `last_key` 落在 `<PREFIX>/in/` 下。
- **清理测试云资源**：测试结束在隔离测试账号中清空并删除测试桶内 `<PREFIX>/in/`、`<PREFIX>/out/` 对象，按版本控制要求处理对象版本与删除标记；删除或停用测试 SQS 源队列与 DLQ（先确认无消息），移除测试角色与临时策略；保留或归档测试期间导出的 CloudTrail 事件、S3 访问日志与指标快照前先脱敏（去掉临时凭据、内部账号标识与真实 IP），然后删除临时导出的原始副本。本地删除 `cskf.json`、`<STATE_FILE>` 与 `stderr` 日志文件，核对仓库只保留本卡 Markdown。
- **撤销凭据与权限**：临时角色凭据 1 小时自动过期；如需立即失效，在测试账号中撤销或修改角色会话策略、轮换默认凭据链上的长期凭据，并确认 CloudTrail 中不再出现该 `role-session-name` 的后续 `AssumeRole`。若误把长期 AccessKey 写入配置或日志，立即在测试账号停用并轮换该 AccessKey，再按 D02 脱敏规则清理导出副本。
- **恢复环境设置**：清除测试 shell 中临时设置的影响本卡的 `CSKF_*` 变量（如 `CSKF_BUCKET`、`CSKF_PREFIX`、`CSKF_QUEUE_URL`、`CSKF_KMS_KEY_ID`、`CSKF_ROLE_ARN`、`CSKF_ENDPOINT_URL`、`CSKF_STATE_FILE`、`CSKF_LOG_LEVEL`；PowerShell 用 `Remove-Item Env:CSKF_*`，Bash 用 `unset` 对应变量），并确认测试机默认 AWS 配置未被修改；若为观测临时启用 CloudTrail 数据事件、S3 访问日志或 GuardDuty，按备份恢复原配置并停止测试用日志投递。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、云与 SaaS 占位符与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-120 需求行与交付约定）。
- [来源说明：AWS IAM、S3 与 CloudTrail 工程文档选集](../../../../参考资料/来源说明/AWS%20IAM、S3%20与%20CloudTrail%20工程文档选集.md)：AWS 在线文档入口、选定核对范围与未归档原件说明（本卡按其登记的章节范围静态核对，未复制文档正文）。
- [同时核对 S3 账号与桶级 Block Public Access](../../../../云与容器/AWS云服务/同时核对%20S3%20账号与桶级%20Block%20Public%20Access.md)、[检查 CloudTrail 是否选择了目标 S3 对象数据事件](../../../../云与容器/AWS云服务/检查%20CloudTrail%20是否选择了目标%20S3%20对象数据事件.md)：桶阻止公共访问与 S3 数据事件选择器的库内核对方法。
- [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[云SaaS轮询.md](../channel/云SaaS轮询.md)、[TelegramBot轮询通道.md](TelegramBot轮询通道.md)、[Graph邮件与OneDrive轮询.md](Graph邮件与OneDrive轮询.md)、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)：通道审计、对照卡与隔离条件（均为静态阅读，未运行其代码）。
- [来源说明：红队与对抗/C2流量与协议特征](../../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md)：C2 流量与协议特征来源说明，供对照轮询通道的流量与检测观测。

### 官方文档与出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/核对范围 | 许可 |
| --- | --- | --- | --- | --- |
| Amazon S3：`GetObject`、`PutObject`、`ListObjectsV2` API 与条件请求 `IfNoneMatch` | Amazon Web Services | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html>；<https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html>；<https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html> | 在线文档持续更新，核对日 2026-12-23；未取得固定提交或原件校验值 | 官方文档版权归 AWS，链接与条款入口 <https://aws.amazon.com/terms/>；本卡仅作事实核对与出处标注，未复制正文 |
| Amazon SQS：`ReceiveMessage`、`DeleteMessage`、`GetQueueAttributes` 与可见性超时/DLQ 重驱 | Amazon Web Services | <https://docs.aws.amazon.com/AWSSimpleQueueService/latest/APIReference/API_ReceiveMessage.html>；<https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html> | 同上；在线文档 | 同上 |
| AWS STS：`AssumeRole` 与临时安全凭据 | Amazon Web Services | <https://docs.aws.amazon.com/STS/latest/APIReference/API_AssumeRole.html> | 同上；在线文档 | 同上 |
| AWS KMS：SSE-KMS 与 `kms:Decrypt`/`kms:GenerateDataKey` 权限 | Amazon Web Services | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingKMSEncryption.html>；<https://docs.aws.amazon.com/kms/latest/developerguide/kms-key-permissions.html> | 同上；在线文档 | 同上 |
| CloudTrail：管理事件、S3 数据事件与事件参考；S3 服务器访问日志格式 | Amazon Web Services | <https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html>；<https://docs.aws.amazon.com/AmazonS3/latest/userguide/LogFormat.html> | 同上；在线文档 | 同上 |
| Amazon CloudWatch：SQS 可用指标（`NumberOfMessagesReceived`、`ApproximateAgeOfOldestMessage` 等） | Amazon Web Services | <https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-monitoring-using-cloudwatch.html> | 同上；在线文档 | 同上 |
| boto3 1.34+ 与 botocore（AWS SDK for Python） | Amazon Web Services | <https://boto3.amazonaws.com/v1/documentation/api/latest/index.html>；<https://pypi.org/project/boto3/> | 基线 1.34+；实际验证版本以卡内 `pip` 解析为准；`--selftest` 不依赖 | Apache-2.0（PyPI 包页面与库内 `LICENSE` 以实际发行包为准） |
| Python 3.11+ 标准库文档（`hashlib`、`hmac`、`json`、`urllib.parse`、`pathlib`、`datetime`） | Python Software Foundation | <https://docs.python.org/3/library/> | 3.11+；写卡时按 3.11 语义核对 | PSF License |
| MITRE ATT&CK：T1567.002 Exfiltration to Cloud Storage；T1102.002 One-Way Communication；T1102.003 Bidirectional Communication | The MITRE Corporation | <https://attack.mitre.org/techniques/T1567/002/>；<https://attack.mitre.org/techniques/T1102/002/>；<https://attack.mitre.org/techniques/T1102/003/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可与证据状态

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 AWS 产品与 API 名称、boto3/botocore 名称、SQS/S3/KMS/CloudTrail 事件与指标名称、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；AWS 官方文档正文未并入本卡，不构成再授权。文中不包含真实 AWS 账号 ID、AccessKey、SecretAccessKey、SessionToken、KMS 密钥、真实桶/队列或公网地址；示例时间戳、任务 ID、对象内容与日志均为虚构或合成测试值。

证据状态为 **文档核对**：按 AWS 公开 API 语义、库内 AWS 文档来源说明、D02 约定与 Python 3.11 文档静态编写；未连接真实 AWS 测试账号、未启动本地模拟端点、未采集 CloudTrail/CloudWatch/访问日志实机事件，也未在编写环境执行 `--run`。`--selftest` 的预期结果由代码逻辑给出，读者在隔离环境执行后可按「预期行为与失败分支」与「校验：」核对。

取得日期：2026-12-23。





