# Windows 横向命令卡

本目录是横向移动机制中 Windows 原生远程执行与文件操作命令卡的入口，面向已授权的 Windows 隔离测试环境。每张卡按“服务、端口、动作、工具、适用版本、前提、占位符、证据状态”单行卡头组织，命令单元给出条件和作用，末尾给出预期输出与失败分支、对应检测观测和来源许可。

本目录前 15 张卡覆盖 WinRM/PowerShell Remoting、WMI/CIM、SMB 管理共享、Task Scheduler、Service Control Manager、Impacket 五条远程执行路径，以及 RDP、PassTheHash、Kerberos 票据、NetExec 模块与 BloodHound 采集；本批新增 10 张域与横向执行命令卡，覆盖 AD 枚举、域与信任、ACL 查询、ADCS、Kerberos 攻击场景、DCSync、RBCD 与 Shadow Credentials、MSSQL 横向、Exchange 与 SCCM。Windows 原生命令在非提权 Windows 10 隔离环境实测或核对语法；Impacket、Certipy 与域功能命令已核对本机帮助和源码逻辑，远程认证、域对象修改与横向执行仍需在授权靶场验证。涉及创建任务、创建服务、写入共享、远程登录、导出凭据、修改目录对象或采集域数据的操作必须限制在授权测试环境，并在测试后清理。

## 命令卡索引

