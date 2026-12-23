# 硬件断点 Hook 组合验证（R-C2X-258）
语言/运行时：C++17（MSVC x64，单文件 `硬件断点Hook组合验证.cpp`） ｜ 平台与架构：Windows 10/11 x64（原生 AMD64，拒绝 WOW64 目标与调试器已附加进程） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集），仅标准库与 Win32 API ｜ 前提与权限：仅在隔离虚拟机内对操作者自备测试进程运行，禁止挂到系统进程或第三方安全产品进程；线程句柄具 `THREAD_GET_CONTEXT`、`THREAD_SET_CONTEXT`（默认另带 `THREAD_SUSPEND_RESUME` 以便挂起后读写上下文）；外部 `<TARGET_PID>` 另需显式 `--lab-owned` 与真实 `<THREAD_ID>`；收尾恢复 Dr7 与页保护并移除 VEH ｜ 动作：`OpenThread(THREAD_GET_CONTEXT、THREAD_SET_CONTEXT) → GetThreadContext(hThread, CONTEXT_DEBUG_REGISTERS) → 设置 Dr0=<TARGET_API> 入口、Dr7 的 L0=1 且 RW0=00（执行断点）→ SetThreadContext`；同时用 `VirtualProtect` 将入口改为 `E9` 跳转 trampoline 做软件 Hook 组合，`EXCEPTION_SINGLE_STEP(0x80000004)` 由 `AddVectoredExceptionHandler` 捕获并转发到原函数或记录，清 `Dr6` 后继续；收尾 `Dr7=0 → SetThreadContext → VirtualProtect 还原 → RemoveVectoredExceptionHandler` ｜ 占位符：`<TARGET_PID>`、`<THREAD_ID>`、`<TARGET_API>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-258 的完整可构建 C++17 单文件实现，源文件保存为 `硬件断点Hook组合验证.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在隔离靶场中演示**同一目标 API 入口上调试寄存器执行断点（Dr0 + Dr7 `L0=1, RW0=00`）与软件内联 `E9` 跳转 trampoline 的组合**：观察执行断点在取指前触发 `EXCEPTION_SINGLE_STEP`（`0x80000004`）、由 VEH 捕获后走「转发到原函数 trampoline（跳过软件 `E9` 替身）」或「记录后清 `Dr6` 并以 `RF` 继续执行 `E9`（进入软件替身）」两条路径，最后按固定顺序完整回滚，供对照 EDR/Sysmon/ETW-TI 与内存扫描观测面。

与相近卡片的分工：本卡与 R-C2X-204 [硬件断点Hook与VEH转发](hook/硬件断点Hook与VEH转发.md) 的区别是后者专注纯 Dr0–Dr3 + VEH 改参/改 `Rip` 转发与 RF/`clear-ln` 恢复，**不改代码页字节**；本卡专注调试寄存器上下文路径与**软件 `E9` 补丁叠加时的先后次序、双路径计数断言与逐线程失配观测**，并通过 [x64内联钩子引擎](hook/x64内联钩子引擎.md) 的指令长度与 `±2 GB` rel32 约束保证 `E9` 覆盖不切断指令。格式与配置/日志/退出码遵循 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../项目文档/写作规范.md)，参考同目录已交付的 [HTML接触点](caldera/HTML接触点.md) 与 [线程执行劫持](线程执行劫持.md) 的卡头与回滚写法。

运行模式与安全边界（三者互斥，程序按 `<TARGET_PID>` 与开关自动分流）：

- **`--selftest` 离线只读自检**：只校验配置合并、Dr7 位掩码、序言长度解析器、`EXCEPTION_SINGLE_STEP` 分类、`998`/`5` 错误归类与 rel32 范围计算；**不注册 VEH，不调用 `OpenThread`/`GetThreadContext`/`SetThreadContext`/`VirtualProtect`，不写任何目标代码页**。
- **进程内组合验证（默认安全模式）**：`<TARGET_PID>` 为 `0`（卡内保留值，表示当前进程即自备测试进程）或显式等于当前进程 PID 时执行。程序在本进程内创建专用「靶线程」（循环等待事件后调用 `<TARGET_API>`）和一条「旁观线程」（只等待停止事件、从不调用目标 API），把完整 Dr0 + `E9` 组合跑在自控线程上。`<THREAD_ID>` 为 `0` 时自动取专用靶线程 TID；显式给出本进程其它线程 TID 时自然呈现「断点装在 A 线程、调用发生在 B 线程」的失配现象。也可用 `--mismatch-thread` 一键把断点装到旁观线程并断言 VEH 零命中而软件层照常命中。
- **外部自备靶进程 Dr 上下文核对（受限模式）**：`<TARGET_PID>` 非 `0` 且不等于当前 PID 时进入，必须加 `--lab-owned` 并显式给出属于该 PID 的 `<THREAD_ID>`，`<TARGET_API>` 限 `GetTickCount`。因为 `VirtualProtect` 只能改**调用进程**页保护（归档文档第 66–68 行）、VEH 只在异常发生的进程内分发，本卡**不向外部进程注入 DLL 或 VEH**，跨进程仅在目标线程**全程挂起**窗口内完成 `OpenThread` → `GetThreadContext` → 写 `Dr0/Dr7` → `SetThreadContext` → 回读校验 → `Dr7=0`/`SetThreadContext` 清零 → 恢复挂起计数，目标线程从未带着武装断点运行，不会在无 VEH 的目标进程里触发未处理 `EXCEPTION_SINGLE_STEP`。

安全底线：本程序只读时钟类/自写数学函数，不联网、不写真实 C2 或公网地址、不读取凭据或令牌、不做持久化、不绕过 EDR；内置拒绝 PID 0/4、系统关键进程（`IsProcessCritical` 与系统进程映像名黑名单）、WOW64 目标与 `IsDebuggerPresent()` 已附加调试器情形。组合命中验证的 `E9` 写页只发生在本进程地址空间（系统 DLL 代码页被写入时按 Windows 写时复制拆成进程私有副本，不影响其它进程）。**证据状态为 `文档核对`：源码按微软归档文档与库内检测映射静态撰写，未编译、未运行、未采集实机 Sysmon/ETW 事件，不写成 `靶场实测`。**

### 调用链关键约定与易错点

1. **权限掩码、挂起前提与 `OpenThread` 句柄归属**。`THREAD_GET_CONTEXT = 0x0008`、`THREAD_SET_CONTEXT = 0x0010`，合计 `0x0018`；`THREAD_SUSPEND_RESUME = 0x0002`。微软归档文档明确「对正在运行的线程 `GetThreadContext` 得不到有效上下文」「不要对运行中线程 `SetThreadContext`，结果不可预测」「对当前线程调 `GetThreadContext` 虽返回成功但上下文无效」（归档 [GetThreadContext](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-getthreadcontext.md) 第 90–92 行、[SetThreadContext](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-setthreadcontext.md) 第 88 行）。清单最小掩码只列前两项，本卡默认再加 `THREAD_SUSPEND_RESUME` 先挂起再读写（`--no-suspend` 可退回最小掩码观察差异，外部进程模式强制挂起）。因此本卡**不读写当前调用线程上下文**，而用 `OpenThread` 按真实 TID 打开靶线程/旁观线程；外部模式先用 Toolhelp32 核对 `th32OwnerProcessID == <TARGET_PID>`，防止 PID 与 TID 不属同一进程。挂起计数是累加值，`SuspendThread` 失败返回 `0xFFFFFFFF`（`(DWORD)-1`），成功返回旧计数；恢复时只按本方挂起次数成对调用一次 `ResumeThread`，绝不多调把别人挂起的线程放行。
2. **`CONTEXT_DEBUG_REGISTERS` 双向核对与 Dr7 位布局**。AMD64 下 `CONTEXT_DEBUG_REGISTERS = 0x100010`（`0x00100000 | 0x0010`）。调用 `GetThreadContext` 前必须把输入 `ctx.ContextFlags` 设为 `CONTEXT_DEBUG_REGISTERS`；返回后还要核对 `(ctx.ContextFlags & CONTEXT_DEBUG_REGISTERS) != 0`，未置位说明内核未返回调试寄存器组，直接按 `E_VERIFY`（退出 3）拒绝，不能把栈上零初始化结构里的 `Dr0/Dr7` 当真值写回。写入时 `SetThreadContext` 同样只传 `ContextFlags = CONTEXT_DEBUG_REGISTERS` 的上下文，避免覆盖未正确读回的 `Rip`/`Rsp`。Dr7 第 0 路位段为 `L0`（bit 0）、`G0`（bit 1）、`RW0`（bits 16–17）、`LEN0`（bits 18–19）；执行断点要求 `RW0=00`、`LEN0=00`（1 字节），掩码 `0x000F0003` 清这 6 位后置 `L0=1`，即 `(old & ~0x000F0003) | 0x1`。全局位 `Gn` 由系统控制，归档 [SetThreadContext](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-setthreadcontext.md) 第 76 行说明调试寄存器全局使能位会被系统静默修正，故只用本地使能位 `L0`。`LE/GE`（bit 8/9）在现代 x64 被忽略，本卡不置位。
3. **调试寄存器被占用与 `ERROR_NOACCESS(998)` 失败分支**。安装前先检查 `Dr0..Dr3` 是否任一非零或 `Dr7 & 0xFF`（`L0..L3/G0..G3` 使能位）非零：非零说明断点已被现有调试器或另一组件占用，本卡直接报 `E_VERIFY`（退出 3）并恢复原状，**不覆盖、不清空他人槽位**。若外部 WinDbg 等调试器已附加（`IsDebuggerPresent()` 为真），调试器在 first-chance 阶段先于应用内 VEH 收到 `EXCEPTION_SINGLE_STEP`，可能截走异常或争用 Dr，本卡直接拒绝运行。`SetThreadContext` 返回 0 时取 `GetLastError()`：`ERROR_NOACCESS(998)`（无效内存位置访问，内核/防护拦截或上下文写入异常时亦可能出现）与 `ERROR_ACCESS_DENIED(5)`（句柄缺 `THREAD_SET_CONTEXT`、受保护进程策略拒绝）统一归退出码 4 `E_PERM` 并在 `err` 字段保留原十进制 Win32 码；`ERROR_INVALID_PARAMETER(87)`（如 WOW64 位宽不匹配）等归退出码 3 `E_VERIFY`。`OpenThread`/`GetThreadContext` 同样按 `5`/`998` 归 `E_PERM(4)`，其余系统错误按语义归 `E_VERIFY` 或 `E_INTERNAL`。
4. **硬件断点是每线程状态，VEH 却是进程级链表**。`Dr0–Dr3` 与 `Dr7` 随线程上下文保存，只对写入了上下文的那个线程生效，新线程不继承，线程 A 上装的断点不会在调用同一函数的线程 B 上触发。相反 `AddVectoredExceptionHandler(1, Handler)` 注册的 VEH 挂在进程级异常链上，任何线程的异常都会先经过它；因此 VEH 必须先用纯函数 `classifyVehEvent` 做三重过滤：① `ExceptionCode == 0x80000004`（排除访问违例等其它异常）；② `Dr6 & B0`（bit 0）非零且 `Rip == targetAddr`（排除调试器 TF 单步产生的 `Dr6.BS` bit 14 陷阱）；③ 当前故障线程 TID 在本方登记的受测 TID 集合内。TID 不在预期集合内（非预期线程异常）只累加 `g_unexpectedHits` 计数并返回 `EXCEPTION_CONTINUE_SEARCH`（`0`）交还原异常链，绝不替别的线程清 `Dr6` 或改 `Rip`——若系统内无调试器/SEH 接管该异常，未处理的单步异常会导致宿主进程终止，这也是 `--mismatch-thread` 选择让旁观线程永不执行目标 API、用「预期线程失配零命中」而不是真造未处理异常来教学的原因。多线程若要全覆盖必须逐线程设置；本卡按 `<THREAD_ID>` 指定线程验证。
5. **先硬件后软件：组合执行次序与 `E9` trampoline 结构**。CPU 在**取指前**检查执行断点，因此入口首字节改成 `E9` 后，命中顺序仍是：① `Dr0` 命中，在进入 `E9` 指令前产生 `0x80000004`；② VEH 清 `Dr6`（`ctx->Dr6 = 0`，并把 `ctx->ContextFlags |= CONTEXT_DEBUG_REGISTERS | CONTEXT_CONTROL` 确保 `NtContinue` 回写 Dr6 与 `Rip/EFlags`）；③ 按模式分流：
   - **转发模式（`forward`）**：把 `ctx->Rip` 改为 `g_lab.origTrampolineAddr` 并返回 `EXCEPTION_CONTINUE_EXECUTION`（`-1`）。trampoline 内容是「保存的 `patchLen` 字节原序言 + `FF 25 00 00 00 00` + 8 字节绝对地址（`target + patchLen`）」（`jmp qword ptr [rip+0]`，不破坏任何通用寄存器），从 `origTrampoline` 进入时栈顶就是返回地址，与原函数入口 ABI 一致，执行完原序言跳回 `target + patchLen` 继续原函数并 `ret` 回原调用者，**完全绕过入口的 `E9` 与软件替身 `LabDetour`**。
   - **记录模式（`record`）**：不改 `Rip`（仍在 `target` 入口），只清 `Dr6` 并置 `ctx->EFlags |= 0x10000`（`RF` 恢复标志），返回 `EXCEPTION_CONTINUE_EXECUTION`。`RF` 只抑制下**一条**指令的指令断点且执行后由 CPU 自动清零，于是这一条 5 字节 `E9` 正常执行、跳进近跳转 relay（`FF 25` 跳到 `LabDetour`），`LabDetour` 计数加一并通过 `origTrampoline` 调原函数。两次阶段结果对比可直接证明两层组合关系：`forward` 阶段 `VEH 命中增量 == N` 且 `软件替身增量 == 0`；`record` 阶段两者增量都 `== N`。

6. **为什么 `E9` 需要指令长度解析、±2 GB 近跳板与 `FlushInstructionCache`**。`E9 rel32` 固定 5 字节，但 x86-64 指令长度可变，盲写 5 字节可能切断一条长指令，跳回原函数时从半条指令解码直接崩溃。本卡用最小保守长度解析器 `decodeInsnLen`（只接受常见序言白名单 opcode，遇 RIP 相对 ModRM、SIB 绝对寻址、`E8/E9` 相对跳或未知 opcode 一律返回 0 拒绝补丁），累加完整指令直到总长 `>= 5` 作为 `patchLen`（5–15 字节），多出的字节用 `0x90` NOP 填充，跳板复制全部 `patchLen` 字节后跳 `target + patchLen`。若入口首字节已是 `E9` 说明已有跳转补丁，按 `E_VERIFY` 拒绝叠加。由于 `E9` 位移是有符号 32 位相对量（±2 GB），当目标在 `kernel32.dll` 而替身函数在 EXE 中可能相距超过 2 GB，本卡先在目标地址附近按 64 KiB 对齐试探 `VirtualAlloc` 分配近跳转块（内放 14 字节 `FF 25` relay 指向 `LabDetour`，以及 `origTrampoline`），校验 `target + 5` 到 relay 的位移落在 `int32_t` 范围内才写补丁。分配块初保护为 `PAGE_READWRITE`、写入后 `VirtualProtect` 成 `PAGE_EXECUTE_READ`（不常驻 RWX）；目标 `.text` 页写入补丁和还原字节时短暂 `VirtualProtect(..., PAGE_EXECUTE_READWRITE, ...)` 保持可执行（若在写窗口改成纯 RW，并发线程执行到该页会立即执行异常），写完立即 `VirtualProtect` 恢复 `VirtualProtect` 返回的原始 `oldProtect` 并调 `FlushInstructionCache(GetCurrentProcess(), target, patchLen)` 保证指令缓存一致（归档 [VirtualProtect](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md) 第 106 行）。基线保护若不是 RX 也能原样恢复，不硬编码恢复成 RX。
7. **收尾顺序固定与清理幂等**。正常与异常路径共用同一清理函数，严格按 `Dr7=0 → SetThreadContext`（先撤掉全部已装线程的调试寄存器断点，避免还原代码页过程中再次触发断点）→ `VirtualProtect 还原`（RWX 窗口写回 `savedBytes`、刷指令缓存、恢复原 `oldProtect` 并 `memcmp` 核对）→ `RemoveVectoredExceptionHandler` → `VirtualFree` 释放 relay/trampoline 块 → 停线程并关句柄。清理用 `CleanupGuard` RAII 兜底：任何 `CardError`、标准异常或中途校验失败离开作用域时自动执行同一幂等流程（各步骤带 `installed`/`swInstalled`/`vehHandle` 标记，未执行过的步骤跳过），清理本身捕获异常、尽力完成所有步骤，单项失败记 `WARN` 日志而不阻断后续步骤。收尾若遇极端不可恢复状态，最终回滚手段是结束自建靶进程或恢复测试虚拟机快照。
8. **VEH 内不做 CRT 堆分配与日志格式化**。`VectoredHandler` 运行在故障线程的异常上下文中，内部不做 `malloc`/`new`/`std::string` 拼接、不写文件、不调 `printf`（避免与主线程已持有的堆锁/CRT 锁死锁）。它只递增 `InterlockedIncrement` 原子计数、把 `TID/Rip` 写入预分配的定长数组 `g_hits[64]`（超容量只计数不落槽），随后立即返回；可读日志统一由主控线程在阶段完成后回放汇总。`<TARGET_API>` 支持 `LabTargetApi`（默认，内置 `__declspec(noinline)` 纯数学自备函数，序言简单且无外部副作用）与 `GetTickCount`（`kernel32.dll` 导出 API，按 x64 Microsoft ABI 忽略多余 `RCX` 参数，返回值非恒定只检查单调性；若目标版本入口首条指令不在解析白名单或已是 `E9`/`FF 25` 跳板，则安全拒绝并提示改用默认 `LabTargetApi`）。C++ 编译用 `/EHsc` 即可：`AddVectoredExceptionHandler` 走的是 ntdll 异常分发链，不依赖 C++ 编译器能否捕获 SEH，程序也不靠 `catch(...)` 去吞硬件异常。

## 配置、占位符与日志

