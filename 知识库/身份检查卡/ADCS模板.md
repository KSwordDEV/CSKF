# ADCS 模板与 ESC 条件检查（B-IDN-04）

适用系统与版本：Windows Server 2016/2019/2022/2025 Active Directory Certificate Services（AD CS）；PowerShell 5.1 + RSAT `ActiveDirectory`、域控/CA 上的 `certutil`；目标为企业 CA 与证书模板 AD 对象 ｜ 权限与前提：域目录只读权限读取模板与 CA 对象 ACL、PKI 模块读取 CA 服务状态；CA 数据库查询需 CA 管理员或证书审阅者权限；只读检查，不签发、不修改模板或 CA 配置 ｜ 完整命令：`Get-CertificateAuthority`、`Get-ADObject -SearchBase (Get-ADRootDSE).ConfigurationNamingContext -LDAPFilter '(objectClass=pKICertificateTemplate)' -Properties displayName,pKIExtendedKeyUsage,msPKI-Certificate-Name-Flag,msPKI-Enrollment-Flag,msPKI-Private-Key-Flag,msPKI-RA-Signature`、`Get-Acl "AD:<TEMPLATE_DN>"` ｜ 预期输出或字段样例：`displayName=<TPL_NAME>`、`pKIExtendedKeyUsage={1.3.6.1.5.5.7.3.2}`（客户端认证）、`msPKI-Certificate-Name-Flag: 1`（`ENROLLEE_SUPPLIES_SUBJECT`）、`certutil -view` 中 `Certificate Template`、`Requester Name` ｜ 失败或空结果判据：模板对象查询为空需核对搜索库为 Configuration Naming Context 且已安装证书模板；`Get-CertificateAuthority` 需 PKI 模块与 CA 访问权限；`Get-Acl` 输出未含低权限主体写入 ACE 不等于无 ESC5（还需核对 PKI 容器与 CA 服务器对象 ACL）；已打 KB5014754 只影响部分利用路径，不消除模板错误配置 ｜ 对应事件与日志字段：CA 系统/安全日志 4886（收到证书申请）、4887（批准并签发）、4888（拒绝申请）、4890（CA 服务启动/停止相关，写卡时核对）；DC Security 5136（模板/CA 对象 ACL 或属性变更）、4662（访问 AD 对象）；字段 `RequesterName`、`CertificateTemplate`、`SerialNumber`、`ObjectDN`、`AttributeLDAPDisplayName`；`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：Microsoft AD CS 模板与 CA 委派文档（库内固定原文，Microsoft 文档许可）、SpecterOps《Certified Pre-Owned》ESC 分类（来源报告，许可写卡时核对）｜ 证据状态：文档核对

AD CS 机制与攻击面见库内 [ADCS与PKI攻击](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/README.md)、[ADCS_ESC](../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/ADCS_ESC/README.md) 与 [证书模板概念](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/certificate-template-concepts.md)。

## 适用系统与版本

- 企业 CA（Enterprise CA）把模板发布到 AD 的 Configuration Naming Context（`CN=Certificate Templates,CN=Public Key Services,CN=Services,<ConfigDN>`）；独立 CA 不使用 AD 模板，本卡命令不适用。
- 关键模板属性：`pKIExtendedKeyUsage`（EKU；客户端认证 `1.3.6.1.5.5.7.3.2`、Smart Card Logon `1.3.6.1.4.1.311.20.2.2`、AnyPurpose `2.5.29.37.0`、空表示无 EKU 限制）、`msPKI-Certificate-Name-Flag`（`ENROLLEE_SUPPLIES_SUBJECT = 0x1`）、`msPKI-Enrollment-Flag`（`PEND_ALL_REQUESTS = 0x2` 表示需审批）、`msPKI-RA-Signature`（注册代理签名数量）、`msPKI-RA-Application-Policies`（Certificate Request Agent OID `1.3.6.1.4.1.311.20.2.1`）、`msPKI-Private-Key-Flag`（`EXPORTABLE = 0x10000000` 等，具体位定义核对 Microsoft 文档）。
- ESC 条件口径按 SpecterOps《Certified Pre-Owned》ESC1–ESC8 登记：ESC1（可提交 SAN + 客户端认证/无 EKU + 低权限可注册 + 无需审批）、ESC2（AnyPurpose/无 EKU 模板可滥用）、ESC3（注册代理模板与签名要求组合）、ESC4（模板 ACL 允许低权限写入）、ESC5（PKI 相关 AD 对象 ACL 允许低权限写入）、ESC6（CA 启用 `EDITF_ATTRIBUTESUBJECTALTNAME2`）、ESC7（CA 级 Manage CA / Issue and Manage Certificates 权限授予低权限主体）、ESC8（AD CS Web 注册端点允许 NTLM 中继且未启用 EPA）。ESC9 及以后编号随上游研究迭代，写卡时核对；Microsoft KB5014754 强映射补丁改变部分利用条件，不改变错误配置本身。
- CA 注册端点与 Web 服务状态可用 `certutil -url` 或浏览器只读访问 `/certsrv` 核对（仅授权范围，不提交申请）。

## 权限与前提

- 目录与 CA 属性查询为只读；`certutil -view` 读取 CA 数据库需 CA 授权，输出含真实用户名与序列号，只保存在受控工作目录，正式卡不写真实值。
- `Get-Acl "AD:<DN>"` 需对 AD 对象有 `READ_CONTROL`；解析 ACL 时不把 `Domain Admins`/`Enterprise Admins` 等预期高权限组误判为配置缺陷，重点筛查普通用户、Authenticated Users、Domain Users、Domain Computers 及低权限自定义组。
- 本卡只做配置判读，不申请证书、不修改模板 ACL、不启用/关闭 CA 标志位；验证利用链需另行授权与隔离环境。

## 完整命令

### 1. CA 服务清单与状态

```powershell
Import-Module PKI
# 在企业 CA 或已加入域的管理主机列出企业 CA 与状态
Get-CertificateAuthority | Select-Object Name,DnsHostName,IsCA,CertificateSubject,SecurityDescriptor

