# .NET 无文件执行：Add-Type 内存编译（R-C2X-168）
语言/运行时：PowerShell 脚本（Windows PowerShell 5.1，.NET Framework 4.x，内置 Roslyn `Microsoft.CodeAnalysis.CSharp`；或 PowerShell 7.4+ `pwsh`）；被编译对象为 C#（`Add-Type -Language CSharp`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows PowerShell 5.1（Win10/11 内置）或 PowerShell 7.4+（D02 基线；最新核对版本见公共约定第 8 节），自带 Roslyn 与 `System.Management.Automation`，无第三方包、不调用外部 `csc.exe` ｜ 前提与权限：仅已授权隔离靶场与自有测试虚拟机，当前用户权限运行、无需管理员；执行策略允许 `.ps1` 加载，或靶场子进程用 `-ExecutionPolicy Bypass` / `-Scope Process` 放行；`Add-Type` 执行要求 FullLanguage（CLM/WDAC 强制拒绝） ｜ 动作：`Get-Content <CS_FILE> -Raw` 读取 C# 源 → `Add-Type -TypeDefinition ... -Language CSharp -ReferencedAssemblies System.dll -PassThru` 取生成 `Type` → 按 `<TYPE_NAME>` 定位类型、按 `<METHOD_NAME>` 与 `<ARGS>` 反射调用静态入口；配套 `--selftest` 只读预检不编译、不加载程序集 ｜ 占位符：`<CS_FILE>`、`<TYPE_NAME>`、`<METHOD_NAME>`、`<ARGS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-168，面向防守方分析与隔离靶场教学，说明 PowerShell `Add-Type` 现场编译 C# 并反射调用静态入口这条“源码 → 进程内编译 → 托管程序集加载 → 反射入口”链路的组成、版本差异、引用集语义、权限与策略前提，以及 PowerShell 4104/400、Sysmon 1/7/11、AMSI 与 .NET ETW 的观测边界。本卡提供一个完整单文件执行器 `AddTypeLab.ps1`，把清单行的调用链拆成可逐段阅读的职责函数：四层配置合并 → JSON Lines 日志 → 源文件读取与静态预检 → 引用集规划 → `Add-Type` 编译与错误归类 → 按 `<TYPE_NAME>`/`<METHOD_NAME>`/`<ARGS>` 反射调用 → 统一退出码。

**安全边界**：

- 只在已授权隔离靶场、自建测试虚拟机或本机一次性测试目录中使用。执行器默认在内存中编译 C#，不联网、不开监听、不跨进程、不注入、不写注册表/服务/计划任务，不需要管理员权限。
- 卡片配套测试源 `demo.cs` 只做字符串拼接与长度回显（无 P/Invoke、无 `DllImport`、无文件/网络写入、无凭据或密钥）。执行器不验证 C# 源的真实语义安全性，**不是沙箱**：只要替换成有副作用的 C# 源，编译加载和反射调用就会真实执行它。`<CS_FILE>` 必须只放自备无害测试代码。
- 执行器中的 `--selftest` 是只读预检：读取配置与 C# 源文本、查看语言模式与执行策略、检查 Roslyn 程序集文件是否存在和静态标记，**不调用 `Add-Type`、不加载新程序集、不调用目标方法、不写临时 DLL**。
- 占位符注入、JSON Lines 日志字段与退出码 0–4 按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头与分段格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；注释与文风按 [写作规范](../../../../../项目文档/写作规范.md)。机制解释与库内 [托管代码执行：机制与源码拆解](../../../../检测响应/内存与执行环境/托管代码执行/机制与源码拆解.md) 第 4 节、[Add-Type 源码注释](../../../../检测响应/内存与执行环境/托管代码执行/拆解注释/Add-Type-Roslyn-内存编译与加载注释.md)、[无文件执行与脚本引擎：机制与源码拆解](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/机制与源码拆解.md) 对齐。
- **证据状态：文档核对**。本卡编写环境未运行 PowerShell、未执行 `Add-Type`、未编译任何 C#，也未采集实机 4104/400、Sysmon、AMSI、ETW 或 WDAC 事件；下述事件与规则效果均按库内归档源码与文档核对及预期推理写明，不标作 `靶场实测`。

### 调用链关键约定与易错点

1. **标准调用链与 `-PassThru` 输出形态**。清单行原命令为：
   ```powershell
   Add-Type -TypeDefinition (Get-Content <CS_FILE> -Raw) -Language CSharp -ReferencedAssemblies System.dll -PassThru
   ```
   条件：会话处于 FullLanguage 语言模式（非 CLM/WDAC 强制拦截），`<CS_FILE>` 为只引用给定程序集的自备 C# 源码路径。
   检测/噪声：触发 PowerShell 4104 脚本块日志与 .NET 程序集加载 ETW；不带 `-OutputAssembly` 时编译产物仅在内存，无临时 DLL 落盘。
   随后从返回的 `Type` 中选出 `<TYPE_NAME>`，取 `<METHOD_NAME>` 并以 `<ARGS>` 调用，例如 `$types = @(Add-Type ... -PassThru); $t = $types | Where-Object FullName -eq '<TYPE_NAME>'; $m = $t.GetMethod('<METHOD_NAME>', [Reflection.BindingFlags]'Public,Static'); $m.Invoke($null, [object[]]@('<ARG1>'))`。四个易错点：① `-TypeDefinition` 要的是完整 C# 类型源码字符串；`Get-Content <CS_FILE>` 不加 `-Raw` 时返回**行数组**，传给 `-TypeDefinition`（`string` 类型）会被 PowerShell 用空格拼接成一行，破坏 `//` 单行注释语义甚至语法，`-Raw` 保留原文换行；② `-PassThru` 决定 `Add-Type` 是否 `WriteObject(type)` 输出类型对象，不加 `-PassThru` 时命令仍编译并加载程序集但不返回类型（`AddType.cs` L409、L1197–L1200），后续反射会拿到 `$null`；③ 归档 `WriteTypes`（`AddType.cs` L909–L918）只输出无 `[CompilerGenerated]` 特性的类型，匿名闭包等编译器生成类型不在返回数组里，但多类/多命名空间源会返回**多个** `Type`，应按 `FullName` 优先匹配 `<TYPE_NAME>`，仅按短名 `Name` 匹配可能歧义；④ `TypeDefinition` 带 `[ValidateTrustedData]` 特性（`AddType.cs` L74–L75），该特性实现未归档，本卡不推断其具体检查内容。

2. **编译器栈：PS 5.1 内置 Roslyn、旧 .NET Framework CodeDOM 与进程内编译**。Windows 10/11 自带的 Windows PowerShell 5.1 使用随 PowerShell 分发的 Roslyn（`Microsoft.CodeAnalysis` 与 `Microsoft.CodeAnalysis.CSharp`）编译 C#；PowerShell 7.x 同样使用 Roslyn。库内归档的 `AddType.cs`（PowerShell/PowerShell 固定提交 `6460b241...`，类注释 L61–L62）明确写明“based on CodeAnalysis (Roslyn)”，`CSharpCompilation.Create(...)` 在**当前 PowerShell 进程内**构建编译对象（L1084–L1089），**不会派生 `csc.exe` 子进程**。更早的 .NET Framework CodeDOM 路径使用 `System.CodeDom.Compiler.CSharpCodeProvider.CompileAssemblyFromSource`（`CompilerParameters` 的 `GenerateInMemory = $false` 分支由外部 `csc.exe` 编译到磁盘），临时程序集落 `%TEMP%` 下随机名 `.dll` 并由 `TempFileCollection` 管理。教学判读时：若看到 `csc.exe` 作为 `powershell.exe` 的子进程出现并带 `/target:library`、`/out:...dll`，指向 CodeDOM 外部编译路径；若只有 `powershell.exe`/`pwsh.exe` 自身无新编译子进程，则与 Roslyn 进程内编译一致。PS 5.1 的 Roslyn 加载内部入口未单独归档（PS 7 归档源码用 `AssemblyLoadContext.Default.LoadFromStream`），本卡只断言 PS 5.1 使用 Roslyn 进程内编译，不杜撰其未归档函数名。

3. **内存发射、`-OutputAssembly` 文件分支与 `TempFileCollection` 清理（决定 Sysmon 11/7 是否出现）**。清单行预期“临时产物落 `Temp` 下随机 DLL 并在进程退出时由 `TempFileCollection` 删除”，这一磁盘临时 DLL 行为对应 **CodeDOM `GenerateInMemory=$false` 路径**（及宿主显式临时文件封装）；它用 `TempFileCollection` 记录临时文件名，正常释放或进程退出清理阶段删除，若进程被 `Stop-Process -Force`（`TerminateProcess`）强杀或断电，析构/退出清理不执行，**会在 `%TEMP%`（形如 `C:\Users\<用户>\AppData\Local\Temp\`）残留随机名 DLL**，成为事后取证线索。但对 PowerShell 5.1/7 的 Roslyn `Add-Type` 还有两条现代分支必须分开记：
   - **默认内存分支（不加 `-OutputAssembly`）**：归档 `AddType.cs` L660 `InMemory` 为真时走 L1181–L1202：`MemoryStream` → `compilation.Emit(peStream: ms, ...)` → `AssemblyLoadContext.Default.LoadFromStream(ms)`（PS 7），**程序集本身不落盘**，预期不产生指向该程序集的 Sysmon 11，也不产生指向磁盘 DLL 的 Sysmon 7。程序集身份名用 `PathType.GetRandomFileName()` 随机生成（L1085–L1086），所以 ETW 里看到的随机程序集名不代表磁盘存在同名文件。
   - **显式 `-OutputAssembly` 文件分支**：`FileStream(_outputAssembly, FileMode.CreateNew, ...)` 落盘（L1206），**仅当同时指定 `-PassThru`** 才执行 `Assembly.LoadFrom(_outputAssembly)`（L1213–L1215）；`-OutputAssembly` 不带 `-PassThru` 只生成 DLL 不加载。本卡脚本以 `--output-assembly <路径>` 支持此分支，用于在隔离靶场对照观察 Sysmon 11（创建）与后续文件加载线索。

4. **`-ReferencedAssemblies System.dll` 是“替换”而非“追加”，缺 `System.Management.Automation` 会编译失败**。这是清单行专门列出的失败分支，也是最容易被误读的一点：
   - 归档 `AddType.cs` L700–L716 的默认引用集 `s_defaultAssemblies`（仅在**未传** `-ReferencedAssemblies` 时使用，L903–L906）包含运行时引用程序集目录下全部 `*.dll` 并**额外加入 `System.Management.Automation.dll`**（`typeof(PSObject).Assembly.Location`，L712–L713）。
   - 一旦显式传入 `-ReferencedAssemblies`（例如只传 `System.dll`），L878–L901 从 `s_autoReferencedAssemblies` 起步——该集合在 `InitAutoIncludedRefAssemblies`（L739–L745）里**只有** `typeof(object)` 与 `typeof(SecureString)` 对应的两个引用，**不含 `System.Management.Automation.dll`**。随后按 `ResolveAssemblyName(assembly, $true)` 解析每个名称（先查 `ref` 目录，再查 framework 目录、已加载程序集、当前目录，L802–L840；找不到抛 `ErrorLoadingAssembly` 终止错误，L842–L849），并跳过 `System.Private.CoreLib.ni.dll`、`System.Runtime.dll` 等在忽略表中的实现程序集（L726–L734、L890–L896）。
   - 因此当 C# 源里用到 `System.Management.Automation` 命名空间或类型（`PSObject`、`Cmdlet`、`[Cmdlet(...)]`、`[Parameter]`、`WriteObject` 基类方法等）时，`-ReferencedAssemblies System.dll` 缺 `System.Management.Automation.dll`，Roslyn 产生 `CS0246`（找不到类型或命名空间）、`CS0234`（命名空间中无此类型）或 `CS0012`（基类/特性类型未引用）诊断，编译失败并汇总为 `Cannot add type` 系列错误。若 C# 源只用纯 BCL 基元类型，仍可能因 `System.dll` 门面在 .NET 8+ 只做类型转发、缺少 `System.Runtime.dll`/`System.Linq` 所在程序集引用而报 `CS0012`/`CS0246`（PowerShell 7 下常见）。
   - 正确做法二选一：C# 依赖框架/宿主默认引用时**省略** `-ReferencedAssemblies`（本卡脚本 `--refs-mode default`）；确需显式列表时把宿主程序集路径一并加上，如 `-ReferencedAssemblies System.dll,(Join-Path $PSHOME 'System.Management.Automation.dll')`。注意 PS 5.1（.NET Framework）的引用解析目录与 PS 7 的 ref 目录不同，`System.dll` 在 .NET Framework 下对应框架目录实现程序集，实测引用行为以目标 PS 版本为准（写卡时未实测）。

5. **编译错误与 `Cannot add type` 的报错链路（`SOURCE_CODE_ERROR` 与 `COMPILER_ERRORS`）**。归档 `HandleCompilerErrors`（`AddType.cs` L1225–L1288）先跳过抑制项、Hidden 诊断及 `CS1562`/`CS2008`/`BC2008`，再逐条对错误诊断调用 `WriteError`（FQID `SOURCE_CODE_ERROR`、`ErrorCategory.InvalidData`），文本由 `BuildErrorMessage`（L1290–L1334）拼出 `诊断号+源码行+^` 位置指示；循环结束后若 `IsError` 为真再 `ThrowTerminatingError`（`InvalidOperationException(AddTypeStrings.CompilerErrors)`、FQID `COMPILER_ERRORS`）。典型控制台呈现为 `Add-Type : Cannot add type. Compilation errors occurred.`（前缀 `Add-Type : Cannot add type` 即清单行匹配点；英文资源文件 `.resx` 未随库归档，具体标点与措辞以目标版本为准），前面常带若干条 `CSxxxx` 诊断。关键交互：调用方像清单链常做的那样加 `-ErrorAction Stop` 时，第一条非终止 `WriteError`（`SOURCE_CODE_ERROR`）会被直接提升为终止异常，因而可能只看到 `SOURCE_CODE_ERROR` 而到不了末尾 `COMPILER_ERRORS`。本卡脚本按 `$_.FullyQualifiedErrorId` 与异常链同时识别两者，从异常文本正则提取第一个 `CS\d{4}` 码写日志，不把整段 C# 源码行写入日志。

6. **重名类型、源码哈希缓存与其他参数边界**。
   - **同源码重复执行**：`IsSourceCodeUpdated`（`AddType.cs` L976–L992）按 `SyntaxTree` 哈希查静态字典 `s_sourceAssemblyCache`；源码未变且已加载时不重新编译，写 Verbose `AlreadyCompiledandLoaded`，有 `-PassThru` 时从缓存 `WriteTypes`（L1059–L1074）。所以同一会话连续跑两次完全相同的 `Add-Type` 不一定再次编译、不一定再次产生编译期临时文件。
   - **不同源码但同名类型**：`CheckDuplicateTypes`（L1099 起）先用 `AllNamedTypeSymbolsVisitor` 检查本次语法树与已缓存类型重名，写 `TYPE_ALREADY_EXISTS`（文本模板 `AddTypeStrings.TypeAlreadyExists`），随后抛 `COMPILER_ERRORS`（`InvalidData`）终止。即使绕过缓存检查，默认加载上下文也不允许同名全名的不同程序集版本随意互相替换，业务上应按一次性靶场进程隔离测试。不同源码定义同名类型（如改了函数体但保留 `class DemoEntry`）是靶场最常见的“第二次就失败”原因，直接开新 `powershell.exe`/`pwsh` 进程重测最干净。
   - **其他硬边界**：`-Language` 默认 `CSharp`（L285），当前实现非 `CSharp` 分支抛 `NotSupportedException`（L1082–L1093）；`-OutputType` 非 `Library` 在 `BeginProcessing` 对 .NET Core 抛 `AssemblyTypeNotSupported`（`NotImplemented`，L580–L588），未指定 `-OutputAssembly` 却显式传 `-OutputType` 在 `EndProcessing` 也报错；未加 `-IgnoreWarnings` 时通用诊断选项默认 `ReportDiagnostic.Error`（L670、L1016–L1019），若用 `-CompilerOptions` 引入告警提升会把告警升级为编译失败。`ErrorLoadingAssembly`（`ParserStrings.ErrorLoadingAssembly`）表示引用程序集名或路径无法解析。

7. **Constrained Language Mode（CLM）、WDAC/AppLocker 与执行策略的区别**。这是“为什么同一条命令在普通终端能跑、在受控终端被秒拒”的核心：
   - 归档 `AddType.cs` `BeginProcessing`（L555–L577）直接检查 `SessionState.LanguageMode == PSLanguageMode.ConstrainedLanguage`，或 `LanguageMode == NoLanguage` 且 `SystemPolicy.GetSystemLockdownPolicy() == Enforce`。满足且锁定策略不是 `Audit` 时，抛**终止错误**：异常 `PSNotSupportedException(AddTypeStrings.CannotDefineNewType)`，错误 ID `CannotDefineNewType`，类别 `ErrorCategory.PermissionDenied`。随后调用 `SystemPolicy.LogWDACAuditMessage`（标题 `AddTypeLogTitle`、内容 `AddTypeLogMessage`、`fqid: "AddTypeCmdletDisabled"`，L571–L576）写 WDAC 审计/日志消息。
   - **Audit 模式分支**：若 `GetSystemLockdownPolicy() == Audit`，L561 条件为假，不抛异常，只写 WDAC 审计消息后**继续执行** `Add-Type`。也就是说在仅审计模式下 `Add-Type` 不被 cmdlet 自身阻断；但会话若仍处于 ConstrainedLanguage，后续脚本对非核心 .NET 类型/方法的反射调用仍可能受语言模式约束。
   - 语言模式来源：库内 `InitialSessionState.cs` 在 `SystemPolicy.GetSystemLockdownPolicy() == Enforce` 时把系统语言模式初始化为 `PSLanguageMode.ConstrainedLanguage`；`security-features.md` 第 61–90 行说明 App Control for Business（WDAC）/AppLocker 策略激活时 PowerShell 进入 System Lockdown 并按策略决定各 runspace 的语言模式。不能把 `$ExecutionContext.SessionState.LanguageMode` 强改成 `FullLanguage` 当作合法绕过手段（`CompiledScriptBlock.cs` 也限制受约束上下文向 FullLanguage 转换），教学只观察拦截事实。
   - **执行策略不是安全边界，也不直接禁止已运行会话中的 `Add-Type` 命令**。`security-features.md` 第 10–17 行与库内 `about_Execution_Policies.md` 第 32 行明确执行策略是防止意外执行脚本的安全功能而非安全边界。`Restricted` 策略禁止加载本地未签名 `.ps1` 文件，但**交互式直接敲入** `Add-Type ...` 不经过 `.ps1` 文件加载；`.ps1` 执行器要跑起来需策略允许（`RemoteSigned`/`Bypass` 等）或靶场子进程用 `powershell.exe -ExecutionPolicy Bypass -File .\AddTypeLab.ps1 ...`。`-ExecutionPolicy` 命令行参数只作用于该子进程会话（`about_PowerShell_exe.md` 第 211 行及 `检测映射.md` 第 12 行），退出后自动失效，不写持久注册表。此外 `-EncodedCommand` 是 UTF-16LE 后 Base64，在 Sysmon 1 命令行里只显示编码串（离线解码还原），而 `Add-Type` 的 C# 字符串若写在 `-Command` 内联文本里会直接暴露在命令行参数中。

8. **反射调用的参数与异常包装**。
   - 静态入口的第一个参数（目标实例）传 `$null`；`MethodInfo.Invoke(obj, parameters)` 的 `parameters` 必须是 `object[]`，按形参位置一一对应：无参方法传 `[object[]]@()`；`static string M(string s)` 传 `[object[]]@($arg0)`。在 PowerShell 里用 `$method.Invoke($null, $arr)` 时若 `$arr` 是单元素数组，务必将 `$arr` 先显式声明为 `[object[]]`，否则容易出现参数展开或个数不匹配的 `ArgumentException`。`GetMethod('<METHOD_NAME>')` 不传类型签名时遇到重载会抛 `AmbiguousMatchException`，本卡脚本改为先按“公开静态 + 名称 + 形参数”过滤候选再调用，候选不唯一则报参数/签名校验错误。
   - 被调方法内部抛出的异常会被反射层包成 `TargetInvocationException`；.NET Framework（PS 5.1）没有通用的 `BindingFlags.DoNotWrapExceptions` 简化行为，统一在 `catch` 中读取 `.Exception.InnerException` 解包，日志只记内层异常**类型名**而不把可能含路径/数据的消息原样写入 JSONL（脱敏原则同 [DotNet反射加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/DotNet反射加载器.md) 第 2 条）。
   - 方法返回 `void` 时 `$result` 为 `$null`；返回字符串或数字时本卡转成文本摘要写到 `stdout`（截断 200 字符），JSONL 只记返回字节数。

9. **AMSI 扫描编译输入：覆盖层级、源码归档结论与盲区**。清单行把“AMSI 扫描编译输入”列为检测观测点，写卡时必须按已归档证据拆清覆盖范围，避免写成“只要传 `-TypeDefinition` 就一定有独立 AMSI 事件”：
   - **PowerShell 脚本块 AMSI（已核对文档）**：`security-features.md` 第 50–55 行写明自 PowerShell 5.1 起、运行在 Windows 10 及以上时，PowerShell 会把所有 script block 传给 AMSI。库内 `CompiledScriptBlock.cs`（第 180、217–226 行等，见 `检测映射.md` 第 9–10 行）在脚本块编译阶段做前置检查，AMSI 返回检测到时抛 `ParseException`（`ScriptContainedMaliciousContent` / `ScriptHasAdminBlockedContent`），**在 PowerShell 脚本块执行（也就包括执行其中的 `Add-Type` 语句）之前拦截**。当 C# 源以 here-string 或字符串字面量**直接内嵌在 PowerShell 脚本块**里时，C# 源文本就是该脚本块文本的一部分，随整块一起送 AMSI。
   - **C# 来自文件或运行时变量时**：`$src = Get-Content <CS_FILE> -Raw; Add-Type -TypeDefinition $src` 的外层脚本块文本只含命令与路径、不含文件里的 C# 字符串内容。AMSI 在 PowerShell 脚本块层扫描的是脚本文本；`Add-Type` 是否另对 `-TypeDefinition` 字符串做一次专门的 AMSI 提交，**库内归档未核实**（`Add-Type-Roslyn-内存编译与加载注释.md` 第 139 行、`托管代码执行/检测映射.md` 第 53–54 行明确记录未在归档源码中定位到 `Add-Type` 专用 AMSI 调用路径，但注明搜索范围有限、结论不是“不存在”）。因此“AMSI 扫描编译输入”在靶场应分层验证：内嵌 here-string 场景看脚本块 AMSI；文件读入场景再看 PowerShell 7.3+ 的扩展与提供程序侧记录。
   - **PowerShell 7.3+ .NET 方法调用送检（已核对文档）**：`security-features.md` 第 56–57 行写明 PowerShell 7.3 起把 **.NET 方法调用**也加入送 AMSI 检查的数据。因此后续 `$method.Invoke(...)` 或在目标代码内调用敏感 .NET 方法时，在 PS 7.3+ 多一层方法调用内容检查；PS 5.1 没有该 7.3 引入的成员调用通知（库内 `无文件执行与脚本引擎/机制与源码拆解.md` 已注明此版本差异）。
   - **提供程序与回退盲区**：AMSI 只是接口，本身不写固定 Windows 事件日志（`无文件执行与脚本引擎/检测映射.md` 第 28 行）；是否产生 Defender 事件 1116/1117 或 AMSI 通道日志取决于注册的提供程序及其自身日志配置。AMSI 初始化失败、`AmsiScanBuffer` 返回失败 HRESULT 等情况下 `SecuritySupport.cs` 的 `WinScanContent` 回退为 `AMSI_RESULT_NOT_DETECTED`（`检测映射.md` 第 107 行），即“AMSI 没拦/没告警”不等于未扫描或未执行；C# 编译出的 IL 在 CLR 内部加载与 JIT 的字节本身也不因脚本层 AMSI 而被逐 IL 审计。

10. **内部可疑内容标记与缓存状态（防守侧补充线索）**。库内 `CompiledScriptBlock.cs` 的 `SuspiciousContentChecker.LookupHash` 预计算哈希表中包含 `Add-Type`（case `3012981990`）以及 `DllImport`、`DefineDynamicAssembly`、`Emit`、`ILGenerator`、`GetTypes` 等字符串。`ScriptBlock` 编译检查命中时把 `HasSuspiciousContent` 置真；日志分支 `if (force || logSetting?.EnableScriptBlockLogging == true)` 内的跳过条件明确写着 `EnableScriptBlockLogging == false` 或 `IsProductCode` 时设 `SkipLogging = true` 并返回。也就是说：**当组策略显式把 `EnableScriptBlockLogging` 设为 0/false 时，内部“可疑内容”标记也不能强制写出 4104**（库内 `无文件执行与脚本引擎/检测映射.md` 第 25、35 行同样结论）；内部标记只是 PowerShell 的日志决策输入，不等于 EDR 告警。

## 配置、占位符与日志

D02 已有占位符只列本卡用到的 `<CONFIG_FILE>`、`<LOG_LEVEL>`；清单行要求的 `<CS_FILE>`、`<TYPE_NAME>`、`<METHOD_NAME>`、`<ARGS>` 不在 D02 第 2 节固定表中，按 D02 `<NAME>` 命名与四层注入规则在本卡内声明为卡内占位符（跨卡复用前应先登记 D02 第 2 节并同步术语表，参照库内 R-C2X-87 卡做法）。源码内不出现尖括号占位符字面量，只读取合并后的配置字段。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 默认宏/脚本常量 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CS_FILE>`（卡内声明） | path，默认 `./demo.cs`；长度 ≤260，无 NUL，UTF-8 C# 源 ≤1 MiB 字符 | `cs_file` | `CSKF_CS_FILE` | `$script:DefaultCsFile` | `--cs-file` | 传给 `Get-Content -Raw` 的 C# 源路径；缺失退出 1（`E_NOT_FOUND`），读取被拒退出 4（`E_PERM`） |
| `<TYPE_NAME>`（卡内声明） | string，默认 `CskfLab.DemoEntry`；`^[A-Za-z_][A-Za-z0-9_.]{0,127}$` | `type_name` | `CSKF_TYPE_NAME` | `$script:DefaultTypeName` | `--type-name` | 在 `-PassThru` 返回的 `Type` 中优先按 `FullName`、再按 `Name` 匹配的类型名；重名歧义要求写全名 |
| `<METHOD_NAME>`（卡内声明） | string，默认 `EchoLength`；`^[A-Za-z_][A-Za-z0-9_]{0,127}$` | `method_name` | `CSKF_METHOD_NAME` | `$script:DefaultMethodName` | `--method-name` | 目标公开静态入口方法名；仅匹配 `Public,Static` 且形参数与 `<ARGS>` 一致的重载 |
| `<ARGS>`（卡内声明） | string，默认 `["lab-marker"]`；JSON 数组或单个普通文本串 | `args`（JSON 内也可直接写数组） | `CSKF_ARGS` | `$script:DefaultArgsRaw` | `--args` | 反射调用的位置参数：JSON 数组解析为 `object[]`，空串/`[]` 为空参，非 JSON 文本视为单字符串参数 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；≤1 MiB、UTF-8 无 BOM、顶层对象 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `$script:DefaultConfigFile` | `--config` | 可选 JSON 配置；显式指定不存在退出 1（`E_ARG`），默认路径缺失跳过文件层并记 WARN |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `$script:DefaultLogLevel` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写；本卡主要事件为 `INFO`/`ERROR` |

