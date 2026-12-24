# 专网与定位 / 代码卡

本目录收录授权频段的 SDR 物理层流图与离线 IQ 解调代码卡。代码只建立接收（RX）或离线文件处理链路，不实现射频发射；实际硬件接收须核对频段许可、衰减/天线配置与 `gr-soapy` 插件安装情况。

## 卡片索引

| 卡片 | 核心内容 | 证据状态 |
| --- | --- | --- |
| [GNU_Radio物理层流图.md](GNU_Radio物理层流图.md) | GNU Radio 3.11 + SoapySDR（HackRF One `driver=hackrf`、USRP B200 `driver=uhd`）或离线 `fc32` IQ 源，FM、OOK/ASK 包络、2FSK 鉴频与 M&M 符号同步三条支路，采样率/ppm/LNA/VGA/PGA 增益参数与 `py_compile`/AST/`SoapySDRUtil` 校验（R-DEEP-052） | 文档核对 |

## 相关导航

- 上游源码与许可说明：[上游原文/README.md](上游原文/README.md)；SHA-256 清单：[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)
- 通用 IQ 采集入口：[SDR接收.md](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）
- 卫星接收流图专题：[卫星接收流图与CCSDS配置拆解.md](../../卫星与定位/代码卡/卫星接收流图与CCSDS配置拆解.md)（R-DEEP-048）
- 上级目录：[专网与定位](../README.md)

## 来源与许可

- 本说明与代码卡自写部分为项目补写，采用 MIT；`gnuradio`（GPL-3.0-or-later）与 `SoapySDR`（BSL-1.0）上游原件独立归档于 `上游原文/`，不并入自写 MIT 内容。
