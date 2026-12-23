# Foliage 与 Fiber 睡眠混淆（R-C2X-38）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在当前进程地址空间运行，无需跨进程权限；Fiber 相关导出来自 `kernel32.dll` ｜ 动作：`ConvertThreadToFiber → CreateFiber(延迟回调) → SwitchToFiber → 在不可告警等待中完成加密 → 回调内解密并切回 → DeleteFiber(仅自建纤程)`；以独立线程定时恢复等待，并翻转/恢复 `VirtualProtect` 页保护 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-38 的完整可编译 C++17 单文件实现，源文件保存为 `Foliage与Fiber.cpp`（UTF-8 无 BOM）。程序在**自己的当前进程**内用 Win32 Fiber API 做一次受控的「保护降级 → 加密 → 非告警等待 → 解密 → 保护恢复」循环：主线程经 `ConvertThreadToFiber` 变为主纤程，`CreateFiber` 建立一个 64 KiB 栈的延迟纤程，`SwitchToFiber` 切过去后在该纤程里把自分配的 `MEM_PRIVATE` 测试区从 `PAGE_EXECUTE_READ` 翻转为 `PAGE_READWRITE`、做一次可逆异或变换、在 `WaitForSingleObject(..., INFINITE)`（非告警）中等待独立线程定时 `SetEvent`，醒来后原地解密、恢复原保护并 `SwitchToFiber` 切回主纤程，最后由主纤程 `DeleteFiber` 删除自建纤程。