本卡脚本自有命令行选项（不参与四层占位符合并）：`--selftest`（只读预检，不调用 `Add-Type`）、`--help`（打印用法并退出 0）、`--refs-mode <default|system-only|explicit>`（默认 `default` 省略 `-ReferencedAssemblies` 以走默认引用；`system-only` 精确传 `-ReferencedAssemblies System.dll` 复现清单行及缺 `System.Management.Automation` 失败分支；`explicit` 传 `--refs` 逗号分隔列表）、`--refs <a.dll,b.dll>`、`--output-assembly <path>`（可选文件模式路径，默认空为内存编译）。合并顺序：命令行 > `CSKF_*` 进程环境变量（非空）> JSON 字段 > 脚本默认常量。JSON 字段类型非字符串（`args` 额外允许数组）退出 3（`E_VERIFY`）；格式、枚举越界、显式配置缺失退出 1（`E_ARG`）。

严格性说明：UTF-8 有效性用抛出异常的 `UTF8Encoding($false, $true)` 强制校验，拒绝 BOM、超 1 MiB、非对象顶层（首尾非 `{}`）与 `ConvertFrom-Json` 语法异常；PowerShell 5.1 自带 `ConvertFrom-Json`（JavaScriptSerializer 内核）对重复键或个别尾随逗号较 .NET 8 宽松，本卡不声称在 PS 5.1 上做到 RFC 8259 全项严格拒绝，相关差异在代码注释与退出码表中如实标注。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "cs_file": "./demo.cs",
  "type_name": "CskfLab.DemoEntry",
  "method_name": "EchoLength",
  "args": "[\"lab-marker\"]",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`args` 写成字符串时内含 JSON 数组，也可在 JSON 文件里直接写 `"args": ["lab-marker"]`（脚本对数组形式自动转 JSON 数组文本）；默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN，显式 `--config` 不存在退出 1。
检测/噪声：读取配置只触发本地文件读取（可能见文件访问审计），不调用 `Add-Type`、不写临时文件；`config.loaded` 只记类型名、方法名、引用模式与日志级别，不打印 C# 源码或完整本机路径；未知字段只记字段名（WARN）。

配套无害测试源示例（另存为上面 `cs_file` 指向的 `./demo.cs`；它只是独立测试输入，不参与下面 `AddTypeLab.ps1` 的分段拼合）：

```csharp
// demo.cs —— 仅供隔离靶场验证 Add-Type 内存编译与反射调用的无害测试类
// 不使用 P/Invoke，不访问网络/文件/注册表，不需要 System.Management.Automation 引用。
namespace CskfLab
{
    public static class DemoEntry
    {
        // 用途：把输入文本转成固定测试前缀并附上字符长度，证明静态入口确实被执行。
        public static string EchoLength(string text)
        {
            string safe = text ?? string.Empty;
            return "CSKF-LAB-ADDTYPE:" + safe.Length + ":" + safe;
        }
    }
}
```
条件：保存为 UTF-8（带不带 BOM 均可，脚本去掉文本首字符 BOM）；类型全名 `CskfLab.DemoEntry` 与方法名 `EchoLength` 须与 `<TYPE_NAME>`、`<METHOD_NAME>` 对应；若把 `<METHOD_NAME>` 改为接收 `System.Management.Automation.PSObject` 参数的版本，`--refs-mode system-only` 即会因缺 SMA 引用触发编译失败演示。
检测/噪声：源文件落盘本身可能产生文件创建审计或 Sysmon 11（进程为记事本/编辑器/PowerShell 重定向，而非编译器）；`Add-Type` 读取该文件通过 `Get-Content` 在 PowerShell 进程内完成，内存模式下不生成 DLL 文件。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `addtypelab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符，去换行），可选 `err`、`bytes`、`duration_ms`（本脚本不使用 `remote_addr`，不联网）。`bytes` 用于记录源文本或返回值的 UTF-8 字节数，`duration_ms` 用于 `compile.start`/`compile.ok` 阶段的耗时。事件名集合：`config.loaded`、`config.unknown_field`、`config.default_missing`、`selftest.begin`、`selftest.ok`、`preflight.checked`、`preflight.refs_gap`（WARN）、`preflight.missing_decl`（WARN）、`compile.start`、`compile.ok`、`type.resolved`、`method.invoked`、`fatal`。

一条虚构的成功流程日志示例（时间戳与数值为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"addtypelab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: type=CskfLab.DemoEntry method=EchoLength refs_mode=default log_level=INFO json_loaded=false"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"addtypelab","event":"preflight.checked","session_id":"","task_id":"","rc":0,"msg":"preflight: type_decl=1 method_token=1 uses_sma=0 sha8=1a2b3c4d","bytes":268}
{"ts":"2026-12-23T08:00:00.118Z","level":"INFO","component":"addtypelab","event":"compile.start","session_id":"","task_id":"","rc":0,"msg":"Add-Type start: refs_mode=default file_mode=0 sha8=1a2b3c4d","bytes":268}
{"ts":"2026-12-23T08:00:00.190Z","level":"INFO","component":"addtypelab","event":"compile.ok","session_id":"","task_id":"","rc":0,"msg":"Add-Type ok: returned types=1 file_mode=0","bytes":268,"duration_ms":72}
{"ts":"2026-12-23T08:00:00.193Z","level":"INFO","component":"addtypelab","event":"type.resolved","session_id":"","task_id":"","rc":0,"msg":"resolved type CskfLab.DemoEntry"}
{"ts":"2026-12-23T08:00:00.196Z","level":"INFO","component":"addtypelab","event":"method.invoked","session_id":"","task_id":"","rc":0,"msg":"invoked static CskfLab.DemoEntry.EchoLength","bytes":25,"duration_ms":3}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件（注意 PS 5.1 的 PowerShell 重定向符 `2>` 默认写 UTF-16LE，需用 `cmd /c "... 2> run.jsonl"` 或 .NET 流按 UTF-8 落盘后再用 `jq -c .` 校验）；测试结束删除日志，不提交入库。
检测/噪声：这些 JSONL 是执行器**自产记录**，不是 Windows 事件日志或 Sysmon 遥测；日志按脱敏规则不写 C# 源码行、不写完整异常消息（避免 `BuildErrorMessage` 拼入源码上下文）、不写文件绝对路径，只记 SHA-256 前 8 位与字节数。

| 退出码 | 短码 | 触发场景（本卡 `AddTypeLab.ps1` 实际映射） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读预检通过；或编译、类型解析、静态方法调用全部成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、空值；`--config`/`CSKF_CONFIG` 显式指定但文件不存在；`cs_file`/`type_name`/`method_name`/`refs_mode` 格式或范围非法；`--refs-mode explicit` 但未给 `--refs`；`<CS_FILE>` 文件不存在（`E_NOT_FOUND`）；编译后返回类型中找不到 `<TYPE_NAME>` 或无匹配静态方法（`E_NOT_FOUND`）；引用程序集名解析失败 `ErrorLoadingAssembly` |
| 2 | `E_INTERNAL` | 未预期异常兜底；配置或源文件发生非权限类 I/O 错误；被调方法内部抛异常经 `TargetInvocationException` 解包后的运行时失败（日志只记内层异常类型名） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、超 1 MiB、空文件或顶层非对象（`E_JSON`）；JSON 字段类型非字符串/数组、`args` JSON 数组语法错（`E_VERIFY`）；源文件为空、超 1 MiB 字符、含 NUL、静态预检发现护栏禁止的跨进程注入 API 关键字、自检找不到类型/方法标记（`E_VERIFY`）；`Add-Type` 编译错误（`COMPILER_ERRORS`/`SOURCE_CODE_ERROR`/`Cannot add type`）、同名类型冲突（`TYPE_ALREADY_EXISTS`）、`--output-assembly` 文件已存在（`FileMode.CreateNew`）或返回类型歧义（`E_VERIFY`） |
| 4 | `E_PERM` | `<CS_FILE>`、配置文件读取权限被拒；`Add-Type` 因 CLM/WDAC 拒绝（`CannotDefineNewType`、`PermissionDenied`）或 AMSI/安全策略拦截脚本块（`ParseException`、访问被拒）映射为权限/策略拒绝；`--selftest` 在语言模式非 `FullLanguage` 时报告策略拒绝退出 4 |

构建：无需预编译（将「代码单元」各段按序拼合、去掉段标注行后保存为 `AddTypeLab.ps1`，UTF-8 无 BOM；执行器本身由 PowerShell 5.1 或 PowerShell 7.4+ 解释运行，C# 测试源只在运行期由 `Add-Type` 进程内 Roslyn 编译，不调用 `csc.exe` 或 `dotnet build`，不生成需提交的编译产物）。

校验：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\AddTypeLab.ps1 --selftest`（PowerShell 7 改为 `pwsh -NoProfile -ExecutionPolicy Bypass -File .\AddTypeLab.ps1 --selftest`；该命令只读校验脚本可解析、配置与 `./demo.cs` 可读、语言模式与类型/方法标记符合预期，**不调用 `Add-Type`、不加载程序集、不写临时 DLL**，期望 `stdout` 末行 `add-type self-test ok (read-only, no compilation)` 且退出码 0；`Add-Type` 实机编译验证须在隔离靶场去掉 `--selftest` 运行，本卡未实测）。

## 代码单元

