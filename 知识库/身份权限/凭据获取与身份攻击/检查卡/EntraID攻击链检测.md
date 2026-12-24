# Entra ID 攻击链日志检测

适用系统与版本：Microsoft Entra ID（原 Azure AD），Microsoft Graph API v1.0 / Microsoft Graph PowerShell SDK 2.x；Microsoft Sentinel / Log Analytics（`SigninLogs`、`AuditLogs`、`RiskyUsers`、`RiskDetection`、`AADNonInteractiveUserSignInLogs` 等表，可用表与字段随订阅和采集配置变化） ｜ 权限与前提：只读目录/审计权限（Graph `AuditLog.Read.All`、`Directory.Read.All`、`IdentityRiskEvent.Read.All`、`Policy.Read.All` 等按查询范围申请）；需已启用 Entra 登录日志、审核日志、风险检测与条件访问日志采集；本卡只读，不修改条件访问、PIM 或用户/应用配置 ｜ 完整命令：见下节，覆盖 Graph 登录/审核/风险/条件访问/PIM 只读查询与 KQL 检测规则方向（ROPC、PRT、PIM、跨租户） ｜ 预期输出或字段样例：`SigninLogs` 的 `UserPrincipalName`、`AppDisplayName`、`ClientApp`、`AuthenticationProtocol`、`AuthenticationDetails`、`ConditionalAccessStatus`、`ResultType`、`DeviceDetail`、`RiskLevelDuringSignIn`；`AuditLogs` 的 `OperationName`、`Category`、`InitiatedBy`、`TargetResources`、`AdditionalDetails` ｜ 失败或空结果判据：缺少 Graph 权限返回 `403 Forbidden`/`Authorization_RequestDenied`；日志保留期外或无 P2 许可时风险检测为空；`SigninLogs` 中部分字段（如 `AuthenticationProtocol`、`CrossTenantAccessType`）按版本与登录流不同可能缺失，写规则前核对实际字段 ｜ 对应事件与日志字段：Entra Sign-in Logs、Audit Logs、Risk Detections、Conditional Access Insights、PIM 审计；字段 `id`、`createdDateTime`/`TimeGenerated`、`userPrincipalName`/`UserPrincipalName`、`appDisplayName`/`AppDisplayName`、`clientApp`/`ClientApp`、`ipAddress`/`IPAddress`、`locationDetails`/`LocationDetails`、`deviceDetail`/`DeviceDetail`、`resultType`/`ResultType`、`resultDescription`、`conditionalAccessStatus`、`authenticationDetails`、`riskLevelDuringSignIn`、`operationName`、`category`、`correlationId`、`sessionId`、`tenantId`/`ResourceTenantId`；日志路径 `<LOG_PATH>`（导出 JSON/CSV）或 Log Analytics 工作区 ｜ 来源与许可：Microsoft Learn Entra ID 登录/审核/风险日志与 Graph API 文档、Microsoft Sentinel KQL 表参考、MITRE ATT&CK T1078.004（Valid Accounts: Cloud Accounts）、T1550（Use Alternate Authentication Material）、T1098（Account Manipulation）；库内自写 MIT；取得 2026-12-24；仅用于授权租户只读查询 ｜ 证据状态：文档核对

## 适用系统与版本

- Entra ID 攻击链观测以「登录日志 + 审核日志 + 风险/条件访问 + PIM + 跨租户访问」五类数据为主；不同许可（P1/P2、E5）决定风险检测、条件访问报告与日志保留时长，查询前先核对租户许可与导出配置。
- ROPC（Resource Owner Password Credential）属于遗留认证流：客户端直接提交用户名与密码，通常绕过现代交互式 MFA；观测重点是 `AuthenticationProtocol`/`AuthenticationDetails`、`ClientApp`（如 `Other`/旧版客户端）、`AppDisplayName`、失败与成功序列及异常来源 IP。字段名与取值随 Graph 与登录流版本变化，写卡时核对。
- PRT（Primary Refresh Token）与设备/令牌异常：关注 `DeviceDetail`（`deviceId`、`isManaged`、`operatingSystem`、`trustType`）、`SessionId`、`CorrelationId`、`AuthenticationDetails`、非交互/刷新令牌活动与异常 IP/位置切换；PRT 相关细节在标准 Sign-in Logs 中并不总能单独枚举字段，需结合非交互登录日志与 EDR/端点证据。
- PIM（Privileged Identity Management）关注角色激活、分配与批准链；跨租户关注 B2B/跨租户访问类型、资源租户与主体租户字段以及外部身份的登录与授权变更。
- 关联 B-AUDIT-14（M365/Exchange Online 审计）、B-AUDIT-16（SAML）与 B-AUDIT-19（SaaS 审计），避免跨产品重复计数。

