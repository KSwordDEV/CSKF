# Azure 与 GCP 权限与日志配置

适用系统与版本：Microsoft Azure（Azure CLI `az` 2.45–2.67+；Entra ID/Microsoft Graph 可选）与 Google Cloud（Google Cloud CLI `gcloud` 400–510+；Cloud Audit Logs、Cloud Logging、Resource Manager/IAM）；辅助工具 `jq` 1.6+ ｜ 权限与前提：Azure 需至少订阅/管理组/资源组的只读角色（如 Reader + 读取诊断设置/活动日志的权限），Entra 相关需目录只读权限；GCP 需 `roles/viewer` 或自定义只读 + `logging.sinks.get`/`logging.logs.list`/`orgpolicy.policy.get` 等；跨租户/多项目需切换上下文；只读检查，不创建/修改角色分配、诊断设置、日志接收器（Sink）、组织政策或 IAM 策略 ｜ 完整命令：见下节，覆盖 Azure 角色分配/活动日志/诊断设置/策略与 GCP IAM 绑定/组织政策/日志 Sink 与审计日志查询 ｜ 预期输出或字段样例：`az role assignment list`、`az monitor activity-log list`、`az monitor diagnostic-settings subscription list`、`az policy assignment list`、`gcloud projects get-iam-policy --flatten`、`gcloud logging sinks list`、`gcloud logging read` 的 `protoPayload.methodName`/`authenticationInfo.principalEmail` ｜ 失败或空结果判据：`az` 报 `Please run az login`/`AADSTS...` 表示未登录或令牌过期；`AuthorizationFailed`/`Insufficient privileges` 表示 RBAC 不足；`SubscriptionNotFound`/`does not have authorization` 为订阅上下文错误；`gcloud` 报 `ERROR: (gcloud...) You do not currently have an active account`/`PERMISSION_DENIED` 为未登录或 IAM 不足；`FAILED_PRECONDITION: ... API has not been used/enabled` 为 API 未启用；空列表需确认作用域（订阅/管理组/项目/组织）与资源是否存在 ｜ 对应事件与日志字段：Azure Activity Log 字段（`time`、`operationName`、`category`、`resourceId`、`caller`、`correlationId`、`resultType`、`properties`）、Entra ID 审核/登录日志（`activityDisplayName`、`userPrincipalName`、`ipAddress`、`status.errorCode`）、Azure Diagnostic Settings 字段（`logs[].category`、`logs[].enabled`、`retentionPolicy.days`、`workspaceId`、`storageAccountId`、`eventHubAuthorizationRuleId`）；GCP Audit Log（`protoPayload.serviceName`、`methodName`、`authenticationInfo.principalEmail`、`requestMetadata.callerIp`、`status.code`、`resource.type`、`logName`=`cloudaudit.googleapis.com/activity`/`data_access`/`system_event`）、Logging Sink（`name`、`destination`、`filter`、`includeChildren`、`exclusions`） ｜ 来源与许可：Microsoft Learn（Azure RBAC、Activity Log、Diagnostic settings、Azure Policy、Microsoft Graph）、Google Cloud 文档（IAM、Cloud Audit Logs、Logging routing/sinks、Organization Policy）；库内自写 MIT；取得 2026-12-24；仅用于授权云环境只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- Azure CLI `az` 2.x 中部分监控命令存在新旧命令并存（如 `az monitor diagnostic-settings`、`az monitor activity-log`），不同版本对 `--subscription`、`--management-group` 与 REST 回退支持不同；Entra/Entra ID（原 Azure AD）部分设置没有稳定的 `az` 子命令，需经 `az rest` 调用 Microsoft Graph/ARM API，卡内标注「写卡时核对」与 `api-version`。
- GCP `gcloud` 组件（`gcloud alpha`/`beta` 部分能力）随版本变化；组织政策 org-policies 工具在 `gcloud` 中为 `gcloud org-policies`（部分为 beta/alpha），若命令不存在改用 `gcloud resource-manager`/API 查询。
- 多云/多租户：Azure 使用 `az account set --subscription <SUBSCRIPTION_ID>` 或 `--subscription` 参数；GCP 使用 `gcloud config set project <PROJECT_ID>` 或 `--project <PROJECT_ID>`，组织级查询需 `<ORG_ID>` 与相应组织角色。
- 云侧日志的完整字段由各云 API/控制台文档定义；本卡只读核对配置与检索样例，不执行日志导出或修改。

## 权限与前提

