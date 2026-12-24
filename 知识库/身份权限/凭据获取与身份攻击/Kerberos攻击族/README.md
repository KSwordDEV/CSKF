# Kerberos 攻击族

本专题是"红队深水区"第二批 D4，聚焦 Active Directory 中针对 Kerberos 的攻击族：AS-REP Roasting、Kerberoasting、黄金/白银票据、S4U2Self/S4U2Proxy 与委派、票据请求链（Pass the Ticket）。内容以 RFC 4120/3961/4121/4757 和 Rubeus、impacket、Certipy、atomic-red-team 的固定提交源码为基础，做静态阅读与逐段注释，给出协议机理、利用前提与失败条件、Windows 事件/日志特征与检测方向。本专题不提供可直接执行的攻击命令。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 协议流（AS-REQ/TGS-REQ、PA-ENC-TIMESTAMP、PAC、RFC 4120/3961/4757）、五类手法原理与代码逐段拆解、前提与失败条件、日志特征、常见误解、版本差异 |
| [拆解注释/README.md](拆解注释/README.md) | 注释对应表与约定 |
| [拆解注释/01-as-rep-roasting.md](拆解注释/01-as-rep-roasting.md) | AS-REP Roasting：Rubeus `Roast.ASRepRoast`、`Ask.NoPreAuthTGT`、impacket `GetNPUsers.py` |
| [拆解注释/02-kerberoasting.md](拆解注释/02-kerberoasting.md) | Kerberoasting：Rubeus `Roast.Kerberoast`、`GetTGSRepHash`、`DisplayTGShash`、impacket `GetUserSPNs.py` |
| [拆解注释/03-forge-ticket.md](拆解注释/03-forge-ticket.md) | 黄金/白银票据：Rubeus `ForgeTicket.cs`、`Golden.cs`、`Silver.cs`、impacket `ticketer.py`、`secretsdump.py` |
| [拆解注释/04-s4u-delegation.md](拆解注释/04-s4u-delegation.md) | S4U2Self/S4U2Proxy 与委派：Rubeus `S4U.cs`、`TGS_REQ.cs`、impacket `getST.py`、`getPac.py` |
| [拆解注释/05-ticket-request-chain.md](拆解注释/05-ticket-request-chain.md) | 票据请求链：Rubeus `Ask.cs`、`AS_REQ.cs`、`PA_ENC_TS_ENC.cs`、impacket `kerberosv5.py`、Certipy `pkinit.py`/`kerberos.py` |
| [检测映射.md](检测映射.md) | 观测层次、字段、判据、Sigma/YARA/Suricata 方向、盲区与规避面、静态验证方法、库内检测目录链接 |
| [上游原文/README.md](上游原文/README.md) | 各上游 URL、固定提交、版本、许可、取得日期、选取范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 逐文件 SHA-256 校验表 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 0-1 节：术语与 KDC 协议流、票据格式。
2. 再按需要读第 2-5 节（AS-REP Roasting → Kerberoasting → 票据伪造 → S4U/委派）并对照 [拆解注释/](拆解注释/README.md) 的逐段注释。
3. 看第 6-7 节：前提/失败条件汇总、Windows 事件与日志特征、常见误解、版本差异。
4. 需要落地检测时看 [检测映射.md](检测映射.md) 与 [上游原文/README.md](上游原文/README.md)。
5. 需要核对出处时查 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/Kerberos攻击族.md)。

## 相邻链接