## 权限与前提

- Graph PowerShell 连接需只读应用/委托权限；`AuditLog.Read.All` 读登录日志、`Directory.Read.All` 读目录与 PIM/角色信息、`IdentityRiskEvent.Read.All` 读风险检测、`Policy.Read.All` 读条件访问策略；按最小权限申请。
- Log Analytics/Sentinel 查询需对应表读取权限；导出到本地 `<LOG_PATH>` 的文件属敏感材料，按授权保存，不写入正式文档。
- 只读边界：不调用 `Update-Mg*`/`New-Mg*`/`Remove-Mg*` 等写操作，不修改条件访问策略、不批准或激活 PIM 请求、不重置用户凭据。
- 占位符 `<TENANT_ID>`、`<USER>`、`<APP_NAME>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<ROLE_NAME>`、`<WORKSPACE>` 按现场替换；示例 IP 仅用 RFC 5737 文档网段。

## 完整命令

```powershell
# 1) 只读连接 Microsoft Graph（需要已授予的只读权限；不打印令牌）
Connect-MgGraph -TenantId <TENANT_ID> -Scopes "AuditLog.Read.All","Directory.Read.All","IdentityRiskEvent.Read.All","Policy.Read.All" -NoWelcome
Get-MgContext | Select-Object TenantId,ClientId,Scopes

# 2) 登录日志：按用户/客户端/结果筛选，查看认证协议、条件访问与设备字段
$start = '<START_TIME>'; $end = '<END_TIME>'
Get-MgAuditLogSignIn -Filter "createdDateTime ge $start and createdDateTime le $end" -All:$true -ErrorAction Stop |
  Where-Object { $_.UserPrincipalName -match '<USER>' -or $_.AppDisplayName -match '<APP_NAME>' } |
  Select-Object CreatedDateTime, UserPrincipalName, AppDisplayName, ClientApp, IPAddress, ResultType,
                ResultDescription, ConditionalAccessStatus, AuthenticationProtocol, DeviceDetail, SessionId, CorrelationId |
  Format-Table -Wrap

# 3) 审核日志：角色、组、应用授权与凭据相关操作
Get-MgAuditLogDirectoryAudit -Filter "activityDateTime ge $start and activityDateTime le $end" -All:$true -ErrorAction SilentlyContinue |
  Where-Object { $_.Category -match 'RoleManagement|Application|UserManagement|GroupManagement' } |
  Select-Object ActivityDateTime, Category, OperationName, Result,
                @{n='Actor';e={$_.InitiatedBy.User.UserPrincipalName -or $_.InitiatedBy.App.DisplayName}},
                CorrelationId | Format-Table -Wrap

# 4) 风险检测与条件访问策略（只读）
Get-MgRiskDetection -Filter "detectedDateTime ge $start" -All:$true -ErrorAction SilentlyContinue |
  Select-Object DetectedDateTime, UserPrincipalName, RiskType, RiskLevel, RiskState, Source, DetectionTimingType | Format-Table -Wrap
Get-MgIdentityConditionalAccessPolicy -All:$true -ErrorAction SilentlyContinue |
  Select-Object DisplayName, State, Conditions, GrantControls | Format-List
```

