# CLR 与 COM 注入入口对照（边界、入口面与检测观测）

> 证据状态：**文档核对**。本页是入口对照矩阵与方法说明，不提供新的可运行注入代码，未在本机编译、运行任何 CLR/COM 变体，也未采集实机 .NET ETW 或 Sysmon 事件。事件号、Provider 名称与关键字以目标 Windows/.NET 版本清单核对为准；中标 ATT&CK 编号沿用库内既有卡口径，新增编号写「写卡时核对」。

## 1. 用途与边界

托管执行（CLR）与组件对象模型（COM）既是正常应用基础设施，也是代码进入进程的入口面。本页把「通过 CLR/COM 接口形成的变体」与库内既有卡划清边界，给出统一的检测观测面，避免把同一条 Profiling/COM 链重复写成多张注入卡。

边界原则：

- **跨进程边界才算进程注入**：仅有宿主进程内加载 CLR、编译 IL 或执行 COM 组件，不等于向「另一个进程」注入。是否回填 `T1055` 家族，取决于是否跨越进程边界并改写或劫持了另一进程的执行；纯进程内托管加载按 [检测映射-主机与内存.md](../检测映射-主机与内存.md) 回填 `T1620`/`T1027` 对照。
- **不重复既有实现卡**：CLR Profiling 的 COM 导出与 JIT 回调骨架见 [CLR分析器JITHook骨架.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR分析器JITHook骨架.md)，IL 方法体改写见 [CLR方法体替换.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR方法体替换.md)，COM 注册表劫持见 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)，托管反射加载见 [DotNet反射加载器.md](../loader/DotNet反射加载器.md)。本页只补「入口面分类 + 既有卡边界 + .NET/COM 观测对照」。
- **仅隔离靶场与自备程序**：所有讨论限于自建 .NET/COM 测试程序、自备 DLL 与隔离虚拟机；不写针对第三方软件目录、真实业务 COM 组件或生产主机的部署步骤。

## 2. CLR/COM 入口面与既有卡边界矩阵

| 入口面 | 触发条件与接口 | 与既有卡的边界 | 进程边界 | 主要凭据/配置痕迹 | ATT&CK 回填口径 |
| --- | --- | --- | --- | --- | --- |
| CLR Profiling API（启动前环境变量 + COM 类工厂） | `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER`/`CORECLR_PROFILER_PATH`（.NET Core/.NET 5+）或 `COR_*`（.NET Framework）；CLR 调 `DllGetClassObject` → `ICorProfilerCallback::Initialize` → `SetEventMask` → `JITCompilationStarted` | 已在 [CLR分析器JITHook骨架.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR分析器JITHook骨架.md) 实现只读命中记录；[CLR方法体替换.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR方法体替换.md) 覆盖 `SetILFunctionBody`/ReJIT 分支。本页不重复 COM 导出与回调代码 | 通常在启动器创建的新 .NET 进程内；若外部启动器按环境变量拉起目标进程，属于「带 profiler 启动」，不是经典远程内存注入 | Sysmon 1/4688 命令行含 `CORECLR_*`/`COR_*`、Sysmon 7 加载非系统目录 profiler DLL、CLR ETW Loader/JIT | `T1620` 对照；跨进程强推 profiler 时按实际调用链核对 `T1055`，不凭名称回填 |
| CLR Hosting API（本机进程内承载 CLR） | `CLRCreateInstance` → `ICLRMetaHost`/`ICLRRuntimeInfo` → `ICLRRuntimeHost::ExecuteInDefaultAppDomain`，或旧 `CorBindToRuntimeEx` | 库内 [DotNet反射加载器.md](../loader/DotNet反射加载器.md) 侧重托管程序集内存加载；Hosting 是原生宿主主动加载运行时，属于相邻入口，尚无专卡 | 原生宿主进程自身（`clr.dll`/`coreclr.dll` 被加载） | Sysmon 7 加载 `clr.dll`/`coreclr.dll` 与托管程序集、.NET ETW Runtime/Loader | 宿主内执行按 `T1620` 对照；不自动等同 `T1055` |
| COM 激活与 `InprocServer32` 加载 | `CoCreateInstance`/`CoGetClassObject` 按 CLSID 查找注册表并 `LoadLibrary` 加载进程中 DLL；`HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` 等键 | 已有 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md) 覆盖注册表劫持；[计划任务类COM覆盖.md](../../../../网络流量/控制通道与远程任务/代码卡/com/计划任务类COM覆盖.md) 覆盖计划任务 COM；[脚本宿主COM加载.md](../../../../网络流量/控制通道与远程任务/代码卡/scripts/脚本宿主COM加载.md) 覆盖脚本宿主 COM 链 | COM 客户端进程加载 DLL 到自己地址空间；若通过 DCOM 在另一主机/进程激活则属另一类边界 | Sysmon 13（CLSID 值写入）、Sysmon 7（COM 宿主加载 DLL）、Sysmon 1/4688（宿主启动） | `T1546.015`（COM Hijacking，见 [检测映射-主机与内存.md](../检测映射-主机与内存.md)）；`T1574.001`/`T1574.002` 按 DLL 侧加载/搜索顺序分支对照 |
| .NET 程序集内存加载 / ALC | `Assembly.Load(byte[])`、`AssemblyLoadContext.LoadFromStream`、反射调用 | 已在 [DotNet反射加载器.md](../loader/DotNet反射加载器.md) 覆盖，不新增重复卡 | 同进程 | 无落地 DLL、Sysmon 7 不出现对应 `ImageLoaded`、.NET ETW AssemblyLoad 的 `AssemblyPath` 为空/不存在、JIT 事件 | `T1620`；`T1055` 仅作家族对照 |
| 托管脚本/内联任务宿主 | `Add-Type`、`MSBuild` 内联任务、`Runspace` 内存加载 | 见 [MSBuild内联任务.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/MSBuild内联任务.md)、[Runspace内存加载.md](../../../../网络流量/控制通道与远程任务/代码卡/scripts/Runspace内存加载.md) | 同进程或由脚本宿主拉起子进程 | PowerShell 4103/4104、AMSI 扫描（宿主集成时）、Sysmon 1/7 | `T1620`/`T1059` 对照；不回填 `T1055` |

