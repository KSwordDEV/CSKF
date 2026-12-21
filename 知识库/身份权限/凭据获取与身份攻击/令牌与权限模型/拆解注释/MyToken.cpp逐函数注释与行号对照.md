# 拆解注释：`MyToken.cpp` 逐函数注释与行号对照

对应原文：[MyToken.cpp](../上游原文/Windows-classic-samples/Samples/Win7Samples/security/authorization/mytoken/MyToken.cpp)（624 行）与同目录 [Readme.txt](../上游原文/Windows-classic-samples/Samples/Win7Samples/security/authorization/mytoken/Readme.txt)。本文是另页中文注释，不修改原文；行号均指归档的 `MyToken.cpp`。示例来源为 `microsoft/Windows-classic-samples` 提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT 许可；未编译、未运行。

## 1. 程序入口与整体流程

`wmain()`（621～624 行）只调用 `DisplayCallerAccessTokenInformation()`。整个程序不做任何写入或特权启用，只读取当前调用者的令牌并打印七类信息。顶层流程：

1. 先尝试 `OpenThreadToken`，判断当前线程是否在模拟；失败且为 `ERROR_NO_TOKEN` 时回退到进程主令牌（595～619 行）。
2. 依次查询并显示用户、所有者、主组、统计、令牌来源、组、特权（557～593 行）。每个 `Display*` 都通过 `RetrieveTokenInformationClass` 走两阶段 `GetTokenInformation`（96～156 行）。
3. 解析 SID/LUID 时按需两阶段查询名称（158～344 行）。任一显示步骤失败即提前返回 `FALSE`，随后仍会 `CloseHandle(hToken)`。

## 2. `DisplayCallerAccessTokenInformation`（595～619 行）：选择线程令牌还是进程令牌

原文关键片段：

```cpp
600:    // Use OpenThreadToken() API first, to determine
601:    // if the calling thread is running under impersonation
602:    bResult = OpenThreadToken(GetCurrentThread(),
603:       TOKEN_QUERY | TOKEN_QUERY_SOURCE, TRUE, &hToken);
604:    if (bResult == FALSE && GetLastError() == ERROR_NO_TOKEN)
605:    {
606:       // Otherwise, use process access token
607:       bResult = OpenProcessToken(GetCurrentProcess(),
608:          TOKEN_QUERY | TOKEN_QUERY_SOURCE, &hToken);
609:    }
```

注释要点：

- 第 600～603 行先查线程令牌。第 3 个参数 `OpenAsSelf = TRUE` 表示：打开令牌对象时的访问检查按进程主安全上下文执行，而不是按当前线程模拟令牌执行；返回的句柄仍指向线程的模拟令牌。这是为了在低权限客户端模拟期间仍能凭进程自身权限打开线程令牌，常见于服务端代码；此处调用者线程未模拟时会直接因 `ERROR_NO_TOKEN` 失败。
- 第 604 行把回退条件收紧为 `ERROR_NO_TOKEN`。`ERROR_NO_TOKEN` 的含义是“线程当前没有模拟令牌”；如果错误是 `ERROR_ACCESS_DENIED`（例如进程无权以 `TOKEN_QUERY` 打开令牌对象），程序不会回退，而是走第 616 行打印失败。这个区分很重要：否则会把权限拒绝误报成“进程令牌信息”。
- 第 607～608 行改用 `OpenProcessToken(GetCurrentProcess(), ...)`，请求的最小权限只有 `TOKEN_QUERY` 与 `TOKEN_QUERY_SOURCE`，不含 `TOKEN_ADJUST_PRIVILEGES` 等修改权限，符合只读工具目的。
- 第 610～614 行：打开成功后调用 `DisplayTokenInformation(hToken)`，无论显示函数成败都会 `CloseHandle(hToken)`。若 `DisplayTokenInformation` 失败，`bResult` 变 `FALSE`，但程序不会打印失败原因（第 615～616 行的 `else` 只覆盖打开失败）；函数返回值只供上层判断。
- 第 616 行打印的是当时 `GetLastError()`；若第二轮循环中某次成功调用改变了 last-error，文本可能不准确，这是示例级诊断代码的局限。

## 3. `RetrieveTokenInformationClass`（96～156 行）：两阶段查询与异常安全释放

原文关键片段：

```cpp
112:       GetTokenInformation(
113:             hToken,
114:             InfoClass,
115:             NULL,
116:             *lpdwSize, lpdwSize);
117:       if (GetLastError() != ERROR_INSUFFICIENT_BUFFER)
118:       {
119:          MyPrintf(L"GetTokenInformation failed with %d\n", GetLastError());
120:          __leave;
121:       }
122: 
126:       pInfo = LocalAlloc(LPTR, *lpdwSize);
```