用途是验证 Fiber 等待链与内存页翻转的可观测性：在自有隔离靶场进程内对照休眠窗口内外的内存扫描差异、页保护快照与 Fiber API 调用痕迹，并确认常规用户态 APC 投递不会打断这条非告警等待链。被加密区域只填确定性测试图样并**从不执行**，不是可执行载荷；不提供真实恶意载荷、密钥注入、C2 回连或第三方规避工具的部署步骤，不跨进程操作，不改写系统 DLL，不给任何第三方进程打补丁，不提交编译产物与二进制。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。机制与检测依据库内 [睡眠混淆与内存加密：机制与源码拆解](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 与 [微软文档-定时器与APC语义摘注](../../../../终端检测机制深挖/睡眠混淆与内存加密/拆解注释/微软文档-定时器与APC语义摘注.md)，均为静态阅读、未在实机编译或运行；证据状态为`文档核对`，不写成`靶场实测`。

## 调用链关键约定与易错点

1. **`ConvertThreadToFiber` 与 `DeleteFiber` 的配对边界**。只有纤程能调度其它纤程，因此当前线程必须先 `ConvertThreadToFiber(nullptr)` 取得主纤程地址，才允许 `CreateFiber` 与 `SwitchToFiber`（微软 [ConvertThreadToFiber](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-convertthreadtofiber) 与 [Using Fibers](https://learn.microsoft.com/en-us/windows/win32/procthread/using-fibers)）。若该线程已经是纤程，调用返回 `NULL` 且 `GetLastError() == ERROR_ALREADY_FIBER`，本卡据此退出 3（`E_VERIFY`），不接管已有纤程状态。**清理不对称**：`DeleteFiber` 只用于删除 `CreateFiber` 建立的延迟纤程；主纤程由 `ConvertThreadToFiber` 把当前线程转换而来，其生命周期绑定线程，官方示例不对其调用 `DeleteFiber`，本卡同样只在主纤程上下文中对延迟纤程调用一次 `DeleteFiber`，主纤程随线程退出自然释放。微软 [DeleteFiber](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-deletefiber) 明确：若**当前正在运行的纤程**调用 `DeleteFiber`，其线程会直接 `ExitThread`；若某纤程被另一纤程删除，该纤程栈被释放，所在线程很可能异常终止。因此本卡在清理前用 `GetCurrentFiber()` 核对当前不是延迟纤程，且延迟纤程在 `SwitchToFiber` 回到主纤程之前绝不返回。

2. **`CreateFiber` 栈分配与 `SwitchToFiber` 的上下文切换**。`CreateFiber(64 * 1024, DelayFiberProc, &session)` 由系统为延迟纤程分配栈（x64 下可向上取整），入口函数原型必须是 `VOID WINAPI(LPVOID)`；`lpParameter` 指向的 `Session` 必须活到延迟纤程不再运行为止。`SwitchToFiber` 是**同一线程内**的用户态栈与寄存器保存/恢复：它保存当前纤程的栈指针与寄存器，载入目标纤程的上下文后继续执行，**不会创建线程、不会产生线程创建回调，也不能切到别的线程上的纤程**。易错点：纤程入口函数一旦 `return`，所在线程即退出（不是返回到调用方），所以延迟纤程末尾必须 `SwitchToFiber(session.primaryFiber)` 切回，异常分支也必须切回后再由主纤程处理错误；本卡通过 `session.rc` / `session.err` 传递错误，而不是在纤程内直接 `return` 或 `ExitThread`。

3. **为什么非告警等待使常规 APC 投递失效**。用户态 APC 只有在目标线程进入 alertable 状态时才派发，进入途径是 `SleepEx(..., TRUE)`、`WaitForSingleObjectEx(..., TRUE)`、`WaitForMultipleObjectsEx(..., TRUE)` 等带 `bAlertable=TRUE` 的等待（见库内 [微软文档-定时器与APC语义摘注](../../../../终端检测机制深挖/睡眠混淆与内存加密/拆解注释/微软文档-定时器与APC语义摘注.md) 第 1 节对 `asynchronous-procedure-calls.md` 第 11、15 行的摘注）。本卡延迟纤程内的 `WaitForSingleObject(hResume, INFINITE)` 与 `Sleep(...)` 一样是**非告警等待**，线程 `WaitReason` 为 `UserRequest`，不会处理用户态 APC 队列；`SetWaitableTimer` 完成例程、`QueueUserAPC` 这类依赖 alertable 等待的唤醒路径在此链上无法生效。Fiber 切换本身也不经过内核的 APC 派发点，它只是用户态上下文切换；这正是 Fiber 等待链与 Cronos/Gargoyle 的 `SetWaitableTimer + SleepEx(..., TRUE)` 链的分界。

4. **等待计时由独立线程或定时器恢复**。因为没有 APC 唤醒，必须另有执行源在到期时放行等待：本卡用 `CreateThread` 起一条独立计时线程，在 `WaitForSingleObject(hStop, sleepMs)` 超时后调用 `SetEvent(hResume)`，主等待纤程从 `WaitForSingleObject(hResume, INFINITE)` 返回 `WAIT_OBJECT_0` 后继续解密；若主流程提前中止则 `SetEvent(hStop)`，计时线程不置位 `hResume` 并直接退出。等价替代是 `CreateWaitableTimerW` / `CreateTimerQueueTimer` 回调置事件，但回调运行在计时器或线程池线程上，不能依赖原线程进入 alertable 等待。计时线程只持有 `hStop`、`hResume`、`sleepMs` 的局部副本，避免清理阶段读取已释放的 `Session`。

5. **加密范围与排除区**。被加密区仅为 `VirtualAlloc` 分配的 `[targetBase, targetBase + targetSize)`；必须排除：延迟纤程栈（按 `CreateFiber` 的栈保留量加保守余量，在延迟纤程内以栈上探针地址反推区间并做重叠校验）、主纤程所在线程栈（以主线程栈上探针地址加保守余量估算）、延迟纤程例程及加解密/校验函数所在代码页、运行时生成的 16 字节密钥、`Session` 结构体本身。本卡用 `RangeOverlaps` 对所有排除区逐项校验，任一重叠即退出 3（`E_VERIFY`），以防把正在执行的栈或例程自身加密导致切换返回时崩溃。说明：栈保护区是保守估算而非完整栈枚举；真正保证隔离的是目标区来自独立 `VirtualAlloc`、与栈和模块 `.text` 天然不连续。

6. **`VirtualProtect` 页保护翻转与恢复**。加密前先用 `VirtualQuery` 确认目标区为 `MEM_COMMIT` / `MEM_PRIVATE` 且基线保护为 `PAGE_EXECUTE_READ`（`0x20`）或 `PAGE_EXECUTE_READWRITE`（`0x40`），并保存基线；延迟纤程调 `VirtualProtect(base, size, PAGE_READWRITE, &old)` 翻转到 `0x04`，核对 `old` 与基线一致后置 `protectChanged=true`，再做异或变换。休眠窗口内页为 RW、不可执行；醒来后先在 RW 下解密，再 `VirtualProtect(base, size, baselineProtect, &tmp)` 恢复原保护，校验明文副本一致后置 `protectChanged=false`。`VirtualProtect` 按 4 KiB 页粒度生效，目标长度按 4096 对齐；若返回 `ERROR_ACCESS_DENIED` / `ERROR_NOACCESS` 则映射为退出 4（`E_PERM`），其余为 2（`E_INTERNAL`）。采样观测可能错过 RW 窗口，应结合 ETW-TI 或高频页快照。

7. **与 Foliage 多步封装的概念对照**。库内 [机制与源码拆解 5.2 节](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 记录的 Foliage（SecIdiot，2021）走的是 `NtDelayExecution` + 新建挂起 ROP 线程 + 约 10 条 `NtContinue` APC 链：`NtProtectVirtualMemory` → `\\Device\\KsecDD` 的 `IOCTL_KSEC_ENCRYPT_MEMORY` → `NtGetContextThread`/`NtSetContextThread` 保存与替换原线程上下文 → `NtDelayExecution(FALSE, Timeout)` → `IOCTL_KSEC_DECRYPT_MEMORY` → 恢复上下文与保护。它依赖未文档化 IOCTL 与上下文伪造，APC 链靠 `NtAlertResumeThread` 与 `NtTestAlert` 串起来。本卡只借鉴「等待期加密、唤醒期解密」的状态机，用公开 Fiber API + 独立计时线程替代 ROP APC 链，异或变换替代 `KsecDD` IOCTL，不实现也不部署 Foliage 的多步封装。

8. **关于 APX 的如实区分**。规划条目中「Foliage APX/异常触发变体」（对应 R-C2X-217）里的 APX 指 Intel **Advanced Performance Extensions**（x86-64 指令集扩展，如扩展通用寄存器与部分新指令），**不是 Windows 用户态的程序执行路径、纤程调度机制或睡眠混淆 API**；本卡不把 APX 描述成已实装的 Windows 机制，也不声称依赖 APX。本卡源码只使用 Windows SDK 公开 Win32 函数，在 Windows 10/11 x64 上按普通 x64 编译；异常触发变体（利用异常路径驱动加解密或上下文恢复）属于另一张卡的范畴，本卡仅在失败分支中提供 C++ 异常与 RAII 回滚，不构造异常触发执行链。

9. **`--selftest` 只读模式**。只解析命令行与四层配置、校验 JSON 与数值范围，并向 `stdout` 输出将使用的目标长度、等待时长、日志级别、排除区策略与非告警等待语义；**不调用 `VirtualAlloc`、`VirtualProtect`、`ConvertThreadToFiber`、`CreateFiber`、`SwitchToFiber`、`CreateThread`，不分配或修改目标内存，不写文件**，用于离线核对配置与观测口径。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项（本卡只在当前进程运行，不涉及 `<TARGET_PID>`、`<C2_HOST>` 等地址与凭据项）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在或不可读退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |

本卡自有程序选项（不是 D02 占位符，命令行专有）：`--selftest`（只读自检）、`--sleep-ms <N>`（非告警等待时长，1–600000，默认 2000）、`--size <N>`（目标区长度，4096–1048576 且为 4096 倍数，默认 65536）、`--help`（打印用法退出 0）。运行时 16 字节异或密钥由 `GetTickCount64`、`GetCurrentProcessId`、`GetCurrentThreadId` 混合后经 splitmix64 生成，仅用于靶场内存差异验证，不是保密密钥，不写文件、不打印、不入库，也不接受外部密钥注入。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（`E_ARG`）；默认配置文件读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；`log_level` 字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举、路径超 260 字符/含 `..`、`--sleep-ms` 或 `--size` 越界退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；该文件不含真实地址、令牌、凭据与密钥，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容与密钥。

日志字段按 D02 第 4 节输出到 `stderr`，JSON Lines：固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `fiberobf`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（目标区长度或读写字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`selftest.begin`、`selftest.ok`、`fatal`、`target.allocated`、`target.baseline`、`fiber.converted`、`fiber.created`、`fiber.stack_checked`、`fiber.protect`、`fiber.encrypted`、`fiber.waiting`、`fiber.resumed`、`fiber.decrypted`、`fiber.cycle.ok`、`fiber.reject`、`rollback.applied`、`cleanup.done`。

一条虚构的成功流程日志示例（时间戳与时长均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"fiberobf","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"fiberobf","event":"target.baseline","session_id":"","task_id":"","rc":0,"msg":"baseline: MEM_PRIVATE Protect=PAGE_EXECUTE_READ (0x20)","bytes":65536}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"fiberobf","event":"fiber.converted","session_id":"","task_id":"","rc":0,"msg":"current thread converted to primary fiber"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"fiberobf","event":"fiber.created","session_id":"","task_id":"","rc":0,"msg":"delay fiber created with 65536-byte stack"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"fiberobf","event":"fiber.encrypted","session_id":"","task_id":"","rc":0,"msg":"target region flipped to RW and encrypted","bytes":65536}
{"ts":"2026-12-22T08:00:00.129Z","level":"INFO","component":"fiberobf","event":"fiber.waiting","session_id":"","task_id":"","rc":0,"msg":"non-alertable wait started; independent timer thread will signal resume"}
{"ts":"2026-12-22T08:00:02.130Z","level":"INFO","component":"fiberobf","event":"fiber.decrypted","session_id":"","task_id":"","rc":0,"msg":"decrypted, protection restored and pattern verified","bytes":65536,"duration_ms":2001}
{"ts":"2026-12-22T08:00:02.131Z","level":"INFO","component":"fiberobf","event":"fiber.cycle.ok","session_id":"","task_id":"","rc":0,"msg":"fiber switched back and created fiber deleted"}
```
条件：仅在已授权隔离靶场运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；不打印密钥、测试图样字节或内存地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；完整 Fiber 等待、加解密、保护恢复与清理成功 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--sleep-ms` 或 `--size` 越界或非 4096 倍数、路径为空/非 UTF-8/含 `..`/超 260 字符、显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` | `VirtualAlloc`、`CreateFiber`、`CreateEventW`、`CreateThread`、`WaitForSingleObject`、`VirtualProtect`、`VirtualQuery` 返回非权限类错误；计时线程或等待未按期收束；未预期异常 |
| 3 | `E_VERIFY` / `E_JSON` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON `log_level` 类型不符、`ERROR_ALREADY_FIBER`、排除区重叠、页基线与 `VirtualProtect` 旧保护不符、解密后明文校验不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 返回 `ERROR_ACCESS_DENIED` / `ERROR_NOACCESS`；默认配置文件读取被拒 |

## 代码单元：完整可编译源码

下面源码保存为 `Foliage与Fiber.cpp`（UTF-8 无 BOM），包含 Fiber 生命周期管理、目标范围与排除区校验、对称异或变换、页保护翻转与恢复、独立计时线程恢复非告警等待、异常路径回滚原内存与保护以及自建纤程清理。
```cpp
// Foliage与Fiber.cpp — R-C2X-38 单文件 C++17 实现（MSVC x64，仅自有隔离靶场进程）
// 用途：在自有进程内验证 Fiber 切换 + 非告警等待 + 页保护翻转 + 内存加密的可观测性。
// 输入：--config / CSKF_CONFIG / ./cskf.json 中的 log_level，以及 --sleep-ms、--size、--selftest。
// 输出：stderr 的 JSON Lines 日志；--selftest 与 --help 输出到 stdout。
// 依赖：Windows.h（kernel32.lib），无自定义头文件；_WIN32_WINNT >= 0x0601。
// 边界：目标区只填确定性测试图样并从不执行；不含载荷、C2、凭据或真实密钥。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif
#ifndef _WIN64
#error "R-C2X-38 requires MSVC x64: Fiber stack/layout and VirtualQuery baseline assume 64-bit."
#endif
#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iterator>
#include <set>
#include <string>
#include <vector>

namespace {

// ---------- D02 配置与日志 ----------
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

constexpr const char* kComponent = "fiberobf";
constexpr size_t kMaxConfigBytes = 1024u * 1024u;    // D02：JSON 配置 ≤1 MiB
constexpr size_t kMaxPathChars = 260u;               // D02：path 长度 ≤260
constexpr size_t kMaxLogMsg = 256u;
constexpr DWORD kDefaultSleepMs = 2000u;             // 靶场等待默认值（毫秒）
constexpr SIZE_T kDefaultTargetSize = 65536u;        // 靶场目标区默认值（字节）
constexpr SIZE_T kMinTargetSize = 4096u;             // 至少一页，便于观察页保护
constexpr SIZE_T kMaxTargetSize = 1048576u;          // 1 MiB 上限
constexpr SIZE_T kFiberStackReserve = 64u * 1024u;   // CreateFiber 栈保留量（字节）
constexpr SIZE_T kStackGuard = 128u * 1024u;         // 主/延迟纤程栈的保守排除余量

enum LogLevel { LVL_DEBUG = 0, LVL_INFO = 1, LVL_WARN = 2, LVL_ERROR = 3 };

struct Config {
    std::string configPath = CSKF_CONFIG_DEFAULT;
    bool configExplicit = false;   // --config 或 CSKF_CONFIG 视为显式指定
    std::string cliLogLevel;       // 命令行层 <LOG_LEVEL>，供四层合并使用
    bool hasCliLogLevel = false;
    int logLevel = LVL_INFO;
    std::string logLevelName = "INFO";
    DWORD sleepMs = kDefaultSleepMs;
    SIZE_T targetSize = kDefaultTargetSize;
    bool selftest = false;
};

// UTF-8 无 BOM 与基本合法性校验：拒绝 BOM、孤立 continuation、越界码点与超长编码。
bool IsValidUtf8(const std::string& s) {
    if (s.size() >= 3 && s[0] == '\xEF' && s[1] == '\xBB' && s[2] == '\xBF') return false;  // D02：BOM 按 E_JSON 拒绝
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t need = 0; uint32_t cp = 0;
        if (c <= 0x7F) { ++i; continue; }
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1Fu; }
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0Fu; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07u; }
        else return false;
        if (i + need >= s.size()) return false;
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0u) != 0x80u) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
        if ((need == 2 && cp < 0x800u) || (need == 3 && cp < 0x10000u)) return false;
        if (cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
        i += need + 1;
    }
    return true;
}

