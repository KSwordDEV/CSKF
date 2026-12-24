# Sysmon 事件类型表

适用系统与版本：Windows 10/11、Windows Server 2016–2025，Sysinternals Sysmon / Sysmon64 13.x–15.x（不同版本新增事件 ID 与字段略有差异） ｜ 权限与前提：Sysmon 已安装并运行（服务名常为 `Sysmon` 或 `Sysmon64`），本机读取 `Microsoft-Windows-Sysmon/Operational` 通常需管理员或事件日志读取委派权限；事件是否产生取决于安装时加载的配置 XML（`<RuleGroup>` 或经典 `onmatch` 规则） ｜ 完整命令：`Get-WinEvent -ListLog Microsoft-Windows-Sysmon/Operational`；`Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=<EVENT_ID>; StartTime=(Get-Date).AddHours(-1)}`；`sysmon64.exe -c`（管理员查询生效配置） ｜ 预期输出或字段样例：事件 1 含 `ProcessGuid`/`Image`/`CommandLine`/`ParentImage`；事件 3 含 `SourceIp`/`DestinationIp`/`DestinationPort`；事件 10 含 `GrantedAccess` 十六进制权限掩码 ｜ 失败或空结果判据：`IsEnabled=False` 或 Sysmon 服务未运行表示采集未工作；事件类型被配置排除、默认未开启（如部分配置下的 3、7、17、18）或日志滚动覆盖都会导致查不到 ｜ 对应事件与日志字段：通道 `Microsoft-Windows-Sysmon/Operational`，提供程序 `Microsoft-Windows-Sysmon`，`<EVENT_ID>` 覆盖 1/3/7/8/10/11/12/13/17/18/19/20/22，离线日志路径占位 `<LOG_PATH>` ｜ 来源与许可：Sysinternals Sysmon 官方文档，2026-12-24 取得，微软文档/工具版权；项目补写表格与命令 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- 产品：Microsoft Sysinternals Sysmon（32 位可执行文件 `sysmon.exe`、64 位 `sysmon64.exe`；实际安装的内核驱动与服务在 64 位系统常为 `Sysmon64`，事件查看器中提供程序统一显示为 `Microsoft-Windows-Sysmon`）。
- 日志通道：`Microsoft-Windows-Sysmon/Operational`（下表 `<EVENT_ID>` 均在此通道，不是 `Security` 通道；离线 EVTX 文件占位 `<LOG_PATH>`）。
- 版本差异：本文覆盖稳定的经典 ID 1、3、7、8、10、11、12、13、17、18、19、20、22。新增事件（如 23 FileDelete、24 ClipboardChange、25 ProcessTampering、26 FileDeleteDetected、255 Error）不在本表范围；不同版本字段会有增补（如较新版本的 22 含 `User`，1 含 `ParentProcessGuid`/`OriginalFileName` 等——后者早期版本即支持，具体以 `sysmon64 -c` 配置与 XML 为准）。

## 权限与前提

- Sysmon 必须以 SYSTEM/管理员权限安装为服务并在后台运行；仅复制 `Sysmon64.exe` 二进制到磁盘不产生任何事件。
- 配置方式两种形态：
  * 经典语法（`<EventFiltering>` 下直接放 `<ProcessCreate onmatch="include">` 等节点）：节点名即事件类别，`onmatch` 默认 `include`（白名单模式，只记录匹配的）或 `exclude`（黑名单模式，默认记录全部再排除匹配的）。
  * 模块化配置 `<RuleGroup name="..." groupRelation="and|or">`：组内规则与组间关系影响命中逻辑。排查「配了规则却不出事件」时，先导出当前生效配置（`sysmon64.exe -c`），不要只看磁盘上的原始 XML 文件（安装后文件可能被替换但未 `sysmon64 -c new.xml` 重载）。
