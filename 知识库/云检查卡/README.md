# 云检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「二十一、云与容器检测验证（对照 R-CLD2）」中云侧的防守检查命令卡（`B-CLD2-01` 至 `B-CLD2-06`）。每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态；占位符统一用 `<>`，示例值仅使用占位符或合成值，不含真实账户、主机、凭据或生产日志。Kubernetes 专项卡见 [K8s检查卡](../K8s检查卡/README.md)，云与容器整体导航见 [云与容器](../云与容器/README.md)。

本批卡片证据状态均为「文档核对」：命令、字段与判据依据 AWS/Azure/Google Cloud 官方文档、CLI 参考与 Terraform/OpenTofu 文档整理，未在真实云账户或 IaC 仓库执行，未采集真实日志或扫描输出。上线前需在目标版本、权限、日志配置与工具版本上复核。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-CLD2-01 | [CloudTrail关键事件.md](CloudTrail关键事件.md) | 按身份/策略/密钥/角色切换/S3 访问清单检索 CloudTrail 事件编码与字段 |
| B-CLD2-02 | [身份变更.md](身份变更.md) | 检查新建管理员、策略附加/通配、信任策略变更与凭证滥用串联特征 |
| B-CLD2-03 | [对象存储配置.md](对象存储配置.md) | 核查 S3 桶策略、ACL、公共访问阻止、日志、加密、版本化与留存配置 |
| B-CLD2-04 | [Azure与GCP日志.md](Azure与GCP日志.md) | 检查 Azure Activity/Entra 与 GCP Cloud Audit 审计启用、留存与查询 |
| B-CLD2-05 | [IaC漂移与状态.md](IaC漂移与状态.md) | 对照计划结果、校验状态文件权限与敏感字段、检测 IaC 漂移 |
| B-CLD2-06 | [IaC扫描复核.md](IaC扫描复核.md) | 复核 Checkov/Trivy/tfsec 结果、误报例外、修复验证与规则基线 |

## 使用约定

- 所有命令为只读检查：不创建/修改/删除 IAM、S3/S3Control、Trail、诊断设置、日志 Sink、Terragrunt/Terraform 资源或状态；不执行 `terraform apply`、不开启/停止日志、不读取对象内容与密钥明文。
- 占位符（如 `<PROFILE>`、`<ACCOUNT_ID>`、`<REGION>`、`<BUCKET>`、`<SUBSCRIPTION_ID>`、`<PROJECT_ID>`、`<STATE_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`）按现场替换；云凭据通过既有授权会话提供。
- 机制背景与更多只读检查参见 [防守检查命令卡/AWS.md](../云与容器/防守检查命令卡/AWS.md)、[Azure与GCP.md](../云与容器/防守检查命令卡/Azure与GCP.md)、[构建环境.md](../云与容器/防守检查命令卡/构建环境.md) 与 [Kubernetes.md](../云与容器/防守检查命令卡/Kubernetes.md)。