注释要点：

- 第 106 行先把 `*lpdwSize` 清零；第一次 `GetTokenInformation`（112～116 行）传 `NULL` 与 0，用来探测所需大小。Windows 此时的正常结果就是返回 `FALSE` 且 last-error 为 `ERROR_INSUFFICIENT_BUFFER`，所以第 117～121 行不能按“返回 FALSE 即失败”处理，而是检查错误码。若令牌类不支持或权限不足，错误码不是 `ERROR_INSUFFICIENT_BUFFER`，函数记录错误并 `__leave`。
- 第 126 行 `LocalAlloc(LPTR, *lpdwSize)`：`LPTR` 等价于 `LMEM_FIXED | LMEM_ZEROINIT`，得到固定内存并清零；返回值由调用者在显示后 `LocalFree`。
- 第 129～130 行分配失败只打印并 `__leave`。第 131～156 行的 `__try/__finally` 框架保证无论第二次 `GetTokenInformation` 成功与否都释放 `pInfo`；成功时把指针返回给调用者，失败时在 `__finally` 释放后返回 `NULL`。
- 第 133～145 行（第二次调用）传 `pInfo`、`*lpdwSize` 与 `&dwSize`（返回长度）；若由于两次调用间令牌变化而再次返回 `ERROR_INSUFFICIENT_BUFFER`，本函数直接走失败分支，不重试。这是示例可改进处，不是 API 缺陷。
- 使用 `__try/__finally` 而非 C++ RAII 是 Win32 示例风格；`__leave` 跳到 `__finally`，不跳过清理。

各调用点传入的 `TOKEN_INFORMATION_CLASS` 与期望返回结构见后文展示函数。

## 4. `ConvertBinarySidToName`（158～292 行）：SID 到 `DOMAIN\ACCOUNT`

原文关键片段：

```cpp
180:       // If the SID cannot be resolved, LookupAccountSid will fail with
181:       // ERROR_NONE_MAPPED
182:       if (GetLastError() == ERROR_NONE_MAPPED)
183:       {
184:          LPWSTR pNoneMappedString = L"NONE_MAPPED";
185: 
186:          dwAccountNameSize = sizeof(L"NONE_MAPPED")/sizeof(WCHAR);
187:          pAccountName = (LPWSTR)LocalAlloc(LPTR, dwAccountNameSize * sizeof(WCHAR));
...
193:          hr = StringCchCopy(pAccountName, dwAccountNameSize, pNoneMappedString);
...
200:          dwDomainNameSize = 0;
201:          pDomainName = NULL;
202:       }
203:       else if (GetLastError() == ERROR_INSUFFICIENT_BUFFER)
204:       {
205:          pAccountName = (LPWSTR)LocalAlloc(LPTR, dwAccountNameSize * sizeof(WCHAR));
212:          pDomainName = (LPWSTR)LocalAlloc(LPTR, dwDomainNameSize * sizeof(WCHAR));
```

注释要点：

