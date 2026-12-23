# RDP 连接与受限场景（R-WIN-11）

- 服务：RDP（Terminal Services）、Restricted Admin ｜ 端口：3389/tcp（默认，可用 `<PORT>` 覆盖） ｜ 动作：RDP 客户端连接参数、哈希登录与受限管理模式、剪贴板与驱动器重定向控制、凭据输入与配置核对 ｜ 工具：`xfreerdp`（FreeRDP 3.32.2）、`mstsc`（Windows 10/11 内置） ｜ 适用系统与版本：Windows 10/11、Windows Server 的 RDP 服务端；FreeRDP 3.32.2 在 WSL Kali 本地核对 ｜ 前提：已授权目标开启 RDP 且端口可达；口令登录需有效账户凭据；`/pth` 仅适用于目标允许 Restricted Admin、账户具备管理员权限且允许 NTLM 认证的场景；重定向与会话共享会扩大数据暴露面，仅在授权测试中最小化启用 ｜ 占位符：`<TARGET>`、`<PORT>`、`<USER>`、`<DOMAIN>`、`<PASSWORD>`、`<NTHASH>`、`<SHARE_NAME>`、`<LOCAL_PATH>`、`<RDP_FILE>` ｜ 证据状态：靶场实测

## 连接与认证

`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> /cert:ignore`
条件：已获授权的 RDP 服务可达、已有可用账户口令并需要发起图形会话时使用。
作用：使用用户名和口令连接目标 RDP；`/cert:ignore` 仅用于隔离测试环境跳过证书校验，生产环境应核对证书与指纹。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /d:<DOMAIN> /p:<PASSWORD> /sec:nla /cert:ignore`
条件：目标要求 NLA（Network Level Authentication）且账户属于指定域时使用。
作用：显式指定域与 NLA 认证；用户名、域或口令不匹配时在认证阶段失败，不会进入桌面会话。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /d:<DOMAIN> /pth:<NTHASH> +restricted-admin /cert:ignore`
条件：仅用于已授权的目标允许 Restricted Admin、账户为管理员且持有有效 NTLM 哈希的场景。
作用：以 NTLM 哈希进行受限管理模式登录；FreeRDP 提示 `/pth` 不安全，因为参数可能进入进程列表，优先改用 `/from-stdin` 或 `/args-from` 传递敏感输入。
`xfreerdp <RDP_FILE> /u:<USER> /p:<PASSWORD>`
条件：已有经过审查的 `.rdp` 配置文件且需要复用其中的地址与显示设置时使用。
作用：从 RDP 配置文件加载连接参数；文件内容可能覆盖或补全命令行选项，使用前核对 `/v` 目标与重定向配置。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> /cert:ignore /timeout:5000`
条件：需要限制连接握手等待时间、避免网络不可达时长时间阻塞时使用。
作用：设置连接超时；超时不等于认证失败，应结合端口探测与网络路径核对。
`mstsc /v:<TARGET>:<PORT>`
条件：在已授权的 Windows 桌面环境且目标允许 rdp 时使用。
作用：启动 Windows 原生 RDP 客户端；`mstsc` 不接受直接 NTLM 哈希参数，受限管理模式需 `/restrictedAdmin`，哈希登录通常需先在受控会话中建立 NTLM 凭据后再启动客户端。
`mstsc /v:<TARGET>:<PORT> /restrictedAdmin`
条件：目标允许 Restricted Admin、使用当前 Windows 会话凭据且已获授权时使用。
作用：请求受限管理模式连接，避免向远端主机暴露明文凭据；目标禁用 Restricted Admin 或当前账户无管理员权限时会连接失败。

## 重定向与显示控制

`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> -clipboard /cert:ignore`
条件：需要禁止剪贴板双向重定向、降低数据带出风险时使用。
作用：关闭剪贴板重定向；默认开启的剪贴板可能把本地文本带入或带出目标会话，测试时建议默认禁用。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> /drive:<SHARE_NAME>,<LOCAL_PATH> /cert:ignore`
条件：仅在授权范围内确需临时映射本地目录，且已核对目标会话权限时使用。
作用：将本地目录映射为远程会话中的共享盘；映射会暴露本地文件，测试结束立即关闭会话并确认没有残留共享。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> /w:1280 /h:720 /cert:ignore`
条件：需要固定会话分辨率或控制带宽占用时使用。
作用：设置会话宽高；分辨率过大会增加带宽与客户端负载，低带宽环境应适度降低。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /p:<PASSWORD> +admin /cert:ignore`
条件：目标允许控制台会话且已获授权使用管理员会话时使用。
作用：请求管理员（console）会话；是否生效取决于目标终端服务配置与账户权限。

## 配置、输入与失败核对

