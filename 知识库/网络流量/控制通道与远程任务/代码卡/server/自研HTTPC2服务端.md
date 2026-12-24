# 自研 HTTP C2 服务端（R-C2X-95）
语言/运行时：Go 1.22+（标准库 `net/http`、`crypto/tls`、`crypto/x509`、`encoding/json`、`crypto/rand`、`crypto/subtle`、`crypto/hmac`） ｜ 平台与架构：Linux/Windows 服务端（仅回环或隔离靶场网段监听） ｜ 依赖与版本：Go 1.22+ 标准库（无第三方模块）、OpenSSL 3.2+（生成令牌示例，核对按 3.5 LTS）、curl 8.x（自检请求） ｜ 前提与权限：仅已授权隔离靶场；`<LISTEN_ADDR>` 为回环或私网 IP 字面量，端口绑定 <1024 需管理员/root；`<OPERATOR_TOKEN>` 与 `<AGENT_TOKEN_SEED>` 从环境变量或未入库配置文件提供；自签测试证书仅本地生成，不连接外部主机 ｜ 动作：`POST /register` 收 `agent_id`/`hostname`/`arch` 生成 `session_id` 与 `session_token` 写 `sessions` 表 → `GET /poll` 以 `Authorization: Bearer` 加 `crypto/subtle.ConstantTimeCompare` 校验并从 `tasks[session_id]` 取队首或回 `204` → `POST /result` 校验令牌后记录 `task_id`/`output`/`exit_code` 并置任务完成、结果写本地 JSON 文件 → `POST /task` 以操作员令牌入队并分配 `task_id`；共享状态用 `sync.Mutex` 保护，`net/http.Server` 设 `ReadHeaderTimeout`/`ReadTimeout`/`WriteTimeout` 与 `Shutdown(ctx)`，`crypto/x509` 生成自签 CA 与服务端证书，`MinVersion: tls.VersionTLS13` ｜ 占位符：`<LISTEN_ADDR>`、`<C2_PORT>`、`<OPERATOR_TOKEN>`、`<AGENT_TOKEN_SEED>`、`<SESSION_TOKEN>`、`<POLL_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<RESULTS_FILE>`、`<CONFIG_FILE>`、`<SESSION_ID>`、`<TASK_ID>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-95 的完整可构建 Go 单文件教学实现，源文件保存为 `自研HTTPC2服务端.go`（UTF-8 无 BOM）。程序在隔离靶场或本机回环上启动一个只提供 HTTPS 的 HTTP C2 服务端，按需求行复现最小调用链：`POST /register` 校验 `agent_id`/`hostname`/`arch` 后用 `crypto/rand` 生成 16 位十六进制 `session_id`，用 `crypto/hmac`+`crypto/sha256` 从 `<AGENT_TOKEN_SEED>` 派生 32 位十六进制 `session_token`，写入内存 `sessions` 表并返回；`GET /poll` 用 `Authorization: Bearer` 取令牌，对 SHA-256 摘要调用 `crypto/subtle.ConstantTimeCompare` 恒定时间校验，通过则从 `tasks[session_id]` 切片队列取队首任务返回 JSON，队列为空返回无响应体的 `204`；`POST /result` 再校验会话令牌，按 `task_id` 定位任务、记录 `output`/`exit_code`、置任务 `completed`，把结果追加进本地 JSON 文件（临时文件 + 原子重命名）；`POST /task` 用独立 `<OPERATOR_TOKEN>` 鉴权，为指定会话创建 `task_id` 并入队。所有共享状态由单个 `sync.Mutex` 保护；`net/http.Server` 显式设置 `ReadHeaderTimeout`、`ReadTimeout`、`WriteTimeout`、`IdleTimeout`，收到 `SIGINT`/`SIGTERM` 时调用 `Shutdown(ctx)` 优雅退出；TLS 使用本地 `crypto/x509` 生成的自签测试 CA 与服务端证书，`tls.Config.MinVersion` 固定 `tls.VersionTLS13`。

用途是让防守方与学习者在离线隔离环境中观察 HTTP C2 服务端的注册、轮询、取值、回传与操作端入队行为，并对照服务端日志、`sessions`/`tasks`/结果 JSON 记录、TLS 指纹与网络流量特征验证检测规则。程序不执行任何任务命令（`command`/`args` 只是 JSON 字符串，由配套代理端解读），不连接外部主机，不提供真实域名、公网 IP、令牌、凭据与真实证书；所有示例值（`127.0.0.1`、`8443`、`lab-win01`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978`）均为隔离靶场虚构值。

