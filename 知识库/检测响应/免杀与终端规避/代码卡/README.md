# 免杀与终端规避代码卡

本页是「检测响应 / 免杀与终端规避」的代码卡目录与导航，覆盖 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 第二节、第三节、第十至十三节、第十五节与第十六节：R-C2X-14–42、147–225、248–275，共 136 张卡，分布在 `注入/`、`loader/`（含 `dotnet/`、`scripts/`、`pe/`、`multi/`）、`规避/`（含 `AMSI/`、`ETW/`、`syscall/`、`hook/`、`spoof/`、`sleep/`、`memory/`、`handle/`）、`端点对抗/`、`跨平台/`。规划中的卡文件按下方各节计划路径落盘；编号只用于认领与交接，不写进文件名。

当前交付状态：共 136 张，均已交付（R-C2X-14–42、147–225、248–275，表中路径为相对链接、状态为「已交付」）。新卡交付时按「维护约定」将计划路径改为相对链接。

相邻代码卡根目录：[控制通道与远程任务代码卡](../../../网络流量/控制通道与远程任务/代码卡/README.md)、[Windows 端点攻防代码卡](../../../Windows/Windows端点攻防/代码卡/README.md)；相邻主题入口：[Windows 端点攻防](../../../Windows/Windows端点攻防/README.md)。

## 公共约定与契约文档

