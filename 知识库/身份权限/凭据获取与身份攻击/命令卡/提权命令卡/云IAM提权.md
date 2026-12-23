# 云 IAM 权限提升路径（R-PE-06）

服务：AWS IAM/STS、Microsoft Entra ID、Azure RBAC、GCP IAM（云身份与权限服务） ｜ 端口：443/tcp ｜ 动作：按当前云身份只读核对可导致权限提升的 IAM 动作组合（PassRole、策略版本、信任策略、联合令牌、管理员到应用凭据、角色绑定、服务账号 actAs 与 IAM 策略修改） ｜ 工具：`aws`（AWS CLI v2）、`az`（Azure CLI 2.x）、`gcloud`（Google Cloud CLI）、`curl` ｜ 适用系统与版本：AWS CLI 2.x、Azure CLI 2.9x、Google Cloud CLI 5xx；靶场以本地模拟端点核对命令与输出格式 ｜ 前提：已取得云环境只读凭据或托管身份；仅在授权测试账号/模拟端点执行，不改动生产 IAM 策略 ｜ 占位符：`<ACCOUNT_ID>`、`<ROLE_NAME>`、`<POLICY_ARN>`、`<SUBJECT_ID>`、`<TENANT_ID>`、`<PROJECT_ID>`、`<SA_EMAIL>`、`<REGION>` ｜ 证据状态：靶场实测

## AWS：身份与可提权动作核对

`aws sts get-caller-identity --output json`
条件：使用任意 AWS 凭据（环境变量、共享文件、实例角色）时先确认当前主体 ARN 与账号，作为后续权限判断基准。
作用：`get-caller-identity` 返回 `UserId`、`Account`、`Arn`，不访问其他服务；失败时常见 `Unable to locate credentials` 或 `InvalidClientTokenId`。
`aws iam simulate-principal-policy --policy-source-arn arn:aws:iam::<ACCOUNT_ID>:role/<ROLE_NAME> --action-names iam:PassRole iam:CreatePolicyVersion iam:UpdateAssumeRolePolicy iam:GetFederationToken --output table`
条件：确定当前角色是否具备四类经典提权动作时使用；只做策略模拟，不真正调用动作。
作用：`--policy-source-arn` 指定要评估的主体，`--action-names` 列出待测动作；`allowed` 表示显式允许，`implicitDeny` 表示无匹配允许，`EvalDecisionDetails` 给出拒绝来源；结果还可能受 SCP/边界策略影响，需要再核对。
`aws iam list-attached-role-policies --role-name <ROLE_NAME> --output table`
条件：模拟结果不确定时核对角色实际绑定的托管策略清单，判断 `Action: "*"` 或 `iam:*` 等宽泛授权时使用。
作用：返回 `PolicyName`/`PolicyArn`；结合 `aws iam get-policy-version` 可查具体 Action 是否包含 PassRole 或 Policy 写入，避免只看模拟单个动作。
`aws iam get-role --role-name <ROLE_NAME> --query 'Role.AssumeRolePolicyDocument'`
条件：核对角色信任策略是否允许 `*` 主体或宽松的 `sts:AssumeRole` 条件、判断跨账号/任人扮演风险时使用。
作用：`--query` 直接取出 `AssumeRolePolicyDocument`；出现 `"Principal": {"AWS": "*"}` 且无 `aws:PrincipalArn`/`aws:SourceAccount` 条件即为高风险信任。
`aws sts get-federation-token --name lab-federation --policy-arns arn:aws:iam::<ACCOUNT_ID>:policy/<POLICY_NAME> --duration-seconds 3600 --output json`
条件：当前主体具备 `sts:GetFederationToken` 且需要验证能否派生长期有效（最长 36 小时）临时凭据时使用；仅在隔离测试账号执行。
作用：`--name` 是联合令牌会话名，`--policy-arns` 可进一步收窄权限，`--duration-seconds` 最长 129600；返回 `Credentials`（含 AccessKeyId/SecretAccessKey/SessionToken），应在测试后删除或不再使用。

## Entra ID：管理员到应用凭据路径核对

