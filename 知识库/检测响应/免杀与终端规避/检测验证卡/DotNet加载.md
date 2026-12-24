# .NET 加载器检测（B-EVA-11）

核对 `Assembly.Load` 反射加载、动态编译工具与 .NET 程序集加载日志的只读观测命令、事件字段与误报对照。不执行反射加载或编译载荷。

适用系统与版本：Windows 10/11、Windows Server 2016+；.NET Framework 4.x 与 .NET 6+（PowerShell 5.1 与 7.x 宿主） ｜ 权限与前提：管理员只读会话；`Microsoft-Windows-DotNETRuntime` 需通过 ETW 会话启用相应关键字（从 `logman query providers` 读取）；Sysmon 7/10/11 依配置 ｜ 完整命令：`logman query providers`、`Get-WinEvent -FilterHashtable`、`Get-Process`/`Modules`、`Get-ChildItem` 只读核对编译工具 ｜ 预期输出或字段样例：`Microsoft-Windows-DotNETRuntime` 关键字与加载事件、Sysmon 7 `ImageLoaded`、4104 `Add-Type`/`Assembly.Load` 线索、`csc.exe`/`MSBuild.exe` 进程创建 ｜ 失败或空结果判据：CLR ETW 未开启时无加载事件；动态内存程序集无磁盘映像，Sysmon 7 不命中；EventPipe 与 ETW 双管道差异需核对 ｜ 对应事件与日志字段：`Microsoft-Windows-DotNETRuntime`（LoaderKeyword 按本机关键字表核对）、Sysmon 1/7/10/11、PowerShell 4104、Security 4688，`<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn 与库内 .NET/ETW 专题（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- .NET 加载器常见形态包括 `Assembly.Load`/`Assembly.LoadFrom` 反射加载、`Add-Type` 内存编译、`csc.exe`/`MSBuild.exe` 编译后执行；CLR 可通过 `Microsoft-Windows-DotNETRuntime` 提供程序发射程序集加载事件，ETW 与 EventPipe 是两条可能并行的发射路径。
- `Microsoft-Windows-DotNETRuntime` 的 LoaderKeyword 等值以本机 `logman query providers` 输出为准，不在卡片硬编码十六进制常量。
- 占位符：`<LOG_PATH>`、`<EVENT_ID>`、`<PROCESS_NAME>`、`<MAX_EVENTS>`、`<OUT>`。

## 权限与前提

- 管理员只读会话；不运行 `Add-Type` 编译载荷、不调用 `Assembly.Load`、不启动 `csc.exe` 生成样本。
- 采集前提：CLR ETW 加载事件需先开启 `Microsoft-Windows-DotNETRuntime` 会话与对应关键字；未开启时只能依赖 Sysmon 1/7/11、PowerShell 4104 与 Defender/AMSI 检出。
- 4104 文本可能包含源码片段，原始导出放入 `<OUT>`，不写入正式卡片。

## 完整命令

```powershell
# 1) 只读查询 DotNETRuntime 提供程序的关键字与事件清单，核对本机版本实际常量。
logman query providers "Microsoft-Windows-DotNETRuntime"

# 2) 从 Sysmon 1 中筛出 .NET 编译/构建工具与脚本宿主进程。
$dotnetTools = 'csc|vbc|msbuild|dotnet|powershell|pwsh|regsvcs|regasm|installutil'
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Sysmon/Operational'; Id = 1;
    StartTime = (Get-Date).AddHours(-4) } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match $dotnetTools } |
    Select-Object TimeCreated, Id, Message

# 3) 从 PowerShell 4104 中筛选反射加载与内存编译线索（仅文本匹配，不执行）。
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-PowerShell/Operational'; Id = 4104;
    StartTime = (Get-Date).AddHours(-4) } -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match '(?i)Assembly\.Load|Reflection\.Assembly|Add-Type|FromBase64String|CompiledAssembly|InvokeMember' } |
    Select-Object TimeCreated, Id, Message

# 4) 只读核对目标进程加载的 .NET 相关模块与磁盘签名，辅助区分 CLR 宿主类型。
Get-Process -Name '<PROCESS_NAME>' -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty Modules |
    Where-Object { $_.ModuleName -match '(?i)clr|coreclr|mscorlib|System\.Private\.CoreLib|System\.Management\.Automation' } |
    Select-Object ModuleName, FileName,
        @{ Name = 'Signature'; Expression = { (Get-AuthenticodeSignature $_.FileName -ErrorAction SilentlyContinue).Status } }

