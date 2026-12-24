# Windows 安全事件字段表

适用系统与版本：Windows 10/11、Windows Server 2016–2025 的安全日志（`Security` 通道）；部分字段（如 4688 `ParentProcessName`、4768 `PreAuthType`）依赖较新 OS 构建 ｜ 权限与前提：本地读取 `Security` 日志需本地管理员或「管理审核和安全日志」/Performance Log Users 授权，域控日志通常需域管理员或委派权限；部分事件与字段需开启对应审计子类别与 GPO ｜ 完整命令：`Get-WinEvent -FilterHashtable @{LogName='Security'; Id=<EVENT_ID>; StartTime=<START_TIME>} -MaxEvents 50` 配合 `([xml]$_.ToXml()).Event.EventData.Data` 读取具名字段 ｜ 预期输出或字段样例：XML 结构 `EventData/Data[@Name='TargetUserName']`，如 `LogonType=3`、`TicketEncryptionType=0x17`（RC4）、`Status=0x0` ｜ 失败或空结果判据：0 条先查审计子类别是否启用、通道是否滚动覆盖及日志权限，再判断行为未发生；字段缺失优先核对 OS 构建与 `CommandLine` GPO ｜ 对应事件与日志字段：通道 `Security`，`<EVENT_ID>` 为 4624/4625/4648/4672/4688/4697/4720/4726/4728/4732/4768/4769/4776/5140/5145，日志文件占位 `<LOG_PATH>` ｜ 来源与许可：Microsoft Learn Windows 安全审核事件文档，2026-12-24 取得，微软文档版权（CC BY 4.0）与字段说明；项目补写部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- 日志通道：`Security`（提供程序 `Microsoft-Windows-Security-Auditing`）。下文所有 `<EVENT_ID>` 均指该通道事件 ID；落盘 EVTX 路径占位为 `<LOG_PATH>`（默认路径形如 `C:\Windows\System32\winevt\Logs\Security.evtx`，取证副本请复制到工作目录离线读取）。
- 适用版本：Windows 10/11 与 Windows Server 2016–2025。Server 2012 R2 及更早版本缺少部分新字段（如 4688 `ParentProcessName`、`MandatoryLabel`，4768 `PreAuthType` 等），引用前用 XML 抽取命令确认实际键名。
- 域与本地差异：域账户认证事件（4768/4769/4776 域账户部分）产生在**域控制器**上；本地账户认证（4776 本地 SAM 验证、4624/4625 本地登录）产生在**目标本机**上。5140/5145 产生在被访问共享所在的主机上。

## 权限与前提

- 读取 `Security` 日志通常需管理员或已被授予「管理审核和安全日志」权限的账户；普通标准用户直接执行 `Get-WinEvent -LogName Security` 常报权限错误。事件查看器远程读取还需要远程事件日志管理防火墙规则与 WinRM/RPC 可达。
- 审计策略前提（未开启对应子类别时事件根本不产生）：
  * 4624/4625：`Audit Logon`；4648 与 Logon 同属登录相关（4648 由 Audit Logon 控制，实际触发于显式凭据 `LogonUser`/`runas`/`net use` 等调用）。
  * 4672：`Audit Special Logon`（特殊登录权限分配，高噪声子类别）。
  * 4688：`Audit Process Creation`；`CommandLine` 还需 GPO「在进程创建事件中包含命令行」（注册表 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit` 下 `ProcessCreationIncludeCmdLine_Enabled = 1`）。
  * 4697：`Audit Security System Extension`（注意不是默认开启的服务安装唯一来源；System 日志 7045 无需此子类别）。
  * 4720/4726/4728/4732：`Audit User Account Management`（4720/4726）与 `Audit Security Group Management`（4728/4732）。
  * 4768/4769：`Audit Kerberos Authentication Service` / `Audit Kerberos Service Ticket Operations`（域控上开启）。
  * 4776：`Audit Credential Validation`（域控或本机开启）。
  * 5140/5145：`Audit File Share`（5145 详细文件共享访问噪声极高，大量组织只开 5140 而不开 5145）。
- 所有示例时间参数 `<START_TIME>` 在 PowerShell 中建议写成 `[datetime]::Parse('<ISO_UTC_TIME>').ToUniversalTime()` 或明确带偏移的 `DateTimeOffset`，避免本地时区歧义。占位符：`<HOSTNAME>`、`<USER>`、`<DOMAIN>`、`<TARGET_IP>`、`<EVENT_ID>`、`<LOG_PATH>`。

## 完整命令

### 1. 抽取指定事件的原始 EventData 键值（核对字段名的标准方式）

```powershell
# 在日志所在主机执行；把 4624 换成任意 <EVENT_ID>，-Oldest 取最旧一条可判断滚动覆盖窗口
$ev = Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624} -MaxEvents 1 -ErrorAction Stop
$xml = [xml]$ev.ToXml()
[pscustomobject]@{
    TimeCreatedUTC = $ev.TimeCreated.ToUniversalTime().ToString('o')
    RecordId       = $ev.RecordId
    Provider       = $xml.Event.System.Provider.Name
    Computer       = $xml.Event.System.Computer
} | Format-List
$xml.Event.EventData.Data | ForEach-Object { '{0} = {1}' -f $_.Name, $_.'#text' }
```

参数就地说明：`FilterHashtable` 的 `LogName`/`Id` 走 Windows 事件服务预筛选，比拉全量后用 `Where-Object` 快得多；`ToXml()` 得到 UTF-16 编码 XML 字符串，`Data` 节点的 `Name` 属性是规则/SIEM 使用的字段名，`#text` 是字段原始字符串值。

