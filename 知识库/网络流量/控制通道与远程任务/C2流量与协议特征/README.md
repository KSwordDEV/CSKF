# C2 流量与协议特征

本专题研究 **C2 控制通道在网络上的形状**：分阶段下载（stager）、HTTP(S) 的 Malleable C2 profile、域前置与重定向器、TLS 指纹（JA3/JA4）、DNS 隧道（dnscat2 的帧格式与编码），以及 QUIC/WebSocket 等较新的载体。目标不是背记某个工具的“特征码”，而是把每类通道的**协议结构、字段来源与可观测面**讲清楚，从而知道在 Zeek/Suricata/主机日志上应该看哪一层、哪些特征可迁移、哪些是易改的弱特征。

- 定位：红队深水区第二批专题 **F3**；父级 [控制通道与远程任务](../README.md)（已有 Caldera、Sliver、Stockpile 等专题，本专题不重复其内容，仅在需要时用相对链接引用）。
- 证据状态：**未执行 / 静态阅读**。所有结论来自对固定 commit 源码与文档的阅读，未编译、未运行任何上游程序，未抓包验证。
- 取得日期：上游原文归档 2026-12-20；来源说明 2026-12-21。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文档（约 6300 汉字）：四个可观测平面、stager、Malleable profile、域前置/重定向、JA3、JA4、dnscat2 DNS 隧道、QUIC/WebSocket、横向对比、版本口径不一致、静态复现路径、出处 |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据、规则方向（YARA / Sigma / Suricata / Zeek）、盲区表、静态验证方法、库内关联目录、出处 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的索引，以及与主文档章节的对应表 |
| [拆解注释/dnscat2-包格式与帧解析注释.md](拆解注释/dnscat2-包格式与帧解析注释.md) | 5 字节帧头、SYN/MSG/FIN/PING/ENC 五类 body，Ruby 服务端与 C 客户端双向对照 |
| [拆解注释/dnscat2-加密与签名注释.md](拆解注释/dnscat2-加密与签名注释.md) | P-256 ECDH、SHA3-256 密钥派生、Salsa20、6 字节截断签名、封装顺序 |
| [拆解注释/dnscat2-DNS隧道编码注释.md](拆解注释/dnscat2-DNS隧道编码注释.md) | 长度预算宏、hex 编码与 62 字符切段、TXT/MX/CNAME/A/AAAA 编码器、服务端解码 |
| [拆解注释/JA3与JA4指纹构造注释.md](拆解注释/JA3与JA4指纹构造注释.md) | JA3 五段公式与 GREASE 过滤；JA4 的 a/b/c 三段、排序哈希、四个输出变体 |
| [拆解注释/Malleable-C2-jQuery-profile注释.md](拆解注释/Malleable-C2-jQuery-profile注释.md) | jquery-c2.4.9.profile 的 http-stager/http-get/http-post、数据变换、域前置 Host、DNS/TCP/SMB/SSH 字段 |
| [上游原文/README.md](上游原文/README.md) | 归档来源、commit、许可、选取范围、JA4+ 取舍、仅登记来源、SHA256SUMS 说明 |

## 阅读顺序

1. 先看 [README.md](README.md)（本文）与 [上游原文/README.md](上游原文/README.md)，知道证据边界（静态阅读、未执行）。
2. 读 [机制与源码拆解.md](机制与源码拆解.md) 第 1–4 节：建立“stager / HTTP profile / 域前置”的整体图，确认它们各自的**网络可观测面**。
3. 读第 5–6 节（JA3/JA4）与第 7 节（dnscat2 DNS 隧道）——这是本专题的两块源码级硬骨头；配合对应注释篇目读行号。
4. 读第 8–9 节（QUIC/WebSocket、横向对比），再读第 10 节（版本口径不一致），避免把文档口径当实现。
5. 最后读 [检测映射.md](检测映射.md)：把上面的特征落到日志字段与规则方向，并读第 4 节盲区表。
6. 需要逐段核对时，回查 [拆解注释/](拆解注释/README.md) 与 `上游原文/` 的行号。

## 证据状态与使用边界

