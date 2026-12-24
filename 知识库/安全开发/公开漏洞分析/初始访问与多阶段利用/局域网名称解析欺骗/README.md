# 局域网名称解析欺骗

本专题静态拆解局域网内名称解析与启动配置协议的可伪造面：LLMNR、NetBIOS Name Service（NBT-NS）、Multicast DNS（mDNS）、DHCP 与 DNS。重点不在枚举攻击工具参数，而在解释查询怎样在本地链路上被看见、响应包凭哪些字段被客户端接受、Responder 相关源码怎样实现这些响应，以及蓝队能够从哪些观测点发现响应者并收紧客户端配置。

内容以 RFC、Microsoft Windows Server 文档和固定提交的 Responder 源码为依据。全部为静态阅读与文件校验，没有运行 Responder、构造实验网络、发送探测包或执行检测规则；下文区分“标准/文档规定”“源码实现”“检测设计推理”。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 五类协议的查询/响应结构、接受条件、Responder 调用链、版本与实现差异、失败现象和检测盲区 |
| [拆解注释/LLMNR投毒处理逐段注释.md](拆解注释/LLMNR投毒处理逐段注释.md) | `poisoners/LLMNR.py` 逐函数注释：查询名提取、应答构造、网络发送、IPv4/IPv6 分支与异常处理 |
| [拆解注释/DHCP响应构造与收发逐段注释.md](拆解注释/DHCP响应构造与收发逐段注释.md) | `poisoners/DHCP.py` 逐段注释：发现真实服务器、解析 Offer/Request/Inform/Discover、构造 ACK/Offer 与选项含义 |
| [检测映射.md](检测映射.md) | 网络、主机、DNS/DHCP 服务的观测点；Sigma/YARA/Suricata 规则方向；覆盖盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 三类来源、固定提交、许可、选中与排除范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 本专题新增上游文件的 SHA-256 清单 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1 节，建立“DNS 失败后回退到本地名称解析”的触发链，以及链路本地广播/组播为什么绕不过交换机单播隔离。
2. 按协议读第 2～6 节：LLMNR、NBT-NS、mDNS、DHCP、DNS。每节先看协议规定的包字段与接受条件，再看 Responder 实现怎样利用这些条件。
3. 对照两篇 [拆解注释](拆解注释/LLMNR投毒处理逐段注释.md)，需要补 DNS 细节时查 [Responder DNS 服务器源码](上游原文/responder/servers/DNS.py) 与 [共享的应答包构造代码](../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/packets.py)。
4. 最后读 [检测映射.md](检测映射.md)：先分清哪些事件是“攻击已发生”的强信号，哪些只是客户端降级配置的弱信号，再考虑隔离网络里的验证顺序。
5. 许可与来源复核查 [上游原文/README.md](上游原文/README.md) 和 [来源说明](../../../../参考资料/来源说明/红队与对抗/局域网名称解析欺骗.md)。

## 证据状态

- **标准与官方文档**：RFC 2131（DHCP，Standards Track，1997）、RFC 4795（LLMNR，Informational，2007）、RFC 5452（DNS 伪造抗性，Standards Track，2009）、RFC 6762（mDNS，Standards Track，2013），以及 Windows Server 文档中安全基线、SMB 签名、DHCP 授权与事件、DNS 日志、DirectAccess 本地名称解析说明。原文保留在 [上游原文/](上游原文/README.md)。
- **源码**：Responder 固定提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`（GPL-3.0）。本专题保存 LLMNR、NBT-NS、mDNS、DHCP 投毒器、配置文件和 DNS 服务器源码；`Responder.py`、`packets.py`、`settings.py` 与 README 未重复存储，以相对链接引用 [NTLM 与认证中继既有归档](../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/README.md)。
- **校验**：已对 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 所列文件运行 `sha256sum -c`，结果与各来源说明一致。
- **未实测**：没有在实验室交换机、Windows 客户端或域控上抓包，也没有运行任何 Responder 模块或规则。检测映射中的字段和阈值判断来自 RFC、官方文档与源码控制流，不等于产品版本上的实测结果。

## 来源与许可摘要

- RFC 文本来自 RFC Editor 公开文本；许可与复制条件见各 RFC 文件头、[上游原文/README.md](上游原文/README.md) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/局域网名称解析欺骗.md)。RFC 2131 声明分发不受限制；2007、2009、2013 年的文档带 IETF Trust 版权与 BCP 78 条款。
- Microsoft 文档来自 `MicrosoftDocs/windowsserverdocs` 固定提交 `2bba87e96cb3fca7eecb177c4a75686160c4742d`；仓库正文采用 CC BY 4.0，许可证与代码许可证分别保留为 [LICENSE](上游原文/windowsserverdocs/LICENSE) 与 [LICENSE-CODE](上游原文/windowsserverdocs/LICENSE-CODE)。
- Responder 采用 GPL-3.0，源码头部与 [LICENSE](上游原文/responder/LICENSE) 已保留。本文的协议说明与检测设计为原创摘要，不改变被引源码的许可。
- MITRE ATT&CK 的 T1557 与 T1557.001 仅在来源说明中登记链接，未复制正文；未将该页面表达当作已核实许可的再分发对象。

## 相邻目录

- 上级：[初始访问与多阶段利用](../README.md)
- 同批相邻专题：[反向代理钓鱼与 AiTM](../反向代理钓鱼与AiTM/README.md)
- 凭据侧衔接：[NTLM 与认证中继](../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md)（名称解析投毒之后，客户端主动向响应者发起认证；能否中继还取决于 SMB 签名、LDAP 签名与通道绑定等条件）
- 官方基线：[Microsoft 安全基线文档](../../../../参考资料/来源说明/红队与对抗/MicrosoftDocs-win32-AMSI与ETW.md) 与 `上游原文/windowsserverdocs` 中的 `osconfig-how-to-configure-security-baselines.md`

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
