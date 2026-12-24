# SAML 配置检查（B-IDN-10）

检查 Entra ID 与 AD FS 的 SAML 2.0 依赖方配置：签名证书与有效期、断言属性与名称 ID 格式、断言有效期、单点登录/单点退出地址。只读导出与字段核对，不轮换证书或修改信任关系。

适用系统与版本：Microsoft Entra ID、Windows Server 2016+ AD FS；Microsoft Graph PowerShell SDK 2.x、AD FS PowerShell 模块 ｜ 权限与前提：Entra 只读目录角色与 `Application.Read.All`；AD FS 本机管理员（读取信赖方信任与证书不需更改服务配置） ｜ 完整命令：`Get-MgApplication`、`Get-MgServicePrincipal`、`Get-AdfsRelyingPartyTrust`、`Get-AdfsCertificate`、`Get-AdfsProperties` ｜ 预期输出或字段样例：`SamlSingleSignOnSettings`、`KeyCredentials`、`SigningCertificate`、`NameIdentifierFormats`、`SAMLResponseSignature` ｜ 失败或空结果判据：`SamlSingleSignOnSettings` 为空说明该应用未启用 SAML；证书 `EndDateTime` 已过或缺少签名证书需按变更单处理 ｜ 对应事件与日志字段：Entra 审计 `Category=ApplicationManagement`、AD FS 审核事件（具体 `<EVENT_ID>` 写卡时核对）；断言字段 `NameID`、`NotBefore`、`NotOnOrAfter`、`Audience`、`InResponseTo` ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Microsoft Entra ID 作为 IdP 的 SAML 企业应用，以及 Windows Server 2016/2019/2022 AD FS 的信赖方信任（Relying Party Trust）。
- SAML 2.0 断言与协议字段按 OASIS SAML 2.0 Core / Bindings 规范；Entra 与 AD FS 的具体属性名称随版本变化，本卡把不确定的字段标为「写卡时核对」。
- 第三方 IdP（Okta、Keycloak 等）需按其元数据 XML 与审计接口核对，本卡命令不适用于其管理面。

## 权限与前提

- Entra 侧：`Application.Read.All`（读应用注册与服务主体属性），只读查询；导出目录 `<LOG_PATH>` 需当前会话可写。
- AD FS 侧：在 AD FS 服务器以管理员执行 `Get-AdfsRelyingPartyTrust`、`Get-AdfsCertificate`、`Get-AdfsProperties`，仅读取配置与证书公钥，不导出私钥。
- 占位符：`<APP_OBJECT_ID>`、`<SP_OBJECT_ID>`、`<ENTITY_ID>`、`<SAML_ENTITY_ID>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```powershell
# Entra ID：SAML 单点登录设置（含 RelayState、LogoutUrl）；需显式选择复杂属性。
Connect-MgGraph -TenantId <TENANT_ID> -Scopes "Application.Read.All"
Get-MgApplication -ApplicationId <APP_OBJECT_ID> -Property Id,DisplayName,SamlSingleSignOnSettings

# Entra ID：签名/加密凭证元数据（KeyCredentials 含 StartDateTime/EndDateTime/KeyId/Usage/Type）。
Get-MgApplication -ApplicationId <APP_OBJECT_ID> -Property KeyCredentials |
    Select-Object -ExpandProperty KeyCredentials |
    Select-Object KeyId,DisplayName,Type,Usage,StartDateTime,EndDateTime

# Entra ID：服务主体侧的 SAML 设置与声明映射。
Get-MgServicePrincipal -ServicePrincipalId <SP_OBJECT_ID> -Property Id,DisplayName,SamlSingleSignOnSettings,AccountEnabled

# AD FS：信赖方信任的签名证书、断言签名策略、名称 ID 格式与 ACS URL。
Import-Module ADFS
Get-AdfsRelyingPartyTrust -Identifier <ENTITY_ID> |
    Select-Object Identifier,Enabled,SigningCertificate,EncryptionCertificate,
        SAMLResponseSignature,NameIdentifierFormats,AssertionConsumerServiceURLs |
    Format-List

# AD FS：令牌签名证书清单与有效期；核对即将过期证书。
Get-AdfsCertificate -CertificateType Token-Signing |
    Select-Object CertificateType,IsPrimary,Thumbprint,NotBefore,NotAfter