- 哈希与命令行字段前提：`<HashAlgorithms>` 配置决定 `Hashes` 字段包含哪些算法（常见 `SHA256`、`MD5`、`SHA1`，`Hasht` 等不常见值不建议）；若配置 `<Hashes>` 为空或排除哈希，字段可能只有部分值。`CommandLine` 在 Sysmon 1 中默认随进程创建记录（不需要 Windows 4688 的那个 GPO），这是 Sysmon 1 相对 4688 的重要优势。
- 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<HOSTNAME>`、`<EVENT_ID>`、`<LOG_PATH>`、`<RULE_PATH>`（此处指配置 XML 或规则文件路径占位，注意与进程路径区分）。

## 完整命令

### 1. 检查 Sysmon 服务、驱动与日志通道状态

```powershell
# 服务状态与可执行路径（确认真实运行的是哪个二进制，防路径被替换或同名伪装服务）
Get-CimInstance Win32_Service -Filter "Name LIKE 'Sysmon%'" | Select-Object Name, State, StartMode, PathName, StartName

# 内核驱动加载状态
Get-CimInstance Win32_SystemDriver -Filter "Name LIKE 'Sysmon%'" | Select-Object Name, State, StartMode, PathName

# 日志通道是否启用、已记录条数、最大容量与最后写入时间
$log = Get-WinEvent -ListLog Microsoft-Windows-Sysmon/Operational
$log | Select-Object IsEnabled, RecordCount, MaximumSizeInBytes, LogMode, LastWriteTime
```

### 2. 导出当前生效的 Sysmon 过滤配置（只读）

```powershell
# 在 Sysmon64.exe 所在目录执行（若 PATH 中有 sysmon64 可直接调用）
& "<SYSMON_EXE_PATH>" -c
```

参数就地说明：`sysmon64.exe -c` 不带第二个参数是**只读打印当前生效配置**；`sysmon64.exe -c <RULE_PATH>` 才是**加载新配置并覆盖运行策略**（属写操作，不要在未授权主机执行）。`-c` 输出包含 SchemaVersion、HashAlgorithms 与各事件的过滤规则列表；没有出现在规则列表里的事件类别通常按默认开关状态处理。

### 3. 按事件 ID 抽取关键 EventData 字段为表格

```powershell
$ids = 1,3,7,8,10,11,12,13,17,18,19,20,22
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=$ids; StartTime=(Get-Date).AddHours(-2)} -ErrorAction Stop |
  ForEach-Object {
      $d = @{}
      ([xml]$_.ToXml()).Event.EventData.Data | ForEach-Object { $d[$_.Name] = [string]$_.'#text' }
      [pscustomobject]@{
          TimeUTC         = $_.TimeCreated.ToUniversalTime().ToString('o')
          EventID         = $_.Id
          Computer        = $_.MachineName
          ProcessGuid     = $d['ProcessGuid']
          ProcessId       = $d['ProcessId']
          Image           = $d['Image']
          CommandLine     = $d['CommandLine']
          ParentImage     = $d['ParentImage']
          TargetFilename  = $d['TargetFilename']
          TargetObject    = $d['TargetObject']
          DestinationIp   = $d['DestinationIp']
          DestinationPort = $d['DestinationPort']
          GrantedAccess   = $d['GrantedAccess']
          QueryName       = $d['QueryName']
      }
  } | Export-Csv -Path '<CSV_OUT_PATH>' -NoTypeInformation -Encoding UTF8
```

参数就地说明：`$d[$_.Name]` 只保留有名称的 `Data` 项（Sysmon EventData 全部为具名字段，这与部分 WinRM 无名 `<Data>` 事件不同）；导出 CSV 用 UTF8 编码便于跨平台 Python/Pandas 读取。离线 EVTX 副本将 `-FilterHashtable` 换成 `-Path '<LOG_PATH>' -FilterXPath "*[System[(EventID=1 or EventID=3 or EventID=10)]]"`。

### 4. 用 XPath 关联同一进程进程链（按 ProcessGuid，避免 PID 复用误配）

```powershell
$pguid = '<PROCESS_GUID>'   # 形如 {12345678-1234-1234-1234-123456789012} 的大括号 GUID
$xpath = "*[System[TimeCreated[timediff(@SystemTime) <= 3600000]]] and *[EventData[Data[@Name='ProcessGuid']='$pguid' or Data[@Name='ParentProcessGuid']='$pguid']]"
Get-WinEvent -LogName Microsoft-Windows-Sysmon/Operational -FilterXPath $xpath -ErrorAction Stop |
  Sort-Object TimeCreated | Select-Object TimeCreated, Id, @{n='Image';e={([xml]$_.ToXml()).Event.EventData.Data | Where-Object Name -eq 'Image' | ForEach-Object '#text'}} -First 30
