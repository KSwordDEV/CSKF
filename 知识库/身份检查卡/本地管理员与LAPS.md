# 本地管理员与 LAPS（B-IDN-07）

适用系统与版本：Windows 10/11、Windows Server 2019/2022/2025，Windows LAPS（内置）与旧版 Microsoft LAPS；PowerShell 5.1/7.x + RSAT `ActiveDirectory`/`LAPS` 模块 ｜ 权限与前提：本机读取本地组需普通用户或管理员；域内读取 `ms-Mcs-AdmPwdExpirationTime` 需相应 AD 读权限，读取密码明文仅授予授权的 LAPS 密码读取组；事件日志读取需事件日志读取者权限；默认只读核对，不触发轮换或读取明文口令 ｜ 完整命令：`Get-LocalGroupMember -Group 'Administrators' | Select-Object Name,SID,ObjectClass,PrincipalSource`、`Get-ADComputer -Filter * -Properties ms-Mcs-AdmPwdExpirationTime | Select-Object Name,ms-Mcs-AdmPwdExpirationTime`、`Get-LapsADPassword -Identity <HOSTNAME>`、`Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-LAPS/Operational'}` ｜ 预期输出或字段样例：`Administrators` 成员仅含内置 Administrator 与授权管理组；`ms-Mcs-AdmPwdExpirationTime` 非空的计算机占比与轮换周期一致；LAPS 操作日志 `10003`（策略处理开始）、`10004`（成功）、`10005`（失败）、`10021`（AD 备份策略）、`10022`（Entra ID 备份策略）、`10023`（旧版 LAPS 策略） ｜ 失败或空结果判据：`ms-Mcs-AdmPwdExpirationTime` 全空需核对 GPO 是否已部署、Windows LAPS/旧版 LAPS 是否安装与策略源（10021/10022/10023）；本地管理员出现普通域用户或非授权组需核对受限组策略与组织例外；`Get-LapsADPassword` 报权限不足说明当前主体不在密码读取 ACL 中，不能判为 LAPS 未部署 ｜ 对应事件与日志字段：`Microsoft-Windows-LAPS/Operational` 的 10003/10004/10005/10021/10022/10023 等（库内 Microsoft 文档确认），DC Security 5136（`ms-Mcs-AdmPwd`/`ms-Mcs-AdmPwdExpirationTime` 修改）、4662（读取受保护属性，需目录服务访问审核）、4732（加入本地 Administrators）；`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：Microsoft Windows LAPS 文档与事件日志说明（库内固定原文，Microsoft 文档许可）、库内 LAPS 与 gMSA 原文｜ 证据状态：文档核对

部署机制与事件说明见库内 [LAPS与gMSA](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/README.md)、[LAPS 管理事件日志](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md) 与 [LAPS 策略设置](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/域内持久化/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-policy-settings.md)。

## 适用系统与版本

- 本地管理员：Windows 内置 `Administrators`（SID `S-1-5-32-544`）与 `net localgroup Administrators` / `Get-LocalGroupMember`；域内统一收敛通过 Group Policy 受限组（Restricted Groups）或组策略首选项本地组，域控上无本地 SAM 账户概念，需按主机类型区分。
- Windows LAPS（Windows 10/11 与 Server 2019+ 内置功能）与旧版 Microsoft LAPS（单独安装 MSI/LAPS 模块）：两者均使用 AD 属性 `ms-Mcs-AdmPwd`（密码字段，可能被加密或受 DACL 保护）与 `ms-Mcs-AdmPwdExpirationTime`（到期时间）；Windows LAPS 的密码加密、DPAPI/密钥托管、Entra ID 备份与额外属性按目标版本文档核对。
- `LAPS` PowerShell 模块中的 `Get-LapsADPassword`（AD 备份）、`Get-LapsAADPassword`（Entra ID 备份）可在授权时读取状态；`-AsPlainText` 会输出明文口令，仅用于经批准的应急取用且严禁写入日志或正式卡。
- 审计要点：每台域加入主机是否启用 LAPS、密码是否按策略周期轮换、谁有权读取密码、本地 Administrators 是否仅含预期主体、内置 Administrator 是否启用且受 LAPS 管理。

## 权限与前提

- 本地组查询在目标主机执行；跨域批量只读查询需要 AD 读取权限与 WinRM/远程 PowerShell 授权（如 `Invoke-Command`，本卡只在明确授权的 `<HOSTNAME>` 列表上使用）。
- 默认只读：`Get-LapsADPassword` 不附加 `-AsPlainText` 时获取状态与到期信息；如组织要求连状态也不读取，则仅统计 `ms-Mcs-AdmPwdExpirationTime` 非空比例。
- 任何 LAPS 密码读取、重置（`Reset-LapsPassword`）或 schema/ACL 变更均属敏感操作，须单独授权与留痕，不属于本检查命令范围。
- 输出可能暴露本地管理员组成与密码读取主体，保存到受控本地目录；示例全用占位符。

## 完整命令

### 1. 本地 Administrators 成员核对

```powershell
# 本机；-Group 可用名称或 SID 'S-1-5-32-544'；PrincipalSource 区分 Local/MicrosoftAccount/AD/AzureAD
Get-LocalGroupMember -Group 'Administrators' | Select-Object Name,SID,ObjectClass,PrincipalSource

