# ETW 遥测与禁用痕迹（B-EVA-05）

盘点 ETW 会话与提供程序启用状态，识别日志停止、事件缺口与会话被干扰的痕迹，并区分丢事件、配置排除与刻意绕过。只做只读查询，不停止或创建 ETW 会话。

适用系统与版本：Windows 10/11、Windows Server 2016+（ETW 与 `logman` 可用版本） ｜ 权限与前提：管理员命令提示符/PowerShell；ETW-TI 订阅需 PPL Anti-Malware 及以上，普通管理员不可直接订阅 ｜ 完整命令：`logman query -ets`、`logman query providers`、`Get-WinEvent -ListProvider`、`Get-WinEvent -ListLog`、`wevtutil gl` ｜ 预期输出或字段样例：`logman` 会话 `Name`/`Status`/`Output Location`、`IsEnabled`/`RecordCount`/`LastWriteTime`、`EventsLost` 消费端统计 ｜ 失败或空结果判据：会话未列出或状态由 Running 变 Stopped；通道 `IsEnabled=False`；`EventsLost` 非零指向高负载丢事件而非绕过；classic provider 仅允许 1 个会话 ｜ 对应事件与日志字段：Sysmon 4/16、Security 1102/4719、System 104，`<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn ETW 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows 10/11 与 Windows Server 2016+；`logman` 随系统提供，会话枚举需管理员权限查看完整信息。
- ETW 三件套为 Provider / 会话 / 消费者；manifest/TraceLogging provider 最多 8 个并发会话，classic（MOF/WPP）provider 只能 1 个会话；系统最多约 64 个会话（含两个特殊会话）。具体上限按目标 Windows 版本核对。
- 占位符：`<LOG_CHANNEL>`、`<LOG_PATH>`、`<EVENT_ID>`、`<SESSION_NAME>`、`<PROVIDER>`、`<OUT>`。

## 权限与前提

- 管理员只读查询；不执行 `logman stop`/`logman update`/`wevtutil sl`/`wevtutil cl`。
- 订阅 `Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）需 PPL Anti-Malware 或更高保护级别；普通管理员无法直接消费 ETW-TI，本卡只核对会话与事件日志侧可见线索。
- 事件日志依赖 ETW 会话（如 `EventLog-System`、`EventLog-Application`）；会话停止会造成对应通道静默断流，须结合心跳与记录数判断。

## 完整命令

```cmd
rem 1) 列出当前活跃 ETW 会话及状态、输出位置（只读）。
logman query -ets

rem 2) 列出已注册提供程序，按名称筛选重点 provider（只读）。
logman query providers | findstr /I "Threat-Intelligence DotNETRuntime PowerShell Sysmon"
```

```powershell
# 3) 核对事件日志通道启用状态、记录数与最近写入时间，识别时间线缺口。
$channels = @('Security', 'System', 'Microsoft-Windows-PowerShell/Operational',
    'Microsoft-Windows-Sysmon/Operational', 'Microsoft-Windows-Windows Defender/Operational',
    'Microsoft-Windows-Kernel-Process/Operational')
foreach ($ch in $channels) {
    $log = Get-WinEvent -ListLog $ch -ErrorAction SilentlyContinue
    if ($log) {
        [pscustomobject]@{ Channel = $ch; IsEnabled = $log.IsEnabled;
            RecordCount = $log.RecordCount;
            MaxSizeMB = [math]::Round($log.MaximumSizeInBytes / 1MB, 1);
            LastWriteUTC = $log.LastWriteTime.ToUniversalTime().ToString('s') }
    } else {
        [pscustomobject]@{ Channel = $ch; IsEnabled = $null; RecordCount = $null; MaxSizeMB = $null; LastWriteUTC = $null }
    }
} | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'etw_channels.csv')

# 4) 查看指定提供程序注册的通道与事件模板，并只读读取通道配置。
Get-WinEvent -ListProvider '<PROVIDER>' -ErrorAction SilentlyContinue |
    Select-Object Name, LogLinks | Format-List
wevtutil gl '<LOG_CHANNEL>'

# 5) 查询采集链路自身的控制面事件：Sysmon 服务/配置变更、日志清除与审计策略改动。
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Sysmon/Operational'; Id = 4, 16 } -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, Message
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 1102, 4719 } -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, Message
Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 104 } -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, Message
```

参数就地说明：`logman query -ets` 仅列出活跃实时会话，`-ets` 指事件追踪会话；`logman query providers` 列出已注册提供程序，`findstr /I` 大小写不敏感筛选；`Get-WinEvent -ListLog` 读通道元数据，`LastWriteTime` 用于发现写入中断；`wevtutil gl` 只读输出通道配置；`-FilterHashtable` 按通道与 ID 过滤控制面事件。

## 预期输出或字段样例

合成样例：

```text
Name                    Type        Status        Output Location
EventLog-System         Trace       Running       <SYSTEM_LOG_PATH>
EventLog-Application    Trace       Running       <APP_LOG_PATH>
<SESSION_NAME>          Trace       Running       <OUT>
```

