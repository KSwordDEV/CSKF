# 协议命令卡

本目录收录网络协议抓包、分析与隧道相关的可复制命令卡，主要对应 `RED-HANDOFF.md` 的 R-PROTO 任务一行；另收录 R-KALI-684 dnsx 解析链诊断卡。

## 实测环境

- Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2。
- tcpdump 4.99.6 / libpcap 1.11.0、TShark 4.6.9、Suricata 8.0.8、dig 9.20.31、dnsx、massdns 1.1.0、OpenSSL 3.6.5、curl 8.22.0、smbclient（Samba 4.25.1）、socat、chisel、tcpflow、tcprewrite、ncat。
- 靶场：回环上的 BIND + nginx（18080/18443）+ aiohttp WebSocket（18081）+ smbd（445）+ sshd（2222）+ chisel（18090），配置与原始输出在 `work/redteam/lab-20261226/`（本地，不提交）。
- 证据状态标记：**靶场实测** 表示命令已在本机靶场跑过并留有输出；**文档核对** 表示本机未能运行（例如 Zeek 因 `libc6` 依赖冲突装不上），命令写法按官方文档核对。

## 索引

| 命令卡 | 覆盖任务 | 要点 |
| --- | --- | --- |
| [tcpdump基础.md](tcpdump基础.md) | R-PROTO-01 | 接口/权限、写读 pcap、计数排错；`-X`/`-XX` 载荷、`-l`/`-U` 缓冲、`-e` 链路头、`-Z` 降权与 `-w -` 管道 |
| [BPF过滤.md](BPF过滤.md) | R-PROTO-02 | host/port/portrange、TCP flags、载荷匹配、`-d` 调试 |
| [抓包轮转.md](抓包轮转.md) | R-PROTO-03 | `-C`/`-G`/`-W`/`-z`、SSH 远程抓包、editcap/mergecap |
| [tshark读取.md](tshark读取.md) | R-PROTO-04 | `-r`、`-Y`、`-q -z io,phs/conv/endpoints/http` |
| [tshark字段提取.md](tshark字段提取.md) | R-PROTO-05 | HTTP/DNS/TLS/SMB 字段、CSV、JSON/EK、时间格式 |
| [流跟踪与重组.md](流跟踪与重组.md) | R-PROTO-06 | `follow,tcp` 流号与协议、导出 HTTP 对象、WebSocket、tcpflow、`tls.keylog_file` 解密流程 |
| [显示过滤器.md](显示过滤器.md) | R-PROTO-07 | 比较/正则/组合速查与常见字段 |
| [协议还原.md](协议还原.md) | R-PROTO-08 | HTTP/2、WebSocket、压缩、TLS SNI、JA3 |
| [Zeek运行.md](Zeek运行.md) | R-PROTO-09 | 离线/实时运行、日志与 `zeek-cut`（文档核对） |
| [Zeek日志关联.md](Zeek日志关联.md) | R-PROTO-10 | uid 关联、按服务切分、时间窗与 Top 统计（文档核对） |
| [Zeek脚本.md](Zeek脚本.md) | R-PROTO-11 | 事件处理器、table、Log::create、调试（文档核对） |
| [Suricata运行.md](Suricata运行.md) | R-PROTO-12 | `-T`/`-S`/`-r`/`-k none`/`--set`、规则报错 |
| [SuricataEVE.md](SuricataEVE.md) | R-PROTO-13 | `eve.json` 事件计数、alert/http/dns 字段、stats.log |
| [Suricata配置.md](Suricata配置.md) | R-PROTO-14 | YAML 关键段、`--set`、自定义规则语法 |
| [dig排查.md](dig排查.md) | R-PROTO-15 | 记录类型、`+short`/`+tcp`/`+norecurse`、NXDOMAIN/SERVFAIL/超时 |
| [DNS解析链路诊断.md](DNS解析链路诊断.md) | R-KALI-684 | dnsx `-trace` 逐跳链、`-retry/-timeout/-hf/-raw` 诊断、`-resume` 续扫与 `-stream` 边界（文档核对） |
| [网络路径与跳数探测.md](网络路径与跳数探测.md) | R-KALI-017 | traceroute ICMP/TCP、tcptraceroute、mtr 报表、firewalk 网关 ACL 与 `-p`/`-S` 参数纠错（文档核对） |
| [DNS校验.md](DNS校验.md) | R-PROTO-16 | AXFR、`+dnssec`、DNSKEY/DS、区快照对比 |
| [DNS批量.md](DNS批量.md) | R-PROTO-17 | dnsx、massdns、限速与输入格式 |
| [TLS握手.md](TLS握手.md) | R-PROTO-18 | `s_client`、ALPN/SNI、证书校验与 curl `--cacert` |
| [端口连通性.md](端口连通性.md) | R-PROTO-19 | nc/ncat、`/dev/tcp`、curl 耗时、UDP 判定陷阱 |
| [隧道与转发.md](隧道与转发.md) | R-PROTO-20 | ssh `-L`/`-R`/`-D`、socat、chisel 正连/反连（`R:`） |
| [SMB观察.md](SMB观察.md) | R-PROTO-21 | smbclient、`smb2-security-mode`、pcap 中的 SMB2 命令 |
| [代理出口检查.md](代理出口检查.md) | R-PROTO-22 | 环境变量/`--proxy`、socks5h、误配的 200 陷阱、DNS 泄漏 |
| [IPv6检查.md](IPv6检查.md) | R-PROTO-23 | `ip -6 addr/route/neigh`、ping6、`ss -6`、AAAA 优先级 |
| [样本脱敏.md](样本脱敏.md) | R-PROTO-24 | sha256/capinfos、tcprewrite、editcap 裁剪去重、留档规范 |

