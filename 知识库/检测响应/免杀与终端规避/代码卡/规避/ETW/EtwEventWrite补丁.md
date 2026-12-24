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

条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 离线确认将要修改的字节与长度，再用 `--restore` 验证恢复路径；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不跨进程注入，不改磁盘 `ntdll.dll`，不把真实恶意代码或第三方绕过工具送入靶场。
检测/噪声：本进程内 `VirtualProtect`/字节写入不产生 Sysmon 10（`ProcessAccess`），但可被 `ntdll!EtwEventWrite` 入口 3 字节与磁盘映像差异、`.text` 代码页保护变更、ETW-TI 与 EDR 内存扫描观察到；用户态 ETW 断档可对照内核/Sysmon 事件与 `EventsLost`；`stderr` 日志属本机自产留痕，具体事件与字段见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EtwEventWrite补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EtwEventWrite补丁.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only EtwEventWrite补丁.cpp`）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `EtwEventWrite补丁.cpp`。

### 1. 文件头、编译期默认值、常量与受控异常类型

本段给出 `EtwEventWrite补丁.cpp` 的编译前提、头文件、两个 D02 编译期默认宏，以及后续各段共用的目标名、补丁字节、上限常量、全局日志阈值和 `PatchError` 异常类型。它不执行任何系统调用，只提供编译期配置与默认值；`<CONFIG_FILE>`/`<LOG_LEVEL>` 的默认值仅在命令行、环境变量与 JSON 均未提供时兜底，正式运行由 `run` 按四层优先级决定。

```cpp
// EtwEventWrite补丁.cpp 第 1/12 段：文件头、编译期默认值、常量与受控异常类型
// EtwEventWrite补丁.cpp — R-C2X-31：ETW ntdll!EtwEventWrite 内存补丁（C++17/MSVC x64/仅当前进程）
// 调用链：GetModuleHandleW("ntdll.dll") -> GetProcAddress("EtwEventWrite") -> VirtualQuery 基线
//   -> 保存原 3 字节并写备份 -> VirtualProtect(0x40) -> 写 31 C0 C3 (xor eax,eax; ret)
//   -> FlushInstructionCache -> VirtualProtect(恢复基线保护) -> 回读校验；--restore 恢复原字节。
// 选项：--selftest（只读）、--restore、--backup <file>、--config <file>、--log-level <level>、--help。
// 配置（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 ntdll.dll、
//           不提供针对第三方安全产品的部署步骤。
// 先在包含 windows.h 前固定目标系统版本与精简宏，避免低版本 API 被裁剪或 min/max 宏冲突。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00      // Windows 10 及以上 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX                 // 避免 windows.h 的 min/max 宏与 <algorithm> 冲突
#endif
// windows.h 提供 Win32 API 与 PE 结构定义；标准库分别提供算法与内存屏障、定宽整数、
// 格式化输入输出、环境变量与字符串转换、异常、字符串和动态数组。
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
// 两个 D02 编译期默认宏可在 /D 命令行覆盖；正式运行由命令行 > CSKF_* > JSON > 默认宏合并。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"    // D02 <LOG_LEVEL> 编译期默认宏，可被 /D 覆盖
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json" // D02 <CONFIG_FILE> 默认入口
#endif
// 匿名命名空间：内部链接，避免与宿主进程其他模块符号冲突。
namespace {
// ---------------- 常量与全局状态 ----------------
// 以下常量集中定义模块名、导出名、补丁字节与各类输入上限，全部仅本翻译单元可见。
constexpr const char* kComponent = "etwpatch";            // D02 日志 component
constexpr const wchar_t* kNtdllName = L"ntdll.dll";       // 系统 ntdll，进程启动时已加载
// kExportName：未以官方文档公开的 ntdll 导出名，本卡补丁目标；实际调用分层以目标 Windows 构建为准。
constexpr const char* kExportName = "EtwEventWrite";
// kDefaultBackup：备份文件默认相对路径，纯文本保存版本、导出名、RVA、原字节与基线保护。
constexpr const char* kDefaultBackup = "./etw_eventwrite_backup.txt";
constexpr size_t kPatchLen = 3;                           // 仅覆盖 x64 入口 3 字节
// 31 C0 = xor eax,eax（清零 RAX 低 32 位 -> ULONG 返回值 0 = ERROR_SUCCESS）；
// C3 = ret（Microsoft x64 ABI 由调用方清栈，不能用 ret imm16）。
// 注：33 C0 C3 是同一条指令的等价编码，检测规则应同时覆盖两种编码。
constexpr uint8_t kPatchBytes[kPatchLen] = {0x31, 0xC0, 0xC3};
// 输入上限常量：配置 1 MiB、路径 260 字符、日志 msg 256 字节，备份 8 KiB、ntdll 映像 64 MiB、
// JSON 嵌套 16 层；读取前限制内存占用并拒绝异常超长输入。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;         // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;                     // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;                      // D02 msg 上限
constexpr size_t kMaxBackupBytes = 8192;
constexpr size_t kMaxNtdllBytes = 64u * 1024u * 1024u;
constexpr int kMaxJsonDepth = 16;
// g_log_level：全局日志阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；配置合并完成后由 run 覆盖。
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
// 受控异常：携带 D02 退出码分类（0–4）与错误短码，供 catch 分支统一记录与回滚。
// PatchError：受控异常，携带 D02 退出码分类（0–4）与错误短码，供 catch 分支统一记录与回滚。
struct PatchError : std::exception {
    int rc; std::string err, msg;
    // 构造函数：保存 D02 退出码 rc、错误短码文本 err 与异常消息 msg，无失败分支。
    PatchError(int r, const std::string& e, const std::string& m) : rc(r), err(e), msg(m) {}
    // what：返回 msg 的 C 字符串，供 std::exception 捕获点记录单行原因。
    const char* what() const noexcept override { return msg.c_str(); }
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖两个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（run）触发；本段只有编译期声明、宏与类型定义，运行时不产生文件、进程或网络事件。

### 2. 时间、十六进制与错误码格式化工具

本段实现 UTC 毫秒时间戳、十六进制文本与字节数组格式化、十六进制字符解码及 Win32 错误描述工具，均为纯内存计算。输入为时间/整数/字节/错误码，输出为字符串或解码结果；`hex_val` 与 `parse_hex_bytes` 在字符非法或长度不符时返回失败，供备份解析与 JSON 转义判定格式错误，其余函数无失败分支。

```cpp
// EtwEventWrite补丁.cpp 第 2/12 段：时间、十六进制与错误码格式化工具
// ---------------- 时间、十六进制、错误码与 D02 JSON Lines 日志 ----------------
// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为系统高精度 FILETIME，输出带 Z 后缀字符串；FileTimeToSystemTime 将 FILETIME 转为 UTC 日历字段，
// 无失败分支，供 emit_log 填充 ts 字段。
std::string utc_now_ms() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft); SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);  // 取当前 UTC 高精度时间并转为 SYSTEMTIME，保留毫秒精度
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
// hex_dw：把 32 位无符号整数格式化为 0x 大写十六进制文本，用于 RVA 与页保护常量展示；
// 输入 v，输出字符串，无失败分支。
std::string hex_dw(unsigned long v) { char b[32]; std::snprintf(b, sizeof(b), "0x%lX", v); return b; }
// hex_bytes：把字节数组格式化为空格分隔的大写十六进制串（如 "31 C0 C3"）；
// 输入 p 与长度 n，调用方保证 p 至少 n 字节可读；用于补丁字节与备份 orig_hex 展示，无失败分支。
std::string hex_bytes(const uint8_t* p, size_t n) {
    static const char* h = "0123456789ABCDEF"; std::string s;
    for (size_t i = 0; i < n; ++i) { if (i) s += ' '; s += h[p[i] >> 4]; s += h[p[i] & 0x0Fu]; } return s;
}
// hex_val：把单个十六进制字符转换为 0–15；输入 c，返回数值；
// 非 0-9/a-f/A-F 返回 -1，供 parse_hex_bytes 与 JsonParser::parse_hex4 判定非法字符。
int hex_val(char c) {  // 十六进制字符转 0–15，非法返回 -1
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
}
// parse_hex_bytes：解析空格/制表分隔的 n 字节十六进制文本并写入 out[0..n-1]。
// 输入 s、输出 out 与长度 n；返回 true 表示恰好 n 字节且全部字符合法，
// 长度不符或出现非法字符返回 false，调用方按备份格式非法（E_VERIFY，退出 3）处理。
bool parse_hex_bytes(const std::string& s, uint8_t* out, size_t n) {  // 解析空格分隔的 n 字节十六进制
    std::string t; for (char c : s) if (c != ' ' && c != '\t') t.push_back(c);  // 先剔除空格与制表符，使备份中的十六进制串对两种分隔符均兼容
    if (t.size() != n * 2) return false;  // 长度必须恰好为 2×n 个十六进制字符，否则拒绝
    for (size_t i = 0; i < n; ++i) {
        int hi = hex_val(t[2 * i]), lo = hex_val(t[2 * i + 1]);  // 按相邻两个字符凑一个字节的高、低半字节
        if (hi < 0 || lo < 0) return false;  // 任一高低半字节非法即整体拒绝，不写出部分字节
        out[i] = static_cast<uint8_t>((hi << 4) | lo);  // 合并高 4 位与低 4 位写入输出缓冲
    } return true;
}
// win32_desc：把 Win32 错误码映射为便于日志阅读的「符号名 (十进制)」文本；
// 输入 e，输出字符串；仅覆盖本卡常见错误码，未知值回退为 win32=<十进制>，不改变退出码分类。
std::string win32_desc(DWORD e) {  // 仅用于日志可读性；未知错误码输出 win32=<n>
    static const struct { DWORD code; const char* name; } kNames[] = {  // 仅列出本卡调用链常见错误码，避免引入 FormatMessage 的本地化差异
        {ERROR_SUCCESS, "ERROR_SUCCESS"}, {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND"},
        {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND"}, {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED"},
        {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER"}, {ERROR_NOACCESS, "ERROR_NOACCESS"},
        {ERROR_NOT_ENOUGH_MEMORY, "ERROR_NOT_ENOUGH_MEMORY"}};
    for (const auto& x : kNames) if (x.code == e) return std::string(x.name) + " (" + std::to_string(e) + ")";  // 命中已知错误码时同时给出符号名与十进制值
    return "win32=" + std::to_string(e);
}
// err_code：拼接「短码: 详情」形式的 D02 日志 err 字段；输入短码与原因文本，返回拼接串；
// 不校验短码是否在 D02 第 5.2 节表中，调用方负责传入合法短码。
std::string err_code(const char* c, const std::string& r) { return std::string(c) + ": " + r; }
// err_win：在 err_code 结果后追加 win32_desc(e) 的错误描述；输入短码、原因与 Win32 错误码，
// 返回拼接串，供系统 API 失败时的 err 字段使用，无失败分支。
std::string err_win(const char* c, const std::string& r, DWORD e) { return err_code(c, r + " (" + win32_desc(e) + ")"); }
```
条件：见卡头前提；本段另需系统提供 `GetSystemTimePreciseAsFileTime`（Windows 8 及以上，卡头已按 Windows 10 设定 `_WIN32_WINNT`）。
检测/噪声：无独立行为，随主流程（D02 JSON Lines 日志与备份解析）触发；纯内存格式化不产生文件、进程或网络事件。

### 3. UTF-8 校验、文本截断与 D02 JSON Lines 日志

本段提供严格 UTF-8 校验、按字节安全截断、单行化、JSON 字符串转义、日志级别映射与 `emit_log`。配置文本和路径经 `is_valid_utf8` 校验，`emit_log` 把 `msg`/`err` 截断到 256 字节并转义后按固定字段顺序写到 `stderr`；级别低于 `g_log_level` 时直接丢弃，写失败不改变程序退出码。

```cpp
// EtwEventWrite补丁.cpp 第 3/12 段：UTF-8 校验、文本截断与 D02 JSON Lines 日志
// is_valid_utf8：严格校验字节串是否为合法 UTF-8，供配置文本与路径校验使用。
// 输入 s，返回 true 表示全部字节合法；遇到非法首字节、截断序列、非法续字节、过长编码、
// 超 U+10FFFF 或 UTF-16 代理项码点返回 false；BOM 由配置加载单独拒绝。
bool is_valid_utf8(const std::string& s) {  // 拒绝非法序列、代理项、超长编码；BOM 由配置加载单独拒绝
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);  // 按无符号字节读取，避免高位字节被当作负字符
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接前进
        int cont = (c & 0xE0) == 0xC0 ? 1 : ((c & 0xF0) == 0xE0 ? 2 : ((c & 0xF8) == 0xF0 ? 3 : -1));  // 由首字节高位模板判定后续续字节数：2/3/4 字节序列分别需要 1/2/3 个续字节
        if (cont < 0 || i + static_cast<size_t>(cont) >= s.size()) return false;  // 首字节非法或剩余字节不足即判为截断序列
        uint32_t cp = c & (cont == 1 ? 0x1Fu : cont == 2 ? 0x0Fu : 0x07u);  // 按序列长度截取首字节中的有效位作为码点初值
        if ((cont == 1 && cp < 2) || (cont == 3 && cp > 4)) return false;  // 拒绝 C0/C1 与 F5..F7 这类过长编码首字节
        for (int k = 1; k <= cont; ++k) {
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (cc & 0x3Fu);  // 将续字节低 6 位拼入码点
        }
        if ((cont == 2 && cp < 0x800u) || (cont == 3 && cp < 0x10000u) ||  // 拒绝过长编码、超 U+10FFFF 与 UTF-16 代理区码点（U+D800..U+DFFF）
            cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
        i += static_cast<size_t>(cont) + 1;  // 前进一个完整码点的字节数
    } return true;
}
// truncate_utf8：按字节上限 limit 截断文本且不切断 UTF-8 多字节序列；
// 输入 s 与 limit，返回长度 <= limit 的前缀；若截断点落在续字节上则回退到该字符首字节之前，
// 保证 msg/err 截断后仍是合法 UTF-8。
std::string truncate_utf8(const std::string& s, size_t limit) {  // 按字节上限截断且不切断 UTF-8 序列
    if (s.size() <= limit) return s;
    size_t n = limit;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) --n;  // 若 limit 处为续字节（10xxxxxx），逐步回退到该字符首字节之前
    return s.substr(0, n);
}
// one_line：先把 s 截断到 limit 字节，再把换行与回车替换为空格；
// 输入 s/limit，输出可安全写入单行 JSON 日志的文本，不改变退出码。
std::string one_line(const std::string& s, size_t limit) {
    std::string out = truncate_utf8(s, limit);
    for (char& c : out) if (c == '\n' || c == '\r') c = ' ';  // 把 CR/LF 统一替换为空格，破坏多行注入
    return out;
}
// json_escape：按 RFC 8259 把文本转义为 JSON 字符串内容（不含外层引号）；
// 输入任意字节串，输出转义后的字符串；处理引号、反斜杠、退格/换页/换行/回车/制表符与其余 C0 控制字符，
// UTF-8 多字节序列原样保留，无失败分支。
std::string json_escape(const std::string& s) {
    static const char* h = "0123456789abcdef"; std::string out;  // 小写十六进制表用于 \u00xx 控制字符转义
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;  case '\\': out += "\\\\"; break;  // 双引号与反斜杠必须加反斜杠转义
            case '\b': out += "\\b"; break;  case '\f': out += "\\f"; break;  // 退格与换页转义为 \b 与 \f
            case '\n': out += "\\n"; break;  case '\r': out += "\\r"; break;  // 换行与回车转义为 \n 与 \r
            case '\t': out += "\\t"; break;  // 制表符转义为 \t
            default:
                if (c < 0x20) { out += "\\u00"; out += h[c >> 4]; out += h[c & 0x0Fu]; }  // 其余 <0x20 的 C0 控制字符转义为 \u00xx
                else out += static_cast<char>(c);  // 可打印字节与 UTF-8 多字节序列原样保留
        }
    } return out;
}
// level_num：把 D02 日志级别名转换为 0..3 的比较值；输入级别字符串，
// 返回 DEBUG=0、INFO=1、WARN=2、ERROR=3；非法值返回 -1，emit_log 据此丢弃日志、
// run 据此报 E_ARG（退出 1）。
int level_num(const char* s) {  // 日志级别枚举转数字，非法返回 -1
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO"))  return 1;
    if (!std::strcmp(s, "WARN"))  return 2;
    return !std::strcmp(s, "ERROR") ? 3 : -1;
}
// D02 第 4 节：固定字段每行必出，可选字段不适用时省略，不写 null 占位。
// emit_log：按 D02 第 4 节向 stderr 输出一行 JSON Lines；输入 level、event、rc(0..4)、msg、
// 可选 err（非空才写）与可选 bytes（>=0 才写）；无返回值。
// msg/err 先按 kMaxMsgBytes 截断再做 JSON 转义；低于 g_log_level 的日志直接丢弃；
// stderr 写失败不影响程序退出码与业务分支。
void emit_log(const char* level, const std::string& event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_num(level) < g_log_level) return;  // 级别过滤：数值小于当前阈值时不输出
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +  // 按固定字段顺序拼 ts、level、component=etwpatch、event、空 session_id/task_id 与 rc
                       "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + json_escape(truncate_utf8(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(truncate_utf8(err, kMaxMsgBytes)) + "\"";  // 可选 err：非空才追加，同样按 256 字节截断并 JSON 转义
    if (bytes >= 0)   line += ",\"bytes\":" + std::to_string(bytes);  // 可选 bytes：非负才追加，-1 表示本次事件无字节数
    line += "}\n";  // 补右花括号与换行，保证一行一条完整 JSON
    std::fwrite(line.data(), 1, line.size(), stderr); std::fflush(stderr);  // 写 stderr 并立即刷新，便于重定向后实时落盘
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；仅含级别、事件名、短码、字节数与脱敏文本，不写真实地址、凭据或载荷内容。

### 4. 宽字符转换、文件读写与路径校验

本段提供 `utf8_to_wide`、`read_file_bytes`、`write_text_file` 与 `validate_path`，负责 UTF-16 路径转换、带上限的完整文件读写以及 D02 path 约束检查。输入为 UTF-8 路径或宽字符路径，输出为宽字符串、字节向量与 Win32 错误码；打开失败、超上限、短读或短写均返回 `false` 并写入 `winerr`，由调用方按 `E_ARG`/`E_JSON`/`E_PERM`/`E_INTERNAL` 分类。

```cpp
// EtwEventWrite补丁.cpp 第 4/12 段：宽字符转换、文件读写与路径校验
// ---------------- 文件 I/O 与路径校验 ----------------
// utf8_to_wide：使用 MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS) 把 UTF-8 转为 UTF-16；
// 输入 s，输出宽字符串；两次调用分别查询长度与执行转换，
// 空串、非法 UTF-8 或长度不符时返回空 wstring，调用方 validate_path 据此报 E_ARG（退出 1）。
std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);  // 第一次调用查询所需 wchar_t 数量，MB_ERR_INVALID_CHARS 拒绝非法序列
    if (n <= 0) return std::wstring();  // 长度 <=0 说明输入非法或为空，返回空串
    std::wstring w(static_cast<size_t>(n), L'\0');
    return (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n) == n)  // 第二次调用填充缓冲，实写长度不符时返回空串表示失败
           ? w : std::wstring();
}
// read_file_bytes：把宽字符路径指向的文件完整读入 out，大小不得超过 cap。
// 输入 path、输出 out 与 Win32 错误码 winerr、上限 cap；返回 true 表示读满整个文件；
// 打开失败、查询大小失败、超过 cap 或读取中途 0 字节返回 false 并写入 winerr，
// 超大文件统一置 ERROR_FILE_TOO_LARGE，调用方据此分类 E_JSON/E_ARG/E_PERM/E_INTERNAL。
bool read_file_bytes(const std::wstring& path, std::vector<uint8_t>& out, DWORD& winerr, size_t cap) {
    out.clear();  // 先清空输出，避免复用缓冲时残留旧内容
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,  // 只读共享打开，失败时由 GetLastError 记录原因
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || static_cast<uint64_t>(sz.QuadPart) > cap) {  // 拒绝负大小与超过 cap 的文件，防止一次性分配过大内存
        winerr = (sz.QuadPart > 0) ? ERROR_FILE_TOO_LARGE : GetLastError();  // 超过上限统一报 ERROR_FILE_TOO_LARGE，否则保留系统错误码
        CloseHandle(h); return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));  // 按文件大小分配输出缓冲，大小已受 cap 限制
    size_t got = 0;
    while (got < out.size()) {  // 循环读取直到填满文件大小，应对短读
        DWORD chunk = 0;
        if (!ReadFile(h, out.data() + got, static_cast<DWORD>(out.size() - got), &chunk, nullptr) || chunk == 0) {  // ReadFile 失败或返回 0 字节说明提前结束或出错，关闭句柄后返回
            winerr = GetLastError(); CloseHandle(h); return false; }
        got += chunk;  // 累加本次实际读取字节数
    }
    CloseHandle(h); return true;  // 全部读满，关闭句柄后返回成功
}
// write_text_file：以 CREATE_ALWAYS 覆盖写入文本到 path，供补丁前保存原字节备份。
// 输入 path/text 与输出 winerr；返回 true 表示全部字节写入且句柄关闭成功；
// 打开、写入或 CloseHandle 失败返回 false 并保留 GetLastError，
// 调用方在改内存前据此按 E_PERM(4)/E_INTERNAL(2) 退出，避免无恢复源。
bool write_text_file(const std::wstring& path, const std::string& text, DWORD& winerr) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS,  // 覆盖创建备份文件；若已存在旧备份会被截断重写
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winerr = GetLastError(); return false; }
    size_t put = 0; bool ok = true;
    while (put < text.size()) {  // 循环写入直到文本全部落盘，防止短写
        DWORD wrote = 0;
        if (!WriteFile(h, text.data() + put, static_cast<DWORD>(text.size() - put), &wrote, nullptr) || wrote == 0) {  // 写失败或写 0 字节时记录错误码并跳出循环
            winerr = GetLastError(); ok = false; break; }
        put += wrote;  // 累加本次实际写入字节数
    }
    if (!CloseHandle(h) && ok) { winerr = GetLastError(); ok = false; }  // 关闭句柄时检查错误，确保备份数据完整落盘
    return ok;
}
// validate_path：按 D02 path 约束校验配置与备份路径并转换为 UTF-16。
// 输入 s，输出 wide；要求非空、<=260 字节、无 NUL、合法 UTF-8 且各路径段不为 ".."；
// 返回 true 表示校验与转换均通过；任一条件不满足返回 false，由 run 报 E_ARG（退出 1）。
bool validate_path(const std::string& s, std::wstring& wide) {  // D02 path：非空、<=260、UTF-8、无 ".."
    if (s.empty() || s.size() > kMaxPathChars || s.find('\0') != std::string::npos || !is_valid_utf8(s))  // 拒绝空串、超长、内嵌 NUL 与非法 UTF-8
        return false;
    size_t start = 0;
    while (start < s.size()) {  // 按 \ 或 / 分段检查，避免目录穿越
        size_t end = s.find_first_of("\\/", start);
        if (s.substr(start, end == std::string::npos ? std::string::npos : end - start) == "..") return false;  // 任一段等于 ".." 即拒绝，阻断相对父目录跳转
        if (end == std::string::npos) break;  // 已到最后一段则结束扫描
        start = end + 1;
    }
    wide = utf8_to_wide(s); return !wide.empty();  // 最终要求转换为非空 UTF-16 路径
}
```
条件：见卡头前提；本段另需进程对配置、备份文件所在目录具有相应读写权限，且路径已按 D02 约束（非空、<=260 字符、UTF-8、无 `..`）。
检测/噪声：读取配置与写入备份属于本机文件操作，可被文件审计或 EDR 文件遥测记录；不创建进程、不建立网络连接，备份内容只含十六进制字节与页保护信息。

### 5. JsonParser 构造与顶层对象解析

本段定义最小严格 JSON 对象解析器 `JsonParser` 的 public 接口与 `parse` 主循环，只提取 `log_level` 字符串并对未知字段计数。输入为已通过 UTF-8 与 BOM 检查的配置文本，输出写入 `level`/`unknown`；空文件、顶层非对象、重复键、缺冒号/逗号、值非法或尾随内容均返回 `false` 并给出 `why`，由 `run` 统一归 `E_JSON`（退出 3）。

```cpp
// EtwEventWrite补丁.cpp 第 5/12 段：JsonParser 构造与顶层对象解析
// ---------------- 最小 JSON 解析器（仅取 log_level，未知字段跳过并计数） ----------------
// D02 要求拒绝：BOM、非 UTF-8、重复键、语法错误、顶层非对象、空文件、超 1 MiB、尾随内容。
// JsonParser：单遍递归下降的 RFC 8259 子集解析器，仅提取 log_level 字符串并对未知字段计数。
// 构造时传入完整配置文本与输出引用 level/unknown；parse(why) 返回 true 表示语法合法，
// 顶层非对象、空文件、重复键、语法错误或尾随内容返回 false 并写入 why，由 run 归 E_JSON(3)。
// 嵌套深度受 kMaxJsonDepth 限制，避免深层嵌套导致栈溢出。
class JsonParser {
public:
    // 构造函数：保存输入文本与输出引用，不复制文本；调用期间 text 必须保持有效。
    JsonParser(const std::string& s, std::string& level, int& unknown)
        : s_(s), level_(level), unknown_(unknown) {}
    // parse：解析顶层 JSON 对象并把 log_level 值写入 level_、未知字段数累加到 unknown_。
    // 输入为构造时保存的文本，输出 why 为首个人类可读错误原因；返回 true 表示对象闭合且无尾随内容，
    // 重复键、冒号/逗号缺失、字段值非法均返回 false，由调用方按 E_JSON 退出 3。
    bool parse(std::string& why) {
        skip_ws();
        if (pos_ >= s_.size()) { why = "empty file"; return false; }  // 空文件按 E_JSON 拒绝
        if (s_[pos_] != '{') { why = "top-level is not an object"; return false; }  // D02 要求顶层必须是对象
        ++pos_; skip_ws();  // 跳过左花括号及其后空白
        if (pos_ < s_.size() && s_[pos_] == '}') ++pos_;  // 允许空对象 {}
        else for (;;) {
            skip_ws(); std::string key;  // 读取下一个顶层键名
            if (!parse_string(key)) { why = "invalid object key"; return false; }  // 键必须是合法 JSON 字符串
            if (std::find(keys_.begin(), keys_.end(), key) != keys_.end()) { why = "duplicate key"; return false; }  // 重复键检查：D02 要求拒绝，避免配置二义性
            keys_.push_back(key); skip_ws();  // 登记已见键并跳过冒号前空白
            if (pos_ >= s_.size() || s_[pos_] != ':') { why = "missing colon"; return false; }  // 键后必须是冒号
            ++pos_; skip_ws();  // 跳过冒号与值前空白
            if (key == "log_level") {  // 仅 log_level 为关注字段，其值必须是字符串
                if (!parse_string(level_)) { why = "log_level must be a string"; return false; }  // log_level 类型不符按 E_JSON 拒绝
            } else { ++unknown_; if (!skip_value(1)) { why = "invalid value"; return false; } }  // 未知字段只计数（日志仅报数量），同时仍需通过 JSON 语法校验
            skip_ws();  // 跳过值后空白
            if (pos_ >= s_.size()) { why = "unterminated object"; return false; }  // 对象未闭合即文本结束
            if (s_[pos_] == ',') { ++pos_; continue; }  // 逗号继续读取下一个成员
            if (s_[pos_] == '}') { ++pos_; break; }  // 右花括号结束顶层对象
            why = "expected comma or closing brace"; return false;  // 既非逗号也非右花括号即语法错误
        }
        skip_ws();  // 跳过对象结束后的空白
        if (pos_ != s_.size()) { why = "trailing content"; return false; }  // 对象结束后只允许空白，其余内容视为尾随内容
        return true;
    }
```
条件：见卡头前提；本段另需输入文本已由 `run` 限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；内存解析不产生文件或进程事件。

### 6. JsonParser 私有工具与字符串/转义解析

本段包含 `JsonParser` 的私有成员及 `skip_ws`、`append_utf8`、`parse_hex4`、`parse_string` 四个辅助函数，服务于顶层对象的字符串与转义解析。成员保存输入文本引用、输出引用、已见键表与当前位置；`append_utf8` 把 `\\uXXXX` 解码出的码点编码回 UTF-8，`parse_string` 按 RFC 8259 解码简单转义与代理对，未闭合引号、未转义控制字符、非法转义或孤立代理项均返回 `false`，由上层归 `E_JSON`（退出 3）。

```cpp
// EtwEventWrite补丁.cpp 第 6/12 段：JsonParser 私有工具与字符串/转义解析
// 私有成员与方法：输入文本引用、输出引用、已见键表与当前解析位置。
private:
    const std::string& s_; std::string& level_; int& unknown_;  // s_ 为外部文本引用，level_/unknown_ 为解析结果输出引用
    std::vector<std::string> keys_; size_t pos_ = 0;  // keys_ 记录已出现的顶层键用于重复检测；pos_ 为当前扫描位置
    // skip_ws：跳过 RFC 8259 允许的四种空白（空格、制表、回车、换行）；无返回值。
    void skip_ws() { while (pos_ < s_.size() &&
        (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }  // 仅跳过空格、制表、回车、换行，不修改其他字符
    // append_utf8：把 \uXXXX 解码出的单个 Unicode 码点编码回 UTF-8 并追加到 o；
    // 输入 o 与码点 cp（调用方已保证在 0..0x10FFFF 且不在代理区），按范围选 1/2/3/4 字节模板，无失败分支。
    static void append_utf8(std::string& o, uint32_t cp) {  // 码点转 UTF-8 字节序列
        if (cp < 0x80u) o += static_cast<char>(cp);  // 1 字节：0x00..0x7F 原样写入
        else if (cp < 0x800u) { o += static_cast<char>(0xC0u | (cp >> 6)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }  // 2 字节：0x80..0x7FF，起始位 0xC0 加一个 0x80 续字节
        else if (cp < 0x10000u) { o += static_cast<char>(0xE0u | (cp >> 12));  // 3 字节：0x800..0xFFFF，起始位 0xE0 加两个续字节
            o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else { o += static_cast<char>(0xF0u | (cp >> 18)); o += static_cast<char>(0x80u | ((cp >> 12) & 0x3Fu));  // 4 字节：0x10000..0x10FFFF，起始位 0xF0 加三个续字节
            o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
    }
    // parse_hex4：从当前位置读取 4 位十六进制数字并写入 cp；输入/输出 cp 与文本位置 pos_；
    // 剩余不足 4 位或出现非法字符返回 false（可能已部分前移 pos_），调用方随后按语法错误终止。
    bool parse_hex4(uint32_t& cp) {  // 解析 \uXXXX 四位十六进制
        if (pos_ + 4 > s_.size()) return false;  // 不足 4 位直接失败，不越界读取
        cp = 0;  // 初始化码元值
        for (int i = 0; i < 4; ++i) { int v = hex_val(s_[pos_++]); if (v < 0) return false; cp = (cp << 4) | static_cast<uint32_t>(v); }  // 逐位转换并左移 4 位拼入
        return true;  // 4 位全部合法
    }
    // parse_string：解析一个 JSON 字符串（当前位置应为双引号），解码转义序列后写入 out。
    // 返回 true 表示遇到闭合引号；未闭合、未转义控制字符、非法转义、孤立代理项或缺失低位代理返回 false。
    // 支持 \uD800..\uDBFF 紧跟 \uDC00..\uDFFF 的代理对并合并为补充平面码点。
    bool parse_string(std::string& out) {
        if (pos_ >= s_.size() || s_[pos_] != '"') return false;  // 起始位置必须是双引号
        ++pos_; out.clear();  // 消费起始引号并清空输出
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);  // 取当前字节并前移解析位置
            if (c == '"') return true;  // 未转义双引号结束字符串
            if (c < 0x20) return false;                // RFC 8259：控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }  // 普通字节（含 UTF-8 多字节序列）原样追加
            if (pos_ >= s_.size()) return false;  // 反斜杠后必须还有转义字符
            char e = s_[pos_++];  // 读取转义类型字符
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break;  // 简单单字符转义：引号、反斜杠与斜杠
                case 'b': out += '\b'; break; case 'f': out += '\f'; break; case 'n': out += '\n'; break;  // b/f/n/r/t 分别转为退格、换页、换行、回车与制表符
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    uint32_t cp = 0, lo = 0;  // 先读取 \uXXXX 的 4 位十六进制码元
                    if (!parse_hex4(cp)) return false;  // 4 位十六进制非法时返回失败
                    if (cp >= 0xD800u && cp <= 0xDBFFu) {  // 高代理项必须紧跟低代理项
                        if (pos_ + 2 > s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') return false;  // 检查低位代理的 \u 前缀是否完整
                        pos_ += 2;  // 跳过反斜杠与 u，准备读取低代理
                        if (!parse_hex4(lo) || lo < 0xDC00u || lo > 0xDFFFu) return false;  // 低位代理必须在 DC00..DFFF 范围内
                        cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);  // 合并代理对：0x10000 + ((高-0xD800)<<10) + (低-0xDC00)
                    } else if (cp >= 0xDC00u && cp <= 0xDFFFu) return false;  // 孤立低代理非法
                    append_utf8(out, cp); break;  // 将码点编码为 UTF-8 追加到输出
                }
                default: return false;  // 未知转义字符非法
            }
        }
        return false;  // 扫描到文本末尾仍未遇到闭合引号
    }
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；不产生文件、进程或网络事件。

### 7. JsonParser 值跳过、数字与字面量词法校验

本段实现 `skip_digits` 与 `skip_value`，对非 `log_level` 字段的合法 JSON 值（字符串、对象、数组、数字、`true`/`false`/`null`）做语法校验并跳过，不构造值树。输入为当前解析位置与递归深度，返回 `true` 表示值语法合法；深度超过 `kMaxJsonDepth`、字符串非法、括号未闭合、数字格式不符或字面量未知均返回 `false`，由 `parse` 归 `E_JSON`（退出 3）。

```cpp
// EtwEventWrite补丁.cpp 第 7/12 段：JsonParser 值跳过、数字与字面量词法校验
    // skip_digits：跳过连续十进制数字；输入位置由 pos_ 维护，返回 true（仅作语法跳过，不转换数值）。
    bool skip_digits() { while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_; return true; }
    // skip_value：跳过未使用字段的合法 JSON 值（字符串/对象/数组/数字/true/false/null）。
    // 输入 depth 用于限制同类型递归嵌套不超过 kMaxJsonDepth；返回 true 表示值语法合法，
    // 超深度、缺值、字符串非法、括号未闭合或字面量/数字不符返回 false。
    bool skip_value(int depth) {  // 跳过未使用字段的合法 JSON 值（含对象/数组/数字/字面量）
        if (depth > kMaxJsonDepth || pos_ >= s_.size()) return false;  // 深度上限与文本耗尽检查，防御深层嵌套导致栈溢出
        char c = s_[pos_]; std::string tmp;  // 缓存当前字符并准备一个丢弃字符串内容的临时缓冲
        if (c == '"') return parse_string(tmp);  // 字符串值直接交由 parse_string 校验并丢弃内容
        if (c == '{' || c == '[') {  // 对象或数组：按同类型括号配对递归跳过，字符串内部交给 parse_string
            bool obj = (c == '{'); char close = obj ? '}' : ']'; ++pos_; skip_ws();  // 记录容器类型与匹配闭合符，消费起始符并跳过空白
            if (pos_ < s_.size() && s_[pos_] == close) { ++pos_; return true; }  // 空对象/空数组直接闭合
            for (;;) {  // 逐个容器成员扫描
                skip_ws();  // 跳过成员前空白
                if (obj) {  // 对象成员必须先有字符串键
                    if (!parse_string(tmp)) return false; skip_ws();  // 解析键名并跳过冒号前空白
                    if (pos_ >= s_.size() || s_[pos_] != ':') return false;  // 键后必须是冒号
                    ++pos_; skip_ws();  // 消费冒号并跳过值前空白
                }
                if (!skip_value(depth + 1)) return false;  // 递归跳过成员值，深度加一
                skip_ws();  // 跳过成员值后空白
                if (pos_ >= s_.size()) return false;  // 容器未闭合即文本结束
                if (s_[pos_] == ',') { ++pos_; continue; }  // 逗号继续下一个成员
                if (s_[pos_] == close) { ++pos_; return true; }  // 匹配闭合符结束当前容器
                return false;
            }
        }
        if (s_.compare(pos_, 4, "true") == 0)  { pos_ += 4; return true; }  // true 字面量前缀匹配并整体前移
        if (s_.compare(pos_, 5, "false") == 0) { pos_ += 5; return true; }  // false 字面量前缀匹配并整体前移
        if (s_.compare(pos_, 4, "null") == 0)  { pos_ += 4; return true; }  // null 字面量前缀匹配并整体前移
        if (c == '-' || (c >= '0' && c <= '9')) {  // 严格 JSON 数字语法
            if (c == '-') ++pos_;  // 可选负号
            if (pos_ >= s_.size()) return false;  // 负号后必须有数字
            if (s_[pos_] == '0') ++pos_;  // 整数部分只允许单个 0
            else if (s_[pos_] >= '1' && s_[pos_] <= '9') skip_digits();  // 或以 1-9 开头后跟任意位数字
            else return false;  // 其他情况（如前导 0 或多位 0 开头）非法
            if (pos_ < s_.size() && s_[pos_] == '.') {  // 可选小数部分
                ++pos_;  // 小数点后必须至少一位数字
                if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;
                skip_digits();  // 跳过小数位数字
            }
            if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {  // 可选指数部分（e 或 E）
                ++pos_;
                if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;  // 指数符号后可有可选正负号
                if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return false;  // 指数部分必须至少一位数字
                skip_digits();
            }  // 跳过指数位数字
            return true;  // 数字词法合法
        }
        return false;  // 以上均不匹配即非法 JSON 值
    }
// JsonParser 定义结束；后续配置合并直接使用解析出的 level 与 unknown。
};
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；不产生文件、进程或网络事件。

### 8. 运行选项、目标结构与 ntdll 导出及页基线定位

本段定义 `Options`、`NtdllTarget`、权限错误分类与 `resolve_target`。`resolve_target` 依次核对已加载 `ntdll.dll` 来自 System32、`EtwEventWrite` 导出地址归属该模块、所在区域为已提交的可执行 `MEM_IMAGE` 且剩余不少于 3 字节，随后保存基线保护、RVA 与入口原 3 字节；失败时写 `module.reject`/`export.reject`/`query.reject` 并返回 2（`E_INTERNAL`）或 3（`E_VERIFY`）。

```cpp
// EtwEventWrite补丁.cpp 第 8/12 段：运行选项、目标结构与 ntdll 导出及页基线定位
// ---------------- 配置、模块定位与安全前置核对 ----------------
// Options：四层配置合并后的运行选项。默认值来自编译期宏与 kDefaultBackup；
// selftest/restore 为互斥模式开关，config_explicit/log_level_cli 记录是否由命令行或 CSKF_CONFIG 显式指定，
// 决定配置入口失败是否可忽略以及命令行是否覆盖环境变量与 JSON。
struct Options {
    std::string config = CSKF_CONFIG_DEFAULT, log_level = CSKF_LOG_LEVEL_DEFAULT,  // config/log_level/backup 的初值来自编译期宏与默认备份路径
                backup = kDefaultBackup;
    bool selftest = false, restore = false, config_explicit = false, log_level_cli = false;  // 模式开关与显式来源标记，用于决定优先级与冲突检查
};
// get_env_nonempty：读取环境变量到 out；输入变量名，返回 true 表示变量存在且非空；
// 未设置或空串返回 false（空环境变量不覆盖下层配置），保留原始值供后续校验。
bool get_env_nonempty(const char* name, std::string& out) {
    const char* v = std::getenv(name); if (!v || !*v) return false;  // 读取当前进程环境变量
    out = v; return true;  // 空串按未设置处理，不覆盖下层配置
}
// NtdllTarget：已定位的 ntdll 目标信息。hNtdll 为模块句柄，proc 为导出入口地址，
// sys_path 为 System32 下 ntdll.dll 的完整路径，rva 为导出相对虚拟地址，
// baseline 为 VirtualQuery 取得的基线页保护，orig 保存入口原 3 字节用于恢复与回滚。
struct NtdllTarget {
    HMODULE hNtdll = nullptr; FARPROC proc = nullptr;  // 模块句柄、导出地址与预期的 System32 路径
    std::wstring sys_path; DWORD rva = 0, baseline = 0; uint8_t orig[kPatchLen]{};  // 导出 RVA、基线保护与入口原字节缓存
};
// protect_rc / protect_short：把 VirtualProtect 的 Win32 错误码归类为 D02 退出码；
// ERROR_ACCESS_DENIED 与 ERROR_NOACCESS 归 4（E_PERM），其余归 2（E_INTERNAL），
// 供权限类失败与内部错误统一选择短码。
DWORD protect_rc(DWORD e) { return (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS) ? 4 : 2; }  // 拒绝访问或不可访问归 4/E_PERM，其余归 2/E_INTERNAL
const char* protect_short(DWORD e) { return protect_rc(e) == 4 ? "E_PERM" : "E_INTERNAL"; }  // 按退出码选择 D02 错误短码
// 核对：System32 路径、导出地址归属 ntdll、MEM_COMMIT/MEM_IMAGE 可执行页且剩余 >= 3 字节。
// resolve_target：定位并安全校验当前进程内的 ntdll!EtwEventWrite 目标。
// 输入/输出 t（模块、导出、路径、RVA、基线保护与原字节），输出 winerr/rc/err；
// 返回 true 表示模块来自 System32、导出地址归属 ntdll、所在区域为提交的可执行 MEM_IMAGE 且剩余 >=3 字节；
// 失败时写 ERROR 日志（module.reject/export.reject/query.reject）并设置 rc=2 或 3，由调用方直接返回。
bool resolve_target(NtdllTarget& t, DWORD& winerr, int& rc, std::string& err) {
    // 统一失败出口：rc=2/3，短码 E_INTERNAL/E_VERIFY，事件名与说明按调用点传入。
    // fail lambda：统一失败出口，按 r 设置 winerr/rc/err 并写 ERROR 日志（r=2 用 E_INTERNAL，否则 E_VERIFY）；
    // 返回 false 供调用方直接 return。
    auto fail = [&](int r, const char* ev, const std::string& m, DWORD e) -> bool {
        winerr = e; rc = r;
        err = (r == 2) ? err_win("E_INTERNAL", m, e) : err_code("E_VERIFY", m);
        emit_log("ERROR", ev, rc, m, err); return false;
    };
    t.hNtdll = GetModuleHandleW(kNtdllName);  // 不增加引用计数；ntdll 在进程加载时必然存在
    if (!t.hNtdll) return fail(2, "module.reject", "GetModuleHandleW(ntdll.dll)", GetLastError());  // 模块句柄为空归 E_INTERNAL(2)
    wchar_t sysdir[MAX_PATH]{}, actual[MAX_PATH]{};  // 定长缓冲接收系统目录与模块实际加载路径
    UINT n = GetSystemDirectoryW(sysdir, MAX_PATH);  // 取得 System32 目录用于路径护栏
    if (n == 0 || n >= MAX_PATH) return fail(2, "module.reject", "GetSystemDirectoryW", GetLastError());  // 目录查询失败或截断归 E_INTERNAL(2)
    t.sys_path = std::wstring(sysdir) + L"\\ntdll.dll";  // 拼接预期的 System32\ntdll.dll 完整路径
    if (!GetModuleFileNameW(t.hNtdll, actual, MAX_PATH))  // 读取当前已加载模块的实际文件路径
        return fail(2, "module.reject", "GetModuleFileNameW", GetLastError());
    // 防 DLL 搜索顺序劫持：必须为 System32 下的 ntdll.dll（64 位进程不会加载 SysWOW64 版本）
    if (_wcsicmp(actual, t.sys_path.c_str()) != 0)  // 防 DLL 搜索顺序劫持：必须为 System32 下的 64 位 ntdll.dll
        return fail(3, "module.reject", "loaded ntdll.dll is not in System32", 0);  // 路径不匹配归 E_VERIFY(3)，拒绝后续写入
    emit_log("INFO", "module.loaded", 0, "ntdll.dll loaded from System32");  // 通过 System32 校验后记录 module.loaded
    t.proc = GetProcAddress(t.hNtdll, kExportName);  // 按导出名解析 EtwEventWrite；失败归 E_INTERNAL(2)
    if (!t.proc) return fail(2, "export.reject", "GetProcAddress(EtwEventWrite)", GetLastError());
    // 若导出地址被 IAT/Detour 重定向，GetModuleHandleExW 得到的拥有者不是 hNtdll
    HMODULE owner = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |  // 不增加模块引用计数，仅取地址拥有者句柄
                            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCWSTR>(t.proc), &owner) || owner != t.hNtdll)  // 拥有者不等于 hNtdll 即归 E_VERIFY(3) 拒绝
        return fail(3, "export.reject", "EtwEventWrite address does not belong to ntdll.dll", 0);
    MEMORY_BASIC_INFORMATION mbi{};  // 查询导出地址所在内存区域的基址、类型与保护
    if (VirtualQuery(reinterpret_cast<LPCVOID>(t.proc), &mbi, sizeof(mbi)) != sizeof(mbi))  // 返回长度不足说明查询失败
        return fail(2, "query.reject", "VirtualQuery(EtwEventWrite)", GetLastError());
    const DWORD exec_ok = PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY | PAGE_EXECUTE;  // 允许的可执行保护组合，用于核对 .text 页基线
    uintptr_t base = reinterpret_cast<uintptr_t>(mbi.BaseAddress), entry = reinterpret_cast<uintptr_t>(t.proc);  // 把区域基址与导出入口转为整数做范围判断
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE ||  // 必须为已提交 MEM_IMAGE、分配基址等于 hNtdll、含可执行位且区域内剩余 >=3 字节
        mbi.AllocationBase != reinterpret_cast<void*>(t.hNtdll) || (mbi.Protect & exec_ok) == 0 ||
        entry < base || entry - base + kPatchLen > mbi.RegionSize)
        return fail(3, "query.reject", "entry region is not a committed executable ntdll MEM_IMAGE page", 0);  // 区域类型或剩余长度不符归 E_VERIFY(3)
    t.baseline = mbi.Protect;  // 恢复页保护时使用 VirtualQuery 基线
    t.rva = static_cast<DWORD>(entry - reinterpret_cast<uintptr_t>(t.hNtdll));  // 计算导出相对模块基址的 RVA，后续写入备份文件
    // EtwEventWrite 内部 prologue/转发随构建变化且本卡未反汇编；先读原字节并与磁盘导出对照。
    std::memcpy(t.orig, t.proc, kPatchLen);  // 直接复制入口原 3 字节，供备份、恢复与失败回滚使用
    emit_log("INFO", "export.resolved", 0, "EtwEventWrite resolved rva=" + hex_dw(t.rva));  // 记录 RVA 便于与磁盘 PE 导出表核对
    emit_log("INFO", "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=" + hex_dw(t.baseline) +  // 记录区域类型与基线保护，供检测侧对照
             " RegionSize=" + hex_dw(static_cast<unsigned long>(mbi.RegionSize)));
    return true;
}
```
条件：见卡头前提；本段另需进程已加载 System32 下的 64 位 `ntdll.dll`（Windows 默认状态）且导出未被 Detour/IAT 重定向到其它模块。
检测/噪声：`GetModuleHandleW`/`GetProcAddress`/`VirtualQuery` 属正常进程加载常见查询，不单独对应补丁行为；`module.reject`/`export.reject`/`query.reject` 为本程序自产 ERROR 日志。

### 9. RVA 转换与磁盘 ntdll.dll PE 导出表原字节读取

本段实现 `rva_to_file_off` 与 `read_disk_export3`，不固定 RVA，而是先把磁盘 `ntdll.dll` 中的 RVA 映射为文件偏移与可读长度，再解析 DOS/NT 头、导出目录与名称/函数/序号三表，按名定位 `EtwEventWrite` 并读取入口 3 字节。输入为磁盘路径，输出 `out[kPatchLen]` 与失败原因 `why`；读取失败、非 AMD64 PE32+、导出表缺失/未映射、序号越界、转发导出或符号未找到均返回 `false`，仅用于内存对照与 `--restore` 无备份时的兜底。

```cpp
// EtwEventWrite补丁.cpp 第 9/12 段：RVA 转换与磁盘 ntdll.dll PE 导出表原字节读取
// ---------------- 磁盘 ntdll.dll PE 导出表解析（不固定 RVA，按导出名定位） ----------------
// rva_to_file_off：把磁盘 ntdll.dll 内的 RVA 转换为文件偏移与可用连续字节数。
// 输入 PE 字节缓冲 d/size、NT 头 nt、RVA；输出 off 与 avail；返回 true 表示映射有效。
// RVA 落在头内直接线性映射；否则遍历节表定位所在节，落在未初始化数据或超出文件长度返回 false。
bool rva_to_file_off(const uint8_t* d, size_t sz, const IMAGE_NT_HEADERS64& nt, DWORD rva,
                     size_t& off, size_t& avail) {
    DWORD oh = nt.OptionalHeader.SizeOfHeaders;  // 头部 RVA 与文件偏移一一对应
    if (rva < oh) { off = rva; avail = oh - rva; return off < sz; }  // 头内映射时 avail 为头部剩余字节数，并确认偏移在文件范围内
    const IMAGE_SECTION_HEADER* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(  // 节表紧随可选头之后
        reinterpret_cast<const uint8_t*>(&nt.OptionalHeader) + nt.FileHeader.SizeOfOptionalHeader);
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {  // 逐节查找包含目标 RVA 的节
        uint64_t va = sec[i].VirtualAddress;  // 节起始 RVA 与内存跨度
        uint64_t span = std::max<uint64_t>(sec[i].VirtualSize, sec[i].SizeOfRawData);  // 节内存跨度取 VirtualSize 与 SizeOfRawData 的较大者
        if (rva >= va && rva < va + span) {  // 定位 RVA 所在节
            uint64_t delta = static_cast<uint64_t>(rva) - va;  // 计算 RVA 相对节起始的偏移
            if (delta >= sec[i].SizeOfRawData) return false;  // 落在未初始化的 .bss 区
            uint64_t fo = static_cast<uint64_t>(sec[i].PointerToRawData) + delta;  // 文件偏移 = 节原始文件偏移 + 节内偏移
            if (fo >= sz) return false;  // 文件偏移越过缓冲末尾即拒绝
            off = static_cast<size_t>(fo);  // 输出转换后的文件偏移
            avail = static_cast<size_t>(std::min<uint64_t>(sec[i].SizeOfRawData - delta, sz - fo));  // avail 取节内剩余原始数据与文件剩余字节的较小值，防止后续越界读
            return true;
        }
    }
    return false;  // 未找到包含该 RVA 的节
}
// read_disk_export3：从磁盘 System32\ntdll.dll 的 PE 导出表按名定位 EtwEventWrite 并读取入口 3 字节。
// 输入 path，输出 out[kPatchLen] 与失败原因 why；返回 true 表示找到且读出 3 字节；
// 文件读取失败、DOS/NT 头非法、非 AMD64 PE32+、导出表缺失/未映射、序号越界、转发导出或未找到符号均返回 false。
// 仅用于内存入口对照与 --restore 无备份时的兜底，不固定 RVA。
bool read_disk_export3(const std::wstring& path, uint8_t out[kPatchLen], std::string& why) {
    std::vector<uint8_t> d; DWORD winerr = 0;  // 初始化字节缓冲与 Win32 错误码
    if (!read_file_bytes(path, d, winerr, kMaxNtdllBytes)) {  // 限制磁盘 ntdll 读取上限 64 MiB
        why = "read ntdll.dll failed (" + win32_desc(winerr) + ")"; return false; }
    if (d.size() < sizeof(IMAGE_DOS_HEADER)) { why = "file too small for DOS header"; return false; }  // 文件至少容纳完整 DOS 头
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(d.data());  // 按 DOS 头解释文件起始字节
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }  // 校验 MZ 签名
    size_t pe_off = static_cast<size_t>(dos->e_lfanew);  // e_lfanew 为 NT 头相对文件偏移
    if (dos->e_lfanew < 0 || pe_off + sizeof(IMAGE_NT_HEADERS64) > d.size()) { why = "PE header out of bounds"; return false; }  // 拒绝负值或 NT 头越界
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(d.data() + pe_off);  // 按文件偏移解释 NT 头
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||  // 校验 PE 签名、PE32+ Magic 与 AMD64 机器类型
        nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "not a PE32+ x64 image"; return false; }
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) { why = "no export directory"; return false; }  // 必须存在导出数据目录
    const IMAGE_DATA_DIRECTORY& ed = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];  // 取导出目录的 RVA 与大小
    if (ed.VirtualAddress == 0 || ed.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) { why = "empty export directory"; return false; }  // 导出目录不能为空且至少容纳 IMAGE_EXPORT_DIRECTORY
    size_t eoff = 0, eavail = 0;  // 用于接收导出目录映射结果
    if (!rva_to_file_off(d.data(), d.size(), *nt, ed.VirtualAddress, eoff, eavail) ||  // 将导出目录 RVA 映射为文件偏移并确认可读长度
        eavail < sizeof(IMAGE_EXPORT_DIRECTORY)) { why = "export directory RVA unmapped"; return false; }
    const IMAGE_EXPORT_DIRECTORY* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(d.data() + eoff);  // 按文件偏移解释导出目录结构
    if (!exp->NumberOfNames || !exp->NumberOfFunctions || !exp->AddressOfNames ||  // 名称表、函数表与序号表三者均须非空
        !exp->AddressOfFunctions || !exp->AddressOfNameOrdinals) { why = "export tables empty"; return false; }
    size_t noff = 0, navail = 0, aoff = 0, aavail = 0, ooff = 0, oavail = 0;  // 保存三个导出数组映射后的偏移与可用长度
    const DWORD nbytes = exp->NumberOfNames * sizeof(DWORD), fbytes = exp->NumberOfFunctions * sizeof(DWORD);  // 名称表与函数表为 DWORD 数组，名称表与序号表按名称数等长
    if (!rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfNames, noff, navail) || navail < nbytes ||  // 把名称 RVA 数组映射到文件并校验字节数
        !rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfFunctions, aoff, aavail) || aavail < fbytes ||  // 把函数 RVA 数组映射到文件并校验字节数
        !rva_to_file_off(d.data(), d.size(), *nt, exp->AddressOfNameOrdinals, ooff, oavail) || oavail < nbytes) {  // 把序号数组映射到文件并校验字节数
        why = "export arrays unmapped"; return false; }
    const DWORD* names = reinterpret_cast<const DWORD*>(d.data() + noff);  // 分别指向导出名 RVA 数组、函数 RVA 数组与名称对应序号数组
    const DWORD* funcs = reinterpret_cast<const DWORD*>(d.data() + aoff);
    const WORD* ordinals = reinterpret_cast<const WORD*>(d.data() + ooff);
    for (DWORD i = 0; i < exp->NumberOfNames; ++i) {  // 逐个导出名查找目标符号
        size_t soff = 0, savail = 0;  // 接收单个导出名字符串的映射结果
        if (!rva_to_file_off(d.data(), d.size(), *nt, names[i], soff, savail)) continue;  // 名称字符串 RVA 无法映射时跳过该项
        const char* name = reinterpret_cast<const char*>(d.data() + soff);  // 按文件偏移解释名称字符串
        size_t maxlen = std::min<size_t>(savail, 128);  // 名称读取长度受可用字节与 128 字节上限约束，避免越界
        if (std::strnlen(name, maxlen) == maxlen || std::strcmp(name, kExportName) != 0) continue;  // 字符串被截断或名称不等于 EtwEventWrite 时继续查找
        WORD ord = ordinals[i];  // 通过序号索引定位函数 RVA
        if (ord >= exp->NumberOfFunctions) { why = "export ordinal out of range"; return false; }  // 序号越界说明导出表结构损坏
        DWORD frva = funcs[ord];  // 取函数在映像内的 RVA
        if (frva >= ed.VirtualAddress && frva < ed.VirtualAddress + ed.Size) { why = "export is forwarded"; return false; }  // 转发导出指向其他 DLL，不能作为本模块入口原字节
        size_t foff = 0, favail = 0;  // 接收函数入口映射结果
        if (!rva_to_file_off(d.data(), d.size(), *nt, frva, foff, favail) || favail < kPatchLen) {  // 函数 RVA 必须映射到文件且至少可读 3 字节
            why = "function RVA unmapped"; return false;
        }
        std::memcpy(out, d.data() + foff, kPatchLen); return true;  // 读出磁盘原 3 字节并返回成功
    }
    why = std::string(kExportName) + " not found in disk export table"; return false;  // 导出表中不存在 EtwEventWrite
}
```
条件：见卡头前提；本段另需 `resolve_target` 已确认 System32 路径且 `t.sys_path` 指向的磁盘文件可读（不超过 64 MiB）。
检测/噪声：读取 System32 `ntdll.dll` 属于本地只读文件访问，可被文件审计记录；不修改磁盘映像，不产生进程或网络事件。

### 10. 改保护、写字节、刷新与失败回滚的原子化写入

本段实现 `apply_bytes`，把目标页临时改为 `PAGE_EXECUTE_READWRITE` 后逐字节写入 `wanted`（每字节加内存屏障），调用 `FlushInstructionCache` 并恢复基线保护，最后回读校验；失败时用 `rollback_bytes` 写回并恢复保护。输入含目标地址、期望/回滚字节、长度、基线与阶段名，输出 `winerr`/`rc`/`err`；成功返回 `true` 并记 `<phase>.applied`，任一失败自行回滚、记 `patch.rollback` 并按 D02 返回 2/3/4。

```cpp
// EtwEventWrite补丁.cpp 第 10/12 段：改保护、写字节、刷新与失败回滚的原子化写入
// ---------------- 改保护、写字节、刷指令缓存、恢复保护与失败回滚 ----------------
// wanted：期望字节；rollback_bytes：本步中途失败时写回的字节（补丁模式=原字节，恢复模式=补丁字节）。
// 失败时本函数自行回滚字节与保护，并通过 rc/err/winerr 返回 D02 分类。
// apply_bytes：临时把入口所在页改为 PAGE_EXECUTE_READWRITE，逐字节写入 wanted，刷新指令缓存，
// 恢复 baseline 页保护并回读验证；写入失败或回读不符时用 rollback_bytes 写回并恢复保护。
// 输入 addr、wanted、rollback_bytes、len、baseline 与输出 winerr/rc/err，phase 用于事件名前缀；
// 返回 true 表示写入与保护恢复均成功（记 <phase>.applied），任一失败自行回滚并记 patch.rollback，
// rc 按 D02 分类为 2（E_INTERNAL）/3（E_VERIFY）/4（E_PERM），由调用方透传。
bool apply_bytes(void* addr, const uint8_t* wanted, const uint8_t* rollback_bytes,
                 size_t len, DWORD baseline, DWORD& winerr, const char* phase,
                 int& rc, std::string& err) {
    DWORD old_protect = 0, tmp = 0;  // 保存 VirtualProtect 返回的旧保护，用于检测并发改动
    // 先改为 RWX；按 4 KiB 页粒度生效，窗口尽量短；失败时不写任何字节。
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &old_protect)) {  // 按 4 KiB 页粒度临时开放写权限，窗口尽量短；失败时不写任何字节
        winerr = GetLastError(); rc = protect_rc(winerr);  // 拒绝访问或不可访问归 4/E_PERM，其余归 2/E_INTERNAL
        err = err_win(protect_short(winerr), std::string(phase) + " VirtualProtect(RWX)", winerr);  // 构造带 Win32 描述的 err 文本
        emit_log("ERROR", std::string(phase) + ".protect", rc, "cannot make entry page writable", err); return false;  // 记 <phase>.protect 失败事件
    }
    if (old_protect != baseline)  // 保护在 VirtualQuery 与 VirtualProtect 之间被他人改动
        emit_log("WARN", "patch.memory_diff", 0,
                 "protection changed before write; baseline=" + hex_dw(baseline) + " old=" + hex_dw(old_protect));
    // 逐字节写 volatile 指针 + 全屏障，防止编译器/CPU 重排写入顺序。
    volatile uint8_t* dst = static_cast<volatile uint8_t*>(addr);  // 把目标地址转为 volatile 字节指针
    for (size_t i = 0; i < len; ++i) { dst[i] = wanted[i]; std::atomic_thread_fence(std::memory_order_seq_cst); }  // 逐字节写入并在每字节后加全屏障
    int fail_rc = 0; DWORD fail_win = 0; std::string fail_err;  // 集中保存写入/刷新/回读阶段的失败信息
    // FlushInstructionCache 清除其他执行核的指令缓存；回读确认字节真正生效。
    if (!FlushInstructionCache(GetCurrentProcess(), addr, len)) {  // 刷新失败按 E_INTERNAL(2) 处理
        fail_win = GetLastError(); fail_rc = 2;  // 保留刷新失败的 Win32 错误码并归类为 2
        fail_err = err_win("E_INTERNAL", "FlushInstructionCache", fail_win);
    } else {
        std::atomic_thread_fence(std::memory_order_seq_cst);  // 回读前加屏障，确保看到最新指令字节
        if (std::memcmp(static_cast<const uint8_t*>(addr), wanted, len) != 0) {  // 回读与期望字节不符按 E_VERIFY(3) 处理
            fail_rc = 3; fail_err = err_code("E_VERIFY", "entry readback mismatch after write"); }
    }
    // restore_after_failure lambda：在失败分支写回 rollback_bytes（补丁模式=原字节，恢复模式=补丁字节），
    // 刷新指令缓存并恢复基线保护；保护恢复失败时重试一次并记 ERROR，仍失败则提示重启靶场进程。
    auto restore_after_failure = [&]() {  // 写回回滚字节并恢复基线保护
        volatile uint8_t* rb = static_cast<volatile uint8_t*>(addr);  // 失败回滚也通过 volatile 指针逐字节写回
        for (size_t i = 0; i < len; ++i) { rb[i] = rollback_bytes[i]; std::atomic_thread_fence(std::memory_order_seq_cst); }  // 逐字节写回回滚字节并加全屏障
        FlushInstructionCache(GetCurrentProcess(), addr, len);  // 回滚后刷新指令缓存
        if (!VirtualProtect(addr, len, baseline, &tmp)) {  // 恢复基线保护
            DWORD retry_win = GetLastError(); VirtualProtect(addr, len, baseline, &tmp);  // 重试一次
            emit_log("ERROR", "patch.rollback", 2,
                     "protection restore failed after byte rollback; restart lab process",  // 重试仍失败时记 ERROR 并提示重启靶场进程
                     err_win("E_INTERNAL", "VirtualProtect(baseline)", retry_win));
        }
    };
    if (fail_rc != 0) {  // 写入/刷新/回读阶段失败：先回滚字节与保护，再返回原错误码
        err = fail_err; rc = fail_rc; winerr = fail_win; restore_after_failure();  // 同步输出 rc/winerr/err 供调用方写 fatal
        emit_log("ERROR", "patch.rollback", rc, "rolled back entry bytes and protection", err); return false;  // patch.rollback 记录已回滚入口字节与保护
    }
    if (!VirtualProtect(addr, len, baseline, &tmp)) {  // 恢复基线保护
        fail_win = GetLastError(); fail_rc = protect_rc(fail_win);  // 按权限类或内部错误分类
        fail_err = err_win(protect_short(fail_win), std::string(phase) + " VirtualProtect(baseline)", fail_win);
        restore_after_failure(); err = fail_err; rc = fail_rc; winerr = fail_win;  // 先回滚字节，再输出错误参数
        emit_log("ERROR", "patch.rollback", rc, "restore protection failed; rolled back", err); return false;  // 记录保护恢复失败并已回滚
    }
    std::atomic_thread_fence(std::memory_order_seq_cst);  // 最终屏障后按期望字节回读，确认恢复保护后内容仍正确
    if (std::memcmp(static_cast<const uint8_t*>(addr), wanted, len) != 0) {  // 最终回读不符说明写入未稳定生效
        restore_after_failure();  // 最终回读不符时回滚字节与保护
        err = err_code("E_VERIFY", "entry readback mismatch after protection restore"); rc = 3; winerr = 0;  // 构造 E_VERIFY 文本，rc=3 且无 Win32 错误码
        emit_log("ERROR", "patch.rollback", rc, "final readback failed; rolled back", err); return false;  // 记录最终回读失败与回滚
    }
    emit_log("INFO", std::string(phase) + ".applied", 0,  // 成功事件记 <phase>.applied 并附带写入字节数
             "entry bytes written and verified; protection restored to " + hex_dw(baseline),
             std::string(), static_cast<int>(len)); return true;
}
```
条件：见卡头前提；本段另需目标页可按 4 KiB 页粒度临时改为 `PAGE_EXECUTE_READWRITE`（受 CFG/CIG/ACG 或 EDR 保护时可能返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` 而归 `E_PERM`）。
检测/噪声：`VirtualProtect`/`FlushInstructionCache` 作用于本进程 `ntdll` 代码页，不产生 Sysmon 10（`ProcessAccess`），但可被 `NtProtectVirtualMemory` 回调、ETW-TI、EDR 内存扫描与磁盘/内存差异比对观测；RWX 窗口按页粒度短暂存在，轮询页保护易错过。