# CA 本地证书库与 CA 配置转储（在 CA 主机上运行）
Get-ChildItem 'Cert:\LocalMachine\CA' | Select-Object Subject,Issuer,NotAfter,Thumbprint
certutil -ca
certutil -config "<CA_HOST>\<CA_NAME>" -v | Select-String -Pattern 'EDITF_ATTRIBUTESUBJECTALTNAME2|San|Policy'
```

### 2. 模板属性清单与 ESC1/2/3 相关字段

```powershell
Import-Module ActiveDirectory
$configDN = (Get-ADRootDSE).ConfigurationNamingContext
$templates = Get-ADObject -SearchBase $configDN -LDAPFilter '(objectClass=pKICertificateTemplate)' `
  -Properties displayName,pKIExtendedKeyUsage,msPKI-Certificate-Name-Flag,msPKI-Enrollment-Flag,
              msPKI-Private-Key-Flag,msPKI-RA-Signature,msPKI-RA-Application-Policies
$templates | Select-Object displayName,pKIExtendedKeyUsage,msPKI-Certificate-Name-Flag,
  msPKI-Enrollment-Flag,msPKI-Private-Key-Flag,msPKI-RA-Signature,msPKI-RA-Application-Policies |
  Export-Csv -Path <TEMPLATE_INVENTORY_CSV> -NoTypeInformation -Encoding UTF8

# 快速筛出可提交 SAN 且带客户端认证/AnyPurpose/无 EKU 的候选模板
$templates | Where-Object {
  ($_.'msPKI-Certificate-Name-Flag' -band 1) -and
  (-not $_.pKIExtendedKeyUsage -or
   $_.pKIExtendedKeyUsage -contains '1.3.6.1.5.5.7.3.2' -or
   $_.pKIExtendedKeyUsage -contains '2.5.29.37.0')
} | Select-Object displayName,DistinguishedName,pKIExtendedKeyUsage
```

参数就地说明：`-LDAPFilter '(objectClass=pKICertificateTemplate)'` 仅取模板对象；`-band 1` 判断 `ENROLLEE_SUPPLIES_SUBJECT` 位；`Export-Csv` 输出便于离线按 ESC 条件逐条标注意外注册主体。

### 3. 模板 ACL 与 CA/PKI 容器 ACL（ESC4/ESC5/ESC7）

