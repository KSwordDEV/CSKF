# SOCKS5 中继握手与转发（R-C2X-108）
语言/运行时：Go 1.22+（标准库单文件 `socks5_relay.go`） ｜ 平台与架构：Linux/Windows 测试节点（x64/arm64，跨平台标准库） ｜ 依赖与版本：Go 1.22+ 标准库（`net`、`io`、`crypto/subtle`、`crypto/sha256`、`encoding/json`、`net/netip`）；校验用 jq 1.7+ ｜ 前提与权限：仅已授权隔离靶场或自有测试网段；普通用户权限，默认只绑 `127.0.0.1`；凭据仅从 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 环境变量注入，禁止匿名开放代理 ｜ 动作：`net.Listen("tcp", ...)` 监听与信号量限流 → 每连接 goroutine 读 `05 NMETHODS METHODS` → 仅选 `0x02` 并做 RFC 1929 常量时间口令比较 → 仅放行 `ATYP=1/3/4` 的 CONNECT（其他命令回 `0x07`）→ `<ALLOWED_CIDR>`/`<ALLOWED_PORTS>` 白名单与环回/链路本地/组播硬拒绝 → `net.DialTimeout` 5s 建连并按 `LocalAddr` 回 `05 00 00 01 ...` → 双 goroutine `io.Copy`、空闲期限与 `CloseWrite` 半关闭；不实现 UDP ASSOCIATE/BIND ｜ 占位符：`<BIND_ADDR>`、`<SOCKS_PORT>`、`<SOCKS_USER>`、`<SOCKS_PASS>`、`<ALLOWED_CIDR>`、`<ALLOWED_PORTS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-108，给出完整可构建的 Go 1.22+ 单文件中继服务 `socks5_relay.go`（UTF-8 无 BOM）。它接收客户端 SOCKS5 握手，强制 RFC 1929 用户名口令认证与恒定时间摘要比较，只处理 `CONNECT`，按目标 CIDR、端口与特殊地址类别做白名单/黑名单校验，打通后双向透明转发 TCP 字节流，并输出 D02 口径 JSON Lines 日志。用途是让防守方与学习者在与办公网隔离的靶场里观察中继服务端的真实行为：明文协商字节、认证成败、`REP` 拒绝原因、监听端口归属、中继进程到多个目标的连接扇出与长连接，以及目标侧只看见中继机源地址的现象。

边界与部署限制：

- 只用于已授权隔离靶场或自有测试网段。监听地址 `<BIND_ADDR>` 必须是 IP 字面量且为回环或私网地址，禁止空地址、`0.0.0.0`、`::` 与公网地址绑定；默认 `127.0.0.1` 配合非回环 `<ALLOWED_CIDR>` 时，外部主机不能直接连入监听口。
- **监听回环与拒绝目标环回不矛盾**：`<BIND_ADDR>` 是中继自身的监听网卡；目标硬拒绝（`IsLoopback`、链路本地单播/组播、组播、未指定地址、IPv4 广播）在 `<ALLOWED_CIDR>` 白名单之后强制执行。因此即使示例 `allowed_cidr` 写成 `127.0.0.0/8`，中继也绝不会连到本机回环服务，防止被用作访问中继机本地管理端口的跳板。要跑真实双向转发成功链路，靶场目标须是中继可路由的另一隔离接口/命名空间地址，落在 `<ALLOWED_CIDR>` 内且非上述禁用类别；示例中的目标拒绝用例因此只写 `127.0.0.1`。
- `<SOCKS_USER>`/`<SOCKS_PASS>` 只从 `CSKF_SOCKS_USER` 与 `CSKF_SOCKS_PASS` 读取，不提供命令行参数、JSON 非空值或编译期宏，避免凭据进入进程命令行（Sysmon 1 `CommandLine`）或落盘配置。两者必须同时非空、各 1–255 字节；不提供 `0x00` 免认证回退。
- 不实现 `UDP ASSOCIATE`（`CMD=0x03`）与 `BIND`（`CMD=0x02`）：任何 `CMD!=0x01` 的请求都回 `REP=0x07` 后关闭连接，不打开 UDP 中继套接字或监听第二端口。
- 程序不改系统代理、注册表、服务或防火墙；只绑定一个 TCP 监听口并向授权目标发起 TCP 出站连接。卡内示例只用 `127.0.0.1`、`lab.test` 保留测试域名、合成测试夹具和占位符；不含真实域名、公网 IP、真实凭据、令牌或密钥。
- 本卡为静态编写并核对 RFC 1928/1929、Go 标准库 API 与 D02 约定，**未在本环境执行 `go build`、`go vet`、`go test`、真实监听或抓包采集**，证据状态为 `文档核对`。客户端侧对照见 [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)。

### 调用链关键约定与易错点

1. **监听、goroutine 与非阻塞信号量**。`net.Listen("tcp", net.JoinHostPort(cfg.bindAddr, portStr))` 等价于 `net.Listen("tcp", "<BIND_ADDR>:<SOCKS_PORT>")`，并自动为 IPv6 地址补方括号。每个通过信号量占位的连接由一个 goroutine 处理；信号量用 `select { case sem <- struct{}{}: default: ... }` 非阻塞获取，满额时直接关闭新连接并记 `session.limit`（事件 `rc=2`、短码 `E_RATE_LIMIT`），不堆积无限等待 goroutine。默认并发上限 64（`--max-sessions`，1–1024）。
2. **`io.ReadFull` 与阶段期限**。TCP 是字节流，一次 `Read` 可能只读到半个问候或半个域名；所有固定/变长协议字段都用 `io.ReadFull` 读满。握手与请求阶段给客户端套接字设 10 s 总 deadline 防慢速连接占用会话槽；进入转发前必须 `SetDeadline(time.Time{})` 清除总 deadline，否则长连接会在第 10 秒被误杀。
3. **方法协商只选 `0x02`**。问候前两字节是 `VER=0x05`、`NMETHODS`（必须 ≥1），随后 `io.ReadFull` 读 `NMETHODS` 字节。方法列表含 `0x02` 才回 `05 02`；不含时回 `05 FF` 并关闭，记 `E_AUTH`（事件 `rc=4`），**绝不回退 `0x00`**。`VER!=0x05` 直接关闭（协议版本不符，不发送伪装成 SOCKS5 的正常应答）。
4. **RFC 1929 与常量时间比较**。子协商格式为 `01 ULEN USER PLEN PASS`，响应固定 `01 STATUS`。代码将收到的用户/口令与启动时环境变量的摘要先各自做 SHA-256，再用 `subtle.ConstantTimeCompare` 比较 32 字节摘要，并以按位与 `&` 合并结果避免短路；这样比较时间与口令长度无关，也避免 `ConstantTimeCompare` 对不等长切片直接返回造成的时序差。`clear` 清理临时口令切片属尽力而为（Go GC 可能已复制字符串/切片），不打印用户名或口令，只回 `01 00` 或 `01 01`。
5. **请求字段与 `0x07`/`0x08` 边界**。先 `io.ReadFull` 读 4 字节 `VER CMD RSV ATYP`：服务端按 RFC 1928 忽略请求 `RSV`；`CMD!=0x01` 立即回 `0x07`（`05 07 00 01 00 00 00 00 00 00`）并关闭，不继续解析残留地址字节；`ATYP` 非 `0x01/0x03/0x04` 因无法确定后续地址长度，回 `0x08` 后立即关闭。IPv4/IPv6 分别定长读 4/16 字节，域名读 1 字节长度（1–255）再读字节并校验 ASCII 域名语法；端口 2 字节大端，`0` 按非法端口拒绝。`ATYP=0x04` 解析后调 `Unmap()`，防止 `::ffff:127.0.0.1` 绕过 IPv4 环回拒绝。
6. **白名单不是放行豁免，域名解析要防 TOCTOU**。先查 `<ALLOWED_PORTS>`，再对目的 IP 做 `<ALLOWED_CIDR>` 匹配和硬拒绝类别检查；命中硬拒绝即使白名单包含该网段也回 `REP=0x02`。对 `ATYP=0x03` 域名，在 5 s 上下文超时内 `LookupNetIP` 解析，要求**全部**解析结果都在 `<ALLOWED_CIDR>` 内且不命中硬拒绝，随后用首个合格 IP 作为实际拨号地址传给 `net.DialTimeout("tcp", net.JoinHostPort(dialHost, portStr), 5*time.Second)`。这样避免「校验时解析到内网、拨号时再解析到环回」的 DNS 重绑定/往返竞态；代价是同一域名只取一次解析结果，日志同时记录原域名（`msg`）和实际数值目标（`remote_addr`）。
7. **成功应答与 `LocalAddr` 长度**。失败应答固定 10 字节 `05 0xNN 00 01 00 00 00 00 00 00`。成功应答在 IPv4 `LocalAddr` 下严格为 `05 00 00 01` + 4 字节 `BND.ADDR` + 2 字节大端 `BND.PORT`（共 10 字节）；若目标实际是 IPv6、`LocalAddr` 无 IPv4 形式，则按 RFC 1928 改用 `ATYP=0x04` + 16 字节地址，避免把 16 字节塞进 `ATYP=0x01` 导致流错位。`BND.ADDR` 只是本机出站套接字的绑定地址回显，不是后续转发目标，客户端也不会重新连接它。
8. **双向 `io.Copy`、`CloseWrite` 与真空闲期限**。转发用两个 goroutine 跑 `io.Copy`：客户端→上游结束后对上游 `CloseWrite`（发 FIN，保留上游→客户端方向继续回包），上游→客户端结束后对客户端 `CloseWrite`。只有某方向报错（含空闲超时）才立即 `Close` 两端套接字解除另一方向阻塞；干净 EOF 不提前关整连接。`idleConn` 在每次 `Read`/`Write` 前刷新 deadline，且只嵌入 `net.Conn` 接口（不暴露 `TCPConn.ReadFrom` 的 splice/sendfile 快路径），保证 `io.Copy` 必经包装方法，避免「长传输出错、空闲期不超时」或反向绕过期限刷新。

## 配置、占位符与日志

非凭据占位符遵循 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）的优先级 `命令行 > CSKF_<NAME> 环境变量 > JSON 字段 > 编译期默认变量`（Go 源码中用包级字符串 `var` 对应 D02 默认宏层，可用 `-ldflags "-X main.<变量名>=<值>"` 覆盖）。配置文件路径为 `--config` > `CSKF_CONFIG` > `./cskf.json`。下表只列本卡用到的占位符：前 6 项来自清单行 R-C2X-108（尚未登记进 D02 第 2 节固定表，本卡沿用 D02 命名与四层规则，凭据例外只走环境变量，写卡时回填登记），后 2 项为 D02 固定项；不列其他无关 D02 占位符。

| 占位符 | 来源 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期默认变量（`-X main.…`） | 命令行参数 | 取值约束与用途 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `<BIND_ADDR>` | 清单行补充 | ip，默认 `127.0.0.1` | `bind_addr` | `CSKF_BIND_ADDR` | `bindAddrDefault` | `--bind-addr` | 仅 IP 字面量；必须回环或 RFC 1918/ULA 私网；拒绝 `0.0.0.0`、`::`、组播与公网地址；中继 TCP 监听地址 |
| `<SOCKS_PORT>` | 清单行补充 | uint16，默认 `1080` | `socks_port` | `CSKF_SOCKS_PORT` | `socksPortDefault`（字符串变量 `"1080"`） | `--socks-port` | 1–65535；非特权环境建议 ≥1024；冲突退出 2（权限拒绝退出 4） |
| `<SOCKS_USER>` | 清单行补充 | secret，无默认（必填） | 禁止非空（出现非空值退出 1） | `CSKF_SOCKS_USER`（唯一来源） | 禁止 | 禁止 | 1–255 字节，运行时注入；与口令成对；只存 SHA-256 摘要进配置结构，日志记 `***` |
| `<SOCKS_PASS>` | 清单行补充 | secret，无默认（必填） | 禁止非空（出现非空值退出 1） | `CSKF_SOCKS_PASS`（唯一来源） | 禁止 | 禁止 | 1–255 字节，运行时注入；不修剪空白、不写日志/自检输出、不生成宏 |
| `<ALLOWED_CIDR>` | 清单行补充 | string，默认 `127.0.0.0/8`（因环回硬拒绝而默认不放行任何目标） | `allowed_cidr` | `CSKF_ALLOWED_CIDR` | `allowedCIDRDefault` | `--allowed-cidr` | 一个或多个逗号分隔 CIDR（如靶场自有测试子网 CIDR）；支持 IPv4/IPv6，拒绝 4-in-6 写法；目标归一化后须全部命中且不属硬拒绝类别 |
| `<ALLOWED_PORTS>` | 清单行补充 | string，默认 `8080` | `allowed_ports` | `CSKF_ALLOWED_PORTS` | `allowedPortsDefault` | `--allowed-ports` | 逗号分隔端口或闭区间，如 `8080,8443,9000-9002`；单项 1–65535，最多 256 个词元 |
| `<LOG_LEVEL>` | D02 固定 | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `logLevelDefault` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不写 `stderr` |
| `<CONFIG_FILE>` | D02 固定 | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `configPathDefault` | `--config` | UTF-8 无 BOM、≤1 MiB、顶层对象、拒绝重复键与尾随内容；显式指定不存在退出 1，默认不存在跳过并记 WARN |

程序自有参数（不扩展 D02 占位符表）：`--max-sessions <n>`（1–1024，默认 64，对应可选 JSON `max_sessions`/环境变量 `CSKF_MAX_SESSIONS`）、`--idle-timeout <秒>`（5–3600，默认 60，对应可选 JSON `idle_timeout_sec`/环境变量 `CSKF_IDLE_TIMEOUT_SEC`）、`--selftest`（纯内存协议/策略自检，不监听、不解析外部 DNS、不拨号）与 `--help`。自有参数同样按「命令行 > `CSKF_*` 环境变量 > JSON > 默认」合并。合并失败分类：JSON 语法/编码/重复键/超 1 MiB 退出 3（`E_JSON`），JSON 字段类型不符或环境/命令行数字解析失败退出 3（`E_VERIFY`），数值越界、CIDR/端口表格式错、监听地址非法或凭据缺失退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（合法 RFC 8259 JSON；`allowed_cidr` 故意保持回环段，由环回硬拒绝保证开箱即「零可连目标」的失效关闭状态）：

```json
{
  "bind_addr": "127.0.0.1",
  "socks_port": 1080,
  "allowed_cidr": "127.0.0.0/8",
  "allowed_ports": "8080",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，`jq -e . cskf.json >/dev/null` 校验；凭据不写进该文件，启动前在当前 shell 设置 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS`；若做非环回靶场目标的真实转发验收，再用 `CSKF_ALLOWED_CIDR` 环境变量把 `<ALLOWED_CIDR>` 指向该隔离测试子网（目标端口也须在 `<ALLOWED_PORTS>` 内），不要在示例文件里写公网 IP 或真实主机地址。
检测/噪声：读取配置本身不产生网络连接；用户创建/写入 JSON 或 shell 重定向日志时才出现文件创建事件（Sysmon 11）。`config.loaded` 不输出凭据原文，也不把环境变量整表落盘。

`stderr` 输出 UTF-8 无 BOM JSON Lines，每行一个完整 JSON 对象（≤4 KiB，无 `null` 占位）。固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `socks5relay`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`（0–4）、`msg`（≤256 字节、UTF-8 边界截断）；可选 `err`（`短码: 原因`，≤256 字符）、`remote_addr`（数值 `IP:端口`，不含 userinfo；认证/请求拒绝阶段记客户端来源，拨号/连接/会话阶段记已解析数值目标）、`bytes`（本次会话双向应用载荷字节之和，非缓冲区容量）与 `duration_ms`。事件名：`config.missing`、`config.unknown`、`config.loaded`、`server.start`、`server.stop`、`session.limit`、`handshake.failed`、`auth.ok`、`request.rejected`、`connect.failed`、`connect.ok`、`session.done`、`selftest.ok`、`fatal`。下列为虚构示意日志（非实测）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"socks5relay","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: bind=127.0.0.1:1080 method=0x02 creds=env:*** cidr_rules=1 port_ranges=1 max_sessions=64"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"socks5relay","event":"auth.ok","session_id":"","task_id":"","rc":0,"msg":"RFC 1929 user/pass accepted (credentials masked)","remote_addr":"127.0.0.1:51432","duration_ms":1}
{"ts":"2026-12-23T08:00:00.215Z","level":"WARN","component":"socks5relay","event":"request.rejected","session_id":"","task_id":"","rc":3,"msg":"request rejected before dial: E_TYPE REP=0x07","err":"E_TYPE: command not supported; only CONNECT is allowed","remote_addr":"127.0.0.1:51433","duration_ms":0}
{"ts":"2026-12-23T08:00:00.310Z","level":"WARN","component":"socks5relay","event":"request.rejected","session_id":"","task_id":"","rc":4,"msg":"policy rejected: dst=127.0.0.1:8080 REP=0x02","err":"E_PERM: loopback destination denied","remote_addr":"127.0.0.1:51434","duration_ms":0}
```
条件：仅在隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用 `jq -c .` 逐行校验，实验结束删除；多 goroutine 写日志由互斥锁串行化保证一行一对象。
检测/噪声：这些 JSONL 行是中继程序自产审计记录，不能替代独立网络/主机遥测；`handshake.failed` 不记口令字节，认证失败只回 `01 01` 或 `05 FF` 并断连，攻击者看不到服务端内部细节，防守方则可在日志与抓包两侧对照失败频率。

进程退出码与会话内单次事件 `rc` 分开看：中继是常驻服务，单个客户端认证失败、越权 CONNECT 或目标连接被拒只结束该会话（日志 `rc` 非 0、返回对应 SOCKS5 `REP`），主进程继续监听；只有启动失败、监听异常、未捕获内部异常或收到停机信号才结束进程。

| 退出码 | 短码 | 本卡程序实际返回 / 触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`SIGINT`/`SIGTERM`（Ctrl+C）触发优雅停机，关闭监听与活动客户端并等待会话 goroutine 退出 |
| 1 | `E_ARG` | 未知参数/缺值；显式 `--socks-user`/`--socks-pass`；显式 `--config`（或 `CSKF_CONFIG`）不存在；JSON 中 `socks_user`/`socks_pass` 非空；`CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 未同时设置或超 255 字节；监听 IP 非法/非回环非私网/未指定、端口或并发/空闲超时越界、CIDR 或端口白名单语法错、`log_level` 非枚举；默认配置文件存在但普通打开失败（非权限原因） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL`（进程级） | `net.Listen` 绑定失败（地址占用等非权限原因）或运行中非停机原因的 `Accept` 错误（`E_NET`）；`main` 兜底恢复未预期 panic（`E_INTERNAL`）。会话级目标超时/连接失败只记 `connect.failed` 的 `rc=2`，不退出进程 |
| 3 | `E_JSON` / `E_VERIFY` | 配置文件空、超 1 MiB、含 BOM、非 UTF-8、语法错、重复键、顶层非对象、尾随内容（`E_JSON`）；JSON 已知字段类型不符或数值字符串无法解析为十进制无符号整数（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置文件权限被拒或 `net.Listen` 绑定权限不足（进程退出 4）。会话级白名单/端口/硬拒绝策略拒绝回 `REP=0x02` 并记 `request.rejected` `rc=4`（`E_PERM`），进程继续运行 |

构建：`socks5_relay.go` 保存到临时实验目录后，以 Go 1.22+ 先执行一次 `go mod init cskf/socks5relay`（生成临时 `go.mod` 供 `./...` 模式命令使用），再执行 `go build -trimpath -o socks5-relay.exe socks5_relay.go`（Linux 可把输出名写为 `socks5-relay`；覆盖默认层示例 `go build -trimpath -ldflags "-X main.bindAddrDefault=127.0.0.1" -o socks5-relay.exe socks5_relay.go`；编译产物不提交）。

校验：Go 1.22+ 在含 `go.mod` 与 `socks5_relay.go` 的同一实验目录依次执行 `go vet ./...` 与 `go test ./...`（本卡单文件不另建 `_test.go`，`go test` 会完成包编译并输出 `[no test files]`，协议断言由 `--selftest` 承担），再运行自检与 JSON 校验：Bash 用 `CSKF_SOCKS_USER='<SOCKS_USER>' CSKF_SOCKS_PASS='<SOCKS_PASS>' ./socks5-relay.exe --selftest && jq -e . cskf.json >/dev/null`；PowerShell 7 用 `$env:CSKF_SOCKS_USER='<SOCKS_USER>'; $env:CSKF_SOCKS_PASS='<SOCKS_PASS>'; ./socks5-relay.exe --selftest; jq -e . cskf.json >/dev/null`（尖括号原样传入即可通过长度校验，自检不发起任何网络 I/O）。以上命令为交付校验步骤，本卡撰写环境未执行，故证据状态保持 `文档核对`。

## 代码单元

源码按职责分为 11 段，下方每段依次为解析、代码块与紧邻的条件/检测说明。按 1–11 顺序拼合代码块（去掉各块首行「第 n/11 段」标注注释）即为完整的 `socks5_relay.go`；段边界均落在函数、方法或完整类型声明外，源码保存为 UTF-8 无 BOM。

### 1. 文件头、默认变量、协议常量与核心类型

本段声明标准库导入、对应 D02 编译期默认层的包级字符串变量（`var` 而非 `const` 是为了支持 `-ldflags -X` 注入）以及 SOCKS5/RFC 1929 常量与超时参数。`Config` 只保存凭据的 SHA-256 摘要而不保存口令明文，`FailError` 同时携带 D02 退出码/事件 `rc` 分类（0–4）与 `E_*` 短码，供各阶段统一向上传递。

```go
// socks5_relay.go 第 1/11 段：文件头、默认变量、协议常量与核心类型
package main

