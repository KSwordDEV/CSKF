# Windows 提权与远程执行检测验证

面向 UAC 绕过、服务 ACL/配置篡改后的服务执行、DCOM 与 WMI 远程执行三类行为的只读日志观测与字段核对；令牌操纵与横向登录见 B-POST-06、B-POST-12。

适用系统与版本：Windows 10 1809+ / Windows 11 / Windows Server 2016+（成员机与域控）；PowerShell 5.1/7；Sysmon 12/13 可选增强 ｜ 权限与前提：读取 Security/System/Operational 日志与 `sc sdshow` 建议管理员；4688 命令行需启用「审核进程创建」并打开命令行审计；4657/4663 依赖注册表 SACL 与「审核注册表」；Sysmon 需部署 1/12/13 配置；本卡只读，不修改注册表、服务 ACL、审计策略或执行提权动作 ｜ 完整命令：见下节，覆盖 UAC 策略与 HKCU 劫持键核对、Sysmon 13 注册表写入过滤、服务 SDDL/7045/7040/4697 关联、DCOM/WMI 远程执行登录与进程线索 ｜ 预期输出或字段样例：`EnableLUA`、`ConsentPromptBehaviorAdmin`；Sysmon 13 `TargetObject`/`Details`；7045 `ServiceName`/`ImagePath`/`StartType`/`AccountName`；4624 `LogonType=3`；4688 `ParentProcessName=WmiPrvSE.exe`；5140 `ShareName=\\*\IPC$` ｜ 失败或空结果判据：审核子类别或 SACL 未开启时 4657/4663/4688 细节为空；非管理员读 Security 被拒（`Attempted to perform an unauthorized operation`）；Sysmon 未部署时无 12/13；UAC 被关闭时 `EnableLUA=0` 本身即高风险；空结果不能证明未发生 ｜ 对应事件与日志字段：Security 4688、4624、4672、4648、4657、4663、4697、5140、5145；System 7045、7040、10009；Sysmon 1、12、13；WMI-Activity/Operational 5857/5860/5861（语义写卡时核对）；字段 `SubjectUserName`、`TargetObject`、`ImagePath`、`ServiceName`、`LogonType`、`IpAddress`、`ParentProcessName` ｜ 来源与许可：Microsoft Learn 事件与审计策略文档、Sysmon 官方文档、MITRE ATT&CK T1548.002、T1543.003、T1047、T1021.003；库内自写 MIT；取得 2026-12-24；仅用于授权主机与域环境 ｜ 证据状态：文档核对

## 适用系统与版本

