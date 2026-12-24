# SOCKS5 CONNECT 客户端通道（R-C2X-73）
语言/运行时：C++17（MSVC x64 单文件控制台程序） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）、Windows SDK 10.0.22621（`winsock2.h`、`ws2tcpip.h`、`ws2_32.lib`）、系统 `ws2_32.dll`（Winsock 2.2） ｜ 前提与权限：仅已授权隔离靶场或本机回环自建 SOCKS5 代理与测试目标服务；普通用户权限，不改系统代理、注册表、服务与防火墙；`<SOCKS_USER>`/`<SOCKS_PASS>` 仅为运行时注入的靶场测试凭据 ｜ 动作：TCP 连 `<SOCKS_HOST>:<SOCKS_PORT>`（超时 `<SOCKS_TIMEOUT_MS>`）→ 发 `0x05`+`NMETHODS`+方法列表（`0x00`/`0x02`）→ 读 2B 选方法，`0x02` 走 RFC 1929 子协商并校验 `0x01`/`STATUS` → 发 CONNECT `0x05 0x01 0x00 ATYP`+地址（`0x03` 域名 1B 长度 / `0x01` IPv4 / `0x04` IPv6）+2B 大端 `<C2_PORT>` → 读 `VER REP RSV ATYP BND.ADDR BND.PORT` 并按 REP `0x01`–`0x08` 分别记录 → 成功后原 socket 跑 HTTP/1.1（TLS 交接口说明）；`--next-proxy` 多跳嵌套；`--lab-direct-fallback` 显式开启时握手失败直连回退 ｜ 占位符：`<SOCKS_HOST>`、`<SOCKS_PORT>`、`<SOCKS_USER>`、`<SOCKS_PASS>`、`<C2_HOST>`、`<C2_PORT>`、`<SOCKS_TIMEOUT_MS>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-73，给出单文件 C++17/WinSock2 实现 `SOCKS5_CONNECT客户端.cpp`（UTF-8 无 BOM）。程序完成 SOCKS5 方法协商、RFC 1929 用户名口令子协商、CONNECT 请求与变长应答解析、非零 `REP` 分类记录，并在打通后的同一条 TCP 套接字上发送最小 HTTP/1.1 请求；同时支持 `--next-proxy` 多跳 SOCKS 嵌套与仅在显式命令行开关下的直连回退。用途是让防守方与学习者在隔离靶场复现该通道，对照 SOCKS5 首包字节、代理日志、HTTP 承载与 Sysmon 网络/DNS 事件。

边界：

- 只连接本机回环、RFC 1918 私网、`localhost` 或 `.test` 保留测试域；`<SOCKS_HOST>`、`<C2_HOST>` 与 `--next-proxy` 的下一跳地址都经同一实验室主机校验，公网 IP 与非 `.test` 真实域名在配置阶段即以 `E_ARG`（退出 1）拒绝。
- 示例只用回环地址、`lab.test`/`c2.lab.test` 测试域名、自建 SOCKS5 测试服务与占位凭据；源码与示例不含真实域名、公网 IP、令牌或密钥。
- `<SOCKS_USER>`、`<SOCKS_PASS>` 只从 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 或未入库本地 JSON 注入，不提供命令行参数与编译期宏（防口令进入 Sysmon 1 `CommandLine` 或进程列表），日志只记长度或 `***`，绝不打印口令原文。
- 默认在代理失败时直接退出非零码，**不回退直连**；只有命令行显式给出 `--lab-direct-fallback` 且失败属于 `rc=2`（`E_NET`/`E_TIMEOUT`，如代理 TCP 不可达、超时、握手中途断开或 `REP=0x01/0x03/0x04/0x05/0x06`）时，才对 `<C2_HOST>:<C2_PORT>` 直连一次并用 `WARN` 日志标记；认证失败（rc=4）与协议/能力校验失败（rc=3）不回退。环境变量与 JSON 不能开启该回退。
- 程序不写文件（除调用方自行重定向 `stderr`）、不改系统代理或注册表、不执行任务、不执行下载载荷；HTTP 响应只读状态行与头区，读满后关闭套接字。本卡为静态撰写与标准/文档核对，**未在 Windows 实机编译、未搭建代理实测、未采集事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **连的是代理，不是目标**。`connect_tcp` 只对 `<SOCKS_HOST>:<SOCKS_PORT>` 做 `getaddrinfo` 与非阻塞 `connect` + `select`（超时 `<SOCKS_TIMEOUT_MS>` 毫秒）并读 `SO_ERROR` 确认成功；成功后切回阻塞模式并设 `SO_RCVTIMEO`/`SO_SNDTIMEO`（Windows 上这两个选项对非阻塞套接字不生效）。易错点：用系统默认阻塞 `connect` 会拖数分钟，或把代理 TCP 建连成功误当作隧道已通——`connect` 成功只代表到代理的 TCP 通了。`<SOCKS_TIMEOUT_MS>` 作用于每次 `select` 与每次阻塞 `send`/`recv`（单次调用超时，不是整个握手的总预算），超时归 `E_TIMEOUT`（rc=2），其余 Winsock 错误归 `E_NET`（rc=2）。
2. **方法列表与 `0xFF`**。`<SOCKS_USER>` 非空时方法列表发 `{0x00, 0x02}`（`NMETHODS=2`），未配置凭据时只发 `{0x00}`（`NMETHODS=1`），与 Go `golang.org/x/net/proxy` 在 `Auth != nil` 时的行为一致。代理返回 2 字节 `[VER, METHOD]`：先验 `VER==0x05`（否则 `E_VERSION` rc=3）；`METHOD==0x00` 跳过子协商直接进入 CONNECT（即使本地配了凭据也不强发）；`METHOD==0x02` 进入 RFC 1929；`0xFF`（`NO ACCEPTABLE METHODS`）或未知方法码一律关闭套接字并记 `E_AUTH`（rc=4），**绝不降方法重试**。若代理选 `0x02` 而本地未给凭据，报 `E_AUTH` 并退出 4。
3. **RFC 1929 子协商**（RFC 1929 §2）：请求为 `0x01 + ULEN(1B) + USER + PLEN(1B) + PASS`，`ULEN`、`PLEN` 均为 1–255 字节（不含结尾 NUL），超长或为空会在编码前拒绝。响应固定 2 字节：`VER` 必须为 `0x01`（否则 `E_VERSION` rc=3），`STATUS==0x00` 才算通过；任何非零 `STATUS` 表示认证失败，服务端随后关闭连接，本卡记 `E_AUTH`（rc=4）并关闭套接字，不在同一套接字上重发。`send` 可能短写、`recv` 可能半包，全部经 `send_all`/`recv_exact` 循环完成，不把一次 `recv` 当成完整 2 字节响应。
4. **`ATYP` 选择与 DNS 防泄露**。`<C2_HOST>` 经 `inet_pton` 判定：`0x01` IPv4（4B）与 `0x04` IPv6（16B，不带 `[]` 括号）直接编码二进制字面量；其余按域名编码为 `0x03 + 1B 长度（1–255）+ 原始域名字节`。**域名模式下绝不调用 `getaddrinfo(<C2_HOST>)`**，目标域名只出现在发给代理的 CONNECT 载荷里，由代理端解析（等价于 `curl --socks5-hostname` / `socks5h://`），因此本机 Sysmon 22 与本地 DNS 服务器都看不到 `<C2_HOST>`。注意 `<SOCKS_HOST>` 本身若不是 IP 字面量仍需本地 `getaddrinfo`（或用 `localhost`），这不属于目标域名泄露。`inet_pton` 只是字符串转二进制，不发网络包。`--lab-direct-fallback` 触发的直连才会对 `<C2_HOST>` 调 `getaddrinfo`，日志会显式记 `tunnel.direct_dns`。
5. **CONNECT 请求与应答边界**。请求固定 4 字节头 `05 01 00 ATYP`（`0x01` 为 `CMD=CONNECT`，`RSV=0x00`）后接地址和 2 字节**大端**端口（`htons` 或手工高低字节，本卡手工移位避免字节序歧义）。应答先读 4 字节 `VER REP RSV ATYP`：`VER` 必须为 `0x05`，`RSV` 必须为 `0x00`（非 0 按 `E_VERIFY` rc=3 拒绝）。随后按 `ATYP` 读变长 `BND.ADDR`：`0x01` 读 4B、`0x03` 先读 1B 长度再读该长度字节、`0x04` 读 16B，最后读 2B `BND.PORT`。**必须先读完整条应答再看 `REP`**：即便 `REP!=0`，也要把 `BND.ADDR/BND.PORT` 消费完才能按完整记录判读；若应答里 `ATYP` 是不认识的值，因无法得知 `BND.ADDR` 边界，立即关闭套接字并报 `E_TYPE`（rc=3），不在残留未读字节上跑 HTTP/TLS。
6. **`REP` 非 0 分别记录、各自映射退出码**（RFC 1928 §6，映射细节见退出码表）：`0x01` 通用代理失败（`E_NET`/2）、`0x02` 规则集拒绝（`E_PERM`/4）、`0x03` 网络不可达（`E_NET`/2）、`0x04` 主机不可达（`E_NET`/2）、`0x05` 连接被拒（`E_NET`/2）、`0x06` TTL 过期（`E_TIMEOUT`/2）、`0x07` 命令不支持（`E_TYPE`/3）、`0x08` 地址类型不支持（`E_TYPE`/3），未定义值归 `E_VERIFY`（3）。每条失败日志的 `msg` 都带 `REP=0xNN` 与独立标签。`0x08` 常因代理拒绝域名 `ATYP` 引起：允许改成传 IP 字面量走 `0x01`/`0x04`，但**不为迁就代理而本地解析域名**，那会破坏防泄露语义。
7. **多跳嵌套顺序**。`--next-proxy host:port`（可重复，IPv6 写 `[addr]:port`）按「由近到远」给出 P2、P3……，完整链为 `客户端 → P1(<SOCKS_HOST>:<SOCKS_PORT>) → P2 → … → C2`。程序先 TCP 连 P1；第 `i` 跳在这条已通的套接字上与 `chain[i]` 做 SOCKS5 握手，CONNECT 的目标写 `chain[i+1]` 的主机端口（最后一跳写 `<C2_HOST>:<C2_PORT>`）。因此 P1 的代理日志只看到去 P2 的 CONNECT，P2 的日志才看到去 C2 的 CONNECT；本机 Sysmon 3 也只有客户端到 P1 的连接。多跳各跳可用各自凭据（P1 用 `socks_user`/`socks_pass`，后续跳共用可选环境变量 `CSKF_NEXT_PROXY_USER`/`CSKF_NEXT_PROXY_PASS`）。外层链路最长建议 3 跳，程序硬上限 4 跳防误配放大。
8. **隧道成功后的上层承载**。最后一跳 CONNECT `REP=0x00` 后，返回的 `SOCKET` 已是端到端透明字节流，像普通 TCP 一样 `send`/`recv` 即可。默认 `--after http`（无需参数）在原 socket 上发最小明文 HTTP/1.1 `GET`（`Connection: close`），读到 `\r\n\r\n` 或上限 64 KiB 后解析状态码并关闭；完整的 `Content-Length`/`chunked` 体解析见 [原始HTTP11_beacon](原始HTTP11_beacon.md)（R-C2X-52）。若上层是 TLS：客户端在这条 socket 上跑 Schannel（`InitializeSecurityContext` + `EncryptMessage`/`DecryptMessage` 封装收发）或 OpenSSL（`SSL_set_fd` 后 `SSL_connect`），`SNI` 取 `<C2_HOST>`，证书链与主机名校验必须开启；TLS ClientHello 是在代理隧道内部发出的，外层 TCP 只连代理，代理到目标那一段可见明文 SNI。需要 TLS 握手实现时配合 [自签测试CA与校验](自签测试CA与校验.md) 与 [mTLS双向证书通道](mTLS双向证书通道.md)，本卡源码聚焦 SOCKS5 握手与原 socket 明文 HTTP 自检。
9. **`--selftest` 离线自检**。只合并并校验四层配置，向 `stdout` 打印方法协商包十六进制、RFC 1929 包的总字节数（**不打印凭据字节**）、实际编码的 CONNECT 请求十六进制与 `ATYP`、链路跳数及直连回退开关；不调用 `WSAStartup`、不创建套接字、不发起任何 DNS 或网络流量，退出 0。

与 Go `golang.org/x/net/proxy` 对照：`proxy.SOCKS5("tcp", "<SOCKS_HOST>:<SOCKS_PORT>", &proxy.Auth{User:..., Password:...}, &net.Dialer{Timeout:...})` 内部同样完成上述协商与 `ATYP=0x03` 编码；Go 路径要做多跳，需自定义 `Dial` 闭包先用前一跳的 `DialContext` 拨到下一跳代理地址，再对该连接复用 SOCKS5 客户端握手，逻辑与本卡 `establish_tunnel` 逐跳复用同一 `SOCKET` 等价。

## 配置、占位符与日志

按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2、3、6 节，非凭据项优先级为 `命令行 > CSKF_<NAME> 环境变量 > JSON 字段 > 编译期默认宏`；配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析，显式路径不存在退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`），默认路径不存在跳过文件层并记 WARN。下表前 4 项为本卡用到的 D02 第 2 节固定占位符；后 5 项来自清单行 R-C2X-73，尚未登记进 D02 第 2.6 节，本卡沿用 D02 命名与四层规则并在卡内声明（写卡时回填登记），不另造其他 D02 占位符。

| 占位符 | 来源 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 取值约束与用途 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | D02 固定 | host，默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | 目标主机：IPv4/IPv6 字面量编码 `0x01`/`0x04`，其余编码 `0x03` 域名（1–253 字符）；仅限回环/私网/`localhost`/`.test` |
| `<C2_PORT>` | D02 固定 | uint16，默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | `--c2-port` | 1–65535；CONNECT 末 2 字节大端目标端口（本地自建 HTTP 测试服务示例用 `8080`） |
| `<LOG_LEVEL>` | D02 固定 | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不输出到 `stderr` |
| `<CONFIG_FILE>` | D02 固定 | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | UTF-8 无 BOM、≤1 MiB、顶层对象；重复键/尾随垃圾拒绝 |
| `<SOCKS_HOST>` | 清单行补充 | host，默认 `127.0.0.1` | `socks_host` | `CSKF_SOCKS_HOST` | `CSKF_SOCKS_HOST_DEFAULT` | `--socks-host` | 第一跳 SOCKS5 代理地址；客户端 TCP `connect` 与 `getaddrinfo` 的目标；仅限回环/私网/`localhost`/`.test` |
| `<SOCKS_PORT>` | 清单行补充 | uint16，默认 `1080` | `socks_port` | `CSKF_SOCKS_PORT` | `CSKF_SOCKS_PORT_DEFAULT` | `--socks-port` | 1–65535；第一跳 SOCKS5 监听端口 |
| `<SOCKS_USER>` | 清单行补充 | secret/string，默认 `""`（空=不提供） | `socks_user` | `CSKF_SOCKS_USER` | 禁止（凭据不编译进源码） | 禁止（防进进程列表） | 非空时长度 1–255 字节、无控制字符，且须与 `<SOCKS_PASS>` 成对；非空时方法列表才含 `0x02` |
| `<SOCKS_PASS>` | 清单行补充 | secret，默认 `""` | `socks_pass` | `CSKF_SOCKS_PASS` | 禁止 | 禁止 | 1–255 字节、无控制字符；日志与自检均不输出原文，示例 JSON 留空由环境变量运行时注入 |
| `<SOCKS_TIMEOUT_MS>` | 清单行补充 | uint32 毫秒，默认 `5000` | `socks_timeout_ms` | `CSKF_SOCKS_TIMEOUT_MS` | `CSKF_SOCKS_TIMEOUT_MS_DEFAULT` | `--socks-timeout-ms` | 100–60000；同时用于非阻塞 TCP `connect` 等待与握手/HTTP 阶段的 `SO_RCVTIMEO`、`SO_SNDTIMEO` |

程序自有命令行选项（不新增占位符）：`--next-proxy <host:port>`（可重复 0–3 次，指定由近到远的后续跳代理，IPv6 须 `[addr]:port`）、`--lab-direct-fallback`（显式允许握手失败直连回退一次）、`--after <http|none>`（隧道打通后跑 HTTP/1.1 自检或立即关闭，默认 `http`）、`--http-path </path>`（自检 GET 路径，默认 `/`，1–256 字符且无空格/控制字符/`?`/`#`）、`--selftest`（只读拼装自检）、`--help`。后续跳的凭据若需要，用非 D02 环境变量 `CSKF_NEXT_PROXY_USER`/`CSKF_NEXT_PROXY_PASS` 注入（同样成对校验、不入日志）。

