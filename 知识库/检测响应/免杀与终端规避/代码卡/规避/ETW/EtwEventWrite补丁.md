# ETW EtwEventWrite 补丁（R-C2X-31）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在当前进程地址空间运行，无需跨进程权限；`ntdll.dll` 位于 System32、`.text` 页可临时改保护 ｜ 动作：`GetModuleHandleW("ntdll.dll") → GetProcAddress("EtwEventWrite") → VirtualQuery 基线 → 保存原 3 字节与备份 → VirtualProtect(PAGE_EXECUTE_READWRITE) → 写入 31 C0 C3（xor eax,eax; ret，返回 0） → FlushInstructionCache → VirtualProtect 恢复基线保护 → 回读校验；可选 --restore 与异常回滚` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-31 的完整可编译 C++17 单文件实现，源文件保存为 `EtwEventWrite补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `ntdll.dll` 的 `EtwEventWrite` 导出，保存入口原 3 字节，把 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，写入 `31 C0 C3`（`xor eax,eax; ret`），刷新指令缓存并恢复原页保护，随后回读校验。用途是验证 ETW 遥测对 `ntdll!EtwEventWrite` 这条用户态出口的依赖，以及检测规则对「代码页改写 + 遥测断档」的覆盖：确认哪些 Provider 的事件在出口被静音后消失、哪些内核/旁路遥测仍持续产生，以及内存完整性比对能否发现 3 字节桩。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程内演示；不提供针对第三方安全产品的部署步骤，不跨进程改写，不修改磁盘 `ntdll.dll`，不注入 `powershell.exe` 或其他既有进程，不写真实地址、凭据、密钥或恶意载荷，不提交二进制。补丁仅对当前进程有效，进程退出或重启后消失；要观察 PowerShell 的 ETW 行为需另行在自有靶场按检测规则验证，本卡不提供把补丁送进其他进程的手段。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。机制结论依据库内 [ETW 架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 与 [检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)，两者均为静态阅读、未实机验证；对 `ntdll!EtwEventWrite` 的内部符号与调用分层属于「公开逆向共识」，本卡未反汇编核对，也不把文档核对写成靶场实测。

### 调用链关键约定与易错点

1. **函数签名与返回 0 的语义**。官方公开 API 是 `advapi32!EventWrite`：`ULONG EventWrite(REGHANDLE RegHandle, PCEVENT_DESCRIPTOR EventDescriptor, ULONG UserDataCount, PEVENT_DATA_DESCRIPTOR UserData)`，成功返回 `ERROR_SUCCESS`（`0`），失败返回 `ERROR_INVALID_PARAMETER` 等 Win32 错误码；**没有任何会话监听该事件时也返回 `ERROR_SUCCESS`**（见库内 [nf-evntprov-eventwrite.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md) 第 109–129、143–146 行）。`ntdll!EtwEventWrite` 是未以官方文档公开的导出，公开逆向共识给出与 `EventWrite` 对应的 4 参数原型及 `ULONG`（Win32 错误码）返回值，内部再读取 TLS 活动 ID 并做会话过滤；调用分层须以目标 Windows 构建的导出表与反汇编为准（本卡未反汇编）。因此补丁桩返回 `0` 表达的是 `ERROR_SUCCESS`，**不是** AMSI 补丁那种 `E_INVALIDARG` 失败码：调用方认为「写成功」或「无会话监听」，既不抛异常也不降级；内核启用位图未改，`EventEnabled` / `EventSource.IsEnabled()` 仍可能返回真，调用方照常构造事件数据后再静音丢弃。会话统计 `EventsLost` 不增，缓冲区正常，属于「无痕消失」。

2. **x64 补丁字节 `31 C0 C3` 与原字节/保护恢复**。`31 C0` = `xor eax, eax`（2 字节，把 `RAX` 低 32 位清零，x64 下 `ULONG` 返回值即 0）；`C3` = `ret`（Microsoft x64 ABI 由调用方清栈，故不用 `ret imm16`）。库内 [检测映射 2.3 节](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 另列出 `33 C0 C3`，它是同一条 `xor eax,eax` 的等价编码，写检测签名时应同时覆盖 `31 C0 C3` 与 `33 C0 C3`，不能只认一种。本卡只覆盖入口 3 字节，而公开资料中常见的「patch 前 14 字节」会连原 prologue 一起覆盖；只按 14 字节特征写的规则会漏掉 3 字节桩。执行顺序固定为：`VirtualQuery` 核对 `MEM_COMMIT`/`MEM_IMAGE`/基址落在 `ntdll` 且为可执行保护 → 保留基线保护 → 读入口原 3 字节并解析磁盘 `ntdll.dll` PE 导出表取磁盘原字节 → 写备份文件 → `VirtualProtect(..., PAGE_EXECUTE_READWRITE, &oldProtect)` → 逐字节写入并加内存屏障 → `FlushInstructionCache(GetCurrentProcess(), addr, 3)` 清其他核的指令缓存 → `VirtualProtect(..., baseline, &tmp)` 恢复基线保护 → 回读校验。任何一步失败都用保存的原字节回滚并恢复基线保护；`VirtualProtect` 按 4 KiB 页粒度改保护，可能短暂影响同页相邻函数，轮询页保护容易错过 RWX 窗口。`GetModuleHandleW(L"ntdll.dll")` 不带绝对路径，程序用 `GetModuleFileNameW` 与 `GetSystemDirectoryW` 核对实际加载路径必须为 System32 下的 `ntdll.dll`，并用 `GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS)` 核对导出地址仍属于该模块，不匹配即拒绝并退出 3。

3. **受影响与不受影响的 Provider 及 .NET/系统事件差异**。补丁作用域是**当前进程的用户态 `ntdll!EtwEventWrite` 出口**，不是全局开关；下表按「是否在打补丁的进程内经过该导出」划分，未在本库实机逐条验证，具体事件是否命中仍取决于目标版本与会话配置。

| 路径 / Provider | 是否经本进程 `ntdll!EtwEventWrite` | 本补丁影响与差异 |
| --- | --- | --- |
| 本进程用户态清单/TraceLogging Provider（`EventWrite`、`EventWriteEx`、`TraceLoggingWrite` 经 `advapi32`/`KernelBase` 转发） | 是（经 `EtwEventWrite` 或其兄弟导出） | 事件静音且返回 0；`EventEnabled` 与内核启用位不变 |
| .NET `Microsoft-Windows-DotNETRuntime`（GUID `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`）等 CLR ETW | 是，**在打补丁的 .NET 进程内**；CLR 原生 `FireEtw*` 与托管 `EventSource.m_etwProvider` 都写 ETW sink | ETW 侧事件断档；`EventPipe`（`dotnet-trace` 等）与进程内 `EventListener` 是平行管道，**不受影响**；因此「ETW 无、EventPipe 有」可指向出口干扰（见库内 [05-dotnet-EventSource与运行时ETW发射.md](../../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)） |
| AMSI 关联 ETW（`Microsoft-Antimalware-Scan-Interface` 及 `.NET`/PowerShell 进程内与 AMSI 相关的 ETW 事件） | 是，**在同进程内经 ETW 写出的那一部分** | 相关性事件断档，造成「缺 .NET/AMSI 关联事件」的对照窗口；**不禁用 AMSI 扫描本身**（`AmsiScanBuffer` → 反恶意软件服务的调用链与此不同，见 [AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)） |
| PowerShell 部分事件（`Microsoft-Windows-PowerShell` 的 4104 脚本块日志、Analytic 通道 AMSI 状态事件） | 是，**仅当补丁施加于 `powershell.exe` 进程内** | 该进程的脚本块/AMSI 状态 ETW 事件缺失；本卡是独立 C++ 进程，不改其他进程，故不产生 PowerShell 侧效果 |
| `EtwEventWriteEx` / `EtwEventWriteFull` / `EtwEventWriteTransfer` / `EtwEventWriteString` / 直接 `NtTraceEvent` | 否（不同导出或内部路径） | 只 patch `EtwEventWrite` **不覆盖**这些变体，事件可能仍出现；变体对照见 R-C2X-32 与 [机制与源码拆解 6.1 节](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) |
| 内核 ETW Provider（`Microsoft-Windows-Kernel-Process`、`Microsoft-Windows-Kernel-File`、`Microsoft-Windows-Kernel-Registry`、System Providers） | 否（内核态发射，不经目标进程 `ntdll`） | 不受影响；进程/线程/映像/文件类内核事件照常产出（见 [system-providers.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/system-providers.md)） |
| ETW-TI `Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`） | 否（内核发射，订阅需 Anti-Malware PPL） | 不受影响；可观察 `NtProtectVirtualMemory` 等对 `ntdll` 代码页的改动（见 [04-EtwTiViewer-ETW-TI消费与驱动转发.md](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)） |
| Sysmon（事件 1/3/7/8/10/11/13/14 等）、Security 4688/4624、内核回调与 EDR 自有遥测 | 否（Sysmon 驱动/服务与 EventLog 服务生成，不经被补丁进程的 `ntdll`） | 不受影响；可作为「用户态 ETW 断档」的交叉对照，不能把「没有 Sysmon 10」判为无补丁 |

4. **`--selftest` 只读模式**。只解析占位符与四层配置、校验 JSON 与路径，向 `stdout` 输出目标符号、补丁长度与字节、返回语义及日志级别；**不调用 `GetModuleHandleW`/`GetProcAddress`/`VirtualProtect`，不修改任何内存**，用于离线核对配置与将要写入的字节。`--restore` 优先读 `--backup` 中 `orig_hex`，缺失时从磁盘 System32 `ntdll.dll` 导出表重算；仅当当前入口为已知补丁字节时才写回，遇到未知字节拒绝写回，避免冲掉第三方产品钩子。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项（本卡只改当前进程，不涉及 `<TARGET_PID>`）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |

本卡自有程序选项（不是 D02 占位符，命令行专有）：`--selftest`（只读自检）、`--restore`（恢复原字节）、`--backup <file>`（备份/恢复用的十六进制文本路径，≤260 字符，默认 `./etw_eventwrite_backup.txt`）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1；默认配置文件读取被拒退出 4；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举或 `--backup` 路径为空/非 UTF-8/含 `..`/超过 260 字符退出 1。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容、备份字节或内存地址。

日志字段按 D02 第 4 节输出到 `stderr`，JSON Lines：固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `etwpatch`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（写入/读取的字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`module.reject`、`export.resolved`、`export.reject`、`query.ok`、`query.reject`、`disk.orig`、`memory.orig`、`backup.written`、`backup.read`、`patch.protect`、`patch.applied`、`patch.already_patched`、`patch.memory_diff`、`patch.rollback`、`restore.not_needed`、`restore.applied`、`restore.unknown_bytes`、`restore.no_source`、`rollback.applied`。

一条虚构的成功流程日志示例（地址、时间与 RVA 均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"etwpatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0 restore=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"etwpatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll loaded from System32"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"etwpatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"EtwEventWrite resolved rva=0x7A3B0"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"etwpatch","event":"query.ok","session_id":"","task_id":"","rc":0,"msg":"baseline: Type=MEM_IMAGE Protect=PAGE_EXECUTE_READ (0x20)"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"etwpatch","event":"disk.orig","session_id":"","task_id":"","rc":0,"msg":"disk export bytes match in-memory entry","bytes":3}
{"ts":"2026-12-22T08:00:00.129Z","level":"INFO","component":"etwpatch","event":"backup.written","session_id":"","task_id":"","rc":0,"msg":"original bytes saved before patch","bytes":3}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"etwpatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"stub 31 C0 C3 written and verified; protection restored","bytes":3}
```
条件：仅在已授权隔离靶场运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`msg` 含模块与基线信息，属于本机操作留痕，不含凭据与载荷内容。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、回读与保护恢复均成功；`--restore` 成功或无需恢复；入口已是补丁字节时的幂等退出 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--backup` 路径为空/非 UTF-8/含 `..`/超过 260 字符、显式 `--config` 不存在或不可读、`--selftest` 与 `--restore` 同用 |
| 2 | `E_INTERNAL` | `GetModuleHandleW`/`GetProcAddress`/`VirtualQuery`/`VirtualProtect`/`FlushInstructionCache` 非权限错误；备份读写非拒绝访问 I/O 错误；默认配置文件读取的非拒绝访问错误；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、非 x64 构建、加载的 `ntdll.dll` 不在 System32、导出地址不属于 `ntdll`、区域非 `MEM_IMAGE`/保护不可写执行、备份格式非法、写入回读不符、磁盘 PE 导出表解析失败（恢复模式无备份时）、恢复遇到未知字节（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 或备份文件写入返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；默认配置文件读取被拒 |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `EtwEventWrite补丁.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h` 与 `kernel32.lib`，不依赖自定义头文件、脚本或二进制；注释逐段解释四层配置合并、JSON 校验、PE 导出表定位、原字节保存与备份、`VirtualProtect`/`FlushInstructionCache`、退出码与异常回滚。

