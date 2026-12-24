# AMSI 事件与触发条件（B-EVA-04）

核对 AMSI 日志通道 1100/1101/1102 的版本条件、被扫描内容类型，以及 `AmsiScanBuffer` 内存补丁在遥测上产生的可观测差异。仅做只读配置与日志核对，不提供或执行绕过代码。

适用系统与版本：Windows 10/11、Windows Server 2016+（AMSI 引入版本）；PowerShell 5.1/7.x、Windows Script Host、Office VBA 等宿主 ｜ 权限与前提：管理员只读会话；`Microsoft-Windows-AMSI/Operational` 通道是否存在随 Windows 构建变化，PowerShell Analytic 通道需显式开启 ｜ 完整命令：`Get-WinEvent -ListProvider`、`Get-WinEvent -FilterHashtable`、`Get-ItemProperty`、`Get-ChildItem` ｜ 预期输出或字段样例：AMSI 1100/1101/1102（写卡时核对）、PowerShell Analytic `Amsi_Init` 的 `state`/`context`、4104 `ScriptBlockText`、Sysmon 7 `ImageLoaded` ｜ 失败或空结果判据：旧版构建无 AMSI Operational 通道；Analytic 默认不落盘；同进程补丁不产生 Sysmon 10；Security 1102 属日志清除而非 AMSI ｜ 对应事件与日志字段：AMSI Operational 1100/1101/1102（写卡时核对）、PowerShell Analytic `Amsi_Init`、Defender Operational 1116/1117、Sysmon 7/10/25，`<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn 与库内 AMSI 源码注释（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- AMSI 自 Windows 10 / Server 2016 引入，供脚本宿主在执行前提交明文内容扫描；编码脚本先被解码再提交，编码本身不等于绕过 AMSI。
- `Microsoft-Windows-AMSI/Operational` 通道仅在支持并注册该提供程序的构建中存在；1100/1101/1102 的编号与字段随 Windows 构建变化，**写卡时按本机 `Get-WinEvent -ListProvider`/`ToXml()` 核对事件号与语义**，不硬编码单一字段名。
- 占位符：`<LOG_CHANNEL>`、`<LOG_PATH>`、`<EVENT_ID>`、`<MAX_EVENTS>`、`<OUT>`、`<PROVIDER_GUID>`。

## 权限与前提

- 建议管理员只读会话；PowerShell Analytic 通道默认不落盘，需授权窗口开启采集后才会有 `Amsi_Init` 状态事件。
- 触发扫描的内容类型由宿主决定：PowerShell 脚本块（含 `-EncodedCommand` 解码后的文本）、Windows Script Host（WSF/VBS/JS）、Office VBA 宏、部分 .NET 程序集加载路径；PowerShell 7.3 起扩展发送给 AMSI 的数据以包含 .NET 方法调用；非 Windows 的 `pwsh` 不走 AMSI。
- 卡内只读取注册表与事件日志；不运行 `AmsiScanBuffer` 补丁、不修改 `FeatureBits`、不注册测试提供程序。

## 完整命令

```powershell
# 1) 核对 AMSI 提供程序通道是否存在及事件定义，避免对不存在的通道下结论。
Get-WinEvent -ListProvider 'Microsoft-Windows-AMSI' -ErrorAction SilentlyContinue |
    Select-Object Name, LogLinks, Events | Format-List
Get-WinEvent -ListLog '*AMSI*', '*PowerShell*' -ErrorAction SilentlyContinue |
    Select-Object LogName, IsEnabled, RecordCount

# 2) 读取已注册的 AMSI 提供程序 CLSID 与 FeatureBits（只读，不含写入）。
Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\AMSI\Providers' -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty PSChildName
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\AMSI\FeatureBits' -ErrorAction SilentlyContinue

