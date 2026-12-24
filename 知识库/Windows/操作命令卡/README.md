# Windows 本机工具与 Sysinternals 操作命令卡

按 R-WTOOL-01 ~ R-WTOOL-20 编排的 Windows 主机日常与排查命令卡。实测环境：宿主机 Windows 10 专业工作站版 10.0.19045（PowerShell 5.1 与 pwsh 7），部分工具为非提权会话，涉及特权操作的部分使用管理员会话复核（`run7.txt`）。原始输出在 `work/redteam/lab-20261231/raw/`（本地，被 `.gitignore` 忽略），结论以该目录 `run1b.txt`（208 行）、`run2.txt`（842 行）、`run3.txt`（196 行）、`run4.txt`（201 行）、`run6.txt`（42 行）、`run7.txt`（148 行）为准。

## 索引

| 命令卡 | 覆盖任务 | 要点 |
| --- | --- | --- |
| [Sysinternals获取.md](Sysinternals获取.md) | R-WTOOL-01 | 官方下载、压缩包校验、Authenticode 签名与版本记录 |
| [Autoruns.md](Autoruns.md) | R-WTOOL-02 | `autorunsc -a -c` 导出、类别统计、日志文件与常见异常项 |
| [ProcExp与Procmon.md](ProcExp与Procmon.md) | R-WTOOL-03 | 进程树与句柄；`procmonc64` 录包/PML/CSV 导出与 GUI 版坑点 |
| [TCPView.md](TCPView.md) | R-WTOOL-04 | `tcpvcon -a -n` 与 `netstat -ano`、Get-NetTCPConnection 对照 |
| [handle与accesschk.md](handle与accesschk.md) | R-WTOOL-05 | 句柄占用查询、文件/服务/共享权限检查 |
| [sigcheck.md](sigcheck.md) | R-WTOOL-06 | 签名校验、哈希、CSV 导出与 UTF-16LE 输出坑 |
| [wmic.md](wmic.md) | R-WTOOL-07 | 进程、服务、补丁、启动项、已装软件与用户查询 |
| [net命令.md](net命令.md) | R-WTOOL-08 | user/group/share/session/time/use 与 `net1` 对照 |
| [sc命令.md](sc命令.md) | R-WTOOL-09 | `sc query`/`qc`/`queryex` 输出字段与权限前提 |
| [schtasks.md](schtasks.md) | R-WTOOL-10 | LIST 输出、单任务 XML 导出与判读字段 |
| [reg命令.md](reg命令.md) | R-WTOOL-11 | query/export/save hive 与提权前提 |
| [icacls与takeown.md](icacls与takeown.md) | R-WTOOL-12 | ACL 查看、继承标记、所有权工具 |
| [robocopy.md](robocopy.md) | R-WTOOL-13 | 目录镜像复制、逐文件日志与排除项 |
| [certutil与bitsadmin.md](certutil与bitsadmin.md) | R-WTOOL-14 | 文件哈希、URL 缓存、BITS 传输任务 |
| [事件日志工具.md](事件日志工具.md) | R-WTOOL-15 | `wevtutil el/gl/qe/epl` 与结构化 XML |
| [auditpol.md](auditpol.md) | R-WTOOL-16 | 审计策略查看、导出与提权前提 |
| [域查询工具.md](域查询工具.md) | R-WTOOL-17 | `dsquery`/`setspn`/`nltest`/`gpresult`/`klist` 在非域主机上的输出 |
| [备份与快照.md](备份与快照.md) | R-WTOOL-18 | `wbadmin`/`vssadmin`/`dism`/`esentutl` 与 WMI 卷影副本错误 |
| [PowerShell远程.md](PowerShell远程.md) | R-WTOOL-19 | WinRM 状态、`Invoke-Command`/`New-PSSession` 与拒绝连接分支 |
| [进程与系统信息.md](进程与系统信息.md) | R-WTOOL-20 | `tasklist`/`taskkill`/`where`/`systeminfo`/`ver`/`driverquery`/`whoami` |

