# Thick Client 桌面客户端攻击面（R-AUDIT-46）

对应 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 第 120 行，覆盖桌面客户端（Thick Client）的本地信任边界、更新与插件加载、IPC/本地服务、反调试与凭据缓存、抓包与协议重放条件。Microsoft Learn 官方文档归档见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**文档核对**。对照 2026-12-24 抓取的 Microsoft Learn 页面核对 DLL 搜索顺序与安全、命名管道 IPC 与访问控制、Credential Locker 访问边界及 Windows Update Agent API 条款；未启动任何真实桌面客户端、未创建管道、未读取凭据缓存、未调用 WUA 或执行协议重放。示例只针对自建测试客户端与回环/私网地址。

## 1. 机制与材料拆解

### 1.1 本地信任边界

桌面客户端通常以当前用户甚至管理员权限运行，本地可执行文件、用户配置目录、安装目录、插件目录、日志/升级缓存与本地服务都位于同一主机。与 Web 应用不同，本地文件读写、进程访问与注册表权限都可能被同用户或提权后的攻击者修改；因此审计重点是把「谁能写入客户端信任的路径」与「客户端以什么权限加载/解析这些路径」对应起来。本文按官方文档拆成 DLL 搜索、更新/插件、IPC、凭据与调试五类面；具体产品自身实现的校验逻辑仍需在授权测试副本上核对。

### 1.2 更新与插件加载（DLL 搜索顺序）

- **标准搜索顺序**：[ms-dll-search-order.html](上游原文/ms-dll-search-order.html) 说明未打包（unpackaged）应用在未指定全路径时，默认启用 Safe DLL search mode，依次搜索 `DLL Redirection`、`API sets`、`SxS manifest redirection`、`Loaded-module list`、`Known DLLs`、`Windows 11 21H2+ package dependency graph`、`The folder from which the application loaded`、`The system folder`、`The 16-bit system folder`、`The Windows folder`、`The current folder`、`PATH` 环境变量目录。页面也说明 `LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR`、`LOAD_LIBRARY_SEARCH_APPLICATION_DIR`、`LOAD_LIBRARY_SEARCH_USER_DIRS`、`LOAD_LIBRARY_SEARCH_SYSTEM32` 与 `AddDllDirectory`/`SetDllDirectory` 可改变搜索范围；`LOAD_WITH_ALTERED_SEARCH_PATH` 会从被加载模块所在目录开始搜索。
- **DLL 预加载/移植风险**：[ms-dll-security.html](上游原文/ms-dll-security.html) 指出：`If an attacker gains control of one of the directories on the DLL search path, it can place a malicious copy of the DLL in that directory. This is sometimes called a DLL preloading attack or a binary planting attack.` 当应用以管理员权限运行且未找到合法副本时，可能造成本地权限提升。官方建议尽可能使用全路径调用 `LoadLibrary`/`LoadLibraryEx`/`CreateProcess`/`ShellExecute`，并使用 `LOAD_LIBRARY_SEARCH` 标志与 `SetDefaultDllDirectories` 收敛搜索目录。
- **更新与插件核对点**：自动更新器/插件系统常把下载包、补丁或插件释放到用户可写目录后再加载，应核对是否使用全路径、是否校验签名/哈希、是否允许目录穿越或可写 `PATH` 优先。Windows Update Agent 官方页 [ms-windows-update-agent.html](上游原文/ms-windows-update-agent.html) 说明 WUA 是 COM 接口集合，可查询/安装/卸载 Windows Update 与 WSUS 更新；WUA 更新历史可在 `Event Viewer > Windows Logs > System` 以事件源 `WindowsUpdateClient` 过滤查看。第三方更新器的通道、签名校验与失败回滚逻辑「写卡时核对」。

### 1.3 IPC 与本地服务

- **命名管道模型**：[ms-named-pipes.html](上游原文/ms-named-pipes.html) 说明服务器用 `CreateNamedPipe` 创建实例、`ConnectNamedPipe` 接收连接，客户端用 `CreateFile` 或 `CallNamedPipe` 连接；管道可用于同机或跨机进程通信，`If the server service is running, all named pipes are accessible remotely. If you intend to use a named pipe locally only, deny access to NT AUTHORITY\NETWORK or switch to local RPC.` 所有进程在通过安全检查后都可访问命名管道，因此管道 ACL 与客户端/服务端身份校验是核心。
- **安全描述符与打开模式**：[ms-named-pipe-security.html](上游原文/ms-named-pipe-security.html) 说明 `CreateNamedPipe` 的安全描述符同时控制客户端与服务端；若传 `NULL`，默认安全描述符的 ACL `grant full control to the LocalSystem account, administrators, and the creator owner. They also grant read access to members of the Everyone group and the anonymous account.` 页面还列出 `PIPE_ACCESS_DUPLEX`/`INBOUND`/`OUTBOUND` 对应访问权限与 `FILE_CREATE_PIPE_INSTANCE` 检查。审计时重点核对：是否允许 `Everyone`/匿名连接、是否允许远程命名管道、是否服务端冒充客户端或未校验调用者；具体管道名与服务实现「写卡时核对」。
- **其他本地 IPC**：COM/DCOM、本地 socket、共享内存、ALPC、Windows 消息与自定义 URI handler 不在本目录上游文档内；核对项包括端点 ACL、调用者身份校验、反序列化与参数边界，「写卡时核对」。

