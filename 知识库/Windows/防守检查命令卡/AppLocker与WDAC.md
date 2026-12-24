# AppLocker 与 WDAC 检查（B-AUDIT-21）

检查 AppLocker 生效策略、审计/强制模式与运行事件（8002/8003/8004），核对 WDAC/代码完整性策略、事件与设备防护状态。只读检查，不修改策略、服务或部署选项。

适用系统与版本：Windows 10/11 企业版/教育版与 Windows Server 2016+（AppLocker 在域环境常用，WDAC 在 Enterprise/Server 2016+ 与 Windows 11 支持；具体 SKU 支持写卡时核对） ｜ 权限与前提：读取 AppLocker 策略、CodeIntegrity 日志、`CiTool` 与 DeviceGuard CIM 需管理员；读取 `Microsoft-Windows-AppLocker/*` 与 `Microsoft-Windows-CodeIntegrity/Operational` 需相应日志权限；AppLocker 依赖 `AppIDSvc` 服务运行；WDAC 由代码完整性机制在内核/启动期生效，修改策略需重启或策略刷新，本卡不改动 ｜ 完整命令：见下节，覆盖 `Get-AppLockerPolicy`、AppLocker 通道事件、`Win32_DeviceGuard`、`CiTool --list-policies`、CodeIntegrity 事件与注册表状态 ｜ 预期输出或字段样例：`RuleCollection`/`EnforcementMode`；8003 `WouldBeBlocked`、8004 `Blocked`、8002 `Allowed` 字段 `PolicyName`、`FilePath`、`User`、`RuleId`、`RuleName`；CodeIntegrity `3033`/`3076`/`3077`（语义写卡时核对）、`Win32_DeviceGuard` `CodeIntegrityPolicyEnforcementStatus` ｜ 失败或空结果判据：`Get-AppLockerPolicy` 报 `No policy` 或 `EnforcementMode=NotConfigured` 表示未部署；`AppIDSvc` 停止时 AppLocker 事件不产生；WDAC 未启用时 `Win32_DeviceGuard` 为空或状态 0；事件为空不等于无尝试（需核对通道与审计模式） ｜ 对应事件与日志字段：`Microsoft-Windows-AppLocker/EXE and DLL` 8002/8003/8004；`MSI and Script`、`Packaged app-Execution` 同类 ID；`Microsoft-Windows-CodeIntegrity/Operational` 3033、3076、3077、3082、3089（部分语义写卡时核对）；`Microsoft-Windows-AppLocker/EXE and DLL` 字段 `PolicyName`、`FilePath`、`User`、`RuleId`、`RuleName`、`FileHash`；注册表 `HKLM\SOFTWARE\Policies\Microsoft\Windows\SrpV2`、`HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy` ｜ 来源与许可：Microsoft Learn AppLocker 与 WDAC 官方文档、`CiTool` 文档、事件清单、MITRE ATT&CK T1218；库内自写 MIT；取得 2026-12-24；仅用于授权主机与受管终端 ｜ 证据状态：文档核对

## 适用系统与版本

- AppLocker 策略由组策略/本地策略写入 `HKLM\SOFTWARE\Policies\Microsoft\Windows\SrpV2`，运行时由 `AppIDSvc` 服务执行；默认规则与自定义规则差异化支持随 Windows 版本变化，Server Core、Windows 10/11 企业/教育版常见，家庭版通常不可用。
- AppLocker 事件通道按规则集合拆分：`Microsoft-Windows-AppLocker/EXE and DLL`、`MSI and Script`、`Packaged app-Execution`、`Packaged app-Deployment`；同一操作在审计模式与强制模式产生不同事件 ID。
- WDAC（Windows Defender Application Control，原 Device Guard 代码完整性策略）在 Windows 10/11 Enterprise、Server 2016+ 支持；Windows 11 22H2+ 与 Server 2025 引入 App Control for Business 策略格式与 `CiTool` 管理。旧版用 `Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard` 查看状态。
- AppLocker 与 WDAC 可并存：WDAC 级别更靠近内核/启动，AppLocker 以用户态文件路径/发布者/哈希规则为主；两者配置、事件与控制台均不同，排查时分别核对。

## 权限与前提

