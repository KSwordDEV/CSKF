# CreateRemoteThread 远程线程加载 DLL（R-C2X-14）
语言/运行时：C++17（MSVC x64；MinGW-w64 语法检查） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（本机核对 19.44.35228） ｜ 前提与权限：仅已授权隔离靶场或自有测试虚拟机；注入端与目标同架构（AMD64）；对目标进程拥有 `PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`（必要时用 `PROCESS_QUERY_LIMITED_INFORMATION` 替换查询权限）；目标非 PPL/受保护进程；DLL 自备且无害（本卡不提供载荷 DLL） ｜ 动作：OpenProcess → GetModuleHandleW("kernel32.dll") → GetProcAddress("LoadLibraryW") → 位数校验 → VirtualAllocEx(MEM_COMMIT、MEM_RESERVE、PAGE_READWRITE) → WriteProcessMemory（UTF-16 路径含 NUL）→ CreateRemoteThread → WaitForSingleObject → GetExitCodeThread → VirtualFreeEx → CloseHandle ｜ 占位符：`<TARGET_PID>`、`<DLL_PATH>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-14 的完整可编译 C++17 单文件实现，源文件保存为 `CreateRemoteThread加载DLL.cpp`（UTF-8 无 BOM）。程序按经典 DLL 注入调用链对 `<TARGET_PID>` 指定的自建测试进程工作：`OpenProcess`（`PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION | PROCESS_VM_WRITE`，掩码 `0x42A`；首次被拒时回退一次为 `0x102A`）→ 读取目标映像名并拒绝系统关键进程 → `GetModuleHandleW(L"kernel32.dll")` → `GetProcAddress("LoadLibraryW")` → `IsWow64Process2`（取不到时回退 `IsWow64Process`）位数校验 → `VirtualAllocEx(MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 分配路径缓冲区 → `WriteProcessMemory` 写入带结尾 NUL 的 UTF-16 `<DLL_PATH>` → `CreateRemoteThread(lpStartAddress = LoadLibraryW, lpParameter = 远程路径地址)` → `WaitForSingleObject` → `GetExitCodeThread`（0 表示 `LoadLibraryW` 返回 NULL）→ `VirtualFreeEx` → `CloseHandle`。目标进程中的 `LoadLibraryW` 把 DLL 作为真实模块映射进目标地址空间，因此成功加载会产生模块加载事件（Sysmon 7 `ImageLoad`），这与 R-C2X-15 写 shellcode 的匿名可执行页不同。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：4 个占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节。本卡只使用 D02 已登记的占位符：`<TARGET_PID>`（uint32，默认 `1234`，仅示意）、`<DLL_PATH>`（path，默认 `C:\lab\app\proxy.dll`，长度 ≤260 字符，位数与目标一致）、`<LOG_LEVEL>`（默认 `INFO`）、`<CONFIG_FILE>`（默认 `./cskf.json`）。编译期默认值只是占位符：正式运行必须由命令行、环境变量或 JSON 显式提供目标 PID 与 DLL 路径，缺任一项按参数错误退出 1；`--selftest` 例外，它用占位符默认值做离线校验，不接触任何进程。

安全边界与约定：

- 只对已授权隔离靶场、自有测试虚拟机或自建测试进程运行；不向系统关键进程、PPL/受保护进程、第三方进程或生产主机注入。代码在 `OpenProcess` 之后读取目标映像名，命中 `system`、`registry`、`memcompression`、`smss.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`lsass.exe`、`winlogon.exe`、`svchost.exe`、`lsaiso.exe`、`dwm.exe` 时在分配任何远程内存前退出 1（`E_ARG`）。这一检查是防误操作的保护栏，不是安全边界：进程名可被改名伪造，真正的隔离靠靶场与操作者确认。
- 位数一致：程序要求注入端与目标的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`）。注入端不是 x64、目标是 WOW64/32 位或其他架构时，在 `VirtualAllocEx` 之前退出 3（`E_VERIFY`）。32 位目标不在本卡范围（需要 32 位注入端与 32 位 DLL）。
- 目标保护：PPL/受保护进程禁止普通进程取得 `PROCESS_CREATE_THREAD`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`、`PROCESS_QUERY_INFORMATION` 等权限，只保留 `PROCESS_QUERY_LIMITED_INFORMATION` 子集（见[进程安全与访问权限](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights) 的 Protected Processes 一节）。本卡不做绕过：首次 `OpenProcess(0x42A)` 返回 `ERROR_ACCESS_DENIED` 时，回退用 `PROCESS_QUERY_LIMITED_INFORMATION` 替换 `PROCESS_QUERY_INFORMATION`（掩码 `0x102A`）再试一次，只为在失败前完成状态读取与映像名检查；对 PPL 进程，后续 `VirtualAllocEx`/`CreateRemoteThread` 仍会返回 `ERROR_ACCESS_DENIED` 并退出 4。回退会多产生一次 `OpenProcess` 调用，检测上可能出现两条 Sysmon 10。
- DLL 自备且无害：`<DLL_PATH>` 指向操作者自己构建的测试 DLL（例如 `DllMain` 只返回 `TRUE`、不做网络/文件/进程操作的空模块），本卡不提供载荷 DLL，也不提供真实 C2、下载器或规避 EDR/杀软的步骤。DLL 的位数必须与目标进程一致，且其依赖在被加载时能被目标进程解析。
- `LoadLibraryW` 语义（[官方文档](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw)）：给出完整路径时只搜索该路径；给相对路径或不带路径的模块名时按标准 DLL 搜索顺序查找；未写扩展名时追加 `.DLL`；若模块已在目标中加载，`LoadLibrary` 只把引用计数加一并返回已有句柄，不会产生新的加载事件；`DllMain` 返回 `FALSE` 时系统卸载 DLL 并让 `LoadLibrary` 返回 `NULL`。本卡应在靶场使用绝对路径，避免搜索顺序与 DLL 重定向带来的歧义。
- 日志不含 DLL 内容、令牌或凭据；`msg` 只含 PID、规范化的 DLL 路径、UTF-16 字符数/参数字节数、内核与函数地址、远程基址、线程 ID、访问掩码、退出码与 Win32 错误码。

### 调用链关键约定与易错点

1. **`lpParameter` 指向远程内存中的 UTF-16 路径**。`CreateRemoteThread` 只把 `lpParameter` 原样传给线程入口，不会复制或校验它指向的内容；路径字符串必须生活在目标进程的地址空间里。本卡用 `VirtualAllocEx` 分配 `(wcslen(路径) + 1) × 2` 字节的 `PAGE_READWRITE` 私有页，再 `WriteProcessMemory` 写入宽字符路径和结尾 `L'\0'`。`+1` 不能省：缺 NUL 会让 `LoadLibraryW` 读过缓冲区末尾。路径上限 260 字符时写入大小不超过 `(260 + 1) × 2 = 522` 字节，系统按页取整为 4 KiB 区域。这个页只存数据、永不执行，所以不需要 `VirtualProtectEx`、不需要 `PAGE_EXECUTE_*`，也不需要 `FlushInstructionCache`。
2. **线程起始地址是 `LoadLibraryW`**。`GetModuleHandleW(L"kernel32.dll")` 取本进程已加载的 kernel32 基址（不增加引用计数，不能对它调用 `FreeLibrary`），再用 `GetProcAddress(k32, "LoadLibraryW")` 取导出地址。kernel32 是系统 KnownDLL，在同一台机器、同一启动周期内映射到所有 x64 进程的同一基址，因此本地解析出的地址对同架构目标有效；跨架构或跨机器不能这样假定。`LoadLibraryW` 的签名 `HMODULE WINAPI LoadLibraryW(LPCWSTR)` 与 `LPTHREAD_START_ROUTINE` 的 `DWORD WINAPI ThreadProc(LPVOID)` 在 x64 上都用同一调用约定、第一个参数都在 `RCX`，所以地址可直接作为线程入口，`lpParameter` 会被当作 `lpFileName`；`LoadLibraryW` 返回到 `RAX`，系统再把返回值截断为线程退出码。
3. **返回值是 HMODULE，但线程退出码只有 DWORD**。`GetExitCodeThread` 返回的 `DWORD` 是 `LoadLibraryW` 返回的 64 位 `HMODULE` 的低 32 位：`0` 表示 `LoadLibraryW` 返回 `NULL`（加载失败），非 0 表示句柄低 32 位非 0。由于截断，程序无法从退出码还原完整 64 位模块句柄；理论上前者的低 32 位也可能恰好为 0，所以「退出码非 0」是成功的必要指标而非完整证明，确认模块真正进入目标应在目标侧用模块列表（如 `EnumProcessModules`）或 Sysmon 7 `ImageLoad` 核对。`LoadLibraryW` 返回非 `NULL` 也只说明 DLL 被映射（`DllMain` 返回了 `TRUE`），不代表 DLL 做了任何预期动作。目标里读不到 `LoadLibraryW` 的 `GetLastError`，失败原因要结合路径、位数、依赖与目标侧观测排查。
4. **`STILL_ACTIVE`（259）有歧义**。`GetExitCodeThread` 在线程未终止时返回 `STILL_ACTIVE`，但线程退出码本身也可能正好是 259；因此程序只在 `WaitForSingleObject` 返回 `WAIT_OBJECT_0` 后才把退出码当结果。等待超时或失败后，程序用 `GetExitCodeThread` 探测一次：值不是 `STILL_ACTIVE` 才认为线程已结束；等于 `STILL_ACTIVE` 时保守按“仍可能运行”处理，不释放路径缓冲区。
5. **句柄权限与两种掩码**。`VirtualAllocEx`/`VirtualFreeEx` 需要 `PROCESS_VM_OPERATION`（`0x8`），`WriteProcessMemory` 需要 `PROCESS_VM_WRITE`（`0x20`）与 `PROCESS_VM_OPERATION`，`CreateRemoteThread` 需要 `PROCESS_CREATE_THREAD`（`0x2`），其文档同时列出 `PROCESS_QUERY_INFORMATION`（`0x400`）、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE` 与 `PROCESS_VM_READ`（`0x10`）；`IsWow64Process2` 与 `QueryFullProcessImageNameW` 需要 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`（`0x1000`）。本卡按需求行申请 `0x42A` 四个权限，不申请 `PROCESS_VM_READ` 与 `PROCESS_ALL_ACCESS`：需求行的调用链只做写入与建线程，不需要读目标内存；若某目标或系统版本对 `CreateRemoteThread` 强制要求 `PROCESS_VM_READ` 而返回 `ERROR_ACCESS_DENIED`，改动点在 `kAccessBase` 与 `kAccessLimitedQuery` 两个常量（各加上 `PROCESS_VM_READ`，变为 `0x43A`/`0x103A`），检测上的 `GrantedAccess` 也随之变化。回退掩码 `0x102A` 用权限更小的 `PROCESS_QUERY_LIMITED_INFORMATION` 替换 `PROCESS_QUERY_INFORMATION`，只影响查询类调用，不影响写内存与建线程所需权限。
6. **等待与超时分工**。`WaitForSingleObject` 等待的是线程对象进入有信号状态（线程终止）；`WAIT_OBJECT_0` 表示 `LoadLibraryW` 已返回，`WAIT_TIMEOUT` 表示超时仍未返回（例如目标线程正持有加载器锁、`DllMain` 很慢或被阻塞），`WAIT_FAILED` 表示等待 API 自身失败。超时后不能立刻 `VirtualFreeEx`：路径缓冲区可能仍被 `LoadLibraryW` 读取。只有确认线程已结束（`WAIT_OBJECT_0`，或超时/失败后探测到退出码不是 `STILL_ACTIVE`）才释放远程页；否则跳过释放、写 `cleanup.skip` 日志并退出 2。
7. **资源清理顺序**。正常路径顺序是 `VirtualFreeEx(hProcess, base, 0, MEM_RELEASE)` → `CloseHandle(hThread)` → `CloseHandle(hProcess)`。`MEM_RELEASE` 要求 `dwSize` 为 0 且 `lpAddress` 是 `VirtualAllocEx` 返回的基址。源码中守卫声明顺序为 `proc → thread → remote`，析构按逆序执行 `remote → thread → proc`，异常栈展开时也会先尝试释放远程页再关句柄；线程仍活跃时先 `remote.disarm()`，避免析构释放路径缓冲区。`CreateRemoteThread` 返回的线程句柄自带完全访问权限（含 `SYNCHRONIZE`、`THREAD_QUERY_INFORMATION`），可直接用于等待与取退出码。

### 与 R-C2X-15（远程线程写 shellcode）的对照

| 对比项 | 本卡（R-C2X-14 加载 DLL） | R-C2X-15（写 shellcode） |
| --- | --- | --- |
| 远程分配用途与保护 | 路径字符串数据页，`PAGE_READWRITE`，≤522 字节（页取整 4 KiB） | shellcode 代码页，`PAGE_EXECUTE_READWRITE` 或先 `PAGE_READWRITE` 再 `PAGE_EXECUTE_READ` |
| 保护变更与指令缓存 | 不改保护，不调用 `VirtualProtectEx`；不需要 `FlushInstructionCache` | 可选 `VirtualProtectEx(PAGE_EXECUTE_READ)`，写后调用 `FlushInstructionCache` |
| 线程起始地址 | `kernel32.dll` 中的导出 `LoadLibraryW`（已加载模块内） | `VirtualAllocEx` 返回的匿名私有地址 |
| 线程退出码含义 | `LoadLibraryW` 返回的 `HMODULE` 低 32 位；0 = 加载失败 | shellcode 返回值或 `ExitThread` 参数；0 通常为测试桩正常返回 |
| 目标模块变化 | DLL 被映射为 `MEM_IMAGE` 并进入目标模块列表；首次加载产生 Sysmon 7 | 不经加载器，不产生模块加载，模块列表不变 |
| 目标残留 | DLL 留在目标中直到目标退出（`LoadLibrary` 增加引用计数，本卡不调用 `FreeLibrary`） | 线程结束后本卡释放远程页，目标无残留代码页 |
| `OpenProcess` 掩码 | `0x42A`（回退 `0x102A`），不含 `PROCESS_VM_READ` | `0x43A`，含 `PROCESS_VM_READ` |

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 目标自建测试进程 PID；0、4、当前进程 PID 与系统关键映像名被拒绝 |
| `<DLL_PATH>` | path，默认 `C:\lab\app\proxy.dll`；长度 ≤260 字符，位数与目标一致 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll` | 自备无害 DLL 的路径；校验后转 UTF-16 并写入目标 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有的程序选项（不是 D02 占位符）：`--wait-ms 100..600000`（默认 `5000`，只从命令行读取）、`--selftest`（只校验配置、DLL 路径换算与日志格式，不调用 `OpenProcess` 及任何进程操作 API）、`--help`（打印用法退出 0）。正式运行时 `--pid`/`CSKF_TARGET_PID`/`target_pid` 至少一处提供目标，`--dll`/`CSKF_DLL_PATH`/`dll_path` 至少一处提供路径；只有编译期默认值可用时退出 1（`E_ARG`）。`--pid abc` 归参数错误退出 1，`CSKF_TARGET_PID=abc` 归环境变量解析失败退出 3（`E_VERIFY`）；`--dll` 为空、非法 UTF-8 或超过 260 字符退出 1。

隔离靶场用的 `cskf.json` 示例（仅这三个字段）：

```json
{
  "target_pid": 1234,
  "dll_path": "C:\\lab\\app\\proxy.dll",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 换成自建测试进程的实际 PID，`dll_path` 指向自备无害测试 DLL 的绝对路径；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库；`dll_path` 为 UTF-8 字符串，非 ASCII 路径建议经此 JSON 提供（Windows 下 `main(int, char**)` 的命令行与环境变量按 ANSI 代码页传入，非 ASCII 文本可能无法按 UTF-8 正确解析）。
检测/噪声：读取配置文件本身不产生目标侧改动；配置内容不写入日志（`config.loaded` 只含 PID、DLL 路径、参数字节数、超时、日志级别与 `selftest` 标记），未知字段只记一次计数告警，不打印字段名与字段值。

注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：PowerShell `$env:CSKF_TARGET_PID='1234'; $env:CSKF_DLL_PATH='C:\CSKF\lab\harmless.dll'; $env:CSKF_LOG_LEVEL='DEBUG'`，Bash `export CSKF_TARGET_PID=1234 CSKF_DLL_PATH='C:\CSKF\lab\harmless.dll' CSKF_LOG_LEVEL=DEBUG`；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=1234 /DCSKF_DLL_PATH_DEFAULT=\"C:\\CSKF\\lab\\harmless.dll\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=2345`，后者覆盖 JSON 的 `target_pid=3456` 与宏默认值；`--selftest` 用于在不打开进程的前提下确认最终取值。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `rtinject`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（仅 `selftest.log` 写样例行字节数、`write.ok` 写实际写入字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`openprocess.ok`、`openprocess.retry`、`openprocess.fail`、`target.info`、`target.reject`、`api.kernel32`、`api.resolved`、`api.fail`、`arch.ok`、`arch.fail`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`thread.created`、`thread.create_fail`、`thread.wait`、`thread.probe`、`thread.exited`、`load.ok`、`load.fail`、`cleanup.freed`、`cleanup.skip`。

一条虚构的成功流程日志示例（时间戳、PID、内核地址、远程地址、线程 ID 与退出码均为示意值，不是实测输出；实际日志中反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"rtinject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 dll=C:\\lab\\app\\proxy.dll param_bytes=42 wait_ms=5000 log_level=INFO selftest=0"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"rtinject","event":"openprocess.ok","session_id":"","task_id":"","rc":0,"msg":"process opened: pid=1234 access=0x42A","duration_ms":1}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"rtinject","event":"target.info","session_id":"","task_id":"","rc":0,"msg":"target image: C:\\CSKF\\lab\\test-target.exe"}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"rtinject","event":"api.kernel32","session_id":"","task_id":"","rc":0,"msg":"kernel32 module handle: 0x7FFB12340000","duration_ms":0}
{"ts":"2026-12-22T08:00:00.134Z","level":"INFO","component":"rtinject","event":"api.resolved","session_id":"","task_id":"","rc":0,"msg":"LoadLibraryW resolved: kernel32=0x7FFB12340000 address=0x7FFB1234A2B0","duration_ms":0}
{"ts":"2026-12-22T08:00:00.136Z","level":"INFO","component":"rtinject","event":"arch.ok","session_id":"","task_id":"","rc":0,"msg":"architecture match via IsWow64Process2: injector=0x8664 target=0x8664"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"rtinject","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote path buffer allocated: protect=PAGE_READWRITE (0x04) size=42 base=0x1F0000","duration_ms":0}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"rtinject","event":"write.ok","session_id":"","task_id":"","rc":0,"msg":"UTF-16 DLL path written to target: chars=20 bytes=42 includes NUL","bytes":42,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.148Z","level":"INFO","component":"rtinject","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread created: tid=4321 start=LoadLibraryW@0x7FFB1234A2B0 param=0x1F0000","duration_ms":1}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"rtinject","event":"thread.wait","session_id":"","task_id":"","rc":0,"msg":"remote thread signaled: LoadLibraryW returned or thread terminated","duration_ms":7}
{"ts":"2026-12-22T08:00:00.156Z","level":"INFO","component":"rtinject","event":"load.ok","session_id":"","task_id":"","rc":0,"msg":"remote LoadLibraryW returned non-zero HMODULE low32=0x12340000 (thread exit code; full 64-bit HMODULE not retrievable from DWORD exit code)"}
{"ts":"2026-12-22T08:00:00.158Z","level":"INFO","component":"rtinject","event":"cleanup.freed","session_id":"","task_id":"","rc":0,"msg":"remote path buffer released with MEM_RELEASE","duration_ms":1}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；排查时按 `event`、`level`、`rc`、`err` 过滤。日志不含 DLL 内容与凭据，但 `msg` 含 PID、DLL 路径、数据页地址、线程 ID 与退出码，属于本机操作留痕；被重定向到文件时该文件的创建/写入由调用方 shell 触发。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 正常完成：远程线程结束、退出码非 0 且远程路径缓冲区已释放；`--help`；`--selftest` 成功；等待超时后探测发现线程已结束、退出码非 0 且清理成功 |
| 1 | `E_ARG` | 未知参数、缺值、`--pid` 非十进制或为 0/4/当前进程、`--dll` 为空、`--wait-ms` 越界或非十进制、`log_level` 非枚举、DLL 或配置路径非法 UTF-8/超过 260 字符、显式配置不存在或不可读、正式运行缺少显式 `TARGET_PID` 或 `DLL_PATH`、JSON `target_pid` 为负数或超过 uint32、目标映像命中系统关键进程黑名单、`OpenProcess` 返回 `ERROR_INVALID_PARAMETER` |
| 2 | `E_TIMEOUT` | `WaitForSingleObject` 超时且探测显示线程仍在运行（`STILL_ACTIVE`）：跳过 `VirtualFreeEx`、关闭句柄、退出 2 |
| 2 | `E_INTERNAL` | `OpenProcess` 非权限/非参数错误；`GetModuleHandleW`/`GetProcAddress` 失败；`IsWow64Process2`/`IsWow64Process` 非权限错误；`VirtualAllocEx`/`WriteProcessMemory`/`CreateRemoteThread` 非权限错误；`WaitForSingleObject` 失败或返回意外值；`GetExitCodeThread` 失败；远程 `LoadLibraryW` 返回 NULL（线程退出码 0）；`VirtualFreeEx` 失败且目标进程仍存活；意外异常 |
| 3 | `E_JSON` | JSON 配置文件为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_TARGET_PID` 非十进制整数或溢出；JSON 字段类型不符（`target_pid` 非数字、`dll_path`/`log_level` 非字符串）或 `target_pid` 为小数/指数；注入端非 x64；目标非 x64（WOW64/32 位/其他架构）；`WriteProcessMemory` 短写 |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（两种掩码都失败，含 PPL/受保护进程）；`IsWow64Process2`/`IsWow64Process`、`VirtualAllocEx`、`WriteProcessMemory`、`CreateRemoteThread` 返回拒绝访问；默认配置读取被拒（`VirtualFreeEx` 被拒且目标仍存活时记 `cleanup.freed` ERROR，主流程按清理失败退出 2，不归入 4） |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `CreateRemoteThread加载DLL.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；代码逐段注释了四层配置合并、JSON 校验、参数与路径校验、每一步 Win32 调用、`GetLastError` 分支、超时处理与 RAII/手工清理顺序。