- [项目文档/代码卡组装/公共约定.md](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志与错误码；本页各卡以此为公共前提。
- [协议与帧格式约定.md](../../../网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03）：自研客户端与服务端共用的任务信封与帧格式。
- [server/API契约.md](../../../网络流量/控制通道与远程任务/代码卡/server/API契约.md)（R-C2X-D04）：自研服务端的 `/register`、`/poll`、`/result` 等接口字段与响应。

表中「依赖」列只列除公共约定 D02 以外的额外前置文档或前置卡；仅需 D02 的写「无」。本页检测观测与 ATT&CK 回填沿用各卡收尾要求，并对照 D15/D16 检测映射文档。

## 检测映射与编号对照

- [检测映射-C2网络.md](检测映射-C2网络.md)：全部 C2 通道卡的网络侧字段、规则写法、ATT&CK 回填与盲区（R-C2X-D15）。
- [检测映射-主机与内存.md](检测映射-主机与内存.md)：注入、加载、AMSI/ETW、白加黑等主机卡到 Sysmon/ETW/内存页的检测映射（R-C2X-D16）。
- [ATT&CK新旧编号映射.md](ATT&CK新旧编号映射.md)：ATT&CK v19/v20 Defense Evasion 拆分（Stealth / Defense Impairment）、T1685 子技术与库内 T1684/T1682/T1683/T1686 归档检索结果、既有卡引用写法与批量改旧卡注意事项。

## `注入/`（R-C2X-14–28、147–166）

**目录用途**：进程注入与执行链：远程线程、APC/Early Bird、Section 映射、Process Hollowing/Ghosting/Doppelganging/Herpaderping、模块踩踏、线程池/无线程/回调表注入、反射加载及来源扩展（全局钩子、Atom 表、窗口过程、异常链、Instrumentation Callback、WOW64、NtContinue、目标探测、清理回滚、验证靶进程等）。

**依赖顺序**：先读 D02；14–28 与 147–165 均为可独立编译的注入单元，按技术族选读，同架构为前提；166 提供统一自备靶进程与观测脚本，可用于验证各注入卡；162 汇总清理与回滚顺序。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-14 | CreateRemoteThread 远程线程加载 DLL<br>[注入/CreateRemoteThread加载DLL.md](注入/CreateRemoteThread加载DLL.md) | 用 OpenProcess/VirtualAllocEx/WriteProcessMemory/CreateRemoteThread 在目标进程加载 DLL 路径并检查退出码 | 无 | 已交付 |
| R-C2X-15 | CreateRemoteThread 远程线程写 shellcode<br>[注入/CreateRemoteThread写Shellcode.md](注入/CreateRemoteThread写Shellcode.md) | 用 VirtualAllocEx/WriteProcessMemory/VirtualProtectEx/CreateRemoteThread 写入并执行 shellcode，比较 RWX 与 RW→RX | 无 | 已交付 |
| R-C2X-16 | NtCreateThreadEx / RtlCreateUserThread 远程线程<br>[注入/NtCreateThreadEx与RtlCreateUserThread.md](注入/NtCreateThreadEx与RtlCreateUserThread.md) | 用 NtAllocateVirtualMemoryEx/NtWriteVirtualMemory 与 NtCreateThreadEx（或 RtlCreateUserThread）创建远程线程 | 无 | 已交付 |
| R-C2X-17 | QueueUserAPC 注入<br>[注入/QueueUserAPC注入.md](注入/QueueUserAPC注入.md) | 向目标可告警线程队列写入 shellcode APC，待线程进入 alertable 等待时执行 | 无 | 已交付 |
| R-C2X-18 | Early Bird APC 注入<br>[注入/EarlyBird注入.md](注入/EarlyBird注入.md) | 以挂起方式创建进程、读 PEB 定位映像基址并写入 shellcode/APC 后恢复线程的 Early Bird 注入 | 无 | 已交付 |
| R-C2X-19 | NtMapViewOfSection 跨进程映射注入<br>[注入/Section映射注入.md](注入/Section映射注入.md) | 用 NtCreateSection 与 NtMapViewOfSection 把载荷映射到目标进程并创建线程 | 无 | 已交付 |
| R-C2X-20 | Process Hollowing 映像替换<br>[注入/ProcessHollowing.md](注入/ProcessHollowing.md) | 挂起创建宿主进程、解除原映像映射、写入替换 PE 与设置入口上下文后恢复执行 | 无 | 已交付 |
| R-C2X-21 | Process Ghosting<br>[注入/ProcessGhosting.md](注入/ProcessGhosting.md) | 以 DELETE 挂起临时文件写入 PE、创建 Section 后关闭文件，再由 Section 创建进程执行 | 无 | 已交付 |
| R-C2X-22 | Process Doppelganging（TxF 事务）<br>[注入/ProcessDoppelganging.md](注入/ProcessDoppelganging.md) | 在 TxF 事务中写 PE 并创建 Section、回滚事务后由 Section 创建进程执行 | 无 | 已交付 |
| R-C2X-23 | Process Herpaderping<br>[注入/ProcessHerpaderping.md](注入/ProcessHerpaderping.md) | 创建映像 Section 后改写磁盘文件内容，使进程由 Section 启动而磁盘内容不同 | 无 | 已交付 |
| R-C2X-24 | Module Stomping 与 Phantom DLL<br>[注入/ModuleStomping.md](注入/ModuleStomping.md) | 加载合法模块并改写其 .text 为 shellcode/PE 内容或映射后覆写，随后调用执行 | 无 | 已交付 |
| R-C2X-25 | PoolParty 线程池注入<br>[注入/PoolParty线程池注入.md](注入/PoolParty线程池注入.md) | 定位目标线程池 WorkerFactory 结构，写入伪造任务并通过已有池线程触发执行 | 无 | 已交付 |
| R-C2X-26 | ThreadlessInject 无远程线程注入<br>[注入/ThreadlessInject.md](注入/ThreadlessInject.md) | 覆盖目标高频导出函数入口跳转到 shellcode，借目标自然调用执行而不新建线程 | 无 | 已交付 |
| R-C2X-27 | KernelCallbackTable 注入<br>[注入/KernelCallbackTable注入.md](注入/KernelCallbackTable注入.md) | 读取目标 PEB KernelCallbackTable，覆写回调槽位并向目标窗口发消息触发 shellcode | 无 | 已交付 |
| R-C2X-28 | 反射式 DLL 加载（反射加载器骨架）<br>[注入/反射式DLL加载.md](注入/反射式DLL加载.md) | 在内存中解析 PE 重定位与导入、复制节区并调用 DllMain 的反射式 DLL 加载骨架 | 无 | 已交付 |
| R-C2X-147 | 全局钩子注入<br>[../../../网络流量/控制通道与远程任务/代码卡/全局钩子注入.md](../../../网络流量/控制通道与远程任务/代码卡/全局钩子注入.md)| 加载 DLL 并安装 WH_GETMESSAGE 全局钩子，在钩子过程转发调用或对照 WH_KEYBOARD_LL 行为 | 无 | 已交付 |
| R-C2X-148 | 线程执行劫持<br>[../../../网络流量/控制通道与远程任务/代码卡/线程执行劫持.md](../../../网络流量/控制通道与远程任务/代码卡/线程执行劫持.md)| 挂起目标线程、读取并改写上下文 RIP 指向 trampoline/shellcode，再恢复线程执行 | 无 | 已交付 |
| R-C2X-149 | 特殊用户 APC 注入<br>[../../../网络流量/控制通道与远程任务/代码卡/特殊用户APC注入.md](../../../网络流量/控制通道与远程任务/代码卡/特殊用户APC注入.md)| 向目标线程排队用户态 APC，利用可告警等待或 Suspend/Resume 触发 Shellcode/APC 例程 | 无 | 已交付 |
| R-C2X-150 | Atom 表注入<br>[../../../网络流量/控制通道与远程任务/代码卡/Atom表注入.md](../../../网络流量/控制通道与远程任务/代码卡/Atom表注入.md)| 用 GlobalAddAtomW 存放编码数据，经 NtQueueApcThread 调用 GlobalGetAtomNameW 写入目标并触发执行 | 无 | 已交付 |
| R-C2X-151 | 回调函数注入<br>[../../../网络流量/控制通道与远程任务/代码卡/回调函数注入.md](../../../网络流量/控制通道与远程任务/代码卡/回调函数注入.md)| 分配回调型 shellcode 并以 EnumWindows/EnumResourceTypesW 等系统枚举 API 为远线程入口触发回调 | 无 | 已交付 |
| R-C2X-152 | 窗口过程替换注入<br>[../../../网络流量/控制通道与远程任务/代码卡/窗口过程替换注入.md](../../../网络流量/控制通道与远程任务/代码卡/窗口过程替换注入.md)| 在目标进程内远线程调用 SetWindowLongPtrW 替换窗口过程，新过程透传旧过程并可恢复 | 无 | 已交付 |
| R-C2X-153 | 异常处理执行链注入<br>[../../../网络流量/控制通道与远程任务/代码卡/异常处理执行链注入.md](../../../网络流量/控制通道与远程任务/代码卡/异常处理执行链注入.md)| 用 VEH/SEH 异常处理链执行载荷：远线程注册 VEH，抛出自定义异常码并在处理器内改 RIP 执行 | 无 | 已交付 |
| R-C2X-154 | Instrumentation Callback 执行劫持<br>[../../../网络流量/控制通道与远程任务/代码卡/InstrumentationCallback执行劫持.md](../../../网络流量/控制通道与远程任务/代码卡/InstrumentationCallback执行劫持.md)| 用 NtSetInformationProcess(ProcessInstrumentationCallback) 设置每线程内核返回用户态回调 stub 并清理 | 无 | 已交付 |
| R-C2X-155 | 模块镂空与 Phantom DLL<br>[../../../网络流量/控制通道与远程任务/代码卡/模块镂空与PhantomDLL.md](../../../网络流量/控制通道与远程任务/代码卡/模块镂空与PhantomDLL.md)| 加载合法模块后改写其 .text/入口为 shellcode/PE 内容，或经 Section 映射 Phantom DLL 后执行 | 无 | 已交付 |
| R-C2X-156 | 节映射注入增强<br>[../../../网络流量/控制通道与远程任务/代码卡/节映射注入增强.md](../../../网络流量/控制通道与远程任务/代码卡/节映射注入增强.md)| 用 NtCreateSection/NtMapViewOfSection 把匿名或完整 PE 节映射到目标并处理重定位/导入后起线程 | 无 | 已交付 |
| R-C2X-157 | 事务镂空注入<br>[../../../网络流量/控制通道与远程任务/代码卡/事务镂空注入.md](../../../网络流量/控制通道与远程任务/代码卡/事务镂空注入.md)| 在 TxF 事务文件上写入替换 PE 并创建 Section 映射到目标，利用事务回滚保持磁盘原文件不变 | 无 | 已交付 |
| R-C2X-158 | 入口点覆写注入<br>[../../../网络流量/控制通道与远程任务/代码卡/入口点覆写注入.md](../../../网络流量/控制通道与远程任务/代码卡/入口点覆写注入.md)| 挂起创建宿主进程，定位入口点写入跳转补丁到 shellcode，恢复线程并在返回时恢复原字节 | 无 | 已交付 |
| R-C2X-159 | 跨进程注入权限准备<br>[../../../网络流量/控制通道与远程任务/代码卡/跨进程注入权限准备.md](../../../网络流量/控制通道与远程任务/代码卡/跨进程注入权限准备.md)| 启用 SeDebugPrivilege 并逐项预检目标保护级别、缓解策略、完整性与会话，输出可注入结论 | 无 | 已交付 |
| R-C2X-160 | LdrLoadDll 反射调用注入<br>[../../../网络流量/控制通道与远程任务/代码卡/LdrLoadDll反射调用注入.md](../../../网络流量/控制通道与远程任务/代码卡/LdrLoadDll反射调用注入.md)| 构造参数块并远线程调用 ntdll!LdrLoadDll 在目标进程加载自备 DLL 全路径，读回 NTSTATUS 与模块句柄 | 35 | 已交付 |
| R-C2X-161 | 间接系统调用与调用栈伪造组合注入<br>[../../../网络流量/控制通道与远程任务/代码卡/间接系统调用与栈伪造注入.md](../../../网络流量/控制通道与远程任务/代码卡/间接系统调用与栈伪造注入.md)| 组合 SSN 解析、间接系统调用桩与伪造调用栈，依次完成内存分配、写入、改保护与线程创建 | 33、36 | 已交付 |
| R-C2X-162 | 注入清理与回滚<br>[../../../网络流量/控制通道与远程任务/代码卡/注入清理与回滚.md](../../../网络流量/控制通道与远程任务/代码卡/注入清理与回滚.md)| 按 UndoRecord 顺序恢复注入改写字节、内存保护、释放内存、卸载 DLL/钩子/异常链并关闭句柄 | 无 | 已交付 |
| R-C2X-163 | WOW64 跨架构注入<br>[../../../网络流量/控制通道与远程任务/代码卡/WOW64跨架构注入.md](../../../网络流量/控制通道与远程任务/代码卡/WOW64跨架构注入.md)| 用 IsWow64Process2 与 WOW64 上下文/PEB 读取，向 WOW64 目标写入并执行 32 位 shellcode | 无 | 已交付 |
| R-C2X-164 | NtContinue 上下文恢复注入<br>[../../../网络流量/控制通道与远程任务/代码卡/NtContinue上下文恢复注入.md](../../../网络流量/控制通道与远程任务/代码卡/NtContinue上下文恢复注入.md)| 构造目标 CONTEXT 并通过 NtContinue/RtlRestoreContext（可经 APC）恢复上下文跳转执行 shellcode | 无 | 已交付 |
| R-C2X-165 | 注入目标探测与安全选择<br>[../../../网络流量/控制通道与远程任务/代码卡/注入目标探测与安全选择.md](../../../网络流量/控制通道与远程任务/代码卡/注入目标探测与安全选择.md)| 枚举进程并读取架构、会话、保护类型、缓解策略、完整性级别与窗口/模块信息，打分排序注入候选 | 无 | 已交付 |
| R-C2X-166 | 注入验证靶进程与观测脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/注入验证靶进程与观测脚本.md](../../../网络流量/控制通道与远程任务/代码卡/注入验证靶进程与观测脚本.md)| 自备 GUI/console/alertable 靶进程与观测脚本，统计私有可执行页和日志标记验证注入卡结果 | 无 | 已交付 |

## `loader/`（R-C2X-39–42）

**目录用途**：加载器与载荷外壳的总目录，本层放 39–42 四张基础加载卡（加密外壳、.NET 反射、BOF/COFF、Go shellcode），下级目录放脚本加载、PE 加载与多语言加载器。

**依赖顺序**：先读 D02；39–42 为后续脚本/PE 加载与多语言实现的基础，按输入载荷类型直接选用；脚本宿主与 PE/多语言扩展见下级 `dotnet/`、`scripts/`、`pe/`、`multi/`。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-39 | 载荷加密外壳与解密桩<br>[loader/加密载荷外壳.md](loader/加密载荷外壳.md) | 生成侧 XOR/RC4/AES 加密 shellcode 存资源，运行侧取密钥解密到可执行内存并调用 | 无 | 已交付 |
| R-C2X-40 | .NET 反射加载器<br>[loader/DotNet反射加载器.md](loader/DotNet反射加载器.md) | C# 从资源或下载读取程序集字节，用 Assembly.Load 并反射调用入口点 | 无 | 已交付 |
| R-C2X-41 | BOF/COFF 内存加载器<br>[loader/BOF与COFF加载器.md](loader/BOF与COFF加载器.md) | 解析 COFF 节表、重定位与外部符号，在内存复制节区并调用 BOF 入口 | 无 | 已交付 |
| R-C2X-42 | Go Shellcode 加载器<br>[loader/GoShellcode加载器.md](loader/GoShellcode加载器.md) | Go 分配 RW/RWX 内存写入 shellcode 并调用 CreateThread 执行，说明交叉编译与静态特征 | 无 | 已交付 |

## `loader/dotnet/`（R-C2X-167–170、178–179）

**目录用途**：.NET/CLR 与 MSBuild、InstallUtil 执行链：反射加载增强、Add-Type 内存编译、Profiling API/JIT hook 与方法体替换、MSBuild 内联任务、InstallUtil 安装器类。

**依赖顺序**：先读 D02；167 承接 40 的反射加载，169 是 170 的 profiler/JIT 基础设施；168、178–179 为独立执行链，按需选读。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-167 | .NET 反射加载器增强<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/反射加载器增强.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/反射加载器增强.md)| 用 AssemblyResolve 或 AssemblyLoadContext 从嵌入资源/内存加载依赖，避免依赖回落到磁盘 | 40 | 已交付 |
| R-C2X-168 | .NET 无文件执行：Add-Type 内存编译<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/AddType内存编译.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/AddType内存编译.md)| 用 PowerShell Add-Type 编译并反射调用 C# 源码，说明 Roslyn/CodeDom 临时产物与失败分支 | 无 | 已交付 |
| R-C2X-169 | CLR Profiling API + JIT hook 骨架<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR分析器JITHook骨架.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR分析器JITHook骨架.md)| 实现 ICorProfilerCallback 的 JITCompilationStarted 回调并说明 profiler 环境变量加载与失败分支 | 无 | 已交付 |
| R-C2X-170 | CLR 方法体替换<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR方法体替换.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/CLR方法体替换.md)| 在 JITCompilationStarted 中用 GetILFunctionBody/SetILFunctionBody 或 ReJIT 替换目标方法 IL | 169 | 已交付 |
| R-C2X-178 | MSBuild 内联任务执行配置<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/MSBuild内联任务.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/MSBuild内联任务.md)| 编写 .proj 使用 CodeTaskFactory/RoslynCodeTaskFactory 内联任务启动进程并用 MSBuild 执行 | 无 | 已交付 |
| R-C2X-179 | InstallUtil 安装器类执行链<br>[../../../网络流量/控制通道与远程任务/代码卡/dotnet/InstallUtil安装器类.md](../../../网络流量/控制通道与远程任务/代码卡/dotnet/InstallUtil安装器类.md)| 编译带 RunInstaller 的 Installer 类并在 Uninstall 中启动进程，用 InstallUtil /U 触发 | 无 | 已交付 |

