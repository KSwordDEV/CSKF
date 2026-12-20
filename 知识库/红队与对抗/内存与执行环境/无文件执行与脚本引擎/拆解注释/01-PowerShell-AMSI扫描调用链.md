# 拆解注释 01：PowerShell AMSI 扫描调用链（`AmsiUtils`）

对应原文：[SecuritySupport.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/security/SecuritySupport.cs)（PowerShell/PowerShell `6460b241f9291c850a0df92000b3544191739748`，MIT）。本文只摘录关键语句并加中文注释，不整篇复制原文；行号以归档文件为准。未运行任何代码。

## 1. 结构总览

`SecuritySupport.cs` 第 1339 行声明 `internal static class AmsiUtils`，其下还有 `AmsiNativeMethods` 内部类（第 1680 行起）。`AmsiUtils` 把 Win32 AMSI 的三类调用包成三个入口：

| 入口 | 用途 | Windows 路径 | 非 Windows 路径 |
| --- | --- | --- | --- |
| `ScanContent(content, sourceMetadata)` | 扫描 ScriptBlock 文本 | `WinScanContent(..., warmUp: false)` | 直接返回 `AMSI_RESULT_NOT_DETECTED` |
| `ReportContent(name, content)` | 通知 `.NET` 成员调用 | `WinReportContent` → `AmsiNotifyOperation` | 直接返回 `false` |
| `CloseSession()` / `Uninitialize()` | 会话与上下文生命周期 | `AmsiCloseSession` / `AmsiUninitialize` | 不受 `#if !UNIX` 保护的清理分支只在 Windows 编译 |

静态字段：`s_amsiContext`（上下文句柄）、`s_amsiSession`（会话句柄）、`s_amsiLockObject`（锁）、`s_amsiInitFailed`（初始化失败后永久放行）、`s_amsiNotifyFailed`（通知接口不可用后永久跳过通知）。

## 2. 静态构造函数与 `CheckAmsiInit`、`Init`

源码位置：第 1339–1357 行（静态构造与 `#if !UNIX`）、第 1361–1390 行（`Init`）、第 1570–1598 行（`CheckAmsiInit`）。

```csharp
// SecuritySupport.cs:1341-1356（节选，省略 #if !UNIX 与 ETW 日志调用）
static AmsiUtils()
{
    try
    {
        // s_amsiInitFailed 是静态只读字段：初始化失败后本进程永久降级
        s_amsiInitFailed = !CheckAmsiInit();
    }
    catch (DllNotFoundException)
    {
        // amsi.dll 不存在：记录 ETW 事件并标记失败
        PSEtwLog.LogAmsiUtilStateEvent("DllNotFoundException", $"{s_amsiContext}-{s_amsiSession}");
        s_amsiInitFailed = true;
        return;
    }
}
```

要点：

- 初始化失败不是抛异常到调用方，而是设置静态只读标志 `s_amsiInitFailed`。之后 `WinScanContent` 在锁外先判断该标志，直接返回 `NOT_DETECTED`。
- `Init()`（第 1361 行起）构造应用名：`string.Concat("PowerShell_", Environment.ProcessPath, "_", PSVersionInfo.ProductVersion)`；异常时回退为 `ProcessName + ".exe"`。应用名会出现在 AMSI 提供程序的记录中，是可以用来区分 `powershell.exe`/`pwsh.exe`/自定义宿主的字段。
- `Init()` 注册 `AppDomain.CurrentDomain.ProcessExit` 回调以在退出时清理，然后调用第 1379 行的 `AmsiInitialize(appName, ref s_amsiContext)`。
- `CheckAmsiInit()`（第 1570 行起）：第 1574 行判断 `s_amsiContext == IntPtr.Zero` 时第 1576 行调用 `Init()`，失败返回 `false`；第 1586 行判断 `s_amsiSession == IntPtr.Zero` 时第 1588 行调用 `AmsiOpenSession(s_amsiContext, ref s_amsiSession)`，第 1589 行设置 `AmsiInitialized = true`，失败返回 `false`。

对照官方语义：[nf-amsi-amsiinitialize.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiinitialize.md) 要求初始化成功后必须调用 `AmsiUninitialize`；[nf-amsi-amsiopensession.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiopensession.md) 说明会话用于关联同一会话内的多次扫描，结束须 `AmsiCloseSession`。源码中的 `CloseSession`/`Uninitialize` 正是这两个配对清理。

## 3. `ScanContent` → `WinScanContent` 逐行对照

源码位置：第 1392–1490 行。

