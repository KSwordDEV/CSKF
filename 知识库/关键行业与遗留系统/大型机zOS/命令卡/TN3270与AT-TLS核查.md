# TN3270、AT-TLS 与网络入口只读核查命令卡（R-DEEP-163）

本卡对应 RED-HANDOFF 条目 `R-DEEP-163`，针对 z/OS 通信入口提供只读核查：VTAM/APPN 与 TN3270E 会话入口、AT-TLS 证书与加密策略、OMVS/FTP 服务、z/OS Connect EE 的监听与身份边界。配套检测映射见 [zOS网络观测](../检测映射/zOS网络观测.md)；只读 SMF 检查见 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)。

证据状态：**文档核对**。IBM Documentation 在当前环境返回 HTTP 403，z/OS Communications Server 手册为版权文档，上游原文未取得；本卡命令与配置语句按公开手册通用口径静态核对，具体语法、选项名与配置文件数据集名称须按现场 z/OS CS 版本手册核对。未在真实 z/OS 系统或授权靶场运行任何命令，禁止对第三方系统扫描或探测。

## 1. 标题与范围与卡头

只允许在自有或书面授权的 z/OS 系统、以及授权测试主机上做只读显示与 TLS 握手探测；不修改 VTAM 定义、AT-TLS 策略、FTP 配置、OMVS 用户映射或 z/OS Connect EE 服务配置，不执行匿名 FTP 上传、不尝试登录 3270 应用、不发送业务请求。

服务：z/OS 通信入口（VTAM/APPN、TN3270E、AT-TLS、OMVS/FTP、z/OS Connect EE） ｜ 端口：TN3270 默认 `23/tcp` 或自定义 `<TN3270_PORT>`、AT-TLS 受保护端口 `<PORT>`、FTP 控制/数据端口 `<FTP_PORT>`/`<FTP_DATA_PORT>`、z/OS Connect `<ZCONNECT_PORT>` ｜ 动作：只读采集监听端口、会话与策略状态、TLS 证书与密码套件线索 ｜ 工具：z/OS `D TCPIP`/`NETSTAT` 显示命令、`openssl`、`nmap`（授权主机侧） ｜ 适用系统与版本：IBM z/OS 及 z/OS Communications Server（版本按现场核对）、OpenSSL 3.x ｜ 前提：已获书面授权且限定探测源 `<TEST_HOST_IP>`，不登录业务、不修改配置 ｜ 占位符：`<TCPIP_PROC>`、`<TARGET_IP>`、`<HOSTNAME>`、`<PORT>`、`<TN3270_PORT>`、`<FTP_PORT>`、`<FTP_DATA_PORT>`、`<ZCONNECT_PORT>`、`<TEST_HOST_IP>`、`<EVID_DIR>` ｜ 证据状态：文档核对

## 2. 机制与材料拆解

