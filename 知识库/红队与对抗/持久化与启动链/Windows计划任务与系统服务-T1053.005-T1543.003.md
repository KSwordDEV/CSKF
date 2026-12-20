# Windows 计划任务与系统服务：T1053.005、T1543.003 片段注释

T1053.005（Scheduled Task/Job: Scheduled Task）在 Atomic Red Team 中有 14 个原子，覆盖 `schtasks` 创建/远程创建、PowerShell `Register-ScheduledTask`、按 XML 注册、隐藏属性、通过注册表与 `.msc` 文件关联的变体等；T1543.003（Create or Modify System Process: Windows Service）有 6 个原子，覆盖 `sc create`、`New-Service`、改写既有服务 `binPath`、远程安装与 TinyTurla 的 `svchost` 服务 DLL 形态。两者都是长期存在的 Windows 自启动机制，也是 4698/4697/7045 等审计事件的直接对象。

原文位置：[T1053.005.yaml](AtomicRedTeam/atomics/T1053.005/T1053.005.yaml)（422 行）、[T1543.003.yaml](AtomicRedTeam/atomics/T1543.003/T1543.003.yaml)（221 行）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，为测试定义，未在本机执行。

## 原子：schtasks 登录/启动触发（T1053.005 第 4 行定义，第 12 行命令）

```bat
schtasks /create /tn "T1053_005_OnLogon" /sc onlogon /tr "cmd.exe /c calc.exe"
schtasks /create /tn "T1053_005_OnStartup" /sc onstart /ru system /tr "cmd.exe /c calc.exe"
```

- 用途：第一条创建用户登录触发的任务；第二条创建系统启动触发、以 `SYSTEM` 运行的任务，演示计划任务的两种常见触发方式。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；`schtasks` 自 Windows Vista/Server 2008 起为系统自带命令，更早版本行为不同，上游未限定最低版本。`/ru system` 用于系统启动触发器，需要管理员。
- 参数：`/tn` 任务名，`/sc onlogon|onstart` 触发类型，`/tr` 要运行的程序，`/ru` 运行账户。上游任务名固定为 `T1053_005_OnLogon` 与 `T1053_005_OnStartup`，便于清理与检测规则定位。
- 预期观察：任务计划程序中新增两个任务；登录或系统启动时启动 `cmd.exe /c calc.exe`。创建后不会立即运行，需触发条件满足。
- 检测线索：安全日志 4698（创建计划任务）、4699（删除）与 4702（更新），事件字段与判读见 [4698 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4698(S) A scheduled task was created-bde1ef8ce203/正文.md)、[4702 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4702(S) A scheduled task was updated-093550c6f755/正文.md)；`schtasks.exe` 的命令行需要 4688 审核策略，前提见 [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)。
- 清理与回滚：第 15–17 行（`cleanup_command` 起）`schtasks /delete /tn "T1053_005_OnLogon" /f >nul 2>&1` 与 `schtasks /delete /tn "T1053_005_OnStartup" /f >nul 2>&1`。

## 原子：PowerShell 注册登录触发任务（T1053.005 第 77 行定义，第 88 行命令）

```powershell
$Action = New-ScheduledTaskAction -Execute "calc.exe"
$Trigger = New-ScheduledTaskTrigger -AtLogon
$User = New-ScheduledTaskPrincipal -GroupId "BUILTIN\Administrators" -RunLevel Highest
$Set = New-ScheduledTaskSettingsSet
$object = New-ScheduledTask -Action $Action -Principal $User -Trigger $Trigger -Settings $Set
Register-ScheduledTask AtomicTask -InputObject $object
```

- 用途：用 `ScheduledTasks` 模块的对象模型注册任务：动作 `calc.exe`，触发器 `AtLogon`，以 Administrators 组最高权限运行。
- 适用与前提：windows、powershell；上游 `elevation_required` 为 false，但主体写成 `BUILTIN\Administrators` 且 `-RunLevel Highest`，能否注册成功取决于当前用户是否有权为该组注册任务，未在本机核实。`New-ScheduledTask` 系列 cmdlet 自 Windows 8/Server 2012 的 PowerShell 3.0 起提供，上游未标明版本下限。
- 参数：`-Execute` 动作程序；`-AtLogon` 当前用户登录触发；`-GroupId` 以组为主体；`-RunLevel Highest` 提权运行；`-Settings` 用默认设置集；`Register-ScheduledTask` 的 `AtomicTask` 是任务名，`-InputObject` 接收组装好的对象。
- 预期观察：任务计划程序中多出 `AtomicTask`，主体为 Administrators，登录时运行 `calc.exe`。
- 检测线索：4698 事件包含任务 XML，可看 `UserId`、`LogonType`、`RunLevel` 与动作路径；主体是组而不是具体用户属于值得关注的特征。规则思路见 [按主机统计五分钟内的服务路径候选事件](../../检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md)（同文演示了事件聚合的写法）。
- 清理与回滚：第 96 行 `Unregister-ScheduledTask -TaskName "AtomicTask" -confirm:$false >$null 2>&1`。

