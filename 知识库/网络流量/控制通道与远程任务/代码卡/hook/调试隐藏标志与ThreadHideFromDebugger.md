# PEB/线程隐藏标志与 NtSetInformationThread(ThreadHideFromDebugger)（R-C2X-225）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）；`ntdll.dll` 的 `NtQueryInformationProcess`/`NtSetInformationThread`/`NtQueryInformationThread` 在运行时经 `GetProcAddress` 解析，不链接 `ntdll.lib` ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机内运行，无需跨进程权限；`ntdll.dll` 位于 System32 且导出三个原生 API；当前进程的 PEB 字段可读、当前线程支持 `ThreadHideFromDebugger` 查询 ｜ 动作：`NtQueryInformationProcess(ProcessBasicInformation=0) 取 PebBaseAddress → 读 PEB.BeingDebugged(x64 0x2) 与 NtGlobalFlag(0xBC)、ProcessHeap 的 Flags(0x70)/ForceFlags(0x74) → 执行 ProcessDebugPort(7)/ProcessDebugObjectHandle(30)/ProcessDebugFlags(31) 基线查询 → 按 <DEBUG_FLAGS_MASK> 清零 PEB 标志（只读页临时 VirtualProtect 并恢复）→ NtSetInformationThread(ThreadHideFromDebugger=<HIDE_THREAD_CLASS>) → NtQueryInformationThread 验证 → 复核反调试查询并恢复 PEB 字段` ｜ 占位符：`<PEB_OFFSET_SET>`、`<DEBUG_FLAGS_MASK>`、`<HIDE_THREAD_CLASS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-225，是完整可编译的 C++17 单文件教学实现，源文件保存为 `调试隐藏标志与ThreadHideFromDebugger.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内运行：从 `ntdll.dll` 运行时解析 `NtQueryInformationProcess`、`NtSetInformationThread`、`NtQueryInformationThread`，用 `ProcessBasicInformation(0)` 取得 PEB 基址，读取并（默认模式下）清零 `PEB.BeingDebugged` 与 `PEB.NtGlobalFlag` 的掩码位，读取 `ProcessHeap` 的 `Flags`/`ForceFlags` 观察调试堆特征，对照 `ProcessDebugPort(7)`、`ProcessDebugObjectHandle(30)`、`ProcessDebugFlags(31)` 三项查询，再对当前线程调用 `NtSetInformationThread(ThreadHideFromDebugger=0x11)` 并用 `NtQueryInformationThread` 验证，最后复核 PEB 与内核侧查询并写回 PEB 原值。用途是在隔离靶场中说明「用户态 PEB 标志」「调试堆特征」「线程隐藏」「内核侧调试查询」分别读的是哪一层数据、各自在什么条件下生效，以及防守方可以从哪些遥测与行为差异观察这类调试规避。

程序不附加调试器、不跨进程读写、不修改系统 DLL、不写注册表、不联网、不持久化；`--observe-only` 只做查询与打印，不写 PEB、不调用 `NtSetInformationThread`；`--selftest` 只用内存数据做纯逻辑断言，不调用原生 API、不访问 PEB（配置层仍按 D02 先合并 `--config`/环境变量/JSON）。PEB 字段改写仅存在于当前进程内存，正常收尾或异常展开时由守卫写回原值，进程退出即消失；`ThreadHideFromDebugger` 按公开资料为只能置位、不能通过再次调用清除的标志，程序只做置位与查询验证，不提供「取消隐藏」步骤，线程/进程结束后才消失。示例只使用本机进程与占位符，不含真实域名、公网 IP、密钥、令牌、绝对地址或第三方进程信息；默认配置中的偏移与掩码仅为 Windows 10/11 x64 教学值，换系统版本或体系结构前须重新核对。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [检测映射：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/检测映射.md)、[机制与源码拆解：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/机制与源码拆解.md)、[上游原文说明](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/README.md) 与其中的 [pafish debuggers.c](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/pafish/pafish/debuggers.c)，以及 [T1622 Debugger Evasion 原子测试](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1622/T1622.md) 与 [沙箱与调试器检测命令卡](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/沙箱与调试器检测.md)；同目录相近卡见 [进程缓解策略探测](进程缓解策略探测.md) 与 [ntdll 逐函数脱钩恢复](ntdll逐函数脱钩恢复.md)，目录导航见 [代码卡 README](../README.md)。本卡为静态撰写、头文件与公开资料文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **PEB 定位、偏移集合与版本差异**。`NtQueryInformationProcess(GetCurrentProcess(), ProcessBasicInformation(0), &pbi, sizeof(pbi), NULL)` 返回 `PROCESS_BASIC_INFORMATION`，其中 `PebBaseAddress` 是后续所有字段读取的锚点；x64 下该结构按 8 字节对齐为 48 字节，本卡用自有结构体并在 `_WIN64` 下 `static_assert(sizeof == 48)` 固定布局。Windows 10/11 x64 上本卡使用的偏移为：`PEB.BeingDebugged` `0x02`（1 字节）、`PEB.NtGlobalFlag` `0xBC`（4 字节）、`PEB.ProcessHeap` `0x30`（指针）、`Heap.Flags` `0x70`、`Heap.ForceFlags` `0x74`；x86 上 `NtGlobalFlag` 为 `0x68`、`ProcessHeap` 为 `0x18`、堆内为 `0x0C`/`0x10`，`BeingDebugged` 同为 `0x02`。偏移属于未文档化的内部布局，随体系结构与 Windows 版本变化，不能把本卡数值直接当成跨版本常量；`<PEB_OFFSET_SET>` 选择 `x64`（默认）或 `x86`，后者只作对照，64 位构建在配置校验阶段即以退出码 1（`E_ARG`）拒绝 `x86`，避免用错偏移读写 PEB。
2. **读取校验与只读页临时改保护**。程序不直接解引用 PEB 指针，而是先用 `VirtualQuery` 逐区域确认目标范围 `MEM_COMMIT`、非 `PAGE_GUARD` 且可读，再 `memcpy` 读取；不可读或 PEB 为空按退出码 3（`E_VERIFY`）拒绝。写入时要求区间落在单页内（`BeingDebugged` 与 `NtGlobalFlag` 都在 PEB 首页，堆字段在堆首页），先 `VirtualQuery` 记录当前 `Protect`：常见进程的 PEB 页已是 `PAGE_READWRITE`，直接写入并记 `temp_protect=0`；若该页被硬化或安全产品改为只读，则以 `VirtualProtect(pageBase, pageSize, PAGE_READWRITE, &old)` 临时放行、写入后立即恢复 `old`，并记 `temp_protect=1`。`VirtualProtect` 被拒（`ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`）按退出码 4（`E_PERM`），恢复旧保护失败按退出码 2（`E_INTERNAL`）；本卡不尝试绕过写保护、不跨进程操作，也不写 PEB 以外区域。
3. **`NtGlobalFlag` 掩码、调试堆语义与不回写堆头**。`PEB.NtGlobalFlag` 是进程级调试堆标志位集合，反调试检查常看 `FLG_HEAP_ENABLE_TAIL_CHECK`（`0x10`）、`FLG_HEAP_ENABLE_FREE_CHECK`（`0x20`）、`FLG_HEAP_VALIDATE_PARAMETERS`（`0x40`），即掩码 `0x70`；本卡默认 `<DEBUG_FLAGS_MASK>` 为 `0x70`，写入值为 `当前值 & ~mask`，写入后重读并检查掩码位全为 0，否则按 `E_VERIFY`（退出 3）失败。`ProcessHeap` 的判定是只读的：`Flags` 去掉 `HEAP_GROWABLE`（`0x00000002`）后仍有位，或 `ForceFlags != 0`，即记 `debug_heap=1`；本卡不改写堆头。需要注意：清零 `PEB.NtGlobalFlag` 只影响之后读取该 PEB 字段的检查，不会回溯修改已创建 `ProcessHeap` 的 `Flags`/`ForceFlags`（堆头在建堆时由当时标志派生），也**不影响内核调试器**与内核侧反调试查询；因此仅清 PEB 字段不足以消除「堆头检查」，而检查内核调试状态更不受它影响。
4. **`NtSetInformationThread(ThreadHideFromDebugger)` 的范围与局限**。调用形式为 `NtSetInformationThread(GetCurrentThread(), 0x11, NULL, 0)`，只隐藏**当前线程**，进程内其他线程需要各自调用；验证用 `NtQueryInformationThread(GetCurrentThread(), 0x11, &hidden, sizeof(BOOLEAN), NULL)`，`hidden != FALSE` 才算通过，未置位或查询失败按 `E_VERIFY`（退出 3）结束，拒绝访问按 `E_PERM`（退出 4）。返回成功并不保证调试器一定「忽略」所有异常或断点：已附加的用户态调试器仍可能收到部分事件、硬件断点与内核调试器不受该标志影响，不同调试器与 Windows build 的行为可能不同；本卡只把 `NtQueryInformationThread` 返回的隐藏位作为验证依据，不声称调试器已经失效。按公开资料该标志置位后不能通过再次调用清除，本卡的清理只写回 PEB 字段，线程隐藏状态保留到当前线程/进程结束。`<HIDE_THREAD_CLASS>` 默认 `0x11`，允许 `0x01`–`0x7F` 以对照其他信息类；非 `0x11` 类虽可能调用成功，但后续仍按 `0x11` 验证，通常以 `E_VERIFY` 失败，参数非法/信息类被拒也按 `E_VERIFY` 处理。
5. **三项 `NtQueryInformationProcess` 反调试查询的判读与层级**。`ProcessDebugPort(7)` 正常为 `0`，被用户态调试时通常返回全 1（x64 为 `0xFFFFFFFFFFFFFFFF`，本卡按非 0 判定）；`ProcessDebugObjectHandle(30)` 在无调试对象时返回 `STATUS_PORT_NOT_SET`（`0xC0000353`），这是正常分支而非失败，只有成功返回非空句柄才判定存在调试对象，且探测到的句柄不调用 `CloseHandle`，避免影响可能存在的调试会话；`ProcessDebugFlags(31)` 返回 `0` 表示存在调试器，正常进程返回 `1`（`NoDebugInherit`）。这三项查询读的是内核侧进程状态，与 `PEB.BeingDebugged`/`NtGlobalFlag` 和线程隐藏标志属于不同层：本卡在清零 PEB 与隐藏线程之后再次执行三项查询并比较原始返回值，正常情况下结果不变（`kernel_queries_unchanged=1`），这正是把它们放在同一张卡里对照的目的。受保护进程、跨权限边界或部分系统策略会对查询返回 `STATUS_ACCESS_DENIED`/`STATUS_PRIVILEGE_NOT_HELD`，本卡按退出码 4（`E_PERM`）结束，不尝试提权；若 `NtQueryInformationProcess`/`NtQueryInformationThread` 被调试器或安全产品钩子改写，日志只能如实记录本次返回，不能证明系统真实状态。
6. **失败分支与不可观测边界**。除偏移错配与写保护被拒外，主要失败面还包括：`ntdll.dll` 不在 System32 或导出地址不在其映像内（`E_VERIFY`）；`PEB.ProcessHeap` 为空或字段不可读（`E_VERIFY`，空指针时跳过堆判定）；写入跨页（`E_VERIFY`）；`NtQueryInformationProcess`/`NtQueryInformationThread` 返回权限类状态（`E_PERM`）或其他负状态（`E_VERIFY`）；`NtSetInformationThread` 返回信息类非法/参数非法（`E_VERIFY`）；置位后查询仍为假（`E_VERIFY`）；正常收尾写回 PEB 失败（`peb.restore_failed`，随后退出 4 `E_PERM`，析构路径只记 WARN 不覆盖原异常）。`PEB.BeingDebugged` 为 0 或掩码位本就为 0 时，本卡按幂等处理，只记 `bytes=0` 日志而不写页；`--observe-only` 不触碰任何写入路径。
7. **占位符、配置与自检语义**。`<PEB_OFFSET_SET>`、`<DEBUG_FLAGS_MASK>`、`<HIDE_THREAD_CLASS>` 为本卡按需求行新增，复用前应登记 D02 第 2 节并同步 D18 术语表；`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02。四层优先级为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。命令行语法/范围错误、合并后枚举或数值越界、掩码为 0、显式配置不存在或为目录退出 1（`E_ARG`）；JSON 语法、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；JSON 字段非字符串、环境变量数值解析失败退出 3（`E_VERIFY`）；配置读取被拒与原生查询/写入被拒退出 4（`E_PERM`）；其他系统调用失败退出 2（`E_INTERNAL`）。`--selftest` 在按 D02 合并配置后只验证偏移表、数值解析、掩码/堆/状态码纯函数、四层优先级与 JSON 解析，不调用 ntdll、不访问 PEB。
8. **日志与输出约定**。`stdout` 输出 `[config]`、`[baseline]`、`[after]`、`[verdict]` 等 UTF-8 文本行，旧控制台先 `chcp 65001` 或重定向到文件查看；`stderr` 输出 D02 JSON Lines（`component` 固定 `dbgflags`）。`msg`/`err` 只含阶段名、字段值、掩码、信息类、计数、NTSTATUS 十六进制与错误短码，**不打印 PEB 地址、堆地址、句柄值、配置文件原文或主机信息**。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`ntdll.resolved`、`peb.baseline`、`heap.baseline`、`antidebug.query`、`thread.query`、`peb.clear`、`peb.verify`、`thread.hide`、`thread.verify`、`result.summary`、`peb.restore`、`peb.restore_failed`（WARN）、`probe.ok`、`selftest.begin`、`selftest.ok`、`fatal`。这些是**本程序自产日志**，不是系统遥测，也不等同于 Sysmon/ETW 事件。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 已有项；`<PEB_OFFSET_SET>`、`<DEBUG_FLAGS_MASK>`、`<HIDE_THREAD_CLASS>` 为按需求行新增（未写入 D02 第 2 节固定表，跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡不使用 `<TARGET_PID>`，所有操作都在当前进程内完成。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PEB_OFFSET_SET>`（本卡新增） | enum，默认 `x64`；允许 `x64`、`x86`；x64 构建拒绝 `x86` | `peb_offset_set` | `CSKF_PEB_OFFSET_SET` | `CSKF_PEB_OFFSET_SET_DEFAULT` | `--peb-offset-set` | 选择 PEB/ProcessHeap 偏移集合；`x64` 取值见易错点 1；其他值退出 1（`E_ARG`），`x86` 在 x64 构建退出 1（`E_ARG`） |
| `<DEBUG_FLAGS_MASK>`（本卡新增） | string（`0x` 十六进制或十进制），默认 `"0x70"`，范围 `0x1`–`0xFFFFFFFF` | `debug_flags_mask` | `CSKF_DEBUG_FLAGS_MASK` | `CSKF_DEBUG_FLAGS_MASK_DEFAULT` | `--debug-flags-mask` | 清零 `PEB.NtGlobalFlag` 的位掩码；默认清 `0x10`/`0x20`/`0x40` 三个堆检查位；0 或越界退出 1（`E_ARG`），环境变量层解析失败退出 3（`E_VERIFY`） |
| `<HIDE_THREAD_CLASS>`（本卡新增） | string（`0x` 十六进制或十进制），默认 `"0x11"`，范围 `0x01`–`0x7F` | `hide_thread_class` | `CSKF_HIDE_THREAD_CLASS` | `CSKF_HIDE_THREAD_CLASS_DEFAULT` | `--hide-thread-class` | `NtSetInformationThread` 信息类；默认 `0x11` 为 `ThreadHideFromDebugger`；验证固定查询 `0x11`，非 `0x11` 类通常验证失败退出 3（`E_VERIFY`） |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象，拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（不扩展 D02 占位符表）：`--observe-only`（只查询与打印，不写 PEB、不调用 `NtSetInformationThread`）、`--selftest`（纯逻辑离线自检，不调用原生 API、不访问 PEB）、`--help`（打印用法后退出 0，不读配置、不写日志）。合并顺序为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；命令行或环境变量已给出的字段优先于 JSON，JSON 类型不符与未知字段在文件层处理。失败分类：未知参数/缺值、命令行取值格式或范围非法、合并后枚举非法或数值越界、掩码为 0、显式配置不存在或为目录退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；JSON 已知字段非字符串、环境变量数值解析失败、`--selftest` 断言失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；配置读取的其他 I/O 失败退出 2（`E_INTERNAL`）。配置阶段先完成日志级别合并并设置阈值，再输出 `config.default_missing`/`config.unknown_field` 与 `config.loaded`。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据、主机名或地址）：