- **VTAM/APPN**：z/OS Communications Server 的 SNA/VTAM 组件管理逻辑单元（LU）、物理单元与 APPL 定义，配置通常在 `SYS1.VTAMLST` 的 major node/APPL 成员中（成员名与启动流程按现场核对）；APPN 提供网络节点路由与 LU 间会话。TN3270E 服务器作为 VTAM 应用把 Telnet 3270 会话映射到 VTAM LU；只读核查看 APPL/端口/会话表与配置快照，不改定义、不启停会话。
- **TN3270E**：Telnet 3270 增强协议在 TCP 上承载 3270 数据流，支持增强协商（TN3270E、3270-2D、BIND 图像、响应等）；服务器端配置涉及 TN3270E 初始化/映射语句（PORT/`BEGINVTAM`/LU 映射类语句与 TLS 配置，具体语句名随 z/OS CS 版本核对）。入口指纹来自端口、服务 banner/协商与 TLS 证书；不得尝试输入用户口令或进入应用事务。
- **AT-TLS**：由 TCP/IP 栈在传输层下方按策略决定哪些连接使用 TLS，策略通常来自 Policy Agent（PAGENT）加载的策略配置文件（如 `TTLS` 规则文件，以数据定义语句 `TTLSRule`、`TTLSGroupAction`、`TTLSEnvironmentAction`、`TTLSConnectionAction`、`TlsVersion`、`CipherSuites`、`HandshakeRole`、`CertificateLabel`/密钥环引用等描述；语句层级与关键字按现场 z/OS CS 手册核对）。只读核查关注：哪些端口有 AT-TLS 规则、允许的 TLS 版本与套件、证书/密钥环标签、是否允许回落明文（策略缺失会导致明文或握手失败）。
- **OMVS/FTP**：OMVS 把 z/OS UNIX 用户映射到 RACF/安全服务器 UID/GID（`BPX` 相关 profile、`USER` 段 OMVS 字段）；FTP 服务器（z/OS CS FTP server）使用配置数据集或 `PROFILE` 中的语句定义端口、匿名访问、认证与 TLS，日志输出到指定作业/日志。只读核查看 FTP 配置快照、匿名开关、AT-TLS 是否覆盖 FTP 端口与认证失败日志。
- **z/OS Connect EE**：z/OS Connect EE 在 Liberty/WebSphere 运行时上以 REST/JSON API 暴露 z/OS 资源与主机服务，端口可配置，认证授权依赖 SAF/RACF 资源与运行时安全配置（如 SSL、用户注册表/SAF 认证、API 提供者权限）。只读核查看 `NETSTAT PORT` 对应任务、服务配置快照与日志，不发业务 API 请求、不改服务配置。

## 2.6 入口指纹与证书策略核对表

| 入口 | 指纹线索 | 证书/策略核对项 | 只读证据 |
| --- | --- | --- | --- |
| TN3270E 明文/TLS | 监听端口、3270 协商或 TLS 证书 | 是否强制 TLS、允许的 TLS 版本与套件、证书标签 | `NETSTAT PORT`、`openssl s_client` 输出、配置快照 |
| FTP 控制/数据通道 | 21 端口或自定义端口、STARTTLS/TLS 握手 | 匿名是否关闭、控制与数据通道均受 TLS 保护、证书校验 | FTP 配置快照、`openssl -starttls ftp` 输出、FTP 日志 |
| z/OS Connect EE | HTTP/TLS 端口、证书、响应头线索（不发送业务请求） | TLS 配置、SAF 认证、API 暴露范围 | `NETSTAT PORT`、运行时 TLS 配置与日志 |
| VTAM/APPN APPL | APPL/LU 名称与会话入口 | 允许来源、未使用 APPL、会话限制 | `SYS1.VTAMLST` 快照与活动会话显示输出 |

证书策略检查顺序：先确认端口确实由 AT-TLS/应用 TLS 保护，再核对证书主题/有效期/签发链，最后核对策略允许的最低 TLS 版本与套件；任何一步因权限或日志缺失无法确认时标记「未核实」，不以握手成功推断配置合规。

## 3. 命令单元（同卡连续排布）

`D TCPIP,<TCPIP_PROC>,NETSTAT,PORT`
条件：在授权操作员控制台或 TSO/E 下只读显示 TCP/IP 监听端口与对应作业，命令语法与操作数按现场 z/OS CS 版本核对。
作用：确认 TN3270E、FTP、z/OS Connect EE 及管理端口是否监听，枚举非预期监听入口；不修改栈或端口配置。

`D TCPIP,<TCPIP_PROC>,NETSTAT,CONN`
条件：需要查看当前连接状态与会话线索时使用；输出可能较大，按端口/地址过滤并保存到 `<EVID_DIR>`。
作用：显示当前 TCP 连接、本地/远程地址与对应作业，辅助核对会话来源与连接状态；不主动断开连接。

`D TCPIP,<TCPIP_PROC>,NETSTAT,CONFIG`
条件：只读采集 TCP/IP 配置摘要（栈设置、已启用服务等）时使用。
作用：显示 TCP/IP 配置状态，用于与基线快照比对；不修改配置。

`D TCPIP,<TCPIP_PROC>,NETSTAT,TTLS`
条件：需要查看 AT-TLS 当前连接或策略状态时使用；子选项名按现场 z/OS CS 版本核对。
作用：显示 AT-TLS 连接/策略相关状态线索，用于核对哪些端口受 TLS 保护；不刷新策略、不改 PAGENT 配置。

