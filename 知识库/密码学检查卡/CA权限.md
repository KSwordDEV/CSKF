# CA 与模板权限检查（B-CRY-03）

适用系统与版本：Windows Server 2016+ 企业版 AD CS（Active Directory 证书服务，企业 CA / 从属 CA）、安装 RSAT `ActiveDirectory` 与 `ServerManager` PowerShell 模块的域成员机/管理站｜ 权限与前提：普通域用户可读 AD 中模板对象的公开 LDAP 属性与 ACL；读取 CA 注册表配置（`certutil -getreg`）需要本机 Administrators 或 CA 管理员/本地访问权限（远程查 CA 需 SMB/RPC 445 可达或登录 CA 本机执行）；本卡全部只读 ｜ 完整命令：`certutil -config "<CA_HOST>\<CA_NAME>" -getreg policy\EditFlags`；PowerShell `Get-ADObject` + `Get-Acl` 检查证书模板 ACL 与 `msPKI-*` 标志位 ｜ 预期输出或字段样例：`EditFlags` 十六进制值、`msPKI-Certificate-Name-Flag`、`msPKI-Enrollment-Flag`、`msPKI-RA-Signature`、模板 `nTSecurityDescriptor` 的 ACE 列表 ｜ 失败或空结果判据：非域环境找不到 `Configuration` 命名上下文、`certutil -getreg` 拒绝访问、无 AD CS 角色服务时 `Get-WindowsFeature` 为空或 `Available` ｜ 对应事件与日志字段：AD CS 服务日志 `Microsoft-Windows-CertificationAuthority/Operational` 事件 ID 4886 / 4887 / 4888；目录服务安全审计事件 ID 5136（对象修改）、4663（对象访问，需配置 SACL）｜ 来源与许可：Microsoft Learn AD CS / AD CS 安全实践（CC BY 4.0）；Microsoft `certutil` 文档（CC BY 4.0）｜ 证据状态：文档核对

AD CS 攻击面与防护背景可参考本库 Active Directory 相关内容（机制解释与本卡操作分离），本卡聚焦 CA 角色、模板 ACL、自动注册权限与审批配置的**只读防守核查**。证书吊销与签发私钥保护另见 [吊销状态](吊销状态.md) 与 [私钥保护](私钥保护.md)。

## 适用系统与版本

- Windows Server AD CS 企业 CA（Enterprise CA，支持模板）与独立 CA（Standalone CA，无模板，模板 ACL 项不适用）。
- PowerShell 侧依赖 Windows PowerShell 5.1 的 `ActiveDirectory` 模块（RSAT AD DS 工具，`Get-WindowsFeature RSAT-AD-PowerShell` 可确认是否已安装）；不依赖第三方模块（如 PSPKI），只用系统自带 `certutil`、`Get-ADObject`、`Get-Acl`。
- 域上下文占位符：`<DOMAIN>` 示例为 `corp.example.test`（文档/合成域名），`<BASE_DN>` 为对应 `DC=corp,DC=example,DC=test`。

## 权限与前提

- 查询 AD 模板与 ACL：任意已认证域用户默认可读模板对象（模板对 Authenticated Users 有读权限）；若 ACL 被收紧需相应读取权限。
- `certutil -config "<CA_HOST>\<CA_NAME>" -getreg ...`：对远端 CA 通过远程注册表/配置协议读取，需目标 CA 的 `Administrators` 或证书服务管理员权限；权限不足时在本机运行或改用已授权的管理账户。
- 本卡所有命令均为读取，不修改 `EditFlags`、模板属性或 CA 安全描述符（不使用 `-setreg` 或 `Set-Acl`）。

## 完整命令

### 1. 确认 AD CS 角色与 CA 角色服务、审批配置

```powershell
# 在本机（CA 服务器或管理站）查看 AD CS 各角色服务安装状态
Get-WindowsFeature ADCS-Cert-Authority,ADCS-Online-Cert,ADCS-Device-Registration,RSAT-AD-PowerShell |
    Select-Object Name, DisplayName, InstallState

# 查看本机证书颁发机构（CA）服务状态与启动账户
Get-Service CertSvc | Select-Object Name, Status, StartType

# 本机查询 CA 当前审批策略 EditFlags（EDITF_ATTRIBUTESUBJECTALTNAME2 = 0x00040000 开启即允许请求方自带 SAN，ESC6 关注点）
certutil -getreg policy\EditFlags

# 远程查询指定 CA 的 EditFlags 与审核过滤器 AuditFilter（<CA_HOST>\<CA_NAME> 例如 dc01.corp.example.test\corp-CA-01）
certutil -config "<CA_HOST>\<CA_NAME>" -getreg policy\EditFlags
certutil -config "<CA_HOST>\<CA_NAME>" -getreg CA\AuditFilter
```