| 编号 | 文件 | 适用场景 | 关键工具 | 证据状态 |
| --- | --- | --- | --- | --- |
| R-WIN-01 | [impacket-PSExec](impacket-PSExec.md) | 经 ADMIN$ 上传 RemCom 二进制、创建服务并通过命名管道远程执行与回读、清理残留 | `impacket-psexec`、`sc.exe`、`wevtutil` | 文档核对 |
| R-WIN-02 | [impacket-SMBExec](impacket-SMBExec.md) | 通过随机临时服务执行命令、经管理共享回读输出、`SHARE`/`SERVER` 模式差异与清理 | `impacket-smbexec`、`sc.exe`、`wevtutil` | 文档核对 |
| R-WIN-03 | [impacket-WMIExec](impacket-WMIExec.md) | 通过 `Win32_Process.Create` 远程执行、SMB 输出回读、半交互与静默/编码选项 | `impacket-wmiexec`、`wevtutil` | 文档核对 |
| R-WIN-04 | [impacket-ATExec](impacket-ATExec.md) | 通过任务计划 RPC 创建随机任务、读取 `%windir%\Temp` 输出、删除任务与残留核对 | `impacket-atexec`、`schtasks`、`Get-ScheduledTask` | 文档核对 |
| R-WIN-05 | [impacket-DCOMExec](impacket-DCOMExec.md) | 通过 `ShellWindows`、`ShellBrowserWindow`、`MMC20` 三个 DCOM 对象远程执行与输出回读 | `impacket-dcomexec` | 文档核对 |
| R-WIN-06 | [WinRM](WinRM.md) | WinRM 端点探测、PowerShell Remoting/WinRS、Evil-WinRM 口令/哈希/脚本加载/证书/Kerberos 登录语法、WinRM 日志 | `Test-WSMan`、`New-PSSession`、`Invoke-Command`、`winrs`、`evil-winrm`、`nxc`、`wevtutil` | 靶场实测；文档核对（R-KALI-174 补写） |
| R-WIN-07 | [WMI](WMI.md) | WMIC/CIM 查询、`Win32_Process.Create` 本地与远程调用、Impacket WMI 执行语法、WMI 活动日志 | `wmic`、`Invoke-CimMethod`、`Get-CimInstance`、`impacket-wmiexec`、`wevtutil` | 靶场实测 |
| R-WIN-08 | [SMB管理共享](SMB管理共享.md) | `net share`/`Get-SmbShare` 枚举、ACL 核对、UNC 读写与执行、Linux SMB 客户端语法 | `net`、`Get-SmbShare`、`Get-SmbShareAccess`、`cmd.exe`、`smbclient`、`impacket-smbclient`、`nxc` | 靶场实测 |
| R-WIN-09 | [计划任务](计划任务.md) | 本机任务查询、任务创建/删除语法、远程 `schtasks`、TaskScheduler 日志通道核对 | `schtasks`、`Get-ScheduledTask`、`wevtutil`、`Get-WinEvent` | 靶场实测 |
| R-WIN-10 | [远程服务](远程服务.md) | 服务状态/配置/SDDL、`sc.exe` 创建启动清理语法、远程 sc 查询与创建、System 7045 核对 | `sc.exe`、`Get-CimInstance`、`wevtutil` | 靶场实测 |
| R-WIN-11 | [RDP](RDP.md) | FreeRDP/mstsc 连接参数、`/pth` Restricted Admin、剪贴板与驱动器重定向、凭据输入方式 | `xfreerdp`、`mstsc` | 靶场实测 |
| R-WIN-12 | [PassTheHash](PassTheHash.md) | NTLM 哈希在 Impacket/NetExec 各协议中的传参、`LM:NTLM` 格式与认证失败分支 | `impacket-psexec`、`impacket-smbexec`、`impacket-wmiexec`、`impacket-atexec`、`nxc` | 文档核对 |
| R-WIN-13 | [Kerberos票据](Kerberos票据.md) | `kinit`/`klist`/`KRB5CCNAME`、Impacket 申请 TGT/ST、票据描述与 ccache/kirbi 转换 | `kinit`、`klist`、`impacket-getTGT`、`impacket-getST`、`impacket-describeTicket`、`impacket-ticketConverter` | 靶场实测 |
| R-WIN-14 | [netexec模块](netexec模块.md) | NetExec 协议入口、SMB 枚举/导出/执行、WinRM/LDAP/MSSQL/RDP 参数与模块清单 | `nxc` | 文档核对 |
| R-WIN-15 | [BloodHound采集](BloodHound采集.md) | `bloodhound-python`/CE 采集条与 SharpHound 参数、采集集合、认证方式与输出包 | `bloodhound-python`、`bloodhound-ce-python`、`SharpHound.exe` | 文档核对 |
| R-WIN-16 | [AD枚举](AD枚举.md) | ActiveDirectory/PowerShell、dsquery、nltest、ldapsearch 与 Impacket 枚举用户、计算机、组、SPN 和对象属性 | `Get-ADUser`、`Get-ADComputer`、`Get-ADGroup`、`dsquery`、`nltest`、`impacket-GetADUsers`、`impacket-lookupsid` | 靶场实测 |
| R-WIN-17 | [域与信任](域与信任.md) | 枚举域基础属性、域控清单、信任方向/类型、选择性认证、SID 过滤与域发现路径 | `Get-ADDomain`、`Get-ADTrust`、`Get-ADObject`、`nltest`、`dsquery`、`impacket-lookupsid` | 文档核对 |
| R-WIN-18 | [ACL查询](ACL查询.md) | 文件/目录与 AD 对象 DACL、Owner、ACE、继承权限及指定主体权限读取；PowerView 单对象 ACL 与域级危险 ACE 扫描（R-KALI-178 补写） | `Get-Acl`、`icacls`、`dsacls`、`impacket-dacledit`、`PowerView.ps1` | 靶场实测；文档核对（R-KALI-178 补写） |
| R-WIN-19 | [ADCS命令](ADCS命令.md) | ADCS CA/模板枚举、可滥用模板查找、证书申请、PFX 认证与 Shadow Credentials 检查 | `certipy-ad`、`certutil`、`ldapsearch` | 文档核对 |
| R-WIN-20 | [Kerberos攻击命令](Kerberos攻击命令.md) | SPN 与 AS-REP 枚举、TGT/ST 请求、ccache/kirbi 转换、Kerberos 哈希离线校验 | `impacket-GetUserSPNs`、`impacket-GetNPUsers`、`impacket-getTGT`、`impacket-ticketConverter`、`hashcat` | 文档核对 |
| R-WIN-21 | [DCSync](DCSync.md) | 复制权限与对象 ACL 核对、DRSUAPI 域凭据导出、输出文件权限与清理 | `impacket-secretsdump`、`impacket-dacledit`、`repadmin` | 文档核对 |
| R-WIN-22 | [RBCD与ShadowCredentials](RBCD与ShadowCredentials.md) | 委派关系枚举、RBCD 写入/读取/清理、Key Credential 查询与证书认证测试 | `impacket-findDelegation`、`impacket-rbcd`、`impacket-addcomputer`、`certipy-ad` | 文档核对 |
| R-WIN-23 | [MSSQL横向](MSSQL横向.md) | Windows/SQL 认证连接、数据库/登录/链路服务器枚举、`xp_cmdshell` 与 `sqlcmd` 查询 | `impacket-mssqlclient`、`sqlcmd`、`Invoke-Sqlcmd` | 文档核对 |
| R-WIN-24 | [Exchange命令](Exchange命令.md) | 邮箱与收件人枚举、邮箱权限、管理角色分配与 NSPI 查询 | `Get-Mailbox`、`Get-MailboxPermission`、`Get-ManagementRoleAssignment`、`impacket-exchanger` | 文档核对 |
| R-WIN-25 | [SCCM命令](SCCM命令.md) | SCCM 设备/集合/应用枚举、集合直接成员规则、应用部署、WMI/CIM 与站点 SQL 查询 | `Get-CMDevice`、`Get-CMCollection`、`Add-CMDeviceCollectionDirectMembershipRule`、`Get-CimInstance`、`sqlcmd` | 文档核对 |