`openssl s_client -connect <TARGET_IP>:<PORT> -servername <HOSTNAME> -tls1_2 -showcerts </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates -fingerprint -sha256`
条件：在授权测试主机 `<TEST_HOST_IP>` 上对已批准端口做 TLS 握手只读取证书，不登录应用。
作用：显示对端证书主题、签发者、有效期与 SHA-256 指纹，核对证书策略与到期时间；不在请求中发送凭据。

`nmap -sV -Pn -p <PORT> --script ssl-enum-ciphers <TARGET_IP>`
条件：仅在书面授权的测试范围内执行，探测源限定 `<TEST_HOST_IP>`，避免高频扫描。
作用：识别端口服务线索并枚举 TLS 版本/密码套件，核对是否出现弱协议或弱套件；可能被安全设备记录为扫描事件。

`openssl s_client -starttls ftp -connect <TARGET_IP>:<FTP_PORT> -tls1_2 </dev/null 2>&1 | grep -E 'Protocol|Cipher|Verify return code|subject='`
条件：授权核对 FTP 控制通道 TLS 时使用，不发送 FTP 认证凭据、不执行数据传输。
作用：验证 FTP 控制端口是否启用 TLS 及证书校验结果，判断是否存在明文 FTP 入口；不触发 `USER`/`PASS`。

`D TCPIP,<TCPIP_PROC>,NETSTAT,PORT | grep -iE '<ZCONNECT_PORT>|<TN3270_PORT>|<FTP_PORT>'`
条件：在支持管道过滤的授权 TSO/E 或自动化采集环境使用，只过滤已批准端口行。
作用：快速定位目标端口监听与作业名，减少导出无关连接信息；过滤表达式按现场环境核对。

## 3.1 采集留痕与复现边界

- 配置快照：VTAM APPL、TN3270E 初始化语句、AT-TLS 规则文件、FTP 配置、z/OS Connect 配置按受控方式导出，记录数据集名（占位）、导出时间、版本与哈希。
- 主机侧显示：保存 `NETSTAT PORT/CONN/CONFIG/TTLS` 的原始输出与执行时间，保留操作员会话记录；不把显示输出截断后当作完整清单。
- 客户端探测：记录源地址 `<TEST_HOST_IP>`、目标 `<TARGET_IP>`、端口、时间、命令原文与完整输出；失败时区分“连接被拒/超时/证书校验失败/协议不支持 TLS”，不重复尝试或更换工具绕过阻断。
- 复现边界：本文仅给出授权环境可复现的只读步骤；不允许对第三方部署或扫描，不提供绕过证书校验（如 `-k` 的结果不得作为合规依据）或降级到弱协议的步骤。

## 4. 配置拆解：网络入口与证书策略核对项

| 对象 | 只读配置快照位置（按现场核对） | 核对项 |
| --- | --- | --- |
| VTAM/APPN | `SYS1.VTAMLST` major node/APPL 成员、VTAM 启动参数 | APPL 名称、LU 池、允许会话的源网络、未使用定义 |
| TN3270E | z/OS CS PROFILE 数据集及 TN3270E 初始化/映射语句 | 监听端口、LU 映射、是否允许明文或仅 TLS、会话限制 |
| AT-TLS | PAGENT 策略文件（TTLS 规则）与 PAGENT 日志 | 端口规则覆盖、TLS 最低版本、禁用弱套件、证书标签与密钥环、回落明文策略 |
| OMVS | RACF `USER`/`BPX` 配置与 UNIX 映射快照 | UID=0 映射、daemon/服务账号、匿名或共享账号 |
| FTP | FTP 服务器配置语句/配置数据集与启动作业 | 匿名开关、认证方式、TLS 覆盖、数据通道端口与访问限制 |
| z/OS Connect EE | 服务运行时配置（server.xml/安全配置）与启动日志 | 监听端口、TLS 配置、SAF 用户注册表/认证、API 暴露范围 |

## 5. 预期输出与失败分支

