# 云跨账号与 SaaS 横向（R-LAT-13）

- 服务：AWS STS/IAM/S3、GCP IAM、Azure CLI、实例元数据与 SaaS API ｜ 端口：443/tcp ｜ 动作：确认云身份、角色扮演与权限评估、枚举云资源、查询元数据与验证 SaaS 令牌 ｜ 工具：`aws`、`gcloud`、`az`、`curl` ｜ 适用系统与版本：Kali GNU/Linux Rolling（aws-cli 2.36.17、gcloud 596.0.1、azure-cli 2.91.0；本地隔离模拟端点） ｜ 前提：已有授权测试云凭据或模拟端点；跨账号/SaaS 操作需明确书面授权；禁止向未授权真实实例请求元数据 ｜ 占位符：`<AWS_ENDPOINT_URL>`、`<ROLE_ARN>`、`<SESSION_NAME>`、`<PRINCIPAL_ARN>`、`<GCP_CONFIG>`、`<TOKEN_FILE>`、`<PROJECT_ID>`、`<TARGET_URL>`、`<BEARER_TOKEN>`、`<METADATA_IP>`、`<RESOURCE>` ｜ 证据状态：靶场实测

## AWS 身份、角色链与资源

`aws sts get-caller-identity --endpoint-url <AWS_ENDPOINT_URL> --query "Arn" --output text`
条件：需要确认当前 AWS 凭据对应的身份或验证模拟端点时使用。
作用：返回当前调用者 ARN、Account 与 UserId；真实环境返回 IAM 用户/角色身份，模拟端点返回受控测试身份。
`aws sts assume-role --role-arn <ROLE_ARN> --role-session-name <SESSION_NAME> --endpoint-url <AWS_ENDPOINT_URL> --query "Credentials.AccessKeyId" --output text`
条件：目标角色信任策略允许当前身份扮演，且已授权测试角色链时使用。
作用：调用 STS AssumeRole 获取临时凭据；只查询 AccessKeyId 用于确认扮演是否成功，不把完整 SecretAccessKey/SessionToken 写入文件。
`aws iam list-roles --endpoint-url <AWS_ENDPOINT_URL> --query "Roles[].RoleName" --output text`
条件：当前身份有 `iam:ListRoles` 权限时使用。
作用：列出可发现的 IAM 角色名，结合角色信任策略寻找可继续扮演或跨账户的角色。
`aws iam list-users --endpoint-url <AWS_ENDPOINT_URL> --query "Users[].UserName" --output text`
条件：当前身份有 `iam:ListUsers` 权限时使用。
作用：列出 IAM 用户名；可与访问密钥、策略与角色信任关系交叉确认横向入口。
`aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names s3:GetObject --endpoint-url <AWS_ENDPOINT_URL> --query "EvaluationResults[0].EvalDecision" --output text`
条件：需要判断某主体对指定动作是显式允许还是隐式拒绝时使用。
作用：返回 `allowed` 或 `implicitDeny` 等策略评估结果；只代表 IAM 策略计算，不包含资源策略、SCP 与 KMS 全部条件。
`aws s3api list-buckets --endpoint-url <AWS_ENDPOINT_URL> --query "Buckets[].Name" --output text`
条件：需要查看当前身份可见的 S3 桶名时使用。
作用：列出桶名；能否读取对象还要看桶策略、ACL 与 `s3:GetObject` 权限，不要把列出桶当成可读数据。

判读：本机模拟端点中 `sts get-caller-identity` 返回测试 IAM 用户 ARN，`sts assume-role` 输出临时 AccessKeyId；对信任策略拒绝的角色返回 `AccessDenied`。`simulate-principal-policy` 对 `s3:GetObject` 返回 `allowed`，对未授权动作会返回 `implicitDeny`；`list-roles`/`list-users`/`list-buckets` 均可用于确认可见资源范围。

## GCP、Azure 与 SaaS 令牌