- [凭据获取与身份攻击（上级）](../README.md)
- [Kerberoasting与哈希传递-T1558.003-T1550.002](../Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- [ADCS与PKI攻击](../ADCS与PKI攻击/README.md)
- [NTLM与认证中继](../NTLM与认证中继/README.md)
- [LSASS保护与凭据读取](../LSASS保护与凭据读取/README.md)
- [AtomicRedTeam](../AtomicRedTeam/)
- [开源红队工具手册 · Rubeus](../../../参考资料/引用原文/开源红队工具手册/Rubeus/README.md)、[impacket](../../../参考资料/引用原文/开源红队工具手册/impacket/README.md)、[Certipy](../../../参考资料/引用原文/开源红队工具手册/Certipy/README.md)
- [检测响应](../../../检测响应/README.md)

## 证据状态

- **静态阅读与哈希核对已完成**：`上游原文/` 共 53 个上游文件 + `上游原文/README.md`，全部收录于 `上游原文/SHA256SUMS.txt` 并逐条核对（见 `SHA256SUMS.txt`）。所有行号与行为描述来自 2026-12-20 取得的固定提交快照。
- **未执行**：未运行任何 Rubeus、impacket、Certipy、mimikatz 或 atomic-red-team 命令；未在域环境中复现任何攻击；未做任何 MTP/权限验证。文中所有"会发生什么"均为静态阅读结论。
- **版本标注**：每条引用注明文件相对路径与行号；RFC 引用注明条款与行号；外部检测规则注明库内相对路径。
- **登记未归档**：RFC 4556（PKINIT）、MS-KILE/MS-ADTS 等未归档，仅在需要处引用并在 [上游原文/README.md](上游原文/README.md) 的"未归档"中注明。

## 来源与许可

| 来源 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| [redcanaryco/atomic-red-team](https://github.com/redcanaryco/atomic-red-team) | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | MIT | `T1558.001/.002/.003/.004`、`T1550.003` 的 md/yaml 与 LICENSE |
| [ly4k/Certipy](https://github.com/ly4k/Certipy) | `3ae34426c58d266a1979ff9607514c3d7fe1aa21` | MIT | `forge.py`、`kerberos.py`、`pkinit.py` 与 LICENSE |
| [fortra/impacket](https://github.com/fortra/impacket) | `0b1d15555abfcc71c9990b84e7a50d5008488107` | Apache 系修改版许可（Apache 文本替换为 Impacket） | `GetNPUsers.py`、`GetUserSPNs.py`、`getPac.py`、`getST.py`、`getTGT.py`、`secretsdump.py`、`ticketer.py`、`krb5/{crypto,kerberosv5,pac}.py` 与 LICENSE |
| [IETF RFC 4120/4121/3961/4757](https://www.rfc-editor.org/) | 无仓库提交（rfc-editor 文本，取得 2026-12-20） | IETF Trust 文档许可（`Copyright (C) The Internet Society` / `The IETF Trust`） | 4 个 RFC 纯文本 |
| [GhostPack/Rubeus](https://github.com/GhostPack/Rubeus) | `74215f68ea70bd6a66c008da91bf5fe21d20b154` | BSD-3-Clause | `Commands/{Asktgs,Asktgt,Asreproast,Golden,Kerberoast,S4u,Silver}.cs`、`lib/{Ask,Crypto,ForgeTicket,Roast,S4U}.cs`、`lib/krb_structures/*`、LICENSE |

取得日期：2026-12-20（上游文件）；2026-12-21（来源说明）。逐条许可原文与 SPDX 核对见 [上游原文/README.md](上游原文/README.md)。

## 相邻目录

- 上级：[凭据获取与身份攻击](../README.md)
- 同级：[LSASS保护与凭据读取](../LSASS保护与凭据读取/README.md)、[ADCS与PKI攻击](../ADCS与PKI攻击/README.md)、[NTLM与认证中继](../NTLM与认证中继/README.md)、[令牌与权限模型](../令牌与权限模型/README.md)
- 相关专文：[Kerberoasting与哈希传递-T1558.003-T1550.002](../Kerberoasting与哈希传递-T1558.003-T1550.002.md)

## 使用边界

- 本专题是静态资料与检测研究，不包含可直接执行的命令、脚本或完整利用链参数；任一手法落地检测前请在授权环境中评估。
- 部分"版本差异"的结论（如 PAC 校验加固、Banning RC4）依据公开时间线与源码注释，未在本库做实测，实施前以目标环境为准。
- 引用上游源码时请保留原始许可与固定提交；不改写许可条款。

## 出处

- 上游文件与校验：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)
- 来源说明：[知识库/参考资料/来源说明/红队与对抗/Kerberos攻击族.md](../../../参考资料/来源说明/红队与对抗/Kerberos攻击族.md)
- 交付记录：工作包 handoff 不随库发布，取得与校验说明见来源说明。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
