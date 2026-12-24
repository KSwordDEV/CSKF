# Secrets 与日志脱敏

本目录保存密钥/凭据生命周期（Vault、云原生 Secret）与日志脱敏、凭据泄露处置材料，强调最小权限、轮换基线、审计事件与字段白名单。

## 卡片列表

| 文件 | 用途 | 对应条目 | 证据状态 |
| --- | --- | --- | --- |
| [Vault机制与审计事件.md](Vault机制与审计事件.md) | HashiCorp Vault 1.x 的 seal/unseal、AppRole/Kubernetes auth、动态凭据与 lease、审计设备与 KMS 信封加密/轮换事件核对 | B-DEEP-133 | 文档核对 |
| [云原生Secret轮换与审计.md](云原生Secret轮换与审计.md) | External Secrets Operator、Sealed Secrets、SOPS 配置拆解，Kubernetes 审计事件与 Secret 轮换基线检查 | B-DEEP-134 | 文档核对 |
| [日志脱敏字段与规则.md](日志脱敏字段与规则.md) | 结构化日志字段白名单、正则/HMAC/令牌化掩码、Presidio 2.2.366 实体映射、凭据命中处置与留存检查 | B-DEEP-135 | 文档核对 |

## 相关入口

- [令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)
- [密钥暴露](../../供应链检查卡/密钥暴露.md)
- [Presidio 敏感信息识别与匿名化](../../安全开发/应用安全工程/数据安全与隐私/Presidio敏感信息识别与匿名化/README.md)
- [PBOM 与隐私设计检查卡](../隐私工程/PBOM与隐私设计检查卡.md)
- [国内法规条款映射](../法规与标准/国内法规条款映射.md)

## 来源与许可

- 本 README 为项目自写导航说明，采用 MIT；取得时间 2026-12-24。