```

参数就地说明：`TimeCreated` 范围必须先用查询限住（XPath 中先过时间，再做 `EventData` 扫描），否则在数十万条 Sysmon 事件全量扫描上耗时极长；`ProcessGuid` 字符串含大括号 `{}`，比较时必须带上原样的大括号。

## 预期输出或字段样例

### 1. 各事件类型字段、配置前提与默认开关表

「默认开关」列指 **Sysmon 不带自定义配置直接安装（默认内置过滤策略）** 的常见行为；企业一旦加载自定义配置 XML，`<... onmatch="...">` 的包含/排除规则会完全改变哪些记录产生，因此生产环境一律以 `sysmon64.exe -c` 导出结果为准。

| `<EVENT_ID>`（类别名） | 事件含义 | 默认开关（默认策略下典型状态） | 关键 `EventData` 字段（均为字符串，除注明外） | 字段含义与解析要点 |
| --- | --- | --- | --- | --- |
| **1**（`ProcessCreate`） | 进程创建（含父子进程链与哈希） | 默认开启（默认配置常排除部分已知良性父进程/子进程噪声） | `UtcTime`、`ProcessGuid`、`ProcessId`（十进制字符串）、`Image`、`CommandLine`、`CurrentDirectory`、`User`（`DOMAIN\user` 格式）、`LogonGuid`、`LogonId`、`TerminalSessionId`、`IntegrityLevel`（`Low`/`Medium`/`High`/`System` 等文本）、`Hashes`、`ParentProcessGuid`、`ParentProcessId`、`ParentImage`、`ParentCommandLine`；较新版本含 `OriginalFileName`、`Company`、`Description`、`Product` | `ProcessId` 在 Sysmon 中是**十进制**字符串（区别于 Security 4688 的十六进制 `NewProcessId`）；关联父子进程首选 `ProcessGuid == ParentProcessGuid`；`Hashes` 形如 `SHA256=...,MD5=...`（逗号分隔，按配置算法集变化） |
| **3**（`NetworkConnect`） | 网络连接（TCP/UDP 端点连接，TCP 握手/UDP 数据发起） | **默认配置下常关闭/大量排除**（Sysmon 官方默认策略为减少噪声对网络连接有专门过滤或未全量开启；自定义配置不声明 `NetworkConnect` 段则依 onmatch 默认策略）——**部署时必须显式确认** | `UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`User`、`Protocol`（`tcp`/`udp`）、`Initiated`（`true`/`false`：是否本端主动发起；服务端被动接受常为 `false`）、`SourceIsIpv6`、`SourceIp`、`SourcePort`（十进制字符串）、`SourceHostname`（若反向解析可用）、`DestinationIsIpv6`、`DestinationIp`、`DestinationPort`、`DestinationHostname`、`DestinationPortName` | `Initiated=true` 常用于判断本进程向外主动连出（C2/外联），`false` 表示入站接受连接；`SourceHostname`/`DestinationHostname` 来自本机 DNS 缓存或反向查找，CDN 共享 IP 反查名不可靠；UDP 无连接状态，高流量环境注意带宽与丢包 |
| **7**（`ImageLoad`） | 镜像（DLL/驱动模块）加载 | **默认关闭/默认策略下不广泛记录**（必须配置 `<ImageLoad>` 规则才高产，官方默认配置通常含针对性排除或不全量采集） | `UtcTime`、`ProcessGuid`、`ProcessId`、`Image`（加载模块的**宿主进程**路径）、`ImageLoaded`（**被加载的 DLL/驱动文件**完整路径，注意与 `Image` 区分）、`FileVersion`、`Description`、`Product`、`Company`、`OriginalFileName`、`Hashes`、`Signed`（`true`/`false`）、`Signature`（签名者主体名）、`SignatureStatus`（如 `Valid` 或验证失败状态文本） | 最容易写反的字段：被加载 DLL 路径是 `ImageLoaded` 不是 `Image`；`Signed=true` 且 `SignatureStatus=Valid` 代表签名校验通过，不证明加载行为本身安全（白加黑可加载带有效签名的干净文件旁的恶意 DLL 需看路径） |
| **8**（`CreateRemoteThread`） | 进程 A 在进程 B 中创建远程线程 | 默认开启（默认配置常排除部分浏览器/诊断工具噪声） | `UtcTime`、`SourceProcessGuid`、`SourceProcessId`、`SourceImage`、`SourceUser`、`TargetProcessGuid`、`TargetProcessId`、`TargetImage`、`TargetUser`、 `NewThreadId`（十进制字符串）、`StartAddress`、`StartModule`（起始地址所属模块路径，可为空/`-` 表示无模块内存）、`StartFunction` | 注入检测核心事件。`Source*` 是执行注入的进程，`Target*` 是被注入的目标进程（如 LSASS、浏览器或系统进程）。`StartModule` 为空且 `StartAddress` 非零常对应未落盘内存页代码，但也见于 JIT/.NET 正常行为 |
| **10**（`ProcessAccess`） | 进程句柄访问请求（`OpenProcess` 等请求句柄访问权限） | 默认开启（默认配置通常针对 LSASS 和敏感调用有专门 include/exclude 规则） | `UtcTime`、`SourceProcessGuid`、`SourceProcessId`、`SourceImage`、`SourceUser`、`TargetProcessGuid`、`TargetProcessId`、`TargetImage`、`TargetUser`、`GrantedAccess`（十六进制权限掩码字符串，如 `0x1010`、`0x1410`、`0x1fffff`、`0x143a` 等）、`CallTrace`（调用栈模块+偏移字符串，用换行/空格分隔的栈回溯文本） | 访问 LSASS（`TargetImage` 以 `\lsass.exe` 结尾）且 `GrantedAccess` 含 `0x10`（VM_READ）/`0x20`（VM_WRITE）等位时常用于凭据读取检测。常见掩码参考：`0x1fffff` PROCESS_ALL_ACCESS（高噪声，系统调试/杀软也常见）、`0x1410`/`0x1010` 等组合需结合 `SourceImage` 白名单调优；`CallTrace` 中未签名或陌生模块路径可辅助排序 |
| **11**（`FileCreate`） | 文件创建或覆盖写（文件内容被写入创建） | 默认开启（默认配置通常限定在 Startup、Temp、Users 下载/桌面等敏感目录以控量） | `UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetFilename`（**被创建/写入文件的完整路径**）、`CreationUtcTime`（该文件当前记录的创建时间——注意覆盖已有文件时 `CreationUtcTime` 可能保留原文件创建时间，不一定等于 `UtcTime`）、`User`（较新版本含） | `Image` 是写文件的进程，`TargetFilename` 是产物路径；`CreationUtcTime` 与 `UtcTime` 差异可用于识别对已有文件覆盖写入或时间戳伪造后的线索，不要直接把 `CreationUtcTime` 当事件发生时间排序 |
| **12**（`RegistryEvent` 子类型对象增删改名） | 注册表键创建、删除或重命名 | 默认开启（默认配置常包含 Run/RunOnce、Services、Explorer 等持久化关键路径 include 规则） | `EventType`（取值文本：`CreateKey`、`DeleteKey` 或 `RenameKey`）、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetObject`（**完整注册表键路径**，如 `HKLM\SOFTWARE\...\Run` 或重命名时包含目标名，以实际记录格式为准）、`User`（部分版本/配置含） | `TargetObject` 在对象重命名时的具体目标命名格式以 XML 为准；`Image` 是发起操作的进程，常需结合 13（具体值写入）看启动项内容 |
| **13**（`RegistryEvent` SetValue） | 注册表值写入/修改（SetValue） | 默认开启（依赖注册表过滤规则覆盖目标键路径） | `EventType`（固定 `SetValue`）、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetObject`（**完整值路径**：键路径 + 值名，如 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Updater`；默认值的值名常为 `(Default)` 或空格式）、`Details`（**写入的值内容**及类型信息文本，如 `REG_SZ: ...` 或 `REG_DWORD: 0x...` / 二进制摘要）、`User` | 与 12 区分：12 看键的创建/删除，13 看键下某个值的写入；判断 Run 键持久化主要看 13 且 `TargetObject` 以 `\Run\` 或 `\RunOnce\` 路径段包含匹配，`Details` 中的命令行前缀含 `REG_SZ: ` 需剥离或直接用 `contains` |
| **17**（`PipeEvent` Pipe Created） | 命名管道被创建（服务端创建管道端点） | **默认关闭/需显式配置 `PipeEvent`**（管道事件为 Sysmon 10 引入，默认策略通常未广泛开启） | `EventType`（如 `CreatedPipe` 或固定类型文本，以 XML 为准）、`UtcTime`、`ProcessGuid`、`ProcessId`、`PipeName`（管道名称，如 `\SomePipe` 或 `\\.\pipe\...` 形态，按实际记录核对）、`Image`、`User`（部分版本含） | 管道名常见于横向移动（如 SMB `svcctl` 远程服务通信、C2 框架默认管道名或随机管道名）；不要把管道名清单写死为单一已知家族字符串，随机/动态命名比例高 |
| **18**（`PipeEvent` Pipe Connected） | 命名管道建立连接（客户端连上管道） | **默认关闭/需显式配置 `PipeEvent`** | `EventType`（连接类型文本，以 XML 为准）、`UtcTime`、`ProcessGuid`、`ProcessId`、`PipeName`、`Image`、`User` | 17/18 配合可观察谁创建管道、谁连接管道（如本机进程通过管道与提权服务交互）；管道事件只在配置包含管道过滤条件时产生，默认装机查不到属常见现象 |
| **19**（`WmiEvent` Filter） | WMI 事件筛选器（Filter）活动 | 默认策略常启用 WMI 永久订阅监控（19/20/21），但受配置过滤影响 | `EventType`（如 `WmiFilterEvent` 或操作类别文本，以 XML 核对）、`Operation`（`Created`、`Modified`、`Deleted` 等操作文本）、`User`（操作账户）、`Filter`（筛选器名称/标识，具体格式按版本 XML 核对）、`Query`（**WQL 查询语句**，如 `SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_PerfFormattedData_...'`） | 恶意永久订阅三件套之一：Filter 决定「何时触发」（定时器 `__IntervalTimerInstruction` 或事件查询）。WMI 活动本身也可用系统日志/Security 日志或 WMI-Activity Operational 交叉印证（见 [Windows 系统与应用事件字段表](Windows系统事件.md)） |
| **20**（`WmiEvent` Consumer） | WMI 事件消费者（Consumer）活动 | 默认策略常开启（受配置过滤） | `EventType`（WMI 消费者事件类型文本）、`Operation`（`Created`/`Modified`/`Deleted`）、`User`、`Consumer`（消费者名称）、`Type`（消费者类型：`CommandLineEventConsumer` 或 `ActiveScriptEventConsumer` 等）、`Destination`（**执行载荷**：命令行字符串或脚本正文） | 重点看 `Type` 为 `CommandLineEventConsumer` 时的 `Destination`（命令行）或 `ActiveScriptEventConsumer` 时的脚本内容（如 VBScript/JScript）；`CommandLineEventConsumer` 执行命令不一定立即产生 Sysmon 1（取决于 WMI 宿主 `WmiPrvSE.exe` 何时拉起子进程，拉起时 1 的父进程通常是 `WmiPrvSE.exe`） |
| **22**（`DNSEvent`） | 进程发起的 DNS 查询 | 默认策略通常开启（Sysmon 8+ 提供 DNS 查询记录，具体以 `sysmon64 -c` 为准） | `ProcessGuid`、`ProcessId`、`QueryName`（**查询域名**）、`QueryStatus`（查询返回状态码字符串，十进制形式如 `0` 成功、`9003` 对应 DNS 名称不存在 RCODE 3、`10054` 等套接字错误码，按实际值核对）、`QueryResults`（解析结果拼接字符串，形如 `type: 5 <CNAME>;;type: 1 <IP>;;` 或失败时 `-`/空文本）、`Image`（发起查询的进程路径）、`UtcTime`；较新版本含 `User` | 关联网络日志最强点：`QueryName` + `Image` 能把域名解析直接归到具体进程（Zeek/Suricata 只能看到 IP/机器，看不到发起进程）。`QueryResults` 含多条 `type: N` 记录且以 `;;` 分隔，解析 IP 建议按分隔符切分后匹配 `type: 1`（A）或 `type: 28`（AAAA）段；`QueryName` 常带末尾点（FQDN 根点，如 `example.com.`），与 `dns.log` 比对时注意是否有点后缀 |