- 运行 `Get-AppLockerPolicy -Effective -Xml`、`Get-AppLockerPolicy -Local`、`CiTool --list-policies` 及读取事件日志需管理员 PowerShell/终端。
- `AppIDSvc` 未运行或被禁用时，AppLocker 规则不生效或事件缺失；先查 `Get-Service AppIDSvc`，但本卡不执行 `Start-Service`。
- WDAC 策略处于 Audit 模式时只记录「本应阻止」事件；Enforced 模式才真正阻止并在事件中表现差异。修改模式需在隔离环境验证，不在本卡执行。
- 读取 `Microsoft-Windows-CodeIntegrity/Operational` 若通道被禁用，需先由运维启用日志通道（属变更，本卡只报告缺失）。
- 占位符：`<APP_PATH>`、`<PUBLISHER>`、`<POLICY_ID>`、`<USER>`、`<HOSTNAME>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`。

## 完整命令

```powershell
# 1) AppLocker 服务、策略与生效结果（只读）
Get-Service AppIDSvc | Select-Object Name, Status, StartType
Get-AppLockerPolicy -Effective -Xml | Out-File -Encoding UTF8 '<OUT_XML>'
Get-AppLockerPolicy -Local -Xml | Out-File -Encoding UTF8 '<OUT_LOCAL_XML>'
Get-AppLockerPolicy -Effective |
  Select-Object RuleCollections | Format-List
# 逐集合查看规则数与强制模式（EnforcementMode: NotConfigured/AuditOnly/Enabled）
$p = Get-AppLockerPolicy -Effective
$p.RuleCollections | ForEach-Object {
  [pscustomobject]@{
    Type = $_.GetType().Name
    EnforcementMode = $_.EnforcementMode
    RuleCount = $_.Rules.Count
  }
} | Format-Table -AutoSize

# 2) 注册表侧策略存在性（只读）
Test-Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\SrpV2'
Get-ChildItem 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\SrpV2' -ErrorAction SilentlyContinue |
  Select-Object PSChildName

# 3) AppLocker 运行事件：8002 允许 / 8003 审计模式本应阻止 / 8004 强制阻止
$start = '<START_TIME>'; $end = '<END_TIME>'
$logs = @(
  'Microsoft-Windows-AppLocker/EXE and DLL',
  'Microsoft-Windows-AppLocker/MSI and Script',
  'Microsoft-Windows-AppLocker/Packaged app-Execution',
  'Microsoft-Windows-AppLocker/Packaged app-Deployment'
)
foreach ($log in $logs) {
  Write-Output "== $log =="
  Get-WinEvent -FilterHashtable @{LogName=$log; Id=8002,8003,8004; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
    ForEach-Object {
      $x = [xml]$_.ToXml(); $d = @{}
      foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
      [pscustomobject]@{
        Time=$_.TimeCreated; Id=$_.Id; Policy=$d['PolicyName']; RuleId=$d['RuleId']
        RuleName=$d['RuleName']; File=$d['FilePath']; User=$d['User']; FileHash=$d['FileHash']
      }
    } | Select-Object -First 200 | Format-Table -Wrap
}

# 4) 汇总 8003/8004 的高频文件与用户，便于与软件清单比对
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-AppLocker/EXE and DLL'; Id=8003,8004; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Group-Object { $_.Properties[2].Value } | Sort-Object Count -Descending | Select-Object -First 15 Count, Name

# 5) WDAC / 代码完整性运行状态（只读）
Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard -ErrorAction SilentlyContinue |
  Select-Object CodeIntegrityPolicyEnforcementStatus, UsermodeCodeIntegrityPolicyEnforcementStatus,
    SecurityServicesRunning, VirtualizationBasedSecurityStatus, AvailableSecurityProperties
if (Get-Command CiTool.exe -ErrorAction SilentlyContinue) {
  CiTool.exe --list-policies --json
}
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -ErrorAction SilentlyContinue |
  Select-Object VerifiedAndReputablePolicyState, Scenario
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' -ErrorAction SilentlyContinue |
  Select-Object Enabled, WasEnabled

# 6) CodeIntegrity 事件（审计/阻止/签名信息；具体 ID 语义写卡时按版本核对）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-CodeIntegrity/Operational'; Id=3033,3076,3077,3082,3089; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    [pscustomobject]@{ Time=$_.TimeCreated; Id=$_.Id; FileName=$d['FileName']; ProcessName=$d['ProcessName']; PolicyId=$d['PolicyID']; Message=$_.Message }
  } | Select-Object -First 100 | Format-Table -Wrap
Get-WinEvent -ListLog 'Microsoft-Windows-CodeIntegrity/Operational' | Select-Object LogName, IsEnabled, RecordCount
```