# 5) 只读查看临时编译产物目录的文件名与时间（不读取或执行文件内容）。
Get-ChildItem -Path "$env:TEMP" -Filter '*.dll' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First <MAX_EVENTS> Name, Length, LastWriteTime
```

参数就地说明：`logman query providers` 输出提供程序 GUID、关键字与级别，用于按本机版本核对 LoaderKeyword；`Get-Process | Select-Object -ExpandProperty Modules` 只读模块元数据；`Get-AuthenticodeSignature` 只读签名状态；`Get-ChildItem -Filter '*.dll'` 只列文件名、大小与时间，不打开内容。

## 预期输出或字段样例

合成样例（值与路径为占位符）：

```text
Provider: Microsoft-Windows-DotNETRuntime
GUID: <GUID>   Keywords: <LOADER_KEYWORD_NAME>=<VALUE> ...
```

```text
TimeCreated          EventId  Message
2026-12-24T10:00:00Z 1        Image=<SYSTEM32>\WindowsPowerShell\v1.0\powershell.exe CommandLine=<ARGS>
2026-12-24T10:00:01Z 4104     ScriptBlockText=<ADD_TYPE_OR_ASSEMBLY_LOAD SNIPPET>
```

判读要点：CLR 程序集加载事件与 4104 的 `Add-Type`/`Assembly.Load` 文本、Sysmon 1 的 `csc.exe`/`MSBuild.exe` 进程创建、Sysmon 11 的临时 DLL 落地按时间窗与进程对齐，可还原“内存编译或反射加载”链条；纯内存反射加载的模块无磁盘映像，Sysmon 7 不会有对应 `ImageLoaded`，应关注未关联磁盘文件的可执行内存页与 CLR ETW 加载事件。

## 失败或空结果判据

- `Microsoft-Windows-DotNETRuntime` 无事件 → 未开启 CLR ETW 会话或关键字未包含加载类事件；先核对 `logman query -ets` 与提供程序关键字，不能把空结果判为无 .NET 加载。
- Sysmon 7 无动态程序集记录 → 反射加载的内存程序集未走磁盘映像加载路径，属预期盲区；转向 CLR ETW、内存扫描与网络/凭据行为补盲。
- 4104 为空 → 脚本块日志未启用；`Add-Type` 与反射调用可能只出现在 4688/Sysmon 1 命令行或进程行为侧。
- `Get-Process -Name '<PROCESS_NAME>'` 返回空 → 进程已退出或名称不同；以事件日志按 `ProcessGuid` 回溯。
- EventPipe 与 ETW 双管道差异：同一运行时事件可能 ETW 无、EventPipe 有；若采集端只接一路，需先核对管道配置再判是否遭干扰。

## 对应事件与日志字段

| 来源通道 | 事件/标识 | 关键字段（以目标机核对） | 说明 |
| --- | --- | --- | --- |
| `Microsoft-Windows-DotNETRuntime` | 程序集加载事件（按本机关键字与事件号核对） | 程序集名/路径、AppDomain/AssemblyId（以 manifest 核对） | CLR 加载面，需 ETW 会话启用 |
| `Microsoft-Windows-Sysmon/Operational` | `1`/`7`/`10`/`11` | `Image`、`ParentImage`、`CommandLine`、`ImageLoaded`、`TargetFilename` | 编译工具、模块加载、跨进程访问与落地 |
| `Microsoft-Windows-PowerShell/Operational` | `4104` | `ScriptBlockText`、`ScriptBlockId` | `Add-Type`/`Assembly.Load` 文本线索 |
| `Security` | `4688` | `NewProcessName`、`CommandLine`、`ParentProcessName` | 编译工具与宿主命令行 |
| `Microsoft-Windows-Windows Defender/Operational` | `1116`/`1117` | `Threat Name`、`Detection Source`、`Action Name` | 程序集/脚本检出汇合点 |

离线导出路径记 `<LOG_PATH>`，筛选事件号记 `<EVENT_ID>`；不写入真实程序集内容、编译源码或样本哈希。

## 规则方向与误报对照

- 规则方向：以「脚本宿主或办公进程 → `csc.exe`/`MSBuild.exe` 或 4104 含 `Assembly.Load`/`Add-Type` → CLR 加载事件或临时 DLL 落地 → 网络/凭据访问」组合告警；反射加载结合未关联磁盘映像的可执行内存与 CLR ETW 加载事件；AMSI 对 .NET 方法调用的覆盖在 PowerShell 7.3+ 增强，可与 4104 交叉核对。
- 误报对照：.NET 应用启动、ASP.NET 编译、软件安装器与合法 PowerShell 模块加载都会产生大量程序集加载事件和 `csc.exe` 子进程；`Add-Type` 在运维脚本中也常见。规则需按宿主进程、父进程链与加载路径环境基线调优，避免对单一 CLR 事件告警。

## 来源与许可

- 来源：Microsoft Learn，ETW 与 .NET 运行时事件 <https://learn.microsoft.com/en-us/dotnet/core/diagnostics/events-etw>、PowerShell 7.3 安全特性 <https://learn.microsoft.com/en-us/powershell/scripting/whats-new/what-s-new-in-powershell-73>；库内 [ETW 架构与绕过：检测映射](../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.6 节、[DotNet 反射加载器](../代码卡/loader/DotNet反射加载器.md)；版本：现行公开文档；取得时间：2026-12-24；许可：Microsoft 文档 CC BY 4.0，项目补写 MIT；适用条件：授权主机只读日志与提供程序核对。
- 库内对照：[PowerShell 遥测观测](PowerShell遥测.md)、[加密与加壳检测](加密与加壳.md)、[Sigma 规则](../../Sigma规则/README.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。CLR ETW 提供程序、反射加载观测点与字段按 Microsoft 文档与库内静态专题核对，关键字与事件号要求按本机 `logman query providers` 核对，未在本机开启 CLR 会话或采集真实加载事件。