参数就地说明：
- `-config "<CA_HOST>\<CA_NAME>"`：指定 CA 主机与证书颁发机构名称（CA 名称可在 AD `CN=Enrollment Services,CN=Public Key Services,CN=Services,CN=Configuration,<BASE_DN>` 下 `cn` 属性核对）。
- `-getreg policy\EditFlags`：读取 `HKLM\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\<CA_NAME>\PolicyModules\CertificateAuthority_MicrosoftDefault.Policy\EditFlags` 策略标志位。
- `AuditFilter`：CA 审计过滤器位掩码（常见位：0x1 备份/恢复、0x2 配置更改、0x4 证书事务访问、0x8 启动/关闭，以 `certutil -getreg CA\AuditFilter` 输出或微软 `AuditFilter` 文档说明核对；推荐至少开启 0x2 配置更改与 0x4 事务审计）。

### 2. 枚举已发布模板与关键属性（LDAP 只读）

```powershell
Import-Module ActiveDirectory
$base = '<BASE_DN>'   # 例如 'DC=corp,DC=example,DC=test'

# 2.1 查找哪些企业 CA 发布了哪些模板
$enrollmentServices = Get-ADObject -SearchBase "CN=Enrollment Services,CN=Public Key Services,CN=Services,CN=Configuration,$base" `
    -Filter 'objectClass -eq "pKIEnrollmentService"' -Properties dNSHostName, certificateTemplates
$enrollmentServices | Select-Object Name, dNSHostName, certificateTemplates

# 2.2 枚举全部证书模板的安全与注册相关字段
$templates = Get-ADObject -SearchBase "CN=Certificate Templates,CN=Public Key Services,CN=Services,CN=Configuration,$base" `
    -Filter 'objectClass -eq "pKICertificateTemplate"' `
    -Properties displayName, flags, msPKI-Certificate-Name-Flag, msPKI-Enrollment-Flag, msPKI-RA-Signature, msPKI-RA-Application-Policies, msPKI-Certificate-Application-Policies, revision, nTSecurityDescriptor, ACL

# 导出合成摘要表：ENROLLEE_SUPPLIES_SUBJECT (0x1)、审批 PEND_ALL_REQUESTS (0x2)、自动注册 AUTO_ENROLLMENT (0x20)
$templates | ForEach-Object {
    $enrollFlag = [int]($_.'msPKI-Enrollment-Flag')
    [PSCustomObject]@{
        Name                  = $_.Name
        DisplayName           = $_.displayName
        SupplyInRequest       = ([int]$_.'msPKI-Certificate-Name-Flag' -band 1) -eq 1
        ManagerApprovalNeeded = ($enrollFlag -band 2) -eq 2
        AutoEnrollmentEnabled = ($enrollFlag -band 32) -eq 32
        NoSecurityExtension   = ($enrollFlag -band 512) -eq 512
        RASignatureRequired   = [int]($_.'msPKI-RA-Signature')
        EnrollmentFlagsRaw    = $enrollFlag
        CertNameFlagsRaw      = [int]$_.'msPKI-Certificate-Name-Flag'
        AppPolicies           = ($_.'msPKI-Certificate-Application-Policies' -join ';')
    }
} | Format-Table -AutoSize
```

字段与位掩码说明：
- `msPKI-Certificate-Name-Flag`：`0x1`（`CT_FLAG_ENROLLEE_SUPPLIES_SUBJECT`）表示请求者可在请求中提供 Subject（模板名称安全需结合审批与权限判断）。
- `msPKI-Enrollment-Flag`：`0x2`（`CT_FLAG_PEND_ALL_REQUESTS`）表示所有请求需 CA 管理员审批；`0x20`（`CT_FLAG_AUTO_ENROLLMENT`）表示允许自动注册；`0x200`（十进制 512，`CT_FLAG_NO_SECURITY_EXTENSION`）表示不嵌入请求者 SID 安全扩展（与 Kerberos 强映射弱映射风险相关，写卡时核对微软 KB 说明）。
- `msPKI-RA-Signature`：要求的注册代理（RA）签名数量；`0` 表示不要求 RA 授权签名。
- `msPKI-Certificate-Application-Policies`：应用策略/扩展密钥用法（EKU）OID 列表，例如 `1.3.6.1.5.5.7.3.2` 为 Client Authentication（客户端认证），`1.3.6.1.5.5.7.3.1` 为 Server Authentication；若出现 Any Purpose（`2.5.29.37.0`）需重点评估模板是否可被泛化用于认证。

### 3. 检查模板 ACL 与自动注册 GPO 权限

```powershell
# 检查单个模板的 ACL（重点看 WriteDacl / GenericAll / WriteProperty 是否授予非特权主体）
$tplPath = "AD:CN=<TEMPLATE_NAME>,CN=Certificate Templates,CN=Public Key Services,CN=Services,CN=Configuration,<BASE_DN>"
(Get-Acl $tplPath).Access | ForEach-Object {
    [PSCustomObject]@{
        Identity   = $_.IdentityReference
        Rights     = $_.ActiveDirectoryRights
        Type       = $_.AccessControlType
        ObjectType = $_.ObjectType   # GUID 对应的扩展权限（如 Certificate-Enrollment / Certificate-AutoEnrollment）
        Inherited  = $_.IsInherited
    }
} | Format-Table -AutoSize

