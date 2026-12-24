# ISO 15118 与 Plug & Charge

本目录归档车端（EVCC）与充电桩（SECC）之间 ISO 15118-2/-20 的链路发现与封装、TLS 证书链、XMLDSig 与 Plug & Charge 合同证书授权机制拆解及检测映射，仅用于授权台架、隔离充电设施与离线日志分析，不向真实车辆或充电桩发送控制报文。

- [机制与源码拆解.md](机制与源码拆解.md)：SDP/V2GTP 封装、会话建立与 TLS 证书链校验、V2G 消息签名/验签、合同证书安装/更新与授权字段（静态摘录）。
- [检测映射.md](检测映射.md)：握手失败、证书链校验失败、合同证书与签名异常、状态机与 Profile 降级的观测字段、行为链与误报边界（静态摘录）。
- [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：`ecog-io/iso15118` 0.9.0（Apache-2.0）固定提交原文归档。

关联阅读：[OCPP/机制与源码拆解.md](../OCPP/机制与源码拆解.md)、[V2G与BMS/机制与源码拆解.md](../V2G与BMS/机制与源码拆解.md)、[TCU与Telematics机制.md](../../车载以太网与车端计算/IVI_TCU与车端计算/TCU与Telematics机制.md)。
