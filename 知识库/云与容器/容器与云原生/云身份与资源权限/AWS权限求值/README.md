# AWS 权限求值

本专题系统拆解 AWS IAM 请求鉴权引擎（Enforcement Code）的完整求值链：涵盖身份策略（Identity-based）、资源策略（Resource-based）、组织级控制策略（SCP 与 RCP）、权限边界（Permissions Boundaries）、会话策略（Session Policies）与 VPC Endpoint Policy 的交集/并集规则；厘清同账户与跨账户在资源策略放行上的关键差异、常见 Condition/NotAction 求值陷阱，以及 CloudTrail 与 IAM Access Analyzer 的审计检测映射。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 七阶段权限求值链、显式拒绝/允许/隐式拒绝优先级、同/跨账户差异与策略语法陷阱 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文策略样例、分析源码与规则拆解入口 |
| [RCP、SCP 与 VPCE 数据边界策略拆解](拆解注释/RCP_SCP与VPCE数据边界策略拆解.md) | `data-perimeter-policy-examples` 与 `service-control-policy-examples` 关键策略行号注释 |
| [IAM 策略展开与风险扫描源码拆解](拆解注释/IAM策略展开与风险扫描源码拆解.md) | `cloudsplaining` 与 `policy_sentry` 的策略解析、通配符展开与提权识别源码拆解 |
| [CloudTrail 权限异常 Sigma 规则拆解](拆解注释/CloudTrail权限异常Sigma规则拆解.md) | `SigmaHQ/sigma` 中 AssumeRole、跨用户建 Key 与 Glue PassRole 规则逐段注释 |
| [检测映射](检测映射.md) | CloudTrail 字段、IAM Access Analyzer 校验能力与高危权限变更检测矩阵 |
| [上游原文清单](上游原文/README.md) | 22 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [跨系统身份工程案例](../../../../身份权限/凭据获取与身份攻击/企业身份与信任关系/目录信任与身份同步/跨系统身份工程案例/README.md) | 目录同步、联合认证与工作流 OIDC 汇入 AWS 权限求值的跨专题静态推演案例、练习与证据片段 |
| [来源说明](../../../../参考资料/来源说明/红队与对抗/AWS权限求值.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [AWS 安全架构](../../../AWS安全架构/README.md)
- [AWS 云服务](../../../AWS云服务/README.md)
- [Kubernetes 攻击面](../../Kubernetes攻击面/README.md)

## 证据状态

- **静态阅读与源码/策略核验**：本专题归档的 `aws-samples`、`salesforce/cloudsplaining`、`salesforce/policy_sentry` 与 `SigmaHQ/sigma` 原文均按固定 Git 提交拉取并完成 SHA-256 校验，行号与函数名均经静态核验。
- **未执行声明**：未在任何 AWS 账户部署或模拟 SCP/RCP/IAM 策略，未调用 AWS STS 或 CloudTrail 实测接口。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
