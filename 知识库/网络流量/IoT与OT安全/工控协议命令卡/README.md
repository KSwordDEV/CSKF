# 工控协议命令卡

本目录按 RED-HANDOFF 第三十六节交付的 R-OT-01..12 场景卡（R-OT-10 为代码卡，见 [代码卡/](代码卡/README.md)）。一张卡对应一个工控协议或对象的一个只读动作，卡内并列多种工具的命令单元；仅适用于授权实验台与隔离仿真环境，默认只读，先评估停机与工艺影响，禁止直接对生产系统操作。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-OT-01 | [Modbus.md](Modbus.md) | Modbus/TCP 版本与单元标识读取 | 靶场实测 |
| R-OT-02 | [S7comm.md](S7comm.md) | S7comm 设备识别；补写 `s7scan`/`plcscan` 与 `s7-info` 参数边界 | 靶场实测（原卡）；文档核对（R-KALI-258 补写） |
| R-OT-03 | [DNP3.md](DNP3.md) | DNP3 链路与 Class 0 只读 | 靶场实测 |
| R-OT-04 | [IEC104.md](IEC104.md) | IEC 60870-5-104 识别与只读总召 | 靶场实测 |
| R-OT-05 | [OPCUA.md](OPCUA.md) | OPC UA 端点发现与节点浏览 | 靶场实测 |
| R-OT-06 | [EtherNetIP.md](EtherNetIP.md) | EtherNet/IP ListIdentity 与设备识别 | 靶场实测 |
| R-OT-07 | [BACnet.md](BACnet.md) | BACnet 设备与对象发现 | 靶场实测 |
| R-OT-08 | [PLC管理面.md](PLC管理面.md) | PLC/HMI/EWS 管理面核对 | 靶场实测 |
| R-OT-09 | [测绘与分区.md](测绘与分区.md) | 工控网络测绘与分区映射 | 靶场实测 |
| R-OT-11 | [OT检测.md](OT检测.md) | OT 协议流量检测与 Suricata 规则核验 | 靶场实测 |
| R-OT-12 | [安全边界.md](安全边界.md) | 工控实验安全边界与快照回滚 | 靶场实测 |
| R-KALI-256 | [RTSP与ONVIF.md](RTSP与ONVIF.md) | RTSP 方法/流参数与 ONVIF GetDeviceInformation 只读探测 | 文档核对 |

代码卡：[协议fuzz.md](代码卡/协议fuzz.md)（R-OT-10，工控协议 fuzz 实验台）。

补充主题：[IEC61850变电站协议/README.md](IEC61850变电站协议/README.md)（R-AUDIT-67，MMS/GOOSE/SV 机制与只读核查）；[IEC61850.md](IEC61850.md)（R-DEEP-018，MMS 端点浏览与 GOOSE/SV 离线 pcap 解析，文档核对）；[CoAP.md](CoAP.md)（R-KALI-255，CoAP 资源只读与写入探测，文档核对）；[RTSP与ONVIF.md](RTSP与ONVIF.md)（R-KALI-256，RTSP/ONVIF 摄像头只读探测，文档核对）。

<!-- kb-navigation:start -->

- [RTSP与ONVIF.md](RTSP与ONVIF.md)
| R-KALI-254 | [MQTT.md](MQTT.md) | MQTT 主题有界订阅、测试发布、TLS 与 ACL 失败判读 | 文档核对 |
补充主题：[IEC61850变电站协议/README.md](IEC61850变电站协议/README.md)（R-AUDIT-67，MMS/GOOSE/SV 机制与只读核查）；[IEC61850.md](IEC61850.md)（R-DEEP-018，MMS 端点浏览与 GOOSE/SV 离线 pcap 解析，文档核对）；[CoAP.md](CoAP.md)（R-KALI-255，CoAP 资源只读与写入探测，文档核对）；[MQTT.md](MQTT.md)（R-KALI-254，MQTT 主题订阅与测试发布，文档核对）。
- [MQTT.md](MQTT.md)
- [代码卡/](代码卡/README.md)
- [BACnet.md](BACnet.md)
- [DNP3.md](DNP3.md)
- [EtherNetIP.md](EtherNetIP.md)
- [IEC104.md](IEC104.md)
- [Modbus.md](Modbus.md)
- [OPCUA.md](OPCUA.md)
- [OT检测.md](OT检测.md)
- [PLC管理面.md](PLC管理面.md)
- [S7comm.md](S7comm.md)
- [安全边界.md](安全边界.md)
- [测绘与分区.md](测绘与分区.md)

<!-- kb-navigation:end -->
