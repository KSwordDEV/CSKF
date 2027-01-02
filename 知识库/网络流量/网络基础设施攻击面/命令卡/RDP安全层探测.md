# RDP 安全层与加密能力探测（R-KALI-161）

- 服务：RDP（Terminal Services，`ms-wbt-server`） ｜ 端口：3389/tcp（默认，可用 `<PORT>` 覆盖） ｜ 动作：枚举安全层与加密等级、读取 NLA 主机信息、核对协议与加密支持矩阵 ｜ 工具：`nmap`（NSE `rdp-enum-encryption`、`rdp-ntlm-info`）、`rdp-sec-check`、`perl` ｜ 适用系统与版本：Kali Rolling 的 `nmap-common 7.993+dfsg-1kali1`（`nselib/rdp.lua` 与上游 v7.992 同源）；`rdp-sec-check 0.9-beta`（master `d0cc143e`，2021-04-04）与 CPAN `Encoding::BER 1.02` ｜ 前提：仅限书面授权与隔离靶场；无需账户凭据，只要 3389/tcp 可达；两个工具都会与目标建立多次连接并触发 RDP 协商，可能被 IPS/EDR 记录；`rdp-sec-check` 仅支持 IPv4 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<HOSTS_FILE>`、`<OUT_FILE>`、`<SEC>`、`<N>`、`<NMAP_DATA_DIR>` ｜ 证据状态：文档核对

## 安全层与加密等级枚举（NSE）

`nmap -Pn -p 3389 --script rdp-enum-encryption <TARGET_IP>`
条件：目标 3389/tcp 可达且只需要安全层与加密矩阵时使用；脚本 portrule 为 `shortport.port_or_service(3389, "ms-wbt-server")`，端口号 3389 本身即可命中。
作用：脚本对 Native RDP(0)、SSL(1)、CredSSP/NLA(3)、RDSTLS(4)、CredSSP with Early User Auth(8) 五种安全层各发一次 X.224 Connection Request，再对 40/56/128-bit RC4 与 FIPS 140-1 四种加密方法各发一次 MCS Connect Initial；默认输出 `Security layer`、`RDP Encryption level` 与 `RDP Protocol Version` 三组结果。
`nmap -Pn -p <PORT> -sV --script rdp-enum-encryption <TARGET_IP>`
条件：RDP 改在非 3389 端口或需要同时确认服务名时使用。
作用：`port_or_service` 的协议默认 `tcp`、状态默认 `open`/`open|filtered`；非 3389 端口必须由 `-sV` 识别出 `ms-wbt-server` 才会触发脚本，否则脚本静默跳过，不会报错。
`nmap -Pn -p 3389 --script rdp-enum-encryption -d <TARGET_IP>`
条件：需要看到被拒绝的安全层与协商错误码时使用。
作用：非调试模式只打印 `SUCCESS`（服务器未返回 rdpNegData 时打印 `Unknown`）；`-d` 让 `nmap.debugging() > 0`，失败项显示为 `FAILED (SSL_REQUIRED_BY_SERVER)` 等，错误码表 1–5 来自脚本 `ERRORS`，6（`SSL_WITH_USER_AUTH_REQUIRED_BY_SERVER`）不在表内会显示 `Unknown`。
`nmap --script-help rdp-enum-encryption`
条件：核对本机 Nmap 是否附带该脚本、分类与用法时使用。
作用：输出脚本说明与分类 `safe, discovery`；Kali 的脚本位于 `/usr/share/nmap/scripts/rdp-enum-encryption.nse`。

## NLA 主机信息与版本线索

`nmap -Pn -p 3389 --script rdp-ntlm-info <TARGET_IP>`
条件：目标启用 CredSSP/NLA 且已授权读取主机名与版本线索时使用；脚本属于 `default` 分类，`-sC`/`-A` 也会自动执行。
作用：脚本请求 `PROTOCOL_SSL|PROTOCOL_HYBRID|PROTOCOL_HYBRID_EX`（1|2|8），完成 TLS 后发送空凭据 NTLMSSP Negotiate，解析响应中的 `Target_Name`、`NetBIOS_Domain_Name`、`NetBIOS_Computer_Name`、`DNS_Domain_Name`、`DNS_Computer_Name`、`DNS_Tree_Name`、`Product_Version`（主.次.构建号）与 `System_Time`；未匹配到 `NTLMSSP` 响应时不输出任何字段。
`nmap -Pn -p <PORT> -sV --script rdp-enum-encryption,rdp-ntlm-info <TARGET_IP>`
条件：需要一次取得安全层矩阵与 NLA 主机信息时使用；非 3389 端口同样要求 `-sV` 能识别服务。
作用：两个脚本共用 `nselib/rdp.lua` 的 TPKT/ASN.1 解析与 5 秒套接字超时，但各自建立连接；输出按脚本名分段，互不依赖。

## rdp-sec-check 协议与加密矩阵

`perl rdp-sec-check.pl <TARGET_IP>:<PORT>`
条件：需要在不依赖 Nmap 的情况下核对 `PROTOCOL_RDP`、`PROTOCOL_SSL`、`PROTOCOL_HYBRID` 支持与 40/56/128-bit/FIPS 加密矩阵时使用；仅 IPv4。
作用：位置参数按 `host:port` 解析（未写端口默认 3389），先测试三种安全层，再用 `enc_hex` 00/01/02/08/10 测试 Standard RDP Security 的加密方法与服务器加密等级，最后输出协议支持、加密等级、加密方法与 issue 四段汇总；启动横幅为 `rdp-sec-check v0.9-beta`。
`perl rdp-sec-check.pl --timeout <SEC> --retries <N> <TARGET_IP>`
条件：链路慢或被目标限速、需要控制等待时间时使用。
作用：`--timeout` 默认 10 秒，脚本用 `alarm` 同时限制 `connect` 与 `recv`；`--retries` 默认 2，失败计数大于该值才打印 `ERROR: failed to connect N time(s)`，因此总尝试次数为 N+1。
`perl rdp-sec-check.pl --file <HOSTS_FILE> --outfile <OUT_FILE>`
条件：批量核对授权清单并保留输出时使用；`--outfile` 以 `>` 打开，会覆盖同名文件。
作用：`--file` 每行一个 `ip:port`（主机名会解析，失败行打印 `[W] Unable to resolve host ...` 后跳过）；`--outfile` 通过脚本内置的 `Tie::Tee` 同时写屏幕与文件；`--verbose` 虽被 `GetOptions` 接受，但源码中没有任何使用点，不改变输出。
`perl rdp-sec-check.pl --help`
条件：核对参数名与运行方式时使用。
作用：打印用法并以 0 退出；脚本没有 `--version`，版本只出现在启动横幅与结束行。
`perl -MEncoding::BER -e 'print "ok\n"'`
条件：首次运行前确认 Perl 依赖可用时使用。
作用：`rdp-sec-check` 只依赖 CPAN 模块 `Encoding::BER`（1.02）；缺失时 Perl 在编译期报 `Can't locate Encoding/BER.pm` 并以 255 退出。

