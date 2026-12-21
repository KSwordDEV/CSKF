# 原文对照：访问检查、模拟、命名管道与服务权限

本文把归档的 Microsoft Win32 概念/参考文档与两个 Windows-classic-samples 示例里的调用点并排对照。原文位于 [上游原文/win32](../上游原文/win32)（`MicrosoftDocs/win32` 固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0），示例位于 [上游原文/Windows-classic-samples](../上游原文/Windows-classic-samples)（提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT）。下面引用英文为原文摘录，说明为另写中文注释；不修改原文。证据状态：静态阅读，未编译/未运行。

## 1. 令牌对象的句柄权限（`access-rights-for-access-token-objects.md`）

原文 [SecAuthZ/access-rights-for-access-token-objects.md](../上游原文/win32/desktop-src/SecAuthZ/access-rights-for-access-token-objects.md) 第 15 行说明：`OpenProcessToken` / `OpenThreadToken` 拿到的是指向访问令牌对象的句柄，请求权限要对照令牌对象自身安全描述符中的 DACL 检查。第 25～37 行的具体权限：

| 原文行 | 权限 | 作用 |
|---|---|---|
| 25 | `TOKEN_ADJUST_DEFAULT` | 修改令牌默认所有者、主组或默认 DACL |
| 26 | `TOKEN_ADJUST_GROUPS` | 调整组 SID 属性 |
| 27 | `TOKEN_ADJUST_PRIVILEGES` | 启用或禁用令牌中的特权 |
| 28 | `TOKEN_ADJUST_SESSIONID` | 调整会话 ID，同时需要 `SE_TCB_NAME` 特权 |
| 29 | `TOKEN_ASSIGN_PRIMARY` | 把主令牌挂到进程，同时还需要 `SE_ASSIGNPRIMARYTOKEN_NAME` 特权 |
| 30 | `TOKEN_DUPLICATE` | 复制令牌 |
| 32 | `TOKEN_IMPERSONATE` | 把模拟令牌挂到进程 |
| 33 | `TOKEN_QUERY` | 查询令牌信息 |
| 34 | `TOKEN_QUERY_SOURCE` | 查询令牌来源 |
| 35～37 | `TOKEN_READ`/`TOKEN_WRITE`/`TOKEN_ALL_ACCESS` | 标准权限与上述权限的组合 |

第 19 行还说明访问令牌对象不支持 `SYNCHRONIZE` 标准权限，支持 `DELETE`、`READ_CONTROL`、`WRITE_DAC`、`WRITE_OWNER`；第 20 行列有 `ACCESS_SYSTEM_SECURITY`（读/写 SACL）。

**与源码对照**：

- `MyToken.cpp` 第 602～608 行只请求 `TOKEN_QUERY | TOKEN_QUERY_SOURCE`，因此能列出令牌信息但不能改特权、复制令牌或设置线程令牌；同一权限也解释了两阶段打开时为什么权限不足返回 `ERROR_ACCESS_DENIED` 而不回退。
- `TokenPrivilege.cs` 第 197～199 行请求 `TokenAccessLevels.Duplicate` 打开进程令牌；第 217～221 行请求 `Query | AdjustPrivileges` 打开线程令牌；第 236～243 行复制令牌时请求 `Impersonate | Query | AdjustPrivileges`。三个权限集合对应复制进程令牌、读取及调整现有线程令牌特权、把复制结果设为模拟令牌三步，不是冗余声明。
- 需要 `SeTcbPrivilege` 的 `TOKEN_ADJUST_SESSIONID` 是“令牌权限 + 进程特权”双重门槛的直接例子；类似地 `TOKEN_ASSIGN_PRIMARY` 只是句柄权限，调用 `CreateProcessAsUser` / 设置主令牌还要求进程特权。

## 2. 令牌内容的访问检查：组属性、受限 SID、完整性（`sid-attributes-in-an-access-token.md`、`restricted-tokens.md`、`mandatory-integrity-control.md`）

### 2.1 组 SID 属性

[sid-attributes-in-an-access-token.md](../上游原文/win32/desktop-src/SecAuthZ/sid-attributes-in-an-access-token.md) 第 17～18 行：

