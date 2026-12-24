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

条件：仅在已授权隔离靶场的自有进程执行；`--api` 必须为 `etweventwritefull` 或 `nttraceevent`；补丁写的是当前进程 `ntdll` `.text` 页，改动与 `--restore` 均只对当前进程有效，不修改磁盘系统文件。
检测/噪声：`VirtualProtect` 把 `MEM_IMAGE` 页临时改为 `PAGE_EXECUTE_READWRITE` 再恢复，ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `PROTECTVM` 类事件、用户态 `NtProtectVirtualMemory` 监控与镜像页/磁盘比对可观测；入口 3 字节 `33 C0 C3` 与 `LoadLibraryW("ntdll.dll")` 属于本机操作留痕。未见 Sysmon 10（`ProcessAccess`），因为本程序不跨进程写内存。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS NtTraceEvent与EtwEventWriteFull.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `NtTraceEvent与EtwEventWriteFull.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only NtTraceEvent与EtwEventWriteFull.cpp`）。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `NtTraceEvent与EtwEventWriteFull.cpp`。

### 1. 文件头、x64 编译约束、默认宏与失败载体

本段给出 `NtTraceEvent与EtwEventWriteFull.cpp` 的编译前提、头文件分组、D02 编译期默认宏，以及 3 字节桩、路径/配置上限与 `PatchError`/`fail` 失败载体。x64 编译期断言防止在 x86 上套用 3 字节 `ret` 桩导致栈失衡；后续所有阶段的失败统一由 `fail` 抛出 `rc`(0–4) 与 D02 短码，交由 `main` 写 `fatal` 日志并退出。本段不加载模块也不改写内存。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 1/15 段：文件头、x64 编译约束、默认宏与失败载体
// R-C2X-32：ETW EtwEventWriteFull 与 NtTraceEvent 变体对照实验（仅自有隔离靶场当前进程）
// 源文件：NtTraceEvent与EtwEventWriteFull.cpp（UTF-8 无 BOM）
// 输入：命令行选项 + 可选 cskf.json + CSKF_* 环境变量；备份为十六进制文本。
// 依赖：kernel32.lib、Windows SDK 10.0.22621、MSVC x64；不依赖自定义头文件。
// 输出：stderr JSON Lines（D02 字段）；--selftest 计划输出到 stdout；退出码 0-4。
// 边界：仅当前进程、仅 System32 的 ntdll.dll；不跨进程、不改磁盘系统 DLL、不提供部署步骤。
// 头文件分两组：windows.h/intrin.h 提供 Win32 API、PE 结构定义与 _ReadWriteBarrier 内存屏障；
// 其余标准库分别提供定宽整数、小写转换、snprintf/日志写、getenv/异常、流与字符串/容器。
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
// 以下默认宏对应 D02 占位符 <CONFIG_FILE> 与 <LOG_LEVEL>，仅在命令行、环境变量与 JSON 都未提供时兜底。
// D02 第 2 节编译期默认宏：优先级低于命令行 > CSKF_* 环境变量 > JSON 字段。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 匿名命名空间：内部链接，避免污染全局符号；所有实现仅本翻译单元可见。
namespace {
// 32 位 xor eax,eax 在 x64 上同时清零 RAX 高 32 位，因此完整 RAX=0。
// 对 EtwEventWriteFull 与 NtTraceEvent：0 = NTSTATUS STATUS_SUCCESS；
// 对参考导出 EtwEventWrite：0 = ULONG ERROR_SUCCESS。调用方 NT_SUCCESS(0) 或
// (ret == ERROR_SUCCESS) 均视为写事件成功，与「无会话监听」时的返回值不可区分。
// 签名、参数个数与转发关系均属公开逆向共识或版本相关实现，须按目标构建核对。
// kPatchLen：入口覆盖长度，恰好容纳 xor eax,eax(2 字节) 与 ret(1 字节)。
// kPatchBytes：x64 返回 0 的机器码；32 位 xor eax,eax 同时清零 RAX 高 32 位，故完整 RAX=0。
constexpr size_t kPatchLen = 3;
constexpr uint8_t kPatchBytes[kPatchLen] = { 0x33, 0xC0, 0xC3 };
// kComponent：D02 第 4 节日志固定 component 字段值；kDefaultBackup 是未指定 --backup 时的默认备份路径。
constexpr const char* kComponent = "etwpatch";
constexpr const char* kDefaultBackup = "./etw_api_backup.txt";
constexpr size_t kMaxPathLen = 260;         // D02 第 2.1 节 path 上限
constexpr size_t kMaxConfigBytes = 1048576; // D02 第 2.4 节 JSON 配置 1 MiB 上限

// PatchError：统一失败载体，rc 取 D02 退出码 1..4，err 取第 5.2 节短码，msg 写入日志 msg 字段。
// 失败载体：rc 只取 D02 第 5.1 节的 0-4 分类值（本程序只抛 1-4），err 取第 5.2 节短码。
struct PatchError { int rc; std::string err; std::string msg; };
// fail：抛出 PatchError 中断当前流程；输入 rc/err/msg，[[noreturn]] 无返回值；
// 由 main 的 catch 统一写 fatal 日志并返回 rc，不在此函数内直接调用日志器。
[[noreturn]] void fail(int rc, const std::string& err, const std::string& msg) {
    throw PatchError{ rc, err, msg };
}
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖两个默认宏，默认值只作隔离靶场占位符。
检测/噪声：无独立行为，随主流程（补丁写入 do_patch 与 --restore 恢复 do_restore）触发；本段只有编译期声明与宏，运行时不产生文件、进程或内存事件。

### 2. 日志级别映射、严格 UTF-8 校验与 UTC 毫秒时间戳

本段把 D02 日志级别名映射为数值阈值与回显字符串，校验配置/备份文本的 UTF-8 合法性，并把系统 UTC 时钟格式化为 RFC 3339 毫秒时间戳。级别非法按 `E_ARG`(1) 抛出，UTF-8 非法由调用方归 `E_JSON`/`E_VERIFY`(3)；时间戳函数不依赖本地时区与 locale。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 2/15 段：日志级别映射、严格 UTF-8 校验与 UTC 毫秒时间戳
enum LogLevel { LVL_DEBUG = 0, LVL_INFO = 1, LVL_WARN = 2, LVL_ERROR = 3 };
// parse_level：把级别名字符串映射为 0..3 阈值；输入 s 为合并后的最终级别，返回对应枚举值；
// 无法识别时按 D02 第 3.2 节抛 E_ARG(1)，由 main 写 fatal 并退出 1。
int parse_level(const std::string& s) {
// DEBUG：最低阈值，输出全部事件
    if (s == "DEBUG") return LVL_DEBUG;
// INFO：默认阈值
    if (s == "INFO")  return LVL_INFO;
// WARN：仅告警与错误
    if (s == "WARN")  return LVL_WARN;
// ERROR：仅错误
    if (s == "ERROR") return LVL_ERROR;
    fail(1, "E_ARG", "invalid log_level value"); // 枚举非法按 D02 第 3.2 节退出 1
}
// level_name：把枚举阈值还原为日志级别字符串；输入 0..3，非枚举值回落 INFO，无失败分支。
const char* level_name(int lvl) {
// 三元链映射 0/2/3 为 DEBUG/WARN/ERROR，其余（含 INFO）返回 INFO
    return lvl == LVL_DEBUG ? "DEBUG" : (lvl == LVL_WARN ? "WARN" : (lvl == LVL_ERROR ? "ERROR" : "INFO"));
}
// valid_utf8：严格校验字节串是否为合法 UTF-8；输入 s 为配置文本或备份文本，返回 true 表示全部码点合法；
// 截断序列、过长编码、代理项与 >U+10FFFF 返回 false，调用方归 E_JSON(3) 或 E_VERIFY(3)。
// 严格 UTF-8 校验：拒绝截断、过长编码、代理项与 >U+10FFFF；同时用于配置与备份文本。
bool valid_utf8(const std::string& s) {
// 逐码点扫描下标初始化
    size_t i = 0;
    while (i < s.size()) {
// 取首字节；ASCII 单字节直接前进，无需后续续字节
        uint8_t c = static_cast<uint8_t>(s[i]);
        if (c < 0x80) { ++i; continue; }
// 按首字节前缀确定 2/3/4 字节序列长度，其他前缀记 n=0
        size_t n = (c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : ((c & 0xF8) == 0xF0 ? 4 : 0));
// 序列长度非法或剩余字节不足即判定截断
        if (n == 0 || i + n > s.size()) return false;
// 取首字节有效位，为拼装完整码点做准备
        uint32_t cp = c & (n == 2 ? 0x1Fu : (n == 3 ? 0x0Fu : 0x07u));
// 逐个校验并拼入续字节
        for (size_t k = 1; k < n; ++k) {
// 读取第 k 个续字节
            uint8_t cc = static_cast<uint8_t>(s[i + k]);
// 续字节必须形如 10xxxxxx
            if ((cc & 0xC0) != 0x80) return false;
// 低 6 位并入码点
            cp = (cp << 6) | (cc & 0x3Fu);
        }
// 拒绝过长编码（overlong）：多字节序列不得表示更小的码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000)) return false;
// 拒绝超过 Unicode 上限 U+10FFFF 与 UTF-16 代理区码点
        if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
// 前移一个完整码点的字节数
        i += n;
    }
// 全部字节合法
    return true;
}
// utc_now_rfc3339_ms：把系统 UTC 时间格式化为 RFC 3339 UTC 毫秒串；输入为系统时钟，
// 返回 YYYY-MM-DDTHH:MM:SS.mmmZ；不依赖本地时区与 locale，无失败分支。
// FILETIME（1601-01-01 起的 100 ns 刻度）→ RFC 3339 UTC 毫秒；不依赖本地时区与 locale。
std::string utc_now_rfc3339_ms() {
// 接收 FILETIME（1601-01-01 起的 100 ns 刻度）
    FILETIME ft{};
    GetSystemTimeAsFileTime(&ft);
// 转为 1970 年起的毫秒，并扣除 1601→1970 的毫秒差
    uint64_t ms = ((static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime) / 10000ULL
                  - 11644473600000ULL; // 1601 → 1970 的毫秒差
// 拆出距 epoch 的天数与当天剩余毫秒
    int64_t d = static_cast<int64_t>(ms / 86400000ULL);
    uint64_t r = ms % 86400000ULL;
// 把当天毫秒拆成时、分
    int hh = static_cast<int>(r / 3600000ULL), mm = static_cast<int>((r % 3600000ULL) / 60000ULL);
// 把剩余毫秒拆成秒与毫秒
    int ss = static_cast<int>((r % 60000ULL) / 1000ULL), msec = static_cast<int>(r % 1000ULL);
    // civil_from_days（Howard Hinnant 算法）：天数 → 公历年月日
// civil_from_days（Howard Hinnant 算法）：天数 → 公历年月日
    int64_t z = d + 719468, era = (z >= 0 ? z : z - 146096) / 146097;
// 计算 400 年纪元编号与纪元内天数（0..146096）
    unsigned doe = static_cast<unsigned>(z - era * 146097);
// 由纪元内天数反推纪元内年份 yoe
    unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
// 加上纪元偏移得到完整年份
    int64_t y = static_cast<int64_t>(yoe) + era * 400;
// 由年内天数反推月序 mp（0..11）
    unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
// 反推日与月；1-2 月归上一年
    unsigned dd = doy - (153 * mp + 2) / 5 + 1, mo = mp + (mp < 10 ? 3 : -9);
// 1-2 月属于上一公历年，年份加 1
    y += (mo <= 2);
// 格式化输出缓冲
    char b[40];
// 按 D02 第 4 节输出带 Z 的毫秒格式，年月日两位补零
    std::snprintf(b, sizeof(b), "%04lld-%02u-%02uT%02d:%02d:%02d.%03dZ",
                  static_cast<long long>(y), mo, dd, hh, mm, ss, msec);
    return b;
}
```
条件：见卡头前提；本段为纯内存计算与系统时钟读取，无额外系统前提。
检测/噪声：无独立行为，随主流程（四层配置合并与日志输出）触发；不产生文件、进程或内存事件。

### 3. JSON 字符串转义、Logger 与 Options 结构

本段实现 RFC 8259 字符串转义与 `Logger::emit` 的 `stderr` JSON Lines 输出，并定义保存命令行原始选项的 `Options`。`emit` 按 `threshold` 过滤事件、按 D02 第 4 节输出固定字段及可选 `err`/`bytes`，写失败不改变程序流程；消息只记 RVA 与字节数。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 3/15 段：JSON 字符串转义、Logger 与 Options 结构
// json_escape：按 RFC 8259 转义 JSON 字符串内容（不含外层引号）；输入任意字节串，返回转义后文本；
// 引号/反斜杠/控制字符按规则转义，其余可打印字节与 UTF-8 多字节序列原样保留。
std::string json_escape(const std::string& s) {
// 初始化输出串
    std::string o;
// 按无符号字节遍历，避免高位字节符号扩展
    for (unsigned char c : s) {
// 双引号前加反斜杠转义
        if (c == '"') o += "\\\"";
// 反斜杠自身需要转义
        else if (c == '\\') o += "\\\\";
// 退格与换页控制字符
        else if (c == '\b') o += "\\b";
        else if (c == '\f') o += "\\f";
// 换行、回车与制表符使用短转义
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
// 其余 C0 控制字符转成 \u00xx
        else if (c < 0x20) { char t[8]; std::snprintf(t, sizeof(t), "\\u%04x", c); o += t; }
// 可打印 ASCII 与 UTF-8 多字节原样保留
        else o += static_cast<char>(c);
    }
    return o;
}
// D02 第 4 节固定字段每行必出；可选字段不适用时省略，不写 null 占位。
// 消息只记 RVA 与字节数，不记绝对地址、凭据与载荷内容。
// Logger：D02 第 4 节 stderr 上的 JSON Lines 输出器；threshold 保存当前日志过滤阈值。
struct Logger {
    int threshold = LVL_INFO;
// Logger::emit：输出一行 JSON Lines；输入 lvl/event/rc/msg 与可选 err/bytes，无返回值；
// 低于 threshold 时直接丢弃；stderr 写失败不改变退出码与流程。
    void emit(int lvl, const char* event, int rc, const std::string& msg,
              const std::string& err = "", int bytes = -1) const {
// 级别过滤：低于阈值的事件不写 stderr
        if (lvl < threshold) return;
// 用 ostringstream 拼装单行 JSON，避免多次 fwrite
        std::ostringstream os;
// 固定字段依次输出 ts、level、component、event、session_id、task_id、rc、msg
        os << "{\"ts\":\"" << utc_now_rfc3339_ms() << "\",\"level\":\"" << level_name(lvl)
           << "\",\"component\":\"" << kComponent << "\",\"event\":\"" << event
           << "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" << rc
           << ",\"msg\":\"" << json_escape(msg) << "\"";
// 可选 err：非空才输出，同样做 JSON 转义
        if (!err.empty()) os << ",\"err\":\"" << json_escape(err) << "\"";
// 可选 bytes：非负才输出，表示写入/读取的字节数
        if (bytes >= 0) os << ",\"bytes\":" << bytes;
// 补右花括号与换行，保证一行一条完整 JSON
        os << "}\n";
// 写 stderr；写失败不影响退出码
        std::fputs(os.str().c_str(), stderr);
// 立即刷新，便于重定向时实时落盘
        std::fflush(stderr);
    }
};
// Options：命令行解析后的原始选项；config/log_level 为空表示未由命令行显式提供，
// backup 默认为 ./etw_api_backup.txt，三个布尔位对应 selftest/restore/help 模式开关。
struct Options {
    std::string config, log_level, api, backup = kDefaultBackup;
    bool selftest = false, restore = false, help = false;
};
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；重定向到文件时文件创建与写入由调用方 shell 触发，日志只含模块 RVA、级别、错误码与字节数，不含绝对地址、凭据与载荷内容。

### 4. 用法打印、路径校验、命令行解析与环境变量读取

本段打印 `--help` 用法，按 D02 path 约束校验配置与备份路径，单遍解析命令行参数（含 `need` lambda 处理缺值），并提供环境变量非空回退辅助函数。未知选项、缺值、路径非法或 `--log-level` 非枚举均按 `E_ARG`(1) 抛出；`--api` 的必填与取值校验延后到 `main`。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 4/15 段：用法打印、路径校验、命令行解析与环境变量读取
// print_usage：向 stdout 打印用法与选项边界；无输入、无返回值，不改变程序状态，--help 分支调用后退出 0。
void print_usage() {
// 用法文本列出必填 --api、模式开关与 D02 路径/级别上限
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
// check_path：校验路径非空、≤260 字符且为合法 UTF-8；输入路径与字段标签（用于错误文本），无返回值；
// 不符时按 E_ARG(1) 抛出，由 main 写 fatal 并退出 1。
void check_path(const std::string& p, const char* label) {
// 三项约束一次检查；错误文本只带标签与原因，不打印路径原文
    if (p.empty() || p.size() > kMaxPathLen || !valid_utf8(p)) {
        fail(1, "E_ARG", std::string(label) + " path empty, invalid UTF-8 or longer than 260 chars");
    }
}
// parse_args：单遍扫描 argv 并填充 Options；输入 argc/argv，返回 Options；
// 未知参数、选项缺值、路径非法或日志级别非枚举按 E_ARG(1) 抛出；--api 的必填与取值延后到 main 校验。
Options parse_args(int argc, char** argv) {
// 默认值：backup 已初始化为 kDefaultBackup，其余字符串为空
    Options o;
// 从程序名之后逐个解析参数
    for (int i = 1; i < argc; ++i) {
// 拷贝当前参数便于字符串比较与错误文本拼接
        std::string a = argv[i];
// need lambda：按引用捕获循环下标 i，取下一个 argv 作为选项值；
// 缺值时按 E_ARG(1) 抛出，成功时前移 i 使循环跳过已消费值。
        auto need = [&](const char* flag) -> std::string {
            if (i + 1 >= argc) fail(1, "E_ARG", std::string("missing value for ") + flag);
            return argv[++i];
        };
// 带值选项依次写入对应字段；--config/--log-level/--backup 的取值校验放在本循环之后
        if (a == "--api") o.api = need("--api");
        else if (a == "--config") o.config = need("--config");
        else if (a == "--log-level") o.log_level = need("--log-level");
        else if (a == "--backup") o.backup = need("--backup");
// 开关选项仅置位，模式互斥与分派顺序由 main 决定（selftest > restore > patch）
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--restore") o.restore = true;
        else if (a == "--help") o.help = true;
// 未登记的参数一律拒绝，避免拼写错误被静默忽略
        else fail(1, "E_ARG", "unknown argument");
    }
// 显式 --config 必须满足 D02 path 约束；命令行未提供时由 main 校验合并后的配置路径
    if (!o.config.empty()) check_path(o.config, "--config");
// --backup 始终需要有效路径（含默认值）
    check_path(o.backup, "--backup");
// 提前校验命令行 --log-level 枚举，非法按 E_ARG(1) 退出
    if (!o.log_level.empty()) (void)parse_level(o.log_level);
    return o;
}
// env_or：读取环境变量，空串或未设置时回退到编译期默认宏；输入变量名与回退值，
// 返回非空字符串内容，不修改环境。
std::string env_or(const char* name, const char* fallback) {
// 读取当前进程环境变量
    const char* v = std::getenv(name);
// 空串按未设置处理，避免空路径覆盖默认值
    return (v && *v) ? std::string(v) : std::string(fallback);
}
```
条件：见卡头前提；本段另需命令行按 `main(int, char**)` 传入，路径参数在 ANSI 代码页下可用。
检测/噪声：无独立行为，随主流程（参数解析与四层配置合并）触发；本段不加载模块、不改内存，不产生系统遥测事件。

### 5. 最小 JSON 解析器：结构、空白、UTF-8 编码与字符串解码

本段实现 `JsonObjectParser` 的骨架与字符串解码：`u8` 把码点编码回 UTF-8，`hex4` 读取 `\uXXXX`，`str` 处理转义与代理对并拒绝非法控制字符。所有语法问题由 `bad` 按 `E_JSON`(3) 抛出；输入为已经过 UTF-8 校验的配置文本，本段不产生字段表。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 5/15 段：最小 JSON 解析器：结构、空白、UTF-8 编码与字符串解码
// 最小 JSON 解析器：拒绝 BOM、重复键、非法转义、尾随内容；顶层须为对象。
// 记录每个顶层字段类型：0=null,1=bool,2=number,3=string,4=array,5=object。
// JsonObjectParser：单遍递归下降的 RFC 8259 子集解析器；持有输入文本引用，不要复制大配置；
// fields 保存顶层字段的类型码（0=null,1=bool,2=number,3=string,4=array,5=object）与字符串值。
struct JsonObjectParser {
// 输入文本引用与当前解析位置；fields 按 map 键字典序存储
    const std::string& s;
    size_t i = 0;
    std::map<std::string, std::pair<int, std::string>> fields;
// 构造时只保存引用，调用方须保证文本存活至解析结束
    explicit JsonObjectParser(const std::string& t) : s(t) {}
// bad：记录首个语法错误原因并按 E_JSON(3) 抛出；输入原因文本，[[noreturn]] 无返回值。
    [[noreturn]] void bad(const char* w) const { fail(3, "E_JSON", std::string("invalid JSON: ") + w); }
// ws：跳过 JSON 允许的空格、制表、回车与换行四种空白，不改变其他字符。
    void ws() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; }
// u8：把单个合法 Unicode 码点按 UTF-8 规则追加到 o；输入码点由 str() 的 \u 解码与代理对合并约束；无返回值。
    static void u8(std::string& o, uint32_t cp) {
// 1 字节：ASCII 码点原样写入
        if (cp < 0x80) o += static_cast<char>(cp);
// 2 字节：0xC0 起始位加 1 个 0x80 续字节
        else if (cp < 0x800) { o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); }
// 3 字节：BMP 非 ASCII 码点，位分摊到 2 个续字节
        else if (cp < 0x10000) {
            o += static_cast<char>(0xE0 | (cp >> 12)); o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F));
// 4 字节：补充平面码点（代理对已合并为单个码点）
        } else {
            o += static_cast<char>(0xF0 | (cp >> 18)); o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }
