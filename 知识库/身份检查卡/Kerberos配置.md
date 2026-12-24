# Kerberos 配置与委托检查（B-IDN-02）

适用系统与版本：Windows Server 2016/2019/2022/2025 Active Directory；PowerShell 5.1/7.x + RSAT `ActiveDirectory`/`GroupPolicy` 模块；客户端 Windows 10/11（`klist`、`w32tm`）｜ 权限与前提：域只读查询权限；读取 `msDS-AllowedToActOnBehalfOfOtherIdentity` 等属性需目录读权限，读取 GPO 报告需对 SYSVOL/GPO 有读权限；时钟同步检查只需网络可达 DC 的 NTP/时间服务 ｜ 完整命令：`Get-ADUser -Filter {TrustedForDelegation -eq $true -or msDS-AllowedToDelegateTo -like '*'} -Properties TrustedForDelegation,msDS-AllowedToDelegateTo,ServicePrincipalName,UserAccountControl`、`Get-GPOReport -Name 'Default Domain Policy' -ReportType Xml -Path <GPO_REPORT_XML>`、`w32tm /query /status` ｜ 预期输出或字段样例：`TrustedForDelegation=True`、`msDS-AllowedToDelegateTo=HTTP/<TARGET_HOST>`、`TrustAttributes`、`MaxClockSkew`、`Encryption Type: AES-256-CTS-HMAC-SHA1-96` ｜ 失败或空结果判据：无约束/约束/RBCD 查询全空说明未配置委托或当前权限不足；DES-only 属性命中（`UAC` 含 `0x200000`）表示仅 DES 的旧配置；时钟偏差超过 `MaxClockSkew`（默认 5 分钟）会导致 4771 失败，需区分网络阻断与认证失败 ｜ 对应事件与日志字段：DC Security 4768（TGT 请求/签发，含 `Encryption Type`）、4769（服务票据请求）、4770（服务票据续订）、4771（预认证失败，含 `Status`/`Failure Code`）、4772（TGT 续订失败）、5136（委托属性修改）；字段 `TargetUserName`、`ServiceName`、`IpAddress`、`Status`；`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：RFC 4120（IETF Trust）、Microsoft Kerberos 委派与 Windows LAPS/Schannel 相关文档、库内身份命令卡（本库原创 MIT）｜ 证据状态：文档核对

Kerberos 攻击面与查询对照见库内 [委派查询](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/委派查询.md)、[Kerberos基础](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/Kerberos基础.md) 与 [Kerberos攻击族](../身份权限/凭据获取与身份攻击/Kerberos攻击族/README.md)。

## 适用系统与版本

- Windows Server 2016 及以上 AD；Kerberos 策略（最长服务票证寿命、最长用户票证寿命、最长续订寿命、最大时钟偏差）位于 `Default Domain Policy → 计算机配置 → Windows 设置 → 安全设置 → 账户策略 → Kerberos 策略`。
- 委托形态分三类：无约束委托（`userAccountControl` 的 `TRUSTED_FOR_DELEGATION = 0x80000`）、基于服务的约束委托 S4U2Proxy（`msDS-AllowedToDelegateTo`，且需 `TRUSTED_TO_AUTH_FOR_DELEGATION = 0x1000000` 才支持 S4U2Self 协议转换）、基于资源的约束委托 RBCD（在目标对象的 `msDS-AllowedToActOnBehalfOfOtherIdentity` 上配置允许发言人）。
- AES 支持核对：`UAC` 中 `USE_DES_KEY_ONLY = 0x200000`（十进制 2097152）表示账户仅允许 DES，`klist tickets` 中若出现 `DES-CBC-MD5`/`DES-CBC-CRC` 或大量 `RC4-HMAC` 需列入升级清单；Windows Server 2022/2025 与 AES 加密支持 conditions 以目标版本文档为准。
- 时钟同步：Kerberos 依赖 KDC/客户端时间一致，域内默认最大偏差 5 分钟（以本域 GPO 为准）。

## 权限与前提

- 查询委托属性与 SPN 需对目录对象具备读权限；`Get-GPOReport` 需能读取 GPO 对象与 SYSVOL 中的策略文件；事件日志读取需「事件日志读取者」或管理员权限。
- 查询只读取配置与票据缓存元数据，不申请高权限服务票据、不修改 `msDS-AllowedToActOnBehalfOfOtherIdentity`、不重置任何账户口令。
- `klist tickets` 只显示当前用户会话缓存，须在已获授权的管理主机上查看；不要在通用日志或正式卡中写入票据值。

## 完整命令

### 1. 委托配置清单（无约束、约束、RBCD）

```powershell
Import-Module ActiveDirectory
# 无约束委托（TRUSTED_FOR_DELEGATION 或 TrustedForDelegation=True）与约束委托目标列表
Get-ADUser -Filter {TrustedForDelegation -eq $true -or msDS-AllowedToDelegateTo -like '*'} `
  -Properties TrustedForDelegation,msDS-AllowedToDelegateTo,ServicePrincipalName,UserAccountControl |
  Select-Object SamAccountName,Enabled,TrustedForDelegation,msDS-AllowedToDelegateTo,
                ServicePrincipalName,@{n='UAC';e={'0x{0:X}' -f $_.UserAccountControl}}

Get-ADComputer -Filter {TrustedForDelegation -eq $true -or msDS-AllowedToDelegateTo -like '*'} `
  -Properties TrustedForDelegation,msDS-AllowedToDelegateTo,ServicePrincipalName |
  Select-Object Name,Enabled,TrustedForDelegation,msDS-AllowedToDelegateTo

