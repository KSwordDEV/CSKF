# WinRM 与 PowerShell 远程执行（R-WIN-06）

- 服务：WinRM/WSMan、PowerShell Remoting、WinRS ｜ 端口：5985/tcp（HTTP）、5986/tcp（HTTPS） ｜ 动作：端点与监听确认、远程会话与命令执行、NTLM 哈希登录语法、WinRM 日志核对 ｜ 工具：`Get-Service`、`Test-WSMan`、`New-PSSession`、`Invoke-Command`、`winrs`、`evil-winrm`、`wevtutil` ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1/7）、Evil-WinRM 4.1（WSL Kali） ｜ 前提：已授权目标启用 WinRM 且网络可达；本机巡查需可读取服务、端口与日志；远程会话需要目标账户及远程管理权限，`evil-winrm` 哈希登录需有效 NTLM 哈希且目标允许 NTLM 认证 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<COMMAND>`、`<SCRIPTS_DIR>`、`<EXES_DIR>`、`<EXE_PATH>`、`<ARGS>`、`<REALM>`、`<TICKET_FILE>`、`<SPN_PREFIX>`、`<PUBLIC_KEY>`、`<PRIVATE_KEY>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-174 补写）

## 端点与监听确认

`Get-Service WinRM`
条件：在 Windows 目标本机或已有管理会话中核对 WinRM 服务状态时使用。
作用：显示 WinRM 服务的 Status 与 StartType；服务停止时 `Test-WSMan` 和远程会话通常直接失败。
`Test-WSMan -ComputerName <TARGET>`
条件：需要确认 WSMan 端点是否响应以及协议栈版本时使用；不要求管理员权限。
作用：向目标发送 WS-Man Identify 请求，成功时输出 ProductVendor、ProductVersion 与 Stack 版本，不执行远程命令。
`netstat -ano | findstr ":5985 :5986"`
条件：在目标本机需要确认 WinRM 监听端口及对应进程时使用。
作用：筛选 5985/5986 的监听项；只看到 5985 表示 HTTP 监听存在，不能据此判断 HTTPS 或认证权限可用。
`winrs /?`
条件：Windows 客户端已安装 WinRS 且需要核对远程 shell 参数时使用。
作用：输出 `-r:ENDPOINT`、`-u:USERNAME`、`-p:PASSWORD`、`-unencrypted` 等选项，参数仅用于语法确认。

## 远程会话与命令

`New-PSSession -ComputerName <TARGET> -Credential (Get-Credential <USER>)`
条件：目标 WinRM 已启用、网络可达且当前账户有远程 PowerShell 权限时使用。
作用：建立 PowerShell Remoting 会话；非域或证书不受信任环境需要配置 TrustedHosts 或 HTTPS，配置属于改变信任边界，需先获得授权。
`Invoke-Command -ComputerName <TARGET> -Credential (Get-Credential <USER>) -ScriptBlock { <COMMAND> }`
条件：已具备目标 WinRM 访问权限且只需执行单条远程命令时使用。
作用：在远程会话中运行指定命令并返回输出；输出可能包含目标信息，按证据规范脱敏，不把远程访问成功等同于管理员权限。
`winrs -r:http://<TARGET>:5985/wsman -u:<USER> -p:<PASSWORD> cmd /c <COMMAND>`
条件：已获得合法账户口令且目标允许 WinRS 使用的认证方式时使用；明文参数会进入命令历史。
作用：通过 WSMan 远程执行 cmd 命令；认证失败通常返回 `Winrs error:Access is denied.`，权限不足时不应反复尝试未知口令。
`evil-winrm -i <TARGET> -u <USER> -p '<PASSWORD>' -P 5985`
条件：Kali/WSL 已安装 Evil-WinRM，目标开启 WinRM 且已有合法口令时使用。
作用：建立 WinRM 半交互 shell；`-P` 指定端口，默认 5985，认证失败时先核对账户状态、NTLM 策略与端口。
`evil-winrm -i <TARGET> -u <USER> -H <NTHASH> -P 5985`
条件：已取得有效 NTLM 哈希且目标允许哈希登录时使用；仅在授权测试中验证。
作用：使用 NTLM 哈希完成 WinRM 认证，不需要明文口令；失败时检查哈希格式（32 位十六进制 NT 哈希）、账户是否禁用或目标是否限制 NTLM。
`evil-winrm -i <TARGET> -u <USER> -p '<PASSWORD>' -S -P 5986`
条件：目标仅开放 HTTPS WinRM 5986 且客户端接受其证书时使用。
作用：通过 TLS 公开的 WinRM 端口连接；证书不受信任、端口未监听或 TLS 策略不匹配时会连接失败。