`az rest --method GET --url "https://graph.microsoft.com/v1.0/applications?\$select=id,appId,displayName" --headers "Authorization=Bearer <GRAPH_TOKEN>"`
条件：已取得 Entra ID（原 Azure AD）只读/应用管理权限、核对租户内应用注册与 owner 关系时使用；`<GRAPH_TOKEN>` 通过受控实验室的 Graph API 取得。
作用：`az rest` 直接调用 Graph 端点，`\$select` 限制返回字段；需应用权限 `Application.Read.All`，权限不足时返回 `403 Authorization_RequestDenied`。
`az ad app credential list --id <APP_ID> --output table`
条件：确认目标应用注册是否已有证书或客户端密码、以及其过期时间时使用（只读）。
作用：列出 `keyId`、`displayName`、`endDateTime`；输出只含元数据不含密钥值，凭据值只在创建时返回一次，该命令不能找回既有密文。
`az ad sp list --display-name <APP_NAME> --query '[].{appId:appId,spId:id,perms:oauth2PermissionScopes}' --output json`
条件：核对服务主体对象 id 与已授予的委托/应用权限范围、定位可被追加凭据的应用时使用。
作用：`--query` 投影关键字段；应用所有者或具备 `Application.ReadWrite.All` 与 `AppRoleAssignment.ReadWrite.All` 的角色可向该应用追加凭据或高权限角色，继而以应用身份取得租户内令牌。

## Azure RBAC 与托管身份

`az role assignment list --assignee <SUBJECT_ID> --all --output table`
条件：核对指定用户/组/服务主体在租户或订阅级的角色分配、判断是否有 `Owner`/`User Access Administrator` 时使用。
作用：`--assignee` 接受对象 id（`--assignee-object-id` 更精确），`--all` 包含子作用域；非特权执行返回 `Insufficient privileges to complete the operation`，说明当前身份没有读该范围授权。
`az role definition list --name "User Access Administrator" --output table`
条件：确认自定义角色定义中包含 `Microsoft.Authorization/roleAssignments/write` 或 `*/write` 等可提权权限时使用。
作用：`--name` 过滤 RoleDefinitionName；`Actions` 与 `NotActions` 字段决定实际权限，`NotActions` 只减不补，需结合 `AssignableScopes`。
`curl -s -H "Metadata: true" "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fmanagement.azure.com%2F"`
条件：在 Azure 虚拟机/VMSS 内验证系统分配或用户分配的托管身份令牌能否取得时使用；仅限授权环境。
作用：`Metadata: true` 是必需请求头（防 SSRF），`resource` 为目标资源受众；返回 `access_token`、`client_id`、`expires_in`；未启用身份或 IMDS 不可达时返回 `400`/`BadRequest`。

## GCP：服务账号 actAs 与 IAM 策略修改

`gcloud config list --format='text(core.account,core.project)'`
条件：确认当前 gcloud 配置中的用户账号或激活的服务账号与实际项目时使用。
作用：输出 `account` 与 `project`；使用 `--impersonate-service-account=<SA_EMAIL>` 时 account 显示被代入的 SA，说明当前会话具备 `roles/iam.serviceAccountTokenCreator`。
`gcloud iam service-accounts get-iam-policy <SA_EMAIL> --format=json`
条件：核对谁被授予 `roles/iam.serviceAccountTokenCreator`、`roles/iam.serviceAccountUser`（actAs）时使用。
作用：输出绑定列表 `bindings[].role` 与 `members`；含 `allUsers` 或 `allAuthenticatedUsers` 对应极高风险，含当前主体即具备代入该 SA 的前置条件。
`gcloud projects get-iam-policy <PROJECT_ID> --flatten="bindings[].members" --filter="bindings.role:roles/iam.serviceAccountTokenCreator OR bindings.role:roles/iam.serviceAccountUser" --format="table(bindings.role,bindings.members)"`
条件：在项目级查找谁可代入服务账号、谁可创建令牌时使用。
作用：`--flatten` 展开成员，`--filter` 按 role 过滤，`--format` 输出表；还可加 `roles/iam.securityAdmin`、`roles/owner`、`roles/editor` 判断机构层是否可写 IAM 策略（`setIamPolicy` 由 `resourcemanager.projects.setIamPolicy` 控制）。
`gcloud iam service-accounts keys list --iam-account=<SA_EMAIL> --format="table(name.basename(),keyType,validAfterTime,validBeforeTime)"`
条件：核对 SA 是否已有长期用户托管密钥（keyType=USER_MANAGED）可离线使用、作为"管理员→应用凭据→租户/项目"路径端点时使用。
作用：只列出键 id 与有效期，不含私钥内容；`USER_MANAGED` 密钥长期有效，需要轮换或吊销；创建新密钥的命令 `gcloud iam service-accounts keys create` 会落盘私钥文件，属敏感操作，仅在授权测试项目执行。

## 预期输出与失败分支