## `loader/scripts/`（R-C2X-171–177、180–181）

**目录用途**：脚本宿主与投递包装：PowerShell 编码/下载 cradle、Runspace 内存加载、CLM 探测、VBScript/JScript、HTA、WSF、Regsvr32 scriptlet/LOLBIN 对照、LNK 快捷方式、自解压/ISO 投递包装。

**依赖顺序**：D02 后按宿主选读；171–173 为 PowerShell 三条路线（执行、内存加载、CLM 状态探测），174–177 为 WSH/HTA/WSF/Regsvr32 脚本宿主，180–181 为投递包装；脚本宿主卡依赖对应系统组件与执行策略条件。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-171 | PowerShell 编码执行与下载 cradle<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/编码命令下载执行链.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/编码命令下载执行链.md)| 生成/执行 Base64 编码 PowerShell 命令或用 WebClient/Invoke-WebRequest 下载并 iex | 无 | 已交付 |
| R-C2X-172 | PowerShell Runspace/反射内存加载<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/Runspace内存加载.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/Runspace内存加载.md)| 用 Assembly.Load(byte[]) 反射调用入口，或用 Runspace 并发执行脚本并说明清理顺序 | 无 | 已交付 |
| R-C2X-173 | PowerShell 约束语言模式（CLM）状态探测脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/约束语言模式探测.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/约束语言模式探测.md)| 探测 PowerShell LanguageMode、环境锁定策略与关键类型/命令可用性并输出 JSON | 无 | 已交付 |
| R-C2X-174 | VBScript/JScript 脚本宿主加载<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/脚本宿主COM加载.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/脚本宿主COM加载.md)| 用 cscript/wscript 运行 VBScript/JScript，通过 WScript.Shell/ADODB.Stream 执行与写文件 | 无 | 已交付 |
| R-C2X-175 | HTA 应用启动链<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/HTA应用启动链.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/HTA应用启动链.md)| 用 mshta 加载 HTA 模板，经 WScript.Shell 或 MSXML 启动命令/下载载荷 | 无 | 已交付 |
| R-C2X-176 | WSF/JScript XML 脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/WSF脚本参数与COM.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/WSF脚本参数与COM.md)| 编写 .wsf 多语言 job，通过 cscript 参数、WScript.Shell 与 XMLHTTP 执行命令与下载 | 无 | 已交付 |
| R-C2X-177 | Regsvr32 scriptlet 启动链与 LOLBIN 对照<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/Regsvr32Scriptlet与LOLBIN对照.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/Regsvr32Scriptlet与LOLBIN对照.md)| 给出 regsvr32 scrobj.dll .sct scriptlet 模板并对照多种 LOLBIN 启动链与失败分支 | 无 | 已交付 |
| R-C2X-180 | LNK 快捷方式生成器<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/LNK快捷方式生成.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/LNK快捷方式生成.md)| 用 WScript.Shell COM 生成 LNK 快捷方式并设置目标、参数、工作目录、图标与窗口样式 | 无 | 已交付 |
| R-C2X-181 | 自解压/压缩包与 ISO/IMG 投递包装<br>[../../../网络流量/控制通道与远程任务/代码卡/scripts/自解压与镜像投递包装.md](../../../网络流量/控制通道与远程任务/代码卡/scripts/自解压与镜像投递包装.md)| 用 Compress-Archive、IExpress、oscdimg/IMAPI2 打包载荷与清单并校验 SHA-256 | 无 | 已交付 |

## `loader/pe/`（R-C2X-182–187）

**目录用途**：PE 加壳、导入隐藏/API 哈希解析、UUID/地址编码、分块解密加载、BOF Beacon API 模拟与 sRDI 风格反射加载。