## 脚本版本与缺陷核对

`grep -n "pcall(Response.ConnectionConfirm.parse(data))" /usr/share/nmap/nselib/rdp.lua`
条件：在 Kali Rolling 核对 `rdp-enum-encryption` 是否受 7.993 包中旧写法影响时使用。
作用：Kali `nmap-common 7.993+dfsg-1kali1` 的 `rdp.lua` 命中 `return pcall(Response.ConnectionConfirm.parse(data))`；该写法把解析结果（表）交给 `pcall` 调用，而不是把 `data` 作为参数传给解析函数，按 Lua 语义返回 `false, "attempt to call a table value"`，脚本会把这段错误文本当作结果输出。
`grep -n "pcall(Response.ConnectionConfirm.parse, data)" /usr/share/nmap/nselib/rdp.lua`
条件：核对是否已应用上游修复或使用自备脚本目录时使用。
作用：Nmap master 在 2026-11-23 以提交 `843b78e` 改为 `return pcall(Response.ConnectionConfirm.parse, data)`（上游 issue #3592/#3593）；该修复未进入 Kali 7.993 包，命中这一行说明已修复。
`nmap --datadir <NMAP_DATA_DIR> -Pn -p 3389 --script rdp-enum-encryption <TARGET_IP>`
条件：需要在 Kali 7.993 上继续使用该 NSE 脚本时使用；`<NMAP_DATA_DIR>` 是复制出的数据目录，需含 `nselib/`、`scripts/` 与 `nmap-service-probes`。
作用：`--datadir` 替换 Nmap 的脚本与库搜索根目录；把上游修复版 `nselib/rdp.lua` 放进 `<NMAP_DATA_DIR>/nselib/` 后脚本改用修复版解析；目录不完整会导致脚本或服务探测缺失，测试后删除副本。

