# 缓解机制：Windows 与 Linux

本页按上游原文整理本专题归档的官方缓解机制文档：Windows 的 DEP、CFG 及 PE 元数据，Linux 内核自我保护、CET 影子栈和 x86-64 虚拟地址布局。前两者作用于 Windows 用户态二进制，后三篇是 Linux 内核文档；它们不是同一层的对照表，阅读时先看适用对象。

## 一、速查表

| 机制 | 适用对象 | 核心约束 | 归档依据 |
| --- | --- | --- | --- |
| DEP / NX | Windows（Windows XP/Server 2003 起内置） | 默认堆、栈、内存池页不可执行；执行触发访问违例 | [data-execution-prevention.md](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md) |
| CFG | Windows 用户态；CFG-aware 系统（Windows 10/11 客户端、Server 2019 及以上） | 间接调用目标须在合法目标集合内；失败立即终止进程 | [control-flow-guard.md](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md)、[pe-metadata.md](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md) |
| 严格 RWX、SMEP/SMAP | Linux 内核 | 内核代码不可写、数据不可执行；内核不执行用户空间内存 | [self-protection.rst](上游原文/linux/Documentation/security/self-protection.rst) |
| 栈 canary、堆检查、KASLR | Linux 内核 | 返回前校验秘密值；分配/释放检查空闲链表；地址随机化 | [self-protection.rst](上游原文/linux/Documentation/security/self-protection.rst) |
| CET：影子栈（SHSTK）与间接分支跟踪（IBT） | x86；文档所述 64 位内核仅支持用户态影子栈与内核 IBT | 返回地址与影子栈副本比对；间接跳转目标须有 ENDBR | [shstk.rst](上游原文/linux/Documentation/arch/x86/shstk.rst) |
| 内核/用户地址隔离与 KASLR 布局 | Linux x86-64 虚拟地址空间 | 用户区与内核区由巨大非规范空洞分隔；内核区可随机化基址 | [mm.rst](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst) |

## 二、Windows DEP（数据执行保护）