- 成功：`NETSTAT PORT` 输出监听端口与作业名；`NETSTAT CONN` 返回连接状态行；`NETSTAT TTLS` 返回 AT-TLS 相关信息；`openssl s_client` 输出证书链与 `Verify return code: 0 (ok)` 或明确校验失败；`nmap` 给出服务/套件枚举。
- 失败：无权限返回 `ICH408I`/命令拒绝；端口未监听或防火墙拒绝时 `openssl` 返回连接失败/超时；AT-TLS 未覆盖端口时握手失败或返回明文 banner；`STARTTLS` 不被支持时返回错误。失败应记录为「未核实/入口不存在/策略缺口」并按现场复核。
- 空结果：`NETSTAT` 输出为空可能因命令选项/权限/栈未启动，不能判为“无监听”；无日志时先核对 FTP/TN3270E 作业是否启用日志与 SMF 记录。
- 停止条件：探测触发安全告警、连接被安全设备阻断、发现非授权来源或目标系统业务异常时立即停止并通知联系人；不重复扫描、不尝试绕过阻断。

## 6. 检测观测与核对清单

- 观测信号：TN3270E/FTP/z/OS Connect EE 端口的新增外部连接、非工作时间连接、来自非批准网段的扫描或握手失败风暴；AT-TLS 握手失败/证书错误/弱协议记录；FTP 匿名登录或多次认证失败；RACF/SAF 登录失败与资源授权拒绝（SMF Type 80 等）；OMVS 异常 UID 进程。
- 日志字段：SMF/通信服务器日志中的 `SMFID`、作业名（如 `TCPIP`/`TN3270`/`FTPD`/Liberty 作业）、用户 ID、本地/远程 IP 与端口、策略名、TLS 版本/套件、证书标签、返回码/原因码、时间；具体记录类型与字段写卡时按现场版本核对。
- 误报边界：授权扫描窗口、负载均衡健康检查、LPAR 间/集群内部流量、批处理 FTP 作业与软件发布会产生正常连接与握手；需结合源 IP 白名单、工单号与维护窗口收敛。日志未开启或未转储属覆盖缺口。
- ATT&CK ID：可对照 `T1046`（Network Service Discovery）、`T1133`（External Remote Services）、`T1078`（Valid Accounts）方向；具体技术/子技术编号写卡时按当前 ATT&CK 版本核对。
- 证据状态：文档核对。

## 7. 清理与回滚

- 本卡命令均为只读显示或授权主机侧 TLS/端口握手；不修改 z/OS 配置、不建立持久会话、不执行 FTP 登录或 API 调用。
- 清理测试主机上的临时输出，将证书/端口/连接摘要保存到加密 `<EVID_DIR>`；报告中不写真实主机名、IP、用户或证书私钥信息。
- 若误触发配置变更或扫描越界，立即停止、通知授权人并记录；z/OS 侧如误执行修改类命令，按变更/备份流程恢复并复核策略。

## 8. 来源与许可

- 来源：IBM z/OS Communications Server 公开文档（IP Configuration Guide、IP Configuration Reference、IP Programmer's Guide、z/OS Cryptographic Services AT-TLS 与 PAGENT 文档、TN3270E Server 与 FTP Server 文档、z/OS Connect EE 文档，IBM Documentation <https://www.ibm.com/docs/>）；OpenSSL 与 Nmap 官方手册；库内 [zOS网络观测](../检测映射/zOS网络观测.md)、[SMF审计检测映射](../检测映射/SMF审计检测映射.md)。
- 上游原文未取得：IBM Documentation 返回 HTTP 403，IBM 手册为版权文档，未随库复制；本卡不伪造手册页码或实测输出。
- 版本与取得时间：按公开手册通用口径核对，未绑定具体 z/OS CS 版本；取得时间 2026-12-24。
- 许可：IBM 文档与产品名称归 IBM 所有；OpenSSL/Nmap 文档归各自项目（Apache-2.0/GPL 等，按上游许可）；本卡补写内容采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 系统与授权测试源的只读核查；不对第三方系统扫描、不登录业务应用、不修改通信配置；命令语法与字段以现场版本手册核对。
- 证据状态：文档核对。