### 2. 批量导出指定事件 ID 的具名字段为 CSV（供离线分析，不落敏感明文到公开目录）

```powershell
$ids = 4624,4625,4688,4768,4769,5140
$start = (Get-Date).ToUniversalTime().AddHours(-24)
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=$ids; StartTime=$start} -ErrorAction Stop |
  ForEach-Object {
      $d = @{}
      ([xml]$_.ToXml()).Event.EventData.Data | ForEach-Object { if ($_.Name) { $d[$_.Name] = [string]$_.'#text' } }
      [pscustomobject]@{
          TimeCreatedUTC = $_.TimeCreated.ToUniversalTime().ToString('o')
          EventID        = $_.Id
          RecordId       = $_.RecordId
          Computer       = $_.MachineName
          TargetUserName = $d['TargetUserName']
          SubjectUserName= $d['SubjectUserName']
          IpAddress      = $d['IpAddress']
          LogonType      = $d['LogonType']
          NewProcessName = $d['NewProcessName']
          CommandLine    = $d['CommandLine']
          Status         = $d['Status']
      }
  } | Export-Csv -Path '<CSV_OUT_PATH>' -NoTypeInformation -Encoding UTF8
```

参数就地说明：用哈希表 `$d` 按 `Data.Name` 索引可避免字段顺序在不同事件间错位；`EventID` 在 Windows 里为整数，而 `ProcessId`/`NewProcessId`/`Status` 在 XML 中常为十六进制字符串，导出 CSV 后仍是字符串。

### 3. 用 XPath 精确过滤（如按登录类型或排除机器账户，避免本地语言差异）

```powershell
# XPath 直接匹配 EventData 值；XML 属性值用双引号包在单引号 PowerShell 字符串内
$xpath = "*[System[(EventID=4625) and TimeCreated[timediff(@SystemTime) <= 86400000]]] and *[EventData[Data[@Name='LogonType']='3']]"
Get-WinEvent -LogName Security -FilterXPath $xpath -MaxEvents 50 |
  Select-Object TimeCreated, Id, RecordId, Message

# wevtutil 在 cmd / PowerShell 中直接导出 XML 查询结果（适合取证脚本或离线副本）
# wevtutil qe Security "/q:*[System[(EventID=4624)]]" /f:xml /c:20
wevtutil qe '<LOG_PATH>' "/q:*[System[(EventID=<EVENT_ID>)]]" /lf:true /f:xml /c:20
```

参数就地说明：`timediff(@SystemTime) <= 86400000` 单位为毫秒（此处 24 小时）；`/lf:true` 告诉 `wevtutil qe` 目标 `<LOG_PATH>` 是本地 `.evtx` 文件而不是活动通道；`/c:20` 限制返回前 20 条。XPath 的 `Data[@Name=...]` 比较区分字符串精确值，通配需改用 `substring` 或本地过滤。

