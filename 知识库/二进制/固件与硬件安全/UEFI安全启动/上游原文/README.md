# 上游原文说明：UEFI 安全启动与认证变量（R-DEEP-053 等共享目录）

本目录归档 `知识库/二进制/固件与硬件安全/UEFI安全启动/机制与源码拆解.md`（R-DEEP-053）引用的 UEFI 官方规范 RST 源文本与 EDK2 上游源码及许可证，以及同目录并行条目（R-DEEP-055 的 chipsec/coreboot）追加归档的材料。取得与归档日期均为 **2026-12-24**。文件按上游原样复制，未改动字节；SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)（不含 `README.md` 与 `SHA256SUMS.txt` 自身）。

## 来源 0：UEFI/UEFI-Specification-Release（UEFI 2.10 / 2.11 官方规范源文本，R-DEEP-053）

- 仓库 URL：<https://github.com/UEFI/UEFI-Specification-Release>（UEFI Forum 官方只读发布仓库，README 说明其为生成正式规范的 RST 源文件）。
- 固定标签与提交（2026-12-24 取得）：
  - `UEFI_2.10`：`858e3eb7c55992de694b83ed953f6f7925d64a37`（`UEFI Specification 2.10`）
  - `UEFI_2.11`：`f2b0c41378eb50dd16e6d53320c46b2380e19a79`（`UEFI Specification 2.11`）
- 许可与版权：非开源/MIT 许可。逐字版权声明与许可条件见 [uefi-spec-release/UEFI_2.11/source/Frontmatter/Acknowledgments.rst](uefi-spec-release/UEFI_2.11/source/Frontmatter/Acknowledgments.rst) 第 12 行：版权归 UEFI Forum, Inc.（Copyright © 2024, UEFI Forum, Inc. All Rights Reserved），允许实现者在**不修改规范（provided no modification is made to the Specification）**的前提下，为实现本规范之目的供内部人员查阅电子版本及打印。本目录文件全部逐字节原样复制、未作修改。**独立归档，不并入自写 MIT 内容**；正式引用时注明版本与标签。

| 文件（相对 `uefi-spec-release/`） | 标签 | 内容说明 |
| --- | --- | --- |
| `UEFI_2.11/source/32_Secure_Boot_and_Driver_Signing.rst` | `UEFI_2.11` | Secure Boot 章节：PK/KEK 定义（698–702 行）、`SetupMode`/`AuditMode`/`DeployedMode`（704–728 行）、PK 单条目（747 行）、`EFI_SIGNATURE_DATA`/`EFI_SIGNATURE_LIST`（867–880 行）、`EFI_IMAGE_EXECUTION_INFO_TABLE`（1165–1212 行）、`db`/`dbx`/`dbt`/`dbr` 更新（1321–1360 行）与镜像裁决 A/B/C 规则（1423–1436 行）、GUID 与变量名（1534–1553 行） |
| `UEFI_2.11/source/08_Services_Runtime_Services.rst` | `UEFI_2.11` | `GetVariable`/`SetVariable` 属性常量（225–233 行 `NV=0x1`/`BS=0x2`/`RT=0x4`/`TIME_BASED=0x20`/`APPEND=0x40`）、`EFI_VARIABLE_AUTHENTICATION_2`（444–447 行）与摘要拼接/验签/防重放步骤（813–881 行） |
| `UEFI_2.11/source/23_Firmware_Update_and_Reporting.rst` | `UEFI_2.11` | ESRT 定义与 `EfiBootServicesData` 存储要求（1692 行）、GUID（1699–1701 行）、`EFI_SYSTEM_RESOURCE_TABLE`（1708–1736 行）与 `EFI_SYSTEM_RESOURCE_ENTRY`/`LastAttemptStatus`（1738–1786 行） |
| `UEFI_2.11/source/Frontmatter/Acknowledgments.rst` | `UEFI_2.11` | 免责声明与 UEFI Forum 版权/使用许可声明（第 8、12 行） |
| `UEFI_2.11/source/Frontmatter/Revision_History.rst` | `UEFI_2.11` | 修订历史：2.11 `2453 Add SM2, SM3 crypto algorithm`（第 39 行）、`2480 Deprecate CryptoIndications variables`（第 45 行）等 |
| `UEFI_2.10/source/32_Secure_Boot_and_Driver_Signing.rst` | `UEFI_2.10` | UEFI 2.10 同名 Secure Boot 章节，用于核对 2.10→2.11 差异（2.10 中无 SM3 签名类型条目） |

