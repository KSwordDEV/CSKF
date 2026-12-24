# PowerShell 遥测观测（B-EVA-03）

核对 PowerShell 脚本块日志 4104、模块日志 4103、`-EncodedCommand` 记录路径与 PowerShell 7（pwsh）策略路径差异，给出可复制的只读查询与解码对照命令。

适用系统与版本：Windows 10/11、Windows Server 2016+；Windows PowerShell 5.1 与 PowerShell 7.x（pwsh） ｜ 权限与前提：管理员 PowerShell；4103/4104 需对应 GPO/策略键预先启用；读取 4688 命令行需开启进程创建命令行审计 ｜ 完整命令：`Get-WinEvent -FilterHashtable`、`Get-ItemProperty`、`ToXml()`、`[Text.Encoding]::Unicode.GetString` ｜ 预期输出或字段样例：4104 `ScriptBlockText`/`ScriptBlockId`/`MessageNumber`/`MessageTotal`、4103 `Payload`/`ContextInfo`、4688/Sysmon 1 `CommandLine` 含 `-EncodedCommand` ｜ 失败或空结果判据：策略键缺失或未下发时 4103/4104 为空；长脚本分片缺失导致 `Complete=False`；5.1 与 7.x 策略键不同 ｜ 对应事件与日志字段：PowerShell Operational 4103/4104/4105/4106、Windows PowerShell 400、Security 4688、Sysmon 1，`<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn 与 PowerShell 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows PowerShell 5.1 与 PowerShell 7.x（`powershell.exe` 与 `pwsh.exe`）在 Windows 上均可通过 ETW 写入 `Microsoft-Windows-PowerShell/Operational`；具体事件字段、通道可用性与策略键必须以目标版本核对。
- 策略键差异：Windows PowerShell 5.1 读取 `HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging`；PowerShell Core/7.x 另有 `HKLM\SOFTWARE\Policies\Microsoft\PowerShellCore\ScriptBlockLogging`（库内 PowerShell 7 源码 `Utils.cs` 核对）。仅查 5.1 键可能漏掉 pwsh 的策略状态。
- 占位符：`<LOG_PATH>`、`<EVENT_ID>`、`<SCRIPT_BLOCK_ID>`、`<MAX_EVENTS>`、`<OUT>`。

## 权限与前提

- 建议管理员只读会话；4104 记录完整脚本块文本（可能包含明文凭据），原始导出放入隔离工作目录 `<OUT>`，不将真实脚本内容写入正式卡片。
- 4104 由「启用 PowerShell 脚本块日志记录」开启（`EnableScriptBlockLogging=1`）；4103 由「启用模块日志记录」开启，需同时配置 `EnableModuleLogging=1` 与 `ModuleNames`，否则开关存在也可能不产出命令记录。
- `-EncodedCommand` 在进程创建事件（4688/Sysmon 1）的 `CommandLine` 中仍是 Base64 编码态；本卡只做只读解码对照，不执行解码后的内容。

## 完整命令

```powershell
# 1) 分别核对 5.1 与 PowerShellCore(7.x) 的脚本块/模块日志策略键。
$paths = @(
  'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging',
  'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging',
  'HKLM:\SOFTWARE\Policies\Microsoft\PowerShellCore\ScriptBlockLogging',
  'HKLM:\SOFTWARE\Policies\Microsoft\PowerShellCore\ModuleLogging'
)
foreach ($p in $paths) {
    $item = Get-ItemProperty -Path $p -ErrorAction SilentlyContinue
    if ($item) { [pscustomobject]@{ PolicyPath = $p; EnableScriptBlockLogging = $item.EnableScriptBlockLogging;
        EnableModuleLogging = $item.EnableModuleLogging; ModuleNames = $item.ModuleNames } }
}

