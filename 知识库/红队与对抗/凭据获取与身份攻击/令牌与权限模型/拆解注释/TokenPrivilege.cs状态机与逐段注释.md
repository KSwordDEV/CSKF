# 拆解注释：`TokenPrivilege.cs` 状态机与逐段注释

对应原文：[TokenPrivilege.cs](../上游原文/Windows-classic-samples/Samples/Security/EffectiveAccessRights/cs/Utility/TokenPrivilege.cs)（833 行，命名空间 `Microsoft.Samples.DynamicAccessControl.Utility`）。它是 [EffectiveAccessRights 示例 README](../上游原文/Windows-classic-samples/Samples/Security/EffectiveAccessRights/README.md) 中的工具类，类注释第 31～33 行说明取自 MSDN Magazine 示例。来源 `microsoft/Windows-classic-samples` 提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT 许可。本文是独立中文注释，不修改原文、不编译运行；行号指归档原文。

## 1. 类在解决什么问题

启用/禁用某个特权（调用 `AdjustTokenPrivileges`）不是一次无状态的开关操作：它修改的是**当前线程的有效令牌**，API 通过 `PreviousState` 返回修改前状态，调用者必须记住这个状态并在之后恢复。该封装把四件事组合在一起：

1. **名称 → LUID**：`LookupPrivilegeValue` 的缓存（第 96～171 行）。
2. **线程令牌**：若线程当前没有模拟令牌，就复制进程令牌并以 `SecurityImpersonation` 级别设到线程上，随后可以 `RevertToSelf`（第 175～373 行）。
3. **引用计数与 TLS**：同一线程可多次包裹同一特权，通过 `LocalDataStoreSlot` 共享同一 `TlsContents`（第 37 行、第 339～354 行、第 610～620 行）。
4. **状态机**：`Enable()`/`Disable()` → `Revert()` / `Dispose()`，记录初始状态、是否改变以及是否必须恢复（第 44～50 行、第 377～561 行、第 565～722 行）。

## 2. 字段与对象生命周期（第 37～50 行）

```csharp
37: private static LocalDataStoreSlot tlsSlot = Thread.AllocateDataSlot();
44: private bool needToRevert = false;
45: private bool initialState = false;
46: private bool stateWasChanged = false;
47: private Win32.LUID luid;
48: private readonly Thread currentThread = Thread.CurrentThread;
49: private TlsContents tlsContents = null;
50: private bool disposed = false;
```

- `tlsSlot` 是进程内全局命名槽，按线程隔离保存 `TlsContents`。
- `currentThread` 在构造时捕获；`Enable`/`Disable`/`Revert` 都校验当前线程（第 418～421、573～576 行）。特权状态属于线程令牌，跨线程调用会操作到另一个线程的令牌，因此直接抛 `InvalidOperationException`。
- `luid` 在构造时通过 `LuidFromPrivilege(privilegeName)` 解析（第 377～385 行）；特权名非法会在此处失败。
- `needToRevert` 的语义是“线程令牌可能已被改变或曾被临时模拟，因此对象还需要恢复”。它为 `true` 时禁止再次 `Enable`/`Disable`（第 582～585 行），必须 `Revert()`。
- `disposed` 在 `Dispose` 中设置（第 541～561 行），但 `ToggleState`/`Revert` 入口没有检查它；静态阅读时注意：若对已释放对象再次 `Enable`，可能读到已被清理的 TLS 内容。这不是线程安全保证的一部分，属于示例代码的生命周期限制。

## 3. 特权名常量（第 54～85 行）

32 个 `public const string` 保存 Win32 特权名，如 `Debug = "SeDebugPrivilege"`、`Impersonate = "SeImpersonatePrivilege"`、`AssignPrimaryToken = "SeAssignPrimaryTokenPrivilege"`、`Backup`/`Restore`、`Security`、`TakeOwnership`、`CreateToken` 等。常量同时充当 `HybridDictionary privileges` 的反向表：在 `ToggleState` 抛 `PrivilegeNotHeldException` 时用 `privileges[this.luid]` 取回名称（第 677～678 行）。

这些常量只是名称字符串，不代表进程一定拥有该特权；实际是否拥有由 `AdjustTokenPrivileges` 的 `ERROR_NOT_ALL_ASSIGNED` 体现。

## 4. `LuidFromPrivilege`（第 96～171 行）：两级缓存 + 读写锁