- **未执行**：本专题没有运行任何上游程序（dnscat2 客户端/服务端、ja3 脚本、ja4 Zeek 插件、Cobalt Strike 与 Malleable profile 均未加载/编译/执行），没有抓包，没有跑 IDS，没有加载 Sigma/YARA/Suricata 规则。
- **静态阅读**：所有行号、公式、字段均来自 `上游原文/` 中的固定 commit 文件；行号以本地副本为准（与上游 commit 一致，未改一字）。逐文件校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **规则方向非成品**：检测映射里的 YARA/Sigma/Suricata 片段是**方向示例**，未在真实流量/日志上验证，误报率未知；请勿直接用于生产而不经测试与基线。
- **不提供可执行载荷/复现脚本**：本专题不包含任何可直接运行的工具、载荷或一键复现脚本；对上游程序的运行请自行评估合规与隔离环境。
- **许可边界**：`ja4/` 中 JA4 本体（BSD-3-Clause）已归档；JA4+ 家族（FoxIO License 1.1）**未复制**，仅登记。`threatexpress/malleable-c2` 为 GPL-3.0，已随附 LICENSE 全文。`rsmudge/Malleable-C2-Profiles` 无 LICENSE，**仅登记未复制**。

## 来源与许可一览

| 子目录 | 上游 | commit | 许可 |
| --- | --- | --- | --- |
| `上游原文/dnscat2/` | https://github.com/iagox86/dnscat2 | `42f8d783488836c0e24ff25571684170be0a0cc2` | BSD-3-Clause |
| `上游原文/ja3/` | https://github.com/salesforce/ja3 | `502cc6395811c54743b0561419d61900a6df3ff7` | BSD-3-Clause |
| `上游原文/ja4/` | https://github.com/FoxIO-LLC/ja4 | `97a6b51e0ca1d8b0ee9861c7a43e7501940724ef` | JA4 本体 BSD-3-Clause；JA4+ FoxIO License 1.1（未复制） |
| `上游原文/malleable-c2-threatexpress/` | https://github.com/threatexpress/malleable-c2 | `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8` | GPL-3.0 |
| （仅登记）https://github.com/rsmudge/Malleable-C2-Profiles | 同上 | `26323784672913923d20c5a638c6ca79459e8529` | 无 LICENSE（未复制） |

完整的选取范围、JA4+ 取舍与校验方式见 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md)。

## 相邻目录

- [../README.md](../README.md) —— 控制通道与远程任务（父级专题总览）
- [../Sliver/README.md](../Sliver/README.md)、[../Sliver架构与C2配置拆解.md](../Sliver架构与C2配置拆解.md) —— Sliver C2 的配置与架构（stager 另见其文档）
- [../Caldera/README.md](../Caldera/README.md)、[../Stockpile/README.md](../Stockpile/README.md) —— 同父级专题
- [../控制通道审计隔离与停止条件.md](../控制通道审计隔离与停止条件.md) —— 控制通道实验的安全边界
- [../../终端检测机制深挖/README.md](../../../检测响应/终端检测机制深挖/README.md) —— 载荷/内存层检测（stage 的二进制伪装、AMSI 等）
- [../../免杀与终端规避/README.md](../../../检测响应/免杀与终端规避/README.md) —— 载荷侧规避
- [../../初始访问与多阶段利用/README.md](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md) —— stager 的前置环节
- [../../../检测响应/Sigma规则/README.md](../../../检测响应/Sigma规则/README.md)、[../../../检测响应/YARA文件规则/README.md](../../../检测响应/YARA文件规则/README.md)、[../../../检测响应/Suricata流量检测/README.md](../../../检测响应/Suricata流量检测/README.md)、[../../../检测响应/网络入侵检测/README.md](../../../检测响应/网络入侵检测/README.md)、[../../../检测响应/Sysmon日志采集/README.md](../../../检测响应/Sysmon日志采集/README.md)、[../../../检测响应/威胁狩猎/README.md](../../../检测响应/威胁狩猎/README.md) —— 规则落地与主机观测
- [../../../网络流量/Zeek日志/Zeek隧道与封装/说明.md](../../../网络流量/Zeek日志/Zeek隧道与封装/说明.md)、[../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md](../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)、[../../../网络流量/Zeek日志/Zeek抓包丢失与引擎状态/说明.md](../../../网络流量/Zeek日志/Zeek抓包丢失与引擎状态/说明.md) —— Zeek 字段与抓包可信度
- [../../../网络流量/DNS解析/用 TShark 导出 DNS 查询名与查询类型.md](../../../网络流量/DNS解析/用 TShark 导出 DNS 查询名与查询类型.md)、[../../../网络流量/DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md](../../../网络流量/DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md)、[../../../网络流量/DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md](../../../网络流量/DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md) —— DNS 字段与关联

## 出处

- 上游原文与许可：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)
- 来源说明（取得日期 2026-12-21）：[../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md](../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md)
- 写作范例参考（同库）：[../../终端检测机制深挖/AMSI架构与绕过/README.md](../../../检测响应/终端检测机制深挖/AMSI架构与绕过/README.md)、[../../终端检测机制深挖/AMSI架构与绕过/检测映射.md](../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
