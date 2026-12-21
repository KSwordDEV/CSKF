# 进程注入与内存驻留：Win32 API 链条与 PowerSploit 文档拆解

本页拆解 [Microsoft SDK-API 的进程/内存函数文档](../Microsoft-Win32-API与启动项文档/sdk-api/createremotethread.md) 与 [PowerSploit 的反射加载帮助文档](../PowerSploit/docs/CodeExecution/Invoke-ReflectivePEInjection.md)，说明每一步操作的对象、参数与可观察结果。API 语义以微软原文为准，示例代码为本库按公开文档拼写的最小骨架（仅用于说明调用顺序，不是可直接使用的载荷）；`//` 与 `#` 注释中的“本库补写”部分为补充说明。

适用平台以原文的 `req.target-type`/`req.minimum` 字段为准：`CreateRemoteThread` 标注 Windows XP 起桌面应用，Windows 8 起跨会话限制放宽；`VirtualAllocEx`、`WriteProcessMemory`、`VirtualProtectEx` 属 Win32 桌面 API，需包含 `Windows.h`，链接 `Kernel32.lib`。这些调用要求目标进程句柄具备相应访问权限；受保护进程（PPL）、不同会话（Vista/7 跨会话）或 32/64 位地址宽度不匹配时，调用会失败或写入无效地址。

## 1. 调用链：从打开进程到远程线程

PowerSploit 文档把“把 PE 载入内存”分为本进程反射加载和远程进程注入两种模式；不考虑反射加载器自身实现，公开资料中最常见的远程执行顺序对应下面四个 API。下面的 C++ 骨架由本库编写，只演示参数类别与顺序，省略了错误处理和真实缓冲区内容：

```cpp
// 本库编写的最小调用骨架，仅说明参数与顺序；不可直接作为载荷使用。
HANDLE hProcess = OpenProcess(
    PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
    PROCESS_VM_WRITE | PROCESS_VM_READ,          // 1. 需要线程创建、查询、远程内存操作与写入权限
    FALSE, targetPid);                            //    不继承句柄；目标为进程 ID
LPVOID remote = VirtualAllocEx(hProcess, nullptr, payloadSize,
    MEM_COMMIT | MEM_RESERVE,                     // 2. 在目标进程一次性保留并提交虚拟页
    PAGE_READWRITE);                              //    先给读写权限，写入阶段不要求可执行
WriteProcessMemory(hProcess, remote, payload, payloadSize, nullptr); // 3. 把字节复制进目标进程
DWORD oldProtect = 0;
VirtualProtectEx(hProcess, remote, payloadSize, PAGE_EXECUTE_READ, &oldProtect); // 4. 改为可执行只读
HANDLE hThread = CreateRemoteThread(hProcess, nullptr, 0,
    (LPTHREAD_START_ROUTINE)remote, nullptr, 0, nullptr); // 5. 在目标进程内以 remote 为入口创建线程
WaitForSingleObject(hThread, INFINITE);           // 6. 等待线程（示例需要观察结果时）
CloseHandle(hThread); CloseHandle(hProcess);      // 7. 关闭本进程持有的句柄，不终止目标线程
```

逐项说明（参数含义引自 sdk-api 原文，顺序理由与检测为补写）：

- `OpenProcess`：原文参数 `dwDesiredAccess` 控制返回句柄的权限；注入链需要 `PROCESS_VM_OPERATION`（改远程地址空间保护/提交内存）、`PROCESS_VM_WRITE`、`PROCESS_VM_READ` 和 `PROCESS_CREATE_THREAD`。权限不足返回 `NULL`，`GetLastError` 给出原因（如 `ERROR_ACCESS_DENIED`）。受保护进程即使管理员也会被拒绝。
- `VirtualAllocEx`：在目标进程内分配内存，`MEM_COMMIT | MEM_RESERVE` 同时保留并提交；`PAGE_READWRITE` 表示写入阶段可读写不可执行，`flProtect` 与后续 `VirtualProtectEx` 的组合属于调用方选择。返回值是目标进程地址空间中的基址。
- `WriteProcessMemory`：从调用方缓冲区复制 `nSize` 字节到目标进程；原文 `lpNumberOfBytesWritten` 可为空。跨位数（64 位进程写 32 位进程）或地址无效时失败。
- `VirtualProtectEx`：改变目标进程页的保护属性；`PAGE_EXECUTE_READ` 表示可读可执行、不可写，旧属性通过 `lpflOldProtect` 返回。原文的另一常见用法是改回 `PAGE_READWRITE` 以便再次修改。
- `CreateRemoteThread`：原文说明它在指定进程的虚拟地址空间内创建线程，从 `lpStartAddress` 开始执行，`lpParameter` 传入参数；`dwCreationFlags` 为 0 时线程可能在函数返回前就开始运行，`CREATE_SUSPENDED` 可先挂起再决定。原文同时提醒：`lpStartAddress` 指向无效地址时函数仍可能成功，异常会在新线程内发生。Windows 8 之前跨会话调用失败。原文列出的合法用途是调试中断与查询堆/进程信息。
- `WaitForSingleObject` 与 `CloseHandle`：等待与句柄清理；关闭句柄不终止目标线程。`VirtualFreeEx` 可按需释放远程分配，但若线程仍在执行则不能先释放。