# RBCD：目标对象上出现 msDS-AllowedToActOnBehalfOfOtherIdentity 即存在资源约束委托
Get-ADComputer -Filter {msDS-AllowedToActOnBehalfOfOtherIdentity -ne $null} `
  -Properties msDS-AllowedToActOnBehalfOfOtherIdentity | Select-Object Name,Enabled
```

### 2. RBCD 安全描述符展开与 DES-only/协议转换标记

```powershell
# 展开指定主机的 RBCD 允许发言人 SID（只读）；属性为字节数组形式的自相对安全描述符
$rbcd = (Get-ADComputer '<TARGET_HOST>' -Properties msDS-AllowedToActOnBehalfOfOtherIdentity).'msDS-AllowedToActOnBehalfOfOtherIdentity'
if ($rbcd) {
  $sd = [System.Security.AccessControl.RawSecurityDescriptor]::new($rbcd, 0)
  $sd.DiscretionaryAcl | Select-Object SecurityIdentifier,AccessMask,AceType
}

# UAC 位过滤：2097152=0x200000(USE_DES_KEY_ONLY)，16777216=0x1000000(TRUSTED_TO_AUTH_FOR_DELEGATION)
Get-ADUser -LDAPFilter '(userAccountControl:1.2.840.113556.1.4.803:=2097152)' `
  -Properties UserAccountControl | Select-Object SamAccountName,@{n='UAC';e={'0x{0:X}' -f $_.UserAccountControl}}
Get-ADUser -LDAPFilter '(userAccountControl:1.2.840.113556.1.4.803:=16777216)' `
  -Properties UserAccountControl | Select-Object SamAccountName,@{n='UAC';e={'0x{0:X}' -f $_.UserAccountControl}}
```

### 3. SPN 重复与 Kerberos 策略

```powershell
# 查找重复 SPN：同一 SPN 出现在多个主体上会导致服务票据签发异常
Get-ADObject -Filter {servicePrincipalName -like '*'} -Properties servicePrincipalName |
  ForEach-Object {
    $obj = $_
    foreach ($spn in $obj.servicePrincipalName) {
      [pscustomobject]@{ SPN = $spn; Object = $obj.Name; DN = $obj.DistinguishedName }
    }
  } | Group-Object SPN | Where-Object { $_.Count -gt 1 } |
  Select-Object Name,Count,Group

# Kerberos 策略导出为 XML 后检索字段名（元素名以本域 GPO Report 实际输出为准，写卡时核对）
Import-Module GroupPolicy
Get-GPOReport -Name 'Default Domain Policy' -ReportType Xml -Path <GPO_REPORT_XML>
Select-String -Path <GPO_REPORT_XML> -Pattern 'MaxTicketAge|MaxServiceTicketAge|MaxRenewAge|MaxClockSkew'
```

### 4. 时钟同步与票据加密类型

```powershell
# 查看时间源、同步状态与上次同步时间；/query /peers 列出配置的时间源
w32tm /query /status
w32tm /query /peers
w32tm /stripchart /computer:<DC_HOST> /samples:3 /dataonly

# 查看当前会话 Kerberos 票据的加密类型与到期时间（不输出票据值）
klist tickets
```

### 5. 票据请求与失败事件

```powershell
# 在 DC 上读取 Kerberos 服务票据事件；4768/4769/4770 为成功类，4771/4772 为失败类
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4768,4769,4770,4771,4772} -MaxEvents 50 |
  Select-Object TimeCreated,Id,ProviderName,Message

# 统计近期失败事件按 Status 分组（字段名以目标系统 XML 为准）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4771} -MaxEvents 200 |
  ForEach-Object { [xml]$_.ToXml() } |
  ForEach-Object { $_.Event.EventData.Data | Where-Object Name -match 'Status|FailureCode' } |
  Group-Object '#text' | Select-Object Name,Count
```

参数就地说明：`-LDAPFilter` 使用 AD 位掩码匹配规则 `1.2.840.113556.1.4.803`（按位与）；`w32tm /stripchart /samples:3 /dataonly` 只输出 3 次时间差样本；`Get-WinEvent -FilterHashtable` 按事件 ID 在通道侧过滤。

## 预期输出或字段样例

