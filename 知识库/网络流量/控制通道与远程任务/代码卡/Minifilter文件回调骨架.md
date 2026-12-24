# Minifilter 文件回调骨架（R-C2X-250）
语言/运行时：C（WDK 10.0.22621，FltMgr 框架，内核模式 x64） ｜ 平台与架构：Windows 10/11 x64 测试签名隔离虚拟机 ｜ 依赖与版本：Windows SDK/WDK 10.0.22621、`fltkernel.h`、`fltkernel.lib`、`ntoskrnl.lib`、MSVC 19.3x（VS 2022 x64 工具集）；`fltmc`、`jq 1.7+`（日志校验） ｜ 前提与权限：管理员或 SYSTEM；测试签名已启用、Secure Boot 关闭；先做 `<SNAPSHOT_NAME>` VM 快照；仅测试签名隔离虚拟机，文件回调只记录不拦截，不挂接或干扰第三方安全产品过滤驱动栈 ｜ 动作：`DriverEntry → FltRegisterFilter(DriverObject, &Registration, &FilterHandle) → FltStartFiltering(FilterHandle)`；预操作回调 `PreCreate(PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext)` 调用 `FltGetFileNameInformation → FltParseFileNameInformation` 记录 `IRP_MJ_CREATE`，对 `IRP_MJ_WRITE`、`IRP_MJ_SET_INFORMATION` 仅观测并返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`；`DriverUnload → FltUnregisterFilter(FilterHandle)`；失败分支：`FltStartFiltering` 返回 `STATUS_FLT_DO_NOT_ATTACH`、`STATUS_FLT_INSTANCE_NAME_COLLISION`，`FltRegisterFilter` 返回 `STATUS_FLT_NOT_SUPPORTED` 或 altitude 冲突；用 `fltmc load <SERVICE_NAME>`、`fltmc unload <FILTER_NAME>`、`fltmc filters` 验证 ｜ 占位符：`<DRIVER_SYS>`、`<SERVICE_NAME>`、`<FILTER_NAME>`、`<ALTITUDE>`、`<LOG_DIR>`、`<SNAPSHOT_NAME>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-250 的完整可编译 WDK C 单文件实现，源文件保存为 `Minifilter文件回调骨架.c`（UTF-8 无 BOM）。它在**已授权、断网、测试签名的隔离 Windows 虚拟机**中演示 FltMgr 微过滤器的最小可观测骨架：注册 `IRP_MJ_CREATE`、`IRP_MJ_WRITE`、`IRP_MJ_SET_INFORMATION` 三个 pre 操作回调，只把操作类型、请求进程 PID、IRQL、规范化文件名与写长度写成 JSON Lines 日志和 `DbgPrintEx`，**不修改 `Data->IoStatus`、不改写 I/O 参数、不返回 `FLT_PREOP_COMPLETE`，全部返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`**，用于防守方理解文件回调的组成、运行条件与检测观测面。

本卡只加载自备教学驱动 `<DRIVER_SYS>`，通过 `fltmc load <SERVICE_NAME>` / `fltmc unload <FILTER_NAME>` / `fltmc filters` 验证挂接与卸载；`<ALTITUDE>` 由 INF 写入服务键的 `Instances\<instance>\Altitude`，**必须避开第三方安全产品过滤驱动栈的 altitude，不挂接或干扰任何第三方 EDR/AV 过滤器**。`<SNAPSHOT_NAME>` 是加载前必须创建的虚拟机快照名；驱动不做持久化（仅按需启动）、不做拦截、不联网、不读取凭据、不包含真实恶意功能。

配置注入、JSON Lines 日志与错误码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元、构建/校验与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与接口核对依据库内 [内核回调与驱动检测·机制与源码拆解](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[拆解注释 03：minispy 微过滤器注册与回调](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/03-minispy-微过滤器注册与回调.md)、[检测映射](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 及 WDK 归档头文件说明。本卡为静态撰写与文档核对，**未编译、未加载驱动、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **注册与启动顺序**。`DriverEntry` 先初始化全局日志与配置，再 `FltRegisterFilter(DriverObject, &Registration, &FilterHandle)` 登记过滤器，最后 `FltStartFiltering(FilterHandle)` 才开始挂接卷并投递 I/O；`FltRegisterFilter` 成功但 `FltStartFiltering` 失败时**必须**调用 `FltUnregisterFilter(FilterHandle)` 回滚，否则过滤器残留。`FLT_REGISTRATION` 不含 altitude 字段，altitude 由 INF 写入 `HKLM\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>\Instances\<instance>\Altitude`；`OperationRegistration` 数组必须以 `{ IRP_MJ_OPERATION_END }` 终止，否则 FltMgr 越界读取。`FLT_REGISTRATION.FilterUnloadCallback` 为 `NULL` 时过滤器**永不可卸载**，因此本卡注册 `CskfFilterUnload` 并在其中返回 `STATUS_SUCCESS`。
2. **卸载路径与回调职责分离**。`FLT_REGISTRATION` 的 `FilterUnloadCallback` 由 FltMgr 在卸载前通知（此处只做日志刷新与关闭）；`DriverObject->DriverUnload` 由 I/O 管理器在卸载时调用，其中执行 `FltUnregisterFilter(FilterHandle)`。两处不得重复调用 `FltUnregisterFilter` 或重复释放同一资源。`fltmc unload <FILTER_NAME>` 用的是 `fltmc filters` 输出的**过滤器名**（默认由服务键 `<SERVICE_NAME>` 派生，故通常与 `<SERVICE_NAME>` 相同），本卡分别保留 `<FILTER_NAME>` 与 `<SERVICE_NAME>` 两个占位符以便命令行核对。
3. **pre 回调的 IRQL 与文件名查询**。`FltGetFileNameInformation(..., FLT_FILE_NAME_QUERY_DEFAULT, ...)` 要求 `IRQL <= APC_LEVEL`；`IRP_MJ_CREATE` 大多在 `PASSIVE_LEVEL` 进入，但其他路径或低层过滤器可能抬高 IRQL。本卡在 `PreCreate` 中先 `KeGetCurrentIrql()` 检查，超过 `APC_LEVEL` 时记 `file.name.skip` 并直接返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`，不强行调用文件名 API。优先 `FLT_FILE_NAME_NORMALIZED | FLT_FILE_NAME_QUERY_DEFAULT`，失败回退 `FLT_FILE_NAME_OPENED | FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP`；二者都失败则记 `file.name.failed` 并照常放行。`FltParseFileNameInformation` 不分配新内存，只填充同一 `PFLT_FILE_NAME_INFORMATION` 的解析视图，成功与失败分支都必须 `FltReleaseFileNameInformation`。
4. **只观测不拦截**。`PreCreate`、`PreWrite`、`PreSetInformation` 都显式置 `*CompletionContext = NULL` 并返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`（不调度 post 回调），且绝不写 `Data->IoStatus.Status`、`Data->IoStatus.Information` 或 `Data->Iopb->Parameters.*`。因此更高 altitude 的过滤器若在 pre 阶段返回 `FLT_PREOP_COMPLETE`，本过滤器根本看不到该 I/O；检测映射必须把“无日志”区分为“未经过该路径”与“被更高层完成”，不能当作操作未发生。
5. **日志落盘与 IRQL 约束**。pre 回调可能运行在 `DISPATCH_LEVEL`，不能直接 `ZwWriteFile`。本卡用非分页环形缓冲 `g_logRing[64]` + `KSPIN_LOCK` 在任意 `IRQL <= DISPATCH_LEVEL` 记录单行 JSON，并排队 `IoQueueWorkItem` 由 `DelayedWorkQueue` 工作者在 `PASSIVE_LEVEL` 追加写 `<LOG_FILE>`；`DbgPrintEx` 在写入环形缓冲时同步输出，便于 DebugView 即时对照。环满时丢弃新行并累计 `g_dropped`（下一次成功刷新记 `log.dropped`），不阻塞 I/O；若 `<LOG_FILE>` 打开失败，`DriverEntry` 直接返回失败状态，不进入过滤栈。
6. **内核配置的四层注入与限制**。内核没有进程当前工作目录，也不能读取用户进程级环境变量，因此 D02 四层在驱动中映射为：① 服务键 `Parameters` 值（驱动侧最高优先级，对应命令行覆盖层）；② 系统环境变量键 `...\Session Manager\Environment` 中的 `CSKF_*`（仅系统级可见）；③ `<CONFIG_FILE>` 指向的绝对 JSON 文件（在 `DriverEntry` 以 `ZwCreateFile`/`ZwReadFile` 读取，≤1 MiB，无 BOM、无重复键、无尾随内容）；④ 编译期 `CSKF_*_DEFAULT` 宏。所有文件路径在内核中规范化为 `\\??\\X:\...` NT 路径；正文提到的用户级 `$env:CSKF_*` 对内核不可见，须写系统级环境变量或 `Parameters` 值。
7. **失败分支的真实来源**。`STATUS_FLT_DO_NOT_ATTACH` 由本卡 `CskfInstanceSetup` 对非 NTFS 卷主动返回，触发于 `FltStartFiltering` 挂接阶段，属正常跳过而非致命错误；`STATUS_FLT_INSTANCE_NAME_COLLISION` 与 altitude 冲突（`STATUS_FLT_INSTANCE_ALTITUDE_COLLISION`）来自 `FltStartFiltering` 创建实例时与既有过滤器冲突，需换 `<ALTITUDE>` 或先卸载冲突过滤器；`STATUS_FLT_NOT_SUPPORTED` 来自 `FltRegisterFilter`（FltMgr 版本不支持）；`STATUS_INVALID_PARAMETER` 来自 `FLT_REGISTRATION.Version` 错误、配置非法或 `<ALTITUDE>` 与实例键不一致。具体 NTSTATUS 数值以 WDK 10.0.22621 `ntstatus.h` 为准。
8. **检测观测与 ATT&CK 核对**。清单行给出 Sysmon 6/7045、`fltmc filters` 新增过滤器与 altitude、FltMgr 相关事件、`DbgPrintEx`/ETW 文件访问日志；ATT&CK `T1014`（Rootkit）与 `T1547.006`（Kernel Modules and Extensions）按清单行核对后作为**风险参照**：本骨架没有隐藏、拦截或持久化行为，只展示微过滤器加载与挂接的可观测面，不把这些技术 ID 当作本卡的实际行为标签。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有 `<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<SERVICE_NAME>`；`<DRIVER_SYS>`、`<FILTER_NAME>`、`<ALTITUDE>`、`<LOG_DIR>`、`<SNAPSHOT_NAME>` 沿用清单行与 D02 命名规则（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。`<DRIVER_SYS>` 与 `<SNAPSHOT_NAME>` 仅用于加载与快照命令，不作为驱动源码常量。

| 占位符 | 类型与默认值（D02 / 本卡） | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `C:\\Lab\\cskf.json`；内核无 CWD，须为绝对路径且 ≤260 字符；由 `Parameters\config_file` > `CSKF_CONFIG` > 宏确定 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 驱动在 `DriverEntry` 以 `ZwCreateFile` 读取的 JSON 配置路径 |
| `<LOG_FILE>`（D02 2.4） | path，默认 `C:\\Lab\\cskf.jsonl`；绝对路径 ≤260 字符，UTF-8 无 BOM，追加写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | JSON Lines 日志文件，由 PASSIVE_LEVEL 工作项刷新 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 日志过滤阈值，低于该级别不写 |
| `<SERVICE_NAME>`（D02 2.7） | string，默认 `cskf-lab-miniflt`；`[A-Za-z0-9_-]`，1–64 字符，不与既有服务重名 | `service_name` | `CSKF_SERVICE_NAME` | `CSKF_SERVICE_NAME_DEFAULT` | `fltmc load <SERVICE_NAME>` 加载的服务名与注册表服务键名 |
| `<FILTER_NAME>`（本卡新增） | string，默认 `cskf-lab-miniflt`；由服务键派生，与 `fltmc filters` 输出一致 | `filter_name` | `CSKF_FILTER_NAME` | `CSKF_FILTER_NAME_DEFAULT` | `fltmc unload <FILTER_NAME>` 使用的过滤器名，仅作核对 |
| `<ALTITUDE>`（本卡新增） | string，默认空；十进制高度字符串，≤9 位数字；由 INF 写入 `Instances\<instance>\Altitude` | `altitude` | `CSKF_ALTITUDE` | `CSKF_ALTITUDE_DEFAULT` | 挂接顺序；不得与第三方过滤驱动冲突；配置值非空时与实例键核对 |
| `<LOG_DIR>`（本卡新增） | path，默认 `C:\\Lab`；绝对路径 ≤260 字符，仅隔离靶场目录 | `log_dir` | `CSKF_LOG_DIR` | `CSKF_LOG_DIR_DEFAULT` | 日志与配置文件所在目录，清理时一并删除 |
| `<DRIVER_SYS>`（本卡新增） | path，仅加载命令使用；自备测试签名 `.sys` 的完整路径，不入库 | —（命令参数） | — | — | `fltmc load <SERVICE_NAME>` 前由 INF/服务键 `ImagePath` 指向的驱动文件 |
| `<SNAPSHOT_NAME>`（本卡新增） | string，仅操作说明使用；隔离虚拟机快照名 | —（操作参数） | — | — | 加载 `<DRIVER_SYS>` 前创建并验证的 VM 快照 |

合并顺序：服务键 `Parameters` 值（驱动侧最高层）> 系统环境变量 `CSKF_*` > `<CONFIG_FILE>` JSON 字段 > 编译期 `CSKF_*_DEFAULT` 宏。`Parameters` 显式指定但 `<CONFIG_FILE>` 缺失/不可读返回 `STATUS_OBJECT_NAME_NOT_FOUND` / `STATUS_ACCESS_DENIED`；默认配置缺失跳过 JSON 层并记 `config.default_missing`；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB 返回 `STATUS_INVALID_PARAMETER`（`E_JSON`/`E_VERIFY`）；字段类型不符、路径非绝对路径、`<ALTITUDE>` 与实例键不一致返回 `STATUS_INVALID_PARAMETER`（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，不含真实主机、凭据与令牌；`<ALTITUDE>` 的实际值以本机 `fltmc filters` 空闲 altitude 为准，示例值 `360123` 仅作格式演示）：

```json
{
  "log_dir": "C:\\Lab",
  "log_file": "C:\\Lab\\cskf.jsonl",
  "log_level": "INFO",
  "service_name": "cskf-lab-miniflt",
  "filter_name": "cskf-lab-miniflt",
  "altitude": "360123"
}
```
条件：仅在隔离靶场 `<LOG_DIR>` 临时目录使用；驱动读取时要求绝对路径并自动加 `\\??\\` 前缀，测试后删除，不提交入库；JSON 不支持注释与尾随逗号，可用 `jq -e . cskf.json >/dev/null` 校验。
检测/噪声：读取配置发生在 `DriverEntry` 的 `ZwCreateFile`/`ZwReadFile`，不产生文件 I/O pre 回调（过滤器尚未 `FltStartFiltering`）；`config.loaded` 只记合并后的名称、altitude 与日志级别，不打印配置文件原文。

`stderr` 对应内核 `DbgPrintEx` 与 `<LOG_FILE>` 均按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `minifilter`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`。事件名：`config.loaded`、`config.default_missing`、`altitude.read`、`log.opened`、`log.dropped`、`filter.register.failed`、`filter.started`、`filter.unload.begin`、`filter.unregistered`、`instance.setup`、`instance.attach.skipped`、`file.create`、`file.name.skip`、`file.name.failed`、`file.write`、`file.set_information`、`fatal`。

