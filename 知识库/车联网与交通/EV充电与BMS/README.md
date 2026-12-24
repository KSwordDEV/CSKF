# EV 充电与 BMS

本目录归档电动汽车充电通信（车—桩 ISO 15118、桩—云 OCPP）与双向充放电/电池管理系统（V2G 与 BMS）的机制拆解、只读观察代码卡与检测映射，仅用于授权台架、隔离充电设施与离线日志分析，不向真实车辆、充电桩、CSMS 或电网设备发送控制报文。

## 子目录

- [OCPP/README.md](OCPP/README.md)：OCPP 1.6J/2.0.1 WebSocket/JSON-RPC、授权与远程启动、证书轮换及检测映射（文档核对）。
- [ISO15118与PlugAndCharge/README.md](ISO15118与PlugAndCharge/README.md)：SDP/V2GTP、TLS 证书链、XMLDSig 与 Plug & Charge 合同证书授权机制及检测映射（静态摘录）。
- [V2G与BMS/README.md](V2G与BMS/README.md)：ISO 15118-20 双向功率传输、IEC 61850-90-7 电网支撑模型、BMS 数据完整性与网关隔离及检测映射（静态摘录）。

关联阅读：[TCU 与 Telematics 机制](../车载以太网与车端计算/IVI_TCU与车端计算/TCU与Telematics机制.md)、[AUTOSAR与SecOC/检测映射.md](../车载总线与诊断/AUTOSAR与SecOC/检测映射.md)、[IEC61850.md](../../网络流量/IoT与OT安全/工控协议命令卡/IEC61850.md)。
