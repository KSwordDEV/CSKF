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


构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ThreadlessInject.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `ThreadlessInject.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ThreadlessInject.cpp`。

### 1. 文件头、编译期默认宏与 JSON Lines 日志工具

本段给出 `ThreadlessInject.cpp` 的编译前提、Windows SDK/标准库头文件、D02 四个编译期占位符宏与全局日志阈值，并实现 `stderr` 上的 JSON Lines 输出及 Win32 错误归类。日志固定输出 `ts`/`level`/`component=threadless`/`event`/`session_id`/`task_id`/`rc`/`msg`，按 `gRank` 过滤，`err` 与 `bytes` 仅在有值时追加。权限类 Win32 错误归 `E_PERM`(4)，其余归 `E_INTERNAL`(2)；日志写失败不改变程序流程。

```cpp
// ThreadlessInject.cpp 第 1/11 段：文件头、编译期默认宏与 JSON Lines 日志工具
// 本文件为 R-C2X-26 无远程线程注入的隔离靶场验证实现；以下编译宏与头文件仅用于自建测试进程。
// 编译前提：MSVC 19.3x / Windows SDK 10.0.22621 / x64，仅链接 kernel32.lib，不链接 ntdll.lib 或第三方库。
// ThreadlessInject.cpp (R-C2X-26)：无远程线程注入的自包含 C++17 实现。
// 输入：命令行/CSKF_*/cskf.json/编译宏合并的 <TARGET_PID> 与 <SHELLCODE_FILE>；
//       目标侧自备 --lab-dir 目录内由 --module 指定的自建 DLL 与周期调用 --export 的自建 x64 EXE。
// 输出：stderr 上的 D02 JSON Lines 日志与退出码 0-4；只改目标内存，不写磁盘。
// 依赖：Windows SDK 10.0.22621、kernel32.lib；禁止对系统或第三方进程使用。
// 统一启用宽字符 Win32 API（CreateFileW/QueryFullProcessImageNameW 等）并精简 SDK 头文件以加快编译。
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
// 目标系统基线 Windows 10（0x0A00），保证 IsWow64Process2 与 QueryFullProcessImageNameW 声明可用。
#define _WIN32_WINNT 0x0A00
// 头文件分两组：Windows SDK 提供进程、内存与模块枚举 API；标准库提供定宽整数、UTF-8 转换、
// JSON 字段表、字节缓冲与字符串处理；wow64apiset.h 提供 IsWow64Process2 架构判定。
#include <windows.h>
#include <winnt.h>
#include <wow64apiset.h>
#include <tlhelp32.h>
// 标准库头分别提供格式化/日志、定宽整数、环境变量与十进制转换、memcpy/strcmp、宽字符小写与容器。
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cwctype>
// 算法、映射与字符串/字节向量用于配置字段表、字符折叠与导出数组缓冲。
#include <algorithm>
#include <map>
#include <string>
#include <vector>
// D02 第 6 节编译期默认宏：仅隔离靶场默认，不含真实地址、凭据与密钥。
// CSKF_TARGET_PID_DEFAULT=0 表示不设默认目标，动作阶段必须由上层显式提供。
// D02 第 6 节四个编译期默认宏：仅作隔离靶场占位默认值，正式运行由命令行/CSKF_*/JSON 覆盖；
// 其中 PID 默认为 0 表示未显式设置，动作阶段必须提供具体自建测试进程 PID。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 0
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
// 日志级别与配置文件路径默认宏：同样只在命令行、CSKF_* 与 JSON 均未提供时生效。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// kComp 固定为 D02 日志 component 字段；gRank 为全局日志阈值（0=DEBUG,1=INFO,2=WARN,3=ERROR），
// 由 resolve 在配置合并成功后覆盖，log_line 入口据此丢弃低于阈值的事件。
static const char* kComp = "threadless";
static int gRank = 1; // 0=DEBUG,1=INFO,2=WARN,3=ERROR；低于阈值不输出。
// ------------------------------ 日志与错误码 ------------------------------
// jesc：把任意字节串转义为单行 JSON 字符串内容（不含外层引号）。输入 s，返回转义后的字符串；
// 按 RFC 8259 处理引号、反斜杠与 <0x20 控制字符，UTF-8 多字节原样保留，无失败分支。
static std::string jesc(const std::string& s) { // 转义 JSON 字符串，保持单行 JSON Lines
    // 预留 16 字节余量减少逐字节追加重分配；按无符号字节遍历避免高位字节被判为负数。
    std::string o; o.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '"') o += "\\\""; else if (c == '\\') o += "\\\\";
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        // 其余 C0 控制字符统一转成 \u00xx，保证 JSON Lines 严格单行。
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", (unsigned)c); o += b; }
        else o.push_back((char)c);
    }
    return o;
}
// utc：生成 D02 第 4.1 节 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为 GetSystemTimeAsFileTime 的 100 ns 间隔；返回带 Z 后缀字符串，固定 UTC 不用本地时区；无失败分支。
static std::string utc() { // D02 第 4.1 节：RFC 3339 UTC 毫秒，必须带 Z
    // FILETIME 以 1601-01-01 为起点按 100 ns 计数，合并为 64 位后减去到 Unix 纪元偏移并换算毫秒。
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    unsigned long long ms = ((unsigned long long)u.QuadPart - 116444736000000000ULL) / 10000ULL;
    // 拆出秒、总天数与当日秒数；days-719468 对应 civil-from-days 算法以 1970-01-01 为零点。
    unsigned long long sec = ms / 1000ULL, days = sec / 86400ULL, sod = sec % 86400ULL;
    // 以 400 年 era（146097 天）把天数压缩到 era 内，避免逐年循环并支持宽日期范围。
    long long z = (long long)days - 719468, era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned long long doe = (unsigned long long)(z - era * 146097);
    unsigned long long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long long y = (long long)yoe + era * 400;
    // 由 era 内天数反推年、年内日序与月序；mp 为 0..11 的月偏移。
    unsigned long long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    unsigned long long mp = (5 * doy + 2) / 153;
    // 由年内日序求月内日与月份：mp<10 时加 3 得 3..12 月，否则减 9 得 1..2 月。
    unsigned long long d = doy - (153 * mp + 2) / 5 + 1, m = mp + (mp < 10 ? 3 : -9);
    // 1、2 月归属上一历年，年份加 1 后按四位年、两位月日与三位毫秒补零输出并附 Z。
    y += (m <= 2);
    char b[48];
    std::snprintf(b, sizeof b, "%04lld-%02llu-%02lluT%02u:%02u:%02u.%03uZ",
                  y, m, d, (unsigned)(sod / 3600), (unsigned)((sod % 3600) / 60),
                  (unsigned)(sod % 60), (unsigned)(ms % 1000ULL));
    return b;
}
// 固定字段每行必出；err/bytes/duration_ms 不适用时省略，不写 null。
// log_line：向 stderr 写一行 D02 JSON Lines 日志。输入级别文本 lv 与 rank、事件名 ev、rc、
// msg 及可选 err/bytes（err 空或 bytes<0 时省略对应字段）；无返回值。
// 失败分支：rank < gRank 直接丢弃；stderr 写失败不改变程序流程与退出码。
static void log_line(const char* lv, int rank, const char* ev, int rc,
                     const std::string& msg, const std::string& err = "",
                     long long bytes = -1) {
    // 级别过滤在入口完成，低于 gRank 的事件不计算时间戳也不输出。
    if (rank < gRank) return;
    // 固定字段按 D02 顺序拼接 ts/level/component/event/session_id/task_id/rc/msg，空 ID 字段不省略。
    std::string s = "{\"ts\":\"" + utc() + "\",\"level\":\"" + lv +
        "\",\"component\":\"" + kComp + "\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jesc(msg) + "\"";
    // 可选字段仅在有值时追加：err 非空才写并转义，bytes >= 0 才写数值，不输出 null。
    if (!err.empty()) s += ",\"err\":\"" + jesc(err) + "\"";
    if (bytes >= 0) s += ",\"bytes\":" + std::to_string(bytes);
    s += "}\n";
    // 立即 fflush 保证重定向到文件时实时落盘；写失败不返回错误码。
    fputs(s.c_str(), stderr); fflush(stderr);
}
// log_fail：按短码记录 ERROR 事件。输入 rc、短码 code、事件名 ev、消息 msg 与可选 Win32 错误码 gle；
// 无返回值。gle 非 0 时在 err 中附加 GetLastError 数值便于定位，否则仅写短码。
static void log_fail(int rc, const char* code, const char* ev,
                     const std::string& msg, DWORD gle = 0) {
    // 仅 gle 非 0 时格式化「短码: GetLastError=...」，否则 err 字段直接填短码。
    char b[64];
    if (gle) std::snprintf(b, sizeof b, "%s: GetLastError=%lu", code, (unsigned long)gle);
    // rank=3(ERROR) 不会被 gRank 过滤（gRank 上限为 3），保证失败事件始终落盘。
    log_line("ERROR", 3, ev, rc, msg, gle ? b : code);
}
// log_win：把 Win32 API 失败统一归类并记 ERROR 事件。输入事件名 ev、GetLastError 值 e 与 API 名 api；
// 无返回值。ERROR_ACCESS_DENIED/ERROR_PRIVILEGE_NOT_HELD 归 E_PERM(4)，其余归 E_INTERNAL(2)。
static void log_win(const char* ev, DWORD e, const char* api) {
    // 权限或特权不足映射退出码 4，其余系统错误映射 2，与 D02 第 5.2 节一致。
    int rc = (e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD) ? 4 : 2;
    char b[96];
    // err 写「短码: API failed, GetLastError=...」，msg 只写 API 名，不含路径或测试桩字节。
    std::snprintf(b, sizeof b, "%s: %s failed, GetLastError=%lu",
                  rc == 4 ? "E_PERM" : "E_INTERNAL", api, (unsigned long)e);
    log_line("ERROR", 3, ev, rc, std::string(api) + " failed", b);
}
```
条件：见卡头前提；本段另需 MSVC 19.3x 与 Windows SDK 10.0.22621 以 x64 编译，`stderr` 可写（重定向时用仅当前用户可读写的隔离文件，测试后删除）；四个编译宏仅为隔离靶场占位默认值。
检测/噪声：无独立行为，随主流程（run）触发；本段只有编译期声明与本机字符串/时间计算，日志为本程序自产记录而非系统遥测，不含测试桩字节与凭据。

### 2. UTF-8 校验、宽字符转换与受控文件读取

本段提供 RFC 3629 UTF-8 校验、UTF-8/UTF-16 双向转换与按上限一次读入文件，供配置路径、测试桩与磁盘 DLL 校验复用。`read_file` 以 `max_bytes` 限制大小，空文件视为成功且返回空向量，大小查询失败/超限与短读分别合成 `ERROR_FILE_INVALID`/`ERROR_READ_FAULT`。调用方按 `GetLastError` 区分文件不存在(1)、权限拒绝(4) 与 I/O 错误(2)。

