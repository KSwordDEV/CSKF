# 拆解注释 02：ScriptBlock 安全前置检查、日志与成员调用通知

对应归档原文：[CompiledScriptBlock.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs)、[Pipeline.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/hostifaces/Pipeline.cs)、[InitialSessionState.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/InitialSessionState.cs)（PowerShell/PowerShell `6460b241f9291c850a0df92000b3544191739748`，MIT）。成员调用部分引用同一提交的 `MiscOps.cs`、`Binders.cs`、`Compiler.cs`，这三份文件未归档到本目录（`MiscOps.cs` 165 KB、`Binders.cs` 约 394 KB），行号以固定提交为准。

## 1. 检查在编译链中的位置

`CompiledScriptBlock.cs` 第 163 行 `ReallyCompile(bool optimize)`：先按 ETW 事件源开关记录 `CompileStart`，第 180 行调用 `PerformSecurityChecks()`，第 182–183 行才创建 `Compiler` 并 `Compile(this, optimize)`。

含义：AMSI 与可疑内容检查发生在 ScriptBlock **编译之前**；检查抛出的 `ParseException` 会使该 ScriptBlock 得不到编译产物（`ScriptBlockData` 的代码），因此调用方看到的是解析/安全错误而不是执行错误。检查对象是 `scriptBlockAst.Extent.Text`，不是整份脚本文本在运行时的每一段动态拼接结果。

```csharp
// CompiledScriptBlock.cs:180-183（节选）
PerformSecurityChecks();

Compiler compiler = new Compiler();
compiler.Compile(this, optimize);
```

## 2. PerformSecurityChecks 逐段对照（第 197–294 行）

### 2.1 只查顶层与 `.psd1` 安全哈希表豁免

```csharp
// CompiledScriptBlock.cs:199-215（节选）
if (Ast is not ScriptBlockAst scriptBlockAst)
{
    // Checks are only needed at the top level.
    return;
}

var scriptExtent = scriptBlockAst.Extent;
var scriptFile = scriptExtent.File;

if (scriptFile != null
    && scriptFile.EndsWith(StringLiterals.PowerShellDataFileExtension, StringComparison.OrdinalIgnoreCase)
    && IsScriptBlockInFactASafeHashtable())
{
    // Skip the scan for .psd1 files if their content is in fact a safe HashtableAst.
    return;
}
```

- 第 199 行判断 `Ast is not ScriptBlockAst`：像 `[ScriptBlock]::Create()` 生成、或内部表达式产生的非 ScriptBlockAst，直接跳过本层检查；是否另有检查取决于创建路径。
- 第 206–212 行是显式豁免：仅当 `scriptExtent.File` 以 `.psd1` 结尾（不区分大小写），并且 `IsScriptBlockInFactASafeHashtable()` 返回真，才不调用 AMSI。文件路径为空（如 `Invoke-Expression` 字符串）不满足 `scriptFile != null`，一定进入扫描。
- 豁免条件很窄，见 2.4。

### 2.2 AMSI 结果判定

```csharp
// CompiledScriptBlock.cs:217-236
var amsiResult = AmsiUtils.ScanContent(scriptExtent.Text, scriptFile);

if (amsiResult == AmsiUtils.AmsiNativeMethods.AMSI_RESULT.AMSI_RESULT_DETECTED)
{
    var parseError = new ParseError(
        scriptExtent,
        "ScriptContainedMaliciousContent",
        ParserStrings.ScriptContainedMaliciousContent);
    throw new ParseException(new[] { parseError });
}
else if (amsiResult >= AmsiUtils.AmsiNativeMethods.AMSI_RESULT.AMSI_RESULT_BLOCKED_BY_ADMIN_BEGIN
    && amsiResult <= AmsiUtils.AmsiNativeMethods.AMSI_RESULT.AMSI_RESULT_BLOCKED_BY_ADMIN_END)
{
    var parseError = new ParseError(
        scriptExtent,
        "ScriptHasAdminBlockedContent",
        StringUtil.Format(ParserStrings.ScriptHasAdminBlockedContent, amsiResult));
    throw new ParseException(new[] { parseError });
}
```

- 只有 `== AMSI_RESULT_DETECTED`（32768）进入“恶意内容”分支。官方枚举文档说明 1–32767 可表示风险等级、`>= 32768` 为恶意；PowerShell 在这里没有按“>=32768”判断，也没有对 1–16383 的风险等级做拦截。 [ne-amsi-amsi_result.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/ne-amsi-amsi_result.md) 给出了语义和 `AmsiResultIsMalware` 的建议。这是读代码时能直接看到的判定口径差异。
- 管理员阻止区间 `0x4000–0x4fff` 单独抛 `ScriptHasAdminBlockedContent`，错误文本带具体数值。
- `AmsiUtils.ScanContent` 的失败路径（未初始化、HRESULT 失败、`amsi.dll` 缺失、非 Windows）统一返回 `NOT_DETECTED`，于是上面两个分支都不命中，流程继续到 2.3。
- `scriptFile` 作为 `sourceMetadata` 传给 `AmsiScanBuffer`；当脚本来自文件时，AMSI 提供程序可据此关联到路径。