预期观察：远程线程入口位于没有对应磁盘映像的私有提交内存；目标进程的已加载模块列表里没有与入口对应的 DLL；若写入的是位置无关代码，进程工作集出现新的可执行私有页。上述是行为层预期，来源文档没有提供本骨架的运行结果，本库亦未执行。

## 2. 另一条公开路径：`QueueUserAPC`

sdk-api 原文 [QueueUserAPC](../Microsoft-Win32-API与启动项文档/sdk-api/queueuserapc.md) 说明：该函数向指定线程的 APC 队列添加用户态异步过程调用对象。把它与上面的远程内存写入组合，就是公开资料常称的 APC 注入：

```text
1. OpenProcess（同上）→ VirtualAllocEx(PAGE_READWRITE) → WriteProcessMemory(写入代码或数据)
2. 枚举目标线程：CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0) + Thread32First/Thread32Next
3. QueueUserAPC(address, hThread, param)：把远程地址排入某个线程的 APC 队列
4. 目标线程进入可警报等待（原文列举 SleepEx、SignalObjectAndWait、WaitForSingleObjectEx、
   WaitForMultipleObjectsEx、MsgWaitForMultipleObjectsEx）时执行队列中的 APC
```

注释与条件（本库补写）：

- 原文明确提醒：向调用方进程之外的线程排 APC **不被推荐**，原因是 DLL 重定位、32/64 位地址宽度差异等会让远程地址失效或使进程崩溃；这解释了该路径对位数与地址计算的敏感性。
- 线程只有进入 alertable 状态才处理用户态 APC；若在线程开始运行前排入，线程启动时会先调用 APC。攻击者常借“新建挂起线程再排 APC”提高命中率，但原文没有给出该流程，属于公开资料中的组合用法。
- `CreateToolhelp32Snapshot` 原文（[TLHELP32 文档](../Microsoft-Win32-API与启动项文档/sdk-api/createtoolhelp32snapshot.md)）说明 `TH32CS_SNAPTHREAD` 截取系统线程快照，再按线程所属进程 ID 过滤；`QueueUserAPC` 需要目标线程句柄具备 `THREAD_SET_CONTEXT` 权限。
- 观测点：对远程线程调用 `QueueUserAPC` 的行为在用户态 API 层可见，但在线程真正消费 APC 之前没有新的线程创建事件；因此只看“CreateRemoteThread”类事件会漏掉这一路径。

## 3. PowerSploit `Invoke-ReflectivePEInjection` 文档拆解

来源：[PowerSploit/docs/CodeExecution/Invoke-ReflectivePEInjection.md](../PowerSploit/docs/CodeExecution/Invoke-ReflectivePEInjection.md)（上游提交 `d943001a`，BSD-3-Clause，作者 Joe Bialek，代码审阅 Matt Graeber）。原文的语法与说明是上游声明，下方的条件与检测为本库补写。

原文语法（上游原文）：

```text
Invoke-ReflectivePEInjection [-PEBytes] <Byte[]> [[-ComputerName] <String[]>] [[-FuncReturnType] <String>]
 [[-ExeArgs] <String>] [[-ProcId] <Int32>] [[-ProcName] <String>] [-ForceASLR] [-DoNotZeroMZ]
```

原文说明的两种模式（摘自 DESCRIPTION 与 NOTES，原文为英文）：

