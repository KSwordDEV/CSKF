# Windows 主机快速排查（B-DFIR-05）

一次性采集 Windows 主机进程、服务、启动项、计划任务、本地账户、网络连接与事件日志的只读快照，输出到 `<OUT>` 供离线比对；不修改系统配置，不结束进程。

适用系统与版本：Windows 10/11、Windows Server 2016+（PowerShell 5.1+，`ScheduledTasks`/`NetTCPIP` 模块） ｜ 权限与前提：管理员会话可读取完整命令行与其他用户进程信息；普通用户可运行大部分查询但受保护对象字段会缺失 ｜ 完整命令：`Get-CimInstance Win32_Process`/`Win32_Service`/`Win32_StartupCommand`、`Get-ScheduledTask`、`Get-LocalUser`、`Get-NetTCPConnection`、`Get-WinEvent` ｜ 预期输出或字段样例：CSV 含 `ProcessId/ParentProcessId/CommandLine`、`Name/PathName/StartName`、`LocalPort/RemoteAddress/OwningProcess` ｜ 失败或空结果判据：`Access is denied` 或命令行/路径为空按权限受限记录；4688 无结果需先核对审计子类别是否启用 ｜ 对应事件与日志字段：4688/4624/4625/4697/4698/4720/4732/7045/1102、Sysmon 1/3/11/13/14、`<EVENT_ID>`、`<LOG_PATH>` ｜ 来源与许可：Microsoft Learn CIM、PowerShell 与事件日志文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows 10/11 与 Windows Server 2016 及后续版本；`Get-ScheduledTask` 需 PowerShell 4.0+，`Get-NetTCPConnection` 需 Windows 8/Server 2012 及后续版本。
- 所有命令为只读查询；导出目录 `<OUT>` 应位于独立证据盘或受控路径，不写回系统目录。
- 本卡按 Microsoft 公开文档核对字段与命令形态，未在本机靶场执行。

## 权限与前提

- 管理员会话：读取其他用户进程的 `CommandLine`、服务 `PathName`/`StartName`、安全日志与全部计划任务动作。
- 普通用户会话：可采集基础快照，但受保护进程与日志通道可能返回 `Access is denied` 或空字段，须在报告中标注「权限受限」。
- 采集顺序按易失性由高到低：网络连接与进程 → 服务与启动项/任务 → 账户 → 事件日志；先记录 UTC 时间与主机标识。
- 占位符：`<OUT>`（输出目录）、`<DAYS>`（回溯天数，如 `7`）、`<PID>`、`<EVENT_ID>`、`<LOG_PATH>`。

## 完整命令

```powershell
# 0) 先固定采集时间、主机与当前上下文，所有导出写入 <OUT>。
New-Item -ItemType Directory -Force -Path <OUT> | Out-Null
Get-Date -Format o | Tee-Object -FilePath (Join-Path <OUT> 'utc_time.txt')
hostname | Tee-Object -FilePath (Join-Path <OUT> 'hostname.txt')
whoami /groups | Out-File -Encoding UTF8 (Join-Path <OUT> 'groups.txt')

# 1) 进程树与命令行：按创建时间倒序，便于先看新进程。
Get-CimInstance Win32_Process |
    Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine, CreationDate, SessionId |
    Sort-Object CreationDate -Descending |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'processes.csv')

# 2) 运行中的服务：映像路径、启动账户与关联进程。
Get-CimInstance Win32_Service | Where-Object { $_.State -eq 'Running' } |
    Select-Object Name, DisplayName, PathName, StartName, StartMode, ProcessId |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'services.csv')

# 3) 启动项与计划任务：启动文件夹/Run 键与任务动作。
Get-CimInstance Win32_StartupCommand |
    Select-Object Name, Command, Location, User |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'startup.csv')
Get-ScheduledTask | Select-Object TaskName, TaskPath, State,
    @{n='Principal';e={$_.Principal.UserId}},
    @{n='Exec';e={($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join '; '}} |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'tasks.csv')

# 4) 本地账户与管理员组成员。
Get-LocalUser | Select-Object Name, Enabled, LastLogon, PasswordLastSet |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'local_users.csv')
Get-LocalGroupMember -Group Administrators |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'local_admins.csv')

# 5) TCP 连接与监听端口，配合 OwningProcess 回查进程。
Get-NetTCPConnection | Where-Object { $_.State -in 'Listen','Established' } |
    Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, State, OwningProcess, CreationTime |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'tcp.csv')
Get-NetUDPEndpoint | Select-Object LocalAddress, LocalPort, OwningProcess |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'udp.csv')
arp -a | Out-File -Encoding UTF8 (Join-Path <OUT> 'arp.txt')

# 6) 近 <DAYS> 天关键安全事件与日志通道开关状态。
$Start = (Get-Date).AddDays(-<DAYS>)
Get-WinEvent -FilterHashtable @{ LogName='Security'; StartTime=$Start;
    Id=4624,4625,4688,4697,4698,4720,4732,4672,1102 } |
    Select-Object TimeCreated, Id, ProviderName, RecordId |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'security_events.csv')
Get-WinEvent -ListLog * | Where-Object { -not $_.IsEnabled } |
    Select-Object LogName, RecordCount | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'disabled_logs.csv')
```