// hex4：从当前位置读取 4 位十六进制数字并返回码元；成功时前移 4 位；
// 剩余不足或遇非法字符由 bad 按 E_JSON(3) 抛出。
    uint32_t hex4() {
// 累加 4 个 4 位值
        uint32_t v = 0;
// 逐位读取 4 个十六进制字符
        for (int k = 0; k < 4; ++k) {
// 剩余字符不足 4 位视为截断的 \u 转义
            if (i >= s.size()) bad("truncated \\u escape");
// 取字符并左移 4 位准备并入
            char c = s[i++]; v <<= 4;
// 数字 0-9
            if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
// 小写 a-f 映射为 10-15
            else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
// 大写 A-F 映射为 10-15
            else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
// 其他字符非法，按 E_JSON(3) 抛出
            else bad("invalid \\u escape");
        }
        return v;
    }
// str：解析 JSON 字符串并返回解码后的 UTF-8 文本；输入当前位置应为起始双引号；
// 未闭合、未转义控制字符、非法转义、孤立代理项或缺失低代理均由 bad 按 E_JSON(3) 抛出。
    std::string str() {
// 起始必须是双引号
        if (i >= s.size() || s[i++] != '"') bad("expected string");
// 清空输出缓冲
        std::string o;
// 逐字节扫描到闭合引号或文本耗尽
        while (i < s.size()) {
// 取当前字节并前移解析位置
            unsigned char c = static_cast<unsigned char>(s[i++]);
// 未转义双引号结束字符串
            if (c == '"') return o;
// 未转义 C0 控制字符非法
            if (c < 0x20) bad("control character in string");
// 普通字节（含 UTF-8 多字节序列）原样写入
            if (c != '\\') { o += static_cast<char>(c); continue; }
// 反斜杠后必须还有转义字符
            if (i >= s.size()) bad("truncated escape");
// 读取转义类型字符
            char e = s[i++];
// \uXXXX 需单独处理代理对与 UTF-8 编码
            if (e == 'u') {
// 读取 4 位十六进制码元
                uint32_t cp = hex4();
// 高代理码元必须紧跟 \uDC00..\uDFFF 低代理
                if (cp >= 0xD800 && cp <= 0xDBFF) {
// 检查低位代理的 \u 前缀是否完整
                    if (i + 2 > s.size() || s[i] != '\\' || s[i + 1] != 'u') bad("unpaired high surrogate");
// 跳过 \u 并读取低代理码元
                    i += 2; uint32_t lo = hex4();
// 低代理必须在 DC00..DFFF 范围内
                    if (lo < 0xDC00 || lo > 0xDFFF) bad("invalid low surrogate");
// 合并为补充平面码点：0x10000 + ((高-0xD800)<<10) + (低-0xDC00)
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
// 孤立低代理非法
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) bad("unpaired low surrogate");
// 编码为 UTF-8 追加并继续扫描下一字节
                u8(o, cp); continue;
            }
// 简单单字符转义映射：引号、反斜杠、斜杠、退格、换页、换行、回车、制表符
            const char* m = (e == '"') ? "\"" : (e == '\\') ? "\\" : (e == '/') ? "/" :
                            (e == 'b') ? "\b" : (e == 'f') ? "\f" : (e == 'n') ? "\n" :
                            (e == 'r') ? "\r" : (e == 't') ? "\t" : nullptr;
// 未知转义字符非法
            if (!m) bad("invalid escape");
// 追加解码后的单字符
            o += m;
        }
// 文本耗尽仍未遇到闭合引号
        bad("unterminated string");
    }