```text
Channel                                       IsEnabled  RecordCount  MaxSizeMB  LastWriteUTC
Microsoft-Windows-Sysmon/Operational          True       5000         100        2026-12-24T10:00:00Z
Microsoft-Windows-PowerShell/Operational      True       1200         40         2026-12-24T09:58:00Z
```

判读要点：`Status` 由 Running 变 Stopped 或安全产品会话消失，是会话被停止的线索；`LastWriteUTC` 停止前进且主机仍在线，构成日志断流；消费端统计 `EventsLost`/`RealTimeBuffersLost` 非零表示高负载丢事件，需与“事件被抑制”区分。`EventsLost` 需由消费端（如 krabsetw `trace_stats`）读取，不假设 `logman query -ets` 一定输出该字段。

## 失败或空结果判据

- `logman query -ets` 报 `Access is denied` → 非管理员，会话列表不完整；提权重采。
- 关键安全产品会话未列出或 `Status=Stopped` → 记录会话名、时间与同期 Sysmon 4/16、Security 1102/4719、System 104；也可能是授权维护或采集器崩溃（SilkETW 异常退出会停会话）。
- 某通道 `IsEnabled=False` → 不记录新事件，先区分未启用与绕过；启用需在授权窗口执行配置变更，本卡不修改。
- `EventsLost`/`RealTimeBuffersLost` 非零 → 事件丢失由缓冲不足或高负载造成，不能只凭事件条数下降判为 ETW 绕过；先扩容缓冲或降低事件速率后复测。
- Provider 的 `EventWriteEx` 使用 `EVENT_WRITE_FLAG_INPRIVATE` 或会话设置排除属性时，某采集器收不到事件属于设计行为，不是篡改。
- `Microsoft-Windows-Threat-Intelligence` 无法用普通会话订阅 → 准入限制（PPL），改用可见的进程/内存行为与内核回调侧遥测补盲。

## 对应事件与日志字段

| 来源 | 事件/指标 | 关键字段（以目标机核对） | 含义 |
| --- | --- | --- | --- |
| `logman query -ets` | 会话状态 | `Name`、`Status`、`Output Location` | 活跃会话与停服痕迹 |
| `logman query providers` | 提供程序清单 | 提供程序名/GUID | 注册与注销线索 |
| `Microsoft-Windows-Sysmon/Operational` | `4`/`16` | `ServiceName`、`State`、`Configuration` | Sysmon 服务状态与配置变更 |
| `Security` | `1102`/`4719` | `SubjectUserName`、`SubcategoryGuid`、`AuditPolicyChanges` | 日志清除与审计策略变更 |
| `System` | `104` | 清除者与时间字段（按 XML 核对） | 系统日志被清除 |
| 消费端统计 | `EventsLost`、`RealTimeBuffersLost` | 会话统计 | 区分丢事件与事件抑制 |

离线导出路径记 `<LOG_PATH>`，筛选事件号记 `<EVENT_ID>`；不写入真实会话输出路径或主机标识。

## 规则方向与误报对照

- 规则方向：以“主机心跳正常但多个日志通道 `LastWriteTime` 同时停滞 + 控制面事件（Sysmon 4/16、1102/4719、104）”判定采集链路中断；对进程内 `ntdll!EtwEventWrite`/`EtwEventWriteEx` 入口字节与 `.text` 页权限变更做内存侧补盲；结合 `AmsiScanBuffer` 与 `EtwEventWrite` 字符串共现识别通用补丁加载器。
- 误报对照：性能工具、合法 EDR 与诊断采集会创建/停止自有会话并占用会话位；classic provider 会话被抢占、日志轮转、磁盘满、采集器异常退出都会造成相似缺口。先核对会话归属、变更单与 `EventsLost`，再判为恶意禁用。

## 来源与许可

- 来源：Microsoft Learn，About Event Tracing <https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing>、Event Tracing Sessions <https://learn.microsoft.com/en-us/windows/win32/etw/event-tracing-sessions>、Configuring and Starting an Event Tracing Session <https://learn.microsoft.com/en-us/windows/win32/etw/configuring-and-starting-an-event-tracing-session>、Enumerating Providers <https://learn.microsoft.com/en-us/windows/win32/etw/enumerating-providers>；库内 [ETW 架构与绕过：检测映射](../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 与 [终端检测机制官方文档](../../终端检测机制官方文档/README.md)（CC BY 4.0）；版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档 CC BY 4.0，项目补写 MIT；适用条件：授权主机只读会话盘点。
- 库内对照：[遥测覆盖与盲区：检测映射](../../检测工程与证据/遥测覆盖与盲区/检测映射.md)、[提交前基线与对照](基线与对照.md)、[AMSI 事件与触发条件](AMSI观测.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。会话模型、上限、控制面事件与 `EventsLost` 判据按 Microsoft 文档与库内静态整理核对，未在本机开启或停止 ETW 会话、未采集真实事件。