```cpp
// CreateRemoteThread加载DLL.cpp
// R-C2X-14：用远程线程在目标进程中调用 LoadLibraryW 加载 DLL（C++17，Windows x64）
// 主流程：
//   OpenProcess（PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
//                PROCESS_VM_WRITE，合计 0x42A；被拒绝时回退一次，把 QUERY_INFORMATION 换成
//                PROCESS_QUERY_LIMITED_INFORMATION，合计 0x102A）
//   -> QueryFullProcessImageNameW 读取目标映像名，拒绝系统关键进程
//   -> GetModuleHandleW(L"kernel32.dll") -> GetProcAddress("LoadLibraryW")
//   -> IsWow64Process2（不可用时回退 IsWow64Process）校验注入端与目标均为 x64
//   -> VirtualAllocEx(MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) 分配路径缓冲区
//   -> WriteProcessMemory 写入 UTF-16（含结尾 NUL）的 DLL 路径
//   -> CreateRemoteThread(lpStartAddress = LoadLibraryW, lpParameter = 远程路径缓冲地址)
//   -> WaitForSingleObject(超时) -> GetExitCodeThread（退出码 = HMODULE 截断为 DWORD，0 表示失败）
//   -> VirtualFreeEx(MEM_RELEASE) -> CloseHandle（线程句柄、进程句柄）
//
// 配置注入（R-C2X-D02）：
//   命令行 --pid/--dll/--log-level/--config > 环境变量 CSKF_TARGET_PID / CSKF_DLL_PATH /
//   CSKF_LOG_LEVEL / CSKF_CONFIG > JSON 配置文件字段 target_pid / dll_path / log_level >
//   编译期默认宏 CSKF_*_DEFAULT。日志为 JSON Lines，写到 stderr；退出码 0–4。
//   编译期默认值只是 D02 占位符；正式运行必须由命令行、环境变量或 JSON 显式提供目标与 DLL 路径，
//   只靠占位符默认值运行会在参数校验阶段退出 1（--selftest 例外，它不接触任何进程）。
//
// 安全边界：仅用于已授权隔离靶场、自有测试虚拟机或自建测试进程；不向系统关键进程、PPL/受保护进程、
// 他人进程注入；<DLL_PATH> 指向自备且无害的测试 DLL（本卡不提供载荷 DLL）；不包含绕过 EDR/杀软的代码。

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // QueryFullProcessImageNameW 等 Vista+ API；SDK 以 _WIN32_WINNT 声明
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <wow64apiset.h>

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <set>
#include <string>
#include <vector>

// ---------------- 编译期默认值（仅隔离靶场占位符，运行时由命令行/环境变量/JSON 覆盖） ----------------
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234u  // D02 <TARGET_PID> 默认值，仅示意；避开 PID 4 等系统进程
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "C:\\lab\\app\\proxy.dll"  // D02 <DLL_PATH> 默认值，路径为虚构示例
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // D02 <LOG_LEVEL> 默认值
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 <CONFIG_FILE> 默认入口
#endif

#if defined(_M_X64) || defined(__x86_64__)
constexpr bool kBuiltAsX64 = true;
#else
constexpr bool kBuiltAsX64 = false;
#endif

namespace {

constexpr const char* kComponent = "rtinject";            // D02 日志 component：小写短名，本卡固定
constexpr size_t kMaxConfigBytes = 1024u * 1024u;         // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;                     // D02 path 类型长度上限（宽字符数）
constexpr size_t kMaxMsgBytes = 256;                      // D02 msg 单行长度上限
constexpr int kMaxJsonDepth = 16;                         // 手写 JSON 解析深度上限，防深嵌套输入
constexpr uint32_t kDefaultWaitMs = 5000;                 // 等待远程线程的默认超时（毫秒）
constexpr uint32_t kMinWaitMs = 100;
constexpr uint32_t kMaxWaitMs = 600000;

// OpenProcess 请求的访问掩码。VirtualAllocEx/VirtualFreeEx 需要 PROCESS_VM_OPERATION(0x8)，
// WriteProcessMemory 需要 PROCESS_VM_WRITE(0x20) 与 PROCESS_VM_OPERATION，CreateRemoteThread 需要
// PROCESS_CREATE_THREAD(0x2) 并按其文档列出 PROCESS_QUERY_INFORMATION(0x400)；
// 合计 0x2 | 0x400 | 0x8 | 0x20 = 0x42A，不申请 PROCESS_ALL_ACCESS。
constexpr DWORD kAccessBase = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
                              PROCESS_VM_WRITE;
// 回退掩码：PROCESS_QUERY_INFORMATION 换成权限更小的 PROCESS_QUERY_LIMITED_INFORMATION(0x1000)，
// 仍满足 IsWow64Process2 与 QueryFullProcessImageNameW 的文档要求；合计 0x102A。
constexpr DWORD kAccessLimitedQuery = PROCESS_CREATE_THREAD | PROCESS_QUERY_LIMITED_INFORMATION |
                                      PROCESS_VM_OPERATION | PROCESS_VM_WRITE;

enum LogLevelValue { kDebug = 0, kInfo = 1, kWarn = 2, kError = 3 };
int g_log_level = kInfo;  // 配置解析完成前按 INFO 过滤；解析完成后按 <LOG_LEVEL> 更新

// ---------------- 时间与十六进制小工具 ----------------
std::string utc_now_ms() {
    FILETIME ft;
    GetSystemTimePreciseAsFileTime(&ft);  // Win8+，UTC 100ns 精度
    SYSTEMTIME st;
    FileTimeToSystemTime(&ft, &st);       // FileTimeToSystemTime 输出 UTC
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth),
                  static_cast<unsigned>(st.wDay), static_cast<unsigned>(st.wHour),
                  static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                  static_cast<unsigned>(st.wMilliseconds));
    return std::string(buf);
}

std::string hex_dw(unsigned long v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%lX", v);
    return std::string(buf);
}

std::string hex_ptr(const void* p) {
    char buf[32];
    // 地址按 64 位无符号整数打印，避免 32 位截断
    std::snprintf(buf, sizeof(buf), "0x%llX", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(p)));
    return std::string(buf);
}

int elapsed_ms(ULONGLONG start) {
    ULONGLONG d = GetTickCount64() - start;
    return d > 0x7FFFFFFFull ? 0x7FFFFFFF : static_cast<int>(d);
}

// Win32 错误码到短名的映射；仅用于日志可读性，未知错误码输出 win32=<n>
const char* win32_name(DWORD e) {
    switch (e) {
        case ERROR_SUCCESS: return "ERROR_SUCCESS";
        case ERROR_FILE_NOT_FOUND: return "ERROR_FILE_NOT_FOUND";
        case ERROR_PATH_NOT_FOUND: return "ERROR_PATH_NOT_FOUND";
        case ERROR_ACCESS_DENIED: return "ERROR_ACCESS_DENIED";
        case ERROR_INVALID_HANDLE: return "ERROR_INVALID_HANDLE";
        case ERROR_NOT_ENOUGH_MEMORY: return "ERROR_NOT_ENOUGH_MEMORY";
        case ERROR_OUTOFMEMORY: return "ERROR_OUTOFMEMORY";
        case ERROR_INVALID_PARAMETER: return "ERROR_INVALID_PARAMETER";
        case ERROR_PARTIAL_COPY: return "ERROR_PARTIAL_COPY";
        case ERROR_NOACCESS: return "ERROR_NOACCESS";
        case ERROR_PROCESS_ABORTED: return "ERROR_PROCESS_ABORTED";
        case ERROR_INVALID_ADDRESS: return "ERROR_INVALID_ADDRESS";
        case ERROR_HANDLE_EOF: return "ERROR_HANDLE_EOF";
        case ERROR_MOD_NOT_FOUND: return "ERROR_MOD_NOT_FOUND";
        default: return "";
    }
}

std::string win32_desc(DWORD e) {
    const char* n = win32_name(e);
    if (n[0] != '\0') return std::string(n) + " (" + std::to_string(e) + ")";
    return "win32=" + std::to_string(e);
}

// ---------------- UTF-8 与 JSON 转义 ----------------
bool is_valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        int cont = 0;
        uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { cont = 1; cp = c & 0x1Fu; if (cp < 2) return false; }
        else if ((c & 0xF0) == 0xE0) { cont = 2; cp = c & 0x0Fu; }
        else if ((c & 0xF8) == 0xF0) { cont = 3; cp = c & 0x07u; if (cp > 4) return false; }
        else return false;
        if (i + static_cast<size_t>(cont) >= s.size()) return false;
        for (int k = 1; k <= cont; ++k) {
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if (cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) return false;
        if (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu)) return false;
        i += static_cast<size_t>(cont) + 1;
    }
    return true;
}

// 把任意字节串转成合法 JSON 字符串内容；合法 UTF-8 原样保留，非法 UTF-8 字节转 \u00XX
std::string json_escape(const std::string& s) {
    const bool utf8_ok = is_valid_utf8(s);
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20 || (!utf8_ok && c >= 0x80)) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04X", static_cast<unsigned>(c));
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
                break;
        }
    }
    return out;
}

// 日志文本单行化并按字节上限截断；截断点回退到 UTF-8 字符边界，避免产生半个字符
std::string one_line_truncate(const std::string& s, size_t max_bytes) {
    std::string t;
    t.reserve(std::min(s.size(), max_bytes));
    for (char ch : s) {
        t.push_back((ch == '\r' || ch == '\n') ? ' ' : ch);
        if (t.size() >= max_bytes + 1) break;  // 先只收有限字节，避免超长输入占内存
    }
    if (t.size() > max_bytes) {
        size_t cut = max_bytes >= 3 ? max_bytes - 3 : 0;
        while (cut > 0 && (static_cast<unsigned char>(t[cut]) & 0xC0) == 0x80) --cut;
        t.resize(cut);
        t += "...";
    }
    return t;
}

// ---------------- D02 JSON Lines 日志 ----------------
std::string build_log_line(const char* level, const std::string& event, int rc, const std::string& msg,
                           const std::string& err, int bytes, int duration_ms) {
    std::string line;
    line.reserve(320);
    line += "{\"ts\":\"";
    line += utc_now_ms();
    line += "\",\"level\":\"";
    line += level;
    line += "\",\"component\":\"";
    line += kComponent;
    line += "\",\"event\":\"";
    line += json_escape(event);
    line += "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":";
    line += std::to_string(rc);
    line += ",\"msg\":\"";
    line += json_escape(one_line_truncate(msg, kMaxMsgBytes));
    line += "\"";
    if (!err.empty()) {
        line += ",\"err\":\"";
        line += json_escape(one_line_truncate(err, 400));
        line += "\"";
    }
    if (bytes >= 0) {
        line += ",\"bytes\":";
        line += std::to_string(bytes);
    }
    if (duration_ms >= 0) {
        line += ",\"duration_ms\":";
        line += std::to_string(duration_ms);
    }
    line += "}";
    return line;
}

int level_value(const char* level) {
    if (std::strcmp(level, "DEBUG") == 0) return kDebug;
    if (std::strcmp(level, "INFO") == 0) return kInfo;
    if (std::strcmp(level, "WARN") == 0) return kWarn;
    return kError;
}

void emit_log(const char* level, const std::string& event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1, int duration_ms = -1) {
    if (level_value(level) < g_log_level) return;  // 低于当前日志级别的事件不写
    const std::string line = build_log_line(level, event, rc, msg, err, bytes, duration_ms);
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);  // 退出前每行都落盘，避免 stderr 重定向时丢尾行
}

std::string err_code(const char* code, const std::string& reason) {
    return std::string(code) + ": " + reason;
}

std::string err_win(const char* code, const std::string& reason, DWORD e) {
    return std::string(code) + ": " + reason + " (" + win32_desc(e) + ")";
}

// ---------------- 手写最小 JSON 解析器（扁平配置对象与日志自检） ----------------
struct JsonValue {
    enum class Type { String, Number, Bool, Null, Other };
    Type type = Type::Null;
    std::string text;  // String 为解码后的 UTF-8 内容；Number 为原始数字 token
};

class JsonReader {
public:
    explicit JsonReader(const std::string& s) : s_(s) {}

    // 解析顶层对象；known 内的字段收进 out，其余字段计数到 unknown（不输出字段值）
    bool parse_top(std::map<std::string, JsonValue>& out, const std::set<std::string>& known, size_t& unknown) {
        ws();
        if (pos_ >= s_.size() || s_[pos_] != '{') return fail("top-level value is not an object");
        if (!parse_object(&out, &known, &unknown)) return false;
        ws();
        if (pos_ != s_.size()) return fail("trailing characters after top-level object");
        return true;
    }

    const std::string& error() const { return err_; }

private:
    const std::string& s_;
    size_t pos_ = 0;
    int depth_ = 0;  // 当前容器嵌套层数，parse_object/parse_array 各自增减
    std::string err_;

    bool fail(const char* m) {
        if (err_.empty()) err_ = m;
        return false;
    }

    void ws() {
        while (pos_ < s_.size()) {
            const char c = s_[pos_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') ++pos_;
            else break;
        }
    }

    bool parse_hex4(unsigned& v) {
        if (pos_ + 4 > s_.size()) return fail("truncated \\u escape");
        v = 0;
        for (int i = 0; i < 4; ++i) {
            const char c = s_[pos_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned>(c - 'A' + 10);
            else return fail("invalid hex digit in \\u escape");
        }
        return true;
    }

    static void append_utf8(std::string& out, uint32_t cp) {
        if (cp < 0x80) {
            out.push_back(static_cast<char>(cp));
        } else if (cp < 0x800) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }

    bool parse_string(std::string& out) {
        if (pos_ >= s_.size() || s_[pos_] != '"') return fail("expected string");
        ++pos_;
        out.clear();
        while (pos_ < s_.size()) {
            const unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) return fail("unescaped control character in string");
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (pos_ >= s_.size()) return fail("unterminated escape");
            const char e = s_[pos_++];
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
                    unsigned hi = 0;
                    if (!parse_hex4(hi)) return false;
                    uint32_t cp = hi;
                    if (hi >= 0xD800u && hi <= 0xDBFFu) {
                        // 高代理项必须紧跟 \u 低代理项，否则按非法 JSON 拒绝
                        if (pos_ + 1 >= s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') {
                            return fail("lone high surrogate in \\u escape");
                        }
                        pos_ += 2;
                        unsigned lo = 0;
                        if (!parse_hex4(lo)) return false;
                        if (lo < 0xDC00u || lo > 0xDFFFu) return fail("invalid low surrogate in \\u escape");
                        cp = 0x10000u + ((hi - 0xD800u) << 10) + (lo - 0xDC00u);
                    } else if (hi >= 0xDC00u && hi <= 0xDFFFu) {
                        return fail("lone low surrogate in \\u escape");
                    }
                    append_utf8(out, cp);
                    break;
                }
                default: return fail("invalid escape sequence");
            }
        }
        return fail("unterminated string");
    }

    bool parse_number(std::string& out) {
        const size_t start = pos_;
        if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size()) return fail("truncated number");
        if (s_[pos_] == '0') {
            ++pos_;
        } else if (s_[pos_] >= '1' && s_[pos_] <= '9') {
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        } else {
            return fail("invalid number");
        }
        if (pos_ < s_.size() && s_[pos_] == '.') {
            ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return fail("invalid number fraction");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
            ++pos_;
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') return fail("invalid number exponent");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        out = s_.substr(start, pos_ - start);
        return true;
    }

    bool parse_literal(const char* lit) {
        const size_t n = std::strlen(lit);
        if (s_.compare(pos_, n, lit) != 0) return fail("invalid literal");
        pos_ += n;
        return true;
    }

    // 跳过任意 JSON 值（用于忽略未知字段）；容器深度由 parse_object/parse_array 自己计数
    bool skip_value() {
        ws();
        if (pos_ >= s_.size()) return fail("unexpected end of input");
        const char c = s_[pos_];
        if (c == '"') { std::string tmp; return parse_string(tmp); }
        if (c == '{') return parse_object(nullptr, nullptr, nullptr);
        if (c == '[') return parse_array();
        if (c == 't') return parse_literal("true");
        if (c == 'f') return parse_literal("false");
        if (c == 'n') return parse_literal("null");
        std::string tmp;
        return parse_number(tmp);
    }

    bool parse_array() {
        // 调用方已保证当前字符为 '['
        if (++depth_ > kMaxJsonDepth) return fail("JSON nesting too deep");
        ++pos_;
        ws();
        if (pos_ < s_.size() && s_[pos_] == ']') { ++pos_; --depth_; return true; }
        while (true) {
            if (!skip_value()) { --depth_; return false; }
            ws();
            if (pos_ >= s_.size()) { --depth_; return fail("unterminated array"); }
            if (s_[pos_] == ',') { ++pos_; ws(); continue; }
            if (s_[pos_] == ']') { ++pos_; --depth_; return true; }
            --depth_;
            return fail("expected ',' or ']' in array");
        }
    }

    // out/known/unknown 为空时只做语法检查（用于跳过未知字段的嵌套结构）
    bool parse_object(std::map<std::string, JsonValue>* out, const std::set<std::string>* known, size_t* unknown) {
        if (++depth_ > kMaxJsonDepth) return fail("JSON nesting too deep");
        ++pos_;  // 跳过 '{'
        ws();
        if (pos_ < s_.size() && s_[pos_] == '}') { ++pos_; --depth_; return true; }
        while (true) {
            ws();
            std::string key;
            if (!parse_string(key)) { --depth_; return false; }
            if (out && out->find(key) != out->end()) { --depth_; return fail("duplicate key in object"); }
            ws();
            if (pos_ >= s_.size() || s_[pos_] != ':') { --depth_; return fail("expected ':' after key"); }
            ++pos_;
            ws();
            if (pos_ >= s_.size()) { --depth_; return fail("unexpected end of input"); }
            const bool collect = out && known && known->find(key) != known->end();
            const char c = s_[pos_];
            JsonValue val;
            bool ok = false;
            if (c == '"') {
                ok = parse_string(val.text);
                val.type = JsonValue::Type::String;
            } else if (c == '{' || c == '[') {
                ok = skip_value();
                val.type = JsonValue::Type::Other;
            } else if (c == 't' || c == 'f') {
                ok = parse_literal(c == 't' ? "true" : "false");
                val.type = JsonValue::Type::Bool;
            } else if (c == 'n') {
                ok = parse_literal("null");
                val.type = JsonValue::Type::Null;
            } else {
                ok = parse_number(val.text);
                val.type = JsonValue::Type::Number;
            }
            if (!ok) { --depth_; return false; }
            if (collect) {
                (*out)[key] = val;
            } else if (out && unknown) {
                ++(*unknown);  // 未知字段只计数，不打印字段值与字段名
            }
            ws();
            if (pos_ >= s_.size()) { --depth_; return fail("unterminated object"); }
            if (s_[pos_] == ',') { ++pos_; continue; }
            if (s_[pos_] == '}') { ++pos_; --depth_; return true; }
            --depth_;
            return fail("expected ',' or '}' in object");
        }
    }
};

std::string parse_json_object(const std::string& input, const std::set<std::string>& known,
                              std::map<std::string, JsonValue>& out, size_t& unknown) {
    JsonReader r(input);
    if (!r.parse_top(out, known, unknown)) return r.error();
    return std::string();
}

// ---------------- 文件读取（仅配置文件） ----------------
enum class FileResult { Ok, NotFound, AccessDenied, InvalidPath, TooLarge, IoError };

std::string narrow_to_utf8(const wchar_t* w) {
    if (!w) return std::string();
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    if (!s.empty() && s.back() == '\0') s.pop_back();
    return s;
}

bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) return false;
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.resize(static_cast<size_t>(n));
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &out[0], n);
    return true;
}

// 以只读方式整文件读取，先检查大小上限再分配缓冲区；out 在 Ok 时恰为文件字节
FileResult read_file_limited(const std::string& path_utf8, size_t max_bytes, std::vector<uint8_t>& out,
                             uint64_t& size_out, DWORD& winerr) {
    out.clear();
    size_out = 0;
    winerr = 0;
    std::wstring wpath;
    if (!utf8_to_wide(path_utf8, wpath) || wpath.size() > kMaxPathChars) {
        winerr = ERROR_INVALID_PARAMETER;
        return FileResult::InvalidPath;
    }
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        winerr = GetLastError();
        if (winerr == ERROR_FILE_NOT_FOUND || winerr == ERROR_PATH_NOT_FOUND) return FileResult::NotFound;
        if (winerr == ERROR_ACCESS_DENIED) return FileResult::AccessDenied;
        return FileResult::IoError;
    }
    struct FileCloser { HANDLE h; ~FileCloser() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); } } closer{h};

    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        winerr = GetLastError();
        return FileResult::IoError;
    }
    size_out = static_cast<uint64_t>(sz.QuadPart);
    if (size_out > max_bytes) return FileResult::TooLarge;
    out.resize(static_cast<size_t>(size_out));
    size_t done = 0;
    while (done < out.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - done, 1u << 20));
        DWORD got = 0;
        if (!ReadFile(h, out.data() + done, want, &got, nullptr)) {
            winerr = GetLastError();
            out.clear();
            return FileResult::IoError;
        }
        if (got == 0) {
            // 文件在读取期间被截断：按读取失败处理，不做部分解析
            winerr = ERROR_HANDLE_EOF;
            out.clear();
            return FileResult::IoError;
        }
        done += got;
    }
    return FileResult::Ok;
}

// ---------------- 配置与命令行 ----------------
struct CliOptions {
    bool help = false;
    bool selftest = false;
    bool has_pid = false;
    bool has_dll = false;
    bool has_log_level = false;
    bool has_config = false;
    bool has_wait_ms = false;
    uint32_t pid = 0;
    uint32_t wait_ms = kDefaultWaitMs;
    std::string dll_path;
    std::string log_level;
    std::string config_path;
};

struct EnvValues {
    bool has_pid = false;
    uint32_t pid = 0;
    bool has_dll = false;
    std::string dll_path;
    bool has_log_level = false;
    std::string log_level;
    bool has_config = false;
    std::string config_path;
};

struct JsonConfig {
    bool has_pid = false;
    uint32_t pid = 0;
    bool has_dll = false;
    std::string dll_path;
    bool has_log_level = false;
    std::string log_level;
    size_t unknown_count = 0;
};

struct Options {
    uint32_t pid = 0;
    uint32_t wait_ms = kDefaultWaitMs;
    std::string dll_path;
    bool selftest = false;
};

void print_usage() {
    std::printf(
        "CreateRemoteThread加载DLL (R-C2X-14) - 仅限已授权隔离靶场/自有测试虚拟机\n"
        "用法:\n"
        "  CreateRemoteThread加载DLL [options]\n"
        "选项:\n"
        "  --pid <TARGET_PID>        目标进程 PID（覆盖 CSKF_TARGET_PID / target_pid）\n"
        "  --dll <DLL_PATH>          目标进程中要加载的 DLL 路径（覆盖 CSKF_DLL_PATH / dll_path）\n"
        "  --log-level <LEVEL>       DEBUG | INFO | WARN | ERROR（默认 INFO）\n"
        "  --config <file>           JSON 配置路径（默认 ./cskf.json，显式指定但不存在则退出 1）\n"
        "  --wait-ms <ms>            等待远程线程超时，100–600000（默认 5000）\n"
        "  --selftest                只校验配置、路径与日志格式，不打开/注入任何进程\n"
        "  --help                    显示本帮助并退出 0\n"
        "环境变量: CSKF_TARGET_PID, CSKF_DLL_PATH, CSKF_LOG_LEVEL, CSKF_CONFIG\n"
        "正式运行必须通过命令行、环境变量或 JSON 提供 TARGET_PID 与 DLL_PATH；只靠编译期占位符默认值退出 1。\n"
        "退出码: 0 成功 | 1 参数/未找到 | 2 超时/内部错误 | 3 校验失败 | 4 权限不足\n");
}

enum class NumResult { Ok, BadFormat, Overflow };

NumResult parse_u32_decimal(const std::string& s, uint32_t& out) {
    if (s.empty()) return NumResult::BadFormat;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return NumResult::BadFormat;
        v = v * 10u + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFull) return NumResult::Overflow;
    }
    out = static_cast<uint32_t>(v);
    return NumResult::Ok;
}

bool parse_cli(int argc, char** argv, CliOptions& cli, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") { cli.help = true; continue; }
        if (arg == "--selftest") { cli.selftest = true; continue; }
        if (arg.size() < 3 || arg.compare(0, 2, "--") != 0) {
            err = "unknown argument: " + arg;
            return false;
        }
        std::string name;
        std::string value;
        const size_t eq = arg.find('=');
        if (eq != std::string::npos) {
            name = arg.substr(0, eq);
            value = arg.substr(eq + 1);
        } else {
            name = arg;
        }
        // 先确认选项名，再决定是否需要读取下一个 argv，避免未知参数被误报为“缺值”
        const bool known_option = (name == "--pid" || name == "--dll" || name == "--log-level" ||
                                   name == "--config" || name == "--wait-ms");
        if (!known_option) {
            err = "unknown argument: " + name;
            return false;
        }
        if (eq == std::string::npos) {
            if (i + 1 >= argc) {
                err = "missing value for " + name;
                return false;
            }
            value = argv[++i];
        }
        if (name == "--pid") {
            uint32_t v = 0;
            if (parse_u32_decimal(value, v) != NumResult::Ok) {
                err = "--pid must be a decimal uint32";
                return false;
            }
            cli.has_pid = true;
            cli.pid = v;
        } else if (name == "--dll") {
            if (value.empty()) { err = "--dll must not be empty"; return false; }
            cli.has_dll = true;
            cli.dll_path = value;
        } else if (name == "--log-level") {
            cli.has_log_level = true;
            cli.log_level = value;
        } else if (name == "--config") {
            if (value.empty()) { err = "--config must not be empty"; return false; }
            cli.has_config = true;
            cli.config_path = value;
        } else if (name == "--wait-ms") {
            uint32_t v = 0;
            if (parse_u32_decimal(value, v) != NumResult::Ok || v < kMinWaitMs || v > kMaxWaitMs) {
                err = "--wait-ms must be 100..600000";
                return false;
            }
            cli.has_wait_ms = true;
            cli.wait_ms = v;
        } else {
            err = "unknown option: " + name;
            return false;
        }
    }
    return true;
}

bool log_level_valid(const std::string& s) {
    return s == "DEBUG" || s == "INFO" || s == "WARN" || s == "ERROR";
}

// 读 JSON 配置；返回值 0 表示成功（文件可不存在），否则为最终退出码
int load_json_config(const std::string& path, bool explicit_path, JsonConfig& cfg) {
    if (path.empty()) return 0;
    std::wstring wpath;
    if (!utf8_to_wide(path, wpath) || wpath.size() > kMaxPathChars) {
        emit_log("ERROR", "config.load", 1, "config path is invalid or longer than 260 characters",
                 err_code("E_ARG", "config path"), -1, -1);
        return 1;
    }
    std::vector<uint8_t> data;
    uint64_t size = 0;
    DWORD winerr = 0;
    const FileResult fr = read_file_limited(path, kMaxConfigBytes, data, size, winerr);
    if (fr == FileResult::NotFound) {
        if (explicit_path) {
            emit_log("ERROR", "config.load", 1, "explicit config file not found: " + path,
                     err_code("E_ARG", "config file not found"), -1, -1);
            return 1;
        }
        return 0;  // 默认路径不存在时跳过文件层
    }
    if (fr == FileResult::AccessDenied) {
        if (explicit_path) {
            emit_log("ERROR", "config.load", 1, "explicit config file is not readable",
                     err_win("E_ARG", "config file not readable", winerr), -1, -1);
            return 1;
        }
        emit_log("ERROR", "config.load", 4, "default config file is not readable",
                 err_win("E_PERM", "config file access denied", winerr), -1, -1);
        return 4;
    }
    if (fr == FileResult::TooLarge) {
        emit_log("ERROR", "config.load", 3, "config file exceeds 1 MiB",
                 err_code("E_JSON", "config file exceeds 1048576 bytes"), -1, -1);
        return 3;
    }
    if (fr != FileResult::Ok) {
        emit_log("ERROR", "config.load", 1, "config file could not be read",
                 err_win("E_ARG", "config read failed", winerr), -1, -1);
        return 1;
    }
    if (data.empty()) {
        emit_log("ERROR", "config.load", 3, "config file is empty",
                 err_code("E_JSON", "empty JSON document"), -1, -1);
        return 3;
    }
    if (data.size() >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF) {
        emit_log("ERROR", "config.load", 3, "config file has UTF-8 BOM",
                 err_code("E_JSON", "BOM not allowed"), -1, -1);
        return 3;
    }
    const std::string text(reinterpret_cast<const char*>(data.data()), data.size());
    if (!is_valid_utf8(text)) {
        emit_log("ERROR", "config.load", 3, "config file is not valid UTF-8",
                 err_code("E_JSON", "invalid UTF-8"), -1, -1);
        return 3;
    }

    const std::set<std::string> known = {"target_pid", "dll_path", "log_level"};
    std::map<std::string, JsonValue> fields;
    size_t unknown = 0;
    const std::string perr = parse_json_object(text, known, fields, unknown);
    if (!perr.empty()) {
        emit_log("ERROR", "config.load", 3, "config JSON rejected: " + perr,
                 err_code("E_JSON", perr), -1, -1);
        return 3;
    }
    cfg.unknown_count = unknown;

    const auto it_pid = fields.find("target_pid");
    if (it_pid != fields.end()) {
        if (it_pid->second.type != JsonValue::Type::Number) {
            emit_log("ERROR", "config.load", 3, "target_pid in config is not an integer",
                     err_code("E_VERIFY", "target_pid type mismatch"), -1, -1);
            return 3;
        }
        const std::string& tok = it_pid->second.text;
        if (tok.find_first_of(".eE-") != std::string::npos) {
            // 小数、指数或负数都不是合法的 uint32 PID：前两者按类型/取值校验失败，负数按越界
            const bool negative = !tok.empty() && tok[0] == '-';
            emit_log("ERROR", "config.load", negative ? 1 : 3,
                     negative ? "target_pid in config is out of range" : "target_pid in config is not a positive integer",
                     err_code(negative ? "E_ARG" : "E_VERIFY", "target_pid"), -1, -1);
            return negative ? 1 : 3;
        }
        uint32_t v = 0;
        const NumResult nr = parse_u32_decimal(tok, v);
        if (nr == NumResult::Overflow) {
            emit_log("ERROR", "config.load", 1, "target_pid in config is out of range",
                     err_code("E_ARG", "target_pid > 4294967295"), -1, -1);
            return 1;
        }
        if (nr != NumResult::Ok) {
            emit_log("ERROR", "config.load", 3, "target_pid in config is not an integer",
                     err_code("E_VERIFY", "target_pid type mismatch"), -1, -1);
            return 3;
        }
        cfg.has_pid = true;
        cfg.pid = v;
    }

    const auto it_dll = fields.find("dll_path");
    if (it_dll != fields.end()) {
        if (it_dll->second.type != JsonValue::Type::String) {
            emit_log("ERROR", "config.load", 3, "dll_path in config is not a string",
                     err_code("E_VERIFY", "dll_path type mismatch"), -1, -1);
            return 3;
        }
        cfg.has_dll = true;
        cfg.dll_path = it_dll->second.text;
    }

    const auto it_lv = fields.find("log_level");
    if (it_lv != fields.end()) {
        if (it_lv->second.type != JsonValue::Type::String) {
            emit_log("ERROR", "config.load", 3, "log_level in config is not a string",
                     err_code("E_VERIFY", "log_level type mismatch"), -1, -1);
            return 3;
        }
        cfg.has_log_level = true;
        cfg.log_level = it_lv->second.text;
    }
    return 0;
}

// ---------------- RAII 守卫：句柄与远程分配 ----------------
struct HandleGuard {
    HANDLE h = nullptr;
    HandleGuard() = default;
    ~HandleGuard() { if (h) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
    void reset(HANDLE x) {
        if (h) CloseHandle(h);
        h = x;
    }
};

struct RemoteAllocGuard {
    HANDLE proc = nullptr;
    void* base = nullptr;
    ~RemoteAllocGuard() {
        // 兜底释放：正常路径和已知失败路径都会显式释放并 disarm，仅在异常栈展开时走到这里
        if (proc && base) VirtualFreeEx(proc, base, 0, MEM_RELEASE);
    }
    void disarm() { base = nullptr; }
};

// 释放远程分配：VirtualFreeEx(MEM_RELEASE) 时 dwSize 必须为 0，lpAddress 必须是 VirtualAllocEx 返回的基址。
// 成功记 cleanup.freed；失败时若目标进程已退出则由系统回收并按成功清理处理，否则返回 false。
bool release_remote(RemoteAllocGuard& rm) {
    if (!rm.base) return true;
    const ULONGLONG t0 = GetTickCount64();
    if (VirtualFreeEx(rm.proc, rm.base, 0, MEM_RELEASE)) {
        rm.disarm();
        emit_log("INFO", "cleanup.freed", 0, "remote path buffer released with MEM_RELEASE", std::string(), -1,
                 elapsed_ms(t0));
        return true;
    }
    const DWORD e = GetLastError();
    DWORD proc_code = 0;
    const bool target_gone = GetExitCodeProcess(rm.proc, &proc_code) && proc_code != STILL_ACTIVE;
    rm.disarm();  // 已经尝试过释放，解除守卫避免析构重复调用
    if (target_gone) {
        emit_log("WARN", "cleanup.freed", 0,
                 "VirtualFreeEx failed; target process already exited, memory reclaimed by OS",
                 err_win("E_OK", "VirtualFreeEx failed", e), -1, elapsed_ms(t0));
        return true;
    }
    emit_log("ERROR", "cleanup.freed", 2, "VirtualFreeEx failed; remote path buffer may remain allocated in target",
             err_win("E_INTERNAL", "VirtualFreeEx failed", e), -1, elapsed_ms(t0));
    return false;
}

// 系统关键进程映像名黑名单（小写比较）：本卡只面向自建测试进程，命中即拒绝，不分配任何远程内存。
// 这是防误操作的保护栏，不是安全边界：进程名可被改名伪造，真正的隔离靠靶场与操作者确认。
bool is_system_critical_image(const std::wstring& path) {
    const size_t pos = path.find_last_of(L"\\/");
    std::wstring base = (pos == std::wstring::npos) ? path : path.substr(pos + 1);
    std::wstring lower;
    lower.reserve(base.size());
    for (wchar_t c : base) {
        lower.push_back((c >= L'A' && c <= L'Z') ? static_cast<wchar_t>(c - L'A' + L'a') : c);
    }
    static const wchar_t* const kDeny[] = {
        L"system", L"registry", L"memcompression", L"smss.exe", L"csrss.exe", L"wininit.exe",
        L"services.exe", L"lsass.exe", L"winlogon.exe", L"svchost.exe", L"lsaiso.exe", L"dwm.exe"};
    for (const wchar_t* name : kDeny) {
        if (lower == name) return true;
    }
    return false;
}

// ---------------- 离线自检：不打开进程、不注入 ----------------
int run_selftest(const Options& opt, const std::wstring& wdll) {
    emit_log("INFO", "selftest.begin", 0, "selftest: config/path/log checks only; no process opened, no injection");
    // 用同一套 build_log_line 生成一条样例，再用 JSON 解析器回读，验证字段与转义仍是合法扁平 JSON 对象
    const std::string sample = build_log_line("INFO", "selftest.sample", 0, "json log \"format\" sample",
                                              "E_OK: sample \"err\"", 12, 3);
    const std::set<std::string> log_fields = {"ts", "level", "component", "event", "session_id", "task_id", "rc",
                                              "msg", "err", "bytes", "duration_ms"};
    std::map<std::string, JsonValue> fields;
    size_t unknown = 0;
    const std::string perr = parse_json_object(sample, log_fields, fields, unknown);
    const bool ok = perr.empty() && unknown == 0 && fields.count("ts") && fields.count("level") &&
                    fields.count("component") && fields.count("event") && fields.count("session_id") &&
                    fields.count("task_id") && fields.count("rc") && fields.count("msg") &&
                    fields.count("err") && fields.count("bytes") && fields.count("duration_ms");
    if (!ok) {
        emit_log("ERROR", "selftest.log", 3, "log JSON line self-check failed",
                 err_code("E_VERIFY", perr.empty() ? "missing log fields" : perr), -1, -1);
        return 3;
    }
    emit_log("INFO", "selftest.log", 0, "log JSON line self-check ok",
             std::string(), static_cast<int>(sample.size()), -1);

    // 远程参数大小 = (宽字符数 + 1 个结尾 NUL) × sizeof(wchar_t)=2；单独核对这个换算，避免写入越界或漏 NUL
    const size_t chars = wdll.size();
    const size_t param_bytes = (chars + 1) * sizeof(wchar_t);
    emit_log("INFO", "selftest.ok", 0,
             "selftest ok: pid=" + std::to_string(opt.pid) + " dll_utf16_chars=" + std::to_string(chars) +
                 " param_bytes=" + std::to_string(param_bytes) + " wait_ms=" + std::to_string(opt.wait_ms) +
                 " (no injection performed)");
    return 0;
}

using IsWow64Process2Fn = BOOL(WINAPI*)(HANDLE, USHORT*, USHORT*);

// ---------------- 注入主流程 ----------------
int run_inject(const Options& opt, const std::wstring& wdll) {
    // 守卫声明顺序决定析构顺序（逆序）：remote -> thread -> proc，
    // 即正常路径的清理顺序是“VirtualFreeEx 释放远程缓冲 -> CloseHandle 线程句柄 -> CloseHandle 进程句柄”。
    HandleGuard proc;
    HandleGuard thread;
    RemoteAllocGuard remote;

    // 1. OpenProcess：按调用链申请 0x42A（CREATE_THREAD | QUERY_INFORMATION | VM_OPERATION | VM_WRITE）。
    //    bInheritHandle=FALSE：句柄不传给子进程。若 QUERY_INFORMATION 被拒，用文档允许的
    //    PROCESS_QUERY_LIMITED_INFORMATION 替换后再试一次（0x102A）；该权限更小，只够 IsWow64Process2
    //    与 QueryFullProcessImageNameW 使用，文档中 CreateRemoteThread 列出的是 QUERY_INFORMATION。
    {
        const ULONGLONG t0 = GetTickCount64();
        proc.reset(OpenProcess(kAccessBase, FALSE, opt.pid));
        if (!proc.h) {
            DWORD e = GetLastError();
            if (e == ERROR_ACCESS_DENIED) {
                emit_log("WARN", "openprocess.retry", 4,
                         "OpenProcess with QUERY_INFORMATION denied; retrying with QUERY_LIMITED_INFORMATION: pid=" +
                             std::to_string(opt.pid) + " access=" + hex_dw(kAccessLimitedQuery),
                         err_win("E_PERM", "OpenProcess attempt 1", e), -1, elapsed_ms(t0));
                proc.reset(OpenProcess(kAccessLimitedQuery, FALSE, opt.pid));
                if (!proc.h) {
                    e = GetLastError();
                    int rc = 2;
                    const char* code = "E_INTERNAL";
                    if (e == ERROR_ACCESS_DENIED) { rc = 4; code = "E_PERM"; }
                    else if (e == ERROR_INVALID_PARAMETER) { rc = 1; code = "E_ARG"; }
                    emit_log("ERROR", "openprocess.fail", rc,
                             "OpenProcess failed with both default and limited-query masks: pid=" +
                                 std::to_string(opt.pid),
                             err_win(code, "OpenProcess attempt 2", e), -1, elapsed_ms(t0));
                    return rc;
                }
                emit_log("INFO", "openprocess.ok", 0,
                         "process opened with limited query right: pid=" + std::to_string(opt.pid) +
                             " access=" + hex_dw(kAccessLimitedQuery),
                         std::string(), -1, elapsed_ms(t0));
            } else {
                int rc = 2;
                const char* code = "E_INTERNAL";
                if (e == ERROR_INVALID_PARAMETER) { rc = 1; code = "E_ARG"; }
                emit_log("ERROR", "openprocess.fail", rc, "OpenProcess failed: pid=" + std::to_string(opt.pid),
                         err_win(code, "OpenProcess", e), -1, elapsed_ms(t0));
                return rc;
            }
        } else {
            emit_log("INFO", "openprocess.ok", 0,
                     "process opened: pid=" + std::to_string(opt.pid) + " access=" + hex_dw(kAccessBase),
                     std::string(), -1, elapsed_ms(t0));
        }
    }

    // 1.1 目标映像检查：只允许自建测试进程；命中系统关键进程黑名单时在分配内存前退出 1（E_ARG）。
    {
        wchar_t img_buf[1024];
        DWORD img_len = static_cast<DWORD>(sizeof(img_buf) / sizeof(img_buf[0]));
        if (QueryFullProcessImageNameW(proc.h, 0, img_buf, &img_len)) {
            const std::wstring image(img_buf, img_len);
            const std::string image_utf8 = narrow_to_utf8(image.c_str());
            emit_log("INFO", "target.info", 0, "target image: " + image_utf8);
            if (is_system_critical_image(image)) {
                emit_log("ERROR", "target.reject", 1,
                         "refusing to inject into a critical system process: " + image_utf8,
                         err_code("E_ARG", "critical system image; use a self-built lab target"), -1, -1);
                return 1;
            }
        } else {
            const DWORD e = GetLastError();
            emit_log("WARN", "target.info", 0, "QueryFullProcessImageNameW failed; system-image guard skipped",
                     err_win("E_OK", "QueryFullProcessImageNameW", e), -1, -1);
        }
    }

    // 2. GetModuleHandleW(L"kernel32.dll")：取本进程已加载的 kernel32 模块基址。
    //    kernel32 是系统 KnownDLL，在同一台机器、同一架构的所有 x64 进程里映射到同一基址，
    //    因此这里解析出的地址对同架构目标进程有效；GetModuleHandleW 不增加引用计数，不要对它调用 FreeLibrary。
    HMODULE k32 = nullptr;
    {
        const ULONGLONG t0 = GetTickCount64();
        k32 = GetModuleHandleW(L"kernel32.dll");
        if (!k32) {
            const DWORD e = GetLastError();
            emit_log("ERROR", "api.fail", 2, "GetModuleHandleW(kernel32.dll) failed",
                     err_win("E_INTERNAL", "GetModuleHandleW", e), -1, elapsed_ms(t0));
            return 2;
        }
        emit_log("INFO", "api.kernel32", 0, "kernel32 module handle: " + hex_ptr(k32), std::string(), -1,
                 elapsed_ms(t0));
    }

    // 3. GetProcAddress(kernel32, "LoadLibraryW")：LoadLibraryW 的签名是 HMODULE WINAPI LoadLibraryW(LPCWSTR)，
    //    与 LPTHREAD_START_ROUTINE 的 DWORD WINAPI ThreadProc(LPVOID) 都使用 x64 调用约定、第一个参数在 RCX，
    //    所以该函数地址可以直接作为远程线程入口；它的返回值 HMODULE 会被系统截断成 DWORD 线程退出码。
    FARPROC load_library_w = nullptr;
    {
        const ULONGLONG t0 = GetTickCount64();
        load_library_w = GetProcAddress(k32, "LoadLibraryW");
        if (!load_library_w) {
            const DWORD e = GetLastError();
            emit_log("ERROR", "api.fail", 2, "GetProcAddress(LoadLibraryW) failed",
                     err_win("E_INTERNAL", "GetProcAddress", e), -1, elapsed_ms(t0));
            return 2;
        }
        emit_log("INFO", "api.resolved", 0,
                 "LoadLibraryW resolved: kernel32=" + hex_ptr(k32) +
                     " address=" + hex_ptr(reinterpret_cast<const void*>(load_library_w)),
                 std::string(), -1, elapsed_ms(t0));
    }

    // 4. 位数一致性：用 IsWow64Process2 取注入端与目标的 ProcessMachine / NativeMachine。
    //    ProcessMachine == IMAGE_FILE_MACHINE_UNKNOWN 表示不是 WOW64 进程，有效机器类型取 NativeMachine；
    //    否则有效机器类型就是客户机架构（如 I386）。两边都必须是 AMD64(0x8664)。
    //    Win10 1709+ 才导出 IsWow64Process2；取不到时回退 IsWow64Process（TRUE=运行在 WOW64 下的 32 位进程）。
    {
        // GetProcAddress 返回 FARPROC（无参函数指针），经 void(*)() 中转再转成目标函数类型
        IsWow64Process2Fn fn2 =
            reinterpret_cast<IsWow64Process2Fn>(reinterpret_cast<void (*)()>(GetProcAddress(k32, "IsWow64Process2")));
        if (fn2) {
            USHORT cur_proc = 0, cur_native = 0, tgt_proc = 0, tgt_native = 0;
            if (!fn2(GetCurrentProcess(), &cur_proc, &cur_native)) {
                const DWORD e = GetLastError();
                const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
                emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed on current process",
                         err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process2(current)", e), -1, -1);
                return rc;
            }
            if (!fn2(proc.h, &tgt_proc, &tgt_native)) {
                const DWORD e = GetLastError();
                const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
                emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed on target process",
                         err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process2(target)", e), -1, -1);
                return rc;
            }
            const USHORT cur_eff = (cur_proc != IMAGE_FILE_MACHINE_UNKNOWN) ? cur_proc : cur_native;
            const USHORT tgt_eff = (tgt_proc != IMAGE_FILE_MACHINE_UNKNOWN) ? tgt_proc : tgt_native;
            if (cur_eff != IMAGE_FILE_MACHINE_AMD64) {
                emit_log("ERROR", "arch.fail", 3, "injector is not x64; build this card with an x64 toolchain",
                         err_code("E_VERIFY", "injector machine=" + hex_dw(cur_eff) + ", expected 0x8664"), -1, -1);
                return 3;
            }
            if (tgt_eff != IMAGE_FILE_MACHINE_AMD64) {
                emit_log("ERROR", "arch.fail", 3, "target is not x64; 32-bit/WOW64 targets are out of scope",
                         err_code("E_VERIFY", "target machine=" + hex_dw(tgt_eff) + " (WOW64 or other), expected 0x8664"),
                         -1, -1);
                return 3;
            }
            emit_log("INFO", "arch.ok", 0,
                     "architecture match via IsWow64Process2: injector=" + hex_dw(cur_eff) +
                         " target=" + hex_dw(tgt_eff),
                     std::string(), -1, -1);
        } else {
            // 回退路径：IsWow64Process 只能区分“是否 WOW64”，32 位原生系统上两边都会返回 FALSE，
            // 因此这里再用编译期常量确认本程序按 x64 编译。
            BOOL cur_wow = FALSE, tgt_wow = FALSE;
            if (!IsWow64Process(GetCurrentProcess(), &cur_wow)) {
                const DWORD e = GetLastError();
                const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
                emit_log("ERROR", "arch.fail", rc, "IsWow64Process failed on current process",
                         err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process(current)", e), -1, -1);
                return rc;
            }
            if (!IsWow64Process(proc.h, &tgt_wow)) {
                const DWORD e = GetLastError();
                const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
                emit_log("ERROR", "arch.fail", rc, "IsWow64Process failed on target process",
                         err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process(target)", e), -1, -1);
                return rc;
            }
            if (!kBuiltAsX64 || cur_wow) {
                emit_log("ERROR", "arch.fail", 3, "injector is not a native x64 process",
                         err_code("E_VERIFY", std::string("built_as_x64=") + (kBuiltAsX64 ? "1" : "0") +
                                                     " injector_wow64=" + (cur_wow ? "1" : "0")),
                         -1, -1);
                return 3;
            }
            if (tgt_wow) {
                emit_log("ERROR", "arch.fail", 3, "target is a WOW64 (32-bit) process; architecture mismatch",
                         err_code("E_VERIFY", "target_wow64=1, injector=x64"), -1, -1);
                return 3;
            }
            emit_log("INFO", "arch.ok", 0,
                     "architecture match via IsWow64Process fallback: injector=x64 (not WOW64), target not WOW64");
        }
    }

    // 5. VirtualAllocEx：在目标进程里分配一块 PAGE_READWRITE 私有内存，只用来存放 UTF-16 路径字符串，
    //    不需要可执行权限，所以不改 PAGE_EXECUTE_*，也不需要 FlushInstructionCache。
    //    写入字节数 = (wcslen(路径) + 1) × 2，+1 是结尾的 L'\0'；lpAddress=NULL 时系统按页取整。
    const size_t param_bytes = (wdll.size() + 1) * sizeof(wchar_t);
    {
        const ULONGLONG t0 = GetTickCount64();
        LPVOID p = VirtualAllocEx(proc.h, nullptr, param_bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        if (!p) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "alloc.fail", rc,
                     "VirtualAllocEx failed: protect=PAGE_READWRITE size=" + std::to_string(param_bytes),
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualAllocEx", e), -1, elapsed_ms(t0));
            return rc;
        }
        remote.proc = proc.h;
        remote.base = p;
        emit_log("INFO", "alloc.ok", 0,
                 "remote path buffer allocated: protect=PAGE_READWRITE (0x04) size=" + std::to_string(param_bytes) +
                     " base=" + hex_ptr(p),
                 std::string(), -1, elapsed_ms(t0));
    }

    // 6. WriteProcessMemory：把宽字符路径连同结尾 NUL 一次写入远程缓冲区；写入长度必须是 param_bytes，
    //    短写说明数据不完整（缺少 NUL 会让 LoadLibraryW 读越界），按校验失败退出 3。
    {
        const ULONGLONG t0 = GetTickCount64();
        SIZE_T written = 0;
        if (!WriteProcessMemory(proc.h, remote.base, wdll.c_str(), param_bytes, &written)) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "write.fail", rc,
                     "WriteProcessMemory failed: written=" + std::to_string(written) + "/" +
                         std::to_string(param_bytes),
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "WriteProcessMemory", e), -1, elapsed_ms(t0));
            release_remote(remote);
            return rc;
        }
        if (written != param_bytes) {
            emit_log("ERROR", "write.fail", 3,
                     "WriteProcessMemory wrote fewer bytes than requested: " + std::to_string(written) + "/" +
                         std::to_string(param_bytes),
                     err_code("E_VERIFY", "short write"), -1, elapsed_ms(t0));
            release_remote(remote);
            return 3;
        }
        emit_log("INFO", "write.ok", 0,
                 "UTF-16 DLL path written to target: chars=" + std::to_string(wdll.size()) +
                     " bytes=" + std::to_string(param_bytes) + " includes NUL",
                 std::string(), static_cast<int>(written), elapsed_ms(t0));
    }

    // 7. CreateRemoteThread：入口 = 远程进程里的 kernel32!LoadLibraryW，参数 = 远程缓冲区地址（指向 UTF-16 路径）。
    //    线程一启动就执行 LoadLibraryW(lpParameter)；CreateRemoteThread 返回句柄带 THREAD_ALL_ACCESS
    //    （含 SYNCHRONIZE、THREAD_QUERY_INFORMATION），因此可直接用于等待与读取退出码。
    {
        const ULONGLONG t0 = GetTickCount64();
        DWORD tid = 0;
        // FARPROC 经 void(*)() 中转再转成 LPTHREAD_START_ROUTINE，避免函数指针类型不兼容告警
        HANDLE h = CreateRemoteThread(
            proc.h, nullptr, 0,
            reinterpret_cast<LPTHREAD_START_ROUTINE>(reinterpret_cast<void (*)()>(load_library_w)), remote.base, 0,
            &tid);
        if (!h) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "thread.create_fail", rc,
                     "CreateRemoteThread failed: entry=LoadLibraryW@" +
                         hex_ptr(reinterpret_cast<const void*>(load_library_w)) + " param=" + hex_ptr(remote.base),
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "CreateRemoteThread", e), -1, elapsed_ms(t0));
            release_remote(remote);
            return rc;
        }
        thread.reset(h);
        emit_log("INFO", "thread.created", 0,
                 "remote thread created: tid=" + std::to_string(tid) + " start=LoadLibraryW@" +
                     hex_ptr(reinterpret_cast<const void*>(load_library_w)) + " param=" + hex_ptr(remote.base),
                 std::string(), -1, elapsed_ms(t0));
    }

    // 8. WaitForSingleObject：等待线程对象进入有信号状态（LoadLibraryW 返回、DllMain 结束、线程终止）。
    //    带超时等待而不是 INFINITE：目标若在加载器锁/DllMain 中卡住，调用方仍能拿到控制权并报告超时。
    const ULONGLONG tw = GetTickCount64();
    const DWORD wait = WaitForSingleObject(thread.h, opt.wait_ms);
    const DWORD wait_err = (wait == WAIT_FAILED) ? GetLastError() : 0;
    // wait_api_failed 覆盖 WAIT_FAILED 与其他意外返回值：即使随后探测到线程已结束，最终也按内部错误退出 2
    const bool wait_api_failed = (wait != WAIT_OBJECT_0 && wait != WAIT_TIMEOUT);
    bool ended = false;
    bool have_exit = false;
    DWORD exit_code = 0;

    if (wait == WAIT_OBJECT_0) {
        ended = true;
        emit_log("INFO", "thread.wait", 0, "remote thread signaled: LoadLibraryW returned or thread terminated",
                 std::string(), -1, elapsed_ms(tw));
    } else if (wait == WAIT_TIMEOUT) {
        emit_log("WARN", "thread.wait", 2,
                 "WaitForSingleObject timed out after " + std::to_string(opt.wait_ms) +
                     " ms; LoadLibraryW may still be running (loader lock, slow DllMain or blocked thread)",
                 err_code("E_TIMEOUT", "wait timeout"), -1, elapsed_ms(tw));
    } else if (wait == WAIT_FAILED) {
        emit_log("ERROR", "thread.wait", 2, "WaitForSingleObject failed",
                 err_win("E_INTERNAL", "WaitForSingleObject", wait_err), -1, elapsed_ms(tw));
    } else {
        emit_log("ERROR", "thread.wait", 2, "WaitForSingleObject returned unexpected value " + hex_dw(wait),
                 err_code("E_INTERNAL", "unexpected wait result"), -1, elapsed_ms(tw));
    }

    // 超时或等待失败后探测一次线程状态：GetExitCodeThread 返回非 STILL_ACTIVE 说明线程其实已经结束
    // （例如恰好在超时边界返回）。STILL_ACTIVE(259) 本身有歧义，保守按“仍可能运行”处理。
    if (!ended) {
        if (GetExitCodeThread(thread.h, &exit_code)) {
            have_exit = true;
            if (exit_code != STILL_ACTIVE) ended = true;
        } else {
            const DWORD e = GetLastError();
            emit_log("WARN", "thread.probe", 0, "GetExitCodeThread failed; assuming thread may still be running",
                     err_win("E_OK", "GetExitCodeThread", e), -1, -1);
        }
    }

    if (ended) {
        // 9. GetExitCodeThread：线程已结束时读取终止状态。这里的状态就是 LoadLibraryW 的返回值 HMODULE，
        //    但线程退出码只有 DWORD：64 位 HMODULE 被截断为低 32 位，0 表示 LoadLibraryW 返回 NULL（加载失败）。
        if (!have_exit) {
            if (!GetExitCodeThread(thread.h, &exit_code)) {
                const DWORD e = GetLastError();
                emit_log("ERROR", "thread.exited", 2, "GetExitCodeThread failed after thread was signaled",
                         err_win("E_INTERNAL", "GetExitCodeThread", e), -1, -1);
                release_remote(remote);
                return 2;
            }
            have_exit = true;
        }
        int result_rc = 0;
        if (exit_code == 0) {
            // 线程退出码 0 = LoadLibraryW 返回 NULL：路径不存在、位数不符、依赖缺失、DllMain 返回 FALSE 等
            emit_log("ERROR", "load.fail", 2,
                     "remote LoadLibraryW returned NULL (thread exit code 0): DLL not loaded; "
                     "check path, bitness, dependencies and file access on the target",
                     err_code("E_INTERNAL", "LoadLibraryW returned NULL"), -1, -1);
            result_rc = 2;
        } else {
            // 非 0 = HMODULE 低 32 位；无法从 DWORD 还原完整 64 位模块句柄，确认加载结果应结合目标模块列表/Sysmon 7
            emit_log("INFO", "load.ok", 0,
                     "remote LoadLibraryW returned non-zero HMODULE low32=" + hex_dw(exit_code) +
                         " (thread exit code; full 64-bit HMODULE not retrievable from DWORD exit code)",
                     std::string(), -1, -1);
            result_rc = 0;
        }
        // 10. 线程已结束，路径缓冲区不再被读取：VirtualFreeEx 释放远程页，随后守卫关闭线程与进程句柄
        const bool cleanup_ok = release_remote(remote);
        if (wait_api_failed) return 2;  // 等待 API 本身失败按内部错误报告，即使线程随后已结束
        return cleanup_ok ? result_rc : 2;
    }

    // 线程仍在运行：路径缓冲区可能正被 LoadLibraryW 读取，绝不能 VirtualFreeEx；
    // 解除守卫把释放留给“线程结束/目标退出”，关闭线程与进程句柄后按超时或内部错误退出。
    remote.disarm();
    const int rc = 2;
    const char* code = (wait == WAIT_TIMEOUT) ? "E_TIMEOUT" : "E_INTERNAL";
    emit_log("ERROR", "cleanup.skip", rc,
             "remote thread still active; VirtualFreeEx skipped to avoid unmapping the path buffer during LoadLibraryW; "
             "wait for the thread or restart the lab target",
             err_code(code, wait == WAIT_TIMEOUT ? "remote thread did not exit within wait timeout"
                                                  : "remote thread state unknown after wait failure"),
             -1, -1);
    return rc;
}

}  // namespace

int main(int argc, char** argv) {
    CliOptions cli;
    std::string cli_err;
    if (!parse_cli(argc, argv, cli, cli_err)) {
        emit_log("ERROR", "fatal", 1, "argument error", err_code("E_ARG", cli_err));
        return 1;
    }
    if (cli.help) {
        print_usage();
        return 0;
    }

    // 1) 环境变量：CSKF_CONFIG 先决定配置文件路径
    EnvValues env;
    if (const char* v = std::getenv("CSKF_CONFIG"); v && *v) {
        env.has_config = true;
        env.config_path = v;
    }

    // 2) 解析配置文件路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::string config_path;
    bool config_explicit = false;
    if (cli.has_config) { config_path = cli.config_path; config_explicit = true; }
    else if (env.has_config) { config_path = env.config_path; config_explicit = true; }
    else { config_path = CSKF_CONFIG_DEFAULT; }

    JsonConfig jcfg;
    if (int rc = load_json_config(config_path, config_explicit, jcfg); rc != 0) {
        return rc;  // load_json_config 已记录带短码与退出码的 ERROR 日志
    }

    // 3) 读取其余环境变量；数字解析失败按 D02 退出 3（E_VERIFY）
    if (const char* v = std::getenv("CSKF_TARGET_PID"); v && *v) {
        uint32_t parsed = 0;
        if (parse_u32_decimal(v, parsed) != NumResult::Ok) {
            emit_log("ERROR", "fatal", 3, "CSKF_TARGET_PID is not a decimal uint32",
                     err_code("E_VERIFY", "CSKF_TARGET_PID parse failed"));
            return 3;
        }
        env.has_pid = true;
        env.pid = parsed;
    }
    if (const char* v = std::getenv("CSKF_DLL_PATH"); v && *v) {
        env.has_dll = true;
        env.dll_path = v;
    }
    if (const char* v = std::getenv("CSKF_LOG_LEVEL"); v && *v) {
        env.has_log_level = true;
        env.log_level = v;
    }

    // 4) 合并：命令行 > 环境变量 > JSON 字段 > 编译期默认宏；同时记录是否来自显式来源
    Options opt;
    opt.selftest = cli.selftest;
    opt.wait_ms = cli.has_wait_ms ? cli.wait_ms : kDefaultWaitMs;
    bool pid_explicit = false;
    bool dll_explicit = false;
    if (cli.has_pid) { opt.pid = cli.pid; pid_explicit = true; }
    else if (env.has_pid) { opt.pid = env.pid; pid_explicit = true; }
    else if (jcfg.has_pid) { opt.pid = jcfg.pid; pid_explicit = true; }
    else opt.pid = CSKF_TARGET_PID_DEFAULT;

    if (cli.has_dll) { opt.dll_path = cli.dll_path; dll_explicit = true; }
    else if (env.has_dll) { opt.dll_path = env.dll_path; dll_explicit = true; }
    else if (jcfg.has_dll) { opt.dll_path = jcfg.dll_path; dll_explicit = true; }
    else opt.dll_path = CSKF_DLL_PATH_DEFAULT;

    std::string log_level;
    if (cli.has_log_level) log_level = cli.log_level;
    else if (env.has_log_level) log_level = env.log_level;
    else if (jcfg.has_log_level) log_level = jcfg.log_level;
    else log_level = CSKF_LOG_LEVEL_DEFAULT;

    // 5) 最终校验：参数类错误退出 1（E_ARG）
    //    正式运行必须显式给出目标 PID 与 DLL 路径：编译期默认值只是 D02 占位符，不能当作真实目标。
    if (!opt.selftest) {
        if (!pid_explicit) {
            emit_log("ERROR", "fatal", 1,
                     "missing required TARGET_PID: pass --pid, set CSKF_TARGET_PID or add target_pid to config "
                     "(compile-time default is a placeholder only)",
                     err_code("E_ARG", "missing TARGET_PID"), -1, -1);
            return 1;
        }
        if (!dll_explicit) {
            emit_log("ERROR", "fatal", 1,
                     "missing required DLL_PATH: pass --dll, set CSKF_DLL_PATH or add dll_path to config "
                     "(compile-time default is a placeholder only)",
                     err_code("E_ARG", "missing DLL_PATH"), -1, -1);
            return 1;
        }
    }
    if (opt.pid == 0 || opt.pid == 4 || opt.pid == GetCurrentProcessId()) {
        emit_log("ERROR", "fatal", 1,
                 "target pid rejected: pid=" + std::to_string(opt.pid) + " (0, 4 and current process are invalid)",
                 err_code("E_ARG", "invalid TARGET_PID"), -1, -1);
        return 1;
    }
    std::wstring wdll;
    if (!utf8_to_wide(opt.dll_path, wdll) || wdll.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "dll_path is empty, invalid UTF-8 or longer than 260 characters",
                 err_code("E_ARG", "invalid DLL_PATH"), -1, -1);
        return 1;
    }
    if (!log_level_valid(log_level)) {
        emit_log("ERROR", "fatal", 1, "log_level must be DEBUG, INFO, WARN or ERROR",
                 err_code("E_ARG", "invalid LOG_LEVEL"), -1, -1);
        return 1;
    }
    g_log_level = level_value(log_level.c_str());

    // 配置加载完成：记录生效配置（不含任何凭据；路径为操作者输入）
    emit_log("INFO", "config.loaded", 0,
             "config loaded: pid=" + std::to_string(opt.pid) + " dll=" + narrow_to_utf8(wdll.c_str()) +
                 " param_bytes=" + std::to_string((wdll.size() + 1) * sizeof(wchar_t)) + " wait_ms=" +
                 std::to_string(opt.wait_ms) + " log_level=" + log_level +
                 (opt.selftest ? " selftest=1" : " selftest=0"));
    if (jcfg.unknown_count > 0) {
        emit_log("WARN", "config.unknown", 0,
                 "config: " + std::to_string(jcfg.unknown_count) + " unknown field(s) ignored");
    }

    // 6) 离线自检或实际注入（自检不调用 OpenProcess 及后续任何进程操作 API）
    if (opt.selftest) return run_selftest(opt, wdll);
    try {
        return run_inject(opt, wdll);
    } catch (const std::exception& e) {
        emit_log("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(),
                 err_code("E_INTERNAL", "exception"));
        return 2;
    } catch (...) {
        emit_log("ERROR", "fatal", 2, "unexpected non-standard exception", err_code("E_INTERNAL", "exception"));
        return 2;
    }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>`（或 `ps -p <TARGET_PID>`）确认目标是自建测试进程，确认 `<DLL_PATH>` 是自备无害 DLL 且位数与目标一致；可以先用 `--selftest` 对最终配置做离线校验；不得对系统关键进程、PPL/受保护进程、第三方进程、生产主机或他人设备运行，不得把真实恶意 DLL 或 C2 组件放进 `<DLL_PATH>`。