## 判读要点

- WinRM 先确认服务与 5985/5986 监听，再用 `Test-WSMan` 判断端点是否响应；Identify 成功只证明协议栈可达，认证拒绝（如 `Access is denied`）与端口不可达必须区分。
- Evil-WinRM 4.1 没有 `-x` 单命令选项；`-s` 脚本与 `Invoke-Binary` 在会话内以 Base64 加 `IEX`/`Assembly.Load` 内存加载，`-c`/`-k` 需配 `-S`，`-K` 需配 `-r` 且目标用 FQDN，`--spn` 在 `-S -r` 组合下源码不传 `service`。
- WMI 同时观察 `Win32_Process.Create` 的 `ReturnValue` 与实际子进程/输出；`ReturnValue=0` 只表示调用被接受。较新 Windows 可能移除 `wmic`，此时改用 `Invoke-CimMethod`/`Get-CimInstance`。
- SMB 管理共享在 Windows 本机会默认存在，但远程可达性取决于 445/tcp、账户、共享 ACL 与 NTFS 权限；环回 UNC 读取成功不等于远程 SMB 对外暴露。WSL 的 `localhost` 是独立环回，不能用它判断 Windows SMB 服务状态。
- 计划任务与服务创建都属于系统改动操作：先确认权限与授权范围，测试后删除并核对；非提权环境中的 `Access is denied.` 属于正常失败分支，不代表目标不存在对应机制。
- Impacket PSExec/SMBExec 依赖临时服务，WMIExec/DCOMExec 依赖远程进程创建，ATExec 依赖任务计划 RPC 与 `%windir%\Temp`；成功标准要区分认证通过、请求被接受、输出回读成功与清理完成，不能只看单行回显。
- Impacket 远程回读默认使用 SMB 管理共享（PSExec/SMBExec 默认 `C$` 相关、WMIExec/DCOMExec 默认 `ADMIN$`、ATExec 使用 `ADMIN$\Temp`）；共享不可写或临时文件残留时应检查权限与清理，工具异常中断也会留下服务、任务或临时文件。
- 日志核对优先确认通道是否启用及当前账户是否可读：本机隔离环境中 `WinRM/Operational` 与 `WMI-Activity/Operational` 可读，`TaskScheduler/Operational` 为禁用状态，`Security` 与 `SMBServer` 日志在非提权会话不可读。
- RDP 的 `/pth` 需要目标允许 Restricted Admin 且账户具备管理员权限；`/p`、`/pth` 会出现在进程列表，优先使用 `/from-stdin`、`/args-from` 或受控配置文件，并注意剪贴板/驱动器重定向会扩大数据暴露面。
- Kerberos 票据卡区分 ccache 与 kirbi 格式：`klist` 可核对缓存，`impacket-describeTicket` 未提供服务密钥时只能显示元数据并提示缺少解密密钥；`impacket-ticketConverter` 已完成往返转换测试。本地 MIT KDC 与 Impacket `getTGT` 出现 ASN.1 TagSet 兼容性错误，`getST` 仅有帮助核对，不能把兼容性失败当作凭据错误。
- NetExec 与 BloodHound 卡片按本机 1.5.1/2.17.1.0 帮助和模块清单核对；`[REMOVED]` 模块、`All`/`Default`/`DCOnly` 采集范围与 Legacy/CE 数据格式需按版本确认，实际采集前确认账户权限和授权窗口，输出 JSON/ZIP 属于敏感域拓扑数据。
- AD 枚举卡把 `Get-AD*`、`dsquery`、`nltest`、`ldapsearch` 与 Impacket 的结果交叉核对；非域主机执行会返回“找不到运行 Active Directory Web 服务的默认服务器”，属于环境失败分支。
- 域与信任卡中 `Get-ADTrust` 与 `nltest` 的视图可能不同：单域不可见、选择性认证、SID 过滤和跨域 ACL 都会影响返回对象，不能仅凭空结果判断信任不存在。
- ACL 卡先用 `Get-Acl`/`icacls` 核对本地文件基线，再核对 AD 对象 `nTSecurityDescriptor`、`dsacls` 与 `impacket-dacledit -action read`；权限来自组、SID 映射缺失或继承时不一定直接显示主体。
- ADCS 卡须先 `find` 只读枚举，再核对模板、CA 和认证权限；证书申请、PFX 认证与 Shadow Credentials 属于敏感操作，仅在书面授权的 ADCS/AD 靶场运行并记录回滚。
- Kerberos 卡区分 AS-REP `18200` 与 TGS-REP `13100` 哈希模式，注意 etype 23 降级、时钟偏差与 ASN.1 兼容性错误；票据与 ccache 属于凭据材料，使用后清理。
- DCSync、RBCD 与 Shadow Credentials 卡涉及目录复制或对象属性修改，必须核对授权范围、保存修改前基线和清理结果；读取失败、权限不足和对象不存在要分别记录。
- MSSQL、Exchange 与 SCCM 卡在本机无对应服务/模块时只能核对帮助与文档；本机探测确认相关 PowerShell 模块/线程命名空间缺失，真实横向执行需在授权靶场验证。

