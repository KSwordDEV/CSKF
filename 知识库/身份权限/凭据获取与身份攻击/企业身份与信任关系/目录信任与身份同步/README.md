# 目录信任与身份同步

本专题聚焦企业混合身份架构中的核心边界：本地 Active Directory、云目录（Microsoft Entra ID）、同步引擎（Entra Connect / Cloud Sync）与业务应用如何通过 `objectGUID`、`mS-DS-ConsistencyGuid`、`sourceAnchor`/`onPremisesImmutableId`、`UPN`、`proxyAddresses` 与 `objectSid` 识别同一主体；梳理 Soft Match / Hard Match 匹配冲突、2026 年 7 月生效的云端硬匹配保护规则、PHS / PTA / Federation 三类认证模型的信任边界，并给出本地 AD 与 Entra ID 联合检测映射。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 六类主体标识映射、软/硬匹配冲突与生命周期风险、PHS/PTA/Federation 信任边界对照 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文文档、协议实现与规则拆解入口 |
| [Entra Connect 标识与匹配保护拆解](拆解注释/EntraConnect标识与匹配保护拆解.md) | `entra-docs` 归档文档中 `sourceAnchor`、软/硬匹配与 2026-07-01 保护规则行号注释 |
| [混合认证组件与令牌边界拆解](拆解注释/混合认证组件与令牌边界拆解.md) | `PTA.ps1`、`SyncAgent.ps1`、`ADFS.ps1`、`FederatedIdentityTools.ps1` 协议与注册机制拆解 |
| [Entra 联合与混合健康 Sigma 规则拆解](拆解注释/Entra联合与混合健康Sigma规则拆解.md) | 三条 `SigmaHQ/sigma` 云审计与混合健康检测规则逐段注释 |
| [检测映射](检测映射.md) | Windows Security 4662/4720/4738/4742、ADSync 冲突报错与 Entra ID 审计日志联动 |
| [上游原文清单](上游原文/README.md) | 14 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [跨系统身份工程案例](跨系统身份工程案例/README.md) | AD 标识锚点 → Entra 联合断言 → GitHub Actions OIDC → AWS 权限求值的跨专题静态推演案例、练习与证据片段 |
| [来源说明](../../../../参考资料/来源说明/红队与对抗/目录信任与身份同步.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [凭据获取与身份攻击总览](../../README.md)
- [Kerberos 攻击族](../../Kerberos攻击族/README.md)
- [ADCS 与 PKI 攻击](../../ADCS与PKI攻击/README.md)

## 证据状态

- **静态阅读与源码/文档核验**：本专题归档的 `MicrosoftDocs/entra-docs`、`Gerenios/AADInternals` 与 `SigmaHQ/sigma` 原文均按固定 Git 提交拉取并完成 SHA-256 校验，行号与函数名均经静态核验。
- **未执行声明**：未在本机或任何租户部署 Entra Connect、PTA Agent 或 AD FS，未运行任何 PowerShell 同步/令牌脚本。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [跨系统身份工程案例/](跨系统身份工程案例/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