```json
{
  "peb_offset_set": "x64",
  "debug_flags_mask": "0x70",
  "hide_thread_class": "0x11",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；默认配置文件不存在时跳过 JSON 层并记 `config.default_missing`（WARN）；三个数值型字段在 JSON 中写字符串，支持 `0x` 十六进制与十进制；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问调用方指定文件，不改 PEB、不调用 ntdll；`config.loaded` 只记合并后的级别、偏移集合名、掩码、信息类、自检/只读标记与是否加载 JSON，不打印配置原文、PEB 地址或未知字段值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `dbgflags`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（PEB 写入字节数或 BOOLEAN 长度）、`duration_ms`（本卡不使用 `duration_ms`）。

一条虚构的成功流程日志示例（时间戳与取值均为示意值，不是实测输出；为展示写入路径按“基线下已附加调试器”的假想场景给出，正常未调试进程的写入多为幂等空操作）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"dbgflags","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO offset_set=x64 flags_mask=0x00000070 hide_class=0x00000011 selftest=0 observe_only=0 json=1"}
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"dbgflags","event":"ntdll.resolved","session_id":"","task_id":"","rc":0,"msg":"ntdll native exports resolved from System32"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"dbgflags","event":"peb.baseline","session_id":"","task_id":"","rc":0,"msg":"offset_set=x64 being_debugged=1 nt_global_flag=0x00000070 peb_protect=0x00000004"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"dbgflags","event":"heap.baseline","session_id":"","task_id":"","rc":0,"msg":"heap_flags=0x00000022 force_flags=0x00000000 debug_heap=1"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"dbgflags","event":"antidebug.query","session_id":"","task_id":"","rc":0,"msg":"phase=baseline port=0xffffffffffffffff object_status=0x00000000 object_present=1 debug_flags=0x00000000 debugged=1"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"dbgflags","event":"thread.query","session_id":"","task_id":"","rc":0,"msg":"phase=baseline hidden=0"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"dbgflags","event":"peb.clear","session_id":"","task_id":"","rc":0,"msg":"being_debugged cleared: before=1 after=0 temp_protect=0","bytes":1}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"dbgflags","event":"peb.clear","session_id":"","task_id":"","rc":0,"msg":"nt_global_flag cleared: before=0x00000070 after=0x00000000 mask=0x00000070 temp_protect=0","bytes":4}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"dbgflags","event":"peb.verify","session_id":"","task_id":"","rc":0,"msg":"being_debugged=0 nt_global_flag=0x00000000 masked_bits_clear=1"}
{"ts":"2026-12-23T08:00:00.133Z","level":"INFO","component":"dbgflags","event":"thread.hide","session_id":"","task_id":"","rc":0,"msg":"NtSetInformationThread status=0x00000000 class=0x00000011"}
{"ts":"2026-12-23T08:00:00.134Z","level":"INFO","component":"dbgflags","event":"thread.verify","session_id":"","task_id":"","rc":0,"msg":"NtQueryInformationThread reports hidden=1","bytes":1}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"dbgflags","event":"antidebug.query","session_id":"","task_id":"","rc":0,"msg":"phase=after port=0xffffffffffffffff object_status=0x00000000 object_present=1 debug_flags=0x00000000 debugged=1"}
{"ts":"2026-12-23T08:00:00.137Z","level":"INFO","component":"dbgflags","event":"thread.query","session_id":"","task_id":"","rc":0,"msg":"phase=after hidden=1"}
{"ts":"2026-12-23T08:00:00.138Z","level":"INFO","component":"dbgflags","event":"result.summary","session_id":"","task_id":"","rc":0,"msg":"peb_masked_bits_clear=1 thread_hidden=1 kernel_queries_unchanged=1"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"dbgflags","event":"peb.restore","session_id":"","task_id":"","rc":0,"msg":"PEB restore complete; original values in place"}
{"ts":"2026-12-23T08:00:00.141Z","level":"INFO","component":"dbgflags","event":"probe.ok","session_id":"","task_id":"","rc":0,"msg":"probe finished; PEB restored, thread hide persists until process exit"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件（如 `2>probe.jsonl`），用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；失败时最后一条为 `fatal`，`err` 含短码与原因。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg`/`err` 只含字段值、掩码、信息类、NTSTATUS、计数与错误短码，不含 PEB 地址、堆地址、句柄值、配置原文或密钥。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 断言全部通过；`--observe-only` 只读查询完成；默认流程完成 PEB 写入/复核、线程隐藏验证、前后查询对照与 PEB 恢复 |
| 1 | `E_ARG` | 未知参数或缺值；`--log-level` 非枚举；`--peb-offset-set` 非 `x64`/`x86`，或 x64 构建选择 `x86`；`--debug-flags-mask` 为 0、非数字或溢出；`--hide-thread-class` 非数字或不在 `1..0x7f`；合并后枚举/范围非法；显式 `--config`/`CSKF_CONFIG` 不存在或为目录；JSON 字符串字段的数值格式非法 |
| 2 | `E_INTERNAL` | 配置读取的 `GetFileSizeEx`/`ReadFile` 失败（非权限）；`writeBytes` 恢复旧保护失败；`main` 兜底未预期 C++ 异常或未知异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；JSON 已知字段非字符串、环境变量数值解析失败、`ntdll.dll` 不在 System32 或导出不在其映像内、PEB 为空或字段不可读、PEB `ProcessHeap` 字段不可读、写入跨页、`NtSetInformationThread` 信息类/参数非法或其他负状态、置位后查询为假、`NtQueryInformationProcess`/`NtQueryInformationThread` 其他负状态、`--selftest` 断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件/路径访问被拒；PEB 只读页 `VirtualProtect(PAGE_READWRITE)` 被拒；原生查询或 `NtSetInformationThread` 返回 `STATUS_ACCESS_DENIED`/`STATUS_PRIVILEGE_NOT_HELD`（如受保护进程拒绝查询）；正常收尾 PEB 写回失败后退出 4（`peb.restore_failed` 记录原因）；本卡未使用 `E_AUTH` |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 调试隐藏标志与ThreadHideFromDebugger.cpp kernel32.lib`（MSVC 19.3x x64 及以上，VS 2022 x64 工具集；Windows SDK 10.0.22621，`_WIN32_WINNT=0x0A00` 已在源文件内定义；`kernel32.lib` 提供 `VirtualQuery`/`VirtualProtect`/`GetModuleHandleW`/`GetProcAddress`/`CreateFileW` 等，无额外依赖；输出 `调试隐藏标志与ThreadHideFromDebugger.exe`，编译产物不提交）。

校验：`调试隐藏标志与ThreadHideFromDebugger.exe --selftest`（离线纯逻辑自检：先按 D02 合并配置，自检段不调用 `NtQueryInformationProcess`/`NtSetInformationThread`/`NtQueryInformationThread`，不读写 PEB，不读文件；期望 `stdout` 输出 `selftest ok: total=31 failed=0 no_ntdll_call=1` 或同类摘要、退出码 0；随后在隔离靶场以 `--observe-only` 先只读观察基线，再以默认模式验证写入与恢复；`stdout` 为 UTF-8，旧控制台先 `chcp 65001` 或用 `> table.txt` 保存查看；`stderr` 可用 `2>probe.jsonl` 后 `jq -c . probe.jsonl` 校验）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `调试隐藏标志与ThreadHideFromDebugger.cpp`。第 1–2 段为编译开关、常量/偏移表、原型与日志；第 3–4 段为严格 JSON 解析；第 5–6 段为命令行、配置读取与四层合并；第 7 段为 ntdll 解析与安全读写；第 8–9 段为 PEB/堆/反调试查询、写入动作与恢复守卫；第 10 段为文本输出；第 11 段为离线自检；第 12 段为主流程与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译开关、常量、偏移表与原生 API 原型

本段给出 `调试隐藏标志与ThreadHideFromDebugger.cpp` 的编译前提、头文件集合、编译期默认宏、NTSTATUS 与信息类常量、x64/x86 偏移表、`PROCESS_BASIC_INFORMATION` 布局、`NtApi` 函数指针表与 `CardError`。默认宏只在未通过编译参数覆盖时生效；偏移表把体系结构相关数值集中在一处，x64 结构体大小用 `static_assert` 锁定。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 1/12 段：文件头、编译开关、常量、偏移表与原生 API 原型
// 调试隐藏标志与ThreadHideFromDebugger（PEB 标志清零与线程隐藏）—— R-C2X-225 单文件教学实现（仅自有进程）
// 用途：NtQueryInformationProcess(ProcessBasicInformation) 取 PEB → 读改 BeingDebugged/NtGlobalFlag、
//       读取 ProcessHeap Flags/ForceFlags、对照 DebugPort/DebugObjectHandle/DebugFlags 查询 →
//       NtSetInformationThread(ThreadHideFromDebugger=0x11) → NtQueryInformationThread 验证。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--peb-offset-set、--debug-flags-mask、--hide-thread-class、
//       --log-level、--observe-only、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；原生 API 以函数指针从 ntdll.dll 运行时解析。
// 输出：stdout 为 UTF-8 说明表；stderr 为 D02 JSON Lines 日志；退出码 0–4。
// 边界：仅当前自有进程；不附加调试器、不跨进程读写、不联网；不执行真实恶意载荷。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 及以上：VirtualQuery/VirtualProtect 与 ntdll 导出行为
#endif
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <utility>
#include <vector>

namespace {
// 编译期默认值（D02 四层优先级的兜底层，运行时可由命令行、环境变量、JSON 覆盖）。
#ifndef CSKF_PEB_OFFSET_SET_DEFAULT
#define CSKF_PEB_OFFSET_SET_DEFAULT "x64"
#endif
#ifndef CSKF_DEBUG_FLAGS_MASK_DEFAULT
#define CSKF_DEBUG_FLAGS_MASK_DEFAULT "0x70"
#endif
#ifndef CSKF_HIDE_THREAD_CLASS_DEFAULT
#define CSKF_HIDE_THREAD_CLASS_DEFAULT "0x11"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// 配置与日志上限：配置最大 1 MiB（D02）；单条日志 msg 截断长度按第 4.1 节。
constexpr long long kMaxCfgBytes = 1048576;
constexpr size_t kMaxMsgBytes = 256;
// ntdll 原生状态码（NTSTATUS）常量；不依赖 winternl.h 的枚举，避免与 SDK 头文件重复定义。
constexpr NTSTATUS kStatusSuccess = 0;
constexpr NTSTATUS kStatusInvalidInfoClass = static_cast<NTSTATUS>(0xC0000003);
constexpr NTSTATUS kStatusInvalidParameter = static_cast<NTSTATUS>(0xC000000D);
constexpr NTSTATUS kStatusAccessDenied = static_cast<NTSTATUS>(0xC0000022);
constexpr NTSTATUS kStatusPrivilegeNotHeld = static_cast<NTSTATUS>(0xC0000061);
constexpr NTSTATUS kStatusPortNotSet = static_cast<NTSTATUS>(0xC0000353);
// NtQueryInformationProcess 信息类：0 取 PEB 基址；7/30/31 为三项反调试查询。
constexpr ULONG kProcessBasicInformation = 0;
constexpr ULONG kProcessDebugPort = 7;
constexpr ULONG kProcessDebugObjectHandle = 30;
constexpr ULONG kProcessDebugFlags = 31;
// NtSetInformationThread/NtQueryInformationThread 信息类：0x11 = ThreadHideFromDebugger。
constexpr ULONG kThreadHideFromDebugger = 0x11;
constexpr ULONG kMaxThreadInfoClass = 0x7F;
// 堆标志：HEAP_GROWABLE 是普通堆的基线位，其余位或 ForceFlags 非 0 表示调试堆特征。
constexpr ULONG kHeapGrowable = 0x00000002;
// 偏移集合：PEB 与 ProcessHeap 内部字段随体系结构与 Windows 版本变化，x64 数值对应 Windows 10/11。
struct OffsetSet {
    const char* name;      // 集合名："x64" 或 "x86"
    ULONG beingDebugged;   // PEB.BeingDebugged 字节偏移（x64 0x02，x86 0x02）
    ULONG ntGlobalFlag;    // PEB.NtGlobalFlag 32 位字段偏移（x64 0xBC，x86 0x68）
    ULONG processHeap;     // PEB.ProcessHeap 指针偏移（x64 0x30，x86 0x18）
    ULONG heapFlags;       // Heap.Flags 偏移（x64 0x70，x86 0x0C）
    ULONG heapForceFlags;  // Heap.ForceFlags 偏移（x64 0x74，x86 0x10）
};
constexpr OffsetSet kOffsetSets[2] = {
    {"x64", 0x02, 0xBC, 0x30, 0x70, 0x74},
    {"x86", 0x02, 0x68, 0x18, 0x0C, 0x10},
};
// PROCESS_BASIC_INFORMATION：NtQueryInformationProcess(ProcessBasicInformation) 的输出缓冲。
// 字段顺序与 winternl.h 一致；x64 下编译器按 8 字节对齐补齐为 48 字节，必须与内核布局一致。
struct ProcessBasicInformation {
    NTSTATUS ExitStatus;                     // 进程退出状态（未退出时为 STATUS_PENDING）
    ULONG_PTR PebBaseAddress;                // PEB 基址，后续 PEB 字段读取的锚点
    ULONG_PTR AffinityMask;                  // 进程亲和性掩码
    LONG BasePriority;                       // 基本优先级
    ULONG_PTR UniqueProcessId;               // 进程 PID
    ULONG_PTR InheritedFromUniqueProcessId;  // 父进程 PID
};
#ifdef _WIN64
// 布局断言：若结构体因对齐或字段类型变化偏离 48 字节，构建期即失败，避免读到错位 PEB 指针。
static_assert(sizeof(ProcessBasicInformation) == 48, "x64 PROCESS_BASIC_INFORMATION layout");
#endif
// ntdll 导出函数原型：信息类用 ULONG，避免与 winternl.h 的枚举重复定义冲突。
using PFN_NtQueryInformationProcess = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using PFN_NtSetInformationThread = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, ULONG);
using PFN_NtQueryInformationThread = NTSTATUS (NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
// 运行时解析到的原生 API 表；任何入口为空都在解析阶段按 E_VERIFY 拒绝，避免调用空指针。
struct NtApi {
    PFN_NtQueryInformationProcess queryProcess = nullptr;
    PFN_NtSetInformationThread setThread = nullptr;
    PFN_NtQueryInformationThread queryThread = nullptr;
};
// CardError：受控异常，code 为 D02 退出码（0–4），shortCode 为 D02 错误短码，detail 写入 fatal 的 err。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;       // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；配置合并后设置
SYSTEM_INFO g_sysInfo{};  // 运行期系统信息，主要使用 dwPageSize 做 PEB 页临时改保护
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅当前进程内使用；`_WIN32_WINNT` 与 `WIN32_LEAN_AND_MEAN` 等宏在包含头文件前定义；x64 下 `sizeof(PROCESS_BASIC_INFORMATION)` 须为 48。
检测/噪声：无独立行为，随主流程（配置合并、PEB 查询与线程隐藏）触发；本段只有编译期声明与静态存储，不产生文件、进程、内存保护或原生 API 事件。

### 2. 日志级别、JSON 转义、时间戳与 JSON Lines 输出

本段实现 `stderr` 上的 D02 JSON Lines 日志：`levelOf` 把级别名映射为阈值，`jsonEscape`/`clipMsg` 负责单行与转义，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`hex32`/`hexU64`/`ntHex`/`winErr` 统一十六进制与错误展示，`emitLog` 按全局阈值写出固定字段与可选字段。`component` 固定为 `dbgflags`，空 `session_id`/`task_id` 与 `rc=0–4` 符合 D02；本卡不写 `remote_addr` 与 `duration_ms`。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 2/12 段：日志级别、JSON 转义、时间戳与 JSON Lines 输出
// levelOf：把日志级别名映射为 0..3 阈值；输入配置值或常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    // 四档逐一精确匹配；调用方传入的是非空常量或已校验字符串，不在此做大小写归一化。
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义文本中的引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        // 引号与反斜杠前加反斜杠；控制字符转为 \u00xx，其余可打印字符原样输出。
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// clipMsg：把文本裁剪到 ≤256 字节，避免把多字节 UTF-8 字符截半。
std::string clipMsg(const std::string& s) {
    if (s.size() <= kMaxMsgBytes) return s;
    size_t cut = kMaxMsgBytes - 3;
    // 若截断点落在 UTF-8 续字节（10xxxxxx）上则向前回退，保持输出仍是合法 UTF-8。
    while (cut > 0 && (static_cast<unsigned char>(s[cut]) & 0xC0) == 0x80) --cut;
    return s.substr(0, cut) + "...";
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（形如 2026-12-23T08:00:00.123Z），不使用本地时区。
std::string utcNow() {
    auto now = std::chrono::system_clock::now();
    // 取毫秒余数并单独格式化 3 位小数，避免依赖格式化库的小数秒支持。
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;
    std::time_t sec = std::chrono::system_clock::to_time_t(now);
    std::tm tm{};
    gmtime_s(&tm, &sec);  // MSVC 安全版本；失败时 tm 保持零值，仍输出可解析串
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday,
                  tm.tm_hour, tm.tm_min, tm.tm_sec, static_cast<int>(ms.count()));
    return std::string(buf);
}
// hex32：把 32 位值格式化为 0x 加 8 位十六进制，用于掩码、NtGlobalFlag 与堆标志日志。
std::string hex32(ULONG v) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lx", static_cast<unsigned long>(v));
    return std::string(b);
}
// hexU64：格式化 64 位无符号值为 0x 前缀十六进制（ProcessDebugPort 被调试时可能为全 1）。
std::string hexU64(unsigned long long v) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%llx", v);
    return std::string(b);
}
// ntHex：把 NTSTATUS 格式化为 0x 前缀的 8 位十六进制，便于在日志中对照状态码常量。
std::string ntHex(NTSTATUS st) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lx", static_cast<unsigned long>(static_cast<ULONG>(st)));
    return std::string(b);
}
// winErr：返回“Win32 error <十进制码>”形式的错误说明，只用于日志与异常 detail。
std::string winErr(DWORD e) {
    return "Win32 error " + std::to_string(static_cast<unsigned long>(e));
}
// ntOk：NT_SUCCESS 宏的等价物；NTSTATUS >= 0 表示成功，负值（最高位为 1）为错误。
bool ntOk(NTSTATUS st) { return st >= 0; }
// emitLog：按 D02 第 4 节向 stderr 写一行完整 JSON Lines；level 低于阈值时不输出。
// 固定字段：ts/level/component/event/session_id/task_id/rc/msg；可选 err/bytes/duration_ms。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    if (level < g_logLevel) return;  // 低于配置阈值的事件不落盘
    static const char* kLevelNames[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    // 先拼固定字段；空 session_id/task_id 与 rc 按 D02 第 4.1 节原样写入。
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + kLevelNames[level] +
        "\",\"component\":\"dbgflags\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(clipMsg(msg)) + "\"";
    // 可选字段仅在提供时追加，不写 null 占位，符合 D02 第 4.1 节。
    if (err && *err) line += ",\"err\":\"" + jsonEscape(clipMsg(err)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}";
    // 每条日志立即刷新，异常退出前最后一条 fatal 也能完整落入重定向文件。
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}
```
条件：见卡头前提；日志级别默认 `INFO`，配置合并后按 `log_level` 过滤；`stderr` 由调用方重定向，日志不写绝对地址、句柄、配置原文或密钥。
检测/噪声：无独立系统行为，随各业务段日志调用按级别触发；日志为本程序自产，不产生 Sysmon/ETW 事件，可用 `jq -c .` 校验每行 JSON。