**依赖顺序**：先读 D02；182–185 可独立使用（加壳、哈希解析、编码、分块解密），186 衔接 41 的 COFF 加载器，187 需自备 DLL 与靶场注入权限；与 39–42 的基础加载卡配套。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-182 | PE 加壳器骨架<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/PE加壳器骨架.md](../../../网络流量/控制通道与远程任务/代码卡/pe/PE加壳器骨架.md)| 读取 PE 节表新增可执行节、加密原节并把解密存根写入入口的加壳器骨架 | 无 | 已交付 |
| R-C2X-183 | PE 导入隐藏与 API 哈希解析加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/API哈希解析加载器.md](../../../网络流量/控制通道与远程任务/代码卡/pe/API哈希解析加载器.md)| 用编译期哈希遍历模块导出表解析 API，动态解析 VirtualAlloc/VirtualProtect/CreateThread 加载 shellcode | 无 | 已交付 |
| R-C2X-184 | Shellcode 编码器：UUID/IPv4/IPv6/MAC 编码与解码加载<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/UUID与地址编码加载.md](../../../网络流量/控制通道与远程任务/代码卡/pe/UUID与地址编码加载.md)| 把 shellcode 编码为 UUID/IPv4/IPv6/MAC 文本并解码回内存执行，校验长度与解码错误 | 无 | 已交付 |
| R-C2X-185 | Shellcode 分块加载与逐块解密<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/分块解密加载.md](../../../网络流量/控制通道与远程任务/代码卡/pe/分块解密加载.md)| 按带 magic/seq/CRC 的分块读取并 AES-CTR/ChaCha20 解密到预留内存，全部完成后改 RX 执行 | 无 | 已交付 |
| R-C2X-186 | BOF 扩展：Beacon API 模拟层<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/BOF运行器BeaconAPI模拟层.md](../../../网络流量/控制通道与远程任务/代码卡/pe/BOF运行器BeaconAPI模拟层.md)| 实现 BOF 使用的 BeaconDataParse/BeaconOutput/BeaconFormat 等 API 导出，供 COFF 运行器解析调用 | 41 | 已交付 |
| R-C2X-187 | 反射式 DLL 加载器（sRDI 风格转换与注入）<br>[../../../网络流量/控制通道与远程任务/代码卡/pe/sRDI风格反射DLL加载器.md](../../../网络流量/控制通道与远程任务/代码卡/pe/sRDI风格反射DLL加载器.md)| 将 DLL 转换为位置无关反射加载 shellcode，并用远线程注入目标后由存根重定位解析导入执行 | 无 | 已交付 |

## `loader/multi/`（R-C2X-188–190）

**目录用途**：多语言 Shellcode 加载器：Rust、Nim、Zig 实现及各自静态特征。

**依赖顺序**：先读 D02；188–190 彼此独立，分别为 Rust/Nim/Zig 工具链与自备 shellcode，与 42 的 Go 加载器并列对照。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-188 | Rust 版 Shellcode 加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/multi/RustShellcode加载器.md](../../../网络流量/控制通道与远程任务/代码卡/multi/RustShellcode加载器.md)| 用 Rust windows crate 分配、写入并 VirtualProtect shellcode 后 CreateThread 执行，记录静态特征 | 无 | 已交付 |
| R-C2X-189 | Nim 版 Shellcode 加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/multi/NimShellcode加载器.md](../../../网络流量/控制通道与远程任务/代码卡/multi/NimShellcode加载器.md)| 用 Nim winim 分配/写入 shellcode 并 CreateThread 执行，记录编译参数与静态特征 | 无 | 已交付 |
| R-C2X-190 | Zig 版 Shellcode 加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/multi/ZigShellcode加载器.md](../../../网络流量/控制通道与远程任务/代码卡/multi/ZigShellcode加载器.md)| 用 Zig std.os.windows 分配/保护 shellcode 并创建线程执行，记录编译参数与静态特征 | 无 | 已交付 |

## `规避/AMSI/`（R-C2X-29–30、191–194）

**目录用途**：AMSI 用户态规避：AmsiScanBuffer/AmsiOpenSession/AmsiInitialize 补丁、初始化失败与反射降级、Provider COM 注册劫持、硬件断点 AMSI 绕过。

**依赖顺序**：D02 后按补丁点选读；29–30 为基础用户态补丁与 PowerShell 降级，191–192 为其它导出补丁，193 为 Provider COM 链，194 使用 Dr/VEH 机制；均在自有靶场进程验证。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-29 | AMSI AmsiScanBuffer 内存补丁<br>[规避/AMSI/AmsiScanBuffer补丁.md](规避/AMSI/AmsiScanBuffer补丁.md) | 定位 amsi!AmsiScanBuffer 并写入返回 E_INVALIDARG 的补丁桩后恢复页保护 | 无 | 已交付 |
| R-C2X-30 | AMSI 初始化失败与反射降级<br>[规避/AMSI/AMSI反射降级.md](规避/AMSI/AMSI反射降级.md) | 通过 PowerShell 反射置位 AmsiUtils 初始化失败标志，或比较 -Version 2 降级条件 | 无 | 已交付 |
| R-C2X-191 | AMSI AmsiOpenSession 补丁<br>[../../../网络流量/控制通道与远程任务/代码卡/AMSI/AmsiOpenSession会话失效补丁.md](../../../网络流量/控制通道与远程任务/代码卡/AMSI/AmsiOpenSession会话失效补丁.md)| 补丁 amsi!AmsiOpenSession 使返回 E_INVALIDARG 或空会话桩，验证扫描失效并恢复页保护 | 无 | 已交付 |
| R-C2X-192 | AMSI AmsiInitialize 返回值补丁或空上下文<br>[../../../网络流量/控制通道与远程任务/代码卡/AMSI/AmsiInitialize返回失败补丁.md](../../../网络流量/控制通道与远程任务/代码卡/AMSI/AmsiInitialize返回失败补丁.md)| 补丁 amsi!AmsiInitialize 返回失败或清空上下文，使后续 AMSI 扫描链初始化失败 | 无 | 已交付 |
| R-C2X-193 | AMSI Provider COM 注册劫持（仅自备/靶场，写 CLSID 注册、加载与卸载）<br>[../../../网络流量/控制通道与远程任务/代码卡/AMSI/AMSIProvider注册劫持与卸载.md](../../../网络流量/控制通道与远程任务/代码卡/AMSI/AMSIProvider注册劫持与卸载.md)| 自写 IAntimalwareProvider COM DLL 并注册 HKLM/AMSI Providers 与 CLSID，验证宿主加载与卸载清理 | 无 | 已交付 |
| R-C2X-194 | 硬件断点 AMSI 绕过（Dr0 拦截 AmsiScanBuffer 返回 E_INVALIDARG，VEH 处理）<br>[../../../网络流量/控制通道与远程任务/代码卡/AMSI/硬件断点AMSI绕过.md](../../../网络流量/控制通道与远程任务/代码卡/AMSI/硬件断点AMSI绕过.md)| 用 Dr0 执行断点拦截 AmsiScanBuffer，在 VEH 中设置返回 E_INVALIDARG 并恢复执行 | 无 | 已交付 |

## `规避/ETW/`（R-C2X-31–32、195–199、206–207）

**目录用途**：ETW 用户态遥测规避与验证：EtwEventWrite/EtwEventWriteFull/NtTraceEvent、EtwEventWriteString、EtwEventWriteTransfer、EtwEventRegister、NtTraceControl、内核 TI 边界验证、遥测自检与事件日志清理验证。