## 预期输出与失败分支

- `rdp-enum-encryption` 成功时的典型输出：`Security layer` 下并列 `CredSSP (NLA): SUCCESS`、`CredSSP with Early User Auth: SUCCESS`、`Native RDP: SUCCESS`、`RDSTLS: SUCCESS`、`SSL: SUCCESS`（`table.sort` 按字母排序）；`RDP Encryption level: High`；`40-bit RC4`/`56-bit RC4`/`128-bit RC4`/`FIPS 140-1` 的 `SUCCESS`；以及 `RDP Protocol Version:` 行（`rdp.lua` 的映射值自带前导空格，输出常见两个空格）。
- 加密等级映射为 `None`、`Low`、`Client Compatible`、`High`、`FIPS Compliant`，映射不到时显示 `Unknown`；未协商出协议版本时整行不输出。非调试模式看不到失败的加密方法；`-d` 下失败方法才追加 `FAILURE`（无错误码）。
- 老系统（如 Windows XP SP3）不返回 rdpNegData，安全层显示 `Unknown` 而不是失败；此时不能据此判断支持或不支持。全部协议都返回失败时仍可能输出加密等级段，应按段落分别判读，不要只看某一行。
- 连接失败、收到短包或非 0xD0/0xF0 响应时，`rdp.lua` 返回 `Failed connecting to server`、`Packet too short` 或 `Received unhandled packet`；套接字超时固定 5 秒，目标限速时表现为脚本无输出或报错。
- Kali 7.993 的 `pcall` 缺陷会使 `rdp-enum-encryption` 直接输出 `attempt to call a table value` 一类错误文本；升级 Nmap、改用自备修复脚本目录或改用 `rdp-sec-check` 取得同一组结论。
- `rdp-ntlm-info` 在目标未启用 NLA、TLS 重连失败或响应中没有 `NTLMSSP` 时不输出字段；脚本注释也说明不能只用协商层判断 NLA 是否强制（Windows Server 2008 仅配 RDP Security 时仍可能接受 TLS 并进入 CredSSP 协商）。
- `rdp-sec-check` 成功时以 `[+] Summary of protocol support`、`[+] Summary of RDP encryption support`、`[+] Summary of security issues` 分段，issue 名称包括 `NLA_SUPPORTED_BUT_NOT_MANDATED_DOS`、`NLA_NOT_SUPPORTED_DOS`、`SSL_SUPPORTED_BUT_NOT_MANDATED_MITM`、`ONLY_RDP_SUPPORTED_MITM`、`WEAK_RDP_ENCRYPTION_SUPPORTED`、`NULL_RDP_ENCRYPTION_SUPPORTED`、`FIPS_SUPPORTED_BUT_NOT_MANDATED`；汇总行顺序来自 Perl 哈希遍历，逐次运行可能不同，脚本化处理应按行匹配而不是按位置。
- `rdp-sec-check` 超时打印 `[W] Timeout on recv. Results may be unreliable.`，连接失败打印 `[W] Timeout on connect. Retrying...` 与 `ERROR: failed to connect N time(s)`，无法建套接字打印 `[E] Unable to create socket`；正常跑完退出 0，缺目标时 `die $usage`、域名解析失败、缺少 `Encoding::BER` 均以 255 退出。
- `rdp-sec-check` 用 `IO::Socket::INET` 与 `inet_ntoa`，只处理 IPv4；把 IPv6 字面量写成 `host:port` 会被按最后一个冒号拆错，IPv6 目标应改用 Nmap 的 `-6`（并确认脚本与服务识别可用）。
- 普通 TLS 客户端（如 `openssl s_client`）不能直接替代本卡：RDP 要求先完成 X.224 协商再开始 TLS，直接对 3389 发 TLS ClientHello 通常得不到证书；证书线索应在 RDP 协商成功后再取。

## 对应检测观测