- AWS `simulate-principal-policy` 返回 `implicitDeny` 只说明该动作在模拟上下文中未被允许，不能反推存在提权；`allowed` 仍需核对是否在指定范围内生效。
- `aws iam get-role` 在角色不存在时返回 `NoSuchEntity`，`rc=254`；信任策略无 `Principal` 字段生效于措辞不同版本时按 JSON 实际内容判断。
- `az` 命令在未登录时提示 `Please run 'az login' to setup account`，`rc=1`；无 Graph 权限时 `403`，不要据此判断应用不存在。
- `curl` 访问 IMDS `400`/`404` 可能是 `api-version` 或 `resource` 不匹配，也可能是未启用托管身份；`Metadata: true` 请求头缺失会直接返回 `400`。
- `gcloud projects get-iam-policy` 返回 `PERMISSION_DENIED` 表示当前主体无 `resourcemanager.projects.getIamPolicy`，无法据此判断项目没有宽授权。

## 判读要点

- 这四类云 IAM 提权均以「只读查询现有权限」为起点：AWS 优先 `simulate-principal-policy` + 角色策略核对，Entra 侧重应用注册的 owner 与追加凭据能力，Azure 侧重角色分配读写与托管身份，GCP 侧重 `actAs`/tokenCreator 与 IAM 策略修改能力。
- 所有模拟/只读查询都不写云资源；创建密钥、追加应用凭据、修改策略等动作在正式卡中只核对前置条件，实际执行须另有授权并在测试账号完成。
- 云托管 NL/GenAI 相关角色（如 `roles/aiplatform.user`、Bedrock/Azure OpenAI 数据面权限）常附带服务账号 actAs 或数据访问权限，需与 IAM 提权路径分开评估。

## 对应检测观测

- AWS CloudTrail：`GetCallerIdentity`、`SimulatePrincipalPolicy`、`ListAttachedRolePolicies`、`GetRole`、`GetFederationToken`、`CreatePolicyVersion`、`UpdateAssumeRolePolicy`、`PassRole` 等事件与来源 IP/User-Agent；GuardDuty 对 `GetFederationToken` 与异常模拟有发现。
- Microsoft Entra 审核日志与应用注册 `AddKey`/`AddPassword`、服务主体角色分配变更；Azure Activity Log 的 `Microsoft.Authorization/roleAssignments/write`；GCP Cloud Audit Logs 的 `SetIamPolicy`、`GenerateAccessToken`、`SignBlob`。
- 对应检测映射：[AWS 权限求值](../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)、[云身份与 OAuth 滥用](../../../../云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 云侧枚举与命令卡见 [AWS IAM 枚举](../../../../云与容器/云SaaS红队/命令卡/AWS IAM枚举.md)、[Azure 资源与权限枚举](../../../../云与容器/云SaaS红队/命令卡/Azure资源与权限枚举.md)、[GCP 访问令牌与配置检查](../../../../云与容器/云SaaS红队/命令卡/GCP访问令牌与配置检查.md)。

## 相关

- 云侧已有命令卡：[AWS IAM 枚举](../../../../云与容器/云SaaS红队/命令卡/AWS IAM枚举.md)、[Azure 托管身份登录](../../../../云与容器/云SaaS红队/命令卡/Azure托管身份登录.md)、[GCP 元数据服务访问](../../../../云与容器/云SaaS红队/命令卡/GCP元数据服务访问.md)
- 容器提权：[K8s提权.md](K8s提权.md)、容器逃逸检测映射：[容器逃逸/检测映射.md](../../../../云与容器/容器与云原生/容器逃逸/检测映射.md)
- 机制正文：[云SaaS 红队](../../../../云与容器/云SaaS红队/README.md)、[云身份与资源权限](../../../../云与容器/容器与云原生/云身份与资源权限/README.md)、[云身份与 OAuth 滥用](../../../../云与容器/容器与云原生/云身份与OAuth滥用/README.md)
- 检测材料：[云身份与 OAuth 滥用检测映射](../../../../云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)、[AWS 权限求值检测映射](../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)
- 目录索引：[提权命令卡/README.md](README.md)、[命令卡/README.md](../README.md)

## 来源与许可

库内出自，项目补写（MIT）；命令格式依据 AWS CLI 2.36.17、Azure CLI 2.9x、Google Cloud CLI 的官方帮助与本地模拟端点实测，Entra Graph 调用参考 Microsoft Graph 文档；云上实际调用仅在本地模拟端点完成，未访问真实云账号。