# 内置 Administrator 状态（是否启用、口令上次设置时间）
Get-LocalUser -Name 'Administrator' | Select-Object Name,Enabled,PasswordLastSet,PasswordExpires

# 已授权的远程主机集合（需 WinRM 与相应权限；只读执行）
Invoke-Command -ComputerName <HOSTNAME> -ScriptBlock {
  Get-LocalGroupMember -Group 'S-1-5-32-544' | Select-Object Name,SID,ObjectClass,PrincipalSource
} | Select-Object PSComputerName,Name,SID,ObjectClass,PrincipalSource
```

### 2. LAPS 部署覆盖与到期时间统计

```powershell
Import-Module ActiveDirectory
# 只读核对 AD 备份的到期时间，不读取或输出 ms-Mcs-AdmPwd 口令内容
Get-ADComputer -Filter * -Properties ms-Mcs-AdmPwdExpirationTime |
  Select-Object Name,Enabled,ms-Mcs-AdmPwdExpirationTime,
    @{n='HasExpiration';e={[bool]$_.'ms-Mcs-AdmPwdExpirationTime'}} |
  Export-Csv -Path <LAPS_COVERAGE_CSV> -NoTypeInformation -Encoding UTF8

# 汇总覆盖率与即将过期数量（示例阈值 7 天，按组织策略调整）
$all = Get-ADComputer -Filter * -Properties ms-Mcs-AdmPwdExpirationTime
$covered = @($all | Where-Object { $_.'ms-Mcs-AdmPwdExpirationTime' })
"total=$($all.Count) covered=$($covered.Count)"
```

### 3. LAPS 密码读取权限核对（仅查 ACL）

```powershell
# 获取密码属性的 schemaIDGUID，用于识别针对该属性的 ObjectAceType
$schemaDN = (Get-ADRootDSE).SchemaNamingContext
$pwdGuid = (Get-ADObject -Identity "CN=ms-Mcs-AdmPwd,$schemaDN" -Properties schemaIDGUID).schemaIDGUID
if ($pwdGuid) { 'ms-Mcs-AdmPwd schemaIDGUID=' + $pwdGuid }

# 查看指定主机 AD 对象 ACL 中具备读取/写入该属性的主体
$computer = Get-ADComputer '<HOSTNAME>'
(Get-Acl "AD:$($computer.DistinguishedName)").Access |
  Where-Object { $_.AccessControlType -eq 'Allow' -and
    ($_.ObjectAceType -eq $pwdGuid -or $_.ActiveDirectoryRights -match 'ReadProperty|WriteProperty|GenericAll') } |
  Select-Object IdentityReference,ActiveDirectoryRights,AccessControlType,ObjectAceType

# 授权应急时才调用；不带 -AsPlainText 只返回状态与到期信息
Import-Module LAPS
Get-LapsADPassword -Identity '<HOSTNAME>'
```

### 4. 策略来源与 Windows LAPS 事件日志

```powershell
# 从 GPO 报告定位 LAPS 策略（密码长度、年龄、备份目录、加密等）
Import-Module GroupPolicy
Get-GPOReport -All -ReportType Xml -Path <GPO_REPORT_DIR>
Select-String -Path '<GPO_REPORT_DIR>\*.xml' -Pattern 'LAPS|ms-Mcs-AdmPwd|BackupDirectory|PasswordAge|AdministratorAccountName'

# 目标主机读取 Windows LAPS 专用操作日志（10003/10004/10005/10021/10022/10023）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-LAPS/Operational'} -MaxEvents 50 |
  Select-Object TimeCreated,Id,LevelDisplayName,Message
