# LSASS 转储检测验证

适用系统与版本：Windows 10 1809+ / Windows 11 / Windows Server 2016+；Sysmon 10/11/1（需配置 ProcessAccess 与 FileCreate）；Defender 与 EDR 遥测；支持 RunAsPPL/Credential Guard 的构建 ｜ 权限与前提：查询 Sysmon 与 Security 日志需管理员；Sysmon 10 需配置对 `lsass.exe` 的 ProcessAccess 目标；4688 命令行需策略启用；读取/比对转储文件需文件权限；RunAsPPL 与 Credential Guard 会改变可访问性与告警形态 ｜ 完整命令：见下节，覆盖 Sysmon 10 解析 `SourceImage`/`GrantedAccess`/`CallTrace`、Sysmon 11/23 转储文件、4688/1 转储命令行、安全日志 4656/4663、LSA 保护与 Credential Guard 状态核对 ｜ 预期输出或字段样例：Sysmon 10 `TargetImage=...\lsass.exe`、`SourceImage`、`GrantedAccess=0x1010/0x1410/0x1FFFFF`、`CallTrace` 含 `dbghelp.dll`/`dbgcore.dll`/`comsvcs.dll`/`UNKNOWN`；Sysmon 11 `TargetFilename=...\lsass*.dmp`；4688 含 `procdump`/`comsvcs.dll MiniDump`/`rundll32` ｜ 失败或空结果判据：Sysmon 10 未启用/被过滤则无事件；非管理员读日志被拒；转储失败仍可能留下 10 事件（访问被拒时看 `GrantedAccess` 与结果字段）；转储文件被删除或压缩后 11 未必覆盖最终产物；无 Sysmon 时依赖 EDR/安全日志与进程审计 ｜ 对应事件与日志字段：Sysmon 10（`SourceImage`、`TargetImage`、`SourceProcessId`、`TargetProcessId`、`GrantedAccess`、`CallTrace`、`SourceUser`）、Sysmon 1/11/23、Security 4688、4656/4663（对象 SACL）、Defender 1116/1117；日志路径 `<LOG_PATH>` ｜ 来源与许可：Sysmon 文档、Microsoft Learn 事件 4656/4663/4688、LSASS 保护与 Credential Guard 文档、Sysinternals ProcDump 文档、MITRE ATT&CK T1003.001；库内自写 MIT；取得 2026-12-24；仅用于授权主机与隔离靶场 ｜ 证据状态：文档核对

## 适用系统与版本

- LSASS 内存转储相关遥测以 Sysmon 10（ProcessAccess）为核心：目标进程 `lsass.exe` 被打开时记录源进程、掩码与调用栈（`CallTrace` 需配置支持）。
- Windows 11 22H2 起默认启用 LSA 保护（RunAsPPL），不能以普通管理员/调试权限直接打开 LSASS；Credential Guard 启用后 LSASS 中敏感凭据进一步隔离。保护机制失败/尝试仍可能在 Sysmon 10 留下访问记录。
- Windows 上转储 LSASS 的常见合法/异常途径（仅作检测对照，不提供操作步骤）：调试/转储工具（ProcDump、任务管理器“创建转储文件”）、`comsvcs.dll` MiniDump 导出、崩溃报告/WER、EDR/AV 安全扫描、备份与取证工具。
- Sysmon 10 的 `GrantedAccess` 常见值如 `0x1010`、`0x1410`、`0x1FFFFF`、`0x1F1FFF` 等（掩码常量随访问目的不同，写卡时对照 `winnt.h` 与事件值）；`CallTrace` 是模块+偏移序列，空值或含 `UNKNOWN` 需结合进程与签名判断。

## 权限与前提

- 读取 Sysmon/Security 日志、检查 `HKLM\SYSTEM\CurrentControlSet\Control\Lsa` 与 DeviceGuard CIM 需管理员；普通用户仅能做有限本机查询。
- 本卡只读：不调用转储工具、不打开 LSASS 进程、不删除转储文件；演练仅在授权隔离靶场由获授权人员执行，并事先保存日志与快照。
- 转储文件可能包含真实凭据/密钥，禁止复制到正式文档或提交仓库；证据仅记录路径、哈希、大小与时间，原始文件留在 `work/` 或授权分析环境。
- RunAsPPL/Credential Guard 状态与注册表值随构建版本变化；查询失败/拒绝访问要单独记录，不推断为保护关闭。
- 占位符 `<START_TIME>`、`<END_TIME>`、`<OUT_DIR>`、`<LOG_PATH>`、`<USER>` 按现场替换；不写真实主机名、账号或转储内容。

