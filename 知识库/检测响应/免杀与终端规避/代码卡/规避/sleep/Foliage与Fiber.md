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

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Foliage与Fiber.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Foliage与Fiber.exe`，编译产物不提交）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `Foliage与Fiber.cpp`。

### 1. 文件头、编译期开关、配置常量与 Config 结构

本段给出 `Foliage与Fiber.cpp` 的 x64 编译前提、Windows 与标准库头文件、D02 编译期默认宏，以及组件名、大小上限、靶场默认参数、栈排除余量、`LogLevel` 与 `Config` 定义。它只做编译期声明，不执行任何 Fiber 或内存 API；`Config` 供后续四层配置合并与日志过滤共用，默认值仅在命令行、环境变量与 JSON 都未提供时兜底。

```cpp
// Foliage与Fiber.cpp 第 1/12 段：文件头、编译期开关、配置常量与 Config 结构
// Foliage与Fiber.cpp — R-C2X-38 单文件 C++17 实现（MSVC x64，仅自有隔离靶场进程）
// 用途：在自有进程内验证 Fiber 切换 + 非告警等待 + 页保护翻转 + 内存加密的可观测性。
// 输入：--config / CSKF_CONFIG / ./cskf.json 中的 log_level，以及 --sleep-ms、--size、--selftest。
// 输出：stderr 的 JSON Lines 日志；--selftest 与 --help 输出到 stdout。
// 依赖：Windows.h（kernel32.lib），无自定义头文件；_WIN32_WINNT >= 0x0601。
// 边界：目标区只填确定性测试图样并从不执行；不含载荷、C2、凭据或真实密钥。
// _WIN32_WINNT 提升到 Windows 7（0x0601）以保证 Fiber 与 CreateEventW 声明可用；仅在未定义时设置，避免覆盖调用方构建宏。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0601
#endif
// 显式要求 x64：Fiber 栈增长方向、VirtualQuery 基线与 uintptr_t 区间运算均按 64 位地址空间假设，32 位编译直接失败。
#ifndef _WIN64
#error "R-C2X-38 requires MSVC x64: Fiber stack/layout and VirtualQuery baseline assume 64-bit."
#endif
// windows.h 提供 Fiber、VirtualAlloc/VirtualProtect/VirtualQuery、同步事件与线程 API；kernel32.lib 由构建行链接。
#include <windows.h>

// 标准库头分别提供：算法与整数上限、日志时间戳、定宽整数与格式化、控制台输出、文件读取、未知键去重、字符串与向量。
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