```
条件：见卡头前提；本段另需输入文本已由调用方限制在 1 MiB 内，且解析器持有文本引用期间文本保持有效。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；纯内存解析，不产生文件、进程或内存事件。

### 6. JSON 值递归校验与顶层对象解析

本段递归校验任意 JSON 值并解析顶层对象、填充字段表。`value` 限制嵌套深度 64 并拒绝非法字面量/数字词法，`root` 先拒绝 BOM 与非法 UTF-8 再检查重复键与尾随内容；所有字段类型只记录不判业务类型，交由 `main` 按 D02 处理。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 6/15 段：JSON 值递归校验与顶层对象解析
// value：递归校验一个 JSON 值（字符串/对象/数组/字面量/数字）；输入嵌套深度 d，无返回值；
// 容器递归校验且深度上限 64；任何语法错误由 bad 按 E_JSON(3) 抛出。
    void value(int d) {
// 深度上限 64 防止恶意嵌套导致栈溢出
        if (d > 64) bad("nesting too deep");
// 跳过值前空白
        ws();
// 文本耗尽说明值缺失
        if (i >= s.size()) bad("unexpected end");
// 按首字符分派值类型
        char c = s[i];
// 字符串值只做语法校验；顶层字段文本在 root() 中单独记录
        if (c == '"') { (void)str(); return; }
// 对象或数组：需匹配对应的闭合符
        if (c == '{' || c == '[') {
// 按起始符选择闭合符
            char cl = (c == '{') ? '}' : ']';
// 消费起始符并跳过空白
            ++i; ws();
// 空容器直接合法返回
            if (i < s.size() && s[i] == cl) { ++i; return; }
// 非空容器逐元素或逐字段扫描
            while (true) {
// 跳过分隔符后的空白
                ws();
// 对象元素为字符串键、冒号、值；数组元素只有值
                if (c == '{') { (void)str(); ws(); if (i >= s.size() || s[i++] != ':') bad("expected colon"); }
// 递归校验元素值
                value(d + 1); ws();
// 未遇到闭合符前文本耗尽
                if (i >= s.size()) bad("unterminated container");
// 读取元素后的分隔符
                char sep = s[i++];
// 闭合符结束容器
                if (sep == cl) return;
// 只接受逗号继续读取下一元素
                if (sep != ',') bad("expected comma or close");
            }
        }
// true/false/null 字面量按首字符选择
        const char* lit = (c == 't') ? "true" : (c == 'f') ? "false" : (c == 'n') ? "null" : nullptr;
// 字面量必须完整匹配并前移对应长度
        if (lit) { size_t n = std::strlen(lit); if (s.compare(i, n, lit) != 0) bad("invalid literal"); i += n; return; }
// 数字词法：可选负号、整数、可选小数与可选指数
        if (c == '-' || (c >= '0' && c <= '9')) {
// 可选负号
            if (s[i] == '-') ++i;
// digit lambda：检查当前字符是否为十进制数字
            auto digit = [&]() { return i < s.size() && std::isdigit(static_cast<unsigned char>(s[i])); };
// 整数部分至少有一个数字
            if (!digit()) bad("invalid number");
// 跳过整数部分数字
            while (digit()) ++i;
// 可选小数部分：小数点后至少一个数字
            if (i < s.size() && s[i] == '.') { ++i; if (!digit()) bad("invalid fraction"); while (digit()) ++i; }
// 可选指数部分
            if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
// 指数符号可选
                ++i; if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
// 指数后至少一个数字
                if (!digit()) bad("invalid exponent");
// 跳过指数数字
                while (digit()) ++i;
            }
            return;
        }
// 其他首字符均按非法值拒绝
        bad("unexpected token");
    }
// root：解析并校验顶层 JSON 对象并填充 fields；输入为构造时保存的文本，无返回值；
// 先拒 BOM 与非法 UTF-8，再检查顶层对象、重复键与尾随内容；错误由 bad 按 E_JSON(3) 抛出。
    void root() {
// 拒绝 UTF-8 BOM（EF BB BF）
        if (s.size() >= 3 && static_cast<uint8_t>(s[0]) == 0xEF &&
            static_cast<uint8_t>(s[1]) == 0xBB && static_cast<uint8_t>(s[2]) == 0xBF) bad("UTF-8 BOM");
// 拒绝非法 UTF-8 字节序列
        if (!valid_utf8(s)) bad("invalid UTF-8");
// 顶层必须是对象
        ws(); if (i >= s.size() || s[i] != '{') bad("top-level is not an object");
// 消费左花括号，初始化重复键集合并跳过空白
        ++i; std::set<std::string> seen; ws();
// 空对象合法，但对象后只允许空白
        if (i < s.size() && s[i] == '}') { ++i; ws(); if (i != s.size()) bad("trailing content"); return; }
// 非空对象逐字段读取
        while (true) {
// 读取键名并解码转义
            ws(); std::string k = str();
// 重复键按 E_JSON 拒绝
            if (!seen.insert(k).second) bad("duplicate key");
// 键后必须是冒号
            ws(); if (i >= s.size() || s[i++] != ':') bad("expected colon");
// 冒号后必须有值
            ws(); if (i >= s.size()) bad("unexpected end");
// 按首字符判定字段类型码：3=字符串、5=对象、4=数组、1=布尔、0=null、2=数字
            int type = 0; std::string sv; char c = s[i];
            if (c == '"') { type = 3; sv = str(); }
// 容器值只做语法校验，用类型码区分对象(5)与数组(4)
            else if (c == '{' || c == '[') { type = (c == '{') ? 5 : 4; value(1); }
// true/false 记为布尔(1)
            else if (c == 't' || c == 'f') { type = 1; value(1); }
// null 保持类型码 0
            else if (c == 'n') { value(1); }
// 数字保持类型码 2；本卡字段均要求字符串，数值字段在合并阶段判类型不符
            else { type = 2; value(1); }
// 写入字段表并跳过值后空白
            fields[k] = std::make_pair(type, sv); ws();
// 值后必须有分隔符或闭合符
            if (i >= s.size()) bad("unterminated object");
// 逗号继续、右花括号结束，其余分隔符非法
            char sep = s[i++]; if (sep == '}') break; if (sep != ',') bad("expected comma or close");
        }
// 对象结束后只允许空白，其余视为尾随内容
        ws(); if (i != s.size()) bad("trailing content");
    }
};
```
条件：见卡头前提；本段另需输入文本已由 `read_file_bytes` 限制在 1 MiB 内，`root` 要求顶层为对象。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；内存解析不产生文件或进程事件。

### 7. 安全文件读写、UTF-8 宽字符转换与 RVA 映射

本段提供 `FILE_SHARE_*` 共享读写删的文件读取（上限 64 MiB）、以 `CREATE_NEW` 写备份、UTF-8 到 UTF-16 路径转换，以及 PE 节表 RVA 到磁盘/内存偏移的映射。文件打开失败保留 `GetLastError` 供调用方区分 `E_ARG`/`E_JSON`/`E_PERM`，RVA 映射失败返回 0 由调用方归 `E_VERIFY`(3)。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 7/15 段：安全文件读写、UTF-8 宽字符转换与 RVA 映射
// 读取文件：FILE_SHARE_* 允许读取正在被映射的 System32 ntdll.dll；上限 64 MiB。
// read_file_bytes：把文件全部字节读入 out；输入宽字符路径，输出 Win32 错误码 win_err，
// 返回 true 表示读取成功且实读长度等于文件大小；超限、打不开或短读返回 false。
bool read_file_bytes(const std::wstring& path, std::vector<uint8_t>& out, DWORD& win_err) {
// FILE_SHARE_READ|WRITE|DELETE 允许读取正在被映射的 System32 ntdll.dll
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打开失败保留 Win32 错误码供调用方区分不存在与拒绝访问
    if (h == INVALID_HANDLE_VALUE) { win_err = GetLastError(); return false; }
// 接收文件大小
    LARGE_INTEGER sz{};
// 拒绝负大小与超过 64 MiB 的文件（1LL<<26）
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > (1LL << 26)) {
// 失败前关闭句柄，避免句柄泄漏
        win_err = GetLastError(); CloseHandle(h); return false;
    }
// 按文件大小分配输出缓冲
    out.resize(static_cast<size_t>(sz.QuadPart));
// 实际读取字节数
    DWORD done = 0;
// 空文件视为合法读取（后续解析会拒绝），非空则单次读满
    BOOL ok = out.empty() ? TRUE : ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &done, nullptr);
// 成功置 ERROR_SUCCESS，失败保留 GetLastError
    win_err = ok ? ERROR_SUCCESS : GetLastError();
