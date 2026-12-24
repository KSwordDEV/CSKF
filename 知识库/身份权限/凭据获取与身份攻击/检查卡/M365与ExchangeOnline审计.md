# M365 与 Exchange Online 审计检测

适用系统与版本：Microsoft 365（Exchange Online、SharePoint Online、OneDrive for Business）、Exchange Online PowerShell V3、Microsoft Graph PowerShell SDK 2.x；统一审计日志（Unified Audit Log，UAL） ｜ 权限与前提：只读审计角色（Exchange Online `View-Only Audit Logs`/`Organization Management`、Graph `AuditLog.Read.All`/`Directory.Read.All`）；统一审计需已启用（`UnifiedAuditLogIngestionEnabled=True`），高级审计事件（如 `MailItemsAccessed`、`SearchQueryInitiatedExchange`）受许可与审计功能开启状态影响；本卡只读，不启用/关闭审计、不修改邮箱规则或应用授权 ｜ 完整命令：见下节，覆盖统一审计开关与邮箱审计配置核对、关键操作查询、应用授权与共享/转发配置只读核对、KQL 规则方向 ｜ 预期输出或字段样例：`Search-UnifiedAuditLog` 的 `CreationDate`、`UserIds`、`Operations`、`AuditData`（`ClientIP`、`Workload`、`ObjectId`、`Parameters`、`Actor`、`EventData`）；`Get-AdminAuditLogConfig` 的 `UnifiedAuditLogIngestionEnabled`；`Get-Mailbox` 的 `AuditEnabled`/`AuditOwner`/`AuditDelegate` ｜ 失败或空结果判据：统一审计未启用或许可不足时查询返回空/报错；`Search-UnifiedAuditLog` 单次时间窗与结果条数有限（需分批分页），空结果不等于操作未发生；高级事件缺失需先核对许可与审计配置 ｜ 对应事件与日志字段：统一审计日志 `<LOG_PATH>` 或 Log Analytics 表 `OfficeActivity`；`Operation`（`New-InboxRule`、`Set-InboxRule`、`Set-Mailbox`、`Add-MailboxPermission`、`Add-RecipientPermission`、`New-TransportRule`、`MailItemsAccessed`、`Send`、`FileDownloaded`、`Consent to application`、`Add OAuth2PermissionGrant` 等，具体名称按租户核对）、`UserIds`、`CreationDate`、`ClientIP`、`Workload`、`ObjectId`、`Parameters`、`ResultStatus` ｜ 来源与许可：Microsoft Learn 统一审计与 Exchange Online 审计事件、Exchange Online PowerShell `Search-UnifiedAuditLog`、Microsoft Sentinel `OfficeActivity` 表参考、MITRE ATT&CK T1114（Email Collection）、T1098（Account Manipulation）、T1550；库内自写 MIT；取得 2026-12-24；仅用于授权租户只读查询 ｜ 证据状态：文档核对

## 适用系统与版本

- M365 统一审计日志覆盖 Exchange Online、SharePoint Online、OneDrive、Entra ID 等工作负载；Exchange Online 邮箱级审计（Mailbox Audit Logging）与 UAL 互补，前者记录邮箱所有者/委派/管理员访问，后者记录服务级操作。
- 重点操作面：
  - 邮箱规则与转发：`New-InboxRule`/`Set-InboxRule`/`Remove-InboxRule`、`Set-Mailbox`（`ForwardingAddress`/`ForwardingSmtpAddress`）、`New-TransportRule`。
  - 权限与共享：`Add-MailboxPermission`、`Add-RecipientPermission`、`Set-MailboxFolderPermission`、`New-ManagementRoleAssignment`、共享链接/站点共享操作。
  - 应用授权与令牌：`Consent to application`、`Add OAuth2PermissionGrant`、`Add service principal credentials` 等（Entra 审核日志与 UAL 同时核对）。
  - 批量下载与数据访问：`MailItemsAccessed`、`Send`、`SearchQueryInitiatedExchange`、`FileDownloaded`、`FileAccessed`、`BulkDownload` 相关事件（字段名与是否产生受许可与配置影响）。
- 统一审计开关、留存策略与高级审计功能决定可见范围；先在租户核对配置，再解释任何空结果。关联 B-AUDIT-13（Entra ID 攻击链）与 B-AUDIT-19（SaaS 审计）。

