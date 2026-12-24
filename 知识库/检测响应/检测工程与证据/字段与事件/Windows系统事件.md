# Windows 系统与应用事件字段表

适用系统与版本：Windows 10/11、Windows Server 2016–2025 的 `System`、`Microsoft-Windows-WMI-Activity/Operational`、`Microsoft-Windows-TaskScheduler/Operational`、`Microsoft-Windows-WinRM/Operational`、`Microsoft-Windows-PowerShell/Operational`、`Windows PowerShell`、`Microsoft-Windows-AMSI/Operational` 通道 ｜ 权限与前提：多数 Operational 通道本地标准用户可读部分事件，但远程读取、读取完整脚本块或取证 EVTX 通常需管理员；WMI/PowerShell/WinRM/TaskScheduler 详细日志需对应通道启用（默认部分开启、部分需 GPO） ｜ 完整命令：`Get-WinEvent -ListLog <LOG_CHANNEL>` 查启用状态与记录数；`Get-WinEvent -FilterHashtable @{LogName='<LOG_CHANNEL>'; Id=<EVENT_ID>}` 配合 `ToXml()` 提取 `EventData` ｜ 预期输出或字段样例：System 7045 含 `ServiceName`/`ImagePath`/`AccountName`；PowerShell 4104 含 `ScriptBlockText`/`ScriptBlockId`/`MessageNumber`/`MessageTotal` ｜ 失败或空结果判据：`IsEnabled=False` 时通道无新事件；长脚本块被拆成多条同 `ScriptBlockId` 事件，单取一条会截断正文；AMSI 通道在旧版 Windows 上不存在或字段随版本变化 ｜ 对应事件与日志字段：事件 ID 7045/7034/7036（System）、106/140/141/200/201（TaskScheduler）、4103/4104（PowerShell Operational）、1101 等（AMSI，版本核对），`<LOG_PATH>` 为 EVTX 占位路径 ｜ 来源与许可：Microsoft Learn 官方日志与 cmdlet 文档，2026-12-24 取得，CC BY 4.0（以页面标注为准）；项目补写部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

| 通道全名（`LogName` 参数值） | 提供程序名（XML `Provider/@Name`） | 默认状态与版本说明 | 典型内容 |
| --- | --- | --- | --- |
| `System` | `Service Control Manager` | Windows 全版本默认开启，常规服务事件默认记录 | 7045 服务安装、7036 服务启停状态切换、7034 服务异常终止 |
| `Microsoft-Windows-WMI-Activity/Operational` | `Microsoft-Windows-WMI-Activity` | Windows 10/Server 2016+ 默认通常启用（以 `IsEnabled` 为准） | 5857/5858/5859/5860 等 WMI 活动、查询与永久订阅错误/状态记录 |
| `Microsoft-Windows-TaskScheduler/Operational` | `Microsoft-Windows-TaskScheduler` | Windows 默认启用 | 106 注册任务、140 更新任务、141 删除任务、200 动作启动、201 动作完成、100/102 任务启动/完成 |
| `Microsoft-Windows-WinRM/Operational` | `Microsoft-Windows-WinRM` | WinRM 服务运行时有事件；日志通道本身默认可用 | WinRM 连接、认证、Shell 创建/释放等（常见 91 等 ID，字段与 ID 按目标 XML 核对） |
| `Microsoft-Windows-PowerShell/Operational` | `Microsoft-Windows-PowerShell` | 通道默认存在；4103 模块日志与 4104 脚本块日志需 GPO 开启 | 4103 模块/命令执行记录、4104 脚本块内容、4105/4106 脚本块执行起止上下文 |
| `Windows PowerShell` | `PowerShell` | 默认启用（经典 PowerShell 引擎日志） | 400 引擎状态启动/可用、600 提供程序启动等，含宿主进程与版本线索 |
| `Microsoft-Windows-AMSI/Operational` | `Microsoft-Windows-AMSI` | 仅在支持 AMSI 且日志提供程序已注册的 Windows 构建中存在；旧版 Win10/Server 2016 可能无此通道或长期无事件 | 1101 等 AMSI 扫描/内容检测事件（字段随 Windows 构建变化，必须以 XML 核对） |