```cpp
// ThreadlessInject.cpp 第 2/11 段：UTF-8 校验、宽字符转换与受控文件读取
// 本段提供 UTF-8 合法性校验、UTF-8/UTF-16 互转与受大小限制的文件读取，供配置、路径与测试桩复用。
// ------------------------------ 编码与文件 ------------------------------
// valid_utf8：按 RFC 3629 校验 UTF-8 字节串，拒绝非法首字节、截断续字节、过长编码、
// 代理码点（U+D800..U+DFFF）与超过 U+10FFFF 的码点。输入 s，返回 true 表示全合法；不修改输入。
static bool valid_utf8(const std::string& s) { // 拒绝非法前导、越界续字节、代理码点编码
    // 逐码点扫描；按首字节范围确定所需续字节数 k（0 表示首字节非法）。
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { i++; continue; }
        // C2..DF 需 1 个续字节，E0..EF 需 2 个，F0..F4 需 3 个；其余首字节一律拒绝。
        size_t k = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        // 首字节非法或剩余字节不足 k 时立即结束校验并返回 false。
        if (!k || i + k > n) return false;
        // 续字节必须形如 10xxxxxx，否则视为非法序列。
        for (size_t j = 1; j < k; j++) if (((unsigned char)s[i + j] & 0xC0) != 0x80) return false;
        // 四项边界排除 overlong 与代理区/超范围：E0 后须 >=A0、ED 后须 <A0（排除代理）、
        // F0 后须 >=90、F4 后须 <90（排除 >U+10FFFF）。
        if (k == 3 && c == 0xE0 && (unsigned char)s[i + 1] < 0xA0) return false;
        if (k == 3 && c == 0xED && (unsigned char)s[i + 1] >= 0xA0) return false;
        if (k == 4 && c == 0xF0 && (unsigned char)s[i + 1] < 0x90) return false;
        if (k == 4 && c == 0xF4 && (unsigned char)s[i + 1] >= 0x90) return false;
        // 合法码点处理完毕，前移 k 字节继续扫描。
        i += k;
    }
    return true;
}
// u8w：把 UTF-8 字符串转为 Win32 宽字符路径。输入 s，返回 std::wstring；
// 空串或 MultiByteToWideChar 失败返回空串，调用方据此按路径非法（E_ARG）处理。
static std::wstring u8w(const std::string& s) {
    // 空输入直接返回空串，避免向 MultiByteToWideChar 传空缓冲与长度 0。
    if (s.empty()) return std::wstring();
    // 先以 nullptr 缓冲查询所需 wchar_t 数量，MB_ERR_INVALID_CHARS 标志拒绝非法 UTF-8。
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return std::wstring();
    // 按返回长度分配并清零宽串，第二次调用完成实际转换。
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n);
    return w;
}
// w8u：把命令行 wchar_t 参数或 Windows 路径转为 UTF-8。输入 w，返回 std::string；
// 空串或转换失败返回空串，调用方按参数非法处理。
static std::string w8u(const std::wstring& w) {
    if (w.empty()) return std::string();
    // 先查询 UTF-8 所需字节数，再分配并转换；调用点均已确认输入非空。
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr);
    return s;
}
// read_file：一次读入文件全部字节。输入宽字符路径 path、上限 max_bytes、输出 out 与错误码 err；
// 返回 true 表示读取成功（空文件成功且 out 为空）；失败时 err 为 GetLastError 或
// ERROR_FILE_INVALID（大小查询失败/超限）/ERROR_READ_FAULT（读取失败或短读），调用方据此分派 1/2/3。
// 读文件全部字节；超 max_bytes 返回 ERROR_FILE_INVALID，空文件返回成功且向量为空。
static bool read_file(const std::wstring& path, size_t max_bytes, std::vector<uint8_t>& out, DWORD& err) {
    out.clear();
    // 只读打开并允许共享读；失败保留 GetLastError 供调用方区分不存在与拒绝访问。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    // GetFileSizeEx 获取精确字节数；查询失败或超过上限统一记 ERROR_FILE_INVALID 并关闭句柄。
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || (unsigned long long)sz.QuadPart > max_bytes) {
        err = ERROR_FILE_INVALID; CloseHandle(h); return false;
    }
    // 空文件不分配缓冲直接成功返回；非零文件按字节数 resize 后单次读取。
    size_t n = (size_t)sz.QuadPart;
    if (n == 0) { err = 0; CloseHandle(h); return true; }
    out.resize(n);
    DWORD got = 0;
    // 单次 ReadFile 读入（大小已受 max_bytes 约束），got 接收实际传输字节数供短读检测。
    BOOL ok = ReadFile(h, out.data(), (DWORD)n, &got, nullptr);
    err = ok ? 0 : GetLastError();
    CloseHandle(h);
    // API 失败或 got != n 均视为失败；无原始错误码时补 ERROR_READ_FAULT，防止使用不完整数据。
    if (!ok || got != n) { err = err ? err : ERROR_READ_FAULT; return false; }
    return true;
}
```
条件：见卡头前提；本段另需目标文件按 UTF-8 路径可读，配置上限 1 MiB、测试桩上限 16 MiB、磁盘 DLL 上限 64 MiB。
检测/噪声：打开并读取自建测试桩与磁盘 DLL 属本地文件访问，可被文件审计或 EDR 文件读取遥测记录；编码转换函数为纯内存计算，无独立系统事件。

### 3. RFC 8259 子集词法与值语法解析器

本段实现 `JVal` 与 `JP` 解析器类，负责空白跳过、`\u` 十六进制解码、字符串转义、数字词法及嵌套对象/数组语法校验（深度上限 32）。字符串值解码为 UTF-8 文本，数字仅保留词法区间，对象与数组只校验语法不构造 DOM，交由 `parse_json_object` 判字段类型。非法转义、未闭合字符串、未转义控制字符或超深嵌套均通过 `err` 返回失败。

```cpp
// ThreadlessInject.cpp 第 3/11 段：RFC 8259 子集词法与值语法解析器
// 本段实现仅依赖标准库的 RFC 8259 子集词法与值语法校验，供 parse_json_object 调用。
// ------------------------------ 严格 JSON 对象解析 ------------------------------
// 无第三方库；拒绝 BOM、非 UTF-8、重复键、语法错误与顶层对象后的多余内容。
// JVal：顶层 JSON 字段值的精简表示。type 取 0=str、1=num、2=bool、3=null、4=obj/arr（仅语法校验）；
// 仅字符串值把解码后的 UTF-8 文本存入 s；数字保留原始词法文本供 parse_u32 解析。
struct JVal { int type = 4; std::string s; }; // 0=str,1=num,2=bool,3=null,4=obj/arr(仅校验)
// JP：递归下降解析器状态，持有输入文本引用 t、游标 i 与首个错误原因 err。
// 构造时只绑定引用，调用期间 t 必须有效；各成员方法用 bool 返回值与 err 报告失败。
struct JP {
    const std::string& t; size_t i = 0; std::string err;
    explicit JP(const std::string& s) : t(s) {}
    // ws：跳过 RFC 8259 允许的四种空白（空格/制表/回车/换行），不修改其他字符。
    void ws() { while (i < t.size() && (t[i] == ' ' || t[i] == '\t' || t[i] == '\r' || t[i] == '\n')) i++; }
    // hex4：从游标读取 4 位十六进制数字写入 v 并前移 4 位；不足或字符非法时置 err 并返回 false。
    bool hex4(unsigned& v) {
        if (i + 4 > t.size()) { err = "truncated \\u"; return false; }
        v = 0;
        // 逐位左移 4 位拼装码元；支持大小写 a-f/A-F，遇非法字符立即失败。
        for (int k = 0; k < 4; k++) {
            char h = t[i++]; v <<= 4;
            if (h >= '0' && h <= '9') v |= (unsigned)(h - '0');
            else if (h >= 'a' && h <= 'f') v |= (unsigned)(h - 'a' + 10);
            else if (h >= 'A' && h <= 'F') v |= (unsigned)(h - 'A' + 10);
            // 非十六进制字符属于非法 \u 转义，立即置 "bad \u" 并返回 false。
            else { err = "bad \\u"; return false; }
        }
        return true;
    }
    // str：解析 JSON 字符串并解码转义序列写入 o。输入游标应指向起始双引号；
    // 返回 true 表示遇闭合引号；未闭合、未转义控制字符、非法转义或截断 \u 前置返回 false 并写 err。
    // 支持 \uD800..\uDBFF 后紧跟 \uDC00..\uDFFF 的代理对，并按码点范围编码为 1/2/3/4 字节 UTF-8。
    bool str(std::string& o) {
        if (i >= t.size() || t[i] != '"') { err = "expected string"; return false; }
        // 消费起始双引号并清空输出缓冲，准备逐字节解码。
        i++; o.clear();
        while (i < t.size()) {
            // 取当前字节并前移游标；未转义引号结束字符串，未转义 <0x20 控制字符违反 RFC 8259。
            unsigned char c = (unsigned char)t[i++];
            if (c == '"') return true;
            if (c < 0x20) { err = "unescaped control char"; return false; }
            // 普通字节（含 UTF-8 多字节序列）原样追加；反斜杠引入转义分支。
            if (c != '\\') { o.push_back((char)c); continue; }
            if (i >= t.size()) { err = "truncated escape"; return false; }
            char e = t[i++];
            // 简单单字符转义：引号、反斜杠、斜杠与 b/f/n/r/t 控制字符直接映射。
            if (e == '"' || e == '\\' || e == '/') o.push_back(e);
            else if (e == 'b') o.push_back('\b'); else if (e == 'f') o.push_back('\f');
            else if (e == 'n') o.push_back('\n'); else if (e == 'r') o.push_back('\r');
            else if (e == 't') o.push_back('\t');
            // \u 引入 4 位十六进制码元；高代理需紧跟 \uDC00..\uDFFF 低代理才合并补充平面码点。
            else if (e == 'u') {
                unsigned cp = 0;
                if (!hex4(cp)) return false;
                // 高代理后若没有紧邻 \u + 低代理则保留孤立码点按 3 字节编码写出（保持原有行为）。
                if (cp >= 0xD800 && cp <= 0xDBFF && i + 6 <= t.size() && t[i] == '\\' && t[i + 1] == 'u') {
                    i += 2; unsigned lo = 0;
                    if (!hex4(lo)) return false;
                    if (lo >= 0xDC00 && lo <= 0xDFFF) cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                }
                // 按码点范围选择 1/2/3/4 字节 UTF-8 模板，拆分起始位、高位与低 6 位续字节。
                if (cp < 0x80) o.push_back((char)cp);
                else if (cp < 0x800) { o.push_back((char)(0xC0 | (cp >> 6))); o.push_back((char)(0x80 | (cp & 63))); }
                else if (cp < 0x10000) { o.push_back((char)(0xE0 | (cp >> 12))); o.push_back((char)(0x80 | ((cp >> 6) & 63))); o.push_back((char)(0x80 | (cp & 63))); }
                else { o.push_back((char)(0xF0 | (cp >> 18))); o.push_back((char)(0x80 | ((cp >> 12) & 63))); o.push_back((char)(0x80 | ((cp >> 6) & 63))); o.push_back((char)(0x80 | (cp & 63))); }
            } else { err = "bad escape"; return false; }
        }
        // 文本耗尽仍未遇闭合引号：记录 unterminated string 并返回 false。
        err = "unterminated string"; return false;
    }
    // num：按 RFC 8259 校验整数/小数/指数词法。输入游标位置，输出游标前移；
    // 成功返回 true（st 记录起点以确认至少消费一个字符），失败置 "bad number" 并返回 false。
    bool num() { // RFC 8259 数字语法
        size_t st = i;
        err = "bad number";
        // 可选负号后必须有整数位；不允许前导 0 后跟更多数字，也不接受正号开头。
        if (i < t.size() && t[i] == '-') i++;
        if (i >= t.size()) return false;
        if (t[i] == '0') i++;
        else if (t[i] >= '1' && t[i] <= '9') { while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++; }
        else return false;
        // 可选小数部分：小数点后必须至少一位数字，随后继续消费数字。
        if (i < t.size() && t[i] == '.') {
            i++; if (i >= t.size() || t[i] < '0' || t[i] > '9') return false;
            while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++;
        }
        // 可选指数部分：e/E 后可带 +/-，但指数位必须至少一位数字。
        if (i < t.size() && (t[i] == 'e' || t[i] == 'E')) {
            i++; if (i < t.size() && (t[i] == '+' || t[i] == '-')) i++;
            if (i >= t.size() || t[i] < '0' || t[i] > '9') return false;
            while (i < t.size() && t[i] >= '0' && t[i] <= '9') i++;
        }
        // 清空 err 并返回是否实际消费字符；上层按起止下标截取原始数字文本。
        err.clear(); return i > st;
    }
    // val：递归校验嵌套对象/数组与基本值语法，不构造 DOM。输入深度 d（上限 32）；
    // 返回 true 表示当前值合法，false 时 err 给出原因；字符串值会被 str 解码后丢弃。
    bool val(int d) { // 仅校验嵌套对象/数组的语法，不解析其值
        // 深度超过 32 层即拒绝，防止恶意深嵌套造成栈溢出。
        if (d > 32) { err = "nesting too deep"; return false; }
        ws(); if (i >= t.size()) { err = "unexpected end"; return false; }
        // 跳过值前空白并记录首字符，分派到字符串/数字/字面量/容器分支。
        char c = t[i]; std::string s;
        if (c == '"') return str(s);
        if (c == '-' || (c >= '0' && c <= '9')) return num();
        // true/false/null 按字面量长度匹配并前移游标；后续分隔字符由上层循环处理。
        if (t.compare(i, 4, "true") == 0) { i += 4; return true; }
        if (t.compare(i, 5, "false") == 0) { i += 5; return true; }
        if (t.compare(i, 4, "null") == 0) { i += 4; return true; }
        // 对象或数组：记录闭合符并消费起始符，先判空容器，再进入逗号分隔的元素循环。
        if (c == '{' || c == '[') {
            char cl = (c == '{') ? '}' : ']'; i++; ws();
            if (i < t.size() && t[i] == cl) { i++; return true; }
            while (true) {
                ws();
                // 对象中每个元素须为字符串键加冒号；数组元素直接进入值解析。
                if (c == '{') {
                    if (!str(s)) return false;
                    ws(); if (i >= t.size() || t[i] != ':') { err = "expected ':'"; return false; }
                    i++;
                }
                // 递归解析元素值，深度加 1 传递。
                if (!val(d + 1)) return false;
                // 元素后只允许逗号（继续下一项）或匹配闭合符，否则判语法错误。
                ws(); if (i >= t.size()) { err = "unterminated container"; return false; }
                if (t[i] == ',') { i++; continue; }
                if (t[i] == cl) { i++; return true; }
                err = "expected ',' or close"; return false;
            }
        }
        // 其他首字符不属于合法 JSON 值，返回 bad JSON value。
        err = "bad JSON value"; return false;
    }
// JP 类定义结束；其成员仅服务于 parse_json_object 的单遍解析。
};
```
条件：见卡头前提；本段另需输入已通过 BOM 与 UTF-8 校验，且解析全程为纯内存计算。
检测/噪声：无独立行为，随主流程（配置合并与校验 resolve）触发；内存解析不产生文件、进程或网络事件。