`gcloud --configuration=<GCP_CONFIG> --access-token-file=<TOKEN_FILE> projects list --format="value(projectId)"`
条件：已有 GCP 访问令牌并配置了隔离的 gcloud 配置时使用；令牌文件应仅授权测试账户可读。
作用：列出当前令牌可见的项目 ID，作为 IAM、服务账号和日志枚举的入口。
`gcloud --configuration=<GCP_CONFIG> --access-token-file=<TOKEN_FILE> iam service-accounts list --project <PROJECT_ID> --format="value(email)"`
条件：当前身份有 `iam.serviceAccounts.list` 权限时使用。
作用：列出项目内服务账号邮箱，用于检查可扮演主体、密钥与工作负载身份绑定。
`az account list --output table`
条件：需要确认 Azure CLI 当前已登录的租户与订阅时使用；未登录会提示先执行 `az login`。
作用：列出当前 CLI 上下文中的订阅与租户；本地未建立凭据时只有提示、没有订阅行。
`curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer <BEARER_TOKEN>" <TARGET_URL>`
条件：已取得授权的 SaaS API 令牌，并确认 `<TARGET_URL>` 属于测试范围时使用。
作用：仅输出 HTTP 状态码验证令牌有效性与接口可达；200 与 401/403 可用于区分令牌权限，完整响应只按证据规范保存。
`curl -s -H "Metadata-Flavor: Google" http://<METADATA_IP>/computeMetadata/v1/instance/service-accounts/default/token`
条件：仅在授权测试环境把 `<METADATA_IP>` 指向受控元数据模拟服务时使用；不要对生产实例发起未授权查询。
作用：模拟 GCP 元数据服务的服务账号令牌读取，响应通常为含 `access_token` 与 `expires_in` 的 JSON；缺少 `Metadata-Flavor` 头时应返回 403。
`curl -s -H "Metadata: true" "http://<METADATA_IP>/metadata/identity/oauth2/token?api-version=2018-02-01&resource=<RESOURCE>"`
条件：仅在授权测试环境验证 Azure 托管标识令牌端点时使用；`<RESOURCE>` 指向授权资源 URI。
作用：向模拟的 IMDS 请求 OAuth2 令牌，用于核对应用/实例是否具有托管标识以及目标资源的访问范围。

判读：本机 `gcloud` 配置读取到测试项目与服务账号，`az account list` 在未登录时只给出 `az login` 提示；SaaS 接口用有效测试令牌返回 200、错误令牌返回 401；受控元数据模拟服务在携带 `Metadata-Flavor: Google` 时返回令牌 JSON，缺少请求头时返回 403。真实云环境的 IMDS 地址、租户 ID 与令牌不得写入正式材料。

## 预期输出与失败分支

- `AccessDenied`：STS AssumeRole 被角色信任策略或权限拒绝；检查调用者 ARN、角色 ARN 与 `sts:AssumeRole` 授权，不要反复尝试不同角色。
- `InvalidClientTokenId`/`ExpiredToken`：AWS 凭据无效或过期；检查配置文件、环境变量与临时凭据有效期。
- GCP 返回权限不足或 `NOT_FOUND`：当前令牌无项目/服务账号可见权限，或项目 ID 不存在；核对 `<GCP_CONFIG>` 与 `<PROJECT_ID>`。
- `az account list` 只显示登录提示：Azure CLI 未建立上下文；在授权的测试租户完成登录后再枚举。
- SaaS 接口返回 401：Bearer 令牌无效、过期或缺少请求头；返回 403 表示令牌有效但无权访问该资源。
- 元数据端点返回 403 或超时：缺少必需请求头，或 `<METADATA_IP>` 并非受控测试端点；不要继续对未授权地址重试。

## 对应检测观测

- AWS CloudTrail：`GetCallerIdentity`、`AssumeRole`、`ListRoles`、`ListUsers`、`ListAccessKeys`、`SimulatePrincipalPolicy`、`ListBuckets` 的调用主体、源 IP 与异常时间分布。
- GCP Cloud Audit Logs：`google.iam.admin.v1.ListServiceAccounts`、项目列表与令牌来源；`gcloud` 客户端 User-Agent。
- Azure 登录与活动日志：`az login` 上下文、令牌请求、托管标识访问与订阅枚举。
- SaaS 网关日志：Bearer 令牌请求的 401/403 比例、异常 User-Agent、跨租户资源 ID 访问；实例元数据访问需关注非预期进程或容器内 curl。

## 来源与许可

- 工具版本：aws-cli 2.36.17、gcloud 596.0.1、azure-cli 2.91.0、curl 8.x（Kali GNU/Linux Rolling 本地隔离环境，2026-12-23 实测）。
- AWS STS/IAM/S3/IMDS 文档；Google Cloud IAM 与元数据服务文档；Azure CLI 与实例元数据服务文档；本地模拟端点仅用于验证命令语法和权限分支。
- 许可：aws-cli Apache-2.0，gcloud Apache-2.0，azure-cli MIT，curl curl 许可；各云服务条款按其官方文档。