### 2. 合成事件 1 XML 片段样例

```xml
<EventData>
  <Data Name="RuleName">-</Data>
  <Data Name="UtcTime">2026-12-24 08:10:05.123</Data>
  <Data Name="ProcessGuid">{8f3a2b10-1111-2222-3333-444455556666}</Data>
  <Data Name="ProcessId">5124</Data>
  <Data Name="Image">C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe</Data>
  <Data Name="CommandLine">powershell.exe -NoProfile -Command Write-Output '&lt;SYNTH_MARKER&gt;'</Data>
  <Data Name="CurrentDirectory">C:\Windows\system32\</Data>
  <Data Name="User">&lt;DOMAIN&gt;\&lt;USER&gt;</Data>
  <Data Name="Hashes">SHA256=9F86D081884C7D659A2FEAA0C55AD015A3BF4F1B2B0B822CD15D6C15B0F00A08,MD5=&lt;MD5_HEX&gt;</Data>
  <Data Name="ParentProcessGuid">{8f3a2b10-0000-1111-2222-333344445555}</Data>
  <Data Name="ParentProcessId">4012</Data>
  <Data Name="ParentImage">C:\Windows\System32\cmd.exe</Data>
  <Data Name="ParentCommandLine">cmd.exe /c synth-launcher</Data>
</EventData>
```

