# Azure 与 GCP 审计日志配置与查询

适用系统与版本：Microsoft Azure（Azure CLI `az` 2.45+、Microsoft Graph v1.0、Entra ID 审计/登录日志、Activity Log、Diagnostic Settings）与 Google Cloud（Google Cloud CLI `gcloud` 400+、Cloud Audit Logs、Cloud Logging Sinks/Buckets）；辅助工具 `jq` 1.6+ ｜ 权限与前提：Azure 需订阅/资源组只读与 `Microsoft.Insights/diagnosticSettings/read`、`Microsoft.Insights/eventtypes/values/read`；Entra 日志需 `AuditLog.Read.All` 等目录只读权限与相应许可证；GCP 需 `logging.sinks.list/get`、`logging.buckets.list/get`、`logging.logEntries.list`、`resourcemanager.projects.getIamPolicy`、`orgpolicy.policy.get` 等只读权限；只读检查，不创建/修改诊断设置、Sink、日志桶、IAM 或审计配置 ｜ 完整命令：见下节，覆盖 Azure Activity Log 查询/订阅级诊断设置、Entra 审计与登录日志/诊断导出、GCP 审计日志启用（auditConfigs）、Sink 与日志桶留存、审计日志查询 ｜ 预期输出或字段样例：Activity Log `operationName`/`caller`/`eventTimestamp`、诊断设置 `logs[].category`/`enabled`/`workspaceId`/`retentionPolicy`、Entra `activityDisplayName`/`activityDateTime`/`status.errorCode`、GCP `protoPayload.methodName`/`authenticationInfo.principalEmail`/`requestMetadata.callerIp`/`status.code`、bucket `retentionDays`/`locked` ｜ 失败或空结果判据：`az` 报 `Please run az login`/`AADSTS` 为未登录或令牌过期；`AuthorizationFailed`/`Insufficient privileges` 为 RBAC 或 Graph 权限不足；`SubscriptionNotFound` 为订阅上下文错误；`gcloud` 报 `You do not currently have an active account`/`PERMISSION_DENIED` 为未认证或 IAM 不足；空列表需核对作用域与日志默认保留窗口 ｜ 对应事件与日志字段：Azure Activity Log（`time`、`operationName`、`category`、`resourceId`、`caller`、`resultType`、`properties`）、Entra 审计/登录日志（`activityDisplayName`、`initiatedBy`、`targetResources`、`userPrincipalName`、`ipAddress`、`status.errorCode`、`conditionalAccessStatus`）、Azure Diagnostic Settings（`logs[].category`、`enabled`、`retentionPolicy.days`、`workspaceId`、`storageAccountId`、`eventHubAuthorizationRuleId`）、GCP Cloud Audit Log（`protoPayload.serviceName`、`methodName`、`authenticationInfo.principalEmail`、`requestMetadata.callerIp`、`status.code`、`resource.type`、`logName`）、Logging Sink（`destination`、`filter`、`includeChildren`、`exclusions`） ｜ 来源与许可：Microsoft Learn（Azure Monitor Activity Log、Diagnostic settings、Entra ID audit/sign-in logs、Microsoft Graph）、Google Cloud 文档（Cloud Audit Logs、Cloud Logging sinks/routing、Log buckets retention、IAM auditConfigs）；版本写卡时核对；取得 2026-12-24；库内自写 MIT；仅用于授权订阅/项目只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- Azure Activity Log 是平台控制面事件（创建/更新/删除资源、角色分配、策略等），平台保留期通常 90 天，超过需通过 Diagnostic Settings 导出到 Log Analytics、Storage Account 或 Event Hub；导出配置本身才决定长期留存与告警。
- Entra ID（原 Azure AD）审计日志与登录日志通过 Microsoft Graph `auditLogs/directoryAudits` 与 `auditLogs/signIns` 查询，也可经 Entra Diagnostic Settings 导出。登录日志查询与高级条件访问字段依赖许可证（P1/P2），命令返回的 `Authorization_RequestDenied`/`Authentication_Required` 需按权限/许可排查。
- GCP Cloud Audit Logs 分 Admin Activity、Data Access、System Event、Policy Denied 等类型：Admin Activity 与 System Event 始终开启；Data Access 默认关闭（部分服务例外），需在 IAM 的 `auditConfigs` 中配置。日志留存由 Cloud Logging log bucket 的 `retentionDays` 与 `locked` 决定（`_Default` 默认约 30 天、`_Required` 约 400 天且锁定，默认值以当前文档为准），可调整或自定义 bucket。
- 本卡只核对启用状态、导出/留存与只读查询，不修改诊断设置、Sink、bucket retention、IAM auditConfigs 或组织政策。命令字段在不同 `az`/`gcloud`/Graph API 版本有差异，标注「写卡时核对」处需按目标版本验证。

