# ADCS 滥用检测（ESC9–ESC17 日志与模板审计补充）

适用系统与版本：Windows Server 2016+ AD CS（企业 CA/独立 CA、证书模板 v2/v3）、KB5014754 强证书映射相关更新及后续补丁；PowerShell 5.1/7 + RSAT `ActiveDirectory`；Security 目录服务与证书服务审核日志 ｜ 权限与前提：域管理员或授权只读审计账户查询 CA 服务器与域控 Security 日志、AD 模板/CA 对象及只读注册表配置；4886/4887/4888 需启用 `Audit Certification Services`；5136/4662 需启用对应目录审核与 SACL；本卡只读，不修改模板、CA 配置或签发/吊销证书 ｜ 完整命令：见下节，覆盖证书服务审计开关核对、CA 请求/签发/拒绝事件聚合、模板与权限变更观测、强映射与证书映射注册表配置只读核对、异常证书用途与主体关联 ｜ 预期输出或字段样例：4886/4887 `RequesterName`/`CertificateTemplate`/`Subject`/`SerialNumber`/`RequestId`；5136 `ObjectDN`/`AttributeLDAPDisplayName`；注册表 `StrongCertificateBindingEnforcement`、`CertificateMappingMethods`；模板属性 `msPKI-Certificate-Name-Flag`、`msPKI-Enrollment-Flag`、`msPKI-Extended-Key-Usage` ｜ 失败或空结果判据：CA 服务器未启用证书服务审核时 4886/4887/4888 为空；模板与注册表配置需在 CA 主机本地读取，远端查询会失败；ESC9–ESC17 各编号定义随研究更新，按原文与补丁版本核对，不把单条事件等同于某个 ESC ｜ 对应事件与日志字段：Security 4886、4887、4888、4890–4898（写卡时核对具体编号）、5136、4662、4732/4728、4624、4672；字段 `RequesterName`、`CertificateTemplate`、`Subject`、`SerialNumber`、`RequestId`、`Disposition`、`ObjectDN`、`AttributeLDAPDisplayName`、`Properties`；日志路径 `<LOG_PATH>`（CA/DC 的 `Security.evtx`） ｜ 来源与许可：Microsoft Learn AD CS 审计事件、KB5014754 强证书映射、证书模板属性与 `certutil -getreg` 文档；SpecterOps《Certified Pre-Owned》及后续 AD CS ESC 研究（按原许可引用，仅作编号与观测方向核对）；MITRE ATT&CK T1649（Steal or Forge Authentication Certificates）、T1098；库内自写 MIT；取得 2026-12-24；仅用于授权 PKI 只读审计 ｜ 证据状态：文档核对

## 适用系统与版本

- ESC9–ESC17 是 AD CS 滥用条件编号的延续（ESC1–ESC8 常见基线见 B-IDN-04）。按公开研究，这一组条件围绕弱/缺失强证书映射、证书请求与中继配置、模板与 CA/账户对象权限组合、发证策略与主体关联展开；各编号的精确定义与适用补丁随研究版本与微软更新演进，**写自动规则前须对照对应编号原文与微软 KB 版本逐条核对**，本卡只给稳定的观测面，不重复攻击步骤。
- 稳定的观测面分四类：
  1. CA 证书请求与签发：4886（收到请求）、4887（批准并签发）、4888（拒绝）；关注请求主体、模板、Subject/SAN、证书用途与正常基线偏离。
  2. AD 对象与模板变更：5136/4662 涉及证书模板（`CN=Certificate Templates,CN=Public Key Services,CN=Services,<OBJECT_DN>`）、CA 对象、Enrollment Services 与 `pKIEnrollmentService` ACL、`msPKI-*` 属性、`altSecurityIdentities`、`msDS-KeyCredentialLink`、`userCertificate`。
  3. CA 主机本地配置：`HKLM\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\<CA_NAME>` 下强证书映射与证书映射方法等键值；强映射补丁前后行为差异大。
  4. 身份与权限上下文：4732/4728/4720/4738 与 4624/4672/4688 把证书请求者与模板/CA 权限变更、异常登录串成链。
- 模板基线参见 B-IDN-04（本卡作为 ESC9–ESC17 的审计补充，不复制既有模板基线条目）。

## 权限与前提