// 日志字符串转义：控制字符写成 \u00XX，保证 JSON Lines 每行一个完整对象。
std::string JsonEscape(const std::string& s) {
    std::string out;
    for (char ch : s) {
        unsigned char c = static_cast<unsigned char>(ch);
        if (c == '"') out += "\\\""; else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20u) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned>(c)); out += b; }
        else out += ch;
    }
    return out;
}

std::string OneLine(const std::string& s, size_t maxLen) {
    std::string out;
    for (char ch : s) {
        unsigned char c = static_cast<unsigned char>(ch);
        out += (c < 0x20u || c == 0x7Fu) ? ' ' : ch;
    }
    return out.size() > maxLen ? out.substr(0, maxLen) : out;
}

std::string UtcNowIso() {
    using namespace std::chrono;
    const auto now = system_clock::now();
    const std::time_t t = system_clock::to_time_t(now);
    const long long ms = duration_cast<milliseconds>(now.time_since_epoch()).count() % 1000;
    std::tm utc{}; gmtime_s(&utc, &t);  // MSVC 安全版本；UTC 毫秒时间戳必须带 Z
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, ms);
    return std::string(buf);
}

int LevelFromName(const std::string& n) {
    if (n == "DEBUG") return LVL_DEBUG;
    if (n == "INFO") return LVL_INFO;
    if (n == "WARN") return LVL_WARN;
    return (n == "ERROR") ? LVL_ERROR : -1;
}