- `SE_GROUP_ENABLED`：该 SID 参与访问检查，系统检查适用于已启用 SID 的 allow/deny ACE；未设置且未设置 deny-only 的 SID 在访问检查中被忽略。
- `SE_GROUP_USE_FOR_DENY_ONLY`：只用于 deny ACE 检查，忽略 allow ACE；一旦设置，`SE_GROUP_ENABLED` 不设置且不能重新启用。

第 24 行补充：`AdjustTokenGroups` 不能禁用带 `SE_GROUP_MANDATORY` 的组 SID，也不能禁用用户 SID；第 28 行说明 `CreateRestrictedToken` 可把 deny-only 属性加到任意 SID（包括用户 SID 与 mandatory 组），且 deny-only 属性不可移除。第 30 行明确指出用 `GetTokenInformation(..., TokenGroups, ...)` 得到的是 `SID_AND_ATTRIBUTES` 数组，包含 `Attributes`，而 [MyToken.cpp 注释](MyToken.cpp逐函数注释与行号对照.md) 第 6.4 节指出示例只读 `Sid` 不读 `Attributes`。

### 2.2 受限令牌与两次访问检查

[restricted-tokens.md](../上游原文/win32/desktop-src/SecAuthZ/restricted-tokens.md) 第 11～17 行列出 `CreateRestrictedToken` 的三种限制方式：删除特权、对 SID 应用 deny-only、指定 restricting SIDs。其中第 17 行是本专题的关键句：受限进程/线程访问对象时系统做**两次访问检查**，一次使用启用的 SID，一次使用 restricting SID 列表，**只有两次都允许请求的访问权才授予**。

第 19 行有重要例外：通常 `CreateProcessAsUser` 调用者需要 `SE_ASSIGNPRIMARYTOKEN_NAME`，但如果传入的是调用者自己主令牌的受限版本，则**不需要**该特权，普通应用也能创建受限进程。这句话常用于理解 UAC split token（过滤后的受限令牌）与沙箱；但原文没有说 UAC 内部的具体实现结构，不能把它当作“UAC 只等于 restricted token”的证明。第 26 行还建议受限应用运行在非默认桌面，防止其对默认桌面上非受限应用用 `SendMessage`/`PostMessage`。

**检测含义**：有 `TokenRestrictedSids`（`IsTokenRestricted` 为真）并不必然意味着进程低权限——必须同时检查原始组中哪些被 `SE_GROUP_USE_FOR_DENY_ONLY` 标记，以及 restricting SIDs 是什么。只打印组名（MyToken）看不到这些。

### 2.3 完整性标签与强制策略

[mandatory-integrity-control.md](../上游原文/win32/desktop-src/SecAuthZ/mandatory-integrity-control.md) 第 12～16 行：MIC 在 DACL 检查之前评估；低完整性主体即使 DACL 允许也不能写中完整性对象；四等级为 low/medium/high/system；标准用户 medium，提权用户 high，新进程与新建对象继承用户完整性（可执行文件为低则降为低），系统服务 system；**未打完整性标签的对象按 medium 处理**。第 20 行说明对象的完整性 SID 存在 SACL 的 `SYSTEM_MANDATORY_LABEL_ACE` 中，主体完整性 SID 存在访问令牌，且令牌可以包含一个或多个完整性 SID。

第 28 行给出进程创建规则：新进程完整性取**用户完整性级别与可执行文件完整性级别的最小值**，所以管理员执行低完整性程序时新进程令牌为 low。第 32 行说明对象 SACL 中访问掩码默认 `SYSTEM_MANDATORY_LABEL_NO_WRITE_UP`，还定义了 `NO_READ_UP`、`NO_EXECUTE_UP`；第 34 行：令牌的 mandatory policy 由 LSA 创建令牌时设置，可用 `GetTokenInformation(..., TokenMandatoryPolicy, ...)` 读取。

**与示例对照**：`MyToken.cpp` 未查询 `TokenIntegrityLevel` 或 `TokenMandatoryPolicy`，因此即便显示 `PRIMARY`、管理员组名和启用特权，也不足以判断该令牌的完整性级别、是否受 MIC 写限制。RAII 类 `TokenPrivilege.cs` 只操作特权位，不改变完整性。

## 3. 模拟级别与主令牌例外（`impersonation-levels.md`、`impersonation-tokens.md`、`client-impersonation.md`）