- UAC 策略键位于 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System`，值 `EnableLUA`、`ConsentPromptBehaviorAdmin`、`PromptOnSecureDesktop`、`FilterAdministratorToken`、`EnableVirtualization` 在 Windows 10/11 与 Server 2016+ 语义一致；`ConsentPromptBehaviorAdmin=0` 表示管理员提权不提示，`EnableLUA=0` 表示 UAC 整体关闭，均有独立风险含义。
- 常见 UAC 绕过依赖 HKCU 可写位置劫持高完整性进程（`fodhelper.exe`、`computerdefaults.exe`、`sdclt.exe`、`eventvwr.exe`、`silentcleanup` 等）读取的注册表键或环境变量；不同 Windows 构建被利用的键略有差异，需结合 Sysmon 13 与本机键值核对。
- 服务安装/变更事件 `7045`/`7040` 在所有受支持版本可用；`4697` 需在「审核安全系统扩展」或相应策略下启用成功审计；`4697` 与 `7045` 可能同时出现，字段互补。
- DCOM/WMI 远程执行依赖 RPC/动态端口与 `WmiPrvSE.exe`/`Dllhost.exe` 宿主进程；WinRM 路径则是 `wsmprovhost.exe`（本卡以 DCOM/WMI 为主，WinRM 对照参考）。WMI-Activity 事件 ID 随版本与操作类型变化，以事件模板为准。
- Sysmon 12（注册表对象创建/删除）与 13（注册表值设置）需在 Sysmon 配置中显式包含目标键（默认配置通常覆盖常见路径，自定义精简配置可能只记录指定键）。

## 权限与前提

- 读取 `Security` 日志需管理员或具备日志读取委派；`Get-WinEvent` 查询 `System`、`Microsoft-Windows-Sysmon/Operational`、`Microsoft-Windows-WMI-Activity/Operational` 通常也建议管理员上下文。
- `4688` 默认不含命令行与父进程完整路径；需组策略「审核进程创建」设为成功，并启用「在进程创建事件中包含命令行」；否则只能依赖 Sysmon 1。
- `4657`（注册表值已修改）需要目标键的 SACL 且启用「审核注册表」；`4663` 需对象访问 SACL。未预先部署时不能用空结果推断无 UAC 绕过。
- 本卡只读：不执行 `reg add/delete`、不调用 `sc sdset`、不改 `auditpol`、不注册 WMI 消费者、不发起远程 DCOM/WMI 调用；演练与样本动作仅在授权隔离靶场按范围执行，原始输出留 `work/`。
- 占位符：`<SVC>`、`<TARGET_IP>`、`<SOURCE_IP>`、`<USER>`、`<DOMAIN>`、`<HOSTNAME>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`。

## 完整命令

```powershell
# 1) 审计前提与日志容量（只读）：确认进程创建/注册表/登录/对象访问审核状态
auditpol /get /category:"Detailed Tracking","Object Access","Logon/Logoff","Policy Change"
auditpol /get /subcategory:"Audit Process Creation","Audit Registry","Audit Logon","Audit Special Logon","Audit Other Object Access Events"
wevtutil gl Security | Select-String -Pattern 'maxSize|retention|numberOfLogFiles'
Get-Service Sysmon,Sysmon64 -ErrorAction SilentlyContinue | Select-Object Name,Status,StartType

# 2) UAC 策略与完整性相关键：ConsentPromptBehaviorAdmin=0 或 EnableLUA=0 需立即复核
$ps = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
Get-ItemProperty -Path $ps | Select-Object EnableLUA, ConsentPromptBehaviorAdmin, PromptOnSecureDesktop, FilterAdministratorToken, EnableVirtualization
reg.exe query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v EnableLUA

# 3) HKCU 常见 UAC 绕过劫持位置（只读枚举；有值即为候选，不直接判定恶意）
$paths = @(
  'HKCU:\Software\Classes\ms-settings\Shell\Open\command',
  'HKCU:\Software\Classes\mscfile\shell\open\command',
  'HKCU:\Software\Classes\exefile\shell\open\command',
  'HKCU:\Software\Classes\App Paths',
  'HKCU:\Environment'
)
foreach ($p in $paths) {
  if (Test-Path $p) { Write-Output "== $p"; Get-ItemProperty -Path $p -ErrorAction SilentlyContinue }
}
Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts' -ErrorAction SilentlyContinue |
  Select-Object PSChildName

# 4) Sysmon 13（注册表值设置）关联可疑 UAC 键与策略/服务键（按需调整 TargetObject 过滤）
$start = '<START_TIME>'; $end = '<END_TIME>'
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=12,13; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    [pscustomobject]@{
      Time=$_.TimeCreated; Id=$_.Id; User=$d['User']; Process=$d['Image']
      TargetObject=$d['TargetObject']; Details=$d['Details']
    }
  } | Where-Object {
    $_.TargetObject -match 'ms-settings\\Shell\\Open\\command|mscfile\\shell\\open\\command|exefile\\shell\\open\\command|App Paths\\|\\Environment$|Policies\\System|CurrentControlSet\\Services\\'
  } | Select-Object Time,Id,User,Process,TargetObject,Details | Format-Table -Wrap

# 5) 服务 ACL 与配置：SDDL 中出现 BU/AU/IU/WD 且含 DC/WP/RP 等写/改配权限时复核
sc.exe qc <SVC>
sc.exe sdshow <SVC>
Get-Acl -Path "HKLM:\SYSTEM\CurrentControlSet\Services\<SVC>" |
  Select-Object Path, Owner, AccessToString