- **模式一：反射加载到 PowerShell 进程**。可加载 DLL 或 EXE；因为由加载器自行映射，原文称该模块“not displayed when tools are used to list the DLLs of a running process”，即常规的已加载模块枚举看不到它。配合 `-ComputerName` 时，原文称可在远程主机上不落盘地把本地 PE 读入内存执行。
- **模式二：向远程进程反射注入 DLL**。可用 `-ProcId` 或 `-ProcName` 指定目标；原文提示这常用于向 Session 0 的 SYSTEM 进程注入，且无法取回输出、不等待 DLL 执行结束、也不清理远程进程内存。

参数含义（按原文 SYNTAX 与 PARAMETERS 归纳）：

| 参数 | 作用 | 依赖与边界（本库补写） |
| --- | --- | --- |
| `-PEBytes` | 以 `Byte[]` 传入 PE 文件内容 | 必填；调用方负责读文件，目标位数与 PE 架构须匹配 |
| `-ComputerName` | 通过 PowerShell 远程/远程执行通道在另一主机加载 | 需要相应远程管理权限与连通性 |
| `-FuncReturnType` / `-ExeArgs` | 指定被加载 DLL 导出函数的返回类型、传给 EXE 的参数 | 仅对相应模式有效 |
| `-ProcId` / `-ProcName` | 选远程目标进程 | 二者取其一；权限与 PPL 限制适用 |
| `-ForceASLR` | 对不支持 ASLR 的重定位方式强制按 ASLR 处理 | 改变加载基址选择，依赖 PE 重定位表 |
| `-DoNotZeroMZ` | 不擦除内存中 PE 头的 `MZ` 签名 | 默认擦除以降低特征；保留则更易被内存特征匹配 |

检测线索（本库补写，非上游声明）：

- **未映射的可执行内存**：反射加载的模块不在 PEB 的已加载模块链中，内存区域没有对应磁盘文件；PE 头被擦除（默认）时，内存扫描看不到 `MZ`/`PE` 头部，但页保护仍为可执行。对应检查是枚举 `VirtualQuery`/`VirtualQueryEx` 得到的私有提交可执行区，再比对磁盘文件；参见 [用 YARA 找出同时可写可执行的 PE 节](../../../../检测响应/YARA文件规则/用 YARA 找出同时可写可执行的 PE 节.md)。
- **进程内行为**：PowerShell 进程加载 `.NET` 程序集、出现 `Add-Type`/反射、调用 `VirtualAlloc`/`VirtualProtect`；开启 4104 时可看到 `Invoke-ReflectivePEInjection` 或函数体内容。PowerShell 7 与 5.1 的脚本宿主遥测不同，需分别记录。
- **跨进程线索**：目标进程出现远程线程且入口不在任何模块范围内；Sysmon 事件 8（CreateRemoteThread）记录源/目标进程与开始地址，事件 10（ProcessAccess）记录句柄权限；若通过远程 `-ComputerName` 执行，还会留下 WinRM/PSRemoting 登录与 `wsmprovhost` 子进程。
- **ATT&CK 对照**：[T1055 Process Injection](../MITRE-ATTACK/网页转换稿/T1055.md) 的检测策略 DET0508（分析 AN1399）把 `VirtualAllocEx`、`WriteProcessMemory`、`CreateRemoteThread` 与跨进程 DLL 加载的关联列为检测对象；缓解 M1040（终端行为阻止、ASR）与 M1026（限制 ptrace 等，Linux 侧）。上游原文未给出绕过特定 EDR 的承诺。

## 4. 边界、清理与验证记录

- 任何一步在真实主机执行都会改变目标进程内存布局，可能导致目标崩溃、数据损坏或句柄泄漏；只在一次性虚拟机快照内验证，结束回滚快照。回滚前可记录：目标 PID 与镜像路径、远程分配基址/大小/保护属性、线程 ID 与入口地址、对应 Sysmon 8/10 事件与 4104 片段，以便和检测规则对齐。
- 本页的两段代码性质不同：`Invoke-ReflectivePEInjection` 的 SYNTAX 与模式说明逐字来自 PowerSploit `docs/`，C++ 骨架与 APC 步骤为本库按 sdk-api 原文拼写的说明性伪代码，两者都没有在本机编译或执行。
- 相邻资料：[内存驻留与进程执行](../../../../检测响应/内存驻留与进程执行/README.md)（Atomic 注入测试注释）、[开源红队工具手册/PowerSploit](../../开源红队工具手册/PowerSploit/README.md)（模块源码与 `Usage.md`）、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)。
