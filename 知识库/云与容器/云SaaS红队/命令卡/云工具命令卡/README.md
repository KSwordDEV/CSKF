# 云工具命令卡

本目录收录 R-CLD2-01..10、R-CLD2-16 与 R-KALI-214 的云 IaC、身份权限与审计工具命令卡。卡内命令使用占位符，不包含真实账号、密钥、主机或运行记录；每张卡标明证据状态，未在本地模拟端点跑通的步骤写为“文档核对”。

## 索引

| 编号 | 命令卡 | 工具与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-CLD2-01 | [Pacu.md](Pacu.md) | Pacu：会话初始化、凭据加载、模块查询与执行、结果导出 | 靶场实测 |
| R-CLD2-02 | [CloudFox.md](CloudFox.md) | CloudFox：AWS/Azure 枚举模块、输出目录与权限分析 | 文档核对 |
| R-CLD2-03 | [IAM分析.md](IAM分析.md) | aws-enumerator 与 AWS CLI：IAM 角色、策略、信任与模拟求值 | 靶场实测 |
| R-CLD2-04 | [AWS提权条件.md](AWS提权条件.md) | AWS IAM/Lambda/STS：信任策略、用户策略、Lambda 资源策略与提权条件检查 | 靶场实测 |
| R-CLD2-05 | [对象存储探测.md](对象存储探测.md) | S3：桶/对象枚举、ACL、策略、公开访问与拒绝判读 | 靶场实测 |
| R-CLD2-06 | [AzureHound.md](AzureHound.md) | AzureHound：Entra ID/ARM 采集、认证方式与 BloodHound 导入 | 文档核对 |
| R-CLD2-07 | [ROADtools.md](ROADtools.md) | ROADtools：设备码/令牌文件认证、令牌解析与 Graph 查询 | 文档核对 |
| R-CLD2-08 | [GCP枚举.md](GCP枚举.md) | gcloud：身份、项目、角色、服务账号、策略与审计查询 | 靶场实测 |
| R-CLD2-09 | [Terraform只读查看.md](Terraform只读查看.md) | Terraform：plan/show/output/state 只读查看与敏感字段 | 靶场实测 |
| R-CLD2-10 | [IaC扫描.md](IaC扫描.md) | tfsec、Checkov、Trivy config、Terrascan：配置错误扫描 | 靶场实测 |
| R-CLD2-16 | [审计日志查询.md](审计日志查询.md) | CloudTrail/CloudWatch、Cloud Audit Logs、Azure Activity Log 查询 | 靶场实测 |
| R-KALI-214 | [PMapper与权限图.md](PMapper与权限图.md) | PMapper 权限图/查询/提权预设、CloudMapper 采集/报告、ScoutSuite 配置审计 | 文档核对 |

## 判读要点

- 云工具通常复用本地凭据链：AWS 看 `AWS_PROFILE`/`AWS_ENDPOINT_URL`，GCP 看 `gcloud` 配置与 `--access-token-file`，Azure 看 `az login`/令牌文件；不要把临时令牌写入命令卡或提交到仓库。
- IAM 的 `simulate-principal-policy` 只对调用者可见的策略求值；`implicitDeny` 表示没有显式允许，不等于目标一定不可被其他路径访问，需结合资源策略、角色信任和 SCP 判断。
- 对象存储的 403 可能是权限不足，也可能是对象不存在；S3 的 `HeadObject` 不返回对象体，判断公开读要看 ACL/桶策略或匿名请求状态码。
- IaC 扫描器需要规则或漏洞库：Checkov 必须避免误触发联网下载，Terrascan 离线运行需提供 `--policy-path`，Trivy 首次运行需要预先取得数据库。
- IAM 权限图工具是本地静态推断：PMapper/CloudMapper 的查询与报告依赖已采集数据，图过期或权限缺口会漏报；CloudMapper 2.10.0 的 `report` 必须用 `--accounts`（复数），ScoutSuite 用 `scout aws` 子命令而不是 `--target aws`。
- K8s 命令卡见 [K8s命令卡](../../../容器与云原生/命令卡/K8s命令卡/README.md)。

## 相关目录

- 上级：[命令卡](../README.md)、[云SaaS红队](../../README.md)、[云与容器](../../../README.md)
- 场景卡：[AWS IAM枚举.md](../AWS IAM枚举.md)、[S3存储桶枚举与权限判读.md](../S3存储桶枚举与权限判读.md)、[云审计日志.md](../云审计日志.md)
- 机制与检测：[AWS 权限求值](../../../容器与云原生/云身份与资源权限/AWS权限求值/README.md)、[云身份与 OAuth 滥用](../../../容器与云原生/云身份与OAuth滥用/README.md)、[Kubernetes 攻击面](../../../容器与云原生/Kubernetes攻击面/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据各工具 `--help`、官方命令文档与隔离模拟端点实测结果整理，证据状态见各卡卡头。

<!-- kb-navigation:start -->

- [AWS提权条件.md](AWS提权条件.md)
- [AzureHound.md](AzureHound.md)
- [CloudFox.md](CloudFox.md)
- [GCP枚举.md](GCP枚举.md)
- [IAM分析.md](IAM分析.md)
- [IaC扫描.md](IaC扫描.md)
- [Pacu.md](Pacu.md)
- [PMapper与权限图.md](PMapper与权限图.md)
- [ROADtools.md](ROADtools.md)
- [Terraform只读查看.md](Terraform只读查看.md)
- [审计日志查询.md](审计日志查询.md)
- [对象存储探测.md](对象存储探测.md)

<!-- kb-navigation:end -->