流程：

1. 取 `privilegeLock` 读锁，在 `luids` 字典中查名称；命中则释放读锁返回（第 102～117 行附近）。
2. 未命中时调用 `LookupPrivilegeValue(null, privilege, ref luid)`（第 122 行）。查询本机系统特权名，不依赖特定账户。
3. 失败时按错误码映射：`ERROR_NOT_ENOUGH_MEMORY` → `InsufficientMemoryException`；`ERROR_ACCESS_DENIED`/`ERROR_CANT_OPEN_ANONYMOUS` → `UnauthorizedAccessException`；`ERROR_NO_SUCH_PRIVILEGE` → `Win32Exception`（第 126～145 行，具体异常文本见原文）。
4. 成功后释放读锁，取写锁，把名称/LUID 以一致方式写入两个字典（第 148～170 行）；`finally` 根据锁持有标志释放，避免异常路径留锁。

注意读锁期间不能升级为写锁（`ReaderWriterLock` 的升级需 `UpgradeToWriterLock`），代码是显式先释放读锁再取写锁；另一个线程可能在间隙写入同一项，但结果幂等，只是重复查询/覆盖。

## 5. `TlsContents`（第 175～373 行）：线程令牌的来源

### 5.1 构造（第 185～304 行）

原文关键片段：

```csharp
217: if (!NativeMethods.OpenThreadToken(NativeMethods.GetCurrentThread(),
218:                                      TokenAccessLevels.Query
219:                                    | TokenAccessLevels.AdjustPrivileges,
220:                                    true,
221:                                    ref this.threadHandle))
222: {
227:     if (error != Win32Error.ERROR_NO_TOKEN)
228:     {
229:         success = false;
230:     }
232:     if (success)
236:     if (!NativeMethods.DuplicateTokenEx(processHandle,
237:                                           TokenAccessLevels.Impersonate
238:                                         | TokenAccessLevels.Query
239:                                         | TokenAccessLevels.AdjustPrivileges,
240:                                         IntPtr.Zero,
241:                                         TokenImpersonationLevel.Impersonation,
242:                                         NativeMethods.TokenType.Impersonation,
243:                                         ref this.threadHandle))
```

逐步解释：

- **进程令牌缓存**（第 191～206 行）：静态 `processHandle` 首次使用时在 `lock (syncRoot)` 下以 `TokenAccessLevels.Duplicate` 打开当前进程令牌（第 197～199 行为 `OpenProcessToken`），失败把错误存入 `cachingError` 并令 `success = false`。该句柄是进程级静态单例，直到进程退出都不显式关闭；`SafeTokenHandle` 终结器负责最终释放。
- **优先用已有线程令牌**（第 217～221 行）：`OpenThreadToken` 以 `OpenAsSelf = true` 打开，请求 `Query | AdjustPrivileges`。如果线程正在模拟（例如服务端模拟客户端），不会丢弃现有模拟，而是在该模拟令牌上调整特权。
- **仅在 `ERROR_NO_TOKEN` 时复制进程令牌**（第 227～230 行）：错误不是 `ERROR_NO_TOKEN`（例如缓存进程令牌失败、访问被拒）时置 `success = false`，不会错误降级。成功分支中错误清零。
- **`DuplicateTokenEx`**（第 236～243 行）：从进程主令牌复制一个 `TokenType.Impersonation` 令牌，请求 `Impersonate | Query | AdjustPrivileges`，模拟级别 `TokenImpersonationLevel.Impersonation`。这是把“进程主令牌”变成“可设到线程的模拟令牌”的必要步骤；不能直接把主令牌 `SetThreadToken`。
- **设到线程**（第 252 行）：`SetThreadToken(HANDLE.Zero, this.threadHandle)`，`IntPtr.Zero` 表示当前线程。成功后 `isImpersonating = true`（第 265 行），这意味着后续必须 `RevertToSelf`，否则线程会停留在模拟上下文。
- **失败清理**（第 278～284 行 `finally`）：`success` 为假时调用 `Dispose()`，释放已打开的 `threadHandle`；若前面已设置模拟令牌但后来失败（通常 SetThreadToken 失败不会留下新令牌），由 `isImpersonating` 决定是否恢复。
- **错误映射**（第 286～303 行）：`ERROR_NOT_ENOUGH_MEMORY` → `InsufficientMemoryException`；`ERROR_CANT_OPEN_ANONYMOUS` 归入 `ERROR_ACCESS_DENIED` → `UnauthorizedAccessException`；其他非零 → `Win32Exception`。`ERROR_CANT_OPEN_ANONYMOUS` 发生在匿名模拟级别（权限过窄）无法打开线程令牌时。