Get-CimInstance Win32_Service | Where-Object { $_.PathName -match '\s' -and $_.PathName -notmatch '^\s*"' } |
  Select-Object Name, StartMode, StartName, PathName

# 6) 服务安装与配置变更：7045/7040 与 4697/4688/Sysmon 1 交叉
Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045,7040; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    [pscustomobject]@{ Time=$_.TimeCreated; Id=$_.Id; ServiceName=$d['ServiceName']; ImagePath=$d['ImagePath']; ServiceType=$d['ServiceType']; StartType=$d['StartType']; AccountName=$d['AccountName']; Message=$_.Message }
  } | Format-Table -Wrap
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4697; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match '<SVC>' } | Select-Object TimeCreated,Id,Message

# 7) DCOM/WMI 远程执行线索：4624 type 3、5140/5145 IPC$、4688 父进程 WmiPrvSE/Dllhost
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    if ($d['LogonType'] -eq '3' -and $d['IpAddress'] -notin @('-','127.0.0.1','::1')) {
      [pscustomobject]@{ Time=$_.TimeCreated; User=$d['TargetUserName']; Domain=$d['TargetDomainName']; LogonType=$d['LogonType']; IpAddress=$d['IpAddress']; Workstation=$d['WorkstationName']; LogonId=$d['TargetLogonId']; AuthPkg=$d['AuthenticationPackageName']; Proc=$d['ProcessName'] }
    }
  } | Format-Table -AutoSize
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=5140,5145; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'IPC\$' } | Select-Object TimeCreated,Id,Message

# 8) 目标机进程：4688/Sysmon 1 中父进程为 WmiPrvSE.exe 或 Dllhost.exe
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'WmiPrvSE\.exe|Dllhost\.exe|wsmprovhost\.exe' } |
  Select-Object TimeCreated, Id, Message | Format-List
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'ParentImage:.*(WmiPrvSE|Dllhost|wsmprovhost)\.exe' } |
  Select-Object TimeCreated, Id, Message | Format-List

# 9) WMI 活动与事件订阅：5857/5860/5861 与 root\subscription 只读枚举
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-WMI-Activity/Operational'; Id=5857,5858,5860,5861; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, Message | Format-List
Get-CimInstance -Namespace root/subscription -ClassName __EventFilter -ErrorAction SilentlyContinue |
  Select-Object Name, Query, EventNamespace
Get-CimInstance -Namespace root/subscription -ClassName CommandLineEventConsumer -ErrorAction SilentlyContinue |
  Select-Object Name, CommandLineTemplate, ExecutablePath
Get-CimInstance -Namespace root/subscription -ClassName ActiveScriptEventConsumer -ErrorAction SilentlyContinue |
  Select-Object Name, ScriptText
```

参数就地说明：`auditpol /get` 只读查询子类别，不改变策略；`sc.exe qc` 与 `sc.exe sdshow` 分别读取服务配置与安全描述符（SDDL），`D`/`WP`/`RP`/`CC` 等 ACE 权限位含义见 Microsoft 服务安全文档；`Get-WinEvent -FilterHashtable` 按日志名与事件 ID 过滤，`-ErrorAction SilentlyContinue` 用于允许日志/通道不存在时继续；`ToXml()` 解析 `EventData.Data` 避免依赖本地化消息文本；`Get-CimInstance -Namespace root/subscription` 只读列出 WMI 持久化对象，不执行其中脚本或命令行。

## 预期输出或字段样例

合成样例（UAC 策略与 Sysmon 13）：

```text
EnableLUA                     : 1
ConsentPromptBehaviorAdmin    : 5
PromptOnSecureDesktop         : 1
FilterAdministratorToken      : 0