执行器源码按职责分为 10 段，下方每段依次给出一段解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段均为 `AddTypeLab.ps1` 的连续部分，按 1–10 顺序拼合并去掉每块首行 `# AddTypeLab.ps1 第 n/10 段...` 标注注释后，即为 `校验：` 命令处理的完整单文件脚本。脚本故意不写 `param()` 声明块，让 PowerShell 把 `--cs-file` 等含双连字符的令牌原样放进自动变量 `$args` 交给手工解析器，避免宿主参数绑定把 `--cs-file` 误判为脚本参数名。所有函数兼容 PowerShell 5.1 语法（不使用 `??`、三元运算符或 `` `u{} `` 转义）。

### 1. 文件头、D02 常量、日志与受控错误

本段是脚本第 1 部分：给出文件级说明（含为什么不写 `param()` 块）、D02 默认常量与日志级别表，并实现三个基础函数：`Get-UtcNowText` 生成带 `Z` 的 UTC 毫秒时间戳，`Write-LabLog` 按阈值过滤并把脱敏后的 JSON Lines 写到 `[Console]::Error`（避开 PowerShell `Write-Error` 产生的原生日志包装），`Throw-LabError` 通过 `Exception.Data` 携带退出码与短码向上抛出，供入口统一解包。

```powershell
# AddTypeLab.ps1 第 1/10 段：文件头、D02 常量、日志与受控错误
# AddTypeLab.ps1 —— R-C2X-168 Add-Type C# 编译与静态入口反射调用教学/观测执行器
# 用途：在已授权隔离靶场当前 PowerShell 进程内演示 Add-Type 编译与反射调用链，或执行 --selftest 只读预检。
# 输入：命令行令牌（脚本不设 param() 块，$args 原样保存 --cs-file 等令牌）> CSKF_* 进程环境变量
#       > JSON 配置（默认 ./cskf.json）> 下方 $script:Default* 默认常量。
# 输出：stderr 上为 D02 JSON Lines（[Console]::Error.WriteLine 写出），stdout 上为摘要行；退出码 0-4。
# 安全边界：只放自备无害 C# 源；本脚本不是沙箱，编译与反射调用会真实执行源中的代码。

# 日志级别阈值映射：0=DEBUG 到 3=ERROR，低于 $script:LogThreshold 的日志直接丢弃。
$script:LogLevelMap = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
$script:LogThreshold = 1
$script:ComponentName = 'addtypelab'

# D02 上限与默认配置值：占位符字面量不写进源码，只在此保存隔离靶场默认值（对应宏默认层）。
$script:MaxConfigBytes = 1048576      # JSON 配置最大 1 MiB（D02 第 2.4 节）
$script:MaxSourceChars = 1048576      # C# 源最大字符数（1 Mi 字符足够教学演示，防无界内存读取）
$script:DefaultConfigFile = './cskf.json'
$script:DefaultCsFile = './demo.cs'
$script:DefaultTypeName = 'CskfLab.DemoEntry'
$script:DefaultMethodName = 'EchoLength'
$script:DefaultArgsRaw = '["lab-marker"]'
$script:DefaultLogLevel = 'INFO'

# JSON 白名单字段名：不在此集合内的顶层键只记字段名 WARN，不读取或打印其值。
$script:KnownJsonFields = @('cs_file', 'type_name', 'method_name', 'args', 'log_level')

# Get-UtcNowText：生成 RFC 3339 UTC 毫秒时间戳；无输入，返回形如 2026-12-23T08:00:00.123Z 的字符串。
function Get-UtcNowText {
    # InvariantCulture 保证月份/数字分隔符不受系统区域设置影响，固定以 Z 结尾表示 UTC。
    return [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
}

# Write-LabLog：按 D02 第 4 节写一行 JSON 到 stderr。
# 输入：Level、Event、Rc、Msg 必填；Err 可选短码说明，Bytes/DurationMs 负数表示不输出该可选字段。
# 返回值：无；失败分支：低于阈值直接丢弃，stderr 写异常被吞掉，不影响程序退出码。
function Write-LabLog {
    param(
        [string]$Level,
        [string]$Event,
        [int]$Rc,
        [string]$Msg,
        [string]$Err = '',
        [long]$Bytes = -1,
        [long]$DurationMs = -1
    )
    # 阈值过滤：未知级别按 ERROR(3) 处理；级别值低于阈值直接返回。
    $lvlNum = 3
    if ($script:LogLevelMap.ContainsKey($Level)) { $lvlNum = $script:LogLevelMap[$Level] }
    if ($lvlNum -lt $script:LogThreshold) { return }

    # 去换行并截断到 256 字符，保证单行 JSON Lines 且长度受限；不在这里拼接源码原文。
    $cleanMsg = ($Msg -replace '[\r\n]+', ' ')
    if ($cleanMsg.Length -gt 256) { $cleanMsg = $cleanMsg.Substring(0, 256) }
    $obj = [ordered]@{
        ts         = (Get-UtcNowText)
        level      = $Level
        component  = $script:ComponentName
        event      = $Event
        session_id = ''
        task_id    = ''
        rc         = $Rc
        msg        = $cleanMsg
    }
    # 可选字段只在有效时追加，绝不写 null 占位（D02 第 4.1 节）。
    if ($Err -ne '') {
        $cleanErr = ($Err -replace '[\r\n]+', ' ')
        if ($cleanErr.Length -gt 256) { $cleanErr = $cleanErr.Substring(0, 256) }
        $obj['err'] = $cleanErr
    }
    if ($Bytes -ge 0) { $obj['bytes'] = $Bytes }
    if ($DurationMs -ge 0) { $obj['duration_ms'] = $DurationMs }

    # ConvertTo-Json -Compress 生成单行合法 JSON；直接写 Console.Error 避免 PowerShell 错误记录包装。
    try {
        $line = ConvertTo-Json -InputObject $obj -Compress
        [Console]::Error.WriteLine($line)
    } catch {
        # 管道关闭或编码失败不反向改变主流程与退出码。
    }
}

# Throw-LabError：构造带退出码与短码元数据的受控异常并抛出。
# 输入：Code 为 D02 退出码 0-4，ShortCode 为 E_* 短码，Detail 为简短原因；无返回值（必然 throw）。
function Throw-LabError {
    param([int]$Code, [string]$ShortCode, [string]$Detail)
    # 将 Detail 压成单行并去掉首尾空白，减少把本机异常全文带出的风险。
    $oneLine = ($Detail -replace '[\r\n]+', ' ').Trim()
    if ($oneLine.Length -gt 200) { $oneLine = $oneLine.Substring(0, 200) }
    $ex = New-Object System.Exception($oneLine)
    # Data 字典随 InnerException 链一起保留，供 Invoke-Main 的 catch 逐层找回。
    $ex.Data['cskf_rc'] = $Code
    $ex.Data['cskf_short'] = $ShortCode
    throw $ex
}
```
条件：见卡头前提；本段只声明脚本级变量与函数，不读取外部文件、不触发编译；PowerShell 5.1 与 7.x 均支持 `[ordered]`、`ConvertTo-Json -Compress` 与 `Exception.Data`。
检测/噪声：加载脚本本身（若通过 `-File` 启动）会产生对应 PowerShell 脚本块日志与进程启动事件（详见收尾「对应检测观测」）；`Write-LabLog` 只在主流程调用时向 stderr 写文本行，不自行写日志文件。

### 2. 帮助文本与手工命令行解析

本段实现 `Get-UsageText`（返回帮助文本字符串）与 `Read-CliOptions`（把 `$args` 令牌数组解析成结构化选项对象）。使用 `while` 游标配合子作用域闭包 `$needValue` 取参数值，所有 `--cs-file` 一类选项写入 `$cli` 哈希表（键名与 JSON 字段一致，方便第 4 段统一四层合并），其余开关与配置路径单独保存。

```powershell
# AddTypeLab.ps1 第 2/10 段：帮助文本与手工命令行解析

# Get-UsageText：返回纯文本用法说明；无输入，返回单个字符串，不写控制台。
function Get-UsageText {
    # 用单引号 here-string 原样返回帮助内容，避免 $ 符号被 PowerShell 展开。
    return @'
AddTypeLab.ps1 - Add-Type in-process compile and static invoke lab (R-C2X-168)
usage (isolated lab only):
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\AddTypeLab.ps1 [options]
  pwsh -NoProfile -File ./AddTypeLab.ps1 [options]
options:
  --selftest                  read-only preflight only; never calls Add-Type or loads code
  --help                      print this help and return exit code 0
  --config <path>             JSON config path (default ./cskf.json; CSKF_CONFIG)
  --log-level <LEVEL>         DEBUG | INFO | WARN | ERROR (default INFO; CSKF_LOG_LEVEL)
  --cs-file <path>            UTF-8 C# source file for Get-Content -Raw (CSKF_CS_FILE)
  --type-name <name>          expected FullName or Name of compiled type (CSKF_TYPE_NAME)
  --method-name <name>        expected public static method name (CSKF_METHOD_NAME)
  --args <json-array|text>    positional args: JSON array or single plain string (CSKF_ARGS)
  --refs-mode <mode>          default (omit -ReferencedAssemblies) | system-only (System.dll) | explicit
  --refs <dll1,dll2>          comma-separated assembly names/paths for --refs-mode explicit
  --output-assembly <path>    optional lab file-mode output DLL (default empty = in-memory)
'@
}

# Read-CliOptions：把脚本自动变量 $args 的令牌解析为选项对象。
# 输入：[string[]]$Tokens；输出：[pscustomobject]（Cli 哈希表、ConfigPath、ExplicitConfig、SelfTest、Help）。
# 失败分支：未知令牌、选项缺值或空值均抛 E_ARG（退出码 1）；--help 立即短路返回，不校验后续令牌。
function Read-CliOptions {
    param([string[]]$Tokens)
    # 先把输入规整为数组，避免只有一个参数时 .Count 或索引行为退化。
    $list = @($Tokens)
    $cli = @{}
    $configPath = ''
    $explicitConfig = $false
    $selfTest = $false
    $help = $false

    # 闭包读取下一个令牌作为值：读取外层 $i（只读）与 $list，缺值抛 E_ARG；调用方随后负责游标步进。
    $needValue = {
        param([string]$Name)
        if (($i + 1) -ge $list.Count) {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail ($Name + ' requires a value')
        }
        $v = [string]$list[$i + 1]
        if ([string]::IsNullOrWhiteSpace($v)) {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail ($Name + ' value must not be empty')
        }
        return $v
    }

    # 游标从 0 开始；按双连字符长参数名（大小写不敏感）匹配，兼容单连字符简写别名。
    $i = 0
    while ($i -lt $list.Count) {
        $arg = ([string]$list[$i]).ToLowerInvariant()
        # 帮助参数直接短路：不继续检查后续参数，也不触发任何文件或编译动作。
        if ($arg -eq '--help' -or $arg -eq '-h') {
            $help = $true
            break
        }
        if ($arg -eq '--selftest' -or $arg -eq '-selftest') {
            $selfTest = $true
            $i += 1
            continue
        }
        switch ($arg) {
            { $_ -in '--config', '-config' }                 { $configPath = & $needValue $arg; $explicitConfig = $true; break }
            { $_ -in '--log-level', '-log-level' }           { $cli['log_level'] = & $needValue $arg; break }
            { $_ -in '--cs-file', '-cs-file' }               { $cli['cs_file'] = & $needValue $arg; break }
            { $_ -in '--type-name', '-type-name' }           { $cli['type_name'] = & $needValue $arg; break }
            { $_ -in '--method-name', '-method-name' }       { $cli['method_name'] = & $needValue $arg; break }
            { $_ -in '--args', '-args' }                     { $cli['args'] = & $needValue $arg; break }
            { $_ -in '--refs-mode', '-refsmode' }            { $cli['refs_mode'] = & $needValue $arg; break }
            { $_ -in '--refs', '-refs' }                     { $cli['refs'] = & $needValue $arg; break }
            { $_ -in '--output-assembly', '-outassembly' }   { $cli['output_assembly'] = & $needValue $arg; break }
            default {
                # 位置参数与拼写错误一律拒绝，避免把写错的参数名静默忽略。
                Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail ('unknown argument: ' + $arg)
            }
        }
        # 带值选项刚消费了两个令牌（选项名 + 值），开关已在上面 continue/break 处理。
        if ($arg -in '--selftest', '-selftest') { continue }
        $i += 2
    }

    # refs 与 output_assembly 仅命令行使用；若未在 $cli 中出现，给出空默认供后续合并函数读取。
    $refsModeCli = $null
    if ($cli.ContainsKey('refs_mode')) { $refsModeCli = $cli['refs_mode'] }
    return [pscustomobject]@{
        Cli            = $cli
        ConfigPath     = $configPath
        ExplicitConfig = $explicitConfig
        SelfTest       = $selfTest
        Help           = $help
        RefsModeCli    = $refsModeCli
    }
}
```
条件：见卡头前提；本段纯内存字符串处理，无外部依赖；注意 `$args` 是 PowerShell 自动变量，调用函数时形参命名为 `$Tokens` 避免与 `$args` 冲突。
检测/噪声：命令行参数解析本身不产生系统事件，但启动 `powershell.exe -File ... --cs-file ...` 时的整条命令行会被 Sysmon 1 或 4688 记录（前提为开启对应审计）。

### 3. 配置路径解析与严格 JSON 配置读取

本段实现 `Resolve-ConfigFilePath`（按 `--config` > `CSKF_CONFIG` > 默认路径解析配置路径与是否显式指定）与 `Read-JsonConfigFile`（读取字节并校验 1 MiB 上限、非空、无 BOM、严格 UTF-8、顶层 `{...}` 形状，再经 `ConvertFrom-Json` 解析并转成普通哈希表返回）。默认配置文件不存在时返回 `Loaded=$false` 跳过文件层；显式指定不存在或不可读分别归 `E_ARG`/`E_PERM`。

```powershell
# AddTypeLab.ps1 第 3/10 段：配置路径解析与 JSON 配置读取

# Resolve-ConfigFilePath：按 D02 入口优先级确定配置文件路径与是否显式指定。
# 输入：CliPath（--config 值）、ExplicitCli（是否显式给 --config）；输出：[pscustomobject]@{Path;Explicit}。
function Resolve-ConfigFilePath {
    param([string]$CliPath, [bool]$ExplicitCli)
    # 命令行显式给出时优先级最高且视为显式配置（不存在不可静默回退）。
    if ($ExplicitCli -and -not [string]::IsNullOrWhiteSpace($CliPath)) {
        return [pscustomobject]@{ Path = $CliPath; Explicit = $true }
    }
    # 其次看进程级环境变量 CSKF_CONFIG，空字符串与未设置等价。
    $envPath = [Environment]::GetEnvironmentVariable('CSKF_CONFIG', 'Process')
    if (-not [string]::IsNullOrWhiteSpace($envPath)) {
        return [pscustomobject]@{ Path = $envPath; Explicit = $true }
    }
    # 都未设置时使用默认 ./cskf.json，文件不存在允许跳过 JSON 层。
    return [pscustomobject]@{ Path = $script:DefaultConfigFile; Explicit = $false }
}

# Convert-JsonObjectToMap：把 ConvertFrom-Json 得到的 PSCustomObject 转成普通哈希表。
# 输入：$Obj（JSON 解析对象）；输出：[hashtable]；这样后续合并逻辑同时兼容 PSCustomObject 与 Hashtable 取值方式。
function Convert-JsonObjectToMap {
    param($Obj)
    $map = @{}
    if ($null -eq $Obj) { return $map }
    # 遍历 PSCustomObject 的属性描述符，按键名复制引用，不修改原对象。
    foreach ($prop in $Obj.PSObject.Properties) {
        $map[$prop.Name] = $prop.Value
    }
    return $map
}

# Read-JsonConfigFile：读取并校验 JSON 配置文件。
# 输入：Path（配置路径）、Explicit（是否显式指定）；输出：[pscustomobject]@{Loaded=[bool];Map=[hashtable]}。
# 失败分支：显式缺失 E_ARG(1)、权限拒绝 E_PERM(4)、其他 I/O 失败 E_INTERNAL(2)、BOM/编码/语法/大小问题 E_JSON(3)。
function Read-JsonConfigFile {
    param([string]$Path, [bool]$Explicit)
    # 通过 PowerShell 路径解析器把相对路径按当前会话位置解析为文件系统路径，避免提供程序路径误读。
    $fullPath = ''
    try {
        $fullPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    } catch {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail ('config path cannot be resolved: ' + $Path)
    }

    # 文件不存在或路径是目录：显式配置直接报错，默认路径返回 Loaded=false 交上层记 WARN。
    $isLeaf = Test-Path -LiteralPath $fullPath -PathType Leaf
    if (-not $isLeaf) {
        if ($Explicit) {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'explicit config file not found or not a file'
        }
        return [pscustomobject]@{ Loaded = $false; Map = @{} }
    }

    # 一次性读取字节但先检查文件大小属性，超 1 MiB 直接拒绝，避免把大文件读入内存。
    try {
        $fi = New-Object System.IO.FileInfo($fullPath)
        if ($fi.Length -gt $script:MaxConfigBytes) {
            Throw-LabError -Code 3 -ShortCode 'E_JSON' -Detail 'config file exceeds 1 MiB'
        }
        $bytes = [System.IO.File]::ReadAllBytes($fullPath)
    } catch [System.UnauthorizedAccessException] {
        Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'config file read access denied'
    } catch {
        # 若是上面主动抛出的受控异常，原样向上传递，不覆盖其短码。
        $cur = $_.Exception
        while ($null -ne $cur) {
            if ($cur.Data -and $cur.Data.Contains('cskf_rc')) { throw }
            $cur = $cur.InnerException
        }
        Throw-LabError -Code 2 -ShortCode 'E_INTERNAL' -Detail ('config read I/O error: ' + $_.Exception.GetType().Name)
    }

    # 空文件与 UTF-8 BOM（EF BB BF）都不接受（D02 3.2 节）。
    if ($bytes.Length -eq 0) {
        Throw-LabError -Code 3 -ShortCode 'E_JSON' -Detail 'config file is empty'
    }
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        Throw-LabError -Code 3 -ShortCode 'E_JSON' -Detail 'config file contains UTF-8 BOM'
    }

    # throwOnInvalidBytes=true 使非法 UTF-8 序列抛 DecoderFallbackException，而不是替换为 U+FFFD。
    try {
        $utf8Strict = New-Object System.Text.UTF8Encoding($false, $true)
        $text = $utf8Strict.GetString($bytes)
        $obj = $text.Trim() | ConvertFrom-Json -ErrorAction Stop
    } catch {
        Throw-LabError -Code 3 -ShortCode 'E_JSON' -Detail ('config UTF-8 or JSON parse failed: ' + $_.Exception.GetType().Name)
    }

    # Trim 后首字符非 { 说明顶层是数组/字符串/数字等，不符合 JSON 对象配置约定。
    $trimmed = $text.Trim()
    if ($trimmed.Length -lt 2 -or $trimmed[0] -ne '{' -or $null -eq $obj) {
        Throw-LabError -Code 3 -ShortCode 'E_JSON' -Detail 'config JSON top-level must be an object'
    }
    # 注意：PS 5.1 ConvertFrom-Json 对重复键/尾随逗号比 .NET 8 宽松，本卡如实不强制这两项严格拒绝。
    $map = Convert-JsonObjectToMap -Obj $obj
    return [pscustomobject]@{ Loaded = $true; Map = $map }
}
```
条件：见卡头前提；本段只读配置路径指向的文件（≤1 MiB），不写文件；配置文件必须为 UTF-8 无 BOM 且顶层为 JSON 对象。
检测/噪声：配置文件读取可能出现在文件系统审计或 EDR 文件访问记录中，不产生进程创建或程序集加载；失败原因写入 JSONL 时只含异常类型名，不打印配置内容或键值。

### 4. 四层配置合并与字段校验

本段完成 D02 四层注入的合并与校验：`Get-ProcessEnvOrNull` 读取非空进程环境变量，`Merge-FieldValue` 按命令行 > 环境变量 > JSON > 默认值取单个字段（拒绝非字符串类型，字段 `args` 额外允许 JSON 数组并序列化成文本），`Get-MergedConfig` 汇总所有字段并做格式/枚举校验、设置日志阈值、记录未知字段 WARN 与 `config.loaded` 摘要，返回不可变语义的运行配置对象。

```powershell
# AddTypeLab.ps1 第 4/10 段：四层配置合并与字段校验

