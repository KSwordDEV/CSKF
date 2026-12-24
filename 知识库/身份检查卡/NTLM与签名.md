# NTLM 与 SMB 签名配置（B-IDN-03）

适用系统与版本：Windows Server 2016/2019/2022/2025 与 Windows 10/11；SMBv2/v3（PowerShell `Get-SmbServerConfiguration`、`Get-SmbClientConfiguration`）、LDAP（Windows AD DC）、Nmap 7.x `smb-security-mode` ｜ 权限与前提：本机管理员或 SYSTEM 读取 Schannel/LSA/SMB 注册表与 SMB 配置；域控管理员或 GPO 读取权限查看生效策略；事件日志读取权限；对 `<TARGET_IP>:445` 的 Nmap 探测须在授权范围内 ｜ 完整命令：`Get-SmbServerConfiguration | Select-Object EnableSecuritySignature,RequireSecuritySignature,EncryptData,EnableSMB1Protocol,EnableSMB2Protocol`、`Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' | Select-Object LmCompatibilityLevel`、`Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624} | Where-Object { $_.Message -match 'NTLM' }` ｜ 预期输出或字段样例：`RequireSecuritySignature : True`、`LmCompatibilityLevel : 5`、`LDAPServerIntegrity : 2`、`LdapEnforceChannelBinding : 2`、`AuthenticationPackageName: NTLM` ｜ 失败或空结果判据：注册表值缺失表示使用系统默认，需结合 OS 版本与 GPO 生效结果判读；未启用 NTLM 审核时无 4624/4776 不代表无 NTLM 流量；`smb-security-mode` 返回 `signing disabled` 即存在中继风险，需区分服务端与客户端配置 ｜ 对应事件与日志字段：Security 4624（`AuthenticationPackageName`、`LmPackageName`、`LogonType`）、4776（`TargetUserName`、`WorkstationName`、`Status`）、4648、Domain Controller Directory Service 2887/2888/2889（LDAP 签名与通道绑定，具体语义写卡时核对）；`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：Microsoft SMB Signing / LDAP Server Signing / LDAP Channel Binding / NTLM 文档（库内固定原文，Microsoft 文档许可）、Nmap（NPSL）｜ 证据状态：文档核对

认证中继机制与上游文档见库内 [NTLM与认证中继](../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md)、[SMB 签名](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/smb-signing.md)、[LDAP 签名](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/ldap-signing.md) 与 [LDAP 通道绑定](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/ldap-channel-binding.md)。

## 适用系统与版本

- SMB：Windows Server 2012 及以后通过 `Get-SmbServerConfiguration` / `Get-SmbClientConfiguration` 与 `Set-SmbServerConfiguration` 管理；SMBv1 应禁用，SMBv2/v3 服务端与客户端签名分别由 `RequireSecuritySignature` / `EnableSecuritySignature` 控制，推荐服务端 `RequireSecuritySignature=True`、客户端 `RequireSecuritySignature=True`（或按 GPO「Microsoft 网络服务器/客户端：始终对通信进行签名」）。
- NTLM：LSA 策略 `LmCompatibilityLevel`（5 = 仅发送 NTLMv2 响应，拒绝 LM/NTLMv1；具体等级语义按 Microsoft 文档核对），域级通过「网络安全: 限制 NTLM」策略组配置入站/出站/域内审核与阻断。
- LDAP：域控 `LDAPServerIntegrity`（`2` = 要求签名；`1` = 协商签名；`0` = 不要求）与 `LdapEnforceChannelBinding`（`2` = 始终强制 EPA 通道绑定；`1` = 支持时强制；`0` = 不强制），键位于 `HKLM:\SYSTEM\CurrentControlSet\Services\NTDS\Parameters`。
- EPA（Extended Protection for Authentication）：通过 TLS 通道绑定把认证与通道绑定，常用于 LDAPS、IIS/Exchange 与 AD CS Web 注册端点；配置值与版本条件写卡时核对。

## 权限与前提

- 本机注册表与 SMB cmdlet 需管理员权限；`Get-GPOReport` 需对 SYSVOL 与 GPO 对象有读权限；DC 安全日志与目录服务日志需事件日志读取权限。
- 策略「审核登录事件」「审核凭据验证」「审核目录服务访问」须已启用，否则只能确认配置现状，无法用事件证明确有 NTLM 流量。
- 对 `<TARGET_IP>:445` 的 Nmap 脚本会发起 SMB 协商，仅用于自有或授权内网资产；生产网执行前确认不会影响老旧打印/存储设备。
- 修改签名策略会导致不支持签名的旧客户端断连，本卡仅读取与核对，不执行 `Set-*` 或注册表写入。

## 完整命令

### 1. SMB 签名与 SMBv1 配置

```powershell
# 服务端与客户端有效配置；EncryptData 为 SMB3 加密，不能替代签名
Get-SmbServerConfiguration |
  Select-Object EnableSecuritySignature,RequireSecuritySignature,EncryptData,EnableSMB1Protocol,EnableSMB2Protocol