隔离靶场 `cskf.json` 示例（合法 JSON，RFC 8259 无注释无尾逗号；`socks_user`/`socks_pass` 留空，运行时由当前会话环境变量注入）：

```json
{
  "socks_host": "127.0.0.1",
  "socks_port": 1080,
  "socks_user": "",
  "socks_pass": "",
  "socks_timeout_ms": 5000,
  "c2_host": "c2.lab.test",
  "c2_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；`jq -e . cskf.json >/dev/null` 校验语法；`c2_host` 若自建服务只监听 IPv4 回环可改为 `127.0.0.1`（此时走 `ATYP=0x01`）；文件不得写入真实域名、公网 IP 或真实口令，用后删除。
检测/噪声：读取配置文件本身不是网络行为；Sysmon 11（FileCreate）只在用户创建/写入该 JSON 或重定向日志文件时出现；`config.loaded` 日志不打印 `socks_user`/`socks_pass` 的值，只记 `empty` 或 `***`。

`stderr` 按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines（每行 ≤4 KiB、不写 `null`）。固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `socks5client`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`（`短码: 原因`，≤256 字符）、`remote_addr`（数值 `IP:端口`，不含 userinfo）、`bytes`、`duration_ms`。事件名：`config.missing`、`config.unknown_fields`、`config.loaded`、`selftest`、`proxy.tcp`、`socks.greeting`、`socks.auth`、`socks.connect`、`tunnel.hop_failed`、`tunnel.http_sent`、`tunnel.http_reply`、`tunnel.direct_fallback`、`tunnel.direct_dns`、`tunnel.done`、`fatal`。下方为虚构示意日志（未实测）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"socks5client","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: socks=127.0.0.1:1080 c2=c2.lab.test:8080 atyp=domain creds=*** timeout_ms=5000 hops=1 fallback=0"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"socks5client","event":"proxy.tcp","session_id":"","task_id":"","rc":0,"msg":"TCP connected to first SOCKS hop","remote_addr":"127.0.0.1:1080","duration_ms":4}
{"ts":"2026-12-23T08:00:00.113Z","level":"INFO","component":"socks5client","event":"socks.greeting","session_id":"","task_id":"","rc":0,"msg":"hop 0 method selected: 0x02","bytes":2,"duration_ms":2}
{"ts":"2026-12-23T08:00:00.119Z","level":"INFO","component":"socks5client","event":"socks.auth","session_id":"","task_id":"","rc":0,"msg":"RFC 1929 user/pass status=0x00","bytes":2,"duration_ms":6}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"socks5client","event":"socks.connect","session_id":"","task_id":"","rc":0,"msg":"CONNECT succeeded ATYP=0x03 BND=0.0.0.0:0","bytes":11,"duration_ms":11}
{"ts":"2026-12-23T08:00:00.142Z","level":"INFO","component":"socks5client","event":"tunnel.http_reply","session_id":"","task_id":"","rc":0,"msg":"HTTP status=200 headers complete","bytes":128,"duration_ms":12}
{"ts":"2026-12-23T08:00:00.145Z","level":"WARN","component":"socks5client","event":"socks.connect","session_id":"","task_id":"","rc":2,"msg":"CONNECT failed REP=0x05 connection_refused ATYP=0x01","err":"E_NET: connection refused by target via SOCKS proxy","bytes":10,"duration_ms":9}
```
条件：仅在隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用 `jq -c .` 逐行校验，测试后删除；示例时间戳与字节数为示意值。前 6 行展示无认证外的完整成功链（其中示例首行配置 `c2.lab.test` 对应第 5 行 `ATYP=0x03`），最后一行单独示意某次 `REP=0x05` 失败（运行中失败即退出，不与上行属于同一轮）。
检测/噪声：这是本程序自产日志，不等同于 EDR/网络遥测；`socks.auth` 与 `socks.greeting` 不含口令与用户名原文，只记协议状态码与方法号。

| 退出码 | 短码 | 本卡程序实际触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 离线拼装成功；SOCKS5 握手与 CONNECT 成功且 `--after http` 读到合法 HTTP 状态行（或 `--after none` 直接关闭） |
| 1 | `E_ARG` | 未知参数或缺值（含显式传入 `--socks-user`/`--socks-pass`）；显式 `--config` 不存在；`log_level` 非枚举；端口、`socks_timeout_ms` 越界；`http_path` 或 `c2_host`/`socks_host`/`next-proxy` 格式或实验室边界不符；凭据只设一项、为空字节或超 255 字节或含控制字符；`--next-proxy` 超 3 个 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `WSAStartup`/`socket`/`connect` 失败、代理连接被拒或重置、握手收发中途对端关闭（`E_NET`）；`select` 建连超时或 `SO_RCVTIMEO`/`SO_SNDTIMEO` 超时（`E_TIMEOUT`）；`REP=0x01`（通用代理失败）、`0x03`（网络不可达）、`0x04`（主机不可达）、`0x05`（连接拒绝）归 `E_NET`，`REP=0x06`（TTL 过期）归 `E_TIMEOUT`；未预期异常归 `E_INTERNAL`（以上均为未开 `--lab-direct-fallback` 时的进程退出码） |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` / `E_FRAME` / `E_TYPE` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符或环境变量数字解析失败（`E_VERIFY`）；方法/认证/CONNECT 应答的 `VER` 非预期值（`E_VERSION`）、`RSV!=0`（`E_VERIFY`）；应答 `ATYP` 非 `0x01/0x03/0x04` 或 `REP=0x07`（命令不支持）/`REP=0x08`（地址类型不支持）（`E_TYPE`）；HTTP 头区超 64 KiB 或状态行畸形（`E_FRAME`）。除 `ATYP` 未知与 HTTP 阶段错误外，SOCKS 阶段校验失败均不触发直连回退 |
| 4 | `E_AUTH` / `E_PERM` | 配置文件读取被拒（`E_PERM`）；`METHOD=0xFF` 或代理返回不支持的方法码、代理选 `0x02` 但本地无凭据、RFC 1929 `STATUS!=0`（`E_AUTH`）；`REP=0x02` 规则集拒绝按策略拒绝归 `E_PERM`（退出 4）。`E_AUTH`/`E_PERM`（rc=4）均**不触发**直连回退；直连回退仅限显式 `--lab-direct-fallback` 下的 `rc=2`（`E_NET`/`E_TIMEOUT`）失败 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS SOCKS5_CONNECT客户端.cpp ws2_32.lib`（MSVC 19.3x x64 开发者命令提示符、Windows SDK 10.0.22621；源码内亦有 `#pragma comment(lib, "ws2_32.lib")`；输出 `SOCKS5_CONNECT客户端.exe`，编译产物不提交；宏覆盖示例 `/DCSKF_SOCKS_PORT_DEFAULT=1080`）。

校验：`SOCKS5_CONNECT客户端.exe --selftest`（离线校验配置与 CONNECT 拼装，不建 socket、不查 DNS，退出 0）与 `jq -e . cskf.json >/dev/null`（校验示例 JSON）。

## 代码单元

源码按职责分为 11 段，按顺序拼合（去掉各块首行「第 n/11 段」标注注释）即为完整的 `SOCKS5_CONNECT客户端.cpp`。各段边界均落在函数或完整结构体外；保存时编码为 UTF-8 无 BOM。

### 1. 文件头、默认宏、常量与基础结构

本段给出 Winsock 头文件顺序（`winsock2.h` 必须先于 `windows.h`）、D02 默认宏（全部指向回环或 D02 默认值）、编译期上限与三个核心结构：`Failure` 携带 D02 退出码/短码/原因，`ProxyHop` 描述一跳代理，`Config` 与 `Options` 分别保存合并后的最终配置与原始命令行层。凭据不定义编译期宏。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 1/11 段：文件头、默认宏、常量与基础结构
// SOCKS5_CONNECT客户端.cpp —— R-C2X-73 SOCKS5 CONNECT 客户端通道（仅隔离靶场）
// 调用链：TCP 连 <SOCKS_HOST>:<SOCKS_PORT>（超时 <SOCKS_TIMEOUT_MS>）
//   -> 0x05 NMETHODS 方法协商（0x00/0x02）-> 0x02 时 RFC 1929 子协商（0x01 VER、STATUS=0）
//   -> CONNECT 05 01 00 ATYP + DST.ADDR + 2B 大端 <C2_PORT>（域名 ATYP=0x03 不在本地查 DNS）
//   -> 读 VER REP RSV ATYP BND.ADDR BND.PORT 并按 REP 分别记录
//   -> 原 socket 跑 HTTP/1.1 自检（TLS 由上层接管同一 SOCKET）；支持 --next-proxy 多跳与显式回退直连。
// 安全边界：只连回环/私网/localhost/.test；凭据只经环境变量或本地 JSON 注入，不打印、不进命令行。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 基线
#endif
#include <winsock2.h>        // 必须先于 windows.h 包含，避免 winsock.h v1 符号冲突
#include <ws2tcpip.h>        // getaddrinfo、getnameinfo、inet_pton、inet_ntop
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <utility>
#include <vector>
#pragma comment(lib, "ws2_32.lib")
// D02 编译期默认宏：仅作四层合并最低优先级；口令不设宏。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_SOCKS_HOST_DEFAULT
#define CSKF_SOCKS_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_SOCKS_PORT_DEFAULT
#define CSKF_SOCKS_PORT_DEFAULT 1080
#endif
#ifndef CSKF_SOCKS_TIMEOUT_MS_DEFAULT
#define CSKF_SOCKS_TIMEOUT_MS_DEFAULT 5000
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
constexpr size_t kMaxConfigBytes = 1048576;   // D02 配置文件 1 MiB 上限
constexpr size_t kMaxHttpHeadBytes = 65536;   // 隧道内 HTTP 头区读取上限
constexpr size_t kMaxNextProxies = 3;         // --next-proxy 最多 3 个，总跳数上限 4
// Failure：rc 严格取 D02 的 0–4；code 为 E_* 短码；detail 只放不含凭据的简短原因。
struct Failure {
    int rc = 0;
    std::string code = "E_OK";
    std::string detail;
};
// make_fail：构造非零结果；ok()：构造成功结果（rc=0）。
Failure make_fail(int rc, const char* code, std::string detail) {
    Failure f; f.rc = rc; f.code = code; f.detail = std::move(detail); return f;
}
Failure ok() { return Failure{}; }
bool is_ok(const Failure& f) { return f.rc == 0; }
// ProxyHop：一跳 SOCKS5 代理的地址与可选 RFC 1929 凭据；user 为空表示只报 0x00 方法。
struct ProxyHop {
    std::string host;
    uint16_t port = 0;
    std::string user;
    std::string pass;
};
// Config：四层合并并通过实验室边界校验后的运行配置；chain[0] 即 <SOCKS_HOST>:<SOCKS_PORT>。
struct Config {
    std::vector<ProxyHop> chain;
    std::string c2_host, http_path = "/", log_level = "INFO";
    uint16_t c2_port = 0;
    uint32_t timeout_ms = 5000;
    bool lab_direct_fallback = false, after_http = true;
};
// Options：命令行原始输入；overrides 以 D02 JSON 字段名为键，凭据键在此不允许出现。
struct Options {
    std::map<std::string, std::string> overrides;
    std::vector<std::string> next_proxies;
    std::string config_path, after = "http";
    bool config_explicit = false, selftest = false, help = false, lab_direct_fallback = false;
};
int g_log_level = 1;             // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
volatile LONG g_stop = 0;        // 控制台 Ctrl+C/Break 停止标志，只由信号回调原子写
```

条件：见卡头前提；需以 MSVC x64 与 Windows SDK 10.0.22621 编译，所有段都处于匿名命名空间内直至第 11 段关闭。
检测/噪声：本段只有编译期宏与类型声明，不产生网络、文件、进程或模块事件；默认宏值全部是回环地址。

### 2. 日志、时间戳、十六进制工具与 RAII 守卫

本段实现 D02 第 4 节 JSON Lines 日志、RFC 3339 UTC 毫秒时间戳、十六进制格式化、`IP:端口` 数值格式化（`NI_NUMERICHOST` 防反向 DNS）以及 Winsock/套接字/`addrinfo` 的 RAII 守卫，保证任何错误分支返回都关闭句柄。`log_line` 不新增扩展字段，`msg` 截断到 256 字节。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 2/11 段：日志、时间戳、十六进制工具与 RAII 守卫
// now_ms：取系统时钟 Unix 毫秒，供 duration_ms 统计使用。
long long now_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}
// utc_now：生成 YYYY-MM-DDTHH:MM:SS.mmmZ；gmtime_s 失败时回退纪元零点字符串。
std::string utc_now() {
    long long ms = now_ms();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, ms % 1000);
    return b;
}
// json_escape：转义引号、反斜杠与控制字符，保证单行 JSON 合法；UTF-8 原样保留。
std::string json_escape(const std::string& in) {
    std::string out; out.reserve(in.size() + 8);
    for (unsigned char c : in) {
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
        else out += static_cast<char>(c);
    }
    return out;
}
// level_num：把级别名映射为 0..3；未知字符串按 WARN(2) 处理（枚举合法性另由配置校验保证）。
int level_num(const char* s) {
    if (std::strcmp(s, "DEBUG") == 0) return 0;
    if (std::strcmp(s, "INFO") == 0) return 1;
    if (std::strcmp(s, "ERROR") == 0) return 3;
    return 2;
}
// log_line：按 g_log_level 过滤后向 stderr 写一行 JSON Lines；session_id/task_id 恒空，凭据由调用方保证不传入。
void log_line(const char* level, const char* event, int rc, const std::string& msg,
              const Failure* fail = nullptr, const std::string& remote = "",
              long long bytes = -1, long long duration_ms = -1) {
    if (level_num(level) < g_log_level) return;
    std::string line = std::string("{\"ts\":\"") + utc_now() + "\",\"level\":\"" + level +
        "\",\"component\":\"socks5client\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg.substr(0, 256)) + "\"";
    // 可选字段仅在适用时拼接：err 截断 256 字节，bytes/duration_ms 非负才输出。
    if (fail != nullptr && fail->rc != 0)
        line += ",\"err\":\"" + json_escape((fail->code + ": " + fail->detail).substr(0, 256)) + "\"";
    if (!remote.empty()) line += ",\"remote_addr\":\"" + json_escape(remote) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// hex2：格式化单个字节为 0xNN（用于 VER/METHOD/STATUS/ATYP/REP 日志，永不格式化口令缓冲）。
std::string hex2(uint8_t v) {
    char b[8]; std::snprintf(b, sizeof(b), "0x%02X", static_cast<unsigned>(v)); return b;
}
// to_hex：把非凭据报文（问候或 CONNECT）转为空格分隔小写十六进制供 --selftest 核对。
std::string to_hex(const std::vector<uint8_t>& v) {
    std::string out; char b[4];
    for (size_t i = 0; i < v.size(); ++i) {
        std::snprintf(b, sizeof(b), "%02x", static_cast<unsigned>(v[i]));
        if (i) out += ' ';
        out += b;
    }
    return out;
}
// format_endpoint：用数值标志把 sockaddr 格式化为 IP:port（IPv6 加 []），不做 PTR 反向解析。
std::string format_endpoint(const sockaddr* sa, socklen_t len) {
    char h[NI_MAXHOST] = {}, p[NI_MAXSERV] = {};
    if (getnameinfo(sa, len, h, NI_MAXHOST, p, NI_MAXSERV, NI_NUMERICHOST | NI_NUMERICSERV) != 0)
        return "unknown";
    std::string hs(h);
    return (hs.find(':') != std::string::npos ? "[" + hs + "]" : hs) + ":" + p;
}
// console_ctrl_handler：Ctrl+C/Break 只置停止标志并立即返回 TRUE，不在信号上下文做网络或日志 I/O。
BOOL WINAPI console_ctrl_handler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT) { InterlockedExchange(&g_stop, 1); return TRUE; }
    return FALSE;
}
// WsaGuard：WSAStartup 成功后由析构对称调用 WSACleanup。
struct WsaGuard { bool started = false; ~WsaGuard() { if (started) WSACleanup(); } };
// SocketGuard：非拷贝可移动；析构 closesocket，避免握手失败分支泄漏套接字。
struct SocketGuard {
    SOCKET s = INVALID_SOCKET;
    explicit SocketGuard(SOCKET v = INVALID_SOCKET) : s(v) {}
    ~SocketGuard() { if (s != INVALID_SOCKET) closesocket(s); }
    SocketGuard(const SocketGuard&) = delete;
    SocketGuard& operator=(const SocketGuard&) = delete;
    SocketGuard(SocketGuard&& o) noexcept : s(o.s) { o.s = INVALID_SOCKET; }
    SocketGuard& operator=(SocketGuard&& o) noexcept {
        if (this != &o) { if (s != INVALID_SOCKET) closesocket(s); s = o.s; o.s = INVALID_SOCKET; }
        return *this;
    }
};
// AddrInfoGuard：RAII 释放 getaddrinfo 返回的链表。
struct AddrInfoGuard {
    addrinfo* p = nullptr;
    explicit AddrInfoGuard(addrinfo* v = nullptr) : p(v) {}
    ~AddrInfoGuard() { if (p) freeaddrinfo(p); }
    AddrInfoGuard(const AddrInfoGuard&) = delete;
    AddrInfoGuard& operator=(const AddrInfoGuard&) = delete;
};
```

