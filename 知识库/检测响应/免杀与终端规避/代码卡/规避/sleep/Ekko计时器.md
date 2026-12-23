# Ekko 计时器睡眠混淆（R-C2X-37）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机内运行，无需跨进程权限；`ntdll.dll` 位于 System32 且当前进程存在可改保护的 `MEM_PRIVATE` 可执行页 ｜ 动作：`VirtualQuery 基线与排除区校验 → CreateTimerQueueTimer(WT_EXECUTEINTIMERTHREAD) 回调中 RtlCaptureContext → NtContinue 上下文链驱动 VirtualProtect(RX→RW) → 可逆异或加密自有演示区 → 等待后解密并回读校验 → 逐页恢复基线保护 → DeleteTimerQueueTimer/DeleteTimerQueue；异常路径强制恢复` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-37 的完整可编译 C++17 单文件实现，源文件保存为 `Ekko计时器.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内演示 Ekko 式睡眠混淆：用 `CreateTimerQueueTimer` 的 `WT_EXECUTEINTIMERTHREAD` 回调取得计时器线程上下文（`RtlCaptureContext`），再用 6 个 `NtContinue` 上下文依次完成「改保护为 `PAGE_READWRITE` → 加密 → 睡眠等待 → 解密 → 逐页恢复基线保护 → 置完成事件」，最后逐个 `DeleteTimerQueueTimer` 并 `DeleteTimerQueue`。用途是在自有隔离靶场进程内验证**内存扫描时机**与**睡眠期页属性**，观察扫描器在「RX 明文」「RW 密文」「恢复后明文」三个窗口的差异及页保护翻转、定时器回调的遥测覆盖。