# Get-ProcessEnvOrNull：读取当前进程级环境变量；未设置或空串返回 $null（不覆盖下层值）。
function Get-ProcessEnvOrNull {
    param([string]$Name)
    $v = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if ([string]::IsNullOrEmpty($v)) { return $null }
    return $v
}

# Merge-FieldValue：对单个字段执行四层合并（命令行 > CSKF_* 环境变量 > JSON 字段 > 默认常量）。
# 输入：FieldName 为 JSON 小写字段名，EnvName 为环境变量名，DefaultValue 为默认字符串。
# 失败分支：JSON 字段类型不是字符串（args 允许非字符串数组）抛 E_VERIFY(3)。
function Merge-FieldValue {
    param(
        [string]$FieldName,
        [string]$EnvName,
        [hashtable]$CliMap,
        [hashtable]$JsonMap,
        [string]$DefaultValue
    )
    # 第 1 层：命令行显式给值（解析阶段已确保非空字符串）。
    if ($CliMap.ContainsKey($FieldName)) {
        return [string]$CliMap[$FieldName]
    }
    # 第 2 层：非空环境变量。
    $envVal = Get-ProcessEnvOrNull -Name $EnvName
    if ($null -ne $envVal) { return $envVal }

    # 第 3 层：JSON 字段。空值 null 视为类型错误而非缺失，避免配置被误删后悄悄走默认。
    if ($JsonMap.ContainsKey($FieldName)) {
        $jv = $JsonMap[$FieldName]
        if ($FieldName -eq 'args') {
            # args 特殊处理：字符串原样用；JSON 数组序列化为压缩 JSON 数组文本；其余标量拒绝。
            if ($jv -is [string]) { return $jv }
            if ($null -ne $jv -and $jv -is [System.Collections.IEnumerable]) {
                return (ConvertTo-Json -InputObject $jv -Compress)
            }
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail ('JSON field ' + $FieldName + ' must be string or array')
        }
        if ($jv -isnot [string]) {
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail ('JSON field ' + $FieldName + ' must be a string')
        }
        return [string]$jv
    }
    # 第 4 层：脚本顶部保存的默认常量（对应 D02 编译期默认宏层）。
    return $DefaultValue
}

# Get-MergedConfig：合并并校验全部配置字段，更新日志级别，返回 Config 对象。
# 输入：[pscustomobject]$Opt（Read-CliOptions 的结果）；输出：[pscustomobject] 运行配置。
# 失败分支：格式或枚举非法抛 E_ARG(1)；JSON 字段类型不符由 Merge-FieldValue 抛 E_VERIFY(3)。
function Get-MergedConfig {
    param([pscustomobject]$Opt)
    # 先解析并读取 JSON 文件层；默认缺失时 $jsonResult.Loaded 为 false，稍后统一记 WARN。
    $cfgRef = Resolve-ConfigFilePath -CliPath $Opt.ConfigPath -ExplicitCli $Opt.ExplicitConfig
    $jsonResult = Read-JsonConfigFile -Path $cfgRef.Path -Explicit $cfgRef.Explicit
    $jsonMap = $jsonResult.Map
    $cliMap = $Opt.Cli

    # 五个四层占位符字段逐个合并；引用模式 refs_mode 同时支持命令行与默认常量。
    $merged = @{}
    $merged['log_level'] = Merge-FieldValue 'log_level' 'CSKF_LOG_LEVEL' $cliMap $jsonMap $script:DefaultLogLevel
    $merged['cs_file'] = Merge-FieldValue 'cs_file' 'CSKF_CS_FILE' $cliMap $jsonMap $script:DefaultCsFile
    $merged['type_name'] = Merge-FieldValue 'type_name' 'CSKF_TYPE_NAME' $cliMap $jsonMap $script:DefaultTypeName
    $merged['method_name'] = Merge-FieldValue 'method_name' 'CSKF_METHOD_NAME' $cliMap $jsonMap $script:DefaultMethodName
    $merged['args'] = Merge-FieldValue 'args' 'CSKF_ARGS' $cliMap $jsonMap $script:DefaultArgsRaw
    $merged['refs_mode'] = Merge-FieldValue 'refs_mode' 'CSKF_REFS_MODE' $cliMap @{} 'default'

    # refs 与 output_assembly 只从命令行取（卡内专有开关，不进 JSON 白名单）。
    $refsRaw = ''
    if ($cliMap.ContainsKey('refs')) { $refsRaw = [string]$cliMap['refs'] }
    $outAsm = ''
    if ($cliMap.ContainsKey('output_assembly')) { $outAsm = [string]$cliMap['output_assembly'] }

    # 校验日志级别枚举并生效阈值；未知枚举按参数错误退出 1。
    $logLevelUpper = $merged['log_level'].ToUpperInvariant()
    if (-not $script:LogLevelMap.ContainsKey($logLevelUpper)) {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'log_level must be DEBUG/INFO/WARN/ERROR'
    }
    $script:LogThreshold = $script:LogLevelMap[$logLevelUpper]

    # 校验 cs_file 路径：非空、<=260 字符、不含 NUL（Windows 文件路径基本卫生检查）。
    $csFile = $merged['cs_file']
    if ([string]::IsNullOrWhiteSpace($csFile) -or $csFile.Length -gt 260 -or $csFile.Contains([char]0)) {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'cs_file path must be non-empty and <=260 chars without NUL'
    }
    # 类型名与方法名用白名单正则限制，保证后续直接拼进 -match 正则时不需要转义。
    if ($merged['type_name'] -notmatch '^[A-Za-z_][A-Za-z0-9_.]{0,127}$') {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'type_name format invalid'
    }
    if ($merged['method_name'] -notmatch '^[A-Za-z_][A-Za-z0-9_]{0,127}$') {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'method_name format invalid'
    }
    # refs_mode 限制在三种模式；explicit 模式必须给出非空逗号分隔引用列表。
    $refsMode = $merged['refs_mode'].ToLowerInvariant()
    if ($refsMode -notin @('default', 'system-only', 'explicit')) {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'refs_mode must be default, system-only or explicit'
    }
    $refsList = @()
    if ($refsRaw -ne '') {
        $refsList = @($refsRaw.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
    }
    if ($refsMode -eq 'explicit' -and $refsList.Count -eq 0) {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'refs_mode explicit requires non-empty --refs'
    }
    if ($outAsm.Length -gt 260 -or $outAsm.Contains([char]0)) {
        Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'output_assembly path too long or invalid'
    }

    # 未知 JSON 字段只按名字记 WARN（D02 3.1 节），不打印值，避免把误放的令牌写进日志。
    foreach ($k in @($jsonMap.Keys)) {
        if ($script:KnownJsonFields -notcontains $k) {
            Write-LabLog -Level WARN -Event 'config.unknown_field' -Rc 0 -Msg ('unknown config field ignored: ' + $k)
        }
    }
    if (-not $jsonResult.Loaded) {
        Write-LabLog -Level WARN -Event 'config.default_missing' -Rc 0 -Msg 'default config missing; defaults and CLI/env used'
    }
    Write-LabLog -Level INFO -Event 'config.loaded' -Rc 0 -Msg ('config loaded: type=' + $merged['type_name'] + ' method=' + $merged['method_name'] + ' refs_mode=' + $refsMode + ' log_level=' + $logLevelUpper + ' json_loaded=' + $jsonResult.Loaded)

    # 汇总为只读使用的运行配置对象；SelfTest 从命令行开关继承。
    return [pscustomobject]@{
        CsFile        = $csFile
        TypeName      = $merged['type_name']
        MethodName    = $merged['method_name']
        ArgsRaw       = $merged['args']
        RefsMode      = $refsMode
        RefsList      = [string[]]$refsList
        OutputAssembly = $outAsm
        LogLevel      = $logLevelUpper
        SelfTest      = [bool]$Opt.SelfTest
        ConfigLoaded  = [bool]$jsonResult.Loaded
    }
}
```
条件：见卡头前提；环境变量只读当前进程作用域（不读/不改用户级或系统级环境变量），配置合并不写回 JSON 文件。
检测/噪声：本段产生 `config.loaded`（INFO）及可选 `config.unknown_field`/`config.default_missing`（WARN）自产日志；只读环境变量与已读入的 JSON 内存表，无网络与编译行为。

### 5. C# 源读取、摘要与静态预检

本段在不编译的前提下读取并检查 C# 源：`Get-Sha256Prefix8` 计算源文本 SHA-256 的前 8 个十六进制字符（D02 脱敏允许值），`Read-CsSource` 用 `Get-Content -LiteralPath ... -Raw` 读入完整文本（去掉 UTF-8 BOM 字符），`Get-SourcePreflight` 用 `-match` 正则做启发式声明检查、统计 `System.Management.Automation` 依赖以提前预警 `-ReferencedAssemblies System.dll` 的引用缺口，并用简单关键字护栏拒绝明显的跨进程注入 API 名称。预检不是 C# 语法解析器，只做教学提示与配置核对。

```powershell
# AddTypeLab.ps1 第 5/10 段：C# 源读取、摘要与静态预检

# Get-Sha256Prefix8：计算字符串 UTF-8 字节的 SHA-256 并取前 8 位小写十六进制（D02 4.3 脱敏格式）。
# 输入：[string]$Text；输出：8 位十六进制字符串；失败分支：调用方用 try/catch 兜底，不让摘要失败阻断预检。
function Get-Sha256Prefix8 {
    param([string]$Text)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
        $hash = $sha.ComputeHash($bytes)
        # 只取前 4 个字节（8 个十六进制字符），仅作观测关联标识而非安全认证。
        $sb = New-Object System.Text.StringBuilder(8)
        for ($k = 0; $k -lt 4; $k++) {
            [void]$sb.Append($hash[$k].ToString('x2', [Globalization.CultureInfo]::InvariantCulture))
        }
        return $sb.ToString()
    } finally {
        # 释放算法对象句柄，防止多次预检累积非托管资源。
        $sha.Dispose()
    }
}

# Read-CsSource：用 Get-Content -Raw 读取 C# 文件并做基础长度与 NUL 检查。
# 输入：CsFile 路径；输出：完整 C# 源字符串（含换行，已去掉开头 BOM 字符）。
# 失败分支：文件不存在 E_NOT_FOUND(1)、读取被拒 E_PERM(4)、其他读取失败 E_INTERNAL(2)、空源或超限 E_VERIFY(3)。
function Read-CsSource {
    param([string]$CsFile)
    # 先确认路径指向文件；路径解析失败与不存在统一归 E_NOT_FOUND(1)。
    if (-not (Test-Path -LiteralPath $CsFile -PathType Leaf)) {
        Throw-LabError -Code 1 -ShortCode 'E_NOT_FOUND' -Detail 'C# source file not found'
    }
    try {
        # -Raw 保留换行与原格式；-Encoding UTF8 明确按 UTF-8 解读（PS 5.1 对无 BOM ASCII/UTF-8 均兼容）。
        $src = Get-Content -LiteralPath $CsFile -Raw -Encoding UTF8 -ErrorAction Stop
    } catch [System.UnauthorizedAccessException] {
        Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'C# source file read access denied'
    } catch {
        Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'C# source file could not be read by Get-Content (permission or share lock)'
    }
    # 某些情况下 Get-Content 会保留 BOM 字符（0xFEFF），剥掉以免混入 C# 第一行标识符位置。
    if ($null -ne $src -and $src.Length -gt 0 -and $src[0] -eq [char]0xFEFF) {
        $src = $src.Substring(1)
    }
    if ([string]::IsNullOrWhiteSpace($src)) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'C# source file is empty'
    }
    if ($src.Length -gt $script:MaxSourceChars) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'C# source exceeds maximum character count'
    }
    if ($src.Contains([char]0)) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'C# source contains NUL character (not UTF-8 text)'
    }
    return $src
}

# Get-SourcePreflight：对源文本做静态预检并写 preflight 系列日志；不调用 Add-Type、不编译。
# 输入：Source 源字符串与 Config 运行配置；输出：[pscustomobject] 预检指标（含 SourceBytes、Sha8 与布尔标记）。
# 失败分支：命中跨进程注入 API 名称护栏时抛 E_VERIFY(3)；声明正则未命中只记 WARN 供自检或操作者判断。
function Get-SourcePreflight {
    param([string]$Source, [pscustomobject]$Config)
    # 拆出短类名（去掉命名空间前缀）后检查 class/struct 声明；类型名已在第 4 段限制为纯字母数字下划线点号。
    $parts = $Config.TypeName.Split('.')
    $shortType = $parts[$parts.Count - 1]
    $typePattern = '\b(class|struct)\s+' + $shortType + '\b'
    $hasType = [bool]($Source -match $typePattern)
    $methodPattern = '\b' + $Config.MethodName + '\s*\('
    $hasMethod = [bool]($Source -match $methodPattern)

    # 检查源是否显式使用 S.M.A. 命名空间或常见宿主类型；供 system-only 引用缺口预警。
    $usesSma = [bool](($Source -match 'System\.Management\.Automation') -or ($Source -match '\bPSObject\b') -or ($Source -match '\bCmdlet\s*\(') -or ($Source -match '\[\s*Cmdlet\b'))

    # 教学护栏：本卡定位内存编译与反射机制学习，拒绝携带常见跨进程写内存/远程线程 API 标识符的测试源。
    # 这只是静态字符串提示，不是防绕过的安全边界；真正的隔离依赖虚拟机边界而非字符串匹配。
    if ($Source -match 'CreateRemoteThread|VirtualAllocEx|WriteProcessMemory|NtWriteVirtualMemory') {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'lab guardrail: cross-process injection API token present in source'
    }

    # 摘要与字节数仅用于日志关联；在受限语言模式下静态方法调用可能被拦，try/catch 兜底为 unavailable。
    $sha8 = 'unavailable'
    $byteCount = $Source.Length
    try {
        $sha8 = Get-Sha256Prefix8 -Text $Source
        $byteCount = [System.Text.Encoding]::UTF8.GetByteCount($Source)
    } catch {
        # 保持降级值，不影响预检布尔标记返回。
    }

    # 声明标记缺失时记 WARN（源可能用部分类或跨行特性写法），交由自检场景决定是否视为失败。
    if (-not ($hasType -and $hasMethod)) {
        Write-LabLog -Level WARN -Event 'preflight.missing_decl' -Rc 0 -Msg ('heuristic decl check: type_decl=' + [int]$hasType + ' method_token=' + [int]$hasMethod)
    }
    # 显式 system-only 引用且源用到 S.M.A. 时提前 WARN：后续编译预期 CS0246 等失败（用于失败分支教学）。
    if ($Config.RefsMode -eq 'system-only' -and $usesSma) {
        Write-LabLog -Level WARN -Event 'preflight.refs_gap' -Rc 0 -Msg 'refs_mode system-only lacks System.Management.Automation reference required by source'
    }
    Write-LabLog -Level INFO -Event 'preflight.checked' -Rc 0 -Msg ('preflight: type_decl=' + [int]$hasType + ' method_token=' + [int]$hasMethod + ' uses_sma=' + [int]$usesSma + ' sha8=' + $sha8) -Bytes $byteCount

    return [pscustomobject]@{
        SourceBytes  = $byteCount
        Sha8         = $sha8
        HasType      = $hasType
        HasMethod    = $hasMethod
        UsesSma      = $usesSma
    }
}
```
条件：见卡头前提；本段只读取 `<CS_FILE>` 指定的源文件（UTF-8），源大小 ≤1 MiB 字符，`<CS_FILE>` 必须放在隔离测试目录；静态正则是启发式，不替代 Roslyn 语法树。
检测/噪声：`Get-Content` 读取 `<CS_FILE>` 可能产生文件访问审计，不产生 DLL 创建；自产日志为 `preflight.checked` 及可选 WARN，日志只含布尔标记、字节数和 SHA-256 前 8 位，不输出 C# 源码行。

### 6. 运行环境画像与引用集规划

本段实现两个只读/纯计算函数：`Get-EnvironmentProfile` 采集 PowerShell 版本、位数、平台、`LanguageMode`、各作用域执行策略、`$PSHOME` 下 Roslyn 文件存在性与临时目录路径，供预检摘要与教学判读；`Get-ReferencePlan` 把 `RefsMode` 翻译成传给 `Add-Type` 的引用数组——`default` 模式返回 `$null` 引用以**省略** `-ReferencedAssemblies` 参数，`system-only` 返回 `@('System.dll')`，`explicit` 返回用户列表。

```powershell
# AddTypeLab.ps1 第 6/10 段：运行环境画像与引用集规划

# Format-PolicySummary：把 Get-ExecutionPolicy -List 格式化为 Scope=Policy 分号串，便于单行日志与摘要输出。
# 输入：无；输出：[string] 各作用域策略摘要；查询失败时返回 unavailable 不抛错。
function Format-PolicySummary {
    try {
        $items = @()
        foreach ($entry in (Get-ExecutionPolicy -List)) {
            $items += ($entry.Scope.ToString() + '=' + $entry.ExecutionPolicy.ToString())
        }
        return ($items -join ';')
    } catch {
        return 'unavailable'
    }
}

# Get-EnvironmentProfile：只读采集当前进程语言、位数、策略与编译器相关文件线索，不修改任何状态。
# 输入：无；输出：[pscustomobject] 环境画像；失败分支：Get-ExecutionPolicy 查询异常由 Format-PolicySummary 内部兜底。
function Get-EnvironmentProfile {
    # $PSVersionTable.PSEdition 在 PS 5.1 为 Desktop、PS 7 为 Core；用兼容方式读取避免字段缺失报错。
    $edition = 'Desktop'
    if ($PSVersionTable.ContainsKey('PSEdition')) { $edition = [string]$PSVersionTable.PSEdition }

    # 检查 Roslyn 与 S.M.A. 程序集在 $PSHOME 是否存在；PS 5.1 个别部署布局不同，仅作参考标记不作硬失败。
    $roslynPath = Join-Path $PSHOME 'Microsoft.CodeAnalysis.CSharp.dll'
    $smaPath = Join-Path $PSHOME 'System.Management.Automation.dll'
    $roslynHere = Test-Path -LiteralPath $roslynPath -PathType Leaf
    $smaHere = Test-Path -LiteralPath $smaPath -PathType Leaf

    # CodeDOM CSharpCodeProvider 类型查询只探元数据是否存在，不实例化编译器、不写临时目录。
    $codeDomAvailable = $false
    try {
        $cdType = [System.Type]::GetType('System.CodeDom.Compiler.CSharpCodeProvider, System', $false)
        if ($null -ne $cdType) { $codeDomAvailable = $true }
    } catch {
        $codeDomAvailable = $false
    }

    $tmp = [System.IO.Path]::GetTempPath()
    return [pscustomobject]@{
        PsVersion          = $PSVersionTable.PSVersion.ToString()
        PsEdition          = $edition
        Is64BitProcess     = [Environment]::Is64BitProcess
        Platform           = [Environment]::OSVersion.Platform.ToString()
        LanguageMode       = $ExecutionContext.SessionState.LanguageMode.ToString()
        PolicySummary      = (Format-PolicySummary)
        RoslynPresent      = [bool]$roslynHere
        SmaPresent         = [bool]$smaHere
        CodeDomTypePresent = [bool]$codeDomAvailable
        TempPath           = $tmp
        TempPathExists     = (Test-Path -LiteralPath $tmp -PathType Container)
    }
}

