# 目录信任与身份同步：拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的微软官方混合身份架构文档、`AADInternals` 协议/组件注册实现以及 `SigmaHQ/sigma` 云端检测规则进行逐段中文注释，所有行号与函数名均经静态核验。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [Entra Connect 标识与匹配保护拆解](EntraConnect标识与匹配保护拆解.md) | `entra-docs/*.md`（4 份官方文档） | `sourceAnchor` 演进、软/硬匹配冲突、2026-07-01 硬匹配保护与 PTA 组件安全架构 |
| [混合认证组件与令牌边界拆解](混合认证组件与令牌边界拆解.md) | `AADInternals/PTA.ps1`、`SyncAgent.ps1`、`ADFS.ps1`、`FederatedIdentityTools.ps1` | PTA/Sync Agent 注册证书链、AD FS 令牌加密结构与 SAML/WS-Fed 签发方核查 |
| [Entra 联合与混合健康 Sigma 规则拆解](Entra联合与混合健康Sigma规则拆解.md) | `sigma/azure_federation_modified.yml`、`azure_aadhybridhealth_adfs_*.yml` | 联合域篡改与 AD FS Hybrid Health 异常实例变更检测逻辑 |

<!-- kb-navigation:start -->

- [EntraConnect标识与匹配保护拆解.md](EntraConnect标识与匹配保护拆解.md)
- [Entra联合与混合健康Sigma规则拆解.md](Entra联合与混合健康Sigma规则拆解.md)
- [混合认证组件与令牌边界拆解.md](混合认证组件与令牌边界拆解.md)

<!-- kb-navigation:end -->