- 查询 CA 与 DC 的 Security 日志需管理员或授权审计账户；读取 AD 模板属性需域内只读权限，读取 CA 注册表配置需 CA 主机本地只读访问（或授权远程注册表只读，生产慎用）。
- 4886/4887/4888 依赖 CA 服务的 `Audit Certification Services` 子类别；5136/4662 依赖目录审核子类别与目标对象 SACL；`certutil -getreg` 只读读取 CA 配置，本卡不调用 `certutil -setreg`、`certutil -installcert` 等写操作。
- 只在授权隔离环境验证规则命中，不生成真实证书申请载荷、不申请签发证书、不修改模板 ACL 或 CA 设置。
- 占位符 `<DOMAIN>`、`<OBJECT_DN>`、`<CA_NAME>`、`<USER>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<TEMPLATE_NAME>` 按现场替换；输出中的序列号、Subject 与 DN 属敏感信息，不写入正式文档。

## 完整命令

```powershell
# 1) 审计子类别核对（在 CA 与 DC 上分别只读执行）
auditpol /get /subcategory:"Audit Certification Services","Audit Directory Service Changes","Audit Directory Service Access","Audit Account Management","Audit Logon"
wevtutil gl Security | Select-String -Pattern 'maxSize|retention|numberOfLogFiles'

# 2) 通用 EventData 解析函数
function Convert-EventData {
  param([System.Diagnostics.Eventing.Reader.EventLogRecord]$Evt)
  $x = [xml]$Evt.ToXml(); $d = @{}
  foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
  [pscustomobject]@{
    Time = $Evt.TimeCreated; Id = $Evt.Id
    SubjectUserName = $d['SubjectUserName']; SubjectLogonId = $d['SubjectLogonId']
    RequesterName = $d['RequesterName']; CertificateTemplate = $d['CertificateTemplate']
    Subject = $d['Subject']; SerialNumber = $d['SerialNumber']; RequestId = $d['RequestId']
    Disposition = $d['Disposition']; ObjectDN = $d['ObjectDN']
    AttributeLDAPDisplayName = $d['AttributeLDAPDisplayName']; AttributeValue = $d['AttributeValue']
    ObjectName = $d['ObjectName']; Properties = $d['Properties']; AccessMask = $d['AccessMask']
  }
}
$start = '<START_TIME>'; $end = '<END_TIME>'

# 3) CA 请求/签发/拒绝：按模板与请求者聚合，定位罕见模板与异常主体
$caEvents = Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4886,4887,4888; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object { Convert-EventData $_ }
$caEvents | Group-Object CertificateTemplate, RequesterName | Sort-Object Count | Select-Object -First 25 Count, Name
$caEvents | Where-Object { $_.CertificateTemplate -match '<TEMPLATE_NAME>' } |
  Select-Object Time, Id, RequesterName, CertificateTemplate, Subject, RequestId, Disposition | Format-Table -Wrap

# 4) CA 其他证书服务事件（4890–4898 具体编号与含义写卡时核对）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4890,4891,4892,4893,4894,4895,4896,4897,4898; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, ProviderName, Message | Select-Object -First 60

# 5) 目录变更：模板、CA 对象与强映射相关属性的 5136/4662
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=5136; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object { Convert-EventData $_ } |
  Where-Object {
    $_.ObjectDN -match 'Certificate Templates|pKIEnrollmentService|Certification Authorities' -or
    $_.AttributeLDAPDisplayName -match 'msPKI-|altSecurityIdentities|msDS-KeyCredentialLink|nTSecurityDescriptor|userCertificate|dNSHostName|servicePrincipalName'
  } | Select-Object Time, SubjectUserName, ObjectDN, AttributeLDAPDisplayName, AttributeValue | Format-Table -Wrap

Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4662; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object { Convert-EventData $_ } |
  Where-Object { $_.ObjectName -match 'Certificate Templates|pKIEnrollmentService|Public Key Services' } |
  Select-Object Time, SubjectUserName, ObjectName, AccessMask, Properties | Format-Table -Wrap

# 6) CA 主机本地只读配置核对（不修改注册表）
reg query "HKLM\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\<CA_NAME>" /v StrongCertificateBindingEnforcement 2>$null
reg query "HKLM\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\<CA_NAME>" /v CertificateMappingMethods 2>$null
certutil -getreg CA\StrongCertificateBindingEnforcement 2>$null
certutil -getreg CA\CertificateMappingMethods 2>$null

# 7) 模板关键属性与权限只读核对（RSAT）
Import-Module ActiveDirectory
Get-ADObject -SearchBase "CN=Certificate Templates,CN=Public Key Services,CN=Services,<OBJECT_DN>" -Filter { objectClass -eq 'pKICertificateTemplate' } `
  -Properties msPKI-Certificate-Name-Flag,msPKI-Enrollment-Flag,msPKI-Private-Key-Flag,msPKI-Extended-Key-Usage,msPKI-Application-Policy-List,pKIEnrollmentAccess,nTSecurityDescriptor -ErrorAction SilentlyContinue |
  Select-Object Name,msPKI-Certificate-Name-Flag,msPKI-Enrollment-Flag,msPKI-Extended-Key-Usage,msPKI-Application-Policy-List | Format-Table -Wrap
