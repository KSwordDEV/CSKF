# 防盗与 TPMS

本目录归档车端防盗应答器（ISO 14443-A / ISO 18092 FeliCa）与 TPMS（315/433 MHz 传感器 ID、125 kHz 低频唤醒）的静态机制拆解、只读观察命令卡和检测映射，仅限自有设备、授权台架与屏蔽环境。

- [机制与源码拆解.md](机制与源码拆解.md)：ATQA/UID/SAK、FeliCa/ISO 18092 帧路径、TPMS 帧布局、`id`/`flags`/`learn`/`wakeup`/`mic` 字段与完整性口径（静态摘录）。
- [命令卡/TPMS与应答器只读观察.md](命令卡/TPMS与应答器只读观察.md)：Proxmark3 只读识别与 rtl_433 被动解码命令、预期输出与失败分支（文档核对）。
- [检测映射.md](检测映射.md)：应答器认证失败、TPMS ID 突现与学习/唤醒标志的观测字段、基线和误报边界。
- [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：Proxmark3（GPL v3）与 rtl_433（GPL v2）固定提交原文归档。

关联阅读：[RFID高频.md](../../../网络流量/无线与射频安全/命令卡/无线命令卡/RFID高频.md)、[SDR接收.md](../../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md)、[滚动码与RKE](../滚动码与RKE/README.md)。
