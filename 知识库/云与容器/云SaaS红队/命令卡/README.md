# 云 SaaS 红队命令卡

本目录按 RED-HANDOFF 第十节拆分出的 R-CLD-01..04 场景卡：一张卡对应一个云服务的一个动作，卡内并列同一场景的命令单元。覆盖 AWS、GCP、Azure 的身份确认、IAM/资源枚举、元数据服务与对象存储；命令均使用占位符，不包含真实账号、密钥或运行记录。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-CLD-01 | [AWS当前身份确认.md](AWS当前身份确认.md) | AWS STS/IAM：凭据来源与调用者身份；profile 列表/切换与 EKS kubeconfig 接入（R-KALI-204 补写） | 靶场实测；文档核对（R-KALI-204 补写） |
| R-CLD-01 | [AWS IAM枚举.md](AWS IAM枚举.md) | AWS IAM：用户、角色、策略与密钥元数据 | 靶场实测 |
| R-CLD-01 | [AWS EC2实例枚举.md](AWS EC2实例枚举.md) | AWS EC2：实例与实例配置文件枚举 | 靶场实测 |
| R-CLD-02 | [AWS IMDSv2元数据读取.md](AWS IMDSv2元数据读取.md) | AWS IMDS：令牌获取与实例元数据 | 靶场实测 |
| R-CLD-02 | [GCP元数据服务访问.md](GCP元数据服务访问.md) | GCP Metadata：请求头与默认服务账号令牌 | 靶场实测 |
| R-CLD-02 | [Azure IMDS访问.md](Azure IMDS访问.md) | Azure IMDS：计算属性与托管身份令牌 | 靶场实测 |
| R-CLD-03 | [GCP访问令牌与配置检查.md](GCP访问令牌与配置检查.md) | gcloud：访问令牌、项目与配置 | 靶场实测 |
| R-CLD-03 | [Azure托管身份登录.md](Azure托管身份登录.md) | Azure CLI：云注册与托管身份登录 | 靶场实测 |
| R-CLD-03 | [Azure资源与权限枚举.md](Azure资源与权限枚举.md) | ARM：资源组、VM、角色分配与有效权限 | 靶场实测 |
| R-CLD-04 | [S3存储桶枚举与权限判读.md](S3存储桶枚举与权限判读.md) | S3：桶/对象列表、ACL 与匿名访问 | 靶场实测 |
| R-CLD-04 | [GCS存储桶枚举与访问判读.md](GCS存储桶枚举与访问判读.md) | GCS：桶与对象列表、拒绝判读 | 靶场实测 |
| R-CLD-04 | [Azure Blob容器枚举.md](Azure Blob容器枚举.md) | Blob：容器与 Blob 列表、拒绝判读 | 靶场实测 |
| R-CLD3-01 | [元数据.md](元数据.md) | AWS IMDS/ECS、GCP Metadata、Azure IMDS：请求头要求、身份与临时凭据 | 靶场实测 |
| R-CLD3-02 | [对象存储公开面.md](对象存储公开面.md) | S3/GCS/Blob：匿名访问、桶策略/ACL/PublicAccessBlock、版本与日志、预签名 URL | 靶场实测 |
| R-CLD3-03 | [跨账号链.md](跨账号链.md) | STS/IAM：角色信任条件键、AssumeRole/WebIdentity 成功与拒绝分支 | 靶场实测 |
| R-CLD3-04 | [身份提供方.md](身份提供方.md) | Entra ID/Graph：应用注册、redirect URI、服务主体、同意 scope 与应用凭据 | 靶场实测 |
| R-CLD3-05 | [共享与邮箱规则.md](共享与邮箱规则.md) | Graph/Drive：云盘共享链接权限、邮箱转发与收件规则 | 靶场实测 |
| R-CLD3-06 | [CI_OIDC.md](../代码卡/CI_OIDC.md) | CI：GitHub Actions/OIDC 信任、workflow 权限、环境审批与 Runner 核对（代码卡） | 文档核对 |
| R-CLD3-07 | [K8s云身份.md](../代码卡/K8s云身份.md) | K8s：ServiceAccount 云身份注解、Projected 令牌、RBAC 与令牌声明核对（代码卡） | 文档核对 |
| R-CLD3-08 | [云持久化.md](云持久化.md) | AWS IAM/Lambda/EventBridge、Entra 应用凭据、GCP 服务账号 IAM：建立与复核 | 靶场实测 |
| R-CLD3-09 | [云审计日志.md](云审计日志.md) | CloudTrail/GuardDuty、Azure 诊断设置、GCP Audit 与日志桶保留 | 靶场实测 |
| R-CLD3-10 | [云清理撤收.md](云清理撤收.md) | 按逆序删除密钥/用户/策略/规则/函数/应用凭据/信任并复核 | 靶场实测 |
| R-KALI-203 | [AWS密钥与SSM命令执行.md](AWS密钥与SSM命令执行.md) | Secrets Manager 取值、SSM 下发/取回命令、Lambda 调用与 S3 sync | 文档核对 |