# 2) 读取 4104 与 4103；FilterHashtable 按通道和 ID 过滤，ToXml() 取原始 EventData 字段。
$psLog = 'Microsoft-Windows-PowerShell/Operational'
Get-WinEvent -FilterHashtable @{ LogName = $psLog; Id = 4104, 4103 } -MaxEvents <MAX_EVENTS> |
    ForEach-Object {
        $ev = [xml]$_.ToXml()
        $data = @{}
        foreach ($d in $ev.Event.EventData.Data) { $data[$d.Name] = $d.'#text' }
        [pscustomobject]@{ TimeCreated = $_.TimeCreated; EventId = $_.Id;
            ScriptBlockId = $data['ScriptBlockId']; MessageNumber = $data['MessageNumber'];
            MessageTotal = $data['MessageTotal']; ScriptBlockText = $data['ScriptBlockText'];
            Payload = $data['Payload']; ContextInfo = $data['ContextInfo'] }
    } | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'ps_telemetry.csv')

# 3) 按 ScriptBlockId 聚合长脚本分片，检测分片是否完整（MessageNumber=1..MessageTotal）。
$sb = Get-WinEvent -FilterHashtable @{ LogName = $psLog; Id = 4104;
    StartTime = (Get-Date).AddHours(-4) } -ErrorAction SilentlyContinue |
    Where-Object { ([xml]$_.ToXml()).Event.EventData.Data | Where-Object { $_.Name -eq 'ScriptBlockId' -and $_.'#text' -eq '<SCRIPT_BLOCK_ID>' } }
$sb | Sort-Object { ([xml]$_.ToXml()).Event.EventData.Data | Where-Object Name -eq 'MessageNumber' | Select-Object -ExpandProperty '#text' } |
    Select-Object TimeCreated, Id, Message

# 4) 在进程创建事件中筛出 -EncodedCommand 并离线解码为 UTF-16LE 文本供核对（仅解码，不执行）。
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4688 } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match '(?i)-EncodedCommand|-enc\s' } |
    Select-Object TimeCreated, Id, Message
