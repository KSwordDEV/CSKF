# 持久化：Run 键、计划任务与服务配置对照

本页把四类公开持久化材料放在一起对照：[Win32 的 Run/RunOnce 说明](../Microsoft-Win32-API与启动项文档/SetupApi/run-and-runonce-registry-keys.md)、[Task Scheduler 概览](../Microsoft-Win32-API与启动项文档/TaskSchd/about-the-task-scheduler.md)、[PowerSploit `Add-Persistence` 及其选项](../PowerSploit/docs/Persistence/Add-Persistence.md)，以及 [CreateServiceW](../Microsoft-Win32-API与启动项文档/sdk-api/createservicew.md)、[ChangeServiceConfigW](../Microsoft-Win32-API与启动项文档/sdk-api/changeserviceconfigw.md)、[StartServiceW](../Microsoft-Win32-API与启动项文档/sdk-api/startservicew.md) 和 [Install-SSP](../PowerSploit/docs/Persistence/Install-SSP.md)。原文声明与本库补写分开标注；所有命令仅作阅读材料，不在生产主机运行。

## 1. Run 与 RunOnce 注册表键

原文（微软 Run and RunOnce 文档）给出四个键与取值规则；下面按原文整理成表，检测与清理为本库补写：

| 键 | 触发时机（原文） | 备注 |
| --- | --- | --- |
| `HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\Run` | 用户登录后 | 对机器上所有用户生效；需要管理员写 HKLM |
| `HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\RunOnce` | 管理员组成员登录后、重启后 | 原文特别注明只对 Administrators 组登录执行 |
| `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` | 当前用户登录后 | 普通用户可写自己的配置单元 |
| `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\RunOnce` | 当前用户登录后 | 运行前删除值（见下文前缀规则） |

原文写明的细节：

- 值数据是长度不超过 260 字符的命令行；名称形式为“描述字符串=命令行”，一个键可写多个值，多个程序的执行顺序不确定。
- `RunOnce` 的值默认在命令行运行**之前**被删除；值名以 `!` 开头时改为运行后删除。若运行失败且没有 `!`，下次启动不会再尝试。
- `Run`/`RunOnce` 默认在安全模式下被忽略；`RunOnce` 值名以 `*` 开头时强制在安全模式也运行。
- 原文提到系统可能延迟执行 `Run` 中的程序，不保证及时性。

检测与清理（本库补写）：

- 注册表写入可用 Sysmon 事件 13（RegistryEvent：SetValue）按目标键过滤，或 Windows 审计/EDR 的注册表遥测；Windows 自带 `reg query` 与 Autoruns 可做离线核对。注意 WOW64 下 32 位程序写入会落到 `WOW6432Node` 视图，采集时不要只查一个视图（这是本库补充的注册表重定向常识，原文未提）。
- `RunOnce` 的 `!`/`*` 前缀是识别异常配置的文本特征，但正常安装程序也会使用 `RunOnce`，应结合命令行指向路径（临时目录、用户可写目录、脚本宿主）、签名与父进程判断。
- 清理：导出键值留证后删除对应值即可，无需重启；与 [PowerSploit `Get-ModifiableRegistryAutoRun`](../PowerSploit/docs/Privesc/Get-ModifiableRegistryAutoRun.md) 的检查对象相反——后者找的是“普通用户可改写的自启动项”，用于评估提权面，详见原文。

## 2. 计划任务：任务定义、创建方式与 PowerSploit 选项

