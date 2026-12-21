# 拆解注释：PowerShell `AmsiUtils` 初始化与扫描路径

- 原文件：`上游原文/PowerShell/src/System.Management.Automation/security/SecuritySupport.cs`
- 行范围：1339–1598（`AmsiUtils` 静态构造、`Init`、`ScanContent`/`WinScanContent`、`ReportContent`/`WinReportContent`、`CheckAmsiInit`），1600–1680（清理与静态字段），1682–1771（`AmsiNativeMethods` 的 P/Invoke 声明）
- 上游：PowerShell/PowerShell，commit `6460b241f9291c850a0df92000b3544191739748`，MIT 许可（`上游原文/PowerShell/LICENSE.txt`）
- 说明：下方“原行”编号对应上游文件行号；代码为节选，未改动内容，注释为整理者所加。仅静态阅读，未在 PowerShell 中执行任何片段。

## 1. 静态构造函数（1341–1357）

```csharp
static AmsiUtils()
{
#if !UNIX
    try
    {
        s_amsiInitFailed = !CheckAmsiInit();          // 原行 1346
    }
    catch (DllNotFoundException)
    {
        PSEtwLog.LogAmsiUtilStateEvent("DllNotFoundException", $"{s_amsiContext}-{s_amsiSession}"); // 1350
        s_amsiInitFailed = true;                     // 1351
        return;
    }
    PSEtwLog.LogAmsiUtilStateEvent($"init-{s_amsiInitFailed}", $"{s_amsiContext}-{s_amsiSession}"); // 1355
#endif
}
```

- 第一次碰到 `AmsiUtils` 任何成员时触发。`CheckAmsiInit()` 会去加载 `amsi.dll` 并调 `AmsiInitialize`/`AmsiOpenSession`，其返回值取反后写入 `s_amsiInitFailed`。
- 关键点：**初始化失败被吸收成“永远返回 AMSI_RESULT_NOT_DETECTED”的状态**，而不是抛错。`DllNotFoundException`（例如 `amsi.dll` 不存在或 `DllImport` 解析不到导出）同样被吞掉并把 `s_amsiInitFailed` 置 `true`。后续所有 `ScanContent` 调用在 1421 行直接短路。这是“降级”语义在 PowerShell 侧的第一个落点：AMSI 不可用时 PowerShell 不会拒绝脚本，只是不扫描。
- `LogAmsiUtilStateEvent` 把结果发到 PowerShell 的 ETW，state 字符串是 `init-False`（初始化成功）或 `init-True`（失败/被降级），context 是“上下文指针-会话指针”。事件号为 `PSEventId.Amsi_Init`、Analytic 通道，见 [PowerShell-CompiledScriptBlock安全校验与ETW注释.md](PowerShell-CompiledScriptBlock安全校验与ETW注释.md)。

## 2. `Init()` 与 `CheckAmsiInit()`（1359–1382、1570–1598）

```csharp
appName = string.Concat("PowerShell_", Environment.ProcessPath, "_", PSVersionInfo.ProductVersion); // 1368
...
AppDomain.CurrentDomain.ProcessExit += CurrentDomain_ProcessExit;   // 1377
var hr = AmsiNativeMethods.AmsiInitialize(appName, ref s_amsiContext); // 1379
```

```csharp
if (s_amsiContext == IntPtr.Zero)
{
    int hr = Init();
    if (!Utils.Succeeded(hr)) return false;        // 1576–1581
}
if (s_amsiSession == IntPtr.Zero)
{
    int hr = AmsiNativeMethods.AmsiOpenSession(s_amsiContext, ref s_amsiSession); // 1588
    AmsiInitialized = true;
    if (!Utils.Succeeded(hr)) return false;        // 1591–1594
}
return true;
```

- 应用名（`AMSI_ATTRIBUTE_APP_NAME`）形如 `PowerShell_C:\Program Files\PowerShell\7\pwsh.exe_7.x.y`，安全产品在 AMSI 提供程序里拿到的就是这一串，可据此识别调用方进程；1368 行 `Environment.ProcessPath` 取不到时回退到进程名（1374）。
- `AmsiInitialize` 只调一次，`s_amsiContext` 非零即认为已初始化；`AmsiOpenSession` 在会话指针为零时才调。两者共用 `s_amsiLockObject`（1363）保证并发安全。
- 注册 `ProcessExit` 让宿主正常退出时 `AmsiUninitialize`（1600–1606、1655–1676），并清空 `s_amsiContext`/`s_amsiSession`。若进程直接被杀，这一步不会发生，但 `amsi.dll` 是进程内组件，无外部状态残留。
- 失败条件：`AmsiInitialize` 返回失败 HRESULT → `CheckAmsiInit` 返回 `false` → 静态构造把 `s_amsiInitFailed=true`。此后不会再尝试初始化。

