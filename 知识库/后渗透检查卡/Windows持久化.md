# Windows 持久化检测

围绕服务安装（7045）、计划任务创建与更新（4698/4702）、自启动注册表值与键写入、COM 劫持和 WMI 事件订阅五类位置做只读排查。命令只检索与读取状态，不安装、删除或修改任何持久化项。

适用系统与版本：Windows 10/11、Windows Server 2016+；PowerShell 5.1+；Sysmon 事件需目标已部署 Sysmon（13+） ｜ 权限与前提：本机或远端管理员/事件日志读取权限；4698/4702/4657 需对应审计子类别开启；Sysmon 12/13/19–21 需在 Sysmon 配置中启用 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：System 7045、Security 4697/4698/4702/4657、Sysmon 12/13/14/19/20/21 ｜ 来源与许可：Microsoft Learn 与 Sysmon 官方文档＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- `7045` 在 `System` 日志（提供程序 `Service Control Manager`），装服务即默认记录，无需额外安全审计策略（System 日志未被清掉或覆盖时均可查）。
- `4697`（Security 服务安装）需启用「审核安全系统扩展」（Audit Security System Extension），现场常未开启，因此优先用 7045，4697 作补充。Security `4699` 是计划任务删除（见 [清理操作](清理操作.md)），不要当成服务删除。
- `4698`（创建任务，`TaskContent`）与 `4702`（更新任务，XML 字段为 `TaskContentNew`）需「审核其他对象访问事件」（Audit Other Object Access Events）；Windows 10 1903+/Server 2019+ 的 4698 还包含 `ClientProcessId`/`ClientProcessStartKey` 等客户端进程字段（旧版本没有，字段核对见本地官方事件 README）。
- COM 劫持注册表事件：Sysmon 13（值设置，`EventType` 为 `SetValue`）比依赖目标对象 SACL 的 Security 4657 更常见；WMI 订阅对应 Sysmon 19/20/21，若未装 Sysmon 则只能查实时 WMI 订阅实例。

## 权限与前提

- 读取 Security/System 日志需管理员或「事件日志读取者」；读取 `HKLM\SYSTEM` 部分键和 WMI `root\subscription` 通常需管理员权限。
- 占位符：`<TARGET_IP>`（目标主机）、`<SERVICE_NAME>`（服务名）、`<TASK_NAME>`（计划任务路径/名）、`<CLSID>`（COM 类 GUID）、`<LOG_PATH>`（导出日志路径）、`<EVENT_ID>`（检索事件号）。
- 所有 `Get-*`、`reg query` 与 CIM 查询均为只读；不会触发计划任务运行或服务启动。

## 完整命令

