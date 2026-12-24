# LIN 总线

本目录归档 LIN 2.2A / ISO 17987 的帧头（Break/Sync/PID 奇偶）、Classic/Enhanced 校验和、PCLIN 调度表配置、诊断帧 `0x3C`/`0x3D` 与只读观察方法。

| 文档 | 说明 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 对照 `linux-lin` 与 Wireshark `packet-lin` 拆解 LIN 帧、校验和、调度表与诊断/休眠字段 | 文档核对 |
| [命令卡/LIN调度表只读观察.md](命令卡/LIN调度表只读观察.md) | PCLIN 配置解析、`tshark` 字段统计、逻辑分析仪与 `sllin` 只读采样 | 文档核对 |

上游原文与许可见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。物理层采样解码配合 [逻辑分析仪.md](../../../二进制/固件与硬件安全/命令卡/固件命令卡/逻辑分析仪.md)，同系列 CAN/CAN FD 见 [机制与源码拆解.md](../CAN与CANFD/机制与源码拆解.md)。