## 3. `ScanContent` → `WinScanContent`（1392–1483）

```csharp
const string EICAR_STRING = "X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"; // 1411
if (InternalTestHooks.UseDebugAmsiImplementation)                              // 1412
{
    if (content.Contains(EICAR_STRING, StringComparison.Ordinal))             // 1414
        return ...AMSI_RESULT_DETECTED;
}
if (s_amsiInitFailed)                                                          // 1421
{
    PSEtwLog.LogAmsiUtilStateEvent("ScanContent-InitFail", ...);              // 1423
    return ...AMSI_RESULT_NOT_DETECTED;                                       // 1424
}
```

```csharp
lock (s_amsiLockObject)                                                        // 1427
{
    if (s_amsiInitFailed) { ...LogAmsiUtilStateEvent("ScanContent-InitFail", ...); return ...NOT_DETECTED; }
    try
    {
        if (!CheckAmsiInit()) return ...AMSI_RESULT_NOT_DETECTED;             // 1437–1440
        if (warmUp)
        {
            // 控制台启动时只做初始化和开会话，不扫描 (1444–1445)
            return ...AMSI_RESULT_NOT_DETECTED;                               // 1446
        }
        AmsiNativeMethods.AMSI_RESULT result = ...AMSI_RESULT_CLEAN;          // 1449
        unsafe
        {
            fixed (char* buffer = content)                                    // 1455
            {
                hr = AmsiNativeMethods.AmsiScanBuffer(
                    s_amsiContext, new IntPtr(buffer),
                    (uint)(content.Length * sizeof(char)),                    // 1461：长度是 UTF-16 字节数
                    sourceMetadata, s_amsiSession, ref result);               // 1458–1464
            }
        }
        if (!Utils.Succeeded(hr))                                             // 1468
        {
            // 失败时返回中性结果 AMSI_RESULT_NOT_DETECTED (1470)
            PSEtwLog.LogAmsiUtilStateEvent($"AmsiScanBuffer-{hr}", ...);      // 1471
            return ...AMSI_RESULT_NOT_DETECTED;                               // 1472
        }
        return result;                                                        // 1475
    }
    catch (DllNotFoundException)
    {
        ...LogAmsiUtilStateEvent("DllNotFoundException", ...);                // 1479
        return ...AMSI_RESULT_NOT_DETECTED;                                   // 1480
    }
}
```

- 被扫描的数据是 **UTF-16 脚本文本**，`length` 按 `content.Length * 2` 传字节数；`contentName` 来自 `CompiledScriptBlock` 的 `scriptExtent.File`，交互式输入时为空串（1406–1409）。
- `InternalTestHooks.UseDebugAmsiImplementation` 是测试钩子：置位后不调 `amsi.dll`，仅在文本包含 EICAR 字符串时直接返回 `DETECTED`；正常产品运行不置位。见 `上游原文/PowerShell/test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1`。
- **绕过机制的语言层解释**：PowerShell 只看两样东西——`hr`（HRESULT）和 `result`。1468 行若 `hr` 不成功（`FAILED(hr)`），直接返回 `NOT_DETECTED`，完全不看 `result`。所以把 `AmsiScanBuffer` 开头改成 `mov eax, 0x80070057; ret`（E_INVALIDARG）后，调用方（1458 行）拿到失败 HRESULT，PowerShell 就当作“未检出”，并在 ETW 里留一条 `AmsiScanBuffer-0x80070057` 的状态事件。同理，若 `result` 被写回为 `NOT_DETECTED` 而 `hr` 为 `S_OK`，也会放行。这就是“内存补丁”为什么在 PowerShell 里有效的最短解释，不需要任何未公开行为。
- `warmUp` 分支只在控制台启动预热时使用（`ConsoleHost` 侧调用 `WinScanContent(..., warmUp: true)` 的路径由 1442–1447 注释说明），初始化了 `amsi.dll` 但不产生扫描请求，故不触发提供程序。
- `WInScanContent` 在 1406–1409 处把 `null` 的 `sourceMetadata` 归一为空串，避免把空指针传给 `AmsiScanBuffer` 的 `LPCWSTR`。

## 4. `ReportContent` / `WinReportContent`（1491–1568）

```csharp
hr = AmsiNativeMethods.AmsiNotifyOperation(
    amsiContext: s_amsiContext, buffer: buffPtr,
    length: (uint)(content.Length * sizeof(char)),
    contentName: name, ref result);                                           // 1535–1540
if (Utils.Succeeded(hr))
{
    if (result == ...AMSI_RESULT_DETECTED)                                    // 1546
        throw new PSSecurityException(ParserStrings.ScriptContainedMaliciousContent); // 1549
    return true;
}
...
catch (DllNotFoundException) { s_amsiNotifyFailed = true; return false; }     // 1557–1561
catch (System.EntryPointNotFoundException) { s_amsiNotifyFailed = true; return false; } // 1562–1566
```