对照结论：需求行「CLR/COM 相关新入口」在本库已有两条主干实现（CLR Profiling/JIT 与 COM 劫持/脚本宿主 COM）；新的差异点集中在**启动前环境变量、COM 类工厂加载路径、JIT/ReJIT 时机与 .NET ETW 出口**，因此本页以入口面矩阵与检测观测补齐，不另写重复实现卡。

## 3. 检测观测对照

### 3.1 .NET/CLR 事件

| 观测点 | 字段/线索 | 覆盖范围与前提 | 误报与盲区 |
| --- | --- | --- | --- |
| `Microsoft-Windows-DotNETRuntime` | GUID `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`（库内 [ETW 检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 2.6 节）；Loader/JIT/Exception 等关键字下的程序集加载与方法 JIT 事件 | 关键字与事件号随 .NET Framework 4.8 与 .NET 6/8 不同，须按目标版本 manifest 核对；同族还有 `Microsoft-Windows-DotNETRuntimePrivate`、`...-Rundown`、`...-Stress` | `EventSource.IsEnabled` 缓存为 false 时事件不产生；EventPipe（`dotnet-trace` 等）与进程内 `EventListener` 是平行管道，ETW 断档时它们仍可有事件 |
| Sysmon 1 / Security 4688 | `CommandLine`、`ParentImage`、`Image` 中的 `CORECLR_ENABLE_PROFILING`、`CORECLR_PROFILER`、`CORECLR_PROFILER_PATH`、`COR_*` 与自建 profiler DLL 路径 | 4688 需开启命令行审计；环境变量若由父进程直接传入子进程环境块而不出现在命令行，此路不可见 | APM、性能剖析与诊断工具使用相同环境变量，需结合 DLL 签名、路径与父进程判定 |
| Sysmon 7 `ImageLoad` | 非系统目录的 profiler DLL、`clr.dll`/`coreclr.dll`、`mscorlib.dll`/`System.Private.CoreLib.dll`、COM `InprocServer32` 指向的 DLL；`Signed`/`SignatureStatus` | 需 Sysmon 配置开启 ImageLoad；签名字段可能异步为 `Unavailable` | 合法 .NET 应用与常规 COM 组件会大量产生同类加载；反射加载/内存程序集无对应 7 |
| Sysmon 13 / 12 `RegistryEvent` | `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` 与 `HKLM\Software\Microsoft\AMSI\Providers\{GUID}`、`FeatureBits` | 需覆盖对应注册表路径；只记录写/删除，不记录读取 | 软件安装与卸载会写相同键；短命键可能落在采集延迟外 |
| ETW-TI `Microsoft-Windows-Threat-Intelligence` | `MAPVIEW`/`LOAD_IMAGE` 类任务（Task/Keyword 映射见 [EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 第 3 节，标「上游代码所述」） | 内核态遥测，需 PPL Anti-Malware 消费方；跨进程写入/映射可见 | 普通管理员会话订阅不到；无 TI 时应记为覆盖缺口 |
| AMSI 与脚本日志 | PowerShell 4104/4103、PowerShell Analytic 的 `Amsi_Init` / `AmsiScanBuffer-<hr>` | Analytic 默认不落盘；AMSI 由宿主集成，不是所有 CLR 加载都经过 AMSI | 纯 `Assembly.Load(byte[])` 或原生 COM 加载不经 PowerShell AMSI；无 4104 不能否定托管执行 |

### 3.2 与既有注入卡的观测差异

- 与 [PoolParty线程池注入.md](PoolParty线程池注入.md)、[KernelCallbackTable注入.md](KernelCallbackTable注入.md) 不同：CLR/COM 入口通常有**_SYSmon 7 模块加载**或 **Sysmon 13 注册表写入**，而且进程内存在 CLR 模块与 .NET ETW 事件；线程池/回调表注入则以 Sysmon 10、私有可执行页与 ETW-TI 内存事件为主。
- 与 [反射式DLL加载.md](反射式DLL加载.md)、[DotNet反射加载器.md](../loader/DotNet反射加载器.md) 的交叉点：若 profiler/COM DLL 被手工映射而非经 `LoadLibrary`，Sysmon 7 会缺失，此时以 .NET ETW、ETW-TI `MAPVIEW` 和私有可执行页为主；不能把「无 7」判为无加载。
- 与 AMSI/ETW 规避卡的交叉点：仅在目标 .NET 进程内补丁 `ntdll!EtwEventWrite` 会让该进程的 CLR ETW 事件断档（见 [EtwEventWrite补丁.md](../规避/ETW/EtwEventWrite补丁.md) 第 3 节），但 EventPipe 与内核/Sysmon 路径不受影响；因此要交叉核对而不把单一管道缺失当作结论。

## 4. 回填 ATT&CK ID 的注意事项

- 库内既有卡已按 v20（2026-12-22 核对）回填，例如 `T1055` 家族、`T1620`、`T1546.015`、`T1574.001`/`T1574.002`、`T1027`（见 [检测映射-主机与内存.md](../检测映射-主机与内存.md) 3.6 节与 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的 ATT&CK 编号演进行）。本页沿用这些已有口径，不新增未经核对的编号。
- ATT&CK v19/v20 对 Defense Evasion 拆分（Stealth/Defense Impairment 及新编号如 `T1684`/`T1682`/`T1683`）涉及新旧映射，按交接清单要求由专门映射文档核对 MITRE 归档后统一处理；**写卡时核对**，不凭记忆批量改旧卡。
- 回填三要素：写清 technique ID、核对版本与日期、注明是「主回填」还是「家族对照」。跨进程强推 profiler 或 COM 远程激活的具体编号须以实际调用链与 MITRE 归档核对后再填，不在本页臆断。

## 5. 来源与许可

- 项目自行补写，MIT 许可；未复制上游代码，未给出新的可运行 profiler/COM 注入实现。
- 库内依据：[CLR分析器JITHook骨架.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR分析器JITHook骨架.md)、[CLR方法体替换.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR方法体替换.md)、[DotNet反射加载器.md](../loader/DotNet反射加载器.md)、[COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)、[计划任务类COM覆盖.md](../../../../网络流量/控制通道与远程任务/代码卡/com/计划任务类COM覆盖.md)、[脚本宿主COM加载.md](../../../../网络流量/控制通道与远程任务/代码卡/scripts/脚本宿主COM加载.md)、[MSBuild内联任务.md](../../../../网络流量/控制通道与远程任务/代码卡/dotnet/MSBuild内联任务.md)、[Runspace内存加载.md](../../../../网络流量/控制通道与远程任务/代码卡/scripts/Runspace内存加载.md)、[EtwEventWrite补丁.md](../规避/ETW/EtwEventWrite补丁.md)、[ETW 检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)、[检测映射-主机与内存.md](../检测映射-主机与内存.md)。
- 外部参考：Microsoft .NET CLR Profiling API 与 Hosting API 文档、Microsoft COM/CLSID 文档、MITRE ATT&CK Enterprise 归档；版本与事件号以目标环境清单及 MITRE 归档为准。
- 取得时间：2026-12-24（静态阅读库内文档）；适用条件：仅隔离授权靶场与自备托管/COM 测试程序，事件号与 ATT&CK 新编号写卡时核对。
