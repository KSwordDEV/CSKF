# 计划任务 COM 接口创建（R-C2X-237）

语言/运行时：C++17（MSVC x64；单文件 COM 进程内调用 `taskschd.h`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`taskschd.lib`、`ole32.lib`、`oleaut32.lib`、`comsuppw.lib`、`advapi32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅已授权隔离靶场与自备宿主；普通用户令牌可注册当前用户交互任务（`TASK_LOGON_INTERACTIVE_TOKEN`），注册 `SYSTEM` 主体或 `HighestAvailable` 运行级别需管理员且主体 `LogonType` 与 `RegisterTaskDefinition` 参数一致（否则常见 `0x80070005`）；`register` 模式要求 `<HOST_EXE>` 文件存在且为 `.exe` ｜ 动作：`CoInitializeEx → CoCreateInstance(CLSIDFromString(L"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}"), NULL, CLSCTX_INPROC_SERVER, IID_ITaskService, ...) → ITaskService::Connect(_variant_t(), _variant_t(), _variant_t(), _variant_t()) → GetFolder(_bstr_t(L"\\"), &root) → NewTask(0, &task) → put_RegistrationInfo → put_Principal(TASK_LOGON_INTERACTIVE_TOKEN) → get_Triggers → Create(TASK_TRIGGER_LOGON 或 TASK_TRIGGER_TIME) → put_StartBoundary/put_Delay/put_Repetition → get_Actions → Create(TASK_ACTION_EXEC) → put_Path(<HOST_EXE>) → put_Arguments → put_Settings(Enabled, StartWhenAvailable) → put_Hidden(VARIANT_TRUE) → RegisterTaskDefinition(<TASK_NAME>, task, TASK_CREATE_OR_UPDATE, ..., TASK_LOGON_INTERACTIVE_TOKEN, ...) → Run`；删除：`GetFolder → DeleteTask(<TASK_NAME>, 0)`；失败分支覆盖 `SYSTEM`/最高权限需管理员与 `LogonType` 匹配（否则 `0x80070005`）、`StartBoundary` 非 RFC 3339 报错、同名任务经 `TASK_CREATE_OR_UPDATE` 覆盖 ｜ 占位符：`<TASK_NAME>`、`<HOST_EXE>`、`<START_BOUNDARY>`、`<ARGUMENTS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-237，面向防守方与学习者，在隔离靶场中说明 Windows Task Scheduler 2.0 COM 接口（`Schedule.Service`，CLSID `{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}`，接口 `ITaskService`）如何从零组装并注册一个指向自备宿主的计划任务，如何立即运行一次，以及如何按任务名删除。与 [计划任务类COM覆盖劫持.md](../com/计划任务类COM覆盖.md)（R-C2X-231，改 HKCU 类注册劫持 `InprocServer32`）不同，本卡走的是**正规 COM API**：进程加载系统 `taskschd.dll`，在 `svchost` 承载的 Schedule 服务中创建任务对象，最终由 Task Scheduler 服务把任务写入 `%SystemRoot%\System32\Tasks\<TASK_NAME>` 与 `TaskCache` 注册表并拉起宿主。程序 `计划任务COM接口注册.cpp`（UTF-8 无 BOM）提供三种模式：`selftest`（默认，纯内存离线校验，不初始化 COM）、`register`（按清单行完整调用链注册并在未加 `--no-run` 时 `Run`）、`delete`（`GetFolder → DeleteTask(<TASK_NAME>, 0)`）。

边界条件：

- 只在已授权的隔离虚拟机或一次性靶场快照上执行 `register`/`delete`。`<HOST_EXE>` 只能是自备演示宿主或合法公开宿主（D02 2.4 节约束），`register` 会把相对路径解析为绝对路径并核对文件存在；不使用系统工具或第三方商业软件作为默认持久化载荷，不含真实载荷、网络连接、提权代码与凭据窃取。
- 默认主体是当前用户的交互令牌（`TASK_LOGON_INTERACTIVE_TOKEN`）：不保存口令、不写 `TASK_LOGON_PASSWORD`、不设置 `UserId`，任务只在交互登录会话中运行。`SYSTEM` 主体与 `highest` 运行级别只在隔离测试机短暂验证；普通用户执行通常会得到 `0x80070005`（`E_PERM`，退出 4），本卡不把它包装成提权手段。
- `ITaskService::Connect` 只传四个空 `_variant_t()`，连接本机 Schedule 服务并使用当前用户上下文；程序不接收远程主机名、域账号或口令参数，不写真实地址、令牌与用户名。
- `TASK_CREATE_OR_UPDATE` 会覆盖同名任务。执行前先用 `schtasks /query /tn <TASK_NAME>` 或本卡日志核对任务名是自建占位名；不要用系统既有任务名执行 `register`。写入前建议对目标机打快照。
- 证据状态为 `文档核对`：接口、参数、HRESULT 归类、事件号与字段来自库内文档与静态核对，**未在本机编译运行、未注册任务、未采集实机事件**，不写成 `靶场实测`；库内模板、任务 XML 与 4698 样例缺失部分均在正文标明。

标注与链接：[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层配置、JSON Lines 日志与退出码）、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-237 行）。机制与观测对照 [Windows计划任务与系统服务-T1053.005-T1543.003.md](../../../../检测响应/持久化与启动链/Windows计划任务与系统服务-T1053.005-T1543.003.md)、[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.4 节、[AtomicRedTeam T1053.005.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1053.005/T1053.005.yaml) 与 [计划任务与启动项白利用（R-C2X-48）](../../../../Windows/Windows端点攻防/代码卡/白加黑/计划任务与启动项.md)；同族持久化卡见 [持久化安装与卸载.md](../implant/持久化安装与卸载.md)。

### 调用链关键约定与易错点

1. **COM 初始化、激活与本机连接**。顺序是 `CoInitializeEx(nullptr, COINIT_MULTITHREADED)` → `CLSIDFromString(L"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}", &clsid)` → `CoCreateInstance(clsid, nullptr, CLSCTX_INPROC_SERVER, IID_ITaskService, ...)` → `ITaskService::Connect(_variant_t(), _variant_t(), _variant_t(), _variant_t())` → `GetFolder(_bstr_t(L"\\"), &root)`。`CoInitializeEx` 返回 `S_OK` 或 `S_FALSE` 都表示初始化计数加一，退出前必须配对 `CoUninitialize`；本卡把 `ComGuard` 声明在 `TaskServiceContext` 之前，使 `ComPtr` 先释放完 `ITaskFolder`/`ITaskService` 再调用 `CoUninitialize`。四个空 `VARIANT` 表示本机、当前用户、当前域、无口令；传入非空 `serverName` 会变成远程注册并需要凭据，本卡不开放，全部示例只用本机回环/本机计划任务服务。`ITaskFolder::GetFolder` 的 `"\\"` 是根文件夹，任务完整路径为 `"\\" + <TASK_NAME>`；`register` 与 `delete` 都按这一路径定位，避免任务落入子文件夹而清理时找不到。`CLSIDFromString` 只是解析固定字面量，`IID_ITaskService` 与 `CLSID_TaskScheduler` 来自 `taskschd.h`/`taskschd.lib`；若系统 COM 注册损坏，`CoCreateInstance` 返回 `REGDB_E_CLASSNOTREG`（`0x80040154`），本卡归 `E_INTERNAL`（退出 2）。

2. **任务定义的组成与组装顺序**。`ITaskService::NewTask(0, &task)` 新建空定义后依次填写五块：`IRegistrationInfo`（`put_Author`、`put_Description`）、`IPrincipal`（`put_LogonType`、`put_RunLevel`，必要时的 `put_UserId`）、`ITriggerCollection`（`Create(TASK_TRIGGER_LOGON 或 TASK_TRIGGER_TIME)` 后设置 `Delay`/`StartBoundary`/`Repetition`）、`IActionCollection`（`Create(TASK_ACTION_EXEC)` 后 `IExecAction::put_Path(<HOST_EXE>)`、`put_Arguments(<ARGUMENTS>)`）、`ITaskSettings`（`put_Enabled(VARIANT_TRUE)`、`put_StartWhenAvailable(VARIANT_TRUE)`、`put_Hidden(VARIANT_TRUE)`）。三个易错点：① `Hidden` 是 `ITaskSettings` 的属性（对应 XML `<Settings><Hidden>true</Hidden></Settings>`），不是 `ITaskDefinition` 的属性，对 `task` 调用 `put_Hidden` 无法通过编译；② `ITaskDefinition::get_Principal` 返回的 `IPrincipal` 才承载 `put_LogonType`/`put_RunLevel`，清单行里的 `put_Principal(TASK_LOGON_INTERACTIVE_TOKEN)` 是“设置主体登录类型”的简写；③ `Hidden` 只隐藏任务计划程序 UI 视图，任务仍出现在 `schtasks /query`、`System32\Tasks\<TASK_NAME>` 文件、Security 4698 的 XML 与 `Microsoft-Windows-TaskScheduler/Operational` 日志中，不能把“任务计划程序里看不到”当作隐藏成功的证据。

3. **`LogonType` 一致性、`SYSTEM` 与 `HighestAvailable` 的失败分支**。主体 `IPrincipal::put_LogonType` 与 `RegisterTaskDefinition` 的 `logonType` 参数必须一致，配套的 `userId`/`password` 变体也要匹配：① 交互令牌 `TASK_LOGON_INTERACTIVE_TOKEN`（`TASK_LOGON_INTERACTIVE_TOKEN` 枚举值 3）不保存口令、`UserId` 与 `userId` 都留空、`password` 留空，任务只在交互登录会话运行；② `TASK_LOGON_PASSWORD`（1）需要 `password` 变体，任务调度服务会保存凭据，本卡不提供也不接收口令；③ `TASK_LOGON_SERVICE_ACCOUNT`（5）用于 `NT AUTHORITY\SYSTEM`，`Principal` 写 `UserId=NT AUTHORITY\SYSTEM`，`RegisterTaskDefinition` 的 `userId` 同填该账户、`password` 留空；④ `TASK_LOGON_S4U`（2）不需要口令但需账户权限，本卡未开放。注册 `SYSTEM` 主体、其他用户的账户或 `TASK_RUNLEVEL_HIGHEST`（`put_RunLevel` 1）通常需要管理员/Elevated 令牌，且主体登录类型与注册参数不匹配时也会被服务拒绝，常见 HRESULT 为 `0x80070005`（`E_ACCESSDENIED`），本卡映射到退出码 4 / `E_PERM`；非提升管理员账户的 `HighestAvailable` 任务仍只拿标准用户令牌，不构成提权。`logon` 触发器未设置 `UserId` 时触发范围由服务默认语义决定，本卡不强行绑定真实用户名，避免把操作者账户写进任务 XML 与日志。

4. **触发器：`TASK_TRIGGER_LOGON` 与 `TASK_TRIGGER_TIME` 的字段差异**。`ITriggerCollection::Create(TASK_TRIGGER_LOGON, &trigger)` 返回的 `ITrigger` 需 `QueryInterface` 为 `ILogonTrigger`，其 `Delay` 是 `LONG` 秒数（`put_Delay(0..86400)`），**没有** `StartBoundary`；`Create(TASK_TRIGGER_TIME, &trigger)` 需 `QueryInterface` 为 `ITimeTrigger`，用 `put_StartBoundary` 写 ISO 8601/RFC 3339 时间串。清单行的 `put_StartBoundary/put_Delay/put_Repetition` 因此分布在两个分支与共用的 `IRepetitionPattern` 上：时间触发器写 `StartBoundary`，登录触发器写 `Delay`，两者都经 `ITrigger::get_Repetition` 设置 `put_Interval`/`put_Duration`（ISO 8601 duration，例如 `PT5M`/`PT1H`）与 `put_StopAtDurationEnd(VARIANT_FALSE)`。`StartBoundary` 必须是 RFC 3339：本卡校验器要求 `YYYY-MM-DDTHH:MM:SS` 加可选小数秒，并**必须**带 `Z` 或 `±HH:MM` 偏移，同时校验月份、当月天数（含闰年）、时分秒与时区偏移范围；格式不符在调用 COM 前按 `E_ARG`（退出 1）拒绝。若绕过本卡预校验（例如 PowerShell 或其他客户端）向任务调度服务提交非法 `StartBoundary`，`RegisterTaskDefinition` 会返回失败 HRESULT（常见为参数无效类的 `0x80070057` 或 `SCHED_E_*`，以实际十六进制值为准，本卡对未列入映射表的 HRESULT 统一归 `E_INTERNAL` 退出 2 并在 `err` 保留原始值）。`Repetition` 的 `Interval` 与 `Duration` 都须是合法 duration：只写 `Interval` 不写 `Duration`、或写 `5min` 这类非 ISO 8601 文本都会在注册或运行阶段失败；`logon` 触发器的 `StartBoundary` 即使提供也不会被写入，本卡仍会对 `<START_BOUNDARY>` 统一预校验，保证配置错误尽早暴露。时间触发器的 `StartBoundary` 若设为过去时刻，注册后可能立即触发或进入补偿运行状态，隔离靶场应使用未来时间或加 `--no-run` 控制。

5. **动作与路径**。`IActionCollection::Create(TASK_ACTION_EXEC, &action)` 后 `QueryInterface` 为 `IExecAction`，`put_Path` 只接收可执行文件路径、`put_Arguments` 接收参数文本；Task Scheduler 在 `Path` 含空格时按独立字段解析，不需要手工给 `Path` 加引号（与 `schtasks /TR` 或命令行模板拼接不同），而 `Arguments` 原样传给宿主命令行，需自行保证参数语义。<HOST_EXE> 在 `register` 模式先经 `GetFullPathNameW` 解析为绝对路径并用 `GetFileAttributesW` 核对存在且不是目录，缺失按 `E_NOT_FOUND`（退出 1）、拒绝访问按 `E_PERM`（退出 4）；`selftest` 只校验路径格式（1–260 字符、`.exe` 结尾、不含引号/控制字符/`..`），不要求文件存在。任务调度服务在注册时不验证可执行文件是否存在与签名，缺失路径可能注册成功但到触发时失败（TaskScheduler 101/103 或 200 后无宿主进程），因此预校验能减少孤立任务。`<ARGUMENTS>` 限制 0–1024 字符且不含 CR/LF/NUL，日志只记录其长度。

6. **`RegisterTaskDefinition` 的覆盖语义与 `Run`**。`RegisterTaskDefinition(<TASK_NAME>, task, TASK_CREATE_OR_UPDATE, userId, password, logonType, sddl, &registered)` 中 `TASK_CREATE_OR_UPDATE`（6）表示同名任务直接覆盖更新，而不是报错；对应安全日志在新建时是 4698，覆盖更新时是 4702（本卡程序统一记 `task.register`，是否覆盖需看事件 ID 或注册前查询）。`sddl` 传空 `_variant_t()`，使用服务默认安全描述符而非自定义 DACL；`password` 在交互/服务账户分支都为空。文件名/任务名不允许含 `\`、`/` 或 `..`，因此任务只落在根文件夹。`Run(_variant_t(), &runningTask)` 只是向任务调度服务请求“立即运行一次”，调用成功不代表宿主已启动，实际启动是异步的（对应 TaskScheduler 200 任务开始与 201 任务完成，或 100/102 等失败/启动中事件）；重复 `Run` 会受 `MultipleInstances` 设置影响，本卡不修改该设置（默认策略由服务决定）。只想观察注册行为时加 `--no-run`。

7. **删除语义、失败码与已运行进程**。`GetFolder(_bstr_t(L"\\"), &root)` 后 `DeleteTask(_bstr_t(L"\\<TASK_NAME>"), 0)`：`flags` 为保留参数，必须为 0；删除不存在的任务返回 `HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND)`（`0x80070002`），本卡映射到退出码 1 / `E_NOT_FOUND`；删除他用户创建的任务或权限不足返回 `0x80070005`（`E_PERM`，退出 4）。删除任务会产生 Security 4699（任务已删除）与 TaskScheduler Operational 141（删除任务）等事件，但**不会终止已经由该任务启动的 `<HOST_EXE>` 进程**，清理时须另行核对并结束自备宿主进程；`DeleteTask` 也不删除 `System32\Tasks` 之外的任何自建文件。若在 `register` 中途失败（如触发器设置失败），尚未调用 `RegisterTaskDefinition`，服务端不会留下任务；若已注册成功但 `Run` 失败（例如宿主启动被策略阻止），任务已存在，仍需执行 `delete` 模式或 `schtasks /delete /tn <TASK_NAME> /f`。

8. **HRESULT、日志与退出码分类**。本卡不新增短码，全部使用 D02 第 5.2 节取值：`E_ACCESSDENIED`/`0x80070005` → 4 `E_PERM`；`HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND)`（`0x80070002`）与 `ERROR_PATH_NOT_FOUND`（`0x80070003`）→ 1 `E_NOT_FOUND`；`E_INVALIDARG`（`0x80070057`）与 `CO_E_NOTINITIALIZED`（`0x800401F0`）→ 3 `E_VERIFY`；其余（含 `REGDB_E_CLASSNOTREG` `0x80040154`、`E_FAIL`、未识别的 `SCHED_E_*` 与 Task Scheduler 服务内部错误）→ 2 `E_INTERNAL`，并在 `err` 中保留 `阶段名 failed: 0xXXXXXXXX` 形式的原始 HRESULT 供判读。JSON 配置错误按 D02：BOM/非 UTF-8/空文件/语法错误/重复键/顶层非对象/尾随内容/超 1 MiB → 3 `E_JSON`；已知字段非字符串 → 3 `E_VERIFY`；字段格式或枚举非法 → 1 `E_ARG`。程序不发起网络连接，因此没有 `E_NET` 与 `E_TIMEOUT` 分支。日志是本程序自产记录，不等于系统遥测；Sysmon、Security 与 TaskScheduler 通道需另行开启，见「对应检测观测」。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<HOST_EXE>`（2.4 节）、`<CONFIG_FILE>`、`<LOG_LEVEL>`（均 2.4 节），以及按交接需求行与 D02 命名规则在卡内声明的 `<TASK_NAME>`（语义对齐 D02 2.7 的 `<SCHTASK_NAME>` 约束）、`<START_BOUNDARY>`、`<ARGUMENTS>`；新增占位符跨卡复用前应先登记到 D02 第 2 节并同步术语表。C++ 编译期默认为 `CSKF_<NAME>_DEFAULT` 宏，尖括号占位符只出现在卡头、表格与正文说明中，不写进源码常量。