$b64 = '<BASE64_PLACEHOLDER>'
[Text.Encoding]::Unicode.GetString([Convert]::FromBase64String($b64))
```

参数就地说明：`-FilterHashtable` 的 `StartTime` 将查询限定在测试时间窗内；`ToXml()` 保留 `EventData` 原始键名，避免中文/英文 `Message` 模板位置差异；`[Text.Encoding]::Unicode` 对应 PowerShell `-EncodedCommand` 的 UTF-16LE Base64 编码；`<BASE64_PLACEHOLDER>` 为合成占位，核对时替换为隔离导出样本中的编码串，不写真实命令内容。

## 预期输出或字段样例

合成样例（字段名为示意，值为占位符）：

```text
PolicyPath                                                      EnableScriptBlockLogging  EnableModuleLogging
HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\...        1                         1
HKLM:\SOFTWARE\Policies\Microsoft\PowerShellCore\...            1                         1
```

```text
EventId  ScriptBlockId                      MessageNumber  MessageTotal  ScriptBlockText
4104     <SCRIPT_BLOCK_ID>                  1              2             <SCRIPT_TEXT_PART_1>
4104     <SCRIPT_BLOCK_ID>                  2              2             <SCRIPT_TEXT_PART_2>
```

判读要点：4104 的 `ScriptBlockText` 是解码后的脚本文本，可与 `-EncodedCommand` 的离线解码结果对照；4103 的 `Payload`/`ContextInfo` 记录模块流水线与命令片段，粒度与 4104 不同；4105/4106 提供脚本块执行起止上下文，字段名按本机 XML 核对。

## 失败或空结果判据

- 4104 与 4103 全空 → 先查策略键与 GPO（`gpresult /r`）；未下发时不能假定脚本执行无遥测。Windows PowerShell 5.1 与 pwsh 7.x 的策略键分别检查，避免单边误判。
- `MessageNumber`/`MessageTotal` 显示分片缺失（`Complete=False`）→ 长脚本跨日志滚动边界、采集端丢弃大 XML 或时间窗截断；放宽时间窗并核对 EVTX 容量与转发限制。
- 4688 无 `CommandLine` 内容 → 未启用“审核进程创建”的命令行包含子项；Sysmon 1 默认带 `CommandLine`，可改用 `Microsoft-Windows-Sysmon/Operational`。
- `Windows PowerShell` 400 事件可见但 4104 缺失 → 引擎启动有记录而脚本块日志未启用或被策略关闭；检查 `EnableScriptBlockLogging` 是否被改为 0（可由 Sysmon 13 / 4657 观察）。
- PowerShell 7 差异：7.3 起扩展发送给 AMSI 的数据以包含 .NET 方法调用；5.1 的实现细节与 7.x 不同，不能把 7.x 源码结论直接套用到 5.1。

## 对应事件与日志字段

| 通道 | 事件 ID | 关键字段（以目标机 XML 核对） | 说明 |
| --- | --- | --- | --- |
| `Microsoft-Windows-PowerShell/Operational` | `4104` | `ScriptBlockId`、`MessageNumber`、`MessageTotal`、`ScriptBlockText`、`Path` | 脚本块日志，长脚本分片 |
| `Microsoft-Windows-PowerShell/Operational` | `4103` | `Payload`、`ContextInfo` | 模块日志，需 `ModuleNames` |
| `Microsoft-Windows-PowerShell/Operational` | `4105`/`4106` | `ScriptBlockId` 及上下文字段 | 脚本块执行开始/结束 |
| `Windows PowerShell` | `400` | 引擎版本与宿主命令行线索（按 XML 核对） | 引擎启动/可用状态 |
| `Security` | `4688` | `CommandLine`、`NewProcessName`、`ParentProcessName` | 需开启命令行审计 |
| `Microsoft-Windows-Sysmon/Operational` | `1` | `Image`、`CommandLine`、`ParentImage`、`User` | 进程创建含命令行 |

离线导出路径记 `<LOG_PATH>`，条件事件号记 `<EVENT_ID>`；不写入真实脚本正文与凭据。

## 规则方向与误报对照

- 规则方向：4104 `ScriptBlockText` 中 `Invoke-WebRequest`/`FromBase64String`/`AmsiUtils`/`VirtualProtect` 等行为特征与 4688/Sysmon 1 的 `-EncodedCommand`/`-w hidden`/`-nop` 组合，按 `ScriptBlockId` 与进程时间窗关联；4103 用于补齐 4104 未开启时的命令片段。
- 误报对照：合法运维脚本、DSC/配置管理、CI 构建与管理员手工编码命令都会命中同样关键词；`-EncodedCommand` 本身不是恶意证据。规则需结合父进程链、用户上下文、目标网络与后续文件落地，并在自有环境建立正常脚本白名单。

## 来源与许可

- 来源：Microsoft Learn，About Logging in Windows PowerShell <https://learn.microsoft.com/en-us/powershell/scripting/whats-new/what-s-new-in-powershell-73>、`about_Pwsh` <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pwsh>；库内 PowerShell 7 源码 `Utils.cs`/`SecuritySupport.cs` 注释；版本：PowerShell 7.4 文档与固定提交 `6460b241f9291c850a0df92000b3544191739748`；取得时间：2026-12-24；许可：Microsoft 文档 CC BY 4.0、PowerShell 源码 MIT；适用条件：授权主机只读日志核对。
- 库内对照：[Windows 系统与应用事件字段表](../../检测工程与证据/字段与事件/Windows系统事件.md)、[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[PowerShell 脚本块安全前置检查与 ETW 注释](../../内存与执行环境/无文件执行与脚本引擎/拆解注释/02-ScriptBlock安全前置检查与成员调用通知.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。策略键、事件号与字段按 Microsoft 文档与库内源码注释核对，未在本机启用策略或采集真实 4103/4104 事件。
