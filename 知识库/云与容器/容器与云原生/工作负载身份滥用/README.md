# ECS/EKS 任务角色与 Pod Identity 滥用

本文对应 `RED-HANDOFF.md` 的 R-AUDIT-40 行，聚焦容器工作负载身份的获取与滥用面：ECS 任务角色/执行角色、EKS IRSA 与 Pod Identity、投影服务账户令牌、IMDS/容器凭据端点暴露、权限边界与审计线索。全文只做机制拆解与检测核对，示例账号、角色 ARN、集群与端点均使用 `<UPPER>` 占位符或文档网段，不写真实凭据与令牌。证据状态：**静态摘录**（对照固定 commit 的源码逐条摘录，未在本机启动 EKS/ECS 集群执行）。

## 1. 范围与上游原文

机制拆解基于以下库内原文副本，完整来源、commit、许可与校验值见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：

- [eks-pod-identity-webhook: annotations.go](上游原文/amazon-eks-pod-identity-webhook/pkg/annotations.go)、[constants.go](上游原文/amazon-eks-pod-identity-webhook/pkg/constants.go)、[handler.go](上游原文/amazon-eks-pod-identity-webhook/pkg/handler/handler.go)、[workloadidentity.go](上游原文/amazon-eks-pod-identity-webhook/pkg/handler/workloadidentity.go)
- [amazon-ecs-agent: refresh_credentials_responder.go](上游原文/amazon-ecs-agent/agent/acs/session/refresh_credentials_responder.go)、[task.go](上游原文/amazon-ecs-agent/agent/api/task/task.go)、[task_models.go](上游原文/amazon-ecs-agent/agent/data/models/task_models.go)
- [aws-sdk-go-v2: api_op_GetToken.go](上游原文/aws-sdk-go-v2/feature/ec2/imds/api_op_GetToken.go)、[api_op_GetIAMInfo.go](上游原文/aws-sdk-go-v2/feature/ec2/imds/api_op_GetIAMInfo.go)、[token_provider.go](上游原文/aws-sdk-go-v2/feature/ec2/imds/token_provider.go)
- [kubernetes: claims.go](上游原文/kubernetes/pkg/serviceaccount/claims.go)、[jwt.go](上游原文/kubernetes/pkg/serviceaccount/jwt.go)

## 2. 机制与材料拆解

### 2.1 EKS IRSA 与 Pod Identity：准入注入的凭据入口

`eks-pod-identity-webhook/pkg/annotations.go` 定义了 Pod 侧控制键：`RoleARNAnnotation = "role-arn"`、`AudienceAnnotation = "audience"`、`TokenExpirationAnnotation = "token-expiration"`、`SkipContainersAnnotation = "skip-containers"`、`UseRegionalSTSAnnotation = "sts-regional-endpoints"`。`pkg/constants.go` 给出令牌寿命边界：`MaxTokenExpiration = 86400`、`DefaultTokenExpiration = 86400`、`DefaultMinTokenExpiration = 79200`、`MinTokenExpiration = 600`（注释说明 600 秒是 kube-apiserver 下限，24 小时是 EKS 上限），并声明 `AwsEnvVarContainerCredentialsFullUri = "AWS_CONTAINER_CREDENTIALS_FULL_URI"`、`AwsEnvVarContainerAuthorizationTokenFile = "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"`；同文件还给出 Pod Identity 的 SPIFFE 路径 `WorkloadIdentitySocketPath = "/var/run/secrets/pods.eks.amazonaws.com/workloadidentity/agent.sock"` 与 `SpiffeEnvVarEndpointSocket = "SPIFFE_ENDPOINT_SOCKET"`。

`pkg/handler/handler.go` 的 `Modifier.addEnvToContainer` 是注入核心：先检查容器已有环境变量集合 `webIdentityKeys`（`AWS_ROLE_ARN`、`AWS_WEB_IDENTITY_TOKEN_FILE`）与 `containerCredentialsKeys`（`AWS_CONTAINER_CREDENTIALS_FULL_URI`、`AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE`），以及 `AWS_REGION`/`AWS_DEFAULT_REGION` 与 `AWS_STS_REGIONAL_ENDPOINTS`；若已有对应键且与当前 patch 模式一致则跳过注入。`buildPodPatchConfig` 从 ServiceAccount 缓存取 `response.RoleARN`，生成 `WebIdentityPatchConfig{RoleArn: response.RoleARN}`；容器凭据模式则由 `ContainerCredentialsPatchConfig` 提供。`parsePodAnnotations` 与 `addJitterToDefaultToken` 处理注解覆盖与默认过期抖动。

安全含义：`role-arn` 注解与服务账户的信任绑定决定了 Pod 能否换取该 IAM 角色；若 ServiceAccount 的信任策略过宽或注解被允许修改，工作负载身份可被非预期 Pod 承接。跳过注入的容器仍可能从共享卷、投影令牌或元数据地址读取凭据。

### 2.2 ECS 任务角色与执行角色

