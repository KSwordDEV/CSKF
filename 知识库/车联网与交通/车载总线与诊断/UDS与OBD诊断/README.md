# UDS 与 OBD 诊断（R-DEEP-080）

本目录归档 ISO 14229-1 UDS（0x10/0x22/0x27/0x31/0x34–0x37 等）、ISO 15765-2 ISO-TP 与 ISO 15031-5 / SAE J1979 OBD-II 的机制拆解、隔离台架只读代码卡与检测映射。严禁连接道路车辆或运行中的安全关键总线。

- [机制与源码拆解.md](机制与源码拆解.md)：UDS 会话、读 DID、安全访问种子/密钥与失败 NRC、例程与下载上传链（ALFID/块序号），ISO-TP 四类 PCI 帧与流控参数，以及 OBD-II Mode 01/03/04/09 与 PID 解码公式（`文档核对`）。
- [代码卡/UDS只读诊断脚本.md](代码卡/UDS只读诊断脚本.md)：只放行 `virtual` 或 `vcanN` 接口、仅允许 `10 01`/`22`/`19 02` 三类的只读 UDS 脚本 `uds_readonly_bench.py`（默认干跑、`--selftest` 纯标准库自检通过；证据状态 `文档核对`）。
- [检测映射.md](检测映射.md)：会话切换、安全访问失败计数（`0x35/0x36/0x37` 与 `0x24`）、DTC 4 字节记录步长与状态字节位掩码、ISO-TP 异常与误报边界（`文档核对`）。
- [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：`udsoncan` v1.26.1（MIT）与 `python-can-isotp` v2.0.7（MIT）、`python-OBD`（GPL-2.0-or-later，**独立归档，不并入自写 MIT 内容**）源码与许可。

相关阅读：[车载总线与诊断/README.md](../README.md)、[SOMEIP与DoIP/机制与源码拆解.md](../../车载以太网与车端计算/SOMEIP与DoIP/机制与源码拆解.md)（DoIP `0x8001` 承载 UDS）。