## 权限与前提

- Azure 只读权限：订阅/资源组 `Reader` 或等价 `Microsoft.Insights/diagnosticSettings/read`、`Microsoft.Insights/eventtypes/values/read`、`Microsoft.Authorization/*/read`；订阅级诊断设置需订阅范围读权限；管理组/多订阅需相应范围授权。Entra 需目录只读角色（如 Global Reader）与 `AuditLog.Read.All`/`Directory.Read.All`；登录日志需 `AuditLog.Read.All` 且通常需 Entra ID P1/P2。
- GCP 只读权限：`resourcemanager.projects.get`/`getIamPolicy`、`resourcemanager.organizations.getIamPolicy`、`logging.sinks.list`/`get`、`logging.buckets.list`/`get`、`logging.logEntries.list`、`logging.settings.get`（若查设置）、`storage.buckets.getIamPolicy`/`pubsub.topics.getIamPolicy`（核对 Sink 目标权限时可选）。
- 禁止写操作：`az monitor diagnostic-settings create/delete`、`az monitor activity-log alert create`、`az rest --method put/post/delete`、`gcloud logging sinks create/update/delete`、`gcloud logging buckets update`、`gcloud projects set-iam-policy/add-iam-policy-binding`、`gcloud org-policies set-policy`；不下载或输出日志敏感内容到公开位置。
- 占位符：`<SUBSCRIPTION_ID>`、`<RESOURCE_GROUP>`、`<RESOURCE_ID>`、`<TENANT_ID>`、`<CLIENT_ID>`、`<START_ISO>`、`<END_ISO>`、`<DIAG_NAME>`、`<PROJECT_ID>`、`<FOLDER_ID>`、`<ORG_ID>`、`<SINK_NAME>`、`<BUCKET_NAME>`、`<LOCATION>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 输出中的租户/订阅/项目 ID、UPN、邮箱、IP 与策略内容按授权范围保存，不写入正式文档。

## 完整命令

```bash
# ================= A. Azure：身份、Activity Log 与诊断设置 =================
az account show --query '{name:name,id:id,tenantId:tenantId,user:user.name,state:state}' -o json
az account list --query '[].[name,id,tenantId,state,isDefault]' -o table
# 近期 Activity Log（默认/平台保留窗口内；字段随类别不同）
az monitor activity-log list --subscription <SUBSCRIPTION_ID> --start-time <START_ISO> --offset 1d \
  --query '[].[eventTimestamp,category,operationName.localizedValue,caller,resourceId,status.value,correlationId]' -o table 2>/dev/null | head -60
az monitor activity-log list --subscription <SUBSCRIPTION_ID> --start-time <START_ISO> --max-events 100 \
  --query '[?category==`Administrative`] | [].[eventTimestamp,operationName.value,caller,resourceId,properties]' -o json 2>/dev/null | head -80
# 订阅级诊断设置：是否导出 Activity Log 类别、目标与类别启用状态
az monitor diagnostic-settings subscription list --subscription <SUBSCRIPTION_ID> -o json 2>/dev/null \
  | jq -r '.value[] | [.name, (.properties.logs // [] | map("\(.category):\(.enabled)") | join(",")), (.properties.workspaceId // "-"), (.properties.storageAccountId // "-"), (.properties.eventHubAuthorizationRuleId // "-")] | @tsv'
# 资源级诊断设置（抽查关键资源，如 Key Vault/Storage/NSG）
az monitor diagnostic-settings list --resource <RESOURCE_ID> -o json 2>/dev/null \
  | jq -r '.value[] | [.name, (.properties.logs // [] | map("\(.category):\(.enabled):\(.retentionPolicy.days // "default")") | join(",")), (.properties.workspaceId // "-"), (.properties.storageAccountId // "-")] | @tsv'
