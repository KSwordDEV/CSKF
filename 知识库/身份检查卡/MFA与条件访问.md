# MFA 与认证策略检查（B-IDN-12）

核对用户 MFA 注册方法、条件访问策略覆盖与例外、遗留认证协议使用与强制 MFA 的实际登录结果。只读查询，不修改策略或用户认证方法。

适用系统与版本：Microsoft Entra ID；Microsoft Graph PowerShell SDK 2.x（`Microsoft.Graph.Identity.SignIns`、`Microsoft.Graph.Users.AuthenticationMethod`、`Microsoft.Graph.Reports`）｜ 权限与前提：只读目录角色与 `Policy.Read.All`、`UserAuthenticationMethod.Read.All`、`AuditLog.Read.All` ｜ 完整命令：`Get-MgIdentityConditionalAccessPolicy`、`Get-MgUserAuthenticationMethod`、`Get-MgAuditLogSignIn`、`Get-MgDomain`、`Get-MgDomainFederationConfiguration` ｜ 预期输出或字段样例：`State`、`GrantControls.BuiltInControls`、`Conditions.Users.ExcludeUsers`、`AuthenticationRequirement`、`ClientAppUsed` ｜ 失败或空结果判据：策略为空说明未启用条件访问而非「已豁免」；登录日志为空先核对 `AuditLog.Read.All` 与保留期 ｜ 对应事件与日志字段：Entra 登录日志 `AuthenticationRequirement`、`ConditionalAccessStatus`、`Status.ErrorCode`、`CorrelationId`；AD 域控 4625/4768 ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Microsoft Entra ID 条件访问（Conditional Access）、每用户 MFA 与认证方法；Graph PowerShell SDK 2.x。
- 旧 `MSOnline` 模块的 `Get-MsolUser` 可查遗留每用户 MFA 状态，但 MSOnline 已退役，新环境以认证方法与条件访问策略为准。
- 免费版租户不具备条件访问功能，命令可能报权限或许可错误；按租户许可核对。

## 权限与前提

- 读策略需 `Policy.Read.All`；读用户认证方法需 `UserAuthenticationMethod.Read.All` 或 `UserAuthenticationMethod.ReadWrite.All`（存在更宽权限时不建议为了只读而申领写权限）；读登录日志需 `AuditLog.Read.All`。
- 只读检查：不执行 `Update-MgIdentityConditionalAccessPolicy`、`Update-MgUserAuthenticationMethod` 或禁用账户。
- 占位符：`<USER>`、`<GROUP_ID>`、`<POLICY_ID>`、`<DOMAIN>`、`<UTC_TIME>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```powershell
# 0) 连接并声明只读权限。
Connect-MgGraph -TenantId <TENANT_ID> -Scopes "Policy.Read.All","UserAuthenticationMethod.Read.All","AuditLog.Read.All","Directory.Read.All"

# 1) 条件访问策略清单：State 为 enabled / disabled / enabledForReportingButNotEnforced。
Get-MgIdentityConditionalAccessPolicy -All |
    Select-Object Id,DisplayName,State,CreatedDateTime,ModifiedDateTime,
        @{n='IncludeUsers';e={$_.Conditions.Users.IncludeUsers -join ';'}},
        @{n='ExcludeUsers';e={$_.Conditions.Users.ExcludeUsers -join ';'}},
        @{n='ExcludeGroups';e={$_.Conditions.Users.ExcludeGroups -join ';'}},
        @{n='GrantControls';e={$_.GrantControls.BuiltInControls -join ';'}},
        @{n='Apps';e={$_.Conditions.Applications.IncludeApplications -join ';'}} |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <LOG_PATH> 'ca_policies.csv')

# 2) 找出未启用、仅报告模式或带排除项的例外策略。
Get-MgIdentityConditionalAccessPolicy -All |
    Where-Object { $_.State -ne 'enabled' -or $_.Conditions.Users.ExcludeUsers.Count -gt 0 -or $_.Conditions.Users.ExcludeGroups.Count -gt 0 } |
    Select-Object Id,DisplayName,State,Conditions,GrantControls

# 3) 单用户已注册的认证方法（不含密码哈希或密钥材料，仅方法类型与元数据）。
Get-MgUserAuthenticationMethod -UserId <USER> -All |
    Select-Object Id,AdditionalProperties,
        @{n='MethodType';e={$_.AdditionalProperties['@odata.type']}}

# 4) 近期登录日志：按客户端与认证强度汇总，识别遗留协议与单因素登录。
Get-MgAuditLogSignIn -All -Filter "createdDateTime ge <UTC_TIME>" |
    Group-Object ClientAppUsed,AuthenticationRequirement,ConditionalAccessStatus |
    Select-Object Count,Name | Sort-Object Count -Descending

# 5) 关注 IMAP4/POP3/ActiveSync 与失败登录记录，核对是否被条件访问拦截。
Get-MgAuditLogSignIn -All -Filter "createdDateTime ge <UTC_TIME>" |
    Where-Object { $_.ClientAppUsed -in @('IMAP4','POP3','Exchange ActiveSync','Other','Unknown') -or $_.ConditionalAccessStatus -eq 'failure' } |
    Select-Object CreatedDateTime,UserPrincipalName,AppDisplayName,ClientAppUsed,
        AuthenticationRequirement,ConditionalAccessStatus,IpAddress,Status

# 6) 域联邦配置：核对是否允许遗留认证或需要额外的登录策略。
Get-MgDomain -All | Select-Object Id,IsDefault,AuthenticationType
Get-MgDomainFederationConfiguration -DomainId <DOMAIN> |
    Select-Object IssuerUri,SignInEndpoint,ActiveSignInUri,PassiveSignInUri,SigningCertificateUpdateStatus