### 5.2 释放与引用计数（第 306～359 行）

- `~TlsContents()` 调 `Dispose(false)`（第 306～309 行）。
- `Dispose(bool disposing)`（第 319～335 行）：仅在 `disposing == true` 时释放 `threadHandle` 并置空；只要 `isImpersonating` 为真就 `RevertToSelf()` 并把标志清零。终结器路径不访问托管 `SafeTokenHandle.Dispose`，但恢复线程令牌本身是无条件执行的。
- `IncrementReferenceCount` 简单加一（第 339～342 行）；`DecrementReferenceCount` 减到 0 时调用 `Dispose()`（第 344～354 行）。这意味着同一线程外层先 `Revert` 时，引用计数未必归零，真正 `RevertToSelf` 发生在最后一次释放。

## 6. `Enable`、`Disable`、`RunWithPrivilege`、`Dispose`（第 393～561 行）

- `Enable()` 调 `ToggleState(true)`；`Disable()` 调 `ToggleState(false)`（第 396～407 行）。两者标注 `ReliabilityContract(WillNotCorruptState, MayFail)`。
- `RunWithPrivilege(string privilege, bool enabled, PrivilegedCallback callback, object state)`（第 509～537 行）：检查回调非空；`using (TokenPrivilege p = new TokenPrivilege(privilege))`，在受约束执行区（`PrepareConstrainedRegions` + `try/finally`）中先 `Enable`/`Disable`，再调用回调，`finally` 中 `p.Revert()`。即使回调抛异常，也会在同线程恢复特权。
- `Dispose()`（第 541～561 行）：若 disposed 直接返回；设 `disposed = true`；若 `tlsContents != null` 则 `Dispose()` 它并把字段置空；若有 `currentThread` 引用（终结器可能运行在其他线程）则通过 `Thread` 引用做清理逻辑（具体见原文 541～561 行）；`GC.SuppressFinalize(this)`。**注意**：直接调用 `Dispose()` 时，若 `tlsContents` 的引用计数不为 0（嵌套对象），直接 `Dispose` 会绕过引用计数语义；正常使用应优先 `Revert()`，或依赖 `using` 的最后一次对象。
- 相关析构函数 `~TokenPrivilege()` 调 `Dispose(false)`（第 387～390 行）；终结器不在创建线程上运行，所以它不能直接调用依赖线程关联的 `Revert`，而是走 `Dispose` 的跨线程清理路径。

## 7. `ToggleState`（第 565～695 行）：核心状态机

原文关键片段：

```csharp
573: if (!this.currentThread.Equals(Thread.CurrentThread))
574: {
575:     throw new InvalidOperationException("Operation must take place on the thread that created the object");
576: }
582: if (this.NeedToRevert)
583: {
584:     throw new InvalidOperationException("Must revert the privilege prior to attempting this operation");
585: }
635: bool fResult = NativeMethods.AdjustTokenPrivileges(this.tlsContents.ThreadHandle,
636:                                                    false,
637:                                                    ref newState,
638:                                                    (uint)Marshal.SizeOf(previousState),
639:                                                    ref previousState,
640:                                                    ref previousSize);
642: error = Marshal.GetLastWin32Error();
644: if (fResult && error != Win32Error.ERROR_NOT_ALL_ASSIGNED)
```

流程拆解：

