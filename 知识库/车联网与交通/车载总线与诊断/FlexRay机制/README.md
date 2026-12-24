# FlexRay 机制

本目录归档 FlexRay 3.1.1（对应 ISO 17458 系列）的帧头字段、周期与时隙编码、静态/动态段、双通道冗余、时钟同步线索及 SavvyCAN 调度分析模型，仅作只读机制拆解与台架复现边界设计。

| 文档 | 说明 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 对照 Wireshark `packet-flexray` 与 SavvyCAN FlexRay 解析/调度代码拆解帧头、slot/cycle、通道与同步标志 | 静态摘录 |
| [案例与复现边界.md](案例与复现边界.md) | 只读台架复现目标、前置条件、可验证范围与不可复现部分、判定口径 | 静态摘录 |

上游原文与许可见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。同系列 CAN/CAN FD 见 [机制与源码拆解.md](../CAN与CANFD/机制与源码拆解.md)。