一条虚构的成功流程日志示例（时间戳与 altitude 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"minifilter","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config merged: service=cskf-lab-miniflt filter=cskf-lab-miniflt altitude=360123 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"minifilter","event":"filter.started","session_id":"","task_id":"","rc":0,"msg":"FltStartFiltering ok: service=cskf-lab-miniflt altitude=360123"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"minifilter","event":"file.create","session_id":"","task_id":"","rc":0,"msg":"IRP_MJ_CREATE pid=1234 irql=0 name=C:\\Lab\\demo.txt ext=.txt"}
{"ts":"2026-12-23T08:00:00.215Z","level":"INFO","component":"minifilter","event":"file.write","session_id":"","task_id":"","rc":0,"msg":"IRP_MJ_WRITE pid=1234 irql=0","bytes":4096}
{"ts":"2026-12-23T08:00:00.220Z","level":"INFO","component":"minifilter","event":"file.set_information","session_id":"","task_id":"","rc":0,"msg":"IRP_MJ_SET_INFORMATION pid=1234 irql=0 class=4"}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 与 `DbgPrintEx` 均为本驱动自产记录，不写完整文件内容、凭据或真实主机名；`msg` 中文件名按 UTF-8 转义后截断到安全长度。
检测/噪声：日志是本骨架的教学观测输出，不是 Windows 系统遥测；`DbgPrintEx` 需 DebugView 或内核调试器采集，`<LOG_FILE>` 需 `jq -c .` 校验单行 JSON 合法性；环满时会产生 `log.dropped` 并造成事件缺口。

内核驱动没有用户态 `main` 退出码，下表把 `DriverEntry` 的 `NTSTATUS` 映射到 D02 第 5 节退出码分类与短码，供构建/校验脚本与检测对照：

| 退出码 | 短码 | `NTSTATUS` 与触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | `STATUS_SUCCESS`：配置合并、`FltRegisterFilter`、`FltStartFiltering` 全部成功；`CskfInstanceSetup` 对非 NTFS 卷返回 `STATUS_FLT_DO_NOT_ATTACH` 是正常跳过，不影响启动成功 |
| 1 | `E_ARG` | 显式 `<CONFIG_FILE>` 缺失（`STATUS_OBJECT_NAME_NOT_FOUND`）、`FLT_REGISTRATION` 结构与系统不匹配或必填参数非法（`STATUS_INVALID_PARAMETER`） |
| 2 | `E_INTERNAL` | `ExAllocatePool2` 分配失败或工作项/日志初始化失败（`STATUS_INSUFFICIENT_RESOURCES`）；`FltRegisterFilter`/`FltStartFiltering` 返回其他非预期错误 |
| 3 | `E_VERIFY` | `FltRegisterFilter` 返回 `STATUS_FLT_NOT_SUPPORTED`；JSON 语法/BOM/重复键/类型不符、`<ALTITUDE>` 与实例键不一致（`STATUS_INVALID_PARAMETER`）；挂接时 altitude 冲突（`STATUS_FLT_INSTANCE_ALTITUDE_COLLISION`） |
| 4 | `E_PERM` | `<CONFIG_FILE>` 或 `<LOG_FILE>` 打开被拒（`STATUS_ACCESS_DENIED`）；altitude 与既有第三方过滤器冲突导致实例名冲突（`STATUS_FLT_INSTANCE_NAME_COLLISION`，按权限/占用归入 4 并在日志 `err` 写明原状态） |

构建：`msbuild Minifilter文件回调骨架.vcxproj /p:Configuration=Release /p:Platform=x64 /p:TargetPlatformVersion=10.0.22621.0`（WDK 10.0.22621 + VS 2022 x64 工具集；源码为 `Minifilter文件回调骨架.c`，配套 INF 与 `.vcxproj` 由读者按 WDK minifilter 模板生成并填入 `<SERVICE_NAME>`、`<ALTITUDE>`，输出 `<DRIVER_SYS>` 后用隔离靶场测试证书签名；不提交 `.sys`、`.inf` 与证书）。

校验：加载后运行 `fltmc filters`、`fltmc instances`、`fltmc load <SERVICE_NAME>` / `fltmc unload <FILTER_NAME>` 核对过滤器名、altitude 与卸载状态，并用 `jq -c . <LOG_FILE> >/dev/null` 校验 JSON Lines；退出 0 表示格式合法。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// Minifilter文件回调骨架.c 第 n/13 段` 注释）即得 `Minifilter文件回调骨架.c`。pre 回调及其调用链均留在默认非分页代码段，禁止对这些函数使用 `#pragma alloc_text(PAGE, ...)`；`DriverEntry` 与配置加载函数只在 `PASSIVE_LEVEL` 执行。

### 1. 文件头、编译期默认宏与全局状态

本段给出 WDK 头文件、编译期默认宏（对应 D02 编译层）、日志级别阈值、受控配置结构、非分页环形日志槽、全局句柄与回调原型前置声明。`g_config` 位于非分页全局数据，既不受文件回调影响，也不需要额外上下文分配；所有默认值仅指向隔离靶场目录。

```c
// Minifilter文件回调骨架.c 第 1/13 段：文件头、编译期默认宏与全局状态
// R-C2X-250 教学骨架：FltMgr 微过滤器只记录 IRP_MJ_CREATE/WRITE/SET_INFORMATION，
// 不拦截、不修改 I/O 参数；仅用于测试签名隔离虚拟机。
#define WIN32_LEAN_AND_MEAN
#include <fltkernel.h>      // WDK 10.0.22621：FltMgr、Zw*、Rtl* 与内核类型
#include <ntstrsafe.h>      // RtlStringCbPrintfA：有界格式化，避免缓冲区溢出

// 编译期默认宏对应 D02 第 2 节默认值；路径均为隔离靶场示例，不含真实主机信息。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT L"C:\\Lab\\cskf.json"
#endif
#ifndef CSKF_LOG_DIR_DEFAULT
#define CSKF_LOG_DIR_DEFAULT L"C:\\Lab"
#endif
#ifndef CSKF_LOG_FILE_DEFAULT
#define CSKF_LOG_FILE_DEFAULT L"C:\\Lab\\cskf.jsonl"
#endif
#ifndef CSKF_SERVICE_NAME_DEFAULT
#define CSKF_SERVICE_NAME_DEFAULT "cskf-lab-miniflt"
#endif
#ifndef CSKF_FILTER_NAME_DEFAULT
#define CSKF_FILTER_NAME_DEFAULT "cskf-lab-miniflt"
#endif
#ifndef CSKF_ALTITUDE_DEFAULT
#define CSKF_ALTITUDE_DEFAULT ""
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// 静态容量上限：配置 1 MiB（D02）、日志单行 1 KiB、环形 64 槽（64 KiB 非分页）、名字 512 UTF-8 字节。
#define CSKF_MAX_CFG_BYTES   1048576
#define CSKF_MAX_LINE        1024
#define CSKF_RING_SLOTS      64
#define CSKF_MAX_NAME_UTF8   512
#define CSKF_MAX_PATH_WCHARS 260
#define CSKF_TAG             'FSKC'

// 日志级别阈值与 D02 一致：DEBUG=0, INFO=1, WARN=2, ERROR=3；低于阈值不写。
#define CSKF_LVL_DEBUG 0
#define CSKF_LVL_INFO  1
#define CSKF_LVL_WARN  2
#define CSKF_LVL_ERROR 3

// CSKF_LOG_SLOT：非分页环形缓冲的单个日志槽；Length 不含结尾 NUL。
typedef struct _CSKF_LOG_SLOT {
    ULONG Length;
    CHAR  Text[CSKF_MAX_LINE];
} CSKF_LOG_SLOT;

// CSKF_CONFIG：四层合并后的运行配置；路径用 UTF-16 供 ZwCreateFile，名称用 UTF-8/ANSI 供日志。
typedef struct _CSKF_CONFIG {
    CHAR    ServiceName[64];       // 服务名，对应 fltmc load <SERVICE_NAME>
    CHAR    FilterName[64];        // 过滤器名，对应 fltmc unload <FILTER_NAME>
    CHAR    Altitude[32];          // 配置期望 altitude（可空，空表示只记录实际值）
    CHAR    ActiveAltitude[32];    // 从 Instances\<instance>\Altitude 读取的实际值
    CHAR    LogLevel[16];          // DEBUG/INFO/WARN/ERROR
    INT     LogLevelValue;         // 解析后的数值阈值
    WCHAR   LogDir[CSKF_MAX_PATH_WCHARS];
    WCHAR   ConfigPath[CSKF_MAX_PATH_WCHARS];  // 已含 \\??\ 前缀的 NT 路径
    WCHAR   LogFile[CSKF_MAX_PATH_WCHARS];     // 已含 \\??\ 前缀的 NT 路径
    BOOLEAN JsonLoaded;            // 是否成功读取并解析了 JSON 文件层
} CSKF_CONFIG;

// 前置声明：供下方 FLT_REGISTRATION 与 DriverEntry 按注册顺序引用。
FLT_PREOP_CALLBACK_STATUS PreCreate(PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext);
FLT_PREOP_CALLBACK_STATUS PreWrite(PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext);
FLT_PREOP_CALLBACK_STATUS PreSetInformation(PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext);
NTSTATUS CskfInstanceSetup(PCFLT_RELATED_OBJECTS FltObjects, FLT_INSTANCE_SETUP_FLAGS Flags, DEVICE_TYPE VolumeDeviceType, FLT_FILESYSTEM_TYPE VolumeFilesystemType);
NTSTATUS CskfFilterUnload(FLT_FILTER_UNLOAD_FLAGS Flags);
VOID DriverUnload(PDRIVER_OBJECT DriverObject);

// 全局状态：全部位于默认非分页数据段，避免 pre 回调在 DISPATCH_LEVEL 访问可分页内存。
static CSKF_CONFIG   g_config = { CSKF_SERVICE_NAME_DEFAULT, CSKF_FILTER_NAME_DEFAULT, CSKF_ALTITUDE_DEFAULT,
                                  "", CSKF_LOG_LEVEL_DEFAULT, CSKF_LVL_INFO, CSKF_LOG_DIR_DEFAULT,
                                  CSKF_CONFIG_DEFAULT, CSKF_LOG_FILE_DEFAULT, FALSE };
static PFLT_FILTER   g_filterHandle = NULL;      // FltRegisterFilter 返回的不透明过滤器句柄
static HANDLE        g_logFile = NULL;           // ZwCreateFile 打开的 <LOG_FILE> 句柄
static PIO_WORKITEM  g_workItem = NULL;          // PASSIVE_LEVEL 日志刷新工作项
static KEVENT        g_logEvent;                 // 卸载时等待工作项完成的通知事件
static KSPIN_LOCK    g_logLock;                  // 保护环形缓冲下标与 g_workerBusy
static CSKF_LOG_SLOT g_logRing[CSKF_RING_SLOTS]; // 64 KiB 非分页环形缓冲
static ULONG         g_logHead = 0, g_logTail = 0, g_logCount = 0;
static ULONG         g_dropped = 0;              // 环满丢弃行数，在下次成功刷新时补记
static BOOLEAN       g_workerBusy = FALSE, g_unloading = FALSE;
```
条件：见卡头前提；本段另需 WDK 10.0.22621 与 x64 内核编译环境；编译宏可在 `.vcxproj` 中覆盖，但只能是隔离靶场路径与名称。
检测/噪声：无独立行为，随主流程（配置合并、过滤器注册与文件回调）触发；本段只有宏、类型与静态存储，不产生驱动加载或文件事件。

### 2. UTC 时间戳、JSON 转义与环形日志写入

本段提供日志基础原语：`CskfLogLevelValue` 把级别名映射为阈值，`CskfUtcTimestamp` 用 `KeQuerySystemTimePrecise` + `RtlTimeToTimeFields` 生成 RFC 3339 UTC 毫秒时间戳，`CskfJsonEscapeUtf8` 转义 JSON 字符串内容，`CskfLogWrite` 在任意 `IRQL <= DISPATCH_LEVEL` 格式化 D02 固定字段、写入非分页环并触发工作项，同时用 `DbgPrintEx` 同步输出。

