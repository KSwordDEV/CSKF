# 上游原文归档说明：平台信任根（AMD PSP/SEV-SNP 与 Pluton/Titan 类）

本目录保存 [平台信任根主文档 AMD-PSP与Pluton.md](../AMD-PSP与Pluton.md) 所引用的开源实现原件与官方公开文档页面。源码按原字节复制，未做翻译或改写；取得时间统一为 **2026-12-24**。

- 证据状态：`来源报告`（开源代码为静态摘录，AMD/Windows/OpenTitan 官方资料仅作公开来源核对；本文未在 EPYC/Pluton 实体硬件上执行证明流程）。
- 边界：AMD SEV-SNP 固件与 Pluton 固件均为闭源二进制，本目录只归档公开源码与公开页面，不包含任何 PSP/Pluton 固件转储或密钥材料。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定版本 | 许可与许可文件 | 源文件数 |
| --- | --- | --- | --- | --- |
| `sev-guest/` | AMDESE/sev-guest，<https://github.com/AMDESE/sev-guest> | 默认分支浅克隆 HEAD `bb790bd9d65ed1e4012d7bb2b45be90c6f567e03`（无 tag） | Apache-2.0；`LICENSE` | 4 个源码/头文件 |
| `linux/` | torvalds/linux，<https://github.com/torvalds/linux> | mainline 浅克隆 HEAD `19ccdec18fd37b0d8444f1eccf231f2e344450a2`（无 tag） | GPL-2.0；`COPYING`；`include/uapi/linux/sev-guest.h` 带 `GPL-2.0-only WITH Linux-syscall-note` | 3 个源码/头文件 |
| `文档/` | Microsoft Learn、OpenTitan（见下表） | 页面快照，抓取日期 2026-12-24 | 版权归各发布者，独立归档，不并入自写 MIT 内容 | 2 个 HTML |

GPL（Linux）与 Apache-2.0（sev-guest）原文及许可文件**独立归档，不并入自写 MIT 内容**。

## 未归档的 AMD 官方文档（许可限制）

- AMD《SEV Secure Nested Paging Firmware ABI Specification》，Publication #56860，Revision 1.58，May 2025，<https://www.amd.com/content/dam/amd/en/documents/developer/56860.pdf>。该 PDF 的 Specification Agreement 限制复制与再分发，因此未将正文或抽取文本写入仓库；主文档只引用章节号与事实。
- AMD LSS 演示《SEV-SNP Attestation》PDF，<https://www.amd.com/content/dam/amd/en/documents/developer/lss-snp-attestation.pdf>（©2022 AMD，标注 informational purposes only），同样未归档正文。
- AMD《SEV API Specification》#55766 与《KDS-VCEK Certificate and KDS Interface Specification》#57230 仅记录引用，未归档。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原路径 | 选取内容 | 对应主文档小节 |
| --- | --- | --- | --- |
| `sev-guest/include/attestation.h` | `include/attestation.h` | `struct attestation_report` 字段布局（L45–69：version、guest_svn、policy、signature_algo、reported_tcb、measurement、host_data、id_key_digest、author_key_digest、report_id、chip_id、signature） | 2.3 |
| `sev-guest/src/cert-table.c` | `src/cert-table.c` | SNP 扩展证明证书表项与 VCEK/ASK/ARK GUID（L11–13）、表项分配/复制 | 2.3 |
| `sev-guest/src/report.c` | `src/report.c` | 证明报告字段打印与 `policy` 位解释（L59–100） | 2.3 |
| `sev-guest/src/get-report.c` | `src/get-report.c` | guest 侧调用 `/dev/sev-guest` 的 `SNP_GET_REPORT`/`SNP_GET_EXT_REPORT` ioctl（`get_report` L253–327、`get_extended_report` L329–454）并写出报告与证书（`write_report` L456、`write_certs` L562） | 2.3 |
| `linux/drivers/crypto/ccp/sev-dev.c` | `drivers/crypto/ccp/sev-dev.c` | PSP 命令提交 `__sev_do_cmd_locked`（L858–1000，命令/响应寄存器、超时置 `psp_dead`）、`sev_do_cmd`（L1026–1036）、`SNP_PLATFORM_STATUS` 读取 API/build（L1287–1302）、启动日志（L1636–1637）、`sev_update_firmware`（L2199–2250） | 2.1、2.2、2.4 |
| `linux/include/uapi/linux/sev-guest.h` | `include/uapi/linux/sev-guest.h` | `snp_report_req/resp`、`snp_guest_request_ioctl`、`SNP_GET_REPORT`/`SNP_GET_EXT_REPORT` ioctl 与错误编码 | 2.3 |
| `linux/arch/x86/include/asm/sev-common.h` | `arch/x86/include/asm/sev-common.h` | GHCB MSR 协议号与 CPUID/SEV_INFO 编码（L19–55），说明 guest 与 hypervisor 的通信边界 | 2.3 |
| `文档/microsoft-pluton-security-processor.html` | 原始 URL：<https://learn.microsoft.com/en-us/windows/security/hardware-security/pluton/microsoft-pluton-security-processor> | Microsoft Pluton 机制概览：SoC 内安全处理器、Microsoft 编写固件、Windows Update 更新、Rust 固件基础、支持的芯片系列（页面标注更新时间 2026-11-17，© Microsoft 2026） | 2.5 |
| `文档/opentitan-security-overview.html` | 原始 URL：<https://opentitan.org/book/doc/security/index.html> | OpenTitan 开源硅信任根的安全目标、安全模型、启动度量与生命周期（Titan 类开源参考；Google Titan M 商用实现为闭源） | 2.5 |

## 排除范围与校验

- 未复制 `.git`、构建产物、固件镜像、测试证书/密钥、任何 AMD/Google/Microsoft 闭源固件；`sev-guest` 仓库内示例脚本与图片未复制。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），格式为 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
- 校验：在本目录执行 `sha256sum -c SHA256SUMS.txt`，或在仓库根目录用 PowerShell 逐行 `Get-FileHash -Algorithm SHA256` 比对。

## 追加归档：Intel ME/CSME 与 me_cleaner 1.2（R-DEEP-058）

取得与归档日期 2026-12-24；下列第三方材料按各自许可独立归档，不并入自写 MIT 内容。

| 子目录 | 上游项目与 URL | 固定版本 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `me_cleaner-1.2/` | `corna/me_cleaner`，<https://github.com/corna/me_cleaner> | tag `v1.2` / `d5b0806cdfa28be0c10066d0728135c2ea968365` | GPL-3.0-or-later（`COPYING`） | `me_cleaner.py`（模块/分区不可删常量、`-S`/`-s` HAP 与 AltMeDisable 位、`check_and_remove_modules_me11`、`relocate_partition`）、`README.md` |
| `me_cleaner-wiki/` | `corna/me_cleaner.wiki`，<https://github.com/corna/me_cleaner.wiki> | wiki HEAD `4676e2e8c930411e7b96fabd3cc7fff5c470a0e0`（无 tag） | 仓库未附独立 LICENSE，按来源页面条款独立归档，不并入自写 MIT 内容 | `How-does-it-work.md`（FPT/FTPR/CPD、模块签名与哈希链、最小模块）、`HAP-AltMeDisable-bit.md`、`Intel-Boot-Guard.md`、`me_cleaner-status.md` |

`SHA256SUMS.txt` 已合并本目录全部归档文件（含原有 AMD PSP/Pluton 与本批新增 me_cleaner 文件）的 SHA-256。

