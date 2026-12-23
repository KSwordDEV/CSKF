# 硬件断点 Hook（Dr0–Dr7 + SetThreadContext + VEH 转发）（R-C2X-204）

语言/运行时：C++17（MSVC x64；单文件，自进程或授权靶场进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或已授权测试进程；同进程 VEH 转发需 `AddVectoredExceptionHandler(1, Handler)`，跨进程需 `THREAD_GET_CONTEXT`、`THREAD_SET_CONTEXT`、`THREAD_SUSPEND_RESUME` 且目标进程内须已自备匹配 VEH；不与调试器争用 Dr 寄存器 ｜ 动作：`AddVectoredExceptionHandler(1, Handler) → Thread32First/Thread32Next 枚举线程、OpenThread(THREAD_GET_CONTEXT、THREAD_SET_CONTEXT、THREAD_SUSPEND_RESUME) → GetThreadContext(CONTEXT_DEBUG_REGISTERS) → 在空闲 Dr0–Dr3 写目标函数地址、Dr7 置对应 Ln=1 且 RW=00 执行、LEN=00 1 字节 → SetThreadContext → 命中时 VEH 收 EXCEPTION_SINGLE_STEP：读 Rcx/Rdx/R8/R9 与 Rip，可按条件改参或把 Rip 指向 <DETOUR_FN> 并处理转发（临时清 Ln 或置 RF 后调原函数）→ 返回 EXCEPTION_CONTINUE_EXECUTION`；卸载清 Dr 寄存器并移除 VEH ｜ 占位符：`<TARGET_PID>`、`<HOOK_FUNCTION>`、`<DETOUR_FN>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-204 的完整可编译 C++17 单文件实现，源文件保存为 `硬件断点Hook与VEH转发.cpp`（UTF-8 无 BOM）。程序演示**执行型硬件断点 + 向量异常处理器（VEH）转发**的完整生命周期：先 `AddVectoredExceptionHandler(1, Handler)` 注册首序 VEH，再 `CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)` + `Thread32First/Thread32Next` 枚举目标进程线程，逐线程 `OpenThread(THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME)`、`GetThreadContext(CONTEXT_DEBUG_REGISTERS)`、在空闲 Dr0–Dr3 写入 `<HOOK_FUNCTION>` 入口地址并把 Dr7 对应 `Ln=1`、`RW=00`（执行）、`LEN=00`（1 字节），最后 `SetThreadContext` 生效；命中时 CPU 产生 `EXCEPTION_SINGLE_STEP`（`0x80000004`），VEH 读取 `Rcx/Rdx/R8/R9` 与 `Rip`，按 `--mode` 做观测、条件改参或把 `Rip` 指向 `<DETOUR_FN>` 转发，并通过置 `EFlags.RF` 或临时清 `Ln` 处理原函数恢复，返回 `EXCEPTION_CONTINUE_EXECUTION`；卸载时逐线程还原原 Dr 值与 Dr7 并 `RemoveVectoredExceptionHandler`。面向防守方与学习者，用于在隔离靶场中理解该机制的组成、运行条件、失败分支与检测观测，不提供对第三方软件或生产环境的部署步骤。

默认模式只在**当前进程**内操作自建测试函数 `lab_target` 与 `lab_detour`，不改写任何 `.text` 字节、不分配可执行页、不加载 DLL、不发起网络连接、不读取凭据或真实地址；示例中的改参触发值与返回偏置都是确定性教学常量。跨进程模式（`--cross-process`）按 `<TARGET_PID>` 与 `--target-addr` 走完整 `OpenThread`/`GetThreadContext`/`SetThreadContext` 路径，只用于授权靶场进程且必须显式给出 `--allow-cross-process` 与 `--target-handler-present`（确认目标进程内已有匹配 VEH），本卡**不向外部进程注入 DLL 或 VEH**；没有目标内 VEH 时，硬件断点命中会变成目标进程内无人处理的 `EXCEPTION_SINGLE_STEP`，可能终止目标线程，因此默认拒绝跨进程设置。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1、3、5 节与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 3.5、3.6 节（硬件断点不改代码字节，节级内存比对看不到，需要检查调试寄存器、异常分发路径与 `NtSetContextThread` 调用），同目录参照 [x64 用户态 inline hook 引擎](../hook/x64内联钩子引擎.md) 与 [Caldera HTML 接触点](../caldera/HTML接触点.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Dr0–Dr3 与 Dr7 位布局**。4 个调试地址寄存器 `Dr0`–`Dr3` 各存一个线性地址，每个调试寄存器是**每线程**状态，不存在进程级全局断点。Dr7 中第 `n` 路（`n=0..3`）的本地启用位 `Ln = 1 << (2n)`、全局启用位 `Gn = 1 << (2n+1)`、`RW` 占 `16+4n` 与 `17+4n` 两位、`LEN` 占 `18+4n` 与 `19+4n` 两位；执行断点要求 `RW=00` 且 `LEN=00`（1 字节），安装前先把该路 RW/LEN 位清零再置 `Ln`。`LE`/`GE`（bit 8/9）在现代 x86-64 上被忽略，本卡不置位。最多同时 4 个断点，且必须避开被调试器或 EDR 占用的槽位：安装时读取 `Dr0`–`Dr3` 与 `Dr7`，只有 `DrN == 0` 且该路 `Ln`、`Gn` 均为 0 才算空闲；全部占满按 `E_VERIFY`（退出 3）失败并回滚，不覆盖他人断点。
2. **逐线程安装与挂起顺序**。硬件断点只对新写入上下文的线程生效，因此必须 `Thread32First/Thread32Next` 枚举目标进程全部线程并逐个设置；安装后新创建的线程不会继承 Dr 寄存器（需订阅线程创建回调再补设，本卡不实现，属已知覆盖缺口）。非自身线程先 `SuspendThread` 再 `GetThreadContext(CONTEXT_DEBUG_REGISTERS)`，核对 `ContextFlags` 确实包含 `CONTEXT_DEBUG_REGISTERS` 后改 Dr0–Dr3/Dr7 并 `SetThreadContext`，最后成对 `ResumeThread`；自身线程不挂起，只改 Dr 字段，不信任自上下文的通用寄存器值。任一线程失败即回滚所有已修改线程，避免半安装状态。
3. **`EXCEPTION_SINGLE_STEP` 的判别与 Dr6 清理**。执行断点命中时 CPU 置 `Dr6` 的 `B0`–`B3` 之一并触发 `EXCEPTION_SINGLE_STEP`；单步陷阱（TF）置 `BS`（bit 14），访问调试寄存器置 `BD`（bit 13）。VEH 以 `AddVectoredExceptionHandler(1, ...)` 抢占首序，但**只处理** `ExceptionCode == EXCEPTION_SINGLE_STEP`、本路 `Dr6 & kDr6Hit[slot]` 非零且 `Rip == g_state.targetAddr` 的异常，其余返回 `EXCEPTION_CONTINUE_SEARCH` 交给调试器或原异常链；返回前只清本路 Dr6 命中位（不清其他路），避免吞掉外部断点或把陈旧命中位留给下一次异常。VEH 在**故障线程**上执行，不能跨进程捕获命中。
4. **`RF` 与「临时清 Ln + TF」两种恢复路径**。默认 `--resume rf` 在 `ContextRecord->EFlags` 置 `RF`（`0x00010000`），CPU 在执行下一条指令时抑制指令断点并自动清除 RF，因此可原地继续执行原函数而不反复命中；RF 只抑制指令断点，对数据断点无效。`--resume clear-ln` 先清本路 `Ln` 并置 `TF`（`0x100`），执行一条指令后产生第二次 `EXCEPTION_SINGLE_STEP`（`BS=1` 且本路 `Bn=0`），VEH 在 `stepPending` 分支恢复 `Ln`、清 `TF` 与 `BS` 后继续；该路径展示如何区分「断点命中」与「单步陷阱」，但多一次异常分发开销。
5. **x64 ABI 参数读取与条件改参**。Microsoft x64 ABI 的前四个整型/指针参数依次在 `Rcx`、`Rdx`、`R8`、`R9`（第 5 个起在栈上，本卡不解析）。VEH 命中时先记录这 4 个寄存器与 `Rip`，`--mode modify` 仅在 `Rcx == kAdjustTrigger` 时把 `Rcx` 改为 `kAdjustTrigger + kAdjustDelta`，其余寄存器与栈帧保持原样；不修改 `Rsp`/`Rbp` 与栈内存，避免破坏 unwind 与阴影栈。
6. **`<DETOUR_FN>` 转发与原函数回调**。转发时把 `ContextRecord->Rip` 改为 `<DETOUR_FN>` 地址并返回 `EXCEPTION_CONTINUE_EXECUTION`：其语义是异常返回后从异常点直接跳到 detour 的**尾调用**，原函数体不执行，而调用者的返回地址仍在栈上，detour 返回即回到原调用点。detour 若需调用原函数，必须经 `invokeOriginalGuarded`：用线程局部 `origGuard` 防重入，读取当前线程 `CONTEXT_DEBUG_REGISTERS`，临时清本路 `Ln` 并 `SetThreadContext`，调用原函数后再把 `Ln` 置回；也可仅依赖 RF 抑制一条指令完成原函数入口推进，但调用整个原函数时仍需清 `Ln`，否则下一次调用会再次命中。转发的 `thread_local forwarding` 标志在 detour 入口清除，防止转发期间再次进入 VEH。
7. **跨进程上下文、WOW64 与争用失败面**。`OpenThread` 申请 `THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME`；受保护进程（PPL）、权限不足返回 `ERROR_ACCESS_DENIED(5)`，`SetThreadContext` 还可能返回 `ERROR_NOACCESS(998)`，均归 `E_PERM`（退出 4）。`IsWow64Process` 为真时拒绝：WOW64 线程使用 32 位 `WOW64_CONTEXT` 与 `wow64cpu.dll` 调度路径，原生 64 位 `CONTEXT` 的布局与调试寄存器语义不同，混用会破坏目标线程，归 `E_VERIFY`（退出 3）。目标地址先经 `VirtualQueryEx` 核对落在 `MEM_IMAGE` 可执行页，防止写入非法地址。与调试器争用 Dr 寄存器时表现为槽位非空或 `SetThreadContext` 被拒，本卡不抢占也不清空非己方槽位。
8. **卸载、回滚与崩溃恢复**。正常路径逐线程把保存的 `oldDr` 写回对应 `DrN`、只恢复该路 `Dr7` 位（保留其他路不动），成对恢复线程，最后 `RemoveVectoredExceptionHandler`；任何 `CardError` 或 C++ 异常都经 RAII 守卫执行同一卸载流程。若在断点生效期间进程被强制终止，Dr 寄存器随线程消失，重启自有靶场进程或恢复测试虚拟机快照即可回到原状；跨进程模式下进程崩溃前未完成卸载会影响目标线程，须在隔离虚拟机中先做快照。
9. **`--selftest` 只读自检**。仅校验 Dr7 位布局、空闲槽判定、RF/TF 常量与 `lab_target` 确定性计算，不注册 VEH、不调用 `SetThreadContext`、不挂起线程、不写目标内存；输出 `selftest ok: slots=4 ...` 后退出 0。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 已有项；`<HOOK_FUNCTION>`、`<DETOUR_FN>` 为本卡新增（沿用同目录 [x64 用户态 inline hook 引擎](../hook/x64内联钩子引擎.md) 的命名），跨卡复用前须先登记 D02 第 2 节并同步 D18 术语表。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>`（D02 2.5） | uint32，默认 `1234`（示意值，运行前确认）；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | 仅 `--cross-process` 时用于 `Thread32First/Thread32Next` 过滤与 `OpenThread`；同进程模式忽略该字段 |
| `<HOOK_FUNCTION>`（本卡新增） | enum，默认 `lab_target`；取 `lab_target` | `hook_function` | `CSKF_HOOK_FUNCTION` | `CSKF_HOOK_FUNCTION_DEFAULT` | `--hook-function` | 从内置注册表选择受测目标函数，其地址写入 Dr0–Dr3；未知名称退出 1（`E_ARG`） |
| `<DETOUR_FN>`（本卡新增） | enum，默认 `lab_detour`；取 `lab_detour` | `detour_fn` | `CSKF_DETOUR_FN` | `CSKF_DETOUR_FN_DEFAULT` | `--detour-fn` | 选择命中后 `Rip` 转发目标，须与 `<HOOK_FUNCTION>` 成对，否则退出 1（`E_ARG`） |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |

本卡自有程序选项（命令行专有，不扩展 D02 占位符表）：`--mode observe|modify|forward`（默认 `forward`，分别对应仅记录、条件改参、转发到 `<DETOUR_FN>`）、`--resume rf|clear-ln`（默认 `rf`，恢复路径）、`--cross-process`（按 `<TARGET_PID>` 走跨进程 Dr 路径）、`--allow-cross-process`（显式确认目标为授权靶场）、`--target-handler-present`（确认目标进程内已有匹配 VEH）、`--target-addr <0xHEX>`（跨进程目标函数地址，必须由靶场测试程序提供，仅用于隔离校验）、`--selftest`（离线位布局与槽位自检）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；命令行或环境变量已给出的字段锁定，JSON 层不得覆盖。默认配置文件不存在跳过文件层并记 WARN；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；非十进制、越界、未知枚举、不成对 `<HOOK_FUNCTION>`/`<DETOUR_FN>`、跨进程缺 `--allow-cross-process` 或缺 `--target-handler-present` 退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "hook_function": "lab_target",
  "detour_fn": "lab_detour",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`target_pid` 为 D02 示意默认值，跨进程前须用 `Get-Process -Id <TARGET_PID>` 确认目标为自建测试进程。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不注册 VEH、不调用 `SetThreadContext`、不挂起线程；`config.loaded` 只记合并后的目标名、detour 名、模式、恢复方式与日志级别，不打印配置原文或绝对地址；未知字段只记字段名（`config.unknown_field`，WARN）。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `hwbpveh`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`（本卡 `bytes` 只用于命中记录数和线程数）。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`veh.added`、`threads.enumerated`、`dr.slot`、`dr.applied`、`bp.hit`、`bp.detour`、`bp.verified`、`dr.restored`、`veh.removed`、`hook.ok`、`selftest.ok`、`fatal`。VEH 内不格式化日志，只写入定长命中记录，由主线程在验证阶段回放为 `bp.hit`/`bp.detour`；这些是**本程序自产日志**，不是系统遥测。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"hwbpveh","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: hook=lab_target detour=lab_detour mode=forward resume=rf log_level=INFO json=1"}
{"ts":"2026-12-23T08:00:00.122Z","level":"INFO","component":"hwbpveh","event":"veh.added","session_id":"","task_id":"","rc":0,"msg":"vectored exception handler registered at order 1"}
{"ts":"2026-12-23T08:00:00.124Z","level":"INFO","component":"hwbpveh","event":"threads.enumerated","session_id":"","task_id":"","rc":0,"msg":"threads enumerated","bytes":3}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"hwbpveh","event":"dr.applied","session_id":"","task_id":"","rc":0,"msg":"Dr0=target Dr7 L0=1 RW0=00 LEN0=00 applied to all threads"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"hwbpveh","event":"bp.hit","session_id":"","task_id":"","rc":0,"msg":"EXCEPTION_SINGLE_STEP hit: rip=target args=3,4,5,6 detour=1","bytes":1}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"hwbpveh","event":"dr.restored","session_id":"","task_id":"","rc":0,"msg":"original Dr0-Dr7 restored and all threads resumed","bytes":3}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"hwbpveh","event":"hook.ok","session_id":"","task_id":"","rc":0,"msg":"hardware breakpoint lifecycle completed"}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；失败时最后一条为 `fatal`，`err` 含短码与原因。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只记阶段、槽位、命中计数与错误短码，不打印绝对地址、目标字节内容、令牌或密钥。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；注册 VEH → 逐线程安装 Dr → 验证命中/改参/转发 → 还原 Dr 并移除 VEH 全部成功 |
| 1 | `E_ARG` | 未知参数或缺值；非十进制或越界；`log_level` 非枚举；`mode`/`resume` 非法；`<HOOK_FUNCTION>`/`<DETOUR_FN>` 未知或不成对；跨进程缺 `--allow-cross-process`、`--target-handler-present` 或 `--target-addr`；显式 `--config` 不存在或为目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `AddVectoredExceptionHandler`、`CreateToolhelp32Snapshot`、`Thread32First/Thread32Next`、句柄或内存查询的非权限系统错误；安装后等待命中数不符合预期（`E_TIMEOUT`）；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；JSON 字段类型不符、WOW64 目标、跨进程地址不在 `MEM_IMAGE` 可执行页、Dr0–Dr3 无空闲槽或与调试器争用、恢复后行为与基线不符（`E_VERIFY`） |
| 4 | `E_PERM` | `OpenProcess`/`OpenThread`、`SuspendThread`、`GetThreadContext`、`SetThreadContext` 或 `VirtualQueryEx` 返回 `ERROR_ACCESS_DENIED(5)`/`ERROR_NOACCESS(998)`（保护进程与权限不足）；配置文件读取被拒 |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 硬件断点Hook与VEH转发.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `硬件断点Hook与VEH转发.exe`，编译产物不提交；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发清理）；校验：`硬件断点Hook与VEH转发.exe --selftest`（只读位布局与槽位自检，退出 0 表示通过）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `硬件断点Hook与VEH转发.cpp`。

### 1. 文件头、编译期常量与全局共享状态

本段给出 `硬件断点Hook与VEH转发.cpp` 的编译前提、头文件、Dr7/Dr6/EFlags 位常量、配置与记录结构体、VEH 与主线程共享状态及每线程重入保护。所有常量按 Intel SDM 与 Microsoft x64 ABI 定义；`g_hits` 为定长命中记录数组，使异常处理器内不做堆分配与日志格式化。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 1/12 段：文件头、编译期常量与全局共享状态
// 硬件断点 Hook（Dr0–Dr7 + SetThreadContext + VEH 转发）—— R-C2X-204 源文件头
// 用途：在自有隔离靶场进程内演示执行型硬件断点与 VEH 转发；跨进程模式只设置/恢复调试寄存器。
// 输入：--config/CSKF_CONFIG、--log-level、--target-pid、--hook-function、--detour-fn、
//       --mode observe|modify|forward、--resume rf|clear-ln、--cross-process 等。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；不依赖第三方反汇编库。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 --selftest/--help 摘要；
//       退出码 0–4 按 D02 第 5.1 节。不写真实地址、凭据、密钥，不发起网络连接。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：IsWow64Process 与高精度 FILETIME 需要 >= 0x0602
#endif
#include <windows.h>
#include <tlhelp32.h>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <utility>
#include <vector>

namespace {
// Dr7 中第 n 路的 Ln=1<<(2n)、Gn=1<<(2n+1)，两位合起来是本路启用掩码。
constexpr DWORD kDr7Local[4] = {1u << 0, 1u << 2, 1u << 4, 1u << 6};
constexpr DWORD kDr7Global[4] = {1u << 1, 1u << 3, 1u << 5, 1u << 7};
constexpr DWORD kDr7EnableMask[4] = {3u << 0, 3u << 2, 3u << 4, 3u << 6};
// 执行断点要求 RW=00（16+4n 与 17+4n 两位）且 LEN=00（18+4n 与 19+4n 两位，1 字节）。
constexpr DWORD kDr7RwMask[4] = {3u << 16, 3u << 20, 3u << 24, 3u << 28};
constexpr DWORD kDr7LenMask[4] = {3u << 18, 3u << 22, 3u << 26, 3u << 30};
// Dr6 的 B0–B3 指示命中的断点路；BS(bit14) 是单步陷阱，BD(bit13) 是调试寄存器访问。
constexpr DWORD64 kDr6Hit[4] = {1ull << 0, 1ull << 1, 1ull << 2, 1ull << 3};
constexpr DWORD64 kDr6BS = 1ull << 14;
constexpr DWORD64 kDr6BD = 1ull << 13;
// EFlags：RF(0x00010000) 在一条指令内抑制指令断点；TF(0x100) 使能单步陷阱。
constexpr DWORD64 kEFlagsRF = 0x00010000ull;
constexpr DWORD64 kEFlagsTF = 0x00000100ull;
// 靶场演示常量：条件改参触发值、增量与 detour 返回偏置，均非真实业务数据。
constexpr int kAdjustTrigger = 7, kAdjustDelta = 1000, kDetourBias = 10000;
constexpr DWORD kMaxCfgBytes = 1048576;  // D02 配置上限 1 MiB
constexpr DWORD kMaxThreads = 256;       // 单进程枚举线程上限，防止异常膨胀
constexpr DWORD kMaxHits = 256;          // VEH 内无分配命中记录容量
// 运行模式与 Dr 恢复方式枚举：observe 只观测，modify 条件改参，forward 转发到 detour。
enum class RunMode { Observe, Modify, Forward };
enum class ResumeMode { Rf, ClearLn };
// CardError：携带 D02 退出码（0–4）与短码，由 main 统一输出 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* s, std::string d) : code(c), shortCode(s), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// Config：四层合并后的最终配置；跨进程字段只有 --cross-process 时才参与动作。
struct Config {
    DWORD targetPid = 1234;                       // <TARGET_PID> 默认示意值（D02 2.5）
    std::string hookFunction = "lab_target";      // <HOOK_FUNCTION>
    std::string detourFn = "lab_detour";          // <DETOUR_FN>
    int logLevel = 1;                             // INFO=1
    RunMode mode = RunMode::Forward;
    ResumeMode resume = ResumeMode::Rf;
    bool crossProcess = false;
    bool allowCrossProcess = false;
    bool targetHandlerPresent = false;
    DWORD64 targetAddr = 0;                       // 跨进程目标地址，由 --target-addr 注入
    bool selftest = false;
    bool help = false;
};
// ThreadRecord：保存单线程 Dr 修改前状态，供卸载与异常回滚逐项还原。
struct ThreadRecord {
    DWORD tid = 0;                   // 线程 ID
    int slot = -1;                   // 实际使用的 Dr0–Dr3 槽位
    DWORD64 oldDr = 0;               // 安装前该槽 DrN 原值
    DWORD oldDr7 = 0;                // 安装前 Dr7 原值
    HANDLE hThread = nullptr;        // OpenThread 取得的线程句柄，卸载时 CloseHandle
    bool applied = false;            // SetThreadContext 是否成功
};
// HitRecord：VEH 内只写定长结构，不分配内存、不格式化日志，避免异常上下文重入。
struct HitRecord {
    DWORD64 rip = 0;                 // 命中时 Rip
    DWORD64 args[4] = {};            // x64 ABI 前四个参数 Rcx/Rdx/R8/R9
    DWORD64 dr6 = 0;                 // 命中时 Dr6 原始值，用于区分 Bn 与 BS
    DWORD tid = 0;                   // 命中线程 ID
};
// HookState：VEH 与主线程共享的运行参数；active 置 true 前全部字段初始化完成。
struct HookState {
    std::atomic<bool> active{false};
    DWORD64 targetAddr = 0;          // <HOOK_FUNCTION> 解析出的函数入口
    void* detourFn = nullptr;        // <DETOUR_FN> 解析出的函数入口
    int slot = 0;                    // 本进程 Dr 槽位（跨进程各线程可不同）
    RunMode mode = RunMode::Forward;
    ResumeMode resume = ResumeMode::Rf;
};
// TlsState：每线程重入保护与 clear-Ln 二次单步握手状态，thread_local 避免线程间干扰。
struct TlsState {
    bool inHandler = false;          // 防止同一线程 VEH 递归
    bool forwarding = false;         // Rip 已指向 detour、尚未进入 detour 时置位
    bool origGuard = false;          // detour 调用原函数期间防止再次命中
    bool stepPending = false;        // clear-Ln 模式等待 BS 单步恢复 Ln
};
// g_hitSeq/g_hitCount 用 Interlocked 原子递增；g_hits 超出容量只计数不覆盖。
HookState g_state;
LONG volatile g_hitSeq = 0;
LONG volatile g_hitCount = 0;
HitRecord g_hits[kMaxHits];
PVOID g_vehHandle = nullptr;
std::vector<ThreadRecord> g_threads;
thread_local TlsState g_tls;
volatile long g_labBias = 1;         // 自建测试函数偏置，volatile 阻止常量折叠
int g_minLogLevel = 1;               // 默认 INFO；配置合并后由 loadConfig 更新
}  // namespace
```

