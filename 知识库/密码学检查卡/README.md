# 密码学检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「七、密码学、证书与密钥管理检查」的防守检查卡（`B-CRY-*`）。每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态；占位符统一用 `<>`，不含真实私钥、真实凭据与生产敏感数据。机制解释与既有工具卡参考 [安全开发/密码学基础](../安全开发/密码学基础/README.md)、[TLS与证书](../Web安全/TLS与证书/README.md) 与 [身份权限/证书身份与运维](../身份权限/证书身份与运维/README.md)。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-CRY-01 | [TLS配置审计.md](TLS配置审计.md) | 用 testssl.sh、sslyze、OpenSSL 与 Schannel 注册表审计服务器 TLS 协议与弱套件 |
| B-CRY-02 | [证书清单.md](证书清单.md) | 盘点本地证书库与在线端点证书的 SAN、到期天数、自签属性与信任链有效性 |
| B-CRY-03 | [CA权限.md](CA权限.md) | 检查 AD CS 企业 CA 策略 EditFlags、模板 ACL、`msPKI-*` 标志与审批配置 |
| B-CRY-04 | [吊销状态.md](吊销状态.md) | 核查 CRL 发布周期与 `nextUpdate`、OCSP 可达性与验证端缓存/离线影响 |
| B-CRY-05 | [SSH密钥审计.md](SSH密钥审计.md) | 审计 SSH 主机密钥算法与指纹、`authorized_keys` 权限与来源限制及口令失效状态 |
| B-CRY-06 | [代码签名密钥.md](代码签名密钥.md) | 检查 GPG 密钥分布与信任、离线/硬件卡状态及 GPG/Git/Cosign/Authenticode 签名校验 |
| B-CRY-07 | [密钥存储.md](密钥存储.md) | 审计 AWS KMS、Azure Key Vault、Vault 与 Secret Manager 访问策略、轮换与使用日志 |
| B-CRY-08 | [静态加密.md](静态加密.md) | 检查 BitLocker、LUKS 磁盘加密与云 EBS/S3/RDS 静态加密、KMS 密钥状态及备份加密 |
| B-CRY-09 | [应用密码使用.md](应用密码使用.md) | 用 ripgrep、Semgrep 与本地合成探针审查弱算法、ECB、IV/盐/随机数与硬编码密钥 |
| B-CRY-10 | [口令存储.md](口令存储.md) | 核对 bcrypt/scrypt/Argon2id/PBKDF2 参数基线、哈希前缀分布与登录时升级策略 |
| B-CRY-11 | [私钥保护.md](私钥保护.md) | 检查私钥文件权限、PFX 加密保护参数、证书库可导出性与 AD CS 模板导出标志 |
| B-CRY-12 | [令牌随机性.md](令牌随机性.md) | 检查会话令牌、重置令牌与验证码随机性及可预测性测试方法 |
| B-CRY-13 | [CT监控.md](CT监控.md) | 核对证书透明度（CT）日志监控、未授权证书发现与域名覆盖 |
| B-CRY-14 | [旧算法清单.md](旧算法清单.md) | 梳理 SHA-1、弱 RSA/DH、TLS 1.0/1.1、3DES/RC4 扫描与迁移阶段 |
| B-CRY-15 | [发布签名验证.md](发布签名验证.md) | 核对发布包签名、校验文件、签名密钥轮换与验证脚本 |
