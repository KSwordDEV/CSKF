# Android启动链

本目录归档 Android 启动信任链与 verified boot 机制文档，2026-12-24 新增：

- [AVB与dm-verity.md](AVB与dm-verity.md)：BootROM→ABL→AVB 2.0 信任传递、VBMeta 签名与版本边界、链式分区/footer、回滚索引、dm-verity 哈希树与 `androidboot.veritymode`/错误模式映射（含源码中无 `permanent` 枚举的核对说明）；附检测观测表（R-DEEP-063，证据状态 `静态摘录`）。
- [上游原文/README.md](上游原文/README.md)：AOSP `external/avb` 与 Linux dm-verity 源码/文档的来源、commit、许可与 SHA-256。
- [OTP与熔丝.md](OTP与熔丝.md)：OTP/QFPROM 与虚拟熔丝、SECBOOT/SHK/DEBUG 熔丝位极性、SoC 密钥概念、bootloader 解锁判定与 AVB Anti-Rollback 计数器机理及隔离复现边界（R-DEEP-064，证据状态 `静态摘录`）。