Get-SmbClientConfiguration |
  Select-Object EnableSecuritySignature,RequireSecuritySignature,EnableSMB1Protocol

# 注册表兜底核对（旧版本或无 Smb cmdlet 时）
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters' |
  Select-Object EnableSecuritySignature,RequireSecuritySignature,DisableUnsignedAccess,Smb1
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters' |
  Select-Object EnableSecuritySignature,RequireSecuritySignature
```

### 2. LSA / NTLM 与 LDAP 签名、通道绑定

```powershell
# LmCompatibilityLevel、扩展保护与 NTLM 限制相关键值；不存在即沿用系统/GPO 默认
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' |
  Select-Object LmCompatibilityLevel,RestrictNTLMInDomain,AuditNTLMInDomain,ExtendedProtectionForAuthentication
Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa\MSV1_0' -ErrorAction SilentlyContinue |
  Get-ItemProperty | Select-Object PSChildName,RestrictSendingNTLMTraffic,AuditReceivingNTLMTraffic

# 仅在域控上读取 LDAP 签名与通道绑定设置
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\NTDS\Parameters' |
  Select-Object LDAPServerIntegrity,LdapEnforceChannelBinding

# 域级 GPO 中的 NTLM 限制/签名策略明文检索
Import-Module GroupPolicy
Get-GPOReport -All -ReportType Xml -Path <GPO_REPORT_DIR>
Select-String -Path '<GPO_REPORT_DIR>\*.xml' -Pattern 'RestrictNTLM|AuditNTLM|LmCompatibilityLevel|RequireSecuritySignature|LDAPServerIntegrity|LdapEnforceChannelBinding'
```

参数就地说明：`Get-GPOReport -All -ReportType Xml` 导出全部 GPO 为 XML，再用 `Select-String` 定位策略节点；具体策略名与注册表值映射以目标 Windows Server 版本的 GPO 设置说明为准（写卡时核对）。

### 3. 远端 SMB 签名状态与 NTLM 实际使用

```bash
# Nmap NSE 探测远端 445 的签名状态；输出 signing enabled and required / enabled but not required / disabled
nmap --script smb-security-mode -p 445 <TARGET_IP>
```

```powershell
# 在 DC 上统计近期 NTLM 认证：4624 中 AuthenticationPackageName=NTLM，4776 为凭据验证事件
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4776,4648} -MaxEvents 500 |
  Where-Object { $_.Message -match 'NTLM' } |
  Select-Object TimeCreated,Id,ProviderName,Message

# 在成员主机上核实本机登录会话与当前进程的 NTLM 使用线索
Get-CimInstance Win32_LogonSession | Select-Object LogonId,LogonType,AuthenticationPackage,StartTime
```

### 4. LDAP 签名/通道绑定拒绝事件

```powershell
# Directory Service 日志中的 LDAP 签名/通道绑定相关事件（具体事件 ID 语义按目标版本核对）
Get-WinEvent -FilterHashtable @{LogName='Directory Service'; Id=2887,2888,2889} -MaxEvents 50 |
  Select-Object TimeCreated,Id,ProviderName,Message