# Activity Log 导出类告警（只读核对配置）
az monitor activity-log alert list --subscription <SUBSCRIPTION_ID> --query '[].[name,enabled,condition.allOf,actions]' -o json 2>/dev/null | head -60

# 2) Entra 审计日志、登录日志与 Entra 诊断设置（只读）
# 注意：Graph 查询需 Bearer token/az rest 已登录；结果受许可证与时间窗限制
az rest --method get --url 'https://graph.microsoft.com/v1.0/auditLogs/directoryAudits?$top=20' \
  --query 'value[].[activityDateTime,activityDisplayName,category,result,(initiatedBy.user.userPrincipalName // initiatedBy.app.appId),targetResources[0].displayName]' -o table 2>/dev/null
az rest --method get --url 'https://graph.microsoft.com/v1.0/auditLogs/signIns?$top=20' \
  --query 'value[].[createdDateTime,userPrincipalName,appDisplayName,ipAddress,status.errorCode,conditionalAccessStatus,isInteractive]' -o table 2>/dev/null
# Entra 诊断设置（导出目录审计/登录/风险事件到目标；api-version 以租户可用版本为准，写卡时核对）
az rest --method get --url 'https://management.azure.com/providers/microsoft.aadiam/diagnosticSettings?api-version=2017-04-01' -o json 2>/dev/null \
  | jq -r '.value[] | [.name, (.properties.logs // [] | map("\(.category):\(.enabled)") | join(",")), (.properties.workspaceId // "-"), (.properties.storageAccountId // "-"), (.properties.eventHubAuthorizationRuleId // "-")] | @tsv'
# 可选：按 Graph 时间过滤的示例（URL 编码空格与冒号；bash 单引号原样传递 $filter）
# az rest --method get --url 'https://graph.microsoft.com/v1.0/auditLogs/signIns?$top=20&$filter=createdDateTime%20ge%202026-01-01T00:00:00Z'

# ================= B. GCP：审计配置、Sink、Bucket 与日志查询 =================
gcloud config list --format='text(core.account,core.project)' 2>/dev/null
gcloud projects describe <PROJECT_ID> --format=json 2>/dev/null | jq '{projectId,name,lifecycleState,parent}'
# 项目/文件夹/组织的 Data Access 审计配置（auditConfigs；Admin Activity 始终开启）
gcloud projects get-iam-policy <PROJECT_ID> --format=json 2>/dev/null \
  | jq '{auditConfigs: [.auditConfigs[]? | {service, configs: [.auditLogConfigs[]? | {logType, exemptedMembers}]}]}' | head -80
gcloud folders get-iam-policy <FOLDER_ID> --format=json 2>/dev/null \
  | jq '{auditConfigs: [.auditConfigs[]? | {service, configs: [.auditLogConfigs[]? | {logType, exemptedMembers}]}]}' | head -60
gcloud organizations get-iam-policy <ORG_ID> --format=json 2>/dev/null \
  | jq '{auditConfigs: [.auditConfigs[]? | {service, configs: [.auditLogConfigs[]? | {logType, exemptedMembers}]}]}' | head -60
# Logging Sink：目标、过滤、是否含子项目、排除项与状态
gcloud logging sinks list --project <PROJECT_ID> --format=json 2>/dev/null \
  | jq -r '.[] | [.name,.destination,(.filter//"-"),(.includeChildren|tostring),(.disabled|tostring),(.exclusions//[]|length)] | @tsv'
gcloud logging sinks describe <SINK_NAME> --project <PROJECT_ID> --format=json 2>/dev/null | head -60
# Log Bucket 留存与锁定（_Default/_Required/自定义；默认值随文档更新）
gcloud logging buckets list --project <PROJECT_ID> --location=global --format=json 2>/dev/null \
  | jq -r '.[] | [.name,.location,(.retentionDays|tostring),(.locked|tostring),(.lifecycleState//"-")] | @tsv'
gcloud logging buckets describe _Default --project <PROJECT_ID> --location=global --format=json 2>/dev/null \
  | jq '{name,location,retentionDays,locked,lifecycleState,cmekSettings,indexConfigs}'
gcloud logging buckets describe _Required --project <PROJECT_ID> --location=global --format=json 2>/dev/null \
  | jq '{name,location,retentionDays,locked,lifecycleState}'