- Azure 只读需求示例：`Microsoft.Authorization/roleAssignments/read`、`Microsoft.Insights/diagnosticSettings/read`（诊断设置）、`Microsoft.Insights/eventtypes/values/read`（活动日志）、`Microsoft.Authorization/policyAssignments/read`、`Microsoft.Authorization/policyStates/read`；管理组/根作用域需相应层级授权；Entra 目录审计/登录日志需 `AuditLog.Read.All`/`Directory.Read.All` 等只读权限。
- GCP 只读需求示例：`resourcemanager.projects.getIamPolicy`（或 `roles/viewer` 的 `getIamPolicy`）、`logging.sinks.list`/`get`、`logging.logs.list`、`logging.logEntries.list`（读审计日志；`logViewer` 或 `privateLogViewer` 视日志桶）、`iam.serviceAccounts.list`、`orgpolicy.policy.get`、`resourcemanager.organizations.get`。
- 只读边界：不调用 `az role assignment create/delete`、`az monitor diagnostic-settings create/delete`、`az policy assignment create`、`gcloud projects add-iam-policy-binding/remove-iam-policy-binding`、`gcloud logging sinks create/update/delete`、`gcloud org-policies set-policy` 等写操作；不创建服务账号密钥（`gcloud iam service-accounts keys create`）；不下载秘密。
- 占位符 `<SUBSCRIPTION_ID>`、`<TENANT_ID>`、`<MG_ID>`、`<OBJECT_ID>`、`<RESOURCE_ID>`、`<PRINCIPAL>`、`<ROLE_NAME>`、`<START_ISO>`、`<PROJECT_ID>`、`<ORG_ID>`、`<SINK_NAME>`、`<SA_EMAIL>`、`<USER_EMAIL>`、`<FOLDER_ID>` 按现场替换；不写真实租户 ID、订阅 ID、邮箱、服务账号、密钥。

## 完整命令