1. **线程与重入检查**（第 573～585 行）：跨线程或 `needToRevert` 已为真都抛异常。
2. **准备非中断区**（第 592～602 行）：`PrepareConstrainedRegions()` 后使用空 `try`，把所有实际操作放进 `finally` 块，以尽量保证在受限执行区中分配/释放关键资源后不被打断。
3. **取 TLS 共享状态**（第 610～620 行）：`Thread.GetData(tlsSlot)`；为空则 `new TlsContents()` 并 `Thread.SetData`，否则 `IncrementReferenceCount()`。
4. **构造 `TOKEN_PRIVILEGE`**（第 622～627 行）：`PrivilegeCount = 1`，`Luid = this.luid`，`Attributes = enable ? Enabled : Disabled`。即使要“禁用”也仍然调用 `AdjustTokenPrivileges` 并传入 `Disabled` 属性，不是删掉特权项。
5. **调用并取 last-error**（第 635～642 行）：`AdjustTokenPrivileges(ThreadHandle, /*DisableAllPrivileges=*/false, ref newState, sizeof(previousState), ref previousState, ref previousSize)`。第 3 参数 `false` 表示“只调整列出的特权”，不清除其他特权。`previousState` 用于拿回之前属性；由于 `newState.PrivilegeCount = 1`，缓冲区只需一个 `TOKEN_PRIVILEGE`。
6. **成功判定**（第 644 行）：只有 `fResult == true` **且** `GetLastWin32Error() != ERROR_NOT_ALL_ASSIGNED` 才算成功。`AdjustTokenPrivileges` 在“调用返回成功、但令牌并未拥有所请求特权”时正是返回 `TRUE` + `ERROR_NOT_ALL_ASSIGNED`，封装把它当失败，而不是误报成功。
7. **记录初始状态**（第 650～651 行）：`initialState = (previousState.Privilege.Attributes & Enabled) != 0`。若 `previousSize` 为 0 或结构没过 `LUID` 匹配校验，此属性可能为 0，但调用方要求的特权是单个，正常会返回。
8. **判断是否真的改变**（第 657 行）：`stateWasChanged = (initialState != enable)`。例如本来已启用又 `Enable()`，`stateWasChanged=false`。
9. **判断是否要恢复**（第 663 行）：`needToRevert = tlsContents.IsImpersonating || stateWasChanged`。若本次只是复制进程令牌到线程上（`IsImpersonating=true`），哪怕本来已启用也必须恢复（回 `RevertToSelf`）；若在已有线程令牌上且状态未变，则无需保持对象去恢复。
10. **失败/无需恢复时的清理**（第 666～672 行 `finally`）：`!needToRevert` 时调用 `Reset()`，减少 TLS 引用计数，归零则从 TLS 槽移除。注意此时 `ToggleState` 末尾可能仍会因 `ERROR_NOT_ALL_ASSIGNED` 抛异常（第 675～678 行），但 TLS 已清理。
11. **错误映射**（第 675～693 行）：`ERROR_NOT_ALL_ASSIGNED` → `PrivilegeNotHeldException`（带特权名）；`ERROR_NOT_ENOUGH_MEMORY` → `InsufficientMemoryException`；`ERROR_CANT_OPEN_ANONYMOUS` 转 `ERROR_ACCESS_DENIED` → `UnauthorizedAccessException`；其余非零 → `Win32Exception(error)`；`ERROR_SUCCESS` 不抛。

静态观察：若 `AdjustTokenPrivileges` 返回 `TRUE` + `ERROR_SUCCESS`，但 `previousSize` 因为某些原因小于预期，代码没有检查 `previousSize == sizeof(TOKEN_PRIVILEGE)` 就直接读取 `previousState.Privilege.Attributes`。对本例固定单特权缓冲区而言通常是安全的；检测/监控重写时建议保留长度校验。

## 8. `Revert`（第 410～500 行）：恢复令牌与特权状态

原文关键片段：

```csharp
418: if (!this.currentThread.Equals(Thread.CurrentThread))
419: {
420:     throw new InvalidOperationException("Operation must take place on the thread that created the object");
421: }
423: if (!this.NeedToRevert)
424: {
425:     return;
426: }
453: if (this.stateWasChanged &&
454:     (this.tlsContents.ReferenceCountValue > 1 ||
455:     !this.tlsContents.IsImpersonating))
456: {
467:     if (!NativeMethods.AdjustTokenPrivileges(this.tlsContents.ThreadHandle,
468:                                              false,
469:                                              ref newState,
470:                                              (uint)Marshal.SizeOf(previousState),
471:                                              ref previousState,
472:                                              ref previousSize))
473:     {
474:         error = Marshal.GetLastWin32Error();
475:         success = false;
476:     }
477: }
481: if (success)
482: {
483:     this.Reset();
484: }
```

注释要点：