条件：见卡头前提；`gmtime_s` 为 MSVC 安全 CRT 版本；`format_endpoint` 只在已连上或读取到套接字地址后调用。
检测/噪声：写 `stderr` 与 `WSACleanup`/`closesocket` 清理不产生 Sysmon 网络连接事件；用户用 shell 重定向日志时才出现文件创建（Sysmon 11）。RAII 在错误返回路径关闭套接字会产生 TCP FIN/RST，属于代理侧连接关闭日志的一部分。

### 3. UTF-8 校验与最小严格 JSON 解析

本段实现 RFC 3629 UTF-8 校验和 RFC 8259 单遍对象解析器 `JsonObjParser`：拒绝 BOM（在解析入口检查）、非 UTF-8、重复键、尾随内容与非对象顶层；解析结果存为 `JVal`，用 `kind` 区分字符串（0）、数字（1）、布尔/null（2）与容器（3），以便配置合并时区分 `E_JSON`（语法错）与 `E_VERIFY`（字段类型不符）。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 3/11 段：UTF-8 校验与最小严格 JSON 解析
// valid_utf8：按首字节长度与续字节 10xxxxxx 校验，排除过长编码、代理区与 >U+10FFFF。
bool valid_utf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        if ((c == 0xE0 && c1 < 0xA0) || (c == 0xED && c1 >= 0xA0) ||
            (c == 0xF0 && c1 < 0x90) || (c == 0xF4 && c1 >= 0x90)) return false;
        i += n;
    }
    return true;
}
// JVal：kind 0=string(text 存解码文本)、1=number(text 存数字原文)、2=true/false/null、3=object/array。
struct JVal { int kind = 0; std::string text; };
// JsonObjParser：只输出顶层键值表；嵌套容器仅做括号配对与字符串跳过并记 kind=3，用于类型校验。
class JsonObjParser {
public:
    explicit JsonObjParser(const std::string& t) : s_(t) {}
    // parse：入口校验 BOM、UTF-8 与顶层花括号配对，重复键直接失败。
    bool parse(std::map<std::string, JVal>& out, std::string& err) {
        if (s_.size() >= 3 && static_cast<unsigned char>(s_[0]) == 0xEF &&
            static_cast<unsigned char>(s_[1]) == 0xBB && static_cast<unsigned char>(s_[2]) == 0xBF) {
            err = "UTF-8 BOM not allowed"; return false;
        }
        if (!valid_utf8(s_)) { err = "invalid UTF-8"; return false; }
        ws(); if (!eat('{')) { err = "top-level must be object"; return false; }
        ws(); if (eat('}')) return ws_ok();
        for (;;) {
            ws(); std::string key;
            if (!str(key)) { err = "invalid object key"; return false; }
            ws(); if (!eat(':')) { err = "expected colon"; return false; }
            ws(); JVal v;
            if (!val(v)) { err = "invalid value"; return false; }
            if (out.count(key)) { err = "duplicate key"; return false; }
            out[key] = std::move(v); ws();
            if (eat('}')) return ws_ok();
            if (!eat(',')) { err = "expected comma or closing brace"; return false; }
        }
    }
private:
    const std::string& s_; size_t p_ = 0;
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
    bool ws_ok() { ws(); return p_ == s_.size(); }  // 顶层闭合后只允许空白，拒绝尾随垃圾
    bool hex4(unsigned int& out) {                  // 解析 \uXXXX 的 4 位十六进制
        if (p_ + 4 > s_.size()) return false; out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[p_++];
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    static void put_utf8(std::string& o, unsigned int cp) {  // 码点编码为 1–4 字节 UTF-8
        if (cp <= 0x7F) o += static_cast<char>(cp);
        else if (cp <= 0x7FF) {
            o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F));
        } else if (cp <= 0xFFFF) {
            o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }
    bool str(std::string& out) {                    // RFC 8259 字符串与全部转义、代理对
        if (!eat('"')) return false; out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r'; else if (e == 't') out += '\t';
            else if (e == 'u') {
                unsigned int cp = 0; if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理后必须紧跟 \uDC00–\uDFFF
                    if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                    p_ += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                put_utf8(out, cp);
            } else return false;
        }
        return false;
    }
    bool skip_container() {                         // 校验嵌套 {} / [] 配对并跳过字符串内部括号
        char open = s_[p_++], close = (open == '{') ? '}' : ']'; int depth = 1; std::string tmp;
        while (p_ < s_.size() && depth > 0) {
            if (s_[p_] == '"') { if (!str(tmp)) return false; continue; }
            if (s_[p_] == open) ++depth; else if (s_[p_] == close) --depth;
            ++p_;
        }
        return depth == 0;
    }
    bool val(JVal& v) {                             // 分派字符串、容器、字面量与数字词法
        if (p_ >= s_.size()) return false;
        char c = s_[p_];
        if (c == '"') { v.kind = 0; return str(v.text); }
        if (c == '{' || c == '[') { v.kind = 3; v.text.clear(); return skip_container(); }
        if (c == 't' || c == 'f' || c == 'n') {
            const char* lit = (c == 't') ? "true" : (c == 'f') ? "false" : "null";
            size_t n = std::strlen(lit);
            if (s_.compare(p_, n, lit) != 0) return false;
            p_ += n; v.kind = 2; v.text.assign(lit, n); return true;
        }
        size_t st = p_; eat('-');
        if (!eat('0')) { if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; }
        if (eat('.')) { size_t d0 = p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; if (p_ == d0) return false; }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_; eat('+'); eat('-'); size_t d0 = p_;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            if (p_ == d0) return false;
        }
        v.kind = 1; v.text = s_.substr(st, p_ - st); return p_ > st;
    }
};
```
条件：见卡头前提；输入文本长度已被第 5 段限制在 1 MiB 以内，解析器引用外部字符串时不复制全文；本段只做内存解析。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存运算不产生网络、文件或注册表事件。

### 4. 命令行解析与四层取值辅助

本段实现十进制无符号解析、`host:port`（含 `[IPv6]:port`）解析、`parse_cli` 白名单参数扫描和 `CLI > CSKF_* 环境变量 > JSON > 默认宏` 的取值函数。`--socks-user`/`--socks-pass` 不在白名单内会被拒绝，保证口令不进入命令行；`--next-proxy` 可重复但最多 3 次。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 4/11 段：命令行解析与四层取值辅助
// parse_u32：严格十进制解析 0..4294967295；空串、符号、空白或非数字返回 false。
bool parse_u32(const std::string& s, uint32_t& out) {
    if (s.empty() || s.size() > 10) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;  // 提前拒绝溢出，防回绕绕过端口检查
    }
    out = static_cast<uint32_t>(v); return true;
}
// parse_host_port：解析 host:port 或 [IPv6]:port；裸 IPv6 因冒号歧义被拒绝；端口限 1–65535。
bool parse_host_port(const std::string& s, std::string& host, uint16_t& port) {
    size_t colon = std::string::npos;
    if (!s.empty() && s[0] == '[') {
        size_t close = s.find(']');
        if (close == std::string::npos || close + 1 >= s.size() || s[close + 1] != ':') return false;
        host = s.substr(1, close - 1); colon = close + 1;
    } else {
        if (s.find(':') != s.rfind(':')) return false;  // 多个冒号说明未加括号 IPv6
        colon = s.rfind(':'); if (colon == std::string::npos) return false;
        host = s.substr(0, colon);
    }
    uint32_t p = 0;
    if (host.empty() || !parse_u32(s.substr(colon + 1), p) || p < 1 || p > 65535) return false;
    port = static_cast<uint16_t>(p); return true;
}
// is_cli_key：只允许与下表对应的非凭据键通过通用 --key value 映射。
bool is_cli_key(const std::string& k) {
    static const char* keys[] = {"socks_host", "socks_port", "socks_timeout_ms",
                                 "c2_host", "c2_port", "log_level", "http_path"};
    for (const char* x : keys) if (k == x) return true;
    return false;
}
// parse_cli：扫描 argv；未知选项、缺值或 next-proxy 超限返回 E_ARG(1)；--help/--selftest 为布尔开关。
Failure parse_cli(int argc, char** argv, Options& opt) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { opt.help = true; continue; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        if (a == "--lab-direct-fallback") { opt.lab_direct_fallback = true; continue; }
        if (a.rfind("--", 0) != 0 || i + 1 >= argc)
            return make_fail(1, "E_ARG", "unknown argument or missing value: " + a);
        std::string val = argv[++i];  // 所有剩余分支均需要一个紧随的值参数
        if (a == "--config") { opt.config_path = val; opt.config_explicit = true; continue; }
        if (a == "--after") {
            if (val != "http" && val != "none") return make_fail(1, "E_ARG", "--after must be http or none");
            opt.after = val; continue;
        }
        if (a == "--next-proxy") {
            if (opt.next_proxies.size() >= kMaxNextProxies)
                return make_fail(1, "E_ARG", "too many --next-proxy hops (max 3)");
            opt.next_proxies.push_back(val); continue;
        }
        std::string key = a.substr(2);  // 把 --xxx-yyy 归一化为 JSON 字段名 xxx_yyy 后查白名单
        std::replace(key.begin(), key.end(), '-', '_');
        if (!is_cli_key(key)) return make_fail(1, "E_ARG", "unsupported option: " + a);
        opt.overrides[key] = val;
    }
    return ok();
}
// lookup_raw：按 CLI > 环境变量 CSKF_KEY > JSON 优先级取值；返回 1 命中、0 未提供、-1 JSON 类型不符。
// need_string=true 要求 JSON kind==0，否则要求 kind==1；空环境变量字符串按未设置处理。
int lookup_raw(const Options& opt, const std::string& key,
               const std::map<std::string, JVal>& json, bool need_string, std::string& out) {
    auto ci = opt.overrides.find(key);
    if (ci != opt.overrides.end()) { out = ci->second; return 1; }
    std::string env_name = "CSKF_";
    for (char c : key) env_name += static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    const char* ev = std::getenv(env_name.c_str());
    if (ev && *ev) { out = ev; return 1; }
    auto ji = json.find(key);
    if (ji != json.end()) {
        int want = need_string ? 0 : 1;
        if (ji->second.kind != want) return -1;
        out = ji->second.text; return 1;
    }
    return 0;
}
// resolve_str：解析字符串项；宏/默认值由 def 给出（nullptr 视为空串），bad 记录类型不符。
std::string resolve_str(const Options& opt, const std::string& key,
                        const std::map<std::string, JVal>& json, const char* def, bool& bad) {
    std::string v; int st = lookup_raw(opt, key, json, true, v);
    if (st < 0) { bad = true; return ""; }
    if (st == 0) return def ? std::string(def) : std::string();
    return v;
}
// resolve_u32：解析无符号整数项；JSON 非数字或环境/CLI 非十进制记 bad（后续归 E_VERIFY），越界交上层判 E_ARG。
uint32_t resolve_u32(const Options& opt, const std::string& key,
                     const std::map<std::string, JVal>& json, uint32_t def, bool& bad) {
    std::string v; int st = lookup_raw(opt, key, json, false, v);
    if (st < 0) { bad = true; return 0; }
    if (st == 0) return def;
    uint32_t out = 0;
    if (!parse_u32(v, out)) { bad = true; return 0; }
    return out;
}
```