### 4. 顶层 JSON 对象解析与十进制 uint32 解析

`parse_json_object` 把配置文本解析为顶层字段表，拒绝 UTF-8 BOM、非法 UTF-8、重复键、语法错误与对象后的尾随内容，五类值分别标记 `type` 供 `resolve` 做类型检查。`parse_u32` 只接受纯十进制 ASCII 数字并逐位检查 `0xFFFFFFFF` 上界，供 `target_pid`、`--pid` 与时间参数复用；失败原因写入 `err`，由调用方归 `E_JSON`(3) 或 `E_ARG`/`E_VERIFY`。

```cpp
// ThreadlessInject.cpp 第 4/11 段：顶层 JSON 对象解析与十进制 uint32 解析
// parse_json_object：把配置文本解析为顶层 JSON 对象。输入 txt，输出字段表 out 与原因 err；
// 返回 true 表示合法对象；BOM、非法 UTF-8、重复键、语法错误或尾随内容均返回 false 并写 err。
// 顶层非对象由本函数拒绝，调用方 resolve 统一归 E_JSON（退出 3）。
static bool parse_json_object(const std::string& txt, std::map<std::string, JVal>& out, std::string& err) {
    // 先清空输出，保证失败时调用方不会读到上次解析残留字段。
    out.clear();
    // 拒绝 UTF-8 BOM（EF BB BF），D02 要求配置文件为 UTF-8 无 BOM。
    if (txt.size() >= 3 && (unsigned char)txt[0] == 0xEF &&
        (unsigned char)txt[1] == 0xBB && (unsigned char)txt[2] == 0xBF) { err = "UTF-8 BOM"; return false; }
    // 完整校验 UTF-8，避免后续按字节解析时把非法序列当成合法路径或名称。
    if (!valid_utf8(txt)) { err = "invalid UTF-8"; return false; }
    // 绑定解析器并跳过起始空白；顶层首字符必须是 '{'。
    JP p(txt); p.ws();
    if (p.i >= txt.size() || txt[p.i] != '{') { err = "top level is not an object"; return false; }
    // 消费 '{' 并跳过空白；空对象直接走闭合分支，否则逐项解析 key:value。
    p.i++; p.ws();
    if (p.i < txt.size() && txt[p.i] == '}') p.i++;
    else while (true) {
        // 键必须是字符串；重复键直接拒绝（D02 第 4 节 E_JSON 条件）。
        p.ws(); std::string k;
        if (!p.str(k)) { err = p.err; return false; }
        if (out.count(k)) { err = "duplicate key"; return false; }
        // 键后必须是冒号与一个值；文本提前结束按 unexpected end 拒绝。
        p.ws(); if (p.i >= txt.size() || txt[p.i] != ':') { err = "expected ':'"; return false; }
        p.i++; p.ws(); if (p.i >= txt.size()) { err = "unexpected end"; return false; }
        // 按值首字符分派：字符串解码写 type=0；数字校验后按原文子串保存 type=1；
        // true/false 写 type=2，null 写 type=3，对象/数组交给 p.val 仅做语法校验并保留 type=4。
        JVal v; char c = txt[p.i]; size_t st = p.i;
        if (c == '"') { v.type = 0; if (!p.str(v.s)) { err = p.err; return false; } }
        else if (c == '-' || (c >= '0' && c <= '9')) {
            if (!p.num()) { err = p.err; return false; }
            v.type = 1; v.s = txt.substr(st, p.i - st);
        // true/false 写 type=2，null 写 type=3，对象/数组交 p.val 仅做语法校验并保留默认 type=4。
        } else if (txt.compare(p.i, 4, "true") == 0) { v.type = 2; v.s = "true"; p.i += 4; }
        else if (txt.compare(p.i, 5, "false") == 0) { v.type = 2; v.s = "false"; p.i += 5; }
        else if (txt.compare(p.i, 4, "null") == 0) { v.type = 3; v.s = "null"; p.i += 4; }
        else if (!p.val(1)) { err = p.err; return false; }
        // 写入字段表并跳过值后空白；随后只接受逗号（下一项）或 '}'（结束对象）。
        out[k] = v; p.ws();
        if (p.i >= txt.size()) { err = "unterminated object"; return false; }
        if (txt[p.i] == ',') { p.i++; continue; }
        if (txt[p.i] == '}') { p.i++; break; }
        err = "expected ',' or '}'"; return false;
    }
    // 对象闭合后只允许空白，其余内容判为 trailing content。
    p.ws(); if (p.i != txt.size()) { err = "trailing content"; return false; }
    return true;
}
// parse_u32：解析纯十进制 uint32 字符串。输入 s、输出 v；
// 返回 true 表示全为 ASCII 数字且不超过 0xFFFFFFFF；空串、非数字或溢出返回 false，
// 调用方按其来源归 E_ARG（命令行/PID）或 E_VERIFY（环境变量/JSON）。
static bool parse_u32(const std::string& s, uint32_t& v) {
    if (s.empty()) return false;
    // 逐字符拒绝非 '0'..'9'，不接受正负号、空白或十六进制前缀。
    for (char c : s) if (c < '0' || c > '9') return false;
    // 逐位累加并在每步检查 32 位上界，避免无符号溢出回绕成小值。
    unsigned long long x = 0;
    for (char c : s) { x = x * 10ULL + (unsigned)(c - '0'); if (x > 0xFFFFFFFFULL) return false; }
    v = (uint32_t)x; return true;
}
```
条件：见卡头前提；本段另需配置文件不超过 1 MiB 且为 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（配置合并与校验 resolve）触发；不产生系统遥测事件。

### 5. 配置结构与命令行解析

`Cli` 保存命令行原始开关、显式来源标记与本卡自有选项，`Opt` 保存四层合并后的最终配置；`parse_cli` 解析 `wmain` 的宽字符参数并转 UTF-8。无值开关为 `--help`/`--selftest`/`--lab-ack`/`--free-alloc`，带值参数按白名单消费，`--pid`/`--wait-ms`/`--settle-ms` 在此完成数值与范围校验，其余语义校验留到 `resolve`。未知参数、缺值或数值越界直接写 `fatal`（`E_ARG`）返回 1。

```cpp
// ThreadlessInject.cpp 第 5/11 段：配置结构与命令行解析
// 本段定义命令行选项与四层合并后的运行选项结构，并实现 wmain 参数的纯语法解析。
// ------------------------------ 配置合并与校验 ------------------------------
// Cli：命令行原始解析结果。help/selftest/lab_ack/free-alloc 为开关；keep_alloc 默认 true，
// 仅 --free-alloc 置 false；pid_set/sc_set/log_set/cfg_set 标记显式来源以保证命令行最高优先级。
// wait_ms/settle_ms 与 module/exp/lab_dir 只从命令行读取，故直接给出默认值。
struct Cli {
    bool help = false, selftest = false, lab_ack = false, keep_alloc = true;
    bool pid_set = false, sc_set = false, log_set = false, cfg_set = false;
    uint32_t pid = 0, wait_ms = 5000, settle_ms = 200;
    std::string sc, log, cfg, module = "cskf_lab_target.dll", exp = "lab_tick", lab_dir = "./lab";
};
// Opt：四层合并后的最终配置。pid/sc/log/cfg 初值取 D02 编译期默认宏；
// wait_ms=5000、settle_ms=200、keep_alloc=true、module="cskf_lab_target.dll"、
// exp="lab_tick"、lab_dir="./lab" 为本卡自有选项默认值。
struct Opt {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT, wait_ms = 5000, settle_ms = 200;
    std::string sc = CSKF_SHELLCODE_FILE_DEFAULT, log = CSKF_LOG_LEVEL_DEFAULT;
    std::string cfg = CSKF_CONFIG_DEFAULT, module = "cskf_lab_target.dll";
    std::string exp = "lab_tick", lab_dir = "./lab";
    bool keep_alloc = true;
};
// log_rank：把日志级别名映射为 0..3 阈值。输入 s，返回 0=DEBUG/1=INFO/2=WARN/3=ERROR；
// 非法级别返回 -1，resolve 据此报 E_ARG（退出 1）。
static int log_rank(const std::string& s) {
    // 四个级别按严重度递增；未知字符串返回 -1 供配置校验拒绝。
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;
}
// parse_cli：解析 wmain 宽字符参数并写入 Cli。输入 argc/argv 与输出 c；返回 0 表示语法合法；
// 未知参数、缺值、--pid 非 uint32、--wait-ms 越界 100..600000 或 --settle-ms 越界 0..60000
// 均直接写 fatal（E_ARG）并返回 1。
static int parse_cli(int argc, wchar_t** argv, Cli& c) { // CLI 语法错误统一归退出码 1（E_ARG）
    // 从下标 1 开始扫描；w8u 先将宽字符参数转为 UTF-8 便于 ASCII 选项名比较。
    for (int i = 1; i < argc; i++) {
        std::string a = w8u(argv[i]);
        // 无值开关单独处理：--help 打印用法、--selftest 离线校验、--lab-ack 授权确认、
        // --free-alloc 允许触发后释放远程暂存区。
        if (a == "--help") { c.help = true; continue; }
        if (a == "--selftest") { c.selftest = true; continue; }
        if (a == "--lab-ack") { c.lab_ack = true; continue; }
        if (a == "--free-alloc") { c.keep_alloc = false; continue; }
        // 带值选项白名单；只有命中白名单才消费下一个参数，避免把未知参数的值误当选项。
        static const char* opts[] = { "--pid", "--shellcode", "--log-level", "--config",
            "--module", "--export", "--lab-dir", "--wait-ms", "--settle-ms" };
        bool known = false;
        for (const char* o : opts) if (a == o) { known = true; break; }
        // 未知参数与缺值均写 fatal（rc=1, E_ARG）并立即返回，不继续解析后续参数。
        if (!known) { log_line("ERROR", 3, "fatal", 1, "unknown argument: " + a, "E_ARG"); return 1; }
        if (i + 1 >= argc) { log_line("ERROR", 3, "fatal", 1, "missing value for " + a, "E_ARG"); return 1; }
        // 前移下标消费值并转 UTF-8；各分支按选项语义分别校验并写回 Cli。
        std::string v = w8u(argv[++i]);
        // --pid 须为十进制 uint32；0/4/当前 PID 的语义校验留到 resolve 合并后统一执行。
        if (a == "--pid") {
            if (!parse_u32(v, c.pid)) { log_line("ERROR", 3, "fatal", 1, "--pid must be decimal uint32", "E_ARG"); return 1; }
            c.pid_set = true;
        // --wait-ms 限制 100..600000，避免等待窗口短于目标调用周期或过长挂起。
        } else if (a == "--wait-ms") {
            if (!parse_u32(v, c.wait_ms) || c.wait_ms < 100 || c.wait_ms > 600000) { log_line("ERROR", 3, "fatal", 1, "--wait-ms out of range 100..600000", "E_ARG"); return 1; }
        // --settle-ms 限制 0..60000，用于触发后降低在途调用风险的静置期。
        } else if (a == "--settle-ms") {
            if (!parse_u32(v, c.settle_ms) || c.settle_ms > 60000) { log_line("ERROR", 3, "fatal", 1, "--settle-ms out of range 0..60000", "E_ARG"); return 1; }
        // 路径与名称只在此记录原文；UTF-8、260 字符与标识符合法性由 resolve 统一校验。
        } else if (a == "--shellcode") { c.sc = v; c.sc_set = true; }
        else if (a == "--log-level") { c.log = v; c.log_set = true; }
        else if (a == "--config") { c.cfg = v; c.cfg_set = true; }
        else if (a == "--module") c.module = v;
        else if (a == "--export") c.exp = v;
        else if (a == "--lab-dir") c.lab_dir = v;
    }
    // 全部参数解析通过，配置合并与语义校验交由 resolve 完成。
    return 0;
}
```
条件：见卡头前提；本段另需通过宽字符命令行传参；执行动作前须显式给 `--lab-ack`，`--selftest`/`--help` 不需要。
检测/噪声：工具进程启动与命令行可见于 Sysmon 1 / Windows 安全日志 4688，`CommandLine` 含 `--pid`/`--shellcode`/`--lab-ack` 等参数；参数错误分支不打开目标进程。