## 完整命令

```powershell
# 1) 保护状态核对：LSA 保护与 Credential Guard（只读；部分键/命名空间可能不可用）
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' -ErrorAction SilentlyContinue |
  Select-Object RunAsPPL, LsaCfgFlags
Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard -ErrorAction SilentlyContinue |
  Select-Object VirtualizationBasedSecurityStatus, SecurityServicesConfigured, SecurityServicesRunning

# 2) Sysmon 10：对 lsass.exe 的进程访问（字段解析）
$start = '<START_TIME>'; $end = '<END_TIME>'
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=10; StartTime=$start; EndTime=$end} -ErrorAction Stop |
  Where-Object { $_.Message -match 'lsass\.exe' } |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    [pscustomobject]@{
      Time = $_.TimeCreated
      SourceImage = $d['SourceImage']; SourceProcessId = $d['SourceProcessId']; SourceUser = $d['SourceUser']
      TargetImage = $d['TargetImage']; TargetProcessId = $d['TargetProcessId']
      GrantedAccess = $d['GrantedAccess']; CallTrace = $d['CallTrace']
    }
  } | Format-List
# 按可疑掩码/调用栈筛选（示例正则按实际掩码与模块调整）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=10} -MaxEvents 500 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'lsass\.exe' -and $_.Message -match 'GrantedAccess:\s*0x(1010|1410|1F1FFF|1FFFFF)|dbghelp\.dll|dbgcore\.dll|comsvcs\.dll|UNKNOWN' } |
  Select-Object TimeCreated, Message

# 3) Sysmon 11/23：转储文件创建与删除（关注 .dmp、lsass 命名、临时目录）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=11,23; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match '(lsass[^\\]*\.dmp|\.dmp\b|\\Temp\\.*dump|\\AppData\\.*dump)' } |
  Select-Object TimeCreated, Id, Message

# 4) 进程创建与命令行：procdump、comsvcs MiniDump、rundll32、taskmgr 等（4688 需命令行策略）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'procdump|comsvcs\.dll.*(MiniDump|#24)|rundll32.*lsass|lsass.*\.dmp|MiniDumpWriteDump' } |
  Select-Object TimeCreated, Message
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'procdump|comsvcs\.dll.*(MiniDump|#24)|rundll32.*lsass|lsass.*\.dmp|MiniDumpWriteDump' } |
  Select-Object TimeCreated, Message

# 5) 安全日志对象访问：4656/4663（需对相关对象设置 SACL 且启用内核对象审核）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4656,4663; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'lsass\.exe|LSASS' } | Select-Object TimeCreated, Id, Message

# 6) 本机转储文件与可执行痕迹排查（只列元数据，不读取内容）
Get-ChildItem -Path 'C:\Windows\Temp','C:\Users\Public','<OUT_DIR>' -Filter '*.dmp' -Recurse -ErrorAction SilentlyContinue |
  Select-Object FullName, Length, LastWriteTime, @{n='SHA256';e={(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash}}

# 7) Defender 检测事件关联（1116/1117）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational'; Id=1116,1117; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, Message
```

## 预期输出或字段样例

合成样例（Sysmon 10）：

```text
Time            : 2026-12-24T05:20:00Z
SourceImage     : C:\Tools\<TOOL>.exe
SourceProcessId : <SOURCE_PID>
SourceUser      : <HOSTNAME>\<USER>
TargetImage     : C:\Windows\System32\lsass.exe
TargetProcessId : <TARGET_PID>
GrantedAccess   : 0x1F1FFF
CallTrace       : C:\Windows\SYSTEM32\ntdll.dll+... | C:\Windows\SYSTEM32\dbghelp.dll+... | UNKNOWN
```

```text
Time         : 2026-12-24T05:20:02Z
TargetFilename : C:\Users\<USER>\AppData\Local\Temp\lsass_<RANDOM>.dmp
Image        : C:\Tools\<TOOL>.exe
```

- 判据关注：源进程不在批准的管理/安全/备份工具白名单；掩码包含 `PROCESS_VM_READ`（`0x10`）及较大权限组合；`CallTrace` 含 `dbghelp.dll`/`dbgcore.dll`/`comsvcs.dll` 或 `UNKNOWN`（可能堆栈欺骗）；后续出现 `.dmp` 文件创建、压缩/删除或网络外传。
- 仅出现 Sysmon 10 而目标访问失败（例如 PPL 阻止）仍属可疑尝试；需核对 `GrantedAccess` 与后续是否有 11 文件事件。
- 合法任务管理器/调试器由管理员手动转储时通常有交互式父进程与签名工具，需结合变更单/取证记录。

