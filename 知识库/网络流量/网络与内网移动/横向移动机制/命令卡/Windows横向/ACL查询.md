# ACL 与对象权限查询命令（R-WIN-18）

- 服务：Windows 文件系统与 Active Directory 对象 DACL 查询、PowerView 危险 ACL 扫描（SMB/LDAP/RPC） ｜ 端口：445/tcp（SMB）、389/636/tcp（LDAP/LDAPS）、135/tcp（RPC） ｜ 动作：查看文件、目录与 AD 对象的 ACL、所有者、继承权限及指定主体有效 ACE，用 PowerView 解析单对象 DACL 并扫描域内危险 ACE ｜ 工具：`Get-Acl`、`icacls.exe`、`dsacls.exe`、`impacket-dacledit`、`PowerView.ps1`（`Get-DomainObjectAcl`/`Find-InterestingDomainAcl`） ｜ 适用系统与版本：Windows PowerShell 5.1（PowerView 归档脚本，`#requires -version 2`）与 Windows PowerShell 7.4.15；Windows 10/11/Server 内置 `icacls.exe`、`dsacls.exe`；PowerSploit 提交 `d943001a`（2020-08-17）；Impacket v0.13.1 ｜ 前提：已获授权目标；本地 ACL 查询需要文件/目录读取权限；AD ACL 查询需要目录对象读取权限和可达域控；PowerView 的域级扫描会产生大量 LDAP 读取，只在授权靶场使用 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<PATH>`、`<OBJECT_DN>`、`<GROUP>`、`<PRINCIPAL>`、`<ACL_FILE>`、`<POWERVIEW_SCRIPT>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-178 补写）

## 文件与目录 ACL 查询

`Get-Acl -Path '<PATH>' | Format-List Path,Owner,AccessToString`
条件：需要查看本地或已授权共享路径的所有者与完整 ACL 文本表示时使用。
作用：返回路径、所有者与访问控制项摘要；本地文件路径已在隔离主机实测可读取。
`Get-Acl -Path '<PATH>' | Select-Object -ExpandProperty Access | Format-Table IdentityReference,FileSystemRights,AccessControlType,IsInherited`
条件：需要逐条核对 ACE、权限类型和是否继承时使用。
作用：展开 ACL 访问规则对象，适合发现额外写权限、继承权限和异常主体。
`icacls '<PATH>'`
条件：需要系统自带命令行方式查看文件或目录 DACL 时使用。
作用：输出身份、权限掩码和继承标记；本机已实测 `icacls` 输出权限（如 `(I)(M)`、`(I)(F)`）与 `Get-Acl` 可交叉核对。
`icacls '<PATH>' /save <ACL_FILE> /T`
条件：需要在测试前保存目录 ACL 基准以便恢复核对时使用。
作用：将 ACL 保存为文件；修改权限前应保留恢复基准，避免不可逆变更。

## Active Directory 对象 ACL 查询

`Get-Acl -Path 'AD:<OBJECT_DN>'`
条件：已加载 ActiveDirectory 模块且当前主机/凭据可访问目录提供程序时使用。
作用：通过 AD 提供程序读取对象的 Owner 与 Access 规则；路径应为可分辨名称。
`(Get-Acl -Path 'AD:<OBJECT_DN>').Access | Format-Table IdentityReference,ActiveDirectoryRights,AccessControlType,IsInherited`
条件：需要展开 AD 对象 ACE 并查看 `ActiveDirectoryRights` 时使用。
作用：查看目录对象权限类型，例如 `GenericAll`、`WriteDacl`、`ExtendedRight` 等；应与目标对象类型和业务用途结合判断。
`dsacls "\\<DC>\<OBJECT_DN>"`
条件：RSAT 目录服务工具可用，需要核对特定域控上的对象 ACL 时使用。
作用：显示对象的 DACL 和安全描述符；对象路径遵循 RFC 1779 可分辨名称格式，具体参数可用 `dsacls /?` 核对。
`dsacls "\\<DC>\<OBJECT_DN>" /I:T`
条件：需要显示继承权限并确认继承来源时使用。
作用：按 `dsacls` 的 `/I` 继承选项输出 ACE；只读查询不应携带 `/G`、`/R`、`/D` 等修改参数。
`Get-ADUser -Identity <USER> -Properties nTSecurityDescriptor`
条件：需要查看用户对象安全描述符原始属性时使用。
作用：读取用户对象的 `nTSecurityDescriptor`，可结合 `Get-Acl` 或对象属性分析权限。

## Impacket DACL 读取与核对