- 第 172～179 行以 `NULL` 系统名在本机查询，先传空账户/域缓冲区取得所需字符数。正常失败码是 `ERROR_INSUFFICIENT_BUFFER`，此时第 203～216 行按字符数乘 `sizeof(WCHAR)` 分配并再次调用 `LookupAccountSid`。注意代码用的是字符计数返回值，分配时乘 `sizeof(WCHAR)`，单位正确。
- 第 182～202 行是专门处理“SID 合法但无法映射成账户名”。`ERROR_NONE_MAPPED` 常见于登录 SID 或已删除/无法解析的 SID。示例没有把这种 SID 当错误，而是用占位字符串 `NONE_MAPPED` 显示。`sizeof(L"NONE_MAPPED")/sizeof(WCHAR)` 包含结尾 NUL，所以第 193 行 `StringCchCopy` 的目标容量参数与之匹配；域长度清零、域缓冲置 `NULL`，后面拼接时省略域前缀。
- 第 239～242 行计算拼接后长度：`域名长度 + 1（反斜杠） + 账户名长度 + 1（NUL）`。第 244 行一次性分配 `pDomainAndUserName`；第 251～275 行按顺序拷贝域、`\`、账户名，并优先用 `StringCchCopy`/`StringCchCat` 的有界版本，失败则 `__leave`。
- 第 279～289 行 `__finally` 无条件释放局部账户名与域缓冲；`pDomainAndUserName` 只在 `fSuccess == FALSE` 时释放，成功时所有权交给调用者（第 283～288 行注释）。调用者在该函数返回非 `NULL` 后必须 `LocalFree`，各 `Display*` 中的 `CheckAndLocalFree(pName)` 做了这一步（例如 512～516 行）。
- 潜在显示问题：若同名的域与账户均为空，拼接结果取决于 `dwDomainNameSize`；`NONE_MAPPED` 分支域长度被置 0，所以只显示账户名。域名非空时才加 `\`。

## 5. `ConvertLUIDToName`（294～344 行）

此函数同样采用“两次查询”模式：第一次以空名称缓冲调用 `LookupPrivilegeName(NULL, pLuid, NULL, &dwSize)`，得到长度后分配缓冲区再查。与 SID 查询不同，LUID 名称一般总能映射（只要该 LUID 在本机有效）；分配的内存同样在 `__finally` 中按成功/失败决定释放或交给调用者。此处不展开逐行，机制见第 4 节与 [机制与源码拆解.md](../机制与源码拆解.md) 第 3 节关于 LUID 跨机器变化的说明。

## 6. 七个展示函数（346～555 行）

### 6.1 用户、所有者、主组（346～431 行）

- `DisplayUserInfo`（346～373 行）：查询 `TokenUser`，把 `TOKEN_USER.User.Sid` 交给 `ConvertBinarySidToName`，成功则打印并释放名称；失败返回 `FALSE`。
- `DisplayOwnerInfo`（375～402 行）：查询 `TokenOwner`，显示默认所有者 SID 的名称。所有者 SID 影响新建对象默认所有者（以及访问控制语义），与当前用户 SID 不一定相同（例如服务进程或受限上下文）。
- `DisplayPrimaryGroupInfo`（404～431 行）：查询 `TokenPrimaryGroup`，显示主组 SID。主组主要供 POSIX 子系统等场景使用，不在普通 Windows DACL 访问检查中作为启用组参与。

### 6.2 令牌统计与类型（433～462 行）

原文关键片段：

```cpp
452:    MyPrintf(L"LUID for this instance of token %i64\n", pStatistics->TokenId);
453:    MyPrintf(L"LUID for this logon session     %i64\n", pStatistics->AuthenticationId);
454: 
455:    if (pStatistics->TokenType == TokenPrimary)
456:       MyPrintf(L"Token type is PRIMARY\n");
457:    else
458:       MyPrintf(L"Token type is IMPERSONATION\n");
```

注释：`TokenId` 标识令牌实例，`AuthenticationId` 标识登录会话；两者都是 `LUID`。第 455 行只区分 `TokenPrimary` 与“其他”（按 Win32 枚举即 `TokenImpersonation`），程序不打印模拟级别。结合第 2 节，若线程无模拟令牌，会显示 `PRIMARY`；若在模拟，则显示线程令牌对应的类型。检测/取证时应把这两个 LUID 与登录会话、令牌复制关系关联，而不是当作 SID。

### 6.3 令牌来源（464～489 行）

查询 `TokenSource` 得到 `TOKEN_SOURCE`，其中 `SourceName` 固定长度 `TOKEN_SOURCE_LENGTH`（8）且不保证 NUL 结尾，所以代码按固定长度逐字符处理而不是直接 `%s`。`SourceIdentifier` 为 `LUID`，用于标识来源组件/登录类型；示例打印了来源名称与标识符。`TokenSource` 可区分登录来源（例如会话管理器、服务控制器等），但不能等同为对方登录进程的 PID。

### 6.4 组信息（491～522 行）

原文关键片段：

```cpp
508:    for (i = 0; i < pGroupInfo->GroupCount; i++)
509:    {
510:       LPWSTR pName = NULL;
511: 
512:       pName = ConvertBinarySidToName(pGroupInfo->Groups[i].Sid);
513:       if (pName != NULL)
514:       {
515:          MyPrintf(L"SID %d Group: %s\n", i, pName);
516:          CheckAndLocalFree(pName);
517:       }
518:    }
```

注释要点：

- `TOKEN_GROUPS` 是“`GroupCount` 个 `SID_AND_ATTRIBUTES` 的数组”，`Groups[i].Sid` 只是 SID 指针，`Groups[i].Attributes` 才是启用/默认启用/deny-only/mandatory 等组属性。示例第 512～515 行只用 `Sid` 转名称，**完全跳过 `Attributes`**。因此显示为“Administrators”或某服务组的行，无法据此判断该组是否在访问检查中启用，也无法判断它是否 deny-only 或被限制 SID 二次检查拦截。
- 若 `ConvertBinarySidToName` 返回 `NULL`（如内存不足或 `LookupAccountSid` 其他错误），该行直接跳过；不会显示原始 SID 字符串。取证工具应至少打印 `ConvertSidToStringSid` 的 `S-1-...` 形式以避免丢失。
- 登录 SID 在此处通常显示 `NONE_MAPPED`（`Readme.txt` 第 27～29 行也提醒了这一点），它是每个登录会话唯一的组 SID，不应因为名字不可读就从检测特征中忽略；可以用其 SID 字符串/归属会话关联运行进程。

### 6.5 特权信息（524～555 行）

原文关键片段：

```cpp
541:    for (i = 0; i < pPrivileges->PrivilegeCount; i++)
542:    {
543:       LPWSTR pPrivilegeName = NULL;
544: 
545:       pPrivilegeName = ConvertLUIDToName(&(pPrivileges->Privileges[i].Luid));
546:       if (pPrivilegeName != NULL)
547:       {
548:          MyPrintf(L"%s - (attributes) %lu\n", pPrivilegeName, pPrivileges->Privileges[i].Attributes);
549:          CheckAndLocalFree(pPrivilegeName);
550:       }
551:    }
```

注释要点：

- 第 545 行把每个 `LUID_AND_ATTRIBUTES.Luid` 转为名称，第 548 行直接打印 `Attributes` 数值。示例本身不解析位标志；`Readme.txt` 第 36～39 行给出的简化约定是 1 = enabled、2 = enabled by default、3 = 两者。注意这里的“enabled by default”描述的是特权创建时的默认启用状态属性，不是“当前一定启用”。
- 按更完整的公开标志定义（例如 [TokenPrivilege.cs](../上游原文/Windows-classic-samples/Samples/Security/EffectiveAccessRights/cs/Utility/TokenPrivilege.cs) 第 730～737 行的枚举：`Disabled = 0`、`EnabledByDefault = 0x1`、`Enabled = 0x2`、`Removed = 0x4`、`UsedForAccess = 0x80000000`），读取工具应把 `Attributes & 0x2` 作为当前启用位，把 `0x1`、`0x4`、`0x80000000` 分别记录。`Removed` 与 `UsedForAccess` 在早期 `MyToken` 示例的说明中没有展开。
- 第 546 行若 `ConvertLUIDToName` 失败就跳过该条；检测中不可把“未打印”当作“令牌无此特权”。

## 7. 对检测与模型理解的直接意义

1. **只读采集的边界**：`MyToken.cpp` 能显示令牌类型、登录/令牌 LUID、用户/所有者/组/特权名称，但不能显示组 `Attributes`、限制 SID、完整性 SID、模拟级别与 `TOKEN_MANDATORY_POLICY`。这些恰恰是判断“组是否实际启用”“deny-only 是否生效”“MIC 是否拦写”的关键。写检测采集器时应补齐这些 `TokenInformationClass`（`TokenGroups` 的属性、`TokenRestrictedSids`、`TokenIntegrityLevel`、`TokenImpersonationLevel`、`TokenMandatoryPolicy`），并在输出中区分“名称不可解析”和“权限未启用”。
2. **线程 vs 进程的观测差异**：只调用 `OpenProcessToken` 会把模拟线程误报为进程自身令牌；先 `OpenThreadToken` 再在 `ERROR_NO_TOKEN` 时回退，才能正确区分。服务器模拟客户端时，线程令牌的 `AuthenticationId` 与进程主令牌不同，`TokenType` 也不同。
3. **错误码不是噪声**：`ERROR_NO_TOKEN`、`ERROR_ACCESS_DENIED`、`ERROR_INSUFFICIENT_BUFFER`、`ERROR_NONE_MAPPED`、`ERROR_NOT_ALL_ASSIGNED` 各自对应不同状态；检测脚本按错误码分支，避免把“无权读取/无模拟”静默当成“无特权”。

## 来源、版本与许可

- 原文：`Samples/Win7Samples/security/authorization/mytoken/MyToken.cpp`（624 行）、`Readme.txt`，来自 [microsoft/Windows-classic-samples](../上游原文/Windows-classic-samples/LICENSE) 提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`。
- 许可：MIT（`Copyright (c) Microsoft Corporation`），许可全文随 [Windows-classic-samples/LICENSE](../上游原文/Windows-classic-samples/LICENSE) 保存。本文仅引用片段并另写中文注释，未改写原文；取得日期 2026-12-20。
- 证据状态：静态阅读与行号核对；未编译、未运行示例。