检测/噪声：一次成功运行会产生 `OpenProcess`（Sysmon 10，掩码 `0x42A`，回退时多一次 `0x102A`）、跨进程内存分配与写入、`CreateRemoteThread`（Sysmon 8，起始地址位于 `kernel32.dll` 的 `LoadLibraryW`）；DLL 首次加载时目标进程出现 `ImageLoad`（Sysmon 7，`ImageLoaded` 为 `<DLL_PATH>`），若 DLL 已在目标中加载则不会产生新的加载事件；程序自身只读取可选配置文件并向 `stderr` 写日志，不落盘到目标。具体观测见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS CreateRemoteThread加载DLL.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `CreateRemoteThread加载DLL.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only CreateRemoteThread加载DLL.cpp`）。

本机验证说明：本机有 MSVC `cl` 19.44.35228（x64，工具集 14.44.35207）与 Windows SDK 10.0.22621.0。直接执行 `vcvars64.bat` 会因其内部调用的 `reg.exe` 在本机安全策略下被拦截而无法完成环境初始化，因此改为显式设置 `INCLUDE`/`LIB` 后调用 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ... kernel32.lib`，编译与链接通过、无警告，生成 x64 可执行文件。另用 MinGW-w64 `g++` 16.1.0（MSYS2 UCRT64）执行 `-std=c++17 -Wall -Wextra -fsyntax-only` 通过、无警告。使用 MSVC 生成物运行 33 组离线用例（`--help`、`--selftest`、缺参、非法 PID/路径/超时/参数、环境变量与 JSON 类型错误、JSON 语法/BOM/重复键/未知字段、配置与日志优先级、日志级别过滤、非 ASCII 路径自检等），退出码与预期一致，全部 `stderr` 行经 Python `json.loads` 解析为含 D02 固定字段的对象。未运行任何进入 `run_inject` 的用例，未向任何进程注入，未启动测试靶进程，未采集 Sysmon/EDR 事件；证据状态保持「文档核对」。临时源码副本、可执行文件、对象文件与测试脚本均位于系统临时目录并已删除。

## 预期行为与失败分支

正常链路：解析命令行、JSON、环境变量与默认值并校验（`config.loaded`）→ `OpenProcess(0x42A, FALSE, pid)`（`openprocess.ok`）→ `QueryFullProcessImageNameW` 取目标映像名并确认不是系统关键进程（`target.info`）→ `GetModuleHandleW(L"kernel32.dll")`（`api.kernel32`）→ `GetProcAddress("LoadLibraryW")`（`api.resolved`）→ `IsWow64Process2` 确认注入端与目标的有效机器类型均为 `0x8664`（`arch.ok`）→ `VirtualAllocEx(NULL, (字符数+1)×2, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)`（`alloc.ok`）→ `WriteProcessMemory` 写入 UTF-16 路径与 NUL 并核对写入字节数（`write.ok`）→ `CreateRemoteThread(NULL, 0, LoadLibraryW, 远程地址, 0, &tid)`（`thread.created`）→ `WaitForSingleObject(hThread, wait_ms)` 返回 `WAIT_OBJECT_0`（`thread.wait`）→ `GetExitCodeThread` 取退出码（`load.ok` 或 `load.fail`）→ `VirtualFreeEx(远程基址, 0, MEM_RELEASE)`（`cleanup.freed`）→ 守卫 `CloseHandle(hThread)`、`CloseHandle(hProcess)`，进程退出 0。自备空 DLL 成功加载时，远程线程退出码是 `LoadLibraryW` 返回的模块基址低 32 位（非 0，具体数值随 ASLR 变化），目标模块列表新增该 DLL；若 DLL 路径不存在、位数不符或 `DllMain` 返回 `FALSE`，`LoadLibraryW` 返回 `NULL`，线程退出码为 `0`，程序记 `load.fail` 并退出 2。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess` 首次 `0x42A` 返回 `ERROR_ACCESS_DENIED`） | 记 `openprocess.retry` WARN，回退用 `0x102A` 再试一次；若仍被拒记 `openprocess.fail`，未分配远程内存、未改目标，关闭句柄退出；回退成功时记 `openprocess.ok` 并继续，后续写内存/建线程仍可能被拒 | 4（两次均拒） | `E_PERM` |
| PID 不存在或非法参数（`OpenProcess` 返回 `ERROR_INVALID_PARAMETER`，例如进程已退出） | 记 `openprocess.fail`，关闭句柄退出；不分配远程内存 | 1 | `E_ARG` |
| PID 非法：命令行 `--pid 0`、`4`、当前进程 PID 或非十进制 | 配置合并后校验阶段拒绝；不调用 `OpenProcess` | 1 | `E_ARG`（`fatal`） |
| PID 非法：`CSKF_TARGET_PID=abc` 或超过 uint32 | 环境变量数字解析失败（D02 第 3.2 节） | 3 | `E_VERIFY`（`fatal`） |
| 正式运行只靠编译期占位符默认值（未显式给出 PID 或 DLL 路径） | 校验阶段拒绝，不调用 `OpenProcess` | 1 | `E_ARG`（`fatal`） |
| 目标是系统关键进程（映像名命中黑名单） | `target.info` 记路径后以 `target.reject` 拒绝，尚未调用 `VirtualAllocEx`；即使有 `SeDebugPrivilege` 能打开也拒绝 | 1 | `E_ARG` |
| 目标是 PPL/受保护进程（不在黑名单内，如安全产品自保护进程） | 首次 `OpenProcess(0x42A)` 通常 `ERROR_ACCESS_DENIED`；回退 `OpenProcess(0x102A)` 可能因 `PROCESS_QUERY_LIMITED_INFORMATION` 可授予而成功，随后 `VirtualAllocEx` 返回 `ERROR_ACCESS_DENIED`，记 `alloc.fail` 退出 4；若两次打开都失败则在 `openprocess.fail` 退出 4。本卡不做绕过 | 4 | `E_PERM` |
| 目标是 System(4)/CSRSS 等受系统保护进程 | 校验阶段先拒绝 PID 4；其他系统进程在 `OpenProcess` 阶段返回 `ERROR_ACCESS_DENIED`，或在映像名检查阶段被黑名单拒绝 | 1 或 4 | `E_ARG`/`E_PERM` |
| 位数不匹配：注入端非 x64（32 位编译或 WOW64 运行） | `IsWow64Process2` 取到 `cur_eff != 0x8664`（回退路径用编译期常量与 `IsWow64Process`），记 `arch.fail`，不调用 `VirtualAllocEx` | 3 | `E_VERIFY` |
| 位数不匹配：目标为 WOW64/32 位或其他非 AMD64 架构 | `IsWow64Process2` 取到 `tgt_eff != 0x8664`（回退路径 `IsWow64Process` 返回 TRUE），记 `arch.fail`，不调用 `VirtualAllocEx` | 3 | `E_VERIFY` |
| 目标启用强制代码完整性/其他缓解 | 本卡只写数据页并调用已在目标中映射的 `LoadLibraryW`，不生成可执行私有页；DLL 若因策略不能加载，表现为 `LoadLibraryW` 返回 NULL（线程退出码 0）或目标侧拦截，本卡未在启用该策略的目标上实测 | 2 或按实际错误 | `E_INTERNAL`（`load.fail`） |
| DLL 路径为空、非法 UTF-8 或超过 260 字符 | 合并后校验阶段拒绝，未打开进程 | 1 | `E_ARG`（`fatal`） |
| DLL 文件不存在、位数与目标不符、依赖缺失、`DllMain` 返回 `FALSE` | 远程 `LoadLibraryW` 返回 `NULL`，线程正常结束、退出码 0；记 `load.fail`，释放远程路径缓冲区后退出 2；目标可能没有该模块（`DllMain` 返回 `FALSE` 时 DLL 已被卸载），目标侧 `GetLastError` 无法回传，需结合路径与目标观测排查 | 2 | `E_INTERNAL` |
| DLL 已在目标中加载 | `LoadLibraryW` 只增加引用计数并返回已有句柄，线程退出码非 0，程序按成功退出 0；不会产生新的 Sysmon 7 `ImageLoad`，确认是否已加载需看目标模块列表 | 0 | `E_OK`（`load.ok`） |
| `VirtualAllocEx` 失败：`ERROR_ACCESS_DENIED` | 记 `alloc.fail`，关闭进程句柄退出；未写入、未建线程 | 4 | `E_PERM` |
| `VirtualAllocEx` 失败：内存不足等其他错误 | 记 `alloc.fail`，错误码与短名写入 `err`，关闭句柄退出 | 2 | `E_INTERNAL` |
| `WriteProcessMemory` 失败：拒绝访问 | 记 `write.fail`，`VirtualFreeEx` 释放已分配页，关闭句柄退出；未建线程 | 4 | `E_PERM` |
| `WriteProcessMemory` 失败：其他错误（如目标在写入前退出、地址不可访问） | 记 `write.fail`，尝试释放远程页并关闭句柄，返回错误归类 | 2 | `E_INTERNAL` |
| `WriteProcessMemory` 返回成功但 `written < param_bytes`（短写） | 记 `write.fail`，释放远程页、关闭句柄，不建线程；缺少完整 NUL 结尾的路径不会送去加载 | 3 | `E_VERIFY` |
| `CreateRemoteThread` 失败：拒绝访问 | 记 `thread.create_fail`，`VirtualFreeEx` 释放远程页，关闭句柄退出 | 4 | `E_PERM` |
| `CreateRemoteThread` 失败：其他错误（线程/内存资源不足、目标刚退出等） | 记 `thread.create_fail`，释放远程页、关闭句柄；错误码写入 `err` | 2 | `E_INTERNAL` |
| `CreateRemoteThread` 返回成功但线程入口异常 | 本卡入口是系统 DLL 中真实存在的 `LoadLibraryW` 导出，正常不会因入口无效而异常；若目标在创建后立刻崩溃/退出，线程对象进入有信号状态，退出码可能为异常或进程终止码，随后 `VirtualFreeEx` 失败时按“目标已退出”处理 | 0 或 2 | `load.ok`（退出码非 0）/ `cleanup.freed` WARN |
| 等待超时且线程仍在运行（`WAIT_TIMEOUT`，`GetExitCodeThread` 返回 `STILL_ACTIVE=259` 或查询失败） | 记 `thread.wait` WARN 与 `cleanup.skip`；**不调用 `VirtualFreeEx`**（路径缓冲区可能正被 `LoadLibraryW` 读取），解除远程守卫，关闭线程与进程句柄；该 4 KiB 只读写的私有路径页留在目标中，直到线程结束或测试进程被结束/重启 | 2 | `E_TIMEOUT` |
| 等待超时后探测发现线程已结束（超时边界竞态） | 按已结束路径读取退出码、释放远程路径缓冲区；退出码非 0 且清理成功则退出 0（日志保留 `thread.wait` WARN），退出码 0 则记 `load.fail` 退出 2 | 0 或 2 | `E_OK`/`E_INTERNAL` |
| 线程退出码恰为 259（`STILL_ACTIVE`） | 若 `WaitForSingleObject` 返回 `WAIT_OBJECT_0`，259 按普通非 0 退出码（HMODULE 低 32 位为 `0x103`）处理；若发生在超时后的探测中，按 `STILL_ACTIVE` 歧义保守视为仍可能运行，跳过释放并退出 2 | 0（等待已 signaled）或 2（超时探测） | `E_OK` 或 `E_TIMEOUT` |
| 线程退出码低 32 位恰好为 0（64 位 HMODULE 低 32 位为 0 的罕见情形） | 程序无法区分 `LoadLibraryW` 返回 NULL 与低 32 位为 0 的有效句柄，会按失败记 `load.fail` 并退出 2；用目标模块列表或 Sysmon 7 复核是否已加载 | 2 | `E_INTERNAL` |
| 等待成功但 `GetExitCodeThread` 失败 | 记 `thread.exited` ERROR，释放远程路径缓冲区，关闭句柄退出 2 | 2 | `E_INTERNAL` |
| `WaitForSingleObject` 返回 `WAIT_FAILED` 或意外值 | 记 `thread.wait` ERROR 与 `GetLastError`；探测线程状态：已结束则释放远程页、清理后返回 2；仍运行则记 `cleanup.skip`、不释放并返回 2 | 2 | `E_INTERNAL` |
| 目标进程在等待期间退出 | 线程随进程终止，线程对象进入有信号状态；`GetExitCodeThread` 返回线程或进程退出值；随后 `VirtualFreeEx` 若失败，`GetExitCodeProcess` 判定进程已退出，记 WARN `cleanup.freed` 并按系统已回收处理；加载结果按退出码非 0/0 归 0 或 2 | 0 或 2 | `E_OK`/`E_INTERNAL` |
| `VirtualFreeEx` 失败且目标仍存活 | 记 `cleanup.freed` ERROR，按清理失败退出 2；路径页（`PAGE_READWRITE`，≤4 KiB）留在目标中，需要重启目标或结束时回收 | 2 | `E_INTERNAL` |
| 清理顺序 | 正常路径：`VirtualFreeEx(hProcess, base, 0, MEM_RELEASE)` → `CloseHandle(hThread)` → `CloseHandle(hProcess)`。源码中守卫声明顺序为 `proc → thread → remote`，析构逆序 `remote → thread → proc`，异常栈展开时同样先尝试释放远程页再关句柄；线程仍活跃时先 `remote.disarm()`，确保不释放路径缓冲区 | — | `cleanup.freed`/`cleanup.skip` |
| 配置文件错误 | 显式 `--config` 不存在或不可读退出 1（`E_ARG`）；JSON 语法错误、非 UTF-8、BOM、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`target_pid` 负数或超 uint32 退出 1；未知字段忽略并记一次 `config.unknown` WARN（只计数） | 1/3 | `E_ARG`/`E_JSON`/`E_VERIFY` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；例如 `--log-level ERROR` 时成功流程在 `stderr` 无输出但退出码仍为 0；错误日志总为 `ERROR` 级别可见 | — | — |
| `--selftest` | 只做参数/配置合并、DLL 路径 UTF-8 到 UTF-16 转换与参数字节数换算、日志 JSON 行自检；不调用 `OpenProcess`/`VirtualAllocEx`/`CreateRemoteThread`，不启动子进程或载荷；成功后退出 0 | 0 | `selftest.begin`/`selftest.log`/`selftest.ok` |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysinternals Sysmon 文档与库内检测资料整理；本卡只完成编译检查与离线用例，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命名以 `sysmon64 -s` 输出与部署配置为准，命中条件与阈值需在隔离靶场按库内检测映射核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：记录一个进程打开另一个进程，字段包括 `SourceImage`、`SourceProcessId`、`SourceProcessGUID`、`TargetImage`、`TargetProcessId`、`TargetProcessGUID`、`GrantedAccess`、`CallTrace`、`User` 等；官方说明该事件噪声大，应与过滤配合使用。本卡正常路径 `OpenProcess` 只请求一次，掩码 `0x42A` = `PROCESS_CREATE_THREAD`(0x2) | `PROCESS_VM_OPERATION`(0x8) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_QUERY_INFORMATION`(0x400)；首次被拒时回退再请求一次，掩码 `0x102A`（查询权限换成 `PROCESS_QUERY_LIMITED_INFORMATION` 0x1000）；若按上文改动加入 `PROCESS_VM_READ`(0x10) 则为 `0x43A`/`0x103A`。`SourceImage` 为本卡程序，`TargetImage` 为 `<TARGET_PID>` 的自建测试进程。判读要点：库内 `模块化Sysmon检测配置-olafhartong` 的 [include_possible_dll_injection.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access/include_possible_dll_injection.xml) 用 `CallTrace`（含 `ntdll.dll`、`kernelbase.dll`、`UNKNOWN`）配合 `GrantedAccess` 枚举值（`0x1F0FFF`、`0x1F1FFF`、`0x143A`、`0x1410`、`0x1010`、`0x1F2FFF`、`0x1F3FFF`、`0x1FFFFF`、`0x147A`、`0x1028`）匹配；本卡的最小掩码 `0x42A`/`0x102A` 不在该枚举里，按该白名单原样匹配会漏报，规则应改为按位判断同时包含 `PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION` 与 `PROCESS_CREATE_THREAD`，再关联同一 `SourceImage` 后续的线程创建与模块加载。误报来源：调试器、性能分析器、备份/安全代理等合法工具也会用相近组合打开进程。
- **Sysmon 事件 ID 8（CreateRemoteThread）**：记录一个进程在另一进程创建线程，字段包括 `SourceImage`、`TargetImage`、`SourceProcessId`、`TargetProcessId`、`NewThreadId`、`StartAddress`、`StartModule`、`StartFunction` 等；官方说明 `StartModule` 与 `StartFunction` 是推断值，起始地址位于已加载模块或已知导出之外时可能为空。本卡会产生该事件，且 `StartAddress` 预期落在 `kernel32.dll` 的地址范围内，通常可解析为 `StartModule` = `kernel32.dll`、`StartFunction` = `LoadLibraryW`（若 Sysmon 版本/配置未解析导出则为空，但 `StartAddress` 仍位于 kernel32 区域）；`SourceImage` 为本卡程序、`TargetImage` 为测试目标。这是经典 DLL 注入最强的单事件特征：跨进程创建线程，入口不是匿名内存，而是系统模块的加载 API。库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 也记录了「远程线程起始地址若是 `kernel32!LoadLibraryA` → 归入 DLL 注入」。合法 `CreateRemoteThread` 用途（调试器注入断点、查询堆等）也可能以 ntdll/kernel32 地址为入口，需结合源/目标关系与后续事件判断。
- **Sysmon 事件 ID 7（ImageLoad）**：记录 DLL 或可执行映像加载到进程，包含 `Image`（目标进程）、`ImageLoaded`（被加载模块路径）、`Hashes`、`Signed`、`SignatureStatus`、`User` 等；官方说明该事件默认禁用、数据量大需谨慎配置，签名信息因性能原因异步生成。DLL 首次加载成功时，预期出现 `Image` 为 `<TARGET_PID>` 对应目标进程、`ImageLoaded` 为 `<DLL_PATH>` 的事件，可据此确认模块确实进入目标并查看签名与哈希；若 DLL 依赖其他非系统 DLL，也会出现相应加载事件。`LoadLibraryW` 遇到文件不存在或格式/位数不符时不产生该事件；DLL 已在目标中加载时只增加引用计数，不产生新事件；`DllMain` 返回 `FALSE` 时模块先被映射再被卸载，事件 7 可能仍然出现，因此要和线程退出码 0、目标模块列表缺失一起判读。库内 `模块化Sysmon检测配置-olafhartong` 的 `7_image_load/` 提供按路径（用户目录、临时目录等）与父进程筛选的规则，可用于只保留可疑加载。
- **EDR 调用链**：具备用户态 API 钩子或内核回调/ETW-TI 消费能力的 EDR 可把同一源进程在短时间内的 `OpenProcess(0x42A/0x102A)` → `VirtualAllocEx(…, PAGE_READWRITE)` → `WriteProcessMemory(≤522 B)` → `CreateRemoteThread(StartAddress=LoadLibraryW)` 串成时间线，并在紧随其后的时间内观察到目标进程 `ImageLoad` 该 DLL。判读重点：源进程不是调试器/父进程关系不匹配、目标并非源进程的子进程、分配大小很小且只读写不可执行、写入内容是小段宽字符路径或字符串、线程入口位于 kernel32 的 `LoadLibrary*` 导出、源进程随后立即退出。库内[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)指出 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）默认需要专用消费者与内核许可，普通 Sysmon/ETW 会话收不到 `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`，因此上述内核级调用链只在具备该能力的 EDR 上完整可见；没有该类遥测时，只能依靠 Sysmon 10/8/7 的组合。
- **远程内存页特征**：本卡在目标中分配 `MEM_COMMIT | MEM_RESERVE`、`PAGE_READWRITE` 的私有页（`Type=MEM_PRIVATE`，页取整 4 KiB），内容是 UTF-16 的 DLL 路径（含盘符、反斜杠与 `.dll` 宽字符）；`VirtualQueryEx` 遍历目标地址空间可看到该区域不是 `MEM_IMAGE`/`MEM_MAPPED`、也不可执行，因此按私有 RWX 可执行页扫描的规则不会命中，按私有只读/读写页中出现的模块路径字符串扫描才可能命中。正常情况下从 `alloc.ok` 到 `cleanup.freed` 只有毫秒级窗口，轮询式扫描容易错过；若等待超时线程仍活跃，该路径页会留在目标中直到线程结束或目标重启，可见性提高。Sysmon 标准事件没有「内存分配」事件，该页只能通过目标侧内存枚举或 EDR 内核遥测观察。
- **目标模块加载与后续行为**：加载成功后，目标模块列表（`EnumProcessModules`、进程工具或调试器）出现 `<DLL_PATH>` 对应模块，映射类型为映像文件（`MEM_IMAGE`），模块基址的低 32 位与线程退出码一致（受截断影响，仅作参考）；`DllMain` 在远程线程上下文、加载器锁内执行，若 DLL 只返回 `TRUE` 则目标此后除多一个已加载模块外无可见行为变化。加载过程可能触发目标内的加载器事件与文件读取；绝对路径下 `LoadLibraryW` 只查找指定路径，相对路径则按目标进程的 DLL 搜索顺序查找，事件 7 的 `ImageLoaded` 可能是解析后的完整路径，与配置中的相对路径写法不同，判读时以解析结果为准。本卡不调用 `FreeLibrary`，DLL 会留在目标中直到目标进程退出。
- **本程序自产日志与进程创建**：工具进程启动时若有 Sysmon 1/4688，`CommandLine` 含 `--pid`、`--dll`、`--wait-ms` 等参数，`Image` 为自建工具路径；`stderr` 日志事件顺序与上表一致，可与主机遥测按 PID、地址与时间顺序对齐。工具本身不向目标写文件、不建立网络连接、不写注册表、不创建服务或计划任务；目标加载 DLL 时会读取该 DLL 文件（若靶场对文件读取有审计，可看到目标进程对 `<DLL_PATH>` 的访问）。
- **ATT&CK 回填**：`T1055.001`（Process Injection: Dynamic-link Library Injection，父技术 `T1055` Process Injection；[官方页](https://attack.mitre.org/techniques/T1055/001/) 明确以 `VirtualAllocEx` 分配、`WriteProcessMemory` 写入 DLL 路径、`CreateRemoteThread` 调用 `LoadLibrary` 作为经典方式，平台为 Windows，战术为 Stealth（TA0005，旧称 Defense Evasion）与 Privilege Escalation（TA0004），检测策略 DET0389/分析项 AN1095，缓解 M1040 端点行为防护）。库内 `include_possible_dll_injection.xml` 同样以 `T1055.001` 标注 DLL 注入规则，`T1055-进程注入子技术对照与关键命令注释.md` 记录了 `T1055.001` 的 Atomic Red Team 用例（`mavinject.exe`）。本卡只回填 `T1055.001`，不另挂 `T1055.002`（可执行映像注入）或反射加载相关子技术。

## 清理与回滚

- 等待、释放远程内存与关闭句柄：正常路径程序已在线程结束后执行 `VirtualFreeEx(..., MEM_RELEASE)` 并通过守卫关闭线程、进程句柄。超时或线程仍活跃路径程序**有意不释放**远程路径页并退出 2，此时页会留在目标中，需等线程自然结束或按下一条重启/结束自建测试进程。若工具被调试器或任务管理器强行终止，已打开的句柄由系统关闭，但远程页与已加载 DLL 仍在目标中，需要结束测试进程或恢复快照。
- 已加载 DLL 的卸载：本卡只调用 `LoadLibraryW`，没有在目标中调用 `FreeLibrary`；`LoadLibrary` 会增加模块引用计数，不能通过简单删除文件卸载。可靠做法是退出并重启自建的测试进程（或关闭测试虚拟机并恢复测试前快照）；不要尝试远程改写或强杀正在执行 `DllMain` 的线程。若测试 DLL 有自清理逻辑，也只能在自备 DLL 内实现，本卡不提供。
- 结束自建测试进程：只结束已确认的自建测试 PID，例如 `taskkill /PID <TARGET_PID> /F` 或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`，不要按映像名批量结束系统进程；结束后目标地址空间（含可能的残留路径页与已加载模块）由系统回收。最稳妥的做法是直接关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件、编译产物与日志：删除隔离靶场中的自备测试 DLL（例如 `C:\CSKF\lab\harmless.dll`）、自建测试靶进程可执行文件、本卡编译产生的 `CreateRemoteThread加载DLL.exe` 与 `.obj`、重定向保存的日志文件（如 `rtinject.jsonl`）、临时配置 `cskf.json` 及测试脚本；核对工作目录与仓库中只保留本卡 Markdown，没有二进制、DLL、日志与测试脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_DLL_PATH`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_DLL_PATH CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测与快照：若为采集事件临时调整过 Sysmon 配置（例如启用事件 7 或临时加过滤），用备份配置重新加载（`sysmon -c <备份配置>`）或恢复快照，删除采集到的 evtx 副本与临时日志；恢复快照后核对任务管理器/`Get-Process` 中没有本卡工具与自建测试进程、目标进程内不再有测试 DLL 模块、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-14 需求行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途、依赖顺序与 R-C2X-14 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)：DLL 注入行、`CreateRemoteThread(LoadLibraryA/LoadLibraryW)` 起始地址判读、ETW-TI 与 Sysmon 覆盖边界。
- [内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：Sysmon 7/8/10 的覆盖范围、误报与字段说明。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：Sysmon 字段、配置与采集说明；其中 `模块化Sysmon检测配置-olafhartong/原文/` 的 [8_create_remote_thread/include_all.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/include_all.xml)、[10_process_access/include_possible_dll_injection.xml](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access/include_possible_dll_injection.xml) 与 `7_image_load/` 下的规则用于核对事件字段、掩码枚举与 `T1055.001` 标注。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：`T1055.001` 的 Atomic Red Team 用例与注入检测规则方向衔接。

### 官方文档与标准（已核对官方文档，取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：OpenProcess | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | 签名与参数；访问权限按进程安全描述符检查，启用 `SeDebugPrivilege` 时可获得请求的访问；PID 0 返回 `ERROR_INVALID_PARAMETER`，System/CSRSS 返回 `ERROR_ACCESS_DENIED`；失败返回 `NULL` 需 `GetLastError`；用完 `CloseHandle`；`kernel32.lib` |
| Microsoft Learn：GetModuleHandleW | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandlew> | 取当前进程已加载模块句柄；名称大小写无关、可带路径；返回哨柄不增加引用计数，不能传给 `FreeLibrary`；失败返回 `NULL`；`kernel32.lib` |
| Microsoft Learn：GetProcAddress | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> | 按名称取导出地址，名称拼写与大小写须与导出表一致；失败返回 `NULL` 需 `GetLastError`；可对 `GetModuleHandle(kernel32)` 的结果调用；`kernel32.lib` |
| Microsoft Learn：LoadLibraryW | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> | 加载模块到调用进程地址空间；完整路径只搜索该路径，相对路径/模块名走标准搜索顺序，无扩展名追加 `.DLL`；模块已加载时增加每进程引用计数并返回已有句柄；`DllMain` 返回 `FALSE` 时卸载并返回 `NULL`；返回 `HMODULE` 或 `NULL` |
| Microsoft Learn：VirtualAllocEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> | `hProcess` 需 `PROCESS_VM_OPERATION`；`MEM_COMMIT`/`MEM_RESERVE` 含义与组合；`lpAddress=NULL` 时系统决定地址并按页取整；`PAGE_READWRITE` 等保护常量；返回基址或 `NULL`；分配内存初始化为零；`kernel32.lib`/`onecore.lib` |
| Microsoft Learn：WriteProcessMemory | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> | `hProcess` 需 `PROCESS_VM_WRITE` 与 `PROCESS_VM_OPERATION`；待写区域必须整体可访问；`lpNumberOfBytesWritten` 为可选输出；成功非 0、失败 0 并取 `GetLastError` |
| Microsoft Learn：CreateRemoteThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> | 签名与参数；`hProcess` 文档列出 `PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`、`PROCESS_VM_READ`；`lpStartAddress` 须存在于目标进程，`lpParameter` 原样传给线程函数；函数可能在起始地址无效时仍成功、线程运行时才异常终止；线程终止后线程对象进入有信号状态，句柄全部关闭后对象删除；新线程句柄为完全访问；`kernel32.lib` |
| Microsoft Learn：WaitForSingleObject | <https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> | `hHandle` 需 `SYNCHRONIZE`；`dwMilliseconds` 支持 0、`INFINITE` 或毫秒超时；返回 `WAIT_OBJECT_0`(0)、`WAIT_TIMEOUT`(0x102)、`WAIT_FAILED`（需 `GetLastError`）；可等待线程对象；等待期间关闭句柄行为未定义 |
| Microsoft Learn：GetExitCodeThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread> | `hThread` 需 `THREAD_QUERY_INFORMATION` 或 `THREAD_QUERY_LIMITED_INFORMATION`；未终止返回 `STILL_ACTIVE`(259)，终止后返回 `ExitThread`/`TerminateThread` 值、线程函数返回值或进程退出值；文档提醒 `STILL_ACTIVE` 有歧义，应先用等待函数确认线程已退出；返回 `DWORD` 终止状态 |
| Microsoft Learn：VirtualFreeEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfreeex> | `hProcess` 需 `PROCESS_VM_OPERATION`；`MEM_RELEASE` 时 `dwSize` 必须为 0、`lpAddress` 必须是 `VirtualAllocEx` 返回的基址，整块释放；失败返回 0 并取 `GetLastError` |
| Microsoft Learn：IsWow64Process2 | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | `hProcess` 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；`pProcessMachine` 非 WOW64 时为 `IMAGE_FILE_MACHINE_UNKNOWN`，否则为客户机架构，`pNativeMachine` 返回宿主架构；最低客户端 Windows 10 1709；`Kernel32.lib` |
| Microsoft Learn：IsWow64Process | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process> | `hProcess` 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；`TRUE` 表示在 WOW64 下运行；文档建议新代码用 `IsWow64Process2` 以消除多 WOW 环境歧义；失败返回 0 |
| Microsoft Learn：QueryFullProcessImageNameW | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew> | `hProcess` 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；`dwFlags=0` 返回 Win32 路径格式；`lpdwSize` 输入缓冲区字符数、成功时返回写入字符数（不含 NUL）；最低客户端 Windows Vista |
| Microsoft Learn：Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | 进程访问权限位：`PROCESS_CREATE_THREAD`(0x2)、`PROCESS_VM_OPERATION`(0x8)、`PROCESS_VM_READ`(0x10)、`PROCESS_VM_WRITE`(0x20)、`PROCESS_QUERY_INFORMATION`(0x400)、`PROCESS_QUERY_LIMITED_INFORMATION`(0x1000)、`SYNCHRONIZE`(0x100000)、`PROCESS_ALL_ACCESS`=`0x000F0000 | 0x00100000 | 0xFFFF`（0x1FFFFF）；受保护进程（Protected Processes）不允许 `PROCESS_ALL_ACCESS`、`PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE` 等权限，`PROCESS_QUERY_LIMITED_INFORMATION` 提供其中部分信息的子集 |
| Microsoft Learn：Sysmon events | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 7 Image Load（DLL/映像加载，用于 DLL 注入与侧加载分析，数据量大需谨慎配置）、事件 8 CreateRemoteThread（低量高信号，进程在另一进程创建线程）、事件 10 ProcessAccess（打开另一进程，噪声大通常配合过滤）；事件记录到 `Microsoft-Windows-Sysmon/Operational`，时间戳为 UTC，单一事件不构成结论需按链关联 |
| Microsoft Sysinternals：Sysmon | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 当前页面版本 v15.31（2026-12-15）；事件 7 默认禁用、签名异步生成并指示文件加载后是否被删除；事件 8 字段 `StartAddress`、`StartModule`、`StartFunction`，后两者为推断值、起始地址不在已加载模块或已知导出内时可能为空；事件 10 建议配过滤；完整 schema 用 `sysmon64 -s` 查看 |
| MITRE ATT&CK：T1055.001 | <https://attack.mitre.org/techniques/T1055/001/> | Process Injection: Dynamic-link Library Injection；父技术 T1055；Windows；调用 `VirtualAllocEx` 分配、`WriteProcessMemory` 写入 DLL 路径、`CreateRemoteThread` 调用 `LoadLibrary`；战术 Stealth（TA0005，旧称 Defense Evasion）与 Privilege Escalation（TA0004）；检测策略 DET0389/分析项 AN1095；缓解 M1040；页面版本 2.0，最后修改 2026-11-04 |

未在官方文档中取得稳定结论或未在本机实测的事项：Sysmon 7/8/10 的完整字段列表官方页面只给出部分说明，本卡字段名按官方下载页说明与库内配置核对，最终以部署环境的 `sysmon64 -s` 为准；`LoadLibraryW` 返回值的低 32 位恰好为 0 时的判定歧义、PPL/受保护进程与启用缓解策略目标上的具体返回码、目标在等待期间退出的退出码取值、`CreateRemoteThread` 对 `PROCESS_VM_READ` 的实际强制程度均未在本机实测，留待隔离靶场按「预期行为与失败分支」与库内检测映射回填。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可。文中引用的 Microsoft 产品名称、事件编号、API 名称、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 DLL，示例 PID、DLL 路径、地址、线程 ID 与日志时间戳均为虚构。

取得日期：2026-12-22。
