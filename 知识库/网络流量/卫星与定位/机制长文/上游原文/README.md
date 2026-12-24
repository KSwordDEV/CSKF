# 上游原文说明：GNSS 信号与干扰欺骗（R-DEEP-049）

本目录归档 `知识库/网络流量/卫星与定位/机制长文/GNSS信号与干扰欺骗机制.md` 引用的上游开源代码与许可证，取得与归档日期均为 **2026-12-24**。文件按上游原样复制，未改动字符；SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。若同目录有其他并行专题追加的文件，以本 README 各节与清单共同说明。

## 来源 1：osqzss/gps-sdr-sim（GPS L1 C/A 信号与电文仿真器）

- 仓库 URL：<https://github.com/osqzss/gps-sdr-sim>
- 固定版本：分支 `master` 浅克隆（`git clone --depth 1`），提交 `28ca29a6719475195e3aabd5930c4ed02d67190f`
- 取得时间：2026-12-24
- 许可：MIT（见 [gps-sdr-sim/LICENSE](gps-sdr-sim/LICENSE)，Copyright (c) 2015-2025 Takuji Ebinuma）。本上游独立归档，不并入自写 MIT 正文。
- 选取范围：仅复制 C 源文件、头文件与 `LICENSE`；仓库内 `IS-GPS-200.pdf` 为二进制且版权属美国政府/ICD 发布方、另有图片等附件，按归档约定未复制。

| 文件 | 内容说明 |
| --- | --- |
| [gps-sdr-sim/LICENSE](gps-sdr-sim/LICENSE) | MIT 许可原文 |
| [gps-sdr-sim/gpssim.c](gps-sdr-sim/gpssim.c) | `codegen`（C/A 码生成，第 134 行）、`eph2sbf`（子帧 1–5 电文编码，第 492 行起）、`computeRange`/`computeCodePhase`、`generateNavMsg`（第 1522 行）与命令行仿真入口 `main` |
| [gps-sdr-sim/gpssim.h](gps-sdr-sim/gpssim.h) | `N_SBF`、`N_DWRD_SBF`、`CA_SEQ_LEN = 1023`、`SECONDS_IN_WEEK` 等常量与数据结构 |

## 来源 2：GNSS-SDR/gnss-sdr（开源 GNSS 接收机）

- 仓库 URL：<https://github.com/GNSS-SDR/gnss-sdr>
- 固定版本：分支 `main` 浅克隆（`git clone --depth 1`），提交 `3fcb502aeb618968cd24492010fb8186f122efda`
- 取得时间：2026-12-24
- 许可：GPL-3.0-or-later（见 [gnss-sdr/COPYING](gnss-sdr/COPYING)，文件头 SPDX 标注 `GPL-3.0-or-later`）。GPL 上游独立归档，不并入自写 MIT 内容。

| 文件 | 内容说明 |
| --- | --- |
| [gnss-sdr/COPYING](gnss-sdr/COPYING) | GNU GPL v3 许可全文 |
| [gnss-sdr/src/core/system_parameters/GPS_L1_CA.h](gnss-sdr/src/core/system_parameters/GPS_L1_CA.h) | GPS L1 C/A 载波、码速率 1.023 Mcps、码长 1023 chips、码周期 1 ms、比特周期 20 ms、50 bps NAV 电文与前导码参数 |
| [gnss-sdr/src/core/system_parameters/Galileo_E1.h](gnss-sdr/src/core/system_parameters/Galileo_E1.h) | Galileo E1 载波、1.023 Mcps、E1-B 码长 4092 chips、CBOC 副载波与次级码参数 |
| [gnss-sdr/src/core/system_parameters/Beidou_B1I.h](gnss-sdr/src/core/system_parameters/Beidou_B1I.h) | BeiDou B1I 频率（`FREQ1_BDS` = 1561.098 MHz）、2.046 Mcps、2046 chips 码长、1 ms 周期与 NH 次级码长度 |
| [gnss-sdr/src/core/system_parameters/Beidou_B1C.h](gnss-sdr/src/core/system_parameters/Beidou_B1C.h) | BeiDou B1C 参数（标注引用 `BDS-SIS-ICD-B1C-1.0` §4.2.2/§5.2.1/§6.2）：1575.42 MHz、1.023 Mcps、10230 chips、10 ms 周期、100 sps、1800 符号帧、18 s 周期 |
| [gnss-sdr/src/core/system_parameters/Beidou_CNAV1.h](gnss-sdr/src/core/system_parameters/Beidou_CNAV1.h) | B-CNAV1 帧结构、子帧符号数（72/1200/528）、36×48 交织、CRC 24 位参数（标注引用 `BDS-SIS-ICD-B1C-1.0` §6.2、§7） |
| [gnss-sdr/src/algorithms/telemetry_decoder/gnuradio_blocks/gps_l1_ca_telemetry_decoder_gs.cc](gnss-sdr/src/algorithms/telemetry_decoder/gnuradio_blocks/gps_l1_ca_telemetry_decoder_gs.cc) | GPS L1 C/A 电文解码块，含子帧边界对齐不变量（D29/D30 奇偶约束、`TOW_count mod 5 == subframe_ID mod 5`）与 CRC 统计接口 |