### 2.3 可疑内容标记

```csharp
// CompiledScriptBlock.cs:238-241
if (ScriptBlock.CheckSuspiciousContent(scriptBlockAst) != null)
{
    HasSuspiciousContent = true;
}
```

`CheckSuspiciousContent`（第 1775 行）先对整段文本运行 `SuspiciousContentChecker.Match`；未命中但 AST 上已有可疑标记时，用 `scriptBlockAst.Find` 找“自身不可疑、父节点可疑”的最低 AST 并返回父节点文本。它只设置 `HasSuspiciousContent`，不抛异常，供后续日志/强制记录使用（见第 4 节）。

`SuspiciousContentChecker` 定义在第 1805 行，`LCG = 31`（第 1809 行），`LookupHash(uint h)`（第 1820 行起）用预计算哈希匹配一组字符串，例如 `Add-Type`（3012981990）、`DllImport`（3359423881）、`DefineDynamicAssembly`、`ILGenerator`、`GetTypes`、`GetAssemblies` 等（第 1823–1855 行及之后）；匹配前在 2028 行附近以 `h |= 0x20` 做 ASCII 小写化。因此这项检查是有限的启发式字符串哈希匹配，不是完整语义分析：重命名、字符串拼接、编码或未列出的 API 都不会命中。

### 2.4 `.psd1` 豁免的精确条件（第 244–290 行）

`IsScriptBlockInFactASafeHashtable()` 只有同时满足以下条件才返回 `true`：

1. `BeginBlock`、`ProcessBlock`、`CleanBlock`、`ParamBlock`、`DynamicParamBlock`、`ScriptRequirements` 全为 `null`；
2. `UsingStatements.Count == 0`、`Attributes.Count == 0`；
3. `EndBlock` 为未命名块（`Unnamed`）、`Traps == null`、`Statements.Count == 1`；
4. 唯一语句是 `PipelineAst`，且其 `GetPureExpression()` 是 `HashtableAst`；
5. `IsSafeValueVisitor.Default.IsAstSafe(hashtableAst)` 为真（哈希表的值必须由安全值构成）。

也就是说，这不是“凡是 .psd1 都不扫描”，而是仅当文件内容确实只等价于一个字面量哈希表时才跳过；任何语句、函数、使用语句、`using`、特性、陷阱都会让检查继续走 AMSI。注释也提醒该判断依赖当前 `ScriptBlockAst` 的成员结构，AST 类型增加成员时需要复核。

## 3. 会话重置与启动预热

```csharp
// Pipeline.cs:314-318
// Reset the AMSI session so that it is re-initialized
// when the next script block is parsed.
AmsiUtils.CloseSession();
```

`Pipeline` 构造函数末尾关闭 AMSI 会话。下一次 `ScanContent` 会在 `CheckAmsiInit()` 中新建会话；这样不同 Pipeline 的扫描不共享同一个 AMSI 会话。

```csharp
// InitialSessionState.cs:49-56（节选）
#if !UNIX
Task.Run(() =>
{
    // Language-mode selection waits for the policy query to finish.
    _ = SystemPolicy.GetSystemLockdownPolicy();
    // Amsi initialize can also be a little slow.
    AmsiUtils.WinScanContent(content: string.Empty, sourceMetadata: string.Empty, warmUp: true);
});
#endif
```

这一段是异步预热：在后台任务里触发 AMSI 初始化并打开会话，但因 `warmUp: true`，`WinScanContent` 在扫描前直接返回 `NOT_DETECTED`。它的效果是降低首次脚本扫描的初始化延迟，不产生检测结果。预热与 `SystemPolicy.GetSystemLockdownPolicy()` 放在同一个任务中，源码注释说明语言模式选择要等策略查询完成；这只反映启动顺序，任务本身未 `await`。

## 4. 脚本块日志与“可疑内容强制记录”

`LogScriptBlockStart`（第 2104 行）在调用时先取 `forceLogCreation = scriptBlock._scriptBlockData.HasSuspiciousContent`，然后调用 `LogScriptBlockCreation(scriptBlock, forceLogCreation)`。第 2108–2109 行注释：延迟到开始执行时才记录创建事件，是为了确认已经正确分析过脚本块的安全性。

```csharp
// CompiledScriptBlock.cs:1421-1435（节选）
internal static void LogScriptBlockCreation(ScriptBlock scriptBlock, bool force)
{
    if (scriptBlock.HasLogged && !InternalTestHooks.ForceScriptBlockLogging)
    {
        return;
    }

    ScriptBlockLogging logSetting = GetScriptBlockLoggingSetting();
    if (force || logSetting?.EnableScriptBlockLogging == true)
    {
        // If script block logging is explicitly disabled, or it's from a trusted
        // file or internal, skip logging.
        if (logSetting?.EnableScriptBlockLogging == false
            || scriptBlock.ScriptBlockData.IsProductCode)
        {
```