- 网络侧：单一来源在数秒内对 3389/tcp 建立约 9 次短连接（5 种安全层 + 4 种加密方法，脚本每次间隔 0.2 秒），X.224 Connection Request 中出现固定 Cookie，Nmap 的请求固定携带 `Cookie: mstshash=nmap`（`rdp.lua` 硬编码值），`rdp-sec-check` 旧式请求为固定 `Cookie: mstshash=root`；这是两个工具最直接的流量指纹。
- 协商与 TLS：SSL/CredSSP 探测会在 X.224 响应后发起 TLS ClientHello（通常不带 SNI），随后断开；Suricata/Zeek 的 `rdp`/`ssl` 日志可记录协商结果、证书与 JA3/JA4。Zeek `rdp.log` 字段（`security_protocol`、`cookie`、`result` 等）见 [Zeek rdp.log 说明](../../网络检测工程/Zeek官方手册/阅读/logs/rdp.md)。
- 主机侧：枚举不提交凭据，通常不会产生 Security 4624 或 `Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational` 1149（网络认证成功）；只有后续口令尝试失败才出现 4625。启用 Sysmon 时发起方主机可见事件 3（网络连接）；目标侧以终端服务通道、进程与安全日志为准，不能用事件 3 缺失反推未发生连接。
- 边界与代理：防火墙/NAT/代理日志中的 3389 短连接突发、连接时长与字节数明显低于真实会话；共享出口 IP 下需结合授权任务单与时间窗关联，不能只凭端口判定扫描。
- ATT&CK：网络服务发现对应 T1046（Network Service Discovery）；RDP 远程服务本身对应 T1021.001（Remote Services: Remote Desktop Protocol）。检测规则与日志字段映射见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，RDP 登录与会话观测见 [RDP 连接与受限场景](../../网络与内网移动/横向移动机制/命令卡/Windows横向/RDP.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`：仅按 Kali 包内脚本、上游固定提交与工具源码核对命令、默认值、输出格式与退出码，未对任何 RDP 服务执行扫描或登录。
- Nmap 脚本：上游 tag `v7.992` 的 `scripts/rdp-enum-encryption.nse`（SHA-256 `ad7cfc159032e8b8886c05ce9ff4a5c0647814072499786961f30aaf057f6d5e`）与 `scripts/rdp-ntlm-info.nse`（`efd5b69213c1ca081e246388e63e98ae591be9f560d0d4a4d2c170d6b253b2a6`）、`nselib/rdp.lua`（`d26c03f17039e41c633d52ec7b66c8d25ae2040731d251dd6a3dbccbe5da77fa`），<https://github.com/nmap/nmap/tree/v7.992>；`master` 提交 `8a229adbab13afbcbc0ccdc3d67091392ae92031`（2026-12-27），`pcall` 修复提交 `843b78e694`（2026-11-23，issue #3592/#3593）。脚本按 `Same as Nmap` 许可，见 <https://nmap.org/book/man-legal.html>。
- Kali 包：`nmap-common 7.993+dfsg-1kali1`（`nmap-common_7.993+dfsg-1kali1_all.deb`，SHA-256 `5dab1f1a52c8340e4a5a219162a13342cd0c1b2a28f4ee5590e48af7616626df`），从包内提取的 `rdp.lua` 与上游 v7.992 一致、`rdp-enum-encryption.nse` 与 `rdp-ntlm-info.nse` 与 master 一致；Kali 包页记录 2026-12-14 接收、2026-12-16 迁入 kali-rolling，<https://pkg.kali.org/pkg/nmap>；取得 2026-12-31 UTC。
- `rdp-sec-check`：Portcullis Labs，master 提交 `d0cc143ecc1b`（2021-04-04），版本 `0.9-beta`，<https://github.com/portcullislabs/rdp-sec-check>；脚本头声明 GPL-2.0；依赖 CPAN `Encoding::BER 1.02`（2015-12-17，作者 JAW，MetaCPAN 许可字段为 unknown，POD 未声明，再分发前需自行核对）。`rdp-sec-check` 不在 Kali 默认源（`pkg.kali.org/pkg/rdp-sec-check` 返回 404），需自取脚本。
- 协议背景：MS-RDPBCGR（Remote Desktop Protocol: Basic Connectivity and Graphics Remoting）安全层与 `RDP_NEG_REQ`/`RDP_NEG_RSP`/`RDP_NEG_FAILURE` 定义、`TS_UD_SC_SEC1` 加密等级/方法字段，<https://learn.microsoft.com/openspecs/windows_protocols/ms-rdpbcgr/>；Microsoft 文档按 CC BY 4.0。
- 适用条件：Kali Rolling/授权 Linux 环境；非 Kali 发行版的 Nmap 脚本版本可能不同，Windows 自带 Nmap 的脚本目录与 `--datadir` 行为需另核对。