`amazon-ecs-agent/agent/acs/session/refresh_credentials_responder.go` 的 `credentialsMetadataSetter.SetTaskRoleCredentialsMetadata` 从 ACS 下发的 `ecsacs.IAMRoleCredentialsMessage` 读取 `RoleCredentials`，调用 `task.SetCredentialsID(aws.ToString(message.RoleCredentials.CredentialsId))` 与 `task.SetTaskRoleArn(aws.ToString(message.RoleCredentials.RoleArn))`；`SetExecRoleCredentialsMetadata` 对应调用 `task.SetExecutionRoleCredentialsID` 与 `task.SetExecutionRoleArn`，并刷新 domainless gMSA 执行角色凭据。`getCredentialsMessageTask` 按任务 ARN 在任务引擎中查找目标，找不到时返回错误。

`agent/api/task/task.go` 与 `agent/data/models/task_models.go` 保存任务与凭据字段及其持久化模型。任务角色（容器内应用使用）与执行角色（代理拉取镜像、写日志使用）分离，但两者都经 ACS 消息下发到代理并进入容器可见的凭据交换链；`AWS_CONTAINER_CREDENTIALS_RELATIVE_URI` 一类容器凭据端点只在任务网络命名空间内可达，是否暴露给同节点其他容器取决于网络模式与主机端口映射。

### 2.3 元数据端点与 SDK 行为

`aws-sdk-go-v2/feature/ec2/imds/api_op_GetToken.go` 定义 `const tokenTTLHeader = "X-Aws-Ec2-Metadata-Token-Ttl-Seconds"`，`tokenTTLRequestHeader.HandleSerialize` 用 `req.Header.Set(tokenTTLHeader, strconv.Itoa(int(input.TokenTTL/time.Second)))` 设置请求头，响应解析读取 `resp.Header.Get(tokenTTLHeader)` 并换算为 `TokenTTL`。`api_op_GetIAMInfo.go` 对应实例角色信息端点读取；`token_provider.go` 负责 token 的获取与复用。

IMDSv2 的 PUT token 与后续带 `X-aws-ec2-metadata-token` 头的 GET 是强信号，但同一节点上合法 SDK 也会周期性调用；区分非法访问应看调用进程是否属于容器、目标路径是否为 `/latest/meta-data/iam/security-credentials/` 或 `/latest/api/token`，以及是否来自非预期容器。Kubernetes 侧 `pkg/serviceaccount/claims.go` 的 `Claims(...)` 明确构造 `Audience: jwt.Audience(audience)` 并校验过期、签发者与绑定对象；超期令牌通过 `audit.AddAuditAnnotation(ctx, "authentication.k8s.io/stale-token", auditInfo)` 写入审计注解，为跨服务时间线提供锚点。

### 2.4 核对前提与版本边界

- `eks-pod-identity-webhook` 同时支持 IRSA（WebIdentity）与 EKS Pod Identity（容器凭据/SPIFFE socket）两套注入路径；`addEnvToContainer` 先扫描容器已有环境变量，同一容器同时定义两套键时跳过注入，因此仅看 Pod 环境变量无法区分「webhook 注入」与「用户显式声明」。
- `DefaultTokenExpiration = 86400`、`DefaultMinTokenExpiration = 79200` 的抖动区间来自固定 commit；`token-expiration` 注解可覆盖默认值，且下限受 kube-apiserver 约束（源码注释为 600 秒）。核对 audience 与过期时间时应以实际挂载令牌的 JWT claims 为准。
- ECS 任务凭据由 ACS 消息推送到代理，任务角色与执行角色分别对应 `SetTaskRoleCredentialsMetadata` 与 `SetExecRoleCredentialsMetadata`；不同 ECS 启动类型（EC2 与 Fargate）下容器凭据端点的网络可达性不同，须按任务网络模式核对。
- `aws-sdk-go-v2` 的 IMDSv2 token 头与 TTL 解析说明 SDK 侧行为；若实例强制 IMDSv2 且 hop limit 为 1，则容器通常无法直达 `169.254.169.254`，此时「无 IMDS 流日志」不能替代对任务角色权限的核对。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 投影服务账户令牌被读取 | 容器进程读 `/var/run/secrets/kubernetes.io/serviceaccount/token` 或 Pod Identity 路径；`AWS_ROLE_ARN`/`AWS_WEB_IDENTITY_TOKEN_FILE` 环境变量 | 合法 SDK 与控制器同样读取；核对进程名、目标 audience 与角色绑定 |
| STS WebIdentity 换取 | CloudTrail `AssumeRoleWithWebIdentity`：`userIdentity.type`、`userIdentity.webIdentityPrincipalId`、`requestParameters.roleArn`、`sourceIPAddress`、`eventTime` | 每个合法 Pod 启动都会换取；按 ServiceAccount+角色白名单与异常主体/时间窗收敛 |
| ECS 任务角色刷新 | CloudTrail `GetRoleCredentials` / ECS ACS 消息对应记录；代理日志中的 `CredentialsId`、`RoleArn` | 正常刷新周期会命中；关注未登记的 `RoleArn` 与凭据 ID 变更 |
| 容器凭据端点与 IMDS | VPC 流日志/网络遥测指向 `169.254.169.254` 或容器凭据地址；IMDSv2 `PUT /latest/api/token` 与 `X-Aws-Ec2-Metadata-Token-Ttl-Seconds` | 合法 SDK 高频调用；用进程归因、HTTP hop limit 与网络策略核对降噪 |
| 权限边界变更 | IAM 信任策略、`role-arn` 注解、ServiceAccount 绑定、Pod `skip-containers` 注解变更记录 | IaC 发布会产生同类变更；以变更单与主体白名单区分 |
| 令牌过期与陈旧 | Kubernetes audit annotation `authentication.k8s.io/stale-token` 与 `jwt.ErrInvalidAudience` 类拒绝 | 时钟漂移会触发陈旧注解；先校准 NTP 再判断 |