## 权限与前提

- Exchange Online PowerShell 使用只读角色连接，Graph 查询使用 `AuditLog.Read.All`/`Directory.Read.All` 等只读权限；不使用凭据明文写入脚本或文档。
- 查询需已启用统一审计：`Get-AdminAuditLogConfig | Select-Object UnifiedAuditLogIngestionEnabled`；早期租户或特定许可可能未启用，启用属于配置变更，不在本卡执行。
- `Search-UnifiedAuditLog` 单次查询有时间窗/结果上限，需按小时或天分批并配合 `-SessionId`/`-ResultSize` 分页；原始结果含用户邮箱与 IP，仅按授权保存，不写入正式文档。
- 只读边界：不调用 `Set-*`/`New-*`/`Remove-*` 修改邮箱规则、传输规则、审计开关或应用权限。
- 占位符 `<USER>`、`<MAILBOX>`、`<START_TIME>`、`<END_TIME>`、`<TENANT_DOMAIN>`、`<LOG_PATH>`、`<WORKSPACE>` 按现场替换；示例 IP 使用 RFC 5737 文档网段。

## 完整命令

```powershell
# 1) 只读连接 Exchange Online PowerShell（按组织既有认证方式；不落盘凭据）
Connect-ExchangeOnline -UserPrincipalName <USER> -ShowBanner:$false

# 2) 统一审计开关与邮箱级审计配置核对
Get-AdminAuditLogConfig | Select-Object UnifiedAuditLogIngestionEnabled,AdminAuditLogAgeLimit
Get-Mailbox -Identity <MAILBOX> | Select-Object AuditEnabled,AuditOwner,AuditDelegate,AuditAdmin,ForwardingAddress,ForwardingSmtpAddress
Get-OrganizationConfig | Select-Object Name,Identity

# 3) 关键操作查询：按时间窗分批查询统一审计（只读；按实际返回调整批次大小）
$start = '<START_TIME>'; $end = '<END_TIME>'
$ops = 'New-InboxRule','Set-InboxRule','Remove-InboxRule','Set-Mailbox','Add-MailboxPermission','Add-RecipientPermission','New-TransportRule','MailItemsAccessed','FileDownloaded','Send'
Search-UnifiedAuditLog -StartDate $start -EndDate $end -Operations $ops -ResultSize 5000 -SessionId '<SESSION_ID>' |
  Select-Object CreationDate,UserIds,Operations,ClientIP,ResultStatus,AuditData | Format-List

# 4) 邮箱规则与转发配置只读核对（不输出规则正文中的敏感内容）
Get-InboxRule -Mailbox <MAILBOX> | Select-Object Name,Enabled,ForwardTo,ForwardAsAttachmentTo,RedirectTo,DeleteMessage
Get-MailboxPermission -Identity <MAILBOX> | Where-Object { -not $_.IsInherited } | Select-Object User,AccessRights,Deny
Get-RecipientPermission -Identity <MAILBOX> | Select-Object Trustee,AccessRights

# 5) 应用授权与共享策略只读核对（Graph PowerShell，连接后执行）
Connect-MgGraph -TenantId <TENANT_ID> -Scopes "Directory.Read.All","AuditLog.Read.All" -NoWelcome
Get-MgServicePrincipal -All:$true | Select-Object DisplayName,AppId,ServicePrincipalType | Format-Table -AutoSize
Get-MgOauth2PermissionGrant -All:$true -ErrorAction SilentlyContinue | Select-Object ClientId,ConsentType,Scope,PrincipalId | Format-Table -Wrap
```