默认目标是程序自己用 `VirtualAlloc` 分配的 `MEM_PRIVATE` 可执行演示区，内容为确定性测试字节模式（非真实载荷、无恶意代码、无网络、无持久化）。`--target-base`/`--target-size` 只允许指向**本进程内**已提交的 `MEM_PRIVATE` 可执行页并须通过排除区与保护基线校验；不读取、不加密任何 `MEM_IMAGE` 模块，不跨进程操作，不加密当前映像或第三方进程内存，不提供真实恶意载荷或第三方规避部署步骤，不写真实地址、凭据与密钥。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../../项目文档/写作规范.md)。机制与观测依据 [机制与源码拆解](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 1.3、1.6、5.1、7–9 节与 [检测映射](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)；上游 Ekko 源码未归档，仅按 [来源说明：睡眠混淆与内存加密](../../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md) 记述的机制编写，未复制其代码。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **计时器回调与执行线程**。`CreateTimerQueueTimer(&hTimer, hQueue, Callback, Param, DueTime, Period, Flags)` 到期时把回调排进线程池；`WT_EXECUTEINTIMERTHREAD`（`0x20`）使回调以 **APC** 方式在计时器线程上执行，不要求目标线程可警告等待，且回调内不得做可警告等待（见归档 [CreateTimerQueueTimer 文档](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/threadpoollegacyapiset/nf-threadpoollegacyapiset-createtimerqueuetimer.md) 第 111–122、204–206 行）；`Period=0` 与 `WT_EXECUTEONLYONCE`（`0x08`）为一次性触发，系统睡眠/休眠时间不计入到期。上游 Ekko 把 `RtlCaptureContext` 直接当回调、`&CtxThread` 当参数，以 `WaitForSingleObject(hEvent, 0x32)` 的 50 ms 超时等捕获，并按 100/200/…/600 ms 固定间隔排 6 个 `NtContinue`——这是超时猜测而非同步信号，负载下会捕获失败或步骤重叠。本卡保留 `WT_EXECUTEINTIMERTHREAD` + `RtlCaptureContext` + `NtContinue` 同一上下文链，改为捕获回调显式置事件、每步确认完成后才排下一步定时器。
2. **`RtlCaptureContext` / `NtContinue` 上下文链与返回槽**。`NtContinue(PCONTEXT Context, BOOLEAN TestAlert)` 把当前线程寄存器整体替换为 `Context` 并恢复执行；把真实捕获的 `CONTEXT` 的 `Rip` 改为目标函数、`Rcx` 改为参数，`Rsp` 指向 `[Rsp]=返回地址` 的合法栈槽，即相当于以该上下文「调用」目标函数。x64 Microsoft ABI 要求函数入口 `Rsp % 16 == 8`，故本卡在捕获回调内、当前计时器线程栈低于捕获 `Rsp` 处取 16 字节对齐地址 `T`，令 `Rsp = T - 8`，把 `_ReturnAddress()`（ntdll 计时器派发器的真实返回地址）写入 `[T - 8]`，使步骤包装函数 `ret` 后与正常回调返回姿态一致地回到 ntdll。6 份 `CONTEXT` 只改 `Rip`/`Rsp`/`Rcx` 等寄存器字段；`NtContinue` 返回非 0 `NTSTATUS` 即置错误并唤醒步事件以免挂死。启用 CET 阴影栈、CFG 或 ACG 时 `NtContinue` 与手写栈槽的实际约束随构建变化，属**未核实项**，由异常路径强制恢复兜底。
3. **必须排除的区域（否则自加密崩溃）**：① **当前线程栈**——`BaseCtx`、`g_stepCtx[6]`、局部变量与返回地址在其中，加密后 `NtContinue` 读到密文 `Rip`/`Rsp` 立即崩溃，计时器线程上的返回槽 `[T-8]` 捕获后单独登记并二次校验；② **`CONTEXT` 结构本身**——上下文链的输入，加密即破坏 `Rip`/`Rsp`/`Rcx`；③ **加密密钥与描述结构**——16 字节演示异或掩码与 `SharedState`（目标基址、长度、逐页基线保护、明文摘要、已异或计数 `XoredBytes`、事件句柄）须全程明文可读，否则无法解密、无法恢复保护；④ **例程自身所在内存**——当前 EXE 映像（含 `Step*` 包装与两个回调）与 `ntdll.dll` 映像显式列入排除表，所有步骤在目标页外执行；目标区强制为 `MEM_PRIVATE`、已提交且可执行，`MEM_IMAGE` 在校验时即被拒绝。
4. **`VirtualProtect` 改保护与逐页恢复**。`VirtualProtect` 按页粒度对整区统一设保护，因此先用 `VirtualQuery` 逐页记录 `Protect` 到 `Baseline[]`，睡眠前改 `PAGE_READWRITE`（非可执行），唤醒后**按页**恢复各自基线，而非统一写回 `PAGE_EXECUTE_READWRITE`（上游 Ekko 恢复 RWX，若基线本为 RX 会多留可执行页）。任一页非 `MEM_COMMIT`/`MEM_PRIVATE`/可执行或与排除区重叠即退出 3，不改内存。
5. **可逆性、重入与强制恢复**。加密用位置相关重复异或 `byte ^= Key[(offset + i) & 15]`，同一区间调用两次即还原，非密码学保护、仅演示扫描指纹变化；掩码由 `GetTickCount64`、PID、TID、目标地址经 SplitMix64 运行时派生，源码无硬编码密钥。每 4 KiB 块后更新 `XoredBytes` 日志，异常或超时只对已异或前缀逆运算，避免半加密区二次加密；`g_busy` 用 `InterlockedCompareExchange` 保证同进程同时只跑一轮。`RecoveryGuard` 析构执行解密（按 `XoredBytes`）、逐页恢复基线、删除残留计时器与队列、关闭事件；`/EHa` 使部分 SEH 异常也能进入 `catch(...)`，但不可恢复的硬件异常或恢复路径自身失败时仍以重启自有靶场进程/恢复快照为最终回滚。
6. **`--selftest` 只读模式**。仅做四层配置合并、`VirtualQuery` 页范围校验（未指定 `--target-base` 时不分配内存，只校验大小与对齐）和排除列表核对，向 `stdout` 输出目标模式、页数与排除项数；**不调用 `VirtualProtect`/`VirtualAlloc`/`CreateTimerQueueTimer`/`RtlCaptureContext`/`NtContinue`，不写内存**。自动分配的实际基址在运行时确定，届时会再次执行完整排除区校验，重叠即退出 3。

## 配置、占位符与日志

占位符按 D02 第 2 节，只用本卡需要的项（本卡只改当前进程，不涉及 `<TARGET_PID>`；睡眠时长与目标范围属命令行专有参数，不扩展 D02 占位符表）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |

本卡自有程序选项（命令行专有）：`--selftest`（只读页范围与排除区自检）、`--sleep-ms <ms>`（S3 等待，1–300000，默认 10000）、`--target-base <0xHEX>` 与 `--target-size <bytes>`（成对指定本进程内已有 `MEM_PRIVATE` 可执行区，页对齐、4096–16777216 字节）、`--demo-size <bytes>`（自动分配演示区，4096–1048576，默认 4096）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；`log_level` 类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举或数值越界退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记合并后的日志级别与模式标记，不打印配置内容、目标字节、密钥或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ekkosleep`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`region.allocated`、`region.verified`、`exclusion.checked`、`capture.scheduled`、`capture.ok`、`protect.rw`、`region.encrypted`、`region.wait`、`region.decrypted`、`protect.restored`、`chain.done`、`chain.ok`、`timer.deleted`、`recovery.forced`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"ekkosleep","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"ekkosleep","event":"region.allocated","session_id":"","task_id":"","rc":0,"msg":"demo MEM_PRIVATE executable region allocated","bytes":4096}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"ekkosleep","event":"region.encrypted","session_id":"","task_id":"","rc":0,"msg":"RW window: reversible XOR applied","bytes":4096}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"ekkosleep","event":"protect.restored","session_id":"","task_id":"","rc":0,"msg":"baseline protection restored; timers deleted","duration_ms":17}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度与结果，不含密钥、目标字节或绝对地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；6 步上下文链、解密回读、保护恢复与计时器清理全部成功 |
| 1 | `E_ARG` | 未知参数或缺值；`--log-level` 非枚举；`--sleep-ms`/`--demo-size`/`--target-size` 越界；`--target-base` 与 `--target-size` 未成对或基址非页对齐；显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `CreateEventW`/`CreateTimerQueue`/`CreateTimerQueueTimer` 失败（非权限）；ntdll 导出解析失败或 `NtContinue` 返回非 0；步完成等待超时（`E_TIMEOUT`）；捕获或自动分配的非权限系统错误；`/EHa` 捕获的 SEH 或未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；`log_level` 类型不符、非 x64、页大小非 4096、`ntdll.dll` 不在 System32、目标区非 `MEM_COMMIT`/`MEM_PRIVATE`/可执行、与排除区重叠、捕获返回槽非法、重入忙、解密后摘要不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 或 `VirtualAlloc` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；配置文件读取被拒 |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Ekko计时器.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Ekko计时器.exe`，编译产物不提交；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发强制恢复；校验：`Ekko计时器.exe --selftest` 只读核对，退出 0 表示排除区与页范围校验通过）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `Ekko计时器.cpp`。

### 1. 文件头、编译期开关与全局明文共享状态

本段给出 `Ekko计时器.cpp` 的编译前提、头文件集合、匿名命名空间内的函数指针类型、编译期上限常量、`SharedState` 共享参数块与全局句柄/错误类型。所有全局状态位于当前 EXE 的 `MEM_IMAGE` 映像中，睡眠期不进入加密目标区，仍被显式登记到排除表以便核对；`CardError` 把 D02 退出码与短码携带到 `main` 统一记日志。

```cpp
// Ekko计时器.cpp 第 1/16 段：文件头、编译期开关与全局明文共享状态
// Ekko 计时器睡眠混淆 —— R-C2X-37 源文件头；以下编译开关需在包含 windows.h 之前生效。
// WIN32_LEAN_AND_MEAN 裁剪 Win32 头文件；NOMINMAX 避免 min/max 宏与 std::min 冲突。
// Ekko计时器.cpp —— R-C2X-37 Ekko 式计时器睡眠混淆（仅自有隔离靶场进程）
// 用途：当前进程内用 WT_EXECUTEINTIMERTHREAD 回调 + RtlCaptureContext + NtContinue
//       驱动「RX→RW → 可逆异或加密 → 等待 → 解密 → 逐页恢复保护」，观察扫描时机与页属性。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--sleep-ms、--selftest、
//       --target-base/--target-size（可选，本进程 MEM_PRIVATE 可执行区）或 --demo-size。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；不依赖自定义头文件。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 --selftest/--help 摘要；
//       退出码 0–4 按 D02 第 5.1 节。不写真实地址、凭据、密钥；不执行真实载荷。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetCurrentThreadStackLimits 需要 >= 0x0602
#endif
#include <windows.h>
#include <intrin.h>          // _ReturnAddress()：取计时器派发器的真实返回地址
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <string>
#include <vector>
// 匿名命名空间内所有符号仅本翻译单元可见；ntdll 导出以函数指针形式运行时解析，不链 ntdll.lib。
namespace {
// 全局状态位于 EXE 的 MEM_IMAGE 映像中，天然不在加密范围；仍显式加入排除表便于核对。
// PFN_NT_CONTINUE / PFN_RTL_CAPTURE：两个 ntdll 上下文原型的函数指针类型，分别对应 NtContinue 与 RtlCaptureContext。
using PFN_NT_CONTINUE = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
using PFN_RTL_CAPTURE = VOID (NTAPI*)(PCONTEXT);
// NtContinue 入口，任一步上下文非法时的回跳派发依赖此指针
PFN_NT_CONTINUE g_pfnNtContinue = nullptr;
// RtlCaptureContext 入口，在计时器线程上捕获真实 CONTEXT
PFN_RTL_CAPTURE g_pfnRtlCapture = nullptr;
// kStepCount=6 对应六步链；kChunkSize=4096 为加密/解密日志分块粒度；kMaxPages=4096 限制 Baseline 数组容量
constexpr DWORD kStepCount = 6, kChunkSize = 4096, kMaxPages = 4096;
// kMaxCfgBytes=1 MiB 为 D02 配置上限；kMaxTargetBytes 与 kMaxDemoBytes 约束目标区最大 16 MiB / 演示区最大 1 MiB
constexpr DWORD kMaxCfgBytes = 1048576, kMaxTargetBytes = 16777216, kMaxDemoBytes = 1048576;
// PFN_STEP：由 NtContinue 调入的步骤包装函数签名，经 RCX 接收 SharedState*，函数体位于 EXE 映像排除区。
struct SharedState;
using PFN_STEP = VOID (NTAPI*)(SharedState*);
// SharedState：六步链全程明文可读的共享参数块；64 字节对齐避免与缓存行 sharing 及 CONTEXT 布局混淆。
// 字段记录目标页基址/长度、逐页基线保护、事件句柄、运行时派生掩码、明文摘要与已异或字节日志 XoredBytes。
// XoredBytes 是异常恢复的唯一进度依据：只对已异或前缀逆运算，避免半加密区被二次加密；Encrypted/ProtChanged/IntegrityOk 以原子变量记录状态供各步校验。
// 被排除的共享参数块：睡眠期必须明文可读，否则无法解密、恢复保护或回读校验。
struct alignas(64) SharedState {
    PVOID Base = nullptr;            // 目标区起始页
    SIZE_T Length = 0;               // 目标区字节数（页对齐）
    DWORD PageSize = 4096, PageCount = 0;
    DWORD Baseline[kMaxPages] = {};  // 每页 VirtualQuery 原始 Protect
    DWORD SleepMs = 10000, WaitResult = 0, LastError = 0;
    HANDLE DoneEvent = nullptr;      // S6 SetEvent 的完成事件
    BYTE Key[16] = {};               // 运行时派生的演示异或掩码（非保密密钥）
    UINT64 OrigHash = 0;             // 加密前明文 FNV-1a 摘要
    UINT64 XoredBytes = 0;           // 已异或字节日志：异常恢复只逆运算这一段
    LONG Encrypted = 0, ProtChanged = 0, IntegrityOk = 0;
};
SharedState g_state{};
alignas(64) CONTEXT g_baseCtx{};              // RtlCaptureContext 捕获的计时器线程上下文
alignas(64) CONTEXT g_stepCtx[kStepCount]{};  // 6 份派生上下文（排除区）
ULONG_PTR g_stepReturnRsp = 0, g_captureRetAddr = 0;
LONG g_captureDone = 0, g_captureError = 0, g_busy = 0, g_currentStep = -1, g_lastNtStatus = 0;
HANDLE g_captureEvent = nullptr, g_stepEvents[kStepCount] = {},
       g_stepTimers[kStepCount] = {}, g_captureTimer = nullptr, g_queue = nullptr;
SYSTEM_INFO g_sysInfo{};
// CardError：受控异常类型，code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节错误短码，detail 写入 fatal 日志的 err 字段。
// 受控错误：code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅当前进程内使用；`_WIN32_WINNT` 与 `WIN32_LEAN_AND_MEAN` 等宏在包含头文件前定义。
检测/噪声：无独立行为，随主流程（配置合并、目标区准备与六步上下文链）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. 日志级别、JSON Lines 输出与 Win32 辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与两个 Win32 文本辅助：`levelOf` 解析级别名，`jsonEscape` 转义消息字段，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并写出固定字段行，`toWide` 与 `winErr` 分别服务 ANSI 参数转换与错误码展示。

```cpp
// Ekko计时器.cpp 第 2/16 段：日志级别、JSON Lines 输出与 Win32 辅助
// levelOf：把级别名字符串映射为 0..3 阈值；输入为配置值或日志调用常量，返回 -1 表示非法枚举，调用方按 E_ARG 拒绝或丢弃日志。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 文本中的引号、反斜杠与 C0 控制字符，输出不含外层引号；不抛异常，UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；输入为系统时钟，返回字符串，gmtime_s 失败概率极低故不设回退。
// RFC 3339 UTC 毫秒时间戳（带 Z）；日志为 UTF-8 无 BOM 的 JSON Lines。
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
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；输入级别数值、级别名、事件名、rc、msg 与可选 err/bytes，无返回值。
// 失败分支：lvl < g_logLevel 时直接返回；msg 截断到 256 字节防日志膨胀；写失败不影响退出码；session_id/task_id 恒空串，不新增扩展字段。
// 固定字段按 D02 4.1；session_id/task_id 恒空串，不新增扩展字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    // 阈值过滤：低于当前日志级别的消息直接丢弃，避免 DEBUG 输出干扰
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"ekkosleep\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        // msg 限长 256 字节并做 JSON 转义，防止控制字符破坏单行 JSON 结构
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 字段仅在非空时出现，同样限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 bytes 字段仅在非负时出现，用于记录分配/加密/解密字节数
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 写 stderr；写失败不影响退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 argv/配置中的 ANSI 代码页字符串转为 UTF-16 供 Win32 宽字符 API 使用；空串或转换失败返回空 wstring。
// argv 使用系统 ANSI 代码页（如 CP936），转 UTF-16 供 Win32 路径 API 使用。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    // 先以 nullptr 缓冲查询所需 wchar_t 数量，含结尾 NUL
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    // 去掉结尾 NUL，保留纯路径文本
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// winErr：把 Win32 错误码固定格式化为十进制文本，不调用 FormatMessage，避免本地化差异与额外依赖。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变程序退出码与流程，日志不含密钥、目标字节或绝对地址。
检测/噪声：无独立行为，随主流程（配置合并、自检与六步链各阶段）触发；日志为本程序自产记录而非系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. UTF-8 合法性校验

本段提供 `validUtf8`：在 JSON 解析前逐码点校验配置文本的 UTF-8 编码，拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与 UTF-16 代理区码点。输入为完整配置文本，返回布尔值；失败由 `loadConfig` 归 `E_JSON`（退出 3）。

```cpp
// Ekko计时器.cpp 第 3/16 段：UTF-8 合法性校验
// validUtf8：按 RFC 3629 校验输入字节串是否为合法 UTF-8；输入 s，返回 true 表示全部码点合法，false 表示序列截断、续字节非法、过长编码、越界或代理项。
// 最小 JSON 校验器（RFC 8259 子集）：拒绝 BOM、非 UTF-8、重复键、尾随内容，
// 并提取 log_level 字符串；字段类型不符时用 badType 标记以归类 E_VERIFY。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 为当前码点起始字节偏移
    while (i < s.size()) {
        // 按无符号字节读取，避免高位字节被当作负 char
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 剩余字节不足或长度前缀为 0 时立即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个校验续字节并拼出码点
        for (size_t k = 1; k < n; ++k) {
            // 取第 k 个续字节
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            // 续字节必须形如 10xxxxxx
            if ((d & 0xC0) != 0x80) return false;
            // 把续字节低 6 位拼入码点
            cp = (cp << 6) | (d & 0x3F);
        // 合并后续 6 位有效载荷
        }
        // 拒绝过长编码、大于 U+10FFFF 以及 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            // 拒绝过长编码、超过 U+10FFFF 与代理区码点
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 前移一个码点的字节数，继续扫描
        i += n;
    }
    // 全部字节合法后返回 true
    return true;
}
```
条件：见卡头前提；本段为纯内存字节校验，输入已由 `loadConfig` 限制在 1 MiB 内并排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、进程或内存保护事件。

### 4. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器，只提取顶层 `log_level` 字符串值，其余字段仅做语法校验；构造时传入配置文本引用，`parse()` 返回 `ws()` 后是否完整消费且 `parseValue()` 成功。

```cpp
// Ekko计时器.cpp 第 4/16 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为外部配置文本引用，p 为解析游标，depth 限制嵌套深度防栈耗尽。
// badType 标记 log_level 值非字符串（调用方归 E_VERIFY），hasLevel/level 保存提取出的字符串；构造函数不复制文本。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    // 递归深度计数，超过 64 层即拒绝，避免深嵌套耗尽栈
    int depth = 0;
    bool badType = false, hasLevel = false;
    std::string level;
    explicit MiniJson(const std::string& t) : s(t) {}
// ws：跳过 JSON 允许的空格/制表/回车/换行，不改变其他字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
// lit：在游标处匹配 true/false/null 字面量；成功时前移对应长度并返回 true，否则不移动游标。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
// hex4：读取 4 位十六进制码元并写入 out；剩余不足 4 位或遇非十六进制字符返回 false，调用方据此终止解析。
    bool hex4(unsigned int& out) {
        // 先确认剩余字符足够 4 位
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            // 兼容大小写十六进制，非法字符记 d=-1
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
// appendUtf8：把 \uXXXX 解码出的码点按 1–4 字节 UTF-8 编码追加到 out；输入为已排除代理项的码点，无失败分支。
    static void appendUtf8(std::string& o, unsigned int cp) {  // 1–4 字节 UTF-8 编码
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
// parseString：解析以双引号起始的 JSON 字符串并解码转义写入 out；返回 true 表示闭合引号，未闭合、控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            // 反斜杠后必须跟转义类型字符
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 代理对
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        // 低位代理必须在 DC00..DFFF，否则拒绝孤立高代理
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        // 按 UTF-16 代理对公式合并为补充平面码点
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    // 孤立低代理直接非法
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    // 码点转为 UTF-8 追加到输出
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
// digits：消费至少一位十进制数字并返回是否成功，供数值词法复用。
    bool digits() {  // 至少一位十进制数字
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
// parseNumber：按 RFC 8259 校验可选负号、整数、小数与指数部分；禁止前导零，不转数值，只验证语法并返回布尔值。
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;  // 禁止前导零
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
// parseValue：解析并校验任意 JSON 值；对象分支拒绝重复键并提取 log_level 字符串，数组仅校验语法，其余按字面量或数值词法处理。
// 输入为当前游标处的值，输出更新 hasLevel/level/badType；depth 超过 64 或任何分支语法错误返回 false。
    bool parseValue() {
        if (++depth > 64) return false;  // 限制嵌套深度，避免栈耗尽
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {  // 顶层对象：拒绝重复键，提取 log_level
                // 对象分支用局部 keys 表记录已见键名以检测重复键
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws(); if (!parseString(key) ||
                              // 重复键按 E_JSON 拒绝，直接中断对象解析
                              std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    // 仅提取 log_level；其余键的值只做语法校验
                    if (key == "log_level") {
                        hasLevel = true;
                        // 字符串值解码后存入 level，非字符串置 badType 供上层归 E_VERIFY
                        if (p < s.size() && s[p] == '"') { if (!parseString(level)) { ok = false; break; } }
                        // 非字符串值仍须完整语法校验，才能区分语法错误与类型错误
                        else { badType = true; if (!parseValue()) { ok = false; break; } }
                    } else if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    // 逗号继续读取下一对键值，右花括号结束对象
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {  // 数组：只校验语法
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            // 字符串、字面量与数值分别交给对应解析器
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
// parse：整个配置的入口；先跳空白再解析顶层值，并要求解析结束后游标位于文本末尾，否则尾随内容判失败。
    bool parse() { ws(); return parseValue() && (ws(), p == s.size()); }
};
```
条件：见卡头前提；本段另需输入文本已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间文本必须保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或内存保护事件。

### 5. 排除区集合与逐页目标范围校验

本段维护 `g_exclusions` 排除区间表并实现 `verifyTargetRange`：先做对齐与页数边界检查，再核对目标区与所有排除区无交集，最后逐页用 `VirtualQuery` 确认 `MEM_COMMIT`/`MEM_PRIVATE` 且保护可执行。

```cpp
// Ekko计时器.cpp 第 5/16 段：排除区集合与逐页目标范围校验
// Exclusion：命名排除区间 [begin,end)，用于 --selftest 与运行时核对，防止加密覆盖栈、上下文、密钥与例程映像。
// 排除区集合：记录名称与 [begin,end)，用于 --selftest 与运行时页范围核对。
struct Exclusion { const char* name; ULONG_PTR begin, end; };
std::vector<Exclusion> g_exclusions;
// overlaps：判断两个半开区间是否相交；输入为两组起止地址，返回布尔值，空区间恒不相交。
bool overlaps(ULONG_PTR a0, ULONG_PTR a1, ULONG_PTR b0, ULONG_PTR b1) {
    return a0 < a1 && b0 < b1 && a0 < b1 && b0 < a1;
}
// addExclusion：把名称与 [ptr, ptr+len) 登记到 g_exclusions；供 buildExclusions 统一构造排除表。
void addExclusion(const char* name, const void* ptr, SIZE_T len) {
    ULONG_PTR b = reinterpret_cast<ULONG_PTR>(ptr);
    g_exclusions.push_back({name, b, b + len});
}
// isInModule：核对模块 DOS/NT 签名并判断 ptr 是否落在其 SizeOfImage 内；可选输出 imageSize，返回布尔值。
bool isInModule(HMODULE mod, const void* ptr, SIZE_T* imageSize = nullptr) {
    if (!mod) return false;
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(mod);
    // 签名不匹配视为非有效 PE 映像
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(
        reinterpret_cast<const BYTE*>(mod) + dos->e_lfanew);
    // NT 头签名与 DOS 签名双重校验
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    // 回传映像大小供排除表登记完整模块范围
    if (imageSize) *imageSize = nt->OptionalHeader.SizeOfImage;
    // 以模块加载基址为下界、基址加 SizeOfImage 为上界做包含判断
    ULONG_PTR b = reinterpret_cast<ULONG_PTR>(mod), p = reinterpret_cast<ULONG_PTR>(ptr);
    return p >= b && p < b + nt->OptionalHeader.SizeOfImage;
}
// buildExclusions：重建排除表；先取当前线程栈范围（x64 栈向低地址增长），再登记上下文数组、捕获上下文、共享状态与密钥，最后登记已确定的返回槽与 EXE/ntdll 映像。
// 构造排除列表：当前线程栈、上下文数组、返回槽、密钥与共享状态、EXE 与 ntdll 映像。
void buildExclusions() {
    g_exclusions.clear();
    ULONG_PTR lo = 0, hi = 0;
    GetCurrentThreadStackLimits(&lo, &hi);  // x64 栈向低地址增长
    addExclusion("current_thread_stack", reinterpret_cast<const void*>(lo), hi > lo ? hi - lo : 0);
    addExclusion("context_array", &g_stepCtx, sizeof(g_stepCtx));
    addExclusion("captured_context", &g_baseCtx, sizeof(g_baseCtx));
    addExclusion("shared_state_key_and_journal", &g_state, sizeof(g_state));
    // 返回槽 [T-8] 只有在捕获回调完成后才存在，故首次构造时可能跳过
    if (g_stepReturnRsp) addExclusion("context_return_slot", reinterpret_cast<const void*>(g_stepReturnRsp), 8);
    // 两个映像分别承载步骤包装函数/回调与 ntdll 计时器派发逻辑
    HMODULE mods[2] = {GetModuleHandleW(nullptr), GetModuleHandleW(L"ntdll.dll")};
    const char* names[2] = {"current_image_routines", "ntdll_dispatch_routines"};
    for (int i = 0; i < 2; ++i) {
        SIZE_T sz = 0;
        // 通过 PE 头取得 SizeOfImage 后按整模块范围排除
        if (isInModule(mods[i], mods[i], &sz)) addExclusion(names[i], mods[i], sz);
    }
}
// verifyTargetRange：逐页校验目标区；输入 base/length/pageSize/maxPages，失败按页对齐或页数上限抛 E_ARG/E_VERIFY，与排除区重叠或非已提交私有可执行页抛 E_VERIFY。
// 成功时无返回值；调用方在捕获前后各执行一次，第二次纳入捕获所得的返回槽排除项。
// 逐页校验：MEM_COMMIT + MEM_PRIVATE + 可执行保护，且与所有排除区无交集。
void verifyTargetRange(PVOID base, SIZE_T length, DWORD pageSize, DWORD maxPages) {
    // 基址或长度非页对齐、长度或基址为空都在进入查询前拒绝
    if (!base || !length || length % pageSize || (reinterpret_cast<ULONG_PTR>(base) % pageSize))
        throw CardError(1, "E_ARG", "target base/size must be page aligned");
    DWORD pages = static_cast<DWORD>(length / pageSize);
    // 页数超过 Baseline[kMaxPages] 容量时拒绝，防止越界写
    if (pages > maxPages) throw CardError(3, "E_VERIFY", "target page count exceeds 4096");
    ULONG_PTR t0 = reinterpret_cast<ULONG_PTR>(base), t1 = t0 + length;
    // 区间相交即意味着加密会破坏上下文/密钥/栈，必须在改保护前拒绝
    for (const auto& ex : g_exclusions)
        if (overlaps(t0, t1, ex.begin, ex.end))
            throw CardError(3, "E_VERIFY", std::string("target overlaps exclusion: ") + ex.name);
    for (DWORD i = 0; i < pages; ++i) {
        MEMORY_BASIC_INFORMATION mbi{};
        ULONG_PTR a = t0 + static_cast<SIZE_T>(i) * pageSize;
        // VirtualQuery 失败、非已提交或类型非 MEM_PRIVATE 均判非法
        if (VirtualQuery(reinterpret_cast<LPCVOID>(a), &mbi, sizeof(mbi)) != sizeof(mbi) ||
            mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE)
            throw CardError(3, "E_VERIFY", "target page is not committed MEM_PRIVATE");
        // VirtualQuery 的 BaseAddress 可低于当前页；核对当前页完整落在该区域内。
        // VirtualQuery 返回的 BaseAddress 可能低于当前查询页，计算页内偏移
        SIZE_T off = static_cast<SIZE_T>(a - reinterpret_cast<ULONG_PTR>(mbi.BaseAddress));
        DWORD p = mbi.Protect;
        // 确认当前页完整落在同一区域内，且保护为四种可执行值之一
        if (off >= mbi.RegionSize || mbi.RegionSize - off < pageSize ||
            // 仅允许 PAGE_EXECUTE_READWRITE/READ/WRITECOPY/EXECUTE 四种可执行保护
            (p != PAGE_EXECUTE_READWRITE && p != PAGE_EXECUTE_READ &&
             p != PAGE_EXECUTE_WRITECOPY && p != PAGE_EXECUTE))
            throw CardError(3, "E_VERIFY", "target page out of region or not executable");
    }
}
```
条件：见卡头前提；本段另需 `GetCurrentThreadStackLimits` 可用（Windows 10 x64），当前进程已加载 EXE 与 `ntdll.dll`；`--selftest` 仅调用只读查询，正式运行前会再校验一次。
检测/噪声：`VirtualQuery` 与 `GetModuleHandleW` 为只读内存/模块查询，不产生 Sysmon 8/10 或页保护翻转；任一项不满足即抛 `CardError(3,"E_VERIFY")`，不改任何内存。

### 6. 摘要、可逆异或与演示掩码派生

本段提供目标区变换的四个纯计算原语：`fnv1a64` 计算解密后比对用的明文摘要，`xorRange` 执行位置相关重复异或（同一区间调用两次即还原），`splitMix64` 与 `deriveDemoKey` 从运行时易变值派生 16 字节演示掩码。

```cpp
// Ekko计时器.cpp 第 6/16 段：摘要、可逆异或与演示掩码派生
// fnv1a64：计算 64 位 FNV-1a 摘要，仅用于核对解密后字节与加密前一致；输入缓冲区与长度，返回摘要值，不作完整性签名。
// FNV-1a 64 仅用于核对「解密后字节与加密前一致」，不是完整性签名。
UINT64 fnv1a64(const BYTE* p, SIZE_T n) {
    // FNV-1a 64 位偏移基值
    UINT64 h = 14695981039346656037ULL;
    // 逐字节异或后乘质数，顺序敏感
    for (SIZE_T i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}
// xorRange：位置相关重复异或，输入目标缓冲、长度、16 字节掩码与起始偏移 startOff；连续两次同一区间即还原，无返回值。
// 位置相关重复异或：连续调用两次同一区间即还原；分块时由 XoredBytes 记录进度。
void xorRange(BYTE* p, SIZE_T n, const BYTE key[16], SIZE_T startOff) {
    // 以 (startOff+i)&15 选取掩码字节，保证分块加解密位置一致
    for (SIZE_T i = 0; i < n; ++i) p[i] ^= key[(startOff + i) & 15];
}
// splitMix64：对种子状态 x 做一次 SplitMix64 混淆并推进状态；输入为引用，返回 64 位伪随机值，用于派生演示掩码。
// SplitMix64 从运行时易变值派生 16 字节演示掩码；无硬编码密钥，无密码学保证。
UINT64 splitMix64(UINT64& x) {
    // 黄金比例常数推进状态，保证相邻调用输出不同
    UINT64 z = (x += 0x9E3779B97F4A7C15ULL);
    // 第一轮移位与乘法混合
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    // 第二轮移位与乘法混合
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    // 最终移位异或输出
    return z ^ (z >> 31);
}
// deriveDemoKey：把 GetTickCount64、PID、TID 与目标基址混合为种子，调用 splitMix64 填满 16 字节 key；无硬编码密钥，无密码学保证。
void deriveDemoKey(BYTE key[16], PVOID base) {
    // 运行时易变值异或构成种子，每次运行与每个目标区不同
    UINT64 seed = static_cast<UINT64>(GetTickCount64()) ^
                  (static_cast<UINT64>(GetCurrentProcessId()) << 17) ^
                  (static_cast<UINT64>(GetCurrentThreadId()) << 37) ^ reinterpret_cast<UINT64>(base);
    UINT64 v = 0;
    for (int i = 0; i < 16; ++i) {
        // 每 8 字节重算一次 64 位混淆值
        if (!(i & 7)) v = splitMix64(seed);
        // 按当前字节序号取对应 8 位切片
        key[i] = static_cast<BYTE>(v >> (8 * (i & 7)));
    }
}
```
条件：见卡头前提；本段另需 `GetTickCount64` 可用；掩码为运行时派生的非密码学演示值，源码不含硬编码密钥。
检测/噪声：无独立行为，随主流程（步骤包装函数 StepEncrypt/StepDecrypt 与异常强制恢复 forceRecover）触发；本段自身不调用系统内存 API。

### 7. NtContinue 调入的六步包装函数

本段定义 `NOINLINE` 宏与 S1–S6 六个 `NTAPI` 包装函数：它们位于 EXE 映像（排除区），只经 `RCX` 接收 `SharedState*`，依次完成改保护为 `PAGE_READWRITE`、分块加密、非可警告等待、解密与摘要核对、逐页恢复基线、置完成事件，每步结束置对应步事件以唤醒主线程。

```cpp
// Ekko计时器.cpp 第 7/16 段：NtContinue 调入的六步包装函数
// NOINLINE：禁止编译器内联六个步骤包装函数，保证各自有独立稳定地址供 NtContinue 的 Rip 指向，且代码留在 EXE 排除区。
// 由 NtContinue 调入的 6 个步骤包装函数：只经 RCX 收 SharedState*，位于 EXE 映像（排除区）。
// 返回地址为计时器派发器，ret 后与正常 WT_EXECUTEINTIMERTHREAD 回调返回姿态一致。
#define NOINLINE __declspec(noinline)
// StepProtRW（S1）：调用 VirtualProtect 将整区统一设为非可执行的 PAGE_READWRITE；输入 s，输出 LastError/ProtChanged 与步事件。
// 失败时保留 LastError 且不置 ProtChanged，主线程检查后按 E_VERIFY 触发强制恢复。
NOINLINE VOID NTAPI StepProtRW(SharedState* s) {  // S1：RX/RWX -> PAGE_READWRITE（非可执行）
    DWORD old = 0;
    // 整区统一降权，old 仅用于接收旧保护而不恢复
    BOOL ok = VirtualProtect(s->Base, s->Length, PAGE_READWRITE, &old);
    // 保存 Win32 错误码供异常路径诊断
    s->LastError = ok ? 0 : GetLastError();
    // 仅成功时登记保护已变更，作为恢复依据
    if (ok) InterlockedExchange(&s->ProtChanged, 1);
    // 置 S1 步事件，主线程据此推进下一步
    SetEvent(g_stepEvents[0]);
}
// StepEncrypt（S2）：只在 RW 窗口内对目标区分块异或，每块后更新 XoredBytes 日志；加密完成置 Encrypted 与步事件。
// S2：只在 RW 窗口内异或，按块记 XoredBytes
NOINLINE VOID NTAPI StepEncrypt(SharedState* s) {  // S2：只在 RW 窗口内异或，按块记 XoredBytes
    auto* p = static_cast<BYTE*>(s->Base);
    // 进度归零，保证异常恢复只逆运算本次已完成的块
    s->XoredBytes = 0;
    for (SIZE_T off = 0; off < s->Length; off += kChunkSize) {
        // 最后一块按剩余长度截断，避免越界
        SIZE_T n = std::min<SIZE_T>(kChunkSize, s->Length - off);
        // 按当前块起始偏移保持掩码位置连续
        xorRange(p + off, n, s->Key, off);
        // 先写进度再进入下一块，异常时逆运算边界精确
        s->XoredBytes = off + n;
    }
    // 标记目标已加密，供状态日志与恢复判断
    InterlockedExchange(&s->Encrypted, 1);
    SetEvent(g_stepEvents[1]);
}
// StepWait（S3）：用当前进程句柄做非可警告等待以覆盖睡眠窗口；WT_EXECUTEINTIMERTHREAD 回调内禁止 alertable wait。
NOINLINE VOID NTAPI StepWait(SharedState* s) {  // S3：非可警告等待；回调内禁止 alertable wait
    // WaitForSingleObject 结果记录到 WaitResult，超时等待由主线程按 sleepMs+15000 兜底
    s->WaitResult = WaitForSingleObject(GetCurrentProcess(), s->SleepMs);
    SetEvent(g_stepEvents[2]);
}
// StepDecrypt（S4）：只按 XoredBytes 记录的已异或前缀逆运算，归零进度后计算 FNV-1a 摘要并与 OrigHash 比对，结果写入 IntegrityOk。
NOINLINE VOID NTAPI StepDecrypt(SharedState* s) {  // S4：按日志逆运算并核对明文摘要
    auto* p = static_cast<BYTE*>(s->Base);
    // 以日志长度为准，避免半加密区被二次异或
    SIZE_T done = static_cast<SIZE_T>(s->XoredBytes);
    // 分块逆运算，偏移与加密阶段一致
    for (SIZE_T off = 0; off < done; off += kChunkSize)
        xorRange(p + off, std::min<SIZE_T>(kChunkSize, done - off), s->Key, off);
    // 解密完成后清除进度日志
    s->XoredBytes = 0;
    // 清除加密标记，异常恢复不再重复逆运算
    InterlockedExchange(&s->Encrypted, 0);
    // 摘要不符意味着页内容被外部改写或上下文错乱，主线程将判 E_VERIFY
    InterlockedExchange(&s->IntegrityOk, fnv1a64(p, s->Length) == s->OrigHash ? 1 : 0);
    SetEvent(g_stepEvents[3]);
}
// StepRestoreProtect（S5）：按 Baseline[] 逐页恢复各自原始保护，不统一写回 RWX；任一页失败记录 LastError 且不清除 ProtChanged。
NOINLINE VOID NTAPI StepRestoreProtect(SharedState* s) {  // S5：逐页恢复基线，不统一写 RWX
    // allOk 汇总所有页结果，避免部分恢复后误报成功
    BOOL allOk = TRUE;
    auto* p = static_cast<BYTE*>(s->Base);
    for (DWORD i = 0; i < s->PageCount; ++i) {
        DWORD tmp = 0;
        // 按页粒度恢复，保留原有 RX/RWX 差异
        if (!VirtualProtect(p + static_cast<SIZE_T>(i) * s->PageSize,
                            s->PageSize, s->Baseline[i], &tmp)) {
            // 失败即停并记录首个错误，交由上层强制恢复
            s->LastError = GetLastError(); allOk = FALSE; break;
        }
    }
    // 仅全部页成功才清除保护变更标记
    if (allOk) InterlockedExchange(&s->ProtChanged, 0);
    SetEvent(g_stepEvents[4]);
}
// StepSignal（S6）：置主流程完成事件与步事件，收束六步上下文链。
NOINLINE VOID NTAPI StepSignal(SharedState* s) {  // S6：置完成事件
    SetEvent(s->DoneEvent);
    SetEvent(g_stepEvents[5]);
}
```
条件：见卡头前提；这些函数由 `NtContinue` 替换 `Rip`/`Rsp`/`Rcx` 后调入，调用前目标页须已通过排除区与保护基线校验，且返回槽 `[T-8]` 已写入 ntdll 派发器返回地址。
检测/噪声：S1 与 S5 的 `VirtualProtect` 会产生 `NtProtectVirtualMemory` 页保护翻转（执行→RW→基线）；S3 的 `WaitForSingleObject` 使计时器线程进入 `SleepMs` 等待；S2/S4 改变目标页内容熵值。

### 8. 捕获回调、异常回跳与 ntdll 路径校验

本段定义计时器线程上的两个回调与 `ntdllFromSystem32`：`CaptureCallback` 捕获真实 `CONTEXT` 并验证/写入 16 字节对齐返回槽 `[T-8]`；`NtContinueCallback` 在上下文非法导致 `NtContinue` 返回时记录 `NTSTATUS` 并置步事件防主线程挂死；`ntdllFromSystem32` 校验 `ntdll.dll` 路径以防 DLL 搜索顺序劫持。

```cpp
// Ekko计时器.cpp 第 8/16 段：捕获回调、异常回跳与 ntdll 路径校验
// CaptureCallback：以 WT_EXECUTEINTIMERTHREAD 回调身份在计时器线程上调用 RtlCaptureContext，构造上下文链所需返回槽并置 g_captureEvent。
// 输入/输出仅通过全局状态：g_baseCtx 保存捕获上下文，g_stepReturnRsp 保存槽地址，g_captureError=3 表示栈槽不可用；不抛异常。
// 捕获回调：在计时器线程栈上选 16 字节对齐 T，令上下文链 Rsp=T-8（函数入口 Rsp%16==8），
// 并把 _ReturnAddress()（ntdll 派发器返回地址）写入 [T-8]；须验证槽在已提交 RW 栈页内。
VOID CALLBACK CaptureCallback(PVOID, BOOLEAN) {
    // 捕获计时器线程真实寄存器，作为 6 份派生上下文的模板
    g_pfnRtlCapture(&g_baseCtx);
    // 取 ntdll 计时器派发器的真实返回地址，供 [T-8] 回跳
    g_captureRetAddr = reinterpret_cast<ULONG_PTR>(_ReturnAddress());
    // 以捕获的 Rsp 为基准向低地址选取合法栈槽
    ULONG_PTR capRsp = static_cast<ULONG_PTR>(g_baseCtx.Rsp);
    ULONG_PTR slot = (capRsp & ~static_cast<ULONG_PTR>(15)) - 8;  // 令 Rsp=slot 满足入口 Rsp%16==8
    ULONG_PTR lo = 0, hi = 0;
    GetCurrentThreadStackLimits(&lo, &hi);
    MEMORY_BASIC_INFORMATION mbi{};
    // 栈槽必须落在线程栈界内且为已提交私有可读写页
    if (slot < lo || slot + 8 > hi ||
        VirtualQuery(reinterpret_cast<LPCVOID>(slot), &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE ||
        (mbi.Protect != PAGE_READWRITE && mbi.Protect != PAGE_EXECUTE_READWRITE))
        InterlockedExchange(&g_captureError, 3);  // E_VERIFY：栈槽不可用
    // 写回真实返回地址并登记槽地址供排除表二次校验
    else { *reinterpret_cast<ULONG_PTR*>(slot) = g_captureRetAddr; g_stepReturnRsp = slot; }
    // 原子置捕获完成标记，与事件共同构成同步信号
    InterlockedExchange(&g_captureDone, 1);
    // 唤醒主线程，替代上游 Ekko 的 50 ms 超时猜测
    SetEvent(g_captureEvent);
}
// NtContinueCallback：正常路径经步骤包装函数 ret 回 ntdll 而不执行本函数后续语句；仅当上下文非法使 NtContinue 返回时，记录 NTSTATUS 并置当前步事件避免挂死。
// 正常路径经步骤包装函数 ret 回 ntdll，不会执行 NtContinue 之后的语句；
// 若上下文非法导致 NtContinue 返回，则记录 NTSTATUS 并置步事件避免主线程挂死。
VOID CALLBACK NtContinueCallback(PVOID Param, BOOLEAN) {
    // 以 Param 指向的派生 CONTEXT 替换当前线程寄存器并恢复执行
    NTSTATUS st = g_pfnNtContinue(static_cast<PCONTEXT>(Param), FALSE);
    // 保存非 0 NTSTATUS 供主线程判 E_VERIFY
    InterlockedExchange(&g_lastNtStatus, static_cast<LONG>(st));
    // 读取当前步序号，供异常返回时定位对应步事件
    LONG idx = InterlockedCompareExchange(&g_currentStep, -1, -1);
    if (idx >= 0 && idx < static_cast<LONG>(kStepCount)) SetEvent(g_stepEvents[idx]);
}
// ntdllFromSystem32：核对已加载 ntdll 模块路径位于系统目录内；输入 HMODULE，返回布尔值，路径查询失败或不在系统目录返回 false。
bool ntdllFromSystem32(HMODULE ntdll) {  // 核对模块路径，防 DLL 搜索顺序劫持
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    // 任一路径查询失败即拒绝后续导出解析
    if (!GetModuleFileNameW(ntdll, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p(path), s(sys);
    // 统一转小写做前缀比较，忽略盘符与目录大小写差异
    auto lower = [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); };
    std::transform(p.begin(), p.end(), p.begin(), lower);
    std::transform(s.begin(), s.end(), s.begin(), lower);
    // 系统目录路径补齐反斜杠，避免前缀误匹配同目录前缀的其他路径
    if (s.empty() || s.back() != L'\\') s += L'\\';
    // 要求模块路径严格长于系统目录且以前缀相同开头
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
```
条件：见卡头前提；`CaptureCallback` 须由 `CreateTimerQueueTimer(WT_EXECUTEINTIMERTHREAD)` 派发，`_ReturnAddress()` 应落在 `ntdll` 映像内；返回槽须位于已提交的私有可读写栈页。
检测/噪声：捕获回调与 `NtContinueCallback` 均在短生命周期 `TppWorkerThread` 上以 APC 方式执行，可形成线程创建/退出与 `NtQueueApcThread`/`NtContinue` 遥测线索；`ntdllFromSystem32` 只读查询模块路径。

### 9. 异常路径强制恢复与守卫

本段实现异常路径的兜底回滚：`forceRecover` 只对 `XoredBytes` 已异或前缀逆运算、逐页按 `Baseline[]` 恢复保护、非阻塞删除残留计时器与队列并关闭事件，最后记 `recovery.forced` 并释放 `g_busy`；`RecoveryGuard` 在异常退出作用域时自动调用它。

```cpp
// Ekko计时器.cpp 第 9/16 段：异常路径强制恢复与守卫
// forceRecover：异常路径强制恢复；输入 reason 写入日志，无返回值。按顺序完成已异或前缀逆运算、逐页恢复基线、删除计时器与队列、关闭事件、记 recovery.forced、释放 g_busy。
// 恢复不抛异常；decrypted/restored 分别记录两段是否成功，用于日志提示是否仅完成部分恢复。
// 异常路径强制恢复：按 XoredBytes 逆运算、逐页恢复 Baseline、非阻塞删计时器与队列。
// 恢复本身不抛异常；若页面不可读或 VirtualProtect 被拒，由上层提示重启靶场进程。
void forceRecover(const char* reason) {
    bool decrypted = false, restored = false;
    // 取目标区指针，后续仅在非空时执行解密与保护恢复
    auto* p = static_cast<BYTE*>(g_state.Base);
    if (p && g_state.XoredBytes > 0) {  // 只逆运算已异或前缀
        SIZE_T done = static_cast<SIZE_T>(g_state.XoredBytes);
        for (SIZE_T off = 0; off < done; off += kChunkSize)
            xorRange(p + off, std::min<SIZE_T>(kChunkSize, done - off), g_state.Key, off);
        // 清空进度与加密标记，标记解密已尝试完成
        g_state.XoredBytes = 0; InterlockedExchange(&g_state.Encrypted, 0); decrypted = true;
    }
    if (p && g_state.ProtChanged && g_state.PageCount > 0) {  // 逐页恢复 Baseline
        // 先置 restored=true，任一页失败再改回 false
        restored = true;
        for (DWORD i = 0; i < g_state.PageCount; ++i) {
            DWORD tmp = 0;
            // 按逐页 Baseline 恢复，不统一写 RWX
            if (!VirtualProtect(p + static_cast<SIZE_T>(i) * g_state.PageSize,
                                g_state.PageSize, g_state.Baseline[i], &tmp)) { restored = false; break; }
        }
        // 全部页成功才清除 ProtChanged 标记
        if (restored) InterlockedExchange(&g_state.ProtChanged, 0);
    }
    // 队列存在时先逐个非阻塞删除 6 个步骤计时器与捕获计时器
    if (g_queue) {
        for (DWORD i = 0; i < kStepCount; ++i)
            // 传入 nullptr 表示非阻塞删除，避免在回调上下文中死锁
            if (g_stepTimers[i]) { DeleteTimerQueueTimer(g_queue, g_stepTimers[i], nullptr); g_stepTimers[i] = nullptr; }
        if (g_captureTimer) { DeleteTimerQueueTimer(g_queue, g_captureTimer, nullptr); g_captureTimer = nullptr; }
        // 删除计时器队列本身
        DeleteTimerQueue(g_queue); g_queue = nullptr;
    }
    // 关闭并清空 6 个步事件句柄，防重复关闭
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepEvents[i]) { CloseHandle(g_stepEvents[i]); g_stepEvents[i] = nullptr; }
    // 关闭捕获事件句柄
    if (g_captureEvent) { CloseHandle(g_captureEvent); g_captureEvent = nullptr; }
    // rc=2 表示解密与保护恢复均尝试完成，否则 rc=3 提示部分恢复
    emitLog(2, "WARN", "recovery.forced", decrypted && restored ? 2 : 3,
            std::string("forced recovery: ") + reason +
            (decrypted && restored ? "; decrypt and protection restore attempted" : "; partial recovery, restart lab process"));
    // 释放重入锁，允许同进程后续重新发起一轮（若状态仍不完整需重启靶场进程）
    InterlockedExchange(&g_busy, 0);
}
// RecoveryGuard：RAII 守卫；dismissed 为正常完成时的豁免标记，析构时若未豁免则调用 forceRecover("unexpected exit path")。
struct RecoveryGuard {
    bool dismissed = false;
    ~RecoveryGuard() { if (!dismissed) forceRecover("unexpected exit path"); }
};
```
条件：见卡头前提；`forceRecover` 依赖 `g_state` 明文可读、`XoredBytes` 与 `Baseline[]` 未被破坏；恢复本身不抛异常，若页面不可读或 `VirtualProtect` 被拒则由上层提示重启靶场进程或恢复快照。
检测/噪声：强制恢复路径可能再次产生 `NtProtectVirtualMemory` 与计时器/事件对象删除；`recovery.forced` 日志按解密与保护恢复是否都成功返回 rc=2 或 3，并提示是否需重启靶场进程。

### 10. 选项结构、参数与数值解析

本段定义 `Options` 保存命令行专有参数与配置来源标记，提供 `parseU64` 十进制防溢出解析与 `usage` 帮助文本，并由 `parseArgs` 逐项解析 `--help`、`--selftest`、`--config`、`--log-level`、`--sleep-ms`、`--demo-size`、`--target-base`/`--target-size`。

```cpp
// Ekko计时器.cpp 第 10/16 段：选项结构、参数与数值解析
// Options：合并前的运行选项；configPath/logLevel 记录命令行显式值，explicitConfig/cliLogLevel 标记其来源以决定能否覆盖下层配置。
// selftest 控制只读自检；hasTargetBase/hasTargetSize 与 targetBase/targetSize 成对表示外部指定区；sleepMs/demoSize 为默认等待与自动分配大小。
struct Options {
    std::string configPath, logLevel;
    bool explicitConfig = false, cliLogLevel = false, selftest = false;
    bool hasTargetBase = false, hasTargetSize = false;
    DWORD sleepMs = 10000, demoSize = 4096;
    ULONG_PTR targetBase = 0; SIZE_T targetSize = 0;
};
// parseU64：逐字符解析无符号十进制整数并写入 out；输入 C 字符串，空串、非数字或超过 UINT64_MAX 返回 false，不依赖 strtoull 的 errno 语义。
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        // 拒绝任何非十进制数字字符
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        // 乘法前检查溢出，防止大数回绕绕过上界校验
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v; return true;
}
// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
void usage() {
    std::printf("Ekko timer sleep obfuscation (R-C2X-37, lab process only)\n"
                "  --config <file>        JSON config (D02: CLI > env > JSON > macro)\n"
                "  --log-level <L>        DEBUG|INFO|WARN|ERROR\n"
                "  --sleep-ms <ms>        S3 wait, 1..300000 (default 10000)\n"
                "  --demo-size <bytes>    auto MEM_PRIVATE region, 4096..1048576\n"
                "  --target-base <0xHEX> --target-size <bytes>  existing own MEM_PRIVATE executable range\n"
                "  --selftest             read-only range/exclusion check; no memory writes\n"
                "  --help                 print this message\n");
}
// parseArgs：顺序扫描 argv，返回 Options；缺值、未知参数、数值越界或非页对齐均抛 CardError(1,"E_ARG")。
// need lambda 在循环内捕获 i，负责取下一个参数并在缺值时抛 E_ARG；--help 直接打印用法并退出 0。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 取参数值并前移游标；缺少值时抛 E_ARG
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        // 帮助路径不进入配置与内存检查，直接退出 0
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        // explicitConfig 标记显式配置，决定文件不存在是否按 E_ARG 退出
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        // 三个数值选项共用范围与对齐校验，但下界/上界不同
        else if (a == "--sleep-ms" || a == "--demo-size" || a == "--target-size") {
            // sleepMs 以毫秒为单位，demo-size 上限 1 MiB，target-size 上限 16 MiB
            UINT64 v = 0, lo = 4096, hi = a == "--demo-size" ? kMaxDemoBytes : kMaxTargetBytes;
            DWORD align = g_sysInfo.dwPageSize;
            // sleep-ms 允许 1..300000 且无需页对齐；其余须按页对齐
            if (a == "--sleep-ms") { lo = 1; hi = 300000; align = 1; }
            // 合并解析、范围与对齐校验，失败抛 E_ARG
            if (!parseU64(need(a.c_str()), v) || v < lo || v > hi || v % align)
                throw CardError(1, "E_ARG", (a + " out of range or not aligned").c_str());
            // 分别写入 sleepMs、demoSize 或 targetSize 并置来源标记
            if (a == "--sleep-ms") o.sleepMs = static_cast<DWORD>(v);
            else if (a == "--demo-size") o.demoSize = static_cast<DWORD>(v);
            else { o.targetSize = static_cast<SIZE_T>(v); o.hasTargetSize = true; }
        } else if (a == "--target-base") {
            const char* v = need("--target-base");
            UINT64 n = 0;
            // 目标基址必须以 0x/0X 开头，避免十进制误解析
            if (std::strncmp(v, "0x", 2) && std::strncmp(v, "0X", 2))
                throw CardError(1, "E_ARG", "--target-base must start with 0x");
            for (const char* p = v + 2; *p; ++p) {
                int d = std::isdigit(static_cast<unsigned char>(*p)) ? *p - '0' :
                        (*p >= 'a' && *p <= 'f') ? *p - 'a' + 10 :
                        (*p >= 'A' && *p <= 'F') ? *p - 'A' + 10 : -1;
                // 逐位十六进制转换并检查乘 16 溢出
                if (d < 0 || n > (UINT64_MAX - static_cast<UINT64>(d)) / 16)
                    throw CardError(1, "E_ARG", "--target-base hex digits invalid");
                n = n * 16 + static_cast<UINT64>(d);
            }
            // 目标基址必须页对齐，否则后续 VirtualQuery 逐页假设失效
            if (n % g_sysInfo.dwPageSize) throw CardError(1, "E_ARG", "--target-base not page aligned");
            o.targetBase = static_cast<ULONG_PTR>(n); o.hasTargetBase = true;
        // 未知参数直接拒绝，避免拼写错误被静默忽略
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    // 成对参数校验：只给基址或只给大小都属参数错误
    if (o.hasTargetBase != o.hasTargetSize)
        throw CardError(1, "E_ARG", "--target-base and --target-size must be specified together");
    return o;
}
```
条件：见卡头前提；`--target-base` 与 `--target-size` 须成对出现且基址页对齐；数值范围与对齐基于 `g_sysInfo.dwPageSize`，故 `parseArgs` 须在 `GetSystemInfo` 之后调用。
检测/噪声：参数解析阶段只读 argv 与内存，不写目标区、不改保护、不排定时器；`--help` 打印用法后 `std::exit(0)`，非法参数统一抛 `CardError(1,"E_ARG")` 并在 `main` 记 `fatal`。

### 11. 四层配置读取与 JSON 层合并

本段定义两个配置默认宏并实现 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 文件 > 编译期默认宏」确定配置路径与 `log_level`，读取并校验 JSON（≤1 MiB、无 BOM、合法 UTF-8、无重复键与尾随内容），最后校验级别枚举并更新 `g_logLevel`。

```cpp
// Ekko计时器.cpp 第 11/16 段：四层配置读取与 JSON 层合并
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// loadConfig：完成 D02 四层配置合并中的文件层与环境变量层，返回最终 log_level 字符串；调用方 emitLog(config.loaded) 后使用。
// 失败分支按来源分流：显式配置缺失 E_ARG(1)、读取拒绝访问 E_PERM(4)、其他读取失败 E_INTERNAL(2)、JSON 非法 E_JSON(3)、log_level 类型不符 E_VERIFY(3)、枚举非法 E_ARG(1)。
std::string loadConfig(const Options& o) {
    // 读取 CSKF_CONFIG 环境变量；空串按未设置处理
    const char* envCfg = std::getenv("CSKF_CONFIG");
    // 按 CLI > CSKF_CONFIG > 编译期宏确定配置路径，环境变量非空才覆盖
    std::wstring cfgPath = !o.configPath.empty() ? toWide(o.configPath.c_str()) :
        // CLI 或 CSKF_CONFIG 任一存在即视作显式配置，文件不存在时按 E_ARG 拒绝
        (envCfg && *envCfg) ? (o.explicitConfig = true, toWide(envCfg)) : toWide(CSKF_CONFIG_DEFAULT);
    std::string jsonLevel, text;  // text 存活至 MiniJson 解析结束
    bool jsonHasLevel = false;
    // 以只读共享方式打开配置文件；句柄随后统一在分支中关闭
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 默认配置文件不存在时跳过文件层，仅记 WARN
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (o.explicitConfig) throw CardError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.load", 1, "default config missing; skipped", winErr(e).c_str());
        // 拒绝访问单独归 E_PERM(4)，不与其他打开失败混淆
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        // 其他打开失败归 E_INTERNAL(2)
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            // 分块读取，避免一次性按文件大小分配大缓冲
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                // 读失败先关闭句柄再抛异常，防止句柄泄漏
                DWORD e = GetLastError(); CloseHandle(h);
                // 读取被拒归 E_PERM(4)，其余归 E_INTERNAL(2)
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "config read failed: " + winErr(e));
            }
            // got==0 表示文件读取完毕
            if (!got) break;
            // 超过 1 MiB 立即拒绝并关闭句柄，避免大文件解析开销
            if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
            // 追加到文本缓冲，text 须存活至 MiniJson 解析结束
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        // 正常读完即关闭句柄，后续为纯内存校验
        CloseHandle(h);
        // UTF-8 BOM 按 D02 拒绝，防止解析游标偏移
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        // 空文件或非法 UTF-8 归 E_JSON(3)
        if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
        // MiniJson 持有 text 引用，解析期间 text 不被修改
        MiniJson j(text);
        // 语法错误或尾随内容归 E_JSON(3)
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or trailing content");
        // log_level 存在但非字符串时归 E_VERIFY(3)
        if (j.badType) throw CardError(3, "E_VERIFY", "log_level must be a string");
        // 保存 JSON 层结果供四层优先级合并
        jsonHasLevel = j.hasLevel; jsonLevel = j.level;
    }
    // 文件层完成（或按默认跳过）后记录 config.load
    emitLog(1, "INFO", "config.load", 0, "config layer resolved");
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    // 按 CLI > CSKF_LOG_LEVEL 环境变量 > JSON > 编译期宏确定最终级别
    std::string finalLevel = o.cliLogLevel ? o.logLevel :
        (envLevel && *envLevel) ? std::string(envLevel) :
        jsonHasLevel ? jsonLevel : std::string(CSKF_LOG_LEVEL_DEFAULT);
    // 级别名必须落在 DEBUG/INFO/WARN/ERROR 四种枚举内
    int lv = levelOf(finalLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    // 设置全局日志过滤阈值，影响后续所有 emitLog 调用
    g_logLevel = lv;
    return finalLevel;
}
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层并记 WARN，显式 `--config`/`CSKF_CONFIG` 不存在退出 1、拒绝访问退出 4；JSON 语法/编码错误退出 3（`E_JSON`），`log_level` 非字符串退出 3（`E_VERIFY`）。
检测/噪声：`CreateFileW`/`ReadFile` 读取配置文件属于调用方受控目录内的文件访问；`config.load` 与 `config.loaded` 只记阶段、级别与模式标记，不打印配置内容、密钥或内存地址。

### 12. 只读自检与 ntdll 导出解析、重入保护

本段把原 `run` 中两段独立职责抽为 `runSelftest` 与 `resolveNtdllAndEnter`：`runSelftest` 在 `--selftest` 下只做 `VirtualQuery` 页范围与排除区核对并向 `stdout` 输出摘要，不写任何内存；`resolveNtdllAndEnter` 核对 `ntdll.dll` 来自 System32、解析 `NtContinue`/`RtlCaptureContext` 并以 `InterlockedCompareExchange` 拒绝重入，返回 `ntdll` 供后续返回地址校验。

```cpp
// Ekko计时器.cpp 第 12/16 段：只读自检与 ntdll 导出解析、重入保护
// runSelftest：只读模式汇总；输入 Options，输出 selftest.begin/selftest.ok 日志与 stdout 摘要，不写内存。
// 显式目标区执行完整 verifyTargetRange；自动分配模式只校验 demoSize 页对齐，实际基址在运行时分配后再次校验。
void runSelftest(const Options& o) {
        emitLog(1, "INFO", "selftest.begin", 0, "read-only range and exclusion check");
        // 显式目标区才做逐页 VirtualQuery 与排除区核对
        if (o.hasTargetBase)
            verifyTargetRange(reinterpret_cast<PVOID>(o.targetBase), o.targetSize,
                              g_sysInfo.dwPageSize, kMaxPages);
        // 自动分配模式此时尚无基址，仅校验大小页对齐
        else if (o.demoSize % g_sysInfo.dwPageSize)
            throw CardError(1, "E_ARG", "--demo-size not page aligned");
        // 按目标模式换算页数，供自检摘要输出
        unsigned long long pages = o.hasTargetBase ? o.targetSize / g_sysInfo.dwPageSize :
                                                     o.demoSize / g_sysInfo.dwPageSize;
        // 记录目标模式、页数与排除项数，不含任何绝对地址
        emitLog(1, "INFO", "selftest.ok", 0, "target=" + std::string(o.hasTargetBase ? "explicit" : "auto-alloc") +
                " pages=" + std::to_string(pages) + " exclusions=" + std::to_string(g_exclusions.size()));
        // stdout 明确标注 no_memory_write=1 便于人工复核
        std::printf("selftest ok: mode=%s pages=%llu exclusions=%zu no_memory_write=1\n",
                    o.hasTargetBase ? "explicit" : "auto-alloc", pages, g_exclusions.size());
        return 0;
}
// resolveNtdllAndEnter：核对 ntdll.dll 来源与两个上下文导出，并以原子 CAS 抢占 g_busy；返回 ntdll 模块句柄供捕获返回地址归属校验。
// 失败分支：路径不在 System32、导出不在 ntdll 映像内或已有一轮在运行均抛 CardError(3,"E_VERIFY")；成功后再由调用方构造 RecoveryGuard。
HMODULE resolveNtdllAndEnter() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    // 防止 DLL 搜索顺序劫持导致上下文调用被替换
    if (!ntdll || !ntdllFromSystem32(ntdll)) throw CardError(3, "E_VERIFY", "ntdll.dll not from System32");
    // 解析 NtContinue：六步上下文链的派发入口
    g_pfnNtContinue = reinterpret_cast<PFN_NT_CONTINUE>(GetProcAddress(ntdll, "NtContinue"));
    // 解析 RtlCaptureContext：计时器线程上下文捕获入口
    g_pfnRtlCapture = reinterpret_cast<PFN_RTL_CAPTURE>(GetProcAddress(ntdll, "RtlCaptureContext"));
    // 导出地址必须落在 ntdll 映像范围内，防导出转发或钩子伪造
    if (!isInModule(ntdll, reinterpret_cast<const void*>(g_pfnNtContinue)) ||
        !isInModule(ntdll, reinterpret_cast<const void*>(g_pfnRtlCapture)))
        throw CardError(3, "E_VERIFY", "ntdll context exports not resolved inside ntdll");
    // 原子抢占重入锁：同进程同时只允许一轮 Ekko 链
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0)  // 重入保护
        throw CardError(3, "E_VERIFY", "another Ekko cycle is already in progress");
    return ntdll;
}
```
条件：见卡头前提；`runSelftest` 不分配内存、不改保护、不排定时器；正式路径另需 `ntdll.dll` 位于 System32 且两个导出函数的地址落在 `ntdll` 映像内，重入时抛 `CardError(3,"E_VERIFY")`。
检测/噪声：自检路径仅 `VirtualQuery` 只读查询，不产生页保护翻转或计时器回调；正式路径的 `GetModuleHandleW`/`GetProcAddress` 为只读导出解析，`InterlockedCompareExchange` 保证同进程同时只跑一轮。

### 13. 事件/队列初始化、目标区准备与基线记录

本段从 `run` 抽出 `initEventsAndTarget`：初始化 `g_state` 计时参数、创建捕获事件、6 个步事件与计时器队列，按 `--target-base` 或 `VirtualAlloc` 准备目标区（自动模式填充确定性无害测试字节），随后执行首轮排除区与逐页校验、记录每页 `Baseline[]`、明文 `OrigHash` 与运行时派生演示掩码，返回 `ownsRegion` 供收尾决定是否 `VirtualFree`。

```cpp
// Ekko计时器.cpp 第 13/16 段：事件/队列初始化、目标区准备与基线记录
// initEventsAndTarget：初始化同步对象、计时器队列与目标区，完成首轮范围校验与基线采集；输入 Options，返回 ownsRegion 表示是否由本程序分配目标区。
// 失败分支：事件/队列创建失败 E_INTERNAL(2)、VirtualAlloc 权限错误 E_PERM(4) 或其他错误 E_INTERNAL(2)、页数超限或目标区校验失败 E_VERIFY(3)；已创建对象由 RecoveryGuard 统一回收。
bool initEventsAndTarget(const Options& o) {
    // 写入睡眠时长与系统页大小，供步骤函数与逐页循环共享
    g_state.SleepMs = o.sleepMs; g_state.PageSize = g_sysInfo.dwPageSize;
    // 创建自动重置捕获事件，回调置信号后唤醒主线程
    g_captureEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    for (DWORD i = 0; i < kStepCount; ++i) {
        // 逐个创建 6 个自动重置步事件，作为顺序同步信号
        g_stepEvents[i] = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        // 任一步事件创建失败即抛 E_INTERNAL，由守卫清理已建句柄
        if (!g_stepEvents[i]) throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    }
    // 捕获事件创建失败同样按 E_INTERNAL 处理
    if (!g_captureEvent) throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    // 计时器队列承载后续 1 个捕获与 6 个步骤计时器
    g_queue = CreateTimerQueue();
    if (!g_queue) throw CardError(2, "E_INTERNAL", "CreateTimerQueue failed");
    // ownsRegion 决定正常收尾时是否释放目标页
    bool ownsRegion = false;
    // 外部指定模式只登记基址与长度，不分配也不释放
    if (o.hasTargetBase) {
        g_state.Base = reinterpret_cast<PVOID>(o.targetBase); g_state.Length = o.targetSize;
    } else {
        g_state.Length = o.demoSize;
        // 自动演示区为已提交私有可执行页，睡眠期才降权为 RW
        g_state.Base = VirtualAlloc(nullptr, g_state.Length, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        if (!g_state.Base) {
            DWORD e = GetLastError();
            // 权限错误归 E_PERM(4)，其余系统错误归 E_INTERNAL(2)
            throw CardError(e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? 4 : 2,
                            e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? "E_PERM" : "E_INTERNAL",
                            "VirtualAlloc demo region failed: " + winErr(e));
        }
        // 标记目标区归本程序所有，收尾须 VirtualFree
        ownsRegion = true;
        auto* p = static_cast<BYTE*>(g_state.Base);
        for (SIZE_T i = 0; i < g_state.Length; ++i)
            // 确定性无害字节模式（i*31+0x5A），非真实载荷
            p[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFF);  // 确定性无害测试模式，非载荷
        // 记录分配事件与字节数，不含基址
        emitLog(1, "INFO", "region.allocated", 0, "demo MEM_PRIVATE executable region allocated",
                nullptr, static_cast<long long>(g_state.Length));
    }
    // 页数由长度与系统页大小换算，须不超过 Baseline 容量
    g_state.PageCount = static_cast<DWORD>(g_state.Length / g_state.PageSize);
    if (g_state.PageCount > kMaxPages) throw CardError(3, "E_VERIFY", "page count exceeds 4096");
    // 首轮校验后逐页记基线、算明文摘要、派生演示掩码。
    // 首次排除区与逐页属性校验，任何重叠或未提交页在改保护前拒绝
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    auto* bytes = static_cast<BYTE*>(g_state.Base);
    // 逐页循环采集基线保护
    for (DWORD i = 0; i < g_state.PageCount; ++i) {
        MEMORY_BASIC_INFORMATION mbi{};
        // 逐页调用 VirtualQuery 获取当前页 Protect
        VirtualQuery(bytes + static_cast<SIZE_T>(i) * g_state.PageSize, &mbi, sizeof(mbi));
        // 保存每页基线，S5 按页恢复而非统一写 RWX
        g_state.Baseline[i] = mbi.Protect;
    }
    // 记录明文摘要，解密后按同一算法核对可逆性
    g_state.OrigHash = fnv1a64(bytes, g_state.Length);
    // 运行时派生 16 字节演示掩码，源码无硬编码密钥
    deriveDemoKey(g_state.Key, g_state.Base);
    // 记录基线采集与摘要完成
    emitLog(1, "INFO", "region.verified", 0, "baseline protection and plaintext digest captured",
            nullptr, static_cast<long long>(g_state.Length));
// 记录排除区数量并进入捕获阶段；捕获后还将二次校验排除区与目标页。
    emitLog(1, "INFO", "exclusion.checked", 0,
            "target range and " + std::to_string(g_exclusions.size()) + " exclusion ranges verified");    // 捕获计时器线程上下文：事件确认，不用上游 Ekko 的 50 ms 超时猜测。
    return ownsRegion;
}
```
条件：见卡头前提；自动分配需 `MEM_COMMIT|MEM_RESERVE` 的 `PAGE_EXECUTE_READWRITE` 私有页，外部目标须已提交且经排除区校验；`CreateEventW`/`CreateTimerQueue` 失败退出 2（`E_INTERNAL`），`VirtualAlloc` 遇 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` 退出 4（`E_PERM`），页数或页范围不合法退出 3。
检测/噪声：`VirtualAlloc` 产生私有可执行页分配与 `region.allocated` 日志；`VirtualQuery` 为只读查询；`CreateEventW` 与 `CreateTimerQueue` 创建句柄对象但此时尚无计时器回调，异常路径由 `RecoveryGuard` 清理。

### 14. 计时器线程上下文捕获与派生上下文构造

本段把 `run` 中上下文准备拆为 `captureTimerContext` 与 `buildStepContexts`：前者以事件同步方式调度一次性 `WT_EXECUTEINTIMERTHREAD` 捕获回调，删除捕获计时器后核对返回地址归属并二次重建排除表、复验目标区；后者把捕获的 `CONTEXT` 复制为 6 份，仅改 `Rip`/`Rsp`/`Rcx`/`ContextFlags` 并创建完成事件。

```cpp
// Ekko计时器.cpp 第 14/16 段：计时器线程上下文捕获与派生上下文构造
// captureTimerContext：调度并等待 RtlCaptureContext 回调，核对返回槽与返回地址后二次校验排除区；输入 ntdll 模块句柄，无返回值。
// 失败分支：计时器创建失败 E_INTERNAL(2)、回调未完成/超时 E_TIMEOUT(2)、栈槽或返回地址非法 E_VERIFY(3)；异常路径由 RecoveryGuard 清理残留计时器。
void captureTimerContext(HMODULE ntdll) {
    // DueTime=0、Period=0 且 WT_EXECUTEONLYONCE，一次性在计时器线程上捕获
    if (!CreateTimerQueueTimer(&g_captureTimer, g_queue, CaptureCallback, nullptr,
                               0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE))
        throw CardError(2, "E_INTERNAL", "CreateTimerQueueTimer(capture) failed: " +
                                        winErr(GetLastError()));
    // 记录捕获计时器已排定，与后续 capture.ok 区分
    emitLog(1, "INFO", "capture.scheduled", 0, "timer-thread context capture scheduled");
    // 以事件与原子标记共同确认捕获完成，不依赖固定超时猜测
    if (WaitForSingleObject(g_captureEvent, 5000) != WAIT_OBJECT_0 ||
        !g_captureDone || g_captureError || !g_stepReturnRsp)
        // g_captureError 表示栈槽不可用归 E_VERIFY，其余归 E_TIMEOUT
        throw CardError(g_captureError ? 3 : 2, g_captureError ? "E_VERIFY" : "E_TIMEOUT",
                        "RtlCaptureContext callback did not complete cleanly");
    // 同步删除捕获计时器，避免其继续占用队列对象
    DeleteTimerQueueTimer(g_queue, g_captureTimer, INVALID_HANDLE_VALUE);
    g_captureTimer = nullptr;
    // 捕获返回地址必须属于 ntdll 派发器，否则 ret 落点不可信
    if (!isInModule(ntdll, reinterpret_cast<const void*>(g_captureRetAddr)))
        throw CardError(3, "E_VERIFY", "captured return address is outside ntdll");
    buildExclusions();  // 二次校验：把捕获后才知道的 [T-8] 返回槽纳入排除表
    // 二次校验确保新增排除项或捕获过程未使目标区失效
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    emitLog(1, "INFO", "capture.ok", 0, "timer thread context captured; return slot validated");
}
// buildStepContexts：从 g_baseCtx 派生 6 份 CONTEXT，仅替换 Rip 为步骤函数、Rsp 为返回槽、Rcx 为 &g_state 并清零易失参数寄存器，另建完成事件。
// 失败分支：CreateEventW(DoneEvent) 失败抛 CardError(2,"E_INTERNAL")，由 RecoveryGuard 清理。
void buildStepContexts() {
    // 函数指针表按 S1..S6 顺序与 names[]/g_stepEvents[] 一一对应
    const PFN_STEP fns[kStepCount] = {
        &StepProtRW, &StepEncrypt, &StepWait, &StepDecrypt, &StepRestoreProtect, &StepSignal
    };
    for (DWORD i = 0; i < kStepCount; ++i) {  // 只改 Rip/Rsp/Rcx，其余保留捕获值
        g_stepCtx[i] = g_baseCtx;
        // Rsp 指向 [T-8]=ntdll 返回地址，使步骤函数 ret 后与正常回调返回一致
        g_stepCtx[i].Rsp = g_stepReturnRsp;
        // Rip 设为对应步骤包装函数，由 NtContinue 恢复执行
        g_stepCtx[i].Rip = reinterpret_cast<DWORD64>(fns[i]);
        // x64 Microsoft ABI 经 RCX 传递 SharedState*
        g_stepCtx[i].Rcx = reinterpret_cast<DWORD64>(&g_state);
        // 清零 Rdx/R8/R9，避免捕获值被误当作参数
        g_stepCtx[i].Rdx = g_stepCtx[i].R8 = g_stepCtx[i].R9 = 0;
        // 声明完整上下文，确保 NtContinue 恢复全部寄存器
        g_stepCtx[i].ContextFlags = CONTEXT_FULL;
    }
    // 手动重置完成事件，由 S6 的 StepSignal 置位
    g_state.DoneEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
}
```
条件：见卡头前提；捕获回调需在 5000 ms 内置事件且返回槽 `[T-8]` 可用，`_ReturnAddress()` 须落在 `ntdll` 内；捕获失败按 `E_VERIFY`(3) 或 `E_TIMEOUT`(2) 退出，`CreateEventW` 失败退出 2（`E_INTERNAL`）。
检测/噪声：`CreateTimerQueueTimer(WT_EXECUTEINTIMERTHREAD|WT_EXECUTEONLYONCE)` 使回调在 `TppWorkerThread` 上以 APC 执行，随后 `DeleteTimerQueueTimer(..., INVALID_HANDLE_VALUE)` 同步删除；`capture.ok` 记录同步捕获成功。

### 15. 六步上下文链顺序驱动与逐事件确认

本段从 `run` 抽出 `runStepChain`：按 S1..S6 顺序为每步创建一次性 `NtContinueCallback` 计时器，等待对应步事件后同步删除计时器，并检查 `NTSTATUS`、保护变更、解密摘要与状态日志一致性；每步完成记对应事件日志。

```cpp
// Ekko计时器.cpp 第 15/16 段：六步上下文链顺序驱动与逐事件确认
// runStepChain：按固定顺序驱动六步上下文链并逐步确认；输入 Options（仅用 sleepMs 计算 S3 等待上限），无返回值。
// 失败分支：计时器创建失败 E_PERM(4)/E_INTERNAL(2)、步事件等待超时 E_TIMEOUT(2)、NtContinue 返回非 0 或 S1/S4 状态不符 E_VERIFY(3)；抛出后由 RecoveryGuard 强制恢复。
void runStepChain(const Options& o) {
    if (!g_state.DoneEvent) throw CardError(2, "E_INTERNAL", "CreateEventW(done) failed");    // 顺序驱动：每步 CreateTimerQueueTimer -> 等待步事件 -> DeleteTimerQueueTimer，
    // 事件名与 g_stepEvents[] 下标及 fns[] 步骤一一对应
    // 消除上游 Ekko 100–600 ms 固定间隔在系统负载下的重叠竞态。
    const char* names[kStepCount] = {"protect.rw", "region.encrypted", "region.wait",
                                     "region.decrypted", "protect.restored", "chain.done"};
    for (DWORD i = 0; i < kStepCount; ++i) {
        // 每步清零 NTSTATUS，避免上一步的残留值影响判定
        InterlockedExchange(&g_lastNtStatus, 0);
        // 记录当前步号，供 NtContinueCallback 异常返回时置对应事件
        InterlockedExchange(&g_currentStep, static_cast<LONG>(i));
        HANDLE hTimer = nullptr;
        // 一次性计时器以 &g_stepCtx[i] 为参数调 NtContinueCallback
        if (!CreateTimerQueueTimer(&hTimer, g_queue, NtContinueCallback, &g_stepCtx[i],
                                   0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE)) {
            DWORD e = GetLastError();
            // 权限拒绝归 E_PERM(4)，其余归 E_INTERNAL(2)
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateTimerQueueTimer(step) failed: " + winErr(e));
        }
        g_stepTimers[i] = hTimer;
        // S3 需覆盖 sleepMs 等待，额外留 15 秒调度余量
        DWORD wr = WaitForSingleObject(g_stepEvents[i], (i == 2) ? (o.sleepMs + 15000) : 5000);
        // 删除失败仅记 WARN，后续仍以步事件判定结果
        if (!DeleteTimerQueueTimer(g_queue, hTimer, INVALID_HANDLE_VALUE))  // 主线程同步删除
            // 删除失败仅记 WARN，不直接中断链，后续仍检查步事件
            emitLog(2, "WARN", "timer.deleted", 2, "DeleteTimerQueueTimer reported failure");
        // 清空槽位，防止异常路径重复删除同一句柄
        g_stepTimers[i] = nullptr;
        // 步事件未置位表示捕获/执行超时，按 E_TIMEOUT 触发强制恢复
        if (wr != WAIT_OBJECT_0) throw CardError(2, "E_TIMEOUT", "step event wait timed out");
        // NtContinue 返回非 0 表示上下文非法，按 E_VERIFY 触发强制恢复
        if (g_lastNtStatus) throw CardError(3, "E_VERIFY", "NtContinue returned non-zero status");
        // 步完成后清除当前步号
        InterlockedExchange(&g_currentStep, -1);
        // 记录本步完成事件，便于与页保护/内存采样时间戳对齐
        emitLog(1, "INFO", names[i], 0, std::string("step finished: ") + names[i]);
        // S1 后未登记 ProtChanged 表明 RW 降权未真正完成
        if (i == 0 && !g_state.ProtChanged) throw CardError(3, "E_VERIFY", "VirtualProtect(RW) did not complete");
        // S4 后 IntegrityOk 为 0 表明解密后摘要与加密前不符
        if (i == 3 && !g_state.IntegrityOk) throw CardError(3, "E_VERIFY", "post-decrypt digest mismatch");
    }
}
```
条件：见卡头前提；第 3 步（S3 睡眠）等待上限为 `sleepMs+15000`，其余步为 5000 ms；`CreateTimerQueueTimer` 遇 `ERROR_ACCESS_DENIED` 退出 4（`E_PERM`），其他创建失败/等待超时退出 2（`E_TIMEOUT`/`E_INTERNAL`），`NtContinue` 非 0 或状态校验失败退出 3（`E_VERIFY`）。
检测/噪声：每轮共创建并删除 6 个 `WT_EXECUTEINTIMERTHREAD` 计时器，回调在 `TppWorkerThread` 上执行 `NtContinue`；S1/S5 产生页保护翻转，S3 期间目标页为 `PAGE_READWRITE` 且内容为密文，期间 `stderr` 依次输出 `protect.rw`、`region.encrypted`、`region.wait`、`region.decrypted`、`protect.restored`、`chain.done`。

### 16. 链完成收尾、run 编排与 main 异常兜底

本段包含 `finishAndCleanup`（核对 `ProtChanged`/`XoredBytes` 日志已归零、删除计时器队列、关闭事件、释放自动演示区并清 `g_busy`）、重构后的 `run` 编排（按原执行顺序调用各职责辅助函数并持有 `RecoveryGuard`）以及 `main` 的分层异常兜底。

```cpp
// Ekko计时器.cpp 第 16/16 段：链完成收尾、run 编排与 main 异常兜底
// finishAndCleanup：六步链成功后的正常收尾；核对状态日志已清零，删除计时器队列并关闭全部事件，释放自有演示区、清 g_busy 与 chain.ok 日志。
// 无返回值；若 ProtChanged 或 XoredBytes 仍非 0 则抛 CardError(3,"E_VERIFY")，由仍存活的 RecoveryGuard 执行强制恢复。
void finishAndCleanup(bool ownsRegion) {
    // 链完成后保护与加密日志都应归零，否则说明状态不一致
    if (g_state.ProtChanged || g_state.XoredBytes)
        throw CardError(3, "E_VERIFY", "state journal not clean after chain completion");
    // 删除计时器队列（各步骤计时器已在 runStepChain 内逐个删除）
    DeleteTimerQueue(g_queue); g_queue = nullptr;
    // 关闭 6 个步事件句柄并清空数组，避免重复关闭
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepEvents[i]) { CloseHandle(g_stepEvents[i]); g_stepEvents[i] = nullptr; }
    // 关闭 S6 使用的完成事件
    if (g_state.DoneEvent) { CloseHandle(g_state.DoneEvent); g_state.DoneEvent = nullptr; }
    // 关闭捕获事件
    if (g_captureEvent) { CloseHandle(g_captureEvent); g_captureEvent = nullptr; }
    // 仅释放本程序自动分配的演示区，外部指定区不释放
    if (ownsRegion) VirtualFree(g_state.Base, 0, MEM_RELEASE);
    // 清空目标登记，防止后续误用已释放地址
    g_state.Base = nullptr; g_state.Length = 0;
    // 释放重入锁，允许下一次运行
    InterlockedExchange(&g_busy, 0);
}
// run：主流程编排；先取系统信息并校验 x64/页大小，再解析命令行、合并配置、按需只读自检；正式路径解析 ntdll 导出、抢占重入锁并构造 RecoveryGuard，随后顺序调用各职责辅助函数。
// 返回值：--selftest 成功为 0，正常六步链完成为 0；任何阶段失败以 CardError 抛出，由 main 写 fatal 并返回对应退出码 1–4。
int run(int argc, char** argv) {
    // 填充 dwPageSize 等系统信息，供后续参数校验与逐页操作使用
    GetSystemInfo(&g_sysInfo);
#ifndef _WIN64
    // 32 位构建下 CONTEXT 与 Rsp 布局不同，直接拒绝
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    // Baseline[] 与演示掩码分块假设 4096 字节页，页大小不符即拒绝
    if (g_sysInfo.dwPageSize != 4096)
        throw CardError(3, "E_VERIFY", "unexpected page size; Baseline array assumes 4096 bytes");
    // 命令行解析在页大小校验之后，确保对齐校验使用实际 dwPageSize
    Options o = parseArgs(argc, argv);    // D02 四层优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏。
    std::string finalLevel = loadConfig(o);
    // 按四层合并结果记录日志级别与 selftest 标记，不含配置原文
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + finalLevel + " selftest=" + (o.selftest ? "1" : "0"));    // --selftest：只做读查询，不分配、不改保护、不排定时器、不改任何内存。
    buildExclusions();
    if (o.selftest) {
        runSelftest(o);
        return 0;
    }
    HMODULE ntdll = resolveNtdllAndEnter();
    // 守卫在 g_busy 抢占成功后构造，覆盖其后的全部初始化与链执行阶段
    RecoveryGuard guard;
    bool ownsRegion = initEventsAndTarget(o);
    captureTimerContext(ntdll);
    buildStepContexts();
    runStepChain(o);
    finishAndCleanup(ownsRegion);
    // 全部资源清理完毕才豁免守卫，避免正常路径误报 recovery.forced
    guard.dismissed = true;
    emitLog(1, "INFO", "chain.ok", 0, "sleep obfuscation chain finished; timers deleted");
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一向 stderr 写 fatal 日志并返回 D02 退出码 0–4。
// CardError 原样透传 code 与「shortCode: detail」；标准异常与未知异常归 E_INTERNAL(2)，不输出未知异常内容。
int main(int argc, char** argv) {
    // 业务逻辑与异常抛出集中在 run，main 只负责统一日志与退出码
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按 CardError 自带退出码与短码输出 fatal
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，由守卫完成强制恢复
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`finishAndCleanup` 须在六步链全部成功且无待恢复状态后调用；`guard.dismissed = true` 只在所有清理完成后设置，此前任何异常都会触发 `RecoveryGuard` 强制恢复。
检测/噪声：成功路径产生 `chain.ok` 及自动演示区 `VirtualFree` 释放；`main` 的 `fatal` 日志按 `CardError` 的 code/shortCode 或 C++ 异常分类输出 rc=0–4，不写目标字节、密钥或绝对地址；`--help` 与 `--selftest` 不创建计时器。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不查询内存 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、`VirtualQuery` 页范围校验与排除列表核对，`stdout` 输出 `selftest ok: mode=... pages=... exclusions=... no_memory_write=1`；不分配内存、不改保护、不排定时器 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常 6 步链 | 捕获计时器线程上下文 → 逐事件确认执行 `ProtRW`/`Encrypt`/`Wait`/`Decrypt`/`Restore`/`Signal` → 删除 6 个计时器与队列 → 释放自动演示区 | 0 | `E_OK`（`capture.ok`/`region.encrypted`/`protect.restored`/`chain.ok`） |
| 目标区与排除区重叠、非 `MEM_PRIVATE`/非已提交/非可执行、页数超 4096 | 在 `VirtualProtect` 之前拒绝，不改任何内存 | 3 | `E_VERIFY`（`fatal`） |
| `RtlCaptureContext` 回调超时、返回槽不可写或 `_ReturnAddress()` 不在 `ntdll` | 删除捕获计时器并退出，不进入 6 步链 | 2 或 3 | `E_TIMEOUT` / `E_VERIFY` |
| `NtContinue` 返回非 0 `NTSTATUS` 或任一步完成事件等待超时 | `RecoveryGuard` 按 `XoredBytes` 解密、逐页恢复基线、非阻塞删除计时器与队列 | 2 或 3 | `E_TIMEOUT` / `E_VERIFY`（`recovery.forced`） |
| 解密后 FNV-1a 摘要不符 | 判定页内容被外部改写或上下文错乱，记 `E_VERIFY` 并触发强制恢复 | 3 | `E_VERIFY`（`recovery.forced`） |
| `VirtualProtect` 或 `VirtualAlloc` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` | 不写目标区（若在 S1 之后则按日志尝试回滚），按权限错误退出（CFG/ACG/CET 环境下的预期失败面，未实测） | 4 | `E_PERM`（`fatal`） |
| 重入、非 x64、页大小非 4096、`ntdll.dll` 不在 System32 或导出不在 `ntdll` | `InterlockedCompareExchange` 拒绝重入；其余运行期拒绝，不改保护 | 3 | `E_VERIFY` |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| `--log-level` 非枚举、`--sleep-ms`/`--demo-size`/`--target-size` 越界、目标基址非页对齐或成对参数缺失 | 参数校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [检测映射](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1–5 节、[机制与源码拆解](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 7、9 节与 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **页保护翻转与非可执行页**：`VirtualProtect`/`NtProtectVirtualMemory` 把目标 `MEM_PRIVATE` 页从 `PAGE_EXECUTE_READWRITE`（`0x40`）或 `PAGE_EXECUTE_READ`（`0x20`）降为 `PAGE_READWRITE`（`0x04`），睡眠期持续 `SleepMs`，唤醒后逐页恢复基线。`VirtualQuery` 的 `MEMORY_BASIC_INFORMATION.Protect`/`State`/`Type` 连续采样（10–100 ms 间隔）可见 `RX/RWX → RW → RX/RWX` 翻转；ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory` 事件可带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与 `CallStack`/`Rip`（字段随 build 变化，需 Anti-Malware PPL/LightProtection 消费权限）。Sysmon 无「页保护切换」通用事件，不能凭「无 Sysmon 告警」判无行为。对应规则名与阈值**写卡时回填**。
- **定时器回调与等待链**：`CreateTimerQueueTimer(..., WT_EXECUTEINTIMERTHREAD|WT_EXECUTEONLYONCE)` 使回调以 APC 形式在计时器线程（`TppWorkerThread`）执行，本卡每轮创建 1 个捕获 + 6 个 `NtContinue` 一次性计时器并逐个 `DeleteTimerQueueTimer`。可观测点：内核 ETW `Microsoft-Windows-Kernel-Process` 的线程创建/退出（短生命周期 `TppWorkerThread`）、`Microsoft-Windows-Kernel-Timer`（依版本）的定时器对象、ETW-TI 中的 `NtQueueApcThread`/`NtContinue`（如该 build 提供，且同一计时器线程短时间多次出现 `NtContinue`）、句柄/对象枚举中瞬时增加的 timer-queue 对象，以及线程 `WaitReason`（睡眠期等待线程为 `DelayExecution`/`UserRequest`，`TppWorkerThread` 上出现非常规执行帧）。调用栈若止于 `ntdll!NtContinue` 或私有/非模块地址是上下文链线索；`RtlVirtualUnwind` 对无 unwind 信息的手写栈可能断帧。对应规则名与阈值**写卡时回填**。
- **内存扫描在睡眠期与唤醒期的差异**：睡眠窗口内页为 `PAGE_READWRITE`、`MEM_PRIVATE`，内容经位置相关异或变为无 `MZ`/PE 头、无字符串与 opcode 特征的高熵区，按「私有可执行页」枚举的扫描（pe-sieve 类）跳过；但页仍可读，高熵与「同一区前后熵值跳变」可启发式命中，误报来自 JIT、压缩数据与加密缓存。唤醒后保护恢复、字节解密，扫描器在明文窗口可看到确定性测试模式与摘要匹配的内容。`ETW-TI`、`VirtualQuery` 快照与内存扫描三者需按时间戳对齐，不能只看单次快照。对应规则名与阈值**写卡时回填**。
- **Sysmon 与关联事件**：同进程自改页与计时器回调通常**不产生** Sysmon 8（`CreateRemoteThread`）、10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8）；直接运行靶场 EXE 时可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（含命令行时）。睡眠混淆本身不加载新模块，Sysmon 7（`ImageLoad`：`ImageLoaded`、`Signed`）不直接命中。字段与配置见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)、[Windows 日志分析](../../../../Windows日志分析/README.md)；周边规则方向见 [Sigma 规则 README](../../../../Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../YARA文件规则/README.md)。
- **ATT&CK 回填**：`T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>；关联内存驻留代码在睡眠期加密/恢复的形态）与 `T1027`（Obfuscated Files or Information，<https://attack.mitre.org/techniques/T1027/>；关联内存内容加密以规避特征扫描），另链 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 程序内正常清理：6 个一次性计时器在每步完成后用 `DeleteTimerQueueTimer(hQueue, hTimer, INVALID_HANDLE_VALUE)` 同步删除，捕获计时器同样删除，随后 `DeleteTimerQueue(g_queue)` 并关闭所有事件；自动分配的演示区用 `VirtualFree(..., MEM_RELEASE)` 释放，外部 `--target-base` 指定的区域不释放。
- 异常强制恢复：任何 `CardError`、C++ 异常或 `/EHa` 捕获的 SEH 异常都会触发 `RecoveryGuard` 析构，按 `XoredBytes` 对已异或前缀逆运算，逐页用 `Baseline[]` 恢复保护，非阻塞删除残留计时器与队列并关闭事件，记 `recovery.forced`。若恢复失败（页面不可读或 `VirtualProtect` 被拒），终止已确认的自建靶场进程或恢复测试虚拟机快照；不手工改写系统 DLL。
- 复验方法：用 `--selftest` 不改动内存地核对配置与排除区；正式运行后检查 `stderr` 最后一条 `chain.ok` 或 `recovery.forced`、确认 `g_busy` 随进程退出释放、演示区不再存在；若对外部指定区复验，用 `VirtualQuery` 核对每页 `Protect` 与运行前一致、字节 FNV-1a 摘要与运行前一致。
- 删除测试产物：删除编译产生的 `Ekko计时器.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)（R-C2X-37 需求行与交付约定）、[免杀与终端规避代码卡 README](../../README.md)（`规避/sleep/` 用途与 R-C2X-37 行；本次按限制只写卡文件，未改 README 与交接表）。
- [机制与源码拆解：睡眠混淆与内存加密](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)、[检测映射：睡眠混淆与内存加密](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)、[上游原文/README.md](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/README.md)、[来源说明：睡眠混淆与内存加密](../../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)：Ekko 六步链、上下文链语义、排除区与扫描观测面、上游许可与未执行声明（均为静态阅读，未实机验证）。
- [CreateTimerQueueTimer function](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/threadpoollegacyapiset/nf-threadpoollegacyapiset-createtimerqueuetimer.md)、[VirtualProtect function](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md)：`WT_EXECUTEINTIMERTHREAD` 的 APC 语义、`DueTime`/`Period`/`WT_EXECUTEONLYONCE` 与页保护参数。
- [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)、[Windows 日志分析](../../../../Windows日志分析/README.md)、[Sigma 规则 README](../../../../Sigma规则/README.md)、[YARA 文件规则 README](../../../../YARA文件规则/README.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| CreateTimerQueueTimer function (threadpoollegacyapiset.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/threadpoollegacyapiset/nf-threadpoollegacyapiset-createtimerqueuetimer> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 同上 commit，文档 `ms.date 02/05/2024` | 文档 CC BY 4.0 |
| Timer Queues / Asynchronous Procedure Calls | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/sync/timer-queues> ；<https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Ekko（Cracked5pider） | Cracked5pider | <https://github.com/Cracked5pider/Ekko> | 库内登记 commit `91c28afef00b9832cbcdddcee0298d32448a993a`（2022-08-24）；未复制源码 | 克隆提交处无 `LICENSE`，许可待上游补充（仅作机制描述出处） |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1027 Obfuscated Files or Information | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1027/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可
本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 Ekko 源码未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例时间戳、摘要与演示区字节模式均为虚构或运行时派生。
取得日期：2026-12-22。