```bash
# ================= A. Azure（az CLI，只读） =================
# 1) 登录身份与作用域：当前订阅、租户、账号；订阅/管理组列表
az account show --query '{name:name,id:id,tenantId:tenantId,user:user.name,state:state}' -o json
az account list --query '[].[name,id,tenantId,state,isDefault]' -o table
az account management-group list -o table 2>/dev/null || echo "management-group list unavailable or no permission"

# 2) 角色分配：订阅/资源组/资源范围的角色、经典管理员、高危角色（Owner/Contributor/User Access Administrator）持有者
az role assignment list --all --include-inherited --query '[].[scope,roleDefinitionName,principalName,principalType]' -o table
# 指定主体与指定角色（按显示名过滤）
az role assignment list --assignee <OBJECT_ID> --all -o table
az role assignment list --role "Owner" --all --query '[].[scope,principalName,principalType]' -o table
az role assignment list --role "User Access Administrator" --all --query '[].[scope,principalName,principalType]' -o table
az role assignment list --include-classic-administrators --all -o table 2>/dev/null
# 自定义角色定义（核对是否有 * 权限或可写 roleAssignments）
az role definition list --custom-role-only true --query '[].[roleName,name,assignableScopes]' -o table 2>/dev/null
az role definition list --custom-role-only true -o json 2>/dev/null | jq -r '.[] | select((.permissions[].actions // []) | any(. == "*")) | "\(.roleName)\t\(.name)"' | head -20

# 3) 活动日志与诊断设置：最近活动日志、订阅级诊断设置（导出到 Log Analytics/Storage/Event Hub）、资源级诊断
az monitor activity-log list --start-time <START_ISO> --offset 1d --query '[].[eventTimestamp,caller,operationName.localizedValue,status.value,resourceId]' -o table 2>/dev/null
az monitor activity-log list --start-time <START_ISO> --offset 1d --query "[?contains(operationName.value,'roleAssignments') || contains(operationName.value,'diagnosticSettings') || contains(operationName.value,'policyAssignments')] | [].[eventTimestamp,caller,operationName.value,status.value,resourceId]" -o table 2>/dev/null
az monitor diagnostic-settings subscription list --subscription <SUBSCRIPTION_ID> -o json
az monitor diagnostic-settings subscription list --subscription <SUBSCRIPTION_ID> --query 'value[].[name,properties.workspaceId,properties.storageAccountId,properties.eventHubAuthorizationRuleId,properties.logs[]?.[category,enabled],properties.logs[]?.[categoryGroup,enabled]]' -o json 2>/dev/null
# 资源级诊断设置（对某资源 ID）
az monitor diagnostic-settings list --resource <RESOURCE_ID> -o json 2>/dev/null
# 活动日志告警与旧式日志配置文件（如仍存在）
az monitor activity-log alert list --query '[].[name,enabled,scopes]' -o table 2>/dev/null
az monitor log-profiles list -o table 2>/dev/null || echo "log-profiles unavailable"
# 通过 ARM REST 查看订阅诊断设置原始字段（api-version 写卡时按当前文档核对）
az rest --method get --url "https://management.azure.com/subscriptions/<SUBSCRIPTION_ID>/providers/microsoft.insights/diagnosticSettings?api-version=2021-05-01-preview" -o json 2>/dev/null | head -80

# 4) Entra ID 诊断/审核入口（需目录只读权限；部分接口走 Microsoft Graph，命令与 api-version 写卡时核对）
az rest --method get --url "https://graph.microsoft.com/v1.0/auditLogs/signIns?\$top=20" -o json 2>/dev/null | jq -r '.value[]? | [.createdDateTime,.userPrincipalName,.appDisplayName,.ipAddress,.status.errorCode,.conditionalAccessStatus,.riskLevelDuringSignIn] | @tsv' | head -20
az rest --method get --url "https://graph.microsoft.com/v1.0/auditLogs/directoryAudits?\$top=20" -o json 2>/dev/null | jq -r '.value[]? | [.activityDateTime,.activityDisplayName,.initiatedBy.user.userPrincipalName,.result,.targetResources[0].displayName] | @tsv' | head -20
az rest --method get --url "https://graph.microsoft.com/v1.0/policies/identitySecurityDefaultsEnforcementPolicy" -o json 2>/dev/null | jq '.{isEnabled:.isEnabled}'

# 5) Azure Policy 与合规摘要：策略分配、合规状态汇总（只读）
az policy assignment list --query '[].[name,displayName,policyDefinitionId,scope,enforcementMode]' -o table 2>/dev/null
az policy state summarize --subscription <SUBSCRIPTION_ID> -o json 2>/dev/null | jq '{compliance:.results.compliance, policyDetails:.results.policyDetails}' 2>/dev/null | head -40
az resource list --query '[].{name:name,type:type,location:location}' -o table 2>/dev/null | head -20

# ================= B. GCP（gcloud CLI，只读） =================
# 1) 身份、项目与组织
gcloud auth list
gcloud config list
gcloud projects list --format='table(projectId,name,projectNumber)'
gcloud organizations list --format='table(name,displayName)' 2>/dev/null
gcloud projects describe <PROJECT_ID> --format='value(projectNumber,parent)'

# 2) IAM 策略：项目级/组织级/文件夹级绑定；展开为 role + member 便于检索
gcloud projects get-iam-policy <PROJECT_ID> --format=json --flatten="bindings[].members" --format='table(bindings.role:sort=1,bindings.members:sort=1)' 2>/dev/null
gcloud projects get-iam-policy <PROJECT_ID> --format=json 2>/dev/null | jq -r '.bindings[] | .role as $r | .members[] | "\($r)\t\(.)"' | sort | head -80
# 基础角色与高危角色（owner/editor/admin）持有者
gcloud projects get-iam-policy <PROJECT_ID> --flatten="bindings[].members" --filter="bindings.role:roles/owner OR bindings.role:roles/editor" --format="table(bindings.role,bindings.members)" 2>/dev/null
gcloud projects get-iam-policy <PROJECT_ID> --flatten="bindings[].members" --filter="bindings.members:<USER_EMAIL>" --format="value(bindings.role)" 2>/dev/null
# 某成员的访问检查（不修改策略）
gcloud projects get-iam-policy <PROJECT_ID> --flatten="bindings[].members" --format='csv(bindings.role,bindings.members)' 2>/dev/null | grep -i '<USER_EMAIL>' | head -20
# 条件绑定（IAM Conditions）单独查看
gcloud projects get-iam-policy <PROJECT_ID> --format=json 2>/dev/null | jq -r '.bindings[] | select(.condition != null) | [.role, (.members|join(",")), .condition.title, .condition.expression] | @tsv' | head -40
# 审计配置/Data Access 日志启用情况（auditConfigs 随 IAM 策略一起返回）
gcloud projects get-iam-policy <PROJECT_ID> --format=json 2>/dev/null | jq '.auditConfigs // []' | head -80

# 3) 服务账号与密钥：账号清单、密钥年龄、组织策略是否限制密钥创建
gcloud iam service-accounts list --project <PROJECT_ID> --format='table(email,disabled,displayName)' 2>/dev/null
gcloud iam service-accounts keys list --iam-account <SA_EMAIL> --project <PROJECT_ID> --format='table(name,keyType,validAfterTime,validBeforeTime)' 2>/dev/null
# 列出项目内服务账号的 user-managed 密钥（逐个 SA 查询；注意 API 配额）
for sa in $(gcloud iam service-accounts list --project <PROJECT_ID> --format='value(email)' 2>/dev/null); do
  echo "== $sa"; gcloud iam service-accounts keys list --iam-account "$sa" --project <PROJECT_ID> --managed-by=user --format='table(name,validAfterTime,validBeforeTime)' 2>/dev/null
done | head -60

# 4) 组织政策：限制服务账号密钥、禁止外部成员/公共访问等的配置状态（需组织/文件夹/项目相应权限）
gcloud org-policies list --organization <ORG_ID> --format='table(name,constraint,listPolicy,booleanPolicy,etag)' 2>/dev/null
gcloud org-policies list --project <PROJECT_ID> --format='table(name,constraint,listPolicy,booleanPolicy)' 2>/dev/null
gcloud org-policies describe constraints/iam.disableServiceAccountKeyCreation --project <PROJECT_ID> 2>/dev/null
gcloud org-policies describe constraints/storage.publicAccessPrevention --project <PROJECT_ID> 2>/dev/null
gcloud org-policies describe constraints/iam.allowedPolicyMemberDomains --project <PROJECT_ID> 2>/dev/null
gcloud org-policies describe constraints/compute.requireShieldedVm --project <PROJECT_ID> 2>/dev/null

# 5) 日志路由与审计日志查询：Sink 配置、日志桶/保留、Admin Activity/Data Access 查询
gcloud logging sinks list --project <PROJECT_ID> --format='table(name,destination,filter,includeChildren.disabled)' 2>/dev/null
gcloud logging sinks describe <SINK_NAME> --project <PROJECT_ID> 2>/dev/null
gcloud logging logs list --project <PROJECT_ID> --limit=30 2>/dev/null | head -30
gcloud logging buckets list --project <PROJECT_ID> --location=global 2>/dev/null | head -40
# 最近 Admin Activity 审计日志（写操作/管理操作，默认启用；按需调整 freshness/limit）
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Factivity"' --project <PROJECT_ID> --freshness=1d --limit=20 --format=json 2>/dev/null | jq -r '.[] | [.timestamp, .protoPayload.serviceName, .protoPayload.methodName, .protoPayload.authenticationInfo.principalEmail, (.protoPayload.status.code // 0), .resource.type] | @tsv' | head -20
# 关注 IAM/策略/审计配置变更与日志 Sink 变更
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Factivity" AND (protoPayload.methodName:"SetIamPolicy" OR protoPayload.methodName:"SetOrgPolicy" OR protoPayload.methodName:"DeleteSink" OR protoPayload.methodName:"UpdateSink")' --project <PROJECT_ID> --freshness=7d --limit=20 --format=json 2>/dev/null | jq -r '.[] | [.timestamp, .protoPayload.methodName, .protoPayload.authenticationInfo.principalEmail, .protoPayload.requestMetadata.callerIp, (.protoPayload.status.code // 0)] | @tsv' | head -20
# Data Access 审计日志（需在 IAM auditConfigs 中启用对应服务后才存在；空结果需先核对 auditConfigs）
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Fdata_access"' --project <PROJECT_ID> --freshness=1d --limit=10 --format=json 2>/dev/null | jq -r '.[] | [.timestamp, .protoPayload.serviceName, .protoPayload.methodName, .protoPayload.authenticationInfo.principalEmail] | @tsv' | head -10
```