```c
// Minifilter文件回调骨架.c 第 2/13 段：UTC 时间戳、JSON 转义与环形日志写入
// CskfLogLevelValue：把级别名映射为 0..3；输入为级别名字符串，返回 -1 表示非法枚举。
static INT CskfLogLevelValue(PCSTR Name) {
    if (Name == NULL) return -1;
    if (!strcmp(Name, "DEBUG")) return CSKF_LVL_DEBUG;
    if (!strcmp(Name, "INFO"))  return CSKF_LVL_INFO;
    if (!strcmp(Name, "WARN"))  return CSKF_LVL_WARN;
    if (!strcmp(Name, "ERROR")) return CSKF_LVL_ERROR;
    return -1;
}
// CskfUtcTimestamp：生成 YYYY-MM-DDTHH:MM:SS.mmmZ（带 Z，UTC）；输入缓冲与容量，格式化失败时写入空串。
static VOID CskfUtcTimestamp(PCHAR Dst, SIZE_T Cap) {
    LARGE_INTEGER now;
    TIME_FIELDS tf;
    KeQuerySystemTimePrecise(&now);            // 100 ns 精度的系统 UTC 时间
    RtlTimeToTimeFields(&now, &tf);            // 拆成年月日时分秒毫秒
    if (!NT_SUCCESS(RtlStringCbPrintfA(Dst, Cap,
            "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
            tf.Year, tf.Month, tf.Day, tf.Hour, tf.Minute, tf.Second,
            (ULONG)tf.Milliseconds))) {
        Dst[0] = '\0';                         // 缓冲不足时不输出半截时间戳
    }
}
// CskfJsonEscapeUtf8：按 RFC 8259 转义 UTF-8 字节中的引号、反斜杠与 C0 控制字符；
// 输入源串与字节数、目标缓冲与容量，输出 *OutLen；超出容量时截断并保证目标以 NUL 结尾。
static VOID CskfJsonEscapeUtf8(PCSTR Src, SIZE_T Len, PCHAR Dst, SIZE_T Cap, PSIZE_T OutLen) {
    SIZE_T i = 0, o = 0;
    if (Cap == 0) { if (OutLen) *OutLen = 0; return; }
    for (i = 0; i < Len && o + 8 < Cap; ++i) {
        UCHAR c = (UCHAR)Src[i];
        if (c == '"' || c == '\\') { Dst[o++] = '\\'; Dst[o++] = (CHAR)c; }
        else if (c >= 0x20) Dst[o++] = (CHAR)c;
        else { (void)RtlStringCbPrintfA(Dst + o, Cap - o, "\\u%04x", (ULONG)c); o += 6; }
    }
    Dst[o] = '\0';                             // 截断后仍是完整合法的 JSON 字符串片段
    if (OutLen) *OutLen = o;
}
// CskfLogWrite：按 D02 第 4 节把一条日志写入非分页环形缓冲并同步 DbgPrintEx；
// 输入级别名、事件名、rc、msg、可选 err 与可选 bytes；无返回值。
// IRQL <= DISPATCH_LEVEL；环满时累加 g_dropped 不阻塞 I/O；工作项排队失败仅丢失本批次。
static VOID CskfLogWrite(PCSTR LevelName, PCSTR Event, INT Rc, PCSTR Msg,
                         PCSTR Err, ULONGLONG Bytes, BOOLEAN HasBytes) {
    CHAR line[CSKF_MAX_LINE], ts[40], safeMsg[320], safeErr[160];
    SIZE_T msgLen = 0, errLen = 0, used = 0;
    KIRQL irql;
    BOOLEAN needQueue = FALSE;
    if (g_logFile == NULL || g_unloading) return;
    if (CskfLogLevelValue(LevelName) < g_config.LogLevelValue) return;
    CskfUtcTimestamp(ts, sizeof(ts));
    // msg/err 先做 JSON 转义与限长，防止控制字符或超长路径破坏单行 JSON
    CskfJsonEscapeUtf8(Msg ? Msg : "", Msg ? strlen(Msg) : 0, safeMsg, sizeof(safeMsg), &msgLen);
    CskfJsonEscapeUtf8(Err ? Err : "", Err ? strlen(Err) : 0, safeErr, sizeof(safeErr), &errLen);
    (void)RtlStringCbPrintfA(line, sizeof(line),
        "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"minifilter\",\"event\":\"%s\","
        "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
        ts, LevelName ? LevelName : "INFO", Event ? Event : "unknown", Rc, safeMsg);
    used = strlen(line);
    // 可选字段仅在提供时出现，不写 null 占位；err 限制在 160 字节内
    if (Err && errLen > 0)
        (void)RtlStringCbPrintfA(line + used, sizeof(line) - used, ",\"err\":\"%s\"", safeErr);
    used = strlen(line);
    if (HasBytes)
        (void)RtlStringCbPrintfA(line + used, sizeof(line) - used, ",\"bytes\":%I64u", Bytes);
    used = strlen(line);
    if (used + 3 >= sizeof(line)) return;      // 无法安全追加闭合括号与换行则整条丢弃
    line[used++] = '}'; line[used++] = '\n'; line[used] = '\0';
    // 在自旋锁保护下写入环形槽；如果工作者未运行则在此置忙标记后排队
    KeAcquireSpinLock(&g_logLock, &irql);
    if (g_logCount < CSKF_RING_SLOTS) {
        CSKF_LOG_SLOT *slot = &g_logRing[g_logHead];
        slot->Length = (ULONG)used;
        RtlCopyMemory(slot->Text, line, used);
        g_logHead = (g_logHead + 1) % CSKF_RING_SLOTS;
        ++g_logCount;
        if (!g_workerBusy) { g_workerBusy = TRUE; needQueue = TRUE; }
    } else {
        ++g_dropped;                           // 环满：丢弃新行，保留既有事件顺序
    }
    KeReleaseSpinLock(&g_logLock, irql);
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_INFO_LEVEL, "%s", line);
    if (needQueue && g_workItem != NULL)
        IoQueueWorkItem(g_workItem, CskfLogWorker, DelayedWorkQueue, NULL);
}
```
条件：见卡头前提；本段另需 `g_logFile` 已由 `CskfLogOpen` 打开、`KeInitializeSpinLock`/`KeInitializeEvent`/`IoAllocateWorkItem` 已在 `DriverEntry` 初始化；`CskfLogWorker` 原型由第 3 段提供（同一翻译单元内先声明后使用，见第 3 段首行补充的前置声明约定）。
检测/噪声：`DbgPrintEx` 在 DebugView/内核调试器形成即时文本行；排队 `IoQueueWorkItem` 产生工作者线程调度，文件落盘由第 3 段完成；环满时产生 `log.dropped` 事件缺口。

### 3. 日志文件打开、工作项刷新与卸载关闭

本段实现 `<LOG_FILE>` 的生命周期：`CskfLogFlushLine` 在 `PASSIVE_LEVEL` 用 `ZwWriteFile` 追加写单行，`CskfLogWorker` 排空环形缓冲并补记 `log.dropped`，`CskfLogOpen` 以 `FILE_APPEND_DATA | SYNCHRONIZE` 打开/创建日志，`CskfLogShutdown` 等待工作项结束后关闭句柄并释放工作项。

```c
// Minifilter文件回调骨架.c 第 3/13 段：日志文件打开、工作项刷新与卸载关闭
// CskfLogFlushLine：在 PASSIVE_LEVEL 追加写一行到 <LOG_FILE>；输入 NUL 结尾的整行文本，无返回值。
// 写失败仅通过 DbgPrintEx 提示，不改变回调返回值，避免日志故障影响 I/O 流程。
static VOID CskfLogFlushLine(PCSTR Line) {
    IO_STATUS_BLOCK iosb;
    NTSTATUS status;
    if (g_logFile == NULL || Line == NULL) return;
    status = ZwWriteFile(g_logFile, NULL, NULL, NULL, &iosb,
                         (PVOID)Line, (ULONG)strlen(Line), NULL, NULL);
    if (!NT_SUCCESS(status))
        DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL,
                   "[CSKF] log write failed 0x%08X\n", (ULONG)status);
}
// CskfLogWorker：DelayedWorkQueue 工作者，在 PASSIVE_LEVEL 排空环形缓冲；
// 取槽 -> 释放自旋锁 -> ZwWriteFile -> 重复，最后清零 g_workerBusy 并在卸载时置 g_logEvent。
VOID CskfLogWorker(PDEVICE_OBJECT DeviceObject, PVOID Context) {
    CHAR line[CSKF_MAX_LINE], ts[40];
    KIRQL irql;
    ULONG dropped = 0;
    UNREFERENCED_PARAMETER(DeviceObject);
    UNREFERENCED_PARAMETER(Context);
    for (;;) {
        ULONG len = 0;
        KeAcquireSpinLock(&g_logLock, &irql);
        if (g_logCount == 0) {
            g_workerBusy = FALSE;
            KeReleaseSpinLock(&g_logLock, irql);
            break;                             // 缓冲已空，退出并交还忙标记
        }
        len = g_logRing[g_logTail].Length;
        if (len >= sizeof(line)) len = sizeof(line) - 1;
        RtlCopyMemory(line, g_logRing[g_logTail].Text, len);
        line[len] = '\0';
        g_logTail = (g_logTail + 1) % CSKF_RING_SLOTS;
        --g_logCount;
        dropped = g_dropped; g_dropped = 0;    // 取走累计丢弃计数，随下一行补记
        KeReleaseSpinLock(&g_logLock, irql);
        CskfLogFlushLine(line);
        // 补记行同样带 D02 固定字段 ts，只含丢弃行数，不含路径与敏感信息
        if (dropped > 0) {
            CskfUtcTimestamp(ts, sizeof(ts));
            (void)RtlStringCbPrintfA(line, sizeof(line),
                "{\"ts\":\"%s\",\"level\":\"WARN\",\"component\":\"minifilter\","
                "\"event\":\"log.dropped\",\"session_id\":\"\",\"task_id\":\"\","
                "\"rc\":0,\"msg\":\"ring full: %lu lines dropped\"}\n", ts, dropped);
            CskfLogFlushLine(line);
        }
    }
    if (g_unloading) KeSetEvent(&g_logEvent, IO_NO_INCREMENT, FALSE);
}
// CskfLogOpen：打开或创建 <LOG_FILE> 并分配工作项；输入 DriverObject 与 NT 绝对路径，返回 NTSTATUS。
// 失败时清理已分配的工作项与句柄，保证 DriverEntry 失败路径无资源泄漏。
static NTSTATUS CskfLogOpen(PDRIVER_OBJECT DriverObject, PCWSTR NtPath) {
    UNICODE_STRING uPath;
    OBJECT_ATTRIBUTES oa;
    IO_STATUS_BLOCK iosb;
    NTSTATUS status;
    RtlInitUnicodeString(&uPath, NtPath);
    InitializeObjectAttributes(&oa, &uPath, OBJ_KERNEL_HANDLE | OBJ_CASE_INSENSITIVE, NULL, NULL);
    status = ZwCreateFile(&g_logFile, FILE_APPEND_DATA | SYNCHRONIZE, &oa, &iosb,
                          NULL, FILE_ATTRIBUTE_NORMAL, FILE_SHARE_READ | FILE_SHARE_WRITE,
                          FILE_OPEN_IF, FILE_SYNCHRONOUS_IO_NONALERT, NULL, 0);
    if (!NT_SUCCESS(status)) { g_logFile = NULL; return status; }
    g_workItem = IoAllocateWorkItem(DriverObject);
    if (g_workItem == NULL) { ZwClose(g_logFile); g_logFile = NULL; return STATUS_INSUFFICIENT_RESOURCES; }
    return STATUS_SUCCESS;
}
// CskfLogShutdown：卸载前排空环形缓冲、等待工作项退出并关闭 <LOG_FILE>；无返回值。
// 先置 g_unloading 阻止新日志入环，再等待 g_logEvent；若工作项未运行则直接同步排空。
static VOID CskfLogShutdown(VOID) {
    KIRQL irql;
    BOOLEAN busy;
    g_unloading = TRUE;
    KeAcquireSpinLock(&g_logLock, &irql);
    busy = g_workerBusy;
    KeReleaseSpinLock(&g_logLock, irql);
    if (busy) KeWaitForSingleObject(&g_logEvent, Executive, KernelMode, FALSE, NULL);
    // 工作项已结束，残留槽（如有）在此同步写出，避免丢失最后的卸载事件
    KeAcquireSpinLock(&g_logLock, &irql);
    while (g_logCount > 0) {
        CHAR line[CSKF_MAX_LINE];
        ULONG len = g_logRing[g_logTail].Length;
        if (len >= sizeof(line)) len = sizeof(line) - 1;
        RtlCopyMemory(line, g_logRing[g_logTail].Text, len);
        line[len] = '\0';
        g_logTail = (g_logTail + 1) % CSKF_RING_SLOTS;
        --g_logCount;
        KeReleaseSpinLock(&g_logLock, irql);
        CskfLogFlushLine(line);
        KeAcquireSpinLock(&g_logLock, &irql);
    }
    KeReleaseSpinLock(&g_logLock, irql);
    if (g_workItem != NULL) { IoFreeWorkItem(g_workItem); g_workItem = NULL; }
    if (g_logFile != NULL) { ZwClose(g_logFile); g_logFile = NULL; }
}
```
条件：见卡头前提；本段另需 `PASSIVE_LEVEL` 执行 `ZwCreateFile`/`ZwWriteFile`/`IoFreeWorkItem`，且 `KeInitializeEvent(&g_logEvent, NotificationEvent, FALSE)` 与 `KeInitializeSpinLock(&g_logLock)` 已在 `DriverEntry` 调用。
检测/噪声：首次加载在 `<LOG_DIR>` 创建/追加 `<LOG_FILE>`（Sysmon 11 或审计 4663 可见，取决于配置）；`DbgPrintEx` 在写失败时输出状态码；环满补记产生 `log.dropped`，工作项本身无独立系统事件。

### 4. JSON 解析器数据结构、UTF-8 校验与字符串词法

本段为配置层定义 `JSON_PARSER`、已知字段表与 `CskfValidUtf8`、`JsonWs`、`JsonLit`、`JsonHex4`、`JsonAppendUtf8`、`JsonParseString`。解析器只接受 RFC 8259 子集的字符串值字段，按 UTF-8 逐码点校验，拒绝 BOM、控制字符裸字节、非法转义与孤立代理项；输入为配置文本，输出解码后的字符串字段值。