安全日志中的任务创建/修改事件（4698/4702，含 `TaskName` 与 `TaskContent` XML 任务定义）属于 `Security` 通道并需开启 `Audit Other Object Access Events`；本表聚焦 Operational/System 通道，两者常配合使用。跨通道通用占位符：`<HOSTNAME>`、`<USER>`、`<DOMAIN>`、`<TARGET_IP>`、`<EVENT_ID>`、`<LOG_CHANNEL>`、`<LOG_PATH>`（离线 `.evtx` 文件路径占位）。

## 权限与前提

- 权限：`System` 日志本地用户可读；Operational 通道多可读，但读取完整 PowerShell 4104 内容、远程 `Get-WinEvent -ComputerName <HOSTNAME>` 以及从离线路径读取被占用 EVTX 建议用本地管理员 PowerShell 会话。
- 通道启用与容量：`IsEnabled=False` 的通道不记录任何新事件（可用 `Get-WinEvent -ListLog <LOG_CHANNEL> | Set-ItemProperty -Name IsEnabled -Value $true` 开启，但这属于系统配置变更，本卡只做只读核查，变更须在授权窗口执行）。
- GPO 日志前提：
  * PowerShell 4104：计算机配置 → 管理模板 → Windows 组件 → Windows PowerShell →「启用 PowerShell 脚本块日志记录」（可选勾选「启用 PowerShell 脚本块的调用堆栈日志记录」）。对应注册表 `HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging` 下 `EnableScriptBlockLogging=1`。开启后进程内脚本块默认记录（敏感信息如明文密码可能进入日志，注意访问控制）。
  * PowerShell 4103：「启用模块日志记录」（注册表 `ModuleLogging` 下 `EnableModuleLogging=1` 且指定模块名 `ModuleNames`）；未配模块名时即使开关存在也可能不产出预期记录。
  * 命令行参数记录（PowerShell 400/4103 上下文中的宿主命令行）：另依赖进程创建审计命令行开关，不能默认假定。
- 语言与 `param1` 现象：非微软自定义 Provider 或使用旧式消息模板的事件，有时在 `EventData` 中以无名 `<Data>` 或 `param1`/`param2` 形式给出参数（如 7034/7036、部分 WinRM 事件）。不要假设渲染后的中文/英文 `Message` 字段位置与 XML `Data` 顺序一致——规则匹配应读 `EventData` 键或按 XML 顺序核对后的索引。

## 完整命令

### 1. 列出目标通道启用状态、记录数与容量

```powershell
$channels = @(
  'System',
  'Microsoft-Windows-WMI-Activity/Operational',
  'Microsoft-Windows-TaskScheduler/Operational',
  'Microsoft-Windows-WinRM/Operational',
  'Microsoft-Windows-PowerShell/Operational',
  'Windows PowerShell',
  'Microsoft-Windows-AMSI/Operational'
)
$channelStatus = foreach ($ch in $channels) {
    $log = Get-WinEvent -ListLog $ch -ErrorAction SilentlyContinue
    if ($log) {
        [pscustomobject]@{
            Channel      = $ch
            Exists       = $true
            IsEnabled    = $log.IsEnabled
            RecordCount  = $log.RecordCount
            MaxSizeMB    = [math]::Round($log.MaximumSizeInBytes / 1MB, 1)
            LogMode      = $log.LogMode
            LastWriteUTC = $log.LastWriteTime.ToUniversalTime().ToString('s')
        }
    } else {
        [pscustomobject]@{ Channel = $ch; Exists = $false; IsEnabled = $null; RecordCount = $null; MaxSizeMB = $null; LogMode = $null; LastWriteUTC = $null }
    }
}
$channelStatus | Format-Table -AutoSize
```

参数就地说明：`Get-WinEvent -ListLog` 返回 `EventLogConfiguration` 对象，只有查询该对象（或读取一条事件）后 `RecordCount` 等属性才完整填充；`RecordCount` 为 `$null` 通常表示通道未启用或没有记录，而不一定是查询失败。`LastWriteUTC` 可判断该通道最近是否仍在写入心跳。

### 2. 按通道与事件 ID 导出原始 XML 字段名/值对（含无名 Data 的序号回退）