### 11. 异常回滚护栏与备份文件格式解析

本段实现 `RollbackGuard` 与 `parse_backup`。护栏在补丁成功后若作用域内出现未预期异常，析构时用保存的原字节调用 `apply_bytes` 恢复入口与保护；`parse_backup` 解析纯文本 `key=value` 备份，提取 `orig_hex` 与 `protect` 供 `--restore` 使用。备份超过 8 KiB、非 UTF-8、缺必填键、含未知键或十六进制格式非法均返回 `false`，由 `run` 报 `E_VERIFY`（退出 3）。

```cpp
// EtwEventWrite补丁.cpp 第 11/12 段：异常回滚护栏与备份文件格式解析
// 异常护栏：补丁成功后若发生未预期异常，析构时用原字节恢复入口与保护。
// RollbackGuard：异常护栏，补丁成功后若发生未预期异常，析构时用保存的原字节恢复入口与保护。
// addr/orig/baseline 记录目标与恢复源，armed 表示是否需要回滚；
// disarm() 在补丁成功后解除武装，rollback() 调用 apply_bytes 以 kPatchBytes 作为回滚字节。
struct RollbackGuard {
    void* addr = nullptr; uint8_t orig[kPatchLen]{}; DWORD baseline = 0; bool armed = false;  // 目标地址、原字节、基线保护与是否需要回滚的标记
    // disarm：补丁已确认成功后解除护栏，避免析构时误回滚。
    void disarm() { armed = false; }
    // rollback：armed 且 addr 非空时调用 apply_bytes 写回 orig 并恢复 baseline；解武装后重复调用无副作用。
    void rollback() {
        if (!armed || !addr) return;  // 未武装或地址为空时无需回滚
        armed = false; DWORD w = 0; int r = 0; std::string e;  // 先解武装避免重复回滚，再准备 apply_bytes 的输出参数
        apply_bytes(addr, orig, kPatchBytes, kPatchLen, baseline, w, "rollback", r, e);  // 以原字节为期望值、补丁字节为回滚值调用同一套写入与保护恢复逻辑
    }
    // 析构函数：自动触发 rollback，不抛出异常。
    ~RollbackGuard() { rollback(); }
};
// 备份文件：纯文本 key=value，只接受本卡格式，未知键拒绝。
// parse_backup：解析 --backup 指向的纯文本 key=value 备份文件，提取 orig_hex 与保护基线。
// 输入 text，输出 orig[kPatchLen] 与 protect；返回 true 表示 version=1、export=EtwEventWrite、
// orig_hex 为合法 3 字节十六进制（address/rva/patch_hex 仅作核对信息忽略）；
// 超过 8 KiB、非法 UTF-8、未知键、缺必填键或格式不符返回 false，由 run 报 E_VERIFY（退出 3）。
bool parse_backup(const std::string& text, uint8_t orig[kPatchLen], DWORD& protect) {
    if (text.size() > kMaxBackupBytes || !is_valid_utf8(text)) return false;  // 限制备份大小与 UTF-8 合法性，防止异常输入
    bool hv = false, he = false, ho = false; size_t pos = 0;  // hv/he/ho 分别标记 version、export、orig_hex 三个必填键已出现
    while (pos < text.size()) {  // 按 UTF-8 字节位置逐行扫描
        size_t end = text.find('\n', pos);  // 按换行符切分行并推进扫描位置
        std::string line = text.substr(pos, end == std::string::npos ? std::string::npos : end - pos);  // 提取当前行文本，兼容末行无换行
        pos = (end == std::string::npos) ? text.size() : end + 1;
        if (!line.empty() && line.back() == '\r') line.pop_back();  // 去掉 Windows 行尾的回车符
        if (line.empty()) continue;  // 跳过空行
        size_t eq = line.find('='); if (eq == std::string::npos) return false;  // 每行必须包含等号分隔的键值
        std::string k = line.substr(0, eq), v = line.substr(eq + 1);  // 拆分键名与值文本
        if (k == "version") { if (v != "1") return false; hv = true; }  // version 必须为 1，否则拒绝不兼容格式
        else if (k == "export") { if (v != kExportName) return false; he = true; }  // export 必须与本卡目标符号一致
        else if (k == "orig_hex") { if (!parse_hex_bytes(v, orig, kPatchLen)) return false; ho = true; }  // orig_hex 必须解析出恰好 3 字节原字节
        else if (k == "protect") {  // protect 为 0x 或 0X 前缀的十六进制保护常量
            if (v.size() < 3 || v[0] != '0' || (v[1] != 'x' && v[1] != 'X')) return false;  // 校验 0x 前缀与最短长度
            protect = static_cast<DWORD>(std::strtoul(v.c_str() + 2, nullptr, 16));  // 解析为 DWORD 保护标志，供 --restore 恢复基线
        } else if (k == "address" || k == "rva" || k == "patch_hex") { /* 仅作核对信息 */ }  // address/rva/patch_hex 仅作核对信息，不参与恢复字节计算
        else return false;  // 未知键一律拒绝，避免误读其它工具的备份文件
    }
    return hv && he && ho;  // 三个必填键齐全才认定备份有效
}
```
条件：见卡头前提；本段另需 `--backup` 指向的文件为本卡生成的纯文本格式（version=1、export=EtwEventWrite、orig_hex=<6 位十六进制字符>）。
检测/噪声：备份文件读取为本机文件访问；护栏回滚仅在补丁成功后发生未预期异常时触发，正常路径不写回原字节。