## 来源 1：tianocore/edk2（EDK II 固件实现）

- 仓库 URL：<https://github.com/tianocore/edk2>
- 固定标签：`edk2-stable202511`（`git clone --depth 1 --branch edk2-stable202511`），提交 `46548b1adac82211d8d11da12dd914f41e7aa775`
- 取得时间：2026-12-24
- 许可：BSD-2-Clause-Patent（见 [edk2/License.txt](edk2/License.txt)，`SPDX-License-Identifier: BSD-2-Clause-Patent`）。BSD 许可上游独立归档，不并入自写 MIT 内容；引用和再分发须保留版权与许可声明。

| 文件 | 内容说明 |
| --- | --- |
| [edk2/License.txt](edk2/License.txt) | BSD-2-Clause-Patent 许可全文 |
| [edk2/MdePkg/Include/Guid/ImageAuthentication.h](edk2/MdePkg/Include/Guid/ImageAuthentication.h) | `EFI_IMAGE_SECURITY_DATABASE_GUID`（第 17 行）及变量名宏 `db`/`dbx`/`dbt`（第 26/31/36 行）、`EFI_SIGNATURE_DATA`/`EFI_SIGNATURE_LIST` 结构（第 55–91 行）、`EFI_CERT_*` GUID 与注释中的 `SignatureSize`/`SignatureHeaderSize` 约束（如 RSA2048/SHA256 第 166–170 行）、`gEfiImageSecurityDatabaseGuid`（第 368 行） |
| [edk2/MdePkg/Include/Guid/GlobalVariable.h](edk2/MdePkg/Include/Guid/GlobalVariable.h) | `gEfiGlobalVariableGuid`（`EFI_GLOBAL_VARIABLE` `{8BE4DF61-93CA-11D2-AA0D-00E098032B8C}`）与全局变量名：`SetupMode`、`KEK`、`PK`、`SecureBoot`、`PKDefault`、`KEKDefault`、`dbDefault`、`dbxDefault` 等宏 |
| [edk2/MdePkg/Include/Guid/SystemResourceTable.h](edk2/MdePkg/Include/Guid/SystemResourceTable.h) | ESRT：`EFI_SYSTEM_RESOURCE_TABLE_GUID`、`EFI_SYSTEM_RESOURCE_TABLE_FIRMWARE_RESOURCE_VERSION = 1`（第 24 行）、`LastAttemptStatus` 取值（含 `LAST_ATTEMPT_STATUS_ERROR_INCORRECT_VERSION`）与 `EFI_SYSTEM_RESOURCE_ENTRY`/`EFI_SYSTEM_RESOURCE_TABLE` 结构（第 59–128 行） |
| [edk2/SecurityPkg/Library/AuthVariableLib/AuthService.c](edk2/SecurityPkg/Library/AuthVariableLib/AuthService.c) | 认证变量写入校验：`CheckSignatureListFormat`（第 501 行起）、PK 签名列表数量限制（第 615 行 `IsPk && (SigCount > 1)` 拒绝）、`ProcessVarWithPk`（第 687 行：必须带 `EFI_VARIABLE_NON_VOLATILE` 与 `EFI_VARIABLE_TIME_BASED_AUTHENTICATED_WRITE_ACCESS`，SetupMode/USER_MODE 下分支及自签 PK `PcdRequireSelfSignedPk`）、`ProcessVarWithKek`（第 816 行）、`ProcessVariable`（第 961 行）、`VerifyTimeBasedPayloadAndUpdate`（第 2458 行）及平台模式随 PK 增删在 `SETUP_MODE`/`USER_MODE` 间切换（第 778–786 行） |
| [edk2/SecurityPkg/Library/DxeImageVerificationLib/DxeImageVerificationLib.c](edk2/SecurityPkg/Library/DxeImageVerificationLib/DxeImageVerificationLib.c) | 镜像安全启动校验 `DxeImageVerificationHandler`（第 1659 行）：来源策略（`IMAGE_FROM_FV`/`OPTION_ROM`/可移动介质/固定介质）、读取 `SecureBoot` 并在其不存在或关闭且非 AuditMode 时跳过校验（第 1760–1777 行）、未签名镜像哈希查 db 且不命中 dbx（第 1851 行注释起）、`Failed` 分支写入 `EFI_IMAGE_EXECUTION_INFO_TABLE` 并按策略返回 `EFI_SECURITY_VIOLATION`/`EFI_ACCESS_DENIED`（第 2054–2071 行）、`IsCertHashFoundInDbx`（第 845 行，支持 X509 SHA256/384/512 证书哈希与 `RevocationTime`）与 `IsForbiddenByDbx`/`IsAllowedByDb`（第 1247/1443 行） |