## Evil-WinRM 脚本、Kerberos 与证书（R-KALI-174 补写）

`evil-winrm -i <TARGET> -u <USER> -p '<PASSWORD>' -P 5985 -s <SCRIPTS_DIR>`
条件：已获授权且本地目录只含自备 `.ps1`/`.psd1`/`.psm1` 脚本时使用；目录不存在会报 `The directory "<SCRIPTS_DIR>" used for scripts was not found` 并退出 1，空路径报 `The directory used for scripts can't be empty`。
作用：启动时把目录内脚本文件名加入命令列表并显示 `menu` 菜单；在会话中输入与文件名一致的命令后，Evil-WinRM 读取本地文件、按 5000 字符分块 Base64 发送并以 `IEX` 在目标 PowerShell 会话内执行，不在磁盘落脚本文件。
`evil-winrm -i <TARGET> -u <USER> -p '<PASSWORD>' -P 5985 -e <EXES_DIR>`
条件：本地目录存放自备 .NET 可执行文件（`.exe`）并希望在 `menu` 中列出时使用；`-e` 只影响菜单枚举，目录需存在。
作用：读取 `<EXES_DIR>` 下的 `*.exe` 作为菜单项；真正执行时在会话内输入 `Invoke-Binary`，由客户端读取本地文件并 Base64 发送到目标，远程 `Invoke-Binary` 以 `[Reflection.Assembly]::Load` 在内存加载并调用入口点。
`Invoke-Binary <EXE_PATH> <ARGS>`
条件：已在 `evil-winrm` 交互会话内且只加载自备或授权测试程序时使用；`<EXE_PATH>` 是客户端本地路径，`<ARGS>` 写成逗号分隔的单个参数串（如 `arg1,arg2,arg3`），带空格时按源码 `tokenize` 只取第 2 个 token，需先用引号包成一个参数。
作用：远程 `Invoke-Binary` 从 Base64 还原程序集并执行；不传参数时只回显函数用法，路径写错时客户端打印 `Check filenames`，目标侧 .NET 异常或参数不匹配会在远程输出中返回。
`evil-winrm -i <TARGET> -r <REALM> -K <TICKET_FILE>`
条件：已取得授权测试账户的 Kerberos 票据，`/etc/krb5.conf` 已配置对应 realm 的 KDC，且 `<TARGET>` 使用 FQDN 时使用；`<TICKET_FILE>` 支持 ccache 与 kirbi（自动识别，kirbi 会先转换）。
作用：`-r` 把 realm 转为大写并启用 Kerberos 传输（默认服务前缀 `HTTP`）；`-K` 要求同时给 `-r`（否则报 `Realm (-r) is required when using ccache file (-K)`），文件不存在、不可读或为空分别报错并退出 1；未设置 `KRB5CCNAME` 时写入该变量，已设置时打印警告并沿用原值；`-i` 给 IP 会提示反向解析为 FQDN，取消则退出 1。
`evil-winrm -i <TARGET> -r <REALM> --spn <SPN_PREFIX>`
条件：Kerberos 服务主体前缀不是默认 `HTTP`（例如自定义 SPN 场景）时使用，需配合 `-r` 与有效票据或凭据。
作用：把 `<SPN_PREFIX>` 作为 `service` 传给 WinRM 连接；未同时给 `-r` 时打印 `Useless spn provided, only used for Kerberos auth` 警告；源码中 `-S` 与 `-r` 同用的分支未传 `service`，该组合下 `--spn` 不生效。
`evil-winrm -i <TARGET> -u <USER> -p '<PASSWORD>' -P 5986 -S -c <PUBLIC_KEY> -k <PRIVATE_KEY>`
条件：目标 WinRM 仅开放 HTTPS 且已准备授权测试用的客户端证书/私钥时使用；`-c` 与 `-k` 只在同时给 `-S` 时生效，任一文件不存在分别打印 `Path to provided public/private certificate file ... can't be found` 并退出 1。
作用：连接 `https://<TARGET>:5986/wsman`，以 `client_cert`/`client_key` 进行客户端证书认证并跳过服务端证书校验（`no_ssl_peer_verification: true`，仅限隔离靶场）；未加 `-S` 时打印 `Useless cert/s provided, SSL is not enabled` 并继续按普通 HTTP/口令方式连接。
`nxc winrm <TARGET> -u <USER> -p '<PASSWORD>' -x "<COMMAND>"`
条件：需要非交互地执行单条命令、且目标 WinRM 允许 NetExec 认证时使用；NetExec 1.5.1 的 `winrm` 协议模块在 Kali 中可用。
作用：`-x` 执行 cmd 命令、`-X` 执行 PowerShell 命令并回显结果；Evil-WinRM 4.1 本身没有 `-x`/`--command` 选项（任务清单中的 `-x` 需按此更正），单次命令应改用本命令或在 `evil-winrm` 会话内直接输入。