### 12. 命令行与四层配置合并、自检、恢复/补丁主流程及入口

本段以 `run` 串联全部运行时分支：命令行解析、`--config`/`CSKF_CONFIG`/JSON/编译宏四层合并与校验、`--selftest` 只读自检、x64 与 `ntdll` 目标核对、磁盘原字节对照、`--restore` 恢复与补丁写入（先落盘备份再经 `apply_bytes` 与 `RollbackGuard` 完成写入/回滚）。输入 `argc`/`argv`，返回 0 表示成功或幂等，1/2/3/4 分别对应 `E_ARG`/`E_INTERNAL`/`E_JSON` 或 `E_VERIFY`/`E_PERM`；`main` 直接透传 `run` 的退出码。

```cpp
// EtwEventWrite补丁.cpp 第 12/12 段：命令行与四层配置合并、自检、恢复/补丁主流程及入口
// ---------------- 主流程 ----------------
// run：程序主流程，串联命令行解析、四层配置合并、只读自检、目标定位与补丁/恢复分支。
// 输入 argc/argv；返回 0 表示 --help/--selftest/补丁或恢复成功（含幂等分支），
// 1 表示参数或配置路径错误（E_ARG），2 表示内部或权限外错误（E_INTERNAL），
// 3 表示 JSON/位数/目标校验/字节不符（E_JSON 或 E_VERIFY），4 表示访问被拒（E_PERM）。
// 补丁写入前先落盘备份，异常由 RollbackGuard 回滚；所有失败均写 fatal 或阶段 ERROR 日志。
int run(int argc, char** argv) {
    Options opt;  // 默认选项取自编译期宏与 kDefaultBackup
    // fatal lambda：写一条 ERROR fatal 日志并原样返回退出码 r，供各失败分支统一收口。
    auto fatal = [](int r, const std::string& m, const std::string& e) -> int {
        emit_log("ERROR", "fatal", r, m, e); return r; };
    // 1) 命令行解析：未知参数与缺值退出 1（E_ARG）。
    for (int i = 1; i < argc; ++i) {  // 从第一个命令行参数开始扫描
        std::string a = argv[i];
        if (a == "--help" || a == "-h") { std::printf(  // --help/-h 立即打印用法并退出 0，不解析配置、不加载模块
                "EtwEventWrite补丁.cpp — R-C2X-31（仅自有隔离靶场进程内验证）\n"
                "用法：EtwEventWrite补丁.exe [--selftest] [--restore] [--backup <file>]\n"
                "                            [--config <file>] [--log-level DEBUG|INFO|WARN|ERROR] [--help]\n"
                "配置优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏\n"); return 0; }
        if (a == "--selftest") { opt.selftest = true; continue; }  // --selftest：置位只读模式标记
        if (a == "--restore") { opt.restore = true; continue; }  // --restore：置位恢复原字节模式标记
        if (a == "--config" || a == "--log-level" || a == "--backup") {  // 带值选项统一在下一参数取值
            if (i + 1 >= argc) return fatal(1, "missing option value", err_code("E_ARG", a));  // 选项后缺值：记 E_ARG 并退出 1
            std::string v = argv[++i];  // 消费并前移到选项值
            if (a == "--config") { opt.config = v; opt.config_explicit = true; }  // --config 设为显式入口，缺失时必须失败而非跳过
            if (a == "--log-level") { opt.log_level = v; opt.log_level_cli = true; }  // --log-level 标记命令行来源，在四层合并中优先级最高
            if (a == "--backup") opt.backup = v;  // --backup 指定备份读写路径，仍需通过 D02 path 校验
        } else return fatal(1, "unknown argument", err_code("E_ARG", a));  // 未知参数按 E_ARG(1) 拒绝
    }
    if (opt.selftest && opt.restore)  // 互斥模式检查：自检不写内存、恢复只写原字节
        return fatal(1, "--selftest and --restore are mutually exclusive", err_code("E_ARG", "conflicting modes"));
    // 2) <CONFIG_FILE> 入口：命令行 > CSKF_CONFIG > 编译默认。
    // 预先读取环境变量与 JSON 层的日志级别来源，并统计未知 JSON 字段数。
    std::string env_config, env_level, json_level; int unknown = 0;
    if (!opt.config_explicit && get_env_nonempty("CSKF_CONFIG", env_config)) {  // 命令行未显式 --config 时采用非空 CSKF_CONFIG
        opt.config = env_config; opt.config_explicit = true; }
    bool have_env_level = get_env_nonempty("CSKF_LOG_LEVEL", env_level);  // 预先读取 CSKF_LOG_LEVEL，命令行未设置时用于覆盖 JSON
    std::wstring config_w, backup_w;  // 转宽字符后的配置与备份路径
    const std::string kBadPath = "empty/UTF-8/.. />260 chars";  // 路径非法的统一说明文本，不回显原始输入
    if (!validate_path(opt.config, config_w)) return fatal(1, "invalid config path", err_code("E_ARG", kBadPath));  // 配置路径必须通过 D02 path 校验（非空/UTF-8/无 .. /<=260）
    emit_log("DEBUG", "config.load", 0, "resolving layered configuration");  // 开始解析分层配置，DEBUG 事件默认被过滤
    DWORD winerr = 0; std::vector<uint8_t> raw;  // 保存文件读取错误码与原始字节
    // 显式指定配置文件必须存在可读（1/E_ARG）；默认路径缺失跳过文件层，读取被拒归 4/E_PERM。
    // 配置文件读取成功：按 D02 依次拒绝超限、BOM、非法 UTF-8 与 JSON 语法错误。
    if (read_file_bytes(config_w, raw, winerr, kMaxConfigBytes)) {
        if (raw.size() > kMaxConfigBytes) return fatal(3, "config too large", err_code("E_JSON", ">1 MiB"));  // 超过 1 MiB 的配置按 E_JSON(3) 拒绝
        if (raw.size() >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)  // UTF-8 BOM 按 D02 拒绝
            return fatal(3, "config has UTF-8 BOM", err_code("E_JSON", "BOM forbidden"));
        std::string text(reinterpret_cast<const char*>(raw.data()), raw.size());  // 将原始字节解释为文本以做 UTF-8 与 JSON 校验
        if (!is_valid_utf8(text)) return fatal(3, "config is not valid UTF-8", err_code("E_JSON", "invalid UTF-8"));  // 配置文本必须为合法 UTF-8
        std::string why; JsonParser parser(text, json_level, unknown);  // 解析顶层对象并提取 log_level 与未知字段计数
        if (!parser.parse(why)) return fatal(3, "config JSON rejected", err_code("E_JSON", why));  // JSON 语法、重复键或尾随内容一律归 E_JSON(3)
        if (unknown > 0) emit_log("WARN", "config.unknown", 0, "ignored unknown JSON fields (count only)",  // 未知字段只记一次计数 WARN，不打印字段名与值
                                  std::string(), unknown);
    } else if (opt.config_explicit)  // 显式配置入口不可读按 E_ARG(1)
        return fatal(1, "explicit config file missing or unreadable", err_win("E_ARG", "open config", winerr));
    else if (winerr != ERROR_FILE_NOT_FOUND && winerr != ERROR_PATH_NOT_FOUND) {  // 默认配置缺失则跳过文件层；其它读取错误按权限/内部错误分类
        int rc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;  // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
        return fatal(rc, "default config read failed",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "open default config", winerr));
    }
    // 3) 合并 <LOG_LEVEL>：命令行 > CSKF_LOG_LEVEL > JSON > 编译默认宏。
    if (!opt.log_level_cli)  // 3) 命令行未指定日志级别时按环境变量 > JSON > 编译默认覆盖
        opt.log_level = have_env_level ? env_level : (!json_level.empty() ? json_level : CSKF_LOG_LEVEL_DEFAULT);
    if (level_num(opt.log_level.c_str()) < 0)  // 枚举校验失败按 E_ARG(1)
        return fatal(1, "invalid log_level", err_code("E_ARG", "expected DEBUG/INFO/WARN/ERROR"));
    g_log_level = level_num(opt.log_level.c_str());  // 更新全局过滤阈值，后续日志按此过滤
    emit_log("INFO", "config.loaded", 0, "config loaded: log_level=" + opt.log_level +  // config.loaded 只记录级别与模式标记，不打印配置内容或地址
             " selftest=" + (opt.selftest ? "1" : "0") + " restore=" + (opt.restore ? "1" : "0"));
    if (!validate_path(opt.backup, backup_w)) return fatal(1, "invalid backup path", err_code("E_ARG", kBadPath));  // 备份路径同样按 D02 path 校验，防目录穿越
    // 4) --selftest 只读模式：只做配置与字节自检，不加载模块、不碰任何内存。
    if (opt.selftest) {
        emit_log("INFO", "selftest.begin", 0, "read-only self-test started");  // selftest.begin 表示进入只读模式
        std::printf("target=ntdll!%s patch_len=%zu patch_hex=%s return=0 (ERROR_SUCCESS) log_level=%s mode=selftest\n",  // stdout 输出目标符号、补丁长度与字节、返回语义，供离线核对
                    kExportName, kPatchLen, hex_bytes(kPatchBytes, kPatchLen).c_str(), opt.log_level.c_str());
        emit_log("INFO", "selftest.ok", 0, "read-only self-test passed; no memory touched",  // selftest.ok 表示未触碰任何内存与模块
                 std::string(), static_cast<int>(kPatchLen)); return 0;
    }
    // 5) 位数检查：x86 的 EtwEventWrite 布局与清栈约定不同，本卡仅允许 x64。
    if (sizeof(void*) != 8)  // 指针宽度非 8 字节说明不是 x64 构建
        return fatal(3, "x64 build required", err_code("E_VERIFY", "pointer size is not 8 bytes"));
    NtdllTarget t; int rc = 0; std::string err;  // 保存目标解析结果、退出码与错误文本供后续分支复用
    if (!resolve_target(t, winerr, rc, err)) return rc;  // System32 路径、导出归属与页基线任一不符即按 rc 返回
    // 6) 磁盘 PE 导出表原字节：用于内存对照与 --restore 无备份时的兜底。
    uint8_t disk_orig[kPatchLen]{}; std::string disk_why;
    bool have_disk = read_disk_export3(t.sys_path, disk_orig, disk_why);  // 按导出名解析磁盘原字节，不固定 RVA
    emit_log(have_disk ? "INFO" : "WARN", "disk.orig", have_disk ? 0 : 3,  // 有磁盘原字节且级别达标时记 disk.orig；与内存不一致说明可能存在已有钩子
             have_disk ? (std::memcmp(t.orig, disk_orig, kPatchLen) == 0
                          ? "disk export bytes match in-memory entry" : "disk export bytes differ from in-memory entry")
                       : "disk export parse unavailable",
             have_disk ? std::string() : err_code("E_VERIFY", disk_why), static_cast<int>(kPatchLen));
    emit_log("INFO", "memory.orig", 0, "entry bytes: " + hex_bytes(t.orig, kPatchLen),  // memory.orig 记录当前入口 3 字节，不含真实地址
             std::string(), static_cast<int>(kPatchLen));
    // 7) --restore：优先备份文件，缺失时从磁盘 System32\ntdll.dll 导出表重算。
    if (opt.restore) {
        uint8_t desired[kPatchLen]{}; bool have_backup = false; DWORD backup_protect = 0, bw = 0;  // desired 为恢复目标字节，backup_protect 为备份中记录的基线保护
        std::vector<uint8_t> braw;
        if (read_file_bytes(backup_w, braw, bw, kMaxBackupBytes)) {  // 优先读取备份文件；文件不存在时再回退到磁盘导出表
            if (!parse_backup(std::string(reinterpret_cast<const char*>(braw.data()), braw.size()),  // 严格按本卡格式解析版本、导出名与 orig_hex
                              desired, backup_protect))
                return fatal(3, "backup file format invalid",
                             err_code("E_VERIFY", "expected version=1 export=EtwEventWrite orig_hex=<6 hex chars>"));
            have_backup = true;  // 备份可用：标记 have_backup
            emit_log("INFO", "backup.read", 0, "original bytes loaded from backup",  // backup.read 记录已从备份取得原字节
                     std::string(), static_cast<int>(kPatchLen));
        } else if (bw != ERROR_FILE_NOT_FOUND && bw != ERROR_PATH_NOT_FOUND) {  // 备份读取非「文件不存在」错误按权限/内部错误分类
            int brc = (bw == ERROR_ACCESS_DENIED) ? 4 : 2;  // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
            return fatal(brc, "backup file read failed",
                         err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "read backup", bw));
        }
        if (!have_backup) {  // 无备份时只能依赖磁盘 PE 导出表重算原字节
            if (!have_disk) { emit_log("ERROR", "restore.no_source", 3,  // 两个恢复源都不可用时记 restore.no_source 并返回 3
                             "no backup and disk export unavailable", err_code("E_VERIFY", disk_why)); return 3; }
            std::memcpy(desired, disk_orig, kPatchLen);  // 从磁盘导出表复制原 3 字节作为恢复目标
        }
        if (std::memcmp(t.orig, desired, kPatchLen) == 0) {  // 入口已是原字节则幂等退出，不写内存
            emit_log("INFO", "restore.not_needed", 0, "entry already equals original bytes"); return 0; }
        // 入口既非原字节也非已知补丁字节时拒绝写回，避免冲掉第三方产品钩子。
        if (std::memcmp(t.orig, kPatchBytes, kPatchLen) != 0) {
            emit_log("ERROR", "restore.unknown_bytes", 3, "entry is neither original nor known patch; refusing",
                     err_code("E_VERIFY", "unknown entry bytes")); return 3; }
        DWORD restore_baseline = t.baseline;  // 默认使用当前 VirtualQuery 基线保护
        if (have_backup && (backup_protect == PAGE_EXECUTE_READ || backup_protect == PAGE_EXECUTE_READWRITE ||  // 备份中记录的可执行保护优先，用于还原打补丁前的保护状态
                            backup_protect == PAGE_EXECUTE_WRITECOPY || backup_protect == PAGE_EXECUTE))
            restore_baseline = backup_protect;
        int prc = 0; std::string perr;  // 保存 apply_bytes 的输出参数
        if (!apply_bytes(t.proc, desired, kPatchBytes, kPatchLen, restore_baseline, winerr, "restore", prc, perr))  // 调用 apply_bytes 写回原字节，回滚字节为已知补丁字节
            return fatal(prc, "restore failed", perr);  // 恢复写入失败按 prc 写 fatal 并返回
        emit_log("INFO", "restore.applied", 0, "entry restored to " + hex_bytes(desired, kPatchLen),  // restore.applied 记录恢复后的入口字节
                 std::string(), static_cast<int>(kPatchLen)); return 0;
    }
    // 8) 补丁模式：入口已是补丁字节则幂等退出，不覆盖已有备份。
    if (std::memcmp(t.orig, kPatchBytes, kPatchLen) == 0) {  // 入口已是 31 C0 C3 时记 WARN 并退出 0
        emit_log("WARN", "patch.already_patched", 0, "entry already equals stub; no write"); return 0; }
    if (have_disk && std::memcmp(t.orig, disk_orig, kPatchLen) != 0)  // 内存与磁盘导出不一致提示可能被 hook 或已打补丁，仍继续
        emit_log("WARN", "patch.memory_diff", 0, "in-memory entry differs from disk image (possible hook or prior patch)");
    char backup_text[512];  // 备份文本采用纯文本 key=value，仅存元信息与字节
    std::snprintf(backup_text, sizeof(backup_text),  // 按固定格式写入版本、导出名、RVA、原字节、补丁字节与基线保护
                  "version=1\nexport=%s\nrva=%s\norig_hex=%s\npatch_hex=%s\nprotect=%s\n",
                  kExportName, hex_dw(t.rva).c_str(), hex_bytes(t.orig, kPatchLen).c_str(),
                  hex_bytes(kPatchBytes, kPatchLen).c_str(), hex_dw(t.baseline).c_str());
    // 备份先落盘：失败时尚未改内存，避免无恢复源。
    if (!write_text_file(backup_w, backup_text, winerr)) {  // 写入备份文件，失败时根据 Win32 错误码分类
        int brc = (winerr == ERROR_ACCESS_DENIED) ? 4 : 2;  // 备份写入拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
        return fatal(brc, "backup write failed; memory untouched",  // 备份写入失败时明确说明内存未被触碰
                     err_win(brc == 4 ? "E_PERM" : "E_INTERNAL", "write backup", winerr));
    }
    emit_log("INFO", "backup.written", 0, "original bytes saved before patch",  // backup.written 记录原字节已保存
             std::string(), static_cast<int>(kPatchLen));
    // 9) 写补丁；护栏在异常情况下用 t.orig 回滚原字节与基线保护。
    RollbackGuard guard;
    guard.addr = t.proc; std::memcpy(guard.orig, t.orig, kPatchLen);  // 把原字节与基线保护交给异常护栏，异常时用于回滚
    guard.baseline = t.baseline; guard.armed = true;  // 武装护栏，补丁确认成功后再解除
    // try/catch 包裹写入，确保未预期异常仍由 RollbackGuard 执行回滚。
    try {
        int prc = 0; std::string perr;  // 保存 apply_bytes 的输出参数
        if (!apply_bytes(t.proc, kPatchBytes, t.orig, kPatchLen, t.baseline, winerr, "patch", prc, perr))  // 写 31 C0 C3 并恢复基线保护；失败转为 PatchError 进入回滚分支
            throw PatchError(prc, perr, "patch write failed");  // 将受控失败包装为 PatchError，携带 D02 退出码与 err 文本
        guard.disarm(); return 0;  // 补丁确认成功后解除护栏
    } catch (const std::exception& ex) {  // 捕获 std::exception（含 PatchError）
        const PatchError* pe = dynamic_cast<const PatchError*>(&ex);  // 区分受控 PatchError 与未知 std::exception
        int code = pe ? pe->rc : 2;  // 受控异常透传 D02 退出码，未知异常归 2/E_INTERNAL
        std::string detail = pe ? pe->err : err_code("E_INTERNAL", "std::exception");  // 构造 err 字段文本
        guard.rollback();  // 异常路径执行回滚
        emit_log("ERROR", "patch.rollback", code, "patch aborted; rollback attempted", detail);  // patch.rollback 记录回滚尝试
        return fatal(code, one_line(ex.what(), 180), detail);  // fatal 记录单行异常消息与错误详情
    }
}
}  // namespace
// main：程序入口，直接委托 run 并透传其退出码；匿名命名空间在此结束，
// 所有实现仅本翻译单元可见。正常返回 0–4，异常由 run 内部捕获处理。
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写以输出帮助与日志；正式补丁/恢复须为 64 位构建且当前进程已加载 System32 `ntdll.dll`，备份路径可写（补丁模式）。
检测/噪声：工具进程启动会产生 Sysmon 1/4688；补丁模式下 `VirtualProtect` 改代码页保护与 3 字节写入可被 ETW-TI 或 EDR 内存扫描观察，不产生 Sysmon 10（`ProcessAccess`）；`stderr` 自产 JSON Lines 可与内核/Sysmon 事件对照，`--help`、`--selftest` 与参数错误分支不修改任何内存。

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