```

参数就地说明：`auditpol /get` 只读查看审核子类别；`Get-WinEvent -FilterHashtable` 按 ID 与时间窗读取日志；`reg query ... /v` 只读查询指定注册表值，`certutil -getreg` 读取 CA 配置项（均不带写入参数）；`Get-ADObject -SearchBase -Filter -Properties` 只读枚举证书模板属性；不使用 `-setreg`、模板修改或签发命令。

## 预期输出或字段样例

- 4887 合成样例（签发事件，字段以本机 XML 核对）：

```text
Time                : 2026-12-24T09:00:00Z
Id                  : 4887
RequesterName       : <DOMAIN>\<USER>
CertificateTemplate : <TEMPLATE_NAME>
Subject             : CN=<USER>,OU=<OU>,DC=<DOMAIN>
SerialNumber        : 0x<SERIAL_NUMBER>
RequestId           : <REQUEST_ID>
Disposition         : 0
```

- 注册表配置样例（合成，值类型与含义以目标补丁版本核对）：`StrongCertificateBindingEnforcement REG_DWORD 0x1`、`CertificateMappingMethods REG_DWORD 0x1f`；当强映射被关闭或映射方法允许弱映射时，应结合 KB5014754 及后续补丁核对适用范围。
- 模板属性样例（合成）：`msPKI-Certificate-Name-Flag`、`msPKI-Enrollment-Flag`、`msPKI-Extended-Key-Usage`、`msPKI-Application-Policy-List` 取值与已批准模板基线不一致；`nTSecurityDescriptor` 中新增非批准主体具有注册/写入权限。
- 判读方向：罕见模板签发量突增、同一主体短时间申请多模板、签发 Subject/SAN 与账户身份不匹配、模板/CA 对象在非维护窗口被 5136 修改、强映射配置回退，均需进入人工核查。

## 失败或空结果判据

- 4886/4887/4888 为空：`Audit Certification Services` 未启用，或查询时间窗/日志轮转导致缺失；先核对 `auditpol` 与 CA 服务日志。
- 4890–4898 字段缺失或编号含义不符：这些编号在不同 Windows Server 版本与 CA 角色下产生条件不同，写卡时核对本机事件描述，不直接套用固定规则。
- `reg query`/`certutil -getreg` 在 DC 上失败：CA 配置位于 CA 服务器本地；需在授权的 CA 主机上执行，或读取集中采集的配置基线。
- `Get-ADObject` 返回空：搜索基 `<OBJECT_DN>` 或权限不正确；确认 `CN=Public Key Services,CN=Services,CN=Configuration,<OBJECT_DN>` 路径。
- 5136/4662 为空：模板/CA 对象的 SACL 未覆盖或被日志量限制；空结果不等于模板未被修改，需与模板属性基线定期比对。
- ESC 编号判定不确定：不同 ESC 编号对应不同配置与补丁组合，单靠一条事件或单一注册表值不能定性；需按对应研究原文逐项核对涉及对象、权限与前置条件。

## 对应事件与日志字段

- Security 4886（收到证书请求）、4887（批准并签发）、4888（拒绝请求）：`RequesterName`、`CertificateTemplate`、`Subject`、`SubjectAltName`、`SerialNumber`、`RequestId`、`Disposition`、`ErrorMessage`、`CertificationAuthority`（字段名以 CA 所在版本 XML 核对）。
- Security 4890–4898（吊销/密钥归档/模板加载等证书服务事件，具体编号含义写卡时核对）；日志路径 `<LOG_PATH>` 指向 CA 的 `Security.evtx`。
- Security 5136/4662：`ObjectDN`、`ObjectName`、`AttributeLDAPDisplayName`、`AttributeValue`、`Properties`、`AccessMask`、`SubjectUserName`、`SubjectLogonId`；关注模板容器 `CN=Certificate Templates,CN=Public Key Services` 与 `pKIEnrollmentService` 对象。
- 辅助：4732/4728/4738/4720（权限与组变更）、4624/4672/4688（请求者登录与进程）、Sysmon 1/13（CA 主机进程与注册表变更）。
- AD 属性与注册表键：`msPKI-Certificate-Name-Flag`、`msPKI-Enrollment-Flag`、`msPKI-Private-Key-Flag`、`msPKI-Extended-Key-Usage`、`msPKI-Application-Policy-List`、`pKIEnrollmentAccess`、`altSecurityIdentities`、`msDS-KeyCredentialLink`、`userCertificate`、`nTSecurityDescriptor`；`HKLM\SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\<CA_NAME>` 下 `StrongCertificateBindingEnforcement`、`CertificateMappingMethods`。

## 检测规则方向与误报对照

- 规则方向：
  - 请求/签发基线：按「模板 × 请求主体 × 时间窗」建立基线，对新增模板请求者、罕见模板签发、Subject/SAN 与主体身份偏离、短时间批量签发告警。
  - 强映射与映射配置：对 `StrongCertificateBindingEnforcement` 关闭/降级、`CertificateMappingMethods` 放宽或经 5136 修改 `altSecurityIdentities`/`msDS-KeyCredentialLink` 做配置漂移检测。
  - 模板与 CA 权限变更：5136/4662 命中模板容器与 `pKIEnrollmentService` 的 `nTSecurityDescriptor`/`msPKI-*` 变更，且主体不在批准 CA 管理员清单内。
  - 关联链：4624/4672 → 4732/4728 或 5136（模板/权限变更）→ 4886/4887（异常模板签发）→ 4624/4768/4769（证书登录或 Kerberos 证书认证），按主体与时间窗串联。
  - ESC 编号映射：逐条核对 ESC9–ESC17 原文对应的对象、属性、注册表键与补丁前提，把上述观测量映射到具体编号，不以模板名直接推断编号。
- 误报来源：常规证书续期、自动注册与 GPO 证书部署、SCEP/NDES 网关、备份与 CA 迁移、`certutil` 管理操作、KB5014754 部署期间的兼容开关调整、合法新增模板与管理员授权变更。
- 调优：维护批准模板清单、允许自动注册的主体清单与 CA 维护窗口；按证书用途（客户端认证/代码签名/服务器认证）分别建基线；对 4887 只告警「相对基线新增的模板-主体组合」，降低常规续期噪声；模板基线复用 B-IDN-04，本卡只补 ESC9–ESC17 的审计观测与规则方向。

## 来源与许可

- 来源：Microsoft Learn，事件 4886/4887/4888 与证书服务审计（<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-certification-services>）、KB5014754 证书映射更新（<https://support.microsoft.com/>）、AD CS 证书模板与 `certutil -getreg` 文档；SpecterOps《Certified Pre-Owned》与后续 ESC9–ESC17 公开研究（<https://posts.specterops.io/>，按原许可阅读与核对）；MITRE ATT&CK T1649、T1098（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开文档与研究整理；ESC9–ESC17 编号定义、适用补丁与默认强映射模式随微软更新变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读命令，MIT 许可；Microsoft 文档与 SpecterOps 研究按各自发布者许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于已授权 AD CS 与域控的只读审计；不申请/签发/吊销证书，不修改模板、CA 配置或注册表，不输出真实序列号、Subject 与账户 DN。

## 证据状态

文档核对。命令、事件 ID、字段与检测方向依据官方文档与公开研究整理，未在真实 CA/域控或靶场运行，未采集实际签发日志；示例为合成值。ESC9–ESC17 各编号与具体补丁前提需在目标环境对照原文与版本核对。