微软 [Task Scheduler 概览](../Microsoft-Win32-API与启动项文档/TaskSchd/about-the-task-scheduler.md)（原文）说明 Task Scheduler 由任务、触发器、动作、注册信息等组成；原文入口列出的 Tasks、Task Triggers、Task Actions、Task Registration Information 各节是阅读任务 XML 与 `schtasks` 输出的基础。任务落盘在 `C:\Windows\System32\Tasks`，注册信息在注册表 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Schedule\TaskCache`（这两处路径为本库补充的系统常识，微软原文页面未直接列出）。

PowerSploit 的选项函数把触发器抽象为对象。原文语法（`New-ElevatedPersistenceOption`）：

```text
New-ElevatedPersistenceOption [-PermanentWMI] [-AtStartup]
New-ElevatedPersistenceOption [-PermanentWMI] [-Daily] -At <DateTime>
New-ElevatedPersistenceOption [-ScheduledTask] [-OnIdle]
New-ElevatedPersistenceOption [-ScheduledTask] [-AtLogon]
New-ElevatedPersistenceOption [-ScheduledTask] [-Hourly]
New-ElevatedPersistenceOption [-ScheduledTask] [-Daily] -At <DateTime>
New-ElevatedPersistenceOption [-Registry] [-AtLogon]
```

`New-UserPersistenceOption` 的选项更少：

```text
New-UserPersistenceOption [-ScheduledTask] [-OnIdle]
New-UserPersistenceOption [-ScheduledTask] [-Hourly]
New-UserPersistenceOption [-ScheduledTask] [-Daily] -At <DateTime>
New-UserPersistenceOption [-Registry] [-AtLogon]
```

原文说明与两处需要注意的地方（本库补写）：

- 两个函数都只是生成选项对象，`Add-Persistence` 的 `-ElevatedPersistenceOption` 与 `-UserPersistenceOption` 参数要求传入对应函数生成的对象；脚本在运行时根据是否已提权选择走哪一组机制。
- 原文把 `PermanentWMI`（永久 WMI 事件订阅）、`ScheduledTask`、`Registry` 依次称为“按隐蔽性排序”的选项，这是**来源的说法**，页面没有给出评估方法或实验数据，不能当作已验证结论。
- `New-ElevatedPersistenceOption` 的语法块只列 `[-Registry] [-AtLogon]`，但同一页 EXAMPLE 2 使用 `-Registry -AtStartup`，两处不一致；使用前须按对应版本源码核对参数集（源码见 [开源红队工具手册/PowerSploit](../../开源红队工具手册/PowerSploit/README.md)），本文按原文保留这一差异。
- 原文示例 1 的 `$ElevatedOptions = New-ElevatedPersistenceOption -PermanentWMI -Daily -At '3 PM'` 说明 `-Daily` 依赖 `-At` 指定时间；`-OnIdle`、`-AtLogon`、`-Hourly`、`-Daily` 对应不同任务触发器。WMI 永久订阅落在 `root\subscription` 命名空间，常见对象为 `__EventFilter`、`CommandLineEventConsumer`、`__FilterToConsumerBinding`（本库补充，PowerSploit 原文未列出这些类名）。

`Add-Persistence` 的用法（原文 EXAMPLE 2 的结构，含本库注释）：

```powershell
# 上游示例的载荷是一个脚本块；本库把其中的远端下载替换为虚构占位路径，仅说明组合方式。
$Payload = { Write-Output 'isolated-lab-marker' }            # 被包装的脚本块（本库替换值）
$ElevatedOptions = New-ElevatedPersistenceOption -ScheduledTask -OnIdle   # 提权时：空闲触发的计划任务
$UserOptions     = New-UserPersistenceOption     -ScheduledTask -OnIdle   # 非提权时：当前用户的计划任务
Add-Persistence -ScriptBlock $Payload -ElevatedPersistenceOption $ElevatedOptions `
    -UserPersistenceOption $UserOptions -Verbose -PassThru | Out-EncodedCommand | Out-File .\EncodedPersistentScript.ps1
```

- `Add-Persistence` 原文说明：输出“带持久化能力的新脚本”和“用于移除持久化的脚本”两部分；生成物在带 `-Persist` 开关执行时才安装持久化，并按运行权限选择用户级或提权级选项。
- `-PassThru` 让对象进入管道，再经 `Out-EncodedCommand` 转成单行编码命令保存；`-ScriptBlock`/`-FilePath` 二选一，`-PersistenceScriptName`、`-PersistentScriptFilePath`、`-RemovalScriptFilePath` 控制落盘位置与命名，`-DoNotPersistImmediately` 推迟安装（参数定义见原文 PARAMETERS 节）。
- 检测线索：计划任务创建/修改对应安全事件 4698（任务创建）、4699/4700/4701/4702（删除/启用/禁用/更新），以及 `schtasks.exe`、`Register-ScheduledTask`、COM `ITaskService` 调用的 4688 进程创建与脚本块日志；任务动作若为 `powershell.exe -EncodedCommand`、脚本解释器或用户可写目录中的二进制，是优先级较高的关联字段。清理先导出任务 XML，再删除任务与相关文件；详见 [Windows/基础与实践：计划任务逐动作关联运行账户与工作目录](../../../../Windows/基础与实践/计划任务逐动作关联运行账户与工作目录.md)。

## 3. 服务：创建、改配置与启动

`CreateServiceW` 原文参数较多，与持久化直接相关的是服务名、服务类型、启动类型、二进制路径和账户：

```c
// 本库按 sdk-api 参数顺序整理的示意，不是完整可编译程序。
SC_HANDLE hSCM = OpenSCManagerW(NULL, NULL, SC_MANAGER_CREATE_SERVICE); // 打开本机 SCM，请求创建权限
SC_HANDLE hSvc = CreateServiceW(
    hSCM,
    L"LabSvc", L"LabSvc Display",                 // lpServiceName / lpDisplayName
    SERVICE_ALL_ACCESS,                           // dwDesiredAccess：返回句柄的访问权限
    SERVICE_WIN32_OWN_PROCESS,                    // dwServiceType：独占进程服务
    SERVICE_DEMAND_START,                         // dwStartType：按需启动；自动为 SERVICE_AUTO_START
    SERVICE_ERROR_NORMAL,                         // dwErrorControl
    L"\"C:\\Lab\\svc.exe\" -run",                 // lpBinaryPathName：带空格的路径应加引号
    NULL, NULL, NULL, NULL,                       // 加载顺序组、标签、依赖、服务账户（NULL 为 LocalSystem）
    NULL);                                        // 密码（LocalSystem 不需要）
StartServiceW(hSvc, 0, NULL);                     // 启动服务；也可等重启后由 SCM 启动
CloseServiceHandle(hSvc); CloseServiceHandle(hSCM);
```