// 匿名命名空间：所有常量、配置结构与实现仅本翻译单元可见，避免与宿主进程中的其他代码发生符号冲突。
namespace {

// ---------- D02 配置与日志 ----------
// D02 编译期默认占位符：仅当命令行、CSKF_* 环境变量与 JSON 都未提供时兜底，正式配置由 LoadConfig 合并。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// 下列常量集中定义组件名、D02 上限、靶场默认参数与排除区保守余量，供配置校验、日志与 Fiber 流程共用。
constexpr const char* kComponent = "fiberobf";
// kMaxConfigBytes=1 MiB 与 kMaxPathChars=260 来自 D02 约束；kMaxLogMsg=256 限制单行日志的 msg/err 长度。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;    // D02：JSON 配置 ≤1 MiB
constexpr size_t kMaxPathChars = 260u;               // D02：path 长度 ≤260
constexpr size_t kMaxLogMsg = 256u;
// 等待时长、目标区长度、栈保留量与栈排除余量均为靶场默认值；目标区至少一页且按 4096 对齐，便于观察页保护翻转。
constexpr DWORD kDefaultSleepMs = 2000u;             // 靶场等待默认值（毫秒）
constexpr SIZE_T kDefaultTargetSize = 65536u;        // 靶场目标区默认值（字节）
constexpr SIZE_T kMinTargetSize = 4096u;             // 至少一页，便于观察页保护
constexpr SIZE_T kMaxTargetSize = 1048576u;          // 1 MiB 上限
constexpr SIZE_T kFiberStackReserve = 64u * 1024u;   // CreateFiber 栈保留量（字节）
constexpr SIZE_T kStackGuard = 128u * 1024u;         // 主/延迟纤程栈的保守排除余量

// LogLevel 枚举对应 D02 四个日志级别，数值递增表示严重度递增，用于 EmitLog 的阈值过滤。
enum LogLevel { LVL_DEBUG = 0, LVL_INFO = 1, LVL_WARN = 2, LVL_ERROR = 3 };

// Config 汇总四层合并结果：cliLogLevel/hasCliLogLevel 保留命令行层供 LoadConfig 判定优先级，configExplicit 区分显式与默认配置路径。
struct Config {
    std::string configPath = CSKF_CONFIG_DEFAULT;
    bool configExplicit = false;   // --config 或 CSKF_CONFIG 视为显式指定
    std::string cliLogLevel;       // 命令行层 <LOG_LEVEL>，供四层合并使用
    bool hasCliLogLevel = false;
    int logLevel = LVL_INFO;
    std::string logLevelName = "INFO";
    DWORD sleepMs = kDefaultSleepMs;
// sleepMs/targetSize 为经范围校验后的运行参数；selftest 为只读自检开关，不触碰任何内存或 Fiber API。
    SIZE_T targetSize = kDefaultTargetSize;
    bool selftest = false;
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖两个默认宏，默认值只作靶场占位符。
检测/噪声：无独立行为，随主流程（run 与 Execute）触发；本段只有编译期声明与宏，运行时不产生文件、进程或内存事件。

### 2. UTF-8 校验、日志文本整理与时间戳

本段实现配置与路径的 UTF-8 无 BOM 校验、JSON 字符串转义、单行截断、RFC 3339 UTC 毫秒时间戳与级别名解析。输入为配置文本或日志文本，输出为合法性布尔值或格式化字符串；非法 UTF-8/BOM 由调用方归 `E_JSON`（配置）或 `E_ARG`（路径），非法级别名归 `E_ARG`。

```cpp
// Foliage与Fiber.cpp 第 2/12 段：UTF-8 校验、日志文本整理与时间戳
// ---------- UTF-8 校验、日志文本整理与时间戳 ----------
// UTF-8 无 BOM 与基本合法性校验：拒绝 BOM、孤立 continuation、越界码点与超长编码。
// IsValidUtf8：校验字符串是否为合法 UTF-8 且无 BOM。输入为配置路径或 JSON 文本；
// 返回 true 表示可安全用于后续解析，false 表示含 BOM、孤立续字节、超长编码、越界码点或代理项，
// 调用方按 E_JSON（配置文本，退出 3）或 E_ARG（路径，退出 1）拒绝。
bool IsValidUtf8(const std::string& s) {
// D02 要求 JSON 无 UTF-8 BOM；BOM 前缀 EF BB BF 直接判非法。
    if (s.size() >= 3 && s[0] == '\xEF' && s[1] == '\xBB' && s[2] == '\xBF') return false;  // D02：BOM 按 E_JSON 拒绝
// 逐码点扫描：ASCII 单字节直接前进，多字节首字节决定续字节数量 need 与初始码点高位。
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t need = 0; uint32_t cp = 0;
        if (c <= 0x7F) { ++i; continue; }
// 0xC2..0xDF 为合法 2 字节首字节（0xC0/0xC1 会产生超长编码，故拒绝）。
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1Fu; }
// 0xE0..0xEF 为 3 字节首字节；0xF0..0xF4 为 4 字节首字节，上界排除 >U+10FFFF 的码点。
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0Fu; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07u; }
        else return false;
// 剩余字节不足 need 表示多字节序列被截断，直接返回 false。
        if (i + need >= s.size()) return false;
// 逐个续字节校验 10xxxxxx 格式并把低 6 位拼入码点。
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0u) != 0x80u) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
// 拒绝超长编码（2 字节需 ≥0x800、3 字节需 ≥0x10000），下一行再拒绝越界码点与 UTF-16 代理区。
        if ((need == 2 && cp < 0x800u) || (need == 3 && cp < 0x10000u)) return false;
        if (cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
// 前进 need+1 字节进入下一个码点；全部字节通过则返回 true。
        i += need + 1;
    }
    return true;
}

// 日志字符串转义：控制字符写成 \u00XX，保证 JSON Lines 每行一个完整对象。
// JsonEscape：把任意字节串转义为 JSON 字符串内容（不含外层引号）。输入 msg/err/event 文本，
// 返回符合 RFC 8259 的转义串；引号、反斜杠与控制字符逐项转义，其余字节（含 UTF-8 多字节）原样保留，
// 保证 stderr 上每行 JSON Lines 结构完整，无失败分支。
std::string JsonEscape(const std::string& s) {
    std::string out;
// 按无符号字节遍历，避免高位字节被符号扩展误判为控制字符。
    for (char ch : s) {
        unsigned char c = static_cast<unsigned char>(ch);
// 双引号与反斜杠必须加反斜杠转义；换行、回车、制表符用短转义形式。
        if (c == '"') out += "\\\""; else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
// 其余 C0 控制字符转成 \u00xx；可打印字节直接追加。
        else if (c < 0x20u) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned>(c)); out += b; }
        else out += ch;
    }
    return out;
}

// OneLine：将日志文本压成单行并截断到 maxLen。输入任意字符串与长度上限，
// 返回把 C0 控制字符与 DEL 替换为空格后的单行串；超过上限直接截断，
// 防止换行伪造额外 JSON Lines 或日志过长，无失败分支。
std::string OneLine(const std::string& s, size_t maxLen) {
    std::string out;
    for (char ch : s) {
        unsigned char c = static_cast<unsigned char>(ch);
// 控制字符与 0x7F 统一替换为空格，避免注入换行破坏一行一条的日志约定。
        out += (c < 0x20u || c == 0x7Fu) ? ' ' : ch;
    }
// 超过 maxLen 直接截断，不补省略号，保证日志字段长度有界。
    return out.size() > maxLen ? out.substr(0, maxLen) : out;
}

// UtcNowIso：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为系统时钟，返回带 Z 后缀的字符串；固定 UTC 不使用本地时区，gmtime_s 失败概率极低不设回退。
std::string UtcNowIso() {
    using namespace std::chrono;
// 取系统时钟当前时刻并换算为 time_t 与秒内毫秒余数（0..999）。
    const auto now = system_clock::now();
    const std::time_t t = system_clock::to_time_t(now);
    const long long ms = duration_cast<milliseconds>(now.time_since_epoch()).count() % 1000;
// MSVC 安全版本 gmtime_s 填充 UTC 分解时间；格式化时年份需 +1900、月份需 +1。
    std::tm utc{}; gmtime_s(&utc, &t);  // MSVC 安全版本；UTC 毫秒时间戳必须带 Z
    char buf[32];
// 按固定格式写入 32 字节栈缓冲，毫秒按三位补零并附 Z 后缀。
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, ms);
    return std::string(buf);
}

// LevelFromName：把级别名解析为 LogLevel 数值。输入 "DEBUG"/"INFO"/"WARN"/"ERROR"，
// 返回 0..3；无法识别时返回 -1，供 LoadConfig 报 E_ARG 并退出 1。
int LevelFromName(const std::string& n) {
    if (n == "DEBUG") return LVL_DEBUG;
    if (n == "INFO") return LVL_INFO;
    if (n == "WARN") return LVL_WARN;
    return (n == "ERROR") ? LVL_ERROR : -1;
}
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提（时间戳依赖系统时钟，`gmtime_s` 失败概率极低不设回退）。
检测/噪声：无独立行为，随主流程（配置合并与 EmitLog）触发；不产生文件、进程或网络事件。

### 3. JSON Lines 日志输出与 JSON 空白跳过

本段实现 `EmitLog` 与 `SkipWs`：`EmitLog` 按 `cfg.logLevel` 过滤后向 `stderr` 输出字段齐全的单行 JSON 对象，可选 `err`、`bytes`、`duration_ms` 仅在有效时追加；`SkipWs` 供 JSON 解析器跳过空白。写失败不改变程序退出码，日志不写密钥、测试图样字节或内存地址。

```cpp
// Foliage与Fiber.cpp 第 3/12 段：JSON Lines 日志输出与 JSON 空白跳过
// ---------- JSON Lines 日志输出（stderr）与 JSON 空白跳过 ----------
// 所有日志写到 stderr，固定字段齐全；可选字段不适用时省略，不写 null。
// EmitLog：按 D02 第 4 节向 stderr 输出一行 JSON Lines 日志。
// 输入 cfg（提供过滤阈值）、level、event、rc（0..4）、msg，以及可选 err（非空才写）、
// bytes（≥0 才写）、durationMs（≥0 才写）；无返回值。
// 失败分支：级别超出 0..3 或低于 cfg.logLevel 时直接丢弃；stderr 写失败不改变程序退出码。
void EmitLog(const Config& cfg, int level, const char* event, int rc,
// 日志字段与 D02 第 4 节一致：ts、level、component=fiberobf、event、session_id/task_id、rc、msg。
             const std::string& msg, const std::string& err = "",
             long long bytes = -1, long long durationMs = -1) {
// level 到级别名的静态映射表，与 LogLevel 枚举顺序一一对应。
    static const char* kLevelName[] = {"DEBUG", "INFO", "WARN", "ERROR"};
// 阈值过滤：低于配置级别或越界的日志不输出，保证 <LOG_LEVEL> 生效。
    if (level < cfg.logLevel || level < LVL_DEBUG || level > LVL_ERROR) return;
// 按固定字段顺序拼接 ts、level、component=fiberobf、event、空 session_id/task_id、rc 与转义后的 msg。
    std::string line = "{\"ts\":\"" + UtcNowIso() + "\",\"level\":\"" + kLevelName[level] +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + JsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
// msg 先经 OneLine 压平并限长至 kMaxLogMsg，再做 JSON 转义，防止引号或换行破坏结构。
        ",\"msg\":\"" + JsonEscape(OneLine(msg, kMaxLogMsg)) + "\"";
// 可选 err 仅在非空时追加并转义，避免输出无意义空字段。
    if (!err.empty()) line += ",\"err\":\"" + JsonEscape(OneLine(err, kMaxLogMsg)) + "\"";
// 可选 bytes 与 duration_ms 仅在非负时追加，分别记录目标区长度与周期耗时。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
// 可选字段省略而非写 null，符合 D02 对精简 JSON Lines 的约定。
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
// 结束 JSON 对象并补换行，保证一行一个完整对象。
    line += "}\n";
// 写入并立即刷新 stderr，重定向到文件时可实时落盘。
    std::fputs(line.c_str(), stderr);
// 日志只含事件语义与计数，不打印密钥、测试图样字节或内存地址。
    std::fflush(stderr);
}

// ---------- 最小 JSON 顶层对象解析（只取 log_level，拒绝语法错/BOM/重复键/尾随内容） ----------
// SkipWs：跳过 JSON 允许的四种空白（空格、制表、回车、换行）。输入文本与读下标 i，
// 原地推进 i；无返回值，非空白字符保持不变，供后续解析定位。
void SkipWs(const std::string& s, size_t& i) {
// 循环消费空白直至文本结束或遇到非空白，解析函数据此判断是否缺失分隔符。
    while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i;
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，内容仅含事件名、级别、状态文本与计数，不含密钥、图样字节或地址。

### 4. 最小 JSON 字符串解析与未知值跳过

本段提供 `ParseJsonString` 与 `SkipJsonValue`，只用标准库完成 RFC 8259 子集的字符串解码与嵌套值语法跳过，深度上限 16。输入为文本与读下标，输出为解码串或推进后的下标；裸控制字符、非法转义、`\u` 转义、超深度或未闭合结构均返回 `false`，由 `ParseConfigJson` 归 `E_JSON`（退出 3）。

```cpp
// Foliage与Fiber.cpp 第 4/12 段：最小 JSON 字符串解析与未知值跳过
// ---------- 最小 JSON 词法与值跳过（RFC 8259 子集） ----------
// 字符串字面量：支持常见转义；配置文件使用 ASCII 键值，\u 转义按 E_JSON 拒绝。
// ParseJsonString：解析 JSON 字符串字面量并解码常见转义。输入文本、读下标 i 与输出 out，
// 成功时把 i 推进到闭合引号之后并返回 true；起始非引号、裸控制字符、非法转义、\u 转义或
// 文本耗尽未闭合均返回 false，由调用方归 E_JSON(3)。配置文件仅使用 ASCII 键值。
bool ParseJsonString(const std::string& s, size_t& i, std::string& out) {
// 起始字符必须是双引号，否则不是字符串字面量。
    if (i >= s.size() || s[i] != '"') return false;
// 消费起始引号并清空输出缓冲，准备接收解码结果。
    ++i; out.clear();
    while (i < s.size()) {
// 逐字符扫描，遇未转义的闭合引号即成功返回。
        const char c = s[i++];
        if (c == '"') return true;
// 未转义的 C0 控制字符在 JSON 中非法，直接拒绝。
        if (static_cast<unsigned char>(c) < 0x20u) return false;  // 裸控制字符非法
// 普通字节（含 UTF-8 多字节序列）原样写入；反斜杠进入转义分支。
        if (c != '\\') { out += c; continue; }
// 反斜杠后必须还有字符，否则字面量被截断。
        if (i >= s.size()) return false;
        const char e = s[i++];
// 简单转义：引号、反斜杠与斜杠输出对应字符；b/f/n/r/t 映射为相应控制字符。
        if (e == '"' || e == '\\' || e == '/') out += e;
        else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
        else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';
        else if (e == 't') out += '\t';
// \u 数值转义不在本子集支持范围内，按 E_JSON 拒绝。
        else return false;
    }
// 扫描至文本末尾仍未遇到闭合引号，判定字符串未闭合。
    return false;
}

// SkipJsonValue：跳过一个未知字段的 JSON 值并做语法校验。输入文本、读下标 i 与递归深度 depth，
// 成功时推进 i 并返回 true；深度超过 16、字符串非法、对象/数组未闭合、字面量或数字词法非法
// 均返回 false（E_JSON）。不构造 DOM、不保存值内容，仅用于统计并放行未知字段。
// 跳过未知字段的值（字符串、对象、数组、true/false/null、数字），深度上限 16。
bool SkipJsonValue(const std::string& s, size_t& i, int depth) {
// 先跳过值前空白；深度上限与文本耗尽检查防止深层嵌套或截断输入导致失控。
    SkipWs(s, i);
    if (depth > 16 || i >= s.size()) return false;
// 按首字符分派到字符串、对象/数组、字面量或数字分支。
    const char c = s[i];
// 字符串值交给 ParseJsonString 完成转义与闭合校验。
    if (c == '"') { std::string tmp; return ParseJsonString(s, i, tmp); }
// 对象与数组递归跳过，用匹配的 close 字符区分花括号与方括号。
    if (c == '{' || c == '[') {
        const char close = (c == '{') ? '}' : ']';
// 消费起始括号后先处理空对象 {} / 空数组 [] 的快捷分支。
        ++i; SkipWs(s, i);
        if (i < s.size() && s[i] == close) { ++i; return true; }
        while (true) {
// 对象成员必须先有字符串键与冒号；数组元素直接进入值解析。
            if (close == '}') {  // 对象成员先跳过键名与冒号
                std::string key;
                if (!ParseJsonString(s, i, key)) return false;
                SkipWs(s, i);
// 键后必须是冒号，缺失即语法错误。
                if (i >= s.size() || s[i] != ':') return false;
                ++i;
            }
// 递归解析成员值，深度 +1 并在超过 16 时由入口拒绝。
            if (!SkipJsonValue(s, i, depth + 1)) return false;
            SkipWs(s, i);
// 成员值后必须遇到结束括号或逗号：先排除文本耗尽，再检查闭合与分隔符。
            if (i >= s.size()) return false;
            if (s[i] == close) { ++i; return true; }
// 既非闭合括号也非逗号即语法错误；逗号后继续下一成员。
            if (s[i] != ',') return false;
            ++i;
        }
    }
// true/false/null 按前缀匹配并整体前移下标。
    for (const char* lit : {"true", "false", "null"}) {
        const size_t n = std::strlen(lit);
        if (s.compare(i, n, lit) == 0) { i += n; return true; }
    }
// 数字词法按 RFC 8259 校验：记录起点，仅接受合法整数部分、可选小数与可选指数。
    const size_t start = i;
// 可选负号；负号后仍必须有数字。
    if (i < s.size() && s[i] == '-') ++i;
    if (i >= s.size()) return false;
// 整数部分禁止前导零；非零开头需继续吸收后续数字。
    if (s[i] == '0') ++i;
    else if (s[i] >= '1' && s[i] <= '9') { while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i; }
    else return false;
// 小数点后至少一位数字，随后吸收其余数字。
    if (i < s.size() && s[i] == '.') {
        ++i; if (i >= s.size() || s[i] < '0' || s[i] > '9') return false;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
// 指数标记 e/E 后可带正负号，但必须至少有一位数字。
    if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
        ++i; if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
        if (i >= s.size() || s[i] < '0' || s[i] > '9') return false;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
// 仅当确实消费了至少一个数字字符才返回成功，避免空数字被误判。
    return i > start;
}
```
条件：见卡头前提；本段另需输入文本已由 `LoadJsonLayer` 限制在 1 MiB 内且通过 UTF-8 无 BOM 校验。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析）触发；内存解析不产生文件或进程事件。

### 5. JSON 配置解析与配置层读取

本段定义 `JsonResult`，实现 `ParseConfigJson` 与 `LoadJsonLayer`：解析顶层 JSON 对象、提取 `log_level` 字符串、统计未知字段数量，并按命令行 > `CSKF_CONFIG` > 编译期默认宏选择配置入口后读取文件。显式路径不可读返回 1（`E_ARG`）、默认路径读取被拒返回 4（`E_PERM`）、超 1 MiB 或编码/语法/重复键/尾随内容返回 3（`E_JSON`），默认文件不存在则跳过文件层。

```cpp
// Foliage与Fiber.cpp 第 5/12 段：JSON 配置解析与配置层读取
// JsonResult 汇总 JSON 解析结果：退出码 rc、错误文本、是否含 log_level 及其值、未知字段计数。
struct JsonResult {
    int rc = 0;                 // 0 成功；3 = E_JSON / E_VERIFY
    std::string err;
    bool hasLogLevel = false;
    std::string logLevelValue;
    int unknownCount = 0;
};

// ParseConfigJson：解析顶层 JSON 对象并提取 log_level 字符串。输入完整配置文本，
// 返回 JsonResult：rc=0 成功；rc=3 且 err 以 E_JSON/E_VERIFY 开头表示 UTF-8/BOM、顶层非对象、
// 语法错误、重复键、尾随内容或 log_level 非字符串；未知字段只累计 unknownCount，不打印键值。
JsonResult ParseConfigJson(const std::string& text) {
    JsonResult r;
// 先校验 UTF-8 与无 BOM，失败按 E_JSON 拒绝整个文件。
    if (!IsValidUtf8(text)) { r.rc = 3; r.err = "E_JSON: invalid UTF-8 or BOM"; return r; }
// 跳过前导空白并要求顶层为对象，这是 D02 配置格式约束。
    size_t i = 0;
    SkipWs(text, i);
    if (i >= text.size() || text[i] != '{') { r.rc = 3; r.err = "E_JSON: top-level is not object"; return r; }
// 消费起始花括号；用 set 记录已见键名以检测重复键。
    ++i; SkipWs(text, i);
    std::set<std::string> seen;
// 空对象 {} 合法；非空对象进入成员循环。
    if (i < text.size() && text[i] == '}') ++i;
    else while (true) {
// 键必须是 JSON 字符串；seen.insert 的返回值同时用于检测重复键。
        std::string key;
        if (!ParseJsonString(text, i, key)) { r.rc = 3; r.err = "E_JSON: bad key"; return r; }
        if (!seen.insert(key).second) { r.rc = 3; r.err = "E_JSON: duplicate key"; return r; }
// 键后必须有冒号，再跳过值前空白。
        SkipWs(text, i);
        if (i >= text.size() || text[i] != ':') { r.rc = 3; r.err = "E_JSON: missing colon"; return r; }
        ++i; SkipWs(text, i);
// 仅解析本卡使用的 log_level：非字符串按 E_VERIFY(3) 拒绝，字符串解析失败按 E_JSON(3) 拒绝。
        if (key == "log_level") {
// log_level 必须是 JSON 字符串字面量，数值或布尔一律按 E_VERIFY 拒绝。
            if (i >= text.size() || text[i] != '"') {
                r.rc = 3; r.err = "E_VERIFY: log_level must be string"; return r;
            }
            if (!ParseJsonString(text, i, r.logLevelValue)) { r.rc = 3; r.err = "E_JSON: bad log_level"; return r; }
            r.hasLogLevel = true;
// 其他字段仅计数并经 SkipJsonValue 校验语法，不打印字段名与值。
        } else {
            ++r.unknownCount;  // 未知字段忽略且不打印字段值
            if (!SkipJsonValue(text, i, 0)) { r.rc = 3; r.err = "E_JSON: bad value"; return r; }
        }
// 成员结束后必须是闭合花括号或逗号；文本耗尽或分隔符错误均按 E_JSON 拒绝。
        SkipWs(text, i);
        if (i >= text.size()) { r.rc = 3; r.err = "E_JSON: unterminated object"; return r; }
// 遇到闭合花括号即结束成员循环，并推进下标到对象之后。
        if (text[i] == '}') { ++i; break; }
        if (text[i] != ',') { r.rc = 3; r.err = "E_JSON: expected comma"; return r; }
        ++i; SkipWs(text, i);
    }
// 对象闭合后只允许空白，任何尾随内容都判 E_JSON。
    SkipWs(text, i);
    if (i != text.size()) { r.rc = 3; r.err = "E_JSON: trailing content"; return r; }
    return r;
}

// LoadJsonLayer：读取并合并 JSON 配置层，输出解析出的 log_level 与未知字段提示。
// 输入 cfg（写回 configPath/configExplicit）、cli（命令行层副本）、envConfig、输出参数
// jsonLogLevel/hasJsonLogLevel/err；返回 0 成功，1=E_ARG（路径非法或显式文件不可读）、
// 3=E_JSON（超 1 MiB 或语法/编码错误）、4=E_PERM（默认配置读取被拒绝）。
// 返回 0 成功；1 = E_ARG；3 = E_JSON；4 = E_PERM。默认路径不存在时跳过文件层。
int LoadJsonLayer(Config& cfg, const Config& cli, const std::string& envConfig,
                  std::string& jsonLogLevel, bool& hasJsonLogLevel, std::string& err) {
// 按命令行 > CSKF_CONFIG 环境变量 > 编译期默认宏确定配置入口路径。
    cfg.configPath = CSKF_CONFIG_DEFAULT; cfg.configExplicit = false;
    if (cli.configExplicit) { cfg.configPath = cli.configPath; cfg.configExplicit = true; }
    else if (!envConfig.empty()) { cfg.configPath = envConfig; cfg.configExplicit = true; }
// 统一校验路径长度与 UTF-8 合法性并禁止 .. 目录穿越，失败按 E_ARG(1) 拒绝。
    if (cfg.configPath.empty() || cfg.configPath.size() > kMaxPathChars ||
        cfg.configPath.find("..") != std::string::npos || !IsValidUtf8(cfg.configPath)) {
        err = "E_ARG: invalid config path"; return 1;
    }
// 以二进制模式打开，避免文本模式换行转换破坏 UTF-8 与字节数校验。
    std::ifstream f(cfg.configPath.c_str(), std::ios::binary);
    if (!f) {
// 打开失败按显式/默认区分：显式不可读为 E_ARG(1)，默认被拒为 E_PERM(4)，默认不存在则跳过文件层。
        const DWORD gle = GetLastError();
// 先保留 GetLastError，避免后续拼接错误文本时覆盖原始 Win32 错误码。
        if (cfg.configExplicit) { err = "E_ARG: config not readable (Win32 " + std::to_string(gle) + ")"; return 1; }
        if (gle == ERROR_ACCESS_DENIED) { err = "E_PERM: default config read denied"; return 4; }
        return 0;  // 默认文件不存在，跳过文件层
    }
// 一次读入全部字节；f.bad() 表示读取过程出错，按 E_ARG(1) 拒绝。
    std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (f.bad()) { err = "E_ARG: config read error"; return 1; }
// D02 上限 1 MiB，超限按 E_JSON(3) 拒绝，防止超大文件消耗内存。
    if (text.size() > kMaxConfigBytes) { err = "E_JSON: config exceeds 1 MiB"; return 3; }
// 解析失败时直接透传 JsonResult 的 rc 与错误文本。
    const JsonResult jr = ParseConfigJson(text);
    if (jr.rc != 0) { err = jr.err; return jr.rc; }
// 保存 JSON 层 log_level 与存在标记供 LoadConfig 按优先级合并。
    hasJsonLogLevel = jr.hasLogLevel; jsonLogLevel = jr.logLevelValue;
// 未知字段数量以 "unknown=N" 暂存 err，由 LoadConfig 转为 config.unknown WARN 后清空。
    if (jr.unknownCount > 0) err = "unknown=" + std::to_string(jr.unknownCount);
    return 0;
}
```
条件：见卡头前提；本段另需 `--config` 或 `CSKF_CONFIG` 显式指定的路径存在且可读，路径不含 `..`、长度 ≤260 字符且为合法 UTF-8。
检测/噪声：读取配置文件属于本机只读操作，不产生目标侧改动或进程事件；配置摘要只记日志级别与未知字段数量，不打印配置内容与密钥。

### 6. 十进制整数解析与命令行参数解析

本段实现 `ParseDecimalU64` 与 `ParseArgs`，解析 `--help`、`--selftest`、`--config`、`--log-level`、`--sleep-ms`、`--size`。带值参数先做溢出与范围校验（`--sleep-ms` 1–600000、`--size` 4096–1048576 且 4096 对齐），`--help` 直接打印用法退出 0；未知参数、缺值或越界返回 1（`E_ARG`），不调用任何 Fiber 或内存 API。

```cpp
// Foliage与Fiber.cpp 第 6/12 段：十进制整数解析与命令行参数解析
// ---------- 命令行参数解析（仅本卡选项） ----------
// ---------- 参数解析（只解释本卡用到的选项） ----------
// ParseDecimalU64：把纯十进制字符串解析为 uint64_t。输入 s、输出 out，
// 成功返回 true；空串、含非数字字符或累加溢出 UINT64_MAX 时返回 false，调用方按 E_ARG(1) 拒绝。
bool ParseDecimalU64(const std::string& s, uint64_t& out) {
// 空串不是合法数字。
    if (s.empty()) return false;
// 逐字符累加，每次先检查乘 10 加当前位是否溢出，避免无符号回绕。
    uint64_t v = 0;
    for (char ch : s) {
// 只接受 '0'..'9'，拒绝正负号与空白。
        if (ch < '0' || ch > '9') return false;
        const uint64_t d = static_cast<uint64_t>(ch - '0');
// 溢出检查等价于 v*10+d > UINT64_MAX，拒绝超过 64 位上限的输入。
        if (v > (UINT64_MAX - d) / 10u) return false;
        v = v * 10u + d;
    }
// 全部字符合法后写回 out 并返回成功。
    out = v; return true;
}

// ParseArgs：解析命令行并写入 Config 的命令行层字段。输入 argc/argv、待修改 cfg 与错误文本 err，
// 返回 0 成功、1=E_ARG（未知参数、缺值、非整数或越界）；--help 打印用法并 std::exit(0)，
// 不解析配置也不调用任何 Fiber 或内存 API。
int ParseArgs(int argc, char** argv, Config& cfg, std::string& err) {
// 每轮调用先把 configExplicit 复位为 false，避免残留上一次调用的标记。
    cfg.configExplicit = false;
// 从第一个参数开始顺序扫描，消费带值选项时前移下标。
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
// --help 打印用法后显式退出 0（E_OK），满足只读帮助约定。
        if (a == "--help") {
            std::fputs(
                "Usage: Foliage与Fiber [--selftest] [--config <path>] [--log-level LEVEL] "
                "[--sleep-ms N] [--size N] [--help]\n"
                "  LEVEL = DEBUG|INFO|WARN|ERROR; N(sleep-ms)=1..600000; N(size)=4096..1048576 (x4096)\n",
                stdout);
            std::exit(0);  // --help 显式退出 0（E_OK），不解析配置
// --selftest 只置位，实际只读分支在 run() 中分派。
        } else if (a == "--selftest") {
            cfg.selftest = true;
// 带值选项统一检查是否缺少下一个参数。
        } else if (a == "--config" || a == "--log-level" || a == "--sleep-ms" || a == "--size") {
// 缺值时写 E_ARG 并返回 1，不继续解析后续参数。
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return 1; }
            std::string v = argv[++i];
// --config 记录显式路径并标记来源，供 LoadJsonLayer 强制校验可读性。
            if (a == "--config") { cfg.configPath = v; cfg.configExplicit = true; }
// --log-level 暂存命令行值，枚举合法性在 LoadConfig 合并后统一校验。
            else if (a == "--log-level") { cfg.cliLogLevel = v; cfg.hasCliLogLevel = true; }
            else {
// --sleep-ms 与 --size 先做纯十进制与溢出校验。
                uint64_t n = 0;
                if (!ParseDecimalU64(v, n)) { err = "E_ARG: invalid integer for " + a; return 1; }
// --sleep-ms 限制 1..600000 毫秒，与计时线程 WaitForSingleObject 的超时语义一致。
                if (a == "--sleep-ms") {
                    if (n < 1u || n > 600000u) { err = "E_ARG: --sleep-ms out of range"; return 1; }
                    cfg.sleepMs = static_cast<DWORD>(n);
// --size 限制 4096..1048576 且为 4096 倍数，保证 VirtualProtect 按页粒度生效。
                } else {
// 越界或非 4096 对齐时写 E_ARG 并返回 1，不进入后续内存分配。
                    if (n < kMinTargetSize || n > kMaxTargetSize || (n % 4096u) != 0u) {
                        err = "E_ARG: --size out of range or not 4096-aligned"; return 1;
                    }
                    cfg.targetSize = static_cast<SIZE_T>(n);
                }
            }
// 其他参数按未知参数拒绝；用 OneLine 截断防止超长命令行污染日志。
        } else {
            err = "E_ARG: unknown argument " + OneLine(a, 64);
            return 1;
        }
    }
    return 0;
}
```
条件：见卡头前提；本段另需 `--help` 时 `stdout` 可写，其余选项按卡内范围约束传入。
检测/噪声：仅产生本程序自产日志或帮助输出；`--help` 与 `--selftest` 的只读语义由后续 run 分支保证，本段不产生内存或 Fiber 事件。

### 7. 四层配置合并与日志级别校验

`LoadConfig` 串联 `ParseArgs`、`LoadJsonLayer` 与 `LevelFromName`，按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏合并 `<LOG_LEVEL>`，并把 JSON 未知字段计数转为 `config.unknown` 告警输出参数。返回 0 表示配置有效并写入 `cfg.logLevel`/`logLevelName`；1=`E_ARG`（非法级别或参数）、3=`E_JSON`/`E_VERIFY`、4=`E_PERM`，均由 `run` 记 `fatal` 日志退出。

```cpp
// Foliage与Fiber.cpp 第 7/12 段：四层配置合并与日志级别校验
// ---------- 四层配置合并与日志级别校验 ----------
// 完整四层合并与校验；返回 0 / 1 / 3 / 4。
// LoadConfig：执行「命令行 > CSKF_* 环境变量 > JSON > 编译期默认宏」四层合并并校验日志级别。
// 输入 argc/argv、输出 cfg、err、unknownWarn 与 unknownDetail；返回 0 成功、1=E_ARG、
// 3=E_JSON/E_VERIFY、4=E_PERM，由 run() 记 fatal 日志并原样作为退出码。
int LoadConfig(int argc, char** argv, Config& cfg, std::string& err,
// 入口参数与输出参数分离，便于失败时只写 err 而不污染 cfg。
               bool& unknownWarn, std::string& unknownDetail) {
// 先解析命令行；失败直接透传 rc 与 err。
    int rc = ParseArgs(argc, argv, cfg, err);
    if (rc != 0) return rc;
// 保存命令行层副本，供 LoadJsonLayer 判别 --config 是否显式提供。
    const Config cliCopy = cfg;
// 读取 CSKF_CONFIG 环境变量；空串按未设置处理。
    const char* envConfig = std::getenv("CSKF_CONFIG");
// 预备 JSON 层输出变量，接收解析出的 log_level 与存在标记。
    std::string jsonLogLevel;
    bool hasJsonLogLevel = false;
// 加载 JSON 文件层，输出解析得到的级别值与未知字段提示。
    rc = LoadJsonLayer(cfg, cliCopy, envConfig ? envConfig : "", jsonLogLevel, hasJsonLogLevel, err);
// 3=E_JSON 与 4=E_PERM 需立即中止；1=E_ARG 由下一行统一返回，均不进入 Fiber 链。
    if (rc == 3 || rc == 4) return rc;
// rc==1 同样属于配置层错误，返回后由 run() 记 fatal 退出。
    if (rc != 0) return rc;
// 将 JSON 未知字段计数转为告警标志与文本，并清空 err 以免误当致命错误。
    unknownWarn = (!err.empty()); unknownDetail = err; err.clear();
    // 优先级：命令行 > 环境变量 > JSON 字段 > 编译期默认宏
// 按优先级选择日志级别：命令行 > CSKF_LOG_LEVEL > JSON log_level > 编译期默认宏。
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    const std::string chosen = cfg.hasCliLogLevel ? cfg.cliLogLevel :
        ((envLevel && *envLevel) ? std::string(envLevel) :
         (hasJsonLogLevel ? jsonLogLevel : std::string(CSKF_LOG_LEVEL_DEFAULT)));
// 校验级别名是否在 DEBUG/INFO/WARN/ERROR 内，非法按 E_ARG(1) 拒绝。
    const int lvl = LevelFromName(chosen);
    if (lvl < 0) { err = "E_ARG: invalid log_level enum"; return 1; }
// 写回数值级别与级别名，供 EmitLog 过滤与 --selftest 输出使用。
    cfg.logLevel = lvl; cfg.logLevelName = chosen;
// 合并成功返回 0；后续由 run() 分派 --selftest 或正式执行。
    return 0;
}
```
条件：见卡头前提；本段另需 `CSKF_CONFIG`/`CSKF_LOG_LEVEL` 环境变量按 D02 约定设置或不设置，默认 `./cskf.json` 不存在时跳过文件层。
检测/噪声：无独立系统行为，随主流程（配置合并与命令行解析）触发；读取环境变量与配置文件不创建进程或分配目标内存。

### 8. 目标区/排除区辅助、临时密钥与 Session 状态

本段定义半开区间 `Range` 与重叠检测、可逆异或 `XorTarget`、splitmix64 混合与临时密钥生成、`TimerArgs`/`Session` 共享状态，以及 `VirtualProtect` 错误到退出码的映射 `MapProtectError`。输入为目标区与排除区或 Win32 错误码，输出为校验结果、16 字节密钥或 4/2 映射码；排除区重叠归 `E_VERIFY`，权限类保护错误归 `E_PERM`。

```cpp
// Foliage与Fiber.cpp 第 8/12 段：目标区/排除区辅助、临时密钥与 Session 状态
// ---------- 目标区、排除区、临时密钥与会话状态 ----------
// ---------- 目标区、排除区加解密与 Fiber 状态 ----------
// Range 表示半开区间 [begin, end)，用于目标区与各排除区的重叠检测。
struct Range { uintptr_t begin; uintptr_t end; };  // 半开区间 [begin, end)
// RangeOverlaps：判断两个半开区间是否相交；输入 a、b，返回 true 表示存在重叠，无副作用。
bool RangeOverlaps(Range a, Range b) { return a.begin < b.end && b.begin < a.end; }

// ValidateExclusions：校验目标区与所有排除区均不重叠。输入 target、excludes 与输出 reason，
// 返回 true 表示安全；任一重叠时写入 "E_VERIFY: target overlaps exclusion #i" 并返回 false，
// 调用方按 E_VERIFY(3) 拒绝，避免加密正在执行的栈或例程导致切换返回时崩溃。
bool ValidateExclusions(Range target, const std::vector<Range>& excludes, std::string& reason) {
// 逐项比对排除区；序号 i 用于在错误文本中定位具体冲突项。
    for (size_t i = 0; i < excludes.size(); ++i) {
// 只有半开区间相交才算重叠，相邻端点 [a,b) 与 [b,c) 视为不重叠。
        if (RangeOverlaps(target, excludes[i])) {
// 任一排除区与目标区重叠即写 E_VERIFY 原因并返回 false。
            reason = "E_VERIFY: target overlaps exclusion #" + std::to_string(i);
            return false;
        }
    }
    return true;
}

// XorTarget：对目标区做可逆异或变换（仅用于靶场内存差异验证，不是加密算法）。
// 输入基址 base、长度 len 与 16 字节密钥 key；密钥流同时依赖字节偏移与 4 KiB 页号，
// 同一密钥对同一位置调用两次即恢复原值；无返回值与失败分支，调用方须保证页可写。
// 仅作靶场内存差异验证的可逆异或，不是加密算法；密钥不入日志、不写盘、不硬编码。
// 密钥流同时依赖字节偏移，保证同一密钥对同一位置加密两次即恢复原值。
void XorTarget(BYTE* base, SIZE_T len, const BYTE key[16]) {
// 逐字节异或：低 4 位索引 key，页号参与扰动，使各页密文图样不同且变换可自逆。
    for (SIZE_T off = 0; off < len; ++off) {
        base[off] ^= static_cast<BYTE>(key[off & 15u] ^ static_cast<BYTE>((off >> 12) & 0xFFu));
    }
}

// Mix64：splitmix64 最终混合函数。输入 64 位种子 x，返回雪崩混合后的 64 位值，
// 用于把系统熵源扩散为一次性密钥字节；纯内存计算，无失败分支。
uint64_t Mix64(uint64_t x) {
// 加黄金比例常数后经两轮 xor-shift 与乘法扩散，打散相邻输入的相关性。
    x += 0x9E3779B97F4A7C15ull;
// 两组 64 位乘法常数来自 splitmix64，用于混淆高位与低位比特。
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

// GenerateEphemeralKey：生成 16 字节运行时临时异或密钥。输出 key[16]；
// 熵源为 GetTickCount64、当前进程 ID 与线程 ID 的混合，经两轮 Mix64 展开为 16 字节。
// 该密钥仅供靶场验证，不写盘、不打印、不入库，也不接受外部注入。
void GenerateEphemeralKey(BYTE key[16]) {
// 混合时钟与进程/线程标识形成种子；不追求密码学强度，只保证各次运行的图样不同。
    uint64_t seed = GetTickCount64() ^
        (static_cast<uint64_t>(GetCurrentProcessId()) << 32) ^
        static_cast<uint64_t>(GetCurrentThreadId());
// 两轮 Mix64 各产出 8 字节，覆盖全部 16 字节密钥缓冲。
    for (int i = 0; i < 2; ++i) {
        seed = Mix64(seed);
// 逐字节提取 64 位值的低 8 位，按小端序填入 key。
        for (int b = 0; b < 8; ++b) key[i * 8 + b] = static_cast<BYTE>((seed >> (8 * b)) & 0xFFu);
    }
}

// TimerArgs 保存计时线程所需的事件句柄与等待毫秒数的局部副本，避免清理阶段读取已释放的 Session。
struct TimerArgs {
    HANDLE hStop;
    HANDLE hResume;
    DWORD sleepMs;
};

// Session 承载主纤程与延迟纤程间的全部共享状态：配置指针、目标区、明文副本、密钥、排除区、
struct Session {
// Fiber 与事件/线程句柄，以及错误码与原因；生命周期由 run() 中的 RollbackGuard 管理。
    const Config* cfg = nullptr;
    DWORD sleepMs = kDefaultSleepMs; SIZE_T targetSize = kDefaultTargetSize;
    BYTE* targetBase = nullptr; DWORD baselineProtect = 0;
// plainCopy 仅用于结束后校验明文一致性，不写日志；状态标志驱动异常路径的幂等回滚。
    std::vector<BYTE> plainCopy;   // 明文副本，仅用于结束后校验，不写日志
    BYTE key[16] = {};
    Range mainStackGuard{0, 0};
    LPVOID primaryFiber = nullptr; LPVOID delayFiber = nullptr;
    HANDLE hResume = nullptr; HANDLE hStop = nullptr; HANDLE hTimerThread = nullptr;
    TimerArgs timerArgs{};
    bool converted = false; bool protectChanged = false; bool encrypted = false; bool timerStarted = false;
    int rc = 0; std::string err;
};

// MapProtectError：把 VirtualProtect 的 Win32 错误码映射到 D02 退出码与短码。
// 输入 gle、输出 err；ERROR_ACCESS_DENIED/ERROR_NOACCESS 返回 4（E_PERM），其余返回 2（E_INTERNAL）。
// 把 VirtualProtect 的 Win32 错误码映射到 D02 退出码与短码。
int MapProtectError(DWORD gle, std::string& err) {
// 权限类错误对应 CFG/CIG/ACG 或 EDR 保护页面的预期失败面。
    if (gle == ERROR_ACCESS_DENIED || gle == ERROR_NOACCESS) {
        err = "E_PERM: VirtualProtect denied (Win32 " + std::to_string(gle) + ")";
        return 4;
    }
// 其余错误归内部失败，保留原始 Win32 码便于排查。
    err = "E_INTERNAL: VirtualProtect failed (Win32 " + std::to_string(gle) + ")";
    return 2;
}
```
条件：见卡头前提；本段另需目标区已按 4096 页粒度对齐且页可写，`Session` 生命周期覆盖后续延迟纤程执行期间。
检测/噪声：无独立行为，随主流程（Execute、DelayFiberProc 与 RollbackGuard）触发；纯内存计算与错误码映射不产生系统遥测。

### 9. 延迟纤程入口：保护翻转、加密、非告警等待与恢复

`DelayFiberProc` 是 `CreateFiber` 的延迟纤程入口，依次做延迟纤程栈排除校验、`VirtualProtect` 翻转到 `PAGE_READWRITE` 并核对基线、异或加密、`WaitForSingleObject(hResume, INFINITE)` 非告警等待、原地解密、恢复基线保护与明文一致性校验。错误经 `Session.rc`/`err` 传回主纤程，所有出口都必须 `SwitchToFiber(primaryFiber)`，绝不能 `return`；栈排除失败或基线不符归 3（`E_VERIFY`），保护失败归 4/2，等待失败归 2。

```cpp
// Foliage与Fiber.cpp 第 9/12 段：延迟纤程入口：保护翻转、加密、非告警等待与恢复
// DelayFiberProc：延迟纤程入口，原型必须为 VOID WINAPI(LPVOID)，承担保护翻转、加密、
// 非告警等待、解密、保护恢复与明文校验。输入 param 指向 Session，错误经 s.rc/s.err 传回主纤程，
// 无返回值。关键约束：纤程入口绝不能 return（会导致所在线程 ExitThread），
// 所有出口都必须 SwitchToFiber(s->primaryFiber) 切回主纤程。
// 延迟纤程入口：原型必须为 VOID WINAPI(LPVOID)。
// 重要：纤程入口不能 return（会导致所在线程 ExitThread），所有出口都必须 SwitchToFiber(primaryFiber)。
VOID WINAPI DelayFiberProc(LPVOID param) {
// 从入参恢复 Session 与配置引用；后续状态更新都写回该共享结构。
    Session* s = static_cast<Session*>(param);
    const Config& cfg = *s->cfg;
// 以 steady_clock 记录周期起点，用于成功后计算等待与加解密总耗时 duration_ms。
    const auto t0 = std::chrono::steady_clock::now();

    // 1) 栈排除区校验：CreateFiber(kFiberStackReserve) 的栈向下增长，用栈上探针 + 保守余量估算。
    //    系统可能对栈保留量向上取整，故额外扣除 kStackGuard；真实隔离由独立 VirtualAlloc 保证。
// 步骤 1：用栈上探针反推延迟纤程栈下界，减去栈保留量与保守余量，上界加 4 KiB 覆盖探针所在页。
    BYTE stackProbe = 0;
    const uintptr_t sp = reinterpret_cast<uintptr_t>(&stackProbe);
// 栈向下增长，用 uintptr_t 做饱和减法避免下界下溢；系统可能对栈保留量向上取整，故额外扣除 kStackGuard。
    const Range fiberStackRange{
        (sp > kFiberStackReserve + kStackGuard) ? (sp - kFiberStackReserve - kStackGuard) : 0u, sp + 4096u
    };
// 构造目标区半开区间，随后与延迟纤程栈区间做重叠检测。
    const Range targetRange{
        reinterpret_cast<uintptr_t>(s->targetBase), reinterpret_cast<uintptr_t>(s->targetBase) + s->targetSize
    };
// reason 接收重叠检测报告中冲突的排除区序号。
    std::string reason;
// 排除校验失败时记 E_VERIFY(3) 并切回主纤程，绝不对未校验区域加密。
    if (!ValidateExclusions(targetRange, {fiberStackRange}, reason)) {
        s->rc = 3; s->err = reason;
        EmitLog(cfg, LVL_ERROR, "fiber.stack_checked", s->rc, "fiber stack exclusion failed", s->err);
// SwitchToFiber 不返回；其后的 return 仅为满足编译器控制流分析，不可达。
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
// 校验通过后记 DEBUG 级成功事件，bytes 为目标区长度。
    EmitLog(cfg, LVL_DEBUG, "fiber.stack_checked", 0, "fiber stack exclusion verified", "", static_cast<long long>(s->targetSize));

    // 2) 保护翻转：把基线可执行页改为 PAGE_READWRITE，确保后续加密写不触发执行页写入冲突。
    //    VirtualProtect 按页生效，targetSize 已在参数校验中按 4096 对齐。
// 步骤 2：把基线可执行页翻转为 PAGE_READWRITE；targetSize 已按 4096 对齐，VirtualProtect 按页生效。
    DWORD oldProtect = 0;
// 翻转失败时映射 Win32 错误码为 4/2，记 fiber.protect 并切回主纤程。
    if (!VirtualProtect(s->targetBase, s->targetSize, PAGE_READWRITE, &oldProtect)) {
        s->rc = MapProtectError(GetLastError(), s->err);
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "protect flip to RW failed", s->err);
// 所有失败出口统一切回主纤程，内存与保护回滚由主纤程的 RollbackGuard 负责。
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
// 核对 VirtualProtect 返回的旧保护与 VirtualQuery 基线一致；不符说明内存状态被外部改动，判 E_VERIFY(3)。
    if (oldProtect != s->baselineProtect) {
        s->rc = 3;
        s->err = "E_VERIFY: VirtualProtect oldProtect differs from VirtualQuery baseline";
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "baseline mismatch", s->err);
// 基线不符时不继续加密，切回主纤程。
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
// 置位保护变更标志，供异常路径判断是否需要恢复基线保护。
    s->protectChanged = true;
// 记 DEBUG 翻转成功事件；此时页面为 RW、不可执行。
    EmitLog(cfg, LVL_DEBUG, "fiber.protect", 0, "protection flipped to PAGE_READWRITE", "", static_cast<long long>(s->targetSize));

// 步骤 3：页外代码（延迟纤程例程自身）不在加密范围内，避免在执行页上继续运行。
    // 3) 加密目标区（此时页为 RW、不可执行，页外代码为延迟纤程例程自身，不在加密范围内）。
// 用临时密钥加密目标区，使休眠窗口内的内存扫描看到高熵密文而非明文图样。
    XorTarget(s->targetBase, s->targetSize, s->key);
// 标记仍为密文，供 RollbackGuard 在异常时先解密再释放。
    s->encrypted = true;
// 记 INFO 级加密完成事件，bytes 为目标区字节数。
    EmitLog(cfg, LVL_INFO, "fiber.encrypted", 0, "target region flipped to RW and encrypted",
            "", static_cast<long long>(s->targetSize));

// 步骤 4：非告警等待语义——WaitForSingleObject 等价于 bAlertable=FALSE，线程不进入 alertable 状态，
// QueueUserAPC 与 SetWaitableTimer 完成例程等用户态 APC 在此窗口内不会派发；
// 唯一唤醒源是独立计时线程到期后的 SetEvent(hResume)。
    // 4) 非告警等待：WaitForSingleObject 的 bAlertable 等价为 FALSE，线程不进入 alertable 状态，
    //    QueueUserAPC / SetWaitableTimer 完成例程这类用户态 APC 在此窗口内不会派发。
    //    唤醒只来自独立计时线程到期后的 SetEvent(hResume)。
// 先记录 fiber.waiting，便于对照休眠窗口内外的页保护快照与内存扫描差异。
    EmitLog(cfg, LVL_INFO, "fiber.waiting", 0, "non-alertable wait started; independent timer thread will signal resume");
// INFINITE 等待 hResume；若计时线程未置位则不会自行醒来。
    const DWORD waitResult = WaitForSingleObject(s->hResume, INFINITE);
// WAIT_OBJECT_0 为正常唤醒，记 fiber.resumed。
    if (waitResult == WAIT_OBJECT_0) EmitLog(cfg, LVL_INFO, "fiber.resumed", 0, "resume event signaled by timer thread");
// 其他返回结果为等待失败，记 E_INTERNAL(2)，但不在此直接退出。
    else {
        s->rc = 2;
        s->err = "E_INTERNAL: WaitForSingleObject failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.resumed", s->rc, "non-alertable wait failed", s->err);
// 异常路径仍继续解密、恢复保护与切回，保证任何分支都能还原内存状态。
        // 不直接退出：继续 decrypt/restore/切回，保证异常路径也能恢复内存与保护。
    }

// 步骤 5：仍在 RW 保护下原地解密（自逆异或），随后清除密文标志。
    // 5) 仍在 RW 保护下解密，再恢复 VirtualQuery 记录的基线保护（避免明文 + RX 之外的额外窗口）。
    XorTarget(s->targetBase, s->targetSize, s->key);
// 先清密文标志再恢复保护，避免恢复成功后被误判为仍需解密。
    s->encrypted = false;
// restored 接收恢复前的旧保护值，仅作为 API 输出参数，不参与判定。
    DWORD restored = 0;
// 恢复 VirtualQuery 记录的基线保护；失败按 4/2 映射并切回主纤程，由 RAII 继续尝试。
    if (!VirtualProtect(s->targetBase, s->targetSize, s->baselineProtect, &restored)) {
        s->rc = MapProtectError(GetLastError(), s->err);
        EmitLog(cfg, LVL_ERROR, "fiber.protect", s->rc, "protect restore failed", s->err);
// 恢复失败时同样不可从纤程入口返回，必须切回主纤程。
        SwitchToFiber(s->primaryFiber); return;  // 不可达
    }
// 保护已恢复，清除变更标志。
    s->protectChanged = false;

// 步骤 6：明文一致性校验，确认加解密对称且没有越界改写排除区。
    // 6) 明文一致性校验：确认加解密对称且没有越界改写排除区。
// 比对长度与逐字节内容；不符记 E_VERIFY(3) 的 fiber.decrypted 错误事件。
    if (s->plainCopy.size() != s->targetSize || std::memcmp(s->targetBase, s->plainCopy.data(), s->targetSize) != 0) {
        s->rc = 3; s->err = "E_VERIFY: plaintext mismatch after decrypt";
        EmitLog(cfg, LVL_ERROR, "fiber.decrypted", s->rc, "plaintext verification failed", s->err);
// 校验通过时用 steady_clock 计算自周期起点起的毫秒耗时，记 fiber.decrypted 成功事件。
    } else {
// steady_clock 不受系统时钟调整影响，适合测量等待时长。
        const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - t0).count();
        EmitLog(cfg, LVL_INFO, "fiber.decrypted", s->rc,
// bytes 记录目标区长度，duration_ms 记录等待与加解密总耗时。
                "decrypted, protection restored and pattern verified", "", static_cast<long long>(s->targetSize), ms);
    }
// 步骤 7：切回主纤程是 Fiber 链正确性的关键，不能省略，也不能从本函数 return。
    // 7) 切回主纤程：这一步是 Fiber 链正确性的关键，不能省略，也不能从本函数返回。
    SwitchToFiber(s->primaryFiber);
// 不可达的 return，仅用于消除编译器的控制流警告。
    return;  // 不可达
}
```
条件：见卡头前提；本段另需独立计时线程在等待期内置位 `hResume`，且目标区与延迟纤程栈、代码页、密钥和 `Session` 均不重叠。
检测/噪声：`VirtualProtect`/`NtProtectVirtualMemory` 翻转可被 ETW-TI 或高频页快照观察，等待线程为 `WaitReason=UserRequest` 的非告警等待、不派发用户态 APC；这些均为同进程操作，不产生 Sysmon 10（`ProcessAccess`）或 8（`CreateRemoteThread`）。

### 10. 独立计时线程、代码页排除与 RAII 回滚守卫

`TimerThreadProc` 在 `WaitForSingleObject(hStop, sleepMs)` 超时后置位 `hResume` 唤醒非告警等待，`FnRange` 把关键例程代码页计入排除区，`RollbackGuard::RestoreAndCleanup` 按「解密与恢复保护 → 清密钥 → 停计时线程 → 仅删自建纤程 → 关闭句柄并释放目标区」顺序幂等回滚。计时线程只持有 `TimerArgs` 局部副本；若当前运行纤程正是延迟纤程则跳过 `DeleteFiber` 并记 WARN。

```cpp
// Foliage与Fiber.cpp 第 10/12 段：独立计时线程、代码页排除与 RAII 回滚守卫
// ---------- 独立计时线程、代码页排除与 RAII 回滚守卫 ----------
// 独立计时线程：只使用入参副本，不读 Session；到期后 SetEvent 唤醒非告警等待。
// TimerThreadProc：独立计时线程入口，只使用 TimerArgs 局部副本，不读 Session。
// 输入 param 指向 TimerArgs，在 hStop 上等待最多 sleepMs 毫秒；仅当等待超时（未被提前中止）
// 才调用 SetEvent(hResume) 放行延迟纤程的非告警等待；返回 0，无错误处理分支。
DWORD WINAPI TimerThreadProc(LPVOID param) {
// 转换为 TimerArgs 指针；其生命周期由 RollbackGuard 在等待线程退出后才释放。
    TimerArgs* a = static_cast<TimerArgs*>(param);
// 若 hStop 在 sleepMs 内置位说明主流程提前中止，不置位 hResume 并直接退出。
    if (WaitForSingleObject(a->hStop, a->sleepMs) == WAIT_TIMEOUT) SetEvent(a->hResume);
// SetEvent 失败时等待纤程无法自行唤醒，由主纤程收束时置 hStop 并报错。
    return 0;  // 若 SetEvent 失败，等待纤程无法自行唤醒，由主纤程收束时置 hStop 并报错
}

// 把函数地址附近的一小段代码页计入排除区（目标区来自独立 VirtualAlloc，实际不重叠）。
// FnRange：把函数地址附近 64 字节代码页计入排除区。输入函数指针 fn，
// 返回 Range{p, p+64u}；目标区来自独立 VirtualAlloc，通常与代码页天然不重叠，
// 此处仍显式登记以防参数误配时覆盖正在执行的例程。
template <typename Fn>
Range FnRange(Fn fn) { const uintptr_t p = reinterpret_cast<uintptr_t>(fn); return Range{p, p + 64u}; }

// RollbackGuard：RAII 回滚守卫，持有 Session 引用与 armed 标志。
// 构造时 armed=true，析构时若仍 armed 则调用 RestoreAndCleanup()；
// 成功路径也会显式调用一次（幂等），异常路径由析构兜底，确保密文、保护与句柄不残留。
// RAII 回滚：异常路径恢复原内存与页保护、清密钥、删除自建纤程、停计时线程、释放资源。
// 主纤程由线程退出自然释放，绝不对当前运行纤程调用 DeleteFiber（会触发 ExitThread）。
// 主纤程由线程退出自然释放，绝不对当前运行纤程调用 DeleteFiber（会触发 ExitThread）。
struct RollbackGuard {
    Session& s;
    bool armed = true;
    explicit RollbackGuard(Session& session) : s(session) {}
// armed 保证 RestoreAndCleanup 幂等，避免成功路径显式调用后析构重复执行。
    ~RollbackGuard() { if (armed) RestoreAndCleanup(); }

// RestoreAndCleanup：按「恢复内存与保护 → 清零密钥 → 停计时线程 → 仅删自建纤程 → 关闭句柄并释放目标区」
// 顺序执行清理，无入参、无返回值；清理失败记 rollback.applied WARN，最终记 cleanup.done DEBUG。
    void RestoreAndCleanup() {
        armed = false;
// 缓存 cfg 指针：Session 释放后仍可用它输出 cleanup.done 日志。
        const Config* cfg = s.cfg;
        // 1) 恢复内存内容：若仍为密文先翻到 RW 再解密，随后按基线恢复保护。
// 步骤 1：仅当目标区存在且仍为密文或保护已变更时才需要恢复。
        DWORD tmp = 0;
// 若仍为密文，当前页可能是 RX，需先翻到 RW 才能安全写回明文。
        if (s.targetBase != nullptr && (s.encrypted || s.protectChanged)) {
// canWrite 记录是否已具备写权限；未加密但保护已变更时无需翻转即可恢复基线。
            const bool canWrite = !s.encrypted || VirtualProtect(s.targetBase, s.targetSize, PAGE_READWRITE, &tmp) != FALSE;
            if (canWrite) {
// 仅在仍为密文时做一次自逆异或解密并清标志，避免重复解密。
                if (s.encrypted) { XorTarget(s.targetBase, s.targetSize, s.key); s.encrypted = false; }
// 恢复 VirtualQuery 记录的基线保护；成功则清除 protectChanged。
                if (VirtualProtect(s.targetBase, s.targetSize, s.baselineProtect, &tmp)) s.protectChanged = false;
            }
// 内存或保护恢复失败时记 WARN 与 E_PERM 短码，保留失败原因。
            if (s.encrypted || s.protectChanged) {
// 恢复失败也不在析构中抛异常，避免进程异常终止，继续后续句柄与纤程清理。
                if (cfg) EmitLog(*cfg, LVL_WARN, "rollback.applied", 4,
                                 "cannot restore target memory or protection", "E_PERM: VirtualProtect failed");
            }
        }
// 步骤 2：SecureZeroMemory 清零 16 字节密钥，避免编译器优化掉清零操作。
        // 2) 清零运行时密钥，避免在进程内存中留存明文密钥字节。
        SecureZeroMemory(s.key, sizeof(s.key));
// 步骤 3：先置停止事件，再最多等 5 秒回收计时线程；超时不强制 TerminateThread。
        // 3) 停止计时线程：先置停止事件，再等待其退出（超时不强制 TerminateThread）。
        if (s.hStop != nullptr) SetEvent(s.hStop);
// 无论等待结果如何都关闭线程句柄并置空，防止重复关闭。
        if (s.hTimerThread != nullptr) { WaitForSingleObject(s.hTimerThread, 5000); CloseHandle(s.hTimerThread); s.hTimerThread = nullptr; }
        // 4) 仅删除 CreateFiber 建立的自建纤程；主纤程随线程退出释放。
// 步骤 4：只对 CreateFiber 建立的自建纤程调用 DeleteFiber。
        if (s.delayFiber != nullptr) {
// GetCurrentFiber 核对当前不是延迟纤程；否则 DeleteFiber 会使当前线程 ExitThread。
            if (GetCurrentFiber() != s.delayFiber) { DeleteFiber(s.delayFiber); s.delayFiber = nullptr; }
// 若当前正在延迟纤程中运行，跳过删除并记 WARN，避免自杀式清理。
            else if (cfg) EmitLog(*cfg, LVL_WARN, "rollback.applied", 2,
                                  "skip DeleteFiber on running fiber", "E_INTERNAL: current fiber is delay fiber");
        }
// 步骤 5：关闭事件句柄并释放 VirtualAlloc 目标区，各项均置空以保证幂等。
        // 5) 关闭事件句柄并释放目标区。
        if (s.hResume != nullptr) { CloseHandle(s.hResume); s.hResume = nullptr; }
        if (s.hStop != nullptr) { CloseHandle(s.hStop); s.hStop = nullptr; }
// MEM_RELEASE 要求 dwSize 为 0，释放整块保留区域。
        if (s.targetBase != nullptr) { VirtualFree(s.targetBase, 0, MEM_RELEASE); s.targetBase = nullptr; }
// 记 DEBUG 级 cleanup.done，标志回滚与资源清理结束。
        if (cfg) EmitLog(*cfg, LVL_DEBUG, "cleanup.done", 0, "rollback and resource cleanup finished");
    }
};
```
条件：见卡头前提；本段另需 `hStop`/`hResume` 已创建且 `Session` 在清理完成前有效；保护恢复失败时记 `rollback.applied` WARN（rc=4），不强制 `TerminateThread`。
检测/噪声：计时线程是运行中唯一额外线程，可由内核线程创建/退出事件与其退出时间配对；`DeleteFiber` 等 Fiber API 调用痕迹可由用户态 API 钩子或调用栈采集观察，回滚日志属本机自产留痕。

### 11. 主流程 Execute：分配、基线、Fiber 链与计时线程收束

`Execute` 串联完整调用链：`VirtualAlloc` → 填测试图样与明文副本 → 排除区与主栈/代码页/密钥/Session 校验 → `VirtualQuery` 基线 → `ConvertThreadToFiber` → `CreateFiber` → `CreateEventW` ×2 → `CreateThread` → `SwitchToFiber` → 切回后 `SetEvent(hStop)` 并等待计时线程退出。返回 0 表示周期完成，2=`E_INTERNAL`（Win32 失败或计时线程未收束）、3=`E_VERIFY`（排除区/基线/`ERROR_ALREADY_FIBER`）、4=`E_PERM`（`VirtualAlloc` 权限类失败），全部失败交由 `RollbackGuard` 清理。

```cpp
// Foliage与Fiber.cpp 第 11/12 段：主流程 Execute：分配、基线、Fiber 链与计时线程收束
// Execute：Fiber 睡眠混淆主流程。输入/输出 Session& s（含 cfg、sleepMs、targetSize 与状态标志），
// 依次完成目标区分配、图样填充、排除区校验、VirtualQuery 基线、主纤程转换、延迟纤程与事件/线程创建、
// SwitchToFiber 执行周期、切回后停止并等待计时线程。返回 0 成功；2=E_INTERNAL（Win32 失败或计时线程未收束）、
// 3=E_VERIFY（排除区/基线/ERROR_ALREADY_FIBER）、4=E_PERM（VirtualAlloc 权限类失败）；
// 所有失败经 s.rc/s.err 与事件日志带回 run()，由 RollbackGuard 清理。
// 主流程：分配 → 排除区校验 → 基线 → Fiber 链 → 切回 → 停止计时线程 → 交由 RAII 清理。
int Execute(Session& s) {
// 缓存配置引用用于日志过滤与事件输出。
    const Config& cfg = *s.cfg;

// 步骤 1：VirtualAlloc 分配 MEM_COMMIT|MEM_RESERVE 私有区；初始 PAGE_EXECUTE_READWRITE 仅用于观察页翻转，绝不执行。
    // 1) 分配可执行测试区：私有内存，仅用于观察页保护翻转与扫描差异，绝不执行。
    s.targetBase = static_cast<BYTE*>(VirtualAlloc(
// 一次提交保证 VirtualQuery 看到连续 MEM_PRIVATE 区间，便于页保护快照对照。
        nullptr, s.targetSize, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
// 分配失败按 ERROR_ACCESS_DENIED/ERROR_NOACCESS 归 E_PERM(4)，其余归 E_INTERNAL(2)。
    if (s.targetBase == nullptr) {
// 先保存 GetLastError，避免后续 EmitLog 调用覆盖错误码。
        const DWORD gle = GetLastError();
        s.rc = (gle == ERROR_ACCESS_DENIED || gle == ERROR_NOACCESS) ? 4 : 2;
// 拼接 E_PERM/E_INTERNAL 短码与原始 Win32 码，写 fatal 后返回。
        s.err = (s.rc == 4 ? "E_PERM" : "E_INTERNAL") + std::string(": VirtualAlloc failed (Win32 ") +
// 错误文本只含短码与 Win32 码，不记录测试图样或密钥内容。
                std::to_string(gle) + ")";
        EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "VirtualAlloc failed", s.err);
        return s.rc;
    }
// 记 DEBUG 级 target.allocated，bytes 为目标区长度。
    EmitLog(cfg, LVL_DEBUG, "target.allocated", 0, "target region allocated",
            "", static_cast<long long>(s.targetSize));

// 步骤 2：填入确定性测试图样 (i*31+0x5A)&0xFF，用于事后验证加解密对称与页内容恢复。
    // 2) 填入确定性测试图样并保存明文副本，用于事后校验加解密对称与页内容恢复。
    for (SIZE_T i = 0; i < s.targetSize; ++i) {
        s.targetBase[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFFu);
    }
// 保存明文副本供延迟纤程解密后比对；生成一次性 16 字节异或密钥。
    s.plainCopy.assign(s.targetBase, s.targetBase + s.targetSize);
// 密钥与明文副本只存在于进程内存中，不写盘、不打印。
    GenerateEphemeralKey(s.key);

// 步骤 3：构造排除区列表，避免加密覆盖主纤程栈、例程代码页、密钥与 Session 自身。
    // 3) 排除区校验：目标区不得覆盖主纤程栈、函数代码页、密钥与 Session 结构。
    //    延迟纤程栈在 DelayFiberProc 内以其栈上探针再次校验。
// 以主线程栈上探针地址加 kStackGuard 保守估算主纤程栈排除带，并做下溢保护。
    BYTE mainProbe = 0;
    const uintptr_t mp = reinterpret_cast<uintptr_t>(&mainProbe);
// 将三个关键例程的代码页、密钥缓冲与 Session 结构一并登记为排除区。
    const std::vector<Range> excludes{
        Range{(mp > kStackGuard) ? (mp - kStackGuard) : 0u, mp + 4096u},  // 主纤程栈保守带
        FnRange(&DelayFiberProc), FnRange(&XorTarget), FnRange(&TimerThreadProc),  // 例程代码页
// 密钥 16 字节与 Session 结构地址区间须排除，防止加密破坏运行时状态。
        Range{reinterpret_cast<uintptr_t>(s.key), reinterpret_cast<uintptr_t>(s.key) + sizeof(s.key)},
        Range{reinterpret_cast<uintptr_t>(&s), reinterpret_cast<uintptr_t>(&s) + sizeof(s)}
    };
// 构造目标区半开区间并调用 ValidateExclusions；延迟纤程栈在 DelayFiberProc 内另行校验。
    const Range target{
        reinterpret_cast<uintptr_t>(s.targetBase),
        reinterpret_cast<uintptr_t>(s.targetBase) + s.targetSize
    };
// 任一重叠即记 E_VERIFY(3) 的 fiber.reject，不进入 Fiber 链。
    if (!ValidateExclusions(target, excludes, s.err)) {
// 目标区校验通过后才能继续查询页基线并转换纤程。
        s.rc = 3;
        EmitLog(cfg, LVL_ERROR, "fiber.reject", s.rc, "target range validation failed", s.err);
        return s.rc;
    }

// 步骤 4：VirtualQuery 核对目标区必须是 MEM_COMMIT / MEM_PRIVATE 且基线为可执行页。
    // 4) VirtualQuery 基线核对：必须是 MEM_COMMIT / MEM_PRIVATE 且为可执行页。
// mbi 零初始化，接收 VirtualQuery 返回的基址、区域大小、状态、类型与保护值。
    MEMORY_BASIC_INFORMATION mbi{};
// 同时核对返回长度、BaseAddress、RegionSize 与保护值；任一不符判 E_VERIFY(3)。
    if (VirtualQuery(s.targetBase, &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.BaseAddress != s.targetBase || mbi.RegionSize < s.targetSize ||
        mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE ||
        (mbi.Protect != PAGE_EXECUTE_READ && mbi.Protect != PAGE_EXECUTE_READWRITE)) {
// 基线查询失败时记 target.baseline 错误并返回 3；此时尚未转换纤程，只需回滚目标区。
        s.rc = 3;
// 基线不符即拒绝后续保护翻转，避免误把非独立私有页作为加密目标。
        s.err = "E_VERIFY: unexpected target memory baseline";
        EmitLog(cfg, LVL_ERROR, "target.baseline", s.rc, "baseline query failed", s.err);
        return s.rc;
    }
// 保存基线保护供延迟纤程翻转后恢复，并记 INFO 级 target.baseline。
    s.baselineProtect = mbi.Protect;
    EmitLog(cfg, LVL_INFO, "target.baseline", 0, "baseline recorded",
            "", static_cast<long long>(s.targetSize));

// 步骤 5：ConvertThreadToFiber(nullptr) 把当前线程转为主纤程；
// ERROR_ALREADY_FIBER 表示已有纤程状态，拒绝接管并判 E_VERIFY(3)。
    // 5) 把当前线程转为主纤程；ERROR_ALREADY_FIBER 表示已有纤程状态，拒绝接管。
    s.primaryFiber = ConvertThreadToFiber(nullptr);
// 转换失败按 ERROR_ALREADY_FIBER 归 3、其余归 2，写 fiber.converted 错误事件后返回。
    if (s.primaryFiber == nullptr) {
// 保留原始 Win32 码便于区分「已有纤程状态」与一般转换失败。
        const DWORD gle = GetLastError();
        s.rc = (gle == ERROR_ALREADY_FIBER) ? 3 : 2;
// 转换成功置位 converted 标志并记 INFO 级 fiber.converted。
        s.err = (s.rc == 3 ? "E_VERIFY: ERROR_ALREADY_FIBER" :
                             "E_INTERNAL: ConvertThreadToFiber failed (Win32 " + std::to_string(gle) + ")");
        EmitLog(cfg, LVL_ERROR, "fiber.converted", s.rc, "thread-to-fiber conversion failed", s.err);
        return s.rc;
    }
// 步骤 6：CreateFiber 建立 64 KiB 栈的延迟纤程；参数 &s 必须活到切回主纤程之后。
    s.converted = true;
    EmitLog(cfg, LVL_INFO, "fiber.converted", 0, "current thread converted to primary fiber");

    // 6) 建立延迟纤程（64 KiB 栈），随后创建同步事件与独立计时线程。
    s.delayFiber = CreateFiber(kFiberStackReserve, DelayFiberProc, &s);
// CreateFiber 失败记 E_INTERNAL(2) 并返回，RollbackGuard 负责清理已分配资源。
    if (s.delayFiber == nullptr) {
// 日志中的 65536 字节与 kFiberStackReserve 一致，仅作栈保留量说明。
        s.rc = 2;
        s.err = "E_INTERNAL: CreateFiber failed (Win32 " + std::to_string(GetLastError()) + ")";
// CreateFiber 失败时记 fiber.created 错误事件并返回 2，已分配资源由守卫清理。
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "delay fiber creation failed", s.err);
        return s.rc;
    }
// 创建两个自动复位、初始无信号的匿名同步事件：hResume 唤醒等待，hStop 提前中止计时线程。
    EmitLog(cfg, LVL_INFO, "fiber.created", 0, "delay fiber created with 65536-byte stack");

// 两个事件任一创建失败即记 E_INTERNAL(2) 并返回，已创建的句柄由守卫关闭。
    s.hResume = CreateEventW(nullptr, FALSE, FALSE, nullptr);
// CreateEventW 参数依次为安全属性、手动复位 FALSE、初始状态 FALSE、名称 nullptr。
    s.hStop = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    if (s.hResume == nullptr || s.hStop == nullptr) {
// 事件创建失败时记 E_INTERNAL 并返回，守卫负责关闭已建句柄与释放目标区。
        s.rc = 2;
        s.err = "E_INTERNAL: CreateEventW failed (Win32 " + std::to_string(GetLastError()) + ")";
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "event creation failed", s.err);
        return s.rc;
    }
// CreateThread 启动独立计时线程；失败记 E_INTERNAL(2) 并由守卫清理事件与目标区。
    s.timerArgs = TimerArgs{s.hStop, s.hResume, s.sleepMs};
    s.hTimerThread = CreateThread(nullptr, 0, TimerThreadProc, &s.timerArgs, 0, nullptr);
// 置位 timerStarted 标志，表明计时线程句柄需由守卫等待并关闭。
    if (s.hTimerThread == nullptr) {
        s.rc = 2; s.err = "E_INTERNAL: CreateThread failed (Win32 " + std::to_string(GetLastError()) + ")";
// CreateThread 失败时记 fiber.created 错误事件并返回 2，不执行 SwitchToFiber。
        EmitLog(cfg, LVL_ERROR, "fiber.created", s.rc, "timer thread creation failed", s.err);
        return s.rc;
    }
// 步骤 7：SwitchToFiber 切入延迟纤程；加密、非告警等待、解密与保护恢复均在该纤程内完成。
    s.timerStarted = true;
    // 7) 切入延迟纤程：加密、非告警等待、解密、保护恢复与切回均在该纤程内完成。
// SwitchToFiber 无返回值；错误通过 s.rc/s.err 带回主纤程，这里写 fatal 并返回映射码。
    //    SwitchToFiber 无返回值；错误通过 s.rc / s.err 带回主纤程。
// 延迟纤程不得 return；其所有失败分支都会切回此处，由 s.rc 区分成功与否。
    SwitchToFiber(s.delayFiber);
// 步骤 8：切回后置位 hStop，确保计时线程即使已超时返回也能被收束。
    if (s.rc != 0) { EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "fiber cycle failed", s.err); return s.rc; }
    // 8) 停止计时线程：正常到期时它已返回，提前失败时由 hStop 令其退出。
// 等待计时线程最多 5000 ms；未按期退出记 E_INTERNAL(2)，不强制 TerminateThread。
    SetEvent(s.hStop);
// 计时线程正常收束后记 fiber.cycle.ok，返回 0；RAII 守卫随后释放剩余资源。
    if (WaitForSingleObject(s.hTimerThread, 5000) != WAIT_OBJECT_0) {
        s.rc = 2; s.err = "E_INTERNAL: timer thread did not exit within 5000 ms";
        EmitLog(cfg, LVL_ERROR, "fatal", s.rc, "timer thread cleanup failed", s.err);
// 失败返回前保留 s.rc/s.err，便于 run() 在异常路径沿用同一错误码。
        return s.rc;
    }
// 成功返回 0，由 run() 中 guard.RestoreAndCleanup() 完成幂等清理。
    EmitLog(cfg, LVL_INFO, "fiber.cycle.ok", 0, "fiber switched back and created fiber deleted");
    return 0;
}
```
条件：见卡头前提；本段另需当前线程尚未是纤程（`ERROR_ALREADY_FIBER` 直接退出 3），目标区来自独立 `VirtualAlloc` 且基线为 `MEM_COMMIT`/`MEM_PRIVATE` 的 `PAGE_EXECUTE_READ` 或 `PAGE_EXECUTE_READWRITE`。
检测/噪声：`VirtualAlloc`/`VirtualProtect`/`VirtualQuery` 与 Fiber API 调用可由用户态钩子、ETW-TI 或页保护快照观察，`CreateThread` 产生一条本进程线程创建/退出记录；本进程内操作不产生 Sysmon 10 或 8，详见「对应检测观测」。

### 12. 程序入口 run/main：配置分派、只读自检与异常兜底

`run` 调用 `LoadConfig` 合并配置，失败写 `fatal` 并透传 1/3/4；`--selftest` 只打印参数与排除区/非告警等待口径后返回 0，不调用任何内存或 Fiber API；正式路径构造 `Session` 与 `RollbackGuard` 后执行 `Execute`，并在正常与异常出口都调用幂等清理。`main` 仅转发到 `run`；未捕获的 C++ 异常按 `s.rc` 或 2（`E_INTERNAL`）记 `rollback.applied`/`fatal` 返回。

```cpp
// Foliage与Fiber.cpp 第 12/12 段：程序入口 run/main：配置分派、只读自检与异常兜底
// ---------- 运行入口：配置合并、只读自检与异常兜底 ----------
int run(int argc, char** argv) {
// run：程序主运行函数。输入 argc/argv，返回 0–4：0=--help/--selftest/正常周期，
// 1=E_ARG、2=E_INTERNAL、3=E_JSON/E_VERIFY、4=E_PERM；配置失败与异常均写 fatal 日志。
// 不直接操作进程外资源，所有内存与 Fiber 操作在 Execute 中完成并由 RollbackGuard 包裹。
    Config cfg;
    std::string err, unknownDetail;
// 初始化配置结果与未知字段告警输出参数。
    bool unknownWarn = false;
// 第一步：四层配置合并与校验，返回非 0 时写 fatal 并原样作为退出码。
    const int cfgRc = LoadConfig(argc, argv, cfg, err, unknownWarn, unknownDetail);
// cfgRc 即 D02 退出码，err 保存具体原因；失败时不分配内存、不创建纤程。
    if (cfgRc != 0) { EmitLog(cfg, LVL_ERROR, "fatal", cfgRc, "configuration failed", err); return cfgRc; }
// JSON 未知字段只记一次 WARN，不打印字段名与值。
    if (unknownWarn) EmitLog(cfg, LVL_WARN, "config.unknown", 0, "unknown JSON fields ignored: " + unknownDetail);
// --selftest 只读分支：仅输出配置与观测口径，不调用 VirtualAlloc/CreateFiber/CreateThread 等 API。
    if (cfg.selftest) {
// 记录 selftest.begin；该分支不修改任何内存或 Fiber 状态。
        EmitLog(cfg, LVL_INFO, "selftest.begin", 0, "read-only selftest started");
// 向 stdout 输出目标长度、等待时长、日志级别、排除区策略与非告警等待语义。
        std::printf("selftest=ok log_level=%s sleep_ms=%lu size=%lu "
                    "exclude=fiber_stack,main_stack,routines,key,session "
                    "wait=non-alertable api_touched=none\n",
                    cfg.logLevelName.c_str(), static_cast<unsigned long>(cfg.sleepMs),
                    static_cast<unsigned long>(cfg.targetSize));
// 记录 selftest.ok 并返回 0（E_OK）。
        EmitLog(cfg, LVL_INFO, "selftest.ok", 0, "read-only selftest passed");
        return 0;
    }
// 正式运行前记录 config.loaded 摘要，仅含日志级别与 selftest 标记。
    EmitLog(cfg, LVL_INFO, "config.loaded", 0, "config loaded: log_level=" + cfg.logLevelName + " selftest=0");
// 构造 Session 并绑定配置指针与运行参数；RollbackGuard 覆盖后续全部执行路径。
    Session s;
// sleepMs/targetSize 已由 ParseArgs 校验范围与 4096 对齐。
    s.cfg = &cfg; s.sleepMs = cfg.sleepMs; s.targetSize = cfg.targetSize;
// RAII 守卫在任何正常或异常出口执行恢复内存、清密钥、删自建纤程与释放资源。
    RollbackGuard guard(s);
// try 块覆盖 Execute 与正常清理；catch 块覆盖 C++ 标准异常与未知异常。
    try {
// 执行 Fiber 周期并取得映射后的退出码。
        const int rc = Execute(s);
// 幂等调用清理：正常路径也在此释放资源，之后守卫析构不再重复执行。
        guard.RestoreAndCleanup();  // 幂等：正常路径也执行清理
        return rc;
// 标准异常兜底：优先沿用 s.rc，否则按 E_INTERNAL(2) 返回。
    } catch (const std::exception& ex) {
// 保留 Session 中已记录的 E_VERIFY/E_PERM 原因，否则给默认 E_INTERNAL 文本。
        const int rc = (s.rc != 0) ? s.rc : 2;
        const std::string detail = s.err.empty() ? std::string("E_INTERNAL: std::exception") : s.err;
// 先回滚再记日志，确保异常路径也还原内存与保护。
        guard.RestoreAndCleanup();
// 记 rollback.applied 与 fatal 两条 ERROR 事件，msg 经 OneLine 限长。
        EmitLog(cfg, LVL_ERROR, "rollback.applied", rc, "exception aborted fiber cycle", detail);
        EmitLog(cfg, LVL_ERROR, "fatal", rc, OneLine(ex.what(), 180), detail);
        return rc;
// 未知异常兜底：同样沿用 s.rc 或 2，先回滚再记日志。
    } catch (...) {
        const int rc = (s.rc != 0) ? s.rc : 2;
        guard.RestoreAndCleanup();
// 不输出未知异常内容，只记通用 E_INTERNAL 原因。
        EmitLog(cfg, LVL_ERROR, "rollback.applied", rc, "unknown exception aborted fiber cycle", "E_INTERNAL: unknown exception");
        return rc;
    }
}

// 匿名命名空间结束：以上实现仅在本翻译单元内可见。
}  // namespace

// main：程序入口，仅转发到匿名命名空间内的 run，保持全局符号最小化。
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：见卡头前提；本段另需 `stdout` 在 `--selftest` 时、`stderr` 在日志输出时可写；先用 `--selftest` 离线确认参数与排除区策略，不把测试图样区当作真实载荷执行或注入其它进程。
检测/噪声：工具进程启动会产生进程创建记录，命令行含 `--config`/`--log-level`/`--sleep-ms`/`--size`/`--selftest`；`stderr` 上的 JSON Lines 属本机自产留痕，不打印密钥、测试图样字节或内存地址。`ConvertThreadToFiber`/`CreateFiber`/`SwitchToFiber`/`DeleteFiber` 无独立内核事件，主要靠用户态 API 钩子或调用栈采集，`SwitchToFiber` 通常无 Sysmon 10/8 事件。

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