**依赖顺序**：D02 后选读；31–32 与 195–198 为各 API 补丁，互不替代；199 验证内核路径覆盖边界（配合 31/32），206 对照 191–198 的 AMSI/ETW 补丁效果，207 为事件日志清理验证；均仅限隔离靶场。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-31 | ETW EtwEventWrite 补丁<br>[规避/ETW/EtwEventWrite补丁.md](规避/ETW/EtwEventWrite补丁.md) | 将 ntdll!EtwEventWrite 入口覆写为返回 0 的桩，说明受影响 Provider 与遥测盲区 | 无 | 已交付 |
| R-C2X-32 | ETW EtwEventWriteFull 与 NtTraceEvent 变体<br>[规避/ETW/NtTraceEvent与EtwEventWriteFull.md](规避/ETW/NtTraceEvent与EtwEventWriteFull.md) | 对照 EtwEventWriteFull 与 NtTraceEvent 补丁位置、返回码及内核 TI 路径不受影响 | 无 | 已交付 |
| R-C2X-195 | ETW EtwEventWriteString 补丁<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventWriteString补丁.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventWriteString补丁.md)| 将 ntdll!EtwEventWriteString 入口改为返回成功的桩并校验前后事件差异 | 无 | 已交付 |
| R-C2X-196 | ETW EtwEventWriteTransfer 补丁<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventWriteTransfer补丁.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventWriteTransfer补丁.md)| 定位并补丁 ntdll!EtwEventWriteTransfer，说明与其它 EtwEventWrite* 导出相互独立需分别处理 | 无 | 已交付 |
| R-C2X-197 | ETW EtwEventRegister 返回值篡改 / provider 用户态抑制<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventRegister返回值篡改.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/EtwEventRegister返回值篡改.md)| 篡改 EtwEventRegister 返回或 hook 注销指定 provider，抑制指定 GUID 的事件写入 | 无 | 已交付 |
| R-C2X-198 | NtTraceControl 停用指定 ETW 会话（仅靶场）<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/NtTraceControl停用会话.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/NtTraceControl停用会话.md)| 用 QueryAllTracesW/ControlTraceW 或 NtTraceControl 停止指定 ETW 会话并说明权限失败分支 | 无 | 已交付 |
| R-C2X-199 | ETW TI 与内核路径覆盖边界验证脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/TI内核路径覆盖边界验证.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/TI内核路径覆盖边界验证.md)| 用 logman/tracerpt 对照打补丁前后用户态与内核 TI 事件计数，记录内核路径不受用户态补丁影响 | 31、32 | 已交付 |
| R-C2X-206 | ETW/AMSI 遥测自检脚本（provider 枚举、事件缺失对照）<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/遥测自检脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/遥测自检脚本.md)| 用 logman/tracerpt 与 AMSI P/Invoke 对比补丁前后 provider 事件计数并输出缺失项 | 191–198 | 已交付 |
| R-C2X-207 | Windows 事件日志清理验证脚本（ClearEventLog/wevtutil，仅隔离靶场并附恢复）<br>[../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md](../../../网络流量/控制通道与远程任务/代码卡/ETW/事件日志清理验证脚本.md)| 备份后用 wevtutil/Clear-EventLog 清理指定日志并核对 1102/104 审计事件与恢复步骤 | 无 | 已交付 |

## `规避/syscall/`（R-C2X-33–34、208–212）

**目录用途**：系统调用与 SSN 解析：SysWhispers3 直接/间接 syscall、Halo's Gate/Hell's Gate、FreshyCalls、TartarusGate、RecycledGate、间接 syscall 桩与直接 syscall 注入链。

**依赖顺序**：D02 后先读 34/208/209 的 SSN 解析，再读 33/210/211 的调用桩，最后用 212 组合完整注入链；SSN 与 gadget 依赖目标 Windows 版本，写卡时须核对。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-33 | SysWhispers3 直接/间接系统调用<br>[规避/syscall/SysWhispers3直接与间接.md](规避/syscall/SysWhispers3直接与间接.md) | 生成直接/间接 syscall 汇编桩，用 SSN 调用 NtAllocateVirtualMemory/NtWriteVirtualMemory/NtCreateThreadEx | 无 | 已交付 |
| R-C2X-34 | Halo's Gate / Hell's Gate SSN 解析<br>[规避/syscall/SSN解析.md](规避/syscall/SSN解析.md) | 读取 ntdll 导出表，按入口指令提取 SSN 或在被 hook 时用相邻导出推算 | 无 | 已交付 |
| R-C2X-208 | FreshyCalls：按导出函数地址排序解析 SSN<br>[../../../网络流量/控制通道与远程任务/代码卡/syscall/FreshyCalls排序解析SSN.md](../../../网络流量/控制通道与远程任务/代码卡/syscall/FreshyCalls排序解析SSN.md)| 解析 ntdll 导出表收集 Nt*/Zw* 地址，排序后以目标下标推算 SSN 并用入口立即数自检 | 无 | 已交付 |
| R-C2X-209 | TartarusGate：检查 jmp 跳转模式提取 SSN<br>[../../../网络流量/控制通道与远程任务/代码卡/syscall/TartarusGate跳转提取SSN.md](../../../网络流量/控制通道与远程任务/代码卡/syscall/TartarusGate跳转提取SSN.md)| 检查目标 Nt* 入口跳转模式，若被 hook 则按邻近未 hook 桩的 SSN 与地址差推算 | 无 | 已交付 |
| R-C2X-210 | RecycledGate：复用 ntdll 网关/gadget 的系统调用<br>[../../../网络流量/控制通道与远程任务/代码卡/syscall/RecycledGate复用网关.md](../../../网络流量/控制通道与远程任务/代码卡/syscall/RecycledGate复用网关.md)| 解析目标 SSN 并在未 hook 的 ntdll 桩内寻找 syscall;ret gadget 作为复用网关调用系统调用 | 209 | 已交付 |
| R-C2X-211 | 间接系统调用桩（仅设置 eax/r10，跳到 ntdll `syscall; ret` gadget）<br>[../../../网络流量/控制通道与远程任务/代码卡/syscall/间接系统调用桩.md](../../../网络流量/控制通道与远程任务/代码卡/syscall/间接系统调用桩.md)| 定位 ntdll 桩内 syscall;ret gadget，汇编桩仅设置 r10/rax 后跳转执行并读 NTSTATUS | 208、209 | 已交付 |
| R-C2X-212 | 直接系统调用注入链（NtAllocateVirtualMemory → NtWriteVirtualMemory → NtCreateThreadEx 全 syscall）<br>[../../../网络流量/控制通道与远程任务/代码卡/syscall/直接系统调用注入链.md](../../../网络流量/控制通道与远程任务/代码卡/syscall/直接系统调用注入链.md)| 自建直接 syscall 桩，依次调用 NtAllocateVirtualMemory/NtWriteVirtualMemory/NtProtectVirtualMemory/NtCreateThreadEx 注入 | 208、209、211 | 已交付 |

## `规避/hook/`（R-C2X-35、200–205、225）

**目录用途**：用户态钩子与脱钩、硬件断点、缓解策略探测：ntdll 重映射、x64 inline hook 引擎、IAT/EAT hook、钩子扫描、ntdll 逐函数恢复、硬件断点 Hook、进程缓解策略探测、调试隐藏标志。

