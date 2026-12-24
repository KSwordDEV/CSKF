# OAuth/OIDC 应用与同意配置检查（B-IDN-09）

检查 Entra ID（Azure AD）应用注册、服务主体、重定向 URI、租户范围、管理员同意与权限授予记录，识别宽泛通配符重定向、过度 API 权限与未登记同意。只读查询，不修改应用注册或撤销授权。

适用系统与版本：Microsoft Entra ID（原 Azure AD）；Microsoft Graph PowerShell SDK 2.x（`Microsoft.Graph.Applications`、`Microsoft.Graph.Reports`）、Azure CLI 2.x ｜ 权限与前提：只读目录角色（如 Application Reader / Global Reader）与 Graph 委托权限 `Application.Read.All`、`Directory.Read.All`、`AuditLog.Read.All`；需先 `Connect-MgGraph` 登录授权租户 ｜ 完整命令：`Get-MgApplication`、`Get-MgServicePrincipal`、`Get-MgOauth2PermissionGrant`、`Get-MgServicePrincipalAppRoleAssignment`、`Get-MgAuditLogDirectoryAudit`、`az ad app list` ｜ 预期输出或字段样例：`AppId`、`SignInAudience`、`Web.RedirectUris`、`ConsentType`、`Scope`、`ActivityDisplayName` ｜ 失败或空结果判据：`AccessDenied` 表示缺少 Graph 权限；同意记录为空先核对是否具备审计日志读取权限与保留窗口 ｜ 对应事件与日志字段：Entra ID 审计日志 `Category=ApplicationManagement`、`ActivityDisplayName`、`TargetResources`、`InitiatedBy`；无 Windows 事件 ID，本地联合身份事件号写卡时核对 ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Microsoft Entra ID 租户（工作或学校账户）；微软已宣布 AzureAD / MSOnline PowerShell 模块退役，本卡使用 Microsoft Graph PowerShell SDK 2.x 与 Azure CLI 2.x。
- Graph API 版本以 `v1.0` 为准；部分新增属性仅在 `beta` 提供，遇到请求错误时按 `api-version` 差异核对，不把 beta 字段当作稳定基线。
- 本地 AD FS 或第三方 IdP 的 OAuth 应用需改用各自管理接口，本卡命令不适用于非 Entra 租户。

## 权限与前提

- 读应用注册与服务主体需 `Application.Read.All`；读目录审计与登录日志需 `AuditLog.Read.All`（对应 Application Permissions 或委托权限，并满足租户同意）。
- 只读操作：不执行 `New-MgApplication`、`Update-MgApplication`、`Remove-MgOauth2PermissionGrant` 等变更。
- 占位符：`<APP_OBJECT_ID>`（应用对象 ID）、`<SP_OBJECT_ID>`（服务主体对象 ID）、`<APP_ID>`（应用程序/客户端 ID）、`<TENANT_ID>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```powershell
# 0) 连接租户并声明只读权限；参数按最小权限选取。
Connect-MgGraph -TenantId <TENANT_ID> -Scopes "Application.Read.All","Directory.Read.All","AuditLog.Read.All"

# 1) 租户内应用注册清单：SignInAudience 决定可用范围（SingleTenant/MultiTenant/Any）。
Get-MgApplication -All -Property Id,AppId,DisplayName,SignInAudience,CreatedDateTime,Web,Spa,PublicClient |
    Select-Object Id,AppId,DisplayName,SignInAudience,CreatedDateTime,
        @{n='WebRedirectUris';e={$_.Web.RedirectUris -join ';'}},
        @{n='SpaRedirectUris';e={$_.Spa.RedirectUris -join ';'}},
        @{n='PublicClientRedirectUris';e={$_.PublicClient.RedirectUris -join ';'}} |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <LOG_PATH> 'applications.csv')

# 2) 按单个应用对象 ID 查看 Web/Spa/PublicClient 重定向 URI 与凭证有效期。
Get-MgApplication -ApplicationId <APP_OBJECT_ID> -Property Id,DisplayName,Web,Spa,PublicClient,PasswordCredentials,KeyCredentials

# 3) 服务主体清单及是否启用；Enterprise Applications 对应此对象。
Get-MgServicePrincipal -All -Property Id,AppId,DisplayName,ServicePrincipalType,AccountEnabled |
    Select-Object Id,AppId,DisplayName,ServicePrincipalType,AccountEnabled |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <LOG_PATH> 'serviceprincipals.csv')

# 4) 委托权限授予（OAuth2PermissionGrant）：ConsentType 为 AllPrincipals 表示全租户管理员同意。
Get-MgOauth2PermissionGrant -All |
    Select-Object Id,ClientId,ConsentType,PrincipalId,ResourceId,Scope,StartTime,ExpiryTime

# 5) 应用角色（Application permissions）授予：按服务主体查看已获角色。
Get-MgServicePrincipalAppRoleAssignment -ServicePrincipalId <SP_OBJECT_ID> -All |
    Select-Object Id,PrincipalId,ResourceId,AppRoleId,CreatedDateTime

# 6) 应用管理类审计记录，核对新增应用、凭据与同意的操作者与对象。
Get-MgAuditLogDirectoryAudit -All |
    Where-Object { $_.Category -eq 'ApplicationManagement' } |
    Select-Object ActivityDateTime,ActivityDisplayName,OperationType,Result,
        @{n='InitiatedBy';e={$_.InitiatedBy.User.UserPrincipalName -or $_.InitiatedBy.App.DisplayName}},
        @{n='Targets';e={($_.TargetResources.DisplayName) -join ';'}}
