# 固件与硬件安全 / 检测映射

本目录收录启动链与平台信任根的蓝队检测映射卡，按 PCR/度量字段、BitLocker 保护与审计事件给出只读核对口径与规则方向；不导出密钥、不写 TPM NV 或 Secure Boot 变量。

| 编号 | 文档 | 用途与证据状态 |
| --- | --- | --- |
| B-DEEP-049 | [SecureBoot与TPM基线.md](SecureBoot与TPM基线.md) | PCR7 与 PCR0–7 基线、Secure Boot/Measured Boot 状态、BitLocker protector 与恢复密钥调用审计、启动链异常规则与误报条件（`文档核对`） |

相关导航：[固件与硬件安全总览](../README.md)、[检查卡](../检查卡/README.md)、[TPM 与度量启动](../TPM与度量启动/README.md)。