### 3. UTF-8 校验、配置字段结构与 JSON 字符串解析

本段给出 `JsonConfig`、严格 `validUtf8` 与 JSON 解析游标 `JsonParser` 的字符串相关函数。解析器只收集本卡四个字段（`log_level`、`peb_offset_set`、`debug_flags_mask`、`hide_thread_class`），记录未知字段数量与首个字段名、已知字段非字符串的类型错误；`jsonParseString` 处理转义与 `\uXXXX`/代理对，`jsonReadHex4` 与 `jsonAppendUtf8` 分别负责码元读取与 UTF-8 编码。所有函数失败时返回 `false` 且不抛异常，由上层映射 `E_JSON` 或 `E_VERIFY`。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 3/12 段：UTF-8 校验、配置字段结构与 JSON 字符串解析
// JsonConfig：只收集本卡四个配置字段，并记录未知字段与类型不符情况；解析不修改文本。
struct JsonConfig {
    bool hasLogLevel = false; std::string logLevel;
    bool hasOffsetSet = false; std::string offsetSet;
    bool hasFlagsMask = false; std::string flagsMask;
    bool hasHideClass = false; std::string hideClass;
    int unknownCount = 0; std::string firstUnknown;
    bool badType = false; std::string badTypeKey;
};
// validUtf8：严格校验 UTF-8 字节序列（拒绝过长编码、代理项与超范围码点），配置文本先过此关。
bool validUtf8(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接通过；多字节序列先由首字节确定后续字节数与最小码点。
        if (c < 0x80) { ++i; continue; }
        size_t extra = 0; uint32_t cp = 0, minCp = 0;
        if ((c & 0xE0) == 0xC0) { extra = 1; cp = c & 0x1F; minCp = 0x80; }
        else if ((c & 0xF0) == 0xE0) { extra = 2; cp = c & 0x0F; minCp = 0x800; }
        else if ((c & 0xF8) == 0xF0) { extra = 3; cp = c & 0x07; minCp = 0x10000; }
        else return false;
        if (i + extra >= n) return false;  // 剩余字节不足，截断序列非法
        // 逐字节拼接低 6 位；任何续字节不符合 10xxxxxx 即拒绝。
        for (size_t k = 1; k <= extra; ++k) {
            unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3F);
        }
        // 拒绝过长编码、UTF-16 代理项与超过 U+10FFFF 的码点。
        if (cp < minCp || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += extra + 1;
    }
    return true;
}
// JsonParser：JSON 解析游标；只读引用配置文本，p 指向下一个待读字节。
struct JsonParser {
    const std::string& t;
    size_t p = 0;
    explicit JsonParser(const std::string& text) : t(text) {}
};
// jsonSkipWs：跳过 RFC 8259 允许的四种空白字符。
void jsonSkipWs(JsonParser& jp) {
    while (jp.p < jp.t.size() && (jp.t[jp.p] == ' ' || jp.t[jp.p] == '\t' ||
                                   jp.t[jp.p] == '\r' || jp.t[jp.p] == '\n')) ++jp.p;
}
// jsonReadHex4：读取 4 位十六进制码元；失败时不推进游标，只在成功时推进。
bool jsonReadHex4(JsonParser& jp, uint32_t& out) {
    if (jp.p + 4 > jp.t.size()) return false;
    uint32_t v = 0;
    for (int i = 0; i < 4; ++i) {
        char c = jp.t[jp.p + i]; unsigned d;
        // 分别接受数字、大小写十六进制字母，其他字符立即失败。
        if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
        else if (c >= 'a' && c <= 'f') d = 10u + static_cast<unsigned>(c - 'a');
        else if (c >= 'A' && c <= 'F') d = 10u + static_cast<unsigned>(c - 'A');
        else return false;
        v = (v << 4) | d;
    }
    jp.p += 4; out = v; return true;
}
// jsonAppendUtf8：把已校验码点编码为 UTF-8 追加到输出；不处理代理项（调用方已排除）。
void jsonAppendUtf8(std::string& out, uint32_t cp) {
    if (cp < 0x80) out += static_cast<char>(cp);
    else if (cp < 0x800) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xF0 | (cp >> 18));
        out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}