```powershell
function Get-EventDataPairs {
    param([string]$LogName, [int[]]$Id, [int]$MaxEvents = 10, [string]$EvtxPath)
    $params = @{ MaxEvents = $MaxEvents; ErrorAction = 'Stop' }
    if ($EvtxPath) {
        $params.Path = $EvtxPath
        $params.FilterXPath = "*[System[($($Id | ForEach-Object { "EventID=$_" }) -join ' or ')]]"
    } else {
        $params.FilterHashtable = @{ LogName = $LogName; Id = $Id }
    }
    Get-WinEvent @params | ForEach-Object {
        $ev = $_
        $xml = [xml]$ev.ToXml()
        $i = 0
        foreach ($d in $xml.Event.EventData.Data) {
            $i++
            [pscustomobject]@{
                TimeCreatedUTC = $ev.TimeCreated.ToUniversalTime().ToString('o')
                EventID        = $ev.Id
                KeyName        = $(if ($d.Name) { $d.Name } else { "<Data#$i>" })
                Value          = [string]$d.'#text'
            }
        }
    }
}

# 用法示例：System 7045/7034/7036
Get-EventDataPairs -LogName 'System' -Id 7045,7034,7036 -MaxEvents 5
# 离线 EVTX 副本（占位）：Get-EventDataPairs -EvtxPath '<LOG_PATH>' -Id 4104 -MaxEvents 5
```

参数就地说明：`FilterXPath` 用 `or` 拼接多个 ID 时外层套 `System[...]` 确保 XPath 语法正确；对无 `Name` 属性的 `<Data>` 用 `<Data#序号>` 回退标记，避免无名参数在哈希表中互相覆盖。

### 3. 按 `ScriptBlockId` 拼接完整 4104 脚本块（解决多段截断）

```powershell
# 4104 长脚本会拆成 MessageNumber=1..MessageTotal 多条记录，必须按 ScriptBlockId 聚合排序
$records = Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-PowerShell/Operational'; Id=4104; StartTime=(Get-Date).AddHours(-4)} -ErrorAction Stop |
    ForEach-Object {
        $d = @{}
        ([xml]$_.ToXml()).Event.EventData.Data | ForEach-Object { $d[$_.Name] = [string]$_.'#text' }
        [pscustomobject]@{
            TimeCreatedUTC = $_.TimeCreated.ToUniversalTime()
            ScriptBlockId  = $d['ScriptBlockId']
            MessageNumber  = [int]$d['MessageNumber']
            MessageTotal   = [int]$d['MessageTotal']
            ScriptBlockText= $d['ScriptBlockText']
            Path           = $d['Path']
        }
    }
$records | Group-Object ScriptBlockId | ForEach-Object {
    $g = $_.Group | Sort-Object MessageNumber
    [pscustomobject]@{
        ScriptBlockId = $_.Name
        Parts         = $g.Count
        ExpectedTotal = $g[0].MessageTotal
        Complete      = ($g.Count -eq $g[0].MessageTotal -and $g[-1].MessageNumber -eq $g[0].MessageTotal)
        FirstTimeUTC  = $g[0].TimeCreatedUTC.ToString('o')
        Path          = $g[0].Path
        FullText      = ($g.ScriptBlockText -join '')
    }
} | Where-Object { -not $_.Complete }   # 仅列出分片不完整（可能部分日志丢失/被覆盖）的脚本块
```

参数就地说明：`ScriptBlockId` 是单个脚本块执行的 GUID，同一脚本块的所有 4104 分片共享该值；`MessageNumber` 从 1 递增到 `MessageTotal`；缺失分片会导致 `Complete=False`，长脚本跨日志滚动边界时分片最容易不全。

### 4. 只读检查 PowerShell 脚本块/模块日志 GPO 注册表

```powershell
Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging' -ErrorAction SilentlyContinue
Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging' -ErrorAction SilentlyContinue
Get-ChildItem 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ModuleLogging\ModuleNames' -ErrorAction SilentlyContinue
```

参数就地说明：查询 `Policies` 键下的配置反映组策略生效值（而不是本地未应用模板）；无输出表示对应 GPO 未配置，此时 4103 很可能为空、4104 只在手动调用 `Set-PSReadlineOption` 之外的会话默认策略或仅部分敏感签名场景下记录（默认策略下部分 PowerShell 版本仅对含特征字符/内置敏感命令的脚本块自动记录——不要假定未开 GPO 时 4104 覆盖全部脚本）。

## 预期输出或字段样例

### 1. 各事件关键字段与含义（XML `EventData` 为准）