**依赖顺序**：D02 后按目的选读；35/203 为 ntdll 脱钩路线，200–202 为自建钩子/扫描/恢复，204 为硬件断点 Hook，205/225 为缓解策略与调试隐藏判读；写卡须在自有进程或隔离靶场验证。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-35 | ntdll 重映射解除用户态钩子<br>[规避/hook/ntdll重映射解除钩子.md](规避/hook/ntdll重映射解除钩子.md) | 从 KnownDlls 或 System32 映射干净 ntdll 副本并回写 .text 解除用户态钩子 | 无 | 已交付 |
| R-C2X-200 | x64 用户态 inline hook 引擎<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/x64内联钩子引擎.md](../../../网络流量/控制通道与远程任务/代码卡/hook/x64内联钩子引擎.md)| 分配近旁 trampoline、解码搬迁指令、修正相对寻址并写入 E9 跳转，支持卸载恢复 | 无 | 已交付 |
| R-C2X-201 | IAT/EAT Hook 与恢复<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/IAT与EAT钩子与恢复.md](../../../网络流量/控制通道与远程任务/代码卡/hook/IAT与EAT钩子与恢复.md)| 解析导入/导出表改写 IAT 槽位或 EAT 函数 RVA，记录原值并支持恢复与延迟导入说明 | 无 | 已交付 |
| R-C2X-202 | 用户态钩子扫描器（磁盘与内存节区比对、EDR 模块与钩子清单）<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/用户态钩子扫描器.md](../../../网络流量/控制通道与远程任务/代码卡/hook/用户态钩子扫描器.md)| 比对进程模块内存与磁盘节区差异、解析跳转与 IAT/硬件断点，输出钩子与模块清单 | 无 | 已交付 |
| R-C2X-203 | ntdll 按函数脱钩恢复（从干净副本/ KnownDlls 逐函数恢复被 hook 导出）<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/ntdll逐函数脱钩恢复.md](../../../网络流量/控制通道与远程任务/代码卡/hook/ntdll逐函数脱钩恢复.md)| 从 KnownDlls 或文件映射 ntdll 干净副本，按导出函数逐段比对并恢复被 hook 代码 | 无 | 已交付 |
| R-C2X-204 | 硬件断点 Hook（Dr0–Dr7 + SetThreadContext + VEH 转发）<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/硬件断点Hook与VEH转发.md](../../../网络流量/控制通道与远程任务/代码卡/hook/硬件断点Hook与VEH转发.md)| 用调试寄存器设置执行断点，VEH 捕获单步异常并转发/改参，卸载时清除 Dr 与 VEH | 无 | 已交付 |
| R-C2X-205 | 进程缓解策略探测（CFG/CET/Shadow Stack/ACG 查询与判读）<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/进程缓解策略探测.md](../../../网络流量/控制通道与远程任务/代码卡/hook/进程缓解策略探测.md)| 用 GetProcessMitigationPolicy 查询 CFG、CET、ACG 等策略并判读对注入/栈伪造的影响 | 无 | 已交付 |
| R-C2X-225 | PEB/线程隐藏标志与 NtSetInformationThread(ThreadHideFromDebugger)<br>[../../../网络流量/控制通道与远程任务/代码卡/hook/调试隐藏标志与ThreadHideFromDebugger.md](../../../网络流量/控制通道与远程任务/代码卡/hook/调试隐藏标志与ThreadHideFromDebugger.md)| 读写 PEB BeingDebugged/NtGlobalFlag 与堆标志，并调用 NtSetInformationThread 隐藏线程 | 无 | 已交付 |

## `规避/spoof/`（R-C2X-36、213–215）

**目录用途**：调用栈与线程栈伪造：基础调用栈伪造、SilentMoonwalk 风格系统调用栈构造、挂起线程栈帧伪造与 ThreadStackSpoofer 睡眠隐藏。

**依赖顺序**：先读 D02；36 为基础调用栈伪造，213 需在 210/211 的间接系统调用之上组合，214–215 为线程栈伪造与睡眠隐藏变体，均需按版本核对栈布局与 CET 限制。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-36 | 调用栈伪造<br>[规避/spoof/调用栈伪造.md](规避/spoof/调用栈伪造.md) | 构造指向 BaseThreadInitThunk/RtlUserThreadStart 的伪造返回地址链并跳入目标函数，说明 CET 限制 | 无 | 已交付 |
| R-C2X-213 | 系统调用 + 调用栈伪造组合（SilentMoonwalk 风格栈帧构造）<br>[../../../网络流量/控制通道与远程任务/代码卡/spoof/SilentMoonwalk栈帧构造.md](../../../网络流量/控制通道与远程任务/代码卡/spoof/SilentMoonwalk栈帧构造.md)| 解析 .pdata/UNWIND_INFO 合成合法调用栈帧，切换到合成栈后经间接系统调用执行并恢复 | 210、211 | 已交付 |
| R-C2X-214 | 线程栈伪造（挂起线程构造返回地址链后恢复）<br>[../../../网络流量/控制通道与远程任务/代码卡/spoof/挂起线程栈帧伪造.md](../../../网络流量/控制通道与远程任务/代码卡/spoof/挂起线程栈帧伪造.md)| 挂起新建或既有线程，在栈上构造 BaseThreadInitThunk/RtlUserThreadStart 返回链并改上下文恢复 | 无 | 已交付 |
| R-C2X-215 | ThreadStackSpoofer（睡眠期间隐藏线程调用栈）<br>[../../../网络流量/控制通道与远程任务/代码卡/spoof/ThreadStackSpoofer睡眠隐藏.md](../../../网络流量/控制通道与远程任务/代码卡/spoof/ThreadStackSpoofer睡眠隐藏.md)| hook Sleep/NtDelayExecution，在睡眠期间替换返回地址为合法帧、唤醒后恢复原栈 | 无 | 已交付 |

## `规避/sleep/`（R-C2X-37–38、216–218、224）

**目录用途**：睡眠混淆与内存对照：Ekko 计时器、Foliage/Fiber、Ekko NtContinue 变体、Foliage APX/异常触发变体、可等待计时器 NtContinue 睡眠混淆、睡眠混淆检测对照脚本。

**依赖顺序**：D02 后先读 37–38 的两种基础睡眠混淆，216–218 为 ROP/NtContinue 变体，224 用只读扫描脚本对照 216–218 加密期/唤醒期差异；均需匹配目标版本 gadget。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-37 | Ekko 计时器睡眠混淆<br>[规避/sleep/Ekko计时器.md](规避/sleep/Ekko计时器.md) | 用 CreateTimerQueueTimer 回调与 NtContinue 上下文链在睡眠期加密载荷内存并恢复执行 | 无 | 已交付 |
| R-C2X-38 | Foliage 与 Fiber 睡眠混淆<br>[规避/sleep/Foliage与Fiber.md](规避/sleep/Foliage与Fiber.md) | 用 Fiber 切换与 APC/延迟回调在等待期间加密内存、唤醒后解密恢复 | 无 | 已交付 |
| R-C2X-216 | Ekko 变体：ROP/NtContinue sleep mask<br>[../../../网络流量/控制通道与远程任务/代码卡/sleep/Ekko变体NtContinue睡眠掩码.md](../../../网络流量/控制通道与远程任务/代码卡/sleep/Ekko变体NtContinue睡眠掩码.md)| 预置多个 ROP CONTEXT，经 NtContinue 驱动 VirtualProtect/SystemFunction032 加密等待、解密与恢复 | 37 | 已交付 |
| R-C2X-217 | Foliage APX/异常触发变体睡眠混淆<br>[../../../网络流量/控制通道与远程任务/代码卡/sleep/FoliageAPX异常触发睡眠混淆.md](../../../网络流量/控制通道与远程任务/代码卡/sleep/FoliageAPX异常触发睡眠混淆.md)| 用挂起线程、APC 链或异常触发驱动 NtContinue CONTEXT 链完成睡眠期加解密 | 38 | 已交付 |
| R-C2X-218 | CreateWaitableTimerEx + SetWaitableTimer + NtContinue 睡眠混淆<br>[../../../网络流量/控制通道与远程任务/代码卡/sleep/可等待计时器NtContinue睡眠混淆.md](../../../网络流量/控制通道与远程任务/代码卡/sleep/可等待计时器NtContinue睡眠混淆.md)| 用高分辨率可等待计时器等待并配合 NtContinue CONTEXT 链在睡眠期加密/解密载荷 | 无 | 已交付 |
| R-C2X-224 | 睡眠混淆检测对照脚本（加密期/唤醒期内存扫描与 VAD 对照）<br>[../../../网络流量/控制通道与远程任务/代码卡/sleep/睡眠混淆内存对照扫描脚本.md](../../../网络流量/控制通道与远程任务/代码卡/sleep/睡眠混淆内存对照扫描脚本.md)| 周期采样目标 VAD 保护、类型、内存熵与特征计数，对照加密期与唤醒期变化输出 CSV | 216–218 | 已交付 |

## `规避/memory/`（R-C2X-219–222）

**目录用途**：内存与字符串混淆：堆加密容器、PAGE_NOACCESS/VEH 分页守卫、私有可执行页最小化与映像节偏好、编译期字符串加密与栈解密。

