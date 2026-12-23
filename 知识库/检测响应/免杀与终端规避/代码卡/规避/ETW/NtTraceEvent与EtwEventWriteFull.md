# ETW EtwEventWriteFull 与 NtTraceEvent 变体（R-C2X-32）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在自身进程地址空间运行，无需跨进程权限；`ntdll.dll` 位于 System32，`.text` 页可临时改保护；目标导出是否存在及签名须按 Windows 10/11 具体构建核对 ｜ 动作：按 `--api` 选择 `LoadLibraryW("ntdll.dll")` → `GetProcAddress` 动态解析与存在性检查 → `VirtualQuery` 基线 → 保存原 3 字节并写备份 → `VirtualProtect(PAGE_EXECUTE_READWRITE)` → 写入 x64 `xor eax,eax; ret`（`33 C0 C3`）桩 → `FlushInstructionCache` → 恢复基线保护 → 回读校验；支持 `--restore` 与异常回滚 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-32 的完整可编译 C++17 单文件实现，源文件保存为 `NtTraceEvent与EtwEventWriteFull.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内动态解析 `ntdll!EtwEventWriteFull` 或 `ntdll!NtTraceEvent`，保存入口原 3 字节，把 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，写入 `33 C0 C3`（`xor eax,eax; ret`，RAX 归零返回 0），刷新指令缓存并恢复原页保护，随后由调用方在隔离靶场做补丁前后的 Provider 事件对照。用途是验证「用户态 ETW 写出口的不同层级被改为返回成功」时，哪些 Provider 事件消失、哪些仍产生，以及内核态 Thread Intelligence（ETW-TI）与 `EtwpEventWriteFull` 路径为何不受影响。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程内演示；不提供针对第三方安全产品的部署步骤，不跨进程改写，不修改磁盘 `ntdll.dll`，不注入既有进程，不写真实地址、凭据、密钥或恶意载荷，不提交二进制。补丁仅对当前进程有效，进程退出或重启后消失。本卡不提供停用 ETW 会话、禁用安全产品 Provider 或操作受保护进程的方法；需要验证内核路径覆盖边界时，按 [免杀与终端规避代码卡 README](../../README.md) 的 R-C2X-199 行与 [检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 的只读观测设计在自有环境执行，禁止改动生产采集配置。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **三个用户态 API 的调用层级与返回码语义差异**。库内 [机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4 节给出的公开逆向共识层次如下（函数名与转发关系未在目标版本反汇编核对，落地须以符号与调用栈为准）：

   ```text
   Provider 代码（EventRegister + EventWrite / EventWriteEx / EventWriteTransfer / TraceLoggingWrite）
     └─ advapi32!EventWrite* / api-ms-win-eventing-provider-l1-1-0 转发层
         └─ ntdll!EtwEventWrite / EtwEventWriteEx / EtwEventWriteFull / EtwEventWriteTransfer
             └─ ntdll!NtTraceEvent（x64 用户态系统调用边界：mov r10,rcx; mov eax,SSN; syscall; ret）
                 └─ ntoskrnl!NtTraceEvent → 内核 Etw 事件分发（EtwpEventWriteFull 一类内核写入路径）
   ```

   | API | 层级与常见签名（公开逆向共识） | 返回值类型与成功码 | 常见失败码 | 补丁位置与直接后果 |
   | --- | --- | --- | --- | --- |
   | `ntdll!EtwEventWrite` | 用户态写出口，4 参数：`(REGHANDLE, PCEVENT_DESCRIPTOR, ULONG UserDataCount, PEVENT_DATA_DESCRIPTOR)` | `ULONG`（Win32 错误码），`ERROR_SUCCESS = 0` | `ERROR_INVALID_PARAMETER (87)`、`ERROR_INVALID_HANDLE (6)`、`ERROR_ARITHMETIC_OVERFLOW (534)`、`ERROR_MORE_DATA (234)`、`ERROR_NOT_ENOUGH_MEMORY (8)`、`STATUS_LOG_FILE_FULL (0xC0000088)` | 仅挡住直接走该导出的调用；`EventWrite` 文档明确「无会话监听时也返回 `ERROR_SUCCESS`」，所以返回 0 的桩对 Provider 不可区分（见 [nf-evntprov-eventwrite.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)） |
   | `ntdll!EtwEventWriteFull` | 用户态完整参数写出口，公开逆向资料常记为 8 参数（含 `ActivityId`、`RelatedActivityId`、`Filter`、`Flags` 等） | `NTSTATUS`，`STATUS_SUCCESS = 0` | `STATUS_INVALID_PARAMETER (0xC000000D)`、`STATUS_INVALID_HANDLE (0xC0000008)` 等 NTSTATUS；部分构建可能透传 Win32 错误码 | 位于 `EtwEventWrite`/`EtwEventWriteEx` 下游（若该构建存在转发）；`33 C0 C3` 使 RAX=0，调用方 `NT_SUCCESS` 判定为真，事件不提交 |
   | `ntdll!NtTraceEvent` | 用户态到内核的系统调用边界，公开逆向资料常记为 4 参数 `(HANDLE TraceHandle, ULONG Flags, ULONG FieldSize, PVOID Fields)` | `NTSTATUS`，`STATUS_SUCCESS = 0` | `STATUS_INVALID_PARAMETER`、`STATUS_INVALID_HANDLE`、`STATUS_ACCESS_DENIED` 等 NTSTATUS | 位于所有经该导出提交的 ETW 路径下游；3 字节桩让 `syscall` 不执行，但**不挡**直接系统调用跳到 `syscall; ret` 的调用方 |

   三个 API 的成功码在数值上都是 0，x64 `33 C0 C3` 对三者语义等价；差异在**被切断的层级**与**调用方如何解释非零码**：`ULONG` 与 `NTSTATUS` 的错误集合不同，且 `EventWrite` 返回 0 并不代表事件被记录。程序不做探针调用，避免向真实会话写入测试事件；对照判读依赖外部只读采集（`logman query -ets` 与靶场自建会话）。

2. **`EtwEventWriteFull` 是否由 `EtwEventWrite` 转发、存在性与签名按目标版本核对**。Windows 10/11 不同构建上 `ntdll` 的 `EtwEventWriteFull` 导出存在性、参数个数、参数顺序与 `EtwEventWrite` 是否转发到它均属未归档的 ntdll 内部实现，本卡按「文档核对」处理，不写成已实测事实：`GetProcAddress` 返回非空只证明导出名存在，不证明签名与本卡注释一致；若该导出是转发字符串（forwarder，`GetProcAddress` 会跟随到别的模块），程序用「解析地址必须落在 System32 `ntdll.dll` 映像范围内」拒绝并退出 3。判断转发关系的可迁移做法是：在目标构建上用符号服务器或反汇编查看 `EtwEventWrite` 的尾部是否 `jmp`/`call EtwEventWriteFull`，并结合自建靶场会话的事件缺口归因；**若转发成立，补丁 `EtwEventWriteFull` 同时覆盖 `EtwEventWrite` 路径；若不成立，两者互不影响，须分别对照**。卡内所有签名只作阅读提示，不作为 ABI 保证。