// 所有日志写到 stderr，固定字段齐全；可选字段不适用时省略，不写 null。
void EmitLog(const Config& cfg, int level, const char* event, int rc,
             const std::string& msg, const std::string& err = "",
             long long bytes = -1, long long durationMs = -1) {
    static const char* kLevelName[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    if (level < cfg.logLevel || level < LVL_DEBUG || level > LVL_ERROR) return;
    std::string line = "{\"ts\":\"" + UtcNowIso() + "\",\"level\":\"" + kLevelName[level] +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + JsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + JsonEscape(OneLine(msg, kMaxLogMsg)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + JsonEscape(OneLine(err, kMaxLogMsg)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fputs(line.c_str(), stderr);
    std::fflush(stderr);
}

// ---------- 最小 JSON 顶层对象解析（只取 log_level，拒绝语法错/BOM/重复键/尾随内容） ----------
void SkipWs(const std::string& s, size_t& i) {
    while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i;
}

// 字符串字面量：支持常见转义；配置文件使用 ASCII 键值，\u 转义按 E_JSON 拒绝。
bool ParseJsonString(const std::string& s, size_t& i, std::string& out) {
    if (i >= s.size() || s[i] != '"') return false;
    ++i; out.clear();
    while (i < s.size()) {
        const char c = s[i++];
        if (c == '"') return true;
        if (static_cast<unsigned char>(c) < 0x20u) return false;  // 裸控制字符非法
        if (c != '\\') { out += c; continue; }
        if (i >= s.size()) return false;
        const char e = s[i++];
        if (e == '"' || e == '\\' || e == '/') out += e;
        else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
        else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';
        else if (e == 't') out += '\t';
        else return false;
    }
    return false;
}

// 跳过未知字段的值（字符串、对象、数组、true/false/null、数字），深度上限 16。
bool SkipJsonValue(const std::string& s, size_t& i, int depth) {
    SkipWs(s, i);
    if (depth > 16 || i >= s.size()) return false;
    const char c = s[i];
    if (c == '"') { std::string tmp; return ParseJsonString(s, i, tmp); }
    if (c == '{' || c == '[') {
        const char close = (c == '{') ? '}' : ']';
        ++i; SkipWs(s, i);
        if (i < s.size() && s[i] == close) { ++i; return true; }
        while (true) {
            if (close == '}') {  // 对象成员先跳过键名与冒号
                std::string key;
                if (!ParseJsonString(s, i, key)) return false;
                SkipWs(s, i);
                if (i >= s.size() || s[i] != ':') return false;
                ++i;
            }
            if (!SkipJsonValue(s, i, depth + 1)) return false;
            SkipWs(s, i);
            if (i >= s.size()) return false;
            if (s[i] == close) { ++i; return true; }
            if (s[i] != ',') return false;
            ++i;
        }
    }
    for (const char* lit : {"true", "false", "null"}) {
        const size_t n = std::strlen(lit);
        if (s.compare(i, n, lit) == 0) { i += n; return true; }
    }
    const size_t start = i;
    if (i < s.size() && s[i] == '-') ++i;
    if (i >= s.size()) return false;
    if (s[i] == '0') ++i;
    else if (s[i] >= '1' && s[i] <= '9') { while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i; }
    else return false;
    if (i < s.size() && s[i] == '.') {
        ++i; if (i >= s.size() || s[i] < '0' || s[i] > '9') return false;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
    if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
        ++i; if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
        if (i >= s.size() || s[i] < '0' || s[i] > '9') return false;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
    return i > start;
}

struct JsonResult {
    int rc = 0;                 // 0 成功；3 = E_JSON / E_VERIFY
    std::string err;
    bool hasLogLevel = false;
    std::string logLevelValue;
    int unknownCount = 0;
};

JsonResult ParseConfigJson(const std::string& text) {
    JsonResult r;
    if (!IsValidUtf8(text)) { r.rc = 3; r.err = "E_JSON: invalid UTF-8 or BOM"; return r; }
    size_t i = 0;
    SkipWs(text, i);
    if (i >= text.size() || text[i] != '{') { r.rc = 3; r.err = "E_JSON: top-level is not object"; return r; }
    ++i; SkipWs(text, i);
    std::set<std::string> seen;
    if (i < text.size() && text[i] == '}') ++i;
    else while (true) {
        std::string key;
        if (!ParseJsonString(text, i, key)) { r.rc = 3; r.err = "E_JSON: bad key"; return r; }
        if (!seen.insert(key).second) { r.rc = 3; r.err = "E_JSON: duplicate key"; return r; }
        SkipWs(text, i);
        if (i >= text.size() || text[i] != ':') { r.rc = 3; r.err = "E_JSON: missing colon"; return r; }
        ++i; SkipWs(text, i);
        if (key == "log_level") {
            if (i >= text.size() || text[i] != '"') {
                r.rc = 3; r.err = "E_VERIFY: log_level must be string"; return r;
            }
            if (!ParseJsonString(text, i, r.logLevelValue)) { r.rc = 3; r.err = "E_JSON: bad log_level"; return r; }
            r.hasLogLevel = true;
        } else {
            ++r.unknownCount;  // 未知字段忽略且不打印字段值
            if (!SkipJsonValue(text, i, 0)) { r.rc = 3; r.err = "E_JSON: bad value"; return r; }
        }
        SkipWs(text, i);
        if (i >= text.size()) { r.rc = 3; r.err = "E_JSON: unterminated object"; return r; }
        if (text[i] == '}') { ++i; break; }
        if (text[i] != ',') { r.rc = 3; r.err = "E_JSON: expected comma"; return r; }
        ++i; SkipWs(text, i);
    }
    SkipWs(text, i);
    if (i != text.size()) { r.rc = 3; r.err = "E_JSON: trailing content"; return r; }
    return r;
}

// 返回 0 成功；1 = E_ARG；3 = E_JSON；4 = E_PERM。默认路径不存在时跳过文件层。
int LoadJsonLayer(Config& cfg, const Config& cli, const std::string& envConfig,
                  std::string& jsonLogLevel, bool& hasJsonLogLevel, std::string& err) {
    cfg.configPath = CSKF_CONFIG_DEFAULT; cfg.configExplicit = false;
    if (cli.configExplicit) { cfg.configPath = cli.configPath; cfg.configExplicit = true; }
    else if (!envConfig.empty()) { cfg.configPath = envConfig; cfg.configExplicit = true; }
    if (cfg.configPath.empty() || cfg.configPath.size() > kMaxPathChars ||
        cfg.configPath.find("..") != std::string::npos || !IsValidUtf8(cfg.configPath)) {
        err = "E_ARG: invalid config path"; return 1;
    }
    std::ifstream f(cfg.configPath.c_str(), std::ios::binary);
    if (!f) {
        const DWORD gle = GetLastError();
        if (cfg.configExplicit) { err = "E_ARG: config not readable (Win32 " + std::to_string(gle) + ")"; return 1; }
        if (gle == ERROR_ACCESS_DENIED) { err = "E_PERM: default config read denied"; return 4; }
        return 0;  // 默认文件不存在，跳过文件层
    }
    std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (f.bad()) { err = "E_ARG: config read error"; return 1; }
    if (text.size() > kMaxConfigBytes) { err = "E_JSON: config exceeds 1 MiB"; return 3; }
    const JsonResult jr = ParseConfigJson(text);
    if (jr.rc != 0) { err = jr.err; return jr.rc; }
    hasJsonLogLevel = jr.hasLogLevel; jsonLogLevel = jr.logLevelValue;
    if (jr.unknownCount > 0) err = "unknown=" + std::to_string(jr.unknownCount);
    return 0;
}

// ---------- 参数解析（只解释本卡用到的选项） ----------
bool ParseDecimalU64(const std::string& s, uint64_t& out) {
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char ch : s) {
        if (ch < '0' || ch > '9') return false;
        const uint64_t d = static_cast<uint64_t>(ch - '0');
        if (v > (UINT64_MAX - d) / 10u) return false;
        v = v * 10u + d;
    }
    out = v; return true;
}

int ParseArgs(int argc, char** argv, Config& cfg, std::string& err) {
    cfg.configExplicit = false;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") {
            std::fputs(
                "Usage: Foliage与Fiber [--selftest] [--config <path>] [--log-level LEVEL] "
                "[--sleep-ms N] [--size N] [--help]\n"
                "  LEVEL = DEBUG|INFO|WARN|ERROR; N(sleep-ms)=1..600000; N(size)=4096..1048576 (x4096)\n",
                stdout);
            std::exit(0);  // --help 显式退出 0（E_OK），不解析配置
        } else if (a == "--selftest") {
            cfg.selftest = true;
        } else if (a == "--config" || a == "--log-level" || a == "--sleep-ms" || a == "--size") {
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return 1; }
            std::string v = argv[++i];
            if (a == "--config") { cfg.configPath = v; cfg.configExplicit = true; }
            else if (a == "--log-level") { cfg.cliLogLevel = v; cfg.hasCliLogLevel = true; }
            else {
                uint64_t n = 0;
                if (!ParseDecimalU64(v, n)) { err = "E_ARG: invalid integer for " + a; return 1; }
                if (a == "--sleep-ms") {
                    if (n < 1u || n > 600000u) { err = "E_ARG: --sleep-ms out of range"; return 1; }
                    cfg.sleepMs = static_cast<DWORD>(n);
                } else {
                    if (n < kMinTargetSize || n > kMaxTargetSize || (n % 4096u) != 0u) {
                        err = "E_ARG: --size out of range or not 4096-aligned"; return 1;
                    }
                    cfg.targetSize = static_cast<SIZE_T>(n);
                }
            }
        } else {
            err = "E_ARG: unknown argument " + OneLine(a, 64);
            return 1;
        }
    }
    return 0;
}

// 完整四层合并与校验；返回 0 / 1 / 3 / 4。
int LoadConfig(int argc, char** argv, Config& cfg, std::string& err,
               bool& unknownWarn, std::string& unknownDetail) {
    int rc = ParseArgs(argc, argv, cfg, err);
    if (rc != 0) return rc;
    const Config cliCopy = cfg;
    const char* envConfig = std::getenv("CSKF_CONFIG");
    std::string jsonLogLevel;
    bool hasJsonLogLevel = false;
    rc = LoadJsonLayer(cfg, cliCopy, envConfig ? envConfig : "", jsonLogLevel, hasJsonLogLevel, err);
    if (rc == 3 || rc == 4) return rc;
    if (rc != 0) return rc;
    unknownWarn = (!err.empty()); unknownDetail = err; err.clear();
    // 优先级：命令行 > 环境变量 > JSON 字段 > 编译期默认宏
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    const std::string chosen = cfg.hasCliLogLevel ? cfg.cliLogLevel :
        ((envLevel && *envLevel) ? std::string(envLevel) :
         (hasJsonLogLevel ? jsonLogLevel : std::string(CSKF_LOG_LEVEL_DEFAULT)));
    const int lvl = LevelFromName(chosen);
    if (lvl < 0) { err = "E_ARG: invalid log_level enum"; return 1; }
    cfg.logLevel = lvl; cfg.logLevelName = chosen;
    return 0;
}

// ---------- 目标区、排除区加解密与 Fiber 状态 ----------
struct Range { uintptr_t begin; uintptr_t end; };  // 半开区间 [begin, end)
bool RangeOverlaps(Range a, Range b) { return a.begin < b.end && b.begin < a.end; }

bool ValidateExclusions(Range target, const std::vector<Range>& excludes, std::string& reason) {
    for (size_t i = 0; i < excludes.size(); ++i) {
        if (RangeOverlaps(target, excludes[i])) {
            reason = "E_VERIFY: target overlaps exclusion #" + std::to_string(i);
            return false;
        }
    }
    return true;
}

// 仅作靶场内存差异验证的可逆异或，不是加密算法；密钥不入日志、不写盘、不硬编码。
// 密钥流同时依赖字节偏移，保证同一密钥对同一位置加密两次即恢复原值。
void XorTarget(BYTE* base, SIZE_T len, const BYTE key[16]) {
    for (SIZE_T off = 0; off < len; ++off) {
        base[off] ^= static_cast<BYTE>(key[off & 15u] ^ static_cast<BYTE>((off >> 12) & 0xFFu));
    }
}