## 预期输出或字段样例

- Azure：
  - `az account show` 输出形如 `{"name":"<SUBSCRIPTION_NAME>","id":"<SUBSCRIPTION_ID>","tenantId":"<TENANT_ID>","user":"<USER_EMAIL>","state":"Enabled"}`；默认订阅与目标不一致时所有查询结果都会偏移。
  - `az role assignment list --all --include-inherited` 行形如 `<SUBSCRIPTION_SCOPE>\tOwner\t<PRINCIPAL_UPN>\tUser`、`<RESOURCE_GROUP_SCOPE>\tContributor\t<SP_NAME>\tServicePrincipal`；重点关心根/管理组/订阅范围的 `Owner`、`User Access Administrator`（可提权）以及 `Contributor` 对日志/策略资源的写权限。
  - 自定义角色 JSON 中 `permissions[].actions` 含 `"*"` 或 `Microsoft.Authorization/roleAssignments/write` 需要核对 `assignableScopes` 与绑定主体。
  - `az monitor diagnostic-settings subscription list` 输出 `{"value":[{"name":"<DIAG_NAME>","properties":{"workspaceId":"<LAW_RESOURCE_ID>","storageAccountId":"<STORAGE_ID>","eventHubAuthorizationRuleId":"...","logs":[{"category":"Administrative","enabled":true,"retentionPolicy":{"days":0,"enabled":false}}]}}]}`；若 `value` 为空或 `logs[].enabled` 为 false，表示订阅活动日志未导出到目标（旧式保留策略 `days: 0` 配合 `enabled: false` 表示依赖目标侧保留）。
  - `az monitor activity-log list` 输出 `eventTimestamp caller operationName.localizedValue status.value resourceId`，关键操作名形如 `Microsoft.Authorization/roleAssignments/write`、`Microsoft.Insights/diagnosticSettings/write`；`status.value` 为 `Succeeded`/`Failed`/`Started`。
  - 活动日志事件样例（合成）：`{"time":"2026-01-05T00:00:00.0000000Z","resourceId":"/subscriptions/<SUBSCRIPTION_ID>/providers/Microsoft.Authorization/roleAssignments/<ID>","operationName":{"localizedValue":"Create role assignment","value":"Microsoft.Authorization/roleAssignments/write"},"category":"Administrative","resultType":"Success","caller":"<USER_EMAIL>","correlationId":"<CORRELATION_ID>","properties":{"requestbody":"..."}}`。
  - Entra 登录/审核日志通过 Graph 返回的字段样例：`createdDateTime`、`userPrincipalName`、`appDisplayName`、`ipAddress`、`status.errorCode`（0 成功）、`conditionalAccessStatus`、`riskLevelDuringSignIn`；`directoryAudits` 行含 `activityDisplayName`（如 `Add member to role`、`Update conditional access policy`）、`initiatedBy.user.userPrincipalName`、`targetResources`。
  - `az policy assignment list` 输出 `name displayName policyDefinitionId scope enforcementMode`；`az policy state summarize` 输出合规/不合规数量摘要（字段随版本，以实际 JSON 为准）。
