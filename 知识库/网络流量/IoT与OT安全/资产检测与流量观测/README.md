# 资产检测与流量观测

本目录归档 IoT 资产指纹核查、消费级 IoT 协议检测映射与设备侧合规审计卡，面向自有/授权资产与隔离实验环境，默认被动抓包与只读核对，不进行批量扫描或第三方探测。

| 编号 | 文档 | 范围 | 证据状态 |
| --- | --- | --- | --- |
| B-DEEP-022 | [命令卡/IoT资产指纹核查.md](命令卡/IoT资产指纹核查.md) | mDNS/SSDP/WS-Discovery/ONVIF 指纹核查、nmap NSE、tshark 被动观测与公开测绘字段 | 文档核对 |
| B-DEEP-023 | [消费级IoT协议检测映射.md](消费级IoT协议检测映射.md) | Suricata 8.0.2 与 Zeek 8.0 对 MQTT/CoAP/mDNS/SSDP/RTSP/ONVIF 的解析能力、字段、规则方向与误报基线 | 文档核对 |
| B-DEEP-024 | [检查卡/IoT合规条款映射.md](检查卡/IoT合规条款映射.md) | ETSI EN 303 645、IEC 62443-4-2、NISTIR 8259A 与个保法映射到设备身份、口令、更新、日志留存与视频/个人数据审计项 | 文档核对 |

相关背景：[配网与本地发现/README.md](../配网与本地发现/README.md)、[摄像头与NVR/README.md](../摄像头与NVR/README.md)、[Mosquitto消息代理解析与ACL边界/检测映射.md](../Mosquitto消息代理解析与ACL边界/检测映射.md)、[工控协议命令卡/OT检测.md](../工控协议命令卡/OT检测.md)。