| 通道 / `<EVENT_ID>` | 含义 | 关键字段与类型 | 字段语义与陷阱 |
| --- | --- | --- | --- |
| `System` / **7045**（提供程序 `Service Control Manager`） | 服务安装成功 | `ServiceName`（服务内部名）；`ImagePath`（服务二进制完整路径及启动参数，可含未加引号路径）；`ServiceType`（如 `0x10` own process、`0x20` share process，具体字符串形态按 XML 核对）；`StartType`（`0x0` boot、`0x1` system、`0x2` auto、`0x3` demand、`0x4` disabled 等十六进制字符串或数值形态）；`AccountName`（运行账户，如 `LocalSystem` 或 `.\<USER>`/`<DOMAIN>\<USER>`） | `ImagePath` 不是单纯文件路径，可能含 `cmd.exe /c ...`、参数或尾部空格；判断可执行文件路径需先剥离参数。与 Security 4697 字段名不同（4697 用 `ServiceFileName`/`ServiceStartType`） |
| `System` / **7036** | 服务进入运行/停止状态（含部分控制状态） | 常见 `param1`（服务显示名/名称参数，按本机 XML 核对键名）、`param2`（状态文本，如 `running`/`stopped`，部分构建给参数文本） | `param2` 在英文系统为 `running`/`stopped`，非英文本地化系统或资源解析后可能为本地语言状态词；海量正常启停事件（Windows Update、遥测服务），不适合单独做高置信告警 |
| `System` / **7034** | 服务意外终止（崩溃类） | 服务名称参数（常见为无名 `<Data>` 或 `param1`）及终止计数参数（部分版本 XML 含 `<Data>` 序号 1/2，第 2 个参数为异常终止次数或附加标志，以本机 XML 核对） | 用于辅助定位蓝屏外服务崩溃后自动重启；无崩溃栈信息，不能从 7034 单独判断是攻击杀进程还是软件缺陷。终止恶意进程、EDR 服务崩溃也可出现 7034 |
| `WMI-Activity/Operational` / **5857** | WMI Provider 操作执行记录 | 常见字段：`Provider`（提供程序类/名）、`Operation`（操作描述文本，常含类名与方法/查询片段，如 `Start IWbemServices::ExecQuery - root\cimv2 : SELECT ...`）、`ResultCode`（`0x0` 成功或 `0x8004xxxx` HRESULT 错误码，字符串形态按版本核对）、`PossibleCause`（结果说明/错误文本）、`ClientMachine`（部分版本存在） | `Operation` 是结构化摘要与原始 WQL 混合文本，匹配 WQL 内容用 `contains` 并注意大小写不敏感默认；`ResultCode` 十六进制字符串，失败常见 `0x80041003`（Access Denied）等 WMI HRESULT |
| `WMI-Activity/Operational` / **5858** | WMI 活动结果/错误与客户端信息记录 | 常见字段：`Operation`（含 `ClientMachine`/`ClientProcessId`/命名空间等内嵌文本或参数）、`ResultCode`（如 `0x0` 成功）、`PossibleCause`、`User`（执行 WMI 操作的用户上下文，版本核对） | 5858 在 WMI 错误与正常完成路径都可能出现，**不要只凭 5858 存在判异常**；需结合 `ResultCode` 非 `0x0` 和 `Operation` 内容筛选。无名 `<Data>` 时按序号核对 |
| `WMI-Activity/Operational` / **5859 / 5860** | WMI 永久事件订阅相关活动（筛选器/消费者注册或事件投递相关，ID 与版本语义以 XML 描述核对） | 常见可检索字段：`NamespaceName`（命名空间，如 `root\subscription`）、`Query`（WQL 筛选查询文本，如 `SELECT * FROM __InstanceModificationEvent ...`）、`ConsumerName`/`Consumer`（消费者名）、`Operation`/`ResultCode`/`User`（按版本核对） | 写检测前必须用第 2 节 `Get-EventDataPairs` 在本机导出 5859/5860 的实际键名（不同 Windows 版本字段命名差异明显）；并配合 Security 日志 WMI 订阅监控或 Sysmon 19/20/21（见 [Sysmon 事件类型表](Sysmon事件.md)）交叉确认永久订阅三要素（Filter、Consumer、Binding） |
| `TaskScheduler/Operational` / **106** | 任务已注册 | `TaskName`（任务路径，如 `\Microsoft\Windows\...` 或 `\EvilTask`）、`UserName`（注册上下文账户，字段名以 XML 核对） | 大量第三方安装程序创建正常任务；关注非微软路径根下任务、任务名伪装系统名（如 `UpdateHelper`）及配合 200 事件看实际执行二进制 |
| `TaskScheduler/Operational` / **140 / 141** | 任务被更新 / 删除 | `TaskName`、相关用户/操作字段（以 XML 为准） | 更新已存在任务（140）常见于任务劫持持久化；141 删除后清理痕迹，需结合任务执行前后的进程链 |
| `TaskScheduler/Operational` / **200 / 201** | 计划任务动作已启动 / 动作已完成 | 200：`TaskName`（任务全路径）、`ActionName`（**实际执行动作的可执行路径或 COM handler 名称**，字段名 `ActionName` 是重点）、`TaskInstanceId`（本次任务实例 GUID）；201：`TaskName`、`TaskInstanceId`、`ResultCode`（返回码整数或字符串，0 为成功，非 0 如 `2147942402` 等 HRESULT/十进制退出码） | 用 `TaskInstanceId` 把同一任务的一次运行中的 200（启动）与 201（完成）配对；200 的 `ActionName` 可直接关联同一时刻 4688/Sysmon 1 的新进程；`ResultCode` 为 0 表示动作进程退出码为 0，不代表动作内容合法 |
| `TaskScheduler/Operational` / **100 / 102** | 任务启动 / 任务完成（任务实例整体粒度） | `TaskName`、`TaskInstanceId`（及返回/状态字段按 XML） | 一个任务有多个动作时，一个实例（100/102）可对应多个动作事件（200/201） |
| `WinRM/Operational` / **91** 等（常见 Shell 创建/会话活动事件） | 远程 WinRM/PowerShell Remoting Shell 创建或连接活动 | 常见可检索字段：`Connection`（连接地址/主机信息字符串）、`ShellId`（Shell GUID）、`UserName`/`User`（部分版本存在）、以及无名 `<Data>` 参数 | WinRM Operational 不同事件常使用**无名 `<Data>` 列表**，键名不可假设；写规则前务必运行第 2 节命令导出实际 XML 顺序。建议同时采集安全日志 4624（LogonType 3，源 IP）与 PowerShell 4104 补齐远端命令内容 |
| `PowerShell/Operational` / **4103** | 模块/命令调用日志 | `ContextInfo`（包含 `UserId=<DOMAIN>\<USER>; HostName=<HOSTNAME>; ...; HostApplication=<命令行>; EngineVersion=...` 等多键分号分隔大字符串）、`Payload`（执行的命令/cmdlet 文本或调用信息，字段形态按版本核对） | 字段 `CommandLine`/`HostApplication` 常嵌在 `ContextInfo` 文本里而不是独立顶层键；解析时先按 `; ` 拆分键值对或正则提取，不要直接对 `ContextInfo` 做无边界子串等值匹配 |
| `PowerShell/Operational` / **4104** | 脚本块文本日志（核心命令审计来源） | `ScriptBlockText`（**脚本文本正文**，核心字段）、`ScriptBlockId`（脚本块 GUID 字符串）、`MessageNumber`（当前分片号，字符串数字）、`MessageTotal`（总分片数）、`Path`（脚本文件路径，交互式/内存执行常为 `-` 或空）、`ContextInfo`（部分构建含用户信息） | 特征串跨分片边界会被切开（正则跨段匹配漏报）；单条规则命中只证明该分片被记录，长脚本聚合见第 3 节命令；`Path` 为空说明是内存/命令行输入而非磁盘 `.ps1` 文件 |
| `PowerShell/Operational` / **4105 / 4106** | 脚本块执行开始 / 结束上下文记录（与 4104 关联） | `ScriptBlockId`（与 4104 同键）、上下文参数（字段按本机 XML 核对） | 可用于补齐 4104 的运行会话上下文（如远程会话 Runspace 标识），字段名依版本核对 |
| `Windows PowerShell` / **400** | PowerShell 引擎启动/状态变为 Available | 提供程序内参数字段（常见包含引擎版本、宿主应用路径等参数或命名参数，以 XML `Data` 核对） | 能辅助看到 `HostApplication` 命令行线索，但编码内容（`-enc` Base64）仍是编码态，需结合 4104 或进程命令行解码后分析 |
| `AMSI/Operational` / **1101**（及本通道其他扫描事件） | AMSI 内容扫描/保护相关事件（具体事件号语义随 Windows 构建演进） | 常见候选字段：`Session`/`SessionId`、`ContentName`（内容名称/来源标识）、`ContentSource`（来源应用或接口描述）、`ContentSize`（内容字节长度）、`Content`（内容或引用，编码/截断形态按版本核对） | **必须标注版本核对**：AMSI Operational 事件字段在不同 Windows 11/Server 构建间调整过，旧系统甚至无通道或无 1101 事件。不得假定 `Content` 明文可读；检测 PowerShell 恶意脚本正文仍以 4104 + 4688 `CommandLine` 为主力 |

