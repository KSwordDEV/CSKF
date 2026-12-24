# 上游原文（度量日志与 Quote 校验代码卡）

本目录保存 R-DEEP-057 代码卡所对照的上游源码与内核 ABI 文档，取得时间 2026-12-24。本库自写内容采用 MIT；下列第三方材料按各自许可独立归档，不并入自写 MIT 内容。

## tpm2-tss

- 来源：`tpm2-software/tpm2-tss`，https://github.com/tpm2-software/tpm2-tss
- 固定提交：`625c4ace520620ad115c0697a30ef88ca9ef8fc3`（master HEAD，无 tag）
- 许可：BSD-2-Clause（见 `tpm2-tss/LICENSE`）
- 文件说明：
  - `tpm2-tss/src/tss2-esys/api/Esys_Quote.c`：`TPM2_Quote` 一次性/异步 API 注释与输入输出参数定义。
  - `tpm2-tss/include/tss2/tss2_tpm2_types.h`：`TPMS_ATTEST`、`TPMS_QUOTE_INFO`、`TPMS_CLOCK_INFO`、`TPM2_GENERATED_VALUE`、`TPM2_ST_ATTEST_QUOTE`、`TPM2_ALG_SHA256` 等结构常量。

## Linux 内核 IMA ABI 文档

- 来源：`torvalds/linux`，https://github.com/torvalds/linux
- 固定提交：`19ccdec18fd37b0d8444f1eccf231f2e344450a2`
- 原始 URL：https://raw.githubusercontent.com/torvalds/linux/19ccdec18fd37b0d8444f1eccf231f2e344450a2/Documentation/ABI/testing/ima_policy
- 许可：GPL-2.0（内核文档，独立归档）
- 文件说明：`Linux-IMA/ima_policy.txt` 给出 IMA `measure`/`appraise` 策略语法、`func=` 钩子与 `template=`/`digest_type=` 选项，说明事件日志条目的来源条件。

### tpm2-tools 5.7 事件常量头

- 来源：`tpm2-software/tpm2-tools`，tag `5.7` / `c6e182cf690ca0022b77fe7d3c174659917a7e7e`，BSD-3-Clause（许可见 `../上游原文/tpm2-tools-5.7/docs/LICENSE`）。
- 文件：`tpm2-tools-5.7/lib/efi_event.h`，定义 `EV_NO_ACTION=0x3`、`EV_EFI_EVENT_BASE=0x80000000`、`EV_EFI_HCRTM_EVENT=0x80000010` 等 TCG 事件类型常量。

### 官方公开文档

| 文件 | 原始 URL | 抓取日期 | 许可与条件 |
| --- | --- | --- | --- |
| `文档/BitLocker-Countermeasures.html` | https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/bitlocker-countermeasures | 2026-12-24 | Microsoft 文档使用条款，独立归档，不并入自写 MIT 内容 |

事件日志解析与 PCR 重放代码对照同目录上一级 `../上游原文/tpm2-tools-5.7/lib/tpm2_eventlog.c`（共用一份原文，不重复复制）。

## 校验

`SHA256SUMS.txt` 列出本目录 4 个已复制/抓取文件，格式为 `<SHA256>  <相对路径>`。