占位符只列本卡用到的项：`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 是 D02 第 2 节已有项；`<THREAD_ID>`、`<TARGET_API>` 按需求行原文与 D02 第 2.1 节命名规则在本卡声明（`<THREAD_ID>` 与库内部分卡片使用的 `<TARGET_TID>` 含义相近，`<TARGET_API>` 与 `<HOOK_FUNCTION>` 相近；跨卡复用前须登记 D02 第 2 节并同步 D18 术语表）：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>`（D02 2.5） | uint32；D02 表示意默认 `1234`，本卡编译默认宏取安全保留值 `0`；十进制非负整数，运行前用 `Get-Process -Id <PID>` 核对 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | `0` 表示当前进程作为自备测试进程（安全默认）；等于当前 PID 也走进程内组合验证；非零外部 PID 需 `--lab-owned` 与显式 `<THREAD_ID>`，拒绝 PID 0/4（作为外部目标时）与系统/关键/WOW64 进程 |
| `<THREAD_ID>`（本卡声明） | uint32，卡级默认 `0`；十进制非负整数 | `thread_id` | `CSKF_THREAD_ID` | `CSKF_THREAD_ID_DEFAULT` | `--thread-id` | `0` 时进程内模式自动用自建专用靶线程 TID；非零时指定 `<TARGET_PID>` 内线程 TID，须经 Toolhelp 核对归属；外部模式必须非零显式提供 |
| `<TARGET_API>`（本卡声明） | string/enum，默认 `LabTargetApi`；取值 `LabTargetApi` 或 `GetTickCount` | `target_api` | `CSKF_TARGET_API` | `CSKF_TARGET_API_DEFAULT` | `--target-api` | 目标 API 名；`LabTargetApi` 为本卡自备无内联数学测试函数，`GetTickCount` 为 `kernel32.dll` 导出 API；外部进程模式仅允许 `GetTickCount`（经模块基址 + 本地导出 RVA 换算目标地址，且 RVA 须在目标 kernel32 映像内） |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（不扩展 D02 占位符表）：`--selftest`（离线只读自检）、`--lab-owned`（外部 `<TARGET_PID>` 必需的所有权确认）、`--mismatch-thread`（默认把 Dr 装到旁观线程以验证逐线程失配，配合 `--thread-id` 指定非靶线程 TID 也可自然触发失配分支）、`--drop-debug-flag`（教学故障注入：读取上下文后人为清掉 `CONTEXT_DEBUG_REGISTERS` 位，触发未置位拒绝与回滚分支）、`--no-suspend`（进程内模式退回清单最小掩码 `THREAD_GET_CONTEXT|THREAD_SET_CONTEXT`，不挂起线程；外部模式忽略此项强制挂起）、`--calls <n>`（每阶段调用次数，1–20，默认 3）、`--help`。

合并顺序为 `命令行 > CSKF_* 环境变量（非空才生效）> JSON 字段 > 编译期默认宏`，命令行或环境变量已给出的字段锁定，JSON 层不覆盖。错误分类：未知参数、缺值、越界（如 `calls` 超 1–20、`target_pid` 超 uint32）、`log_level`/`target_api` 非枚举、外部模式缺 `--lab-owned` 或 `<THREAD_ID>`、显式 `--config` 不存在退出 1（`E_ARG`），目标进程不存在退出 1（`E_NOT_FOUND`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容退出 3（`E_JSON`）；JSON 字段类型不符或环境变量数字非十进制文本退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`），其余读取失败退出 2（`E_INTERNAL`）。默认 `./cskf.json` 不存在时跳过文件层并记 WARN。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 0,
  "thread_id": 0,
  "target_api": "LabTargetApi",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离虚拟机临时目录使用，测试后删除，不提交入库；`target_pid`/`thread_id` 用 `0` 时程序在当前自备进程内创建专用靶线程并实测 Dr0 + `E9` 组合；做外部自备靶进程上下文核对时把 `target_pid`/`thread_id` 换成自建测试程序的实际 PID/TID（`Get-Process -Id <PID>` 与 `(Get-Process -Id <PID>).Threads` 查看），`target_api` 改为 `"GetTickCount"`，并在命令行另加 `--lab-owned`。JSON 不支持注释与尾随逗号。
检测/噪声：读取配置只打开本地 JSON 文件，不注册 VEH、不调用线程上下文或内存保护 API；`config.loaded` 只输出合并后的数值、枚举名与布尔标记，不输出配置原文、路径或绝对地址；未知字段只记字段名（`config.unknown_field`，WARN）。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `hwhookcombo`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符并转义）；可选 `err`（短码与原因，含原始 Win32 十进制错误码）、`bytes`（本卡表示补丁字节数、命中或线程计数等非负数量）、`duration_ms`（操作耗时）。主要事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.begin`、`selftest.ok`、`veh.added`、`sw.installed`、`dr.applied`、`dr.verified`、`combo.sw_only.ok`、`combo.forward.ok`、`combo.record.ok`、`thread.mismatch.confirmed`、`dr.restored`、`sw.restored`、`veh.removed`、`hook.combo.ok`、`external.context.verified`、`cleanup.warn`（WARN）、`recovery.forced`（WARN）、`fatal`（ERROR）。VEH 内部不写日志，命中记录由主控线程在阶段结束后汇总。

一条虚构的成功流程日志示例（时间戳与耗时为示意值，不是实测输出；`patchLen` 取决于编译器生成的实际序言指令边界）：

```jsonl
{"ts":"2026-12-23T08:10:00.100Z","level":"INFO","component":"hwhookcombo","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=0 tid=0 api=LabTargetApi level=INFO calls=3 suspend=1"}
{"ts":"2026-12-23T08:10:00.110Z","level":"INFO","component":"hwhookcombo","event":"veh.added","session_id":"","task_id":"","rc":0,"msg":"AddVectoredExceptionHandler(1) registered"}
{"ts":"2026-12-23T08:10:00.115Z","level":"INFO","component":"hwhookcombo","event":"sw.installed","session_id":"","task_id":"","rc":0,"msg":"E9 software hook installed via VirtualProtect RWX window; original page protection restored","bytes":9}
{"ts":"2026-12-23T08:10:00.120Z","level":"INFO","component":"hwhookcombo","event":"dr.applied","session_id":"","task_id":"","rc":0,"msg":"Dr0=target Dr7 L0=1 RW0=00 applied via SetThreadContext and read back","bytes":1}
{"ts":"2026-12-23T08:10:00.125Z","level":"INFO","component":"hwhookcombo","event":"combo.forward.ok","session_id":"","task_id":"","rc":0,"msg":"forward phase passed: VEH forwarded hits to original trampoline, E9 detour skipped"}
{"ts":"2026-12-23T08:10:00.130Z","level":"INFO","component":"hwhookcombo","event":"combo.record.ok","session_id":"","task_id":"","rc":0,"msg":"record phase passed: VEH cleared Dr6 and resumed with RF into E9 detour"}
{"ts":"2026-12-23T08:10:00.135Z","level":"INFO","component":"hwhookcombo","event":"dr.restored","session_id":"","task_id":"","rc":0,"msg":"Dr7=0 and SetThreadContext restored on all instrumented threads"}
{"ts":"2026-12-23T08:10:00.138Z","level":"INFO","component":"hwhookcombo","event":"hook.combo.ok","session_id":"","task_id":"","rc":0,"msg":"Dr0 hardware hook and E9 trampoline combination verified and rolled back","duration_ms":38}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。注意 `msg` 中不打印 `Dr0`/trampoline 绝对地址，避免泄露目标进程内存布局。
检测/噪声：日志为本程序自产记录，不是系统遥测；外部日志文件由 shell 重定向创建（会产生普通文件写入记录），不能替代 Sysmon/ETW-TI 或 EDR 观测，也不能反过来因为没看到本程序日志就断言没有异常分发。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线断言通过；进程内组合验证（含 `--mismatch-thread` 失配预期被证实）或外部自备靶进程受限 Dr 上下文核对完成且清理全部成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`calls` 越界、`log_level`/`target_api` 非枚举、`--target-pid` 非十进制 uint32；外部模式缺 `--lab-owned`、缺 `<THREAD_ID>` 或 `<TARGET_API>` 非 `GetTickCount`；显式 `--config` 不存在；外部目标 PID ≤4、TID 不属于 `<TARGET_PID>`、目标进程不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `AddVectoredExceptionHandler`、`CreateThread`、`CreateEventW`、Toolhelp 快照非权限系统失败；`origTrampoline`/relay 写入后资源分配异常；靶线程批次在 5000 ms 内未完成（`E_TIMEOUT`）；未预期 C++ 标准异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符；`CONTEXT_DEBUG_REGISTERS` 未在返回上下文中置位（含 `--drop-debug-flag` 注入）；Dr0–Dr3 或 Dr7 使能位被调试器/其它组件占用；`IsDebuggerPresent()` 为真；外部目标 WOW64、`IsProcessCritical` 或系统进程黑名单命中；目标入口序言不支持、含 RIP 相对寻址或已是 `E9`、无 ±2 GB 内 relay 落点、`SetThreadContext` 后回读不符、阶段命中计数断言不符、清理后字节摘要不符（`E_VERIFY`） |
| 4 | `E_PERM` | `SetThreadContext` 返回 `ERROR_NOACCESS(998)` 或 `ERROR_ACCESS_DENIED(5)`；`OpenThread`、`GetThreadContext`、`SuspendThread` 因权限返回 `5`/`998`；`VirtualProtect` 改 `.text` 保护被拒（`5`/`998`）；配置文件读取权限被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 硬件断点Hook组合验证.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具集；Windows SDK 10.0.22621；输出 `硬件断点Hook组合验证.exe`，编译产物不提交；VEH 走系统异常分发链，程序不依赖 C++ `catch(...)` 捕获硬件异常，故用 `/EHsc` 即可）。

校验：`硬件断点Hook组合验证.exe --selftest`（只读离线自检，不注册 VEH、不调用 `OpenThread`/`GetThreadContext`/`SetThreadContext`/`VirtualProtect`；期望 stdout 输出 `selftest ok:` 摘要且退出码 0，`stderr` JSON Lines 可用 `2>verify.jsonl && jq -c . verify.jsonl` 核对后删除临时文件；进程内动态组合验证须在隔离虚拟机快照上显式运行，本卡未实测）。

## 代码单元

源码按职责分为 12 段，每段依次为解析、代码块与紧邻的 `条件：`/`检测/噪声：` 两行；按源码顺序拼合（去掉各块首行段标注注释或直接保留 `//` 注释）即得单文件 `硬件断点Hook组合验证.cpp`。

### 1. 文件头、常量、共享状态与内置目标函数

本段给出编译宏、头文件、Dr6/Dr7/EFlags 与异常码常量、运行配置 `Config`、线程槽位 `TargetSlot`、组合状态 `LabState` 与受控错误 `CardError`。全局状态位于本 EXE 映像数据区，VEH 只访问其中的 POD 字段与原子计数；`LabTargetApi` 用 `volatile` 局部变量阻止编译器折叠成纯常数返回，同时保持足够函数体长度，供后续安全截取序言字节。

```cpp
// 硬件断点Hook组合验证.cpp 第 1/12 段：文件头、常量、共享状态与内置目标函数
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetThreadId、IsDebuggerPresent 等原型需要 >= 0x0600
#endif
#include <windows.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <string>
#include <vector>

namespace {  // 匿名命名空间：内部符号仅本翻译单元可见，main 在段末闭合后定义于全局作用域
// 单步异常码与继续语义：0x80000004 即 x86/x64 #DB 调试异常对应的 Win32 异常码。
constexpr DWORD kStatusSingleStep = 0x80000004UL;
constexpr LONG kContSearch = EXCEPTION_CONTINUE_SEARCH;       // 0：交下一 VEH/调试器/SEH
constexpr LONG kContExec = EXCEPTION_CONTINUE_EXECUTION;      // -1：按 ContextRecord 继续执行
// CONTEXT_DEBUG_REGISTERS 在 AMD64 下为 0x00100010；所有 Dr 读写与回写都必须带这一位。
constexpr DWORD kContextDbg = CONTEXT_DEBUG_REGISTERS;
// Dr7 第 0 路控制掩码：bit0 L0、bit1 G0、bit16-17 RW0、bit18-19 LEN0 共 6 位。
constexpr DWORD64 kDr7Slot0Mask = 0x000F0003ULL, kDr7L0 = 0x1ULL;
constexpr DWORD64 kDr7EnableAll = 0xFFULL;  // bit0..7：L0,G0..L3,G3 全部本地/全局使能位
constexpr DWORD64 kDr6B0 = 0x1ULL, kDr6Bs = 0x4000ULL;  // Dr6.B0=Dr0 命中；Dr6.BS=TF 单步陷阱
constexpr DWORD64 kEflagsRf = 0x00010000ULL;            // EFlags bit16 RF：抑制单条指令断点
constexpr uint32_t kErrNoAccess = 998;                  // ERROR_NOACCESS
constexpr size_t kMaxCfgBytes = 1048576;                // D02 配置文件上限 1 MiB
constexpr int kMaxHitRecords = 64;                      // VEH 内定长记录缓冲上限（不堆分配）

using TargetApiFn = DWORD (WINAPI*)(DWORD);  // 统一目标原型；x64 下无参 API 会忽略多余 RCX
using PfnIsCritical = BOOL (WINAPI*)(HANDLE, PBOOL);

// Config：四层合并并校验后的运行参数；pid/tid=0 为卡内保留的「自动选择本进程/专用靶线程」语义。
struct Config {
    uint32_t targetPid = 0, threadId = 0, calls = 3;
    std::string targetApi = "LabTargetApi", logLevel = "INFO";
    bool selftest = false, labOwned = false, mismatch = false;
    bool dropFlag = false, suspendThreads = true;
};
// TargetSlot：一条被本程序写入 Dr 上下文的线程句柄与挂起账目，用于精确回滚。
struct TargetSlot {
    DWORD tid = 0;
    HANDLE hThread = nullptr;          // OpenThread 打开的句柄，收尾关闭
    DWORD prevSuspend = 0;             // SuspendThread 返回的旧挂起计数
    bool suspendedByUs = false;        // 当前是否由本方持有一次挂起（防多调 ResumeThread）
    bool installed = false;            // 是否已成功 SetThreadContext 写入本方 Dr0/Dr7
};
// LabState：进程内软件 Hook、跳板、VEH 与线程/事件句柄的总账本；全部字段零初始化。
struct LabState {
    ULONG_PTR targetAddr = 0, relayAddr = 0, origTrampolineAddr = 0;
    DWORD patchLen = 0, oldProtect = 0;
    BYTE savedBytes[16] = {};
    bool swInstalled = false, inProcThreads = false;
    PVOID codeBlock = nullptr, vehHandle = nullptr;
    SIZE_T codeBlockSize = 0;
    TargetSlot slots[16] = {};
    int slotCount = 0;
    HANDLE hWorker = nullptr, hBystander = nullptr, startEvent = nullptr, doneEvent = nullptr, stopEvent = nullptr;
    DWORD workerTid = 0, bystanderTid = 0;
};
// HitRecord：VEH 内写入的轻量定长记录，只含整数，避免异常上下文中的堆锁竞争。
struct HitRecord { DWORD tid; ULONG_PTR rip; };
// CardError：受控异常，code 取 D02 退出码 0–4，shortCode 为 E_* 短码，detail 写入 fatal.err。
struct CardError : std::exception {
    int code; const char* shortCode; std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};

Config g_cfg{};
LabState g_lab{};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// VEH 与主控线程共享的原子计数和只读目标地址；g_expectedTids 保存允许 VEH 处理的受测 TID。
ULONG_PTR g_vehTargetAddr = 0;
volatile LONG g_expectedTids[8] = {}, g_vehMode = 1;
volatile LONG g_vehHits = 0, g_vehForwards = 0, g_vehRecords = 0, g_swDetours = 0, g_unexpectedHits = 0;
volatile LONG g_workCount = 0, g_callsDone = 0, g_lastResult = 0;
volatile LONG g_hitRecCount = 0;
HitRecord g_hits[kMaxHitRecords] = {};

// LabTargetApi：内置自备测试函数，不读写外部资源；noinline 保证地址稳定且序言边界可独立观察。
__declspec(noinline) DWORD WINAPI LabTargetApi(DWORD x) {
    volatile DWORD acc = x * 3u + 11u;  // volatile 强制在栈上保留中间值，避免优化为立即数返回
    for (DWORD i = 0; i < 8; ++i) acc = (acc + i * 17u) ^ (acc >> 3);  // 拉长函数体，远离尾部 ret
    return static_cast<DWORD>(acc) ^ 0x5Au;
}
// expectedLabValue：不调用目标函数，独立复算 LabTargetApi 的期望值供结果断言使用。
DWORD expectedLabValue(DWORD x) {
    DWORD acc = x * 3u + 11u;
    for (DWORD i = 0; i < 8; ++i) acc = (acc + i * 17u) ^ (acc >> 3);
    return acc ^ 0x5Au;
}
```

条件：见卡头前提；本段只声明常量、全局内存状态与纯函数，包含头文件前定义 `WIN32_LEAN_AND_MEAN`/`NOMINMAX`，仅 x64 MSVC 编译。
检测/噪声：无独立行为，随主流程（配置加载与后续组合验证）触发；静态初始化不产生文件、进程、VEH 或线程上下文事件。

### 2. JSON Lines 日志与基础编码/数值工具

本段实现 D02 第 4 节 `stderr` JSON Lines 输出（`levelOf`、`jsonEscape`、`utcNow`、`emitLog`）以及错误码格式化、ANSI 转宽字符与严格 uint32 十进制解析。`emitLog` 固定 `component` 为 `hwhookcombo`，`session_id`/`task_id` 恒空串，`msg`/`err` 限长并转义，低级别直接丢弃，写失败不改退出码。

