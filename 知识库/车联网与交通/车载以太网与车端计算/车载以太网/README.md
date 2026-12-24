# 车载以太网（R-DEEP-082）

本目录归档车载以太网 100BASE-T1/1000BASE-T1 物理层与链路层（IEEE 802.1Q VLAN、IEEE 802.1AE MACsec、IEEE 802.1AS gPTP）机制拆解及 `tshark` 只读抓包命令卡，仅面向授权镜像口、TAP 与隔离台架接口。

- [机制与源码拆解.md](机制与源码拆解.md)：单对线物理层与 MAC 层分界、VLAN TCI（PCP/DEI/VID）、MACsec SecTAG/SCI/PN/ICV 与加密可见性边界、gPTP/PTP v2 消息类型与 802.1AS 时间戳差异，逐条对照 Wireshark v4.6.9 解析器源码（`静态摘录`）。
- [命令卡/车载以太网只读抓包.md](命令卡/车载以太网只读抓包.md)：`tshark` 4.6.x 接口枚举、限时限数被动抓包（`-n`、BPF 捕获过滤与显示过滤器区分）、VLAN/MACsec/gPTP 离线 `-Y` 与 `-T fields` 字段导出及 `tshark -G fields` 自检命令（`文档核对`）。
- [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：Wireshark v4.6.9（commit `2d548b197c7582332f143c15259e1650aff7cc26`，GPL-2.0-or-later）`packet-vlan.c`、`packet-macsec.c`、`packet-ptp.c`、`packet-eth.c` 与许可归档（**独立归档，不并入自写 MIT 内容**）。

相关阅读：[车载以太网与车端计算/README.md](../README.md)、[SOMEIP与DoIP/机制与源码拆解.md](../SOMEIP与DoIP/机制与源码拆解.md)。