### 1.4 反调试与凭据缓存

- **凭据锁边界**：[ms-credential-locker.html](上游原文/ms-credential-locker.html) 说明 WinRT `PasswordVault` 用于保存/读取用户凭据并可随 Microsoft 账号漫游；关键差异：`An app running in an AppContainer can access only its own locker for the current user. A desktop app running outside an AppContainer can access all of the current user's lockers, including those of AppContainer apps.` MSIX 打包本身不代表运行在 AppContainer。桌面应用在 `FindAllByResource`/`RetrieveAll` 时不能假设返回的凭据只属于自己；每个应用最多存 20 条凭据，凭据不过期、不受漫游配额移除影响。核对点包括客户端是否把密码/令牌存入 Credential Locker、是否写入明文配置文件或日志、是否校验凭据归属。
- **其他凭据存储**：Windows Credential Manager（`credman`/`CredEnumerate` 等）、DPAPI、浏览器/嵌入式 WebView 存储与自定义加密文件不在本目录上游文档内，需按进程权限与可读路径核对，「写卡时核对」。
- **反调试核对**：桌面客户端可能使用 `IsDebuggerPresent`、`CheckRemoteDebuggerPresent`、PEB `BeingDebugged`、时间差/异常处理、自校验或反虚拟机检测。它们属于客户端韧性措施，不能替代服务端授权；分析时记录检测点位置、触发条件与误报（合法崩溃转储、无障碍/辅助工具、企业监控软件），不提供绕过脚本，「写卡时核对」。

### 1.5 抓包与协议重放条件

- **抓包前提**：客户端与服务端之间通常使用 HTTP(S)、WebSocket、gRPC、自定义 TCP/UDP 或本地代理。只有在授权测试环境中，将客户端代理指向 `<PROXY_HOST>:<PROXY_PORT>`（回环/私网，如 `127.0.0.1:8080`）并安装测试 CA 后，才能观察明文请求；证书固定、双向 TLS、自定义加密或证书校验异常会导致抓包失败或客户端拒绝连接，需要先判读是网络错误还是 pinning。
- **协议重放成立条件**：重放不只是复制报文，还必须满足签名/令牌、时间戳/有效期、nonce/序列号、会话绑定（Cookie/设备指纹/绑定密钥）、一次性挑战以及服务端幂等/防重放策略。核对清单应记录：请求方法与路径 `<URI>`、认证头类型（`Authorization`/Cookie/自定义签名）、时间与序列字段、服务端对重复请求的响应（是否去重、是否只读、是否产生副作用）。任何重放只在本地模拟服务或自建测试账号下执行，不写真实 token，不针对第三方生产服务。

### 1.6 抓包判读与失败分支

- 代理连接失败先区分网络不可达、代理证书不受信、客户端证书固定（pinning）或 mTLS 客户端证书未提供；不要将 TLS 错误一律归因为 pinning。
- HTTP/2、WebSocket、gRPC 或自定义二进制协议需要先确认帧格式与压缩/加密层，再决定是否能重放；只用本地自建服务解析，不向真实第三方发送。
- 客户端可能检测代理、调试器、虚拟机或修改过的系统时间；这些检测影响行为但不改变服务端授权结论，应在报告中单独列出。
- 重放被拒时记录失败原因字段（时间戳过期、签名不匹配、nonce 已使用、会话绑定失败、幂等去重），不能只记录「请求失败」。
- 命名管道连接被拒时核对 `CreateFile` 错误码（如 `ERROR_ACCESS_DENIED`、`ERROR_FILE_NOT_FOUND`）与管道安全描述符、远程访问限制；不要尝试绕过 ACL。
- 凭据锁读取异常需区分 AppContainer 隔离、用户注销、域账号策略与条目不存在；只保存脱敏结果，不导出真实密码。
- Windows Update Agent API 页面提示 WUA 更新不会显示在「Windows 设置」更新页，且历史可在事件查看器 `WindowsUpdateClient` 查看；版本与权限前提「写卡时核对」。
- 抓包前先记录客户端进程树、网络五元组、代理设置与证书信任库状态；代理日志只保留脱敏后的请求头、状态码与耗时，不写入 `Authorization`、Cookie 或明文口令。
- 若客户端使用本地 WebView/内嵌浏览器，需同时区分原生网络栈与 WebView 流量；证书固定或自定义协议可能只在其中一个栈生效，「写卡时核对」。

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 从用户可写目录/当前目录加载 DLL | Sysmon EID 7 `ImageLoad`（`Image`、`ImageLoaded`、`Signed`、`Company`、`Hashes`）、EID 11 `FileCreate`、EID 1 `ProcessCreate`；进程模块列表 | 合法插件、便携版软件、开发工具与调试符号从用户目录加载；需按签名/公司/资产基线收敛 | T1574.001（DLL Search Order Hijacking）、T1574.002（DLL Side-Loading） |
| 更新器/安装器异常写文件与启动 | 文件创建/重命名、子进程创建（`ProcessCreate` 命令行、父进程、签名）、`WindowsUpdateClient` 系统事件日志、更新服务日志 | 企业更新管理、自动更新和安装器正常行为会产生相同写入/子进程；按产品更新目录和签名核对 | 写卡时核对 |
| 命名管道创建与跨进程连接 | Sysmon EID 17/18 `PipeEvent`（`PipeName`、`Image`）、EID 3 `NetworkConnect`、进程访问审计；Security 4656/4663（若开启对象审计） | 系统服务、浏览器、IDE、代理软件大量使用命名管道；需按管道名与进程白名单收敛 | T1559（Inter-Process Communication） |
| 凭据缓存访问或异常读取 | `PasswordVault` 访问日志（应用侧）、Security 4663/4656 文件/对象审计、Sysmon 10 `ProcessAccess`、异常进程读取用户配置文件或凭据库 | 合法客户端自动登录、密码管理器、域账号漫游会出现正常访问；需对照进程签名与访问目标 | T1555.004（Windows Credential Manager） |
| 调试器/分析工具探测与反调试行为 | `ProcessAccess`（`ACCESS_MASK` 含调试权限）、调试器子进程、时序/异常分支日志、应用自检上报 | 开发调试、崩溃收集器、无障碍工具和 EDR 会触发类似检测；测试环境应先建立基线 | T1622（Debugger Evasion） |
| 重放/重复请求与协议异常 | 本地代理/服务端访问日志的请求方法、路径、状态码、时间戳、请求唯一 ID；目标模拟服务的重复请求响应 | 客户端重试、弱网重发、幂等重放（如重复读）属于正常；关注有副作用请求的重复与时间篡改 | 写卡时核对 |