**原文要点。** DEP 自 Windows XP 与 Windows Server 2003 起内置于系统，将内存页标记为不可执行，从而让“从该页取指令执行”不可能发生，增加缓冲区溢出利用的难度（[data-execution-prevention.md#L11](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L11)）。若试图执行受保护页中的代码，会触发访问违例；未处理异常时调用进程被终止，异常状态码为 `STATUS_ACCESS_VIOLATION`（[#L19](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L19)）。`malloc` 与 `HeapAlloc` 分配的堆内存不可执行（[#L13](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L13)、[#L21](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L21)）。

**页权限与策略。** 如果确实需要可执行页，内存须在分配时或之后标记为 `PAGE_EXECUTE`、`PAGE_EXECUTE_READ`、`PAGE_EXECUTE_READWRITE` 或 `PAGE_EXECUTE_WRITECOPY`；文档建议在代码生成后用 `VirtualProtect` 取消写权限，并尽量保持可执行区最小（[#L27](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L27)）。DEP 的启动配置来自 boot configuration data 中的 no-execute page protection policy；运行时可查询 `GetSystemDEPPolicy`，并在策略允许时用 `SetProcessDEPPolicy` 调整当前进程（[#L23](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L23)）。JIT 若未明确给生成代码加执行权限，可能触发 NX fault（[#L33](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L33)）；包含代码的节需要 `IMAGE_SCN_MEM_EXECUTE` 属性（[#L37](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L37)）。文档还建议把可执行区域放在比不可执行区域更低的地址，以降低“溢出进入可执行区”的风险（[#L29](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L29)）。

**对利用的含义（推导）。** 向栈或堆写入机器码后跳转过去的经典 shellcode 路线会先撞上不可执行页；要复用已有可执行代码（如 ROP、ret2libc）或显式申请可执行内存。仅靠 DEP 不能阻止代码复用；因此还需 ASLR、CFG 等。

## 三、Windows CFG 与 PE 元数据

**目的与部署。** CFG 是平台级安全功能，通过对“程序可以从哪里执行代码”加限制来对抗内存破坏漏洞；它扩展了 `/GS`、DEP、ASLR 等既有缓解（[control-flow-guard.md#L11](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L11)）。它随 Visual Studio 提供，运行于 CFG-aware 的 Windows：客户端 Windows 10/11、服务器 Windows Server 2019 及以后（[#L21](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L21)）。CFG 开启和未开启的代码可以混合执行，但未对全部代码开启会留下保护缺口（[#L23](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L23)）。最简做法是在项目 C/C++ 代码生成属性里选 `Yes (/guard:cf)`，由编译器和链接器开启（[#L29](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L29)、[#L33](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L33)）。

**被保护的对象。** 文档描述的攻击形态是缓冲区溢出改变函数指针，使间接调用跳到非预期位置（[#L55](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L55)）；编译器加入检查并记录合法的间接目标，系统维护合法目标集合并做快速校验（[#L59-L67](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L59-L67)）。运行时检查失败，Windows 立即终止程序（[#L73](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L73)）。CFG 面向间接调用/跳转；直接 `ret` 指令取返回地址不属于 CFG 校验对象（通用解释；返回地址覆盖由 `/GS` 与 CET 等机制处理）。

**PE 元数据中的落地字段（[pe-metadata.md](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md)）：**

| 字段/标记 | 含义（按原文） | 行号 |
| --- | --- | --- |
| `GuardCFFunctionTable` / GFIDS | 合法间接调用目标的排序 RVA 列表；正则元数据时每项 4 + n 字节，n 由 `(GuardFlags & IMAGE_GUARD_CF_FUNCTION_TABLE_SIZE_MASK) >> ..._SHIFT` 给出；可选 1 字节 GFIDS flags；列表必须排好序，否则映像无法加载 | [L11](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L11) |
| 镜像标记 | 需要/支持 CFG 的映像设置 `IMAGE_GUARD_CF_INSTRUMENTED`、`IMAGE_GUARD_CF_FUNCTION_TABLE_PRESENT`，并在映像头设置 `IMAGE_DLLCHARACTERISTICS_GUARD_CF` | [L24](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L24) |
| `GuardCFCheckFunctionPointer` | x86 首个整型参数寄存器 `ECX` 传入待检查指针；成功返回，否则中止进程 | [L26](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L26) |
| `GuardCFDispatchFunctionPointer` | `RAX` 传目标，做 CFG 检查后尾调用的组合优化；`R10`/`R11` 保留；仅部分架构（如 AMD64）支持，Windows 10 及以后有 CFG dispatch | [L26](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L26) |
| 指针存放 | 两个函数指针应指向只读内存以保证 CFG 有效；加载器在映像加载时临时重设保护并写入 | [L26](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L26) |
| 与 ASLR 的耦合 | 用户态 CFG 可能只对标记为 ASLR 兼容（链接器 `/DYNAMICBASE`）的映像强制；工具不应假设无 ASLR 时系统总是忽略 CFG | [L28](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L28) |
| `guard(suppress)` / `/guardsym:symname,S` | 把调用目标包含进 GFIDS，但标记为 OS 不认可的合法目标（用于明确标注危险函数） | [L32](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L32) |
| `guard(nocf)` | 让编译器对整个函数不插 CFG 检查；错误使用会削弱 CFG，文档建议只用于极小且人工保证等价保护的情形 | [L34](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L34) |
| IAT 调用 | 不应使用 CFG 保护；现代映像中 IAT 只读 | [L38](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L38) |
| 16 字节对齐 | CFG 以 16 字节槽标记“合法/不合法”；取地址函数尽量 16 字节对齐，否则整个槽被标为合法，可从非函数入口的错位地址进入 | [L48](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L48) |
| 异常处理器与长跳转 | 语言特定异常处理器等不应被 CFG 视为合法调用目标；`setjmp`/`longjmp` 的“safe long jump”通过 `RtlUnwindEx` 并查 `GuardLongJumpTargetTable` | [L71](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L71)、[L73-L79](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L73-L79) |

**编译产物检查。** 在 Visual Studio 命令提示符运行 `dumpbin /headers /loadconfig test.exe`；CFG 二进制应能看到头部的 `Guard`，load config 中的 `CF Instrumented`、`FID table present`（[control-flow-guard.md#L47](上游原文/microsoft-win32/desktop-src/SecBP/control-flow-guard.md#L47)）。

**细节：合法目标表与检查入口。** GFIDS 是“取地址函数符号”的集合，映像必须枚举所有取地址的函数符号；GFIDS 也定义了两类 flags：`IMAGE_GUARD_FLAG_FID_SUPPRESSED`（0x1，明确抑制）与 `IMAGE_GUARD_FLAG_EXPORT_SUPPRESSED`（0x2）——本库只摘录其存在，完整位值请回读 [pe-metadata.md#L11](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L11) 原文。CFG export suppression、`GuardAddressTakenIatEntryTable` 等可选机制见 [L52-L67](上游原文/microsoft-win32/desktop-src/SecBP/pe-metadata.md#L52-L67)。

## 四、Linux 内核自我保护（非用户态编译开关清单）

这篇文档的目标是设计与实现内核内部保护机制，以对抗内核自身缺陷被利用；它假设的最坏情况是无特权本地攻击者拥有对内核内存的任意读写（[self-protection.rst#L5-L21](上游原文/linux/Documentation/security/self-protection.rst#L5-L21)）。因此下列条目说的是内核构建/运行机制，不应直接当作应用程序加固措施。

- **严格内存权限。** 所有可执行内核内存不得可写（覆盖内核 text、模块、JIT 等）；`CONFIG_STRICT_KERNEL_RWX` 与 `CONFIG_STRICT_MODULE_RWX` 确保代码不可写、数据不可执行、只读数据不可写也不可执行，多数架构默认开启（[L40-L68](上游原文/linux/Documentation/security/self-protection.rst#L40-L68)）。函数指针与敏感变量应尽量只读：`const` 放入 `.rodata`，仅在初始化时写入的变量可用 `__ro_after_init`（[L70-L84](上游原文/linux/Documentation/security/self-protection.rst#L70-L84)）。
- **内核与用户空间隔离。** 内核不得执行用户空间内存，也不得在没有明确预期时访问用户空间内存；靠 x86 SMEP/SMAP、ARM PXN/PAN 等硬件限制或等价机制执行（[L93-L102](上游原文/linux/Documentation/security/self-protection.rst#L93-L102)）。
- **减少入口。** seccomp 允许进程自行缩减可用系统调用，缩窄可到达的内核代码面；文档还讨论限制 compat、用户命名空间、BPF 创建与 perf 等入口（[L104-L120](上游原文/linux/Documentation/security/self-protection.rst#L104-L120)）。不允许无特权用户加载内核模块；对特权用户可通过禁用模块加载或签名模块（如 `CONFIG_MODULE_SIG_FORCE`）防护（[L122-L139](上游原文/linux/Documentation/security/self-protection.rst#L122-L139)）。
- **栈保护。** 经典栈缓冲区溢出写返回地址，最广泛使用的防御是返回前校验栈 canary（`CONFIG_STACKPROTECTOR`）；文档还提到影子栈（[L151-L159](上游原文/linux/Documentation/security/self-protection.rst#L151-L159)）。canary 属于统计防御，依赖秘密值，可能被信息泄露绕过；秘密值必须独立且高熵（[L204-L218](上游原文/linux/Documentation/security/self-protection.rst#L204-L218)）。
- **堆与计数/大小检查。** 分配与释放时对空闲链表做完整性检查；捕获引用计数回绕与大小计算整数溢出，防止它们演变为 UAF 或越界写（[L172-L192](上游原文/linux/Documentation/security/self-protection.rst#L172-L192)）。
- **KASLR。** `CONFIG_RANDOMIZE_BASE` 在启动时重定位内核物理/虚拟基址，并让模块基址相对内核 text 偏移；栈基址、动态内存（kmalloc/vmalloc）基址与结构布局也尽量随机化（[L220-L261](上游原文/linux/Documentation/security/self-protection.rst#L220-L261)）。
- **信息暴露防护。** `%px`、`%p[ad]` 等打印裸地址的输出应只让特权进程读到；4.14 及更早 `%p` 打印原始地址，4.15-rc1 起 `%p` 打印前哈希；内核地址不应作为面向用户空间的标识符；复制给用户的内存必须完全初始化；释放内存时做 poison，如 `CONFIG_KSTACK_ERASE` 与堆释时擦除（[L264-L308](上游原文/linux/Documentation/security/self-protection.rst#L264-L308)）。

## 五、CET 影子栈与 IBT（[shstk.rst](上游原文/linux/Documentation/arch/x86/shstk.rst)）

**原理。** CET 覆盖若干 x86 处理器特性，用于对抗控制流劫持；包含影子栈（shadow stack）与间接分支跟踪（IBT）。`CALL` 时处理器把返回地址同时压入常规栈与影子栈；函数返回时弹出影子栈副本与常规栈副本比较，不一致则触发 control-protection fault。IBT 则校验间接 `CALL`/`JMP` 的目标是否以编译器标记的 `ENDBR` 开头。当前 64 位内核只支持用户态影子栈与内核 IBT（[L10-L23](上游原文/linux/Documentation/arch/x86/shstk.rst#L10-L23)）。

**启用条件。** 用户态影子栈需要支持该特性的硬件、编译了 `X86_USER_SHADOW_STACK` 的内核（运行时可用 `nousershstk` 关闭）、以及按该特性编译的用户库；需要用 Binutils v2.29 或 LLVM v6 及以后构建内核。`/proc/cpuinfo` 的 CET 特性展示中 `user_shstk` 表示当前内核与硬件支持用户态影子栈（[L25-L39](上游原文/linux/Documentation/arch/x86/shstk.rst#L25-L39)）。

**应用如何启用。** 应用 CET 能力记录在 ELF note 中，`readelf -n <application>` 可见 `properties: x86 feature: SHSTK`；内核不直接处理该标记，由动态加载器或静态运行时（如 glibc）通过 `arch_prctl` 开启（[L41-L53](上游原文/linux/Documentation/arch/x86/shstk.rst#L41-L53)）。这些 `arch_prctl` 仅支持 64 位用户应用，按线程生效，`clone` 时子线程继承（[L55-L62](上游原文/linux/Documentation/arch/x86/shstk.rst#L55-L62)）：

- `ARCH_SHSTK_ENABLE` / `ARCH_SHSTK_DISABLE`：单个特性开启/关闭；`ARCH_SHSTK_STATUS`：把当前启用的特性拷贝出来（[L64-L85](上游原文/linux/Documentation/arch/x86/shstk.rst#L64-L85)）。
- `ARCH_SHSTK_LOCK`：把当前开/关状态锁死，对应位之后不可再改变；`ARCH_SHSTK_UNLOCK` 仅能经 ptrace 执行（[L72-L80](上游原文/linux/Documentation/arch/x86/shstk.rst#L72-L80)）。
- 支持的位：`ARCH_SHSTK_SHSTK` 与 `ARCH_SHSTK_WRSS`；WRSS 只能在影子栈开启时启用，影子栈关闭时自动禁用（[L96-L103](上游原文/linux/Documentation/arch/x86/shstk.rst#L96-L103)）。

**运行状态与限制。** `/proc/$PID/status` 中的 `x86_Thread_features:` 显示 `shstk`、`wrss`（[L105-L112](上游原文/linux/Documentation/arch/x86/shstk.rst#L105-L112)）。影子栈按 `MIN(RLIMIT_STACK, 4 GB)` 分配，`clone3` 用传入栈大小代替 rlimit（[L117-L124](上游原文/linux/Documentation/arch/x86/shstk.rst#L117-L124)）。信号处理与主程序共用同一影子栈；信号帧中旧 SSP 以 bit 63 置位的特殊格式推入，`sigreturn` 时由内核校验恢复，内核还会把 restorer 地址压入影子栈（[L126-L146](上游原文/linux/Documentation/arch/x86/shstk.rst#L126-L146)）。影子栈进程不支持 32 位 ABI 信号；进入 32 位模式会触发 `#GP`，以段错误交付进程（[L149-L155](上游原文/linux/Documentation/arch/x86/shstk.rst#L149-L155)）。

**内存与生命周期。** 影子栈 VMA 带 `VM_SHADOW_STACK` 标志，PTE 必须只读且 dirty；fork 后父子影子栈 PTE 都清 dirty，在下一次影子栈访问时写时复制（[L157-L168](上游原文/linux/Documentation/arch/x86/shstk.rst#L157-L168)）。pthread 新线程得到新的影子栈，其创建具有类似 `mmap()` 的 ASLR 行为；`exec` 时内核禁用影子栈特性，用户态可重新开启或锁定（[L170-L179](上游原文/linux/Documentation/arch/x86/shstk.rst#L170-L179)）。

**对利用的含义（推导）。** 若影子栈已实际启用，覆写返回地址后执行 `ret` 会因副本不一致触发异常，栈溢出 ROP 的经典入口失效；IBT 还限制间接跳转只能落在 `ENDBR` 指令。影子栈是否真正启用取决于硬件、内核、ELF note 与动态加载器，不能仅凭内核配置推断。

## 六、x86-64 虚拟地址布局（[mm.rst](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst)）

- 4 级页表：用户空间 `0000000000000000`–`00007fffffffefff`，约 128 TB，每个地址空间（mm）不同；其上 4 KB 为防护空洞；再往上是约 8 EB 的非规范地址空洞；内核空间从 `ffff800000000000`（-128 TB）起共享于所有进程（[L28-L48](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L28-L48)）。
- 4 级页表内核区：`page_offset_base` 的 direct mapping 为 64 TB（`ffff888000000000` 起）、`vmalloc_base` 32 TB（`ffffc90000000000` 起）、`vmemmap_base` 1 TB（`ffffea0000000000` 起）；`fffffc0000000000` 一带为 KASLR 的 `vaddr_end` 边界（[L55-L70](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L55-L70)）。
- 5 级页表把用户空间扩到约 64 PB（`0000000000000000`–`00fffffffffff000`），内核映射下移到约 -64 PB 起；从 `fffffc0000000000` 起与 47 位布局相同（[L92-L105](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L92-L105)、[L136-L140](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L136-L140)）。
- 当前支持 48 位和 57 位虚拟地址；第 63 位到最高有效实现位做符号扩展，因此把地址当无符号数看时用户区与内核区之间存在巨大空洞（[L156-L160](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L156-L160)）。
- 启用 `CONFIG_RANDOMIZE_MEMORY` 时，direct mapping、vmalloc/ioremap、vmemmap 的基址在启动时随机偏移，三者顺序保持不变（[L171-L173](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L171-L173)）。改动布局时，KASLR 范围不得与其他区域重叠（KASAN shadow 区除外，且 KASAN 会禁用 KASLR）（[L175-L177](上游原文/linux/Documentation/arch/x86/x86_64/mm.rst#L175-L177)）。

**对分析的含义（推导）。** 内核地址泄露通常先指示所属区域（direct map、vmalloc、text 等）；`CONFIG_RANDOMIZE_MEMORY` 让各类区域基址也变化，因此不能假设 `ffff8880...` 起固定偏移对应物理页。用户空间边界在 4 级与 5 级页表间差异巨大，涉及指针宽度、符号扩展和内核指针判定时要先确认系统用的是哪种布局。

## 七、组合检查点与资料缺口

**自建靶场中建议逐项确认（未在本库机器执行）：**

- 二进制侧：栈 canary、NX、PIE、RELRO、FORTIFY 的实际状态；Windows 侧 `/GS`、`/guard:cf`、`/DYNAMICBASE` 与 DEP 策略；ELF note 的 `SHSTK` 标记，`/proc/cpuinfo` 与 `/proc/$PID/status` 的 CET 状态。
- 内核侧：`CONFIG_STRICT_KERNEL_RWX`、`CONFIG_STRICT_MODULE_RWX`、`CONFIG_STACKPROTECTOR`、`CONFIG_RANDOMIZE_BASE`、`CONFIG_RANDOMIZE_MEMORY`、`X86_USER_SHADOW_STACK` 等是否启用；运行时是否传了 `nousershstk`。
- 记录每个缓解的生效范围：CFG 不校验 `ret`，DEP 不阻止代码复用，canary 不妨碍不触发返回的写原语，KASLR 需要信息泄露才被绕过，影子栈需实际启用才会介入返回检查。

**缺口。** 归档材料不含独立的 Windows `/GS`、Windows ASLR 文档、Linux 用户态 ASLR（如 `randomize_va_space`）、PIE/RELRO 官方文档或完整内核构建文档；`mm.rst` 与 `shstk.rst` 的版本固定为 2026-12-21 取得的提交，之后的硬件/内核特性可能变化。CET 文档只描述影子栈支持情况；IBT 仅在前言中提及，未归档单独的 IBT 配置文档。