### 2. 合成 XML 字段样例（以 4104 与 7045 为例）

```xml
<!-- Microsoft-Windows-PowerShell/Operational, EventID 4104（合成） -->
<EventData>
  <Data Name="MessageNumber">1</Data>
  <Data Name="MessageTotal">2</Data>
  <Data Name="ScriptBlockText">Write-Host "synthetic-lab-marker-</Data>
  <Data Name="ScriptBlockId">6f1c2a44-9b1e-4d7a-8a21-2c3d4e5f6071</Data>
  <Data Name="Path">-</Data>
</EventData>

<!-- System, EventID 7045（合成） -->
<EventData>
  <Data Name="ServiceName">SynthHelperSvc</Data>
  <Data Name="ImagePath">C:\ProgramData\SynthLab\helper.exe -k net</Data>
  <Data Name="ServiceType">0x10</Data>
  <Data Name="StartType">0x3</Data>
  <Data Name="AccountName">LocalSystem</Data>
</EventData>
```

## 失败或空结果判据

- `Get-WinEvent -ListLog` 返回 `Exists=False`：该 Windows 构建或功能未注册此提供程序通道（典型如部分旧版系统无 `Microsoft-Windows-AMSI/Operational`）。这属于「日志源不存在」，不是查询语法错误；不要改用 `Security` 通道去查 4104。
- `IsEnabled=True` 但目标时间范围 0 条，且 `RecordCount` 很小或为 0：先查通道是否刚启用（启用前发生的行为没有日志），再查容量滚动覆盖（对比 `Get-WinEvent -LogName '<LOG_CHANNEL>' -Oldest -MaxEvents 1` 的最旧时间与事件时间；`PowerShell/Operational` 在脚本块日志开启后增长极快，小容量很容易覆盖）。同时核对 GPO（4103/4104）是否真正下发：`gpresult /r` 或注册表 `Policies` 路径。
- 只有部分 4104 分片（`Complete=False`）：长脚本被拆分后部分分片被后续日志挤出通道、被采集端按 ID/大小过滤（许多转发配置丢弃大 XML 或截断长事件），或查询时间窗把跨秒分片截在边界外。下一步：放宽时间窗（前后各扩 5 分钟）重查并检查 EVTX 导出工具的 payload 长度限制（WinRM 默认 `MaxEnvelopeSizekb` 可能拒绝超大单事件）。
- 7036/7034/WinRM 字段名为 `<Data#1>` 或 `param1`：这是该事件的正常结构，不是解析失败；规则必须改用位置索引或经核对的参数名，不能因查不到 `ServiceName` 键就判定服务事件未发生。
- 远程查询报 `RPC server unavailable` 或 WinRM 拒绝：目标防火墙未放行事件日志 RPC（TCP 445/135）或 WinRM（5985/5986），或本机不在授权管理组。改用本机执行或离线 EVTX 副本 `<LOG_PATH>`。
- 期望从 4698/4702 看到任务内容却在 TaskScheduler 通道找到的内容不同：4698/4702 在 `Security` 日志（含完整 XML 任务定义），TaskScheduler 106/200 在 Operational 日志（只给 `TaskName`/`ActionName` 摘要）；二者互补，不可互相替代。