```powershell
# 模板编辑权限：重点看非高权限主体是否具备 WriteProperty/WriteDacl/Full Control/ExtendedRight
foreach ($t in $templates | Select-Object -First 200) {
  $acl = Get-Acl "AD:$($t.DistinguishedName)"
  $acl.Access | Where-Object { $_.AccessControlType -eq 'Allow' -and
      $_.IdentityReference -notmatch 'Domain Admins|Enterprise Admins|SYSTEM|Administrator' } |
    Select-Object @{n='Template';e={$t.displayName}},IdentityReference,ActiveDirectoryRights,InheritanceType
}

# CA 对象 ACL（ESC7 的 CA 级权限入口）
$caDn = "CN=<CA_NAME>,CN=Certification Authorities,CN=Public Key Services,CN=Services,$configDN"
(Get-Acl "AD:$caDn").Access |
  Select-Object IdentityReference,ActiveDirectoryRights,AccessControlType,ObjectAceType

# CA 主机上核对注册代理/审批配置与 CA 数据库（参数以本机 certutil -view 帮助为准）
certutil -config "<CA_HOST>\<CA_NAME>" -view -out "Serial Number,Requester Name,Certificate Template,NotBefore,NotAfter" csv
```

### 4. Web 注册端点 EPA 与 NTLM 中继条件（ESC8）

```powershell
# 在 CA 主机核对 IIS/AD CS Web 注册虚拟目录与 SSL 设置（只读）
Import-Module WebAdministration
Get-Website | Select-Object Name,State,Bindings
Get-WebVirtualDirectory -Site '<SITE_NAME>' | Select-Object Name,PhysicalPath
Get-WebConfigurationProperty -Filter 'system.webServer/security/authentication/windowsAuthentication' `
  -Name 'enabled' -PSPath 'IIS:\Sites\<SITE_NAME>'

# 核对 HTTP 严格传输安全与通道绑定（具体配置节点与值写卡时核对目标 IIS 版本）
Get-WebConfigurationProperty -Filter 'system.webServer/security/authentication/windowsAuthentication/extendedProtection' `
  -Name 'flags' -PSPath 'IIS:\Sites\<SITE_NAME>'
```

## 预期输出或字段样例

- 模板合成输出：`displayName=<TPL_NAME>; pKIExtendedKeyUsage={1.3.6.1.5.5.7.3.2}; msPKI-Certificate-Name-Flag=1; msPKI-Enrollment-Flag=0; msPKI-RA-Signature=0`；`ENROLLEE_SUPPLIES_SUBJECT` 与客户端认证 EKU 同时出现且无需审批，属于需核对注册权限的 ESC1 候选。
- ACL 合成输出：`Template=<TPL_NAME>; IdentityReference=<DOMAIN>\Domain Users; ActiveDirectoryRights=WriteProperty`；低权限主体对模板具备写权限属于 ESC4 候选。
- CA 数据库合成字段：`Serial Number=<SERIAL>; Requester Name=<DOMAIN>\<USER>; Certificate Template=<TPL_NAME>; NotBefore=<TS>; NotAfter=<TS>`。
- 事件合成字段：`Id=4887`、`RequesterName=<DOMAIN>\<USER>`、`CertificateTemplate=<TPL_NAME>`、`SerialNumber=<SERIAL>`。
- ESC 对照表（配置字段 → 条件）：ESC1 `Name-Flag&1` + 客户端认证/无 EKU + 可注册 + 无 `PEND_ALL_REQUESTS`；ESC2 AnyPurpose/无 EKU + 可注册；ESC3 `msPKI-RA-Application-Policies` 含注册代理 OID 且目标模板 `msPKI-RA-Signature>=1`；ESC4 模板 ACL 低权限写入；ESC5 PKI 容器/CA 服务器对象 ACL 低权限写入；ESC6 CA 设置含 `EDITF_ATTRIBUTESUBJECTALTNAME2`；ESC7 CA 对象 ACL 含 Manage CA/Issue and Manage Certificates 授权给低权限主体；ESC8 `/certsrv` 允许 NTLM 且未强制 EPA。

## 失败或空结果判据

