# 交通与载具检测取证

本目录归档跨载具、跨平台的日志取证方法、时间线对齐与脱敏检查卡，所有操作仅在只读证据副本上执行，遵循保管链（Chain of Custody）与原始哈希核验原则。

## 文件与材料

| 文件/目录 | 说明 | 证据状态 |
| --- | --- | --- |
| [跨载具日志与时间线.md](跨载具日志与时间线.md) | NIST SP 800-86 取证原则摘录、PX4 ULog 二进制格式（pyulog 源码级字段/魔数/Dropout 与 `ulog2csv` 参数）与各载具日志时间陷阱、时钟偏差校正、HMAC 假名化与坐标固定平移脱敏、离线归一脚本与 E01–E11 取证签核检查卡 | 文档核对 |
| [上游原文/README.md](上游原文/README.md) | `PX4/pyulog` 固定 commit 源码（BSD-3-Clause）与 NIST SP 800-86 官方 PDF 原件及 `SHA256SUMS.txt` | 文档核对 |

## 关联材料

- 通用取证时间线卡：[时间线.md](../../取证检查卡/时间线.md)；证据报告链：[报告与证据链.md](../../取证检查卡/报告与证据链.md)。
- 关联数据源专题：[MAVLink与飞控](../无人机与机器人/MAVLink与飞控/README.md)、[ROS2与DDS安全](../无人机与机器人/ROS2与DDS安全/README.md)、[DroneID与RemoteID](../无人机与机器人/DroneID与RemoteID/README.md)、[航空ARINC与ADS-B_ACARS](../铁路航空海事/航空ARINC与ADS-B_ACARS/README.md)、[海事AIS_ECDIS_NMEA2000](../铁路航空海事/海事AIS_ECDIS_NMEA2000/README.md)。

## 来源与许可

本索引自写文字采用 MIT 许可，取得时间 2026-12-24；NIST SP 800-86 为美国政府公共领域出版物，`pyulog` 遵循 BSD-3-Clause，第三方材料独立归档不并入自写 MIT 内容。