```csharp
// SecuritySupport.cs:1392-1399
internal static AMSI_RESULT ScanContent(string content, string sourceMetadata)
{
#if UNIX
    return AMSI_RESULT.AMSI_RESULT_NOT_DETECTED;   // Linux/macOS 的 pwsh 不走 AMSI
#else
    return WinScanContent(content, sourceMetadata, warmUp: false);
#endif
}

// SecuritySupport.cs:1401-1418（节选，省略 warmUp 之后的扫描主体）
internal static AMSI_RESULT WinScanContent(string content, string sourceMetadata, bool warmUp)
{
    // sourceMetadata 为空时统一为 string.Empty，避免把 null 传到原生边界
    if (string.IsNullOrEmpty(sourceMetadata))
    {
        sourceMetadata = string.Empty;
    }

    // 调试用测试钩子：仅当测试钩子开启时，对 EICAR 字符串直接判定为 DETECTED
    if (InternalTestHooks.UseDebugAmsiImplementation
        && content.Contains(EICAR_STRING, StringComparison.Ordinal))
    {
        return AMSI_RESULT.AMSI_RESULT_DETECTED;
    }
    // 随后：若 s_amsiInitFailed 则返回 NOT_DETECTED 并记录 ScanContent-InitFail
}
```

```csharp
// SecuritySupport.cs:1452-1478（节选；省略外层 try 与 variable 初始化等）
int hr;
unsafe
{
    fixed (char* buffer = content)
    {
        var buffPtr = new IntPtr(buffer);
        hr = AmsiNativeMethods.AmsiScanBuffer(
            s_amsiContext,
            buffPtr,
            (uint)(content.Length * sizeof(char)), // UTF-16 字节数，不是字符数
            sourceMetadata,                        // 脚本文件路径或空串
            s_amsiSession,
            ref result);
    }
}
if (!Utils.Succeeded(hr))
{
    // 失败时“中立化”：记录 ETW 并返回未检测，不阻断脚本
    PSEtwLog.LogAmsiUtilStateEvent($"AmsiScanBuffer-{hr}", $"{s_amsiContext}-{s_amsiSession}");
    return AMSI_RESULT.AMSI_RESULT_NOT_DETECTED;
}
return result;
```

要点拆解：

1. **锁**：`WinScanContent` 在调用原生 API 前通过 `lock (s_amsiLockObject)` 保证同一时刻只有一个线程操作上下文/会话。`s_amsiInitFailed` 的快速判断在锁外。
2. **预热**：`warmUp` 为真时（`InitialSessionState` 启动任务调用），即使前面 `CheckAmsiInit()` 成功，也在真正扫描前返回 `NOT_DETECTED`。所以“启动时调用了一次 WinScanContent”不代表对空内容做过扫描。
3. **内容语义**：`content` 是 C# `string`，`fixed (char* buffer = content)` 取得 UTF-16 缓冲区；`sourceMetadata` 是脚本文件路径（`scriptExtent.File`），不是内容哈希或调用者标识。
4. **HRESULT 失败**：任何非成功 HRESULT 都返回 `NOT_DETECTED` 并写 ETW `AmsiScanBuffer-{hr}`；`DllNotFoundException` 也返回 `NOT_DETECTED`。这是 fail-open 设计，检测上要关注 AMSI 初始化/调用失败的遥测。
5. **`AmsiScanString` 未使用**：第 1768 行有 `AmsiScanString` 的 `DllImport` 声明，但固定提交的 `System.Management.Automation` 中只有该声明，没有调用点；`ScanContent` 统一走 `AmsiScanBuffer`。

## 4. `ReportContent` → `WinReportContent`（成员调用通知）

源码位置：第 1491–1568 行。

```csharp
// SecuritySupport.cs:1491-1500
internal static bool ReportContent(string name, string content)
{
#if UNIX
    return false;
#else
    return WinReportContent(name, content);
#endif
}

// SecuritySupport.cs:1502-1563（节选）
if (string.IsNullOrEmpty(name) || string.IsNullOrEmpty(content)
    || s_amsiInitFailed || s_amsiNotifyFailed)
{
    return false;
}

// 锁定后确保初始化，再调用 AmsiNotifyOperation
hr = AmsiNativeMethods.AmsiNotifyOperation(
    amsiContext: s_amsiContext,
    buffer: buffPtr,
    length: (uint)(content.Length * sizeof(char)),
    contentName: name,
    ref result);

if (Utils.Succeeded(hr))
{
    if (result == AmsiNativeMethods.AMSI_RESULT.AMSI_RESULT_DETECTED)
    {
        // 命中则抛出，阻止成员调用表达式继续执行
        throw new PSSecurityException(ParserStrings.ScriptContainedMaliciousContent);
    }
    return true;
}
return false;
```