[impersonation-levels.md](../上游原文/win32/desktop-src/SecAuthZ/impersonation-levels.md) 第 15～20 行：

| 原文行 | 级别 | 能做什么 |
|---|---|---|
| 17 | `SecurityAnonymous` | 服务端不能模拟客户端，也不能识别客户端 |
| 18 | `SecurityIdentification` | 能获取客户端身份与特权，但不能模拟其安全上下文 |
| 19 | `SecurityImpersonation` | 能在本机模拟客户端安全上下文 |
| 20 | `SecurityDelegation` | 能模拟客户端安全上下文访问远程系统 |

第 26～30 行：命名管道、RPC、DDE 客户端可通过 `CreateFile` 等控制服务端模拟级别；远程连接时本地 `CreateFile` 的级别标志被忽略，由服务端账户在目录服务中启用的模拟/委派能力决定；服务端默认级别为 `SecurityImpersonation`；`ImpersonateSelf`、`DuplicateToken`、`DuplicateTokenEx` 可指定级别，`GetTokenInformation` 可读取级别。

第 32 行：在 `SecurityImpersonation` 级别，线程的大部分操作按模拟令牌检查；打开对象、创建对象（如 `CreateFile`）用客户端令牌的默认所有者。第 34～39 行列四个始终用进程主令牌而不是线程模拟令牌的场景：

- `CreateProcess` 创建的新进程始终继承进程主令牌；
- 需要 `SE_TCB_NAME` 的函数（如 `LogonUser`）在进程主令牌中检查特权；
- 需要 `SE_AUDIT_NAME` 的函数在进程主令牌中检查；
- `OpenThreadToken` 的 `OpenAsSelf` 参数决定访问检查用模拟令牌还是主令牌。

这四条解释了 [MyToken.cpp 注释](MyToken.cpp逐函数注释与行号对照.md) 第 2 节的 `OpenAsSelf = TRUE`，也说明“服务端模拟客户端后调用 `CreateProcess`”看到的不是客户端令牌，必须改用 `CreateProcessAsUser`/`CreateProcessWithTokenW` 并满足相应句柄/特权条件（也与 ATT&CK T1134.001 的工具行为相呼应，见 [T1134-001.html](../上游原文/mitre-attack-cti/T1134-001.html)）。

[impersonation-tokens.md](../上游原文/win32/desktop-src/SecAuthZ/impersonation-tokens.md) 与 [client-impersonation.md](../上游原文/win32/desktop-src/SecAuthZ/client-impersonation.md) 给出入口点与恢复规则：`ImpersonateLoggedOnUser`、`SetThreadToken`、`ImpersonateNamedPipeClient`、`DdeImpersonateClient`、`RpcImpersonateClient`、`ImpersonateSecurityContext` 等创建/设置模拟上下文；一般用 `RevertToSelf` 恢复，RPC 场景要用 `RpcRevertToSelf`/`RpcRevertToSelfEx`。例外与前提详见原文，不在此扩写。

## 4. 命名管道：两方各自的访问检查与模拟入口（`named-pipe-security-and-access-rights.md`、`impersonating-a-named-pipe-client.md`）

### 4.1 管道的安全描述符与访问权

[named-pipe-security-and-access-rights.md](../上游原文/win32/desktop-src/ipc/named-pipe-security-and-access-rights.md)：

- 第 13 行：`CreateNamedPipe` 可传安全描述符控制**客户端和服务端两端**的访问；若传 `NULL`，默认描述符给 LocalSystem、Administrators、创建者所有者完全控制，给 Everyone 与 anonymous 读访问。
- 第 17 行：线程 `CreateNamedPipe` 打开已有命名管道的服务端句柄时，系统检查线程访问令牌与请求权限；**除了请求权限，DACL 还必须允许调用线程拥有 `FILE_CREATE_PIPE_INSTANCE` 权限**。这是“能创建实例”与“能读写数据”分离的例子。
- 第 19 行：客户端 `CreateFile` / `CallNamedPipe` 连接客户端端时同样有访问检查。
- 第 21～29 行：`CreateNamedPipe` 返回的句柄总含 `SYNCHRONIZE`，并按 `PIPE_ACCESS_DUPLEX`/`INBOUND`/`OUTBOUND` 含读、写或两者。
- 第 35～37 行：`FILE_GENERIC_READ` 组合读数据、读属性、读扩展属性、读管道 DACL；`FILE_GENERIC_WRITE` 组合写数据、追加数据、写属性、写扩展属性、读 DACL；**`FILE_APPEND_DATA` 与 `FILE_CREATE_PIPE_INSTANCE` 定义相同（同一位值），所以 `FILE_GENERIC_WRITE` 也让持有者可创建管道实例**。原文建议避免用 `FILE_GENERIC_WRITE`，改用具体权限。
- 第 39 行：可用 `ACCESS_SYSTEM_SECURITY` 读写 SACL。第 41 行：若想限制远程用户或其他终端服务会话，可在管道 DACL 中使用登录 SID（logon SID）。