### 4. 核对审计策略与命令行开关（解释「事件或字段缺失」）

```powershell
auditpol /get /category:*          # 查看各审计类别/子类别当前生效配置（显示名随系统语言变化）
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" /v ProcessCreationIncludeCmdLine_Enabled
```

参数就地说明：`auditpol /get /category:*` 为只读查询（不修改策略）；注册表值 `1` 表示启用 4688 命令行记录，`0` 或值不存在表示未启用。

## 预期输出或字段样例

### 1. XML 片段样例（合成数据）

```xml
<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
  <System>
    <Provider Name="Microsoft-Windows-Security-Auditing" />
    <EventID>4624</EventID>
    <TimeCreated SystemTime="2026-12-24T08:15:30.1234567Z" />
    <Computer><HOSTNAME>.example.local</Computer>
  </System>
  <EventData>
    <Data Name="TargetUserName">&lt;USER&gt;</Data>
    <Data Name="TargetDomainName">&lt;DOMAIN&gt;</Data>
    <Data Name="LogonType">3</Data>
    <Data Name="LogonProcessName">NtLmSsp </Data>
    <Data Name="AuthenticationPackageName">NTLM</Data>
    <Data Name="IpAddress">192.0.2.25</Data>
    <Data Name="IpPort">50412</Data>
  </EventData>
</Event>
```

注意样例中 `LogonProcessName` 的值 `NtLmSsp ` 末尾带空格——这是 Windows 真实 EventData 的常见现象（如 `'Advapi '`、`'User32 '`），规则匹配时写精确等值 `Advapi` 而不带通配可能漏报。

### 2. 跨事件通用字段约定

| 键名/位置 | 含义与类型 | 易错点 |
| --- | --- | --- |
| `System/TimeCreated/@SystemTime` | UTC 时间（ISO 8601，7 位小数，尾 `Z`） | 始终是 UTC；不要拿本机渲染 `TimeCreated`（本地时区）直接与云日志 UTC 字符串比较 |
| `System/RecordId` | 本通道内递增记录号（十进制字符串） | 只在单个 EVTX 通道内有意义，日志清空后重置，不可跨主机做全局唯一键 |
| `SubjectUserSid` / `SubjectUserName` / `SubjectDomainName` | 执行动作（或发起登录）的安全主体 SID / 账户名 / 域名 | 本地账户 SID 前缀为机器 SID `S-1-5-21-<...>`；SID 比可改名的 `UserName` 稳定 |
| `TargetUserName` / `TargetDomainName` | 目标账户名——**但在组管理事件（4728/4732）里它是「组名」** | 必须按事件 ID 查表确认语义，不能统一映射成「被操作用户」 |
| `SubjectLogonId` / `TargetLogonId` | 登录会话 ID（十六进制字符串，如 `0x3e7` 或 `0x2a1b3c`） | `0x3e7` 是 `SYSTEM` 会话，极高频；跨机器 `LogonId` 不唯一，关联需加主机名与登录会话上下文 |
| 资源引用串（如 `%%1833`、`%%4416`） | 引用消息 DLL 中的字符串 ID（如 `ImpersonationLevel`、`Accesses`、部分 `FailureReason`） | 在缺少对应 Provider 消息文件的离线机器上解析 EVTX 会看到原始 `%%数字`，而非可读英文 |

## 失败或空结果判据

- `Get-WinEvent` 报「找不到与指定选择条件匹配的事件」或返回 0 条且退出无错误：表示当前通道在该时间/ID/XPath 范围内没有可见记录，**不等于行为未发生**。按顺序排查：
  1. 通道滚动覆盖：`Get-WinEvent -LogName Security -Oldest -MaxEvents 1` 取最旧记录时间。若最旧记录时间晚于目标事发时间，旧日志已被覆盖（`Security` 默认上限常仅几十至一百多 MB）。
  2. 审计子类别未启用（见上文权限与前提，或查 `auditpol`）。特别地：不开 `Audit Security System Extension` 时通常看不到 4697（改看 System 7045）；不开 `Audit File Share` 或只开 5140 时查不到 5145；`Audit Logon` 未开或仅成功/失败单侧开启时对应 4624 或 4625 为空。
  3. 时间参数时区错位：`StartTime` 传了 UTC 字符串但 PowerShell 当本地时间解析，导致窗口偏移 8 小时（中国标准时区）。用 UTC `DateTime` 显式构造并核对返回 `TimeCreated.ToUniversalTime()`。
  4. 通道读取权限或日志服务异常：换管理员终端重试，并执行 `Get-Service EventLog` 确认事件日志服务运行中。
