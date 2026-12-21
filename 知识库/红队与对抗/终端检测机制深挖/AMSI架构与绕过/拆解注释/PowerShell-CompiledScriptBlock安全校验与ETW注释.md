# 拆解注释：`CompiledScriptBlock.PerformSecurityChecks` 与 AMSI 状态 ETW

- 原文件 A：`上游原文/PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`，行范围 163–260（`ReallyCompile` 尾部到 `PerformSecurityChecks` 及局部函数 `IsScriptBlockInFactASafeHashtable` 前半）
- 原文件 B：`上游原文/PowerShell/src/System.Management.Automation/utils/tracing/PSEtwLog.cs`，行范围 121–129
- 原文件 C：`上游原文/PowerShell/src/System.Management.Automation/utils/tracing/PSEtwLogProvider.cs`，行范围 195–203
- 原文件 D（旁证）：`上游原文/PowerShell/test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1`，全文 1–41 行
- 上游：PowerShell/PowerShell，commit `6460b241f9291c850a0df92000b3544191739748`，MIT（`上游原文/PowerShell/LICENSE.txt`）。代码为节选，注释为整理者所加；仅静态阅读。

## 1. 编译前先做安全校验（`CompiledScriptBlock.cs` 163–195）

```csharp
private void ReallyCompile(bool optimize)
{
    bool etwEnabled = ParserEventSource.Log.IsEnabled();   // 169：Parser ETW
    ...
    PerformSecurityChecks();                               // 180：AMSI 扫描等都在这里
    Compiler compiler = new Compiler();
    compiler.Compile(this, optimize);                      // 182–183：先检查，后编译
    ...
}
```

- 顺序是“先校验（含 AMSI 扫描）、再编译 IL”。任何脚本块第一次被编译（执行、`[scriptblock]::Create` 后的调用、`Invoke-Expression` 解析出的块等）都会走到这里；被 AMSI 判为恶意的块在 180 行处抛 `ParseException`，根本到不了 183 行的编译器。
- `ParserEventSource` 的 `CompileStart/CompileStop` 是另一个提供程序（Microsoft-Windows-PowerShell 的解析器事件源），与 AMSI 状态事件不同，不要混淆。

## 2. `PerformSecurityChecks`（197–241）

```csharp
private void PerformSecurityChecks()
{
    if (Ast is not ScriptBlockAst scriptBlockAst)
        return;                                            // 199–203：只在顶层 AST 检查

    var scriptExtent = scriptBlockAst.Extent;              // 205
    var scriptFile = scriptExtent.File;                    // 206：文件名或脚本路径，作为 contentName

    if (scriptFile != null
        && scriptFile.EndsWith(StringLiterals.PowerShellDataFileExtension, StringComparison.OrdinalIgnoreCase)
        && IsScriptBlockInFactASafeHashtable())
        return;                                            // 208–214：.psd1 且是纯哈希表时跳过扫描

    // Call the AMSI API to determine if the script block has malicious content
    var amsiResult = AmsiUtils.ScanContent(scriptExtent.Text, scriptFile);  // 216–217

    if (amsiResult == ...AMSI_RESULT_DETECTED)             // 219
    {
        var parseError = new ParseError(scriptExtent, "ScriptContainedMaliciousContent",
            ParserStrings.ScriptContainedMaliciousContent); // 221–224
        throw new ParseException(new[] { parseError });    // 225
    }
    else if (amsiResult >= ...AMSI_RESULT_BLOCKED_BY_ADMIN_BEGIN
          && amsiResult <= ...AMSI_RESULT_BLOCKED_BY_ADMIN_END)   // 227–228
    {
        var parseError = new ParseError(scriptExtent, "ScriptHasAdminBlockedContent",
            StringUtil.Format(ParserStrings.ScriptHasAdminBlockedContent, amsiResult)); // 231–234
        throw new ParseException(new[] { parseError });    // 235
    }

    if (ScriptBlock.CheckSuspiciousContent(scriptBlockAst) != null)
        HasSuspiciousContent = true;                       // 238–241
```