核对清单（仅授权副本与隔离环境）：

- [ ] 固定被测客户端版本、安装路径、用户权限、更新组件与插件目录清单；只使用自备测试客户端或获授权评估副本。
- [ ] 逐个核对 DLL/插件加载路径的写权限、签名校验、搜索标志与更新器回滚行为；记录实际加载事件字段。
- [ ] 枚举本地 IPC 端点（命名管道、本地服务、COM/URI handler），核对 ACL、远程可达性、调用者身份校验与服务端处理边界。
- [ ] 核对凭据存储位置与访问控制：`PasswordVault` 归属、注册表/文件/DPAPI 使用、日志与内存中的敏感数据残留；记录清理方式。
- [ ] 在本地模拟服务上验证协议重放条件（签名、过期、nonce、幂等），确认抓包失败是 pinning/mTLS 还是普通网络错误；不向真实第三方发送重放请求。
- [ ] 所有命令与日志中仅使用 `<PROXY_HOST>`、`<PROXY_PORT>`、`<URI>`、`<APP_PATH>` 等占位符，不记录真实凭据、令牌与内网目标。

## 3. 来源与许可

- 来源文档（Microsoft Learn 官方文档，抓取日期均为 2026-12-24，非 Git 仓库无 commit/tag）：
  - Dynamic-Link Library Search Order <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order>（[上游原文/ms-dll-search-order.html](上游原文/ms-dll-search-order.html)）
  - Dynamic-Link Library Security <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-security>（[上游原文/ms-dll-security.html](上游原文/ms-dll-security.html)）
  - Named Pipes <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipes>（[上游原文/ms-named-pipes.html](上游原文/ms-named-pipes.html)）
  - Named Pipe Security and Access Rights <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights>（[上游原文/ms-named-pipe-security.html](上游原文/ms-named-pipe-security.html)）
  - Credential locker for Windows apps <https://learn.microsoft.com/en-us/windows/apps/develop/security/credential-locker>（[上游原文/ms-credential-locker.html](上游原文/ms-credential-locker.html)）
  - Windows Update Agent API <https://learn.microsoft.com/en-us/windows/win32/wua_sdk/portal-client>（[上游原文/ms-windows-update-agent.html](上游原文/ms-windows-update-agent.html)）
- 许可：Microsoft Learn 官方文档，版权归 Microsoft；页面页脚列 Terms of Use，页面未声明开放许可，**独立归档，不并入自写 MIT 内容**，仅作离线核对与引用。本文补写内容为项目原创、采用 MIT 许可。
- 适用条件：仅用于授权桌面客户端评估、自建测试客户端与隔离靶场；不提供真实商业客户端攻击步骤、凭据窃取、调试器绕过或重放生产服务；未执行任何 Windows 工具/程序。
- 证据状态：**文档核对**。
- 相邻资料：既有桌面客户端主题见 [Electron 进程边界](../Electron进程边界/README.md)、[Sparkle 应用更新与签名校验](../Sparkle应用更新与签名校验/README.md)、[基础与实践](../基础与实践/README.md)。