// jsonParseString：解析带转义的 JSON 字符串；支持 \uXXXX 与代理对，拒绝未转义控制字符。
bool jsonParseString(JsonParser& jp, std::string& out) {
    if (jp.p >= jp.t.size() || jp.t[jp.p] != '"') return false;
    ++jp.p; out.clear();
    while (jp.p < jp.t.size()) {
        unsigned char c = static_cast<unsigned char>(jp.t[jp.p++]);
        if (c == '"') return true;      // 遇到未转义闭合引号，字符串结束
        if (c < 0x20) return false;     // 未转义控制字符非法
        if (c != '\\') { out += static_cast<char>(c); continue; }
        // 反斜杠转义：标准单字符转义与 \uXXXX 四类；未知转义立即失败。
        if (jp.p >= jp.t.size()) return false;
        char e = jp.t[jp.p++];
        switch (e) {
            case '"': out += '"'; break;
            case '\\': out += '\\'; break;
            case '/': out += '/'; break;
            case 'b': out += '\b'; break;
            case 'f': out += '\f'; break;
            case 'n': out += '\n'; break;
            case 'r': out += '\r'; break;
            case 't': out += '\t'; break;
            case 'u': {
                uint32_t cp = 0;
                if (!jsonReadHex4(jp, cp)) return false;
                // 高代理后必须紧跟 \uDC00..\uDFFF 低代理，合并为补充平面码点。
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (jp.p + 1 >= jp.t.size() || jp.t[jp.p] != '\\' || jp.t[jp.p + 1] != 'u') return false;
                    jp.p += 2;
                    uint32_t lo = 0;
                    if (!jsonReadHex4(jp, lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    return false;  // 孤立低代理非法
                }
                jsonAppendUtf8(out, cp);
                break;
            }
            default: return false;
        }
    }
    return false;  // 文件在闭合引号前结束
}
```
条件：见卡头前提；本段只处理内存字符串，不访问文件与系统 API；`validUtf8` 拒绝过长编码、代理项与超范围码点，`jsonParseString` 拒绝未转义控制字符与孤立代理项。
检测/噪声：无独立行为，随配置合并与离线自检触发；本段不产生文件、网络或进程事件。

### 4. JSON 值跳过、顶层对象解析与配置文本入口

本段完成 JSON 解析器的其余部分：`jsonSkipNumber`/`jsonSkipValue` 按 RFC 8259 文法等量跳过数字、字符串、对象、数组与字面量，`jsonParseObject` 解析顶层对象并做重复键检查、已知字段收集与未知字段计数，`parseJsonConfig` 拒绝 BOM、空文件与非法 UTF-8 后进入解析。已知字段出现非字符串值时置 `badType` 并跳过原值，由 `loadConfig` 统一按 `E_VERIFY` 处理；所有语法/尾随内容问题按 `E_JSON` 处理。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 4/12 段：JSON 值跳过、顶层对象解析与配置文本入口
// jsonSkipNumber：按 RFC 8259 数字文法校验并前进游标；拒绝前导 +、前导 0 后跟数字与缺位小数/指数。
bool jsonSkipNumber(JsonParser& jp) {
    size_t start = jp.p;
    if (jp.p < jp.t.size() && jp.t[jp.p] == '-') ++jp.p;
    if (jp.p >= jp.t.size()) return false;
    // 整数部分：单个 0，或不以 0 开头的数字串。
    if (jp.t[jp.p] == '0') {
        ++jp.p;
    } else if (jp.t[jp.p] >= '1' && jp.t[jp.p] <= '9') {
        while (jp.p < jp.t.size() && std::isdigit(static_cast<unsigned char>(jp.t[jp.p]))) ++jp.p;
    } else {
        return false;
    }
    // 可选小数部分：小数点后至少一位数字。
    if (jp.p < jp.t.size() && jp.t[jp.p] == '.') {
        ++jp.p;
        size_t frac = jp.p;
        while (jp.p < jp.t.size() && std::isdigit(static_cast<unsigned char>(jp.t[jp.p]))) ++jp.p;
        if (jp.p == frac) return false;
    }
    // 可选指数部分：e/E 后可带正负号，但必须至少一位数字。
    if (jp.p < jp.t.size() && (jp.t[jp.p] == 'e' || jp.t[jp.p] == 'E')) {
        ++jp.p;
        if (jp.p < jp.t.size() && (jp.t[jp.p] == '+' || jp.t[jp.p] == '-')) ++jp.p;
        size_t exp = jp.p;
        while (jp.p < jp.t.size() && std::isdigit(static_cast<unsigned char>(jp.t[jp.p]))) ++jp.p;
        if (jp.p == exp) return false;
    }
    return jp.p > start;
}
// jsonSkipValue：跳过任意合法 JSON 值（对象/数组递归深度上限 32），只做语法校验不保留内容。
bool jsonSkipValue(JsonParser& jp, int depth) {
    if (depth > 32 || jp.p >= jp.t.size()) return false;
    char c = jp.t[jp.p];
    // 字符串直接复用 jsonParseString；对象与数组进入递归分支。
    if (c == '"') { std::string tmp; return jsonParseString(jp, tmp); }
    if (c == '{' || c == '[') {
        char close = (c == '{') ? '}' : ']';
        ++jp.p; jsonSkipWs(jp);
        if (jp.p < jp.t.size() && jp.t[jp.p] == close) { ++jp.p; return true; }  // 空容器
        for (;;) {
            jsonSkipWs(jp);
            // 对象成员先读键名、冒号；数组元素不需要键名。
            if (c == '{') {
                std::string key;
                if (!jsonParseString(jp, key)) return false;
                jsonSkipWs(jp);
                if (jp.p >= jp.t.size() || jp.t[jp.p] != ':') return false;
                ++jp.p; jsonSkipWs(jp);
            }
            if (!jsonSkipValue(jp, depth + 1)) return false;
            jsonSkipWs(jp);
            // 成员/元素之间用逗号分隔；遇到闭括号结束，其他字符非法。
            if (jp.p < jp.t.size() && jp.t[jp.p] == ',') { ++jp.p; continue; }
            if (jp.p < jp.t.size() && jp.t[jp.p] == close) { ++jp.p; return true; }
            return false;
        }
    }
    // 三个字面量要求完整匹配；数字交给 jsonSkipNumber。
    if (jp.t.compare(jp.p, 4, "true") == 0) { jp.p += 4; return true; }
    if (jp.t.compare(jp.p, 5, "false") == 0) { jp.p += 5; return true; }
    if (jp.t.compare(jp.p, 4, "null") == 0) { jp.p += 4; return true; }
    return jsonSkipNumber(jp);
}
// jsonParseObject：解析顶层对象并填充 JsonConfig；重复键、语法错误与尾随内容返回 false 并写 err。
// 已知字段只接受字符串值；非字符串置 badType 并跳过值，由 loadConfig 按 E_VERIFY(3) 拒绝。
bool jsonParseObject(JsonParser& jp, JsonConfig& out, std::string& err) {
    jsonSkipWs(jp);
    if (jp.p >= jp.t.size() || jp.t[jp.p] != '{') { err = "top-level value must be an object"; return false; }
    ++jp.p; jsonSkipWs(jp);
    std::vector<std::string> seen;  // 顶层键去重集合，重复键按 D02 拒绝
    if (jp.p < jp.t.size() && jp.t[jp.p] == '}') {
        ++jp.p;
    } else {
        for (;;) {
            jsonSkipWs(jp);
            std::string key;
            if (!jsonParseString(jp, key)) { err = "object key must be a string"; return false; }
            if (std::find(seen.begin(), seen.end(), key) != seen.end()) {
                err = "duplicate key: " + key; return false;
            }
            seen.push_back(key);
            jsonSkipWs(jp);
            if (jp.p >= jp.t.size() || jp.t[jp.p] != ':') { err = "missing ':' after key"; return false; }
            ++jp.p; jsonSkipWs(jp);
            // 按字段名区分已知字段与未知字段；未知字段仍要求值是合法 JSON。
            bool known = (key == "log_level" || key == "peb_offset_set" ||
                          key == "debug_flags_mask" || key == "hide_thread_class");
            if (known) {
                if (jp.p < jp.t.size() && jp.t[jp.p] == '"') {
                    std::string val;
                    if (!jsonParseString(jp, val)) { err = "invalid string for " + key; return false; }
                    // 按字段名写入对应成员，并置 hasX 标记供四层合并使用。
                    if (key == "log_level") { out.hasLogLevel = true; out.logLevel = val; }
                    else if (key == "peb_offset_set") { out.hasOffsetSet = true; out.offsetSet = val; }
                    else if (key == "debug_flags_mask") { out.hasFlagsMask = true; out.flagsMask = val; }
                    else { out.hasHideClass = true; out.hideClass = val; }
                } else {
                    // 已知字段值不是字符串：记录类型不符并跳过该值，保持后续字段可继续解析。
                    out.badType = true;
                    if (out.badTypeKey.empty()) out.badTypeKey = key;
                    if (!jsonSkipValue(jp, 0)) { err = "invalid value for " + key; return false; }
                }
            } else {
                // 未知字段：记计数与首字段名，语法仍需合法；不打印字段值。
                ++out.unknownCount;
                if (out.firstUnknown.empty()) out.firstUnknown = key;
                if (!jsonSkipValue(jp, 0)) { err = "invalid value for unknown key"; return false; }
            }
            jsonSkipWs(jp);
            if (jp.p < jp.t.size() && jp.t[jp.p] == ',') { ++jp.p; continue; }
            if (jp.p < jp.t.size() && jp.t[jp.p] == '}') { ++jp.p; break; }
            err = "expected ',' or '}'"; return false;
        }
    }
    jsonSkipWs(jp);
    if (jp.p != jp.t.size()) { err = "trailing content after object"; return false; }
    return true;
}
// parseJsonConfig：配置文本入口；拒绝 BOM、空文件与非法 UTF-8，再调用 jsonParseObject。
bool parseJsonConfig(const std::string& text, JsonConfig& out, std::string& err) {
    // UTF-8 BOM（EF BB BF）按 D02 拒绝，避免解析游标偏移。
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        err = "UTF-8 BOM not allowed"; return false;
    }
    if (text.empty()) { err = "empty config"; return false; }
    if (!validUtf8(text)) { err = "config is not valid UTF-8"; return false; }
    JsonParser jp(text);
    return jsonParseObject(jp, out, err);
}
```
条件：见卡头前提；配置文本 ≤1 MiB，顶层须为对象；重复键、尾随内容、BOM、空文件与非法 UTF-8 由本段拒绝；已知字段非字符串只标记 `badType` 由配置层转 `E_VERIFY`。
检测/噪声：无独立行为，随配置加载与离线自检触发；未知字段只记数量与首个字段名，不记录字段值。

### 5. 命令行选项、数值解析与四层取值优先级

本段定义命令行与最终配置结构、四层合并的纯函数 `resolveString`、支持 `0x` 十六进制或十进制的 `parseU32Flex`、偏移集合选择 `selectOffsets` 与命令行解析 `parseArgs`。`parseArgs` 只做语法与范围校验，未知参数、缺值或非法取值直接抛 `CardError(1,"E_ARG")`；`--help` 只置标志，`--selftest` 与 `--observe-only` 作为布尔开关，其余字段保留原始字符串供配置层与环境变量/JSON 合并。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 5/12 段：命令行选项、数值解析与四层取值优先级
// CliOptions：保存命令行给出的选项及是否显式出现；未出现的字段留给环境变量/JSON/默认值。
struct CliOptions {
    bool help = false;             // --help：打印用法后退出 0
    bool selftest = false;         // --selftest：离线纯逻辑自检
    bool observeOnly = false;      // --observe-only：只读查询，不写 PEB、不隐藏线程
    bool hasConfig = false;        // 是否显式给出 --config
    std::string configPath;        // --config 的值
    bool hasLogLevel = false;      // 是否显式给出 --log-level
    std::string logLevel;          // --log-level 的值
    bool hasOffsetSet = false;     // 是否显式给出 --peb-offset-set
    std::string offsetSet;         // --peb-offset-set 的值
    bool hasFlagsMask = false;     // 是否显式给出 --debug-flags-mask
    std::string flagsMask;         // --debug-flags-mask 的原始字符串
    bool hasHideClass = false;     // 是否显式给出 --hide-thread-class
    std::string hideClass;         // --hide-thread-class 的原始字符串
};
// Config：四层合并后的最终配置；掩码与信息类为解析后的数值，其余保留规范字符串。
struct Config {
    std::string configPath;        // 配置文件路径（默认 ./cskf.json）
    std::string logLevel;          // DEBUG/INFO/WARN/ERROR
    std::string offsetSet;         // x64 或 x86
    ULONG debugFlagsMask = 0x70;   // NtGlobalFlag 清零掩码，默认 0x70
    ULONG hideThreadClass = 0x11;  // NtSetInformationThread 信息类，默认 ThreadHideFromDebugger
    bool selftest = false;         // 是否进入 --selftest
    bool observeOnly = false;      // 是否只读模式
    bool jsonLoaded = false;       // 是否实际读取并解析了 JSON 文件层
};
// ValueSource：记录最终值来自哪一层，决定解析失败归 E_ARG(1) 还是 E_VERIFY(3)。
enum class ValueSource { Default, Json, Env, Cli };
// Resolved：字符串字段的合并结果与来源层。
struct Resolved { std::string value; ValueSource source = ValueSource::Default; };
// resolveString：按 D02 四层优先级取值：命令行 > 环境变量 > JSON > 编译期默认宏。
Resolved resolveString(bool cliHas, const std::string& cliVal,
                       bool envHas, const std::string& envVal,
                       bool jsonHas, const std::string& jsonVal,
                       const char* defVal) {
    // 任一层已给出即返回该层值与来源，后续层不覆盖已锁定值。
    if (cliHas) return {cliVal, ValueSource::Cli};
    if (envHas) return {envVal, ValueSource::Env};
    if (jsonHas) return {jsonVal, ValueSource::Json};
    return {std::string(defVal ? defVal : ""), ValueSource::Default};
}
// parseU32Flex：解析无符号 32 位整数，接受 0x/0X 十六进制或十进制；拒绝空串、负号、尾随字符与溢出。
bool parseU32Flex(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    size_t i = 0; unsigned base = 10;
    // 只有 "0x" 后至少 1 位十六进制时才按十六进制解析；否则交给十进制分支拒绝。
    if (s.size() > 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) { base = 16; i = 2; }
    uint64_t v = 0;
    for (; i < s.size(); ++i) {
        char c = s[i]; unsigned d;
        // 按进制接受数字与字母；出现其他字符（含符号、空白、尾随字符）立即失败。
        if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
        else if (base == 16 && c >= 'a' && c <= 'f') d = 10u + static_cast<unsigned>(c - 'a');
        else if (base == 16 && c >= 'A' && c <= 'F') d = 10u + static_cast<unsigned>(c - 'A');
        else return false;
        v = v * base + d;
        if (v > 0xFFFFFFFFull) return false;  // 超过 uint32 上限立即失败
    }
    out = static_cast<uint32_t>(v);
    return true;
}
// selectOffsets：校验偏移集合名仅允许 x64/x86；返回对应表项，非法返回 nullptr。
const OffsetSet* selectOffsets(const std::string& name) {
    // 仅两个允许集合；其他字符串返回空指针，由调用方按枚举非法拒绝。
    if (name == "x64") return &kOffsetSets[0];
    if (name == "x86") return &kOffsetSets[1];
    return nullptr;
}
// parseArgs：解析命令行；未知参数、缺值或取值格式/范围非法均抛 CardError(1,"E_ARG")。
// 输入 argc/argv，返回 CliOptions；--help 只置标志，由 run 在读取配置前处理。
CliOptions parseArgs(int argc, char** argv) {
    CliOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // 需要取值的选项统一走 nextValue：缺值直接按 E_ARG 拒绝。
        auto nextValue = [&]() -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
            return argv[++i];
        };
        // 布尔开关不取值；带值选项逐一校验长度、枚举或数值范围。
        if (a == "--help") { o.help = true; }
        else if (a == "--selftest") { o.selftest = true; }
        else if (a == "--observe-only") { o.observeOnly = true; }
        else if (a == "--config") {
            o.configPath = nextValue();
            if (o.configPath.empty() || o.configPath.size() > 260)
                throw CardError(1, "E_ARG", "--config path must be 1..260 chars");
            o.hasConfig = true;
        } else if (a == "--log-level") {
            o.logLevel = nextValue();
            if (levelOf(o.logLevel.c_str()) < 0)
                throw CardError(1, "E_ARG", "--log-level must be DEBUG/INFO/WARN/ERROR");
            o.hasLogLevel = true;
        } else if (a == "--peb-offset-set") {
            o.offsetSet = nextValue();
            if (!selectOffsets(o.offsetSet))
                throw CardError(1, "E_ARG", "--peb-offset-set must be x64 or x86");
            o.hasOffsetSet = true;
        } else if (a == "--debug-flags-mask") {
            o.flagsMask = nextValue(); uint32_t v = 0;
            // 掩码必须非 0；具体范围在合并后校验，命令行层先拒绝无法解析的值。
            if (!parseU32Flex(o.flagsMask, v) || v == 0)
                throw CardError(1, "E_ARG", "--debug-flags-mask must be a non-zero uint32 (hex or decimal)");
            o.hasFlagsMask = true;
        } else if (a == "--hide-thread-class") {
            o.hideClass = nextValue(); uint32_t v = 0;
            // 信息类限制在 1..0x7f；默认 0x11 为 ThreadHideFromDebugger。
            if (!parseU32Flex(o.hideClass, v) || v < 1 || v > kMaxThreadInfoClass)
                throw CardError(1, "E_ARG", "--hide-thread-class must be 1..0x7f (hex or decimal)");
            o.hasHideClass = true;
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + a);
        }
    }
    return o;
}
```
条件：见卡头前提；只解析参数文本，不读文件、不调用系统 API；未知参数/缺值、`--log-level` 非枚举、`--peb-offset-set` 非 `x64`/`x86`、掩码为 0 或非法、信息类不在 `1..0x7f` 均退出 1（`E_ARG`）。
检测/噪声：无独立行为，随主流程启动触发；本段不产生文件、进程、内存或网络事件。

### 6. 配置文件读取、四层合并与最终校验

本段实现 `widenPath`/`readConfigFile` 读取 ≤1 MiB 的 UTF-8 配置文件，以及 `loadConfig` 的四层合并与校验。文件层先于日志阈值确定，因此默认路径缺失与未知字段的 WARN 在合并完成后统一输出；`loadConfig` 负责集合文件路径优先级、JSON 语法/类型错误分类、环境变量解析失败归 `E_VERIFY`、数值/枚举越界归 `E_ARG`、`x86` 在 x64 构建上拒绝，并在最后记录 `config.loaded`。读取失败按访问被拒（4）、其他 I/O（2）、显式文件不存在/目录（1）区分。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 6/12 段：配置文件读取、四层合并与最终校验
// widenPath：把 UTF-8 路径转为 UTF-16；UTF-8 解码失败时回退当前 ANSI 代码页，空串返回空。
std::wstring widenPath(const std::string& s) {
    if (s.empty()) return std::wstring();
    int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    UINT cp = CP_UTF8; DWORD flags = MB_ERR_INVALID_CHARS;
    // 非 UTF-8 路径回退 ANSI 代码页，兼容本地命令行传入的普通路径。
    if (need <= 0) { cp = CP_ACP; flags = 0; need = MultiByteToWideChar(cp, flags, s.c_str(), -1, nullptr, 0); }
    if (need <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(cp, flags, s.c_str(), -1, &w[0], need);
    if (!w.empty() && w.back() == L'\0') w.pop_back();  // 去掉 -1 包含的结尾 NUL
    return w;
}
// readConfigFile：读取整份配置；返回 false 表示默认路径不存在（跳过文件层）。
// 显式路径不存在/目录、权限或大小错误抛出对应 CardError：E_ARG(1)/E_PERM(4)/E_INTERNAL(2)/E_JSON(3)。
bool readConfigFile(const std::string& path, bool explicitPath, std::string& out) {
    std::wstring wp = widenPath(path);
    if (wp.empty()) throw CardError(1, "E_ARG", "invalid config path encoding");
    // 先查属性，区分“不存在/目录/拒绝访问”，避免 CreateFile 吞掉具体原因。
    DWORD attrs = GetFileAttributesW(wp.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit config file not found");
            return false;  // 默认路径缺失：跳过 JSON 层并记 WARN
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config path access denied");
        throw CardError(2, "E_INTERNAL", "config path query failed: " + winErr(e));
    }
    if (attrs & FILE_ATTRIBUTE_DIRECTORY) throw CardError(1, "E_ARG", "config path is a directory");
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit config file not found");
            return false;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config file open denied");
        throw CardError(2, "E_INTERNAL", "config file open failed: " + winErr(e));
    }
    // 先检查大小，超过 1 MiB 立即拒绝，避免无界读取；读到中途再做累积上限检查。
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(h, &size)) {
        DWORD e = GetLastError(); CloseHandle(h);
        throw CardError(2, "E_INTERNAL", "config size query failed: " + winErr(e));
    }
    if (size.QuadPart > kMaxCfgBytes) {
        CloseHandle(h);
        throw CardError(3, "E_JSON", "config exceeds 1 MiB");
    }
    out.clear();
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        if (got == 0) break;  // 读到文件尾
        out.append(buf, got);
        if (static_cast<long long>(out.size()) > kMaxCfgBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
    }
    CloseHandle(h);
    return true;
}
// parseConfigNumber：解析掩码/信息类字段，按来源层区分错误码：环境变量解析失败 E_VERIFY(3)，其他 E_ARG(1)。
ULONG parseConfigNumber(const Resolved& r, ULONG minV, ULONG maxV, bool nonzeroOnly, const char* name) {
    uint32_t v = 0;
    bool ok = parseU32Flex(r.value, v);
    // 环境变量层解析失败按 D02 第 3.2 节第 4 步归 E_VERIFY；命令行/JSON/默认值格式错误归 E_ARG。
    if (!ok) {
        if (r.source == ValueSource::Env)
            throw CardError(3, "E_VERIFY", std::string("env value for ") + name + " is not a uint32");
        throw CardError(1, "E_ARG", std::string(name) + " must be hex or decimal uint32");
    }
    // 合并后的数值范围/非零约束统一归 E_ARG。
    if ((nonzeroOnly && v == 0) || v < minV || v > maxV)
        throw CardError(1, "E_ARG", std::string(name) + " out of range");
    return static_cast<ULONG>(v);
}
// loadConfig：按 D02 完成命令行 > 环境变量 > JSON > 默认宏合并、JSON 读取与校验，并设置日志阈值。
Config loadConfig(const CliOptions& cli) {
    Config cfg;
    cfg.selftest = cli.selftest;
    cfg.observeOnly = cli.observeOnly;
    // 配置文件路径：--config > CSKF_CONFIG（非空）> CSKF_CONFIG_DEFAULT。
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool envCfgHas = envCfg && *envCfg;
    cfg.configPath = cli.hasConfig ? cli.configPath : (envCfgHas ? std::string(envCfg) : std::string(CSKF_CONFIG_DEFAULT));
    bool explicitCfg = cli.hasConfig || envCfgHas;
    if (cfg.configPath.empty() || cfg.configPath.size() > 260)
        throw CardError(1, "E_ARG", "config path must be 1..260 chars");
    // 读取 JSON 文件层；默认路径不存在时继续，未知字段与类型不符延后分类。
    JsonConfig jc; std::string jsonErr; bool defaultMissing = false;
    std::string raw;
    bool filePresent = readConfigFile(cfg.configPath, explicitCfg, raw);
    if (!filePresent) {
        defaultMissing = true;
    } else {
        cfg.jsonLoaded = true;
        if (!parseJsonConfig(raw, jc, jsonErr))
            throw CardError(3, "E_JSON", "config JSON invalid: " + jsonErr);
        if (jc.badType)
            throw CardError(3, "E_VERIFY", "config field must be a string: " + jc.badTypeKey);
    }
    // 环境变量层：非空才生效；空串视为未设置，不覆盖 JSON/默认值。
    auto envNonEmpty = [](const char* key, std::string& dst) -> bool {
        const char* v = std::getenv(key);
        if (v && *v) { dst = v; return true; }
        return false;
    };
    std::string envLog, envOff, envMask, envCls;
    bool envLogHas = envNonEmpty("CSKF_LOG_LEVEL", envLog);
    bool envOffHas = envNonEmpty("CSKF_PEB_OFFSET_SET", envOff);
    bool envMaskHas = envNonEmpty("CSKF_DEBUG_FLAGS_MASK", envMask);
    bool envClsHas = envNonEmpty("CSKF_HIDE_THREAD_CLASS", envCls);
    // 四个字段分别按四层优先级合并，得到值与来源层。
    Resolved rLog = resolveString(cli.hasLogLevel, cli.logLevel, envLogHas, envLog,
                                  jc.hasLogLevel, jc.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    Resolved rOff = resolveString(cli.hasOffsetSet, cli.offsetSet, envOffHas, envOff,
                                  jc.hasOffsetSet, jc.offsetSet, CSKF_PEB_OFFSET_SET_DEFAULT);
    Resolved rMask = resolveString(cli.hasFlagsMask, cli.flagsMask, envMaskHas, envMask,
                                   jc.hasFlagsMask, jc.flagsMask, CSKF_DEBUG_FLAGS_MASK_DEFAULT);
    Resolved rCls = resolveString(cli.hasHideClass, cli.hideClass, envClsHas, envCls,
                                  jc.hasHideClass, jc.hideClass, CSKF_HIDE_THREAD_CLASS_DEFAULT);
    // 校验日志级别并设置全局阈值（之后的日志才按最终级别过滤）。
    if (levelOf(rLog.value.c_str()) < 0)
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = levelOf(rLog.value.c_str());
    cfg.logLevel = rLog.value;
    // 偏移集合：x86 偏移与 x64 指针布局不匹配，本 64 位构建拒绝该取值（失败分支）。
    if (!selectOffsets(rOff.value))
        throw CardError(1, "E_ARG", "peb_offset_set must be x64 or x86");
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#else
    if (rOff.value == "x86")
        throw CardError(1, "E_ARG", "peb_offset_set=x86 is not usable by the x64 build");
#endif
    cfg.offsetSet = rOff.value;
    // 掩码必须非 0（范围 1..0xffffffff）；信息类限制在 1..0x7f。
    cfg.debugFlagsMask = parseConfigNumber(rMask, 1, 0xFFFFFFFFu, true, "debug_flags_mask");
    cfg.hideThreadClass = parseConfigNumber(rCls, 1, kMaxThreadInfoClass, false, "hide_thread_class");
    // 确定级别后再输出配置阶段的 WARN，避免低阈值时提前泄出。
    if (defaultMissing)
        emitLog(2, "config.default_missing", 0, "default config not found; JSON layer skipped");
    if (jc.unknownCount > 0)
        emitLog(2, "config.unknown_field", 0, "ignored unknown config fields: count=" +
                std::to_string(jc.unknownCount) + " first=" + jc.firstUnknown);
    // 记录合并后的参数与是否加载 JSON，不写配置内容与路径。
    emitLog(1, "config.loaded", 0, "config loaded: log_level=" + cfg.logLevel + " offset_set=" + cfg.offsetSet +
            " flags_mask=" + hex32(cfg.debugFlagsMask) + " hide_class=" + hex32(cfg.hideThreadClass) +
            " selftest=" + (cfg.selftest ? "1" : "0") + " observe_only=" + (cfg.observeOnly ? "1" : "0") +
            " json=" + (cfg.jsonLoaded ? "1" : "0"));
    return cfg;
}
```
条件：见卡头前提；显式 `--config`/`CSKF_CONFIG` 不存在或为目录退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`），其他 I/O 失败退出 2（`E_INTERNAL`）；JSON 语法/BOM/编码/重复键/尾随/超 1 MiB 退出 3（`E_JSON`），字段非字符串或环境变量数值解析失败退出 3（`E_VERIFY`），合并后枚举/范围非法或 x64 构建选择 `x86` 退出 1（`E_ARG`）。
检测/噪声：`GetFileAttributesW`/`CreateFileW`/`ReadFile` 只访问调用方指定配置文件；`config.loaded` 与 WARN 只记级别、掩码、信息类、标记与未知字段名，不打印配置原文、PEB 地址或密钥。

### 7. ntdll 导出解析、模块归属校验与安全内存读写

本段从 System32 的 `ntdll.dll` 运行时解析三个原生导出并校验地址落在该映像内，随后提供本卡使用的只读/只写辅助：`protectReadable`/`protectWritable` 判断页保护，`rangeReadable` 用 `VirtualQuery` 逐区域确认可读，`safeRead` 在确认后 `memcpy`，`writeBytes` 对单页内的 PEB 字段写入并在页只读时临时 `VirtualProtect(PAGE_READWRITE)`、写后恢复原保护。任何保护或区域校验失败都按 `E_VERIFY`/`E_PERM`/`E_INTERNAL` 抛出，避免直接解引用引发访问冲突。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 7/12 段：ntdll 导出解析、模块归属校验与安全内存读写
// toLowerAscii：仅对 ASCII 字母转小写，用于不区分大小写的 System32 路径核对。
std::string toLowerAscii(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return s;
}
// isInModule：用 VirtualQuery 检查函数地址是否落在指定模块的已提交映像内，防导出转发或伪造。
bool isInModule(HMODULE mod, const void* p) {
    if (!p) return false;
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(p, &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
    // 对映像映射，AllocationBase 等于模块基址；状态必须为已提交。
    return mbi.State == MEM_COMMIT && mbi.AllocationBase == reinterpret_cast<const void*>(mod);
}
// resolveNtdll：从 System32 的 ntdll.dll 解析三个原生导出；路径不符或导出缺失抛 E_VERIFY(3)。
// 不链接 ntdll.lib，避免导入表固定函数与调用路径；三个函数地址须位于 ntdll 映像内。
NtApi resolveNtdll() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded");
    wchar_t path[MAX_PATH] = {};
    DWORD n = GetModuleFileNameW(ntdll, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) throw CardError(3, "E_VERIFY", "cannot resolve ntdll.dll path");
    // 转窄字符后按小写核对路径是否包含 "\system32\"，拒绝从其他目录加载的同名 DLL。
    int narrowLen = WideCharToMultiByte(CP_ACP, 0, path, static_cast<int>(n), nullptr, 0, nullptr, nullptr);
    if (narrowLen <= 0) throw CardError(3, "E_VERIFY", "cannot convert ntdll.dll path");
    std::string narrow(static_cast<size_t>(narrowLen), '\0');
    WideCharToMultiByte(CP_ACP, 0, path, static_cast<int>(n), &narrow[0], narrowLen, nullptr, nullptr);
    if (toLowerAscii(narrow).find("\\system32\\") == std::string::npos)
        throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    // 解析三个导出函数指针；任一缺失由后续 isInModule 检查一并拒绝。
    NtApi api;
    api.queryProcess = reinterpret_cast<PFN_NtQueryInformationProcess>(
        GetProcAddress(ntdll, "NtQueryInformationProcess"));
    api.setThread = reinterpret_cast<PFN_NtSetInformationThread>(
        GetProcAddress(ntdll, "NtSetInformationThread"));
    api.queryThread = reinterpret_cast<PFN_NtQueryInformationThread>(
        GetProcAddress(ntdll, "NtQueryInformationThread"));
    // 导出地址必须落在 ntdll 映像范围内，防导出转发、代理或伪造地址。
    if (!isInModule(ntdll, reinterpret_cast<const void*>(api.queryProcess)) ||
        !isInModule(ntdll, reinterpret_cast<const void*>(api.setThread)) ||
        !isInModule(ntdll, reinterpret_cast<const void*>(api.queryThread)))
        throw CardError(3, "E_VERIFY", "ntdll native exports not found inside ntdll image");
    return api;
}
// protectReadable：判断页保护是否允许读取；PAGE_GUARD 与 PAGE_NOACCESS/PAGE_EXECUTE 视为不可读。
bool protectReadable(DWORD protect) {
    if (protect & PAGE_GUARD) return false;
    DWORD base = protect & 0xFF;
    return base != PAGE_NOACCESS && base != PAGE_EXECUTE;
}
// protectWritable：判断页保护是否已可写，用于决定是否需要临时 VirtualProtect。
bool protectWritable(DWORD protect) {
    if (protect & PAGE_GUARD) return false;
    DWORD base = protect & 0xFF;
    return base == PAGE_READWRITE || base == PAGE_WRITECOPY ||
           base == PAGE_EXECUTE_READWRITE || base == PAGE_EXECUTE_WRITECOPY;
}
// rangeReadable：逐区域用 VirtualQuery 确认 [addr, addr+len) 全部已提交且可读，不做实际解引用。
bool rangeReadable(const void* addr, size_t len) {
    const BYTE* p = static_cast<const BYTE*>(addr);
    const BYTE* end = p + len;
    while (p < end) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(p, &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
        // 区域未提交、保护带 GUARD 或不可读时立即失败。
        if (mbi.State != MEM_COMMIT || !protectReadable(mbi.Protect)) return false;
        // 单次 VirtualQuery 只覆盖一个区域；按区域尾地址推进游标，并防止异常 RegionSize。
        const BYTE* next = static_cast<const BYTE*>(mbi.BaseAddress) + mbi.RegionSize;
        if (next <= p) return false;
        p = (next > end) ? end : next;
    }
    return true;
}
// safeRead：读取自身进程 PEB 字段；区域不可读时抛 E_VERIFY(3)，避免直接解引用触发访问冲突。
void safeRead(void* dst, const void* src, size_t len, const char* what) {
    if (!rangeReadable(src, len))
        throw CardError(3, "E_VERIFY", std::string(what) + " region not readable");
    std::memcpy(dst, src, len);
}
// writeBytes：向自身进程写入 PEB 字段；只读页先临时 VirtualProtect(PAGE_READWRITE) 再写并恢复。
// 约束：写入区间须在单页内（PEB 与 Heap 字段均为 1/4 字节）；保护失败抛 E_PERM(4)，其余 E_INTERNAL(2)。
void writeBytes(void* dst, const void* src, size_t len, bool& usedTempProtect, const char* what) {
    usedTempProtect = false;
    DWORD page = g_sysInfo.dwPageSize;
    if (page == 0) throw CardError(2, "E_INTERNAL", "page size unavailable");
    uintptr_t addr = reinterpret_cast<uintptr_t>(dst);
    // 要求单页内写入，保证只需保存/恢复一个页保护值；跨页时按契约错误拒绝。
    if ((addr & (page - 1)) + len > page)
        throw CardError(3, "E_VERIFY", std::string(what) + " write spans page boundary");
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(dst, &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.State != MEM_COMMIT || !protectReadable(mbi.Protect))
        throw CardError(3, "E_VERIFY", std::string(what) + " target page not committed/readable");
    if (mbi.Protect & PAGE_GUARD)
        throw CardError(3, "E_VERIFY", std::string(what) + " target page is guarded");
    // 仅当页不可写时临时改保护；改保护后写入，并在写入后恢复旧保护。
    if (!protectWritable(mbi.Protect)) {
        LPVOID pageBase = reinterpret_cast<LPVOID>(addr & ~static_cast<uintptr_t>(page - 1));
        DWORD oldProtect = 0;
        if (!VirtualProtect(pageBase, page, PAGE_READWRITE, &oldProtect)) {
            DWORD e = GetLastError();
            bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
            throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL",
                            std::string("VirtualProtect(PAGE_READWRITE) failed for ") + what + ": " + winErr(e));
        }
        usedTempProtect = true;
        // 写入窗口尽量短：只覆盖 1 字节或 4 字节字段，随后立即恢复旧保护。
        std::memcpy(dst, src, len);
        DWORD tmp = 0;
        if (!VirtualProtect(pageBase, page, oldProtect, &tmp)) {
            DWORD e = GetLastError();
            throw CardError(2, "E_INTERNAL",
                            std::string("VirtualProtect restore failed for ") + what + ": " + winErr(e));
        }
    } else {
        // 页本身可写（常见于普通进程的 PEB 页），直接写入，不改变页保护。
        std::memcpy(dst, src, len);
    }
}
```
条件：见卡头前提；需 `ntdll.dll` 位于 System32 且三个导出地址落在其映像内；读取目标区域须已提交可读，PEB 写入区间须在单页内；只读页临时 `VirtualProtect` 被拒退出 4（`E_PERM`），恢复旧保护失败退出 2（`E_INTERNAL`），区域/导出/跨页校验失败退出 3（`E_VERIFY`）。
检测/噪声：`GetModuleHandleW`/`GetModuleFileNameW`/`GetProcAddress` 为只读模块解析，目标进程内不产生新模块加载；`VirtualQuery` 只读查询；仅在页只读时产生一次 `VirtualProtect` 到 `PAGE_READWRITE` 再恢复的页保护翻转，普通 PEB 页可写时只做内存写入。