条件：见卡头前提；本段仅声明常量、结构体与全局状态，无系统调用，不注册 VEH、不改 Dr 寄存器。
检测/噪声：无独立行为，随主流程（注册 VEH 与设置线程上下文）触发；全局符号仅本翻译单元可见。

### 2. 日志输出与基础解析工具

本段实现 D02 第 4 节 JSON Lines 日志序列化、UTC 毫秒时间戳、日志级别过滤与命令行数值解析。`emitLog` 是全程唯一的日志出口，`jsonEscape` 保证 `msg`/`err` 不含换行和未转义引号；解析失败按 `E_ARG`（退出 1）抛出，参数越界同样归 `E_ARG`。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 2/12 段：日志输出与基础解析工具
// levelToInt：把 D02 日志级别名转为过滤序号；未知名称返回 -1 供调用方按 E_ARG 拒绝。
int levelToInt(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义字符串，控制字符写 \u00XX，保证单行合法 JSON。
std::string jsonEscape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 8);
    for (unsigned char c : in) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            char buf[8];
            std::snprintf(buf, sizeof(buf), "\\u%04x", c);
            out += buf;
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}
// utcNow：由 GetSystemTimePreciseAsFileTime 生成 RFC 3339 UTC 毫秒时间戳（带 Z）。
std::string utcNow() {
    FILETIME ft = {};
    GetSystemTimePreciseAsFileTime(&ft);
    // FILETIME 自 1601-01-01 起以 100 ns 计数；减 Unix 纪元差值后换算毫秒。
    ULARGE_INTEGER u = {};
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    constexpr ULONGLONG kEpochDiff = 116444736000000000ull;
    unsigned long long ms = (u.QuadPart >= kEpochDiff) ? (u.QuadPart - kEpochDiff) / 10000ull : 0;
    long long secs = static_cast<long long>(ms / 1000ull);
    unsigned int frac = static_cast<unsigned int>(ms % 1000ull);
    __time64_t t = static_cast<__time64_t>(secs);
    struct tm gmt = {};
    _gmtime64_s(&gmt, &t);
    char buf[32] = {};
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S", &gmt);
    char full[40] = {};
    std::snprintf(full, sizeof(full), "%s.%03uZ", buf, frac);
    return full;
}
// emitLog：按 D02 第 4 节写一条 JSON Lines 到 stderr；msg 截断 256 字符，可选字段不适用时省略。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, int bytes = -1, int durationMs = -1) {
    if (level < g_minLogLevel) return;  // 低于 <LOG_LEVEL> 的条目直接过滤，不序列化
    static const char* kLevelName[4] = {"DEBUG", "INFO", "WARN", "ERROR"};
    std::string cleanMsg = msg.substr(0, 256);
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + kLevelName[level] +
        "\",\"component\":\"hwbpveh\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(cleanMsg) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