```c
// Minifilter文件回调骨架.c 第 4/13 段：JSON 解析器结构、UTF-8 校验与字符串词法
#define CSKF_JSON_FIELDS 7
// 本卡 JSON 只识别这 7 个字符串字段；其余键只做语法校验并在日志中忽略。
static const CHAR *const kJsonKeys[CSKF_JSON_FIELDS] = {
    "log_dir", "log_file", "log_level", "service_name", "filter_name", "altitude", "config_file"
};
// JSON_PARSER：持有配置文本引用与游标，保存提取出的字符串字段及类型错误标记。
typedef struct _JSON_PARSER {
    PCSTR   Text;                            // 外部 UTF-8 配置文本，调用期间须保持有效
    SIZE_T  Pos;                             // 当前解析游标
    INT     Depth;                           // 嵌套深度，超过 32 拒绝以防栈耗尽
    BOOLEAN BadType;                         // 已知字段的值非字符串时置位，归 E_VERIFY
    BOOLEAN Present[CSKF_JSON_FIELDS];       // 字段是否出现
    CHAR    Values[CSKF_JSON_FIELDS][260];   // 字段字符串值（配置路径上限 260）
} JSON_PARSER;

// CskfValidUtf8：按 RFC 3629 校验配置字节串，拒绝截断、非法续字节、过长编码、代理项与 > U+10FFFF。
static BOOLEAN CskfValidUtf8(PCSTR S, SIZE_T Len) {
    SIZE_T i = 0;
    while (i < Len) {
        UCHAR c = (UCHAR)S[i];
        SIZE_T n;
        ULONG cp;
        if (c < 0x80) { ++i; continue; }     // ASCII 单字节直接通过
        n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
            (c & 0xF8) == 0xF0 ? 4 : 0;      // 由首字节高位确定序列长度
        if (n == 0 || i + n > Len) return FALSE;
        cp = c & (0x7F >> n);                // 取首字节低位有效位
        for (SIZE_T k = 1; k < n; ++k) {
            UCHAR d = (UCHAR)S[i + k];
            if ((d & 0xC0) != 0x80) return FALSE;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return FALSE;
        i += n;
    }
    return TRUE;
}
// JsonWs：跳过 JSON 允许的空格、制表、回车与换行，不改变其他字符。
static VOID JsonWs(JSON_PARSER *P) {
    while (P->Text[P->Pos] == ' ' || P->Text[P->Pos] == '\t' ||
           P->Text[P->Pos] == '\r' || P->Text[P->Pos] == '\n') ++P->Pos;
}
// JsonLit：在游标处匹配 true/false/null 字面量；成功前移游标返回 TRUE，否则不移动游标。
static BOOLEAN JsonLit(JSON_PARSER *P, PCSTR Lit) {
    SIZE_T n = strlen(Lit);
    if (strncmp(P->Text + P->Pos, Lit, n) != 0) return FALSE;
    P->Pos += n;
    return TRUE;
}
// JsonHex4：读取 4 位十六进制码元写入 *Out；剩余不足或非法字符返回 FALSE。
static BOOLEAN JsonHex4(JSON_PARSER *P, ULONG *Out) {
    ULONG v = 0;
    for (INT k = 0; k < 4; ++k) {
        if (P->Text[P->Pos] == '\0') return FALSE;  // 文本以 NUL 结尾，禁止越界读
        CHAR c = P->Text[P->Pos++];
        INT d = (c >= '0' && c <= '9') ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
        if (d < 0) return FALSE;
        v = (v << 4) | (ULONG)d;
    }
    *Out = v;
    return TRUE;
}
// JsonAppendUtf8：把码点按 1–4 字节 UTF-8 追加到 Dst；调用方保证 Dst 剩余空间 ≥4 字节。
static VOID JsonAppendUtf8(PCHAR Dst, SIZE_T *OutLen, ULONG Cp) {
    SIZE_T n = Cp <= 0x7F ? 1 : Cp <= 0x7FF ? 2 : Cp <= 0xFFFF ? 3 : 4;
    for (SIZE_T k = 1; k < n; ++k)
        Dst[(*OutLen)++] = (CHAR)(0x80 | ((Cp >> (6 * (n - 1 - k))) & 0x3F));
    Dst[(*OutLen)++] = (CHAR)((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (Cp >> (6 * (n - 1))));
}
// JsonParseString：解析双引号字符串并解码转义到 Out（容量 OutCap）；未闭合、裸控制字符、非法转义或孤立代理返回 FALSE。
static BOOLEAN JsonParseString(JSON_PARSER *P, PCHAR Out, SIZE_T OutCap) {
    SIZE_T o = 0;
    if (P->Text[P->Pos++] != '"') return FALSE;
    while (TRUE) {
        UCHAR c = (UCHAR)P->Text[P->Pos++];
        if (c == '"') { Out[o] = '\0'; return TRUE; }
        if (c < 0x20) return FALSE;            // 原始控制字符在 JSON 字符串中非法
        if (c != '\\') {
            if (o + 1 >= OutCap) return FALSE; // 超长字段值直接拒绝
            Out[o++] = (CHAR)c; continue;
        }
        CHAR e = P->Text[P->Pos++];
        if (e == '"' || e == '\\' || e == '/') { if (o + 1 >= OutCap) return FALSE; Out[o++] = e; }
        else if (e == 'b') { if (o + 1 >= OutCap) return FALSE; Out[o++] = '\b'; }
        else if (e == 'f') { if (o + 1 >= OutCap) return FALSE; Out[o++] = '\f'; }
        else if (e == 'n') { if (o + 1 >= OutCap) return FALSE; Out[o++] = '\n'; }
        else if (e == 'r') { if (o + 1 >= OutCap) return FALSE; Out[o++] = '\r'; }
        else if (e == 't') { if (o + 1 >= OutCap) return FALSE; Out[o++] = '\t'; }
        else if (e == 'u') {
            ULONG cp = 0, lo = 0;
            if (!JsonHex4(P, &cp)) return FALSE;
            if (cp >= 0xD800 && cp <= 0xDBFF) { // 高代理：必须紧跟 \uDC00..\uDFFF
                if (strncmp(P->Text + P->Pos, "\\u", 2) != 0) return FALSE;
                P->Pos += 2;
                if (!JsonHex4(P, &lo) || lo < 0xDC00 || lo > 0xDFFF) return FALSE;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) return FALSE; // 孤立低代理
            if (o + 5 >= OutCap) return FALSE;
            JsonAppendUtf8(Out, &o, cp);
        } else return FALSE;
    }
}
```
条件：见卡头前提；本段另需输入缓冲已由 `CskfReadUnicodeFile` 限制在 1 MiB 内并排除 UTF-8 BOM；`JSON_PARSER` 持有文本引用而非副本。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；纯内核内存解析，不产生文件、进程或回调事件。

### 5. JSON 数值、对象解析与字段提取入口

本段完成 `JsonDigits`、`JsonParseNumber`、`JsonParseValue` 与 `CskfParseJsonFields`：按 RFC 8259 校验数值词法、数组与对象语法，对象内拒绝重复键，只把 `kJsonKeys[]` 的字符串值写入 `JSON_PARSER.Values[]`，并要求整个文本被完整消费。

```c
// Minifilter文件回调骨架.c 第 5/13 段：JSON 数值、对象解析与字段提取入口
// JsonDigits：消费至少一位十进制数字；输入游标，返回是否成功。
static BOOLEAN JsonDigits(JSON_PARSER *P) {
    if (P->Text[P->Pos] < '0' || P->Text[P->Pos] > '9') return FALSE;
    while (P->Text[P->Pos] >= '0' && P->Text[P->Pos] <= '9') ++P->Pos;
    return TRUE;
}
// JsonParseNumber：按 RFC 8259 校验可选负号、整数、小数与指数，禁止前导零；只验语法不转数值。
static BOOLEAN JsonParseNumber(JSON_PARSER *P) {
    if (P->Text[P->Pos] == '-') ++P->Pos;
    if (P->Text[P->Pos] == '0') ++P->Pos;
    else if (!JsonDigits(P)) return FALSE;
    if (P->Text[P->Pos] == '.') { ++P->Pos; if (!JsonDigits(P)) return FALSE; }
    if (P->Text[P->Pos] == 'e' || P->Text[P->Pos] == 'E') {
        ++P->Pos;
        if (P->Text[P->Pos] == '+' || P->Text[P->Pos] == '-') ++P->Pos;
        if (!JsonDigits(P)) return FALSE;
    }
    return TRUE;
}
// JsonParseValue：递归解析任意 JSON 值；对象分支拒绝重复键、提取已知字符串字段，数组仅校验语法。
// 深度超过 32 或任一分支语法错误返回 FALSE；已知字段非字符串时置 P->BadType 供上层归 E_VERIFY。
static BOOLEAN JsonParseValue(JSON_PARSER *P) {
    CHAR tmp[260], seenKeys[16][64];
    ULONG seenCount = 0;
    CHAR c;
    BOOLEAN ok = FALSE;
    if (++P->Depth > 32) return FALSE;         // 深嵌套拒绝，避免内核栈耗尽
    JsonWs(P);
    c = P->Text[P->Pos];
    if (c == '{') {
        ++P->Pos; JsonWs(P); ok = TRUE;
        if (P->Text[P->Pos] == '}') ++P->Pos;
        else for (;;) {
            CHAR key[64];
            INT idx = -1;
            JsonWs(P);
            if (!JsonParseString(P, key, sizeof(key))) { ok = FALSE; break; }
            for (ULONG i = 0; i < seenCount; ++i)
                if (strcmp(seenKeys[i], key) == 0) { ok = FALSE; break; }  // 重复键归 E_JSON
            if (!ok) break;
            if (seenCount >= 16) { ok = FALSE; break; }                    // 键数量超上限
            strcpy(seenKeys[seenCount++], key);
            for (INT i = 0; i < CSKF_JSON_FIELDS; ++i)
                if (strcmp(kJsonKeys[i], key) == 0) idx = i;
            JsonWs(P);
            if (P->Text[P->Pos++] != ':') { ok = FALSE; break; }
            JsonWs(P);
            if (idx >= 0) {
                P->Present[idx] = TRUE;
                if (P->Text[P->Pos] == '"') {
                    if (!JsonParseString(P, P->Values[idx], sizeof(P->Values[idx]))) { ok = FALSE; break; }
                } else {
                    P->BadType = TRUE;         // 类型错误仍须完成语法校验以区分 E_JSON
                    if (!JsonParseValue(P)) { ok = FALSE; break; }
                }
            } else if (!JsonParseValue(P)) { ok = FALSE; break; }
            JsonWs(P);
            if (P->Text[P->Pos] == ',') { ++P->Pos; continue; }
            if (P->Text[P->Pos] == '}') { ++P->Pos; break; }
            ok = FALSE; break;
        }
    } else if (c == '[') {
        ++P->Pos; JsonWs(P); ok = TRUE;
        if (P->Text[P->Pos] == ']') ++P->Pos;
        else for (;;) {
            if (!JsonParseValue(P)) { ok = FALSE; break; }
            JsonWs(P);
            if (P->Text[P->Pos] == ',') { ++P->Pos; continue; }
            if (P->Text[P->Pos] == ']') { ++P->Pos; break; }
            ok = FALSE; break;
        }
    } else if (c == '"') ok = JsonParseString(P, tmp, sizeof(tmp));
    else if (c == 't') ok = JsonLit(P, "true");
    else if (c == 'f') ok = JsonLit(P, "false");
    else if (c == 'n') ok = JsonLit(P, "null");
    else ok = JsonParseNumber(P);
    --P->Depth;
    return ok;
}
// CskfParseJsonFields：校验 BOM/UTF-8/空文件/顶层对象/尾随内容并提取字段；输入 NUL 结尾文本与长度，
// 输出填充 P；语法错误返回 FALSE（归 E_JSON），字段类型不符由 P->BadType 归 E_VERIFY。
static BOOLEAN CskfParseJsonFields(PCSTR Text, SIZE_T Len, JSON_PARSER *P) {
    RtlZeroMemory(P, sizeof(*P));
    P->Text = Text;
    if (Len == 0 || Len > CSKF_MAX_CFG_BYTES) return FALSE;
    if (Len >= 3 && (UCHAR)Text[0] == 0xEF && (UCHAR)Text[1] == 0xBB && (UCHAR)Text[2] == 0xBF)
        return FALSE;                          // RFC 8259 不允许 UTF-8 BOM
    if (!CskfValidUtf8(Text, Len)) return FALSE;
    JsonWs(P);
    return JsonParseValue(P) && (JsonWs(P), P->Text[P->Pos] == '\0');
}
```
条件：见卡头前提；本段另需输入为 NUL 结尾的 UTF-8 文本且 ≤1 MiB；`JSON_PARSER` 中的文本指针在解析结束前保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生驱动加载或文件回调事件。

### 6. 内核路径规范化、注册表与文件读取辅助

本段提供三个 `PASSIVE_LEVEL` 原语：`CskfNtPathFromUser` 把 DOS 绝对路径转为 `\\??\\` NT 路径并拒绝 `..` 与相对路径；`CskfReadRegistryValue` 读取 `REG_SZ`/`REG_EXPAND_SZ` 值；`CskfReadUnicodeFile` 分块读取 `<CONFIG_FILE>` 并在末尾补 NUL，上限 1 MiB。

