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

## 代码单元：完整可编译源码

以下单文件源码自包含实现配置解析、`--selftest`、排除区与页范围校验、`RtlCaptureContext`/`NtContinue` 上下文链、改保护与可逆加密、等待后解密、逐页恢复保护、计时器删除和异常强制恢复：

```cpp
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
namespace {
// 全局状态位于 EXE 的 MEM_IMAGE 映像中，天然不在加密范围；仍显式加入排除表便于核对。
using PFN_NT_CONTINUE = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
using PFN_RTL_CAPTURE = VOID (NTAPI*)(PCONTEXT);
PFN_NT_CONTINUE g_pfnNtContinue = nullptr;
PFN_RTL_CAPTURE g_pfnRtlCapture = nullptr;
constexpr DWORD kStepCount = 6, kChunkSize = 4096, kMaxPages = 4096;
constexpr DWORD kMaxCfgBytes = 1048576, kMaxTargetBytes = 16777216, kMaxDemoBytes = 1048576;
struct SharedState;
using PFN_STEP = VOID (NTAPI*)(SharedState*);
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
// 受控错误：code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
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
// 固定字段按 D02 4.1；session_id/task_id 恒空串，不新增扩展字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"ekkosleep\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// argv 使用系统 ANSI 代码页（如 CP936），转 UTF-16 供 Win32 路径 API 使用。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// 最小 JSON 校验器（RFC 8259 子集）：拒绝 BOM、非 UTF-8、重复键、尾随内容，
// 并提取 log_level 字符串；字段类型不符时用 badType 标记以归类 E_VERIFY。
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
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, hasLevel = false;
    std::string level;
    explicit MiniJson(const std::string& t) : s(t) {}
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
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
    static void appendUtf8(std::string& o, unsigned int cp) {  // 1–4 字节 UTF-8 编码
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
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
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 代理对
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool digits() {  // 至少一位十进制数字
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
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
    bool parseValue() {
        if (++depth > 64) return false;  // 限制嵌套深度，避免栈耗尽
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {  // 顶层对象：拒绝重复键，提取 log_level
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws(); if (!parseString(key) ||
                              std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    if (key == "log_level") {
                        hasLevel = true;
                        if (p < s.size() && s[p] == '"') { if (!parseString(level)) { ok = false; break; } }
                        else { badType = true; if (!parseValue()) { ok = false; break; } }
                    } else if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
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
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    bool parse() { ws(); return parseValue() && (ws(), p == s.size()); }
};
// 排除区集合：记录名称与 [begin,end)，用于 --selftest 与运行时页范围核对。
struct Exclusion { const char* name; ULONG_PTR begin, end; };
std::vector<Exclusion> g_exclusions;
bool overlaps(ULONG_PTR a0, ULONG_PTR a1, ULONG_PTR b0, ULONG_PTR b1) {
    return a0 < a1 && b0 < b1 && a0 < b1 && b0 < a1;
}
void addExclusion(const char* name, const void* ptr, SIZE_T len) {
    ULONG_PTR b = reinterpret_cast<ULONG_PTR>(ptr);
    g_exclusions.push_back({name, b, b + len});
}
bool isInModule(HMODULE mod, const void* ptr, SIZE_T* imageSize = nullptr) {
    if (!mod) return false;
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(mod);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(
        reinterpret_cast<const BYTE*>(mod) + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    if (imageSize) *imageSize = nt->OptionalHeader.SizeOfImage;
    ULONG_PTR b = reinterpret_cast<ULONG_PTR>(mod), p = reinterpret_cast<ULONG_PTR>(ptr);
    return p >= b && p < b + nt->OptionalHeader.SizeOfImage;
}
// 构造排除列表：当前线程栈、上下文数组、返回槽、密钥与共享状态、EXE 与 ntdll 映像。
void buildExclusions() {
    g_exclusions.clear();
    ULONG_PTR lo = 0, hi = 0;
    GetCurrentThreadStackLimits(&lo, &hi);  // x64 栈向低地址增长
    addExclusion("current_thread_stack", reinterpret_cast<const void*>(lo), hi > lo ? hi - lo : 0);
    addExclusion("context_array", &g_stepCtx, sizeof(g_stepCtx));
    addExclusion("captured_context", &g_baseCtx, sizeof(g_baseCtx));
    addExclusion("shared_state_key_and_journal", &g_state, sizeof(g_state));
    if (g_stepReturnRsp) addExclusion("context_return_slot", reinterpret_cast<const void*>(g_stepReturnRsp), 8);
    HMODULE mods[2] = {GetModuleHandleW(nullptr), GetModuleHandleW(L"ntdll.dll")};
    const char* names[2] = {"current_image_routines", "ntdll_dispatch_routines"};
    for (int i = 0; i < 2; ++i) {
        SIZE_T sz = 0;
        if (isInModule(mods[i], mods[i], &sz)) addExclusion(names[i], mods[i], sz);
    }
}
// 逐页校验：MEM_COMMIT + MEM_PRIVATE + 可执行保护，且与所有排除区无交集。
void verifyTargetRange(PVOID base, SIZE_T length, DWORD pageSize, DWORD maxPages) {
    if (!base || !length || length % pageSize || (reinterpret_cast<ULONG_PTR>(base) % pageSize))
        throw CardError(1, "E_ARG", "target base/size must be page aligned");
    DWORD pages = static_cast<DWORD>(length / pageSize);
    if (pages > maxPages) throw CardError(3, "E_VERIFY", "target page count exceeds 4096");
    ULONG_PTR t0 = reinterpret_cast<ULONG_PTR>(base), t1 = t0 + length;
    for (const auto& ex : g_exclusions)
        if (overlaps(t0, t1, ex.begin, ex.end))
            throw CardError(3, "E_VERIFY", std::string("target overlaps exclusion: ") + ex.name);
    for (DWORD i = 0; i < pages; ++i) {
        MEMORY_BASIC_INFORMATION mbi{};
        ULONG_PTR a = t0 + static_cast<SIZE_T>(i) * pageSize;
        if (VirtualQuery(reinterpret_cast<LPCVOID>(a), &mbi, sizeof(mbi)) != sizeof(mbi) ||
            mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE)
            throw CardError(3, "E_VERIFY", "target page is not committed MEM_PRIVATE");
        // VirtualQuery 的 BaseAddress 可低于当前页；核对当前页完整落在该区域内。
        SIZE_T off = static_cast<SIZE_T>(a - reinterpret_cast<ULONG_PTR>(mbi.BaseAddress));
        DWORD p = mbi.Protect;
        if (off >= mbi.RegionSize || mbi.RegionSize - off < pageSize ||
            (p != PAGE_EXECUTE_READWRITE && p != PAGE_EXECUTE_READ &&
             p != PAGE_EXECUTE_WRITECOPY && p != PAGE_EXECUTE))
            throw CardError(3, "E_VERIFY", "target page out of region or not executable");
    }
}
// FNV-1a 64 仅用于核对「解密后字节与加密前一致」，不是完整性签名。
UINT64 fnv1a64(const BYTE* p, SIZE_T n) {
    UINT64 h = 14695981039346656037ULL;
    for (SIZE_T i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}
// 位置相关重复异或：连续调用两次同一区间即还原；分块时由 XoredBytes 记录进度。
void xorRange(BYTE* p, SIZE_T n, const BYTE key[16], SIZE_T startOff) {
    for (SIZE_T i = 0; i < n; ++i) p[i] ^= key[(startOff + i) & 15];
}
// SplitMix64 从运行时易变值派生 16 字节演示掩码；无硬编码密钥，无密码学保证。
UINT64 splitMix64(UINT64& x) {
    UINT64 z = (x += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}
void deriveDemoKey(BYTE key[16], PVOID base) {
    UINT64 seed = static_cast<UINT64>(GetTickCount64()) ^
                  (static_cast<UINT64>(GetCurrentProcessId()) << 17) ^
                  (static_cast<UINT64>(GetCurrentThreadId()) << 37) ^ reinterpret_cast<UINT64>(base);
    UINT64 v = 0;
    for (int i = 0; i < 16; ++i) {
        if (!(i & 7)) v = splitMix64(seed);
        key[i] = static_cast<BYTE>(v >> (8 * (i & 7)));
    }
}
// 由 NtContinue 调入的 6 个步骤包装函数：只经 RCX 收 SharedState*，位于 EXE 映像（排除区）。
// 返回地址为计时器派发器，ret 后与正常 WT_EXECUTEINTIMERTHREAD 回调返回姿态一致。
#define NOINLINE __declspec(noinline)
NOINLINE VOID NTAPI StepProtRW(SharedState* s) {  // S1：RX/RWX -> PAGE_READWRITE（非可执行）
    DWORD old = 0;
    BOOL ok = VirtualProtect(s->Base, s->Length, PAGE_READWRITE, &old);
    s->LastError = ok ? 0 : GetLastError();
    if (ok) InterlockedExchange(&s->ProtChanged, 1);
    SetEvent(g_stepEvents[0]);
}
// S2：只在 RW 窗口内异或，按块记 XoredBytes
NOINLINE VOID NTAPI StepEncrypt(SharedState* s) {  // S2：只在 RW 窗口内异或，按块记 XoredBytes
    auto* p = static_cast<BYTE*>(s->Base);
    s->XoredBytes = 0;
    for (SIZE_T off = 0; off < s->Length; off += kChunkSize) {
        SIZE_T n = std::min<SIZE_T>(kChunkSize, s->Length - off);
        xorRange(p + off, n, s->Key, off);
        s->XoredBytes = off + n;
    }
    InterlockedExchange(&s->Encrypted, 1);
    SetEvent(g_stepEvents[1]);
}
NOINLINE VOID NTAPI StepWait(SharedState* s) {  // S3：非可警告等待；回调内禁止 alertable wait
    s->WaitResult = WaitForSingleObject(GetCurrentProcess(), s->SleepMs);
    SetEvent(g_stepEvents[2]);
}
NOINLINE VOID NTAPI StepDecrypt(SharedState* s) {  // S4：按日志逆运算并核对明文摘要
    auto* p = static_cast<BYTE*>(s->Base);
    SIZE_T done = static_cast<SIZE_T>(s->XoredBytes);
    for (SIZE_T off = 0; off < done; off += kChunkSize)
        xorRange(p + off, std::min<SIZE_T>(kChunkSize, done - off), s->Key, off);
    s->XoredBytes = 0;
    InterlockedExchange(&s->Encrypted, 0);
    InterlockedExchange(&s->IntegrityOk, fnv1a64(p, s->Length) == s->OrigHash ? 1 : 0);
    SetEvent(g_stepEvents[3]);
}
NOINLINE VOID NTAPI StepRestoreProtect(SharedState* s) {  // S5：逐页恢复基线，不统一写 RWX
    BOOL allOk = TRUE;
    auto* p = static_cast<BYTE*>(s->Base);
    for (DWORD i = 0; i < s->PageCount; ++i) {
        DWORD tmp = 0;
        if (!VirtualProtect(p + static_cast<SIZE_T>(i) * s->PageSize,
                            s->PageSize, s->Baseline[i], &tmp)) {
            s->LastError = GetLastError(); allOk = FALSE; break;
        }
    }
    if (allOk) InterlockedExchange(&s->ProtChanged, 0);
    SetEvent(g_stepEvents[4]);
}
NOINLINE VOID NTAPI StepSignal(SharedState* s) {  // S6：置完成事件
    SetEvent(s->DoneEvent);
    SetEvent(g_stepEvents[5]);
}
// 捕获回调：在计时器线程栈上选 16 字节对齐 T，令上下文链 Rsp=T-8（函数入口 Rsp%16==8），
// 并把 _ReturnAddress()（ntdll 派发器返回地址）写入 [T-8]；须验证槽在已提交 RW 栈页内。
VOID CALLBACK CaptureCallback(PVOID, BOOLEAN) {
    g_pfnRtlCapture(&g_baseCtx);
    g_captureRetAddr = reinterpret_cast<ULONG_PTR>(_ReturnAddress());
    ULONG_PTR capRsp = static_cast<ULONG_PTR>(g_baseCtx.Rsp);
    ULONG_PTR slot = (capRsp & ~static_cast<ULONG_PTR>(15)) - 8;  // 令 Rsp=slot 满足入口 Rsp%16==8
    ULONG_PTR lo = 0, hi = 0;
    GetCurrentThreadStackLimits(&lo, &hi);
    MEMORY_BASIC_INFORMATION mbi{};
    if (slot < lo || slot + 8 > hi ||
        VirtualQuery(reinterpret_cast<LPCVOID>(slot), &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE ||
        (mbi.Protect != PAGE_READWRITE && mbi.Protect != PAGE_EXECUTE_READWRITE))
        InterlockedExchange(&g_captureError, 3);  // E_VERIFY：栈槽不可用
    else { *reinterpret_cast<ULONG_PTR*>(slot) = g_captureRetAddr; g_stepReturnRsp = slot; }
    InterlockedExchange(&g_captureDone, 1);
    SetEvent(g_captureEvent);
}
// 正常路径经步骤包装函数 ret 回 ntdll，不会执行 NtContinue 之后的语句；
// 若上下文非法导致 NtContinue 返回，则记录 NTSTATUS 并置步事件避免主线程挂死。
VOID CALLBACK NtContinueCallback(PVOID Param, BOOLEAN) {
    NTSTATUS st = g_pfnNtContinue(static_cast<PCONTEXT>(Param), FALSE);
    InterlockedExchange(&g_lastNtStatus, static_cast<LONG>(st));
    LONG idx = InterlockedCompareExchange(&g_currentStep, -1, -1);
    if (idx >= 0 && idx < static_cast<LONG>(kStepCount)) SetEvent(g_stepEvents[idx]);
}
bool ntdllFromSystem32(HMODULE ntdll) {  // 核对模块路径，防 DLL 搜索顺序劫持
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!GetModuleFileNameW(ntdll, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p(path), s(sys);
    auto lower = [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); };
    std::transform(p.begin(), p.end(), p.begin(), lower);
    std::transform(s.begin(), s.end(), s.begin(), lower);
    if (s.empty() || s.back() != L'\\') s += L'\\';
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
// 异常路径强制恢复：按 XoredBytes 逆运算、逐页恢复 Baseline、非阻塞删计时器与队列。
// 恢复本身不抛异常；若页面不可读或 VirtualProtect 被拒，由上层提示重启靶场进程。
void forceRecover(const char* reason) {
    bool decrypted = false, restored = false;
    auto* p = static_cast<BYTE*>(g_state.Base);
    if (p && g_state.XoredBytes > 0) {  // 只逆运算已异或前缀
        SIZE_T done = static_cast<SIZE_T>(g_state.XoredBytes);
        for (SIZE_T off = 0; off < done; off += kChunkSize)
            xorRange(p + off, std::min<SIZE_T>(kChunkSize, done - off), g_state.Key, off);
        g_state.XoredBytes = 0; InterlockedExchange(&g_state.Encrypted, 0); decrypted = true;
    }
    if (p && g_state.ProtChanged && g_state.PageCount > 0) {  // 逐页恢复 Baseline
        restored = true;
        for (DWORD i = 0; i < g_state.PageCount; ++i) {
            DWORD tmp = 0;
            if (!VirtualProtect(p + static_cast<SIZE_T>(i) * g_state.PageSize,
                                g_state.PageSize, g_state.Baseline[i], &tmp)) { restored = false; break; }
        }
        if (restored) InterlockedExchange(&g_state.ProtChanged, 0);
    }
    if (g_queue) {
        for (DWORD i = 0; i < kStepCount; ++i)
            if (g_stepTimers[i]) { DeleteTimerQueueTimer(g_queue, g_stepTimers[i], nullptr); g_stepTimers[i] = nullptr; }
        if (g_captureTimer) { DeleteTimerQueueTimer(g_queue, g_captureTimer, nullptr); g_captureTimer = nullptr; }
        DeleteTimerQueue(g_queue); g_queue = nullptr;
    }
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepEvents[i]) { CloseHandle(g_stepEvents[i]); g_stepEvents[i] = nullptr; }
    if (g_captureEvent) { CloseHandle(g_captureEvent); g_captureEvent = nullptr; }
    emitLog(2, "WARN", "recovery.forced", decrypted && restored ? 2 : 3,
            std::string("forced recovery: ") + reason +
            (decrypted && restored ? "; decrypt and protection restore attempted" : "; partial recovery, restart lab process"));
    InterlockedExchange(&g_busy, 0);
}
struct RecoveryGuard {
    bool dismissed = false;
    ~RecoveryGuard() { if (!dismissed) forceRecover("unexpected exit path"); }
};
struct Options {
    std::string configPath, logLevel;
    bool explicitConfig = false, cliLogLevel = false, selftest = false;
    bool hasTargetBase = false, hasTargetSize = false;
    DWORD sleepMs = 10000, demoSize = 4096;
    ULONG_PTR targetBase = 0; SIZE_T targetSize = 0;
};
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v; return true;
}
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
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--sleep-ms" || a == "--demo-size" || a == "--target-size") {
            UINT64 v = 0, lo = 4096, hi = a == "--demo-size" ? kMaxDemoBytes : kMaxTargetBytes;
            DWORD align = g_sysInfo.dwPageSize;
            if (a == "--sleep-ms") { lo = 1; hi = 300000; align = 1; }
            if (!parseU64(need(a.c_str()), v) || v < lo || v > hi || v % align)
                throw CardError(1, "E_ARG", (a + " out of range or not aligned").c_str());
            if (a == "--sleep-ms") o.sleepMs = static_cast<DWORD>(v);
            else if (a == "--demo-size") o.demoSize = static_cast<DWORD>(v);
            else { o.targetSize = static_cast<SIZE_T>(v); o.hasTargetSize = true; }
        } else if (a == "--target-base") {
            const char* v = need("--target-base");
            UINT64 n = 0;
            if (std::strncmp(v, "0x", 2) && std::strncmp(v, "0X", 2))
                throw CardError(1, "E_ARG", "--target-base must start with 0x");
            for (const char* p = v + 2; *p; ++p) {
                int d = std::isdigit(static_cast<unsigned char>(*p)) ? *p - '0' :
                        (*p >= 'a' && *p <= 'f') ? *p - 'a' + 10 :
                        (*p >= 'A' && *p <= 'F') ? *p - 'A' + 10 : -1;
                if (d < 0 || n > (UINT64_MAX - static_cast<UINT64>(d)) / 16)
                    throw CardError(1, "E_ARG", "--target-base hex digits invalid");
                n = n * 16 + static_cast<UINT64>(d);
            }
            if (n % g_sysInfo.dwPageSize) throw CardError(1, "E_ARG", "--target-base not page aligned");
            o.targetBase = static_cast<ULONG_PTR>(n); o.hasTargetBase = true;
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    if (o.hasTargetBase != o.hasTargetSize)
        throw CardError(1, "E_ARG", "--target-base and --target-size must be specified together");
    return o;
}
int run(int argc, char** argv) {
    GetSystemInfo(&g_sysInfo);
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    if (g_sysInfo.dwPageSize != 4096)
        throw CardError(3, "E_VERIFY", "unexpected page size; Baseline array assumes 4096 bytes");
    Options o = parseArgs(argc, argv);    // D02 四层优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
    const char* envCfg = std::getenv("CSKF_CONFIG");
    std::wstring cfgPath = !o.configPath.empty() ? toWide(o.configPath.c_str()) :
        (envCfg && *envCfg) ? (o.explicitConfig = true, toWide(envCfg)) : toWide(CSKF_CONFIG_DEFAULT);
    std::string jsonLevel, text;  // text 存活至 MiniJson 解析结束
    bool jsonHasLevel = false;
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (o.explicitConfig) throw CardError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.load", 1, "default config missing; skipped", winErr(e).c_str());
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "config read failed: " + winErr(e));
            }
            if (!got) break;
            if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        CloseHandle(h);
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
        MiniJson j(text);
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or trailing content");
        if (j.badType) throw CardError(3, "E_VERIFY", "log_level must be a string");
        jsonHasLevel = j.hasLevel; jsonLevel = j.level;
    }
    emitLog(1, "INFO", "config.load", 0, "config layer resolved");
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    std::string finalLevel = o.cliLogLevel ? o.logLevel :
        (envLevel && *envLevel) ? std::string(envLevel) :
        jsonHasLevel ? jsonLevel : std::string(CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(finalLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + finalLevel + " selftest=" + (o.selftest ? "1" : "0"));    // --selftest：只做读查询，不分配、不改保护、不排定时器、不改任何内存。
    buildExclusions();
    if (o.selftest) {
        emitLog(1, "INFO", "selftest.begin", 0, "read-only range and exclusion check");
        if (o.hasTargetBase)
            verifyTargetRange(reinterpret_cast<PVOID>(o.targetBase), o.targetSize,
                              g_sysInfo.dwPageSize, kMaxPages);
        else if (o.demoSize % g_sysInfo.dwPageSize)
            throw CardError(1, "E_ARG", "--demo-size not page aligned");
        unsigned long long pages = o.hasTargetBase ? o.targetSize / g_sysInfo.dwPageSize :
                                                     o.demoSize / g_sysInfo.dwPageSize;
        emitLog(1, "INFO", "selftest.ok", 0, "target=" + std::string(o.hasTargetBase ? "explicit" : "auto-alloc") +
                " pages=" + std::to_string(pages) + " exclusions=" + std::to_string(g_exclusions.size()));
        std::printf("selftest ok: mode=%s pages=%llu exclusions=%zu no_memory_write=1\n",
                    o.hasTargetBase ? "explicit" : "auto-alloc", pages, g_exclusions.size());
        return 0;
    }    // 解析并核对 ntdll 导出与 System32 路径。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll || !ntdllFromSystem32(ntdll)) throw CardError(3, "E_VERIFY", "ntdll.dll not from System32");
    g_pfnNtContinue = reinterpret_cast<PFN_NT_CONTINUE>(GetProcAddress(ntdll, "NtContinue"));
    g_pfnRtlCapture = reinterpret_cast<PFN_RTL_CAPTURE>(GetProcAddress(ntdll, "RtlCaptureContext"));
    if (!isInModule(ntdll, reinterpret_cast<const void*>(g_pfnNtContinue)) ||
        !isInModule(ntdll, reinterpret_cast<const void*>(g_pfnRtlCapture)))
        throw CardError(3, "E_VERIFY", "ntdll context exports not resolved inside ntdll");
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0)  // 重入保护
        throw CardError(3, "E_VERIFY", "another Ekko cycle is already in progress");
    RecoveryGuard guard;
    g_state.SleepMs = o.sleepMs; g_state.PageSize = g_sysInfo.dwPageSize;
    g_captureEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    for (DWORD i = 0; i < kStepCount; ++i) {
        g_stepEvents[i] = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        if (!g_stepEvents[i]) throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    }
    if (!g_captureEvent) throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    g_queue = CreateTimerQueue();
    if (!g_queue) throw CardError(2, "E_INTERNAL", "CreateTimerQueue failed");
    bool ownsRegion = false;
    if (o.hasTargetBase) {
        g_state.Base = reinterpret_cast<PVOID>(o.targetBase); g_state.Length = o.targetSize;
    } else {
        g_state.Length = o.demoSize;
        g_state.Base = VirtualAlloc(nullptr, g_state.Length, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        if (!g_state.Base) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? 4 : 2,
                            e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? "E_PERM" : "E_INTERNAL",
                            "VirtualAlloc demo region failed: " + winErr(e));
        }
        ownsRegion = true;
        auto* p = static_cast<BYTE*>(g_state.Base);
        for (SIZE_T i = 0; i < g_state.Length; ++i)
            p[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFF);  // 确定性无害测试模式，非载荷
        emitLog(1, "INFO", "region.allocated", 0, "demo MEM_PRIVATE executable region allocated",
                nullptr, static_cast<long long>(g_state.Length));
    }
    g_state.PageCount = static_cast<DWORD>(g_state.Length / g_state.PageSize);
    if (g_state.PageCount > kMaxPages) throw CardError(3, "E_VERIFY", "page count exceeds 4096");
    // 首轮校验后逐页记基线、算明文摘要、派生演示掩码。
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    auto* bytes = static_cast<BYTE*>(g_state.Base);
    for (DWORD i = 0; i < g_state.PageCount; ++i) {
        MEMORY_BASIC_INFORMATION mbi{};
        VirtualQuery(bytes + static_cast<SIZE_T>(i) * g_state.PageSize, &mbi, sizeof(mbi));
        g_state.Baseline[i] = mbi.Protect;
    }
    g_state.OrigHash = fnv1a64(bytes, g_state.Length);
    deriveDemoKey(g_state.Key, g_state.Base);
    emitLog(1, "INFO", "region.verified", 0, "baseline protection and plaintext digest captured",
            nullptr, static_cast<long long>(g_state.Length));
    emitLog(1, "INFO", "exclusion.checked", 0,
            "target range and " + std::to_string(g_exclusions.size()) + " exclusion ranges verified");    // 捕获计时器线程上下文：事件确认，不用上游 Ekko 的 50 ms 超时猜测。
    if (!CreateTimerQueueTimer(&g_captureTimer, g_queue, CaptureCallback, nullptr,
                               0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE))
        throw CardError(2, "E_INTERNAL", "CreateTimerQueueTimer(capture) failed: " +
                                        winErr(GetLastError()));
    emitLog(1, "INFO", "capture.scheduled", 0, "timer-thread context capture scheduled");
    if (WaitForSingleObject(g_captureEvent, 5000) != WAIT_OBJECT_0 ||
        !g_captureDone || g_captureError || !g_stepReturnRsp)
        throw CardError(g_captureError ? 3 : 2, g_captureError ? "E_VERIFY" : "E_TIMEOUT",
                        "RtlCaptureContext callback did not complete cleanly");
    DeleteTimerQueueTimer(g_queue, g_captureTimer, INVALID_HANDLE_VALUE);
    g_captureTimer = nullptr;
    if (!isInModule(ntdll, reinterpret_cast<const void*>(g_captureRetAddr)))
        throw CardError(3, "E_VERIFY", "captured return address is outside ntdll");
    buildExclusions();  // 二次校验：把捕获后才知道的 [T-8] 返回槽纳入排除表
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    emitLog(1, "INFO", "capture.ok", 0, "timer thread context captured; return slot validated");
    const PFN_STEP fns[kStepCount] = {
        &StepProtRW, &StepEncrypt, &StepWait, &StepDecrypt, &StepRestoreProtect, &StepSignal
    };
    for (DWORD i = 0; i < kStepCount; ++i) {  // 只改 Rip/Rsp/Rcx，其余保留捕获值
        g_stepCtx[i] = g_baseCtx;
        g_stepCtx[i].Rsp = g_stepReturnRsp;
        g_stepCtx[i].Rip = reinterpret_cast<DWORD64>(fns[i]);
        g_stepCtx[i].Rcx = reinterpret_cast<DWORD64>(&g_state);
        g_stepCtx[i].Rdx = g_stepCtx[i].R8 = g_stepCtx[i].R9 = 0;
        g_stepCtx[i].ContextFlags = CONTEXT_FULL;
    }
    g_state.DoneEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!g_state.DoneEvent) throw CardError(2, "E_INTERNAL", "CreateEventW(done) failed");    // 顺序驱动：每步 CreateTimerQueueTimer -> 等待步事件 -> DeleteTimerQueueTimer，
    // 消除上游 Ekko 100–600 ms 固定间隔在系统负载下的重叠竞态。
    const char* names[kStepCount] = {"protect.rw", "region.encrypted", "region.wait",
                                     "region.decrypted", "protect.restored", "chain.done"};
    for (DWORD i = 0; i < kStepCount; ++i) {
        InterlockedExchange(&g_lastNtStatus, 0);
        InterlockedExchange(&g_currentStep, static_cast<LONG>(i));
        HANDLE hTimer = nullptr;
        if (!CreateTimerQueueTimer(&hTimer, g_queue, NtContinueCallback, &g_stepCtx[i],
                                   0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE)) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateTimerQueueTimer(step) failed: " + winErr(e));
        }
        g_stepTimers[i] = hTimer;
        DWORD wr = WaitForSingleObject(g_stepEvents[i], (i == 2) ? (o.sleepMs + 15000) : 5000);
        if (!DeleteTimerQueueTimer(g_queue, hTimer, INVALID_HANDLE_VALUE))  // 主线程同步删除
            emitLog(2, "WARN", "timer.deleted", 2, "DeleteTimerQueueTimer reported failure");
        g_stepTimers[i] = nullptr;
        if (wr != WAIT_OBJECT_0) throw CardError(2, "E_TIMEOUT", "step event wait timed out");
        if (g_lastNtStatus) throw CardError(3, "E_VERIFY", "NtContinue returned non-zero status");
        InterlockedExchange(&g_currentStep, -1);
        emitLog(1, "INFO", names[i], 0, std::string("step finished: ") + names[i]);
        if (i == 0 && !g_state.ProtChanged) throw CardError(3, "E_VERIFY", "VirtualProtect(RW) did not complete");
        if (i == 3 && !g_state.IntegrityOk) throw CardError(3, "E_VERIFY", "post-decrypt digest mismatch");
    }
    if (g_state.ProtChanged || g_state.XoredBytes)
        throw CardError(3, "E_VERIFY", "state journal not clean after chain completion");
    DeleteTimerQueue(g_queue); g_queue = nullptr;
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepEvents[i]) { CloseHandle(g_stepEvents[i]); g_stepEvents[i] = nullptr; }
    if (g_state.DoneEvent) { CloseHandle(g_state.DoneEvent); g_state.DoneEvent = nullptr; }
    if (g_captureEvent) { CloseHandle(g_captureEvent); g_captureEvent = nullptr; }
    if (ownsRegion) VirtualFree(g_state.Base, 0, MEM_RELEASE);
    g_state.Base = nullptr; g_state.Length = 0;
    InterlockedExchange(&g_busy, 0);
    guard.dismissed = true;
    emitLog(1, "INFO", "chain.ok", 0, "sleep obfuscation chain finished; timers deleted");
    return 0;
}
}  // namespace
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
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 只读核对页范围与排除区，不把目标指向系统模块或第三方进程；不写真实恶意载荷、真实地址、凭据与密钥，不提交编译产物。
检测/噪声：同进程改页与加密不产生 Sysmon 8/10，但可产生 `NtProtectVirtualMemory`（`PAGE_EXECUTE_READWRITE`→`PAGE_READWRITE`→基线）翻转、`WT_EXECUTEINTIMERTHREAD` 回调链与 `TppWorkerThread` 生命周期、睡眠期 `RX→RW` 非可执行页及密文高熵指纹；`stderr` 日志属本机自产留痕，具体事件与字段见「对应检测观测」。
构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Ekko计时器.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Ekko计时器.exe`，编译产物不提交；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发强制恢复；校验：`Ekko计时器.exe --selftest` 只读核对，退出 0 表示排除区与页范围校验通过）。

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
