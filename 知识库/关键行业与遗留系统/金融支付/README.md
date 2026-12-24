# 金融支付

本目录保存 HSM/PCI-DSS 4.0 合规检查卡与 CDE 分段日志检测映射，全部为只读静态方案，不写真实 PAN/PIN/密钥。

| 子目录 | 用途 |
| --- | --- |
| [检查卡/](检查卡/README.md) | HSM 密钥分区、双控仪式与 PCI-DSS 4.0 要求 3/6/10/11/12.10 只读核对 |
| [检测映射/](检测映射/README.md) | CDE 分段边界、PAN 掩码与告警规则方向 |
| [SWIFT与ISO20022/](SWIFT与ISO20022/README.md) | SWIFTNet FIN/InterAct、MT 块、ISO 20022 MX 与 XML 验签配置（R-DEEP-172） |
| [ISO8583/](ISO8583/README.md) | ISO 8583 MTI/位图/DE、ISO 9564 PIN Block 与 X9.19 MAC（R-DEEP-173） |
| [EMV与终端/](EMV与终端/README.md) | EMV Book 1–4 机制映射、SDA/DDA/CDA、ARQC/TC/AAC、Issuer Script、PCI PTS 与仿真边界（R-DEEP-174） |

## 来源与许可

本 README 为项目自写说明，采用 MIT；取得时间 2026-12-24；证据状态：文档核对。