## 判读要点

- AWS CLI 需要显式 region；无凭据、无区域、端点不可达分别对应 `NoCredentials`、`NoRegion`、`Could not connect to the endpoint URL`。
- 云元数据服务都要请求头：AWS IMDSv2 需要先 `PUT /latest/api/token`，GCP 要求 `Metadata-Flavor: Google`，Azure 要求 `Metadata: true`。
- `gcloud --access-token-file` 只用于携带令牌，不生成 credentialed account；`az` 对自签 ARM 端点需要 `REQUESTS_CA_BUNDLE`。
- 对象存储的公开读看 ACL（AllUsers READ）或匿名访问状态码；私有对象通常是 403/AccessDenied，不要把 403 误判成对象不存在。
- 角色信任看 `AssumeRolePolicyDocument` 的 `Principal` 与 `Condition`（`sts:ExternalId`、OIDC `aud`/`sub`）；创建类操作（IAM 用户/密钥、规则、函数、应用凭据）必须按清理卡逆序删除并复核。
- Secrets Manager 取值、SSM 命令执行、Lambda 调用与 S3 同步都会留下 CloudTrail/服务日志并可能改变资源；只在沙箱测试账号使用最小权限凭据，先 dryrun/无害命令，测试后清理 Secret、函数、实例与同步目录。
- profile 名称不代表权限，先 `aws configure list-profiles` 再 `sts get-caller-identity --profile` 核对；`aws configure` 会写 `~/.aws`，EKS `update-kubeconfig` 会写/合并 kubeconfig，先 `--dry-run` 并用隔离 `--kubeconfig`，测试后清理。

## 相关目录

- 上级：[云SaaS红队](../README.md)、[云与容器](../../README.md)
- 同方向：[AWS云服务](../../AWS云服务/README.md)、[Azure云服务](../../Azure云服务/README.md)、[GoogleCloud云服务](../../GoogleCloud云服务/README.md)
- 机制与检测：[AWS 权限求值](../../容器与云原生/云身份与资源权限/AWS权限求值/README.md)、[云身份与 OAuth 滥用](../../容器与云原生/云身份与OAuth滥用/README.md)、[Kubernetes 攻击面](../../容器与云原生/Kubernetes攻击面/README.md)
- 代码卡：[代码卡/README.md](../代码卡/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场中 AWS CLI、Google Cloud SDK、Azure CLI 与本地模拟端点的实测输出整理。

<!-- kb-navigation:start -->

- [AWS密钥与SSM命令执行.md](AWS密钥与SSM命令执行.md)
- [云工具命令卡/](云工具命令卡/README.md)
- [AWS EC2实例枚举.md](AWS%20EC2实例枚举.md)
- [AWS IAM枚举.md](AWS%20IAM枚举.md)
- [AWS IMDSv2元数据读取.md](AWS%20IMDSv2元数据读取.md)
- [AWS当前身份确认.md](AWS当前身份确认.md)
- [Azure Blob容器枚举.md](Azure%20Blob容器枚举.md)
- [Azure IMDS访问.md](Azure%20IMDS访问.md)
- [Azure托管身份登录.md](Azure托管身份登录.md)
- [Azure资源与权限枚举.md](Azure资源与权限枚举.md)
- [GCP元数据服务访问.md](GCP元数据服务访问.md)
- [GCP访问令牌与配置检查.md](GCP访问令牌与配置检查.md)
- [GCS存储桶枚举与访问判读.md](GCS存储桶枚举与访问判读.md)
- [S3存储桶枚举与权限判读.md](S3存储桶枚举与权限判读.md)
- [云审计日志.md](云审计日志.md)
- [云持久化.md](云持久化.md)
- [云清理撤收.md](云清理撤收.md)
- [元数据.md](元数据.md)
- [共享与邮箱规则.md](共享与邮箱规则.md)
- [对象存储公开面.md](对象存储公开面.md)
- [跨账号链.md](跨账号链.md)
- [身份提供方.md](身份提供方.md)

<!-- kb-navigation:end -->
