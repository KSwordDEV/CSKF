# 专网与定位

本目录收录窄带数字专网（TETRA、DMR Tier II/III、P25 Phase 1/2）的加密与鉴权机制、授权频段被动监测与离线回放，UWB（IEEE 802.15.4z HRP UWB/BPRF 与 FiRa MAC）测距定位物理层安全，以及 GNU Radio 3.11 + SoapySDR 通用 FM/ASK/FSK 物理层解调流图代码卡。与 `蜂窝核心/`（移动蜂窝核心网信令）和 `../无线与射频安全/`（Wi-Fi、蓝牙、RFID/NFC、SDR 通用操作）互补，仅面向自有设备、屏蔽室/实验室或书面授权的频段被动观测。

## 文档与卡片索引

| 主题 | 文档 | 证据状态 |
| --- | --- | --- |
| ETSI TETRA（TEA1/2/3 与密钥层次）、DMR Tier II/III、P25 Phase 1/2 加密与鉴权机制 | [机制长文/TETRA_DMR_P25专网安全.md](机制长文/TETRA_DMR_P25专网安全.md)（R-DEEP-050） | 来源报告 |
| IEEE 802.15.4z、FiRa MAC、ToF/TDoA/AoA 与中继/测距放大/距离缩减前提 | [机制长文/UWB测距与定位安全.md](机制长文/UWB测距与定位安全.md)（R-DEEP-051） | 静态摘录 |
| GNU Radio 3.11 + SoapySDR 源、FM/ASK/FSK 解调、采样率与 ppm 校准代码卡 | [代码卡/GNU_Radio物理层流图.md](代码卡/GNU_Radio物理层流图.md)（R-DEEP-052） | 文档核对 |
| 授权频段被动监测与离线回放命令卡（`multimon-ng`/`dsd`/`trunk-recorder`/`tetra-rx`） | [../无线与射频安全/命令卡/无线命令卡/专网被动监测.md](../无线与射频安全/命令卡/无线命令卡/专网被动监测.md)（R-DEEP-050，与 R-RF-14 并列） | 来源报告 |

## 上游归档与相关导航

- 机制长文上游原文（`osmo-tetra`、`dsd`、`trunk-recorder`、`pica`、`arduino-dw1000`）：[机制长文/上游原文/README.md](机制长文/上游原文/README.md) 与 [SHA256SUMS.txt](机制长文/上游原文/SHA256SUMS.txt)。
- 代码卡上游原文（`gnuradio`、`SoapySDR`）：[代码卡/上游原文/README.md](代码卡/上游原文/README.md) 与 [SHA256SUMS.txt](代码卡/上游原文/SHA256SUMS.txt)。非 MIT/GPL/AGPL/Apache 上游均独立归档，不并入自写 MIT 内容。
- 相关目录：[卫星与定位](../卫星与定位/README.md)（含 GNSS 干扰欺骗机制）、[SDR 接收命令卡](../无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）、[网络流量总览](../README.md)、[RED-HANDOFF](../../../RED-HANDOFF.md)。

## 来源与许可

- 本 README 及各子目录导读为项目自写说明，采用 MIT；具体技术引用来源、固定提交、取得时间、许可与适用条件见各文档文末「来源与许可」节。