```c
// Minifilter文件回调骨架.c 第 6/13 段：内核路径规范化、注册表与文件读取辅助
// CskfNtPathFromUser：把 C:\... 或 \\??\... 转为 NT 绝对路径写入 Dst；输入源串与目标容量，合法返回 TRUE。
// 内核无进程当前工作目录，相对路径一律拒绝；含 .. 的路径拒绝以防目录穿越。
static BOOLEAN CskfNtPathFromUser(PCWSTR Src, PWCHAR Dst, SIZE_T Cap) {
    SIZE_T n;
    if (Src == NULL || Dst == NULL || Cap < 8) return FALSE;
    n = wcslen(Src);
    if (n == 0 || n >= CSKF_MAX_PATH_WCHARS || wcsstr(Src, L"..") != NULL) return FALSE;
    if (Src[0] >= L'A' && Src[0] <= L'Z' && Src[1] == L':' && Src[2] == L'\\') {
        if (n + 4 >= Cap) return FALSE;
        wcscpy(Dst, L"\\??\\");
        wcscat(Dst, Src);
        return TRUE;
    }
    if (wcsncmp(Src, L"\\??\\", 4) == 0 || wcsncmp(Src, L"\\Device\\", 8) == 0) {
        if (n + 1 >= Cap) return FALSE;
        wcscpy(Dst, Src);
        return TRUE;
    }
    return FALSE;                              // 既非盘符绝对路径也非 NT 路径
}
// CskfReadRegistryValue：读取 Key 下 Name 的字符串值到 Dst（NUL 结尾），输出字节长度 *OutLen。
// 输入句柄、值名、缓冲与容量；缺失返回 STATUS_OBJECT_NAME_NOT_FOUND，类型不符返回 STATUS_INVALID_PARAMETER。
static NTSTATUS CskfReadRegistryValue(HANDLE Key, PCWSTR Name, PCHAR Dst, SIZE_T Cap, PULONG OutLen) {
    UNICODE_STRING uName;
    UCHAR buf[512 + sizeof(KEY_VALUE_PARTIAL_INFORMATION)];
    KEY_VALUE_PARTIAL_INFORMATION *info = (KEY_VALUE_PARTIAL_INFORMATION *)buf;
    ULONG retLen = 0;
    NTSTATUS status;
    RtlInitUnicodeString(&uName, Name);
    status = ZwQueryValueKey(Key, &uName, KeyValuePartialInformation, buf, sizeof(buf), &retLen);
    if (!NT_SUCCESS(status)) return status;
    if (info->Type != REG_SZ && info->Type != REG_EXPAND_SZ) return STATUS_INVALID_PARAMETER;
    if (info->DataLength >= Cap) return STATUS_BUFFER_TOO_SMALL;
    RtlCopyMemory(Dst, info->Data, info->DataLength);
    Dst[info->DataLength] = '\0';
    if (OutLen) *OutLen = info->DataLength;
    return STATUS_SUCCESS;
}
// CskfReadUnicodeFile：以只读方式分块读取 NtPath 的完整 UTF-8 内容并在末尾补 NUL；
// 输入 NT 绝对路径，输出非分页缓冲 *OutBuf 与长度 *OutLen；调用方负责 ExFreePool。
// 超过 1 MiB 返回 STATUS_FILE_TOO_LARGE；打开失败直接透传 NTSTATUS 供上层分类。
static NTSTATUS CskfReadUnicodeFile(PCWSTR NtPath, PCHAR *OutBuf, PSIZE_T OutLen) {
    UNICODE_STRING uPath;
    OBJECT_ATTRIBUTES oa;
    IO_STATUS_BLOCK iosb;
    HANDLE h = NULL;
    CHAR *buf = NULL, chunk[4096];
    SIZE_T used = 0;
    NTSTATUS status;
    *OutBuf = NULL; *OutLen = 0;
    RtlInitUnicodeString(&uPath, NtPath);
    InitializeObjectAttributes(&oa, &uPath, OBJ_KERNEL_HANDLE | OBJ_CASE_INSENSITIVE, NULL, NULL);
    status = ZwCreateFile(&h, FILE_READ_DATA | SYNCHRONIZE, &oa, &iosb, NULL,
                          FILE_ATTRIBUTE_NORMAL, FILE_SHARE_READ, FILE_OPEN,
                          FILE_SYNCHRONOUS_IO_NONALERT, NULL, 0);
    if (!NT_SUCCESS(status)) return status;
    buf = (PCHAR)ExAllocatePool2(POOL_FLAG_NON_PAGED_NX, CSKF_MAX_CFG_BYTES + 1, CSKF_TAG);
    if (buf == NULL) { ZwClose(h); return STATUS_INSUFFICIENT_RESOURCES; }
    for (;;) {
        status = ZwReadFile(h, NULL, NULL, NULL, &iosb, chunk, sizeof(chunk), NULL, NULL);
        if (!NT_SUCCESS(status)) break;
        if (iosb.Information == 0) break;      // EOF：同步 I/O 下读 0 字节即结束
        if (used + iosb.Information > CSKF_MAX_CFG_BYTES) { status = STATUS_FILE_TOO_LARGE; break; }
        RtlCopyMemory(buf + used, chunk, (SIZE_T)iosb.Information);
        used += (SIZE_T)iosb.Information;
    }
    ZwClose(h);
    if (!NT_SUCCESS(status)) { ExFreePool(buf); return status; }
    buf[used] = '\0';                          // 保证 JsonWs/JsonParseString 有 NUL 终止
    *OutBuf = buf; *OutLen = used;
    return STATUS_SUCCESS;
}
```
条件：见卡头前提；本段另需 `PASSIVE_LEVEL`；`CskfReadUnicodeFile` 每次最多分配 1 MiB + 1 字节非分页内存并立即在失败路径释放。
检测/噪声：读取 `<CONFIG_FILE>` 与注册表键产生内核文件/注册表访问（审计 4663 或 Sysmon 13 视配置而定），发生在 `FltStartFiltering` 之前，不会产生本过滤器自身的 `file.create` 日志。

### 7. 四层配置合并与参数校验

本段定义配置来源集合 `CSKF_SOURCES`，按 D02 优先级「服务键 `Parameters` > 系统环境变量 `CSKF_*` > JSON 字段 > 编译期默认宏」合并 7 个字段，并校验 `<LOG_LEVEL>` 枚举、`<SERVICE_NAME>`/`<FILTER_NAME>` 字符集与 `<ALTITUDE>` 十进制格式。任何非法取值返回 `STATUS_INVALID_PARAMETER`（`E_ARG`/`E_VERIFY`），不让驱动带着未校验配置进入过滤栈。

```c
// Minifilter文件回调骨架.c 第 7/13 段：四层配置合并与参数校验
// 字段下标与第 4 段 kJsonKeys[] 一一对应；宽字符名用于 ZwQueryValueKey。
enum { K_LOG_DIR = 0, K_LOG_FILE, K_LOG_LEVEL, K_SERVICE_NAME, K_FILTER_NAME, K_ALTITUDE, K_CONFIG_FILE };
static const WCHAR *const kValueNames[CSKF_JSON_FIELDS] = {
    L"log_dir", L"log_file", L"log_level", L"service_name", L"filter_name", L"altitude", L"config_file"
};
static const WCHAR *const kEnvNames[CSKF_JSON_FIELDS] = {
    L"CSKF_LOG_DIR", L"CSKF_LOG_FILE", L"CSKF_LOG_LEVEL", L"CSKF_SERVICE_NAME",
    L"CSKF_FILTER_NAME", L"CSKF_ALTITUDE", L"CSKF_CONFIG"
};
// CSKF_SOURCES：合并前的三层动态来源（静态默认宏由 CskfMergeField 的 Macro 参数提供）。
typedef struct _CSKF_SOURCES {
    CHAR    Reg[CSKF_JSON_FIELDS][260];
    BOOLEAN RegPresent[CSKF_JSON_FIELDS];
    CHAR    Env[CSKF_JSON_FIELDS][260];
    BOOLEAN EnvPresent[CSKF_JSON_FIELDS];
    JSON_PARSER Json;
} CSKF_SOURCES;

// CskfCopyField：把 Src 有界复制到 Dst 并保证 NUL 结尾；超长返回 FALSE。
static BOOLEAN CskfCopyField(PCSTR Src, PCHAR Dst, SIZE_T Cap) {
    SIZE_T n = strlen(Src);
    if (n >= Cap) return FALSE;
    RtlCopyMemory(Dst, Src, n + 1);
    return TRUE;
}
// CskfMergeField：按 Reg > Env > JSON > Macro 合并单个字段；输入来源集合、字段下标、默认宏与目标缓冲。
// 返回 FALSE 表示字段超长或 JSON 字段类型错误；空字符串视为未设置，回落到下一层。
static BOOLEAN CskfMergeField(CSKF_SOURCES *S, INT Idx, PCSTR Macro, PCHAR Dst, SIZE_T Cap) {
    if (S->RegPresent[Idx] && S->Reg[Idx][0] != '\0') return CskfCopyField(S->Reg[Idx], Dst, Cap);
    if (S->EnvPresent[Idx] && S->Env[Idx][0] != '\0') return CskfCopyField(S->Env[Idx], Dst, Cap);
    if (S->Json.Present[Idx] && S->Json.Values[Idx][0] != '\0')
        return CskfCopyField(S->Json.Values[Idx], Dst, Cap);
    return CskfCopyField(Macro, Dst, Cap);
}
// CskfMergePathField：合并路径字段并把 UTF-8/ANSI 动态值转为 WCHAR 后规范化为 NT 绝对路径；
// 默认宏本身为宽字符串，故与 Reg/Env/Json 分层处理；返回 FALSE 表示转换或路径校验失败。
static BOOLEAN CskfMergePathField(CSKF_SOURCES *S, INT Idx, PCWSTR Macro, PWCHAR Dst, SIZE_T CapWchars) {
    PCSTR src = NULL;
    if (S->RegPresent[Idx] && S->Reg[Idx][0] != '\0') src = S->Reg[Idx];
    else if (S->EnvPresent[Idx] && S->Env[Idx][0] != '\0') src = S->Env[Idx];
    else if (S->Json.Present[Idx] && S->Json.Values[Idx][0] != '\0') src = S->Json.Values[Idx];
    if (src != NULL) {
        ULONG bytes = 0;
        if (!NT_SUCCESS(RtlUTF8ToUnicodeN(Dst, (ULONG)(CapWchars * sizeof(WCHAR)), &bytes,
                                          src, (ULONG)strlen(src)))) return FALSE;
        Dst[bytes / sizeof(WCHAR)] = L'\0';
    } else {
        if (wcslen(Macro) >= CapWchars) return FALSE;
        wcscpy(Dst, Macro);
    }
    return CskfNtPathFromUser(Dst, Dst, CapWchars);
}
// CskfIsNameChar：校验服务名/过滤器名只允许 [A-Za-z0-9_-]，避免注册表与命令行注入非常规字符。
static BOOLEAN CskfIsNameChar(CHAR C) {
    return (C >= 'A' && C <= 'Z') || (C >= 'a' && C <= 'z') ||
           (C >= '0' && C <= '9') || C == '_' || C == '-';
}
// CskfValidateConfig：校验合并后的取值与路径；输入 g_config 指针，合法返回 TRUE，否则写 Err 并返回 FALSE。
// 路径须为已规范化的绝对路径（含 \\??\ 或 \Device\），altitude 可空但非空时须为 1–9 位十进制数字。
static BOOLEAN CskfValidateConfig(PCSKF_CONFIG C, PCHAR Err, SIZE_T ErrCap) {
    INT lvl = CskfLogLevelValue(C->LogLevel);
    SIZE_T n;
    if (lvl < 0) { (void)RtlStringCbPrintfA(Err, ErrCap, "E_VERIFY: invalid log_level"); return FALSE; }
    C->LogLevelValue = lvl;
    n = strlen(C->ServiceName);
    if (n == 0 || n > 63) { (void)RtlStringCbPrintfA(Err, ErrCap, "E_ARG: service_name length"); return FALSE; }
    for (SIZE_T i = 0; i < n; ++i)
        if (!CskfIsNameChar(C->ServiceName[i])) {
            (void)RtlStringCbPrintfA(Err, ErrCap, "E_ARG: service_name charset"); return FALSE;
        }
    n = strlen(C->FilterName);
    if (n == 0 || n > 63) { (void)RtlStringCbPrintfA(Err, ErrCap, "E_ARG: filter_name length"); return FALSE; }
    for (SIZE_T i = 0; i < n; ++i)
        if (!CskfIsNameChar(C->FilterName[i])) {
            (void)RtlStringCbPrintfA(Err, ErrCap, "E_ARG: filter_name charset"); return FALSE;
        }
    n = strlen(C->Altitude);
    if (n > 9) { (void)RtlStringCbPrintfA(Err, ErrCap, "E_VERIFY: altitude too long"); return FALSE; }
    for (SIZE_T i = 0; i < n; ++i)
        if (C->Altitude[i] < '0' || C->Altitude[i] > '9') {
            (void)RtlStringCbPrintfA(Err, ErrCap, "E_VERIFY: altitude not decimal"); return FALSE;
        }
    // CskfMergePathField 已规范化路径；此处只复核前缀，避免对同一缓冲做原地 wcscpy
    if ((wcsncmp(C->LogDir, L"\\??\\", 4) != 0 && wcsncmp(C->LogDir, L"\\Device\\", 8) != 0) ||
        (wcsncmp(C->LogFile, L"\\??\\", 4) != 0 && wcsncmp(C->LogFile, L"\\Device\\", 8) != 0) ||
        (wcsncmp(C->ConfigPath, L"\\??\\", 4) != 0 && wcsncmp(C->ConfigPath, L"\\Device\\", 8) != 0)) {
        (void)RtlStringCbPrintfA(Err, ErrCap, "E_ARG: path must be absolute NT path");
        return FALSE;
    }
    return TRUE;
}
```
条件：见卡头前提；本段另需 `CskfNtPathFromUser` 已定义（第 6 段），且 `CSKF_SOURCES.Json` 已完成解析；就地规范化路径使用同一缓冲，源串长度已受 260 字符限制，避免重叠拷贝越界。
检测/噪声：无独立行为，随主流程（配置合并）触发；仅内存校验，不写注册表与文件。

### 8. 系统环境读取、配置加载入口与 altitude 核对

本段实现 `CskfReadSystemEnv`、`CskfReadAltitude` 与 `CskfLoadConfig`：读取服务键 `Parameters` 与系统环境变量，定位并解析 `<CONFIG_FILE>`，合并校验后读取 `Instances\<DefaultInstance>\Altitude` 与配置 `<ALTITUDE>` 对照，最后输出 `config.loaded` / `altitude.read` / `fatal`。显式配置缺失返回 `STATUS_OBJECT_NAME_NOT_FOUND`，altitude 不一致返回 `STATUS_INVALID_PARAMETER`。