## 端点配置与日志核对

`Get-PSSessionConfiguration`
条件：以管理员身份在本机或目标 PowerShell 中核对 WSMan 端点配置时使用。
作用：列出 PowerShell Remoting 端点及权限；普通账户运行会返回 `Access is denied`，不能据此判断端点不存在。
`wevtutil qe Microsoft-Windows-WinRM/Operational /c:5 /f:text`
条件：当前账户有权限读取 WinRM Operational 日志且需要核对最近 WSMan 活动时使用。
作用：读取最近 5 条 WinRM/Operational 事件；不同版本的事件号与方向（客户端或服务端）需结合日志内容核对，不能仅凭单条事件认定远程命令已执行。

判读：本机隔离环境中 WinRM 服务为 Running/Automatic，仅 5985 监听，`Test-WSMan` 对环回端点成功返回协议栈信息；非提权会话执行 `New-PSSession -ComputerName <TARGET>` 得到 `Access is denied`，`winrs` 得到 `Winrs error:Access is denied.`，`Get-PSSessionConfiguration` 同样因非管理员被拒绝。WinRM/Operational 日志可读且已启用，可作为时间线核对入口。Evil-WinRM 4.1 的 `--help` 确认了 `-i`、`-u`、`-p`、`-H`、`-P`、`-S`、`-U`、`-r`、`-K`、`-s`、`-e`、`-l` 参数；远程认证与哈希登录未在非提权本机会话中执行，使用前须用授权账户在可控靶机验证。端点 Identify 成功只表示 WinRM 服务可达，不代表已获得认证或管理员权限。

## 预期输出与失败分支

- `Test-WSMan` 提示无法连接或超时：WinRM 服务未启动、5985/5986 未监听、防火墙或路由阻断；检查 `Get-Service WinRM`、监听端口与网络可达性，不反复尝试未知凭据。
- `Test-WSMan` 成功但 `New-PSSession`/`winrs` 返回 `Access is denied`：账户无远程管理权限、WSMan 端点 ACL 不允许、UAC 远程限制或环回限制生效；使用获授权的管理账户并核对端点配置。
- `WinRM client cannot process the request`、协商或加密不匹配：客户端与目标认证方式或 HTTP/HTTPS 设置不一致；优先核对 5986 证书与 5985 的认证配置，不在未授权环境关闭加密或信任限制。
- `evil-winrm` 连接拒绝、认证失败或收到 `NT_STATUS_LOGON_FAILURE`：端口未开放、口令或哈希错误、目标账户锁定/禁用、目标限制 NTLM；核对输入与账户状态，避免多次失败尝试触发锁定。
- `Get-PSSessionConfiguration` 或日志命令返回 `Access is denied`：当前会话不是管理员或无权读取对应日志通道；改为授权的管理会话，不能把访问拒绝误判为配置为空。
- 只看到 5985 监听而未看到 5986：目标未配置 HTTPS 监听；不要假设 TLS 可用，按授权范围选择 HTTP 或补查证书配置。
- Evil-WinRM 4.1 没有 `-x`/`--command`，传入 `-x` 时 OptionParser 打印 `invalid option: -x` 后输出用法并以 1 退出；单次命令用 `nxc winrm ... -x/-X` 或进入会话后输入。`-s`/`-e` 只枚举目录顶层文件（不递归），`-s` 只认 `.ps1`/`.psd1`/`.psm1`，`-e` 只认 `.exe`。
- `-K` 缺 `-r`、票据文件不存在/不可读/为空都会在连接前退出 1；Kerberos 目标给 IP 会停在反向解析提示上。`-c`/`-k` 未配 `-S` 只警告不生效，配 `-S` 后任一文件缺失退出 1；`--spn` 未配 `-r` 只警告，`-S` 与 `-r` 同用时源码不传 `service`。

