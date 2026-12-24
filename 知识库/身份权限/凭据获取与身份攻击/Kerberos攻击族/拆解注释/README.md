# Kerberos 攻击族 · 拆解注释

本目录是 [机制与源码拆解.md](../机制与源码拆解.md) 的逐段伴随注释：每篇取一段上游源码，逐行说明它在协议上对应什么、在什么条件下成立、留下什么痕迹。所有行号均相对 `上游原文/`，对应固定提交版本（见各篇头部与 [上游原文/README.md](../上游原文/README.md)）。注释不是独立教程，请配合正篇阅读。

## 对应表

| 注释文件 | 对应上游文件（相对 `上游原文/`） | 行范围 | 讲什么 |
| --- | --- | --- | --- |
| [01-as-rep-roasting.md](01-as-rep-roasting.md) | `rubeus/Rubeus/lib/Roast.cs`、`rubeus/Rubeus/lib/Ask.cs`、`impacket/examples/GetNPUsers.py` | `Roast.cs:16-250`、`Ask.cs:87-221`、`GetNPUsers.py:98-196` | 无预认证 AS-REQ 的触发位、`KDC_ERR_PREAUTH_REQUIRED`、`$krb5asrep$` 格式 |
| [02-kerberoasting.md](02-kerberoasting.md) | `rubeus/Rubeus/lib/Roast.cs`、`rubeus/Rubeus/Commands/Kerberoast.cs`、`impacket/examples/GetUserSPNs.py` | `Roast.cs:299-1036`、`Kerberoast.cs:150-253`、`GetUserSPNs.py:155-470` | SPN 过滤、etype 选择、`$krb5tgs$` 拆分、`tgtdeleg` |
| [03-forge-ticket.md](03-forge-ticket.md) | `rubeus/Rubeus/lib/ForgeTicket.cs`、`rubeus/Rubeus/Commands/Golden.cs`、`Silver.cs`、`impacket/examples/ticketer.py` | `ForgeTicket.cs:17-1010`、`Golden.cs:394-438`、`Silver.cs:234-512`、`ticketer.py:108-1050` | `KERB_VALIDATION_INFO`、PAC 三层校验和、票据加密与 kvno |
| [04-s4u-delegation.md](04-s4u-delegation.md) | `rubeus/Rubeus/lib/S4U.cs`、`rubeus/Rubeus/lib/krb_structures/TGS_REQ.cs`、`impacket/examples/getST.py`、`getPac.py` | `S4U.cs:9-600`、`TGS_REQ.cs:24-396`、`getST.py:268-520`、`getPac.py:53-198` | `PA-FOR-USER`、`additional-tickets`、`PA-PAC-OPTIONS`/RBCD、Bronze Bit |
| [05-ticket-request-chain.md](05-ticket-request-chain.md) | `rubeus/Rubeus/lib/Ask.cs`、`AS_REQ.cs`、`PA_ENC_TS_ENC.cs`、`impacket/impacket/krb5/kerberosv5.py`、`certipy/certipy/lib/pkinit.py`、`kerberos.py` | `Ask.cs:37-416`、`kerberosv5.py:83-466`、`pkinit.py:69-324` | 正常 AS/TGS 获取、`PA-ENC-TIMESTAMP`、AP-REQ/key usage、PKINIT |

## 注释约定

- 每篇顶部写明：上游位置、对应原文链接、固定提交、代码围栏说明、为什么拿它当样例。
- 代码块只摘录关键片段，完整原文请沿「对应原文」链接进入 [上游原文/](../上游原文/README.md)；`// 原文：` / `# 原文：` 开头的行是注释者加的定位，不是上游代码。
- 行号按 2026-12-20 的固定提交快照标注；上游后续提交会偏移。
- 所有内容为静态阅读所得；未执行任何命令、脚本或攻击操作。

## 相关

- 机制全貌：[机制与源码拆解.md](../机制与源码拆解.md)
- 检测对应：[检测映射.md](../检测映射.md)
- 来源与许可：[上游原文/README.md](../上游原文/README.md)、[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)

<!-- kb-navigation:start -->

- [01-as-rep-roasting.md](01-as-rep-roasting.md)
- [02-kerberoasting.md](02-kerberoasting.md)
- [03-forge-ticket.md](03-forge-ticket.md)
- [04-s4u-delegation.md](04-s4u-delegation.md)
- [05-ticket-request-chain.md](05-ticket-request-chain.md)

<!-- kb-navigation:end -->