```cpp
// 硬件断点Hook组合验证.cpp 第 2/12 段：JSON Lines 日志与基础编码/数值工具
// levelOf：把日志级别名映射为 0..3；非法名称返回 -1 供配置校验拒绝。
int levelOf(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；输入 UTF-8 多字节原样保留，不输出外层引号。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：从系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳，不使用本地时区。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 固定字段向 stderr 写一行 JSON Lines；lvl < g_logLevel 或写失败均静默返回。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const std::string& err = std::string(),
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;  // 低于阈值直接过滤，避免 DEBUG 噪声落盘
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"hwhookcombo\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段仅在非空/非负时输出，不写 null 占位
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// winErrText：把 GetLastError 值固定格式化为十进制文本，避免本地化消息含换行或系统路径。
std::string winErrText(DWORD e) { return "Win32 error " + std::to_string(static_cast<unsigned long>(e)); }
// toWide：把 argv/环境读取的 ANSI 字符串转 UTF-16 供 Win32 宽字符 API 使用；空串或失败返回空串。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// parseU32：严格十进制解析 uint32（拒绝正负号、空白、前导零以外的非数字字符与 >0xFFFFFFFF），失败返回 false。
bool parseU32(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10u + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;  // 超 uint32 上界立即拒绝，防回绕
    }
    out = static_cast<uint32_t>(v);
    return true;
}
// allDigits：判断字符串是否全为十进制数字，供环境变量解析区分「非数字类型（E_VERIFY）」与「数值越界（E_ARG）」。
bool allDigits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}
```

条件：见卡头前提；本段只要求 `stderr` 可写与系统时钟可读；`emitLog` 不在 `VectoredHandler` 内调用。
检测/噪声：无独立系统行为，随主流程各阶段触发；重定向 `stderr` 到文件时产生普通文件创建/写入，日志不记录绝对内存地址或凭据。

### 3. UTF-8 校验与最小严格 JSON 对象解析

本段提供配置读取用的 `validUtf8` 与 `JsonParser`：只提取顶层 `target_pid`、`thread_id`（非负整数字面量）与 `target_api`、`log_level`（字符串），未知键只记录键名并跳过其语法合法的值。解析器拒绝 BOM、非法 UTF-8、重复键、未闭合字符串、非法 `\u` 代理项、`NaN`/`Infinity`、注释与尾随内容；解析失败由上层按 `E_JSON`（退出 3）处理，提取到类型不符的已知键由上层按 `E_VERIFY`（退出 3）处理。

```cpp
// 硬件断点Hook组合验证.cpp 第 3/12 段：UTF-8 校验与最小严格 JSON 对象解析
// validUtf8：按 RFC 3629 逐码点校验 UTF-8，拒绝截断、坏续字节、过长编码、超 U+10FFFF 与代理区。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// JsonVal：单个顶层字段的解析结果；kind 'n'=非负整数文本、's'=字符串、'x'=类型不符。
struct JsonVal { bool present = false; char kind = 0; std::string str; };
struct JsonDoc {
    JsonVal pid, tid, api, level;
    std::vector<std::string> unknown;  // 只保留未知字段名，不保留值
};
// JsonParser：RFC 8259 子集单遍解析器；顶层对象提取本卡 4 个字段，其余值仅做语法与深度校验。
struct JsonParser {
    const std::string& s; size_t p = 0; int depth = 0;
    explicit JsonParser(const std::string& t) : s(t) {}
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    bool hex4(unsigned int& out) {  // 读取 4 位十六进制，非法字符返回 false
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    bool parseString(std::string& out) {  // 解析引号字符串并处理转义；孤立代理项与控制字符拒绝
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break;
                case 'b': out += '\b'; break; case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
                    if (cp < 0x80) out += static_cast<char>(cp);
                    else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 63)); }
                    else { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 63)); out += static_cast<char>(0x80 | (cp & 63)); }
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool parseNumber(std::string& raw, bool& pureInt) {  // 按 RFC 8259 校验数值词法并标出是否为纯非负整数
        size_t start = p; pureInt = true;
        if (p < s.size() && s[p] == '-') { pureInt = false; ++p; }
        if (p >= s.size()) return false;
        if (s[p] == '0') { ++p; if (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) return false; }
        else { if (!std::isdigit(static_cast<unsigned char>(s[p]))) return false; while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p; }
        if (p < s.size() && s[p] == '.') {
            pureInt = false; ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            pureInt = false; ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        raw = s.substr(start, p - start); return true;
    }
    bool skipValue() {  // 跳过任意合法 JSON 值（限深 32），只校验语法不保存内容
        if (++depth > 32) return false;
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp, raw; bool pi = false;
            if (c == '"') ok = parseString(tmp);
            else if (c == '{') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) { ws(); if (!parseString(tmp)) { ok = false; break; } ws(); if (p >= s.size() || s[p++] != ':') { ok = false; break; } if (!skipValue()) { ok = false; break; } ws(); if (p >= s.size()) { ok = false; break; } if (s[p] == ',') { ++p; continue; } if (s[p] == '}') { ++p; break; } ok = false; break; }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) { if (!skipValue()) { ok = false; break; } ws(); if (p >= s.size()) { ok = false; break; } if (s[p] == ',') { ++p; continue; } if (s[p] == ']') { ++p; break; } ok = false; break; }
            } else if (s.compare(p, 4, "true") == 0) { p += 4; ok = true; }
            else if (s.compare(p, 5, "false") == 0) { p += 5; ok = true; }
            else if (s.compare(p, 4, "null") == 0) { p += 4; ok = true; }
            else ok = parseNumber(raw, pi);
        }
        --depth; return ok;
    }
    bool parseTop(JsonDoc& doc) {  // 顶层必须为单个 JSON 对象，键不重复且完整消费文本
        ws(); if (p >= s.size() || s[p++] != '{') return false;
        ws(); if (p < s.size() && s[p] == '}') { ++p; ws(); return p == s.size(); }
        for (;;) {
            std::string key; ws(); if (!parseString(key)) return false; ws();
            if (p >= s.size() || s[p++] != ':') return false; ws();
            JsonVal* slot = key == "target_pid" ? &doc.pid : key == "thread_id" ? &doc.tid :
                key == "target_api" ? &doc.api : key == "log_level" ? &doc.level : nullptr;
            if (slot && slot->present) return false;  // 重复键按 E_JSON 拒绝
            if (slot) slot->present = true;
            if (slot && (key == "target_api" || key == "log_level")) {
                if (p < s.size() && s[p] == '"') { slot->kind = 's'; if (!parseString(slot->str)) return false; }
                else { slot->kind = 'x'; if (!skipValue()) return false; }
            } else if (slot) {
                std::string raw; bool pi = false;
                if (p < s.size() && (s[p] == '-' || (s[p] >= '0' && s[p] <= '9'))) {
                    if (!parseNumber(raw, pi)) return false;
                    slot->kind = pi ? 'n' : 'x'; slot->str = raw;
                } else { slot->kind = 'x'; if (!skipValue()) return false; }
            } else {
                if (std::find(doc.unknown.begin(), doc.unknown.end(), key) != doc.unknown.end()) return false;  // 未知键重复同属 E_JSON
                doc.unknown.push_back(key); if (!skipValue()) return false;
            }
            ws(); if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; break; }
            return false;
        }
        ws(); return p == s.size();
    }
};
```
条件：见卡头前提；输入字节数须 ≤1 MiB 且在进入 `JsonParser` 前完成 BOM 与 `validUtf8` 检查；`JsonParser` 持有字符串引用，解析期间原文本须存活。
检测/噪声：无独立行为，随主流程（`loadAndMergeConfig` 配置合并）触发；纯内存解析，不访问文件或进程对象。

### 4. 命令行解析、配置文件读取与四层配置合并

本段按 D02 第 3、6 节实现命令行解析与「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并。配置文件用 Win32 只读句柄分块读入并限制 1 MiB；默认路径缺失只记 WARN 跳过文件层，显式指定缺失退出 1。合并完成后统一校验枚举与数值范围并设置全局日志阈值，不输出配置原文或文件路径。

```cpp
// 硬件断点Hook组合验证.cpp 第 4/12 段：命令行解析、配置文件读取与四层配置合并
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 0  // 0 为本卡安全保留值：当前进程自备测试模式
#endif
#ifndef CSKF_THREAD_ID_DEFAULT
#define CSKF_THREAD_ID_DEFAULT 0   // 0 为自动创建/选择专用靶线程
#endif
#ifndef CSKF_TARGET_API_DEFAULT
#define CSKF_TARGET_API_DEFAULT "LabTargetApi"
#endif

// CliInput：命令行显式给出的覆盖值与来源标记（has* 为 true 才参与最高优先级覆盖）。
struct CliInput {
    std::string cfgPath, logLevel, targetApi;
    uint32_t pid = 0, tid = 0, calls = 3;
    bool hasCfg = false, hasLevel = false, hasApi = false, hasPid = false, hasTid = false, hasCalls = false;
    bool selftest = false, labOwned = false, mismatch = false, dropFlag = false, noSuspend = false, help = false;
};
// usage：向 stdout 打印命令行摘要；无返回值，不修改任何状态。
void usage() {
    std::printf("Hardware breakpoint Dr0 + E9 trampoline combination check (R-C2X-258, lab only)\n"
                "  --config <file> --log-level DEBUG|INFO|WARN|ERROR\n"
                "  --target-pid <uint32>  0=self process (default), or lab PID with --lab-owned\n"
                "  --thread-id <uint32>   0=auto worker thread, or thread TID in target_pid\n"
                "  --target-api LabTargetApi|GetTickCount --calls <1..20>\n"
                "  --lab-owned --mismatch-thread --drop-debug-flag --no-suspend\n"
                "  --selftest             offline read-only checks only\n"
                "  --help                 show this help and exit 0\n");
}
// parseArgs：顺序解析 argv，缺值、未知参数或数值非法抛 CardError(1,"E_ARG")；--help 只置标记交 run 退出 0。
CliInput parseArgs(int argc, char** argv) {
    CliInput o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto need = [&](const char* n) -> std::string {  // 取选项参数并前移游标；缺值抛 E_ARG
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(n) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--lab-owned") o.labOwned = true;
        else if (a == "--mismatch-thread") o.mismatch = true;
        else if (a == "--drop-debug-flag") o.dropFlag = true;
        else if (a == "--no-suspend") o.noSuspend = true;
        else if (a == "--config") { o.cfgPath = need("--config"); o.hasCfg = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.hasLevel = true; }
        else if (a == "--target-api") { o.targetApi = need("--target-api"); o.hasApi = true; }
        else if (a == "--target-pid" || a == "--thread-id" || a == "--calls") {
            std::string v = need(a.c_str()); uint32_t n = 0;
            if (!parseU32(v, n)) throw CardError(1, "E_ARG", a + " must be decimal uint32");
            if (a == "--target-pid") { o.pid = n; o.hasPid = true; }
            else if (a == "--thread-id") { o.tid = n; o.hasTid = true; }
            else {
                if (n < 1 || n > 20) throw CardError(1, "E_ARG", "--calls must be in 1..20");
                o.calls = n; o.hasCalls = true;
            }
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
// envVal：读取环境变量名对应的非空字符串；未设置或空串返回空串（空串按未设置处理）。
std::string envVal(const char* name) { const char* v = std::getenv(name); return v ? std::string(v) : std::string(); }
// readConfigFile：读取配置文本；默认缺失返回空文本并置 loaded=false，显式缺失/超 1 MiB/BOM/权限问题按 D02 抛错。
std::string readConfigFile(const std::wstring& path, bool explicitCfg, bool& loaded) {
    loaded = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || (e == ERROR_ACCESS_DENIED && !explicitCfg)) {
            if (explicitCfg && e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "explicit config access denied");
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config not found");
            return {};
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config open denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErrText(e));
    }
    std::string text; BYTE buf[4096]; DWORD got = 0;
    for (;;) {
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed: " + winErrText(e));
        }
        if (!got) break;
        text.append(reinterpret_cast<const char*>(buf), got);
        if (text.size() > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
    }
    CloseHandle(h);
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    loaded = true; return text;
}
// loadAndMergeConfig：按四层优先级合并本卡 4 个占位符字段并校验；失败抛 CardError 对应退出码与短码。
Config loadAndMergeConfig(const CliInput& o) {
    std::string envCfg = envVal("CSKF_CONFIG");
    bool explicitCfg = o.hasCfg || !envCfg.empty();  // 命令行或 CSKF_CONFIG 任一给出即视为显式配置
    std::string cfgPath = o.hasCfg ? o.cfgPath : (!envCfg.empty() ? envCfg : CSKF_CONFIG_DEFAULT);
    bool loaded = false; std::string text = readConfigFile(toWide(cfgPath), explicitCfg, loaded);
    JsonDoc d;  // text 在本函数内一直存活到解析结束
    if (loaded) {
        if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "config empty or invalid UTF-8");
        JsonParser jp(text); if (!jp.parseTop(d)) throw CardError(3, "E_JSON", "config JSON syntax/duplicate-key invalid");
    }
    // 先把 JSON 层字段转为可选值：类型不符归 E_VERIFY(3)，整数超 uint32 归 E_ARG(1)。
    uint32_t jPid = 0, jTid = 0; bool jHasPid = false, jHasTid = false;
    std::string jApi, jLevel;
    if (d.pid.present) { if (d.pid.kind != 'n') throw CardError(3, "E_VERIFY", "target_pid must be non-negative integer"); if (!parseU32(d.pid.str, jPid)) throw CardError(1, "E_ARG", "target_pid out of uint32 range"); jHasPid = true; }
    if (d.tid.present) { if (d.tid.kind != 'n') throw CardError(3, "E_VERIFY", "thread_id must be non-negative integer"); if (!parseU32(d.tid.str, jTid)) throw CardError(1, "E_ARG", "thread_id out of uint32 range"); jHasTid = true; }
    if (d.api.present) { if (d.api.kind != 's') throw CardError(3, "E_VERIFY", "target_api must be string"); jApi = d.api.str; }
    if (d.level.present) { if (d.level.kind != 's') throw CardError(3, "E_VERIFY", "log_level must be string"); jLevel = d.level.str; }
    // 环境变量层：非空字符串优先于 JSON；数字非纯十进制归 E_VERIFY(3)，越界归 E_ARG(1)。
    std::string ePid = envVal("CSKF_TARGET_PID"), eTid = envVal("CSKF_THREAD_ID");
    std::string eApi = envVal("CSKF_TARGET_API"), eLvl = envVal("CSKF_LOG_LEVEL");
    uint32_t vPid = 0, vTid = 0;
    if (!ePid.empty() && (!allDigits(ePid) || !parseU32(ePid, vPid))) throw CardError(allDigits(ePid) ? 1 : 3, allDigits(ePid) ? "E_ARG" : "E_VERIFY", "CSKF_TARGET_PID invalid");
    if (!eTid.empty() && (!allDigits(eTid) || !parseU32(eTid, vTid))) throw CardError(allDigits(eTid) ? 1 : 3, allDigits(eTid) ? "E_ARG" : "E_VERIFY", "CSKF_THREAD_ID invalid");
    Config c;
    // 命令行最高；其次非空环境变量；再次 JSON 字段；最后编译默认宏。
    c.targetPid = o.hasPid ? o.pid : (!ePid.empty() ? vPid : (jHasPid ? jPid : static_cast<uint32_t>(CSKF_TARGET_PID_DEFAULT)));
    c.threadId = o.hasTid ? o.tid : (!eTid.empty() ? vTid : (jHasTid ? jTid : static_cast<uint32_t>(CSKF_THREAD_ID_DEFAULT)));
    c.targetApi = o.hasApi ? o.targetApi : (!eApi.empty() ? eApi : (!jApi.empty() ? jApi : CSKF_TARGET_API_DEFAULT));
    c.logLevel = o.hasLevel ? o.logLevel : (!eLvl.empty() ? eLvl : (!jLevel.empty() ? jLevel : CSKF_LOG_LEVEL_DEFAULT));
    c.selftest = o.selftest; c.labOwned = o.labOwned; c.mismatch = o.mismatch;
    c.dropFlag = o.dropFlag; c.suspendThreads = !o.noSuspend;
    if (o.hasCalls) c.calls = o.calls;
    int lv = levelOf(c.logLevel);
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (c.targetApi != "LabTargetApi" && c.targetApi != "GetTickCount") throw CardError(1, "E_ARG", "target_api must be LabTargetApi or GetTickCount");
    g_logLevel = lv;  // 校验通过后才更新阈值，使后续未知字段 WARN 按新级别过滤
    for (const auto& k : d.unknown) emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    if (!loaded) emitLog(2, "WARN", "config.default_missing", 0, "config file missing; defaults used");
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: pid=" + std::to_string(c.targetPid) + " tid=" + std::to_string(c.threadId) +
            " api=" + c.targetApi + " level=" + c.logLevel + " calls=" + std::to_string(c.calls) + " suspend=" + (c.suspendThreads ? "1" : "0"));
    return c;
}
```

条件：见卡头前提；配置路径不超过系统路径长度限制，文件以只读共享方式打开，不修改配置文件、不写环境变量。
检测/噪声：读取配置产生普通文件读取（若开启文件审计可见），写 `stderr` 日志；不产生 `OpenThread`、`VirtualProtect`、VEH 或线程上下文事件；JSON 非法与权限错误分别落退出码 3 与 4。

### 5. x64 序言长度解析、补丁跨度计算与目标地址解析

本段实现 `E9` 内联补丁的前置保护：`decodeInsnLen` 只识别常见序言指令白名单并拒绝 RIP 相对寻址与非位置无关寻址；`patchSpanFromBytes` 累加完整指令直到总字节数 `>=5`（纯函数，供 `--selftest` 离线验证）；`computePatchSpan` 在写任何字节前用 `VirtualQuery` 核对目标可读、已提交且 32 字节预览落在同一内存区域内。入口已是 `E9` 或序言不在支持集合时安全失败，不猜字节。