# Get-ReferencePlan：把 Config.RefsMode 转换为 Add-Type -ReferencedAssemblies 的入参计划。
# 输入：Config；输出：[pscustomobject]@{Mode;Refs}，其中 Refs 为 $null 表示调用方应省略 -ReferencedAssemblies 参数。
# 失败分支：正常三种模式均已在第 4 段校验过；未知模式在此防御性抛 E_ARG(1)。
function Get-ReferencePlan {
    param([pscustomobject]$Config)
    $refs = $null
    switch ($Config.RefsMode) {
        'default' {
            # 省略 -ReferencedAssemblies：让 Add-Type 使用 s_defaultAssemblies（含完整引用与 S.M.A.）。
            $refs = $null
        }
        'system-only' {
            # 清单行原样引用列表：只传 System.dll，显式替换默认引用集（缺 S.M.A. 的触发条件）。
            $refs = [string[]]@('System.dll')
        }
        'explicit' {
            # 使用 --refs 传入的逗号分隔引用数组；第 4 段已保证非空。
            $refs = [string[]]$Config.RefsList
        }
        default {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'unsupported refs_mode in reference plan'
        }
    }
    return [pscustomobject]@{
        Mode = $Config.RefsMode
        Refs = $refs
    }
}
```
条件：见卡头前提；`Get-EnvironmentProfile` 只做只读查询与 `Test-Path`；`Get-ReferencePlan` 为纯内存计算，不解析或加载引用 DLL。
检测/噪声：读取 `Get-ExecutionPolicy -List` 会查询执行策略配置（内部读注册表策略值，属常规管理读取）；不产生 Sysmon 11 或程序集编译加载事件。

### 7. `Add-Type` 编译执行与错误归类

本段是本卡核心调用链的实现：`Invoke-AddTypeCompile` 用参数哈希表构造 `Add-Type -TypeDefinition $Source -Language CSharp -PassThru -ErrorAction Stop`，按 `RefPlan` 决定是否加入 `-ReferencedAssemblies`（`default` 省略、`system-only` 传 `System.dll`），可选加入 `-OutputAssembly` 以对照文件分支。`Add-Type` 抛错时按 FQID、异常链文本匹配 `CannotDefineNewType`、`TYPE_ALREADY_EXISTS`、`SOURCE_CODE_ERROR`/`COMPILER_ERRORS`（清单行的 `Cannot add type`）、`ErrorLoadingAssembly` 与 AMSI/解析异常并映射到 D02 退出码；日志只记录诊断码与结果计数，不复制源码行。

```powershell
# AddTypeLab.ps1 第 7/10 段：Add-Type 编译执行与错误归类

# Invoke-AddTypeCompile：在当前 PowerShell 进程内调用 Add-Type 编译并（按 InMemory/文件模式）加载 C#。
# 输入：Source 源字符串、SourceBytes 源字节数、Config 运行配置、RefPlan 引用计划。
# 输出：[object[]] Add-Type -PassThru 返回的 Type 数组；失败分支按错误类别抛对应短码（1/2/3/4）。
function Invoke-AddTypeCompile {
    param(
        [string]$Source,
        [int]$SourceBytes,
        [pscustomobject]$Config,
        [pscustomobject]$RefPlan
    )
    # 基础参数哈希表：等价于 Add-Type -TypeDefinition $Source -Language CSharp -PassThru -ErrorAction Stop。
    # TypeDefinition 传入已读取的 $Source，语义等同命令行的 (Get-Content <源文件> -Raw)。
    $addParams = @{
        TypeDefinition = $Source
        Language       = 'CSharp'
        PassThru       = $true
        ErrorAction    = 'Stop'
    }
    # Refs 非 $null 才传 -ReferencedAssemblies；显式 System.dll 会替换默认引用集，导致 SMA 等缺失。
    if ($null -ne $RefPlan.Refs) {
        $addParams['ReferencedAssemblies'] = [string[]]$RefPlan.Refs
    }

    # 默认内存模式不写程序集文件；只有显式给 OutputAssembly 才进入 FileMode.CreateNew 文件分支。
    $fileMode = 0
    if ($Config.OutputAssembly -ne '') {
        $outFull = ''
        try {
            $outFull = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Config.OutputAssembly)
        } catch {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'output_assembly path cannot be resolved'
        }
        $parentDir = Split-Path -Parent $outFull
        if ([string]::IsNullOrEmpty($parentDir)) { $parentDir = '.' }
        if (-not (Test-Path -LiteralPath $parentDir -PathType Container)) {
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'parent directory of output_assembly does not exist'
        }
        # 注意 Add-Type 使用 FileMode.CreateNew：目标已存在会抛 IOException 而不是覆盖，本卡不预先删它。
        $addParams['OutputAssembly'] = $outFull
        $fileMode = 1
    }

    # 启动计时器并记录编译开始日志（只记引用模式、文件模式标记与源 SHA 前缀）。
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    Write-LabLog -Level INFO -Event 'compile.start' -Rc 0 -Msg ('Add-Type start: refs_mode=' + $RefPlan.Mode + ' file_mode=' + $fileMode + ' refs_count=' + $(if ($null -ne $RefPlan.Refs) { $RefPlan.Refs.Count } else { 0 })) -Bytes $SourceBytes

    $rawTypes = @()
    try {
        # 调用点：Roslyn 在当前 PowerShell 进程内编译（不派生 csc.exe）；内存模式 Emit 到 MemoryStream 后加载。
        $rawTypes = @(Add-Type @addParams)
    } catch {
        # 汇总 FQID 与完整异常链文本供模式匹配；后续只提取诊断码与类型名，不把原文（含源码行）写进日志。
        $fqid = [string]$_.FullyQualifiedErrorId
        $fqidShort = ($fqid -split ',')[0]
        $blob = $fqid + ' | ' + $_.Exception.ToString() + ' | ' + $_.ToString()

        if ($blob -match 'CannotDefineNewType|ConstrainedLanguage') {
            # CLM / WDAC Enforce 拒绝：源码 BeginProcessing 抛 PSNotSupportedException(PermissionDenied)。
            Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'Add-Type refused by ConstrainedLanguage or WDAC policy (CannotDefineNewType)'
        }
        if ($blob -match 'TYPE_ALREADY_EXISTS|TypeAlreadyExists') {
            # 同名类型已存在于会话缓存（CheckDuplicateTypes）；换全新进程重测即可。
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'duplicate type name in current session (TYPE_ALREADY_EXISTS)'
        }
        if ($blob -match 'COMPILER_ERRORS|SOURCE_CODE_ERROR|Cannot add type') {
            # -ErrorAction Stop 可能在第一条 SOURCE_CODE_ERROR 即终止；提取首个 CS 诊断码做脱敏摘要。
            $m = [regex]::Match($blob, 'CS[0-9]{4}')
            $csLabel = 'no-CS-id'
            if ($m.Success) { $csLabel = $m.Value }
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail ('Add-Type failed: Cannot add type (diagnostic=' + $csLabel + ', fqid=' + $fqidShort + ')')
        }
        if ($blob -match 'ErrorLoadingAssembly') {
            # ResolveAssemblyName 在 ref/framework/已加载/当前目录都找不到引用程序集。
            Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'referenced assembly cannot be resolved (ErrorLoadingAssembly)'
        }
        if ($blob -match 'ScriptContainedMaliciousContent|ScriptHasAdminBlockedContent') {
            # AMSI 报告恶意内容时抛 ParseException；属安全策略阻断而非语法错误。
            Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'content blocked by security scan (ParseException)'
        }
        if ($blob -match 'UnauthorizedAccessException|Access is denied|Access to the path') {
            Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail 'access denied during Add-Type file write or load'
        }
        if ($fileMode -eq 1 -and ($blob -match 'System\.IO\.IOException|FileMode')) {
            # 典型为 -OutputAssembly 目标已存在（FileMode.CreateNew）或被其他句柄占用。
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'output assembly creation failed (FileMode.CreateNew target exists or is locked)'
        }
        if ($blob -match 'NotSupportedException') {
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'Add-Type operation not supported by current language/output options'
        }
        # 兜底归 E_INTERNAL(2)：只取外层类型名，防止消息文本携带本机路径或敏感片段。
        Throw-LabError -Code 2 -ShortCode 'E_INTERNAL' -Detail ('Add-Type unexpected failure: ' + $_.Exception.GetType().Name + ' fqid=' + $fqidShort)
    } finally {
        # 无论成功失败都停表，避免计时对象悬挂。
        $sw.Stop()
    }

    # 过滤确保返回元素都是 [type]；若装配里没有可输出用户类型则 -PassThru 结果为空。
    $typeArray = @($rawTypes | Where-Object { $_ -is [type] })
    if ($typeArray.Count -eq 0) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'Add-Type -PassThru returned zero Type objects'
    }
    Write-LabLog -Level INFO -Event 'compile.ok' -Rc 0 -Msg ('Add-Type ok: returned types=' + $typeArray.Count + ' file_mode=' + $fileMode) -Bytes $SourceBytes -DurationMs ([long]$sw.ElapsedMilliseconds)
    return $typeArray
}
```
条件：见卡头前提；语言模式须允许 `Add-Type`（FullLanguage），执行策略不阻止当前已加载脚本内的 cmdlet 调用，但 `.ps1` 文件本身须先被允许加载；`<CS_FILE>` 源必须自备无害。
检测/噪声：**内存模式（`file_mode=0`）**下 Roslyn 在进程内 `Emit` 并加载，通常不产生新编译子进程（无 `csc.exe` Sysmon 1）也不产生指向程序集的临时 DLL Sysmon 11；**文件模式**或旧 CodeDOM 路径在目标/Temp 目录产生 DLL 文件创建（Sysmon 11）；首次使用 `Add-Type` 时进程可能新加载 `Microsoft.CodeAnalysis*.dll`（Sysmon 7 支撑性线索）；伴随 .NET ETW Loader/JIT 事件。

### 8. 类型定位、参数转换与静态方法反射调用

本段把 `-PassThru` 的输出转换成一次具体调用：`Resolve-LabType` 优先按 `FullName`、其次按短名 `Name` 在 `Type` 数组里找 `<TYPE_NAME>`；`ConvertFrom-ArgsRaw` 把 `<ARGS>` 解析成扁平标量参数序列（JSON 数组逐项展开、空串为空参、普通文本作单参数）；`Invoke-LabMethod` 只挑 `Public,Static` 且形参数相等的 `MethodInfo` 并调用 `$method.Invoke($null, $argList)`，捕获并解包 `TargetInvocationException` 与参数类型不匹配异常。

```powershell
# AddTypeLab.ps1 第 8/10 段：类型定位、参数转换与静态方法反射调用

# Resolve-LabType：在 -PassThru 返回的 Type 集合中定位目标类型。
# 输入：Types 为 Type 对象数组，TypeName 为期望的完整名或短名；输出：唯一匹配的 [type]。
# 失败分支：未找到抛 E_NOT_FOUND(1)；短名匹配到多个类型抛 E_VERIFY(3) 并提示改用 FullName。
function Resolve-LabType {
    param([object[]]$Types, [string]$TypeName)
    # 第一轮优先按命名空间限定的 FullName 精确匹配，避免同名不同命名空间冲突。
    $cand = @($Types | Where-Object { $_ -is [type] -and $_.FullName -eq $TypeName })
    # 第一轮为空再退到短名 Name；FullName 大小写按 .NET 字符串默认大小写敏感比较（-eq 在 PS 中不敏感）。
    if ($cand.Count -eq 0) {
        $cand = @($Types | Where-Object { $_ -is [type] -and $_.Name -eq $TypeName })
    }
    if ($cand.Count -eq 0) {
        Throw-LabError -Code 1 -ShortCode 'E_NOT_FOUND' -Detail 'requested type not found in Add-Type output'
    }
    if ($cand.Count -gt 1) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'type name is ambiguous; use namespace-qualified type name'
    }
    $t = $cand[0]
    Write-LabLog -Level INFO -Event 'type.resolved' -Rc 0 -Msg ('resolved type ' + $t.FullName)
    return $t
}

# ConvertFrom-ArgsRaw：把配置中的 ArgsRaw 文本转换为供 Invoke 的位置参数序列。
# 规则：空串 -> 0 个参数；以 [ 开头 -> JSON 数组（元素须为非 null 标量）；其余 -> 1 个字符串参数。
# 输出通过逐项 Write-Output 发送（空数组自然不发项），由调用方用 [object[]]@(...) 收成 object[]。
# 失败分支：JSON 数组语法错误、非数组 JSON、含嵌套对象/数组或 null 元素抛 E_ARG/E_VERIFY。
function ConvertFrom-ArgsRaw {
    param([string]$ArgsRaw)
    $t = ''
    if ($null -ne $ArgsRaw) { $t = $ArgsRaw.Trim() }
    # 空字符串代表无参静态方法：不输出任何元素。
    if ($t.Length -eq 0) { return }

    if ($t.StartsWith('[')) {
        # 以 [ 开头按 JSON 数组处理；@() 保证解析单元素数组时不被管道展开成标量。
        try {
            $items = @($t | ConvertFrom-Json -ErrorAction Stop)
        } catch {
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'args JSON array syntax invalid'
        }
        # 若用户传了类似 ["x"] 以外的合法非数组（本分支以 [ 开头，ConvertFrom-Json 返回数组），逐项校验元素类型。
        foreach ($item in $items) {
            if ($null -eq $item) {
                Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'args array elements must not be null (unsupported positional null)'
            }
            # 嵌套对象/数组不能直接按形参位置传给简单教学入口，提前报清晰参数错误。
            if ($item -is [pscustomobject] -or $item -is [System.Collections.IDictionary] -or $item -is [System.Array]) {
                Throw-LabError -Code 1 -ShortCode 'E_ARG' -Detail 'args array elements must be scalar strings, numbers or booleans'
            }
            # 逐项写出；PowerShell 管道把字符串视为标量，不会把单个字符串再拆成字符数组。
            Write-Output $item
        }
        return
    }

    # 非 JSON 数组文本直接作为单个字符串实参（例如 --args hello 等价于 ["hello"]）。
    Write-Output ([string]$ArgsRaw)
}

# Invoke-LabMethod：解析公开静态方法并执行反射调用。
# 输入：TypeObj 目标类型、Config（取方法名）、ArgList 为 object[] 参数数组；输出：目标方法返回值（可能为 $null）。
# 失败分支：无匹配静态方法 E_NOT_FOUND(1)；重载候选多于一个 E_VERIFY(3)；参数类型不匹配 E_VERIFY(3)；
#           目标方法内部异常解包 TargetInvocationException 后归 E_INTERNAL(2)。
function Invoke-LabMethod {
    param(
        [type]$TypeObj,
        [pscustomobject]$Config,
        [object[]]$ArgList
    )
    # 只搜索 Public,Static（清单行约定静态入口），按名称与形参个数过滤，避免 GetMethod(name) 遇重载抛 AmbiguousMatchException。
    $flags = [System.Reflection.BindingFlags]'Public,Static'
    $candidates = @($TypeObj.GetMethods($flags) | Where-Object {
        $_.Name -eq $Config.MethodName -and $_.GetParameters().Count -eq $ArgList.Count
    })
    if ($candidates.Count -eq 0) {
        Throw-LabError -Code 1 -ShortCode 'E_NOT_FOUND' -Detail 'no public static method matches method name and parameter count'
    }
    if ($candidates.Count -gt 1) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'multiple static overloads match parameter count; simplify signature in demo source'
    }
    $method = $candidates[0]

    # 静态方法 obj 参数传 $null；ArgList 已在调用方固定为 [object[]]，避免 PowerShell 单参数展开歧义。
    $result = $null
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $result = $method.Invoke($null, $ArgList)
    } catch {
        # 在异常链中找到 TargetInvocationException 并取其 InnerException 作为真实业务异常；找不到则用外层异常类型。
        $cur = $_.Exception
        $targ = $null
        $guard = 0
        while ($null -ne $cur -and $guard -lt 8) {
            if ($cur -is [System.Reflection.TargetInvocationException]) { $targ = $cur; break }
            $cur = $cur.InnerException
            $guard++
        }
        if ($null -ne $targ -and $null -ne $targ.InnerException) {
            Throw-LabError -Code 2 -ShortCode 'E_INTERNAL' -Detail ('target method threw ' + $targ.InnerException.GetType().FullName)
        }
        if ($_.Exception -is [System.ArgumentException] -or $_.Exception.ToString() -match 'ArgumentException') {
            # 反射封送层无法把实参转换为形参类型时抛 ArgumentException，归为参数校验失败 E_VERIFY(3)。
            Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'argument type mismatch for target method parameters'
        }
        Throw-LabError -Code 2 -ShortCode 'E_INTERNAL' -Detail ('reflection invoke failed: ' + $_.Exception.GetType().Name)
    } finally {
        $sw.Stop()
    }

    # 成功日志只记调用目标名与返回文本长度，不记录返回值正文（脱敏），返回正文交由主流程输出到 stdout。
    $retText = ''
    if ($null -ne $result) { $retText = [string]$result }
    $retBytes = $retText.Length
    try { $retBytes = [System.Text.Encoding]::UTF8.GetByteCount($retText) } catch { }
    Write-LabLog -Level INFO -Event 'method.invoked' -Rc 0 -Msg ('invoked static ' + $TypeObj.FullName + '.' + $Config.MethodName) -Bytes $retBytes -DurationMs ([long]$sw.ElapsedMilliseconds)
    return $result
}
```
条件：见卡头前提；目标方法必须是已编译类型上的 `public static` 方法，参数个数与 `<ARGS>` 解析后的个数一致、类型可转换（字符串与基本数值由运行时转换）；实例方法不在本卡调用范围。
检测/噪声：反射调用本身不产生新的 PowerShell 脚本块（4104 只记录 PowerShell 脚本文本而非 .NET 反射调用细节）；PowerShell 7.3+ 会把 .NET 方法调用内容送 AMSI；目标静态方法首次执行触发 JIT，在 `Microsoft-Windows-DotNETRuntime` 产生方法 JIT 事件；若方法内部自行写文件或开进程则另产生对应 Sysmon 事件（本卡样例源不做这些动作）。

### 9. 只读自检与标准命令预览

本段实现 `Get-CanonicalOneLinerPreview`（用合并后的源路径拼出清单行标准 `Add-Type` 命令文本，仅供打印对照，从不执行）与 `Invoke-SelfTest`（只读预检主函数）。自检核对平台为 Windows、语言模式为 `FullLanguage`、源文件可读且静态标记齐全、临时目录路径存在；发现 `LanguageMode` 不是 `FullLanguage` 时直接返回退出码 4（`E_PERM`），**这样防守方可以在不改系统策略的前提下验证 CLM 环境会阻断 `Add-Type` 链**。

```powershell
# AddTypeLab.ps1 第 9/10 段：只读自检与标准命令预览