- **模板列表为空**：搜索库应为 Configuration Naming Context；同时确认 AD 林已安装企业 CA 且证书模板已发布（`certutil -templates` 可在线核对）。
- **`Get-CertificateAuthority` 报缺少 PKI 模块**：在 RSAT 中安装「证书服务工具」或直接在 CA 主机运行；无 CA 管理权限时仅返回部分字段。
- **`Export-Csv` 或 `certutil -view` 报拒绝访问**：按最小权限申请证书审阅/CA 只读角色；不要用高权限账户绕过审计边界。
- **`Get-Acl` 输出大量预期高权限 ACE**：先排除内置管理员组，再按低权限主体逐条核对；未发现模板 ACL 异常仍需检查 ESC5 的 PKI 容器、NTAuthCertificates、CA 服务器计算机对象 ACL。
- **IIS `extendedProtection` 节点不存在**：表示未启用扩展保护或配置位于其他层级，需结合 `/certsrv` 实际认证设置与 EPA 版本要求核对，不能直接判定 ESC8 必可利用（还需 NTLM 可达与中继条件）。
- **KB5014754 已安装**：强证书映射会阻断部分以用户身份认证的利用路径，但 ESC1/ESC8 等条件可能仍存在；配置清单与可利用性分开记录。

## 对应事件与日志字段

- CA 日志：`<LOG_PATH>`（`事件查看器 → 应用程序和服务日志 → Microsoft → Windows → CertificateServices-Client/Enterprise CA` 或系统日志中 `Certificate Services` 来源）；事件 ID `4886`（收到证书申请）、`4887`（批准并签发）、`4888`（拒绝申请），字段 `RequesterName`、`CertificateTemplate`、`SerialNumber`、`Subject`、`Result`；其他事件 ID 写卡时核对。
- DC Security 日志：事件 ID `5136`（目录对象修改，覆盖模板属性与 ACL，字段 `ObjectDN`、`AttributeLDAPDisplayName`、`Value`）、`4662`（对 AD 对象执行操作，需目录服务访问审核）、`4732`/`4728`（CA 相关特权组变更）。
- IIS/WAF 日志：`<LOG_PATH>` 中 `cs-uri-stem`（如 `/certsrv`）、`cs-auth-type`（`NTLM`/`Negotiate`）、`sc-status`、`c-ip`、`s-port`；用于核对 ESC8 暴露面。
- 占位符：`<CA_HOST>`、`<CA_NAME>`、`<SITE_NAME>`、`<TEMPLATE_INVENTORY_CSV>`、`<DOMAIN>`、`<USER>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- Microsoft Docs: Certificate Template Concepts / Manage Certificate Templates / Secure Delegate Audit Certification Authority（Microsoft），库内全文 [certificate-template-concepts.md](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/certificate-template-concepts.md)、[manage-certificate-templates.md](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/manage-certificate-templates.md) 与 [secure-delegate-audit-certification-authority.md](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/secure-delegate-audit-certification-authority.md)；版本：WindowsServerDocs 固定快照（提交写卡时核对）；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：企业 CA 模板属性、注册权限与 CA 委派。
- Microsoft Docs: Active Directory Certificate Services Overview / Certificate Authority Web Enrollment（Microsoft），库内全文 [active-directory-certificate-services-overview.md](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/active-directory-certificate-services-overview.md) 与 [certificate-authority-web-enrollment.md](../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/WindowsServerDocs/identity/ad-cs/certificate-authority-web-enrollment.md)；版本：同上；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：AD CS 角色与 Web 注册端点。
- SpecterOps, *Certified Pre-Owned: Abusing Active Directory Certificate Services*（Will Schroeder、Lee Christensen），https://specterops.io/wp-content/uploads/sites/3/2022/06/Certified_Pre-Owned.pdf ；版本：2021 白皮书；取得时间 2026-12-24；许可：第三方研究资料，分发与改编条件写卡时核对；适用条件：ESC1–ESC8 分类口径（来源报告，未在本卡环境复现）。
- Microsoft KB5014754 Certificate-Based Authentication Changes on Windows Domain Controllers，https://support.microsoft.com/kb/5014754 ；版本：写卡时核对当前状态；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：强证书映射对部分 ESC 利用路径的影响。

## 证据状态

证据状态：文档核对

命令与 ESC 字段映射依据库内 Microsoft 固定原文与公开研究整理，未连接真实 CA/域控执行，未申请或签发证书；输出为合成示意。
