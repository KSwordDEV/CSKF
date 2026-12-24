# 外设接口与 DMA 信任边界

本目录归档 USB HID 注入/设备模拟（BadUSB/Facedancer）与 PCIe DMA、IOMMU、Thunderbolt 设备授权两类外设攻击面的机制拆解与只读核对方法。内容仅面向自有或书面授权的隔离测试主机与台架，不提供针对第三方终端的投递或攻击步骤。

| 编号 | 文档 | 范围 | 证据状态 |
| --- | --- | --- | --- |
| R-DEEP-074 | [BadUSB与Facedancer.md](BadUSB与Facedancer.md) | USB HID 报告描述符、Facedancer 键盘设备与枚举特征、按键注入前提与授权边界 | 静态摘录 |
| R-DEEP-075 | [PCIe-DMA与Thunderbolt.md](PCIe-DMA与Thunderbolt.md) | IOMMU/VT-d DMA 重映射与中断重映射、Thunderbolt 安全级别与授权、DMA 防护观测 | 静态摘录 |

上游源码、内核文档与许可见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。通用 USB 与可移动介质演练卡见 [USB与物理媒介.md](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/命令卡/初始访问命令卡/USB与物理媒介.md)，IO 虚拟化基础见 [IO虚拟化.md](../../../云与容器/虚拟化安全/CTF-Wiki/基础机制/IO虚拟化.md)。