- 事件存在但 `CommandLine` 为 `-` 或空：进程创建审计已开，但 `ProcessCreationIncludeCmdLine_Enabled` 未设为 `1`，或策略未刷新（需 GPO 刷新/重新登录策略生效）。这是**字段级缺失**，不能据此认为进程无命令行参数。
- 事件存在但某个字段键不存在：核对 OS 版本（如 `ParentProcessName` 在老版本 4688 XML 中不存在），或目标路径/字段名在该事件里本就不叫这个名（见下表对照）。
- `wevtutil qe <LOG_PATH>` 报文件被占用或路径非法：直接对在线 `Security.evtx` 原文件读取可能被独占锁；先用 `wevtutil epl Security <COPY_PATH>` 或卷影/取证副本导出后再用 `/lf:true`。

## 对应事件与日志字段

下表 `<EVENT_ID>` 均属于日志通道 `Security`（提供程序 `Microsoft-Windows-Security-Auditing`），落盘文件占位 `<LOG_PATH>`（在线默认 `C:\Windows\System32\winevt\Logs\Security.evtx`）。字段名为 XML `EventData/Data/@Name`；标「版本核对」的字段需用本文第 1 条命令在目标构建上核对。

### 登录、凭据与进程（4624 / 4625 / 4648 / 4672 / 4688）

| `<EVENT_ID>` | 含义与触发位置 | 关键 `EventData` 字段与含义 | 重点判据 / 陷阱 |
| --- | --- | --- | --- |
| 4624 | 账户成功登录（在本机产生） | `TargetUserSid`/`TargetUserName`/`TargetDomainName`：登录目标账户；`TargetLogonId`：新登录会话 ID；`LogonType`：2 交互、3 网络、4 批处理、5 服务、7 解锁、9 NewCredentials、10 远程交互（RDP）、11 缓存登录；`LogonProcessName`/`AuthenticationPackageName`：登录进程与包；`WorkstationName`：客户端自报名称（本地登录常为机器名或 `-`）；`IpAddress`/`IpPort`：来源地址（本机或 `-` 常见）；`SubjectUserSid`/`SubjectLogonId`：发起登录方 | `IpAddress` 为 `-`、`127.0.0.1`、`::1` 时不代表远程登录；`WorkstationName` 由客户端自报可伪造，溯源以网络侧 IP/资产台账为准；`LogonProcessName` 可能带尾空格 |
| 4625 | 账户登录失败（在被尝试登录的目标机产生） | `TargetUserSid`/`TargetUserName`/`TargetDomainName`：被尝试账户（未知用户时 `TargetUserSid` 常为 `S-1-0-0`）；`LogonType`（爆破常见 3 网络、2 或 10）；`LogonProcessName`/`AuthenticationPackageName`（NTLM 爆破常见 `NtLmSsp`/`NTLM`）；`WorkstationName`；`IpAddress`/`IpPort`；`Status`（失败主码，如 `0xc000006d`）；`SubStatus`（细分码，如 `0xc000006a` 密码错误、`0xc0000064` 用户不存在、`0xc0000234` 锁定）；`FailureReason`（本地化文本或 `%%` 串）；`CallerProcessName` | 域账户从多台机器发起 NTLM 验证失败时，工作站上看到 4625、DC 上常同时看到 4776；单看工作站漏掉从 DC/服务器发起的爆破。`Status`/`SubStatus` 为十六进制字符串 |
| 4648 | 使用显式凭据尝试登录（`LogonUser` EXPLICIT_CREDENTIALS：本机产生） | `SubjectUserSid`/`SubjectUserName`/`SubjectLogonId`：当前调用者及其会话；`TargetUserName`/`TargetDomainName`：被显式使用的目标账户凭据；`TargetInfo`：目标服务器/资源提示（版本核对）；`ProcessId`/`ProcessName`：发起凭据调用的进程路径；`LogonGuid`/`TargetLogonGuid` | 正常软件（浏览器保存凭据、备份代理、映射驱动器）也会触发；与紧随其后的 4624（`TargetLogonId` 对应新会话）关联才能确认凭据是否真正验证成功 |
| 4672 | 分配给新登录的特殊权限（敏感特权，本机产生） | `SubjectUserSid`/`SubjectUserName`/`SubjectDomainName`/`SubjectLogonId`；`PrivilegeList`：特权字符串列表（常见 `SeDebugPrivilege`、`SeBackupPrivilege`、`SeRestorePrivilege`、`SeAssignPrimaryTokenPrivilege`、`SeTcbPrivilege`、`SeImpersonatePrivilege`） | 高度噪声：`S-1-5-18`（LocalSystem）、`S-1-5-19`（LocalService）、`S-1-5-20`（NetworkService）在大量正常启动中出现，监控外部账户应先排除这三个 SID；`PrivilegeList` 是多行/多值拼接字符串，匹配单特权用 `contains` |
| 4688 | 新进程创建（本机产生） | `NewProcessId`（新进程 PID，十六进制字符串如 `0x1a4c`）；`NewProcessName`（完整可执行路径，部分服务/受保护进程路径解析形态因版本而异）；`CommandLine`（需 GPO 开关，否则 `-`）；`ProcessId`（**父进程/创建者 PID**，十六进制字符串，名字极易误读）；`ParentProcessName`（父进程完整路径，Win10 后期/Server 2016+ 版本核对）；`SubjectUserSid`/`SubjectUserName`/`SubjectLogonId`（创建进程的安全上下文）；`TokenElevationType`（`%%1936` 默认/`%%1937` 完全提升/`%%1938` 受限令牌，或以数值呈现）；`MandatoryLabel`（完整性级别 SID，如 `S-1-16-12288` 高完整性） | 转 PID 关联 Sysmon 1 时注意十六进制转十进制；最好直接用 `CommandLine`/`NewProcessName` 与时间窗关联，PID 在不同时间或机器间会复用 |