```kusto
// 6) Microsoft Sentinel / Log Analytics 规则方向（OfficeActivity 表；字段按工作区核对）
let lookback = 24h;
OfficeActivity
| where TimeGenerated > ago(lookback)
| where Operation in ("New-InboxRule", "Set-InboxRule", "Set-Mailbox", "Add-MailboxPermission", "Add-RecipientPermission", "New-TransportRule", "Consent to application", "Add OAuth2PermissionGrant")
| extend Parameters = todynamic(tostring(Parameters))
| project TimeGenerated, Operation, UserIds, ClientIP, Workload, ObjectId, Parameters, ResultStatus, OfficeWorkload
| order by TimeGenerated desc

// 7) 批量下载/访问与规则变更的时间窗关联（先基线，再告警）
let ruleChange = OfficeActivity
    | where TimeGenerated > ago(lookback)
    | where Operation has_any ("InboxRule", "Add-MailboxPermission", "Set-Mailbox");
let bulkAccess = OfficeActivity
    | where TimeGenerated > ago(lookback)
    | where Operation in ("MailItemsAccessed", "FileDownloaded", "SearchQueryInitiatedExchange");
ruleChange
| join kind=innerunique (bulkAccess | project TimeGenerated, UserIds, ClientIP, Operation, ObjectId) on UserIds
| where abs(datetime_diff('minute', TimeGenerated, TimeGenerated1)) <= 60
| project TimeGenerated, Operation, Operation1, UserIds, ClientIP, ObjectId, ObjectId1
```

参数就地说明：`Get-AdminAuditLogConfig`/`Get-Mailbox`/`Get-InboxRule`/`Get-MailboxPermission` 均为只读配置核对；`Search-UnifiedAuditLog -StartDate -EndDate -Operations -ResultSize -SessionId` 按时间窗与操作集合查询并分页；`Get-MgServicePrincipal`/`Get-MgOauth2PermissionGrant` 只读查看应用与授权；KQL 中 `todynamic` 解析 `Parameters` 字符串，`datetime_diff` 用于关联 60 分钟窗口内的规则变更与批量访问。

## 预期输出或字段样例

- 统一审计开关样例：`UnifiedAuditLogIngestionEnabled : True`、`AdminAuditLogAgeLimit : 365`；返回 `False` 时 UAL 查询不可作为无异常依据。
- UAL 记录合成样例（JSON 字段节选，`AuditData` 内字段按操作变化）：

```json
{"CreationDate":"2026-12-24T08:20:00Z","UserIds":"<USER>","Operations":"New-InboxRule","ClientIP":"203.0.113.30","AuditData":{"ClientIP":"203.0.113.30","Workload":"Exchange","ObjectId":"<MAILBOX>","Operation":"New-InboxRule","Parameters":[{"Name":"Name","Value":"<RULE_NAME>"},{"Name":"ForwardTo","Value":"<EXTERNAL_DOMAIN>"}],"ResultStatus":"Succeeded"}}
```

- 规则配置判读：`Get-InboxRule` 中 `ForwardTo`/`RedirectTo` 指向外部域名、`Enabled=True` 且无对应审批记录；`Get-MailboxPermission` 中非继承的 `FullAccess` 授予异常主体；`Get-MgOauth2PermissionGrant` 出现高权限 `Scope` 且 `ConsentType=AllPrincipals`。
- KQL 关联判读：规则/权限变更与 `MailItemsAccessed`/`FileDownloaded` 在同一主体 60 分钟窗口内出现，优先核查登录来源 IP 与 Entra 条件访问结果。

## 失败或空结果判据

- `Search-UnifiedAuditLog` 报错或返回空：`UnifiedAuditLogIngestionEnabled=False`、角色权限不足、时间窗超出保留期、操作名拼写与租户实际 `Operation` 不一致；先查开关与单条全量记录，再收窄条件。
- `MailItemsAccessed`/`SearchQueryInitiatedExchange` 缺失：需相应许可（如 E5/高级审计）且邮箱审计已启用；空结果不代表未读取邮件。
- `Connect-ExchangeOnline` 被条件访问阻断或 MFA 失败：按组织审批流程在授权终端完成认证，不以失败输出判为“无审计数据”。
- `Get-InboxRule`/`Get-MailboxPermission` 无输出：邮箱不存在或无读取权限；核对 `<MAILBOX>` 与角色。
- `OfficeActivity` 表为空或未采集：Sentinel/Log Analytics 未连接 M365 数据源；改用 `Search-UnifiedAuditLog` 分批导出核对。
- 操作名与事件结构随微软服务更新变化：写自动规则前在目标租户抽样核对 `Operation` 枚举与 `AuditData` 字段，不把单一事件当作完整攻击链。

## 对应事件与日志字段