import (
	"bytes"            // 配置字节检查、JSON 解码缓冲与自检夹具
	"context"          // 域名解析超时与服务停机上下文传播
	"crypto/sha256"    // 凭据定长摘要，消除 ConstantTimeCompare 长度差
	"crypto/subtle"    // 常量时间比较用户与口令摘要
	"encoding/binary"  // 解析 CONNECT 端口 2 字节大端整数
	"encoding/json"    // 严格 JSON 配置与 JSON Lines 日志序列化
	"errors"           // 判断文件不存在、EOF 与网络错误类型
	"fmt"              // 自检/协议日志中的固定格式标签
	"io"               // ReadFull 定长读取与 Copy 双向流拷贝
	"net"              // TCP 监听、连接、拨号与地址类型
	"net/netip"        // 无分配 IP 与 CIDR 前缀解析、特殊类别判定
	"os"               // 环境变量、stderr、信号与权限错误判定
	"os/signal"        // 捕获 Ctrl+C/SIGTERM 触发优雅停机
	"strconv"          // 端口与超时十进制解析
	"strings"          // 逗号分隔列表、字符串转换与端口错误文本归类
	"sync"             // 日志写锁、会话连接表互斥锁与 WaitGroup
	"sync/atomic"      // 并发读写的日志级别阈值
	"syscall"          // SIGTERM 常量（Linux/Windows Go 均定义）
	"time"             // 握手/拨号/空闲期限与耗时统计
	"unicode/utf8"     // 配置 UTF-8 合法性检查与日志安全截断
)

const (
	protocolVersion      = 0x05              // SOCKS5 版本号（RFC 1928）
	authMethodUserPass   = 0x02              // 用户名口令认证方法码，唯一放行方法
	methodNoAcceptable   = 0xFF              // 无可接受认证方法时返回给客户端
	cmdConnect           = 0x01              // 唯一放行的命令码 CONNECT
	atypIPv4             = 0x01              // IPv4 地址类型，定长 4 字节
	atypDomain           = 0x03              // 域名地址类型，1 字节长度前缀
	atypIPv6             = 0x04              // IPv6 地址类型，定长 16 字节
	maxConfigBytes       = 1048576           // D02 配置文件上限 1 MiB
	handshakeTimeout     = 10 * time.Second  // 问候、RFC 1929 与请求读取总期限
	dialTimeout          = 5 * time.Second   // 清单行要求的出站 DialTimeout 5s
)

// D02 默认宏层在 Go 中的等价物：包级字符串 var，可用 -ldflags "-X main.<名>=<值>" 覆盖。
// 凭据没有默认变量，杜绝把测试口令编译进二进制。
var (
	configPathDefault   = "./cskf.json"
	bindAddrDefault     = "127.0.0.1"
	socksPortDefault    = "1080"
	allowedCIDRDefault  = "127.0.0.0/8" // 默认仅匹配环回段，而环回被硬拒绝，故开箱不放行目标
	allowedPortsDefault = "8080"
	logLevelDefault     = "INFO"
)

// portRange 表示闭区间 [lo, hi] 的允许目的端口，范围已保证 1..65535 且 lo<=hi。
type portRange struct {
	lo uint16
	hi uint16
}

// Config 保存四层合并并通过全部校验后的运行参数；凭据只保留 32 字节摘要。
type Config struct {
	bindAddr    string
	socksPort   uint16
	cidrs       []netip.Prefix
	portRanges  []portRange
	userDigest  [32]byte
	passDigest  [32]byte
	logLevel    string
	maxSessions int
	idleTimeout time.Duration
}

// cliOptions 只保存命令行显式层；overrides 以 JSON 字段名为键，凭据键永不写入。
type cliOptions struct {
	overrides      map[string]string
	configPath     string
	configExplicit bool
	selftest       bool
	help           bool
}

// FailError 是受控错误：rc 取 D02 的 0–4 分类，code 为 E_* 短码，detail 不含凭据。
type FailError struct {
	rc     int
	code   string
	detail string
}

// Error 实现 error 接口，返回「短码: 原因」供写入日志可选 err 字段；不抛异常。
func (e *FailError) Error() string { return e.code + ": " + e.detail }

// newFail 构造受控错误；输入退出码分类、短码与不含敏感值的原因，返回指针错误。
func newFail(rc int, code, detail string) *FailError {
	return &FailError{rc: rc, code: code, detail: detail}
}
```
条件：见卡头前提；编译环境为 Go 1.22+（`netip`、`strings.Cut`、`clear` 内置函数与 `signal.NotifyContext` 均已在 Go 1.22 基线内可用）。默认变量仅含回环与无害字符串，不含口令。
检测/噪声：纯类型、常量与变量声明不产生运行期行为；源码中的 `0x05`、`0x02`、`0x01` 等常量对应后续抓包可见的协议字段。

### 2. D02 JSON Lines 日志、级别过滤与并发写保护

本段实现 `stderr` 上的统一日志。`levelNum` 把级别名映射为 0–3，`emitLog` 按原子阈值过滤并用互斥锁保证并发会话的 JSON 行不交错；`session_id` 与 `task_id` 恒为空串（单跳 SOCKS5 服务不引入 D03/D04 任务会话），可选字段不适用时保持省略。

```go
// socks5_relay.go 第 2/11 段：D02 JSON Lines 日志、级别过滤与并发写保护
// logThreshold 为原子日志级别阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；logWriteMu 防多 goroutine 行交错。
var (
	logThreshold atomic.Int32
	logWriteMu   sync.Mutex
)

// logOpts 收集一条日志的可选字段；ferr 提供 err 文本，bytes/durationMS 仅在对应 has* 为真时输出。
type logOpts struct {
	ferr        *FailError
	remote      string
	bytes       int64
	durationMS  int64
	hasBytes    bool
	hasDuration bool
}

