# NtTraceControl 停用指定 ETW 会话（仅靶场）（R-C2X-198）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 x64 工具集）、`advapi32.lib`（必要时追加 `sechost.lib`）、系统 `ntdll.dll`（运行时解析 `NtTraceControl`） ｜ 前提与权限：仅已授权隔离靶场或自建测试虚拟机；`--execute` 需提升的管理员令牌；跨进程/跨登录会话控制受会话 ACL、`EventAccessControl` 与系统会话保护限制 ｜ 动作：`QueryAllTracesW(nullptr, 0, &count) → 分配带尾部字符串空间的 EVENT_TRACE_PROPERTIES → QueryAllTracesW → 按 <ETW_SESSION_NAME> 精确匹配 → ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)`（并校验 `ntdll!NtTraceControl(TraceControlClass, InputBuffer, InputBufferLength, OutputBuffer, OutputBufferLength)` 等价调用形态；单 Provider 用 `EnableTraceEx2(..., EVENT_CONTROL_CODE_DISABLE_PROVIDER, ...)`；默认预览不改动，外来自建会话可恢复） ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<ETW_SESSION_NAME>`、`<PROVIDER_GUID>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-198 的 C++17 单文件教学实现，源文件保存为 `NtTraceControl停用会话.cpp`（UTF-8 无 BOM）。它面向防守方与学习者说明 ETW **会话级停用**和 **Provider 级禁用**的区别：`QueryAllTracesW` 枚举当前会话、精确匹配 `<ETW_SESSION_NAME>`，会话模式调用 `ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)` 停止整个会话；`--mode provider` 用 `ControlTraceW(..., EVENT_TRACE_CONTROL_QUERY)` 取 `Wnode.HistoricalContext` 会话句柄，再调用 `EnableTraceEx2(..., EVENT_CONTROL_CODE_DISABLE_PROVIDER, ...)` 只让目标会话不再接收 `<PROVIDER_GUID>` 的事件。卡内同时给出 `ntdll.dll` 原生入口 `NtTraceControl` 的运行时解析、地址与模块路径核验及受版本约束的调用封装，供学习者在靶场对照 `advapi32`/`sechost` 用户态封装与内核控制路径。

安全边界：本卡按任务指定落盘于 `代码卡/ETW/`（与 [EtwEventWriteString 补丁卡](EtwEventWriteString补丁.md) 同目录），不修改系统文件、服务二进制、注册表 Autologger 键或安全产品配置，不注入其他进程，不跨机器控制。默认运行**只读预览**，只有显式 `--execute` 才改会话状态；默认只允许 `CSKF-Lab-` 前缀会话，其他既有会话须另加 `--allow-external`，`EventLog-*`、NT Kernel Logger 等关键会话须再加 `--allow-critical`，且系统本身仍可拒绝。自建实验优先用 `--lab` 让程序以 `CSKF-Lab-*` 名称创建一个不落 `.etl` 文件的实时测试会话并启用虚构测试 Provider，观察后再自动恢复。写卡时**未编译、未运行、未在 Windows 上采集事件**，证据状态为 `文档核对`；下文构建、自检与靶场步骤均为静态核对后的操作说明，不声称实测通过。