- 第 418～426 行：必须在创建线程调用；`NeedToRevert == false` 直接返回，避免无意义操作。
- 恢复逻辑包在 `PrepareConstrainedRegions` + `try/finally` 中（第 432～486 行），异常/中止场景尽量执行恢复。
- **何时用 `AdjustTokenPrivileges` 恢复**（第 449～456 行的注释与条件）：只有当 `stateWasChanged` 为真且“存在嵌套引用（引用计数 > 1）或当前不是模拟状态”时才恢复初始特权。若引用计数为 1 且当前正在模拟，`RevertToSelf` 会销毁整条线程令牌，恢复单个特权既无意义也可能失败，所以跳过 API 直接回自身。
- 恢复时构造的属性由 `initialState` 决定（第 460～462 行）：初始启用就 `Enabled`，否则 `Disabled`。
- **失败处理**：若 `AdjustTokenPrivileges` 返回 `FALSE`，`success=false`，不会 `Reset`，`needToRevert` 仍为真，调用者可修正条件后重试 `Revert()`；随后按 `error` 在第 488～499 行抛 `InsufficientMemoryException`/`UnauthorizedAccessException`/`Win32Exception`。
- **成功**：无论是否调用过 `AdjustTokenPrivileges`，调用 `Reset()`（第 481～483 行）。`Reset` 把 `stateWasChanged`/`initialState`/`needToRevert` 清零，减少引用；归零时清字段和 TLS 槽（第 709～719 行）。`DecrementReferenceCount()` 在归零时会调用 `TlsContents.Dispose()`，这里是真正执行 `RevertToSelf` 的地方。

## 9. P/Invoke 常量（第 726～830 行，摘录）

```csharp
730: public enum PrivilegeAttribute : uint
732: { Disabled = 0x00000000,
733:   EnabledByDefault = 0x00000001,
734:   Enabled = 0x00000002,
735:   Removed = 0x00000004,
736:   UsedForAccess = 0x80000000 }
```

- `Disabled = 0x0`、`EnabledByDefault = 0x1`、`Enabled = 0x2`、`Removed = 0x4`、`UsedForAccess = 0x80000000`。本节与 [MyToken.cpp 注释](MyToken.cpp逐函数注释与行号对照.md) 第 6.5 节互相补充：`MyToken` 只打印 `Attributes` 原始数字，此封装把它按位解释。
- `TOKEN_PRIVILEGE` 结构体序列化为 `PrivilegeCount` + 一个 `LUID_AND_ATTRIBUTES`；`AdjustTokenPrivileges` 的最后两个参数是 `PreviousState` 与 `ReturnLength`，调用时必须传入前者的 `sizeof` 才能拿回旧属性。
- 其余 `LookupPrivilegeValue`、`OpenProcessToken`、`OpenThreadToken`、`DuplicateTokenEx`、`SetThreadToken`、`RevertToSelf`、`GetCurrentProcess`、`GetCurrentThread` 声明均指向 `advapi32.dll`；`TokenAccessLevels`/`TokenImpersonationLevel`/`TokenType` 用外部枚举表达位掩码，避免手写数值。

## 10. 对检测与攻击面理解的提示

1. 该封装会把原本没有线程令牌的线程临时变成模拟线程（`TokenImpersonationLevel.Impersonation`），即使只是 `Enable()` 一个本来已启用的特权也可能触发此路径；ETW/Sysmon 上看到的线程令牌变化、`AdjustTokenPrivileges` 调用及 `ERROR_NOT_ALL_ASSIGNED` 都应结合“是否只是 RAII 包装”判断。
2. `ERROR_NOT_ALL_ASSIGNED` 用例说明：`AdjustTokenPrivileges` 的布尔返回值不足以保证权利变更，监控/测试必须同时读取 last-error。
3. `TlsContents.isImpersonating` 与引用计数解释了一个常被忽略的行为：嵌套调用 `Revert` 只在最外层释放时 `RevertToSelf`，因此检测线程令牌回退的时间点应以最终 TLS 引用归零为准，不能只看单次调用。

## 来源、版本与许可

- 原文：`Samples/Security/EffectiveAccessRights/cs/Utility/TokenPrivilege.cs`，来源 `microsoft/Windows-classic-samples` 固定提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`。
- 许可：MIT，许可全文见 [Windows-classic-samples/LICENSE](../上游原文/Windows-classic-samples/LICENSE)。本文仅摘引片段并写中文注释，未改原文；取得日期 2026-12-20。
- 证据状态：静态阅读与行号核对；未编译、未运行。