与配套文档的关系：令牌、信封、分片与表字段的公共口径按 [API契约](API契约.md)（R-C2X-D04）与 [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）；配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡直接落实需求行 R-C2X-95 的简化教学口径：`GET /poll`、`POST /task`、注册字段 `agent_id`/`hostname`/`arch`、结果字段 `task_id`/`output`/`exit_code`；与 D04 的差异（D04 把 `/poll` 定义为 `POST`、操作端入队为 `/operator/tasks`、注册字段为 `implant_id` 等并带 D03 信封与任务租约/分片）在本卡「调用链关键约定与易错点」第 10 条逐项列出，未擅自改写 D04。配套代理卡为 [HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01），其 D04 信封口径与本卡简化口径之间的字段映射也列在同一处。本卡证据状态为 `文档核对`：只静态编写并对照 Go 标准库文档与库内 D02/D03/D04，未编译、未启动服务端、未采集实机事件；卡内提供 `--selftest` 离线自检，写卡时未运行，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **注册与令牌派生**。`POST /register` 收独立 JSON 对象 `{agent_id, hostname, arch}`（不是 D03 信封），校验 `agent_id` 为 1–64 位 `[A-Za-z0-9._-]`、`hostname` 为 1–255 字符且无控制字符、`arch` 为 1–16 位小写 `[a-z0-9_-]`；同 `agent_id` 再次注册复用原 `session_id` 与令牌（对应 D04 同 `implant_id` 复用 `sid` 的策略），只更新 `hostname`/`arch`/`last_seen`。`session_id` 来自 `crypto/rand` 8 字节的 16 位小写十六进制；`session_token` 由 `HMAC-SHA256(<AGENT_TOKEN_SEED>, session_id)` 取前 32 位十六进制得到，服务端只在内存保存令牌的 SHA-256 摘要（`TokenDigest`），不保存明文令牌也不写日志。服务端重启后内存 `sessions` 丢失，代理需重新注册（教学卡不做会话持久化）；`<AGENT_TOKEN_SEED>` 必须 16–256 字符，泄露即等于可离线枚举会话令牌，靶场结束轮换。
2. **`GET /poll` 的鉴权与恒定时间比较**。请求头必须恰好一个 `Authorization: Bearer <SESSION_TOKEN>`，方案名不区分大小写，令牌字符集按 `[A-Za-z0-9._~-]{16,256}` 校验；缺失、重复、格式不符或令牌不匹配返回 `401` 且带 `WWW-Authenticate: Bearer realm="cskf"`，响应体是 D03 `error` 信封（`rc=4`、`err="E_AUTH"`）。服务端先对收到的令牌算 SHA-256，再与各会话保存的 `TokenDigest` 用 `crypto/subtle.ConstantTimeCompare` 比较，且逐个会话都执行比较，不用普通字符串相等或按长度提前返回；`LookupByToken` 命中后更新 `last_seen`。注意 `/register` 按需求行不要求 Bearer（引导注册），与 D04 要求 `/register` 也带 Bearer 不同，已列入第 10 条。
3. **`tasks[session_id]` 队列与状态机**。每个会话在 `tasks` 表中有独立 FIFO 切片 `[]*Task`，所有任务另存 `all[task_id]` 便于 `/result` 定位。`POST /task` 只创建 `state="pending"` 任务并追加到切片尾部；`GET /poll` 弹出队首 `pending` 任务，置 `state="delivered"` 并记 `delivered_at`，队列空或只剩已投递任务时返回 `204` 无响应体、无 `Content-Type` 与 `Content-Length`（RFC 9110 §15.3.5）。`POST /result` 只接受 `delivered` 状态的任务：`pending` 未投递返回 `409 E_TIMEOUT`（冲突类），未知 `task_id` 返回 `404 E_NOT_FOUND`，属于其他会话返回 `401 E_PERM`，已 `completed` 的重复回传按幂等处理返回 `200` 且 `duplicate=true`、不重复写结果文件。教学卡不做租约超时重投与分片重组（D04 第 5、6 节），对应扩展点已注明。
4. **会话令牌与操作员令牌分离**。`/register`、`/poll`、`/result` 走会话令牌（由种子派生，按会话不同），`/task` 走 `<OPERATOR_TOKEN>`（配置值直接比较 SHA-256 摘要，同样用 `ConstantTimeCompare`）；两者互不替代，拿会话令牌调 `/task` 或拿操作员令牌调 `/poll` 都得到 `401 E_AUTH`。令牌不写入日志、响应体错误说明与结果文件；`/register` 响应体需要把 `session_token` 交给代理一次，属协议必需，日志只记 `session_id`。
5. **请求校验顺序与错误码**。每个端点按「方法/路径 → `Authorization` → `Content-Type: application/json` → 请求体大小 → UTF-8/BOM/重复键/顶层对象/字段类型 → 字段范围 → 状态查询」逐层校验；请求体按 `Content-Length` 与实际读取字节双重限制为 `<MAX_FRAME>`（默认 1 MiB，硬上限 4 MiB），超限读前或超限即回 `413 E_FRAME`，空请求体或 JSON 畸形回 `400 E_JSON`，媒体类型不对回 `400 E_TYPE`，字段类型不符/缺失/越界回 `400 E_ARG`。错误响应统一为 D03 `error` 信封（`v=1`、`type="error"`、`sid`/`tid`、`seq=0`、`total=1`、`enc="utf8"`、`ts`、`rc`、`err`、`data` 单行 ≤256 字符），不使用 `200` 承载错误；`E_PERM` 与 `E_AUTH` 按 D02 均映射 `401`，`E_TIMEOUT`/`E_FRAG` 映射 `409`，`E_INTERNAL` 映射 `503`。
6. **结果落盘与原子替换**。`POST /result` 成功后把 `{task_id, session_id, agent_id, exit_code, output, completed_at}` 追加到内存 `results`，再把整个数组 `json.MarshalIndent` 写入同目录临时文件（`0600`）、`Sync()`、`Close()` 后 `os.Rename` 替换 `<RESULTS_FILE>`；写盘或重命名失败返回 `E_PERM`（权限不足）或 `E_INTERNAL`，且任务保持 `delivered` 状态以便代理重试，不产生半截结果。启动时若 `<RESULTS_FILE>` 已存在则先校验 UTF-8/BOM/重复键并解析为 `[]ResultRecord`，损坏或权限不足拒绝启动。结果文件只含本地 JSON 记录，不写二进制、不写会话令牌；`output` 单条上限 512 KiB，写入前做 UTF-8 校验。
7. **`sync.Mutex` 与并发边界**。`Store.mu` 保护 `sessions`、`tasks`、`all`、`results` 与结果文件写入，所有读写都在锁内完成并把结构体复制出锁（`Session`、`Task` 副本），避免 Handler 持指针跨锁访问；`Register` 同 `agent_id` 查重与插入、`Enqueue` 生成不重复 `task_id`、`PopTask` 出队、`CompleteTask` 状态迁移与落盘都在同一把锁内，因此并发注册同一 `agent_id` 不会产生两个会话，并发轮询不会取到同一任务。`net/http` 每请求一个 goroutine，日志器另有自己的 `sync.Mutex` 保护写文件，避免与 Store 锁互相嵌套（日志在 Store 锁之外调用）。
8. **TLS 1.3 与自签证书**。`loadOrCreateTLS` 在 `<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 三者都不存在时用 `crypto/x509` 本地生成 ECDSA P-256 测试 CA（`IsCA=true`、`KeyUsageCertSign`）与服务端叶证书（`ExtKeyUsageServerAuth`、SAN 含 `localhost`、`127.0.0.1`、`::1`，私网监听地址也加入 IP SAN），CA/证书写 `0644`、私钥写 `0600`；三者齐全时只加载与解析校验，不覆盖；只存在一部分返回 `E_VERIFY` 拒绝启动，避免混用新旧材料。`tls.Config` 固定 `MinVersion: tls.VersionTLS13`，不提供降级开关；Go 标准库 `http.Server` 在 TLS 下自动协商 HTTP/2。证书与私钥不提交入库、不写日志；`<TLS_CA>` 供配套代理或 curl `--cacert` 校验，具体导入/校验方式见 [自签测试 CA 与证书校验覆盖](../transport/自签测试CA与校验.md)。
9. **`net/http.Server` 超时、优雅退出与日志**。服务端显式设置 `ReadHeaderTimeout: 5s`、`ReadTimeout: 10s`、`WriteTimeout: 15s`、`IdleTimeout: 60s`，防止慢速头/慢体占满连接；收到 `os.Interrupt`/`SIGTERM` 后用 5 秒 `context.WithTimeout` 调 `Shutdown(ctx)`，超时则 `Close()` 并返回退出码 2（`E_TIMEOUT`），正常退出返回 0。`net.Listen` 失败按错误内容区分端口占用（退出码 2，`E_NET`）与权限不足（退出码 4，`E_PERM`）。`http.Server.ErrorLog` 接到 JSON Lines 日志器，TLS 握手错误等标准库输出记为 `http.server_error`，不污染 stderr 格式。
10. **与 D04/配套代理的字段映射与已知简化**。需求行与 D04 的差异：`/poll` 本卡为 `GET` 无请求体，D04 为 `POST` + `beacon` 信封；入队本卡为 `POST /task`，D04 为 `POST <URI>/operator/tasks`；注册本卡字段 `agent_id`/`hostname`/`arch` 且不要求 Bearer，D04 为 `v`/`implant_id`/`hostname`/`username`/`os`/`arch`/`pid` 且要求 Bearer；本卡任务响应为 `{task_id, command, args, timeout_s}`，D04 为 `task` 信封内 `data.command`/`args`/`timeout_s`；本卡结果请求为 `{task_id, output, exit_code}`，D04 为 `result` 信封 `rc`/`err`/`data` 与 `ack` 回执。本卡未实现 D04 的 `<URI>` 前缀、任务租约（`lease_seconds`/`max_attempts`）、长轮询 `?wait=`、`429` 轮询最小间隔、结果分片重组与 `/operator/sessions` 查询；这些是需求行 R-C2X-95 明确限定范围之外的内容，按 D04 另行成卡或在 D08 组装时适配。`<POLL_INTERVAL>` 在本卡只随注册响应返回给代理，服务端不据此限流；代理侧按 `interval ×（1 ± jitter/100）` 休眠由配套卡实现。

## 配置、占位符与日志

占位符按 D02 第 2 节命名，只列本卡用到的项。`<LISTEN_ADDR>`、`<OPERATOR_TOKEN>`、`<AGENT_TOKEN_SEED>`、`<POLL_INTERVAL>`、`<RESULTS_FILE>` 是需求行 R-C2X-95 指定或本卡必需但未登记进 D02 固定表的占位符，沿用同一四层注入规则（命令行 > `CSKF_*` 环境变量 > JSON 小写下划线字段 > 编译默认值）；两个令牌均无命令行参数、无默认值，只从 `CSKF_*` 环境变量或未入库配置文件读取，禁止写入源码、日志与提交记录。`<LISTEN_ADDR>` 与 D02 `<LISTEN_HOST>` 语义相同，本卡字段名按需求行使用 `listen_addr`，校验只允许回环或私网 IP 字面量，不提供 `0.0.0.0` 通配监听。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<LISTEN_ADDR>` | host/IP，默认 `127.0.0.1` | `listen_addr` | `CSKF_LISTEN_ADDR` | `--listen-addr` | 监听地址；仅回环（`127.0.0.0/8`、`::1`）或私网（`10/8`、`172.16/12`、`192.168/16`、ULA），拒绝公网与通配地址 |
| `<C2_PORT>` | uint16，默认 `8443`（D02） | `c2_port` | `CSKF_C2_PORT` | `--c2-port` | HTTPS 监听端口，1–65535；<1024 需管理员/root |
| `<OPERATOR_TOKEN>` | secret，必填，16–256 字符 `[A-Za-z0-9._~-]` | `operator_token` | `CSKF_OPERATOR_TOKEN` | 无 | `/task` 操作员令牌；不入日志、不入库，示例留空 |
| `<AGENT_TOKEN_SEED>` | secret，必填，16–256 字符 `[A-Za-z0-9._~-]` | `agent_token_seed` | `CSKF_AGENT_TOKEN_SEED` | 无 | 会话令牌 HMAC 种子；由此派生各会话 `session_token` |
| `<POLL_INTERVAL>` | uint32 秒，默认 `60`，1–86400 | `poll_interval` | `CSKF_POLL_INTERVAL` | `--poll-interval` | 注册响应回给代理的轮询间隔，服务端不强制限流 |
| `<JITTER>` | int 百分比，默认 `20`（D02），0–90 | `jitter` | `CSKF_JITTER` | `--jitter` | 注册响应回给代理的抖动百分比 |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（D02），1024–4194304 | `max_frame` | `CSKF_MAX_FRAME` | `--max-frame` | HTTP 请求体上限，超限 `413 E_FRAME` |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`（D02） | `tls_ca` | `CSKF_TLS_CA` | `--tls-ca` | 自签测试 CA 证书；不存在时本地生成 |
| `<TLS_CERT>` | path，默认 `./certs/server.crt`（D02） | `tls_cert` | `CSKF_TLS_CERT` | `--tls-cert` | 服务端证书；自签或测试 CA 签发 |
| `<TLS_KEY>` | path，默认 `./certs/server.key`（D02） | `tls_key` | `CSKF_TLS_KEY` | `--tls-key` | 服务端私钥，POSIX `0600`；不提交、不写日志 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl`（D02） | `log_file` | `CSKF_LOG_FILE` | `--log-file` | JSON Lines 日志追加写；`-` 表示写 `stderr`；自检固定写 `stderr` |
| `<LOG_LEVEL>` | enum，默认 `INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |
| `<RESULTS_FILE>` | path，默认 `./out/results.json` | `results_file` | `CSKF_RESULTS_FILE` | `--results-file` | 结果 JSON 数组文件；不得含 `..` 路径段，启动时加载已有记录 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`（D02） | —（入口） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象；显式指定却不存在退出 1 |
| `<SESSION_ID>` | string，16 位小写十六进制或 `""`（D02） | —（运行期生成） | — | — | 线格式字段；服务端注册时生成，示例 `a1b2c3d4e5f60718` 仅示意 |
| `<TASK_ID>` | string，16 位小写十六进制或 `""`（D02） | —（运行期生成） | — | — | 线格式字段；`/task` 入队时分配，示例 `0f1e2d3c4b5a6978` 仅示意 |

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，无注释与尾随逗号；令牌字段留空表示不在此文件提供，运行时用环境变量注入）：

```json
{
  "listen_addr": "127.0.0.1",
  "c2_port": 8443,
  "poll_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "operator_token": "",
  "agent_token_seed": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "results_file": "./out/results.json"
}
```
条件：仅在隔离靶场临时目录使用；`operator_token` 与 `agent_token_seed` 留空时必须用 `CSKF_OPERATOR_TOKEN`、`CSKF_AGENT_TOKEN_SEED`（各 16–256 字符，可用 `openssl rand -hex 16` 生成 32 字符）覆盖；含真实令牌的配置文件不得入库；四层合并顺序为命令行 > `CSKF_*` > JSON > 默认值，显式 `--config` 不存在退出 1（`E_ARG`），JSON 语法错/BOM/重复键/顶层非对象/超 1 MiB 退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），数值越界或枚举非法退出 1（`E_ARG`）。
检测/噪声：读取配置文件不产生目标侧行为；`config.loaded` 只记监听地址、端口、轮询参数与自检标记，不打印令牌、配置全文或私钥路径内容；未知字段只记数量（`config.unknown_fields`）。

`<LOG_FILE>`（或自检时 `stderr`）按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `server`）、`event`、`session_id`（无则 `""`）、`task_id`（无则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_fields`、`cert.generated`、`cert.loaded`、`server.started`、`server.shutdown`、`http.request`、`http.server_error`、`register.ok`、`poll.empty`、`poll.task`、`task.enqueued`、`result.saved`、`auth.fail`、`request.failed`、`selftest.ok`、`fatal`。一条虚构的成功流程日志示例（时间戳、会话 ID 与任务 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"server","event":"cert.generated","session_id":"","task_id":"","rc":0,"msg":"self-signed test CA and server certificate generated","bytes":3120}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"server","event":"server.started","session_id":"","task_id":"","rc":0,"msg":"https c2 server listening","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-23T08:00:01.010Z","level":"INFO","component":"server","event":"register.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"session registered","remote_addr":"127.0.0.1:51515","bytes":68}
{"ts":"2026-12-23T08:00:01.020Z","level":"INFO","component":"server","event":"poll.empty","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"no task pending","remote_addr":"127.0.0.1:51516"}
{"ts":"2026-12-23T08:00:05.000Z","level":"INFO","component":"server","event":"task.enqueued","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task enqueued for session","remote_addr":"127.0.0.1:51520","bytes":86}
{"ts":"2026-12-23T08:00:31.010Z","level":"INFO","component":"server","event":"poll.task","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task delivered to agent","remote_addr":"127.0.0.1:51521","bytes":92}
{"ts":"2026-12-23T08:00:31.400Z","level":"INFO","component":"server","event":"result.saved","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result persisted to local json","remote_addr":"127.0.0.1:51522","bytes":110}
```
条件：仅在已授权隔离靶场运行；日志写到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`/poll` 命中任务为 `poll.task`，无任务为 `poll.empty` 且 `rc=0`，`204` 不是错误。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 与 `err` 不含会话令牌、操作员令牌、结果 `output` 原文或请求体全文，`bytes` 只记请求体长度；失败鉴权记 `auth.fail`，其余 4xx 记 `request.failed`，可据此构建服务端审计基线。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；服务端收到 `SIGINT`/`SIGTERM` 且 `Shutdown(ctx)` 在 5 秒内完成 |
| 1 | `E_ARG` | 未知参数/缺值/数字参数语法错；`--listen-addr` 非回环或私网 IP；端口、`poll_interval`、`jitter`、`max_frame`、`log_level` 越界或非法；令牌缺失或格式不符；路径为空、超 260 字符或含 `..`；显式 `--config` 不存在或为目录 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 监听端口被占用或系统监听错误（`E_NET`）；`Shutdown` 超时（`E_TIMEOUT`）；日志/结果文件非权限类写入错误、随机源失败、`HTTP` 服务异常退出（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或结果文件 BOM、非 UTF-8、重复键、非对象、超 1 MiB、畸形 JSON（`E_JSON`）；配置字段类型不符、证书不完整或 PEM/密钥解析失败、自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 配置文件、日志文件、结果文件、证书目录或监听端口权限不足（`E_PERM`）；运行期 `401` 鉴权失败以日志记录并继续服务，不直接退出进程（`E_AUTH`） |

构建：`go build -o c2server.exe 自研HTTPC2服务端.go`（Go 1.22+ 标准库，无第三方模块；Windows/Linux 通用，输出 `c2server.exe` 或 `c2server`，编译产物不提交；`gofmt -l 自研HTTPC2服务端.go` 应为空）。

校验：`CSKF_OPERATOR_TOKEN=$(openssl rand -hex 16) CSKF_AGENT_TOKEN_SEED=$(openssl rand -hex 16) ./c2server.exe --selftest`（只读自检：临时目录内生成并加载自签 CA/服务端证书、校验 `MinVersion=TLS1.3`、令牌派生与恒定时间比较、严格 JSON 重复键拒绝、内存注册/入队/出队/结果落盘并回读；不打开监听端口，临时目录退出时删除；期望末行 `selftest ok: ... no_network=1` 且退出码 0）。

## 代码单元

源码按职责分为 15 段；下方每段按源码顺序排列，依次是解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按序拼合（去掉每块首行的段标注注释）即得完整的 `自研HTTPC2服务端.go`，由上方 `构建：`/`校验：` 命令直接处理。

### 1. 文件头、标准库导入、常量、正则与配置/错误类型

本段声明源文件用途、安全边界与 D02 依赖，导入全部来自 Go 标准库（`net/http`、`crypto/tls`、`crypto/x509`、`encoding/json`、`crypto/rand`、`crypto/subtle`、`crypto/hmac` 等），并定义运行常量、字段正则、四层配置结构、命令行选项与携带退出码/短码的 `CardError`。

```go
// 自研HTTPC2服务端.go 第 1/15 段：文件头、标准库导入、常量、正则与配置/错误类型
// 用途：R-C2X-95 隔离靶场教学服务端；实现 POST /register、GET /poll、POST /result、
//       POST /task 与 GET /healthz，共享状态用 sync.Mutex 保护，结果只写本地 JSON 文件。
// 输入：--config 或 CSKF_CONFIG 指定的 JSON 配置、CSKF_* 环境变量与命令行参数；
//       令牌只从 CSKF_OPERATOR_TOKEN 与 CSKF_AGENT_TOKEN_SEED 或未入库配置文件读取。
// 依赖：Go 1.22+ 标准库（net/http、crypto/tls、crypto/x509、encoding/json、crypto/rand、
//       crypto/subtle、crypto/hmac、crypto/sha256）；无第三方模块。
// 输出：<LOG_FILE> 或 stderr 上的 D02 JSON Lines 日志；退出码 0-4 按 D02 第 5.1 节。
// 安全边界：仅监听回环或 RFC1918/ULA 私网地址；自签测试证书仅用于隔离靶场；不写真实地址与凭据。
package main

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"flag"
	"fmt"
	"io"
	stdlog "log"
	"math/big"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
)

// 运行常量：默认值与 D02 隔离靶场基线一致，只用于本机回环或测试网段，不得作为对外部署值。
const (
	componentName       = "server"      // D02 日志 component 固定短名
	defaultListenAddr   = "127.0.0.1"   // 默认只监听回环地址
	defaultC2Port       = 8443          // 默认 HTTPS 端口
	defaultPollInterval = 60            // 默认轮询间隔（秒），随注册响应下发给代理
	defaultJitter       = 20            // 默认抖动百分比（0-90）
	defaultMaxFrame     = 1048576       // 默认请求体上限 1 MiB
	minMaxFrame         = 1024          // D02 帧/请求体下限
	maxMaxFrame         = 4194304       // D02 帧/请求体硬上限 4 MiB
	maxConfigBytes      = 1048576       // 配置文件上限 1 MiB
	readHeaderTimeout   = 5 * time.Second  // 慢速请求头防护
	readTimeout         = 10 * time.Second // 单请求读取上限
	writeTimeout        = 15 * time.Second // 单请求写出上限
	idleTimeout         = 60 * time.Second // keep-alive 空闲上限
	shutdownTimeout     = 5 * time.Second  // Shutdown 优雅退出上限
	maxLogMsg           = 256              // D02 msg 字段长度上限
	maxOutputBytes      = 524288           // 单条结果 output 文本上限 512 KiB
)

// 输入字段校验正则：与 D02/D04 字段约束一致，校验失败按端点分别归 E_ARG 或 E_AUTH。
var (
	tokenPattern   = regexp.MustCompile(`^[A-Za-z0-9._~-]{16,256}$`) // Bearer 令牌与种子字符集
	agentIDPattern = regexp.MustCompile(`^[A-Za-z0-9._-]{1,64}$`)    // 注册字段 agent_id
	archPattern    = regexp.MustCompile(`^[a-z0-9_-]{1,16}$`)        // 注册字段 arch
	hexIDPattern   = regexp.MustCompile(`^[0-9a-f]{16}$`)            // session_id 与 task_id
)

// 核心配置：四层合并后的最终值，只在启动阶段写入，服务运行期只读。
type Config struct {
	ListenAddr     string   // 监听主机，仅允许回环或私网 IP 字面量
	C2Port         int      // 监听端口，1-65535
	PollInterval   int      // 下发给代理的轮询间隔（秒）
	Jitter         int      // 下发给代理的抖动百分比
	MaxFrame       int      // HTTP 请求体上限（字节）
	OperatorToken  string   // 操作员令牌，仅 /task 使用；不入日志
	AgentTokenSeed string   // 会话令牌派生种子，仅内存使用；不入日志
	TLSCA          string   // CA 证书路径
	TLSCert        string   // 服务端证书路径
	TLSKey         string   // 服务端私钥路径
	LogFile        string   // JSON Lines 日志路径，"-" 表示 stderr
	LogLevel       string   // DEBUG/INFO/WARN/ERROR
	ResultsFile    string   // 结果 JSON 文件路径
	Selftest       bool     // 只读自检模式，不监听端口
	UnknownKeys    []string // 配置文件中被忽略的未知字段名（只记数量）
}

// fileConfig：JSON 配置层，指针用于区分“字段未出现”和“显式零值”，便于按优先级合并。
type fileConfig struct {
	ListenAddr     *string `json:"listen_addr"`
	C2Port         *int    `json:"c2_port"`
	PollInterval   *int    `json:"poll_interval"`
	Jitter         *int    `json:"jitter"`
	MaxFrame       *int    `json:"max_frame"`
	OperatorToken  *string `json:"operator_token"`
	AgentTokenSeed *string `json:"agent_token_seed"`
	TLSCA          *string `json:"tls_ca"`
	TLSCert        *string `json:"tls_cert"`
	TLSKey         *string `json:"tls_key"`
	LogFile        *string `json:"log_file"`
	LogLevel       *string `json:"log_level"`
	ResultsFile    *string `json:"results_file"`
}

// cliOptions：命令行层；set 记录显式出现的参数，未出现参数不覆盖低优先级层。
type cliOptions struct {
	configPath     string
	explicitConfig bool
	listenAddr     string
	c2Port         int
	pollInterval   int
	jitter         int
	maxFrame       int
	tlsCA          string
	tlsCert        string
	tlsKey         string
	logFile        string
	logLevel       string
	resultsFile    string
	selftest       bool
	set            map[string]bool
}

// CardError：受控错误，Code 取 D02 第 5.1 节退出码 0-4，Short 取第 5.2 节短码。
type CardError struct {
	Code   int    // 0 成功、1 参数、2 网络/内部、3 校验、4 权限
	Short  string // 大写短码，如 E_ARG、E_AUTH、E_FRAME
	Detail string // 单行说明，不含令牌与载荷明文
}

// Error 实现 error 接口，供标准库或调试输出打印“短码: 说明”。
func (e *CardError) Error() string { return e.Short + ": " + e.Detail }

// newErr 构造受控错误，所有失败分支都经此处产生统一格式的 CardError。
func newErr(code int, short, detail string) *CardError {
	return &CardError{Code: code, Short: short, Detail: detail}
}
```
条件：见卡头前提；需 Go 1.22+ 工具链与标准库，源文件以 UTF-8 无 BOM 保存；本段只做声明，不读取文件、不监听端口。
检测/噪声：无独立行为，随主流程（配置合并、证书准备、监听与请求处理）触发；不产生文件、进程或网络事件。

### 2. 命令行解析与用法输出

本段用 `flag.NewFlagSet` 解析命令行；`--help`/`-h` 返回帮助标记并由 `main` 以退出码 0 结束；未知参数、缺值或数值语法错误统一归 `E_ARG`（退出码 1）。令牌不设命令行参数，用法文本明确提示只从 `CSKF_*` 环境变量或未入库配置文件读取。

```go
// 自研HTTPC2服务端.go 第 2/15 段：命令行解析与用法输出

// usage 打印本卡命令行参数与令牌注入方式；无输入，无返回值。
func usage() {
	fmt.Println("CSKF lab HTTP C2 server (R-C2X-95)")
	fmt.Println("  --config <file>        JSON config path (CSKF_CONFIG)")
	fmt.Println("  --listen-addr <ip>     loopback or private IP literal")
	fmt.Println("  --c2-port <port>       HTTPS listen port (1-65535)")
	fmt.Println("  --poll-interval <sec>  interval returned to agents (1-86400)")
	fmt.Println("  --jitter <pct>         jitter returned to agents (0-90)")
	fmt.Println("  --max-frame <bytes>    request body limit (1024-4194304)")
	fmt.Println("  --tls-ca/--tls-cert/--tls-key <path>  test certificate files")
	fmt.Println("  --results-file <path>  local JSON results file")
	fmt.Println("  --log-file <path|->    JSON Lines log path, '-' means stderr")
	fmt.Println("  --log-level <level>    DEBUG|INFO|WARN|ERROR")
	fmt.Println("  --selftest             offline config/cert/queue check, no listening")
	fmt.Println("  --help                 print this message")
	fmt.Println("tokens are read only from CSKF_OPERATOR_TOKEN and CSKF_AGENT_TOKEN_SEED")
}

// parseCLI 解析命令行参数并返回选项、是否请求帮助与受控错误。
// 未知参数、缺值或数字语法错归 E_ARG(1)；--help/-h 返回 help=true 由 main 退出 0。
func parseCLI(args []string) (*cliOptions, bool, *CardError) {
	fs := flag.NewFlagSet("c2server", flag.ContinueOnError)
	// 丢弃 flag 包自带输出，统一由本卡中文用法与 JSON 日志承担
	fs.SetOutput(io.Discard)
	o := &cliOptions{set: map[string]bool{}}
	// 参数先绑定到空值/零值，是否覆盖低优先级层由 Visit 判定
	fs.StringVar(&o.configPath, "config", "", "JSON config path")
	fs.StringVar(&o.listenAddr, "listen-addr", "", "listen IP literal")
	fs.IntVar(&o.c2Port, "c2-port", 0, "listen port")
	fs.IntVar(&o.pollInterval, "poll-interval", 0, "poll interval seconds")
	fs.IntVar(&o.jitter, "jitter", 0, "jitter percent")
	fs.IntVar(&o.maxFrame, "max-frame", 0, "max frame bytes")
	fs.StringVar(&o.tlsCA, "tls-ca", "", "CA certificate path")
	fs.StringVar(&o.tlsCert, "tls-cert", "", "server certificate path")
	fs.StringVar(&o.tlsKey, "tls-key", "", "server private key path")
	fs.StringVar(&o.logFile, "log-file", "", "JSONL log path or -")
	fs.StringVar(&o.logLevel, "log-level", "", "log level")
	fs.StringVar(&o.resultsFile, "results-file", "", "results JSON file")
	fs.BoolVar(&o.selftest, "selftest", false, "offline selftest")
	help := fs.Bool("help", false, "print help")
	// flag 在 -h 未显式定义时返回 ErrHelp，按帮助路径处理
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil, true, nil
		}
		return nil, false, newErr(1, "E_ARG", "invalid command line: "+err.Error())
	}
	// 不接受位置参数，避免拼写错误被静默忽略
	if fs.NArg() > 0 {
		return nil, false, newErr(1, "E_ARG", "unexpected positional argument")
	}
	if *help {
		return nil, true, nil
	}
	// Visit 只遍历显式设置的参数，未出现参数不进入 set 表
	fs.Visit(func(f *flag.Flag) { o.set[f.Name] = true })
	// --config 显式出现时标记 explicitConfig，文件不存在返回 E_ARG
	if o.set["config"] {
		o.explicitConfig = true
	}
	return o, false, nil
}
```
条件：见卡头前提；`--help`/`-h` 不读取配置、不创建日志文件；未知参数与缺失值归 `E_ARG`（退出码 1）。
检测/噪声：参数解析只读进程 `argv` 与内存，不产生文件或网络行为；`--help` 仅向 `stdout` 打印用法。

### 3. 严格 JSON 工具与配置文件读取

本段实现配置与请求共用的严格 JSON 校验：拒绝 UTF-8 BOM 与非 UTF-8（`E_JSON`）、要求顶层为对象、用 `json.Decoder` 令牌流扫描同层重复键并拒绝尾随内容；`loadConfigFile` 区分默认配置缺失（跳过文件层）与显式 `--config` 缺失（`E_ARG`），将权限不足与 JSON/类型错误分别归 `E_PERM`、`E_JSON`、`E_VERIFY`。

```go
// 自研HTTPC2服务端.go 第 3/15 段：严格 JSON 校验、重复键检测与配置文件读取

// validateJSONBytes 校验原始字节为无 BOM 的合法 UTF-8；失败归 E_JSON(3)。
func validateJSONBytes(raw []byte) *CardError {
	// UTF-8 BOM 不允许出现在配置与请求体中，按 E_JSON 拒绝
	if len(raw) >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF {
		return newErr(3, "E_JSON", "UTF-8 BOM is not allowed")
	}
	// 非 UTF-8 序列直接拒绝，不做替换解码
	if !utf8.Valid(raw) {
		return newErr(3, "E_JSON", "input is not valid UTF-8")
	}
	return nil
}

// hasJSONObjectStart 检查首个非空白字节是否为 '{'，用于拒绝数组/标量顶层值。
func hasJSONObjectStart(raw []byte) bool {
	trimmed := bytes.TrimLeft(raw, " \t\r\n")
	return len(trimmed) > 0 && trimmed[0] == '{'
}

// rejectDuplicateKeys 用 json.Decoder 令牌流扫描整个 JSON，发现重复键即返回错误。
// 输入 raw 为已通过 UTF-8 校验的 JSON 字节；输出 nil 表示未见重复键且语法完整。
func rejectDuplicateKeys(raw []byte) error {
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	// 递归消费一个完整 JSON 值，并检查每层对象的键集合
	if err := scanJSONValue(dec); err != nil {
		return err
	}
	// 顶层值之后只允许 EOF，拒绝 "{} {}" 这类尾随内容
	if _, err := dec.Token(); err != io.EOF {
		return errors.New("trailing data after JSON value")
	}
	return nil
}

// scanJSONValue 递归检查对象内重复键；输入解码器，返回语法或重复键错误。
func scanJSONValue(dec *json.Decoder) error {
	tok, err := dec.Token()
	if err != nil {
		return err
	}
	// 非定界令牌（字符串、数字、布尔、null）是标量，无需继续展开
	delim, ok := tok.(json.Delim)
	if !ok {
		return nil
	}
	switch delim {
	case '{':
		// seen 只作用于当前对象层，嵌套对象各自维护键集合
		seen := make(map[string]struct{})
		for dec.More() {
			kt, err := dec.Token()
			if err != nil {
				return err
			}
			key, ok := kt.(string)
			if !ok {
				return errors.New("object key is not a string")
			}
			// 同层同名键判重，避免后值静默覆盖前值
			if _, dup := seen[key]; dup {
				return fmt.Errorf("duplicate key: %s", key)
			}
			seen[key] = struct{}{}
			// 递归消费该键对应的值
			if err := scanJSONValue(dec); err != nil {
				return err
			}
		}
		// 消费对象结束符 '}' 并确认配对
		end, err := dec.Token()
		if err != nil {
			return err
		}
		if d, ok := end.(json.Delim); !ok || d != '}' {
			return errors.New("unterminated JSON object")
		}
	case '[':
		// 数组逐个消费元素，直到 ']'
		for dec.More() {
			if err := scanJSONValue(dec); err != nil {
				return err
			}
		}
		if _, err := dec.Token(); err != nil {
			return err
		}
	default:
		return errors.New("unexpected JSON delimiter")
	}
	return nil
}

// knownConfigKeys 返回配置文件允许的字段集合；未知字段只记数量，不打印字段名或值。
func knownConfigKeys() map[string]bool {
	return map[string]bool{
		"listen_addr": true, "c2_port": true, "poll_interval": true, "jitter": true,
		"max_frame": true, "operator_token": true, "agent_token_seed": true,
		"tls_ca": true, "tls_cert": true, "tls_key": true,
		"log_file": true, "log_level": true, "results_file": true,
	}
}

// loadConfigFile 读取并校验 JSON 配置层；默认文件缺失跳过，显式指定缺失返回 E_ARG(1)。
// 返回解析结果、未知字段名列表与受控错误；权限不足 E_PERM(4)，编码/JSON 错误 E_JSON(3)。
func loadConfigFile(path string, explicit bool) (*fileConfig, []string, *CardError) {
	info, err := os.Stat(path)
	if err != nil {
		if os.IsNotExist(err) {
			// 默认 ./cskf.json 不存在时跳过文件层，仅继续环境变量与默认值
			if explicit {
				return nil, nil, newErr(1, "E_ARG", "explicit config file not found")
			}
			return &fileConfig{}, nil, nil
		}
		if os.IsPermission(err) {
			return nil, nil, newErr(4, "E_PERM", "config file read denied")
		}
		return nil, nil, newErr(2, "E_INTERNAL", "config stat failed")
	}
	// 配置路径指向目录时按参数错误处理，避免 ReadFile 抛出含义不明确的错误
	if info.IsDir() {
		return nil, nil, newErr(1, "E_ARG", "config path is a directory")
	}
	// 先按文件大小拦截超 1 MiB 的配置，再读入内存
	if info.Size() > maxConfigBytes {
		return nil, nil, newErr(3, "E_JSON", "config file exceeds 1 MiB")
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, nil, newErr(4, "E_PERM", "config file read denied")
		}
		return nil, nil, newErr(2, "E_INTERNAL", "config read failed")
	}
	// 依次校验 BOM/UTF-8、顶层对象形状与重复键
	if ce := validateJSONBytes(raw); ce != nil {
		return nil, nil, ce
	}
	if !hasJSONObjectStart(raw) {
		return nil, nil, newErr(3, "E_JSON", "config top level must be an object")
	}
	if err := rejectDuplicateKeys(raw); err != nil {
		return nil, nil, newErr(3, "E_JSON", "config JSON rejected: "+err.Error())
	}
	// 先解到 map 统计未知字段，再解到强类型 fileConfig 检查字段类型
	var rawMap map[string]json.RawMessage
	if err := json.Unmarshal(raw, &rawMap); err != nil {
		return nil, nil, newErr(3, "E_JSON", "config is not valid JSON")
	}
	var fc fileConfig
	if err := json.Unmarshal(raw, &fc); err != nil {
		var typeErr *json.UnmarshalTypeError
		if errors.As(err, &typeErr) {
			return nil, nil, newErr(3, "E_VERIFY", "config field type mismatch")
		}
		return nil, nil, newErr(3, "E_JSON", "config is not valid JSON")
	}
	// 收集未知字段名并排序，后续日志只写数量
	known := knownConfigKeys()
	var unknown []string
	for k := range rawMap {
		if !known[k] {
			unknown = append(unknown, k)
		}
	}
	sort.Strings(unknown)
	return &fc, unknown, nil
}
```
条件：见卡头前提；本段只读文件与内存，不监听端口；配置与请求 JSON 均不写注释、不支持尾随逗号（RFC 8259）。
检测/噪声：无独立行为，随主流程（配置合并与各 POST 处理器）触发；未知配置字段只产生一条 `config.unknown_fields` 计数日志，不输出字段值。

### 4. 四层配置合并辅助（文件、环境变量与命令行层）

本段给出四层合并的辅助函数：`envInt` 将非十进制环境变量归 `E_VERIFY`（退出码 3），`envString` 只在环境变量非空时覆盖，`applyFileConfig` 只覆盖 JSON 中出现的字段（令牌空串视为未设置），`applyEnvConfig` 读取 `CSKF_*` 层，`applyCLIConfig` 只覆盖显式出现的命令行参数；最终合并与范围校验在下一段完成。

```go
// 自研HTTPC2服务端.go 第 4/15 段：四层配置合并辅助（文件、环境变量与命令行层）

// envInt 读取十进制环境变量写入 dst；空值跳过，非十进制返回 E_VERIFY(3)。
func envInt(name string, dst *int) *CardError {
	v := strings.TrimSpace(os.Getenv(name))
	if v == "" {
		return nil
	}
	n, err := strconv.Atoi(v)
	if err != nil {
		return newErr(3, "E_VERIFY", name+" is not a decimal integer")
	}
	*dst = n
	return nil
}

// envString 在环境变量非空时覆盖 dst，空串视为未设置。
func envString(name string, dst *string) {
	if v := os.Getenv(name); v != "" {
		*dst = v
	}
}

// applyFileConfig 把 JSON 文件层写入 cfg；指针为 nil 表示该字段未配置。
func applyFileConfig(cfg *Config, fc *fileConfig) {
	if fc.ListenAddr != nil {
		cfg.ListenAddr = *fc.ListenAddr
	}
	if fc.C2Port != nil {
		cfg.C2Port = *fc.C2Port
	}
	if fc.PollInterval != nil {
		cfg.PollInterval = *fc.PollInterval
	}
	if fc.Jitter != nil {
		cfg.Jitter = *fc.Jitter
	}
	if fc.MaxFrame != nil {
		cfg.MaxFrame = *fc.MaxFrame
	}
	// 令牌空串视为未设置，避免空字段覆盖环境变量或触发误用
	if fc.OperatorToken != nil && *fc.OperatorToken != "" {
		cfg.OperatorToken = *fc.OperatorToken
	}
	if fc.AgentTokenSeed != nil && *fc.AgentTokenSeed != "" {
		cfg.AgentTokenSeed = *fc.AgentTokenSeed
	}
	if fc.TLSCA != nil {
		cfg.TLSCA = *fc.TLSCA
	}
	if fc.TLSCert != nil {
		cfg.TLSCert = *fc.TLSCert
	}
	if fc.TLSKey != nil {
		cfg.TLSKey = *fc.TLSKey
	}
	if fc.LogFile != nil {
		cfg.LogFile = *fc.LogFile
	}
	if fc.LogLevel != nil {
		cfg.LogLevel = *fc.LogLevel
	}
	if fc.ResultsFile != nil {
		cfg.ResultsFile = *fc.ResultsFile
	}
}

// applyEnvConfig 按 CSKF_<NAME> 读取环境变量层；数字解析失败返回 E_VERIFY(3)。
func applyEnvConfig(cfg *Config) *CardError {
	envString("CSKF_LISTEN_ADDR", &cfg.ListenAddr)
	envString("CSKF_OPERATOR_TOKEN", &cfg.OperatorToken)
	envString("CSKF_AGENT_TOKEN_SEED", &cfg.AgentTokenSeed)
	envString("CSKF_TLS_CA", &cfg.TLSCA)
	envString("CSKF_TLS_CERT", &cfg.TLSCert)
	envString("CSKF_TLS_KEY", &cfg.TLSKey)
	envString("CSKF_LOG_FILE", &cfg.LogFile)
	envString("CSKF_LOG_LEVEL", &cfg.LogLevel)
	envString("CSKF_RESULTS_FILE", &cfg.ResultsFile)
	// 数值类环境变量逐个解析，任一失败立即返回 E_VERIFY
	if ce := envInt("CSKF_C2_PORT", &cfg.C2Port); ce != nil {
		return ce
	}
	if ce := envInt("CSKF_POLL_INTERVAL", &cfg.PollInterval); ce != nil {
		return ce
	}
	if ce := envInt("CSKF_JITTER", &cfg.Jitter); ce != nil {
		return ce
	}
	if ce := envInt("CSKF_MAX_FRAME", &cfg.MaxFrame); ce != nil {
		return ce
	}
	return nil
}

// applyCLIConfig 把显式出现的命令行参数写入 cfg；未出现的参数保持低优先级层值。
func applyCLIConfig(cfg *Config, o *cliOptions) {
	if o.set["listen-addr"] {
		cfg.ListenAddr = o.listenAddr
	}
	if o.set["c2-port"] {
		cfg.C2Port = o.c2Port
	}
	if o.set["poll-interval"] {
		cfg.PollInterval = o.pollInterval
	}
	if o.set["jitter"] {
		cfg.Jitter = o.jitter
	}
	if o.set["max-frame"] {
		cfg.MaxFrame = o.maxFrame
	}
	if o.set["tls-ca"] {
		cfg.TLSCA = o.tlsCA
	}
	if o.set["tls-cert"] {
		cfg.TLSCert = o.tlsCert
	}
	if o.set["tls-key"] {
		cfg.TLSKey = o.tlsKey
	}
	if o.set["log-file"] {
		cfg.LogFile = o.logFile
	}
	if o.set["log-level"] {
		cfg.LogLevel = o.logLevel
	}
	if o.set["results-file"] {
		cfg.ResultsFile = o.resultsFile
	}
}
```
条件：见卡头前提；本段只读写进程内存与 `os.Getenv`，不访问文件系统与网络；令牌环境变量为空串时视为未设置。
检测/噪声：无独立行为，随主流程（启动配置合并）触发；环境变量与 JSON 字段值只进入内存配置，不产生文件或网络事件。

### 5. 字段校验与最终合并

本段实现 `validatePath`、`validateConfig` 与 `mergeConfig`：按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 解析配置路径并读文件层，依次叠加文件、环境变量与命令行层，最终校验监听地址仅回环/私网、端口与数值范围、日志级别枚举、两个令牌的字符集/长度以及路径合法性，失败统一归 `E_ARG`（退出码 1）。

```go
// 自研HTTPC2服务端.go 第 5/15 段：字段校验与最终合并

// validatePath 校验路径非空、不超 260 字符且不含 ".." 路径段；allowDash 允许日志路径 "-"。
func validatePath(name, p string, allowDash bool) *CardError {
	if allowDash && p == "-" {
		return nil
	}
	if p == "" || len(p) > 260 {
		return newErr(1, "E_ARG", name+" missing or longer than 260 characters")
	}
	// 拒绝 ".." 路径段，避免日志或结果文件写出工作目录
	for _, part := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if part == ".." {
			return newErr(1, "E_ARG", name+" must not contain .. path segment")
		}
	}
	return nil
}

// validateConfig 校验合并后的配置；失败归 E_ARG(1)，不触碰文件系统与网络。
func validateConfig(cfg *Config) *CardError {
	ip := net.ParseIP(cfg.ListenAddr)
	if ip == nil {
		return newErr(1, "E_ARG", "listen_addr must be an IP literal")
	}
	// 只允许回环或 RFC1918/ULA 私网地址，拒绝公网与 0.0.0.0 通配
	if !ip.IsLoopback() && !ip.IsPrivate() {
		return newErr(1, "E_ARG", "listen_addr must be loopback or private")
	}
	if cfg.C2Port < 1 || cfg.C2Port > 65535 {
		return newErr(1, "E_ARG", "c2_port out of range 1-65535")
	}
	if cfg.PollInterval < 1 || cfg.PollInterval > 86400 {
		return newErr(1, "E_ARG", "poll_interval out of range 1-86400")
	}
	if cfg.Jitter < 0 || cfg.Jitter > 90 {
		return newErr(1, "E_ARG", "jitter out of range 0-90")
	}
	if cfg.MaxFrame < minMaxFrame || cfg.MaxFrame > maxMaxFrame {
		return newErr(1, "E_ARG", "max_frame out of range 1024-4194304")
	}
	switch cfg.LogLevel {
	case "DEBUG", "INFO", "WARN", "ERROR":
	default:
		return newErr(1, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
	}
	// 令牌必须非空且满足字符集/长度约束；缺失或格式不符归 E_ARG
	if !tokenPattern.MatchString(cfg.OperatorToken) {
		return newErr(1, "E_ARG", "operator_token missing or invalid (16-256 chars)")
	}
	if !tokenPattern.MatchString(cfg.AgentTokenSeed) {
		return newErr(1, "E_ARG", "agent_token_seed missing or invalid (16-256 chars)")
	}
	if ce := validatePath("tls_ca", cfg.TLSCA, false); ce != nil {
		return ce
	}
	if ce := validatePath("tls_cert", cfg.TLSCert, false); ce != nil {
		return ce
	}
	if ce := validatePath("tls_key", cfg.TLSKey, false); ce != nil {
		return ce
	}
	if ce := validatePath("log_file", cfg.LogFile, true); ce != nil {
		return ce
	}
	if ce := validatePath("results_file", cfg.ResultsFile, false); ce != nil {
		return ce
	}
	return nil
}

// mergeConfig 按四层优先级合并配置并校验；返回最终配置或受控错误。
func mergeConfig(o *cliOptions) (*Config, *CardError) {
	// 默认值只用于隔离靶场回环监听与本地文件
	cfg := &Config{
		ListenAddr: defaultListenAddr, C2Port: defaultC2Port,
		PollInterval: defaultPollInterval, Jitter: defaultJitter,
		MaxFrame: defaultMaxFrame, LogLevel: "INFO",
		LogFile: "./cskf.jsonl", ResultsFile: "./out/results.json",
		TLSCA: "./certs/ca.crt", TLSCert: "./certs/server.crt", TLSKey: "./certs/server.key",
		Selftest: o.selftest,
	}
	// 配置路径优先级：--config > CSKF_CONFIG > 默认 ./cskf.json
	cfgPath := "./cskf.json"
	explicit := false
	if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
		cfgPath = envCfg
		explicit = true
	}
	if o.set["config"] {
		cfgPath = o.configPath
		explicit = true
	}
	fc, unknown, ce := loadConfigFile(cfgPath, explicit)
	if ce != nil {
		return nil, ce
	}
	cfg.UnknownKeys = unknown
	// 依次叠加文件层、环境变量层与命令行层
	applyFileConfig(cfg, fc)
	if ce := applyEnvConfig(cfg); ce != nil {
		return nil, ce
	}
	applyCLIConfig(cfg, o)
	if ce := validateConfig(cfg); ce != nil {
		return nil, ce
	}
	return cfg, nil
}
```
条件：见卡头前提；令牌来自 `CSKF_OPERATOR_TOKEN`、`CSKF_AGENT_TOKEN_SEED` 或未入库配置；`--listen-addr` 只接受回环或私网 IP 字面量。
检测/噪声：无独立行为，随主流程（启动配置与日志初始化）触发；配置值只影响后续监听地址、TLS 文件路径与日志，不产生网络事件。

### 6. JSON Lines 日志器与 D03 错误信封

本段实现 D02 第 4 节的 JSON Lines 日志器（级别过滤、时间戳、单行截断与互斥写）、D03 第 6 节的 `error` 信封、短码到 HTTP 状态码的唯一映射以及 401 响应的 `WWW-Authenticate` 头；日志不含令牌与载荷原文。

```go
// 自研HTTPC2服务端.go 第 6/15 段：JSON Lines 日志器、错误响应信封与 HTTP 状态映射

// logLevelValue 把 D02 日志级别名映射为数值阈值；数值越小越详细。
var logLevelValue = map[string]int{"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}

// logFields 承载 D02 可选日志字段；指针字段为 nil 时序列化时省略。
type logFields struct {
	Err        string
	RemoteAddr string
	Bytes      *int64
	DurationMS *int64
}

// logLine 是 D02 第 4 节固定字段与可选字段的序列化结构，字段顺序固定。
type logLine struct {
	TS         string `json:"ts"`
	Level      string `json:"level"`
	Component  string `json:"component"`
	Event      string `json:"event"`
	SessionID  string `json:"session_id"`
	TaskID     string `json:"task_id"`
	RC         int    `json:"rc"`
	Msg        string `json:"msg"`
	Err        string `json:"err,omitempty"`
	RemoteAddr string `json:"remote_addr,omitempty"`
	Bytes      *int64 `json:"bytes,omitempty"`
	DurationMS *int64 `json:"duration_ms,omitempty"`
}

// Logger 是带级别过滤与互斥锁的 JSON Lines 日志器；写 stderr 或本地文件。
type Logger struct {
	mu       sync.Mutex
	out      io.Writer
	file     *os.File
	minLevel int
}

// utcNow 生成 RFC 3339 UTC 毫秒时间戳（带 Z），用作日志 ts 字段。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// sanitizeText 把文本压成单行并按字节上限截断，截断处保证仍是合法 UTF-8。
func sanitizeText(s string, max int) string {
	// 换行与回车替换为空格，保证 msg/err 保持单行
	s = strings.ReplaceAll(s, "\r", " ")
	s = strings.ReplaceAll(s, "\n", " ")
	if len(s) <= max {
		return s
	}
	b := []byte(s[:max])
	for len(b) > 0 && !utf8.Valid(b) {
		b = b[:len(b)-1]
	}
	return string(b)
}

// openLogger 按 <LOG_FILE> 打开日志输出；"-" 写 stderr，其余以 0600 追加写。
// 权限不足返回 E_PERM(4)，其他 I/O 失败返回 E_INTERNAL(2)。
func openLogger(path, level string) (*Logger, *CardError) {
	l := &Logger{minLevel: logLevelValue[level]}
	if path == "-" || path == "" {
		l.out = os.Stderr
		return l, nil
	}
	// 父目录不存在时创建，权限不足按 E_PERM 归类
	dir := filepath.Dir(path)
	if dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			if errors.Is(err, os.ErrPermission) {
				return nil, newErr(4, "E_PERM", "log directory create denied")
			}
			return nil, newErr(2, "E_INTERNAL", "log directory create failed")
		}
	}
	// 追加打开日志文件，仅当前用户可读写
	f, err := os.OpenFile(path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "log file open denied")
		}
		return nil, newErr(2, "E_INTERNAL", "log file open failed")
	}
	l.file = f
	l.out = f
	return l, nil
}

// Close 关闭日志文件句柄；写 stderr 时无需关闭。
func (l *Logger) Close() {
	if l == nil || l.file == nil {
		return
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	_ = l.file.Close()
	l.file = nil
	l.out = nil
}

// emit 按级别过滤并写出一条单行 JSON 日志；写失败不影响业务与退出码。
func (l *Logger) emit(level, event, sid, tid string, rc int, msg string, f logFields) {
	if l == nil {
		return
	}
	// 低于阈值的日志直接丢弃，避免 DEBUG 噪声
	if logLevelValue[level] < l.minLevel {
		return
	}
	// 组装 D02 固定字段与可选字段，msg/err 压成单行并限长
	line := logLine{
		TS: utcNow(), Level: level, Component: componentName, Event: event,
		SessionID: sid, TaskID: tid, RC: rc, Msg: sanitizeText(msg, maxLogMsg),
		Err: sanitizeText(f.Err, maxLogMsg), RemoteAddr: f.RemoteAddr,
		Bytes: f.Bytes, DurationMS: f.DurationMS,
	}
	data, err := json.Marshal(line)
	if err != nil {
		return
	}
	// 持锁写完整一行并补换行，避免并发请求交错
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.out != nil {
		_, _ = l.out.Write(append(data, '\n'))
	}
}

// errorEnvelope 是 D03 第 6 节 error 信封字段，用于所有 4xx/5xx 响应体。
type errorEnvelope struct {
	V     int    `json:"v"`
	Type  string `json:"type"`
	Sid   string `json:"sid"`
	Tid   string `json:"tid"`
	Seq   int    `json:"seq"`
	Total int    `json:"total"`
	Enc   string `json:"enc"`
	TS    int64  `json:"ts"`
	RC    int    `json:"rc"`
	Err   string `json:"err"`
	Data  string `json:"data"`
}

// writeJSON 序列化对象并写出指定状态码与 UTF-8 JSON 响应；返回响应体字节数。
func writeJSON(w http.ResponseWriter, status int, v any) int {
	data, err := json.Marshal(v)
	if err != nil {
		// 正常路径不会序列化失败；兜底返回 503 与固定短码
		http.Error(w, `{"rc":2,"err":"E_INTERNAL"}`, http.StatusServiceUnavailable)
		return 0
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	n, _ := w.Write(data)
	return n
}

// httpStatusFor 按 D02 第 5.2 节把错误短码映射为唯一 HTTP 状态码。
func httpStatusFor(short string) int {
	switch short {
	case "E_ARG", "E_VERIFY", "E_JSON", "E_VERSION", "E_TYPE":
		return http.StatusBadRequest
	case "E_FRAME":
		return http.StatusRequestEntityTooLarge
	case "E_FRAG", "E_TIMEOUT":
		return http.StatusConflict
	case "E_AUTH", "E_PERM":
		return http.StatusUnauthorized
	case "E_NOT_FOUND":
		return http.StatusNotFound
	case "E_RATE_LIMIT":
		return http.StatusTooManyRequests
	case "E_INTERNAL":
		return http.StatusServiceUnavailable
	default:
		return http.StatusServiceUnavailable
	}
}

// writeError 写出 D03 error 信封；401 附带 RFC 6750 的 WWW-Authenticate 头。
func writeError(w http.ResponseWriter, sid, tid string, ce *CardError) {
	status := httpStatusFor(ce.Short)
	if status == http.StatusUnauthorized {
		w.Header().Set("WWW-Authenticate", `Bearer realm="cskf"`)
	}
	// data 压成单行并限制 256 字符，不含令牌原文与请求体内容
	env := errorEnvelope{
		V: 1, Type: "error", Sid: sid, Tid: tid, Seq: 0, Total: 1, Enc: "utf8",
		TS: time.Now().UnixMilli(), RC: ce.Code, Err: ce.Short,
		Data: sanitizeText(ce.Detail, 256),
	}
	writeJSON(w, status, env)
}
```
条件：见卡头前提；本段只做格式化与内存写，不发起网络请求；`stderr` 或 `<LOG_FILE>` 须可写；日志级别按 `<LOG_LEVEL>` 过滤。
检测/噪声：无独立行为，随主流程（请求处理、状态迁移与启动退出）触发；日志为本程序自产记录而非系统遥测，重定向到文件时由日志器以 `0600` 创建/追加。

### 7. 请求体限制、Bearer 解析与令牌/主机名辅助

本段给出各 Handler 与配置/结果读取共用的请求辅助：`decodeJSONObject` 严格解析请求 JSON（BOM/非 UTF-8/重复键/非对象归 `E_JSON`，字段类型不符归 `E_ARG`）；`readBodyLimited` 按 `<MAX_FRAME>` 双重限长；`extractBearer` 只接受唯一且格式合法的 `Authorization: Bearer`；令牌统一先算 SHA-256 再 `ConstantTimeCompare`，会话令牌由 `HMAC-SHA256(<AGENT_TOKEN_SEED>, session_id)` 派生。

```go
// 自研HTTPC2服务端.go 第 7/15 段：请求体限制、Bearer 解析、令牌派生、随机数与主机名校验

// decodeJSONObject 严格解析请求体为 JSON 对象并写入 dst；失败映射 D02 短码。
func decodeJSONObject(raw []byte, dst any) *CardError {
	if ce := validateJSONBytes(raw); ce != nil {
		return ce
	}
	if !hasJSONObjectStart(raw) {
		return newErr(3, "E_JSON", "request top level must be an object")
	}
	if err := rejectDuplicateKeys(raw); err != nil {
		return newErr(3, "E_JSON", "request JSON rejected: "+err.Error())
	}
	if err := json.Unmarshal(raw, dst); err != nil {
		var typeErr *json.UnmarshalTypeError
		if errors.As(err, &typeErr) {
			// 字段类型不符按 D04 归 400 E_ARG
			return newErr(1, "E_ARG", "request field type mismatch")
		}
		return newErr(3, "E_JSON", "request JSON invalid")
	}
	return nil
}

// readBodyLimited 按 <MAX_FRAME> 限制读取请求体；超限 E_FRAME(413)，空体或读取失败 E_JSON(400)。
func readBodyLimited(r *http.Request, max int) ([]byte, *CardError) {
	// 先看 Content-Length，超限时不读取请求体直接拒绝
	if r.ContentLength > int64(max) {
		return nil, newErr(3, "E_FRAME", "request body exceeds max_frame")
	}
	if r.Body == nil {
		return nil, newErr(3, "E_JSON", "empty request body")
	}
	// 多读 1 字节用于判断分块传输（Content-Length 为 -1）是否超限
	raw, err := io.ReadAll(io.LimitReader(r.Body, int64(max)+1))
	if err != nil {
		return nil, newErr(3, "E_JSON", "request body read failed")
	}
	if len(raw) > max {
		return nil, newErr(3, "E_FRAME", "request body exceeds max_frame")
	}
	if len(raw) == 0 {
		return nil, newErr(3, "E_JSON", "empty request body")
	}
	return raw, nil
}

// checkJSONContentType 要求 Content-Type 媒体类型为 application/json；否则 E_TYPE(400)。
func checkJSONContentType(r *http.Request) *CardError {
	ct := r.Header.Get("Content-Type")
	if ct == "" {
		return newErr(3, "E_TYPE", "Content-Type must be application/json")
	}
	// 去掉 charset 等参数后比较媒体类型
	media := strings.ToLower(strings.TrimSpace(strings.SplitN(ct, ";", 2)[0]))
	if media != "application/json" {
		return newErr(3, "E_TYPE", "Content-Type must be application/json")
	}
	return nil
}

// extractBearer 从唯一 Authorization 头提取 Bearer 令牌；失败统一归 E_AUTH(4)。
func extractBearer(r *http.Request) (string, *CardError) {
	vals := r.Header.Values("Authorization")
	// 多个 Authorization 头按 RFC 9110 视为非法，直接拒绝
	if len(vals) != 1 {
		return "", newErr(4, "E_AUTH", "missing or duplicate Authorization header")
	}
	h := strings.TrimSpace(vals[0])
	// 拆分方案与令牌，方案名按 HTTP 认证规则不区分大小写
	sep := strings.IndexByte(h, ' ')
	if sep <= 0 {
		return "", newErr(4, "E_AUTH", "invalid Authorization header")
	}
	scheme := h[:sep]
	tok := strings.TrimSpace(h[sep+1:])
	// 令牌不得含空白，且必须匹配 16-256 字符集
	if !strings.EqualFold(scheme, "Bearer") || tok == "" ||
		strings.ContainsAny(tok, " \t") || !tokenPattern.MatchString(tok) {
		return "", newErr(4, "E_AUTH", "invalid bearer token format")
	}
	return tok, nil
}

// tokenDigest 计算令牌的 SHA-256 摘要，用于恒定时间比较而不比较明文。
func tokenDigest(token string) [32]byte {
	return sha256.Sum256([]byte(token))
}

// digestEqual 对两个 32 字节摘要做恒定时间比较；相等返回 true。
func digestEqual(a, b [32]byte) bool {
	return subtle.ConstantTimeCompare(a[:], b[:]) == 1
}

// deriveSessionToken 用 HMAC-SHA256(seed, session_id) 取前 32 位十六进制作为会话令牌。
func deriveSessionToken(seed, sessionID string) string {
	mac := hmac.New(sha256.New, []byte(seed))
	mac.Write([]byte(sessionID))
	return hex.EncodeToString(mac.Sum(nil))[:32]
}

// randomHex 用 crypto/rand 生成 n 字节随机数的十六进制串（2n 个字符）。
func randomHex(n int) (string, error) {
	buf := make([]byte, n)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}

// validHostname 校验 hostname 为 1-255 字符合法 UTF-8 且不含控制字符。
func validHostname(s string) bool {
	if len(s) == 0 || len(s) > 255 || !utf8.ValidString(s) {
		return false
	}
	for _, r := range s {
		if r < 0x20 || r == 0x7f {
			return false
		}
	}
	return true
}
```
条件：见卡头前提；请求体上限取 `<MAX_FRAME>`；所有辅助函数只操作内存中的字节与字符串，不写文件、不建连。
检测/噪声：无独立行为，随主流程（各 HTTP Handler）触发；`extractBearer` 与 `LookupByToken` 的失败会由路由层记为 `auth.fail`，日志不含令牌原文。

### 8. 自签测试 CA 与服务端证书生成/加载

本段用 `crypto/x509` 在本地生成 ECDSA P-256 测试 CA 与服务端证书：三个证书文件都不存在时生成并写 PEM（私钥 `0600`），齐全时校验 CA 后加载，部分存在返回 `E_VERIFY`；`tls.Config` 固定 `MinVersion: tls.VersionTLS13`，不提供降级开关。

```go
// 自研HTTPC2服务端.go 第 8/15 段：自签测试 CA 与服务端证书生成、加载与 TLS 1.3 配置

// newSerial 生成 128 位随机序列号；输入无，返回大整数序列号或随机源错误。
func newSerial() (*big.Int, error) {
	limit := new(big.Int).Lsh(big.NewInt(1), 128)
	return rand.Int(rand.Reader, limit)
}

// encodeECKeyPEM 把 ECDSA 私钥编码为 SEC 1 "EC PRIVATE KEY" PEM。
func encodeECKeyPEM(key *ecdsa.PrivateKey) ([]byte, error) {
	der, err := x509.MarshalECPrivateKey(key)
	if err != nil {
		return nil, err
	}
	return pem.EncodeToMemory(&pem.Block{Type: "EC PRIVATE KEY", Bytes: der}), nil
}

// generateCertSet 本地生成测试 CA 与服务端证书；返回 CA/证书/私钥 PEM 或受控错误。
func generateCertSet(listenAddr string) (caPEM, caKeyPEM, certPEM, keyPEM []byte, ce *CardError) {
	// 生成 CA 的 P-256 密钥与随机序列号
	caKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "CA key generation failed")
	}
	caSerial, err := newSerial()
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "CA serial generation failed")
	}
	now := time.Now().UTC()
	// CA 只用于隔离靶场签发测试服务端证书，有效期一年
	caTmpl := &x509.Certificate{
		SerialNumber: caSerial, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(365 * 24 * time.Hour),
		Subject: pkix.Name{CommonName: "CSKF Lab Test CA", Organization: []string{"CSKF Lab"}},
		IsCA:    true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign | x509.KeyUsageCRLSign,
	}
	caDER, err := x509.CreateCertificate(rand.Reader, caTmpl, caTmpl, &caKey.PublicKey, caKey)
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "CA certificate creation failed")
	}
	// 解析刚生成的 CA 证书，供下方签发服务端叶证书使用
	caCert, err := x509.ParseCertificate(caDER)
	if err != nil {
		return nil, nil, nil, nil, newErr(3, "E_VERIFY", "CA certificate parse failed")
	}
	// 生成服务端叶证书的独立密钥与序列号
	srvKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "server key generation failed")
	}
	srvSerial, err := newSerial()
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "server serial generation failed")
	}
	// SAN 至少含 localhost、127.0.0.1、::1；私网监听地址也加入 IP SAN
	ips := []net.IP{net.ParseIP("127.0.0.1"), net.ParseIP("::1")}
	if parsed := net.ParseIP(listenAddr); parsed != nil && !parsed.IsLoopback() {
		ips = append(ips, parsed)
	}
	srvTmpl := &x509.Certificate{
		SerialNumber: srvSerial, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(365 * 24 * time.Hour),
		Subject: pkix.Name{CommonName: "cskf-lab-server"},
		KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		DNSNames: []string{"localhost"}, IPAddresses: ips,
	}
	srvDER, err := x509.CreateCertificate(rand.Reader, srvTmpl, caCert, &srvKey.PublicKey, caKey)
	if err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "server certificate creation failed")
	}
	// DER 编码为 CERTIFICATE PEM，私钥编码为 EC PRIVATE KEY PEM
	caPEM = pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: caDER})
	certPEM = pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: srvDER})
	if caKeyPEM, err = encodeECKeyPEM(caKey); err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "CA key encode failed")
	}
	if keyPEM, err = encodeECKeyPEM(srvKey); err != nil {
		return nil, nil, nil, nil, newErr(2, "E_INTERNAL", "server key encode failed")
	}
	return caPEM, caKeyPEM, certPEM, keyPEM, nil
}

// writePEMFile 把 PEM 内容写到指定路径；证书 0644、私钥 0600，权限不足归 E_PERM。
func writePEMFile(path string, data []byte, perm os.FileMode) *CardError {
	dir := filepath.Dir(path)
	// 父目录不存在时创建，允许证书位于测试目录
	if dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			if errors.Is(err, os.ErrPermission) {
				return newErr(4, "E_PERM", "certificate directory denied")
			}
			return newErr(2, "E_INTERNAL", "certificate directory create failed")
		}
	}
	if err := os.WriteFile(path, data, perm); err != nil {
		if errors.Is(err, os.ErrPermission) {
			return newErr(4, "E_PERM", "certificate write denied")
		}
		return newErr(2, "E_INTERNAL", "certificate write failed")
	}
	return nil
}

// loadOrCreateTLS 加载已有证书或生成本地测试证书，返回 TLS 1.3 最低版本的 tls.Config。
func loadOrCreateTLS(cfg *Config, log *Logger) (*tls.Config, *CardError) {
	// 统计三个证书文件存在数量：0 个生成，3 个加载，其余 1-2 个拒绝
	existsCount := 0
	for _, p := range []string{cfg.TLSCA, cfg.TLSCert, cfg.TLSKey} {
		_, err := os.Stat(p)
		if err == nil {
			existsCount++
			continue
		}
		if !os.IsNotExist(err) {
			if os.IsPermission(err) {
				return nil, newErr(4, "E_PERM", "certificate stat denied")
			}
			return nil, newErr(2, "E_INTERNAL", "certificate stat failed")
		}
	}
	switch existsCount {
	case 0:
		// 三文件均不存在：本地生成测试 CA 与叶证书并写出 PEM
		caPEM, _, certPEM, keyPEM, ce := generateCertSet(cfg.ListenAddr)
		if ce != nil {
			return nil, ce
		}
		if ce := writePEMFile(cfg.TLSCA, caPEM, 0o644); ce != nil {
			return nil, ce
		}
		if ce := writePEMFile(cfg.TLSCert, certPEM, 0o644); ce != nil {
			return nil, ce
		}
		// 私钥只给当前用户读写，避免被其他本地账户读取
		if ce := writePEMFile(cfg.TLSKey, keyPEM, 0o600); ce != nil {
			return nil, ce
		}
		total := int64(len(caPEM) + len(certPEM) + len(keyPEM))
		log.emit("INFO", "cert.generated", "", "", 0,
			"self-signed test CA and server certificate generated", logFields{Bytes: &total})
	case 3:
		// 三文件齐全：只在内存解析校验 CA，随后加载服务端密钥对，不覆盖已有文件
		caRaw, err := os.ReadFile(cfg.TLSCA)
		if err != nil {
			if errors.Is(err, os.ErrPermission) {
				return nil, newErr(4, "E_PERM", "CA certificate read denied")
			}
			return nil, newErr(2, "E_INTERNAL", "CA certificate read failed")
		}
		// 要求 CA 文件为 PEM CERTIFICATE 且可被 x509 解析
		block, _ := pem.Decode(caRaw)
		if block == nil || block.Type != "CERTIFICATE" {
			return nil, newErr(3, "E_VERIFY", "CA certificate is not PEM CERTIFICATE")
		}
		if _, err := x509.ParseCertificate(block.Bytes); err != nil {
			return nil, newErr(3, "E_VERIFY", "CA certificate parse failed")
		}
		log.emit("INFO", "cert.loaded", "", "", 0, "existing test certificate files loaded", logFields{})
	default:
		// 只存在部分文件时拒绝启动，避免混用新旧 CA 与服务端证书
		return nil, newErr(3, "E_VERIFY", "incomplete TLS certificate file set")
	}
	// 加载服务端证书链与私钥；失败归 E_VERIFY(3)，不泄露密钥内容
	cert, err := tls.LoadX509KeyPair(cfg.TLSCert, cfg.TLSKey)
	if err != nil {
		return nil, newErr(3, "E_VERIFY", "server keypair load failed")
	}
	// TLS 最低版本固定 1.3，禁用 TLS 1.0-1.2 协商
	tlsCfg := &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13}
	return tlsCfg, nil
}
```
条件：见卡头前提；证书文件路径须落在隔离靶场目录且可写（生成路径）或可读（加载路径）；私钥 `0600` 仅当前用户可读；测试 CA/证书不提交入库。
检测/噪声：首次启动生成三个 PEM 文件会留下证书与私钥文件写入痕迹（Linux `audit`/Windows Sysmon 11）；TLS 握手仅协商 TLS 1.3；`cert.generated`/`cert.loaded` 只记阶段，不写私钥或证书内容。

### 9. 共享状态、会话注册与令牌查找

本段定义受单个 `sync.Mutex` 保护的 `Store`：`sessions` 表保存会话与令牌摘要，`tasks[session_id]` 为 FIFO 切片队列，`all` 按 `task_id` 索引任务；`Register` 校验字段并生成/复用会话，`LookupByToken` 以恒定时间比较匹配令牌。队列操作放在下一段。

```go
// 自研HTTPC2服务端.go 第 9/15 段：共享状态、会话注册与令牌查找

// Session 是 sessions 表的一行；TokenDigest 只保存 SHA-256 摘要，不保存明文令牌。
type Session struct {
	SessionID   string
	AgentID     string
	Hostname    string
	Arch        string
	TokenDigest [32]byte
	CreatedAt   time.Time
	LastSeen    time.Time
	RemoteAddr  string
}

// Task 是任务记录；State 取 pending、delivered、completed，队列只保存未完成任务。
type Task struct {
	TaskID      string
	SessionID   string
	Command     string
	Args        []string
	TimeoutS    int
	State       string
	CreatedAt   time.Time
	DeliveredAt time.Time
	CompletedAt time.Time
	Output      string
	ExitCode    *int
}

// ResultRecord 是写入本地 JSON 文件的结果记录字段，字段顺序固定便于人工核对。
type ResultRecord struct {
	TaskID      string `json:"task_id"`
	SessionID   string `json:"session_id"`
	AgentID     string `json:"agent_id"`
	ExitCode    int    `json:"exit_code"`
	Output      string `json:"output"`
	CompletedAt string `json:"completed_at"`
}

// Store 汇总进程内共享状态；所有字段只能在本文件持 s.mu 时访问。
type Store struct {
	mu          sync.Mutex
	sessions    map[string]*Session
	tasks       map[string][]*Task
	all         map[string]*Task
	results     []ResultRecord
	seed        string
	resultsPath string
}

// newStore 初始化内存表并加载已有结果文件；损坏归 E_JSON(3)，权限不足 E_PERM(4)。
func newStore(seed, resultsPath string) (*Store, *CardError) {
	s := &Store{
		sessions: make(map[string]*Session), tasks: make(map[string][]*Task),
		all: make(map[string]*Task), seed: seed, resultsPath: resultsPath,
	}
	raw, err := os.ReadFile(resultsPath)
	if err != nil {
		if os.IsNotExist(err) {
			return s, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "results file read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "results file read failed")
	}
	// 已有结果文件为空时视为尚无记录；非空则严格校验逐条加载
	if len(bytes.TrimSpace(raw)) > 0 {
		if ce := validateJSONBytes(raw); ce != nil {
			return nil, ce
		}
		if err := rejectDuplicateKeys(raw); err != nil {
			return nil, newErr(3, "E_JSON", "existing results JSON rejected")
		}
		if err := json.Unmarshal(raw, &s.results); err != nil {
			return nil, newErr(3, "E_JSON", "existing results file is not a JSON array")
		}
	}
	return s, nil
}

// Register 校验注册字段并创建或复用会话；输出会话副本与明文令牌（仅本次返回，不落盘）。
func (s *Store) Register(agentID, hostname, arch, remote string) (Session, string, *CardError) {
	// 注册字段范围校验：字符集、长度或控制字符不符归 E_ARG(1)
	if !agentIDPattern.MatchString(agentID) {
		return Session{}, "", newErr(1, "E_ARG", "invalid agent_id")
	}
	if !validHostname(hostname) {
		return Session{}, "", newErr(1, "E_ARG", "invalid hostname")
	}
	if !archPattern.MatchString(arch) {
		return Session{}, "", newErr(1, "E_ARG", "invalid arch")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now().UTC()
	// 同 agent_id 复用已有 session_id 与派生令牌，只刷新主机信息
	for _, sess := range s.sessions {
		if sess.AgentID == agentID {
			sess.Hostname = hostname
			sess.Arch = arch
			sess.LastSeen = now
			sess.RemoteAddr = remote
			return *sess, deriveSessionToken(s.seed, sess.SessionID), nil
		}
	}
	// 生成 8 字节随机 session_id，并循环查重直到未占用
	sid, err := randomHex(8)
	if err != nil {
		return Session{}, "", newErr(2, "E_INTERNAL", "random source failed")
	}
	for {
		if _, exists := s.sessions[sid]; !exists {
			break
		}
		sid, err = randomHex(8)
		if err != nil {
			return Session{}, "", newErr(2, "E_INTERNAL", "random source failed")
		}
	}
	// 由种子派生会话令牌，只保存 SHA-256 摘要
	token := deriveSessionToken(s.seed, sid)
	sess := &Session{
		SessionID: sid, AgentID: agentID, Hostname: hostname, Arch: arch,
		TokenDigest: tokenDigest(token), CreatedAt: now, LastSeen: now, RemoteAddr: remote,
	}
	s.sessions[sid] = sess
	return *sess, token, nil
}

// LookupByToken 以恒定时间比较查找会话令牌；未命中返回 E_AUTH(4)，命中刷新 last_seen。
func (s *Store) LookupByToken(token string) (Session, *CardError) {
	provided := tokenDigest(token)
	s.mu.Lock()
	defer s.mu.Unlock()
	var found *Session
	// 逐个会话都执行一次 ConstantTimeCompare，不按长度或明文提前返回
	for _, sess := range s.sessions {
		if subtle.ConstantTimeCompare(provided[:], sess.TokenDigest[:]) == 1 && found == nil {
			found = sess
		}
	}
	if found == nil {
		return Session{}, newErr(4, "E_AUTH", "session token rejected")
	}
	found.LastSeen = time.Now().UTC()
	return *found, nil
}
```
条件：见卡头前提；本段只访问进程内存与启动时读取的 `<RESULTS_FILE>`，不监听端口；`sessions` 用单个 `sync.Mutex` 保护，令牌只保存 SHA-256 摘要。
检测/噪声：无独立行为，随主流程（`/register`、`/poll`、`/result`）触发；`sessions` 表只存在进程内存，重启后清空，不产生系统遥测事件。

### 10. 任务 ID 分配、入队与出队

本段实现 `newTaskIDLocked`、`Enqueue` 与 `PopTask`：在 `Store.mu` 保护下生成未占用的 16 位十六进制 `task_id`，校验 `session_id`/`command`/`args`/`timeout_s` 后把 `pending` 任务追加到 `tasks[session_id]` 切片尾部；`PopTask` 从队首取出 `pending` 任务置 `delivered` 并返回结构体副本，队列为空返回 `nil`（由 Handler 回 `204`）。

```go
// 自研HTTPC2服务端.go 第 10/15 段：任务 ID 分配、入队与出队

// newTaskIDLocked 生成未占用的 16 位十六进制 task_id；调用方必须持有 s.mu。
func (s *Store) newTaskIDLocked() (string, *CardError) {
	for {
		tid, err := randomHex(8)
		if err != nil {
			return "", newErr(2, "E_INTERNAL", "random source failed")
		}
		if _, exists := s.all[tid]; !exists {
			return tid, nil
		}
	}
}

// Enqueue 校验任务字段并追加到 tasks[session_id] 队列尾部；返回任务副本与队列长度。
func (s *Store) Enqueue(sessionID, command string, args []string, timeoutS int) (Task, int, *CardError) {
	// 先校验所有字段，避免持锁做无谓工作
	if !hexIDPattern.MatchString(sessionID) {
		return Task{}, 0, newErr(1, "E_ARG", "invalid session_id")
	}
	if command == "" || len(command) > 128 {
		return Task{}, 0, newErr(1, "E_ARG", "command must be 1-128 characters")
	}
	if len(args) > 32 {
		return Task{}, 0, newErr(1, "E_ARG", "args must have at most 32 items")
	}
	for _, a := range args {
		if len(a) > 512 {
			return Task{}, 0, newErr(1, "E_ARG", "each arg must be at most 512 bytes")
		}
	}
	if timeoutS < 1 || timeoutS > 3600 {
		return Task{}, 0, newErr(1, "E_ARG", "timeout_s out of range 1-3600")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	// 会话必须已注册，否则返回 404 E_NOT_FOUND
	if _, ok := s.sessions[sessionID]; !ok {
		return Task{}, 0, newErr(1, "E_NOT_FOUND", "session not registered")
	}
	tid, ce := s.newTaskIDLocked()
	if ce != nil {
		return Task{}, 0, ce
	}
	// 复制 args 切片，避免调用方后续修改影响队列中的任务
	argCopy := append([]string{}, args...)
	t := &Task{
		TaskID: tid, SessionID: sessionID, Command: command,
		Args: argCopy, TimeoutS: timeoutS, State: "pending", CreatedAt: time.Now().UTC(),
	}
	s.all[tid] = t
	s.tasks[sessionID] = append(s.tasks[sessionID], t)
	return *t, len(s.tasks[sessionID]), nil
}

// PopTask 从 tasks[session_id] 队首取出 pending 任务并置 delivered；队列空返回 nil。
func (s *Store) PopTask(sessionID string) (*Task, *CardError) {
	s.mu.Lock()
	defer s.mu.Unlock()
	q := s.tasks[sessionID]
	// 跳过已不在 pending 的残留项（正常路径队首即 pending）
	for len(q) > 0 && q[0].State != "pending" {
		q = q[1:]
	}
	if len(q) == 0 {
		s.tasks[sessionID] = q
		return nil, nil
	}
	head := q[0]
	head.State = "delivered"
	head.DeliveredAt = time.Now().UTC()
	// 队首出队，剩余切片继续作为该会话队列
	s.tasks[sessionID] = q[1:]
	copyTask := *head
	copyTask.Args = append([]string{}, head.Args...)
	return &copyTask, nil
}
```
条件：见卡头前提；所有入队、出队与 `task_id` 分配都在单一 `sync.Mutex` 内完成，可被并发请求调用；任务只存在进程内存，队列为空时 `PopTask` 返回 `nil`。
检测/噪声：无独立行为，随主流程（`/poll`、`/task`）触发；`tasks` 与 `all` 只存在进程内存，重启后清空，不产生系统遥测事件。

### 11. 结果回传状态迁移与本地 JSON 原子落盘

本段实现 `CompleteTask` 与 `persistResultsLocked`：只接受 `delivered` 状态任务并将其置 `completed`，把 `task_id`/`session_id`/`agent_id`/`exit_code`/`output`/`completed_at` 追加进结果数组，再在同目录写 `0600` 临时文件、`Sync`、`os.Rename` 原子替换 `<RESULTS_FILE>`；重复回传幂等返回副本，写盘失败不改变任务状态。

```go
// 自研HTTPC2服务端.go 第 11/15 段：结果回传状态迁移与本地 JSON 原子落盘

// persistResultsLocked 把完整结果数组写到同目录临时文件并原子替换目标文件；调用方持锁。
func (s *Store) persistResultsLocked(results []ResultRecord) *CardError {
	// 统一缩进格式便于人工核对；结果文件只含本地 JSON，不含令牌与请求头
	data, err := json.MarshalIndent(results, "", "  ")
	if err != nil {
		return newErr(2, "E_INTERNAL", "results encode failed")
	}
	data = append(data, '\n')
	dir := filepath.Dir(s.resultsPath)
	// 父目录不存在时创建，权限不足归 E_PERM
	if dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			if errors.Is(err, os.ErrPermission) {
				return newErr(4, "E_PERM", "results directory denied")
			}
			return newErr(2, "E_INTERNAL", "results directory create failed")
		}
	}
	// 在同目录创建 0600 临时文件，保证 rename 是同一文件系统的原子替换
	tmp, err := os.CreateTemp(dir, ".results-*.tmp")
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return newErr(4, "E_PERM", "results temp file denied")
		}
		return newErr(2, "E_INTERNAL", "results temp file create failed")
	}
	tmpName := tmp.Name()
	// cleanup 在任一写入步骤失败时关闭并删除临时文件，避免残留半成品
	cleanup := func() {
		_ = tmp.Close()
		_ = os.Remove(tmpName)
	}
	if err := tmp.Chmod(0o600); err != nil {
		cleanup()
		return newErr(4, "E_PERM", "results temp permission denied")
	}
	if _, err := tmp.Write(data); err != nil {
		cleanup()
		return newErr(2, "E_INTERNAL", "results temp write failed")
	}
	// Sync 后再关闭，确保落盘内容完整可见
	if err := tmp.Sync(); err != nil {
		cleanup()
		return newErr(2, "E_INTERNAL", "results temp sync failed")
	}
	if err := tmp.Close(); err != nil {
		_ = os.Remove(tmpName)
		return newErr(2, "E_INTERNAL", "results temp close failed")
	}
	// 原子重命名替换 <RESULTS_FILE>；失败时删除临时文件并保留旧文件
	if err := os.Rename(tmpName, s.resultsPath); err != nil {
		_ = os.Remove(tmpName)
		if errors.Is(err, os.ErrPermission) {
			return newErr(4, "E_PERM", "results rename denied")
		}
		return newErr(2, "E_INTERNAL", "results rename failed")
	}
	return nil
}

// CompleteTask 把 delivered 任务置 completed 并写入结果文件；已 completed 时幂等返回副本。
// 返回结果记录、是否重复回传与受控错误；写盘失败不改任务状态，代理可重试。
func (s *Store) CompleteTask(sessionID, taskID, output string, exitCode int) (ResultRecord, bool, *CardError) {
	s.mu.Lock()
	defer s.mu.Unlock()
	t, ok := s.all[taskID]
	if !ok {
		return ResultRecord{}, false, newErr(1, "E_NOT_FOUND", "task_id not found")
	}
	// 任务只能由所属会话回传，跨会话按权限不足处理（401 E_PERM）
	if t.SessionID != sessionID {
		return ResultRecord{}, false, newErr(4, "E_PERM", "task belongs to another session")
	}
	// 已完成任务的重复回传按幂等处理，不重复写结果文件
	if t.State == "completed" {
		prevExit := 0
		if t.ExitCode != nil {
			prevExit = *t.ExitCode
		}
		rec := ResultRecord{
			TaskID: t.TaskID, SessionID: t.SessionID,
			AgentID: s.sessions[sessionID].AgentID, ExitCode: prevExit,
			Output: t.Output, CompletedAt: t.CompletedAt.Format(time.RFC3339Nano),
		}
		return rec, true, nil
	}
	// 未投递的任务不接受结果，按 409 冲突类返回 E_TIMEOUT
	if t.State != "delivered" {
		return ResultRecord{}, false, newErr(2, "E_TIMEOUT", "task was not delivered")
	}
	now := time.Now().UTC()
	agentID := ""
	if sess, ok := s.sessions[sessionID]; ok {
		agentID = sess.AgentID
	}
	rec := ResultRecord{
		TaskID: t.TaskID, SessionID: t.SessionID, AgentID: agentID,
		ExitCode: exitCode, Output: output, CompletedAt: now.Format(time.RFC3339Nano),
	}
	// 先构造新数组并原子落盘，成功后才更新内存结果与任务状态
	next := append(append([]ResultRecord{}, s.results...), rec)
	if ce := s.persistResultsLocked(next); ce != nil {
		return ResultRecord{}, false, ce
	}
	s.results = next
	t.State = "completed"
	t.CompletedAt = now
	t.Output = output
	exitCopy := exitCode
	t.ExitCode = &exitCopy
	return rec, false, nil
}
```
条件：见卡头前提；`<RESULTS_FILE>` 须位于可写的本地隔离目录，路径不得含 `..`；任务 `output` 单条 ≤512 KiB；结果只写本地 JSON 文件，不写数据库或外部服务。
检测/噪声：每次成功回传在 `<RESULTS_FILE>` 同目录产生短暂 `.results-*.tmp` 并替换目标文件（文件系统审计与 Sysmon 11 可见改名写入）；`result.saved` 日志只记任务 ID 与请求体字节数，不记 `output` 原文；写失败时 `result.rejected`/`request.failed` 记录短码且任务保持 `delivered`。

### 12. 服务端结构、注册与轮询处理器（`/register`、`/poll`）

本段定义 `Server` 与每请求上下文 `reqCtx`（携带已解析的 `session_id`/`task_id` 供统一访问日志与失败事件引用），并实现 `POST /register`（校验 `agent_id`/`hostname`/`arch`，写入 `sessions` 表并返回 `session_id`/`session_token`/轮询参数）与 `GET /poll`（Bearer 令牌恒定时间校验，取队首任务返回 JSON 或返回无响应体的 `204`）。

```go
// 自研HTTPC2服务端.go 第 12/15 段：服务端结构、请求上下文、注册与轮询处理器

// Server 持有配置、日志器、共享 Store 与操作员令牌摘要，所有 Handler 均为其方法。
type Server struct {
	cfg            *Config
	log            *Logger
	store          *Store
	operatorDigest [32]byte
}

// reqCtx 保存单次请求的响应写端、请求对象及已解析的会话/任务上下文，供统一日志使用。
type reqCtx struct {
	w   http.ResponseWriter
	r   *http.Request
	sid string
	tid string
}

// registerResponse 是 POST /register 成功响应，session_token 只在此返回一次。
type registerResponse struct {
	SessionID    string `json:"session_id"`
	SessionToken string `json:"session_token"`
	PollInterval int    `json:"poll_interval"`
	Jitter       int    `json:"jitter"`
	MaxFrame     int    `json:"max_frame"`
	ServerTS     int64  `json:"server_ts"`
}

// pollTaskResponse 是 GET /poll 命中任务时的响应体字段。
type pollTaskResponse struct {
	TaskID   string   `json:"task_id"`
	Command  string   `json:"command"`
	Args     []string `json:"args"`
	TimeoutS int      `json:"timeout_s"`
}

// registerRequest 是 POST /register 的请求体字段。
type registerRequest struct {
	AgentID  string `json:"agent_id"`
	Hostname string `json:"hostname"`
	Arch     string `json:"arch"`
}

// handleRegister 处理 POST /register：校验字段、分配/复用会话并返回令牌与轮询参数。
func (s *Server) handleRegister(c *reqCtx) *CardError {
	if c.r.Method != http.MethodPost {
		return newErr(1, "E_NOT_FOUND", "path or method not found")
	}
	// 校验 Content-Type 与请求体上限后再解析 JSON
	if ce := checkJSONContentType(c.r); ce != nil {
		return ce
	}
	raw, ce := readBodyLimited(c.r, s.cfg.MaxFrame)
	if ce != nil {
		return ce
	}
	var req registerRequest
	if ce := decodeJSONObject(raw, &req); ce != nil {
		return ce
	}
	// 写入 sessions 表（同 agent_id 复用会话）并取得明文令牌
	sess, token, ce := s.store.Register(req.AgentID, req.Hostname, req.Arch, c.r.RemoteAddr)
	if ce != nil {
		return ce
	}
	resp := registerResponse{
		SessionID: sess.SessionID, SessionToken: token,
		PollInterval: s.cfg.PollInterval, Jitter: s.cfg.Jitter,
		MaxFrame: s.cfg.MaxFrame, ServerTS: time.Now().UnixMilli(),
	}
	writeJSON(c.w, http.StatusOK, resp)
	// 成功日志只记 session_id 与请求体字节数，不记令牌
	n := int64(len(raw))
	c.sid = sess.SessionID
	s.log.emit("INFO", "register.ok", c.sid, "", 0, "session registered",
		logFields{RemoteAddr: c.r.RemoteAddr, Bytes: &n})
	return nil
}

// handlePoll 处理 GET /poll：校验会话令牌，从 tasks[session_id] 取队首任务或返回 204。
func (s *Server) handlePoll(c *reqCtx) *CardError {
	if c.r.Method != http.MethodGet {
		return newErr(1, "E_NOT_FOUND", "path or method not found")
	}
	// Bearer 令牌只接受会话令牌，查找时使用 SHA-256 + ConstantTimeCompare
	tok, ce := extractBearer(c.r)
	if ce != nil {
		return ce
	}
	sess, ce := s.store.LookupByToken(tok)
	if ce != nil {
		return ce
	}
	c.sid = sess.SessionID
	// 取队首 pending 任务并置 delivered；无任务返回 204 空响应
	task, ce := s.store.PopTask(sess.SessionID)
	if ce != nil {
		return ce
	}
	if task == nil {
		c.w.WriteHeader(http.StatusNoContent)
		s.log.emit("INFO", "poll.empty", c.sid, "", 0, "no task pending",
			logFields{RemoteAddr: c.r.RemoteAddr})
		return nil
	}
	// 任务 JSON 只含 task_id/command/args/timeout_s，不携带令牌
	args := append([]string{}, task.Args...)
	resp := pollTaskResponse{TaskID: task.TaskID, Command: task.Command, Args: args, TimeoutS: task.TimeoutS}
	n := int64(writeJSON(c.w, http.StatusOK, resp))
	c.tid = task.TaskID
	s.log.emit("INFO", "poll.task", c.sid, c.tid, 0, "task delivered to agent",
		logFields{RemoteAddr: c.r.RemoteAddr, Bytes: &n})
	return nil
}
```
条件：见卡头前提；`/register` 按需求行不要求 Bearer，`/poll` 要求会话令牌；`204` 响应由 `net/http` 写出且不含响应体、`Content-Type` 与 `Content-Length`。
检测/噪声：`/register` 返回含 `session_token` 的 JSON，`/poll` 产生 `204` 空响应或含 `task_id`/`command`/`args`/`timeout_s` 的 JSON（均为普通 HTTPS 应用数据）；服务端日志记 `register.ok`、`poll.empty`、`poll.task`，鉴权失败记 `auth.fail`。

### 13. 结果回传、操作端入队与健康检查处理器（`/result`、`/task`、`/healthz`）

本段实现 `POST /result`（会话令牌校验、`task_id`/`exit_code` 校验、状态迁移与结果落盘）、`POST /task`（独立操作员令牌摘要比较、`command`/`args`/`timeout_s` 缺省处理、入队与 `task_id` 分配）和无需鉴权的 `GET /healthz`；其余方法与非 JSON 媒体类型按统一短码拒绝。

```go
// 自研HTTPC2服务端.go 第 13/15 段：结果回传、操作端入队与健康检查处理器

// resultRequest 是 POST /result 的请求体字段；exit_code 用指针区分缺失与 0。
type resultRequest struct {
	TaskID   string `json:"task_id"`
	Output   string `json:"output"`
	ExitCode *int   `json:"exit_code"`
}

// resultResponse 是 POST /result 成功响应；duplicate 仅在重复回传时为 true。
type resultResponse struct {
	Received  bool   `json:"received"`
	Duplicate bool   `json:"duplicate,omitempty"`
	TaskID    string `json:"task_id"`
	State     string `json:"state"`
}

// taskRequest 是 POST /task 的请求体字段；timeout_s 省略时默认 30。
type taskRequest struct {
	SessionID string   `json:"session_id"`
	Command   string   `json:"command"`
	Args      []string `json:"args"`
	TimeoutS  *int     `json:"timeout_s"`
}

// taskEnqueuedResponse 是 POST /task 成功响应（201）。
type taskEnqueuedResponse struct {
	TaskID    string `json:"task_id"`
	SessionID string `json:"session_id"`
	State     string `json:"state"`
	Queued    int    `json:"queued"`
}

// healthResponse 是 GET /healthz 的响应体。
type healthResponse struct {
	Status  string `json:"status"`
	Version string `json:"version"`
}

// handleResult 处理 POST /result：校验会话令牌与字段，置任务 completed 并落盘结果 JSON。
func (s *Server) handleResult(c *reqCtx) *CardError {
	if c.r.Method != http.MethodPost {
		return newErr(1, "E_NOT_FOUND", "path or method not found")
	}
	tok, ce := extractBearer(c.r)
	if ce != nil {
		return ce
	}
	sess, ce := s.store.LookupByToken(tok)
	if ce != nil {
		return ce
	}
	c.sid = sess.SessionID
	// 校验媒体类型、请求体上限与 JSON 结构
	if ce := checkJSONContentType(c.r); ce != nil {
		return ce
	}
	raw, ce := readBodyLimited(c.r, s.cfg.MaxFrame)
	if ce != nil {
		return ce
	}
	var req resultRequest
	if ce := decodeJSONObject(raw, &req); ce != nil {
		return ce
	}
	// task_id 必须是 16 位小写十六进制；exit_code 必须给出且在 0-255
	if !hexIDPattern.MatchString(req.TaskID) {
		return newErr(1, "E_ARG", "invalid task_id")
	}
	if req.ExitCode == nil {
		return newErr(1, "E_ARG", "exit_code is required")
	}
	if *req.ExitCode < 0 || *req.ExitCode > 255 {
		return newErr(1, "E_ARG", "exit_code out of range 0-255")
	}
	if len(req.Output) > maxOutputBytes {
		return newErr(1, "E_ARG", "output exceeds 512 KiB")
	}
	if !utf8.ValidString(req.Output) {
		return newErr(3, "E_JSON", "output is not valid UTF-8")
	}
	c.tid = req.TaskID
	rec, duplicate, ce := s.store.CompleteTask(sess.SessionID, req.TaskID, req.Output, *req.ExitCode)
	if ce != nil {
		return ce
	}
	writeJSON(c.w, http.StatusOK, resultResponse{
		Received: true, Duplicate: duplicate, TaskID: rec.TaskID, State: "completed",
	})
	// 日志只记任务 ID 与请求体长度，不写 output 原文
	n := int64(len(raw))
	msg := "result persisted to local json"
	if duplicate {
		msg = "duplicate result accepted without rewrite"
	}
	s.log.emit("INFO", "result.saved", c.sid, c.tid, 0, msg,
		logFields{RemoteAddr: c.r.RemoteAddr, Bytes: &n})
	return nil
}

// handleTask 处理 POST /task：校验操作员令牌与字段，为指定会话入队并分配 task_id。
func (s *Server) handleTask(c *reqCtx) *CardError {
	if c.r.Method != http.MethodPost {
		return newErr(1, "E_NOT_FOUND", "path or method not found")
	}
	// 操作员令牌独立于会话令牌，摘要用 ConstantTimeCompare 比较
	tok, ce := extractBearer(c.r)
	if ce != nil {
		return ce
	}
	if !digestEqual(tokenDigest(tok), s.operatorDigest) {
		return newErr(4, "E_AUTH", "operator token rejected")
	}
	if ce := checkJSONContentType(c.r); ce != nil {
		return ce
	}
	raw, ce := readBodyLimited(c.r, s.cfg.MaxFrame)
	if ce != nil {
		return ce
	}
	var req taskRequest
	if ce := decodeJSONObject(raw, &req); ce != nil {
		return ce
	}
	if hexIDPattern.MatchString(req.SessionID) {
		c.sid = req.SessionID
	}
	// timeout_s 省略时默认 30 秒；给出时由 Store 校验 1-3600 范围
	timeoutS := 30
	if req.TimeoutS != nil {
		timeoutS = *req.TimeoutS
	}
	if req.Args == nil {
		req.Args = []string{}
	}
	task, queued, ce := s.store.Enqueue(req.SessionID, req.Command, req.Args, timeoutS)
	if ce != nil {
		return ce
	}
	c.sid = task.SessionID
	c.tid = task.TaskID
	writeJSON(c.w, http.StatusCreated, taskEnqueuedResponse{
		TaskID: task.TaskID, SessionID: task.SessionID, State: "pending", Queued: queued,
	})
	n := int64(len(raw))
	s.log.emit("INFO", "task.enqueued", c.sid, c.tid, 0, "task enqueued for session",
		logFields{RemoteAddr: c.r.RemoteAddr, Bytes: &n})
	return nil
}

// handleHealthz 处理无需鉴权的存活检查，返回固定 JSON。
func (s *Server) handleHealthz(c *reqCtx) *CardError {
	if c.r.Method != http.MethodGet {
		return newErr(1, "E_NOT_FOUND", "path or method not found")
	}
	writeJSON(c.w, http.StatusOK, healthResponse{Status: "ok", Version: "1.0"})
	return nil
}
```
条件：见卡头前提；`/result` 只接受已由 `/poll` 投递的任务（`delivered` 状态）；`/task` 必须使用 `<OPERATOR_TOKEN>` 且 `session_id` 已注册；`/healthz` 不鉴权但不返回会话或任务信息。
检测/噪声：`/result` 成功写 `<RESULTS_FILE>` 并产生 `result.saved`，失败按短码记 `request.failed`/`auth.fail`；`/task` 入队记 `task.enqueued`；`/healthz` 只有 `http.request` 访问日志，可用于构造周期性健康检查基线噪声。

### 14. 路由与访问日志、HTTP 服务器超时与优雅退出

本段组合单文件程序：`ServeHTTP` 按精确路径分发五个端点，统一写 D03 错误信封并记录 `http.request` 访问日志与 `auth.fail`/`request.failed` 失败事件；`runServer` 组装 `Store`、TLS 1.3 配置与 `net/http.Server` 超时，监听后等待 `SIGINT`/`SIGTERM` 并以 `Shutdown(ctx)` 优雅关闭。

```go
// 自研HTTPC2服务端.go 第 14/15 段：路由与访问日志、HTTP 服务器超时配置与优雅退出

// newServer 初始化 Server 并预计算操作员令牌摘要。
func newServer(cfg *Config, log *Logger, store *Store) *Server {
	return &Server{cfg: cfg, log: log, store: store, operatorDigest: tokenDigest(cfg.OperatorToken)}
}

// statusRecorder 包装 ResponseWriter 记录实际状态码与响应字节数，供访问日志使用。
type statusRecorder struct {
	http.ResponseWriter
	status  int
	written int64
}

// WriteHeader 记录首次写出的状态码并转发给底层 ResponseWriter。
func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

// Write 记录响应体字节数并转发写入。
func (r *statusRecorder) Write(p []byte) (int, error) {
	n, err := r.ResponseWriter.Write(p)
	r.written += int64(n)
	return n, err
}

// ServeHTTP 按路径分发端点，统一写错误信封，并记录访问日志与失败事件。
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
	c := &reqCtx{w: rec, r: r}
	var ce *CardError
	// 按精确路径分发；未知路径与方法均按 E_NOT_FOUND 返回 404
	switch r.URL.Path {
	case "/register":
		ce = s.handleRegister(c)
	case "/poll":
		ce = s.handlePoll(c)
	case "/result":
		ce = s.handleResult(c)
	case "/task":
		ce = s.handleTask(c)
	case "/healthz":
		ce = s.handleHealthz(c)
	default:
		ce = newErr(1, "E_NOT_FOUND", "path not found")
	}
	if ce != nil {
		writeError(rec, c.sid, c.tid, ce)
	}
	// 访问日志固定记录方法、路径、状态码、响应字节数与耗时
	dur := time.Since(start).Milliseconds()
	s.log.emit("INFO", "http.request", c.sid, c.tid, 0,
		fmt.Sprintf("http request method=%s path=%s status=%d", r.Method, sanitizeText(r.URL.Path, 128), rec.status),
		logFields{RemoteAddr: r.RemoteAddr, Bytes: &rec.written, DurationMS: &dur})
	if ce != nil {
		// 失败事件：401 归 auth.fail，其余归 request.failed，err 含短码与原因
		event := "request.failed"
		level := "WARN"
		if ce.Short == "E_AUTH" || ce.Short == "E_PERM" {
			event = "auth.fail"
		}
		if ce.Code == 2 && ce.Short == "E_INTERNAL" {
			level = "ERROR"
		}
		s.log.emit(level, event, c.sid, c.tid, ce.Code, sanitizeText(ce.Detail, 200),
			logFields{Err: ce.Short + ": " + sanitizeText(ce.Detail, 120), RemoteAddr: r.RemoteAddr, DurationMS: &dur})
	}
}

// serverErrorWriter 把 net/http 标准库错误输出转为 JSON Lines 日志，保持输出格式一致。
type serverErrorWriter struct{ log *Logger }

// Write 实现 io.Writer，把标准库错误文本记为 WARN 级别 http.server_error。
func (w serverErrorWriter) Write(p []byte) (int, error) {
	text := sanitizeText(strings.TrimSpace(string(p)), 200)
	w.log.emit("WARN", "http.server_error", "", "", 2, "http server error", logFields{Err: text})
	return len(p), nil
}

// isAddrInUse 判断监听错误是否由端口占用导致（跨平台按错误文本识别）。
func isAddrInUse(err error) bool {
	if err == nil {
		return false
	}
	msg := strings.ToLower(err.Error())
	return strings.Contains(msg, "address already in use") ||
		strings.Contains(msg, "only one usage of each socket address")
}

// runServer 启动 HTTPS 服务端并阻塞至收到退出信号或服务异常；返回 nil 表示优雅退出成功。
func runServer(cfg *Config, log *Logger) *CardError {
	// 加载结果文件、准备证书/Store、监听端口依次进行，任何一步失败都不进入服务循环
	store, ce := newStore(cfg.AgentTokenSeed, cfg.ResultsFile)
	if ce != nil {
		return ce
	}
	tlsCfg, ce := loadOrCreateTLS(cfg, log)
	if ce != nil {
		return ce
	}
	srv := newServer(cfg, log, store)
	addr := net.JoinHostPort(cfg.ListenAddr, strconv.Itoa(cfg.C2Port))
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		if isAddrInUse(err) {
			return newErr(2, "E_NET", "listen address already in use")
		}
		if os.IsPermission(err) {
			return newErr(4, "E_PERM", "listen permission denied")
		}
		return newErr(2, "E_NET", "listen failed")
	}
	// 显式设置读写与空闲超时，防止慢速连接长期占用；ErrorLog 接入 JSON 日志
	httpSrv := &http.Server{
		Handler: srv, TLSConfig: tlsCfg,
		ReadHeaderTimeout: readHeaderTimeout, ReadTimeout: readTimeout,
		WriteTimeout: writeTimeout, IdleTimeout: idleTimeout,
		ErrorLog: stdlog.New(serverErrorWriter{log: log}, "", 0),
	}
	errCh := make(chan error, 1)
	// ServeTLS 使用 TLSConfig 中已加载的证书，空字符串证书路径合法
	go func() { errCh <- httpSrv.ServeTLS(ln, "", "") }()
	log.emit("INFO", "server.started", "", "", 0, "https c2 server listening", logFields{RemoteAddr: addr})
	// 等待 SIGINT/SIGTERM 或服务异常退出
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	select {
	case err := <-errCh:
		if err != nil && !errors.Is(err, http.ErrServerClosed) {
			return newErr(2, "E_NET", "server stopped unexpectedly")
		}
		return nil
	case <-ctx.Done():
		log.emit("INFO", "server.shutdown", "", "", 0, "shutdown signal received", logFields{})
		// 5 秒内停止接收新连接并等待在途请求结束，超时则强制关闭
		shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
		defer cancel()
		if err := httpSrv.Shutdown(shutdownCtx); err != nil {
			_ = httpSrv.Close()
			return newErr(2, "E_TIMEOUT", "graceful shutdown timed out")
		}
		// 读取 ServeTLS 的结束状态，确认不是非预期错误
		select {
		case err := <-errCh:
			if err != nil && !errors.Is(err, http.ErrServerClosed) {
				return newErr(2, "E_NET", "server stopped with error during shutdown")
			}
		case <-time.After(2 * time.Second):
		}
		return nil
	}
}
```
条件：见卡头前提；监听地址只允许回环或私网 IP，端口被占用退出 2，绑定权限不足退出 4；收到 `SIGINT`/`SIGTERM` 后 5 秒内完成 `Shutdown(ctx)` 退出 0，否则 `Close()` 后退出 2。
检测/噪声：监听期间可见 `127.0.0.1:<C2_PORT>` 或私网地址端口的 LISTEN 与 TLS 1.3 握手；每个请求产生 `http.request` 日志，失败请求另记 `auth.fail`/`request.failed`；标准库错误输出转为 `http.server_error`，不产生非 JSON 行。

### 15. 离线自检与 `main` 入口

本段实现 `--selftest` 与进程入口：自检在系统临时目录内生成并加载自签 CA/服务端证书、核对 TLS 最低版本 1.3、令牌派生/比较、严格 JSON 重复键拒绝、`Store` 注册/入队/出队/结果落盘回读与非法令牌拒绝，不打开监听端口并在退出时删除临时目录；`realMain` 统一把配置错误、打开日志失败、自检失败与服务端错误映射为 D02 退出码 0–4 并写 `fatal` 日志。

```go
// 自研HTTPC2服务端.go 第 15/15 段：离线自检与 main 入口错误归类

// runSelftest 在临时目录完成配置、证书、令牌、队列与落盘自检，不打开监听端口。
func runSelftest(cfg *Config, log *Logger) *CardError {
	tmp, err := os.MkdirTemp("", "cskf-selftest-")
	if err != nil {
		if os.IsPermission(err) {
			return newErr(4, "E_PERM", "selftest temp dir denied")
		}
		return newErr(2, "E_INTERNAL", "selftest temp dir failed")
	}
	defer os.RemoveAll(tmp)
	// 1) 在临时目录生成/加载自签 CA 与服务端证书，确认 TLS 最低版本为 1.3
	testCfg := *cfg
	testCfg.TLSCA = filepath.Join(tmp, "certs", "ca.crt")
	testCfg.TLSCert = filepath.Join(tmp, "certs", "server.crt")
	testCfg.TLSKey = filepath.Join(tmp, "certs", "server.key")
	tlsCfg, ce := loadOrCreateTLS(&testCfg, log)
	if ce != nil {
		return ce
	}
	if tlsCfg.MinVersion != tls.VersionTLS13 || len(tlsCfg.Certificates) != 1 {
		return newErr(3, "E_VERIFY", "tls config check failed")
	}
	// 2) 令牌派生确定性、摘要恒定时间比较与字符集格式
	tokA := deriveSessionToken(cfg.AgentTokenSeed, "a1b2c3d4e5f60718")
	tokB := deriveSessionToken(cfg.AgentTokenSeed, "a1b2c3d4e5f60718")
	if tokA != tokB || !tokenPattern.MatchString(tokA) ||
		!digestEqual(tokenDigest(tokA), tokenDigest(tokB)) ||
		digestEqual(tokenDigest(tokA), tokenDigest("wrong-token-00000000")) {
		return newErr(3, "E_VERIFY", "token derivation check failed")
	}
	// 3) 严格 JSON：重复键拒绝、合法注册对象通过
	if rejectDuplicateKeys([]byte(`{"a":1,"a":2}`)) == nil {
		return newErr(3, "E_VERIFY", "duplicate key rejection check failed")
	}
	if ce := decodeJSONObject([]byte(`{"agent_id":"imp-lab-0001","hostname":"lab-win01","arch":"x64"}`), &registerRequest{}); ce != nil {
		return newErr(3, "E_VERIFY", "request JSON decode check failed")
	}
	// 4) Store：注册、入队、出队、结果落盘回读与令牌匹配
	store, ce := newStore(cfg.AgentTokenSeed, filepath.Join(tmp, "out", "results.json"))
	if ce != nil {
		return ce
	}
	sess, tok, ce := store.Register("imp-lab-0001", "lab-win01", "x64", "127.0.0.1:0")
	if ce != nil {
		return ce
	}
	if _, _, ce := store.Enqueue(sess.SessionID, "echo", []string{"lab-ok"}, 30); ce != nil {
		return ce
	}
	task, ce := store.PopTask(sess.SessionID)
	if ce != nil || task == nil {
		return newErr(3, "E_VERIFY", "queue check failed")
	}
	rec, dup, ce := store.CompleteTask(sess.SessionID, task.TaskID, "lab-ok\n", 0)
	if ce != nil || dup || rec.TaskID != task.TaskID {
		return newErr(3, "E_VERIFY", "result completion check failed")
	}
	// 回读结果文件确认 JSON 结构与记录数一致
	rawResults, err := os.ReadFile(store.resultsPath)
	if err != nil {
		return newErr(2, "E_INTERNAL", "selftest results read failed")
	}
	var loaded []ResultRecord
	if err := json.Unmarshal(rawResults, &loaded); err != nil || len(loaded) != 1 || loaded[0].ExitCode != 0 {
		return newErr(3, "E_VERIFY", "results persistence check failed")
	}
	if _, ce := store.LookupByToken(tok); ce != nil {
		return newErr(3, "E_VERIFY", "session token lookup check failed")
	}
	if _, ce := store.LookupByToken("wrong-token-00000000"); ce == nil {
		return newErr(3, "E_VERIFY", "invalid token rejection check failed")
	}
	// 自检成功：日志写 selftest.ok，stdout 打印可迁移摘要
	log.emit("INFO", "selftest.ok", "", "", 0, "offline config, cert and queue selftest passed",
		logFields{RemoteAddr: net.JoinHostPort(cfg.ListenAddr, strconv.Itoa(cfg.C2Port))})
	fmt.Printf("selftest ok: listen=%s:%d tls_min=1.3 token_cmp=1 queue=1 persist=1 no_network=1\n",
		cfg.ListenAddr, cfg.C2Port)
	return nil
}

// realMain 串联参数解析、配置合并、日志初始化、自检或服务启动，并返回 D02 退出码。
func realMain(args []string) int {
	o, help, ce := parseCLI(args)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	if help {
		usage()
		return 0
	}
	cfg, ce := mergeConfig(o)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	// 自检模式固定把日志写 stderr，不创建 <LOG_FILE>
	logPath := cfg.LogFile
	if cfg.Selftest {
		logPath = "-"
	}
	log, ce := openLogger(logPath, cfg.LogLevel)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	defer log.Close()
	// 未知配置字段只记数量，不打印字段名与值
	if len(cfg.UnknownKeys) > 0 {
		n := int64(len(cfg.UnknownKeys))
		log.emit("WARN", "config.unknown_fields", "", "", 0, "unknown config fields ignored", logFields{Bytes: &n})
	}
	log.emit("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: listen=%s:%d poll_interval=%d jitter=%d selftest=%t",
			cfg.ListenAddr, cfg.C2Port, cfg.PollInterval, cfg.Jitter, cfg.Selftest), logFields{})
	if cfg.Selftest {
		if ce := runSelftest(cfg, log); ce != nil {
			log.emit("ERROR", "fatal", "", "", ce.Code, "selftest aborted",
				logFields{Err: ce.Short + ": " + ce.Detail})
			fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
			return ce.Code
		}
		return 0
	}
	if ce := runServer(cfg, log); ce != nil {
		log.emit("ERROR", "fatal", "", "", ce.Code, "server aborted",
			logFields{Err: ce.Short + ": " + ce.Detail})
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	return 0
}

// main 是进程入口，把 realMain 的退出码交给 os.Exit。
func main() {
	os.Exit(realMain(os.Args[1:]))
}
```
条件：见卡头前提；`--selftest` 需要系统临时目录可写且 `CSKF_OPERATOR_TOKEN`/`CSKF_AGENT_TOKEN_SEED` 合法；不打开监听端口、不访问外部网络，临时目录退出时删除。
检测/噪声：自检仅在系统临时目录创建并删除短暂证书/结果文件，不产生监听与网络连接；stdout 输出 `selftest ok: ... no_network=1`，日志输出 `config.loaded` 与 `selftest.ok`；失败时打印 `fatal [<短码>]: <原因>` 并返回 0–4。

## 预期行为与失败分支

| 情况 | 预期行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法，不读配置、不创建日志文件、不监听 | 0 | `E_OK` |
| `--selftest` | 临时目录生成/加载自签 CA 与服务端证书，校验 `MinVersion=TLS1.3`、令牌派生与比较、重复键拒绝、注册/入队/出队/结果落盘回读；输出 `selftest ok: ... no_network=1` | 0 | `E_OK`（`selftest.ok`） |
| 首次正常启动（证书不存在） | 生成 CA/服务端证书与私钥（`0600`）→ 加载 → `net.Listen` → `ServeTLS` 监听并打印 `server.started` | 0（退出时） | `E_OK`（`cert.generated`/`server.started`） |
| 正常注册 → 轮询 → 入队 → 结果 | `POST /register` 返回 `200` 与 `session_id`/`session_token`；无任务 `GET /poll` 返回 `204`；`POST /task` 返回 `201` 与 `task_id`；`GET /poll` 返回 `200` 任务 JSON；`POST /result` 返回 `200`，结果写入 `<RESULTS_FILE>` | 服务继续运行 | `E_OK`（`register.ok`/`poll.empty`/`task.enqueued`/`poll.task`/`result.saved`） |
| 注册字段非法（`agent_id` 超 64 或含非法字符、`hostname` 空/超 255/含控制字符、`arch` 非小写） | 不写 `sessions` 表，返回 `400` error 信封 | 服务继续运行 | `E_ARG`（`request.failed`） |
| 同 `agent_id` 再次注册 | 复用原 `session_id` 与派生令牌，只更新 `hostname`/`arch`/`last_seen` | 服务继续运行 | `E_OK`（`register.ok`） |
| `/poll` 缺少、重复、格式错误或错误的 Bearer 令牌 | 不回显令牌内容，返回 `401`、`WWW-Authenticate: Bearer realm="cskf"` 与 `E_AUTH` error 信封 | 服务继续运行 | `E_AUTH`（`auth.fail`） |
| `/poll` 无待取任务 | 返回 `204 No Content`，无响应体、`Content-Type`、`Content-Length` | 服务继续运行 | `E_OK`（`poll.empty`） |
| `/task` 使用会话令牌或错误操作员令牌 | 操作员摘要比较失败，返回 `401 E_AUTH` | 服务继续运行 | `E_AUTH`（`auth.fail`） |
| `/task` 指向未注册 `session_id` | 不分配 `task_id`，返回 `404 E_NOT_FOUND` | 服务继续运行 | `E_NOT_FOUND`（`request.failed`） |
| `/task` 字段缺失或越界（`command` 空/超 128、`args` 超 32 项或单参数超 512 字节、`timeout_s` 超 1–3600） | 不入队，返回 `400 E_ARG` | 服务继续运行 | `E_ARG`（`request.failed`） |
| `/result` 的 `task_id` 不存在 | 不写结果文件，返回 `404 E_NOT_FOUND` | 服务继续运行 | `E_NOT_FOUND`（`request.failed`） |
| `/result` 的任务属于其他会话 | 不泄露任务内容，返回 `401 E_PERM` | 服务继续运行 | `E_PERM`（`auth.fail`） |
| `/result` 对未投递（`pending`）任务回传 | 不变更状态，返回 `409 E_TIMEOUT`（冲突类） | 服务继续运行 | `E_TIMEOUT`（`request.failed`） |
| `/result` 对已完成任务重复回传 | 幂等返回 `200`、`duplicate=true`，不重复写结果文件 | 服务继续运行 | `E_OK`（`result.saved` 说明为 duplicate） |
| 请求体超过 `<MAX_FRAME>`（`Content-Length` 或分块超限） | 不解析 JSON，返回 `413 E_FRAME` | 服务继续运行 | `E_FRAME`（`request.failed`） |
| 请求体空、非 UTF-8、带 BOM、重复键、非对象或 JSON 畸形 | 返回 `400 E_JSON`，不修改状态 | 服务继续运行 | `E_JSON`（`request.failed`） |
| `Content-Type` 非 `application/json` | 返回 `400 E_TYPE` | 服务继续运行 | `E_TYPE`（`request.failed`） |
| 未知路径或方法不匹配（如 `POST /poll`、`GET /task`） | 返回 `404 E_NOT_FOUND` | 服务继续运行 | `E_NOT_FOUND`（`request.failed`） |
| 结果落盘权限不足或重命名失败 | 返回 `401 E_PERM` 或 `503 E_INTERNAL`，任务保持 `delivered` 供代理重试，旧结果文件不被破坏 | 服务继续运行 | `E_PERM`/`E_INTERNAL`（`request.failed`） |
| 三个证书文件只存在 1–2 个、CA 非 PEM 或密钥对不匹配 | 启动阶段拒绝，不绑定端口 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件缺失（显式）/ JSON 非法/字段类型错误 | 显式缺失退出 1；BOM/非 UTF-8/重复键/非对象/超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`） | 1 或 3 | `E_ARG` / `E_JSON` / `E_VERIFY` |
| 令牌缺失/格式不符、监听地址为公网或通配、数值越界、路径含 `..` | `validateConfig` 拒绝，不创建日志以外的文件 | 1 | `E_ARG`（`fatal`） |
| 监听端口被占用 | `net.Listen` 失败，不进入服务循环 | 2 | `E_NET`（`fatal`） |
| 绑定端口或写日志/结果/证书目录权限不足 | 返回权限错误，不继续启动 | 4 | `E_PERM`（`fatal`） |
| 收到 `SIGINT`/`SIGTERM` | 记 `server.shutdown`，5 秒内完成 `Shutdown(ctx)` 并退出 0；超时则 `Close()` 并退出 2 | 0 或 2 | `E_OK` / `E_TIMEOUT` |
| 进程在 `delivered` 结果落盘前被强杀或重启 | 内存 `sessions`/`tasks` 清空，代理需重新注册；`<RESULTS_FILE>` 保留已落盘记录，`.results-*.tmp` 若残留由清理步骤删除 | — | 重启后重建会话 |
| 与 D04 契约差异（`GET /poll`、`POST /task`、字段名、无租约/分片/长轮询） | 按本卡简化口径响应；与配套 D04 代理对接需按第 10 条做适配，不冒充 D04 完整实现 | — | — |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 第 1–3 节（HTTP(S) 与 TLS 指纹分层观测）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未启动服务端、未抓包、未加载 IDS/Sysmon 规则，规则名与阈值**写卡时回填**。

- **周期性 HTTPS 轮询与状态码模式**：配套代理按 `<POLL_INTERVAL>` 叠加 `<JITTER>` 周期调用 `GET /poll`，无任务返回 `204`、有任务返回 `200`，任务执行后 `POST /result`；`POST /register` 与操作端 `POST /task` 稀疏出现，`GET /healthz` 可能被健康检查或扫描器触发。Zeek `http.log`（`method`、`uri`、`status_code`、`request_body_length`、`response_body_length`、`user_agent`）与 Suricata `eve.json` 的 `http` 字段可记录方法/URI/状态码/体积序列：同一对端固定周期出现 `GET /poll` + `204/200` 且穿插 `POST /result`、请求带 `Authorization` 头（头值不应入库或入日志）是主要线索；`204` 的响应体长度应为 0、`200` 任务响应体通常只有几十到几百字节。短连接/长连接复用取决于客户端，不能以单一连接时长定性。规则名与阈值**写卡时回填**。
- **`Authorization` 头与固定 UA / 请求头组合**：本卡服务端不读取 `User-Agent`，客户端 UA 与头顺序由配套 [HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md) 或测试脚本决定（该卡 UA 为 `CSKF-Lab-Beacon/1.0`）；明文 HTTP 头在 TLS 内不可见于包级抓包，但 Zeek 在 TLS 解密或端点代理/服务端访问日志可见；服务端 `http.request` 日志只记方法/路径/状态码/字节数，不记 `Authorization`。若检测设备能看到请求头（TLS 终止代理或端点侧采集），优先观察「同一进程固定 UA + 固定路径三件套 `/register`、`/poll`、`/result` + 固定周期」组合，不把单一 UA 当作定性依据。规则名与阈值**写卡时回填**。
- **TLS 1.3 与自签证书特征**：本卡固定 `MinVersion: tls.VersionTLS13` 且首次启动本地生成 CA/服务端证书，证书 `Subject` 为 `CN=cskf-lab-server, O=CSKF Lab`、签发者为 `CN=CSKF Lab Test CA`、SAN 含 `localhost`/`127.0.0.1`/`::1`（私网监听地址也在 SAN），有效期一年。Zeek `ssl.log`（`version`、`server_name`、`issuer`、`subject`、`ja3`/`ja4` 视版本）与 Suricata `tls` 字段可见 TLS 1.3 协商与自签链；Go 标准库 TLS 客户端/服务端默认密码套件顺序与扩展组合形成特定 JA3/JA4 指纹，与常见浏览器不同，但同版本 Go 程序共享指纹，不能单独定性。检测重点是「未受本机信任库信任的自签证书 + 固定 CN/有效期 + 非浏览器客户端 TLS 指纹」与主机侧进程关联。规则名与阈值**写卡时回填**。
- **服务端访问日志与内存表/结果文件**：`<LOG_FILE>` JSON Lines 中 `http.request`、`register.ok`、`poll.empty`、`poll.task`、`task.enqueued`、`result.saved`、`auth.fail`、`request.failed` 事件形成完整审计链：可按 `session_id` 串联注册 → 轮询 → 入队 → 回传，按 `rc`/`err` 筛出 401（`auth.fail`）、413/400（`request.failed`）；`sessions`/`tasks` 只存在于内存（进程重启清空，无法从磁盘取证），结果落在 `<RESULTS_FILE>` JSON 数组（含 `task_id`、`session_id`、`agent_id`、`exit_code`、`output`、`completed_at`），`output` 可能含命令输出或测试回显，属需脱敏的敏感内容。文件系统审计或 Sysmon 11（`FileCreate`）可见 `<RESULTS_FILE>` 及短暂 `.results-*.tmp` 的创建/改名与证书/日志文件写入。规则名与阈值**写卡时回填**。
- **主机侧连接与进程**：测试或配套代理访问本服务端时，客户端主机可见 Sysmon 3（`NetworkConnect`，`DestinationPort=<C2_PORT>`、`Initiated=true`）与可能的 Sysmon 1（`ProcessCreate`）；服务端主机可见对应入站连接与 `127.0.0.1:<C2_PORT>`/私网地址 LISTEN（`netstat -ano`、`ss -lntp`）。Windows 上若启用回环过滤需按采集策略核对；服务端进程若由脚本/`go run` 启动，进程命令行含 `自研HTTPC2服务端` 或构建出的可执行文件名与监听参数，应纳入基线白名单外进程巡检。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **误报条件**：正常 Web API 也可能使用 `GET` 轮询 + `204`、`POST` 回传与 `Authorization: Bearer` 头；`/healthz`、TLS 1.3、Go 标准库 TLS 指纹与自签测试证书在开发/测试环境常见。判定需叠加「固定周期 + 三端点组合 + 注册返回会话令牌 + 自签内部 CA + 同主机进程/文件写入」等多层证据；单看端口 `<C2_PORT>`、单一 `204` 响应或单个 UA 不足以定性。
- **ATT&CK 回填**：`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>，Command and Control 战术；注册、轮询、结果回传与任务下发均封装在 HTTPS 请求/JSON 中）；`T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573/002/>；TLS 1.3 加密承载通道，按需选记）。库内 [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 已覆盖 HTTP(S)/Malleable profile 与 TLS 指纹观测面，尚无本卡专用成品规则，专用规则名与阈值**写卡时回填**。

## 清理与回滚

- 正常停止服务：前台运行时按 `Ctrl+C`（发送 `SIGINT`）或在 Linux 执行 `kill -TERM <PID>`，等待日志出现 `server.shutdown` 且进程退出 0；确认 `Shutdown(ctx)` 在 5 秒内完成，无残留连接。不要对测试机执行宽泛 `pkill`，只结束自己启动的测试进程。
- 删除测试产物：删除编译产物 `c2server.exe`/`c2server`、生成的 `certs/`（`ca.crt`、`server.crt`、`server.key`）、`out/results.json`、结果同目录残留 `.results-*.tmp`、`cskf.jsonl` 与临时 `cskf.json`；本卡不依赖外部服务，正常路径无数据库或代理转发规则改动。
- 清除临时环境变量：Bash 执行 `unset CSKF_CONFIG CSKF_LISTEN_ADDR CSKF_C2_PORT CSKF_POLL_INTERVAL CSKF_JITTER CSKF_MAX_FRAME CSKF_OPERATOR_TOKEN CSKF_AGENT_TOKEN_SEED CSKF_TLS_CA CSKF_TLS_CERT CSKF_TLS_KEY CSKF_LOG_FILE CSKF_LOG_LEVEL CSKF_RESULTS_FILE`；PowerShell 执行 `Remove-Item Env:CSKF_*`；若临时给测试机导入了测试 CA 到系统信任库（本卡不要求导入，`curl --cacert` 即可），从“受信任的根证书颁发机构”/系统 CA store 删除 `CSKF Lab Test CA` 并复验。
- 异常强制回滚：若进程被强杀或监听异常，先确认进程已退出；`netstat -ano | findstr :<C2_PORT>`（Windows）或 `ss -lntp | grep ':<C2_PORT>\b'`（Linux）应无对应监听；删除残留临时文件与半截结果，必要时恢复测试虚拟机快照；不手工修改系统证书库或删除非本卡创建的文件。
- 复验方法：重新执行 `go build -o c2server.exe 自研HTTPC2服务端.go` 与 `CSKF_OPERATOR_TOKEN=$(openssl rand -hex 16) CSKF_AGENT_TOKEN_SEED=$(openssl rand -hex 16) ./c2server.exe --selftest` 应返回 0 且末行含 `no_network=1`；`git status` 只显示本卡新增/修改，不含编译产物、证书、日志、结果 JSON 与真实令牌；若用 curl 自检请求，使用 `curl --cacert <TLS_CA> ...` 而不是 `-k`，并核对 `curl` 输出中无 `session_token` 之外的敏感信息。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、依赖基线与分段规则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-95 需求行与交付约定）、[代码卡目录 README](../README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03：信封字段、`error` 信封与 `rc` 分类）、[server/API契约](API契约.md)（R-C2X-D04：`/register`、`/poll`、`/result`、操作端与租约/分片契约，本文第 10 条列出简化差异）。
- [HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01：配套代理骨架、UA 与 D04 信封字段对照）、[自签测试 CA 与证书校验覆盖](../transport/自签测试CA与校验.md)（R-C2X-57：自签测试 CA 与客户端校验方式）。
- [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：HTTP(S) 周期、TLS 指纹、自签证书与主机侧观测面。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Go `net/http`：`Server` 字段与 `Shutdown` | <https://pkg.go.dev/net/http#Server> ；<https://pkg.go.dev/net/http#Server.Shutdown> | `ReadHeaderTimeout`、`ReadTimeout`、`WriteTimeout`、`IdleTimeout`、`TLSConfig`、`ErrorLog` 与 `Shutdown(ctx)` 语义 |
| Go `crypto/tls`：`Config.MinVersion` 与 `VersionTLS13` | <https://pkg.go.dev/crypto/tls#Config> | TLS 1.3 最低版本与证书加载方式 |
| Go `crypto/x509`：`CreateCertificate`、`ParseCertificate`、`MarshalECPrivateKey` | <https://pkg.go.dev/crypto/x509> | 本地生成自签 CA/服务端证书、`IsCA`、`ExtKeyUsageServerAuth` 与 SAN 字段 |
| Go `crypto/subtle`：`ConstantTimeCompare` | <https://pkg.go.dev/crypto/subtle#ConstantTimeCompare> | 等长字节切片的恒定时间比较语义 |
| Go `crypto/hmac`、`crypto/sha256`、`crypto/rand` | <https://pkg.go.dev/crypto/hmac> ；<https://pkg.go.dev/crypto/sha256> ；<https://pkg.go.dev/crypto/rand> | 会话令牌派生、摘要比较与随机 `session_id`/`task_id` 生成 |
| Go Downloads | <https://go.dev/dl/> | 基线版本 Go 1.22+；核对时 Stable 为 go1.27.5、go1.26.12（D02 第 8 节，2026-12-22） |
| RFC 9110：HTTP Semantics | <https://www.rfc-editor.org/rfc/rfc9110> | `204 No Content` 无响应体（§15.3.5）、`401` 与 `WWW-Authenticate`（§15.5.2）、`413`（§15.5.14） |
| RFC 6750：Bearer Token Usage | <https://www.rfc-editor.org/rfc/rfc6750> | `Authorization: Bearer`、401 `WWW-Authenticate` 与 `error="invalid_token"` 约定（本卡使用固定 realm 短语） |
| RFC 8259：JSON Data Interchange Format | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法、UTF-8 与不允许注释/尾随逗号 |
| RFC 6585：Additional HTTP Status Codes | <https://www.rfc-editor.org/rfc/rfc6585> | 第 4 节 `429 Too Many Requests`（D02 错误映射表引用，本卡未实现限流） |
| MITRE ATT&CK：T1071.001 Web Protocols；T1573.002 Asymmetric Cryptography | <https://attack.mitre.org/techniques/T1071/001/> ；<https://attack.mitre.org/techniques/T1573/002/> | Application Layer Protocol: Web Protocols 与 Encrypted Channel，Command and Control 战术 |

### 许可

本卡文字与 `自研HTTPC2服务端.go` 教学实现为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中引用的 Go 标准库名称、RFC 编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；示例中的 `127.0.0.1`、`8443`、`lab-win01`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978`、`imp-lab-0001`、`lab-ok` 与 JSONL 时间戳均为隔离靶场或虚构值，不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-23。