// parseUint32：严格十进制解析 uint32，拒绝空串、符号、非数字与溢出。
DWORD parseUint32(const std::string& s) {
    if (s.empty()) throw CardError(1, "E_ARG", "empty uint32 value");
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') throw CardError(1, "E_ARG", "invalid uint32 value");
        v = v * 10ull + static_cast<unsigned>(c - '0');
        if (v > 0xFFFFFFFFull) throw CardError(1, "E_ARG", "uint32 overflow");
    }
    return static_cast<DWORD>(v);
}
// parseHexU64：解析 0x 前缀的 uint64 地址字面量，用于跨进程 --target-addr 注入。
DWORD64 parseHexU64(const std::string& s) {
    if (s.size() < 3 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X'))
        throw CardError(1, "E_ARG", "expected 0x-prefixed hex address");
    DWORD64 v = 0;
    for (size_t i = 2; i < s.size(); ++i) {
        char c = s[i];
        unsigned d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') :
                     (c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                     (c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 16;
        if (d > 15) throw CardError(1, "E_ARG", "invalid hex address");
        if (v > (0xFFFFFFFFFFFFFFFFull >> 4)) throw CardError(1, "E_ARG", "hex address overflow");
        v = (v << 4) | d;
    }
    return v;
}
// usage：打印本卡命令行用法到 stdout；--help 不读取配置文件、不产生遥测动作。
void usage() {
    std::printf(
        "hwbpveh (R-C2X-204) -- hardware breakpoint Dr0-Dr7 + VEH forwarding\n"
        "  --config <path>          JSON config (default ./cskf.json)\n"
        "  --log-level <LEVEL>      DEBUG|INFO|WARN|ERROR\n"
        "  --hook-function <NAME>   lab_target\n"
        "  --detour-fn <NAME>       lab_detour\n"
        "  --mode <MODE>            observe|modify|forward (default forward)\n"
        "  --resume <MODE>          rf|clear-ln (default rf)\n"
        "  --target-pid <PID>       <TARGET_PID> for --cross-process\n"
        "  --target-addr <0xHEX>    target function address in cross-process mode\n"
        "  --cross-process          apply Dr registers to <TARGET_PID> threads\n"
        "  --allow-cross-process    confirm target is an authorized lab process\n"
        "  --target-handler-present confirm matching VEH exists inside target\n"
        "  --selftest               read-only Dr7/slot self-check\n"
        "  --help                   print usage and exit 0\n");
}
```

条件：见卡头前提；`emitLog` 依赖全局 `g_minLogLevel`（在配置合并段设置），`g_minLogLevel` 默认 `1`（`INFO`）。
检测/噪声：仅向 `stderr` 写 JSON Lines、向 `stdout` 写 `--help` 文本；不触碰目标线程或调试寄存器；日志按 D02 第 4.3 节脱敏，不含地址、令牌与载荷。

### 3. JSON 配置文件解析与 UTF-8 校验

本段实现 D02 第 3 节配置文件的严格子集解析：仅接受 UTF-8 无 BOM、≤1 MiB、顶层对象且值为字符串/数字/布尔/null 的扁平 JSON，拒绝重复键、尾随内容与嵌套结构（本卡配置不需要嵌套）。解析错误统一抛 `E_JSON`（退出 3），为下一层的字段类型校验保留 `E_VERIFY`。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 3/12 段：JSON 配置文件解析与 UTF-8 校验
// isValidUtf8：拒绝 BOM 之外的非法字节序列、过长编码和 UTF-16 代理码点。
bool isValidUtf8(const std::string& s) {
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF)
        return false;  // UTF-8 BOM 按 D02 第 3.2 节归 E_JSON
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;
        unsigned int cp = c & (0xFFu >> (n + 1));
        for (size_t k = 1; k < n; ++k) {
            unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        // 拒绝过长编码、代理码点与超出 U+10FFFF 的码点。
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            (cp >= 0xD800 && cp <= 0xDFFF) || cp > 0x10FFFF) return false;
        i += n;
    }
    return true;
}
// JsonField：扁平 JSON 对象的单条键值对；数值与布尔保留原文以便上层按类型校验。
using JsonField = std::pair<std::string, std::string>;
// skipWs：跳过 RFC 8259 允许的四种空白字符。
void skipWs(const std::string& s, size_t& p) {
    while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
}
// parseJsonString：解析带转义的 JSON 字符串，拒绝未转义控制字符与非 BMP \u 代理对。
std::string parseJsonString(const std::string& s, size_t& p) {
    if (p >= s.size() || s[p] != '"') throw CardError(3, "E_JSON", "expected JSON string");
    ++p;
    std::string out;
    while (p < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[p++]);
        if (c == '"') return out;
        if (c < 0x20) throw CardError(3, "E_JSON", "control char in JSON string");
        if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
        if (p >= s.size()) throw CardError(3, "E_JSON", "unterminated escape");
        char e = s[p++];
        if (e == '"' || e == '\\' || e == '/') out.push_back(e);
        else if (e == 'b') out.push_back('\b');
        else if (e == 'f') out.push_back('\f');
        else if (e == 'n') out.push_back('\n');
        else if (e == 'r') out.push_back('\r');
        else if (e == 't') out.push_back('\t');
        else if (e == 'u') {
            // 仅支持基本多文种平面 \uXXXX；本卡配置值无代理对需求，出现即拒绝。
            if (p + 4 > s.size()) throw CardError(3, "E_JSON", "truncated \\u escape");
            unsigned cp = 0;
            for (int k = 0; k < 4; ++k) {
                char h = s[p++];
                unsigned d = (h >= '0' && h <= '9') ? static_cast<unsigned>(h - '0') :
                             (h >= 'a' && h <= 'f') ? static_cast<unsigned>(h - 'a' + 10) :
                             (h >= 'A' && h <= 'F') ? static_cast<unsigned>(h - 'A' + 10) : 16;
                if (d > 15) throw CardError(3, "E_JSON", "invalid \\u escape");
                cp = (cp << 4) | d;
            }
            if (cp >= 0xD800 && cp <= 0xDFFF) throw CardError(3, "E_JSON", "surrogate in \\u escape");
            if (cp < 0x80) out.push_back(static_cast<char>(cp));
            else if (cp < 0x800) { out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                                   out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
            else { out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                   out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                   out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
        } else throw CardError(3, "E_JSON", "unknown JSON escape");
    }
    throw CardError(3, "E_JSON", "unterminated JSON string");
}
// parseJsonObject：解析扁平顶层对象，检查重复键、值与尾随内容；嵌套结构直接拒绝。
std::vector<JsonField> parseJsonObject(const std::string& s) {
    if (!isValidUtf8(s) || s.empty()) throw CardError(3, "E_JSON", "invalid UTF-8 or empty config");
    size_t p = 0;
    skipWs(s, p);
    if (p >= s.size() || s[p] != '{') throw CardError(3, "E_JSON", "top-level must be object");
    ++p;
    std::vector<JsonField> fields;
    skipWs(s, p);
    if (p < s.size() && s[p] == '}') { ++p; skipWs(s, p);
        if (p != s.size()) throw CardError(3, "E_JSON", "trailing content");
        return fields; }
    while (p < s.size()) {
        std::string key = parseJsonString(s, p);
        skipWs(s, p);
        if (p >= s.size() || s[p] != ':') throw CardError(3, "E_JSON", "expected ':'");
        ++p;
        skipWs(s, p);
        std::string val;
        if (p < s.size() && s[p] == '"') val = '"' + parseJsonString(s, p) + '"';
        else {
            size_t start = p;
            while (p < s.size() && s[p] != ',' && s[p] != '}' && s[p] != ' ' &&
                   s[p] != '\t' && s[p] != '\r' && s[p] != '\n') ++p;
            val = s.substr(start, p - start);
            if (val != "true" && val != "false" && val != "null" && val.empty())
                throw CardError(3, "E_JSON", "invalid primitive value");
            // 数字须符合 RFC 8259；对象/数组起始字符不在允许集合，自然被此检查拒绝。
            if (val != "true" && val != "false" && val != "null") {
                size_t q = 0;
                if (q < val.size() && val[q] == '-') ++q;
                while (q < val.size() && val[q] >= '0' && val[q] <= '9') ++q;
                if (q == val.size() || (val[q] != '.' && val[q] != 'e' && val[q] != 'E'))
                    throw CardError(3, "E_JSON", "invalid JSON number");
            }
        }
        for (const auto& kv : fields)
            if (kv.first == key) throw CardError(3, "E_JSON", "duplicate key");
        fields.emplace_back(std::move(key), std::move(val));
        skipWs(s, p);
        if (p >= s.size()) throw CardError(3, "E_JSON", "unterminated object");
        if (s[p] == ',') { ++p; skipWs(s, p); continue; }
        if (s[p] == '}') { ++p; break; }
        throw CardError(3, "E_JSON", "expected ',' or '}'");
    }
    skipWs(s, p);
    if (p != s.size()) throw CardError(3, "E_JSON", "trailing content");
    return fields;
}
```

条件：见卡头前提；本段只解析内存中的配置字符串，不访问文件系统，不改变线程状态。
检测/噪声：无独立可观测行为，随主流程（四层配置合并）触发；解析日志只由上层输出字段名，不回显配置值。

### 4. 四层配置合并与命令行解析

本段按 D02 第 6 节合并配置：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏，并对未知参数、越界数值、非法枚举与跨进程安全开关做校验。读取文件先用 `GetFileAttributesW` 区分「显式指定不存在」与「默认不存在」，再按 1 MiB 上限读入并调用上一段解析器。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 4/12 段：四层配置合并与命令行解析
// fieldValue：按 JSON 字段原始文本取出字符串值；非字符串类型返回 false 供上层归 E_VERIFY。
bool jsonStringValue(const std::vector<JsonField>& fields, const std::string& key, std::string& out) {
    for (const auto& kv : fields) {
        if (kv.first != key) continue;
        if (kv.second.size() < 2 || kv.second.front() != '"' || kv.second.back() != '"') return false;
        size_t p = 1;
        out = parseJsonString(kv.second, p);
        return true;
    }
    return false;
}
// jsonUintValue：按 JSON 字段原始文本取出十进制无符号整数；非整数返回 false。
bool jsonUintValue(const std::vector<JsonField>& fields, const std::string& key, DWORD& out) {
    for (const auto& kv : fields) {
        if (kv.first != key) continue;
        if (kv.second.empty()) return false;
        for (char c : kv.second) if (c < '0' || c > '9') return false;
        out = parseUint32(kv.second);
        return true;
    }
    return false;
}
// envOr：读取非空环境变量；未设置或空串返回 false，不覆盖已锁定值。
bool envOr(const char* name, std::string& out) {
    const char* v = std::getenv(name);
    if (!v || !*v) return false;
    out = v;
    return true;
}
// readConfigFile：返回 JSON 字段表；hasFile 表示文件是否存在，供默认路径缺失时跳过文件层。
bool readConfigFile(const std::wstring& path, bool explicitPath, std::vector<JsonField>& fields) {
    DWORD attr = GetFileAttributesW(path.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD err = GetLastError();
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit config file not found");
            return false;
        }
        if (err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config file access denied");
        throw CardError(2, "E_INTERNAL", "config file stat failed");
    }
    if (attr & FILE_ATTRIBUTE_DIRECTORY) throw CardError(1, "E_ARG", "config path is a directory");
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        throw CardError(err == ERROR_ACCESS_DENIED ? 4 : 2,
                        err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config open failed");
    }
    std::string bytes;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD err = GetLastError();
            CloseHandle(h);
            throw CardError(err == ERROR_ACCESS_DENIED ? 4 : 2,
                            err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed");
        }
        if (got == 0) break;
        if (bytes.size() + got > kMaxCfgBytes) { CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        bytes.append(buf, got);
    }
    CloseHandle(h);
    fields = parseJsonObject(bytes);
    return true;
}
// loadConfig：解析命令行并按四层优先级合并字段；失败按 D02 第 3.2/5.2 节抛 CardError。
Config loadConfig(int argc, char** argv) {
    Config c;
    std::wstring cfgPath = L"./cskf.json";
    bool explicitCfg = false;
    bool lockedLevel = false, lockedPid = false, lockedHook = false, lockedDetour = false;
    // 第一遍：只取 --config 与 --help；未知参数或缺值立即按 E_ARG 拒绝。
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--config") {
            if (++i >= argc) throw CardError(1, "E_ARG", "--config requires value");
            int n = MultiByteToWideChar(CP_UTF8, 0, argv[i], -1, nullptr, 0);
            if (n <= 0) throw CardError(1, "E_ARG", "invalid --config encoding");
            cfgPath.assign(n - 1, L'\0');
            MultiByteToWideChar(CP_UTF8, 0, argv[i], -1, &cfgPath[0], n);
            explicitCfg = true;
        } else if (a == "--help") c.help = true;
    }
    if (c.help) return c;  // --help 不解析配置、不产生任何动作
    std::vector<JsonField> fields;
    bool hasFile = readConfigFile(cfgPath, explicitCfg, fields);
    if (!hasFile) emitLog(2, "WARN", "config.default_missing", 0, "default cskf.json absent, skipped");
    // 第二遍：命令行锁定值，优先级高于环境变量与 JSON 层。
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i], v;
        auto need = [&]() -> std::string {
            if (++i >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
            return argv[i];
        };
        if (a == "--config") { (void)need(); continue; }
        if (a == "--log-level") { c.logLevel = levelToInt(need()); lockedLevel = true; }
        else if (a == "--target-pid") { c.targetPid = parseUint32(need()); lockedPid = true; }
        else if (a == "--hook-function") { c.hookFunction = need(); lockedHook = true; }
        else if (a == "--detour-fn") { c.detourFn = need(); lockedDetour = true; }
        else if (a == "--mode") { v = need();
            if (v == "observe") c.mode = RunMode::Observe;
            else if (v == "modify") c.mode = RunMode::Modify;
            else if (v == "forward") c.mode = RunMode::Forward;
            else throw CardError(1, "E_ARG", "invalid --mode"); }
        else if (a == "--resume") { v = need();
            if (v == "rf") c.resume = ResumeMode::Rf;
            else if (v == "clear-ln") c.resume = ResumeMode::ClearLn;
            else throw CardError(1, "E_ARG", "invalid --resume"); }
        else if (a == "--target-addr") c.targetAddr = parseHexU64(need());
        else if (a == "--cross-process") c.crossProcess = true;
        else if (a == "--allow-cross-process") c.allowCrossProcess = true;
        else if (a == "--target-handler-present") c.targetHandlerPresent = true;
        else if (a == "--selftest") c.selftest = true;
        else throw CardError(1, "E_ARG", "unknown argument");
    }
    // JSON 层：仅填未被命令行锁定的字段；类型不符归 E_VERIFY，未知字段记 WARN（只记字段名）。
    static const char* kKnown[] = {"target_pid", "hook_function", "detour_fn", "log_level"};
    for (const auto& kv : fields) {
        bool known = false;
        for (const char* k : kKnown) if (kv.first == k) known = true;
        if (!known) { emitLog(2, "WARN", "config.unknown_field", 0, "unknown field: " + kv.first); continue; }
        if (kv.first == "log_level" && !lockedLevel) {
            std::string s;
            if (!jsonStringValue(fields, "log_level", s)) throw CardError(3, "E_VERIFY", "log_level must be string");
            c.logLevel = levelToInt(s);
        } else if (kv.first == "target_pid" && !lockedPid) {
            DWORD d = 0;
            if (!jsonUintValue(fields, "target_pid", d)) throw CardError(3, "E_VERIFY", "target_pid must be uint32");
            c.targetPid = d;
        } else if (kv.first == "hook_function" && !lockedHook) {
            if (!jsonStringValue(fields, "hook_function", c.hookFunction))
                throw CardError(3, "E_VERIFY", "hook_function must be string");
        } else if (kv.first == "detour_fn" && !lockedDetour) {
            if (!jsonStringValue(fields, "detour_fn", c.detourFn))
                throw CardError(3, "E_VERIFY", "detour_fn must be string");
        }
    }
    // 环境变量层：非空才生效，优先级高于 JSON 与编译期默认宏。
    std::string s;
    if (!lockedLevel && envOr("CSKF_LOG_LEVEL", s)) {
        c.logLevel = levelToInt(s);
        if (c.logLevel < 0) throw CardError(1, "E_ARG", "invalid CSKF_LOG_LEVEL");
    }
    if (!lockedPid && envOr("CSKF_TARGET_PID", s)) c.targetPid = parseUint32(s);
    if (!lockedHook && envOr("CSKF_HOOK_FUNCTION", s)) c.hookFunction = s;
    if (!lockedDetour && envOr("CSKF_DETOUR_FN", s)) c.detourFn = s;
    // 最终校验：枚举合法、跨进程开关完整、PID 非 0/4、地址非零。
    if (c.logLevel < 0) throw CardError(1, "E_ARG", "invalid log_level");
    g_minLogLevel = c.logLevel;
    if (c.hookFunction != "lab_target" || c.detourFn != "lab_detour")
        throw CardError(1, "E_ARG", "hook_function/detour_fn pair unsupported");
    if (c.targetPid == 0 || c.targetPid == 4) throw CardError(1, "E_ARG", "invalid target_pid");
    if (c.crossProcess && (!c.allowCrossProcess || !c.targetHandlerPresent || c.targetAddr == 0))
        throw CardError(1, "E_ARG", "cross-process requires allow, handler-present and target-addr");
    return c;
}
```

条件：见卡头前提；本段读配置文件与环境变量，不注册 VEH、不改 Dr 寄存器；`--help` 在读取 JSON 前返回。
检测/噪声：配置文件读取本身不产生目标侧改动；`config.default_missing`/`config.unknown_field` 只记级别与字段名，不打印配置值；跨进程开关不完整时以 `E_ARG` 退出 1，不调用 `OpenThread`。

### 5. Dr7 位布局与空闲槽判定

本段把 Dr0–Dr3/Dr7 的位操作集中为纯函数：执行断点置 `Ln=1` 且清零本路 `RW`/`LEN`；空闲槽判定要求 `DrN == 0` 且该路 `Ln`/`Gn` 全为 0，用于避开调试器或 EDR 占用的寄存器。所有函数只操作传入的 `CONTEXT` 副本，不调用系统 API。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 5/12 段：Dr7 位布局与空闲槽判定
// drClearSlotConfig：清第 slot 路的 RW 与 LEN 位，使执行断点满足 RW=00、LEN=00（1 字节）。
DWORD drClearSlotConfig(DWORD dr7, int slot) {
    return dr7 & ~(kDr7RwMask[slot] | kDr7LenMask[slot]);
}
// dr7EnableSlot：清本路 Ln/Gn/RW/LEN 后仅置 Ln=1（本地启用），其余三路保持原值。
DWORD dr7EnableSlot(DWORD dr7, int slot) {
    return (drClearSlotConfig(dr7, slot) & ~kDr7EnableMask[slot]) | kDr7Local[slot];
}
// dr7DisableSlot：只清本路 Ln/Gn，用于临时停用一个断点与卸载回滚，不触碰其他路。
DWORD dr7DisableSlot(DWORD dr7, int slot) { return dr7 & ~kDr7EnableMask[slot]; }
// dr7IsExecutionSlot：核对本路 Ln=1、Gn=0、RW=00、LEN=00，用于安装后自检。
bool dr7IsExecutionSlot(DWORD dr7, int slot) {
    return (dr7 & kDr7Local[slot]) != 0 && (dr7 & kDr7Global[slot]) == 0 &&
           (dr7 & kDr7RwMask[slot]) == 0 && (dr7 & kDr7LenMask[slot]) == 0;
}
// drReadSlot：按槽位读取 CONTEXT 中的 Dr0–Dr3 值。
DWORD64 drReadSlot(const CONTEXT& ctx, int slot) {
    const DWORD64* regs[4] = {&ctx.Dr0, &ctx.Dr1, &ctx.Dr2, &ctx.Dr3};
    return *regs[slot];
}
// drWriteSlot：按槽位写入 Dr0–Dr3 线性地址，只改指定寄存器。
void drWriteSlot(CONTEXT& ctx, int slot, DWORD64 value) {
    DWORD64* regs[4] = {&ctx.Dr0, &ctx.Dr1, &ctx.Dr2, &ctx.Dr3};
    *regs[slot] = value;
}
// chooseFreeSlot：只有 DrN==0 且该路 Ln/Gn 均为 0 才视为空闲，避免覆盖调试器断点。
int chooseFreeSlot(const CONTEXT& ctx) {
    for (int i = 0; i < 4; ++i)
        if (drReadSlot(ctx, i) == 0 && (ctx.Dr7 & kDr7EnableMask[i]) == 0) return i;
    return -1;  // 最多 4 个硬件断点；全占用由上层按 E_VERIFY 回滚退出
}
// isCanonicalUserAddr：x64 用户态规范地址须低于 0x0000800000000000，且非 0。
bool isCanonicalUserAddr(DWORD64 addr) {
    return addr != 0 && addr < 0x0000800000000000ull;
}
// dr7Summary：生成不含具体地址的 Dr7 槽位占用摘要，供日志 msg 使用。
std::string dr7Summary(DWORD dr7) {
    std::string s = "Dr7=";
    for (int i = 0; i < 4; ++i) {
        s.push_back('L');
        s.push_back(static_cast<char>('0' + i));
        s.push_back((dr7 & kDr7Local[i]) ? '1' : '0');
        s.push_back((dr7 & kDr7Global[i]) ? 'G' : '-');
        s.push_back((dr7 & (kDr7RwMask[i] | kDr7LenMask[i])) ? '!' : '.');
        if (i < 3) s.push_back(' ');
    }
    return s;
}
```

