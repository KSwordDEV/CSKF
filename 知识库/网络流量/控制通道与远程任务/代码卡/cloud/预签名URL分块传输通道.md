# 预签名 URL 分块上传/下载通道（R-C2X-127）

语言/运行时：Python 3.11+（单文件 `presigned_multipart_channel.py`；`--selftest` 仅用标准库内存桩，控制端 `--role control` 需 `boto3` 1.34+，客户端 `--role client` 需 `requests` 2.31+） ｜ 平台与架构：Linux/macOS/Windows（x86_64/arm64，纯 Python 跨平台；控制端默认只监听回环 `127.0.0.1:9443`） ｜ 依赖与版本：Python 3.11+ 标准库；`boto3` 1.34+ 与 `botocore`（AWS SDK for Python，Apache-2.0，控制端）、`requests` 2.31+（Apache-2.0，客户端）；`--selftest` 不导入二者 ｜ 前提与权限：仅已授权隔离靶场与 AWS 测试账号；控制端 IAM 只授 `<BUCKET>` 下 `<PREFIX>/*` 的 multipart 操作与 `GetObject`，以及 `<KMS_KEY_ID>` 的 `kms:Decrypt`、`kms:GenerateDataKey`；桶阻止公共访问、默认 SSE-KMS、生命周期 1 天中止未完成分片；客户端不持长期 AWS 凭据，只经 TLS 领取短期 bearer 能力（预签名 URL）；控制端使用自签测试证书并配置 `<TLS_CA>` ｜ 动作：控制端 `CreateMultipartUpload(ServerSideEncryption=aws:kms, SSEKMSKeyId, ChecksumAlgorithm=SHA256)` 得 `UploadId` → 逐片生成 `upload_part` 预签名 URL，经 HTTPS 最小控制清单下发 → 客户端按 `<CHUNK_BYTES>`（≥5 MiB，末片除外）PUT 并记录 `ETag` 与分片 SHA-256 → 控制端校验片哈希、片数与大小后 `CompleteMultipartUpload`，失败或超时 `AbortMultipartUpload` 并以 1 天生命周期兜底 → 控制端按片生成 `get_object` Range 预签名 URL（更短 TTL），客户端校验 `ContentRange`、分片长度与整体 SHA-256；单任务 ≤10000 片，清单 nonce 防重放 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<BUCKET>`、`<TASK_ID>`、`<PREFIX>`、`<KMS_KEY_ID>`、`<URL_TTL_SEC>`、`<CHUNK_BYTES>`、`<CONTROL_URL>`、`<CHANNEL_TOKEN>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-127 的完整单文件 Python 3.11+ 实现，源文件保存为 `presigned_multipart_channel.py`（UTF-8 无 BOM）。它在已授权隔离靶场中演示「控制端用 boto3 在测试云存储上编排分段上传与分片下载，客户端不持长期云凭据、只在内存使用预签名 URL 完成分块 PUT 与分片 GET」的完整通道，便于防守方在 CloudTrail、S3 服务器访问日志、VPC 流日志、代理与端点日志中逐项核对观测特征。

三种运行模式：

- `--role control`：控制端加载测试 AWS 配置（`boto3` 默认凭据链，仅测试账号），校验桶生命周期，启动 HTTPS 最小控制端点；在内存保存 `UploadId`、nonce 与分片计划，请求 S3 生成预签名 URL 并返回清单；收到客户端分片记录后校验哈希/片数/大小，成功调用 `CompleteMultipartUpload`，失败或超时调用 `AbortMultipartUpload`；按 Range 生成更短 TTL 的下载清单并在客户端确认后消费 nonce。
- `--role client --action upload --payload-file <路径>`：以 `requests` 经 HTTPS + Bearer `<CHANNEL_TOKEN>` 取上传清单，按 `<CHUNK_BYTES>` 分片直接向预签名 URL 发起 PUT（不跟随重定向、不发 Referer、不落盘 URL），校验响应 `ETag` 与 `x-amz-checksum-sha256` 后上报分片记录；任一步失败尽力调用 abort。
- `--role client --action download`：取下载清单，逐片带 `Range` 头 GET，校验 `206`、`Content-Range`、分片长度与整体 SHA-256 后确认；结果只在内存计算摘要，不写文件。

边界与安全约束：

- **默认只触达回环与隔离测试账号。** `<CONTROL_URL>` 默认 `https://127.0.0.1:9443`，`<BUCKET>`、`<PREFIX>`、`<TASK_ID>`、`<KMS_KEY_ID>` 默认为测试合成值；不写真实域名、公网 IP、真实账号 ID、真实 KMS 密钥或长期凭据。`<CHANNEL_TOKEN>` 只从环境变量或未入库临时配置注入，不提供命令行参数，日志只记长度。
- **清单与预签名 URL 只走 TLS。** 控制端点强制 `https://` 且 TLS 1.2+，客户端用 `<TLS_CA>` 校验控制端证书；控制端与客户端都拒绝 http 或含 userinfo 的地址。S3 预签名 URL 必须为 `https://` 且带 SigV4 查询参数，使用系统信任链校验（本地模拟端点须把测试 CA 导入信任库，不关闭校验）。
- **预签名 URL 只在内存使用。** 控制端只把 URL 放进本次响应清单，不写入 job 状态、不落盘、不写日志；客户端只在当前清单字典与单次请求变量中持有 URL，不输出、不写文件、不设置 `Referer`、不跟随 3xx 重定向，控制请求与 blob 请求使用分离的 `requests.Session`，避免把 Bearer 令牌带到 S3 或把签名 URL 带到控制端。
- **客户端不持长期 AWS 凭据。** 上传/下载都只使用控制端签发的短期预签名 URL；控制端 IAM 仅限 `<PREFIX>/*` 与指定 KMS 密钥，不授 `s3:*`、桶级管理、删除对象或任意前缀权限。客户端只持有 `<CHANNEL_TOKEN>`，用于取清单与上报记录。
- **失败必须中止或等待清理。** 上传清单带一次性 nonce 与 TTL；校验失败、完成失败或 TTL 到期立即调用 `AbortMultipartUpload`；桶生命周期 `AbortIncompleteMultipartUpload` 设为 1 天作为最后兜底（控制端启动时核对缺失即退出 3）。下载校验不符时不发送确认，清单随 TTL 过期。
- **证据状态为 `文档核对`。** 本文按 S3 multipart、预签名 URL、KMS 校验和、CloudTrail 数据事件与 D02 约定静态编写，并在本机运行纯标准库 `--selftest` 核对逻辑；未连接真实 AWS 测试账号、未上传/下载真实对象，不写成 `靶场实测`。