- GCP：
  - `gcloud projects get-iam-policy` 展开输出形如 `roles/owner\tuser:<USER_EMAIL>`、`roles/editor\tserviceAccount:<SA_EMAIL>`、`roles/iam.serviceAccountUser\tgroup:<GROUP_EMAIL>`；条件绑定输出含 `condition.title`/`condition.expression`（如 `request.time < timestamp("2026-12-31T00:00:00Z")`、`resource.name.startsWith("projects/_/buckets/<BUCKET>")`）。
  - `auditConfigs` 输出形如 `[{"service":"allServices","auditLogConfigs":[{"logType":"ADMIN_READ"},{"logType":"DATA_WRITE"}]},{"service":"storage.googleapis.com","auditLogConfigs":[{"logType":"DATA_READ"},{"logType":"DATA_WRITE"}]}]`；`DATA_READ`/`DATA_WRITE` 缺失表示 Data Access 日志未启用（空查询结果不是“无操作”）。
  - 服务账号密钥输出 `name keyType validAfterTime validBeforeTime`，`keyType` 为 `USER_MANAGED` 且 `validAfterTime` 较久需轮换；`SYSTEM_MANAGED` 由 Google 管理不计入用户密钥。
  - `gcloud org-policies describe constraints/iam.disableServiceAccountKeyCreation` 输出 `booleanPolicy: enforce: true/false` 或 `listPolicy`；未设置时返回默认行为（约束默认值随约束不同，以文档与 `describe` 输出为准）。
  - `gcloud logging sinks describe <SINK_NAME>` 输出 `name`、`destination`（如 `storage.googleapis.com/<BUCKET_NAME>`、`bigquery.googleapis.com/projects/<PROJECT_ID>/datasets/<DATASET>`、`pubsub.googleapis.com/projects/<PROJECT_ID>/topics/<TOPIC>`、`logging.googleapis.com/projects/<DEST_PROJECT>`）、`filter`、`includeChildren`、`exclusions`、`writerIdentity`；`filter` 为空表示路由全部日志，需确认是否符合成本/范围预期；`exclusions` 可能排除关键日志。
  - Admin Activity 查询输出字段 `timestamp`、`serviceName`、`methodName`（如 `SetIamPolicy`、`google.iam.admin.v1.CreateServiceAccountKey`、`storage.buckets.update`）、`principalEmail`、`callerIp`、`status.code`、`resource.type`；典型行形如 `2026-01-05T00:00:00Z\tsetIamPolicy` 等（`serviceName` 常为 `cloudresourcemanager.googleapis.com`）。
  - GCP 审计日志条目样例（合成）：`{"insertId":"<INSERT_ID>","logName":"projects/<PROJECT_ID>/logs/cloudaudit.googleapis.com%2Factivity","timestamp":"2026-01-05T00:00:00.000Z","severity":"NOTICE","resource":{"type":"project","labels":{"project_id":"<PROJECT_ID>"}},"protoPayload":{"@type":"type.googleapis.com/google.cloud.audit.AuditLog","serviceName":"cloudresourcemanager.googleapis.com","methodName":"SetIamPolicy","authenticationInfo":{"principalEmail":"<USER_EMAIL>"},"requestMetadata":{"callerIp":"192.0.2.10"},"status":{},"resourceName":"projects/<PROJECT_ID>"}}`。