```cpp
// EtwEventWrite补丁.cpp — R-C2X-31：ETW ntdll!EtwEventWrite 内存补丁（C++17/MSVC x64/仅当前进程）
// 调用链：GetModuleHandleW("ntdll.dll") -> GetProcAddress("EtwEventWrite") -> VirtualQuery 基线
//   -> 保存原 3 字节并写备份 -> VirtualProtect(0x40) -> 写 31 C0 C3 (xor eax,eax; ret)
//   -> FlushInstructionCache -> VirtualProtect(恢复基线保护) -> 回读校验；--restore 恢复原字节。
// 选项：--selftest（只读）、--restore、--backup <file>、--config <file>、--log-level <level>、--help。
// 配置（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 ntdll.dll、
//           不提供针对第三方安全产品的部署步骤。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00      // Windows 10 及以上 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX                 // 避免 windows.h 的 min/max 宏与 <algorithm> 冲突
#endif
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>                // _wcsicmp：System32 路径大小写不敏感比对
#include <exception>
#include <string>
#include <utility>
#include <vector>
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"    // D02 <LOG_LEVEL> 编译期默认宏，可被 /D 覆盖
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json" // D02 <CONFIG_FILE> 默认入口
#endif
namespace {
// ---------------- 常量与全局状态 ----------------
constexpr const char* kComponent = "etwpatch";            // D02 日志 component
constexpr const wchar_t* kNtdllName = L"ntdll.dll";       // 系统 ntdll，进程启动时已加载
constexpr const char* kExportName = "EtwEventWrite";
constexpr const char* kDefaultBackup = "./etw_eventwrite_backup.txt";
constexpr size_t kPatchLen = 3;                           // 仅覆盖 x64 入口 3 字节
// 31 C0 = xor eax,eax（清零 RAX 低 32 位 -> ULONG 返回值 0 = ERROR_SUCCESS）；
// C3 = ret（Microsoft x64 ABI 由调用方清栈，不能用 ret imm16）。
// 注：33 C0 C3 是同一条指令的等价编码，检测规则应同时覆盖两种编码。
constexpr uint8_t kPatchBytes[kPatchLen] = {0x31, 0xC0, 0xC3};
constexpr size_t kMaxConfigBytes = 1024u * 1024u;         // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;                     // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;                      // D02 msg 上限
constexpr size_t kMaxBackupBytes = 8192;
constexpr size_t kMaxNtdllBytes = 64u * 1024u * 1024u;
constexpr int kMaxJsonDepth = 16;
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
// 受控异常：携带 D02 退出码分类（0–4）与错误短码，供 catch 分支统一记录与回滚。
struct PatchError : std::exception {
    int rc; std::string err, msg;
    PatchError(int r, const std::string& e, const std::string& m) : rc(r), err(e), msg(m) {}
    const char* what() const noexcept override { return msg.c_str(); }
};
// ---------------- 时间、十六进制、错误码与 D02 JSON Lines 日志 ----------------
std::string utc_now_ms() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft); SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
std::string hex_dw(unsigned long v) { char b[32]; std::snprintf(b, sizeof(b), "0x%lX", v); return b; }
std::string hex_bytes(const uint8_t* p, size_t n) {
    static const char* h = "0123456789ABCDEF"; std::string s;
    for (size_t i = 0; i < n; ++i) { if (i) s += ' '; s += h[p[i] >> 4]; s += h[p[i] & 0x0Fu]; } return s;
}
int hex_val(char c) {  // 十六进制字符转 0–15，非法返回 -1
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
}
bool parse_hex_bytes(const std::string& s, uint8_t* out, size_t n) {  // 解析空格分隔的 n 字节十六进制
    std::string t; for (char c : s) if (c != ' ' && c != '\t') t.push_back(c);
    if (t.size() != n * 2) return false;
    for (size_t i = 0; i < n; ++i) {
        int hi = hex_val(t[2 * i]), lo = hex_val(t[2 * i + 1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<uint8_t>((hi << 4) | lo);
    } return true;
}
std::string win32_desc(DWORD e) {  // 仅用于日志可读性；未知错误码输出 win32=<n>
    static const struct { DWORD code; const char* name; } kNames[] = {
        {ERROR_SUCCESS, "ERROR_SUCCESS"}, {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND"},
        {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND"}, {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED"},
        {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER"}, {ERROR_NOACCESS, "ERROR_NOACCESS"},
        {ERROR_NOT_ENOUGH_MEMORY, "ERROR_NOT_ENOUGH_MEMORY"}};
    for (const auto& x : kNames) if (x.code == e) return std::string(x.name) + " (" + std::to_string(e) + ")";
    return "win32=" + std::to_string(e);
}
std::string err_code(const char* c, const std::string& r) { return std::string(c) + ": " + r; }
std::string err_win(const char* c, const std::string& r, DWORD e) { return err_code(c, r + " (" + win32_desc(e) + ")"); }
bool is_valid_utf8(const std::string& s) {  // 拒绝非法序列、代理项、超长编码；BOM 由配置加载单独拒绝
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
        if ((cont == 2 && cp < 0x800u) || (cont == 3 && cp < 0x10000u) ||
            cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
        i += static_cast<size_t>(cont) + 1;
    } return true;
}
std::string truncate_utf8(const std::string& s, size_t limit) {  // 按字节上限截断且不切断 UTF-8 序列
    if (s.size() <= limit) return s;
    size_t n = limit;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) --n;
    return s.substr(0, n);
}
std::string one_line(const std::string& s, size_t limit) {
    std::string out = truncate_utf8(s, limit);
    for (char& c : out) if (c == '\n' || c == '\r') c = ' ';
    return out;
}
std::string json_escape(const std::string& s) {
    static const char* h = "0123456789abcdef"; std::string out;
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;  case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;  case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;  case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) { out += "\\u00"; out += h[c >> 4]; out += h[c & 0x0Fu]; }
                else out += static_cast<char>(c);
        }
    } return out;
}
int level_num(const char* s) {  // 日志级别枚举转数字，非法返回 -1
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO"))  return 1;
    if (!std::strcmp(s, "WARN"))  return 2;
    return !std::strcmp(s, "ERROR") ? 3 : -1;
}
// D02 第 4 节：固定字段每行必出，可选字段不适用时省略，不写 null 占位。
void emit_log(const char* level, const std::string& event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_num(level) < g_log_level) return;
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
                       "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + json_escape(truncate_utf8(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(truncate_utf8(err, kMaxMsgBytes)) + "\"";
    if (bytes >= 0)   line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr); std::fflush(stderr);
}
// ---------------- 文件 I/O 与路径校验 ----------------
std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    return (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n) == n)
           ? w : std::wstring();
}
bool read_file_bytes(const std::wstring& path, std::vector<uint8_t>& out, DWORD& winerr, size_t cap) {
    out.clear();
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || static_cast<uint64_t>(sz.QuadPart) > cap) {
        winerr = (sz.QuadPart > 0) ? ERROR_FILE_TOO_LARGE : GetLastError();
        CloseHandle(h); return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t got = 0;
    while (got < out.size()) {
        DWORD chunk = 0;
        if (!ReadFile(h, out.data() + got, static_cast<DWORD>(out.size() - got), &chunk, nullptr) || chunk == 0) {
            winerr = GetLastError(); CloseHandle(h); return false; }
        got += chunk;
    }
    CloseHandle(h); return true;
}
bool write_text_file(const std::wstring& path, const std::string& text, DWORD& winerr) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    size_t put = 0; bool ok = true;
    while (put < text.size()) {
        DWORD wrote = 0;
        if (!WriteFile(h, text.data() + put, static_cast<DWORD>(text.size() - put), &wrote, nullptr) || wrote == 0) {
            winerr = GetLastError(); ok = false; break; }
        put += wrote;
    }
    if (!CloseHandle(h) && ok) { winerr = GetLastError(); ok = false; }
    return ok;
}
bool validate_path(const std::string& s, std::wstring& wide) {  // D02 path：非空、<=260、UTF-8、无 ".."
    if (s.empty() || s.size() > kMaxPathChars || s.find('\0') != std::string::npos || !is_valid_utf8(s))
        return false;
    size_t start = 0;
    while (start < s.size()) {
        size_t end = s.find_first_of("\\/", start);
        if (s.substr(start, end == std::string::npos ? std::string::npos : end - start) == "..") return false;
        if (end == std::string::npos) break;
        start = end + 1;
    }
    wide = utf8_to_wide(s); return !wide.empty();
}
// ---------------- 最小 JSON 解析器（仅取 log_level，未知字段跳过并计数） ----------------
// D02 要求拒绝：BOM、非 UTF-8、重复键、语法错误、顶层非对象、空文件、超 1 MiB、尾随内容。
class JsonParser {
public:
    JsonParser(const std::string& s, std::string& level, int& unknown)
        : s_(s), level_(level), unknown_(unknown) {}
    bool parse(std::string& why) {
        skip_ws();
        if (pos_ >= s_.size()) { why = "empty file"; return false; }
        if (s_[pos_] != '{') { why = "top-level is not an object"; return false; }
        ++pos_; skip_ws();
        if (pos_ < s_.size() && s_[pos_] == '}') ++pos_;
        else for (;;) {
            skip_ws(); std::string key;
            if (!parse_string(key)) { why = "invalid object key"; return false; }
            if (std::find(keys_.begin(), keys_.end(), key) != keys_.end()) { why = "duplicate key"; return false; }
            keys_.push_back(key); skip_ws();
            if (pos_ >= s_.size() || s_[pos_] != ':') { why = "missing colon"; return false; }
            ++pos_; skip_ws();
            if (key == "log_level") {
                if (!parse_string(level_)) { why = "log_level must be a string"; return false; }
            } else { ++unknown_; if (!skip_value(1)) { why = "invalid value"; return false; } }
            skip_ws();
            if (pos_ >= s_.size()) { why = "unterminated object"; return false; }
            if (s_[pos_] == ',') { ++pos_; continue; }
            if (s_[pos_] == '}') { ++pos_; break; }
            why = "expected comma or closing brace"; return false;
        }
        skip_ws();
        if (pos_ != s_.size()) { why = "trailing content"; return false; }
        return true;
    }
private:
    const std::string& s_; std::string& level_; int& unknown_;
    std::vector<std::string> keys_; size_t pos_ = 0;
    void skip_ws() { while (pos_ < s_.size() &&
        (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    static void append_utf8(std::string& o, uint32_t cp) {  // 码点转 UTF-8 字节序列
        if (cp < 0x80u) o += static_cast<char>(cp);
        else if (cp < 0x800u) { o += static_cast<char>(0xC0u | (cp >> 6)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else if (cp < 0x10000u) { o += static_cast<char>(0xE0u | (cp >> 12));
            o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else { o += static_cast<char>(0xF0u | (cp >> 18)); o += static_cast<char>(0x80u | ((cp >> 12) & 0x3Fu));
            o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
    }
    bool parse_hex4(uint32_t& cp) {  // 解析 \uXXXX 四位十六进制
        if (pos_ + 4 > s_.size()) return false;
        cp = 0;
        for (int i = 0; i < 4; ++i) { int v = hex_val(s_[pos_++]); if (v < 0) return false; cp = (cp << 4) | static_cast<uint32_t>(v); }
        return true;
    }
    bool parse_string(std::string& out) {
        if (pos_ >= s_.size() || s_[pos_] != '"') return false;
        ++pos_; out.clear();
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;                // RFC 8259：控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (pos_ >= s_.size()) return false;
            char e = s_[pos_++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break;
                case 'b': out += '\b'; break; case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    uint32_t cp = 0, lo = 0;
                    if (!parse_hex4(cp)) return false;
                    if (cp >= 0xD800u && cp <= 0xDBFFu) {  // 高代理项必须紧跟低代理项
                        if (pos_ + 2 > s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') return false;
                        pos_ += 2;
                        if (!parse_hex4(lo) || lo < 0xDC00u || lo > 0xDFFFu) return false;
                        cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                    } else if (cp >= 0xDC00u && cp <= 0xDFFFu) return false;
                    append_utf8(out, cp); break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool skip_digits() { while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_; return true; }
    bool skip_value(int depth) {  // 跳过未使用字段的合法 JSON 值（含对象/数组/数字/字面量）
        if (depth > kMaxJsonDepth || pos_ >= s_.size()) return false;
        char c = s_[pos_]; std::string tmp;
        if (c == '"') return parse_string(tmp);
        if (c == '{' || c == '[') {
            bool obj = (c == '{'); char close = obj ? '}' : ']'; ++pos_; skip_ws();
            if (pos_ < s_.size() && s_[pos_] == close) { ++pos_; return true; }
            for (;;) {
                skip_ws();
                if (obj) {
                    if (!parse_string(tmp)) return false; skip_ws();
                    if (pos_ >= s_.size() || s_[pos_] != ':') return false;
                    ++pos_; skip_ws();
                }
                if (!skip_value(depth + 1)) return false;
                skip_ws();
                if (pos_ >= s_.size()) return false;
                if (s_[pos_] == ',') { ++pos_; continue; }
                if (s_[pos_] == close) { ++pos_; return true; }
                return false;
            }
        }
        if (s_.compare(pos_, 4, "true") == 0)  { pos_ += 4; return true; }
        if (s_.compare(pos_, 5, "false") == 0) { pos_ += 5; return true; }
        if (s_.compare(pos_, 4, "null") == 0)  { pos_ += 4; return true; }
        if (c == '-' || (c >= '0' && c <= '9')) {  // 严格 JSON 数字语法
            if (c == '-') ++pos_;
            if (pos_ >= s_.size()) return false;
            if (s_[pos_] == '0') ++pos_;
            else if (s_[pos_] >= '1' && s_[pos_] <= '9') skip_digits();
            else return false;
            if (pos_ < s_.size() && s_[pos_] == '.') {
                ++pos_;
                if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;
                skip_digits();
            }
            if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
                ++pos_;
                if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
                if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;
                skip_digits();
            }
            return true;
        }
        return false;
    }
};
// ---------------- 配置、模块定位与安全前置核对 ----------------
struct Options {
    std::string config = CSKF_CONFIG_DEFAULT, log_level = CSKF_LOG_LEVEL_DEFAULT,
                backup = kDefaultBackup;
    bool selftest = false, restore = false, config_explicit = false, log_level_cli = false;
};
bool get_env_nonempty(const char* name, std::string& out) {
    const char* v = std::getenv(name); if (!v || !*v) return false;
    out = v; return true;
}
struct NtdllTarget {
    HMODULE hNtdll = nullptr; FARPROC proc = nullptr;
    std::wstring sys_path; DWORD rva = 0, baseline = 0; uint8_t orig[kPatchLen]{};
};
DWORD protect_rc(DWORD e) { return (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS) ? 4 : 2; }
const char* protect_short(DWORD e) { return protect_rc(e) == 4 ? "E_PERM" : "E_INTERNAL"; }
// 核对：System32 路径、导出地址归属 ntdll、MEM_COMMIT/MEM_IMAGE 可执行页且剩余 >= 3 字节。
bool resolve_target(NtdllTarget& t, DWORD& winerr, int& rc, std::string& err) {
    // 统一失败出口：rc=2/3，短码 E_INTERNAL/E_VERIFY，事件名与说明按调用点传入。
    auto fail = [&](int r, const char* ev, const std::string& m, DWORD e) -> bool {
        winerr = e; rc = r;
        err = (r == 2) ? err_win("E_INTERNAL", m, e) : err_code("E_VERIFY", m);
        emit_log("ERROR", ev, rc, m, err); return false;
    };
    t.hNtdll = GetModuleHandleW(kNtdllName);  // 不增加引用计数；ntdll 在进程加载时必然存在
    if (!t.hNtdll) return fail(2, "module.reject", "GetModuleHandleW(ntdll.dll)", GetLastError());
    wchar_t sysdir[MAX_PATH]{}, actual[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return fail(2, "module.reject", "GetSystemDirectoryW", GetLastError());
    t.sys_path = std::wstring(sysdir) + L"\\ntdll.dll";
    if (!GetModuleFileNameW(t.hNtdll, actual, MAX_PATH))
        return fail(2, "module.reject", "GetModuleFileNameW", GetLastError());
    // 防 DLL 搜索顺序劫持：必须为 System32 下的 ntdll.dll（64 位进程不会加载 SysWOW64 版本）
    if (_wcsicmp(actual, t.sys_path.c_str()) != 0)
        return fail(3, "module.reject", "loaded ntdll.dll is not in System32", 0);
    emit_log("INFO", "module.loaded", 0, "ntdll.dll loaded from System32");
    t.proc = GetProcAddress(t.hNtdll, kExportName);
    if (!t.proc) return fail(2, "export.reject", "GetProcAddress(EtwEventWrite)", GetLastError());
    // 若导出地址被 IAT/Detour 重定向，GetModuleHandleExW 得到的拥有者不是 hNtdll
    HMODULE owner = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCWSTR>(t.proc), &owner) || owner != t.hNtdll)
        return fail(3, "export.reject", "EtwEventWrite address does not belong to ntdll.dll", 0);
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(t.proc), &mbi, sizeof(mbi)) != sizeof(mbi))
        return fail(2, "query.reject", "VirtualQuery(EtwEventWrite)", GetLastError());
    const DWORD exec_ok = PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY | PAGE_EXECUTE;
    uintptr_t base = reinterpret_cast<uintptr_t>(mbi.BaseAddress), entry = reinterpret_cast<uintptr_t>(t.proc);
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE ||
        mbi.AllocationBase != reinterpret_cast<void*>(t.hNtdll) || (mbi.Protect & exec_ok) == 0 ||
        entry < base || entry - base + kPatchLen > mbi.RegionSize)
        return fail(3, "query.reject", "entry region is not a committed executable ntdll MEM_IMAGE page", 0);
    t.baseline = mbi.Protect;  // 恢复页保护时使用 VirtualQuery 基线
    t.rva = static_cast<DWORD>(entry - reinterpret_cast<uintptr_t>(t.hNtdll));
    // EtwEventWrite 内部 prologue/转发随构建变化且本卡未反汇编；先读原字节并与磁盘导出对照。
    std::memcpy(t.orig, t.proc, kPatchLen);
    emit_log("INFO", "export.resolved", 0, "EtwEventWrite resolved rva=" + hex_dw(t.rva));
    emit_log("INFO", "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=" + hex_dw(t.baseline) +
             " RegionSize=" + hex_dw(static_cast<unsigned long>(mbi.RegionSize)));
    return true;
}
// ---------------- 磁盘 ntdll.dll PE 导出表解析（不固定 RVA，按导出名定位） ----------------
bool rva_to_file_off(const uint8_t* d, size_t sz, const IMAGE_NT_HEADERS64& nt, DWORD rva,
                     size_t& off, size_t& avail) {
    DWORD oh = nt.OptionalHeader.SizeOfHeaders;
    if (rva < oh) { off = rva; avail = oh - rva; return off < sz; }
    const IMAGE_SECTION_HEADER* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(
        reinterpret_cast<const uint8_t*>(&nt.OptionalHeader) + nt.FileHeader.SizeOfOptionalHeader);
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        uint64_t va = sec[i].VirtualAddress;
        uint64_t span = std::max<uint64_t>(sec[i].VirtualSize, sec[i].SizeOfRawData);
        if (rva >= va && rva < va + span) {
            uint64_t delta = static_cast<uint64_t>(rva) - va;
            if (delta >= sec[i].SizeOfRawData) return false;  // 落在未初始化的 .bss 区
            uint64_t fo = static_cast<uint64_t>(sec[i].PointerToRawData) + delta;
            if (fo >= sz) return false;
            off = static_cast<size_t>(fo);
            avail = static_cast<size_t>(std::min<uint64_t>(sec[i].SizeOfRawData - delta, sz - fo));
            return true;
        }
    }
    return false;
}
bool read_disk_export3(const std::wstring& path, uint8_t out[kPatchLen], std::string& why) {
    std::vector<uint8_t> d; DWORD winerr = 0;
    if (!read_file_bytes(path, d, winerr, kMaxNtdllBytes)) {
        why = "read ntdll.dll failed (" + win32_desc(winerr) + ")"; return false; }
    if (d.size() < sizeof(IMAGE_DOS_HEADER)) { why = "file too small for DOS header"; return false; }
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(d.data());
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }
    size_t pe_off = static_cast<size_t>(dos->e_lfanew);
    if (dos->e_lfanew < 0 || pe_off + sizeof(IMAGE_NT_HEADERS64) > d.size()) { why = "PE header out of bounds"; return false; }
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(d.data() + pe_off);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
        nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "not a PE32+ x64 image"; return false; }
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) { why = "no export directory"; return false; }
    const IMAGE_DATA_DIRECTORY& ed = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (ed.VirtualAddress == 0 || ed.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) { why = "empty export directory"; return false; }
    size_t eoff = 0, eavail = 0;
    if (!rva_to_file_off(d.data(), d.size(), *nt, ed.VirtualAddress, eoff, eavail) ||
        eavail < sizeof(IMAGE_EXPORT_DIRECTORY)) { why = "export directory RVA unmapped"; return false; }
    const IMAGE_EXPORT_DIRECTORY* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(d.data() + eoff);
    if (!exp->NumberOfNames || !exp->NumberOfFunctions || !exp->AddressOfNames ||
        !exp->AddressOfFunctions || !exp->AddressOfNameOrdinals) { why = "export tables empty"; return false; }
    size_t noff = 0, navail = 0, aoff = 0, aavail = 0, ooff = 0, oavail = 0;
    const DWORD nbytes = exp->NumberOfNames * sizeof(DWORD), fbytes = exp->NumberOfFunctions * sizeof(DWORD);
    if (!rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfNames, noff, navail) || navail < nbytes ||
        !rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfFunctions, aoff, aavail) || aavail < fbytes ||
        !rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfNameOrdinals, ooff, oavail) || oavail < nbytes) {
        why = "export arrays unmapped"; return false; }
    const DWORD* names = reinterpret_cast<const DWORD*>(d.data() + noff);
    const DWORD* funcs = reinterpret_cast<const DWORD*>(d.data() + aoff);
    const WORD* ordinals = reinterpret_cast<const WORD*>(d.data() + ooff);
    for (DWORD i = 0; i < exp->NumberOfNames; ++i) {
        size_t soff = 0, savail = 0;
        if (!rva_to_file_off(d.data(), d.size(), *nt, names[i], soff, savail)) continue;
        const char* name = reinterpret_cast<const char*>(d.data() + soff);
        size_t maxlen = std::min<size_t>(savail, 128);
        if (std::strnlen(name, maxlen) == maxlen || std::strcmp(name, kExportName) != 0) continue;
        WORD ord = ordinals[i];
        if (ord >= exp->NumberOfFunctions) { why = "export ordinal out of range"; return false; }
        DWORD frva = funcs[ord];
        if (frva >= ed.VirtualAddress && frva < ed.VirtualAddress + ed.Size) { why = "export is forwarded"; return false; }
        size_t foff = 0, favail = 0;
        if (!rva_to_file_off(d.data(), d.size(), *nt, frva, foff, favail) || favail < kPatchLen) {
            why = "function RVA unmapped"; return false;
        }
        std::memcpy(out, d.data() + foff, kPatchLen); return true;
    }
    why = std::string(kExportName) + " not found in disk export table"; return false;
}
// ---------------- 改保护、写字节、刷指令缓存、恢复保护与失败回滚 ----------------
// wanted：期望字节；rollback_bytes：本步中途失败时写回的字节（补丁模式=原字节，恢复模式=补丁字节）。
// 失败时本函数自行回滚字节与保护，并通过 rc/err/winerr 返回 D02 分类。
bool apply_bytes(void* addr, const uint8_t* wanted, const uint8_t* rollback_bytes,
                 size_t len, DWORD baseline, DWORD& winerr, const char* phase,
                 int& rc, std::string& err) {
    DWORD old_protect = 0, tmp = 0;
    // 先改为 RWX；按 4 KiB 页粒度生效，窗口尽量短；失败时不写任何字节。
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &old_protect)) {
        winerr = GetLastError(); rc = protect_rc(winerr);
        err = err_win(protect_short(winerr), std::string(phase) + " VirtualProtect(RWX)", winerr);
        emit_log("ERROR", std::string(phase) + ".protect", rc, "cannot make entry page writable", err); return false;
    }
    if (old_protect != baseline)  // 保护在 VirtualQuery 与 VirtualProtect 之间被他人改动
        emit_log("WARN", "patch.memory_diff", 0,
                 "protection changed before write; baseline=" + hex_dw(baseline) + " old=" + hex_dw(old_protect));
    // 逐字节写 volatile 指针 + 全屏障，防止编译器/CPU 重排写入顺序。
    volatile uint8_t* dst = static_cast<volatile uint8_t*>(addr);
    for (size_t i = 0; i < len; ++i) { dst[i] = wanted[i]; std::atomic_thread_fence(std::memory_order_seq_cst); }
    int fail_rc = 0; DWORD fail_win = 0; std::string fail_err;
    // FlushInstructionCache 清除其他执行核的指令缓存；回读确认字节真正生效。
    if (!FlushInstructionCache(GetCurrentProcess(), addr, len)) {
        fail_win = GetLastError(); fail_rc = 2;
        fail_err = err_win("E_INTERNAL", "FlushInstructionCache", fail_win);
    } else {
        std::atomic_thread_fence(std::memory_order_seq_cst);
        if (std::memcmp(static_cast<const uint8_t*>(addr), wanted, len) != 0) {
            fail_rc = 3; fail_err = err_code("E_VERIFY", "entry readback mismatch after write"); }
    }
    auto restore_after_failure = [&]() {  // 写回回滚字节并恢复基线保护
        volatile uint8_t* rb = static_cast<volatile uint8_t*>(addr);
        for (size_t i = 0; i < len; ++i) { rb[i] = rollback_bytes[i]; std::atomic_thread_fence(std::memory_order_seq_cst); }
        FlushInstructionCache(GetCurrentProcess(), addr, len);
        if (!VirtualProtect(addr, len, baseline, &tmp)) {
            DWORD retry_win = GetLastError(); VirtualProtect(addr, len, baseline, &tmp);  // 重试一次
            emit_log("ERROR", "patch.rollback", 2,
                     "protection restore failed after byte rollback; restart lab process",
                     err_win("E_INTERNAL", "VirtualProtect(baseline)", retry_win));
        }
    };
    if (fail_rc != 0) {
        err = fail_err; rc = fail_rc; winerr = fail_win; restore_after_failure();
        emit_log("ERROR", "patch.rollback", rc, "rolled back entry bytes and protection", err); return false;
    }
    if (!VirtualProtect(addr, len, baseline, &tmp)) {  // 恢复基线保护
        fail_win = GetLastError(); fail_rc = protect_rc(fail_win);
        fail_err = err_win(protect_short(fail_win), std::string(phase) + " VirtualProtect(baseline)", fail_win);
        restore_after_failure(); err = fail_err; rc = fail_rc; winerr = fail_win;
        emit_log("ERROR", "patch.rollback", rc, "restore protection failed; rolled back", err); return false;
    }
    std::atomic_thread_fence(std::memory_order_seq_cst);
    if (std::memcmp(static_cast<const uint8_t*>(addr), wanted, len) != 0) {
        restore_after_failure();
        err = err_code("E_VERIFY", "entry readback mismatch after protection restore"); rc = 3; winerr = 0;
        emit_log("ERROR", "patch.rollback", rc, "final readback failed; rolled back", err); return false;
    }
    emit_log("INFO", std::string(phase) + ".applied", 0,
             "entry bytes written and verified; protection restored to " + hex_dw(baseline),
             std::string(), static_cast<int>(len)); return true;
}
// 异常护栏：补丁成功后若发生未预期异常，析构时用原字节恢复入口与保护。
struct RollbackGuard {
    void* addr = nullptr; uint8_t orig[kPatchLen]{}; DWORD baseline = 0; bool armed = false;
    void disarm() { armed = false; }
    void rollback() {
        if (!armed || !addr) return;
        armed = false; DWORD w = 0; int r = 0; std::string e;
        apply_bytes(addr, orig, kPatchBytes, kPatchLen, baseline, w, "rollback", r, e);
    }
    ~RollbackGuard() { rollback(); }
};
// 备份文件：纯文本 key=value，只接受本卡格式，未知键拒绝。
bool parse_backup(const std::string& text, uint8_t orig[kPatchLen], DWORD& protect) {
    if (text.size() > kMaxBackupBytes || !is_valid_utf8(text)) return false;
    bool hv = false, he = false, ho = false; size_t pos = 0;
    while (pos < text.size()) {
        size_t end = text.find('\n', pos);
        std::string line = text.substr(pos, end == std::string::npos ? std::string::npos : end - pos);
        pos = (end == std::string::npos) ? text.size() : end + 1;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        size_t eq = line.find('='); if (eq == std::string::npos) return false;
        std::string k = line.substr(0, eq), v = line.substr(eq + 1);
        if (k == "version") { if (v != "1") return false; hv = true; }
        else if (k == "export") { if (v != kExportName) return false; he = true; }
        else if (k == "orig_hex") { if (!parse_hex_bytes(v, orig, kPatchLen)) return false; ho = true; }
        else if (k == "protect") {
            if (v.size() < 3 || v[0] != '0' || (v[1] != 'x' && v[1] != 'X')) return false;
            protect = static_cast<DWORD>(std::strtoul(v.c_str() + 2, nullptr, 16));
        } else if (k == "address" || k == "rva" || k == "patch_hex") { /* 仅作核对信息 */ }
        else return false;
    }
    return hv && he && ho;
}
// ---------------- 主流程 ----------------
int run(int argc, char** argv) {
    Options opt;
    auto fatal = [](int r, const std::string& m, const std::string& e) -> int {
        emit_log("ERROR", "fatal", r, m, e); return r; };
    // 1) 命令行解析：未知参数与缺值退出 1（E_ARG）。
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help" || a == "-h") { std::printf(
                "EtwEventWrite补丁.cpp — R-C2X-31（仅自有隔离靶场进程内验证）\n"
                "用法：EtwEventWrite补丁.exe [--selftest] [--restore] [--backup <file>]\n"
                "                            [--config <file>] [--log-level DEBUG|INFO|WARN|ERROR] [--help]\n"
                "配置优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏\n"); return 0; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        if (a == "--restore") { opt.restore = true; continue; }
        if (a == "--config" || a == "--log-level" || a == "--backup") {
            if (i + 1 >= argc) return fatal(1, "missing option value", err_code("E_ARG", a));
            std::string v = argv[++i];
            if (a == "--config") { opt.config = v; opt.config_explicit = true; }
            if (a == "--log-level") { opt.log_level = v; opt.log_level_cli = true; }
            if (a == "--backup") opt.backup = v;
        } else return fatal(1, "unknown argument", err_code("E_ARG", a));
    }
    if (opt.selftest && opt.restore)
        return fatal(1, "--selftest and --restore are mutually exclusive", err_code("E_ARG", "conflicting modes"));
    // 2) <CONFIG_FILE> 入口：命令行 > CSKF_CONFIG > 编译默认。
    std::string env_config, env_level, json_level; int unknown = 0;
    if (!opt.config_explicit && get_env_nonempty("CSKF_CONFIG", env_config)) {
        opt.config = env_config; opt.config_explicit = true; }
    bool have_env_level = get_env_nonempty("CSKF_LOG_LEVEL", env_level);
    std::wstring config_w, backup_w;
    const std::string kBadPath = "empty/UTF-8/.. />260 chars";
    if (!validate_path(opt.config, config_w)) return fatal(1, "invalid config path", err_code("E_ARG", kBadPath));
    emit_log("DEBUG", "config.load", 0, "resolving layered configuration");
    DWORD winerr = 0; std::vector<uint8_t> raw;
    // 显式指定配置文件必须存在可读（1/E_ARG）；默认路径缺失跳过文件层，读取被拒归 4/E_PERM。
    if (read_file_bytes(config_w, raw, winerr, kMaxConfigBytes)) {
        if (raw.size() > kMaxConfigBytes) return fatal(3, "config too large", err_code("E_JSON", ">1 MiB"));
        if (raw.size() >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)
            return fatal(3, "config has UTF-8 BOM", err_code("E_JSON", "BOM forbidden"));
        std::string text(reinterpret_cast<const char*>(raw.data()), raw.size());
        if (!is_valid_utf8(text)) return fatal(3, "config is not valid UTF-8", err_code("E_JSON", "invalid UTF-8"));
        std::string why; JsonParser parser(text, json_level, unknown);
        if (!parser.parse(why)) return fatal(3, "config JSON rejected", err_code("E_JSON", why));
        if (unknown > 0) emit_log("WARN", "config.unknown", 0, "ignored unknown JSON fields (count only)",
                                  std::string(), unknown);
    } else if (opt.config_explicit)
        return fatal(1, "explicit config file missing or unreadable", err_win("E_ARG", "open config", winerr));
    else if (winerr != ERROR_FILE_NOT_FOUND && winerr != ERROR_PATH_NOT_FOUND) {
        int rc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;
        return fatal(rc, "default config read failed",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "open default config", winerr));
    }
    // 3) 合并 <LOG_LEVEL>：命令行 > CSKF_LOG_LEVEL > JSON > 编译默认宏。
    if (!opt.log_level_cli)
        opt.log_level = have_env_level ? env_level : (!json_level.empty() ? json_level : CSKF_LOG_LEVEL_DEFAULT);
    if (level_num(opt.log_level.c_str()) < 0)
        return fatal(1, "invalid log_level", err_code("E_ARG", "expected DEBUG/INFO/WARN/ERROR"));
    g_log_level = level_num(opt.log_level.c_str());
    emit_log("INFO", "config.loaded", 0, "config loaded: log_level=" + opt.log_level +
             " selftest=" + (opt.selftest ? "1" : "0") + " restore=" + (opt.restore ? "1" : "0"));
    if (!validate_path(opt.backup, backup_w)) return fatal(1, "invalid backup path", err_code("E_ARG", kBadPath));
    // 4) --selftest 只读模式：只做配置与字节自检，不加载模块、不碰任何内存。
    if (opt.selftest) {
        emit_log("INFO", "selftest.begin", 0, "read-only self-test started");
        std::printf("target=ntdll!%s patch_len=%zu patch_hex=%s return=0 (ERROR_SUCCESS) log_level=%s mode=selftest\n",
                    kExportName, kPatchLen, hex_bytes(kPatchBytes, kPatchLen).c_str(), opt.log_level.c_str());
        emit_log("INFO", "selftest.ok", 0, "read-only self-test passed; no memory touched",
                 std::string(), static_cast<int>(kPatchLen)); return 0;
    }
    // 5) 位数检查：x86 的 EtwEventWrite 布局与清栈约定不同，本卡仅允许 x64。
    if (sizeof(void*) != 8)
        return fatal(3, "x64 build required", err_code("E_VERIFY", "pointer size is not 8 bytes"));
    NtdllTarget t; int rc = 0; std::string err;
    if (!resolve_target(t, winerr, rc, err)) return rc;
    // 6) 磁盘 PE 导出表原字节：用于内存对照与 --restore 无备份时的兜底。
    uint8_t disk_orig[kPatchLen]{}; std::string disk_why;
    bool have_disk = read_disk_export3(t.sys_path, disk_orig, disk_why);
    emit_log(have_disk ? "INFO" : "WARN", "disk.orig", have_disk ? 0 : 3,
             have_disk ? (std::memcmp(t.orig, disk_orig, kPatchLen) == 0
                          ? "disk export bytes match in-memory entry" : "disk export bytes differ from in-memory entry")
                       : "disk export parse unavailable",
             have_disk ? std::string() : err_code("E_VERIFY", disk_why), static_cast<int>(kPatchLen));
    emit_log("INFO", "memory.orig", 0, "entry bytes: " + hex_bytes(t.orig, kPatchLen),
             std::string(), static_cast<int>(kPatchLen));
    // 7) --restore：优先备份文件，缺失时从磁盘 System32\ntdll.dll 导出表重算。
    if (opt.restore) {
        uint8_t desired[kPatchLen]{}; bool have_backup = false; DWORD backup_protect = 0, bw = 0;
        std::vector<uint8_t> braw;
        if (read_file_bytes(backup_w, braw, bw, kMaxBackupBytes)) {
            if (!parse_backup(std::string(reinterpret_cast<const char*>(braw.data()), braw.size()),
                              desired, backup_protect))
                return fatal(3, "backup file format invalid",
                             err_code("E_VERIFY", "expected version=1 export=EtwEventWrite orig_hex=<6 hex chars>"));
            have_backup = true;
            emit_log("INFO", "backup.read", 0, "original bytes loaded from backup",
                     std::string(), static_cast<int>(kPatchLen));
        } else if (bw != ERROR_FILE_NOT_FOUND && bw != ERROR_PATH_NOT_FOUND) {
            int brc = (bw == ERROR_ACCESS_DENIED) ? 4 : 2;
            return fatal(brc, "backup file read failed",
                         err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "read backup", bw));
        }
        if (!have_backup) {
            if (!have_disk) { emit_log("ERROR", "restore.no_source", 3,
                             "no backup and disk export unavailable", err_code("E_VERIFY", disk_why)); return 3; }
            std::memcpy(desired, disk_orig, kPatchLen);
        }
        if (std::memcmp(t.orig, desired, kPatchLen) == 0) {
            emit_log("INFO", "restore.not_needed", 0, "entry already equals original bytes"); return 0; }
        // 入口既非原字节也非已知补丁字节时拒绝写回，避免冲掉第三方产品钩子。
        if (std::memcmp(t.orig, kPatchBytes, kPatchLen) != 0) {
            emit_log("ERROR", "restore.unknown_bytes", 3, "entry is neither original nor known patch; refusing",
                     err_code("E_VERIFY", "unknown entry bytes")); return 3; }
        DWORD restore_baseline = t.baseline;
        if (have_backup && (backup_protect == PAGE_EXECUTE_READ || backup_protect == PAGE_EXECUTE_READWRITE ||
                            backup_protect == PAGE_EXECUTE_WRITECOPY || backup_protect == PAGE_EXECUTE))
            restore_baseline = backup_protect;
        int prc = 0; std::string perr;
        if (!apply_bytes(t.proc, desired, kPatchBytes, kPatchLen, restore_baseline, winerr, "restore", prc, perr))
            return fatal(prc, "restore failed", perr);
        emit_log("INFO", "restore.applied", 0, "entry restored to " + hex_bytes(desired, kPatchLen),
                 std::string(), static_cast<int>(kPatchLen)); return 0;
    }
    // 8) 补丁模式：入口已是补丁字节则幂等退出，不覆盖已有备份。
    if (std::memcmp(t.orig, kPatchBytes, kPatchLen) == 0) {
        emit_log("WARN", "patch.already_patched", 0, "entry already equals stub; no write"); return 0; }
    if (have_disk && std::memcmp(t.orig, disk_orig, kPatchLen) != 0)
        emit_log("WARN", "patch.memory_diff", 0, "in-memory entry differs from disk image (possible hook or prior patch)");
    char backup_text[512];
    std::snprintf(backup_text, sizeof(backup_text),
                  "version=1\nexport=%s\nrva=%s\norig_hex=%s\npatch_hex=%s\nprotect=%s\n",
                  kExportName, hex_dw(t.rva).c_str(), hex_bytes(t.orig, kPatchLen).c_str(),
                  hex_bytes(kPatchBytes, kPatchLen).c_str(), hex_dw(t.baseline).c_str());
    // 备份先落盘：失败时尚未改内存，避免无恢复源。
    if (!write_text_file(backup_w, backup_text, winerr)) {
        int brc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;
        return fatal(brc, "backup write failed; memory untouched",
                     err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "write backup", winerr));
    }
    emit_log("INFO", "backup.written", 0, "original bytes saved before patch",
             std::string(), static_cast<int>(kPatchLen));
    // 9) 写补丁；护栏在异常情况下用 t.orig 回滚原字节与基线保护。
    RollbackGuard guard;
    guard.addr = t.proc; std::memcpy(guard.orig, t.orig, kPatchLen);
    guard.baseline = t.baseline; guard.armed = true;
    try {
        int prc = 0; std::string perr;
        if (!apply_bytes(t.proc, kPatchBytes, t.orig, kPatchLen, t.baseline, winerr, "patch", prc, perr))
            throw PatchError(prc, perr, "patch write failed");
        guard.disarm(); return 0;
    } catch (const std::exception& ex) {
        const PatchError* pe = dynamic_cast<const PatchError*>(&ex);
        int code = pe ? pe->rc : 2;
        std::string detail = pe ? pe->err : err_code("E_INTERNAL", "std::exception");
        guard.rollback();
        emit_log("ERROR", "patch.rollback", code, "patch aborted; rollback attempted", detail);
        return fatal(code, one_line(ex.what(), 180), detail);
    }
}
}  // namespace
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 离线确认将要修改的字节与长度，再用 `--restore` 验证恢复路径；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不跨进程注入，不改磁盘 `ntdll.dll`，不把真实恶意代码或第三方绕过工具送入靶场。
检测/噪声：本进程内 `VirtualProtect`/字节写入不产生 Sysmon 10（`ProcessAccess`），但可被 `ntdll!EtwEventWrite` 入口 3 字节与磁盘映像差异、`.text` 代码页保护变更、ETW-TI 与 EDR 内存扫描观察到；用户态 ETW 断档可对照内核/Sysmon 事件与 `EventsLost`；`stderr` 日志属本机自产留痕，具体事件与字段见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EtwEventWrite补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EtwEventWrite补丁.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only EtwEventWrite补丁.cpp`）。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不加载模块 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、JSON/路径校验与日志格式自检，`stdout` 输出 `target=ntdll!EtwEventWrite patch_len=3 patch_hex=31 C0 C3 return=0 (ERROR_SUCCESS)`；不调用 `GetModuleHandleW`/`GetProcAddress`/`VirtualProtect`，不修改任何内存 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常补丁 | 解析 System32 `ntdll.dll` → `VirtualQuery` 基线 → 保存原字节并写备份 → `VirtualProtect(0x40)` → 写 3 字节 → `FlushInstructionCache` → 恢复基线保护 → 回读校验 | 0 | `E_OK`（`module.loaded`/`export.resolved`/`backup.written`/`patch.applied`） |
| 入口已是补丁字节 | 记 WARN `patch.already_patched`，不写内存、不覆盖已有备份 | 0 | `E_OK`（幂等） |
| 内存入口与磁盘 PE 导出不一致 | 记 WARN `patch.memory_diff`；仍保存当前内存字节到备份并继续，恢复时以备份为准 | 0 | `E_OK` |
| `--restore` 成功 | 优先读 `--backup` 的 `orig_hex`，缺失时从磁盘 System32 `ntdll.dll` 导出表重算；仅当入口为已知补丁字节时才写回并校验 | 0 | `E_OK`（`backup.read`/`restore.applied`） |
| `--restore` 入口已是原字节 | 不写内存，记 `restore.not_needed` | 0 | `E_OK` |
| `--restore` 遇到未知字节且无备份，或磁盘导出表不可用且无备份 | 拒绝写回，避免冲掉其它产品钩子或缺少恢复源 | 3 | `E_VERIFY`（`restore.unknown_bytes`/`restore.no_source`） |
| 非 x64 构建 | 运行期位数检查拒绝；x86 的 `EtwEventWrite` 布局与清栈约定不同，不在本卡范围 | 3 | `E_VERIFY`（`fatal`） |
| `GetModuleHandleW`/`GetProcAddress`/`VirtualQuery` 失败 | 记错误码，不调用 `VirtualProtect` | 2 | `E_INTERNAL`（`module.reject`/`export.reject`/`query.reject`） |
| 加载到的 `ntdll.dll` 不在 System32、导出地址不属于 `ntdll`、页非 `MEM_IMAGE` 或区域不足 3 字节 | 拒绝写入（防 DLL 搜索顺序劫持与 Detour 重定向） | 3 | `E_VERIFY` |
| 备份文件写入失败：`ERROR_ACCESS_DENIED` | 在改内存之前退出，不触碰 `ntdll.dll` | 4 | `E_PERM`（`fatal`） |
| 备份文件写入失败：其他 I/O 错误 | 同上，错误码写入 `err` | 2 | `E_INTERNAL`（`fatal`） |
| `VirtualProtect` 改 RWX 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` | 未写字节，记 `patch.protect` 后退出（CFG/CIG/ACG 或 EDR 保护页面的预期失败面，未实测） | 4 | `E_PERM` |
| `VirtualProtect` 改 RWX 返回其他错误 | 未写字节，退出 2 | 2 | `E_INTERNAL` |
| `FlushInstructionCache` 或恢复保护失败 | 用 `rollback_bytes` 写回原字节并恢复基线保护；回滚成功返回原错误码，回滚失败记告警并提示重启靶场进程 | 2 或 4 | `E_INTERNAL` / `E_PERM`（`patch.rollback`） |
| 写入后回读字节不符 | 形成 `E_VERIFY`，写回原字节并恢复基线保护 | 3 | `E_VERIFY`（`patch.rollback`） |
| 补丁成功后发生未预期异常 | `RollbackGuard` 用保存的原 3 字节写回并恢复基线保护 | 2（或回滚错误码） | `E_INTERNAL`（`patch.rollback`） |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON `log_level` 类型不符、备份文件缺 `orig_hex` 或格式非法 | 校验失败 | 3 | `E_VERIFY` |
| `--log-level` 或 JSON `log_level` 非枚举、`--backup` 路径为空/非 UTF-8/含 `..`/超 260 字符、`--selftest` 与 `--restore` 同用 | 参数校验失败 | 1 | `E_ARG` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，成功流程仍退出 0 | — | — |

## 对应检测观测

以下观测点按库内 [ETW 检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)、[遥测覆盖与盲区：检测映射](../../../../检测工程与证据/遥测覆盖与盲区/检测映射.md) 与 [AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 整理；本卡只做文档核对，未在实机采集事件，具体事件号与字段名以目标 Windows 版本的 manifest 为准，规则命中与误报阈值**写卡时回填**。

- **`ntdll` 代码页改写**：按 PE 导出表定位 `EtwEventWrite` RVA 后比对入口前 3 字节是否为 `31 C0 C3`（等价编码 `33 C0 C3` 一并覆盖），并把 `ntdll.dll` 的 `.text` 与磁盘 `C:\Windows\System32\ntdll.dll` 逐节比对；**不要固定 RVA 或全文件搜 3 字节**，以免跨版本失效或误报其它 `xor eax,eax; ret` 函数。`VirtualProtect` 把 `MEM_IMAGE` 页从 `PAGE_EXECUTE_READ`（`0x20`）临时改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再恢复，具备用户态钩子或内核回调/ETW-TI 消费能力的 EDR 可看到 `VirtualProtect`/`NtProtectVirtualMemory` 与写入；轮询页保护易错过 RWX 窗口。同进程补丁不产生 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8），不能把「没有 Sysmon 10」判为无补丁；本程序用 `GetModuleHandleW` 取已加载模块，通常不产生 Sysmon 7（`ImageLoad`）。对应的 YARA/Sigma 规则名与阈值**写卡时回填**。
- **ETW 会话事件断档对照**：`EventWrite` 返回 `ERROR_SUCCESS` 使 `EventsLost` 不增、缓冲区统计正常，因此需在基线会话（如 `logman query -ets` 列出的会话）上按「同进程同类事件计数突然归零」判断，并先排除库内 [机制与源码拆解 2.3 节](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 的四类正常丢失、会话 `Level`/`Keyword`、`EventWriteEx` 的 `Filter` 与 `EVENT_ENABLE_PROPERTY_EXCLUDE_INPRIVATE`（见 [EventWriteEx 文档](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwriteex.md)）。观测字段包括会话名、`EventsLost`、`RealTimeBuffersLost`、`EVENT_RECORD` 的 `ProviderId`/`ProcessId`；对照内核 Provider `Microsoft-Windows-Kernel-Process`（进程/线程/映像事件）是否仍在，区分「出口静音」与「会话被停」。采集器行为差异见 [SilkETW ETWCollector.cs](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/SilkETW/SilkETW/ETWCollector.cs) 与 [krabsetw etw.hpp](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/krabsetw/krabs/krabs/etw.hpp)。
- **.NET / AMSI 关联事件缺口**：在打补丁的 .NET 进程内，`Microsoft-Windows-DotNETRuntime`（`E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`）的 CLR ETW 事件断档，而 `EventPipe`（`dotnet-trace`/`dotnet-counter` 等）与进程内 `EventListener` 仍可见，这一对照指向 ETW 出口干扰（见 [05-dotnet-EventSource与运行时ETW发射.md](../../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)）。AMSI 侧可对照 `Microsoft-Antimalware-Scan-Interface` 关联事件、`Microsoft-Windows-PowerShell/Operational` 4104（`ScriptBlockId`、`Path`、`ScriptBlockText`）与 `Microsoft-Windows-PowerShell/Analytic` 的 `PSEventId.Amsi_Init`（`state`、`context`；Analytic 默认不落盘）；若 PowerShell 进程中用户态 ETW 出口被静音，则出现「4104/内核事件仍有、AMSI 关联 ETW 状态事件缺失」的断档，但本卡不在 `powershell.exe` 内打补丁，不产生该侧效果。库内同类注册表侧规则见 [win_security_dot_net_etw_tamper.yml](../../../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_dot_net_etw_tamper.yml)（Security 4657 的 `ETWEnabled`/`COMPlus_ETWEnabled` 置 0，与本补丁的字节改写是不同入口，常做关联）。规则名与阈值**写卡时回填**。
- **ETW-TI、Sysmon 与 EDR 内存扫描**：`Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）由内核发射，订阅需 Anti-Malware PPL 及以上（库内 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 与 [EtwTiViewer 拆解](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)），可覆盖对 `ntdll` 代码页的 `NtProtectVirtualMemory`/写入；普通 Sysmon/ETW 会话收不到 ETW-TI。Sysmon 事件 1（ProcessCreate）、7（ImageLoad）、8（CreateRemoteThread）、10（ProcessAccess）、11（FileCreate）与内核回调来自驱动/服务，不受目标进程 `ntdll` 补丁影响，可作为断档对照；字段与配置见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)。具备内存扫描的 EDR 可命中入口桩与 `.text`/磁盘差异；HVCI（内存完整性）主要保护内核代码，用户态 `ntdll` 补丁不受其约束，不能当作缓解。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，[官方页](https://attack.mitre.org/techniques/T1562/001/)；Windows，战术 Defense Evasion/TA0005），对应「削弱或禁用 ETW 遥测出口」这一类防御削弱；库内该补丁专属检测规则映射条目**写卡时回填**。

## 清理与回滚

- 程序内回滚：补丁模式写入前先把原 3 字节写入 `--backup`；`apply_bytes` 中若 `FlushInstructionCache`、回读校验或恢复保护失败，立即用 `rollback_bytes` 写回原字节并把页保护恢复为 `VirtualQuery` 基线，记 `patch.rollback`；补丁成功后若发生未预期异常，`RollbackGuard` 析构时执行同样回滚。备份文件写入失败时尚未改内存。
- `--restore` 手工恢复：`EtwEventWrite补丁.exe --restore --backup ./etw_eventwrite_backup.txt` 读备份中的 `orig_hex` 写回原字节并恢复基线保护；备份丢失时删去 `--backup`，程序从磁盘 System32 `ntdll.dll` 的 PE 导出表重算原字节（仅当内存入口是已知补丁字节时允许写回）。恢复后复验：导出表或内存扫描确认 `EtwEventWrite` 入口 3 字节与磁盘 `ntdll.dll` 一致、`VirtualQuery` 的 `Protect` 回到 `PAGE_EXECUTE_READ`（`0x20`），且目标 ETW Provider 事件恢复。
- 进程与虚拟机：补丁只作用于当时运行的自有靶场进程；结束该自建测试进程（仅对已确认的自建 PID 操作），或关闭隔离测试虚拟机并恢复测试前快照；新进程加载的是干净的 `ntdll.dll`。若回滚失败导致页面处于不可预期状态，优先重启自建测试进程/恢复快照，不手工改写系统 DLL 文件。
- 删除测试产物：删除编译产生的 `EtwEventWrite补丁.exe`、`.obj`，备份文件 `etw_eventwrite_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志和备份残留在提交范围。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 Analytic 通道、调整 Sysmon 配置或创建临时 ETW 会话，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、`logman query -ets` 与事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-31 需求行与交付约定。
- [免杀与终端规避代码卡 README](../../README.md)：`规避/ETW/` 子目录用途、依赖顺序与 R-C2X-31 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [ETW 架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[README](../../../../终端检测机制深挖/ETW架构与绕过/README.md)：`EtwEventWrite` 调用链、补丁字节、Provider 覆盖、版本差异、检测面与盲区（均为静态阅读、未实机验证）。
- [05-dotnet-EventSource与运行时ETW发射.md](../../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)、[nf-evntprov-eventwrite.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)、[nf-evntprov-eventwriteex.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwriteex.md)、[system-providers.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/system-providers.md)：`EventWrite` 契约与 `ERROR_SUCCESS` 语义、.NET ETW/EventPipe 分叉、内核 System Providers。
- [上游原文/README.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/README.md)、[SHA256SUMS.txt](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/SHA256SUMS.txt)、[来源说明：ETW 架构与绕过](../../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)：上游仓库固定提交、许可与校验清单。
- [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[检测映射](../../../../检测工程与证据/遥测覆盖与盲区/检测映射.md)、[AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[04-EtwTiViewer-ETW-TI消费与驱动转发.md](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)、[Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)、[win_security_dot_net_etw_tamper.yml](../../../../Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_dot_net_etw_tamper.yml)：ETW-TI 准入、AMSI 关联对照、Sysmon 与注册表侧规则边界。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| EventWrite function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwrite> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0，代码 MIT |
| EventWriteEx function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwriteex> | 同上 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0，代码 MIT |
| System Providers | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/etw/system-providers> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，文档 `ms.date 06/02/2021` | 文档 CC BY 4.0，代码 MIT |
| VirtualProtect / FlushInstructionCache / GetModuleHandleW / GetProcAddress / GetModuleFileNameW / GetModuleHandleExW | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandlew> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| dotnet/runtime（EventSource.cs、eventtrace.cpp、NativeRuntimeEventSource.cs） | .NET Foundation | <https://github.com/dotnet/runtime> | 库内归档 commit `7cddb53fbc7fcc6c79a6b52c6b79566323ef1eee` | MIT（LICENSE.TXT） |
| krabsetw / SilkETW | Microsoft / Mandiant | <https://github.com/microsoft/krabsetw> ；<https://github.com/mandiant/SilkETW> | 库内归档 commit `d71d74e12ae7df09f6353e664bade9328fe09031` / `093f57201525343d4ebd3d9be33f4c6a1a425ed5` | MIT / Apache-2.0（仅作机制对照，未复制代码） |
| ETW Logging Disabled In .NET Processes - Registry（Sigma） | Roberto Rodriguez (Cyb3rWard0g), OTR（SigmaHQ） | <https://github.com/SigmaHQ/sigma/blob/master/rules/windows/builtin/security/win_security_dot_net_etw_tamper.yml> | 库内归档规则 `modified: 2022-12-20` | MIT（仅作规则方向与出处标注，未在本卡复制规则） |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游仓库源码仅以库内相对链接引用，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例地址、RVA、日志时间戳均为虚构。

取得日期：2026-12-22。