# Get-CanonicalOneLinerPreview：生成清单行给出的 Add-Type 单行命令文本供操作者参考。
# 输入：CsFile 为合并后的源文件路径；输出：单行命令字符串（不执行、不写文件）。
function Get-CanonicalOneLinerPreview {
    param([string]$CsFile)
    # 路径两侧不额外加引号以保持清单行原样形状；路径含空格时操作者自行加引号，或直接用本脚本调用。
    return 'Add-Type -TypeDefinition (Get-Content ' + $CsFile + ' -Raw) -Language CSharp -ReferencedAssemblies System.dll -PassThru'
}

# Invoke-SelfTest：执行只读预检；绝不调用 Add-Type、Assembly.Load 或方法反射 Invoke。
# 输入：Config 运行配置与 EnvProfile 环境画像；输出：[pscustomobject] 自检摘要指标供 stdout 展示。
# 失败分支：非 Windows 平台 E_VERIFY(3)；语言模式非 FullLanguage E_PERM(4)；源标记缺失 E_VERIFY(3)；文件读取错误由下层抛出。
function Invoke-SelfTest {
    param([pscustomobject]$Config, [pscustomobject]$EnvProfile)
    # 标记预检开始；自检不写任何临时文件，也不触发 Roslyn 编译。
    Write-LabLog -Level INFO -Event 'selftest.begin' -Rc 0 -Msg ('selftest begin: ps=' + $EnvProfile.PsVersion + ' lang_mode=' + $EnvProfile.LanguageMode)

    # 平台核对：本卡针对 Windows 10/11 x64；非 Windows 环境直接拒绝以免给出误导性“预检通过”。
    if ($EnvProfile.Platform -ne 'Win32NT') {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'selftest requires Windows platform'
    }
    # 语言模式核对：CLM/NoLanguage 下 Add-Type 会在 BeginProcessing 被拦（或执行器自身在 CLM 受限），如实报 E_PERM(4)。
    if ($EnvProfile.LanguageMode -ne 'FullLanguage') {
        Throw-LabError -Code 4 -ShortCode 'E_PERM' -Detail ('session LanguageMode is ' + $EnvProfile.LanguageMode + '; Add-Type blocked under language mode policy')
    }

    # 读取并静态检查源文件；Read-CsSource 已处理缺失/权限/空源/超长分支，Get-SourcePreflight 写 preflight.checked。
    $src = Read-CsSource -CsFile $Config.CsFile
    $pre = Get-SourcePreflight -Source $src -Config $Config
    if (-not ($pre.HasType -and $pre.HasMethod)) {
        Throw-LabError -Code 3 -ShortCode 'E_VERIFY' -Detail 'selftest heuristic check could not find expected type/method tokens in source'
    }

    # 临时目录路径存在性只做 Test-Path 只读判断；不创建、不删除任何文件。
    if (-not $EnvProfile.TempPathExists) {
        # 临时目录不可用时文件模式与旧 CodeDOM 编译都可能失败，借 preflight.checked 记 WARN 级补充信息。
        Write-LabLog -Level WARN -Event 'preflight.checked' -Rc 0 -Msg 'TEMP directory path does not exist; legacy temp DLL branch would fail'
    }

    # 汇总自检结论写 selftest.ok；refs_gap_expected 提示 system-only 与 SMA 引用冲突是否会在正式编译时触发。
    $refsGapExpected = ($Config.RefsMode -eq 'system-only' -and $pre.UsesSma)
    Write-LabLog -Level INFO -Event 'selftest.ok' -Rc 0 -Msg ('selftest ok (read-only): type=' + $Config.TypeName + ' method=' + $Config.MethodName + ' sha8=' + $pre.Sha8 + ' refs_gap_expected=' + [int]$refsGapExpected) -Bytes $pre.SourceBytes

    return [pscustomobject]@{
        SourceBytes     = $pre.SourceBytes
        Sha8            = $pre.Sha8
        RoslynPresent   = $EnvProfile.RoslynPresent
        RefsGapExpected = [bool]$refsGapExpected
    }
}
```
条件：见卡头前提；自检仅使用核心 cmdlet（`Get-Content`、`Test-Path`、`Get-ExecutionPolicy`）与简单字符串运算，默认配置路径 `./cskf.json` 与源文件 `./demo.cs` 位于隔离目录。
检测/噪声：自检只产生源文件读取（文件审计层面）与自产 JSONL 日志（`selftest.begin`、`selftest.ok` 等）；**不产生编译、程序集加载、临时 DLL 创建或方法 JIT 事件**，因此自检本身不能用来验证 Sysmon 11/7 链，只用于验证环境前提与日志通道是否就绪。

### 10. 主流程串联、统一异常解包与退出码

本段是最后一段：`Invoke-Main` 依次串起参数解析、配置合并、环境画像、`--selftest` 分支或正式编译调用分支（读取源 → 静态预检 → 引用规划 → `Invoke-AddTypeCompile` → `Resolve-LabType` → `ConvertFrom-ArgsRaw` → `Invoke-LabMethod`），把所有受控异常沿 `InnerException` 链解包映射为 D02 退出码并写唯一一条 `fatal` JSONL。脚本末尾的调用块区分点源与非点源运行：非点源（推荐 `powershell.exe -File` 子进程）用 `exit` 回传退出码；被点源（`.`）调用时不退出宿主会话，只写 `$global:LASTEXITCODE`。

```powershell
# AddTypeLab.ps1 第 10/10 段：主流程串联、统一异常解包与退出码

# Invoke-Main：执行器主入口逻辑；捕获一切异常并转成整数退出码返回，不向上抛未处理异常。
# 输入：[string[]]$Tokens（脚本顶层 $args）；输出：整数退出码 0/1/2/3/4。
# 失败分支：受控异常读取 Exception.Data 中的 cskf_rc/cskf_short；未预期异常兜底 E_INTERNAL(2)。
function Invoke-Main {
    param([string[]]$Tokens)
    try {
        # 第 1 步：解析命令行；--help 直接输出用法返回 0（不读配置、不碰源文件）。
        $opt = Read-CliOptions -Tokens $Tokens
        if ($opt.Help) {
            [Console]::Out.WriteLine((Get-UsageText))
            return 0
        }

        # 第 2 步：四层合并与校验配置，采集只读环境画像（语言模式、策略列表、Roslyn 文件标记）。
        $cfg = Get-MergedConfig -Opt $opt
        $envProfile = Get-EnvironmentProfile

        # 第 3 步：只读自检分支——通过检查即打印固定成功行并退出 0，绝不进入 Add-Type。
        if ($cfg.SelfTest) {
            $s = Invoke-SelfTest -Config $cfg -EnvProfile $envProfile
            [Console]::Out.WriteLine(('selftest: ps=' + $envProfile.PsVersion + ' lang_mode=' + $envProfile.LanguageMode + ' cs_file_bytes=' + $s.SourceBytes + ' sha8=' + $s.Sha8 + ' refs_mode=' + $cfg.RefsMode + ' refs_gap_expected=' + [int]$s.RefsGapExpected))
            [Console]::Out.WriteLine('add-type self-test ok (read-only, no compilation)')
            return 0
        }

        # 第 4 步（正式编译链，仅隔离靶场）：读源 -> 预检 -> 引用计划 -> Add-Type 编译。
        $src = Read-CsSource -CsFile $cfg.CsFile
        $pre = Get-SourcePreflight -Source $src -Config $cfg
        $plan = Get-ReferencePlan -Config $cfg
        # @( ... ) 收拢管道输出，保证 $types 恒为平坦 Type 对象数组（单类型与多类型一致处理）。
        $types = @(Invoke-AddTypeCompile -Source $src -SourceBytes $pre.SourceBytes -Config $cfg -RefPlan $plan)

        # 第 5 步：在返回类型中定位配置指定的类型名，把配置实参转成 object[] 后调用公开静态入口。
        $typeObj = Resolve-LabType -Types $types -TypeName $cfg.TypeName
        $argList = [object[]]@(ConvertFrom-ArgsRaw -ArgsRaw $cfg.ArgsRaw)
        $result = Invoke-LabMethod -TypeObj $typeObj -Config $cfg -ArgList $argList

        # 第 6 步：向 stdout 写 3 行人类可读摘要；返回值转字符串并截断到 200 字符防控制台刷屏。
        $outText = '<null>'
        if ($null -ne $result) {
            $outText = [string]$result
            if ($outText.Length -gt 200) { $outText = $outText.Substring(0, 200) }
        }
        [Console]::Out.WriteLine(('add-type run: ps=' + $envProfile.PsVersion + ' lang_mode=' + $envProfile.LanguageMode + ' refs_mode=' + $cfg.RefsMode + ' type=' + $typeObj.FullName + ' method=' + $cfg.MethodName + ' arg_count=' + $argList.Count))
        [Console]::Out.WriteLine(('canonical reference: ' + (Get-CanonicalOneLinerPreview -CsFile $cfg.CsFile)))
        [Console]::Out.WriteLine(('invoke result: ' + $outText))
        return 0
    } catch {
        # 逐层沿 InnerException 链找带 cskf_rc 的受控异常；PowerShell 的 throw 可能外包一层 RuntimeException。
        $code = 2
        $short = 'E_INTERNAL'
        $detail = $_.Exception.GetType().Name
        $cur = $_.Exception
        $depth = 0
        while ($null -ne $cur -and $depth -lt 10) {
            if ($null -ne $cur.Data -and $cur.Data.Contains('cskf_rc')) {
                $code = [int]$cur.Data['cskf_rc']
                $short = [string]$cur.Data['cskf_short']
                # cskf Detail 全部由本脚本 Throw-LabError 精心写入，不含 C# 源码行或原始配置内容。
                $detail = $cur.Message
                break
            }
            $cur = $cur.InnerException
            $depth++
        }
        # 兜底未受控异常只记类型名；fatal 写 stderr JSONL，不再往 stdout 写伪成功行。
        Write-LabLog -Level ERROR -Event 'fatal' -Rc $code -Msg 'run aborted' -Err ($short + ': ' + $detail)
        return $code
    }
}

# 顶层执行：脚本不设 param() 块，所有原始令牌经 $args 传入 Invoke-Main。
$cskfExitCode = Invoke-Main -Tokens @($args)