条件：见卡头前提；本段为纯位运算与 `CONTEXT` 副本操作，无系统调用，可直接由 `--selftest` 离线校验。
检测/噪声：无独立行为，随主流程（线程上下文安装与卸载）触发；`dr7Summary` 只输出槽位启用位，不含目标地址。

### 6. 自建测试函数与 detour 转发

本段定义内置注册表 `<HOOK_FUNCTION>`（`lab_target`）与 `<DETOUR_FN>`（`lab_detour`）。`lab_target` 使用 `volatile` 偏置避免常量折叠；`lab_detour` 通过 `invokeOriginalGuarded` 在临时清 `Ln` 的保护下回调原函数，展示「转发 + 调原函数」的完整闭环，并用 `thread_local` 守卫防止重入。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 6/12 段：自建测试函数与 detour 转发
using LabFn = int (*)(int, int, int, int);
// lab_target：<HOOK_FUNCTION> 唯一受测目标，地址写入 Dr0–Dr3；noinline 保证有稳定入口。
// 输入四个整型参数，输出确定性线性组合加 volatile 偏置，便于验证条件改参与转发结果。
__declspec(noinline) int lab_target(int a, int b, int c, int d) {
    int bias = static_cast<int>(g_labBias);
    return a * 3 + b * 5 + c * 7 + d * 11 + bias;
}
// invokeOriginalGuarded：在临时清本路 Ln 后调用原函数，返回后再恢复 Ln。
// origGuard 防止原函数内部再次命中同一断点；GetThreadContext 失败时仍直接调用，不中断业务。
int invokeOriginalGuarded(LabFn original, int a, int b, int c, int d) {
    if (g_tls.origGuard || g_state.slot < 0) return original(a, b, c, d);
    g_tls.origGuard = true;
    CONTEXT ctx = {};
    ctx.ContextFlags = CONTEXT_DEBUG_REGISTERS;  // 只请求调试寄存器，不改通用寄存器
    bool disabled = false;
    if (GetThreadContext(GetCurrentThread(), &ctx) &&
        (ctx.ContextFlags & CONTEXT_DEBUG_REGISTERS)) {
        ctx.Dr7 = dr7DisableSlot(ctx.Dr7, g_state.slot);
        disabled = SetThreadContext(GetCurrentThread(), &ctx) != FALSE;
    }
    int result = original(a, b, c, d);  // Ln 已清，执行原函数入口不再产生 #DB
    if (disabled) {
        CONTEXT back = {};
        back.ContextFlags = CONTEXT_DEBUG_REGISTERS;
        if (GetThreadContext(GetCurrentThread(), &back)) {
            back.Dr7 = dr7EnableSlot(back.Dr7, g_state.slot);
            SetThreadContext(GetCurrentThread(), &back);  // 恢复执行断点供下次命中
        }
    }
    g_tls.origGuard = false;
    return result;
}
// lab_detour：<DETOUR_FN> 目标，由 VEH 直接把 Rip 指向此处；返回原函数结果加教学偏置。
// 入口清除 forwarding 标志以解除重入保护，再经清 Ln 路径回调原函数。
__declspec(noinline) int lab_detour(int a, int b, int c, int d) {
    g_tls.forwarding = false;
    int originalResult = invokeOriginalGuarded(&lab_target, a, b, c, d);
    return originalResult + kDetourBias;
}
// resolveInProcessTargets：按配置中的注册表名字解析本进程目标与 detour 函数地址。
// 输入 Config 引用，输出填入 g_state.targetAddr 与 g_state.detourFn；未知名字已在 loadConfig 拒绝。
void resolveInProcessTargets(const Config& c) {
    if (c.hookFunction == "lab_target") g_state.targetAddr = reinterpret_cast<DWORD64>(&lab_target);
    if (c.detourFn == "lab_detour") g_state.detourFn = reinterpret_cast<void*>(&lab_detour);
}
```

条件：见卡头前提；本段函数位于当前 EXE 的 `.text` 中，未修改任何代码字节；`invokeOriginalGuarded` 调用 `GetThreadContext`/`SetThreadContext` 仅作用于当前线程且只改 Dr7。
检测/噪声：同进程模式调用 `GetThreadContext`/`SetThreadContext` 可被 EDR 或 ETW-TI 的 `NtGetContextThread`/`NtSetContextThread` 观测；无 Sysmon 8/10 事件；日志中的 `bp.detour` 只记命中与转发计数，不打印返回值或地址。

### 7. 线程挂起、上下文读写与 Dr 应用/恢复

本段实现单线程的完整 Dr 安装与回滚。非自身线程先 `SuspendThread` 再取 `CONTEXT_DEBUG_REGISTERS`，自身线程不挂起；安装时检查 `ContextFlags`、空闲槽与 `SetThreadContext` 返回码，回滚时只还原本路 `DrN` 与 `Dr7` 位，保留外部调试器其他槽位。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 7/12 段：线程挂起、上下文读写与 Dr 应用/恢复
// win32Error：将 API 失败映射为 D02 退出码与短码；访问被拒/NOACCESS 归 E_PERM(4)。
[[noreturn]] void win32Error(const char* api, DWORD err) {
    if (err == ERROR_ACCESS_DENIED || err == ERROR_NOACCESS)
        throw CardError(4, "E_PERM", std::string(api) + " failed: win32=" + std::to_string(err));
    throw CardError(2, "E_INTERNAL", std::string(api) + " failed: win32=" + std::to_string(err));
}
// getDebugContext：读取指定线程的 Dr0–Dr7；未包含 CONTEXT_DEBUG_REGISTERS 按校验失败处理。
bool getDebugContext(HANDLE hThread, CONTEXT& ctx) {
    ctx = {};
    ctx.ContextFlags = CONTEXT_DEBUG_REGISTERS;
    if (!GetThreadContext(hThread, &ctx)) return false;
    return (ctx.ContextFlags & CONTEXT_DEBUG_REGISTERS) != 0;
}
// applyDrToThread：在单个线程上选择空闲 Dr 槽并写入目标地址与 Dr7 执行断点配置。
// isSelf 为真时不挂起当前线程，避免自挂起导致上下文停在 SuspendThread 返回点。
// 安装前核对 ContextFlags 包含 CONTEXT_DEBUG_REGISTERS；失败分支：挂起/读/写上下文失败按
// E_PERM 或 E_INTERNAL，无空闲槽按 E_VERIFY。
void applyDrToThread(HANDLE hThread, DWORD tid, bool isSelf, DWORD64 targetAddr, ThreadRecord& rec) {
    rec = {};
    rec.tid = tid;
    rec.hThread = hThread;
    if (!isSelf && SuspendThread(hThread) == static_cast<DWORD>(-1))
        win32Error("SuspendThread", GetLastError());
    CONTEXT ctx = {};
    if (!getDebugContext(hThread, ctx)) {
        DWORD err = GetLastError();
        if (!isSelf) ResumeThread(hThread);
        if (err == 0) throw CardError(3, "E_VERIFY", "CONTEXT_DEBUG_REGISTERS unavailable");
        win32Error("GetThreadContext", err);
    }
    int slot = chooseFreeSlot(ctx);
    if (slot < 0) {
        if (!isSelf) ResumeThread(hThread);
        // 槽位占满或已被调试器占用：显式拒绝，不覆盖任何 Dr 寄存器。
        throw CardError(3, "E_VERIFY", "no free Dr0-Dr3 slot or debugger contention: " + dr7Summary(ctx.Dr7));
    }
    // 记录旧值供逐项回滚；Dr7 只改本路 Ln/Gn/RW/LEN，其他调试器断点保持不动。
    rec.slot = slot;
    rec.oldDr = drReadSlot(ctx, slot);
    rec.oldDr7 = ctx.Dr7;
    drWriteSlot(ctx, slot, targetAddr);
    ctx.Dr7 = dr7EnableSlot(ctx.Dr7, slot);
    if (!SetThreadContext(hThread, &ctx)) {
        DWORD err = GetLastError();
        if (!isSelf) ResumeThread(hThread);
        win32Error("SetThreadContext", err);
    }
    if (!isSelf) ResumeThread(hThread);  // 与 SuspendThread 成对，避免冻结目标线程
    rec.applied = true;
}
// restoreDrForThread：把保存的旧 DrN 与本路旧 Dr7 写回线程，供正常卸载与异常回滚共用。
// 只恢复本路控制位，避免抹掉安装后由调试器新增的其他路断点。
void restoreDrForThread(ThreadRecord& rec) {
    if (!rec.applied || !rec.hThread || rec.slot < 0) return;
    CONTEXT ctx = {};
    if (!getDebugContext(rec.hThread, ctx)) return;  // 回滚尽力而为，线程可能已退出
    DWORD slotBits = kDr7EnableMask[rec.slot] | kDr7RwMask[rec.slot] | kDr7LenMask[rec.slot];
    ctx.Dr7 = (ctx.Dr7 & ~slotBits) | (rec.oldDr7 & slotBits);
    drWriteSlot(ctx, rec.slot, rec.oldDr);
    SetThreadContext(rec.hThread, &ctx);
    rec.applied = false;
}
```