# 模板“证书注册”扩展权限 GUID：a05b8cc2-17bc-4802-a710-e7c15ab866a2（Certificate-Enrollment）
# 自动注册权限 GUID：0e10c968-78fb-11d2-90d4-00c04f79dc55（Certificate-AutoEnrollment）；常见扩展权限 GUID 写卡时可与 Schema 核对
```

判断要点（按风险方向核查，不等同于已遭入侵）：
- 非特权组（如 `Domain Users`、`Domain Computers` 或自建普通组）拥有 `GenericAll`、`WriteDacl`、`WriteOwner` 或 `WriteProperty`（全属性写）→ 模板 ACL 可被改写风险。
- 低权限主体同时拥有 `Certificate-Enrollment` 权限 + `SupplyInRequest=True`（0x1）+ `ManagerApprovalNeeded=False`（0x2 未置位）+ `RASignatureRequired=0` + 客户端认证 EKU → 经典模板配置风险组合（通常称为 ESC1 模式），应在授权测试中进一步验证而非直接在生产改模板。
- 审批策略中 `EditFlags` 含 `0x00040000`（`EDITF_ATTRIBUTESUBJECTALTNAME2`）→ 允许请求属性携带 SAN，需结合模板与审批配置评估。

### 4. 自动注册 GPO 与 CA 安全权限（只读）

```powershell
# 查询启用了证书自动注册的 GPO 客户端扩展（CSE GUID：自动注册 CSE {B1B8A992-E58B-4929-A712-53C7B6F9E4B4} 或按名称搜索策略文本）
Get-GPO -All | Where-Object { $_.DisplayName -match 'AutoEnroll|证书' } |
    Select-Object DisplayName, GpoStatus, Id

# 查看 CA 服务器上“证书服务”的访问控制（读取证书服务安全描述符，含 ManageCA / ManageCertificates 权限分配）
# 通过 certutil 或 MMC 查看前，先用 AD 中 CA 计算机对象与管理组核对：
certutil -getreg CA\Security
```

说明：`certutil -getreg CA\Security` 输出 CA 安全描述符的注册表存储形式（二进制/ACL 解析视图）；若输出不可读，可在 CA 控制台 `CA 属性 → 安全` 选项卡人工核对 `颁发和管理证书`（Issue and Manage Certificates / `ManageCertificates`）与 `管理 CA`（Manage CA）是否仅授予专用 PKI 管理员组，避免普通域管理员或运维组拥有 CA 管理权限。

## 预期输出或字段样例

LDAP 模板表样例（合成值，域名用 `.test`）：

```text
Name                DisplayName           SupplyInRequest ManagerApprovalNeeded AutoEnrollmentEnabled RASignatureRequired AppPolicies
----                -----------           --------------- --------------------- --------------------- ------------------- -----------
UserAutoEnroll      UserAutoEnroll        False           False                 True                  0                   1.3.6.1.5.5.7.3.2
WebCustomTemplate   WebCustomTemplate     True            False                 False                 0                   1.3.6.1.5.5.7.3.1
```

`certutil -getreg` 样例（合成示意）：

```text
HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\corp-CA-01\PolicyModules\CertificateAuthority_MicrosoftDefault.Policy\EditFlags:
  REG_DWORD = 11014e (十六进制视系统而定，此处仅示意十六进制值与十进制换算)