- 典型异常：
  - Azure：订阅/管理组范围 `Owner` 分配过多或存在外部/公共主体；自定义角色允许 `*` 或角色分配写权限；订阅活动日志诊断设置缺失/未启用 `Administrative`/`Security`/`Policy` 类别或未导出到受控存储；`Security`/`Alert` 类别未采集；Entra 安全默认值（Security Defaults）与条件访问均未启用；策略分配 `enforcementMode: DoNotEnforce` 过多或关键基线策略未分配；活动日志中近期出现角色分配、诊断设置删除、策略分配变更。
  - GCP：项目/组织 IAM 中存在 `user:` 外部域成员或 `allUsers`/`allAuthenticatedUsers`；`roles/owner`/`roles/editor` 广泛绑定给用户或默认服务账号；服务账号具备 `roles/iam.serviceAccountTokenCreator`/`roles/iam.serviceAccountUser` 链式提权组合；存在长期 user-managed 密钥且组织政策未禁止密钥创建；Data Access 审计日志未启用；Logging Sink 缺失或关键高价值日志（如 IAM/审计配置）被 exclusion 排除；Sink 的 `writerIdentity` 对目标桶/数据集权限缺失导致日志投递失败（需目标侧检查）；组织政策未限制公共访问/外部成员。
  - 跨云共性：默认只读角色（Azure Reader/GCP Viewer）不包含读取 IAM 权限明细或审计日志，若命令 `AccessDenied`/`PERMISSION_DENIED` 说明审计可见性本身不足；仅看当前配置不能证明历史上未被篡改，需要结合日志保留、对象锁定/不可变存储与导出目标。

## 失败或空结果判据

- Azure `Please run az login to setup account` / `AADSTS700082`（刷新令牌过期）/ `No subscription found in the current Azure CLI context`：未登录、令牌过期或云配置缺订阅；先 `az login`（按授权流程）与 `az account list` 确认上下文。
- Azure `(AuthorizationFailed) The client ... does not have authorization to perform action ...`、`Insufficient privileges to complete the operation`：当前主体缺少 RBAC 或 Entra 目录权限；记录所需 `action`，申请只读权限，不使用高权限账号绕过。
- Azure `SubscriptionNotFound` / `ResourceNotFound`：订阅 ID/资源 ID 错误、订阅已禁用或不在当前租户；用 `az account list`、`az resource list` 核对。
- Azure `az rest` 返回 `Forbidden`/`Authorization_RequestDenied`/`Authentication_Required`：Graph 权限不足或未同意；Entra 审计日志需要目录只读权限与相应许可；不要自行创建应用注册或授予权限。
- Azure `diagnostic-settings subscription list` 返回空 `value`：订阅未配置诊断设置，可能由管理组/租户级策略或旧式 Log Profile 覆盖；继续查 `az monitor log-profiles list`、策略分配与 `az rest`；空结果不自动等于完全没有日志（Activity Log 默认保留 90 天且可在门户查询，但未导出无法长期保留/外部分析）。
- Azure `az policy state summarize` 字段与预期不符或空：策略合规摘要按订阅/资源组范围与策略类型返回，字段随 `az` 版本变化；先 `az policy state summarize -o json` 看实际结构，权限不足时返回 `AuthorizationFailed`。
- GCP `You do not currently have an active account selected` / `gcloud auth list` 显示无 ACTIVE：未登录；`Reauthentication failed`/`invalid_grant` 需重新认证（按授权流程）。
- GCP `PERMISSION_DENIED: The caller does not have permission`（如 `getIamPolicy`、`logging.sinks.list`）：缺少项目/组织级只读角色或 API 未授权；`roles/viewer` 不含读取 IAM policy 的权限（需 `roles/iam.securityReviewer` 或自定义只读），记录并申请。
- GCP `FAILED_PRECONDITION: ... API has not been used in project ... before or it is disabled`：对应 API（如 `cloudresourcemanager.googleapis.com`、`logging.googleapis.com`）未启用；该环境可能未使用该能力或需先由管理员启用，不自行启用 API（会产生变更与费用）。
- GCP `org-policies` 命令报未知命令或需 `alpha`/`beta`：`gcloud` 版本/组件差异；使用 `gcloud beta org-policies` 或将查询改为 Cloud Resource Manager API（`az` 无对应）并标注写卡时核对。
- GCP `gcloud logging read` 返回空列表：可能是日志窗（`--freshness`）内无匹配、过滤语法/日志名错误（Admin Activity 日志名需 URL 编码为 `%2Factivity`）、Data Access 未启用或当前账号缺少 `logging.logEntries.list`；先查 `gcloud logging logs list` 与 `auditConfigs` 再判断。
- GCP `gcloud logging sinks list` 空：项目无自定义 Sink（日志仍在默认 `_Default` 桶内，保留期默认 30 天，取决于组织/桶配置）；不能据此认为未启用审计日志（Admin Activity 默认开启）。
- GCP `service-accounts keys list` 报 `PERMISSION_DENIED` 或 API 未启用：需 `iam.serviceAccountKeys.list` 权限并启用 IAM API；不代表无密钥。密钥轮换/禁用属于变更操作，本卡不执行。
- 两者均存在日志延迟（通常数分钟）与访问日志权限分离；配置检查与日志检索应记录执行时间、作用域（订阅/管理组/项目/组织）和所用账号，避免将局部结果当成全局结论。