要点拆解：

1. `contentName` 传入的是 `name`，PowerShell 侧固定为 `"PowerShellMemberInvocation"`（见 `MiscOps.cs:3714`）；`content` 形如 `<TypeName>.Method(<arg>)`（见 `MiscOps.cs:3710-3747`）。
2. 与 `WinScanContent` 不同，这里只处理 `result == DETECTED`；管理员阻止区间与中间风险等级在 `WinReportContent` 中不抛异常。
3. `DllNotFoundException` 与 `EntryPointNotFoundException` 都会把 `s_amsiNotifyFailed` 置为 `true`，之后不再尝试通知（永久降级为放行）。
4. `AmsiNotifyOperation` 是通知而非扫描请求：[nf-amsi-amsinotifyoperation.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/nf-amsi-amsinotifyoperation.md) 明确“doesn't imply the request of an antivirus scan”，`IAntimalwareProvider2::Notify` 设计为快速轻量通知。

## 5. `CloseSession`、`Uninitialize` 与预热调用点

- `WinCloseSession`（第 1619 行起）：当 `s_amsiContext != IntPtr.Zero && s_amsiSession != IntPtr.Zero` 时在锁内调用 `AmsiCloseSession(s_amsiContext, s_amsiSession)`（第 1637 行）并置 `s_amsiSession = IntPtr.Zero`。
- `WinUninitialize`（第 1655 行起）：设置 `AmsiUninitializeCalled = true`，调用 `CloseSession()`，取消 `ProcessExit` 事件；随后在锁内设置 `AmsiCleanedUp = true`，调用 `AmsiUninitialize(s_amsiContext)`（第 1671 行）并把上下文清零。
- 外部调用点：
  - [Pipeline.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/hostifaces/Pipeline.cs) 第 316–318 行，Pipeline 构造末尾 `AmsiUtils.CloseSession();`；
  - [InitialSessionState.cs](../上游原文/PowerShell-PowerShell/src/System.Management.Automation/engine/InitialSessionState.cs) 第 52–54 行，非 UNIX 的启动任务里 `WinScanContent(string.Empty, string.Empty, warmUp: true)`；
  - `LocalConnection.cs:840` 调用 `AmsiUtils.Uninitialize()`（固定提交源码，本专题未归档该文件）。

## 6. `AmsiNativeMethods`：常数与声明

源码位置：第 1680 行起。

```csharp
// SecuritySupport.cs:1684-1692（AMSI_RESULT 枚举）
internal enum AMSI_RESULT
{
    AMSI_RESULT_CLEAN = 0,
    AMSI_RESULT_NOT_DETECTED = 1,
    AMSI_RESULT_BLOCKED_BY_ADMIN_BEGIN = 0x4000,
    AMSI_RESULT_BLOCKED_BY_ADMIN_END = 0x4fff,
    AMSI_RESULT_DETECTED = 32768,
}
```

- 枚举与官方 [ne-amsi-amsi_result.md](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/amsi/ne-amsi-amsi_result.md) 一致：`CLEAN`、`NOT_DETECTED`、管理员阻止区间、`DETECTED`；官方文档说明返回 1–32767 可表示风险等级，**等于或大于 32768 视为恶意**，应用应使用 `AmsiResultIsMalware` 判定。PowerShell 的 `PerformSecurityChecks` 只显式处理 `DETECTED` 与管理员阻止区间。
- P/Invoke 均声明 `DllImport("amsi.dll", CallingConvention = CallingConvention.StdCall)` 并附 `[DefaultDllImportSearchPaths(DllImportSearchPath.System32)]`，限制只从 System32 加载 `amsi.dll`。

## 7. 测试文件里的观察方式（只读，不执行）

[AmsiInterface.Tests.ps1](../上游原文/PowerShell-PowerShell/test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1) 第 7 行在非 Windows 跳过；第 12 行开启 `UseDebugAmsiImplementation` 测试钩子；第 21–23 行把 Base64 字符串按字节异或 `0x33` 还原成 EICAR 测试串；第 24–25 行用 `Invoke-Expression` 执行并断言抛出错误 ID `ScriptContainedMaliciousContent,Microsoft.PowerShell.Commands.InvokeExpressionCommand`。这说明 PowerShell 的 AMSI 检查在 ScriptBlock 编译前触发，异常最终由调用它的命令（此处为 `InvokeExpressionCommand`）向外传播。

## 出处

- 源码：PowerShell/PowerShell `6460b241f9291c850a0df92000b3544191739748`，MIT。
- 文档：MicrosoftDocs/sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，CC-BY-4.0 / MIT。
- 取得日期：2026-12-20。本机实测：无。