uint64_t Mix64(uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

void GenerateEphemeralKey(BYTE key[16]) {
    uint64_t seed = GetTickCount64() ^
        (static_cast<uint64_t>(GetCurrentProcessId()) << 32) ^
        static_cast<uint64_t>(GetCurrentThreadId());
    for (int i = 0; i < 2; ++i) {
        seed = Mix64(seed);
        for (int b = 0; b < 8; ++b) key[i * 8 + b] = static_cast<BYTE>((seed >> (8 * b)) & 0xFFu);
    }
}

struct TimerArgs {
    HANDLE hStop;
    HANDLE hResume;
    DWORD sleepMs;
};

struct Session {
    const Config* cfg = nullptr;
    DWORD sleepMs = kDefaultSleepMs; SIZE_T targetSize = kDefaultTargetSize;
    BYTE* targetBase = nullptr; DWORD baselineProtect = 0;
    std::vector<BYTE> plainCopy;   // 明文副本，仅用于结束后校验，不写日志
    BYTE key[16] = {};
    Range mainStackGuard{0, 0};
    LPVOID primaryFiber = nullptr; LPVOID delayFiber = nullptr;
    HANDLE hResume = nullptr; HANDLE hStop = nullptr; HANDLE hTimerThread = nullptr;
    TimerArgs timerArgs{};
    bool converted = false; bool protectChanged = false; bool encrypted = false; bool timerStarted = false;
    int rc = 0; std::string err;
};

// 把 VirtualProtect 的 Win32 错误码映射到 D02 退出码与短码。
int MapProtectError(DWORD gle, std::string& err) {
    if (gle == ERROR_ACCESS_DENIED || gle == ERROR_NOACCESS) {
        err = "E_PERM: VirtualProtect denied (Win32 " + std::to_string(gle) + ")";
        return 4;
    }
    err = "E_INTERNAL: VirtualProtect failed (Win32 " + std::to_string(gle) + ")";
    return 2;
}

// 延迟纤程入口：原型必须为 VOID WINAPI(LPVOID)。
// 重要：纤程入口不能 return（会导致所在线程 ExitThread），所有出口都必须 SwitchToFiber(primaryFiber)。
VOID WINAPI DelayFiberProc(LPVOID param) {
    Session* s = static_cast<Session*>(param);
    const Config& cfg = *s->cfg;
    const auto t0 = std::chrono::steady_clock::now();

    // 1) 栈排除区校验：CreateFiber(kFiberStackReserve) 的栈向下增长，用栈上探针 + 保守余量估算。
    //    系统可能对栈保留量向上取整，故额外扣除 kStackGuard；真实隔离由独立 VirtualAlloc 保证。
    BYTE stackProbe = 0;
    const uintptr_t sp = reinterpret_cast<uintptr_t>(&stackProbe);
    const Range fiberStackRange{
        (sp > kFiberStackReserve + kStackGuard) ? (sp - kFiberStackReserve - kStackGuard) : 0u, sp + 4096u
    };
    const Range targetRange{
        reinterpret_cast<uintptr_t>(s->targetBase), reinterpret_cast<uintptr_t>(s->targetBase) + s->targetSize
    };
    std::string reason;
    if (!ValidateExclusions(targetRange, {fiberStackRange}, reason)) {
        s->rc = 3; s->err = reason;
        EmitLog(cfg, LVL_ERROR, "fiber.stack_checked", s->rc, "fiber stack exclusion failed", s->err);
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
    EmitLog(cfg, LVL_DEBUG, "fiber.stack_checked", 0, "fiber stack exclusion verified", "", static_cast<long long>(s->targetSize));

    // 2) 保护翻转：把基线可执行页改为 PAGE_READWRITE，确保后续加密写不触发执行页写入冲突。
    //    VirtualProtect 按页生效，targetSize 已在参数校验中按 4096 对齐。
    DWORD oldProtect = 0;
    if (!VirtualProtect(s->targetBase, s->targetSize, PAGE_READWRITE, &oldProtect)) {
        s->rc = MapProtectError(GetLastError(), s->err);
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "protect flip to RW failed", s->err);
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
    if (oldProtect != s->baselineProtect) {
        s->rc = 3;
        s->err = "E_VERIFY: VirtualProtect oldProtect differs from VirtualQuery baseline";
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "baseline mismatch", s->err);
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
    s->protectChanged = true;
    EmitLog(cfg, LVL_DEBUG, "fiber.protect", 0, "protection flipped to PAGE_READWRITE", "", static_cast<long long>(s->targetSize));

    // 3) 加密目标区（此时页为 RW、不可执行，页外代码为延迟纤程例程自身，不在加密范围内）。
    XorTarget(s->targetBase, s->targetSize, s->key);
    s->encrypted = true;
    EmitLog(cfg, LVL_INFO, "fiber.encrypted", 0, "target region flipped to RW and encrypted",
            "", static_cast<long long>(s->targetSize));

    // 4) 非告警等待：WaitForSingleObject 的 bAlertable 等价为 FALSE，线程不进入 alertable 状态，
    //    QueueUserAPC / SetWaitableTimer 完成例程这类用户态 APC 在此窗口内不会派发。
    //    唤醒只来自独立计时线程到期后的 SetEvent(hResume)。
    EmitLog(cfg, LVL_INFO, "fiber.waiting", 0, "non-alertable wait started; independent timer thread will signal resume");
    const DWORD waitResult = WaitForSingleObject(s->hResume, INFINITE);
    if (waitResult == WAIT_OBJECT_0) EmitLog(cfg, LVL_INFO, "fiber.resumed", 0, "resume event signaled by timer thread");
    else {
        s->rc = 2;
        s->err = "E_INTERNAL: WaitForSingleObject failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.resumed", s->rc, "non-alertable wait failed", s->err);
        // 不直接退出：继续 decrypt/restore/切回，保证异常路径也能恢复内存与保护。
    }

    // 5) 仍在 RW 保护下解密，再恢复 VirtualQuery 记录的基线保护（避免明文 + RX 之外的额外窗口）。
    XorTarget(s->targetBase, s->targetSize, s->key);
    s->encrypted = false;
    DWORD restored = 0;
    if (!VirtualProtect(s->targetBase, s->targetSize, s->baselineProtect, &restored)) {
        s->rc = MapProtectError(GetLastError(), s->err);
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "protect restore failed", s->err);
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
    s->protectChanged = false;

    // 6) 明文一致性校验：确认加解密对称且没有越界改写排除区。
    if (s->plainCopy.size() != s->targetSize || std::memcmp(s->targetBase, s->plainCopy.data(), s->targetSize) != 0) {
        s->rc = 3; s->err = "E_VERIFY: plaintext mismatch after decrypt";
        EmitLog(cfg, LVL_ERROR, "fiber.decrypted", s->rc, "plaintext verification failed", s->err);
    } else {
        const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - t0).count();
        EmitLog(cfg, LVL_INFO, "fiber.decrypted", s->rc,
                "decrypted, protection restored and pattern verified", "", static_cast<long long>(s->targetSize), ms);
    }
    // 7) 切回主纤程：这一步是 Fiber 链正确性的关键，不能省略，也不能从本函数返回。
    SwitchToFiber(s->primaryFiber);
    return;  // 不可达
}

// 独立计时线程：只使用入参副本，不读 Session；到期后 SetEvent 唤醒非告警等待。
DWORD WINAPI TimerThreadProc(LPVOID param) {
    TimerArgs* a = static_cast<TimerArgs*>(param);
    if (WaitForSingleObject(a->hStop, a->sleepMs) == WAIT_TIMEOUT) SetEvent(a->hResume);
    return 0;  // 若 SetEvent 失败，等待纤程无法自行唤醒，由主纤程收束时置 hStop 并报错
}

// 把函数地址附近的一小段代码页计入排除区（目标区来自独立 VirtualAlloc，实际不重叠）。
template <typename Fn>
Range FnRange(Fn fn) { const uintptr_t p = reinterpret_cast<uintptr_t>(fn); return Range{p, p + 64u}; }

// RAII 回滚：异常路径恢复原内存与页保护、清密钥、删除自建纤程、停计时线程、释放资源。
// 主纤程由线程退出自然释放，绝不对当前运行纤程调用 DeleteFiber（会触发 ExitThread）。
struct RollbackGuard {
    Session& s;
    bool armed = true;
    explicit RollbackGuard(Session& session) : s(session) {}
    ~RollbackGuard() { if (armed) RestoreAndCleanup(); }