### 服务与账户/组成员变更（4697 / 4720 / 4726 / 4728 / 4732）

| `<EVENT_ID>` | 含义 | 关键 `EventData` 字段与含义 | 重点判据 / 陷阱 |
| --- | --- | --- | --- |
| 4697 | 系统中安装了新服务（本机产生，由 Audit Security System Extension 控制） | `ServiceName`（服务内部名）；`ServiceFileName`（二进制路径与启动参数，可含引号与参数）；`ServiceType`（如 `0x10` 独立进程、`0x20` 共享进程，数值或十六进制字符串按版本核对）；`ServiceStartType`（启动类型编码：0 Boot、1 System、2 Auto、3 Manual、4 Disabled）；`ServiceAccount`（运行账户，如 `LocalSystem`）；`SubjectUserSid`/`SubjectUserName` | `ServiceFileName` 是完整 ImagePath（含参数），而 System 7045 的 `ImagePath` 语义相同但字段名不同；老系统或策略未开时常只有 7045 没有 4697，两条要交叉查 |
| 4720 | 用户账户已创建（本机或 DC） | `TargetUserSid`/`TargetUserName`/`TargetDomainName`：新建账户（`TargetUserSid` 是新建用户 SID）；`SubjectUserSid`/`SubjectUserName`/`SubjectLogonId`：创建者；部分构建附带账户控制标志字段（以 XML 为准） | 紧跟其后的 4722（启用）、4724（密码重置）常比单条 4720 更能说明账户何时真正可用 |
| 4726 | 用户账户已删除 | `TargetUserSid`/`TargetUserName`/`TargetDomainName`：被删账户；`SubjectUserSid`/`SubjectUserName`：删除者 | `TargetUserSid` 保留被删账户 SID，便于事后把历史访问日志中的孤立 SID 对回本次删除事件 |
| 4728 | 成员已添加到全局安全组（DC 上域全局组，如 Domain Admins） | `TargetUserName`/`TargetDomainName`/`TargetSid`：**组的名称、域名与组 SID**；`MemberName`/`MemberSid`：被加入成员的标识（`MemberName` 在某些情形下为 `-` 或 DN 字符串，`MemberSid` 是成员稳定 SID）；`SubjectUserSid`/`SubjectUserName` | 组 SID 字段是 `TargetSid` 不是 `TargetUserSid`；被加成员是 `MemberSid`/`MemberName` 不是 `TargetUserName`。Domain Admins 的 RID 后缀为 `512`（SID `S-1-5-21-...-512`） |
| 4732 | 成员已添加到本地安全组（成员机 Administrators、域控内置 Administrators 等） | 字段名同 4728：`TargetUserName`/`TargetDomainName`/`TargetSid`（本地组，本机组如 `Administrators`，SID 常为 `S-1-5-32-544`）；`MemberName`/`MemberSid`（被加成员）；`SubjectUserSid`/`SubjectUserName` | 内置管理员组 SID 恒为 `S-1-5-32-544`（即使组被改名为中文或其他名字也不变）；用 SID 或 `TargetSid` 匹配比组名字符串可靠；对称事件 4733（移除成员）做回滚核查 |