## 失败或空结果判据

- 通道不存在或 `IsEnabled=False`：Sysmon 未安装/已卸载，或通道被组策略/脚本禁用。检查 `Get-CimInstance Win32_Service -Filter "Name LIKE 'Sysmon%'"` 服务是否存在且 `State='Running'`；服务已停或被删驱动时需安全管理员介入（主机可能已遭对抗性卸载）。
- 通道正常写入（`RecordCount` 增长），但指定 `<EVENT_ID>` 查不到：
  1. 配置未开启该类别：导出 `sysmon64.exe -c` 确认该类别是否在配置中、是 `include` 还是 `exclude`。例如 `<NetworkConnect onmatch="exclude">` 里只写了 `ICMP` 以外的少量排除项仍会产生大量 TCP 连接；反之如果配置完全没有 `<NetworkConnect>` 段且模式为 include，则可能一条都不产生。
  2. 被规则排除：很多默认/社区配置（如 SwiftOnSecurity、Olaf 等公开基线）会排除大量系统进程、浏览器或常用端口，特定行为恰好命中排除条件。
  3. 日志滚动覆盖：Sysmon 在进程/网络繁忙主机上每小时可产生数十万条，默认通道大小（常见约 64 MB 或部署自定义值）可能只能保留十几分钟到几小时。检查 `Get-WinEvent -LogName Microsoft-Windows-Sysmon/Operational -Oldest -MaxEvents 1` 的最旧时间与 `LogMode`（`Circular` 循环覆盖）。若事发时间早于最旧事件时间，是**保留期不足导致的覆盖**，不是事件没发生。
  4. 采集/转发端过滤：SIEM 的 XML 过滤（WEF XPath 订阅或 agent 配置）可能只订阅了部分 ID，本机 EVTX 有而 SIEM 无——对比本机 `Get-WinEvent` 与 SIEM 查询结果即可定位缺失环节。详见 [事件缺失的判据](事件缺失判据.md)。
