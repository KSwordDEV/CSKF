# DoT（DNS over TLS）客户端通道（R-C2X-62）
语言/运行时：Go 1.21+（仅标准库 `crypto/tls`、`crypto/x509`、`encoding/binary`、`encoding/json`、`net`；单文件含客户端、DoT 服务端与明文 UDP 53 回退模拟端） ｜ 平台与架构：Windows 10/11 x64（卡内命令），Linux x64 同源码可构建（非特权绑定 53/853 需 `CAP_NET_BIND_SERVICE` 或改 `<DOT_PORT>`/`<DNS_SERVER>`） ｜ 依赖与版本：Go 1.21+ 标准库；测试证书用 OpenSSL 3.5 LTS 生成；配置与 JSONL 校验用 `jq` 1.7+ ｜ 前提与权限：仅已授权隔离靶场与本机回环；出站 `<DOT_HOST>:<DOT_PORT>`（默认 `127.0.0.1:853`）可达或由本卡 `--mode server` 自建 DoT 服务端；测试 CA 已签发服务端证书且 SAN 与 `<DOT_HOST>` 一致（`IP:127.0.0.1` 或对应 DNS 名）；普通用户权限即可（Linux 绑定低端口需 root 或 capability）；不写注册表、不安装服务 ｜ 动作：TCP 连 `<DOT_HOST>:<DOT_PORT>` → TLS 握手（`ServerName=<DOT_HOST>`、`NextProtos: []string{"dot"}`、只信任 `<TLS_CA>`）→ 每查询前置 2 字节大端长度 + DNS 报文（ID 置 0，EDNS0 4096）→ 读 2 字节长度再读 body → 解析 TXT/A；连接复用，空闲 `<DOT_IDLE_S>` 关闭；握手或读写超 `<DOT_TIMEOUT_MS>` 或证书校验失败 → 关闭并回退普通 DNS（UDP 53，记录降级原因）；`--mode server` 以 `tls.Listen("tcp", addr, cfg)` 监听并挂最小 DNS 查询处理循环（与 `dns.Server{Listener: ln}` 等价） ｜ 占位符：`<DOT_HOST>`、`<DOT_PORT>`、`<DOT_TIMEOUT_MS>`、`<DOT_IDLE_S>`、`<DNS_DOMAIN>`、`<DNS_SERVER>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-62 的完整可构建 Go 1.21+ 单文件实现，源文件保存为 `DoT客户端通道.go`（UTF-8 无 BOM，仅标准库）。用途是在隔离靶场复现 RFC 7858 的 DoT 客户端行为并对照网络与主机检测观测：用 `tls` 连接 `<DOT_HOST>:<DOT_PORT>`，以 2 字节大端长度前缀收发 DNS 查询/响应，查询 ID 固定为 `0`（脱敏并符合 RFC 7858 第 5.3 节对流水线 ID 的建议）、附加 EDNS0 OPT 声明 4096 字节；复用 TLS 连接并在空闲达到 `<DOT_IDLE_S>` 后关闭；握手、读写超时或证书校验失败时关闭连接并回退明文 UDP 53，同时记录降级原因。

程序以 `--mode` 区分三种角色：

- **`client`（默认）**：DoT 客户端。每轮按 `--qtype`（`A`、`TXT` 或 `both`）查询 `<DNS_DOMAIN>`，解析 A/TXT 答案并写 D02 JSON Lines 日志；首次 DoT 失败后粘性回退到 `<DNS_SERVER>` 的明文 UDP 53；`--strict` 让发生过降级的运行以 DoT 失败短码非零退出。
- **`server`**：隔离靶场用 DoT 服务端。`tls.Listen("tcp", addr, cfg)` 后循环接受连接，逐帧解析查询：只回答 `<DNS_DOMAIN>` 及其子域的 A（`127.0.0.1`）与 TXT（`cskf-lab-dot-ok`），其他名字回 NXDOMAIN，其他 QTYPE 回 NOTIMP；不做递归、不执行任务。其“监听 + 处理函数”结构等价于把 `tls.Listen` 返回的 `net.Listener` 挂到 `dns.Server{Listener: ln}`（miekg/dns v1.1.x），本卡内置最小处理器以避免外部模块依赖。
- **`udp`**：隔离靶场用明文 UDP 53 回退模拟端，复用同一查询解析与应答构造逻辑，便于在没有 DoT 时端到端观察回退链路；绑定 `<DNS_SERVER>`（默认 `127.0.0.1:53`）。

边界与约束：

- 只连接本机回环地址、自建测试服务、测试 CA 与测试证书；`127.0.0.1`、`853`、`lab.test`、`cskf-lab-dot-ok`、`./certs/*` 都是隔离靶场默认值或占位值，不含真实域名、公网 IP、真实证书、私钥、令牌与凭据。
- 客户端不执行命令、不创建进程、不写文件、不持久化；服务端只返回固定测试 A/TXT，不承载 D03 信封或 D04 HTTP 接口，是本卡传输/降级演示，不是通用解析器。
- 不提供跳过证书校验的开关（不设 `InsecureSkipVerify`，也不支持 `<INSECURE>`）；必须由 `<TLS_CA>` 签发且 SAN 与 `<DOT_HOST>` 匹配，否则按 `E_VERIFY` 处理并触发回退。
- 配置、日志、占位符、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- 本卡为静态撰写与文档核对，依据 RFC 7858/8310/1035/6891 与 Go 标准库文档编写，**未编译、未运行、未在隔离靶场采集事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **TLS 握手与证书校验**。客户端先 `net.Dialer{Timeout}.Dial("tcp", "<DOT_HOST>:<DOT_PORT>")`，再在 TCP 连接上 `tls.Client(rawConn, &tls.Config{RootCAs: 测试 CA 池, ServerName: "<DOT_HOST>", NextProtos: []string{"dot"}, MinVersion: tls.VersionTLS12})` 并显式 `Handshake()`；整个握手受 `<DOT_TIMEOUT_MS>` 截止时间约束。`RootCAs` 只放入 `<TLS_CA>` 的 PEM，不叠加系统公共根，这样自签测试 CA 的靶场行为可复现；`ServerName` 是证书 SAN 比对值，不是 SNI 的独立开关。证书链不受信、有效期/主机名不符归 `E_VERIFY`（退出 3），握手超时归 `E_TIMEOUT`（退出 2），随后都关闭连接并进入明文回退。
2. **ALPN `dot` 与 SNI 观测**。`NextProtos: []string{"dot"}` 是 RFC 8310 为 DoT 注册的 ALPN 标识；Go 服务端同样配置 `NextProtos: []string{"dot"}`，握手后客户端检查 `ConnectionState().NegotiatedProtocol`：为空（对端未配 ALPN）可接受，其他值按 `E_VERIFY` 拒绝并回退。`<DOT_HOST>` 为 IP 字面量（默认 `127.0.0.1`）时 Go 按 RFC 6066 不发送 SNI 扩展（`ServerName` 仍用于 IP SAN 校验）；要在 ClientHello 中观察 SNI，可把 `<DOT_HOST>` 设为测试主机名（如 `dot.lab.test`）、临时写入 hosts 文件，并把该 DNS 名加入测试证书 SAN（`DNS:dot.lab.test`）。
3. **2 字节长度前缀与读取边界**。RFC 7858 沿用 RFC 1035 第 4.2.2 节的 TCP 流封装：每个 DNS 报文前有 2 字节大端无符号长度（**不含**这 2 字节本身），随后是该长度的完整 DNS 报文；读取端必须按长度精确读满 body，不能读一次 TCP 段就当完整报文。长度 `0` 或小于 DNS 头 12 字节按 `E_FRAME` 拒绝并关闭连接；任何读写错误都关闭当前连接，因为流式封装失去同步后无法安全复用。本卡一次只发一个查询、顺序等待响应，不做流水线，连接状态简单且与 ID=0 的顺序语义一致。
4. **查询构造：ID=0 与 EDNS0 4096**。查询头 12 字节：`ID=0`、`FLAGS=0x0100`（QR=0、Opcode=0、RD=1）、`QDCOUNT=1`、`ARCOUNT=1`；Question 为 QNAME（每标签 1 字节长度 + 内容 + 0 结束）、QTYPE（A=1 或 TXT=16）、QCLASS=IN=1；Additional 追加 OPT RR：根名 `0x00`、TYPE=41（`0x0029`）、CLASS=4096（`0x1000`，即 EDNS0 UDP 载荷大小，RFC 6891）、TTL=0、RDLENGTH=0。ID 固定在客户端日志与报文里写 `0`；**明文 UDP 回退必须改用非零随机 ID**，否则无法区分混杂响应，本卡用 `crypto/rand` 生成 1–65535 并校验应答 ID 一致。解析 TXT 按 RDATA 内的 `[1 字节长度][内容]` 顺序拼接多字符串；A 记录 RDATA 必须恰为 4 字节。
5. **连接复用与空闲关闭**。客户端在 `dotTransport` 上保存 `conn` 与 `lastUsed`：下一次查询前若 `time.Since(lastUsed) >= <DOT_IDLE_S>`，先记 `dot.conn.idle_close` 并关闭旧连接再重连，否则直接复用，不重复 TCP/TLS 握手。`--gap-ms` 可把两次查询拉开到超过 `<DOT_IDLE_S>` 以观察“关闭—重连—第二次握手”。服务端每条连接最多处理 128 次查询，每帧读取前设置 `<DOT_IDLE_S>` 读截止时间，空闲超时记 `server.conn.idle_close` 并关闭；收到 `SIGINT`/`SIGTERM` 时关闭监听并主动关闭在途连接，等待协程退出。
6. **降级条件与明文 UDP 53 回退**。清单行要求“握手或读写超 `<DOT_TIMEOUT_MS>` 或证书校验失败 → 关闭并回退普通 DNS”：本卡在 `dial`/`Handshake` 失败（超时、证书/主机名/alert、连接被拒）或已建连接上的写/读失败（超时、EOF、连接重置）时触发降级，调用 `markDowngrade` 写 `dot.downgrade`（含短码与具体原因），置粘性 `fallback=true`，当次及后续查询改走 UDP 53。对应 C++/Win32 写法是 `DnsQuery_A` 或 WinSock `sendto` 到 53；Go 中用 `net.DialTimeout("udp", "<DNS_SERVER>", timeout)` 实现同一“明文 UDP 53”行为，报文同构但 ID 随机，成功后记 `dns.fallback.used`（含 `reason=<降级短码>` 与解析出的 A/TXT）。默认降级成功仍退出 0 并在摘要标 `fallback_ok`；`--strict` 则返回最近一次 DoT 失败短码对应的退出码（2 或 3）。
7. **服务端 `tls.Listen` 与最小 DNS 处理**。`--mode server` 读取 `<TLS_CERT>`/`<TLS_KEY>` 用 `tls.X509KeyPair` 校验匹配，解析叶证书并 `VerifyHostname(<DOT_HOST>)` 确认 SAN 一致，再 `tls.Listen("tcp", "<DOT_HOST>:<DOT_PORT>", cfg)`；每条连接显式 `Handshake()` 后用同一长度前缀循环读查询。`parseDNSQuery` 要求 QR=0、Opcode=0、QDCOUNT=1、ANCOUNT=0、NSCOUNT=0、ARCOUNT≤1 且附加区仅为 EDNS0 version 0 的 OPT，尾随字节即拒收并关闭连接；`buildDNSResponse` 只对 `<DNS_DOMAIN>`（含子域）返回 A/TXT，TTL 固定 0 防缓存，`AA=1`、复制查询的 RD 位、回显 Question 并在查询带 OPT 时返回 OPT（UDP 载荷 4096）。想改用 miekg/dns 时把 `tls.Listen` 返回的 `ln` 直接交给 `dns.Server{Listener: ln, Handler: ...}` 即可，帧格式不变。
8. **测试证书与 `<DOT_HOST>` 一致性（仅隔离靶场）**。用 OpenSSL 3.5 LTS 在 `./certs/` 生成测试 CA、服务端证书（SAN 同时写 `IP:127.0.0.1` 与 `DNS:dot.lab.test`，便于默认 IP 与域名 SNI 两种靶场）：`openssl req -x509 -newkey rsa:2048 -nodes -keyout ./certs/ca.key -out ./certs/ca.crt -days 30 -subj "/CN=cskf-lab-dot-ca" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"`；`openssl req -newkey rsa:2048 -nodes -keyout ./certs/server.key -out ./certs/server.csr -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1,DNS:dot.lab.test" -addext "extendedKeyUsage=serverAuth"`；`openssl x509 -req -in ./certs/server.csr -CA ./certs/ca.crt -CAkey ./certs/ca.key -CAcreateserial -out ./certs/server.crt -days 30 -copy_extensions copy`。用 `dot.lab.test` 测试时临时在 hosts 文件加 `127.0.0.1 dot.lab.test`，结束后还原；证书、私钥、CSR、hosts 改动都不入库，清理步骤见文末。默认 `127.0.0.1` 测试若不生成带 `IP:127.0.0.1` SAN 的证书，客户端会在握手阶段按 `E_VERIFY` 失败并回退，这是预期校验行为，不要用关闭校验来绕过。
9. **配置、日志与退出码**。优先级为 `命令行 > CSKF_<NAME> 环境变量 > JSON 字段（--config / CSKF_CONFIG，默认 ./cskf.json）> 默认值`。JSON 文件限制 1 MiB、UTF-8 无 BOM、顶层对象、顶层键不重复、无尾随内容，语法/编码问题退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；未知字段忽略并记一次 `WARN config.unknown_fields`（不打印字段名与值）。日志写 `stderr` 的 JSON Lines，固定字段按 D02 第 4 节，`session_id`/`task_id` 恒为空串，不打印私钥、证书 PEM、完整载荷与真实凭据。

## 配置、占位符与日志

占位符按 D02 第 2 节与清单行写法合并；下表只列本卡用到的项。`<DOT_HOST>`、`<DOT_PORT>`、`<DOT_TIMEOUT_MS>`、`<DOT_IDLE_S>` 为清单行新增写法（D02 未列入，维护者合并时登记第 2 节与术语表），其余沿用 D02 占位符并按本卡字段名映射：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 / Go 默认 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<DOT_HOST>` | host，`127.0.0.1`（本卡新增） | `dot_host` | `CSKF_DOT_HOST` | `CSKF_DOT_HOST_DEFAULT` / `defaultDotHost` | 客户端连接与服务端监听的靶场主机；证书 SAN 比对值 |
| `<DOT_PORT>` | uint16，`853`，1–65535（本卡新增） | `dot_port` | `CSKF_DOT_PORT` | `CSKF_DOT_PORT_DEFAULT` / `defaultDotPort` | DoT 端口；Linux 非特权测试可改 8853 并同步两端 |
| `<DOT_TIMEOUT_MS>` | uint32，`3000`，100–60000 ms（本卡新增） | `dot_timeout_ms` | `CSKF_DOT_TIMEOUT_MS` | `CSKF_DOT_TIMEOUT_MS_DEFAULT` / `defaultDotTimeoutMs` | TCP 建连、TLS 握手、单次查询收发的截止时间与 UDP 回退超时 |
| `<DOT_IDLE_S>` | uint32，`30`，1–600 s（本卡新增） | `dot_idle_s` | `CSKF_DOT_IDLE_S` | `CSKF_DOT_IDLE_S_DEFAULT` / `defaultDotIdleS` | 客户端连接空闲关闭阈值；服务端每帧读空闲截止 |
| `<DNS_DOMAIN>` | host，`lab.test`（D02 `<DOMAIN>` 的清单行写法） | `domain` | `CSKF_DOMAIN` | `CSKF_DOMAIN_DEFAULT` / `defaultDomain` | 查询名与服务端仅应答的域名后缀；RFC 2606 保留 `.test` |
| `<DNS_SERVER>` | ip[:port]，`127.0.0.1:53` | `dns_server` | `CSKF_DNS_SERVER` | `CSKF_DNS_SERVER_DEFAULT` / `defaultDNSServer` | 回退明文 UDP 53 目标；`--mode udp` 时也作为监听地址 |
| `<TLS_CA>` | path，`./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | `CSKF_TLS_CA_DEFAULT` / `defaultTLSCA` | 客户端信任的测试 CA PEM；不读系统根 |
| `<TLS_CERT>` | path，`./certs/server.crt` | `tls_cert` | `CSKF_TLS_CERT` | `CSKF_TLS_CERT_DEFAULT` / `defaultTLSCert` | 测试服务端证书（SAN 含 `<DOT_HOST>`） |
| `<TLS_KEY>` | path，`./certs/server.key` | `tls_key` | `CSKF_TLS_KEY` | `CSKF_TLS_KEY_DEFAULT` / `defaultTLSKey` | 测试服务端私钥；只读入内存、不写日志、不入库 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` / `defaultConfigPath` | 可选 JSON 配置；`--config` 优先，显式缺失退出 1 |
| `<LOG_LEVEL>` | enum，`INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` / `defaultLogLevel` | 日志过滤阈值，低于该级别不写 |

本卡命令行专有选项（非 D02 占位符）：`--mode client|server|udp`、`--qtype both|A|TXT`、`--rounds N`（1–1000，默认 2）、`--gap-ms N`（0–600000，默认 0）、`--strict`、`--selftest`、`--help`/`-h`。

隔离靶场 `cskf.json` 示例（`--mode server`/`udp` 也用同一文件，各自只读取本模式需要的字段；测试证书路径与域名仅为占位，测试后删除）：

```json
{
  "dot_host": "127.0.0.1",
  "dot_port": 853,
  "dot_timeout_ms": 3000,
  "dot_idle_s": 30,
  "domain": "lab.test",
  "dns_server": "127.0.0.1:53",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；测试证书、私钥与含实际测试配置的文件不得跨出靶场，不提交入库；`tls_*` 指向本机 `openssl` 生成的测试路径，`dot_host`/`dns_server` 只用回环或隔离网段地址。
检测/噪声：读取配置文件本身不是网络检测对象；落盘与删除可能被 Sysmon 11（FileCreate）或文件审计记录，属测试准备噪声；`config.loaded` 只记非敏感参数，不输出私钥内容。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（客户端 `dot-client`、DoT 服务端 `dot-server`、UDP 回退模拟端 `dot-udp`）、`event`、`session_id`（恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：客户端 `config.unknown_fields`、`config.loaded`、`selftest.begin`、`selftest.ok`、`dot.conn.dial_failed`、`dot.conn.handshake_failed`、`dot.conn.ready`、`dot.conn.idle_close`、`dot.conn.close`、`dot.query.send`（DEBUG）、`dot.query.send_failed`、`dot.query.recv_failed`、`dot.query.recv`、`dot.response.invalid`、`dot.downgrade`、`dns.fallback.failed`、`dns.fallback.used`、`query.gap`（DEBUG）、`query.failed`、`dot.stop`、`fatal`；服务端 `config.loaded`、`selftest.begin`、`selftest.ok`、`server.ready`、`server.start`、`server.accept_failed`、`server.handshake_failed`、`server.conn.accept`、`server.conn.idle_close`、`server.conn.read_failed`、`server.conn.write_failed`、`server.frame.invalid`、`server.query.invalid`、`server.query`、`server.conn.close`、`server.stop`、`fatal`；UDP 模拟端 `udp.start`、`udp.query`、`udp.query.invalid`、`udp.read_failed`、`udp.write_failed`、`udp.stop`、`selftest.ok`、`fatal`。事件 `rc` 取 D02 第 5.1 节分类值；`dns.fallback.used` 成功时为 `0`，降级原因同时写在 `err` 与 `msg.reason=` 中。

虚构日志示例（时间戳、端口与答案为示意值，不是实测输出；前 6 行是客户端成功、空闲关闭与重连，接着 2 行是证书校验失败后回退 UDP 53，最后 3 行是服务端/UDP 模拟端事件）：

```jsonl
{"ts":"2026-12-22T08:00:00.101Z","level":"INFO","component":"dot-client","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=client dot_host=127.0.0.1 dot_port=853 timeout_ms=3000 idle_s=30 domain=lab.test dns_server=127.0.0.1:53 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.118Z","level":"INFO","component":"dot-client","event":"dot.conn.ready","session_id":"","task_id":"","rc":0,"msg":"TLS handshake ok: version=TLS1.3 alpn=dot sni=127.0.0.1","remote_addr":"127.0.0.1:853","duration_ms":4}
{"ts":"2026-12-22T08:00:00.121Z","level":"DEBUG","component":"dot-client","event":"dot.query.send","session_id":"","task_id":"","rc":0,"msg":"query sent over DoT: qtype=A name=lab.test id=0 edns=4096","remote_addr":"127.0.0.1:853","bytes":33}
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"dot-client","event":"dot.query.recv","session_id":"","task_id":"","rc":0,"msg":"DoT response: qtype=A name=lab.test rcode=0 A=1[127.0.0.1] TXT=0[] edns=true","remote_addr":"127.0.0.1:853","bytes":47,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"dot-client","event":"dot.query.recv","session_id":"","task_id":"","rc":0,"msg":"DoT response: qtype=TXT name=lab.test rcode=0 A=0[] TXT=1[cskf-lab-dot-ok] edns=true","remote_addr":"127.0.0.1:853","bytes":62,"duration_ms":1}
{"ts":"2026-12-22T08:00:01.130Z","level":"INFO","component":"dot-client","event":"dot.conn.idle_close","session_id":"","task_id":"","rc":0,"msg":"connection idle for 1.0s >= 1s; closing before next query","remote_addr":"127.0.0.1:853","duration_ms":1000}
{"ts":"2026-12-22T08:00:02.140Z","level":"WARN","component":"dot-client","event":"dot.conn.handshake_failed","session_id":"","task_id":"","rc":3,"msg":"TLS handshake failed (certificate verify or timeout)","err":"E_VERIFY: x509: certificate is valid for dot.lab.test, not 127.0.0.1","remote_addr":"127.0.0.1:853","duration_ms":3}
{"ts":"2026-12-22T08:00:02.142Z","level":"WARN","component":"dot-client","event":"dot.downgrade","session_id":"","task_id":"","rc":3,"msg":"DoT connect failed; closing connection and falling back to plaintext DNS over UDP 53","err":"E_VERIFY: x509: certificate is valid for dot.lab.test, not 127.0.0.1","remote_addr":"127.0.0.1:853"}
{"ts":"2026-12-22T08:00:02.145Z","level":"WARN","component":"dot-client","event":"dns.fallback.used","session_id":"","task_id":"","rc":0,"msg":"plaintext DNS fallback used over UDP 53: reason=E_VERIFY rcode=0 A=1[127.0.0.1] TXT=0[] edns=true","err":"E_VERIFY: x509: certificate is valid for dot.lab.test, not 127.0.0.1","remote_addr":"127.0.0.1:53","bytes":47,"duration_ms":2}
{"ts":"2026-12-22T08:00:00.110Z","level":"INFO","component":"dot-server","event":"server.start","session_id":"","task_id":"","rc":0,"msg":"DoT server listening: min_tls=1.2 alpn=dot dot_host=127.0.0.1 domain=lab.test idle_s=30 timeout_ms=3000","remote_addr":"127.0.0.1:853"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"dot-server","event":"server.query","session_id":"","task_id":"","rc":0,"msg":"answered query: qtype=A name=lab.test id=0 rcode=0 edns=4096","remote_addr":"127.0.0.1:54321","bytes":47}
{"ts":"2026-12-22T08:00:02.146Z","level":"INFO","component":"dot-udp","event":"udp.query","session_id":"","task_id":"","rc":0,"msg":"answered plaintext UDP query: qtype=A name=lab.test id=41207","remote_addr":"127.0.0.1:54322","bytes":47,"duration_ms":1}
```
条件：仅在已授权隔离靶场运行；日志写 `stderr`，由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验；示例中的 `127.0.0.1:54321`、时间戳、ID 与耗时均为虚构值。
检测/噪声：日志是本程序自产记录，不是系统遥测；`dot.downgrade` 与 `dns.fallback.used` 是本卡为关联网络观测提供的降级线索，不能单独当作恶意结论；`server.query` 记录客户端查询名与 EDNS0 使用，不含证书私钥或载荷。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；客户端全部查询经 DoT 成功，或非 `--strict` 下回退 UDP 53 成功并完成全部查询；`--selftest` 通过；服务端/UDP 模拟端收到中断后优雅停止；DNS 应答 RCODE 为 NOERROR(0) 或 NXDOMAIN(3) |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`--mode`/`--qtype` 非法、`--rounds`/`--gap-ms` 越界、CLI 数值非法；`dot_host`/`domain`/`dns_server`/TLS 路径格式非法；`dot_port`/`dot_timeout_ms`/`dot_idle_s` 越界；`log_level` 非枚举；显式 `--config`/`CSKF_CONFIG` 文件不存在；`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 文件不存在（`E_ARG`）；TLS 文件或配置读取被拒（`E_PERM`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` / `E_TYPE`（rc 见分类） | TCP 建连/读写超时（`E_TIMEOUT`）、连接被拒/重置/EOF（`E_NET`）、UDP 回退失败（`E_NET`/`E_TIMEOUT`）；DNS 应答 RCODE=2 SERVFAIL（`E_INTERNAL`，rc 2）；`--strict` 下降级由 `E_NET`/`E_TIMEOUT` 触发时按最近失败短码退出 2；服务端/UDP 模拟端监听端口被占用或其他非权限监听错误（`E_NET`）；TLS 文件读错误（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` | 配置超 1 MiB、空文件、UTF-8 BOM、非法 UTF-8、JSON 语法错、顶层非对象、重复顶层键、尾随内容（`E_JSON`）；配置字段类型不符、环境变量数值非法（`E_VERIFY`）；`<TLS_CA>` 无有效 PEM、证书/私钥不匹配或无法解析、叶证书 SAN 与 `<DOT_HOST>` 不符、握手证书/主机名校验失败或 ALPN 不匹配（`E_VERIFY`，`--strict` 下退出 3）；DoT 帧长度 `0`/`<12`、响应 ID/QR/TC 异常、DNS 报文结构非法（`E_FRAME`）；DNS 应答 RCODE=4 NOTIMP（`E_TYPE`，rc 3） |
| 4 | `E_PERM` | 服务端/UDP 模拟端绑定低端口被拒（`os.ErrPermission`）；配置文件或 TLS 材料读取被拒；DNS 应答 RCODE=5 REFUSED（`E_PERM`） |

构建：`go build -o DoT客户端通道.exe DoT客户端通道.go`（Go 1.21+，仅标准库；Windows/Linux 命令相同，Linux/macOS 可按需去掉 `.exe`；编译产物不提交；`go vet DoT客户端通道.go` 可按需预检）。

校验：`DoT客户端通道.exe --selftest --mode client` 与 `DoT客户端通道.exe --selftest --mode server` 均只读校验配置与 TLS 材料并通过退出 0（不建连、不监听），`jq -e . cskf.json >/dev/null` 校验配置 JSON（Linux/macOS 路径去掉 `.exe`）。

## 代码单元

`DoT客户端通道.go` 按职责分为 16 段，各段按源码顺序排列，去掉每段首行段标注注释后按序拼合即得可构建的单文件程序（`--mode client`/`server`/`udp` 共用同一程序）。

### 1. 文件头、默认值、配置与错误类型

本段给出 `DoT客户端通道.go` 的编译前提、标准库依赖、隔离靶场默认值、`Config` 配置结构、`cardError` 受控错误与全局日志状态。所有默认地址、端口、域名与证书路径都只是占位；日志级别、组件名与互斥锁为后续各段共享。

```go
// DoT客户端通道.go 第 1/16 段：文件头、默认值、配置与错误类型
// DoT（DNS over TLS）客户端通道与隔离靶场配套测试服务端 —— R-C2X-62，Go 1.21+ 标准库单文件。
// 客户端：TCP <DOT_HOST>:<DOT_PORT> -> TLS(ServerName=<DOT_HOST>, ALPN "dot") -> 2 字节大端长度 + DNS(ID=0,EDNS0 4096)
//        -> 读 2 字节长度 + body -> 解析 TXT/A；空闲 <DOT_IDLE_S> 关闭；超时/证书失败则回退明文 UDP 53。
// 服务端：tls.Listen("tcp", addr, cfg) -> 逐帧解析 DNS 查询 -> 返回 A/TXT（等价 dns.Server{Listener: ln} 的处理循环）。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值（D02 第 3 节）；日志：stderr JSON Lines（D02 第 4 节）。
// 边界：仅用于已授权隔离靶场与本机回环；默认值与示例均为占位，不含真实域名、公网 IP、密钥、令牌与凭据。
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
)

// 隔离靶场默认值；字符串项可用 go build -ldflags "-X main.defaultDotHost=..." 覆盖。
var (
	defaultDotHost      = "127.0.0.1"          // <DOT_HOST> 回环默认值
	defaultDotPort      = 853                  // <DOT_PORT> RFC 7858 默认端口
	defaultDotTimeoutMs = 3000                 // <DOT_TIMEOUT_MS> 握手/读写/回退超时毫秒
	defaultDotIdleS     = 30                   // <DOT_IDLE_S> 空闲关闭秒数
	defaultDomain       = "lab.test"           // <DNS_DOMAIN> RFC 2606 保留测试域
	defaultDNSServer    = "127.0.0.1:53"       // <DNS_SERVER> 回退明文 UDP 53 地址
	defaultTLSCA        = "./certs/ca.crt"     // <TLS_CA> 测试 CA 证书
	defaultTLSCert      = "./certs/server.crt" // <TLS_CERT> 测试服务端证书
	defaultTLSKey       = "./certs/server.key" // <TLS_KEY> 测试服务端私钥（不写日志、不入库）
	defaultLogLevel     = "INFO"               // <LOG_LEVEL> 日志阈值
)

const (
	defaultConfigPath = "./cskf.json" // <CONFIG_FILE> 默认入口
	maxConfigBytes    = 1048576       // D02 配置上限 1 MiB
	maxQueriesPerConn = 128           // 单条 TLS 连接最多处理 128 次查询
	maxDNSMsgLen      = 65535         // DNS over TCP 2 字节长度前缀上限
	ednsUDPSize       = 4096          // 本卡 EDNS0 声明值
	componentClient   = "dot-client"  // 客户端日志 component
	componentServer   = "dot-server"  // DoT 服务端日志 component
	componentUDP      = "dot-udp"     // 明文 UDP 53 回退模拟端 component
)

// Config：合并后的运行配置；前 10 项对应占位符，其余为本卡命令行专有项。
type Config struct {
	DotHost      string   // <DOT_HOST> 连接/监听主机，证书 SAN 须匹配
	DotPort      uint16   // <DOT_PORT> DoT 端口 1–65535
	DotTimeoutMs uint32   // <DOT_TIMEOUT_MS> 超时 100–60000 ms
	DotIdleS     uint32   // <DOT_IDLE_S> 空闲关闭 1–600 s
	Domain       string   // <DNS_DOMAIN> 查询域名（可含子域）
	DNSServer    string   // <DNS_SERVER> 回退 UDP 53 的 ip:port
	TLSCA        string   // <TLS_CA> 客户端信任的测试 CA PEM 路径
	TLSCert      string   // <TLS_CERT> 服务端证书 PEM 路径
	TLSKey       string   // <TLS_KEY> 服务端私钥 PEM 路径（只读入内存）
	LogLevel     string   // <LOG_LEVEL> DEBUG/INFO/WARN/ERROR
	ConfigPath   string   // 配置文件入口（--config > CSKF_CONFIG > 默认）
	Explicit     bool     // 路径是否来自 --config 或 CSKF_CONFIG
	Mode         string   // --mode client|server|udp（默认 client）
	QTypes       []string // --qtype both|A|TXT（默认 [A TXT]）
	Rounds       int      // --rounds 查询轮数 1–1000（默认 2）
	GapMs        int      // --gap-ms 查询间隔毫秒 0–600000（观察空闲关闭）
	Strict       bool     // --strict 降级后按 DoT 失败短码非零退出
	Selftest     bool     // --selftest 只读校验配置与 TLS 材料
}

// cardError：携带 D02 退出码分类（0–4）与错误短码，统一写入日志 err 字段。
type cardError struct {
	code   int
	short  string
	detail string
}

// Error：按「短码: 原因」返回，不含密钥、令牌或载荷。
func (e *cardError) Error() string { return e.short + ": " + e.detail }

// newErr：构造受控错误，调用方保证 code 与短码分类一致。
func newErr(code int, short, detail string) *cardError {
	return &cardError{code: code, short: short, detail: detail}
}

// 全局日志状态：level 为 0..3 阈值，component 由 main 按 mode 设置，mu 保证并发整行写入。
var (
	logLevel     = 1
	logComponent = componentClient
	logMu        sync.Mutex
)
```
条件：见卡头前提；本段另需以 Go 1.21+ 构建，仅标准库，无第三方模块；配置与日志结构只在隔离靶场使用。
检测/噪声：无独立行为，随主流程（配置合并、TLS 握手、DoT 收发、回退与自检）触发；本段只有编译期声明与包级变量，不产生网络、文件或系统事件。

### 2. 日志输出与错误归类

本段实现 `stderr` 上的 D02 JSON Lines 日志与错误归类辅助：`levelOf` 映射级别阈值，`jsonText`/`truncateUTF8`/`utcNow`/`logEvent` 拼装并整行写出固定字段与可选字段，`tlsVersionName` 输出可读 TLS 版本，`classifyNetError` 与 `classifyTLSHandshakeError` 把拨号/读写/握手错误归到 `E_TIMEOUT`、`E_VERIFY` 或 `E_NET`。

```go
// DoT客户端通道.go 第 2/16 段：日志输出与错误归类
// levelOf：把级别名映射为 0..3 阈值；非法枚举返回 -1，由配置校验按 E_ARG 拒绝。
func levelOf(s string) int {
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

// jsonText：用 encoding/json 编码字符串字面量，保证引号与控制字符转义合法。
func jsonText(s string) string {
	b, err := json.Marshal(s)
	if err != nil {
		return "\"\""
	}
	return string(b)
}

// truncateUTF8：按字节上限截断但不切开多字节 UTF-8 码点，用于 msg/err 的 256 字节限制。
func truncateUTF8(s string, max int) string {
	if len(s) <= max {
		return s
	}
	cut := max
	// 回退到码点起始字节，保证结果仍是合法 UTF-8
	for cut > 0 && !utf8.RuneStart(s[cut]) {
		cut--
	}
	return s[:cut]
}

// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z），与 D02 日志示例一致。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// logEvent：按 D02 第 4 节向 stderr 输出单行 JSON Lines；bytes/dur 小于 0 时省略可选字段。
func logEvent(comp, level, event string, rc int, msg, errStr, remote string, nbytes, durMs int) {
	// 级别过滤：非法级别名或低于阈值的事件直接丢弃
	lv := levelOf(level)
	if lv < 0 || lv < logLevel {
		return
	}
	// 固定字段按 D02 4.1 顺序拼装；session_id/task_id 本卡恒为空串
	var b strings.Builder
	b.WriteString("{\"ts\":\"")
	b.WriteString(utcNow())
	b.WriteString("\",\"level\":\"")
	b.WriteString(level)
	b.WriteString("\",\"component\":\"")
	b.WriteString(comp)
	b.WriteString("\",\"event\":\"")
	b.WriteString(event)
	b.WriteString("\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":")
	b.WriteString(strconv.Itoa(rc))
	b.WriteString(",\"msg\":")
	b.WriteString(jsonText(truncateUTF8(msg, 256)))
	// 可选 err、remote_addr、bytes、duration_ms 仅在适用时输出
	if errStr != "" {
		b.WriteString(",\"err\":")
		b.WriteString(jsonText(truncateUTF8(errStr, 256)))
	}
	if remote != "" {
		b.WriteString(",\"remote_addr\":")
		b.WriteString(jsonText(remote))
	}
	if nbytes >= 0 {
		b.WriteString(",\"bytes\":")
		b.WriteString(strconv.Itoa(nbytes))
	}
	if durMs >= 0 {
		b.WriteString(",\"duration_ms\":")
		b.WriteString(strconv.Itoa(durMs))
	}
	b.WriteString("}\n")
	// 全局互斥锁把整行一次写入 stderr，避免服务端多连接并发时行交错
	logMu.Lock()
	_, _ = io.WriteString(os.Stderr, b.String())
	logMu.Unlock()
}

// tlsVersionName：把 crypto/tls 版本常量转为可读短名，供日志与抓包/Zeek ssl.log 对齐。
func tlsVersionName(v uint16) string {
	switch v {
	case tls.VersionTLS12:
		return "TLS1.2"
	case tls.VersionTLS13:
		return "TLS1.3"
	default:
		return fmt.Sprintf("0x%04x", v)
	}
}

// classifyNetError：把 TCP/UDP 拨号或读写错误归为 E_TIMEOUT(2) 或 E_NET(2)。
func classifyNetError(err error) (int, string) {
	var ne net.Error
	// net.Error.Timeout 覆盖 Dialer.Timeout 与 SetDeadline 超时
	if errors.As(err, &ne) && ne.Timeout() {
		return 2, "E_TIMEOUT"
	}
	// 连接被拒、DNS 解析失败、连接重置与 EOF 归 E_NET
	return 2, "E_NET"
}

// classifyTLSHandshakeError：区分超时、证书/主机名/告警类验证失败与其他握手网络错误。
func classifyTLSHandshakeError(err error) (int, string) {
	var ne net.Error
	if errors.As(err, &ne) && ne.Timeout() {
		return 2, "E_TIMEOUT"
	}
	// x509 校验错误（未知 CA、主机名不匹配、证书无效）归 E_VERIFY(3)
	var ua x509.UnknownAuthorityError
	var he x509.HostnameError
	var ci x509.CertificateInvalidError
	if errors.As(err, &ua) || errors.As(err, &he) || errors.As(err, &ci) {
		return 3, "E_VERIFY"
	}
	// 兜底按错误文本识别 Go TLS 证书/对端 alert 错误
	t := strings.ToLower(err.Error())
	if strings.Contains(t, "x509:") || strings.Contains(t, "certificate") ||
		strings.Contains(t, "remote error: tls:") {
		return 3, "E_VERIFY"
	}
	// 其他握手错误（协议版本/连接中断）按网络错误处理
	return 2, "E_NET"
}
```
条件：见卡头前提；本段另需 `stderr` 可写；日志写入失败不影响退出码与流程，日志不含私钥、证书 PEM、令牌或完整载荷。
检测/噪声：无独立行为，随主流程（配置合并、握手、收发、回退与自检）触发；日志为本程序自产记录，不是系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. 严格 JSON 配置解析

本段实现配置文件读取与严格解析：`parseConfigJSON` 拒绝超 1 MiB、空文件、UTF-8 BOM、非法 UTF-8、顶层非对象、顶层重复键与尾随内容；`parseDecUint`/`rawString`/`rawUint` 负责严格类型与十进制无符号整数校验；`loadConfigFile` 按显式/默认路径区分不存在时的处理。

```go
// DoT客户端通道.go 第 3/16 段：严格 JSON 配置解析
// parseConfigJSON：严格解析顶层 JSON 对象，返回字段名到原始 JSON 值的映射；语法/编码错误归 E_JSON(3)。
func parseConfigJSON(data []byte) (map[string]json.RawMessage, *cardError) {
	// D02 配置上限 1 MiB，超限直接拒绝避免无界内存解析
	if len(data) > maxConfigBytes {
		return nil, newErr(3, "E_JSON", "config exceeds 1 MiB")
	}
	// 空文件与 UTF-8 BOM 均不符合 RFC 8259，直接按 E_JSON 拒绝
	if len(data) == 0 {
		return nil, newErr(3, "E_JSON", "empty config file")
	}
	if len(data) >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF {
		return nil, newErr(3, "E_JSON", "UTF-8 BOM not allowed")
	}
	// 逐字节校验 UTF-8，防止 json 解码器用 U+FFFD 静默替换非法序列
	if !utf8.Valid(data) {
		return nil, newErr(3, "E_JSON", "invalid UTF-8 in config")
	}
	dec := json.NewDecoder(bytes.NewReader(data))
	// 保留原始数值文本由上层严格校验十进制无符号格式
	dec.UseNumber()
	tok, err := dec.Token()
	if err != nil {
		return nil, newErr(3, "E_JSON", "malformed JSON: "+err.Error())
	}
	// 顶层必须是对象起始花括号，数组/标量按 D02 归 E_JSON
	if d, ok := tok.(json.Delim); !ok || d != '{' {
		return nil, newErr(3, "E_JSON", "top-level JSON value must be an object")
	}
	out := make(map[string]json.RawMessage)
	for dec.More() {
		// 键必须是字符串 token
		keyTok, kerr := dec.Token()
		if kerr != nil {
			return nil, newErr(3, "E_JSON", "malformed object key: "+kerr.Error())
		}
		key, ok := keyTok.(string)
		if !ok {
			return nil, newErr(3, "E_JSON", "object key must be string")
		}
		// 顶层重复键直接拒绝，避免后值静默覆盖前值
		if _, dup := out[key]; dup {
			return nil, newErr(3, "E_JSON", "duplicate key "+key)
		}
		// 读取该键对应的原始 JSON 值；语法错误在此暴露
		var raw json.RawMessage
		if derr := dec.Decode(&raw); derr != nil {
			return nil, newErr(3, "E_JSON", "malformed value for "+key+": "+derr.Error())
		}
		out[key] = raw
	}
	// 消费对象闭合花括号
	endTok, eerr := dec.Token()
	if eerr != nil {
		return nil, newErr(3, "E_JSON", "malformed JSON object end: "+eerr.Error())
	}
	if d, ok := endTok.(json.Delim); !ok || d != '}' {
		return nil, newErr(3, "E_JSON", "expected closing brace")
	}
	// 闭合花括号后只允许空白，任何额外 token 都是尾随内容
	var extra json.RawMessage
	if terr := dec.Decode(&extra); terr != io.EOF {
		return nil, newErr(3, "E_JSON", "trailing content after JSON object")
	}
	return out, nil
}

// parseDecUint：解析严格十进制无符号整数文本，拒绝空串、前导零、符号、空格与溢出。
func parseDecUint(s string) (uint64, bool) {
	if s == "" || (len(s) > 1 && s[0] == '0') {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		// 仅接受 ASCII 数字字符
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	// ParseUint 以 10 进制解析并在溢出时返回错误
	v, err := strconv.ParseUint(s, 10, 64)
	if err != nil {
		return 0, false
	}
	return v, true
}

// rawString：要求 JSON 原始值必须是字符串；非字符串返回 false 由调用方归 E_VERIFY(3)。
func rawString(raw json.RawMessage) (string, bool) {
	t := bytes.TrimSpace(raw)
	if len(t) == 0 || t[0] != '"' {
		return "", false
	}
	var s string
	// json.Unmarshal 已在 parseConfigJSON 校验过语法，这里只做类型解码
	if err := json.Unmarshal(t, &s); err != nil {
		return "", false
	}
	return s, true
}

// rawUint：要求 JSON 原始值必须是无符号十进制整数；字符串、负数、小数、指数与布尔均返回 false。
func rawUint(raw json.RawMessage) (uint64, bool) {
	t := bytes.TrimSpace(raw)
	if len(t) == 0 || t[0] == '"' {
		return 0, false
	}
	// 复用严格十进制解析，拒绝 1.0、1e3、-1 与 01 等非 D02 数值写法
	return parseDecUint(string(t))
}

// loadConfigFile：读取并严格解析配置文件；默认路径不存在时跳过，显式路径不存在按 E_ARG(1)。
func loadConfigFile(path string, explicit bool) (map[string]json.RawMessage, *cardError) {
	data, err := os.ReadFile(path)
	if err != nil {
		// 显式指定或默认路径不存在：显式给 E_ARG(1)，默认路径跳过文件层继续四层合并
		if os.IsNotExist(err) {
			if explicit {
				return nil, newErr(1, "E_ARG", "explicit config file not found")
			}
			return nil, nil
		}
		// 权限被拒归 E_PERM(4)，其他打开/读取错误归 E_INTERNAL(2)
		if os.IsPermission(err) {
			return nil, newErr(4, "E_PERM", "config read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "config read failed")
	}
	return parseConfigJSON(data)
}
```
条件：见卡头前提；本段另需配置文件位于本机受控路径，只读取文本、不执行内容；超过 1 MiB、含 BOM、非法 UTF-8 或语法错误均退出 3。
检测/噪声：读取 `cskf.json` 是普通文件访问，Sysmon 11 仅在文件创建或写入时留记录；解析阶段不访问网络、不读取证书文件。

### 4. 配置值校验与命令行用法

本段提供配置值的格式校验辅助：`validHost` 校验主机字符类，`validDomain` 校验小写保留测试域名，`normalizeDNSServer` 把 `<DNS_SERVER>` 规范为 IP:端口，`validPath` 校验路径长度，`usage` 打印本卡命令行用法。

```go
// DoT客户端通道.go 第 4/16 段：配置值校验与命令行用法
// validHost：校验 D02 host 类型（1–253 字符，字母数字/点/连字符/IPv6 冒号），拒绝 scheme、端口与路径。
func validHost(h string) bool {
	if h == "" || len(h) > 253 {
		return false
	}
	for i := 0; i < len(h); i++ {
		c := h[i]
		if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
			c == '.' || c == '-' || c == ':') {
			return false
		}
	}
	// 首尾不能是分隔符，且不允许连续点或空标签
	if strings.HasPrefix(h, ".") || strings.HasSuffix(h, ".") || strings.HasPrefix(h, "-") ||
		strings.HasSuffix(h, "-") || strings.HasPrefix(h, ":") || strings.HasSuffix(h, ":") {
		return false
	}
	return !strings.Contains(h, "..")
}

// validDomain：校验小写 FQDN 测试域名（≤253 字符、仅 [a-z0-9.-]、标签 1–63 且不以连字符起止）。
func validDomain(d string) bool {
	if d == "" || len(d) > 253 || strings.HasSuffix(d, ".") {
		return false
	}
	labels := strings.Split(d, ".")
	for _, label := range labels {
		if label == "" || len(label) > 63 || strings.HasPrefix(label, "-") || strings.HasSuffix(label, "-") {
			return false
		}
		for i := 0; i < len(label); i++ {
			c := label[i]
			if !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-') {
				return false
			}
		}
	}
	return true
}

// normalizeDNSServer：把 <DNS_SERVER> 规范为 ip:port；纯 IP（含 IPv6 字面量）缺省补 :53，非 IP 或端口非法返回错误。
func normalizeDNSServer(s string) (string, *cardError) {
	// 纯 IP 字面量（IPv4 或 IPv6）没有端口，补默认 53
	if ip := net.ParseIP(s); ip != nil {
		return net.JoinHostPort(s, "53"), nil
	}
	host, portStr, err := net.SplitHostPort(s)
	if err != nil {
		return "", newErr(1, "E_ARG", "dns_server must be ip[:port]")
	}
	// host 必须是 IP 字面量，不接受域名，避免回退时再触发一次系统 DNS 解析
	if net.ParseIP(host) == nil {
		return "", newErr(1, "E_ARG", "dns_server host must be an IP literal")
	}
	port, perr := parseDecUint(portStr)
	if !perr || port < 1 || port > 65535 {
		return "", newErr(1, "E_ARG", "dns_server port out of range 1..65535")
	}
	return net.JoinHostPort(host, strconv.FormatUint(port, 10)), nil
}

// validPath：D02 path 约束为 1–260 字符且非空；是否存在由读取分支判断。
func validPath(p string) bool { return p != "" && len(p) <= 260 }

// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
func usage() {
	fmt.Print("DoT (DNS over TLS) client channel + lab server (R-C2X-62, isolated lab only)\n" +
		"  --config <file>             JSON config (CLI > CSKF_* env > JSON > default)\n" +
		"  --mode <client|server|udp>  DoT client, DoT server, or plaintext UDP 53 lab responder (default client)\n" +
		"  --dot-host <host>           DoT host / listen host (default 127.0.0.1)\n" +
		"  --dot-port <port>           DoT port 1..65535 (default 853)\n" +
		"  --dot-timeout-ms <ms>       handshake/read/write timeout 100..60000 (default 3000)\n" +
		"  --dot-idle-s <sec>          idle connection close 1..600 (default 30)\n" +
		"  --domain <name>             test query domain (default lab.test)\n" +
		"  --dns-server <ip[:port]>    plaintext UDP 53 fallback target (default 127.0.0.1:53)\n" +
		"  --tls-ca <pem>              test CA PEM for client verification (default ./certs/ca.crt)\n" +
		"  --tls-cert <pem>            server certificate PEM (default ./certs/server.crt)\n" +
		"  --tls-key <pem>             server private key PEM (default ./certs/server.key)\n" +
		"  --log-level <LEVEL>         DEBUG|INFO|WARN|ERROR (default INFO)\n" +
		"  --qtype <both|A|TXT>        query types per round (default both)\n" +
		"  --rounds <n>                client query rounds 1..1000 (default 2)\n" +
		"  --gap-ms <ms>               delay between queries 0..600000 (default 0)\n" +
		"  --strict                    exit non-zero with DoT failure code after fallback\n" +
		"  --selftest                  validate config and TLS material only; no socket\n" +
		"  --help, -h                  print this message\n")
}
```
条件：见卡头前提；本段为纯内存字符串校验与用法输出，不读文件、不建连；`dns_server` 仅接受 IP 字面量加可选端口。
检测/噪声：无独立行为，随主流程（配置合并与自检）触发；不产生网络、文件或系统日志事件。

### 5. 命令行参数解析

本段由 `parseArgs` 顺序解析命令行：`--help` 直接打印用法并退出 0；`--selftest`、`--strict` 为无值开关；`--config` 与文本/数值占位符选项写入 CLI 字段表；`--mode`、`--qtype`、`--rounds`、`--gap-ms` 写入命令行专有项；未知参数、缺值与数值越界返回 `E_ARG`。

```go
// DoT客户端通道.go 第 5/16 段：命令行参数解析
// parseArgs：解析 argv 为字符串字段表与命令行专有项；未知参数、缺值或数值越界返回 E_ARG(1)。
func parseArgs(argv []string) (map[string]string, *Config, *cardError) {
	cli := make(map[string]string)
	cfg := &Config{Mode: "client", QTypes: []string{"A", "TXT"}, Rounds: 2, GapMs: 0}
	// 键名映射表：选项名与 JSON 字段名一致，便于 resolveConfig 统一按四层合并
	keyOf := map[string]string{
		"--dot-host": "dot_host", "--dot-port": "dot_port",
		"--dot-timeout-ms": "dot_timeout_ms", "--dot-idle-s": "dot_idle_s",
		"--domain": "domain", "--dns-server": "dns_server",
		"--tls-ca": "tls_ca", "--tls-cert": "tls_cert",
		"--tls-key": "tls_key", "--log-level": "log_level",
	}
	for i := 0; i < len(argv); i++ {
		a := argv[i]
		// 帮助路径不进入配置与 TLS 校验，直接打印用法并退出 0
		if a == "--help" || a == "-h" {
			usage()
			os.Exit(0)
		}
		// 无值开关单独处理，不消耗下一个参数
		if a == "--selftest" {
			cfg.Selftest = true
			continue
		}
		if a == "--strict" {
			cfg.Strict = true
			continue
		}
		// 其余选项都必须带值；缺值立即按参数错误返回
		if i+1 >= len(argv) {
			return cli, cfg, newErr(1, "E_ARG", "missing value for "+a)
		}
		v := argv[i+1]
		i++
		switch a {
		case "--config":
			// 显式配置路径缺失时按 E_ARG 退出，同时决定是否跳过默认文件层
			cfg.ConfigPath = v
			cfg.Explicit = true
		case "--mode":
			cfg.Mode = v
		case "--qtype":
			// qtype 只接受 both/A/TXT（大小写不敏感），本卡命令行专有
			switch strings.ToUpper(v) {
			case "BOTH":
				cfg.QTypes = []string{"A", "TXT"}
			case "A":
				cfg.QTypes = []string{"A"}
			case "TXT":
				cfg.QTypes = []string{"TXT"}
			default:
				return cli, cfg, newErr(1, "E_ARG", "--qtype must be both|A|TXT")
			}
		case "--rounds":
			// 查询轮数 1..1000，越界或非十进制整数按 E_ARG
			n, ok := parseDecUint(v)
			if !ok || n < 1 || n > 1000 {
				return cli, cfg, newErr(1, "E_ARG", "--rounds out of range 1..1000")
			}
			cfg.Rounds = int(n)
		case "--gap-ms":
			// 查询间隔 0..600000 ms，用于观察空闲关闭与重连
			n, ok := parseDecUint(v)
			if !ok || n > 600000 {
				return cli, cfg, newErr(1, "E_ARG", "--gap-ms out of range 0..600000")
			}
			cfg.GapMs = int(n)
		default:
			// 占位符类选项进入 CLI 字段表，类型与范围在 resolveConfig 统一校验
			if key, ok := keyOf[a]; ok {
				cli[key] = v
			} else {
				// 未知参数直接拒绝，避免拼写错误被静默忽略
				return cli, cfg, newErr(1, "E_ARG", "unknown option "+a)
			}
		}
	}
	return cli, cfg, nil
}
```
条件：见卡头前提；本段只读 `argv` 与进程内存，不读配置、不建连；`--help` 打印用法后以 0 退出，非法参数统一在 `main` 记 `fatal`。
检测/噪声：无独立网络或系统改动；命令行参数可能出现在进程创建事件（Sysmon 1、安全日志 4688）中，靶场命令行不应携带真实凭据或密钥。

### 6. 四层配置合并与统一校验

本段实现 `resolveString`、`resolveUint` 与 `resolveConfig`：按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并所有占位符，统一校验主机、域名、端口、超时、空闲时间、路径与日志级别，未知 JSON 字段忽略并记一次 `WARN`（不打印字段值）。

```go
// DoT客户端通道.go 第 6/16 段：四层配置合并与统一校验
// resolveString：按 命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值 合并字符串占位符。
func resolveString(cli map[string]string, js map[string]json.RawMessage, key, env, def string) (string, *cardError) {
	// 命令行与 JSON 键名一致，最优先
	if v, ok := cli[key]; ok {
		return v, nil
	}
	// 环境变量非空才覆盖下层
	if v := os.Getenv(env); v != "" {
		return v, nil
	}
	// JSON 字段存在时必须是字符串，类型不符归 E_VERIFY(3)
	if raw, ok := js[key]; ok {
		s, ok2 := rawString(raw)
		if !ok2 {
			return "", newErr(3, "E_VERIFY", key+" must be a JSON string")
		}
		return s, nil
	}
	return def, nil
}

// resolveUint：按四层优先级合并无符号整数；CLI 非法归 E_ARG(1)，环境变量/JSON/类型错误归 E_VERIFY(3)。
func resolveUint(cli map[string]string, js map[string]json.RawMessage, key, env string, def uint64) (uint64, *cardError) {
	// CLI 数值语法错误按参数错误处理
	if v, ok := cli[key]; ok {
		u, ok2 := parseDecUint(v)
		if !ok2 {
			return 0, newErr(1, "E_ARG", "invalid integer for "+key)
		}
		return u, nil
	}
	// 环境变量 CSKF_* 数值解析失败按 D02 归 E_VERIFY
	if v := os.Getenv(env); v != "" {
		u, ok2 := parseDecUint(v)
		if !ok2 {
			return 0, newErr(3, "E_VERIFY", "invalid integer in "+env)
		}
		return u, nil
	}
	// JSON 数字必须是严格无符号十进制整数，字符串数字与浮点均拒绝
	if raw, ok := js[key]; ok {
		u, ok2 := rawUint(raw)
		if !ok2 {
			return 0, newErr(3, "E_VERIFY", key+" must be an unsigned integer")
		}
		return u, nil
	}
	return def, nil
}

// resolveConfig：解析命令行、读取 JSON 与环境变量、按四层合并并校验格式与范围；返回配置与错误。
func resolveConfig(argv []string) (*Config, *cardError) {
	// 第一步解析命令行；--help 会在此直接退出 0
	cli, cfg, cerr := parseArgs(argv)
	if cerr != nil {
		return cfg, cerr
	}
	// 配置路径优先级：--config > CSKF_CONFIG > 默认 ./cskf.json
	if !cfg.Explicit {
		if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
			cfg.ConfigPath = envCfg
			cfg.Explicit = true
		}
	}
	if cfg.ConfigPath == "" {
		cfg.ConfigPath = defaultConfigPath
	}
	// 读取文件层：默认路径不存在时返回 nil map 继续使用环境变量与默认值
	js, lerr := loadConfigFile(cfg.ConfigPath, cfg.Explicit)
	if lerr != nil {
		return cfg, lerr
	}
	// 读取各文本占位符并按优先级合并
	host, e := resolveString(cli, js, "dot_host", "CSKF_DOT_HOST", defaultDotHost)
	if e != nil {
		return cfg, e
	}
	domain, e := resolveString(cli, js, "domain", "CSKF_DOMAIN", defaultDomain)
	if e != nil {
		return cfg, e
	}
	dnsServer, e := resolveString(cli, js, "dns_server", "CSKF_DNS_SERVER", defaultDNSServer)
	if e != nil {
		return cfg, e
	}
	caPath, e := resolveString(cli, js, "tls_ca", "CSKF_TLS_CA", defaultTLSCA)
	if e != nil {
		return cfg, e
	}
	certPath, e := resolveString(cli, js, "tls_cert", "CSKF_TLS_CERT", defaultTLSCert)
	if e != nil {
		return cfg, e
	}
	keyPath, e := resolveString(cli, js, "tls_key", "CSKF_TLS_KEY", defaultTLSKey)
	if e != nil {
		return cfg, e
	}
	logLv, e := resolveString(cli, js, "log_level", "CSKF_LOG_LEVEL", defaultLogLevel)
	if e != nil {
		return cfg, e
	}
	// 读取数值占位符；默认值来自包级变量，以 uint64 传入合并函数
	port, e := resolveUint(cli, js, "dot_port", "CSKF_DOT_PORT", uint64(defaultDotPort))
	if e != nil {
		return cfg, e
	}
	timeoutMs, e := resolveUint(cli, js, "dot_timeout_ms", "CSKF_DOT_TIMEOUT_MS", uint64(defaultDotTimeoutMs))
	if e != nil {
		return cfg, e
	}
	idleS, e := resolveUint(cli, js, "dot_idle_s", "CSKF_DOT_IDLE_S", uint64(defaultDotIdleS))
	if e != nil {
		return cfg, e
	}
	// 合并后统一做格式、枚举与范围校验，非法值按 E_ARG(1) 拒绝
	if !validHost(host) {
		return cfg, newErr(1, "E_ARG", "dot_host format invalid")
	}
	if port < 1 || port > 65535 {
		return cfg, newErr(1, "E_ARG", "dot_port out of range 1..65535")
	}
	if timeoutMs < 100 || timeoutMs > 60000 {
		return cfg, newErr(1, "E_ARG", "dot_timeout_ms out of range 100..60000")
	}
	if idleS < 1 || idleS > 600 {
		return cfg, newErr(1, "E_ARG", "dot_idle_s out of range 1..600")
	}
	if !validDomain(domain) {
		return cfg, newErr(1, "E_ARG", "domain must be lowercase FQDN in reserved test domain")
	}
	normDNS, nerr := normalizeDNSServer(dnsServer)
	if nerr != nil {
		return cfg, nerr
	}
	if !validPath(caPath) || !validPath(certPath) || !validPath(keyPath) {
		return cfg, newErr(1, "E_ARG", "TLS file path must be 1..260 characters")
	}
	if cfg.Mode != "client" && cfg.Mode != "server" && cfg.Mode != "udp" {
		return cfg, newErr(1, "E_ARG", "mode must be client|server|udp")
	}
	if levelOf(logLv) < 0 {
		return cfg, newErr(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
	}
	// 写入最终配置值
	cfg.DotHost = host
	cfg.DotPort = uint16(port)
	cfg.DotTimeoutMs = uint32(timeoutMs)
	cfg.DotIdleS = uint32(idleS)
	cfg.Domain = domain
	cfg.DNSServer = normDNS
	cfg.TLSCA = caPath
	cfg.TLSCert = certPath
	cfg.TLSKey = keyPath
	cfg.LogLevel = logLv
	// 未知 JSON 字段忽略但记一次 WARN，不打印字段名与值
	known := map[string]bool{"dot_host": true, "dot_port": true, "dot_timeout_ms": true,
		"dot_idle_s": true, "domain": true, "dns_server": true, "tls_ca": true,
		"tls_cert": true, "tls_key": true, "log_level": true}
	unknown := 0
	for k := range js {
		if !known[k] {
			unknown++
		}
	}
	if unknown > 0 {
		logEvent(componentFor(cfg), "WARN", "config.unknown_fields", 0,
			fmt.Sprintf("ignored %d unknown config field(s)", unknown), "", "", -1, -1)
	}
	return cfg, nil
}
```
条件：见卡头前提；本段只读参数、环境变量与可选 JSON 文件，不访问网络与证书文件；默认 `./cskf.json` 不存在时跳过文件层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1，拒绝访问退出 4。
检测/噪声：无非网络行为；环境变量只在当前进程内读取，不写用户级/系统级环境；`config.unknown_fields` 仅含未知字段数量，不输出字段名与值。

### 7. DNS 名称编解码、查询构造与响应校验

本段提供 DoT 共用的 DNS 底层原语：`encodeDNSName`/`decodeDNSName` 处理标签与压缩指针并有跳转次数与长度上限，`buildDNSQuery` 构造带可选 EDNS0 OPT 的查询，`validateDNSResponse` 检查 ID/QR/TC 并把 RCODE 映射为 D02 短码，`summarizeAnswers` 生成日志短摘要。

```go
// DoT客户端通道.go 第 7/16 段：DNS 名称编解码、查询构造与响应校验
// encodeDNSName：把域名转为 RFC 1035 线缆格式（每标签 1 字节长度 + 内容 + 结束 0 字节）；空域名编码为根。
func encodeDNSName(name string) ([]byte, *cardError) {
	trimmed := strings.TrimSuffix(name, ".")
	if trimmed == "" {
		// 根域名只有一个 0 长度标签
		return []byte{0}, nil
	}
	out := make([]byte, 0, len(trimmed)+2)
	for _, label := range strings.Split(trimmed, ".") {
		// 单标签 1–63 字节；超长或空标签不符合 RFC 1035
		if len(label) == 0 || len(label) > 63 {
			return nil, newErr(1, "E_ARG", "invalid DNS label length")
		}
		out = append(out, byte(len(label)))
		out = append(out, label...)
	}
	out = append(out, 0)
	// 线缆名称总长不超过 255 字节
	if len(out) > 255 {
		return nil, newErr(1, "E_ARG", "DNS name exceeds 255 wire bytes")
	}
	return out, nil
}

// decodeDNSName：从 msg 的 off 处解码域名并解析压缩指针，返回文本名与原始流中名称结束偏移；限制跳转次数防指针环。
func decodeDNSName(msg []byte, off int) (string, int, *cardError) {
	if off < 0 || off >= len(msg) {
		return "", 0, newErr(3, "E_FRAME", "DNS name offset out of bounds")
	}
	var sb strings.Builder
	end := -1  // 首次遇到指针或结束标签时的流内下一偏移
	jumps := 0 // 压缩指针最多跳转 16 次
	total := 0 // 展开后线缆长度预算 255
	for {
		if off >= len(msg) {
			return "", 0, newErr(3, "E_FRAME", "truncated DNS name")
		}
		l := int(msg[off])
		// 0 长度标签结束名称
		if l == 0 {
			if end < 0 {
				end = off + 1
			}
			break
		}
		// 高两位 11 表示 14 位压缩指针（偏移为后两字节低 14 位）
		if l&0xC0 == 0xC0 {
			if off+1 >= len(msg) {
				return "", 0, newErr(3, "E_FRAME", "truncated DNS compression pointer")
			}
			if end < 0 {
				end = off + 2
			}
			jumps++
			if jumps > 16 {
				return "", 0, newErr(3, "E_FRAME", "DNS compression pointer loop")
			}
			ptr := int(binary.BigEndian.Uint16(msg[off:off+2]) & 0x3FFF)
			if ptr >= len(msg) {
				return "", 0, newErr(3, "E_FRAME", "DNS compression pointer out of bounds")
			}
			off = ptr
			continue
		}
		// 其他高两位组合为保留位，按非法报文拒绝
		if l&0xC0 != 0 {
			return "", 0, newErr(3, "E_FRAME", "reserved DNS label bits")
		}
		// 标签内容必须完整落在消息内
		if off+1+l > len(msg) {
			return "", 0, newErr(3, "E_FRAME", "DNS label exceeds message")
		}
		total += l + 1
		if total > 255 {
			return "", 0, newErr(3, "E_FRAME", "DNS name exceeds 255 wire bytes")
		}
		if sb.Len() > 0 {
			sb.WriteByte('.')
		}
		sb.Write(msg[off+1 : off+1+l])
		off += 1 + l
	}
	if total == 0 {
		return ".", end, nil
	}
	return sb.String(), end, nil
}

// buildDNSQuery：构造带可选 EDNS0（OPT，UDPsize 4096）的 DNS 查询报文；DoT 用 ID=0，明文 UDP 回退用随机 ID。
func buildDNSQuery(qname string, qtype uint16, id uint16, edns bool) ([]byte, *cardError) {
	wire, err := encodeDNSName(qname)
	if err != nil {
		return nil, err
	}
	msg := make([]byte, 12)
	// Header：ID、RD=1（0x0100）、QDCOUNT=1，其余计数默认 0
	binary.BigEndian.PutUint16(msg[0:2], id)
	binary.BigEndian.PutUint16(msg[2:4], 0x0100)
	binary.BigEndian.PutUint16(msg[4:6], 1)
	if edns {
		// ARCOUNT=1 表示附加区有一条 OPT 记录
		binary.BigEndian.PutUint16(msg[10:12], 1)
	}
	msg = append(msg, wire...)
	// QTYPE 与 QCLASS(IN=1)
	msg = append(msg, byte(qtype>>8), byte(qtype), 0x00, 0x01)
	if edns {
		// OPT RR：根名 00、TYPE=41、CLASS=4096(0x1000)、TTL=0、RDLENGTH=0
		msg = append(msg, 0x00, 0x00, 0x29, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00)
	}
	if len(msg) > maxDNSMsgLen {
		return nil, newErr(3, "E_FRAME", "DNS query exceeds 65535 bytes")
	}
	return msg, nil
}

// validateDNSResponse：校验响应 ID/QR/TC 与 RCODE，并映射到 D02 短码；RCODE 0/3 视为可接受应答。
func validateDNSResponse(resp *dnsResponse, expectedID uint16) (int, string, *cardError) {
	// 响应 ID 必须与查询一致（DoT 恒为 0，UDP 回退为随机 ID）
	if resp.ID != expectedID {
		return 3, "E_FRAME", newErr(3, "E_FRAME",
			fmt.Sprintf("DNS ID mismatch: got %d want %d", resp.ID, expectedID))
	}
	// QR 位必须为 1，否则不是响应
	if resp.Flags&0x8000 == 0 {
		return 3, "E_FRAME", newErr(3, "E_FRAME", "DNS packet has QR=0")
	}
	// TC 位在 TLS/TCP 长度前缀承载下不应出现（长度可到 65535），置位按格式异常
	if resp.Flags&0x0200 != 0 {
		return 3, "E_FRAME", newErr(3, "E_FRAME", "DNS response has TC=1 over stream transport")
	}
	switch resp.Rcode {
	case 0, 3:
		// NOERROR 与 NXDOMAIN 都是完整 DNS 应答，传输成功
		return 0, "E_OK", nil
	case 2:
		// SERVFAIL 映射为远端不可用
		return 2, "E_INTERNAL", newErr(2, "E_INTERNAL", "DNS SERVFAIL")
	case 4:
		// NOTIMP 映射为类型/能力不支持
		return 3, "E_TYPE", newErr(3, "E_TYPE", "DNS NOTIMP")
	case 5:
		// REFUSED 映射为权限拒绝
		return 4, "E_PERM", newErr(4, "E_PERM", "DNS REFUSED")
	default:
		return 3, "E_FRAME", newErr(3, "E_FRAME", fmt.Sprintf("DNS rcode=%d", resp.Rcode))
	}
}

// summarizeAnswers：把解析出的 A/TXT 记录汇总成单行短文本供日志 msg 使用，并截断避免超 256 字节。
func summarizeAnswers(resp *dnsResponse) string {
	var aVals, txtVals []string
	for _, ans := range resp.Answers {
		switch ans.Type {
		case 1:
			aVals = append(aVals, ans.A)
		case 16:
			// TXT 多字符串按 RFC 1035 顺序拼接为一条记录
			txtVals = append(txtVals, strings.Join(ans.TXT, ""))
		}
	}
	return fmt.Sprintf("rcode=%d A=%d[%s] TXT=%d[%s] edns=%v",
		resp.Rcode, len(aVals), truncateUTF8(strings.Join(aVals, ","), 48),
		len(txtVals), truncateUTF8(strings.Join(txtVals, ","), 96), resp.EDNS)
}
```
条件：见卡头前提；本段为纯内存编解码与校验，查询仅支持 A/TXT 与 IN 类；域名长度、标签长度与压缩指针均按 RFC 1035 上限检查。
检测/噪声：无独立网络行为，随主流程（客户端查询与服务端应答）触发；本段不打开套接字、不写文件。

### 8. DNS 响应报文的解析

本段定义 `dnsAnswer`、`dnsResponse`、`rawRR` 并实现 `parseRawRR`、`parseAnswerRR`、`parseDNSMessage`：解析头计数、跳过 Question、收集答案区 A（4 字节）与 TXT（多个长度前缀字符串），识别附加区 OPT 并合并扩展 RCODE，要求报文无尾随字节。

```go
// DoT客户端通道.go 第 8/16 段：DNS 响应报文的解析
// dnsAnswer：解析后的单条答案记录；Type=1 时填 A，Type=16 时 TXT 为按序字符串切片。
type dnsAnswer struct {
	Name  string
	Type  uint16
	Class uint16
	TTL   uint32
	A     string
	TXT   []string
}

// dnsResponse：解析后的 DNS 响应摘要，保留计数、RCODE、答案与 EDNS0 信息。
type dnsResponse struct {
	ID          uint16
	Flags       uint16
	Rcode       int
	QDCount     int
	ANCount     int
	NSCount     int
	ARCount     int
	Answers     []dnsAnswer
	EDNS        bool
	EDNSUDPSize uint16
	EDNSVersion uint8
}

// rawRR：一条未按类型解释的资源记录与其在报文中的区间；rdata 引用原始报文字节。
type rawRR struct {
	name          string
	rtype, rclass uint16
	ttl           uint32
	rdata         []byte
}

// parseRawRR：解析一条 RR 的名称、类型、类、TTL、RDATA 长度与范围，所有偏移都做越界检查。
func parseRawRR(msg []byte, off int) (rawRR, int, *cardError) {
	name, next, err := decodeDNSName(msg, off)
	if err != nil {
		return rawRR{}, 0, err
	}
	// 固定头 10 字节：TYPE(2)+CLASS(2)+TTL(4)+RDLENGTH(2)
	if next+10 > len(msg) {
		return rawRR{}, 0, newErr(3, "E_FRAME", "truncated RR header")
	}
	rr := rawRR{name: name}
	rr.rtype = binary.BigEndian.Uint16(msg[next : next+2])
	rr.rclass = binary.BigEndian.Uint16(msg[next+2 : next+4])
	rr.ttl = binary.BigEndian.Uint32(msg[next+4 : next+8])
	rdlen := int(binary.BigEndian.Uint16(msg[next+8 : next+10]))
	start := next + 10
	// RDATA 必须完整落在报文内
	if start+rdlen > len(msg) {
		return rawRR{}, 0, newErr(3, "E_FRAME", "RR rdata exceeds message")
	}
	rr.rdata = msg[start : start+rdlen]
	return rr, start + rdlen, nil
}

// parseAnswerRR：解析答案区 RR 并处理 A(1) 与 TXT(16) 的 RDATA；TXT 逐段读取长度前缀字符串。
func parseAnswerRR(msg []byte, off int) (*dnsAnswer, int, *cardError) {
	raw, next, err := parseRawRR(msg, off)
	if err != nil {
		return nil, 0, err
	}
	ans := &dnsAnswer{Name: raw.name, Type: raw.rtype, Class: raw.rclass, TTL: raw.ttl}
	switch raw.rtype {
	case 1:
		// A 记录 RDATA 恰为 4 字节 IPv4 地址
		if len(raw.rdata) != 4 {
			return nil, 0, newErr(3, "E_FRAME", "A record rdata length is not 4")
		}
		ans.A = net.IP(raw.rdata).String()
	case 16:
		// TXT RDATA 由若干 [长度 1 字节][内容] 的字符传组成
		i := 0
		for i < len(raw.rdata) {
			l := int(raw.rdata[i])
			i++
			if i+l > len(raw.rdata) {
				return nil, 0, newErr(3, "E_FRAME", "TXT character-string exceeds rdata")
			}
			ans.TXT = append(ans.TXT, string(raw.rdata[i:i+l]))
			i += l
		}
	}
	return ans, next, nil
}

// parseDNSMessage：解析完整 DNS 响应（question + answer + authority + additional），合并 OPT 扩展 RCODE 并要求无尾随字节。
func parseDNSMessage(msg []byte) (*dnsResponse, *cardError) {
	if len(msg) < 12 {
		return nil, newErr(3, "E_FRAME", "DNS message shorter than 12 bytes")
	}
	r := &dnsResponse{}
	r.ID = binary.BigEndian.Uint16(msg[0:2])
	r.Flags = binary.BigEndian.Uint16(msg[2:4])
	qd := int(binary.BigEndian.Uint16(msg[4:6]))
	an := int(binary.BigEndian.Uint16(msg[6:8]))
	ns := int(binary.BigEndian.Uint16(msg[8:10]))
	ar := int(binary.BigEndian.Uint16(msg[10:12]))
	// 计数本身为 16 位字段，记录后逐区解析并检查偏移不越界
	r.QDCount, r.ANCount, r.NSCount, r.ARCount = qd, an, ns, ar
	r.Rcode = int(r.Flags & 0x000F)
	off := 12
	for i := 0; i < qd; i++ {
		// Question 为 QNAME + QTYPE + QCLASS，跳过时仍需校验长度
		_, next, err := decodeDNSName(msg, off)
		if err != nil {
			return nil, err
		}
		if next+4 > len(msg) {
			return nil, newErr(3, "E_FRAME", "truncated question")
		}
		off = next + 4
	}
	for i := 0; i < an; i++ {
		// 答案区逐条解析 A/TXT（其他类型保留 Type 与空 RDATA 摘要）
		ans, next, err := parseAnswerRR(msg, off)
		if err != nil {
			return nil, err
		}
		r.Answers = append(r.Answers, *ans)
		off = next
	}
	for i := 0; i < ns; i++ {
		// 授权区只校验 RR 结构并跳过，不计入答案
		_, next, err := parseRawRR(msg, off)
		if err != nil {
			return nil, err
		}
		off = next
	}
	extRcode := 0
	for i := 0; i < ar; i++ {
		// 附加区识别 OPT(41)：CLASS 为 UDP 载荷大小，TTL 含扩展 RCODE/版本/标志
		raw, next, err := parseRawRR(msg, off)
		if err != nil {
			return nil, err
		}
		if raw.rtype == 41 {
			r.EDNS = true
			r.EDNSUDPSize = raw.rclass
			r.EDNSVersion = uint8((raw.ttl >> 16) & 0xFF)
			extRcode = int((raw.ttl >> 24) & 0xFF)
		}
		off = next
	}
	// 报文必须恰好消费完毕，多余字节判格式异常
	if off != len(msg) {
		return nil, newErr(3, "E_FRAME", "trailing bytes after DNS message")
	}
	// 扩展 RCODE 高 8 位与头低 4 位拼接成 12 位 RCODE
	if extRcode != 0 {
		r.Rcode = (extRcode << 4) | r.Rcode
	}
	return r, nil
}
```
条件：见卡头前提；本段只解析本卡服务端与靶场解析器返回的 DNS 报文；压缩指针最多跳转 16 次，报文长度与 RR 边界逐项检查，异常统一归 `E_FRAME`(3)。
检测/噪声：无独立行为，随主流程（DoT 查询响应与 UDP 回退响应解析）触发；纯内存解析，不产生网络或文件事件。

### 9. 服务端查询解析与 A/TXT 应答构造

本段实现服务端侧查询处理：`parseDNSQuery` 校验 QR=0、Opcode=0、单问题、无答案/授权区、附加区仅允许 EDNS0 version 0 的 OPT 且无尾随字节；`buildDNSResponse` 对 `<DNS_DOMAIN>` 及其子域回 A（`127.0.0.1`）或 TXT（`cskf-lab-dot-ok`），其他名字回 NXDOMAIN，其他 QTYPE 回 NOTIMP，并在查询带 OPT 时回显 OPT（UDP 载荷 4096）。

```go
// DoT客户端通道.go 第 9/16 段：服务端查询解析与 A/TXT 应答构造
// dnsQuery：服务端解析后的查询摘要，包含 ID、问题与 EDNS0 标记。
type dnsQuery struct {
	ID      uint16
	Flags   uint16
	Name    string
	QType   uint16
	QClass  uint16
	EDNS    bool
	UDPSize uint16
}

// parseDNSQuery：严格解析客户端查询（QR=0、Opcode=0、QDCOUNT=1、AN/NS=0、附加区只允许一条 OPT），拒绝尾随字节。
func parseDNSQuery(raw []byte) (*dnsQuery, *cardError) {
	if len(raw) < 12 {
		return nil, newErr(3, "E_FRAME", "DNS query shorter than 12 bytes")
	}
	id := binary.BigEndian.Uint16(raw[0:2])
	flags := binary.BigEndian.Uint16(raw[2:4])
	qd := binary.BigEndian.Uint16(raw[4:6])
	an := binary.BigEndian.Uint16(raw[6:8])
	ns := binary.BigEndian.Uint16(raw[8:10])
	ar := binary.BigEndian.Uint16(raw[10:12])
	// 查询必须是标准 QUERY（QR=0、Opcode=0），计数符合单问题形状
	if flags&0x8000 != 0 {
		return nil, newErr(3, "E_FRAME", "DNS query has QR=1")
	}
	if (flags>>11)&0xF != 0 {
		return nil, newErr(3, "E_FRAME", "unsupported DNS opcode")
	}
	if qd != 1 || an != 0 || ns != 0 || ar > 1 {
		return nil, newErr(3, "E_FRAME", "unexpected DNS query counts")
	}
	name, off, err := decodeDNSName(raw, 12)
	if err != nil {
		return nil, err
	}
	if off+4 > len(raw) {
		return nil, newErr(3, "E_FRAME", "truncated question")
	}
	qtype := binary.BigEndian.Uint16(raw[off : off+2])
	qclass := binary.BigEndian.Uint16(raw[off+2 : off+4])
	off += 4
	edns := false
	udpsize := uint16(0)
	for i := 0; i < int(ar); i++ {
		// 附加区只接受 OPT(41)，其他 RR 视为不支持的查询形状
		rawRR, next, perr := parseRawRR(raw, off)
		if perr != nil {
			return nil, perr
		}
		if rawRR.rtype != 41 {
			return nil, newErr(3, "E_FRAME", "unexpected additional RR in query")
		}
		// EDNS version 必须为 0（RFC 6891），非 0 不支持的版本按格式异常拒绝
		if (rawRR.ttl>>16)&0xFF != 0 {
			return nil, newErr(3, "E_FRAME", "unsupported EDNS version")
		}
		edns = true
		udpsize = rawRR.rclass
		off = next
	}
	if off != len(raw) {
		return nil, newErr(3, "E_FRAME", "trailing bytes after DNS query")
	}
	return &dnsQuery{ID: id, Flags: flags, Name: name, QType: qtype, QClass: qclass,
		EDNS: edns, UDPSize: udpsize}, nil
}

// buildDNSResponse：为隔离靶场生成 A(127.0.0.1)/TXT(cskf-lab-dot-ok) 应答；域名不匹配回 NXDOMAIN，其他 QTYPE 回 NOTIMP。
func buildDNSResponse(cfg *Config, q *dnsQuery) ([]byte, *cardError) {
	// 先决定 RCODE 与答案区；默认 NOERROR 且无答案
	rcode := 0
	answers := make([][]byte, 0, 1)
	if q.QClass != 1 {
		rcode = 5 // 非 IN 类回 REFUSED
	}
	if rcode == 0 {
		n := strings.ToLower(q.Name)
		// 仅回答 <DNS_DOMAIN> 及其子域，其他名字回 NXDOMAIN
		if n != cfg.Domain && !strings.HasSuffix(n, "."+cfg.Domain) {
			rcode = 3
		}
	}
	if rcode == 0 {
		// 答案 owner 使用压缩指针 0xC00C 指向偏移 12 的 Question 名
		switch q.QType {
		case 1:
			// A 记录：TYPE=1、CLASS=IN、TTL=0、RDLENGTH=4、127.0.0.1
			answers = append(answers, []byte{
				0xC0, 0x0C, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00,
				0x00, 0x04, 0x7F, 0x00, 0x00, 0x01,
			})
		case 16:
			// TXT 记录：单条字符传，内容为固定测试标记
			txt := []byte("cskf-lab-dot-ok")
			rdata := append([]byte{byte(len(txt))}, txt...)
			rr := []byte{0xC0, 0x0C, 0x00, 0x10, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00,
				byte(len(rdata) >> 8), byte(len(rdata))}
			rr = append(rr, rdata...)
			answers = append(answers, rr)
		default:
			rcode = 4 // 仅支持 A/TXT，其他类型回 NOTIMP
		}
	}
	qwire, qerr := encodeDNSName(q.Name)
	if qerr != nil {
		return nil, newErr(3, "E_FRAME", "cannot encode question name in response")
	}
	msg := make([]byte, 12)
	binary.BigEndian.PutUint16(msg[0:2], q.ID)
	// Flags：QR=1(0x8000) + AA=1(0x0400) + 复制查询 RD 位 + RCODE 低 4 位
	flags := uint16(0x8400) | (q.Flags & 0x0100) | uint16(rcode&0x0F)
	binary.BigEndian.PutUint16(msg[2:4], flags)
	binary.BigEndian.PutUint16(msg[4:6], 1)
	binary.BigEndian.PutUint16(msg[6:8], uint16(len(answers)))
	binary.BigEndian.PutUint16(msg[8:10], 0)
	arCount := uint16(0)
	if q.EDNS {
		arCount = 1
	}
	binary.BigEndian.PutUint16(msg[10:12], arCount)
	msg = append(msg, qwire...)
	// 回显 QTYPE 与 QCLASS，使 owner 压缩指针 0xC00C 指向偏移 12 的 Question 名
	msg = append(msg, byte(q.QType>>8), byte(q.QType), byte(q.QClass>>8), byte(q.QClass))
	for _, rr := range answers {
		msg = append(msg, rr...)
	}
	if q.EDNS {
		// 查询带 OPT 时响应也带 OPT，声明本服务端 UDPSize=4096（0x1000）
		msg = append(msg, 0x00, 0x00, 0x29, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00)
	}
	if len(msg) > maxDNSMsgLen {
		return nil, newErr(3, "E_FRAME", "DNS response exceeds 65535 bytes")
	}
	return msg, nil
}
```
条件：见卡头前提；本段仅在 `--mode server`/`--mode udp` 的隔离靶场应答中使用；域名后缀与 A/TXT 内容均为测试占位，TTL=0 不产生缓存。
检测/噪声：无独立行为，随服务端/回退模拟端收到查询触发；应答只含 127.0.0.1 与固定测试 TXT，不递归解析、不访问外部网络。

### 10. 客户端 TLS 配置、连接状态与握手

本段实现客户端连接准备：`loadClientTLSConfig` 读取 `<TLS_CA>` 构建独占信任池并生成 `ServerName=<DOT_HOST>`、`NextProtos=["dot"]` 的 TLS 配置；`dotTransport` 保存复用连接与空闲时间；`dial` 以 `<DOT_TIMEOUT_MS>` 约束 TCP 建连与 TLS 握手并核对 ALPN；`ensureConn` 在空闲达到 `<DOT_IDLE_S>` 时先关闭再重连。

```go
// DoT客户端通道.go 第 10/16 段：客户端 TLS 配置、连接状态与握手
// loadClientTLSConfig：读取 <TLS_CA> 构建独占信任池，并生成 ServerName=<DOT_HOST>、ALPN "dot" 的客户端 TLS 配置。
func loadClientTLSConfig(cfg *Config) (*tls.Config, *cardError) {
	pemData, err := os.ReadFile(cfg.TLSCA)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, newErr(1, "E_ARG", "TLS CA file not found: "+cfg.TLSCA)
		}
		if os.IsPermission(err) {
			return nil, newErr(4, "E_PERM", "TLS CA read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "TLS CA read failed")
	}
	pool := x509.NewCertPool()
	// 只信任 <TLS_CA> 中的测试 CA，不加载系统公共信任库，保证靶场可复现
	if !pool.AppendCertsFromPEM(pemData) {
		return nil, newErr(3, "E_VERIFY", "TLS CA contains no valid PEM certificate")
	}
	return &tls.Config{
		RootCAs:    pool,
		ServerName: cfg.DotHost,    // 与证书 SAN 比对的主机名/IP
		NextProtos: []string{"dot"}, // RFC 8310 约定的 DoT ALPN 标识
		MinVersion: tls.VersionTLS12,
	}, nil
}

// dotTransport：客户端 DoT 连接状态；复用 TLS 连接并在空闲超过 <DOT_IDLE_S> 时关闭，失败后粘性回退明文 DNS。
type dotTransport struct {
	cfg           *Config
	tlsConfig     *tls.Config
	conn          *tls.Conn // 当前复用的 TLS 连接，nil 表示未连接或已关闭
	lastUsed      time.Time // 最近一次成功完成查询的时间，用于空闲判断
	remote        string    // <DOT_HOST>:<DOT_PORT> 文本
	fallback      bool      // 一旦 DoT 失败即粘性回退普通 DNS
	lastFailCode  int       // 最近一次触发降级的退出码分类（2 或 3）
	lastFailShort string    // 最近一次触发降级的短码（E_VERIFY/E_TIMEOUT/E_NET）
	lastFailErr   string    // 最近一次触发降级的原因文本（供日志）
	dotOK         int       // 经 DoT 成功的查询数
	fallbackOK    int       // 经 UDP 53 回退成功的查询数
}

// addr：返回 DoT 目标 host:port 文本；IPv6 自动加方括号。
func (t *dotTransport) addr() string {
	return net.JoinHostPort(t.cfg.DotHost, strconv.Itoa(int(t.cfg.DotPort)))
}

// closeConn：关闭当前 TLS 连接并清空句柄，后续查询按需重连；不记日志，由调用方记具体事件。
func (t *dotTransport) closeConn() {
	if t.conn != nil {
		_ = t.conn.Close()
		t.conn = nil
	}
}

// dial：TCP 连接 <DOT_HOST>:<DOT_PORT> 后完成带超时的 TLS 握手并核对 ALPN；失败时关闭底层连接并归类错误。
func (t *dotTransport) dial() (int, string, error) {
	timeout := time.Duration(t.cfg.DotTimeoutMs) * time.Millisecond
	start := time.Now()
	addr := t.addr()
	// net.Dialer.Timeout 限制 TCP 建连时间，覆盖连接被拒/防火墙丢包导致的等待
	d := net.Dialer{Timeout: timeout}
	rawConn, err := d.Dial("tcp", addr)
	if err != nil {
		code, short := classifyNetError(err)
		logEvent(componentClient, "WARN", "dot.conn.dial_failed", code,
			"TCP connect to DoT server failed", short+": "+err.Error(), addr, -1,
			int(time.Since(start).Milliseconds()))
		return code, short, err
	}
	// 在 TCP 连接上手工完成 TLS 握手，便于精确控制握手超时与分类证书错误
	tc := tls.Client(rawConn, t.tlsConfig)
	_ = tc.SetDeadline(time.Now().Add(timeout))
	if herr := tc.Handshake(); herr != nil {
		_ = tc.Close()
		code, short := classifyTLSHandshakeError(herr)
		logEvent(componentClient, "WARN", "dot.conn.handshake_failed", code,
			"TLS handshake failed (certificate verify or timeout)", short+": "+herr.Error(),
			addr, -1, int(time.Since(start).Milliseconds()))
		return code, short, herr
	}
	// 握手成功后清除读写截止时间，后续每次查询再单独设置 <DOT_TIMEOUT_MS> 截止时间
	_ = tc.SetDeadline(time.Time{})
	state := tc.ConnectionState()
	// ALPN 协商结果：对端未配置时为空（允许），若返回非 "dot" 则说明协议不匹配
	if state.NegotiatedProtocol != "" && state.NegotiatedProtocol != "dot" {
		_ = tc.Close()
		err := fmt.Errorf("unexpected ALPN protocol %q", state.NegotiatedProtocol)
		logEvent(componentClient, "WARN", "dot.conn.handshake_failed", 3,
			"ALPN negotiation mismatch", "E_VERIFY: "+err.Error(), addr, -1,
			int(time.Since(start).Milliseconds()))
		return 3, "E_VERIFY", err
	}
	t.conn = tc
	t.lastUsed = time.Now()
	// 记录握手参数，便于与 Zeek ssl.log/抓包对齐
	msg := fmt.Sprintf("TLS handshake ok: version=%s alpn=%s sni=%s",
		tlsVersionName(state.Version), state.NegotiatedProtocol, t.cfg.DotHost)
	logEvent(componentClient, "INFO", "dot.conn.ready", 0, msg, "", addr, -1,
		int(time.Since(start).Milliseconds()))
	return 0, "E_OK", nil
}

// ensureConn：复用未超时空闲的连接；空闲达到 <DOT_IDLE_S> 时关闭并重连；当前无连接则直接建连。
func (t *dotTransport) ensureConn() (int, string, error) {
	if t.conn != nil {
		idle := time.Duration(t.cfg.DotIdleS) * time.Second
		elapsed := time.Since(t.lastUsed)
		// 空闲时间达到阈值：主动关闭旧 TLS 连接，日志记录空闲时长
		if elapsed >= idle {
			logEvent(componentClient, "INFO", "dot.conn.idle_close", 0,
				fmt.Sprintf("connection idle for %.1fs >= %ds; closing before next query",
					elapsed.Seconds(), t.cfg.DotIdleS), "", t.remote, -1,
				int(elapsed.Milliseconds()))
			t.closeConn()
		} else {
			// 未超时直接复用，不再发起 TCP/TLS 握手
			return 0, "E_OK", nil
		}
	}
	return t.dial()
}
```
条件：见卡头前提；本段另需 `<TLS_CA>` 存在且为有效 PEM、`<DOT_HOST>` 与测试证书 SAN 一致；客户端不提供跳过校验开关，握手或证书失败按 `E_TIMEOUT`/`E_VERIFY`/`E_NET` 归类。
检测/噪声：成功握手产生到 `<DOT_HOST>:<DOT_PORT>` 的 TCP 连接、TLS ClientHello/ServerHello 与 `dot.conn.ready`；空闲重连会在同一目标上产生新的 TCP/TLS 握手与 `dot.conn.idle_close` 日志。

### 11. 客户端长度前缀帧收发、降级标记与 UDP 53 回退

本段实现 DoT 流封装与回退：`exchange` 写入「2 字节大端长度 + DNS 报文」并按长度读满 body，失败时关闭连接；`markDowngrade` 记录降级短码与原因并把客户端置入粘性回退；`fallbackUDP` 用随机 ID 通过明文 UDP 53 重发同构查询，校验响应并写 `dns.fallback.used`。

```go
// DoT客户端通道.go 第 11/16 段：客户端长度前缀帧收发、降级标记与 UDP 53 回退
// writeAll：循环写完整个缓冲区；io.Writer 不保证一次写满，连接重置/超时错误原样返回。
func writeAll(w io.Writer, data []byte) error {
	for len(data) > 0 {
		n, err := w.Write(data)
		if err != nil {
			return err
		}
		// 防御 Writer 返回 0 字节且无错误导致死循环
		if n <= 0 {
			return io.ErrShortWrite
		}
		data = data[n:]
	}
	return nil
}

// exchange：写入「2 字节大端长度 + DNS 报文」并读回 2 字节长度与 body；失败时关闭连接以保证流边界不残留。
// 返回响应 body、耗时与错误分类；超时归 E_TIMEOUT，长度前缀为 0 或 body 不足 12 字节归 E_FRAME。
func (t *dotTransport) exchange(query []byte, qname string, qtype uint16) ([]byte, time.Duration, int, string, error) {
	timeout := time.Duration(t.cfg.DotTimeoutMs) * time.Millisecond
	// 每次查询都设置整体读写截止时间（DOT_TIMEOUT_MS），避免慢速对端长期占住连接
	_ = t.conn.SetDeadline(time.Now().Add(timeout))
	start := time.Now()
	// 组装 2 字节大端长度前缀 + DNS 报文；长度来自 buildDNSQuery 且不超过 65535
	frame := make([]byte, 2+len(query))
	binary.BigEndian.PutUint16(frame[0:2], uint16(len(query)))
	copy(frame[2:], query)
	if err := writeAll(t.conn, frame); err != nil {
		code, short := classifyNetError(err)
		t.closeConn()
		logEvent(componentClient, "WARN", "dot.query.send_failed", code,
			"write DNS frame over TLS failed", short+": "+err.Error(), t.remote, 0,
			int(time.Since(start).Milliseconds()))
		return nil, time.Since(start), code, short, err
	}
	// 发送成功后按 DEBUG 记录查询类型、名字、ID=0 与 EDNS0=4096；不打印报文内容
	logEvent(componentClient, "DEBUG", "dot.query.send", 0,
		fmt.Sprintf("query sent over DoT: qtype=%s name=%s id=0 edns=4096", qtypeName(qtype), qname),
		"", t.remote, len(frame), -1)
	// 先读 2 字节大端长度前缀
	var lenBuf [2]byte
	if _, err := io.ReadFull(t.conn, lenBuf[:]); err != nil {
		code, short := classifyNetError(err)
		t.closeConn()
		logEvent(componentClient, "WARN", "dot.query.recv_failed", code,
			"read DNS length prefix over TLS failed", short+": "+err.Error(), t.remote, 0,
			int(time.Since(start).Milliseconds()))
		return nil, time.Since(start), code, short, err
	}
	n := int(binary.BigEndian.Uint16(lenBuf[:]))
	// 长度 0 或不足 DNS 头部 12 字节按帧格式错误处理，关闭连接并退出流读取
	if n == 0 || n < 12 {
		t.closeConn()
		cerr := newErr(3, "E_FRAME", fmt.Sprintf("invalid DNS frame length %d over DoT", n))
		logEvent(componentClient, "ERROR", "dot.response.invalid", 3,
			"invalid DNS length prefix over DoT", cerr.Error(), t.remote, 0,
			int(time.Since(start).Milliseconds()))
		return nil, time.Since(start), 3, "E_FRAME", cerr
	}
	body := make([]byte, n)
	// 再读满 n 字节 DNS 报文 body
	if _, err := io.ReadFull(t.conn, body); err != nil {
		code, short := classifyNetError(err)
		t.closeConn()
		logEvent(componentClient, "WARN", "dot.query.recv_failed", code,
			"read DNS body over TLS failed", short+": "+err.Error(), t.remote, 0,
			int(time.Since(start).Milliseconds()))
		return nil, time.Since(start), code, short, err
	}
	// 成功读完一次查询响应：刷新复用时间并清除截止时间
	_ = t.conn.SetDeadline(time.Time{})
	t.lastUsed = time.Now()
	return body, time.Since(start), 0, "E_OK", nil
}

// markDowngrade：记录 DoT 失败原因并把客户端切换为粘性明文回退模式；后续查询不再尝试 DoT。
func (t *dotTransport) markDowngrade(code int, short string, err error, stage string) {
	t.fallback = true
	t.lastFailCode = code
	t.lastFailShort = short
	t.lastFailErr = err.Error()
	// 日志明确写出降级阶段与短码，便于与后续 UDP 53 明文流量关联
	logEvent(componentClient, "WARN", "dot.downgrade", code,
		fmt.Sprintf("DoT %s failed; closing connection and falling back to plaintext DNS over UDP 53", stage),
		short+": "+err.Error(), t.remote, -1, -1)
}

// qtypeName：把 QTYPE 数字转为日志可读名称，仅覆盖本卡使用的 A/TXT。
func qtypeName(qt uint16) string {
	switch qt {
	case 1:
		return "A"
	case 16:
		return "TXT"
	default:
		return strconv.Itoa(int(qt))
	}
}

// randUint16：用 crypto/rand 生成 1..65535 的 UDP 查询 ID，避免固定 ID 造成响应混淆。
func randUint16() uint16 {
	var b [2]byte
	// crypto/rand 失败时退化为固定值 1，仅用于回退测试，不用于安全标识
	if _, err := rand.Read(b[:]); err != nil {
		return 1
	}
	v := binary.BigEndian.Uint16(b[:])
	if v == 0 {
		return 1
	}
	return v
}

// fallbackUDP：回退普通 DNS（本实现用 Go net 的 UDP socket，等价 WinSock UDP 53 / DnsQuery_A）；失败记日志并返回错误。
func (t *dotTransport) fallbackUDP(qname string, qtype uint16) (*dnsResponse, *cardError) {
	timeout := time.Duration(t.cfg.DotTimeoutMs) * time.Millisecond
	start := time.Now()
	// 回退报文与 DoT 查询同构（EDNS0 4096），但 ID 改随机非零值以匹配 UDP 应答
	id := randUint16()
	query, qerr := buildDNSQuery(qname, qtype, id, true)
	if qerr != nil {
		return nil, qerr
	}
	// UDP 是无连接数据报：Dial 只解析对端地址，不发起 TCP 握手
	conn, derr := net.DialTimeout("udp", t.cfg.DNSServer, timeout)
	if derr != nil {
		code, short := classifyNetError(derr)
		logEvent(componentClient, "ERROR", "dns.fallback.failed", code,
			"UDP 53 fallback dial failed", short+": "+derr.Error(), t.cfg.DNSServer, -1,
			int(time.Since(start).Milliseconds()))
		return nil, newErr(code, short, "UDP fallback dial failed: "+derr.Error())
	}
	defer conn.Close()
	// 同一截止时间同时约束 UDP 写与读
	_ = conn.SetDeadline(time.Now().Add(timeout))
	if _, werr := conn.Write(query); werr != nil {
		code, short := classifyNetError(werr)
		logEvent(componentClient, "ERROR", "dns.fallback.failed", code,
			"UDP 53 fallback send failed", short+": "+werr.Error(), t.cfg.DNSServer, 0,
			int(time.Since(start).Milliseconds()))
		return nil, newErr(code, short, "UDP fallback send failed: "+werr.Error())
	}
	// UDP 响应最大 65535 字节，一次性读入后按 DNS 报文解析
	buf := make([]byte, maxDNSMsgLen)
	n, rerr := conn.Read(buf)
	if rerr != nil {
		code, short := classifyNetError(rerr)
		logEvent(componentClient, "ERROR", "dns.fallback.failed", code,
			"UDP 53 fallback receive failed", short+": "+rerr.Error(), t.cfg.DNSServer, 0,
			int(time.Since(start).Milliseconds()))
		return nil, newErr(code, short, "UDP fallback receive failed: "+rerr.Error())
	}
	resp, perr := parseDNSMessage(buf[:n])
	if perr != nil {
		logEvent(componentClient, "ERROR", "dns.fallback.failed", perr.code,
			"UDP 53 fallback response invalid", perr.Error(), t.cfg.DNSServer, n,
			int(time.Since(start).Milliseconds()))
		return nil, perr
	}
	// 校验响应 ID 与回退查询一致，并处理 RCODE
	vc, vs, verr := validateDNSResponse(resp, id)
	if verr != nil {
		logEvent(componentClient, "ERROR", "dns.fallback.failed", vc,
			"UDP 53 fallback response rejected", vs+": "+verr.detail, t.cfg.DNSServer, n,
			int(time.Since(start).Milliseconds()))
		return nil, verr
	}
	// 成功回退属于降级成功：WARN 记录明文 UDP 53 使用与降级原因，rc 仍按成功 0
	reason := t.lastFailShort
	if reason == "" {
		reason = "E_OK"
	}
	msg := fmt.Sprintf("plaintext DNS fallback used over UDP 53: reason=%s %s", reason, summarizeAnswers(resp))
	logEvent(componentClient, "WARN", "dns.fallback.used", 0, msg, t.lastFailErr,
		t.cfg.DNSServer, n, int(time.Since(start).Milliseconds()))
	return resp, nil
}
```
条件：见卡头前提；DoT 路径需 `<DOT_HOST>:<DOT_PORT>` 上运行自建 DoT 服务端并已配置 `<TLS_CA>`；回退路径需 `<DNS_SERVER>` 上有隔离靶场的明文 UDP 53 应答端（可用本卡 `--mode udp` 或本地测试解析器）。
检测/噪声：DoT 查询产生 TCP 连接上的 TLS 应用数据记录（长度呈 2 字节前缀重复模式）；降级后出现到 `<DNS_SERVER>` 的明文 UDP 53 查询与响应，并产生 `dot.downgrade`、`dns.fallback.used` 日志。

### 12. 查询编排、客户端主循环与客户端自检

本段把单次查询编排为 `doQuery`：优先用复用/新建的 DoT 连接发查询并解析校验，建连、握手或收发失败时经 `markDowngrade` 转入 `fallbackUDP`；`runClient` 按 `--rounds` 与 `--qtype` 循环、支持 `--gap-ms` 与信号中断、按 `--strict` 决定降级后的退出码；`runClientSelftest` 只校验配置与 CA。

```go
// DoT客户端通道.go 第 12/16 段：查询编排、客户端主循环与客户端自检
// doQuery：一次查询的完整编排：优先复用/建立 DoT 连接，失败则降级并回退 UDP 53；返回解析后的响应与短码信息。
func doQuery(t *dotTransport, qname string, qtype uint16) (*dnsResponse, int, string, *cardError) {
	// 未处于回退模式时尝试 DoT 链路
	if !t.fallback {
		code, short, err := t.ensureConn()
		if err != nil {
			// 建连/握手/证书校验失败：记录原因并切到回退路径
			t.markDowngrade(code, short, err, "connect")
		} else {
			// DoT 查询报文：ID 置 0 脱敏，EDNS0 UDPSize=4096（RFC 7858 建议 ID=0 利于流水线）
			query, qerr := buildDNSQuery(qname, qtype, 0, true)
			if qerr != nil {
				return nil, qerr.code, qerr.short, qerr
			}
			body, dur, xcode, xshort, xerr := t.exchange(query, qname, qtype)
			if xerr != nil {
				// 写入/读取超时或连接中断：关闭并回退普通 DNS，原因写入日志
				t.markDowngrade(xcode, xshort, xerr, "read/write")
			} else {
				resp, perr := parseDNSMessage(body)
				if perr != nil {
					// 响应报文格式非法：不降级，记 E_FRAME(3) 并结束本次查询
					logEvent(componentClient, "ERROR", "dot.response.invalid", perr.code,
						"DNS response over DoT is malformed", perr.Error(), t.remote, len(body),
						int(dur.Milliseconds()))
					return nil, perr.code, perr.short, perr
				}
				// 校验 ID=0、QR=1、TC=0 与 RCODE 映射
				vc, vs, verr := validateDNSResponse(resp, 0)
				if verr != nil {
					t.closeConn()
					logEvent(componentClient, "ERROR", "dot.response.invalid", vc,
						"DNS response over DoT rejected", vs+": "+verr.detail, t.remote, len(body),
						int(dur.Milliseconds()))
					return nil, vc, vs, verr
				}
				// 成功响应：记录 rcode、A/TXT 答案摘要、报文长度与耗时
				logEvent(componentClient, "INFO", "dot.query.recv", 0,
					fmt.Sprintf("DoT response: qtype=%s name=%s %s", qtypeName(qtype), qname, summarizeAnswers(resp)),
					"", t.remote, len(body), int(dur.Milliseconds()))
				t.dotOK++
				return resp, 0, "E_OK", nil
			}
		}
	}
	// 回退模式（本轮刚降级或先前已粘性降级）：走明文 UDP 53
	resp, ferr := t.fallbackUDP(qname, qtype)
	if ferr != nil {
		return nil, ferr.code, ferr.short, ferr
	}
	t.fallbackOK++
	return resp, 0, "E_OK", nil
}

// runClient：按轮数与 QTYPE 顺序执行查询，查询间可按 --gap-ms 等待以观察空闲关闭；结束关闭连接并输出摘要。
// 返回 0 或 D02 退出码；--strict 下曾发生回退则返回 DoT 失败短码对应的退出码。
func runClient(cfg *Config, tlsCfg *tls.Config, ctx context.Context) int {
	t := &dotTransport{cfg: cfg, tlsConfig: tlsCfg,
		remote: net.JoinHostPort(cfg.DotHost, strconv.Itoa(int(cfg.DotPort)))}
	total := 0
roundLoop:
	for round := 0; round < cfg.Rounds; round++ {
		for _, qt := range cfg.QTypes {
			// 收到 Ctrl+C/SIGTERM 后在查询边界停止
			if ctx.Err() != nil {
				break roundLoop
			}
			qtype := uint16(1)
			if qt == "TXT" {
				qtype = 16
			}
			_, code, short, cerr := doQuery(t, cfg.Domain, qtype)
			total++
			if cerr != nil {
				// 查询失败（DoT 格式错误、回退也失败或 DNS 错误 RCODE）：记 ERROR 并以该短码退出
				logEvent(componentClient, "ERROR", "query.failed", code,
					fmt.Sprintf("query failed: qtype=%s name=%s", qtypeName(qtype), cfg.Domain),
					cerr.Error(), t.remote, -1, -1)
				t.closeConn()
				logEvent(componentClient, "INFO", "dot.stop", code,
					fmt.Sprintf("queries=%d dot_ok=%d fallback_ok=%d", total, t.dotOK, t.fallbackOK),
					short, t.remote, -1, -1)
				fmt.Printf("dot client stopped with error: short=%s queries=%d dot_ok=%d fallback_ok=%d\n",
					short, total, t.dotOK, t.fallbackOK)
				return code
			}
			// 两次查询之间按 --gap-ms 等待；若等待超过空闲阈值，下次 ensureConn 会先关闭再重连
			if cfg.GapMs > 0 {
				logEvent(componentClient, "DEBUG", "query.gap", 0,
					fmt.Sprintf("waiting %d ms before next query", cfg.GapMs), "", t.remote, -1, -1)
				select {
				case <-time.After(time.Duration(cfg.GapMs) * time.Millisecond):
				case <-ctx.Done():
					break roundLoop
				}
			}
		}
	}
	// 正常收尾：关闭可能仍复用的 TLS 连接并记 dot.conn.close
	if t.conn != nil {
		logEvent(componentClient, "INFO", "dot.conn.close", 0,
			"closing DoT connection after queries", "", t.remote, -1, -1)
		t.closeConn()
	}
	summary := fmt.Sprintf("queries=%d dot_ok=%d fallback_ok=%d", total, t.dotOK, t.fallbackOK)
	rc := 0
	if t.fallback && cfg.Strict {
		// --strict：发生过降级即按 DoT 失败短码返回非零，避免“降级成功”掩盖 DoT 不可用
		rc = t.lastFailCode
		summary += fmt.Sprintf(" strict_downgrade=%s", t.lastFailShort)
	}
	logEvent(componentClient, "INFO", "dot.stop", rc, summary, "", t.remote, -1, -1)
	fmt.Printf("dot client done: %s\n", summary)
	return rc
}

// runClientSelftest：只读校验配置与 <TLS_CA> PEM；不建 TCP 连接、不发送查询、不读 <TLS_CERT>/<TLS_KEY>。
func runClientSelftest(cfg *Config) int {
	logEvent(componentClient, "INFO", "selftest.begin", 0,
		"read-only client config and CA check; network=0", "", "", -1, -1)
	// 仅加载 CA 信任池，不发起任何网络连接
	_, cerr := loadClientTLSConfig(cfg)
	if cerr != nil {
		logEvent(componentClient, "ERROR", "fatal", cerr.code, "TLS CA rejected", cerr.Error(), "", -1, -1)
		return cerr.code
	}
	summary := fmt.Sprintf("selftest ok: mode=client dot_host=%s dot_port=%d timeout_ms=%d idle_s=%d domain=%s dns_server=%s ca=%s network=0",
		cfg.DotHost, cfg.DotPort, cfg.DotTimeoutMs, cfg.DotIdleS, cfg.Domain, cfg.DNSServer, cfg.TLSCA)
	logEvent(componentClient, "INFO", "selftest.ok", 0, summary, "", "", -1, -1)
	fmt.Printf("%s\n", summary)
	return 0
}
```
条件：见卡头前提；`runClient` 默认 2 轮查询（A 与 TXT 各一次），`--strict` 仅在发生回退时改变退出码；信号中断在查询或等待边界生效。
检测/噪声：成功路径产生一次或多次到 `<DOT_HOST>:<DOT_PORT>` 的 TCP/TLS 会话与 `dot.query.recv`；`--gap-ms` 大于 `<DOT_IDLE_S>` 时可见 `dot.conn.idle_close` 后紧接新的 TLS 握手；`--selftest` 只读文件、不建连。

### 13. 服务端 TLS 材料加载与帧写入

本段服务 `--mode server`：`loadServerTLSConfig` 读取 `<TLS_CERT>`/`<TLS_KEY>`、用 `tls.X509KeyPair` 校验匹配、解析叶证书并以 `VerifyHostname(<DOT_HOST>)` 核对 SAN，返回 `MinVersion=TLS1.2`、`NextProtos=["dot"]` 的服务端配置与证书 CN 摘要；`writeFrame` 按 2 字节大端长度前缀写出 DNS 响应。

```go
// DoT客户端通道.go 第 13/16 段：服务端 TLS 材料加载与帧写入
// loadServerTLSConfig：读取 <TLS_CERT>/<TLS_KEY> 构造服务端 TLS 配置，并核对叶证书 SAN 与 <DOT_HOST> 一致。
func loadServerTLSConfig(cfg *Config) (*tls.Config, string, *cardError) {
	certPEM, err := os.ReadFile(cfg.TLSCert)
	if err != nil {
		// 证书文件缺失按 E_ARG(1)，权限拒绝 E_PERM(4)，其余读错误 E_INTERNAL(2)
		if os.IsNotExist(err) {
			return nil, "", newErr(1, "E_ARG", "server certificate file not found")
		}
		if os.IsPermission(err) {
			return nil, "", newErr(4, "E_PERM", "server certificate read denied")
		}
		return nil, "", newErr(2, "E_INTERNAL", "server certificate read failed")
	}
	keyPEM, err := os.ReadFile(cfg.TLSKey)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, "", newErr(1, "E_ARG", "server private key file not found")
		}
		if os.IsPermission(err) {
			return nil, "", newErr(4, "E_PERM", "server private key read denied")
		}
		return nil, "", newErr(2, "E_INTERNAL", "server private key read failed")
	}
	// X509KeyPair 解析证书链与私钥并校验两者匹配；解析/不匹配归 E_VERIFY(3)，不打印私钥内容
	pair, kerr := tls.X509KeyPair(certPEM, keyPEM)
	if kerr != nil {
		return nil, "", newErr(3, "E_VERIFY", "server cert/key invalid or mismatch")
	}
	// 仅取叶证书做 SAN 核对与 CN 摘要，避免把完整证书写进日志
	leaf, perr := x509.ParseCertificate(pair.Certificate[0])
	if perr != nil {
		return nil, "", newErr(3, "E_VERIFY", "server leaf certificate parse failed")
	}
	if herr := leaf.VerifyHostname(cfg.DotHost); herr != nil {
		return nil, "", newErr(3, "E_VERIFY",
			fmt.Sprintf("certificate SAN does not match dot_host %s", cfg.DotHost))
	}
	tlsCfg := &tls.Config{
		Certificates: []tls.Certificate{pair},
		MinVersion:   tls.VersionTLS12,
		NextProtos:   []string{"dot"},
	}
	return tlsCfg, leaf.Subject.CommonName, nil
}

// writeFrame：按 RFC 7858/1035 over TCP 格式写「2 字节大端长度 + DNS 报文」；调用方已设置写截止时间。
func writeFrame(conn net.Conn, body []byte) error {
	if len(body) > maxDNSMsgLen {
		return errors.New("DNS frame exceeds 65535 bytes")
	}
	frame := make([]byte, 2+len(body))
	binary.BigEndian.PutUint16(frame[0:2], uint16(len(body)))
	copy(frame[2:], body)
	return writeAll(conn, frame)
}
```
条件：见卡头前提；本段仅在 `--mode server` 使用；`<TLS_CERT>`/`<TLS_KEY>` 须为 OpenSSL 生成的测试证书与匹配私钥，证书 SAN 必须包含 `<DOT_HOST>`（IP 或 DNS）；`os.IsPermission` 无法识别时按 `E_INTERNAL`(2) 处理。
检测/噪声：读取证书与私钥属于本机文件访问，不产生网络；私钥只读入内存、不写日志、不入库；校验失败在启动或 `--selftest` 阶段以 `E_VERIFY`(3) 退出且不监听端口。

### 14. DoT 服务端监听与单连接循环

本段实现隔离靶场 DoT 服务端：`runDoTServer` 以 `tls.Listen("tcp", addr, tlsCfg)` 绑定 `<DOT_HOST>:<DOT_PORT>`，为每条连接启动 `handleDoTConn`，收到中断时关闭监听与在途连接并等待全部协程退出；`handleDoTConn` 显式握手后按长度前缀循环读查询，按 `<DOT_IDLE_S>` 读空闲关闭、按 `<DOT_TIMEOUT_MS>` 约束收发，调用解析与应答构造并写响应帧。

```go
// DoT客户端通道.go 第 14/16 段：DoT 服务端监听与单连接循环
// runDoTServer：tls.Listen 绑定 <DOT_HOST>:<DOT_PORT>，接受连接后交给 handleDoTConn；ctx 取消时关闭监听与在途连接。
func runDoTServer(cfg *Config, tlsCfg *tls.Config, ctx context.Context) int {
	addr := net.JoinHostPort(cfg.DotHost, strconv.Itoa(int(cfg.DotPort)))
	// 清单行要求的服务端形态：tls.Listen("tcp", addr, cfg) 后挂 DNS 处理循环（等价 dns.Server{Listener: ln}）
	ln, err := tls.Listen("tcp", addr, tlsCfg)
	if err != nil {
		code, short := 2, "E_NET"
		// 绑定低端口或地址被占用的权限类错误归 E_PERM(4)
		if errors.Is(err, os.ErrPermission) {
			code, short = 4, "E_PERM"
		}
		logEvent(componentServer, "ERROR", "fatal", code, "tls.Listen failed",
			short+": "+truncateUTF8(err.Error(), 160), addr, -1, -1)
		return code
	}
	logEvent(componentServer, "INFO", "server.start", 0,
		fmt.Sprintf("DoT server listening: min_tls=1.2 alpn=dot dot_host=%s domain=%s idle_s=%d timeout_ms=%d",
			cfg.DotHost, cfg.Domain, cfg.DotIdleS, cfg.DotTimeoutMs), "", addr, -1, -1)
	var wg sync.WaitGroup
	var conns sync.Map
	// ctx 取消时关闭监听并主动关闭在途连接，让 Accept 与 Read 尽快返回
	go func() {
		<-ctx.Done()
		_ = ln.Close()
		conns.Range(func(k, v any) bool {
			if c, ok := v.(*tls.Conn); ok {
				_ = c.Close()
			}
			return true
		})
	}()
	for {
		conn, aerr := ln.Accept()
		if aerr != nil {
			// 监听关闭或 context 取消属于预期停机，其他 Accept 错误记 WARN 后继续
			if ctx.Err() != nil || errors.Is(aerr, net.ErrClosed) {
				break
			}
			logEvent(componentServer, "WARN", "server.accept_failed", 2,
				"tls.Listen accept failed", "E_NET: "+truncateUTF8(aerr.Error(), 120), addr, -1, -1)
			continue
		}
		tc, ok := conn.(*tls.Conn)
		if !ok {
			// 理论上 tls.Listen 总返回 *tls.Conn；类型不符立即关闭避免资源泄漏
			_ = conn.Close()
			continue
		}
		// 登记在途连接，便于停机时统一关闭
		conns.Store(tc, tc)
		wg.Add(1)
		go func(c *tls.Conn) {
			defer wg.Done()
			defer conns.Delete(c)
			handleDoTConn(cfg, c, ctx)
		}(tc)
	}
	wg.Wait()
	logEvent(componentServer, "INFO", "server.stop", 0, "DoT server stopped cleanly", "", addr, -1, -1)
	return 0
}

// handleDoTConn：处理一条 TLS 连接上的多次 DNS 查询：显式握手、按 <DOT_IDLE_S> 读空闲关闭、按 <DOT_TIMEOUT_MS> 收发超时。
func handleDoTConn(cfg *Config, conn *tls.Conn, ctx context.Context) {
	remote := conn.RemoteAddr().String()
	start := time.Now()
	queries := 0
	// 每连接收尾统一记 server.conn.close，包含查询次数与会话时长
	defer func() {
		logEvent(componentServer, "INFO", "server.conn.close", 0,
			fmt.Sprintf("DoT connection closed: queries=%d", queries), "", remote, -1,
			int(time.Since(start).Milliseconds()))
		_ = conn.Close()
	}()
	timeout := time.Duration(cfg.DotTimeoutMs) * time.Millisecond
	idle := time.Duration(cfg.DotIdleS) * time.Second
	// 显式握手并设置握手截止时间，超时或证书问题归为握手失败
	_ = conn.SetDeadline(time.Now().Add(timeout))
	if herr := conn.Handshake(); herr != nil {
		if ctx.Err() == nil {
			code, short := classifyTLSHandshakeError(herr)
			logEvent(componentServer, "WARN", "server.handshake_failed", code,
				"server TLS handshake failed", short+": "+herr.Error(), remote, -1,
				int(time.Since(start).Milliseconds()))
		}
		return
	}
	// 握手完成后清除截止时间，按查询循环单独设置
	_ = conn.SetDeadline(time.Time{})
	st := conn.ConnectionState()
	logEvent(componentServer, "INFO", "server.conn.accept", 0,
		fmt.Sprintf("DoT connection accepted: version=%s alpn=%s sni=%s",
			tlsVersionName(st.Version), st.NegotiatedProtocol, st.ServerName), "", remote, -1, -1)
	for queries < maxQueriesPerConn {
		// 读长度前缀前设置 <DOT_IDLE_S> 空闲截止时间：客户端超过该时间无查询则关闭连接
		_ = conn.SetReadDeadline(time.Now().Add(idle))
		var lenBuf [2]byte
		_, rerr := io.ReadFull(conn, lenBuf[:])
		if rerr != nil {
			// 停机关闭连接不按错误记录
			if ctx.Err() != nil {
				return
			}
			var ne net.Error
			// 读空闲超时按空闲关闭记录；EOF 属于客户端正常关闭
			if errors.As(rerr, &ne) && ne.Timeout() {
				logEvent(componentServer, "INFO", "server.conn.idle_close", 0,
					fmt.Sprintf("connection idle for %ds; closing", cfg.DotIdleS), "", remote, -1, -1)
			} else if rerr != io.EOF && rerr != io.ErrUnexpectedEOF {
				logEvent(componentServer, "WARN", "server.conn.read_failed", 2,
					"read DNS length prefix failed", "E_NET: "+truncateUTF8(rerr.Error(), 120), remote, -1, -1)
			}
			return
		}
		n := int(binary.BigEndian.Uint16(lenBuf[:]))
		// 长度前缀为 0 或不足 12 字节无法恢复流边界，关闭连接并按 E_FRAME 记录
		if n == 0 || n < 12 {
			logEvent(componentServer, "WARN", "server.frame.invalid", 3,
				fmt.Sprintf("invalid DNS frame length %d; closing connection", n),
				"E_FRAME: length must be >= 12", remote, n, -1)
			return
		}
		// 读 body 使用 <DOT_TIMEOUT_MS> 截止时间，防止慢速发送占住连接
		_ = conn.SetReadDeadline(time.Now().Add(timeout))
		body := make([]byte, n)
		if _, berr := io.ReadFull(conn, body); berr != nil {
			if ctx.Err() == nil {
				logEvent(componentServer, "WARN", "server.conn.read_failed", 2,
					"read DNS body failed", "E_NET: "+truncateUTF8(berr.Error(), 120), remote, n, -1)
			}
			return
		}
		// 解析查询；非法查询直接关闭流（TLS 记录边界已由长度前缀定界，但协议错误不再复用）
		q, qerr := parseDNSQuery(body)
		if qerr != nil {
			logEvent(componentServer, "WARN", "server.query.invalid", 3,
				"invalid DNS query; closing connection", qerr.Error(), remote, n, -1)
			return
		}
		resp, berr := buildDNSResponse(cfg, q)
		if berr != nil {
			logEvent(componentServer, "WARN", "server.query.invalid", berr.code,
				"failed to build DNS response", berr.Error(), remote, n, -1)
			return
		}
		// 写响应前设置写截止时间，并写「2 字节长度 + body」
		_ = conn.SetWriteDeadline(time.Now().Add(timeout))
		if werr := writeFrame(conn, resp); werr != nil {
			if ctx.Err() == nil {
				logEvent(componentServer, "WARN", "server.conn.write_failed", 2,
					"write DNS response frame failed", "E_NET: "+truncateUTF8(werr.Error(), 120), remote, len(resp), -1)
			}
			return
		}
		queries++
		// 记录查询名、类型、ID 与响应 RCODE；响应大小便于对齐抓包
		logEvent(componentServer, "INFO", "server.query", 0,
			fmt.Sprintf("answered query: qtype=%s name=%s id=%d rcode=%d edns=4096",
				qtypeName(q.QType), q.Name, q.ID, int(resp[3]&0x0F)), "", remote, len(resp), -1)
	}
}
```
条件：见卡头前提；`--mode server` 需 `<TLS_CERT>`/`<TLS_KEY>` 与 `<DOT_HOST>` 的 SAN 已通过启动校验；单连接最多处理 128 次查询，空闲超 `<DOT_IDLE_S>` 关闭；Linux 绑定 853 需 root 或 `CAP_NET_BIND_SERVICE`，或改 `<DOT_PORT>`。
检测/噪声：监听在 `<DOT_HOST>:<DOT_PORT>` 产生 TCP 监听与 `server.start`；每次握手产生 TLS ClientHello/ServerHello（ALPN 协商 `dot`，域名访问时有 SNI）与 `server.conn.accept`；空闲断开产生 `server.conn.idle_close`，非法帧/查询关闭连接产生 `server.frame.invalid`/`server.query.invalid`。

### 15. 明文 UDP 53 回退模拟端与端口自检

本段实现 `--mode udp` 的隔离靶场明文 UDP 53 应答端（`runUDPServer`，复用 `parseDNSQuery` 与 `buildDNSResponse`），以及服务端和 UDP 模拟端的只读自检：`runServerSelftest` 校验配置与证书/私钥匹配及 SAN，`runUDPSelftest` 只做配置摘要，均不监听端口。

```go
// DoT客户端通道.go 第 15/16 段：明文 UDP 53 回退模拟端与端口自检
// runUDPServer：隔离靶场用明文 UDP 53 测试应答端，复用 parseDNSQuery/buildDNSResponse 供回退链路端到端验证。
func runUDPServer(cfg *Config, ctx context.Context) int {
	addr := cfg.DNSServer
	udpAddr, rerr := net.ResolveUDPAddr("udp", addr)
	if rerr != nil {
		logEvent(componentUDP, "ERROR", "fatal", 1, "UDP fallback server address invalid",
			"E_ARG: "+rerr.Error(), addr, -1, -1)
		return 1
	}
	pc, lerr := net.ListenUDP("udp", udpAddr)
	if lerr != nil {
		code, short := 2, "E_NET"
		// 绑定 53 低端口被拒归 E_PERM(4)
		if errors.Is(lerr, os.ErrPermission) {
			code, short = 4, "E_PERM"
		}
		logEvent(componentUDP, "ERROR", "fatal", code, "UDP fallback server listen failed",
			short+": "+truncateUTF8(lerr.Error(), 160), addr, -1, -1)
		return code
	}
	logEvent(componentUDP, "INFO", "udp.start", 0,
		"plaintext UDP 53 fallback responder listening", "", addr, -1, -1)
	// ctx 取消时关闭 UDP 套接字，让阻塞的 ReadFromUDP 返回并结束循环
	go func() {
		<-ctx.Done()
		_ = pc.Close()
	}()
	buf := make([]byte, maxDNSMsgLen)
	for {
		n, peer, perr := pc.ReadFromUDP(buf)
		if perr != nil {
			if ctx.Err() != nil || errors.Is(perr, net.ErrClosed) {
				break
			}
			logEvent(componentUDP, "WARN", "udp.read_failed", 2, "UDP read failed",
				"E_NET: "+truncateUTF8(perr.Error(), 120), addr, -1, -1)
			continue
		}
		start := time.Now()
		// 明文 UDP 同构解析查询并复用 DoT 服务的应答构造
		q, qerr := parseDNSQuery(buf[:n])
		if qerr != nil {
			logEvent(componentUDP, "WARN", "udp.query.invalid", 3,
				"invalid UDP DNS query", qerr.Error(), peer.String(), n, -1)
			continue
		}
		resp, berr := buildDNSResponse(cfg, q)
		if berr != nil {
			logEvent(componentUDP, "WARN", "udp.query.invalid", berr.code,
				"failed to build UDP DNS response", berr.Error(), peer.String(), n, -1)
			continue
		}
		// 明文 UDP 应答沿用同一报文，按 EDNS0 4096 的靶场请求无需分片
		if _, werr := pc.WriteToUDP(resp, peer); werr != nil {
			logEvent(componentUDP, "WARN", "udp.write_failed", 2,
				"UDP write failed", "E_NET: "+truncateUTF8(werr.Error(), 120), peer.String(), len(resp), -1)
			continue
		}
		logEvent(componentUDP, "INFO", "udp.query", 0,
			fmt.Sprintf("answered plaintext UDP query: qtype=%s name=%s id=%d",
				qtypeName(q.QType), q.Name, q.ID), "", peer.String(), len(resp),
			int(time.Since(start).Milliseconds()))
	}
	logEvent(componentUDP, "INFO", "udp.stop", 0, "UDP fallback responder stopped cleanly", "", addr, -1, -1)
	return 0
}

// runServerSelftest：只读校验服务端配置与 <TLS_CERT>/<TLS_KEY>（匹配、SAN 与 <DOT_HOST> 一致），不监听端口。
func runServerSelftest(cfg *Config) int {
	logEvent(componentServer, "INFO", "selftest.begin", 0,
		"read-only server config and TLS check; listen=0", "", "", -1, -1)
	_, cn, cerr := loadServerTLSConfig(cfg)
	if cerr != nil {
		logEvent(componentServer, "ERROR", "fatal", cerr.code, "TLS material rejected", cerr.Error(), "", -1, -1)
		return cerr.code
	}
	summary := fmt.Sprintf("selftest ok: mode=server dot_host=%s dot_port=%d domain=%s cert_cn=%s alpn=dot listen=0",
		cfg.DotHost, cfg.DotPort, cfg.Domain, cn)
	logEvent(componentServer, "INFO", "selftest.ok", 0, summary, "", "", -1, -1)
	fmt.Printf("%s\n", summary)
	return 0
}

// runUDPSelftest：只读校验 UDP 回退模拟端配置，不绑定端口。
func runUDPSelftest(cfg *Config) int {
	summary := fmt.Sprintf("selftest ok: mode=udp dns_server=%s domain=%s listen=0", cfg.DNSServer, cfg.Domain)
	logEvent(componentUDP, "INFO", "selftest.ok", 0, summary, "", "", -1, -1)
	fmt.Printf("%s\n", summary)
	return 0
}
```
条件：见卡头前提；`--mode udp` 需 `<DNS_SERVER>` 绑定权限，默认 `127.0.0.1:53` 在 Linux 需要 root/capability 或改为 `127.0.0.1:5353` 并同步客户端配置；自检只读配置与（服务端）TLS 文件，不绑定端口。
检测/噪声：`--mode udp` 在 `<DNS_SERVER>` 产生明文 UDP 53 监听与 `udp.start`/`udp.query`，回退客户端产生到该地址的明文 DNS 查询；自检无网络行为。

### 16. 模式分发、main 入口与退出

本段实现 `componentFor`、`dispatch` 与 `main`：`main` 完成四层配置合并、设置日志阈值与 component、输出配置摘要（不含私钥内容）后退出；`dispatch` 按 `--mode` 加载客户端 CA 或服务端证书/私钥、进入 `--selftest` 或注册 `Ctrl+C`/`SIGTERM` 上下文后运行对应模式；配置或 TLS 材料错误写 `fatal` 日志并以 D02 退出码退出。

```go
// DoT客户端通道.go 第 16/16 段：模式分发、main 入口与退出
// componentFor：按模式选择日志 component，配置错误时也可从已解析的 mode 推断。
func componentFor(cfg *Config) string {
	if cfg != nil && cfg.Mode == "server" {
		return componentServer
	}
	if cfg != nil && cfg.Mode == "udp" {
		return componentUDP
	}
	return componentClient
}

// dispatch：加载对应模式的 TLS 材料并进入自检或运行流程；返回 D02 退出码。
func dispatch(cfg *Config) int {
	switch cfg.Mode {
	case "client":
		if cfg.Selftest {
			return runClientSelftest(cfg)
		}
		tlsCfg, cerr := loadClientTLSConfig(cfg)
		if cerr != nil {
			logEvent(componentClient, "ERROR", "fatal", cerr.code, "TLS CA rejected", cerr.Error(), "", -1, -1)
			return cerr.code
		}
		// 注册 Ctrl+C/SIGTERM 上下文，查询间隔等待与查询循环均可被信号中断
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return runClient(cfg, tlsCfg, ctx)
	case "server":
		if cfg.Selftest {
			return runServerSelftest(cfg)
		}
		tlsCfg, cn, cerr := loadServerTLSConfig(cfg)
		if cerr != nil {
			logEvent(componentServer, "ERROR", "fatal", cerr.code, "TLS material rejected", cerr.Error(), "", -1, -1)
			return cerr.code
		}
		// 启动日志只记录证书 CN 摘要与 SAN 匹配结果，不输出私钥与证书 PEM
		logEvent(componentServer, "INFO", "server.ready", 0,
			fmt.Sprintf("TLS material loaded: cert_cn=%s san_matches=%s", cn, cfg.DotHost), "", "", -1, -1)
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return runDoTServer(cfg, tlsCfg, ctx)
	case "udp":
		if cfg.Selftest {
			return runUDPSelftest(cfg)
		}
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return runUDPServer(cfg, ctx)
	default:
		return 1
	}
}

// main：解析配置、设置日志阈值与 component，记录不含敏感内容的配置摘要后分发，最后以对应退出码退出。
func main() {
	cfg, cerr := resolveConfig(os.Args[1:])
	if cerr != nil {
		// 配置错误时尽量按已解析 mode 选择 component，并输出 fatal 日志
		logComponent = componentFor(cfg)
		logEvent(logComponent, "ERROR", "fatal", cerr.code, "configuration rejected",
			cerr.Error(), "", -1, -1)
		os.Exit(cerr.code)
	}
	logComponent = componentFor(cfg)
	if lv := levelOf(cfg.LogLevel); lv >= 0 {
		logLevel = lv
	}
	// 配置摘要只写非敏感参数；tls_key 只写路径不读取内容
	logEvent(logComponent, "INFO", "config.loaded", 0,
		fmt.Sprintf("config loaded: mode=%s dot_host=%s dot_port=%d timeout_ms=%d idle_s=%d domain=%s dns_server=%s log_level=%s",
			cfg.Mode, cfg.DotHost, cfg.DotPort, cfg.DotTimeoutMs, cfg.DotIdleS,
			cfg.Domain, cfg.DNSServer, cfg.LogLevel), "", "", -1, -1)
	os.Exit(dispatch(cfg))
}
```
条件：见卡头前提；`--mode client` 启动只读 `<TLS_CA>`，`--mode server` 启动只读 `<TLS_CERT>`/`<TLS_KEY>` 并核对 SAN，`--mode udp` 不读 TLS 文件；收到 `SIGINT`/`SIGTERM` 后各模式在边界优雅停止并退出 0。
检测/噪声：成功启动产生 `config.loaded` 与对应模式的 `server.start`/`udp.start`/首次握手日志；配置或 TLS 材料失败产生 `fatal` 日志且不创建监听或连接；`os.Exit` 前日志已刷新（`stderr` 无缓冲写入）。

## 预期行为与失败分支

正常链路（全部只在本机回环隔离靶场）：用 OpenSSL 生成测试 CA 与服务端证书（SAN 含 `IP:127.0.0.1,DNS:dot.lab.test`）；`DoT客户端通道.exe --mode server` 读取 `<TLS_CA>` 之外的证书/私钥、校验 SAN 后 `tls.Listen("tcp", "127.0.0.1:853", cfg)`，记 `server.start`；`DoT客户端通道.exe --mode client` 以 `ServerName=127.0.0.1`、`NextProtos=["dot"]` 握手（ALPN 协商 `dot`），发送 `2 字节大端长度 + DNS(ID=0, EDNS0 4096)` 查询，读回长度与 body，解析 A=`127.0.0.1` 与 TXT=`cskf-lab-dot-ok`，复用连接完成下一查询；若 `--gap-ms 1500` 大于 `--dot-idle-s 1`，客户端先记 `dot.conn.idle_close` 再重新握手；按 Ctrl+C 服务端关闭监听与在途连接并记 `server.stop`。降级演练：让客户端只信任一份不匹配的 CA 或 SAN，握手按 `E_VERIFY` 失败，记 `dot.downgrade` 后对 `<DNS_SERVER>` 发随机 ID 的明文 UDP 53 查询；`--mode udp` 监听 `127.0.0.1:53` 时记 `udp.query`，客户端记 `dns.fallback.used`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不合并配置、不读 TLS、不建连 | 0 | `E_OK` |
| `--selftest --mode client` | 四层配置合并并读取/解析 `<TLS_CA>`，不建 TCP 连接、不发送查询 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--selftest --mode server` | 校验 `<TLS_CERT>`/`<TLS_KEY>` 匹配、叶证书 SAN 与 `<DOT_HOST>` 一致，不监听端口 | 0 | `E_OK`（`selftest.ok`） |
| `--selftest --mode udp` | 只输出配置摘要，不绑定端口 | 0 | `E_OK`（`selftest.ok`） |
| 正常 DoT 查询（A/TXT） | TCP 建连 → TLS 握手 → 长度前缀收发 → 解析 A/TXT，连接复用 | 0 | `E_OK`（`dot.conn.ready`/`dot.query.recv`/`dot.stop`） |
| 连接空闲达到 `<DOT_IDLE_S>` 后下一查询 | 关闭旧连接并重连握手，日志说明空闲时长 | 0 | `E_OK`（`dot.conn.idle_close` 后新 `dot.conn.ready`） |
| TLS 证书不受 `<TLS_CA>` 信任、SAN/主机名不匹配或 ALPN 非 `dot` | 握手失败，关闭连接，记 `dot.downgrade`；非 `--strict` 回退 UDP 53 成功则退出 0，`--strict` 按最近失败短码退出 | 0（非 strict）或 3（strict） | `E_VERIFY`（`dot.conn.handshake_failed`/`dot.downgrade`） |
| TCP 建连/握手/读写在 `<DOT_TIMEOUT_MS>` 内未完成，或连接被拒/重置 | 关闭连接，降级回退 UDP 53；回退成功且非 strict 退出 0，strict 退出 2；回退也失败则按回退错误退出 2 | 0 / 2 | `E_TIMEOUT` / `E_NET`（`dot.conn.dial_failed`/`dot.query.*_failed`/`dot.downgrade`/`dns.fallback.failed`） |
| 回退 UDP 53 应答成功 | 校验随机 ID、QR 与 RCODE，解析 A/TXT，记 `dns.fallback.used`（含 `reason=` 原降级短码） | 0 | `E_OK`（`dns.fallback.used`，rc=0） |
| DoT 响应长度前缀为 `0` 或 `<12`、响应 ID 非 0、QR=0、TC=1、DNS 结构非法 | 关闭连接并记 `dot.response.invalid`，不降级、不重试 | 3 | `E_FRAME`（`dot.response.invalid`） |
| DNS 应答 RCODE=3 NXDOMAIN | 视为完整 DNS 应答，日志记录 `rcode=3` 与空答案，退出 0 | 0 | `E_OK`（`dot.query.recv`/`dns.fallback.used`） |
| DNS 应答 RCODE=2/4/5 或其他非 0/3 | SERVFAIL 归 `E_INTERNAL`(rc 2)、NOTIMP 归 `E_TYPE`(rc 3)、REFUSED 归 `E_PERM`(rc 4)； `runClient` 记 `query.failed` 并以对应码退出 | 2 / 3 / 4 | `E_INTERNAL` / `E_TYPE` / `E_PERM`（`query.failed`） |
| 未知参数、缺值、`--mode`/`--qtype` 非法、`--rounds`/`--gap-ms` 越界、CLI 数值非法、配置格式/范围/枚举非法、显式配置文件不存在、TLS 文件不存在 | 在配置阶段拒绝，不建连、不监听 | 1 | `E_ARG`（`fatal`） |
| 配置 JSON 超 1 MiB、空文件、BOM、非法 UTF-8、语法错误、顶层非对象、重复顶层键、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `dot_port` 为字符串）或 `CSKF_*` 数值非法 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `<TLS_CA>` 无有效 PEM；服务端证书与私钥不匹配或解析失败；叶证书 SAN 与 `<DOT_HOST>` 不符 | 自检或启动阶段拒绝，不监听 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件或 TLS 文件读取被拒；服务端/UDP 模拟端绑定低端口被拒 | 按权限错误退出，不监听 | 4 | `E_PERM`（`fatal`） |
| 服务端接受连接后查询非法（QR=1、非 QUERY Opcode、计数不符、附加非 OPT、EDNS 版本非 0、尾随字节） | 记 `server.query.invalid`（`E_FRAME`）并关闭该连接，服务端继续接受新连接 | —（服务进程继续） | `E_FRAME`（`server.query.invalid`） |
| 服务端单连接超过 128 次查询或客户端断开/空闲 | 关闭该连接并记 `server.conn.close`（空闲时另有 `server.conn.idle_close`），服务端继续运行 | — | `server.conn.close` |
| `Ctrl+C`/`SIGTERM` | 客户端在查询/等待边界停止并退出 0；服务端关闭监听与在途连接后退出 0；UDP 模拟端关闭套接字后退出 0 | 0 | `dot.stop` / `server.stop` / `udp.stop` |

## 对应检测观测

以下观测点按清单行要求、库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3 节与第 5 节、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡仅做静态撰写与文档核对，未在真实网络或 EDR 下采集，规则名、阈值与未确认字段标「写卡时回填」。

- **出站 TCP 853 与 TLS SNI/ALPN**：客户端到 `<DOT_HOST>:<DOT_PORT>`（默认 `127.0.0.1:853`）建立 TCP 连接；Sysmon 事件 ID 3（`NetworkConnect`，默认未启用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessId`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`；`<DOT_HOST>` 为域名时 Sysmon 22（`DnsQuery`）记录查询名与结果。TLS ClientHello 中可见 `server_name`（SNI，仅当 `<DOT_HOST>` 为域名时发送；IP 字面量不带 SNI）、ALPN 扩展 `0x0010` 的协议名 `dot` 与密码套件/扩展指纹（JA3/JA4）。Zeek `ssl.log` 记录 `server_name`、`version`、`cipher`、`ja3`/`ja4`、`ssl_history`、`established`（字段随 Zeek 版本变化，字段细节**写卡时回填**），可与 `conn.log` 的 `id.orig_h`/`id.resp_h`/`id.resp_p=853`/`duration`/`orig_bytes`/`resp_bytes` 关联；接入自建 DoT 服务端时服务端 `server.conn.accept` 日志给出 `version`、`alpn`、`sni`。其他端口的 TLS 观测不适用；853 上的非 DoT 流量、缺少 ALPN `dot` 的 TLS、以及到非自建公网解析器的 853 连接应作为排除/告警条件核对。
- **TLS 记录长度呈 2 字节前缀重复模式**：DoT 应用数据是 TLS Application Data 记录，密文内容不可见，但多个连续查询/响应记录的长度会随 DNS 报文大小呈现稳定规律（本卡 A 查询 33 字节、TXT 查询与答案约 60 字节级别，加上 2 字节长度前缀与 TLS 记录头/填充/MAC 开销后，短查询—短应答交替出现；同一连接上多轮查询的长度分布可形成“短请求—短响应”重复节拍）。用 Wireshark/TShark 对自建回环抓包按 `tcp.port == 853 && tls` 过滤，可统计 `tls.record.length` 序列、连接内记录数、请求/响应交替与连接空闲（`dot.conn.idle_close` 后新握手）；注意 TLS 1.3 记录可能合并或带填充，长度规律受 Go 运行时版本、会话票据与拥塞影响，不能仅凭记录长度定性。规则方向：同一 5 元组内短间隔“短 TLS 记录请求—短 TLS 记录响应”重复 ≥N 轮且缺少 HTTP/2 等多路复用流量；精确阈值与规则名**写卡时回填**。
- **降级后出现明文 UDP 53**：DoT 失败（证书校验/超时/连接被拒）后客户端改用 `<DNS_SERVER>` 的 UDP 53 明文查询，查询 ID 为随机非零值、QNAME 为 `<DNS_DOMAIN>` 或子域、带 EDNS0 OPT 4096。观测点：Sysmon 3 出现同一 `Image` 到 `<DNS_SERVER>:53` 的 UDP 记录（与先前 TCP 853 尝试时间相邻）；Zeek `dns.log` 在 `conn.log` 的 `proto=udp` 连接上记录 `query`、`qtype_name`、`rcode_name`、`trans_id`、`answers`（字段见 [Zeek DNS 日志说明](../../../网络检测工程/Zeek官方手册/阅读/logs/dns.md)），`conn.log` 体现 `proto`/`id.resp_p=53`/`duration`；本卡 Tick 日志中 `dot.downgrade`（含 `E_VERIFY`/`E_TIMEOUT`/`E_NET`）与 `dns.fallback.used`（`reason=`）在同主机时间窗内成对出现。判读：合法解析器或系统更新也可能走明文 UDP 53，需结合“同一进程先尝试 853/TLS 失败再 UDP 53”与测试域名后缀判断；规则名与阈值**写卡时回填**。
- **Zeek `ssl.log` / `x509.log` 与 JA4 扩展**：对自建 DoT 流量，`ssl.log` 的 `server_name`（域名测试时）、`ja3`/`ja4`、`curve`、`next_protocol`（若该版本输出 ALPN，字段名**写卡时回填**）可与客户端 `dot.conn.ready` 的 `version`/`alpn`/`sni` 对齐；自签测试证书会出现在 `x509.log` 中，生产环境中不应出现测试 CA Subject/指纹。同一二进制在更换 `<DOT_HOST>`/是否带 SNI 时 JA4 的 SNI 段会变化；Go `crypto/tls` 的默认 ClientHello 与浏览器指纹差异明显，但 JA4 只表示握手参数组合，不能单独判定恶意。`ssl.log`/`x509.log` 字段说明见 [Zeek ssl 日志](../../../网络检测工程/Zeek官方手册/阅读/logs/ssl.md) 与 [Zeek x509 日志](../../../网络检测工程/Zeek官方手册/阅读/logs/x509.md)。
- **Sysmon 3/22、Schannel 与端点关联**：Windows 上 Go 程序使用自有 TLS 栈而非 Schannel，因此**不产生** `Source=Schannel` 的 System 日志事件；Sysmon 3 记录到 `<DOT_HOST>:<DOT_PORT>` 的 TCP 连接与回退后的 UDP 53，Sysmon 22 记录域名解析（存在域名测试时），Sysmon 1/4688 记录进程创建命令行（注意不在命令行写真实凭据）。若改用 C++ WinSock + Schannel 实现，清单行中的 `AcquireCredentialsHandle → InitializeSecurityContext → EncryptMessage/DecryptMessage` 会在 Schannel 侧留握手/凭据事件，事件号随 Windows 版本与补丁变化，此处不虚构；`Sysmon` 字段见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **服务端与模拟端日志判读**：`dot-server` 的 `server.query` 只记录 `qtype/name/id/rcode/edns`，不记录查询报文全文；`server.conn.accept` 的 `sni` 为域名测试时的 SNI，ALPN 协商为 `dot`；`dot-udp` 的 `udp.query` 对应明文回退应答。客户端 `dot.query.recv` 摘要中的 `A=[127.0.0.1]`、`TXT=[cskf-lab-dot-ok]`、`edns=true` 只用于核对靶场服务端响应，不应当作通用 DNS 内容检测规则；`dot.stop` 的 `fallback_ok` 与 `--strict` 的 `strict_downgrade=` 可用于复验降级统计。这些是程序自产日志，不是系统遥测，需与网络抓包、Sysmon 与 Zeek 按时间窗关联。
- **ATT&CK 回填**：清单行要求回填 `T1071.004`（Application Layer Protocol: DNS，<https://attack.mitre.org/techniques/T1071/004/>，2026-12-22 核对）与 `T1573`（Encrypted Channel，<https://attack.mitre.org/techniques/T1573/>；DoT 使用 TLS 加密 DNS，子技术 `T1573.001`/`T1573.002` 依实现与场景选择，本卡链路同时涉及 TLS 握手与对称记录加密）。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.1 DNS 隧道、§2.3 TLS 指纹、§5 覆盖盲区明确提到 DoH/DoT 加密后需看 853 连接与 `ssl.log` SNI/`conn.log`）、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [DNS 与 DoH 隧道客户端](../channel/DNS与DoH隧道.md)；库内针对 DoT 出站 853 长连接与回退 UDP 53 的成品检测规则、精确阈值与规则名**写卡时回填**。

## 清理与回滚

- 停止进程：客户端前台按 Ctrl+C/Ctrl+Break（查询或等待边界退出并记 `dot.stop`）；服务端按 Ctrl+C/SIGTERM 触发关闭监听与在途连接并记 `server.stop`；UDP 模拟端记 `udp.stop`。确认无残留：`tasklist | findstr DoT客户端通道` 或 `ps` 检查本卡同名进程，只结束本卡自建测试进程，不触碰系统进程。
- 删除编译产物与临时文件：`DoT客户端通道.exe`（Linux 为 `DoT客户端通道`）、重定向的 `stderr` 日志文件、临时 `cskf.json`；确认仓库与工作目录只剩本卡 Markdown，源码目录不含二进制、日志与证书材料。
- 删除测试证书与私钥：删除 `./certs/server.csr`、`./certs/server.crt`、`./certs/server.key`、`./certs/ca.crt`、`./certs/ca.key`、`./certs/ca.srl` 及整个自建 `./certs` 目录；确认没有任何 `*.key`、`*.crt`、`*.csr` 测试材料被提交到版本库，私钥未进入日志或抓包归档。
- 还原 hosts：若为 SNI 测试临时添加了 `127.0.0.1 dot.lab.test`，编辑 `C:\Windows\System32\drivers\etc\hosts`（Linux `/etc/hosts`）删除该行；删除前可备份原文件到靶场临时目录，复验 `ping -n 1 dot.lab.test`/`getent hosts dot.lab.test` 不再解析到回环，或恢复备份文件。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_*`（或逐个 `Remove-Item Env:CSKF_DOT_HOST` 等）、Bash `unset CSKF_CONFIG CSKF_DOT_HOST CSKF_DOT_PORT CSKF_DOT_TIMEOUT_MS CSKF_DOT_IDLE_S CSKF_DOMAIN CSKF_DNS_SERVER CSKF_TLS_CA CSKF_TLS_CERT CSKF_TLS_KEY CSKF_LOG_LEVEL`；确认新开的普通会话中没有残留 `CSKF_*` 变量，删除未入库的 `cskf.json`。
- 复验监听与连接：确认 `<DOT_HOST>:<DOT_PORT>` 与 `<DNS_SERVER>` 不再监听（`netstat -ano | findstr "853 53"` 或 `Get-NetTCPConnection`/`Get-NetUDPEndpoint` 仅核对本机路径且无本卡进程结果）；确认 `--selftest --mode client` 与 `--selftest --mode server` 在证书仍存在时可按需复核；若测试中改过防火墙、系统代理或 hosts，恢复原配置并记录变更前后差异；清理 `./certs` 后直接运行会按缺失文件退出 1，属预期。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码单元分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与短码、依赖基线。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-62 条目（本次按限制只写目标卡，未改 README 与清单）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-62 需求行（调用链、占位符与检测观测）与完成标准。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：TLS 指纹、DNS 隧道、审计隔离与 Sysmon 字段衔接资料，仅作相对链接，未复制其正文。
- [DNS 报文解析与 DNSSEC 校验边界机制与源码拆解](../../../DNS解析/DNS报文解析与DNSSEC校验边界/机制与源码拆解.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md)：DNS 报文尺寸、TCP 长度前缀、EDNS0 与观测口径参考，未复制其源码。
- [Zeek 官方手册：ssl.log](../../../网络检测工程/Zeek官方手册/阅读/logs/ssl.md)、[x509.log](../../../网络检测工程/Zeek官方手册/阅读/logs/x509.md)、[dns.log](../../../网络检测工程/Zeek官方手册/阅读/logs/dns.md)、[conn.log](../../../网络检测工程/Zeek官方手册/阅读/logs/conn.md)：TLS/DNS/连接日志字段说明。
- [DNS 与 DoH 隧道客户端](../channel/DNS与DoH隧道.md)、[mTLS 双向证书 C2 通道](mTLS双向证书通道.md)、[自签测试 CA 与校验](自签测试CA与校验.md)：同目录/相邻传输卡的配置、日志、测试证书与降级写法样例，仅作写法与机制对照，未复制其源码。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| RFC Editor：RFC 7858 | <https://www.rfc-editor.org/rfc/rfc7858> | *Specification for DNS over Transport Layer Security (TLS)*，2016-05；TCP 853、2 字节长度前缀、ID 0 流水线建议、降级与连接复用语义 |
| RFC Editor：RFC 8310 | <https://www.rfc-editor.org/rfc/rfc8310> | *Usage Profiles for DNS over TLS and DNS over DTLS*，2018-03；DoT 的 ALPN 标识 `dot` 与认证配置 |
| RFC Editor：RFC 1035 | <https://www.rfc-editor.org/rfc/rfc1035> | *Domain Names - Implementation and Specification*，1987-11；报文头、QNAME、A/TXT RDATA 与 TCP 2 字节长度前缀（第 4.2.2 节） |
| RFC Editor：RFC 6891 | <https://www.rfc-editor.org/rfc/rfc6891> | *Extension Mechanisms for DNS (EDNS(0))*，2013-04；OPT RR、UDPSize 与 version 字段 |
| RFC Editor：RFC 6066 | <https://www.rfc-editor.org/rfc/rfc6066> | *TLS Extensions*，2011-01；Server Name Indication（SNI）只对主机名发送的语义 |
| RFC Editor：RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | *The JavaScript Object Notation (JSON) Data Interchange Format*，STD 90，2017-12；JSON 语法与重复键处理背景 |
| Go Documentation：crypto/tls | <https://pkg.go.dev/crypto/tls> | Go 1.21+；`tls.Client`、`tls.Config{ServerName, NextProtos, RootCAs, MinVersion}`、`Handshake`、`ConnectionState`、`tls.Listen`、`X509KeyPair` |
| Go Documentation：crypto/x509 | <https://pkg.go.dev/crypto/x509> | Go 1.21+；`CertPool.AppendCertsFromPEM`、`ParseCertificate`、`VerifyHostname`、`UnknownAuthorityError`/`HostnameError` 等校验错误类型 |
| Go Documentation：net | <https://pkg.go.dev/net> | Go 1.21+；`Dialer.Timeout`、`SetDeadline`、`JoinHostPort`、`SplitHostPort`、`ListenUDP`、`net.ErrClosed`、`net.Error` |
| MITRE ATT&CK：T1071.004；T1573 | <https://attack.mitre.org/techniques/T1071/004/> ；<https://attack.mitre.org/techniques/T1573/> | Application Layer Protocol: DNS；Encrypted Channel（2026-12-22 核对，编号与名称仅作出处标注） |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 3（NetworkConnect，默认禁用）、22（DnsQuery）、1（ProcessCreate） |
| OpenSSL / jq 官方页面 | <https://www.openssl.org/source/> ；<https://github.com/jqlang/jq/releases> | 测试证书生成用 OpenSSL 3.5 LTS（按 D02 第 8 节基线）；JSON 校验用 jq 1.7+ |

### 许可

本卡正文与所附 Go 源码（`DoT客户端通道.go`，含客户端、DoT 服务端与 UDP 53 回退模拟端）为项目原创内容，采用 MIT 许可，取得日期 2026-12-22。RFC 文本归 IETF 所有，Go 标准库文档归 Go 项目及贡献者所有，MITRE ATT&CK 编号与名称归 The MITRE Corporation，Zeek 文档归 Zeek 项目所有，Sysmon 文档归 Microsoft 所有，OpenSSL、jq 归各自发布方所有，仅作出处标注；未复制上游源码或正文。示例中的 `127.0.0.1`、`853`、`53`、`lab.test`、`cskf-lab-dot-ok`、`./certs/*`、时间戳、端口与查询 ID 均为隔离靶场虚构或占位值；文中不含真实域名、公网 IP、真实证书、私钥、令牌与凭据。