ATT&CK 映射：已确认 `T1552.005`（Cloud Instance Metadata API，IMDS/实例凭据读取）、`T1078.004`（Valid Accounts: Cloud Accounts，工作负载云身份滥用）、`T1098.003`（Additional Cloud Roles，任务/服务账户角色绑定扩张）。IRSA 令牌伪造与容器凭据端点滥用具体技术的编号 **写卡时核对**，不凭猜测补 ID。

核对清单（仅隔离测试集群与自有测试账号）：

1. 核对每个 ServiceAccount 的 `role-arn` 注解/信任策略与允许的命名空间，记录 audience 与 `token-expiration`。
2. 核对 ECS 任务定义的 `taskRoleArn` 与 `executionRoleArn` 是否分离，确认容器网络模式与凭据端点可达范围。
3. 确认 IMDSv2 强制启用且 hop limit 限制容器直达；对容器访问 `169.254.169.254` 建立网络策略基线。
4. 导出 CloudTrail `AssumeRoleWithWebIdentity` 与 `GetRoleCredentials`，按 `webIdentityPrincipalId`/`roleArn`/`sourceIPAddress` 对齐 Pod 启动时间。
5. 对齐 kube-apiserver 审计注解与 STS 事件，标注缺失数据面日志造成的证据缺口。

### 3.1 只读核对片段（不执行凭据换取）

以下片段仅对离线导出的 CloudTrail JSON Lines 做聚合统计，不调用 STS、IMDS 或容器凭据端点，不打印令牌或临时密钥。

```bash
# 输入：测试账号导出的 CloudTrail JSON Lines <AUDIT_JSON>。
# 作用：按 webIdentity 主体与角色 ARN 汇总 AssumeRoleWithWebIdentity 调用，核对异常角色绑定。
# 注意：只输出聚合字段与事件时间范围，不输出临时凭据字段。
jq -rs '
  map(select(.eventName == "AssumeRoleWithWebIdentity")) |
  group_by([.userIdentity.webIdentityPrincipalId, .requestParameters.roleArn])[] |
  {
    principal: .[0].userIdentity.webIdentityPrincipalId,
    role_arn: .[0].requestParameters.roleArn,
    calls: length,
    source_ips: (map(.sourceIPAddress) | unique | length),
    first: (map(.eventTime) | min),
    last: (map(.eventTime) | max)
  }
' <AUDIT_JSON>
```

条件：`<AUDIT_JSON>` 仅含自有测试账号的审计导出；若账号同时使用 IRSA、Pod Identity 与 ECS 任务角色，需分别核对事件来源与主体格式。
检测/噪声：正常的 Pod 启动与任务扩缩容会产生周期性换取；主要误报来自批量发布与节点重建，须结合 Kubernetes 审计中的 Pod 创建时间和 ECS 任务 ARN 对齐。

### 3.2 证据缺口登记

| 缺口场景 | 可验证结论 | 不可推断结论 |
| --- | --- | --- |
| 只有 CloudTrail `AssumeRoleWithWebIdentity` | 哪个 webIdentity 主体换取了哪个角色 | 容器拿到了令牌后访问了哪些下游资源 |
| 只有 Pod 定义，无运行时遥测 | 声明的注解、环境变量与挂载卷 | 令牌在容器内被哪个进程实际读取 |
| 只有 VPC 流日志，无进程归因 | 是否访问 `169.254.169.254` | 是否由容器内恶意进程发起、是否成功取得凭据 |

## 4. 来源与许可

- 来源：`amazon-eks-pod-identity-webhook`、`amazon-ecs-agent`、`aws-sdk-go-v2`、`kubernetes`，原始地址与固定 commit 见 [上游原文/README.md](上游原文/README.md)；库内相对链接见第 1 节。
- 取得时间：2026-12-24；许可：均为 Apache-2.0，原文按各自许可独立保留；正文为库内补写（MIT），原文与补写分开。
- 适用条件：用于授权隔离集群的防御核对与字段对照；证据状态为 `静态摘录`，未在本机运行 EKS/ECS、未调用 STS 或 IMDS。示例 ARN 与端点仅作占位，不含真实凭据。