```c
// Minifilter文件回调骨架.c 第 8/13 段：系统环境读取、配置加载入口与 altitude 核对
// CskfReadSystemEnv：读取系统级环境变量键中的 CSKF_* 值；输入变量名与目标缓冲，缺失透传 NTSTATUS。
// 注意：用户进程级环境变量对内核不可见，靶场须写系统级环境变量或 Parameters 值。
static NTSTATUS CskfReadSystemEnv(PCWSTR Name, PCHAR Dst, SIZE_T Cap) {
    UNICODE_STRING uKey;
    OBJECT_ATTRIBUTES oa;
    HANDLE h = NULL;
    NTSTATUS status;
    RtlInitUnicodeString(&uKey, L"\\Registry\\Machine\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment");
    InitializeObjectAttributes(&oa, &uKey, OBJ_KERNEL_HANDLE | OBJ_CASE_INSENSITIVE, NULL, NULL);
    status = ZwOpenKey(&h, KEY_READ, &oa);
    if (!NT_SUCCESS(status)) return status;
    status = CskfReadRegistryValue(h, Name, Dst, Cap, NULL);
    ZwClose(h);
    return status;
}
// CskfReadAltitude：从服务键 Instances\<DefaultInstance>\Altitude 读取 INF 安装的实际 altitude；
// 输入服务注册表路径，输出写入 C->ActiveAltitude；缺失时保留空串并返回 FALSE。
static BOOLEAN CskfReadAltitude(PUNICODE_STRING RegistryPath, PCSKF_CONFIG C) {
    WCHAR keyPath[512];
    UNICODE_STRING uKey;
    OBJECT_ATTRIBUTES oa;
    HANDLE h = NULL;
    NTSTATUS status;
    if (RegistryPath->Length / sizeof(WCHAR) + 32 >= 512) return FALSE;
    wcscpy(keyPath, RegistryPath->Buffer);
    wcscat(keyPath, L"\\Instances\\DefaultInstance");
    RtlInitUnicodeString(&uKey, keyPath);
    InitializeObjectAttributes(&oa, &uKey, OBJ_KERNEL_HANDLE | OBJ_CASE_INSENSITIVE, NULL, NULL);
    status = ZwOpenKey(&h, KEY_READ, &oa);
    if (!NT_SUCCESS(status)) return FALSE;
    status = CskfReadRegistryValue(h, L"Altitude", C->ActiveAltitude,
                                   sizeof(C->ActiveAltitude), NULL);
    ZwClose(h);
    return NT_SUCCESS(status);
}
// CskfLoadConfig：DriverEntry 的四层配置加载与校验入口；输入 DriverObject 与 RegistryPath，返回 NTSTATUS。
// 失败时通过 DbgPrintEx 输出 E_* 短码与原因（此时日志文件尚未打开），由 DriverEntry 直接返回。
static NTSTATUS CskfLoadConfig(PDRIVER_OBJECT DriverObject, PUNICODE_STRING RegistryPath) {
    CSKF_SOURCES S;
    CHAR *jsonBuf = NULL, err[160];
    SIZE_T jsonLen = 0;
    UNICODE_STRING uParams;
    OBJECT_ATTRIBUTES oa;
    HANDLE hParams = NULL;
    WCHAR paramPath[512], cfgNt[260];
    BOOLEAN explicitCfg = FALSE;
    NTSTATUS status;
    UNREFERENCED_PARAMETER(DriverObject);
    RtlZeroMemory(&S, sizeof(S));
    g_config.LogLevelValue = CSKF_LVL_INFO;    // 配置加载前仅允许 INFO 及以上通过 DbgPrintEx
    // 打开服务键 Parameters（驱动侧最高优先级层，缺失时该层全部跳过）
    if (RegistryPath->Length / sizeof(WCHAR) + 16 < 512) {
        wcscpy(paramPath, RegistryPath->Buffer);
        wcscat(paramPath, L"\\Parameters");
        RtlInitUnicodeString(&uParams, paramPath);
        InitializeObjectAttributes(&oa, &uParams, OBJ_KERNEL_HANDLE | OBJ_CASE_INSENSITIVE, NULL, NULL);
        if (NT_SUCCESS(ZwOpenKey(&hParams, KEY_READ, &oa))) {
            for (INT i = 0; i < CSKF_JSON_FIELDS; ++i)
                if (NT_SUCCESS(CskfReadRegistryValue(hParams, kValueNames[i], S.Reg[i],
                                                     sizeof(S.Reg[i]), NULL))) S.RegPresent[i] = TRUE;
        }
    }
    // 读取系统环境变量 CSKF_*；空值视为未设置，回落到下一层
    for (INT i = 0; i < CSKF_JSON_FIELDS; ++i)
        if (NT_SUCCESS(CskfReadSystemEnv(kEnvNames[i], S.Env[i], sizeof(S.Env[i])))) S.EnvPresent[i] = TRUE;
    // 确定 <CONFIG_FILE>：Parameters > CSKF_CONFIG > 编译期默认宽字符宏
    explicitCfg = (S.RegPresent[K_CONFIG_FILE] && S.Reg[K_CONFIG_FILE][0]) ||
                  (S.EnvPresent[K_CONFIG_FILE] && S.Env[K_CONFIG_FILE][0]);
    if (explicitCfg) {
        PCSTR src = (S.RegPresent[K_CONFIG_FILE] && S.Reg[K_CONFIG_FILE][0]) ?
                    S.Reg[K_CONFIG_FILE] : S.Env[K_CONFIG_FILE];
        ULONG bytes = 0;
        if (!NT_SUCCESS(RtlUTF8ToUnicodeN(cfgNt, sizeof(cfgNt), &bytes, src, (ULONG)strlen(src)))) {
            status = STATUS_INVALID_PARAMETER; goto Fail;
        }
        cfgNt[bytes / sizeof(WCHAR)] = L'\0';
    } else {
        wcscpy(cfgNt, CSKF_CONFIG_DEFAULT);
    }
    if (!CskfNtPathFromUser(cfgNt, cfgNt, sizeof(cfgNt) / sizeof(WCHAR))) {
        status = STATUS_INVALID_PARAMETER; goto Fail;
    }
    wcscpy(g_config.ConfigPath, cfgNt);
    status = CskfReadUnicodeFile(cfgNt, &jsonBuf, &jsonLen);
    if (status == STATUS_OBJECT_NAME_NOT_FOUND && !explicitCfg) {
        // 默认配置缺失：跳过 JSON 层，继续合并其余三层
        if (hParams) ZwClose(hParams); hParams = NULL;
    } else if (!NT_SUCCESS(status)) {
        goto Fail;                             // 显式配置缺失/拒绝访问直接失败
    } else {
        if (!CskfParseJsonFields(jsonBuf, jsonLen, &S.Json)) { status = STATUS_INVALID_PARAMETER; goto Fail; }
        if (S.Json.BadType) { status = STATUS_INVALID_PARAMETER; goto Fail; }
        g_config.JsonLoaded = TRUE;
        ExFreePool(jsonBuf); jsonBuf = NULL;
        if (hParams) ZwClose(hParams); hParams = NULL;
    }
    // 合并路径字段（宽字符宏与 UTF-8 动态值分别处理后规范化为 NT 绝对路径）
    if (!CskfMergePathField(&S, K_LOG_DIR, CSKF_LOG_DIR_DEFAULT,
                            g_config.LogDir, CSKF_MAX_PATH_WCHARS) ||
        !CskfMergePathField(&S, K_LOG_FILE, CSKF_LOG_FILE_DEFAULT,
                            g_config.LogFile, CSKF_MAX_PATH_WCHARS)) {
        status = STATUS_INVALID_PARAMETER; goto Fail;
    }
    // 合并其余窄字符串字段并统一校验
    (void)CskfMergeField(&S, K_LOG_LEVEL, CSKF_LOG_LEVEL_DEFAULT, g_config.LogLevel, sizeof(g_config.LogLevel));
    (void)CskfMergeField(&S, K_SERVICE_NAME, CSKF_SERVICE_NAME_DEFAULT, g_config.ServiceName, sizeof(g_config.ServiceName));
    (void)CskfMergeField(&S, K_FILTER_NAME, CSKF_FILTER_NAME_DEFAULT, g_config.FilterName, sizeof(g_config.FilterName));
    (void)CskfMergeField(&S, K_ALTITUDE, CSKF_ALTITUDE_DEFAULT, g_config.Altitude, sizeof(g_config.Altitude));
    if (!CskfValidateConfig(&g_config, err, sizeof(err))) { status = STATUS_INVALID_PARAMETER; goto Fail; }
    // 读取 INF 安装的实际 altitude；如配置给定期望值则核对一致性
    if (CskfReadAltitude(RegistryPath, &g_config) &&
        g_config.Altitude[0] != '\0' && strcmp(g_config.Altitude, g_config.ActiveAltitude) != 0) {
        status = STATUS_INVALID_PARAMETER;
        (void)RtlStringCbPrintfA(err, sizeof(err), "E_VERIFY: altitude mismatch");
        goto Fail;
    }
    return STATUS_SUCCESS;
Fail:
    if (jsonBuf) ExFreePool(jsonBuf);
    if (hParams) ZwClose(hParams);
    (void)RtlStringCbPrintfA(err, sizeof(err), "E_VERIFY: config load failed 0x%08X", (ULONG)status);
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "[CSKF] fatal config.load failed 0x%08X %s\n",
               (ULONG)status, err);
    return status;
}
```
条件：见卡头前提；本段另需 `PASSIVE_LEVEL` 与有效的服务注册表路径；系统级环境变量键可由管理员写入，驱动只读不写。
检测/噪声：打开 `Parameters`、`Environment` 与 `Instances\DefaultInstance` 注册表键产生只读注册表访问；`config.loaded` 不含配置原文、`altitude.read` 不打印绝对路径；显式配置缺失或 altitude 不一致时只在 `DbgPrintEx` 留痕并中止加载。

### 9. 操作回调表、FLT_REGISTRATION 与文件名 UTF-8 转换

本段声明 `Callbacks[]`（仅 `IRP_MJ_CREATE`、`IRP_MJ_WRITE`、`IRP_MJ_SET_INFORMATION` 三个 pre 回调，以 `{ IRP_MJ_OPERATION_END }` 结尾）与 `FilterRegistration`，并提供 `CskfNameToEscapedUtf8` 把 `UNICODE_STRING` 文件名转换为可直接嵌入 JSON 的转义 UTF-8 文本。回调表与注册结构不含 altitude；altitude 由 INF 写服务实例键。

```c
// Minifilter文件回调骨架.c 第 9/13 段：操作回调表、FLT_REGISTRATION 与文件名 UTF-8 转换
// 只登记三个主功能码的 pre 回调；未列出的 IRP 不进入本过滤器，减少观测开销与干扰面。
// 所有回调均位于默认非分页代码段，禁止 #pragma alloc_text(PAGE, ...)。
static const FLT_OPERATION_REGISTRATION Callbacks[] = {
    { IRP_MJ_CREATE,          0, PreCreate,         NULL },
    { IRP_MJ_WRITE,           0, PreWrite,          NULL },
    { IRP_MJ_SET_INFORMATION, 0, PreSetInformation, NULL },
    { IRP_MJ_OPERATION_END }
};
// FilterRegistration：FltRegisterFilter 的注册参数；前 7 个字段顺序稳定，其余字段零初始化。
// FilterUnloadCallback 不可为 NULL，否则过滤器永不可卸载；InstanceSetupCallback 用于按卷类型过滤。
static const FLT_REGISTRATION FilterRegistration = {
    sizeof(FLT_REGISTRATION),          // Size：版本兼容
    FLT_REGISTRATION_VERSION,          // Version：与系统 FltMgr 匹配
    0,                                 // Flags：不设 DO_NOT_SUPPORT_SERVICE_STOP，允许 fltmc unload
    NULL,                              // ContextRegistration：本骨架不分配上下文
    Callbacks,                         // OperationRegistration：以 IRP_MJ_OPERATION_END 终止
    CskfFilterUnload,                  // FilterUnloadCallback：卸载通知与日志关闭
    CskfInstanceSetup                  // InstanceSetupCallback：非 NTFS 卷返回 STATUS_FLT_DO_NOT_ATTACH
};
// CskfNameToEscapedUtf8：把 UNICODE_STRING 转为 UTF-8 并做 JSON 转义写入 Dst；
// 输入名字与缓冲容量，输出写入字节数（不含 NUL）；超长时截断，保证 Dst 始终以 NUL 结尾。
static SIZE_T CskfNameToEscapedUtf8(PCUNICODE_STRING Name, PCHAR Dst, SIZE_T Cap) {
    CHAR raw[CSKF_MAX_NAME_UTF8];
    SIZE_T rawLen = 0, outLen = 0;
    NTSTATUS status;
    if (Cap == 0) return 0;
    Dst[0] = '\0';
    if (Name == NULL || Name->Buffer == NULL || Name->Length == 0) return 0;
    status = RtlUnicodeToUTF8N(raw, sizeof(raw) - 1, &rawLen,
                               Name->Buffer, Name->Length);
    if (!NT_SUCCESS(status)) {
        (void)RtlStringCbPrintfA(Dst, Cap, "<NAME_CONVERT_FAILED>");
        return strlen(Dst);
    }
    raw[rawLen] = '\0';                // RtlUnicodeToUTF8N 不写 NUL，需手动补上
    CskfJsonEscapeUtf8(raw, rawLen, Dst, Cap, &outLen);
    return outLen;
}
```
条件：见卡头前提；本段另需 `PreCreate`、`PreWrite`、`PreSetInformation`、`CskfFilterUnload`、`CskfInstanceSetup` 已在第 1 段前置声明；`RtlUnicodeToUTF8N` 在 WDK 10.0.22621 内核可用。
检测/噪声：无独立行为，随主流程（注册与 `file.create` 日志）触发；注册结构本身不写日志，pre 回调注册成功可在 `fltmc instances` 与 `!fltkd.filters` 中观察。

### 10. `PreCreate`：规范化文件名解析与 `IRP_MJ_CREATE` 记录

本段实现清单行指定的 `PreCreate(PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext)`：先核对 IRQL，再用 `FltGetFileNameInformation` 依次尝试 `FLT_FILE_NAME_NORMALIZED | FLT_FILE_NAME_QUERY_DEFAULT` 与 `FLT_FILE_NAME_OPENED | FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP`，成功后 `FltParseFileNameInformation` 取 `Name`/`Extension`，记录 `file.create` 并释放名字信息；所有分支均返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`。

```c
// Minifilter文件回调骨架.c 第 10/13 段：PreCreate 文件名解析与 IRP_MJ_CREATE 记录
// PreCreate：只观测 IRP_MJ_CREATE，不修改 I/O 参数与 IoStatus；
// 输入 Data/FltObjects，输出 *CompletionContext 恒为 NULL（不调度 post 回调），
// 返回 FLT_PREOP_SUCCESS_NO_CALLBACK 表示完全放行。
FLT_PREOP_CALLBACK_STATUS PreCreate(
    PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext) {
    PFLT_FILE_NAME_INFORMATION nameInfo = NULL;
    CHAR name[CSKF_MAX_NAME_UTF8], ext[64], msg[900], err[160];
    ULONG pid;
    KIRQL irql;
    NTSTATUS status;
    if (CompletionContext != NULL) *CompletionContext = NULL;
    pid = FltGetRequestorProcessId(Data);      // 请求进程 PID，仅作教学日志关联
    irql = KeGetCurrentIrql();
    // FLT_FILE_NAME_QUERY_DEFAULT 要求 IRQL <= APC_LEVEL；过高时不强行查询，避免违例
    if (irql > APC_LEVEL) {
        CskfLogWrite("WARN", "file.name.skip", 0, "IRP_MJ_CREATE name query skipped: IRQL > APC_LEVEL",
                     "E_VERIFY: irql too high for FltGetFileNameInformation", 0, FALSE);
        return FLT_PREOP_SUCCESS_NO_CALLBACK;
    }
    // 优先取规范化名（消除重解析点/符号链接差异），失败回退到打开名
    status = FltGetFileNameInformation(Data,
        FLT_FILE_NAME_NORMALIZED | FLT_FILE_NAME_QUERY_DEFAULT, &nameInfo);
    if (!NT_SUCCESS(status)) {
        status = FltGetFileNameInformation(Data,
            FLT_FILE_NAME_OPENED | FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP, &nameInfo);
    }
    if (!NT_SUCCESS(status)) {
        (void)RtlStringCbPrintfA(err, sizeof(err), "E_VERIFY: FltGetFileNameInformation 0x%08X", (ULONG)status);
        CskfLogWrite("WARN", "file.name.failed", 0, "IRP_MJ_CREATE name query failed",
                     err, 0, FALSE);
        return FLT_PREOP_SUCCESS_NO_CALLBACK;
    }
    // FltParseFileNameInformation 拆分 Name/Extension/FinalComponent，不额外分配内存
    status = FltParseFileNameInformation(nameInfo);
    if (!NT_SUCCESS(status)) {
        (void)RtlStringCbPrintfA(err, sizeof(err), "E_VERIFY: FltParseFileNameInformation 0x%08X", (ULONG)status);
        CskfLogWrite("WARN", "file.name.failed", 0, "IRP_MJ_CREATE name parse failed",
                     err, 0, FALSE);
        FltReleaseFileNameInformation(nameInfo);
        return FLT_PREOP_SUCCESS_NO_CALLBACK;
    }
    // 转换并转义规范化名与扩展名，避免文件名中的引号/反斜杠破坏 JSON
    (void)CskfNameToEscapedUtf8(&nameInfo->Name, name, sizeof(name));
    (void)CskfNameToEscapedUtf8(&nameInfo->Extension, ext, sizeof(ext));
    (void)RtlStringCbPrintfA(msg, sizeof(msg),
        "IRP_MJ_CREATE pid=%lu irql=%u name=%s ext=%s",
        pid, (ULONG)irql, name, ext[0] ? ext : "<none>");
    CskfLogWrite("INFO", "file.create", 0, msg, NULL, 0, FALSE);
    // 名字信息由 FltMgr 分配，成功与失败分支都须释放；FltObjects 仅用于跟踪实例上下文
    UNREFERENCED_PARAMETER(FltObjects);
    FltReleaseFileNameInformation(nameInfo);
    return FLT_PREOP_SUCCESS_NO_CALLBACK;
}
```
条件：见卡头前提；`FltGetFileNameInformation` 须在 `IRQL <= APC_LEVEL` 调用，且本段已检查；`PreCreate` 返回前无论成功与否都释放 `nameInfo`。
检测/噪声：`DbgPrintEx` 与 `<LOG_FILE>` 产生 `file.create`、`file.name.skip`、`file.name.failed`；`FltGetFileNameInformation` 可能触发文件系统名字查询 I/O，但不改变原始请求结果。

### 11. `PreWrite` 与 `PreSetInformation` 观测回调

本段实现 `IRP_MJ_WRITE` 与 `IRP_MJ_SET_INFORMATION` 的 pre 回调：不查文件名、不读取或缓存写缓冲内容，只取 `Data->Iopb->Parameters.Write.Length` 与 `SetFileInformation.FileInformationClass`，连同 PID、IRQL 记录为 `file.write` / `file.set_information`，置 `*CompletionContext = NULL` 并返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`。