### Kerberos 与 NTLM 凭据验证（4768 / 4769 / 4776）

| `<EVENT_ID>` | 含义与记录机器 | 关键 `EventData` 字段与含义 | 重点判据 / 陷阱 |
| --- | --- | --- | --- |
| 4768 | Kerberos TGT 申请（AS-REQ）— 域控 `Security` | `TargetUserName`/`TargetDomainName`（请求 TGT 的账户，常为 UPN 形态）；`TargetSid`（请求账户 SID）；`ServiceName`（通常为 `krbtgt`）；`TicketOptions`（十六进制标志位字符串）；`TicketEncryptionType`（十六进制：`0x12` = 18 AES256，`0x17` = 23 RC4-HMAC）；`PreAuthType`（预认证类型，`0` 无预认证、`2` 时间戳预认证，版本核对）；`Status`（十六进制：`0x0` 成功、`0x6` 主体未知、`0x18` 预认证失败、`0x12` 客户端被撤销/锁定、`0x25` 时钟偏差超限）；`IpAddress`/`IpPort` | `IpAddress` 常写成 IPv4-mapped IPv6（如 `::ffff:192.0.2.10`），与 Zeek/Suricata 的 `192.0.2.10` 直接等值比较会全部落空，需先归一化。`Status` 是十六进制字符串，后端若转十进制 `0x18` 变 `24`（规则写法核对后端映射） |
| 4769 | Kerberos 服务票据申请（TGS-REQ）— 域控 `Security` | `TargetUserName`（请求票据的用户名）；`TargetDomainName`；`TargetSid`（**请求用户**的 SID，注意 4769 这里也叫 `TargetSid`）；`ServiceName`（目标 SPN 服务类名或 SPN 标识，如 `MSSQLSvc`、`HOST`）；`ServiceSid`（服务账户 SID）；`TicketEncryptionType`（`0x17` RC4 / `0x12` AES256）；`TicketOptions`；`Status`（`0x0` 成功、`0x29` 服务主体未知，十进制 41）；`IpAddress`/`IpPort` | 判 Kerberoasting 时组合：`TicketEncryptionType='0x17'`、`ServiceName` 不是 `krbtgt` 且不是机器账户服务（机器账户 SPN 票据通常不强求 0x17），且 `Status='0x0'`；排除正常老应用使用 RC4 的基线 |
| 4776 | NTLM 凭据验证（域账户在域控；本地账户在本机 SAM） | `TargetUserName`（被验证账户名）；`TargetDomainName`；`Workstation`（**NTLM 客户端自报工作站名，注意键名是 `Workstation` 不是 `WorkstationName`**）；`ErrorCode`（十六进制：`0x0` 成功、`0xc000006a` 密码错误、`0xc0000064` 无此用户、`0xc0000234` 锁定、`0xc000006d` 凭据无效、`0xc0000071` 密码过期、`0xc0000072` 账户禁用）；`Status`（若 XML 有此键一并核对） | 域账户 4776 在 DC 上、字段里没有来源 IP（来源主机名仅自报 `Workstation`）；需要来源 IP 时结合 DC 4624（LogonType 3，`LogonProcessName` NTLM）或网络侧 Zeek `ntlm.log` / `smb` 日志 |