## 实测环境与证据

- 宿主机：`WANGWEICM-WORKS`，Windows 10 专业工作站版 10.0.19045.7943，31,966 MB 内存，时区 UTC-04:00，主机名来源 `run2.txt:713-740`。
- Sysinternals 套件（`work/redteam/lab-20261231/sysinternals/`，官方 `SysinternalsSuite.zip` 377,893,883 B，解压 167 个文件）。关键版本：autorunsc 14.31、handle 5.0、accesschk 6.15、sigcheck 2.93、procexp 17.22、procmon 4.21（含控制台版 `procmonc64.exe`）、tcpview/tcpvcon 4.19、pslist 1.42、psinfo 1.8、psservice 2.26、psloggedon 1.35、listdlls 3.3、strings 2.54、whois 1.21。
- 原始输出分段：每个 `raw/runN.txt` 里用 `===== 段名 =====` 标记，卡片引用的行号就是该文件的物理行号。
- 提权复核：`run7.txt:1-4` 显示 `user=wangweicm-works\administrator`、`BUILTIN\Administrators ... Enabled group`、`Mandatory Label\High Mandatory Level S-1-16-12288`；非提权会话的 `whoami /groups` 里 Administrators 是 `Group used for deny only`（`run2.txt:802-823`）。

## 证据状态说明

- 「靶场实测」= 本机真实执行并保留输出，引用具体行号。
- 本机非域环境（Standalone Workstation），`dsquery`/`setspn`/`nltest` 等域工具只得到「找不到域」的结果，卡片按实测输出记录并以这些错误为起点说明下一步。
- `esentutl /?` 在本机会挂起（`run2.txt:839`、`run7.txt:122-124` TIMEOUT），相关卡片明确说明需超时终止而不是等待。
- Procmon GUI 版 `/Quiet /BackingFile` 不可靠（进程多开、PML 持续增长、终止困难），卡片统一推荐控制台版 `procmonc64.exe` 并引用实测。
- `sigcheck64` 输出是 UTF-16LE，PowerShell 读取要用 `-Encoding Unicode`；`handle64 explorer.exe` 会超时，改按 PID 或加 `-a -p`。

## 相关阅读

- [Windows/基础与实践](../基础与实践/README.md)
- [Windows/服务管理](../服务管理/README.md)
- [Windows/文件权限](../文件权限/README.md)
- [Windows/安全基线](../安全基线/README.md)
- [检测响应/Windows日志分析](../../检测响应/Windows日志分析/README.md)
- [数字取证/Windows痕迹](../../数字取证/Windows痕迹/README.md)
- [数字取证/操作命令卡](../../数字取证/操作命令卡/README.md)

<!-- kb-navigation:start -->

- [Autoruns.md](Autoruns.md)
- [PowerShell远程.md](PowerShell远程.md)
- [ProcExp与Procmon.md](ProcExp与Procmon.md)
- [Sysinternals获取.md](Sysinternals获取.md)
- [TCPView.md](TCPView.md)
- [auditpol.md](auditpol.md)
- [certutil与bitsadmin.md](certutil与bitsadmin.md)
- [handle与accesschk.md](handle与accesschk.md)
- [icacls与takeown.md](icacls与takeown.md)
- [net命令.md](net命令.md)
- [reg命令.md](reg命令.md)
- [robocopy.md](robocopy.md)
- [schtasks.md](schtasks.md)
- [sc命令.md](sc命令.md)
- [sigcheck.md](sigcheck.md)
- [wmic.md](wmic.md)
- [事件日志工具.md](事件日志工具.md)
- [域查询工具.md](域查询工具.md)
- [备份与快照.md](备份与快照.md)
- [进程与系统信息.md](进程与系统信息.md)

<!-- kb-navigation:end -->