**依赖顺序**：D02 后各卡独立；219/222 处理堆与字符串明文，220 按页异常解密，221 处理内存类型与映像偏好，可与 37/38、216–218 睡眠混淆组合。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-219 | 堆加密与敏感字符串隐藏（堆分配加密容器、按需解密）<br>[../../../网络流量/控制通道与远程任务/代码卡/memory/堆加密容器与按需解密.md](../../../网络流量/控制通道与远程任务/代码卡/memory/堆加密容器与按需解密.md)| 实现按需解密的堆加密容器，密钥派生后仅在栈 RAII 缓冲短暂明文并清零 | 无 | 已交付 |
| R-C2X-220 | PAGE_NOACCESS/VEH 分页守卫按需解密执行<br>[../../../网络流量/控制通道与远程任务/代码卡/memory/分页守卫按需解密执行.md](../../../网络流量/控制通道与远程任务/代码卡/memory/分页守卫按需解密执行.md)| 把加密页设为 PAGE_NOACCESS，在 VEH 捕获访问异常时按页解密、改保护并继续执行 | 无 | 已交付 |
| R-C2X-221 | 内存伪装与模块偏好（私有可执行页最小化、映像节区偏好、映射合法性）<br>[../../../网络流量/控制通道与远程任务/代码卡/memory/私有可执行页与映像节偏好.md](../../../网络流量/控制通道与远程任务/代码卡/memory/私有可执行页与映像节偏好.md)| 最小化私有可执行页，改用合法映像节区映射/改写并用 VirtualQuery 校验内存类型 | 无 | 已交付 |
| R-C2X-222 | 编译期字符串加密与运行时栈解密（宏/模板实现）<br>[../../../网络流量/控制通道与远程任务/代码卡/memory/编译期字符串加密与栈解密.md](../../../网络流量/控制通道与远程任务/代码卡/memory/编译期字符串加密与栈解密.md)| 用 constexpr 模板加密字符串宏并在运行时解密到栈 RAII 缓冲，使用后清零 | 无 | 已交付 |

## `规避/handle/`（R-C2X-223）

**目录用途**：句柄权限降级与冗余句柄清理，减少高权限句柄暴露。

**依赖顺序**：D02 后使用；在打开目标进程/线程/令牌句柄的注入或后渗透卡之后配合，按最小权限降级并及时关闭。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-223 | 句柄权限降级与冗余句柄清理<br>[../../../网络流量/控制通道与远程任务/代码卡/handle/句柄权限降级与冗余句柄清理.md](../../../网络流量/控制通道与远程任务/代码卡/handle/句柄权限降级与冗余句柄清理.md)| 将全权限进程句柄降级为最小权限副本，及时关闭 Section/文件/令牌句柄并核验句柄表 | 无 | 已交付 |

## `端点对抗/`（R-C2X-248–261）

**目录用途**：端点产品、内核与硬件对抗（仅隔离测试虚拟机）：测试驱动加载、内核通知回调、Minifilter、BYOVD、进程挂起、句柄复制、EDR 模块/钩子/服务/驱动只读采集、遥测断档验证、驱动完整性/缓解状态检查、硬件断点组合验证、检测映射边界与清理恢复。

**依赖顺序**：D02 后先做 248 自备驱动加载基线，再做 249–251 通知回调/Minifilter/BYOVD，252–259 为只读或自备进程验证，260 汇总映射与边界，261 做清理恢复；全部需隔离 VM、快照与测试签名条件。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-248 | 自备测试驱动加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/自备测试驱动加载器.md](../../../网络流量/控制通道与远程任务/代码卡/自备测试驱动加载器.md)| 用 SCM 或注册表+NtLoadDriver 加载/卸载测试签名驱动并记录各失败返回码 | 无 | 已交付 |
| R-C2X-249 | 内核进程/线程通知回调注册与注销<br>[../../../网络流量/控制通道与远程任务/代码卡/内核进程线程通知回调.md](../../../网络流量/控制通道与远程任务/代码卡/内核进程线程通知回调.md)| 编写驱动注册/注销进程、映像加载与线程创建通知回调，仅用日志观测不改判定 | 248 | 已交付 |
| R-C2X-250 | Minifilter 文件回调骨架<br>[../../../网络流量/控制通道与远程任务/代码卡/Minifilter文件回调骨架.md](../../../网络流量/控制通道与远程任务/代码卡/Minifilter文件回调骨架.md)| 注册并启动 Minifilter，在 PreCreate 等回调记录文件名后返回不拦截状态，卸载注销 | 248 | 已交付 |
| R-C2X-251 | BYOVD 服务加载与 IOCTL 调用骨架<br>[../../../网络流量/控制通道与远程任务/代码卡/BYOVD服务加载与IOCTL调用.md](../../../网络流量/控制通道与远程任务/代码卡/BYOVD服务加载与IOCTL调用.md)| 用 SCM 加载自备/旧版测试驱动并通过 CreateFile/DeviceIoControl 发送 IOCTL 后停止删除服务 | 无 | 已交付 |
| R-C2X-252 | 进程挂起/冻结类验证<br>[../../../网络流量/控制通道与远程任务/代码卡/进程挂起与恢复验证.md](../../../网络流量/控制通道与远程任务/代码卡/进程挂起与恢复验证.md)| 用 NtSuspendProcess/NtResumeProcess 或线程挂起恢复自备测试进程并保证异常路径恢复 | 无 | 已交付 |
| R-C2X-253 | 句柄复制与进程访问验证<br>[../../../网络流量/控制通道与远程任务/代码卡/句柄复制与进程访问验证.md](../../../网络流量/控制通道与远程任务/代码卡/句柄复制与进程访问验证.md)| 在自备进程间 DuplicateHandle 复制句柄并枚举/关闭非必要句柄，核对句柄计数变化 | 无 | 已交付 |
| R-C2X-254 | EDR 用户态模块与钩子清单采集<br>[../../../网络流量/控制通道与远程任务/代码卡/EDR模块与钩子清单采集.md](../../../网络流量/控制通道与远程任务/代码卡/EDR模块与钩子清单采集.md)| 枚举进程模块并读取 ntdll 导出前导字节判 inline hook，输出模块签名与疑似钩子报告 | 无 | 已交付 |
| R-C2X-255 | 内核通知移除后的遥测断档验证<br>[../../../网络流量/控制通道与远程任务/代码卡/内核通知移除遥测断档验证.md](../../../网络流量/控制通道与远程任务/代码卡/内核通知移除遥测断档验证.md)| 用自备通知回调驱动移除进程/映像回调并对照日志与系统事件计数验证遥测覆盖差异 | 249 | 已交付 |
| R-C2X-256 | 驱动完整性与缓解状态检测脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/驱动完整性与缓解状态判读.md](../../../网络流量/控制通道与远程任务/代码卡/驱动完整性与缓解状态判读.md)| 只读采集 Secure Boot、VBS/HVCI、testsigning 与驱动签名/过滤驱动基线并输出 CSV | 无 | 已交付 |
| R-C2X-257 | PatchGuard/驱动兼容性探测<br>[../../../网络流量/控制通道与远程任务/代码卡/PatchGuard与驱动兼容性探测.md](../../../网络流量/控制通道与远程任务/代码卡/PatchGuard与驱动兼容性探测.md)| 只读记录 OS build/UBR、testsigning、驱动签名与加载返回码和事件，判读兼容性而不修改内核 | 无 | 已交付 |
| R-C2X-258 | 硬件断点 Hook 组合验证<br>[../../../网络流量/控制通道与远程任务/代码卡/硬件断点Hook组合验证.md](../../../网络流量/控制通道与远程任务/代码卡/硬件断点Hook组合验证.md)| 在自备进程组合 Dr0 执行断点与软件 E9 trampoline，VEH 捕获单步异常并恢复调试寄存器 | 204 | 已交付 |
| R-C2X-259 | EDR 进程/服务/驱动状态只读采集脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/EDR进程服务驱动状态采集.md](../../../网络流量/控制通道与远程任务/代码卡/EDR进程服务驱动状态采集.md)| 只读枚举服务、进程模块、系统驱动、过滤驱动与 Defender 状态并输出基线 | 无 | 已交付 |
| R-C2X-260 | 端点对抗检测映射与边界说明<br>[../../../网络流量/控制通道与远程任务/代码卡/端点对抗检测映射与边界说明.md](../../../网络流量/控制通道与远程任务/代码卡/端点对抗检测映射与边界说明.md)| 校验端点对抗卡到遥测来源、ATT&CK ID、可见性与隔离边界的映射配置并输出缺口报告 | 248–259 | 已交付 |
| R-C2X-261 | 内核驱动实验清理与恢复脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/内核驱动实验清理与恢复.md](../../../网络流量/控制通道与远程任务/代码卡/内核驱动实验清理与恢复.md)| 按顺序卸载过滤器/驱动、删除服务与注册表、撤销 testsigning 并复核快照和系统状态 | 248–260 | 已交付 |