# 审计日志只读查询：Admin Activity / Data Access / Policy Denied
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Factivity"' --project <PROJECT_ID> --freshness=24h --limit=20 \
  --format='value(timestamp,protoPayload.methodName,protoPayload.authenticationInfo.principalEmail,protoPayload.requestMetadata.callerIp,protoPayload.status.code,protoPayload.resourceName)' 2>/dev/null
gcloud logging read 'logName:"cloudaudit.googleapis.com%2Fdata_access" AND protoPayload.methodName:"Storage"' --project <PROJECT_ID> --freshness=24h --limit=20 \
  --format='value(timestamp,protoPayload.methodName,protoPayload.authenticationInfo.principalEmail,protoPayload.resourceName,protoPayload.status.code)' 2>/dev/null
gcloud logging read 'protoPayload.methodName="SetIamPolicy"' --project <PROJECT_ID> --freshness=7d --limit=20 \
  --format='value(timestamp,protoPayload.authenticationInfo.principalEmail,protoPayload.resourceName,protoPayload.status.code)' 2>/dev/null
# Sink 目标权限核对（只读；确认目标 bucket/topic 是否授予 writerIdentity）
gcloud logging sinks describe <SINK_NAME> --project <PROJECT_ID> --format='value(writerIdentity)' 2>/dev/null
gcloud storage buckets get-iam-policy gs://<BUCKET_NAME> --format=json 2>/dev/null | head -60
```

参数简述：`--start-time`/`--offset` 限定 Activity Log 查询窗口（平台保留范围内）；`--max-events` 限制返回条数；`jq` 表达式对数组字段做空值兜底；`gcloud logging read` 使用 Cloud Logging 过滤语法，`--freshness` 限定时间窗，`--limit` 防止大结果集；`%2F` 是日志名中的 `/` URL 编码。

## 预期输出或字段样例

- Azure Activity Log 行（合成）：`2026-01-05T00:00:00Z	Administrative	MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE	<USER_UPN>	/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/<RESOURCE_GROUP>/providers/Microsoft.Authorization/roleAssignments/<GUID>	Succeeded	<CORRELATION_ID>`。
- 订阅级诊断设置输出行（合成）：`activity-to-law	Administrative:true,Security:true,Policy:true,ServiceHealth:true,Alert:true	/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/<RESOURCE_GROUP>/providers/Microsoft.OperationalInsights/workspaces/<WORKSPACE>	-	-`；缺少 `Administrative` 或目标为空表示未导出长期留存；`logs[].retentionPolicy.days` 为 `0` 通常表示不按旧字段限制/由目标保留策略决定（写卡时核对）。
- Entra 审计事件样例：`2026-01-05T00:00:00Z	Add member to role	RoleManagement	    Success	<ADMIN_UPN>	<ROLE_NAME>`；登录日志样例：`2026-01-05T00:00:00Z	<USER_UPN>	Office 365	203.0.113.20	0	success	true`（`status.errorCode` 非 0 为失败，具体错误码随 Entra 文档）。
- GCP IAM `auditConfigs` 输出：`{"auditConfigs":[{"service":"allServices","configs":[{"logType":"DATA_WRITE","exemptedMembers":[]},{"logType":"DATA_READ","exemptedMembers":[]}]}]}` 表示开启 Data Access 读写；若 `auditConfigs` 为空或仅 `ADMIN_READ` 则 Data Access 未开启（具体启用范围以项目/文件夹/组织继承为准）。
- GCP Sink 行（合成）：`audit-sink	gcs://<BUCKET_NAME>/audit/	logName:"cloudaudit.googleapis.com%2Factivity"	true	false	1`；`false` 为未禁用；`exclusions` 非零表示部分日志未写入，需查看排除条件。
- GCP Bucket 行：`_Default	global	30	false	ACTIVE`、`_Required	global	400	true	ACTIVE`（默认 retentionDays 以当前 GCP 文档为准；`locked=true` 后不可缩短）；自定义 bucket 可更长，需核对 `cmekSettings`、`indexConfigs` 与访问权限。
- 典型异常：Azure 订阅级诊断设置未启用 `Administrative`/`Security` 或目标为空，导致 Activity Log 仅留 90 天；Entra 未导出 `AuditLogs`/`SignInLogs` 或导出目标被禁用；资源级诊断设置缺失；GCP Data Access 审计未开启或对 `exemptedMembers` 排除了关键主体；Sink 被 `disabled`、`filter` 只保留少量事件或 `exclusions` 排除关键日志；`_Default` retentionDays 过短且无自定义留存 bucket；Sink `writerIdentity` 对目标 bucket 无写权限导致日志静默丢失；组织级策略变更未关联审计查询。