## 失败或空结果判据

- 查询为空：确认 Sysmon 配置包含 ProcessAccess（10）且未过滤 `lsass.exe`；确认时间窗与 UTC、日志未轮转；无 Sysmon 时用 EDR 或 4656/4663（需 SACL）。
- 转储失败但出现 10：说明尝试被拒绝/保护生效，仍应记录尝试；不能以“无转储文件”判定无行为。
- 无 4688 命令行：未启用命令行记录或事件未覆盖；检查策略后改用 Sysmon 1/EDR。
- 11 未覆盖最终文件：转储文件可能写入已排除目录、被重命名/压缩/删除，或由内核/其他方式写入；用文件审计/EDR 与目录时间线补充。
- `Get-ItemProperty HKLM:\...\Lsa` 或 DeviceGuard 查询失败：权限、虚拟化或服务不可用导致；记录错误，不据此认定保护关闭。
- 只有运维/备份工具访问而无可疑后续：作为误报线索记录，不做孤立判定。

## 对应事件与日志字段

- Sysmon 10（ProcessAccess）：`UtcTime`、`SourceProcessGUID`、`SourceProcessId`、`SourceImage`、`TargetProcessGUID`、`TargetProcessId`、`TargetImage`、`GrantedAccess`、`CallTrace`、`SourceUser`。
- Sysmon 1：`Image`、`CommandLine`、`ParentImage`、`ParentCommandLine`、`User`；Sysmon 11：`TargetFilename`、`Image`、`Hashes`；Sysmon 23/26：删除。
- Security：4688（进程创建，命令行需策略）、4656/4663（对象访问，需 SACL）、4657（注册表改动，如 LSA 配置）；Defender Operational 1116/1117。
- 日志路径占位符：`<LOG_PATH>` 指向 `Microsoft-Windows-Sysmon%4Operational.evtx`、`Security.evtx`、Defender Operational。

## 检测规则方向与误报对照

- 规则方向：
  - 高置信组合：Sysmon 10 目标 `lsass.exe` + 源进程非白名单 + 掩码含 `0x10`（VM_READ）/`0x1010`/`0x1410`/`0x1FFFFF` 等 + `CallTrace` 含 `dbghelp`/`dbgcore`/`comsvcs` 或 `UNKNOWN`；同时出现 Sysmon 1/4688 转储命令行与 Sysmon 11 `.dmp` 创建。
  - 行为链：命令 `rundll32` 加载 `comsvcs.dll` MiniDump / `procdump`/`sqldumper`/自定义工具 → 10 打开 LSASS → 11 写入 `.dmp` → 压缩/重命名/外传。
  - 保护事件：在 RunAsPPL/Credential Guard 开启的主机仍出现对 LSASS 的大权限请求，优先告警尝试。
- 误报来源：任务管理器/调试工具由管理员手动转储、Windows 错误报告（WER）为崩溃生成转储、EDR/AV 内存扫描与备份软件、取证工具（在授权下）、某些监控产品访问 LSASS（长期通过掩码与签名白名单管理）。
- 调优：维护 LSASS 访问白名单（工具路径、签名者、产品名、掩码、主机角色）；对正常安全产品建立基线后仅告警偏离；对 `CallTrace` 做模块与 `UNKNOWN` 比例分析；把 10/11/1/4688 按秒级时间线关联；避免仅凭“非系统进程访问 LSASS”产生大量误报。

## 来源与许可

- Sysmon 文档（<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>）；Microsoft Learn：事件 4656/4663/4688、LSA 保护（<https://learn.microsoft.com/en-us/windows-server/security/credentials-protection-and-management/configuring-additional-lsa-protection>）、Credential Guard（<https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/>）。
- Sysinternals ProcDump 文档（<https://learn.microsoft.com/en-us/sysinternals/downloads/procdump>）；MITRE ATT&CK T1003.001 LSASS Memory（<https://attack.mitre.org/techniques/T1003/001/>）。
- 版本与取得时间：按 2024–2026 年公开文档整理，取得 2026-12-24；事件字段、掩码值与保护默认状态以目标构建核对。
- 许可：本卡为库内自写中文说明与命令，MIT 许可；Microsoft 文档与组件按 Microsoft 许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名。
- 适用条件：仅只读检查与授权隔离靶场；不提供转储工具操作步骤，不访问或保存真实凭据数据。

## 证据状态

- 文档核对：命令、事件字段、掩码与检测规则按官方文档整理，未在真实主机或靶场执行，未采集实际 LSASS 访问或转储证据；示例为合成值。
