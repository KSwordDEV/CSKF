# Windows 枚举

本专题梳理 Windows 端点上“发现与枚举”的机制、数据来源、权限前提与检测观测，覆盖本地账户/组、服务、进程、补丁、审计策略、登录会话、共享与事件日志。上游材料在 [上游原文/](上游原文/README.md)，包括 GhostPack Seatbelt 的相关命令源码与微软 Win32/ADSI 文档。本文仅做源码与官方文档静态阅读，未编译或运行 Seatbelt，未在主机上执行枚举。

## 范围与枚举面

| 枚举面 | 上游实现/依据 | 主要来源 | 远程支持 | 权限/前提 |
| --- | --- | --- | --- | --- |
| 本地用户 | [LocalUserCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/LocalUserCommand.cs) | `Netapi32` 本地用户 API（`GetLocalUsers`） | 是（参数传计算机名） | 普通用户可读；远程需相应 RPC/管理权限 |
| 本地组与成员 | [LocalGroupMembershipCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/LocalGroupMembershipCommand.cs) | `GetLocalGroups` + `GetLocalGroupMembers` | 是 | 普通用户可读；默认只输出非空组 |
| 服务 | [ServicesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/ServicesCommand.cs) | WMI `Win32_Service` + 注册表 + `FileVersionInfo` + SDDL | 否（部分需本地 API） | 普通用户可枚举；部分注册表键或文件 ACL 读取可能被拒 |
| 进程 | [ProcessesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/ProcessesCommand.cs) | WMI `Win32_Process` + `Process.GetProcesses()` | 否 | 普通用户可见基本信息；保护级别需高完整性 |
| 补丁 | [HotfixesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/HotfixesCommand.cs) | WMI `Win32_QuickFixEngineering` | 是 | 普通用户可读；仅覆盖 CBS 更新 |
| 审计策略 | [AuditPoliciesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/AuditPoliciesCommand.cs) | 本地 `GptTmpl.inf` 与 `audit.csv` 文件 | 否 | 需读取 `%SystemRoot%\System32\GroupPolicy\DataStore\0\sysvol\` |
| 登录会话 | [win32-logonsession.md](上游原文/microsoft-win32-docs/desktop-src/CIMWin32Prov/win32-logonsession.md)、Seatbelt README | WMI `Win32_LogonSession`/`Win32_LoggedOnUser`（Seatbelt 高完整性时可走 LSA） | 是 | 普通用户可读基础字段；Seatbelt 在不同完整性走不同路径 |
| 网络共享 | [win32-share.md](上游原文/microsoft-win32-docs/desktop-src/CIMWin32Prov/win32-share.md)，Seatbelt README | WMI `Win32_Share` | 是 | 普通用户可读；`AccessMask` 属性恒为 NULL，应调 `GetAccessMask` |
| 登录/显式登录事件 | [Seatbelt README](上游原文/Seatbelt/README.md)（`LogonEvents`、`ExplicitLogonEvents`） | Security 事件日志 4624、4648 | 视实现 | 需读安全日志权限与审计策略开启 |

## 机制与材料拆解

### 1. 账户与组

Seatbelt `LocalUserCommand` 的 `Execute`（[LocalUserCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/LocalUserCommand.cs) 第 22 行）从 `GetLocalUsers(computerName)` 取用户，按 `flags` 位判断启用状态（第 40 行），把 `passwordAge` 换算为 `PwdLastSet`（第 44–47 行）、把 `last_logon` 换算为本地时间（第 49–52 行），输出 `Rid`、`UserType`、`Comment`、`NumLogins` 等字段（第 54–64 行）。`LocalGroupMembershipCommand`（[LocalGroupMembershipCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/LocalGroupMembershipCommand.cs) 第 24 行）遍历本地组并取成员，默认只输出有成员的组（第 42–53 行），`-full` 输出全部组。两命令均 `SupportRemote => true`。

微软 ADSI 文档给出另一条通用路径：[enumerating-users.md](上游原文/microsoft-win32-docs/desktop-src/AD/enumerating-users.md) 建议绑定容器并设置 `IADsContainer.Filter` 为 `user`（第 20 行），或对目录树用 `(&(objectClass=user)(objectCategory=person))` 配合 `IDirectorySearch` 的 `ADS_SCOPE_SUBTREE`（第 26–30 行）；[enumerating-local-groups.md](上游原文/microsoft-win32-docs/desktop-src/AD/enumerating-local-groups.md) 用 WinNT 绑定串 `"WinNT://<computer name>,<computer>"`（第 26 行）并过滤 `groups`（第 32 行）。核对时需区分域对象与本地 SAM 对象、以及 API 与 `net user`/`net localgroup` 命令在权限和日志上的差异。

### 2. 服务

`ServicesCommand`（[ServicesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/ServicesCommand.cs)）执行 WMI 查询 `SELECT * FROM win32_service`（第 32 行），取 `Name`、`DisplayName`、`StartName`、`State`、`StartMode`、`ServiceType`（第 97–114 行）；对 `svchost.exe` 服务继续从注册表找 `ServiceDll`（第 49、54–57、132–155 行），从文件版本信息取 `CompanyName`、`FileDescription`、`FileVersion`（第 63–67 行），并读取二进制文件 SDDL（`File.GetAccessControl`，第 86–88 行，权限不足时写警告）与服务 SDDL（`SecurityUtil.GetSecurityInfos(serviceName, SE_SERVICE)`，第 122 行）。默认 `FilterResults` 会过滤掉公司名以 `Microsoft` 开头的服务（第 74–80 行），`-full` 或指定服务名时不过滤。代码注释说明部分 `ServiceDll` 注册表读取在普通用户下会被拒绝（第 52–53 行），`SupportRemote => false` 是因为部分逻辑依赖本地 API（第 19 行）。评估服务枚举时，重点看非微软服务、`StartName` 为高权限账户、未引号的服务路径、可写二进制/弱 ACL 与服务 SDDL 的权限授予。

### 3. 进程与模块

`ProcessesCommand`（[ProcessesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/ProcessesCommand.cs)）执行 `SELECT ProcessId, ParentProcessId, ExecutablePath, CommandLine FROM Win32_Process`（第 77 行）并与 `Process.GetProcesses()` 按 PID 连接（第 81–90 行），输出父 PID、路径、命令行、文件版本公司名/描述/版本；`modules` 参数会枚举模块（第 71 行）。保护级别仅在 `SecurityUtil.IsHighIntegrity()` 且 PID 非 0 时通过 `OpenProcess(QueryLimitedInformation)` + `NtQueryInformationProcess(ProcessProtectionInformation)` 读取（第 43–65、100–107 行），否则为 null。`SupportRemote => false`（第 38 行）。普通权限下 `ExecutablePath`/`CommandLine` 对高新进程可能为空，不能据此断言“不存在命令行”。

### 4. 补丁与审计策略

`HotfixesCommand`（[HotfixesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/HotfixesCommand.cs)）查询 `SELECT * FROM Win32_QuickFixEngineering`（第 31 行），输出 `HotFixID`、`InstalledOn`、`Description`、`InstalledBy`（第 35–48 行）。源码注释明确：“Updates supplied by Microsoft Windows Installer (MSI) or the Windows update site … are not returned”以及“this only shows (usually) _Windows_ updates, not all _Microsoft_ updates. For that use the 'MicrosoftUpdates' command.”（第 25–27 行），因此 `Hotfixes` 不能代表完整补丁面。

`AuditPoliciesCommand`（[AuditPoliciesCommand.cs](上游原文/Seatbelt/Seatbelt/Commands/Windows/AuditPoliciesCommand.cs)）在 `%SystemRoot%\System32\GroupPolicy\DataStore\0\sysvol\` 下递归查找 `audit.csv` 与 `GptTmpl.inf`（第 50–54 行；`Sysnative` 路径的解析注释为 TODO）。经典策略解析 `[Event Audit]` 节（第 63–76、120–141 行），高级策略解析 CSV 行 `Machine Name,Policy Target,Subcategory,Subcategory GUID,Inclusion Setting,Exclusion Setting,Setting Value`（第 160–167 行），`Setting Value` 转为 `AuditType`。命令 `SupportRemote => false`（第 40 行）。审计策略文件反映 GPO 落地的本地缓存，可用于核对“当前登录是否会产生 4624/4688 等证据”，但需注意本地策略与域 GPO 的优先级。

### 5. 会话、共享与事件日志

`Win32_LogonSession`（[win32-logonsession.md](上游原文/microsoft-win32-docs/desktop-src/CIMWin32Prov/win32-logonsession.md)）定义 `StartTime`、`AuthenticationPackage`、`LogonId`、`LogonType` 等属性（第 45–48 行）；Seatbelt README 中 `LogonSessions` 标为支持远程（[Seatbelt README](上游原文/Seatbelt/README.md) 第 100 行）。`Win32_Share`（[win32-share.md](上游原文/microsoft-win32-docs/desktop-src/CIMWin32Prov/win32-share.md)）有 `Name`、`Path`、`Description`、`Type` 等属性与 `GetAccessMask` 方法（第 39–71 行），文档特别说明 `AccessMask` 属性已废弃且 WMI 恒设为 null，应使用 `GetAccessMask`（第 71、96 行）。Seatbelt README 还列出 `NetworkShares`、`LogonEvents`（4624，默认 10 天）、`ExplicitLogonEvents`（4648，默认 7 天）、`MicrosoftUpdates`（COM，覆盖全部微软更新）等命令（第 77、99、106、110、381、386、389 行），本批未归档其源码，引用时以 README 描述为限。

### 6. 其他本地枚举载体与日志前提

Seatbelt 之外，Windows 端点枚举常通过 `net.exe`、`sc.exe`、`reg.exe`、`wmic`、PowerShell（CIM/ADSI）与事件日志查询完成，可结合本地命令卡：[进程与系统信息](../../操作命令卡/进程与系统信息.md)、[操作命令卡](../../操作命令卡/README.md)。不同载体的 EDR/日志可见性不同：进程创建（4688 与命令行审计需开启，Sysmon 1 可补命令行）、WMI 操作可产生 WMI-Activity 事件（19/20/21，需核对具体场景）、PowerShell 脚本块日志（4104）与模块日志（4103）、注册表读取（4656/4663 审计）、服务与共享变更（4697、5140/5142 等）。枚举本身在正常运维与资产盘点中也大量存在，检测关键是**权限上下文、来源主机、命令组合、短时间内多类枚举并发**，而非单一命令关键词。

## 检测观测与核对清单

| 观测面 | 信号/事件字段 | 误报边界 | 备注 |
| --- | --- | --- | --- |
| 进程创建 | 4688/Sysmon 1：`Image`、`CommandLine`、`ParentImage`、`User`；如 `net.exe`、`sc.exe`、`reg.exe`、`wmic.exe`、`powershell.exe` | 运维脚本、监控代理、资产软件定期采集 | 关注 `wmic` 查询类命令、同一父进程连续多类枚举 |
| PowerShell | 4104 脚本块、4103 模块日志：`ScriptBlockText`、`Payload` | 管理自动化、配置管理工具 | 结合脚本路径与签名 |
| WMI-Activity | WMI-Activity 19/20/21：`ProviderName`、`Query`、`ClientProcessId`、`User` | 合法监控/管理平台广泛使用 WMI | 需先在环境基线化查询模板 |
| 账户/组枚举 | 本地/域查询无固定单独事件，依赖 4688 命令行或 API 监控；域侧 LDAP 查询可查目录服务诊断日志 | 登录脚本、Helpdesk 工具 | API 直调（如 `Netapi32`）可能只留下进程与模块痕迹 |
| 服务发现 | 4688 命令行、注册表/文件访问审计；4697 为安装服务而非枚举 | 备份/监控软件 | 结合 `sc query`/`wmic service` 与后续访问二进制行为 |
| 补丁/审计策略读取 | 文件读取审计（4656/4663，如启用）、进程命令行 | 补丁管理/合规扫描 | `AuditPolicies` 读取本地 GPO 缓存 |
| 登录会话/共享 | WMI 查询与 4624/4648 的关联；共享访问 5140 | 正常管理登录与文件共享访问 | 以源主机、账户与时间窗关联 |
| 签名与保护 | 进程保护级别（PPL）、二进制签名/公司名；`FileVersionInfo` 异常 | 未签名内部工具 | 保护级别读取依赖高完整性权限 |

核对清单：

1. 明确每类枚举对应的实现路径（Win32 API、WMI、ADSI/LDAP、注册表、事件日志、命令）；确认目标系统是否开启对应审计（4688 命令行、PowerShell 4104、Sysmon、文件/注册表访问审计）。
2. 对 WMI 查询、`net`/`sc`/`reg`/`wmic` 与 PowerShell 组合建立基线：记录合法管理工具的父进程、账户、频率与目标主机，减少单命令误报。
3. 区分本地枚举与远程枚举：远程 `Win32_Process`/`Win32_Service`/`Win32_Share` 与本地 API 的日志落点不同，需同时在源主机与目标主机取证。
4. 核对权限与可见性限制：普通用户下 `ServiceDll`、文件 ACL、进程命令行/保护级别可能缺失；缺失不等于不存在，必要时提升只读采集权限后复核。
5. 检查补丁枚举口径：`Win32_QuickFixEngineering` 只反映 CBS 更新，完整微软更新需另查 COM/更新历史；不要把空结果当作已完全修补。
6. 检查共享的 `AccessMask`：使用 `GetAccessMask` 而不是恒为 null 的 `AccessMask` 属性；同时核对 NTFS 权限与共享权限的叠加。
7. 评估检测覆盖：确认本地 GPO 缓存中审计策略与中心化日志采集一致，避免“策略看似开启但日志未集中”。

ATT&CK 参考：账户发现 T1087（子技术如 T1087.001 本地账户、T1087.002 域账户）、组发现 T1069、进程发现 T1057、查询注册表 T1012、网络共享发现 T1018、系统信息发现 T1082、软件发现 T1518；具体子技术与版本在写卡时核对。

## 来源与许可

| 来源 | 固定版本 | 取得日期 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| GhostPack/Seatbelt（[上游原文/Seatbelt/](上游原文/Seatbelt/README.md)） | `392171df84472591d4eae7ebd5b1cdc96ba91377`（2025-01-10） | 2026-12-24 | BSD-3-Clause | 非 MIT，**独立归档，不并入自写 MIT 内容**；未编译运行 |
| MicrosoftDocs/win32（[上游原文/microsoft-win32-docs/](上游原文/microsoft-win32-docs/desktop-src/CIMWin32Prov/win32-share.md)） | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11） | 2026-12-24 | 文档 CC BY 4.0；代码示例 MIT | 非 MIT，**独立归档，不并入自写 MIT 内容**；保留署名与许可 |

完整文件清单与校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本页原创文字采用 MIT。证据状态：**静态摘录**。相邻阅读：[Windows 端点攻防](../README.md)、[Windows 方向目录](../../README.md)、[Windows 审计证据](../../../检测响应/Windows审计证据/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[后渗透命令卡](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/README.md)。示例中的主机、用户、PID 均使用 `<TARGET_HOST>`、`<TARGET_USER>`、`<TARGET_PID>` 占位符，地址仅用文档网段。
