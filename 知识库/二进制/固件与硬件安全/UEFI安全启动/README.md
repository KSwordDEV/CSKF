# UEFI 安全启动

本目录收录固件信任链与启动验证机制、案例及平台检查文档。原文与补写分开，上游归档见 [上游原文/README.md](上游原文/README.md)。

| 主题 | 文档 | 证据状态 |
| --- | --- | --- |
| UEFI 2.10/2.11 Secure Boot 与认证变量（PK/KEK/db/dbx/dbt/dbr、EFI_SIGNATURE_LIST、ESRT）与 EDK2 源码拆解 | [机制与源码拆解.md](机制与源码拆解.md)（R-DEEP-053） | 静态摘录 |
| Intel Boot Guard（FIT/BPM/ACM/KeyManifest）、SMM/SMRR/DMA 隔离与 CHIPSEC 1.13.16 判读 | [BootGuard与SMM.md](BootGuard与SMM.md) | 静态摘录 |
| BlackLotus（CVE-2022-21894）、dbx 撤销与 KB5025885 更新边界 | [案例/BlackLotus与dbx撤销.md](案例/BlackLotus与dbx撤销.md) | 文档核对 |

配套命令卡：[UEFI检查.md](../命令卡/固件命令卡/UEFI检查.md)（R-HW-08）、[CHIPSEC平台检查](../命令卡/固件命令卡/CHIPSEC平台检查.md)。R-DEEP-053 归档的 UEFI 2.10/2.11 官方规范 RST 源文本、EDK2 原件与哈希清单见 [上游原文/README.md](上游原文/README.md)。