## 原子：按 XML 注册带隐藏属性的任务（T1053.005 第 181 行定义，第 205 行命令）

```powershell
$xml = [System.IO.File]::ReadAllText("#{xml_path}")
Invoke-CimMethod -ClassName PS_ScheduledTask -NameSpace "Root\Microsoft\Windows\TaskScheduler" -MethodName "RegisterByXml" -Arguments @{ Force = $true; Xml =$xml; }
```

- 用途：读取任务 XML 文件，通过 CIM 的 `PS_ScheduledTask.RegisterByXml` 方法注册任务。原子名提到隐藏属性，隐藏标记写在 XML 的 `Hidden` 元素里，由模板文件提供。
- 适用与前提：windows、powershell，`elevation_required` 为 true；需要 `#{xml_path}` 指向的 XML 存在，默认 `PathToAtomicsFolder\T1053.005\src\T1053_05_SCTASK_HIDDEN_ATTRIB.xml`。该 `src/` 文件未随本主题归档，只保存了 YAML/Markdown，运行前需另行取得。`Invoke-CimMethod` 访问 `Root\Microsoft\Windows\TaskScheduler` 需管理员权限。
- 参数：`-Force $true` 允许覆盖同名任务；`Xml` 为完整任务 XML 字符串；任务名由 XML 内 `<RegistrationInfo>`/`<URI>` 决定，上游清理按 `atomic red team` 名称删除。
- 预期观察：任务注册成功，在任务计划程序默认视图中可能因 `Hidden=true` 不显示或难以发现，`schtasks /query` 仍可列出。
- 检测线索：4698 事件与导出任务 XML 中的 `<Hidden>true</Hidden>`；`schtasks /query /xml` 或直接读取 `C:\Windows\System32\Tasks` 下文件可以绕过界面隐藏。批量核查思路见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md) 与 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)。
- 清理与回滚：第 209 行 `Unregister-ScheduledTask -TaskName "atomic red team" -confirm:$false >$null 2>&1`。

## 原子：改写 Fax 服务的 binPath（T1543.003 第 5 行定义，第 25 行命令）

```bat
sc config #{service_name} binPath= "C:\windows\system32\WindowsPowerShell\v1.0\powershell.exe -noexit -c \"write-host 'T1543.003 Test'\""
sc start #{service_name}
```

- 用途：不新建服务，而是把已有服务（默认 `Fax`）的可执行路径改为 PowerShell 命令行，再启动服务验证服务控制管理器可以拉起任意命令。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；`sc config` 修改服务配置需要管理员。默认参数 `service_name=Fax`、`service_binpath=C:\WINDOWS\system32\fxssvc.exe`。Fax 服务在部分 Windows 版本默认禁用或不存在，能否启动取决于系统状态。
- 参数：`sc config <服务名> binPath= "<路径>"` 注意等号后有空格；`sc start` 启动；`-noexit` 让 PowerShell 不因命令结束退出，`-c` 执行给定字符串。
- 预期观察：服务 `Fax` 的 `ImagePath` 变为 PowerShell 命令；启动后出现由 `services.exe` 拉起的 `powershell.exe`，打印 `T1543.003 Test`。服务以服务账户身份运行，桌面交互受限。
- 检测线索：系统日志 7045（服务安装，仅新建时）不一定出现，改写已有服务更多依赖 4697 或注册表 `HKLM\SYSTEM\CurrentControlSet\Services\<名>\ImagePath` 变更；规则写法见 [为 System 7045 写服务路径候选规则](../../检测响应/Sigma规则/为 System 7045 写服务路径候选规则.md) 与 [4697 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4697(S) A service was installed in the system-5566faa5adcc/正文.md)；服务配置的离线查看方法见 [按服务名列出启动账户、映像配置与启动方式](../../Windows/服务管理/按服务名列出启动账户、映像配置与启动方式.md)。
- 清理与回滚：第 29 行 `sc config #{service_name} binPath= "#{service_binpath}" >nul 2>&1` 写回默认 `fxssvc.exe`。清理只恢复 `binPath`，不停止已启动的服务；若服务原本为禁用状态，`sc config` 不会恢复启动类型。

## 原子：sc create 安装服务（T1543.003 第 31 行定义，第 68 行命令）

```bat
sc.exe create #{service_name} binPath= "#{binary_path}" start=#{startup_type}  type=#{service_type}
sc.exe start #{service_name}
```

- 用途：注册新服务并启动，`start=auto` 让它随系统启动，是服务持久化的标准形态。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true。默认 `service_name=AtomicTestService_CMD`、`binary_path=PathToAtomicsFolder\T1543.003\bin\AtomicService.exe`、`startup_type=auto`、`type=Own`。YAML 的 dependency 要求 `bin\AtomicService.exe` 存在，该二进制未随本主题归档。
- 参数：`binPath=` 服务映像路径（等号后必须有空格）；`start=` 启动类型 `auto|demand|disabled`；`type=` 服务类型 `Own|share|kernel|filesys|rec`；`sc start` 立即启动。
- 预期观察：新服务出现在服务列表，启动类型自动；`sc start` 后以服务身份运行指定程序，默认程序是上游的测试用 `AtomicService.exe`。
- 检测线索：系统日志 7045 记录服务名、映像路径、启动类型与服务账户，格式说明见 [为 System 7045 写服务路径候选规则](../../检测响应/Sigma规则/为 System 7045 写服务路径候选规则.md)；安全日志 4697 见上文链接；服务安装后注册表 `Services\<名>` 可离线核对（[Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)）。
- 清理与回滚：第 71–73 行 `sc.exe stop #{service_name} >nul 2>&1` 与 `sc.exe delete #{service_name} >nul 2>&1`。`sc delete` 只是标记删除，服务句柄释放后才从注册表消失。

