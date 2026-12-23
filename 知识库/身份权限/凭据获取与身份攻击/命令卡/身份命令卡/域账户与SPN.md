# 域账户与 SPN 查询（R-IDN-11）

- 服务：Active Directory 用户账户、属性与 SPN 查询 ｜ 端口：389/tcp、636/tcp ｜ 动作：枚举域用户、读取单账户属性、查询 SPN 与账户状态字段 ｜ 工具：PowerShell ActiveDirectory、`impacket-GetADUsers`、`impacket-GetUserSPNs`、`ldapsearch`、`nxc` ｜ 适用系统与版本：Windows PowerShell 7.4.15（ActiveDirectory 模块 1.0.1.0）、Kali GNU/Linux Rolling（Impacket 0.13.1、ldapsearch 2.6.14、NetExec 1.5.1） ｜ 前提：已授权 AD 测试域；有效域账号或可读取目录的凭据；非域主机运行 ActiveDirectory cmdlet 会提示找不到 AD Web 服务 ｜ 占位符：`<DC>`、`<DC_IP>`、`<DOMAIN>`、`<DOMAIN_DN>`、`<USER>`、`<PASSWORD>`、`<LDAP_PORT>`、`<TARGET_USER>` ｜ 证据状态：文档核对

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

## 预期输出与失败分支

- `Get-ADUser` 返回“找不到运行 Active Directory Web 服务的默认服务器”：当前主机不在域或无法访问 ADWS；改用 `ldapsearch` 或带有 RSAT/ADWS 可达的域内主机。
- `impacket-GetADUsers` 返回 `[-] Could not get information...` 或认证错误：核对 `<DOMAIN>/<USER>:<PASSWORD>`、`-dc-ip`、DNS 解析与 LDAP 端口；不要用 IP 代替域名时忽略 Kerberos/SPN 差异。
- `impacket-GetUserSPNs` 返回空结果：可能是确实没有用户 SPN、账号无权读取，或筛选条件受 LDAP 权限限制；用 `ldapsearch`、PowerShell 与域侧管理员结果对照。
- `ldapsearch` 报 `Insufficient access`、`Operations error`：检查 Base DN 是否写错、是否需 LDAPS、账号是否被要求签名/通道绑定。
- `nxc` 报 `LDAP signing`、认证失败或超时：核对目标地址、域参数和策略，不要把认证失败误记为“未配置 SPN”。

## 对应检测观测

- 域控 LDAP 查询审计（4662，需 SACL）与 LDAP 服务器诊断日志：大量 `servicePrincipalName=*` 筛选、枚举全部用户或单账户全属性查询。
- 认证事件：4624/4625 的账户与源 IP、4776（NTLM）或 4768/4769（Kerberos）；异常账户从非管理网段枚举用户与 SPN。
- 后续 Kerberoast 风险：对 SPN 账户的 4769 异常票据请求、RC4 加密类型偏好和请求频率；应与本卡的只读枚举区分。
- 端点进程与 PowerShell 日志：ActiveDirectory 模块调用、参数中包含 `-Properties *` 或批量筛选的记录。

## 来源与许可

- Microsoft Learn `Get-ADUser` 语法与属性说明；Impacket 0.13.1 `GetADUsers.py -h`、`GetUserSPNs.py -h` 输出；NetExec 1.5.1 `nxc ldap --help` 与 ldapsearch 2.6.14 帮助。许可按各工具上游仓库；本文仅限授权 AD 测试。