    void RestoreAndCleanup() {
        armed = false;
        const Config* cfg = s.cfg;
        // 1) 恢复内存内容：若仍为密文先翻到 RW 再解密，随后按基线恢复保护。
        DWORD tmp = 0;
        if (s.targetBase != nullptr && (s.encrypted || s.protectChanged)) {
            const bool canWrite = !s.encrypted || VirtualProtect(s.targetBase, s.targetSize, PAGE_READWRITE, &tmp) != FALSE;
            if (canWrite) {
                if (s.encrypted) { XorTarget(s.targetBase, s.targetSize, s.key); s.encrypted = false; }
                if (VirtualProtect(s.targetBase, s.targetSize, s.baselineProtect, &tmp)) s.protectChanged = false;
            }
            if (s.encrypted || s.protectChanged) {
                if (cfg) EmitLog(*cfg, LVL_WARN, "rollback.applied", 4,
                                 "cannot restore target memory or protection", "E_PERM: VirtualProtect failed");
            }
        }
        // 2) 清零运行时密钥，避免在进程内存中留存明文密钥字节。
        SecureZeroMemory(s.key, sizeof(s.key));
        // 3) 停止计时线程：先置停止事件，再等待其退出（超时不强制 TerminateThread）。
        if (s.hStop != nullptr) SetEvent(s.hStop);
        if (s.hTimerThread != nullptr) { WaitForSingleObject(s.hTimerThread, 5000); CloseHandle(s.hTimerThread); s.hTimerThread = nullptr; }
        // 4) 仅删除 CreateFiber 建立的自建纤程；主纤程随线程退出释放。
        if (s.delayFiber != nullptr) {
            if (GetCurrentFiber() != s.delayFiber) { DeleteFiber(s.delayFiber); s.delayFiber = nullptr; }
            else if (cfg) EmitLog(*cfg, LVL_WARN, "rollback.applied", 2,
                                  "skip DeleteFiber on running fiber", "E_INTERNAL: current fiber is delay fiber");
        }
        // 5) 关闭事件句柄并释放目标区。
        if (s.hResume != nullptr) { CloseHandle(s.hResume); s.hResume = nullptr; }
        if (s.hStop != nullptr) { CloseHandle(s.hStop); s.hStop = nullptr; }
        if (s.targetBase != nullptr) { VirtualFree(s.targetBase, 0, MEM_RELEASE); s.targetBase = nullptr; }
        if (cfg) EmitLog(*cfg, LVL_DEBUG, "cleanup.done", 0, "rollback and resource cleanup finished");
    }
};

// 主流程：分配 → 排除区校验 → 基线 → Fiber 链 → 切回 → 停止计时线程 → 交由 RAII 清理。
int Execute(Session& s) {
    const Config& cfg = *s.cfg;

    // 1) 分配可执行测试区：私有内存，仅用于观察页保护翻转与扫描差异，绝不执行。
    s.targetBase = static_cast<BYTE*>(VirtualAlloc(
        nullptr, s.targetSize, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (s.targetBase == nullptr) {
        const DWORD gle = GetLastError();
        s.rc = (gle == ERROR_ACCESS_DENIED || gle == ERROR_NOACCESS) ? 4 : 2;
        s.err = (s.rc == 4 ? "E_PERM" : "E_INTERNAL") + std::string(": VirtualAlloc failed (Win32 ") +
                std::to_string(gle) + ")";
        EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "VirtualAlloc failed", s.err);
        return s.rc;
    }
    EmitLog(cfg, LVL_DEBUG, "target.allocated", 0, "target region allocated",
            "", static_cast<long long>(s.targetSize));

    // 2) 填入确定性测试图样并保存明文副本，用于事后校验加解密对称与页内容恢复。
    for (SIZE_T i = 0; i < s.targetSize; ++i) {
        s.targetBase[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFFu);
    }
    s.plainCopy.assign(s.targetBase, s.targetBase + s.targetSize);
    GenerateEphemeralKey(s.key);

    // 3) 排除区校验：目标区不得覆盖主纤程栈、函数代码页、密钥与 Session 结构。
    //    延迟纤程栈在 DelayFiberProc 内以其栈上探针再次校验。
    BYTE mainProbe = 0;
    const uintptr_t mp = reinterpret_cast<uintptr_t>(&mainProbe);
    const std::vector<Range> excludes{
        Range{(mp > kStackGuard) ? (mp - kStackGuard) : 0u, mp + 4096u},  // 主纤程栈保守带
        FnRange(&DelayFiberProc), FnRange(&XorTarget), FnRange(&TimerThreadProc),  // 例程代码页
        Range{reinterpret_cast<uintptr_t>(s.key), reinterpret_cast<uintptr_t>(s.key) + sizeof(s.key)},
        Range{reinterpret_cast<uintptr_t>(&s), reinterpret_cast<uintptr_t>(&s) + sizeof(s)}
    };
    const Range target{
        reinterpret_cast<uintptr_t>(s.targetBase),
        reinterpret_cast<uintptr_t>(s.targetBase) + s.targetSize
    };
    if (!ValidateExclusions(target, excludes, s.err)) {
        s.rc = 3;
        EmitLog(cfg, LVL_ERROR, "fiber.reject", s.rc, "target range validation failed", s.err);
        return s.rc;
    }

    // 4) VirtualQuery 基线核对：必须是 MEM_COMMIT / MEM_PRIVATE 且为可执行页。
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(s.targetBase, &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.BaseAddress != s.targetBase || mbi.RegionSize < s.targetSize ||
        mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE ||
        (mbi.Protect != PAGE_EXECUTE_READ && mbi.Protect != PAGE_EXECUTE_READWRITE)) {
        s.rc = 3;
        s.err = "E_VERIFY: unexpected target memory baseline";
        EmitLog(cfg, LVL_ERROR, "target.baseline", s.rc, "baseline query failed", s.err);
        return s.rc;
    }
    s.baselineProtect = mbi.Protect;
    EmitLog(cfg, LVL_INFO, "target.baseline", 0, "baseline recorded",
            "", static_cast<long long>(s.targetSize));

    // 5) 把当前线程转为主纤程；ERROR_ALREADY_FIBER 表示已有纤程状态，拒绝接管。
    s.primaryFiber = ConvertThreadToFiber(nullptr);
    if (s.primaryFiber == nullptr) {
        const DWORD gle = GetLastError();
        s.rc = (gle == ERROR_ALREADY_FIBER) ? 3 : 2;
        s.err = (s.rc == 3 ? "E_VERIFY: ERROR_ALREADY_FIBER" :
                             "E_INTERNAL: ConvertThreadToFiber failed (Win32 " + std::to_string(gle) + ")");
        EmitLog(cfg, LVL_ERROR, "fiber.converted", s.rc, "thread-to-fiber conversion failed", s.err);
        return s.rc;
    }
    s.converted = true;
    EmitLog(cfg, LVL_INFO, "fiber.converted", 0, "current thread converted to primary fiber");

    // 6) 建立延迟纤程（64 KiB 栈），随后创建同步事件与独立计时线程。
    s.delayFiber = CreateFiber(kFiberStackReserve, DelayFiberProc, &s);
    if (s.delayFiber == nullptr) {
        s.rc = 2;
        s.err = "E_INTERNAL: CreateFiber failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "delay fiber creation failed", s.err);
        return s.rc;
    }
    EmitLog(cfg, LVL_INFO, "fiber.created", 0, "delay fiber created with 65536-byte stack");

    s.hResume = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    s.hStop = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    if (s.hResume == nullptr || s.hStop == nullptr) {
        s.rc = 2;
        s.err = "E_INTERNAL: CreateEventW failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "event creation failed", s.err);
        return s.rc;
    }
    s.timerArgs = TimerArgs{s.hStop, s.hResume, s.sleepMs};
    s.hTimerThread = CreateThread(nullptr, 0, TimerThreadProc, &s.timerArgs, 0, nullptr);
    if (s.hTimerThread == nullptr) {
        s.rc = 2; s.err = "E_INTERNAL: CreateThread failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "timer thread creation failed", s.err);
        return s.rc;
    }
    s.timerStarted = true;
    // 7) 切入延迟纤程：加密、非告警等待、解密、保护恢复与切回均在该纤程内完成。
    //    SwitchToFiber 无返回值；错误通过 s.rc / s.err 带回主纤程。
    SwitchToFiber(s.delayFiber);
    if (s.rc != 0) { EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "fiber cycle failed", s.err); return s.rc; }
    // 8) 停止计时线程：正常到期时它已返回，提前失败时由 hStop 令其退出。
    SetEvent(s.hStop);
    if (WaitForSingleObject(s.hTimerThread, 5000) != WAIT_OBJECT_0) {
        s.rc = 2; s.err = "E_INTERNAL: timer thread did not exit within 5000 ms";
        EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "timer thread cleanup failed", s.err);
        return s.rc;
    }
    EmitLog(cfg, LVL_INFO, "fiber.cycle.ok", 0, "fiber switched back and created fiber deleted");
    return 0;
}