配置注入、JSON Lines 日志、退出码与短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)；写法按 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡：[S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md)（对象/SQS 轮询，不含预签名分块）、[云 SaaS 轮询通道](../channel/云SaaS轮询.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **`CreateMultipartUpload` 的固定参数。** 上传对象键固定为 `<PREFIX>/tasks/<TASK_ID>`，请求固定 `Bucket=<BUCKET>`、`Key=<PREFIX>/tasks/<TASK_ID>`、`ServerSideEncryption="aws:kms"`、`SSEKMSKeyId=<KMS_KEY_ID>`、`ChecksumAlgorithm="SHA256"`。只设桶默认加密不够：显式 `ServerSideEncryption` 与 `SSEKMSKeyId` 才保证对象按指定 KMS 密钥加密；`ChecksumAlgorithm=SHA256` 让后续分片响应带服务端校验和，配合客户端本地 SHA-256 做双向核对。缺少 `kms:GenerateDataKey`/`kms:Decrypt` 时表现为 403，而不是对象不存在。
2. **分片大小、片数与总大小。** `<CHUNK_BYTES>` 必须 ≥ 5 MiB（S3 非末片最小 5 MiB）且 ≤ 5 GiB；除最后一片外每片大小必须等于 `<CHUNK_BYTES>`，最后一片为剩余字节（1..`<CHUNK_BYTES>`）。单任务分片数 `ceil(total_bytes / chunk_bytes)` 不得超过 10000，总大小不超过 5 TiB。控制端在 `prepare_upload` 与 `validate` 两处分别按同一 `plan_parts` 计算，避免客户端少报、多报或改动分片大小绕过校验；`<CHUNK_BYTES>` 过小直接按 `E_ARG` 拒绝。
3. **预签名上传 URL 的生成与下发。** 对每片调用 `s3.generate_presigned_url("upload_part", Params={"Bucket": <BUCKET>, "Key": <PREFIX>/tasks/<TASK_ID>, "UploadId": upload_id, "PartNumber": n}, ExpiresIn=<URL_TTL_SEC>)`。URL 是短期 bearer 能力：不落盘、不进日志、不进错误消息；控制端只在本次清单响应中返回，job 状态不保存 URL；客户端不设置 `Referer`、不跟随重定向，避免 URL 查询串经 Referer/重定向泄漏给第三方。`<URL_TTL_SEC>` 范围 60–3600 秒，清单 nonce 复用同一 TTL。
4. **最小控制消息与 nonce 防重放。** 客户端先向 `<CONTROL_URL>/v1/upload/prepare` POST `{"v":1,"task_id":...,"total_bytes":N}`，控制端生成 32 位十六进制随机 nonce 并保存单次上传 job；客户端把所有分片 PUT 完后 POST `/v1/upload/complete` 上报 `upload_id`、nonce、总大小、总 SHA-256 与分片数组。nonce 在校验入口被消费一次：重放同一清单返回 `E_VERIFY`；nonce 不匹配不消费 job；TTL 过期由请求路径与后台回收线程调用 `AbortMultipartUpload` 并返回 `E_TIMEOUT`。
5. **客户端 PUT 与分片校验。** 客户端按清单顺序切分输入，逐片调用 PUT；响应必须为 `200`，取出 `ETag`（`"md5hex"`）与 `x-amz-checksum-sha256`（分片 SHA-256 的严格 Base64）。本地对分片计算的 SHA-256 必须与响应头解码结果一致，否则按 `E_VERIFY` 失败；任何缺失响应头、403 签名不匹配/过期、网络错误都停止后续分片并尽力调用 `/v1/upload/abort`。客户端上报字段为 `part_number`、`bytes`、`etag`、`sha256`（十六进制）、`checksum_sha256`（Base64）。
6. **控制端校验后再完成。** `complete_upload` 逐项校验：`upload_id` 与 job 一致、总大小一致、总 SHA-256 为 64 位小写十六进制、片数等于计划、片号从 1 连续递增、每片大小等于计划（非末片 ≥5 MiB）、`ETag` 为引号包裹的 32 位十六进制、分片 SHA-256 与 `checksum_sha256` Base64 解码一致；若 job 带期望分片摘要（测试向量或控制端已知内容）再做恒定时间比较。全部通过才调用 `complete_multipart_upload` 并把每片 `ChecksumSHA256` 带入 `MultipartUpload.Parts`；任一校验失败、complete 抛错或超时都调用 `abort_multipart_upload`。
7. **生命周期 1 天兜底。** 控制端启动时调用 `get_bucket_lifecycle_configuration` 核对存在 Enabled 且 `AbortIncompleteMultipartUpload.DaysAfterInitiation == 1` 的规则，缺失按 `E_VERIFY` 退出 3。该规则用于兜底进程崩溃、网络中断或 abort 自身失败后遗留的未完成分片；应用层 TTL（`<URL_TTL_SEC>`）通常远短于 1 天，正常失败应已被 `AbortMultipartUpload` 清理。
8. **结果下载使用更短 TTL 的 Range 预签名 URL。** 下载对象键为 `<PREFIX>/results/<TASK_ID>`；控制端先 `HeadObject` 取 `ContentLength` 与 `Metadata["sha256"]`（缺失或非 64 位十六进制则拒绝签发），按同一 `plan_parts` 计算区间，逐片 `generate_presigned_url("get_object", Params={"Bucket":..., "Key":..., "Range":"bytes=start-end"}, ExpiresIn=download_ttl)`。`download_ttl = max(30, min(300, url_ttl_sec // 2))`，始终短于上传 TTL；清单含 nonce、总大小、总 SHA-256、每片 `start`/`end`/`range_header`/`url`。客户端校验状态 `206`、`Content-Range` 精确等于 `bytes start-end/total`、响应长度等于分片大小、无内容编码，流式更新整体 SHA-256，全部匹配后才 `POST /v1/download/ack` 消费 nonce；不符时不确认。
9. **控制端 HTTPS 与鉴权细节。** 控制端使用 `ThreadingHTTPServer` + `ssl.SSLContext(PROTOCOL_TLS_SERVER)`（最低 TLS 1.2）加载 `<TLS_CERT>`/`<TLS_KEY>`；请求须带 `Authorization: Bearer <CHANNEL_TOKEN>`，用 `hmac.compare_digest` 比较；POST 仅接受 `Content-Type: application/json`、`Content-Length` 1..32 MiB、UTF-8 无 BOM、严格 JSON（拒绝重复键、`NaN/Infinity`）。错误响应统一 `{"rc":0-4,"err":"E_*","data":"..."}`，HTTP 状态按 D02 映射；默认访问日志关闭，程序日志只记路径（不含查询串）、方法、状态与结果。
10. **S3 错误与退出码归类。** `NoSuchKey`/`NoSuchBucket`/`NoSuchUpload`/404 归 `E_NOT_FOUND`（退出 1）；403 `AccessDenied` 归 `E_PERM`（4）；令牌/签名错误归 `E_AUTH`（4）；`SlowDown`/`Throttling`/429 归 `E_RATE_LIMIT`（2）；`InvalidPart`/`InvalidPartOrder`/`EntityTooSmall`/`BadDigest` 归 `E_VERIFY`（3）；5xx 与网络错误归 `E_INTERNAL`/`E_NET`（2）。客户端对 S3 403 区分 `SignatureDoesNotMatch`（`E_VERIFY`，3）与过期/拒绝（`E_AUTH`，4）；控制端本地异常与响应解析失败分别走 `E_INTERNAL` 与 `E_JSON`/`E_VERIFY`。
11. **常见易错点。** ① 把预签名 URL 写进日志、`Referer`、错误消息或临时文件；② 让客户端复用同一 `requests.Session` 发控制端与 S3 请求导致 Bearer 令牌外带；③ 客户端跟随 3xx 重定向把签名 URL 带到其他主机；④ 上传前后二次读取文件长度变化未检测；⑤ 只用 `Content-Length` 判断分片完整而不校验 `Content-Range`；⑥ 未在启动时核对桶生命周期间接规则；⑦ 下载 TTL 等于或长于上传 TTL；⑧ 同一 nonce 在校验失败后仍可重放；⑨ 把 `<CHANNEL_TOKEN>` 传给子进程命令行或在配置示例中填真实值。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<BUCKET>`、`<TASK_ID>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 来自 D02 第 2 节；`<PREFIX>`、`<KMS_KEY_ID>`、`<URL_TTL_SEC>`、`<CHUNK_BYTES>`、`<CONTROL_URL>`、`<CHANNEL_TOKEN>` 为本卡通道占位符，按 D02 第 2.1 节同样四层优先级与 JSON 小写下划线字段名在卡内声明（D02/D18 总表由维护者登记合并，本卡不改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；默认路径不存在跳过 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志阈值；低于阈值的分片 DEBUG 日志不写 |
| `<BUCKET>` | string，默认 `cskf-lab-bucket`；3–63 位小写字母/数字/点/连字符，非 IP、无 `..` | `bucket` | `CSKF_BUCKET` | `--bucket` | 测试 S3 私有桶；阻止公共访问、默认 SSE-KMS、生命周期 1 天中止未完成分片 |
| `<TASK_ID>` | string，默认 `0f1e2d3c4b5a6978`；16 位小写十六进制 | `task_id` | `CSKF_TASK_ID` | `--task-id` | 单任务标识；上传键 `<PREFIX>/tasks/<TASK_ID>`、下载键 `<PREFIX>/results/<TASK_ID>`，控制端只接受配置中的任务 |
| `<PREFIX>` | string，默认 `cskf-lab`；1–128 字符，段 `[A-Za-z0-9._-]`，禁 `..` 与 `//` | `prefix` | `CSKF_PREFIX` | `--prefix` | 对象前缀；IAM 权限与生命周期规则限定在 `<PREFIX>/*` |
| `<KMS_KEY_ID>` | string，默认 `alias/cskf-lab-objects`；`alias/...`、密钥 UUID 或测试 KMS ARN | `kms_key_id` | `CSKF_KMS_KEY_ID` | `--kms-key-id` | `CreateMultipartUpload` 的 `SSEKMSKeyId`；控制端 IAM 仅授该密钥 `kms:Decrypt`、`kms:GenerateDataKey` |
| `<URL_TTL_SEC>` | uint32，默认 `900`，范围 60–3600 | `url_ttl_sec` | `CSKF_URL_TTL_SEC` | `--url-ttl-sec` | 上传预签名 URL 与清单 nonce 的 TTL；下载 TTL 取 `max(30, min(300, url_ttl_sec // 2))`，恒更短 |
| `<CHUNK_BYTES>` | uint32，默认 `5242880`；范围 5 MiB–5 GiB | `chunk_bytes` | `CSKF_CHUNK_BYTES` | `--chunk-bytes` | 分片大小；除末片外须等于该值且 ≥5 MiB，单任务分片数 ≤10000、总大小 ≤5 TiB |
| `<CONTROL_URL>` | url，默认 `https://127.0.0.1:9443`；仅 `https://`、无 userinfo/query/fragment | `control_url` | `CSKF_CONTROL_URL` | `--control-url` | 控制端 HTTPS 基地址；控制端按其中主机与端口监听，客户端拼接 `/v1/*`；默认回环，不写真实公网地址 |
| `<CHANNEL_TOKEN>` | secret，必填；16–256 位 `[A-Za-z0-9._~-]`；示例留空由环境变量注入 | `channel_token` | `CSKF_CHANNEL_TOKEN` | 不提供 | 控制端 Bearer 鉴权令牌（`openssl rand -hex 16` 生成 32 位测试值）；不入日志、不入命令行、不入库；结束轮换 |
| `<TLS_CA>` | path，默认 `./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | `--tls-ca` | 客户端校验控制端 HTTPS 证书的测试根 CA；文件不存在或不可信退出 3 |
| `<TLS_CERT>` | path，默认 `./certs/server.crt` | `tls_cert` | `CSKF_TLS_CERT` | `--tls-cert` | 控制端自签测试服务端证书（PEM）；不提交含真实域名的证书 |
| `<TLS_KEY>` | path，默认 `./certs/server.key` | `tls_key` | `CSKF_TLS_KEY` | `--tls-key` | 控制端测试私钥路径；仅权限可控时使用，不写日志、不入库 |

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」。类型与错误归类：未知参数、缺值、命令行数值语法/范围错、格式/范围/枚举/URL/路径非法、必填令牌缺失、显式配置文件不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符或环境变量数值解析失败退出 3（`E_VERIFY`）；配置文件读取被拒退出 4（`E_PERM`）；未知 JSON 字段忽略并在 `config.loaded` 前记一次 `WARN` 数量，不打印键名或值。

隔离靶场 `cskf.json` 示例（合法 JSON，合成测试值；令牌留空由环境变量注入）：

```json
{
  "bucket": "cskf-lab-bucket",
  "prefix": "cskf-lab",
  "task_id": "0f1e2d3c4b5a6978",
  "kms_key_id": "alias/cskf-lab-objects",
  "url_ttl_sec": 900,
  "chunk_bytes": 5242880,
  "control_url": "https://127.0.0.1:9443",
  "channel_token": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`channel_token` 通过 `CSKF_CHANNEL_TOKEN` 或未入库临时配置注入，示例留空；测试结束删除配置、证书私钥、结果对象与桶内测试数据，不提交入库；可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生 S3 或控制端点 API 调用；若误把令牌写入配置文件，磁盘审计、备份或云同步代理可能记录之，故示例与仓库中只留空串，日志只打印 `channel_token_len`。

控制消息格式（最小 JSON 约定，均为内存对象、经 HTTPS 传输、不包含真实凭据）：

- 上传申请 `POST /v1/upload/prepare`：`{"v":1,"task_id":"0f1e2d3c4b5a6978","total_bytes":5243904}`；响应 `phase="upload"` 的清单，含 `upload_id`、`nonce`、`chunk_bytes`、`part_count`、`expires_at`（UTC 秒）与每片 `part_number`/`size`/`url`。
- 上传完成 `POST /v1/upload/complete`：`{"v":1,"task_id":"...","nonce":"<32 hex>","upload_id":"...","total_bytes":5243904,"total_sha256":"<64 hex>","parts":[{"part_number":1,"bytes":5242880,"etag":"\"<32 hex>\"","sha256":"<64 hex>","checksum_sha256":"<base64>"}]}`；成功返回 `{"rc":0,"err":"E_OK","task_id":"...","bytes":5243904,"etag":"...","checksum_sha256":"..."}`。
- 下载申请 `GET /v1/download/prepare?task_id=<TASK_ID>`：响应 `phase="download"` 清单，含 `total_bytes`、`total_sha256`、`nonce`、`expires_at`（更短 TTL）与每片 `start`/`end`/`bytes`/`range_header`/`url`；确认 `POST /v1/download/ack`：`{"v":1,"task_id":"...","nonce":"<32 hex>","total_sha256":"<64 hex>","bytes_read":5243904}`。
- 错误信封统一为 `{"rc":0-4,"err":"E_*","data":"单行说明 ≤256 字符"}`，不含令牌、预签名 URL 或对象正文。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `presignmp`）、`event`、`session_id`（固定 `""`）、`task_id`（16 位小写十六进制或 `""`）、`rc`（0–4 分类值）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`、`bytes`、`duration_ms`；单行不超过 4 KiB。事件名：`config.loaded`、`config.unknown`、`control.listen`、`control.stop`、`lifecycle.checked`、`manifest.upload`、`manifest.download`、`upload.completed`、`upload.aborted`、`upload.abort_failed`、`upload.expired`、`download.ack`、`download.expired`、`download.discarded`、`nonce.rejected`、`report.invalid`、`request.rejected`、`request.failed`、`reaper.failed`、`control.request`、`client.upload.started`、`client.upload.part`、`client.upload.done`、`client.download.started`、`client.download.part`、`client.download.verified`、`client.download.verify_failed`、`stop`、`fatal`。

一条虚构的成功流程日志示例（时间戳、摘要与 ETag 为示意值，不是实测输出；不含任何预签名 URL、签名参数、令牌或对象正文）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"presignmp","event":"config.loaded","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"role=control action=serve bucket=cskf-lab-bucket prefix=cskf-lab task_id=0f1e2d3c4b5a6978 kms_key_id=alias/cskf-lab-objects url_ttl_sec=900 download_ttl_sec=300 chunk_bytes=5242880 control_url=https://127.0.0.1:9443 log_level=INFO channel_token_len=32"}
{"ts":"2026-12-23T08:00:00.220Z","level":"INFO","component":"presignmp","event":"lifecycle.checked","session_id":"","task_id":"","rc":0,"msg":"bucket lifecycle abort rule verified (1 day)"}
{"ts":"2026-12-23T08:00:00.300Z","level":"INFO","component":"presignmp","event":"control.listen","session_id":"","task_id":"","rc":0,"msg":"control endpoint listening on 127.0.0.1:9443"}
{"ts":"2026-12-23T08:00:01.000Z","level":"INFO","component":"presignmp","event":"manifest.upload","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"upload manifest issued: parts=2 chunk_bytes=5242880","bytes":5243904}
{"ts":"2026-12-23T08:00:01.450Z","level":"INFO","component":"presignmp","event":"upload.completed","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"multipart upload completed after checksum verification","bytes":5243904}
{"ts":"2026-12-23T08:00:02.100Z","level":"INFO","component":"presignmp","event":"manifest.download","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"download manifest issued: parts=2 ttl_sec=300","bytes":5243904}
{"ts":"2026-12-23T08:00:02.600Z","level":"INFO","component":"presignmp","event":"client.download.verified","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"download verified: bytes=5243904 sha256_prefix=9f2c1a7b","bytes":5243904,"duration_ms":480}
{"ts":"2026-12-23T08:00:02.610Z","level":"INFO","component":"presignmp","event":"download.ack","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"download manifest acknowledged","bytes":5243904}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写临时文件或用完删除，不提交入库；每行一个完整对象，可用 `jq -c .` 逐行校验。
检测/噪声：这是进程自产日志，不是 AWS 侧遥测；行内不含 `<CHANNEL_TOKEN>`、`Authorization`、预签名 URL 查询串、`X-Amz-Signature`、临时密钥或对象正文。没有应用日志不代表未发生行为：CloudTrail 数据事件、S3 服务器访问日志、VPC 流日志与 TLS 代理日志仍会记录 S3 请求。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；控制端正常中断退出并清理活动 job；上传清单签发、完成或客户端下载并确认成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--role`/`--action`/`--payload-file` 组合非法；数值越界（TTL、分片大小、总大小/片数超限）；桶/前缀/任务 ID/KMS/URL/令牌/路径格式不符；必填令牌缺失；显式 `--config` 不存在；控制端 S3 返回 `NoSuchBucket`/`NoSuchKey`/`NoSuchUpload`/404 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 控制端或 S3 连接失败/重置（`E_NET`）；客户端请求超时或清单 TTL 过期（`E_TIMEOUT`）；`SlowDown`/`Throttling`/429（`E_RATE_LIMIT`）；5xx、响应解析外的内部错误、reaper/后台失败、`complete_multipart_upload` 服务端错误（`E_INTERNAL`）；控制端绑定端口失败（`E_NET`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` / `E_TYPE` / `E_FRAME` | 配置/控制请求 JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象（`E_JSON`）；环境变量数值或 JSON 字段类型不符（`E_VERIFY`）；`v != 1`（`E_VERSION`）；`Content-Type` 非 JSON（`E_TYPE`）；请求体或响应超过上限/缺 `Content-Length`/截断（`E_FRAME`）；分片哈希、ETag、checksum Base64、片数大小、`Content-Range`、整体 SHA-256、TLS 证书/预签名 URL 校验、生命周期规则缺失（`E_VERIFY`）；缺少 `boto3`/`requests` 依赖（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 控制端/S3 返回 `AccessDenied`/403（`E_PERM`）；Bearer 令牌缺失/错误、S3 凭据过期/签名不匹配、客户端预签名 URL 过期或被拒、TLS 证书/密钥/配置/载荷读取被拒（`E_PERM` 或 `E_AUTH`）；控制端绑定 1024 以下端口被拒（`E_PERM`） |

构建：`python3 -m py_compile presigned_multipart_channel.py`（Python 3.11+；检查 16 段拼合后的语法，不要求安装 `boto3`/`requests`；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile`）。

校验：`python3 -B presigned_multipart_channel.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 `boto3`/`requests`、不打开套接字、不读写磁盘、不需要 AWS 凭据；用内存 `FakeS3` 验证四层配置合并、严格 JSON、分块计划、上传清单/校验/完成/中止/过期、预签名 TTL 与 Range 区间、下载清单/确认/防重放、日志脱敏；预期 `stdout` 输出 `self-check ok`、退出码 0，证据状态保持 `文档核对`）。

## 代码单元

源码按职责分为 16 段，文件名 `presigned_multipart_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/16 段」的 `#` 注释亦可直接运行）即得完整单文件程序；所有段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与错误类型

本段给出模块说明、延迟依赖的导入策略、D02 退出码与短码、S3 multipart/对象/控制消息常量、四层默认值、格式正则、`CardError`/`VerifyError` 与 HTTP 状态映射。顶层不导入 `boto3` 或 `requests`，保证离线 `--selftest` 只靠标准库即可运行；`HTTP_STATUS` 按 D02 第 5.2 节把错误短码映射到 HTTP 状态码。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# presigned_multipart_channel.py 第 1/16 段：文件头、导入、常量、默认值与错误类型
"""预签名 URL 分块上传/下载通道（R-C2X-127，仅授权隔离靶场教学）。

控制端（--role control）用 boto3 在测试 S3 桶创建/完成/中止 multipart upload，
并在内存生成 upload_part / get_object(Range) 预签名 URL，经 HTTPS 最小控制清单交给客户端；
客户端（--role client）不持长期 AWS 凭据，仅在内存使用预签名 URL，直接 PUT/GET 分块并上报校验值。
--selftest 只用 Python 标准库内存桩校验逻辑，不导入 boto3/requests、不联网、不读写磁盘。
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import ssl
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping, Optional

# D02 第 5.1 节退出码分类：0 成功、1 参数、2 网络/远端、3 校验、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 日志组件名固定；级别名到阈值映射与运行期阈值，默认 INFO。
COMPONENT = "presignmp"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_LEVEL_THRESHOLD = 1
# --selftest 时重定向到 io.StringIO 捕获日志；正常运行时为 None，写 stderr。
LOG_STREAM: Optional[Any] = None

# S3 multipart 约束：除末片外每片 >= 5 MiB，单片 <= 5 GiB，单次上传 <= 10000 片。
MIN_PART_BYTES = 5 * 1024 * 1024
MAX_PART_BYTES = 5 * 1024 * 1024 * 1024
MAX_PARTS = 10000
# 对象总大小上限 5 TiB（S3 单对象上限），用于在计划阶段拒绝明显越界输入。
MAX_OBJECT_BYTES = 5 * 1024 * 1024 * 1024 * 1024
# 配置、控制消息与 HTTP 响应体上限，防止异常输入耗尽内存。
MAX_CONFIG_BYTES = 1024 * 1024
MAX_CONTROL_BODY = 32 * 1024 * 1024
MAX_HTTP_RESPONSE = 32 * 1024 * 1024
# 预签名 URL 长度上限；仅作格式检查，不写入日志。
MAX_URL_CHARS = 8192

# 第 4 层默认值：全部为回环或测试账号合成值，不含真实地址、账号、密钥与令牌。
DEFAULT_BUCKET = "cskf-lab-bucket"
DEFAULT_PREFIX = "cskf-lab"
DEFAULT_TASK_ID = "0f1e2d3c4b5a6978"
DEFAULT_KMS_KEY_ID = "alias/cskf-lab-objects"
DEFAULT_URL_TTL_SEC = 900
DEFAULT_CHUNK_BYTES = MIN_PART_BYTES
DEFAULT_CONTROL_URL = "https://127.0.0.1:9443"
DEFAULT_CONFIG_FILE = "./cskf.json"
DEFAULT_TLS_CA = "./certs/ca.crt"
DEFAULT_TLS_CERT = "./certs/server.crt"
DEFAULT_TLS_KEY = "./certs/server.key"

# 格式校验正则：桶名、对象前缀、任务 ID、KMS 标识、通道令牌、nonce、ETag 与 SHA-256。
BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
PREFIX_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
KMS_KEY_RE = re.compile(
    r"^(?:alias/[A-Za-z0-9/_-]{1,128}"
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|arn:aws[a-z-]*:kms:[a-z0-9-]+:\d{12}:key/[0-9a-f-]+)$"
)
TOKEN_RE = re.compile(r"^[A-Za-z0-9._~-]{16,256}$")
NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
ETAG_RE = re.compile(r'^"[0-9A-Fa-f]{32}"$')
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
IPV4_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")
CONTROL_PATH_RE = re.compile(r"^(?:/[A-Za-z0-9._~-]+)*$")


class CardError(Exception):
    """受控错误：code 为 D02 退出码分类，short 为 E_* 短码，detail 为不含令牌/URL 的单行说明。"""

    # 保存退出码、短码与已压成单行的说明；异常链只在内部使用，不输出到日志。
    def __init__(self, code: int, short: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


class VerifyError(CardError):
    """校验失败固定映射退出码 3 与短码 E_VERIFY。"""

    # 统一按 D02 校验失败分类构造，避免各校验点手写错误的退出码。
    def __init__(self, detail: str):
        super().__init__(EXIT_VERIFY, "E_VERIFY", detail)


# HTTP 状态码映射按 D02 第 5.2 节；控制端错误响应使用同一 error 信封。
HTTP_STATUS = {
    "E_OK": 200, "E_ARG": 400, "E_VERIFY": 400, "E_JSON": 400, "E_VERSION": 400,
    "E_TYPE": 400, "E_PERM": 401, "E_AUTH": 401, "E_NOT_FOUND": 404,
    "E_FRAG": 409, "E_TIMEOUT": 409, "E_FRAME": 413, "E_RATE_LIMIT": 429,
    "E_INTERNAL": 503,
}
```
条件：见卡头前提；本段只需 Python 3.11+ 标准库，在离线自检与三种运行模式下均可导入；源码不写真实地址、令牌、密钥与云凭据。
检测/噪声：无独立运行行为，仅常量、正则与异常类型定义；不产生文件、网络、云 API 或日志事件。

### 2. JSON Lines 日志与单行文本清洗

本段实现 D02 第 4 节日志：`utc_now_rfc3339` 生成带毫秒与 `Z` 的 UTC 时间戳，`clean_text` 压掉换行与控制字符并限长，`set_log_level` 校验阈值，`emit_log` 输出固定字段与可选字段的单行 JSON。函数只接收安全摘要字段，不接收预签名 URL 或令牌，因而从接口层避免敏感值进入日志。

```python
# presigned_multipart_channel.py 第 2/16 段：JSON Lines 日志与单行文本清洗
def utc_now_rfc3339() -> str:
    """返回带毫秒与 Z 的 RFC 3339 UTC 时间戳，供 JSON Lines 日志 ts 字段使用。"""
    # 取当前 UTC 时间并单独拼出三位毫秒，避免平台时间格式差异。
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def clean_text(value: Any, limit: int = 256) -> str:
    """把任意文本压成单行并限制字符数；去掉换行与控制字符，防止日志被拆行。"""
    # None 转为空串；其余值转字符串后按空白折叠为单行。
    text = "" if value is None else str(value)
    text = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    # 截断到上限，避免单条日志超过 4 KiB 或泄漏过长错误文本。
    return text[:limit]


def set_log_level(level_name: str) -> None:
    """校验并设置全局日志阈值；未知级别抛 E_ARG，供合并配置与自检复用。"""
    # 枚举只允许 D02 的四个级别，非法值按参数错误退出 1。
    if level_name not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    # 更新模块级阈值，后续 emit_log 按此过滤。
    global LOG_LEVEL_THRESHOLD
    LOG_LEVEL_THRESHOLD = LEVEL_NUM[level_name]


def emit_log(level: str, event: str, rc: int, msg: str, *, task_id: str = "",
             err: Optional[str] = None, remote_addr: Optional[str] = None,
             bytes_count: Optional[int] = None, duration_ms: Optional[int] = None) -> None:
    """按 D02 第 4 节输出单行 JSON Lines；接口不接收预签名 URL、令牌或对象正文。"""
    # 低于阈值的事件直接丢弃，避免 DEBUG 分片日志在常态运行中刷屏。
    if LEVEL_NUM.get(level, 1) < LOG_LEVEL_THRESHOLD:
        return
    # task_id 只接受 16 位小写十六进制；无任务上下文的日志写空串。
    safe_task = task_id if isinstance(task_id, str) and TASK_ID_RE.fullmatch(task_id) else ""
    # 先组装固定字段，session_id 固定空串（无会话模型），rc 为 0–4 分类值。
    record: dict[str, Any] = {
        "ts": utc_now_rfc3339(), "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": safe_task, "rc": int(rc), "msg": clean_text(msg),
    }
    # 可选字段只在提供时出现，不写 null 占位。
    if err:
        record["err"] = clean_text(err)
    if remote_addr:
        record["remote_addr"] = clean_text(remote_addr, 64)
    if bytes_count is not None and bytes_count >= 0:
        record["bytes"] = int(bytes_count)
    if duration_ms is not None and duration_ms >= 0:
        record["duration_ms"] = int(duration_ms)
    # 紧凑序列化保证每行一个完整 JSON 对象，UTF-8 中文不转义。
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    # 单条日志不超过 4 KiB；超长时只截短 msg 后重序列化，不写半截 JSON。
    if len(line.encode("utf-8")) > 4096:
        record["msg"] = clean_text(record["msg"], 128)
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    # 默认写 stderr，自检时写内存流；每次 flush 便于重定向后及时落行。
    stream = LOG_STREAM if LOG_STREAM is not None else sys.stderr
    stream.write(line + "\n")
    stream.flush()
```
条件：见卡头前提；本段要求 `stderr` 或自检内存流可写；`emit_log` 写失败只影响日志，不改变业务退出码；调用方不得把 URL 或令牌放入任何参数。
检测/噪声：无独立系统行为，随主流程（配置加载、控制端点请求、客户端 PUT/GET、回收线程）触发；日志为进程自产 JSON Lines，不产生网络或云 API 事件。

### 3. 严格 JSON 解析、配置数据类与配置文件读取

本段提供 RFC 8259 严格解析用的重复键钩子、`NaN/Infinity` 拒绝、UTF-8/BOM 检查，`Config` 数据类，以及把配置文件限制在 1 MiB 内读取并按错误类型归类的 `load_config_file`。解析或格式错误抛 `E_JSON`（退出 3）；显式配置不存在抛 `E_ARG`（1）；访问被拒抛 `E_PERM`（4）。

```python
# presigned_multipart_channel.py 第 3/16 段：严格 JSON 解析、配置数据类与配置文件读取
class _DuplicateKey(ValueError):
    """内部标记：object_pairs_hook 发现重复键时抛出，由 strict_json_loads 转 E_JSON。"""


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """把 JSON 对象键值对装配为 dict，并在发现同一层重复键时拒绝。"""
    # 逐对写入新 dict；重复键直接抛内部异常，阻止“后者覆盖前者”的歧义。
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise _DuplicateKey(key)
        obj[key] = value
    return obj


def _reject_constant(value: str) -> Any:
    """拒绝 JSON 标准之外的 NaN/Infinity/-Infinity 常量。"""
    # 抛 ValueError 由上层统一归为 E_JSON，不回显原始内容。
    raise ValueError(f"invalid constant {value}")


def strict_json_loads(text: str) -> Any:
    """严格解析 UTF-8 JSON 文本：拒绝 BOM、空文本、重复键与非法常量。"""
    # 调用方须先完成 UTF-8 解码；此处再次拒绝 BOM 与空白文本。
    if not isinstance(text, str) or text.startswith("\ufeff"):
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON must be UTF-8 without BOM")
    if not text.strip():
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON body is empty")
    # object_pairs_hook 检测重复键，parse_constant 拒绝 NaN/Infinity。
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_pairs,
                          parse_constant=_reject_constant)
    except _DuplicateKey as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON contains duplicate keys") from exc
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        # 不回显解析位置附近内容，避免把配置/请求中的令牌或 URL 带进错误文本。
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON syntax is invalid") from exc


@dataclass
class Config:
    """合并后的运行配置；role/action 来自命令行，其余字段按四层优先级合并。"""
    # 配置字段默认值均为隔离靶场合成值；channel_token 默认空串，合并后必须由环境或配置提供。
    bucket: str = DEFAULT_BUCKET
    prefix: str = DEFAULT_PREFIX
    task_id: str = DEFAULT_TASK_ID
    kms_key_id: str = DEFAULT_KMS_KEY_ID
    url_ttl_sec: int = DEFAULT_URL_TTL_SEC
    chunk_bytes: int = DEFAULT_CHUNK_BYTES
    control_url: str = DEFAULT_CONTROL_URL
    channel_token: str = ""
    tls_ca: str = DEFAULT_TLS_CA
    tls_cert: str = DEFAULT_TLS_CERT
    tls_key: str = DEFAULT_TLS_KEY
    log_level: str = "INFO"
    # 运行时模式与文件路径不属于 JSON 配置字段，由命令行与入口解析填充。
    role: str = ""
    action: str = ""
    config_file: str = DEFAULT_CONFIG_FILE


# 字符串字段元数据：(环境变量, 默认值, 命令行参数名)；命令行/环境变量均按字符串合并。
STR_FIELDS: dict[str, tuple[str, str, str]] = {
    "bucket": ("CSKF_BUCKET", DEFAULT_BUCKET, "--bucket"),
    "prefix": ("CSKF_PREFIX", DEFAULT_PREFIX, "--prefix"),
    "task_id": ("CSKF_TASK_ID", DEFAULT_TASK_ID, "--task-id"),
    "kms_key_id": ("CSKF_KMS_KEY_ID", DEFAULT_KMS_KEY_ID, "--kms-key-id"),
    "control_url": ("CSKF_CONTROL_URL", DEFAULT_CONTROL_URL, "--control-url"),
    "tls_ca": ("CSKF_TLS_CA", DEFAULT_TLS_CA, "--tls-ca"),
    "tls_cert": ("CSKF_TLS_CERT", DEFAULT_TLS_CERT, "--tls-cert"),
    "tls_key": ("CSKF_TLS_KEY", DEFAULT_TLS_KEY, "--tls-key"),
    "log_level": ("CSKF_LOG_LEVEL", "INFO", "--log-level"),
}
# 整数字段元数据；文本来源（CLI/环境变量）按十进制无符号解析，JSON 必须是整数。
INT_FIELDS: dict[str, tuple[str, int, str]] = {
    "url_ttl_sec": ("CSKF_URL_TTL_SEC", DEFAULT_URL_TTL_SEC, "--url-ttl-sec"),
    "chunk_bytes": ("CSKF_CHUNK_BYTES", DEFAULT_CHUNK_BYTES, "--chunk-bytes"),
}


def validate_local_path(path: Any, name: str) -> str:
    """校验本地路径：非空、≤260 字符、无 NUL 与换行；只做格式检查不访问文件。"""
    # 路径以字符串传入，拒绝控制字符与超长值，避免命令行/配置被注入异常路径。
    if not isinstance(path, str) or not path or len(path) > 260 or "\x00" in path or "\n" in path or "\r" in path:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} is not a valid local path")
    return path


def load_config_file(path: str, explicit: bool) -> Optional[dict[str, Any]]:
    """读取 JSON 配置文件并返回顶层对象；默认路径不存在返回 None，显式不存在抛 E_ARG。"""
    # 先做路径格式检查，再以二进制读取并由文件大小上限约束内存占用。
    validate_local_path(path, "config path")
    try:
        with open(path, "rb") as handle:
            # 多读 1 字节以区分“恰好 1 MiB”与“超过 1 MiB”。
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        # 未显式指定时默认配置缺失可跳过；显式 --config/CSKF_CONFIG 缺失按参数错误。
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found") from exc
        return None
    except PermissionError as exc:
        # 配置文件存在但无权读取归权限问题，退出 4。
        raise CardError(EXIT_PERM, "E_PERM", "config file permission denied") from exc
    except OSError as exc:
        # 目录、坏路径等其他 I/O 失败按参数错误处理，不输出原始路径细节。
        raise CardError(EXIT_ARG, "E_ARG", "config file cannot be read") from exc
    # 配置大小、BOM、UTF-8 与严格 JSON 依次校验，全部失败归 E_JSON。
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config file must not contain UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is not valid UTF-8") from exc
    parsed = strict_json_loads(text)
    # 配置文件顶层必须是对象，否则无法按字段合并。
    if not isinstance(parsed, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON top-level must be object")
    return parsed
```
条件：见卡头前提；本段另需配置文件路径 ≤260 字符且按二进制可读；`strict_json_loads` 输入须为已解码 UTF-8 文本，大小上限由调用方（配置 1 MiB、控制请求 32 MiB）控制。
检测/噪声：读取配置文件只产生本地文件读取事件，不触达 S3 或控制端口；JSON 解析失败只记 `fatal`/`request.rejected`，不写令牌、URL 或配置全文。

### 4. 四层配置合并、格式校验与下载 TTL

本段实现「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并：`build_config` 决定配置路径并读取文件，`build_config_from_parts` 按来源区分错误归类（命令行/范围错误 `E_ARG` 退出 1，环境变量或 JSON 字段类型错误 `E_VERIFY` 退出 3），`validate_config` 校验桶名、前缀、任务 ID、KMS 标识、URL、令牌、TLS 路径与日志级别，`download_ttl_sec` 计算恒短于上传 TTL 的下载有效期。

```python
# presigned_multipart_channel.py 第 4/16 段：四层配置合并、格式校验与下载 TTL
def parse_uint_text(raw: Any, field_name: str, source: str) -> int:
    """把文本来源的十进制无符号整数解析为 uint32；命令行错误归 E_ARG，环境变量错误归 E_VERIFY。"""
    # 仅接受纯数字（无正负号、空格或小数），长度上限 12 防止巨大字符串拖慢解析。
    code, short = (EXIT_ARG, "E_ARG") if source == "cli" else (EXIT_VERIFY, "E_VERIFY")
    if not isinstance(raw, str) or not raw or not raw.isdigit() or len(raw) > 12:
        raise CardError(code, short, f"{field_name} must be unsigned decimal integer")
    # 再拒绝超过 uint32 的值，避免 JSON 类型校验不一致。
    value = int(raw, 10)
    if value > 0xFFFFFFFF:
        raise CardError(code, short, f"{field_name} exceeds uint32 range")
    return value


def validate_control_url(url: str) -> str:
    """校验 `<CONTROL_URL>` 为 https 基地址：无 userinfo/query/fragment，限 512 字符，返回去尾斜杠规范值。"""
    # 拒绝控制字符、空白与超长 URL，避免请求行注入与异常日志长度。
    if not isinstance(url, str) or not url or len(url) > 512 or any(ch.isspace() or ord(ch) < 0x20 for ch in url):
        raise CardError(EXIT_ARG, "E_ARG", "control_url format invalid")
    # urlsplit 对非法端口会抛 ValueError，统一按参数格式错误处理。
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise CardError(EXIT_ARG, "E_ARG", "control_url format invalid") from exc
    # 仅允许 https，禁止 userinfo（user:pass@）与缺失主机名。
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise CardError(EXIT_ARG, "E_ARG", "control_url must be https without userinfo")
    # 控制基地址不允许查询串或片段，避免把 token/参数混入控制 URL。
    if parts.query or parts.fragment:
        raise CardError(EXIT_ARG, "E_ARG", "control_url must not contain query or fragment")
    # 端口可为空（默认 443）但若显式给出必须在 1–65535。
    if port is not None and not (1 <= port <= 65535):
        raise CardError(EXIT_ARG, "E_ARG", "control_url port invalid")
    # 路径允许为空或仅由安全字符合成的段；去掉末尾斜杠后再拼接 /v1/*。
    path = parts.path or ""
    if path in ("", "/"):
        path = ""
    elif not CONTROL_PATH_RE.fullmatch(path.rstrip("/")):
        raise CardError(EXIT_ARG, "E_ARG", "control_url path invalid")
    return f"https://{parts.netloc}{path.rstrip('/')}"


def validate_config(cfg: Config) -> None:
    """校验合并后的配置字段；格式/范围错误统一 E_ARG，令牌缺失也按必填项失败。"""
    # 桶名 3–63 位小写，禁止 IP 形式与连续点，与 D02 云资源命名约束一致。
    if not BUCKET_RE.fullmatch(cfg.bucket) or ".." in cfg.bucket or IPV4_RE.fullmatch(cfg.bucket):
        raise CardError(EXIT_ARG, "E_ARG", "bucket format invalid")
    # 前缀禁止空段与 . / .. 段，避免对象键越出授权前缀或指向奇怪路径。
    if not (1 <= len(cfg.prefix) <= 128) or not PREFIX_RE.fullmatch(cfg.prefix):
        raise CardError(EXIT_ARG, "E_ARG", "prefix format invalid")
    if any(seg in ("", ".", "..") for seg in cfg.prefix.split("/")):
        raise CardError(EXIT_ARG, "E_ARG", "prefix contains forbidden segment")
    # 任务 ID 固定 16 位小写十六进制；KMS 标识只接受 alias、UUID 或测试 ARN。
    if not TASK_ID_RE.fullmatch(cfg.task_id):
        raise CardError(EXIT_ARG, "E_ARG", "task_id must be 16 lowercase hex chars")
    if not KMS_KEY_RE.fullmatch(cfg.kms_key_id):
        raise CardError(EXIT_ARG, "E_ARG", "kms_key_id format invalid")
    # 上传 URL TTL 限制 60–3600 秒；分片大小限制 5 MiB–5 GiB。
    if not (60 <= cfg.url_ttl_sec <= 3600):
        raise CardError(EXIT_ARG, "E_ARG", "url_ttl_sec must be 60..3600")
    if not (MIN_PART_BYTES <= cfg.chunk_bytes <= MAX_PART_BYTES):
        raise CardError(EXIT_ARG, "E_ARG", "chunk_bytes must be 5 MiB..5 GiB")
    # 控制地址规范化后写回配置，后续拼接 /v1/* 不重复斜杠。
    cfg.control_url = validate_control_url(cfg.control_url)
    # 通道令牌必填：16–256 位允许字符；缺省空串按必填缺失失败。
    if not TOKEN_RE.fullmatch(cfg.channel_token):
        raise CardError(EXIT_ARG, "E_ARG", "channel_token is required or has invalid format")
    # TLS 路径只做本地路径格式校验，文件存在与 PEM 合法性在控制端启动时校验。
    validate_local_path(cfg.tls_ca, "tls_ca")
    validate_local_path(cfg.tls_cert, "tls_cert")
    validate_local_path(cfg.tls_key, "tls_key")
    # 日志级别在合并后校验，非法枚举按参数错误退出。
    if cfg.log_level not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")


def download_ttl_sec(cfg: Config) -> int:
    """计算下载预签名 URL TTL：取上传 TTL 的一半并限制在 30–300 秒，保证严格更短。"""
    # 先取半再封顶 300 秒与下限 30 秒；再核对严格小于上传 TTL 防止边界配置反超。
    ttl = max(30, min(300, int(cfg.url_ttl_sec) // 2))
    if ttl >= cfg.url_ttl_sec:
        raise CardError(EXIT_ARG, "E_ARG", "download ttl must be shorter than upload ttl")
    return ttl


def build_config_from_parts(cli: Mapping[str, Any], env: Mapping[str, str],
                            data: Mapping[str, Any]) -> tuple[Config, int]:
    """按四层优先级合并配置并校验，返回 (Config, 未知 JSON 字段数)。"""
    cfg = Config()
    # 字符串字段：CLI 非 None 优先，其次非空环境变量，再次 JSON 字段，最后默认值。
    for field_name, (env_name, default, _opt) in STR_FIELDS.items():
        if field_name in cli and cli[field_name] is not None:
            raw = cli[field_name]
            if not isinstance(raw, str):
                raise CardError(EXIT_ARG, "E_ARG", f"{field_name} must be string")
            value = raw
        elif isinstance(env.get(env_name), str) and env.get(env_name) != "":
            value = str(env[env_name])
        elif field_name in data:
            raw = data[field_name]
            if not isinstance(raw, str):
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"json field {field_name} must be string")
            value = raw
        else:
            value = default
        setattr(cfg, field_name, value)
    # 整数字段：命令行/环境变量解析文本，JSON 字段必须是 int（排除 bool）。
    for field_name, (env_name, default, _opt) in INT_FIELDS.items():
        if field_name in cli and cli[field_name] is not None:
            value = parse_uint_text(cli[field_name], field_name, "cli")
        elif isinstance(env.get(env_name), str) and env.get(env_name) != "":
            value = parse_uint_text(env[env_name], field_name, "env")
        elif field_name in data:
            raw = data[field_name]
            if isinstance(raw, bool) or not isinstance(raw, int) or not (0 <= raw <= 0xFFFFFFFF):
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"json field {field_name} must be uint32")
            value = raw
        else:
            value = default
        setattr(cfg, field_name, value)
    # 通道令牌不设命令行参数：环境变量非空优先，其次 JSON 非空字符串，空串视为未提供。
    token_env = env.get("CSKF_CHANNEL_TOKEN")
    if isinstance(token_env, str) and token_env != "":
        cfg.channel_token = token_env
    elif "channel_token" in data and data["channel_token"] != "":
        raw_token = data["channel_token"]
        if not isinstance(raw_token, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "json field channel_token must be string")
        cfg.channel_token = raw_token
    else:
        cfg.channel_token = ""
    # 运行模式来自命令行，不属于 JSON 配置字段；组合合法性由 main 在加载配置后检查。
    cfg.role = cli.get("role", "") if isinstance(cli.get("role"), str) else ""
    cfg.action = cli.get("action", "") if isinstance(cli.get("action"), str) else ""
    # 未知 JSON 字段只计数用于 WARN，不把键名或值写进日志。
    allowed = set(STR_FIELDS) | set(INT_FIELDS) | {"channel_token"}
    unknown = sum(1 for key in data if key not in allowed)
    # 合并完成后统一校验格式与范围。
    validate_config(cfg)
    return cfg, unknown


def build_config(cli: Mapping[str, Any], env: Optional[Mapping[str, str]] = None) -> tuple[Config, int]:
    """解析配置路径、读取可选 JSON 文件并合并四层配置；返回 (Config, 未知字段数)。"""
    env_map = os.environ if env is None else env
    # 路径优先级：命令行 --config > 非空 CSKF_CONFIG > 默认 ./cskf.json；显式路径缺失按 E_ARG。
    raw_path = cli.get("config")
    if raw_path is not None:
        validate_local_path(raw_path, "--config")
        cfg_path, explicit = raw_path, True
    else:
        env_path = env_map.get("CSKF_CONFIG")
        if isinstance(env_path, str) and env_path != "":
            validate_local_path(env_path, "CSKF_CONFIG")
            cfg_path, explicit = env_path, True
        else:
            cfg_path, explicit = DEFAULT_CONFIG_FILE, False
    # 默认配置缺失返回 None，按空对象继续；显式缺失在 load_config_file 内抛 E_ARG。
    data = load_config_file(cfg_path, explicit)
    if data is None:
        data = {}
    cfg, unknown = build_config_from_parts(cli, env_map, data)
    cfg.config_file = cfg_path
    return cfg, unknown
```
条件：见卡头前提；本段纯内存计算，仅 `build_config` 可能读取本地配置文件；`env` 可注入测试映射，正常入口使用 `os.environ`；环境变量与 JSON 不含预签名 URL。
检测/噪声：无独立系统行为，随主流程（配置加载）触发；不访问 S3、控制端口或网络，错误日志只含字段名、短码与退出码，不含令牌或配置原文。

### 5. 对象键、分块计划、摘要素校验与预签名 URL 校验

本段给出通道共用的纯函数：对象键构造、`PartPlan` 与 `plan_parts`（强制 ≥5 MiB 分片、≤10000 片、≤5 TiB，末片允许更小）、SHA-256 十六进制/Base64 一致性校验、ETag 格式、`Content-Range` 精确解析与预签名 URL 校验（仅 https、无 userinfo、必须带 SigV4 查询参数）。这些函数不发起网络请求、不打印 URL，控制端与客户端及离线自检共用。

```python
# presigned_multipart_channel.py 第 5/16 段：对象键、分块计划、摘要/ETag/ContentRange 与 URL 校验
def upload_object_key(prefix: str, task_id: str) -> str:
    """构造上传对象键 `<PREFIX>/tasks/<TASK_ID>`。"""
    # 前缀与任务 ID 已在配置校验过，这里只做确定性拼接。
    return f"{prefix}/tasks/{task_id}"


def download_object_key(prefix: str, task_id: str) -> str:
    """构造下载结果对象键 `<PREFIX>/results/<TASK_ID>`。"""
    # 结果键与上传键分属不同子前缀，便于 IAM 仅授读取/写入所需对象。
    return f"{prefix}/results/{task_id}"


@dataclass(frozen=True)
class PartPlan:
    """单个分片计划：片号从 1 开始、起始字节偏移与字节数；end 为闭区间末字节。"""
    part_number: int
    start: int
    size: int

    @property
    def end(self) -> int:
        """返回该片用于 HTTP Range 的闭区间末字节偏移。"""
        # Range 语义为 bytes=start-end 且包含两端，因此减 1。
        return self.start + self.size - 1


def plan_parts(total_bytes: int, chunk_bytes: int) -> list[PartPlan]:
    """按 `<CHUNK_BYTES>` 生成分片计划；校验正大小、≥5 MiB、≤10000 片与 ≤5 TiB。"""
    # total_bytes 必须为正整数；bool 是 int 子类，必须显式排除。
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes <= 0:
        raise CardError(EXIT_ARG, "E_ARG", "total_bytes must be positive integer")
    # 分片大小低于 5 MiB 会被 S3 拒绝，高于 5 GiB 超过 S3 单片上限。
    if (isinstance(chunk_bytes, bool) or not isinstance(chunk_bytes, int)
            or chunk_bytes < MIN_PART_BYTES or chunk_bytes > MAX_PART_BYTES):
        raise CardError(EXIT_ARG, "E_ARG", "chunk_bytes must be 5 MiB..5 GiB")
    # 对象总大小超过 S3 单对象 5 TiB 上限时提前拒绝。
    if total_bytes > MAX_OBJECT_BYTES:
        raise CardError(EXIT_ARG, "E_ARG", "total_bytes exceeds 5 TiB")
    # 先算片数再建列表，片数超过 10000 时不分配额外内存。
    count = (total_bytes + chunk_bytes - 1) // chunk_bytes
    if count > MAX_PARTS:
        raise CardError(EXIT_ARG, "E_ARG", "part count exceeds 10000")
    # 仅最后一片取剩余字节（1..chunk_bytes），其余每片固定 chunk_bytes。
    parts: list[PartPlan] = []
    offset = 0
    for number in range(1, count + 1):
        size = chunk_bytes if number < count else total_bytes - offset
        parts.append(PartPlan(number, offset, size))
        offset += size
    # 计划不变量：累计大小必须精确等于总大小。
    if offset != total_bytes:
        raise VerifyError("part plan does not cover total_bytes")
    return parts


def sha256_hex(data: bytes) -> str:
    """返回字节串的 SHA-256 小写十六进制摘要。"""
    # 仅用于本地摘要与校验，不作为密钥或签名。
    return hashlib.sha256(data).hexdigest()


def validate_etag(etag: Any) -> str:
    """校验 S3 `ETag` 为引号包裹的 32 位十六进制字符串（单段上传分片返回形态）。"""
    # ETag 必须带双引号，防止客户端把未加引号或额外内容带入 CompleteMultipartUpload。
    if not isinstance(etag, str) or not ETAG_RE.fullmatch(etag):
        raise VerifyError("part etag format invalid")
    return etag


def validate_checksum_consistency(hex_digest: Any, b64_value: Any) -> None:
    """校验分片 SHA-256 十六进制值与 S3 返回的 `x-amz-checksum-sha256` 严格 Base64 解码一致。"""
    # 十六进制摘要必须为 64 位小写十六进制。
    if not isinstance(hex_digest, str) or not SHA256_RE.fullmatch(hex_digest):
        raise VerifyError("part sha256 format invalid")
    # Base64 字段必须为字符串且长度有限，避免异常长文本进入解码。
    if not isinstance(b64_value, str) or not b64_value or len(b64_value) > 128:
        raise VerifyError("part checksum format invalid")
    # 使用严格 Base64（validate=True），拒绝缺填充、空白与非字母表字符。
    try:
        decoded = base64.b64decode(b64_value.encode("ascii"), validate=True)
    except (ValueError, binascii.Error, UnicodeEncodeError) as exc:
        raise VerifyError("part checksum is not strict base64") from exc
    # 解码结果必须恰为 32 字节且十六进制等于客户端本地计算的 SHA-256。
    if len(decoded) != 32 or decoded.hex() != hex_digest:
        raise VerifyError("part checksum does not match sha256")


def parse_content_range(value: Any, expected_start: int, expected_end: int,
                        total_bytes: int) -> tuple[int, int]:
    """校验 `Content-Range: bytes start-end/total` 与请求区间、总大小完全一致。"""
    # 缺少或格式不符都拒绝，避免服务端返回整对象或错位片段被拼接。
    if not isinstance(value, str) or not value.strip():
        raise VerifyError("Content-Range missing")
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", value.strip(), re.IGNORECASE)
    if not match:
        raise VerifyError("Content-Range format invalid")
    start, end, total = (int(group, 10) for group in match.groups())
    # 总大小、闭区间两端必须与清单一致，且区间本身合法。
    if total != total_bytes or (start, end) != (expected_start, expected_end) or start > end or end >= total:
        raise VerifyError("Content-Range does not match requested range")
    return start, end


def validate_presigned_url(url: Any, purpose: str) -> str:
    """校验预签名 URL：https、无 userinfo/空白、长度受限、带 SigV4 查询参数；错误信息不回显 URL。"""
    # 先限制类型、长度与字符集，异常 URL 不进入 urlsplit。
    if (not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS
            or any(ch.isspace() or ord(ch) < 0x20 for ch in url)):
        raise VerifyError(f"{purpose} presigned url rejected")
    # urlsplit 的端口解析可能抛 ValueError；只暴露通用错误，不回显 URL 内容。
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise VerifyError(f"{purpose} presigned url rejected") from exc
    # 强制 https 与无 userinfo；S3 预签名能力禁止通过明文或 URL 内嵌凭据传输。
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise VerifyError(f"{purpose} presigned url must be https without userinfo")
    if parts.fragment:
        raise VerifyError(f"{purpose} presigned url must not contain fragment")
    if port is not None and not (1 <= port <= 65535):
        raise VerifyError(f"{purpose} presigned url port invalid")
    # 路径必须存在；查询串必须含 SigV4 的签名与凭据作用域参数。
    if not parts.path:
        raise VerifyError(f"{purpose} presigned url lacks path")
    query = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
    if "X-Amz-Signature" not in query or "X-Amz-Credential" not in query:
        raise VerifyError(f"{purpose} presigned url lacks SigV4 query")
    return url


def require_int_value(value: Any, name: str, minimum: int = 0) -> int:
    """校验控制消息字段为非 bool 的整数且不小于下界；不合法抛 E_ARG。"""
    # bool 是 int 子类，必须排除，避免 True 被当作 1 绕过字段检查。
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must be integer >= {minimum}")
    return value


def require_str_value(value: Any, name: str, max_len: int = 512) -> str:
    """校验控制消息字段为非空、无控制字符且长度受限的字符串；不合法抛 E_ARG。"""
    # 限制长度与控制字符，避免把异常文本带入后续比较或日志字段。
    if (not isinstance(value, str) or not value or len(value) > max_len
            or any(ord(ch) < 0x20 for ch in value)):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must be non-empty string")
    return value
```
条件：见卡头前提；本段纯内存函数，`plan_parts` 单次最多分配 10000 个 `PartPlan`；`validate_presigned_url` 只解析字符串，不访问 URL 指向的主机。
检测/噪声：无独立系统行为，随主流程（配置校验、清单签发、客户端校验与控制端报告校验）触发；所有错误只给通用短句，不回显 URL、摘要或对象内容。

### 6. S3 错误翻译、生命周期检查与内存任务状态

本段把 boto3 的 `ClientError` 或测试桩异常统一映射为 D02 短码与退出码（`s3_error_details`/`call_s3`），核对桶生命周期规则 `AbortIncompleteMultipartUpload.DaysAfterInitiation == 1`（`check_bucket_lifecycle`），并定义 `UploadJob`/`DownloadJob`/`ControlState` 作为控制端内存状态容器；job 中只保存 `UploadId`、nonce、大小计划与 TTL，不保存预签名 URL。

```python
# presigned_multipart_channel.py 第 6/16 段：S3 错误翻译、生命周期检查与内存任务状态
def s3_error_details(exc: Exception) -> tuple[int, str, str]:
    """把 S3/botocore 异常映射为 (退出码分类, E_* 短码, 安全说明)，不输出响应体、URL 或凭据。"""
    # 仅有 boto3 ClientError/测试桩携带 response 字典；其余异常按类名区分凭据与网络。
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        name = type(exc).__name__
        if name in ("NoCredentialsError", "PartialCredentialsError", "CredentialRetrievalError"):
            return EXIT_PERM, "E_AUTH", "AWS credentials unavailable"
        if name in ("EndpointConnectionError", "ConnectTimeoutError", "ReadTimeoutError", "ConnectionClosedError"):
            return EXIT_NET, "E_INTERNAL", "S3 endpoint network error"
        return EXIT_NET, "E_INTERNAL", "S3 call failed"
    # 提取错误码与 HTTP 状态；错误码只保留受限长度，详情不拼接原始错误消息。
    error_obj = response.get("Error") if isinstance(response.get("Error"), dict) else {}
    code = str(error_obj.get("Code", ""))[:64]
    status = 0
    meta = response.get("ResponseMetadata")
    if isinstance(meta, dict):
        try:
            status = int(meta.get("HTTPStatusCode", 0))
        except (TypeError, ValueError):
            status = 0
    # 404 / NoSuch*：桶、对象、上传会话或生命周期配置不存在，归未找到（退出 1）。
    if code in ("NoSuchBucket", "NoSuchKey", "NoSuchUpload", "NoSuchLifecycleConfiguration", "NotFound") or status == 404:
        return EXIT_ARG, "E_NOT_FOUND", f"S3 resource not found ({code or status})"
    # 凭据或签名问题归 E_AUTH（退出 4），先于通用 403 判断，避免误归 E_PERM。
    if code in ("ExpiredToken", "InvalidToken", "InvalidAccessKeyId", "InvalidClientTokenId",
                "SignatureDoesNotMatch", "TokenRefreshRequired") or status == 401:
        return EXIT_PERM, "E_AUTH", f"S3 credentials rejected ({code or status})"
    # 明确的权限拒绝（含未知 403）归 E_PERM（退出 4）。
    if code in ("AccessDenied", "AllAccessDisabled", "UnauthorizedOperation") or status == 403:
        return EXIT_PERM, "E_PERM", f"S3 access denied ({code or status})"
    # 限流类归 E_RATE_LIMIT（退出 2），客户端可退避重试或换 new manifest。
    if code in ("SlowDown", "Throttling", "ThrottlingException", "RequestLimitExceeded") or status == 429:
        return EXIT_NET, "E_RATE_LIMIT", f"S3 throttled ({code or status})"
    # 分片/摘要/参数类服务端校验拒绝归 E_VERIFY（退出 3）。
    if code in ("InvalidPart", "InvalidPartOrder", "EntityTooSmall", "InvalidDigest",
                "BadDigest", "InvalidArgument", "InvalidRequest", "MalformedXML"):
        return EXIT_VERIFY, "E_VERIFY", f"S3 rejected request ({code})"
    # 5xx 与其余未知远端失败归 E_INTERNAL（退出 2）。
    if status >= 500:
        return EXIT_NET, "E_INTERNAL", f"S3 server error ({code or status})"
    return EXIT_NET, "E_INTERNAL", f"S3 call failed ({code or status})"


def call_s3(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """统一调用 S3 客户端方法并把异常翻译为 CardError；受控错误原样向上传递。"""
    # 保留显式 CardError（如预签名 URL 校验）；其余异常统一按 S3 映射，且不链原始异常避免 URL 泄漏。
    try:
        return fn(*args, **kwargs)
    except CardError:
        raise
    except Exception as exc:
        code_cls, short, detail = s3_error_details(exc)
        raise CardError(code_cls, short, detail) from None


def check_bucket_lifecycle(s3: Any, bucket: str) -> bool:
    """核对桶存在启用且 1 天中止未完成分片的生命周期规则；不存在返回 False，其他错误抛出。"""
    # 读取生命周期配置；无配置映射为 E_NOT_FOUND，此处转为 False 让启动流程明确失败。
    try:
        response = call_s3(s3.get_bucket_lifecycle_configuration, Bucket=bucket)
    except CardError as exc:
        if exc.short == "E_NOT_FOUND":
            return False
        raise
    # 响应必须含 Rules 列表，逐条查找启用且 DaysAfterInitiation 恰为 1 的规则。
    rules = response.get("Rules") if isinstance(response, dict) else None
    if not isinstance(rules, list):
        return False
    for rule in rules:
        if not isinstance(rule, dict) or str(rule.get("Status", "")).lower() != "enabled":
            continue
        abort = rule.get("AbortIncompleteMultipartUpload")
        if not isinstance(abort, dict):
            continue
        days = abort.get("DaysAfterInitiation")
        if isinstance(days, int) and not isinstance(days, bool) and days == 1:
            return True
    return False


@dataclass
class UploadJob:
    """控制端一次上传编排的内存状态：只含标识、计划与 TTL，不保存预签名 URL 或对象内容。"""
    task_id: str
    key: str
    upload_id: str
    total_bytes: int
    chunk_bytes: int
    nonce: str
    expires_at: float
    # 可选期望分片摘要列表（测试向量或控制端已知内容的场景），None 表示只做结构/服务端校验和核对。
    expected_parts: Optional[list[str]] = None
    aborted: bool = False


@dataclass
class DownloadJob:
    """控制端一次下载清单的内存状态：记录对象键、总摘要与 single-use nonce。"""
    task_id: str
    key: str
    nonce: str
    expires_at: float
    total_bytes: int
    total_sha256: str
    chunk_bytes: int
    part_count: int


class ControlState:
    """控制端点共享状态：配置、S3 客户端、互斥锁与按 task_id 索引的活动上传/下载 job。"""

    # 每个控制端进程只服务配置中的单个 `<TASK_ID>`；job 表仅存内存，重启即清空。
    def __init__(self, cfg: Config, s3: Any):
        self.cfg = cfg
        self.s3 = s3
        self.lock = threading.Lock()
        self.upload_jobs: dict[str, UploadJob] = {}
        self.download_jobs: dict[str, DownloadJob] = {}


def new_nonce() -> str:
    """生成 32 位小写十六进制的一次性清单 nonce（128 位随机）。"""
    # 使用 secrets 密码学随机源，避免可预测 nonce 被重放或猜测。
    nonce = secrets.token_hex(16)
    if not NONCE_RE.fullmatch(nonce):
        raise CardError(EXIT_NET, "E_INTERNAL", "nonce generation failed")
    return nonce
```
条件：见卡头前提；`call_s3` 只传测试账号 S3 客户端方法；`check_bucket_lifecycle` 要求控制端具备 `s3:GetLifecycleConfiguration`（或由部署预检替代），否则按 S3 权限错误退出 4。
检测/噪声：错误翻译本身不产生事件；`get_bucket_lifecycle_configuration` 会在 CloudTrail 管理事件留下 `GetBucketLifecycle`（如开启管理事件）；`call_s3` 不记录原始异常与 URL。

### 7. 控制端上传编排：清单、回收、校验、完成与中止

本段实现上传侧状态机：`prepare_upload` 创建 multipart upload 并逐片签发上传 URL；`_consume_upload_job` 原子消费 nonce 并区分未知/重放、nonce 不匹配与 TTL 过期；`reap_expired` 回收过期 job 并调用 `AbortMultipartUpload`；`complete_upload` 按计划校验片数、片号、大小、ETag、摘要与 Base64 校验和一致性，全部通过才完成，任何失败立即中止；`abort_upload` 处理客户端显式中止。

```python
# presigned_multipart_channel.py 第 7/16 段：控制端上传清单、回收、校验、完成与中止
def _abort_upload_id(state: ControlState, task_id: str, key: str, upload_id: str, reason: str) -> bool:
    """按 UploadId 调用 AbortMultipartUpload；失败只记 WARN 并返回 False，由生命周期规则兜底。"""
    # abort 不涉及预签名 URL；错误详情只含短码与说明，不输出桶内对象正文。
    try:
        call_s3(state.s3.abort_multipart_upload, Bucket=state.cfg.bucket, Key=key, UploadId=upload_id)
        emit_log("INFO", "upload.aborted", 0, f"multipart upload aborted: {reason}", task_id=task_id)
        return True
    except CardError as exc:
        emit_log("WARN", "upload.abort_failed", exc.code, f"abort failed: {reason}",
                 task_id=task_id, err=f"{exc.short}: {exc.detail}")
        return False


def _abort_upload(state: ControlState, job: UploadJob, reason: str) -> bool:
    """中止一个内存 UploadJob 对应的 S3 上传；`aborted` 标志保证同一 job 只尝试一次。"""
    # 已中止或已完成的 job 不再重复发 S3 abort 请求。
    if job.aborted:
        return False
    job.aborted = True
    return _abort_upload_id(state, job.task_id, job.key, job.upload_id, reason)


def reap_expired(state: ControlState, now: Optional[float] = None, skip_task: str = "") -> None:
    """回收 TTL 过期的上传/下载 job：先在锁内摘除，再在锁外调用 S3 abort 与写日志。"""
    # 当前时间可注入供自检；skip_task 用于正在处理该任务的请求避免先被回收。
    current = time.time() if now is None else now
    expired_uploads: list[UploadJob] = []
    expired_downloads: list[DownloadJob] = []
    with state.lock:
        # 逐个摘除过期上传 job；下载 job 只需丢弃内存 nonce。
        for task_id, job in list(state.upload_jobs.items()):
            if task_id != skip_task and job.expires_at <= current:
                expired_uploads.append(state.upload_jobs.pop(task_id))
        for task_id, job in list(state.download_jobs.items()):
            if job.expires_at <= current:
                expired_downloads.append(state.download_jobs.pop(task_id))
    # S3 abort 与日志在锁外执行，避免网络耗时阻塞其他请求。
    for job in expired_uploads:
        emit_log("WARN", "upload.expired", 2, "upload manifest expired; aborting",
                 task_id=job.task_id, err="E_TIMEOUT: manifest ttl elapsed")
        _abort_upload(state, job, "expired")
    for job in expired_downloads:
        emit_log("WARN", "download.expired", 2, "download manifest expired",
                 task_id=job.task_id, err="E_TIMEOUT: manifest ttl elapsed")


def prepare_upload(state: ControlState, body: Any) -> dict[str, Any]:
    """处理上传申请：校验任务与大小，创建 SSE-KMS+SHA256 multipart upload，逐片签发上传 URL 并返回清单。"""
    # 严格校验请求信封与任务 ID：控制端只服务配置中的单任务，避免任意前缀写入。
    if not isinstance(body, dict):
        raise CardError(EXIT_ARG, "E_ARG", "request body must be object")
    if body.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "v must be 1")
    task_id = require_str_value(body.get("task_id"), "task_id", 16)
    if task_id != state.cfg.task_id:
        raise CardError(EXIT_ARG, "E_ARG", "task_id does not match configured task")
    total_bytes = require_int_value(body.get("total_bytes"), "total_bytes", 1)
    # 先按配置分片大小生成计划，越界或超过 10000 片时在调用 S3 前拒绝。
    plan = plan_parts(total_bytes, state.cfg.chunk_bytes)
    key = upload_object_key(state.cfg.prefix, task_id)
    # 回收其他过期 job，再取出同任务旧 job；旧 job 在锁外中止，避免遗留未完成分片。
    reap_expired(state)
    with state.lock:
        previous = state.upload_jobs.pop(task_id, None)
    if previous is not None:
        _abort_upload(state, previous, "replaced by new manifest")
    # 固定关键参数：显式 SSE-KMS、指定 KMS 密钥与分片 SHA-256 校验和算法。
    response = call_s3(
        state.s3.create_multipart_upload, Bucket=state.cfg.bucket, Key=key,
        ServerSideEncryption="aws:kms", SSEKMSKeyId=state.cfg.kms_key_id,
        ChecksumAlgorithm="SHA256",
    )
    upload_id = response.get("UploadId") if isinstance(response, dict) else None
    # UploadId 必须为非空安全字符串；非法返回无法安全 abort，交由生命周期兜底。
    if (not isinstance(upload_id, str) or not upload_id or len(upload_id) > 512
            or any(ord(ch) < 0x20 for ch in upload_id)):
        raise VerifyError("CreateMultipartUpload returned invalid UploadId")
    nonce = new_nonce()
    expires_at = time.time() + state.cfg.url_ttl_sec
    parts_manifest: list[dict[str, Any]] = []
    try:
        # 逐片调用 generate_presigned_url("upload_part")，URL 仅放入本次响应，不写 job 或日志。
        for part in plan:
            url = call_s3(
                state.s3.generate_presigned_url, "upload_part",
                Params={"Bucket": state.cfg.bucket, "Key": key, "UploadId": upload_id,
                        "PartNumber": part.part_number},
                ExpiresIn=state.cfg.url_ttl_sec,
            )
            validate_presigned_url(url, "upload_part")
            parts_manifest.append({"part_number": part.part_number, "size": part.size, "url": url})
    except CardError:
        # 任一 URL 生成失败都立即 abort，防止留下无清单可完成的半初始化上传。
        _abort_upload_id(state, task_id, key, upload_id, "presign failure")
        raise
    # 内存 job 只保存 upload_id、nonce、计划与 TTL；不保存任何预签名 URL。
    job = UploadJob(task_id=task_id, key=key, upload_id=upload_id, total_bytes=total_bytes,
                    chunk_bytes=state.cfg.chunk_bytes, nonce=nonce, expires_at=expires_at)
    with state.lock:
        state.upload_jobs[task_id] = job
    emit_log("INFO", "manifest.upload", 0,
             f"upload manifest issued: parts={len(plan)} chunk_bytes={state.cfg.chunk_bytes}",
             task_id=task_id, bytes_count=total_bytes)
    return {
        "v": 1, "phase": "upload", "task_id": task_id, "bucket": state.cfg.bucket, "key": key,
        "upload_id": upload_id, "chunk_bytes": state.cfg.chunk_bytes, "total_bytes": total_bytes,
        "part_count": len(plan), "url_ttl_sec": state.cfg.url_ttl_sec,
        "expires_at": int(expires_at), "nonce": nonce, "parts": parts_manifest,
    }


def _consume_upload_job(state: ControlState, body: Any) -> UploadJob:
    """校验 complete/abort 请求的公共字段并一次性消费 nonce；未知/重放、nonce 不符与过期分别归类。"""
    # 公共信封校验：对象、版本、任务 ID、nonce 与 upload_id 字符串形态。
    if not isinstance(body, dict):
        raise CardError(EXIT_ARG, "E_ARG", "request body must be object")
    if body.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "v must be 1")
    task_id = require_str_value(body.get("task_id"), "task_id", 16)
    if task_id != state.cfg.task_id:
        raise CardError(EXIT_ARG, "E_ARG", "task_id does not match configured task")
    nonce = require_str_value(body.get("nonce"), "nonce", 32)
    require_str_value(body.get("upload_id"), "upload_id", 512)
    # 在锁内完成“查找—过期判断—nonce 比较—摘除”原子步骤。
    unknown_job = mismatch = False
    expired_job: Optional[UploadJob] = None
    job: Optional[UploadJob] = None
    with state.lock:
        job = state.upload_jobs.get(task_id)
        if job is None:
            unknown_job = True
        elif job.expires_at <= time.time():
            state.upload_jobs.pop(task_id, None)
            expired_job = job
        elif not hmac.compare_digest(job.nonce, nonce):
            mismatch = True
        else:
            state.upload_jobs.pop(task_id, None)
    # 三类失败在锁外处理：未知/重放与不匹配不中止正常 job；过期则 abort。
    if unknown_job:
        emit_log("WARN", "nonce.rejected", 3, "unknown or replayed upload nonce",
                 task_id=task_id, err="E_VERIFY: nonce rejected")
        raise VerifyError("unknown or replayed upload manifest")
    if mismatch:
        emit_log("WARN", "nonce.rejected", 3, "upload nonce mismatch",
                 task_id=task_id, err="E_VERIFY: nonce mismatch")
        raise VerifyError("upload nonce mismatch")
    if expired_job is not None:
        emit_log("WARN", "upload.expired", 2, "upload manifest expired",
                 task_id=expired_job.task_id, err="E_TIMEOUT: manifest ttl elapsed")
        _abort_upload(state, expired_job, "expired")
        raise CardError(EXIT_NET, "E_TIMEOUT", "upload manifest expired")
    if job is None:
        raise VerifyError("upload manifest state missing")
    return job
```
```python


def complete_upload(state: ControlState, body: Any) -> dict[str, Any]:
    """校验客户端上传报告并完成 multipart upload；任何校验或完成失败都中止上传。"""
    # 先消费 nonce 取得 job；此后的所有失败都会调用 abort 清理未完成分片。
    job = _consume_upload_job(state, body)
    try:
        if body.get("upload_id") != job.upload_id:
            raise VerifyError("upload_id does not match manifest")
        total_bytes = require_int_value(body.get("total_bytes"), "total_bytes", 1)
        if total_bytes != job.total_bytes:
            raise VerifyError("total_bytes does not match manifest")
        # 总摘要只接受 64 位小写十六进制，便于防御方核对客户端声明。
        total_sha256 = require_str_value(body.get("total_sha256"), "total_sha256", 64)
        if not SHA256_RE.fullmatch(total_sha256):
            raise VerifyError("total_sha256 format invalid")
        # 分片数组长度、顺序和每片大小必须与计划完全一致（非末片 ≥5 MiB）。
        plan = plan_parts(job.total_bytes, job.chunk_bytes)
        parts_in = body.get("parts")
        if not isinstance(parts_in, list) or len(parts_in) != len(plan):
            raise VerifyError("part count does not match manifest")
        completion_parts: list[dict[str, Any]] = []
        for expected, record in zip(plan, parts_in):
            if not isinstance(record, dict):
                raise VerifyError("part record must be object")
            part_number = require_int_value(record.get("part_number"), "part_number", 1)
            if part_number != expected.part_number:
                raise VerifyError("part numbers must be sequential from 1")
            part_bytes = require_int_value(record.get("bytes"), "part bytes", 1)
            if part_bytes != expected.size:
                raise VerifyError("part size does not match chunk plan")
            # ETag 必须为引号包裹的 32 位十六进制；SHA-256 与 Base64 校验和必须一致。
            etag = validate_etag(record.get("etag"))
            part_sha = record.get("sha256")
            checksum = record.get("checksum_sha256")
            validate_checksum_consistency(part_sha, checksum)
            # 若 job 带期望分片摘要（测试向量场景），逐片恒定时间比较，防止客户端伪报。
            if job.expected_parts is not None:
                if len(job.expected_parts) != len(plan):
                    raise VerifyError("expected digest table length mismatch")
                if not hmac.compare_digest(job.expected_parts[expected.part_number - 1], part_sha):
                    raise VerifyError("part sha256 does not match expected digest")
            completion_parts.append({"ETag": etag, "PartNumber": expected.part_number,
                                     "ChecksumSHA256": checksum})
        # 全部通过才调用 CompleteMultipartUpload，并把每片 ChecksumSHA256 一并提交。
        response = call_s3(
            state.s3.complete_multipart_upload, Bucket=state.cfg.bucket, Key=job.key,
            UploadId=job.upload_id, MultipartUpload={"Parts": completion_parts},
        )
    except CardError as exc:
        # 任何校验/完成失败：立即 abort 并记录拒绝原因，再向上抛出原错误分类。
        _abort_upload(state, job, f"completion failed: {exc.short}")
        emit_log("WARN", "report.invalid", exc.code, f"upload report rejected: {exc.short}",
                 task_id=job.task_id, err=f"{exc.short}: {exc.detail}")
        raise
    result = response if isinstance(response, dict) else {}
    emit_log("INFO", "upload.completed", 0, "multipart upload completed after checksum verification",
             task_id=job.task_id, bytes_count=job.total_bytes)
    return {"rc": 0, "err": "E_OK", "task_id": job.task_id, "bytes": job.total_bytes,
            "etag": result.get("ETag", ""), "checksum_sha256": result.get("ChecksumSHA256", "")}


def abort_upload(state: ControlState, body: Any) -> dict[str, Any]:
    """处理客户端显式中止：校验任务/nonce/upload_id 后消费 job 并调用 AbortMultipartUpload。"""
    # 校验信封与标识字段；wrong nonce 不消费正常 job，避免被他人误触发中止。
    if not isinstance(body, dict):
        raise CardError(EXIT_ARG, "E_ARG", "request body must be object")
    if body.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "v must be 1")
    task_id = require_str_value(body.get("task_id"), "task_id", 16)
    if task_id != state.cfg.task_id:
        raise CardError(EXIT_ARG, "E_ARG", "task_id does not match configured task")
    nonce = require_str_value(body.get("nonce"), "nonce", 32)
    upload_id = require_str_value(body.get("upload_id"), "upload_id", 512)
    unknown_job = mismatch = False
    expired_job: Optional[UploadJob] = None
    job: Optional[UploadJob] = None
    with state.lock:
        job = state.upload_jobs.get(task_id)
        if job is None:
            unknown_job = True
        elif job.expires_at <= time.time():
            state.upload_jobs.pop(task_id, None)
            expired_job = job
        elif not hmac.compare_digest(job.nonce, nonce) or job.upload_id != upload_id:
            mismatch = True
        else:
            state.upload_jobs.pop(task_id, None)
    if unknown_job:
        emit_log("WARN", "nonce.rejected", 3, "unknown or replayed upload nonce",
                 task_id=task_id, err="E_VERIFY: nonce rejected")
        raise VerifyError("unknown or replayed upload manifest")
    if mismatch:
        emit_log("WARN", "nonce.rejected", 3, "upload abort identity mismatch",
                 task_id=task_id, err="E_VERIFY: nonce or upload_id mismatch")
        raise VerifyError("upload nonce or upload_id mismatch")
    if expired_job is not None:
        emit_log("WARN", "upload.expired", 2, "upload manifest expired",
                 task_id=expired_job.task_id, err="E_TIMEOUT: manifest ttl elapsed")
        _abort_upload(state, expired_job, "expired")
        raise CardError(EXIT_NET, "E_TIMEOUT", "upload manifest expired")
    if job is None:
        raise VerifyError("upload manifest state missing")
    # 显式中止要求 S3 abort 成功；失败时提示依赖生命周期兜底并按远端内部错误返回。
    if not _abort_upload(state, job, "client abort"):
        raise CardError(EXIT_NET, "E_INTERNAL", "abort_multipart_upload failed; lifecycle backstop applies")
    return {"rc": 0, "err": "E_OK", "task_id": task_id}
```
条件：见卡头前提；本段函数由控制端 HTTP 处理器调用，要求 `state.s3` 为测试账号 S3 客户端或自检 `FakeS3`；`prepare_upload` 会为计划中的每一片生成 URL（单任务 ≤10000 片），按 `URL_TTL_SEC` 过期。
检测/噪声：`CreateMultipartUpload`/`CompleteMultipartUpload`/`AbortMultipartUpload` 在 CloudTrail 数据事件出现，对象键为 `<PREFIX>/tasks/<TASK_ID>`；`generate_presigned_url` 是本地签名计算，不产生云 API 调用；`upload.expired` 与 `upload.aborted` 日志只在本地进程，过期或失败会额外触发一次 `AbortMultipartUpload`。

### 8. 控制端下载编排：Range 分片清单与一次性确认

本段实现下载侧：`prepare_download` 先 `HeadObject` 读取结果对象长度与 `Metadata["sha256"]`，按同一分片计划计算闭区间，逐片生成 `get_object` 预签名 URL（`Range: bytes=start-end`，TTL 取 `download_ttl_sec`，恒短于上传 TTL），并返回带 nonce 的清单；`ack_download` 在客户端确认时一次性消费 nonce，核对总 SHA-256 与读取字节数，重放或过期分别按 `E_VERIFY`/`E_TIMEOUT` 拒绝。

```python
# presigned_multipart_channel.py 第 8/16 段：控制端下载 Range 分片清单与确认
def prepare_download(state: ControlState, task_id: Any) -> dict[str, Any]:
    """为结果对象生成 Range 分片下载清单；要求对象元数据带合法 sha256，TTL 严格短于上传 TTL。"""
    # 控制端只服务配置中的任务；任务 ID 不符按参数错误拒绝。
    if not isinstance(task_id, str) or task_id != state.cfg.task_id:
        raise CardError(EXIT_ARG, "E_ARG", "task_id does not match configured task")
    # 先回收过期 job，避免旧下载 nonce 占用同任务槽位。
    reap_expired(state)
    key = download_object_key(state.cfg.prefix, task_id)
    # HeadObject 取内容长度与元数据；SSE-KMS 对象读取受 kms:Decrypt 权限约束。
    head = call_s3(state.s3.head_object, Bucket=state.cfg.bucket, Key=key)
    if not isinstance(head, dict):
        raise VerifyError("HeadObject returned invalid response")
    total_bytes = head.get("ContentLength")
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes <= 0:
        raise VerifyError("download object has invalid ContentLength")
    # 结果对象必须带 64 位小写十六进制整体 SHA-256 元数据，否则无法做客户端整体校验。
    metadata = head.get("Metadata") if isinstance(head.get("Metadata"), dict) else {}
    total_sha256 = metadata.get("sha256")
    if not isinstance(total_sha256, str) or not SHA256_RE.fullmatch(total_sha256):
        raise VerifyError("download object metadata sha256 missing or invalid")
    # 与上传共用分片计划，保证片数 <=10000 且非末片 >=5 MiB。
    plan = plan_parts(total_bytes, state.cfg.chunk_bytes)
    ttl = download_ttl_sec(state.cfg)
    nonce = new_nonce()
    expires_at = time.time() + ttl
    parts_manifest: list[dict[str, Any]] = []
    for part in plan:
        # 每片生成带 Range 的 get_object 预签名 URL，区间为闭区间 bytes=start-end。
        range_header = f"bytes={part.start}-{part.end}"
        url = call_s3(
            state.s3.generate_presigned_url, "get_object",
            Params={"Bucket": state.cfg.bucket, "Key": key, "Range": range_header},
            ExpiresIn=ttl,
        )
        validate_presigned_url(url, "get_object")
        parts_manifest.append({
            "part_number": part.part_number, "start": part.start, "end": part.end,
            "bytes": part.size, "range_header": range_header, "url": url,
        })
    # job 仅保存 nonce、总摘要、计划与过期时间；URL 只存在于本次响应内存对象。
    job = DownloadJob(task_id=task_id, key=key, nonce=nonce, expires_at=expires_at,
                      total_bytes=total_bytes, total_sha256=total_sha256,
                      chunk_bytes=state.cfg.chunk_bytes, part_count=len(plan))
    with state.lock:
        state.download_jobs[task_id] = job
    emit_log("INFO", "manifest.download", 0,
             f"download manifest issued: parts={len(plan)} ttl_sec={ttl}",
             task_id=task_id, bytes_count=total_bytes)
    return {
        "v": 1, "phase": "download", "task_id": task_id, "bucket": state.cfg.bucket, "key": key,
        "chunk_bytes": state.cfg.chunk_bytes, "total_bytes": total_bytes,
        "part_count": len(plan), "total_sha256": total_sha256, "url_ttl_sec": ttl,
        "expires_at": int(expires_at), "nonce": nonce, "parts": parts_manifest,
    }


def ack_download(state: ControlState, body: Any) -> dict[str, Any]:
    """确认客户端已完成下载校验：一次性消费 nonce，核对总摘要与字节数；重放返回 E_VERIFY。"""
    # 校验确认信封与字段形态，总摘要必须是 64 位小写十六进制。
    if not isinstance(body, dict):
        raise CardError(EXIT_ARG, "E_ARG", "request body must be object")
    if body.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "v must be 1")
    task_id = require_str_value(body.get("task_id"), "task_id", 16)
    if task_id != state.cfg.task_id:
        raise CardError(EXIT_ARG, "E_ARG", "task_id does not match configured task")
    nonce = require_str_value(body.get("nonce"), "nonce", 32)
    total_sha256 = require_str_value(body.get("total_sha256"), "total_sha256", 64)
    if not SHA256_RE.fullmatch(total_sha256):
        raise VerifyError("total_sha256 format invalid")
    bytes_read = require_int_value(body.get("bytes_read"), "bytes_read", 0)
    # 锁内原子查找、过期判断、nonce 比较与摘除；过期或重放不留下可再次使用的 job。
    unknown_job = mismatch = False
    expired_job: Optional[DownloadJob] = None
    job: Optional[DownloadJob] = None
    with state.lock:
        job = state.download_jobs.get(task_id)
        if job is None:
            unknown_job = True
        elif job.expires_at <= time.time():
            state.download_jobs.pop(task_id, None)
            expired_job = job
        elif not hmac.compare_digest(job.nonce, nonce):
            mismatch = True
        else:
            state.download_jobs.pop(task_id, None)
    if unknown_job:
        emit_log("WARN", "nonce.rejected", 3, "unknown or replayed download nonce",
                 task_id=task_id, err="E_VERIFY: nonce rejected")
        raise VerifyError("unknown or replayed download manifest")
    if mismatch:
        emit_log("WARN", "nonce.rejected", 3, "download nonce mismatch",
                 task_id=task_id, err="E_VERIFY: nonce mismatch")
        raise VerifyError("download nonce mismatch")
    if expired_job is not None:
        emit_log("WARN", "download.expired", 2, "download manifest expired",
                 task_id=expired_job.task_id, err="E_TIMEOUT: manifest ttl elapsed")
        raise CardError(EXIT_NET, "E_TIMEOUT", "download manifest expired")
    if job is None:
        raise VerifyError("download manifest state missing")
    # 确认内容必须与签发清单一致；不一致按校验失败返回，nonce 已消费不可重放。
    if bytes_read != job.total_bytes or not hmac.compare_digest(total_sha256, job.total_sha256):
        raise VerifyError("download ack does not match manifest")
    emit_log("INFO", "download.ack", 0, "download manifest acknowledged",
             task_id=task_id, bytes_count=bytes_read)
    return {"rc": 0, "err": "E_OK", "task_id": task_id, "bytes": bytes_read}
```
条件：见卡头前提；本段要求结果对象键 `<PREFIX>/results/<TASK_ID>` 存在、`Metadata["sha256"]` 已设置且控制端 IAM 有 `s3:GetObject` 与 `kms:Decrypt`；`head_object` 与 URL 生成本身不下载对象内容。
检测/噪声：`HeadObject` 会出现在 CloudTrail 数据事件与 S3 服务器访问日志（`REST.HEAD.OBJECT`）；`GeneratePresignedURL` 是本地计算不产生服务端事件，后续客户端每个 Range GET 会产生 `REST.GET.OBJECT`，含 `range` 头与更短 URL 有效期；过期的清单在 `expires_at` 后被 `prepare_download` 的下一次请求或后台回收线程清除并记 `download.expired`。

### 9. HTTPS 最小控制端点：请求处理、鉴权与服务启动

本段实现控制端 HTTPS 端点：`ControlHandler` 只关闭默认访问日志，先做 Bearer 令牌鉴权，再按路径读取受限 JSON 请求体，调用第 7、8 段的状态机函数并返回 JSON；错误统一为 D02 error 信封且不输出异常细节。`ControlServer` 捕获连接/TLS 握手异常只记通用日志；`start_control_server` 先核对生命周期，加载 `<TLS_CERT>`/`<TLS_KEY>`（TLS 1.2+），绑定 `<CONTROL_URL>` 主机与端口，启动 15 秒周期的过期回收线程，退出时中止所有活动上传 job。

```python
# presigned_multipart_channel.py 第 9/16 段：HTTPS 控制端点请求处理与服务启动
class ControlHandler(BaseHTTPRequestHandler):
    """最小 HTTPS 控制端点处理器：鉴权、限制请求体、调用编排函数、输出统一错误信封。"""
    # 使用 HTTP/1.0 短连接并抑制默认访问日志，避免把带 task_id 的 URL 或错误堆栈写入 stderr。
    protocol_version = "HTTP/1.0"
    server_version = "presignmp/1"
    sys_version = ""

    def log_message(self, fmt: str, *args: Any) -> None:
        """关闭 BaseHTTPRequestHandler 默认访问日志；程序日志改由 emit_log 输出。"""
        # 不调用父类实现，防止默认格式打印请求行与客户端地址。
        return

    def _remote_addr(self) -> str:
        """返回对端 `IP:端口` 文本，供 JSON Lines 日志 remote_addr 使用。"""
        # client_address 为二元组；只拼地址与端口，不含 userinfo。
        return f"{self.client_address[0]}:{self.client_address[1]}"

    def _route_path(self, raw_path: str) -> str:
        """去掉 `<CONTROL_URL>` 自带的基础路径，得到用于匹配 /v1/* 的端点路径。"""
        # 控制 URL 可带一个路径前缀；仅当请求路径以该前缀开头时剥离。
        base = urllib.parse.urlsplit(self.server.state.cfg.control_url).path.rstrip("/")
        if base and raw_path.startswith(base + "/"):
            return raw_path[len(base):]
        return raw_path

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        """发送紧凑 UTF-8 JSON 响应，带 Content-Length 与 no-store，不记录响应体。"""
        # 序列化后一次性写入，避免分块传输；响应不含预签名 URL 之外也不会被日志记录。
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        # HTTP/1.0 连接下直接写完整响应；写失败由上层连接处理捕获。
        self.wfile.write(body)

    def _send_card_error(self, exc: CardError) -> None:
        """把 CardError 映射为 HTTP 状态与 `{rc,err,data}` error 信封。"""
        # HTTP 状态取 D02 映射；未在表内的 E_NET 等按分类回退到 503/400/401。
        status = HTTP_STATUS.get(exc.short)
        if status is None:
            status = 503 if exc.code == EXIT_NET else 400 if exc.code in (EXIT_ARG, EXIT_VERIFY) else 401 if exc.code == EXIT_PERM else 500
        payload = {"rc": int(exc.code), "err": exc.short, "data": clean_text(exc.detail, 256)}
        # data 只含本程序固定短句，不包含令牌、预签名 URL 或对象内容。
        self._send_json(status, payload)

    def _authorize(self) -> None:
        """校验 `Authorization: Bearer <CHANNEL_TOKEN>`，使用恒定时间比较且不打印令牌。"""
        # 仅接受 Bearer 方案；缺失或格式不对统一 401 E_AUTH，不泄露令牌长度以外的信息。
        header = self.headers.get("Authorization", "")
        if not isinstance(header, str) or not header.startswith("Bearer "):
            raise CardError(EXIT_PERM, "E_AUTH", "missing bearer token")
        supplied = header[len("Bearer "):].strip()
        expected = self.server.state.cfg.channel_token
        if not supplied or not hmac.compare_digest(supplied, expected):
            raise CardError(EXIT_PERM, "E_AUTH", "bearer token rejected")

    def _read_json_body(self) -> dict[str, Any]:
        """读取并严格解析 POST JSON：要求 application/json、Content-Length、≤32 MiB、UTF-8 无 BOM。"""
        # 拒绝分块传输与错误 Content-Type，统一按 D02 短码分类。
        if self.headers.get("Transfer-Encoding"):
            raise CardError(EXIT_VERIFY, "E_FRAME", "Transfer-Encoding not supported")
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise CardError(EXIT_VERIFY, "E_TYPE", "Content-Type must be application/json")
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise CardError(EXIT_VERIFY, "E_FRAME", "Content-Length required")
        try:
            length = int(raw_len, 10)
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_FRAME", "Content-Length invalid") from exc
        # 空请求体或无上限请求体都拒绝；上限与 MAX_CONTROL_BODY=32 MiB 一致。
        if length <= 0 or length > MAX_CONTROL_BODY:
            raise CardError(EXIT_VERIFY, "E_FRAME", "request body size invalid")
        data = self.rfile.read(length)
        if len(data) != length:
            raise CardError(EXIT_VERIFY, "E_FRAME", "request body truncated")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", "request body is not UTF-8") from exc
        obj = strict_json_loads(text)
        if not isinstance(obj, dict):
            raise CardError(EXIT_VERIFY, "E_JSON", "request JSON must be object")
        return obj

    def _handle_card_error(self, method: str, path: str, exc: CardError) -> None:
        """记录脱敏拒绝日志并发送 error 信封；路径不含查询串。"""
        # 日志只记方法、路由路径、短码与对端 IP:端口，不记请求体、查询串与 Authorization。
        emit_log("WARN", "request.rejected", exc.code, f"{method} {path} rejected: {exc.short}",
                 err=f"{exc.short}: {exc.detail}", remote_addr=self._remote_addr())
        try:
            self._send_card_error(exc)
        except OSError:
            # 客户端已断开时写响应失败无需再处理。
            pass

    def _handle_internal_error(self, method: str, path: str) -> None:
        """未知异常只记类型相关通用日志并返回 503 E_INTERNAL，不输出堆栈或异常文本。"""
        # 避免异常消息中可能夹带的 URL/令牌进入日志或响应。
        emit_log("ERROR", "request.failed", EXIT_NET, f"{method} {path} failed",
                 remote_addr=self._remote_addr())
        try:
            self._send_card_error(CardError(EXIT_NET, "E_INTERNAL", "internal error"))
        except OSError:
            pass

    def do_GET(self) -> None:
        """处理 GET `/v1/download/prepare?task_id=<TASK_ID>`；其他路径返回 404。"""
        # 解析路径与查询串；路由路径剥离基础路径，日志只使用路由路径。
        parsed = urllib.parse.urlsplit(self.path)
        route_path = self._route_path(parsed.path)
        try:
            self._authorize()
            if route_path == "/v1/download/prepare":
                query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                if set(query.keys()) != {"task_id"} or len(query["task_id"]) != 1:
                    raise CardError(EXIT_ARG, "E_ARG", "task_id query required")
                result = prepare_download(self.server.state, query["task_id"][0])
                self._send_json(200, result)
                return
            raise CardError(EXIT_ARG, "E_NOT_FOUND", "not found")
        except CardError as exc:
            self._handle_card_error("GET", route_path, exc)
        except Exception:
            self._handle_internal_error("GET", route_path)

    def do_POST(self) -> None:
        """按路径分派上传申请/完成/中止与下载确认；先鉴权与路径检查，再读 JSON 体。"""
        # 仅允许四个 POST 端点；未知路径在读取请求体前拒绝。
        route_path = self._route_path(urllib.parse.urlsplit(self.path).path)
        try:
            self._authorize()
            if route_path not in ("/v1/upload/prepare", "/v1/upload/complete",
                                  "/v1/upload/abort", "/v1/download/ack"):
                raise CardError(EXIT_ARG, "E_NOT_FOUND", "not found")
            body = self._read_json_body()
            state = self.server.state
            if route_path == "/v1/upload/prepare":
                result = prepare_upload(state, body)
            elif route_path == "/v1/upload/complete":
                result = complete_upload(state, body)
            elif route_path == "/v1/upload/abort":
                result = abort_upload(state, body)
            else:
                result = ack_download(state, body)
            self._send_json(200, result)
        except CardError as exc:
            self._handle_card_error("POST", route_path, exc)
        except Exception:
            self._handle_internal_error("POST", route_path)

    def _reject_method(self) -> None:
        """拒绝非 GET/POST 方法，统一返回 404 E_NOT_FOUND 并记脱敏日志。"""
        # 不支持的方法不暴露端点存在性，也不读取请求体。
        route_path = self._route_path(urllib.parse.urlsplit(self.path).path)
        self._handle_card_error(self.command, route_path, CardError(EXIT_ARG, "E_NOT_FOUND", "not found"))

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _reject_method
```
```python


class ControlServer(ThreadingHTTPServer):
    """多线程控制端服务器：持有 ControlState，并抑制连接/TLS 握手异常的默认堆栈输出。"""
    # 每个连接线程为 daemon，主进程退出时不必等待；地址复用便于隔离靶场快速重启。
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], state: ControlState):
        # 先保存状态再调用父类构造，供 Handler 通过 self.server.state 访问。
        self.state = state
        super().__init__(address, ControlHandler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """覆盖默认异常打印：连接被重置或 TLS 握手失败只记一条通用 WARN。"""
        # 不输出 traceback、证书细节或请求内容。
        emit_log("WARN", "request.rejected", EXIT_NET, "connection or TLS handshake failed",
                 remote_addr=f"{client_address[0]}:{client_address[1]}")


def start_control_server(cfg: Config, s3: Any) -> int:
    """校验生命周期后启动 HTTPS 控制端点，运行回收线程，并在退出时中止全部活动上传。"""
    # 启动前核对桶生命周期 1 天中止未完成分片规则，缺失拒绝启动。
    if not check_bucket_lifecycle(s3, cfg.bucket):
        raise VerifyError("bucket lifecycle AbortIncompleteMultipartUpload DaysAfterInitiation=1 required")
    emit_log("INFO", "lifecycle.checked", 0, "bucket lifecycle abort rule verified (1 day)")
    # 先加载测试证书与私钥并强制 TLS 1.2+；权限被拒归 E_PERM，其他加载失败归 E_VERIFY。
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        ctx.load_cert_chain(certfile=cfg.tls_cert, keyfile=cfg.tls_key)
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "tls cert/key permission denied") from None
    except (OSError, ssl.SSLError, ValueError):
        raise VerifyError("tls cert/key load failed") from None
    # 从 control_url 取监听主机与端口；端口缺省按 https 的 443。
    parsed = urllib.parse.urlsplit(cfg.control_url)
    host = parsed.hostname
    port = parsed.port or 443
    if not host:
        raise CardError(EXIT_ARG, "E_ARG", "control_url host missing")
    state = ControlState(cfg, s3)
    try:
        httpd = ControlServer((host, port), state)
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "cannot bind control port") from None
    except OSError:
        raise CardError(EXIT_NET, "E_NET", "cannot bind control port") from None
    # 用服务器 SSL 上下文包裹监听套接字，后续 accept 的每个连接均完成 TLS 握手。
    try:
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    except (OSError, ssl.SSLError):
        httpd.server_close()
        raise VerifyError("tls socket wrap failed") from None
    # 后台回收线程每 15 秒检查过期 job；单次异常不终止线程。
    stop_event = threading.Event()

    def reaper_loop() -> None:
        # 使用 Event.wait 睡眠，可在服务关闭时立即唤醒退出。
        while not stop_event.wait(15.0):
            try:
                reap_expired(state)
            except Exception:
                emit_log("WARN", "reaper.failed", EXIT_NET, "reaper iteration failed")

    threading.Thread(target=reaper_loop, name="presignmp-reaper", daemon=True).start()
    emit_log("INFO", "control.listen", 0, f"control endpoint listening on {host}:{port}")
    try:
        # serve_forever 阻塞到 Ctrl+C；poll_interval 控制关闭响应速度。
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        emit_log("INFO", "control.stop", 0, "interrupted; cleaning active jobs")
    finally:
        # 停止回收线程、关闭监听，并中止所有未完成上传 job，避免残留分片等待生命周期。
        stop_event.set()
        httpd.server_close()
        with state.lock:
            uploads = list(state.upload_jobs.values())
            downloads = list(state.download_jobs.values())
            state.upload_jobs.clear()
            state.download_jobs.clear()
        for job in uploads:
            _abort_upload(state, job, "server shutdown")
        for job in downloads:
            emit_log("INFO", "download.discarded", 0, "download manifest discarded on shutdown",
                     task_id=job.task_id)
    return EXIT_OK
```
条件：见卡头前提；控制端需能读取 `<TLS_CERT>`/`<TLS_KEY>`（私钥仅当前用户可读更佳）、绑定 `<CONTROL_URL>` 主机与端口（1024 以下需管理员/root）、在测试账号读取桶生命周期；客户端须信任 `<TLS_CA>`；默认只监听回环，禁止直接暴露公网。
检测/噪声：控制端监听 `https` 端口（`ss -lntp`/`netstat -ano` 可见 Python 进程），TLS 握手失败只记通用 WARN；每个有效请求触发一次 S3 相关调用（`CreateMultipartUpload`/`CompleteMultipartUpload`/`AbortMultipartUpload`/`HeadObject`）或仅内存清单；HTTP 层默认访问日志被关闭，主机侧需依赖进程参数、TLS 握手日志与 S3/CloudTrail 侧记录观测。

### 10. 客户端会话、控制请求与错误映射

本段实现客户端侧传输基础设施：`load_requests` 延迟导入 `requests`（缺失按 `E_VERIFY` 退出 3），`ClientHTTP` 建立控制端与 blob 两个隔离 `Session`（`trust_env=False`、清空默认头与 Cookie、blob 会话强制 `Accept-Encoding: identity`），`control_request` 用 `<TLS_CA>` 校验证书、Bearer 令牌访问控制端点、限制响应体、不跟随重定向，`_control_http_error` 把 HTTP 错误信封映射回 D02 短码，`_request_error` 把 TLS/超时/连接异常映射为通用短句且不回显含签名的请求 URL。

```python
# presigned_multipart_channel.py 第 10/16 段：客户端 requests 会话、控制请求与错误映射
def load_requests() -> Any:
    """延迟导入 requests；缺失按 E_VERIFY 退出 3，保证 --selftest 不依赖第三方库。"""
    # 只有实际进入 control/client 网络流程时才导入 requests。
    try:
        import requests  # type: ignore
        return requests
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "requests dependency missing") from exc


class ClientHTTP:
    """客户端 HTTP 会话容器：控制端会话与 blob 会话分离，禁止代理环境变量、Cookie 与重定向。"""

    # 构造时创建两个独立 Session，任何头都不在两个会话间复制。
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.requests = load_requests()
        self.control = self._new_session()
        self.blob = self._new_session()
        # blob 响应不做压缩解码，保证 Range 字节长度与 Content-Length 对齐。
        self.blob.headers["Accept-Encoding"] = "identity"

    def _new_session(self) -> Any:
        """创建清空默认头与 Cookie 的 Session，并禁用环境代理以免 URL 被代理日志记录。"""
        # 清空 requests 默认头可确保不存在 Referer/Cookie/Authorization；trust_env=False 不读系统代理。
        session = self.requests.Session()
        session.trust_env = False
        session.headers.clear()
        session.headers["Accept-Encoding"] = "identity"
        session.cookies.clear()
        return session

    def close(self) -> None:
        """关闭两个会话释放连接池。"""
        # 分别关闭；关闭失败不改变主流程退出码。
        for session in (self.control, self.blob):
            try:
                session.close()
            except Exception:
                pass

    def __enter__(self) -> "ClientHTTP":
        """进入上下文管理器返回自身。"""
        # 供 with ClientHTTP(cfg) 自动关闭会话。
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        """退出上下文时关闭会话且不吞异常。"""
        # 返回 False 让业务异常继续向上传播。
        self.close()
        return False


def _read_limited_response(resp: Any, limit: int) -> bytes:
    """流式读取响应体并限制上限；超限抛 E_FRAME，避免恶意响应耗尽内存。"""
    # 分块读取并累计字节数，超过 MAX_CONTROL_BODY 立即中止。
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > limit:
            raise CardError(EXIT_VERIFY, "E_FRAME", "response body exceeds limit")
        chunks.append(chunk)
    return b"".join(chunks)


def _request_error(requests_mod: Any, exc: Exception, what: str) -> CardError:
    """把 requests 异常映射为 D02 短码；不拼接异常原文，避免带出签名 URL。"""
    # TLS 校验失败归 E_VERIFY，超时归 E_TIMEOUT，其余请求异常归 E_NET。
    if isinstance(exc, requests_mod.exceptions.SSLError):
        return CardError(EXIT_VERIFY, "E_VERIFY", f"{what} TLS verification failed")
    if isinstance(exc, requests_mod.exceptions.Timeout):
        return CardError(EXIT_NET, "E_TIMEOUT", f"{what} timed out")
    if isinstance(exc, requests_mod.exceptions.RequestException):
        return CardError(EXIT_NET, "E_NET", f"{what} network error")
    return CardError(EXIT_NET, "E_NET", f"{what} failed")


def _control_http_error(status: int, raw: bytes) -> CardError:
    """解析控制端非 200 响应：优先读 `{rc,err,data}` 信封，缺失时按 HTTP 状态回退分类。"""
    # 尝试严格解析错误信封；解析失败时只按状态码归类，不回显响应原文。
    envelope: dict[str, Any] = {}
    try:
        parsed = strict_json_loads(raw.decode("utf-8"))
        if isinstance(parsed, dict):
            envelope = parsed
    except (CardError, UnicodeDecodeError):
        envelope = {}
    raw_err = envelope.get("err")
    err = raw_err if isinstance(raw_err, str) and raw_err else ""
    raw_rc = envelope.get("rc")
    rc = raw_rc if isinstance(raw_rc, int) and not isinstance(raw_rc, bool) and 1 <= raw_rc <= 4 else None
    raw_data = envelope.get("data")
    data_msg = raw_data if isinstance(raw_data, str) else ""
    # 信封缺失/非法 rc 时按 D02 状态映射回退，确保客户端仍得到稳定短码与退出码。
    if rc is None:
        if status in (401, 403):
            rc, err = EXIT_PERM, err or "E_AUTH"
        elif status == 404:
            rc, err = EXIT_ARG, err or "E_NOT_FOUND"
        elif status == 413:
            rc, err = EXIT_VERIFY, err or "E_FRAME"
        elif status == 429:
            rc, err = EXIT_NET, err or "E_RATE_LIMIT"
        elif status >= 500:
            rc, err = EXIT_NET, err or "E_INTERNAL"
        elif status == 409:
            rc, err = EXIT_NET, err or "E_TIMEOUT"
        else:
            rc, err = EXIT_VERIFY, err or "E_VERIFY"
    return CardError(rc, err or "E_INTERNAL", clean_text(data_msg or f"control status {status}", 200))


def control_request(http: ClientHTTP, method: str, path: str,
                    body: Optional[dict[str, Any]] = None,
                    query: Optional[dict[str, str]] = None,
                    timeout: int = 60) -> dict[str, Any]:
    """向控制端发起带 Bearer 令牌的 HTTPS GET/POST，返回严格解析的 JSON 对象。"""
    cfg = http.cfg
    # 控制 URL 拼接固定 /v1/* 路径；查询串只含 task_id 等非敏感参数。
    url = cfg.control_url.rstrip("/") + path
    if query:
        url += "?" + urllib.parse.urlencode(query)
    # 控制请求头只放 Bearer 令牌、Accept 与固定 UA；不设置 Referer/Cookie。
    headers = {"Authorization": f"Bearer {cfg.channel_token}", "Accept": "application/json",
               "User-Agent": "presignmp/1"}
    data: Optional[bytes] = None
    if method == "POST":
        # POST 请求体为紧凑 JSON，UTF-8 编码，Content-Type 固定 application/json。
        payload = body if body is not None else {}
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    started = time.time()
    try:
        # 使用控制会话与测试 CA 校验；禁止重定向以阻止令牌被转发到其他主机。
        resp = http.control.request(method, url, data=data, headers=headers,
                                    timeout=(10, timeout), allow_redirects=False,
                                    verify=cfg.tls_ca, stream=True)
    except Exception as exc:
        raise _request_error(http.requests, exc, "control request") from None
    with resp:
        status = resp.status_code
        # 3xx 不跟随，直接拒绝；避免 Authorization 头随重定向外泄。
        if 300 <= status < 400:
            raise VerifyError("control endpoint redirect refused")
        raw = _read_limited_response(resp, MAX_CONTROL_BODY)
        # 非 200 由错误信封或 HTTP 状态分类；响应体上限受 MAX_CONTROL_BODY 约束。
        if status != 200:
            raise _control_http_error(status, raw)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise VerifyError("control response is not UTF-8") from exc
        obj = strict_json_loads(text)
        if not isinstance(obj, dict):
            raise VerifyError("control response JSON must be object")
        # 记录不含 URL/查询串/请求体的成功请求摘要，便于关联时序。
        emit_log("DEBUG", "control.request", 0, f"{method} {path} status=200",
                 task_id=cfg.task_id, bytes_count=len(raw),
                 duration_ms=int((time.time() - started) * 1000))
        return obj
```
条件：见卡头前提；客户端需安装 `requests` 2.31+、可读 `<TLS_CA>` 证书，且网络可到 `<CONTROL_URL>`；`verify=cfg.tls_ca` 只用于控制端自签测试证书，不传给 S3 预签名 URL 请求；`timeout` 连接 10 秒、读取默认 60 秒。
检测/噪声：控制端访问表现为短连接 HTTPS `POST/GET /v1/*`，TLS 客户端证书链按 `<TLS_CA>` 校验；客户端禁用环境代理且不使用 Cookie，代理侧不可见该系统流量；请求头只有 `Authorization`、`Accept`、`User-Agent`、按需 `Content-Type`，不出现 `Referer`；异常日志不包含 URL 或令牌，可能暴露异常类型仅到短码级别。

### 11. 客户端分块 PUT/GET、Range 响应校验与清单校验

本段实现客户端对预签名 URL 的直接操作：`blob_put` 校验 URL/分片 SHA-256 后发起 PUT，要求 `200` 且响应携带合法 `ETag` 与 `x-amz-checksum-sha256`（与本地摘要严格一致）；`blob_get_range` 带 `Range` 头 GET，要求 `206`、`Content-Range` 精确匹配、响应长度与分片大小一致、无内容编码，并流式更新整体 SHA-256。`validate_upload_manifest`/`validate_download_manifest` 在客户端使用清单前校验版本、对象键、大小计划、nonce、过期时间、TTL 与每片 URL，所有失败只抛不含 URL 的通用短句。

```python
# presigned_multipart_channel.py 第 11/16 段：客户端分块 PUT/GET、Range 校验与清单校验
def _blob_status_error(status: int, headers: Any, what: str) -> CardError:
    """把 S3/blob 响应状态映射为 D02 短码；403 区分签名不匹配与过期/拒绝。"""
    # S3 403 响应头 `x-amz-error-code` 可区分 SignatureDoesNotMatch 与过期/拒绝。
    err_code = headers.get("x-amz-error-code", "") if headers is not None else ""
    if status == 403:
        if err_code == "SignatureDoesNotMatch":
            return CardError(EXIT_VERIFY, "E_VERIFY", f"{what} signature mismatch")
        return CardError(EXIT_PERM, "E_AUTH", f"{what} presigned url expired or denied")
    # 其余状态按 D02 分类：404 未找到、429 限流、5xx 远端内部错误、416 区间不可满足。
    if status == 404:
        return CardError(EXIT_ARG, "E_NOT_FOUND", f"{what} object not found")
    if status == 429:
        return CardError(EXIT_NET, "E_RATE_LIMIT", f"{what} throttled")
    if status >= 500:
        return CardError(EXIT_NET, "E_INTERNAL", f"{what} server error")
    if status == 416:
        return CardError(EXIT_VERIFY, "E_VERIFY", f"{what} range not satisfiable")
    return CardError(EXIT_VERIFY, "E_VERIFY", f"{what} unexpected status {status}")


def blob_put(http: ClientHTTP, url: str, data: bytes, expected_sha256_hex: str) -> tuple[str, str]:
    """向预签名 upload_part URL 直接 PUT 分片字节，核对响应 ETag 与服务端校验和。"""
    # 先校验预签名 URL 形态与本地摘要格式，不发出任何请求。
    validate_presigned_url(url, "upload_part")
    if not isinstance(expected_sha256_hex, str) or not SHA256_RE.fullmatch(expected_sha256_hex):
        raise VerifyError("part sha256 format invalid")
    # 只发送分片字节；不附加 Referer/Authorization/Cookie；禁用重定向；S3 使用系统信任链。
    try:
        resp = http.blob.put(url, data=bytes(data), headers={}, timeout=(10, 180),
                             allow_redirects=False, verify=True, stream=True)
    except Exception as exc:
        raise _request_error(http.requests, exc, "upload_part request") from None
    with resp:
        # 仅接受 200；403 等状态在关闭响应后按短码抛出。
        if resp.status_code != 200:
            raise _blob_status_error(resp.status_code, resp.headers, "upload_part")
        etag = resp.headers.get("ETag")
        checksum = resp.headers.get("x-amz-checksum-sha256")
        # 缺失 ETag 或校验和响应头时拒绝，避免上报无法核验的分片记录。
        if not etag:
            raise VerifyError("upload response missing ETag")
        if not checksum:
            raise VerifyError("upload response missing x-amz-checksum-sha256")
        # ETag 形态与“本地 SHA-256 = 服务端 Base64 校验和”双重校验。
        validate_etag(etag)
        validate_checksum_consistency(expected_sha256_hex, checksum)
        return etag, checksum


def blob_get_range(http: ClientHTTP, part: dict[str, Any], total_bytes: int, hasher: Any) -> int:
    """按清单中的 Range 区间 GET 一个分片，校验 206/Content-Range/长度并更新整体 SHA-256。"""
    # 校验预签名 URL 与本片区间参数，防止清单被篡改后请求越界范围。
    url = validate_presigned_url(part.get("url"), "get_object")
    start, end, expected_size = part.get("start"), part.get("end"), part.get("bytes")
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (start, end, expected_size)):
        raise VerifyError("download part plan invalid")
    if start < 0 or end < start or end >= total_bytes or expected_size != end - start + 1:
        raise VerifyError("download part range invalid")
    range_header = f"bytes={start}-{end}"
    if part.get("range_header") != range_header:
        raise VerifyError("download part range_header invalid")
    # 只发送 Range 头；会话已清空默认头，不带 Referer/Authorization/Cookie，禁止重定向。
    headers = {"Range": range_header}
    try:
        resp = http.blob.get(url, headers=headers, stream=True, allow_redirects=False,
                             timeout=(10, 180), verify=True)
    except Exception as exc:
        raise _request_error(http.requests, exc, "get_object request") from None
    with resp:
        # 必须返回 206 Partial Content；200 说明服务端忽略 Range，不能用于分片拼接。
        if resp.status_code != 206:
            if resp.status_code == 200:
                raise VerifyError("download server ignored Range and returned full object")
            raise _blob_status_error(resp.status_code, resp.headers, "get_object")
        # 禁止压缩/传输编码改变分片字节长度；Content-Range 必须与请求区间完全一致。
        encoding = resp.headers.get("Content-Encoding")
        if encoding and encoding.lower() != "identity":
            raise VerifyError("download response uses unexpected Content-Encoding")
        parse_content_range(resp.headers.get("Content-Range"), start, end, total_bytes)
        # 若显式带 Content-Length，则必须等于本片字节数；缺失时仍按实际流式读取校验。
        content_length = resp.headers.get("Content-Length")
        if content_length is not None:
            if not content_length.isdigit() or int(content_length, 10) != expected_size:
                raise VerifyError("download Content-Length does not match part size")
        # 流式读取并累计字节数与整体摘要；任一片超过预期长度立即失败。
        received = 0
        for chunk in resp.iter_content(65536):
            if not chunk:
                continue
            received += len(chunk)
            if received > expected_size:
                raise VerifyError("download part longer than expected")
            hasher.update(chunk)
        if received != expected_size:
            raise VerifyError("download part length mismatch")
        return received


def validate_upload_manifest(manifest: Any, cfg: Config, expected_total: int) -> dict[str, Any]:
    """客户端校验上传清单：版本、身份、键、大小计划、nonce、TTL、过期时间与每片签名 URL。"""
    # 基础类型与版本/阶段检查；版本不支持按 E_VERSION，其余按 E_VERIFY。
    if not isinstance(manifest, dict):
        raise VerifyError("upload manifest must be object")
    if manifest.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "upload manifest version unsupported")
    if manifest.get("phase") != "upload":
        raise VerifyError("upload manifest phase invalid")
    # 桶、任务、对象键与分片大小必须与本端配置一致，防止被引导上传到其他对象。
    if manifest.get("task_id") != cfg.task_id or manifest.get("bucket") != cfg.bucket:
        raise VerifyError("upload manifest identity mismatch")
    if manifest.get("key") != upload_object_key(cfg.prefix, cfg.task_id):
        raise VerifyError("upload manifest key mismatch")
    if manifest.get("chunk_bytes") != cfg.chunk_bytes or manifest.get("total_bytes") != expected_total:
        raise VerifyError("upload manifest size mismatch")
    upload_id = manifest.get("upload_id")
    if (not isinstance(upload_id, str) or not upload_id or len(upload_id) > 512
            or any(ord(ch) < 0x20 for ch in upload_id)):
        raise VerifyError("upload manifest upload_id invalid")
    # nonce 必须是 32 位小写十六进制；expires_at 为 UTC 秒且不得已过期。
    nonce = manifest.get("nonce")
    if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
        raise VerifyError("upload manifest nonce invalid")
    expires_at = manifest.get("expires_at")
    if isinstance(expires_at, bool) or not isinstance(expires_at, int):
        raise VerifyError("upload manifest expires_at invalid")
    if expires_at <= int(time.time()):
        raise CardError(EXIT_NET, "E_TIMEOUT", "upload manifest expired")
    # TTL 只能等于本端配置；分片计划与返回的 parts 数组必须逐项一致。
    if manifest.get("url_ttl_sec") != cfg.url_ttl_sec:
        raise VerifyError("upload manifest url_ttl_sec mismatch")
    plan = plan_parts(expected_total, cfg.chunk_bytes)
    parts = manifest.get("parts")
    if manifest.get("part_count") != len(plan) or not isinstance(parts, list) or len(parts) != len(plan):
        raise VerifyError("upload manifest part count mismatch")
    for expected, item in zip(plan, parts):
        if not isinstance(item, dict) or item.get("part_number") != expected.part_number or item.get("size") != expected.size:
            raise VerifyError("upload manifest part plan mismatch")
        validate_presigned_url(item.get("url"), "upload_part")
    return manifest


def validate_download_manifest(manifest: Any, cfg: Config) -> dict[str, Any]:
    """客户端校验下载清单：身份、整体摘要、更短 TTL、nonce、过期时间与每片 Range/URL。"""
    # 基础类型、版本、阶段与对象身份检查。
    if not isinstance(manifest, dict):
        raise VerifyError("download manifest must be object")
    if manifest.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "download manifest version unsupported")
    if manifest.get("phase") != "download":
        raise VerifyError("download manifest phase invalid")
    if manifest.get("task_id") != cfg.task_id or manifest.get("bucket") != cfg.bucket:
        raise VerifyError("download manifest identity mismatch")
    if manifest.get("key") != download_object_key(cfg.prefix, cfg.task_id):
        raise VerifyError("download manifest key mismatch")
    # 总大小为正整数、整体摘要为 64 位小写十六进制、分片大小等于本端配置。
    total_bytes = manifest.get("total_bytes")
    if isinstance(total_bytes, bool) or not isinstance(total_bytes, int) or total_bytes <= 0:
        raise VerifyError("download manifest total_bytes invalid")
    total_sha = manifest.get("total_sha256")
    if not isinstance(total_sha, str) or not SHA256_RE.fullmatch(total_sha):
        raise VerifyError("download manifest total_sha256 invalid")
    if manifest.get("chunk_bytes") != cfg.chunk_bytes:
        raise VerifyError("download manifest chunk_bytes mismatch")
    # nonce 与过期时间检查；下载 TTL 必须严格短于上传 TTL 且等于本端计算值。
    nonce = manifest.get("nonce")
    if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
        raise VerifyError("download manifest nonce invalid")
    expires_at = manifest.get("expires_at")
    if isinstance(expires_at, bool) or not isinstance(expires_at, int):
        raise VerifyError("download manifest expires_at invalid")
    if expires_at <= int(time.time()):
        raise CardError(EXIT_NET, "E_TIMEOUT", "download manifest expired")
    if manifest.get("url_ttl_sec") != download_ttl_sec(cfg):
        raise VerifyError("download manifest url_ttl_sec mismatch")
    # 分片计划逐项校验 start/end/bytes/range_header，确保区间连续且覆盖全对象。
    plan = plan_parts(total_bytes, cfg.chunk_bytes)
    parts = manifest.get("parts")
    if manifest.get("part_count") != len(plan) or not isinstance(parts, list) or len(parts) != len(plan):
        raise VerifyError("download manifest part count mismatch")
    for expected, item in zip(plan, parts):
        if not isinstance(item, dict):
            raise VerifyError("download manifest part must be object")
        if (item.get("part_number") != expected.part_number or item.get("start") != expected.start
                or item.get("end") != expected.end or item.get("bytes") != expected.size):
            raise VerifyError("download manifest part plan mismatch")
        if item.get("range_header") != f"bytes={expected.start}-{expected.end}":
            raise VerifyError("download manifest range_header mismatch")
        validate_presigned_url(item.get("url"), "get_object")
    return manifest
```
条件：见卡头前提；`blob_put`/`blob_get_range` 要求客户端已安装 `requests`、系统信任链可校验 S3 测试账号证书、清单与预签名 URL 通过 `<CONTROL_URL>` 的 TLS 获取；`blob_get_range` 需要传入已初始化的 SHA-256 `hasher`；`validate_*_manifest` 依赖本机时钟与客户端配置。
检测/噪声：客户端每个分片产生一次到 S3 的 HTTPS `PUT` 或 `GET`（带 `Range`、无 `Referer`），S3 服务器访问日志会记录对象键、分片号/区间、响应状态与 ETag；`SignatureDoesNotMatch` 或过期 URL 返回 403 并让客户端按 `E_VERIFY`/`E_AUTH` 终止；请求不经过系统代理，客户端本地只产出通用日志与短码。

### 12. 客户端上传与下载流程

本段把前两段组合成两条完整客户端流程：上传流程按清单顺序从载荷文件读取每片、计算分片 SHA-256、直接 PUT、收集 `ETag`/校验和记录，最后一次性上报总 SHA-256 与分片数组，并在任何失败时尽力调用 `/v1/upload/abort`（若已完成则不重复）；下载流程逐片带 `Range` GET、流式更新整体 SHA-256，只有整体摘要匹配才向控制端确认，确认失败或摘要不符都不写结果文件、不落盘 URL。

```python
# presigned_multipart_channel.py 第 12/16 段：客户端上传与下载流程
def _best_effort_abort(http: ClientHTTP, cfg: Config, manifest: dict[str, Any]) -> None:
    """客户端失败时尽力通知控制端中止上传；通知失败只记 WARN，不覆盖原始异常与退出码。"""
    # 使用当前清单中的 nonce 与 upload_id；不发送预签名 URL 或令牌以外字段。
    try:
        control_request(http, "POST", "/v1/upload/abort", {
            "v": 1, "task_id": cfg.task_id, "nonce": manifest.get("nonce"),
            "upload_id": manifest.get("upload_id"),
        }, timeout=20)
    except CardError as exc:
        # 控制端可能已因 complete 失败/过期自行 abort，此处失败只提示依赖 TTL 与生命周期兜底。
        emit_log("WARN", "upload.abort_failed", exc.code, "client best-effort abort failed",
                 task_id=cfg.task_id, err=f"{exc.short}: {exc.detail}")


def run_client_upload(cfg: Config, payload_path: str) -> int:
    """客户端上传：取清单→按片读取并 PUT→校验响应头→上报分片记录与总摘要→确认完成。"""
    # 校验路径并打开载荷文件；只读文件，不写任何目录，也不把文件内容写日志。
    validate_local_path(payload_path, "--payload-file")
    try:
        handle = open(payload_path, "rb")
    except FileNotFoundError as exc:
        raise CardError(EXIT_ARG, "E_ARG", "payload file not found") from exc
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "payload file permission denied") from exc
    except OSError as exc:
        raise CardError(EXIT_ARG, "E_ARG", "payload file cannot be opened") from exc
    try:
        # 以打开文件句柄取大小，避免路径在打开后被替换造成大小不一致。
        try:
            total_bytes = os.fstat(handle.fileno()).st_size
        except OSError as exc:
            raise CardError(EXIT_ARG, "E_ARG", "payload file stat failed") from exc
        if total_bytes <= 0:
            raise CardError(EXIT_ARG, "E_ARG", "payload file is empty")
        # 先按配置分片大小生成计划，越界/超过 10000 片时在联网前失败。
        plan = plan_parts(total_bytes, cfg.chunk_bytes)
        with ClientHTTP(cfg) as http:
            # 最小控制消息申请上传清单；响应仅在内存中解析与使用，URL 不落盘。
            manifest_raw = control_request(http, "POST", "/v1/upload/prepare", {
                "v": 1, "task_id": cfg.task_id, "total_bytes": total_bytes,
            })
            manifest = validate_upload_manifest(manifest_raw, cfg, total_bytes)
            emit_log("INFO", "client.upload.started", 0,
                     f"upload started: parts={len(plan)} chunk_bytes={cfg.chunk_bytes}",
                     task_id=cfg.task_id, bytes_count=total_bytes)
            started = time.time()
            records: list[dict[str, Any]] = []
            total_hasher = hashlib.sha256()
            bytes_done = 0
            confirmed = False
            try:
                # 按清单顺序逐片处理；每片读取、本地摘要、PUT、响应校验、记录五步。
                for expected, part_info in zip(plan, manifest["parts"]):
                    try:
                        data = handle.read(expected.size)
                    except OSError as exc:
                        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload read failed") from exc
                    # 文件缩短或并发改写导致短读时拒绝上传，避免产生残缺分片。
                    if not isinstance(data, bytes) or len(data) != expected.size:
                        raise VerifyError("payload changed or truncated during upload")
                    part_sha = hashlib.sha256(data).hexdigest()
                    part_started = time.time()
                    # 直接向预签名 URL PUT；返回 ETag 与已与本地摘要核对一致的校验和 Base64。
                    etag, checksum = blob_put(http, part_info["url"], data, part_sha)
                    records.append({"part_number": expected.part_number, "bytes": len(data),
                                    "etag": etag, "sha256": part_sha, "checksum_sha256": checksum})
                    total_hasher.update(data)
                    bytes_done += len(data)
                    emit_log("DEBUG", "client.upload.part", 0,
                             f"uploaded part {expected.part_number}/{len(plan)} checksum=ok",
                             task_id=cfg.task_id, bytes_count=len(data),
                             duration_ms=int((time.time() - part_started) * 1000))
                # 上传结束后确认文件未增长且读取总字节数等于清单总大小。
                if handle.read(1):
                    raise VerifyError("payload grew during upload")
                if bytes_done != total_bytes:
                    raise VerifyError("uploaded byte count mismatch")
                # 上报完整分片记录与整体摘要；控制端校验后才调用 CompleteMultipartUpload。
                report = {
                    "v": 1, "task_id": cfg.task_id, "nonce": manifest["nonce"],
                    "upload_id": manifest["upload_id"], "total_bytes": total_bytes,
                    "total_sha256": total_hasher.hexdigest(), "parts": records,
                }
                response = control_request(http, "POST", "/v1/upload/complete", report, timeout=120)
                if response.get("rc") != 0 or response.get("err") != "E_OK":
                    raise VerifyError("control did not confirm upload completion")
                confirmed = True
                emit_log("INFO", "client.upload.done", 0, "upload completed and confirmed",
                         task_id=cfg.task_id, bytes_count=total_bytes,
                         duration_ms=int((time.time() - started) * 1000))
                return EXIT_OK
            except Exception:
                # 未确认完成前任何失败都尽力中止；原始异常继续向上决定退出码。
                if not confirmed:
                    _best_effort_abort(http, cfg, manifest)
                raise
    finally:
        # 无论成功失败都关闭本地只读载荷句柄。
        handle.close()


def run_client_download(cfg: Config) -> int:
    """客户端下载：取 Range 清单→逐片 GET 并校验→整体 SHA-256 匹配→确认；不写磁盘。"""
    with ClientHTTP(cfg) as http:
        # 下载清单同时带更短 TTL 与 single-use nonce，只保存于内存。
        manifest_raw = control_request(http, "GET", "/v1/download/prepare",
                                       query={"task_id": cfg.task_id})
        manifest = validate_download_manifest(manifest_raw, cfg)
        total_bytes = manifest["total_bytes"]
        plan = plan_parts(total_bytes, cfg.chunk_bytes)
        emit_log("INFO", "client.download.started", 0,
                 f"download started: parts={len(plan)}", task_id=cfg.task_id,
                 bytes_count=total_bytes)
        started = time.time()
        hasher = hashlib.sha256()
        received = 0
        # 逐片校验 Content-Range/长度并流式拼入整体摘要；不缓存整份结果到磁盘。
        for expected, part_info in zip(plan, manifest["parts"]):
            part_started = time.time()
            count = blob_get_range(http, part_info, total_bytes, hasher)
            received += count
            emit_log("DEBUG", "client.download.part", 0,
                     f"downloaded part {expected.part_number}/{len(plan)} range=ok",
                     task_id=cfg.task_id, bytes_count=count,
                     duration_ms=int((time.time() - part_started) * 1000))
        # 总字节数与整体 SHA-256 必须同时匹配清单，否则不确认并失败。
        if received != total_bytes:
            raise VerifyError("download byte count mismatch")
        digest = hasher.hexdigest()
        if not hmac.compare_digest(digest, manifest["total_sha256"]):
            emit_log("WARN", "client.download.verify_failed", EXIT_VERIFY,
                     "download total sha256 mismatch", task_id=cfg.task_id,
                     err="E_VERIFY: total sha256 mismatch")
            raise VerifyError("download total sha256 mismatch")
        # 只有校验全部通过才确认；确认成功后控制端消费 nonce，重放同一清单会被拒绝。
        ack = control_request(http, "POST", "/v1/download/ack", {
            "v": 1, "task_id": cfg.task_id, "nonce": manifest["nonce"],
            "total_sha256": digest, "bytes_read": received,
        })
        if ack.get("rc") != 0 or ack.get("err") != "E_OK":
            raise VerifyError("control did not confirm download ack")
        emit_log("INFO", "client.download.verified", 0,
                 f"download verified: bytes={received} sha256_prefix={digest[:8]}",
                 task_id=cfg.task_id, bytes_count=received,
                 duration_ms=int((time.time() - started) * 1000))
        return EXIT_OK


def run_client(cfg: Config, cli: Mapping[str, Any]) -> int:
    """按 `--action` 分派客户端上传或下载，并校验 `--payload-file` 组合合法性。"""
    # upload 必须有载荷文件；download 禁止携带载荷文件，避免误写或误读本地文件。
    if cfg.action == "upload":
        payload_file = cli.get("payload_file")
        if not isinstance(payload_file, str) or not payload_file:
            raise CardError(EXIT_ARG, "E_ARG", "--payload-file required for upload")
        return run_client_upload(cfg, payload_file)
    if cfg.action == "download":
        if "payload_file" in cli:
            raise CardError(EXIT_ARG, "E_ARG", "--payload-file not allowed for download")
        return run_client_download(cfg)
    raise CardError(EXIT_ARG, "E_ARG", "client action must be upload|download")
```
条件：见卡头前提；客户端上传要求本地只读载荷文件非空、上传期间不被并发改写；下载只在内存中校验摘要，不提供落盘选项；`blob_put`/`blob_get_range` 依赖 `requests` 与可用的 `<TLS_CA>` 控制端配置；完整流程要求控制端同时运行且测试账号桶可用。
检测/噪声：上传侧按 `<CHUNK_BYTES>` 产生连续 PUT（分片号 1..N），S3 访问日志与 CloudTrail 数据事件出现同键多片 `UploadPart`、随后一次 `CompleteMultipartUpload`，失败时出现 `AbortMultipartUpload`；下载侧产生带 `Range` 的多次 `GetObject`；客户端本地日志只有阶段/片号/字节数/耗时与摘要前 8 位，不含 URL、令牌或载荷内容。

### 13. 自检内存桩：FakeS3 的 multipart 与对象存储模拟

本段为 `--selftest` 提供纯标准库 `FakeS3`：记录 S3 方法调用与参数、模拟生命周期配置、创建/完成/中止分段上传、按预签名 URL 模拟客户端 PUT（返回带引号 MD5 形态 `ETag` 与 SHA-256 Base64 校验和）、保存结果对象与 `sha256` 元数据、模拟 `HeadObject`，并可注入 `fail_complete` 触发完成失败路径。它不联网、不写磁盘，不实现真实 AWS 签名，只验证本卡编排与校验逻辑。

```python
# presigned_multipart_channel.py 第 13/16 段：自检内存桩 FakeS3
class FakeS3Error(Exception):
    """自检桩异常：携带与 botocore 相同形状的 response 字典，供 s3_error_details 翻译。"""

    # 只保存 Error.Code 与 HTTPStatusCode，不包含请求 URL 或凭据。
    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.response = {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}


class FakeS3:
    """内存 S3 测试桩：记录调用、管理 multipart upload、对象与元数据，不访问网络。"""

    # lifecycle_days 为 None 模拟缺少生命周期；fail_complete 注入完成失败。
    def __init__(self, lifecycle_days: Optional[int] = 1):
        self.lifecycle_days = lifecycle_days
        self.uploads: dict[str, dict[str, Any]] = {}
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}
        self.calls: list[tuple[Any, ...]] = []
        self._sequence = 0
        self._urls: dict[str, tuple[str, dict[str, Any], int]] = {}
        self.completed: list[dict[str, Any]] = []
        self.aborted: list[str] = []
        self.fail_complete = False

    def get_bucket_lifecycle_configuration(self, Bucket: Optional[str] = None, **kwargs: Any) -> dict[str, Any]:
        """模拟生命周期读取：None 抛 404 NoSuchLifecycleConfiguration，否则返回一条规则。"""
        # 记录调用后按配置返回 1 天/其他天数规则或模拟缺失。
        self.calls.append(("get_bucket_lifecycle_configuration", {"Bucket": Bucket}))
        if self.lifecycle_days is None:
            raise FakeS3Error("NoSuchLifecycleConfiguration", 404)
        return {"Rules": [{"ID": "lab-abort", "Status": "Enabled", "Filter": {"Prefix": ""},
                           "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": self.lifecycle_days}}]}

    def create_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        """模拟 CreateMultipartUpload：校验 SSE-KMS/SHA256 关键参数并登记上传会话。"""
        # 记录调用参数；固定参数不符时抛 400，模拟 S3 拒绝非法请求。
        self.calls.append(("create_multipart_upload", dict(kwargs)))
        if (kwargs.get("ServerSideEncryption") != "aws:kms" or not kwargs.get("SSEKMSKeyId")
                or kwargs.get("ChecksumAlgorithm") != "SHA256"
                or not kwargs.get("Bucket") or not kwargs.get("Key")):
            raise FakeS3Error("InvalidArgument", 400)
        # 生成顺序 UploadId 并保存空的分片表。
        self._sequence += 1
        upload_id = f"fake-upload-{self._sequence:04d}"
        self.uploads[upload_id] = {"Bucket": kwargs["Bucket"], "Key": kwargs["Key"], "parts": {}}
        return {"UploadId": upload_id, "Bucket": kwargs["Bucket"], "Key": kwargs["Key"]}

    def generate_presigned_url(self, ClientMethod: str, Params: Optional[dict[str, Any]] = None,
                               ExpiresIn: Optional[int] = None, **kwargs: Any) -> str:
        """模拟预签名 URL 生成：校验方法参数，产出带占位 SigV4 查询串的 https URL 并登记映射。"""
        params = dict(Params or {})
        # 校验方法名、TTL 与必需参数；不生成真实 AWS 签名。
        if ClientMethod not in ("upload_part", "get_object"):
            raise FakeS3Error("InvalidArgument", 400)
        if isinstance(ExpiresIn, bool) or not isinstance(ExpiresIn, int) or ExpiresIn <= 0:
            raise FakeS3Error("InvalidArgument", 400)
        if not params.get("Bucket") or not params.get("Key"):
            raise FakeS3Error("InvalidArgument", 400)
        if ClientMethod == "upload_part":
            if not all(k in params for k in ("UploadId", "PartNumber")):
                raise FakeS3Error("InvalidArgument", 400)
        elif not isinstance(params.get("Range"), str) or not params["Range"].startswith("bytes="):
            raise FakeS3Error("InvalidArgument", 400)
        # 记录调用供自检断言 ExpiresIn 与 Params；URL 仅作测试映射，不含真实凭据。
        self.calls.append((ClientMethod, params, ExpiresIn))
        signature_source = json.dumps([ClientMethod, params, ExpiresIn], sort_keys=True, default=str)
        query = urllib.parse.urlencode({
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": "TESTLAB/fake",
            "X-Amz-Signature": hashlib.sha256(signature_source.encode("utf-8")).hexdigest(),
        })
        # 路径使用占位测试主机 127.0.0.1:9000；bucket/key 做 URL 转义。
        bucket = urllib.parse.quote(str(params["Bucket"]), safe="-._~")
        key = urllib.parse.quote(str(params["Key"]), safe="/-._~")
        url = f"https://127.0.0.1:9000/{bucket}/{key}?{query}"
        self._urls[url] = (ClientMethod, params, ExpiresIn)
        return url

    def fake_put(self, url: str, data: bytes) -> tuple[str, str]:
        """模拟客户端 PUT 到预签名 upload_part URL：保存分片并返回 ETag 与 SHA-256 Base64。"""
        # URL 必须由本桩签发，方法必须是 upload_part；upload_id 与 part 号必须合法。
        if url not in self._urls:
            raise FakeS3Error("AccessDenied", 403)
        method, params, _ttl = self._urls[url]
        if method != "upload_part":
            raise FakeS3Error("AccessDenied", 403)
        upload_id = str(params.get("UploadId", ""))
        upload = self.uploads.get(upload_id)
        if upload is None:
            raise FakeS3Error("NoSuchUpload", 404)
        if upload["Bucket"] != params.get("Bucket") or upload["Key"] != params.get("Key"):
            raise FakeS3Error("InvalidPart", 400)
        part_number = int(params.get("PartNumber", 0))
        if part_number < 1:
            raise FakeS3Error("InvalidArgument", 400)
        # ETag 用引号包裹的 32 位十六进制模拟单分片 MD5 形态；校验和为 SHA-256 Base64。
        etag = '"' + hashlib.md5(data).hexdigest() + '"'
        checksum = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
        upload["parts"][part_number] = {"body": bytes(data), "etag": etag, "checksum": checksum}
        return etag, checksum

    def complete_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        """模拟 CompleteMultipartUpload：核对每片 ETag/校验和，拼接对象并返回最终 ETag。"""
        # 记录调用；fail_complete 用于测试“完成后端失败 → 应用层 abort”。
        self.calls.append(("complete_multipart_upload", dict(kwargs)))
        if self.fail_complete:
            raise FakeS3Error("InternalError", 500)
        upload_id = str(kwargs.get("UploadId", ""))
        upload = self.uploads.get(upload_id)
        if upload is None:
            raise FakeS3Error("NoSuchUpload", 404)
        if upload["Bucket"] != kwargs.get("Bucket") or upload["Key"] != kwargs.get("Key"):
            raise FakeS3Error("InvalidPart", 400)
        parts = (kwargs.get("MultipartUpload") or {}).get("Parts") if isinstance(kwargs.get("MultipartUpload"), dict) else None
        if not isinstance(parts, list) or not parts:
            raise FakeS3Error("MalformedXML", 400)
        # 校验片号连续且服务端保存了对应分片，ETag 与 ChecksumSHA256 必须完全一致。
        numbers = [int(part.get("PartNumber", 0)) for part in parts if isinstance(part, dict)]
        if sorted(numbers) != list(range(1, len(numbers) + 1)):
            raise FakeS3Error("InvalidPartOrder", 400)
        for part in parts:
            number = int(part.get("PartNumber", 0))
            stored = upload["parts"].get(number)
            if stored is None or stored["etag"] != part.get("ETag") or stored["checksum"] != part.get("ChecksumSHA256"):
                raise FakeS3Error("InvalidPart", 400)
        # 按片号顺序拼接并保存对象与整体 SHA-256 元数据。
        body = b"".join(upload["parts"][number]["body"] for number in sorted(numbers))
        final_etag = '"' + hashlib.md5(body).hexdigest() + f'-{len(numbers)}"'
        final_checksum = base64.b64encode(hashlib.sha256(body).digest()).decode("ascii")
        self.objects[(upload["Bucket"], upload["Key"])] = {
            "body": body, "Metadata": {"sha256": hashlib.sha256(body).hexdigest()},
        }
        del self.uploads[upload_id]
        self.completed.append({"upload_id": upload_id, "key": upload["Key"], "bytes": len(body)})
        return {"ETag": final_etag, "ChecksumSHA256": final_checksum,
                "Bucket": upload["Bucket"], "Key": upload["Key"]}

    def abort_multipart_upload(self, **kwargs: Any) -> dict[str, Any]:
        """模拟 AbortMultipartUpload：删除上传会话并记录被中止的 UploadId。"""
        # 记录调用；不存在则模拟 NoSuchUpload，与真实 S3 一致。
        self.calls.append(("abort_multipart_upload", dict(kwargs)))
        upload_id = str(kwargs.get("UploadId", ""))
        if upload_id not in self.uploads:
            raise FakeS3Error("NoSuchUpload", 404)
        del self.uploads[upload_id]
        self.aborted.append(upload_id)
        return {}

    def put_result(self, bucket: str, key: str, data: bytes, sha256: Optional[str] = None) -> None:
        """自检辅助：直接放入结果对象及 `sha256` 元数据，模拟控制端预置的可下载对象。"""
        # 未显式提供摘要时按数据计算；用于验证下载清单与 Range 计划。
        self.objects[(bucket, key)] = {"body": bytes(data),
                                       "Metadata": {"sha256": sha256 or sha256_hex(data)}}

    def head_object(self, Bucket: Optional[str] = None, Key: Optional[str] = None, **kwargs: Any) -> dict[str, Any]:
        """模拟 HeadObject：返回对象长度、ETag 与元数据；不存在抛 404 NoSuchKey。"""
        # 记录调用并按 (Bucket, Key) 查找；返回副本避免调用方改动桩内元数据。
        self.calls.append(("head_object", {"Bucket": Bucket, "Key": Key}))
        obj = self.objects.get((str(Bucket), str(Key)))
        if obj is None:
            raise FakeS3Error("NoSuchKey", 404)
        body = obj["body"]
        return {"ContentLength": len(body), "Metadata": dict(obj.get("Metadata") or {}),
                "ETag": '"' + hashlib.md5(body).hexdigest() + '"'}
```
条件：仅 `--selftest` 使用；`FakeS3` 只在进程内存保存测试字节与调用记录，不访问真实 AWS、不写磁盘、不导入 `boto3`；测试数据使用固定合成字节，不含真实载荷或凭据。
检测/噪声：无网络与系统事件，不产生 CloudTrail、S3 访问日志或监听端口；仅自检结束时向 stdout 打印一行结果，`--selftest` 期间业务日志写入内存流不落盘。

### 14. 自检用例：配置、原语与控制端状态机

本段实现离线自检用例：`_make_test_config` 构造合法配置；`_selftest_config` 验证四层优先级、命令行/环境变量/JSON 错误分类、未知字段计数、严格 JSON 与非法配置拒绝；`_selftest_primitives` 验证分片计划边界、`Content-Range`、校验和/ETag 与预签名 URL 校验；`_selftest_control` 用 `FakeS3` 跑通上传清单签发、分片模拟 PUT、完成与对象落库、nonce 重放拒绝、大小不一致/期望摘要不符/过期/完成失败时的 abort、回收线程与下载清单/确认/过期路径。

```python
# presigned_multipart_channel.py 第 14/16 段：自检配置、原语与控制端状态机用例
def _make_test_config(**overrides: Any) -> Config:
    """构造通过校验的隔离靶场测试配置；overrides 覆盖指定字段，用于验证边界 TTL。"""
    # 全部为合成测试值；channel_token 仅用于进程内自检比较，不写入文件。
    cfg = Config(
        bucket=DEFAULT_BUCKET, prefix=DEFAULT_PREFIX, task_id=DEFAULT_TASK_ID,
        kms_key_id=DEFAULT_KMS_KEY_ID, url_ttl_sec=DEFAULT_URL_TTL_SEC,
        chunk_bytes=MIN_PART_BYTES, control_url=DEFAULT_CONTROL_URL,
        channel_token="lab-token-0123456789", tls_ca=DEFAULT_TLS_CA,
        tls_cert=DEFAULT_TLS_CERT, tls_key=DEFAULT_TLS_KEY, log_level="INFO",
    )
    for name, value in overrides.items():
        setattr(cfg, name, value)
    validate_config(cfg)
    return cfg


def _selftest_config() -> None:
    """自检四层配置优先级、错误分类、严格 JSON 与边界拒绝。"""
    # 四层优先级：CLI 覆盖环境变量，环境变量覆盖 JSON，JSON 覆盖默认值。
    env = {"CSKF_CHANNEL_TOKEN": "lab-token-0123456789", "CSKF_BUCKET": "env-bucket"}
    data = {"bucket": "json-bucket", "prefix": "jsonprefix", "url_ttl_sec": 900,
            "chunk_bytes": MIN_PART_BYTES, "channel_token": ""}
    cfg, unknown = build_config_from_parts({"bucket": "cli-bucket", "url_ttl_sec": "1200"}, env, data)
    assert cfg.bucket == "cli-bucket" and cfg.url_ttl_sec == 1200 and cfg.prefix == "jsonprefix"
    assert unknown == 0
    # 下载 TTL 恒短于上传 TTL：1200→300；最小允许 TTL 60→30。
    assert download_ttl_sec(cfg) == 300 and download_ttl_sec(cfg) < cfg.url_ttl_sec
    cfg_tight = _make_test_config(url_ttl_sec=60)
    assert download_ttl_sec(cfg_tight) == 30 and download_ttl_sec(cfg_tight) < 60
    # 缺少通道令牌按必填项缺失 E_ARG；JSON 字段类型不符按 E_VERIFY。
    try:
        build_config_from_parts({}, {}, {})
        raise AssertionError("missing token accepted")
    except CardError as exc:
        assert exc.short == "E_ARG" and exc.code == EXIT_ARG
    try:
        build_config_from_parts({}, env, {"url_ttl_sec": "900"})
        raise AssertionError("string int accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY" and exc.code == EXIT_VERIFY
    # 命令行数值非法归 E_ARG；环境变量数值非法归 E_VERIFY。
    try:
        build_config_from_parts({"chunk_bytes": "abc"}, env, {})
        raise AssertionError("bad cli int accepted")
    except CardError as exc:
        assert exc.short == "E_ARG"
    try:
        build_config_from_parts({}, {**env, "CSKF_URL_TTL_SEC": "x"}, {})
        raise AssertionError("bad env int accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    # 未知 JSON 字段只计数；环境变量桶名在无 CLI/JSON 时生效。
    cfg2, unknown2 = build_config_from_parts({}, env, {"unknown_field": 1})
    assert unknown2 == 1 and cfg2.bucket == "env-bucket"
    # 明文控制地址、非法桶名、过短令牌均按 E_ARG 拒绝。
    for cli, env2, data2 in (({}, env, {"control_url": "http://127.0.0.1:9443"}),
                             ({}, env, {"bucket": "Bad_Bucket"}),
                             ({}, {"CSKF_CHANNEL_TOKEN": "short"}, {})):
        try:
            build_config_from_parts(cli, env2, data2)
            raise AssertionError("invalid config accepted")
        except CardError as exc:
            assert exc.short == "E_ARG"
    # 严格 JSON：接受嵌套结构，拒绝重复键、BOM、NaN/Infinity、空串与尾随内容。
    assert strict_json_loads('{"a":{"b":[1,true,null]}}') == {"a": {"b": [1, True, None]}}
    for bad in ('{"a":1,"a":2}', "\ufeff{}", '{"n":NaN}', "", "{} trailing"):
        try:
            strict_json_loads(bad)
            raise AssertionError("bad json accepted")
        except CardError as exc:
            assert exc.short == "E_JSON"


def _selftest_primitives() -> None:
    """自检分片计划边界、Content-Range、校验和/ETag 与预签名 URL 校验。"""
    # 分片计划：两整片 + 1 字节末片；偏移连续且末片 end 落在最后一个字节。
    parts = plan_parts(2 * MIN_PART_BYTES + 1, MIN_PART_BYTES)
    assert [p.size for p in parts] == [MIN_PART_BYTES, MIN_PART_BYTES, 1]
    assert [p.start for p in parts] == [0, MIN_PART_BYTES, 2 * MIN_PART_BYTES]
    assert parts[-1].end == 2 * MIN_PART_BYTES
    assert plan_parts(1, MIN_PART_BYTES)[0].size == 1
    # 越界：10001 片、不足 5 MiB 分片、超过 5 TiB 对象均按 E_ARG 拒绝。
    for total, chunk in ((MAX_PARTS * MIN_PART_BYTES + 1, MIN_PART_BYTES),
                         (1, MIN_PART_BYTES - 1), (MAX_OBJECT_BYTES + 1, MAX_PART_BYTES)):
        try:
            plan_parts(total, chunk)
            raise AssertionError("invalid plan accepted")
        except CardError as exc:
            assert exc.short == "E_ARG"
    # Content-Range 精确匹配闭区间与总大小；错位/单位错/越界均拒绝。
    assert parse_content_range("bytes 0-1048575/1048576", 0, 1048575, 1048576) == (0, 1048575)
    for args in (("bytes 0-99/200", 0, 100, 200), ("items 0-100/200", 0, 100, 200),
                 ("bytes 0-100/201", 0, 100, 200), ("", 0, 100, 200)):
        try:
            parse_content_range(*args)
            raise AssertionError("bad Content-Range accepted")
        except VerifyError:
            pass
    # SHA-256 十六进制与严格 Base64 双向一致；篡改摘要或非严格 Base64 均拒绝。
    sample = b"lab-part"
    digest = sha256_hex(sample)
    b64 = base64.b64encode(hashlib.sha256(sample).digest()).decode("ascii")
    validate_checksum_consistency(digest, b64)
    for bad_hex, bad_b64 in ((digest, b64[:-1]), ("0" * 64, b64), (digest, f" {b64}")):
        try:
            validate_checksum_consistency(bad_hex, bad_b64)
            raise AssertionError("bad checksum accepted")
        except VerifyError:
            pass
    # ETag 必须带双引号且为 32 位十六进制。
    validate_etag('"' + hashlib.md5(sample).hexdigest() + '"')
    for bad_etag in (hashlib.md5(sample).hexdigest(), '"xyz"', '"' + "0" * 31 + '"'):
        try:
            validate_etag(bad_etag)
            raise AssertionError("bad etag accepted")
        except VerifyError:
            pass
    # 预签名 URL：接受 https + SigV4 查询参数；拒绝 http、userinfo、缺签名与 fragment。
    good_url = ("https://127.0.0.1:9000/bucket/key?X-Amz-Algorithm=AWS4-HMAC-SHA256"
                "&X-Amz-Credential=TESTLAB%2Ffake&X-Amz-Signature=" + "0" * 64)
    validate_presigned_url(good_url, "upload_part")
    for bad_url in ("http://127.0.0.1:9000/bucket/key?X-Amz-Credential=a&X-Amz-Signature=b",
                    "https://user:pass@127.0.0.1:9000/bucket/key?X-Amz-Credential=a&X-Amz-Signature=b",
                    "https://127.0.0.1:9000/bucket/key",
                    good_url + "#frag"):
        try:
            validate_presigned_url(bad_url, "upload_part")
            raise AssertionError("bad presigned url accepted")
        except VerifyError:
            pass


def _fake_upload_manifest(fake: FakeS3, manifest: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    """自检辅助：按清单分片调用 FakeS3.fake_put 模拟客户端 PUT，返回可提交的分片记录。"""
    # 顺序切片并核对每片长度，保证记录与清单计划一致。
    records: list[dict[str, Any]] = []
    offset = 0
    for part_info in manifest["parts"]:
        size = int(part_info["size"])
        chunk = payload[offset:offset + size]
        if len(chunk) != size:
            raise VerifyError("selftest payload shorter than manifest")
        etag, checksum = fake.fake_put(part_info["url"], chunk)
        records.append({"part_number": part_info["part_number"], "bytes": len(chunk),
                        "etag": etag, "sha256": sha256_hex(chunk), "checksum_sha256": checksum})
        offset += size
    if offset != len(payload):
        raise VerifyError("selftest payload longer than manifest")
    return records
```
```python


def _selftest_control() -> None:
    """自检控制端上传/下载状态机：清单、完成、重放、abort、过期、回收与下载确认。"""
    # 准备配置、FakeS3 与两片测试载荷（5 MiB + 1024 字节），全部只在内存中。
    cfg = _make_test_config()
    fake = FakeS3()
    state = ControlState(cfg, fake)
    # 生命周期检查：1 天通过，2 天与缺失规则均失败。
    assert check_bucket_lifecycle(fake, cfg.bucket) is True
    assert check_bucket_lifecycle(FakeS3(lifecycle_days=2), cfg.bucket) is False
    assert check_bucket_lifecycle(FakeS3(lifecycle_days=None), cfg.bucket) is False
    payload = b"A" * MIN_PART_BYTES + b"B" * 1024
    total = len(payload)
    upload_key = upload_object_key(cfg.prefix, cfg.task_id)
    # 签发上传清单：两片、nonce 合法、CreateMultipartUpload 关键参数与逐片 upload_part 调用正确。
    manifest = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    assert manifest["part_count"] == 2 and len(manifest["parts"]) == 2
    assert NONCE_RE.fullmatch(manifest["nonce"]) and manifest["upload_id"].startswith("fake-upload-")
    upload_calls = [call for call in fake.calls if call[0] == "upload_part"]
    assert len(upload_calls) == 2 and all(call[2] == cfg.url_ttl_sec for call in upload_calls)
    assert all(call[1]["Bucket"] == cfg.bucket and call[1]["Key"] == upload_key for call in upload_calls)
    create_calls = [call for call in fake.calls if call[0] == "create_multipart_upload"]
    assert create_calls and create_calls[0][1]["ServerSideEncryption"] == "aws:kms"
    assert create_calls[0][1]["SSEKMSKeyId"] == cfg.kms_key_id
    assert create_calls[0][1]["ChecksumAlgorithm"] == "SHA256"
    # 模拟客户端 PUT 并提交报告：完成成功、对象内容与上传字节一致、上传会话删除。
    records = _fake_upload_manifest(fake, manifest, payload)
    report = {"v": 1, "task_id": cfg.task_id, "nonce": manifest["nonce"],
              "upload_id": manifest["upload_id"], "total_bytes": total,
              "total_sha256": sha256_hex(payload), "parts": records}
    done = complete_upload(state, report)
    assert done["rc"] == 0 and done["err"] == "E_OK"
    assert fake.objects[(cfg.bucket, upload_key)]["body"] == payload
    assert not fake.uploads and len(fake.completed) == 1
    # 重放同一清单必须被拒绝（nonce 已消费）。
    try:
        complete_upload(state, report)
        raise AssertionError("replayed upload accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    # 分片大小与计划不符：拒绝并立即 abort 对应 UploadId。
    manifest2 = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    records2 = _fake_upload_manifest(fake, manifest2, payload)
    records2[0]["bytes"] = int(records2[0]["bytes"]) - 1
    try:
        complete_upload(state, {**report, "nonce": manifest2["nonce"], "upload_id": manifest2["upload_id"], "parts": records2})
        raise AssertionError("bad part size accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    assert manifest2["upload_id"] in fake.aborted
    # 期望分片摘要不符：拒绝并 abort。
    manifest3 = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    records3 = _fake_upload_manifest(fake, manifest3, payload)
    state.upload_jobs[cfg.task_id].expected_parts = ["0" * 64, "0" * 64]
    try:
        complete_upload(state, {**report, "nonce": manifest3["nonce"], "upload_id": manifest3["upload_id"], "parts": records3})
        raise AssertionError("expected digest mismatch accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    assert manifest3["upload_id"] in fake.aborted
    # 清单 TTL 过期：complete 返回 E_TIMEOUT 并 abort。
    manifest4 = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    state.upload_jobs[cfg.task_id].expires_at = time.time() - 1
    try:
        complete_upload(state, {"v": 1, "task_id": cfg.task_id, "nonce": manifest4["nonce"],
                                "upload_id": manifest4["upload_id"]})
        raise AssertionError("expired manifest accepted")
    except CardError as exc:
        assert exc.short == "E_TIMEOUT" and exc.code == EXIT_NET
    assert manifest4["upload_id"] in fake.aborted
    # CompleteMultipartUpload 服务端失败：返回 E_INTERNAL 并 abort。
    manifest5 = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    records5 = _fake_upload_manifest(fake, manifest5, payload)
    fake.fail_complete = True
    try:
        complete_upload(state, {**report, "nonce": manifest5["nonce"], "upload_id": manifest5["upload_id"], "parts": records5})
        raise AssertionError("complete failure accepted")
    except CardError as exc:
        assert exc.short == "E_INTERNAL" and exc.code == EXIT_NET
    finally:
        fake.fail_complete = False
    assert manifest5["upload_id"] in fake.aborted
    # 回收线程路径：过期 job 被 reap_expired 摘除并 abort。
    manifest6 = prepare_upload(state, {"v": 1, "task_id": cfg.task_id, "total_bytes": total})
    state.upload_jobs[cfg.task_id].expires_at = time.time() - 1
    reap_expired(state)
    assert manifest6["upload_id"] in fake.aborted and not state.upload_jobs
    # 下载：预置结果对象与 sha256 元数据，清单两片、TTL 更短、Range 闭区间正确。
    result_data = b"C" * (MIN_PART_BYTES + 123)
    result_key = download_object_key(cfg.prefix, cfg.task_id)
    result_sha = sha256_hex(result_data)
    fake.put_result(cfg.bucket, result_key, result_data, result_sha)
    dl = prepare_download(state, cfg.task_id)
    assert dl["total_bytes"] == len(result_data) and dl["total_sha256"] == result_sha and dl["part_count"] == 2
    assert dl["url_ttl_sec"] == download_ttl_sec(cfg) < cfg.url_ttl_sec
    get_calls = [call for call in fake.calls if call[0] == "get_object"]
    assert len(get_calls) == 2 and all(call[2] == dl["url_ttl_sec"] for call in get_calls)
    assert get_calls[0][1]["Range"] == f"bytes=0-{MIN_PART_BYTES - 1}"
    assert get_calls[1][1]["Range"] == f"bytes={MIN_PART_BYTES}-{len(result_data) - 1}"
    for part in dl["parts"]:
        assert part["range_header"] == f"bytes={part['start']}-{part['end']}"
        parse_content_range(f"bytes {part['start']}-{part['end']}/{len(result_data)}",
                            part["start"], part["end"], len(result_data))
    # 下载确认：正确摘要与字节数通过；重放被拒；字节数不符被拒；过期返回 E_TIMEOUT。
    ack = ack_download(state, {"v": 1, "task_id": cfg.task_id, "nonce": dl["nonce"],
                               "total_sha256": result_sha, "bytes_read": len(result_data)})
    assert ack["rc"] == 0
    try:
        ack_download(state, {"v": 1, "task_id": cfg.task_id, "nonce": dl["nonce"],
                             "total_sha256": result_sha, "bytes_read": len(result_data)})
        raise AssertionError("replayed ack accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    dl2 = prepare_download(state, cfg.task_id)
    try:
        ack_download(state, {"v": 1, "task_id": cfg.task_id, "nonce": dl2["nonce"],
                             "total_sha256": result_sha, "bytes_read": len(result_data) - 1})
        raise AssertionError("ack size mismatch accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
    dl3 = prepare_download(state, cfg.task_id)
    state.download_jobs[cfg.task_id].expires_at = time.time() - 1
    try:
        ack_download(state, {"v": 1, "task_id": cfg.task_id, "nonce": dl3["nonce"],
                             "total_sha256": result_sha, "bytes_read": len(result_data)})
        raise AssertionError("expired download ack accepted")
    except CardError as exc:
        assert exc.short == "E_TIMEOUT" and exc.code == EXIT_NET
    # 结果对象缺少 sha256 元数据时拒绝签发下载清单。
    fake.put_result(cfg.bucket, result_key, b"x")
    fake.objects[(cfg.bucket, result_key)]["Metadata"] = {}
    try:
        prepare_download(state, cfg.task_id)
        raise AssertionError("download without sha256 metadata accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"
```
条件：仅 `--selftest` 调用；全部使用进程内 `FakeS3` 与合成固定字节（约 10 MiB 内存），不访问 AWS、不打开端口、不写磁盘；依赖 Python 3.11+ 标准库的 `hashlib`、`base64`、`json`、`secrets` 与 `time`。
检测/噪声：无系统遥测；自检中 `FakeS3` 只记录内存调用；业务日志写入内存 `StringIO`，断言失败时仅向 `stderr` 打印一行 `self-check failed: E_*: ...`，不含 URL、令牌或载荷内容。

### 15. 日志格式自检、自检入口与命令行解析

本段实现 `_selftest_logging`（验证阈值过滤、固定/可选字段、单行 JSON 与脱敏断言）、`run_selftest`（依次运行配置、原语、控制状态机、日志四组断言，输出 `self-check ok`，失败恢复日志流与阈值后返回对应退出码）、`usage`/`USAGE_TEXT` 与 `parse_cli`（严格解析 `--role`/`--action`/`--payload-file`/`--config` 及配置覆盖选项，未知参数不回显可能含敏感值的完整原文，禁止 `--channel-token` 命令行注入）。

```python
# presigned_multipart_channel.py 第 15/16 段：日志自检、自检入口与命令行解析
def _selftest_logging() -> None:
    """自检 JSON Lines 日志：阈值过滤、固定/可选字段、时间戳形态与不含签名/令牌特征。"""
    # 临时保存并替换日志流与阈值，使用 try/finally 确保断言失败也恢复全局状态。
    global LOG_STREAM, LOG_LEVEL_THRESHOLD
    saved_stream, saved_level = LOG_STREAM, LOG_LEVEL_THRESHOLD
    buffer = io.StringIO()
    LOG_STREAM = buffer
    try:
        set_log_level("DEBUG")
        # DEBUG 阈值下写一条含可选字段的日志，用于校验 bytes/duration_ms 与 task_id。
        emit_log("DEBUG", "selftest.event", 0, "safe message", task_id=DEFAULT_TASK_ID,
                 bytes_count=12, duration_ms=3)
        # 提高到 WARN 后 INFO 事件必须被丢弃，只有 WARN 事件进入输出。
        set_log_level("WARN")
        emit_log("INFO", "selftest.hidden", 0, "should not appear")
        emit_log("WARN", "selftest.warn", 2, "warn message", err="E_TIMEOUT: sample")
    finally:
        LOG_STREAM, LOG_LEVEL_THRESHOLD = saved_stream, saved_level
    # 恰有两行且每行可被严格 JSON 解析。
    lines = [line for line in buffer.getvalue().splitlines() if line.strip()]
    assert len(lines) == 2
    first, second = strict_json_loads(lines[0]), strict_json_loads(lines[1])
    assert first["component"] == COMPONENT and first["session_id"] == ""
    assert first["task_id"] == DEFAULT_TASK_ID and first["rc"] == 0
    assert first["bytes"] == 12 and first["duration_ms"] == 3
    assert second["level"] == "WARN" and second["event"] == "selftest.warn"
    assert second["err"] == "E_TIMEOUT: sample"
    # 单行不超 4 KiB；日志中不含预签名查询参数或 Bearer 头特征。
    for line in lines:
        assert len(line.encode("utf-8")) <= 4096
        assert "X-Amz-Signature" not in line and "Bearer " not in line


def run_selftest() -> int:
    """运行全部离线自检断言；成功在 stdout 打印 self-check ok 并返回 0，失败返回对应退出码。"""
    # 整个自检期间业务日志写入内存流，避免把测试事件混入 stderr。
    global LOG_STREAM, LOG_LEVEL_THRESHOLD
    saved_stream, saved_level = LOG_STREAM, LOG_LEVEL_THRESHOLD
    LOG_STREAM = io.StringIO()
    LOG_LEVEL_THRESHOLD = LEVEL_NUM["INFO"]
    try:
        # 依次执行四组断言；任一组抛 CardError/AssertionError 即终止并报告。
        _selftest_config()
        _selftest_primitives()
        _selftest_control()
        _selftest_logging()
        print("self-check ok")
        return EXIT_OK
    except CardError as exc:
        # 受控错误输出短码与安全说明，不打印 URL 或令牌。
        print(f"self-check failed: {exc.short}: {clean_text(exc.detail)}", file=sys.stderr)
        return exc.code if exc.code in (0, 1, 2, 3, 4) else EXIT_VERIFY
    except Exception as exc:
        # AssertionError 等未预期失败只暴露异常类型名，便于判断但无敏感内容。
        print(f"self-check failed: unexpected {type(exc).__name__}", file=sys.stderr)
        return EXIT_VERIFY
    finally:
        # 恢复进入自检前的日志汇与阈值。
        LOG_STREAM, LOG_LEVEL_THRESHOLD = saved_stream, saved_level


USAGE_TEXT = """presigned multipart URL channel (R-C2X-127, authorized lab only)
  --selftest                     stdlib-only offline self-check; no network/disk writes
  --role control                 HTTPS control endpoint (boto3, test AWS account)
  --role client --action upload --payload-file <path>
  --role client --action download
  --config <file>                JSON config (CLI > CSKF_* > JSON > defaults)
  --log-level <L>                DEBUG|INFO|WARN|ERROR
  --bucket <name> --prefix <prefix> --task-id <16hex> --kms-key-id <id>
  --url-ttl-sec <60..3600> --chunk-bytes <>=5242880> --control-url <https://...>
  --tls-ca <pem> --tls-cert <pem> --tls-key <pem>
  environment: CSKF_CONFIG, CSKF_CHANNEL_TOKEN (secret), CSKF_BUCKET, CSKF_PREFIX,
               CSKF_TASK_ID, CSKF_KMS_KEY_ID, CSKF_URL_TTL_SEC, CSKF_CHUNK_BYTES,
               CSKF_CONTROL_URL, CSKF_TLS_CA, CSKF_TLS_CERT, CSKF_TLS_KEY, CSKF_LOG_LEVEL
  --help                         print this message
"""


def usage() -> None:
    """向 stdout 打印命令行用法；不读取配置、不访问网络、不输出任何令牌。"""
    # 直接写 stdout，避免经过业务日志流混入 JSON Lines。
    sys.stdout.write(USAGE_TEXT)


def parse_cli(argv: list[str]) -> dict[str, Any]:
    """解析命令行选项为合并前字典；未知参数/缺值/非法枚举抛 E_ARG，--help 打印后退出 0。"""
    # 构造“选项名→配置字段名”映射，复用 STR_FIELDS/INT_FIELDS 的第三项。
    option_fields: dict[str, str] = {}
    for name, (_env, _default, opt) in STR_FIELDS.items():
        option_fields[opt] = name
    for name, (_env, _default, opt) in INT_FIELDS.items():
        option_fields[opt] = name
    # 可取值选项集合：配置字段 + 专用选项；不包含 --channel-token。
    value_options = set(option_fields) | {"--config", "--role", "--action", "--payload-file"}
    cli: dict[str, Any] = {}
    index = 1
    while index < len(argv):
        arg = argv[index]
        # --help 提前退出；--selftest 必须单独出现，由 main 在入口处理。
        if arg == "--help":
            usage()
            raise SystemExit(0)
        if arg == "--selftest":
            raise CardError(EXIT_ARG, "E_ARG", "--selftest takes no other arguments")
        # 未知选项只回显匹配安全形状的选项名，防止把误传的令牌值写进日志。
        if arg not in value_options:
            safe_arg = arg if re.fullmatch(r"--[a-z0-9-]{1,40}", arg) else "<arg>"
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {safe_arg}")
        # 缺值立即报错，避免把下一个选项误当作值继续解析。
        if index + 1 >= len(argv):
            raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
        value = argv[index + 1]
        index += 2
        # 专用选项逐个校验枚举；配置字段原样字符串存入，由四层合并阶段转换。
        if arg == "--config":
            cli["config"] = value
        elif arg == "--role":
            if value not in ("control", "client"):
                raise CardError(EXIT_ARG, "E_ARG", "--role must be control|client")
            cli["role"] = value
        elif arg == "--action":
            if value not in ("upload", "download"):
                raise CardError(EXIT_ARG, "E_ARG", "--action must be upload|download")
            cli["action"] = value
        elif arg == "--payload-file":
            cli["payload_file"] = value
        else:
            cli[option_fields[arg]] = value
    return cli
```
条件：仅本机命令行使用；`--help` 不读取配置或证书；`--selftest` 必须作为唯一参数（`main` 检查），否则按 `E_ARG` 退出 1；`parse_cli` 不接收 `--channel-token`，令牌只从环境变量或配置文件注入。
检测/噪声：`--selftest` 只写 stdout 一行 `self-check ok`，失败只写一行 stderr；命令行推测 `--role control` 时会监听控制端口，`--role client` 时会连接 `<CONTROL_URL>`，未知参数在启动前失败，不产生网络事件。

### 16. 运行模式分派、入口与异常兜底

本段实现 `run_control_mode`（延迟导入 `boto3` 并创建测试账号 S3 客户端）与 `main`：先处理唯一参数 `--selftest`，再解析命令行、合并四层配置、设置日志阈值、校验 `--role`/`--action`/`--payload-file` 组合，记录不含令牌的 `config.loaded`，最后分派到控制端或客户端；`CardError` 输出 `fatal` 日志并按自带退出码返回 0–4，`KeyboardInterrupt` 记 `stop` 返回 0，未知异常只记类型名固定返回 2。

```python
# presigned_multipart_channel.py 第 16/16 段：运行模式分派、入口与异常兜底
def run_control_mode(cfg: Config) -> int:
    """控制端模式：延迟导入 boto3，创建测试账号 S3 客户端并进入 HTTPS 控制端点。"""
    # 顶层不导入 boto3；仅在控制端运行时导入，缺失按 E_VERIFY 退出 3。
    try:
        import boto3  # type: ignore
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "boto3 dependency missing") from exc
    # 使用 boto3 默认凭据链与区域配置（测试账号），不把密钥写入参数或日志。
    try:
        s3 = boto3.client("s3")
    except Exception:
        raise CardError(EXIT_NET, "E_INTERNAL", "boto3 client creation failed") from None
    return start_control_server(cfg, s3)


def main(argv: Optional[list[str]] = None) -> int:
    """程序入口：模式检查、配置合并、组合校验与分派；统一输出致命错误日志和退出码。"""
    # argv 缺省使用 sys.argv；转为 list 便于 --selftest 位置与长度检查。
    args = list(sys.argv if argv is None else argv)
    try:
        # --selftest 只允许单独出现，进入纯标准库离线自检，不读取配置或证书。
        if "--selftest" in args[1:]:
            if len(args) != 2:
                raise CardError(EXIT_ARG, "E_ARG", "--selftest takes no other arguments")
            return run_selftest()
        # 解析命令行并合并四层配置；--help 在 parse_cli 内打印用法后 SystemExit(0)。
        cli = parse_cli(args)
        cfg, unknown = build_config(cli)
        set_log_level(cfg.log_level)
        # 未知 JSON 字段只记数量与一次 WARN，不打印键名与值。
        if unknown:
            emit_log("WARN", "config.unknown", 0, f"ignored {unknown} unknown config fields")
        # 校验运行角色与动作组合：控制端不接 action/payload，客户端上传必须给载荷文件。
        role = cli.get("role", "")
        action = cli.get("action", "")
        if role not in ("control", "client"):
            raise CardError(EXIT_ARG, "E_ARG", "--role control|client required")
        if role == "control":
            if action or "payload_file" in cli:
                raise CardError(EXIT_ARG, "E_ARG", "control role takes no --action or --payload-file")
        else:
            if action not in ("upload", "download"):
                raise CardError(EXIT_ARG, "E_ARG", "client role requires --action upload|download")
            if action == "upload":
                payload_file = cli.get("payload_file")
                if not isinstance(payload_file, str) or not payload_file:
                    raise CardError(EXIT_ARG, "E_ARG", "--payload-file required for upload")
                validate_local_path(payload_file, "--payload-file")
            elif "payload_file" in cli:
                raise CardError(EXIT_ARG, "E_ARG", "--payload-file not allowed for download")
        # 写回运行模式，汇总有效配置与派生下载 TTL；只打印令牌长度，不打印令牌。
        cfg.role, cfg.action = role, action
        emit_log("INFO", "config.loaded", 0,
                 f"role={role} action={action or 'serve'} bucket={cfg.bucket} prefix={cfg.prefix} "
                 f"task_id={cfg.task_id} kms_key_id={cfg.kms_key_id} url_ttl_sec={cfg.url_ttl_sec} "
                 f"download_ttl_sec={download_ttl_sec(cfg)} chunk_bytes={cfg.chunk_bytes} "
                 f"control_url={cfg.control_url} log_level={cfg.log_level} "
                 f"channel_token_len={len(cfg.channel_token)}", task_id=cfg.task_id)
        # 按角色进入控制端服务或客户端上传/下载流程。
        if role == "control":
            return run_control_mode(cfg)
        return run_client(cfg, cli)
    except CardError as exc:
        # 受控错误保留原退出码与短码；detail 已在各抛出点保证不含 URL/令牌。
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        # 用户中断控制端/客户端时记 stop 并返回 0（控制端清理在 start_control_server finally）。
        emit_log("INFO", "stop", 0, "interrupted")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常只暴露类名，固定按远端/内部错误退出 2。
        emit_log("ERROR", "fatal", EXIT_NET, "unexpected exception", err=type(exc).__name__)
        return EXIT_NET


if __name__ == "__main__":
    # 脚本入口把 main 的 D02 退出码交给操作系统。
    sys.exit(main())
```
条件：见卡头前提；`--role control` 需 `boto3` 1.34+、测试账号凭据链、可读的 `<TLS_CERT>`/`<TLS_KEY>` 与桶读权限；`--role client` 需 `requests` 2.31+ 与可读 `<TLS_CA>`；`--selftest` 只需 Python 3.11+ 标准库，不依赖上述包与网络。
检测/噪声：进程启动会在命令行中暴露参数（因此不提供 `--channel-token`），在主机上产生 Python 进程创建与可能的控制端口监听；控制端 `config.loaded` 仅含令牌长度，客户端不监听端口；未预期异常日志只写异常类名，不写堆栈或含签名 URL 的请求对象。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不读证书、不联网 | 0 | `E_OK` |
| `--selftest` | 纯标准库运行配置/原语/控制状态机/日志断言，`stdout` 输出 `self-check ok`，不导入 `boto3`/`requests`、不联网、不写盘 | 0 | `E_OK` |
| 控制端正常启动与中断 | 核对生命周期 1 天规则 → 加载 TLS 1.2+ 证书 → 绑定回环端口 → 回收线程每 15 秒检查过期 job → Ctrl+C 中止活动上传并关闭监听 | 0 | `E_OK`（`lifecycle.checked`、`control.listen`、`control.stop`） |
| 上传完整成功 | 客户端申请清单（`CreateMultipartUpload` + 分片 `upload_part` URL）→ 按 `<CHUNK_BYTES>` PUT → 校验每片 `ETag` 与 `x-amz-checksum-sha256` → 上报总摘要与分片数组 → 控制端逐项校验后 `CompleteMultipartUpload` | 0 | `E_OK`（`manifest.upload`、`upload.completed`、`client.upload.done`） |
| 上传分片/片数/大小/摘要/ETag/Base64 校验不符或 `upload_id`/总大小不符 | 控制端消费 nonce、立即 `AbortMultipartUpload`，返回 400 `E_VERIFY`；客户端记 `fatal` 并退出 3；若客户端先遇本地 PUT 失败则尽力调用 `/v1/upload/abort` | 3 | `E_VERIFY`（`report.invalid`、`upload.aborted`） |
| 上传清单 TTL 过期或后台回收 | 请求路径或 reaper 摘除 job 并 `AbortMultipartUpload`；后续完成请求返回 409 `E_TIMEOUT`；客户端退出 2；桶生命周期 1 天兜底 abort 自身失败或进程崩溃 | 2 | `E_TIMEOUT`（`upload.expired`、`reaper.failed`） |
| `CompleteMultipartUpload` 服务端失败（5xx/权限/S3 拒绝） | 控制端立即调用 `AbortMultipartUpload` 并向上返回对应短码；客户端失败 | 2/3/4 | `E_INTERNAL`/`E_VERIFY`/`E_PERM`（`upload.abort_failed` 视 abort 结果） |
| 控制消息 nonce 未知/重放/不匹配 | 不消费现有正常 job；返回 400 `E_VERIFY`；若 job 已消费或过期则由 TTL/回收处理 | 3 | `E_VERIFY`（`nonce.rejected`） |
| 下载完整成功 | 控制端 `HeadObject` 读取长度与 `sha256` 元数据并签发 Range URL（更短 TTL）；客户端逐片校验 `206`/`Content-Range`/长度并计算整体 SHA-256，匹配后确认；控制端一次消费 nonce | 0 | `E_OK`（`manifest.download`、`client.download.verified`、`download.ack`） |
| 下载结果对象缺失/缺 `sha256` 元数据 | 控制端返回 404 `E_NOT_FOUND` 或 400 `E_VERIFY`；客户端退出 1 或 3 | 1/3 | `E_NOT_FOUND` / `E_VERIFY` |
| `Content-Range` 不符、返回 200 整对象、分片长度不符、整体 SHA-256 不符 | 客户端立即停止、不发送确认、按 `E_VERIFY` 退出 3；清单到期后服务端丢弃 job | 3 | `E_VERIFY`（`client.download.verify_failed`） |
| 预签名 URL 过期或签名不匹配（S3 403） | `SignatureDoesNotMatch` 归 `E_VERIFY`（3）；过期/拒绝归 `E_AUTH`（4）；不重定向、不泄漏 URL | 3/4 | `E_VERIFY` / `E_AUTH` |
| 控制端令牌缺失/错误 | 控制端返回 401 `E_AUTH`；客户端退出 4；日志只记方法/路径/对端地址 | 4 | `E_AUTH`（`request.rejected`） |
| 配置缺失令牌、格式/范围非法、显式配置不存在 | 启动前失败，不监听、不联网 | 1 | `E_ARG` |
| JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB；控制请求 JSON 非法/超 32 MiB/缺 `Content-Type` | 对应本地入口拒绝；控制端返回 400 `E_JSON`/`E_TYPE`/`E_FRAME` 或 413 `E_FRAME` | 3 | `E_JSON`/`E_TYPE`/`E_FRAME` |
| 环境变量数值或 JSON 字段类型不符 | 合并阶段拒绝，不启动 | 3 | `E_VERIFY` |
| 桶生命周期缺失或 `DaysAfterInitiation != 1` | 控制端启动前拒绝，不绑定端口 | 3 | `E_VERIFY` |
| 缺少 `boto3`（控制端）或 `requests`（客户端） | 运行模式延迟导入失败，不进入网络流程 | 3 | `E_VERIFY` |
| 证书/私钥/CA/配置/载荷读取被拒、控制端口绑定被拒 | 权限错误退出 4；证书/密钥加载或 PEM 无效退出 3 | 4/3 | `E_PERM` / `E_VERIFY` |
| 清单 TTL 到期（客户端本地判断）、网络超时、连接失败 | 客户端不继续分片；控制端 S3 网络错误归 `E_INTERNAL`（2）；本地超时 `E_TIMEOUT`（2）、连接错误 `E_NET`（2） | 2 | `E_TIMEOUT`/`E_NET`/`E_INTERNAL` |
| 分片流式读取时载荷文件被截断/增长 | 客户端在完成前检测到长度变化，停止并尽力 abort | 3 | `E_VERIFY` |

## 对应检测观测

以下观测按本卡静态实现与 AWS/S3 公开文档整理，**未在真实 AWS 账号实测**；规则名、阈值与告警关联**写卡时回填**到具体检测工程。证据状态保持 `文档核对`。

- **CloudTrail 数据事件（对象级）**：重点筛选 `eventSource = "s3.amazonaws.com"` 且 `requestParameters.bucketName` 为 `<BUCKET>` 的 `CreateMultipartUpload`、`UploadPart`、`CompleteMultipartUpload`、`AbortMultipartUpload`、`GetObject`（含 `REST.GET.OBJECT` 的 Range 读）、`HeadObject`。特征：同一 `requestParameters.key = <PREFIX>/tasks/<TASK_ID>` 短时间内连续多次 `UploadPart`（`partNumber` 1..N），随后恰好一次 `CompleteMultipartUpload`，失败/超时则出现 `AbortMultipartUpload`；另一对象 `<PREFIX>/results/<TASK_ID>` 出现连续分片 `GetObject` 与 `HeadObject`。`CreateMultipartUpload` 参数含 `x-amz-server-side-encryption: aws:kms`、`x-amz-server-side-encryption-aws-kms-key-id`（`<KMS_KEY_ID>`）与 `x-amz-checksum-algorithm: SHA256`；`CompleteMultipartUpload` 的 XML 含每片 `PartNumber`/`ETag`/`ChecksumSHA256`。`userIdentity` 为测试工作负载角色或受限 IAM 用户，可关联 `<PREFIX>` 前缀的 IAM 边界；若出现跨前缀或多桶访问则超出本卡最小权限基线。
- **S3 服务器访问日志**：字段 `operation`（`REST.PUT.PART`、`REST.POST.UPLOAD`、`REST.DELETE.UPLOAD`、`REST.GET.OBJECT`、`REST.HEAD.OBJECT`）、`key`、`request_uri`、`http_status`、`request_id`、`remote_ip`、`requester`、`user_agent`、`error_code`、`bytes_sent`、`total_time`、`range`。重点模式：① `403` 且 `error_code = SignatureDoesNotMatch`、`AccessDenied`（预签名 URL 过期或签名不符）；② 同一 `uploadId`（出现在 `request_uri` 查询串，日志侧应脱敏保存）由**多个来源 IP**收到 `PUT.PART`（泄漏/共享预签名 URL 的强信号）；③ `AbortIncompleteMultipartUpload` 生命周期触发的 `REST.DELETE.UPLOAD` 在 1 天后出现；④ `GET` 请求 `http_status = 206` 且 `range` 为连续闭区间，分片数等于上传清单计划；⑤ `request_uri` 中 `X-Amz-Credential`/`X-Amz-Signature` 不应进普通应用日志，检测侧只在受控审计桶内保留并脱敏。
- **客户端主机网络与代理观测**：客户端不读取系统代理（`trust_env=False`），在缺省代理的出站流量中会看到直连 S3 端点（`*.s3.*.amazonaws.com` 或测试账号端点）的 443/TCP 短连接，无法用量化代理日志覆盖；应结合端点 DNS 查询、ETW/Zeek TLS SNI 或防火墙出站日志识别「直接访问 S3 而从未调用控制端」的主机：本通道正常应同时出现到 `<CONTROL_URL>` 的 HTTPS `/v1/upload/prepare`、`/v1/upload/complete` 或 `/v1/download/prepare`、`/v1/download/ack`，若只有 S3 而从未访问控制端，可能是外部预签名 URL 被直接复用、配置泄漏或客户端被单独运行。Zeek/Suricata 侧关注同一主机到 S3 的 `PUT`/`GET`（HTTP over TLS 通常不可见 URI，需依赖 DNS/SNI、包长周期、TLS 流元数据与云侧日志关联）；若测试环境使用可解密代理或 S3 VPC Endpoint Flow Logs，可按 `bytes`、`packets`、`duration` 与连续分片连接数关联。
- **控制端点访问观测**：控制端监听 `<CONTROL_URL>` 端口，TLS 1.2+ 短连接；若部署同时采集主机 `ss`/进程审计、systemd/NSSM 服务日志或 Python 进程命令行，可见 `--role control`、`--config`、`--bucket` 等参数，但不会出现 `--channel-token`；HTTPS 请求路径仅含 `/v1/upload/prepare`、`/v1/upload/complete`、`/v1/upload/abort`、`/v1/download/prepare`、`/v1/download/ack`，Bearer 头在传输加密内；自产日志无 URL/令牌，需以控制端进程启动记录、监听端口与 host 防火墙日志补足。客户端日志若出现 `control.request` DEBUG 仅有方法/路径/状态/耗时，没有 URL。
- **KMS 审计**：在测试账号 CloudTrail 管理/数据事件中核对 `<KMS_KEY_ID>` 的 `Decrypt`（`HeadObject`/`GetObject` 解密对象时由 S3 代理调用）与 `GenerateDataKey`（`CreateMultipartUpload`/`CompleteMultipartUpload` 加密时）；若出现对非 `<KMS_KEY_ID>` 的 KMS 调用、或授权外主体调用，属于越权或凭据扩散线索。缺少 `kms:Decrypt`/`GenerateDataKey` 时表现为 403 `AccessDenied`/`KMS.AccessDeniedException`，应与签名错误区分。
- **跨源与异常行为线索**：同一 `UploadId` 的多 IP 上传、同一 nonce 的重复 `complete`/`ack`（控制端 400 `E_VERIFY` 与 `nonce.rejected`）、客户端 `403 SignatureDoesNotMatch`/过期 URL、分片数与清单不符、上传后未 `Complete` 却长期残留（由 1 天生命周期 `AbortIncompleteMultipartUpload` 清理）、`CompleteMultipartUpload` 与 `AbortMultipartUpload` 交替出现；这些事件应同时回放 CloudTrail、S3 服务器访问日志、VPC 流日志与主机 EDR/进程树，避免只凭单侧日志定性。
- **ATT&CK 映射**：`T1567.002`（Exfiltration Over Web Service: Exfiltration to Cloud Storage，云存储外传；`<PREFIX>/tasks/<TASK_ID>` 分片上传与结果对象读取）与 `T1102.002`（Web Service: Bidirectional Communication，双向通信；控制端清单/预签名能力与客户端 PUT/GET 分片往返）作为编号回填；机制与协议对照可链 [S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md) 的检测观测、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)；本卡未编写成品 Sigma/Suricata 规则，规则名与阈值**写卡时回填**。

## 清理与回滚

本卡只做静态阅读与本机内存自检，未改动真实 AWS 账号或系统；以下步骤用于在隔离靶场验证后清除服务端、客户端与本地测试状态：

- **准备与隔离**：控制端只在一台一次性隔离虚拟机/容器中运行，使用测试 AWS 账号与专用 `<BUCKET>`，桶策略只允许工作负载角色对 `<PREFIX>/*` 操作；记录运行前桶内对象列表与生命周期配置（`aws s3api get-bucket-lifecycle-configuration --bucket <BUCKET>`），只测试合成内容，不上传真实敏感数据。
- **停止控制端与客户端**：向控制端终端发送 `Ctrl+C`（触发 `control.stop` 并中止活动上传 job）；确认监听端口释放（`ss -lntp | grep :9443` 或 `netstat -ano | findstr :9443` 无输出）；确认无残留 `presigned_multipart_channel.py --role control/client` 进程，只清理本次测试进程，不执行宽泛 `pkill`。
- **清理未完成分片与测试对象**：核对桶内是否残留 multipart upload（`aws s3api list-multipart-uploads --bucket <BUCKET> --prefix <PREFIX>/`）；若控制端异常退出留下记录，用 `aws s3api abort-multipart-upload --bucket <BUCKET> --key <KEY> --upload-id <UPLOAD_ID>` 逐条中止（或等待 1 天生命周期规则），并核对列表为空；删除本次测试对象 `<PREFIX>/tasks/<TASK_ID>`、`<PREFIX>/results/<TASK_ID>` 及测试前缀下的其他合成对象（若测试前有同名对象，先用版本控制版本 ID 或备份恢复，避免误删用户数据）。若改动过桶生命周期，用运行前保存的配置恢复或按测试方案删除仅本次添加的规则。
- **轮换与删除凭据**：测试结束后删除临时 `CSKF_CHANNEL_TOKEN`（当前 shell `unset CSKF_CHANNEL_TOKEN`，PowerShell `Remove-Item Env:CSKF_CHANNEL_TOKEN`），如曾写入未入库配置则删除该文件；重新生成新的 32 位测试令牌供下一轮；若测试用 IAM 角色/用户为临时创建，按测试账号最小权限策略删除其访问密钥或角色，不残留长期凭据；确认仓库与临时目录没有含令牌的 `cskf.json`、shell 历史或日志。
- **删除本地测试产物**：删除 `-m py_compile` 产生的 `__pycache__/`、重定向的 stderr 日志、测试证书私钥（`<TLS_KEY>` 若为临时生成）与任何导出的 `cskf.json`；核对仓库中只新增本 Markdown 文件，无二进制、证书私钥、载荷、状态文件或日志残留。
- **恢复系统与复验**：若为测试导入了自签 CA 到系统信任库，删除该 CA 证书（Windows `certmgr.msc`/`certutil -delstore`，Linux 更新 `/usr/local/share/ca-certificates` 并 `update-ca-certificates` 后移除测试文件）；若创建了临时防火墙规则/出站放行，删除并核对 `iptables -L`/Windows 防火墙规则无本次测试条目；最后重新运行 `python3 -B presigned_multipart_channel.py --selftest` 确认离线自检仍通过，并确认 `list-multipart-uploads` 为空、对象列表与生命周期配置恢复到测试前状态。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-127 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`cloud/` 分区；本次按限制只写卡文件，未改 README 与交接表）。
- 相邻对照：[S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md)（同一云存储主题下的 S3 对象/SQS 轮询实现，提供 S3 IAM、生命周期、错误翻译与自检桩写法参照）、[云 SaaS 轮询通道](../channel/云SaaS轮询.md)、[HTTP 接触点服务](../caldera/HTTP接触点服务.md)（卡头/代码单元/收尾结构参照）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[检测响应/免杀与终端规避代码卡 Ekko 计时器](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（新版格式与收尾四节范例）。

### 官方文档、标准与外部资料（核对日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Amazon S3 User Guide：Uploading and copying objects using multipart upload | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html> | multipart 分片数上限 10000、非末片最小 5 MiB、单片最大 5 GiB、对象上限 5 TiB、`CreateMultipartUpload`/`UploadPart`/`CompleteMultipartUpload`/`AbortMultipartUpload` 语义 |
| Amazon S3 API Reference：CreateMultipartUpload | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_CreateMultipartUpload.html> | `ServerSideEncryption=aws:kms`、`SSEKMSKeyId`、`ChecksumAlgorithm` 参数与 KMS 权限要求 |
| Amazon S3 API Reference：CompleteMultipartUpload | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_CompleteMultipartUpload.html> | `MultipartUpload.Parts` 的 `ETag`/`PartNumber`/`ChecksumSHA256` 字段与错误码（`InvalidPart`、`InvalidPartOrder`、`EntityTooSmall`） |
| Amazon S3 API Reference：AbortMultipartUpload | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_AbortMultipartUpload.html> | 中止未完成上传与 `NoSuchUpload` 语义 |
| Amazon S3 API Reference：UploadPart | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_UploadPart.html> | `x-amz-checksum-sha256` 响应头与 `ETag` 返回；分片最小 5 MiB |
| Amazon S3 API Reference：GetObject（Range） | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html> | `Range: bytes=first-last` 与 `206 Partial Content`、`Content-Range` 响应头 |
| Amazon S3 User Guide：Using presigned URLs / Sharing objects using presigned URLs | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html> | 预签名 URL 为短期 bearer 能力、`ExpiresIn`/`X-Amz-Expires`、签名 URL 保守分发（不写日志/不过度暴露） |
| Amazon S3 User Guide：Aborting incomplete multipart uploads using a bucket lifecycle rule | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpu-abort-incomplete-mpu-lifecycle-config.html> | `AbortIncompleteMultipartUpload.DaysAfterInitiation` 最小 1 天、Bucket Lifecycle 规则条件 |
| AWS CloudTrail User Guide：Logging data events for Amazon S3 | <https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html> | S3 对象级数据事件与 `CreateMultipartUpload`/`UploadPart`/`CompleteMultipartUpload`/`AbortMultipartUpload`/`GetObject` 记录范围 |
| AWS IAM / KMS：kms:GenerateDataKey、kms:Decrypt | <https://docs.aws.amazon.com/kms/latest/developerguide/kms-api-permissions-reference.html> | SSE-KMS 写入需 `GenerateDataKey`、读取需 `Decrypt`；权限不足表现为 403 |
| RFC 9110 HTTP Semantics | <https://www.rfc-editor.org/rfc/rfc9110> | `Range`、`Content-Range`、`206 Partial Content`、`416 Range Not Satisfiable` 与 HTTP 状态语义 |
| RFC 8259 JSON | <https://www.rfc-editor.org/rfc/rfc8259> | 严格 JSON 语法（不允许 NaN/Infinity、重复键与 BOM） |
| boto3 Docs：S3 generate_presigned_url / create_multipart_upload | <https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3/client/generate_presigned_url.html> ；<https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3/client/create_multipart_upload.html> | `generate_presigned_url(ClientMethod, Params, ExpiresIn)` 与 multipart 参数形态；`boto3` 1.34+ API 兼容性 |
| Requests：Session / Advanced Usage | <https://requests.readthedocs.io/en/latest/user/advanced/> ；<https://requests.readthedocs.io/en/latest/user/quickstart/> | Session 头合并、`trust_env`、超时、重定向与 TLS `verify` 参数 |
| MITRE ATT&CK：T1567.002、T1102.002 | <https://attack.mitre.org/techniques/T1567/002/> ；<https://attack.mitre.org/techniques/T1102/002/> | Exfiltration Over Web Service: Exfiltration to Cloud Storage；Web Service: Bidirectional Communication（编号与名称仅作出处标注） |

### 许可

本卡文字与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 AWS、Amazon S3、AWS KMS、CloudTrail、boto3、Python、Requests 等产品名称、API 名称、错误码、RFC 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件的使用遵守其原许可。示例中的 `127.0.0.1`、`9443`、`cskf-lab-bucket`、`cskf-lab`、`0f1e2d3c4b5a6978`、`alias/cskf-lab-objects`、`lab-token-0123456789`、合成载荷与摘要均为隔离靶场或虚构测试值，不含真实 AWS 账号、域名、IP、KMS 密钥、预签名 URL、令牌与凭据。

取得日期：2026-12-23。
