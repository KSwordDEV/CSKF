# 卫星与定位

本目录整理卫星通信链路协议、终端协议栈、GNU Radio 接收流图与 GNSS 信号/干扰欺骗机制材料。内容基于归档 ETSI/CCSDS 标准 PDF 与上游 GNU Radio OOT 源码静态摘录，面向授权频段的被动接收、链路分析与检测字段设计；不涉及对第三方卫星链路的干扰、注入或未授权接收。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [机制长文/](机制长文/README.md)

<!-- kb-navigation:end -->

## 范围与边界

- 链路协议：DVB-S2/S2X（ETSI EN 302 307-1/-2）帧结构、PLHEADER 与 VL-SNR；CCSDS 131.0-B-5 同步/编码/伪随机化、132.0-B-3 TM 传输帧与 FECF。
- 系统与终端：VSAT 星形/网状拓扑、DVB-RCS2 回传概述；Iridium/Inmarsat/Starlink 公开终端协议栈轮廓（商用规范未归档）。
- 接收实现：GNU Radio `gr-dvbs2rx` 与 `gr-ccsds` 流图、IQ 输入与解码参数逐段注释；仅授权频段被动接收。
- GNSS：信号与干扰欺骗机制见既有 `GNSS信号与干扰欺骗机制.md`（R-DEEP-049）。
- 证据状态：机制长文与接收流图卡均为静态摘录。

## 相关导航

- [网络流量总览](../README.md)
- [SDR 接收命令卡](../无线与射频安全/命令卡/无线命令卡/SDR接收.md)
- [上游原文说明（机制长文）](机制长文/上游原文/README.md)
- [上游原文说明（代码卡）](代码卡/上游原文/README.md)
- [RED-HANDOFF](../../../RED-HANDOFF.md)