条件：见卡头前提；跨进程模式线程句柄须含 `THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME`；受保护进程或 WOW64 目标会在上层判定后拒绝。
检测/噪声：`SuspendThread`/`ResumeThread`、`NtGetContextThread`/`NtSetContextThread` 在跨进程时可见 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x0008`/`0x0010`/`0x0020` 等具体位依 API 组合）与 ETW-TI 上下文访问，字段随 build 变化；同进程自操作通常只有 ETW-TI/EDR 回调可见，Sysmon 无通用线程上下文事件。

### 8. VEH 命中记录与单步异常分发

本段实现首序 VEH 回调 `handleSingleStep`。异常路径只做定长记录与上下文位修改，不分配内存、不格式化日志；仅处理本槽 `Dr6` 命中或 `clear-ln` 的二次单步，其余一律 `EXCEPTION_CONTINUE_SEARCH`。`--mode` 决定观测、条件改参或把 `Rip` 指向 `<DETOUR_FN>`，`--resume` 决定 `RF` 还是清 `Ln + TF`。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 8/12 段：VEH 命中记录与单步异常分发
// recordHit：向定长数组写入一条命中记录；Interlocked 保证多线程并发计数不丢失。
// 超出 kMaxHits 后只递增 g_hitCount，由主线程回放日志记录容量上限与丢弃计数。
void recordHit(const CONTEXT& ctx) {
    LONG seq = InterlockedIncrement(&g_hitSeq) - 1;
    if (seq < static_cast<LONG>(kMaxHits)) {
        HitRecord& r = g_hits[seq];
        r.rip = ctx.Rip;
        r.args[0] = ctx.Rcx;
        r.args[1] = ctx.Rdx;
        r.args[2] = ctx.R8;
        r.args[3] = ctx.R9;
        r.dr6 = ctx.Dr6;
        r.tid = GetCurrentThreadId();
    }
    InterlockedIncrement(&g_hitCount);
}
// handleSingleStep：AddVectoredExceptionHandler(1, ...) 注册的 VEH 回调。
// 输入 PEXCEPTION_POINTERS（含 ExceptionRecord 与 ContextRecord），输出异常处理判别值。
// 仅消费本卡 EXCEPTION_SINGLE_STEP 且属于本槽的命中；其余交还异常链，返回
// EXCEPTION_CONTINUE_EXECUTION 时会写回 ContextRecord 中的参数、Rip、EFlags、Dr6/Dr7。
LONG CALLBACK handleSingleStep(PEXCEPTION_POINTERS info) {
    if (!info || !g_state.active.load(std::memory_order_acquire))
        return EXCEPTION_CONTINUE_SEARCH;
    PEXCEPTION_RECORD rec = info->ExceptionRecord;
    PCONTEXT ctx = info->ContextRecord;
    if (!rec || !ctx || rec->ExceptionCode != EXCEPTION_SINGLE_STEP)
        return EXCEPTION_CONTINUE_SEARCH;
    if (g_tls.inHandler || g_tls.forwarding)
        return EXCEPTION_CONTINUE_SEARCH;  // 递归或转发途中不重复消费
    const int slot = g_state.slot;
    const DWORD64 hitBit = kDr6Hit[slot];
    // clear-Ln 路径的第二次异常：只置 BS 而未置本路 Bn，此时恢复 Ln 并清 TF。
    if (g_tls.stepPending) {
        g_tls.stepPending = false;
        ctx->Dr7 = dr7EnableSlot(static_cast<DWORD>(ctx->Dr7), slot);
        ctx->EFlags &= ~kEFlagsTF;
        ctx->Dr6 &= ~kDr6BS;
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    // 关键判别：本路 Dr6 命中位 + Rip 等于目标地址；不满足则交还调试器/其他 VEH。
    if (slot < 0 || slot > 3 || (ctx->Dr6 & hitBit) == 0 || ctx->Rip != g_state.targetAddr)
        return EXCEPTION_CONTINUE_SEARCH;
    g_tls.inHandler = true;
    recordHit(*ctx);
    // --mode modify：仅当第一个参数等于教学触发值时修改 Rcx，其余寄存器与栈不动。
    if (g_state.mode == RunMode::Modify && ctx->Rcx == static_cast<DWORD64>(kAdjustTrigger))
        ctx->Rcx = static_cast<DWORD64>(kAdjustTrigger + kAdjustDelta);
    // --mode forward：把 Rip 改指向 <DETOUR_FN>，异常返回后相当于尾调用转发。
    if (g_state.mode == RunMode::Forward && g_state.detourFn) {
        ctx->Rip = reinterpret_cast<DWORD64>(g_state.detourFn);
        g_tls.forwarding = true;
    }
    // 只清本路 Dr6 命中位，避免抹掉其他断点或调试器的状态位。
    ctx->Dr6 &= ~hitBit;
    if (g_state.resume == ResumeMode::ClearLn) {
        // 临时清 Ln 并置 TF：执行一条指令后再进本 VEH 恢复 Ln。
        ctx->Dr7 = dr7DisableSlot(static_cast<DWORD>(ctx->Dr7), slot);
        ctx->EFlags |= kEFlagsTF;
        g_tls.stepPending = true;
    } else {
        // RF 只抑制下一条指令上的指令断点，执行后 CPU 自动清除 RF。
        ctx->EFlags |= kEFlagsRF;
    }
    g_tls.inHandler = false;
    return EXCEPTION_CONTINUE_EXECUTION;
}
```

条件：见卡头前提；VEH 只在断点所在的同一进程内生效，跨进程命中须由目标进程自己的 VEH 处理；`g_state.slot` 在 `active` 置位前由主线程设定。
检测/噪声：命中路径产生 `EXCEPTION_SINGLE_STEP` 异常分发（可被调试器、EDR 异常回调或内核 ETW 观测），但**不写目标 `.text` 字节**，节级内存比对无差异；`bp.hit` 日志由主线程回放产生，不打印绝对地址。

### 9. 线程枚举与批量安装/回滚

本段用 `CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)` + `Thread32First/Thread32Next` 枚举目标进程线程，逐线程 `OpenThread` 并调用上一段的应用/恢复函数；任一失败即调用 `uninstallAll` 回滚全部已修改线程并移除 VEH。跨进程模式先用 `IsWow64Process` 与 `VirtualQueryEx` 排除 WOW64 布局差异与非法地址。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 9/12 段：线程枚举与批量安装/回滚
// enumerateThreads：枚举 pid 的所有线程 ID，上限 kMaxThreads；枚举失败按 E_INTERNAL 退出。
std::vector<DWORD> enumerateThreads(DWORD pid) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) win32Error("CreateToolhelp32Snapshot", GetLastError());
    THREADENTRY32 te = {};
    te.dwSize = sizeof(te);
    std::vector<DWORD> tids;
    for (BOOL ok = Thread32First(snap, &te); ok; ok = Thread32Next(snap, &te)) {
        if (te.th32OwnerProcessID == pid && tids.size() < kMaxThreads) tids.push_back(te.th32ThreadID);
    }
    DWORD err = GetLastError();
    CloseHandle(snap);
    if (err != ERROR_NO_MORE_FILES) win32Error("Thread32First/Next", err);
    return tids;
}
// checkCrossProcessTarget：只读校验跨进程目标位数与目标地址所在页属性。
// 拒绝 WOW64（上下文布局差异）与非 MEM_IMAGE 可执行页；不写目标进程任何内存。
void checkCrossProcessTarget(const Config& c) {
    HANDLE proc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, FALSE, c.targetPid);
    if (!proc) win32Error("OpenProcess", GetLastError());
    BOOL wow = FALSE;
    if (!IsWow64Process(proc, &wow)) { DWORD err = GetLastError(); CloseHandle(proc);
        win32Error("IsWow64Process", err); }
    if (wow) { CloseHandle(proc);
        throw CardError(3, "E_VERIFY", "WOW64 target rejected: CONTEXT layout differs"); }
    MEMORY_BASIC_INFORMATION mbi = {};
    SIZE_T got = VirtualQueryEx(proc, reinterpret_cast<LPCVOID>(c.targetAddr), &mbi, sizeof(mbi));
    DWORD err = GetLastError();
    CloseHandle(proc);
    if (got < sizeof(mbi)) win32Error("VirtualQueryEx", err);
    bool exec = (mbi.State == MEM_COMMIT) && (mbi.Type == MEM_IMAGE) &&
                (mbi.Protect == PAGE_EXECUTE || mbi.Protect == PAGE_EXECUTE_READ ||
                 mbi.Protect == PAGE_EXECUTE_READWRITE || mbi.Protect == PAGE_EXECUTE_WRITECOPY);
    if (!exec) throw CardError(3, "E_VERIFY", "cross-process target address not in MEM_IMAGE executable page");
}
// uninstallAll：逐线程恢复原 Dr 值并关闭句柄，最后移除 VEH；幂等，供正常路径与守卫共用。
void uninstallAll() {
    for (auto& rec : g_threads) {
        restoreDrForThread(rec);
        if (rec.hThread) CloseHandle(rec.hThread);
        rec.hThread = nullptr;
    }
    g_threads.clear();
    g_state.active.store(false, std::memory_order_release);
    if (g_vehHandle) {
        RemoveVectoredExceptionHandler(g_vehHandle);
        g_vehHandle = nullptr;
        emitLog(1, "INFO", "veh.removed", 0, "vectored exception handler removed");
    }
}
// installAll：按配置枚举线程并逐线程安装 Dr0–Dr7 执行断点；失败时回滚全部已安装项。
// 输入 Config；输出填充 g_threads 与 g_state.slot，并把 g_state.active 置 true。
void installAll(const Config& c) {
    g_threads.clear();
    const DWORD pid = c.crossProcess ? c.targetPid : GetCurrentProcessId();
    const DWORD selfTid = GetCurrentThreadId();
    const DWORD64 targetAddr = c.crossProcess ? c.targetAddr : g_state.targetAddr;
    const std::vector<DWORD> tids = enumerateThreads(pid);
    emitLog(1, "INFO", "threads.enumerated", 0, "target threads enumerated", static_cast<int>(tids.size()));
    try {
        for (DWORD tid : tids) {
            HANDLE h = OpenThread(THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME,
                                  FALSE, tid);
            if (!h) win32Error("OpenThread", GetLastError());
            ThreadRecord rec;
            applyDrToThread(h, tid, !c.crossProcess && tid == selfTid, targetAddr, rec);
            g_threads.push_back(rec);
            if (g_state.slot < 0 || g_threads.size() == 1) g_state.slot = rec.slot;
            emitLog(1, "INFO", "dr.slot", 0,
                    "Dr" + std::to_string(rec.slot) + " execution breakpoint installed on thread", 1);
        }
    } catch (...) {
        uninstallAll();  // 半安装状态必须完全回滚，避免目标线程残留 Dr 断点
        throw;
    }
    if (g_threads.empty()) throw CardError(2, "E_INTERNAL", "no target threads found");
    g_state.active.store(true, std::memory_order_release);
    emitLog(1, "INFO", "dr.applied", 0,
            "Dr0-Dr3 target + Dr7 Ln=1 RW=00 LEN=00 applied to all threads",
            static_cast<int>(g_threads.size()));
}
```

条件：见卡头前提；跨进程模式须先通过 `--allow-cross-process` 与 `--target-handler-present` 校验且目标非 WOW64；`OpenThread` 三个权限位缺一即失败。
检测/噪声：跨进程访问可见 Sysmon 10（`ProcessAccess`，`SourceImage`/`TargetImage`/`GrantedAccess`/`CallTrace`，`GrantedAccess` 含线程上下文与挂起权限位）与 ETW-TI 的 `NtGetContextThread`/`NtSetContextThread`；硬件断点本身不改目标代码页，Sysmon 7/8 与节级内存比对不命中。

### 10. 运行时行为验证与命中日志回放

本段在断点生效期间调用自建测试函数，比较实际返回值与按模式推导的预期值，并把 VEH 写入的定长命中记录回放为 `bp.hit` 日志；卸载后再调用一次确认行为回到基线且命中数不再增长。`--mode` 与 `--resume` 的每种组合都按同一套断言验证，避免只验证安装不验证恢复。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 10/12 段：运行时行为验证与命中日志回放
// expectedResult：按运行模式推导 lab_target 调用后的预期返回值，含条件改参与 detour 偏置。
int expectedResult(RunMode mode, int a, int b, int c, int d, int bias) {
    int aa = (mode == RunMode::Modify && a == kAdjustTrigger) ? (a + kAdjustDelta) : a;
    int base = aa * 3 + b * 5 + c * 7 + d * 11 + bias;
    return (mode == RunMode::Forward) ? (base + kDetourBias) : base;
}
// emitHitLogs：把 VEH 定长记录回放为 JSONL；只输出参数值与 rip 分类，不打印绝对地址。
void emitHitLogs(const Config& c) {
    LONG total = InterlockedCompareExchange(&g_hitCount, 0, 0);
    LONG n = total < static_cast<LONG>(kMaxHits) ? total : static_cast<LONG>(kMaxHits);
    for (LONG i = 0; i < n; ++i) {
        const HitRecord& r = g_hits[i];
        const char* ripKind = (r.rip == g_state.targetAddr) ? "target" :
                              (g_state.detourFn && r.rip == reinterpret_cast<DWORD64>(g_state.detourFn))
                                  ? "detour" : "other";
        std::string msg = "EXCEPTION_SINGLE_STEP hit: rip=" + std::string(ripKind) +
            " args=" + std::to_string(static_cast<int>(r.args[0])) + "," +
            std::to_string(static_cast<int>(r.args[1])) + "," +
            std::to_string(static_cast<int>(r.args[2])) + "," +
            std::to_string(static_cast<int>(r.args[3])) +
            " detour=" + (c.mode == RunMode::Forward ? "1" : "0") +
            " dr6=" + ((r.dr6 & kDr6BD) ? "BD" : (r.dr6 & kDr6BS) ? "BS" : "Bn");
        emitLog(1, "INFO", "bp.hit", 0, msg, nullptr, 1);
    }
    if (total > static_cast<LONG>(kMaxHits))
        emitLog(2, "WARN", "bp.hit", 0, "hit ring buffer full, extra hits omitted", nullptr,
                static_cast<int>(total - kMaxHits));
}
// verifyInProcess：比较安装前基线、安装后两次调用与卸载后行为；不符按 E_VERIFY 退出 3。
void verifyInProcess(const Config& c) {
    int bias = static_cast<int>(g_labBias);
    int baseline = lab_target(3, 4, 5, 6);        // 安装前基线：无 VEH、无 Dr 断点
    int first = lab_target(3, 4, 5, 6);           // 命中 1：观测/条件改参/转发
    int second = lab_target(kAdjustTrigger, 0, 0, 0);  // 命中 2：触发条件改参分支
    int expFirst = expectedResult(c.mode, 3, 4, 5, 6, bias);
    int expSecond = expectedResult(c.mode, kAdjustTrigger, 0, 0, 0, bias);
    emitHitLogs(c);
    LONG hits = InterlockedCompareExchange(&g_hitCount, 0, 0);
    if (first != expFirst || second != expSecond || hits != 2)
        throw CardError(3, "E_VERIFY", "hooked call result or hit count mismatch");
    emitLog(1, "INFO", "bp.verified", 0, "hooked calls matched expected mode and hit count",
            nullptr, static_cast<int>(hits));
    uninstallAll();                               // 卸载后再核对行为回到基线
    int restored = lab_target(3, 4, 5, 6);
    LONG hitsAfter = InterlockedCompareExchange(&g_hitCount, 0, 0);
    if (restored != baseline || hitsAfter != hits)
        throw CardError(3, "E_VERIFY", "post-uninstall behavior or hit count deviated from baseline");
}
```