// 关闭文件句柄
    CloseHandle(h);
// 返回值要求读调用成功且实际字节数等于缓冲长度
    return ok && done == out.size();
}
// CREATE_NEW：备份模式不覆盖已有文件，防止冲掉其它 API 或既有产品的备份。
// write_file_new：以 CREATE_NEW 写入文本备份；输入宽字符路径与文本，输出 win_err，返回 true 表示完整写入；
// 文件已存在时 win_err=ERROR_FILE_EXISTS 归 E_VERIFY(3)，拒绝访问归 E_PERM(4)。
bool write_file_new(const std::wstring& path, const std::string& text, DWORD& win_err) {
// 只新建文件不覆盖，FILE_SHARE_READ 允许事后读取备份
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                           CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打开失败保留错误码（含 ERROR_FILE_EXISTS 与 ERROR_ACCESS_DENIED）
    if (h == INVALID_HANDLE_VALUE) { win_err = GetLastError(); return false; }
// 实际写入字节数
    DWORD done = 0;
// 空文本直接视为完成，非空则单次写满
    BOOL ok = text.empty() ? TRUE : WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &done, nullptr);
// 成功置 ERROR_SUCCESS，失败保留 GetLastError
    win_err = ok ? ERROR_SUCCESS : GetLastError();
// 关闭句柄确保备份落盘
    CloseHandle(h);
// 返回值要求写调用成功且实际字节数等于文本长度
    return ok && done == text.size();
}
// utf8_to_wide：把已校验的 UTF-8 路径转为 Win32 宽字符路径；输入 UTF-8 串，返回 wstring；
// 空串返回空 wstring；MB_ERR_INVALID_CHARS 下转换失败按 E_ARG(1) 抛出。
std::wstring utf8_to_wide(const std::string& s) {
// 空串直通
    if (s.empty()) return std::wstring();
// 第一次调用仅查询所需 wchar_t 数量
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
// 非法 UTF-8 按 E_ARG(1) 拒绝
    if (n <= 0) fail(1, "E_ARG", "path is not valid UTF-8");
// 按查询长度分配宽字符缓冲
    std::wstring w(static_cast<size_t>(n), L'\0');
// 第二次调用写入宽字符；失败同样按 E_ARG(1) 拒绝
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n) <= 0)
        fail(1, "E_ARG", "path conversion failed");
// 返回转换结果
    return w;
}
// RVA → 磁盘文件偏移（mapped=false）或内存映像内偏移（mapped=true）；need 做边界检查。
// rva_to_offset：把 RVA 映射到磁盘文件偏移（mapped=false）或内存映像偏移（mapped=true）；
// 输入数据缓冲/长度/RVA/所需字节数 need/映射标志，返回偏移或 0 表示失败，调用方据此判 E_VERIFY(3)。
uint32_t rva_to_offset(const uint8_t* data, size_t len, uint32_t rva, size_t need, bool mapped) {
// DOS 头长度不足直接返回 0
    if (len < sizeof(IMAGE_DOS_HEADER)) return 0;
// 按 DOS 头结构解释前 64 字节
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
// MZ 签名检查
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return 0;
// e_lfanew 指向 NT 头
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);
// NT 头（签名+COFF+可选头）不得越出缓冲区
    if (nt_off > len || len - nt_off < sizeof(IMAGE_NT_HEADERS64)) return 0;
// 按 PE32+ NT 头结构解释
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + nt_off);
// 校验 PE 签名、AMD64 机器码与可选头长度
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64)) return 0;
// 读取 SizeOfImage 供已映射模式的边界检查
    uint32_t img_size = nt->OptionalHeader.SizeOfImage;
// 已映射模式要求 RVA+need 落在 SizeOfImage 内且缓冲覆盖整个映像
    if (mapped && (static_cast<uint64_t>(rva) + need > img_size || img_size > len)) return 0;
// 节表紧随可选头末尾
    const auto* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(
        reinterpret_cast<const uint8_t*>(&nt->OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader);
// 节表整体不得越出缓冲区
    if (static_cast<size_t>(nt->FileHeader.NumberOfSections) * sizeof(IMAGE_SECTION_HEADER) > len) return 0;
// 逐节查找覆盖目标 RVA 与 need 字节的节
    for (WORD k = 0; k < nt->FileHeader.NumberOfSections; ++k, ++sec) {
// 节跨度取 VirtualSize 与 SizeOfRawData 的较大者
        uint32_t span = std::max(sec->Misc.VirtualSize, sec->SizeOfRawData);
// 判断目标 RVA 与 need 字节是否落在本节范围内
        if (rva >= sec->VirtualAddress &&
            static_cast<uint64_t>(rva) + need <= static_cast<uint64_t>(sec->VirtualAddress) + span) {
// 已映射映像中节数据位于 ImageBase+VirtualAddress，RVA 即映像内偏移
            if (mapped) return rva; // 已映射映像中节数据位于 ImageBase + VirtualAddress
// 磁盘文件中偏移 = PointerToRawData + 节内偏移
            uint64_t off = static_cast<uint64_t>(sec->PointerToRawData) + (rva - sec->VirtualAddress);
// 校验磁盘文件覆盖所需字节，不足返回 0
            return (off + need <= len) ? static_cast<uint32_t>(off) : 0;
        }
    }
// 未命中任何节返回 0
    return 0;
}
```
条件：见卡头前提；本段另需目标路径可访问；读磁盘 System32 `ntdll.dll` 依赖共享读允许映射文件被打开。
检测/噪声：读取配置与磁盘 `ntdll.dll` 属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；备份以 CREATE_NEW 创建文件，属本机操作留痕，不产生进程或网络事件。

### 8. PE 导出表入口字节解析与 API 规格映射

本段按导出名从 PE 映像（磁盘或内存）定位函数入口并读取前 3 字节，逐项校验 MZ/PE32+/导出目录/序号表，且拒绝落在导出目录内的 forwarder 导出；随后把大小写不敏感的 `--api` 参数映射为规范 `ApiSpec`。导出表解析失败由 `why` 给出原因，调用方按 `E_VERIFY`(3) 或 `E_NOT_FOUND`(1) 处理。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 8/15 段：PE 导出表入口字节解析与 API 规格映射
// 从 PE 导出表读目标函数入口 kPatchLen 字节；forwarder 导出（落在导出目录内）拒绝。
// pe_export_entry：按导出名从 PE 映像读取目标函数入口前 kPatchLen 字节；输入 data/len/name/mapped，
// 输出 out/func_rva/why，返回 true 表示找到且非 forwarder；失败时 why 存原因由调用方归 E_VERIFY(3)。
bool pe_export_entry(const uint8_t* data, size_t len, const char* name, bool mapped,
                     uint8_t out[kPatchLen], uint32_t& func_rva, std::string& why) {
// 导出目录 RVA 与大小
    uint32_t dir_off = 0;
// 最小 DOS 头长度检查
    if (len < sizeof(IMAGE_DOS_HEADER)) { why = "not a PE image"; return false; }
// 按 DOS 头解释
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
// MZ 签名检查
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ"; return false; }
// e_lfanew 定位 NT 头
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);
// NT 头不得截断
    if (nt_off > len || len - nt_off < sizeof(IMAGE_NT_HEADERS64)) { why = "truncated NT header"; return false; }
// 按 PE32+ NT 头解释
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + nt_off);
// 校验 PE 签名与 AMD64 机器码
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) {
        why = "not PE32+ x64"; return false;
    }
// 取导出数据目录（索引 0）
    const IMAGE_DATA_DIRECTORY& exp = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
// 无导出目录直接失败
    if (exp.VirtualAddress == 0 || exp.Size == 0) { why = "no export directory"; return false; }
// 将导出目录 RVA 转为磁盘或内存偏移
    dir_off = rva_to_offset(data, len, exp.VirtualAddress, sizeof(IMAGE_EXPORT_DIRECTORY), mapped);
// 导出目录不可映射
    if (dir_off == 0) { why = "export directory unmapped"; return false; }
// 按 IMAGE_EXPORT_DIRECTORY 解释
    const auto* ed = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(data + dir_off);
// 名字表、名字序号表、函数地址表分别映射为偏移
    uint32_t names_off = rva_to_offset(data, len, ed->AddressOfNames, sizeof(uint32_t), mapped);
    uint32_t ords_off = rva_to_offset(data, len, ed->AddressOfNameOrdinals, sizeof(uint16_t), mapped);
    uint32_t funcs_off = rva_to_offset(data, len, ed->AddressOfFunctions, sizeof(uint32_t), mapped);
// 任一导出数组不可映射即拒绝
    if (names_off == 0 || ords_off == 0 || funcs_off == 0) { why = "export arrays unmapped"; return false; }
// 按名字表逐项比较
    for (uint32_t k = 0; k < ed->NumberOfNames; ++k) {
// 名字字符串 RVA 映射为偏移
        uint32_t name_off = rva_to_offset(data, len, reinterpret_cast<const uint32_t*>(data + names_off)[k], 1, mapped);
// 名字不可映射时跳过该项
        if (name_off == 0) continue;
// 指向候选名字字符串
        const char* cand = reinterpret_cast<const char*>(data + name_off);
// 限制在缓冲区内求字符串长度
        size_t max_len = len - name_off, nlen = 0;
// 扫描 NUL 结尾
        while (nlen < max_len && cand[nlen] != '\0') ++nlen;
// 精确匹配导出名（长度与字节内容均相同）
        if (nlen != std::strlen(name) || std::memcmp(cand, name, nlen) != 0) continue;
// 由名字序号表取出函数序号
        uint16_t ord = reinterpret_cast<const uint16_t*>(data + ords_off)[k];
// 序号越界拒绝
        if (ord >= ed->NumberOfFunctions) { why = "ordinal out of range"; return false; }
// 由函数地址表取出导出 RVA
        func_rva = reinterpret_cast<const uint32_t*>(data + funcs_off)[ord];
// 空槽位拒绝
        if (func_rva == 0) { why = "empty export slot"; return false; }
// 导出 RVA 落在导出目录内说明是 forwarder（GetProcAddress 会跟随到其他模块）
        if (func_rva >= exp.VirtualAddress && func_rva < exp.VirtualAddress + exp.Size) {
            why = "export is a forwarder"; return false;
        }
// 将函数入口前 kPatchLen 字节映射为偏移
        uint32_t fn_off = rva_to_offset(data, len, func_rva, kPatchLen, mapped);
// 入口不在已映射节内
        if (fn_off == 0) { why = "function RVA unmapped"; return false; }
// 拷贝入口原字节供磁盘对照或恢复重算
        std::memcpy(out, data + fn_off, kPatchLen);
// 命中并返回成功
        return true;
    }
// 遍历完名字表仍未命中
    why = "export name not found";
// 返回失败
    return false;
}
// ApiSpec：目标 API 的规范导出名、显示名与返回码语义，供 --selftest 计划输出与日志使用。
struct ApiSpec { const char* name; const char* display; const char* returns; };
// api_spec：把大小写不敏感的 --api 取值映射为 ApiSpec；输入用户字符串，返回规范规格；
// 非 etweventwritefull/nttraceevent 按 E_ARG(1) 抛出。
ApiSpec api_spec(const std::string& api) {
// 转小写副本用于比较
    std::string lower = api;
// 按无符号字符调用 tolower，避免高位字符未定义行为
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
// 两个允许目标的成功码在数值上均为 0（NTSTATUS STATUS_SUCCESS）
    if (lower == "etweventwritefull") return { "EtwEventWriteFull", "ntdll!EtwEventWriteFull", "NTSTATUS STATUS_SUCCESS(0)" };
    if (lower == "nttraceevent") return { "NtTraceEvent", "ntdll!NtTraceEvent", "NTSTATUS STATUS_SUCCESS(0)" };
// 非法取值按 E_ARG(1) 退出，不加载模块
    fail(1, "E_ARG", "--api must be etweventwritefull or nttraceevent");
}
```
条件：见卡头前提；本段另需输入缓冲区为 AMD64 PE32+ 映像，且入口 3 字节落在某个节的可映射范围内。
检测/噪声：无独立行为，随主流程（磁盘原字节对照 do_patch、无备份重算 do_restore、只读自检 do_selftest）触发；纯内存解析，不产生系统遥测事件。