## 对应检测观测

- `Microsoft-Windows-WinRM/Operational` 中的服务、客户端与连接事件；本机隔离环境确认该通道已启用且可读，事件含义需按 Windows 版本核对。
- 目标安全日志：网络登录 4624（登录类型 3）、管理员操作 4672、进程创建 4688/4689；启用脚本块日志时的 PowerShell Operational 4103/4104 可补充命令上下文。
- 主机进程：`wsmprovhost.exe`、`winrshost.exe` 及其子进程；WinRM 远程执行通常在目标侧产生对应宿主进程。
- 网络与流量：5985/5986 的 WSMan HTTP/SOAP 请求、跨主机连接与异常频次；Suricata/Zeek 或防火墙日志可提供会话与载荷线索。Evil-WinRM 默认 User-Agent 为 `Microsoft WinRM Client`，可用 `-a` 改写，UA 只能作辅助线索。
- 脚本与内存加载（R-KALI-174 补写）：`-s` 目录中的脚本由 `IEX` 在 `wsmprovhost.exe` 会话内执行，`Invoke-Binary` 通过 `[Reflection.Assembly]::Load` 在内存加载程序集，通常不落盘；启用 PowerShell 脚本块日志时可在 4104 看到分块 `$a += '...'` 与 Base64 解码特征，AMSI 与 EDR 内存扫描可补充，`menu`/`services` 等命令也会出现在会话输入中。
- Kerberos/证书：`-r`/`-K` 会向 KDC 请求票据并携带 Kerberos 认证的 WSMan 请求，`-S -c/-k` 会出现客户端证书 TLS 握手；可在域控 Kerberos 日志、目标 WinRM Operational 与 TLS 指纹中核对。

## 来源与许可

- 工具版本：Windows 10 Pro 19045（Windows PowerShell 5.1/7，隔离环境实测）、Evil-WinRM 4.1（`--help` 与本机隔离环境核对，2026-12-23）。
- Microsoft WinRM、PowerShell Remoting、WinRS 与 WSMan 文档；Evil-WinRM 4.1 帮助信息；相关检测通道按本机 Windows 日志实测核对。
- R-KALI-174 补写（`文档核对`，未连接真实 WinRM 服务）：依据 Kali `evil-winrm 4.1-0kali3` 包内 `bin/evil-winrm` 与 gemspec（deb SHA-256 `44ec33409a7e65b4502ed2efef4fdc3f4046a8dc19d9d2882b40fee8a6c75269`）、上游 `Hackplayers/evil-winrm` master 提交 `64d8e0f962`（2026-09-03）核对 `-s`/`-e`/`-k`/`-spn`/`-K`/`-c` 的行为、必填校验与错误文案；`nxc winrm -x/-X` 依据 NetExec 1.5.1 `nxc/protocols/winrm/proto_args.py`。补写部分未改动原靶场实测段落。
- 许可：Microsoft 文档 CC BY 4.0；Evil-WinRM 为 LGPL-3.0（Kali 包 `usr/share/doc/evil-winrm/copyright` 与 gemspec，原卡写的 MIT 此处更正）；NetExec 按其仓库许可；命令与输出按本地授权测试环境整理。
