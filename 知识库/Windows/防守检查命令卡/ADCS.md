# ADCS 模板与发布状态检查（B-CHK-11）

检查企业 CA 服务状态、证书模板登记权限与关键标志、已签发证书与 CRL 发布配置，识别模板权限过宽与异常签发。只读检查，不签发、不吊销、不修改模板。

适用系统与版本：Windows Server 2016+ Active Directory 证书服务（AD CS），查询端需 RSAT ActiveDirectory 模块与 `certutil` ｜ 权限与前提：查看 CA 配置与模板 ACL 建议企业管理员；本机证书存储普通用户可读本人上下文 ｜ 完整命令：`Get-Service CertSvc`、`certutil -ca`、`Get-ADObject` 模板查询、`certutil -view`、`certutil -getreg` ｜ 预期输出或字段样例：`Status/StartType`、`msPKI-Enrollment-Flag/pKIKeySize`、`IdentityReference/ActiveDirectoryRights` ｜ 失败或空结果判据：未部署 AD CS 时 `CertSvc` 不存在、模板搜索基为空，先确认林内是否存在 pKIEnrollmentService ｜ 对应事件与日志字段：4886、4887、4888；`Microsoft-Windows-CertificationAuthority/Operational` ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows Server 2016+ AD CS（企业 CA）；模板对象位于配置分区 `CN=Certificate Templates,CN=Public Key Services,CN=Services,CN=Configuration,<FOREST_DN>`。
- 查询端可为域控或安装 RSAT 的域内主机；`certutil -ca`/`-view` 在 CA 服务器上读取 CA 数据库最直接。

## 权限与前提

- 读取证书模板对象与 `nTSecurityDescriptor` 需域读权限；读取 CA 数据库（`certutil -view`）与 CA 注册表配置需 CA 管理员或企业管理员。
- 只读查询，不执行 `certutil -resubmit`/`-revoke`、不修改模板 ACL、不导出私钥。
- 占位符：`<CA_SERVER>`、`<CA_NAME>`、`<FOREST_DN>`、`<TEMPLATE_NAME>`、`<OUT>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```powershell
# 1) CA 服务状态、CA 名称与注册服务对象（定位林内所有企业 CA）。
Get-Service CertSvc | Select-Object Name, Status, StartType
certutil -ca
Get-ADObject -Filter { objectClass -eq 'pKIEnrollmentService' } -Properties dNSHostName,
    certificateTemplates, cACertificate | Select-Object Name, dNSHostName, certificateTemplates

# 2) 模板关键属性：名称标志、登记标志、密钥长度与签名要求。
$base = "CN=Certificate Templates,CN=Public Key Services,CN=Services,CN=Configuration,<FOREST_DN>"
Get-ADObject -SearchBase $base -Filter { objectClass -eq 'pKICertificateTemplate' } `
    -Properties msPKI-Certificate-Name-Flag, msPKI-Enrollment-Flag, pKIKeySize, msPKI-RA-Signature |
    Select-Object Name, msPKI-Certificate-Name-Flag, msPKI-Enrollment-Flag,
        pKIKeySize, msPKI-RA-Signature |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'adcs_templates.csv')

# 3) 指定模板 ACL：筛选登记与自动登记扩展权限的受托人。
$t = Get-ADObject -SearchBase $base -Filter { Name -eq '<TEMPLATE_NAME>' } -Properties nTSecurityDescriptor
$t.nTSecurityDescriptor.Access |
    Where-Object { $_.ObjectType -in @('0e10c968-78fb-11d2-90d4-00c04f79dc55','a05b8cc2-17bc-4802-a710-e7c15ab866a2') } |
    Select-Object IdentityReference, ActiveDirectoryRights, AccessControlType, ObjectType

# 4) CA 数据库已签发/待处理请求摘要与 CRL/CA 证书发布点。
certutil -view -out "RequestId,SerialNumber,RequesterName,Disposition,CertificateTemplate,NotBefore,NotAfter"
certutil -getreg CA\CRLPublicationURLs
certutil -getreg CA\CACertPublicationURLs

# 5) 本机证书存储中的 CA 与最终实体证书有效期概览。
Get-ChildItem 'Cert:\LocalMachine\CA' |
    Select-Object Subject, Issuer, NotAfter, Thumbprint | Format-Table -AutoSize
```