- 这是 `AmsiNotifyOperation` 的调用点（较新的 AMSI 导出）。`ReportContent` 用来把“不属于脚本扫描”的任意操作通知给提供程序，`AmsiNotifyOperation` 文档明确说它“不要求扫描”，参数里也没有 session。
- 只有 `result == AMSI_RESULT_DETECTED`（严格等于 32768）才会抛 `PSSecurityException`；其他高危值（1..32767）在这个分支不视为恶意。`catch EntryPointNotFoundException` 说明**旧版 `amsi.dll` 没有 `AmsiNotifyOperation` 导出时**，PowerShell 会永久禁用此路径（`s_amsiNotifyFailed=true`），不报错——这是版本差异直接体现在源码里的地方。
- 与 `WinScanContent` 的差别：`WinScanContent` 对 `!SUCCEEDED(hr)` 静默降级；`WinReportContent` 同样静默返回 `false`，不抛。

## 5. P/Invoke 声明（1682–1771）

```csharp
internal enum AMSI_RESULT
{
    AMSI_RESULT_CLEAN = 0,                        // 1687
    AMSI_RESULT_NOT_DETECTED = 1,                 // 1690
    AMSI_RESULT_BLOCKED_BY_ADMIN_BEGIN = 0x4000,  // 1693
    AMSI_RESULT_BLOCKED_BY_ADMIN_END = 0x4fff,    // 1694
    AMSI_RESULT_DETECTED = 32768,                 // 1697
}

[DefaultDllImportSearchPaths(DllImportSearchPath.System32)]                  // 1703
[DllImport("amsi.dll", EntryPoint = "AmsiScanBuffer", CallingConvention = CallingConvention.StdCall)] // 1736
internal static extern int AmsiScanBuffer(
    System.IntPtr amsiContext, System.IntPtr buffer, uint length,
    [In][MarshalAs(UnmanagedType.LPWStr)] string contentName,
    System.IntPtr amsiSession, ref AMSI_RESULT result);                       // 1737–1743
```

- 7 个导入：`AmsiInitialize`、`AmsiUninitialize`、`AmsiOpenSession`、`AmsiCloseSession`、`AmsiScanBuffer`、`AmsiNotifyOperation`、`AmsiScanString`（最后一个有声明未被调用）。全部是 `CallingConvention.StdCall`，与 `amsi.h` 的 `WINAPI` 一致。
- `[DefaultDllImportSearchPaths(DllImportSearchPath.System32)]` 每个声明都有：保证 `amsi.dll` 只从 `System32` 解析，阻止把同名 DLL 放到程序目录/当前目录做 DLL 劫持——这是 PowerShell 7 相对早期版本明确加的一层加固，用在“版本差异/防御”讨论中。
- `AMSI_RESULT` 的数值与 `amsi.h` 一致：`CLEAN=0`、`NOT_DETECTED=1`、管理策略区间 `0x4000..0x4fff`、`DETECTED=32768`。判恶意依据官方是 `AmsiResultIsMalware`（≥32768），PowerShell 这里用等号判断 `DETECTED`，用区间判断管理员阻断（见 `CompiledScriptBlock.cs:219-236`）。

## 6. 状态字段与清理（1608–1614、1619–1680）

```csharp
private static IntPtr s_amsiContext = IntPtr.Zero;      // 1608
private static IntPtr s_amsiSession = IntPtr.Zero;      // 1610
private static readonly bool s_amsiInitFailed = false;  // 1612：只由静态构造赋值，readonly
private static bool s_amsiNotifyFailed = false;         // 1613
private static readonly object s_amsiLockObject = new object(); // 1614
```

- `s_amsiInitFailed` 是 `readonly`，只能在静态构造中写一次；`s_amsiNotifyFailed` 是普通静态字段，可在运行中被 `WinReportContent` 置位。**“内存补丁”并非改写这些字段**：把 `amsi.dll` 函数入口打补丁是改原生代码，而补丁之外的另一类“无补丁”思路（公开文章中的 PatchlessAMSI 等，本库未归档）才是通过反射/CLR 手段去动这类静态状态；两者在观测面上的差别见 `检测映射.md`。
- `AmsiUninitializeCalled`、`AmsiInitialized`、`AmsiCleanedUp` 是 `public static` 布尔（1678–1680），供测试断言使用。`WinCloseSession`（1626–1643）在上下文和会话均非零时调 `AmsiCloseSession` 并把会话置零，下次检查时再开新会话。