参数就地说明：`Get-AppLockerPolicy -Effective` 合并本地与组策略并输出策略对象，`-Xml` 导出便于离线比对；`EnforcementMode` 为 `Enabled`/`AuditOnly`/`NotConfigured`；`FilterHashtable` 的 `Id=8002,8003,8004` 过滤 AppLocker 运行事件，`8002` 为允许（强制模式），`8003` 为审计模式下「本应阻止」，`8004` 为强制阻止；`CiTool --list-policies --json` 为 Windows 11/Server 2025 提供的只读策略导出方式（旧版以 `Win32_DeviceGuard` 为准）；`Get-CimInstance Win32_DeviceGuard` 的 `CodeIntegrityPolicyEnforcementStatus`（内核）与 `UsermodeCodeIntegrityPolicyEnforcementStatus`（用户态）取值为 0=Off、1=Audit、2=Enforced（发布版以此口径核对）。

## 预期输出或字段样例

合成样例（策略与状态）：

```text
Name      Status StartType
AppIDSvc  Running Automatic

Type                                    EnforcementMode RuleCount
ExeRuleCollection                       Enabled         12
DllRuleCollection                       AuditOnly       4
ScriptRuleCollection                    Enabled         3
MsiRuleCollection                       NotConfigured   0

CodeIntegrityPolicyEnforcementStatus         : 2
UsermodeCodeIntegrityPolicyEnforcementStatus : 2
VirtualizationBasedSecurityStatus            : 2
```

合成样例（AppLocker 事件）：

```text
Time                 Id   Policy     RuleId     RuleName           File                                      User
2026-12-24T08:00:00Z 8004 <POLICY_ID> <RULE_ID>  Block-Unsigned     C:\Users\<USER>\AppData\<DIR>\<BIN>.exe   <DOMAIN>\<USER>
2026-12-24T08:01:00Z 8003 <POLICY_ID> <RULE_ID>  Allow-Windows      C:\Windows\Temp\<DIR>\<BIN>.exe           <DOMAIN>\<USER>
```

合成样例（CodeIntegrity，字段以事件模板为准）：

```text
Time=2026-12-24T08:02:00Z Id=3033 FileName=<BIN>.sys ProcessName=<PROCESS> PolicyID=<POLICY_ID>
Time=2026-12-24T08:03:00Z Id=3076 FileName=<BIN>.exe (audit would-block; 写卡时核对 3076/3077 语义)
```

判读要点：`8003` 大量出现而 `8004` 很少通常说明处于仅审计模式——规则只记录不阻断，应核对 `EnforcementMode` 与业务是否知情；`8004` 集中在用户目录、临时目录或脚本解释器路径说明策略在阻断未授权程序；`8002` 仅在强制模式产生，审计模式通常不记录允许，不能把缺少 `8002` 当作未执行；WDAC 状态为 1（Audit）时同理只记录不阻止。

## 失败或空结果判据

- `Get-AppLockerPolicy` 报 `No policy was found`/返回空规则：本机或域未部署 AppLocker 策略；检查 `HKLM\SOFTWARE\Policies\Microsoft\Windows\SrpV2` 是否存在，不要将空策略解释为「所有程序受控」。
- `AppIDSvc` 状态为 `Stopped`/`Disabled`：AppLocker 不生效；事件为空属预期，需先恢复服务并核对策略（恢复属运维变更，另行授权）。
- AppLocker 事件通道报 `The specified channel could not be found`/`No events were found`：通道未启用或时间窗内无事件；用 `Get-WinEvent -ListLog 'Microsoft-Windows-AppLocker/*'` 核对 `IsEnabled`。
- `CiTool.exe` 不存在：系统版本早于引入该工具（或 SKU 不支持），改用 `Win32_DeviceGuard` 与 `Get-CimInstance -ClassName Win32_DeviceGuard` 及事件日志；`CiTool` 某些子命令需管理员。
- WDAC 相关 CIM 命名空间不存在，或 `CodeIntegrity/Operational` 通道被禁用：记录为「遥测不可用」，结合系统版本与 SKU 核对，不能按无冲突处理。
- 事件字段缺失：不同版本 AppLocker 事件 XML 的 `EventData` 键名可能变化，遇到字段为空先输出 `Message`/原始 XML 核对，再调整索引取值（本卡 `Properties[2]` 仅作示例，按本机事件结构校准）。