- 无约束/约束委托合成输出：`SamAccountName=<SVC_WEB>; TrustedForDelegation=False; msDS-AllowedToDelegateTo={HTTP/<TARGET_HOST>, CIFS/<FILE_HOST>}; UAC=0x1000000`。
- RBCD 展开合成输出：`SecurityIdentifier=S-1-5-21-<DOMAIN_SID>-<RID>; AccessMask=16; AceType=AccessAllowed`（`AccessMask=16` 对应 `ADS_RIGHT_DS_CREATE_CHILD`，具体权限解释结合 AD 权限常量写卡时核对）。
- UAC 过滤合成输出：`SamAccountName=<LEGACY_SVC>; UAC=0x200200`（含 `0x200000` DES-only，需迁移）。
- 时钟合成输出：`Last Successful Sync Time: <TIMESTAMP>`、`Source: <DC_HOST>`、`Current Time-zone: <TZ>`；`w32tm /stripchart` 偏差应在域 `MaxClockSkew` 内。
- `klist tickets` 合成字段：`Server: krbtgt/<DOMAIN>@<DOMAIN>`、`KerbTicket Encryption Type: AES-256-CTS-HMAC-SHA1-96`、`End Time: <TIMESTAMP>`。

## 失败或空结果判据

- **委托查询全空**：可能确实未配置委托，也可能目录读权限不足或筛选属性名在旧版 AD 不存在；先用 `Get-ADUser -Identity <USER> -Properties *` 核对属性是否存在，再决定是否记为「未配置」。
- **RBCD 属性解析失败（类型转换错误）**：`msDS-AllowedToActOnBehalfOfOtherIdentity` 为空或该对象未扩展 schema；空值已由 `if ($rbcd)` 分支处理，解析报错时核对目标林功能级别与返回字节长度。
- **`Get-GPOReport` 无 Kerberos 字段**：策略未在 Default Domain Policy 显式配置时 XML 中可能不出现这些元素，表示使用系统默认（如 `MaxClockSkew` 默认 5 分钟）；核对本域实际链接的 GPO，不以缺字段判为「未限制」。
- **w32tm 报 `The computer did not resync because no time data was available`**：时间源不可达、UDP 123 被阻断或域层次结构异常；先测 `<DC_HOST>` 时间服务连通性，不把同步失败归因于 Kerberos 策略。
- **4771 失败**：`Status` 字段需结合 Kerberos 错误码核对（如时钟偏差、预认证失败、账户禁用、SPN 未知）；不要仅凭事件数判为口令喷洒或时钟问题。
- **RC4-HMAC 票据**：出现 RC4 不一定是 DES-only，需核对账户 `msDS-SupportedEncryptionTypes` 与域 KDC 配置后再制定 AES 迁移计划。

## 对应事件与日志字段

- DC Security 日志 `<LOG_PATH>`：事件 ID `4768`（Kerberos 身份验证服务请求 TGT；含 `Encryption Type`、`Certificates`、`Result Code`）、`4769`（Kerberos 服务服务票证请求；含 `ServiceName`、`Ticket Encryption Type`）、`4770`（续订服务票证）、`4771`（预认证失败；含 `Status`/`Failure Code`）、`4772`（TGT 续订失败）、`5136`（目录对象修改，可覆盖 `msDS-AllowedToDelegateTo`、`msDS-AllowedToActOnBehalfOfOtherIdentity`、`userAccountControl`）。具体字段名称随 Windows Server 版本核对。
- 关键字段：`TargetUserName`、`TargetDomainName`、`ServiceName`、`IpAddress`、`IpPort`、`Status`、`FailureCode`、`TicketEncryptionType`、`EncryptionType`、`ObjectDN`、`AttributeLDAPDisplayName`。
- 时间服务日志：Windows 时间服务位于 `事件查看器 → 应用程序和服务日志 → Microsoft → Windows → Time-Service`，事件 ID 写卡时核对；域控与成员主机均需采集以定位双向偏差。
- 占位符：`<DC_HOST>`、`<DOMAIN>`、`<TARGET_HOST>`、`<USER>`、`<GPO_REPORT_XML>`、`<EVENT_ID>`、`<LOG_PATH>`。

## 来源与许可

- RFC 4120 The Kerberos Network Authentication Service (V5)（IETF），https://www.rfc-editor.org/rfc/rfc4120 ；版本：2005；取得时间 2026-12-24；许可：IETF Trust 文档许可；适用条件：Kerberos 票证、预认证与时钟偏差机制。
- Microsoft Docs: Kerberos Delegation / Constrained Delegation / Resource-Based Constrained Delegation（Microsoft），https://learn.microsoft.com/windows-server/security/kerberos/kerberos-constrained-delegation-overview ；版本：Windows Server 2016+ 文档，写卡时核对细节；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：无约束/约束/RBCD 的配置属性与前提。
- Microsoft Docs: Windows Time Service Tools and Settings（`w32tm`），https://learn.microsoft.com/windows-server/nettime/windows-time-service-tools-and-settings ；版本：写卡时核对；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：域内时间同步诊断。
- 本库既有命令卡 [委派查询](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/委派查询.md) 与 [Kerberos基础](../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/Kerberos基础.md)；许可：本库原创内容 MIT；适用条件：对照查询口径与检测映射。

## 证据状态

证据状态：文档核对

命令依据 RFC 与 Microsoft 文档整理，未连接真实域控、未导出 GPO、未读取真实 Kerberos 事件；示例输出为合成示意。