### 9. 目标模块加载、System32 校验与磁盘原字节重算

本段加载 `ntdll.dll` 并动态解析目标导出，校验模块路径必须等于 System32 下的 `ntdll.dll`、内存 PE 头合法且解析地址落在 `ntdll` 映像内（拒绝 forwarder/hook）；另提供从磁盘 System32 `ntdll.dll` 重算原字节与 RVA 的辅助函数。导出缺失按 `E_NOT_FOUND`(1)，来源/映像校验失败按 `E_VERIFY`(3)，加载失败按 `E_INTERNAL`(2)，并统一记录 `module.*`/`export.*` 事件。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 9/15 段：目标模块加载、System32 校验与磁盘原字节重算
// iequals_wide：不区分大小写比较宽字符串；输入两个路径，返回长度与内容均相同为 true；用于 ntdll 路径护栏。
bool iequals_wide(const std::wstring& a, const std::wstring& b) {
// 长度相同且 _wcsicmp 为 0 才视为同一路径
    return a.size() == b.size() && _wcsicmp(a.c_str(), b.c_str()) == 0;
}
// Target：已解析的目标模块状态；hNtdll 为模块句柄（owned 表示由本卡增加引用计数），
// image/image_size 为映像范围，entry/rva 为导出入口与模块内相对虚拟地址。
struct Target {
// 模块句柄与所有权标志
    HMODULE hNtdll = nullptr; bool owned = false;
// 映像基址与字节长度
    const uint8_t* image = nullptr; size_t image_size = 0;
// 导出入口指针与模块内 RVA
    uint8_t* entry = nullptr; uint32_t rva = 0;
};
// release_target：释放 Target 持有的模块引用并清空字段；输入 Target 引用，无返回值；
// 仅在 owned=true 时调用 FreeLibrary，避免重复释放。
void release_target(Target& t) {
// 仅释放本卡显式加载的模块
    if (t.owned && t.hNtdll) FreeLibrary(t.hNtdll);
// 清空所有权与句柄，防止后续失败路径重复释放
    t.owned = false; t.hNtdll = nullptr;
}
// 动态解析并检查存在性：拒绝非 System32 ntdll、PE 异常、forwarder 与映像外地址。
// resolve_target：加载 ntdll.dll 并解析导出，验证 System32 来源、PE 头与映像边界；输入 ApiSpec 与 Logger，
// 返回 Target；失败先 release_target 再按 E_INTERNAL(2)/E_VERIFY(3)/E_NOT_FOUND(1) 抛出。
Target resolve_target(const ApiSpec& spec, const Logger& log) {
// 先初始化空目标，便于失败路径统一释放
    Target t;
// 显式加载 ntdll.dll 以保证模块驻留
    t.hNtdll = LoadLibraryW(L"ntdll.dll");
// 加载失败按 E_INTERNAL(2) 返回
    if (!t.hNtdll) fail(2, "E_INTERNAL", "LoadLibraryW(ntdll.dll) failed");
// 标记所有权：本次 LoadLibraryW 增加了模块引用计数
    t.owned = true;
// 用于接收模块完整路径与 System32 目录
    wchar_t mod_path[MAX_PATH]{}, sys_dir[MAX_PATH]{};
// 取已加载模块完整路径
    DWORD n = GetModuleFileNameW(t.hNtdll, mod_path, MAX_PATH);
// 取 System32 目录
    UINT s = GetSystemDirectoryW(sys_dir, MAX_PATH);
// 任一路径未取到或被截断则无法验证来源
    if (n == 0 || n >= MAX_PATH || s == 0 || s >= MAX_PATH) {
// 释放模块引用后按 E_VERIFY(3) 拒绝
        release_target(t); fail(3, "E_VERIFY", "cannot verify ntdll.dll path");
    }
// 构造期望的 System32\ntdll.dll 路径
    std::wstring expected(sys_dir); expected += L"\\ntdll.dll";
// 不区分大小写比较实际路径与期望路径
    if (!iequals_wide(std::wstring(mod_path, n), expected)) {
// 记录 module.reject 事件（只说明来源不符，不打印绝对地址）
        log.emit(LVL_ERROR, "module.reject", 3, "ntdll.dll is not loaded from System32");
// 释放并拒绝非 System32 的 ntdll.dll
        release_target(t); fail(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    }
// 来源校验通过
    log.emit(LVL_INFO, "module.loaded", 0, "ntdll.dll loaded from System32");
// 动态解析目标导出名
    FARPROC proc = GetProcAddress(t.hNtdll, spec.name);
// 导出不存在时的分支
    if (!proc) {
        // 某 Windows 10/11 构建缺少该导出时按 D02 E_NOT_FOUND（退出 1）处理。
// 记录 export.absent 并按 D02 E_NOT_FOUND(1) 退出
        log.emit(LVL_ERROR, "export.absent", 1, std::string("export absent: ") + spec.name);
// 释放模块后抛出，此时尚未触碰任何内存保护
        release_target(t); fail(1, "E_NOT_FOUND", std::string("export absent in this Windows build: ") + spec.name);
    }
// 以模块基址作为映像起点
    t.image = reinterpret_cast<const uint8_t*>(t.hNtdll);
// 按 DOS 头解释内存映像
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(t.image);
// 校验 MZ 签名、e_lfanew 为正且不超过 64 MiB
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 ||
        static_cast<size_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > 64 * 1024 * 1024) {
// DOS 头异常按 E_VERIFY(3) 拒绝
        release_target(t); fail(3, "E_VERIFY", "ntdll DOS header invalid");
    }
// 按 e_lfanew 定位 NT 头
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(t.image + dos->e_lfanew);
// 校验 PE 签名、AMD64 机器码与 SizeOfImage 非零
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->OptionalHeader.SizeOfImage == 0) {
// NT 头异常按 E_VERIFY(3) 拒绝
        release_target(t); fail(3, "E_VERIFY", "ntdll NT header invalid");
    }
// 记录映像总大小供入口地址边界校验
    t.image_size = nt->OptionalHeader.SizeOfImage;
// GetProcAddress 结果即当前进程内存中的入口指针
    t.entry = reinterpret_cast<uint8_t*>(proc);
// GetProcAddress 会跟随 forwarder；解析结果必须落在 ntdll 映像内且留出 kPatchLen 字节。
    // GetProcAddress 会跟随 forwarder；解析结果落在 ntdll 映像外则拒绝。
// 入口越界说明是 forwarder 或已被 hook，按 E_VERIFY(3) 拒绝
    if (t.entry < t.image || static_cast<size_t>(t.entry - t.image) + kPatchLen > t.image_size) {
        release_target(t); fail(3, "E_VERIFY", "resolved address outside ntdll image (forwarder or hook)");
    }
// 计算模块内 RVA，日志只记录 RVA 不记绝对地址
    t.rva = static_cast<uint32_t>(t.entry - t.image);
// 格式化为 8 位十六进制
    char rbuf[16]; std::snprintf(rbuf, sizeof(rbuf), "%08X", t.rva);