```kusto
// 5) Sentinel / Log Analytics KQL 规则方向（按实际表名与字段核对）
let lookback = 24h;
let legacyOrUnusual =
    SigninLogs
    | where TimeGenerated > ago(lookback)
    | where ResultType == 0
    | where ClientApp =~ "Other" or AuthenticationProtocol has_any ("ropc", "password")
    | where AppDisplayName !in ("<APP_NAME>");
let riskSignals =
    SigninLogs
    | where TimeGenerated > ago(lookback)
    | where RiskLevelDuringSignIn in ("medium", "high") or ConditionalAccessStatus =~ "failure";
legacyOrUnusual
| join kind=innerunique (riskSignals | project SessionId, UserPrincipalName, IPAddress, LocationDetails, RiskLevelDuringSignIn)
  on UserPrincipalName, SessionId
| project TimeGenerated, UserPrincipalName, AppDisplayName, ClientApp, AuthenticationProtocol,
          IPAddress, LocationDetails, ConditionalAccessStatus, RiskLevelDuringSignIn, DeviceDetail, CorrelationId
| order by TimeGenerated desc

// 6) PIM 与跨租户观测方向：操作名与跨租户字段以本租户 AuditLogs/SigninLogs 核对
AuditLogs
| where TimeGenerated > ago(lookback)
| where Category =~ "RoleManagement" and OperationName has_any ("Activate", "Add member to role", "Add eligible member to role")
| project TimeGenerated, OperationName, Result, InitiatedBy, TargetResources, CorrelationId
| order by TimeGenerated desc
```

参数就地说明：`Connect-MgGraph -Scopes` 仅声明只读权限；`Get-MgAuditLogSignIn -Filter -All` 分页拉取时间窗内登录记录；`Get-MgAuditLogDirectoryAudit`/`Get-MgRiskDetection`/`Get-MgIdentityConditionalAccessPolicy` 均为只读查询；KQL 中 ` ago(lookback)` 限定时间窗，`join kind=innerunique` 按用户与会话关联遗留认证和风险/条件访问信号，`has_any` 做关键字匹配，字段名需按工作区实际表结构核对。

## 预期输出或字段样例

- 登录日志合成样例（JSON 字段节选，不含真实主体）：

```json
{"createdDateTime":"2026-12-24T08:00:00Z","userPrincipalName":"<USER>","appDisplayName":"<APP_NAME>","clientApp":"Other","ipAddress":"198.51.100.20","resultType":0,"conditionalAccessStatus":"success","authenticationProtocol":"ropc","deviceDetail":{"isManaged":false,"operatingSystem":"<OS>"},"sessionId":"<SESSION_ID>","correlationId":"<CORRELATION_ID>"}
```

判读：旧版客户端 + 密码类协议 + `isManaged=false` + 异常来源 IP/风险等级，构成 ROPC 与遗留认证的重点核查线索；需确认该客户端是否在已批准清单内。
- 审核日志合成样例：`operationName: "Add member to role"`、`category: "RoleManagement"`、`result: "success"`、`initiatedBy.user.userPrincipalName: "<USER>"`、`targetResources` 含 `<ROLE_NAME>`；与异常登录时间接近时关联核查。
- PIM 与跨租户：跨租户观测重点为 `SigninLogs` 中资源租户与主体租户不一致、`CrossTenantAccessType`（字段名写卡时核对）非预期变化，以及外部主体触发的角色/应用授权变更。

## 失败或空结果判据

- `Authorization_RequestDenied`/`403 Forbidden`：缺少对应 Graph 只读权限或管理员未同意；按最小权限申请，不以空输出判定无活动。
- 登录/审核日志为空：租户未开启日志流式导出到 Log Analytics、查询时间窗超出保留期，或筛选条件过严；先查 `Get-MgAuditLogSignIn -Top 1` 与工作区表保留策略。
- `Get-MgRiskDetection` 为空：许可不含 P2 风险检测、未启用相关检测或时间窗外；风险信号缺失不代表登录正常。
- `AuthenticationProtocol`/`CrossTenantAccessType`/`DeviceDetail` 字段为空：部分登录流或旧采集架构不填充该字段；写 KQL 规则前先在目标工作区用实际记录核对字段名与取值。
- PIM 操作未出现在 `AuditLogs`：PIM 审计可能位于独立 PIM 审计日志或需额外采集；按租户配置核对数据源，避免把“未采集”当“无激活”。
- 仅见条件访问 `failure` 而无成功登录：可能为合法策略拦截或用户重试，结合 `ResultType` 与后续成功会话判定。

## 对应事件与日志字段