3. **`NtTraceEvent` 系统调用边界与 ETW-TI 的关系**。x64 `ntdll!NtTraceEvent` 导出通常呈现 `4C 8B D1 B8 <SSN> ... 0F 05 C3` 形式（`mov r10,rcx; mov eax,SSN; syscall; ret`；SSN 随构建变化）。覆盖入口 3 字节只阻止从该导出入口进入的调用；直接系统调用壳若跳到 `ntdll!NtTraceEvent` 内部的 `syscall; ret` 指令，仍会进入内核，因此「补丁 `NtTraceEvent`」不等于「封死所有用户态 ETW 提交」。ETW-TI（`Microsoft-Windows-Threat-Intelligence`，GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）由内核产生事件，不经过 `ntdll!NtTraceEvent` 导出；订阅需要 ELAM + `PS_PROTECTED_ANTIMALWARE_LIGHT` 及以上 PPL 身份（见 [ETW架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 5 节与 [EtwTiViewer 拆解注释 04](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)），普通用户态 ETW 会话收不到 TI 事件，不能把「没看到 TI」误判为补丁成功。

4. **`EtwpEventWriteFull` 内核路径与内核态 TI 不受用户态补丁影响的原因**。用户态补丁改的是当前进程 `ntdll.dll` 的 `.text` 页字节，作用范围止于 Ring 3 的该进程映像；内核态 ETW 提供者（如 `Microsoft-Windows-Kernel-Process`）和 ETW-TI 在 `ntoskrnl.exe` 内直接调用内核写事件例程（公开逆向资料常称 `EtwpEventWriteFull`），不经过目标进程的 `ntdll` 导出，也不经过 `NtTraceEvent` 的用户态桩。因此这些事件仍按内核会话的启用位图正常产生（`EtwEventEnabled` 读到的内核启用位也仍为真，表现为「`IsEnabled()` 为真但用户态事件断档」）。要影响内核态路径只能改会话启用配置、订阅者进程或内核代码，那属于不同权限与合规边界，本卡不实现也不提供步骤。

5. **对照实验矩阵（预期机制结论，非实测）**。下表假设在自有隔离靶场的同一自建会话下，先记录干净基线，再只改一个 API 并观察差异；每个 Provider 是否真的走该出口，须在目标构建用调用栈核对。

   | 补丁目标 | 经 `EtwEventWrite` 的清单/TraceLogging Provider | 经 `EtwEventWriteFull` 的写出路径 | 经 `NtTraceEvent` 导出的用户态提交 | `EtwEventWriteString` / `EtwEventWriteTransfer` 等独立导出 | `EventEnabled` / `.NET IsEnabled()` | 内核 Provider（如 `Microsoft-Windows-Kernel-Process`）与 ETW-TI | Sysmon 驱动、AMSI、EventPipe |
   | --- | --- | --- | --- | --- | --- | --- | --- |
   | 无（基线） | 产生 | 产生 | 产生 | 产生 | 与会话启用位一致 | 产生（TI 需 PPL 订阅） | 产生 |
   | `ntdll!EtwEventWriteFull` | 若 `EtwEventWrite` 转发到它则消失；否则仍产生 | 消失 | 不经过它的调用方仍可提交 | 独立导出不受影响（除非内部也走 `EtwEventWriteFull`） | 仍为真 | 仍产生 | 仍产生 |
   | `ntdll!NtTraceEvent` | 经该导出提交则消失 | 经该导出提交则消失 | 消失 | 经该导出提交则消失 | 仍为真 | 仍产生 | 仍产生 |
   | 两者同时补丁 | 同上两条并集 | 消失 | 消失 | 仅剩不经两条路径的分支 | 仍为真 | 仍产生 | 仍产生 |

   矩阵的关键判读：补丁后出现「用户态 Provider 事件为零、`EventsLost` 不增、内核与旁路遥测仍在」，指向用户态出口被干扰；若内核 Provider 事件同时消失，先查会话是否停止或过滤条件变化（见 [机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 2.3 节四类正常丢失），不要归因于本补丁。

6. **`--selftest` 只读模式**。只做参数解析、四层配置合并、JSON 与路径校验、日志格式自检，并在 `stdout` 输出本次**计划**目标（API 名、桩长度 3、桩字节 `33 C0 C3`、返回码语义、配置级别）；不调用 `LoadLibraryW`/`GetProcAddress`/`VirtualQuery`/`VirtualProtect`，不写备份文件，不修改任何内存。用于在不触碰 `ntdll` 的前提下检查配置与选择的目标 API 是否正确。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象，拒绝重复键 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别的日志不写 |

本卡自有程序选项（不是 D02 占位符）：`--api <etweventwritefull|nttraceevent>`（必填，选择目标 API；大小写不敏感，其它值退出 1）、`--selftest`（只读配置与计划输出，不加载模块、不改内存）、`--restore`（把所选 API 入口恢复为原字节，优先读 `--backup`，缺失时仅当当前入口是已知补丁字节才从磁盘 System32 `ntdll.dll` 导出表重算）、`--backup <file>`（备份/恢复用十六进制文本路径，≤260 字符，默认 `./etw_api_backup.txt`；补丁模式以 `CREATE_NEW` 写入以避免覆盖已有备份）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；`log_level` 字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举、`--backup`/`--config` 路径为空、非法 UTF-8 或超过 260 字符退出 1（`E_ARG`）。未知字段忽略，只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容与备份字节。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `etwpatch`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`（写入/读取的字节数）。事件名：`config.load`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`module.reject`、`export.resolved`、`export.absent`、`query.ok`、`disk.orig`、`backup.written`、`backup.read`、`patch.protect`、`patch.applied`、`patch.already_patched`、`patch.rollback`、`restore.applied`、`restore.not_needed`、`restore.unknown_bytes`。消息只记模块内 RVA 与字节长度，不记绝对地址。

一条虚构的成功流程日志示例（RVA、时间与字节均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"etwpatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO api=etweventwritefull"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"etwpatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll loaded from System32"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"etwpatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteFull resolved rva=0x000A2B10"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"etwpatch","event":"query.ok","session_id":"","task_id":"","rc":0,"msg":"baseline: Type=MEM_IMAGE Protect=PAGE_EXECUTE_READ (0x20)"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"etwpatch","event":"backup.written","session_id":"","task_id":"","rc":0,"msg":"original bytes saved","bytes":3}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"etwpatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"xor eax,eax;ret stub written and verified; protection restored to 0x20","bytes":3}
```
条件：仅在已授权隔离靶场运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`msg` 含模块 RVA、基线与写入字节数，属于本机操作留痕，不含凭据、密钥与真实主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、回读与保护恢复均成功；`--restore` 成功或无需恢复；入口已是 `33 C0 C3` 时的幂等退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、`--api` 缺失或不在允许集合、`--log-level` 非枚举、`--config`/`--backup` 路径为空/非法 UTF-8/超过 260 字符、显式 `--config` 不存在或不可读；所选导出在当前 `ntdll` 中不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `LoadLibraryW`/`VirtualQuery`/`VirtualProtect`/`FlushInstructionCache` 非权限错误；备份文件写入/读取的非拒绝访问 I/O 错误；磁盘 `ntdll.dll` 读取失败；回滚失败；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON `log_level` 字段类型不符、加载的 `ntdll.dll` 不在 System32、PE/导出表解析失败或导出为 forwarder、解析地址不在 `ntdll` 映像内、`VirtualQuery` 基线非法、备份文件格式或 `api`/`rva` 不匹配、写入回读不符、`--restore` 遇到未知入口字节且无备份（`E_VERIFY`） |
| 4 | `E_PERM` | 备份文件写入或 `VirtualProtect` 返回 `ERROR_ACCESS_DENIED`（CFG/CIG/ACG 或第三方产品保护 `ntdll` 页时的预期失败面，未实测） |

## 代码单元：完整可编译源码

以下单文件 C++17 源码实现目标 API 动态解析与存在性检查、D02 四层配置合并、`--selftest` 只读模式、原字节保存与备份、按 64 位 `xor eax,eax; ret` 桩写入、`VirtualProtect`/`FlushInstructionCache`、`--restore` 恢复与异常回滚。

```cpp
// R-C2X-32：ETW EtwEventWriteFull 与 NtTraceEvent 变体对照实验（仅自有隔离靶场当前进程）
// 源文件：NtTraceEvent与EtwEventWriteFull.cpp（UTF-8 无 BOM）
// 输入：命令行选项 + 可选 cskf.json + CSKF_* 环境变量；备份为十六进制文本。
// 依赖：kernel32.lib、Windows SDK 10.0.22621、MSVC x64；不依赖自定义头文件。
// 输出：stderr JSON Lines（D02 字段）；--selftest 计划输出到 stdout；退出码 0-4。
// 边界：仅当前进程、仅 System32 的 ntdll.dll；不跨进程、不改磁盘系统 DLL、不提供部署步骤。
#include <windows.h>
#include <intrin.h>
#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

// 3 字节桩依赖 x64 返回约定：返回值在 RAX/EAX，栈清理由调用方负责。
// x86 若需用 ret N 清栈则不能套用本桩，故编译期直接拒绝非 x64。
#if !defined(_WIN64)
#error "R-C2X-32 仅支持 x64 构建：3 字节 xor eax,eax; ret 桩与签名说明仅按 x64 给出。"
#endif
// D02 第 2 节编译期默认宏：优先级低于命令行 > CSKF_* 环境变量 > JSON 字段。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 32 位 xor eax,eax 在 x64 上同时清零 RAX 高 32 位，因此完整 RAX=0。
// 对 EtwEventWriteFull 与 NtTraceEvent：0 = NTSTATUS STATUS_SUCCESS；
// 对参考导出 EtwEventWrite：0 = ULONG ERROR_SUCCESS。调用方 NT_SUCCESS(0) 或
// (ret == ERROR_SUCCESS) 均视为写事件成功，与「无会话监听」时的返回值不可区分。
// 签名、参数个数与转发关系均属公开逆向共识或版本相关实现，须按目标构建核对。
constexpr size_t kPatchLen = 3;
constexpr uint8_t kPatchBytes[kPatchLen] = { 0x33, 0xC0, 0xC3 };
constexpr const char* kComponent = "etwpatch";
constexpr const char* kDefaultBackup = "./etw_api_backup.txt";
constexpr size_t kMaxPathLen = 260;         // D02 第 2.1 节 path 上限
constexpr size_t kMaxConfigBytes = 1048576; // D02 第 2.4 节 JSON 配置 1 MiB 上限

// 失败载体：rc 只取 D02 第 5.1 节的 0-4 分类值（本程序只抛 1-4），err 取第 5.2 节短码。
struct PatchError { int rc; std::string err; std::string msg; };
[[noreturn]] void fail(int rc, const std::string& err, const std::string& msg) {
    throw PatchError{ rc, err, msg };
}
enum LogLevel { LVL_DEBUG = 0, LVL_INFO = 1, LVL_WARN = 2, LVL_ERROR = 3 };
int parse_level(const std::string& s) {
    if (s == "DEBUG") return LVL_DEBUG;
    if (s == "INFO")  return LVL_INFO;
    if (s == "WARN")  return LVL_WARN;
    if (s == "ERROR") return LVL_ERROR;
    fail(1, "E_ARG", "invalid log_level value"); // 枚举非法按 D02 第 3.2 节退出 1
}
const char* level_name(int lvl) {
    return lvl == LVL_DEBUG ? "DEBUG" : (lvl == LVL_WARN ? "WARN" : (lvl == LVL_ERROR ? "ERROR" : "INFO"));
}
// 严格 UTF-8 校验：拒绝截断、过长编码、代理项与 >U+10FFFF；同时用于配置与备份文本。
bool valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        uint8_t c = static_cast<uint8_t>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : ((c & 0xF8) == 0xF0 ? 4 : 0));
        if (n == 0 || i + n > s.size()) return false;
        uint32_t cp = c & (n == 2 ? 0x1Fu : (n == 3 ? 0x0Fu : 0x07u));
        for (size_t k = 1; k < n; ++k) {
            uint8_t cc = static_cast<uint8_t>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000)) return false;
        if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// FILETIME（1601-01-01 起的 100 ns 刻度）→ RFC 3339 UTC 毫秒；不依赖本地时区与 locale。
std::string utc_now_rfc3339_ms() {
    FILETIME ft{};
    GetSystemTimeAsFileTime(&ft);
    uint64_t ms = ((static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime) / 10000ULL
                  - 11644473600000ULL; // 1601 → 1970 的毫秒差
    int64_t d = static_cast<int64_t>(ms / 86400000ULL);
    uint64_t r = ms % 86400000ULL;
    int hh = static_cast<int>(r / 3600000ULL), mm = static_cast<int>((r % 3600000ULL) / 60000ULL);
    int ss = static_cast<int>((r % 60000ULL) / 1000ULL), msec = static_cast<int>(r % 1000ULL);
    // civil_from_days（Howard Hinnant 算法）：天数 → 公历年月日
    int64_t z = d + 719468, era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned doe = static_cast<unsigned>(z - era * 146097);
    unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int64_t y = static_cast<int64_t>(yoe) + era * 400;
    unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    unsigned dd = doy - (153 * mp + 2) / 5 + 1, mo = mp + (mp < 10 ? 3 : -9);
    y += (mo <= 2);
    char b[40];
    std::snprintf(b, sizeof(b), "%04lld-%02u-%02uT%02d:%02d:%02d.%03dZ",
                  static_cast<long long>(y), mo, dd, hh, mm, ss, msec);
    return b;
}
std::string json_escape(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c == '"') o += "\\\"";
        else if (c == '\\') o += "\\\\";
        else if (c == '\b') o += "\\b";
        else if (c == '\f') o += "\\f";
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char t[8]; std::snprintf(t, sizeof(t), "\\u%04x", c); o += t; }
        else o += static_cast<char>(c);
    }
    return o;
}
// D02 第 4 节固定字段每行必出；可选字段不适用时省略，不写 null 占位。
// 消息只记 RVA 与字节数，不记绝对地址、凭据与载荷内容。
struct Logger {
    int threshold = LVL_INFO;
    void emit(int lvl, const char* event, int rc, const std::string& msg,
              const std::string& err = "", int bytes = -1) const {
        if (lvl < threshold) return;
        std::ostringstream os;
        os << "{\"ts\":\"" << utc_now_rfc3339_ms() << "\",\"level\":\"" << level_name(lvl)
           << "\",\"component\":\"" << kComponent << "\",\"event\":\"" << event
           << "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" << rc
           << ",\"msg\":\"" << json_escape(msg) << "\"";
        if (!err.empty()) os << ",\"err\":\"" << json_escape(err) << "\"";
        if (bytes >= 0) os << ",\"bytes\":" << bytes;
        os << "}\n";
        std::fputs(os.str().c_str(), stderr);
        std::fflush(stderr);
    }
};
struct Options {
    std::string config, log_level, api, backup = kDefaultBackup;
    bool selftest = false, restore = false, help = false;
};
void print_usage() {
    std::fputs(
        "用法：NtTraceEvent与EtwEventWriteFull.exe --api <etweventwritefull|nttraceevent> [选项]\n"
        "  --api <name>        必填；选择要对照的 ntdll 导出\n"
        "  --selftest          只读：合并配置与校验，输出计划目标，不加载模块、不改内存\n"
        "  --restore           将所选 API 入口恢复为原字节\n"
        "  --config <file>     JSON 配置文件，<=1 MiB（默认 ./cskf.json）\n"
        "  --log-level <lvl>   DEBUG|INFO|WARN|ERROR（默认 INFO）\n"
        "  --backup <file>     原字节十六进制备份路径，<=260 字符（默认 ./etw_api_backup.txt）\n"
        "  --help              打印用法并退出 0\n", stdout);
}
void check_path(const std::string& p, const char* label) {
    if (p.empty() || p.size() > kMaxPathLen || !valid_utf8(p)) {
        fail(1, "E_ARG", std::string(label) + " path empty, invalid UTF-8 or longer than 260 chars");
    }
}
Options parse_args(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto need = [&](const char* flag) -> std::string {
            if (i + 1 >= argc) fail(1, "E_ARG", std::string("missing value for ") + flag);
            return argv[++i];
        };
        if (a == "--api") o.api = need("--api");
        else if (a == "--config") o.config = need("--config");
        else if (a == "--log-level") o.log_level = need("--log-level");
        else if (a == "--backup") o.backup = need("--backup");
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--restore") o.restore = true;
        else if (a == "--help") o.help = true;
        else fail(1, "E_ARG", "unknown argument");
    }
    if (!o.config.empty()) check_path(o.config, "--config");
    check_path(o.backup, "--backup");
    if (!o.log_level.empty()) (void)parse_level(o.log_level);
    return o;
}
std::string env_or(const char* name, const char* fallback) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string(fallback);
}
// 最小 JSON 解析器：拒绝 BOM、重复键、非法转义、尾随内容；顶层须为对象。
// 记录每个顶层字段类型：0=null,1=bool,2=number,3=string,4=array,5=object。
struct JsonObjectParser {
    const std::string& s;
    size_t i = 0;
    std::map<std::string, std::pair<int, std::string>> fields;
    explicit JsonObjectParser(const std::string& t) : s(t) {}
    [[noreturn]] void bad(const char* w) const { fail(3, "E_JSON", std::string("invalid JSON: ") + w); }
    void ws() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; }
    static void u8(std::string& o, uint32_t cp) {
        if (cp < 0x80) o += static_cast<char>(cp);
        else if (cp < 0x800) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) {
            o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }
    uint32_t hex4() {
        uint32_t v = 0;
        for (int k = 0; k < 4; ++k) {
            if (i >= s.size()) bad("truncated \\u escape");
            char c = s[i++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
            else bad("invalid \\u escape");
        }
        return v;
    }
    std::string str() {
        if (i >= s.size() || s[i++] != '"') bad("expected string");
        std::string o;
        while (i < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[i++]);
            if (c == '"') return o;
            if (c < 0x20) bad("control character in string");
            if (c != '\\') { o += static_cast<char>(c); continue; }
            if (i >= s.size()) bad("truncated escape");
            char e = s[i++];
            if (e == 'u') {
                uint32_t cp = hex4();
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (i + 2 > s.size() || s[i] != '\\' || s[i + 1] != 'u') bad("unpaired high surrogate");
                    i += 2; uint32_t lo = hex4();
                    if (lo < 0xDC00 || lo > 0xDFFF) bad("invalid low surrogate");
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) bad("unpaired low surrogate");
                u8(o, cp); continue;
            }
            const char* m = (e == '"') ? "\"" : (e == '\\') ? "\\" : (e == '/') ? "/" :
                            (e == 'b') ? "\b" : (e == 'f') ? "\f" : (e == 'n') ? "\n" :
                            (e == 'r') ? "\r" : (e == 't') ? "\t" : nullptr;
            if (!m) bad("invalid escape");
            o += m;
        }
        bad("unterminated string");
    }
    void value(int d) {
        if (d > 64) bad("nesting too deep");
        ws();
        if (i >= s.size()) bad("unexpected end");
        char c = s[i];
        if (c == '"') { (void)str(); return; }
        if (c == '{' || c == '[') {
            char cl = (c == '{') ? '}' : ']';
            ++i; ws();
            if (i < s.size() && s[i] == cl) { ++i; return; }
            while (true) {
                ws();
                if (c == '{') { (void)str(); ws(); if (i >= s.size() || s[i++] != ':') bad("expected colon"); }
                value(d + 1); ws();
                if (i >= s.size()) bad("unterminated container");
                char sep = s[i++];
                if (sep == cl) return;
                if (sep != ',') bad("expected comma or close");
            }
        }
        const char* lit = (c == 't') ? "true" : (c == 'f') ? "false" : (c == 'n') ? "null" : nullptr;
        if (lit) { size_t n = std::strlen(lit); if (s.compare(i, n, lit) != 0) bad("invalid literal"); i += n; return; }
        if (c == '-' || (c >= '0' && c <= '9')) {
            if (s[i] == '-') ++i;
            auto digit = [&]() { return i < s.size() && std::isdigit(static_cast<unsigned char>(s[i])); };
            if (!digit()) bad("invalid number");
            while (digit()) ++i;
            if (i < s.size() && s[i] == '.') { ++i; if (!digit()) bad("invalid fraction"); while (digit()) ++i; }
            if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
                ++i; if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
                if (!digit()) bad("invalid exponent");
                while (digit()) ++i;
            }
            return;
        }
        bad("unexpected token");
    }
    void root() {
        if (s.size() >= 3 && static_cast<uint8_t>(s[0]) == 0xEF &&
            static_cast<uint8_t>(s[1]) == 0xBB && static_cast<uint8_t>(s[2]) == 0xBF) bad("UTF-8 BOM");
        if (!valid_utf8(s)) bad("invalid UTF-8");
        ws(); if (i >= s.size() || s[i] != '{') bad("top-level is not an object");
        ++i; std::set<std::string> seen; ws();
        if (i < s.size() && s[i] == '}') { ++i; ws(); if (i != s.size()) bad("trailing content"); return; }
        while (true) {
            ws(); std::string k = str();
            if (!seen.insert(k).second) bad("duplicate key");
            ws(); if (i >= s.size() || s[i++] != ':') bad("expected colon");
            ws(); if (i >= s.size()) bad("unexpected end");
            int type = 0; std::string sv; char c = s[i];
            if (c == '"') { type = 3; sv = str(); }
            else if (c == '{' || c == '[') { type = (c == '{') ? 5 : 4; value(1); }
            else if (c == 't' || c == 'f') { type = 1; value(1); }
            else if (c == 'n') { value(1); }
            else { type = 2; value(1); }
            fields[k] = std::make_pair(type, sv); ws();
            if (i >= s.size()) bad("unterminated object");
            char sep = s[i++]; if (sep == '}') break; if (sep != ',') bad("expected comma or close");
        }
        ws(); if (i != s.size()) bad("trailing content");
    }
};
// 读取文件：FILE_SHARE_* 允许读取正在被映射的 System32 ntdll.dll；上限 64 MiB。
bool read_file_bytes(const std::wstring& path, std::vector<uint8_t>& out, DWORD& win_err) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { win_err = GetLastError(); return false; }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > (1LL << 26)) {
        win_err = GetLastError(); CloseHandle(h); return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD done = 0;
    BOOL ok = out.empty() ? TRUE : ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &done, nullptr);
    win_err = ok ? ERROR_SUCCESS : GetLastError();
    CloseHandle(h);
    return ok && done == out.size();
}
// CREATE_NEW：备份模式不覆盖已有文件，防止冲掉其它 API 或既有产品的备份。
bool write_file_new(const std::wstring& path, const std::string& text, DWORD& win_err) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                           CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { win_err = GetLastError(); return false; }
    DWORD done = 0;
    BOOL ok = text.empty() ? TRUE : WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &done, nullptr);
    win_err = ok ? ERROR_SUCCESS : GetLastError();
    CloseHandle(h);
    return ok && done == text.size();
}
std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) fail(1, "E_ARG", "path is not valid UTF-8");
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n) <= 0)
        fail(1, "E_ARG", "path conversion failed");
    return w;
}
// RVA → 磁盘文件偏移（mapped=false）或内存映像内偏移（mapped=true）；need 做边界检查。
uint32_t rva_to_offset(const uint8_t* data, size_t len, uint32_t rva, size_t need, bool mapped) {
    if (len < sizeof(IMAGE_DOS_HEADER)) return 0;
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return 0;
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);
    if (nt_off > len || len - nt_off < sizeof(IMAGE_NT_HEADERS64)) return 0;
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + nt_off);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64)) return 0;
    uint32_t img_size = nt->OptionalHeader.SizeOfImage;
    if (mapped && (static_cast<uint64_t>(rva) + need > img_size || img_size > len)) return 0;
    const auto* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(
        reinterpret_cast<const uint8_t*>(&nt->OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader);
    if (static_cast<size_t>(nt->FileHeader.NumberOfSections) * sizeof(IMAGE_SECTION_HEADER) > len) return 0;
    for (WORD k = 0; k < nt->FileHeader.NumberOfSections; ++k, ++sec) {
        uint32_t span = std::max(sec->Misc.VirtualSize, sec->SizeOfRawData);
        if (rva >= sec->VirtualAddress &&
            static_cast<uint64_t>(rva) + need <= static_cast<uint64_t>(sec->VirtualAddress) + span) {
            if (mapped) return rva; // 已映射映像中节数据位于 ImageBase + VirtualAddress
            uint64_t off = static_cast<uint64_t>(sec->PointerToRawData) + (rva - sec->VirtualAddress);
            return (off + need <= len) ? static_cast<uint32_t>(off) : 0;
        }
    }
    return 0;
}
// 从 PE 导出表读目标函数入口 kPatchLen 字节；forwarder 导出（落在导出目录内）拒绝。
bool pe_export_entry(const uint8_t* data, size_t len, const char* name, bool mapped,
                     uint8_t out[kPatchLen], uint32_t& func_rva, std::string& why) {
    uint32_t dir_off = 0;
    if (len < sizeof(IMAGE_DOS_HEADER)) { why = "not a PE image"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ"; return false; }
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);
    if (nt_off > len || len - nt_off < sizeof(IMAGE_NT_HEADERS64)) { why = "truncated NT header"; return false; }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + nt_off);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) {
        why = "not PE32+ x64"; return false;
    }
    const IMAGE_DATA_DIRECTORY& exp = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (exp.VirtualAddress == 0 || exp.Size == 0) { why = "no export directory"; return false; }
    dir_off = rva_to_offset(data, len, exp.VirtualAddress, sizeof(IMAGE_EXPORT_DIRECTORY), mapped);
    if (dir_off == 0) { why = "export directory unmapped"; return false; }
    const auto* ed = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(data + dir_off);
    uint32_t names_off = rva_to_offset(data, len, ed->AddressOfNames, sizeof(uint32_t), mapped);
    uint32_t ords_off = rva_to_offset(data, len, ed->AddressOfNameOrdinals, sizeof(uint16_t), mapped);
    uint32_t funcs_off = rva_to_offset(data, len, ed->AddressOfFunctions, sizeof(uint32_t), mapped);
    if (names_off == 0 || ords_off == 0 || funcs_off == 0) { why = "export arrays unmapped"; return false; }
    for (uint32_t k = 0; k < ed->NumberOfNames; ++k) {
        uint32_t name_off = rva_to_offset(data, len, reinterpret_cast<const uint32_t*>(data + names_off)[k], 1, mapped);
        if (name_off == 0) continue;
        const char* cand = reinterpret_cast<const char*>(data + name_off);
        size_t max_len = len - name_off, nlen = 0;
        while (nlen < max_len && cand[nlen] != '\0') ++nlen;
        if (nlen != std::strlen(name) || std::memcmp(cand, name, nlen) != 0) continue;
        uint16_t ord = reinterpret_cast<const uint16_t*>(data + ords_off)[k];
        if (ord >= ed->NumberOfFunctions) { why = "ordinal out of range"; return false; }
        func_rva = reinterpret_cast<const uint32_t*>(data + funcs_off)[ord];
        if (func_rva == 0) { why = "empty export slot"; return false; }
        if (func_rva >= exp.VirtualAddress && func_rva < exp.VirtualAddress + exp.Size) {
            why = "export is a forwarder"; return false;
        }
        uint32_t fn_off = rva_to_offset(data, len, func_rva, kPatchLen, mapped);
        if (fn_off == 0) { why = "function RVA unmapped"; return false; }
        std::memcpy(out, data + fn_off, kPatchLen);
        return true;
    }
    why = "export name not found";
    return false;
}
struct ApiSpec { const char* name; const char* display; const char* returns; };
ApiSpec api_spec(const std::string& api) {
    std::string lower = api;
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (lower == "etweventwritefull") return { "EtwEventWriteFull", "ntdll!EtwEventWriteFull", "NTSTATUS STATUS_SUCCESS(0)" };
    if (lower == "nttraceevent") return { "NtTraceEvent", "ntdll!NtTraceEvent", "NTSTATUS STATUS_SUCCESS(0)" };
    fail(1, "E_ARG", "--api must be etweventwritefull or nttraceevent");
}
bool iequals_wide(const std::wstring& a, const std::wstring& b) {
    return a.size() == b.size() && _wcsicmp(a.c_str(), b.c_str()) == 0;
}
struct Target {
    HMODULE hNtdll = nullptr; bool owned = false;
    const uint8_t* image = nullptr; size_t image_size = 0;
    uint8_t* entry = nullptr; uint32_t rva = 0;
};
void release_target(Target& t) {
    if (t.owned && t.hNtdll) FreeLibrary(t.hNtdll);
    t.owned = false; t.hNtdll = nullptr;
}
// 动态解析并检查存在性：拒绝非 System32 ntdll、PE 异常、forwarder 与映像外地址。
Target resolve_target(const ApiSpec& spec, const Logger& log) {
    Target t;
    t.hNtdll = LoadLibraryW(L"ntdll.dll");
    if (!t.hNtdll) fail(2, "E_INTERNAL", "LoadLibraryW(ntdll.dll) failed");
    t.owned = true;
    wchar_t mod_path[MAX_PATH]{}, sys_dir[MAX_PATH]{};
    DWORD n = GetModuleFileNameW(t.hNtdll, mod_path, MAX_PATH);
    UINT s = GetSystemDirectoryW(sys_dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH || s == 0 || s >= MAX_PATH) {
        release_target(t); fail(3, "E_VERIFY", "cannot verify ntdll.dll path");
    }
    std::wstring expected(sys_dir); expected += L"\\ntdll.dll";
    if (!iequals_wide(std::wstring(mod_path, n), expected)) {
        log.emit(LVL_ERROR, "module.reject", 3, "ntdll.dll is not loaded from System32");
        release_target(t); fail(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    }
    log.emit(LVL_INFO, "module.loaded", 0, "ntdll.dll loaded from System32");
    FARPROC proc = GetProcAddress(t.hNtdll, spec.name);
    if (!proc) {
        // 某 Windows 10/11 构建缺少该导出时按 D02 E_NOT_FOUND（退出 1）处理。
        log.emit(LVL_ERROR, "export.absent", 1, std::string("export absent: ") + spec.name);
        release_target(t); fail(1, "E_NOT_FOUND", std::string("export absent in this Windows build: ") + spec.name);
    }
    t.image = reinterpret_cast<const uint8_t*>(t.hNtdll);
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(t.image);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 ||
        static_cast<size_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > 64 * 1024 * 1024) {
        release_target(t); fail(3, "E_VERIFY", "ntdll DOS header invalid");
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(t.image + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->OptionalHeader.SizeOfImage == 0) {
        release_target(t); fail(3, "E_VERIFY", "ntdll NT header invalid");
    }
    t.image_size = nt->OptionalHeader.SizeOfImage;
    t.entry = reinterpret_cast<uint8_t*>(proc);
    // GetProcAddress 会跟随 forwarder；解析结果落在 ntdll 映像外则拒绝。
    if (t.entry < t.image || static_cast<size_t>(t.entry - t.image) + kPatchLen > t.image_size) {
        release_target(t); fail(3, "E_VERIFY", "resolved address outside ntdll image (forwarder or hook)");
    }
    t.rva = static_cast<uint32_t>(t.entry - t.image);
    char rbuf[16]; std::snprintf(rbuf, sizeof(rbuf), "%08X", t.rva);
    log.emit(LVL_INFO, "export.resolved", 0, std::string(spec.display) + " resolved rva=0x" + rbuf);
    return t;
}
bool disk_original_bytes(const char* export_name, std::array<uint8_t, kPatchLen>& out,
                         uint32_t& func_rva, std::string& why) {
    wchar_t sys_dir[MAX_PATH]{};
    UINT s = GetSystemDirectoryW(sys_dir, MAX_PATH);
    if (s == 0 || s >= MAX_PATH) { why = "GetSystemDirectoryW failed"; return false; }
    std::wstring path(sys_dir); path += L"\\ntdll.dll";
    std::vector<uint8_t> bytes; DWORD err = ERROR_SUCCESS;
    if (!read_file_bytes(path, bytes, err)) {
        why = "read System32 ntdll.dll failed: err=" + std::to_string(err); return false;
    }
    return pe_export_entry(bytes.data(), bytes.size(), export_name, false, out.data(), func_rva, why);
}
struct PatchState {
    Target target; uint32_t baseline_protect = 0;
    std::array<uint8_t, kPatchLen> orig{};
    bool protect_changed = false, wrote = false;
};
// 改保护 → 写字节 → FlushInstructionCache → 恢复保护 → 回读校验。
// volatile 逐字节循环加内存屏障避免编译器重排；ERROR_ACCESS_DENIED 映射退出 4，其余映射 2/3。
void apply_bytes(PatchState& st, const uint8_t bytes[kPatchLen], const Logger& log, const char* event) {
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(st.target.entry, &mbi, sizeof(mbi)) != sizeof(mbi))
        fail(2, "E_INTERNAL", "VirtualQuery failed");
    if (static_cast<const void*>(mbi.AllocationBase) != static_cast<const void*>(st.target.image) ||
        mbi.Type != MEM_IMAGE ||
        reinterpret_cast<uintptr_t>(st.target.entry) + kPatchLen >
            reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize ||
        mbi.Protect == PAGE_NOACCESS || mbi.Protect == PAGE_READONLY)
        fail(3, "E_VERIFY", "unexpected memory region or protection baseline");
    st.baseline_protect = mbi.Protect;
    char pbuf[16]; std::snprintf(pbuf, sizeof(pbuf), "%02lX", static_cast<unsigned long>(st.baseline_protect));
    log.emit(LVL_INFO, "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=0x" + std::string(pbuf));
    DWORD old_protect = 0;
    if (!VirtualProtect(st.target.entry, kPatchLen, PAGE_EXECUTE_READWRITE, &old_protect)) {
        DWORD err = GetLastError();
        log.emit(LVL_ERROR, "patch.protect", (err == ERROR_ACCESS_DENIED) ? 4 : 2,
                 "VirtualProtect(RWX) failed", "E_PERM/E_INTERNAL: err=" + std::to_string(err));
        fail((err == ERROR_ACCESS_DENIED) ? 4 : 2,
             (err == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL", "VirtualProtect(RWX) failed");
    }
    st.protect_changed = true;
    volatile uint8_t* p = reinterpret_cast<volatile uint8_t*>(st.target.entry);
    for (size_t k = 0; k < kPatchLen; ++k) p[k] = bytes[k];
    _ReadWriteBarrier();
    if (!FlushInstructionCache(GetCurrentProcess(), st.target.entry, kPatchLen))
        fail(2, "E_INTERNAL", "FlushInstructionCache failed"); // 覆盖其他核与并行调用
    DWORD tmp = 0;
    if (!VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp)) {
        DWORD err = GetLastError();
        fail((err == ERROR_ACCESS_DENIED) ? 4 : 2,
             (err == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL", "VirtualProtect restore failed");
    }
    st.protect_changed = false;
    for (size_t k = 0; k < kPatchLen; ++k)
        if (p[k] != bytes[k]) fail(3, "E_VERIFY", "readback mismatch after write");
    st.wrote = true;
    log.emit(LVL_INFO, event, 0, "entry bytes written and verified; protection restored", static_cast<int>(kPatchLen));
}
struct Backup { std::string api; std::array<uint8_t, kPatchLen> orig{}; uint32_t rva = 0; };
int hex_digit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
std::array<uint8_t, kPatchLen> parse_hex3(const std::string& s) {
    std::array<uint8_t, kPatchLen> out{}; size_t pos = 0;
    for (size_t k = 0; k < kPatchLen; ++k) {
        while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t')) ++pos;
        int hi = (pos < s.size()) ? hex_digit(s[pos++]) : -1;
        int lo = (pos < s.size()) ? hex_digit(s[pos++]) : -1;
        if (hi < 0 || lo < 0) fail(3, "E_VERIFY", "backup orig_hex format invalid");
        out[k] = static_cast<uint8_t>((hi << 4) | lo);
    }
    while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t')) ++pos;
    if (pos != s.size()) fail(3, "E_VERIFY", "backup orig_hex has extra data");
    return out;
}
std::string hex3(const uint8_t b[kPatchLen]) {
    char t[16]; std::snprintf(t, sizeof(t), "%02X %02X %02X", b[0], b[1], b[2]); return t;
}
std::string make_backup_text(const std::string& api, const uint8_t orig[kPatchLen], uint32_t rva) {
    char t[16]; std::snprintf(t, sizeof(t), "0x%08X", rva);
    return "api=" + api + "\norig_hex=" + hex3(orig) + "\nrva=" + t + "\n";
}
bool read_backup(const std::string& path, Backup& b, DWORD& win_err) {
    std::vector<uint8_t> raw;
    if (!read_file_bytes(utf8_to_wide(path), raw, win_err)) return false;
    std::string text(raw.begin(), raw.end());
    if (!valid_utf8(text)) fail(3, "E_VERIFY", "backup file is not valid UTF-8");
    std::istringstream in(text); std::string line;
    bool has_api = false, has_hex = false;
    while (std::getline(in, line)) {
        while (!line.empty() && (line.back() == '\r' || line.back() == '\n')) line.pop_back();
        if (line.compare(0, 4, "api=") == 0) { b.api = line.substr(4); has_api = true; }
        else if (line.compare(0, 9, "orig_hex=") == 0) { b.orig = parse_hex3(line.substr(9)); has_hex = true; }
        else if (line.compare(0, 4, "rva=") == 0) {
            std::string v = line.substr(4);
            if (v.size() < 3 || v[0] != '0' || (v[1] != 'x' && v[1] != 'X')) fail(3, "E_VERIFY", "backup rva invalid");
            unsigned long long parsed = 0;
            try { parsed = std::stoull(v.substr(2), nullptr, 16); }
            catch (...) { fail(3, "E_VERIFY", "backup rva invalid"); }
            if (parsed > 0xFFFFFFFFULL) fail(3, "E_VERIFY", "backup rva overflow");
            b.rva = static_cast<uint32_t>(parsed);
        }
    }
    if (!has_api || !has_hex) fail(3, "E_VERIFY", "backup missing api or orig_hex");
    return true;
}
// 异常与失败分支回滚：用保存的原 3 字节与基线保护恢复入口；析构内吞掉异常。
struct RollbackGuard {
    PatchState& st; const Logger& log; bool committed = false;
    ~RollbackGuard() {
        try {
            if (st.wrote && !committed) {
                DWORD old_p = 0;
                if (VirtualProtect(st.target.entry, kPatchLen, PAGE_EXECUTE_READWRITE, &old_p)) {
                    volatile uint8_t* p = reinterpret_cast<volatile uint8_t*>(st.target.entry);
                    for (size_t k = 0; k < kPatchLen; ++k) p[k] = st.orig[k];
                    _ReadWriteBarrier();
                    FlushInstructionCache(GetCurrentProcess(), st.target.entry, kPatchLen);
                    DWORD tmp = 0; VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp);
                    log.emit(LVL_WARN, "patch.rollback", 0, "original bytes restored after failure",
                             "", static_cast<int>(kPatchLen));
                } else {
                    log.emit(LVL_ERROR, "patch.rollback", 4, "rollback VirtualProtect failed",
                             "E_PERM: err=" + std::to_string(GetLastError()));
                }
            } else if (st.protect_changed) {
                DWORD tmp = 0; VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp);
            }
        } catch (...) { /* 析构不抛异常；错误返回码由主流程给出 */ }
    }
};
int do_selftest(const Options& opt, const std::string& level, const ApiSpec& spec, const Logger& log) {
    log.emit(LVL_INFO, "selftest.begin", 0, "read-only selftest: no module load and no memory write");
    std::printf("target=%s patch_len=%zu patch_hex=%s return_code=%s config_ok=1 log_level=%s api=%s\n",
                spec.display, kPatchLen, hex3(kPatchBytes).c_str(), spec.returns, level.c_str(), opt.api.c_str());
    log.emit(LVL_INFO, "selftest.ok", 0, "configuration and planned target verified");
    return 0;
}
int do_patch(const Options& opt, const ApiSpec& spec, const Logger& log) {
    PatchState st; st.target = resolve_target(spec, log);
    volatile uint8_t* cur = reinterpret_cast<volatile uint8_t*>(st.target.entry);
    for (size_t k = 0; k < kPatchLen; ++k) st.orig[k] = cur[k];
    if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) == 0) {
        log.emit(LVL_WARN, "patch.already_patched", 0, "entry already matches stub; nothing written");
        release_target(st.target); return 0; // 幂等，不覆盖备份
    }
    uint32_t disk_rva = 0; std::array<uint8_t, kPatchLen> disk_bytes{}; std::string why;
    if (disk_original_bytes(spec.name, disk_bytes, disk_rva, why)) {
        // 内存入口与磁盘 System32 ntdll 不一致说明已有其它钩子，拒绝覆盖。
        if (std::memcmp(disk_bytes.data(), st.orig.data(), kPatchLen) != 0) {
            log.emit(LVL_ERROR, "disk.orig", 3, "in-memory entry differs from System32 image; refusing patch");
            release_target(st.target); fail(3, "E_VERIFY", "existing hook or mismatch versus disk ntdll");
        }
        if (disk_rva != st.target.rva) {
            release_target(st.target); fail(3, "E_VERIFY", "export RVA mismatch between memory and disk");
        }
    } else {
        log.emit(LVL_WARN, "disk.orig", 0, "disk export check skipped: " + why);
    }
    DWORD io_err = ERROR_SUCCESS;
    if (!write_file_new(utf8_to_wide(opt.backup),
                        make_backup_text(opt.api, st.orig.data(), st.target.rva), io_err)) {
        // 备份失败时尚未改内存：拒绝访问 4，已存在 3，其它 I/O 2。
        int rc = (io_err == ERROR_ACCESS_DENIED) ? 4 : ((io_err == ERROR_FILE_EXISTS) ? 3 : 2);
        log.emit(LVL_ERROR, "fatal", rc, "backup write failed before touching ntdll",
                 (rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL")) +
                     ": err=" + std::to_string(io_err));
        release_target(st.target); return rc;
    }
    log.emit(LVL_INFO, "backup.written", 0, "original bytes saved", static_cast<int>(kPatchLen));
    RollbackGuard guard{ st, log };
    apply_bytes(st, kPatchBytes, log, "patch.applied");
    guard.committed = true;
    release_target(st.target);
    return 0;
}
int do_restore(const Options& opt, const ApiSpec& spec, const Logger& log) {
    Backup b; DWORD io_err = ERROR_SUCCESS;
    bool has_backup = read_backup(opt.backup, b, io_err);
    PatchState st; st.target = resolve_target(spec, log);
    volatile uint8_t* cur = reinterpret_cast<volatile uint8_t*>(st.target.entry);
    for (size_t k = 0; k < kPatchLen; ++k) st.orig[k] = cur[k];
    if (has_backup) {
        log.emit(LVL_INFO, "backup.read", 0, "backup loaded", static_cast<int>(kPatchLen));
        if (b.api != opt.api) { release_target(st.target); fail(3, "E_VERIFY", "backup api does not match --api"); }
        if (b.rva != 0 && b.rva != st.target.rva) { release_target(st.target); fail(3, "E_VERIFY", "backup rva mismatch"); }
        if (std::memcmp(st.orig.data(), b.orig.data(), kPatchLen) == 0) {
            log.emit(LVL_INFO, "restore.not_needed", 0, "entry already matches backup");
            release_target(st.target); return 0;
        }
        // 既非备份原字节也非已知补丁桩时拒绝写回，避免冲掉第三方产品钩子。
        if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) != 0) {
            log.emit(LVL_ERROR, "restore.unknown_bytes", 3, "unknown entry bytes; refusing restore");
            release_target(st.target); fail(3, "E_VERIFY", "unknown entry bytes");
        }
    } else {
        if (io_err != ERROR_FILE_NOT_FOUND) {
            int rc = (io_err == ERROR_ACCESS_DENIED) ? 4 : 2;
            release_target(st.target);
            fail(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", "backup read failed: err=" + std::to_string(io_err));
        }
        // 无备份时仅允许从磁盘重算，且前提是当前入口确为本卡补丁桩。
        if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) != 0) {
            log.emit(LVL_ERROR, "restore.unknown_bytes", 3, "no backup and entry is not known stub");
            release_target(st.target); fail(3, "E_VERIFY", "no backup and unknown entry bytes");
        }
        uint32_t disk_rva = 0; std::string why;
        if (!disk_original_bytes(spec.name, b.orig, disk_rva, why) || disk_rva != st.target.rva) {
            release_target(st.target); fail(3, "E_VERIFY", "disk export unavailable or rva mismatch: " + why);
        }
        log.emit(LVL_INFO, "backup.read", 0, "original bytes recomputed from System32 ntdll.dll",
                 static_cast<int>(kPatchLen));
    }
    RollbackGuard guard{ st, log };
    apply_bytes(st, b.orig.data(), log, "restore.applied");
    guard.committed = true;
    release_target(st.target);
    return 0;
}
} // namespace
int main(int argc, char** argv) {
    Logger log;
    try {
        Options opt = parse_args(argc, argv);
        if (opt.help) { print_usage(); return 0; }
        // 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；<CONFIG_FILE> 本身不在 JSON 内。
        const std::string cfg_path = opt.config.empty()
            ? env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT) : opt.config;
        check_path(cfg_path, "CSKF_CONFIG");
        const bool explicit_config = !opt.config.empty() ||
            (std::getenv("CSKF_CONFIG") != nullptr && std::getenv("CSKF_CONFIG")[0] != '\0');
        std::string level_cli_env = opt.log_level.empty()
            ? env_or("CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT) : opt.log_level;
        log.threshold = parse_level(level_cli_env);
        log.emit(LVL_DEBUG, "config.load", 0, "resolving configuration");
        std::map<std::string, std::pair<int, std::string>> json_fields;
        DWORD io_err = ERROR_SUCCESS; std::vector<uint8_t> cfg_bytes;
        bool cfg_read = read_file_bytes(utf8_to_wide(cfg_path), cfg_bytes, io_err);
        if (cfg_read) {
            if (cfg_bytes.size() > kMaxConfigBytes) fail(3, "E_JSON", "config exceeds 1 MiB");
            std::string cfg_text(cfg_bytes.begin(), cfg_bytes.end());
            JsonObjectParser parser(cfg_text); // 解析器持有引用，须保证字符串活到解析结束
            parser.parse_root_object(); // 读不到合法 JSON 一律 E_JSON(3)
            json_fields = std::move(parser.fields);
            size_t unknown = json_fields.size() - (json_fields.count("log_level") ? 1u : 0u);
            if (unknown > 0)
                log.emit(LVL_WARN, "config.unknown", 0, "unknown JSON fields ignored: count=" + std::to_string(unknown));
        } else if (explicit_config) {
            fail(1, "E_ARG", "explicit config path missing or unreadable: err=" + std::to_string(io_err));
        }
        std::string final_level = level_cli_env;
        auto it = json_fields.find("log_level");
        if (it != json_fields.end()) {
            if (it->second.first != 3) fail(3, "E_VERIFY", "JSON log_level must be a string");
            if (opt.log_level.empty() &&
                (std::getenv("CSKF_LOG_LEVEL") == nullptr || std::getenv("CSKF_LOG_LEVEL")[0] == '\0'))
                final_level = it->second.second;
        }
        log.threshold = parse_level(final_level);
        if (opt.api.empty()) fail(1, "E_ARG", "--api is required");
        ApiSpec spec = api_spec(opt.api);
        log.emit(LVL_INFO, "config.loaded", 0,
                 "config loaded: log_level=" + final_level + " api=" + opt.api +
                 " selftest=" + (opt.selftest ? "1" : "0") + " restore=" + (opt.restore ? "1" : "0"));
        if (opt.selftest) return do_selftest(opt, final_level, spec, log);
        if (opt.restore) return do_restore(opt, spec, log);
        return do_patch(opt, spec, log);
    } catch (const PatchError& e) {
        log.emit(LVL_ERROR, "fatal", e.rc, e.msg, e.err);
        return e.rc;
    } catch (const std::exception& e) {
        log.emit(LVL_ERROR, "fatal", 2, "unexpected std::exception", std::string("E_INTERNAL: ") + e.what());
        return 2;
    } catch (...) {
        log.emit(LVL_ERROR, "fatal", 2, "unexpected exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```
条件：仅在已授权隔离靶场的自有进程执行；`--api` 必须为 `etweventwritefull` 或 `nttraceevent`；补丁写的是当前进程 `ntdll` `.text` 页，改动与 `--restore` 均只对当前进程有效，不修改磁盘系统文件。
检测/噪声：`VirtualProtect` 把 `MEM_IMAGE` 页临时改为 `PAGE_EXECUTE_READWRITE` 再恢复，ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `PROTECTVM` 类事件、用户态 `NtProtectVirtualMemory` 监控与镜像页/磁盘比对可观测；入口 3 字节 `33 C0 C3` 与 `LoadLibraryW("ntdll.dll")` 属于本机操作留痕。未见 Sysmon 10（`ProcessAccess`），因为本程序不跨进程写内存。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS NtTraceEvent与EtwEventWriteFull.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `NtTraceEvent与EtwEventWriteFull.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only NtTraceEvent与EtwEventWriteFull.cpp`）。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不加载模块 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、JSON/路径校验与日志格式自检，`stdout` 输出 `target=ntdll!EtwEventWriteFull patch_len=3 patch_hex=33 C0 C3 return_code=NTSTATUS STATUS_SUCCESS(0) config_ok=1 ...`；不调用 `LoadLibraryW`/`VirtualProtect`，不修改任何内存 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常补丁 | 解析 System32 `ntdll.dll` → 校验磁盘入口与 RVA → 写备份 → `VirtualQuery` 基线 → `VirtualProtect(0x40)` → 写 `33 C0 C3` → `FlushInstructionCache` → 恢复基线保护 → 回读校验 | 0 | `E_OK`（`module.loaded`/`export.resolved`/`backup.written`/`patch.applied`） |
| 入口已是 `33 C0 C3` | 记 WARN `patch.already_patched`，不写内存、不覆盖已有备份 | 0 | `E_OK`（幂等） |
| `--restore` 成功 | 优先读 `--backup` 的 `orig_hex`，核对 `api` 与 `rva`；缺失且当前入口是已知补丁字节时从磁盘 System32 `ntdll.dll` 导出表重算并写回 | 0 | `E_OK`（`backup.read`/`restore.applied`） |
| `--restore` 入口已是原字节 | 不写内存，记 `restore.not_needed` | 0 | `E_OK` |
| `--restore` 遇未知字节或 `api`/`rva` 不符 | 拒绝写回，避免冲掉其它产品钩子 | 3 | `E_VERIFY`（`restore.unknown_bytes` 或 `fatal`） |
| `--api` 缺失或取值非法 | 参数校验失败，不加载模块 | 1 | `E_ARG` |
| 所选导出在当前构建不存在 | `GetProcAddress` 返回空，记 `export.absent` 并退出，不调用 `VirtualProtect` | 1 | `E_NOT_FOUND` |
| 导出为 forwarder 或解析地址不在 `ntdll` 映像内 | 记 `E_VERIFY`，不改内存 | 3 | `E_VERIFY`（`fatal`） |
| 内存入口与磁盘 System32 `ntdll.dll` 不一致 | 视为已有钩子或版本不匹配，拒绝补丁 | 3 | `E_VERIFY`（`disk.orig`） |
| 备份文件已存在 | `CREATE_NEW` 失败，在改内存前退出；换 `--backup` 或先 `--restore` | 3 | `E_VERIFY`（`fatal`） |
| 备份文件写入：`ERROR_ACCESS_DENIED` / 其它 I/O 错误 | 在改内存前退出，不触碰 `ntdll` | 4 / 2 | `E_PERM` / `E_INTERNAL` |
| `VirtualProtect` 改 RWX 返回 `ERROR_ACCESS_DENIED` | 未写字节，记 `patch.protect` 后退出（CFG/CIG/ACG 或 EDR 保护页面的预期失败面，未实测） | 4 | `E_PERM` |
| `VirtualProtect` 改 RWX 返回其他错误 | 未写字节 | 2 | `E_INTERNAL` |
| `FlushInstructionCache`、恢复保护或回读校验失败 | `RollbackGuard` 用原 3 字节按基线保护回滚；回滚成功返回原错误码，回滚失败返回 4 | 2、3 或 4 | `patch.rollback` |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON `log_level` 字段类型不符 | 校验失败 | 3 | `E_VERIFY` |
| `--log-level` 或 JSON `log_level` 非枚举、`--config`/`--backup` 路径为空/非法 UTF-8/超 260 字符 | 参数校验失败 | 1 | `E_ARG` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，成功流程仍退出 0 | — | — |

## 对应检测观测

以下观测点按库内 [ETW 架构与绕过：检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)、[遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 与 [内核回调与驱动检测：检测映射](../../../../终端检测机制深挖/内核回调与驱动检测/检测映射.md) 整理；本卡只做文档核对，未在实机采集事件，具体事件 ID、Task/Keyword 与字段名以目标 Windows 版本的 manifest 为准，规则命中与误报阈值**写卡时回填**。

- **代码页改写与导出入口字节**：按 System32 `ntdll.dll` 的 PE 导出表算出 `EtwEventWriteFull`、`NtTraceEvent`、`EtwEventWrite`、`EtwEventEnabled` 的 RVA，比对内存入口前 3 字节是否为 `33 C0 C3`（`xor eax,eax; ret`），并把 `ntdll` `.text` 与磁盘映像逐节比对；**不要固定 RVA 或全映像搜索这 3 个字节**，否则跨版本失效且易误报。`VirtualProtect`/`NtProtectVirtualMemory` 把 `MEM_IMAGE` 页从 `PAGE_EXECUTE_READ`（`0x20`，或该构建的 `PAGE_EXECUTE_WRITECOPY`）临时改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再恢复，轮询页保护易错过 RWX 窗口，应结合入口字节哈希与 ETW-TI 的 `PROTECTVM` 事件。同进程补丁不产生 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8），不能据「无 Sysmon 10」判定无补丁；`LoadLibraryW("ntdll.dll")` 一般已加载，不产生 Sysmon 7（`ImageLoad`）新行。库内方向见 [检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3 节与 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)；具体 Sigma/YARA 规则名与阈值**写卡时回填**。
- **ETW-TI / 内核回调覆盖边界**：`Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）由内核发射，Task 1=`ALLOCVM`、2=`PROTECTVM`、6=`READVM`、7=`WRITEVM`（上游 EtwTiViewer 代码所述，字段名与 Keyword 位以目标系统清单解码为准，见 [EtwTiViewer 拆解注释 04](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 第 3 节）。本卡补丁前后 TI 事件的 `PROTECTVM` 类活动仍应存在；订阅需要 ELAM + `PS_PROTECTED_ANTIMALWARE_LIGHT` 及以上 PPL，普通 Sysmon/ETW 会话收不到（见 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)）。内核 Provider `Microsoft-Windows-Kernel-Process`、Sysmon 驱动事件与 `ntoskrnl!EtwpEventWriteFull` 内核写入路径同样不受用户态补丁影响；若它们同时消失，优先查会话与启用位图，而不是归因于补丁。
- **Provider 事件对照与遥测覆盖差异**：在自有靶场自建会话里按「无补丁 → `EtwEventWriteFull` → `NtTraceEvent` → 两者」记录事件计数与会话统计（`EventsLost`、`RealTimeBuffersLost`，见 krabsetw `trace_stats`）。典型判读：用户态 Provider（清单/TraceLogging，如 `Microsoft-Windows-DotNETRuntime`、自建 Provider）事件归零而 `EventsLost` 不增、内核/TI/Sysmon/AMSI/EventPipe 仍在，指向用户态出口被干扰；`EtwEventWriteFull` 与 `NtTraceEvent` 的覆盖差异体现为「是否存在绕开所选导出的用户态分支」，须按目标构建调用栈确认，不能直接套用矩阵。`.NET` `EventSource.IsEnabled()` 与 `EventEnabled` 仍可能为真（启用位图在内核），「`IsEnabled()` 为真但事件为零」是区别于 Provider 反注册的信号。EventPipe 与 ETW 平行，不是同一个管道（见 [机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 4.3 节）。未入库的规则 ID **写卡时回填**。
- **正常丢弃与过滤排除**：`EventWriteEx` 的 64 位 `Filter`、`EVENT_WRITE_FLAG_INPRIVATE` (0x2)、会话 `Level`/`Keyword` 与 payload/scope 过滤、事件体超过 64 KB（`ERROR_ARITHMETIC_OVERFLOW`）、`EventsLost` 增长都会造成「没事件」，检测规则须先排除这些合法成因，详见 [ETW 架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 2.3、6.7 节。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，[官方页](https://attack.mitre.org/techniques/T1562/001/)；Windows，战术 Defense Evasion/TA0005），对应「削弱或禁用 ETW 遥测接口」这一类防御削弱；库内本补丁专属检测规则映射条目**写卡时回填**。

## 清理与回滚

- 程序内回滚：写入后若 `FlushInstructionCache`、恢复保护或回读校验失败，或发生受控/未预期异常，`RollbackGuard` 用保存的原 3 字节再次调用 `VirtualProtect(PAGE_EXECUTE_READWRITE)` 写回并恢复 `VirtualQuery` 基线保护，记 `patch.rollback`；备份写入失败时尚未改内存。
- `--restore` 手工恢复：`NtTraceEvent与EtwEventWriteFull.exe --api <etweventwritefull|nttraceevent> --restore --backup ./etw_api_backup.txt` 核对 `api` 与 `rva` 后写回 `orig_hex` 并恢复基线保护；备份丢失时省略 `--backup`，仅当入口仍是 `33 C0 C3` 才从磁盘 System32 `ntdll.dll` 导出表重算。恢复后复验：按 PE 导出表确认该 API 入口 3 字节与磁盘 `ntdll.dll` 一致，`VirtualQuery` 的 `Protect` 回到测试前基线值。
- 进程与虚拟机：补丁只作用于当时运行的自有靶场进程；结束该自建测试进程（仅对已确认的自建 PID 操作），或关闭隔离测试虚拟机并恢复测试前快照；新进程加载的是干净的 `ntdll.dll`。若回滚失败导致页面处于不可预期状态，优先重启自建测试进程/恢复快照，不手工改写系统 DLL 文件。
- 删除测试产物：删除编译产生的 `NtTraceEvent与EtwEventWriteFull.exe`、`.obj`，备份文件 `etw_api_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志和备份残留在提交范围。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为对照采集临时启用自建 ETW 会话，用 `logman stop <自建会话名> -ets` 停止自建会话并删除导出的 `.etl`，不触碰系统与安全产品既有会话；复验 `Get-ChildItem Env:CSKF_*` 为空、自建会话已消失。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-32 需求行与交付约定。
- [免杀与终端规避代码卡 README](../../README.md)：`规避/ETW/` 子目录用途与 R-C2X-32 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [ETW 架构与绕过：机制与源码拆解](../../../../终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)：`EventWrite`/`EtwEventWrite` 调用链、签名语义、ETW-TI 准入与观测点（均标注「公开逆向共识 / 静态阅读」，非实测）。
- [nf-evntprov-eventwrite.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)、[nf-evntprov-eventwriteex.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwriteex.md)、[nf-evntprov-eventregister.md](../../../../终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventregister.md)、[about-event-tracing.md](../../../../终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/about-event-tracing.md)：返回值集合、无会话返回 `ERROR_SUCCESS`、Provider 与事件丢弃条件。
- [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[内核回调与驱动检测：拆解注释 04](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)、[内核回调与驱动检测：检测映射](../../../../终端检测机制深挖/内核回调与驱动检测/检测映射.md)：ETW-TI 的 PPL/ELAM 门槛、Task/Keyword 与驱动回退边界。
- [来源说明：ETW 架构与遥测绕过](../../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)：上游仓库、固定提交与许可范围；`EtwEventWriteFull`、`NtTraceEvent`、`EtwpEventWriteFull` 未取得官方签名与反汇编归档，属未核实项。
- [AmsiScanBuffer补丁.md](../AMSI/AmsiScanBuffer补丁.md)：同类单进程补丁卡的配置、备份与回滚结构（只学结构，不复制源码）。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| EventWrite function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwrite> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0，代码 MIT |
| EventWriteEx function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwriteex> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0，代码 MIT |
| About Event Tracing / Event Tracing Sessions | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing> ；<https://learn.microsoft.com/en-us/windows/win32/etw/event-tracing-sessions> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0，代码 MIT |
| VirtualProtect / VirtualQuery / FlushInstructionCache / LoadLibraryW / GetProcAddress | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| EtwTiViewer（ETW-TI 消费与驱动转发） | adanto | <https://github.com/adanto/EtwTiViewer> | commit `0edc7e2a` | MIT（仅链接与机制引用，不复制源码） |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游仓库源码仅以库内相对链接引用，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例 RVA、日志时间戳与字节序列均为虚构或示意。

取得日期：2026-12-22。