int run(int argc, char** argv) {
    Config cfg;
    std::string err, unknownDetail;
    bool unknownWarn = false;
    const int cfgRc = LoadConfig(argc, argv, cfg, err, unknownWarn, unknownDetail);
    if (cfgRc != 0) { EmitLog(cfg, LVL_ERROR, "fatal", cfgRc, "configuration failed", err); return cfgRc; }
    if (unknownWarn) EmitLog(cfg, LVL_WARN, "config.unknown", 0, "unknown JSON fields ignored: " + unknownDetail);
    if (cfg.selftest) {
        EmitLog(cfg, LVL_INFO, "selftest.begin", 0, "read-only selftest started");
        std::printf("selftest=ok log_level=%s sleep_ms=%lu size=%lu "
                    "exclude=fiber_stack,main_stack,routines,key,session "
                    "wait=non-alertable api_touched=none\n",
                    cfg.logLevelName.c_str(), static_cast<unsigned long>(cfg.sleepMs),
                    static_cast<unsigned long>(cfg.targetSize));
        EmitLog(cfg, LVL_INFO, "selftest.ok", 0, "read-only selftest passed");
        return 0;
    }
    EmitLog(cfg, LVL_INFO, "config.loaded", 0, "config loaded: log_level=" + cfg.logLevelName + " selftest=0");
    Session s;
    s.cfg = &cfg; s.sleepMs = cfg.sleepMs; s.targetSize = cfg.targetSize;
    RollbackGuard guard(s);
    try {
        const int rc = Execute(s);
        guard.RestoreAndCleanup();  // 幂等：正常路径也执行清理
        return rc;
    } catch (const std::exception& ex) {
        const int rc = (s.rc != 0) ? s.rc : 2;
        const std::string detail = s.err.empty() ? std::string("E_INTERNAL: std::exception") : s.err;
        guard.RestoreAndCleanup();
        EmitLog(cfg, LVL_ERROR, "rollback.applied", rc, "exception aborted fiber cycle", detail);
        EmitLog(cfg, LVL_ERROR, "fatal", rc, OneLine(ex.what(), 180), detail);
        return rc;
    } catch (...) {
        const int rc = (s.rc != 0) ? s.rc : 2;
        guard.RestoreAndCleanup();
        EmitLog(cfg, LVL_ERROR, "rollback.applied", rc, "unknown exception aborted fiber cycle", "E_INTERNAL: unknown exception");
        return rc;
    }
}

}  // namespace

int main(int argc, char** argv) { return run(argc, argv); }
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 离线确认参数与排除区策略，不把测试图样区当作真实载荷执行或注入其它进程。
检测/噪声：本进程内 Fiber 创建/切换与 `VirtualProtect` 不产生 Sysmon 10（`ProcessAccess`），也不产生 Sysmon 8（`CreateRemoteThread`）；`ConvertThreadToFiber`/`CreateFiber`/`SwitchToFiber`/`DeleteFiber` 的调用痕迹可由用户态 API 钩子或调用栈采集观察，`SwitchToFiber` 主要是用户态栈切换、通常无独立内核事件；`VirtualProtect`/`NtProtectVirtualMemory` 可由 ETW-TI、页保护快照与内存扫描差异观察，`stderr` 日志属本机自产留痕。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Foliage与Fiber.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Foliage与Fiber.exe`，编译产物不提交）。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法并退出，不解析配置、不调用任何 Fiber/内存 API | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、JSON/路径/数值校验，向 `stdout` 输出目标长度、等待时长、日志级别、排除区策略与非告警等待语义；不调用 `VirtualAlloc`/`VirtualProtect`/`ConvertThreadToFiber`/`CreateFiber`/`SwitchToFiber`/`CreateThread`，不修改内存 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`，可选 `config.unknown`） |
| 正常周期 | `VirtualAlloc` → 填充测试图样 → `VirtualQuery` 基线 → `ConvertThreadToFiber` → `CreateFiber` → `SwitchToFiber` → 翻转 RW → 加密 → 非告警等待 → 计时线程 `SetEvent` → 解密 → 恢复基线保护 → 校验明文 → 切回主纤程 → `DeleteFiber` 删除自建纤程 | 0 | `E_OK`（`target.baseline`/`fiber.converted`/`fiber.created`/`fiber.encrypted`/`fiber.waiting`/`fiber.resumed`/`fiber.decrypted`/`fiber.cycle.ok`） |
| 默认 `./cskf.json` 不存在 | 跳过文件层，继续环境变量与编译期默认宏 | — | — |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝，不进入 Fiber 链 | 3 | `E_JSON`（`fatal`） |
| JSON `log_level` 类型不符、排除区重叠、页基线与 `VirtualProtect` 旧保护不符、`ERROR_ALREADY_FIBER`、解密后明文校验不符 | 校验失败；已进入 Fiber 链时先解密并恢复保护再切回主纤程 | 3 | `E_VERIFY`（`fiber.reject`/`fiber.decrypted`/`fatal`） |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在或不可读、`--log-level` 非枚举、`--sleep-ms` 或 `--size` 越界、`--size` 非 4096 倍数、路径含 `..`/超 260 字符 | 参数层拒绝，不分配内存、不建纤程 | 1 | `E_ARG`（`fatal`） |
| 默认配置文件读取被 `ERROR_ACCESS_DENIED` 拒绝 | 不继续合并，退出 4 | 4 | `E_PERM`（`fatal`） |
| `VirtualProtect` 改 RW 或恢复基线返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` | 在能力受限页面（CFG/CIG/ACG 或 EDR 保护）上的预期失败面，未实测；RAII 回滚并切回主纤程 | 4 | `E_PERM`（`fiber.protect`/`rollback.applied`） |
| `VirtualAlloc`、`CreateFiber`、`CreateEventW`、`CreateThread`、`VirtualQuery`、`WaitForSingleObject` 非权限类失败，或计时线程超时未收束 | 记录 Win32 错误码，RAII 释放已分配资源 | 2 | `E_INTERNAL`（`fatal`/`rollback.applied`） |
| 延迟纤程内栈排除校验失败或保护翻转失败 | 通过 `session.rc` 把错误传回主纤程，执行 `SwitchToFiber(primaryFiber)` 后由主纤程清理；不加密未校验区 | 2 或 3 | `E_INTERNAL` / `E_VERIFY`（`fiber.stack_checked`/`fiber.protect`） |
| C++ 异常或未知异常 | `RollbackGuard` 析构执行解密、恢复基线保护、清密钥、`DeleteFiber`（仅自建纤程）、停止计时线程与释放内存；返回映射后的 0–4 | 2（或映射码） | `E_INTERNAL`（`rollback.applied`/`fatal`） |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，成功流程仍退出 0 | — | — |

## 对应检测观测

以下观测点按库内 [睡眠混淆与内存加密：检测映射](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)、[遥测覆盖与盲区：检测映射](../../../../检测工程与证据/遥测覆盖与盲区/检测映射.md) 与 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，具体事件号与字段名以目标 Windows build 与采集配置为准，规则命中阈值**写卡时回填**。

- **Fiber API 调用与线程上下文切换痕迹**：`ConvertThreadToFiber`、`CreateFiber`、`SwitchToFiber` 与 `DeleteFiber` 是 `kernel32.dll` 导出，具备用户态 API 钩子或调用栈采集能力的 EDR 可记录调用线程 ID 与调用栈；`SwitchToFiber` 本身主要是用户态栈/寄存器切换，通常没有独立的内核事件，不能只靠 Sysmon 看到。ETW-TI（`Microsoft-Windows-Threat-Intelligence`，`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）在具备 Anti-Malware PPL 消费方时可为同期的 `NtProtectVirtualMemory` 等调用提供 `CallStack`/`Rip`，订阅需相应权限。关键判据是**同一线程 ID 在短时间内出现主纤程→延迟纤程→主纤程的栈切换**，而 `Microsoft-Windows-Kernel-Process` 的线程创建/退出事件不因 Fiber 切换而增加；本卡的独立计时线程是唯一额外线程，可由内核进程/线程事件与其退出时间配对。对应 YARA/Sigma 规则名与阈值**写卡时回填**。
- **非告警等待与 APC 不派发**：等待线程在 `WaitForSingleObject(hResume, INFINITE)` 期间 `WaitReason=UserRequest`，调用栈止于 `ntdll!NtWaitForSingleObject`→`kernelbase!WaitForSingleObject`，且**不是** `SleepEx(..., TRUE)`/`WaitForSingleObjectEx(..., TRUE)` 的 alertable 帧。按库内 [微软文档-定时器与APC语义摘注](../../../../终端检测机制深挖/睡眠混淆与内存加密/拆解注释/微软文档-定时器与APC语义摘注.md)，常规用户态 APC（`QueueUserAPC`、`SetWaitableTimer` 完成例程）在该窗口内不会派发；检测侧若只按「alertable 等待 + APC 回调」建模会漏掉这条链，应把「保护翻转 + 非告警等待 + 同线程栈切换」作为组合判据。具体阈值**写卡时回填**。
- **页保护翻转**：`VirtualProtect`/`NtProtectVirtualMemory` 把目标 `MEM_PRIVATE` 区在 `PAGE_EXECUTE_READ`（`0x20`）与 `PAGE_READWRITE`（`0x04`）之间翻转，并随等待时长保持 RW，`MEMORY_BASIC_INFORMATION` 的 `BaseAddress`、`RegionSize`、`Protect`、`State`、`Type` 可对照；连续 10–100 ms 间隔 `VirtualQuery` 或 ETW-TI 的 `NtProtectVirtualMemory`（含 `CallStack`/`Rip`）可捕获。同进程自改页**不产生** Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20 / `PROCESS_VM_OPERATION` 0x8），也不能把「无 Sysmon 10」判为无页翻转。对应规则名与阈值**写卡时回填**。
- **C2 内存扫描差异（本卡只做对照）**：本卡不实现 C2 或真实载荷，但扫描器在加密窗口与唤醒窗口看到的结果不同：窗口内目标区为 RW、内容为确定性异或后的高熵字节，基于可执行页与代码特征的扫描难以命中明文；解密并恢复 `PAGE_EXECUTE_READ` 后，测试图样恢复，常规只读内存扫描可再次看到明文。pe-sieve 类工具的 `suspicious`/`unknown` 分区与熵值判据见库内 [检测映射第 2、3 节](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)；实际 C2 植入体的内存扫描匹配规则与误报白名单**写卡时回填**。
- **ATT&CK 关联**：`T1620`（Reflective Code Loading，[库内原子测试用例](../../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)）与 `T1027`（Obfuscated Files or Information，[库内原子测试用例](../../../AtomicRedTeam/atomics/T1027/T1027.md)、`T1027.001` [二进制填充/加密对照](../../../AtomicRedTeam/atomics/T1027.001/T1027.001.md)）对应「内存内加解密与隐藏」这一类防御规避行为；本卡只在自有进程验证可观测性，不实现反射加载或真实混淆投递。库内针对 Fiber 等待链的专用检测映射条目**写卡时回填**。

