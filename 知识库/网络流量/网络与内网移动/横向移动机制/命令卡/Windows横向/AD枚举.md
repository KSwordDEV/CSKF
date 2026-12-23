# Active Directory 枚举命令（R-WIN-16）

- 服务：Active Directory 域目录查询（LDAP/RPC） ｜ 端口：389/636/tcp（LDAP/LDAPS）、88/tcp+udp（Kerberos）、135/tcp（RPC）、445/tcp（SMB） ｜ 动作：枚举域信息、用户、计算机、组、OU、SPN 与对象属性，核对信任和目标账号 ｜ 工具：`Get-ADDomain`、`Get-ADUser`、`Get-ADComputer`、`Get-ADGroup`、`Get-ADObject`、`dsquery.exe`、`nltest.exe`、`impacket-GetADUsers`、`impacket-GetADComputers`、`impacket-lookupsid`、`ldapsearch` ｜ 适用系统与版本：Windows PowerShell 7.4.15 + ActiveDirectory 模块；Impacket v0.13.1（Linux 客户端）；OpenLDAP `ldapsearch` 2.6.14 ｜ 前提：已获授权 AD 测试域；域控可达；具有目录查询权限的域账户或经允许的低权限/匿名查询范围 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<DOMAIN_DN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<SEARCH_BASE>`、`<TARGET_USER>`、`<OUTPUT_FILE>`、`<USER_FILE>` ｜ 证据状态：靶场实测

## PowerShell ActiveDirectory 模块查询

`Get-ADDomain -Identity <DOMAIN> | Format-List NetBIOSName,DNSRoot,Forest,ParentDomain,DomainMode`
条件：在域内主机上已加载 ActiveDirectory 模块，需要确认目标域基本属性时使用。
作用：读取域 DNS 名、NetBIOS 名、林和父域关系及域模式；非域主机执行会返回 `找不到运行 Active Directory Web 服务的默认服务器。`
`Get-ADDomainController -Filter * -Server <DC> | Select-Object Name,HostName,Site,IsGlobalCatalog,IsReadOnly`
条件：需要列出域控角色、站点和只读属性时使用。
作用：返回域控清单，为后续定向查询选择可达 DC；服务器参数应填已授权的目标域控。
`Get-ADUser -Filter * -ResultSetSize 100 -Properties sAMAccountName,mail,servicePrincipalName,LastLogonDate,PasswordLastSet`
条件：已获授权域账户，需要枚举用户、SPN 和登录相关属性时使用。
作用：查询用户对象属性；大域应加过滤器或分页，避免一次拉取全部对象。
`Get-ADUser -Identity <TARGET_USER> -Properties *`
条件：已经知道目标用户 sAMAccountName，需要查看完整属性和组成员关系时使用。
作用：读取指定用户全部属性，可发现 `servicePrincipalName`、委派标志和密码相关字段。
`Get-ADComputer -Filter * -ResultSetSize 100 -Properties OperatingSystem,OperatingSystemVersion,LastLogonDate`
条件：需要盘点域内计算机、操作系统版本和最后登录时间时使用。
作用：枚举计算机对象及其属性，为横向目标筛选提供依据。
`Get-ADGroup -Filter * -Properties Members,GroupCategory,GroupScope`
条件：需要枚举安全组、分发组和组成员时使用。
作用：列出组对象及成员属性；成员数量大时会增加查询负载。
`Get-ADObject -LDAPFilter '(objectCategory=person)' -SearchBase '<SEARCH_BASE>' -Properties sAMAccountName,servicePrincipalName,description`
条件：需要在指定 OU 或域 DN 下按 LDAP 过滤器查询时使用。
作用：使用 `-LDAPFilter` 精确控制目录查询范围，适合查找 SPN、描述字段和指定对象类别。

## Windows 原生命令与 LDAP 查询

`dsquery user -limit 10`
条件：RSAT 或系统自带 `dsquery.exe` 可用，需要不依赖 PowerShell 模块快速取样用户时使用。
作用：通过目录服务客户端查询前 10 个用户对象；非域环境会返回查询失败。
`dsquery computer -limit 10`
条件：需要快速列出少量计算机对象时使用。
作用：返回计算机可分辨名称列表，可用于核对命名规范或筛选目标。
`dsquery * -filter "(objectClass=user)" -attr sAMAccountName servicePrincipalName -limit 20`
条件：需要通用 LDAP 过滤器并指定返回属性时使用。
作用：以通用查询方式返回指定属性列。
`ldapsearch -x -H ldap://<DC> -D '<USER>@<DOMAIN>' -w '<PASSWORD>' -b '<SEARCH_BASE>' '(objectClass=user)' sAMAccountName servicePrincipalName`
条件：Linux 客户端到 DC 的 389/tcp 可达，已获授权域账户且需要脚本化查询时使用。
作用：直接执行 LDAP 绑定与搜索，可把输出保存为文件；明文 LDAP 会被降级或拒绝时改用 LDAPS 389/636 与对应策略。
`nltest /DCLIST:<DOMAIN>`
条件：需要确认域控名称列表和域发现结果时使用。
作用：通过 Netlogon 查询域控列表，常与 `Get-ADDomainController` 交叉核对。