## 对应事件与日志字段

- Azure Activity Log（订阅级控制面日志，默认保留 90 天，跨订阅/管理组需逐作用域查询）：
  - 字段：`time`（UTC）、`eventTimestamp`、`operationName.value`/`localizedValue`、`category`（`Administrative`、`Security`、`Policy`、`Alert`、`ServiceHealth`、`ResourceHealth`、`Recommendation`、`Autoscale`）、`resultType`/`status.value`（`Success`/`Failure`/`Started`）、`caller`、`correlationId`、`resourceId`、`subscriptionId`、`tenantId`、`level`、`properties`（含 `requestbody`/`responseBody`、`statusCode`、`serviceRequestId`）、`identity`/`claims`。
  - 关注操作：`Microsoft.Authorization/roleAssignments/write|delete`、`Microsoft.Authorization/policyAssignments/write|delete`、`Microsoft.Insights/diagnosticSettings/write|delete`、`Microsoft.Insights/logprofiles/write|delete`、`Microsoft.Security/*`、`Microsoft.KeyVault/vaults/secrets/*`（若订阅记录）、`Microsoft.Compute/virtualMachines/runCommand/action`。
  - 活动日志告警：`az monitor activity-log alert` 资源本身是告警规则，用于把指定 `operationName`/`category`/`resourceId` 条件的事件发送到 Action Group（邮件/Webhook/Function）。
- Entra ID（Azure AD）日志（不属于 Activity Log，走 Microsoft Graph/门户/诊断设置）：
  - 登录日志（Sign-in logs）：`createdDateTime`、`userPrincipalName`、`appDisplayName`、`ipAddress`、`clientAppUsed`、`status.errorCode`、`failureReason`、`conditionalAccessStatus`、`appliedConditionalAccessPolicies`、`riskLevelDuringSignIn`、`location`、`deviceDetail`。
  - 目录审核日志（Directory audit logs）：`activityDateTime`、`activityDisplayName`（如 `Add member to role`、`Add service principal`、`Update conditional access policy`、`Reset password`）、`category`、`result`、`resultReason`、`initiatedBy.user.userPrincipalName`/`initiatedBy.app.displayName`、`targetResources[].displayName`/`id`/`type`、`loggedByService`。
  - 导出配置：Entra ID 诊断设置（`Microsoft.Aadiam/diagnosticSettings`，通过 Azure Monitor 诊断设置配置将 `SignInLogs`/`AuditLogs`/`NonInteractiveUserSignInLogs`/`ServicePrincipalSignInLogs` 等类别导出到 Log Analytics/Storage/Event Hub）；本卡提供入口查询方向，具体 `az` 支持情况写卡时核对。
- Azure 诊断设置（资源与订阅级）：
  - 字段：`name`、`properties.workspaceId`（Log Analytics 工作区资源 ID）、`properties.storageAccountId`、`properties.eventHubAuthorizationRuleId`、`properties.logs[]`（`category`/`categoryGroup`、`enabled`、`retentionPolicy.days`/`enabled`）、`properties.metrics[]`、`properties.marketplacePartnerId`。
  - 日志保留：Activity Log 默认 90 天；导出到 Storage 的保留由 `retentionPolicy.days`（0 表示不按诊断设置过期，取决于存储生命周期）；Log Analytics 保留由工作区保留策略决定；核对是否设置不可变/对象锁与访问控制。
- Azure Policy：`az policy assignment` 对象含 `policyDefinitionId`、`scope`、`parameters`、`enforcementMode`（`Default`/`DoNotEnforce`）、`identity`、`nonComplianceMessages`；合规评估结果可由 `az policy state list`/`summarize` 获取（只读）。
- GCP Cloud Audit Logs（三类，均随 `logName` 区分）：
  - Admin Activity（`logName: "cloudaudit.googleapis.com%2Factivity"`）：默认启用、不可禁用、保留 400 天（以 Google 当前文档为准）；记录管理/写操作，如 `SetIamPolicy`、`CreateServiceAccountKey`、`DeleteSink`、`SetOrgPolicy`、`storage.buckets.update`。
  - Data Access（`...%2Fdata_access`）：默认不启用，需在 IAM `auditConfigs` 显式配置 `ADMIN_READ`/`DATA_READ`/`DATA_WRITE`；记录读取/写入数据（如读取 Secret、对象、BigQuery 数据），未启用时无记录且可能产生额外日志费用。
  - System Event（`...%2Fsystem_event`）：Google 系统生成，不由用户操作触发（如维护/访问透明度事件）。
  - 字段：`insertId`、`logName`、`timestamp`、`receiveTimestamp`、`severity`、`resource.type`/`resource.labels`、`protoPayload.@type`（`type.googleapis.com/google.cloud.audit.AuditLog`）、`protoPayload.serviceName`、`protoPayload.methodName`、`protoPayload.authenticationInfo.principalEmail`、`protoPayload.requestMetadata.callerIp`/`callerSuppliedUserAgent`、`protoPayload.authorizationInfo[]`（`resource`、`permission`、`granted`、`resourceAttributes`）、`protoPayload.status.code`/`message`、`protoPayload.request`/`response`（随方法）、`protoPayload.resourceName`。
  - 日志路由（Logging Sinks）：`name`、`destination`（Cloud Storage/BigQuery/Pub/Sub/Logging 项目）、`filter`、`includeChildren`（组织/文件夹 Sink 是否包含子级）、`exclusions[]`（`name`、`filter`）、`writerIdentity`（需对目标有写入权限，如存储桶 `roles/storage.objectCreator`/Pub/Sub Publisher）；目标侧本身需核对生命周期、保留与访问控制。