`xfreerdp /version`
条件：需要确认本机 FreeRDP 版本以核对 `/pth`、参数语法和已知行为时使用。
作用：输出客户端版本；本地 WSL Kali 实测为 `This is FreeRDP version 3.32.2 (3.32.2)`，`xfreerdp3` 指向同一二进制。
`xfreerdp /help`
条件：需要核对版本支持的 `/from-stdin`、`/args-from`、`/drive`、`/sec` 等选项时使用。
作用：输出完整命令行帮助；不同 FreeRDP 版本的参数名称与默认行为可能不同，不能直接套用旧版语法。
`xfreerdp /v:<TARGET>:<PORT> /u:<USER> /from-stdin /cert:ignore`
条件：避免口令或哈希出现在命令行参数与进程列表时使用。
作用：从标准输入读取凭据；可配合 `/args-from:stdin` 或环境变量输入，禁止把真实口令写入脚本或命令历史。
`mstsc /?`
条件：在 Windows 客户端核对当前系统版本支持的 `mstsc` 开关时使用。
作用：显示本机客户端帮助；不同 Windows 版本的受限管理模式与多显示器开关可能有差异。

判读：本机 WSL Kali 隔离环境执行 `xfreerdp /version` 与 `xfreerdp3 /version` 均返回 FreeRDP 3.32.2；用 `/pth:<NTHASH> +restricted-admin` 连接未监听的本地端口时，客户端接受了参数并进入 TCP 连接阶段，随后输出 `Connection refused [111]`、`ERRCONNECT_CONNECT_FAILED` 并失败，说明选项解析生效但未建立 RDP 会话。该测试未连接任何授权 Windows RDP 服务，也未验证口令、NLA 或 Restricted Admin 成功登录；真实目标的认证成功、账户权限与日志需在授权靶机继续核对。

## 预期输出与失败分支

- `xfreerdp /version` 返回版本号；若命令不存在，说明当前系统未安装 FreeRDP，改用 Windows `mstsc` 或安装对应客户端。
- 连接阶段出现 `Connection refused`、`Connection timed out` 或 `ERRCONNECT_CONNECT_FAILED`：3389/tcp 未监听、端口指定错误、防火墙或路由阻断；先核对网络与监听，不要反复尝试口令。
- 认证阶段失败（如 `ERRCONNECT_LOGON_FAILURE`、`ERRCONNECT_AUTHENTICATION_FAILED`）：用户名、域、口令、哈希或 NLA 配置不匹配；检查域限定格式与账户状态，避免重复失败导致锁定。
- Restricted Admin 或 `/pth` 被拒绝：目标禁用了 Restricted Admin（如注册表策略限制）、账户非管理员、目标要求 NLA 或不允许 NTLM 认证；确认授权目标策略后再决定是否使用其他认证方式。
- `/cert:ignore` 仅跳过证书校验；生产环境出现证书名称不匹配或指纹变更应先核对，不应习惯性关闭校验。
- `/drive` 或剪贴板重定向无权限：目标策略可能禁用了驱动器/剪贴板重定向，或会话账户权限不足；不要把重定向失败误判为 RDP 不可用。
- 使用 `/p` 或 `/pth` 时出现凭据会在进程列表暴露的警告：改用 `/from-stdin`、`/args-from` 或受控凭据管理方式，并在测试后清理历史记录。
- `mstsc` 启动后直接显示登录失败或凭据提示：`mstsc` 不会直接接受 NTLM 哈希；检查是否使用了正确账户与受限管理模式，不要在命令行硬编码口令。

## 对应检测观测

- Security 4624：登录类型 10（RemoteInteractive）通常对应交互式 RDP 登录；受限管理模式可能表现为不同登录类型，需结合目标策略与 4672 特权分配核对。
- Security 4625、4776：失败的远程交互登录与 NTLM 认证失败；连续失败可能触发账户锁定，应与授权测试窗口对应。
- `Microsoft-Windows-TerminalServices-LocalSessionManager/Operational` 事件 21、22、25（会话登录、重连、断开）与 `Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational` 事件 1149（网络认证成功）可补充 RDP 会话时间线。
- 目标进程：`mstsc.exe`、`xfreerdp` 在客户端侧出现；服务端会话进程、登录后启动的程序与用户配置文件活动需结合 EDR 核对。
- 网络流量：3389/tcp 的新建连接、证书与协议协商、异常来源 IP 或非工作时段会话；Suricata/Zeek/防火墙日志可用于确认连接是否真正建立。
- 重定向行为：驱动器映射、剪贴板传输或大文件复制可能触发 DLP/EDR 规则；检测时应关注目标会话的剪贴板与共享盘使用事件。

## 来源与许可

- FreeRDP 3.32.2：本地 WSL Kali 执行 `xfreerdp /version`、`xfreerdp /help` 与未监听端口的参数解析测试（2026-12-23）；`/pth`、`+restricted-admin`、`/from-stdin`、`/drive`、`/cert` 等选项来自本机帮助。
- Microsoft 文档：Remote Desktop Services、mstsc 命令行选项、Restricted Admin 模式配置与 Windows 安全审计登录类型；RDP 会话日志通道说明。
- 许可：FreeRDP 按其仓库 Apache-2.0 许可；Microsoft 文档按其 CC BY 4.0 条款；本卡仅用于已授权演练与防御验证，连接与重定向操作应在隔离靶场完成并清理。
