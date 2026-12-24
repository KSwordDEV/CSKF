# 上游原文：ECS/EKS 任务角色与 Pod Identity 滥用

本目录保存 [工作负载身份滥用](../README.md) 引用的上游原文副本，原文与补写分开；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 2026-12-24，方式均为 `git clone --depth 1 --filter=blob:none --sparse` 后按路径稀疏检出。

| 项目目录 | 来源 URL | 固定 commit | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `amazon-eks-pod-identity-webhook/` | https://github.com/aws/amazon-eks-pod-identity-webhook | `5baefce5358c720fc05b130df5d801d2e8a733ac` | Apache-2.0（`LICENSE`） | `pkg/annotations.go`（`role-arn`/`audience`/`token-expiration`/`skip-containers` 注解）；`pkg/constants.go`（令牌有效期上下界、容器凭据与 SPIFFE 环境变量常量）；`pkg/handler/handler.go`（`addEnvToContainer`、`MutatePod`、WebIdentity 与容器凭据注入）；`pkg/handler/workloadidentity.go`（EKS Pod Identity 工作负载注入） |
| `amazon-ecs-agent/` | https://github.com/aws/amazon-ecs-agent | `02b1c6b1914d2440b61554b397bf1c5e14f5f9ea` | Apache-2.0（`LICENSE`） | `agent/acs/session/refresh_credentials_responder.go`（`SetTaskRoleCredentialsMetadata`/`SetExecRoleCredentialsMetadata` 与 ACS 凭据刷新）；`agent/api/task/task.go`（任务角色与容器凭据字段）；`agent/data/models/task_models.go`（任务凭据持久化模型） |
| `aws-sdk-go-v2/` | https://github.com/aws/aws-sdk-go-v2 | `ecb80edbbac3017602b344a5e45c1e99567c987d` | Apache-2.0（`LICENSE.txt`） | `feature/ec2/imds/api_op_GetToken.go`（IMDSv2 token 与 TTL 请求头）；`feature/ec2/imds/api_op_GetIAMInfo.go`（实例角色信息读取）；`feature/ec2/imds/token_provider.go`（token 提供与重试） |
| `kubernetes/` | https://github.com/kubernetes/kubernetes | `783f01b4c3573962b732ef55706da85e1a717f09` | Apache-2.0（`LICENSE`） | `pkg/serviceaccount/claims.go`（`Claims` 中 audience、过期、绑定对象与审计注解）；`pkg/serviceaccount/jwt.go`（服务账户 JWT 校验） |

适用条件：仅作机制与字段名核对、离线引用；示例中的账号、ARN 与地址均使用占位符或文档网段，未复制任何真实凭据或令牌。