## 相关导航

- [横向移动机制总览](../../README.md)
- [横向检测映射](../../检测映射.md)
- [机制与源码拆解](../../机制与源码拆解.md)
- [横向命令卡](../横向命令卡/README.md)
- [网络与内网移动](../../../README.md)
- [Sysmon 日志采集](../../../../../检测响应/Sysmon日志采集/README.md)
- [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md)
- [Windows 审计证据](../../../../../检测响应/Windows审计证据/README.md)
- [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)
- [凭据获取与身份攻击](../../../../../身份权限/凭据获取与身份攻击/README.md)
- [数据契约](../../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [ACL查询.md](ACL查询.md)
- [ADCS命令.md](ADCS命令.md)
- [AD枚举.md](AD枚举.md)
- [BloodHound采集.md](BloodHound采集.md)
- [DCSync.md](DCSync.md)
- [Exchange命令.md](Exchange命令.md)
- [Kerberos攻击命令.md](Kerberos攻击命令.md)
- [Kerberos票据.md](Kerberos票据.md)
- [MSSQL横向.md](MSSQL横向.md)
- [PassTheHash.md](PassTheHash.md)
- [RBCD与ShadowCredentials.md](RBCD与ShadowCredentials.md)
- [RDP.md](RDP.md)
- [SCCM命令.md](SCCM命令.md)
- [SMB管理共享.md](SMB管理共享.md)
- [WMI.md](WMI.md)
- [WinRM.md](WinRM.md)
- [impacket-ATExec.md](impacket-ATExec.md)
- [impacket-DCOMExec.md](impacket-DCOMExec.md)
- [impacket-PSExec.md](impacket-PSExec.md)
- [impacket-SMBExec.md](impacket-SMBExec.md)
- [impacket-WMIExec.md](impacket-WMIExec.md)
- [netexec模块.md](netexec模块.md)
- [域与信任.md](域与信任.md)
- [计划任务.md](计划任务.md)
- [远程服务.md](远程服务.md)

<!-- kb-navigation:end -->