## 原子：New-Service 安装服务（T1543.003 第 74 行定义，第 103 行命令）

```powershell
New-Service -Name "#{service_name}" -BinaryPathName "#{binary_path}"
Start-Service -Name "#{service_name}"
```

- 用途：用 PowerShell 的 `New-Service` 注册服务并启动，与 `sc create` 等价但走 cmdlet。
- 适用与前提：windows、powershell，`elevation_required` 为 true；默认 `service_name=AtomicTestService_PowerShell`、`binary_path=PathToAtomicsFolder\T1543.003\bin\AtomicService.exe`，同样依赖未归档的二进制。`New-Service` 自 PowerShell 2.0 起提供，未设启动类型时默认为 Manual，要开机自启需另加 `-StartupType Automatic`。
- 参数：`-Name` 服务名；`-BinaryPathName` 映像路径；`Start-Service` 启动。
- 预期观察：服务登记并运行；因为未设置 `-StartupType`，默认手动启动，测试只演示注册与启动动作。
- 检测线索：同 7045/4697；`New-Service` 的调用进程通常是 `powershell.exe`，可与 `sc.exe` 路径区分。服务对象权限与可写性检查见 [用 AccessChk 复核指定实验账户的服务对象写权限](../../Windows/服务管理/用%20AccessChk%20复核指定实验账户的服务对象写权限.md)。
- 清理与回滚：第 106–109 行先 `Stop-Service`，再用 `(Get-WmiObject Win32_Service -filter "name='#{service_name}'").Delete()` 删除，`try/catch` 吞掉删除异常。

## 其余原子

| 位置 | 起始行 | 概要 |
| --- | --- | --- |
| T1053.005 原子 2 | 20 | 本地一次性任务，`/SC ONCE /ST #{time}` |
| T1053.005 原子 3 | 42 | 向远程主机 `/S #{target}` 注册每日任务，带 `/RU`、`/RP` |
| T1053.005 原子 6 | 130 | `PS_ScheduledTask.RegisterByXml` 注册 `T1053_005_WMI`（与原子 8 方法相同） |
| T1053.005 原子 7 | 158 | 任务从 HKCU 注册表读 Base64 值解码后执行 |
| T1053.005 原子 9 | 210 | 注册后修改已有任务动作（`Set-ScheduledTask`） |
| T1053.005 原子 10 | 233 | 依赖 PsExec 与 GhostTask.exe 的“隐藏任务”变体 |
| T1053.005 原子 11、12 | 286 / 315 | 改写 `mscfile\shell\open\command`，任务启动 `compmgmt.msc`/`eventvwr.msc` 时执行指定程序 |
| T1053.005 原子 13、14 | 343 / 402 | Turla Topinambour 释放器与 KopiLuwak 的 `wscript` 任务 |
| T1543.003 原子 4 | 110 | TinyTurla：注册 `W64Time` 共享 `svchost` 服务，写 `ServiceDll` 指向 `w64time.dll` |
| T1543.003 原子 5 | 144 | `sc.exe \\host create` 远程安装服务 |
| T1543.003 原子 6 | 190 | `Set-ServiceBinaryPath` 改写已有服务路径，再恢复原路径 |

原子 13 的命令是内嵌 C# 的多行脚本，原文较长，这里不摘录。

## 关联检测与防御资料

- [Sigma 规则：为 System 7045 写服务路径候选规则](../../检测响应/Sigma规则/为%20System%207045%20写服务路径候选规则.md)、[按主机统计五分钟内的服务路径候选事件](../../检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md)。
- [Windows 审计证据：4697 服务安装](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4697(S)%20A%20service%20was%20installed%20in%20the%20system-5566faa5adcc/正文.md)、[4698 计划任务创建](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4698(S)%20A%20scheduled%20task%20was%20created-bde1ef8ce203/正文.md)。
- [Windows 服务管理：按服务名列出启动账户、映像配置与启动方式](../../Windows/服务管理/按服务名列出启动账户、映像配置与启动方式.md)。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1053.005.yaml](AtomicRedTeam/atomics/T1053.005/T1053.005.yaml)、[T1543.003.yaml](AtomicRedTeam/atomics/T1543.003/T1543.003.yaml)。本篇为补写注释，代码块为上游测试定义摘录，预期观察与检测线索为阅读推断，未执行验证；上游 `bin/`、`src/` 中的二进制与脚本未归档。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