### 8. PEB/堆基线读取、三项反调试查询与线程隐藏查询

本段先用纯函数给掩码、堆判定、调试端口/调试标志与 NTSTATUS 分类，再定义 `PebSnapshot`/`AntiDebugResult` 与查询函数：`queryPebBase` 取 PEB 基址，`readPebSnapshot` 读取 `BeingDebugged`、`NtGlobalFlag` 与 `ProcessHeap` 的 `Flags`/`ForceFlags`，`queryAntiDebug` 依次执行 `ProcessDebugPort(7)`、`ProcessDebugObjectHandle(30)`、`ProcessDebugFlags(31)` 并处理 `STATUS_PORT_NOT_SET` 正常分支，`queryThreadHidden` 读取 `ThreadHideFromDebugger` 标志。所有查询都只读，权限类失败归 `E_PERM`，其他负状态归 `E_VERIFY`。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 8/12 段：PEB/堆基线读取、三项反调试查询与线程隐藏查询
// applyClearMask：从 NtGlobalFlag 当前值中清掉掩码位，返回写入值；纯函数便于自检。
ULONG applyClearMask(ULONG value, ULONG mask) { return value & ~mask; }
// isDebugHeap：按 ProcessHeap 的 Flags/ForceFlags 判定调试堆特征；HEAP_GROWABLE 以外位非 0 即命中。
bool isDebugHeap(ULONG flags, ULONG forceFlags) { return ((flags & ~kHeapGrowable) != 0) || (forceFlags != 0); }
// debugPortPresent：ProcessDebugPort 返回非 0（通常为全 1）表示存在调试端口。
bool debugPortPresent(ULONG_PTR port) { return port != 0; }
// debugFlagsIndicateDebug：ProcessDebugFlags 返回 0 表示 NoDebugInherit 为假，即存在调试器。
bool debugFlagsIndicateDebug(ULONG flags) { return flags == 0; }
// statusAccessDenied：把两类权限类 NTSTATUS 归并为 D02 的 E_PERM；供查询与自检共用。
bool statusAccessDenied(NTSTATUS st) { return st == kStatusAccessDenied || st == kStatusPrivilegeNotHeld; }
// statusRejectsInfoClass：识别信息类非法/参数非法状态，用于区分占位符取值错误与一般失败。
bool statusRejectsInfoClass(NTSTATUS st) { return st == kStatusInvalidInfoClass || st == kStatusInvalidParameter; }
// PebSnapshot：一次读取到的 PEB/ProcessHeap 标志与页保护，供基线与写入后复核比较。
struct PebSnapshot {
    BYTE beingDebugged = 0;      // PEB.BeingDebugged 原值
    ULONG ntGlobalFlag = 0;      // PEB.NtGlobalFlag 原值
    ULONG heapFlags = 0;         // ProcessHeap.Flags
    ULONG heapForceFlags = 0;    // ProcessHeap.ForceFlags
    bool debugHeap = false;      // 由 Flags/ForceFlags 判定的调试堆特征
    DWORD pebProtect = 0;        // PEB 所在页保护（只用于日志说明，不主动修改）
};
// AntiDebugResult：三个内核侧反调试查询的原始结果与综合判定。
struct AntiDebugResult {
    ULONG_PTR debugPort = 0;         // ProcessDebugPort(7)
    NTSTATUS objectStatus = 0;       // ProcessDebugObjectHandle(30) 的返回状态
    bool debugObjectPresent = false; // 是否返回非空调试对象句柄
    ULONG debugFlags = 0;            // ProcessDebugFlags(31)，非调试时通常为 1
    bool debugged = false;           // 三项查询任一命中
};
// requireQueryStatus：把原生查询失败映射为 CardError；权限类 → E_PERM(4)，其余 → E_VERIFY(3)。
void requireQueryStatus(NTSTATUS st, const char* what) {
    if (ntOk(st)) return;
    if (statusAccessDenied(st))
        throw CardError(4, "E_PERM", std::string(what) + " denied: " + ntHex(st));
    throw CardError(3, "E_VERIFY", std::string(what) + " failed: " + ntHex(st));
}
// queryPebBase：取当前进程 PEB 基址；ProcessBasicInformation(0) 对自身进程使用伪句柄。
// 失败分支：拒绝访问/特权不足 E_PERM(4)，其他负状态或空 PEB 指针 E_VERIFY(3)。
BYTE* queryPebBase(const NtApi& api) {
    // 输出结构清零后按精确 sizeof 传入；返回长度可选，这里传 nullptr 与需求行写法一致。
    ProcessBasicInformation pbi{};
    NTSTATUS st = api.queryProcess(GetCurrentProcess(), kProcessBasicInformation,
                                   &pbi, static_cast<ULONG>(sizeof(pbi)), nullptr);
    requireQueryStatus(st, "NtQueryInformationProcess(ProcessBasicInformation)");
    if (pbi.PebBaseAddress == 0)
        throw CardError(3, "E_VERIFY", "PEB base address is null");
    return reinterpret_cast<BYTE*>(pbi.PebBaseAddress);
}
// readPebSnapshot：读取 BeingDebugged、NtGlobalFlag、ProcessHeap 指针及堆 Flags/ForceFlags。
// 失败分支：字段页不可读抛 E_VERIFY(3)；本函数只读，不修改任何 PEB/堆字段。
PebSnapshot readPebSnapshot(BYTE* peb, const OffsetSet& off) {
    PebSnapshot s;
    MEMORY_BASIC_INFORMATION mbi{};
    // PEB 页保护：只用于日志说明，不在这里改保护。
    if (VirtualQuery(peb + off.beingDebugged, &mbi, sizeof(mbi)) == sizeof(mbi))
        s.pebProtect = mbi.Protect;
    // 逐字段安全读取：不同体系结构/版本用各自的偏移，避免硬编码。
    safeRead(&s.beingDebugged, peb + off.beingDebugged, sizeof(BYTE), "PEB.BeingDebugged");
    safeRead(&s.ntGlobalFlag, peb + off.ntGlobalFlag, sizeof(ULONG), "PEB.NtGlobalFlag");
    ULONG_PTR heap = 0;
    safeRead(&heap, peb + off.processHeap, sizeof(heap), "PEB.ProcessHeap");
    if (heap != 0) {
        // ProcessHeap 指针有效时读取堆头 Flags/ForceFlags；只读不改写。
        safeRead(&s.heapFlags, reinterpret_cast<const void*>(heap + off.heapFlags), sizeof(ULONG), "Heap.Flags");
        safeRead(&s.heapForceFlags, reinterpret_cast<const void*>(heap + off.heapForceFlags), sizeof(ULONG), "Heap.ForceFlags");
        s.debugHeap = isDebugHeap(s.heapFlags, s.heapForceFlags);
    }
    return s;
}
// queryAntiDebug：依次执行 ProcessDebugPort(7)、ProcessDebugObjectHandle(30)、ProcessDebugFlags(31)。
// ProcessDebugObjectHandle 非调试时返回 STATUS_PORT_NOT_SET(0xC0000353)，属正常分支；
// 该探测返回的句柄只读观察，不调用 CloseHandle，避免干扰可能存在的调试对象。
AntiDebugResult queryAntiDebug(const NtApi& api) {
    AntiDebugResult r;
    // 1) ProcessDebugPort：非调试为 0，被调试通常为全 1（x64 为 0xFFFFFFFFFFFFFFFF）。
    NTSTATUS st = api.queryProcess(GetCurrentProcess(), kProcessDebugPort,
                                   &r.debugPort, static_cast<ULONG>(sizeof(r.debugPort)), nullptr);
    requireQueryStatus(st, "NtQueryInformationProcess(ProcessDebugPort)");
    // 2) ProcessDebugObjectHandle：STATUS_PORT_NOT_SET 表示无调试对象，不算失败。
    HANDLE hDbg = nullptr;
    r.objectStatus = api.queryProcess(GetCurrentProcess(), kProcessDebugObjectHandle,
                                      &hDbg, static_cast<ULONG>(sizeof(hDbg)), nullptr);
    if (r.objectStatus == kStatusPortNotSet) {
        r.debugObjectPresent = false;
    } else {
        requireQueryStatus(r.objectStatus, "NtQueryInformationProcess(ProcessDebugObjectHandle)");
        r.debugObjectPresent = (hDbg != nullptr);
    }
    // 3) ProcessDebugFlags：0 表示调试器存在；正常进程返回 1（NoDebugInherit）。
    st = api.queryProcess(GetCurrentProcess(), kProcessDebugFlags,
                          &r.debugFlags, static_cast<ULONG>(sizeof(r.debugFlags)), nullptr);
    requireQueryStatus(st, "NtQueryInformationProcess(ProcessDebugFlags)");
    // 综合判定：三项命中任一即认为内核侧查询报告“被调试”。
    r.debugged = debugPortPresent(r.debugPort) || r.debugObjectPresent ||
                 debugFlagsIndicateDebug(r.debugFlags);
    return r;
}
// queryThreadHidden：以 NtQueryInformationThread(ThreadHideFromDebugger=0x11) 读取当前线程隐藏标志。
// 输出为 BOOLEAN（1 字节）；失败分支：拒绝访问 E_PERM(4)，其他状态 E_VERIFY(3)。
bool queryThreadHidden(const NtApi& api) {
    // 先置 FALSE；查询成功后按非零转为 true，失败状态由 helper 统一抛出。
    BOOLEAN hidden = FALSE;
    NTSTATUS st = api.queryThread(GetCurrentThread(), kThreadHideFromDebugger,
                                  &hidden, static_cast<ULONG>(sizeof(hidden)), nullptr);
    requireQueryStatus(st, "NtQueryInformationThread(ThreadHideFromDebugger)");
    return hidden != FALSE;
}
```
条件：见卡头前提；仅对自身进程/线程查询，无需跨进程权限；`NtQueryInformationProcess` 返回 `STATUS_PORT_NOT_SET` 按无调试对象正常处理；权限类失败退出 4（`E_PERM`），其他负状态或字段不可读退出 3（`E_VERIFY`）。
检测/噪声：本段全部为只读查询；对本进程的 `NtQueryInformationProcess`/`NtQueryInformationThread` 调用可能被用户态钩子或内核 ETW 记录，通常不产生 Sysmon 事件，也不写文件、注册表或内存。

### 9. PEB 标志清零、线程隐藏与恢复守卫

本段实现写入动作：`PebWriteGuard` 记录 `BeingDebugged`/`NtGlobalFlag` 原值，在正常收尾或异常展开时写回；`clearBeingDebugged` 与 `clearNtGlobalFlag` 幂等清标志并记录 `bytes` 与 `temp_protect`；`applyThreadHidden` 调用 `NtSetInformationThread(ThreadHideFromDebugger)`，`verifyThreadHidden` 用 `NtQueryInformationThread` 确认隐藏位为真。线程隐藏按设计不在这里反向清除；守卫析构不抛异常，写回失败只记 `peb.restore_failed`（WARN）。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 9/12 段：PEB 标志清零、线程隐藏与恢复守卫
// PebWriteGuard：记录本程序改写的 PEB 原值，在正常收尾或异常展开时写回；线程隐藏不可逆，不在此恢复。
// 析构函数不允许抛异常：恢复失败只记 WARN，由进程退出兜底（PEB 修改随进程结束消失）。
struct PebWriteGuard {
    BYTE* peb = nullptr;              // PEB 基址
    const OffsetSet* off = nullptr;   // 当前偏移集合
    bool beingDebuggedDirty = false;  // 本程序是否改写过 BeingDebugged
    BYTE origBeingDebugged = 0;       // BeingDebugged 原值
    bool ntGlobalFlagDirty = false;   // 本程序是否改写过 NtGlobalFlag
    ULONG origNtGlobalFlag = 0;       // NtGlobalFlag 原值
    bool dismissed = false;           // true 表示已正常恢复，析构不再重复写
    // restoreNow：写回已改写的字段并记 peb.restore；返回是否全部恢复成功。
    bool restoreNow() {
        bool ok = true;
        if (!peb || !off) return true;
        try {
            // 仅写回本程序真正改过的字段；原本为 0 或掩码位本就为 0 时不触碰页面。
            if (beingDebuggedDirty) {
                bool tmp = false;
                writeBytes(peb + off->beingDebugged, &origBeingDebugged, sizeof(BYTE), tmp, "PEB.BeingDebugged");
                beingDebuggedDirty = false;
            }
            if (ntGlobalFlagDirty) {
                bool tmp = false;
                writeBytes(peb + off->ntGlobalFlag, &origNtGlobalFlag, sizeof(ULONG), tmp, "PEB.NtGlobalFlag");
                ntGlobalFlagDirty = false;
            }
            emitLog(1, "peb.restore", 0, "PEB restore complete; original values in place");
        } catch (const CardError& e) {
            // 恢复失败不覆盖调用方正在传播的异常，只记录短码与原因。
            ok = false;
            emitLog(2, "peb.restore_failed", e.code, "PEB restore failed",
                    (std::string(e.shortCode) + ": " + e.detail).c_str());
        } catch (...) {
            ok = false;
            emitLog(2, "peb.restore_failed", 2, "PEB restore failed: unknown error");
        }
        dismissed = true;
        return ok;
    }
    ~PebWriteGuard() {
        if (!dismissed) restoreNow();  // 异常路径：尽力写回，异常不逃出析构
    }
};
// clearBeingDebugged：把 PEB.BeingDebugged 写为 0；已是 0 时只记日志不写页。
// 输入 peb/off/guard；失败时由 writeBytes 抛出 E_PERM(4) 或 E_VERIFY(3)，guard 记录已写状态供恢复。
void clearBeingDebugged(BYTE* peb, const OffsetSet& off, PebWriteGuard& guard) {
    BYTE cur = 0;
    safeRead(&cur, peb + off.beingDebugged, sizeof(cur), "PEB.BeingDebugged");
    // 幂等分支：正常未调试进程通常走这里，只记 bytes=0 日志，不调用 VirtualProtect。
    if (cur == 0) {
        emitLog(1, "peb.clear", 0, "being_debugged already 0; no write performed", nullptr, 0);
        return;
    }
    BYTE zero = 0; bool tmpProtect = false;
    writeBytes(peb + off.beingDebugged, &zero, sizeof(zero), tmpProtect, "PEB.BeingDebugged");
    // 写成功后立即登记原值，确保后续失败路径能回滚。
    guard.beingDebuggedDirty = true;
    guard.origBeingDebugged = cur;
    emitLog(1, "peb.clear", 0, "being_debugged cleared: before=" + std::to_string(static_cast<unsigned>(cur)) +
            " after=0 temp_protect=" + (tmpProtect ? "1" : "0"), nullptr, 1);
}
// clearNtGlobalFlag：按 mask 清掉 PEB.NtGlobalFlag 中的掩码位；无位可清时只记日志。
// 注意：清零 NtGlobalFlag 不回溯修改已创建堆的 Flags/ForceFlags，也不影响内核调试。
void clearNtGlobalFlag(BYTE* peb, const OffsetSet& off, ULONG mask, PebWriteGuard& guard) {
    ULONG cur = 0;
    safeRead(&cur, peb + off.ntGlobalFlag, sizeof(cur), "PEB.NtGlobalFlag");
    ULONG next = applyClearMask(cur, mask);
    // 掩码位原本全为 0 时不写页，日志保留掩码与当前值便于核对。
    if (next == cur) {
        emitLog(1, "peb.clear", 0, "nt_global_flag already clear for mask=" + hex32(mask) +
                " value=" + hex32(cur), nullptr, 0);
        return;
    }
    bool tmpProtect = false;
    writeBytes(peb + off.ntGlobalFlag, &next, sizeof(next), tmpProtect, "PEB.NtGlobalFlag");
    // 登记原值后写出前后值与是否使用临时改保护，供检测观测对照。
    guard.ntGlobalFlagDirty = true;
    guard.origNtGlobalFlag = cur;
    emitLog(1, "peb.clear", 0, "nt_global_flag cleared: before=" + hex32(cur) + " after=" + hex32(next) +
            " mask=" + hex32(mask) + " temp_protect=" + (tmpProtect ? "1" : "0"), nullptr, 4);
}
// applyThreadHidden：调用 NtSetInformationThread(ThreadHideFromDebugger, NULL, 0) 隐藏当前线程。
// NULL/0 是该信息类的公共用法；失败分支：拒绝访问 E_PERM(4)、信息类/参数非法或未知状态 E_VERIFY(3)。
void applyThreadHidden(const NtApi& api, ULONG hideClass) {
    NTSTATUS st = api.setThread(GetCurrentThread(), hideClass, nullptr, 0);
    if (!ntOk(st)) {
        if (statusAccessDenied(st))
            throw CardError(4, "E_PERM", "NtSetInformationThread denied: " + ntHex(st));
        if (statusRejectsInfoClass(st))
            throw CardError(3, "E_VERIFY", "NtSetInformationThread rejected class=" + hex32(hideClass) +
                            " status=" + ntHex(st));
        throw CardError(3, "E_VERIFY", "NtSetInformationThread failed: " + ntHex(st));
    }
    emitLog(1, "thread.hide", 0, "NtSetInformationThread status=0x00000000 class=" + hex32(hideClass));
}
// verifyThreadHidden：调用 NtQueryInformationThread 验证隐藏标志已置 1；未置位抛 E_VERIFY(3)。
// 调用后日志记录 thread.verify 与字节数（BOOLEAN=1）；验证固定使用 0x11，不受 <HIDE_THREAD_CLASS> 影响。
void verifyThreadHidden(const NtApi& api) {
    BOOLEAN hidden = FALSE;
    NTSTATUS st = api.queryThread(GetCurrentThread(), kThreadHideFromDebugger,
                                  &hidden, static_cast<ULONG>(sizeof(hidden)), nullptr);
    requireQueryStatus(st, "NtQueryInformationThread(ThreadHideFromDebugger)");
    // 置位成功但查询仍为 FALSE：按校验失败退出，由守卫写回 PEB 原值。
    if (hidden == FALSE)
        throw CardError(3, "E_VERIFY", "ThreadHideFromDebugger query returned FALSE after set");
    emitLog(1, "thread.verify", 0, "NtQueryInformationThread reports hidden=1", nullptr,
            static_cast<long long>(sizeof(hidden)));
}
```
条件：见卡头前提；PEB 字段改写需要目标页可读且 `VirtualProtect` 成功（只读页时）；`NtSetInformationThread` 需当前线程句柄（伪句柄即可）并支持 `ThreadHideFromDebugger`；拒绝访问退出 4（`E_PERM`），信息类/参数非法、其他负状态或置位后验证为假退出 3（`E_VERIFY`）；异常路径由 `PebWriteGuard` 写回原值。
检测/噪声：`BeingDebugged` 非 0 或掩码位非 0 时对 PEB 页做 1/4 字节写入，页只读时伴随一次 `VirtualProtect` 到 `PAGE_READWRITE` 并恢复；`NtSetInformationThread(0x11)` 为每线程一次调用，`NtQueryInformationThread(0x11)` 随即验证；`peb.restore` 在正常收尾或异常展开时把原值写回，线程隐藏状态保留到线程/进程结束。