```powershell
$Start = (Get-Date).AddDays(-7)
$Computer = '<TARGET_IP>'   # 本机排查可改为 $env:COMPUTERNAME；离线分析可把 Get-WinEvent 改为 -Path '<LOG_PATH>'

# 1) 服务安装 7045（System 日志）与 4697（Security 日志，若已开启审计）；按 XML 字段提取避免本地化文本差异
$svcEvents = Get-WinEvent -FilterHashtable @{ LogName='System'; Id=7045; StartTime=$Start } -ComputerName $Computer -ErrorAction SilentlyContinue
$svcEvents | ForEach-Object {
    [xml]$x = $_.ToXml()
    $d = @{}
    foreach ($n in $x.Event.EventData.Data) { if ($n.Name) { $d[$n.Name] = $n.InnerText } }
    [pscustomobject]@{
        TimeUtc = $_.TimeCreated.ToUniversalTime(); EventId = 7045
        ServiceName = $d['ServiceName']; ImagePath = $d['ImagePath']
        StartType = $d['StartType']; AccountName = $d['AccountName']
    }
} | Format-List

# 2) 当前服务现状与二进制签名、路径交叉核对（关注 User-mode 可写目录、无签名、随机名或 -EncodedCommand 参数）
Get-CimInstance Win32_Service -ComputerName $Computer -ErrorAction SilentlyContinue |
    Where-Object { $_.PathName -match 'Users\\Public|\\Temp\\|AppData|\\ProgramData\\' -or $_.PathName -match 'powershell|cmd\.exe|rundll32|regsvr32' } |
    Select-Object Name, State, StartMode, StartName, PathName, ProcessId | Format-List

# 3) 计划任务创建/更新事件与现有非微软目录任务（4698 用 TaskContent，4702 用 TaskContentNew）
Get-WinEvent -FilterHashtable @{ LogName='Security'; Id=4698,4702; StartTime=$Start } -ComputerName $Computer -ErrorAction SilentlyContinue |
    ForEach-Object {
        [xml]$x = $_.ToXml()
        $d = @{}
        foreach ($n in $x.Event.EventData.Data) { if ($n.Name) { $d[$n.Name] = $n.InnerText } }
        $taskXmlText = if ($d['TaskContent']) { $d['TaskContent'] } else { $d['TaskContentNew'] }
        [xml]$taskXml = $taskXmlText
        $cmd = ($taskXml.Task.Actions.Exec.Command -join ' ')
        $arg = ($taskXml.Task.Actions.Exec.Arguments -join ' ')
        [pscustomobject]@{
            TimeUtc = $_.TimeCreated.ToUniversalTime(); EventId = $_.Id
            TaskName = $d['TaskName']; SubjectUser = $d['SubjectUserName']
            ExecCommand = $cmd; Arguments = $arg
        }
    } | Format-Table -Wrap

$cs = New-CimSession -ComputerName $Computer -ErrorAction SilentlyContinue
if ($cs) {
    Get-ScheduledTask -CimSession $cs -ErrorAction SilentlyContinue |
        Where-Object { $_.TaskPath -notlike '\Microsoft*' } |
        ForEach-Object { $t = $_; $t.Actions | ForEach-Object { [pscustomobject]@{ TaskName = $t.TaskPath + $t.TaskName; Execute = $_.Execute; Arguments = $_.Arguments } } } |
        Format-Table -Wrap
    Remove-CimSession $cs -ErrorAction SilentlyContinue   # 仅关闭本地只读会话句柄，不改远端配置
}

# 4) Run/RunOnce/Winlogon/IFEO 常见自启动与调试器劫持位置（reg query 支持 -ComputerName 远端查询）
reg query "\\$Computer\HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run" /s
reg query "\\$Computer\HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Run" /s
reg query "\\$Computer\HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Shell
reg query "\\$Computer\HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Userinit
reg query "\\$Computer\HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options" /s /v Debugger

# 5) Sysmon 注册表（12/13）、COM 相关、WMI 订阅（19/20/21）事件
Get-WinEvent -FilterHashtable @{ LogName='Microsoft-Windows-Sysmon/Operational'; Id=12,13,19,20,21; StartTime=$Start } -ComputerName $Computer -ErrorAction SilentlyContinue |
    Where-Object {
        $_.Message -match 'CurrentVersion\\Run|InprocServer32|LocalServer32|CommandLineEventConsumer|ActiveScriptEventConsumer|__EventFilter' -or
        $_.Id -in 19,20,21
    } |
    Select-Object TimeCreated, Id, @{n='Message';e={$_.Message -replace '\s+',' '}} | Format-List

# 6) 实时 WMI 永久事件订阅枚举（无需 Sysmon 即可发现当前仍存在的订阅三件套）
Get-CimInstance -Namespace 'root\subscription' -ClassName '__EventFilter' -ComputerName $Computer -ErrorAction SilentlyContinue | Select-Object Name, Query, QueryLanguage
Get-CimInstance -Namespace 'root\subscription' -ClassName '__EventConsumer' -ComputerName $Computer -ErrorAction SilentlyContinue | Select-Object Name, CommandLineTemplate, ScriptText, ScriptingEngine
Get-CimInstance -Namespace 'root\subscription' -ClassName '__FilterToConsumerBinding' -ComputerName $Computer -ErrorAction SilentlyContinue | Select-Object Filter, Consumer

# 7) 指定 CLSID 的 COM 注册位置核对（HKCU\Software\Classes 优先于 HKLM 覆盖）
$Clsid = '<CLSID>'
reg query "\\$Computer\HKCU\Software\Classes\CLSID\$Clsid" /s
reg query "\\$Computer\HKLM\Software\Classes\CLSID\$Clsid" /s
```

参数就地说明：`FilterHashtable` 中 `LogName` 不能和 `-Path` 混用（离线读 `<LOG_PATH>` 时去掉 `LogName`）；`$x.Event.EventData.Data` 的 `Name` 对 7045 为 `ServiceName`/`ImagePath`/`ServiceType`/`StartType`/`AccountName`，对 4702 任务内容字段为 `TaskContentNew`；`reg query ... /s` 递归列出子键和值，`/v` 只查指定值；`New-CimSession` 建立到远端 WMI/CIM 会话供 `Get-ScheduledTask -CimSession` 读取任务定义。

## 预期输出或字段样例

合成样例（7045 结构化输出与 Sysmon 19/20 摘要）：

```text
EventId     : 7045
TimeUtc     : 2026-12-24T09:20:11Z
ServiceName : <SERVICE_NAME>
ImagePath   : C:\ProgramData\<APP_DIR>\<SYNTH_SERVICE>.exe -k <SYNTH_PARAM>
StartType   : 自动启动
AccountName : LocalSystem

EventID: 19  Operation: Created  Name: <SYNTH_FILTER>
Query: SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_LocalTime'
EventID: 20  Operation: Created  Name: <SYNTH_CONSUMER>  Type: CommandLineEventConsumer
Destination: powershell.exe -WindowStyle Hidden -File C:\ProgramData\<APP_DIR>\<SYNTH_SCRIPT>.ps1
```