## 对应事件与日志字段

- AppLocker：`Microsoft-Windows-AppLocker/EXE and DLL`、`MSI and Script`、`Packaged app-Execution`、`Packaged app-Deployment`；8002（允许运行，强制模式）、8003（审计模式下本应阻止）、8004（强制模式已阻止）；字段 `PolicyName`、`RuleId`、`RuleName`、`FilePath`、`User`、`FileHash`（哈希规则/审计时可见）。
- WDAC/代码完整性：`Microsoft-Windows-CodeIntegrity/Operational`；常见 ID 包括 `3033`（映像不满足策略被阻止）、`3076`/`3077`（审计模式相关，具体语义按版本/事件模板核对）、`3082`（策略刷新/更新类，核对）、`3089`（签名信息）；字段 `FileName`、`ProcessName`、`PolicyID`、`RequestedPolicy`、`SHA256FlatHash` 等随 ID 变化。
- 状态与配置：`Win32_DeviceGuard`（`CodeIntegrityPolicyEnforcementStatus`、`UsermodeCodeIntegrityPolicyEnforcementStatus`、`VirtualizationBasedSecurityStatus`、`SecurityServicesRunning`）；注册表 `HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy`、`...\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity`；AppLocker 策略注册表 `HKLM\SOFTWARE\Policies\Microsoft\Windows\SrpV2`。
- 日志占位符 `<LOG_PATH>`、`<EVENT_ID>`；集中采集建议同时收集 AppLocker 与 CodeIntegrity 通道、WEF 订阅或 SIEM 转发，原始日志留 `<LOG_PATH>`。

## 检测规则方向与误报基线

- 规则方向：对 `8004`/`3033` 按 `FilePath` 目录与 `User` 聚合，关注用户可写路径（`AppData`、`Temp`、`ProgramData`、`Users\Public`）中的脚本/可执行文件与非常见发布者的 MSI/打包应用；对 `8003`（审计模式）按进程与用户统计，作为切换强制模式前的风险评估；`CodeIntegrity` `3033`/`3076`/`3077` 出现新文件名或来自临时目录时与文件创建/下载事件关联。
- 配置基线：生产终端应核对 `EnforcementMode` 是否与预期一致（只有 AuditOnly 而未计划切换时需说明原因）；AppLocker 默认允许规则（如 `%ProgramFiles%`、`%Windir%`）与被排除路径需按资产清单检查；WDAC 策略列表、`CiTool --list-policies` 中未知/重复策略 ID 需复核来源；`DeviceGuard` 相关注册表项被修改（`Enabled`、`VerifiedAndReputablePolicyState`）应产生变更告警。
- 误报基线：软件安装、更新、开发工具链、业务自定义脚本与打包应用（如 MSIX/Store 应用）会频繁触发 8003/8004 与 CodeIntegrity 事件；`AppData` 下合法更新器（Chrome、Teams、开发包管理器）需纳入白名单或例外规则说明；测试/灰度机器处于 Audit 模式属正常配置。建议按主机、用户、策略名与文件发布者做基线，而不是按事件总数告警。

## 来源与许可

- 来源：Microsoft Learn AppLocker 文档 <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/applocker/applocker-overview>；AppLocker 策略与事件 <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/applocker/applocker-policydesign>；WDAC/App Control for Business <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/overview>；`CiTool` 参考 <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/operations/citool-commands>；`Win32_DeviceGuard` <https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-deviceguard>；事件 ID 参考事件清单与 `Get-WinEvent` 通道文档；MITRE ATT&CK T1218（System Binary Proxy Execution）。版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：仅用于授权主机、域与受管终端的只读策略与事件检查。
- 项目补写部分（命令组合、判据、检测方向与基线）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、事件 ID 与字段按官方文档与事件清单整理，未在真实终端或靶场运行；上线前按目标 Windows 版本与本机事件 XML 核对 `EventData` 键名及 3076/3077 语义）。