```cpp
// 硬件断点Hook组合验证.cpp 第 5/12 段：x64 序言长度解析、补丁跨度计算与目标地址解析
// decodeInsnLen：保守解析一条序言指令长度；不支持 opcode、RIP 相对或无基址绝对 SIB 寻址返回 0，长度上限 15。
int decodeInsnLen(const BYTE* b) {
    int i = 0; bool rexW = false, op16 = false;
    for (;;) {  // 跳过 REX、操作数宽度与 REP 前缀
        BYTE c = b[i];
        if (c >= 0x40 && c <= 0x4F) { rexW = (c & 8) != 0; ++i; continue; }
        if (c == 0x66) { op16 = true; ++i; continue; }
        if (c == 0xF3 || c == 0xF2) { ++i; continue; }
        break;
    }
    BYTE op = b[i++]; bool hasModrm = false; int imm = 0;
    if (op == 0x0F) {
        BYTE op2 = b[i++];
        if (op2 == 0x1E) return (b[i] == 0xFA || b[i] == 0xFB) ? i + 1 : 0;  // endbr64
        if (op2 != 0x1F) return 0;  // 仅放行多字节 NOP 0F 1F 继续走 ModRM
        hasModrm = true;
    } else if ((op >= 0x50 && op <= 0x57) || (op >= 0x58 && op <= 0x5F) || op == 0x90) {
        return i;  // push/pop 寄存器或单字节 nop，无 ModRM 与立即数
    } else if (op >= 0xB8 && op <= 0xBF) {
        return i + (rexW ? 8 : (op16 ? 2 : 4));  // mov r, imm32/imm64（movabs）
    } else if (op == 0x88 || op == 0x89 || op == 0x8A || op == 0x8B || op == 0x8D || op == 0x84 || op == 0x85) {
        hasModrm = true;  // mov/lea/test 寄存器与内存形式
    } else if (op == 0x83 || op == 0x80 || op == 0xC6) {
        hasModrm = true; imm = 1;  // 组操作 imm8（如 sub rsp, imm8 的 83 EC xx）
    } else if (op == 0x81 || op == 0xC7) {
        hasModrm = true; imm = op16 ? 2 : 4;  // 组操作 imm16/32 与 mov r/m, imm
    } else return 0;  // E8/E9 相对跳转、FF 间接跳等一律不放行，避免重定位错误
    if (hasModrm) {
        BYTE m = b[i++]; int mod = m >> 6, rm = m & 7;
        if (mod != 3 && rm == 5) return 0;  // mod=00, rm=101 为 RIP 相对 disp32，复制到跳板后地址会错
        if (mod != 3 && rm == 4) {
            BYTE sib = b[i++];
            if (mod == 0 && (sib & 7) == 5) return 0;  // SIB 无基址 disp32 绝对寻址同样不做位置无关拷贝
        }
        if (mod == 1) i += 1; else if (mod == 2) i += 4;  // disp8 / disp32 偏移
    }
    i += imm;
    return (i > 0 && i <= 15) ? i : 0;  // x86-64 单条指令硬件上限 15 字节
}
// patchSpanFromBytes：从 32 字节序言预览计算覆盖完整指令的补丁跨度（5..15）；入口已是 E9 或解析失败返回 0。
int patchSpanFromBytes(const BYTE* h) {
    if (h[0] == 0xE9) return 0;  // 已有相对跳转补丁或原始就是 jmp，拒绝盲目叠加
    int total = 0;
    while (total < 5) {
        int n = decodeInsnLen(h + total);
        if (n <= 0 || total + n > 15) return 0;  // 未知指令或超 15 字节立即安全失败
        total += n;  // 只在完整指令边界推进，多出的非整 5 字节余量用 NOP 填充
    }
    return total;
}
// isReadableProtect：判断 VirtualQuery 返回的页保护是否可读且非守卫页/不可访问页。
bool isReadableProtect(DWORD p) {
    if (p & (PAGE_GUARD | PAGE_NOACCESS)) return false;
    DWORD base = p & 0xFF;
    return base == PAGE_READONLY || base == PAGE_READWRITE || base == PAGE_WRITECOPY ||
           base == PAGE_EXECUTE_READ || base == PAGE_EXECUTE_READWRITE || base == PAGE_EXECUTE_WRITECOPY;
}
// computePatchSpan：用 VirtualQuery 核对目标 32 字节在同一已提交可读区域内，计算 patchLen 并保存原字节；失败抛 E_VERIFY/E_PERM。
void computePatchSpan(ULONG_PTR target) {
    if (!target) throw CardError(1, "E_ARG", "target address is null");
    MEMORY_BASIC_INFORMATION a{}, b{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(target), &a, sizeof(a)) != sizeof(a) ||
        VirtualQuery(reinterpret_cast<LPCVOID>(target + 31), &b, sizeof(b)) != sizeof(b))
        throw CardError(3, "E_VERIFY", "VirtualQuery failed on target prologue");
    if (a.State != MEM_COMMIT || a.BaseAddress != b.BaseAddress || !isReadableProtect(a.Protect))
        throw CardError(3, "E_VERIFY", "target prologue not committed/readable in single region");
    BYTE head[32]; memcpy(head, reinterpret_cast<const void*>(target), sizeof(head));
    int span = patchSpanFromBytes(head);
    if (span < 5 || span > 15) throw CardError(3, "E_VERIFY", "prologue cannot be safely patched with 5-byte E9");
    g_lab.targetAddr = target; g_lab.patchLen = static_cast<DWORD>(span);
    memcpy(g_lab.savedBytes, head, g_lab.patchLen);  // 保存原始序言，供跳板与还原双用途
}
// resolveLocalTargetAddr：按 <TARGET_API> 名称解析本进程目标地址；只支持白名单两个名称，未知抛 E_ARG。
ULONG_PTR resolveLocalTargetAddr(const std::string& name) {
    if (name == "LabTargetApi") return reinterpret_cast<ULONG_PTR>(&LabTargetApi);
    if (name == "GetTickCount") {
        HMODULE k = GetModuleHandleW(L"kernel32.dll");  // kernel32 在进程启动时已加载，不主动 LoadLibrary
        if (!k) throw CardError(2, "E_INTERNAL", "kernel32.dll module handle missing");
        FARPROC p = GetProcAddress(k, "GetTickCount");
        if (!p) throw CardError(2, "E_INTERNAL", "GetProcAddress(GetTickCount) failed");
        return reinterpret_cast<ULONG_PTR>(p);
    }
    throw CardError(1, "E_ARG", "unsupported target_api: " + name);
}
// checkBatchResult：核对一批调用后的返回值合理性；LabTargetApi 比对精确期望值，GetTickCount 仅做非异常标记检查。
void checkBatchResult() {
    DWORD r = static_cast<DWORD>(InterlockedCompareExchange(&g_lastResult, 0, 0));
    if (g_cfg.targetApi == "LabTargetApi" && r != expectedLabValue(7u))
        throw CardError(3, "E_VERIFY", "target return value mismatch after hook/forward");
}
```

条件：见卡头前提；`computePatchSpan` 只做读查询与内存读取，不修改页保护、不写字节；目标地址必须位于当前进程地址空间。
检测/噪声：`VirtualQuery` 是只读内存查询，不产生 Sysmon 8/10 或页保护翻转事件；`VirtualProtect` 尚未在本段调用，函数级异常（如目标页不可读）已先被查询拦截。

### 6. 近跳转块、原函数 trampoline 与 E9 软件 Hook 安装/还原

本段实现软件 Hook 层：在目标 ±2 GB 内分配 4 KiB `MEM_PRIVATE` 页（初 `PAGE_READWRITE`，写好后改 `PAGE_EXECUTE_READ`），偏移 0 放 14 字节 `FF 25` relay 跳到 `LabDetour`，偏移 32 放原函数 trampoline（`patchLen` 原字节 + `FF 25` 绝对跳回 `target + patchLen`）。`installSoftwareHook` 在短暂 `PAGE_EXECUTE_READWRITE` 窗口内写入 `E9 rel32` + NOP 填充并立即恢复原页保护；`uninstallSoftwareHook` 写回原字节并核对一致。

```cpp
// 硬件断点Hook组合验证.cpp 第 6/12 段：近跳转块、原函数 trampoline 与 E9 软件 Hook 安装/还原
// fitsRel32：判断 fromNext（E9 下一条指令地址）到 to 的有符号 32 位相对位移是否在 [-2GB, +2GB-1] 内。
bool fitsRel32(ULONG_PTR fromNext, ULONG_PTR to) {
    int64_t d = static_cast<int64_t>(to) - static_cast<int64_t>(fromNext);
    return d >= -2147483648LL && d <= 2147483647LL;
}
// LabDetour：软件 E9 层替身函数；递增软件命中计数后通过原函数 trampoline 调回原函数，返回原返回值。
__declspec(noinline) DWORD WINAPI LabDetour(DWORD x) {
    InterlockedIncrement(&g_swDetours);  // 原子计数，供主控线程阶段断言读取
    TargetApiFn orig = reinterpret_cast<TargetApiFn>(g_lab.origTrampolineAddr);
    return orig(x);  // 调用 origTrampoline：栈上返回地址指向此处，原序言执行后跳回 target+patchLen 并 ret
}
// allocateNearTarget：在 target 前后 64KB 对齐候选点尝试 VirtualAlloc，确保 relay 与 target+5 间距在 rel32 内。
PVOID allocateNearTarget(ULONG_PTR target, SIZE_T size) {
    for (uint64_t off = 0x10000000ULL; off <= 0x68000000ULL; off += 0x10000000ULL) {  // 256MB 步进试探到约 1.6GB
        for (int sign = -1; sign <= 1; sign += 2) {
            ULONG_PTR hint = sign < 0 ? (target > off + 0x10000ULL ? ((target - off) & ~0xFFFFULL) : 0)
                                      : ((target + off) & ~0xFFFFULL);
            if (hint < 0x10000ULL) continue;
            PVOID p = VirtualAlloc(reinterpret_cast<LPVOID>(hint), size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            if (!p) continue;  // 候选地址已被占用属正常情况，继续下一个
            if (fitsRel32(target + 5, reinterpret_cast<ULONG_PTR>(p))) return p;
            VirtualFree(p, 0, MEM_RELEASE);  // 超出 ±2GB 立即释放，不留垃圾页
        }
    }
    throw CardError(3, "E_VERIFY", "no near trampoline block within ±2GB rel32 range");
}
// buildTrampolines：分配近跳转块并写入 relay（跳 LabDetour）与 origTrampoline（原字节 + FF25 跳回 target+patchLen），改保护为 RX。
void buildTrampolines() {
    g_lab.codeBlockSize = 4096;
    BYTE* base = static_cast<BYTE*>(allocateNearTarget(g_lab.targetAddr, g_lab.codeBlockSize));
    g_lab.codeBlock = base;
    g_lab.relayAddr = reinterpret_cast<ULONG_PTR>(base);
    g_lab.origTrampolineAddr = reinterpret_cast<ULONG_PTR>(base + 32);
    memset(base, 0, 64);  // 清零头部元数据区，便于阅读与自检
    // relay（偏移 0）：FF 25 00 00 00 00 为 jmp qword ptr [rip+0]，紧随 8 字节绝对目标地址，不破坏寄存器。
    base[0] = 0xFF; base[1] = 0x25;
    ULONG_PTR detAddr = reinterpret_cast<ULONG_PTR>(&LabDetour);
    memcpy(base + 6, &detAddr, sizeof(detAddr));
    // origTrampoline（偏移 32）：先放完整原始序言字节，再用 FF 25 绝对跳回 target+patchLen。
    memcpy(base + 32, g_lab.savedBytes, g_lab.patchLen);
    size_t off = 32 + g_lab.patchLen;
    base[off] = 0xFF; base[off + 1] = 0x25;
    ULONG_PTR backAddr = g_lab.targetAddr + g_lab.patchLen;
    memcpy(base + off + 6, &backAddr, sizeof(backAddr));
    DWORD oldP = 0;
    if (!VirtualProtect(base, g_lab.codeBlockSize, PAGE_EXECUTE_READ, &oldP)) {
        DWORD e = GetLastError();
        throw CardError((e == ERROR_ACCESS_DENIED || e == kErrNoAccess) ? 4 : 2,
                        (e == ERROR_ACCESS_DENIED || e == kErrNoAccess) ? "E_PERM" : "E_INTERNAL",
                        "VirtualProtect trampoline RX failed: " + winErrText(e));
    }
    FlushInstructionCache(GetCurrentProcess(), base, g_lab.codeBlockSize);
}
// installSoftwareHook：短暂把目标代码页改为 PAGE_EXECUTE_READWRITE 写 E9 rel32+NOP，随后恢复 oldProtect 并刷指令缓存。
void installSoftwareHook() {
    DWORD tmp = 0;
    if (!VirtualProtect(reinterpret_cast<LPVOID>(g_lab.targetAddr), g_lab.patchLen, PAGE_EXECUTE_READWRITE, &g_lab.oldProtect)) {
        DWORD e = GetLastError();
        throw CardError((e == ERROR_ACCESS_DENIED || e == kErrNoAccess) ? 4 : 2,
                        (e == ERROR_ACCESS_DENIED || e == kErrNoAccess) ? "E_PERM" : "E_INTERNAL",
                        "VirtualProtect target RWX failed: " + winErrText(e));
    }
    g_lab.swInstalled = true;  // 页保护已变即登记，后续任何异常都由守卫还原字节与保护
    BYTE patch[16]; memset(patch, 0x90, sizeof(patch));  // 默认 NOP 填充 patchLen 尾差
    patch[0] = 0xE9;  // jmp rel32 opcode
    int64_t d64 = static_cast<int64_t>(g_lab.relayAddr) - static_cast<int64_t>(g_lab.targetAddr + 5);
    if (d64 < -2147483648LL || d64 > 2147483647LL) throw CardError(3, "E_VERIFY", "relay displacement out of rel32");
    int32_t disp = static_cast<int32_t>(d64);
    memcpy(patch + 1, &disp, sizeof(disp));  // 写入小端 4 字节相对位移
    memcpy(reinterpret_cast<void*>(g_lab.targetAddr), patch, g_lab.patchLen);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<LPCVOID>(g_lab.targetAddr), g_lab.patchLen);
    if (!VirtualProtect(reinterpret_cast<LPVOID>(g_lab.targetAddr), g_lab.patchLen, g_lab.oldProtect, &tmp))
        throw CardError(4, "E_PERM", "VirtualProtect restore original protect failed: " + winErrText(GetLastError()));
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<LPCVOID>(g_lab.targetAddr), g_lab.patchLen);
    if (*reinterpret_cast<volatile BYTE*>(g_lab.targetAddr) != 0xE9)
        throw CardError(3, "E_VERIFY", "E9 patch read-back mismatch");
    emitLog(1, "INFO", "sw.installed", 0, "E9 software hook installed via VirtualProtect RWX window; original page protection restored",
            std::string(), static_cast<long long>(g_lab.patchLen));
}
// uninstallSoftwareHook：把 savedBytes 原样写回、恢复 oldProtect 并 memcmp 核对；成功清除 swInstalled 标记。
void uninstallSoftwareHook() {
    if (!g_lab.swInstalled) return;  // 幂等：未安装或已卸载时直接返回
    DWORD tmp = 0, restoreTmp = 0;
    if (!VirtualProtect(reinterpret_cast<LPVOID>(g_lab.targetAddr), g_lab.patchLen, PAGE_EXECUTE_READWRITE, &tmp))
        throw CardError(4, "E_PERM", "VirtualProtect RWX for restore failed: " + winErrText(GetLastError()));
    memcpy(reinterpret_cast<void*>(g_lab.targetAddr), g_lab.savedBytes, g_lab.patchLen);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<LPCVOID>(g_lab.targetAddr), g_lab.patchLen);
    if (!VirtualProtect(reinterpret_cast<LPVOID>(g_lab.targetAddr), g_lab.patchLen, g_lab.oldProtect, &restoreTmp))
        throw CardError(4, "E_PERM", "VirtualProtect restore oldProtect failed: " + winErrText(GetLastError()));
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<LPCVOID>(g_lab.targetAddr), g_lab.patchLen);
    if (memcmp(reinterpret_cast<const void*>(g_lab.targetAddr), g_lab.savedBytes, g_lab.patchLen) != 0)
        throw CardError(3, "E_VERIFY", "restored prologue bytes mismatch");
    g_lab.swInstalled = false;
    emitLog(1, "INFO", "sw.restored", 0, "original bytes and VirtualProtect protection restored and verified",
            std::string(), static_cast<long long>(g_lab.patchLen));
}
```

条件：见卡头前提；`buildTrampolines`/`installSoftwareHook` 只作用于本进程地址空间（`VirtualProtect` 不支持跨进程），调用前须已通过 `computePatchSpan` 保存原字节；目标页写窗口保持可执行以兼顾并发取指。
检测/噪声：`VirtualAlloc` 创建 `MEM_PRIVATE` 可执行页并随后改为 RX；目标页发生 `PAGE_EXECUTE_READ` → `PAGE_EXECUTE_READWRITE`（`0x20`→`0x40`）→ 原保护的瞬时翻转（ETW-TI `NtProtectVirtualMemory` 可见），补丁生效窗口内 pe-sieve 等扫描可见入口 `E9` 且跳转目标落在私有可执行页（relay 页）；正常卸载后字节恢复、私有跳板释放，事后节级比对无差异；卸载完成时写 `sw.restored` 自产日志。

### 7. VEH 分类与捕获、错误归类、挂起账目与线程句柄辅助

本段实现纯函数 `classifyVehEvent`（供 VEH 与 `--selftest` 共用）、`VectoredHandler`、Win32 上下文错误码到 D02 退出码的映射（`998`/`5` → `E_PERM`），以及线程归属查询、`OpenThread` 和带 RAII 语义的挂起包装 `withSuspendedThread`。`VectoredHandler` 只做原子计数、定长记录与 `ContextRecord` 修改，不调用日志或 CRT 堆函数。