### 6. 四层配置合并与最终校验

`resolve` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `<TARGET_PID>`/`<SHELLCODE_FILE>`/`<LOG_LEVEL>`/`<CONFIG_FILE>` 与本卡自有选项，配置入口同样四级解析。未知 JSON 字段只记一次 `config.unknown` 计数 WARN；合并后校验 PID 非 0/4/当前进程、路径 1..260 UTF-8 字符、模块与导出为 1..128 字符安全标识符，成功写入 `gRank` 并输出 `config.loaded`。显式配置缺失或参数非法退出 1，JSON/字段类型或枚举非法退出 3，默认配置读取 I/O 错误退出 2/4。

```cpp
// ThreadlessInject.cpp 第 6/11 段：四层配置合并与最终校验
// 本段实现配置入口与占位符的四层合并，并完成最终语义校验与 config.loaded 摘要日志。
// D02 第 3.2/6.6 节：编译宏 -> JSON -> CSKF_* 环境变量 -> 命令行；配置入口本身同样四级解析。
// resolve：按「命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏」合并配置并校验。
// 输入 c、输出 o；返回 0 成功，1=E_ARG（路径/PID/名称/级别非法或显式配置缺失），
// 2=E_INTERNAL（默认配置读取 I/O 错误），3=E_JSON/E_VERIFY（JSON 解析或字段类型/枚举非法）。
// 成功时更新全局 gRank 并写 config.loaded，失败时写对应 ERROR 事件。
static int resolve(const Cli& c, Opt& o) {
    // 配置入口自身同样四级解析：命令行 --config > CSKF_CONFIG > 编译期默认 ./cskf.json。
    const char* ec = std::getenv("CSKF_CONFIG");
    // explicit_cfg 标记显式指定，决定配置文件打不开时按 E_ARG 退出 1 还是允许回退。
    bool explicit_cfg = c.cfg_set || (ec && *ec);
    std::string cp = c.cfg_set ? c.cfg : ((ec && *ec) ? ec : CSKF_CONFIG_DEFAULT);
    o.cfg = cp;
    // 配置路径须可转 UTF-16 且不超过 260 字符，否则按路径非法退出 1。
    std::wstring cw = u8w(cp);
    if (cw.empty() || cw.size() > 260) { log_fail(1, "E_ARG", "config.load", "config path invalid"); return 1; }
    // 配置 JSON 上限 1 MiB（1048576 字节）；read_file 返回的错误码决定后续分支。
    std::vector<uint8_t> raw; DWORD err = 0;
    bool ok = read_file(cw, 1048576ULL, raw, err);
    // 读取失败：显式配置一律退出 1；默认配置仅在文件不存在时跳过，
    // 其他 I/O 错误（如拒绝访问）经 log_win 归 2 或 4。
    if (!ok) {
        if (explicit_cfg) { log_fail(1, "E_ARG", "config.load", "explicit config missing or unreadable", err); return 1; }
        // 默认文件不存在属正常情况，只记 INFO 并回退到环境变量与编译宏层。
        if (err != ERROR_FILE_NOT_FOUND && err != ERROR_PATH_NOT_FOUND) { log_win("config.load", err, "read config"); return 2; }
        log_line("INFO", 1, "config.load", 0, "default config not found; using env and macro layer");
    } else {
        // 文件存在则解析为 JSON 对象；空文件或语法/BOM/UTF-8/重复键错误统一归 E_JSON(3)。
        std::map<std::string, JVal> m; std::string je;
        if (raw.empty() || !parse_json_object(std::string((const char*)raw.data(), raw.size()), m, je)) {
            log_fail(3, "E_JSON", "config.load", "invalid JSON config: " + je); return 3;
        }
        // 仅识别 target_pid/shellcode_file/log_level 三个 D02 字段，其余计数忽略、不打印字段值。
        size_t unknown = 0;
        for (const auto& kv : m) {
            const std::string& k = kv.first; const JVal& v = kv.second;
            // target_pid 必须是十进制整数文本且落在 uint32 范围，否则类型不符退出 3（E_VERIFY）。
            if (k == "target_pid") {
                if (v.type != 1 || !parse_u32(v.s, o.pid)) { log_fail(3, "E_VERIFY", "config.load", "target_pid must be decimal integer"); return 3; }
            // shellcode_file 必须是合法 UTF-8 字符串；路径长度与非空校验留到最终合并后统一做。
            } else if (k == "shellcode_file") {
                if (v.type != 0 || !valid_utf8(v.s)) { log_fail(3, "E_VERIFY", "config.load", "shellcode_file must be UTF-8 string"); return 3; }
                o.sc = v.s;
            // log_level 必须是四个枚举名之一，具体阈值在合并完成后写入 gRank。
            } else if (k == "log_level") {
                if (v.type != 0 || log_rank(v.s) < 0) { log_fail(3, "E_VERIFY", "config.load", "log_level enum invalid"); return 3; }
                o.log = v.s;
            // 未知字段只累加计数，避免向日志泄露配置内容。
            } else unknown++; // 未知字段忽略，只记计数不打印字段值（D02 第 3.1 节）
        }
        // 仅输出一次计数告警 config.unknown（WARN），满足 D02 第 3.1 节要求。
        if (unknown) log_line("WARN", 2, "config.unknown", 0, "ignored unknown JSON fields: count=" + std::to_string(unknown));
    }
    // 环境变量层覆盖 JSON 值；空串视为未设置，非法数值/UTF-8/枚举归 E_VERIFY(3)。
    uint32_t v32 = 0;
    // CSKF_TARGET_PID 须为纯十进制 uint32，非法时按 E_VERIFY 退出 3（区别于命令行 E_ARG）。
    if (const char* e = std::getenv("CSKF_TARGET_PID"); e && *e) {
        if (!parse_u32(e, v32)) { log_fail(3, "E_VERIFY", "fatal", "CSKF_TARGET_PID is not decimal uint32"); return 3; }
        o.pid = v32;
    }
    // CSKF_SHELLCODE_FILE 须为合法 UTF-8，否则按 E_VERIFY 退出 3。
    if (const char* e = std::getenv("CSKF_SHELLCODE_FILE"); e && *e) {
        if (!valid_utf8(e)) { log_fail(3, "E_VERIFY", "fatal", "CSKF_SHELLCODE_FILE is not UTF-8"); return 3; }
        o.sc = e;
    }
    // CSKF_LOG_LEVEL 须为合法级别名，否则按 E_VERIFY 退出 3。
    if (const char* e = std::getenv("CSKF_LOG_LEVEL"); e && *e) {
        if (log_rank(e) < 0) { log_fail(3, "E_VERIFY", "fatal", "CSKF_LOG_LEVEL enum invalid"); return 3; }
        o.log = e;
    }
    // 命令行层优先级最高，覆盖环境变量与 JSON；仅显式提供的字段参与覆盖。
    if (c.pid_set) o.pid = c.pid;
    if (c.sc_set) o.sc = c.sc;
    if (c.log_set) o.log = c.log;
    // 本卡自有选项只来自命令行，直接覆盖到最终配置结构。
    o.wait_ms = c.wait_ms; o.settle_ms = c.settle_ms; o.keep_alloc = c.keep_alloc;
    o.module = c.module; o.exp = c.exp; o.lab_dir = c.lab_dir;
    // 合并后统一语义校验：PID 不得为 0/4/当前进程；测试桩路径非空、UTF-8 且 <=260 字符；
    // 模块与导出名须为安全标识符；lab_dir 须可解析为 <=260 字符的 UTF-16 绝对路径。
    // 最终合并值统一校验，按 D02 第 5.1 节返回 0-4。
    // 拒绝未设置目标、System(PID 4) 与当前进程自身，防止误操作示例 PID 或自注入。
    if (o.pid == 0 || o.pid == 4 || o.pid == GetCurrentProcessId()) { log_fail(1, "E_ARG", "fatal", "TARGET_PID must be explicit and not 4 or current PID"); return 1; }
    // 测试桩路径须非空、UTF-8 合法且宽字符长度在 1..260 之间。
    if (o.sc.empty() || !valid_utf8(o.sc) || u8w(o.sc).empty() || u8w(o.sc).size() > 260) { log_fail(1, "E_ARG", "fatal", "SHELLCODE_FILE path invalid or longer than 260 chars"); return 1; }
    // ident lambda：校验 --module/--export 仅含字母、数字、下划线、点或连字符且长度 1..128，
    // 防止路径穿越字符与异常名称进入模块匹配或日志。
    auto ident = [](const std::string& s) {
        // 长度上限与字符集限制；返回 false 时外层按 E_ARG 退出 1。
        if (s.empty() || s.size() > 128) return false;
        for (char ch : s) {
            // 逐字符白名单检查；允许 '.' 与 '-' 以适配常见 DLL 文件名与导出名。
            bool b = (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') ||
                     (ch >= '0' && ch <= '9') || ch == '_' || ch == '.' || ch == '-';
            if (!b) return false;
        }
        return true;
    };
    // 日志级别、模块名、导出名或靶场目录任一非法均按 E_ARG 退出 1。
    if (log_rank(o.log) < 0 || !ident(o.module) || !ident(o.exp) || o.lab_dir.empty() || u8w(o.lab_dir).empty() || u8w(o.lab_dir).size() > 260) { log_fail(1, "E_ARG", "fatal", "LOG_LEVEL, --module, --export or --lab-dir invalid"); return 1; }
    // 更新全局日志阈值后，后续日志才按最终 <LOG_LEVEL> 过滤。
    gRank = log_rank(o.log);
    // config.loaded 摘要只含 PID、等待毫秒、日志级别、模块与导出名，不含配置原文与凭据。
    log_line("INFO", 1, "config.loaded", 0, "config loaded: pid=" + std::to_string(o.pid) +
             " wait_ms=" + std::to_string(o.wait_ms) + " log_level=" + o.log +
             " module=" + o.module + " export=" + o.exp);
    return 0;
}
```
条件：见卡头前提；本段另需显式 `--config`/`CSKF_CONFIG` 指向的文件存在且可读（默认 `./cskf.json` 不存在时跳过文件层），目标 PID 须由命令行、环境变量或 JSON 显式提供。
检测/噪声：读取环境变量与配置文件属本机操作，不打开目标进程；未知字段只输出计数告警 `config.unknown`，不打印字段值。