## 清理与回滚

- 程序内回滚：`RollbackGuard` 在成功路径与异常路径都会执行。若目标区仍为密文，先 `VirtualProtect(..., PAGE_READWRITE, ...)` 再异或解密，按 `VirtualQuery` 记录的基线恢复保护；随后 `SecureZeroMemory` 清零 16 字节异或密钥；用 `GetCurrentFiber()` 核对当前不是延迟纤程后，仅对 `CreateFiber` 建立的纤程调用一次 `DeleteFiber`（主纤程不调用 `DeleteFiber`，随线程退出释放）；置位 `hStop` 并等待计时线程退出；关闭 `hResume`、`hStop`、`hTimerThread`；`VirtualFree(targetBase, 0, MEM_RELEASE)` 释放测试区，记 `rollback.applied` 与 `cleanup.done`。
- 主流程收束：`SwitchToFiber` 回到主纤程后先检查 `session.rc`，再置位 `hStop`、等待计时线程结束，正常返回由 RAII 完成上述清理；延迟纤程禁止自己调用 `DeleteFiber`，否则触发线程 `ExitThread`。
- 进程与虚拟机：所有改动只存在于自有靶场进程地址空间；结束该自建测试进程（仅对已确认的自建进程操作），或关闭隔离测试虚拟机并恢复测试前快照；异常路径若保护恢复失败，优先终止该自建进程，不手工改写系统 DLL。
- 删除测试产物：删除编译产生的 `Foliage与Fiber.exe`、`.obj`，重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志与配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 ETW-TI 会话、调整 Sysmon 配置或开启审核策略，用测试前备份恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-38 需求行与交付约定。
- [免杀与终端规避代码卡 README](../../../README.md)：`规避/sleep/` 子目录用途与 R-C2X-38 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [睡眠混淆与内存加密：机制与源码拆解](../../../../终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)、[README](../../../../终端检测机制深挖/睡眠混淆与内存加密/README.md)、[微软文档-定时器与APC语义摘注](../../../../终端检测机制深挖/睡眠混淆与内存加密/拆解注释/微软文档-定时器与APC语义摘注.md)：等待/APC/定时器语义、Foliage 多步 APC 链与 KsecDD IOCTL、Ekko/Foliage/DeathSleep/DeepSleep 对照、观测点与盲区（均为静态阅读、未实机验证）。
- [上游原文 README](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/README.md)、[SHA256SUMS.txt](../../../../终端检测机制深挖/睡眠混淆与内存加密/上游原文/SHA256SUMS.txt)、[来源说明：睡眠混淆与内存加密](../../../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)：上游固定提交、许可与校验清单；FOLIAGE 克隆在固定提交处无 `LICENSE` 文件，仅登记来源、未复制源码字节。
- [遥测覆盖与盲区：检测映射](../../../../检测工程与证据/遥测覆盖与盲区/检测映射.md)、[Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)、[T1620 原子测试](../../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[T1027 原子测试](../../../AtomicRedTeam/atomics/T1027/T1027.md)、[T1027.001 原子测试](../../../AtomicRedTeam/atomics/T1027.001/T1027.001.md)：页保护遥测、Sysmon 字段边界与 ATT&CK 编号对照。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| ConvertThreadToFiber function (winbase.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-convertthreadtofiber> | Windows SDK 10.0.22621；文档页以官方站点为准 | 文档 CC BY 4.0 |
| CreateFiber function (winbase.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createfiber> | Windows SDK 10.0.22621；文档页以官方站点为准 | 文档 CC BY 4.0 |
| SwitchToFiber function (winbase.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-switchtofiber> | Windows SDK 10.0.22621；文档页以官方站点为准 | 文档 CC BY 4.0 |
| DeleteFiber function (winbase.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-deletefiber> | Windows SDK 10.0.22621；文档页以官方站点为准 | 文档 CC BY 4.0 |
| Using Fibers | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/procthread/using-fibers> | 文档页以官方站点为准 | 文档 CC BY 4.0 |
| Asynchronous Procedure Calls / Using a Waitable Timer with an Asynchronous Procedure Call | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> ；<https://learn.microsoft.com/en-us/windows/win32/sync/using-a-waitable-timer-with-an-asynchronous-procedure-call> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，文档 `ms.date 2018-05-31` | 文档 CC BY 4.0 |
| VirtualProtect / VirtualQuery / WaitForSingleObject / CreateEventW | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> ；<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| y11en/FOLIAGE（fork，原 SecIdiot/FOLIAGE） | Austin Hudson / GuidePoint Security LLC（fork 维护者 y11en） | <https://github.com/y11en/FOLIAGE> | 库内登记固定提交 `32a2da05282f38d8859b091312708ee9f2840297`；仅机制对照，未复制源码 | 仓库根无 `LICENSE` 文件，许可未明确；源码含版权声明，仅作出处标注 |
| MITRE ATT&CK：T1620 Reflective Code Loading / T1027 Obfuscated Files or Information | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1027/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、Intel APX 名称、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游仓库源码仅以库内相对链接引用，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例时间戳与等待时长均为虚构。

取得日期：2026-12-22。