```

参数就地说明：`Get-MgIdentityConditionalAccessPolicy -All` 读取全部策略对象，`State=enabledForReportingButNotEnforced` 表示只报告不阻断；`GrantControls.BuiltInControls` 常见值为 `mfa`、`block`、`requireCompliantDevice`、`passwordChange`；`Conditions.Users.ExcludeUsers/ExcludeGroups` 是例外账户与组的入口；`Filter "createdDateTime ge <UTC_TIME>"` 使用 ISO 8601 UTC 时间字符串，减少拉取量；`Get-MgUserAuthenticationMethod` 的 `@odata.type` 标识方法类型（如 `microsoft.graph.microsoftAuthenticatorAuthenticationMethod`、`microsoft.graph.fido2AuthenticationMethod`）。

## 预期输出或字段样例

```text
Id                                   DisplayName                 State     ExcludeGroups   GrantControls
00000000-0000-0000-0000-000000000001 Require MFA for all users   enabled   <GROUP_ID>      mfa
00000000-0000-0000-0000-000000000002 Block legacy auth           enabled                   block
```

```text
Count  Name
4120   Browser, multiFactorAuthentication, success
  37   IMAP4, singleFactorAuthentication, failure
   3   Exchange ActiveSync, singleFactorAuthentication, success
```

```text
AdditionalProperties
{[@odata.type, microsoft.graph.microsoftAuthenticatorAuthenticationMethod]}
{[@odata.type, microsoft.graph.fido2AuthenticationMethod]}
```

判读要点：
- 全租户策略 `State` 非 `enabled`，或 `ExcludeUsers`/`ExcludeGroups` 含特权账号与未受控组，会形成 MFA 覆盖缺口；例外应有期限与审批记录。
- 登录日志出现 `ClientAppUsed=IMAP4/POP3/Exchange ActiveSync` 且 `ConditionalAccessStatus=success`、`AuthenticationRequirement=singleFactorAuthentication`，说明遗留协议仍可绕过 MFA。
- 用户仅注册 `microsoft.graph.password` 或无任何强认证方法，依赖条件访问策略引导注册；应核对策略是否覆盖其所在组。
- `AuthenticationRequirement=multiFactorAuthentication` 与 `ConditionalAccessStatus=success` 同时出现才表明该次登录满足 MFA；仅前者为策略要求、后者失败表示被拦截。

## 失败或空结果判据

- `Get-MgIdentityConditionalAccessPolicy` 报 `Authorization_RequestDenied` → 缺少 `Policy.Read.All` 或租户无条件访问许可；核对 `Get-MgContext` 与租户许可证。
- 策略列表为空 → 租户未配置条件访问，不等同于「所有用户已启用 MFA」；需继续按用户认证方法与登录日志核对。
- `Get-MgUserAuthenticationMethod` 报 `403` → 权限不足或目标用户无权读取；若仅能读自身方法，改用具备 `UserAuthenticationMethod.Read.All` 的只读主体。
- `Get-MgAuditLogSignIn` 返回空 → 缺少 `AuditLog.Read.All`、时间窗过窄或日志超出保留期；扩大 `<UTC_TIME>` 或核对导出配置，不把空结果写作「无异常登录」。
- `Get-MgDomainFederationConfiguration` 返回空 → 域为托管（`AuthenticationType=Managed`）而非联合，属正常情况；跳过联邦项检查。
- 旧文档中的 `Get-MsolUser | Where-Object { $_.StrongPasswordRequired }` 属于退役模块写法，不与 Graph 认证方法结果混用。

## 对应事件与日志字段

- Entra 登录日志（导出至 `<LOG_PATH>`）：`CreatedDateTime`、`UserPrincipalName`、`AppDisplayName`、`ClientAppUsed`、`AuthenticationRequirement`、`ConditionalAccessStatus`、`AuthenticationDetails`、`Status.ErrorCode`、`CorrelationId`、`SessionId`、`IpAddress`、`Location`。
- Entra 审计日志：条件访问策略与认证方法变更的 `Category=PolicyManagement`/`UserManagement`、`ActivityDisplayName`、`InitiatedBy`、`TargetResources`；具体 `<EVENT_ID>` 云端无 Windows 事件编号，显示名写卡时核对。
- Windows 安全日志：`<EVENT_ID>` 4625（登录失败，字段 `TargetUserName`、`FailureReason`、`Status`、`SubStatus`、`IpAddress`）、4768（TGT 请求）、4769（服务票据请求），用于域内账户与遗留协议对照。

## 来源与许可

- 来源：Microsoft Learn，条件访问策略资源与 cmdlet <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.identity.signins/get-mgidentityconditionalaccesspolicy>、`Get-MgUserAuthenticationMethod` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.users.authenticationmethod/get-mguserauthenticationmethod>、登录日志资源 `signIn` <https://learn.microsoft.com/en-us/graph/api/resources/signin>、Entra MFA 与遗留认证文档 <https://learn.microsoft.com/en-us/entra/identity/authentication/concept-mfa-howitworks>。版本：Microsoft Graph PowerShell SDK 2.x / Graph API v1.0；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：已授权租户只读审计。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[令牌撤销](令牌撤销.md)、[目录审计日志](目录审计日志.md)、[身份攻击规则](身份攻击规则.md)。

## 证据状态

证据状态：文档核对。cmdlet、字段与判据按 Microsoft Learn 官方文档核对，未连接真实租户或采集真实登录日志。