Time                 Id User                  Process                         TargetObject                                                     Details
2026-12-24T08:00:00Z 13 <DOMAIN>\<USER>      C:\Windows\<BIN>.exe            HKCU\Software\Classes\ms-settings\Shell\Open\command\DelegateExecute (empty)
2026-12-24T08:00:01Z 13 <DOMAIN>\<USER>      C:\Windows\<BIN>.exe            HKCU\Software\Classes\ms-settings\Shell\Open\command\(Default)   C:\Windows\<PATH>\<BIN>.exe
```

合成样例（服务安装与 ACL）：

```text
Time                 Id   ServiceName  ImagePath                                ServiceType StartType AccountName
2026-12-24T08:05:00Z 7045 <SVC>        C:\ProgramData\<DIR>\<BIN>.exe -svc      user mode   demand    LocalSystem

SDDL: D:(A;;CCLCSWRPWPDTLOCRRC;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)(A;;RPWPDT;;;BU)
```

合成样例（WMI 远程执行线索）：

```text
Time                 User            Domain    LogonType IpAddress     LogonId   AuthPkg Proc
2026-12-24T08:10:00Z <USER>          <DOMAIN>  3         192.0.2.50    0x<ID>    Kerberos -
4688: New Process Name: C:\Windows\System32\<BIN>.exe  Parent Process Name: C:\Windows\System32\wbem\WmiPrvSE.exe
5857: Provider started with result code 0x0 ... 5861: Permanent event consumer registration (语义写卡时核对)
```

判读要点：UAC 劫持链通常表现为 `HKCU\Software\Classes\...\command` 或 `HKCU\Environment` 刚被写入、随后低/中完整性进程拉起高完整性子进程且没有对应的 `consent.exe` 交互；服务风险来自 `ImagePath` 指向用户可写目录、普通用户/组在 `sdshow` 中拥有 `DC`/`WP`/`RP` 等服务权限，随后出现 `7045`/`7040` 或相关服务启动；DCOM/WMI 远程执行表现为外部源 IP 的 `4624` 类型 3 与 `IPC$` 访问后，目标机出现 `WmiPrvSE.exe` 或 `Dllhost.exe` 为父进程的进程创建。不要仅凭单一事件定性。

## 失败或空结果判据

- `Get-WinEvent` 报 `The specified path is invalid`/`No events were found`：对应通道未启用或该时间窗无事件；先核对 `Get-WinEvent -ListLog` 与 Sysmon 服务状态，不能据此判定无行为。
- 读取 Security 报 `Attempted to perform an unauthorized operation`/`Access is denied`：权限不足，改用管理员上下文复核；记录为「采集受限」。
- `auditpol` 显示「审核进程创建」未启用 → 4688 无记录或缺少命令行，只能依赖 Sysmon 1；未启用「审核注册表」或无 SACL → 4657/4663 为空，不等于没有 UAC 劫持键写入。
- Sysmon 12/13 查询为空：检查 Sysmon 服务是否运行、配置是否过滤了 `HKCU` 或 `RegistryValueSet`；精简配置常需补键路径。
- `sc.exe sdshow <SVC>` 报 `OpenService FAILED 1060`：服务名写错（使用 `Name` 而非显示名）；`Access is denied` 则用管理员会话重试。
- `4662`/`4688` 等为空但 `7045` 有事件：说明进程审计缺失但服务安装已记录，应以 `7045` 的 `ServiceName`/`ImagePath`/`AccountName` 与磁盘文件、注册表键 SACL 交叉核对。

## 对应事件与日志字段

- UAC 与注册表写入：Sysmon 13（`TargetObject`、`Details`、`User`、`Image`）、Sysmon 12（键创建/删除）；Security `4657`（需注册表 SACL，字段 `ObjectName`、`OperationType` 等随版本）、`4663`（对象访问，需 SACL）；`4688`/Sysmon 1 的父子进程与 `IntegrityLevel`（Sysmon 1）。`consent.exe` 进程可作为交互提权旁证。
- 服务：System `7045`（`ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName`）、`7040`（启动类型变更）；Security `4697`（`ServiceName`、`ServiceFileName`、`ServiceStartType`、`ServiceAccount`）、`4624` 类型 3；`5140`/`5145` 共享访问（命名管道与 RPC 辅助线索）；Sysmon 1 中 `services.exe` 拉起服务映像。
- DCOM/WMI：Security `4624`（`LogonType`、`IpAddress`、`TargetUserName`、`LogonId`、`AuthenticationPackageName`、`ProcessName`）、`4648`、`4672`、`5140`/`5145`；`4688`/Sysmon 1 `ParentProcessName=WmiPrvSE.exe|Dllhost.exe|wsmprovhost.exe`；`Microsoft-Windows-WMI-Activity/Operational` `5857`（提供程序启动）、`5858`/`5860`/`5861`（操作与订阅，语义写卡时核对）；System `10009` / `Microsoft-Windows-DistributedCOM/Operational` 系列；WinRM 为 `Microsoft-Windows-WinRM/Operational` 与 `wsmprovhost.exe`。
- 统一日志占位符 `<LOG_PATH>`、事件 ID `<EVENT_ID>`；集中采集时按 `LogonId`、`ProcessId`、`ServiceName`、`IpAddress` 跨日志关联，原始事件不写入正式卡。

## 检测规则方向与误报基线

- UAC 规则方向：Sysmon 13 命中 `TargetObject` 匹配 `HKCU\\Software\\Classes\\(ms-settings|mscfile|exefile|App Paths|CLSID).*|HKCU\\Environment$` 且 `Details` 指向可执行路径/脚本解释器，并与随后高分完整性非 `consent.exe` 子进程关联；触发条件按「键写入 → 短时间窗内高完整性进程/脚本」序列。
- 服务规则方向：`7045`/`4697` 的 `ImagePath` 位于 `ProgramData`、`Temp`、`AppData`、`Users` 或未加引号含空格路径；服务 SDDL 中 `BU`/`AU`/`IU`/`WD` 拥有 `DC`/`WP`/`RP`；`7040` 将 StartupType 改为自动或从禁用改启用；与 `4688` 服务启动和磁盘文件哈希/Sysmon 11 文件创建关联。
- DCOM/WMI 规则方向：同一 `TargetLogonId` 出现外部源 IP 的 `4624` 类型 3、`5140` `IPC$` 后，短时间内 `WmiPrvSE.exe`/`Dllhost.exe` 产生非预期子进程（`powershell.exe`、`cmd.exe`、`mshta.exe`、`rundll32.exe` 或非常规目录二进制），或 `5860`/`5861` 出现新订阅且 `root\subscription` 中新增消费者。
- 误报基线：管理员/运维脚本、配置管理工具（SCCM、Intune、Ansible、监控代理）会正常写入 `Policies\System`、服务安装与 WMI 查询；软件安装/更新会产生 7045 和 4697；监控与资产系统常用 WMI 远程查询（但父进程多为 `WmiPrvSE.exe` 执行查询类工具而非交互 Shell）。建议按资产清单、维护时间窗、签名发布者、服务路径白名单建立基线，对未知 Publisher、未知源 IP 与首次出现的服务名提高优先级；单条事件不足以判定恶意。

## 来源与许可

- 来源：Microsoft Learn UAC 与安全策略 <https://learn.microsoft.com/en-us/windows/security/identity-protection/user-account-control/>；审核事件 4688/4657/4663/4697/5140/5145 <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/>；`sc.exe` 与 `Service Security and Access Rights` <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-qc>、<https://learn.microsoft.com/en-us/windows/win32/services/service-security-and-access-rights>；WMI 事件 <https://learn.microsoft.com/en-us/windows/win32/wmi/wmi-events>；Sysmon 12/13 <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>；MITRE ATT&CK T1548.002（Bypass User Account Control）、T1543.003（Windows Service）、T1047（WMI）、T1021.003（DCOM）。版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：仅用于授权主机、域环境与靶场的只读检测梳理。
- 项目补写部分（命令组合、字段映射、检测方向与误报基线）：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、事件 ID 与字段按官方文档核对，未在真实主机运行或采集实际输出；上线前按目标 Windows 版本核对事件模板）。