参数就地说明：`Win32_Process` 的 `ParentProcessId` 与 `CreationDate` 用于重建父子关系；`Get-NetTCPConnection` 的 `CreationTime` 仅在较新系统提供；`Get-WinEvent -FilterHashtable` 在服务端按 `LogName`/`Id`/`StartTime` 过滤，比客户端 `Where-Object` 更快；`-ListLog *` 枚举通道，`IsEnabled=False` 表示日志通道被关闭；`Export-Csv -NoTypeInformation -Encoding UTF8` 去掉类型行并固定编码。

## 预期输出或字段样例

合成样例（不含真实主机、账户或地址）：

```text
ProcessId  ParentProcessId  Name          ExecutablePath                     CreationDate
<PID>      <PPID>           <BIN>.exe     C:\Windows\System32\<BIN>.exe      2026-12-24T<HH>:<MM>:<SS>
```

```text
LocalAddress  LocalPort  RemoteAddress  RemotePort  State       OwningProcess
0.0.0.0       <PORT>     0.0.0.0        0           Listen      <PID>
<HOST_IP>     <PORT>     <TARGET_IP>    <PORT>      Established <PID>
```

```text
TimeCreated           Id    ProviderName                       RecordId
2026-12-24T<HH>:<MM>  4688  Microsoft-Windows-Security-Auditing  <REC_ID>
```

判读要点：优先看新创建进程、父进程与映像路径不匹配、服务/任务指向临时目录或用户可写目录、监听端口非标准且对应进程无合法签名、管理员账户新增与日志通道被关闭；单一异常不足以定性，需与事件日志和网络回溯交叉验证。

## 失败或空结果判据

- `Get-CimInstance Win32_Process` 的 `CommandLine`/`ExecutablePath` 为空或报 `Access is denied` → 普通权限或受保护进程限制，改用管理员会话；仍为空则记录「权限受限」，不推断为无命令行。
- `Get-ScheduledTask` 不存在（Windows Server 2008 R2 及更早）→ 改用 `schtasks /query /fo LIST /v` 导出任务定义。
- `Get-NetTCPConnection` 的 `CreationTime` 列为空 → 系统版本较旧不支持该属性，按连接状态与进程启动时间近似判断。
- `Get-WinEvent -FilterHashtable` 返回空 → 先核对 `auditpol /get /category:*` 是否启用对应审核子类别（特别是进程创建 4688、登录 4624/4625），以及日志是否保留；空结果不代表无活动。
- 出现 `1102`（日志已清除）或 `disabled_logs.csv` 非空 → 记为取证缺口，并在时间线中标注盲区。

## 对应事件与日志字段

- 进程：Security `4688`（`ProcessName`/`CommandLine`/`CreatorProcessId`/`SubjectUserName`）；Sysmon `1`（`Image`/`ParentImage`/`CommandLine`/`Hashes`）、`3`（网络连接，`DestinationIp`/`DestinationPort`/`Image`）。
- 持久化与账户：Security `4697`/`7045`（服务安装，`ServiceFileName`/`ServiceAccount`）、`4698`/`4702`（计划任务创建/更新，`TaskName`/`TaskContent`）、`4720`（创建用户）、`4732`（加入本地组）、`4672`（分配特殊权限）；Sysmon `11`（文件创建）、`13`/`14`（注册表写入/重命名）、`19`/`20`/`21`（WMI 订阅）。
- 日志完整性：`1100`（事件日志服务启动）、`1102`（安全日志清除）；导出与汇总路径统一记 `<LOG_PATH>`，按 `<EVENT_ID>` 与 `RecordId` 引用；原始事件不复制进正式卡片。

## 来源与许可

- 来源：Microsoft Learn，`Win32_Process` <https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-process>、`Win32_Service` <https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-service>、`Get-WinEvent` <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent>、`Get-NetTCPConnection` <https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-nettcpconnection>、Windows 安全审核事件参考 <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/>；Sysmon 文档 <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>。版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：仅用于授权主机的只读排查。
- 项目补写部分（命令组合、判据与字段映射）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[应急排查清单.md](../数字取证/操作命令卡/应急排查清单.md)、[Windows日志导出.md](../数字取证/操作命令卡/Windows日志导出.md)、[进程与网络.md](../Windows/防守检查命令卡/进程与网络.md)、[服务与启动项.md](../Windows/防守检查命令卡/服务与启动项.md)、[持久化排查.md](持久化排查.md)。

## 证据状态

证据状态：文档核对。命令、CIM 属性与事件号按 Microsoft 官方文档核对，未运行真实主机命令或采集真实事件日志。