判读要点：
- `ImagePath` 指向 `ProgramData`/`AppData`/`Temp`/`Users\Public` 下可执行文件、未签名二进制、`rundll32.exe`/`regsvr32.exe` 加载异常模块，或账户为 `LocalSystem` 的非微软新装服务属高优先级线索。
- COM 劫持特征：同一 `{CLSID}` 在 `HKCU\Software\Classes\CLSID\` 下存在且 `InprocServer32` 指向非微软路径（HKCU 覆盖 HKLM 且无需管理员写 HKLM），或原 CLSID 的 `InprocServer32` 被改为脚本宿主/非默认 DLL。
- 任务计划：`TaskName` 随机字符或伪装微软前缀但不在 `\Microsoft\` 标准路径下、`Exec.Command` 调用 `powershell.exe -enc`/`wscript`/`mshta`/`rundll32` 均为复核点。

## 失败或空结果判据

- Sysmon 通道报「找不到指定的日志」→ 目标未安装 Sysmon 或通道名不同；先执行 `Get-WinEvent -ListLog *sysmon* -ComputerName $Computer` 核对，未装 Sysmon 时退回 7045/4698、注册表当前值与 WMI 实时枚举。
- 有当前 Run/服务/任务/WMI 项但查不到 4698/4657 事件 → 审计子类别未启用（用 `auditpol /get /category:*` 查 `Other Object Access Events` 与 `Registry`），或日志已被覆盖/清理；审计默认往往不含其他对象访问成功。
- `reg query "\\<TARGET_IP>\..."` 报「拒绝访问」或「网络路径不存在」→ 远程注册表服务（RemoteRegistry）未启动或防火墙/权限限制；改用 `-CimSession`/WinRM 远端会话执行 `Get-ItemProperty` 或本机执行。
- `Get-ScheduledTask` 为空或仅返回少量 → CIM 会话建立失败或权限不足；检查 `$Error` 与 WinRM 连通性（`Test-WSMan` 只测连通不改配置）。
- `InprocServer32` 查询只显示默认项 `(Default)` → reg 输出中 `(Default)` 是未命名默认值，重点看其数据行是否为预期 DLL 全路径。
- 命中企业软件常驻 Run/WMI（如配置管理代理）→ 对照软件清单与数字签名（`Get-AuthenticodeSignature` 只读校验文件签名）排除合法运维项，把确认合法的服务路径/任务路径/WMI 查询哈希沉淀为本地白名单基线后再做差集告警。

## 对应事件与日志字段

- `System` 日志（`<LOG_PATH>`）：`7045`（服务安装，`Provider` = Service Control Manager），字段 `ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName`；`7036`（服务启动/停止状态变化，辅助判断新装服务何时启动）。
- `Security` 日志（检索 `<EVENT_ID>`）：`4697`（服务安装：`ServiceName`、`ServiceFileName`、`ServiceType`、`ServiceStartType`、`ServiceAccount`、`SubjectUserName`、`SubjectLogonId`）；`4698`（任务创建：`TaskName`、`TaskContent`、`SubjectUserName`、`SubjectLogonId`）；`4702`（任务更新：`TaskName`、`TaskContentNew`）；`4657`（注册表值修改：`ObjectName` 完整注册表路径、`ObjectValueName`、`OperationType`、`OldValue`、`NewValue`、`ProcessId`、`ProcessName`）。
- Sysmon `Microsoft-Windows-Sysmon/Operational`：`12`（键创建/删除/重命名：`EventType` = `CreateKey`/`DeleteKey`/`RenameKey`、`TargetObject`）；`13`（值设置/删除：`EventType` = `SetValue`/`DeleteValue`、`TargetObject`、`Details`）；`14`（键/值重命名）；`19`（WmiEventFilter：`Operation`、`Name`、`Query`）；`20`（WmiEventConsumer：`Operation`、`Name`、`Type`、`Destination`）；`21`（WmiEventConsumerToFilter：`Operation`、`Consumer`、`Filter`）；三类 Sysmon 事件均含 `Image`、`ProcessId`、`ProcessGuid`、`User`、`UtcTime`。
- 其他事件字段名有把握列出如上；具体现场事件字段若因 Sysmon 版本或任务版本不同存在差异，以导出 XML 的 `EventData/Data` 实测名称核对（写卡时核对）。

## 来源与许可

- 来源：Microsoft Learn 事件 7045（服务控制管理器事件文档 <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-query> 及服务管理说明）、Audit Other Object Access Events <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-other-object-access-events>、Sysmon 官方文档 <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>；本机 `System`/`Security` 事件模板与字段核对。版本：现行 Windows 与 Sysmon 文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点条款提供，仅作事实核对；适用条件：授权环境只读持久化排查。
- 库内官方事件核对入口：[官方事件与策略 README](../检测响应/Windows审计证据/官方事件与策略/README.md)（说明 4698/4702 客户端进程字段版本差异）、[来源与许可](../检测响应/Windows审计证据/官方事件与策略/来源与许可.md)。
- 相关检查卡：[账户变更](账户变更.md)、[横向移动](横向移动.md)、[清理操作](清理操作.md)、[域权限维持](域权限维持.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。事件号、字段名与注册表路径按官方文档和本机事件模板核对，未在靶场执行持久化植入或采集实测告警。