// logRecord 的字段与 D02 第 4.1 节固定/可选字段一一对应；指针可选字段为 nil 时由 omitempty 省略。
type logRecord struct {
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

// init 把启动初期（配置尚未合并前）的默认日志阈值设为 INFO。
func init() { logThreshold.Store(1) }

// levelNum 把级别名映射为 0..3；未知级别返回 -1，供配置校验判 E_ARG 或日志入口直接丢弃。
func levelNum(s string) int {
	switch s {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	default:
		return -1
	}
}

// truncateUTF8 把字符串限制到不超过 max 字节且不切断 UTF-8 多字节序列；输入非负 max，返回原串前缀。
func truncateUTF8(s string, max int) string {
	if len(s) <= max {
		return s
	}
	// 从 max 位置向前回退，直到前缀是合法 UTF-8，避免中文原因被截成半个码点。
	for max > 0 && !utf8.ValidString(s[:max]) {
		max--
	}
	return s[:max]
}

// emitLog 按级别过滤后写一行 JSON Lines 到 stderr；输入级别名、事件名、rc(0..4)、msg 与可选 opt。
// 失败分支：级别低于阈值直接丢弃；json.Marshal 对纯字符串/整数结构不会失败，万一失败则不写该行，不影响主流程。
func emitLog(level, event string, rc int, msg string, opt *logOpts) {
	lvl := levelNum(level)
	if lvl < 0 || lvl < int(logThreshold.Load()) {
		return
	}
	// 固定字段每次必出，session_id/task_id 按 D02 在无会话上下文时写空串。
	rec := logRecord{
		TS: time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		Level: level, Component: "socks5relay", Event: event,
		SessionID: "", TaskID: "", RC: rc, Msg: truncateUTF8(msg, 256),
	}
	// 可选字段只在适用时挂载；bytes 允许为 0，所以用局部变量地址区分 0 与「不适用」。
	if opt != nil {
		if opt.ferr != nil {
			rec.Err = truncateUTF8(opt.ferr.Error(), 256)
		}
		if opt.remote != "" {
			rec.RemoteAddr = truncateUTF8(opt.remote, 256)
		}
		if opt.hasBytes {
			b := opt.bytes
			rec.Bytes = &b
		}
		if opt.hasDuration {
			d := opt.durationMS
			if d < 0 {
				d = 0
			}
			rec.DurationMS = &d
		}
	}
	data, err := json.Marshal(rec)
	if err != nil {
		return
	}
	// 互斥锁覆盖单次完整 Write，确保多连接并发日志不会交叉污染同一行 JSON。
	logWriteMu.Lock()
	_, _ = os.Stderr.Write(append(data, '\n'))
	logWriteMu.Unlock()
}
```
条件：见卡头前提；`stderr` 可写时输出日志，调用方重定向到文件时需自行保证文件仅当前用户可读写（POSIX `umask 077`）。日志写失败被忽略，不会反过来中断中继会话。
检测/噪声：`emitLog` 本身只写进程标准错误句柄；只有用户用 shell `2>` 重定向时才由 shell 创建日志文件。日志中的 `remote_addr` 来自套接字地址或已解析数值 IP，不写 URL userinfo、口令或认证帧字节。

### 3. 严格 JSON 配置文件读取与命令行解析

本段用 Go 标准库 `encoding/json` 的 Token/RawMessage 接口实现 D02 严格文件层：先限制读取 1 MiB+1 字节，再查 BOM 与 UTF-8，逐键解码顶层对象以识别重复键，最后确认无尾随内容。`parseCLI` 只接收非凭据选项白名单，显式拒绝 `--socks-user`/`--socks-pass`，错误详情不回显参数值。

```go
// socks5_relay.go 第 3/11 段：严格 JSON 配置文件读取与命令行解析
// readConfigFile 读取并校验配置文件；显式路径缺失退出 1，默认路径缺失记 WARN 后返回空表，权限拒绝退出 4。
// 返回顶层键到 RawMessage 的映射；JSON 语法/编码/重复键/尾随问题统一返回 E_JSON(3)。
func readConfigFile(path string, explicit bool) (map[string]json.RawMessage, *FailError) {
	fields := make(map[string]json.RawMessage)
	f, err := os.Open(path)
	if err != nil {
		// 默认 ./cskf.json 不存在时跳过文件层；--config 或 CSKF_CONFIG 指定的不存在则按 E_ARG 拒绝。
		if errors.Is(err, os.ErrNotExist) {
			if explicit {
				return nil, newFail(1, "E_ARG", "explicit config file not found")
			}
			emitLog("WARN", "config.missing", 0, "default config not found; skipped", nil)
			return fields, nil
		}
		if os.IsPermission(err) {
			return nil, newFail(4, "E_PERM", "config file permission denied")
		}
		return nil, newFail(1, "E_ARG", "config file open failed")
	}
	defer f.Close()

	// LimitReader 多读 1 字节用于判断是否超限，避免把超大文件一次性读入内存。
	raw, err := io.ReadAll(io.LimitReader(f, maxConfigBytes+1))
	if err != nil {
		if os.IsPermission(err) {
			return nil, newFail(4, "E_PERM", "config read permission denied")
		}
		return nil, newFail(3, "E_VERIFY", "config file read error")
	}
	if len(raw) == 0 || len(raw) > maxConfigBytes {
		return nil, newFail(3, "E_JSON", "config empty or exceeds 1 MiB")
	}
	// BOM 与非法 UTF-8 按 D02 拒绝；encoding/json 默认会把非法 UTF-8 替换成 U+FFFD，必须预先拦截。
	if bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) || !utf8.Valid(raw) {
		return nil, newFail(3, "E_JSON", "config has UTF-8 BOM or invalid UTF-8")
	}

	dec := json.NewDecoder(bytes.NewReader(raw))
	tok, err := dec.Token()
	delim, isDelim := tok.(json.Delim)
	if err != nil || !isDelim || delim != '{' {
		return nil, newFail(3, "E_JSON", "top-level JSON value must be an object")
	}
	for dec.More() {
		kt, err := dec.Token()
		key, ok := kt.(string)
		if err != nil || !ok {
			return nil, newFail(3, "E_JSON", "invalid object key token")
		}
		// encoding/json 的 map 反序列化会静默覆盖重复键，这里手动查重以符合 D02。
		if _, dup := fields[key]; dup {
			return nil, newFail(3, "E_JSON", "duplicate key in JSON object")
		}
		var val json.RawMessage
		if err := dec.Decode(&val); err != nil {
			return nil, newFail(3, "E_JSON", "invalid JSON field value")
		}
		fields[key] = val
	}
	// 消费闭合花括号后，再解码一次必须得到 io.EOF，否则说明后面还有第二个值或垃圾字节。
	endTok, err := dec.Token()
	if err != nil || endTok != json.Delim('}') {
		return nil, newFail(3, "E_JSON", "unterminated JSON object")
	}
	var extra json.RawMessage
	if err := dec.Decode(&extra); !errors.Is(err, io.EOF) {
		return nil, newFail(3, "E_JSON", "trailing content after JSON object")
	}
	return fields, nil
}

// parseCLI 顺序扫描 args；未知选项、缺值、凭据命令行参数都返回 E_ARG(1)，不回显参数值。
func parseCLI(args []string) (cliOptions, *FailError) {
	opt := cliOptions{overrides: make(map[string]string)}
	for i := 0; i < len(args); i++ {
		a := args[i]
		switch a {
		case "--help":
			opt.help = true
			continue
		case "--selftest":
			opt.selftest = true
			continue
		case "--socks-user", "--socks-pass":
			return cliOptions{}, newFail(1, "E_ARG", "credentials must come from CSKF_SOCKS_USER/CSKF_SOCKS_PASS env, not CLI")
		}
		if i+1 >= len(args) {
			return cliOptions{}, newFail(1, "E_ARG", "missing value for command line option")
		}
		val := args[i+1]
		i++ // 所有走到这里的非布尔选项都消费一个值参数
		switch a {
		case "--config":
			opt.configPath, opt.configExplicit = val, true
		case "--bind-addr":
			opt.overrides["bind_addr"] = val
		case "--socks-port":
			opt.overrides["socks_port"] = val
		case "--allowed-cidr":
			opt.overrides["allowed_cidr"] = val
		case "--allowed-ports":
			opt.overrides["allowed_ports"] = val
		case "--log-level":
			opt.overrides["log_level"] = val
		case "--max-sessions":
			opt.overrides["max_sessions"] = val
		case "--idle-timeout":
			opt.overrides["idle_timeout_sec"] = val
		default:
			// 不打印 a 的值以外的任何后续参数，避免误把口令字符串拼进错误日志。
			return cliOptions{}, newFail(1, "E_ARG", "unknown command line option: "+a)
		}
	}
	return opt, nil
}
```
条件：见卡头前提；配置文件路径来自 `--config`、`CSKF_CONFIG` 或 `./cskf.json`，显式判定为 `--config` 非空或 `CSKF_CONFIG` 非空。`--help` 与 `--selftest` 不要求值参数。
检测/噪声：读取配置文件由调用方主动提供路径；Sysmon 11 只记录新文件创建，不记录每次读取。命令行参数（不含凭据）可见于 Sysmon 1 `ProcessCreate.CommandLine` 或 Linux `/proc/<pid>/cmdline`。

### 4. 端口/CIDR 解析、域名语法与目的 IP 硬拒绝

本段实现纯内存策略原语：`parsePortRanges` 支持逗号分隔端口与闭区间，`parseAllowedCIDRs` 解析并规范化 CIDR，`validDomainName` 约束 `ATYP=0x03` 域名，`checkDestinationIP` 在 `Unmap()` 后执行环回、链路本地、组播、未指定地址、IPv4 广播硬拒绝和 CIDR 白名单检查。这些函数不发起网络连接，供运行期与 `--selftest` 共用。

```go
// socks5_relay.go 第 4/11 段：端口/CIDR 解析、域名语法与目的 IP 硬拒绝
// parsePortRanges 解析 "8080,8443,9000-9002" 形式的端口集合；空项、非数字、0 或 >65535 返回 E_ARG(1)。
func parsePortRanges(raw string) ([]portRange, *FailError) {
	parts := strings.Split(raw, ",")
	if len(parts) == 0 || len(parts) > 256 {
		return nil, newFail(1, "E_ARG", "allowed_ports must have 1..256 comma-separated items")
	}
	ranges := make([]portRange, 0, len(parts))
	for _, part := range parts {
		token := strings.TrimSpace(part)
		if token == "" {
			return nil, newFail(1, "E_ARG", "empty item in allowed_ports")
		}
		loStr, hiStr, isRange := strings.Cut(token, "-")
		lo64, err := strconv.ParseUint(strings.TrimSpace(loStr), 10, 16)
		if err != nil || lo64 < 1 {
			return nil, newFail(1, "E_ARG", "port number must be in 1..65535")
		}
		hi64 := lo64
		if isRange {
			hi64, err = strconv.ParseUint(strings.TrimSpace(hiStr), 10, 16)
			if err != nil || hi64 < lo64 {
				return nil, newFail(1, "E_ARG", "invalid port range end or reversed range")
			}
		}
		ranges = append(ranges, portRange{lo: uint16(lo64), hi: uint16(hi64)})
	}
	return ranges, nil
}

// portAllowed 判断目的端口是否落入任一允许闭区间；端口 0 永不放行。
func portAllowed(ranges []portRange, port uint16) bool {
	for _, r := range ranges {
		if port >= r.lo && port <= r.hi {
			return true
		}
	}
	return false
}

// parseAllowedCIDRs 解析逗号分隔 CIDR 列表并做 Masked 规范化；空列表或 IPv4-mapped IPv6 前缀按 E_ARG 拒绝。
func parseAllowedCIDRs(raw string) ([]netip.Prefix, *FailError) {
	parts := strings.Split(raw, ",")
	cidrs := make([]netip.Prefix, 0, len(parts))
	for _, part := range parts {
		token := strings.TrimSpace(part)
		if token == "" {
			return nil, newFail(1, "E_ARG", "empty CIDR item in allowed_cidr")
		}
		p, err := netip.ParsePrefix(token)
		if err != nil || p.Addr().Is4In6() {
			// 拒绝 ::ffff:a.b.c.d/n 混合写法，避免前缀位数语义与 Unmap 后 IPv4 混淆。
			return nil, newFail(1, "E_ARG", "invalid CIDR or 4-in-6 prefix in allowed_cidr")
		}
		cidrs = append(cidrs, p.Masked())
	}
	return cidrs, nil
}

// validDomainName 校验 ATYP=0x03 的 ASCII 主机名：1–253 字符、标签 1–63 字符且首尾非连字符。
func validDomainName(h string) bool {
	if len(h) < 1 || len(h) > 253 || strings.HasPrefix(h, ".") || strings.HasSuffix(h, ".") || strings.Contains(h, "..") {
		return false
	}
	for _, label := range strings.Split(h, ".") {
		if len(label) == 0 || len(label) > 63 || label[0] == '-' || label[len(label)-1] == '-' {
			return false
		}
		for i := 0; i < len(label); i++ {
			c := label[i]
			if !(c >= 'a' && c <= 'z') && !(c >= 'A' && c <= 'Z') && !(c >= '0' && c <= '9') && c != '-' {
				return false
			}
		}
	}
	return true
}

// checkDestinationIP 先把 IPv4-mapped IPv6 归一化为 IPv4，再执行硬拒绝与 CIDR 白名单检查。
// 返回 (归一化地址, 拒绝原因)；原因空串表示允许。纯内存计算，不查 DNS、不建连接。
func checkDestinationIP(ip netip.Addr, cidrs []netip.Prefix) (netip.Addr, string) {
	u := ip.Unmap()
	switch {
	case !u.IsValid():
		return u, "invalid destination IP"
	case u.IsLoopback():
		return u, "loopback destination denied"
	case u.IsLinkLocalUnicast():
		return u, "link-local unicast destination denied"
	case u.IsLinkLocalMulticast() || u.IsMulticast():
		return u, "multicast destination denied"
	case u.IsUnspecified():
		return u, "unspecified address denied"
	case u.Is4() && u == netip.AddrFrom4([4]byte{255, 255, 255, 255}):
		return u, "IPv4 broadcast destination denied"
	}
	// 白名单是必要条件而非充分条件：上面任一硬拒绝命中即已在 switch 中返回。
	for _, p := range cidrs {
		if p.Contains(u) {
			return u, ""
		}
	}
	return u, "target IP outside ALLOWED_CIDR"
}
```
条件：见卡头前提；CIDR 与前缀通过 `netip.ParsePrefix` 解析（纯字符串运算），IPv4-mapped IPv6 前缀刻意拒绝，目的 IP 在比较前统一 `Unmap()`。
检测/噪声：本段无系统调用、无 DNS、无网络包；被拒请求只在后续会话流程中转化为 `REP=0x02` 应答与 `request.rejected` 日志。硬拒绝环回意味着中继不能把访问者引回中继机本机的管理/回环服务。

### 5. 四层取值合并、凭据环境注入与最终校验

本段实现 `mergeStr`/`mergeUint`（`命令行 > CSKF_* 环境变量 > JSON > 默认 var`）与 `loadConfig`：读取并合并非凭据字段，拒绝 JSON 非空凭据与命令行凭据，强制从 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 读取成对凭据并预计算摘要，最后校验监听地址范围、CIDR/端口表与日志级别并记 `config.loaded`。

```go
// socks5_relay.go 第 5/11 段：四层取值合并、凭据环境注入与最终校验
// jsonStringField 读取可选 JSON 字符串字段；存在但非字符串返回 E_VERIFY(3)，未提供返回 ok=false。
func jsonStringField(fields map[string]json.RawMessage, key string) (string, bool, *FailError) {
	raw, ok := fields[key]
	if !ok {
		return "", false, nil
	}
	var s string
	if err := json.Unmarshal(raw, &s); err != nil {
		return "", false, newFail(3, "E_VERIFY", "JSON field must be string: "+key)
	}
	return s, true, nil
}

// jsonUintField 读取可选 JSON 无符号整数字段；负数、小数、字符串数字或溢出返回 E_VERIFY(3)。
func jsonUintField(fields map[string]json.RawMessage, key string) (uint64, bool, *FailError) {
	raw, ok := fields[key]
	if !ok {
		return 0, false, nil
	}
	var v uint64
	if err := json.Unmarshal(raw, &v); err != nil {
		return 0, false, newFail(3, "E_VERIFY", "JSON field must be uint64 number: "+key)
	}
	return v, true, nil
}

// parseDecUint 严格按十进制解析无符号整数；空串、符号、空白或非数字返回 E_VERIFY(3)。
func parseDecUint(s string) (uint64, *FailError) {
	v, err := strconv.ParseUint(s, 10, 64)
	if err != nil {
		return 0, newFail(3, "E_VERIFY", "unsigned decimal integer expected")
	}
	return v, nil
}

// mergeStr 按 CLI > CSKF_<KEY大写> 环境变量 > JSON 字符串 > def 取值；空环境变量按未设置处理。
func mergeStr(opt cliOptions, fields map[string]json.RawMessage, key, def string) (string, *FailError) {
	if v, ok := opt.overrides[key]; ok {
		return v, nil
	}
	if ev := os.Getenv("CSKF_" + strings.ToUpper(key)); ev != "" {
		return ev, nil
	}
	jv, ok, fe := jsonStringField(fields, key)
	if fe != nil {
		return "", fe
	}
	if ok {
		return jv, nil
	}
	return def, nil
}

// mergeUint 按 CLI > CSKF_* 环境变量 > JSON 数字 > def 取 uint64；类型/词法错误 E_VERIFY(3)，范围交上层判 E_ARG。
func mergeUint(opt cliOptions, fields map[string]json.RawMessage, key string, def uint64) (uint64, *FailError) {
	if v, ok := opt.overrides[key]; ok {
		return parseDecUint(v)
	}
	if ev := os.Getenv("CSKF_" + strings.ToUpper(key)); ev != "" {
		return parseDecUint(ev)
	}
	jv, ok, fe := jsonUintField(fields, key)
	if fe != nil {
		return 0, fe
	}
	if ok {
		return jv, nil
	}
	return def, nil
}