- 字段缺失或为 `-`：`DestinationHostname` 无 PTR 记录时为空或 `-`；`Hashes` 因文件无法读取或哈希算法未启用可能只有部分算法；`QueryResults` 在解析失败时无 IP；`StartModule` 对非模块内存起始地址常为空。空字段与「字段键不存在」要区分（前者事件存在但值为空，后者版本/类别不符）。

## 对应事件与日志字段

- 日志通道：`<LOG_CHANNEL>` = `Microsoft-Windows-Sysmon/Operational`；XML 中 `<Provider Name="Microsoft-Windows-Sysmon">`，`<EventID>` 对应本表 `<EVENT_ID>`（整数 1/3/7/8/10/11/12/13/17/18/19/20/22）。离线文件占位 `<LOG_PATH>`。
- 核心关联键：
  * `ProcessGuid` + `Computer`（或 `MachineName`）：跨 Sysmon 事件 ID 追踪同一进程（例如 1 → 11 落盘 → 3 外联 → 22 域名查询）。同一进程发起的不同动作共享同一个 `ProcessGuid`；父进程通过子事件的 `ParentProcessGuid` 挂接。
  * `ProcessId`（十进制）+ 短时间窗：用于与 Windows 安全日志 4688（`NewProcessId` 为十六进制需转换）、4688 `ProcessId`（父进程十六进制）或 Windows 系统 5857/5858 中的客户端 PID 粗对齐；**禁止**跨长时间窗只用 PID 关联（Windows PID 会复用）。
  * 网络五元组 + 时间窗：Sysmon 3（`SourceIp`/`SourcePort`/`DestinationIp`/`DestinationPort`/`Protocol`）与 Zeek `conn.log`（`id.orig_h`/`id.orig_p`/`id.resp_h`/`id.resp_p`/`proto`，注意发起方 `Initiated` 与 Zeek 方向判定差异）或 Suricata EVE（`src_ip`/`src_port`/`dest_ip`/`dest_port`）关联，方法见 [跨源时间与主体对齐](跨源对齐.md)。
  * 域名关联：Sysmon 22 `QueryName` ↔ Zeek `dns.log` `query` ↔ Windows 安全日志不涉及 DNS（需 Sysmon 22 或 DNS Server 468/7700 系列日志）。