逐项说明（参数语义引 sdk-api 原文，写法与检测为本库补写）：

- `CreateServiceW` 的 `dwStartType` 原文列举 `SERVICE_AUTO_START`、`SERVICE_DEMAND_START`、`SERVICE_DISABLED` 等；服务持久化通常用自动启动，配合 `StartServiceW` 立即运行。`lpBinaryPathName` 为 `NULL` 时服务不能启动；路径含空格未加引号会形成未加引号服务路径问题（参见 [Get-UnquotedService](../PowerSploit/docs/Privesc/Get-UnquotedService.md)）。
- `ChangeServiceConfigW` 用于修改已有服务的配置（如启动类型或二进制路径），参数用 `SERVICE_NO_CHANGE` 保持其余项不变；因此“新增服务”与“改已有服务”在事件记录上不同：新增对应系统日志 7045（服务已安装），改启动类型对应 7040（服务启动类型已更改），启动/停止对应 7036。
- `StartServiceW` 只负责启动；若服务已运行会失败并返回错误码。`OpenSCManagerW` 需要管理员权限；非提权账户创建服务会失败。
- 检测与清理：系统日志 7045 的“服务文件名”包含完整命令行与账户，是服务持久化的首要线索，可配合 [Sigma 规则：为 System 7045 写服务路径候选规则](../../../../检测响应/Sigma规则/为 System 7045 写服务路径候选规则.md) 与 [按主机统计五分钟内的服务路径候选事件](../../../../检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md) 使用；注册表位置为 `HKLM\SYSTEM\CurrentControlSet\Services\<服务名>`。清理顺序是先停止服务（`ControlService` / `sc stop`），再删除服务（`DeleteService` / `sc delete`），最后核对服务注册表键与二进制文件。

## 4. 安全支持提供程序（SSP）与 LSA 配置

[PowerSploit `Install-SSP`](../PowerSploit/docs/Persistence/Install-SSP.md) 原文说明很短：`Install-SSP [[-Path] <String>]` 把指定 DLL 复制到 `%windir%\System32`，并把 DLL 名称加入 `HKLM\SYSTEM\CurrentControlSet\Control\Lsa\Security Packages`；NOTES 要求 DLL 架构与系统一致，且需导出 `SpLsaModeInitialize` 才能被 `lsass` 加载。

```powershell
# 上游原文示例（占位 DLL 名来自原文）：
Install-SSP -Path .\mimilib.dll
```

注释（本库补写）：

- 复制到 `System32` 与写 `Security Packages` 两步都需要管理员；写入后需重启或触发 `lsass` 重新加载才生效。`lsass` 加载的模块与 LSA 配置变化是核心检测点：注册表修改（Sysmon 13）、`lsass.exe` 的镜像加载事件、系统启动后 `Security Packages` 列表与基线相比多出的 DLL。
- `mimilib.dll` 是公开 Mimikatz 项目附带的 SSP 示例模块名；原文只展示调用语法，没有包含 DLL 内容。对应凭据影响与 `WDigest`/`LSA Protection` 见 [04-凭据窃取](04-凭据窃取：LSASS、Kerberos与凭据使用文档拆解.md)。
- 清理：从 `Security Packages` 删除名称、将 DLL 移出 `System32` 后重启；只删文件不改注册表会让 `lsass` 启动时找不到模块。若已产生凭据泄露，按事件响应流程重置相关账户口令与 Kerberos `krbtgt`（视影响范围）。

## 5. 对照汇总与边界

| 机制 | 触发点 | 权限 | 主要证据位置 | 清理要点 |
| --- | --- | --- | --- | --- |
| Run / RunOnce | 用户登录 | HKCU 当前用户；HKLM 管理员 | 注册表键值、Sysmon 13 | 删除值，无需重启 |
| 计划任务 | 登录、空闲、定时等触发器 | 创建系统任务需管理员 | 4698/4699–4702、任务 XML、`schtasks` 4688 | 导出 XML 后删除任务与文件 |
| 服务 | 启动类型为自动时随系统启动 | 管理员 | 系统 7045/7040/7036、`Services` 注册表 | 停服务、删服务、核对路径 |
| LSA SSP | 重启后 `lsass` 加载 | 管理员 | `Lsa\Security Packages`、`lsass` 模块加载 | 删注册表项与 DLL 后重启 |

- **来源声明**：Run/RunOnce 语义、Task Scheduler 组成来自微软文档；PowerSploit 选项、`Add-Persistence` 行为、`Install-SSP` 位置来自 PowerSploit `docs/`；服务 API 参数来自 sdk-api。
- **本库补写**：示例拼写、WMI 命名空间与任务/服务落盘路径、事件编号对应、检测规则关联与清理顺序。未在主机上创建任务、服务或写入这些键值。
- **关联材料**：[持久化与启动链](../../../../检测响应/持久化与启动链/README.md)（Atomic 持久化测试注释）、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)、[Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)、[ATT&CK T1053](../MITRE-ATTACK/网页转换稿/T1053.md)。