参数就地说明：`certutil -ca` 列出本机 CA 名称；`pKIEnrollmentService.certificateTemplates` 给出该 CA 实际发布的模板名；`msPKI-Certificate-Name-Flag` 中允许使用者提供主题名（`CT_FLAG_ENROLLEE_SUPPLIES_SUBJECT`）时需重点核对；`pKIKeySize` 小于 2048 bits 属弱密钥；ACL 过滤用的两个 ObjectType GUID 分别对应「登记（Enroll）」与「自动登记（AutoEnroll）」扩展权限（写卡时按目录架构核对）；`certutil -view -out` 仅选择指定列，`Disposition` 取值含义按 CA 版本核对。

## 预期输出或字段样例

合成样例：

```text
Name                 Status   StartType
CertSvc              Running  Auto
```

```text
Name                msPKI-Enrollment-Flag  pKIKeySize
<TEMPLATE_NAME>     0x00000028             2048
```

```text
IdentityReference        ActiveDirectoryRights  AccessControlType  ObjectType
<DOMAIN>\<USER>          ExtendedRight          Allow              0e10c968-78fb-11d2-90d4-00c04f79dc55
```

判读要点：模板允许 `Authenticated Users`/`Domain Users`/`Everyone` 登记、允许申请者自定义主题名、启用自动登记、密钥长度过小、或 CA 发布模板含 `AnyPurpose`/`AllApplicationPolicies` 与弱签名设置，均需结合证书签发事件复核；`CRLPublicationURLs` 无可用可达发布点会影响吊销检查。

## 失败或空结果判据

- `Get-Service : Cannot find any service with service name 'CertSvc'` 或 `certutil -ca` 提示无 CA → 本机不是 CA；用 `Get-ADObject -Filter { objectClass -eq 'pKIEnrollmentService' }` 定位林内 CA 后到该主机执行。
- `-SearchBase` 查询返回空 → `<FOREST_DN>` 写错或配置分区不可读，先用 `(Get-ADForest).RootDomain` 构造林根 DN 复核；无企业 CA 时模板对象也可能不存在。
- `nTSecurityDescriptor` 的 `Access` 筛选为空 → 该模板未向任何主体直接授予 Enroll/AutoEnroll（可能通过组或父容器继承），需查看完整 ACL 与 CA 发布模板列表，不能写「无人可登记」。
- `certutil -view` 报 `The system cannot find the file specified` 或拒绝 → 未在 CA 本机、无 CA 数据库读权限或 CA 数据库路径异常；改用管理员会话在 CA 主机执行。
- 事件 4886/4887/4888 为空 → 需确认「审核认证服务」子类别已启用，否则不代表无签发活动。

## 对应事件与日志字段

- 启用「审核认证服务」后 Security 日志：`4886`（证书服务收到证书请求，字段 `RequesterName`/`CertificateTemplate`/`RequestId`）、`4887`（批准并签发证书，字段 `SerialNumber`/`CertificateTemplate`/`RequesterName`）、`4888`（拒绝证书请求，字段 `RequesterName`/`ReasonCode`）。
- `Microsoft-Windows-CertificationAuthority/Operational` 中 CA 启动、CRL 发布与模板变更事件，具体 `<EVENT_ID>` 写卡时按本机版本核对；集中日志路径统一记 `<LOG_PATH>`。
- 不在卡片写入真实证书序列号、主题名或私钥材料，示例均为占位符。

## 来源与许可

- 来源：Microsoft Learn，`certutil` <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil>、AD CS 模板对象与扩展权限说明 <https://learn.microsoft.com/en-us/windows/win32/adschema/c-pkicertificatetemplate>、事件 4886/4887/4888 <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-certification-services>、`Get-ADObject` <https://learn.microsoft.com/en-us/powershell/module/activedirectory/get-adobject>。版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：授权 AD CS 环境只读排查。
- 项目补写部分：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[域账户与特权](域账户与特权.md)、[域控与复制](域控与复制.md)、[certutil与bitsadmin](../操作命令卡/certutil与bitsadmin.md)。

## 证据状态

证据状态：文档核对。LDAP 属性名、GUID、certutil 参数与事件号按官方文档核对，未在真实 CA 上执行或采集签发日志。