### 10. 用法、配置横幅、基线/结果表与判读摘要输出

本段集中所有 `stdout` 文本输出：`printUsage` 供 `--help` 使用且不读配置；`printBanner` 打印程序边界与合并后的参数；`printSnapshot` 打印基线与动作后的 PEB/堆标志、三项查询与线程隐藏状态；`sameAntiDebug` 比较前后两次内核查询原始值；`printSummary` 输出判定摘要与持久性提示。所有输出只含标志值、掩码与状态码，不含 PEB/堆地址或句柄。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 10/12 段：用法、配置横幅、基线/结果表与判读摘要输出
// printUsage：输出 --help 用法；不读配置、不写日志、不调用任何原生 API。
void printUsage() {
    std::printf(
        "Usage: 调试隐藏标志与ThreadHideFromDebugger.exe [options]\n"
        "  --config <path>             JSON config (env CSKF_CONFIG, default ./cskf.json)\n"
        "  --log-level <level>         DEBUG|INFO|WARN|ERROR (env CSKF_LOG_LEVEL)\n"
        "  --peb-offset-set <set>      x64|x86; x86 is rejected by the x64 build (env CSKF_PEB_OFFSET_SET)\n"
        "  --debug-flags-mask <u32>    hex (0x..) or decimal mask to clear in PEB.NtGlobalFlag (env CSKF_DEBUG_FLAGS_MASK, default 0x70)\n"
        "  --hide-thread-class <u32>   hex or decimal NtSetInformationThread class 1..0x7f (env CSKF_HIDE_THREAD_CLASS, default 0x11)\n"
        "  --observe-only              query and print only; do not write PEB or call NtSetInformationThread\n"
        "  --selftest                  offline pure-logic checks; no ntdll call, no PEB access\n"
        "  --help                      print this help and exit 0\n");
}
// printBanner：打印程序边界与本轮合并后的参数摘要；不打印配置路径、PEB 地址或任何主机信息。
void printBanner(const Config& cfg) {
    // 仅输出程序边界与合并后的参数标记，不输出配置路径、PEB 地址或主机信息。
    std::printf("PEB flags and ThreadHideFromDebugger (R-C2X-225) - own process, isolated lab only\n");
    std::printf("[config] offset_set=%s debug_flags_mask=%s hide_thread_class=%s observe_only=%d\n",
                cfg.offsetSet.c_str(), hex32(cfg.debugFlagsMask).c_str(),
                hex32(cfg.hideThreadClass).c_str(), cfg.observeOnly ? 1 : 0);
    std::fflush(stdout);
}
// printSnapshot：向 stdout 打印某一阶段的状态；不含任何绝对地址，只暴露标志值与查询结果。
void printSnapshot(const char* phase, const PebSnapshot& p, const AntiDebugResult& ad, bool hidden) {
    // 第一行展示 PEB 与堆标志；第二行展示三项内核查询与线程隐藏状态。
    std::printf("[%s] being_debugged=%u nt_global_flag=%s debug_heap=%d heap_flags=%s force_flags=%s\n",
                phase, static_cast<unsigned>(p.beingDebugged), hex32(p.ntGlobalFlag).c_str(),
                p.debugHeap ? 1 : 0, hex32(p.heapFlags).c_str(), hex32(p.heapForceFlags).c_str());
    // 反调试查询按内核返回值展示：调试对象状态码保留 STATUS_PORT_NOT_SET 线索。
    std::printf("[%s] debug_port=%s debug_object_status=%s debug_object_present=%d "
                "debug_flags=%s debugged_by_kernel_queries=%d thread_hidden=%d\n",
                phase, hexU64(ad.debugPort).c_str(), ntHex(ad.objectStatus).c_str(),
                ad.debugObjectPresent ? 1 : 0, hex32(ad.debugFlags).c_str(),
                ad.debugged ? 1 : 0, hidden ? 1 : 0);
    std::fflush(stdout);
}
// sameAntiDebug：比较前后两次内核查询的原始结果；PEB 清零不应改变这些值，供 result.summary 判读。
bool sameAntiDebug(const AntiDebugResult& a, const AntiDebugResult& b) {
    // 逐字段比较原始返回值；状态码、端口、对象有无与 DebugFlags 任一变化都视为内核侧状态改变。
    return a.debugPort == b.debugPort &&
           a.objectStatus == b.objectStatus &&
           a.debugObjectPresent == b.debugObjectPresent &&
           a.debugFlags == b.debugFlags;
}
// printSummary：打印动作后的验证摘要；pebMaskedClear 表示掩码位已清零，hidden 表示线程隐藏已验证。
void printSummary(bool pebMaskedClear, bool hidden, bool kernelUnchanged, bool restored) {
    std::printf("[verdict] peb_masked_bits_clear=%d thread_hidden=%d kernel_queries_unchanged=%d peb_restored=%d\n",
                pebMaskedClear ? 1 : 0, hidden ? 1 : 0, kernelUnchanged ? 1 : 0, restored ? 1 : 0);
    std::printf("[note] PEB writes are per-process and disappear on exit; ThreadHideFromDebugger is not cleared by design\n");
    std::fflush(stdout);
}
```
条件：见卡头前提；仅在 `--help` 与正常/只读运行路径使用；输出为 UTF-8 文本，旧控制台需 `chcp 65001` 或重定向查看；无文件写入。
检测/噪声：无独立系统行为，随主流程打印触发；文本不含 PEB/堆地址、句柄值、配置文件原文与主机信息。

### 11. 离线自检（偏移表、解析、判定函数、JSON 与优先级）

本段实现 `runSelftest`：只用栈上合成数据验证偏移表数值、`parseU32Flex` 的十六进制/十进制/边界/非法输入、掩码清零、调试堆/调试端口/调试标志谓词、NTSTATUS 分类、四层优先级、严格 JSON 解析（合法对象、未知字段、嵌套跳过、重复键、尾随内容、类型不符、`\uXXXX`、BOM）与 UTF-8 校验，共 31 条断言。自检**不调用** `NtQueryInformationProcess`/`NtSetInformationThread`/`NtQueryInformationThread`，不访问 PEB、不读文件、不写日志文件；全部通过返回，失败抛 `E_VERIFY(3)`。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 11/12 段：离线自检（偏移表、解析、判定函数、JSON 与优先级）
// runSelftest：对偏移表、数值解析、纯判定函数、四层优先级与 JSON 解析做内存断言；
// 不调用原生 API、不读写 PEB、不访问文件与网络；任一条断言失败抛 CardError(3,"E_VERIFY")。
void runSelftest() {
    emitLog(1, "selftest.begin", 0, "offline pure-logic self-test started");
    int total = 0, failed = 0;
    // check：统计断言总数与失败数；失败时立即向 stdout 打印断言名，便于定位。
    auto check = [&](bool cond, const char* name) {
        ++total;
        if (!cond) { ++failed; std::printf("selftest FAIL: %s\n", name); }
    };
    // 1) 偏移表：x64/x86 关键偏移与平台约定一致；非法集合名返回空指针。
    const OffsetSet* x64 = selectOffsets("x64");
    const OffsetSet* x86 = selectOffsets("x86");
    check(x64 && x64->beingDebugged == 0x02 && x64->ntGlobalFlag == 0xBC &&
          x64->processHeap == 0x30 && x64->heapFlags == 0x70 && x64->heapForceFlags == 0x74,
          "offset_set_x64");
    check(x86 && x86->beingDebugged == 0x02 && x86->ntGlobalFlag == 0x68 &&
          x86->processHeap == 0x18 && x86->heapFlags == 0x0C && x86->heapForceFlags == 0x10,
          "offset_set_x86");
    check(selectOffsets("arm64") == nullptr, "offset_set_invalid");
    // 2) 数值解析：十六进制/十进制、uint32 上界、溢出、空串、负号与尾随字符。
    uint32_t v = 0;
    check(parseU32Flex("0x70", v) && v == 0x70, "parse_hex");
    check(parseU32Flex("112", v) && v == 112, "parse_dec");
    check(parseU32Flex("0xFFFFFFFF", v) && v == 0xFFFFFFFFu, "parse_max");
    check(!parseU32Flex("0x100000000", v), "parse_overflow");
    check(!parseU32Flex("", v) && !parseU32Flex("0x", v) && !parseU32Flex("-1", v) && !parseU32Flex("12x", v),
          "parse_invalid");
    // 3) 纯判定函数：掩码清零、调试堆、DebugPort、DebugFlags、状态码分类与 NT_SUCCESS。
    check(applyClearMask(0x70, 0x70) == 0, "mask_clear_all");
    check(applyClearMask(0x71, 0x70) == 0x01, "mask_keep_other_bits");
    check(!isDebugHeap(kHeapGrowable, 0), "heap_normal");
    check(isDebugHeap(kHeapGrowable | 0x20, 0), "heap_flags_debug");
    check(isDebugHeap(kHeapGrowable, 1), "heap_force_flags_debug");
    check(!debugPortPresent(0) && debugPortPresent(static_cast<ULONG_PTR>(~static_cast<ULONG_PTR>(0))), "debug_port");
    check(debugFlagsIndicateDebug(0) && !debugFlagsIndicateDebug(1), "debug_flags");
    check(statusAccessDenied(kStatusAccessDenied) && statusAccessDenied(kStatusPrivilegeNotHeld), "status_perm");
    check(statusRejectsInfoClass(kStatusInvalidInfoClass) && statusRejectsInfoClass(kStatusInvalidParameter), "status_class");
    check(!ntOk(kStatusPortNotSet) && ntOk(kStatusSuccess), "ntok");
    // 4) 四层优先级：命令行 > 环境变量 > JSON > 默认值，并核对来源层标记。
    check(resolveString(true, "cli", true, "env", true, "json", "def").value == "cli", "precedence_cli");
    check(resolveString(false, "", true, "env", true, "json", "def").value == "env", "precedence_env");
    check(resolveString(false, "", false, "", true, "json", "def").value == "json", "precedence_json");
    check(resolveString(false, "", false, "", false, "", "def").value == "def", "precedence_default");
    check(resolveString(false, "", true, "env", true, "json", "def").source == ValueSource::Env, "precedence_source");
    // 5) JSON 解析：合法对象、未知字段计数、嵌套跳过、重复键、尾随内容、类型不符与编码校验。
    JsonConfig jc; std::string err;
    check(parseJsonConfig("{\"log_level\":\"WARN\",\"debug_flags_mask\":\"0x70\",\"x\":[1,{\"y\":true}]}",
                          jc, err) && jc.hasLogLevel && jc.logLevel == "WARN" &&
          jc.hasFlagsMask && jc.flagsMask == "0x70" && jc.unknownCount == 1 && !jc.badType, "json_valid");
    jc = JsonConfig{}; err.clear();
    check(!parseJsonConfig("{\"log_level\":\"INFO\",\"log_level\":\"WARN\"}", jc, err), "json_duplicate");
    jc = JsonConfig{}; err.clear();
    check(!parseJsonConfig("{\"log_level\":\"INFO\"} trailing", jc, err), "json_trailing");
    jc = JsonConfig{}; err.clear();
    check(parseJsonConfig("{\"hide_thread_class\":17}", jc, err) && jc.badType &&
          jc.badTypeKey == "hide_thread_class", "json_bad_type");
    jc = JsonConfig{}; err.clear();
    check(!parseJsonConfig("\"not-object\"", jc, err), "json_top_object");
    jc = JsonConfig{}; err.clear();
    check(parseJsonConfig("{\"peb_offset_set\":\"x\\u0036\\u0034\"}", jc, err) &&
          jc.offsetSet == "x64", "json_unicode_escape");
    check(!parseJsonConfig("\xEF\xBB\xBF{\"log_level\":\"INFO\"}", jc, err), "json_bom");
    check(validUtf8("ok-\xE4\xB8\xAD") && !validUtf8("\xC0\xAF") && !validUtf8("\xED\xA0\x80"), "utf8");
    // 汇总：先打印摘要，再按失败数决定返回或抛 E_VERIFY(3)。
    std::printf("selftest ok: total=%d failed=%d no_ntdll_call=1\n", total, failed);
    if (failed != 0) throw CardError(3, "E_VERIFY", "selftest failed: " + std::to_string(failed) + " case(s)");
    emitLog(1, "selftest.ok", 0, "offline self-test passed: total=" + std::to_string(total));
}
```
条件：见卡头前提；仅 `--selftest` 调用；本段只用内存合成数据，不调用 ntdll、不读写 PEB、不读文件；任一断言失败退出 3（`E_VERIFY`）并打印失败断言名。
检测/噪声：无独立系统行为，仅向 `stdout`/`stderr` 输出摘要与 `selftest.begin`/`selftest.ok` 日志；不产生文件、进程、内存保护或网络事件。