## 未取得或未归档项

- `IS-GPS-200`、`Galileo OS SIS ICD`、`BDS-SIS-ICD-B1C-1.0` 官方规范全文 PDF：未从官方站点下载（本条目以开源代码中的常量和注释作静态核对，正文已注明标准原文边界）。
- GNSS-SDR 中 `galileo_telemetry_decoder_gs.cc`、`beidou_dnav_telemetry_decoder_gs.cc`、`beidou_b1c_telemetry_decoder_gs.cc` 等其余解码器文件未复制；正文若提及其行为只按通用协议说明或明确标注为上游在线参考（URL 与上述提交）。

## 本批追加：ETSI DVB-S2/S2X 与 CCSDS 标准 PDF（R-DEEP-047）

- 取得时间：2026-12-24；按上游原样保存 PDF，未改动字节
- 许可与使用：版权归 ETSI 与 CCSDS 及其成员机构所有，按各自公开标准下载与引用条款使用；**独立归档，不并入自写 MIT 内容**

### 来源 3：ETSI EN 302 307-1 / -2（DVB-S2 / DVB-S2X）

- 原始地址：
  - `https://www.etsi.org/deliver/etsi_en/302300_302399/30230701/01.04.01_60/en_30230701v010401p.pdf`
  - `https://www.etsi.org/deliver/etsi_en/302300_302399/30230702/01.04.01_60/en_30230702v010401p.pdf`
- 版本：ETSI EN 302 307-1 V1.4.1（2014-11）；ETSI EN 302 307-2 V1.4.1（2024-08）

| 文件 | 内容 |
| --- | --- |
| [ETSI/en_30230701v010401p.pdf](ETSI/en_30230701v010401p.pdf) | DVB-S2 帧结构（BBFRAME/FECFRAME/PLFRAME）、BCH+LDPC、MODCOD、PLHEADER（SOF/MODCOD/TYPE/PLS code）与 pilots |
| [ETSI/en_30230702v010401p.pdf](ETSI/en_30230702v010401p.pdf) | DVB-S2X 扩展：更细 MODCOD、VL-SNR、更低 roll-off、super-frame、扩展 PLHEADER 与 GSE-Lite |

### 来源 4：CCSDS 131.0-B-5 与 132.0-B-3

- 原始地址：`https://public.ccsds.org/Pubs/131x0b5.pdf`、`https://public.ccsds.org/Pubs/132x0b3.pdf`
- 版本：CCSDS 131.0-B-5 *TM Synchronization and Channel Coding*（2023-09）；CCSDS 132.0-B-3 *TM Space Data Link Protocol*（2021-10）

| 文件 | 内容 |
| --- | --- |
| [CCSDS/131x0b5.pdf](CCSDS/131x0b5.pdf) | TM 同步与信道编码：ASM/CSM 同步字（`1ACFFC1D` 等）、卷积/RS/Turbo/LDPC 编码、伪随机化（§9、§10、§7.3） |
| [CCSDS/132x0b3.pdf](CCSDS/132x0b3.pdf) | TM 空间数据链路协议：TM Transfer Frame 结构、6 字节主头（MCID/VCID/OCF flag/帧计数/状态）、VC 复用与 FECF（§4.1） |

- 未归档：Iridium、Inmarsat、Starlink 等商用星座的终端协议栈与空口规范未公开为可再分发标准文档，主文档仅按公开资料说明频段、拓扑与终端组成，不冒充标准原文摘录；DVB-RCS2（ETSI EN 301 545-2）与 CCSDS Space Packet Protocol（133.0-B）未单独归档。

## 校验

在 `上游原文/` 目录内核对（若其他并行批次向本目录追加文件，SHA256SUMS 一并覆盖）：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