## Impacket 枚举

`impacket-GetADUsers '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -all`
条件：Linux 客户端已安装 Impacket v0.13.1，需要从 LDAP 枚举用户邮箱和失效账户时使用。
作用：查询域用户数据；`-all` 会包含无邮箱地址和禁用账户。
`impacket-GetADUsers '<DOMAIN>/<USER>@<DC>' -hashes :<NTHASH> -dc-ip <DC> -all`
条件：已持有有效 NTLM 哈希而非明文口令时使用。
作用：以哈希认证执行用户查询；认证失败与查询结果为空需分开记录。
`impacket-GetADComputers '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -resolveIP`
条件：需要枚举域计算机并尝试解析其 IP 时使用。
作用：列出计算机对象；`-resolveIP` 会向 DC 触发 DNS 查询，可能产生额外日志。
`impacket-lookupsid '<DOMAIN>/<USER>:<PASSWORD>@<DC>'`
条件：需要枚举域 SID 与账户 RID 时使用。
作用：通过 SAMR 查询域 SID 和账户列表；大范围枚举可能触发审计告警。
`impacket-lookupsid '<DOMAIN>/<USER>:<PASSWORD>@<DC>' -domain-sids`
条件：已获授权且需要核对域 SID 和域内对象 SID 时使用。
作用：执行域名 SID 查询；仅在授权测试域使用并控制请求速率。
`impacket-GetADUsers -h`
条件：需要核对当前 Impacket 版本的参数名称和认证选项时使用。
作用：显示 `GetADUsers.py` 用法；不同版本参数可能有变化，执行前先确认本机帮助。

## 本机测量与判读说明

本机 Windows PowerShell 7.4.15 已核对 ActiveDirectory 模块及 `Get-ADUser`、`Get-ADDomain` 等命令存在并显示语法；当前隔离主机不在域内，实际执行返回 `找不到运行 Active Directory Web 服务的默认服务器。`，属于非域环境失败分支，不代表命令不存在。`dsquery.exe`、`nltest.exe`、`lnet` 相关系统工具已确认存在，`nltest /?` 与 `dsquery` 帮助可用于核对参数。WSL Kali 的 Impacket v0.13.1 已核对 `GetADUsers`、`GetADComputers`、`lookupsid` 的 `-h` 输出，实际 LDAP/SAMR 枚举需在授权 AD 靶场验证。

## 预期输出与失败分支

- `找不到运行 Active Directory Web 服务的默认服务器。`：当前主机不在域、AD Web 服务不可达，或未指定 `-Server <DC>`；先核对 DNS 与目标域控。
- `Authentication failed`、`STATUS_LOGON_FAILURE` 或 `invalidCredentials`：用户名、域名、口令或哈希格式错误；检查 `<DOMAIN>` 与账户作用域。
- `Connection refused`、`timed out` 或 `Can't contact LDAP server`：389/636、135 或 445/tcp 被防火墙/ACL 阻断，或 DC 未监听对应服务。
- `WARNING: ...` 但返回部分对象：查询被分页、大小限制或权限过滤；记录缺失范围，不能把不完整结果当作全域清单。
- 输出文件为空：过滤器过窄、账户权限不足或目标对象不存在；改用 `-all`、`-ResultSetSize` 或指定 `-Identity` 复核。

## 对应检测观测

- 目录查询：DC 上的 LDAP 查询、LDAP 绑定失败、`Get-ADUser`/`dsquery`/Impacket 账户的分页读取与高频率对象枚举；Directory Service 日志中的 LDAP 查询统计可用于发现异常基线。
- 账户与对象访问：Windows Security 4624（登录类型 3）、4625、4768/4771（Kerberos 认证失败）和 4662（对象访问审计开启时）；大量失败绑定会形成明显的账户枚举序列。
- 网络：389/636/tcp、135/tcp、88/tcp+udp、445/tcp 的连接与请求量；从单源在短时间内轮询 DC 多个端口通常需要人工复核。
- 端点：PowerShell 脚本块日志、`Get-ADUser`/`Get-ADComputer`/`dsquery` 进程命令行、Impacket 相关的 Python 进程与命令行参数；结合资产基线区分正常管理与扫描。

## 来源与许可

- Microsoft PowerShell ActiveDirectory 模块：`Get-ADDomain`、`Get-ADUser`、`Get-ADComputer`、`Get-ADGroup`、`Get-ADObject`、`Get-ADDomainController` 命令语法；Windows PowerShell 7.4.15 本机命令存在性与非域失败分支核对（2026-12-23）。
- Impacket v0.13.1（Kali Linux 本机安装）：`GetADUsers.py`、`GetADComputers.py`、`lookupsid.py` 的 `-h` 输出核对（2026-12-23）。
- Microsoft Windows Server 与 Active Directory 文档：RSAT `dsquery`、`nltest`、LDAP 查询与安全审计事件 4624/4625/4662/4768/4771。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [身份命令卡](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/README.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md) ｜ [凭据获取与身份攻击](../../../../../身份权限/凭据获取与身份攻击/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