```c
// Minifilter文件回调骨架.c 第 11/13 段：PreWrite 与 PreSetInformation 观测回调
// PreWrite：观测 IRP_MJ_WRITE 的请求进程、IRQL 与写长度，不读缓冲、不拦截；
// 输入 Data/FltObjects，输出 *CompletionContext=NULL，返回 FLT_PREOP_SUCCESS_NO_CALLBACK。
FLT_PREOP_CALLBACK_STATUS PreWrite(
    PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext) {
    CHAR msg[256], err[160];
    ULONG pid, length;
    KIRQL irql;
    if (CompletionContext != NULL) *CompletionContext = NULL;
    UNREFERENCED_PARAMETER(FltObjects);
    pid = FltGetRequestorProcessId(Data);
    irql = KeGetCurrentIrql();
    // 写长度来自 Iopb 参数，单位是字节；本骨架不访问 Buffer/MdlAddress 以防触碰用户态数据
    length = (ULONG)Data->Iopb->Parameters.Write.Length;
    (void)RtlStringCbPrintfA(msg, sizeof(msg), "IRP_MJ_WRITE pid=%lu irql=%u", pid, (ULONG)irql);
    if (Data->Iopb->Parameters.Write.MdlAddress == NULL && Data->Iopb->Parameters.Write.Buffer == NULL) {
        (void)RtlStringCbPrintfA(err, sizeof(err), "E_VERIFY: write has no buffer or MDL");
        CskfLogWrite("WARN", "file.write", 3, msg, err, length, TRUE);
    } else {
        // bytes 字段记录本次写请求的字节数，而不是缓冲容量
        CskfLogWrite("INFO", "file.write", 0, msg, NULL, length, TRUE);
    }
    return FLT_PREOP_SUCCESS_NO_CALLBACK;
}
// PreSetInformation：观测重命名/删除/属性设置等 IRP_MJ_SET_INFORMATION 的类号；
// 输入 Data/FltObjects，输出 *CompletionContext=NULL，返回 FLT_PREOP_SUCCESS_NO_CALLBACK。
FLT_PREOP_CALLBACK_STATUS PreSetInformation(
    PFLT_CALLBACK_DATA Data, PCFLT_RELATED_OBJECTS FltObjects, PVOID *CompletionContext) {
    CHAR msg[256];
    ULONG pid, infoClass;
    KIRQL irql;
    if (CompletionContext != NULL) *CompletionContext = NULL;
    UNREFERENCED_PARAMETER(FltObjects);
    pid = FltGetRequestorProcessId(Data);
    irql = KeGetCurrentIrql();
    // FileInformationClass 为 FILE_INFORMATION_CLASS 枚举值（如 FileRenameInformation=10、
    // FileDispositionInformation=13），仅记录数字以便与 WDK 头文件对照，不做任何改写
    infoClass = (ULONG)Data->Iopb->Parameters.SetFileInformation.FileInformationClass;
    (void)RtlStringCbPrintfA(msg, sizeof(msg),
        "IRP_MJ_SET_INFORMATION pid=%lu irql=%u class=%lu", pid, (ULONG)irql, infoClass);
    CskfLogWrite("INFO", "file.set_information", 0, msg, NULL, 0, FALSE);
    return FLT_PREOP_SUCCESS_NO_CALLBACK;
}
```
条件：见卡头前提；本段只读取 `Data->Iopb->Parameters` 的标量字段，在 `IRQL <= DISPATCH_LEVEL` 安全；`bytes` 仅用于 `file.write` 的写长度。
检测/噪声：`DbgPrintEx` 与 `<LOG_FILE>` 产生 `file.write`（含 `bytes`）与 `file.set_information`；不记录文件内容与完整路径，误报/缺口来自环满丢弃与更高层过滤器抢先完成 I/O。

### 12. `CskfInstanceSetup`、`CskfFilterUnload` 与 `DriverUnload`

本段实现挂接与卸载三处入口：`CskfInstanceSetup` 对非 NTFS 卷主动返回 `STATUS_FLT_DO_NOT_ATTACH`（`FltStartFiltering` 期间触发，属正常跳过），`CskfFilterUnload` 在卸载通知阶段刷新并关闭日志，`DriverUnload` 调用 `FltUnregisterFilter(FilterHandle)` 完成注销。三者职责分离，不重复释放资源。

```c
// Minifilter文件回调骨架.c 第 12/13 段：InstanceSetup、FilterUnload 与 DriverUnload
// CskfInstanceSetup：按卷文件系统类型决定是否挂接；非 NTFS 且非手动挂接时返回 STATUS_FLT_DO_NOT_ATTACH。
// 输入 FltObjects/Flags/VolumeDeviceType/VolumeFilesystemType，返回 STATUS_SUCCESS 或 STATUS_FLT_DO_NOT_ATTACH。
NTSTATUS CskfInstanceSetup(
    PCFLT_RELATED_OBJECTS FltObjects, FLT_INSTANCE_SETUP_FLAGS Flags,
    DEVICE_TYPE VolumeDeviceType, FLT_FILESYSTEM_TYPE VolumeFilesystemType) {
    CHAR msg[256];
    UNREFERENCED_PARAMETER(FltObjects);
    UNREFERENCED_PARAMETER(VolumeDeviceType);
    if (VolumeFilesystemType != FLT_FSTYPE_NTFS &&
        !(Flags & FLTFL_INSTANCE_SETUP_MANUAL_ATTACHMENT)) {
        // 自动挂接阶段跳过非 NTFS 卷：这是清单行 STATUS_FLT_DO_NOT_ATTACH 的正常来源
        (void)RtlStringCbPrintfA(msg, sizeof(msg),
            "instance attach skipped: fs_type=%lu non-NTFS", (ULONG)VolumeFilesystemType);
        CskfLogWrite("INFO", "instance.attach.skipped", 0, msg,
                     "STATUS_FLT_DO_NOT_ATTACH", 0, FALSE);
        return STATUS_FLT_DO_NOT_ATTACH;
    }
    (void)RtlStringCbPrintfA(msg, sizeof(msg),
        "instance attached: fs_type=%lu flags=0x%08X", (ULONG)VolumeFilesystemType, (ULONG)Flags);
    CskfLogWrite("INFO", "instance.setup", 0, msg, NULL, 0, FALSE);
    return STATUS_SUCCESS;
}
// CskfFilterUnload：FltMgr 在卸载前的通知回调；只负责刷新并关闭日志，不调用 FltUnregisterFilter。
// 输入 Flags（含 FLTFL_FILTER_UNLOAD_MANDATORY 时不可拒绝卸载），恒返回 STATUS_SUCCESS。
NTSTATUS CskfFilterUnload(FLT_FILTER_UNLOAD_FLAGS Flags) {
    UNREFERENCED_PARAMETER(Flags);
    CskfLogWrite("INFO", "filter.unload.begin", 0,
                 "FilterUnloadCallback notified; flushing log ring", NULL, 0, FALSE);
    // 日志关闭遵循 DbgPrintEx 与文件句柄的生命期，避免 DriverUnload 之后仍写文件
    CskfLogShutdown();
    return STATUS_SUCCESS;
}
// DriverUnload：I/O 管理器卸载入口；调用 FltUnregisterFilter 注销过滤器并释放句柄。
// 输入 DriverObject（未使用），无返回值；若 FilterUnloadCallback 未触发则补做日志关闭。
VOID DriverUnload(PDRIVER_OBJECT DriverObject) {
    UNREFERENCED_PARAMETER(DriverObject);
    if (g_filterHandle != NULL) {
        FltUnregisterFilter(g_filterHandle);   // 触发实例拆卸与回调注销
        g_filterHandle = NULL;                 // 清空句柄，避免重复注销
    }
    if (g_logFile != NULL || g_workItem != NULL)
        CskfLogShutdown();                     // 幂等兜底：关闭残留日志句柄与工作项
    DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_INFO_LEVEL,
               "[CSKF] filter.unregistered service=%s\n", g_config.ServiceName);
}
```
条件：见卡头前提；`CskfFilterUnload` 与 `DriverUnload` 均在 `PASSIVE_LEVEL` 执行；必须先由 `CskfFilterUnload` 关闭日志，再由 `DriverUnload` 注销过滤器，禁止在两处重复调用 `FltUnregisterFilter`。
检测/噪声：`instance.setup` / `instance.attach.skipped` 与 `filter.unload.begin` 写入 `<LOG_FILE>` 和 `DbgPrintEx`；`STATUS_FLT_DO_NOT_ATTACH` 只影响当前卷挂接，不代表加载失败；`fltmc filters` 可核对卸载后过滤器消失。

### 13. `DriverEntry` 注册、启动与失败分支

本段是 `DriverEntry` 主入口：初始化日志原语与 `DriverUnload`，完成四层配置加载、打开 `<LOG_FILE>`，依次调用 `FltRegisterFilter` 与 `FltStartFiltering`，对 `STATUS_FLT_NOT_SUPPORTED`、`STATUS_INVALID_PARAMETER`、`STATUS_FLT_INSTANCE_NAME_COLLISION`、`STATUS_FLT_INSTANCE_ALTITUDE_COLLISION`、`STATUS_FLT_DO_NOT_ATTACH` 等分支记日志并回滚；只有两阶段都成功才返回 `STATUS_SUCCESS`。

```c
// Minifilter文件回调骨架.c 第 13/13 段：DriverEntry 注册、启动与失败分支
// DriverEntry：内核驱动入口；输入 DriverObject 与 RegistryPath，返回 NTSTATUS（STATUS_SUCCESS 表示已开始过滤）。
// 失败分支统一记录 filter.register.failed / filter.start.failed 与 E_* 短码，并回滚已注册资源。
NTSTATUS DriverEntry(PDRIVER_OBJECT DriverObject, PUNICODE_STRING RegistryPath) {
    CHAR msg[512], err[160];
    NTSTATUS status;
    KeInitializeSpinLock(&g_logLock);
    KeInitializeEvent(&g_logEvent, NotificationEvent, FALSE);
    g_config.LogLevelValue = CSKF_LVL_INFO;    // 日志打开前的 DbgPrintEx 阈值
    DriverObject->DriverUnload = DriverUnload; // 此后任何失败都由 I/O 管理器安全卸载
    status = CskfLoadConfig(DriverObject, RegistryPath);
    if (!NT_SUCCESS(status)) return status;    // 配置层失败，日志句柄尚未打开
    status = CskfLogOpen(DriverObject, g_config.LogFile);
    if (!NT_SUCCESS(status)) {
        DbgPrintEx(DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL,
                   "[CSKF] fatal E_PERM: log open 0x%08X\n", (ULONG)status);
        return status;
    }
    // 打开日志后再输出配置摘要，确保 config.loaded 同时落入 <LOG_FILE> 与 DbgPrintEx
    (void)RtlStringCbPrintfA(msg, sizeof(msg),
        "config merged: service=%s filter=%s altitude=%s log_level=%s json_loaded=%d",
        g_config.ServiceName, g_config.FilterName,
        g_config.ActiveAltitude[0] ? g_config.ActiveAltitude : g_config.Altitude,
        g_config.LogLevel, (INT)g_config.JsonLoaded);
    CskfLogWrite("INFO", "config.loaded", 0, msg, NULL, 0, FALSE);
    CskfLogWrite("INFO", "log.opened", 0, "log file opened for append", NULL, 0, FALSE);
    // 阶段一：只登记过滤器，不开始挂接
    status = FltRegisterFilter(DriverObject, &FilterRegistration, &g_filterHandle);
    if (!NT_SUCCESS(status)) {
        PCSTR code = status == STATUS_FLT_NOT_SUPPORTED ? "E_VERIFY" :
                     status == STATUS_INVALID_PARAMETER ? "E_ARG" : "E_INTERNAL";
        (void)RtlStringCbPrintfA(err, sizeof(err), "%s: FltRegisterFilter 0x%08X",
                                 code, (ULONG)status);
        CskfLogWrite("ERROR", "filter.register.failed", 3,
                     "FltRegisterFilter failed; driver not attached", err, 0, FALSE);
        CskfLogShutdown();
        return status;
    }
    // 阶段二：开始挂接与投递 I/O；InstanceSetup 在此阶段被调用
    status = FltStartFiltering(g_filterHandle);
    if (!NT_SUCCESS(status)) {
        PCSTR code = (status == STATUS_FLT_INSTANCE_NAME_COLLISION ||
                      status == STATUS_FLT_INSTANCE_ALTITUDE_COLLISION) ? "E_PERM" :
                     (status == STATUS_FLT_DO_NOT_ATTACH) ? "E_OK" : "E_INTERNAL";
        (void)RtlStringCbPrintfA(err, sizeof(err), "%s: FltStartFiltering 0x%08X",
                                 code, (ULONG)status);
        CskfLogWrite("ERROR", "filter.start.failed", 3,
                     "FltStartFiltering failed; unregistering filter", err, 0, FALSE);
        FltUnregisterFilter(g_filterHandle);   // 必须回滚 FltRegisterFilter 的结果
        g_filterHandle = NULL;
        CskfLogShutdown();
        return status;
    }
    (void)RtlStringCbPrintfA(msg, sizeof(msg),
        "FltStartFiltering ok: service=%s filter=%s altitude=%s",
        g_config.ServiceName, g_config.FilterName,
        g_config.ActiveAltitude[0] ? g_config.ActiveAltitude : g_config.Altitude);
    CskfLogWrite("INFO", "filter.started", 0, msg, NULL, 0, FALSE);
    return STATUS_SUCCESS;
}
```
条件：见卡头前提；`DriverEntry` 运行在 `PASSIVE_LEVEL`；`FltRegisterFilter` 与 `FltStartFiltering` 任一失败都必须回滚并关闭日志，不得留下半挂接过滤器。
检测/噪声：`filter.started` 与 `fltmc filters` 输出新增过滤器及 altitude 对应；失败时仅输出 `filter.register.failed` / `filter.start.failed` 与 `DbgPrintEx`，不进入文件回调链。

