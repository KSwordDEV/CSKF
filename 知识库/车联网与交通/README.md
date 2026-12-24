# 车联网与交通

本目录归档车载总线、诊断与交通/无人系统安全相关的机制拆解、命令卡与只读观测材料。当前只收授权台架、隔离虚拟接口与离线日志分析方法，不向道路车辆或生产总线发送帧。

## 子目录

- [车载总线与诊断/README.md](车载总线与诊断/README.md)：CAN/CAN FD、LIN、FlexRay 帧格式、调度与诊断边界。
- [车载以太网与车端计算/README.md](车载以太网与车端计算/README.md)：车载以太网、IVI/AAOS 与 TCU/Telematics 机制及检测映射。
- [钥匙准入与定位/README.md](钥匙准入与定位/README.md)：RKE/PKE 滚动码、防盗应答器与 TPMS 机制及只读观测。
- [OTA与合规/README.md](OTA与合规/README.md)：Uptane 2.1.0 车端 OTA、验签与防降级代码卡、R155/R156 与 ISO 21434 合规及检测映射。
- [EV充电与BMS/README.md](EV充电与BMS/README.md)：OCPP 1.6J/2.0.1、ISO 15118 与 Plug & Charge、V2G（ISO 15118-20/IEC 61850-90-7）与 BMS 数据完整性机制及检测映射。
- [ADAS与V2X/README.md](ADAS与V2X/README.md)：C-V2X PC5 与 IEEE 1609.2 消息安全、传感器对抗及 ADAS 决策—执行一致性观测。
- [铁路航空海事/README.md](铁路航空海事/README.md)：CBTC 移动闭塞与 DCS 观测、ETCS/Euroradio/RBC 与 GSM-R 机制及检测映射；含航空 ARINC/ADS-B/ACARS 与海事 AIS/ECDIS/NMEA 子目录。
- [无人机与机器人/README.md](无人机与机器人/README.md)：MAVLink 2 签名与飞控边界、DroneID/Remote ID、ROS 2/DDS/SROS 2 权限及工业机器人/AGV 调度安全。
- [检测取证/README.md](检测取证/README.md)：跨载具日志时间线对齐、NIST SP 800-86 取证链要求与脱敏检查卡。

## 上游原文与许可

各子目录的 `上游原文/README.md` 记录来源 URL、固定提交、取得时间、许可与文件说明。通用无线/射频命令卡中的 [CAN总线.md](../网络流量/无线与射频安全/命令卡/无线命令卡/CAN总线.md) 与射频卡 [CAN异常.md](../射频检测卡/CAN异常.md) 提供既有 CAN 基础与只读检测口径。