## 失败或空结果判据

- `az` 报 `Please run 'az login'`、`AADSTS...`、`Please select an account`：未登录或令牌过期；在授权终端重新登录，不保存凭据到文档。
- `AuthorizationFailed`、`Insufficient privileges`、`The client '...' does not have authorization to perform action ...`：RBAC 或范围不足；核对 `az account show` 的订阅/租户与所需只读角色。
- `SubscriptionNotFound`、`ResourceGroupNotFound`：订阅/资源组 ID 或上下文错误；用 `az account list` 核对。
- Graph 查询返回 `Authorization_RequestDenied`、`Authentication_Required`、`Forbidden`：缺少 `AuditLog.Read.All` 等权限、租户未授权或登录日志许可证不满足；需管理员授权，勿尝试绕过。
- `az monitor activity-log list` 返回空：时间窗内该类别无事件、`--start-time` 格式/时区错误（ISO 8601 UTC）或类别过滤无匹配；注意 Activity Log 仅保留平台窗口，更早事件需查导出的 LA/Storage。
- Entra 诊断设置 GET 返回 `ResourceNotFound`、`InvalidApiVersion`、`NotFound`：`api-version` 或租户未配置该资源类型；写卡时核对当前 tenant 支持的版本与权限（常见 2017-04-01 或预览版）。
- `gcloud` 报 `You do not currently have an active account`、`ERROR: (gcloud...)`、`PERMISSION_DENIED`：未认证或 IAM 不足；核对 `gcloud auth list`、项目/组织 ID 与 `--project`/`--organization` 参数。
- `gcloud logging read` 返回空：时间窗内无日志、过滤语法错误（字段名/引号）、Data Access 未开启、或日志已过 retention 被清理；先用宽过滤 `--freshness=1h --limit=5` 验证可达性，再收窄条件。
- `gcloud logging buckets describe` 报 `NotFound`：bucket 名/位置/作用域错误；用 `gcloud logging buckets list --location=global` 与项目/组织/文件夹层级核对（日志桶可能位于子项目或 `_Default` 之外）。
- GCP `auditConfigs` 为空不等于完全无审计：Admin Activity 始终开启，仅 Data Access 受配置影响；同时检查文件夹/组织层继承与 `exemptedMembers`。
- 本卡未在真实租户/项目执行；CLI/Graph 输出与字段随版本与许可证变化，以目标环境只读输出为准。

## 对应事件与日志字段

- Azure Activity Log（平台事件，导出后可在 `<LOG_PATH>` 对应的 Log Analytics 表 `AzureActivity` / Storage 归档中检索）：
  - 字段：`time`/`eventTimestamp`、`category`（`Administrative`、`Security`、`Policy`、`Autoscale`、`ResourceHealth`、`ServiceHealth`、`Alert`、`Recommendation`）、`operationName`（`localizedValue`/`value`，如 `MICROSOFT.AUTHORIZATION/ROLEASSIGNMENTS/WRITE`、`MICROSOFT.KEYVAULT/VAULTS/SECRETS/WRITE`）、`resourceId`、`caller`、`correlationId`、`resultType`/`status.value`（`Succeeded`/`Failed`）、`properties`（请求体、策略详情等，可能含敏感字段）、`identity`、`level`。
- Azure Diagnostic Settings：`logs[].category`、`logs[].categoryGroup`（`allLogs`/`audit`）、`logs[].enabled`、`logs[].retentionPolicy.days`（旧版；现代多由目标保留）、`workspaceId`（Log Analytics）、`storageAccountId`、`eventHubAuthorizationRuleId`/`eventHubName`、`logAnalyticsDestination`（部分范围/新版 schema）、`name`；订阅级与资源级 schema 可能略有差异，写卡时核对。
- Entra ID 审计/登录日志（Microsoft Graph）：
  - 审计：`activityDateTime`、`activityDisplayName`、`category`、`result`、`operationType`、`initiatedBy.user.{id,displayName,userPrincipalName,ipAddress}` 或 `initiatedBy.app.{appId,displayName}`、`targetResources[]`（`id`、`displayName`、`type`、`modifiedProperties`）、`loggedByService`、`correlationId`。
  - 登录：`createdDateTime`、`userPrincipalName`、`userDisplayName`、`appId`/`appDisplayName`、`ipAddress`、`location`（`city`/`countryOrRegion`）、`status.errorCode`/`failureReason`、`conditionalAccessStatus`、`isInteractive`、`clientAppUsed`、`deviceDetail`、`riskLevelDuringSignIn`。