要点：`force`（来自 `HasSuspiciousContent`）能让脚本块在策略未开启时也尝试记录；但随后若 `logSetting?.EnableScriptBlockLogging == false`，仍然跳过。也就是说，注册表/组策略显式关闭后，强制记录也被挡住。`logSetting` 的读取位置在 `Utils.cs`：Windows 策略键 `Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging`（`Utils.cs:824`），PowerShellCore 另有路径（`Utils.cs:813`）。

第 2113 行附近：仅当 `EnableScriptBlockInvocationLogging == true` 时，才发出 `ScriptBlock_Invoke_Start_Detail` 调用开始/结束事件。官方 [about_Group_Policy_Settings.md](../上游原文/MicrosoftDocs-PowerShell-Docs/reference/5.1/Microsoft.PowerShell.Core/About/about_Group_Policy_Settings.md) 第 88–99 行说明：开启脚本块日志写入 `Microsoft-Windows-PowerShell/Operational`；同时开启 invocation logging 会记录命令、脚本块或函数的开始与停止，日志量高。

编码层面的观察：`CheckSuspiciousContent` 的结果只影响是否强制尝试记录，不阻断执行；AMSI 抛异常才阻断。

## 5. 成员调用通知：`LogMemberInvocation` → `AmsiUtils.ReportContent`

以下行号属于固定提交 `6460b241…` 的 `src/System.Management.Automation/engine/runtime/Operations/MiscOps.cs`，本专题未归档该大文件。

```csharp
// MiscOps.cs:3710-3745（节选，按固定提交源码）
internal static void LogMemberInvocation(string targetName, string name, object[] args)
{
    const string contentName = "PowerShellMemberInvocation";
    var argsBuilder = new StringBuilder();
    // 遍历 args：每个参数写成 <value>参数文本</value>，以 ", " 连接
    // 参数文本由 ArgumentToString 生成：
    //   null -> "null"；string -> 原样；enum/基元/Guid/Uri/Version/
    //   SemanticVersion/BigInteger/decimal -> ToString()；其余类型 -> FullName
    string content = $"<{targetName}>.{name}({argsBuilder})";
}
// MiscOps.cs:3739
var success = AmsiUtils.ReportContent(name: contentName, content: content);
// MiscOps.cs:3750
catch (PSSecurityException)
{
    // ReportContent() will throw PSSecurityException if AMSI detects malware,
    // which must be propagated.
    throw;
}
```

调用注入点：`Binders.cs` 第 7680–7746 行 `AddMemberInvocationLogging`。在 UNIX 上该函数为空操作；非 UNIX 时把 `CachedReflectionInfo.MemberInvocationLoggingOps_LogMemberInvocation` 作为调用插到成员调用之前（`Compiler.cs:655-656`）。因此这是 `.NET` 成员调用层面的检查，PowerShell 文档 [security-features.md](../上游原文/MicrosoftDocs-PowerShell-Docs/reference/docs-conceptual/security/security-features.md) 第 50–58 行写明 PowerShell 7.3 起扩展了传给 AMSI 的数据，包含所有 `.NET` 方法调用。

与扫描的区别：`ReportContent` 走 `AmsiNotifyOperation`（`SecuritySupport.cs:1535`），官方 [nf-amsi-amsinotifyoperation.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/nf-amsi-amsinotifyoperation.md) 说明它是通知而非扫描请求，提供程序应快速返回；`WinReportContent` 仅在 `result == DETECTED` 时抛 `PSSecurityException`，且 `DllNotFoundException`/`EntryPointNotFoundException` 后会把 `s_amsiNotifyFailed` 置真，本进程后续不再通知。

参数序列化只记录 `ToString()` 或类型全名，不展开对象内部状态；`string` 原样记录意味着传入的脚本片段会出现在通知内容里（具体是否落盘由 AMSI 提供程序决定，属于预期推理，未实测）。

## 6. 调用链小结

```text
Pipeline 构造 → AmsiUtils.CloseSession()
ScriptBlock 首次编译 ReallyCompile
  → PerformSecurityChecks()
      → (.psd1 且纯安全哈希表) 跳过
      → AmsiUtils.ScanContent(Extent.Text, File)
          → WinScanContent → lock → CheckAmsiInit → AmsiScanBuffer
      → DETECTED / admin-blocked 抛 ParseException（编译中止）
      → CheckSuspiciousContent → HasSuspiciousContent
  → Compiler.Compile
ScriptBlock 开始执行 LogScriptBlockStart
  → LogScriptBlockCreation(force = HasSuspiciousContent)
      → 策略/强制条件 → ETW Microsoft-Windows-PowerShell/Operational
成员调用（非 UNIX）
  → LogMemberInvocation → AmsiUtils.ReportContent → AmsiNotifyOperation
      → DETECTED 时抛 PSSecurityException
```

## 出处

- 源码：PowerShell/PowerShell `6460b241f9291c850a0df92000b3544191739748`，MIT。
- 文档：MicrosoftDocs/PowerShell-Docs `7fc681d1cd5cfb1a3129621e5be5d53fcee80f66`，CC-BY-4.0；MicrosoftDocs/sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，CC-BY-4.0 / MIT。
- 取得日期：2026-12-20。本机实测：无。