### 4.2 模拟客户端并恢复

[impersonating-a-named-pipe-client.md](../上游原文/win32/desktop-src/ipc/impersonating-a-named-pipe-client.md) 第 13 行：命名管道服务线程可调用 `ImpersonateNamedPipeClient`，取得连接到客户端的用户访问令牌；原文举的例子是服务端以自己已有的高权限访问受保护数据库或文件系统，但在处理客户端请求时先模拟客户端，由系统按客户端安全级别决定是否允许访问；结束时用 `RevertToSelf` 恢复原令牌。第 15 行：模拟级别决定服务端服务器在模拟期间能做什么；默认 `SecurityImpersonation`，客户端用 `CreateFile` 的 `SECURITY_SQOS_PRESENT` 标志可控制服务端模拟级别。

**检测要点（预期推理，非文档原文）**：如果服务端在调用 `ImpersonateNamedPipeClient` 后没有恢复，随后创建的对象/打开的句柄可能带客户端身份；若服务端本身持有 `SeImpersonatePrivilege` 且管道允许低权限客户端连接，就存在把低权限/客户端令牌用于高权限操作的攻击面。管道 DACL 中 `FILE_GENERIC_WRITE` 隐含的实例创建权会让“只想要写数据”的授权扩大为可再建实例，应结合访问掩码审计。

## 5. 服务控制管理器与服务对象权限（`service-security-and-access-rights.md`）

[service-security-and-access-rights.md](../上游原文/win32/desktop-src/Services/service-security-and-access-rights.md)：

### 5.1 SCM 权限（第 22～37 行、第 81～135 行）

`SC_MANAGER_CONNECT`（0x0001）、`SC_MANAGER_CREATE_SERVICE`（0x0002）、`SC_MANAGER_ENUMERATE_SERVICE`（0x0004）、`SC_MANAGER_LOCK`（0x0008）、`SC_MANAGER_QUERY_LOCK_STATUS`（0x0010）、`SC_MANAGER_MODIFY_BOOT_CONFIG`（0x0020）、`SC_MANAGER_ALL_ACCESS`（0xF003F）。第 81 行：只有具备管理员权限的进程才能打开可传给 `CreateService` 和 `LockServiceDatabase` 的 SCM 句柄；第 83 行说明可用 `QueryServiceObjectSecurity`/`SetServiceObjectSecurity` 读写 SCM 安全描述符；第 85 行给出历史差异：Windows Server 2003 和 XP 起初 SCM 安全描述符不可修改，从 Server 2003 SP1 起改变。

第 100～125 行的默认授予：

- 远程已认证用户：仅 `SC_MANAGER_CONNECT`（第 100～103 行）；
- 本地已认证用户（含 LocalService、NetworkService）：`CONNECT` + `ENUMERATE_SERVICE` + `QUERY_LOCK_STATUS` + `STANDARD_RIGHTS_READ`（第 105～111 行）；
- LocalSystem：上述再加 `MODIFY_BOOT_CONFIG`（第 113～120 行）；
- Administrators：`SC_MANAGER_ALL_ACCESS`（第 122～125 行）。
第 133～135 行：远程已认证但非交互登录用户只能连 SCM，不能执行需要其他权限的操作；并注明 Server 2003/XP 早期远程用户曾拿到 `ENUMERATE_SERVICE`、`QUERY_LOCK_STATUS`、`STANDARD_RIGHTS_READ`，到 Server 2003 SP1 才收紧。