## 规范原文取得边界（如实说明）

- **UEFI Spec 2.10 / 2.11 官方 PDF 未取得**：UEFI Forum 官方站点 `https://uefi.org`（含规范下载路径与 PDF 直链，浏览器 UA 及 HEAD/GET 均测试）在 2026-12-24 返回 **HTTP 403 Forbidden**，故未归档 PDF 二进制，也不伪造 PDF 页码。
- **官方 RST 源文本已取得并归档**：通过 UEFI Forum 官方 GitHub 仓库 `UEFI/UEFI-Specification-Release` 的 `UEFI_2.10` 与 `UEFI_2.11` 发布标签取得同源 RST 正文（见上方「来源 0」），主文档对规范条款的引用直接逐字摘录这些 RST 原文并给出本地相对链接与行号；EDK2 头文件/源码（来源 1）作为参考实现交叉核对。若需要正式 PDF 页码，需在可访问 `uefi.org` 的网络环境下载对应正式 PDF 后另行核对（写卡时核对）。

## 追加归档：Boot Guard、SMM 与 CHIPSEC 平台检查（R-DEEP-055）

取得与归档日期 2026-12-24；下列第三方材料按各自许可独立归档，不并入自写 MIT 内容。

### chipsec 1.13.16

- 来源：`chipsec/chipsec`，<https://github.com/chipsec/chipsec>；固定 tag / 提交 `1.13.16` / `c5e396716caf3749f728e43d0895317b593f5b95`
- 许可：GPL-2.0-only（见 `chipsec/LICENSE`，各模块头标注 GPLv2）
- 文件：`chipsec/chipsec/modules/common/smm.py`（`PCI0.0.0_SMRAMC` 的 `D_LCK`/`D_OPEN`）、`smm_dma.py`（TSEG/SMRR 覆盖与锁、`MSR_BIOS_DONE.IA_UNTRUSTED`）、`smm_lock.py`（AMD `HWCR.SmmLock`）、`spi_lock.py`（`HSFS[FLOCKDN]` 与 `SpiWriteStatusDis`）、`bios_wp.py`、`secureboot/variables.py`（Secure Boot 变量属性与 `-a modify` 写入分支）。

### coreboot

- 来源：`coreboot/coreboot`，<https://github.com/coreboot/coreboot>；固定提交 `d038f30b7fa32d5852786f1ee810433ed343bd28`（main HEAD，无 tag）
- 许可：GPL-2.0-only（见 `coreboot/COPYING`）
- 文件：`coreboot/Documentation/soc/intel/fit.md`（FIT 指针 `0xFFFFFFC0`、16 字节表项、类型 `0x2 STARTUP_ACM`/`0xb KEY_MANIFEST`/`0xc BOOT_POLICY_MANIFEST`）、`coreboot/Documentation/security/intel/acm.md`（BIOS ACM/SINIT ACM 与 `struct acm_header_v0`）、`coreboot/Documentation/security/smm.md`（SMM 与 ring0 指针校验）、`coreboot/src/cpu/intel/fit/fit_table.c`、`coreboot/util/intelmetool/src/intelmetool.c`（`dump_bootguard_info` 读取 `BOOTGUARD_SACM_INFO` MSR）。

> 同级目录 `../案例/上游原文/`（R-DEEP-054 专用）不属于本 `上游原文/` 目录，`SHA256SUMS.txt` 仅覆盖本目录下的归档文件（不含 `README.md` 与 `SHA256SUMS.txt` 自身）。另外 R-DEEP-055 所列 chipsec/coreboot 上游文件保留原提交说明，部分许可证正文与文件说明以各子目录内 `LICENSE`/`COPYING` 文件为准。

