# 域账户与 SPN 查询（R-IDN-11）

- 服务：Active Directory 用户账户、属性、SPN 与域对象（域/用户/计算机/DC）查询 ｜ 端口：389/tcp、636/tcp、445/tcp（SAMR） ｜ 动作：枚举域用户、读取单账户属性、查询 SPN 与账户状态字段、用 PowerView 列出域/用户/计算机/域控、用 SAMR 读取用户字段 ｜ 工具：PowerShell ActiveDirectory、`PowerView.ps1`（`Get-Net*`/`Get-Domain*` 别名）、`impacket-GetADUsers`、`impacket-GetUserSPNs`、`impacket-samrdump`、`ldapsearch`、`nxc` ｜ 适用系统与版本：Windows PowerShell 5.1（PowerView 归档脚本，`#requires -version 2`）与 Windows PowerShell 7.4.15（ActiveDirectory 模块 1.0.1.0）；PowerSploit 提交 `d943001a`（2020-08-17）；Kali GNU/Linux Rolling（Impacket 0.13.1、`impacket-samrdump` 包装器、ldapsearch 2.6.14、NetExec 1.5.1） ｜ 前提：已授权 AD 测试域；有效域账号或可读取目录的凭据；SAMR 需要 445/tcp 与相应 SMB 权限；非域主机运行 ActiveDirectory cmdlet 会提示找不到 AD Web 服务；PowerView 只在授权 Windows 主机加载 ｜ 占位符：`<DC>`、`<DC_IP>`、`<DOMAIN>`、`<DOMAIN_DN>`、`<USER>`、`<PASSWORD>`、`<LDAP_PORT>`、`<TARGET_USER>`、`<POWERVIEW_SCRIPT>` ｜ 证据状态：文档核对（原卡）；文档核对（R-KALI-177 补写）

## PowerShell 查询用户与 SPN

`Get-ADUser -Filter * -Properties servicePrincipalNames,lastLogonTimestamp,memberOf -Server <DC>`
条件：在已安装 ActiveDirectory 模块的主机上运行，且账号有目录读取权限时使用。
作用：枚举域用户及 SPN、最近登录时间和组成员关系；输出量可能较大，建议加 `-ResultSetSize` 或针对部门/OU 缩小范围。

`Get-ADUser -Identity '<TARGET_USER>' -Properties * -Server <DC>`
条件：已掌握目标 sAMAccountName、UPN 或 DN，需要核查账户属性时使用。
作用：读取指定用户的全部可读属性，包括 `servicePrincipalNames`、`userAccountControl`、`pwdLastSet`、`lastLogonTimestamp`、`memberOf`、`msDS-AllowedToDelegateTo` 与 `msDS-AllowedToActOnBehalfOfOtherIdentity`；敏感字段不得写入共享报告。

## Impacket 枚举与 SPN 查询

`impacket-GetADUsers <DOMAIN>/<USER>:<PASSWORD> -all -dc-ip <DC_IP>`
条件：需要跨平台从授权测试机枚举用户列表时使用。
作用：通过 LDAP 查询 AD 用户信息；`-all` 包含未设置邮箱和禁用账户，便于比较账户状态；失败时检查域名称、凭据和 `-dc-ip`。

`impacket-GetUserSPNs <DOMAIN>/<USER>:<PASSWORD> -dc-ip <DC_IP>`
条件：只读枚举域内配置了 SPN 的服务账户及其权限信息时使用。
作用：查询带 SPN 的用户对象并列出服务主体名；本命令不加 `-request` 时只做枚举，不加请求票据，因此不会生成 Roast 请求；输出为空应结合 ldapsearch 与权限复核。

## ldapsearch 与 NetExec 交叉核对

`ldapsearch -x -H ldap://<DC_IP>:<LDAP_PORT> -D '<USER>@<DOMAIN>' -w '<PASSWORD>' -b '<DOMAIN_DN>' '(&(objectCategory=person)(objectClass=user)(servicePrincipalName=*))' sAMAccountName servicePrincipalName`
条件：需要直接检查 SPN 属性、排除 PowerShell/Impacket 解释差异时使用。
作用：按 LDAP 筛选只返回带 SPN 的用户对象及两个关键属性；核对 `servicePrincipalName` 数量、类型（如 CIFS、HTTP、MSSQLSvc）和所属账户。