```

## 预期输出或字段样例

- SMB 合成输出：`EnableSecuritySignature : True`、`RequireSecuritySignature : True`、`EncryptData : False`、`EnableSMB1Protocol : False`、`EnableSMB2Protocol : True`。
- NTLM/LDAP 合成输出：`LmCompatibilityLevel : 5`、`LDAPServerIntegrity : 2`、`LdapEnforceChannelBinding : 2`、`ExtendedProtectionForAuthentication : 1`。
- Nmap 合成输出：`| smb-security-mode:` / `|   account_used: guest` / `|   authentication_level: user` / `|   challenge_response: supported` / `|_  message_signing: required`。
- 4624 合成字段：`AuthenticationPackageName: NTLM`、`LmPackageName: NTLM V2`、`LogonType: 3`、`TargetServerName: <HOSTNAME>`、`WorkstationName: <SOURCE_HOST>`、`Status: 0x0`。

## 失败或空结果判据

- **注册表键或值为空**：Windows 在未显式配置时使用系统默认基线（不同版本默认值不同）；结合 `gpresult /h <GPRESULT_HTML>` 与 Microsoft 对应版本的默认策略表判定，不能记作「未配置」。
- **GPO 导出无匹配项**：策略可能通过本地安全策略或 MDM 下发，或该域未配置相关设置；在目标主机侧用 `gpresult /r` 核对生效 GPO 列表。
- **无 4624/4776 NTLM 事件**：审核子类别未开（核查 `auditpol /get /subcategory:"Logon"` 与 `"Credential Validation"`）或日志已轮转；空结果不证明环境无 NTLM 流量。
- **`smb-security-mode` 报 `message_signing: disabled` 或 `supported but not required`**：服务端允许未签名 SMB，存在 NTLM 中继横向风险；记录资产与所需业务，按变更流程开启强制签名并先测兼容性。
- **Nmap 扫描报 ` SMB1 disabled` 或连接被拒**：旧脚本依赖 SMBv1 时可能无完整结果，改用 SMBv2 兼容的 Nmap 版本或本机 `Get-SmbServerConfiguration` 核对；区分「扫描失败」与「服务未开放」。
- **目录服务 2887/2888/2889 无输出**：LDAP 签名与通道绑定尚未强制或审核未启用；事件 ID 与含义随 Windows Server 版本核对，不把事件条数直接当作强制状态。

## 对应事件与日志字段

- DC/成员主机 Security 日志 `<LOG_PATH>`：事件 ID `4624`（登录成功，字段 `AuthenticationPackageName`、`LmPackageName`、`LogonType`、`TargetServerName`、`WorkstationName`、`IpAddress`、`Status`）、`4776`（凭据验证，字段 `TargetUserName`、`WorkstationName`、`Status`、`FailureReason`）、`4648`（显式凭据，字段 `TargetServerName`、`SubjectUserName`）、`4672`（特殊权限）。
- DC Directory Service 日志 `<LOG_PATH>`：事件 ID `2887`/`2888`/`2889` 与 LDAP 签名、通道绑定拒绝相关，具体编号与文本写卡时核对；Windows 版本差异较大，必要时以本机事件查看器筛选提供程序 `Directory-Services-SAM`/`NTDS` 核对。
- Netlogon/SMB 相关：System 日志中 `Netlogon` 与 `SMBServer` 提供程序事件 ID 写卡时核对；字段 `ServerName`、`ClientName`、`Status`。
- 注册表路径：`HKLM:\SYSTEM\CurrentControlSet\Control\Lsa`（`LmCompatibilityLevel`、`RestrictNTLMInDomain`、`AuditNTLMInDomain`）、`...\Lsa\MSV1_0`（`RestrictSendingNTLMTraffic`、`AuditReceivingNTLMTraffic`）、`...\Services\LanmanServer\Parameters`、`...\Services\LanmanWorkstation\Parameters`、`...\Services\NTDS\Parameters`（`LDAPServerIntegrity`、`LdapEnforceChannelBinding`）。
- 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<HOSTNAME>`、`<SOURCE_HOST>`、`<GPO_REPORT_DIR>`、`<GPRESULT_HTML>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- Microsoft Docs: SMB Signing / Server and Client Configuration（Microsoft），库内全文 [smb-signing.md](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/smb-signing.md) 与 [smb-signing-overview.md](../安全开发/公开漏洞分析/初始访问与多阶段利用/局域网名称解析欺骗/上游原文/windowsserverdocs/WindowsServerDocs/storage/file-server/smb-signing-overview.md)；版本：WindowsServerDocs 固定快照（提交写卡时核对）；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：SMB 签名强制与中继防护。
- Microsoft Docs: LDAP Server Signing Requirements（Microsoft），库内全文 [ldap-signing.md](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/ldap-signing.md)；版本：同上；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：域控 LDAP 签名策略与兼容性。
- Microsoft Docs: LDAP Channel Binding and LDAP Authentication Extended Protection（Microsoft），库内全文 [ldap-channel-binding.md](../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/ldap-channel-binding.md)；版本：同上；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：EPA 与通道绑定强制条件。
- Microsoft Docs: Microsoft NTLM / Network Security: Restrict NTLM（Microsoft），库内 [microsoft-ntlm.md](../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/microsoft-ntlm.md) 与在线文档 https://learn.microsoft.com/windows/security/threat-protection/security-policy-settings/network-security-restrict-ntlm-restrict-ntlm-in-domain ；版本：写卡时核对；取得时间 2026-12-24；许可：Microsoft 文档许可；适用条件：NTLM 版本与域级审核/阻断策略。
- Nmap `smb-security-mode` NSE 文档（Nmap Project），https://nmap.org/nsedoc/scripts/smb-security-mode.html ；版本：Nmap 7.x；取得时间 2026-12-24；许可：Nmap Public Source License；适用条件：授权网段内远端 SMB 签名状态只读探测。

## 证据状态

证据状态：文档核对

命令与字段依据库内 Microsoft 固定原文与 Nmap 文档整理，未连接真实域控或主机读取注册表与事件日志；示例输出为合成示意。
