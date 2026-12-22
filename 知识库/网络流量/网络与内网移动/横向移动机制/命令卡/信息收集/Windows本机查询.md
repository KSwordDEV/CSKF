# Windows 主机基础信息查询（R-REC-10）

- 服务：本机 Windows 主机（本地枚举） ｜ 端口：— ｜ 动作：采集系统版本与补丁、账户与特权、服务共享会话、网络与监听端口 ｜ 工具：`cmd`、`ver`、`wmic`、`whoami`、`net`、`sc`、`schtasks`、`quser`/`qwinsta`、`netsh`、PowerShell（`Get-CimInstance`、`Get-HotFix`、`Get-LocalGroupMember`、`Get-Service`、`Get-NetTCPConnection`） ｜ 适用系统与版本：Windows 10/11（10.0.19045 验证），PowerShell 5.1、cmd.exe ｜ 前提：目标主机的本机访问权限（管理员会话可见更多内容）；查询命令只读，不修改配置；远程时把命令换到目标上执行 ｜ 占位符：无（本机执行） ｜ 证据状态：靶场实测

## 系统版本与补丁

`ver`
条件：在 cmd 中快速确认 Windows 版本与内部版本号时使用。
作用：输出形如 `Microsoft Windows [Version 10.0.19045.x]`。
`wmic os get Caption,Version,BuildNumber,OSArchitecture,InstallDate,LastBootUpTime /format:list`
条件：需要一次性取系统标题、版本、架构、安装与最近启动时间时使用。
作用：`/format:list` 每项一行；`InstallDate`/`LastBootUpTime` 为 UTC 偏移时间串。
`Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture`
条件：PowerShell 环境下替代 wmic 取系统信息时使用。
作用：`Get-CimInstance` 走 WMI/CIM，`Select-Object` 只保留指定属性。
`Get-HotFix | Sort-Object InstalledOn | Select-Object HotFixID,Description,InstalledOn | Format-Table -AutoSize`
条件：需要看补丁列表与最近安装时间时使用。
作用：按 `InstalledOn` 排序，输出 KB 编号、描述与安装日期；总数与最近几条是补丁基线。

## 账户、组与权限

`whoami /all`
条件：需要一次看当前账户、SID、组成员、完整性级别与特权时使用。
作用：输出当前 `域\用户` 与 SID、组列表（含 `BUILTIN\Administrators`）、`Mandatory Label\High Mandatory Level`（提权令牌）以及特权表的 Enabled/Disabled 状态。
`net user`
条件：列出本机全部本地账户时使用。
作用：输出内置账户（Administrator、Guest、DefaultAccount、WDAGUtilityAccount 等）与已创建的本地账户。
`net localgroup administrators`
条件：查看本机管理员组成员时使用。
作用：列出管理员组成员；PowerShell 可用 `Get-LocalGroupMember administrators` 等价查看。
`Get-LocalGroupMember administrators`
条件：需要结构化输出管理员组成员（含来源与对象类型）时使用。
作用：`Get-LocalGroupMember` 输出 `Name`/`ObjectClass`/`PrincipalSource`。
`Get-Service WinRM,TermService,SessionEnv,RpcSs,lmhosts | Select-Object Name,Status,StartType`
条件：判断 WinRM、RDP、RPC 等服务是否运行及启动类型时使用。
作用：`Get-Service` 按名称取服务对象，`Select-Object` 取状态与启动类型（`Running`/`Stopped`、`Automatic`/`Manual`）。

## 服务、共享、会话

`sc query state= all`
条件：需要列出全部 Windows 服务（含 STOPPED）时使用。
作用：每条服务输出 7 行（`SERVICE_NAME`、`DISPLAY_NAME`、`TYPE`、`STATE`、`WIN32_EXIT_CODE` 等）；`STATE : 1 STOPPED` 与 `4 RUNNING` 可用于筛选。
`net share`
条件：查看本机共享（含管理共享）时使用。
作用：列出 `C$`、`D$`、`ADMIN$`、`IPC$` 等管理共享及自定义共享与对应路径。
`net session`
条件：查看当前入站 SMB 会话时使用。
作用：无会话时输出 `There are no entries in the list.`；非管理员会得到 `System error 5 Access is denied`。
`quser`
条件：查看当前登录会话与用户时使用。
作用：输出用户名、会话名、ID、状态（Active/Disconnected）与登录时间。
`qwinsta`
条件：查看本机会话与监听状态（console、rdp-tcp）时使用。
作用：显示 `console`（Active）与 `rdp-tcp`（Listen）等会话。

## 网络与监听端口

`ipconfig /all`
条件：需要完整网卡配置、DNS 与网关信息时使用。
作用：逐个适配器输出地址、网关、DNS 与 MAC。
`netstat -ano -p tcp | findstr LISTENING`
条件：只看 IPv4 TCP 监听及 PID 时使用。
作用：`-a` 全部连接、`-n` 数字形式、`-o` 显示 PID、`-p tcp` 限定协议，`findstr LISTENING` 过滤监听行。
`netsh advfirewall show allprofiles state`
条件：确认 Windows 防火墙三个 Profile 的开关状态时使用。
作用：输出 Domain/Private/Public 的 `State ON`（或 OFF）。
`Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 135,139,445,3389,5985,5986`
条件：需要把常见远程管理端口映射到所属进程时使用。
作用：`-State Listen` 过滤监听，`-in` 匹配端口列表，`OwningProcess` 给出 PID，可再与 `Get-Process` 对照。

判读：`whoami /all` 中 `High Mandatory Level` 表示已提权；`SeDebugPrivilege`、`SeImpersonatePrivilege` 等是否为 Enabled 决定能做哪些操作。`netstat -ano -p tcp | findstr LISTENING` 关注 `0.0.0.0` 与仅回环地址上的监听及对应 PID；`Get-NetTCPConnection` 可确认 `135`/`3389` 属 `svchost`、`445`/`5985` 属 `System` 之类的归属。`quser`/`qwinsta` 另显示控制台与 RDP 会话状态。

## 预期输出与失败分支

- `whoami /priv` 只有少量特权且标 `Disabled`：当前是普通（中完整性）令牌，许多提权/SCM 操作会 `拒绝访问`——需提权会话复核。
- `net session` 返回 `System error 5 Access is denied`：会话查询需要管理员（管理员下也可能为空列表）。
- `wmic ... | findstr` 在 cmd 里不要用 `| head`（`'head' is not recognized`）。
- `gwmi`/`Get-CimInstance` 报访问拒绝：检查 WMI 服务与 DCOM 权限；局部失败不影响其他段结果。

## 对应检测观测

- `whoami /all`、`net user`、`net share`、`sc query`、`quser`、`netstat`、`systeminfo` 的连续调用是典型主机侦察序列，EDR 可关注同一进程短时内多次枚举。
- 进程创建（4688/Sysmon 1）会记录 `cmd.exe`、`powershell.exe` 及这些子命令的命令行。
- 监听端口和 `netstat` 输出可与防火墙日志、Sysmon Event 3 的网络连接记录交叉核对。

## 来源与许可

- Windows 内置命令在 Windows 10 10.0.19045 管理员会话实测；项目自行补写，许可 MIT。