- Entra Sign-in Logs（含非交互登录）：`id`、`createdDateTime`、`userPrincipalName`、`userId`、`appDisplayName`、`appId`、`clientApp`、`ipAddress`、`locationDetails`（`city`、`countryOrRegion`、`geoCoordinates`）、`deviceDetail`（`deviceId`、`displayName`、`isManaged`、`trustType`、`operatingSystem`、`browser`）、`resultType`、`resultDescription`、`conditionalAccessStatus`、`appliedConditionalAccessPolicies`、`authenticationDetails`（`authenticationMethod`、`authenticationStepDateTime`、`succeeded`）、`authenticationProtocol`、`riskLevelDuringSignIn`、`sessionId`、`correlationId`、`resourceTenantId`、`homeTenantId`、`tenantId`、`tokenIssuerType`、`userAgent`、`resourceDisplayName`。
- Entra Audit Logs：`id`、`activityDateTime`、`category`、`operationName`、`result`、`resultReason`、`initiatedBy`（`user`/`app`/`servicePrincipal`）、`targetResources`、`additionalDetails`、`correlationId`。
- Risk Detections / Risky Users：`detectedDateTime`、`riskType`、`riskLevel`、`riskState`、`source`、`detectionTimingType`、`userPrincipalName`。
- 条件访问与 PIM：`appliedConditionalAccessPolicies`（策略 ID、结果）、PIM 角色激活/分配审计记录（操作名与字段按租户核对）。
- 日志位置占位：`<LOG_PATH>`（离线导出副本）、Log Analytics 表 `SigninLogs`、`AuditLogs`、`RiskDetection`、`RiskyUsers`；字段命名写卡时按目标工作区与 Graph 版本核对。

## 检测规则方向与误报对照

- 规则方向：
  - ROPC/遗留认证：密码类 `AuthenticationProtocol` 或 `ClientApp=Other` 的成功登录 + 非托管设备/异常 IP/新地区 + 条件访问未覆盖或失败后成功。
  - PRT/令牌与设备异常：非交互登录与交互式登录的设备 ID/会话不一致、托管状态变化、短时间跨地域 IP 切换、`SessionId`/`CorrelationId` 关联下的高频刷新与异常资源访问。
  - PIM：非维护时段角色激活、未经批准的常驻角色分配、同一主体在异常登录后立即激活高权限角色。
  - 跨租户：外部/跨租户主体访问敏感应用、资源租户与主体租户不一致的登录、跨租户 B2B 邀请与应用授权突增。
  - 组合：登录异常 → 风险/条件访问信号 → 审核日志中的角色/应用授权变更 → M365 邮箱规则或数据访问（衔接 B-AUDIT-14）。
- 误报来源：旧版 Office/桌面客户端与合法脚本使用资源所有者流、移动设备托管状态变更、出差/VPN 造成的地理跳变、服务主体自动化与 CI/CD 登录、管理员应急 PIM 激活、合法 B2B 协作租户。
- 调优：建立批准应用与客户端清单、用户常用设备/IP/地区基线与 PIM 激活窗口；按 `CorrelationId`/`SessionId` 串接登录与审计事件而非单条告警；对风险检测需确认许可与数据源完整；字段与表名上线前在目标租户抽样核对。

## 来源与许可

- 来源：Microsoft Learn，Entra ID sign-in logs / audit logs / risk detections 与 Microsoft Graph `auditLog` API（<https://learn.microsoft.com/en-us/graph/api/resources/signin>）、条件访问与 PIM 文档（<https://learn.microsoft.com/en-us/entra/>）、Microsoft Sentinel 表参考（<https://learn.microsoft.com/en-us/azure/sentinel/>）；MITRE ATT&CK T1078.004、T1550、T1098（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档整理；Graph API 版本、许可要求与 Sentinel 表字段随服务更新变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明、PowerShell 只读查询与 KQL 规则方向，MIT 许可；Microsoft 文档按 Microsoft 许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于已授权 Entra ID 租户只读查询与自有 Log Analytics 工作区；不输出真实用户、令牌、会话 ID 或生产日志明文，不修改租户策略与角色。

## 证据状态

文档核对。命令、KQL 与字段依据官方文档整理，未在真实 Entra ID 租户或靶场执行，未采集实际登录/审核记录；示例为合成值。写自动规则前需在目标租户核对许可、表结构与字段取值。