条件：见卡头前提；`parse_cli` 仅解析参数文本，不读配置、不碰网络；凭据只能走 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 或 JSON 环境。
检测/噪声：无独立网络行为；命令行参数本身会出现在 Sysmon 1 `ProcessCreate.CommandLine`，这是凭据不开放 `--socks-user`/`--socks-pass` 的原因。

### 5. 实验室主机边界、路径校验与 JSON 文件读取

本段限定所有目标与代理主机只能是回环、`10/8`、`172.16/12`、`192.168/16`、IPv6 `::1`/`fc00::/7` 私网、`localhost` 或 `.test` 域名，防止示例被直接指向公网；同时实现 ≤1 MiB 严格 JSON 文件读取，区分默认路径缺失跳过与显式路径缺失退出 1。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 5/11 段：实验室主机边界、路径校验与 JSON 文件读取
// valid_domain_name：校验 1–253 字符、各 label 1–63 字符且首尾非 '-'、不含空 label 的域名语法。
bool valid_domain_name(const std::string& h) {
    if (h.empty() || h.size() > 253 || h.front() == '.' || h.back() == '.' || h.find("..") != std::string::npos)
        return false;
    size_t start = 0;
    while (start < h.size()) {
        size_t dot = h.find('.', start);
        size_t end = (dot == std::string::npos) ? h.size() : dot;
        size_t len = end - start;
        if (len == 0 || len > 63 || h[start] == '-' || h[end - 1] == '-') return false;
        for (size_t i = start; i < end; ++i) {
            unsigned char c = static_cast<unsigned char>(h[i]);
            if (!std::isalnum(c) && c != '-') return false;  // 域名 ASCII 字符约束
        }
        if (dot == std::string::npos) break;
        start = dot + 1;
    }
    return true;
}
// is_lab_host：仅放行回环、RFC1918/ULA 私网、localhost 与 .test；拒绝括号、路径、userinfo 与公网地址。
bool is_lab_host(const std::string& h) {
    // IPv6 字面量允许含 ':'，仅拒绝空白、斜杠、反斜杠、@ 与括号。
    if (h.empty() || h.size() > 253 || h.find_first_of(" /\\@[]") != std::string::npos) return false;
    std::string low = h;
    std::transform(low.begin(), low.end(), low.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (low == "localhost") return true;
    uint8_t b4[4] = {};
    if (inet_pton(AF_INET, h.c_str(), b4) == 1) {  // IPv4 字面量范围判断（纯内存，不查 DNS）
        return b4[0] == 127 || b4[0] == 10 ||
               (b4[0] == 172 && b4[1] >= 16 && b4[1] <= 31) || (b4[0] == 192 && b4[1] == 168);
    }
    uint8_t b16[16] = {};
    if (inet_pton(AF_INET6, h.c_str(), b16) == 1) {  // IPv6 字面量：仅 ::1 与 fc00::/7
        bool loop1 = b16[15] == 1;
        for (int i = 0; i < 15; ++i) if (b16[i] != 0) loop1 = false;
        return loop1 || (b16[0] & 0xFE) == 0xFC;
    }
    if (low.size() <= 5 || low.compare(low.size() - 5, 5, ".test") != 0) return false;  // 非 .test 域名拒绝
    return valid_domain_name(low);
}
// valid_http_path：自检 GET 路径限 1–256 字符、以 '/' 开头且无空白/控制字符/'?'/'#'，防请求行注入。
bool valid_http_path(const std::string& u) {
    if (u.empty() || u.size() > 256 || u[0] != '/') return false;
    for (unsigned char c : u)
        if (c <= 0x20 || c == 0x7F || c == '?' || c == '#') return false;
    return true;
}
// read_json_file：读取配置文件到顶层键值表；默认路径 ENOENT 跳过并记 WARN，显式路径缺失 E_ARG(1)，拒读 E_PERM(4)。
Failure read_json_file(const std::string& path, bool explicit_flag, std::map<std::string, JVal>& json) {
    errno = 0;
    FILE* fp = std::fopen(path.c_str(), "rb");
    if (fp == nullptr) {
        int e = errno;
        if (e == EACCES) return make_fail(4, "E_PERM", "config file access denied");
        if (e == ENOENT && !explicit_flag) {
            log_line("WARN", "config.missing", 0, "default config not found; using env and defaults");
            return ok();
        }
        // 显式指定路径不存在按 D02 归 E_ARG(1)，目录或其他打开错误亦在此拒绝。
        return make_fail(1, "E_ARG", e == ENOENT ? "explicit config not found" : "config file open failed");
    }
    std::string raw; char buf[4096]; size_t n = 0; bool too_big = false;
    while ((n = std::fread(buf, 1, sizeof(buf), fp)) > 0) {
        raw.append(buf, n);
        if (raw.size() > kMaxConfigBytes) { too_big = true; break; }  // 超限立即停读，防内存放大
    }
    bool read_err = std::ferror(fp) != 0;
    std::fclose(fp);
    if (too_big) return make_fail(3, "E_JSON", "config exceeds 1 MiB");
    if (read_err) return make_fail(3, "E_VERIFY", "config file read error");
    std::string perr;
    if (!JsonObjParser(raw).parse(json, perr)) return make_fail(3, "E_JSON", perr);
    return ok();
}
```

条件：见卡头前提；`is_lab_host` 对 IPv4/IPv6 字面量使用 `inet_pton`（纯字符串转换，不发起 DNS 查询）；配置文件须为 UTF-8 无 BOM。
检测/噪声：读配置文件在文件系统过滤器/Sysmon 11（仅创建时）或 Sysmon 23/审计对象访问策略下才可能留痕；默认配置缺失只写一条 `WARN` 日志，不访问网络。

### 6. 四层配置合并与最终校验

本段按四层优先级合并全部字段，先判类型/数值语法错误（`E_VERIFY` rc=3），再判范围、实验室主机与凭据成对约束（`E_ARG` rc=1），组装由近到远的 `cfg.chain`（P1 + `--next-proxy` 各跳），并设置全局日志阈值。日志输出只含地址端口、跳数、超时与回退标志，不含凭据原文。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 6/11 段：四层配置合并与最终校验
// valid_cred_pair：user/pass 要么同时为空（不提供认证），要么各自 1–255 字节且无控制字符/DEL。
bool valid_cred_pair(const std::string& user, const std::string& pass) {
    if (user.empty() && pass.empty()) return true;
    if (user.empty() || pass.empty() || user.size() > 255 || pass.size() > 255) return false;
    for (unsigned char c : user) if (c < 0x20 || c == 0x7F) return false;
    for (unsigned char c : pass) if (c < 0x20 || c == 0x7F) return false;
    return true;
}
// load_config：读取 JSON、按 D02 优先级合并并做语义校验；失败返回带 rc/code 的 Failure。
Failure load_config(const Options& opt, Config& cfg) {
    const char* ec = std::getenv("CSKF_CONFIG");  // 路径优先级：--config > CSKF_CONFIG > 编译默认宏
    bool has_env_cfg = (ec && *ec);
    bool explicit_cfg = opt.config_explicit || has_env_cfg;
    std::string path = !opt.config_path.empty() ? opt.config_path : (has_env_cfg ? std::string(ec) : std::string(CSKF_CONFIG_DEFAULT));
    std::map<std::string, JVal> json;
    Failure rf = read_json_file(path, explicit_cfg, json);
    if (!is_ok(rf)) return rf;
    bool bad_type = false;
    std::string socks_host = resolve_str(opt, "socks_host", json, CSKF_SOCKS_HOST_DEFAULT, bad_type);
    std::string c2_host = resolve_str(opt, "c2_host", json, CSKF_C2_HOST_DEFAULT, bad_type);
    std::string log_level = resolve_str(opt, "log_level", json, CSKF_LOG_LEVEL_DEFAULT, bad_type);
    std::string http_path = resolve_str(opt, "http_path", json, "/", bad_type);
    // 凭据因 parse_cli 白名单拦截只可能来自环境变量或 JSON；缺省为空串（无认证模式）。
    std::string user = resolve_str(opt, "socks_user", json, "", bad_type);
    std::string pass = resolve_str(opt, "socks_pass", json, "", bad_type);
    uint32_t socks_port = resolve_u32(opt, "socks_port", json, CSKF_SOCKS_PORT_DEFAULT, bad_type);
    uint32_t c2_port = resolve_u32(opt, "c2_port", json, CSKF_C2_PORT_DEFAULT, bad_type);
    uint32_t timeout_ms = resolve_u32(opt, "socks_timeout_ms", json, CSKF_SOCKS_TIMEOUT_MS_DEFAULT, bad_type);
    // 后续跳凭据仅从非 D02 环境变量读取，不接受 JSON/CLI，避免多套凭据落盘。
    std::string next_user, next_pass;
    if (const char* eu = std::getenv("CSKF_NEXT_PROXY_USER")) next_user = eu;
    if (const char* ep = std::getenv("CSKF_NEXT_PROXY_PASS")) next_pass = ep;
    if (bad_type) return make_fail(3, "E_VERIFY", "config field type mismatch or malformed number");
    if (log_level != "DEBUG" && log_level != "INFO" && log_level != "WARN" && log_level != "ERROR")
        return make_fail(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (socks_port < 1 || socks_port > 65535 || c2_port < 1 || c2_port > 65535 ||
        timeout_ms < 100 || timeout_ms > 60000)
        return make_fail(1, "E_ARG", "port must be 1..65535 and socks_timeout_ms 100..60000");
    if (!valid_http_path(http_path)) return make_fail(1, "E_ARG", "invalid http_path");
    if (!valid_cred_pair(user, pass) || !valid_cred_pair(next_user, next_pass))
        return make_fail(1, "E_ARG", "credentials must be paired, 1..255 non-control bytes each");
    if (!is_lab_host(socks_host) || !is_lab_host(c2_host))
        return make_fail(1, "E_ARG", "socks_host and c2_host must be loopback/private/localhost/.test");
    // 组装代理链：chain[0] 是 <SOCKS_HOST>:<SOCKS_PORT>，其后按 --next-proxy 出现顺序追加。
    cfg.chain.push_back({socks_host, static_cast<uint16_t>(socks_port), user, pass});
    for (const auto& np : opt.next_proxies) {
        std::string nh; uint16_t nport = 0;
        if (!parse_host_port(np, nh, nport) || !is_lab_host(nh))
            return make_fail(1, "E_ARG", "--next-proxy host:port invalid or outside lab range");
        cfg.chain.push_back({nh, nport, next_user, next_pass});
    }
    cfg.c2_host = c2_host; cfg.c2_port = static_cast<uint16_t>(c2_port);
    cfg.http_path = http_path; cfg.timeout_ms = timeout_ms; cfg.log_level = log_level;
    cfg.lab_direct_fallback = opt.lab_direct_fallback; cfg.after_http = (opt.after == "http");
    g_log_level = level_num(log_level.c_str());
    // 未知 JSON 字段只记一次 WARN 计数，不打印键名或值（避免意外携带敏感信息）。
    static const char* known[] = {"socks_host", "socks_port", "socks_user", "socks_pass",
                                  "socks_timeout_ms", "c2_host", "c2_port", "log_level", "http_path"};
    size_t unknown = 0;
    for (const auto& kv : json) {
        bool hit = false;
        for (const char* k : known) if (kv.first == k) hit = true;
        if (!hit) ++unknown;
    }
    if (unknown > 0) log_line("WARN", "config.unknown_fields", 0, "ignored unknown json keys count=" + std::to_string(unknown));
    log_line("INFO", "config.loaded", 0,
             "config loaded: socks=" + socks_host + ":" + std::to_string(socks_port) +
             " c2=" + c2_host + ":" + std::to_string(c2_port) +
             " creds=" + (user.empty() ? "none" : "***") + " timeout_ms=" + std::to_string(timeout_ms) +
             " hops=" + std::to_string(cfg.chain.size()) + " fallback=" + (cfg.lab_direct_fallback ? "1" : "0"));
    return ok();
}
```

条件：见卡头前提；`opt.overrides` 只含白名单键，因此 `resolve_str` 对 `socks_user`/`socks_pass` 实际只走环境变量与 JSON 两层。
检测/噪声：`config.loaded` 与 `config.unknown_fields` 为程序自产日志，不是系统遥测；配置中的口令不会写入任何日志字段。

### 7. 传输层 TCP 建连与定长收发

本段实现代理 TCP 连接（非阻塞 `connect` + `select` + `SO_ERROR`，成功后切回阻塞并设置收发超时）和全缓冲 `send_all`/`recv_exact`。`connect_tcp` 只在 `establish_tunnel` 入口对第一跳 `chain[0]` 调用，后续跳不再走 TCP `connect`；`from_wsa` 把 `WSAETIMEDOUT`/`WSAEWOULDBLOCK` 归 `E_TIMEOUT`，其余归 `E_NET`。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 7/11 段：传输层 TCP 建连与定长收发
// from_wsa：把 Winsock 错误码映射为 D02 网络/超时失败（rc=2），detail 只含位置与数值错误码。
Failure from_wsa(int wsa_err, const char* where) {
    std::string s = std::string(where) + " WSA error " + std::to_string(wsa_err);
    if (wsa_err == WSAETIMEDOUT || wsa_err == WSAEWOULDBLOCK)
        return make_fail(2, "E_TIMEOUT", s);
    return make_fail(2, "E_NET", s);
}
// connect_tcp：解析代理地址并逐个候选地址非阻塞 connect，成功后设置阻塞收发超时；out 接管套接字所有权。
Failure connect_tcp(const std::string& host, uint16_t port, uint32_t timeout_ms,
                    SocketGuard& out, std::string& remote_out) {
    addrinfo hints{}; hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM; hints.ai_protocol = IPPROTO_TCP;
    std::string ps = std::to_string(port);
    addrinfo* raw = nullptr;
    // 注意：此处只对代理地址 host（即 <SOCKS_HOST>）做解析；域名目标 <C2_HOST> 绝不进入本函数，除非直连回退。
    int gai = getaddrinfo(host.c_str(), ps.c_str(), &hints, &raw);
    if (gai != 0 || raw == nullptr)
        return make_fail(2, "E_NET", std::string("getaddrinfo failed: ") + gai_strerrorA(gai));
    AddrInfoGuard ai(raw);
    Failure last = make_fail(2, "E_NET", "no usable address candidate");
    for (addrinfo* cur = raw; cur != nullptr; cur = cur->ai_next) {
        if (InterlockedCompareExchange(&g_stop, 0, 0) != 0)
            return make_fail(2, "E_NET", "stopped by console signal");
        SOCKET fd = socket(cur->ai_family, SOCK_STREAM, IPPROTO_TCP);
        if (fd == INVALID_SOCKET) { last = from_wsa(WSAGetLastError(), "socket"); continue; }
        SocketGuard cand(fd);
        u_long one = 1;
        if (ioctlsocket(cand.s, FIONBIO, &one) != 0) {  // 非阻塞模式才能用 select 精确控制 connect 超时
            last = from_wsa(WSAGetLastError(), "ioctlsocket(FIONBIO=1)"); continue;
        }
        int cr = connect(cand.s, cur->ai_addr, static_cast<int>(cur->ai_addrlen));
        int wsa = (cr == SOCKET_ERROR) ? WSAGetLastError() : 0;
        if (cr == SOCKET_ERROR) {
            // 立即失败（如即时拒绝）直接换下一候选；WSAEWOULDBLOCK/WSAEINPROGRESS 表示连接进行中。
            if (wsa != WSAEWOULDBLOCK && wsa != WSAEINPROGRESS) {
                last = from_wsa(wsa, "connect"); continue;
            }
            fd_set wfds; FD_ZERO(&wfds); FD_SET(cand.s, &wfds);
            timeval tv{}; tv.tv_sec = static_cast<long>(timeout_ms / 1000);
            tv.tv_usec = static_cast<long>((timeout_ms % 1000) * 1000);
            int sel = select(0, nullptr, &wfds, nullptr, &tv);  // Windows 忽略 select 首参
            if (sel == 0) { last = make_fail(2, "E_TIMEOUT", "connect select timeout"); continue; }
            if (sel < 0) { last = from_wsa(WSAGetLastError(), "select(connect)"); continue; }
            // select 可写只代表连接尝试结束：被拒/不可达同样可写，必须读 SO_ERROR 判真伪。
            int so_err = 0, olen = sizeof(so_err);
            if (getsockopt(cand.s, SOL_SOCKET, SO_ERROR, reinterpret_cast<char*>(&so_err), &olen) != 0) {
                last = from_wsa(WSAGetLastError(), "getsockopt(SO_ERROR)"); continue;
            }
            if (so_err != 0) { last = from_wsa(so_err, "SO_ERROR(connect)"); continue; }
        }
        // Windows 上 SO_RCVTIMEO/SO_SNDTIMEO 仅对阻塞套接字生效，故先切回 FIONBIO=0。
        u_long zero = 0; DWORD io_ms = static_cast<DWORD>(timeout_ms);
        if (ioctlsocket(cand.s, FIONBIO, &zero) != 0 ||
            setsockopt(cand.s, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&io_ms), sizeof(io_ms)) != 0 ||
            setsockopt(cand.s, SOL_SOCKET, SO_SNDTIMEO, reinterpret_cast<const char*>(&io_ms), sizeof(io_ms)) != 0) {
            last = from_wsa(WSAGetLastError(), "set blocking timeouts"); continue;
        }
        remote_out = format_endpoint(cur->ai_addr, static_cast<socklen_t>(cur->ai_addrlen));
        out = std::move(cand);  // 移动成功后 cand.s 失效，析构不会误关已移交套接字
        return ok();
    }
    return last;
}
// send_all：处理 TCP 短写；返回 0 或 SOCKET_ERROR 均按网络/超时错误返回，不部分成功后假装完成。
Failure send_all(SOCKET s, const uint8_t* data, size_t len) {
    size_t off = 0;
    while (off < len) {
        int chunk = static_cast<int>(std::min<size_t>(len - off, 65536));
        int n = send(s, reinterpret_cast<const char*>(data + off), chunk, 0);
        if (n > 0) { off += static_cast<size_t>(n); continue; }
        if (n == 0) return make_fail(2, "E_NET", "send returned 0");
        return from_wsa(WSAGetLastError(), "send");
    }
    return ok();
}
// recv_exact：按协议字段精确长度循环读满；对端提前关闭（recv=0）归 E_NET(2)，超时由 from_wsa 判 E_TIMEOUT。
Failure recv_exact(SOCKET s, uint8_t* buf, size_t len) {
    size_t got = 0;
    while (got < len) {
        int n = recv(s, reinterpret_cast<char*>(buf + got), static_cast<int>(len - got), 0);
        if (n > 0) { got += static_cast<size_t>(n); continue; }
        if (n == 0) return make_fail(2, "E_NET", "peer closed socket before field complete");
        return from_wsa(WSAGetLastError(), "recv");
    }
    return ok();
}
```

条件：见卡头前提；调用方须已完成 `WSAStartup`；`connect_tcp` 的目标仅限已通过实验室边界校验的代理地址（或直连回退时经再次确认的 `<C2_HOST>`）。
检测/噪声：`getaddrinfo` 对域名 `<SOCKS_HOST>` 会产生本机 DNS 查询（Sysmon 22 DnsQuery，`QueryName`、`QueryResults`）；非阻塞 `connect` + `SO_ERROR` 对目标发起 TCP SYN；连接建立后 `setsockopt` 不产生网络包。直连回退调用本函数时才对 `<C2_HOST>` 解析 DNS 与直连 TCP。

### 8. CONNECT 地址编码、方法协商与 RFC 1929

本段编码 CONNECT 请求（自动按字面量选 `ATYP=0x01`/`0x04`，否则用域名 `ATYP=0x03` 且 1B 长度前缀）、执行 RFC 1929 子协商与方法协商。域名模式只把原始域名字节写入缓冲，不调用 `getaddrinfo`；问候与方法响应的 `VER`、RFC 1929 的 `VER`/`STATUS` 全部显式检查，口令缓冲不进任何日志。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 8/11 段：CONNECT 地址编码、方法协商与 RFC 1929
// build_connect_request：生成 05 01 00 ATYP + ADDR + PORT(2B 大端)；本函数同时供末跳目标与中间跳的下一跳地址复用。
Failure build_connect_request(const std::string& dst_host, uint16_t dst_port,
                              std::vector<uint8_t>& req, uint8_t& atyp_out) {
    req.clear();
    uint8_t hdr[4] = {0x05, 0x01, 0x00, 0x00};  // VER=5, CMD=CONNECT(1), RSV=0
    uint8_t a4[4] = {};
    uint8_t a6[16] = {};
    if (inet_pton(AF_INET, dst_host.c_str(), a4) == 1) {         // IPv4 字面量 -> ATYP 0x01 + 4B
        atyp_out = 0x01; hdr[3] = 0x01;
        req.insert(req.end(), hdr, hdr + 4);
        req.insert(req.end(), a4, a4 + 4);
    } else if (inet_pton(AF_INET6, dst_host.c_str(), a6) == 1) { // IPv6 字面量 -> ATYP 0x04 + 16B
        atyp_out = 0x04; hdr[3] = 0x04;
        req.insert(req.end(), hdr, hdr + 4);
        req.insert(req.end(), a6, a6 + 16);
    } else {                                                    // 域名 -> ATYP 0x03 + 1B 长度 + 域名字节
        if (dst_host.empty() || dst_host.size() > 255)
            return make_fail(1, "E_ARG", "domain length for ATYP 0x03 must be 1..255");
        for (unsigned char c : dst_host)
            if (c > 0x7F || c <= 0x20) return make_fail(1, "E_ARG", "domain must be printable ASCII");
        atyp_out = 0x03; hdr[3] = 0x03;
        req.insert(req.end(), hdr, hdr + 4);
        req.push_back(static_cast<uint8_t>(dst_host.size()));
        req.insert(req.end(), dst_host.begin(), dst_host.end());
    }
    // 端口按网络字节序手工写入高、低字节，等价于 htons(dst_port)。
    req.push_back(static_cast<uint8_t>((dst_port >> 8) & 0xFF));
    req.push_back(static_cast<uint8_t>(dst_port & 0xFF));
    return ok();
}
// rfc1929_auth：发送 01 ULEN USER PLEN PASS 并读 01 STATUS；STATUS!=0 归 E_AUTH(4)，VER!=1 归 E_VERSION(3)。
Failure rfc1929_auth(SOCKET s, const ProxyHop& hop, size_t hop_idx) {
    if (hop.user.empty() || hop.pass.empty() || hop.user.size() > 255 || hop.pass.size() > 255)
        return make_fail(4, "E_AUTH", "method 0x02 selected but local credentials missing or invalid");
    std::vector<uint8_t> req;
    req.reserve(3 + hop.user.size() + hop.pass.size());
    req.push_back(0x01); req.push_back(static_cast<uint8_t>(hop.user.size()));
    req.insert(req.end(), hop.user.begin(), hop.user.end());
    req.push_back(static_cast<uint8_t>(hop.pass.size()));
    req.insert(req.end(), hop.pass.begin(), hop.pass.end());
    // 下面 send_all 的 req 含口令字节，发送完成后只记录状态，不记录 req 内容。
    Failure f = send_all(s, req.data(), req.size());
    if (!is_ok(f)) {
        log_line("ERROR", "socks.auth", f.rc, "RFC 1929 request send failed", &f);
        return f;
    }
    uint8_t resp[2] = {};
    f = recv_exact(s, resp, 2);
    if (!is_ok(f)) {
        log_line("ERROR", "socks.auth", f.rc, "RFC 1929 reply read failed", &f);
        return f;
    }
    if (resp[0] != 0x01) {  // 子协商版本字节必须为 0x01
        f = make_fail(3, "E_VERSION", "RFC 1929 reply VER != 0x01");
        log_line("ERROR", "socks.auth", f.rc, "bad RFC 1929 VER", &f);
        return f;
    }
    if (resp[1] != 0x00) {  // 非 0 STATUS 即认证失败，服务端随后关闭连接，不重试
        f = make_fail(4, "E_AUTH", "RFC 1929 rejected STATUS=" + hex2(resp[1]));
        log_line("WARN", "socks.auth", f.rc, "hop " + std::to_string(hop_idx) + " RFC 1929 failed STATUS=" + hex2(resp[1]), &f, "", 2);
        return f;
    }
    log_line("INFO", "socks.auth", 0, "hop " + std::to_string(hop_idx) + " RFC 1929 accepted STATUS=0x00 (credentials masked)", nullptr, "", 2);
    return ok();
}
// negotiate_method：有凭据时报 {0x00,0x02}，无凭据时报 {0x00}；按 METHOD 分发 0x00/0x02，0xFF 与其他码拒绝。
Failure negotiate_method(SOCKET s, const ProxyHop& hop, size_t hop_idx) {
    std::vector<uint8_t> greet{0x05, 0x00};
    if (!hop.user.empty()) { greet.push_back(0x00); greet.push_back(0x02); }
    else greet.push_back(0x00);
    greet[1] = static_cast<uint8_t>(greet.size() - 2);  // NMETHODS 与实际列表长度保持一致
    Failure f = send_all(s, greet.data(), greet.size());
    if (!is_ok(f)) return f;
    uint8_t resp[2] = {};
    f = recv_exact(s, resp, 2);
    if (!is_ok(f)) {
        log_line("ERROR", "socks.greeting", f.rc, "method selection reply read failed", &f);
        return f;
    }
    std::string htag = "hop " + std::to_string(hop_idx) + " ";
    if (resp[0] != 0x05) {
        f = make_fail(3, "E_VERSION", "method selection VER=" + hex2(resp[0]));
        log_line("ERROR", "socks.greeting", f.rc, htag + "bad greeting VER", &f, "", 2);
        return f;
    }
    if (resp[1] == 0x00) {
        log_line("INFO", "socks.greeting", 0, htag + "method selected: 0x00 (no auth)", nullptr, "", 2);
        return ok();
    }
    if (resp[1] == 0x02) {
        log_line("INFO", "socks.greeting", 0, htag + "method selected: 0x02 (user/pass)", nullptr, "", 2);
        return rfc1929_auth(s, hop, hop_idx);
    }
    // 0xFF 表示无可接受方法；其余未列方法码同样关闭连接，绝不自动退回 0x00。
    f = make_fail(4, "E_AUTH", resp[1] == 0xFF ? "no acceptable method (METHOD=0xFF)"
                                                : "unsupported selected method " + hex2(resp[1]));
    log_line("WARN", "socks.greeting", f.rc, htag + "method selection rejected", &f, "", 2);
    return f;
}
```

