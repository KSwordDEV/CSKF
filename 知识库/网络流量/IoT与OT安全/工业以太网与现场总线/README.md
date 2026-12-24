# 工业以太网与现场总线

本目录归档工业以太网与串行现场总线机制、帧结构与只读核查方法，面向授权实验台和隔离镜像口，默认被动抓包/只读，不向生产总线发送写请求。

| 编号 | 文档 | 范围 | 证据状态 |
| --- | --- | --- | --- |
| R-DEEP-019 | [PROFINET机制与识别.md](PROFINET机制与识别.md) | PROFINET DCP/RT/IRT 帧结构、GSDML 与识别核对 | 静态摘录 |
| R-DEEP-020 | [EtherCAT帧与邮箱.md](EtherCAT帧与邮箱.md) | EtherCAT 帧/数据报、ESC 寄存器、CoE/FoE 邮箱与周期数据 | 静态摘录 |
| R-DEEP-021 | [PROFIBUS与ModbusRTU.md](PROFIBUS与ModbusRTU.md) | PROFIBUS DP（RS-485/GSD）与 Modbus RTU（CRC/功能码/广播）及网关边界 | 静态摘录 |
| R-DEEP-022 | [HART与工业无线.md](HART与工业无线.md) | HART 7/HART-IP、WirelessHART（802.15.4/TDMA/会话密钥）与 ISA100.11a 安全对照 | 静态摘录 |
| B-DEEP-028 | [CCLink与DeviceNet基线.md](CCLink与DeviceNet基线.md) | CC-Link IE/CC-Link 与 DeviceNet（CIP 对象、CAN 帧 ID）资产识别、帧频与异常基线 | 文档核对 |

上游原文与许可见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。通用工控测绘、检测与安全边界见 [测绘与分区](../工控协议命令卡/测绘与分区.md)、[OT检测](../工控协议命令卡/OT检测.md)、[安全边界](../工控协议命令卡/安全边界.md)；EtherNet/IP 命令卡见 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md)。