`nxc ldap <DC_IP> -u <USER> -p <PASSWORD> --users`
条件：已授权使用 NetExec 并且 LDAP 端口可达时使用。
作用：通过 LDAP 枚举域用户，输出用户名、描述等字段；若提示签名/通道绑定或认证失败，检查 LDAP 策略、账号口令和协议参数。

## PowerView 域与对象枚举（R-KALI-177 补写）

PowerView 是脚本而非已安装模块，以下命令默认在同一 PowerShell 会话中先执行第一条；`Get-Net*` 是 `Get-Domain*` 的别名。

`powershell -NoProfile -ExecutionPolicy Bypass -Command ". <POWERVIEW_SCRIPT>; Get-NetDomain"`
条件：在授权 Windows 主机加载 PowerView 并读取当前域对象时使用；`-ExecutionPolicy Bypass` 只影响当前进程。
作用：点号加载脚本后调用 `Get-NetDomain`（`Get-Domain` 别名）返回当前域对象；加 `-Domain <DOMAIN>` 指定域，`-Credential` 使用替代凭据；只读，不修改目录。

`Get-NetUser -Properties samaccountname,description,lastlogontimestamp,pwdlastset,useraccountcontrol -Server <DC>`
条件：已加载 PowerView，需要列出域用户并限制输出字段时使用；全量结果可能很大，先缩小范围。
作用：`Get-NetUser`（`Get-DomainUser` 别名）查询用户；`-Properties` 只取指定属性，`-Server` 绑定指定 DC，省略 `-Domain` 时用当前域；可用 `-LDAPFilter`、`-SearchBase` 进一步筛选。

`Get-DomainUser -PreauthNotRequired -Properties samaccountname,useraccountcontrol -Server <DC>`
条件：需要筛选“不要求 Kerberos 预认证”的账户（AS-REP Roasting 候选）时使用；仅做只读枚举。
作用：按 `userAccountControl` 的 `DONT_REQ_PREAUTH` 位过滤用户；结果只是候选，是否可破解需另行授权验证，不能直接推断账户口令强度。

`Get-NetComputer -Properties dnshostname,operatingsystem,operatingsystemversion,useraccountcontrol -Server <DC>`
条件：需要枚举域内计算机、操作系统版本与账户控制位时使用。
作用：`Get-NetComputer`（`Get-DomainComputer` 别名）列出计算机对象；`-Properties` 限制字段；`-Unconstrained`、`-TrustedToAuth` 可筛委派相关主机，但需在授权范围内另行验证。

`Get-NetDomainController -Domain <DOMAIN>`
条件：需要列出指定域的域控并核对名称/站点时使用；默认 .NET 方法失败时可加 `-LDAP`。
作用：`Get-NetDomainController`（`Get-DomainController` 别名）默认用 .NET 方法返回域控；`-LDAP` 改用 LDAP 查询并返回自定义对象，`-Server` 指定绑定 DC（指定 `-Server` 时源码走 LDAP 路径）；跨林或防火墙限制时先确认可达性。

## SAMR 用户枚举（R-KALI-177 补写）

`impacket-samrdump '<DOMAIN>/<USER>:<PASSWORD>@<DC_IP>' -csv`
条件：需要通过 SAMR 读取域用户字段（RID、登录次数、口令最后设置时间、禁用状态等）时使用；需要 445/tcp 与 SAMR 权限。
作用：通过 SMB 命名管道 `\pipe\samr` 枚举用户；`-csv` 输出表头 `#Name,RID,FullName,PrimaryGroupId,BadPasswordCount,LogonCount,PasswordLastSet,PasswordDoesNotExpire,AccountIsDisabled,AdminComment,UserComment,ScriptPath`；与 LDAP 字段可能不同，输出按敏感账户数据处理。

## 预期输出与失败分支