## 相关目录

- 协议机制原文：[tcpdump与过滤表达式](../tcpdump与过滤表达式/README.md)、[Wireshark抓包](../Wireshark抓包/README.md)、[Suricata流量检测](../Suricata流量检测/README.md)、[Zeek日志](../Zeek日志/README.md)、[DNS解析](../DNS解析/README.md)。
- 内网横向中的信息收集卡：[横向移动机制/命令卡/信息收集](../网络与内网移动/横向移动机制/命令卡/信息收集/README.md)。
- 攻击面扫描卡：[扫描与结果判读](../../Web安全/扫描与结果判读/README.md)。
- 身份与证书：见 `知识库/身份权限/` 相关专题。

<!-- kb-navigation:start -->

- [BPF过滤.md](BPF过滤.md)
- [DNS批量.md](DNS批量.md)
- [DNS校验.md](DNS校验.md)
- [DNS解析链路诊断.md](DNS解析链路诊断.md)
- [IPv6检查.md](IPv6检查.md)
- [SMB观察.md](SMB观察.md)
- [SuricataEVE.md](SuricataEVE.md)
- [Suricata运行.md](Suricata运行.md)
- [Suricata配置.md](Suricata配置.md)
- [TLS握手.md](TLS握手.md)
- [Zeek日志关联.md](Zeek日志关联.md)
- [Zeek脚本.md](Zeek脚本.md)
- [Zeek运行.md](Zeek运行.md)
- [dig排查.md](dig排查.md)
- [tcpdump基础.md](tcpdump基础.md)
- [tshark字段提取.md](tshark字段提取.md)
- [tshark读取.md](tshark读取.md)
- [代理出口检查.md](代理出口检查.md)
- [协议还原.md](协议还原.md)
- [抓包轮转.md](抓包轮转.md)
- [显示过滤器.md](显示过滤器.md)
- [样本脱敏.md](样本脱敏.md)
- [流跟踪与重组.md](流跟踪与重组.md)
- [端口连通性.md](端口连通性.md)
- [网络路径与跳数探测.md](网络路径与跳数探测.md)
- [隧道与转发.md](隧道与转发.md)

<!-- kb-navigation:end -->