- GCP Cloud Audit Logs（Logging `LogEntry` JSON，导出到 Logging bucket/Sink 或 `<LOG_PATH>` 归档）：
  - 字段：`logName`（`projects/<PROJECT_ID>/logs/cloudaudit.googleapis.com%2Factivity`、`...%2Fdata_access`、`...%2Fsystem_event`、`...%2Fpolicy`）、`protoPayload.@type`、`protoPayload.serviceName`、`protoPayload.methodName`、`protoPayload.authenticationInfo.principalEmail`、`protoPayload.authenticationInfo.serviceAccountDelegationInfo`、`protoPayload.requestMetadata.callerIp`/`callerSuppliedUserAgent`、`protoPayload.status.code`/`message`、`protoPayload.resourceName`、`protoPayload.authorizationInfo[]`（`permission`、`granted`）、`resource.type`、`resource.labels`、`severity`、`timestamp`、`insertId`。
  - 审计配置：IAM policy `auditConfigs[].service`、`auditConfigs[].auditLogConfigs[].logType`（`ADMIN_READ`、`DATA_WRITE`、`DATA_READ`）、`exemptedMembers[]`；Sink `name`、`destination`、`filter`、`includeChildren`、`exclusions[]`（`name`、`filter`）、`disabled`、`writerIdentity`；Bucket `name`、`location`、`retentionDays`、`locked`、`lifecycleState`、`cmekSettings`、`indexConfigs`。
- 关联与盲区：Azure 长期留存取决于 Diagnostic Settings 目标，Log Analytics 表名/保留期另行配置；GCP Sink 目标权限不足会导致导出静默缺行，需对照 `writerIdentity` 与目标 IAM；审计日志本身可能含敏感请求体/身份标识，导出与归档需最小权限与脱敏。事件唯一键使用 `correlationId`/`insertId`，数值 `<EVENT_ID>` 不适用。

## 来源与许可

- 来源：Microsoft Learn——Azure Monitor Activity Log（https://learn.microsoft.com/azure/azure-monitor/essentials/activity-log）、Diagnostic settings（https://learn.microsoft.com/azure/azure-monitor/essentials/diagnostic-settings）、Entra ID audit logs（https://learn.microsoft.com/entra/identity/monitoring-health/concept-audit-logs）、Sign-in logs（https://learn.microsoft.com/entra/identity/monitoring-health/concept-sign-ins）、Microsoft Graph auditLogs API；Google Cloud——Cloud Audit Logs（https://cloud.google.com/logging/docs/audit）、Log Routing/Sinks（https://cloud.google.com/logging/docs/export/configure_export_v2）、Log buckets and retention（https://cloud.google.com/logging/docs/buckets）、IAM auditConfigs 文档；Azure CLI 与 Google Cloud CLI 参考。
- 版本：对照当前 Microsoft Learn、Microsoft Graph v1.0、Google Cloud 文档与 `az`/`gcloud` 参考；Entra 诊断设置 `api-version`、Graph 字段与 GCP 默认留存值随更新变化，取得时间 2026-12-24，上线前需在目标租户/项目复核。
- 许可：本卡为库内自写，采用 MIT；Microsoft 与 Google 文档版权归各自发布者，仅作事实核对，未复制原文；第三方材料遵守原许可。
- 适用条件：仅用于本人管理或已取得书面授权的 Azure 订阅/租户与 GCP 项目/组织只读检查；租户 ID、订阅 ID、UPN、IP、日志内容与 IAM 策略按授权范围保护，不写入公开文档；不修改诊断设置、Sink、bucket、IAM 或审计配置。

## 证据状态

文档核对。本卡未在真实 Azure 租户、Entra ID 或 GCP 项目执行命令，未采集真实活动日志/审计日志；命令、字段、留存与判据依据官方文档与 CLI 参考整理，上线前需在目标许可证、API 版本与权限下复核输出结构。
