# 上游原文说明：GNU Radio 3.11 与 SoapySDR 物理层流图（R-DEEP-052）

本目录归档 `知识库/网络流量/专网与定位/代码卡/GNU_Radio物理层流图.md` 引用的上游源码、GRC 块定义与许可证，取得与归档日期均为 **2026-12-24**。文件按上游原样复制，未改动字符；SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：gnuradio/gnuradio（GNU Radio 3.11）

- 仓库 URL：<https://github.com/gnuradio/gnuradio>
- 固定版本：标签 `v3.11.0.0git`（`git clone --depth 1 --branch v3.11.0.0git`），提交 `3d4d9a4245b9e126d7119a7c81905c0d5423233b`
- 取得时间：2026-12-24
- 许可：GPL-3.0-or-later（见 [gnuradio/COPYING](gnuradio/COPYING)）。GPL 上游独立归档，不并入自写 MIT 内容。

| 文件 | 内容说明 |
| --- | --- |
| [gnuradio/COPYING](gnuradio/COPYING) | GNU GPL v3 许可全文 |
| [gnuradio/gr-soapy/grc/soapy_source.block.yml](gnuradio/gr-soapy/grc/soapy_source.block.yml) | GRC Soapy Source 块定义：参数 `samp_rate`、`dev_args`、`stream_args`、各通道 `center_freq`/`gain` 等及生成 Python 模板（`from gnuradio import soapy`、`soapy.source(dev, type, nchan, dev_args, stream_args, tune_args, settings)` 与 `set_sample_rate`、`set_frequency`、`set_gain_mode` 调用序列，第 425 行起） |
| [gnuradio/gr-soapy/grc/soapy_hackrf_source.block.yml](gnuradio/gr-soapy/grc/soapy_hackrf_source.block.yml) | Soapy HackRF Source GRC 块参数：`samp_rate`、`bandwidth`、`center_freq`、`amp`、`gain`（IF Gain 0–40 dB）、`vga`（VGA Gain 0–62 dB） |
| [gnuradio/gr-soapy/lib/block_impl.cc](gnuradio/gr-soapy/lib/block_impl.cc) | `gr-soapy` 底层 `block_impl` 方法实现：`set_sample_rate`（第 433 行）、`set_frequency`（第 462 行）、`set_bandwidth`（第 522 行）、`set_gain_mode`/`set_gain`（第 580/603 行）、`set_frequency_correction`（第 670 行：先检查 `has_frequency_correction`，设备不支持且非 0 时抛异常） |
| [gnuradio/gr-analog/python/analog/wfm_rcv.py](gnuradio/gr-analog/python/analog/wfm_rcv.py) | WBFM 接收层级块：`fm_demod_gain = quad_rate / (2 * math.pi * max_dev)`（第 42 行）、`quadrature_demod_cf`、去加重 `fm_deemph` 与低通滤波器构造 |
| [gnuradio/gr-analog/lib/quadrature_demod_cf_impl.cc](gnuradio/gr-analog/lib/quadrature_demod_cf_impl.cc) | 正交解调核心：`volk_32fc_x2_multiply_conjugate_32fc` 共轭相乘后取 `d_gain * gr::fast_atan2f(imag, real)`（第 50–52 行），FM 与 FSK 频偏转幅度原理一致 |
| [gnuradio/gr-digital/include/gnuradio/digital/clock_recovery_mm_ff.h](gnuradio/gr-digital/include/gnuradio/digital/clock_recovery_mm_ff.h) | Mueller & Müller 位同步块 `clock_recovery_mm_ff` 参数定义：`omega`（每符号采样数初值）、`gain_omega`、`mu`、`gain_mu`、`omega_relative_limit`（第 67–77 行）及输入对称性/峰值条件说明（第 30–40 行） |

未归档说明：HackRF/USRP B200 专有驱动插件（`SoapyHackRF`、`SoapyUHD`/UHD 本体）不在本仓库内；正文 HackRF/USRP 驱动参数与 `hackrf_info`、`uhd_find_devices` 仅作授权设备核对命令列出，标注版本前提。

## 来源 2：pothosware/SoapySDR

- 仓库 URL：<https://github.com/pothosware/SoapySDR>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `756886fdae059444f26b9ac03a166af402a61df0`
- 取得时间：2026-12-24
- 许可：Boost Software License 1.0（见 [SoapySDR/LICENSE_1_0.txt](SoapySDR/LICENSE_1_0.txt)）。非 MIT 上游独立归档，不并入自写 MIT 内容。

| 文件 | 内容说明 |
| --- | --- |
| [SoapySDR/LICENSE_1_0.txt](SoapySDR/LICENSE_1_0.txt) | Boost Software License 1.0 文本 |
| [SoapySDR/include/SoapySDR/Device.hpp](SoapySDR/include/SoapySDR/Device.hpp) | SoapySDR 设备接口：`setAntenna`（第 547 行）、`setFrequencyCorrection`（第 671 行）、`setGain`（第 725/734 行）、`setFrequency`（第 801 行）、`setSampleRate`（第 884 行）、`setBandwidth`（第 921 行）等签名与参数方向 `SOAPY_SDR_RX`/`SOAPY_SDR_TX` 说明 |
| [SoapySDR/apps/SoapySDRUtil.cpp](SoapySDR/apps/SoapySDRUtil.cpp) | `SoapySDRUtil` 命令行帮助字符串（第 54–69 行）：`--info`、`--find[="driver=foo,..."]`、`--probe`、`--sparse`、`--args` 等，及 `--find` 无设备时输出 `No devices found!`（第 174 行） |

## 未核对项

- 未在本机安装或运行 GNU Radio 3.11、`gnuradio-companion`、SoapySDR 驱动模块，也未连接 HackRF One 或 USRP B200；代码卡证据状态为 `文档核对`。