### SMB 共享与文件访问（5140 / 5145）

| `<EVENT_ID>` | 含义与记录机器 | 关键 `EventData` 字段与含义 | 重点判据 / 陷阱 |
| --- | --- | --- | --- |
| 5140 | 网络共享对象被访问（对共享建立访问）— 文件服务器/被访问机 | `SubjectUserSid`/`SubjectUserName`/`SubjectDomainName`/`SubjectLogonId`（访问者）；`IpAddress`/`IpPort`（客户端源 IP 与端口，来源 IP 比 4776 完整）；`ShareName`（格式常为 `\\*\ADMIN$`、`\\*\IPC$`、`\\*\C$` 或 `\\*\<SHARE>`，带 `\\*\` 前缀）；`ShareLocalPath`（共享本地路径，如 `C:\Windows`，`IPC$` 常为 `-`） | 用 `ShareName` 匹配盘符/管理共享建议 `endswith`（如 `ADMIN$`）或处理 `\\*\` 前缀；单次 SMB 连接可能只产生一次 5140 但大量文件读写 |
| 5145 | 详细文件共享访问检查（访问共享内具体文件/命名管道前检查权限）— 文件服务器/被访问机 | `SubjectUserSid`/`SubjectUserName`/`SubjectLogonId`；`IpAddress`/`IpPort`；`ShareName`（带 `\\*\` 前缀）；`RelativeTargetName`（相对共享根的目标路径或命名管道路径，如 `srvsvc`、`svcctl`、`winreg`、`lsarpc` 或目录内相对文件路径）；`AccessMask`（十六进制访问掩码，如 `0x1` 读数据、`0x2` 写数据、`0x80` 读属性、`0x120089` 常见读取组合——以权限位定义为准）；`Accesses`（可读权限名列表或 `%%4416` 类资源码） | `IPC$` + `RelativeTargetName` 为 `svcctl`/`srvsvc`/`atsvc` 常用于远程服务/任务管理枚举与执行，噪声大需结合来源与频率；跨语言规则优先匹配 `AccessMask` 十六进制位而非本地化的 `Accesses` 文本 |

库内相关卡片：[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[Windows 系统与应用事件字段表](Windows系统事件.md)、[Sysmon 事件类型表](Sysmon事件.md)、[跨源时间与主体对齐](跨源对齐.md)。

## 证据状态

文档核对：字段名与取值依据 Microsoft Learn 各事件参考页与 Windows 事件 XML 结构整理，查询命令按 `Get-WinEvent`/`wevtutil` 文档核对；未在真实靶场执行生成上述事件，示例 XML 与数值均为合成值。标「版本核对」的字段请在目标机用本文第 1 节命令核对后再写入自动规则。

## 来源与许可

- 来源：Microsoft Learn「Windows security auditing — Audit event reference」（Microsoft），入口 `https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/`；具体事件参考形如 `https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688`（库内 [既有 Sigma 片段说明](../../Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md) 亦引用该官方页），其余 `event-4624`、`event-4625`、`event-4648`、`event-4672`、`event-4697`、`event-4720`、`event-4726`、`event-4728`、`event-4732`、`event-4768`、`event-4769`、`event-4776`、`event-5140`、`event-5145` 同路径系列；版本 Windows Server 2016–2025 / Windows 10/11 现行文档；取得时间 2026-12-24；许可：Microsoft 文档 CC BY 4.0（以页面标注为准）；适用条件：字段随 OS 构建与语言包变化，规则引用前以目标机 XML 为准。
- 来源：Microsoft Learn `Get-WinEvent` 与 `wevtutil` 命令文档（Microsoft），`https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent`、`https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/wevtutil`；取得时间 2026-12-24；许可：CC BY 4.0（以页面标注为准）。
- 本文表格归纳、判据说明与查询脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）；引用的字段名与事件号属于操作系统接口事实，不主张第三方版权。