| 占位符 | 类型与默认值（D02 / 本卡） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TASK_NAME>`（本卡声明，对齐 D02 `<SCHTASK_NAME>`） | string，默认 `CSKF-Lab-Task`；1–64 字符 `[A-Za-z0-9_-]`，不含 `\`、`/`、空格与 `..` | `task_name` | `CSKF_TASK_NAME` | `CSKF_TASK_NAME_DEFAULT` | `--task-name` | 根文件夹任务名；完整路径为 `\<TASK_NAME>`，用于 `RegisterTaskDefinition` 与 `DeleteTask`；同名任务会被 `TASK_CREATE_OR_UPDATE` 覆盖 |
| `<HOST_EXE>`（D02 2.4） | path，默认 `./host/demo-host.exe`；1–260 字符、`.exe` 结尾、不含引号/控制字符/`..`；`register` 解析为绝对路径并核对存在 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 仅自备宿主；写入 `IExecAction::put_Path`；不针对第三方软件投毒 |
| `<START_BOUNDARY>`（本卡新增） | string，默认 `2030-01-01T00:00:00Z`；严格 RFC 3339：`YYYY-MM-DDTHH:MM:SS[.fff](Z\|±HH:MM)`，含闰年与范围校验 | `start_boundary` | `CSKF_START_BOUNDARY` | `CSKF_START_BOUNDARY_DEFAULT` | `--start-boundary` | `time` 触发器写入 `ITimeTrigger::put_StartBoundary`；`logon` 分支不写入但仍预校验 |
| `<ARGUMENTS>`（本卡新增） | string，默认 `--lab-demo`；0–1024 字符，不含 CR/LF/NUL；允许空串 | `arguments` | `CSKF_ARGUMENTS` | `CSKF_ARGUMENTS_DEFAULT` | `--arguments` | 写入 `IExecAction::put_Arguments`；日志只记长度 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（命令行专有，不写入 JSON）：`--mode <selftest|register|delete>`（默认 `selftest`）、`--trigger <logon|time>`（默认 `logon`）、`--delay-seconds <0..86400>`（默认 `0`，仅 `logon` 触发器写入 `put_Delay`，单位秒）、`--repeat-interval <ISO8601>`（默认 `PT5M`）、`--repeat-duration <ISO8601>`（默认 `PT1H`）、`--principal <interactive|system>`（默认 `interactive`）、`--run-level <limited|highest>`（默认 `limited`）、`--no-run`（仅 `register` 生效，跳过 `IRegisteredTask::Run`）、`--help`（打印用法并退出 0，不读配置、不初始化 COM）。四层合并顺序：命令行显式值 > 非空 `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；空串命令行值只有 `--arguments` 视为有效覆盖。错误分类：未知/缺值参数、枚举或格式非法、数值越界、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；已知字段非字符串、`CoInitializeEx`/`CLSIDFromString` 失败、自检断言失败退出 3（`E_VERIFY`）；配置读取/宿主文件访问被拒或 `0x80070005` 退出 4（`E_PERM`）；宿主文件不存在或 `DeleteTask` 报 `0x80070002` 退出 1（`E_NOT_FOUND`）；其余 COM/服务错误退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（只含本卡 JSON 字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；`C:\lab\host\demo-host.exe` 是占位路径，不含真实主机与凭据）：

```json
{
  "task_name": "CSKF-Lab-Task",
  "host_exe": "C:\\lab\\host\\demo-host.exe",
  "start_boundary": "2030-01-01T00:00:00Z",
  "arguments": "--lab-demo",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`register` 模式要求 `host_exe` 指向的文件存在（相对路径按当前工作目录解析），`selftest` 只校验格式；`logon` 触发器下 `start_boundary` 仍须通过 RFC 3339 校验但不会写入触发器；默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN；JSON 按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只产生本地文件读取（主机审计可能记录文件访问），不初始化 COM、不写任务、不联网；`config.loaded` 只记模式、任务名、宿主路径、触发器、主体、运行级别、起始边界、参数字节数与日志级别，不打印配置原文与任何凭据；`config.unknown_field` 只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `schtaskcom`）、`event`、`session_id`（空串 `""`）、`task_id`（空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`duration_ms`（不适用时省略，不写 `null`）。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`host.resolved`、`com.init`（DEBUG）、`service.create`（DEBUG）、`service.connect`（DEBUG）、`folder.open`（DEBUG）、`task.new`（DEBUG）、`task.build`、`task.register`、`task.run`、`task.run.skipped`、`task.delete`、`register.ok`、`delete.ok`、`selftest.begin`、`selftest.ok`、`fatal`。这些是**本程序自产日志**，不是 Security 日志、TaskScheduler Operational 或 Sysmon 事件。

一条虚构的成功 `register` 流程与一条 `0x80070005` 失败日志示例（时间戳、路径与数值均为示意，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"schtaskcom","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=register task=CSKF-Lab-Task host=./host/demo-host.exe trigger=logon principal=interactive run_level=limited start_boundary=2030-01-01T00:00:00Z arguments_len=10 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.105Z","level":"INFO","component":"schtaskcom","event":"host.resolved","session_id":"","task_id":"","rc":0,"msg":"host executable resolved to absolute path"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"schtaskcom","event":"task.build","session_id":"","task_id":"","rc":0,"msg":"task definition built: trigger=logon principal=interactive run_level=limited hidden=true enabled=true start_when_available=true"}
{"ts":"2026-12-23T08:00:00.135Z","level":"INFO","component":"schtaskcom","event":"task.register","session_id":"","task_id":"","rc":0,"msg":"task registered with TASK_CREATE_OR_UPDATE path=\\CSKF-Lab-Task"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"schtaskcom","event":"task.run","session_id":"","task_id":"","rc":0,"msg":"IRegisteredTask::Run requested a task start"}
{"ts":"2026-12-23T08:10:00.200Z","level":"ERROR","component":"schtaskcom","event":"fatal","session_id":"","task_id":"","rc":4,"msg":"aborted","err":"E_PERM: ITaskFolder::RegisterTaskDefinition failed: 0x80070005"}
```

条件：仅在已授权隔离靶场运行并查看；`stderr` 重定向到仅当前用户可读写的受控文件（如 `2>verify.jsonl`），每行一个完整 JSON 对象，可用 `jq -c . verify.jsonl` 校验，测试后删除，不提交入库；`com.init`/`service.create`/`service.connect`/`folder.open`/`task.new` 仅在 `--log-level DEBUG` 出现。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg`/`err` 只含占位任务名、阶段名与 HRESULT，不含配置原文、口令、令牌或真实用户名；即使删除本地 `.jsonl` 日志，任务 XML、`TaskCache` 注册表、4698/4699 与 TaskScheduler 事件仍独立保留痕迹。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest` 全部离线断言通过并输出 `self-check ok`；`register` 完成组装、注册成功并按需 `Run`；`delete` 删除成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知/缺值参数；`mode`/`trigger`/`principal`/`run-level` 枚举非法；`task_name`/`host_exe`/`start_boundary`/`arguments`/`repeat_interval`/`repeat_duration` 格式或范围非法；`log_level` 非枚举；显式 `--config`/`CSKF_CONFIG` 不存在（`E_ARG`）；`register` 时宿主文件不存在或 `DeleteTask` 返回 `0x80070002`/`0x80070003`（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `CoCreateInstance`/`Connect`/`GetFolder`/`NewTask`/`Run` 等返回未归类 HRESULT（含 `0x80040154`、`E_FAIL`、未识别 `SCHED_E_*`）；配置读取的非常见 I/O 失败；`main` 未预期异常兜底；本卡不联网，无 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、空文件或超 1 MiB（`E_JSON`）；已知 JSON 字段非字符串；`CoInitializeEx` 返回非 `S_OK`/`S_FALSE`（含 `RPC_E_CHANGED_MODE`）；`CLSIDFromString` 失败；`E_INVALIDARG`/`CO_E_NOTINITIALIZED`；自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | `RegisterTaskDefinition`/`Connect`/`DeleteTask`/`GetFolder` 返回 `0x80070005`（如非管理员注册 `SYSTEM` 或 `HighestAvailable`、主体登录类型与参数不匹配、删除他人任务）；配置文件或宿主文件读取被拒（`E_PERM`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 计划任务COM接口注册.cpp taskschd.lib ole32.lib oleaut32.lib comsuppw.lib advapi32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `计划任务COM接口注册.exe`，编译产物不提交；源内已有同组 `#pragma comment(lib, ...)`，命令行列出便于核对）。

校验：`计划任务COM接口注册.exe --selftest`（纯内存离线校验，不调用 `CoInitializeEx`/`CoCreateInstance`、不注册或删除任务；期望 `stdout` 最后一行 `self-check ok`、退出码 0，前面输出配置摘要；`stderr` 可用 `2>verify.jsonl` 重定向后 `jq -c . verify.jsonl` 校验；本卡编写时未在本机编译运行，实际以本地输出为准）。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// 计划任务COM接口注册.cpp 第 n/15 段` 标注注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `计划任务COM接口注册.cpp`。第 1–4 段为编译前提、日志/编码辅助、UTF-8 与严格 JSON 解析，第 5–7 段为参数、校验与四层配置合并，第 8–9 段为 HRESULT 归类、COM 守卫与 `ITaskService` 连接，第 10–13 段为任务定义组装、注册、运行与删除，第 14–15 段为离线自检与模式编排。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，只写意图、约束与失败走向。

### 1. 文件头、编译前提、常量与受控错误

本段给出 `计划任务COM接口注册.cpp` 的用途与安全边界、宏与头文件集合、链接库、D02 配置上限、任务计划固定常量、编译期默认宏以及 `CardError`。所有默认值只用于隔离靶场；`CardError` 把 D02 退出码与短码携带到 `main`，供统一 `fatal` 日志与退出码返回。