- GCP 服务账号密钥与 IAM 证据：
  - 审计日志中 `CreateServiceAccountKey`/`DeleteServiceAccountKey`（`iam.googleapis.com`）记录创建/删除用户密钥，`protoPayload.request.name` 指向服务账号、`authenticationInfo.principalEmail` 为操作者；结合 `keys list` 的 `validAfterTime` 与 `validBeforeTime` 判断密钥生命周期。
  - IAM 变更（`SetIamPolicy`，`cloudresourcemanager.googleapis.com`）含 `protoPayload.request.policy` 或 `requestMetadata`，可对比前后 IAM 策略（`gcloud logging read` 只读检索）；高权限提升关注 `roles/owner`、`roles/editor`、`roles/resourcemanager.projectIamAdmin`、`roles/iam.serviceAccountTokenCreator`、`roles/iam.serviceAccountUser`、`roles/iam.serviceAccountKeyAdmin`。
- 跨云日志与时间：两云日志默认 UTC 时间戳；Azure Activity Log 在门户/CLI 显示时区可能按本地时区换算，关联时间线统一用 UTC；事件到日志的延迟以 `eventTimestamp`/`receiveTimestamp` 对齐。云侧租户/组织级 Sink、导出与保留策略需分别核对，单项目/单订阅检查不代表整个组织。

## 来源与许可

- 依据：Microsoft Learn——Azure RBAC（https://learn.microsoft.com/azure/role-based-access-control/）、Azure Activity Log（https://learn.microsoft.com/azure/azure-monitor/platform/activity-log）、Azure Monitor diagnostic settings（https://learn.microsoft.com/azure/azure-monitor/essentials/diagnostic-settings）、Azure Policy（https://learn.microsoft.com/azure/governance/policy/）、Microsoft Graph 审核/登录 API（https://learn.microsoft.com/graph/api/resources/auditlogroot）、Azure CLI 参考（https://learn.microsoft.com/cli/azure/）；Google Cloud 文档——IAM（https://cloud.google.com/iam/docs/）、Cloud Audit Logs（https://cloud.google.com/logging/docs/audit/）、Logging routing and sinks（https://cloud.google.com/logging/docs/routing/overview）、Logging quotas/retention、Organization Policy（https://cloud.google.com/resource-manager/docs/organization-policy/overview）、`gcloud` 参考（https://cloud.google.com/sdk/gcloud/reference）。
- 版本：对照 Azure CLI 2.45–2.67+、GCP CLI 400–510+ 与上述云文档当前版本；Azure 诊断设置 API `api-version`、Graph API 路径与 Entra 诊断设置入口、GCP 组织政策命令是否为 `alpha`/`beta` 均标注「写卡时核对」，需在目标环境用 `--help` 与官方当前文档复核。取得时间：2026-12-24。
- 许可：本卡为库内自写，采用 MIT；Microsoft Learn 文档为 CC BY 4.0（以页面声明为准），Google Cloud 文档版权归 Google 所有（通常为 CC BY 4.0，以页面声明为准），仅作事实核对，未复制原文。第三方材料遵守原许可。
- 适用条件：仅用于本人管理或已取得书面授权的 Azure 订阅/租户与 GCP 项目/组织只读安全检查；租户 ID、订阅 ID、项目 ID、成员邮箱、服务账号与审计日志属敏感信息，按授权范围采集，不写入正式文档；不创建/修改/删除 RBAC、诊断设置、Sink、组织政策或服务账号密钥；任何配置变更需另行授权并准备回滚。

## 证据状态

文档核对。本卡未在真实 Azure/GCP 环境或模拟环境执行命令，未采集真实云 API 输出；所有命令、字段与判据依据 Azure CLI/GCP CLI 参考与官方文档整理，上线前需在目标 CLI 版本、作用域与权限配置上复核命令支持、字段与输出差异。