- 统一审计日志（UAL，导出副本 `<LOG_PATH>`）：`RecordType`、`CreationDate`、`UserIds`、`Operations`、`ServiceName`、`ObjectId`、`ClientIP`、`ResultStatus`、`AuditData`（内嵌 JSON：`ClientIP`、`Workload`、`Operation`、`ObjectId`、`UserId`、`Parameters`、`Actor`、`SiteUrl`、`Item`、`EventData`、`ApplicationId`）。
- Exchange 邮箱审计：`MailboxAuditLogging` 相关记录中的 `Operation`、`MailboxOwnerSid`、`LogonUserSid`、`ClientIP`、`ClientHostname`、`FolderPath`、`ItemId`；具体字段以导出格式核对。
- 关键操作类别（以租户实际枚举核对）：邮箱规则 `New-InboxRule`/`Set-InboxRule`/`Remove-InboxRule`；转发与权限 `Set-Mailbox`/`Add-MailboxPermission`/`Add-RecipientPermission`/`New-TransportRule`；数据访问 `MailItemsAccessed`/`Send`/`SearchQueryInitiatedExchange`/`FileDownloaded`/`FileAccessed`；应用授权 `Consent to application`/`Add OAuth2PermissionGrant`。
- Sentinel/Log Analytics 表：`OfficeActivity`（`TimeGenerated`、`OfficeWorkload`、`Operation`、`UserIds`、`ClientIP`、`Parameters`、`ResultStatus`、`RecordType`）、`AuditLogs`（Entra 应用与角色变更）；日志路径占位 `<LOG_PATH>`、`<WORKSPACE>`。

## 检测规则方向与误报对照

- 规则方向：
  - 持久化/外发：新建或启用含 `ForwardTo`/`RedirectTo`/`DeleteMessage` 的收件箱规则，或 `Set-Mailbox` 设置外部转发地址；非批准主体获得 `FullAccess`/`SendAs` 权限；新增传输规则导向外部域名。
  - 应用授权：新授予高权限 OAuth 范围（如邮件读写、Files.ReadWrite.All）或 `ConsentType=AllPrincipals` 且发布者不在批准清单。
  - 批量访问：非基线主体/非维护时段出现大量 `MailItemsAccessed`、`FileDownloaded`、`SearchQueryInitiatedExchange`，且与异常登录 IP 或规则/权限变更同时间窗。
  - 组合：Entra 异常登录（B-AUDIT-13）→ UAL 规则/权限/应用授权变更 → 批量读取或转发 → 外发邮件/下载，按主体、IP 与时间窗串联。
- 误报来源：用户自行设置假期自动转发（可能符合策略）、IT 批量迁移与邮箱权限审批、管理员应急授权、合法备份/归档/DLP/EDR 服务账号访问全部邮件、应用更新触发的新权限同意。
- 调优：建立批准的外部转发域名、应用发布者与服务主体清单；对 `MailItemsAccessed` 按主体/客户端/访问模式建立基线，避免全量告警；把 UAL 与 Entra Sign-in Logs、条件访问结果关联后排序；确认统一审计开关、许可和数据源完整后再评估“无事件”。

## 来源与许可

- 来源：Microsoft Learn，M365 统一审计（<https://learn.microsoft.com/en-us/microsoft-365/compliance/audit-log-search>）、Exchange Online 邮箱审计与 `Search-UnifiedAuditLog`（<https://learn.microsoft.com/en-us/powershell/module/exchange/search-unifiedauditlog>）、`Get-AdminAuditLogConfig`（<https://learn.microsoft.com/en-us/powershell/module/exchange/get-adminauditlogconfig>）、Microsoft Sentinel `OfficeActivity` 表（<https://learn.microsoft.com/en-us/azure/sentinel/>）；MITRE ATT&CK T1114、T1098、T1550（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档整理；操作名、许可要求与保留策略随 Microsoft 365 服务更新变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明、PowerShell 只读查询与 KQL 规则方向，MIT 许可；Microsoft 文档按 Microsoft 许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于已授权 Microsoft 365 租户只读审计；不输出真实邮箱、规则正文、外部地址或生产日志明文，不修改审计开关、邮箱规则、权限或应用授权。

## 证据状态

文档核对。命令、事件操作名、字段与检测方向依据官方文档整理，未在真实 M365 租户或靶场运行，示例为合成值；写自动规则前需在目标租户核对许可、统一审计开关与 `Operation` 枚举。