```cpp
// 硬件断点Hook组合验证.cpp 第 7/12 段：VEH 分类与捕获、错误归类、挂起账目与线程句柄辅助
// contextWin32ToExit：把上下文/线程 API 的 Win32 错误码映射为 D02 退出码与短码；998/5 归权限 4，其余归校验 3。
int contextWin32ToExit(DWORD e, const char** shortCode) {
    if (e == kErrNoAccess || e == ERROR_ACCESS_DENIED) { *shortCode = "E_PERM"; return 4; }
    *shortCode = "E_VERIFY"; return 3;
}
// throwContextError：按 contextWin32ToExit 抛受控异常；998 时在原因中显式写出 ERROR_NOACCESS(998) 便于检索教学。
[[noreturn]] void throwContextError(DWORD err, const char* api) {
    const char* sc = "E_VERIFY";
    int code = contextWin32ToExit(err, &sc);
    std::string msg = std::string(api) + (err == kErrNoAccess ? " returned ERROR_NOACCESS(998): " : " failed: ") + winErrText(err);
    throw CardError(code, sc, msg);
}
// isExpectedTid：判断 tid 是否在主控线程登记的受测线程表内；0 号槽与未登记项不匹配。
bool isExpectedTid(DWORD tid) {
    if (!tid) return false;
    for (int i = 0; i < 8; ++i) if (g_expectedTids[i] == static_cast<LONG>(tid)) return true;
    return false;
}
// classifyVehEvent：纯函数分类异常归属。返回 0=交原异常链、1=预期 Dr0 命中、2=特征吻合但落在非预期线程。
int classifyVehEvent(DWORD code, DWORD64 dr6, ULONG_PTR rip, DWORD tid) {
    if (code != kStatusSingleStep) return 0;      // 非 EXCEPTION_SINGLE_STEP（如访问违例）直接放行
    if (!(dr6 & kDr6B0)) return 0;                // 非 B0 命中（如调试器 TF 单步仅置 Dr6.BS）不接管
    if (!g_vehTargetAddr || rip != g_vehTargetAddr) return 0;  // 断点位置不是本卡目标入口则放行
    return isExpectedTid(tid) ? 1 : 2;            // 校验线程归属，区分预期线程与非预期线程
}
// VectoredHandler：进程级 VEH 回调；输入异常指针，返回 EXCEPTION_CONTINUE_EXECUTION 或 EXCEPTION_CONTINUE_SEARCH。
// 失败/非本方分支：返回 CONTINUE_SEARCH；本方分支必清 Dr6 并补 ContextFlags，转发模式改 Rip 到原函数跳板，记录模式置 RF 继续 E9。
LONG WINAPI VectoredHandler(PEXCEPTION_POINTERS info) {
    if (!info || !info->ExceptionRecord || !info->ContextRecord) return kContSearch;
    CONTEXT* ctx = info->ContextRecord;
    DWORD tid = GetCurrentThreadId();
    int kind = classifyVehEvent(info->ExceptionRecord->ExceptionCode, static_cast<DWORD64>(ctx->Dr6),
                                static_cast<ULONG_PTR>(ctx->Rip), tid);
    if (kind == 0) return kContSearch;  // 非本卡断点异常，继续走系统异常分发链
    if (kind == 2) {                    // 非预期线程上的特征异常：不吞、不清 Dr6，交回调试器或原链
        InterlockedIncrement(&g_unexpectedHits);
        return kContSearch;
    }
    LONG idx = InterlockedIncrement(&g_hitRecCount) - 1;  // 定长槽位原子领取，不在 VEH 内 new/malloc
    if (idx >= 0 && idx < kMaxHitRecords) { g_hits[idx].tid = tid; g_hits[idx].rip = static_cast<ULONG_PTR>(ctx->Rip); }
    InterlockedIncrement(&g_vehHits);
    // 清 Dr6（清掉本次 B0 状态，防止陈旧命中位干扰后续判断）并告知内核回写调试寄存器与控制寄存器组。
    ctx->Dr6 = 0;
    ctx->ContextFlags |= (kContextDbg | CONTEXT_CONTROL);
    if (InterlockedCompareExchange(&g_vehMode, 0, 0) == 1) {
        // 转发模式：直接跳原函数 trampoline，避开入口 E9 与 LabDetour；trampoline 地址非断点地址，无需 RF。
        ctx->Rip = static_cast<DWORD64>(g_lab.origTrampolineAddr);
        InterlockedIncrement(&g_vehForwards);
        return kContExec;
    }
    // 记录模式：保持 Rip 仍在目标入口（下一条就是 E9），置 RF 仅抑制这一条指令的 Dr0 断点，执行 E9 进入软件替身。
    ctx->EFlags |= static_cast<DWORD>(kEflagsRf);
    InterlockedIncrement(&g_vehRecords);
    return kContExec;
}
// makeDr7ExecDr0：纯函数生成第 0 路执行断点 Dr7 值；清 L0/G0/RW0/LEN0 后只置 L0=1，保证 RW0=00、LEN0=00。
DWORD64 makeDr7ExecDr0(DWORD64 oldDr7) { return (oldDr7 & ~kDr7Slot0Mask) | kDr7L0; }
// findThreadOwner：用 Toolhelp32 快照查 tid 的所属 PID；快照失败抛异常，找不到线程返回 0。
DWORD findThreadOwner(DWORD tid) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) throw CardError(2, "E_INTERNAL", "CreateToolhelp32Snapshot threads failed");
    THREADENTRY32 te{}; te.dwSize = sizeof(te); DWORD owner = 0;
    if (Thread32First(snap, &te)) {
        do { if (te.th32ThreadID == tid) { owner = te.th32OwnerProcessID; break; } } while (Thread32Next(snap, &te));
    }
    CloseHandle(snap);
    return owner;
}
// openThreadForContext：按清单最小掩码（可选加 THREAD_SUSPEND_RESUME）打开线程；失败按权限/校验映射抛错。
HANDLE openThreadForContext(DWORD tid, bool withSuspend) {
    DWORD access = THREAD_GET_CONTEXT | THREAD_SET_CONTEXT;
    if (withSuspend) access |= THREAD_SUSPEND_RESUME;
    HANDLE h = OpenThread(access, FALSE, tid);
    if (!h) throwContextError(GetLastError(), "OpenThread");
    return h;
}
// withSuspendedThread：在已持有或本次新取的挂起保护内执行 body；异常或 keepHeld=false 时精确恢复一次挂起。
// keepHeld=true 用于外部进程模式：安装断点后继续保持挂起返回，紧接着在同一挂起窗口内清零，线程从不带断点运行。
template <typename F>
void withSuspendedThread(TargetSlot& s, bool doSuspend, bool keepHeld, F body) {
    if (doSuspend && !s.suspendedByUs) {  // 仅当本方尚未持有挂起时才增加挂起计数，防重入多挂起
        DWORD prev = SuspendThread(s.hThread);
        if (prev == static_cast<DWORD>(-1)) throwContextError(GetLastError(), "SuspendThread");
        s.prevSuspend = prev; s.suspendedByUs = true;
    }
    try { body(); }  // 执行业务体；抛异常时先清已写断点、恢复挂起再向上抛给清理守卫
    catch (...) {
        // 安全不变量：绝不让线程带着本方写入的断点恢复运行（外部无 VEH 目标若带断点运行会触发未处理异常）。
        if (s.installed) {
            CONTEXT c{}; c.ContextFlags = kContextDbg;
            if (GetThreadContext(s.hThread, &c)) { c.Dr0 = 0; c.Dr7 = 0; c.ContextFlags = kContextDbg; SetThreadContext(s.hThread, &c); }
            s.installed = false;
        }
        if (s.suspendedByUs) { ResumeThread(s.hThread); s.suspendedByUs = false; }
        throw;
    }
    if (s.suspendedByUs && !keepHeld) { ResumeThread(s.hThread); s.suspendedByUs = false; }
}
```

条件：见卡头前提；`withSuspendedThread` 的 `s.hThread` 必须有效且（若 `doSuspend`）具备 `THREAD_SUSPEND_RESUME`；`classifyVehEvent` 与 `makeDr7ExecDr0` 为纯函数，可被 `--selftest` 直接离线调用。
检测/噪声：`findThreadOwner` 使用 Toolhelp 只读快照，无远程线程或写内存事件；`SuspendThread`/`ResumeThread`（内核 `NtSuspendThread`/`NtResumeThread`）在跨进程场景可被 EDR/ETW 观察到，同进程自挂起一般不进 Sysmon 8/10。

### 8. Dr0/Dr7 安装与清零：OpenThread → Get → Set → 回读与还原

本段严格实现清单的调试寄存器调用链与四类核心失败分支：句柄权限/`ERROR_NOACCESS(998)`、Dr 槽位被现有调试器或组件占用、`CONTEXT_DEBUG_REGISTERS` 未置位（含 `--drop-debug-flag` 故障注入）以及 `SetThreadContext` 后回读不符。`installDrOnSlot` 的 `keepHeld` 供外部受限模式在同一挂起窗口内紧接着清零。

```cpp
// 硬件断点Hook组合验证.cpp 第 8/12 段：Dr0/Dr7 安装与清零：OpenThread → Get → Set → 回读与还原
// installDrOnSlot：对 tid 安装 Dr0=addr、Dr7 L0=1 RW0=00；keepHeld=true 时成功后继续保持线程挂起，供外部模式立即清零。
// 失败分支：标志未置位、槽位被占、回读不符均抛 E_VERIFY(3)；权限/998 抛 E_PERM(4)；抛错前由 withSuspendedThread 恢复挂起。
void installDrOnSlot(DWORD tid, ULONG_PTR addr, bool keepHeld) {
    if (!tid || !addr) throw CardError(1, "E_ARG", "thread id or target address is zero");
    if (g_lab.slotCount >= 16) throw CardError(3, "E_VERIFY", "instrumented thread slot limit exceeded");
    if (findThreadOwner(tid) != (g_cfg.targetPid == 0 ? GetCurrentProcessId() : g_cfg.targetPid))
        throw CardError(1, "E_ARG", "thread_id does not belong to target_pid");
    TargetSlot& s = g_lab.slots[g_lab.slotCount++];  // 先登记到全局账本，之后任何异常守卫都能定位关闭句柄
    s.tid = tid; s.hThread = openThreadForContext(tid, g_cfg.suspendThreads);
    withSuspendedThread(s, g_cfg.suspendThreads, keepHeld, [&]() {  // 挂起保护内完成上下文读写（保持挂起至业务结束）
        CONTEXT ctx{}; ctx.ContextFlags = kContextDbg;  // 显式请求调试寄存器组
        if (!GetThreadContext(s.hThread, &ctx)) throwContextError(GetLastError(), "GetThreadContext");
        if (g_cfg.dropFlag) ctx.ContextFlags &= ~kContextDbg;  // 教学故障注入：模拟内核未返回调试寄存器标志
        if (!(ctx.ContextFlags & kContextDbg))
            throw CardError(3, "E_VERIFY", "CONTEXT_DEBUG_REGISTERS not set in GetThreadContext result");
        // 占用检查：任一 Dr0-Dr3 非零或任一使能位非零都说明存在现有调试器/工具断点，绝不覆盖。
        if (ctx.Dr0 || ctx.Dr1 || ctx.Dr2 || ctx.Dr3 || (static_cast<DWORD64>(ctx.Dr7) & kDr7EnableAll))
            throw CardError(3, "E_VERIFY", "debug registers occupied by debugger or another component");
        ctx.Dr0 = static_cast<DWORD64>(addr);
        ctx.Dr7 = makeDr7ExecDr0(static_cast<DWORD64>(ctx.Dr7));  // L0=1, G0=0, RW0=00, LEN0=00
        ctx.ContextFlags = kContextDbg;  // 只回写调试寄存器，避免触碰未完整读取的控制/整数寄存器
        if (!SetThreadContext(s.hThread, &ctx)) throwContextError(GetLastError(), "SetThreadContext");
        s.installed = true;  // 成功后立即登记，后续回读失败也能被清理守卫精确恢复
        CONTEXT chk{}; chk.ContextFlags = kContextDbg;
        if (!GetThreadContext(s.hThread, &chk)) throwContextError(GetLastError(), "GetThreadContext(readback)");
        if (static_cast<ULONG_PTR>(chk.Dr0) != addr || !(static_cast<DWORD64>(chk.Dr7) & kDr7L0) ||
            (static_cast<DWORD64>(chk.Dr7) & 0x000F0000ULL) != 0)
            throw CardError(3, "E_VERIFY", "Dr0/Dr7 readback mismatch after SetThreadContext");
    });
    emitLog(1, "INFO", "dr.applied", 0, "Dr0=target Dr7 L0=1 RW0=00 applied via SetThreadContext and read back",
            std::string(), 1);
}
// clearDrOnSlot：按收尾约定把指定槽位 Dr0=0、Dr7=0 写回并 SetThreadContext；未安装时仅保持挂起账目一致。
void clearDrOnSlot(TargetSlot& s) {
    if (!s.hThread) return;
    withSuspendedThread(s, g_cfg.suspendThreads || s.suspendedByUs, false, [&]() {
        if (s.installed) {
            CONTEXT ctx{};
            ctx.ContextFlags = kContextDbg;
            if (!GetThreadContext(s.hThread, &ctx)) throwContextError(GetLastError(), "GetThreadContext(cleanup)");
            ctx.ContextFlags = kContextDbg;
            ctx.Dr0 = 0; ctx.Dr7 = 0;  // 收尾清零：安装前已拒绝非零 Dr0 且 Dr7 无其它使能位，写回 Dr7=0 即回基线
            if (!SetThreadContext(s.hThread, &ctx)) throwContextError(GetLastError(), "SetThreadContext(clear Dr7=0)");
            s.installed = false;
        }
    });
}
```

条件：见卡头前提；`g_cfg.targetPid` 与 `tid` 归属须一致；外部目标调用方须保证 `keepHeld=true` 后紧接着调用 `clearDrOnSlot`（或 `cleanupAll`）并清零成功后才恢复线程运行。
检测/噪声：`OpenThread` 申请 `THREAD_GET_CONTEXT|THREAD_SET_CONTEXT`（默认另加 `0x2`）跨进程时可被内核句柄/ETW-TI 观测；`GetThreadContext`/`SetThreadContext` 对应底层 `NtGetContextThread`/`NtSetContextThread`；本段写入后线程在解除挂起前 `Dr0` 非零、`Dr7` `L0=1`（EDR 读取线程调试寄存器可发现），外部受限模式因不解除挂起而不触发异常。

### 9. 按序收尾函数与 RAII 回滚守卫

本段实现 `cleanupAll` 与 `CleanupGuard`：按 `Dr7=0 → SetThreadContext` → `VirtualProtect 还原` → `RemoveVectoredExceptionHandler` 的顺序执行，再释放近跳转块、唤醒并回收本进程自建线程、关闭所有句柄。每步独立 `try/catch`，单项失败记 `cleanup.warn` 并继续后续步骤，返回总成功标志供调用方决定是否报错；正常路径调用后把守卫 `dismissed` 置 true。

```cpp
// 硬件断点Hook组合验证.cpp 第 9/12 段：按序收尾函数与 RAII 回滚守卫
// cleanupAll：幂等按序回滚全部已触碰状态；reason 非空表示异常兜底触发并额外记 recovery.forced。返回是否全部步骤成功。
bool cleanupAll(const char* reason) noexcept {
    bool allOk = true; int hadDr = 0;
    // 第 1 步：先撤硬件断点（Dr7=0 → SetThreadContext），避免还原代码字节窗口内再次触发断点。
    for (int i = 0; i < g_lab.slotCount; ++i) {
        TargetSlot& s = g_lab.slots[i];
        if (s.installed) ++hadDr;
        try { clearDrOnSlot(s); }
        catch (const std::exception& e) {
            allOk = false;
            emitLog(2, "WARN", "cleanup.warn", 3, "clear Dr failed: " + std::string(e.what()).substr(0, 120));
        }
    }
    if (hadDr > 0 && allOk)
        emitLog(1, "INFO", "dr.restored", 0, "Dr7=0 and SetThreadContext restored on all instrumented threads",
                std::string(), hadDr);
    // 第 2 步：再用 VirtualProtect 还原软件 E9 覆盖的原字节与旧页保护。
    try { uninstallSoftwareHook(); }
    catch (const std::exception& e) {
        allOk = false;
        emitLog(2, "WARN", "cleanup.warn", 3, "software restore failed: " + std::string(e.what()).substr(0, 120));
    }
    // 第 3 步：移除向量异常处理器，确保后续无残留拦截器截获线程异常。
    if (g_lab.vehHandle) {
        if (RemoveVectoredExceptionHandler(g_lab.vehHandle)) {
            emitLog(1, "INFO", "veh.removed", 0, "RemoveVectoredExceptionHandler succeeded");
        } else { allOk = false; emitLog(2, "WARN", "cleanup.warn", 2, "RemoveVectoredExceptionHandler failed"); }
        g_lab.vehHandle = nullptr;
    }
    // 第 4 步：代码入口已还原且 VEH 已移除，安全释放 relay 与原函数 trampoline 所在的私有页。
    if (g_lab.codeBlock) { VirtualFree(g_lab.codeBlock, 0, MEM_RELEASE); g_lab.codeBlock = nullptr; }
    for (int i = 0; i < g_lab.slotCount; ++i) {  // 关闭全部 OpenThread 句柄（无论上面哪步成败都执行）
        if (g_lab.slots[i].hThread) { CloseHandle(g_lab.slots[i].hThread); g_lab.slots[i].hThread = nullptr; }
    }
    g_lab.slotCount = 0;
    // 第 5 步：通知进程内靶线程/旁观线程退出并关句柄；两线程均无无限循环工作体，收到事件即退出。
    if (g_lab.inProcThreads) {
        if (g_lab.stopEvent) SetEvent(g_lab.stopEvent);
        if (g_lab.startEvent) SetEvent(g_lab.startEvent);  // 唤醒可能正阻塞在 startEvent 上的空闲靶线程检查 stopEvent
        if (g_lab.hWorker) { WaitForSingleObject(g_lab.hWorker, 3000); CloseHandle(g_lab.hWorker); g_lab.hWorker = nullptr; }
        if (g_lab.hBystander) { WaitForSingleObject(g_lab.hBystander, 3000); CloseHandle(g_lab.hBystander); g_lab.hBystander = nullptr; }
        HANDLE evs[3] = {g_lab.startEvent, g_lab.doneEvent, g_lab.stopEvent};
        for (HANDLE ev : evs) if (ev) CloseHandle(ev);
        g_lab.startEvent = g_lab.doneEvent = g_lab.stopEvent = nullptr;
        g_lab.inProcThreads = false;
    }
    if (reason && *reason)
        emitLog(2, "WARN", "recovery.forced", allOk ? 0 : 3,
                std::string("guard rollback completed (allOk=") + (allOk ? "1" : "0") + "): " + reason);
    return allOk;
}
// CleanupGuard：RAII 守卫；析构时若未 dismiss 则以异常原因兜底执行 cleanupAll。
struct CleanupGuard {
    bool dismissed = false;
    ~CleanupGuard() { if (!dismissed) cleanupAll("unexpected exit before normal cleanup"); }
};
```