## `跨平台/`（R-C2X-262–275）

**目录用途**：跨平台规避与云容器旁路：Linux memfd/ld.so.preload/.init_array/systemd/cron/auditd、macOS DYLD/dylib/launchd/Mach-O/quarantine/TCC、Kubernetes Pod 回连与令牌读取、云审计日志弱化验证、跨平台植入体骨架与实验清理。

**依赖顺序**：D02 后按平台选读 262–273（先备份/快照、后清理）；274 为跨平台 Go 植入体骨架，275 汇总 262–274 的证据打包与清理恢复；云/K8s 卡仅用授权测试租户与自建靶场。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-262 | Linux memfd_create 无文件加载<br>[../../../网络流量/控制通道与远程任务/代码卡/memfd_create无文件加载.md](../../../网络流量/控制通道与远程任务/代码卡/memfd_create无文件加载.md)| 用 memfd_create 写入 ELF/脚本并经 fexecve/execveat 执行，说明 seccomp 与 sysctl 失败分支 | 无 | 已交付 |
| R-C2X-263 | Linux ld.so.preload 与 LD_PRELOAD 用户态劫持<br>[../../../网络流量/控制通道与远程任务/代码卡/ld.so.preload与LD_PRELOAD劫持.md](../../../网络流量/控制通道与远程任务/代码卡/ld.so.preload与LD_PRELOAD劫持.md)| 编写 constructor 转发符号的 libhook.so，通过 LD_PRELOAD 或 /etc/ld.so.preload 加载并备份清理 | 无 | 已交付 |
| R-C2X-264 | Linux .init_array 构造器注入与 ELF 修补<br>[../../../网络流量/控制通道与远程任务/代码卡/ELF构造器注入与修补.md](../../../网络流量/控制通道与远程任务/代码卡/ELF构造器注入与修补.md)| 构造 constructor 或修补 ELF .init_array 槽位加入载荷，并用 readelf 校验与备份恢复 | 无 | 已交付 |
| R-C2X-265 | Linux systemd 服务与定时器持久化<br>[../../../网络流量/控制通道与远程任务/代码卡/systemd服务与定时器持久化.md](../../../网络流量/控制通道与远程任务/代码卡/systemd服务与定时器持久化.md)| 编写并启用 systemd service/timer 单元运行自备测试程序，记录日志并完整 disable/删除清理 | 无 | 已交付 |
| R-C2X-266 | Linux cron/at 与 shell 启动脚本持久化<br>[../../../网络流量/控制通道与远程任务/代码卡/cron与启动脚本持久化.md](../../../网络流量/控制通道与远程任务/代码卡/cron与启动脚本持久化.md)| 配置用户 crontab、/etc/cron.d、at 任务或 shell 启动脚本，先备份并演示清理还原 | 无 | 已交付 |
| R-C2X-267 | Linux auditd/eBPF 遥测限制验证<br>[../../../网络流量/控制通道与远程任务/代码卡/Linux审计与eBPF遥测限制验证.md](../../../网络流量/控制通道与远程任务/代码卡/Linux审计与eBPF遥测限制验证.md)| 备份审计配置后逐项验证停止 auditd/auditctl 弱化与 eBPF 权限限制，并立即恢复核对 | 无 | 已交付 |
| R-C2X-268 | macOS DYLD_INSERT_LIBRARIES 与 dylib 劫持<br>[../../../网络流量/控制通道与远程任务/代码卡/DYLD注入与dylib劫持.md](../../../网络流量/控制通道与远程任务/代码卡/DYLD注入与dylib劫持.md)| 编译 constructor dylib 通过 DYLD_INSERT_LIBRARIES 或搜索路径劫持加载自备程序并说明 hardened runtime 限制 | 无 | 已交付 |
| R-C2X-269 | macOS launchd LaunchAgent/LaunchDaemon 持久化<br>[../../../网络流量/控制通道与远程任务/代码卡/launchd持久化配置与清理.md](../../../网络流量/控制通道与远程任务/代码卡/launchd持久化配置与清理.md)| 编写并 bootstrap LaunchAgent/LaunchDaemon plist 运行自备程序，plutil 校验并 bootout 清理 | 无 | 已交付 |
| R-C2X-270 | macOS Mach-O 内存加载器<br>[../../../网络流量/控制通道与远程任务/代码卡/MachO内存加载器.md](../../../网络流量/控制通道与远程任务/代码卡/MachO内存加载器.md)| 用 mmap/mprotect（arm64 MAP_JIT）分配匿名内存加载并执行自备 Mach-O/位置无关载荷 | 无 | 已交付 |
| R-C2X-271 | macOS quarantine 与 TCC 状态只读检查脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/quarantine与TCC状态检查.md](../../../网络流量/控制通道与远程任务/代码卡/quarantine与TCC状态检查.md)| 只读检查 quarantine 属性、TCC.db 授权项、SIP 与 Gatekeeper 状态并输出 JSON | 无 | 已交付 |
| R-C2X-272 | Kubernetes Pod 内 C2 回连与投影令牌读取<br>[../../../网络流量/控制通道与远程任务/代码卡/Pod回连与令牌读取.md](../../../网络流量/控制通道与远程任务/代码卡/Pod回连与令牌读取.md)| 在 kind/k3d 靶场创建 ServiceAccount 与 NetworkPolicy，Pod 读取投影令牌并按周期回连测试端点 | 无 | 已交付 |
| R-C2X-273 | 云审计日志弱化验证<br>[../../../网络流量/控制通道与远程任务/代码卡/云审计日志弱化验证.md](../../../网络流量/控制通道与远程任务/代码卡/云审计日志弱化验证.md)| 先导出 CloudTrail/CloudWatch 基线，逐项停止日志/改选择器/删日志组后按备份或 IaC 恢复 | 无 | 已交付 |
| R-C2X-274 | 跨平台 C2 植入体骨架<br>[../../../网络流量/控制通道与远程任务/代码卡/跨平台C2植入体骨架.md](../../../网络流量/控制通道与远程任务/代码卡/跨平台C2植入体骨架.md)| Go 单文件轮询植入体骨架，经 ldflags 注入配置并在 Windows/Linux/macOS 交叉编译，仅模拟白名单任务 | 无 | 已交付 |
| R-C2X-275 | 跨平台实验清理与证据快照脚本<br>[../../../网络流量/控制通道与远程任务/代码卡/跨平台实验清理与证据快照.md](../../../网络流量/控制通道与远程任务/代码卡/跨平台实验清理与证据快照.md)| 先打包并哈希本批证据，再按实验标签清理 Linux/macOS/Windows/K8s/云持久化与配置并复核 | 262–274 | 已交付 |


## 维护约定

- 新卡交付时，在 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 对应行把认领状态改为 `已交付` 并更新目标文件链接；同时在本页对应子目录表中把计划路径改为相对链接、状态改为 `已交付`，核对编号区间与总数。
- 公共导航、跨主题入口和新增子目录由维护者合并；不建 JSON 索引、全局编号表或版本路径表。

## 来源与许可

本页基于 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 的代码卡规划整理；原创部分采用 MIT 许可，取得日期 2026-12-22。

<!-- kb-navigation:start -->

- [loader/](loader/README.md)
- [注入/](注入/README.md)
- [规避/](规避/README.md)
- [ATT&CK新旧编号映射.md](ATT&CK新旧编号映射.md)
- [检测映射-C2网络.md](检测映射-C2网络.md)
- [检测映射-主机与内存.md](检测映射-主机与内存.md)

<!-- kb-navigation:end -->