条件：见卡头前提；本段收发均使用第 7 段已设 `<SOCKS_TIMEOUT_MS>` 的同一阻塞套接字；`build_connect_request` 的 `dst_host` 已由配置层限定为 ASCII 域名或合法字面量。
检测/噪声：在网络流上产生明文 SOCKS5 首包 `05 02 00 02`（有凭据）或 `05 01 00`（无凭据），RFC 1929 子协商首字节为 `01` 且其后紧跟可打印凭据字节（明文可逆暴露，仅限测试账号）；CONNECT 请求在域名模式下含明文 `05 01 00 03 <len> <domain>`，代理端可完整看见目标域名与端口。

### 9. CONNECT 应答解析、REP 分类与单跳握手

本段按 `VER REP RSV ATYP` 加变长 `BND.ADDR` 与 2B `BND.PORT` 完整读取应答，再按 RFC 1928 对 `REP` 逐值分类并记日志。只有 `REP=0x00` 才把套接字视为已打通隧道并交给下一层；`ATYP` 未知时无法定位后续字节边界，立即报错并让上层关闭整条套接字。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 9/11 段：CONNECT 应答解析、REP 分类与单跳握手
// rep_label：RFC 1928 各 REP 值的稳定短标签，写进 msg 便于检索与代理日志对照。
const char* rep_label(uint8_t rep) {
    switch (rep) {
        case 0x00: return "succeeded";
        case 0x01: return "general_socks_server_failure";
        case 0x02: return "connection_not_allowed_by_ruleset";
        case 0x03: return "network_unreachable";
        case 0x04: return "host_unreachable";
        case 0x05: return "connection_refused";
        case 0x06: return "ttl_expired";
        case 0x07: return "command_not_supported";
        case 0x08: return "address_type_not_supported";
        default: return "unknown_rep";
    }
}
// classify_rep：把 REP 映射到 D02 短码与退出码分类；0x00 返回成功，非 0 返回对应 Failure。
Failure classify_rep(uint8_t rep) {
    switch (rep) {
        case 0x00: return ok();
        case 0x01: return make_fail(2, "E_NET", "REP=0x01 general SOCKS server failure");
        case 0x02: return make_fail(4, "E_PERM", "REP=0x02 connection not allowed by ruleset (proxy policy)");
        case 0x03: return make_fail(2, "E_NET", "REP=0x03 network unreachable");
        case 0x04: return make_fail(2, "E_NET", "REP=0x04 host unreachable");
        case 0x05: return make_fail(2, "E_NET", "REP=0x05 connection refused");
        case 0x06: return make_fail(2, "E_TIMEOUT", "REP=0x06 TTL expired");
        case 0x07: return make_fail(3, "E_TYPE", "REP=0x07 command not supported by proxy");
        case 0x08: return make_fail(3, "E_TYPE", "REP=0x08 address type not supported by proxy");
        default: return make_fail(3, "E_VERIFY", "unknown REP value " + hex2(rep));
    }
}
// read_connect_reply：读 4B 头 + 变长 BND.ADDR + 2B BND.PORT；必须先完整消费应答字节再判 REP，防止流错位。
Failure read_connect_reply(SOCKET s, uint8_t& rep_out, uint8_t& atyp_out,
                           std::string& bnd_out, size_t& wire_bytes) {
    uint8_t hdr[4] = {};
    Failure f = recv_exact(s, hdr, 4);
    if (!is_ok(f)) return f;
    if (hdr[0] != 0x05) return make_fail(3, "E_VERSION", "CONNECT reply VER=" + hex2(hdr[0]));
    if (hdr[2] != 0x00) return make_fail(3, "E_VERIFY", "CONNECT reply RSV != 0x00 (reserved byte must be zero)");
    rep_out = hdr[1]; atyp_out = hdr[3];
    std::vector<uint8_t> addr;
    size_t extra_len_byte = 0;
    if (atyp_out == 0x01) { addr.resize(4); f = recv_exact(s, addr.data(), 4); }         // IPv4 绑定地址 4B
    else if (atyp_out == 0x04) { addr.resize(16); f = recv_exact(s, addr.data(), 16); }  // IPv6 绑定地址 16B
    else if (atyp_out == 0x03) {                                                        // 域名：1B 长度 + N 字节
        uint8_t n = 0;
        f = recv_exact(s, &n, 1);
        if (!is_ok(f)) return f;
        if (n == 0) return make_fail(3, "E_VERIFY", "CONNECT reply domain BND.ADDR has zero length");
        extra_len_byte = 1; addr.resize(n); f = recv_exact(s, addr.data(), n);
    } else {
        // ATYP 未知时无法确定 BND.ADDR 长度，不能继续读 BND.PORT 或在残留字节上跑上层协议。
        return make_fail(3, "E_TYPE", "CONNECT reply unsupported ATYP=" + hex2(atyp_out));
    }
    if (!is_ok(f)) return f;
    uint8_t pb[2] = {};
    f = recv_exact(s, pb, 2);  // BND.PORT 固定 2 字节大端
    if (!is_ok(f)) return f;
    wire_bytes = 4 + extra_len_byte + addr.size() + 2;
    uint16_t bport = static_cast<uint16_t>((static_cast<uint16_t>(pb[0]) << 8) | pb[1]);
    char ipbuf[INET6_ADDRSTRLEN] = {};
    if (atyp_out == 0x01 && inet_ntop(AF_INET, addr.data(), ipbuf, sizeof(ipbuf)) != nullptr)
        bnd_out = std::string(ipbuf) + ":" + std::to_string(bport);
    else if (atyp_out == 0x04 && inet_ntop(AF_INET6, addr.data(), ipbuf, sizeof(ipbuf)) != nullptr)
        bnd_out = "[" + std::string(ipbuf) + "]:" + std::to_string(bport);
    else
        bnd_out = std::string(addr.begin(), addr.end()) + ":" + std::to_string(bport);
    return ok();
}
// open_socks_hop：在已通到第 i 跳的套接字上做方法协商/认证，并向其请求 CONNECT 到 (dst_host,dst_port)。
Failure open_socks_hop(SOCKET s, const ProxyHop& hop, const std::string& dst_host,
                       uint16_t dst_port, size_t hop_idx) {
    Failure f = negotiate_method(s, hop, hop_idx);
    if (!is_ok(f)) return f;  // 认证失败(method 0x02 凭据被拒)或 0xFF 直接终止该跳
    std::vector<uint8_t> req; uint8_t atyp = 0;
    f = build_connect_request(dst_host, dst_port, req, atyp);
    if (!is_ok(f)) return f;
    long long t0 = now_ms();
    f = send_all(s, req.data(), req.size());
    if (!is_ok(f)) {
        log_line("ERROR", "socks.connect", f.rc, "hop " + std::to_string(hop_idx) + " CONNECT send failed", &f);
        return f;
    }
    uint8_t rep = 0, r_atyp = 0; std::string bnd; size_t wire_bytes = 0;
    f = read_connect_reply(s, rep, r_atyp, bnd, wire_bytes);
    if (!is_ok(f)) {
        log_line("ERROR", "socks.connect", f.rc, "hop " + std::to_string(hop_idx) + " reply parse failed", &f, "", -1, now_ms() - t0);
        return f;
    }
    Failure cf = classify_rep(rep);
    std::string msg = "hop " + std::to_string(hop_idx) + " CONNECT " +
                      (is_ok(cf) ? "ok " : "failed ") + "REP=" + hex2(rep) + " " + rep_label(rep) +
                      " ATYP=" + hex2(atyp) + " BND=" + bnd;
    log_line(is_ok(cf) ? "INFO" : "WARN", "socks.connect", cf.rc, msg,
             is_ok(cf) ? nullptr : &cf, "", static_cast<long long>(wire_bytes), now_ms() - t0);
    return cf;
}
```

条件：见卡头前提；`open_socks_hop` 的 `dst_host` 在中间跳是下一跳代理主机（已验证为实验室主机），在末跳是 `<C2_HOST>`；`BND.ADDR` 若是域名仅作日志字符串输出并做 JSON 转义，绝不把 `BND.ADDR` 当作后续连接目标重连（SOCKS 出站必须沿用原 socket）。
检测/噪声：每次 CONNECT 在代理与目标之间引发一次真实 TCP 出站连接（若 ATYP=0x03 域名，由**代理所在主机**发起 DNS 查询，不是客户端本机）；`REP` 非 0 时代理随后关闭与客户端的连接，客户端随即 `closesocket`；`BND=0.0.0.0:0` 等回显属于代理实现细节，不作成功判据（成功只看 `REP=0x00`）。

### 10. 多跳嵌套编排、隧道 HTTP/1.1 与用法文本

本段实现 `establish_tunnel`：只对第一跳做 TCP `connect`，随后在逐跳已打通的同一套接字上依次与当前跳代理握手、CONNECT 到下一跳（末跳 CONNECT 到 `<C2_HOST>:<C2_PORT>`），实现多跳 SOCKS 出站嵌套。`run_http11_on_socket` 在打通的原 socket 上发最小 HTTP/1.1 请求并只读到头区结束，证明承载链路可用。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 10/11 段：多跳嵌套编排、隧道 HTTP/1.1 与用法文本
// establish_tunnel：TCP 连 chain[0]，然后第 i 跳把 CONNECT 目标设为 chain[i+1]（末跳设为 C2），全程不新建 TCP socket。
Failure establish_tunnel(const Config& cfg, SocketGuard& out) {
    SocketGuard sock; std::string p1_remote;
    long long t0 = now_ms();
    Failure f = connect_tcp(cfg.chain[0].host, cfg.chain[0].port, cfg.timeout_ms, sock, p1_remote);
    if (!is_ok(f)) {
        log_line("ERROR", "proxy.tcp", f.rc, "TCP connect to first SOCKS proxy failed", &f, "", -1, now_ms() - t0);
        return f;
    }
    log_line("INFO", "proxy.tcp", 0, "TCP connected to first SOCKS proxy", nullptr, p1_remote, -1, now_ms() - t0);
    for (size_t i = 0; i < cfg.chain.size(); ++i) {
        // 多跳关键：第 i 跳内嵌的 SOCKS CONNECT 目标是下一跳代理地址，而不是最终 C2 地址。
        bool has_next_hop = (i + 1 < cfg.chain.size());
        const std::string& dhost = has_next_hop ? cfg.chain[i + 1].host : cfg.c2_host;
        uint16_t dport = has_next_hop ? cfg.chain[i + 1].port : cfg.c2_port;
        f = open_socks_hop(sock.s, cfg.chain[i], dhost, dport, i);
        if (!is_ok(f)) {
            // 任一跳失败：整条套接字作废，由 sock 析构 closesocket；不把脏缓冲交给后续跳或 HTTP。
            log_line("WARN", "tunnel.hop_failed", f.rc,
                     "multi-hop chain aborted at hop " + std::to_string(i) + "/" + std::to_string(cfg.chain.size()), &f);
            return f;
        }
    }
    out = std::move(sock);  // 所有跳均成功：移交已端到端打通的原 socket 所有权
    return ok();
}
// run_http11_on_socket：在隧道原 socket 上发 Connection: close 的最小 GET，读到 \r\n\r\n 后解析 3 位状态码。
// 状态码非 200（如 404/401）同样证明隧道可承载 HTTP，记 INFO 并返回成功；解析畸形或超时返回失败。
Failure run_http11_on_socket(SOCKET s, const Config& cfg) {
    std::string hhost = (cfg.c2_host.find(':') != std::string::npos) ? ("[" + cfg.c2_host + "]") : cfg.c2_host;
    if (cfg.c2_port != 80) hhost += ":" + std::to_string(cfg.c2_port);  // RFC 9112 §3.2 非默认端口带端口号
    std::string req = "GET " + cfg.http_path + " HTTP/1.1\r\nHost: " + hhost +
                      "\r\nUser-Agent: CSKF-Lab-SOCKS5/1.0\r\nAccept: */*\r\nConnection: close\r\n\r\n";
    Failure f = send_all(s, reinterpret_cast<const uint8_t*>(req.data()), req.size());
    if (!is_ok(f)) {
        log_line("ERROR", "tunnel.http_sent", f.rc, "HTTP GET over tunnel send failed", &f);
        return f;
    }
    log_line("INFO", "tunnel.http_sent", 0, "HTTP/1.1 GET sent on tunneled socket", nullptr, "", static_cast<long long>(req.size()));
    std::string buf; char tmp[4096];
    while (buf.find("\r\n\r\n") == std::string::npos) {
        if (buf.size() >= kMaxHttpHeadBytes) {
            f = make_fail(3, "E_FRAME", "HTTP header block over tunnel exceeds 64 KiB");
            log_line("ERROR", "tunnel.http_reply", f.rc, "HTTP header cap exceeded", &f);
            return f;
        }
        if (InterlockedCompareExchange(&g_stop, 0, 0) != 0)
            return make_fail(2, "E_NET", "HTTP read stopped by console signal");
        int n = recv(s, tmp, sizeof(tmp), 0);
        if (n < 0) {
            f = from_wsa(WSAGetLastError(), "recv(HTTP over tunnel)");
            log_line("ERROR", "tunnel.http_reply", f.rc, "HTTP header recv failed", &f);
            return f;
        }
        if (n == 0) break;  // 对端关闭连接后按已收到缓冲尝试解析（可能是截断的响应）
        buf.append(tmp, static_cast<size_t>(n));
    }
    // 状态行格式：HTTP/1.x<空格>NNN...；索引 7 为小版本数字、8 为空格、9–11 为 3 位状态码。
    size_t eol = buf.find("\r\n");
    if (eol == std::string::npos || eol < 12 || buf.compare(0, 7, "HTTP/1.") != 0 ||
        buf[7] < '0' || buf[7] > '9' || buf[8] != ' ' ||
        buf[9] < '0' || buf[9] > '9' || buf[10] < '0' || buf[10] > '9' || buf[11] < '0' || buf[11] > '9') {
        f = make_fail(3, "E_FRAME", "malformed or truncated HTTP status line over tunnel");
        log_line("ERROR", "tunnel.http_reply", f.rc, "HTTP status line parse failed", &f, "", static_cast<long long>(buf.size()));
        return f;
    }
    int status = (buf[9] - '0') * 100 + (buf[10] - '0') * 10 + (buf[11] - '0');
    log_line("INFO", "tunnel.http_reply", 0,
             "HTTP status=" + std::to_string(status) + " header_bytes=" + std::to_string(eol + 2) +
             " (status line only parsed; close after headers)", nullptr, "", static_cast<long long>(buf.size()));
    return ok();
}
// usage：打印命令行选项与凭据注入边界，不含任何真实值。
void usage() {
    std::printf(
        "SOCKS5 CONNECT client (R-C2X-73, isolated lab only)\n"
        "  --socks-host <h> --socks-port <p> --c2-host <h> --c2-port <p>\n"
        "  --socks-timeout-ms <ms> --log-level <DEBUG|INFO|WARN|ERROR> --http-path </p>\n"
        "  --after <http|none>          post-CONNECT action (default http)\n"
        "  --next-proxy <host:port>     extra hops near-to-far (repeatable, max 3)\n"
        "  --lab-direct-fallback        allow direct connect on rc=2 SOCKS failure only\n"
        "  --config <file>              JSON path (CLI > CSKF_* env > JSON > default macro)\n"
        "  --selftest                   offline packet build check; no socket/DNS\n"
        "  --help                       this text\n"
        "Credentials: set CSKF_SOCKS_USER / CSKF_SOCKS_PASS in env (no CLI option).\n"
        "Next-hop credentials (optional): CSKF_NEXT_PROXY_USER / CSKF_NEXT_PROXY_PASS.\n");
}
```