## 对应事件与日志字段

事件与日志通道映射速查（日志文件占位 `<LOG_PATH>`；在线默认 EVTX 目录 `C:\Windows\System32\winevt\Logs\`，文件名通常与通道名对应，如 `Microsoft-Windows-PowerShell%4Operational.evtx`，其中 `%4` 是文件名对 `/` 的编码）：

| 通道 `<LOG_CHANNEL>` | 提供程序 | `<EVENT_ID>` 列表 | 主键/关联键 | 推荐输出字段（`fields`/SIEM 保留） |
| --- | --- | --- | --- | --- |
| `System` | `Service Control Manager` | 7045, 7034, 7036 | `RecordId`（单通道内）+ 时间窗 + `ServiceName`/`param1` | 7045: `ServiceName`, `ImagePath`, `AccountName`, `ServiceType`, `StartType`；7034/7036: XML `Data` 数组/前两个参数 |
| `Microsoft-Windows-WMI-Activity/Operational` | `Microsoft-Windows-WMI-Activity` | 5857, 5858, 5859, 5860（ID 与语义按目标 XML 核对） | `Operation` 中的 `ClientProcessId` + 时间窗（与 4688/Sysmon 1 进程 PID 关联） | `Operation`, `ResultCode`, `PossibleCause`, `NamespaceName`/`Query`/`User`（存在时） |
| `Microsoft-Windows-TaskScheduler/Operational` | `Microsoft-Windows-TaskScheduler` | 106, 140, 141, 200, 201（配 100/102） | `TaskName` + `TaskInstanceId`（200/201 与实例事件关联） | `TaskName`, `ActionName`（200）, `TaskInstanceId`, `ResultCode`（201） |
| `Microsoft-Windows-WinRM/Operational` | `Microsoft-Windows-WinRM` | 91 等（本机 XML 核对具体 ID） | `ShellId`（若存在）+ 时间窗 + 源 IP（配 Security 4624） | XML 全部 `Data` 项（保留序号与文本） |
| `Microsoft-Windows-PowerShell/Operational` | `Microsoft-Windows-PowerShell` | 4103, 4104, 4105, 4106 | `ScriptBlockId`（4104/4105/4106 拼接）；进程级关联用时间窗+用户+主机 | `ScriptBlockId`, `MessageNumber`, `MessageTotal`, `ScriptBlockText`, `Path`；4103 用 `ContextInfo`, `Payload` |
| `Windows PowerShell` | `PowerShell` | 400, 600 | `TimeCreated` + 进程/宿主上下文 | XML `Data` 参数列表（含宿主应用路径与版本信息） |
| `Microsoft-Windows-AMSI/Operational` | `Microsoft-Windows-AMSI` | 1101 等（版本核对） | `Session`/`SessionId`（若存在）+ 时间窗 | 按目标机 XML 实际键名全量保留，勿硬编码单一 `Content` 解析假设 |

跨通道关联示例：`TaskScheduler 200 (ActionName, TaskInstanceId)` → 同机 Security 4688 / Sysmon 1（`ParentImage` 或父进程为 `svchost.exe -k Schedule` 对应任务引擎，时间窗 ±10 秒核对）→ `PowerShell 4104 (ScriptBlockText)` 或 `WMI-Activity 5858`；关联规则与检测写法参见 [Windows 安全事件字段表](Windows安全事件.md) 与 [Sigma 规则编写模板](../规则工程/Sigma模板.md)。

## 证据状态

文档核对：通道名、提供程序名、核心字段（7045 `ServiceName`/`ImagePath`/`AccountName`、4104 `ScriptBlockText`/`ScriptBlockId` 等）按 Microsoft 文档与通行事件 XML 结构整理；对 7034/7036、WMI 5859/5860、WinRM、AMSI 1101 等存在版本或无名参数差异的字段已明确标出「按 XML 核对」，未在真实靶场生成事件验证。

## 来源与许可

- 来源：Microsoft Learn「Troubleshooting / Service Control Manager events / Get-WinEvent」（Microsoft），`https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent`；版本 Windows 10/11、Windows Server 2016–2025；取得时间 2026-12-24；许可：CC BY 4.0（以页面标注为准）。
- 来源：Microsoft Learn「about_Logging / PowerShell 脚本块日志与模块日志 / Script Block Logging」（Microsoft），PowerShell 文档入口 `https://learn.microsoft.com/en-us/powershell/scripting/security/script-logging`（若版本路径跳转，以 PowerShell 官方文档 `https://learn.microsoft.com/en-us/powershell/` 内「about_Logging」与「Script Block Logging」条目为准）；版本 PowerShell 5.1–7.x；取得时间 2026-12-24；许可：CC BY 4.0（以页面标注为准）。
- 来源：Microsoft Learn「Task Scheduler events / WMI / WinRM / AMSI」（Microsoft），官方文档根入口 `https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-2-0-interfaces`、`https://learn.microsoft.com/en-us/windows/win32/wmisdk/wmi-start-page`、`https://learn.microsoft.com/en-us/windows/win32/winrm/portal`；取得时间 2026-12-24；许可：CC BY 4.0（以各页面标注为准）。EventData 具体键名以目标机 `[xml]$_.ToXml()` 输出为最终依据。
- 本文归纳表、字段判读与脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