`impacket-dacledit '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -target-dn '<OBJECT_DN>' -principal '<PRINCIPAL>' -action read`
条件：Linux 客户端已安装 Impacket v0.13.1，已获授权目标对象和域账户，需要从 LDAP 读取 DACL 时使用。
作用：以 `read` 动作解析目标对象 DACL 并针对指定主体显示匹配 ACE；`-principal` 可用名称、SID 或 DN。
`impacket-dacledit '<DOMAIN>/<USER>@<DC>' -hashes :<NTHASH> -dc-ip <DC> -target-dn '<OBJECT_DN>' -principal '<PRINCIPAL>' -action read`
条件：已持有有效 NTLM 哈希且目标允许哈希认证时使用。
作用：以哈希认证读取 DACL；认证失败与 ACL 读取权限不足需分别判断。

## PowerView ACL 枚举（R-KALI-178 补写）

PowerView 是脚本而非已安装模块；以下命令默认先执行第一条加载脚本，后续在同一 PowerShell 会话运行；`Invoke-ACLScanner` 是 `Find-InterestingDomainAcl` 的别名。

`powershell -NoProfile -ExecutionPolicy Bypass -Command ". <POWERVIEW_SCRIPT>; Get-DomainObjectAcl -Identity '<OBJECT_DN>' -ResolveGUIDs -Server <DC>"`
条件：在授权 Windows 主机加载 PowerView，且当前账号可读取目标对象的 `nTSecurityDescriptor` 时使用；仅做只读解析。
作用：按 SamAccountName 或 DN 读取对象 DACL；`-ResolveGUIDs` 把权限 GUID 解析为名称，`-Sacl` 读取 SACL（需要相应权限），`-Rights`/`RightsFilter` 可筛选；输出 ACE 的 principal、rights、access type 与继承标记，不修改 ACL。

`Get-DomainObjectAcl -Identity '<GROUP>' -ResolveGUIDs -Rights WriteMembers -Server <DC>`
条件：已确定组对象，需要筛查允许修改组成员的 ACE 时使用；只读。
作用：用 `WriteMembers` 过滤与组成员写入相关的权限；无输出可能是没有显式授权、权限来自继承/组或 SID 未解析，不能直接断定组安全；结合对象 ACL 与 `dsacls`/`dacledit` 复核。

`Find-InterestingDomainAcl -ResolveGUIDs -Server <DC>`
条件：授权靶场中需要做域级危险 ACL 初筛时使用；会遍历大量对象并产生明显 LDAP 读取，建议在维护窗口并先用 `-LDAPFilter`/`-SearchBase` 缩小范围。
作用：对域内对象 ACL 做启发式扫描，筛出非内置主体且具有可修改权限的 ACE；`-ResolveGUIDs` 解析权限名，`-RightsFilter` 可限定权限；输出只是候选，需回到具体对象、继承链和主体身份验证，不能当作可利用性结论。

## 本机测量与判读说明

本机 Windows PowerShell 7.4.15 已实测 `Get-Acl` 读取临时文件 Owner/Access 规则，以及 `icacls` 输出相同文件 DACL；`dsacls /?` 已核对语法，支持 RFC 1779 对象路径和 `/I:TSP`、`/G`、`/R`、`/D` 等选项。Impacket v0.13.1 `dacledit.py -h` 已核对 `-target-dn`、`-principal`、`-action read/write/remove/backup/restore`、`-rights` 等参数。本机没有域控，AD 对象 ACL 的实际输出需在授权域靶场复核。

## 预期输出与失败分支