```

Azure CLI 等价只读核对（无 Graph PowerShell 环境时）：

```bash
az login --tenant <TENANT_ID>
az ad app list --query "[].{appId:appId,displayName:displayName,signInAudience:signInAudience,redirectUris:web.redirectUris}" -o table
az ad sp list --all --query "[].{id:id,appId:appId,displayName:displayName,accountEnabled:accountEnabled}" -o table
```

参数就地说明：`-All` 让 Graph PowerShell 自动翻页，避免默认只取首屏；`-Property` 对应 `$select`，只取所需属性（含 `Web`/`Spa`/`PublicClient` 等复杂属性时需显式指定）；`Get-MgOauth2PermissionGrant` 的 `ConsentType=AllPrincipals` 代表管理员代表全租户同意，`PrincipalId` 单用户值代表单次用户同意；`az ad app list --query` 用 JMESPath 投影字段，`-o table` 输出表格。

## 预期输出或字段样例

合成样例（字段与格式示意，非真实租户数据）：

```text
Id                                   AppId                                DisplayName        SignInAudience
00000000-0000-0000-0000-000000000001 11111111-1111-1111-1111-111111111111 <APP_NAME>         SingleTenant
```

```text
WebRedirectUris
https://<APP_HOST>/signin-oauth2/callback;https://<APP_HOST>/*
```

```text
Id        ClientId   ConsentType    PrincipalId   ResourceId   Scope
<GRANT_ID> <SP_ID>   AllPrincipals  <null>        <MS_GRAPH_SP> User.Read.All Directory.Read.All
```

判读要点：
- 多租户应用（`SignInAudience=MultiTenant` 或 `Any`）若使用通配符、原生客户端或 `http://` 重定向 URI，被令牌注入与冒充的风险升高。
- `ConsentType=AllPrincipals` 且 `Scope` 含 `Mail.ReadWrite`、`Directory.ReadWrite.All`、`Files.ReadWrite.All` 等高权限时，核对是否经过审批与是否需要收敛为最小权限。
- 审计日志中 `Add OAuth2PermissionGrant`、`Add appRoleAssignment` 等活动的 `InitiatedBy` 若为非审批账号或陌生应用，需与变更单对账；具体 `ActivityDisplayName` 名称写卡时按租户版本核对。
- 用户同意（`ConsentType=Principal`）与管理员同意要分开统计，关注短时间大量应用获得同一高权限的同意模式。

## 失败或空结果判据

- `Connect-MgGraph` 报 `AADSTS65001` / `Insufficient privileges` → 当前账号未获所需 Graph 权限或租户未同意委托权限，联系管理员授予只读权限，不能据此判定「租户内无应用」。
- `Get-MgApplication -All` 返回空数组 → 租户确无应用注册，或筛选条件/权限范围错误；用 `Get-MgContext | Select-Object TenantId,Scopes` 确认连到的租户与权限。
- `Get-MgApplication -ApplicationId <APP_OBJECT_ID>` 报 `Request_ResourceNotFound` → 传的是 `AppId` 而非对象 `Id`，或该应用已被删除；用清单中的 `Id` 列核对。
- `Get-MgAuditLogDirectoryAudit` 返回空 → 审计日志保留期较短或未启用对应类别，需核对 Entra 审计日志导出配置与 `<LOG_PATH>` 时间窗；空结果不等于「无同意操作」。
- `az ad app list` 结果不含 `redirectUris` → Azure CLI 版本字段投影差异，改用 `az ad app show --id <APP_ID>` 查看完整 JSON。
- 本卡只做配置核对；应用是否发生异常登录需另查 Entra 登录日志（`Get-MgAuditLogSignIn`，按 `AppId`、`ServicePrincipalId` 关联）。

## 对应事件与日志字段

- 云端审计：Entra ID Audit Logs（导出到 `<LOG_PATH>`），按 `Category=ApplicationManagement`、`ActivityDisplayName`、`ActivityDateTime`、`Result`、`InitiatedBy.User.UserPrincipalName`、`InitiatedBy.App.DisplayName`、`TargetResources[].DisplayName` 关联；`<EVENT_ID>` 占位符在云端无 Windows 事件编号，规则按 `ActivityDisplayName` 匹配，写卡时核对具体显示名。
- 云端登录：`Get-MgAuditLogSignIn` 的 `AppId`、`AppDisplayName`、`ResourceDisplayName`、`UserPrincipalName`、`ClientAppUsed`、`ConditionalAccessStatus`、`ErrorCodes`。
- 本地联合身份（如 AD FS）：若需关联 Windows 事件，按本地审计策略与 `<EVENT_ID>` 写卡时核对；主机侧事件统一归档到 `<LOG_PATH>`。

## 来源与许可

- 来源：Microsoft Learn，Microsoft Graph PowerShell SDK `Get-MgApplication` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.applications/get-mgapplication>、`Get-MgOauth2PermissionGrant` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.applications/get-mgoauth2permissiongrant>、`Get-MgServicePrincipalAppRoleAssignment` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.applications/get-mgserviceprincipalapproleassignment>、`Get-MgAuditLogDirectoryAudit` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.reports/get-mgauditlogdirectoryaudit>、Entra 应用同意与权限文档 <https://learn.microsoft.com/en-us/entra/identity-platform/application-consent-experience>。版本：Microsoft Graph PowerShell SDK 2.x / Graph API v1.0；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：已授权的 Entra 租户只读审计。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[目录审计日志](目录审计日志.md)、[服务账户](服务账户.md)、[MFA与条件访问](MFA与条件访问.md)。

## 证据状态

证据状态：文档核对。命令、属性名与字段按 Microsoft Learn 官方文档核对，未连接真实租户或采集真实审计日志。
