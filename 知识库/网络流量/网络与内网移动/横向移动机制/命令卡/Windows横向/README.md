# Windows 横向命令卡

本目录是横向移动机制中 Windows 原生远程执行与文件操作命令卡的入口，面向已授权的 Windows 隔离测试环境。每张卡按“服务、端口、动作、工具、适用版本、前提、占位符、证据状态”单行卡头组织，命令单元给出条件和作用，末尾给出预期输出与失败分支、对应检测观测和来源许可。

本批命令围绕 WinRM/PowerShell Remoting、WMI/CIM、SMB 管理共享、Task Scheduler 与 Service Control Manager 五个常用入口，并补充 Impacket 的 PSExec、SMBExec、WMIExec、ATExec 与 DCOMExec 五条远程执行命令卡，覆盖本机枚举、远程语法、日志字段、输出回读机制、清理与权限失败分支。Windows 原生命令在非提权 Windows 10 隔离环境实测或核对语法；Impacket 命令卡已完成 Impacket v0.13.1 帮助、参数与源码逻辑核对，远程认证与执行仍需在授权靶机验证。涉及创建任务、创建服务、写入共享、远程登录的操作必须限制在授权测试环境，并在测试后清理。

## 命令卡索引

| 编号 | 文件 | 适用场景 | 关键工具 | 证据状态 |
| --- | --- | --- | --- | --- |
| R-WIN-01 | [impacket-PSExec](impacket-PSExec.md) | 经 ADMIN$ 上传 RemCom 二进制、创建服务并通过命名管道远程执行与回读、清理残留 | `impacket-psexec`、`sc.exe`、`wevtutil` | 文档核对 |
| R-WIN-02 | [impacket-SMBExec](impacket-SMBExec.md) | 通过随机临时服务执行命令、经管理共享回读输出、`SHARE`/`SERVER` 模式差异与清理 | `impacket-smbexec`、`sc.exe`、`wevtutil` | 文档核对 |
| R-WIN-03 | [impacket-WMIExec](impacket-WMIExec.md) | 通过 `Win32_Process.Create` 远程执行、SMB 输出回读、半交互与静默/编码选项 | `impacket-wmiexec`、`wevtutil` | 文档核对 |
| R-WIN-04 | [impacket-ATExec](impacket-ATExec.md) | 通过任务计划 RPC 创建随机任务、读取 `%windir%\Temp` 输出、删除任务与残留核对 | `impacket-atexec`、`schtasks`、`Get-ScheduledTask` | 文档核对 |
| R-WIN-05 | [impacket-DCOMExec](impacket-DCOMExec.md) | 通过 `ShellWindows`、`ShellBrowserWindow`、`MMC20` 三个 DCOM 对象远程执行与输出回读 | `impacket-dcomexec` | 文档核对 |
| R-WIN-06 | [WinRM](WinRM.md) | WinRM 端点探测、PowerShell Remoting/WinRS、Evil-WinRM 口令与哈希登录语法、WinRM 日志 | `Test-WSMan`、`New-PSSession`、`Invoke-Command`、`winrs`、`evil-winrm`、`wevtutil` | 靶场实测 |
| R-WIN-07 | [WMI](WMI.md) | WMIC/CIM 查询、`Win32_Process.Create` 本地与远程调用、Impacket WMI 执行语法、WMI 活动日志 | `wmic`、`Invoke-CimMethod`、`Get-CimInstance`、`impacket-wmiexec`、`wevtutil` | 靶场实测 |
| R-WIN-08 | [SMB管理共享](SMB管理共享.md) | `net share`/`Get-SmbShare` 枚举、ACL 核对、UNC 读写与执行、Linux SMB 客户端语法 | `net`、`Get-SmbShare`、`Get-SmbShareAccess`、`cmd.exe`、`smbclient`、`impacket-smbclient`、`nxc` | 靶场实测 |
| R-WIN-09 | [计划任务](计划任务.md) | 本机任务查询、任务创建/删除语法、远程 `schtasks`、TaskScheduler 日志通道核对 | `schtasks`、`Get-ScheduledTask`、`wevtutil`、`Get-WinEvent` | 靶场实测 |
| R-WIN-10 | [远程服务](远程服务.md) | 服务状态/配置/SDDL、`sc.exe` 创建启动清理语法、远程 sc 查询与创建、System 7045 核对 | `sc.exe`、`Get-CimInstance`、`wevtutil` | 靶场实测 |

## 判读要点

- WinRM 先确认服务与 5985/5986 监听，再用 `Test-WSMan` 判断端点是否响应；Identify 成功只证明协议栈可达，认证拒绝（如 `Access is denied`）与端口不可达必须区分。
- WMI 同时观察 `Win32_Process.Create` 的 `ReturnValue` 与实际子进程/输出；`ReturnValue=0` 只表示调用被接受。较新 Windows 可能移除 `wmic`，此时改用 `Invoke-CimMethod`/`Get-CimInstance`。
- SMB 管理共享在 Windows 本机会默认存在，但远程可达性取决于 445/tcp、账户、共享 ACL 与 NTFS 权限；环回 UNC 读取成功不等于远程 SMB 对外暴露。WSL 的 `localhost` 是独立环回，不能用它判断 Windows SMB 服务状态。
- 计划任务与服务创建都属于系统改动操作：先确认权限与授权范围，测试后删除并核对；非提权环境中的 `Access is denied.` 属于正常失败分支，不代表目标不存在对应机制。
- Impacket PSExec/SMBExec 依赖临时服务，WMIExec/DCOMExec 依赖远程进程创建，ATExec 依赖任务计划 RPC 与 `%windir%\Temp`；成功标准要区分认证通过、请求被接受、输出回读成功与清理完成，不能只看单行回显。
- Impacket 远程回读默认使用 SMB 管理共享（PSExec/SMBExec 默认 `C$` 相关、WMIExec/DCOMExec 默认 `ADMIN$`、ATExec 使用 `ADMIN$\Temp`）；共享不可写或临时文件残留时应检查权限与清理，工具异常中断也会留下服务、任务或临时文件。
- 日志核对优先确认通道是否启用及当前账户是否可读：本机隔离环境中 `WinRM/Operational` 与 `WMI-Activity/Operational` 可读，`TaskScheduler/Operational` 为禁用状态，`Security` 与 `SMBServer` 日志在非提权会话不可读。
- 所有远程执行路径都应记录目标、账户、时间窗与清理结果；涉及任务、服务、共享写入或远程登录的操作只在明确授权的隔离靶机执行。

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