- 扫描输入是 `scriptExtent.Text`，即**当前脚本块的源文本**（经解析器还原的文本范围），不是执行期变量的值。`contentName` 是 `scriptFile`：脚本文件时为路径，交互式/命令行为 `null`（`WinScanContent` 归一为空串）。
- 结果语义与 `amsi.h` 一致：`DETECTED`（32768）→ `ScriptContainedMaliciousContent`；`0x4000..0x4fff` 管理员策略区间 → `ScriptHasAdminBlockedContent`；`CLEAN(0)`/`NOT_DETECTED(1)`/提供程序自定义风险值 2..32767 → **不阻断**，继续走 238 行的“可疑内容”标记（只设 `HasSuspiciousContent`，供约束语言模式/审计使用，不抛异常）。
- 208–214 行这个例外值得注意：`.psd1` 文件若 AST 只是安全哈希表，会跳过 AMSI；`IsScriptBlockInFactASafeHashtable`（244 行起）要求 `BeginBlock/ProcessBlock/CleanBlock/ParamBlock/DynamicParamBlock/ScriptRequirements/UsingStatements/Attributes` 全为空。这是“有意的漏扫面”，在检测视角里属于已知设计而非缺陷。
- 任何 `AmsiUtils` 层返回 `NOT_DETECTED` 的情况（初始化失败、`AmsiScanBuffer` 返回失败 HRESULT、`amsi.dll` 缺失）在这个函数里都等价于“无检出”，于是 `ParseException` 不抛、脚本继续编译。这也解释了为什么针对 `amsi.dll` 或 `AmsiUtils` 状态的篡改难以从 PowerShell 自身报错观察到——只有 ETW 的 AMSI 状态事件可能留下痕迹。

## 3. 状态上报的 ETW 事件（`PSEtwLog.cs` 121–129、`PSEtwLogProvider.cs` 195–203）

```csharp
// PSEtwLog.cs
internal static void LogAmsiUtilStateEvent(string state, string context)   // 126
{
    provider.LogAmsiUtilStateEvent(state, context);                        // 128
}
```

```csharp
// PSEtwLogProvider.cs
internal override void LogAmsiUtilStateEvent(string state, string context) // 200
{
    WriteEvent(PSEventId.Amsi_Init, PSChannel.Analytic, PSOpcode.Method,
        PSLevel.Informational, PSTask.Amsi, (PSKeyword)0x0, state, context); // 202
}
```

- `state` 是 `AmsiUtils` 里写死的若干字符串：`init-True`/`init-False`（静态构造，1355）、`DllNotFoundException`（1350、1479）、`ScanContent-InitFail`（1423、1431）、`AmsiScanBuffer-<hr>`（1471，如 `AmsiScanBuffer-0x80070057`）；`context` 是 `"{context}-{session}"` 两个指针值。
- 事件标识：`PSEventId.Amsi_Init`、通道 `PSChannel.Analytic`、任务 `PSTask.Amsi`、级别 Informational。这说明 PowerShell 的 AMSI 相关状态只写 **Analytic 通道**，默认不记录、需要显式开启 ETW 会话/日志策略才能看到；事件 ID 数值由提供程序清单决定，阅读时应以目标版本的 manifest（`PSEtwLogProvider` 的 `EventAttribute`）为准，本库不硬编码事件号。

## 4. 测试用例对照（`AmsiInterface.Tests.ps1` 全文要点）

- 文件内先 `InternalTestHooks.UseDebugAmsiImplementation = $true`，再把 EICAR 字符串用“逐字节 XOR 0x33 后 Base64”保存在变量里并在运行期解码——源码中不出现字面 EICAR 字符串，扫描文件不会误报；随后 `{ Invoke-Expression -Command "echo '$EICAR_STRING'" } | Should -Throw -ErrorId "ScriptContainedMaliciousContent,Microsoft.PowerShell.Commands.InvokeExpressionCommand"`。
- 该用例走的正是 `WinScanContent` 1412–1417 的测试钩子分支，不经过 `amsi.dll`，说明“EICAR 字面量被检测”在 PowerShell 里有两套实现：真实 `amsi.dll` 和测试钩子。