配置注入、JSON Lines 日志与退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，文风与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制依据库内 [ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 2、6、8 节、[检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 1、2.1、2.4、4 节及归档的 [ControlTraceW](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/nf-evntrace-controltracew.md)、[EnableTraceEx2](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/nf-evntrace-enabletraceex2.md) 官方文档；原生 `NtTraceControl` 未列入公开 `evntrace.h`，其类编号与缓冲布局按系统版本核对的要求在本卡明确标注。

### 调用链关键约定与易错点

1. **`QueryAllTracesW` 两遍枚举的参数顺序**。清单行简写 `QueryAllTracesW(0, NULL, &count)` 表达的是“先以空数组/零容量探测会话数量并取回 `count`”。本机 Windows SDK 10.0.22621 `shared/evntrace.h` 第 1896–1900 行的真实原型是 `QueryAllTracesW(PEVENT_TRACE_PROPERTIES *PropertyArray, ULONG PropertyArrayCount, PULONG LoggerCount)`，因此首参是数组指针、次参才是容量，源码首调写作 `QueryAllTracesW(nullptr, 0, &count)`；若把 `0` 当第一参数、`NULL` 当第二参数，第三个参数位置也会错位。首调可返回 `ERROR_MORE_DATA`（缓冲不足）或 `ERROR_SUCCESS`；分配 `count` 个独立属性块与指针数组后二次调用，若两次枚举之间会话数增加导致再次 `ERROR_MORE_DATA` 且返回的 `LoggerCount` 变大，程序最多扩容重试 4 次，不强行截断。
2. **`EVENT_TRACE_PROPERTIES` 尾缓冲区与三个容易漏掉的字段**。该结构后紧跟会话名和日志文件名的 UTF-16 字符，内存顺序必须是会话名在前、日志文件名在后；`Wnode.BufferSize` 要包含结构体和两段预留字符串的总字节数，`Wnode.Flags` 设 `WNODE_FLAG_TRACED_GUID`（0x00020000），`LoggerNameOffset` 与 `LogFileNameOffset` 必须是块内合法偏移。本卡每段预留 `1025` 个 `wchar_t`（官方文档会话名/文件名上限各 1024 字符，另留 NUL），读取枚举返回字符串前用分配容量而非只信返回字段做有界扫描。`ControlTraceW` 的 STOP/QUERY 只需 `Wnode.BufferSize`、`Wnode.Guid`、`LoggerNameOffset`、`LogFileNameOffset`，但**私有会话（`EVENT_TRACE_PRIVATE_LOGGER_MODE`）STOP 还须设置 `LogFileMode`**；`Wnode.Guid` 若是 `SystemTraceControlGuid` 则 `InstanceName` 必须是 `KERNEL_LOGGER_NAME`，否则返回 `ERROR_INVALID_PARAMETER`。ETW 控制函数把 Win32 错误码**作为返回值**给出（`ULONG`），不是通过 `GetLastError()` 返回。
3. **`ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)` 的句柄与返回码细节**。归档文档第 94–110 行规定：只要 `InstanceName` 非空，ETW 就忽略 `TraceHandle`，故 `TraceHandle=0` 与名称搭配是官方支持的形态；两者不能同时为空。STOP 成功后原会话句柄失效。特殊返回码 `ERROR_MORE_DATA`（234）在 STOP 时表示 ETW **已经先停止会话**，随后填充输出属性时才发现缓冲不足，不能把它当“没停掉”，应再枚举确认。`ERROR_WMI_INSTANCE_NOT_FOUND`（4201）表示会话已不在运行（退出码 1、`E_NOT_FOUND`）；`ERROR_ACTIVE_CONNECTIONS`（2402）在 STOP 时表示会话已在停止过程中（程序归为暂态 `E_TIMEOUT`/退出码 2）。绝不在 `DllMain` 中停止会话（官方注明可能死锁）。
4. **三组“控制码”分属不同接口，绝不能混传**。`EVENT_TRACE_CONTROL_STOP`（`evntrace.h` 中为 1）是 `ControlTraceW` 第 4 参数 `ControlCode`；`EVENT_CONTROL_CODE_DISABLE_PROVIDER`（`evntrace.h` 第 1432 行定义为 0）是 `EnableTraceEx2` 第 3 参数 `ControlCode`（同名值也是 Provider `EnableCallback` 的启用通知码）；`TraceControlClass` 则是 `NtTraceControl` 第 1 个参数的原生类编号，与 `EVENT_TRACE_CONTROL_*` 数值没有可假设的等价关系。看到数值 `0` 或 `1` 不代表两个接口通用，反汇编对照时必须确认比较指令或参数栈槽属于哪一个参数位置。
5. **`ntdll!NtTraceControl` 与 `advapi32`/`sechost` 模块归属**。`NtTraceControl` 是 `ntdll.dll` 导出的原生系统调用包装函数（返回 `NTSTATUS`，原型形态 `NtTraceControl(TraceControlClass, InputBuffer, InputBufferLength, OutputBuffer, OutputBufferLength)`），不在 `advapi32.dll` 导出中；调用方应经 `GetModuleHandleW(L"ntdll.dll")`（校验路径为系统目录下 `ntdll.dll`）和 `GetProcAddress("NtTraceControl")` 取用户态包装入口，**不要硬编码 syscall number**——库内归档的 SysWhispers `syscall_numbers.json` 就显示 Windows 10 1507 与 2004 的该号不同，且该表未覆盖 Windows 11。相对而言 `QueryAllTracesW`、`ControlTraceW`、`EnableTraceEx2` 是公开 SDK 函数，文档 `req.lib` 在 Windows 8.1 及以上列 `Sechost.lib`、早期列 `Advapi32.lib`，实现/转发分布在 `sechost.dll`、`advapi32.dll` 与 `api-ms-win-eventing-controller-l1-1-*` API 集；程序用 `GetModuleHandleExW(FROM_ADDRESS)` 记录本进程解析到的所属模块文件名，便于在靶场核对实际落点。
6. **原生 `TraceControlClass` 与缓冲布局必须按目标 build 核对**。微软公开 `evntrace.h` 和库内归档官方文档没有给出 `TraceControlClass` 枚举数值表或 `NtTraceControl` 的输入输出结构契约，本卡**不编造**“停止类固定等于某数字”。静态核对方法：在一次性虚拟机上对目标版本的 `sechost.dll`（若导出/转发在 `advapi32.dll` 则一并看）反汇编 `ControlTraceW` 的 STOP 分支，定位它向 `NtTraceControl` 传入的第一个整数、`InputBuffer` 指向的结构及两个长度字段，并核对该版本 `ntdll.dll` 的 `NtTraceControl` 桩与内核侧分支；同时核对停止类输入是单个 `EVENT_TRACE_PROPERTIES` 还是带额外上下文的包装结构。动态核对方法：在快照 VM 调试器中给 `NtTraceControl` 下断点，执行一次授权的 `logman stop <自建会话名> -ets`（仅对自建会话），记录入口 5 个参数与返回 `NTSTATUS`。与 `ControlTraceW` 不同，`NtTraceControl` 没有独立的 `InstanceName` 形参，本卡原生路径会把会话名写入 `LoggerNameOffset` 处并分离输入/输出缓冲；即便如此，`--backend nt --execute` 也强制要求显式 `--nt-class` 和 `--i-verified-nt-class`，且默认只允许 `CSKF-Lab-*` 会话，未核对类编号前仅看 `--selftest` 的导出解析结果即可。
7. **`ERROR_ACCESS_DENIED`、跨登录会话与关键会话停止失败**。`ControlTraceW` 文档第 262–269 行说明：提升管理员、`Performance Log Users` 组成员以及 LocalSystem/LocalService/NetworkService 可控制一般会话，而 NT Kernel Logger 只允许管理员或 LocalSystem 控制；`EnableTraceEx2` 跨进程会话同理要求管理员、`Performance Log Users` 或相应服务账户，或经 `EventAccessControl` 单独授权。本卡为统一教学边界在 `--execute` 时强制检查提升管理员令牌，即使加入 `Performance Log Users` 的普通令牌也只用于只读预览。返回 `ERROR_ACCESS_DENIED`（5）常见于令牌未提升、调用方与被控会话属不同登录会话（如 Session 0 服务会话对交互式用户会话，或会话私有安全描述符限制）、私有/受保护会话或 `Secure Mode`（`TRACELOG_LOG_EVENT` 权限限制）。“EventLog 等关键会话无法停止”分两层：本卡程序守卫先拦截 `EventLog-*`、`EventLog`、`DiagLog`、`NT Kernel Logger`、`GlobalLogger` 等名称；即便在快照 VM 显式加 `--allow-critical` 直调 Win32 API，Windows Event Log 服务（`svchost` 宿主）的会话 ACL、服务自保护/自恢复、`QueryAllTracesW` 可见性或 `EVENT_TRACE_NONSTOPPABLE_MODE`（0x40，官方规定仅 Autologger 支持且会话不可停止）也会导致拒绝、立即重启或找不到实例，具体 Win32 返回码随 build 与服务实现而变，本卡不虚构统一错误码。
8. **只禁用单个 Provider 时用 `EnableTraceEx2`，句柄不能为 0**。`EnableTraceEx2` 文档第 93–101 行要求先 `ControlTraceW` QUERY 会话属性，从返回的 `Wnode.HistoricalContext` 取既有会话句柄；第 184–192 行明确 `TraceHandle == 0` 返回 `ERROR_INVALID_PARAMETER`。调用形态为 `EnableTraceEx2(handle, &guid, EVENT_CONTROL_CODE_DISABLE_PROVIDER, 0, 0, 0, timeoutMs, nullptr)`；`Timeout` 非 0（默认 5000 ms）会等待 Provider 回调完成，`0` 则立即异步返回，而 `ERROR_TIMEOUT`（1460）表示到期时回调尚未完成，配置仍可能在稍后生效。禁用一个 Provider **不会**停止会话本身，也不会注销 Provider 或影响其他会话：现代 manifest/TraceLogging Provider 最多可启用给 8 个会话，legacy classic Provider 只能属于 1 个会话。恢复方面，文档第 311–315 行说明每次调用会**替换**该会话上原有过滤器，因此程序对非 `--lab` 外部会话**不猜测**原 Level/Keyword/Filter 去盲目重启用，只给出人工/快照恢复指引。另注意系统特殊 trace 事件在 Windows 11 之前主要通过 `StartTrace` 的 `EnableFlags` 配置（Win11 起支持经 `EnableTraceEx2` 的部分变化见官方文档），不能一律套普通 Provider 禁用预期。
9. **为什么“返回成功”不等于“观察者看到了事件”，以及内置回滚边界**。Provider 写事件时若没有会话接收，`EventWrite` 也返回 `ERROR_SUCCESS`（见库内 [EventWrite 文档](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)）；同样，停用会话成功后事件断档应由**外部消费者或 `.etl` 增长/实时回调计数**验证，而不是只看 `EventWrite` 返回 0。本卡 `--lab` 会话用 `EVENT_TRACE_REAL_TIME_MODE`（宏值 0x00000100）且 `LogFileNameOffset = 0` 创建，避免像同时给出日志文件名那样被 ETW 额外创建顺序 `.etl` 文件（见 [EVENT_TRACE_PROPERTIES 文档](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntrace/ns-evntrace-event_trace_properties.md) 第 567–573 行）。程序只自动恢复自己用 `--lab` 创建且参数已知的会话和实验室 Provider；对 `--allow-external` 放行的既有外部会话，STOP 后不会自动重启、Provider 禁用后也不会盲写原过滤参数，必须按「清理与回滚」用属主控制器、持久化配置或虚拟机快照恢复。
10. **避免把文档笔记中的硬编码十六进制抄进源码**。库内 `ETW架构与绕过/检测映射.md` 第 22、25 行把 `EVENT_TRACE_REAL_TIME_MODE` 写成 `0x1`、`EVENT_TRACE_PRIVATE_LOGGER_MODE` 写成 `0x80000000`，但官方 [Logging Mode Constants](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/logging-mode-constants.md) 与 SDK `evntrace.h` 分别为 `0x00000100` 和 `0x00000800`（`0x1` 是顺序文件模式）。本卡源码一律使用 SDK 宏名，不用笔记里的十六进制常量；同样，`QueryAllTracesW` 枚举结果用于按名匹配而非按数组下标猜会话身份，因为两次枚举之间会话可能新增或退出。

## 配置、占位符与日志

只列本卡用到的占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2.4 节；`<ETW_SESSION_NAME>`、`<PROVIDER_GUID>` 是清单行指定、D02 第 2 节尚未登记的卡内声明占位符，按 D02 命名与四层优先级规则实现（跨卡复用前应由维护者补登 D02 与 D18，本次按任务要求只写本文件）。`<PROVIDER_GUID>` 仅在 `--mode provider` 中作为禁用目标，在 `--lab` 中作为自建测试 Provider 注册/启用并写探针事件；在非 `--lab` 的 `--mode stop` 中只做格式校验与摘要展示，不用它筛选要停的会话。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式路径不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON；UTF-8 无 BOM、≤1 MiB、顶层对象、无重复键、完整消费无尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于阈值不写 |
| `<ETW_SESSION_NAME>`（清单指定/卡内声明） | string，默认 `CSKF-Lab-EtwSession`；1–1024 个 UTF-16 码元，不含 NUL 与控制字符；会话名比较不区分大小写 | `etw_session_name` | `CSKF_ETW_SESSION_NAME` | `CSKF_ETW_SESSION_NAME_DEFAULT` | `--session-name` | 精确匹配的会话名；`--lab`/`--restore-lab` 强制要求 `CSKF-Lab-` 前缀，其他前缀在 `--execute` 时须 `--allow-external` |
| `<PROVIDER_GUID>`（清单指定/卡内声明） | GUID 字符串，默认 `{B7E14C20-5D3A-4E91-8A62-2F0D9C4E1A73}`（本卡虚构测试 GUID）；接受带或不带花括号的 8-4-4-4-12 十六进制 | `provider_guid` | `CSKF_PROVIDER_GUID` | `CSKF_PROVIDER_GUID_DEFAULT` | `--provider-guid` | `provider` 模式下要禁用的 Provider 控制 GUID；`--lab` 模式下注册并用 `EventWrite` 发自备探针事件 |

本卡自有程序选项（非 D02 占位符）：`--execute`（真正执行动作；缺省为只读预览）、`--mode stop|provider`（默认 `stop`）、`--backend win32|nt`（默认 `win32`；`nt` 仅支持 `stop`）、`--nt-class <整数>`（0–4095，十进制或 `0x` 十六进制，须先在目标 build 核对）、`--i-verified-nt-class`（确认已核对原生类编号）、`--lab`（先创建 `CSKF-Lab-*` 实时测试会话）、`--restore-lab`（配合 `--execute` 启动缺失的或重新启用指定 Provider 到 `CSKF-Lab-*` 会话，不执行停用）、`--allow-external`（放行非 `CSKF-Lab-` 前缀既有会话）、`--allow-critical`（额外放行关键会话名称守卫，仍可能被 OS 拒绝）、`--keep-stopped`（不自动恢复 `--lab` 动作，留待人工复验）、`--timeout-ms <ms>`（1–60000，默认 5000，用于 Provider 回调超时与状态轮询）、`--selftest`（纯离线内存与导出地址自检，不调用任何会话枚举/启停/禁用 API）、`--help`。合并顺序均为命令行 > 环境变量（非空）> JSON 字段 > 编译期宏；JSON 已知字段类型非字符串归 `E_VERIFY`（3）。

隔离靶场 `cskf.json` 示例（仅本卡三个 JSON 字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "etw_session_name": "CSKF-Lab-EtwSession",
  "provider_guid": "{B7E14C20-5D3A-4E91-8A62-2F0D9C4E1A73}",
  "log_level": "INFO"
}
```
条件：只在隔离测试虚拟机临时目录使用，实验后删除，不提交入库；默认配置 `./cskf.json` 不存在时跳过文件层并记 WARN，显式 `--config`/`CSKF_CONFIG` 不存在则退出 1（`E_ARG`）；JSON 不支持注释与尾随逗号。
检测/噪声：读取配置只产生普通文件读取（可能被文件审计记录），不改动 ETW 会话；`config.loaded` 只记录合并后的会话名、规范化 GUID、日志级别、超时与是否加载 JSON，不输出配置文件原文或完整路径。

`stderr` 按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，固定字段 `ts`、`level`、`component`（固定 `etwtrace`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`（0–4）、`msg`（单行 ≤256 字节并按码点边界截断），可选 `err`、`duration_ms`，不新增扩展字段。主要事件名：`config.default_missing`、`config.unknown`、`config.loaded`、`admin.checked`、`nt.export.checked`（DEBUG）、`preview.done`、`selftest.begin`、`selftest.ok`、`lab.started`、`lab.probes_written`、`session.matched`、`session.stop.ok`、`session.stop.more_data_stopped`、`session.left_stopped`、`session.restarted`、`provider.disabled`、`provider.re_enabled`、`lab.probes_after_disable`、`lab.probes_after_restore`、`manual.restore_required`、`provider.left_disabled`、`guard.rejected`、`fatal`。

一条虚构的成功自建会话停用并恢复日志示例（时间戳与耗时为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"etwtrace","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: session=CSKF-Lab-EtwSession log_level=INFO json_loaded=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"etwtrace","event":"lab.started","session_id":"","task_id":"","rc":0,"msg":"lab real-time session started: CSKF-Lab-EtwSession","duration_ms":1}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"etwtrace","event":"session.matched","session_id":"","task_id":"","rc":0,"msg":"matched session via QueryAllTracesW: CSKF-Lab-EtwSession"}
{"ts":"2026-12-23T08:00:00.255Z","level":"INFO","component":"etwtrace","event":"session.stop.ok","session_id":"","task_id":"","rc":0,"msg":"ControlTraceW(STOP) succeeded and session absent from QueryAllTracesW","duration_ms":51}
{"ts":"2026-12-23T08:00:00.420Z","level":"INFO","component":"etwtrace","event":"session.restarted","session_id":"","task_id":"","rc":0,"msg":"lab session restarted and provider re-enabled for clean rollback","duration_ms":12}
```
条件：仅在已授权隔离靶场运行程序并显式重定向 `stderr` 时产生；重定向文件权限仅当前用户可读写，用后删除；每行可用 `jq -c .` 校验。最后一行只在 `--lab` 且未加 `--keep-stopped` 时出现；对 `--allow-external` 的外部会话，程序在停用后写 `manual.restore_required`（WARN）而不是假装已恢复。
检测/噪声：这些 JSONL 是程序自产日志，可被攻击者删除或伪造，**不是系统遥测**，防守方应与 4688/Sysmon 1、ETW 会话枚举及独立消费者计数交叉验证；日志不含真实凭据、令牌、内存地址或 `.etl` 内容。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；默认只读预览完成（未匹配到目标也算预览成功，`matched=0`）；`--execute` 停用/禁用成功且完成预期恢复（或显式 `--keep-stopped`）；`--execute --restore-lab` 成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、空值、`log_level` 非枚举、GUID/会话名格式非法、`--mode`/`--backend` 非法、`--nt-class` 或超时越界、`--backend nt` 缺类编号或核对确认、`--lab` 与非 `CSKF-Lab-` 名称组合、参数互斥（`E_ARG`）；显式配置文件不存在（`E_ARG`）；执行时目标会话未在 `QueryAllTracesW` 中找到或 `ControlTraceW` 返回 `ERROR_WMI_INSTANCE_NOT_FOUND`（`E_NOT_FOUND`） |
| 2 | `E_TIMEOUT` / `E_INTERNAL` | `EnableTraceEx2` 回调等待 `ERROR_TIMEOUT`（结果可能稍后生效）；`ControlTraceW(STOP)` 返回 `ERROR_ACTIVE_CONNECTIONS`（已在停止中）；`NtTraceControl` 非零 `NTSTATUS` 映射为非权限错误、查询/启动会话的非权限系统资源失败（如 `ERROR_NO_SYSTEM_RESOURCES`）、自建会话重启等待超时（`E_TIMEOUT`/`E_INTERNAL`）；未预期 C++ 异常兜底 `E_INTERNAL` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 已知字段非字符串、`ControlTraceW` 返回 `ERROR_INVALID_PARAMETER`/`ERROR_BAD_LENGTH` 或偏移非法、`EnableTraceEx2` 返回 `ERROR_INVALID_PARAMETER`/`ERROR_INVALID_FUNCTION`、STOP 后复查会话仍存在、返回成功但 `HistoricalContext=0`、非 x64 编译、原生入口不在 `ntdll` 映像内（`E_VERIFY`） |
| 4 | `E_PERM` | 执行时当前令牌未提升；OS 返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_PRIVILEGE_NOT_HELD`（1314）（不同登录会话/ACL/受保护会话/NT Kernel Logger 权限）；配置文件读取被拒；本卡守卫拦截非 `CSKF-Lab-` 会话（未加 `--allow-external`）或关键会话（未加 `--allow-critical`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS NtTraceControl停用会话.cpp advapi32.lib`（MSVC 19.3x 及以上，VS 2022 x64 原生工具提示符，Windows SDK 10.0.22621；若所用 SDK 导入库提示 `ControlTraceW`/`StartTraceW` 未解析，把 `sechost.lib` 追加到末尾；输出 `NtTraceControl停用会话.exe`，二进制与 `.obj` 不提交）。

校验：`NtTraceControl停用会话.exe --selftest`（纯离线内存与 `ntdll` 导出地址核对，不调用 `QueryAllTracesW`/`StartTraceW`/`ControlTraceW`/`EnableTraceEx2`/`NtTraceControl`；期望 `stdout` 末行含 `selftest ok`、退出码 0；`stderr` 可用 `2>verify.jsonl` 重定向后以 `jq -c . verify.jsonl` 校验；本卡未编译运行）。

## 代码单元

源码按职责分为 12 段，每段依次是一段解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行 `// NtTraceControl停用会话.cpp 第 n/12 段` 标注注释）即得 `构建：`/`校验：` 命令处理的单文件 `NtTraceControl停用会话.cpp`。所有会话变更操作默认关闭，`wmain` 统一把受控 `CardError` 映射为 D02 退出码与 `fatal` 日志。

### 1. 文件头、编译期默认宏、常量与核心数据结构

本段定义 `_WIN32_WINNT=0x0A00`、Unicode 与精简头文件宏，包含公开 ETW 头文件 `<evntrace.h>`、`<evntprov.h>`，并集中定义四个占位符的编译期默认宏（值均为隔离靶场默认值，不是真实目标）、属性缓冲与名称槽长度、D02 配置文件上限、实验室名称前缀，以及承载配置、选项、会话摘要、缓冲块与受控错误的结构。非 x64 构建在预处理期拒绝。`PropsBuffer` 用固定大小的 `std::vector<BYTE>` 持有原始内存，每次经 `p()` 取当前地址，避免拷贝/移动后保存悬空指针。

`NtTraceControl停用会话.cpp` 第 1/12 段：文件头、默认宏、常量与核心结构定义。

```cpp
// NtTraceControl停用会话.cpp 第 1/12 段：文件头、编译期默认宏、常量与核心数据结构
// R-C2X-198：ETW 会话停用与单 Provider 禁用教学实现（仅已授权隔离靶场）。
// 主链：QueryAllTracesW 两遍枚举 -> 精确匹配会话名 -> ControlTraceW(STOP)；
// 原生核对：GetProcAddress(ntdll, "NtTraceControl") 后按核对过的类编号调用；
// 单 Provider：ControlTraceW(QUERY) 取 Wnode.HistoricalContext -> EnableTraceEx2(DISABLE_PROVIDER)。
// 安全边界：默认只读预览，必须 --execute 才改变会话状态；默认只放行 CSKF-Lab-* 会话。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 API 基线；EnableTraceEx2 最低 Windows 7，本卡限定 Win10/11
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <evntrace.h>
#include <evntprov.h>
#include <winerror.h>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <cwctype>
#include <ctime>
#include <exception>
#include <optional>
#include <string>
#include <utility>
#include <vector>
#ifndef _WIN64
#error "R-C2X-198 requires MSVC x64 build"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_ETW_SESSION_NAME_DEFAULT
#define CSKF_ETW_SESSION_NAME_DEFAULT "CSKF-Lab-EtwSession"  // 仅隔离靶场自建前缀名称
#endif
#ifndef CSKF_PROVIDER_GUID_DEFAULT
#define CSKF_PROVIDER_GUID_DEFAULT "{B7E14C20-5D3A-4E91-8A62-2F0D9C4E1A73}"  // 本卡虚构测试 GUID
#endif
namespace {
// 官方文档规定会话名与日志文件名各最多 1024 字符；每槽多留 1 个 wchar_t 容纳结尾 NUL。
constexpr size_t kSlotChars = 1025;
constexpr ULONG kLoggerOff = static_cast<ULONG>(sizeof(EVENT_TRACE_PROPERTIES));
constexpr ULONG kLogFileOff = kLoggerOff + static_cast<ULONG>(kSlotChars * sizeof(wchar_t));
constexpr ULONG kBlockBytes = static_cast<ULONG>(sizeof(EVENT_TRACE_PROPERTIES) +
                                                 2 * kSlotChars * sizeof(wchar_t));
constexpr size_t kMaxCfgBytes = 1048576;       // D02 配置上限 1 MiB
constexpr ULONG kMaxSessionCount = 4096;      // 防御性枚举上限，超出判 E_VERIFY
constexpr const wchar_t* kLabPrefix = L"CSKF-Lab-";
constexpr uint64_t kProbeKeyword = 0x1ULL;     // 自备测试探针关键字位
// PropsBuffer：一块固定 kBlockBytes 的属性缓冲；p() 按当前 vector 地址计算结构指针。
struct PropsBuffer {
    std::vector<BYTE> bytes;
    PropsBuffer() : bytes(kBlockBytes, 0) {}
    PEVENT_TRACE_PROPERTIES p() { return reinterpret_cast<PEVENT_TRACE_PROPERTIES>(bytes.data()); }
};
// SessionRecord：QueryAllTracesW/ControlTraceW(QUERY) 摘出的安全副本，不持有原始块指针。
struct SessionRecord {
    std::wstring name, logFile;
    GUID wnodeGuid{};
    ULONG logFileMode = 0, eventsLost = 0, realTimeBuffersLost = 0, numberOfBuffers = 0;
    TRACEHANDLE loggerHandle = 0;  // Wnode.HistoricalContext
};
// Options：仅保存命令行解析结果；布尔来源标记决定命令行值是否覆盖下层环境/JSON。
struct Options {
    std::wstring configPath, sessionName, providerGuid, logLevel;
    bool explicitConfig = false, cliSession = false, cliGuid = false, cliLevel = false;
    bool execute = false, selftest = false, lab = false, restoreLab = false, help = false;
    bool keepStopped = false, allowExternal = false, allowCritical = false, verifiedNtClass = false;
    bool hasNtClass = false;
    ULONG ntClass = 0, timeoutMs = 5000;
    std::string mode = "stop", backend = "win32";
};
// Config：四层合并与类型/格式校验后的最终配置。
struct Config {
    std::wstring sessionName;
    GUID providerGuid{};
    std::string providerGuidText, logLevel;
    int logThreshold = 1;
    ULONG timeoutMs = 5000;
    bool jsonLoaded = false;
};
// CardError：把 D02 退出码、E_* 短码与单行原因带到 wmain 统一记录 fatal。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
int g_logThreshold = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；loadConfig 完成后更新
```
条件：见卡头前提；须以 MSVC x64（`_WIN64`）与 Windows SDK 10.0.22621 头文件编译；源码中不直接写入 `<ETW_SESSION_NAME>` 或 `<PROVIDER_GUID>` 尖括号占位字面量，只使用编译期默认宏。
检测/噪声：无独立行为，随主流程（配置、自检与主链）触发；本段只有宏、类型与静态阈值，不调用 Win32/ETW 函数。

### 2. 日志级别、JSON Lines 输出与 UTF-8/UTF-16/GUID 文本工具

本段提供 D02 JSON Lines 日志输出（含按 UTF-8 码点边界截断的 `cutUtf8`、转义 `jsonEscape`、RFC 3339 UTC 毫秒时间戳 `utcNow`）以及严格 UTF-8 校验、`MultiByteToWideChar`/`WideCharToMultiByte` 转换和 `GUID` 解析/格式化纯函数。`parseGuid` 只接受标准 8-4-4-4-12 十六进制与可选成对花括号，输出规范化为小写带花括号文本。

`NtTraceControl停用会话.cpp` 第 2/12 段：JSON Lines 日志、编码与 GUID 文本转换。

```cpp
// NtTraceControl停用会话.cpp 第 2/12 段：JSON Lines 日志与 UTF-8/UTF-16/GUID 文本工具
// levelOf：把 D02 级别名映射为 0..3 阈值；非法枚举返回 -1，由 loadConfig 归 E_ARG(1)。
int levelOf(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；调用方保证输入已是合法 UTF-8。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// cutUtf8：把合法 UTF-8 文本截到不超过 maxBytes，且不切断多字节码点；输入非合法 UTF-8 时只作防御性截断。
std::string cutUtf8(const std::string& s, size_t maxBytes) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t n = c < 0x80 ? 1 : ((c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : 4));
        if (i + n > maxBytes || i + n > s.size()) break;
        i += n;
    }
    return s.substr(0, i);
}
// utcNow：取系统时钟输出 YYYY-MM-DDTHH:MM:SS.mmmZ（UTC，带 Z）；无时区偏移。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ", utc.tm_year + 1900,
                  utc.tm_mon + 1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec,
                  static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：向 stderr 写一条 D02 固定字段 JSON Lines；低于阈值直接丢弃，写失败不影响退出码。
// 可选 err 限长 256 字节，duration_ms 仅在非负时输出；session_id/task_id 按 D02 写空串。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long durationMs = -1) {
    if (lvl < g_logThreshold) return;  // 低于合并后的日志级别阈值
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"etwtrace\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(cutUtf8(msg, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(cutUtf8(err, 256)) + "\"";
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// validUtf8：按 RFC 3629 拒绝截断序列、非续字节、过长编码、超 U+10FFFF 与代理区码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : ((c & 0xF8) == 0xF0 ? 4 : 0));
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// utf8ToWide：严格把合法 UTF-8 转为 UTF-16；输入空串返回空串，非法字节抛 E_VERIFY(3)。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "UTF-8 to UTF-16 conversion failed");
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()),
                             &w[0], n)) throw CardError(3, "E_VERIFY", "UTF-16 buffer write failed");
    return w;
}
// wideToUtf8：把 UTF-16 字符串编码为 UTF-8；空串返回空串，转换失败抛 E_VERIFY(3)。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) throw CardError(3, "E_VERIFY", "UTF-16 to UTF-8 conversion failed");
    std::string s(static_cast<size_t>(n), '\0');
    if (!WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                             &s[0], n, nullptr, nullptr)) throw CardError(3, "E_VERIFY", "UTF-8 write failed");
    return s;
}
// narrowAscii：枚举参数只允许 7 位 ASCII；出现非 ASCII 字符抛 E_ARG(1)，避免本地代码页歧义。
std::string narrowAscii(const std::wstring& w) {
    std::string out;
    for (wchar_t c : w) {
        if (c > 0x7F) throw CardError(1, "E_ARG", "enum option must be ASCII");
        out += static_cast<char>(c);
    }
    return out;
}
// hexDigit：把单个十六进制字符转成 0..15，非法字符返回 -1。
int hexDigit(wchar_t c) {
    if (c >= L'0' && c <= L'9') return c - L'0';
    if (c >= L'a' && c <= L'f') return c - L'a' + 10;
    if (c >= L'A' && c <= L'F') return c - L'A' + 10;
    return -1;
}
// parseGuid：严格解析 8-4-4-4-12 GUID（花括号须成对）；成功写入 g 返回 true，非法返回 false 不改 g。
bool parseGuid(const std::wstring& in, GUID& g) {
    std::wstring s = in;
    if (!s.empty() && s.front() == L'{') {
        if (s.size() < 2 || s.back() != L'}') return false;
        s = s.substr(1, s.size() - 2);
    } else if (!s.empty() && s.back() == L'}') return false;
    if (s.size() != 36) return false;
    for (size_t i = 0; i < 36; ++i) {
        bool dash = (i == 8 || i == 13 || i == 18 || i == 23);
        if (dash ? s[i] != L'-' : hexDigit(s[i]) < 0) return false;
    }
    auto hexAt = [&](size_t pos, size_t len) {
        unsigned v = 0;
        for (size_t k = 0; k < len; ++k) v = (v << 4) | static_cast<unsigned>(hexDigit(s[pos + k]));
        return v;
    };
    GUID out{};
    out.Data1 = hexAt(0, 8); out.Data2 = static_cast<USHORT>(hexAt(9, 4));
    out.Data3 = static_cast<USHORT>(hexAt(14, 4));
    for (int i = 0; i < 8; ++i) {
        size_t pos = i < 2 ? static_cast<size_t>(19 + i * 2) : static_cast<size_t>(24 + (i - 2) * 2);
        out.Data4[i] = static_cast<BYTE>(hexAt(pos, 2));  // Data4 前两字节在 19/21，后六字节在 24/26/28/30/32/34
    }
    g = out;
    return true;
}
// guidText：把 GUID 格式化为小写带花括号字符串，供规范化日志与摘要输出。
std::string guidText(const GUID& g) {
    char b[40];
    std::snprintf(b, sizeof(b), "{%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x}",
                  static_cast<unsigned>(g.Data1), static_cast<unsigned>(g.Data2), static_cast<unsigned>(g.Data3),
                  g.Data4[0], g.Data4[1], g.Data4[2], g.Data4[3],
                  g.Data4[4], g.Data4[5], g.Data4[6], g.Data4[7]);
    return b;
}
```
条件：见卡头前提；`wideToUtf8`/`utf8ToWide` 输入长度须能放入 `int`（本卡配置与名称均限长后调用）；`parseGuid` 中 `Data4` 前两字节取标准 GUID 串偏移 19/21，后六字节跳过连字符取偏移 24/26/28/30/32/34，偏移表不可混写。
检测/噪声：纯内存字符串与编码转换（`emitLog` 仅写 `stderr`）；写 `stderr` 时若被 shell 重定向到磁盘会产生普通文件写入，日志不含令牌、凭据或内存地址。

### 3. 会话名规则、关键会话守卫与 Win32 错误分类

本段定义不区分大小写的宽字符串比较（ETW 会话名在 Windows 10/11 不区分大小写）、名称长度/控制字符约束、关键会话启发式守卫和统一的 `throwWin32` 错误分类。`guardTarget` 在真正动作前执行两道边界：非 `CSKF-Lab-` 前缀必须显式 `--allow-external`，关键会话还必须额外 `--allow-critical`；守卫返回 `E_PERM`（4），与 OS 返回的 `ERROR_ACCESS_DENIED` 用 `err` 前缀原因区分。

`NtTraceControl停用会话.cpp` 第 3/12 段：名称约束、守卫与错误映射。

```cpp
// NtTraceControl停用会话.cpp 第 3/12 段：名称约束、关键会话守卫与 Win32 错误映射
// ieq：宽字符串不区分大小写精确比较；用于会话名匹配（SDK 文档注明会话名不区分大小写）。
bool ieq(const std::wstring& a, const std::wstring& b) { return _wcsicmp(a.c_str(), b.c_str()) == 0; }
// startsIeq：判断 a 是否以宽前缀 prefix 开头（不区分大小写）；空前缀恒真但本卡只用固定非空前缀。
bool startsIeq(const std::wstring& a, const std::wstring& prefix) {
    return a.size() >= prefix.size() && _wcsnicmp(a.c_str(), prefix.c_str(), prefix.size()) == 0;
}
// validSessionName：1..1024 个 UTF-16 码元且不含 NUL/C0 控制字符或 DEL；防止截断宽 API 字符串。
bool validSessionName(const std::wstring& name) {
    if (name.empty() || name.size() > 1024) return false;
    for (wchar_t c : name) if (c < 0x20 || c == 0x7F) return false;
    return true;
}
// isCriticalName：关键/系统会话名称守卫；这是教学防误触启发式名单，不是微软官方“受保护会话”完整定义。
// 同时覆盖 SDK 定义的 EventLog/DiagLog/NT Kernel Logger/GlobalLogger 固定名与 EventLog-* 前缀。
bool isCriticalName(const std::wstring& name) {
    return startsIeq(name, L"EventLog-") || ieq(name, EVENT_LOGGER_NAMEW) ||
           ieq(name, DIAG_LOGGER_NAMEW) || ieq(name, KERNEL_LOGGER_NAMEW) ||
           ieq(name, GLOBAL_LOGGER_NAMEW) || ieq(name, L"Circular Kernel Context Logger");
}
// throwWin32：把 ETW/Win32 API 返回的 ULONG 错误码（不是 GetLastError）归类为 D02 退出码与短码并抛出。
// 覆盖 ERROR_ACCESS_DENIED(5)、ERROR_PRIVILEGE_NOT_HELD(1314)、ERROR_WMI_INSTANCE_NOT_FOUND(4201)、
// ERROR_MORE_DATA 之外的参数/长度错误、ERROR_ACTIVE_CONNECTIONS(2402)、ERROR_TIMEOUT(1460) 等。
[[noreturn]] void throwWin32(const char* op, ULONG e) {
    std::string prefix = std::string(op) + " failed, Win32=" + std::to_string(e) + ": ";
    if (e == ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", std::string(op) + " unexpected zero status");
    if (e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", prefix + "need elevated admin; ACL, different logon session, protected/private session or LocalSystem boundary");
    if (e == ERROR_WMI_INSTANCE_NOT_FOUND)
        throw CardError(1, "E_NOT_FOUND", prefix + "session is not running (or no longer visible)");
    if (e == ERROR_ALREADY_EXISTS)
        throw CardError(1, "E_ARG", prefix + "session name already in use");
    if (e == ERROR_TIMEOUT || e == ERROR_ACTIVE_CONNECTIONS)
        throw CardError(2, "E_TIMEOUT", prefix + "provider callback timeout or session already stopping; state may be transient");
    if (e == ERROR_INVALID_PARAMETER || e == ERROR_BAD_LENGTH)
        throw CardError(3, "E_VERIFY", prefix + "property size, offsets, guid or handle rejected by ETW");
    if (e == ERROR_INVALID_FUNCTION)
        throw CardError(3, "E_VERIFY", prefix + "provider/operation not supported by provider enablement state");
    if (e == ERROR_NOT_ENOUGH_MEMORY || e == ERROR_NO_SYSTEM_RESOURCES)
        throw CardError(2, "E_INTERNAL", prefix + "system memory or trace resource limit");
    throw CardError(2, "E_INTERNAL", prefix + "unexpected controller error");
}
// guardTarget：执行级目标守卫；对会话停用和 Provider 禁用统一生效，并在 nt 后端拦截不安全参数组合。
void guardTarget(const Config& cfg, const Options& o) {
    if (isCriticalName(cfg.sessionName) && !o.allowCritical) {
        emitLog(2, "WARN", "guard.rejected", 4, "critical session blocked by card guard");
        throw CardError(4, "E_PERM", "critical session blocked by guard; use a CSKF-Lab-* session (or --allow-critical only in snapshot VM)");
    }
    if (!startsIeq(cfg.sessionName, kLabPrefix) && !o.allowExternal) {
        emitLog(2, "WARN", "guard.rejected", 4, "non-lab session name blocked by card guard");
        throw CardError(4, "E_PERM", "target is not prefixed CSKF-Lab-; pass --allow-external only after owner/snapshot rollback is ready");
    }
    // 原生后端当前只实现会话停用教学形态；Provider 级操作直接用有公开契约的 EnableTraceEx2。
    if (o.backend == "nt") {
        if (o.mode != "stop") throw CardError(1, "E_ARG", "--backend nt supports --mode stop only");
        if (!o.hasNtClass || !o.verifiedNtClass)
            throw CardError(1, "E_ARG", "--backend nt requires verified --nt-class and --i-verified-nt-class");
    }
}
```
条件：见卡头前提；`isCriticalName` 只按名称匹配，若外部管理员把自建会话命名为 `EventLog-...` 同样会被拦截，反之把安全产品会话起成其他名字也不能被名称守卫识别——所以外部目标一律默认拒绝，须靠 `--allow-external` 与快照兜底。
检测/噪声：守卫拒绝只写 `stderr` 的 `guard.rejected` WARN 日志，不调用 ETW 控制 API；`guard.rejected` 是本程序自产日志，不是 Windows 安全日志事件。

### 4. 最小严格 JSON 对象解析器

本段 `MiniJson` 校验并解析 RFC 8259 顶层对象：拒绝 BOM 外的非 UTF-8 已由上层先做、这里再拒原始控制字符、非法转义、孤立代理项、重复键（含嵌套对象）、超 32 层嵌套和尾随内容；遇到 `NaN`/`Infinity` 等非法字面量时落入不匹配分支返回 false。只提取顶层 `etw_session_name`、`provider_guid`、`log_level` 三个字符串字段，其他键语法校验后跳过并累计 `unknownCount`；已知键的值若不是字符串则先完成语法校验并置 `badType`，由上层区分 `E_JSON`（3）和 `E_VERIFY`（3）。

`NtTraceControl停用会话.cpp` 第 4/12 段：严格 JSON 解析与三字段提取。

```cpp
// NtTraceControl停用会话.cpp 第 4/12 段：最小严格 JSON 对象解析器
// MiniJson：不依赖第三方 JSON 库的单遍递归下降解析器；s 为外部文本引用，解析期间文本须存活。
struct MiniJson {
    const std::string& s;
    size_t p = 0;                  // 当前字节游标
    bool badType = false;          // 已知字段非字符串标记（语法合法但类型错误）
    unsigned unknownCount = 0;     // 顶层未知字段数，仅用于 WARN 计数，不打印字段值
    bool hasSession = false, hasGuid = false, hasLevel = false;
    std::string session, guid, level;
    explicit MiniJson(const std::string& text) : s(text) {}
    // ws：只跳过 RFC 8259 允许的四种空白（空格、Tab、CR、LF），不接受 \v 或 \f。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    // lit：在游标处匹配完整字面量（true/false/null）；成功前移 p，失败不移动游标。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v) != 0) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元写入 out；不足 4 位或含非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            int d = hexDigit(static_cast<unsigned char>(s[p++]));
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理项的码点编码为 1–4 字节 UTF-8 追加到 out；cp=0 产生 NUL 字节供上层长度校验拒绝。
    static void appendUtf8(std::string& out, unsigned int cp) {
        if (cp <= 0x7F) { out += static_cast<char>(cp); return; }
        if (cp <= 0x7FF) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); return; }
        if (cp <= 0xFFFF) {
            out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (cp & 0x3F)); return;
        }
        out += static_cast<char>(0xF0 | (cp >> 18)); out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F));
    }
    // parseString：解析带双引号的 JSON 字符串并解码转义到 out；未闭合、原始控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // JSON 字符串内不允许未转义控制字符
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                unsigned int cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理后必须紧跟 \uDC00..\uDFFF
                    if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                    p += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                appendUtf8(out, cp);
            } else return false;
        }
        return false;
    }
    // digits：消费至少一位 ASCII 数字；空匹配返回 false。
    bool digits() {
        size_t start = p;
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
        return p > start;
    }
    // number：校验 RFC 8259 数值词法（禁止前导零与 NaN/Infinity），不转浮点避免精度差异。
    bool number() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p >= s.size()) return false;
        if (s[p] == '0') ++p; else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // value：校验当前位置的任意 JSON 值语法并递归跳过嵌套；depth 超 32 直接失败防栈耗尽。
    bool value(int depth) {
        if (depth > 32) return false;
        ws(); if (p >= s.size()) return false;
        char c = s[p]; std::string tmp;
        if (c == '"') return parseString(tmp);
        if (c == '{') return object(false, depth + 1);
        if (c == '[') {
            ++p; ws();
            if (p < s.size() && s[p] == ']') { ++p; return true; }
            for (;;) {
                if (!value(depth + 1)) return false;
                ws(); if (p >= s.size()) return false;
                if (s[p] == ',') { ++p; continue; }
                if (s[p] == ']') { ++p; return true; }
                return false;
            }
        }
        if (c == 't') return lit("true");
        if (c == 'f') return lit("false");
        if (c == 'n') return lit("null");
        return number();  // 'N' 等非法字面量首字符自然在 number() 中失败
    }
    // object：解析对象成员；top=true 时提取本卡三个顶层字符串字段，所有对象均拒绝重复键。
    bool object(bool top, int depth) {
        if (depth > 32) return false;
        ws(); if (p >= s.size() || s[p] != '{') return false;
        ++p; ws(); std::vector<std::string> keys;
        if (p < s.size() && s[p] == '}') { ++p; return true; }
        for (;;) {
            ws(); std::string key;
            if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) return false;
            keys.push_back(key); ws();
            if (p >= s.size() || s[p] != ':') return false;
            ++p; ws();
            if (top && (key == "etw_session_name" || key == "provider_guid" || key == "log_level")) {
                // 已知字段：仅当值以双引号起始时提取字符串，否则先验证其语法并标记 badType
                std::string dst;
                if (p < s.size() && s[p] == '"') { if (!parseString(dst)) return false; }
                else { badType = true; if (!value(depth + 1)) return false; }
                if (key == "etw_session_name") { session = dst; hasSession = true; }
                else if (key == "provider_guid") { guid = dst; hasGuid = true; }
                else { level = dst; hasLevel = true; }
            } else {
                // 未知字段只计数、跳过语法值，不保存值内容，避免日志泄露误放秘密
                if (top) ++unknownCount;
                if (!value(depth + 1)) return false;
            }
            ws(); if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; return true; }
            return false;
        }
    }
    // parse：要求顶层为 JSON 对象且完整消费到末尾；调用前须已通过 BOM 与 UTF-8 校验。
    bool parse() { ws(); bool ok = object(true, 1); ws(); return ok && p == s.size(); }
};
```
条件：见卡头前提；输入 `text` 已由 `loadConfig` 限制在 1 MiB 内并通过 `validUtf8`；`MiniJson` 保存文本引用，只在 `loadConfig` 局部作用域内使用。
检测/噪声：纯内存解析，不读文件、不访问注册表或 ETW；解析失败只向上抛 `E_JSON`/`E_VERIFY` 短码，不把非法配置原文写进日志。

### 5. 命令行参数解析与用法说明

本段解析所有程序选项：默认不开启 `--execute`，`--mode`、`--backend`、`--nt-class`、`--timeout-ms` 与各占位符命令行覆盖都在这里做类型与范围初检。缺值、空值、未知参数或数值越界统一抛 `E_ARG`（1）；`--help` 直接返回标记，由 `run` 在读取配置文件前打印帮助并退出 0。

`NtTraceControl停用会话.cpp` 第 5/12 段：命令行解析与帮助文本。

```cpp
// NtTraceControl停用会话.cpp 第 5/12 段：命令行参数解析与帮助
// parseU32W：解析十进制或 0x 前缀十六进制无符号 32 位整数；防乘法溢出，非法时返回 false。
bool parseU32W(const std::wstring& s, ULONG& out) {
    if (s.empty()) return false;
    size_t i = 0; ULONG base = 10, value = 0;
    if (s.size() > 2 && s[0] == L'0' && (s[1] == L'x' || s[1] == L'X')) { base = 16; i = 2; }
    if (i >= s.size()) return false;
    for (; i < s.size(); ++i) {
        int d = base == 16 ? hexDigit(s[i]) : (s[i] >= L'0' && s[i] <= L'9' ? s[i] - L'0' : -1);
        if (d < 0 || value > (0xFFFFFFFFUL - static_cast<ULONG>(d)) / base) return false;
        value = value * base + static_cast<ULONG>(d);
    }
    out = value; return true;
}
// usage：向 stdout 打印用途、选项、四层配置顺序与安全边界；不读配置、不调用系统 API。
void usage() {
    std::wprintf(L"NtTraceControl ETW session lab (R-C2X-198, isolated lab only)\n");
    std::wprintf(L"usage: NtTraceControl停用会话.exe [options]  (default: read-only preview)\n");
    std::wprintf(L"  --execute                 perform session stop or provider disable\n");
    std::wprintf(L"  --mode stop|provider      whole session STOP (default) or one provider disable\n");
    std::wprintf(L"  --backend win32|nt        ControlTraceW (default) or verified ntdll!NtTraceControl\n");
    std::wprintf(L"  --nt-class <u32>          TraceControlClass verified on this exact build (with nt)\n");
    std::wprintf(L"  --i-verified-nt-class     acknowledge class and buffer layout were checked\n");
    std::wprintf(L"  --session-name <name>     <ETW_SESSION_NAME> (default CSKF-Lab-EtwSession)\n");
    std::wprintf(L"  --provider-guid <guid>    <PROVIDER_GUID> for disable or lab provider\n");
    std::wprintf(L"  --lab                     create CSKF-Lab-* real-time session first (needs --execute)\n");
    std::wprintf(L"  --restore-lab             with --execute: start/enable CSKF-Lab-* lab session only\n");
    std::wprintf(L"  --keep-stopped            leave lab result stopped/disabled for manual observation\n");
    std::wprintf(L"  --allow-external          allow existing non-CSKF-Lab- target (manual rollback!)\n");
    std::wprintf(L"  --allow-critical          also bypass critical-name guard (snapshot VM only)\n");
    std::wprintf(L"  --timeout-ms <ms>         provider callback and verify timeout, 1..60000\n");
    std::wprintf(L"  --selftest                offline memory/export check; no session API calls\n");
    std::wprintf(L"  --config <path> --log-level <L> --help\n");
}
// parseArgs：顺序扫描宽 argv；未知/缺值/非法值抛 E_ARG(1)，遇到 --help 提前返回 help 标记。
Options parseArgs(int argc, wchar_t** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        auto need = [&](const char* name) -> std::wstring {
            if (i + 1 >= argc || !argv[i + 1] || !*argv[i + 1])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        if (a == L"--help") { o.help = true; return o; }
        else if (a == L"--execute") o.execute = true;
        else if (a == L"--selftest") o.selftest = true;
        else if (a == L"--lab") o.lab = true;
        else if (a == L"--restore-lab") o.restoreLab = true;
        else if (a == L"--keep-stopped") o.keepStopped = true;
        else if (a == L"--allow-external") o.allowExternal = true;
        else if (a == L"--allow-critical") o.allowCritical = true;
        else if (a == L"--i-verified-nt-class") o.verifiedNtClass = true;
        else if (a == L"--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == L"--session-name") { o.sessionName = need("--session-name"); o.cliSession = true; }
        else if (a == L"--provider-guid") { o.providerGuid = need("--provider-guid"); o.cliGuid = true; }
        else if (a == L"--log-level") { o.logLevel = need("--log-level"); o.cliLevel = true; }
        else if (a == L"--mode") {
            o.mode = narrowAscii(need("--mode"));
            if (o.mode != "stop" && o.mode != "provider") throw CardError(1, "E_ARG", "--mode must be stop or provider");
        } else if (a == L"--backend") {
            o.backend = narrowAscii(need("--backend"));
            if (o.backend != "win32" && o.backend != "nt") throw CardError(1, "E_ARG", "--backend must be win32 or nt");
        } else if (a == L"--nt-class") {
            ULONG v = 0;
            if (!parseU32W(need("--nt-class"), v) || v > 4095) throw CardError(1, "E_ARG", "--nt-class out of range (0..4095)");
            o.ntClass = v; o.hasNtClass = true;
        } else if (a == L"--timeout-ms") {
            ULONG v = 0;
            if (!parseU32W(need("--timeout-ms"), v) || v < 1 || v > 60000) throw CardError(1, "E_ARG", "--timeout-ms out of range (1..60000)");
            o.timeoutMs = v;
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + cutUtf8(wideToUtf8(a), 80));
        }
    }
    if (o.selftest && o.execute) throw CardError(1, "E_ARG", "--selftest cannot be combined with --execute");
    if (o.lab && o.restoreLab) throw CardError(1, "E_ARG", "--lab and --restore-lab are mutually exclusive");
    return o;
}
```
条件：见卡头前提；`--lab`/`--restore-lab` 需与 `--execute` 同用才产生效果（`--restore-lab` 不带 `--execute` 会被当预览处理并在预览分支拒绝其歧义，见第 12 段）；`--selftest` 与 `--execute` 互斥以保证自检绝不改变系统状态。
检测/噪声：解析阶段只读进程命令行数组，不读环境、不访问文件、不枚举会话；未知参数进入 `fatal` 时命令行文本本身已在进程启动阶段可能被 Sysmon 1/4688 记录（与程序自身日志无关）。

### 6. 配置文件读取、严格解析与四层合并

本段按 D02 第 3.2 节顺序实现配置加载：先由 `--config` > `CSKF_CONFIG` > `./cskf.json` 确定路径并区分显式与默认路径，再用 `CreateFileW`/`ReadFile` 读入并限制 1 MiB；显式文件不存在退出 1（`E_ARG`），默认文件不存在跳过文件层并记 WARN，读取被拒退出 4（`E_PERM`）。文件层拒绝 BOM、非 UTF-8、超 1 MiB 与 `MiniJson` 失败（`E_JSON` 3），已知字段非字符串归 `E_VERIFY` 3；随后四个值统一以 UTF-8 中间串按「命令行 > 环境变量 > JSON > 宏」合并，再校验会话名、GUID 与日志级别。

`NtTraceControl停用会话.cpp` 第 6/12 段：配置读取与四层合并。

```cpp
// NtTraceControl停用会话.cpp 第 6/12 段：配置文件读取与四层配置合并
// envW：读取宽字符环境变量；未设置或空值返回空 wstring（D02 规定空值不覆盖已有值）。
std::wstring envW(const wchar_t* name) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (!n) return {};
    std::wstring buf(static_cast<size_t>(n), L'\0');
    DWORD wrote = GetEnvironmentVariableW(name, &buf[0], n);
    if (!wrote || wrote >= n) return {};
    buf.resize(wrote);
    return buf;
}
// readConfigText：只读打开并分块读取配置文件，限制 ≤1 MiB；found 返回是否实际读到文件。
// 默认路径缺失返回空串并令 found=false；显式缺失抛 E_ARG(1)，读取拒绝抛 E_PERM(4)，其他 I/O 抛 E_INTERNAL(2)。
std::string readConfigText(const std::wstring& path, bool explicitPath, bool& found) {
    found = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();  // 文件打开 API 用 GetLastError（与 ETW 控制 API 返回值语义不同）
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit config file not found");
            return {};
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config file read access denied");
        throw CardError(2, "E_INTERNAL", "config CreateFileW failed, Win32=" + std::to_string(e));
    }
    std::string out; char chunk[8192];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, chunk, sizeof(chunk), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config ReadFile access denied");
            throw CardError(2, "E_INTERNAL", "config ReadFile failed, Win32=" + std::to_string(e));
        }
        if (!got) break;
        out.append(chunk, static_cast<size_t>(got));
        if (out.size() > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
    }
    CloseHandle(h); found = true;
    return out;
}
// mergeUtf8：按 CLI > CSKF_* 环境变量 > JSON > 编译期默认宏合并一个字符串值；各来源均统一转 UTF-8。
std::string mergeUtf8(const std::wstring& cliVal, bool cliSet, const wchar_t* envName,
                      bool hasJson, const std::string& jsonVal, const char* macroDefault) {
    if (cliSet) return wideToUtf8(cliVal);
    std::wstring e = envW(envName);
    if (!e.empty()) return wideToUtf8(e);
    if (hasJson) return jsonVal;
    return macroDefault;
}
// loadConfig：完成路径解析、文件读取/JSON 校验、四层合并与字段约束；成功后更新日志阈值并写摘要日志。
Config loadConfig(const Options& o) {
    std::wstring envPath = envW(L"CSKF_CONFIG");
    bool explicitPath = o.explicitConfig || !envPath.empty();
    std::wstring path = !o.configPath.empty() ? o.configPath : (!envPath.empty() ? envPath : utf8ToWide(CSKF_CONFIG_DEFAULT));
    bool found = false;
    std::string text = readConfigText(path, explicitPath, found);
    const std::string emptyObj = "{}";  // 独立具名变量保证引用生命周期覆盖整个函数作用域
    MiniJson json(found ? text : emptyObj);
    // 默认缺失时不解析文件；文件存在（含空文件）时先查 BOM 与 UTF-8 再交解析器
    if (found) {
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        if (!json.parse()) throw CardError(3, "E_JSON", "config JSON invalid, non-object or trailing data");
        if (json.badType) throw CardError(3, "E_VERIFY", "etw_session_name/provider_guid/log_level must be strings");
    }
    Config cfg;
    std::string sUtf8 = mergeUtf8(o.sessionName, o.cliSession, L"CSKF_ETW_SESSION_NAME",
                                  json.hasSession, json.session, CSKF_ETW_SESSION_NAME_DEFAULT);
    cfg.sessionName = utf8ToWide(sUtf8);  // 会话名以 UTF-16 传给 Win32 W API
    if (!validSessionName(cfg.sessionName)) throw CardError(1, "E_ARG", "session name must be 1..1024 chars without control characters");
    std::string gUtf8 = mergeUtf8(o.providerGuid, o.cliGuid, L"CSKF_PROVIDER_GUID",
                                  json.hasGuid, json.guid, CSKF_PROVIDER_GUID_DEFAULT);
    GUID parsed{};
    // 先解析宽字符以兼容非 ASCII 拒绝，再规范化为小写 GUID 文本；非法格式归 E_ARG(1)
    if (!parseGuid(utf8ToWide(gUtf8), parsed)) throw CardError(1, "E_ARG", "provider_guid is not a valid 8-4-4-4-12 GUID");
    cfg.providerGuid = parsed;
    cfg.providerGuidText = guidText(parsed);
    cfg.logLevel = mergeUtf8(o.logLevel, o.cliLevel, L"CSKF_LOG_LEVEL",
                             json.hasLevel, json.level, CSKF_LOG_LEVEL_DEFAULT);
    cfg.logThreshold = levelOf(cfg.logLevel);
    if (cfg.logThreshold < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    g_logThreshold = cfg.logThreshold; cfg.timeoutMs = o.timeoutMs; cfg.jsonLoaded = found;
    // 校验通过并设置过滤阈值后再输出配置阶段 WARN/INFO；未知字段只记数量不记值
    if (!found && !explicitPath)
        emitLog(2, "WARN", "config.default_missing", 0, "default config missing; using defaults/env");
    if (json.unknownCount > 0)
        emitLog(2, "WARN", "config.unknown", 0, "ignored unknown top-level config fields: count=" + std::to_string(json.unknownCount));
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: session=" + sUtf8 + " guid=" + cfg.providerGuidText +
            " log_level=" + cfg.logLevel + " timeout_ms=" + std::to_string(cfg.timeoutMs) +
            " json_loaded=" + (cfg.jsonLoaded ? "1" : "0"));
    return cfg;
}
```
条件：见卡头前提；配置文件必须位于本机可读路径且不超过 1 MiB；程序只读配置文件、从不写回配置，也不把环境变量持久化到用户/系统级。
检测/噪声：读取 `cskf.json` 与 `CSKF_*` 环境变量仅产生文件读取与环境块内存访问；`config.unknown` 只记录未知字段数量，防止把误放凭据的字段值写进日志。

### 7. `EVENT_TRACE_PROPERTIES` 缓冲构造与 `QueryAllTracesW` 两遍枚举

本段实现属性块初始化、写入会话名槽、按块容量有界读取宽字符串，以及 `QueryAllTracesW` 两遍枚举。首调用 `(nullptr, 0, &count)` 探测数量，正式调用前为每个会话分配独立 `PropsBuffer`（总字节数 `kBlockBytes`），把 `p()` 放进指针数组后调用第二次 `QueryAllTracesW`；若两次调用之间会话数量增长返回 `ERROR_MORE_DATA` 并给出更大 `got`，最多扩容重试 4 次。所有字符串在遍历块尾部（以分配大小 `kBlockBytes` 为硬边界）找到 NUL 才接受，杜绝因伪造偏移或未终止字符串越界读取。

`NtTraceControl停用会话.cpp` 第 7/12 段：`EVENT_TRACE_PROPERTIES` 构造与两遍枚举。

```cpp
// NtTraceControl停用会话.cpp 第 7/12 段：属性缓冲初始化与 QueryAllTracesW 两遍枚举
// initProps：清零整个块并设置公开文档要求的 Wnode 与偏移字段；keepLogOffset=false 时 LogFileNameOffset=0（不落 ETL）。
void initProps(PropsBuffer& b, ULONG mode, const GUID& guid, bool keepLogOffset) {
    std::memset(b.bytes.data(), 0, b.bytes.size());
    PEVENT_TRACE_PROPERTIES p = b.p();
    p->Wnode.BufferSize = kBlockBytes;             // 含结构体与两个字符串槽的总字节数
    p->Wnode.Flags = WNODE_FLAG_TRACED_GUID;       // SDK 示例固定要求 0x00020000
    p->Wnode.Guid = guid;                          // 普通会话零 GUID；内核/系统会话复制原值避免 GUID/名称冲突
    p->LoggerNameOffset = kLoggerOff;              // 会话名紧跟在 EVENT_TRACE_PROPERTIES 之后
    p->LogFileNameOffset = keepLogOffset ? kLogFileOff : 0;
    p->LogFileMode = mode;                         // 私有会话 STOP 需要保留该字段
}
// putLoggerName：把名称写入 LoggerNameOffset 槽；ControlTraceW 另用 InstanceName 传名，原生调用只靠缓冲，故两者都写。
void putLoggerName(PropsBuffer& b, const std::wstring& name) {
    if (name.size() >= kSlotChars) throw CardError(3, "E_VERIFY", "session name exceeds reserved slot");
    wchar_t* dst = reinterpret_cast<wchar_t*>(b.bytes.data() + kLoggerOff);
    if (!name.empty()) std::wmemcpy(dst, name.data(), name.size());
    dst[name.size()] = L'\0';  // 显式补 NUL，避免宽字符串 API 越界读取
}
// readWideField：在已分配块 [off, kBlockBytes) 内做有界扫描；偏移落在结构体内、未对齐、越界或无 NUL 均返回 false。
bool readWideField(const PropsBuffer& b, ULONG off, std::wstring& out) {
    if (off < kLoggerOff || ((off - kLoggerOff) % sizeof(wchar_t)) != 0 ||
        off + sizeof(wchar_t) > kBlockBytes) return false;
    const wchar_t* s = reinterpret_cast<const wchar_t*>(b.bytes.data() + off);
    size_t maxChars = (kBlockBytes - off) / sizeof(wchar_t);
    if (maxChars > kSlotChars) maxChars = kSlotChars;
    size_t len = 0;
    while (len < maxChars && s[len] != L'\0') ++len;
    if (len == maxChars) return false;
    out.assign(s, len);  // 不含终止 NUL 复制到 std::wstring
    return true;
}
// queryAllSessions：两遍调用 QueryAllTracesW 返回安全结构副本；只读枚举，不启停或修改任何会话。
// 返回列表受当前权限与私有会话可见性影响；非权限/参数类错误按 throwWin32 归类抛出。
std::vector<SessionRecord> queryAllSessions() {
    ULONG count = 0;
    // 首调探测：第 1 参 PropertyArray=nullptr，第 2 参 PropertyArrayCount=0，第 3 参 &count 接收所需数量
    ULONG st = QueryAllTracesW(nullptr, 0, &count);
    if (st != ERROR_SUCCESS && st != ERROR_MORE_DATA) throwWin32("QueryAllTracesW(probe)", st);
    if (count > kMaxSessionCount) throw CardError(3, "E_VERIFY", "session count exceeds defensive cap");
    if (count == 0) return {};  // 当前无可见会话（或首调返回空计数）
    for (int attempt = 0; attempt < 4; ++attempt) {
        ULONG cap = count;
        if (cap == 0) return {};
        if (cap > kMaxSessionCount) throw CardError(3, "E_VERIFY", "session retry count exceeds cap");
        // blocks 在本轮内不 resize，保证放进 ptrs 的各块地址稳定；每轮重试重新分配干净缓冲
        std::vector<PropsBuffer> blocks(cap);
        std::vector<PEVENT_TRACE_PROPERTIES> ptrs;
        ptrs.reserve(cap);
        for (auto& b : blocks) { initProps(b, 0, GUID{}, true); ptrs.push_back(b.p()); }
        ULONG got = 0;
        // 第二遍（必要时第 3..5 遍）填充属性块；LoggerCount 输出实际写入/需要的会话数
        st = QueryAllTracesW(ptrs.data(), static_cast<ULONG>(cap), &got);
        if (st == ERROR_MORE_DATA && got > cap) { count = got; continue; }  // 枚举期间会话增加，扩容重试
        if (st != ERROR_SUCCESS) throwWin32("QueryAllTracesW", st);
        if (got > cap) throw CardError(3, "E_VERIFY", "QueryAllTracesW returned count above capacity");
        std::vector<SessionRecord> out;
        out.reserve(got);
        for (ULONG i = 0; i < got; ++i) {
            PEVENT_TRACE_PROPERTIES p = blocks[i].p();
            SessionRecord r;
            if (!readWideField(blocks[i], p->LoggerNameOffset, r.name))
                throw CardError(3, "E_VERIFY", "session entry has invalid LoggerNameOffset");
            if (p->LogFileNameOffset == 0) r.logFile.clear();
            else if (!readWideField(blocks[i], p->LogFileNameOffset, r.logFile))
                throw CardError(3, "E_VERIFY", "session entry has invalid LogFileNameOffset");
            r.wnodeGuid = p->Wnode.Guid;
            r.logFileMode = p->LogFileMode;
            r.eventsLost = p->EventsLost;
            r.realTimeBuffersLost = p->RealTimeBuffersLost;
            r.numberOfBuffers = p->NumberOfBuffers;
            r.loggerHandle = static_cast<TRACEHANDLE>(p->Wnode.HistoricalContext);
            out.push_back(std::move(r));
        }
        return out;
    }
    throw CardError(3, "E_VERIFY", "session list kept changing across QueryAllTracesW retries");
}
```
条件：见卡头前提；只读调用 `QueryAllTracesW`，普通用户可读枚举是否完整取决于系统版本与私有会话属性，执行阶段另由管理员检查与目标复查兜底；每个块预留 1025+1025 个宽字符满足官方 STOP/QUERY 空间建议。
检测/噪声：`QueryAllTracesW` 本身是会话控制器查询，不停止会话、不创建 ETL；枚举返回的 `EventsLost`/`RealTimeBuffersLost` 是会话自身统计，后续会用于区分正常丢事件与停用断档。

### 8. 会话匹配、`ControlTraceW(QUERY)` 句柄与 `ntdll!NtTraceControl` 解析

本段提供按名称不区分大小写查找会话、`sessionExists` 复查，以及用 `ControlTraceW(0, name, props, EVENT_TRACE_CONTROL_QUERY)` 从 `Wnode.HistoricalContext` 取有效非零会话句柄的辅助（对应官方 EnableTraceEx2 取句柄步骤）。后半段核对 `ntdll.dll` 实际加载路径为系统目录精确文件、解析 `NtTraceControl` 与 `RtlNtStatusToDosError` 导出并确认地址落在 `ntdll` PE 映像范围内；另用 `GetModuleHandleExW` 报告 `ControlTraceW` 等公开 API 当前解析到的宿主模块文件名，方便在 `advapi32`/`sechost`/API 集之间做版本对照。全程只解析指针，不在此段调用 `NtTraceControl`。

`NtTraceControl停用会话.cpp` 第 8/12 段：会话句柄查询与原生导出解析。

```cpp
// NtTraceControl停用会话.cpp 第 8/12 段：会话查找、属性查询与 ntdll 原生导出解析
// findSession：在枚举结果中按会话名不区分大小写精确匹配；返回独立副本或 nullopt。
std::optional<SessionRecord> findSession(const std::vector<SessionRecord>& all, const std::wstring& name) {
    for (const auto& r : all) if (ieq(r.name, name)) return r;
    return std::nullopt;
}
// sessionExists：重新执行一次只读枚举并检查目标会话是否仍在运行列表中。
bool sessionExists(const std::wstring& name) { return findSession(queryAllSessions(), name).has_value(); }
// controlPropsFor：按已知会话摘要构造 STOP/QUERY 用属性块；私有会话保留 LogFileMode，Guid 复制原值。
PropsBuffer controlPropsFor(const SessionRecord& rec) {
    PropsBuffer b;
    ULONG mode = (rec.logFileMode & EVENT_TRACE_PRIVATE_LOGGER_MODE) ? rec.logFileMode : 0;
    initProps(b, mode, rec.wnodeGuid, true);
    putLoggerName(b, rec.name);
    return b;
}
// querySessionHandle：用名称查询会话属性，从 Wnode.HistoricalContext 取既有会话句柄；为 0 或失败抛错。
// 依据 ControlTraceW/EnableTraceEx2 文档：QUERY 若只取结构内句柄，ERROR_MORE_DATA（字符串输出空间不足）可接受。
TRACEHANDLE querySessionHandle(const SessionRecord& rec) {
    PropsBuffer b = controlPropsFor(rec);
    ULONG st = ControlTraceW(0, rec.name.c_str(), b.p(), EVENT_TRACE_CONTROL_QUERY);
    if (st != ERROR_SUCCESS && st != ERROR_MORE_DATA) throwWin32("ControlTraceW(QUERY)", st);
    TRACEHANDLE h = static_cast<TRACEHANDLE>(b.p()->Wnode.HistoricalContext);
    if (!h) throw CardError(3, "E_VERIFY", "ControlTraceW(QUERY) returned Wnode.HistoricalContext=0");
    return h;
}
// moduleBasenameOf：取函数地址所属已加载模块的文件名（不含目录），用于观察 sechost/advapi32 落点；失败返回 unknown。
std::string moduleBasenameOf(LPCWSTR functionAddress) {
    HMODULE mod = nullptr;
    DWORD flags = GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT;
    if (!GetModuleHandleExW(flags, functionAddress, &mod) || !mod) return "unknown";
    wchar_t path[MAX_PATH] = {};
    DWORD n = GetModuleFileNameW(mod, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return "unknown";
    std::wstring p(path, n), base = p.substr(p.find_last_of(L'\\') + 1);
    return wideToUtf8(base);
}
// inModuleImage：用 PE 头检查指针 p 是否位于模块 [BaseAddress, BaseAddress+SizeOfImage) 内。
bool inModuleImage(HMODULE mod, const void* p) {
    if (!mod || !p) return false;
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(mod);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(reinterpret_cast<const BYTE*>(mod) + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    ULONG_PTR begin = reinterpret_cast<ULONG_PTR>(mod), addr = reinterpret_cast<ULONG_PTR>(p);
    return addr >= begin && addr - begin < nt->OptionalHeader.SizeOfImage;
}
// ntdllFromSystem32：核对已加载 ntdll 路径严格等于系统目录下的 ntdll.dll，拒绝非系统路径同名模块。
HMODULE ntdllFromSystem32() {
    HMODULE mod = GetModuleHandleW(L"ntdll.dll");
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!mod || !GetModuleFileNameW(mod, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH))
        throw CardError(3, "E_VERIFY", "cannot verify ntdll.dll module path");
    std::wstring expected = std::wstring(sys) + L"\\ntdll.dll";
    if (_wcsicmp(path, expected.c_str()) != 0) throw CardError(3, "E_VERIFY", "ntdll.dll path is not System32 ntdll");
    return mod;
}
// 原生函数指针类型：NtTraceControl 返回 NTSTATUS；第 1 参为 TraceControlClass，后 4 参为输入/输出缓冲及长度。
using NtTraceControlFn = NTSTATUS (NTAPI*)(ULONG TraceControlClass, PVOID InputBuffer,
                                           ULONG InputBufferLength, PVOID OutputBuffer, ULONG OutputBufferLength);
using NtStatusToDosFn = ULONG (NTAPI*)(NTSTATUS Status);
// NativeApi：持有解析后的导出指针；resolveNative 只做模块/导出/映像边界核验，不调用原生控制接口。
struct NativeApi {
    HMODULE ntdll = nullptr;
    NtTraceControlFn ntTraceControl = nullptr;
    NtStatusToDosFn statusToDos = nullptr;
};
// resolveNative：解析 NtTraceControl 与 RtlNtStatusToDosError 并确认地址落在 System32 ntdll 映像内。
// 任何导出缺失、路径异常或地址在 ntdll 之外都抛 E_VERIFY(3)；本函数不发起 syscall。
NativeApi resolveNative() {
    NativeApi api;
    api.ntdll = ntdllFromSystem32();
    FARPROC fn = GetProcAddress(api.ntdll, "NtTraceControl");
    FARPROC conv = GetProcAddress(api.ntdll, "RtlNtStatusToDosError");
    if (!fn || !inModuleImage(api.ntdll, reinterpret_cast<const void*>(fn)))
        throw CardError(3, "E_VERIFY", "NtTraceControl export missing or outside ntdll image");
    if (!conv || !inModuleImage(api.ntdll, reinterpret_cast<const void*>(conv)))
        throw CardError(3, "E_VERIFY", "RtlNtStatusToDosError export missing or outside ntdll image");
    api.ntTraceControl = reinterpret_cast<NtTraceControlFn>(fn);
    api.statusToDos = reinterpret_cast<NtStatusToDosFn>(conv);
    return api;
}
```
条件：见卡头前提；`GetModuleHandleExW(FROM_ADDRESS)` 对导入函数地址返回其宿主模块（在 API 集转发环境下为实际加载的 `sechost.dll` 等宿主），文件名仅作观测线索，具体转发关系仍以目标系统反汇编为准。
检测/噪声：本段只读模块/PE 头与查询会话属性（`ControlTraceW(QUERY)`）；不调用 `NtTraceControl`、不改会话配置，导出解析可能出现在 EDR 的导入/导出访问行为统计中但不产生独立事件日志。

### 9. 管理员令牌核对、Provider 启停封装与实验室会话/探针工具

本段实现提升令牌检查（`TokenElevation`）、`EnableTraceEx2` 统一封装、实时实验室会话 `StartTraceW` 创建（含 `ERROR_ALREADY_EXISTS` 有界重试，供停用后自动重启使用）与 `TestProvider` RAII 类。`TestProvider` 用 `<PROVIDER_GUID>` 调 `EventRegister`/`EventUnregister`，探针 `burst` 连续写 3 条 `Level=TRACE_LEVEL_INFORMATION`、`Keyword=0x1` 的无附加负载测试事件并返回 `EventEnabled` 为真的条数；注释明确 `EventWrite` 返回 0 只代表调用成功、`EventEnabled` 还可能被其他监听会话点亮，真实断档必须由外部会话消费者确认。

`NtTraceControl停用会话.cpp` 第 9/12 段：权限核对、Provider 启停与实验室会话辅助。

```cpp
// NtTraceControl停用会话.cpp 第 9/12 段：管理员核对、Provider 封装与实验室会话工具
// isElevated：检查当前进程令牌 TokenElevation；查询失败按未提升处理（execute 前会被拒绝为 E_PERM）。
bool isElevated() {
    HANDLE token = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token) || !token) return false;
    TOKEN_ELEVATION elev{}; DWORD got = 0;
    BOOL ok = GetTokenInformation(token, TokenElevation, &elev, sizeof(elev), &got);
    CloseHandle(token);
    return ok && elev.TokenIsElevated != 0;
}
// enableProviderApi：封装 EnableTraceEx2 的 ENABLE/DISABLE 调用；禁用传 Level/Keyword 0，启用传 Level 5/全关键字。
// Timeout 使用非零 timeoutMs 等待回调完成；任何非 ERROR_SUCCESS 交给 throwWin32 分类（含 ERROR_TIMEOUT）。
void enableProviderApi(TRACEHANDLE session, const GUID& guid, ULONG controlCode,
                       ULONG timeoutMs, const char* op) {
    if (!session) throw CardError(3, "E_VERIFY", "EnableTraceEx2 session handle is zero");
    bool disable = (controlCode == EVENT_CONTROL_CODE_DISABLE_PROVIDER);
    UCHAR level = disable ? 0 : static_cast<UCHAR>(TRACE_LEVEL_VERBOSE);
    ULONGLONG anyKw = disable ? 0 : 0xFFFFFFFFFFFFFFFFULL;
    // EnableParameters=nullptr：不附加过滤器；注意重新 ENABLE 会替换原会话上的过滤参数
    ULONG st = EnableTraceEx2(session, &guid, controlCode, level, anyKw, 0, timeoutMs, nullptr);
    if (st != ERROR_SUCCESS) throwWin32(op, st);
}
// startLabSession：以 EVENT_TRACE_REAL_TIME_MODE 且 LogFileNameOffset=0 启动不落盘实时会话。
// retryBusy=false 供初始创建（撞名即失败，不抢占同名会话）；true 供停止后恢复重试 ERROR_ALREADY_EXISTS。
TRACEHANDLE startLabSession(const Config& cfg, bool retryBusy) {
    auto startTime = std::chrono::steady_clock::now();
    for (;;) {
        PropsBuffer b;
        initProps(b, EVENT_TRACE_REAL_TIME_MODE, GUID{}, false);  // 仅实时模式且无文件名偏移：不创建 .etl
        PEVENT_TRACE_PROPERTIES p = b.p();
        p->BufferSize = 64;      // 每缓冲 64 KB（合法范围 4..16384 KB）
        p->MinimumBuffers = 2;
        p->MaximumBuffers = 16;
        p->FlushTimer = 1;       // 实时会话 1 秒周期刷新，便于外部消费者观察基线探针
        putLoggerName(b, cfg.sessionName);
        TRACEHANDLE session = 0;
        ULONG st = StartTraceW(&session, cfg.sessionName.c_str(), p);
        if (st == ERROR_SUCCESS) {
            if (!session) throw CardError(2, "E_INTERNAL", "StartTraceW succeeded with zero handle");
            emitLog(1, "INFO", "lab.started", 0, "lab real-time session started: " + wideToUtf8(cfg.sessionName));
            return session;
        }
        if (retryBusy && st == ERROR_ALREADY_EXISTS) {
            long long elapsedMs = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::steady_clock::now() - startTime).count();
            if (elapsedMs >= cfg.timeoutMs)
                throw CardError(2, "E_TIMEOUT", "lab session name still busy during restore retry");
            Sleep(50); continue;  // 上轮 STOP 仍在收尾时短暂退避后重建干净属性块重试
        }
        throwWin32("StartTraceW(lab)", st);  // ERROR_ALREADY_EXISTS/权限等已按 throwWin32 映射
    }
}
// TestProvider：RAII 管理当前进程的 EventRegister 句柄；退出或析构自动 EventUnregister，不留持久注册。
class TestProvider {
public:
    explicit TestProvider(const GUID& guid) {
        ULONG st = EventRegister(&guid, nullptr, nullptr, &reg_);
        if (st != ERROR_SUCCESS || !reg_) {
            if (reg_) EventUnregister(reg_);
            reg_ = 0;
            throwWin32("EventRegister(lab)", st);
        }
    }
    TestProvider(const TestProvider&) = delete;             // 禁止拷贝导致重复注销句柄
    TestProvider& operator=(const TestProvider&) = delete;
    ~TestProvider() { if (reg_) { EventUnregister(reg_); reg_ = 0; } }
    // burst：连续发送 3 个自备测试探针；返回 EventEnabled 为真的条数，任一 EventWrite 非零抛错。
    int burst(USHORT firstId) {
        int enabledCount = 0;
        for (USHORT i = 0; i < 3; ++i) {
            EVENT_DESCRIPTOR d{};  // 按字段名赋值，不依赖聚合初始化顺序
            d.Id = static_cast<USHORT>(firstId + i); d.Version = 0; d.Channel = 0;
            d.Level = TRACE_LEVEL_INFORMATION; d.Opcode = 0; d.Task = 0; d.Keyword = kProbeKeyword;
            ULONG st = EventWrite(reg_, &d, 0, nullptr);
            if (st != ERROR_SUCCESS) throwWin32("EventWrite(lab probe)", st);
            if (EventEnabled(reg_, &d)) ++enabledCount;  // 仅是进程内启用位视图，非消费端已收到证明
        }
        return enabledCount;
    }
private:
    REGHANDLE reg_ = 0;
};
```
条件：见卡头前提；`startLabSession` 的 `EVENT_TRACE_REAL_TIME_MODE` 使用 SDK 宏（0x00000100）且 `LogFileNameOffset=0`；`TestProvider` 用于未安装清单的自备测试 GUID 探针，外部实时消费者可按 Provider GUID + EventId 过滤读取原始负载为空的记录，或用 schema 无关计数工具观察。
检测/噪声：`StartTraceW` 与 `EnableTraceEx2(ENABLE_PROVIDER)` 属于库内检测映射第 2.1/2.2 节关注的新建会话和 Provider 启用事件；`EventRegister` 会改变本进程 Provider 注册表（Windows 8+ 上限 2048，本卡每次只注册一个），无跨进程句柄操作。

### 10. 会话停用主链与 `EnableTraceEx2` 单 Provider 禁用

本段实现三条实际动作函数：`stopSessionWin32` 按清单链执行 `ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)` 并处理 `ERROR_MORE_DATA`（先停会话后报缓冲错误）特殊语义与事后枚举复查；`stopSessionNt` 给出经核对类编号后的 `NtTraceControl(TraceControlClass, InputBuffer, InputBufferLength, OutputBuffer, OutputBufferLength)` 调用形态（分离输入/输出缓冲、检查带符号 `NTSTATUS`、经 `RtlNtStatusToDosError` 转换后仍做会话消失复查）；`disableProviderInSession` 先用 QUERY 句柄再显式调用 `EnableTraceEx2(..., EVENT_CONTROL_CODE_DISABLE_PROVIDER, ...)` 并确认会话本体仍在运行。

`NtTraceControl停用会话.cpp` 第 10/12 段：会话停用与单 Provider 禁用执行函数。

```cpp
// NtTraceControl停用会话.cpp 第 10/12 段：停用会话与单 Provider 禁用
// pollSessionGone：在 timeoutMs 内每 50 ms 重新调用只读 QueryAllTracesW，确认目标会话名消失；超时返回 false。
bool pollSessionGone(const std::wstring& name, ULONG timeoutMs) {
    auto t0 = std::chrono::steady_clock::now();
    for (;;) {
        if (!sessionExists(name)) return true;  // 不再出现在活跃会话列表
        long long elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - t0).count();
        if (elapsed >= static_cast<long long>(timeoutMs)) return false;
        Sleep(50);  // 给内核会话线程收尾留出短暂窗口
    }
}
// stopSessionWin32：主链 ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)；InstanceName 非空时句柄 0 合法。
// 成功后再查 QueryAllTracesW 确认停用；ERROR_MORE_DATA 按文档检查是否已先停会话，不能把返回码当最终状态。
void stopSessionWin32(const Config& cfg, const SessionRecord& rec) {
    PropsBuffer b = controlPropsFor(rec);
    auto t0 = std::chrono::steady_clock::now();
    // EVENT_TRACE_CONTROL_STOP 是 ControlTraceW 的 ControlCode（第 4 参），不是 NtTraceControl 的类编号
    ULONG st = ControlTraceW(0, rec.name.c_str(), b.p(), EVENT_TRACE_CONTROL_STOP);
    long long ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count();
    if (st == ERROR_SUCCESS || st == ERROR_MORE_DATA) {
        // 官方文档：STOP 返回 ERROR_MORE_DATA 时会话已在生成输出属性错误之前停止
        if (!pollSessionGone(rec.name, cfg.timeoutMs))
            throw CardError(3, "E_VERIFY", "ControlTraceW(STOP) returned but session still listed");
        if (st == ERROR_MORE_DATA)
            emitLog(2, "WARN", "session.stop.more_data_stopped", 0,
                    "ERROR_MORE_DATA after STOP; re-enumeration confirms session stopped", nullptr, ms);
        else
            emitLog(1, "INFO", "session.stop.ok", 0,
                    "ControlTraceW(STOP) succeeded and session absent from QueryAllTracesW", nullptr, ms);
        return;
    }
    throwWin32("ControlTraceW(STOP)", st);  // 5->E_PERM(4)，4201->E_NOT_FOUND(1)，2402->E_TIMEOUT(2) 等
}
// stopSessionNt：原生 NtTraceControl 等价教学形态；traceClass 必须由调用方在目标 build 反汇编核对后显式传入。
// 因 NtTraceControl 没有 InstanceName 形参，输入块已写入会话名；输入与输出使用不同缓冲避免别名假设。
void stopSessionNt(const Config& cfg, const SessionRecord& rec,
                   const NativeApi& api, ULONG traceClass) {
    PropsBuffer in = controlPropsFor(rec), out;
    initProps(out, in.p()->LogFileMode, rec.wnodeGuid, true);  // 输出块独立初始化 BufferSize
    // 调用形态：NtTraceControl(TraceControlClass, InputBuffer, InputBufferLength, OutputBuffer, OutputBufferLength)
    auto t0 = std::chrono::steady_clock::now();
    NTSTATUS status = api.ntTraceControl(traceClass, in.p(), kBlockBytes, out.p(), kBlockBytes);
    long long ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - t0).count();
    if (status != 0) {
        ULONG win = api.statusToDos(status);  // NTSTATUS 转 Win32 错误码；负数 NTSTATUS 为失败（NT_FAILED）
        bool gone = pollSessionGone(rec.name, cfg.timeoutMs);
        // status>0 为非失败的告警/信息型 NTSTATUS：仅在复查会话确已消失时按完成处理并标 WARN
        if (status > 0 && gone) {
            emitLog(2, "WARN", "session.stop.ok", 0,
                    "NtTraceControl warning status=" + std::to_string(status) +
                    " but session absent on recheck (class=" + std::to_string(traceClass) + ")", nullptr, ms);
            return;
        }
        if (win == ERROR_SUCCESS) win = ERROR_INVALID_PARAMETER;
        std::string op = "NtTraceControl(class=" + std::to_string(traceClass) +
                         ",NTSTATUS=" + std::to_string(status) + ")";
        throwWin32(op.c_str(), win);  // 失败 NTSTATUS 即使会话被并发停掉也不谎报本调用成功
    }
    if (!pollSessionGone(rec.name, cfg.timeoutMs))
        throw CardError(3, "E_VERIFY", "NtTraceControl returned 0 but session still listed");
    emitLog(1, "INFO", "session.stop.ok", 0,
            "NtTraceControl returned 0 and session absent (class=" + std::to_string(traceClass) + ")",
            nullptr, ms);
}
// disableProviderInSession：只禁用 <PROVIDER_GUID> 到目标会话；会话句柄取自 ControlTraceW(QUERY) 的 HistoricalContext。
// Timeout 用非零 cfg.timeoutMs 等待回调；调用后确认会话仍在运行，区分“会话停用”与“单 Provider 断流”。
void disableProviderInSession(const Config& cfg, const SessionRecord& rec) {
    TRACEHANDLE session = querySessionHandle(rec);  // 非零；若为 0 函数内部已抛 E_VERIFY
    ULONG st = EnableTraceEx2(session, &cfg.providerGuid,
                              EVENT_CONTROL_CODE_DISABLE_PROVIDER,  // 固定使用 Provider 控制码宏
                              0, 0, 0, cfg.timeoutMs, nullptr);
    if (st != ERROR_SUCCESS) throwWin32("EnableTraceEx2(DISABLE_PROVIDER)", st);
    if (!sessionExists(rec.name))
        throw CardError(3, "E_VERIFY", "session disappeared during provider disable; outcome indeterminate");
    emitLog(1, "INFO", "provider.disabled", 0,
            "EnableTraceEx2(DISABLE_PROVIDER) succeeded: provider=" + cfg.providerGuidText +
            " session_still_running=1");
}
```
条件：见卡头前提；`stopSessionNt` 只应在已通过目标 build 的 `sechost`/`advapi32` `ControlTraceW` 反汇编或快照调试确认 `--nt-class` 与缓冲结构后使用；`disableProviderInSession` 只应指向自建测试 Provider 或已备份恢复参数的隔离靶场 Provider。
检测/噪声：前两个函数会让目标会话从活跃列表消失并切断所有流向该会话的 Provider 事件；`disableProviderInSession` 只切断 `<PROVIDER_GUID>` 到该会话的事件而会话与其他 Provider 继续工作，直接对应库内检测映射第 2.1、2.4 节的 `ControlTrace(STOP)` 与 `EnableTraceEx2(DISABLE_PROVIDER)` 观测点。

### 11. 实验室恢复守卫、离线自检与 `--restore-lab` 恢复辅助

本段提供实验室恢复 `restoreLabTarget`、只在异常或未主动完成收尾时介入的 `LabGuard` 析构守卫，以及 `--selftest` 离线自检。`restoreLabTarget` 仅允许 `CSKF-Lab-` 前缀目标：会话缺失时重建相同的实时内存会话，再对 `<PROVIDER_GUID>` 执行 `EVENT_CONTROL_CODE_ENABLE_PROVIDER`。`LabGuard` 从不自动触碰外部既有会话（`--allow-external`），因为程序不知道外部会话原始 Provider 列表与过滤器。`runSelfTest` 只检查内存结构、字符串边界、GUID/关键会话判定及 `ntdll` 导出解析，绝不调用 `QueryAllTracesW`、`StartTraceW`、`ControlTraceW`、`EnableTraceEx2` 或 `NtTraceControl`。

`NtTraceControl停用会话.cpp` 第 11/12 段：恢复守卫、离线自检与恢复辅助。

```cpp
// NtTraceControl停用会话.cpp 第 11/12 段：实验室恢复守卫、离线自检与恢复辅助
// restoreLabTarget：恢复 CSKF-Lab- 前缀实验室会话与其测试 Provider；缺失则 StartTraceW，存在则沿用当前会话句柄。
// 注意：只允许实验室前缀会话，避免把“重启用”误用于不属于自己的外部会话。
void restoreLabTarget(const Config& cfg) {
    if (!startsIeq(cfg.sessionName, kLabPrefix))
        throw CardError(1, "E_ARG", "lab restore only accepts CSKF-Lab- session names");
    auto found = findSession(queryAllSessions(), cfg.sessionName);
    TRACEHANDLE h = 0;
    if (!found) {
        h = startLabSession(cfg, false);  // 已被停用则重新创建干净的实时内存会话
        emitLog(1, "INFO", "session.restarted", 0, "lab session restarted for rollback: " + cfg.providerGuidText);
    } else {
        h = querySessionHandle(*found);   // 会话还在（例如只禁用了 Provider）则只恢复 Provider
    }
    enableProviderApi(h, cfg.providerGuid, EVENT_CONTROL_CODE_ENABLE_PROVIDER,
                      cfg.timeoutMs, "EnableTraceEx2(ENABLE_PROVIDER restore)");
    emitLog(1, "INFO", "provider.re_enabled", 0, "lab provider re-enabled: " + cfg.providerGuidText);
}
// LabGuard：异常路径 RAII 守卫；done=true 表示主流程已到达预期收尾状态（含显式 --keep-stopped）。
// 析构不抛异常；仅对本次 --lab 创建的会话/触碰过的实验室 Provider 做恢复，外部会话留给属主/快照回滚。
class LabGuard {
public:
    LabGuard(const Config& c, bool keep) : cfg(c), keepStopped(keep) {}
    ~LabGuard() { if (!done) recover(); }
    bool sessionCreated = false, providerTouched = false, done = false;
private:
    const Config& cfg;
    bool keepStopped = true;
    void recover() noexcept {
        try {
            if (keepStopped) {
                emitLog(2, "WARN", "session.left_stopped", 1, "exception after action with keep-stopped; lab state left for inspection");
                return;
            }
            if (sessionCreated || providerTouched) {
                restoreLabTarget(cfg);
            } else if (done == false) {
                emitLog(2, "WARN", "manual.restore_required", 2, "exit before planned rollback; external targets are never auto-restarted");
            }
        } catch (...) {
            emitLog(2, "WARN", "manual.restore_required", 2, "automatic lab recovery failed; run --execute --restore-lab or revert snapshot");
        }
    }
};
// runSelfTest：离线自检配置值、属性块偏移与字符串边界、守卫分类和 NtTraceControl 导出地址；不改任何会话。
void runSelfTest(const Config& cfg) {
    emitLog(1, "INFO", "selftest.begin", 0, "offline self-test begin (no session APIs)");
    GUID roundTrip{};
    if (!parseGuid(cfg.providerGuidText, roundTrip) || !IsEqualGUID(roundTrip, cfg.providerGuid))
        throw CardError(3, "E_VERIFY", "selftest GUID round-trip mismatch");
    PropsBuffer b;
    initProps(b, EVENT_TRACE_REAL_TIME_MODE, GUID{}, true);
    putLoggerName(b, cfg.sessionName);
    std::wstring back, bad;
    if (!readWideField(b, b.p()->LoggerNameOffset, back) || back != cfg.sessionName)
        throw CardError(3, "E_VERIFY", "selftest logger name slot round-trip failed");
    if (readWideField(b, 2, bad) || b.p()->Wnode.BufferSize != kBlockBytes)
        throw CardError(3, "E_VERIFY", "selftest offset bounds check failed");
    if (!isCriticalName(L"EventLog-System") || !isCriticalName(KERNEL_LOGGER_NAMEW) ||
        isCriticalName(L"CSKF-Lab-EtwSession"))
        throw CardError(3, "E_VERIFY", "selftest critical-name classification failed");
    // 解析 NtTraceControl 导出并核对模块归属，但不调用函数指针，也不调用 QueryAllTracesW/ControlTraceW
    NativeApi native = resolveNative();
    std::string ntOwner = moduleBasenameOf(reinterpret_cast<LPCWSTR>(native.ntTraceControl));
    std::string controlOwner = moduleBasenameOf(reinterpret_cast<LPCWSTR>(&ControlTraceW));
    if (ntOwner != "ntdll.dll" || controlOwner.empty())
        throw CardError(3, "E_VERIFY", "selftest unexpected module owner for ntdll/controller exports");
    emitLog(1, "INFO", "selftest.ok", 0, "selftest passed: config/bounds/guard/exports ok; session_apis_called=0");
    std::printf("selftest ok: guid=%s session_len=%llu nt_owner=ntdll.dll controller_owner=%s session_apis_called=0\n",
                cfg.providerGuidText.c_str(),
                static_cast<unsigned long long>(cfg.sessionName.size()), controlOwner.c_str());
}
```
条件：见卡头前提；`--selftest` 不检查管理员令牌（便于只读验证），调用 `isElevated` 不在自检路径中；`moduleBasenameOf` 在 API 集/导入跳转环境下应返回实现 `ControlTraceW` 的已加载 DLL 名，若返回 `unknown` 自检只判空安全而不强绑 `sechost` 名字。
检测/噪声：`--selftest` 只访问本进程内存、`ntdll.dll` 模块头和只读导出表（可能触发 Sysmon 1 进程启动记录，取决于审计），不启动/停止/查询任何 ETW 会话，不注册 Provider，不产生事件断档。

### 12. 主流程编排（预览、`--lab`、停用/禁用、回滚）与 `wmain` 入口

本段串起整卡：`--help` 最先退出；加载四层配置后若 `--selftest` 直接离线自检；否则解析原生导出指针供记录与后端选择。未加 `--execute` 时只运行只读 `QueryAllTracesW` 预览并输出匹配结果与 `ControlTraceW` 宿主模块名，任何会话状态都不改变。`--execute` 路径先查提升管理员令牌，再跑目标守卫；`--lab` 自建实时会话、启用 `<PROVIDER_GUID>`、注册测试 Provider 并发出 3 条基线探针（等待 1.2 秒覆盖 1 秒 `FlushTimer`）后，**重新执行主链 `QueryAllTracesW` 匹配**，按 `--mode` 与 `--backend` 调会话停用或单 Provider 禁用，最后按是否自建和 `--keep-stopped` 决定自动恢复或输出人工恢复提示。`wmain` 在匿名命名空间外捕获 `CardError`、`std::exception` 与未知异常，输出唯一 `fatal` JSONL 并返回 D02 退出码。

`NtTraceControl停用会话.cpp` 第 12/12 段：整卡运行编排与 `wmain` 入口。

```cpp
// NtTraceControl停用会话.cpp 第 12/12 段：运行编排与 wmain 入口
// run：主流程编排；返回 0 表示达到对应模式预期状态，失败抛 CardError 由 wmain 统一记 fatal。
int run(int argc, wchar_t** argv) {
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; }              // --help 不读配置文件、不查询 ETW
    Config cfg = loadConfig(o);                     // 完成后 g_logThreshold 已按配置更新
    if (o.selftest) { runSelfTest(cfg); return 0; } // 纯离线自检分支（不查令牌、不枚举会话）
    bool elevated = isElevated();
    emitLog(elevated ? 1 : 2, elevated ? "INFO" : "WARN", "admin.checked", elevated ? 0 : 4,
            elevated ? "process token is elevated" : "process token is not elevated; preview allowed, execute denied");
    if (o.restoreLab && !o.execute) throw CardError(1, "E_ARG", "--restore-lab requires --execute");
    NativeApi native = resolveNative();
    emitLog(0, "DEBUG", "nt.export.checked", 0,
            "NtTraceControl export resolved in System32 ntdll; controller host=" +
            moduleBasenameOf(reinterpret_cast<LPCWSTR>(&ControlTraceW)));
    if (!o.execute) {  // 默认只读预览：只调 QueryAllTracesW，绝不调用 START/STOP/DISABLE
        auto all = queryAllSessions();
        auto hit = findSession(all, cfg.sessionName);
        // 用窄 printf 输出 UTF-8，避免 MSVC wprintf 中 %hs/%ls 规则差异
        const std::string hitName = hit ? wideToUtf8(hit->name) : std::string("<none>");
        std::printf("preview: active_sessions=%llu target_matched=%d mode=%s backend=%s\n",
                    static_cast<unsigned long long>(all.size()), hit ? 1 : 0,
                    o.mode.c_str(), o.backend.c_str());
        if (hit) std::printf("matched: name=%s log_file_mode=0x%lx events_lost=%lu rt_buffers_lost=%lu\n",
                             hitName.c_str(), static_cast<unsigned long>(hit->logFileMode),
                             static_cast<unsigned long>(hit->eventsLost),
                             static_cast<unsigned long>(hit->realTimeBuffersLost));
        std::printf("note: read-only preview; no session state changed; provider=%s\n",
                    cfg.providerGuidText.c_str());
        emitLog(1, "INFO", "preview.done", 0, "read-only preview complete: matched=" + std::string(hit ? "1" : "0"));
        return 0;
    }
    if (!elevated) throw CardError(4, "E_PERM", "--execute requires an elevated administrator token");
    if (o.lab && !startsIeq(cfg.sessionName, kLabPrefix))
        throw CardError(1, "E_ARG", "--lab requires CSKF-Lab- prefixed session name");
    if (o.restoreLab) {  // 专用恢复路径：不执行任何 STOP/DISABLE，让实验室会话保持运行
        restoreLabTarget(cfg);
        const std::string restoredName = wideToUtf8(cfg.sessionName);
        std::printf("restore-lab done: session=%s running with provider %s enabled\n",
                    restoredName.c_str(), cfg.providerGuidText.c_str());
        return 0;
    }
    guardTarget(cfg, o);  // 非 CSKF-Lab- 需 --allow-external；关键会话还需 --allow-critical；nt 参数校验
    LabGuard guard(cfg, o.keepStopped);  // 声明在 TestProvider 之前，析构时后于测试句柄注销再尝试恢复
    std::optional<TestProvider> labProv;
    if (o.lab) {  // 先自建完全由本程序掌握参数的实验室会话，避免默认触碰外部产品会话
        if (findSession(queryAllSessions(), cfg.sessionName))
            throw CardError(1, "E_ARG", "lab session name already exists; choose another CSKF-Lab-* name");
        TRACEHANDLE labHandle = startLabSession(cfg, false);  // StartTraceW 返回值即实时会话句柄
        guard.sessionCreated = true;
        enableProviderApi(labHandle, cfg.providerGuid, EVENT_CONTROL_CODE_ENABLE_PROVIDER,
                          cfg.timeoutMs, "EnableTraceEx2(ENABLE_PROVIDER lab setup)");
        guard.providerTouched = true;
        labProv.emplace(cfg.providerGuid); // EventRegister 测试 GUID
        int enabled0 = labProv->burst(10);
        emitLog(1, "INFO", "lab.probes_written", 0,
                "baseline probes written before action; runtime_enabled_count=" + std::to_string(enabled0) +
                " (consumer confirmation required)");
        Sleep(1200);  // 覆盖 1 秒 FlushTimer，给外部实时消费者接收基线探针的时间
    }
    // 正式主链第一步：QueryAllTracesW 枚举并在结果里精确匹配 <ETW_SESSION_NAME>（不区分大小写）
    auto matched = findSession(queryAllSessions(), cfg.sessionName);
    if (!matched) throw CardError(1, "E_NOT_FOUND", "target session not found by QueryAllTracesW");
    emitLog(1, "INFO", "session.matched", 0, "matched target session via QueryAllTracesW: " + wideToUtf8(matched->name));
    guardTarget(cfg, o);  // 匹配成功后再对实际目标配置与 CLI 开关复核一次守卫
    if (o.mode == "provider") {
        disableProviderInSession(cfg, *matched);  // ControlTraceW(QUERY) -> EnableTraceEx2(DISABLE_PROVIDER)
        if (o.lab) {
            int enabledMid = labProv->burst(20);
            emitLog(1, "INFO", "lab.probes_after_disable", 0,
                    "probes written after provider disable; runtime_enabled_count=" + std::to_string(enabledMid));
            if (!o.keepStopped) {
                enableProviderApi(querySessionHandle(*matched), cfg.providerGuid,
                                  EVENT_CONTROL_CODE_ENABLE_PROVIDER, cfg.timeoutMs,
                                  "EnableTraceEx2(ENABLE_PROVIDER lab restore)");
                emitLog(1, "INFO", "provider.re_enabled", 0, "lab provider re-enabled after disable test");
                int enabledEnd = labProv->burst(30);
                emitLog(1, "INFO", "lab.probes_after_restore", 0,
                        "probes written after provider re-enable; runtime_enabled_count=" + std::to_string(enabledEnd));
            } else {
                emitLog(2, "WARN", "provider.left_disabled", 0, "keep-stopped: lab provider left disabled; use --execute --restore-lab");
            }
        } else {
            emitLog(2, "WARN", "manual.restore_required", 1,
                    "external provider left disabled: original level/keywords/filters are not guessed");
        }
        guard.done = true; std::wprintf(L"execute provider mode completed\n"); return 0;
    }
    // 会话停用：Win32 ControlTraceW(STOP) 主链或经核对类编号的 ntdll!NtTraceControl 原生路径
    if (o.backend == "win32") stopSessionWin32(cfg, *matched);
    else stopSessionNt(cfg, *matched, native, o.ntClass);
    if (o.lab) {
        if (!o.keepStopped) {
            restoreLabTarget(cfg);  // 重启同名实时会话并重新启用已知参数的测试 Provider
            int enabledEnd = labProv->burst(40);
            emitLog(1, "INFO", "lab.probes_after_restore", 0,
                    "probes written after session restart; runtime_enabled_count=" + std::to_string(enabledEnd));
        } else {
            emitLog(2, "WARN", "session.left_stopped", 0, "keep-stopped: lab session left stopped; restore with --execute --restore-lab");
        }
    } else {
        emitLog(2, "WARN", "manual.restore_required", 1,
                "external session stopped and NOT auto-restarted; use owner controller, persisted profile or snapshot");
    }
    guard.done = true; std::wprintf(L"execute session stop completed\n"); return 0;
}
}  // namespace
// wmain：Unicode 命令行入口；受控错误透传 D02 退出码与短码，标准/未知异常统一归 E_INTERNAL(2)。
int wmain(int argc, wchar_t** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception",
                (std::string("E_INTERNAL: ") + e.what()).c_str());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```
条件：见卡头前提；自建 `--lab` 自动重启后，先前附着在该会话上的外部实时消费者可能因会话句柄失效而断开，需重新连接消费者核对恢复后的探针；外部 `--allow-external` 会话无论是否 `--keep-stopped` 都不会被程序盲目重启。
检测/噪声：主流程在 `--execute` 时会依次产生自建会话启动、Provider 启用、基线探针、STOP 或 DISABLE_PROVIDER、恢复重启/重启用事件；该“基线出现—停用断档/Provider 断流—恢复重现”的时间窗正是对应检测观测的验证序列，而预览与自检不进入这些阶段。

## 预期行为与失败分支

正常链路（`--backend win32 --mode stop --execute`）：四层合并配置并检查提升管理员令牌 → 目标名称守卫通过 → `QueryAllTracesW(nullptr, 0, &count)` 探测数量 → 分配带尾部字符串空间的 `EVENT_TRACE_PROPERTIES` 块与指针数组并调用 `QueryAllTracesW` → 在返回项中按 `<ETW_SESSION_NAME>` 不区分大小写精确匹配 → 按私有会话规则保留 `LogFileMode` 并构造 STOP 属性块 → `ControlTraceW(0, name, &props, EVENT_TRACE_CONTROL_STOP)` → 通过再次 `QueryAllTracesW` 确认会话名消失。`--lab` 会先自建 `CSKF-Lab-*` 实时会话并产生基线探针，默认在停用验证后自动重启同名实验室会话、重启用测试 Provider 并发出恢复探针。`--mode provider` 则只把 `<PROVIDER_GUID>` 从该会话解绑，目标会话名仍在 `QueryAllTracesW` 中，其他 Provider 事件继续到达。`--backend nt` 只有在显式给定目标 build 核对过的 `--nt-class` 与 `--i-verified-nt-class` 后才走 `NtTraceControl`；程序不给出默认类编号。

| 场景 | 程序行为与预期现象 | 退出码 | 短码 / 关键日志或返回码 |
| --- | --- | --- | --- |
| `--help` | 打印用法退出，不读配置、不查询令牌或会话 | 0 | `E_OK` |
| `--selftest` | 校验配置、GUID、属性块偏移与边界、关键会话名单及 System32 `ntdll` 导出地址；不调用任何会话 API，stdout 末行含 `selftest ok` | 0 | `E_OK`（`selftest.ok`） |
| 默认预览（无 `--execute`） | 只读调用 `QueryAllTracesW`，stdout 输出活跃会话数、`target_matched=0/1` 及命中项 `log_file_mode`/`events_lost`；不改会话状态 | 0 | `E_OK`（`preview.done`） |
| `--lab` 会话停用（默认自动恢复） | 自建 `CSKF-Lab-*` 实时会话并写基线探针 → 枚举匹配 → STOP → 复查会话消失 → 重启会话并重启用测试 Provider → 恢复探针；外部实时消费者需重连会话 | 0 | `E_OK`（`session.stop.ok`/`session.restarted`/`provider.re_enabled`） |
| 加 `--keep-stopped` | `--lab` 结果保持停止（或 Provider 保持禁用）供观察断档；事后用 `--execute --restore-lab` 恢复 | 0 | `E_OK`（`session.left_stopped` 或 `provider.left_disabled`） |
| `--allow-external` 操作外部既有会话 | 停用成功后**不自动重启**；Provider 禁用后也不盲猜原 Level/Keyword/Filter 重启用，明确写人工恢复日志 | 0（动作本身成功时） | `E_OK` + `manual.restore_required`（WARN） |
| 目标会话名不存在、已被他人停止或 `ControlTraceW` 返回 `ERROR_WMI_INSTANCE_NOT_FOUND`（4201） | 正式执行前/调用时不存在目标，不执行任何替代会话匹配（绝不按模糊前缀批量停） | 1 | `E_NOT_FOUND`（`fatal`） |
| 参数非法、缺值、GUID/会话名非法、`--nt-class` 越界、`--backend nt` 未给类编号或未确认核对、`--lab` 名称非 `CSKF-Lab-`、显式配置路径不存在 | 在触碰会话前拒绝；`--lab` 目标名已存在也按参数冲突拒绝，不接管同名旧会话 | 1 | `E_ARG`（`fatal`） |
| 令牌未提升、OS 返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_PRIVILEGE_NOT_HELD`（1314） | 未提升令牌在 `--execute` 前置拒绝；已提升仍返回 5 多见于不同登录会话/会话私有 ACL/受保护会话/Performance Log Users 不足/NT Kernel Logger 非 LocalSystem 或非管理员控制 | 4 | `E_PERM`（`fatal`；`err` 含 Win32=5） |
| 关键会话 `EventLog-*`、`EventLog`、`DiagLog`、NT Kernel Logger、`GlobalLogger`、循环内核上下文记录器 | 默认本卡守卫直接拒绝；即使加 `--allow-critical` 绕过守卫，OS 仍可能因 EventLog 服务 ACL/服务自恢复、`Secure Mode` 或 `EVENT_TRACE_NONSTOPPABLE_MODE`（0x40，仅 Autologger 支持且不可停止）拒绝或立即重启会话，返回码随 build 与属主服务变化，**不保证单一固定错误码** | 4（守卫或未授权）或按实际 OS 错误归类 | `E_PERM` / `E_TIMEOUT` / `E_VERIFY`（以复查列表与消费者状态为准） |
| `ControlTraceW(STOP)` 返回 `ERROR_MORE_DATA`（234） | 按官方文档这是会话已停止后填输出缓冲不足；程序重查列表，确认消失则记 `session.stop.more_data_stopped` WARN 并视为达到停用状态，若仍存在则报 `E_VERIFY` | 0（确认已停）或 3 | `E_OK` 或 `E_VERIFY` |
| `ControlTraceW(STOP)` 返回 `ERROR_ACTIVE_CONNECTIONS`（2402） | 会话已在停止过程中，属暂态；程序不在未确认消失前宣称成功，操作者可稍后只读查询再决定是否重试 | 2 | `E_TIMEOUT`（`fatal`） |
| `EnableTraceEx2` 返回 `ERROR_TIMEOUT`（1460） | 非零 `Timeout` 到期但 Provider 回调未完成；禁用动作仍可能稍后生效，程序报错且不自动盲目重启用，需外部观察会话 Provider 状态 | 2 | `E_TIMEOUT`（`fatal`） |
| `EnableTraceEx2` 句柄为 0 或返回 `ERROR_INVALID_PARAMETER`（87）/`ERROR_INVALID_FUNCTION` | 87 常见于 `TraceHandle=0`（程序已通过 QUERY 校验非零句柄，若会话并发退出仍可能出现）或参数错误；`ERROR_INVALID_FUNCTION` 与 Provider 启用系统/状态有关；特殊系统 trace 标志在 Win11 前也不走普通 Provider 开关 | 3 | `E_VERIFY`（`fatal`） |
| `ControlTraceW` 返回 `ERROR_INVALID_PARAMETER`/`ERROR_BAD_LENGTH` 或枚举块偏移越界 | 属性块大小、偏移、`Wnode.Guid` 与名称不匹配（如误把 `SystemTraceControlGuid` 配非内核会话名）或私有会话字段缺失；程序用独立 1 MiB 外上限有界缓冲降低触发面 | 3 | `E_VERIFY`（`fatal`） |
| 私有会话或跨会话私有 logger | `EVENT_TRACE_PRIVATE_LOGGER_MODE`（宏值 0x00000800）会话与进程/线程边界绑定，跨进程可见性、句柄与控制器权限不同于普通会话；本卡 STOP 已按文档保留其 `LogFileMode`，但仍可能被属主 ACL 拒绝 | 4 或 3 | `E_PERM` / `E_VERIFY` |
| `--backend nt` 调用返回非 0 `NTSTATUS` | 负数 `NTSTATUS`（失败）经 `RtlNtStatusToDosError` 转 Win32 后映射退出码；即使会话因并发原因消失也不谎报本次调用成功；正值告警仅在复查会话确已消失时按 `session.stop.ok` WARN 接受 | 1/2/3/4（按映射码） | 对应 `E_*`，日志含 `class` 与十进制 `NTSTATUS` |
| 配置 JSON 非法、BOM、非 UTF-8、重复键、非对象、超 1 MiB；已知字段非字符串 | 文件层拒绝：前者归 `E_JSON`，字段类型不符归 `E_VERIFY`；配置文件读取被拒归 `E_PERM` | 3（读取被拒 4） | `E_JSON` / `E_VERIFY`（读取被拒 `E_PERM`） |

## 对应检测观测

检测映射在本卡内回填链接到库内现有专题映射（按任务写入边界不改动映射文件本身）：[ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) **第 2.1 节（会话管理 `StartTrace`/`ControlTrace`/`EnableTraceEx2`）**明确列出“安全软件/EDR 会话被 `ControlTrace(0, name, ..., STOP)` 停止或 `EnableTraceEx2(..., EVENT_CONTROL_CODE_DISABLE_PROVIDER, ...)` 关闭”，**第 2.4 节（会话抑制、Provider 禁用）**补充安全产品会话名与 classic 单会话抢占，**第 1 节总览表**把会话启停/Provider 控制面可见性标为高并注明“需内核回调或事件日志”，**第 3.1 节**给出 `logman`/`wevtutil` 命令行方向与 `EventLog-System`/`EventLog-Application` 关联窗口，**第 4 节盲区表**给出 `EventsLost`、INPRIVATE/Filter、classic 抢占与 ETW-TI PPL 的区分。另链接 [内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) **第 2.4 节**（会话状态、`ControlTraceW` 查询结果、`EnableTraceEx2` 返回值及返回 5 的访问失败）与第 3.2 节（ETW 相关会话名线索）。经检索，库内 `Sigma规则` 目录没有针对 Windows `logman stop`/`ControlTraceW` 的现成专用规则文件（只有无关 Linux 规则文本含相似子串），因此本卡**不编造现成规则名**；下方给出可直接转成规则的字段组合，专属规则文件名待维护者补入映射表时回填。

- **目标会话停止后的 ETW 事件断档与会话状态变化**：STOP 成功后目标会话名从 `QueryAllTracesW` 与外部命令 `logman query -ets`（只读核对）中消失；附着在该会话上的实时消费者停止收到新事件（或收到结束/错误通知，取决于消费者实现），原会话句柄失效，文件型会话的 `.etl` 在最终刷新后停止增长。被停会话内**所有**已启用 Provider 的事件同时断流，而不是只有某一个 Provider。若属主服务或守护逻辑自动重建同名会话，会看到“消失→短时间后重现”，此时应比较会话重建前后的属性、消费者是否断开以及 4688/Sysmon 1 中属主进程或新启动的控制进程，不能因会话名后来还在就判定从未被停。**`EventsLost`/`RealTimeBuffersLost` 不保证因主动停用而激增**：它们统计的是会话存活期间缓冲区溢出/投递失败，主动停止是直接不再接收后续事件，所以“无丢包计数上升”不能排除停用；反过来说，非零 `EventsLost` 本身也常来自正常高负载。
- **会话停用、单 Provider 禁用与进程内补丁的三态区分**：这是本卡最重要的检测判读矩阵。① `mode=stop`：会话不在活跃列表，所有 Provider 对该会话均断流；② `--mode provider`：会话仍在活跃列表，其他 Provider 正常流入，只有 `<PROVIDER_GUID>` 对应的事件在该会话消失（Provider 在其他会话仍可能正常发射）；③ 对照同主题卡 [EtwEventWriteString 补丁](EtwEventWriteString补丁.md)、[EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md) 与 [NtTraceEvent 与 EtwEventWriteFull](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)：用户态进程内补丁只影响特定进程特定写入导出，**目标会话仍活跃、其他进程事件仍流入**，不经过会话控制器调用。若同一 Provider 的 ETW 事件消失但 `.NET` EventPipe/进程内 `EventListener`、Sysmon 驱动事件、Security 事件日志或产品内核回调数据仍在，也支持“ETW 链路某一层受干预”而非“事件源行为本身没发生”。注意 classic Provider 只能进 1 个会话、manifest/TraceLogging 最多 8 个会话，正常的新会话启用 classic Provider 也会抢占旧会话接收权（见检测映射 2.4），排查“没收到”时同时看是否有新会话启用同 GUID。
- **`ControlTrace`/`EnableTraceEx2` 与 `NtTraceControl` 调用观测**：公开链 `ControlTraceW`/`EnableTraceEx2` 经 `sechost.dll`/`advapi32.dll`（视版本与 API 集而定）进入 `ntdll` 原生控制层（底层涉及 `NtTraceControl` 控制路径），落点是**本机 ETW 控制器接口**而非网络或远程进程内存。标准 Security 审计与 Sysmon **没有**通用的“某进程调用了 `ControlTraceW`”事件号，ETW-TI（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）的常规进程/线程/镜像/内存类埋点也不等同于记录每次 ETW 会话控制调用，不能写一条 Sysmon 10 或 ETW-TI 内存事件规则就以为覆盖了会话停用。高可信观测来自：EDR/内核驱动或安全产品的 ETW 管理遥测/控制器回调（具体是否暴露 STOP/DISABLE 参数以产品能力为准）、对用户态 `sechost!ControlTraceW`/`advapi32!ControlTraceW`/`EnableTraceEx2`/`ntdll!NtTraceControl` 的钩子遥测（注意 EDR 自保护或第三方钩子也可能改写返回值，须对照内核侧会话实际消失），以及目标机上存在且清单可查的内核 ETW 相关 Provider——对 `Microsoft-Windows-Kernel-ETW` 等 Provider 是否存在及具体事件 ID/字段，应先在目标版本用 `logman query providers` 或 `wevtutil gp <ProviderName>` 核对清单再写规则，本卡不虚构事件 ID。
- **4688 命令行、Sysmon 1 与不同登录会话关联**：直接运行本卡编译产物时，只要启用进程创建审计（Security 4688 且启用“在进程创建事件中包含命令行”策略，或 Sysmon 1），就能看到 `Image`/`New Process Name`、`CommandLine`、父进程（`ParentImage`）、用户/主体 SID 与时间戳；重点组合包括 `--execute`、`--mode provider`、`--session-name` 携带 `EventLog-` 或其他已基线化的关键会话名、`--allow-external`/`--allow-critical`/`--backend nt`/`--nt-class`，以及环境变量间接注入方式下“无参数但目标会话随后停止”的进程（此时 4688 命令行不含会话名，需靠父子进程、进程工作目录、模块导入字符串与后续会话断档关联）。如果攻击者改用 `logman stop <名称> -ets` 等命令行工具，可见 `logman`/`tracelog`/`xperf`/`wevtutil` 命令行特征（对应检测映射 3.1 方向），但**本程序直接调 API 不派生 `logman`**，所以“4688 里没有 logman”绝不能排除停用。跨登录会话场景用 4688 `SubjectLogonId`、Sysmon 1 `LogonId`/`User` 以及目标会话属主进程的 Session ID/服务宿主（Session 0 `svchost.exe` 或安全产品服务）做主体—对象关联。字段与审计前提见 [Windows 日志分析 README](../../../../检测响应/Windows日志分析/README.md) 和 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **Autologger、服务重启与其他非 ETW 遥测**：`ControlTraceW(STOP)` 只停当前运行实例，**不改写** `HKLM\SYSTEM\CurrentControlSet\Control\WMI\Autologger` 持久配置；若目标是 AutoLogger，下次启动或配置刷新时可能按持久设置重新启动（但带 `EVENT_TRACE_NONSTOPPABLE_MODE` 的会话本来就拒绝 STOP）。EventLog 相关会话受 Windows Event Log 服务托管，若服务日志（System 日志中服务控制管理器 7031/7034 或服务自身 Operational 日志，具体以实际恢复行为为准）或进程重启记录与会话断档同时出现，应把“会话控制被拒/被重启”与“服务整体被停”分开判定。Sysmon 11 仅在本程序写重定向日志、读取配置落盘或外部文件型会话写 `.etl` 时出现，本卡自建 `--lab` 实时会话无日志文件名，本身不创建 `.etl`。规则建设入口见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 与误报面**：按清单行对应 **`T1562.006` Indicator Blocking**（Impair Defenses，[官方页](https://attack.mitre.org/techniques/T1562/006/)），语义对应切断防守方依赖的事件指示输入；若同时针对 Windows Event Log 会话/日志服务，可辅以相关技术视角，但本卡主标签保持任务指定的 `T1562.006`。库内 [公开文章与工具选编来源说明](../../../../参考资料/来源说明/红队与对抗/公开文章与工具选编.md) 记录过新版 ATT&CK 对 `T1562` 家族页面的重定向/编号调整，离线引用保留任务指定编号并记录核对日期（2026-12-23）。误报与正常行为基线：管理员/运维正常使用 `logman`/`xperf`/`tracelog`/性能监视器停止自建或排障会话，EDR/采集器升级时重启自身会话（如 SilkETW/krabsetw 的 `StopOnDispose` 或 `ERROR_ALREADY_EXISTS` 先停后启逻辑，见检测映射 2.7），性能工具自动清理同名孤儿会话（见 `EVENT_TRACE_PROPERTIES` 文档第 590–596 行关于清理孤儿会话的建议）。因此高信噪比判据是**非基线进程（或已授权运维窗口外的令牌）+ 指向关键/安全产品会话的 STOP 或 DISABLE_PROVIDER + 随后出现相对基线的事件断档且排除 `EventsLost`/Filter/INPRIVATE**，而不是单凭“会话被停过一次”。专属 Sigma 规则文件在库内尚未收录，规则 ID **待维护者补入检测映射时回填**。

## 清理与回滚

- **本程序自建实验室会话（`--lab`）**：未加 `--keep-stopped` 时程序在正常路径末尾已自动重启同名实时会话并重新启用 `<PROVIDER_GUID>`（Level=5、全关键字 `0xFFFFFFFFFFFFFFFF`）；异常路径由 `LabGuard` 尽力恢复。若出现 `--keep-stopped`、程序被强杀在 STOP 之后或日志提示 `manual.restore_required`，在同目录用管理员 PowerShell 执行恢复（若原始运行用了非默认 `provider_guid` 或非默认配置文件，须一并传回相同 `--provider-guid` 或 `--config`）：
  `.\NtTraceControl停用会话.exe --execute --restore-lab --session-name CSKF-Lab-EtwSession`
  该命令只处理 `CSKF-Lab-` 前缀名称：会话不在则重建实时内存会话，会话在则只对该测试 GUID 执行 `ENABLE_PROVIDER`。恢复后用只读 `logman query -ets` 确认会话名存在，并让外部实时消费者**重新连接**后核对测试探针恢复；原消费者若已在 STOP 时断开，不会因会话重启自动附着。
- **外部既有会话（`--allow-external`）不可盲目一键恢复**：会话停用后必须由原属主控制器重启（安全产品/采集服务自身管理逻辑或重启用命令）；只有当初由 `logman` 持久化保存过配置（非纯内存实时会话）时，才可由管理员核对后用 `logman start <会话名> -ets` 启动，持久化配置可先以不带 `-ets` 的 `logman query <会话名>` 查看。Provider 被 `EnableTraceEx2(DISABLE_PROVIDER)` 禁用后，重启用会替换原有过滤器，只有明确掌握原 Level、`MatchAnyKeyword` 与自定义 Filter 的属主才能无损恢复。对 `EventLog-*` 或安全产品会话，**优先直接回滚一次性测试虚拟机快照**；不要在共享或生产主机上尝试 `Restart-Service EventLog -Force` 或结束安全产品服务来“恢复”——那会扩大影响并产生大量次生事件。
- **只读复验与对照清理**：在管理员终端核对 `logman query -ets` 已回到实验前会话基线（会话名集合一致；对被自动重启的会话确认不是仍然缺失），并用 `NtTraceControl停用会话.exe --session-name CSKF-Lab-EtwSession`（不带 `--execute`）确认 `target_matched` 与预期一致。再次运行 `--execute --restore-lab` 对已正常运行的同名实验室会话只会补启用测试 Provider，不会重复创建同名会话。
- **删除临时产物**：删除编译生成的 `NtTraceControl停用会话.exe`、`.obj`、临时 `cskf.json`、重定向得到的 `verify.jsonl`/`stderr` 日志，以及实验者自己在靶场配置的观察用输出文件（只删自建测试产物，不删取证前仍需保留的证据副本）。仓库中只保留本卡 Markdown，不提交二进制或运行记录。
- **清理临时环境变量与观察配置**：若测试 shell 设置过 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_ETW_SESSION_NAME`、`CSKF_PROVIDER_GUID`，PowerShell 执行 `Remove-Item Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_ETW_SESSION_NAME,Env:CSKF_PROVIDER_GUID -ErrorAction SilentlyContinue`，随后用 `Get-ChildItem Env:CSKF_*` 确认无本卡残留（变量只在当前进程/子进程环境有效，不会写入持久用户环境）。若为了观察启用了 Sysmon 新配置或自建采集会话，恢复备份配置并停掉**自己创建**的观察会话。最彻底的环境回滚是恢复快照并核对快照前导出的会话基线清单。

## 来源与许可

### 库内文件与编写核对依据

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头、代码单元、分段与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（详尽注释）、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02：占位符、四层配置、JSON Lines、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-198 清单行；本次按要求只写本文件，未改清单、README 或检测映射文件）。
- 同目录相邻卡与参考格式：[EtwEventWriteString 补丁](EtwEventWriteString补丁.md)（同目录 ETW 卡格式、相对链接层级与 ATT&CK 观测风格）、[Caldera HTML 接触点](../caldera/HTML接触点.md)（配置/日志/自检分段范例）、[EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）、[NtTraceEvent 与 EtwEventWriteFull](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）。
- 机制与检测映射（均为静态阅读资料，未实测）：[ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 2.1–2.3、6.6–6.7、8 节（控制器/Provider/消费者角色、启用位图、ETW-TI 与控制会话关系、丢失原因和常见误解）、[检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 1、2.1、2.2、2.4、2.5、2.7、3.1、4、5 节（本卡已在「对应检测观测」回填其 2.1/2.4 映射链接，并指出第 22、25 行硬编码十六进制与官方宏值的差异）、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.4 节与 [上游原文说明](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/README.md)、[来源说明：ETW 架构与绕过](../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)、[来源说明：公开文章与工具选编](../../../../参考资料/来源说明/红队与对抗/公开文章与工具选编.md)（ATT&CK 编号版本变动记录）。
- 库内归档官方文档（未改写正文）：
  - [ControlTraceW function](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/nf-evntrace-controltracew.md)：句柄与 `InstanceName` 忽略规则、`HistoricalContext` 取句柄、STOP/QUERY 最小字段与私有会话 `LogFileMode`、`ERROR_MORE_DATA` 先停后报错、权限模型（管理员/Performance Log Users/LocalSystem 与 NT Kernel Logger）、4201/2402 返回码、`DllMain` 禁忌；提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，`ms.date 08/04/2022`。
  - [EnableTraceEx2 function](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/nf-evntrace-enabletraceex2.md)：`TraceHandle` 非零来源、`DISABLE_PROVIDER` 语义、`Timeout` 同步/异步与超时语义、返回码（含 `TraceHandle=0`/`AccessDenied`）、过滤器替换、classic 1 会话与现代 8 会话上限、系统 trace 事件配置差异（Win11 前后）；同一 sdk-api 提交，`ms.date 12/05/2018`。
  - [StartTraceW function](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/nf-evntrace-starttracew.md)、[EVENT_TRACE_PROPERTIES structure](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntrace/ns-evntrace-event_trace_properties.md)（名称大小写不敏感、1024 字符限制、尾部内存顺序与 `LogFileNameOffset=0` 实时模式避免建文件、`EventsLost` 等统计字段；文档 `ms.date 12/05/2018`）、[Logging Mode Constants](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/logging-mode-constants.md)（`REAL_TIME=0x100`、`PRIVATE_LOGGER=0x800`、`NONSTOPPABLE=0x40`、`SECURE_MODE=0x80` 等；`ms.date 06/03/2020`；`bc82a65f…` 提交）、[Event Tracing Sessions](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/event-tracing-sessions.md) 与 [Configuring and Starting an Event Tracing Session](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/configuring-and-starting-an-event-tracing-session.md)（会话数量、特殊会话与 `ControlTrace` 管理；`ms.date 05/31/2018`）。
  - [EventWrite function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)（无会话监听也返回成功）：`sdk-api` 提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c`。
  - SysWhispers 归档数据 [syscall_numbers.json](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers/data/syscall_numbers.json)：`NtTraceControl` 在各 Windows 版本/build 的系统调用号不同，本卡据此只采用 `GetProcAddress` 解析导出包装而不硬编码 SSN；不复制其汇编桩。
- 编写环境 Windows SDK 10.0.22621 本机头文件 `shared/evntrace.h` 与 `shared/wmistr.h`（只读核对，非库内新增归档）：`QueryAllTracesW` 原型（第 1896–1900 行）、`ControlTraceW`（1862–1867）、`EnableTraceEx2`（1993–2002）、`EVENT_TRACE_PROPERTIES` 字段（1196–1222）、`EVENT_TRACE_CONTROL_QUERY/STOP/UPDATE`（0/1/2）与 `EVENT_CONTROL_CODE_DISABLE_PROVIDER=0`（1432）、`EVENT_TRACE_REAL_TIME_MODE=0x00000100`、`EVENT_TRACE_PRIVATE_LOGGER_MODE=0x00000800`、`TRACE_LEVEL_VERBOSE=5`（`evntrace.h`）、`WNODE_FLAG_TRACED_GUID=0x00020000`（`wmistr.h` 第 110 行）与 `KERNEL_LOGGER_NAMEW` 等固定会话名宏。`QueryAllTracesW` 参数顺序与常量值以此头文件交叉确认；`QueryAllTracesW` 官方独立文档正文未在库内归档，首调返回 `ERROR_MORE_DATA`/扩容重试按 Win32 ETW 控制器通用契约与本卡防御式重试逻辑编写，实机返回组合需靶场验证。
- 采集与日志入口：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。

### 官方文档、标准与外部出处

| 标题 | 发布者 | 原始地址 | 版本与取得日期 | 许可 |
| --- | --- | --- | --- | --- |
| ControlTraceW function (evntrace.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-controltracew> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，`ms.date 08/04/2022`；库内取得 2026-12-20，本卡核对 2026-12-23 | 文档 CC BY 4.0；代码示例 MIT（`LICENSE-CODE`） |
| EnableTraceEx2 function (evntrace.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-enabletraceex2> | 同上提交，`ms.date 12/05/2018`；库内取得 2026-12-20，本卡核对 2026-12-23 | 文档 CC BY 4.0；代码示例 MIT |
| StartTraceW function (evntrace.h)；QueryAllTracesW function (evntrace.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-starttracew> ；<https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-queryalltracesw> | `StartTraceW` 库内归档 `ms.date 12/05/2018`；`QueryAllTracesW` URL 见库内 `ControlTraceW` see-also 链接，本卡签名以 SDK 10.0.22621 头文件核对 | 文档 CC BY 4.0；代码示例 MIT |
| EVENT_TRACE_PROPERTIES structure；Logging Mode Constants；Event Tracing Sessions | Microsoft（MicrosoftDocs） | <https://learn.microsoft.com/en-us/windows/win32/api/evntrace/ns-evntrace-event_trace_properties> ；<https://learn.microsoft.com/en-us/windows/win32/etw/logging-mode-constants> ；<https://learn.microsoft.com/en-us/windows/win32/etw/event-tracing-sessions> | 库内归档提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c` 与 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，日期见库内各页 front matter | 文档 CC BY 4.0 |
| Windows SDK 下载（10.0.22621 基线） | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | Windows SDK 10.0.22621、MSVC 19.3x（按 D02 第 8 节基线） | 工具与文档按微软对应许可 |
| MITRE ATT&CK T1562.006 Indicator Blocking（任务指定编号） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> | 编号与标签按 R-C2X-198 清单行；核对日期 2026-12-23（新版站点编号重定向说明见库内来源说明） | CC BY-SA 4.0（编号与名称仅作出处标注） |

`NtTraceControl` 原型与 `TraceControlClass` 属于未在 `evntrace.h` 公开文档化的原生接口：本卡未引用许可不明的第三方头文件源码或固定数值表，只按清单行给出的五参数形态说明调用方式，并把具体 `TraceControlClass` 数值与缓冲布局核验步骤交给目标 Windows build 的 `ntdll`/`sechost`/`advapi32` 反汇编或快照调试。

### 许可

本卡文字与所附 C++17 单文件源码均为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、头文件名、事件 GUID、Windows 错误码与 MITRE ATT&CK 编号、URL 归各自发布方所有，仅作出处标注与事实核对；库内归档 Microsoft 文档按 CC BY 4.0 保留版本与出处，代码示例许可见上游 `LICENSE-CODE`（MIT），本卡代码为独立编写而非复制上游示例。默认 Provider GUID `{B7E14C20-5D3A-4E91-8A62-2F0D9C4E1A73}`、会话名 `CSKF-Lab-EtwSession` 与时间戳均为本卡虚构的隔离靶场占位值，不含真实 C2 地址、公网 IP、令牌、凭据、密钥或真实主机信息。

取得日期：2026-12-23。