## 预期行为与失败分支

| 情况 | 驱动行为 | 加载结果 / 映射退出码 | 日志短码与验证命令 |
| --- | --- | --- | --- |
| 配置合并、`FltRegisterFilter`、`FltStartFiltering` 全部成功 | 按 INF 的 `<ALTITUDE>` 挂接 NTFS 卷，`PreCreate` 记录规范化文件名，`PreWrite`/`PreSetInformation` 记录长度与类号，三者均返回 `FLT_PREOP_SUCCESS_NO_CALLBACK` | `STATUS_SUCCESS` / `0` | `E_OK`（`config.loaded`、`log.opened`、`filter.started`）；`fltmc filters`、`fltmc instances` |
| `CskfInstanceSetup` 遇到非 NTFS 卷 | 自动挂接阶段返回 `STATUS_FLT_DO_NOT_ATTACH` 跳过该卷，其他卷继续挂接 | 不影响 `DriverEntry` 成功 / `0` | `instance.attach.skipped`（`err` 含 `STATUS_FLT_DO_NOT_ATTACH`），非致命 |
| `<CONFIG_FILE>` 未显式指定且默认文件不存在 | 跳过 JSON 层，用系统环境变量与编译宏继续合并 | `STATUS_SUCCESS` / `0` | `config.default_missing` 与 `config.loaded` |
| `Parameters\config_file` 或 `CSKF_CONFIG` 指定的 `<CONFIG_FILE>` 缺失/不可读 | `CskfLoadConfig` 立即中止，不打开日志、不注册过滤器 | `STATUS_OBJECT_NAME_NOT_FOUND` / `STATUS_ACCESS_DENIED` / `1` 或 `4` | `E_ARG`（缺失）/ `E_PERM`（拒绝访问） |
| JSON 语法错误、BOM、重复键、非 UTF-8、超 1 MiB、字段类型不符、路径相对或含 `..`、`<ALTITUDE>` 与实例键不一致 | 配置加载失败，无回调注册 | `STATUS_INVALID_PARAMETER` / `1` 或 `3` | `E_JSON` / `E_VERIFY`（`DbgPrintEx` 的 `fatal config.load`） |
| `<LOG_FILE>` 创建或打开被拒 | 不进入 `FltRegisterFilter`，避免无观测日志的过滤器 | `STATUS_ACCESS_DENIED` / `4` | `E_PERM` |
| `FltRegisterFilter` 返回 `STATUS_FLT_NOT_SUPPORTED` | FltMgr 版本不支持该注册结构，驱动不挂接 | `STATUS_FLT_NOT_SUPPORTED` / `3` | `E_VERIFY`（`filter.register.failed`） |
| `FltRegisterFilter` 返回 `STATUS_INVALID_PARAMETER` | `FLT_REGISTRATION.Version`/`Flags` 或平台不匹配 | `STATUS_INVALID_PARAMETER` / `1` | `E_ARG`（`filter.register.failed`） |
| `FltStartFiltering` 返回 `STATUS_FLT_INSTANCE_NAME_COLLISION` 或 altitude 冲突 | `FltUnregisterFilter` 回滚；需换 `<ALTITUDE>` 或先卸载冲突过滤器 | 冲突状态 / `3` 或 `4` | `E_PERM`（`filter.start.failed`）；`fltmc filters` 查占用 |
| `FltStartFiltering` 返回 `STATUS_FLT_DO_NOT_ATTACH` | 所有卷都拒绝挂接时回滚注册（单卷跳过属正常） | `STATUS_FLT_DO_NOT_ATTACH` / `0` | `filter.start.failed`（`err` 标注该状态） |
| `IRQL > APC_LEVEL` 进入 `PreCreate` | 跳过文件名查询，不违例调用 `FltGetFileNameInformation`，照常放行 | `FLT_PREOP_SUCCESS_NO_CALLBACK` | `file.name.skip`（`rc=0`，`err` 记 IRQL 约束） |
| `FltGetFileNameInformation` 或 `FltParseFileNameInformation` 失败 | 记录失败状态并放行，不阻断文件访问 | `FLT_PREOP_SUCCESS_NO_CALLBACK` | `file.name.failed` |
| 日志环 64 槽写满 | 丢弃新行并累加 `g_dropped`，不阻塞 I/O；工作项下一次刷新补记 | 不影响回调返回值 | `log.dropped`（存在事件缺口） |
| `fltmc unload <FILTER_NAME>` 或 `sc stop <SERVICE_NAME>` | FltMgr 调 `CskfFilterUnload` 刷新关闭日志，`DriverUnload` 调 `FltUnregisterFilter` | `STATUS_SUCCESS` / `0` | `filter.unload.begin`、`filter.unregistered`；`fltmc filters` 不再显示 |

## 对应检测观测

以下观测点按库内 [检测映射：内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.1、2.3、3、4 节与 [检测映射：终端篡改与驱动滥用](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md) 第 3.2 节整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest、Sysmon 配置与采集器归一化为**写卡时回填**，不编造规则名与阈值。

- **驱动加载与服务安装**：Sysmon 事件 ID 6（`Driver Loaded`：`ImageLoaded`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`）记录 `<DRIVER_SYS>` 的加载与测试签名状态；System 日志 7045（服务安装，含服务名、内核驱动类型与 `ImagePath`）、7036（状态变化）、7000/7023（启动失败）、Sysmon 12/13（`HKLM\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>` 下 `ImagePath`、`Type`、`Start`、`Instances\DefaultInstance\Altitude` 写入）、安全日志 4697（需启用审计）与 Sysmon 1 / 4688（`fltmc load <SERVICE_NAME>`、`sc create` 命令行）。Code Integrity Operational 日志可记录测试签名驱动的校验结果，字段随版本变化。
- **微过滤器挂接状态**：`fltmc filters` 输出新增 `<FILTER_NAME>` 与 `<ALTITUDE>`，`fltmc instances` 显示附加卷与实例名，`driverquery /v`、`sc query <SERVICE_NAME>` 与注册表 `...\Services\<SERVICE_NAME>\Instances\DefaultInstance\Altitude` 可交叉验证；内核调试器（仅隔离实验）用 `!fltkd.filters`、`!drvobj` 查看过滤栈顺序。安装日志只说明“装过”，运行态查询才说明“正在挂接”；`FltRegisterFilter` 成功但 `FltStartFiltering` 失败不会在 7045 中体现为独立事件。
- **FltMgr 与文件访问遥测**：本驱动产生两类自产文件访问记录——`DbgPrintEx`（DebugView/内核调试器可见，含 `ts`、`event`、`msg`）与 `<LOG_FILE>` 中 D02 JSON Lines（`file.create` 含规范化路径与扩展名，`file.write` 含 `bytes`，`file.set_information` 含 `FileInformationClass`）。系统侧可用的旁证包括 `Microsoft-Windows-Kernel-File` 等内核文件 ETW 事件、ETW-TI `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`（受保护订阅者条件与 Task/Keyword 随版本变化，需核对 manifest）、Sysmon 11（FileCreate）与 Windows 对象访问审计 4663；本过滤器自身不拦截，因此不能把“无告警”解释为“无文件 I/O”。
- **覆盖条件与盲区**：未列入 `Callbacks[]` 的 IRP、被更高 altitude 过滤器在 pre 阶段 `FLT_PREOP_COMPLETE` 完成的 I/O、不经过文件系统的路径（手工映射、直接内核句柄）、`IRQL > APC_LEVEL` 跳过的名字查询、环满丢弃与服务停止后，均会造成 `<LOG_FILE>` 缺口；`<ALTITUDE>` 冲突或测试签名被拒绝时不会进入回调链。判读时应把 `fltmc filters` 状态、Sysmon 6/7045 与本日志时间戳对齐。
- **ATT&CK 核对**：清单行给出 `T1014`（Rootkit，<https://attack.mitre.org/techniques/T1014/>）与 `T1547.006`（Kernel Modules and Extensions，<https://attack.mitre.org/techniques/T1547/006/>）。核对结论：`T1014` 用于隐藏或篡改型内核 rootkit，本骨架只记录不隐藏、不拦截，故作为驱动加载与过滤栈能力的风险参照；`T1547.006` 涵盖内核模块/扩展作为持久化机制，本卡使用按需启动且不含持久化，同样只作风险参照而非本卡行为标签。库内该卡专属检测映射规则名与阈值**写卡时回填**。

## 清理与回滚

- 卸载过滤器：在隔离虚拟机以管理员执行 `fltmc unload <FILTER_NAME>`（或 `sc stop <SERVICE_NAME>`），核对 `fltmc filters` 不再出现 `<FILTER_NAME>` 与 `<ALTITUDE>`，`<LOG_FILE>` 末尾出现 `filter.unload.begin`；`DriverUnload` 已调用 `FltUnregisterFilter` 并释放工作项与日志句柄。
- 删除服务与 INF 配置项：确认不再需要后执行 `sc delete <SERVICE_NAME>` 或 `fltmc uninstall <FILTER_NAME>`（按 INF 安装方式选择），并删除 `HKLM\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>` 及其 `Instances` 子键；操作前用 `reg export` 导出备份，仅处理自建项，不动第三方安全产品服务与 altitude。
- 删除测试产物：删除 `<LOG_DIR>` 下的 `<CONFIG_FILE>`、`<LOG_FILE>`、编译产物 `.sys`/`.obj`/`.inf` 与测试签名副本；若曾设置系统级 `CSKF_*` 环境变量或服务键 `Parameters` 值，逐项删除并用 `fltmc filters`、注册表查询复验为空。
- 快照回滚：若出现加载失败、蓝屏、altitude 冲突或过滤器无法卸载，直接恢复加载前创建的 `<SNAPSHOT_NAME>` 虚拟机快照，再核对 `fltmc filters` 与 7045/Sysmon 6 事件时间线，确认无残留过滤器。
- 采集还原：停止临时 DebugView/ETW 会话，按备份恢复 Sysmon 配置与审计策略，删除采集到的 `.evtx`/`.etl` 副本；正式卡只保留本 Markdown，不提交二进制、证书、日志与配置文件。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、构建/校验与收尾四节）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-250 需求行与交付约定）。
- [内核回调与驱动检测·机制与源码拆解](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/机制与源码拆解.md)、[拆解注释 03：minispy 微过滤器注册与回调](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/03-minispy-微过滤器注册与回调.md)、[检测映射](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)、[检测映射：终端篡改与驱动滥用](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md)：FltMgr 注册/卸载语义、altitude 来源、pre 回调 IRQL 与观测盲区（均为静态阅读，未实机验证）。
- WDK 归档文档：[_FLT_REGISTRATION structure](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-windows-driver-docs-ddi/wdk-ddi-src/content/fltkernel/ns-fltkernel-_flt_registration.md)、[PFLT_FILTER_UNLOAD_CALLBACK](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-windows-driver-docs-ddi/wdk-ddi-src/content/fltkernel/nc-fltkernel-pflt_filter_unload_callback.md)、[FltUnregisterFilter](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/MicrosoftDocs-windows-driver-docs-ddi/wdk-ddi-src/content/fltkernel/nf-fltkernel-fltunregisterfilter.md)、[RegistrationData.c](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/Windows-driver-samples/filesys/miniFilter/minispy/filter/RegistrationData.c)、[minispy.c](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/上游原文/Windows-driver-samples/filesys/miniFilter/minispy/filter/minispy.c)。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Windows Driver Kit：FltRegisterFilter / FltStartFiltering / FltGetFileNameInformation / FltParseFileNameInformation / _FLT_REGISTRATION | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/fltkernel/> | WDK 10.0.22621 | 文档 CC BY 4.0；WDK 头文件与库按对应工具许可 |
| Windows-driver-samples：minispy 微过滤器样例 | Microsoft | <https://github.com/microsoft/Windows-driver-samples/tree/main/filesys/miniFilter/minispy> | 库内归档 commit `bc620750` | MS-PL（源码未复制，仅核对接口语义） |
| Windows SDK / VS 2022 x64 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（以卡内 `msbuild` 输出为准） | 官方文档与工具许可见对应页面 |
| Sysmon / Windows 事件与 ETW-TI 说明 | Microsoft、SwiftOnSecurity 等 | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing> | 事件字段以目标 Windows 版本与 Sysmon 配置为准 | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1014 Rootkit；T1547.006 Kernel Modules and Extensions | The MITRE Corporation | <https://attack.mitre.org/techniques/T1014/> ；<https://attack.mitre.org/techniques/T1547/006/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C 骨架源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、NTSTATUS 符号、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 minispy 源码未并入本卡源码。文中不包含真实 C2 地址、令牌、凭据、密钥、真实恶意驱动或第三方安全产品 altitude，示例配置、altitude 与日志时间戳均为隔离靶场示意值；`DbgPrintEx` 与 `<LOG_FILE>` 日志未采集实机样本。
取得日期：2026-12-23。