# 退出码交付：用 -File 启动独立子进程时 exit 退出该子进程并回传退出码；
# 若在交互会话内用 & 调用，非点源分支也会执行 exit 并关闭宿主（故本卡统一推荐 -File 子进程运行）；
# 被点源（. .\AddTypeLab.ps1）执行时改为仅写 $global:LASTEXITCODE 并返回，不关闭宿主。
if ($MyInvocation.InvocationName -eq '.') {
    $global:LASTEXITCODE = $cskfExitCode
} else {
    exit $cskfExitCode
}
```
条件：见卡头前提；正式编译分支必须在隔离靶场以 FullLanguage 且允许加载脚本的执行策略运行；推荐始终用 `powershell.exe -NoProfile -File .\AddTypeLab.ps1 ...` 或 `pwsh -File ...` 起独立子进程，避免在非点源 `& .\AddTypeLab.ps1` 调用时 `exit` 关闭当前交互终端。
检测/噪声：本段决定进程退出码（Sysmon 5 ProcessTerminate 记进程退出但不含退出码字段；开启“审核进程终止”后的安全事件 4689 才带 Exit Status 退出码）；`fatal` 仅在异常到达本脚本 catch 时写出——若外层 PowerShell 脚本块在编译前就被 AMSI 拦截或执行策略拒绝加载 `.ps1`，脚本根本不会运行到 `Invoke-Main`，因此不会有本程序自产 `fatal` 日志，只能靠 4104/AMSI/策略日志观察。

## 预期行为与失败分支

**正常链路（Roslyn 默认内存模式，清单行去掉显式 `-ReferencedAssemblies` 或源不依赖 S.M.A. 时）**：`powershell.exe`（或 `pwsh`）启动，加载 CLR（PS 5.1 加载 `clr.dll`、PS 7 加载 `coreclr.dll`）与 PowerShell 引擎 → 执行策略允许脚本块/文件运行 → 引擎在脚本块编译前把脚本块文本送 AMSI（Windows 10+ 的 PS 5.1+）→ 4104 按策略记录脚本块文本（若开启 ScriptBlock Logging）→ `Get-Content <CS_FILE> -Raw` 把完整 C# 文本读入字符串 → `Add-Type -TypeDefinition ... -Language CSharp -ReferencedAssemblies System.dll -PassThru` 在**当前 PowerShell 进程内**调用 Roslyn `CSharpCompilation.Create` 与 `Emit`（不生成 `csc.exe` 子进程）→ 内存模式把程序集从内存流加载进默认加载上下文（PS 7 为 `AssemblyLoadContext.Default.LoadFromStream`）并缓存源码哈希与类型 → `-PassThru` 返回非编译器生成的 `Type` 对象 → 按 `<TYPE_NAME>` 取 `Type`、按 `<METHOD_NAME>` 取公开静态 `MethodInfo` → `Invoke($null, <ARGS数组>)` 触发首次 JIT 并执行 → 返回结果写 stdout，脚本退出 0。程序集驻留于当前进程默认上下文直至进程结束，不可单独卸载。

**清单行原样带 `-ReferencedAssemblies System.dll` 时**：只有当 C# 源不引用 `System.Management.Automation` 命名空间且所需类型都能从 `System.dll`（以及自动加入的 `object`/`SecureString` 引用）解析时才成功；一旦源用到 `PSObject`/`Cmdlet` 等宿主类型，显式引用集不含 `System.Management.Automation.dll`，Roslyn 报 `CS0246`/`CS0234`/`CS0012` 并出现 `Add-Type : Cannot add type. Compilation errors occurred.`（或 `SOURCE_CODE_ERROR` 先行被 `-ErrorAction Stop` 提升），不产生可调用的新类型。

`AddTypeLab.ps1` 在默认 `cskf.json`（`refs_mode` 未配置走 `default`）与配套 `demo.cs` 下的预期 `stdout`（静态推导，本卡未实机运行）：

```text
add-type run: ps=5.1.19041.1 lang_mode=FullLanguage refs_mode=default type=CskfLab.DemoEntry method=EchoLength arg_count=1
canonical reference: Add-Type -TypeDefinition (Get-Content ./demo.cs -Raw) -Language CSharp -ReferencedAssemblies System.dll -PassThru
invoke result: CSKF-LAB-ADDTYPE:10:lab-marker
```
（第一行 `ps=` 随实际 PowerShell 版本变化，`lab-marker` 长度为 10，故第三行末段为 `10:lab-marker`；自检模式最后一行固定为 `add-type self-test ok (read-only, no compilation)`。）

| 场景 | 预期行为或失败结果 | 依据与退出码（本脚本） |
| --- | --- | --- |
| 默认内存编译成功，C# 仅依赖默认引用 | `MemoryStream` 发射 PE → 内存流加载进默认上下文 → 缓存类型/程序集 → `-PassThru` 输出用户 `Type`；**无程序集 DLL 落盘**，退出 0 | `AddType.cs` L660、L1059–L1074、L1181–L1200；本脚本 rc 0（`E_OK`） |
| `refs_mode=default` 且源用到 `PSObject` 等 S.M.A. 类型 | 默认引用集已额外加入 `System.Management.Automation.dll`（`AddType.cs` L712–L713），正常编译成功；若省略它并手传 `-ReferencedAssemblies` 且未列 S.M.A. 才走失败行 | `AddType.cs` L700–L716、L878–L906 |
| `--refs-mode system-only`（`-ReferencedAssemblies System.dll`）且源用到 S.M.A. | 显式引用集替换默认集，只有 `object`/`SecureString` 自动引用加 `System.dll`；Roslyn 报 `CS0246`/`CS0234`/`CS0012`，抛 `Cannot add type` / `SOURCE_CODE_ERROR` / `COMPILER_ERRORS`；不加载程序集 | `AddType.cs` L878–L906、L1225–L1288；本脚本预检先写 `preflight.refs_gap` WARN，编译失败 rc 3（`E_VERIFY`）；原生交互命令在控制台打印 `Add-Type : Cannot add type. ...` |
| C# 语法错误或类型名与方法体拼写错误 | 解析/Emit 诊断含对应 `CS` 编号；`-ErrorAction Stop` 下首条 `WriteError` 即终止（FQID `SOURCE_CODE_ERROR`），否则末尾终止错误 FQID `COMPILER_ERRORS` | `AddType.cs` L1225–L1288；本脚本 rc 3（`E_VERIFY`） |
| 同一会话再次执行**完全相同的源** | `IsSourceCodeUpdated` 命中 `s_sourceAssemblyCache` 哈希 → 不重新编译，写 Verbose `AlreadyCompiledandLoaded` 并直接 `WriteTypes` 返回类型 | `AddType.cs` L976–L992、L1059–L1074 |
| 同一会话改源码但保留**同名类型全名** | `CheckDuplicateTypes` 检出重名，写 `TYPE_ALREADY_EXISTS` 并报错终止；不会干净地替换进程里已加载的类型 | `AddType.cs` L1099 起、`CheckDuplicateTypes`；本脚本 rc 3（`E_VERIFY`），重开进程再测 |
| `--refs-mode explicit` 引用名/路径写错 | `ResolveAssemblyName` 在 ref、framework、已加载程序集、当前目录都找不到，抛 `ErrorLoadingAssembly` 终止错误 | `AddType.cs` L756–L851；本脚本 rc 1（`E_ARG`） |
| 指定 `--output-assembly` 不带 `-PassThru`（对照原生命令） | 原生 `Add-Type -OutputAssembly x.dll` 无 `-PassThru` 走快捷分支只编译写文件不加载；本脚本固定带 `-PassThru`，因此指定 `--output-assembly` 时既写盘又 `Assembly.LoadFrom` | `AddType.cs` L1053–L1056、L1204–L1221 |
| `--output-assembly` 目标文件已存在 | `FileMode.CreateNew` 抛 `IOException`，不覆盖旧文件；若 `-ErrorAction Stop` 触发则直接失败 | `AddType.cs` L1206；本脚本 rc 3（`E_VERIFY`） |
| 会话处于 `ConstrainedLanguage`（或 `NoLanguage` 且 WDAC Enforce），非 Audit | `Add-Type` 在 `BeginProcessing` 抛终止错误 `PSNotSupportedException`，FQID `CannotDefineNewType`，类别 `PermissionDenied`，并调用 `LogWDACAuditMessage`（`fqid` `AddTypeCmdletDisabled`），**编译不开始** | `AddType.cs` L555–L576；本脚本原生编译捕获后 rc 4（`E_PERM`）；`--selftest` 读模式非 FullLanguage 也直接 rc 4 |
| 同上但 WDAC 锁定策略为 **Audit** | `Add-Type` 不抛异常，只写 WDAC 审计消息后**继续编译**；若会话仍为 CLM，后续脚本反射调用可能受 CLM 约束 | `AddType.cs` L561–L577（条件 `!= Audit`）；需靶场策略审计核对 |
| 执行策略为 `Restricted` 但用交互命令敲 `Add-Type ...` | 交互式命令不加载 `.ps1` 文件，`Add-Type` 本身**不经过**执行策略文件检查，FullLanguage 下仍可执行；而 `-File .\AddTypeLab.ps1` 会被 `Restricted` 拒载脚本文件（通常报 `PSSecurityException`/`UnauthorizedAccess`），此时本脚本未运行、无自产 JSONL | `about_Execution_Policies.md`（执行策略只管脚本/配置加载）；`-ExecutionPolicy Bypass` 仅当前子进程有效 |
| 脚本块含恶意特征被 AMSI 提供程序报检出 | PowerShell 脚本块编译阶段 AMSI 检查抛 `ParseException`（`ScriptContainedMaliciousContent` 或 `ScriptHasAdminBlockedContent`），在执行语句前阻断；整个 `.ps1` 被拒时本脚本 catch 不执行，无自产 `fatal` 日志 | `CompiledScriptBlock.cs`（本地 `检测映射.md` 第 9–10、107 行）；若异常在脚本内部单语句被 try 捕获则由本脚本映射 rc 4（`E_PERM`） |
| `<TYPE_NAME>` 未在返回类型中 / `<METHOD_NAME>` 非公开静态或参数个数不符 / 返回类型重名歧义 | 编译与加载**已经完成**（类型已在进程内、ETW/JIT 遥测已发生），仅后续解析或反射步骤失败 | 本脚本类型/方法未找到 rc 1（`E_NOT_FOUND`），歧义与参数类型不符 rc 3（`E_VERIFY`） |
| 目标方法内部抛出异常 | 反射包成 `TargetInvocationException`，解包后真实异常类型写入 `fatal` JSONL `err`（不写消息正文） | 本脚本 rc 2（`E_INTERNAL`） |
| 旧 CodeDOM 临时编译后进程被 `Stop-Process -Force` 强杀 | `TempFileCollection` 正常清理不执行，`%TEMP%` 残留随机名临时 `.dll`（及可能的调试/编译中间文件）；可连同当时 Sysmon 11 记录与随机程序集名交叉取证 | CodeDOM `TempFileCollection` 机制（平台行为；具体扩展名以版本实测为准） |

## 对应检测观测

以下观测按证据等级标明：标 **[源码/文档核对]** 的来自库内已归档源码与官方文档；标 **[预期推理]** 的按机制推导、需在隔离靶场验证事件是否实际产生；本卡自身**未采集任何实机日志**。先确保靶机开启所需开关，否则事件不存在：

- 4104：启用“打开脚本块日志记录”（PowerShell 组策略）或注册表策略键。PS 5.1 策略键在 `HKLM\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging`（`EnableScriptBlockLogging`），PowerShell Core/7 在 `HKLM\Software\Policies\Microsoft\PowerShellCore\ScriptBlockLogging`（库内 `无文件执行与脚本引擎/机制与源码拆解.md` 引 `Utils.cs` 第 824、813 行已核对）。脚本块日志写入 **`Microsoft-Windows-PowerShell/Operational`**（`security-features.md` 第 40–42 行与 `检测映射.md` 第 25 行）；关于 PowerShell 7 的通道差异，库内 [托管代码执行：检测映射](../../../../检测响应/内存与执行环境/托管代码执行/检测映射.md) 第 47 行记录 5.1 走 `Microsoft-Windows-PowerShell/Operational`、7 走 `PowerShellCore/Operational`（ETW provider 与 Windows 事件日志通道的映射随版本/部署不同，动手前在靶机执行 `Get-WinEvent -ListLog *PowerShell*` 和 `Get-WinEvent -ListProvider *PowerShell*` 核对实际落点）。Sysmon 需开启 1（默认开）、11，7（**ImageLoad 默认关闭且高噪声**，库内 `Windows审计与Sysmon/机制与源码拆解.md` 已注明）。

1. **PowerShell 4104 脚本块日志（`ScriptBlockLogging`）** —— [源码/文档核对 + 预期推理]：
   - **能看到什么**：`ScriptBlockText`（4104 文本字段名通常显示为脚本块文本、`ScriptBlockId`、`MessageNumber`、`MessageTotal`、`Path` 等；字段标签随本地化不同，筛选按属性名）。超长文本被切分成多条 4104，共享同一 `ScriptBlockId`，用 `MessageNumber`/`MessageTotal` 重排拼接后再匹配，单条未拼全可能只截到 `Add-Type` 或只截到后半段 C#。
   - **含 `Add-Type -TypeDefinition` 与 C# 源的两种情形**（重要易错点）：4104 记录的是 **PowerShell 脚本块的 AST 源文本**（`CompiledScriptBlock.cs` `LogScriptBlockCreation` 附近，`scriptBlock.Ast.Extent.Text`），**不会展开变量值**。当 C# 以 here-string 或字符串字面量内嵌在脚本块/`-Command` 里时，同一 `ScriptBlockId` 的多段 4104 同时包含 `Add-Type -TypeDefinition` 与 C# 关键字（`class`、`public static`、方法名等）；当写成 `$src = Get-Content <CS_FILE> -Raw; Add-Type -TypeDefinition $src ...` 或本卡 `-File` 执行器时，4104 记录的是**执行器脚本或调用命令的源码行**——含 `Add-Type`（本卡代码里是 `Add-Type @addParams` 脚本块调用，一行式内联命令则直接是 `Add-Type -TypeDefinition`）与文件路径变量名，**C# 文件内容本身不会自动出现在 4104 中**，须结合路径与文件侧记录关联。
   - **参数特征组合**：拼接后的文本同时含 `Add-Type`（或短别名）与 `-TypeDefinition`/`-MemberDefinition`/`TypeDefinition` 参数名；再叠加 `-ReferencedAssemblies`、`System.Management.Automation`、`DllImport`、`Get-Content`、`-PassThru`、`Invoke(` 提升权重。别名、大小写、参数缩写（`-TypeDef`）与反引号/拼接混淆会使精确字符串匹配漏报，规则方向应以分词/去混淆后匹配为佳（`托管代码执行/检测映射.md` 第 78–81 行给出 `ps_script` 类别与 `Add-Type` + 参数关键词的方向，噪声含运维脚本、模块与安装程序）。
   - **内部可疑哈希与开关盲区**：`CompiledScriptBlock.cs` `SuspiciousContentChecker` 哈希表含 `Add-Type`（`3012981990`）并会置 `HasSuspiciousContent`，但源码 `LogScriptBlockCreation` 明确在 `EnableScriptBlockLogging == false` 时设 `SkipLogging = true` 返回——显式关闭脚本块日志时该强制记录路径也被跳过（`无文件执行与脚本引擎/检测映射.md` 第 25、35 行）。4104 未出现不能证明未执行 `Add-Type`。
   - **4103 模块日志（补充）**：开启 Module Logging 时，`Microsoft-Windows-PowerShell/Operational` 的 4103（或对应 Operational 通道模块日志）记录命令调用与参数绑定；默认不开且量较大（`检测映射.md` 第 26 行）。

2. **PowerShell 事件 400 引擎状态（与 403/600）** —— [文档核对与平台通用知识；字段名按本机核对]：
   - 经典日志通道 **`Windows PowerShell`**（Provider `PowerShell`）记录引擎生命周期：事件 **400** 典型消息为 `Engine state is changed from None to Available.`，事件 403 为引擎状态转停止，事件 600 为提供程序启动。事件 400 详情里的 `HostApplication`（宿主应用字段）通常带有启动 `powershell.exe` 的完整命令行（含 `-Command`、`Add-Type`、`-File`、`-ExecutionPolicy Bypass`、`-enc` 等启动参数），可在 Sysmon 1/4688 未开或父进程命令行被隐藏时辅助还原启动方式。
   - 盲区：400 只在**引擎启动**时产生一次——攻击者若已在长期运行的 `powershell.exe`（如自动化宿主、WinRM 会话、Office 宏拉起的常驻 shell）里执行 `Add-Type`，不会再产生新的 400；引擎内后续执行多少 C# 编译都与 400 无关。PowerShell 7 的引擎与 Operational 记录走 PowerShell Core 对应提供程序/通道（如 `PowerShellCore/Operational`），具体以本机 `Get-WinEvent -ListLog` 核对为准。

3. **Sysmon 11（FileCreate）编译期临时 DLL / 输出 DLL** —— [源码依据 + 预期推理，按分支区分]：
   - **何时会出现清单行预期的临时 DLL 创建**：① 旧 CodeDOM `CSharpCodeProvider.CompileAssemblyFromSource`（`GenerateInMemory=false`）在 `%TEMP%` 创建随机名 `.dll` 及编译临时文件，`Image` 通常为 `powershell.exe`（外部 `csc.exe` 编译时写文件进程可能是 `csc.exe`），`TargetFilename` 位于用户 `AppData\Local\Temp`；正常退出后由 `TempFileCollection` 清理——若 Sysmon 配置包含删除事件，还能看到随后 Sysmon 23（FileDelete 归档）/26（FileDelete 仅记录）或由 EDR 记录的文件删除。② 现代 Roslyn 显式 `-OutputAssembly` 文件分支用 `FileMode.CreateNew` 创建指定路径 DLL（`AddType.cs` L1206），必然产生一条指向该目标路径的 Sysmon 11；强杀残留的 CodeDOM 临时 DLL 则不会随之删除。
   - **默认 Roslyn 内存模式预期**不出现**程序集 DLL 的 Sysmon 11**：`Add-Type` 默认 `InMemory=true`，`MemoryStream` 在内存中 `Emit` 后 `LoadFromStream`（`AddType.cs` L1181–L1202；`托管代码执行/检测映射.md` 第 41 行明确记录“内存模式（默认）无此事件”）。因此“没看到 Sysmon 11 临时 DLL”**不能否定** `Add-Type` 已执行——这是本卡最重要的误报/漏报分界。
   - 关联字段：`Image`（`powershell.exe`/`pwsh.exe`）、`TargetFilename`（Temp 或 `--output-assembly` 路径）、`CreationUtcTime`、`ProcessId`、`Hashes`；可在有文件残留时用 PE/CLR 头（`MZ`、`BSJB` 元数据签名，见 `托管代码执行/检测映射.md` 第 90 行）与随机程序集名（ETW）做交叉印证，而不要只凭 `.dll` 扩展名。

4. **Sysmon 7（ImageLoad）与 .NET ETW 程序集/JIT 加载** —— [预期推理 + 归档源码事实]：
   - **Sysmon 7 能看到与看不到的**：Sysmon 7 默认关闭且噪声高；它对**文件映射到 OS 加载器的映像**记录 `ImageLoaded`、`Image`（宿主进程）、`Signed`/`SignatureStatus`/`Company` 等。清单行的“Sysmon 7 随后加载”在文件型 DLL 经 `LoadLibrary` 映射时有对应形态；对 `Add-Type` 还要注意三条已核对边界：
     1. `LoadFromStream` / `Assembly.Load(byte[])` 这类**内存加载的程序集**在 CLR 内部构造映像，不经过 OS `LoadLibrary` 文件映像路径，预期**不产生指向该程序集的 Sysmon 7**（[托管代码执行：检测映射](../../../../检测响应/内存与执行环境/托管代码执行/检测映射.md) 第 39 行；[T1620 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 也指出内存映射代码无对应 Sysmon 7 `LoadImage`）。`LoadFrom` 磁盘 DLL 是否触发 Sysmon 7、以何路径记录，库内同样标注**需实测、未验证**。
     2. 首次执行 `Add-Type` 时，`powershell.exe`/`pwsh.exe` 往往新加载 `Microsoft.CodeAnalysis.CSharp.dll`、`Microsoft.CodeAnalysis.dll`、`System.Reflection.Metadata.dll` 以及 CLR（`clr.dll`/`coreclr.dll`）——这些位于 `$PSHOME` 且通常已有签名的 DLL 在 Sysmon 7 中**可能出现**，是“进程首次启用 Roslyn 编译能力”的**支撑性线索**，不是执行了哪段 C# 的证据（`托管代码执行/检测映射.md` 第 38、42 行）。
     3. 没有新进程、没有 DLL 文件写入也没有 Sysmon 7，也可能已经发生 `Add-Type` 编译与调用，应转向 .NET ETW 补盲。
   - **.NET ETW（`Microsoft-Windows-DotNETRuntime`）**：provider GUID 为 `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`（库内 [DotNet反射加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/DotNet反射加载器.md) 第 8 条核对记录）。关注 `Loader` 关键字类别的 `AssemblyLoad`/`ModuleLoad`、`JIT` 类别的 `MethodJittingStarted` 方法名与 JIT 起始地址、`Exception` 与 `Rundown`（`托管代码执行/检测映射.md` 第 26–32 行）。内存模式 `Add-Type` 编译出的程序集名是 `PathType.GetRandomFileName()`（`AddType.cs` L1086），`LoadFromStream` 加载时模块路径字段通常为空或为内存标识（字段实际值未实测），随后入口 `<METHOD_NAME>` 首次调用会有对应类型全名的 JIT 事件——这是内存模式下比 Sysmon 7 更直接的遥测来源。具体事件号与关键字位值须按目标 .NET 版本用 `wevtutil gp Microsoft-Windows-DotNETRuntime` 或清单核对，本卡不写死未核对的数值（可参照 [ETW 拆解注释](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)）。

5. **Sysmon 1（ProcessCreate）与 Windows 安全 4688** —— [文档/来源报告]：
   - 关注字段：`Image`（`\powershell.exe`、`\pwsh.exe`）、`CommandLine`、`ParentImage`、`ParentCommandLine`、`User`、`Hashes`、`IntegrityLevel`。
   - 典型 `CommandLine` 形态：`powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Add-Type -TypeDefinition ..."`、`powershell.exe -enc <UTF-16LE Base64>`、`pwsh.exe -File .\AddTypeLab.ps1 --cs-file ...`、或交互宿主内嵌调用（交互输入在子进程命令行中看不到）。`-EncodedCommand` 需离线按 **UTF-16LE** 解码 Base64 再查 `Add-Type`（库内 `无文件执行与脚本引擎/检测映射.md` 第 29、34、87 行）。若走旧 CodeDOM 外部编译分支，还会看到子进程 `csc.exe`（其父进程为 `powershell.exe`，命令行含 `/target:library`、`/out:` 与 `%TEMP%` 路径）；Roslyn 进程内编译则**没有这个 `csc.exe` 子进程**——可以把“出现 `csc.exe`”与“只有 PowerShell 自身 + Roslyn DLL 加载”作为区分新旧编译链的辅助信号。
   - 盲区：4688 需开“审核进程创建”并勾选“在进程创建事件中包含命令行”；Sysmon 1 若已运行进程后续执行交互命令不会产生新事件；`-WindowStyle Hidden` 在窗口不可见时也只是命令行字符串特征之一，不能单独定性。

6. **AMSI 扫描编译输入与拦截证据** —— [文档核对 + 归档边界说明]：
   - **脚本块层 AMSI（已核对）**：Windows 10+ 的 PowerShell 5.1 起所有 script block 送 AMSI（`security-features.md` 第 53–55 行）。内嵌 here-string 的 C# 编译源随整块脚本块在**执行 `Add-Type` 之前**被扫；命中提供程序检测规则时抛 `ParseException`（`ScriptContainedMaliciousContent`/`ScriptHasAdminBlockedContent`）阻断执行。若整块 `.ps1` 或 `-Command` 被前置拦截，通常看不到后续编译加载与目标方法 JIT 事件，也看不到本脚本自产 `fatal`（因为脚本根本没跑）。关于被拦脚本块的 4104 是否在同阶段落盘，取决于 `LogScriptBlockCreation` 与 AMSI 检查的先后路径，本卡未实测时序，建议在靶场同时查 4104 与 AMSI/Defender 事件，不以其中一者单独下结论。
   - **`Add-Type` 字符串与 CLR 层的边界**：清单行“AMSI 扫描编译输入”若在靶场验证“源从 `<CS_FILE>` 经 `Get-Content` 读入变量”的场景，要区分外层 PowerShell 脚本块文本（只含 `Get-Content`/`Add-Type` 命令）与实际 C# 字符串内容是否单独送检——库内归档明确把后者标为**未核实**（`Add-Type-Roslyn-内存编译与加载注释.md` 第 139 行）。PowerShell 7.3+ 额外对 **.NET 方法调用**做 AMSI 数据提交（`security-features.md` 第 56–57 行），覆盖到反射方法调用阶段的输入；PS 5.1 不含这一 7.3 新增层。
   - **提供程序侧记录与误报/盲区**：AMSI 自身不保证写固定 Windows 日志。常见提供程序如 Microsoft Defender 时，可查 Defender Operational 日志 1116（检测到恶意软件）/1117（处置动作）与 EDR 自有的 AMSI 扫描记录；`Microsoft-Windows-AMSI` 相关 ETW/Operational 记录是否存在、字段与事件号取决于平台版本与配置，需在靶机核对（写卡时未实测核对事件号）。若 AMSI 未初始化或 `AmsiScanBuffer` 调用失败，`SecuritySupport.cs` 回退 `NOT_DETECTED`（`无文件执行与脚本引擎/检测映射.md` 第 107 行）——无 AMSI 告警不能作为放行证据。AMSI 也不扫描 CLR 内部已经编译好的 IL 与匿名 JIT 代码页。

7. **CLM / WDAC 拦截日志与错误事件** —— [源码核对]：
   - `Add-Type` 在 CLM 拒绝时 `ErrorCategory.PermissionDenied`、FQID `CannotDefineNewType`；控制台与脚本错误流出现该 FQID/短名。PowerShell 自身的 Operational/模块日志若开启，可在命令执行错误记录（如 4104 前后错误事件、4100/4103 等，具体事件号按通道清单核对）中见到调用失败上下文。
   - `Add-Type.cs` L571–L576 调用 `SystemPolicy.LogWDACAuditMessage`（标题 `AddTypeLogTitle`、消息 `AddTypeLogMessage`、FQID `AddTypeCmdletDisabled`）向系统写入 WDAC 审计/拦截消息；在 WDAC Audit 模式下这条消息是主要信号，因为命令本身没有被阻断而是继续编译。相关 CodeIntegrity/AppLocker 日志通道（如 `Microsoft-Windows-CodeIntegrity/Operational`、AppLocker 脚本相关通道）的事件号与启用状态须在靶机用 `Get-WinEvent -ListLog` 核对，本卡不写死未核实的事件号。

8. **规则方向示意（伪代码，未实测、非完整投产规则）**：

```yaml
# 方向 1：PowerShell 脚本块内联 Add-Type（依赖 4104，长文本须先按 ScriptBlockId 拼合）
title: Lab Direction - PowerShell Add-Type Compilation in Script Block
logsource:
  product: windows
  category: ps_script            # Sigma ps_script 类别；若通道映射为 Operational 日志可用对应 logsource 定义
detection:
  sel_cmd:
    ScriptBlockText|contains: 'Add-Type'
  sel_param:
    ScriptBlockText|contains:
      - '-TypeDefinition'
      - 'TypeDefinition'
  condition: sel_cmd and sel_param
level: medium
# 误报与漏报：运维/安装程序动态编译 C# helper 会命中；Get-Content 读入变量时 C# 源不在 4104 文本里；
# 参数缩写或别名会漏；规则名与投产字段名写卡时回填（未核对 SigmaHQ 现成同名规则是否入库）。

# 方向 2：临时目录 DLL 写入 + 同进程 PowerShell（Sysmon 11，仅覆盖落盘分支）
# 逻辑：Image endswith \powershell.exe 或 \pwsh.exe，TargetFilename startswith %TEMP% 展开后的用户临时目录前缀
#       且 endswith .dll，且 60 秒内同 ProcessGuid 出现 .NET ETW AssemblyLoad/JIT 或 4104 Add-Type 上下文。
```
规则字段参考库内 [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](<../../../../检测响应/Sigma规则/为 4688 PowerShell 筛选规则写清 Sigma 字段前提.md>) 对进程创建字段的讨论、以及 [无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 34–35 行和 [托管代码执行：检测映射](../../../../检测响应/内存与执行环境/托管代码执行/检测映射.md) 第 76–86 行。Sysmon 配置与事件 1/7/11 字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows审计与Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)。

9. **ATT&CK 对应技术与关联链**：
   - **T1059.001 — Command and Scripting Interpreter: PowerShell**（Execution 战术，<https://attack.mitre.org/techniques/T1059/001/>）：PowerShell 引擎加载并执行携带 `Add-Type` 的脚本块或 `-Command`/`-EncodedCommand`，是外层脚本解释器执行活动。库内归档原子测试说明见 `知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/atomic-red-team/atomics/T1059.001/`（本卡未逐行展开其载荷）。
   - **T1620 — Reflective Code Loading**（Defense Evasion 战术，<https://attack.mitre.org/techniques/T1620/>）：`Add-Type` 将 C# 源码编译为托管程序集并在当前进程内加载（内存模式 `LoadFromStream` / `Assembly.Load`），随后用反射 `MethodInfo.Invoke` 调用入口，避免生成独立 EXE 落盘执行；程序集驻留内存、不进入常规子进程可执行文件链条。库内对应笔记为 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)（其中 `Add-Type -MemberDefinition` 现场编译 P/Invoke 包装是另一常见形态），以及 [DotNet反射加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/DotNet反射加载器.md)（R-C2X-40，讲 `Assembly.Load(byte[])` 加载已有程序集，与本卡“现场从源码编译程序集”互为补充）。
   - **多源关联判据**：高置信结论建议用「同 `ProcessGuid`/PID 与时间窗」串联：`Sysmon 1`（`powershell.exe` 启动参数可疑）→ `4104`（`Add-Type` 脚本块）或 AMSI 扫描记录 → 有落盘时 `Sysmon 11` + 后续文件访问/删除或 `Temp` 残留，无落盘时 `.NET ETW` 随机程序集加载与 `<TYPE_NAME>.<METHOD_NAME>` 的 JIT 事件 → 之后目标代码本身的动作（网络连接 Sysmon 3、写文件、子进程等）。单独命中 `clr.dll` 加载、`Microsoft.CodeAnalysis.CSharp.dll` 加载或单次 `Add-Type` 都可能由正常软件开发和运维脚本引起。

## 清理与回滚

本卡编写过程未修改宿主机任何文件、环境变量、执行策略或系统配置，也未加载任何测试程序集。以下步骤用于在**隔离靶场虚拟机/一次性目录**实际运行后的清理；原则是先正常结束测试进程让加载器释放句柄并完成其自身的临时文件清理，再处理文件与环境残留。

- **已加载程序集与类型（无法单独卸载）**：`Add-Type` 加载进默认 AppDomain / 默认 `AssemblyLoadContext` 的程序集在进程生命周期内一直驻留（`AddType.cs` L662–L666 注释说明程序集不能卸载、源码缓存字典随进程增长；PS 5.1 的 .NET Framework AppDomain 也不经 `Add-Type` 卸载），同名不同源类型还会触发重复类型报错。完整回滚方式 = **正常退出运行测试的 `powershell.exe`/`pwsh.exe` 进程**，或在一次性虚拟机测试完成后**回滚快照**。不要试图在宿主业务进程里跑测试再“清理内存”。
- **执行策略与语言模式回滚**：
  - 用命令行参数启动子进程（`powershell.exe -ExecutionPolicy Bypass -File ...`）：参数只作用于该子进程，进程退出即完全失效，不写注册表（`about_PowerShell_exe.md` 已核对）；`Set-ExecutionPolicy -Scope Process` 同理随进程消失。
  - 若临时设置过 `$env:PSExecutionPolicyPreference`（进程环境变量）：在该会话执行 `Remove-Item Env:PSExecutionPolicyPreference -ErrorAction SilentlyContinue` 或直接关进程。
  - 若误执行了 `Set-ExecutionPolicy -Scope CurrentUser`（当前用户策略持久化到 HKCU，无需管理员）或 `-Scope LocalMachine`：用测试前保存的 `Get-ExecutionPolicy -List` 结果恢复，例如 `Set-ExecutionPolicy -ExecutionPolicy <原值> -Scope CurrentUser -Force`（恢复 `LocalMachine` 原值需管理员；若原值是策略未定义用 `-ExecutionPolicy Undefined`），再用 `Get-ExecutionPolicy -List` 逐项比对一致。不要为了跑通测试去关闭或删除 WDAC/AppLocker/CLM 策略；CLM 对照实验请放在专用一次性虚拟机/专用受限运行空间中做，结束后回滚该虚拟机快照。
- **临时目录与 `-OutputAssembly` 文件清理**：先让测试 PowerShell 进程正常退出（让 `TempFileCollection` 处理它登记的临时文件，并释放 `Assembly.LoadFrom` 对输出 DLL 的文件映射/句柄锁）。退出后在**仅你的测试账户、且只核对本次实验时间窗口内**的 `%TEMP%` 中检查是否残留 CodeDOM 强杀未清理的随机名 `.dll`/`.pdb` 或临时编译文件：确认不是正在运行的其他程序文件后，用 `Remove-Item -LiteralPath '<已核对的具体文件路径>' -Force` **逐个**删除，禁止对 `%TEMP%` 做不带过滤的递归 `Remove-Item` 清空。若用过 `--output-assembly`，在测试进程退出后执行 `Remove-Item -LiteralPath '<你指定的输出 DLL 完整路径>' -Force`（本脚本不会自动删它；若它已被加载，进程未退出前删除可能因占用失败）。复验可用 `Get-ChildItem -LiteralPath $env:TEMP -Filter '*.dll' | Where-Object { $_.LastWriteTime -gt (Get-Date).AddMinutes(-30) }` 核对时间窗内已无你的测试产物（只核对，确认归属后再删）。
- **脚本、测试源、配置、自产日志与环境变量**：删除另存的 `AddTypeLab.ps1`、`demo.cs`（或实际 `<CS_FILE>` 路径指向的自建测试文件）、`cskf.json`、重定向得到的 JSONL 日志文件以及可能产生的 `__pycache__`/临时辅助文件（本脚本纯 PowerShell 不产生 `__pycache__`）。若设置过卡内进程环境变量，在设置它们的同一进程里清理并核对：
  ```powershell
  Remove-Item Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL, Env:CSKF_CS_FILE, Env:CSKF_TYPE_NAME, Env:CSKF_METHOD_NAME, Env:CSKF_ARGS, Env:CSKF_REFS_MODE -ErrorAction SilentlyContinue
  Get-ChildItem Env:CSKF_* -ErrorAction SilentlyContinue
  ```
  最后一条命令无输出（或只剩你确认过的其他任务环境变量）即说明已清理；在 PowerShell 里执行 `Set-ExecutionPolicy` 改过的作用域也已在上面复验。
- **复验**：① 在一个**全新**的 `powershell.exe -NoProfile` 子进程中跑 `Get-ExecutionPolicy -List` 与实验前记录一致；② `Test-Path .\AddTypeLab.ps1`、`Test-Path .\demo.cs`、`Test-Path .\cskf.json` 均为 `False`（若这些测试文件位于一次性临时目录，直接删除整个自建测试子目录最干净，确认目录内无其他文件即可）；③ `%TEMP%` 中实验时间窗内无残留测试 DLL；④ 全新 PowerShell 会话里执行 `[AppDomain]::CurrentDomain.GetAssemblies() | Where-Object FullName -like '<随机程序集前缀或测试标识>*'` 不存在——新进程自然是干净进程，以此确认测试程序集已随旧进程退出而消失。

## 来源与许可

### 库内文件与上游原文

- **PowerShell `Add-Type` 源码（核心依据）**：[AddType.cs](../../../../检测响应/内存与执行环境/托管代码执行/上游原文/powershell/AddType.cs) 与 [LICENSE.txt](../../../../检测响应/内存与执行环境/托管代码执行/上游原文/powershell/LICENSE.txt)。上游仓库 `https://github.com/PowerShell/PowerShell`，固定提交 `6460b241f9291c850a0df92000b3544191739748`（PowerShell 7 分支），许可 MIT（Microsoft Corporation），取得日期 2026-12-20（取自库内 `上游原文/README.md` 记录）。引用行号：`L61–L79`（类注释与 `TypeDefinition` 的 `ValidateTrustedData`）、`L285`（`Language` 默认 `CSharp`）、`L409`（`PassThru`）、`L555–L588`（`BeginProcessing` 的 CLM/WDAC 拦截与 `OutputType` 检查）、`L660`（`InMemory` 判定）、`L665–L666`（类型/程序集静态缓存与不可卸载说明）、`L700–L754`（默认引用含 `System.Management.Automation`、自动引用只有 `object` 与 `SecureString`、忽略程序集表）、`L756–L851`（`ResolveAssemblyName` 与 `ErrorLoadingAssembly`）、`L878–L907`（显式 `-ReferencedAssemblies` 替换默认集并叠加自动引用）、`L909–L919`（`WriteTypes` 过滤编译器生成类型）、`L964–L992`（默认编译选项与源码哈希缓存判断）、`L1053–L1074`（缓存命中分支）、`L1077–L1125`（`CompileToAssembly` 的 `PathType.GetRandomFileName()` 随机程序集名与 `CheckDuplicateTypes`）、`L1175–L1223`（`DoEmitAndLoadAssembly`：`MemoryStream` → `AssemblyLoadContext.Default.LoadFromStream` 内存分支，及 `FileMode.CreateNew` + `Assembly.LoadFrom` 文件分支）、`L1225–L1334`（`HandleCompilerErrors`、`SOURCE_CODE_ERROR`/`COMPILER_ERRORS` 与 `BuildErrorMessage`）。**PS 5.1 的 `Add-Type` 二进制/源码未单独归档**；PS 5.1 使用内置 Roslyn 与 CLM 行为按清单约定及文档核对说明，内存加载具体 API 名不套用 PS 7 归档代码未核实细节。
- **Add-Type 拆解注释与托管执行专题**：[Add-Type-Roslyn-内存编译与加载注释.md](../../../../检测响应/内存与执行环境/托管代码执行/拆解注释/Add-Type-Roslyn-内存编译与加载注释.md)（A–F 节，含 `InMemory` 分支逐行说明与 AMSI 未核实声明）、[机制与源码拆解.md](../../../../检测响应/内存与执行环境/托管代码执行/机制与源码拆解.md)（第 1–2、4–5 节：PE/CIL/JIT 模型、ALC 不可卸载性、`Add-Type` 4.1–4.5 节）、[检测映射.md](../../../../检测响应/内存与执行环境/托管代码执行/检测映射.md)（第 1、2.1–2.4、3.1、4、5 节：内存与文件分支的 Sysmon 11/7 差异、ETW Loader/JIT/Exception、4104/4103、AMSI 未核实说明与 C1/C2 对照用例设计）。许可随库内该专题上游文件（MIT 等）与补写 MIT，取得日期 2026-12-20。
- **PowerShell 脚本引擎、AMSI、执行策略与日志**：[security-features.md](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/docs-conceptual/security/security-features.md)（第 10–17 行执行策略非安全边界，第 34–48 行 Script Block Logging 写入 `Microsoft-Windows-PowerShell/Operational`，第 50–59 行 PS 5.1 起脚本块送 AMSI 与 PS 7.3 起 .NET 方法调用送 AMSI，第 61–90 行 ConstrainedLanguage 与 System Lockdown）；[about_Execution_Policies.md](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/5.1/Microsoft.PowerShell.Core/About/about_Execution_Policies.md)（执行策略作用域与 `-Scope Process`）；[about_PowerShell_exe.md](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/5.1/Microsoft.PowerShell.Core/About/about_PowerShell_exe.md)（`-File` 后令牌传给脚本、`-ExecutionPolicy` 仅当前会话、参数按字面字符串传递）；[about_Pwsh.md](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/MicrosoftDocs-PowerShell-Docs/reference/7.4/Microsoft.PowerShell.Core/About/about_Pwsh.md)（PowerShell 7 命令行参数）。文档版权归 Microsoft，许可 CC BY 4.0（库内 `MicrosoftDocs-PowerShell-Docs/LICENSE.md` Attribution 4.0 International，本卡只引用事实要点不复制长段原文）。
- **PowerShell 引擎源码片段（4104 与可疑哈希、语言模式）**：[CompiledScriptBlock.cs](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs)（`ScriptHasAdminBlockedContent`/`ParseException` 前置检查、`HasSuspiciousContent`、`LogScriptBlockCreation` 在 `EnableScriptBlockLogging == false` 与 `IsProductCode` 时 `SkipLogging`，`SuspiciousContentChecker.LookupHash` 含 `Add-Type` case `3012981990`）与 [InitialSessionState.cs](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/InitialSessionState.cs)（`SystemPolicy.GetSystemLockdownPolicy() == Enforce` 时默认 `ConstrainedLanguage`）；MIT，固定提交 `6460b241f9291c850a0df92000b3544191739748`（`PowerShell-PowerShell` 归档）。专题导读见 [无文件执行与脚本引擎：机制与源码拆解](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/机制与源码拆解.md)、[检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md)（第 1、2.1、4.1、5 节：4104/4103/AMSI/4688 条件与盲区、4104 规则方向 B 与 `-EncodedCommand`）以及 [T1620 与 T1106 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)（`Add-Type` 现场编译 P/Invoke 包装与内存加载不产生常规 Sysmon 7 的说明）。
- **Sysmon、ETW 与反射加载补充材料**：[Windows审计与Sysmon/机制与源码拆解.md](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/机制与源码拆解.md)（Sysmon 事件 7 ImageLoad 默认关闭高噪声、11 FileCreate、23/26 文件删除说明）、[Windows审计与Sysmon/检测映射.md](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[05-dotnet-EventSource与运行时ETW发射.md](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)（`Microsoft-Windows-DotNETRuntime` provider GUID 出处）、[DotNet反射加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/DotNet反射加载器.md)（R-C2X-40，`MethodInfo.Invoke` 参数与 `TargetInvocationException` 解包、`Assembly.Load(byte[])` 无 Sysmon 7/11 的依据）。同格式参考卡：[HTML接触点.md](../caldera/HTML接触点.md)（R-C2X-87，D02 四层配置、JSONL 日志与卡内声明占位符样式参考）。
- **项目约定与清单**：[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02，占位符四层注入、JSONL 字段、脱敏规则、退出码/短码、第 7 节分段与注释）、[数据契约](../../../../../项目文档/数据契约.md)（代码卡一节）、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-168 行：调用链、占位符与检测观测要求）。

### 官方文档与外部地址（列示核对依据，本次离线写卡未重新联网抓取）

| 来源 | 地址 | 核对内容 |
| --- | --- | --- |
| PowerShell `Add-Type` cmdlet 文档（Microsoft Learn） | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/add-type> | `-TypeDefinition`、`-Language`、`-ReferencedAssemblies`、`-PassThru` 参数语义与常用形式；本卡以库内 `AddType.cs` 源码行号为主要依据 |
| PowerShell 仓库与发行版 | <https://github.com/PowerShell/PowerShell> | `AddType.cs` 上游仓库与发行版来源；D02 第 8 节核对基线 PowerShell 7.4+（官方版本随日期更新） |
| PowerShell 关于文档 `about_PowerShell_exe` | <https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_powershell_exe?view=powershell-5.1> | 库内归档 frontmatter 原始地址：`-File`、`-ExecutionPolicy` 作用域与参数传递（库内于 2026-12-20 取得） |
| MITRE ATT&CK T1059.001 | <https://attack.mitre.org/techniques/T1059/001/> | Command and Scripting Interpreter: PowerShell，Execution 战术 |
| MITRE ATT&CK T1620 | <https://attack.mitre.org/techniques/T1620/> | Reflective Code Loading，Defense Evasion 战术 |

### 许可与证据说明

本卡文字、`demo.cs` 示例与 `AddTypeLab.ps1` 脚本均为项目原创内容，采用 **MIT 许可**（编写日期 2026-12-23）。引用的上游 PowerShell 源码（`AddType.cs`、`CompiledScriptBlock.cs`、`InitialSessionState.cs`）版权归 Microsoft Corporation，按 MIT 许可归档于库内；引用的 Microsoft Learn 文档要点版权归 Microsoft，库内原文按 CC BY 4.0 归档（本卡只摘述事实并链接原文，未复制大段原文）。上游行号与机制事实来自库内固定提交归档；证据状态为 **文档核对**（未在本环境执行 PowerShell 或编译运行，未采集 4104/400、Sysmon、AMSI、ETW、WDAC 实机事件）。示例中的 `./demo.cs`、`CskfLab.DemoEntry`、`EchoLength`、`lab-marker` 与 `CSKF-LAB-ADDTYPE:` 均为虚构测试标识，不含真实域名、公网 IP、凭据、令牌或密钥。

取得日期：2026-12-23（写卡整理日期；上游归档取得日期见各条记录）。







