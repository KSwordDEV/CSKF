# Defender 检测事件字段（B-EVA-02）

核对 Microsoft Defender 的 1116/1117、5007 与 `Get-MpThreatDetection` 字段含义，并厘清 Security 1102 的归属，避免在告警关联时把日志清除事件误当作 Defender 检出事件。只读查询，不修改策略。

适用系统与版本：Windows 10/11、Windows Server 2016+（Defender 防病毒已启用） ｜ 权限与前提：管理员 PowerShell 5.1+；读取 `Get-MpThreatDetection` 与 Security 通道需相应读取权限 ｜ 完整命令：`Get-WinEvent -FilterHashtable`、`ToXml()`、`Get-MpThreatDetection`、`Get-MpThreat` ｜ 预期输出或字段样例：1116 `Threat Name`/`Path`/`Detection Source`、1117 `Action Name`、5007 `NewValue`/`OldValue`/`RegistryValue`、1102 `SubjectUserName` ｜ 失败或空结果判据：WinDefend 停止或被第三方 AV 接管时 Defender Operational 无事件；事件 XML 字段名随版本变化；1102 不在 Defender 通道 ｜ 对应事件与日志字段：Defender Operational 1116/1117/5007/5001、Security 1102，`<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows 10/11 与 Windows Server 2016+；`Microsoft-Windows-Windows Defender/Operational` 通道与 `Defender` PowerShell 模块需 Defender 防病毒实际运行。
- 1116/1117 的字段取值（尤其 `Detection Source` 与 `Action Name` 枚举文本）随引擎版本与策略变化；5007 的 `NewValue`/`OldValue` 随具体配置项变化，落地规则前按目标版本 XML 核对。
- 占位符：`<LOG_PATH>`（离线 `.evtx` 路径）、`<EVENT_ID>`、`<LOG_CHANNEL>`、`<MAX_EVENTS>`、`<OUT>`。

## 权限与前提

- 以管理员 PowerShell 只读查询；非管理员读取 `Get-MpThreatDetection` 或 `Security` 日志可能报访问被拒绝。
- `1102` 属于 `Security` 通道（审计日志被清除），**不是** Defender 检测事件；`Microsoft-Windows-AMSI/Operational` 的 1100/1101/1102 也与 Security 1102 不同通道，查询时必须显式指定 `LogName`。
- 不执行 `Add-MpPreference`/`Set-MpPreference`、`Start-MpScan` 或任何处置动作。

## 完整命令

```powershell
# 1) 查询 Defender 检出与配置变更事件；FilterHashtable 按通道与 ID 过滤，避免全量扫描。
$defenderLog = 'Microsoft-Windows-Windows Defender/Operational'
Get-WinEvent -FilterHashtable @{ LogName = $defenderLog; Id = 1116, 1117, 5007, 5001 } -MaxEvents <MAX_EVENTS> |
    Select-Object TimeCreated, Id, LevelDisplayName, ProviderName, Message |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'defender_events.csv')

# 2) 导出事件 XML 的 EventData 键值对，核对字段实际名称与取值（不依赖本地化 Message 文本）。
Get-WinEvent -FilterHashtable @{ LogName = $defenderLog; Id = 1116, 1117, 5007 } -MaxEvents <MAX_EVENTS> |
    ForEach-Object {
        $ev = [xml]$_.ToXml()
        $data = @{}
        foreach ($d in $ev.Event.EventData.Data) { $data[$d.Name] = $d.'#text' }
        [pscustomobject]@{ TimeCreated = $_.TimeCreated; EventId = $_.Id; Fields = ($data | ConvertTo-Json -Compress) }
    } | Format-List

# 3) 威胁检测记录：InitialDetectionTime/ThreatID/ActionSuccess/Resources 等字段（按版本核对）。
Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending |
    Select-Object -First 20 InitialDetectionTime, ThreatID, ActionSuccess, Resources |
    Format-List