条件：见卡头前提；`cleanupAll` 不抛异常（内部捕获 `std::exception`，普通日志/句柄 API 不抛 C++ 异常），可在栈展开阶段安全调用；只有 `g_lab.inProcThreads` 为真才触碰进程内事件与线程句柄。
检测/噪声：清理阶段会产生第二组 `NtSetContextThread`（Dr7 清零）与 `VirtualProtect`（`.text` RWX→原 RX 并写回原字节）事件，以及私有页释放和事件/线程对象关闭；还原后 Dr 与代码字节回到基线，节级内存比对差异消失，但若在清理前未完成快照扫描则事后不可见 `E9` 层痕迹（Dr 写入与页保护历史仍可从 ETW-TI/日志回溯）。

### 10. 外部自备靶进程的受限 Dr 上下文核对

当 `<TARGET_PID>` 是外部自备测试进程时执行本段。它复核 `--lab-owned`、非系统关键/黑名单映像、非 WOW64、TID 归属与远端 `kernel32.dll` 导出 RVA，然后在**全程挂起**窗口内完成 Dr0/Dr7 写入、回读与 `Dr7=0` 清零。本段不调用 `VirtualProtect` 改外部代码页、不注册跨进程 VEH、不注入任何代码，目标线程从不带武装断点运行。

```cpp
// 硬件断点Hook组合验证.cpp 第 10/12 段：外部自备靶进程的受限 Dr 上下文核对
// equalsIgnoreCaseW：按小写逐字符比较两个宽字符串；输入宽度相等且字符小写相同返回 true。
bool equalsIgnoreCaseW(const std::wstring& a, const wchar_t* b) {
    size_t n = wcslen(b);
    if (a.size() != n) return false;
    for (size_t i = 0; i < n; ++i) if (std::towlower(a[i]) != std::towlower(b[i])) return false;
    return true;
}
// isSystemImageName：核对映像基名是否属于常见系统/核心进程黑名单；命中即拒绝挂载外部上下文写入。
bool isSystemImageName(const std::wstring& base) {
    const wchar_t* names[] = {L"system", L"registry", L"memory compression", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"winlogon.exe", L"services.exe", L"lsass.exe", L"svchost.exe",
        L"dwm.exe", L"fontdrvhost.exe", L"sihost.exe"};
    for (const wchar_t* n : names) if (equalsIgnoreCaseW(base, n)) return true;
    return false;
}
// resolveRemoteKernel32Rva：用模块快照取目标进程 kernel32.dll 基址，并用本地同模块导出 RVA 换算远端地址。
// 仅接受 RVA 落在本地 kernel32 SizeOfImage 内的非转发导出地址；失败抛 E_VERIFY/E_INTERNAL/E_PERM。
ULONG_PTR resolveRemoteKernel32Rva(DWORD pid, const char* exportName) {
    HMODULE lk = GetModuleHandleW(L"kernel32.dll");
    FARPROC lp = lk ? GetProcAddress(lk, exportName) : nullptr;
    if (!lk || !lp) throw CardError(2, "E_INTERNAL", "local kernel32 export lookup failed");
    ULONG_PTR localBase = reinterpret_cast<ULONG_PTR>(lk), localFn = reinterpret_cast<ULONG_PTR>(lp);
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(localBase);
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(localBase + dos->e_lfanew);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || nt->Signature != IMAGE_NT_SIGNATURE ||
        localFn < localBase || (localFn - localBase) >= nt->OptionalHeader.SizeOfImage)
        throw CardError(3, "E_VERIFY", "kernel32 export is forwarded outside image; refuse RVA mapping");
    SIZE_T rva = localFn - localBase;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) throwContextError(GetLastError(), "CreateToolhelp32Snapshot modules");
    MODULEENTRY32W me{}; me.dwSize = sizeof(me); ULONG_PTR remoteBase = 0;
    if (Module32FirstW(snap, &me)) {
        do {
            if (equalsIgnoreCaseW(me.modBaseName, L"kernel32.dll")) { remoteBase = reinterpret_cast<ULONG_PTR>(me.modBaseAddr); break; }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    if (!remoteBase) throw CardError(3, "E_VERIFY", "kernel32.dll not found in target process module snapshot");
    return remoteBase + rva;
}
// runExternalContextCheck：对外部自备靶进程做单线程 Dr 上下文受限核对；全程挂起，收尾在同一窗口清零后才放行线程。
int runExternalContextCheck() {
    if (!g_cfg.labOwned) throw CardError(1, "E_ARG", "external target_pid requires explicit --lab-owned");
    if (g_cfg.targetPid <= 4) throw CardError(1, "E_ARG", "system PID 0/4 or <5 forbidden as target_pid");
    if (!g_cfg.threadId) throw CardError(1, "E_ARG", "external mode requires explicit non-zero <THREAD_ID>");
    if (g_cfg.targetApi != "GetTickCount") throw CardError(1, "E_ARG", "external mode requires target_api=GetTickCount");
    if (g_cfg.mismatch) throw CardError(1, "E_ARG", "--mismatch-thread is only for in-process mode");
    g_cfg.suspendThreads = true;  // 外部目标强制挂起后读写上下文，不能退回未挂起模式
    HANDLE hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, g_cfg.targetPid);
    if (!hProc) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == kErrNoAccess) throw CardError(4, "E_PERM", "OpenProcess denied: " + winErrText(e));
        throw CardError(1, "E_NOT_FOUND", "target process not found: " + winErrText(e));
    }
    CleanupGuard guard;  // 若进入 installDrOnSlot 后抛错，守卫兜底清零并关句柄
    try {
        BOOL wow = FALSE;
        if (!IsWow64Process(hProc, &wow)) throw CardError(2, "E_INTERNAL", "IsWow64Process failed");
        if (wow) throw CardError(3, "E_VERIFY", "WOW64 target rejected; native x64 CONTEXT layout required");
        PfnIsCritical isCrit = reinterpret_cast<PfnIsCritical>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "IsProcessCritical"));
        BOOL critical = FALSE;
        if (isCrit && isCrit(hProc, &critical) && critical) throw CardError(3, "E_VERIFY", "IsProcessCritical target rejected");
        wchar_t path[MAX_PATH] = {}; DWORD plen = MAX_PATH;
        if (QueryFullProcessImageNameW(hProc, 0, path, &plen)) {
            std::wstring full(path, plen); size_t slash = full.find_last_of(L"\\/");
            std::wstring base = slash == std::wstring::npos ? full : full.substr(slash + 1);
            if (isSystemImageName(base)) throw CardError(3, "E_VERIFY", "system image name blacklist rejected");
        } else throw CardError(2, "E_INTERNAL", "QueryFullProcessImageNameW failed");
        CloseHandle(hProc); hProc = nullptr;  // 进程级检查完成即关闭查询句柄，减少跨进程句柄驻留
        if (findThreadOwner(g_cfg.threadId) != g_cfg.targetPid)
            throw CardError(1, "E_ARG", "thread_id does not belong to target_pid");
        ULONG_PTR remoteFn = resolveRemoteKernel32Rva(g_cfg.targetPid, "GetTickCount");
        g_vehTargetAddr = remoteFn;  // 仅供内部一致性记录；外部模式未注册 VEH，断点在清零前从不触发
        g_expectedTids[0] = static_cast<LONG>(g_cfg.threadId);
        installDrOnSlot(g_cfg.threadId, remoteFn, true);  // keepHeld=true：安装与回读后继续保持挂起
        emitLog(1, "INFO", "dr.verified", 0, "external thread Dr0/Dr7 written and read back while still suspended");
        if (!cleanupAll("")) throw CardError(3, "E_VERIFY", "external Dr7=0 restore reported failure");
        guard.dismissed = true;
        emitLog(1, "INFO", "external.context.verified", 0,
                "external self-owned process context check passed (no VirtualProtect write, no cross-process VEH)");
        return 0;
    } catch (...) {
        if (hProc) CloseHandle(hProc);
        throw;
    }
}
```

条件：见卡头前提；外部目标必须是操作者在隔离虚拟机内亲手启动的自备测试程序（如持续运行的自建测试 EXE 的线程），并已用 `Get-Process` 核对路径，绝不能指向第三方安全产品或系统服务；`GetTickCount` 的 RVA 映射要求导出未转发到 KernelBase。
检测/噪声：产生 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)`（Sysmon 10 是否记录取决于 GrantedAccess 过滤配置，`0x1000` 常低于默认告警配置）、Toolhelp 模块/线程快照、`OpenThread` 与成对挂起/恢复及 `NtSetContextThread`/`NtGetContextThread`；**不写字节、不改目标页保护、不触发 `0x80000004`**，因此目标内存比对无差异、也无 VEH 链表新增。

### 11. 进程内组合验证：靶线程/旁观线程、阶段断言与双路径核对

本段创建本进程内的专用靶线程与旁观线程，依次执行基线、软件 `E9` 单层、Dr0 硬件层叠加后的 `forward` 与 `record` 两阶段并做增量断言；失配场景（`--mismatch-thread` 或 `<THREAD_ID>` 指向非调用线程）断言 VEH 零命中而软件替身照常命中。任何中途异常由本作用域 `CleanupGuard` 按第 9 段顺序回滚。

```cpp
// 硬件断点Hook组合验证.cpp 第 11/12 段：进程内组合验证：靶线程/旁观线程、阶段断言与双路径核对
// TargetWorker：本进程专用靶线程；阻塞等待 startEvent，收到信号后调用 targetAddr 共 workCount 次并置 doneEvent。
// 非异常返回 0 退出（收到 stopEvent）；不处理其它线程调用，保证调用来源可预测。
DWORD WINAPI TargetWorker(LPVOID) {
    for (;;) {
        if (WaitForSingleObject(g_lab.startEvent, INFINITE) != WAIT_OBJECT_0) break;
        if (WaitForSingleObject(g_lab.stopEvent, 0) == WAIT_OBJECT_0) break;  // 清理阶段收到停止通知即退出
        int n = static_cast<int>(InterlockedCompareExchange(&g_workCount, 0, 0));
        TargetApiFn fn = reinterpret_cast<TargetApiFn>(g_lab.targetAddr);  // 每批读取当前已解析的目标地址
        DWORD last = 0;
        for (int i = 0; i < n; ++i) last = fn(7u);  // 固定参数 7，返回值由 expectedLabValue 独立复算核对
        InterlockedExchange(&g_lastResult, static_cast<LONG>(last));
        InterlockedExchange(&g_callsDone, n);
        SetEvent(g_lab.doneEvent);
    }
    return 0;
}
// BystanderWorker：旁观线程；只阻塞等待 stopEvent，从不调用目标 API，用于证明硬件断点的每线程绑定特性。
DWORD WINAPI BystanderWorker(LPVOID) { WaitForSingleObject(g_lab.stopEvent, INFINITE); return 0; }
// runWorkerBatch：放行靶线程执行一批指定次数调用并等待完成（超时 5 秒抛 E_TIMEOUT），随后核对返回结果。
void runWorkerBatch(uint32_t calls) {
    InterlockedExchange(&g_callsDone, 0);
    InterlockedExchange(&g_workCount, static_cast<LONG>(calls));
    if (!SetEvent(g_lab.startEvent)) throw CardError(2, "E_INTERNAL", "SetEvent(startEvent) failed");
    if (WaitForSingleObject(g_lab.doneEvent, 5000) != WAIT_OBJECT_0)
        throw CardError(2, "E_TIMEOUT", "target worker batch timed out");
    if (static_cast<uint32_t>(InterlockedCompareExchange(&g_callsDone, 0, 0)) != calls)
        throw CardError(3, "E_VERIFY", "worker completed call count mismatch");
    checkBatchResult();
}
// assertDelta：断言当前计数与阶段前快照之差等于预期值；不符抛 E_VERIFY(3)。
void assertDelta(volatile LONG& counter, LONG before, LONG expected, const char* what) {
    LONG now = InterlockedCompareExchange(&counter, 0, 0);
    if (now - before != expected) throw CardError(3, "E_VERIFY", std::string("phase delta mismatch: ") + what);
}
// runInProcessFlow：在本进程内完整执行 Dr0 硬件断点与 E9 软件 Hook 的组合验证；失败经 CleanupGuard 自动回滚。
int runInProcessFlow() {
    if (IsDebuggerPresent()) throw CardError(3, "E_VERIFY", "debugger attached (IsDebuggerPresent); detach it first");
    g_lab.targetAddr = resolveLocalTargetAddr(g_cfg.targetApi);
    g_vehTargetAddr = g_lab.targetAddr;  // VEH 过滤器与调试寄存器共用的目标入口线性地址
    // 先建三个同步事件：start/done 为自动重置非信号态，stop 为手动重置非信号态。
    g_lab.startEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    g_lab.doneEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    g_lab.stopEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!g_lab.startEvent || !g_lab.doneEvent || !g_lab.stopEvent) throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    g_lab.inProcThreads = true;
    CleanupGuard guard;  // 事件建好后立即挂上守卫，其后任何失败都会完整回滚
    g_lab.hBystander = CreateThread(nullptr, 0, BystanderWorker, nullptr, 0, &g_lab.bystanderTid);
    g_lab.hWorker = CreateThread(nullptr, 0, TargetWorker, nullptr, 0, &g_lab.workerTid);
    if (!g_lab.hBystander || !g_lab.hWorker) throw CardError(2, "E_INTERNAL", "CreateThread failed");
    // 阶段 0：未挂钩基线调用，确认原函数结果正常且尚无 VEH 命中。
    runWorkerBatch(g_cfg.calls);
    // 注册进程级首序 VEH，再构建 trampoline 并写入软件 E9 Hook。
    g_lab.vehHandle = AddVectoredExceptionHandler(1, VectoredHandler);
    if (!g_lab.vehHandle) throw CardError(2, "E_INTERNAL", "AddVectoredExceptionHandler failed");
    emitLog(1, "INFO", "veh.added", 0, "AddVectoredExceptionHandler(1) registered");
    computePatchSpan(g_lab.targetAddr);
    buildTrampolines();
    installSoftwareHook();
    // 阶段 1（仅软件层）：E9 已生效而 Dr0 未装，预期软件替身命中 N 次、VEH 硬件命中 0 次。
    LONG sw0 = InterlockedCompareExchange(&g_swDetours, 0, 0), veh0 = InterlockedCompareExchange(&g_vehHits, 0, 0);
    runWorkerBatch(g_cfg.calls);
    assertDelta(g_swDetours, sw0, static_cast<LONG>(g_cfg.calls), "sw-only detour count");
    assertDelta(g_vehHits, veh0, 0, "sw-only veh count");
    emitLog(1, "INFO", "combo.sw_only.ok", 0, "software-only phase passed: E9 detour active, Dr0 not yet installed");
    // 选择写入 Dr 的线程：默认靶线程；--mismatch-thread 默认选旁观线程，显式 <THREAD_ID> 优先。
    DWORD tidToArm = g_cfg.threadId ? g_cfg.threadId : (g_cfg.mismatch ? g_lab.bystanderTid : g_lab.workerTid);
    g_expectedTids[0] = static_cast<LONG>(tidToArm);  // VEH 只接管安装在受测 TID 上的断点异常
    installDrOnSlot(tidToArm, g_lab.targetAddr, false);
    if (tidToArm != g_lab.workerTid) {
        // 失配场景：断点装在旁观线程（从不调 API），靶线程调 API 只触发共享代码页上的 E9，VEH 应零命中。
        sw0 = InterlockedCompareExchange(&g_swDetours, 0, 0); veh0 = InterlockedCompareExchange(&g_vehHits, 0, 0);
        runWorkerBatch(g_cfg.calls);
        assertDelta(g_vehHits, veh0, 0, "mismatch expected zero VEH hits");
        assertDelta(g_swDetours, sw0, static_cast<LONG>(g_cfg.calls), "mismatch software layer still shared");
        emitLog(1, "INFO", "thread.mismatch.confirmed", 0,
                "per-thread breakpoint mismatch confirmed: Dr set on non-calling thread, VEH 0 hit while E9 hook hit N");
    } else {
        // 阶段 2（转发模式）：VEH 命中后清 Dr6 并把 Rip 改到原函数跳板，跳过 E9 软件替身。
        InterlockedExchange(&g_vehMode, 1);
        veh0 = InterlockedCompareExchange(&g_vehHits, 0, 0);
        LONG fwd0 = InterlockedCompareExchange(&g_vehForwards, 0, 0); sw0 = InterlockedCompareExchange(&g_swDetours, 0, 0);
        runWorkerBatch(g_cfg.calls);
        assertDelta(g_vehHits, veh0, static_cast<LONG>(g_cfg.calls), "forward veh hits");
        assertDelta(g_vehForwards, fwd0, static_cast<LONG>(g_cfg.calls), "forward trampolines");
        assertDelta(g_swDetours, sw0, 0, "forward should bypass E9 detour");
        emitLog(1, "INFO", "combo.forward.ok", 0, "forward phase passed: VEH forwarded hits to original trampoline, E9 detour skipped");
        // 阶段 3（记录模式）：VEH 记录并清 Dr6、置 RF 留在入口继续执行 E9，因此两层计数同步增加。
        InterlockedExchange(&g_vehMode, 0);
        veh0 = InterlockedCompareExchange(&g_vehHits, 0, 0);
        LONG rec0 = InterlockedCompareExchange(&g_vehRecords, 0, 0); sw0 = InterlockedCompareExchange(&g_swDetours, 0, 0);
        runWorkerBatch(g_cfg.calls);
        assertDelta(g_vehHits, veh0, static_cast<LONG>(g_cfg.calls), "record veh hits");
        assertDelta(g_vehRecords, rec0, static_cast<LONG>(g_cfg.calls), "record-only branch count");
        assertDelta(g_swDetours, sw0, static_cast<LONG>(g_cfg.calls), "record phase chained E9 detour count");
        emitLog(1, "INFO", "combo.record.ok", 0, "record phase passed: VEH cleared Dr6 and resumed with RF into E9 detour");
    }
    if (!cleanupAll("")) throw CardError(3, "E_VERIFY", "normal cleanup incomplete");
    guard.dismissed = true;
    emitLog(1, "INFO", "hook.combo.ok", 0, "Dr0 hardware hook and E9 trampoline combination verified and rolled back");
    return 0;
}
```

条件：见卡头前提；当前进程未附加调试器且目标入口序言通过 `computePatchSpan` 校验；显式给出的 `<THREAD_ID>` 若非本进程线程会被 `installDrOnSlot` 的归属校验拒绝（退出 1 `E_ARG`）。
检测/噪声：本进程内产生完整遥测链：`AddVectoredExceptionHandler` 注册 VEH → `VirtualAlloc`/`VirtualProtect` 分配 RX 私有跳板并瞬时把目标代码页改为 RWX 写入 `E9` 后恢复 → `OpenThread`（同进程伪/真实线程句柄访问，不产生跨进程 Sysmon 10）→ `Get/SetThreadContext` 写 `Dr0/Dr7` → 靶线程调用时多次触发 `EXCEPTION_SINGLE_STEP(0x80000004)` 异常分发 → 按序清零 `Dr7`、还原字节保护、移除 VEH、释放私有页。

### 12. `--selftest` 离线自检与 `run`/`main` 入口

本段实现纯离线自检（只测常量计算、指令长度解析、VEH 分类、错误码映射与 rel32 范围，不触碰任何 Win32 上下文/内存保护 API）以及顶层分发与统一异常捕获。`main` 位于匿名命名空间外，把 `CardError` 的 `code`/`shortCode` 映射为 D02 退出码与 `fatal` 日志，其余未预期异常兜底为退出码 2（`E_INTERNAL`）。

```cpp
// 硬件断点Hook组合验证.cpp 第 12/12 段：--selftest 离线自检与 run/main 入口
// runSelftest：纯离线只读断言；任何断言失败抛 CardError(3,"E_VERIFY")，成功打印 stdout 摘要并记 selftest.ok，返回 0。
int runSelftest() {
    emitLog(1, "INFO", "selftest.begin", 0, "offline selftest started; no VEH/thread-context/VirtualProtect calls");
    // 1) Dr7 掩码：L0=1、RW0=00、LEN0=00、G0=0，且不影响第 1 路以外的非相关高位示例位。
    if (makeDr7ExecDr0(0) != 0x1ULL) throw CardError(3, "E_VERIFY", "selftest dr7 from zero failed");
    if (makeDr7ExecDr0(0x000F0002ULL) != 0x1ULL) throw CardError(3, "E_VERIFY", "selftest dr7 slot0 clear failed");
    if (makeDr7ExecDr0(0x100ULL) != 0x101ULL) throw CardError(3, "E_VERIFY", "selftest dr7 preserve bits failed");
    // 2) 序言指令长度：sub rsp,0x28（4 字节）+ mov [rsp+0x30],rbx（5 字节）跨度为 9；endbr64+sub rsp 跨度为 8。
    BYTE proA[32] = {0x48,0x83,0xEC,0x28, 0x48,0x89,0x5C,0x24,0x30};
    if (decodeInsnLen(proA) != 4 || decodeInsnLen(proA + 4) != 5 || patchSpanFromBytes(proA) != 9)
        throw CardError(3, "E_VERIFY", "selftest prologue span case A failed");
    BYTE proB[32] = {0xF3,0x0F,0x1E,0xFA, 0x48,0x83,0xEC,0x20};
    if (decodeInsnLen(proB) != 4 || patchSpanFromBytes(proB) != 8)
        throw CardError(3, "E_VERIFY", "selftest endbr64 span case B failed");
    // 3) 拒绝项：RIP 相对 mov（48 8B 05 disp32）与入口已是 E9 的字节序列都必须返回 0。
    BYTE proRip[32] = {0x48,0x8B,0x05,0x00,0x00,0x00,0x00};
    BYTE proE9[32] = {0xE9,0x00,0x00,0x00,0x00};
    if (decodeInsnLen(proRip) != 0 || patchSpanFromBytes(proRip) != 0 || patchSpanFromBytes(proE9) != 0)
        throw CardError(3, "E_VERIFY", "selftest refusal cases failed");
    // 4) VEH 分类表：临时设置内存态目标地址与受测 TID（不写调试寄存器、不装 VEH），测完立即清回。
    g_vehTargetAddr = 0x140001000ULL; g_expectedTids[0] = 4321;
    int c1 = classifyVehEvent(kStatusSingleStep, 1, 0x140001000ULL, 4321);
    int c2 = classifyVehEvent(kStatusSingleStep, 1, 0x140001000ULL, 9999);
    int c3 = classifyVehEvent(kStatusSingleStep, static_cast<DWORD64>(kDr6Bs), 0x140001000ULL, 4321);
    int c4 = classifyVehEvent(0xC0000005UL, 1, 0x140001000ULL, 4321);
    g_vehTargetAddr = 0; g_expectedTids[0] = 0;
    if (c1 != 1 || c2 != 2 || c3 != 0 || c4 != 0) throw CardError(3, "E_VERIFY", "selftest VEH classify table failed");
    // 5) 错误码映射与 rel32 边界：998/5 → 4(E_PERM)，87 → 3(E_VERIFY)；+2GB 整边界超出 int32 正半轴应拒绝。
    const char* sc = nullptr;
    if (contextWin32ToExit(998, &sc) != 4 || std::string(sc) != "E_PERM") throw CardError(3, "E_VERIFY", "selftest 998 map failed");
    if (contextWin32ToExit(5, &sc) != 4 || contextWin32ToExit(87, &sc) != 3)
        throw CardError(3, "E_VERIFY", "selftest 5/87 map failed");
    if (!fitsRel32(0x100000000ULL, 0x100100000ULL) || fitsRel32(0x100000000ULL, 0x180000000ULL))
        throw CardError(3, "E_VERIFY", "selftest rel32 range failed");
    std::printf("selftest ok: dr7_cases=3 patch_span_cases=2 refusal_cases=2 classify_cases=4 err_cases=3 rel32_cases=2 no_side_effects=1\n");
    emitLog(1, "INFO", "selftest.ok", 0, "offline selftest passed; no VEH, OpenThread or VirtualProtect invoked");
    return 0;
}
// run：解析命令行与四层配置后按自检/进程内/外部受限三种模式分发；返回值均为 D02 退出码。
int run(int argc, char** argv) {
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required (_WIN64 not defined)");
#endif
    CliInput o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; }  // 帮助路径不读配置文件、不改任何状态
    g_cfg = loadAndMergeConfig(o);
    if (g_cfg.selftest) return runSelftest();
    if (g_cfg.targetPid == 0 || g_cfg.targetPid == GetCurrentProcessId()) return runInProcessFlow();
    return runExternalContextCheck();
}
}  // namespace：关闭内部链接命名空间，以下 main 具有 C++ 程序入口外部链接

// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一写 fatal JSON Lines 并返回 0–4 退出码。
int main(int argc, char** argv) {
    try { return run(argc, argv); }  // 正常或受控失败均从 run 返回
    catch (const CardError& e) {
        // 受控错误透传退出码与「短码: 原因」；err 仅含 Win32 十进制码或固定描述，不含敏感数据。
        emitLog(3, "ERROR", "fatal", e.code, "aborted", std::string(e.shortCode) + ": " + e.detail);
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常兜底为退出码 2（E_INTERNAL），不中断进程前把异常摘要写入 err。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", std::string("E_INTERNAL: ") + e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`main` 捕获 C++ 异常前，各业务函数栈上的 `CleanupGuard` 已完成析构回滚；`runSelftest` 中临时改写的 `g_vehTargetAddr`/`g_expectedTids[0]` 在函数返回前已复位，且自检路径不创建任何 Windows 内核对象或句柄。
检测/噪声：`--selftest` 不打开进程/线程句柄、不改内存保护、不注册 VEH、不产生 `EXCEPTION_SINGLE_STEP`；只写 stdout 一行摘要与 `stderr` 自产 JSON Lines。正式模式失败时最后一条日志为 `fatal`（`rc` 与进程退出码一致，取 1/2/3/4），其前若进入过回滚可见 `recovery.forced` 或 `cleanup.warn`。

## 预期行为与失败分支

以下为本卡静态设计与代码逻辑的预期行为（**文档核对**，未在靶场编译运行实测；`N` 为 `--calls` 参数，默认 3）：

| 场景 | 预期程序行为与计数关系 | 退出码 | 短码/关键日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读取配置文件、不触碰任何句柄/VEH/内存保护 | 0 | `E_OK`（无日志） |
| `--selftest` | 离线核对 Dr7 掩码、序言跨度（9 与 8 字节）、RIP 相对与 `E9` 拒绝、4 类 VEH 分类、998/5/87 错误映射与 rel32 边界；stdout 输出 `selftest ok: ...`，无任何上下文或页保护调用 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 进程内默认组合验证（`<TARGET_PID>=0` 或等于当前 PID，`<THREAD_ID>=0`，未加失配开关） | 基线 → 注册 VEH → 装 `E9` → 仅软件层阶段（`swDelta=N, vehDelta=0`）→ 装 Dr0/Dr7 并回读 → `forward` 阶段（`vehDelta=N, fwdDelta=N, swDelta=0`，返回值与未挂钩期望一致）→ `record` 阶段（`vehDelta=N, recDelta=N, swDelta=N`）→ 按序清理全部成功 | 0 | `E_OK`（`sw.installed`/`dr.applied`/`combo.sw_only.ok`/`combo.forward.ok`/`combo.record.ok`/`dr.restored`/`hook.combo.ok`） |
| 逐线程失配（`--mismatch-thread` 或 `<THREAD_ID>` 指向非靶线程的本进程线程） | Dr0/Dr7 装在非调用线程（默认旁观线程）上，靶线程调用同一 `<TARGET_API>`：硬件断点在该线程上下文里不存在，VEH 命中 `0`；软件 `E9` 修改的是全进程共享代码页，软件替身仍命中 `N`；断言成立后正常清理 | 0 | `E_OK`（`thread.mismatch.confirmed`） |
| `SetThreadContext` 返回 `ERROR_NOACCESS(998)`（或 `ERROR_ACCESS_DENIED(5)`） | `SetThreadContext` 返回 0 → `GetLastError()=998`；`throwContextError` 生成含 `ERROR_NOACCESS(998)` 字样的原因并抛 `E_PERM`；`withSuspendedThread` 捕获后确认清断点并 `ResumeThread` 恢复挂起，`CleanupGuard` 继续按序还原其它层 | 4 | `E_PERM`（`fatal`，`err` 含 `SetThreadContext returned ERROR_NOACCESS(998)`） |
| 调试寄存器被现有调试器或其它组件占用（`Dr0..Dr3` 任一非零或 `Dr7 & 0xFF != 0`） | 在写 `Dr0` 之前检测到占用，拒绝覆盖他人槽位，恢复线程挂起计数并清理已装软件层/VEH；若外部调试器已附加，`IsDebuggerPresent()` 在更早阶段即拒绝 | 3 | `E_VERIFY`（`fatal`；退出前完成 `sw.restored`/`veh.removed`） |
| `CONTEXT_DEBUG_REGISTERS` 未设置（含 `--drop-debug-flag` 注入演示） | `GetThreadContext` 返回成功但 `ContextFlags` 不含 `0x00100010`，在写 `SetThreadContext` 前抛 `E_VERIFY`；线程恢复挂起，软件层与 VEH 回滚干净 | 3 | `E_VERIFY`（`CONTEXT_DEBUG_REGISTERS not set...`） |
| 异常落在非预期线程 | 代码层面：`classifyVehEvent` 对 TID 不在 `g_expectedTids` 内的 `B0` 单步异常返回 2，`VectoredHandler` 只累加 `g_unexpectedHits` 并返回 `EXCEPTION_CONTINUE_SEARCH` 不替他人清 `Dr6`。靶场层面：本卡正常脚本不让非受测线程执行目标地址，故不会真实触发未处理崩溃；该分类分支由 `--selftest` 离线断言覆盖（若人为在调试器 TF 活跃环境制造非预期异常且无处理者，进程可能未处理异常退出） | 运行期若真发生未接管单步可能非 0 异常终止；离线分类断言通过为 0 | 运行期 `g_unexpectedHits` 计数（无自产日志，因 VEH 不记日志）；自检失败为 `E_VERIFY` |
| `OpenThread`/`GetThreadContext` 权限不足（`5`/`998`）或目标句柄访问掩码被拒 | 打开线程或读上下文失败即抛错；尚未写入的层由守卫幂等跳过或回收，不残留半装状态 | 4 | `E_PERM`（`fatal`） |
| `OpenThread` 参数非法（如 TID 已退出返回 `87`）、TID 与 PID 不属同一进程 | 归属核对失败或句柄无效在写上下文前终止；已装软件层由守卫还原 | 1 或 3 | `E_ARG`（归属不符）/ `E_VERIFY`（`OpenThread` 错误） |
| 外部 `<TARGET_PID>` 缺 `--lab-owned`、`<THREAD_ID>=0`、`<TARGET_API>` 非 `GetTickCount`、PID ≤4 | 在 `OpenProcess` 之前拒绝参数组合，不打开外部进程 | 1 | `E_ARG`（`fatal`） |
| 外部目标不存在、无权限打开、WOW64、`IsProcessCritical`、系统进程映像名黑名单命中 | 目标不存在抛 `E_NOT_FOUND`；`OpenProcess` 被拒抛 `E_PERM`；架构/关键进程/黑名单检查在打开线程前拒绝，不触碰目标线程 | 1 / 4 / 3 | `E_NOT_FOUND` / `E_PERM` / `E_VERIFY` |
| 外部受限核对正常路径 | 全程挂起目标线程：写入 `Dr0/Dr7` 并回读（`dr.verified`）后**在保持挂起状态**下 `Dr7=0` + `SetThreadContext`，随后才 `ResumeThread` 恢复旧挂起计数；无 `VirtualProtect` 目标页写入、无 VEH 注册、目标从不执行断点指令 | 0 | `E_OK`（`dr.applied`/`dr.verified`/`dr.restored`/`external.context.verified`） |
| 入口首字节已是 `E9`、含 RIP 相对序言、序言白名单外 opcode，或近跳板分配超出 ±2 GB | `computePatchSpan` 或 `allocateNearTarget` 在写目标代码字节前失败；若已注册 VEH 由守卫移除，不改代码页 | 3 | `E_VERIFY`（`fatal`） |
| `VirtualProtect` 改目标页保护返回 `5`/`998`（如 ACG/防护策略拦截） | 目标字节未改或进入 RWX 后立即恢复原保护；守卫执行 `uninstallSoftwareHook` 并移除 VEH | 4 | `E_PERM`（`fatal`） |
| 靶线程批次 5 秒未置 `doneEvent`、阶段命中增量断言不符、返回值与独立复算不符 | 立即触发守卫回滚；若靶线程卡死导致清理等待超 3 秒，进程仍以对应错误码退出（同进程退出回收全部线程与内存），外部模式按上一节异常清断点逻辑处理 | 2 / 3 | `E_TIMEOUT`（`2`）或 `E_VERIFY`（`3`）（`recovery.forced` + `fatal`） |
| 配置与 CLI 错误（未知参数、显式 `--config` 不存在、JSON 语法/重复键/BOM/非 UTF-8/超 1 MiB、字段类型不符、枚举非法） | 在触碰任何 VEH/线程/内存 API 之前退出；仅按规则输出 `fatal` 与可选配置 WARN | 1 / 3 / 4 | `E_ARG`（1，含显式配置缺失）/ `E_JSON` 或 `E_VERIFY`（3）/ `E_PERM`（4，配置读取被拒） |

## 对应检测观测

观测点依据库内 [用户态钩子与解除：检测映射](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1–6 节、[机制与源码拆解](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 2、3.4–3.6、5.1–5.5 节、[进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5 节与 [Windows审计与Sysmon：检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md) 整理，并参照同库工具卡 [用户态钩子扫描器](hook/用户态钩子扫描器.md)。本卡只做文档核对，未在靶场采集实机事件；ETW-TI 事件 ID、字段名与是否携带用户栈随 Windows build 与消费权限变化，落地前以目标版本事件清单核对。本卡机制专属 Sigma 规则名与阈值**写卡时回填**，不编造未入库规则名。

- **`EXCEPTION_SINGLE_STEP(0x80000004)` 异常分发**：
  - Sysmon 没有「单步异常」通用事件 ID；不能凭 Sysmon 无告警判无行为。`record` 模式每调用一次目标函数产生一次硬件断点异常（`Dr6.B0=1`，无 TF 额外异常）；`forward` 模式同样每次调用一次异常但随后跳过软件层。与 [硬件断点Hook与VEH转发](hook/硬件断点Hook与VEH转发.md) 的 `clear-ln`（临时清 `Ln` + `TF`，每次多一次 `Dr6.BS=1` 异常）相比，本卡用 `RF` 与改 `Rip` 到跳板，不产生第二次单步异常。
  - 可观测渠道：① **调试端口优先权**——若进程正被外部调试器附加，调试器在 first-chance 先于 VEH 收到异常并可能吞掉或修改断点上下文（本卡用 `IsDebuggerPresent()` 拒绝该场景正是为了保证 VEH 教学路径可见）；② **异常分发路径采样/EDR 遥测**——ntdll 的异常分发（`KiUserExceptionDispatcher` → `RtlCallVectoredExceptionHandlers`）频繁进入、线程在用户态异常路径的调用栈帧与耗时尖峰（`RDTSC`/`QueryPerformanceCounter` 差值粗筛误报较高，主要来自调试器、虚拟化与性能分析器）；③ **未处理后果**——若非预期线程或清理后残留的 Dr0 触发异常而 VEH 已移除，`EXCEPTION_CONTINUE_SEARCH` 会走向未处理异常终止，Windows Error Reporting 产生 Application Error 事件 1000（异常代码字段为 `0x80000004`）与 WER 1001 报告（可在事件查看器 Application 日志核对，字段名以本机模板为准）。
- **`GetThreadContext`/`SetThreadContext` 与 `OpenThread` 遥测**：
  - 底层系统调用分别为 `NtGetContextThread`/`NtSetContextThread`。库内机制拆解第 5.5 节指出 `NtSetContextThread`/`NtGetContextThread`（含改 IP、读写调试寄存器）在 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）中有对应事件类型；消费 ETW-TI 需要反恶意软件签名/ELAM 或 PPL 保护权限，字段可含目标线程句柄/TID 上下文与调用栈（随 build 核对）。
  - 跨进程 `OpenThread` 申请掩码 `0x0018`（`THREAD_GET_CONTEXT | THREAD_SET_CONTEXT`），默认带挂起时为 `0x001A`（再含 `THREAD_SUSPEND_RESUME`）。**`OpenThread` 本身不产生 Sysmon 10**，因为 Sysmon 10（`ProcessAccess`）记录的是进程句柄访问与 `GrantedAccess`，不是线程句柄权限。外部受限模式里用于安全核对的 `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` 对应 `GrantedAccess = 0x1000`，能否触发 Sysmon 10 取决于 Sysmon 配置的进程访问过滤规则（低权限查询常被默认排除）；本卡不做跨进程 `WriteProcessMemory`，也不创建远程线程，故 **Sysmon 8（`CreateRemoteThread`）与 Sysmon 7（`ImageLoad`）不命中**（除非外部传感器/EDR 额外记录线程对象操作）。
- **线程 Dr0–Dr7 非零（EDR 读调试寄存器）**：
  - EDR/取证工具可对目标进程逐线程调 `GetThreadContext`（传 `CONTEXT_DEBUG_REGISTERS`）或从内核线程对象读取调试寄存器状态。本卡进程内有效窗口内可见：`Dr0` 等于 `<TARGET_API>` 入口线性地址，`Dr7` 满足 `(Dr7 & 1) == 1`（`L0=1`）、`(Dr7 & 0x00030000) == 0`（`RW0=00` 执行）、`(Dr7 & 0x000C0000) == 0`（`LEN0=00` 1 字节）。`Dr1–Dr3` 保持原值（本卡只动第 0 路，且安装前要求全空）。
  - 由于硬件断点是**每线程**状态，扫描器必须枚举进程内多条线程才能发现装在非主线程/特定工作线程上的断点；只查主线程 `Dr0` 会漏报（本卡 `--mismatch-thread` 正是展示这一点）。清理阶段 `Dr7=0` 与 `Dr0=0` 写回后该特征消失。单独使用 Dr 断点时内存与磁盘 `.text` 比对完全无差异（检测映射第 3.6 节与第 5 节盲区表）；但本卡叠加了软件 `E9`，因此组合窗口内「字节比对有差异」与「Dr 非零」两种信号同时存在，而在 `record`/`forward` 两个内部子阶段或只装 Dr 的场景下二者占比不同。
- **目标页 `PAGE_EXECUTE_READWRITE` 瞬时变化与内存完整性**：
  - `installSoftwareHook` 把入口所在代码页 `VirtualProtect` 为 `PAGE_EXECUTE_READWRITE`（`0x40`），写入 `E9`+NOP 后恢复原 `oldProtect`（常见 `PAGE_EXECUTE_READ = 0x20` 或系统热补丁映像的 `PAGE_EXECUTE_WRITECOPY = 0x80`）；卸载时重复一次对称翻转。`VirtualProtect` 按页生效：若一个 4 KiB 页内有多个函数，整页保护在窗口内都会变化（本卡测试参数与还原长度限定在 `patchLen`，系统 API 仍把覆盖到的整页改保护）。
  - 观测渠道：ETW-TI 的 `NtProtectVirtualMemory` 事件（关注 `OldProtect`/`NewProtect` 含 `0x40` 且 `BaseAddress` 落在已加载模块 `.text` 区域，尤其是从 RX/WXCOPY 短暂改 RWX 又改回的成对序列，以及随后的字节写回事件 `NtWriteVirtualMemory` 或同进程写内存扫描）；`VirtualQuery` 高频采样 `Protect`（10–100 ms 轮询可能漏掉毫秒级短窗口，应配合 ETW-TI 而非只靠轮询）。
  - 内存扫描（pe-sieve 类）：在补丁生效窗口（阶段 1 到清理第 2 步前）能比对出入口 5 字节起的 `E9 rel32` 差异（pe-sieve 报告 `INLINE_HOOK` 类差异），解析跳转目标为 `relay`：它落在本卡 `VirtualAlloc` 出来的 `MEM_PRIVATE` + `PAGE_EXECUTE_READ` 页中（无磁盘文件备份的私有可执行区），relay 内 `FF 25` 再指向 EXE 内 `LabDetour`；同时扫描 VAD 可看到这块新的私有 RX 页。正常卸载后入口字节恢复且 `VirtualFree` 释放该私有块，**事后单次快照无字节差异、无私有块残留**，因此防守侧要把 ETW-TI 历史事件与窗口期内存快照按时间戳对齐。未开启 ETW-TI 时「无告警」只代表覆盖缺口。
- **VEH 注册（`AddVectoredExceptionHandler`）与组合盲区**：
  - `AddVectoredExceptionHandler(1, ...)` 在 ntdll 内调用 `RtlAddVectoredExceptionHandler`，向当前进程用户态 VEH 链表插入一个首序节点，`Handler` 字段指向本 EXE `.text` 内的 `VectoredHandler`。标准 Sysmon 无 VEH 注册事件；EDR 或取证工具可在内存中遍历 ntdll VEH 链表（非公开内部结构偏移随 Windows build 变化，需按版本符号核对）并检查回调函数地址所属模块：落在有正常签名模块的 EXE 内不一定可疑（崩溃上报、异常处理框架如一些异常封装库也合法注册 VEH），需要结合「同一进程同期注册了 VEH + 出现 `NtSetContextThread` 写 Dr0 + `.text` 短暂改 RWX 写 `E9`」这一**组合行为链**判定，而不是孤立看任一指标。
  - 本卡组合验证的防守启示是两条单点判据可互相补盲：若只看字节比对（`E9`），在 `forward` 阶段 VEH 已把 `Rip` 转到原函数跳板，软件替身其实未执行，纯字节比对无法说明「谁在转发调用」；若只看调试寄存器，看到 `Dr0` 命中也不能直接推出软件 `E9` 是否还在执行。把 ETW-TI 的上下文写入与页保护序列、异常分发频率、内存中 VEH 链节点和跳板页归属串成一条时间线，才能区分「仅记录」「硬件层转发绕过软件层」「两层串联」三种行为。规则映射方向可链到 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md)（Sysmon 1 命令行来源与周边进程行为）和上述检测映射第 4 节；具体规则 ID **写卡时回填**。
- **ATT&CK 回填（对应技术编号与适用边界）**：
  - **T1562.001 — Impair Defenses: Disable or Modify Tools**（<https://attack.mitre.org/techniques/T1562.001/>）：当此类用户态 API 入口 Hook/调试寄存器接管被用于篡改或接管安全防护组件的函数观测链时归入该项；本卡只在隔离靶场对自备目标 API 做防守教学验证，不针对任何安全产品。对应库内 [用户态钩子与解除：检测映射](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1、3、4、5 节。
  - **T1055 — Process Injection**（<https://attack.mitre.org/techniques/T1055/>）：跨进程向 `<TARGET_PID>` 的 `<THREAD_ID>` 线程上下文写入调试寄存器（在真实攻击链中配合目标进程内异常处理器转发执行）属于进程注入/线程上下文操纵的关联观测面，对应库内 [进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5 节。需特别注明：**纯本进程内的 Dr 写入与 VEH 自挂钩本身不是进程注入**，本卡的进程内组合验证只是同一寄存器机制的隔离学习载体，映射到 T1055 的是跨进程上下文写入场景。

## 清理与回滚

- **程序内正常回滚顺序（与清单一致）**：`cleanupAll` 依次执行 ① 对每个已安装槽位执行 `Dr7=0`（同时清 `Dr0=0`）→ `SetThreadContext`（写前先 `GetThreadContext` 保留结构完整，写后清 `installed` 标记），此时靶线程在空闲事件等待上、旁观线程在 `stopEvent` 等待上，不会并发执行被补丁函数；② `uninstallSoftwareHook` 用 `VirtualProtect` 临时 RWX 写回 `savedBytes`、`FlushInstructionCache`、再 `VirtualProtect` 恢复 `oldProtect` 并 `memcmp` 核对；③ `RemoveVectoredExceptionHandler` 移除 VEH；④ `VirtualFree(codeBlock, 0, MEM_RELEASE)` 释放 relay 与 trampoline 私有页；⑤ 关闭全部 `OpenThread` 句柄，通知进程内靶线程与旁观线程退出（各等待最多 3000 ms）并关闭线程/事件句柄。正常结束输出 `hook.combo.ok`（外部模式为 `external.context.verified`）且退出码 0。
- **异常路径回滚**：所有业务异常（`CardError`、标准异常）在离开函数作用域时触发 `CleanupGuard` 析构执行同一 `cleanupAll`，且 `withSuspendedThread` 在捕获到内部异常后先尽力把已写入的 `Dr0/Dr7` 清零再 `ResumeThread`——保证线程不会带着断点恢复执行。各步骤幂等、互不阻断：单步失败记 `cleanup.warn`（`rc` 3 或 2）并继续执行后面的步骤，最后 `main` 输出 `fatal` 并返回非零退出码。已分配但未启用的部分（例如软件层装失败但 VEH 已注册）按状态标记精准清理，不重复 `ResumeThread` 破坏外部挂起计数。
- **外部受限模式的极端中断窗口（如实说明）**：外部模式在 `installDrOnSlot(..., keepHeld=true)` 成功到 `cleanupAll` 清零之间，目标线程**保持挂起**且 `Dr0/Dr7` 已写入。若操作端进程恰好在这个极短窗口内被 `TerminateProcess` 或调试器强制杀掉，C++ 析构与守卫来不及运行，目标线程会保持「挂起计数多 1 且 Dr0 指向 GetTickCount」的状态。**恢复方法**（仅限隔离虚拟机内的自备测试进程）：最稳妥是直接在任务管理器或 `Stop-Process -Id <TARGET_PID>` 结束该自建测试进程并重新启动（或恢复测试虚拟机快照）；若必须原地恢复，用具备权限的自备调试/上下文工具对被挂起的 `<THREAD_ID>` 先写 `Dr7=0, Dr0=0`（`SetThreadContext`）再按进入前记录的旧挂起计数精确 `ResumeThread`，切勿在未清 `Dr7` 前直接 `ResumeThread`（否则目标执行到该 API 且无 VEH 时会发生未处理单步异常）。这也是本卡要求外部核对前必须打虚拟机快照的原因。
- **复验方法**：
  1. 运行前跑 `硬件断点Hook组合验证.exe --selftest`，确认退出 0 且不触碰目标内存。
  2. 进程内模式结束后检查 `stderr` 最后一行是 `event` 为 `hook.combo.ok`（失配场景也正常执行 `cleanupAll` 并输出 `hook.combo.ok`）或含 `recovery.forced` 后接 `fatal`；复验时可另写只读小工具或 WinDbg（在目标退出前挂起观察需重新设计窗口）逐线程 `GetThreadContext(CONTEXT_DEBUG_REGISTERS)` 确认 `Dr0==0 && Dr7==0`，并用 `VirtualQuery` 核对目标页 `Protect` 与运行前记录一致。由于程序退出即释放全部私有页与 VEH 链，进程结束后检查进程已不存在即可确认本进程内残留为零（`Get-Process -Id <运行PID> -ErrorAction SilentlyContinue` 无输出）。
  3. 外部模式结束后在靶机上用 PowerShell 核对目标进程仍在运行且原挂起状态未改变：`(Get-Process -Id <TARGET_PID>).Threads | Where-Object Id -eq <THREAD_ID>`；并用只读上下文核对确认 `Dr7` 为 0、调用目标 API 无 `0x80000004` 异常。
- **删除测试产物**：删除编译产物与临时配置/日志（保留源文件或本 Markdown 原件，不删唯一原件），例如在编译目录执行 PowerShell：
  `Remove-Item -LiteralPath .\硬件断点Hook组合验证.exe, .\硬件断点Hook组合验证.obj, .\cskf.json, .\verify.jsonl -Force -ErrorAction SilentlyContinue`；若重定向了 `stderr` 日志文件一并删除，仓库中不保留 `.exe`、`.obj`、日志或含真实测试 PID 的本地配置。
- **恢复环境变量与采集配置**：清除测试 shell 临时设置的 `CSKF_*` 变量（PowerShell `Remove-Item Env:CSKF_TARGET_PID,Env:CSKF_THREAD_ID,Env:CSKF_TARGET_API,Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；Bash `unset CSKF_TARGET_PID CSKF_THREAD_ID CSKF_TARGET_API CSKF_CONFIG CSKF_LOG_LEVEL`），复验 `Get-ChildItem Env:CSKF_*` 无残留；若为观测临时开启 Sysmon 配置项或 ETW 会话，按测试前导出的备份配置恢复并停止自建会话、删除临时 `.etl`/`.evtx` 导出副本；若测试虚拟机做过快照且曾发生异常终止，直接恢复快照是最彻底的复验基线。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段与收尾四节、相对链接与证据边界）、[写作规范](../../../../项目文档/写作规范.md)（直接写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符命名与四层注入、JSON Lines 字段、退出码 0–4 与 `E_*` 短码、7.1 分段/注释规则、第 8 节 MSVC 与 Windows SDK 基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-258 需求行原文与 R-C2X-204 区分说明；本次按任务限制只写目标卡文件，未改清单、README 或其他文件）。
- 相近已交付代码卡：[硬件断点Hook与VEH转发](hook/硬件断点Hook与VEH转发.md)（R-C2X-204，纯 Dr0–Dr3 + VEH 转发参考）、[x64内联钩子引擎](hook/x64内联钩子引擎.md)（`E9` 长度与跳板约束）、[用户态钩子扫描器](hook/用户态钩子扫描器.md)、[线程执行劫持](线程执行劫持.md)（线程上下文挂起与回滚参考）、[HTML接触点](caldera/HTML接触点.md)（卡头、占位符声明与收尾格式参考）。
- 机制与检测映射：[用户态钩子与解除：机制与源码拆解](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)（第 2.1–2.3 节 `E9` 5 字节与长度反汇编、±2 GB 跳板；第 3.4–3.6 节 VEH 与硬件断点每线程属性；第 5.1–5.5 节完整性比对、私有跳板与 `NtSetContextThread`/`NtGetContextThread` 观测）、[用户态钩子与解除：检测映射](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)（第 1–6 节 Sysmon 字段、ETW-TI、pe-sieve 差异分类与硬件断点盲区）、[进程注入家族：检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（第 1、2、5 节跨进程访问与线程上下文注入观测）、[Windows审计与Sysmon：检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。
- 库内归档微软官方 API 文档（均为静态阅读）：
  - [GetThreadContext function 归档](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-getthreadcontext.md)（第 72、78、90–92 行：`THREAD_GET_CONTEXT` 要求、选择性上下文与挂起/当前线程限制）；
  - [SetThreadContext function 归档](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-setthreadcontext.md)（第 72、76、86–88 行：`THREAD_SET_CONTEXT`、调试寄存器全局使能位由系统控制、`ContextFlags` 语义与挂起要求）；
  - [VirtualProtect function 归档](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md)（第 66–68、76–80、100、106 行：只作用于调用进程地址空间、页粒度、已提交前提与 `FlushInstructionCache` 责任）。

### 官方文档与标准（写卡时按官方公开规范核对；本次未重新联网抓取）

| 标题 | 发布者 | 原始地址 | 版本/核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| GetThreadContext / SetThreadContext function (processthreadsapi.h) | Microsoft Learn（库内已归档对应页面） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadcontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadcontext> | 库内归档 `GetThreadContext` `ms.date 12/05/2018`、`SetThreadContext` `ms.date 06/13/2025`；`ContextFlags` 与 `CONTEXT_DEBUG_REGISTERS` | 文档 CC BY 4.0 |
| OpenThread function / Thread Security and Access Rights (processthreadsapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openthread> | `THREAD_GET_CONTEXT (0x0008)`、`THREAD_SET_CONTEXT (0x0010)`、`THREAD_SUSPEND_RESUME (0x0002)` 访问常量 | 文档 CC BY 4.0 |
| AddVectoredExceptionHandler / RemoveVectoredExceptionHandler function (errhandlingapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-addvectoredexceptionhandler> ；<https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-removevectoredexceptionhandler> | 首序 `First` 参数、`EXCEPTION_CONTINUE_EXECUTION`（-1）与 `EXCEPTION_CONTINUE_SEARCH`（0）返回值语义 | 文档 CC BY 4.0 |
| VirtualProtect / VirtualAlloc / FlushInstructionCache function (memoryapi.h / processthreadsapi.h) | Microsoft Learn（VirtualProtect 已归档） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 库内归档 `VirtualProtect` 文档 `ms.date` 见归档元数据（`ms.date 02/05/2024`）；`PAGE_EXECUTE_READWRITE (0x40)` 与保护还原 | 文档 CC BY 4.0 |
| System Error Codes（`ERROR_NOACCESS` 998、`ERROR_ACCESS_DENIED` 5、`ERROR_INVALID_PARAMETER` 87） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes> | Win32 错误码数值定义 | 文档 CC BY 4.0 |
| Intel 64 and IA-32 Architectures Software Developer's Manual, Volume 3（调试寄存器 Dr0–Dr7、Dr6 位定义与 EFlags.RF） | Intel | <https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html> | Dr7 的 L0/G0/RW0/LEN0 位段、执行断点 RW=00/LEN=00、取指断点次序、RF 抑制单条指令断点与 `Dr6` B0–B3/BS 含义 | Intel 官方手册使用条款 |
| Windows x64 calling convention | Microsoft Learn | <https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention> | 整型参数 `RCX`/`RDX`/`R8`/`R9`、入口 `RSP % 16 == 8` 栈对齐与易失寄存器约定 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以 `cl` 输出为准，本卡未运行 `cl`） | 官方文档与工具许可见对应页面 |
| RFC 8259：The JavaScript Object Notation (JSON) Data Interchange Format | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法、转义、无注释/无尾随逗号与 UTF-8 编码约束 | IETF Trust 版权条款 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools；T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562.001/> ；<https://attack.mitre.org/techniques/T1055/> | 技术编号、英文名称与适用边界（仅作机制归类标注，非实测归因） | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名、API 名、Win32 错误码、ETW provider 名、Intel 手册术语与 MITRE ATT&CK 编号/名称及 URL 归各自发布方所有，仅作出处标注与机制事实说明；未复制任何第三方 Hook 框架源码。文中所有地址、时间戳、TID/PID 与计数示例均为占位或虚构示意，不含真实 C2 地址、公网 IP、凭据、令牌、密钥或针对第三方安全产品的部署步骤。
取得日期：2026-12-23。