条件：见卡头前提；`establish_tunnel` 在任一失败路径返回前由局部 `SocketGuard` 关闭套接字；`run_http11_on_socket` 不读响应体，依赖服务端对未完成体读取的处理仅体现为代理/服务端日志中的提前关闭，属本卡预期简化。
检测/噪声：多跳模式下本机 Sysmon 3 仍只出现一次到第一跳 P1 的连接，P1→P2、P2→C2 的出站连接记录在对应代理主机上；隧道内 HTTP 若被中间观测点在代理出口侧采集，可见 `GET` 请求行（路径取 `http_path`，默认 `/`）与固定 UA `CSKF-Lab-SOCKS5/1.0`（本机到代理之间 HTTP 头被包在 TCP 流内，对明文路径抓包者可见，代理日志本身不解析 SOCKS 内层 HTTP）。

### 11. 自检、直连回退、主流程编排与程序入口

本段实现 `--selftest`（只拼装打印非凭据报文与 RFC 1929 长度）、`run`（配置加载 → 自检分支或 Winsock 初始化 → 代理隧道建立 → 仅在显式开关下且失败 `rc==2` 时直连回退一次 → 原 socket HTTP 动作 → 关闭清理）与 `main` 异常兜底。认证失败（`E_AUTH`/`E_PERM`，rc=4）与协议校验错误（rc=3）不回退直连。