### 7. 目标进程护栏与靶场模块枚举

`forbidden_image` 以进程基名与系统目录片段拒绝系统关键进程，`abs_dir`/`under_dir` 归一化并严格判定模块位于自建 `--lab-dir` 之下，`find_lab_module` 用 Toolhelp32 快照按 `--module` 名称与目录双重条件定位目标 DLL。输入为目标 PID、模块名与靶场目录，输出模块磁盘路径与远程基址；快照失败返回 `GetLastError`，未命中返回 `ERROR_NOT_FOUND`，由主流程归 `E_PERM`(4) 或 `E_VERIFY`(3)。

```cpp
// ThreadlessInject.cpp 第 7/11 段：目标进程护栏与靶场模块枚举
// 本段实现系统关键进程镜像护栏、靶场目录归一化与前缀判定，并枚举目标模块定位自建测试 DLL。
// ------------------------------ 目标护栏与模块/导出解析 ------------------------------
// forbidden_image：拒绝系统关键进程与系统目录下的镜像。输入目标完整路径 path；
// 返回 true 表示命中禁止名单或 System32/SysWOW64/WinSxS 路径，调用方按 E_ARG 退出 1。
static bool forbidden_image(const std::wstring& path) {
    // 禁止名单覆盖 System/PID 4 对应镜像与核心系统进程；目录匹配防止伪造同名文件绕过。
    static const wchar_t* bad[] = { L"system", L"csrss.exe", L"smss.exe", L"wininit.exe",
        L"services.exe", L"winlogon.exe", L"lsass.exe", L"svchost.exe", L"explorer.exe", L"dwm.exe" };
    // 统一转小写后再做基名与目录片段匹配，兼容 Windows 大小写不敏感语义。
    std::wstring l(path);
    // 非平凡 lambda：把单个 wchar_t 转小写；仅作 ASCII 大小写折叠，用于拦截而非语言排序。
    std::transform(l.begin(), l.end(), l.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    // 取最后一个反斜杠或斜杠之后的基名，供禁止进程名精确比较。
    size_t p = l.find_last_of(L"\\/");
    std::wstring base = (p == std::wstring::npos) ? l : l.substr(p + 1);
    // 基名精确命中禁止名单即拦截；随后继续检查三个系统目录路径片段。
    for (const wchar_t* b : bad) if (base == b) return true;
    // 路径包含 \windows\system32\ 等目录片段时同样拒绝，避免自建同名 DLL 位于系统目录。
    return l.find(L"\\windows\\system32\\") != std::wstring::npos ||
           l.find(L"\\windows\\syswow64\\") != std::wstring::npos ||
           l.find(L"\\windows\\winsxs\\") != std::wstring::npos;
}
// abs_dir：把 --lab-dir 归一化为绝对路径。输入 p，返回绝对路径串；
// GetFullPathNameW 失败或结果达到 MAX_PATH（可能截断）时返回空串，调用方按 E_ARG 退出 1。
static std::wstring abs_dir(const std::wstring& p) {
    // MAX_PATH 缓冲接收全路径；仅 n>0 且 n<MAX_PATH 才认为结果完整未截断。
    wchar_t b[MAX_PATH]; DWORD n = GetFullPathNameW(p.c_str(), MAX_PATH, b, nullptr);
    return (n > 0 && n < MAX_PATH) ? std::wstring(b, n) : std::wstring();
}
// under_dir：判断 full 是否严格位于目录 dir 之下（大小写不敏感）。输入两个路径；
// 返回 true 要求「目录前缀 + 路径分隔符 + 子项」，避免仅前缀相同的兄弟目录误判。
static bool under_dir(const std::wstring& full, const std::wstring& dir) { // 大小写不敏感前缀
    // 两份路径均转小写后比较；dir 尾部分隔符先剥离，保证前缀边界统一。
    std::wstring a(full), b(dir);
    std::transform(a.begin(), a.end(), a.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    std::transform(b.begin(), b.end(), b.begin(), [](wchar_t c) { return (wchar_t)towlower(c); });
    // 去掉 dir 末尾所有 \ 与 /，确保按 b.size() 定位紧邻分隔符的位置正确。
    while (!b.empty() && (b.back() == L'\\' || b.back() == L'/')) b.pop_back();
    // 要求 full 严格长于 dir、前缀相同且紧邻前缀为分隔符，防止 C:\lab2 误判为 C:\lab 子项。
    return a.size() > b.size() && a.compare(0, b.size(), b) == 0 &&
           (a[b.size()] == L'\\' || a[b.size()] == L'/');
}
// ModInfo：目标模块枚举结果，path 为 szExePath 完整路径，base 为 modBaseAddr 远程基址。
struct ModInfo { std::wstring path; uintptr_t base = 0; };
// Toolhelp32 只依赖 kernel32；强制模块路径位于自建 --lab-dir 下，防止误改系统或第三方 DLL。
// find_lab_module：枚举目标进程模块，定位位于 lab 下且文件名匹配 name 的自建测试 DLL。
// 输入 pid/name/lab，输出 ModInfo 与 Win32 错误码 err；返回 true 表示命中并写入 out；
// 快照失败时 err=GetLastError，未命中时 err=ERROR_NOT_FOUND，调用方归 E_PERM(4) 或 E_VERIFY(3)。
static bool find_lab_module(DWORD pid, const std::wstring& name, const std::wstring& lab,
                            ModInfo& out, DWORD& err) {
    // TH32CS_SNAPMODULE 按 pid 拍模块快照；失败保留 GetLastError 供权限分类。
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    // MODULEENTRY32W 必须先设置 dwSize=sizeof(me)，否则 Module32FirstW 失败。
    MODULEENTRY32W me{}; me.dwSize = sizeof(me); bool found = false;
    // 遍历所有模块；先按不区分大小写的 szModule 匹配目标 DLL 文件名。
    for (BOOL ok = Module32FirstW(snap, &me); ok; ok = Module32NextW(snap, &me)) {
        if (_wcsicmp(me.szModule, name.c_str()) != 0) continue;
        // 再以 szExePath 校验确实落在自建 --lab-dir 下，排除同名系统或第三方模块。
        std::wstring p(me.szExePath);
        if (!under_dir(p, lab)) continue;
        // 记录磁盘路径与远程基址后停止枚举；两者供导出表解析与磁盘前导比对复用。
        out.path = p; out.base = (uintptr_t)me.modBaseAddr; found = true; break;
    }
    // 关闭快照句柄；命中置 err=0，未命中置 ERROR_NOT_FOUND。
    err = found ? 0 : ERROR_NOT_FOUND; CloseHandle(snap); return found;
}
```
条件：见卡头前提；本段另需目标 PID 为自建同架构测试进程且已加载自建 `--lab-dir` 内测试 DLL，进程对目标具备查询权限。
检测/噪声：`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE)` 底层触发 `NtQuerySystemInformation`，属 ETW-TI 可观测范围但受保护提供程序默认不收集；枚举本身不改写目标内存，也无 Sysmon 8 事件。

### 8. 跨进程定量读写与远程 PE32+ 导出表解析

`rread`/`rwrite` 核对实际传输字节数防止跨页短读，`find_export` 从远程模块基址分页读取 DOS/NT 头、导出目录的名称/序号/函数数组与节表，按 `--export` 名称解析函数 RVA。拒绝转发导出、RVA 为 0 以及非 `.text` 可执行节中可用长度不足 14 字节的入口，输出绝对入口地址与 `.text` 布局；失败写入 `why` 并由主流程归 `E_VERIFY`(3)。