CertUtil: -getreg 命令成功完成。
```

> 注：真实 `EditFlags` 常见默认十六进制为 `0x00011014e` 等（因版本而异），判读时不要硬编码完整数值，而是对目标位做按位与测试（如 `(val -band 0x40000) -ne 0`）。PowerShell 检查远端注册表 DWORD 位可结合远程 CIM 读取 `uint32` 值再运算。

## 失败或空结果判据

- **`Get-WindowsFeature` 报错或不存在**：在非 Windows Server（如普通 Windows 10/11 客户端）上不可用；改用 `Get-Service CertSvc`（仅当本机装有 CA 角色才有服务）或在域控/CA 服务器上运行。
- **`Get-ADObject` 报错 `Unable to find a default server with Active Directory Web Services`**：域控未启动 ADWS（默认端口 9389 TCP）或当前机器未加域；加 `-Server <DC_HOSTNAME>` 指定可达域控重试。
- **模板 `nTSecurityDescriptor` 为空**：LDAP 查询未加 `-Properties nTSecurityDescriptor`（PowerShell AD 模块默认不返回全部属性）；补 `-Properties *` 或显式列出该属性，或直接用 `Get-Acl` 查询。
- **`certutil -getreg` 拒绝访问 / 网络路径找不到**：远程管理协议被防火墙拦截（RPC 动态端口 / SMB 445）或当前账户非 CA 本机管理员；改为登录 CA 服务器本机执行只读 `certutil -getreg`。
- **独立 CA（Standalone）模板表为空**：独立 CA 不使用企业模板，检查 `certificateTemplates` 为空属正常现象；此时重点查 `policy\EditFlags` 中的 `EDITF_ATTRIBUTESUBJECTALTNAME2` 以及 CA 是否配置离线/脱机策略与审批。

## 对应事件与日志字段

- 日志通道与文件：`%SystemRoot%\System32\Winevt\Logs\Microsoft-Windows-CertificationAuthority%4Operational.evtx`（占位 `<LOG_PATH>`），提供程序 `Microsoft-Windows-CertificationAuthority`；安全事件位于 `Security.evtx`（`<SECURITY_LOG_PATH>`）。
- 关键事件 ID（Windows 事件日志查看器 `事件 ID` 字段）：
  - `4886`：证书服务收到证书请求（字段：`Request ID` / `Requester` / `Attributes` / `Certificate Template`（若记录）——具体字段名以目标系统实际消息模板核对）。
  - `4887`：证书服务批准请求并签发证书（字段：`Request ID`、`Requester`、`Subject Name`、`SAN`（若有））。
  - `4888`：证书服务拒绝证书请求（字段：`Request ID`、拒绝原因相关描述）。
  - `5136`（Security 日志，需启用“审核目录服务更改”）：目录服务对象已修改，字段 `ObjectDN`、`AttributeLDAPDisplayName`（如 `msPKI-Enrollment-Flag` 或 `nTSecurityDescriptor`）、`AttributeValue`、`SubjectUserName`——用于发现模板标志或 ACL 被篡改。
  - `4663`（Security 日志，需对对象配 SACL）：尝试访问对象，字段 `ObjectName`、`AccessMask`、`SubjectUserSid`（模板 ACL 写操作前可能先触发，写卡时核对 SACL 配置）。
- 统一占位符：`<CA_HOST>`、`<CA_NAME>`、`<DOMAIN>`、`<BASE_DN>`、`<TEMPLATE_NAME>`、`<DC_HOSTNAME>`、`<LOG_PATH>`、`<SECURITY_LOG_PATH>`。

## 来源与许可

- Microsoft Learn — 证书服务 `certutil` 命令参考与 AD CS 策略配置（Microsoft），https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil ；版本：Windows Server 2016+ 文档，取得时间 2026-12-24；许可：Creative Commons Attribution 4.0（CC BY 4.0）；适用条件：企业 AD CS 部署，注册表值与策略标志位以目标 Windows Server 版本文档核对。
- Microsoft Learn — AD DS `msPKI-*` 模板属性与证书模板安全描述符（Microsoft），https://learn.microsoft.com/en-us/windows-server/identity/ad-cs/certificate-template-attributes 与 AD CS 安全最佳实践文档；版本：2026-12-24 在线文档；许可：CC BY 4.0；适用条件：企业 CA 模板；位掩码常量名称以微软 `certadm.h` / 模板属性文档为准。
- Microsoft Learn — Windows 安全审计事件 ID 参考（4886/4887/4888/5136/4663）（Microsoft），https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/basic-audit-policy-configuration 与 `audit-directory-service-changes` 文档；版本：2026-12-24 在线文档；许可：CC BY 4.0；适用条件：需启用对应高级审核策略（Advanced Audit Policy）与对象 SACL 才会产生事件。

## 证据状态

证据状态：文档核对

本卡仅按微软官方 AD CS、`certutil`、AD 模块与审计策略文档整理只读核查命令与标志位含义，未在真实 AD 域或 CA 上执行；生产权限结论须结合实际模板用途与管理员组结构人工复核。
