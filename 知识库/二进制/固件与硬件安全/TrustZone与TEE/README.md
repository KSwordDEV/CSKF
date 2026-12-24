# TrustZone与TEE

本目录归档 ARM TrustZone/TEE 与 Secure Element/Apple SEP 的机制文档、代码卡与上游原件，2026-12-24 新增：

- [TrustZone机制.md](TrustZone机制.md)：AArch64 安全/非安全状态、EL3 与 `SCR_EL3` 位域、TZASC/TZPC（含 TF-A `tzc380.c` 与 STM32 `etzpc.c`）、SMCCC/SMC 与 `opteed` 切换、Trusted Board Boot 安全启动链；附检测对照表（R-DEEP-060，证据状态 `静态摘录`）。
- [SE与Apple-SEP.md](SE与Apple-SEP.md)：Secure Element（ISO/IEC 7816-4 APDU、GlobalPlatform 安全域/SCP、Java Card applet/防火墙）与 Apple SEP（独立 Boot ROM、sepOS 校验、UID/TRNG、Data Protection 密钥层级）机制对照（R-DEEP-062，证据状态 `来源报告`）。
- [代码卡/OP-TEE边界拆解.md](代码卡/OP-TEE边界拆解.md)：OP-TEE 3.22.0 的 SMC 参数/共享内存/RPC/CA-TA 边界拆解，以及固定版本 QEMU virt 构建与 `make check`/`xtest` 失败归因脚本卡（`optee-qemu-v8.sh`，R-DEEP-061，证据状态 `静态摘录`）。
- [代码卡/README.md](代码卡/README.md)：代码卡与代码卡上游原文入口。
- [上游原文/README.md](上游原文/README.md)：TF-A v2.13 源码/文档、Apple Platform Security Guide 与 GlobalPlatform 规格库页面快照的来源、版本、许可与 SHA-256。