### 12. 主流程编排与 main 异常兜底

本段实现 `run`：解析命令行并处理 `--help`，合并配置并处理 `--selftest`，解析 ntdll，读取基线 PEB/堆标志、执行三项反调试查询与线程隐藏基线；`--observe-only` 只打印后返回；默认路径构造 `PebWriteGuard`、清零 `BeingDebugged` 与掩码位、复核 PEB、调用并验证 `ThreadHideFromDebugger`、再次执行三项查询与隐藏状态查询、比较前后结果、打印摘要并写回 PEB 原值。`main` 分层捕获 `CardError`、`std::exception` 与未知异常，写 `fatal` 日志并返回 D02 退出码 0–4。

```cpp
// 调试隐藏标志与ThreadHideFromDebugger.cpp 第 12/12 段：主流程编排与 main 异常兜底
// run：入口流程；先解析命令行并处理 --help，再合并配置、处理 --selftest，随后解析 ntdll、
// 读取基线与反调试查询；默认执行 PEB 清零与线程隐藏并复核，--observe-only 只读返回。
// 返回值：0 成功；失败以 CardError 抛出，由 main 统一记 fatal 并返回 1–4。
int run(int argc, char** argv) {
    CliOptions cli = parseArgs(argc, argv);
    // --help 不读配置、不写日志、不调用任何系统 API。
    if (cli.help) { printUsage(); return 0; }
    GetSystemInfo(&g_sysInfo);  // 为 writeBytes 准备页大小
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    Config cfg = loadConfig(cli);
    if (cfg.selftest) { runSelftest(); return 0; }
    NtApi api = resolveNtdll();
    emitLog(1, "ntdll.resolved", 0, "ntdll native exports resolved from System32");
    const OffsetSet* off = selectOffsets(cfg.offsetSet);
    if (!off) throw CardError(1, "E_ARG", "offset set not selected");
    printBanner(cfg);
    // 第一阶段：基线与反调试查询；任何写入之前先完整记录当前状态。
    BYTE* peb = queryPebBase(api);
    PebSnapshot before = readPebSnapshot(peb, *off);
    // 分别记录 PEB 标志、页保护与堆标志；页保护值用于判读写入时是否需要临时改保护。
    emitLog(1, "peb.baseline", 0, "offset_set=" + std::string(off->name) +
            " being_debugged=" + std::to_string(static_cast<unsigned>(before.beingDebugged)) +
            " nt_global_flag=" + hex32(before.ntGlobalFlag) +
            " peb_protect=" + hex32(before.pebProtect));
    emitLog(1, "heap.baseline", 0, "heap_flags=" + hex32(before.heapFlags) +
            " force_flags=" + hex32(before.heapForceFlags) +
            " debug_heap=" + (before.debugHeap ? "1" : "0"));
    // 三项内核侧查询与线程隐藏基线；顺序固定为 7 → 30 → 31 → 线程查询。
    AntiDebugResult adBefore = queryAntiDebug(api);
    emitLog(1, "antidebug.query", 0, "phase=baseline port=" + hexU64(adBefore.debugPort) +
            " object_status=" + ntHex(adBefore.objectStatus) +
            " object_present=" + (adBefore.debugObjectPresent ? "1" : "0") +
            " debug_flags=" + hex32(adBefore.debugFlags) +
            " debugged=" + (adBefore.debugged ? "1" : "0"));
    bool hiddenBefore = queryThreadHidden(api);
    emitLog(1, "thread.query", 0, "phase=baseline hidden=" + std::string(hiddenBefore ? "1" : "0"));
    printSnapshot("baseline", before, adBefore, hiddenBefore);
    // --observe-only：只读取与打印，不写 PEB、不调 NtSetInformationThread。
    if (cfg.observeOnly) {
        emitLog(1, "probe.ok", 0, "observe-only finished; no PEB write and no thread hide call performed");
        return 0;
    }
    // 第二阶段：写 PEB 标志并隐藏当前线程；守卫覆盖整个改写区间，异常时自动写回。
    PebWriteGuard guard;
    guard.peb = peb;
    guard.off = off;
    clearBeingDebugged(peb, *off, guard);
    clearNtGlobalFlag(peb, *off, cfg.debugFlagsMask, guard);
    // 复核 PEB 写入结果：掩码位必须清零，否则按校验失败退出（守卫仍会写回原值）。
    PebSnapshot afterPeb = readPebSnapshot(peb, *off);
    bool maskedClear = (afterPeb.beingDebugged == 0) &&
                       ((afterPeb.ntGlobalFlag & cfg.debugFlagsMask) == 0);
    if (!maskedClear)
        throw CardError(3, "E_VERIFY", "PEB flag verification failed after write");
    emitLog(1, "peb.verify", 0, "being_debugged=0 nt_global_flag=" + hex32(afterPeb.ntGlobalFlag) +
            " masked_bits_clear=1");
    // NtSetInformationThread 隐藏当前线程并用 NtQueryInformationThread 验证；非 0x11 类通常无法通过验证。
    applyThreadHidden(api, cfg.hideThreadClass);
    verifyThreadHidden(api);
    // 第三阶段：动作后复核内核侧查询，展示 PEB/线程标志与内核查询是不同层的数据。
    AntiDebugResult adAfter = queryAntiDebug(api);
    emitLog(1, "antidebug.query", 0, "phase=after port=" + hexU64(adAfter.debugPort) +
            " object_status=" + ntHex(adAfter.objectStatus) +
            " object_present=" + (adAfter.debugObjectPresent ? "1" : "0") +
            " debug_flags=" + hex32(adAfter.debugFlags) +
            " debugged=" + (adAfter.debugged ? "1" : "0"));
    bool hiddenAfter = queryThreadHidden(api);
    if (!hiddenAfter) throw CardError(3, "E_VERIFY", "thread is no longer reported hidden after set");
    emitLog(1, "thread.query", 0, "phase=after hidden=1");
    printSnapshot("after", afterPeb, adAfter, hiddenAfter);
    // 比较前后内核查询原始值并记录摘要；PEB/线程标志变化不应改变这些内核侧结果。
    bool kernelUnchanged = sameAntiDebug(adBefore, adAfter);
    emitLog(1, "result.summary", 0, "peb_masked_bits_clear=1 thread_hidden=1 kernel_queries_unchanged=" +
            std::string(kernelUnchanged ? "1" : "0"));
    // 正常收尾前写回 PEB 原值；线程隐藏状态按设计保留到当前线程/进程结束。
    bool restored = guard.restoreNow();
    printSummary(true, true, kernelUnchanged, restored);
    // 恢复失败属于权限/写入问题：进程退出后 PEB 修改消失，但本轮日志已标记不一致。
    if (!restored) throw CardError(4, "E_PERM", "PEB restore failed; process exit will discard changes");
    emitLog(1, "probe.ok", 0, "probe finished; PEB restored, thread hide persists until process exit");
    return 0;
}
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，
// 统一向 stderr 写 fatal 日志并返回 D02 退出码 0–4；不输出未知异常内容。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误按自带退出码与短码写出 fatal，err 为“短码: 原因”。
        emitLog(3, "fatal", e.code, "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底；仅在 err 中给简短 what()。
        emitLog(3, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏内容，同样按 E_INTERNAL(2) 兜底。
        emitLog(3, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--help` 不解析配置；`--selftest` 不调用 ntdll；默认模式需当前进程 PEB/堆字段可读、PEB 页写入（必要时临时改保护）与 `ThreadHideFromDebugger` 查询可用；`run` 中任何 `CardError` 由 `main` 记 `fatal` 并按 code 返回 1–4，守卫在异常展开时写回 PEB 原值。
