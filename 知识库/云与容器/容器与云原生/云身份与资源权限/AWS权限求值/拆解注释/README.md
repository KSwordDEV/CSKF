# AWS 权限求值：拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 AWS 官方数据边界与 SCP 策略样例、`cloudsplaining`/`policy_sentry` 策略分析源码，以及 `SigmaHQ/sigma` CloudTrail 检测规则进行逐段中文注释，所有行号与函数名均经静态核验。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [RCP、SCP 与 VPCE 数据边界策略拆解](RCP_SCP与VPCE数据边界策略拆解.md) | `data-perimeter-policy-examples/*.json`、`service-control-policy-examples/*.json` | `StringNotEqualsIfExists`、`Null` 检查、迷惑副手防护、`Deny + NotAction` 与 `ArnNotLike` |
| [IAM 策略展开与风险扫描源码拆解](IAM策略展开与风险扫描源码拆解.md) | `cloudsplaining/*.py`、`policy_sentry/*.py` | 策略文档解析、通配符展开、提权/凭据暴露识别与跨账户信任策略审计 |
| [CloudTrail 权限异常 Sigma 规则拆解](CloudTrail权限异常Sigma规则拆解.md) | `sigma/aws_*.yml`（5 条规则） | AssumeRole 异常、跨用户创建 Access Key、Glue PassRole 与身份/SAML 删除检测 |

<!-- kb-navigation:start -->

- [CloudTrail权限异常Sigma规则拆解.md](CloudTrail权限异常Sigma规则拆解.md)
- [IAM策略展开与风险扫描源码拆解.md](IAM策略展开与风险扫描源码拆解.md)
- [RCP_SCP与VPCE数据边界策略拆解.md](RCP_SCP与VPCE数据边界策略拆解.md)

<!-- kb-navigation:end -->