```cpp
// ThreadlessInject.cpp 第 8/11 段：跨进程定量读写与远程 PE32+ 导出表解析
// 本段封装跨进程定量读写，并从远程 PE32+ 模块导出表定位满足 14 字节补丁空间的 .text 入口。
// rread：从目标进程地址 a 精确读取 n 字节到 b。输入 hp/a/b/n；
// 返回 true 要求 ReadProcessMemory 成功且 got == n，防止跨页短读产生残缺结构。
static bool rread(HANDLE hp, uintptr_t a, void* b, size_t n) { // 核对实际传输字节数
    // 必须核对实际传输字节数；ReadProcessMemory 跨页等场景可能成功但只读部分字节。
    SIZE_T got = 0;
    return ReadProcessMemory(hp, (LPCVOID)a, b, n, &got) && got == n;
}
// rwrite：向目标进程地址 a 精确写入 b 的 n 字节。输入 hp/a/b/n；
// 返回 true 要求 API 成功且 got == n，短写按失败处理，避免留下半截跳转指令。
static bool rwrite(HANDLE hp, uintptr_t a, const void* b, size_t n) {
    // 短写检测同样必要：部分写入的 14 字节跳转会破坏导出函数前导并导致目标崩溃。
    SIZE_T got = 0;
    return WriteProcessMemory(hp, (LPVOID)a, b, n, &got) && got == n;
}
// ExpInfo：导出定位结果。entry 为远程绝对入口地址，rva 为函数 RVA；
// text_rva/text_raw/text_size 分别为 .text 节 RVA、磁盘偏移与 min(SizeOfRawData, VirtualSize)，
// 供磁盘 DLL 前导偏移换算与补丁空间校验。
struct ExpInfo { uintptr_t entry = 0; uint32_t rva = 0, text_rva = 0, text_raw = 0, text_size = 0; };
// 从远程模块基址逐级解析 PE32+ 导出表；拒绝转发导出与不满足 14 字节补丁空间的入口。
// find_export：解析远程模块 PE32+ 头、导出目录与节表，按名称定位导出函数入口。
// 输入 hp、模块信息 m、导出名 exp_name，输出 ExpInfo 与原因 why；
// 返回 true 表示入口位于可执行 .text 且可用字节 >=14；失败均返回 false 并写 why，
// 由调用方归 E_VERIFY(3) 或跨进程读取失败的 E_INTERNAL/E_PERM(2/4)。
static bool find_export(HANDLE hp, const ModInfo& m, const std::string& exp_name,
                        ExpInfo& out, std::string& why) {
    // 先按 64 字节分页读 DOS 头并检查 MZ 签名，避免整块读取跨页失败。
    uint8_t dos[64];
    if (!rread(hp, m.base, dos, 64)) { why = "read DOS header failed"; return false; }
    if (dos[0] != 'M' || dos[1] != 'Z') { why = "bad DOS signature"; return false; }
    // e_lfanew 位于 DOS 头 +0x3C；限制在 0x40..0x10000 防止异常偏移导致越界读取。
    uint32_t lf = 0; std::memcpy(&lf, dos + 0x3C, 4);
    if (lf < 0x40 || lf > 0x10000) { why = "bad e_lfanew"; return false; }
    // 读取完整 IMAGE_NT_HEADERS64，随后核验 PE 签名、AMD64 机器类型与 PE32+ 可选头魔数。
    IMAGE_NT_HEADERS64 nt{};
    if (!rread(hp, m.base + lf, &nt, sizeof nt)) { why = "read NT headers failed"; return false; }
    // 拒绝非 PE32+ AMD64 模块，保证后续 64 位结构偏移与 14 字节跳转编码有效。
    if (nt.Signature != IMAGE_NT_SIGNATURE || nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
        nt.FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64)) {
        why = "module is not PE32+ AMD64"; return false;
    }
    // NumberOfRvaAndSizes 须覆盖导出目录索引（IMAGE_DIRECTORY_ENTRY_EXPORT=0），否则无导出表。
    if (nt.OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) {
        why = "no export data directory"; return false;
    }
    // 取导出目录 RVA 与大小；二者任一为 0 表示空导出目录。
    uint32_t edRva = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    uint32_t edSz = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    if (!edRva || !edSz) { why = "empty export directory"; return false; }
    // 读取 IMAGE_EXPORT_DIRECTORY 并核验三个数组指针及计数上限（NumberOfNames/Functions <=65536）。
    IMAGE_EXPORT_DIRECTORY ed{};
    if (!rread(hp, m.base + edRva, &ed, sizeof ed)) { why = "read export directory failed"; return false; }
    // 计数或数组 RVA 异常即判畸形导出目录，防止后续大量分页读取或越界索引。
    if (!ed.NumberOfNames || !ed.AddressOfNames || !ed.AddressOfNameOrdinals ||
        !ed.AddressOfFunctions || ed.NumberOfNames > 65536 || ed.NumberOfFunctions > 65536) {
        why = "malformed export directory"; return false;
    }
    // 按页读取名称 RVA、名称序号、函数 RVA 三个数组；任一失败即放弃解析，避免用残缺数组求索引。
    std::vector<uint32_t> names(ed.NumberOfNames), ords(ed.NumberOfNames), funcs(ed.NumberOfFunctions);
    // 分别按 NumberOfNames / NumberOfFunctions 乘 4 字节读取，单次长度受 65536 上限约束。
    if (!rread(hp, m.base + ed.AddressOfNames, names.data(), names.size() * 4) ||
        !rread(hp, m.base + ed.AddressOfNameOrdinals, ords.data(), ords.size() * 4) ||
        !rread(hp, m.base + ed.AddressOfFunctions, funcs.data(), funcs.size() * 4)) {
        why = "read export arrays failed"; return false;
    }
    // 按名称逐项搜索；先确认名称字符串 RVA 落在导出目录区间内，防止越界读。
    uint32_t ord = 0; bool hit = false;
    for (uint32_t i = 0; i < ed.NumberOfNames; i++) {
        // 名称字符串须在导出目录内；逐字节读避免跨页整块读失败，上限 255 字节。
        if (names[i] < edRva || names[i] >= edRva + edSz) continue;
        // 逐字节读到 NUL 或 255 字节，nb 预先清零，保证比较时以 NUL 结尾。
        char nb[256] = {};
        bool ok = true;
        for (size_t k = 0; k < 255; k++) {
            uint8_t ch = 0;
            // 每次只读 1 字节，规避名称字符串跨页时整块 ReadProcessMemory 短读。
            if (!rread(hp, m.base + names[i] + k, &ch, 1)) { ok = false; break; }
            if (ch == 0) break;
            nb[k] = (char)ch;
        }
        // 名称精确匹配后取对应序号并结束搜索；读取中断或不等则继续下一项。
        if (ok && exp_name == nb) { ord = ords[i]; hit = true; break; }
    }
    // 未命中或序号超出函数数组范围即判导出不存在或序号非法。
    if (!hit || ord >= ed.NumberOfFunctions) { why = "export not found or ordinal invalid"; return false; }
    // 由序号取函数 RVA；RVA 为 0 表示空条目，不能打补丁。
    uint32_t frva = funcs[ord];
    if (!frva) { why = "zero function RVA"; return false; }
    // 转发导出的函数 RVA 落在导出目录区间内，本工具不支持跟随转发。
    // 转发导出的函数 RVA 落在导出目录区间内，本工具不支持跟随转发。
    if (frva >= edRva && frva < edRva + edSz) { why = "forwarded export is not supported"; return false; }
    // 读取节表前先限制节数 1..96，避免异常节数导致过大的远程读取与遍历。
    uint16_t nsec = nt.FileHeader.NumberOfSections;
    if (!nsec || nsec > 96) { why = "bad section count"; return false; }
    // 节表起点 = 模块基址 + e_lfanew + PE 签名(4) + COFF 头(20) + SizeOfOptionalHeader。
    std::vector<IMAGE_SECTION_HEADER> sec(nsec);
    // 按节数 × sizeof(IMAGE_SECTION_HEADER) 一次读取完整节表。
    uintptr_t secOff = m.base + lf + 4 + sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    if (!rread(hp, secOff, sec.data(), sec.size() * sizeof(IMAGE_SECTION_HEADER))) {
        why = "read section table failed"; return false;
    }
    // 遍历节表寻找名为 .text 且具备代码/执行特征的节；节名固定 8 字节需补 NUL 后比较。
    for (const auto& s : sec) {
        // IMAGE_SECTION_HEADER.Name 不保证 NUL 结尾，拷贝到 9 字节缓冲后再 strcmp。
        char nm[9] = {}; std::memcpy(nm, s.Name, 8);
        if (std::strcmp(nm, ".text") != 0) continue;
        // 可用长度取磁盘原始数据与内存虚拟大小的较小者，避免把未落盘区域当作可写前导。
        // 可用长度取 min(SizeOfRawData, VirtualSize)，并保证 14 字节补丁不越界。
        // 同时保证 14 字节补丁完全位于该节可用范围内，不跨节覆盖相邻数据。
        uint32_t usable = std::min(s.SizeOfRawData, s.Misc.VirtualSize);
        // 要求节带 CODE|EXECUTE 特征、frva 落在该节内且剩余可用字节 >=14。
        if ((s.Characteristics & (IMAGE_SCN_CNT_CODE | IMAGE_SCN_MEM_EXECUTE)) &&
            frva >= s.VirtualAddress && (uint64_t)(frva - s.VirtualAddress) + 14 <= usable) {
            // 命中后一并输出远程入口绝对地址、函数 RVA 与 .text 三个布局字段并返回成功。
            out.entry = m.base + frva; out.rva = frva;
            out.text_rva = s.VirtualAddress; out.text_raw = s.PointerToRawData; out.text_size = usable;
            return true;
        }
    }
    // 无节满足条件：按 E_VERIFY 报告入口不在 .text 可用范围或剩余不足 14 字节。
    why = "export entry not inside .text with >=14 usable bytes"; return false;
}
```
条件：见卡头前提；本段另需目标句柄具备 `PROCESS_VM_READ`，模块为 AMD64 PE32+ 且导出名存在于非转发导出表中。
检测/噪声：分页 `ReadProcessMemory` 读取目标模块内存，可被 Sysmon 10 `ProcessAccess`（`GrantedAccess` 含 `0x10`）与 ETW-TI 记录；只读操作不改写目标代码页。

### 9. 磁盘前导完整性校验与补丁恢复守卫

`disk_prologue_ok` 把远程入口 14 字节与自建 DLL 磁盘副本按 `PointerToRawData + (RVA - VirtualAddress)` 换算偏移后逐字节比对，排除已有钩子或错模块；`PatchGuard` 以 RAII 方式持有原 14 字节与页保护，在 `restore`/析构时临时改 `PAGE_READWRITE` 写回、刷新指令缓存并恢复旧保护。返回 `bool` 与失败原因；恢复失败由调用方记 `restore.fail` 退出 2。

```cpp
// ThreadlessInject.cpp 第 9/11 段：磁盘前导完整性校验与补丁恢复守卫
// 本段完成磁盘 DLL 前导完整性核对与失败恢复守卫，确保只改自建且未打补丁的测试导出。
// 导出函数完整性校验：远程入口 14 字节须与自建 DLL 磁盘副本一致，排除已有钩子或热补丁。
// disk_prologue_ok：比对远程入口 14 字节与自建 DLL 磁盘副本对应偏移是否逐字节一致。
// 输入磁盘路径 path、导出布局 e 与远程读回的 remote14，输出原因 why；
// 返回 true 表示一致；读取失败、偏移越界或不一致返回 false 并写 why，
// 调用方按 E_VERIFY(3)（不一致/越界）或 E_INTERNAL/E_PERM（磁盘读取失败）处理。
static bool disk_prologue_ok(const std::wstring& path, const ExpInfo& e,
                             const uint8_t remote14[14], std::string& why) {
    // 以 64 MiB 为上限读取磁盘 DLL；路径已由 find_lab_module 确认位于自建 --lab-dir 下。
    std::vector<uint8_t> disk; DWORD err = 0;
    // 读取失败或空文件无法核对，拒绝继续打补丁。
    if (!read_file(path, 64ULL * 1024 * 1024, disk, err) || disk.empty()) {
        why = "read local DLL disk copy failed"; return false;
    }
    // 磁盘偏移 = .text PointerToRawData + (函数 RVA - .text VirtualAddress)，与内存 RVA 一一映射。
    uint32_t off = e.text_raw + (e.rva - e.text_rva);
    // 偏移加 14 超出磁盘文件长度即结构异常，拒绝比对。
    if ((uint64_t)off + 14 > disk.size()) { why = "disk prologue offset out of range"; return false; }
    // 逐字节 memcmp 排除已有 inline hook、热补丁或加载了不同版本 DLL。
    if (std::memcmp(disk.data() + off, remote14, 14) != 0) {
        why = "remote export prologue differs from disk (existing hook or wrong file)"; return false;
    }
    return true;
}
// RAII 守卫：只要 14 字节跳转已写入，任何失败与超时路径都尝试恢复原字节与原保护。
// PatchGuard：RAII 守卫，持有目标句柄、入口地址、页对齐区间、原 14 字节与原保护。
// active=true 表示远程页保护已被改动，析构时必须尝试恢复；不抛异常。
// restore() 可主动调用，成功返回 true 并清 active 以避免析构重复恢复。
struct PatchGuard {
    // hp 为目标句柄，entry 为导出入口，page/page_len 为覆盖 14 字节的页对齐区间。
    HANDLE hp = nullptr; uintptr_t entry = 0, page = 0; size_t page_len = 0;
    // orig 保存替换前的 14 字节原指令；old_prot 为 VirtualProtectEx 首页返回的旧保护。
    uint8_t orig[14] = {}; DWORD old_prot = 0; bool active = false;
    // restore：临时把 .text 页改 PAGE_READWRITE，写回原 14 字节，刷新指令缓存后恢复旧保护。
    // 无输入，返回 true 表示保护修改与原字节写回均成功；active 无论结果都置 false。
    // 失败分支：任一 API 失败返回 false，调用方按恢复失败（E_INTERNAL，退出 2）记日志。
    bool restore() {
        // 守卫未激活或句柄为空时无需恢复，直接返回成功。
        if (!active || !hp) return true;
        // tmp/dummy 接收中间与最终旧保护值；先临时开 RW 以写回原指令。
        DWORD tmp = 0, dummy = 0;
        // 临时改页保护为 PAGE_READWRITE；失败则跳过写回，但仍尝试恢复 old_prot。
        bool ok = VirtualProtectEx(hp, (LPVOID)page, page_len, PAGE_READWRITE, &tmp) != 0;
        // 写回保存的 14 字节原指令，rwrite 同时核对实际写入字节数。
        if (ok) ok = rwrite(hp, entry, orig, 14);
        // 必须刷新指令缓存，否则 CPU 可能继续执行已缓存的 FF 25 跳转指令。
        FlushInstructionCache(hp, (LPCVOID)page, page_len);
        // 恢复 .text 页原保护，把 RWX 窗口收敛；dummy 接收本次临时保护的原值。
        VirtualProtectEx(hp, (LPVOID)page, page_len, old_prot, &dummy);
        // 清除激活标志避免析构重复恢复，返回原字节写回是否成功。
        active = false; return ok;
    }
    // 析构：仅当守卫仍 active 时调用 restore，保证异常或提前 return 路径也尽力恢复目标代码。
    ~PatchGuard() { if (active) restore(); }
};
```
条件：见卡头前提；本段另需目标模块磁盘副本仍可读且与加载映像一致，原 14 字节不含已有跳转。
检测/噪声：读磁盘 DLL 属本地文件访问；守卫仅在失败或超时恢复路径触发 `VirtualProtectEx`/`WriteProcessMemory`/`FlushInstructionCache` 回滚，不产生独立于主流程的系统遥测类别。

### 10. 无远程线程注入主流程 run

