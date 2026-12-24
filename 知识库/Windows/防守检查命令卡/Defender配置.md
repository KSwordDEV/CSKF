# Defender 与安全配置检查（B-CHK-06）

检查 Microsoft Defender 防病毒的实时保护、排除项、ASR 规则、受控文件夹访问与篡改保护状态，识别防御被关闭或排除项被滥用的情况。只读检查，不修改策略。

适用系统与版本：Windows 10/11、Windows Server 2016+（Defender 模块可用版本） ｜ 权限与前提：读取 `Get-MpComputerStatus`/`Get-MpPreference` 建议管理员；篡改保护开启时无法通过注册表或 cmdlet 改配置 ｜ 完整命令：`Get-MpComputerStatus`、`Get-MpPreference`、`Get-MpThreatDetection`、`reg query` Features ｜ 预期输出或字段样例：`RealTimeProtectionEnabled/IsTamperProtected`、`ExclusionPath/ASR_Ids/ASR_Actions` ｜ 失败或空结果判据：第三方杀软接管时 Defender 实时保护可能显示 False，需核对安全中心注册状态 ｜ 对应事件与日志字段：Microsoft-Windows-Windows Defender/Operational 1116、1117、5001（写卡时核对） ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows 10/11 与 Windows Server 2016+ 自带 Microsoft Defender 防病毒；`Get-MpComputerStatus`/`Get-MpPreference`/`Get-MpThreatDetection` 属于 `Defender` 模块，需 PowerShell 5.1+。
- 服务器版若未安装 Defender 防病毒功能，cmdlet 可能不存在或不返回状态，需先按角色核对。

## 权限与前提

- 只读查询建议管理员 PowerShell；非管理员读取首选项可能返回部分空值或拒绝。
- 不执行 `Set-MpPreference`、`Add-MpPreference` 或注册表写入；篡改保护（Tamper Protection）开启时阻止外部修改，本卡只读取。
- 占位符：`<OUT>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```powershell
# 1) 运行状态与保护开关：实时保护、行为监控、定义版本与篡改保护。
Get-MpComputerStatus | Select-Object AntivirusEnabled, RealTimeProtectionEnabled,
    IoavProtectionEnabled, BehaviorMonitorEnabled, IsTamperProtected,
    DefinitionVersion, EngineVersion, QuickScanAge, FullScanAge |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'defender_status.csv')

# 2) 排除项、ASR 规则与受控文件夹访问配置。
$p = Get-MpPreference
$p | Select-Object ExclusionPath, ExclusionProcess, ExclusionExtension, ExclusionIpAddress,
    EnableControlledFolderAccess, ControlledFolderAccessProtectedFolders,
    ControlledFolderAccessAllowedApplications, DisableRealtimeMonitoring

# 3) ASR 规则 ID 与动作逐条配对输出；Action 常见值 0=Disabled、1=Block、2=Audit、6=Warn。
0..([Math]::Max(0, $p.AttackSurfaceReductionRules_Ids.Count - 1)) | ForEach-Object {
    [pscustomobject]@{
        RuleId = $p.AttackSurfaceReductionRules_Ids[$_]
        Action = $p.AttackSurfaceReductionRules_Actions[$_]
    }
}

# 4) 篡改保护的注册表底层值与最近威胁检测记录。
reg query "HKLM\SOFTWARE\Microsoft\Windows Defender\Features" /v TamperProtection
Get-MpThreatDetection | Sort-Object InitialDetectionTime -Descending |
    Select-Object -First 20 InitialDetectionTime, ThreatID, ActionSuccess, Resources | Format-List
```

参数就地说明：`RealTimeProtectionEnabled` 为 `False` 表示实时保护关闭；`IsTamperProtected` 为 `True` 表示篡改保护已开启；`ExclusionPath`/`ExclusionProcess` 直接列出被排除的路径与进程；`ASR` 的 `RuleId` 与 `Action` 为两个平行数组，按下标配对；`Get-MpThreatDetection` 默认只保留近期检测记录，数值随版本变化。

## 预期输出或字段样例

合成样例：

```text
AntivirusEnabled  RealTimeProtectionEnabled  IsTamperProtected  DefinitionVersion
True              True                       True               1.0.0.0
```

```text
ExclusionPath               ExclusionProcess       EnableControlledFolderAccess
C:\Program Files\<VENDOR>\  <APP>.exe              True
```

```text
RuleId                                 Action
756df634-6f5a-415a-9939-b8c0dc5d7480  1
```

判读要点：`RealTimeProtectionEnabled=False` 或 `DisableRealtimeMonitoring=True` 需核对是否为授权变更；排除项指向用户可写目录、脚本解释器或 `C:\Windows\Temp`、ASR 规则动作为 `0`（禁用）均需复核；`IsTamperProtected=False` 时需查变更事件与本地策略来源。

## 失败或空结果判据

- `Get-MpComputerStatus : The term ... is not recognized` → 未安装 Defender 模块或运行于不支持的 Windows Server 角色；先核对 `Get-WindowsFeature Windows-Defender` 或组件安装状态。
- `Get-MpPreference` 的 `AttackSurfaceReductionRules_Ids` 为空数组 → 未配置任何 ASR 规则，不等于已启用默认策略；转查 GPO/MDM 下发基线。
- `ExclusionPath` 为空 → 无自定义排除项，属正常空结果；仍需对照策略管理端确认无集中下发排除。
- `Get-MpThreatDetection` 报无记录或访问被拒绝 → 可能无历史检测或未以管理员运行；`Get-MpThreatDetection` 为空不表示无威胁，应结合 `Microsoft-Windows-Windows Defender/Operational` 日志。
- 注册表 `TamperProtection` 值为 `0`/`1`/`5` 等随版本与管理来源而异，仅作辅助核对，以 `Get-MpComputerStatus.IsTamperProtected` 为准（写卡时按版本核对）。
- 第三方 EDR/杀软注册为防病毒提供者时，Defender 可能被动降级，仅看 Defender 状态不足以判断端点防护是否生效。

## 对应事件与日志字段

- `Microsoft-Windows-Windows Defender/Operational`：`1116`（检测到恶意程序，字段含 `Threat Name`、`Path`、`Detection Source`）、`1117`（已采取措施，字段含 `Action Name`）；实时保护状态变更类事件（如 `5001` 实时保护关闭，写卡时按系统版本核对事件号与语义）。
- `Microsoft-Windows-Windows Defender/Operational` 中 ASR 与受控文件夹访问拦截事件编号随版本变化，写卡时按本机 `<LOG_PATH>` 中 `<EVENT_ID>` 与 `RuleId`/`Path` 核对，不凭编号直接下结论。
- 原始导出与集中日志路径统一记 `<LOG_PATH>`，筛选事件号记 `<EVENT_ID>`；不在卡片写入真实检测路径或样本名。

## 来源与许可

- 来源：Microsoft Learn，`Get-MpComputerStatus` <https://learn.microsoft.com/en-us/powershell/module/defender/get-mpcomputerstatus>、`Get-MpPreference` <https://learn.microsoft.com/en-us/powershell/module/defender/get-mppreference>、`Get-MpThreatDetection` <https://learn.microsoft.com/en-us/powershell/module/defender/get-mpthreatdetection>、攻击面缩减规则参考 <https://learn.microsoft.com/en-us/defender-endpoint/attack-surface-reduction-rules-reference>。版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：授权主机只读排查。
- 项目补写部分：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[审计与日志](审计与日志.md)、[注册表位置](注册表位置.md)。

## 证据状态

证据状态：文档核对。cmdlet 字段、注册表路径与事件号按官方文档核对，未读取真实端点策略或告警。