检测/噪声：成功路径产生 `config.loaded`、`ntdll.resolved`、`peb.baseline`、`heap.baseline`、`antidebug.query`、`thread.query`、`peb.clear`、`peb.verify`、`thread.hide`、`thread.verify`、`result.summary`、`peb.restore`、`probe.ok` 日志与 `stdout` 文本表；`--observe-only` 只产生查询类日志，`--help` 不写日志，`--selftest` 只产生 `selftest.begin`/`selftest.ok`。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法到 `stdout`，不读配置、不写日志、不调用系统 API | 0 | `E_OK` |
| `--selftest` | 先按 D02 合并配置，再执行 31 条纯逻辑断言，`stdout` 输出 `selftest ok: total=31 failed=0 no_ntdll_call=1`；自检本身不调用 ntdll、不访问 PEB、不读文件 | 0（断言失败为 3） | `E_OK`（失败 `E_VERIFY`） |
| `--observe-only` | 解析 ntdll，读取 PEB/堆标志，执行三项反调试查询与线程隐藏基线查询并打印；不写 PEB、不调用 `NtSetInformationThread` | 0 | `E_OK`（`probe.ok` 注明 no PEB write） |
| 正常未调试进程（默认模式） | `BeingDebugged=0`、`NtGlobalFlag` 掩码位为 0，两处清零均为幂等空操作并记 `bytes=0`；`NtSetInformationThread(0x11)` 置位成功且查询返回 `hidden=1`；三项查询保持正常值；`peb.restore` 无脏字段 | 0 | `E_OK` |
| 基线下已附加调试器（假想对照场景） | 读取到 `BeingDebugged=1`、`NtGlobalFlag` 掩码位非 0、调试堆特征；清零 PEB 字段并隐藏当前线程后，PEB 复核通过、线程查询 `hidden=1`；三项内核查询仍报告 `debugged=1` 且与基线一致；收尾写回 PEB 原值 | 0 | `E_OK`（`kernel_queries_unchanged=1`） |
| PEB 页被设为只读（硬化/安全产品） | `writeBytes` 临时 `VirtualProtect(PAGE_READWRITE)`、写入后恢复旧保护，日志记 `temp_protect=1` | 0 | `E_OK` |
| `VirtualProtect(PAGE_READWRITE)` 被拒 | 不写入该字段，守卫按已写内容回滚，按权限错误退出（ACG/EDR 阻断等环境下的预期失败面，未实测） | 4 | `E_PERM`（`fatal`） |
| PEB 为空、字段页不可读、`ProcessHeap` 字段不可读、写入跨页、源页被 `PAGE_GUARD` 保护 | 在写入前或写入时拒绝，不继续修改后续字段 | 3 | `E_VERIFY`（`fatal`） |
| 清零后复核发现掩码位仍非 0 | 判定写入未生效或被并发改写，抛校验失败，守卫写回原值 | 3 | `E_VERIFY`（`fatal`） |
| `--debug-flags-mask` 为 0、非法或越界；`--hide-thread-class` 不在 `1..0x7f`；`--peb-offset-set=x86`（x64 构建） | 参数/配置校验拒绝，不解析 ntdll、不读写 PEB | 1 | `E_ARG` |
| `<HIDE_THREAD_CLASS>` 非 `0x11` | `NtSetInformationThread` 可能返回信息类/参数非法，按校验失败退出；即使调用成功，后续固定以 `0x11` 验证，通常因 `hidden=FALSE` 以 `E_VERIFY` 失败 | 3 | `E_VERIFY`（`fatal`） |
| `NtSetInformationThread` 返回 `STATUS_ACCESS_DENIED`/`STATUS_PRIVILEGE_NOT_HELD` | 记为权限错误，守卫写回已改 PEB 字段 | 4 | `E_PERM`（`fatal`） |
| `NtSetInformationThread` 成功但 `NtQueryInformationThread(0x11)` 返回 `hidden=FALSE` 或其他负状态 | 判定验证失败，守卫写回 PEB 原值 | 3（权限类状态为 4） | `E_VERIFY` / `E_PERM`（`fatal`） |
| `NtQueryInformationProcess`/`NtQueryInformationThread` 被拒（受保护进程/权限不足） | 停止后续步骤，守卫写回已改 PEB 字段 | 4 | `E_PERM`（`fatal`） |
| `ProcessDebugObjectHandle` 返回 `STATUS_PORT_NOT_SET(0xC0000353)` | 视为无调试对象正常分支，继续查询与流程 | 0 | `E_OK` |
| `NtQueryInformationProcess`/`NtQueryInformationThread` 返回其他负状态 | 视为查询失败，不把未知状态当成“未调试” | 3 | `E_VERIFY`（`fatal`） |
| 正常收尾 `guard.restoreNow()` 失败 | 记录 `peb.restore_failed`（WARN），打印摘要后按权限错误退出；析构路径只记 WARN 不覆盖原异常 | 4 | `E_PERM`（`peb.restore_failed` + `fatal`） |
| `ntdll.dll` 不在 System32 或导出不在其映像内 | 在读取 PEB 前拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或为目录 | 文件层拒绝，不进入合并 | 1 | `E_ARG` |
| 配置路径/文件访问被拒；`ReadFile` 被拒 | 文件层拒绝 | 4 | `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| JSON 已知字段非字符串；环境变量数值解析失败 | 类型/解析校验拒绝 | 3 | `E_VERIFY` |
| 非 x64 构建 | 编译期静态断言仅覆盖 x64 布局，运行时 `run`/`loadConfig` 在读取 PEB 前拒绝 | 3 | `E_VERIFY` |
| 未知命令行参数、缺值、`--log-level` 非枚举 | 命令行解析阶段拒绝 | 1 | `E_ARG` |

## 对应检测观测

以下观测点依据库内 [检测映射：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/检测映射.md)、[机制与源码拆解：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/机制与源码拆解.md)、[沙箱与调试器检测命令卡](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/沙箱与调试器检测.md)、[T1622 Debugger Evasion 原子测试](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1622/T1622.md) 与 Windows SDK 公开文档整理。库内该检测映射目前没有反调试（`BeingDebugged`/`NtGlobalFlag`/线程隐藏）专节，本卡只做文档核对，未在实机采集事件；具体规则名、字段与阈值**写卡时回填**。

- **PEB 字段改写与页保护翻转**：本卡对 `PEB.BeingDebugged`（1 字节）与 `PEB.NtGlobalFlag`（4 字节）的写入都发生在自身进程内存中；普通进程 PEB 页已是 `PAGE_READWRITE`，只表现为对自身映像外一页的短时写入，不产生 Sysmon 事件。若 PEB 页被硬化/安全产品设为只读，写入前会出现一次针对 PEB 页的 `VirtualProtect(PAGE_READWRITE)` 与随后恢复旧保护的调用（本卡记 `temp_protect=1`）；在具备 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）或 EDR 内存保护遥测的环境中，可观察 `NtProtectVirtualMemory` 的目标页为 PEB 所在页、`NewProtect` 含写权限且调用方为测试进程自身，并与随后对 `BeingDebugged`/`NtGlobalFlag` 的读取或写入关联。PEB 字段值本身不在标准日志里，需由 EDR 内存读取、调试器附加状态或进程内自检输出提供；`BeingDebugged` 从 1 变 0、`NtGlobalFlag` 的 `0x70` 位被清掉的「基线—复核」差异可作为用户态行为线索，但正常进程两者本为 0 时没有写入。字段名与 provider 可用性随 Windows build 变化，规则名与阈值**写卡时回填**。
- **`NtSetInformationThread(ThreadHideFromDebugger)` 调用**：本卡对当前线程调用一次 `NtSetInformationThread(0x11, NULL, 0)`，随后用 `NtQueryInformationThread(0x11)` 验证。用户态 EDR 钩子、内核 ETW-TI 的 `NtSetInformationThread` 事件（若该 build 提供）或调试器日志可能看到 `ThreadInformationClass=0x11`、长度 0、空缓冲与调用线程；该调用通常不落 Systems/Security 事件，Sysmon 也没有对应事件号。行为观测上，被隐藏的线程对用户态调试器表现为调试事件/断点命中异常或调试器无法在该线程中断下断点，但已附加调试器仍保持进程级附加状态，内核调试器与硬件断点行为不受该标志约束；不同调试器可能忽略异常或继续工作，不能把「调用成功」等同于调试器失效。检测可把「`NtQueryInformationProcess` 连续反调试查询 + `NtSetInformationThread(0x11)` + `NtQueryInformationThread(0x11)` 紧邻出现」作为组合线索，并结合进程是否处于调试会话、线程创建/退出遥测（`Microsoft-Windows-Kernel-Process`）关联；规则名与阈值**写卡时回填**。
- **三项 `NtQueryInformationProcess` 反调试查询组合**：本卡在同一进程内先以信息类 `0`（`ProcessBasicInformation`）定位 PEB，再依次调用 `7`（`ProcessDebugPort`）、`30`（`ProcessDebugObjectHandle`）、`31`（`ProcessDebugFlags`），动作后再重复一次。检测侧可关注短时间内同一进程对 `NtQueryInformationProcess` 的多个信息类调用（尤其 `30` 返回 `STATUS_PORT_NOT_SET(0xC0000353)` 的正常路径）、以及随后对 `NtQueryInformationThread(0x11)` 的查询；用户态钩子或 ETW-TI（如提供）可记录参数与返回值。普通调试器、崩溃转储工具、运行时诊断与反作弊组件也可能查询这些信息类，单独一次查询误报较高，需结合调用序列、进程来源与后续行为；若安全产品钩住这些导出，本卡日志只能记录钩子返回的值，无法证明内核真实状态。规则名与阈值**写卡时回填**。
- **`ProcessHeap` 堆标志读取与调试堆**：`ProcessHeap` 指针与 `Flags`/`ForceFlags` 的读取是对自身进程内存的只读访问，无系统调用级别的通用事件；不会因本卡出现 Sysmon 7（加载模块）、8（`CreateRemoteThread`）或 10（`ProcessAccess`）。防守方可把「`NtGlobalFlag` 被清零后 `ProcessHeap.Flags` 仍含调试位」或「PEB 字段与堆头状态不一致」作为样本自检逻辑的分层线索，并在 EDR 内存读取或进程内回调记录中寻找对 `PEB`/`ProcessHeap` 偏移的读取序列；仅凭单次内存快照容易与调试器退出后的状态、热补丁或安全产品自身修改混淆，需结合进程基线与调试器附加事件（如调试子系统的 `Debug` 审计、EDR 进程上下文）。规则名与阈值**写卡时回填**。
- **Sysmon 与 Windows 事件关联**：直接运行靶场 EXE 时可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（开启命令行审核时含命令行）；本卡不跨进程、不建远程线程、不加载新模块，通常**不产生** Sysmon 7/8/10 与安全日志 4656/4663 的对象打开事件。若测试时附加了用户态调试器，调试器自身启动与调试 API 使用会在调试器进程侧留下进程创建与模块加载记录，可与测试进程时间线对齐。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；周边规则方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 与库内映射**：本卡对应 `T1622`（Debugger Evasion，<https://attack.mitre.org/techniques/T1622/>；描述覆盖 `IsDebuggerPresent`、`NtQueryInformationProcess` 与手工检查 PEB `BeingDebugged` 等调试规避行为，见 [T1622 原子测试](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1622/T1622.md)），原生 API 调用形态可参照 `T1106`（Native API）的通用说明。库内该卡专属检测规则映射条目与具体规则名、阈值**写卡时回填**；本卡自身日志属程序输出，不等同于系统遥测。

## 清理与回滚

- 程序内正常清理：默认模式在收尾时调用 `PebWriteGuard::restoreNow()`，把被改写的 `BeingDebugged` 与 `NtGlobalFlag` 按原值写回（只读页同样走临时 `VirtualProtect` + 恢复），并记 `peb.restore`；`--observe-only` 与 `--selftest` 不写任何 PEB 字段，无需回滚。
- 异常回滚：任何 `CardError` 或未预期异常在 `PebWriteGuard` 析构时触发写回；若写回失败，析构只记 `peb.restore_failed`（WARN）不覆盖原异常，正常收尾路径写回失败则以退出码 4（`E_PERM`）结束。进程被强制终止时 PEB 字段随进程地址空间回收而消失，不会写入磁盘、注册表或服务；无法写回且需继续观察时，终止自建靶场进程或恢复测试虚拟机快照即可。
- 线程隐藏状态：`ThreadHideFromDebugger` 按公开资料为只能置位、不可通过再次调用清除的标志，本程序不做反向调用；该状态仅影响当前线程并随线程/进程结束消失。不要在长期运行的宿主或生产进程中测试；若在调试会话中测试，结束测试进程并关闭调试器后重新启动新进程即可获得干净基线。
- 删除测试产物：删除编译产生的 `调试隐藏标志与ThreadHideFromDebugger.exe`、`.obj`、重定向的 `stdout` 表格文件与 `probe.jsonl`、临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_PEB_OFFSET_SET`、`CSKF_DEBUG_FLAGS_MASK`、`CSKF_HIDE_THREAD_CLASS`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PEB_OFFSET_SET CSKF_DEBUG_FLAGS_MASK CSKF_HIDE_THREAD_CLASS`）；若为采集临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。
- 复验方法：先运行 `--selftest` 确认纯逻辑断言通过；再运行 `--observe-only` 核对基线 `BeingDebugged=0`、`NtGlobalFlag` 掩码位为 0、`debug_heap=0`、线程隐藏为 0、三项内核查询均为未调试值；默认运行后检查 `stderr` 末段 `result.summary`/`peb.restore`/`probe.ok` 与退出码 0，并用 `jq -c .` 校验日志每行是合法 JSON；若观察写入路径，可另起一个已知附加调试器的自建测试进程做对照并核对 `temp_protect` 与 `peb.restore`。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-225 需求行与交付约定）、[代码卡 README](../README.md)（`hook/` 目录导航；本次按限制只写卡文件，未改 README 与交接表）。
- [检测映射：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/检测映射.md)、[机制与源码拆解：行为规避与环境指纹](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/机制与源码拆解.md)、[上游原文说明](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/README.md)（pafish/al-khaser/VMDE/MicrosoftDocs/MITRE 摘录的固定提交、许可与静态阅读声明）。
- [pafish debuggers.c](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/pafish/pafish/debuggers.c)（`debug_beingdebugged_peb` 以 `PEB->BeingDebugged == 1` 判断调试器、`debug_isdebuggerpresent` 与 `debug_outputdebugstring` 的检查形态，均为静态阅读，未执行）、[T1622 Debugger Evasion 原子测试](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1622/T1622.md)（ATT&CK 描述与 PowerShell 调试线索检查）、[沙箱与调试器检测命令卡](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/沙箱与调试器检测.md)（隔离会话中 `IsDebuggerPresent`/`CheckRemoteDebuggerPresent` 等只读检查的对照）。
- 同目录相关卡：[进程缓解策略探测](进程缓解策略探测.md)（D02 四层配置、严格 JSON、离线自检与 ACG/CFG/CET 查询的写法参考）、[ntdll 逐函数脱钩恢复](ntdll逐函数脱钩恢复.md)（从 System32 核对 ntdll、`VirtualProtect` 页保护翻转与回滚守卫的写法参考）。
- 日志与规则方向参考：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| VirtualProtect function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0 |
| VirtualQuery function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> | 同上 commit | 文档 CC BY 4.0 |
| PROCESS_BASIC_INFORMATION structure (winternl.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/ns-winternl-process_basic_information> | 同上 commit | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| pafish（a0rtega/pafish） | a0rtega | <https://github.com/a0rtega/pafish> | 库内登记 commit `b497899ff355ea7b9ecc1f5cd34a9fd1def02aec`（2026-12-20 取得，仅归档 `debuggers.c` 等静态阅读文件） | GPL-3.0（仅作机制描述与出处，未复制源码） |
| MITRE ATT&CK：T1622 Debugger Evasion | The MITRE Corporation | <https://attack.mitre.org/techniques/T1622/> | 页面版本以官方站点为准；库内摘录为 Enterprise ATT&CK 20.1 | CC BY-SA 4.0（编号、名称与描述仅作出处标注） |

说明：`NtQueryInformationProcess`/`NtSetInformationThread`/`NtQueryInformationThread` 的信息类数值、`PEB`/`ProcessHeap` 内部偏移与 `ThreadHideFromDebugger` 的置位后行为来自本卡编写时的公开研究资料与 Windows build 静态核对，未在本机编译、运行或验证；不同 Windows 版本、安全产品钩子与调试器实现可能改变返回状态与可见行为，正式使用前须在隔离靶场按卡内 `校验：` 行重新核对。

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、结构体名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；pafish 原文按 GPL-3.0 许可保留在库内，本卡源码未并入其代码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥、绝对地址与真实恶意代码，示例时间戳、日志取值与配置字段均为虚构或占位值。
取得日期：2026-12-22。