- `Get-ADUser` 返回“找不到运行 Active Directory Web 服务的默认服务器”：当前主机不在域或无法访问 ADWS；改用 `ldapsearch` 或带有 RSAT/ADWS 可达的域内主机。
- `impacket-GetADUsers` 返回 `[-] Could not get information...` 或认证错误：核对 `<DOMAIN>/<USER>:<PASSWORD>`、`-dc-ip`、DNS 解析与 LDAP 端口；不要用 IP 代替域名时忽略 Kerberos/SPN 差异。
- `impacket-GetUserSPNs` 返回空结果：可能是确实没有用户 SPN、账号无权读取，或筛选条件受 LDAP 权限限制；用 `ldapsearch`、PowerShell 与域侧管理员结果对照。
- `ldapsearch` 报 `Insufficient access`、`Operations error`：检查 Base DN 是否写错、是否需 LDAPS、账号是否被要求签名/通道绑定。
- `nxc` 报 `LDAP signing`、认证失败或超时：核对目标地址、域参数和策略，不要把认证失败误记为“未配置 SPN”。
- `Get-NetUser`/`Get-NetDomain` 报“无法识别”：PowerView 尚未加载或执行策略阻止脚本；先在当前会话点号加载 `<POWERVIEW_SCRIPT>`，确认 PowerShell 位数与脚本路径，不要在未加载时反复重试。
- `Get-DomainUser` 查询失败或返回空：确认主机已加入域、`-Server` 指向可访问 DC、账号有读取权限；`-Verbose` 查看绑定/筛选错误；`-PreauthNotRequired` 为空不等于不存在 AS-REP 候选。
- `Get-NetDomainController` 默认 .NET 方法失败：跨林、防火墙或 DNS 限制时改用 `-LDAP` 并指定 `-Server`；仍失败时回到 `nltest`/`Get-ADTrust` 等通道核对，不把失败当作没有域控。
- `impacket-samrdump` 报 `STATUS_ACCESS_DENIED`、`rpc_s_access_denied` 或超时：检查 445/tcp、SMB 签名、账号权限与 SAMR 限制；`-target-ip` 可在目标名与地址不一致时指定实际地址。
- `-csv` 解析异常：`samrdump` 会把注释中的逗号替换为点，但仍应使用 CSV 解析器读取并保留引号/编码设置，不要用简单字符串分割。

## 对应检测观测

- 域控 LDAP 查询审计（4662，需 SACL）与 LDAP 服务器诊断日志：大量 `servicePrincipalName=*` 筛选、枚举全部用户或单账户全属性查询。
- 认证事件：4624/4625 的账户与源 IP、4776（NTLM）或 4768/4769（Kerberos）；异常账户从非管理网段枚举用户与 SPN。
- 后续 Kerberoast 风险：对 SPN 账户的 4769 异常票据请求、RC4 加密类型偏好和请求频率；应与本卡的只读枚举区分。
- 端点进程与 PowerShell 日志：ActiveDirectory 模块调用、参数中包含 `-Properties *` 或批量筛选的记录；PowerView 的脚本加载与 `Get-Net*`/`Get-Domain*` 调用会进入 4688、PowerShell 4104 与脚本块日志。
- SAMR：SMB 445 的 `\pipe\samr` 访问、4624 类型 3、4672 与 SAMR RPC 审计；与 LDAP 查询区分，SAMR 通常需要 SMB 可达和相应账户权限。
- ATT&CK：域账户枚举对应 T1087.002（Domain Account），计算机/域控发现对应 T1018（Remote System Discovery）；本卡只做只读枚举，后续 AS-REP/Kerberoast 请求与破解应单独授权和记录。

## 来源与许可

- Microsoft Learn `Get-ADUser` 语法与属性说明；Impacket 0.13.1 `GetADUsers.py -h`、`GetUserSPNs.py -h`、`samrdump.py -h` 输出；NetExec 1.5.1 `nxc ldap --help` 与 ldapsearch 2.6.14 帮助。许可按各工具上游仓库；本文仅限授权 AD 测试。
- R-KALI-177 补写（`文档核对`）：PowerSploit 提交 `d943001a`（2020-08-17，BSD-3-Clause）的 `Recon/PowerView.ps1`（库内归档副本 SHA-256 `507E8666C239397561C58609F7EA569C9C49DDBB900CD260E7E42B02D03CFD87`，与上游一致），核对 `Get-NetDomain`/`Get-NetUser`/`Get-DomainUser -PreauthNotRequired`/`Get-NetComputer`/`Get-NetDomainController` 与别名；Kali `impacket-scripts 1.10` 的 `impacket-samrdump` 包装器与 Impacket 0.13.1 `samrdump.py` 核对 `-csv` 字段。未运行 PowerView 或 SAMR 枚举，未请求票据或破解口令。取得 2027-01-01 UTC。