// 记录 export.resolved 事件
    log.emit(LVL_INFO, "export.resolved", 0, std::string(spec.display) + " resolved rva=0x" + rbuf);
    return t;
}
// disk_original_bytes：从磁盘 System32\ntdll.dll 的导出表重算目标函数入口原字节与 RVA；
// 输入导出名，输出三字节数组/func_rva/why，返回 true 表示成功；读取或 PE 解析失败返回 false 并填 why。
bool disk_original_bytes(const char* export_name, std::array<uint8_t, kPatchLen>& out,
                         uint32_t& func_rva, std::string& why) {
// 接收 System32 目录
    wchar_t sys_dir[MAX_PATH]{};
// 查询 System32 目录
    UINT s = GetSystemDirectoryW(sys_dir, MAX_PATH);
// 目录查询失败返回 false
    if (s == 0 || s >= MAX_PATH) { why = "GetSystemDirectoryW failed"; return false; }
// 拼接磁盘 ntdll.dll 路径
    std::wstring path(sys_dir); path += L"\\ntdll.dll";
// 文件字节缓冲与错误码
    std::vector<uint8_t> bytes; DWORD err = ERROR_SUCCESS;
// 以共享读写删除方式读取磁盘映像
    if (!read_file_bytes(path, bytes, err)) {
// 读取失败把 Win32 错误码写入 why
        why = "read System32 ntdll.dll failed: err=" + std::to_string(err); return false;
    }
// mapped=false 按磁盘 PE 文件偏移解析导出入口
    return pe_export_entry(bytes.data(), bytes.size(), export_name, false, out.data(), func_rva, why);
}
```
条件：见卡头前提；本段另需 System32 存在 `ntdll.dll`，且 `--api` 指定的导出在目标 Windows 构建上存在；所有失败分支均先释放模块引用，不改写内存。
检测/噪声：`LoadLibraryW("ntdll.dll")` 在常规进程中通常已加载，不产生 Sysmon 7（ImageLoad）新行；读取磁盘 `ntdll.dll` 属本地文件访问，可被文件读取遥测记录；日志只记模块来源与 RVA，不记绝对地址。

### 10. 内存基线查询、保护切换与桩写入回读

本段定义 `PatchState` 并实现 `apply_bytes`：先 `VirtualQuery` 校验入口属于 `ntdll` 的 `MEM_IMAGE` 区域且基线保护可写，再切到 `PAGE_EXECUTE_READWRITE`、逐字节写入、加屏障、`FlushInstructionCache`、恢复基线保护并回读校验。权限拒绝按 `E_PERM`(4)，基线/刷新/回读异常按 `E_VERIFY`(3)/`E_INTERNAL`(2) 抛出，未完成的保护或字节由 `RollbackGuard` 回滚。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 10/15 段：内存基线查询、保护切换与桩写入回读
// PatchState：一次补丁/恢复操作的完整状态；target 为目标模块与入口，baseline_protect 为 VirtualQuery 基线保护，
// orig 为入口原 3 字节，protect_changed/wrote 标记 RollbackGuard 应执行的清理动作。
struct PatchState {
// 目标模块与基线保护
    Target target; uint32_t baseline_protect = 0;
// 入口原 3 字节
    std::array<uint8_t, kPatchLen> orig{};
// 回滚标志：protect_changed=仅恢复保护，wrote=需写回原字节
    bool protect_changed = false, wrote = false;
};
// apply_bytes：VirtualQuery 校验基线 → VirtualProtect(RWX) → 逐字节写 → 内存屏障 → FlushInstructionCache
// → 恢复基线保护 → 回读校验；输入 PatchState/目标字节/Logger/事件名，无返回值；权限拒绝归 E_PERM(4)，
// 保护/刷新/回读失败归 E_INTERNAL(2)/E_VERIFY(3)，未完成的保护或字节由 RollbackGuard 回滚。
// 改保护 → 写字节 → FlushInstructionCache → 恢复保护 → 回读校验。
// volatile 逐字节循环加内存屏障避免编译器重排；ERROR_ACCESS_DENIED 映射退出 4，其余映射 2/3。
void apply_bytes(PatchState& st, const uint8_t bytes[kPatchLen], const Logger& log, const char* event) {
// 查询入口所在内存区域
    MEMORY_BASIC_INFORMATION mbi{};
// 查询失败按 E_INTERNAL(2) 抛出
    if (VirtualQuery(st.target.entry, &mbi, sizeof(mbi)) != sizeof(mbi))
        fail(2, "E_INTERNAL", "VirtualQuery failed");
// 校验区域归属同一 ntdll 分配基址、类型为 MEM_IMAGE、3 字节不跨区且基线保护允许写入
    if (static_cast<const void*>(mbi.AllocationBase) != static_cast<const void*>(st.target.image) ||
        mbi.Type != MEM_IMAGE ||
        reinterpret_cast<uintptr_t>(st.target.entry) + kPatchLen >
            reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize ||
        mbi.Protect == PAGE_NOACCESS || mbi.Protect == PAGE_READONLY)
// 基线异常按 E_VERIFY(3) 拒绝
        fail(3, "E_VERIFY", "unexpected memory region or protection baseline");
// 保存基线保护供恢复与回滚
    st.baseline_protect = mbi.Protect;
// 格式化为两位十六进制
    char pbuf[16]; std::snprintf(pbuf, sizeof(pbuf), "%02lX", static_cast<unsigned long>(st.baseline_protect));
// 记录 query.ok 基线事件
    log.emit(LVL_INFO, "query.ok", 0, "baseline: Type=MEM_IMAGE Protect=0x" + std::string(pbuf));
// 接收旧保护值
    DWORD old_protect = 0;
// 临时改为 PAGE_EXECUTE_READWRITE 以绕过 .text 只读
    if (!VirtualProtect(st.target.entry, kPatchLen, PAGE_EXECUTE_READWRITE, &old_protect)) {
// 保存 VirtualProtect 失败码
        DWORD err = GetLastError();
// 先记录 patch.protect 事件，拒绝访问归 4，其余归 2
        log.emit(LVL_ERROR, "patch.protect", (err == ERROR_ACCESS_DENIED) ? 4 : 2,
                 "VirtualProtect(RWX) failed", "E_PERM/E_INTERNAL: err=" + std::to_string(err));
// 按错误码选择 rc 与 D02 短码并抛出
        fail((err == ERROR_ACCESS_DENIED) ? 4 : 2,
             (err == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL", "VirtualProtect(RWX) failed");
    }
// 标记保护已改变，后续失败由守卫恢复基线
    st.protect_changed = true;
// volatile 指针防止编译器优化掉逐字节写入
    volatile uint8_t* p = reinterpret_cast<volatile uint8_t*>(st.target.entry);
// 逐字节覆盖入口 3 字节
    for (size_t k = 0; k < kPatchLen; ++k) p[k] = bytes[k];
// 写屏障确保写入先于缓存刷新与后续指令执行
    _ReadWriteBarrier();
// 刷新当前进程指令缓存，覆盖其他核与并行调用
    if (!FlushInstructionCache(GetCurrentProcess(), st.target.entry, kPatchLen))
// 刷新失败按 E_INTERNAL(2) 抛出，触发守卫回滚
        fail(2, "E_INTERNAL", "FlushInstructionCache failed"); // 覆盖其他核与并行调用
// 接收恢复保护时的旧值
    DWORD tmp = 0;
// 立即恢复 VirtualQuery 基线保护，缩短 RWX 窗口
    if (!VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp)) {
// 保存恢复失败码
        DWORD err = GetLastError();
// 恢复失败同样按权限 4 / 其他 2 抛出
        fail((err == ERROR_ACCESS_DENIED) ? 4 : 2,
             (err == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL", "VirtualProtect restore failed");
    }
// 保护已回到基线，清除标记
    st.protect_changed = false;
// 回读逐字节校验，防止写入被拦截或改写
    for (size_t k = 0; k < kPatchLen; ++k)
// 不符按 E_VERIFY(3) 抛出并触发回滚
        if (p[k] != bytes[k]) fail(3, "E_VERIFY", "readback mismatch after write");
// 标记已成功写入，提交后守卫不再回滚
    st.wrote = true;
// 记录写入成功事件与字节数
    log.emit(LVL_INFO, event, 0, "entry bytes written and verified; protection restored", static_cast<int>(kPatchLen));
}
```
条件：见卡头前提；本段另需入口所在页的 `VirtualQuery` 基线为 `MEM_IMAGE` 且类型/范围一致；`ERROR_ACCESS_DENIED` 对应 CFG/CIG/ACG 或第三方产品保护页面的预期失败面（未实测）。
检测/噪声：`VirtualProtect` 将 `MEM_IMAGE` 页临时改为 `PAGE_EXECUTE_READWRITE` 再恢复，ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `PROTECTVM` 类事件、用户态 `NtProtectVirtualMemory` 监控与镜像页/磁盘比对可观测；入口 3 字节 `33 C0 C3` 属本机操作留痕。

### 11. 备份文本编解码与读取校验

本段定义 `Backup` 并实现备份文本 `api=`/`orig_hex=`/`rva=` 三行的编解码：`parse_hex3` 解析空格分隔的 3 字节、`hex3`/`make_backup_text` 生成文本、`read_backup` 逐行读取并校验 UTF-8、RVA 范围与必填字段。文件缺失返回 `false` 且 `win_err=ERROR_FILE_NOT_FOUND`，供 `--restore` 转入磁盘重算；格式错误按 `E_VERIFY`(3) 抛出。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 11/15 段：备份文本编解码与读取校验
// Backup：备份文件解析结果；api 为 --api 原始取值，orig 为原 3 字节，rva 为导出 RVA（0 表示未记录）。
struct Backup { std::string api; std::array<uint8_t, kPatchLen> orig{}; uint32_t rva = 0; };
// hex_digit：把单个十六进制字符转为 0..15；输入字符，返回数值或 -1 表示非法。
int hex_digit(char c) {
// 数字 0-9
    if (c >= '0' && c <= '9') return c - '0';
// 小写 a-f 映射为 10-15
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
// 大写 A-F 映射为 10-15
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
// 其他字符返回 -1
    return -1;
}
// parse_hex3：解析备份 orig_hex 为 3 字节数组；输入空格/制表符分隔的十六进制文本，返回字节数组；
// 十六进制非法或存在尾随数据按 E_VERIFY(3) 抛出。
std::array<uint8_t, kPatchLen> parse_hex3(const std::string& s) {
// 输出数组与扫描位置
    std::array<uint8_t, kPatchLen> out{}; size_t pos = 0;
// 逐个解析 3 个字节
    for (size_t k = 0; k < kPatchLen; ++k) {
// 跳过字节间空白
        while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t')) ++pos;
// 读取高 4 位
        int hi = (pos < s.size()) ? hex_digit(s[pos++]) : -1;
// 读取低 4 位
        int lo = (pos < s.size()) ? hex_digit(s[pos++]) : -1;
// 任一非十六进制字符即格式错误
        if (hi < 0 || lo < 0) fail(3, "E_VERIFY", "backup orig_hex format invalid");
// 高低 4 位合并为一个字节
        out[k] = static_cast<uint8_t>((hi << 4) | lo);
    }
// 跳过尾部空白
    while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t')) ++pos;
// 尾部仍有数据按格式错误拒绝
    if (pos != s.size()) fail(3, "E_VERIFY", "backup orig_hex has extra data");
// 返回解析结果
    return out;
}
// hex3：把 3 字节格式化为大写十六进制文本（空格分隔）；输入 3 字节数组，返回文本，无失败分支。
std::string hex3(const uint8_t b[kPatchLen]) {
// 按 %02X 逐字节两位补零输出
    char t[16]; std::snprintf(t, sizeof(t), "%02X %02X %02X", b[0], b[1], b[2]); return t;
}
// make_backup_text：生成 api/orig_hex/rva 三行十六进制备份文本；输入 api 名、原 3 字节与 RVA，返回完整文本。
std::string make_backup_text(const std::string& api, const uint8_t orig[kPatchLen], uint32_t rva) {
// RVA 格式化为 0x%08X
    char t[16]; std::snprintf(t, sizeof(t), "0x%08X", rva);
// 固定三行顺序，便于 --restore 逐行解析
    return "api=" + api + "\norig_hex=" + hex3(orig) + "\nrva=" + t + "\n";
}
// read_backup：读取并解析备份文件；输入路径，输出 Backup 与 Win32 错误码 win_err；
// 文件不存在返回 false 且 win_err=ERROR_FILE_NOT_FOUND；UTF-8 非法、rva 格式/溢出或缺少必填字段按 E_VERIFY(3) 抛出。
bool read_backup(const std::string& path, Backup& b, DWORD& win_err) {
// 原始文件字节缓冲
    std::vector<uint8_t> raw;
// 复用安全文件读取，转换路径并保留 Win32 错误码
    if (!read_file_bytes(utf8_to_wide(path), raw, win_err)) return false;
// 转为文本
    std::string text(raw.begin(), raw.end());
// 备份文本必须是合法 UTF-8
    if (!valid_utf8(text)) fail(3, "E_VERIFY", "backup file is not valid UTF-8");
// 按行解析
    std::istringstream in(text); std::string line;
// 记录 api 与 orig_hex 是否出现
    bool has_api = false, has_hex = false;
// 逐行读取
    while (std::getline(in, line)) {
// 去掉行尾 CR/LF，兼容两种换行风格
        while (!line.empty() && (line.back() == '\r' || line.back() == '\n')) line.pop_back();
// api= 行记录目标 API 名
        if (line.compare(0, 4, "api=") == 0) { b.api = line.substr(4); has_api = true; }
// orig_hex= 行解析原 3 字节
        else if (line.compare(0, 9, "orig_hex=") == 0) { b.orig = parse_hex3(line.substr(9)); has_hex = true; }
// rva= 行解析导出 RVA
        else if (line.compare(0, 4, "rva=") == 0) {
// 取等号后的值
            std::string v = line.substr(4);
// 必须是 0x/0X 前缀且至少 3 字符
            if (v.size() < 3 || v[0] != '0' || (v[1] != 'x' && v[1] != 'X')) fail(3, "E_VERIFY", "backup rva invalid");
// 暂存 64 位解析结果
            unsigned long long parsed = 0;
// 按 16 进制解析；异常按 E_VERIFY(3) 拒绝
            try { parsed = std::stoull(v.substr(2), nullptr, 16); }
// 转换异常统一归 E_VERIFY(3)
            catch (...) { fail(3, "E_VERIFY", "backup rva invalid"); }
// 超过 32 位 RVA 范围拒绝
            if (parsed > 0xFFFFFFFFULL) fail(3, "E_VERIFY", "backup rva overflow");
// 写入解析出的 RVA
            b.rva = static_cast<uint32_t>(parsed);
        }
    }
// 缺少 api 或 orig_hex 视为备份不完整
    if (!has_api || !has_hex) fail(3, "E_VERIFY", "backup missing api or orig_hex");
// 解析成功
    return true;
}
```
条件：见卡头前提；本段另需备份文件路径已通过 D02 path 校验；`--restore` 缺失备份时允许转入磁盘导出表重算分支。
检测/噪声：读取备份文件属本地文件访问，可被文件审计记录；备份路径与字节数写入日志（`backup.read`），不打印备份内容或绝对地址。

### 12. 异常回滚守卫与只读自检

本段实现 RAII 守卫 `RollbackGuard` 与 `--selftest` 只读模式：`RollbackGuard` 在已写入且未提交时用原 3 字节与基线保护恢复入口，析构内吞掉异常并把失败记入 `patch.rollback`；`do_selftest` 只记录事件并向 `stdout` 打印计划目标，不加载模块、不写内存。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 12/15 段：异常回滚守卫与只读自检
// 异常与失败分支回滚：用保存的原 3 字节与基线保护恢复入口；析构内吞掉异常。
// RollbackGuard：RAII 守卫，持有 PatchState 与 Logger；committed 默认 false；
// 析构时若已写入且未提交则用 orig 恢复入口并恢复基线保护，若仅改了保护则只恢复保护；析构吞掉所有异常。
struct RollbackGuard {
// 引用状态与日志，committed 由调用方在写入成功后置 true
    PatchState& st; const Logger& log; bool committed = false;
// 析构：不抛异常，失败信息通过 patch.rollback 事件记录
    ~RollbackGuard() {
// 吞掉回滚过程中的一切异常，错误返回码由主流程给出
        try {
// 仅当已写入且未提交时执行字节回滚
            if (st.wrote && !committed) {
// 接收 VirtualProtect 旧保护
                DWORD old_p = 0;
// 临时改 RWX 以写回原字节
                if (VirtualProtect(st.target.entry, kPatchLen, PAGE_EXECUTE_READWRITE, &old_p)) {
// volatile 指针确保写回不被编译器优化
                    volatile uint8_t* p = reinterpret_cast<volatile uint8_t*>(st.target.entry);
// 逐字节恢复 orig 原字节
                    for (size_t k = 0; k < kPatchLen; ++k) p[k] = st.orig[k];
// 写屏障确保写回先于缓存刷新
                    _ReadWriteBarrier();
// 刷新指令缓存使其他核看到原字节
                    FlushInstructionCache(GetCurrentProcess(), st.target.entry, kPatchLen);
// 恢复 VirtualQuery 基线保护
                    DWORD tmp = 0; VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp);
// 记录 patch.rollback 告警与字节数
                    log.emit(LVL_WARN, "patch.rollback", 0, "original bytes restored after failure",
                             "", static_cast<int>(kPatchLen));
// 改保护失败时记录 E_PERM 错误（不继续写字节）
                } else {
                    log.emit(LVL_ERROR, "patch.rollback", 4, "rollback VirtualProtect failed",
                             "E_PERM: err=" + std::to_string(GetLastError()));
                }
// 仅保护已改而未写字节时恢复基线保护
            } else if (st.protect_changed) {
// 忽略恢复保护结果，退出码由主流程决定
                DWORD tmp = 0; VirtualProtect(st.target.entry, kPatchLen, st.baseline_protect, &tmp);
            }
        } catch (...) { /* 析构不抛异常；错误返回码由主流程给出 */ }
    }
};
// do_selftest：--selftest 只读模式；输入 Options/级别/ApiSpec/Logger，返回 0；
// 只写 selftest.begin/selftest.ok 并向 stdout 打印计划目标（API 名、桩长、桩字节、返回码语义与配置级别），
// 不加载模块、不改内存。
int do_selftest(const Options& opt, const std::string& level, const ApiSpec& spec, const Logger& log) {
// 声明只读自检，不触碰 ntdll
    log.emit(LVL_INFO, "selftest.begin", 0, "read-only selftest: no module load and no memory write");
// 向 stdout 输出计划目标供操作者核对配置与所选 API
    std::printf("target=%s patch_len=%zu patch_hex=%s return_code=%s config_ok=1 log_level=%s api=%s\n",
                spec.display, kPatchLen, hex3(kPatchBytes).c_str(), spec.returns, level.c_str(), opt.api.c_str());
// 记录自检成功
    log.emit(LVL_INFO, "selftest.ok", 0, "configuration and planned target verified");
// 只读模式恒返回 0
    return 0;
}
```
条件：见卡头前提；本段另需 `stdout` 可写以输出 `--selftest` 计划目标；`--selftest` 可在未开启页面改写权限的隔离账户下运行。
检测/噪声：`--selftest` 只产生本程序自产日志（`selftest.*`）与 stdout 计划输出，不产生模块加载、保护切换或内存写入事件；回滚分支的 `patch.rollback` 只在写入后异常时触发。