```cpp
// SOCKS5_CONNECT客户端.cpp 第 11/11 段：自检、直连回退、主流程编排与程序入口
// run_selftest：打印问候包十六进制、RFC 1929 长度、CONNECT 请求十六进制与链路摘要；不建 socket、不查 DNS。
Failure run_selftest(const Config& cfg) {
    std::vector<uint8_t> greet{0x05, 0x00};
    if (!cfg.chain[0].user.empty()) { greet.push_back(0x00); greet.push_back(0x02); }
    else greet.push_back(0x00);
    greet[1] = static_cast<uint8_t>(greet.size() - 2);
    std::vector<uint8_t> creq; uint8_t atyp = 0;
    Failure f = build_connect_request(cfg.c2_host, cfg.c2_port, creq, atyp);
    if (!is_ok(f)) return f;
    // RFC 1929 只打印总长公式值（3+ulen+plen），绝不打印 req 内容。
    size_t auth_bytes = cfg.chain[0].user.empty() ? 0 : 3 + cfg.chain[0].user.size() + cfg.chain[0].pass.size();
    const char* atyp_desc = (atyp == 0x01) ? "IPv4 4B" : (atyp == 0x04) ? "IPv6 16B" : "domain: 1B len + raw domain bytes, proxy resolves (no local DNS)";
    std::printf("selftest R-C2X-73: no socket created, no DNS query, no network traffic\n");
    std::printf("greeting_hex: %s\n", to_hex(greet).c_str());
    std::printf("rfc1929_packet_bytes_if_0x02: %zu (credential bytes omitted)\n", auth_bytes);
    std::printf("connect_atyp: %s (%s)\n", hex2(atyp).c_str(), atyp_desc);
    std::printf("connect_request_hex: %s\n", to_hex(creq).c_str());
    std::printf("chain_hops: %zu first_proxy: %s:%u target: %s:%u timeout_ms=%u lab_direct_fallback=%d no_network=1\n",
                cfg.chain.size(), cfg.chain[0].host.c_str(), static_cast<unsigned>(cfg.chain[0].port),
                cfg.c2_host.c_str(), static_cast<unsigned>(cfg.c2_port), cfg.timeout_ms,
                cfg.lab_direct_fallback ? 1 : 0);
    log_line("INFO", "selftest", 0, "offline packet build selftest passed; no socket/DNS", nullptr, "", static_cast<long long>(creq.size()));
    return ok();
}
// run：编排 CLI、配置、自检、隧道或显式回退与 HTTP 动作；返回 D02 退出码 0–4。
int run(int argc, char** argv) {
    Options opt;
    Failure f = parse_cli(argc, argv, opt);
    if (!is_ok(f)) { log_line("ERROR", "fatal", f.rc, "command line rejected", &f); return f.rc; }
    if (opt.help) { usage(); return 0; }
    // 自检路径不调用 WSAStartup、不创建套接字；load_config 内 inet_pton 只是 ws2_32 字符串转换。
    WsaGuard wsa;
    if (!opt.selftest) {
        WSADATA wd{}; int rc = WSAStartup(MAKEWORD(2, 2), &wd);
        if (rc != 0 || LOBYTE(wd.wVersion) != 2) {
            f = make_fail(2, "E_NET", "WSAStartup(2.2) failed");
            log_line("ERROR", "fatal", f.rc, "Winsock init failed", &f); return f.rc;
        }
        wsa.started = true; SetConsoleCtrlHandler(console_ctrl_handler, TRUE);
    }
    Config cfg;
    f = load_config(opt, cfg);
    if (!is_ok(f)) { log_line("ERROR", "fatal", f.rc, "config load/validation failed", &f); return f.rc; }
    if (opt.selftest) {
        f = run_selftest(cfg);
        return is_ok(f) ? 0 : f.rc;
    }
    SocketGuard tunnel;
    f = establish_tunnel(cfg, tunnel);
    bool via_direct = false;
    if (!is_ok(f)) {
        // 回退边界：只有 --lab-direct-fallback 显式开启且失败属于 rc=2 网络/超时类才允许直连一次；
        // 认证失败(4)与协议/REP 类型校验失败(3)绝不回退，防止绕过代理认证与访问策略。
        if (!cfg.lab_direct_fallback || f.rc != 2) {
            log_line("ERROR", "fatal", f.rc, "SOCKS tunnel failed (no permitted direct fallback)", &f);
            return f.rc;
        }
        log_line("WARN", "tunnel.direct_fallback", f.rc,
                 "lab-only direct fallback after SOCKS rc=2 failure; connecting target directly", &f);
        std::string dremote;
        f = connect_tcp(cfg.c2_host, cfg.c2_port, cfg.timeout_ms, tunnel, dremote);  // 此处才对 <C2_HOST> 本地解析
        if (!is_ok(f)) { log_line("ERROR", "fatal", f.rc, "direct fallback connect failed", &f, dremote); return f.rc; }
        log_line("WARN", "tunnel.direct_dns", 0,
                 "direct fallback used local getaddrinfo for c2_host; local DNS query (Sysmon 22) is expected", nullptr, dremote);
        via_direct = true;
    }
    // 隧道（或回退直连）已打通；HTTP 动作失败属上层承载阶段，不再二次触发直连回退。
    if (cfg.after_http) {
        f = run_http11_on_socket(tunnel.s, cfg);
        if (!is_ok(f)) { log_line("ERROR", "fatal", f.rc, "HTTP action over established stream failed", &f); return f.rc; }
    } else {
        // --after none：只验证 SOCKS5 握手与 CONNECT 打通，不发 HTTP 探测，直接走下方统一关闭与 tunnel.done。
    }
    // 离开作用域时 SocketGuard 先 closesocket，随后 WsaGuard 执行 WSACleanup。
    log_line("INFO", "tunnel.done", 0, std::string("session complete; socket closed (mode=") + (via_direct ? "direct_fallback" : "socks5") + ")");
    return 0;
}
}  // namespace

// main：程序入口；捕获标准异常与未知异常统一归 E_INTERNAL(2)，不把异常文本中的潜在环境信息写入日志。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception&) {
        log_line("ERROR", "fatal", 2, "unexpected standard exception");
        return 2;
    } catch (...) {
        log_line("ERROR", "fatal", 2, "unexpected unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`run` 正常结束时 `tunnel` 先于 `wsa` 析构（声明顺序在后先析构），确保先 `closesocket` 再 `WSACleanup`；`--selftest` 全程无网络 I/O。
检测/噪声：正常 SOCKS 模式结束前只出现到第一跳的 Sysmon 3 连接与断开；开启 `--lab-direct-fallback` 且触发回退时额外出现本机到 `<C2_HOST>` 的 DNS 查询（Sysmon 22，若目标是域名）与到 `<C2_HOST>:<C2_PORT>` 的 Sysmon 3 连接，并伴随程序自产 `tunnel.direct_fallback`/`tunnel.direct_dns` WARN 日志。

## 预期行为与失败分支

正常单跳成功链路（配置 `c2_host="c2.lab.test"`、凭据经环境注入）依次是：

1. `config.loaded` → TCP 连 `127.0.0.1:1080`（`select` ≤`<SOCKS_TIMEOUT_MS>`，`SO_ERROR==0`）→ `proxy.tcp`（`remote_addr` 为代理 `IP:端口`）。
2. 发 `05 02 00 02` → 收 `05 02`（`socks.greeting`）→ 发 `01 ULEN <user> PLEN <pass>` → 收 `01 00`（`socks.auth`）。
3. 发 CONNECT `05 01 00 03 0B 63 32 2E 6C 61 62 2E 74 65 73 74 1F 90`（域名 `c2.lab.test` 长 11=`0B`，后接 11 个 ASCII 字节，端口 `8080=0x1F90`）→ 收 `05 00 00 ATYP ...`（`REP=0x00`，`socks.connect` 记 `ok REP=0x00`）。
4. 在同一条 `SOCKET` 上发 `GET / HTTP/1.1`（Host 为 `<C2_HOST>:<C2_PORT>`，`Connection: close`）→ 读头区至 `\r\n\r\n` → `tunnel.http_reply` → `tunnel.done` → `closesocket` → `WSACleanup` → 退出 0。若代理只接受无认证而返回 `05 00`，则跳过第 2 步子协商直接进第 3 步。

多跳 `P1=127.0.0.1:1080`、`--next-proxy 127.0.0.1:1081`：客户端 TCP 只连 `1080`；在第一跳握手后对 `127.0.0.1:1081` 发 CONNECT（目标地址用 `0x01` IPv4 编码）→ 隧道打通到 P2 后，在这条 socket 上**重新发一套 SOCKS5 问候/认证/CONNECT**，此时目标为 `<C2_HOST>:<C2_PORT>` → 成功后跑 HTTP。P1 日志只看到目标 `127.0.0.1:1081`，P2 日志才看到目标 `<C2_HOST>:<C2_PORT>`。

| 场景 | 程序行为 | 退出码 | 短码 / 主要日志事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网 | 0 | `E_OK` |
| `--selftest` | 合并并校验配置，输出问候/CONNECT 十六进制与 RFC 1929 长度，不调用 `WSAStartup` | 0（配置非法按对应错误码） | `E_OK`（`selftest`） |
| 默认配置文件缺失 / 显式 `--config` 不存在 | 前者跳过文件层继续合并；后者立即失败 | 0 或非零取决于其余配置 / 1 | `E_OK`（`config.missing`）/ `E_ARG` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 拒绝配置，不建连 | 3 | `E_JSON`（`fatal`） |
| 字段 JSON 类型不符、数字含非十进制字符 | 拒绝合并，不建连 | 3 | `E_VERIFY`（`fatal`） |
| 主机非回环/私网/`.test`、端口或超时越界、凭据半对或超长、`--next-proxy` 超 3 个 | 拒绝配置，不建连 | 1 | `E_ARG`（`fatal`） |
| 配置文件读取被拒 | 拒绝读取，不建连 | 4 | `E_PERM`（`fatal`） |
| 代理 TCP 不可达、连接被拒或 `<SOCKS_TIMEOUT_MS>` 超时 | 关闭候选套接字；未开回退直接失败；显式 `--lab-direct-fallback` 时直连一次 | 2（未回退或回退也失败） | `E_NET`/`E_TIMEOUT`（`proxy.tcp`，回退时另有 `tunnel.direct_fallback` WARN） |
| 问候 `VER!=5` 或应答 `VER!=5`、`RSV!=0` | 关闭套接字，视为协议校验失败，不回退 | 3 | `E_VERSION`/`E_VERIFY`（`socks.greeting`/`socks.connect`） |
| 方法响应 `0xFF` 或未支持方法码、选 `0x02` 但无凭据 | 关闭套接字，不重试、不降方法、不回退 | 4 | `E_AUTH`（`socks.greeting`/`socks.auth`） |
| RFC 1929 `VER!=0x01` / `STATUS!=0x00` | 前者 `E_VERSION`(3)，后者 `E_AUTH`(4)；均关闭连接、不回退 | 3 / 4 | `socks.auth`（`err` 含状态码，无凭据值） |
| `REP=0x01` 通用失败、`0x03` 网络不可达、`0x04` 主机不可达、`0x05` 连接拒绝、`0x06` TTL 过期 | 完整读完 `BND.ADDR/PORT` 后分别记 `msg`；属 `rc=2`，若显式开 `--lab-direct-fallback` 则关闭代理 socket 后直连一次，否则退出 | 2（未回退） | `E_NET`（`0x06` 为 `E_TIMEOUT`），`socks.connect` 中分别标 `general_socks_server_failure`/`network_unreachable`/`host_unreachable`/`connection_refused`/`ttl_expired` |
| `REP=0x02` 规则集拒绝 | 记独立 `ruleset` 标签并关闭连接；按策略拒绝处理，**不回退直连** | 4 | `E_PERM`（`socks.connect`） |
| `REP=0x07` 命令不支持 / `0x08` 地址类型不支持 / 其他未定义 `REP` | 记独立标签并关闭连接；协议能力/未定义错误不回退 | 3 | `E_TYPE`（`0x07/0x08`）或 `E_VERIFY`（其他） |
| 应答 `ATYP` 非 `0x01/0x03/0x04` | 无法确定 `BND.ADDR` 边界，立即关闭套接字，绝不在残留字节上发 HTTP | 3 | `E_TYPE`（`socks.connect`） |
| 握手或 `recv_exact` 中途对端关闭、半包超时 | 丢弃该连接，`closesocket`；对端关闭/重置归 `E_NET`，超时归 `E_TIMEOUT`；按 `rc=2` 规则决定是否回退 | 2（未回退） | `E_NET`/`E_TIMEOUT`（对应阶段事件与 `tunnel.hop_failed`） |
| 多跳第 2/3 跳握手或 CONNECT 失败 | 整条外层 socket 关闭；不回退单跳继续用残缺链路；仅整体失败满足 `rc=2` 且开显式回退时才整体直连 | 原 `f.rc`（未回退） | 失败跳 `socks.*` + `tunnel.hop_failed` |
| 隧道内 HTTP 收到合法状态行（含 `404`/`500` 等非 200） | 证明承载成功，记录状态码后关闭 socket | 0 | `E_OK`（`tunnel.http_reply`、`tunnel.done`） |
| 隧道内 HTTP 状态行畸形/截断或头区超 64 KiB、或收发超时 | 属打通后的上层错误，不再回退直连，关闭 socket 退出 | 3 或 2 | `E_FRAME`（3）/`E_NET`/`E_TIMEOUT`（2） |
| 直连回退已触发且对 `<C2_HOST>` 本地 DNS 解析失败 | 已记 `tunnel.direct_fallback`，随后 `getaddrinfo` 失败返回 `connect_tcp` 的网络失败，不记 `tunnel.direct_dns`（该日志只在直连成功后出现） | 2 | `E_NET`（`fatal`） |
| Ctrl+C / Ctrl+Break | 置停止标志，阻塞 recv 仍受 `<SOCKS_TIMEOUT_MS>` 上界约束，随后关闭套接字退出 | 2（中途被停） | `E_NET`（`stopped by console signal`） |

与 D03/D04 的差异说明：本卡隧道内发送的是明文 HTTP/1.1 自检 `GET`，只解析状态行与头区结束位置，不封装 [协议与帧格式约定](../协议与帧格式约定.md)（D03）的 JSON 信封，也不直接实现 [server/API契约.md](../server/API契约.md)（D04）的 `/register`、`Bearer` 鉴权与 HTTPS；需要按 D03/D04 通信时，在 `establish_tunnel` 返回的原 `SOCKET` 上接管上层帧协议或 TLS 即可。占位符方面，清单行的 5 个 SOCKS 专用占位符尚未登记在 D02 第 2.6 节（D02 已有 `<PROXY_URL>`，本卡按清单行拆分为 `socks_host`/`socks_port`），写卡时回填登记。证据状态为 `文档核对`：代码经静态逐段核对，未运行 `cl` 编译、未与具体 SOCKS5 服务端联调。

## 对应检测观测

以下观测点按清单行、RFC 1928/1929 与库内检测资料静态整理；未在实机抓包或加载规则验证，具体规则名与阈值**写卡时回填**。

- **SOCKS5 握手首包与方法协商字节（网络包/流层）**：客户端到代理的首个 TCP 载荷首字节为 `0x05`，第 2 字节为 `NMETHODS`（`0x01` 或 `0x02`），随后方法列表 `00`（仅无认证）或 `00 02`（无认证 + 用户名口令），常见首包十六进制为 `05 01 00` 或 `05 02 00 02`；代理选方法应答固定 2 字节 `05 00` 或 `05 02`（无可接受方法为 `05 FF`）。首包特征明确，但 `05` 只是常见协议首字节且**单次 TCP 首包可能分段或合并**，检测应基于 TCP 流重组后前 3–4 字节判读，不宜只匹配第一个网络包。`05 FF` 后紧跟连接断开代表代理拒绝客户端声明的方法集。
- **RFC 1929 与 `ATYP=0x03` 域名特征**：选 `0x02` 后客户端发 `01 ULEN <用户名明文> PLEN <口令明文>`，代理回 `01 00`（成功）或 `01 <非0>`（失败）；RFC 1929 凭据未加密，部署在非隔离网络会被直接读走，防守侧可在代理侧审计异常账号或高频 `STATUS!=0` 序列。CONNECT 请求头 4 字节固定 `05 01 00 ATYP`：域名模式为 `05 01 00 03 <域名长度>`，其后紧跟 ASCII 域名与 2B 端口，Suricata/Wireshark 方向可用 TCP 流偏移 `0–3` 匹配 `|05 01 00 03|`（方向性思路，非已测规则；HTTP CONNECT 明文头则是 ASCII `CONNECT `，两者不要混淆）。IPv4 模式为 `05 01 00 01`、IPv6 模式为 `05 01 00 04`。CONNECT 应答第 2 字节即 `REP`，`05 05 ...` 即 `connection refused`，`05 02 ...` 即规则拒绝；一条规则可同时覆盖 `05 ?? 00 0x` 头部并抽取 REP 分布。
- **代理连接日志与 CONNECT 目标**：自建 SOCKS5 服务日志可记录客户端源 IP/端口、协商方法（`0x00`/`0x02`/`0xFF`）、RFC 1929 认证成败与用户名（不记口令）、CONNECT 的 `ATYP`、目标域名/IP 与端口、`REP` 码与 `BND.ADDR:BND.PORT`、会话时长与上下行字节数。单跳时目标直接是 `<C2_HOST>:<C2_PORT>`；多跳时第一跳代理日志里的目标只是第二跳代理地址（跳板链外观），最后一跳代理才记录 `<C2_HOST>`。`0xFF`、`STATUS!=0`、`REP=0x02` 短时密集出现或来自非浏览器/非管理员工具的进程访问代理，比单看 `0x05` 首字节更有区分度（合规运维 `ssh -D`、包管理器、企业软件也会用 SOCKS5）。
- **Sysmon 3（NetworkConnect）与 Sysmon 22（DnsQuery）**：Sysmon 3 默认关闭，需在靶场配置按目的端口/映像开启。经 SOCKS5 代理时，客户端进程 Sysmon 3 的 `DestinationIp`/`DestinationPort` 指向 `<SOCKS_HOST>:<SOCKS_PORT>`（如 `127.0.0.1:1080`），而不是 `<C2_HOST>:<C2_PORT>`；关键字段为 `Image`、`ProcessGuid`、`ProcessId`、`Protocol`（`tcp`）、`SourceIp`、`SourcePort`、`Initiated`、`StartTime`。在 `ATYP=0x03` 域名模式下，`<C2_HOST>` 不在本机做 DNS 查询，因此**客户端进程不会因本卡代码产生 `<C2_HOST>` 的 Sysmon 22 查询记录**（若 `<SOCKS_HOST>` 本身写成域名，本机仍会为解析代理地址产生该代理域名的 Sysmon 22）；而在 `--lab-direct-fallback` 回退直连时，若 `<C2_HOST>` 为域名会同时出现 `<C2_HOST>` 的 Sysmon 22 与直达 `<C2_HOST>:<C2_PORT>` 的 Sysmon 3，形成清晰的代理失效旁路对照。「本机无目标 DNS 记录 + 本机连接只到代理端口 + 代理侧日志出现目标域名/CONNECT」三者关联，是识别代理出站的强证据链。辅助事件：Sysmon 1（`ProcessCreate`：`Image`、`ParentImage`、`Hashes`；凭据走环境变量故不在 `CommandLine`）、Sysmon 7（`ImageLoad` 加载 `ws2_32.dll`，属常见噪声，不能单独作规则）。字段口径见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **隧道内 HTTP/TLS 与代理出口观测**：目标 HTTP 服务看到的源 IP 是**代理出口地址**而非客户端真实 IP，访问日志中的 `Host` 与请求路径仍是 `<C2_HOST>`/`http_path`；在代理出口到目标之间抓包或看 Zeek `http.log`，可看到内层 `GET`、固定 UA `CSKF-Lab-SOCKS5/1.0` 与 HTTP 状态码（若隧道内跑 TLS，则这一段可见 TLS ClientHello、`server_name`/SNI、JA3/JA4 与证书）。在客户端本机侧抓包则只能看到到代理的 TCP 流：数十字节 SOCKS5 握手明文后紧跟隧道承载的数据（若内层是 TLS 则立刻变为 TLS ClientHello 密文流外观）；`conn.log` 里表现为客户端只与代理建长连接、字节量在多轮隧道复用时持续增长（本卡每次运行只建一条隧道并在 HTTP 头读完后关闭，表现为短连接 + 两次小包握手往返）。Zeek 默认 `socks` 解析脚本/日志（若部署启用）或自定义脚本可记录方法协商与目标地址字段，字段名以本机 Zeek 版本为准。
- **ATT&CK 与库内检测映射回填**：主编号回填为 **T1090（Proxy，命令与控制）**，<https://attack.mitre.org/techniques/T1090/>；当使用 `--next-proxy` 多跳串联多层代理时对应子技术 **T1090.003（Proxy: Multi-Hop Proxy）**，<https://attack.mitre.org/techniques/T1090/003/>。隧道内承载 HTTP 时可并列参考 T1071.001，但本通道本身的代理中转语义以 T1090 为主。库内衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层次、§2.2 HTTP、§2.3 TLS 指纹与 §2.5 代理/重定向关联思路；该文件当前未单列 SOCKS5 二进制握手条目，可作为本卡回填目标）、[curl 检测映射](../../../../Web安全/HTTP协议/curl请求解析与传输认证边界/检测映射.md)（§4「C6 代理、CONNECT 与 SOCKS 隧道边界链」与 §5「代理字段：SOCKS5 方法与认证结果」，与本卡观测字段直接对应）、[代理与出口检查](../../../协议命令卡/代理出口检查.md)（`socks5` 与 `socks5h` 的本地/远端解析差别及首字节 `0x05` 观测）、[隧道与转发](../../../协议命令卡/隧道与转发.md)（`ssh -D` 本地 SOCKS5 与隧道检测）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（靶场停用与审计边界）。本卡专属的成品 Sigma/Suricata 规则文件名、规则 ID 与统计阈值：**写卡时回填**（当前未编造）。

## 清理与回滚

- **停止程序与句柄回收**：单次运行正常结束即自动 `closesocket` 并 `WSACleanup`；若进程卡在阻塞 `recv`，最长 `<SOCKS_TIMEOUT_MS>`（上限 60000 ms）后超时返回并清理，也可在前台按 Ctrl+C，或在确认 PID 属于本次自建进程后用 `taskkill /PID 实际进程PID /F` 结束。复验 `tasklist | findstr SOCKS5_CONNECT` 无残留（核对路径与 PID，不误杀其他同名进程）。
- **删除编译产物、配置与日志副本**：删除 `SOCKS5_CONNECT客户端.exe`、`SOCKS5_CONNECT客户端.obj`、临时 `cskf.json`（特别是曾把测试口令写进 JSON 的文件）以及重定向的 `.jsonl` 日志与抓包文件；抓包若含 RFC 1929 测试口令，先脱敏或仅保留在靶场临时盘并随实验删除，不提交版本库。
- **清除测试凭据与环境变量**：在测试 shell 中清除（PowerShell：`Remove-Item Env:CSKF_SOCKS_USER,Env:CSKF_SOCKS_PASS,Env:CSKF_NEXT_PROXY_USER,Env:CSKF_NEXT_PROXY_PASS,Env:CSKF_SOCKS_HOST,Env:CSKF_SOCKS_PORT,Env:CSKF_C2_HOST,Env:CSKF_C2_PORT,Env:CSKF_SOCKS_TIMEOUT_MS,Env:CSKF_LOG_LEVEL,Env:CSKF_CONFIG -ErrorAction SilentlyContinue`；Bash：`unset CSKF_SOCKS_USER CSKF_SOCKS_PASS CSKF_NEXT_PROXY_USER CSKF_NEXT_PROXY_PASS CSKF_SOCKS_HOST CSKF_SOCKS_PORT CSKF_C2_HOST CSKF_C2_PORT CSKF_SOCKS_TIMEOUT_MS CSKF_LOG_LEVEL CSKF_CONFIG`），再用 `Get-ChildItem Env:CSKF_*`（或 `env | findstr CSKF_`）确认清空。代理服务端若为本实验创建了 RFC 1929 测试账号，删除该测试账号并重启/重载代理配置。
- **停止自建服务与恢复网络/采集配置**：本程序自身不改系统代理、注册表、服务或防火墙，无需恢复这些项；但需停掉为本卡手工启动的自建 SOCKS5 服务与 `<C2_PORT>` 上的 HTTP 测试服务（若用 `ssh -D` 提供回环 SOCKS5，结束**本次启动的那个** ssh 进程，勿杀其他运维 ssh 会话），并清理临时加入的防火墙放行规则。确认监听检查：`netstat -ano | findstr "1080 1081 8080"`（端口按实际替换）在对应服务停止后不再监听。若为观测临时开启了 Sysmon 3 规则或 ETW 会话，用测试前备份配置恢复并停止自建会话，删除临时 `.etl`/`.evtx` 副本。
- **复验**：再次执行 `SOCKS5_CONNECT客户端.exe --selftest`（在删除 `.exe` 前）确认离线拼装通过；正式运行记录的最后一条事件为 `tunnel.done` 或符合预期的 `fatal`/`REP` 错误日志；仓库与工作目录中只剩源码文档（`.md`）与原有文件，无二进制、凭据或抓包残留；对代理端复查询问可确认不再收到来自本实验客户端的新 CONNECT。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)：代码卡 7 字段卡头、代码单元分段与详尽注释、收尾四节与写入边界。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：D02 固定占位符、四层注入优先级、JSON Lines 固定字段与脱敏规则、退出码 0–4 与 `E_*` 短码、依赖基线；本卡清单行补充的 5 个 SOCKS 占位符尚未在 D02 第 2 节登记，已在正文说明。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-73 清单行（本次按限制只写卡文件，未修改清单、README 或交接表）。
- [控制通道与远程任务代码卡 README](../README.md)、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约.md](../server/API契约.md)（D04）：目录定位与隧道内上层帧/HTTP 承载的差异边界。
- [原始HTTP11_beacon](原始HTTP11_beacon.md)（R-C2X-52）、[自签测试CA与校验](自签测试CA与校验.md)、[mTLS双向证书通道](mTLS双向证书通道.md)：原 socket 上更完整的 HTTP/1.1 报文边界解析与 TLS/Schannel 上层实现衔接；同目录 [WinHTTP系统代理认证链](WinHTTP系统代理认证链.md)（R-C2X-67）：非 D02 清单行占位符声明与 `T1090` 写法参考（仅参考结构，未复制其代码）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[curl 检测映射](../../../../Web安全/HTTP协议/curl请求解析与传输认证边界/检测映射.md)、[代理与出口检查](../../../协议命令卡/代理出口检查.md)、[隧道与转发](../../../协议命令卡/隧道与转发.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测与实验室回滚衔接。

### 官方文档与标准（文档核对；2026-12-23 离线核对标准编号与字段，未实时抓取网页）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 1928: SOCKS Protocol Version 5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1928> | 1996-03；方法协商 `0x05`/`0x00`/`0x02`/`0xFF`、CONNECT 请求 `05 01 00 ATYP`、ATYP `0x01`/`0x03`/`0x04`、应答 `BND.ADDR`/`BND.PORT`、`REP=0x00`–`0x08` 语义 | IETF Trust 文档许可 |
| RFC 1929: Username/Password Authentication for SOCKS V5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1929> | 1996-03；子协商版本 `0x01`、ULEN/PLEN 1–255、STATUS `0x00` 成功/非 0 失败与失败后关闭连接 | IETF Trust 文档许可 |
| RFC 9112 / RFC 9110 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc9112> ；<https://www.rfc-editor.org/rfc/rfc9110> | HTTP/1.1 请求行、`Host` 非默认端口写法（§3.2）、状态行与 CRLF 头区 | IETF Trust 文档许可 |
| RFC 9293 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc9293> | STD 7（2022-08）；TCP 字节流、短写/半包与连接关闭语义 | IETF Trust 文档许可 |
| Winsock 2 API 文档：`getaddrinfo`、`connect`、`select`、`getsockopt(SO_ERROR)`、`setsockopt`、`ioctlsocket`、`inet_pton`/`inet_ntop` | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/ws2tcpip/> ；<https://learn.microsoft.com/en-us/windows/win32/api/winsock2/> | Windows SDK 10.0.22621 / Winsock 2.2；非阻塞 `connect` 的 `WSAEWOULDBLOCK`/`WSAEINPROGRESS`、`select` 可写后查 `SO_ERROR`、阻塞模式 `SO_RCVTIMEO`/`SO_SNDTIMEO` 毫秒单位 | Microsoft 文档 CC BY 4.0 |
| Sysmon 事件（ID 1、3、7、11、22） | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | `NetworkConnect`（事件 3，默认禁用）、`DnsQuery`（事件 22）与 `ProcessCreate`（事件 1）字段名与默认启用状态 | Microsoft 文档 CC BY 4.0 |
| MITRE ATT&CK：T1090 Proxy；T1090.003 Multi-Hop Proxy | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090/> ；<https://attack.mitre.org/techniques/T1090/003/> | 技术/子技术编号、名称与战术归属（编号与名称仅作出处标注） | CC BY-SA 4.0 |

### 许可

本卡文字与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 RFC 编号与名称归 IETF/RFC Editor、Windows API 与 Sysmon 文档归 Microsoft、ATT&CK 编号与名称归 The MITRE Corporation，仅作出处标注与事实核对，未复制其正文或许可受限实现。示例中的 `127.0.0.1`、`c2.lab.test`、端口、时间戳与字节数均为隔离靶场默认值或虚构示意，不含真实域名、公网 IP、真实凭据、令牌或密钥。
取得日期：2026-12-23。