# 4) 威胁目录元数据与 Security 1102（审计日志清除）分开查询，避免通道混淆。
Get-MpThreat | Select-Object -First 10 ThreatId, Name, CategoryName
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 1102 } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, ProviderName, Message
```

参数就地说明：`-FilterHashtable` 的 `Id` 接受数组一次过滤多个事件号；`-MaxEvents` 限制读取条数；`ToXml()` 取原始 XML 以避开中文/英文 `Message` 模板差异；`ConvertTo-Json -Compress` 便于离线字段比对。`Get-MpThreat` 是本地威胁目录，不等同于检测命中记录。

## 预期输出或字段样例

合成样例（字段名与值均为示意，不含真实路径、样本名或账户）：

```text
TimeCreated          Id    Fields
2026-12-24T10:00:00Z 1116  {"Threat Name":"<THREAT_NAME>","Path":"<FILE_PATH>","Detection Source":"<SOURCE>","Threat ID":"<THREAT_ID>"}
2026-12-24T10:00:01Z 1117  {"Action Name":"<ACTION>","Path":"<FILE_PATH>","Threat Name":"<THREAT_NAME>"}
2026-12-24T10:05:00Z 5007  {"NewValue":"<NEW_VALUE>","OldValue":"<OLD_VALUE>","RegistryValue":"<REG_VALUE>"}
```

```text
InitialDetectionTime  ThreatID  ActionSuccess  Resources
2026-12-24T10:00:00Z  <ID>      True           {<RESOURCE_LIST>}
```

判读要点：1116 表示检测到恶意程序，1117 表示已对检测对象采取动作，二者按时间与 `Threat Name`/`Path` 关联；5007 表示 Defender 配置变更；`Get-MpThreatDetection` 为空只代表当前保留的检测记录为空，需回查 Operational 日志；Security 1102 记 `SubjectUserName`/`SubjectDomainName` 与清除时间，用于发现日志销毁，不是检出事件。

## 失败或空结果判据

- `Get-WinEvent` 报 `No events were found that match the specified selection criteria` → 可能是时间窗内无事件、Defender 服务停止、通道未启用或第三方 AV 接管；先核对通道 `IsEnabled` 与 `Get-MpComputerStatus`。
- `Get-MpThreatDetection` 报访问被拒绝或返回空 → 权限不足或近期无检测记录；空结果不等于“无恶意活动”，需与 1116/1117、AMSI、Sysmon 及 EDR 告警交叉核对。
- `Get-MpThreat` 为空 → 未缓存威胁目录或版本差异，不影响 1116/1117 判读。
- Security 1102 查询报拒绝访问 → 非管理员无法读取 Security 通道；不要改用 Defender 通道查 1102。
- 事件 XML 中 `Data/@Name` 缺失或为 `param1`/`param2` 形式 → 本地化或旧式消息模板差异，按 XML 顺序核对后再写规则，不硬编码 `Message` 文本位置。

## 对应事件与日志字段

| 通道 | 事件 ID | 主要字段（以目标机 XML 核对） | 含义 |
| --- | --- | --- | --- |
| `Microsoft-Windows-Windows Defender/Operational` | `1116` | `Threat Name`、`Path`、`Detection Source`、`Threat ID` | 检测到恶意程序 |
| `Microsoft-Windows-Windows Defender/Operational` | `1117` | `Action Name`、`Path`、`Threat Name` | 已采取处置动作 |
| `Microsoft-Windows-Windows Defender/Operational` | `5007` | `NewValue`、`OldValue`、`RegistryValue` | Defender 配置变更 |
| `Microsoft-Windows-Windows Defender/Operational` | `5001` | 配置/状态字段（写卡时按版本核对） | 实时保护等状态变更线索 |
| `Security` | `1102` | `SubjectUserName`、`SubjectDomainName` | 审计日志被清除 |

离线导出统一记 `<LOG_PATH>`，筛选条件记 `<EVENT_ID>`；不在卡片写入真实检测路径、样本名或账户。

## 规则方向与误报对照

- 规则方向：1116/1117 与进程创建（4688/Sysmon 1）、文件创建（Sysmon 11）、PowerShell 4104 按时间窗与路径关联，定位检出来源；5007 与排除项、实时保护关闭组合用于防御削弱告警；Security 1102 与 Sysmon 4/16、System 104 组合用于日志完整性告警。
- 误报对照：管理员授权隔离扫描、测试 EICAR 文件、补丁分发与杀软策略更新都会触发 1116/1117 或 5007；合法运维清日志也会产生 1102。命中后先核对测试授权窗口、策略变更单与进程谱，再区分真实检出与测试/运维噪声。

## 来源与许可

- 来源：Microsoft Learn，Defender 事件参考 <https://learn.microsoft.com/en-us/defender-endpoint/troubleshoot-microsoft-defender-antivirus>、`Get-MpThreatDetection` <https://learn.microsoft.com/en-us/powershell/module/defender/get-mpthreatdetection>、`Get-MpThreat` <https://learn.microsoft.com/en-us/powershell/module/defender/get-mpthreat>、`Get-WinEvent` <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent>；版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：授权主机只读事件核对。
- 库内对照：[Defender 与安全配置检查](../../../Windows/防守检查命令卡/Defender配置.md)、[Windows 系统与应用事件字段表](../../检测工程与证据/字段与事件/Windows系统事件.md)、[检测对照](../命令卡/免杀命令卡/检测对照.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。事件号、字段与 cmdlet 按官方文档与库内既有字段表核对，未采集真实 Defender 日志或实测告警。