### 13. 补丁主流程：原字节采集、磁盘校验、备份与写入

本段实现 `do_patch`：解析目标导出并读取当前入口 3 字节，入口已是 `33 C0 C3` 时幂等退出；否则与磁盘 System32 `ntdll.dll` 的导出字节和 RVA 对照，拒绝已有钩子或版本不匹配，再以 `CREATE_NEW` 写备份并交给 `apply_bytes` 写入；写入窗口由 `RollbackGuard` 保护。磁盘重算失败仅告警继续，备份失败则按 `E_PERM`(4)/`E_VERIFY`(3)/`E_INTERNAL`(2) 退出且不触碰 `ntdll`。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 13/15 段：补丁主流程：原字节采集、磁盘校验、备份与写入
// do_patch：对当前进程目标 API 入口应用 3 字节桩；输入 Options/ApiSpec/Logger，返回 0（成功或入口已是桩的幂等退出）；
// 导出缺失、磁盘不一致、备份失败或写入异常经 fail 抛出对应 rc/短码；写入后的异常由 RollbackGuard 回滚。
int do_patch(const Options& opt, const ApiSpec& spec, const Logger& log) {
// 解析目标模块与导出入口
    PatchState st; st.target = resolve_target(spec, log);
// volatile 指针读取当前入口字节，避免缓存旧值
    volatile uint8_t* cur = reinterpret_cast<volatile uint8_t*>(st.target.entry);
// 保存入口原 3 字节供备份与回滚
    for (size_t k = 0; k < kPatchLen; ++k) st.orig[k] = cur[k];
// 入口已是 33 C0 C3 时按幂等处理
    if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) == 0) {
// 记录 patch.already_patched 告警，不覆盖已有备份
        log.emit(LVL_WARN, "patch.already_patched", 0, "entry already matches stub; nothing written");
// 释放模块引用并成功退出
        release_target(st.target); return 0; // 幂等，不覆盖备份
    }
// 磁盘对照结果缓冲
    uint32_t disk_rva = 0; std::array<uint8_t, kPatchLen> disk_bytes{}; std::string why;
// 从磁盘 System32 ntdll.dll 重算原字节与 RVA
    if (disk_original_bytes(spec.name, disk_bytes, disk_rva, why)) {
// 内存入口与磁盘不一致说明已有其它钩子，拒绝覆盖。
        // 内存入口与磁盘 System32 ntdll 不一致说明已有其它钩子，拒绝覆盖。
// 逐字节比较内存入口与磁盘原字节
        if (std::memcmp(disk_bytes.data(), st.orig.data(), kPatchLen) != 0) {
// 记录 disk.orig 错误
            log.emit(LVL_ERROR, "disk.orig", 3, "in-memory entry differs from System32 image; refusing patch");
// 释放模块并抛出 E_VERIFY(3)
            release_target(st.target); fail(3, "E_VERIFY", "existing hook or mismatch versus disk ntdll");
        }
// RVA 不一致说明内存与磁盘 ntdll 版本或导出不同
        if (disk_rva != st.target.rva) {
// 释放并抛出 E_VERIFY(3)
            release_target(st.target); fail(3, "E_VERIFY", "export RVA mismatch between memory and disk");
        }
// 磁盘重算失败时只告警并继续，不把环境差异当硬失败
    } else {
// 记录跳过原因（不含绝对地址）
        log.emit(LVL_WARN, "disk.orig", 0, "disk export check skipped: " + why);
    }
// 备份文件错误码
    DWORD io_err = ERROR_SUCCESS;
// 以 CREATE_NEW 写入备份，成功前不触碰 ntdll 内存
    if (!write_file_new(utf8_to_wide(opt.backup),
                        make_backup_text(opt.api, st.orig.data(), st.target.rva), io_err)) {
// 备份失败分类：拒绝访问 4，文件已存在 3，其他 I/O 2。
        // 备份失败时尚未改内存：拒绝访问 4，已存在 3，其它 I/O 2。
// 计算本阶段退出码
        int rc = (io_err == ERROR_ACCESS_DENIED) ? 4 : ((io_err == ERROR_FILE_EXISTS) ? 3 : 2);
// 记录 fatal 事件，err 字段为短码与 Win32 错误码
        log.emit(LVL_ERROR, "fatal", rc, "backup write failed before touching ntdll",
                 (rc == 4 ? "E_PERM" : (rc == 3 ? "E_VERIFY" : "E_INTERNAL")) +
                     ": err=" + std::to_string(io_err));
// 释放模块引用并返回 rc
        release_target(st.target); return rc;
    }
// 备份写入成功
    log.emit(LVL_INFO, "backup.written", 0, "original bytes saved", static_cast<int>(kPatchLen));
// 构造回滚守卫，覆盖 apply_bytes 的整个写入窗口
    RollbackGuard guard{ st, log };
// 执行基线查询、保护切换、写桩与回读校验
    apply_bytes(st, kPatchBytes, log, "patch.applied");
// 写入与校验全部通过，提交守卫，析构不再回滚
    guard.committed = true;
// 释放模块引用
    release_target(st.target);