```

参数就地说明：`Get-ADComputer -Filter * -Properties ms-Mcs-AdmPwdExpirationTime` 只取到期时间字段，避免触碰密码字段；`Get-Acl "AD:<DN>"` 读取对象 DACL；`Get-GPOReport -All -ReportType Xml` 与 `Select-String` 定位策略节点，具体元素名以目标版本输出核对。

## 预期输出或字段样例

- 本地管理员合成输出：`Name=BUILTIN\Administrator; SID=S-1-5-32-500; ObjectClass=User; PrincipalSource=Local`、`Name=<DOMAIN>\<MANAGED_LOCAL_ADMINS>; SID=<DOMAIN_SID>-<RID>; ObjectClass=Group; PrincipalSource=ActiveDirectory`。
- 覆盖率合成输出：`total=1200 covered=1184`；未覆盖的 16 台主机应逐台核对是否为 Windows LAPS 未部署、策略未链接或 AD 备份被禁用（如仅 Entra ID 备份时 AD 属性为空，10022 事件可佐证）。
- ACL 合成输出：`IdentityReference=<DOMAIN>\<LAPS_READERS>; ActiveDirectoryRights=ExtendedRight; ObjectAceType=<PWD_GUID>`；出现 `Domain Users` 或低权限组对该属性有读权限属于高风险配置。
- 事件合成字段（库内 Microsoft 文档确认）：`Id=10003`（`LAPS policy processing is now starting.`）、`Id=10004`（`LAPS policy processing succeeded.`）、`Id=10005`（`LAPS policy processing failed with the error code below. Error code: <HEX>`）、`Id=10021`（`Backup directory: Active Directory`）、`Id=10022`（Entra ID 备份）、`Id=10023`（旧版 LAPS 策略）。

## 失败或空结果判据

- **`ms-Mcs-AdmPwdExpirationTime` 全空**：先看 LAPS 事件 10021（AD 备份）/10022（Entra ID 备份）/10023（旧版策略）与 GPO 报告；若策略仅备份到 Entra ID，AD 属性为空属预期，改用 `Get-LapsAADPassword` 或 Entra 侧审计；若 10005 频繁失败，按错误码排查权限、schema 或策略冲突。
- **`Get-LapsADPassword` 报访问被拒**：当前主体不在密码读取 ACL 中，属权限控制生效，不与「LAPS 未部署」混淆；使用受控的授权读取组或按变更流程申请一次性授权。
- **`Get-LocalGroupMember` 本地组为空或报 `The group name could not be found`**：核对组名/SID（域控无本地 SAM Administrators 组，使用 `S-1-5-32-544` 时按主机类型解释）；远程执行失败先测 WinRM 连通性。
- **本地管理员出现域用户或普通组**：先核对是否由 GPO 受限组/首选项下发及是否存在授权例外（如运维跳板组），再按变更流程收敛；不要直接删除成员。
- **10003 无后续 10004/10005**：策略处理中断或日志被清理；结合 `gpupdate /force` 后的授权测试与事件时间窗核对，不把空日志当作成功。
- **旧版 LAPS 与 Windows LAPS 并存**：10023 事件提示 Windows LAPS 正在处理旧版 LAPS 策略；核对迁移阶段、旧版 MSI 卸载计划与两套 GPO 是否冲突。

## 对应事件与日志字段

- 客户端 `Microsoft-Windows-LAPS/Operational` 日志 `<LOG_PATH>`：事件 ID `10003`（处理开始）、`10004`（成功）、`10005`（失败，含 `Error code`）、`10021`（备份目录为 AD，含 `Password age in days`、`Password length`、`Password expiration protection enabled`、`Password encryption enabled`、`Post authentication actions` 等策略字段）、`10022`（备份到 Entra ID）、`10023`（旧版 LAPS 策略）；其他事件 ID 见库内 [LAPS 管理事件日志](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md)。
- DC Security 日志 `<LOG_PATH>`：`5136`（`ObjectDN` 为计算机对象，`AttributeLDAPDisplayName` 含 `ms-Mcs-AdmPwdExpirationTime` 或 `ms-Mcs-AdmPwd`）、`4662`（对象访问，需对密码属性启用目录服务访问审核）、`4732`（成员加入本地 Administrators，在成员主机记录）。
- AD 字段：`ms-Mcs-AdmPwd`、`ms-Mcs-AdmPwdExpirationTime`、`schemaIDGUID`、`DistinguishedName`、`Enabled`、`DACL/ObjectAceType`。
- 占位符：`<HOSTNAME>`、`<DOMAIN>`、`<LAPS_COVERAGE_CSV>`、`<GPO_REPORT_DIR>`、`<PWD_GUID>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- Microsoft Docs: Use Windows LAPS event logs（Microsoft），库内全文 [laps-management-event-log.md](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md)；版本：文档标注 `ms.date: 05/12/2025` 的 WindowsServerDocs 快照（提交写卡时核对）；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：Windows LAPS 专用操作日志与事件 10003/10004/10005/10021/10022/10023。
- Microsoft Docs: Windows LAPS Technical Reference / LAPS Management Policy Settings / LAPS Concepts Overview（Microsoft），库内全文 [laps-technical-reference.md](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md)、[laps-management-policy-settings.md](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/域内持久化/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-policy-settings.md)、[laps-concepts-overview.md](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-concepts-overview.md)；版本：同上；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：AD 属性、策略源、密码加密与权限模型。
- Microsoft Docs: LAPS PowerShell Module（`Get-LapsADPassword`、`Get-LapsAADPassword`、`Reset-LapsPassword`），https://learn.microsoft.com/powershell/module/laps/ ；版本：写卡时核对；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：已安装 Windows LAPS PowerShell 模块的管理主机。

## 证据状态

证据状态：文档核对

命令与事件编号依据库内 Microsoft 固定原文整理，未连接真实域控或主机执行，未读取任何 LAPS 口令；示例输出为合成示意。