// loadConfig 完成配置路径解析、JSON 层读取、四层合并与全部语义校验；失败返回 *FailError，不打开监听。
func loadConfig(opt cliOptions) (*Config, *FailError) {
	// 配置入口路径优先级：--config > CSKF_CONFIG > 默认变量；显式来源决定文件缺失是否报错。
	envCfg := os.Getenv("CSKF_CONFIG")
	cfgPath, explicit := configPathDefault, opt.configExplicit || envCfg != ""
	if envCfg != "" {
		cfgPath = envCfg
	}
	if opt.configPath != "" {
		cfgPath = opt.configPath
	}
	fields, fe := readConfigFile(cfgPath, explicit)
	if fe != nil {
		return nil, fe
	}
	// 凭据禁止落盘：JSON 里出现非空 socks_user/socks_pass 直接拒绝启动；空字符串视为未提供。
	for _, k := range []string{"socks_user", "socks_pass"} {
		if raw, ok := fields[k]; ok {
			var s string
			if err := json.Unmarshal(raw, &s); err != nil {
				return nil, newFail(3, "E_VERIFY", k+" in JSON must be a string or omitted")
			}
			if s != "" {
				return nil, newFail(1, "E_ARG", "non-empty credentials in JSON are forbidden; use CSKF_SOCKS_* env")
			}
		}
	}

	cfg := &Config{}
	if cfg.bindAddr, fe = mergeStr(opt, fields, "bind_addr", bindAddrDefault); fe != nil {
		return nil, fe
	}
	if cfg.logLevel, fe = mergeStr(opt, fields, "log_level", logLevelDefault); fe != nil {
		return nil, fe
	}
	cidrRaw, fe := mergeStr(opt, fields, "allowed_cidr", allowedCIDRDefault)
	if fe != nil {
		return nil, fe
	}
	portRaw, fe := mergeStr(opt, fields, "allowed_ports", allowedPortsDefault)
	if fe != nil {
		return nil, fe
	}
	portDef, fe := parseDecUint(socksPortDefault)
	if fe != nil {
		return nil, fe
	}
	sp, fe := mergeUint(opt, fields, "socks_port", portDef)
	if fe != nil {
		return nil, fe
	}
	ms, fe := mergeUint(opt, fields, "max_sessions", 64)
	if fe != nil {
		return nil, fe
	}
	idleSec, fe := mergeUint(opt, fields, "idle_timeout_sec", 60)
	if fe != nil {
		return nil, fe
	}
	// 数值与枚举边界全部归 E_ARG(1)，在合并类型检查之后执行。
	if sp < 1 || sp > 65535 || ms < 1 || ms > 1024 || idleSec < 5 || idleSec > 3600 {
		return nil, newFail(1, "E_ARG", "socks_port, max_sessions or idle_timeout_sec out of range")
	}
	if levelNum(cfg.logLevel) < 0 {
		return nil, newFail(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
	}
	bip, err := netip.ParseAddr(cfg.bindAddr)
	if err != nil {
		return nil, newFail(1, "E_ARG", "bind_addr must be an IP literal, not hostname")
	}
	bip = bip.Unmap()
	if !bip.IsLoopback() && !bip.IsPrivate() {
		return nil, newFail(1, "E_ARG", "bind_addr must be loopback or private unicast IP")
	}
	if bip.IsUnspecified() || bip.IsMulticast() || bip.IsLinkLocalUnicast() {
		return nil, newFail(1, "E_ARG", "bind_addr cannot be wildcard, multicast or link-local")
	}
	if cfg.cidrs, fe = parseAllowedCIDRs(cidrRaw); fe != nil {
		return nil, fe
	}
	if cfg.portRanges, fe = parsePortRanges(portRaw); fe != nil {
		return nil, fe
	}

	// 凭据只读这两个环境变量；两者必须成对、各 1..255 字节，拒绝匿名开放代理。
	user, pass := os.Getenv("CSKF_SOCKS_USER"), os.Getenv("CSKF_SOCKS_PASS")
	if user == "" || pass == "" || len(user) > 255 || len(pass) > 255 {
		return nil, newFail(1, "E_ARG", "CSKF_SOCKS_USER and CSKF_SOCKS_PASS must both be 1..255 bytes")
	}
	cfg.userDigest, cfg.passDigest = sha256.Sum256([]byte(user)), sha256.Sum256([]byte(pass))
	cfg.bindAddr, cfg.socksPort, cfg.maxSessions = bip.String(), uint16(sp), int(ms)
	cfg.idleTimeout = time.Duration(idleSec) * time.Second

	// 未知 JSON 键只记一次 WARN 与数量，不打印键名/值（防止配置中误放的秘密进日志）。
	known := map[string]bool{
		"bind_addr": true, "socks_port": true, "allowed_cidr": true, "allowed_ports": true,
		"log_level": true, "max_sessions": true, "idle_timeout_sec": true,
		"socks_user": true, "socks_pass": true,
	}
	unknown := 0
	for k := range fields {
		if !known[k] {
			unknown++
		}
	}
	if unknown > 0 {
		emitLog("WARN", "config.unknown", 0, fmt.Sprintf("ignored unknown JSON keys count=%d", unknown), nil)
	}
	logThreshold.Store(int32(levelNum(cfg.logLevel)))
	emitLog("INFO", "config.loaded", 0, fmt.Sprintf(
		"config loaded: bind=%s:%d method=0x02 creds=env:*** cidr_rules=%d port_ranges=%d max_sessions=%d",
		cfg.bindAddr, cfg.socksPort, len(cfg.cidrs), len(cfg.portRanges), cfg.maxSessions), nil)
	return cfg, nil
}
```
条件：见卡头前提；运行前必须在当前进程环境设置 `CSKF_SOCKS_USER` 与 `CSKF_SOCKS_PASS`，不要用用户级/系统级永久环境变量保存靶场测试口令。监听 IP 只接受 `netip.ParseAddr` 能解析的字面量，避免启动时为监听地址触发 DNS 查询。
检测/噪声：`config.loaded` 只记监听地址端口、规则条数与并发上限，凭据以 `***` 脱敏。配置文件读取失败、凭据缺失或范围越界都在 `net.Listen` 之前退出，不产生监听端口或出站连接。

### 6. 全量写、SOCKS5 应答帧编码与问候/RFC 1929 认证

本段实现 `writeAll`（处理 TCP 短写）、`buildReply`（按 RFC 1928 编码 `VER REP RSV ATYP BND.ADDR BND.PORT`）与 `negotiateGreeting`（方法协商 + 强制 RFC 1929）。认证函数只接收 `io.ReadWriter`，因此既能作用于真实 `net.Conn`（期限由 `serveClient` 预设），也能在 `--selftest` 中直接作用于纯内存缓冲。

```go
// socks5_relay.go 第 6/11 段：全量写、SOCKS5 应答帧编码与问候/RFC 1929 认证
// failFromIO 把底层读写错误映射为 D02 事件 rc：超时归 E_TIMEOUT(2)，对端关闭/重置等归 E_NET(2)。
func failFromIO(where string, err error) *FailError {
	var ne net.Error
	if errors.As(err, &ne) && ne.Timeout() {
		return newFail(2, "E_TIMEOUT", where+": timeout")
	}
	return newFail(2, "E_NET", where+": read/write failed or peer closed")
}

// writeAll 循环写满 b；处理短写与 n=0 异常情况，返回 nil 表示全部写出。
func writeAll(w io.Writer, b []byte) *FailError {
	written := 0
	for written < len(b) {
		n, err := w.Write(b[written:])
		written += n
		if err != nil {
			return failFromIO("write", err)
		}
		if n == 0 {
			return newFail(2, "E_NET", "write made zero progress")
		}
	}
	return nil
}

// buildReply 生成 VER=0x05、RSV=0x00 的应答帧；local 为 nil 时回 10 字节 IPv4 0.0.0.0:0 失败/占位地址。
// IPv4 LocalAddr 严格输出 05 0xNN 00 01 + 4B IP + 2B 端口；非 IPv4 LocalAddr 用 ATYP=0x04 保持帧边界正确。
func buildReply(rep byte, local net.Addr) []byte {
	out := []byte{protocolVersion, rep, 0x00, atypIPv4, 0, 0, 0, 0, 0, 0}
	ta, ok := local.(*net.TCPAddr)
	if !ok || ta == nil {
		return out
	}
	port := uint16(ta.Port)
	if v4 := ta.IP.To4(); v4 != nil {
		out[4], out[5], out[6], out[7] = v4[0], v4[1], v4[2], v4[3]
		out[8], out[9] = byte(port>>8), byte(port&0xFF)
		return out
	}
	if v6 := ta.IP.To16(); v6 != nil {
		out[3] = atypIPv6
		out = append(out[:4], v6...)
		out = append(out, byte(port>>8), byte(port&0xFF))
	}
	return out
}

// writeFailureReply 用 5 秒写期限尽力发送失败应答；客户端是否收到不影响服务端随后关闭连接。
func writeFailureReply(conn net.Conn, rep byte) {
	_ = conn.SetWriteDeadline(time.Now().Add(dialTimeout))
	_ = writeAll(conn, buildReply(rep, nil))
}

// negotiateGreeting 完成问候读取（io.ReadFull）与 RFC 1929 子协商；只选 0x02，绝不回退匿名 0x00。
// 返回 nil 表示认证通过且已写 01 00；失败时已尽量写 05 FF 或 01 01，调用方负责关闭连接。
func negotiateGreeting(rw io.ReadWriter, cfg *Config) *FailError {
	var gh [2]byte
	if _, err := io.ReadFull(rw, gh[:]); err != nil {
		return failFromIO("greeting header", err)
	}
	if gh[0] != protocolVersion {
		// 版本不符时不回正常 05 应答，直接由上层关闭并记 E_VERSION(3)。
		return newFail(3, "E_VERSION", "greeting VER is not 0x05")
	}
	nmethods := int(gh[1])
	if nmethods == 0 {
		return newFail(3, "E_VERIFY", "NMETHODS must be at least 1")
	}
	methods := make([]byte, nmethods)
	if _, err := io.ReadFull(rw, methods); err != nil {
		return failFromIO("greeting methods", err)
	}
	hasUserPass := false
	for _, m := range methods {
		if m == authMethodUserPass {
			hasUserPass = true
			break
		}
	}
	if !hasUserPass {
		_ = writeAll(rw, []byte{protocolVersion, methodNoAcceptable})
		return newFail(4, "E_AUTH", "client offered no username/password method 0x02")
	}
	if fe := writeAll(rw, []byte{protocolVersion, authMethodUserPass}); fe != nil {
		return fe
	}

	// RFC 1929 §2：请求首字节 VER 固定 0x01，第二字节 ULEN，随后 USER、PLEN、PASS。
	var ah [2]byte
	if _, err := io.ReadFull(rw, ah[:]); err != nil {
		return failFromIO("RFC1929 header", err)
	}
	if ah[0] != 0x01 {
		_ = writeAll(rw, []byte{0x01, 0x01})
		return newFail(3, "E_VERSION", "RFC1929 auth VER must be 0x01")
	}
	ulen := int(ah[1])
	if ulen == 0 {
		_ = writeAll(rw, []byte{0x01, 0x01})
		return newFail(4, "E_AUTH", "empty username rejected")
	}
	user := make([]byte, ulen)
	if _, err := io.ReadFull(rw, user); err != nil {
		clear(user)
		return failFromIO("RFC1929 username", err)
	}
	var plb [1]byte
	if _, err := io.ReadFull(rw, plb[:]); err != nil {
		clear(user)
		return failFromIO("RFC1929 password length", err)
	}
	pass := make([]byte, int(plb[0]))
	if _, err := io.ReadFull(rw, pass); err != nil {
		clear(user)
		clear(pass)
		return failFromIO("RFC1929 password", err)
	}
	// 先算 32 字节摘要再比较，消除不同输入长度导致的提前返回；清临时切片属尽力擦除。
	uSum, pSum := sha256.Sum256(user), sha256.Sum256(pass)
	clear(user)
	clear(pass)
	okUser := subtle.ConstantTimeCompare(uSum[:], cfg.userDigest[:])
	okPass := subtle.ConstantTimeCompare(pSum[:], cfg.passDigest[:])
	if okUser&okPass != 1 { // 按位与确保两次比较都已执行，无短路
		_ = writeAll(rw, []byte{0x01, 0x01})
		return newFail(4, "E_AUTH", "RFC1929 username or password mismatch")
	}
	return writeAll(rw, []byte{0x01, 0x00})
}
```
条件：见卡头前提；真实连接调用 `negotiateGreeting` 前须已设置握手阶段总 deadline。客户端声明 `NMETHODS` 与实际发送字节数必须一致，少发会被 `io.ReadFull` 阻塞到超时或 EOF。
检测/噪声：协商成功路径在代理侧网络流上依次出现服务端回复 `05 02` 与 `01 00`；失败路径出现 `05 FF`（方法不含 `0x02`）或 `01 01`（口令错/子协商版本错）后紧跟连接关闭（FIN/RST）。抓包可见客户端发来的 `05 02 00 02`（或含 `0x02` 的其他方法列表）和明文 `01 ULEN USER PLEN PASS`，用户名口令在链路上不加密，只限隔离靶场测试账号。

### 7. CONNECT 请求解析、白名单与 DNS 解析授权

本段先读 `VER CMD RSV ATYP` 与变长地址、大端端口：非 CONNECT 回 `0x07`，未知 `ATYP` 回 `0x08` 并停止读取，不实现 BIND/UDP ASSOCIATE。随后 `authorizeTarget` 先查端口白名单，再对 IP 字面量或域名的全部解析结果执行 `checkDestinationIP`，并把域名会话的拨号目标固定为已验证的数值 IP，关闭 DNS 二次解析绕过窗口。

```go
// socks5_relay.go 第 7/11 段：CONNECT 请求解析、白名单与 DNS 解析授权
// requestTarget 保存解析出的目的主机；IP 字面量填 ip 并令 isDomain=false，域名填原始 host 字符串。
type requestTarget struct {
	host     string
	ip       netip.Addr
	isDomain bool
	port     uint16
}

// readConnectRequest 读取一条 SOCKS5 请求头、地址与端口；返回 (req, 建议回送的 REP, 错误)。
// rep 非 0 时调用方应写该 REP 失败帧后关闭连接；VER!=5 时 rep=0（直接关闭）。
func readConnectRequest(r io.Reader) (requestTarget, byte, *FailError) {
	var hdr [4]byte
	if _, err := io.ReadFull(r, hdr[:]); err != nil {
		return requestTarget{}, 0, failFromIO("request header", err)
	}
	if hdr[0] != protocolVersion {
		return requestTarget{}, 0, newFail(3, "E_VERSION", "request VER is not 0x05")
	}
	// RFC 1928 §5 规定 RSV 保留字节服务端忽略；CMD 只放行 CONNECT(0x01)，其余一律 REP=0x07。
	if hdr[1] != cmdConnect {
		return requestTarget{}, 0x07, newFail(3, "E_TYPE", "command not supported; only CONNECT is allowed")
	}
	var req requestTarget
	switch hdr[3] {
	case atypIPv4:
		var a4 [4]byte
		if _, err := io.ReadFull(r, a4[:]); err != nil {
			return req, 0, failFromIO("IPv4 DST.ADDR", err)
		}
		req.ip, req.host = netip.AddrFrom4(a4), netip.AddrFrom4(a4).String()
	case atypIPv6:
		var a6 [16]byte
		if _, err := io.ReadFull(r, a6[:]); err != nil {
			return req, 0, failFromIO("IPv6 DST.ADDR", err)
		}
		u := netip.AddrFrom16(a6).Unmap()
		req.ip, req.host = u, u.String()
	case atypDomain:
		var dl [1]byte
		if _, err := io.ReadFull(r, dl[:]); err != nil {
			return req, 0, failFromIO("domain length", err)
		}
		if dl[0] == 0 {
			return req, 0x01, newFail(3, "E_VERIFY", "ATYP domain length is zero")
		}
		buf := make([]byte, int(dl[0]))
		if _, err := io.ReadFull(r, buf); err != nil {
			return req, 0, failFromIO("domain bytes", err)
		}
		if !validDomainName(string(buf)) {
			return req, 0x01, newFail(3, "E_VERIFY", "invalid domain syntax in ATYP=0x03")
		}
		req.isDomain, req.host = true, string(buf)
	default:
		// 未知 ATYP 无法推导 DST.ADDR 边界，不能继续读端口，回 0x08 后立即关闭整条连接。
		return req, 0x08, newFail(3, "E_TYPE", fmt.Sprintf("unsupported ATYP=0x%02X", hdr[3]))
	}
	var pb [2]byte
	if _, err := io.ReadFull(r, pb[:]); err != nil {
		return req, 0, failFromIO("DST.PORT", err)
	}
	req.port = binary.BigEndian.Uint16(pb[:]) // SOCKS5 端口按网络字节序（大端）编码
	return req, 0, nil
}

// authorizeTarget 先查端口白名单，再解析/校验目标 IP；返回实际拨号用的数值 IP 字符串或 (REP, FailError)。
// 任何拒绝都不发起出站 TCP 连接；域名解析失败/超时的 REP 由 classifyDialError 统一映射。
func authorizeTarget(ctx context.Context, cfg *Config, req requestTarget) (string, byte, *FailError) {
	// 端口越白名单先于 DNS 解析拒绝，避免未授权端口请求触发额外域名查询流量。
	if req.port == 0 || !portAllowed(cfg.portRanges, req.port) {
		return "", 0x02, newFail(4, "E_PERM", "target port not in ALLOWED_PORTS")
	}
	if !req.isDomain {
		u, reason := checkDestinationIP(req.ip, cfg.cidrs)
		if reason != "" {
			return "", 0x02, newFail(4, "E_PERM", reason)
		}
		return u.String(), 0, nil
	}

	// ATYP=0x03：在 5s 上下文内解析域名；lookup 只取 IP 记录，限制等待时间防慢 DNS 拖住会话。
	lookupCtx, cancel := context.WithTimeout(ctx, dialTimeout)
	ips, err := net.DefaultResolver.LookupNetIP(lookupCtx, "ip", req.host)
	cancel()
	if err != nil {
		rep, fe := classifyDialError(err)
		return "", rep, fe
	}
	if len(ips) == 0 {
		return "", 0x04, newFail(2, "E_NET", "domain resolved to zero addresses")
	}
	// 要求全部 A/AAAA 候选都在白名单内且不命中硬拒绝，防止轮询答案混入环回/越界地址。
	chosen := netip.Addr{}
	for _, candidate := range ips {
		u, reason := checkDestinationIP(candidate, cfg.cidrs)
		if reason != "" {
			return "", 0x02, newFail(4, "E_PERM", "domain resolved to disallowed address: "+reason)
		}
		if !chosen.IsValid() {
			chosen = u
		}
	}
	return chosen.String(), 0, nil
}
```
条件：见卡头前提；`LookupNetIP` 使用运行节点配置的解析器，仅用于客户端显式发来的 `ATYP=0x03` 目标，不为监听地址或硬编码域名发起查询。目标域名解析到非回环靶场地址时仍须落在 `<ALLOWED_CIDR>` 内。
检测/噪声：被拒绝的请求只产生一次入站方向的小应答（如 `05 07 ...`、`05 08 ...`、`05 02 ...`）和立即关闭，不产生出站目标 TCP SYN。域名模式在解析阶段由**中继所在主机**发起 DNS 查询（可见于中继侧 DNS 服务器/抓包/Sysmon 22，而客户端本机只看到 CONNECT 里的域名，不在客户端本机查目标 DNS）；只有校验通过的候选地址才进入后续拨号。

### 8. 出站拨号错误映射、`DialTimeout` 与空闲期限包装

本段把拨号/解析错误映射到 RFC 1928 `REP` 与 D02 `E_*` 短码，执行清单行要求的 `net.DialTimeout("tcp", net.JoinHostPort(...), 5s)`，并定义每次 `Read`/`Write` 自动续期的 `idleConn`。`dialUpstream` 的 `dialHost` 对字面量请求等于 `req.ip`，对域名请求是第 7 段已校验并选定的数值 IP。

```go
// socks5_relay.go 第 8/11 段：出站拨号错误映射、DialTimeout 与空闲期限包装
// classifyDialError 把 DNS/超时/拒绝类错误映射为 REP 与 D02 rc；返回 rep 字节与 *FailError。
func classifyDialError(err error) (byte, *FailError) {
	var ne net.Error
	if errors.As(err, &ne) && ne.Timeout() {
		return 0x06, newFail(2, "E_TIMEOUT", "target connect or resolution timed out")
	}
	var dnsErr *net.DNSError
	if errors.As(err, &dnsErr) {
		return 0x04, newFail(2, "E_NET", "target host name resolution failed")
	}
	// 避免依赖平台专有 syscall.ECONNREFUSED 常量；Linux 与英文 Windows 的拒绝文本都含 refused。
	// 非英文本地化系统若不匹配则回落通用 REP=0x01，仍保持 rc=2 与关闭语义正确。
	if strings.Contains(strings.ToLower(err.Error()), "refused") {
		return 0x05, newFail(2, "E_NET", "target TCP connection refused")
	}
	return 0x01, newFail(2, "E_NET", "general upstream TCP dial failure")
}

// dialUpstream 按清单行调用 net.DialTimeout("tcp", net.JoinHostPort(dialHost, port), 5s)；不经过任何系统代理配置。
// 成功返回 (net.Conn, 0, nil)，失败返回 (nil, REP, FailError)，不泄漏半连接给调用方。
func dialUpstream(dialHost string, port uint16) (net.Conn, byte, *FailError) {
	addr := net.JoinHostPort(dialHost, strconv.FormatUint(uint64(port), 10))
	conn, err := net.DialTimeout("tcp", addr, dialTimeout) // dialTimeout 常量即 5*time.Second
	if err != nil {
		rep, fe := classifyDialError(err)
		return nil, rep, fe
	}
	return conn, 0, nil
}

// idleConn 包装 net.Conn：每次 Read/Write 前把对应方向 deadline 推后 idle，实现「无流量 idle 才断开」。
// 注意只嵌入 net.Conn 接口而不嵌入 *net.TCPConn，避免 io.Copy 走底层 ReadFrom 快路径绕过本方法。
type idleConn struct {
	net.Conn
	idle time.Duration
}

// Read 先刷新读 deadline 再读；SetReadDeadline 在连接已关闭时返回的错误忽略，由后续 Read 返回真实结果。
func (c *idleConn) Read(p []byte) (int, error) {
	_ = c.SetReadDeadline(time.Now().Add(c.idle))
	return c.Conn.Read(p)
}

// Write 先刷新写 deadline 再写；防止慢速对端长期不读导致写方向无限期占用会话与内存。
func (c *idleConn) Write(p []byte) (int, error) {
	_ = c.SetWriteDeadline(time.Now().Add(c.idle))
	return c.Conn.Write(p)
}

// closeWrite 对支持半关闭的 TCP 连接调用 CloseWrite 发本方向 FIN；不支持的实现不强行全关，以免截断反向流量。
func closeWrite(c net.Conn) {
	if cw, ok := c.(interface{ CloseWrite() error }); ok {
		_ = cw.CloseWrite()
	}
}
```
条件：见卡头前提；出站连接由中继进程直接调用 `net.DialTimeout`，目标主机与端口已在第 7 段通过 `<ALLOWED_CIDR>`/`<ALLOWED_PORTS>` 与硬拒绝校验。`idle` 来自 `--idle-timeout`/`CSKF_IDLE_TIMEOUT_SEC`/`idle_timeout_sec`（5–3600 秒，默认 60）。
检测/噪声：本段一进入 `DialTimeout` 就由**中继进程**向目标 `<ALLOWED_CIDR>` 内地址和 `<ALLOWED_PORTS>` 端口发起真实 TCP SYN；成功时目标看到的源 IP 是中继机的出站接口 IP（不是原始客户端 IP）。超时或拒绝后该出站套接字立即由 Go `net` 清理，同时给客户端回对应非零 `REP`。

### 9. 双向 `io.Copy`、`CloseWrite` 与单会话状态机

本段把打通后的连接交给两个 goroutine 做双向拷贝，并在干净结束时用半关闭传递 EOF；出现错误或空闲超时则全关两端以解除另一方向阻塞。`serveClient` 串起「握手/认证 → 请求解析 → 策略授权 → 5s 拨号 → CONNECT 应答 → 双向转发」状态机，所有失败分支关闭当前会话但不终止主服务。

```go
// socks5_relay.go 第 9/11 段：双向 io.Copy、CloseWrite 与单会话状态机
// copyResult 记录一个拷贝方向（0=客户端到上游，1=上游到客户端）的字节数与结束原因。
type copyResult struct {
	dir int
	n   int64
	err error
}

// relayBidirectional 并发执行双向 io.Copy；返回 (上行字节, 下行字节, 首个或反向错误)。
// 干净 EOF 只 CloseWrite 本方向以放行反向剩余数据；任一方向报错才立即全关两端解除对端 goroutine 阻塞。
func relayBidirectional(client, upstream net.Conn, idle time.Duration) (int64, int64, error) {
	ch := make(chan copyResult, 2) // 缓冲 2 保证即使主协程尚未接收，两个拷贝 goroutine 也不会卡在发送结果上
	cw := &idleConn{Conn: client, idle: idle}
	uw := &idleConn{Conn: upstream, idle: idle}

	// 方向 1：客户端 -> 上游；结束后对上游半关闭写，上游仍可向客户端回完剩余响应。
	go func() {
		n, err := io.Copy(uw, cw)
		closeWrite(upstream)
		ch <- copyResult{dir: 0, n: n, err: err}
	}()
	// 方向 2：上游 -> 客户端；结束后对客户端半关闭写，通知客户端响应流已完整结束。
	go func() {
		n, err := io.Copy(cw, uw)
		closeWrite(client)
		ch <- copyResult{dir: 1, n: n, err: err}
	}()

	// 收满两个结果后两 goroutine 均已退出，不会遗留泄漏 goroutine 引用本连接。
	r1 := <-ch
	if r1.err != nil {
		// 错误/超时后反方向通常无法继续，主动 Close 解除对端 Read 阻塞，不必苦等 idle 到期。
		_ = client.Close()
		_ = upstream.Close()
	}
	r2 := <-ch
	var up, down int64
	for _, r := range []copyResult{r1, r2} {
		if r.dir == 0 {
			up = r.n
		} else {
			down = r.n
		}
	}
	firstErr := r1.err
	if firstErr == nil {
		firstErr = r2.err // 一侧正常 EOF 半关闭后，另一侧可能因空闲超时而结束
	}
	return up, down, firstErr
}

// serveClient 处理一条已接入的 TCP 客户端连接；任何分支返回前都由 defer 关闭客户端套接字。
// 会话级错误只写自产日志并关闭该连接，不返回给主 Accept 循环，因此不影响其他并发会话。
func serveClient(ctx context.Context, cfg *Config, client net.Conn) {
	defer client.Close()
	start := time.Now()
	peer := client.RemoteAddr().String()

	// 握手与请求阶段设 10s 总期限，防慢速客户端不发完字段而长期占用信号量槽位。
	_ = client.SetDeadline(time.Now().Add(handshakeTimeout))
	if fe := negotiateGreeting(client, cfg); fe != nil {
		emitLog("WARN", "handshake.failed", fe.rc, "SOCKS5 greeting or RFC1929 failed", &logOpts{
			ferr: fe, remote: peer, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}
	emitLog("INFO", "auth.ok", 0, "RFC1929 user/pass accepted (credentials masked)", &logOpts{
		remote: peer, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
	})

	req, rep, fe := readConnectRequest(client)
	if fe != nil {
		if rep != 0 {
			writeFailureReply(client, rep)
		}
		emitLog("WARN", "request.rejected", fe.rc, fmt.Sprintf("request rejected before dial: %s REP=0x%02X", fe.code, rep), &logOpts{
			ferr: fe, remote: peer, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}

	// 先清除握手总 deadline 再做出站拨号，避免客户端总期限剩余不足时干扰 DialTimeout(5s)。
	_ = client.SetDeadline(time.Time{})
	dialHost, rep, fe := authorizeTarget(ctx, cfg, req)
	if fe != nil {
		writeFailureReply(client, rep)
		emitLog("WARN", "request.rejected", fe.rc, fmt.Sprintf("target policy rejected: dst=%s port=%d REP=0x%02X", req.host, req.port, rep), &logOpts{
			ferr: fe, remote: peer, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}

	// remoteNum 仅由已验证数值 IP 与端口组成，满足 D02 remote_addr 必须是 IP:端口 的约束。
	remoteNum := net.JoinHostPort(dialHost, strconv.FormatUint(uint64(req.port), 10))
	upstream, rep, fe := dialUpstream(dialHost, req.port)
	if fe != nil {
		writeFailureReply(client, rep)
		emitLog("WARN", "connect.failed", fe.rc, fmt.Sprintf("upstream dial failed for %s REP=0x%02X", remoteNum, rep), &logOpts{
			ferr: fe, remote: remoteNum, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}
	defer upstream.Close()

	// 成功应答回显上游套接字 LocalAddr；写完后清掉临时写期限，再交给真空闲期限包装器管理。
	_ = client.SetWriteDeadline(time.Now().Add(dialTimeout))
	fe = writeAll(client, buildReply(0x00, upstream.LocalAddr()))
	_ = client.SetDeadline(time.Time{})
	if fe != nil {
		emitLog("WARN", "connect.failed", fe.rc, "failed to send CONNECT success reply", &logOpts{
			ferr: fe, remote: remoteNum, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}
	emitLog("INFO", "connect.ok", 0, fmt.Sprintf("CONNECT established: target=%s:%d BND=%s", req.host, req.port, upstream.LocalAddr().String()), &logOpts{
		remote: remoteNum, durationMS: time.Since(start).Milliseconds(), hasDuration: true,
	})

	up, down, copyErr := relayBidirectional(client, upstream, cfg.idleTimeout)
	if copyErr != nil {
		lf := failFromIO("relay", copyErr)
		emitLog("WARN", "session.done", lf.rc, fmt.Sprintf("relay ended with copy error: up=%d down=%d", up, down), &logOpts{
			ferr: lf, remote: remoteNum, bytes: up + down, hasBytes: true,
			durationMS: time.Since(start).Milliseconds(), hasDuration: true,
		})
		return
	}
	emitLog("INFO", "session.done", 0, fmt.Sprintf("relay closed cleanly: up=%d down=%d", up, down), &logOpts{
		remote: remoteNum, bytes: up + down, hasBytes: true,
		durationMS: time.Since(start).Milliseconds(), hasDuration: true,
	})
}
```
条件：见卡头前提；`relayBidirectional` 只在 CONNECT 成功应答写完后调用，进入前客户端套接字已无残留未读 SOCKS5 帧。上游 `net.Conn` 实际为 `*net.TCPConn`，支持 `CloseWrite`。
检测/噪声：成功会话会产生一个中继到目标的长 TCP 连接（`connect.ok` 到 `session.done` 之间持续存在），`bytes` 记录纯应用载荷的双向字节和。单向请求结束（如客户端发完请求主动 FIN）不截断反向响应；若客户端直接 RST 或空闲超过 `--idle-timeout` 设定的期限，两端同时关闭，抓包会看到到客户端与到目标的两条连接几乎同时断开。

### 10. 活动连接跟踪、优雅停机与信号量限流 Accept 主循环

本段实现线程安全的 `connTracker` 与 `runServer`：创建监听、注册 Ctrl+C/SIGTERM 上下文、非阻塞信号量限流并为每连接起独立 goroutine。收到停机信号时先关监听再关活动客户端连接，使阻塞中的 `io.Copy` 立即报错退出，最后 `wg.Wait()` 收齐 goroutine 后返回退出码 0。

```go
// socks5_relay.go 第 10/11 段：活动连接跟踪、优雅停机与信号量限流 Accept 主循环
// connTracker 记录当前活动客户端连接，供停机时批量关闭以唤醒阻塞中的转发 goroutine。
type connTracker struct {
	mu sync.Mutex
	m  map[net.Conn]struct{}
}

// add 把新接入客户端登记进活动表；调用前已完成信号量占位。
func (t *connTracker) add(c net.Conn) {
	t.mu.Lock()
	t.m[c] = struct{}{}
	t.mu.Unlock()
}

// remove 在会话 goroutine 退出前移除连接；重复删除空项在 Go map 中安全无副作用。
func (t *connTracker) remove(c net.Conn) {
	t.mu.Lock()
	delete(t.m, c)
	t.mu.Unlock()
}

// closeAll 快照当前活动连接后在锁外关闭，避免 Close 阻塞时与其他锁操作形成长临界区。
func (t *connTracker) closeAll() {
	t.mu.Lock()
	snapshot := make([]net.Conn, 0, len(t.m))
	for c := range t.m {
		snapshot = append(snapshot, c)
	}
	t.mu.Unlock()
	for _, c := range snapshot {
		_ = c.Close() // 已断开的连接重复 Close 返回错误属预期，忽略即可
	}
}

// runServer 绑定监听并运行 Accept 主循环直到收到停机信号或不可恢复的 Accept 错误；返回进程退出码 0/2/4。
func runServer(cfg *Config) int {
	// JoinHostPort 对 IPv6 自动加 []，IPv4 输出普通 a.b.c.d:port，等价清单行 "<BIND_ADDR>:<SOCKS_PORT>"。
	listenAddr := net.JoinHostPort(cfg.bindAddr, strconv.Itoa(int(cfg.socksPort)))
	ln, err := net.Listen("tcp", listenAddr)
	if err != nil {
		if os.IsPermission(err) {
			emitLog("ERROR", "fatal", 4, "listen permission denied on bind address", &logOpts{
				ferr: newFail(4, "E_PERM", "bind socket permission denied"),
			})
			return 4
		}
		emitLog("ERROR", "fatal", 2, "net.Listen failed (address in use or network error)", &logOpts{
			ferr: newFail(2, "E_NET", "TCP listen failed"),
		})
		return 2
	}
	defer ln.Close()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop() // 保证非信号路径返回时也取消 ctx，唤醒下方停机 goroutine 回收资源

	tracker := &connTracker{m: make(map[net.Conn]struct{})}
	sem := make(chan struct{}, cfg.maxSessions)
	var wg sync.WaitGroup // Add 只发生在下面唯一的 Accept goroutine 中，Wait 在循环退出后调用，无并发 Add 竞态

	// 停机监听 goroutine：收到信号先关监听阻止新 Accept，再关活动客户端解除会话阻塞。
	go func() {
		<-ctx.Done()
		_ = ln.Close()
		tracker.closeAll()
	}()

	emitLog("INFO", "server.start", 0, fmt.Sprintf(
		"SOCKS5 relay listening on %s method=0x02 max_sessions=%d", listenAddr, cfg.maxSessions), nil)

	exitCode := 0
	for {
		client, err := ln.Accept()
		if err != nil {
			if ctx.Err() != nil {
				break // 停机信号关闭了 listener，属预期分支，走正常清理与退出 0
			}
			emitLog("ERROR", "fatal", 2, "listener Accept failed unexpectedly", &logOpts{
				ferr: newFail(2, "E_NET", "Accept failed while service running"),
			})
			exitCode = 2
			break
		}

		// 非阻塞占位：信号量已满说明已达并发会话上限，立即拒绝新连接而不堆积等待 goroutine。
		select {
		case sem <- struct{}{}:
		default:
			lf := newFail(2, "E_RATE_LIMIT", "concurrent session limit reached")
			emitLog("WARN", "session.limit", 2, "connection closed: max active sessions reached", &logOpts{
				ferr: lf, remote: client.RemoteAddr().String(),
			})
			_ = client.Close()
			continue
		}

		// 每连接独立 goroutine；三个 defer 依次释放信号量槽、活动表项和 WaitGroup 计数。
		tracker.add(client)
		wg.Add(1)
		go func(c net.Conn) {
			defer wg.Done()
			defer tracker.remove(c)
			defer func() { <-sem }()
			serveClient(ctx, cfg, c)
		}(client)
	}

	// Accept 循环已停止，不会再有 wg.Add；先确保连接全部关闭，再等待全部会话 goroutine 收束。
	tracker.closeAll()
	wg.Wait()
	if exitCode == 0 {
		emitLog("INFO", "server.stop", 0, "listener closed and all session goroutines stopped", nil)
	}
	return exitCode
}
```
条件：见卡头前提；绑定 `<BIND_ADDR>:<SOCKS_PORT>` 在普通用户下默认选 `127.0.0.1:1080`（非特权高位端口）。若 `<SOCKS_PORT>` 已被占用，`net.Listen` 立即失败并退出 2；绑低端口权限不足在 POSIX 下退出 4（靶场应换 ≥1024 端口而非提权）。
检测/噪声：监听阶段在主机套接字表出现 `LISTEN`（TCP 状态 0A/Listen）及进程 PID/名称；超额并发时客户端 TCP 连上后被立即关闭，伴随 `session.limit`（短码 `E_RATE_LIMIT`、rc=2）日志，但不产生新的出站目标连接。停机后监听口和活动连接均消失，`server.stop` 只代表会话 goroutine 已退出，不代表上游对端记录已落盘。

### 11. 纯内存自检、用法文本与程序入口

本段提供 `scriptedRW` 内存读写器与 `runSelftest`：用合成的非秘密测试夹具离线验证 `05 02` 选择、RFC 1929 成功/失败应答、域名 CONNECT 解析、`BIND`/`UDP ASSOCIATE` 回 `0x07`、未知 `ATYP` 回 `0x08`、成功帧编码和「CIDR 含环回仍硬拒绝环回」策略。`runMain` 负责统一捕获受控错误与 panic 并映射退出码，`main` 退出前所有 `runMain` 内 defer 已执行完毕。

```go
// socks5_relay.go 第 11/11 段：纯内存自检、用法文本与程序入口
// scriptedRW 用预先排好的字节流模拟对端输入，把所有服务端输出收集到独立 Buffer；不创建任何套接字。
type scriptedRW struct {
	r *bytes.Reader
	w bytes.Buffer
}

// Read 从预置输入流读取；数据耗尽时返回 io.EOF，与真实连接 EOF 分支行为一致。
func (s *scriptedRW) Read(p []byte) (int, error) { return s.r.Read(p) }

// Write 把输出帧追加到内存 Buffer，返回写入字节数与 nil，无网络或文件写入。
func (s *scriptedRW) Write(p []byte) (int, error) { return s.w.Write(p) }

// runSelftest 执行纯内存协议与策略断言；输入已通过 loadConfig 校验的 cfg，成功返回 nil，断言失败返回 E_VERIFY(3)。
func runSelftest(cfg *Config) *FailError {
	// 策略测试显式把 127.0.0.0/8 放进 CIDR，验证硬拒绝仍优先生效；所有 IP 只做内存比较，不发送流量。
	testCIDRs, fe := parseAllowedCIDRs("127.0.0.0/8,10.20.0.0/16")
	if fe != nil {
		return fe
	}
	testPorts, fe := parsePortRanges("8080,9000-9002")
	if fe != nil {
		return fe
	}
	multicastIP := "224." + "0.0.1"
	ips := make(map[string]netip.Addr)
	for _, s := range []string{"127.0.0.1", "169.254.1.1", multicastIP, "0.0.0.0", "10.20.0.8", "10.30.0.8"} {
		ip, err := netip.ParseAddr(s)
		if err != nil {
			return newFail(3, "E_VERIFY", "selftest IP literal parse failed")
		}
		ips[s] = ip
	}
	if _, reason := checkDestinationIP(ips["127.0.0.1"], testCIDRs); reason == "" {
		return newFail(3, "E_VERIFY", "selftest: loopback must stay denied even inside ALLOWED_CIDR")
	}
	for _, denied := range []string{"169.254.1.1", multicastIP, "0.0.0.0", "10.30.0.8"} {
		if _, reason := checkDestinationIP(ips[denied], testCIDRs); reason == "" {
			return newFail(3, "E_VERIFY", "selftest: special/out-of-CIDR address unexpectedly allowed")
		}
	}
	if _, reason := checkDestinationIP(ips["10.20.0.8"], testCIDRs); reason != "" {
		return newFail(3, "E_VERIFY", "selftest: in-CIDR non-loopback policy IP unexpectedly denied")
	}
	if !portAllowed(testPorts, 8080) || !portAllowed(testPorts, 9001) || portAllowed(testPorts, 22) {
		return newFail(3, "E_VERIFY", "selftest: port range membership mismatch")
	}
	if _, fe := parsePortRanges("0"); fe == nil {
		return newFail(3, "E_VERIFY", "selftest: port 0 must be rejected in allowed_ports")
	}

	// RFC 1929 夹具为固定合成字符串，与真实环境凭据无关；testCfg 是局部副本，不改运行期 cfg。
	testCfg := *cfg
	user, pass := "lab-test-user", "lab-test-pass"
	testCfg.userDigest, testCfg.passDigest = sha256.Sum256([]byte(user)), sha256.Sum256([]byte(pass))
	authReq := []byte{0x01, byte(len(user))}
	authReq = append(authReq, user...)
	authReq = append(authReq, byte(len(pass)))
	authReq = append(authReq, pass...)
	stream := append([]byte{0x05, 0x02, 0x00, 0x02}, authReq...)
	goodRW := &scriptedRW{r: bytes.NewReader(stream)}
	if fe := negotiateGreeting(goodRW, &testCfg); fe != nil {
		return newFail(3, "E_VERIFY", "selftest: valid RFC1929 fixture rejected")
	}
	if !bytes.Equal(goodRW.w.Bytes(), []byte{0x05, 0x02, 0x01, 0x00}) {
		return newFail(3, "E_VERIFY", "selftest: expected server frames 05 02 then 01 00")
	}
	badStream := append([]byte(nil), stream...)
	badStream[len(badStream)-1] ^= 0x01 // 只改最后一个口令字节，验证口令比对确实拒绝差异
	badRW := &scriptedRW{r: bytes.NewReader(badStream)}
	badFE := negotiateGreeting(badRW, &testCfg)
	if badFE == nil || badFE.rc != 4 || badFE.code != "E_AUTH" || !bytes.Equal(badRW.w.Bytes(), []byte{0x05, 0x02, 0x01, 0x01}) {
		return newFail(3, "E_VERIFY", "selftest: wrong password must reply 01 01 and return E_AUTH(4)")
	}

	// 域名 lab.test（长 8=0x08）+ 端口 8080（0x1F90）的 CONNECT 解析；不做 DNS 解析。
	domainFrame := []byte{0x05, 0x01, 0x00, 0x03, 0x08, 'l', 'a', 'b', '.', 't', 'e', 's', 't', 0x1F, 0x90}
	req, rep, fe := readConnectRequest(bytes.NewReader(domainFrame))
	if fe != nil || rep != 0 || !req.isDomain || req.host != "lab.test" || req.port != 8080 {
		return newFail(3, "E_VERIFY", "selftest: domain CONNECT request parse mismatch")
	}
	// BIND(0x02) 与 UDP ASSOCIATE(0x03) 都必须立即给 REP=0x07 且不消费后续地址字段。
	for _, cmd := range []byte{0x02, 0x03} {
		cmdFrame := []byte{0x05, cmd, 0x00, 0x01, 127, 0, 0, 1, 0x1F, 0x90}
		_, rep, fe = readConnectRequest(bytes.NewReader(cmdFrame))
		if fe == nil || rep != 0x07 || !bytes.Equal(buildReply(rep, nil), []byte{0x05, 0x07, 0x00, 0x01, 0, 0, 0, 0, 0, 0}) {
			return newFail(3, "E_VERIFY", "selftest: non-CONNECT command must produce REP=0x07")
		}
	}
	if _, rep, fe = readConnectRequest(bytes.NewReader([]byte{0x05, 0x01, 0x00, 0x09})); fe == nil || rep != 0x08 {
		return newFail(3, "E_VERIFY", "selftest: unsupported ATYP must return REP=0x08")
	}

	// 成功帧在 IPv4 LocalAddr 下应为 10 字节且前四字节恰为 05 00 00 01，端口字段大端一致。
	fakeLocal := &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1), Port: 45678}
	okReply := buildReply(0x00, fakeLocal)
	if len(okReply) != 10 || !bytes.Equal(okReply[:4], []byte{0x05, 0x00, 0x00, 0x01}) || binary.BigEndian.Uint16(okReply[8:10]) != 45678 {
		return newFail(3, "E_VERIFY", "selftest: success reply LocalAddr encoding mismatch")
	}
	return nil
}

// usage 打印非凭据参数与凭据环境注入方式；不含任何真实地址或口令。
func usage() {
	fmt.Print(`SOCKS5 relay for isolated lab (Go 1.22+, stdlib only)
  --bind-addr <ip>         listen IP literal (loopback/private only; default 127.0.0.1)
  --socks-port <1..65535>  listen port (default 1080)
  --allowed-cidr <list>    comma-separated CIDRs (loopback/link-local/multicast still hard-denied)
  --allowed-ports <list>   ports/ranges, e.g. 8080,8443,9000-9002 (default 8080)
  --log-level <level>      DEBUG|INFO|WARN|ERROR (default INFO)
  --config <path>          JSON path (default ./cskf.json; explicit missing exits 1)
  --max-sessions <n>       active session semaphore capacity 1..1024 (default 64)
  --idle-timeout <sec>     idle relay timeout 5..3600 (default 60)
  --selftest               pure in-memory checks; no listener, no DNS, no dial
  --help                   print this help
Required env: CSKF_SOCKS_USER and CSKF_SOCKS_PASS (1..255 bytes each; never CLI).
Methods: only 0x02 (RFC 1929). Commands: only CONNECT (others REP=0x07). No UDP/BIND.
`)
}

// runMain 编排参数解析、帮助/自检分支与常驻服务；命名返回值配合 recover 保证任何未预期 panic 退出码为 2。
func runMain(args []string) (rc int) {
	// 兜底恢复内部 panic：只记通用 E_INTERNAL(2)，不把可能含内部缓冲内容的 panic 值写进日志。
	defer func() {
		if r := recover(); r != nil {
			emitLog("ERROR", "fatal", 2, "unexpected internal panic; server aborted", &logOpts{
				ferr: newFail(2, "E_INTERNAL", "recovered unexpected panic"),
			})
			rc = 2
		}
	}()

	opt, fe := parseCLI(args)
	if fe != nil {
		emitLog("ERROR", "fatal", fe.rc, "command line rejected", &logOpts{ferr: fe})
		return fe.rc
	}
	if opt.help {
		usage()
		return 0 // --help 不读取配置与凭据环境变量
	}
	cfg, fe := loadConfig(opt)
	if fe != nil {
		emitLog("ERROR", "fatal", fe.rc, "configuration or credential environment rejected", &logOpts{ferr: fe})
		return fe.rc
	}
	if opt.selftest {
		if fe := runSelftest(cfg); fe != nil {
			emitLog("ERROR", "fatal", fe.rc, "selftest assertion failed", &logOpts{ferr: fe})
			return fe.rc
		}
		fmt.Printf("selftest ok: greeting=05_02 rfc1929=pass_and_fail connect_parse=ok policy=ok rep07_and_rep08=ok network_io=0\n")
		emitLog("INFO", "selftest.ok", 0, "in-memory protocol and policy selftest passed; no network I/O", nil)
		return 0
	}
	return runServer(cfg)
}

// main 是程序入口；os.Exit 参数来自 runMain 返回值，runMain 内部 defer 在返回前已执行。
func main() { os.Exit(runMain(os.Args[1:])) }
```
条件：见卡头前提；`--selftest` 仍需环境变量 `CSKF_SOCKS_USER` 与 `CSKF_SOCKS_PASS` 非空并通过 `loadConfig`，因为本函数先验证真实四层配置合并。自检内部的 `"lab-test-user"`/`"lab-test-pass"` 只用于内存夹具断言，不写 stdout、stderr 或网络，也不替代运行期凭据。
检测/噪声：`--selftest` 全程只操作 `bytes.Reader`/`bytes.Buffer` 和内存 map/slice，不调用 `net.Listen`、`net.DialTimeout` 或 `LookupNetIP`，不产生 TCP 监听、出站连接或 DNS 包。成功时 stdout 一行摘要、stderr 一条 `selftest.ok`，退出码 0；断言失败写 `fatal`（rc=3）并以退出码 3 结束。

## 预期行为与失败分支

正常启动与隔离复现顺序（所有网络示例只连 `127.0.0.1`）：

1. **离线自检**：先按「校验：」行完成 `go vet ./...`、`go test ./...` 与 `--selftest`。自检通过时 stdout 打印 `selftest ok: ... network_io=0`，退出码 0；它不打开监听口也不解析外部域名。
2. **启动监听**：在临时目录保留上面的 `cskf.json`，当前 shell 注入 `CSKF_SOCKS_USER` 与 `CSKF_SOCKS_PASS` 后执行 `go build` 得到的二进制。正常时 stderr 先出 `config.loaded` 再出 `server.start`；`127.0.0.1:1080` 进入 `LISTEN`，进程未收到信号前持续运行，退出码尚未产生。
3. **回环目标策略拒绝（闭环成功链路中的认证与拒绝分支）**：用 [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（R-C2X-73，凭据同样从其 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 环境变量读取）指向本中继并请求回环目标，例如客户端参数 `--socks-host 127.0.0.1 --socks-port 1080 --c2-host 127.0.0.1 --c2-port 8080 --after none`（**不要**加 `--lab-direct-fallback`）。预期现象是：客户端收到 `05 02`、完成 RFC 1929 `01 00`、随后收到 `05 02 00 01 00 00 00 00 00 00`（`REP=0x02`）后退出 4（`E_PERM`）；中继写 `auth.ok` 与 `request.rejected`（`REP=0x02`、事件 `rc=4`），主进程仍在监听。这验证了「认证通过 ≠ 目标允许」。
4. **非 CONNECT 回 `0x07`**：客户端完成同样握手认证后发送 `05 03 00 01 7F 00 00 01 00 50`（UDP ASSOCIATE；把 `CMD` 换成 `0x02` 即 BIND）会在接收窗口内收到 `05 07 00 01 00 00 00 00 00 00`。手边有 Python 3.11+ 时可在设置好环境变量的隔离 shell 里用单行只读探针核对：`python -c "import os,socket;s=socket.create_connection(('127.0.0.1',1080),3);s.sendall(b'\x05\x02\x00\x02');assert s.recv(2)==b'\x05\x02';u=os.environ['CSKF_SOCKS_USER'].encode();p=os.environ['CSKF_SOCKS_PASS'].encode();s.sendall(bytes([1,len(u)])+u+bytes([len(p)])+p);assert s.recv(2)==b'\x01\x00';s.sendall(bytes([5,3,0,1,127,0,0,1,0,80]));r=s.recv(10);assert r[:2]==b'\x05\x07',r.hex();print('got REP',hex(r[1]))"`。预期打印 `got REP 0x7`，中继侧记 `request.rejected`（事件 `rc=3`、`E_TYPE`），没有任何 UDP 端口打开。
5. **真实非环回靶场目标转发成功链（文字占位说明，不写非环回数值 IP）**：在隔离网络命名空间或另一测试节点的非回环隔离接口上启动自建测试 TCP 服务，使其端口属于 `<ALLOWED_PORTS>`；将 `CSKF_ALLOWED_CIDR` 设为包含该接口地址的隔离子网 `<ALLOWED_CIDR>`，客户端 CONNECT 目标使用该服务地址（或解析到该地址的 `lab.test` 测试域名，若使用 `ATYP=0x03` 需全部解析答案都满足白名单）。预期应答为 `05 00 00 01` + 上游 `LocalAddr` 的 4 字节 IPv4 + 2 字节端口；随后中继双向 `io.Copy`，`connect.ok` 与 `session.done` 的 `bytes` 等于双向应用字节数之和。目标服务看到的源地址是中继接口地址而非客户端源地址。
6. **停机**：向中继发 `SIGTERM`（Linux `kill -TERM`）或在控制台按 Ctrl+C（`SIGINT`/`os.Interrupt`）。预期监听先关闭，活动客户端连接被关闭从而唤醒所有 `io.Copy`，可能先看到若干条 `session.done` WARN（对端被动关闭属停机副作用），最后出现 `server.stop` 并以进程退出码 0 结束。

| 场景 | 程序行为与网络应答 | 进程退出码（或会话日志 rc） | 短码 / 主要事件 |
| --- | --- | --- | --- |
| `--help` / `--selftest` 通过 | 打印用法；或纯内存断言全过，stdout 摘要 + `selftest.ok`，零网络 I/O | 0 | `E_OK` |
| 默认 `./cskf.json` 不存在，凭据环境变量齐全且其他默认合法 | 跳过文件层并记 `config.missing` WARN，继续用环境/默认值启动；注意默认 `allowed_cidr=127.0.0.0/8` 与环回硬拒绝叠加使所有目标默认被拒 | 常驻（会话拒绝 rc=4） | `E_OK`（配置层） |
| 显式 `--config`/`CSKF_CONFIG` 不存在；JSON 非空凭据；CLI 凭据参数；环境凭据缺失/超长；端口/超时/并发越界；CIDR/端口表错；监听 IP 非回环私网或未指定 | `net.Listen` 前拒绝，不监听、不联网 | 1 | `E_ARG`（`fatal`） |
| JSON 空、超 1 MiB、BOM、非 UTF-8、重复键、语法错、非对象、尾随内容 | 文件层解析失败，不监听 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（含 `socks_port` 字符串数字）或环境/CLI 数字词法错误 | 合并层类型/词法失败 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件权限被拒；监听端口权限不足 | 对应打开或绑定调用返回权限错误 | 4 | `E_PERM`（`fatal`） |
| 监听端口被占用或普通 `net.Listen` 失败；运行中非停机 `Accept` 异常 | 写 `fatal`（网络错误）后退出；未启动成功时无监听残留 | 2 | `E_NET`（`fatal`） |
| 客户端问候 `VER!=0x05` 或 `NMETHODS=0` | 不发送正常方法应答，直接关闭连接 | 常驻（会话 rc=3） | `E_VERSION`/`E_VERIFY`（`handshake.failed`） |
| 方法列表不含 `0x02`（如只发 `05 01 00` 试探匿名） | 回 `05 FF` 后关闭，绝不选 `0x00` | 常驻（会话 rc=4） | `E_AUTH`（`handshake.failed`） |
| RFC 1929 `VER!=0x01` / 用户为空 / 口令错误 / 帧中途断开 | 前两者尽量回 `01 01`；口令错回 `01 01`；中途断开不发新应答。均立即关闭该连接 | 常驻（会话 rc=3 或 4） | `E_VERSION`(3)、`E_AUTH`(4) 或 `E_NET`(2)（`handshake.failed`） |
| `CMD=0x02` BIND、`CMD=0x03` UDP ASSOCIATE 或任意非 `0x01` 命令 | 立即回 `05 07 00 01 00 00 00 00 00 00`，不读残余 DST 字段、直接关连接；不开 UDP/第二监听 | 常驻（会话 rc=3） | `E_TYPE`（`request.rejected`） |
| `ATYP` 非 `0x01/0x03/0x04` | 回 `05 08 ...` 后关连接，因无法确定地址长度 | 常驻（会话 rc=3） | `E_TYPE`（`request.rejected`） |
| 域名长度 0、非法域名字符/标签长度；IPv4/IPv6 地址或端口字段未读满就断开/超时 | 非法域名回 `REP=0x01`（rc=3 `E_VERIFY`）；传输截断/超时不回新 REP 或尽力回 `0` 关闭，日志区分 `E_NET`/`E_TIMEOUT` | 常驻（会话 rc=2 或 3） | `E_VERIFY` / `E_NET` / `E_TIMEOUT`（`request.rejected`） |
| 目的端口不在 `<ALLOWED_PORTS>`、IP 不在 `<ALLOWED_CIDR>`、目标命中环回/链路本地/组播/未指定/广播硬拒绝，或域名任一解析答案违规 | 不回 `DialTimeout`，直接回 `05 02 ...`（规则集不允许）并关闭；拒绝原因写入 `err`，不含口令 | 常驻（会话 rc=4） | `E_PERM`（`request.rejected`） |
| 域名 DNS 解析超时 / NXDOMAIN 或无地址 / 解析失败 | 超时回 `0x06`，其他解析错误或无答案回 `0x04` 后关闭 | 常驻（会话 rc=2） | `E_TIMEOUT` / `E_NET`（`request.rejected`） |
| 目标 TCP 5s 拨号超时 / 连接被拒 / 其他网络不可达或错误 | 分别回 `REP=0x06` / `0x05` / `0x01`，关闭客户端连接，主服务继续 | 常驻（会话 rc=2） | `E_TIMEOUT` / `E_NET`（`connect.failed`） |
| CONNECT 成功且 `LocalAddr` 为 IPv4 | 回 `05 00 00 01` + 4B `LocalAddr.IP` + 2B `LocalAddr.Port`；若 `LocalAddr` 为 IPv6 则用 `ATYP=0x04`；双 goroutine 转发并做半关闭 | 常驻（会话正常完成 rc=0；空闲超时收尾 rc=2） | `E_OK` / `E_TIMEOUT`（`connect.ok`、`session.done`） |
| 并发会话达到 `--max-sessions` | 新 TCP 连接建立后被立即关闭，不回 SOCKS 应答，不连任何目标 | 常驻（事件 rc=2） | `E_RATE_LIMIT`（`session.limit`） |
| Ctrl+C / SIGTERM 优雅停机或内部 panic | 停机：关监听与活动连接、等待 goroutine、记 `server.stop`；panic：defer recover 记通用 `fatal` | 停机 0；panic 2 | `E_OK` / `E_INTERNAL` |

## 对应检测观测

以下观测按清单行、RFC 1928/1929 字节布局与库内资料静态整理；本卡未加载 Sigma/Suricata/Zeek 规则实测，规则文件名、阈值与窗口时长均标注**写卡时回填**，不在此编造已生效规则。

- **明文 SOCKS5 协商特征 `05 02 00 02` 与服务端选择帧**：客户端只声明 `0x02` 一个方法时，TCP 载荷前 4 字节为 `05 02 00 02`（`VER=5`、`NMETHODS=2`、方法列表 `00 02`）。客户端若同时声明其他方法，首包可能为 `05 03 00 02 ...`；本服务端只要列表含 `0x02` 就回 2 字节 `05 02`，否则回 `05 FF` 并关闭。检测应在 TCP 流重组后的会话起点匹配 `|05| NN | ... |` 与方法长度自洽，不宜只对单个数据包首字节 `0x05` 告警（噪声高且首包可能分段/与下一帧合并）。客户端首发四字节 `05 02 00 02` 或服务端应答 `05 02` 后紧跟以 `01` 开头的子协商，是用户名口令型 SOCKS5 的强协议线索。
- **RFC 1929 认证子协商 `01` 与明文凭据暴露**：`05 02` 应答之后，客户端发出的下一段流首字节为 `0x01`（子协商版本），随后是 1B `ULEN`、明文用户名、1B `PLEN` 和明文口令，服务端回 `01 00`（通过）或 `01 <非0>`（本卡固定 `01 01`）。这意味着在客户端到中继这段 TCP 路径上做全流量抓包或 Zeek/Suricata 流重组即可直接读出测试用户名口令；生产网络因此绝不可暴露明文 SOCKS5 认证口。防御侧可把 `01 01` 后紧跟 FIN/RST 的比率、单源 IP 高频 `05 FF`/`01 01` 作为口令猜测/错误配置指标，同时按长度差避免把不同 `ULEN` 误判为同一账号重试。载荷内容本身不要落进常规检索日志，抓包证据按敏感凭据数据隔离保存。
- **CONNECT 目标字段与应答 `REP` 指纹**：认证通过后请求头为 `05 01 00 ATYP`：`ATYP=0x01` 跟 4 字节目标 IPv4 + 2 字节大端端口；`ATYP=0x03` 跟 `1B 长度 + ASCII 域名 + 2B 端口`（流内可直接读到目标域名，例如 `05 01 00 03 08 lab.test ...`）；`ATYP=0x04` 跟 16 字节 IPv6 + 2 字节端口。成功应答 IPv4 情形开头为 `05 00 00 01`，策略拒绝为 `05 02`，非 CONNECT 为 `05 07`，未知地址类型为 `05 08`，连接被拒为 `05 05`，解析/主机不可达为 `05 04`，超时为 `0x06`。单条流上提取「`05 01 00 <ATYP>` + 目标地址端口 + 紧随的 `05 0xNN 00`」三元组，可同时区分正常代理使用、扫描/越权探测（大量 `05 02`/`05 05`）和 UDP/BIND 功能误配或探测（`05 07`）。HTTP 明文代理用的是 ASCII `CONNECT host:port HTTP/1.1`，与 SOCKS5 二进制 `05 01 00` 不同，规则不要混写。
- **认证失败、非 CONNECT 与程序自产日志对照**：独立网络遥测可见的连接重置/FIN 序列对应本程序的 `handshake.failed`（`err` 前缀 `E_AUTH` 或 `E_VERSION`）和 `request.rejected`（`msg` 带 `REP=0x02/0x07/0x08`，`rc` 分别 4 或 3）。正常运维软件偶尔会有版本探测，但「同一来源短时反复认证失败」「大量非 CONNECT 命令」「认证成功但紧跟大量 `REP=0x02`」明显指向密码猜测、错误客户端配置或内网可达性测绘。自产 JSONL 可能被攻击者关闭/重定向，必须与 Zeek `conn.log`/自定义 SOCKS 解析、Suricata 流规则或 NetFlow/IPFIX 交叉印证。
- **中继进程到多内网主机的连接扇出与长连接**：单个中继进程 PID（以及相同 `ProcessGuid`）在会话窗口内先与少量客户端源地址建立到 `<BIND_ADDR>:<SOCKS_PORT>` 的连接，随后向 `<ALLOWED_CIDR>` 内多个不同 `DestinationIp` 和 `<ALLOWED_PORTS>` 内端口发起出站 TCP 连接。防守方重点找「**入站连向某内部非标准服务端口/1080，随后同一 PID 向外扇出多条内网 TCP**」的关联，而不是孤立看某一条内网连接：
  - Sysmon 3 `NetworkConnect`（默认关闭，需靶场配置开启；字段 `Image`、`ProcessGuid`、`ProcessId`、`Protocol`、`SourceIp`、`SourcePort`、`DestinationIp`、`DestinationPort`、`Initiated`、`StartTime`）记录中继进程发起的出站连接。非环回目标方向的 Sysmon 3 最稳定；客户端到中继若也走 `127.0.0.1` 回环，Sysmon 3 对 loopback 的记录行为随版本与配置变化，需同时用套接字表、ETW `Microsoft-Windows-Kernel-Network`（`TcpIp`/`UdpIp` 关键字按版本核对）或本机抓包补齐入站侧。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
  - 连接时长与字节形态：在 Zeek `conn.log`、流量探针或 NetFlow 中表现为入站到中继的会话时长与对应中继到目标的会话高度重叠（一对入/出会话时间窗口嵌套），中继上行字节量近似下一跳出站字节量、目标回包字节量近似中继下行字节量；长会话可长达数十秒到数分钟直到 `--idle-timeout`（默认 60 s）或半关闭结束。单看流量总量会与 HTTP 代理/SSH 端口转发混淆，结合前面的 `0x05` 首段特征区分度最高。
- **主机监听端口与 `socks5` 进程归属**：在 Windows 用 `Get-NetTCPConnection -State Listen -LocalPort 1080` 查 `OwningProcess`，再用 `Get-CimInstance Win32_Process -Filter "ProcessId=<OwningProcess>"` 核对 `ExecutablePath`、`CommandLine`、`ParentProcessId`；在 Linux 用 `ss -lntp`（或 `lsof -nP -iTCP:1080 -sTCP:LISTEN`）和 `/proc/<pid>/cmdline`、`readlink /proc/<pid>/exe` 关联。攻击者或测试者可能把二进制直接命名为 `socks5`、`socks5-relay`，或用 `go run socks5_relay.go` 启动使命令行含 `socks5` 字样；进程名匹配应作为线索而非唯一条件，改名后的未知 Go 二进制同样可用「非常规路径可执行文件 + 监听回环/内网端口 + 明文 `05 02` 首包 + 内网扇出」识别。进程启动可见 Sysmon 1 `ProcessCreate`（`CommandLine` 不含本卡口令，因为口令只走环境变量）与 Linux auditd `execve`；环境变量值在 `/proc/<pid>/environ` 中可被同权限读取，靶场结束须清环境。
- **目标侧与代理链视角**：目标服务日志中的客户端源地址是**中继机**而不是发起者，原始客户端信息只存在于中继内存、入站套接字表和 `connect.ok` 中 `target=` 与来源的时序对应（本卡刻意不把入站客户端 IP 写进目标载荷）。多跳代理链（本中继再串到上游代理或与其他转发器组合）会让首跳只看到下一跳代理地址，后续跳才看到最终目标；对照客户端卡的多跳说明可解释为何单点日志看不到完整目的链。
- **ATT&CK 映射与库内链接**：
  - **T1090.001（Proxy: Internal Proxy）**，<https://attack.mitre.org/techniques/T1090/001/>：中继部署在内网/靶场内部节点，代表其他主机向内网目标转发连接，正对应本卡的内部代理与中继扇出语义；若串联多级外部代理再扩展考虑 `T1090.003`，本卡不以此为主编号。
  - **T1572（Protocol Tunneling）**，<https://attack.mitre.org/techniques/T1572/>：应用协议流量被封装进 SOCKS5 TCP 会话穿越网络边界；当隧道内层再承载 C2 协议、或与 SSH/Chisel 等封装叠加时同样落入该技术的观测面。若上层再套 TLS，外层 socks 协商仍明文而内层载荷呈 TLS 外观，相关加密观测参考库内对应映射。
  - 库内衔接：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（观测层次与流量/代理日志关联）、[代理出口检查](../../../协议命令卡/代理出口检查.md)（`socks5`/`socks5h` 解析位置与首字节 `0x05` 观测）、[隧道与转发](../../../协议命令卡/隧道与转发.md)（SSH 动态转发与转发审计对照，注意合规 `ssh -D` 是常见噪声源）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离靶场运行与证据边界）、[SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（客户端侧同一段字节流和 Sysmon/DNS 视角）。本卡专属成品 Sigma/Suricata 规则 ID、文件名与阈值：**写卡时回填**。
- **误报与基线**：企业批准的 SOCKS5 代理、开发调试代理、`ssh -D` 本地动态转发、漏洞扫描器和合规运维跳板同样会产生 `0x05` 握手与连接扇出。检测策略应把「已批准代理服务白名单（固定镜像哈希、固定服务账号、固定监听地址与白名单目标集）」与「临时用户目录可执行程序、非白名单时间窗、认证失败后成功、跨多个内网网段扇出」组合判分，避免仅凭监听 1080 端口一刀切封禁。

## 清理与回滚

- **正常停机与进程复验**：在运行窗口按 Ctrl+C，或核对 PID 后向自建进程发 `SIGTERM`（PowerShell 可先执行 `$owningPid = (Get-NetTCPConnection -LocalPort 1080 -State Listen).OwningProcess`，确认 `Get-CimInstance Win32_Process -Filter "ProcessId=$owningPid"` 的 `ExecutablePath` 是本次实验二进制后再 `Stop-Process -Id $owningPid`；Linux 用 `ss -lntp` 核对 PID 后对该自建 PID 执行 `kill -TERM`）。预期最后一条服务事件为 `server.stop`、进程退出码 0；随后重查 `Get-NetTCPConnection -LocalPort 1080 -State Listen -ErrorAction SilentlyContinue` 或 `ss -lntp | grep ':1080'` 应无本次监听。若有卡死的异常实例，确认 PID 属于本实验后才强制结束。
- **删除编译与配置文件**：删除实验二进制（`socks5-relay.exe` 或 `socks5-relay`）、为 `./...` 命令创建的临时 `go.mod`（若目录中原本没有 Go 模块；纯标准库构建不会产生外部依赖 `go.sum`，如生成了临时 `go.sum` 一并删除）、临时 `cskf.json` 与重定向的 `.jsonl` 日志。若日志由 shell 以 `umask 077` 创建，删除前无需改系统 ACL；不要把它们复制回知识库目录。
- **清除测试凭据与环境变量**：关闭实验 shell 最彻底；若继续使用当前 shell，精确清除本卡涉及的变量：
  - Bash：`unset CSKF_SOCKS_USER CSKF_SOCKS_PASS CSKF_CONFIG CSKF_BIND_ADDR CSKF_SOCKS_PORT CSKF_ALLOWED_CIDR CSKF_ALLOWED_PORTS CSKF_LOG_LEVEL CSKF_MAX_SESSIONS CSKF_IDLE_TIMEOUT_SEC`，再用 `env | grep '^CSKF_'` 核对（若同机还有其他靶场会话，只核对本次设置项已清空，不影响其他变量）。
  - PowerShell：`Remove-Item Env:CSKF_SOCKS_USER,Env:CSKF_SOCKS_PASS,Env:CSKF_CONFIG,Env:CSKF_BIND_ADDR,Env:CSKF_SOCKS_PORT,Env:CSKF_ALLOWED_CIDR,Env:CSKF_ALLOWED_PORTS,Env:CSKF_LOG_LEVEL,Env:CSKF_MAX_SESSIONS,Env:CSKF_IDLE_TIMEOUT_SEC -ErrorAction SilentlyContinue`，再用 `Get-ChildItem Env:CSKF_*` 核对。用户级/系统级环境若未写入则无需恢复注册表/配置。
- **抓包与凭据脱敏清理**：RFC 1929 测试口令在链路上是明文，实验 `.pcap/.pcapng` 与包含口令上下文的原始日志只留靶场受控临时盘（按 D17/靶场证据规范交接），对外归档前删除口令字节或仅保留十六进制长度与哈希摘要；正式卡与版本库不保存这些副本。
- **恢复观测配置与环境快照**：本程序自身不改系统代理、防火墙、服务、计划任务或注册表，无需回滚这些系统项。若为了观测临时修改了 Sysmon 配置（开启事件 3）、ETW 会话、Zeek/Suricata 本地规则或 Windows 防火墙放行规则，用测试前备份恢复 Sysmon 配置、停止自建 ETW 会话并删除临时 `.etl`、移除临时防火墙规则（按规则名精确删除，不批量清空防火墙），最后恢复快照或复验 Sysmon/防火墙配置与基线一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../../项目文档/写作规范.md)：7 字段卡头、按职责分段与详尽注释、收尾四节与写入边界。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：四层配置优先级、Go `var`/`-ldflags` 注入方式、JSON Lines 固定字段与脱敏、退出码 0–4 与 `E_*` 短码、Go 1.22+ 依赖基线。清单行的 6 个专用占位符尚未列入 D02 第 2 节固定表，本卡已在占位符表标明来源，未修改公共约定文件。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 第 300 行 R-C2X-108 清单行（本次按任务限制只写目标 Markdown，未运行 git、未改清单或 README；认领行仍为原状态，由协调方按交接流程处理）、[控制通道代码卡 README](../README.md)（仅作目录定位阅读）。
- [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（R-C2X-73）：同协议客户端侧的 `05 02 00 02`、RFC 1929、CONNECT 编码、`REP` 映射与 Sysmon/DNS 观测口径，本卡与其组成隔离回环拒绝链的客户端参照。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[代理出口检查](../../../协议命令卡/代理出口检查.md)、[隧道与转发](../../../协议命令卡/隧道与转发.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：代理流量观测层次、SOCKS 命令方向、Sysmon 字段与靶场停止条件。上述库内文件均为静态阅读核对。

### 标准与官方文档（离线核对编号与 API 语义，未实时抓取网页；取得/核对日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 本卡核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 1928: SOCKS Protocol Version 5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1928> | 1996-03；方法协商 `0x05`/`NMETHODS`/`0x02`/`0xFF`、`CMD=0x01` CONNECT、BIND `0x02`、UDP ASSOCIATE `0x03`、`ATYP=0x01/0x03/0x04`、`RSV=0x00`、`REP=0x00`–`0x08` 与应答 `BND.ADDR`/`BND.PORT` 字段边界 | IETF/RFC Editor 文档版权条款（见原文） |
| RFC 1929: Username/Password Authentication for SOCKS V5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1929> | 1996-03；子协商版本 `0x01`、`ULEN`/`PLEN` 1–255、`STATUS=0x00` 成功与非 0 失败、失败后关闭连接 | IETF/RFC Editor 文档版权条款（见原文） |
| RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90（2017-12）；JSON 对象语法、字符串转义与 UTF-8 编码边界（配置不允许注释与尾随逗号） | IETF Trust / RFC Editor 条款 |
| Go `net`、`net/netip`、`io`、`crypto/subtle` 包文档与 Go 下载页 | The Go Authors / Google | <https://pkg.go.dev/net> ；<https://pkg.go.dev/net/netip> ；<https://pkg.go.dev/crypto/subtle> ；<https://go.dev/dl/> | Go 1.22+ 基线（D02 第 8 节）：`net.Listen`、`net.DialTimeout`、`TCPAddr.LocalAddr`、`SetReadDeadline`/`SetWriteDeadline`、`CloseWrite`、`netip.Addr.Unmap`/`IsLoopback`/`IsPrivate`、`LookupNetIP`、`io.ReadFull` 与 `ConstantTimeCompare` 语义；本卡仅使用标准库 | Go 源码 BSD-3-Clause；网站文档许可见对应页面 |
| Sysmon events（事件 1、3、7、11、22） | Microsoft Sysinternals / Microsoft Learn | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | `ProcessCreate`（1）、`NetworkConnect`（3，默认禁用）、`ImageLoad`（7）、`FileCreate`（11）、`DnsQuery`（22）字段名与启用前提；loopback 覆盖与版本/配置关系未实机核验 | Microsoft 文档 CC BY 4.0 |
| MITRE ATT&CK：T1090.001 Internal Proxy；T1572 Protocol Tunneling | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090/001/> ；<https://attack.mitre.org/techniques/T1572/> | 子技术/技术编号与名称；仅作出处标注与映射，规则阈值未回填 | CC BY-SA 4.0 |

### 许可

本卡文字与所附 Go 源码（含自检夹具与全部补写注释）为项目原创内容，采用 MIT 许可。文中引用的 RFC 编号与标准文本归 IETF/RFC Editor 及其权利方，Go 标准库 API 与工具名称归 Go 项目及 Google，Sysmon 文档归 Microsoft，ATT&CK 编号与名称归 The MITRE Corporation，均仅作事实核对与出处标注，未复制其受许可约束的长段原文或代码。示例中的 `127.0.0.1`、`lab.test`、端口、时间戳、字节数与 `"lab-test-user"`/`"lab-test-pass"` 自检字符串均为回环地址、保留测试域名或合成非秘密夹具，不含真实域名、公网 IP、真实凭据、令牌或密钥。
取得/核对日期：2026-12-23；证据状态：`文档核对`（未执行编译、`go vet ./...`、`go test ./...` 或靶场抓包实测）。