// 成功返回 0
    return 0;
}
```
条件：见卡头前提；本段另需 `--backup` 目标路径不存在（CREATE_NEW 不覆盖已有备份），且当前进程入口与磁盘 System32 `ntdll.dll` 一致（磁盘重算可用时）。
检测/噪声：成功或失败均可能产生 `VirtualProtect` 的 `PROTECTVM` 类遥测与入口字节差异；备份文件以 CREATE_NEW 创建属本机留痕；`patch.already_patched` 幂等退出不写内存、不覆盖备份；不产生 Sysmon 10（ProcessAccess），因为本程序不跨进程写内存。

### 14. 恢复主流程与命名空间收尾

本段实现 `do_restore`：优先读取备份并核对 `api` 与 `rva`，入口已是原字节时记 `restore.not_needed`；备份缺失且当前入口确为已知补丁桩时从磁盘 System32 `ntdll.dll` 导出表重算原字节。既非备份原字节也非已知补丁桩时拒绝写回，避免冲掉第三方钩子；写回同样经 `RollbackGuard` 与 `apply_bytes` 完成。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 14/15 段：恢复主流程与命名空间收尾
// do_restore：--restore 恢复所选 API 入口；输入 Options/ApiSpec/Logger，返回 0；
// 优先读备份并核对 api/rva，缺失且当前入口是已知补丁桩时从磁盘 System32 ntdll.dll 重算原字节；
// 入口已是原字节则无需写入；未知入口字节或备份读取错误按 E_VERIFY(3)/E_PERM(4)/E_INTERNAL(2) 抛出。
int do_restore(const Options& opt, const ApiSpec& spec, const Logger& log) {
// 备份内容与 I/O 错误码
    Backup b; DWORD io_err = ERROR_SUCCESS;
// 读取备份；不存在时返回 false 且 io_err=ERROR_FILE_NOT_FOUND
    bool has_backup = read_backup(opt.backup, b, io_err);
// 解析目标模块与导出入口
    PatchState st; st.target = resolve_target(spec, log);
// volatile 指针读取当前入口
    volatile uint8_t* cur = reinterpret_cast<volatile uint8_t*>(st.target.entry);
// 保存当前 3 字节用于比对
    for (size_t k = 0; k < kPatchLen; ++k) st.orig[k] = cur[k];
// 有备份时的校验与幂等分支
    if (has_backup) {
// 记录 backup.read 事件与字节数
        log.emit(LVL_INFO, "backup.read", 0, "backup loaded", static_cast<int>(kPatchLen));
// 备份 api 与目标不一致则拒绝写回
        if (b.api != opt.api) { release_target(st.target); fail(3, "E_VERIFY", "backup api does not match --api"); }
// 备份 rva 非零时须与当前导出 RVA 一致
        if (b.rva != 0 && b.rva != st.target.rva) { release_target(st.target); fail(3, "E_VERIFY", "backup rva mismatch"); }
// 入口已等于备份原字节时无需写入
        if (std::memcmp(st.orig.data(), b.orig.data(), kPatchLen) == 0) {
// 记录 restore.not_needed
            log.emit(LVL_INFO, "restore.not_needed", 0, "entry already matches backup");
// 释放模块引用并返回 0
            release_target(st.target); return 0;
        }
// 既非备份原字节也非已知补丁桩时拒绝写回，避免冲掉第三方产品钩子。
        // 既非备份原字节也非已知补丁桩时拒绝写回，避免冲掉第三方产品钩子。
// 当前入口与已知桩不符
        if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) != 0) {
// 记录 restore.unknown_bytes
            log.emit(LVL_ERROR, "restore.unknown_bytes", 3, "unknown entry bytes; refusing restore");
// 释放并抛出 E_VERIFY(3)
            release_target(st.target); fail(3, "E_VERIFY", "unknown entry bytes");
        }
// 无备份分支
    } else {
// 除文件不存在以外的读取错误按权限 4 / 其他 2 抛出
        if (io_err != ERROR_FILE_NOT_FOUND) {
// 分类 rc
            int rc = (io_err == ERROR_ACCESS_DENIED) ? 4 : 2;
// 先释放模块引用
            release_target(st.target);
// 抛出对应错误码
            fail(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", "backup read failed: err=" + std::to_string(io_err));
        }
// 无备份时仅允许从磁盘重算，且前提是当前入口确为本卡补丁桩。
        // 无备份时仅允许从磁盘重算，且前提是当前入口确为本卡补丁桩。
// 当前入口不是已知补丁桩
        if (std::memcmp(st.orig.data(), kPatchBytes, kPatchLen) != 0) {
// 记录 restore.unknown_bytes
            log.emit(LVL_ERROR, "restore.unknown_bytes", 3, "no backup and entry is not known stub");
// 释放并抛出 E_VERIFY(3)
            release_target(st.target); fail(3, "E_VERIFY", "no backup and unknown entry bytes");
        }
// 磁盘重算结果缓冲
        uint32_t disk_rva = 0; std::string why;
// 从磁盘导出表重算原字节并核对 RVA
        if (!disk_original_bytes(spec.name, b.orig, disk_rva, why) || disk_rva != st.target.rva) {
// 失败按 E_VERIFY(3) 拒绝
            release_target(st.target); fail(3, "E_VERIFY", "disk export unavailable or rva mismatch: " + why);
        }
// 记录从磁盘重算原字节的事件与字节数
        log.emit(LVL_INFO, "backup.read", 0, "original bytes recomputed from System32 ntdll.dll",
                 static_cast<int>(kPatchLen));
    }
// 构造回滚守卫
    RollbackGuard guard{ st, log };
// 以原字节为目标执行保护切换、写入与回读校验
    apply_bytes(st, b.orig.data(), log, "restore.applied");
// 写入与校验通过，提交守卫
    guard.committed = true;
// 释放模块引用
    release_target(st.target);
// 成功返回 0
    return 0;
}
// 匿名命名空间结束：以上实现仅在本翻译单元内可见。
} // namespace
```
条件：见卡头前提；本段另需备份文件可用，或备份缺失时当前入口确为本卡补丁桩且能读取磁盘 System32 `ntdll.dll`；`--api` 必须与备份记录的 api 一致。
检测/噪声：`restore.applied` 与 `backup.read` 属本机留痕；恢复过程同样会触发 `VirtualProtect` 的临时 RWX 窗口与 ETW-TI `PROTECTVM` 类事件；`restore.not_needed` 与 `restore.unknown_bytes` 分支不写内存。

### 15. 程序入口、四层配置合并与异常兜底

`main` 调用 `parse_args` 解析命令行，`--help` 打印用法后退出 0；随后按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `<CONFIG_FILE>` 与 `<LOG_LEVEL>`，校验 `--api` 并记录 `config.loaded`，再按 `--selftest`/`--restore`/补丁模式分派。配置与运行期的 `PatchError` 写 `fatal` 并返回其 `rc`，未预期异常兜底为 `E_INTERNAL`(2)。

```cpp
// NtTraceEvent与EtwEventWriteFull.cpp 第 15/15 段：程序入口、四层配置合并与异常兜底
// main：程序入口；调用 parse_args 解析命令行、按「命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏」
// 合并配置，再按 --selftest/--restore/补丁模式分派；返回 --help 与成功为 0，其余透传 PatchError.rc 或异常兜底 2。
int main(int argc, char** argv) {
// 日志器默认阈值 INFO
    Logger log;
// 统一捕获 PatchError 与标准/未知异常
    try {
// 解析命令行并校验参数与路径
        Options opt = parse_args(argc, argv);
// --help 打印用法后退出 0，不解析配置、不加载模块
        if (opt.help) { print_usage(); return 0; }
// 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；<CONFIG_FILE> 本身不在 JSON 内。
        // 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；<CONFIG_FILE> 本身不在 JSON 内。
// 配置入口路径先取命令行，未提供时取 CSKF_CONFIG 或编译期默认宏
        const std::string cfg_path = opt.config.empty()
            ? env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT) : opt.config;
// 校验合并后的配置路径（空、>260、非法 UTF-8 归 E_ARG(1)）
        check_path(cfg_path, "CSKF_CONFIG");
// 记录是否显式指定入口，决定读不到文件时是跳过文件层还是失败
        const bool explicit_config = !opt.config.empty() ||
            (std::getenv("CSKF_CONFIG") != nullptr && std::getenv("CSKF_CONFIG")[0] != '\0');
// 日志级别同样按 命令行 > 环境变量 > 默认宏 取初值
        std::string level_cli_env = opt.log_level.empty()
            ? env_or("CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT) : opt.log_level;
// 设置初始阈值，使 config.load 等 DEBUG 事件按最终级别过滤
        log.threshold = parse_level(level_cli_env);
// 记录配置解析开始（DEBUG 级别）
        log.emit(LVL_DEBUG, "config.load", 0, "resolving configuration");
// 顶层字段表与文件读取结果
        std::map<std::string, std::pair<int, std::string>> json_fields;
// I/O 错误码与文件字节缓冲
        DWORD io_err = ERROR_SUCCESS; std::vector<uint8_t> cfg_bytes;
// 尝试读取配置文件
        bool cfg_read = read_file_bytes(utf8_to_wide(cfg_path), cfg_bytes, io_err);
// 文件可读时做大小与 JSON 校验
        if (cfg_read) {
// 超过 1 MiB 按 E_JSON(3) 拒绝
            if (cfg_bytes.size() > kMaxConfigBytes) fail(3, "E_JSON", "config exceeds 1 MiB");
// 字节转文本供解析器使用
            std::string cfg_text(cfg_bytes.begin(), cfg_bytes.end());
// 解析器持有引用，须保证字符串活到解析结束。
            JsonObjectParser parser(cfg_text); // 解析器持有引用，须保证字符串活到解析结束
// 调用顶层对象解析；读不到合法 JSON 一律 E_JSON(3)
            parser.parse_root_object(); // 读不到合法 JSON 一律 E_JSON(3)
// 移动字段表所有权，避免拷贝
            json_fields = std::move(parser.fields);
// 统计未知字段数（白名单仅 log_level）
            size_t unknown = json_fields.size() - (json_fields.count("log_level") ? 1u : 0u);
// 只输出数量，不打印字段名与字段值
            if (unknown > 0)
                log.emit(LVL_WARN, "config.unknown", 0, "unknown JSON fields ignored: count=" + std::to_string(unknown));
// 显式指定的配置读不到时按 E_ARG(1) 退出；默认路径不存在则跳过文件层
        } else if (explicit_config) {
// 记录 Win32 错误码供排查
            fail(1, "E_ARG", "explicit config path missing or unreadable: err=" + std::to_string(io_err));
        }
// 最终日志级别先取命令行/环境变量层
        std::string final_level = level_cli_env;
// 查找 JSON log_level 字段
        auto it = json_fields.find("log_level");
// 字段存在时先校验类型
        if (it != json_fields.end()) {
// 非字符串按 E_VERIFY(3) 拒绝，不打印字段值
            if (it->second.first != 3) fail(3, "E_VERIFY", "JSON log_level must be a string");
// 仅当命令行与环境变量都未设置时才采用 JSON 值
            if (opt.log_level.empty() &&
                (std::getenv("CSKF_LOG_LEVEL") == nullptr || std::getenv("CSKF_LOG_LEVEL")[0] == '\0'))
// 采用 JSON 字段值
                final_level = it->second.second;
        }
// 按最终级别更新全局日志阈值
        log.threshold = parse_level(final_level);
// --api 为必填项，缺失按 E_ARG(1) 退出
        if (opt.api.empty()) fail(1, "E_ARG", "--api is required");
// 校验并映射为规范 ApiSpec
        ApiSpec spec = api_spec(opt.api);
// 记录合并后的配置摘要（不含配置原文与备份字节）
        log.emit(LVL_INFO, "config.loaded", 0,
                 "config loaded: log_level=" + final_level + " api=" + opt.api +
                 " selftest=" + (opt.selftest ? "1" : "0") + " restore=" + (opt.restore ? "1" : "0"));
// 分派只读自检
        if (opt.selftest) return do_selftest(opt, final_level, spec, log);
// 分派恢复
        if (opt.restore) return do_restore(opt, spec, log);
// 默认分派补丁写入
        return do_patch(opt, spec, log);
// 受控失败：写 fatal 日志并按 rc 返回
    } catch (const PatchError& e) {
// err 字段写 D02 短码，msg 写原因
        log.emit(LVL_ERROR, "fatal", e.rc, e.msg, e.err);
// 原样返回 D02 退出码
        return e.rc;
// 未预期标准异常兜底为 E_INTERNAL(2)
    } catch (const std::exception& e) {
// 写 fatal 并附异常文本
        log.emit(LVL_ERROR, "fatal", 2, "unexpected std::exception", std::string("E_INTERNAL: ") + e.what());
// 返回 2
        return 2;
// 未知异常同样兜底为 2
    } catch (...) {
// 不输出未知异常内容
        log.emit(LVL_ERROR, "fatal", 2, "unexpected exception", "E_INTERNAL: unknown");
// 返回 2
        return 2;
    }
}
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写以输出帮助与日志；正式补丁/恢复须提供合法的 `--api`（`etweventwritefull` 或 `nttraceevent`）。
检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录，命令行含 `--api`/`--config`/`--log-level`/`--backup` 等参数；`stderr` 上的 JSON Lines 事件只记配置级别、模式标记与 RVA，不含配置原文与备份字节；`--help` 与参数错误分支不加载模块、不改内存。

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
