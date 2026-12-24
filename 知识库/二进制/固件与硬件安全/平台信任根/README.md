# 平台信任根

本目录归档并对照 x86/SoC 侧片上信任根机制，2026-12-24 新增：

- [AMD-PSP与Pluton.md](AMD-PSP与Pluton.md)：AMD PSP/AMD-SP 固件命令邮箱、SEV/SEV-SNP 内存隔离与证明链（GHCB 请求、报告字段、VCEK/VLEK、证书表与 KDS），并对照 Microsoft Pluton、Titan/OpenTitan 类片上信任根；附型号/固件版本边界与检测核对表（R-DEEP-059，证据状态 `来源报告`）。
- [上游原文/README.md](上游原文/README.md)：`sev-guest`、Linux `ccp`/`sev-guest` UAPI 源码与 Microsoft/OpenTitan 页面快照的来源、版本、许可与 SHA-256；AMD 规范 #56860 因许可限制仅记录引用未归档正文。
- [IntelME与CSME.md](IntelME与CSME.md)：Intel ME/CSME 启动角色、BUP 与最小模块、HAP/AltMeDisable、TXE 与 `me_cleaner 1.2` 支持矩阵及风险边界（R-DEEP-058，证据状态 `静态摘录`）；`me_cleaner 1.2`/Wiki 原文已追加归档至 [上游原文/README.md](上游原文/README.md)。
