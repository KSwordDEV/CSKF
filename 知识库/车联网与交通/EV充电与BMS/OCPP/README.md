# OCPP 1.6J/2.0.1

本目录归档充电桩（CP）与充电站管理系统（CSMS）之间 OCPP 1.6J/2.0.1 的协议机制、开源实现源码拆解、只读报文观察代码卡与检测映射，仅用于授权台架、隔离实验网与离线日志分析，不连接真实充电桩、CSMS 或生产电网。

- [机制与源码拆解.md](机制与源码拆解.md)：WebSocket/JSON-RPC 消息骨架、Security Profile 1/2 传输层落点、`Authorize`/`StartTransaction`/`RemoteStartTransaction` 字段与 `InstallCertificate` 证书轮换（文档核对）。
- [检测映射.md](检测映射.md)：未授权远程启动、授权绕过、证书轮换失败、Profile 降级、JSON-RPC 结构滥用与安全事件通知的观测字段、行为链 O1–O6 与误报边界（文档核对）。
- [代码卡/OCPP只读报文观察配置.md](代码卡/OCPP只读报文观察配置.md)：离线/只读报文观察配置与字段抽取设计（文档核对）。
- [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：`lorenzodonini/ocpp-go` v0.19.0（MIT）固定提交原文归档。

关联阅读：[ISO15118与PlugAndCharge/机制与源码拆解.md](../ISO15118与PlugAndCharge/机制与源码拆解.md)、[V2G与BMS/检测映射.md](../V2G与BMS/检测映射.md)、[TCU与Telematics机制.md](../../车载以太网与车端计算/IVI_TCU与车端计算/TCU与Telematics机制.md)。
