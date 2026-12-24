# AUTOSAR 与 SecOC（R-DEEP-079）

本目录归档 AUTOSAR SecOC（安全车载通信，Secured I-PDU、新鲜度值 FV 与消息认证码 MAC）及信任域隔离的机制与源码拆解，仅用于授权台架与离线静态研究，不向道路车辆发送受保护报文或密钥。

- [机制与源码拆解.md](机制与源码拆解.md)：Secured I-PDU 组成（Authentic I-PDU、截断 FV、截断 MAC）、`openAUTOSAR/classic-platform`（Arctic Core，AUTOSAR 4.1.2 快照）`SecOC.c` 收发验证循环、硬编码密钥/无新鲜度线上传输等实现缺口与 PduR 桥接、信任域隔离与网关转发白名单（证据状态：`静态摘录`）。
- [检测映射.md](检测映射.md)：MAC 校验失败、新鲜度回滚/不同步、重放、SecOC 内部 DET 覆盖缺口与网关白名单违规的观测信号、字段约定与误报排除清单（证据状态：`静态摘录`）。
- [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：Arctic Core `SecOC.c`、`SecOC.h`、`SecOC_Types.h`、`PduR_SecOC.c`、`CanIf.h` 与 GPLv2 许可归档（**独立归档，不并入自写 MIT 内容**）。

相关阅读：[车载总线与诊断/README.md](../README.md)、[CAN与CANFD/机制与源码拆解.md](../CAN与CANFD/机制与源码拆解.md)。