# 3) 查询 AMSI Operational 通道 1100/1101/1102 并导出 XML 字段；事件号与语义按本机核对。
$amsiLog = 'Microsoft-Windows-AMSI/Operational'
Get-WinEvent -FilterHashtable @{ LogName = $amsiLog; Id = 1100, 1101, 1102 } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    ForEach-Object {
        $ev = [xml]$_.ToXml()
        $data = @{}
        foreach ($d in $ev.Event.EventData.Data) { $data[$d.Name] = $d.'#text' }
        [pscustomobject]@{ TimeCreated = $_.TimeCreated; EventId = $_.Id; Fields = ($data | ConvertTo-Json -Compress) }
    } | Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'amsi_events.csv')

# 4) 对照 4104 脚本块日志与 Sysmon 7/10/25：用于识别“脚本执行但扫描缺失/失败”。
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-PowerShell/Operational'; Id = 4104 } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, Message
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Sysmon/Operational'; Id = 7, 10, 25 } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match '(?i)amsi\.dll|MpOav\.dll|ntdll\.dll' } |
    Select-Object TimeCreated, Id, Message
```

参数就地说明：`-ListProvider` 查看提供程序注册的日志链接与事件模板；`-ListLog` 的 `IsEnabled`/`RecordCount` 判定通道可用性；`ToXml()` 提取 `EventData` 实际键名，避免按本地化 `Message` 字段硬编码；`-FilterHashtable` 的 `Id` 数组一次过滤多个事件号。

## 预期输出或字段样例

合成样例（事件号与字段名写卡时按本机 manifest 核对，值为占位符）：

```text
Name                     LogLinks
Microsoft-Windows-AMSI   Microsoft-Windows-AMSI/Operational
```

```text
TimeCreated          EventId  Fields
2026-12-24T10:00:00Z <EVENT_ID>  {"Session":"<SESSION_ID>","Content":"<SCAN_CONTENT_HINT>"}
```

```text
通道                                    事件/字段                                   对照含义
Microsoft-Windows-PowerShell/Analytic   Amsi_Init: state=init-False / AmsiScanBuffer-<hr>  扫描初始化与调用结果
Microsoft-Windows-PowerShell/Operational 4104: ScriptBlockText / ScriptBlockId            被扫描脚本文本同源
Microsoft-Windows-Sysmon/Operational    7: ImageLoaded=\System32\amsi.dll                 AMSI 与提供程序加载
```

判读要点：PowerShell Analytic `Amsi_Init` 的 `state` 形如 `init-False`（初始化成功）、`init-True`/`ScanContent-InitFail`（初始化失败短路）、`DllNotFoundException`（DLL 缺失）、`AmsiScanBuffer-<hr>`（`AmsiScanBuffer` 返回失败 HRESULT，例如十进制 `-2147024809` 对应 `0x80070057`）；`context` 形如 `<amsiContext>-<amsiSession>`。同一进程在 `init-False` 后连续出现 `AmsiScanBuffer-<非零>`，是内存补丁的直接遥测线索。

## 失败或空结果判据

- `Get-WinEvent -ListProvider 'Microsoft-Windows-AMSI'` 返回空 → 该构建未注册 AMSI 日志提供程序，1100/1101/1102 不适用；改用 PowerShell Analytic `Amsi_Init`、4104、Defender 1116/1117 与 Sysmon 7/25 补盲。
- 1100/1101/1102 通道 `IsEnabled=True` 但长时无记录 → AMSI Operational 默认在多数构建不记录每次成功扫描；空结果不等于无扫描或已绕过，需与 4104/Analytic 状态做时间窗对照。
- 只有 `init-True` 或 `DllNotFoundException` 而无 `AmsiScanBuffer-*` → 疑似初始化失败或 `amsi.dll` 加载问题（也可能为非 Windows 宿主），与函数入口补丁形态不同。
- 同进程 `AmsiScanBuffer` 补丁不产生 Sysmon 10（`ProcessAccess`），因为 `VirtualProtect`/写字节发生在自身地址空间；「没有 Sysmon 10」不能判为无补丁。
- Security 通道的 `1102` 是审计日志被清除，与 AMSI Operational 1102 同号不同源，关联时必须带 `LogName`。
- `FeatureBits` 值 `0x1` 与值缺失在 Windows 10 1903+ 上的签名检查语义不同；按目标版本文档与注册表原值核对，不凭单一值下结论。

## 对应事件与日志字段

| 来源通道 | 事件/标识 | 关键字段（写卡时按 XML 核对） | 说明 |
| --- | --- | --- | --- |
| `Microsoft-Windows-AMSI/Operational` | `1100`/`1101`/`1102`（写卡时核对） | `Session`/`SessionId` 与扫描内容相关字段 | 提供程序活动与内容检测，构建差异大 |
| `Microsoft-Windows-PowerShell/Analytic` | `Amsi_Init`（`PSTask.Amsi`） | `state`、`context` | AMSI 初始化与 `AmsiScanBuffer` 返回状态 |
| `Microsoft-Windows-PowerShell/Operational` | `4104` | `ScriptBlockId`、`ScriptBlockText`、`Path` | 与 AMSI 被扫文本同源，用作对照 |
| `Microsoft-Windows-Sysmon/Operational` | `7`/`10`/`25` | `ImageLoaded`、`GrantedAccess`、`TargetImage` | 模块加载、跨进程访问、进程篡改 |
| `Microsoft-Windows-Windows Defender/Operational` | `1116`/`1117` | `Threat Name`、`Detection Source`、`Action Name` | 扫描结果层面的检出与处置 |

离线导出路径记 `<LOG_PATH>`，筛选事件号记 `<EVENT_ID>`；不写入真实脚本文本、提供程序路径细节或样本名。

## 规则方向与误报对照

- 规则方向：以“4104 有脚本块执行、AMSI 状态事件出现 `AmsiScanBuffer-<非零>` 或 `ScanContent-InitFail`、Defender 1116 缺失”组合判扫描降级；Sysmon 7 中 `amsi.dll` 从非 `System32` 路径加载、注册表 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 或 `FeatureBits` 变更作为提供程序篡改线索；内存侧按导出表定位 `AmsiScanBuffer` 入口后与磁盘 `amsi.dll` 比对，不固定 RVA。
- 误报对照：安全产品自身会合法挂钩或注册 AMSI 提供程序；`init-True` 可能由策略或 `amsi.dll` 加载故障造成而非规避；`AmsiScanBuffer` 返回 `E_INVALIDARG` 的字节特征只在该函数入口才有意义，全文件搜索会误报其他返回同值的函数；HVCI 仅保护内核代码页，不能作为用户态 AMSI 补丁的缓解依据。

## 来源与许可

- 来源：Microsoft Learn AMSI 门户 <https://learn.microsoft.com/en-us/windows/win32/amsi/antimalware-scan-interface-portal>、How AMSI helps you defend against malware <https://learn.microsoft.com/en-us/windows/win32/amsi/how-amsi-helps>；库内 [AMSI 架构与绕过：检测映射](../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与 [终端检测机制官方文档](../../终端检测机制官方文档/README.md)（MicrosoftDocs/win32 固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0）；版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档 CC BY 4.0（以页面标注为准），项目补写部分 MIT；适用条件：授权主机只读核对，不执行绕过实现。
- 库内对照：[PowerShell 遥测观测](PowerShell遥测.md)、[Windows 系统与应用事件字段表](../../检测工程与证据/字段与事件/Windows系统事件.md)、[遥测覆盖与盲区：检测映射](../../检测工程与证据/遥测覆盖与盲区/检测映射.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。AMSI 触发条件、状态事件与观测点按 Microsoft 官方文档与库内源码注释核对，1100/1101/1102 事件语义标注「写卡时核对」，未在本机启用 Analytic 通道或采集真实 AMSI 日志。