### 5.2 单个服务对象权限（第 145～172 行）

`SERVICE_ALL_ACCESS`（0xF01FF）、`SERVICE_CHANGE_CONFIG`（0x0002，可改配置进而改可执行文件，第 148 行）、`SERVICE_ENUMERATE_DEPENDENTS`（0x0008）、`SERVICE_INTERROGATE`（0x0080）、`SERVICE_PAUSE_CONTINUE`（0x0040）、`SERVICE_QUERY_CONFIG`（0x0001）、`SERVICE_QUERY_STATUS`（0x0004，第 153 行）、`SERVICE_START`（0x0010）、`SERVICE_STOP`（0x0020）、`SERVICE_USER_DEFINED_CONTROL`（0x0100）；标准权限包括 `DELETE`、`READ_CONTROL`、`WRITE_DAC`、`WRITE_OWNER`，以及访问 SACL 的 `ACCESS_SYSTEM_SECURITY`（第 162～172 行）。

**与机制文的对应（预期推理）**：只有 `SERVICE_START` 而无 `SERVICE_QUERY_STATUS` 的服务句柄可以尝试启动，但无法查询状态；服务枚举 API 会按调用者对各服务的 `SERVICE_QUERY_STATUS` 权限过滤结果，因此低权限枚举可能“静默缺少”某些服务。这不是原文逐字结论，是由第 153 行“查询状态需要 `SERVICE_QUERY_STATUS`”推导出的检测盲区，需以实验验证（本机未实测）。`SERVICE_CHANGE_CONFIG` 的风险由第 148 行原文直接说明。

## 6. 相邻主题的原文落点

| 文档 | 关键行/内容 | 用途 |
|---|---|---|
| [access-tokens.md](../上游原文/win32/desktop-src/SecAuthZ/access-tokens.md) | 主令牌/模拟令牌和令牌内容总览 | `机制与源码拆解.md` 第 1 节的数据结构索引 |
| [privileges.md](../上游原文/win32/desktop-src/SecAuthZ/privileges.md)、[privilege-constants.md](../上游原文/win32/desktop-src/SecAuthZ/privilege-constants.md) | 特权如何被持有/启用、常量名与默认持有者 | 特权表与 `AdjustTokenPrivileges` 说明 |
| [user-account-control.md](../上游原文/win32/desktop-src/SecAuthZ/user-account-control.md) | 第 11、15、25 行：Never notify 语义、Win8 与 Win7 的管理员目录写入差异、UAC 引入版本与 split token 简介 | UAC 版本边界；该页没有展开 split token 内部结构 |
| [client-logon-sessions.md](../上游原文/win32/desktop-src/SecAuthZ/client-logon-sessions.md)、[the-client-security-context.md](../上游原文/win32/desktop-src/SecAuthZ/the-client-security-context.md)、[processes-in-the-client-security-context.md](../上游原文/win32/desktop-src/SecAuthZ/processes-in-the-client-security-context.md) | 模拟与创建新登录会话的区别、新会话需要 `SE_TCB_NAME` 服务（如 LocalSystem）调用 `LogonUser`、访问远程网络资源时的凭据要求 | 服务端“模拟本地够用/远程需新会话”的边界 |
| [impersonation-tokens.md](../上游原文/win32/desktop-src/SecAuthZ/impersonation-tokens.md)、[client-impersonation.md](../上游原文/win32/desktop-src/SecAuthZ/client-impersonation.md) | 各模拟入口与恢复例外 | 模拟 API 映射 |

## 来源、版本与许可

- Win32 文档：`MicrosoftDocs/win32` 提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（`desktop-src/SecAuthZ`、`desktop-src/ipc`、`desktop-src/Services` 下选定 17 篇 Markdown）；许可 CC BY 4.0，见 [win32/LICENSE](../上游原文/win32/LICENSE)。
- 示例：`microsoft/Windows-classic-samples` 提交 `434f6002bdf9cf9829406c3ff2b33387982d6168`；许可 MIT，见 [Windows-classic-samples/LICENSE](../上游原文/Windows-classic-samples/LICENSE)。
- 取得日期 2026-12-20。本文未修改上游原文；引文版权归原作者，中文注释为知识库撰写。