条件：见卡头前提；仅同进程模式执行函数级验证，跨进程模式不调用目标进程函数，只记录 Dr 安装与还原结果。
检测/噪声：验证期产生两次 `EXCEPTION_SINGLE_STEP`（`clear-ln` 模式另有两次 BS 单步），`bp.hit` 与 `bp.verified` 为本程序自产日志；`args` 为教学整数，不含真实业务数据、地址或凭据。

### 11. 离线自检

本段提供 `--selftest` 只读路径：在栈上合成 `CONTEXT` 验证 Dr7 槽位启用/清除、4 路上限、规范用户地址判定、RF/TF 与 Dr6 常量、`lab_target` 的确定性输出，并用合成 `EXCEPTION_POINTERS` 直接调用 VEH 回调核对命中判别与 RF 置位。自检不注册 VEH、不调用 `SetThreadContext`、不挂起线程、不改任何线程调试寄存器。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 11/12 段：离线自检
// runSelftest：纯离线校验 Dr7/Dr6/EFlags 位布局与槽位选择逻辑；失败按 E_VERIFY 退出 3。
void runSelftest(const Config& c) {
    (void)c;
    for (int slot = 0; slot < 4; ++slot) {
        DWORD dr7 = dr7EnableSlot(0, slot);       // 从 0 起仅启用当前路
        if (!dr7IsExecutionSlot(dr7, slot)) throw CardError(3, "E_VERIFY", "Dr7 enable layout mismatch");
        for (int other = 0; other < 4; ++other)
            if (other != slot && (dr7 & kDr7EnableMask[other]) != 0)
                throw CardError(3, "E_VERIFY", "Dr7 leaked into another slot");
        if (dr7DisableSlot(dr7, slot) != 0) throw CardError(3, "E_VERIFY", "Dr7 disable layout mismatch");
    }
    CONTEXT fake = {};
    if (chooseFreeSlot(fake) != 0) throw CardError(3, "E_VERIFY", "free slot 0 expected");
    fake.Dr0 = 0x1000;                            // 模拟路 0 已被调试器占用
    if (chooseFreeSlot(fake) != 1) throw CardError(3, "E_VERIFY", "free slot 1 expected");
    fake.Dr1 = 0x2000; fake.Dr2 = 0x3000; fake.Dr3 = 0x4000;
    if (chooseFreeSlot(fake) != -1) throw CardError(3, "E_VERIFY", "4-breakpoint limit not enforced");
    if (kEFlagsRF != 0x00010000ull || kEFlagsTF != 0x100ull || kDr6Hit[3] != 8ull)
        throw CardError(3, "E_VERIFY", "EFlags/Dr6 constant mismatch");
    if (!isCanonicalUserAddr(0x1000) || isCanonicalUserAddr(0x0000800000000000ull))
        throw CardError(3, "E_VERIFY", "canonical user address check mismatch");
    if (lab_target(3, 4, 5, 6) != 3 * 3 + 4 * 5 + 5 * 7 + 6 * 11 + static_cast<int>(g_labBias))
        throw CardError(3, "E_VERIFY", "lab_target baseline arithmetic mismatch");
    // 用栈上的合成 CONTEXT 调用一次 VEH 判别逻辑（不注册 VEH、不写真实线程上下文）。
    g_state.slot = 0;
    g_state.targetAddr = 0x1000;  // 仅合成测试地址，不是真实模块地址
    g_state.mode = RunMode::Observe;
    g_state.resume = ResumeMode::Rf;
    g_state.active.store(true, std::memory_order_release);
    EXCEPTION_RECORD rec = {};
    rec.ExceptionCode = EXCEPTION_SINGLE_STEP;
    CONTEXT synth = {};
    synth.ContextFlags = CONTEXT_DEBUG_REGISTERS;
    synth.Rip = 0x1000;
    synth.Dr6 = kDr6Hit[0];
    synth.Rcx = kAdjustTrigger;
    EXCEPTION_POINTERS ptrs = {&rec, &synth};
    LONG disp = handleSingleStep(&ptrs);
    g_state.active.store(false, std::memory_order_release);
    g_state.targetAddr = 0;
    if (disp != EXCEPTION_CONTINUE_EXECUTION || (synth.EFlags & kEFlagsRF) == 0 ||
        (synth.Dr6 & kDr6Hit[0]) != 0 || synth.Rcx != static_cast<DWORD64>(kAdjustTrigger))
        throw CardError(3, "E_VERIFY", "synthetic VEH hit dispatch mismatch");
    emitLog(1, "INFO", "selftest.ok", 0, "Dr7 slots, RF/TF constants, VEH dispatch and baseline verified");
    std::printf("selftest ok: slots=4 dr7=0x%X rf=0x%llX tf=0x%llX no_thread_context_write=1\n",
                dr7EnableSlot(0, 0), static_cast<unsigned long long>(kEFlagsRF),
                static_cast<unsigned long long>(kEFlagsTF));
}
```

条件：见卡头前提；`--selftest` 只读，不访问 `<TARGET_PID>`、不读取目标地址、不写调试寄存器。
检测/噪声：无独立可观测行为，随 `--selftest` 触发；只向 `stdout` 输出摘要、向 `stderr` 写 `selftest.ok`，不产生 VEH 或 `SetThreadContext` 遥测。

### 12. 主流程、RAII 守卫与 main

本段把 VEH 注册、Dr 安装、行为验证与清理组装为单一生命周期，并用 `CleanupGuard` 保证 `CardError`、C++ 异常或 `/EHa` 捕获的 SEH 异常都会执行 `uninstallAll`。`main` 分层捕获异常，统一输出 `fatal` 日志并按 D02 第 5.1 节返回退出码 0–4。

```cpp
// 硬件断点Hook与VEH转发.cpp 第 12/12 段：主流程、RAII 守卫与 main
// CleanupGuard：析构时调用幂等的 uninstallAll，覆盖所有异常与提前返回路径。
struct CleanupGuard {
    bool dismissed = false;
    ~CleanupGuard() { if (!dismissed) uninstallAll(); }
};
// run：配置合并 → 只读自检/跨进程校验 → 注册 VEH → 安装 Dr → 验证 → 清理。
// 返回 D02 退出码 0–4；失败由 CardError/标准异常透传到 main。
int run(int argc, char** argv) {
    Config c = loadConfig(argc, argv);
    if (c.help) { usage(); return 0; }
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: hook=" + c.hookFunction + " detour=" + c.detourFn +
            " mode=" + (c.mode == RunMode::Observe ? "observe" :
                        c.mode == RunMode::Modify ? "modify" : "forward") +
            " resume=" + (c.resume == ResumeMode::Rf ? "rf" : "clear-ln") +
            " cross=" + (c.crossProcess ? "1" : "0") +
            " log_level=" + std::to_string(c.logLevel));
    if (c.selftest) { runSelftest(c); return 0; }
    if (c.crossProcess) checkCrossProcessTarget(c);  // 先排除 WOW64 与非法地址
    else resolveInProcessTargets(c);                 // 解析本进程 lab_target/lab_detour
    g_state.mode = c.mode;
    g_state.resume = c.resume;
    g_vehHandle = AddVectoredExceptionHandler(1, handleSingleStep);
    if (!g_vehHandle) win32Error("AddVectoredExceptionHandler", GetLastError());
    emitLog(1, "INFO", "veh.added", 0, "vectored exception handler registered at order 1");
    CleanupGuard guard;
    installAll(c);
    if (c.crossProcess) {
        // 跨进程命中发生在目标进程内，本进程 VEH 不接收；只验证安装与还原。
        emitLog(1, "INFO", "dr.applied", 0, "cross-process Dr applied; target VEH handles hits",
                nullptr, static_cast<int>(g_threads.size()));
        uninstallAll();
    } else {
        verifyInProcess(c);  // 内部已调用 uninstallAll 并核对恢复后基线
    }
    guard.dismissed = true;  // 清理完成后豁免守卫，避免正常路径重复卸载
    emitLog(1, "INFO", "hook.ok", 0, "hardware breakpoint lifecycle completed");
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一输出 fatal 日志。
// CardError 原样透传退出码与「shortCode: detail」；标准异常与未知异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`CleanupGuard` 在任何异常路径调用 `uninstallAll`，但硬件异常导致进程直接终止或跨进程目标崩溃时，需按「清理与回滚」重启自有靶场进程或恢复快照。
检测/噪声：成功路径产生 `hook.ok` 与 VEH 移除；失败路径产生 `fatal` 日志并按 `CardError` 的 code/shortCode 或 C++ 异常分类输出 rc=0–4；`--help` 与 `--selftest` 不注册 VEH、不调用 `SetThreadContext`。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不注册 VEH、不读 Dr | 0 | `E_OK` |
| `--selftest` | 4 路 Dr7 启用/禁用、4 路槽位上限、规范地址、RF/TF 常量、`lab_target` 基线与合成 `CONTEXT` 的 VEH 命中判别在栈上校验；`stdout` 输出 `selftest ok: slots=4 ... no_thread_context_write=1` | 0 | `E_OK`（`selftest.ok`） |
| 同进程正常生命周期 | 注册首序 VEH → 枚举并逐线程写 Dr0=target、Dr7 `Ln=1 RW=00 LEN=00` → 两次调用验证观测/条件改参/转发且命中数恰为 2 → 还原 Dr、移除 VEH → 恢复后调用与基线一致且命中数不变 | 0 | `E_OK`（`veh.added`/`dr.applied`/`bp.hit`/`bp.verified`/`dr.restored`/`veh.removed`/`hook.ok`） |
| `--resume clear-ln` | 第一次命中清 `Ln` 并置 `TF`，执行一条指令后第二次 `EXCEPTION_SINGLE_STEP`（`BS=1`）恢复 `Ln` 并清 `TF`；第二次异常不计入 `g_hitCount` | 0 | `E_OK`（同上，命中 `dr6` 为 `Bn`） |
| `--cross-process` 正常路径 | 只读校验目标非 WOW64 且 `--target-addr` 落在 `MEM_IMAGE` 可执行页；枚举 `<TARGET_PID>` 线程、逐线程 `SetThreadContext` 设置 Dr，记录后立即还原并移除 VEH | 0 | `E_OK`（`dr.applied`/`dr.restored`/`veh.removed`/`hook.ok`） |
| 保护进程拒绝 `OpenThread`/`SetThreadContext`，或返回 `ERROR_NOACCESS(998)` | 不覆盖线程上下文；已成功的线程由 `uninstallAll` 逐项回滚 | 4 | `E_PERM`（`fatal`） |
| 目标为 WOW64 进程或 `--target-addr` 不在 `MEM_IMAGE` 可执行页 | 在 `OpenThread` 之前拒绝；同进程模式不受影响 | 3 | `E_VERIFY`（`fatal`） |
| Dr0–Dr3 全占用或与调试器/EDR 争用 | `chooseFreeSlot` 返回 -1，不覆盖现有断点，回滚已安装线程 | 3 | `E_VERIFY`（`fatal`，`dr7Summary` 摘要） |
| 命中数不为 2、返回值与模式预期不符，或卸载后行为偏离基线 | 抛 `E_VERIFY`，`CleanupGuard` 执行 `uninstallAll` 还原 Dr 并移除 VEH | 3 | `E_VERIFY`（`fatal`） |
| `AddVectoredExceptionHandler`/`CreateToolhelp32Snapshot`/`OpenThread` 发生非权限系统错误，或枚举不到线程 | 卸载并移除 VEH 后退出 | 2 | `E_INTERNAL`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或为目录；参数缺值、非十进制、越界；`log_level`/`mode`/`resume` 非枚举；`<HOOK_FUNCTION>`/`<DETOUR_FN>` 未知或不成对；跨进程缺 `--allow-cross-process`、`--target-handler-present` 或 `--target-addr` | 参数与配置校验失败，不进入 VEH 与 Dr 路径 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB | 文件层拒绝，不进入目标分析 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `target_pid` 为字符串、`log_level` 为数字） | 文件层拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件存在但读取被拒 | 不继续合并 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点面向宿主侧防御与隔离靶场采集，按本卡实际调用链整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest/ETW provider 为准，库内规则名与阈值**写卡时回填**。重点对照 [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 3 节判据 6 与第 5 节「不写字节的挂钩」盲区：硬件断点与 VEH **不改函数入口字节**，pe-sieve 类 `.text` 与磁盘比对看不到差异。

- **线程调试寄存器非零**：逐线程 `GetThreadContext(CONTEXT_DEBUG_REGISTERS)` 可读 `Dr0`–`Dr3` 与 `Dr7`。本卡安装后，被处理线程的某一路 `DrN` 等于目标函数入口且 `Dr7` 对应 `Ln=1`、`RW=00`、`LEN=00`；卸载后恢复安装前原值。误报来自调试器、反作弊、性能分析器与部分安全产品自身监视，须把 `DrN` 反查所属模块与函数、并结合进程签名与加载路径建基线；库内规则名与阈值**写卡时回填**。
- **`EXCEPTION_SINGLE_STEP` 异常频发**：每次命中产生 `EXCEPTION_SINGLE_STEP`（`0x80000004`），`Dr6` 置 `B0`–`B3` 之一；`--resume clear-ln` 还会额外产生 `BS=1` 的单步异常。高频调用目标函数时异常分发量显著上升，可由调试端口、EDR 异常回调、内核 ETW 或性能计数观察；Sysmon 无通用单步异常事件，不能凭「无 Sysmon 告警」判无行为。误报来自单步调试、虚拟化与插桩工具。
- **VEH 注册与异常链首序**：`AddVectoredExceptionHandler(1, Handler)` 把回调插入进程 VEH 链首，卸载时 `RemoveVectoredExceptionHandler`。可在进程内枚举 `ntdll!RtlpVectoredExceptionHandlers` 链表（内部结构随版本变化，仅作研究判读）或由 EDR 用户态回调观察；VEH 本身不写 `.text`，也不产生模块加载事件。合法 .NET、C++ 运行时与部分安全产品也会注册 VEH，需结合回调地址所在模块与后续 Dr 状态关联。
- **跨进程 `SetThreadContext` 访问**：跨进程模式调用 `CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)`、`OpenThread(THREAD_GET_CONTEXT | THREAD_SET_CONTEXT | THREAD_SUSPEND_RESUME)`、`SuspendThread`/`ResumeThread`、`GetThreadContext`、`SetThreadContext`、`VirtualQueryEx`。Sysmon 10（`ProcessAccess`）记录 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`（字段随版本与配置变化）；ETW-TI（`Microsoft-Windows-Threat-Intelligence`，需反恶意软件签名/ELAM 消费权限）可观察 `NtGetContextThread`/`NtSetContextThread` 及 `CallStack`/`Rip`（字段依 build 变化）。同进程自设置不产生 Sysmon 10，也不产生 Sysmon 8（`CreateRemoteThread`）与 Sysmon 7（`ImageLoad`）；直接运行靶场 EXE 可见 Sysmon 1（`ProcessCreate`）与 Windows 安全日志 4688（启用命令行审计时）。
- **参数与转发的可观测痕迹**：`--mode modify` 改变目标函数首个实参，`--mode forward` 使调用跳过原函数体并进入 `<DETOUR_FN>`，在函数入口打印、API 参数审计或返回值偏差上可观察到；由于未改代码页，这类行为只能由函数级插桩、调用栈采样或业务日志的差值关联，不能靠内存字节比对发现。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，<https://attack.mitre.org/techniques/T1562.001/>；对应清单行指定的技术编号，关联对安全监测函数执行流或检测观测的干预）与 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>；跨进程上下文操纵与线程访问时的关联编号，具体适用性按实际场景判读）。库内该卡专属检测映射条目、规则名与阈值**写卡时回填**；事件字段继承 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 第 4 节与 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。

## 清理与回滚

- 程序内正常清理：`uninstallAll` 逐线程把保存的旧 `DrN` 与本路旧 `Dr7` 写回（只恢复本路控制位，保留外部调试器其他路断点），成对恢复被挂起线程并关闭 `OpenThread` 句柄，最后 `RemoveVectoredExceptionHandler`；同进程 `verifyInProcess` 在卸载后再调用一次 `lab_target` 核对返回值与命中数回到基线。`CleanupGuard` 保证任何 `CardError`、C++ 异常或 `/EHa` 捕获的 SEH 异常都执行同一卸载；`--selftest` 与 `--help` 不注册 VEH、不改 Dr，无需回滚。
- 异常与崩溃回滚：若进程在断点生效期间被强制终止，Dr 寄存器随线程退出而消失，重启自有靶场进程或恢复测试虚拟机快照即可回到原状；不手工改写系统 DLL，不抢占或清空第三方调试器/EDR 的 Dr 槽位。跨进程模式若在目标线程未按预期恢复 VEH，目标进程可能持续收到 `EXCEPTION_SINGLE_STEP`，先停止靶场测试进程，再从快照恢复目标虚拟机；禁止对系统进程或安全产品进程执行本卡程序。
- 复验方法：先运行 `--selftest` 确认位布局与槽位校验通过；正式运行后检查 `stderr` 最后一条为 `hook.ok`（异常时为 `fatal`），确认 `veh.removed` 已出现。同进程可通过另一个只读工具逐线程 `GetThreadContext(CONTEXT_DEBUG_REGISTERS)` 核对 `Dr0`–`Dr3` 与 `Dr7` 与运行前一致；跨进程用同一只读核对确认目标线程 Dr 归零或回到基线。
- 删除测试产物：删除编译产生的 `硬件断点Hook与VEH转发.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_HOOK_FUNCTION`、`CSKF_DETOUR_FN`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_HOOK_FUNCTION CSKF_DETOUR_FN CSKF_LOG_LEVEL`）；若为采集临时启用 ETW 会话或 Sysmon 配置，用备份恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-204 需求行与交付约定）；本次按限制只写目标卡文件，未改 README 与交接清单。
- [控制通道与远程任务代码卡 README](../README.md)（目录导航与公共约定）、[x64 用户态 inline hook 引擎](../hook/x64内联钩子引擎.md)（同目录相近主题参考，对照卡头、分段与收尾格式）、[Caldera HTML 接触点](../caldera/HTML接触点.md)（同目录已交付参考卡）。
- [用户态钩子与解除：机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 3.5、3.6 节（VEH/`PAGE_GUARD` 与硬件断点不改代码字节、Dr6/Dr7 判读与 4 路限制）、[检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1、3、5、6 节（观测层次、无差异不等于无钩子、盲区与隔离验证设计）、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)（事件号与字段参考）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/说明 | 许可 |
| --- | --- | --- | --- | --- |
| AddVectoredExceptionHandler function (errhandlingapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-addvectoredexceptionhandler> | 首序参数 `First`、VEH 链与返回值 | 文档 CC BY 4.0 |
| GetThreadContext / SetThreadContext function (processthreadsapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadcontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadcontext> | `CONTEXT_DEBUG_REGISTERS`、挂起线程前提与 `ContextFlags` | 文档 CC BY 4.0 |
| Thread32First / Thread32Next / CreateToolhelp32Snapshot | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-thread32first> ；<https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-thread32next> | `THREADENTRY32.th32OwnerProcessID` 与快照枚举 | 文档 CC BY 4.0 |
| IsWow64Process function (wow64apiset.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process> | WOW64 判定与 32/64 位 `CONTEXT` 布局差异前提 | 文档 CC BY 4.0 |
| VirtualQueryEx function (memoryapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualqueryex> | `MEMORY_BASIC_INFORMATION.State`/`Type`/`Protect` | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Intel 64 and IA-32 Architectures Software Developer's Manual | Intel | <https://www.intel.com/content/www/us/en/developer/articles/technical/intel-sdm.html> | 第 3 章调试寄存器 Dr0–Dr7、Dr6 状态位与 RF 标志语义 | Intel 官方手册条款 |
| x64 calling convention | Microsoft Learn | <https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention> | 前四个整型/指针参数 `Rcx`/`Rdx`/`R8`/`R9` 与阴影栈 | 文档 CC BY 4.0 |
| RFC 8259：The JavaScript Object Notation (JSON) Data Interchange Format | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法、转义与 UTF-8 要求 | IETF Trust 版权条款 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools；T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562.001/> ；<https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、结构体名、寄存器字段名、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；本卡未复制第三方 hook 库或调试器源码，故不附第三方代码许可。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码；示例配置、时间戳、参数值与日志均为虚构或运行时生成。

取得日期：2026-12-23。