`run` 串联目标架构与护栏校验、自建模块与导出定位、暂存区（`+0` 标记 / `+16` 前导桩 / 其后测试桩）分配与 W^X 切换、14 字节 `FF 25` 绝对跳转打补丁与页保护恢复、轮询远程标记等待目标自然调用，以及恢复原字节与清理。全程不申请 `PROCESS_CREATE_THREAD`、不创建线程/APC、不改线程上下文；返回 0 表示触发并恢复完成，1/3 为参数与校验失败，2 为运行期或超时失败，4 为权限拒绝。触发后无法确认在途调用已 `ret`，默认保留暂存区至自测进程退出，仅 `--free-alloc` 在静置后释放。

```cpp
// ThreadlessInject.cpp 第 10/11 段：无远程线程注入主流程 run
// ------------------------------ 主流程 ------------------------------
// run：无远程线程注入主流程。输入合并配置 o 与测试桩字节 sc；返回 0 表示触发、恢复与清理完成，
// 1/3 为参数与校验失败，2 为运行期/超时/恢复失败，4 为权限拒绝。
// 全程不调用 CreateRemoteThread/NtCreateThreadEx/QueueUserAPC/SetThreadContext；
// 补丁写入后由 PatchGuard 负责所有中途失败与超时路径的原字节与原保护恢复。
static int run(const Opt& o, const std::vector<uint8_t>& sc) {
    // 目标护栏：先以 PROCESS_QUERY_LIMITED_INFORMATION 校验镜像路径与架构，
    // 再以 0x1438 打开目标（不含 PROCESS_CREATE_THREAD=0x2，即不创建远程线程）。
    // 先以 PROCESS_QUERY_LIMITED_INFORMATION(0x1000) 取查询句柄，仅用于镜像与架构校验。
    HANDLE hq = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, o.pid);
    if (!hq) { log_win("target.check", GetLastError(), "OpenProcess(query)"); return 2; }
    // QueryFullProcessImageNameW 取完整镜像路径，imgn 为输入输出字符数，供系统进程护栏比对。
    wchar_t img[MAX_PATH]; DWORD imgn = MAX_PATH;
    if (!QueryFullProcessImageNameW(hq, 0, img, &imgn)) { log_win("target.check", GetLastError(), "QueryFullProcessImageNameW"); CloseHandle(hq); return 2; }
    // 命中系统关键进程或系统目录：退出 1（E_ARG），不申请内存权限也不终止目标。
    if (forbidden_image(std::wstring(img, imgn))) { log_fail(1, "E_ARG", "target.check", "forbidden system process image"); CloseHandle(hq); return 1; }
    // IsWow64Process2 输出 pProcessMachine；非 WOW64 时为 IMAGE_FILE_MACHINE_UNKNOWN，随后关闭查询句柄。
    USHORT pm = IMAGE_FILE_MACHINE_UNKNOWN, nm = 0;
    if (!IsWow64Process2(hq, &pm, &nm)) { log_win("target.check", GetLastError(), "IsWow64Process2"); CloseHandle(hq); return 2; }
    CloseHandle(hq);
    // WOW64 目标需 32 位载荷，本卡仅支持 AMD64，按 E_VERIFY 退出 3。
    if (pm != IMAGE_FILE_MACHINE_UNKNOWN) { log_fail(3, "E_VERIFY", "arch.fail", "target is WOW64, AMD64 shellcode required"); return 3; }
    // 主句柄掩码 0x1438 = QUERY_INFORMATION|QUERY_LIMITED_INFORMATION|VM_READ|VM_WRITE|VM_OPERATION，不含 0x2(CREATE_THREAD)。
    const DWORD kAccess = PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION |
                          PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_VM_OPERATION; // 0x1438
    // 以 0x1438 打开自建测试进程；拒绝访问归 4（E_PERM，含 PPL/受保护进程），其余归 2。
    HANDLE hp = OpenProcess(kAccess, FALSE, o.pid);
    if (!hp) { log_win("target.check", GetLastError(), "OpenProcess(vm)"); return 2; }
    log_line("INFO", 1, "target.check", 0, "target AMD64 process opened with VM access only");
    // abs_dir 归一化 --lab-dir，find_lab_module 强制目标模块位于其下；未命中归 E_VERIFY(3) 或 E_PERM(4)。
    std::wstring lab = abs_dir(u8w(o.lab_dir));
    if (lab.empty()) { log_fail(1, "E_ARG", "module.found", "lab_dir cannot be resolved"); CloseHandle(hp); return 1; }
    ModInfo mod; DWORD merr = 0;
    if (!find_lab_module(o.pid, u8w(o.module), lab, mod, merr)) {
        // Toolhelp32 快照拒绝访问归 4，其余未找到归 3；失败即关闭主句柄返回。
        int rc = (merr == ERROR_ACCESS_DENIED) ? 4 : 3;
        log_fail(rc, rc == 4 ? "E_PERM" : "E_VERIFY", "module.found", "lab module not found under --lab-dir", merr);
        CloseHandle(hp); return rc;
    }
    // find_export 解析远程 PE32+ 导出表定位入口与 .text 布局；rread 读回待恢复的原 14 字节。
    ExpInfo ex; std::string why;
    if (!find_export(hp, mod, o.exp, ex, why)) { log_fail(3, "E_VERIFY", "export.resolve", why); CloseHandle(hp); return 3; }
    uint8_t orig14[14];
    if (!rread(hp, ex.entry, orig14, 14)) { log_win("export.verify", GetLastError(), "ReadProcessMemory(export entry)"); CloseHandle(hp); return 2; }
    // 拒绝入口已是 FF 25 / E9 / EB 的既有跳转，并与磁盘 14 字节逐字节比对。
    // 三类既有跳转形态与磁盘差异均判为入口已被改写，拒绝覆盖以免破坏既有钩子或热补丁。
    if ((orig14[0] == 0xFF && orig14[1] == 0x25) || orig14[0] == 0xE9 || orig14[0] == 0xEB ||
        !disk_prologue_ok(mod.path, ex, orig14, why)) {
        log_fail(3, "E_VERIFY", "export.verify", why.empty() ? "export entry already patched" : why);
        CloseHandle(hp); return 3;
    }
    // export.resolve 记录 RVA 与远程绝对入口地址，不含测试桩字节。
    char eb[96];
    std::snprintf(eb, sizeof eb, "export resolved: rva=0x%lx entry=0x%llx",
                  (unsigned long)ex.rva, (unsigned long long)ex.entry);
    log_line("INFO", 1, "export.resolve", 0, eb);
    // 暂存区布局：+0 四字节零标记，+16 前导桩，其后为 <SHELLCODE_FILE> 字节。
    // 前导桩 22 字节：F3 0F 1E FA(endbr64, CET IBT) + 50(push rax) +
    // 48 B8 <8字节标记地址>(mov rax, imm64) + C7 00 01 00 00 00(mov dword[rax],1) +
    // 58(pop rax)：仅写标记，不改 rax 与标志位，随后落入用户测试桩。
    // 暂存区布局常量：+0 为 4 字节零标记，+16 为 22 字节前导桩（endbr64 + push rax + mov rax,imm64 + mov dword[rax],1 + pop rax）。
    const size_t kPreludeOff = 16;
    const uint8_t kTpl[22] = { 0xF3,0x0F,0x1E,0xFA, 0x50, 0x48,0xB8,0,0,0,0,0,0,0,0,
                               0xC7,0x00,0x01,0x00,0x00,0x00, 0x58 };
    // total = 前导偏移(16) + 前导桩(22) + 测试桩长度；标记在 +0，前导桩入口在 +16，其后为用户测试桩。
    const size_t total = kPreludeOff + sizeof(kTpl) + sc.size();
    // VirtualAllocEx 先以 PAGE_READWRITE 分配私有内存，便于写标记、前导桩与测试桩。
    LPVOID rb = VirtualAllocEx(hp, nullptr, total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!rb) { log_win("staging.ok", GetLastError(), "VirtualAllocEx"); CloseHandle(hp); return 2; }
    uintptr_t base = (uintptr_t)rb;
    // 拷贝前导模板并把 marker_addr 填入 mov rax, imm64 的立即数字段（48 B8 之后偏移 7）。
    uint8_t pre[sizeof(kTpl)]; std::memcpy(pre, kTpl, sizeof pre);
    uint64_t marker_addr = (uint64_t)base; // 标记位于 +0；立即数在 48 B8 之后偏移 7
    std::memcpy(pre + 7, &marker_addr, 8);
    // zero4 是 +0 处四字节零标记；三段写入任一失败即释放暂存区并关句柄返回 2/4。
    uint8_t zero4[4] = {};
    bool sok = rwrite(hp, base, zero4, 4) &&
               rwrite(hp, base + kPreludeOff, pre, sizeof pre) &&
               rwrite(hp, base + kPreludeOff + sizeof pre, sc.data(), sc.size());
    // 暂存区写入失败：立即 VirtualFreeEx 释放，不触碰模块 .text。
    if (!sok) { log_win("write.fail", GetLastError(), "WriteProcessMemory(staging)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2; }
    DWORD old_alloc = 0;
    // 暂存区 RW -> RX（W^X）：执行权限与写权限不共存；标记页仍可读回。
    // RW -> RX 落实 W^X（执行与写权限不共存）；标记页仍可读回；失败先释放暂存区再返回 2/4。
    if (!VirtualProtectEx(hp, rb, total, PAGE_EXECUTE_READ, &old_alloc)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(staging RX)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    (void)old_alloc;
    log_line("INFO", 1, "staging.ok", 0, "remote staging RX ready", "", (long long)total);
    // 14 字节 x64 绝对跳转 FF 25 00 00 00 00 <8字节小端地址> = jmp qword ptr [rip+0]。
    // 不能用 5 字节 E9 rel32：x64 下它是 RIP 相对 ±2 GiB，无法保证到达 VirtualAllocEx
    // 返回的任意 64 位地址；48 B8 <imm64>; FF E0 虽可达但破坏 rax，需额外保存恢复。
    // jmp14 = FF 25 00 00 00 00 + 8 字节小端绝对地址（jmp qword ptr [rip+0]），不依赖 RIP 相对距离且不改通用寄存器。
    uint8_t jmp14[14] = { 0xFF,0x25,0x00,0x00,0x00,0x00, 0,0,0,0,0,0,0,0 };
    // 跳转指向 base+16（前导桩入口）；page/page_len 按页大小把可能跨页的 14 字节扩展为页对齐保护区间。
    uint64_t dst = (uint64_t)(base + kPreludeOff);
    std::memcpy(jmp14 + 6, &dst, 8);
    SYSTEM_INFO si{}; GetSystemInfo(&si);
    size_t ps = si.dwPageSize ? si.dwPageSize : 4096;
    uintptr_t page = ex.entry & ~((uintptr_t)ps - 1);
    size_t page_len = (size_t)(((ex.entry + 14 + ps - 1) & ~((uintptr_t)ps - 1)) - page); // 跨页时覆盖两页
    DWORD old_prot = 0;
    // 构造 PatchGuard 并登记句柄、入口、页区间与原 14 字节；此时 active=false，尚未激活恢复职责。
    PatchGuard g;
    g.hp = hp; g.entry = ex.entry; g.page = page; g.page_len = page_len;
    std::memcpy(g.orig, orig14, 14);
    // 改模块 .text 页为 PAGE_EXECUTE_READWRITE(0x40) 并写入跳板。
    // 临时把覆盖 14 字节的页改 PAGE_EXECUTE_READWRITE(0x40)；失败则释放暂存区返回 2/4。
    if (!VirtualProtectEx(hp, (LPVOID)page, page_len, PAGE_EXECUTE_READWRITE, &old_prot)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(text RWX)"); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    // 保存首页旧保护并激活守卫；此后任何失败都经 g.restore() 尽力回到原状态。
    g.old_prot = old_prot; g.active = true; // 保护已改，后续失败由守卫恢复
    // old_prot 须含执行位（PAGE_EXECUTE/READ/WRITE/WRITECOPY 组合）；lpflOldProtect 仅返回首页值，假定各页一致。
    const DWORD exec_bits = PAGE_EXECUTE | PAGE_EXECUTE_READ |
                            PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    // 旧保护不可执行说明模块布局异常或策略拦截：记 E_VERIFY，守卫恢复页保护后退出 3。
    if (!(old_prot & exec_bits)) { // lpflOldProtect 只返回第一页旧保护，假定 .text 各页一致
        log_fail(3, "E_VERIFY", "protect.fail", "module .text original protection is not executable");
        g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 3;
    }
    // 写入 14 字节绝对跳转；rwrite 核对实际传输字节数，短写按失败处理。
    if (!rwrite(hp, ex.entry, jmp14, sizeof jmp14)) {
        log_win("write.fail", GetLastError(), "WriteProcessMemory(export entry)"); g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    // 修改代码后必须刷新指令缓存，否则 CPU 可能执行旧缓存指令；失败只记 WARN。
    // 改代码后必须 FlushInstructionCache 否则 CPU 可能执行旧缓存指令；失败仅记 flush.warn 并继续。
    if (!FlushInstructionCache(hp, (LPCVOID)page, page_len)) {
        log_line("WARN", 2, "flush.warn", 0, "FlushInstructionCache failed; verify on lab host", "E_INTERNAL: FlushInstructionCache failed");
    }
    DWORD dummy = 0;
    // 立刻恢复 .text 页旧保护把 RWX 窗口压到最短；失败时守卫兜底恢复并返回 2/4。
    if (!VirtualProtectEx(hp, (LPVOID)page, page_len, old_prot, &dummy)) {
        log_win("protect.fail", GetLastError(), "VirtualProtectEx(text restore)"); g.restore(); VirtualFreeEx(hp, rb, 0, MEM_RELEASE); CloseHandle(hp); return 2;
    }
    log_line("INFO", 1, "patch.ok", 0, "14-byte absolute jmp installed and module page protection restored");
    // 触发等待：不创建线程，轮询远程标记由 0 变非 0。标记置位证明自然调用已执行
    // 前导桩，但不保证测试桩已 ret 返回；--settle-ms 只是降低在途调用风险的静置期。
    // 用 GetTickCount64 单调时钟做等待窗口，轮询远程 +0 标记由 0 变非 0（hit）并检测目标退出（dead）。
    uint64_t t0 = GetTickCount64();
    uint32_t marker = 0; bool hit = false, dead = false;
    while (GetTickCount64() - t0 < o.wait_ms) {
        DWORD rd = 0;
        // 只读 4 字节标记且须 got==4；读取失败或短读视为目标已退出，跳出等待。
        if (!ReadProcessMemory(hp, (LPCVOID)base, &marker, 4, &rd) || rd != 4) { dead = true; break; }
        if (marker != 0) { hit = true; break; }
        // WaitForSingleObject(hp,0) 零超时检测目标存活，Sleep(20) 控制轮询间隔与内存读取开销。
        if (WaitForSingleObject(hp, 0) == WAIT_OBJECT_0) { dead = true; break; }
        Sleep(20); // 20 ms 轮询间隔，避免高频读进程内存
    }
    // 目标已退出：地址空间由系统回收，跳过恢复与释放，清守卫标志后关句柄返回 2。
    if (dead) { // 目标已退出，地址空间由系统回收，不恢复也不释放
        log_line("WARN", 2, "trigger.target_exit", 2, "target exited during wait; skip restore and free", "E_INTERNAL");
        g.active = false; CloseHandle(hp); return 2;
    }
    // 超时未触发：入口未被执行，g.restore() 恢复原字节与保护后释放暂存区，记 E_TIMEOUT 并退出 2。
    if (!hit) { // 超时未调用：入口未被进入，恢复原字节与保护后释放暂存区
        bool ok = g.restore();
        // 按恢复结果选择级别/事件/短码：成功记 restore.ok + E_TIMEOUT，失败记 restore.fail + E_INTERNAL，rc 均为 2。
        log_line(ok ? "INFO" : "ERROR", ok ? 1 : 3, ok ? "restore.ok" : "restore.fail", 2,
                 ok ? "original bytes restored after wait timeout" : "failed to restore original bytes",
                 ok ? "E_TIMEOUT" : "E_INTERNAL");
        if (VirtualFreeEx(hp, rb, 0, MEM_RELEASE)) log_line("INFO", 1, "alloc.freed", 0, "remote staging freed");
        CloseHandle(hp); return 2;
    }
    // 标记置位只证明前导桩已运行，不保证测试桩已 ret；--settle-ms 静置后恢复入口，恢复失败不释放暂存区。
    log_line("INFO", 1, "trigger.hit", 0, "natural export call observed via remote marker");
    if (o.settle_ms) Sleep(o.settle_ms);
    if (!g.restore()) { // 恢复失败时不释放暂存区，避免打断可能仍在执行的调用
        log_line("ERROR", 3, "restore.fail", 2, "failed to restore export prologue after hit", "E_INTERNAL");
        CloseHandle(hp); return 2;
    }
    log_line("INFO", 1, "restore.ok", 0, "original 14 bytes and page protection restored");
    // 默认保留暂存区：无法确认最后进入前导桩的调用已 ret，提前 VirtualFreeEx 会造成在途调用访问已释放页；
    // 仅显式 --free-alloc 在静置后释放，释放失败记 alloc.freed WARN 而不强杀目标。
    if (o.keep_alloc) {
        // 默认保留暂存区：入口已恢复，但无法确认最后一个进入前导桩的调用已 ret，
        // 提前 VirtualFreeEx 会造成在途调用访问已释放页；由自建测试进程退出时回收。
        log_line("INFO", 1, "alloc.kept", 0, "remote staging intentionally kept until lab target exits");
    } else if (VirtualFreeEx(hp, rb, 0, MEM_RELEASE)) {
        log_line("INFO", 1, "alloc.freed", 0, "remote staging freed after settle");
    } else {
        log_line("WARN", 2, "alloc.freed", 2, "VirtualFreeEx failed; staging left in target", "E_INTERNAL: VirtualFreeEx failed");
    }
    // 关闭目标句柄并返回 0；守卫 active 已清 false，析构只做句柄闭环。
    CloseHandle(hp); return 0;
}
```
条件：见卡头前提；本段另需目标为同架构非 PPL/受保护的自建进程且稳定调用 `--export`，句柄权限为 `0x1438`（不含 `0x2`），载荷为自备无害位置无关测试桩；动作前须显式 `--lab-ack`，`.text` 原保护须含执行位。
检测/噪声：Sysmon 10 `ProcessAccess`（`GrantedAccess=0x1438`，前置查询为 `0x1000`）、Sysmon 7 `ImageLoaded`（自建 DLL，磁盘哈希不变）、不产生 Sysmon 8 `CreateRemoteThread`；`.text` 页短暂 `PAGE_EXECUTE_READWRITE` 与导出入口 14 字节 `FF 25` 补丁、`MEM_PRIVATE` 可执行暂存页构成内存侧特征；ETW-TI 可观测 `VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`FlushInstructionCache` 等调用，受保护提供程序默认不可见。

### 11. 程序入口、自检分支与异常兜底

`wmain` 先解析命令行并处理 `--help`，再合并配置、读取并校验 1 B–16 MiB 的测试桩，输出 `payload.loaded`；`--selftest` 到此结束且退出 0，动作路径要求显式 `--lab-ack` 后调用 `run`。配置、文件校验与注入返回码按 0–4 原样透传，未捕获标准/非标准异常写 `fatal`（`E_INTERNAL`）并退出 2。

```cpp
// ThreadlessInject.cpp 第 11/11 段：程序入口、自检分支与异常兜底
// wmain：程序入口（UTF-16 宽字符命令行）。先解析 CLI 并处理 --help，再合并配置、
// 读取并校验 1 B..16 MiB 的测试桩，最后按 --selftest 分派到离线自检或主注入流程。
// 返回 0 表示 --help/--selftest 通过/注入成功；1/2/3/4 为配置、校验、运行期或权限失败；
// 未捕获异常兜底为 2（E_INTERNAL）。本函数不直接操作目标进程。
int wmain(int argc, wchar_t** argv) {
    // 命令行纯语法解析优先于配置合并；未知参数或缺值直接以 E_ARG 退出 1。
    Cli c; int rc = parse_cli(argc, argv, c); if (rc) return rc;
    // --help 只打印用法后退出 0，不校验目标 PID，不读取测试桩，也不打开进程。
    if (c.help) {
        // 用法文本列出全部选项；输出固定写 stderr，避免污染 stdout 管道。
        fputs("ThreadlessInject (R-C2X-26): --pid <TARGET_PID> --shellcode <SHELLCODE_FILE> "
              "--lab-ack [--config <CONFIG_FILE>] [--log-level DEBUG|INFO|WARN|ERROR] [--module 名称] "
              "[--export 名称] [--lab-dir 路径] [--wait-ms 毫秒] [--settle-ms 毫秒] "
              "[--free-alloc] [--selftest]\n", stderr);
        return 0;
    }
    // resolve 按四级优先级合并占位符与白名单选项并校验；返回非 0 时原样透传退出码。
    Opt o; rc = resolve(c, o); if (rc) return rc;
    // 测试桩限制 1 B..16 MiB：不存在归 E_NOT_FOUND(1)，I/O 错误归 E_INTERNAL(2)，空或超限归 E_VERIFY(3)。
    // 测试桩 1 B..16 MiB；不存在归 E_NOT_FOUND(1)，空或超限归 E_VERIFY(3)，I/O 归 E_INTERNAL(2)。
    std::vector<uint8_t> sc; DWORD err = 0;
    // u8w 把配置中的 UTF-8 路径转为宽字符；read_file 以 16 MiB 上限一次读入测试桩。
    if (!read_file(u8w(o.sc), 16ULL * 1024 * 1024, sc, err)) {
        // 文件不存在或路径不存在映射退出 1（E_NOT_FOUND），其他读取错误映射 2（E_INTERNAL）。
        int r = (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) ? 1 : 2;
        // payload.load 失败事件带短码与 GetLastError 数值，不打印测试桩字节。
        log_fail(r, r == 1 ? "E_NOT_FOUND" : "E_INTERNAL", "payload.load", "shellcode file read failed", err); return r;
    }
    // 空测试桩无法满足「无害位置无关且以 ret 返回」约定，按 E_VERIFY 退出 3。
    if (sc.empty()) { log_fail(3, "E_VERIFY", "payload.load", "shellcode file is empty"); return 3; }
    // payload.loaded 的 bytes 字段只记测试桩长度，不记录内容与哈希。
    log_line("INFO", 1, "payload.loaded", 0, "shellcode loaded", "", (long long)sc.size());
    // --selftest 仅做配置合并与测试桩读取校验，不打开进程、不分配或改写内存，成功后退出 0。
    if (c.selftest) { log_line("INFO", 1, "selftest.ok", 0, "selftest passed: config and shellcode verified; no process touched"); return 0; }
    // 执行动作前必须显式给 --lab-ack 确认隔离靶场授权；缺确认按 E_ARG 退出 1。
    if (!c.lab_ack) { log_fail(1, "E_ARG", "fatal", "missing --lab-ack for authorized isolated lab"); return 1; }
    // 将已合并配置与测试桩交主流程；try/catch 兜底所有未捕获异常。
    try { return run(o, sc); }
    // 标准异常兜底：写 fatal（E_INTERNAL）并返回 2，不输出异常堆栈。
    catch (const std::exception& e) { log_line("ERROR", 3, "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL"); return 2; }
    // 非标准异常兜底：同样写 fatal 并返回 2，不输出未知异常内容。
    catch (...) { log_line("ERROR", 3, "fatal", 2, "unexpected non-standard exception", "E_INTERNAL"); return 2; }
}
```
条件：见卡头前提；本段另需 `stderr` 可写以输出用法与日志，正式动作须由命令行/`CSKF_*`/JSON 显式提供 `<TARGET_PID>` 与 `<SHELLCODE_FILE>` 并带 `--lab-ack`。
检测/噪声：工具进程启动产生 Sysmon 1 / 安全日志 4688（命令行含 `--pid`/`--shellcode`/`--lab-ack`）；`--help`、`--selftest` 与参数错误分支不打开目标进程，不改写远程内存。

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