- `Access is denied`、`拒绝访问`：调用账户缺少文件/目录读取或 AD 对象读取权限；非提权会话可能无法读取某些安全描述符。
- `找不到运行 Active Directory Web 服务的默认服务器。` 或 AD 提供程序错误：当前主机未加入域、AD Web 服务不可达或 `AD:` 路径无法解析。
- `dsacls` 报对象路径格式错误：核对 RFC 1779 DN 中的逗号、转义字符与 `\\<DC>\` 前缀；域名或端口不一致时检查目标域控。
- `impacket-dacledit` 报 `LDAPInvalidCredentialsResult`、`invalidCredentials`：用户名、域、口令或哈希格式错误；LDAP 签名要求不满足时排查通道绑定与签名策略。
- ACL 中没有目标主体：可能权限来自组、SID 映射缺失或继承/对象类型不匹配；不要把“未直接显示主体”当作没有权限。
- `Get-Acl` 在 AD 对象上显示异常属性：先把 `nTSecurityDescriptor` 与 `dsacls`/`dacledit` 结果交叉核对，避免只凭表格列判断 DACL。
- `Get-DomainObjectAcl` 报“无法识别”：PowerView 尚未加载或执行策略阻止脚本；先在当前会话点号加载 `<POWERVIEW_SCRIPT>`，确认路径与 PowerShell 位数。
- `Get-DomainObjectAcl` 返回空或权限错误：当前账号可能无权读取目标 `nTSecurityDescriptor`，或 `-Identity` 的 DN/SamAccountName 写错；无输出不等于对象没有危险 ACE。
- `-ResolveGUIDs` 仍显示 GUID：GUID 映射可能缺失或跨域对象未解析；结合 `Get-DomainGUIDMap`、`dsacls`/`dacledit` 与原始 `ObjectAceType` 判读，不要直接忽略。
- `-Rights WriteMembers` 无结果：权限可能来自继承、父组或间接成员关系；用完整 DACL、`dsacls` 和组嵌套关系复核，不要把单次筛选当作组安全结论。
- `Find-InterestingDomainAcl` 结果为空或过多：它是启发式筛选（非内置主体 + 可修改权限），会受 SID 映射、继承和筛选范围影响；结合 `-LDAPFilter`/`-SearchBase` 缩小并手工验证，不能当作全量风险清单。
- `-Sacl` 报拒绝访问：读取 SACL 需要 `SeSecurityPrivilege`/相应权限；失败时只保留 DACL 结果并说明未覆盖 SACL。
- 本卡命令只读；如需修改 ACL，先保存 `icacls /save` 或对象安全描述符基线，按最小权限执行并准备恢复，不能把扫描结果直接用于批量改权。

## 对应检测观测

- 文件与共享：Windows Security 4663（对象访问）、4656（句柄请求）、5140/5145（共享访问）；`icacls`/`Get-Acl` 的批量读取通常表现为对多个路径的连续访问。
- 目录对象：启用目录服务访问审计时的 4662（`Read Property` 等访问掩码）、5136（对象属性修改）以及 LDAP 查询流量；针对 `nTSecurityDescriptor` 或 `msDS-AllowedToActOnBehalfOfOtherIdentity` 的读取需重点核对。
- 端点：`dsacls.exe`、`icacls.exe`、PowerShell 脚本块日志和 Impacket Python 命令行参数；本地 ACL 修改还应关注 4670（权限更改）以及备份/恢复操作。
- 权限变更后续：DACL 修改后如果出现新授权主体访问、Kerberos 票据异常或高权限操作，应与本卡读取阶段的事件时间线关联。
- PowerView ACL 扫描：`Get-DomainObjectAcl`/`Find-InterestingDomainAcl` 会产生大量 LDAP 读取（4662 `Read Property`，尤其 `nTSecurityDescriptor`）、PowerShell 4688/4104 与脚本加载记录；域级扫描可能持续较久，需与正常 BloodHound/资产盘点区分。
- ATT&CK：对象权限与组成员发现对应 T1069.002（Domain Groups）与 T1087.002（Domain Account）；ACL 读取本身不改变权限，若后续出现 5136/4670 变更应另立事件调查。

## 来源与许可

- Microsoft PowerShell `Get-Acl` 文档与 Windows 10 Pro 本机实测：文件 Owner/Access 规则读取与 `icacls` 交叉核对（2026-12-23）。
- Microsoft `dsacls` 文档与本机 `dsacls /?` 输出：RFC 1779 对象路径、`/I:TSP`、`/G`、`/R`、`/D`、`/S`、`/T`、`/A` 等参数（2026-12-23）。
- Impacket v0.13.1（Kali Linux 本机安装）：`dacledit.py -h` 参数核对（2026-12-23）；实际 AD 对象 DACL 读取需在授权域靶场验证。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [AD 枚举命令](AD枚举.md) ｜ [RBCD 与 Shadow Credentials](RBCD与ShadowCredentials.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 审计证据](../../../../../检测响应/Windows审计证据/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
- R-KALI-178 补写（`文档核对`）：PowerSploit 提交 `d943001a`（2020-08-17，BSD-3-Clause）的 `Recon/PowerView.ps1`（库内归档副本 SHA-256 `507E8666C239397561C58609F7EA569C9C49DDBB900CD260E7E42B02D03CFD87`，与上游一致），核对 `Get-DomainObjectAcl` 的 `-Identity`/`-ResolveGUIDs`/`-Sacl`/`-Rights` 与 `Find-InterestingDomainAcl` 的 `-ResolveGUIDs`/`-RightsFilter`/`-LDAPFilter`/`-SearchBase`，以及 `Invoke-ACLScanner` 别名；未运行 PowerView 或域级 ACL 扫描。取得 2027-01-01 UTC。