# AD FS：全局属性（名称 ID 格式、联合服务标识等，具体属性名按版本核对）。
Get-AdfsProperties | Select-Object HostName,Identifier,SPONameIdFormat
```

断言离线核对（对已授权的测试断言或日志中的断言 XML，仅解码不签名验证）：

```powershell
# 从 Base64 编码的 SAML 响应/断言中读取有效期、受众、名称 ID 与签名节点。
[xml]$xml = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('<SAML_RESPONSE_BASE64>'))
$xml.SelectNodes('//*[local-name()="Assertion"]') | ForEach-Object {
    [pscustomobject]@{
        Issuer     = $_.Issuer.InnerText
        NameID     = $_.Subject.NameID.InnerText
        NameIDFormat = $_.Subject.NameID.Format
        NotBefore  = $_.Conditions.NotBefore
        NotOnOrAfter = $_.Conditions.NotOnOrAfter
        Audience   = ($_.Conditions.AudienceRestriction.Audience) -join ';'
        InResponseTo = $_.Subject.SubjectConfirmation.SubjectConfirmationData.InResponseTo
        Signed     = ($null -ne $_.SelectSingleNode('.//*[local-name()="Signature"]'))
    }
}
```

参数就地说明：`-Property` 显式选择 `SamlSingleSignOnSettings`、`KeyCredentials` 等复杂属性，否则默认返回不包含这些字段；`Get-AdfsRelyingPartyTrust -Identifier` 按信赖方实体 ID 精确查找；`Get-AdfsCertificate -CertificateType Token-Signing` 只列令牌签名证书；`SelectNodes` 用 `local-name()` 忽略 XML 命名空间前缀，便于跨 IdP 阅读断言结构。

## 预期输出或字段样例

合成样例（字段与格式示意，非真实证书或租户数据）：

```text
Id                                   DisplayName        SamlSingleSignOnSettings
00000000-0000-0000-0000-000000000001 <APP_NAME>         @{RelayState=; LogoutUrl=https://<APP_HOST>/logout}
```

```text
KeyId                                Type               Usage          StartDateTime        EndDateTime
11111111-1111-1111-1111-111111111111 X509Certificate    Signing        2026-01-01T00:00:00Z 2028-01-01T00:00:00Z
```

```text
Identifier              : https://<SP_ENTITY_ID>
Enabled                 : True
SAMLResponseSignature   : AssertionAndMessage
NameIdentifierFormats   : {urn:oasis:names:tc:SAML:2.0:nameid-format:persistent}
AssertionConsumerServiceURLs : {https://<APP_HOST>/saml/acs}
```

判读要点：
- 签名证书 `EndDateTime`/`NotAfter` 临近到期或已过期会造成联邦登录中断；同时存在多张 `Signing` 证书时核对是否处于轮换重叠期。
- `SAMLResponseSignature=AssertionOnly` 与 `AssertionAndMessage` 的安全边界不同；只签断言时响应外层可被篡改，需与信赖方要求一致。
- `NameIDFormat` 使用 `transient` 或 `emailAddress` 时，断言属性与下游账号映射需额外核对，避免标识符变动引发错配。
- `NotBefore`/`NotOnOrAfter` 的时钟偏斜窗口、`Audience` 与设计实体 ID、`InResponseTo` 与请求 ID 必须匹配；单点退出地址（`LogoutUrl` / `SingleLogoutService`）缺失会导致退出后会话仍有效。

## 失败或空结果判据

- `Get-MgApplication` 中 `SamlSingleSignOnSettings` 为 `null` → 该应用不是 SAML 单点登录配置（可能是 OIDC），改用 [OAuth应用配置](OAuth应用配置.md)。
- `Get-MgApplication -ApplicationId` 报 `Request_ResourceNotFound` → 误用 `AppId` 代替对象 `Id`，或应用已删除。
- `Import-Module ADFS` 报模块不存在 → 本机未安装 AD FS 角色；改到 AD FS 服务器执行或从联合服务器导出元数据 XML 核对。
- `Get-AdfsRelyingPartyTrust -Identifier <ENTITY_ID>` 返回空 → 实体 ID 与信赖方配置不一致，先执行 `Get-AdfsRelyingPartyTrust | Select-Object Identifier,DisplayName` 列出全部。
- `Get-AdfsProperties` 中 `SPONameIdFormat` 等属性不存在 → AD FS 版本差异，以 `Get-AdfsProperties | Format-List` 实际字段为准，不据此判定配置错误。
- 证书 `NotAfter` 已过期但服务仍运行 → 可能是备用签名证书生效，核对 `IsPrimary` 与信赖方信任中的 `SigningCertificate` 是否一致。

## 对应事件与日志字段

- Entra ID 审计日志（`<LOG_PATH>`）：`Category=ApplicationManagement`、`ActivityDisplayName`、`TargetResources`、`InitiatedBy`，用于核对 SAML 设置与证书变更；`<EVENT_ID>` 云端无 Windows 事件编号，写卡时核对具体显示名。
- AD FS：Windows 安全/AD FS 审核日志中的信赖方登录与配置变更记录（`<EVENT_ID>` 写卡时核对，按本机 AD FS 审核策略启用情况确认）；AD FS 事件日志路径与 Event ID 在不同版本差异较大，导出原始事件到 `<LOG_PATH>` 后按 `CorrelationId`/`ActivityId` 关联。
- 断言字段：`Issuer`、`NameID`、`NameID/@Format`、`Conditions/@NotBefore`、`Conditions/@NotOnOrAfter`、`Conditions/AudienceRestriction/Audience`、`SubjectConfirmationData/@InResponseTo`、`Signature`。

## 来源与许可

- 来源：Microsoft Learn，Entra SAML 单点登录文档 <https://learn.microsoft.com/en-us/entra/identity/saas-apps/tutorial-list>、`Get-MgApplication` <https://learn.microsoft.com/en-us/powershell/module/microsoft.graph.applications/get-mgapplication>、`Get-AdfsRelyingPartyTrust` <https://learn.microsoft.com/en-us/powershell/module/adfs/get-adfsrelyingpartytrust>、`Get-AdfsCertificate` <https://learn.microsoft.com/en-us/powershell/module/adfs/get-adfscertificate>；OASIS SAML 2.0 Core <https://docs.oasis-open.org/security/saml/v2.0/saml-core-2.0-os.pdf>。版本：Graph PowerShell SDK 2.x、Windows Server AD FS；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供、OASIS 规范按 OASIS 许可提供，仅作事实核对；适用条件：已授权租户与 AD FS 服务器只读检查。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[OAuth应用配置](OAuth应用配置.md)、[令牌撤销](令牌撤销.md)、[目录审计日志](目录审计日志.md)。

## 证据状态

证据状态：文档核对。命令与字段按 Microsoft Learn 与 SAML 2.0 规范核对，未连接真实租户或 AD FS 服务器，断言示例为合成结构。
