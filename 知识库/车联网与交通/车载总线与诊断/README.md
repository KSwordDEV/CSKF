# 车载总线与诊断

本目录按总线类型归档车载网络机制、上游源码拆解、命令卡与实验室复现边界。所有内容面向授权台架、隔离 `vcan`、离线抓包或经书面授权的离线 ECU/车辆，禁止接入道路车辆或运行中的安全关键总线。

| 编号 | 文档/目录 | 范围 | 证据状态 |
| --- | --- | --- | --- |
| R-DEEP-076 | [CAN与CANFD/机制与源码拆解.md](CAN与CANFD/机制与源码拆解.md) | CAN 2.0B/CAN FD 帧结构、BRS/ESI、位定时、错误帧与 BusOff；映射命令卡 | 文档核对 |
| R-DEEP-077 | [LIN总线/机制与源码拆解.md](LIN总线/机制与源码拆解.md) | LIN 2.2A/ISO 17987 调度表、同步间隔场、增强校验和与诊断；配置拆解 | 文档核对 |
| R-DEEP-078 | [FlexRay机制/机制与源码拆解.md](FlexRay机制/机制与源码拆解.md) | FlexRay 3.1.1 静态/动态段、双通道冗余、时钟同步与台架复现边界 | 静态摘录 |
| R-DEEP-079 | [AUTOSAR与SecOC/README.md](AUTOSAR与SecOC/README.md) | AUTOSAR SecOC 新鲜度/MAC、Arctic Core 源码缺口、信任域隔离与检测映射 | 静态摘录 |
| R-DEEP-080 | [UDS与OBD诊断/README.md](UDS与OBD诊断/README.md) | UDS 0x10/0x22/0x27/0x31/0x34–0x37、ISO-TP、OBD-II 机制、台架只读脚本与检测映射 | 文档核对 |
| R-DEEP-081 | [CANfuzz与SavvyCAN/README.md](CANfuzz与SavvyCAN/README.md) | SavvyCAN GUI/JS/DBC 机制、复现边界与确定性变异实验台代码卡 | 文档核对 |

各主题的只读命令卡位于对应子目录的 `命令卡/` 下；上游源码与许可见各子目录的 `上游原文/README.md`。