- 库内联动参考：[用主机与 ProcessGuid 关联离线 Sysmon 进程及文件事件](../../基础与实践/用主机与%20ProcessGuid%20关联离线%20Sysmon%20进程及文件事件.md)、[Windows 安全事件字段表](Windows安全事件.md)。

## 证据状态

文档核对：事件字段名、含义与默认策略行为依据 Sysinternals Sysmon 官方文档与常见默认配置行为整理；命令按 PowerShell/`sysmon64` 文档核对。未在本机安装或运行 Sysmon 生成实测日志，文中 XML 与 `ProcessGuid`、哈希均为合成示例（示例中的 SHA-256 字符串仅为常见空串测试向量示意，非真实样本哈希结论）。

## 来源与许可

- 来源：Microsoft Learn / Sysinternals「Sysmon - Sysinternals」（Microsoft），`https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon`；版本 Sysmon 13.x–15.x 现行文档；取得时间 2026-12-24；许可：Sysinternals 工具受 Sysinternals Software License 约束，Microsoft 文档部分遵循页面标注的文档许可（常见 CC BY 4.0）；适用条件：事件 ID、字段与默认规则随 Sysmon 版本和部署配置变化，生产判读以目标主机 `sysmon64 -c` 与实际 XML 为准。
- 来源：Microsoft Learn `Get-WinEvent` cmdlet 文档（Microsoft），`https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent`；取得时间 2026-12-24；许可：CC BY 4.0（以页面标注为准）。
- 本文事件字段对照表、判据与 PowerShell 查询脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
