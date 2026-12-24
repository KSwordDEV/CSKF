# 上游原文（TPM 2.0 机制与 tpm2-tools 5.7）

本目录保存 R-DEEP-056 所引用的上游源码与规范入口页，取得时间 2026-12-24。本库自写内容采用 MIT；下列第三方材料按各自许可独立归档，不并入自写 MIT 内容。

## tpm2-tools 5.7

- 来源：`tpm2-software/tpm2-tools`，https://github.com/tpm2-software/tpm2-tools
- 固定 tag / 提交：`5.7` / `c6e182cf690ca0022b77fe7d3c174659917a7e7e`
- 许可：BSD-3-Clause（见 `tpm2-tools-5.7/docs/LICENSE`；各源文件头部 `SPDX-License-Identifier: BSD-3-Clause`）
- 文件说明：
  - `tpm2-tools-5.7/tools/tpm2_getcap.c`：能力查询命令实现，支持 `TPM2_CAP_PCRS` 等。
  - `tpm2-tools-5.7/tools/tpm2_pcrread.c`：`pcrread`/`process_inputs`/`process_outputs`，调用 `pcr_read_pcr_values` 执行 `TPM2_CC_PCR_Read`。
  - `tpm2-tools-5.7/tools/tpm2_quote.c`：`quote`、`on_option`、`write_output_files`，输出 `quoted`、`signature`、`pcr` 三类文件。
  - `tpm2-tools-5.7/lib/pcr.c`：`pcr_get_banks`（`TPM2_CAP_PCRS`）与 `pcr_init_pcr_selection`。
  - `tpm2-tools-5.7/lib/tpm2_eventlog.c`：Crypto-Agile / SHA-1 事件日志解析与 PCR 重放，注释引用 TPM Library Part 1 §34.3、TCG PC Client PFP §9.2.6。

## 官方公开规范入口页

| 文件 | 原始 URL | 抓取日期 | 许可与条件 |
| --- | --- | --- | --- |
| `文档/TCG-TPM-Library.html` | https://trustedcomputinggroup.org/resource/tpm-library-specification/ | 2026-12-24 | TCG 规范入口页；列明 TPM 2.0 Library Version 185（2026-03）Part 1–3 与 ISO/IEC 11889:2015；规范 PDF 未下载，独立归档 |
| `文档/TPM-Overview.html` | https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/trusted-platform-module-overview | 2026-12-24 | Microsoft 文档使用条款，独立归档 |

## 校验

`SHA256SUMS.txt` 列出本目录 8 个已复制/抓取文件，格式为 `<SHA256>  <相对路径>`。