```cpp
// 计划任务COM接口注册.cpp 第 1/15 段：文件头、编译前提、常量与受控错误
// 计划任务 COM 接口创建 —— R-C2X-237 源文件头；以下宏需在包含 windows.h 之前生效。
// WIN32_LEAN_AND_MEAN 裁剪 Win32 头文件；NOMINMAX 避免 min/max 宏与 std::min 冲突。
// 用途：通过 Task Scheduler 2.0 COM 接口（ITaskService）组装并注册指向自备宿主的计划任务，
//       按需立即运行或按任务名删除，用于隔离靶场学习持久化机制与检测观测。
// 输入：--config/CSKF_CONFIG（D02 四层配置）与命令行选项；<TASK_NAME>、<HOST_EXE>、
//       <START_BOUNDARY>、<ARGUMENTS>、<LOG_LEVEL> 经四层合并后校验。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 --selftest/--help 摘要；
//       退出码 0–4 按 D02 第 5.1 节。不写真实地址、凭据、口令与第三方宿主。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：Task Scheduler 2.0 与任务计划 COM 接口可用
#endif
#include <windows.h>
#include <objbase.h>          // CLSIDFromString、CoInitializeEx、CoCreateInstance
#include <taskschd.h>         // ITaskService、ITaskDefinition、ITaskFolder 等任务计划接口
#include <comdef.h>           // _bstr_t、_variant_t：BSTR 与 VARIANT 的 RAII 包装
#include <wrl/client.h>       // Microsoft::WRL::ComPtr：COM 接口引用计数 RAII
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <initializer_list>
#include <string>
#include <utility>
#include <vector>
// 导入库：taskschd.lib 提供接口声明与 GUID；comsuppw.lib 提供 _bstr_t/_variant_t 实现。
#pragma comment(lib, "taskschd.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")
#pragma comment(lib, "comsuppw.lib")
#pragma comment(lib, "advapi32.lib")
namespace {
using Microsoft::WRL::ComPtr;
// D02 配置上限与任务计划固定参数：任务固定在根文件夹 "\"，任务名限制 1–64 字符。
constexpr DWORD kMaxCfgBytes = 1048576;
// Task Scheduler 2.0 的固定 CLSID 字面量，与 CLSID_TaskScheduler 等价；通过 CLSIDFromString 解析。
constexpr const wchar_t* kTaskSchedulerClsid = L"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}";
constexpr const wchar_t* kRootFolder = L"\\";
// SERVICE_ACCOUNT 注册分支使用的固定系统账户名；不是操作者真实用户名。
constexpr const wchar_t* kSystemUserId = L"NT AUTHORITY\\SYSTEM";
// 字段长度上限：任务名 64、路径 260（MAX_PATH 语义）、参数 1024；超过即按 E_ARG 拒绝。
constexpr size_t kMaxTaskName = 64;
constexpr size_t kMaxPathLen = 260;
constexpr size_t kMaxArgumentsLen = 1024;
// 编译期默认宏（D02 第四层），值仅作隔离靶场占位，可由 /D 覆盖。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TASK_NAME_DEFAULT
#define CSKF_TASK_NAME_DEFAULT "CSKF-Lab-Task"
#endif
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"
#endif
#ifndef CSKF_START_BOUNDARY_DEFAULT
#define CSKF_START_BOUNDARY_DEFAULT "2030-01-01T00:00:00Z"
#endif
#ifndef CSKF_ARGUMENTS_DEFAULT
#define CSKF_ARGUMENTS_DEFAULT "--lab-demo"
#endif
// CardError：受控异常，code 为 D02 退出码（0–4），shortCode 为 D02 短码，detail 写入 fatal 的 err。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    // 构造时保存退出码、短码与原因文本；不抛异常，仅由 throw 抛出。
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；由配置合并后设置
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，源文件保存为 UTF-8 无 BOM 的 `计划任务COM接口注册.cpp`；`_WIN32_WINNT`、`WIN32_LEAN_AND_MEAN` 等宏在包含头文件前定义。
检测/噪声：无独立行为，随主流程（配置加载、`register`/`delete` 或 `selftest`）触发；本段只有编译期声明与静态存储，不调用 COM、不写任务与文件。

### 2. JSON Lines 日志与字符编码辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与字符串/编码辅助：`levelOf` 解析日志级别名，`jsonEscape` 转义单行文本，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并写出固定字段行；`ansiToWide`、`wideToUtf8`、`argvToUtf8`、`utf8ToWide` 统一命令行、配置与 COM 宽字符参数之间的编码；`winErr` 与 `hresultHex` 格式化错误码。

```cpp
// 计划任务COM接口注册.cpp 第 2/15 段：JSON Lines 日志与字符编码辅助
// levelOf：把级别名映射为 0..3 阈值；输入配置值或日志常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!s) return -1;
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；输入原始文本，返回不含外层引号的字符串内容。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠前加转义符；其余可打印字符原样保留，UTF-8 多字节不拆开
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        // C0 控制字符统一转成 \u00XX，防止日志行被换行或控制符破坏
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入为空，返回 YYYY-MM-DDTHH:MM:SS.mmmZ。
std::string utcNow() {
    // 先取 Unix 毫秒时间，再拆成秒与毫秒两部分
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);  // 始终按 UTC 输出，不依赖本地时区
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；固定字段每行必出，可选 err/duration_ms 仅提供时写。
// 失败分支：lvl < g_logLevel 时直接返回；msg/err 截断到 256 字节；写失败不影响退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long durationMs = -1) {
    // 阈值过滤：低于当前日志级别的消息直接丢弃，避免 DEBUG 细节淹没关键失败记录
    if (lvl < g_logLevel) return;
    // 按固定字段顺序拼接：ts/level/component/event/session_id/task_id/rc/msg
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"schtaskcom\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 字段：含短码与阶段/HRESULT 文本，同样限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 duration_ms 字段：仅非负时写出，不写 null 占位
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    // 写 stderr 并立即刷新；写失败不改变退出码与主流程
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// ansiToWide：把 main 的 ANSI 代码页 argv 转为 UTF-16；空串返回空 wstring。
std::wstring ansiToWide(const char* s) {
    if (!s || !*s) return {};
    // 先查询所需 wchar_t 数量（含结尾 NUL），再分配并转换
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// wideToUtf8：把 UTF-16 文本转为 UTF-8；空串返回空串，失败返回空串。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    // 先查询 UTF-8 字节数，再分配并转换；用于日志输出任务完整路径
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &out[0], n, nullptr, nullptr);
    return out;
}
// argvToUtf8：argv（CP_ACP）→ UTF-16 → UTF-8，使内部配置值与日志统一按 UTF-8 处理。
std::string argvToUtf8(const char* s) {
    if (!s || !*s) return {};
    return wideToUtf8(ansiToWide(s));
}
// utf8ToWide：把内部 UTF-8 字符串转为 UTF-16 供 COM 宽字符参数使用；输入已通过 UTF-8 校验。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    // MB_ERR_INVALID_CHARS：非法 UTF-8 序列直接失败返回空串，避免静默替换
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &w[0], n);
    return w;
}
// winErr：把 Win32 错误码格式化为十进制文本，不调用 FormatMessage，避免本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// hresultHex：把 HRESULT 格式化为 0x 开头的 8 位十六进制文本，用于日志 err 与错误详情。
std::string hresultHex(HRESULT hr) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(hr));
    return b;
}
```

条件：见卡头前提；本段另需 `stderr` 可写（写失败被忽略）；编码转换只处理命令行 ASCII 占位值与 UTF-8 配置文本，不打印真实用户名或配置原文。
检测/噪声：无独立行为，随主流程各阶段触发；日志写 `stderr` 是本程序自产记录，重定向到文件时由调用方 shell 创建与写入，不是系统审计事件。

### 3. UTF-8 合法性校验

本段提供 `validUtf8`：在 JSON 解析前按 RFC 3629 逐码点校验配置文本，拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与 UTF-16 代理区码点。输入为完整配置文本，返回布尔值；失败由 `loadConfig` 归 `E_JSON`（退出 3）。

```cpp
// 计划任务COM接口注册.cpp 第 3/15 段：UTF-8 合法性校验
// validUtf8：按 RFC 3629 校验字节串是否为合法 UTF-8；输入 s，返回 true 表示全部码点合法，
// false 表示序列截断、续字节非法、过长编码、越界或代理项。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描：i 为当前码点首字节偏移，每次前进 n 字节
    while (i < s.size()) {
        // 按无符号字节读取，避免高位字节被当作负 char
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位模式确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 剩余字节不足或首字节非法时立即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个校验续字节并拼出完整码点
        for (size_t k = 1; k < n; ++k) {
            // 取第 k 个续字节并确认形如 10xxxxxx
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            // 把续字节低 6 位拼入码点
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、大于 U+10FFFF 以及 UTF-16 代理区码点 D800..DFFF
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 前移一个码点的字节数，继续扫描
        i += n;
    }
    // 全部字节合法后返回 true
    return true;
}
```

条件：见卡头前提；本段为纯内存字节校验，输入已由 `readConfigText` 限制在 1 MiB 内并在 `loadConfig` 中排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、COM 调用、任务注册或注册表写入。

### 4. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器：顶层必须是对象，拒绝重复键、尾随内容、非法转义、孤立代理项与非 RFC 8259 数值；已知字段必须为字符串并存入 `fields`，已知字段值非字符串置 `badType`，未知顶层字段名记入 `unknownFields`。解析器只做语法与类型校验，不保存配置原文到日志。

```cpp
// 计划任务COM接口注册.cpp 第 4/15 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为外部配置文本引用，p 为解析游标，depth 限制嵌套深度防栈耗尽。
// badType 标记已知字段值非字符串（调用方归 E_VERIFY），fields 保存已知字符串字段，unknownFields 记录未知顶层键名。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    // 递归深度计数：超过 64 层即拒绝，避免深嵌套耗尽栈
    int depth = 0;
    bool badType = false;
    std::vector<std::pair<std::string, std::string>> fields;
    std::vector<std::string> unknownFields;
    // 构造函数只保存文本引用，不复制内容；调用方须保证 text 在解析期间存活
    explicit MiniJson(const std::string& t) : s(t) {}
    // isKnownKey：判断顶层键是否属于本卡已知字段；未知字段只记字段名，不做类型约束
    bool isKnownKey(const std::string& k) const {
        static const char* known[] = {"task_name", "host_exe", "start_boundary", "arguments", "log_level"};
        for (const char* item : known) if (k == item) return true;
        return false;
    }
    // ws：跳过 JSON 允许的空格、制表、回车与换行，不移动其他字符
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量；成功前移对应长度并返回 true，失败不移动游标
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n; return true;
    }
    // hex4：读取 4 位十六进制码元并写入 out；剩余不足 4 位或遇非十六进制字符返回 false
    bool hex4(unsigned int& out) {
        // 先确认剩余字符足够 4 位
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            // 兼容大小写十六进制，非法字符记 d=-1
            char c = s[p++];
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                    (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把 \uXXXX 解码出的码点按 1–4 字节 UTF-8 编码追加到 out；输入已排除代理项
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        // 先写前导字节，再依次写续字节
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
    }
    // parseString：解析以双引号起始的 JSON 字符串并解码转义写入 out；
    // 未闭合、原始控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            // 闭合引号结束；原始控制字符（< 0x20）非法
            if (c == '"') return true;
            if (c < 0x20) return false;
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            // 反斜杠后必须跟转义类型字符
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    // 高代理必须紧跟 \u 低代理 DC00..DFFF，再按 UTF-16 公式合成补充平面码点
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    // 孤立低代理直接非法
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    // 码点转为 UTF-8 追加到输出
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    // digits：消费至少一位十进制数字并返回是否成功，供数值词法复用
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumber：按 RFC 8259 校验可选负号、整数、小数与指数；禁止前导零，只验证语法不转数值
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        // 整数部分：单个 0 或多位非零开头数字；后续若还有数字则前导零非法
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        // 小数部分：点号后至少一位数字
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        // 指数部分：e/E 后可带正负号，再接至少一位数字
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parseValue：解析并校验任意 JSON 值；对象拒绝重复键，数组与字面量只校验语法
    bool parseValue() {
        // 进入一层嵌套即加深度，超限或返回前都恢复计数
        if (++depth > 64) { --depth; return false; }
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            std::string tmp;
            if (c == '{') {
                // 嵌套对象：逐键值对解析，局部 keys 表检测重复键
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws();
                    if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                // 数组：逐元素解析，逗号分隔、右方括号结束
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parseTopObject：顶层必须是对象；已知键要求字符串值，非字符串置 badType 并继续校验该值语法；
    // 未知键只保存键名并完整校验其值；重复键直接判失败。
    bool parseTopObject() {
        ws();
        if (p >= s.size() || s[p] != '{') return false;
        ++p; ws();
        // 空对象 {} 合法但不提供任何字段
        if (p < s.size() && s[p] == '}') { ++p; return true; }
        std::vector<std::string> keys;
        for (;;) {
            std::string key;
            ws();
            if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) return false;
            keys.push_back(key); ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws();
            if (isKnownKey(key)) {
                // 已知字段：值为字符串则解码保存；否则置 badType 并按通用值校验语法
                if (p < s.size() && s[p] == '"') {
                    std::string val;
                    if (!parseString(val)) return false;
                    fields.emplace_back(key, val);
                } else {
                    badType = true;
                    if (!parseValue()) return false;
                }
            } else {
                // 未知顶层字段：只记字段名（日志 WARN 用），其值仍须语法合法
                if (!parseValue()) return false;
                unknownFields.push_back(key);
            }
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; break; }
            return false;
        }
        return true;
    }
    // parse：整段配置入口；顶层对象解析完成后必须恰好到达文本末尾，尾随内容判失败
    bool parse() { return parseTopObject() && (ws(), p == s.size()); }
};
```

条件：见卡头前提；本段另需输入文本已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，解析期间 `text` 必须保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不调用 COM、不写文件与注册表。

### 5. 命令行选项、枚举校验与用法

本段定义 `Options` 保存命令行显式值与来源标记，提供 `isOneOf` 枚举判断、`parseU64` 防溢出十进制解析、`usage` 帮助文本与 `parseArgs`。`parseArgs` 逐项识别 `--mode`、`--config`、`--log-level`、`--task-name`、`--host-exe`、`--start-boundary`、`--arguments`、`--trigger`、`--delay-seconds`、`--repeat-interval`、`--repeat-duration`、`--principal`、`--run-level`、`--no-run` 与 `--help`；未知参数、缺值或枚举非法统一抛 `CardError(1, "E_ARG")`，`--help` 直接返回由 `run` 打印用法并退出 0。

```cpp
// 计划任务COM接口注册.cpp 第 5/15 段：命令行选项、枚举校验与用法
// Options：命令行解析结果；字符串字段保存 argv（已转为 UTF-8）的显式值，
// cli* 标记记录该字段是否来自命令行，以决定能否覆盖环境变量与 JSON 层。
struct Options {
    std::string configPath, logLevel;
    bool explicitConfig = false, cliLogLevel = false, help = false;
    std::string taskName, hostExe, startBoundary, arguments;
    bool cliTaskName = false, cliHostExe = false, cliStartBoundary = false, cliArguments = false;
    // 命令行专有选项：模式、触发器、主体、运行级别、重复周期、延迟与 --no-run
    std::string mode = "selftest", trigger = "logon", principal = "interactive", runLevel = "limited";
    std::string repeatInterval = "PT5M", repeatDuration = "PT1H";
    DWORD delaySeconds = 0;
    bool noRun = false;
};
// isOneOf：判断值是否在允许枚举列表内；供 parseArgs 统一拒绝未知枚举。
bool isOneOf(const std::string& v, std::initializer_list<const char*> allowed) {
    for (const char* x : allowed) if (v == x) return true;
    return false;
}
// parseU64：逐字符解析无符号十进制整数并写入 out；输入 C 字符串，空串、非数字或溢出返回 false。
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        // 拒绝任何非十进制数字字符，避免负号、空格与十六进制混入
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        // 乘法前检查溢出，防止大数回绕绕过上界校验
        if (v > (0xFFFFFFFFFFFFFFFFULL - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v; return true;
}
// usage：向 stdout 打印本卡命令行用法与隔离靶场提示，无输入/返回值。
void usage() {
    std::printf("Scheduled task COM registration lab tool (R-C2X-237, isolated lab only)\n"
                "  --mode <selftest|register|delete>   mode (default selftest; selftest never touches COM)\n"
                "  --config <file>                    JSON config (D02: CLI > env > JSON > macro)\n"
                "  --log-level <L>                    DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --task-name <name>                 root task name, 1-64 [A-Za-z0-9_-]\n"
                "  --host-exe <path>                  self-built host exe, .exe suffix\n"
                "  --start-boundary <rfc3339>         time trigger start (YYYY-MM-DDTHH:MM:SSZ)\n"
                "  --arguments <text>                 ExecAction.Arguments (default --lab-demo)\n"
                "  --trigger <logon|time>             TASK_TRIGGER_LOGON or TASK_TRIGGER_TIME\n"
                "  --delay-seconds <0..86400>         ILogonTrigger::put_Delay (logon trigger only)\n"
                "  --repeat-interval <ISO8601>        Repetition.Interval (default PT5M)\n"
                "  --repeat-duration <ISO8601>        Repetition.Duration (default PT1H)\n"
                "  --principal <interactive|system>   TASK_LOGON_INTERACTIVE_TOKEN or SERVICE_ACCOUNT\n"
                "  --run-level <limited|highest>      TASK_RUNLEVEL_LUA or TASK_RUNLEVEL_HIGHEST\n"
                "  --no-run                           register only, skip IRegisteredTask::Run\n"
                "  --help                             print this message and exit 0\n");
}
// parseArgs：顺序扫描 argv，返回 Options；缺值、未知参数、枚举非法或 delay 越界均抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        // 把当前 argv 从 ANSI 代码页转为 UTF-8；后续选项比较与值保存都用 UTF-8
        std::string a = argvToUtf8(argv[i]);
        // need lambda：取下一个参数值并前移游标；缺失时抛 E_ARG，返回已转 UTF-8 的字符串
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argvToUtf8(argv[++i]);
        };
        // --help 只标记，由 run 打印用法并退出 0，不继续解析配置
        if (a == "--help") { o.help = true; return o; }
        else if (a == "--mode") {
            // 模式枚举：selftest 离线、register 注册并可选运行、delete 删除
            o.mode = need("--mode");
            if (!isOneOf(o.mode, {"selftest", "register", "delete"}))
                throw CardError(1, "E_ARG", "--mode must be selftest|register|delete");
        } else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--task-name") { o.taskName = need("--task-name"); o.cliTaskName = true; }
        else if (a == "--host-exe") { o.hostExe = need("--host-exe"); o.cliHostExe = true; }
        else if (a == "--start-boundary") { o.startBoundary = need("--start-boundary"); o.cliStartBoundary = true; }
        // --arguments 允许空串：need 只检查是否存在下一个 argv，不要求非空
        else if (a == "--arguments") { o.arguments = need("--arguments"); o.cliArguments = true; }
        else if (a == "--trigger") {
            // 触发器枚举：logon 对应 TASK_TRIGGER_LOGON，time 对应 TASK_TRIGGER_TIME
            o.trigger = need("--trigger");
            if (!isOneOf(o.trigger, {"logon", "time"}))
                throw CardError(1, "E_ARG", "--trigger must be logon|time");
        } else if (a == "--principal") {
            // 主体枚举：interactive 用交互令牌，system 用服务账户（需管理员）
            o.principal = need("--principal");
            if (!isOneOf(o.principal, {"interactive", "system"}))
                throw CardError(1, "E_ARG", "--principal must be interactive|system");
        } else if (a == "--run-level") {
            // 运行级别枚举：limited 最低权限，highest 最高可用（非管理员通常被拒）
            o.runLevel = need("--run-level");
            if (!isOneOf(o.runLevel, {"limited", "highest"}))
                throw CardError(1, "E_ARG", "--run-level must be limited|highest");
        } else if (a == "--delay-seconds") {
            // 登录触发器延迟秒数：0..86400；解析失败或越界按 E_ARG 拒绝
            UINT64 v = 0;
            if (!parseU64(need("--delay-seconds").c_str(), v) || v > 86400)
                throw CardError(1, "E_ARG", "--delay-seconds out of range 0..86400");
            o.delaySeconds = static_cast<DWORD>(v);
        } else if (a == "--repeat-interval") { o.repeatInterval = need("--repeat-interval"); }
        else if (a == "--repeat-duration") { o.repeatDuration = need("--repeat-duration"); }
        // --no-run 无值开关：仅 register 模式生效，跳过 IRegisteredTask::Run
        else if (a == "--no-run") { o.noRun = true; }
        // 未知参数直接拒绝，避免拼写错误被静默忽略
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```

条件：见卡头前提；`--help` 不读配置、不初始化 COM；所有参数值仅保存在内存，重复周期与起始边界在配置加载阶段进一步校验。
检测/噪声：参数解析阶段只读 argv 与内存，不写文件、不调用 COM、不注册任务；非法参数抛 `CardError(1,"E_ARG")` 并在 `main` 写一条 `fatal`。

### 6. 字段格式校验：RFC 3339、ISO 8601 duration、任务名与路径

本段实现配置字段的纯函数校验：`allDigits`/`read2`/`daysInMonth`/`isValidRfc3339` 按日历与时钟范围校验 `<START_BOUNDARY>`；`isValidIsoDuration` 校验 `Repetition.Interval`/`Duration` 的 ISO 8601 duration 形状；`isValidTaskName`、`isValidHostPath`、`isValidArguments` 分别限制任务名、宿主路径与动作参数。所有函数不抛异常，返回布尔值，由 `loadConfig` 统一转成 `E_ARG`。

```cpp
// 计划任务COM接口注册.cpp 第 6/15 段：字段格式校验（RFC 3339 / ISO 8601 duration / 任务名 / 路径）
// allDigits：检查 s 从 pos 起连续 n 个字符是否全为 ASCII 十进制数字；越界或非数字返回 false。
bool allDigits(const std::string& s, size_t pos, size_t n) {
    for (size_t i = 0; i < n; ++i)
        if (pos + i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[pos + i]))) return false;
    return true;
}
// read2：把 s[pos..pos+1] 两位 ASCII 数字拼成 0..99；调用前须已用 allDigits 校验范围。
int read2(const std::string& s, size_t pos) {
    return (s[pos] - '0') * 10 + (s[pos + 1] - '0');
}
// isLeapYear：按公历闰年规则（能被 4 整除且不能被 100 整除，或能被 400 整除）判断闰年。
bool isLeapYear(int year) { return (year % 4 == 0 && year % 100 != 0) || year % 400 == 0; }
// daysInMonth：返回给定年月的天数；2 月按闰年返回 28 或 29，调用方保证 month 在 1..12。
int daysInMonth(int year, int month) {
    static const int days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (month == 2 && isLeapYear(year)) return 29;
    return days[month - 1];
}
// isValidRfc3339：校验 YYYY-MM-DDTHH:MM:SS[.fff](Z|±HH:MM)；
// 输入 <START_BOUNDARY>，返回 true 表示日期合法、时间合法且带时区偏移，否则 false。
bool isValidRfc3339(const std::string& s) {
    // 最短形式 YYYY-MM-DDTHH:MM:SSZ 共 20 字符；先校验固定分隔位与数字位
    if (s.size() < 20) return false;
    if (!allDigits(s, 0, 4) || s[4] != '-' || !allDigits(s, 5, 2) || s[7] != '-' ||
        !allDigits(s, 8, 2) || (s[10] != 'T' && s[10] != 't') || !allDigits(s, 11, 2) ||
        s[13] != ':' || !allDigits(s, 14, 2) || s[16] != ':' || !allDigits(s, 17, 2))
        return false;
    // 拆出年月日与时分秒数值
    int year = (s[0] - '0') * 1000 + (s[1] - '0') * 100 + (s[2] - '0') * 10 + (s[3] - '0');
    int month = read2(s, 5), day = read2(s, 8);
    int hour = read2(s, 11), minute = read2(s, 14), second = read2(s, 17);
    // 日历与时钟范围校验：月 1–12、日按当月天数（含闰年）、时 0–23、分/秒 0–59
    if (month < 1 || month > 12) return false;
    if (day < 1 || day > daysInMonth(year, month)) return false;
    if (hour > 23 || minute > 59 || second > 59) return false;
    size_t p = 19;
    // 可选小数秒：小数点后至少一位数字
    if (p < s.size() && s[p] == '.') {
        ++p;
        size_t start = p;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        if (p == start) return false;
    }
    // 时区偏移必填：Z/z 或 ±HH:MM；缺失偏移不是本卡接受的 RFC 3339
    if (p >= s.size()) return false;
    if (s[p] == 'Z' || s[p] == 'z') return p + 1 == s.size();
    if (s[p] != '+' && s[p] != '-') return false;
    if (p + 6 != s.size()) return false;
    if (!allDigits(s, p + 1, 2) || s[p + 3] != ':' || !allDigits(s, p + 4, 2)) return false;
    // 偏移小时 0–23、分钟 0–59；±00:00 视为合法偏移文本
    int offH = read2(s, p + 1), offM = read2(s, p + 4);
    if (offH > 23 || offM > 59) return false;
    return true;
}
// isValidIsoDuration：校验 Repetition.Interval/Duration 的 ISO 8601 duration（如 PT5M、P1DT2H）；
// 必须 P 开头、至少一个“数字+单位”分量；T 之前只允许 Y/M/W/D，之后只允许 H/M/S，T 至多一次。
bool isValidIsoDuration(const std::string& s) {
    if (s.size() < 3 || s[0] != 'P') return false;
    size_t i = 1; bool inTime = false, any = false;
    while (i < s.size()) {
        if (s[i] == 'T') {
            // T 至多出现一次，且其后必须至少还有一个分量
            if (inTime || i + 1 >= s.size()) return false;
            inTime = true; ++i; continue;
        }
        // 读取至少一位数字作为分量值
        size_t start = i;
        while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        if (i == start || i >= s.size()) return false;
        char unit = s[i++];
        // 单位必须与所在区段匹配：日期段 Y/M/W/D，时间段 H/M/S
        bool ok = inTime ? (unit == 'H' || unit == 'M' || unit == 'S')
                         : (unit == 'Y' || unit == 'M' || unit == 'W' || unit == 'D');
        if (!ok) return false;
        any = true;
    }
    return any;
}
// isValidTaskName：任务名 1–64 字符，仅 ASCII 字母、数字、下划线与连字符；拒绝路径分隔符与 ..。
bool isValidTaskName(const std::string& s) {
    if (s.empty() || s.size() > kMaxTaskName) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                  (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// isValidHostPath：宿主路径 1–260 字符、以 .exe 结尾（不区分大小写）、不含 .. 或引号/换行/控制字符。
bool isValidHostPath(const std::string& s) {
    if (s.empty() || s.size() > kMaxPathLen) return false;
    // 拒绝引号、CR、LF、NUL 等会破坏任务 XML 或命令行语义的字符
    for (unsigned char c : s)
        if (c == '"' || c == '\r' || c == '\n' || c == '\0') return false;
    if (s.find("..") != std::string::npos) return false;
    // 后缀必须 .exe（小写化后比较），避免把脚本或 DLL 误填为动作路径
    if (s.size() < 4) return false;
    std::string tail = s.substr(s.size() - 4);
    for (char& c : tail) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return tail == ".exe";
}
// isValidArguments：ExecAction.Arguments 0–1024 字符，不含 CR/LF/NUL；允许空串。
bool isValidArguments(const std::string& s) {
    if (s.size() > kMaxArgumentsLen) return false;
    for (unsigned char c : s)
        if (c == '\r' || c == '\n' || c == '\0') return false;
    return true;
}
```

条件：见卡头前提；本段为纯内存字符串校验，输入来自命令行、环境变量、JSON 或编译期默认宏合并后的值，不调用系统 API。
检测/噪声：无独立行为，随主流程（配置加载与离线自检）触发；不产生文件、COM 调用或任务注册，不写日志。

### 7. 配置文件读取、四层合并与最终校验

本段实现 `readConfigText` 与 `loadConfig`：按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 定位配置，分块读取并限制 1 MiB，默认文件缺失跳过 JSON 层记 WARN，显式路径缺失按 `E_ARG`，读取被拒按 `E_PERM`；`loadConfig` 拒绝 BOM、非法 UTF-8、空文件与非法 JSON，按命令行 > 非空环境变量 > JSON 字段 > 编译期默认宏合并六个字段，校验枚举与格式后更新 `g_logLevel` 并输出 `config.loaded` 摘要（只记字段值与参数字节数，不打印配置原文）。

```cpp
// 计划任务COM接口注册.cpp 第 7/15 段：配置文件读取、四层合并与最终校验
// Config：合并并校验后的最终运行配置；字符串值统一为 UTF-8，D02 占位符与命令行专有选项合并存放。
struct Config {
    std::string taskName, hostExe, startBoundary, arguments, logLevel;
    // 以下为命令行专有选项：模式、触发器、主体、运行级别、重复周期、延迟与 --no-run
    std::string mode = "selftest", trigger = "logon", principal = "interactive", runLevel = "limited";
    std::string repeatInterval = "PT5M", repeatDuration = "PT1H";
    DWORD delaySeconds = 0;
    bool noRun = false;
    // 配置文件路径与是否成功加载 JSON 层，仅用于日志与排查，不参与 COM 调用
    std::string configPath;
    bool configLoaded = false;
};
// readConfigText：读取 JSON 配置文件到 out；返回 true 表示读到内容，false 表示默认文件缺失已跳过。
// 失败分支：显式路径缺失 E_ARG(1)、读取被拒 E_PERM(4)、超 1 MiB E_JSON(3)、其他打开/读取失败 E_INTERNAL(2)。
bool readConfigText(const std::wstring& path, bool explicitConfig, std::string& out) {
    // 只读共享打开：期间其他进程可读不可写；句柄在各分支显式关闭防止泄漏
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 文件或路径不存在：默认配置跳过 JSON 层，显式指定则按 E_ARG 拒绝
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitConfig) throw CardError(1, "E_ARG", "explicit config not found");
            emitLog(2, "WARN", "config.default_missing", 0, "default config missing; skipped");
            return false;
        }
        // 访问被拒单独归 E_PERM(4)，不与其他打开失败混淆
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    // 分块读取并累计到 data，超过 1 MiB 立即关闭句柄并按 E_JSON 拒绝
    std::string data;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            // 读取被拒归 E_PERM(4)，其余读取失败归 E_INTERNAL(2)
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        // got == 0 表示到达文件末尾
        if (got == 0) break;
        data.append(buf, got);
        // 及时检查上限，避免按恶意大文件持续分配内存
        if (data.size() > kMaxCfgBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
    }
    CloseHandle(h);
    out.swap(data);
    return true;
}
// loadConfig：完成 D02 四层配置合并、JSON 严格校验、枚举/格式校验与 config.loaded 摘要日志；
// 返回最终 Config，任何校验失败按对应退出码抛 CardError。
Config loadConfig(const Options& o) {
    // 1. 配置路径：--config > CSKF_CONFIG（非空）> CSKF_CONFIG_DEFAULT；显式路径缺失不回退
    std::string cfgPath = o.configPath;
    bool explicitConfig = o.explicitConfig;
    if (cfgPath.empty()) {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) { cfgPath = argvToUtf8(envCfg); explicitConfig = true; }
        else cfgPath = CSKF_CONFIG_DEFAULT;
    }
    std::string text;
    bool loaded = readConfigText(utf8ToWide(cfgPath), explicitConfig, text);
    // MiniJson 只保存 text 引用，声明在 text 之后，解析期间 text 保持有效
    MiniJson json(text);
    if (loaded) {
        // 2. JSON 层严格校验：拒绝 UTF-8 BOM、非法 UTF-8、空文件、语法错误、重复键、非对象与尾随内容
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        if (text.empty()) throw CardError(3, "E_JSON", "config is empty");
        if (!json.parse())
            throw CardError(3, "E_JSON", "config JSON invalid, duplicate key, non-object or trailing content");
        // 已知字段非字符串归 E_VERIFY(3)；未知字段只记字段名，不打印值
        if (json.badType) throw CardError(3, "E_VERIFY", "known config field must be a string");
        for (const auto& k : json.unknownFields)
            emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    }
    // 3. 四层合并：命令行显式值 > 非空环境变量 > JSON 字符串字段 > 编译期默认宏
    auto pick = [&](bool cliSet, const std::string& cliVal, const char* envName,
                    const char* jsonKey, const char* defVal) -> std::string {
        // 第一层：命令行显式给出即采用，包括 --arguments 的空串
        if (cliSet) return cliVal;
        // 第二层：环境变量非空才覆盖；值按 CP_ACP 传入，统一转成 UTF-8
        const char* env = std::getenv(envName);
        if (env && *env) return argvToUtf8(env);
        // 第三层：JSON 已知字符串字段；MiniJson 已保证其值为字符串
        for (const auto& kv : json.fields)
            if (kv.first == jsonKey) return kv.second;
        // 第四层：编译期默认宏
        return defVal;
    };
    Config cfg;
    // 命令行专有选项原样带入，不在 JSON 中重复定义
    cfg.mode = o.mode; cfg.trigger = o.trigger; cfg.principal = o.principal; cfg.runLevel = o.runLevel;
    cfg.repeatInterval = o.repeatInterval; cfg.repeatDuration = o.repeatDuration;
    cfg.delaySeconds = o.delaySeconds; cfg.noRun = o.noRun;
    cfg.taskName = pick(o.cliTaskName, o.taskName, "CSKF_TASK_NAME", "task_name", CSKF_TASK_NAME_DEFAULT);
    cfg.hostExe = pick(o.cliHostExe, o.hostExe, "CSKF_HOST_EXE", "host_exe", CSKF_HOST_EXE_DEFAULT);
    cfg.startBoundary = pick(o.cliStartBoundary, o.startBoundary, "CSKF_START_BOUNDARY",
                             "start_boundary", CSKF_START_BOUNDARY_DEFAULT);
    cfg.arguments = pick(o.cliArguments, o.arguments, "CSKF_ARGUMENTS", "arguments", CSKF_ARGUMENTS_DEFAULT);
    cfg.logLevel = pick(o.cliLogLevel, o.logLevel, "CSKF_LOG_LEVEL", "log_level", CSKF_LOG_LEVEL_DEFAULT);
    // 4. 校验最终值：日志级别枚举、任务名、宿主路径、RFC 3339 起点、参数与重复周期；失败退出 1
    int lvl = levelOf(cfg.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR");
    g_logLevel = lvl;  // 校验通过后立即生效，后续 config.loaded 按该级别过滤
    if (!isValidTaskName(cfg.taskName))
        throw CardError(1, "E_ARG", "task_name must be 1-64 chars of [A-Za-z0-9_-]");
    if (!isValidHostPath(cfg.hostExe))
        throw CardError(1, "E_ARG", "host_exe must be a 1-260 char .exe path without quotes or '..'");
    if (!isValidRfc3339(cfg.startBoundary))
        throw CardError(1, "E_ARG", "start_boundary must be RFC 3339 (YYYY-MM-DDTHH:MM:SS[.fff](Z|+HH:MM|-HH:MM))");
    if (!isValidArguments(cfg.arguments))
        throw CardError(1, "E_ARG", "arguments exceeds 1024 chars or contains control characters");
    if (!isValidIsoDuration(cfg.repeatInterval))
        throw CardError(1, "E_ARG", "repeat_interval must be an ISO 8601 duration like PT5M");
    if (!isValidIsoDuration(cfg.repeatDuration))
        throw CardError(1, "E_ARG", "repeat_duration must be an ISO 8601 duration like PT1H");
    cfg.configPath = cfgPath; cfg.configLoaded = loaded;
    // 5. 摘要日志：只输出占位符、枚举与参数字节数，不打印配置原文与任何真实凭据
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: mode=" + cfg.mode + " task=" + cfg.taskName + " host=" + cfg.hostExe +
            " trigger=" + cfg.trigger + " principal=" + cfg.principal + " run_level=" + cfg.runLevel +
            " start_boundary=" + cfg.startBoundary + " arguments_len=" + std::to_string(cfg.arguments.size()) +
            " log_level=" + cfg.logLevel + " json_loaded=" + (loaded ? "true" : "false"));
    return cfg;
}
```

条件：见卡头前提；配置路径与测试值仅使用临时目录或隔离靶场占位值；读取只读打开，不修改配置文件；显式路径缺失或读到目录按错误返回。
检测/噪声：配置加载会读取文件并写 `stderr` JSON Lines（`config.loaded` 与可选 WARN）；`config.unknown_field` 只含字段名，不输出值；纯本地操作，不初始化 COM、不写任务、不联网。

### 8. HRESULT 归类、COM 初始化守卫与宿主路径解析

本段提供 `classifyHresult`（把 HRESULT 映射到 D02 退出码与短码）、`throwHresult`（携带阶段名与十六进制 HRESULT 抛 `CardError`）、`ComGuard`（`CoInitializeEx` 的 RAII 守卫，析构时配对 `CoUninitialize`）与 `resolveHostExe`（`GetFullPathNameW` → `GetFileAttributesW`，仅在 `register` 模式调用）。

```cpp
// 计划任务COM接口注册.cpp 第 8/15 段：HRESULT 归类、COM 初始化守卫与宿主路径解析
// classifyHresult：把 COM/Win32 HRESULT 归类到 D02 退出码与短码；成功返回 0 并写 E_OK。
int classifyHresult(HRESULT hr, const char** shortCode) {
    if (SUCCEEDED(hr)) {
        if (shortCode) *shortCode = "E_OK";
        return 0;
    }
    // 按本卡约定逐类映射：权限→4，未找到→1，参数/初始化→3，其余→2
    switch (hr) {
    case E_ACCESSDENIED:  // 0x80070005：SYSTEM/highest 无管理员、登录类型不匹配、删除他人任务
        if (shortCode) *shortCode = "E_PERM";
        return 4;
    case HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND):  // 0x80070002：DeleteTask 目标不存在
    case HRESULT_FROM_WIN32(ERROR_PATH_NOT_FOUND):  // 0x80070003：路径不存在
        if (shortCode) *shortCode = "E_NOT_FOUND";
        return 1;
    case E_INVALIDARG:            // 0x80070057：参数无效（含部分 StartBoundary/Repetition 拒绝）
    case CO_E_NOTINITIALIZED:     // 0x800401F0：未初始化 COM
        if (shortCode) *shortCode = "E_VERIFY";
        return 3;
    default:
        // 未列入映射的 HRESULT（含 REGDB_E_CLASSNOTREG、E_FAIL、SCHED_E_*）统一按内部错误
        if (shortCode) *shortCode = "E_INTERNAL";
        return 2;
    }
}
// throwHresult：把失败 HRESULT 转为带阶段名与十六进制 HRESULT 的 CardError，供 main 记 fatal。
[[noreturn]] void throwHresult(HRESULT hr, const char* stage) {
    const char* sc = "E_INTERNAL";
    int code = classifyHresult(hr, &sc);
    throw CardError(code, sc, std::string(stage) + " failed: " + hresultHex(hr));
}
// ComGuard：CoInitializeEx 的 RAII 守卫；仅 S_OK/S_FALSE 视为成功，析构按配对规则调用 CoUninitialize。
struct ComGuard {
    bool initialized = false;
    // init：首次调用 CoInitializeEx(COINIT_MULTITHREADED) 并记录成败；重复调用直接返回 S_OK
    HRESULT init() {
        if (initialized) return S_OK;
        HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        // S_OK 与 S_FALSE 都表示初始化计数加一，析构时必须各调用一次 CoUninitialize
        if (hr == S_OK || hr == S_FALSE) initialized = true;
        return hr;
    }
    // 析构：仅在初始化成功时调用一次 CoUninitialize；ComPtr 字段声明在 guard 之后会先释放
    ~ComGuard() { if (initialized) CoUninitialize(); }
};
// resolveHostExe：把 <HOST_EXE> 解析为绝对路径并核对存在且为普通文件；
// 失败分支：路径无法解析/过长/为目录 E_ARG(1)，不存在 E_NOT_FOUND(1)，拒绝访问 E_PERM(4)，其他 E_INTERNAL(2)。
std::wstring resolveHostExe(const Config& cfg) {
    std::wstring in = utf8ToWide(cfg.hostExe);
    // 传入长度 0 查询绝对路径所需缓冲区大小（含结尾 NUL）
    DWORD need = GetFullPathNameW(in.c_str(), 0, nullptr, nullptr);
    if (need == 0) throw CardError(1, "E_ARG", "host_exe path cannot be resolved");
    std::wstring full(static_cast<size_t>(need), L'\0');
    DWORD n = GetFullPathNameW(in.c_str(), need, &full[0], nullptr);
    if (n == 0 || n >= need) throw CardError(1, "E_ARG", "host_exe path too long");
    full.resize(n);
    // 核对文件属性：不存在按 E_NOT_FOUND，目录按 E_ARG，权限拒绝按 E_PERM，其他按 E_INTERNAL
    DWORD attr = GetFileAttributesW(full.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "host_exe not found");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "host_exe access denied");
        throw CardError(2, "E_INTERNAL", "host_exe stat failed: " + winErr(e));
    }
    if (attr & FILE_ATTRIBUTE_DIRECTORY) throw CardError(1, "E_ARG", "host_exe is a directory");
    emitLog(1, "INFO", "host.resolved", 0, "host executable resolved and exists");
    return full;
}
```

条件：见卡头前提；`resolveHostExe` 仅在 `register` 模式调用，`selftest`/`delete` 不要求 `<HOST_EXE>` 存在；`ComGuard` 必须在 `TaskServiceContext` 之前声明以保证析构顺序。
检测/噪声：`GetFullPathNameW` 与 `GetFileAttributesW` 为只读路径/属性查询，不产生进程创建与网络流量；`host.resolved` 只说明已解析到绝对路径，不把真实主机信息写入仓库。

### 9. 任务计划服务连接：CoInitializeEx → CoCreateInstance → Connect → GetFolder

本段定义 `TaskServiceContext` 与 `openTaskService`：按清单行顺序执行 `CoInitializeEx(COINIT_MULTITHREADED)`、`CLSIDFromString`、`CoCreateInstance(CLSCTX_INPROC_SERVER, IID_ITaskService)`、`ITaskService::Connect(_variant_t(), _variant_t(), _variant_t(), _variant_t())` 与 `GetFolder(_bstr_t(L"\\"), &root)`。每一步失败都按 HRESULT 归类抛出，不继续后续调用；成功后 `service` 与 `root` 由 `ComPtr` 在离开作用域时释放。

```cpp
// 计划任务COM接口注册.cpp 第 9/15 段：任务计划服务连接
// TaskServiceContext：保存 ITaskService 与根文件夹 ITaskFolder 的 COM 引用；由 ComPtr 自动 Release。
struct TaskServiceContext {
    ComPtr<ITaskService> service;
    ComPtr<ITaskFolder> root;
};
// openTaskService：执行 COM 初始化 → CLSIDFromString → CoCreateInstance → Connect → GetFolder；
// 输入调用方持有的 guard 与空 context，成功返回后两者可用；任一步失败按 HRESULT 归类抛出。
void openTaskService(TaskServiceContext& ctx, ComGuard& guard) {
    // 1. CoInitializeEx(COINIT_MULTITHREADED)：多线程套间模型，任务计划接口可在任意线程使用
    HRESULT hr = guard.init();
    if (FAILED(hr)) throw CardError(3, "E_VERIFY", "CoInitializeEx failed: " + hresultHex(hr));
    emitLog(0, "DEBUG", "com.init", 0, "CoInitializeEx(COINIT_MULTITHREADED) succeeded");
    // 2. 用固定 CLSID 字面量解析任务计划服务类，避免依赖注册表 ProgID 字符串
    CLSID clsid{};
    hr = CLSIDFromString(kTaskSchedulerClsid, &clsid);
    if (FAILED(hr)) throw CardError(3, "E_VERIFY", "CLSIDFromString failed: " + hresultHex(hr));
    // 3. 进程内激活 ITaskService（Schedule.Service）；类未注册时返回 REGDB_E_CLASSNOTREG 归 E_INTERNAL
    hr = CoCreateInstance(clsid, nullptr, CLSCTX_INPROC_SERVER, IID_ITaskService,
                          reinterpret_cast<void**>(ctx.service.GetAddressOf()));
    if (FAILED(hr)) throwHresult(hr, "CoCreateInstance(ITaskService)");
    emitLog(0, "DEBUG", "service.create", 0, "CoCreateInstance(ITaskService) succeeded");
    // 4. Connect 四个空 VARIANT：连接本机服务、当前用户上下文；不接受远程主机名、账号与口令
    hr = ctx.service->Connect(_variant_t(), _variant_t(), _variant_t(), _variant_t());
    if (FAILED(hr)) throwHresult(hr, "ITaskService::Connect");
    emitLog(0, "DEBUG", "service.connect", 0, "ITaskService::Connect(local, current user) succeeded");
    // 5. GetFolder(L"\\") 取根任务文件夹；后续 NewTask/RegisterTaskDefinition/DeleteTask 都在根下操作
    hr = ctx.service->GetFolder(_bstr_t(L"\\"), ctx.root.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskService::GetFolder");
    emitLog(0, "DEBUG", "folder.open", 0, "root task folder opened");
}
```

条件：见卡头前提；本段只在 `register`/`delete` 模式调用，`selftest` 不执行；调用前须由普通用户或管理员令牌启动且系统 Schedule 服务可访问；`ComGuard` 已通过 `guard.init()` 成功初始化 COM。
检测/噪声：`CoCreateInstance` 会加载 `taskschd.dll` 并连接本机 Task Scheduler 服务（RPC/ALPC 本地调用，无外部网络流量）；`Connect`/`GetFolder` 不创建或修改任务，通常不单独产生 4698/4699，但服务端可能记录任务计划提供程序的前置访问或 COM 激活遥测。

### 10. 新建任务定义、注册信息与主体

本段定义 `newTaskDefinition`、`applyRegistrationInfo` 与 `applyPrincipal`：`NewTask(0, &task)` 新建空定义；`get_RegistrationInfo` 后写作者与描述；`get_Principal` 后按 `--run-level` 设置 `TASK_RUNLEVEL_LUA`/`TASK_RUNLEVEL_HIGHEST`，按 `--principal` 设置 `TASK_LOGON_INTERACTIVE_TOKEN`（默认，无 `UserId`）或 `TASK_LOGON_SERVICE_ACCOUNT`（`UserId=NT AUTHORITY\SYSTEM`，非管理员通常被服务以 `0x80070005` 拒绝）。

```cpp
// 计划任务COM接口注册.cpp 第 10/15 段：新建任务定义、注册信息与主体
// newTaskDefinition：在 ITaskService 上新建空任务定义（flags=0）；失败按 HRESULT 归类抛出，成功返回 ComPtr。
ComPtr<ITaskDefinition> newTaskDefinition(ITaskService* service) {
    ComPtr<ITaskDefinition> task;
    // NewTask(0, &task)：0 为保留标志，返回空 ITaskDefinition，后续手工填写各子对象
    HRESULT hr = service->NewTask(0, task.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskService::NewTask");
    emitLog(0, "DEBUG", "task.new", 0, "empty ITaskDefinition created");
    return task;
}
// applyRegistrationInfo：填写任务作者与描述；只写隔离靶场占位文本，不写入真实用户名、主机名或凭据。
void applyRegistrationInfo(ITaskDefinition* task) {
    ComPtr<IRegistrationInfo> info;
    // get_RegistrationInfo 返回任务元数据对象，put_Author/put_Description 写任务 XML 的 RegistrationInfo
    HRESULT hr = task->get_RegistrationInfo(info.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskDefinition::get_RegistrationInfo");
    hr = info->put_Author(_bstr_t(L"CSKF-Lab"));
    if (FAILED(hr)) throwHresult(hr, "IRegistrationInfo::put_Author");
    hr = info->put_Description(_bstr_t(L"CSKF lab demo task via ITaskService (R-C2X-237)"));
    if (FAILED(hr)) throwHresult(hr, "IRegistrationInfo::put_Description");
}
// applyPrincipal：设置主体运行级别与登录类型；interactive 用 TASK_LOGON_INTERACTIVE_TOKEN，
// system 用 TASK_LOGON_SERVICE_ACCOUNT 并写 UserId=NT AUTHORITY\SYSTEM；失败按 HRESULT 归类抛出。
void applyPrincipal(ITaskDefinition* task, const Config& cfg) {
    ComPtr<IPrincipal> principal;
    // 主体对象描述“以谁的身份运行、是否最高权限、登录类型”，对应任务 XML 的 <Principals>
    HRESULT hr = task->get_Principal(principal.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskDefinition::get_Principal");
    // 运行级别：limited → TASK_RUNLEVEL_LUA（最低权限），highest → TASK_RUNLEVEL_HIGHEST（最高可用）
    TASK_RUNLEVEL_TYPE runLevel = cfg.runLevel == "highest" ? TASK_RUNLEVEL_HIGHEST : TASK_RUNLEVEL_LUA;
    hr = principal->put_RunLevel(runLevel);
    if (FAILED(hr)) throwHresult(hr, "IPrincipal::put_RunLevel");
    if (cfg.principal == "system") {
        // SYSTEM 主体：写固定系统账户并配 SERVICE_ACCOUNT 登录类型；非管理员注册常被拒绝为 0x80070005
        hr = principal->put_UserId(_bstr_t(kSystemUserId));
        if (FAILED(hr)) throwHresult(hr, "IPrincipal::put_UserId");
        hr = principal->put_LogonType(TASK_LOGON_SERVICE_ACCOUNT);
        if (FAILED(hr)) throwHresult(hr, "IPrincipal::put_LogonType(service)");
    } else {
        // 交互令牌：不填 UserId、不保存口令；任务只在交互登录会话中运行（对应清单行的 TASK_LOGON_INTERACTIVE_TOKEN）
        hr = principal->put_LogonType(TASK_LOGON_INTERACTIVE_TOKEN);
        if (FAILED(hr)) throwHresult(hr, "IPrincipal::put_LogonType(interactive)");
    }
}
```

条件：见卡头前提；`newTaskDefinition` 需已成功 `Connect` 并打开根文件夹；`system` 主体与 `highest` 运行级别仅在隔离测试机以管理员验证，普通用户令牌下由服务端返回 `0x80070005` 并按 `E_PERM` 退出 4。
检测/噪声：本段只在内存中构造任务定义对象，尚未调用 `RegisterTaskDefinition`，不产生 4698/4699 与 TaskCache 注册表写入；`task.new` 为 DEBUG 自产日志。

### 11. 重复模式与触发器（`TASK_TRIGGER_LOGON` / `TASK_TRIGGER_TIME`）

本段定义 `applyRepetition` 与 `applyTriggers`：按 `--trigger` 选择 `TASK_TRIGGER_LOGON`（`ILogonTrigger::put_Delay` 秒）或 `TASK_TRIGGER_TIME`（`ITimeTrigger::put_StartBoundary` RFC 3339），两者通过 `ITrigger::get_Repetition` 共用 `IRepetitionPattern`，设置 `put_Interval`/`put_Duration`（ISO 8601 duration）与 `put_StopAtDurationEnd(VARIANT_FALSE)`。时间触发器写入 `<START_BOUNDARY>`；登录触发器不写 `StartBoundary`，但该字段已在配置阶段统一校验。

```cpp
// 计划任务COM接口注册.cpp 第 11/15 段：重复模式与触发器
// applyRepetition：在任意触发器上设置 Repetition（Interval/Duration 为 ISO 8601 duration，如 PT5M/PT1H）。
void applyRepetition(ITrigger* trigger, const Config& cfg) {
    ComPtr<IRepetitionPattern> repetition;
    // get_Repetition 取触发器自带的重复模式对象；该对象须再设置 Interval 与 Duration 才生效
    HRESULT hr = trigger->get_Repetition(repetition.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITrigger::get_Repetition");
    // 间隔与持续时间都用 BSTR 传入，格式已在 loadConfig 阶段校验为合法 ISO 8601 duration
    _bstr_t intervalBstr(utf8ToWide(cfg.repeatInterval).c_str());
    _bstr_t durationBstr(utf8ToWide(cfg.repeatDuration).c_str());
    hr = repetition->put_Interval(intervalBstr);
    if (FAILED(hr)) throwHresult(hr, "IRepetitionPattern::put_Interval");
    hr = repetition->put_Duration(durationBstr);
    if (FAILED(hr)) throwHresult(hr, "IRepetitionPattern::put_Duration");
    // 持续时间结束后不停止重复（StopAtDurationEnd=FALSE），对应 Repetition 默认行为
    hr = repetition->put_StopAtDurationEnd(VARIANT_FALSE);
    if (FAILED(hr)) throwHresult(hr, "IRepetitionPattern::put_StopAtDurationEnd");
}
// applyTriggers：按 --trigger 创建 TASK_TRIGGER_LOGON 或 TASK_TRIGGER_TIME 并设置起点/延迟/重复；
// 任一 QueryInterface 或 put_* 失败都按 HRESULT 归类抛出，不进入 Actions/Settings 阶段。
void applyTriggers(ITaskDefinition* task, const Config& cfg) {
    ComPtr<ITriggerCollection> triggers;
    // 任务定义自带空触发器集合，Create 一次加入一个新触发器
    HRESULT hr = task->get_Triggers(triggers.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskDefinition::get_Triggers");
    ComPtr<ITrigger> trigger;
    if (cfg.trigger == "time") {
        // 时间触发器：Create(TASK_TRIGGER_TIME) 后 QI 为 ITimeTrigger，写入 RFC 3339 StartBoundary
        hr = triggers->Create(TASK_TRIGGER_TIME, trigger.GetAddressOf());
        if (FAILED(hr)) throwHresult(hr, "ITriggerCollection::Create(time)");
        ComPtr<ITimeTrigger> timeTrigger;
        hr = trigger->QueryInterface(IID_PPV_ARGS(timeTrigger.GetAddressOf()));
        if (FAILED(hr)) throwHresult(hr, "QueryInterface(ITimeTrigger)");
        // StartBoundary 已通过严格 RFC 3339 预校验；若服务端仍拒绝，由 RegisterTaskDefinition 返回 HRESULT
        _bstr_t startBstr(utf8ToWide(cfg.startBoundary).c_str());
        hr = timeTrigger->put_StartBoundary(startBstr);
        if (FAILED(hr)) throwHresult(hr, "ITimeTrigger::put_StartBoundary");
    } else {
        // 登录触发器：Create(TASK_TRIGGER_LOGON) 后 QI 为 ILogonTrigger，写入 Delay（LONG 秒）
        hr = triggers->Create(TASK_TRIGGER_LOGON, trigger.GetAddressOf());
        if (FAILED(hr)) throwHresult(hr, "ITriggerCollection::Create(logon)");
        ComPtr<ILogonTrigger> logonTrigger;
        hr = trigger->QueryInterface(IID_PPV_ARGS(logonTrigger.GetAddressOf()));
        if (FAILED(hr)) throwHresult(hr, "QueryInterface(ILogonTrigger)");
        // Delay=0 表示登录即触发；最大 86400 秒已在 parseArgs 限制
        hr = logonTrigger->put_Delay(static_cast<LONG>(cfg.delaySeconds));
        if (FAILED(hr)) throwHresult(hr, "ILogonTrigger::put_Delay");
        // 未设置 UserId：不把操作者真实账户写入任务 XML，触发范围按服务对交互令牌的默认语义处理
    }
    // 两个分支共用 Repetition；StartBoundary 仅对时间触发器写入
    applyRepetition(trigger.Get(), cfg);
}
```

条件：见卡头前提；`time` 触发器的 `<START_BOUNDARY>` 须为未来时刻或配合 `--no-run` 使用，避免注册后立即触发；`repeat_interval`/`repeat_duration` 必须为合法 ISO 8601 duration（如 `PT5M`/`PT1H`）。
检测/噪声：本段只修改内存中的任务定义，不产生系统事件；注册成功后这些字段会体现在 4698 的 `TaskContent` XML（`<Triggers>` 中的 `LogonTrigger`/`TimeTrigger`、`<Repetition>`、`<Delay>` 或 `<StartBoundary>`）与 `System32\Tasks\<TASK_NAME>` 文件中。

### 12. 动作与设置

本段定义 `applyActions`、`applySettings` 与 `fullTaskPath`：`get_Actions` 后 `Create(TASK_ACTION_EXEC)`，转为 `IExecAction` 写入绝对路径 `put_Path(<HOST_EXE>)` 与 `put_Arguments(<ARGUMENTS>)`；`get_Settings` 后依次 `put_Enabled(VARIANT_TRUE)`、`put_StartWhenAvailable(VARIANT_TRUE)`、`put_Hidden(VARIANT_TRUE)`；`fullTaskPath` 将任务名拼成根文件夹路径 `\<TASK_NAME>`，供注册、删除与日志使用。

```cpp
// 计划任务COM接口注册.cpp 第 12/15 段：动作、设置与根路径拼接
// applyActions：创建单个 Exec 动作，把 <HOST_EXE> 的绝对路径写入 Path、<ARGUMENTS> 写入 Arguments；
// hostExeAbsolute 来自 resolveHostExe（register 模式）已核对存在；失败按 HRESULT 归类抛出。
void applyActions(ITaskDefinition* task, const Config& cfg, const std::wstring& hostExeAbsolute) {
    ComPtr<IActionCollection> actions;
    // get_Actions 取任务动作集合；Create(TASK_ACTION_EXEC) 加入一个可执行文件动作
    HRESULT hr = task->get_Actions(actions.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskDefinition::get_Actions");
    ComPtr<IAction> action;
    hr = actions->Create(TASK_ACTION_EXEC, action.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "IActionCollection::Create(exec)");
    // IAction 是通用接口，QueryInterface 为 IExecAction 后才能设置 Path 与 Arguments
    ComPtr<IExecAction> exec;
    hr = action->QueryInterface(IID_PPV_ARGS(exec.GetAddressOf()));
    if (FAILED(hr)) throwHresult(hr, "QueryInterface(IExecAction)");
    // Path 为完整 exe 路径；Task Scheduler 按独立字段解析路径，无需额外加引号
    _bstr_t pathBstr(hostExeAbsolute.c_str());
    hr = exec->put_Path(pathBstr);
    if (FAILED(hr)) throwHresult(hr, "IExecAction::put_Path");
    // Arguments 原样传给宿主命令行；空串也合法，日志只记录其长度
    _bstr_t argsBstr(utf8ToWide(cfg.arguments).c_str());
    hr = exec->put_Arguments(argsBstr);
    if (FAILED(hr)) throwHresult(hr, "IExecAction::put_Arguments");
}
// applySettings：设置 Enabled=TRUE、StartWhenAvailable=TRUE 与 Settings.Hidden=TRUE；
// Hidden 只隐藏任务计划程序界面，不减少 4698、TaskScheduler 事件与任务文件痕迹。
void applySettings(ITaskDefinition* task) {
    ComPtr<ITaskSettings> settings;
    // ITaskSettings 对应任务 XML 的 <Settings> 节点；Hidden 属于 Settings 而非 ITaskDefinition
    HRESULT hr = task->get_Settings(settings.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskDefinition::get_Settings");
    hr = settings->put_Enabled(VARIANT_TRUE);
    if (FAILED(hr)) throwHresult(hr, "ITaskSettings::put_Enabled");
    // 错过计划时间时允许在下次可用时启动，避免因关机/休眠漏触发而观察不到宿主
    hr = settings->put_StartWhenAvailable(VARIANT_TRUE);
    if (FAILED(hr)) throwHresult(hr, "ITaskSettings::put_StartWhenAvailable");
    hr = settings->put_Hidden(VARIANT_TRUE);
    if (FAILED(hr)) throwHresult(hr, "ITaskSettings::put_Hidden");
}
// fullTaskPath：任务位于根文件夹，完整路径为 "\" + 任务名；仅作注册/删除参数与日志文本。
std::wstring fullTaskPath(const std::string& taskName) {
    return std::wstring(kRootFolder) + utf8ToWide(taskName);
}
```

条件：见卡头前提；`applyActions` 须在 `register` 模式传入 `resolveHostExe` 返回的绝对路径，`selftest` 不调用；`Hidden` 仅作界面隐藏演示，不用于规避审计。
检测/噪声：本段只改内存任务定义，不产生系统事件；注册后 `<Settings>` 中 `Enabled`/`StartWhenAvailable`/`Hidden` 会写入任务 XML 与 4698 `TaskContent`，`<Actions><Exec><Command>` 为宿主绝对路径，`<Arguments>` 为占位参数。

### 13. 注册/覆盖、立即运行与删除

本段定义 `registerTaskDefinition`、`runRegisteredTask` 与 `deleteTask`：`RegisterTaskDefinition(<TASK_NAME>, task, TASK_CREATE_OR_UPDATE, userId, password, logonType, sddl, &registered)` 按主体选择 `TASK_LOGON_INTERACTIVE_TOKEN` 或 `TASK_LOGON_SERVICE_ACCOUNT` 并保持 `userId`/`password` 与登录类型匹配；`IRegisteredTask::Run(_variant_t(), &running)` 请求立即运行一次；`DeleteTask(<TASK_NAME>, 0)` 删除同名任务。

```cpp
// 计划任务COM接口注册.cpp 第 13/15 段：注册/覆盖、立即运行与删除
// registerTaskDefinition：以 TASK_CREATE_OR_UPDATE 注册或覆盖同名任务；logonType/userId 必须与主体登录类型一致；
// 失败分支：权限不足 0x80070005→E_PERM(4)，参数无效→E_VERIFY(3)，其余→E_INTERNAL(2)；成功返回 IRegisteredTask。
ComPtr<IRegisteredTask> registerTaskDefinition(ITaskFolder* root, ITaskDefinition* task,
                                              const Config& cfg, std::wstring& outFullPath) {
    outFullPath = fullTaskPath(cfg.taskName);
    // 登录类型与 applyPrincipal 保持一致：service 主体配 TASK_LOGON_SERVICE_ACCOUNT，其余配交互令牌
    TASK_LOGON_TYPE logonType = cfg.principal == "system" ? TASK_LOGON_SERVICE_ACCOUNT
                                                          : TASK_LOGON_INTERACTIVE_TOKEN;
    // 交互令牌 userId 留空；SYSTEM 主体填固定系统账户；password 始终为空，不使用 TASK_LOGON_PASSWORD
    _variant_t userId;
    if (cfg.principal == "system") userId = _bstr_t(kSystemUserId);
    ComPtr<IRegisteredTask> registered;
    _bstr_t pathBstr(outFullPath.c_str());
    // TASK_CREATE_OR_UPDATE(6)：同名任务覆盖更新（安全日志为 4702）；password/sddl 传空 VARIANT
    HRESULT hr = root->RegisterTaskDefinition(pathBstr, task, TASK_CREATE_OR_UPDATE,
                                              userId, _variant_t(), logonType, _variant_t(),
                                              registered.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "ITaskFolder::RegisterTaskDefinition");
    emitLog(1, "INFO", "task.register", 0,
            "task registered with TASK_CREATE_OR_UPDATE path=" + wideToUtf8(outFullPath));
    return registered;
}
// runRegisteredTask：注册成功后调用 IRegisteredTask::Run 立即请求一次运行（空参数 VARIANT）；
// 调用成功仅表示请求已受理，宿主实际启动异步发生；失败按 HRESULT 归类抛出。
void runRegisteredTask(IRegisteredTask* registered) {
    ComPtr<IRunningTask> running;
    HRESULT hr = registered->Run(_variant_t(), running.GetAddressOf());
    if (FAILED(hr)) throwHresult(hr, "IRegisteredTask::Run");
    emitLog(1, "INFO", "task.run", 0, "IRegisteredTask::Run requested a task start");
}
// deleteTask：在根文件夹按完整任务名删除任务（flags=0 为保留参数）；
// 失败分支：不存在 0x80070002→E_NOT_FOUND(1)，权限不足 0x80070005→E_PERM(4)，其余→E_INTERNAL(2)。
void deleteTask(ITaskFolder* root, const Config& cfg) {
    std::wstring fullPath = fullTaskPath(cfg.taskName);
    _bstr_t pathBstr(fullPath.c_str());
    // DeleteTask 只删除任务定义，不会终止已由该任务启动的 <HOST_EXE> 进程
    HRESULT hr = root->DeleteTask(pathBstr, 0);
    if (FAILED(hr)) throwHresult(hr, "ITaskFolder::DeleteTask");
    emitLog(1, "INFO", "task.delete", 0, "task deleted path=" + wideToUtf8(fullPath));
}
```

条件：见卡头前提；`registerTaskDefinition` 仅在 `register` 模式调用，`deleteTask` 仅在 `delete` 模式调用；`TASK_CREATE_OR_UPDATE` 会覆盖同名任务，执行前须确认 `<TASK_NAME>` 非系统既有任务；`delete` 不能替代结束已运行宿主进程。
检测/噪声：`RegisterTaskDefinition` 触发 Security 4698（新建）/4702（更新）、TaskScheduler Operational 106（已注册任务）与 Sysmon 13（若配置覆盖 `TaskCache` 注册表路径），并在 `System32\Tasks\<TASK_NAME>` 生成任务 XML；`Run` 触发 TaskScheduler 200/201（或 100/102）与 Sysmon 1（`svchost.exe`/旧版 `taskeng.exe`/`taskhostw.exe` 派生宿主）；`DeleteTask` 触发 Security 4699 与 TaskScheduler 删除事件。

### 14. 离线自检与断言

本段定义 `requireTrue` 与 `runSelftest`：在完全不调用 `CoInitializeEx`/`CoCreateInstance`、不注册或删除任务的前提下，核对 RFC 3339 与 ISO 8601 duration 校验函数、任务名/路径校验、`classifyHresult` 的四类映射与根文件夹路径拼接，向 `stdout` 输出当前配置摘要与 `self-check ok`，最后写 `selftest.ok`。任一条断言失败抛 `CardError(3, "E_VERIFY")`，由 `main` 输出 `fatal` 并返回退出码 3。

```cpp
// 计划任务COM接口注册.cpp 第 14/15 段：离线自检与断言
// requireTrue：自检断言；失败抛 CardError(3,"E_VERIFY")，不依赖 assert 宏（/DNDEBUG 下仍生效）。
void requireTrue(bool cond, const char* name) {
    if (!cond) throw CardError(3, "E_VERIFY", std::string("selftest assertion failed: ") + name);
}
// runSelftest：纯内存核对校验函数、HRESULT 归类与路径拼接，输出摘要与 self-check ok；
// 不创建 COM 对象、不访问任务计划服务、不注册或删除任务；输入为已通过 loadConfig 校验的 Config。
int runSelftest(const Config& cfg) {
    emitLog(1, "INFO", "selftest.begin", 0, "offline selftest begin");
    // 1. RFC 3339：接受 Z、小数秒、时区偏移与闰日；拒绝空格分隔、缺失偏移、非闰年 2 月 29 日与越界小时
    requireTrue(isValidRfc3339("2026-12-23T08:00:00Z"), "rfc3339 accept Z");
    requireTrue(isValidRfc3339("2026-12-23T08:00:00.250+08:00"), "rfc3339 accept fractional offset");
    requireTrue(isValidRfc3339("2024-02-29T23:59:59Z"), "rfc3339 accept leap day");
    requireTrue(!isValidRfc3339("2026-12-23 08:00:00Z"), "rfc3339 reject space separator");
    requireTrue(!isValidRfc3339("2026-12-23T08:00:00"), "rfc3339 reject missing offset");
    requireTrue(!isValidRfc3339("2026-02-29T00:00:00Z"), "rfc3339 reject non-leap feb 29");
    requireTrue(!isValidRfc3339("2026-12-23T25:00:00Z"), "rfc3339 reject hour 25");
    // 2. ISO 8601 duration：Repetition 的 Interval/Duration 使用 PnYnMnDTnHnMnS 形式
    requireTrue(isValidIsoDuration("PT5M"), "duration accept PT5M");
    requireTrue(isValidIsoDuration("P1DT2H"), "duration accept P1DT2H");
    requireTrue(!isValidIsoDuration("5min"), "duration reject 5min");
    requireTrue(!isValidIsoDuration("PT"), "duration reject empty time part");
    // 3. 任务名与宿主路径：任务名不允许反斜杠、空格与超长；宿主路径必须 .exe 且不含 ..
    requireTrue(isValidTaskName("CSKF-Lab-Task"), "task name accept lab");
    requireTrue(!isValidTaskName("bad\\name"), "task name reject backslash");
    requireTrue(!isValidTaskName("bad name"), "task name reject space");
    requireTrue(!isValidTaskName(std::string(65, 'a')), "task name reject over 64");
    requireTrue(isValidHostPath("C:\\lab\\host\\demo-host.exe"), "host path accept exe");
    requireTrue(!isValidHostPath("C:\\lab\\host\\demo-host.dll"), "host path reject non-exe");
    requireTrue(!isValidHostPath("..\\host\\demo-host.exe"), "host path reject parent traversal");
    // 4. HRESULT 归类：权限拒绝→4/E_PERM，未找到→1/E_NOT_FOUND，参数无效→3/E_VERIFY，其余→2/E_INTERNAL
    const char* sc = nullptr;
    requireTrue(classifyHresult(E_ACCESSDENIED, &sc) == 4 && std::strcmp(sc, "E_PERM") == 0,
                "hresult access denied to E_PERM");
    requireTrue(classifyHresult(HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND), &sc) == 1 &&
                std::strcmp(sc, "E_NOT_FOUND") == 0, "hresult not found to E_NOT_FOUND");
    requireTrue(classifyHresult(E_INVALIDARG, &sc) == 3 && std::strcmp(sc, "E_VERIFY") == 0,
                "hresult invalid arg to E_VERIFY");
    requireTrue(classifyHresult(E_FAIL, &sc) == 2 && std::strcmp(sc, "E_INTERNAL") == 0,
                "hresult generic to E_INTERNAL");
    // 5. 根文件夹完整路径拼接：固定以单个反斜杠开头，避免任务落到子文件夹
    requireTrue(fullTaskPath("CSKF-Lab-Task") == L"\\CSKF-Lab-Task", "full task path in root folder");
    // 打印配置摘要，便于与 4698 事件中的任务名、动作路径与触发器对照
    std::printf("task scheduler COM check: mode=%s task=%s host=%s trigger=%s principal=%s run_level=%s "
                "start_boundary=%s repeat=%s/%s delay=%lu no_run=%d\n",
                cfg.mode.c_str(), cfg.taskName.c_str(), cfg.hostExe.c_str(), cfg.trigger.c_str(),
                cfg.principal.c_str(), cfg.runLevel.c_str(), cfg.startBoundary.c_str(),
                cfg.repeatInterval.c_str(), cfg.repeatDuration.c_str(),
                static_cast<unsigned long>(cfg.delaySeconds), cfg.noRun ? 1 : 0);
    std::printf("self-check ok\n");
    emitLog(1, "INFO", "selftest.ok", 0, "offline selftest passed (no COM activation)");
    return 0;
}
```

条件：见卡头前提；`selftest` 只依赖配置校验结果与纯函数，不需要管理员、宿主文件存在或 Task Scheduler 服务可用；全部断言使用内存常量，不读取任务计划服务与注册表。
检测/噪声：`--selftest` 不调用 `CoInitializeEx`/`CoCreateInstance`、不加载 `taskschd.dll`（除 CRT 外无额外模块）、不注册任务；只向 `stdout` 打印摘要与 `self-check ok`，向 `stderr` 写 `selftest.begin`/`selftest.ok` 自产日志。

### 15. 模式编排与程序入口

本段定义 `runRegister`、`runDelete`、`run` 与 `main`：`runRegister` 先解析并核对宿主绝对路径，再按 `ComGuard` → `openTaskService` → `newTaskDefinition` → `applyRegistrationInfo` → `applyPrincipal` → `applyTriggers` → `applyActions` → `applySettings` → `registerTaskDefinition` → 可选 `runRegisteredTask` 顺序执行；`runDelete` 走 `openTaskService` → `deleteTask`；`run` 负责 `--help` 短路与按 `--mode` 分派；`main` 分层捕获 `CardError`、`std::exception` 与未知异常，统一写 `fatal` 并返回 D02 退出码。

```cpp
// 计划任务COM接口注册.cpp 第 15/15 段：模式编排与程序入口
// runRegister：解析宿主绝对路径 → 打开任务计划服务 → 按调用链组装任务定义 → 注册/覆盖 → 可选立即运行；
// 返回 0；任何失败以 CardError 抛给 main，按 HRESULT 归类为 1–4 退出码。
int runRegister(const Config& cfg) {
    // 只有 register 模式要求 <HOST_EXE> 存在；selftest 只做格式校验，便于离线检查
    std::wstring hostExeAbsolute = resolveHostExe(cfg);
    // ComGuard 声明在 TaskServiceContext 之前：析构时先释放 ComPtr，再调用 CoUninitialize
    ComGuard guard;
    TaskServiceContext ctx;
    openTaskService(ctx, guard);
    // 按清单行顺序调用：NewTask → RegistrationInfo → Principal → Triggers → Actions → Settings
    ComPtr<ITaskDefinition> task = newTaskDefinition(ctx.service.Get());
    applyRegistrationInfo(task.Get());
    applyPrincipal(task.Get(), cfg);
    applyTriggers(task.Get(), cfg);
    applyActions(task.Get(), cfg, hostExeAbsolute);
    applySettings(task.Get());
    emitLog(1, "INFO", "task.build", 0,
            "task definition built: trigger=" + cfg.trigger + " principal=" + cfg.principal +
            " run_level=" + cfg.runLevel + " hidden=true enabled=true start_when_available=true");
    // RegisterTaskDefinition 使用 TASK_CREATE_OR_UPDATE，同名任务会被覆盖；失败 HRESULT 由 throwHresult 归类
    std::wstring fullPath;
    ComPtr<IRegisteredTask> registered = registerTaskDefinition(ctx.root.Get(), task.Get(), cfg, fullPath);
    if (cfg.noRun) {
        // 调试时用 --no-run 只注册不启动，便于单独观察 4698 与 TaskScheduler 106
        emitLog(1, "INFO", "task.run.skipped", 0, "--no-run set; skipped IRegisteredTask::Run");
    } else {
        // Run 只请求立即启动一次；后续按登录或时间触发器继续触发
        runRegisteredTask(registered.Get());
    }
    emitLog(1, "INFO", "register.ok", 0, "register mode completed path=" + wideToUtf8(fullPath));
    return 0;
}
// runDelete：打开任务计划服务 → GetFolder → DeleteTask(<TASK_NAME>, 0)；用于清理与复验。
int runDelete(const Config& cfg) {
    ComGuard guard;
    TaskServiceContext ctx;
    openTaskService(ctx, guard);
    deleteTask(ctx.root.Get(), cfg);
    emitLog(1, "INFO", "delete.ok", 0, "delete mode completed task=" + cfg.taskName);
    return 0;
}
// run：解析参数、按 --help 短路、加载四层配置，再按 --mode 分派；业务错误以 CardError 抛出由 main 输出。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    // --help 只打印用法并退出 0，不读取配置、不进入任何模式
    if (o.help) { usage(); return 0; }
    // loadConfig 同时完成字段校验与 config.loaded 日志，返回后 g_logLevel 已生效
    Config cfg = loadConfig(o);
    if (cfg.mode == "selftest") return runSelftest(cfg);
    if (cfg.mode == "register") return runRegister(cfg);
    return runDelete(cfg);
}
}  // namespace
// main：入口；按 D02 分层捕获 CardError、std::exception 与未知异常，写 fatal 日志并返回 0–4 退出码。
int main(int argc, char** argv) {
    try {
        // 业务逻辑集中在 run：返回 0 表示成功，其他退出码均为受控失败
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误按 CardError 自带退出码与短码输出 fatal，detail 含阶段名与 HRESULT/原因
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，异常消息写入 err 便于定位
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`register` 模式要求 `<HOST_EXE>` 存在且为普通文件，`SYSTEM`/`highest` 需管理员且登录类型一致；`delete` 只要求任务名格式合法；`ComGuard` 与 `TaskServiceContext` 的声明顺序保证 COM 引用先于 `CoUninitialize` 释放。
检测/噪声：`register` 成功产生 `task.build`、`task.register`、`task.run`（或 `task.run.skipped`）与 `register.ok`，对应主机侧 4698/4702、TaskScheduler 106/200/201 与 Sysmon 1/13；`delete` 成功产生 `task.delete`、`delete.ok`，对应 4699；`main` 的 `fatal` 按 `CardError` 的 code/shortCode 输出 rc=0–4，不打印配置原文、口令或真实用户名。

## 预期行为与失败分支

`selftest`（默认模式，不初始化 COM）：按四层配置合并并校验 5 个字段与命令行枚举，随后运行第 14 段全部断言，在 `stdout` 输出配置摘要和最后一行 `self-check ok`，退出 0；任何字段格式/枚举错误在配置阶段退出 1（`E_ARG`），JSON 语法/编码错误退出 3（`E_JSON`/`E_VERIFY`），显式配置不存在退出 1，配置读取被拒退出 4。写卡时按代码静态推导的 `stdout`（未在本机运行）：

```text
task scheduler COM check: mode=selftest task=CSKF-Lab-Task host=./host/demo-host.exe trigger=logon principal=interactive run_level=limited start_boundary=2030-01-01T00:00:00Z repeat=PT5M/PT1H delay=0 no_run=0
self-check ok
```

`register`（默认 `--trigger logon --principal interactive --run-level limited --repeat-interval PT5M --repeat-duration PT1H`）：解析并核对宿主绝对路径 → `CoInitializeEx` → `CLSIDFromString` → `CoCreateInstance(ITaskService)` → `Connect` → `GetFolder("\")` → `NewTask(0)` → `get_RegistrationInfo`（`Author=CSKF-Lab`）→ `get_Principal`（`TASK_LOGON_INTERACTIVE_TOKEN`、`TASK_RUNLEVEL_LUA`，无 `UserId`）→ `get_Triggers.Create(TASK_TRIGGER_LOGON)` 并 `put_Delay` + `Repetition(Interval=PT5M, Duration=PT1H, StopAtDurationEnd=FALSE)` → `get_Actions.Create(TASK_ACTION_EXEC)` 写入 `Path=<HOST_EXE 绝对路径>`、`Arguments=<ARGUMENTS>` → `get_Settings` 设置 `Enabled=TRUE`、`StartWhenAvailable=TRUE`、`Hidden=TRUE` → `RegisterTaskDefinition("\<TASK_NAME>", task, TASK_CREATE_OR_UPDATE, empty, empty, TASK_LOGON_INTERACTIVE_TOKEN, empty, &registered)` → 未加 `--no-run` 时 `IRegisteredTask::Run(empty, &running)`。服务端最终写入 `C:\Windows\System32\Tasks\<TASK_NAME>` XML 与 `TaskCache` 注册表；`Run` 成功后由 Task Scheduler 服务按当前用户交互令牌拉起 `<HOST_EXE>`（父进程通常为 `svchost.exe`（Schedule 服务）或 `taskhostw.exe`，旧版系统可见 `taskeng.exe`）。`logon` 触发器在用户交互登录（并经过 `Delay` 后）再触发，重复间隔与持续时间由 `Repetition` 控制。`--trigger time` 时改走 `TASK_TRIGGER_TIME` + `ITimeTrigger::put_StartBoundary(<START_BOUNDARY>)`，其余相同；`--no-run` 只保留注册步骤，便于单独采集 4698/106。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--mode selftest`（默认） | 配置合并与格式校验后执行离线断言，`stdout` 输出摘要与 `self-check ok`；不调用 COM、不注册任务 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--mode register`（默认交互令牌、limited、logon 触发器） | 走完整调用链注册任务，未加 `--no-run` 时立即 `Run`；同名任务经 `TASK_CREATE_OR_UPDATE` 覆盖 | 0 | `E_OK`（`task.build`/`task.register`/`task.run`/`register.ok`） |
| `--mode register --principal system` 或 `--run-level highest` 以非管理员执行 | `RegisterTaskDefinition`（或更早的 `Connect`）返回 `0x80070005`，不留下任务；管理员令牌下才可能成功 | 4 | `E_PERM`（`fatal`，`err` 含 `0x80070005`） |
| 主体 `LogonType` 与 `RegisterTaskDefinition` 的 `logonType`/`userId` 不一致（其他客户端或改码） | Task Scheduler 拒绝注册，返回未列入映射的 HRESULT；本卡源码保持两者同源，不触发该分支 | 2 或 3（按实际 HRESULT 归类） | `E_INTERNAL` / `E_VERIFY`（`fatal`，`err` 保留原始十六进制） |
| `<START_BOUNDARY>` 非 RFC 3339（如空格分隔、缺时区、非闰年 2 月 29 日） | 配置阶段预校验拒绝，不进入 `register`，不初始化 COM；绕过本程序提交非法值时由 `RegisterTaskDefinition` 返回失败 HRESULT（常见 `0x80070057` 或 `SCHED_E_*`，以实际值为准） | 1（预校验）或按 HRESULT | `E_ARG`（预校验）；服务端拒绝时 `E_VERIFY`/`E_INTERNAL` 并在 `err` 保留原始 HRESULT |
| 同名任务已存在 | `TASK_CREATE_OR_UPDATE` 覆盖旧定义，安全日志为 4702（更新）而非 4698；旧动作/触发器被替换 | 0 | `E_OK`（`task.register`） |
| `<HOST_EXE>` 不存在或为目录 | `register` 在打开 COM 前失败，不注册任务 | 1 | `E_NOT_FOUND`（不存在）/`E_ARG`（目录） |
| `delete` 目标任务不存在 | `DeleteTask` 返回 `HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND)`（`0x80070002`） | 1 | `E_NOT_FOUND`（`fatal`） |
| `delete` 非本人创建任务或权限不足 | `DeleteTask` 返回 `0x80070005` | 4 | `E_PERM`（`fatal`） |
| `CoInitializeEx` 失败（如线程已被其他套间初始化返回 `RPC_E_CHANGED_MODE`）或 `CLSIDFromString` 失败 | 不继续调用任务计划接口，输出 `fatal` | 3 | `E_VERIFY` |
| Task Scheduler COM 类未注册或服务不可用（`REGDB_E_CLASSNOTREG` 等） | `CoCreateInstance`/`Connect` 失败，按未归类 HRESULT 处理并保留十六进制值 | 2 | `E_INTERNAL` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、空文件或超 1 MiB | 文件层拒绝，不进入任何模式 | 3 | `E_JSON` |
| 已知 JSON 字段非字符串 | 类型校验拒绝 | 3 | `E_VERIFY` |
| 参数缺失/未知、枚举非法、`--delay-seconds` 越界、显式配置不存在 | 参数/配置阶段拒绝 | 1 | `E_ARG` |

## 对应检测观测

以下观测点来自库内 [检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.4 节、[Windows计划任务与系统服务-T1053.005-T1543.003.md](../../../../检测响应/持久化与启动链/Windows计划任务与系统服务-T1053.005-T1543.003.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；本卡只做文档核对，**未在实机注册任务或采集事件**，事件号、字段名与默认是否开启以目标 Windows 版本与审计基线为准，规则名与阈值**写卡时回填**。

- **Security 4698 / 4699 / 4702**：`4698`（已创建计划任务）在 `RegisterTaskDefinition` 新建任务时由任务调度服务记录，`TaskContent` 含完整任务 XML：`<RegistrationInfo><Author>CSKF-Lab</Author>`、`<Principals><Principal><UserId>`、`<LogonType>InteractiveToken</LogonType>`（或 `ServiceAccount`）、`<RunLevel>LeastPrivilege</RunLevel>`/`HighestAvailable`、`<Triggers>` 中的 `LogonTrigger`（`<Delay>`、`<Repetition>`）或 `TimeTrigger`（`<StartBoundary>`、`<Repetition>`）、`<Actions Context="Author"><Exec><Command>`（宿主路径）、`<Arguments>`、`<Settings><Enabled>true</Enabled><StartWhenAvailable>true</StartWhenAvailable><Hidden>true</Hidden></Settings>`；`4699`（已删除计划任务）对应 `DeleteTask`；同名任务被 `TASK_CREATE_OR_UPDATE` 覆盖时记录 `4702`（已更新计划任务）而非 `4698`，因此只查 4698 会漏掉覆盖分支，需同时监控 4702。这些事件通常依赖 `Audit Other Object Access Events`（对象访问审核子类别）等审计策略，默认可能未开启，需按隔离靶场基线确认；`TaskContent` 中的 `Hidden=true` 是界面隐藏标记，不能作为无任务证据。
- **TaskScheduler Operational 106 / 200 / 201**：`Microsoft-Windows-TaskScheduler/Operational` 通道中，`106`（已注册任务）在 `RegisterTaskDefinition` 成功后出现，`TaskName` 为 `\<TASK_NAME>`；`200`（任务已开始）与 `201`（任务已完成，含 `Result` 返回码）在 `Run` 或触发器触发后出现；另有 `100`（任务已开始，启动中）、`101`/`103`（启动失败/动作缺失等）与 `141`（任务已删除）可用于补充判读。该通道在部分系统或精简镜像中默认未启用或只保留转发，需先核对 `wevtutil gl Microsoft-Windows-TaskScheduler/Operational`；日志缺失不能证明没有任务动作。
- **任务文件与隐藏属性**：任务落地为 `C:\Windows\System32\Tasks\<TASK_NAME>` XML 文件（Sysmon 11 若配置覆盖任务目录可记录 FileCreate），内容与 4698 `TaskContent` 同源；离线核查可执行 `schtasks /query /tn <TASK_NAME> /xml` 或 `Get-ScheduledTask -TaskName <TASK_NAME> | Export-ScheduledTask`，重点核对 `<Command>` 路径是否在自建目录、`<Arguments>`、`<LogonType>`、`<RunLevel>`、`<Hidden>`、触发器与 `Repetition`。界面隐藏只影响任务计划程序默认视图，不影响文件与查询命令。
- **Sysmon 1 进程创建（宿主启动链）**：任务被 `Run` 或触发器触发后，`<HOST_EXE>` 的 `ParentImage` 通常为 `C:\Windows\System32\svchost.exe`（Schedule 服务）或 `taskhostw.exe`，旧版系统可能为 `taskeng.exe`，不是 `explorer.exe` 或发起注册的客户端进程；事件含 `Image`、`CommandLine`（宿主路径 + `<ARGUMENTS>`）、`User`（交互用户或 `NT AUTHORITY\SYSTEM`）、`IntegrityLevel`、`Hashes` 与 `ParentCommandLine`（如 `svchost.exe -k netsvcs -p -s Schedule`）。客户端进程本身加载 `taskschd.dll` 也可在 Sysmon 7 或模块枚举中看到；宿主启动后加载的自备测试 DLL 由 Sysmon 7（`ImageLoaded`）记录，与任务 XML 的 `<Command>` 关联。启用命令行审核策略时，安全日志 4688 同样可记录宿主创建。
- **Sysmon 13 注册表（`TaskCache`）**：`RegisterTaskDefinition`/`DeleteTask` 会在 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Schedule\TaskCache` 下写入/删除键值，常见路径为 `...\TaskCache\Tree\<TASK_NAME>`（`Id`、`Index`、`Path` 等）与 `...\TaskCache\Tasks\{GUID}`（`Path`、`Hash`、`Triggers`、`Actions` 等），删除时对应值/键被移除。Sysmon 13（`RegistryValueSet`）只在配置包含该路径时记录，`TargetObject` 含 `Schedule\TaskCache\`，`Details` 对二进制值可能只显示部分或不可读；该区域受 ACL 限制，普通用户读取可能被拒（权限不足时转为离线 hive/管理员查询或依赖 Sysmon 内核采集）。TaskCache 写入属预期行为，应与 Security 4698/4702 及 TaskScheduler 106 相互印证。
- **ATT&CK 与库内检测映射**：本卡机制对应 **`T1053.005` Scheduled Task/Job: Scheduled Task**（Persistence / Privilege Escalation / Execution，<https://attack.mitre.org/techniques/T1053/005/>）；库内 [Windows计划任务与系统服务-T1053.005-T1543.003.md](../../../../检测响应/持久化与启动链/Windows计划任务与系统服务-T1053.005-T1543.003.md) 已收录多个 Atomic Red Team `T1053.005` 原子（`schtasks`、`Register-ScheduledTask`、XML 隐藏任务等），[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.4 节给出计划任务观测面与 Sigma 规则方向；本卡专属规则名与阈值**写卡时回填**，当前库内无绑定本卡的 Sigma/Suricata 规则条目。
- **误报与判读要点**：正常软件更新器、浏览器更新、企业运维与备份工具也会注册带 `Repetition` 的隐藏任务，`Hidden=true`、`StartWhenAvailable=true` 与 `InteractiveToken` 单独都不足以定性；应关联任务名（`CSKF-Lab-*` 自建前缀）、`Author`、`Command` 是否指向自建测试目录、`Arguments` 占位值、创建进程（`计划任务COM接口注册.exe` 或 `powershell`/`schtasks` 等客户端）以及后续 Sysmon 1 宿主启动链。覆盖场景需同时看 4702 与 4699，删除后已启动的宿主进程仍可能存活，不能以任务列表为空判断无行为。

## 清理与回滚

- **删除自建任务**：优先执行 `计划任务COM接口注册.exe --mode delete --task-name <TASK_NAME>`（内部 `GetFolder("\") → DeleteTask("\<TASK_NAME>", 0)`），或等价命令 `schtasks /delete /tn "\<TASK_NAME>" /f`；随后用 `schtasks /query /tn "\<TASK_NAME>"`、`Get-ScheduledTask -TaskName <TASK_NAME> -ErrorAction SilentlyContinue` 复验无残留，并确认 `Test-Path "$env:SystemRoot\System32\Tasks\<TASK_NAME>"` 为 `False`；若任务已由 `Run` 或触发器启动，核对 `Get-Process` 中自备宿主路径并只结束自己启动的进程，或直接回滚隔离虚拟机快照。
- **未覆盖既有任务的保护**：`TASK_CREATE_OR_UPDATE` 会覆盖同名任务。注册前用 `schtasks /query /tn "\<TASK_NAME>" /xml` 确认任务不存在（若意外存在，先停止并按隔离测试机快照回滚，不要用本卡注册覆盖真实任务）；若测试前曾导出任务 XML，可用 `schtasks /create /tn "\<TASK_NAME>" /xml <backup.xml>` 恢复。任务被删除或覆盖的痕迹在 Security 4699/4702 与 Sysmon 13 中仍可追溯。
- **COM 与系统状态**：本程序不修改 HKLM/HKCU 类注册、不注册新 COM 组件（只调用系统 `taskschd.dll` 实现），因此不需要 `reg delete` 或卸载 COM；`ComPtr` 在作用域退出时释放 `ITaskFolder`/`ITaskService`，`ComGuard` 配对调用 `CoUninitialize`。若异常终止导致任务计划服务连接残留，关闭客户端进程即可由 RPC 释放，必要时在隔离机 `Restart-Service Schedule`（仅测试机，避免影响其他业务）。
- **临时产物与证据**：删除编译生成的 `计划任务COM接口注册.exe`、`.obj`、重定向的 `stderr` 日志（如 `verify.jsonl`）与临时 `cskf.json`；核对仓库只保留本卡 Markdown，不提交二进制、日志、任务 XML 导出或配置残留。若为观测临时启用了 `Microsoft-Windows-TaskScheduler/Operational` 通道或 Sysmon 配置、采集了 `.evtx`/`.etl`，用备份恢复采集配置并删除导出副本；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TASK_NAME`、`CSKF_HOST_EXE`、`CSKF_START_BOUNDARY`、`CSKF_ARGUMENTS`、`CSKF_LOG_LEVEL`（Bash `unset CSKF_*`；PowerShell `Remove-Item Env:CSKF_*`），复验 `Get-ChildItem Env:CSKF_*` 为空。
- **复验顺序**：任务删除后再次运行 `schtasks /query /tn "\<TASK_NAME>"` 应报任务不存在；检查 `System32\Tasks` 无同名文件、`TaskCache\Tree` 无同名键（需管理员/离线查看）；确认无自备宿主残留进程；再执行 `计划任务COM接口注册.exe --selftest` 确认程序自身仍退出 0；最后核对 Security/操作日志中 4698 后紧跟 4699（或 4702 后 4699）的时间线。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-237 需求行）。
- [Windows计划任务与系统服务-T1053.005-T1543.003.md](../../../../检测响应/持久化与启动链/Windows计划任务与系统服务-T1053.005-T1543.003.md)（`schtasks`、`Register-ScheduledTask`、XML 隐藏任务等原子注释）、[AtomicRedTeam T1053.005.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1053.005/T1053.005.yaml)（固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，MIT）、[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.4 节、[Windows启动链全景/README.md](../../../../检测响应/持久化与启动链/Windows启动链全景/README.md)、[持久化与启动链 README](../../../../检测响应/持久化与启动链/README.md)。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)（Sysmon 事件号与配置范围）、[计划任务与启动项白利用（R-C2X-48）](../../../../Windows/Windows端点攻防/代码卡/白加黑/计划任务与启动项.md)（`Register-ScheduledTask`/`schtasks` 触发类型、`LogonType`/`RunLevel` 与事件对照）、[计划任务类COM覆盖劫持.md](../com/计划任务类COM覆盖.md)（R-C2X-231，`Schedule.Service` CLSID 与 HKCU 覆盖对照）、[持久化安装与卸载.md](../implant/持久化安装与卸载.md)、[代码卡 README](../README.md)、[控制通道与远程任务 README](../../README.md)。

### 官方文档与标准（取得日期 2026-12-23，按官方页面核对）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Task Scheduler 2.0 COM interfaces（ITaskService、ITaskDefinition、ITaskFolder、IPrincipal、ITriggerCollection、ILogonTrigger、ITimeTrigger、IRepetitionPattern、IActionCollection、IExecAction、ITaskSettings、IRegisteredTask） | <https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page> | `Connect`、`GetFolder`、`NewTask`、`RegisterTaskDefinition`（`TASK_CREATE_OR_UPDATE`、`TASK_LOGON_INTERACTIVE_TOKEN`/`SERVICE_ACCOUNT`、`TASK_RUNLEVEL_LUA`/`HIGHEST`）、`DeleteTask`、`Run` 与触发器/动作/设置属性 |
| ITaskService::Connect / GetFolder；ITaskFolder::RegisterTaskDefinition / DeleteTask | <https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itasservice-connect> ；<https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itasservice-getfolder> ；<https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itaskfolder-registertaskdefinition> ；<https://learn.microsoft.com/en-us/windows/win32/api/taskschd/nf-taskschd-itaskfolder-deletetask> | 四个空 VARIANT 本机连接、根文件夹 `\`、注册参数 `userId`/`password`/`logonType`/`sddl` 与 `DeleteTask` flags=0 |
| Task Scheduler schema / security context | <https://learn.microsoft.com/en-us/windows/win32/taskschd/task-security-hardening> | `LogonType`、`RunLevel`、任务 SID 与权限约束（库内 [检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.4 节亦引用同一文档） |
| MITRE ATT&CK T1053.005 | <https://attack.mitre.org/techniques/T1053/005/> | Scheduled Task/Job: Scheduled Task；Persistence、Privilege Escalation、Execution |
| RFC 3339 | <https://www.rfc-editor.org/rfc/rfc3339> | 日期时间格式、`T`/`Z`、小数秒与时区偏移（`<START_BOUNDARY>` 校验依据） |
| Windows SDK / MSVC 工具集下载与版本说明 | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） |

### 许可

本卡文字与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。源码未复制上游项目代码；文中引用的 Microsoft 产品名称、API 名称、GUID、CLSID、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；引用的第三方文档保留原许可（Microsoft Learn 文档 CC BY 4.0、MITRE ATT&CK CC BY-SA 4.0、RFC 文本按 IETF 许可）。示例中的 `CSKF-Lab-Task`、`C:\lab\host\demo-host.exe`、`--lab-demo`、`2030-01-01T00:00:00Z`、`PT5M`、`PT1H` 与日志时间戳均为隔离靶场占位或虚构值，不含真实主机名、用户名、凭据、令牌与公网地址。

取得日期：2026-12-23。
