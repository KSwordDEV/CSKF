# WinRM 与 PowerShell 远程执行（R-WIN-06）

- 服务：WinRM/WSMan、PowerShell Remoting、WinRS ｜ 端口：5985/tcp（HTTP）、5986/tcp（HTTPS） ｜ 动作：端点与监听确认、远程会话与命令执行、NTLM 哈希登录语法、WinRM 日志核对 ｜ 工具：`Get-Service`、`Test-WSMan`、`New-PSSession`、`Invoke-Command`、`winrs`、`evil-winrm`、`wevtutil` ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1/7）、Evil-WinRM 4.1（WSL Kali） ｜ 前提：已授权目标启用 WinRM 且网络可达；本机巡查需可读取服务、端口与日志；远程会话需要目标账户及远程管理权限，`evil-winrm` 哈希登录需有效 NTLM 哈希且目标允许 NTLM 认证 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<COMMAND>` ｜ 证据状态：靶场实测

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

## 对应检测观测

- `Microsoft-Windows-WinRM/Operational` 中的服务、客户端与连接事件；本机隔离环境确认该通道已启用且可读，事件含义需按 Windows 版本核对。
- 目标安全日志：网络登录 4624（登录类型 3）、管理员操作 4672、进程创建 4688/4689；启用脚本块日志时的 PowerShell Operational 4103/4104 可补充命令上下文。
- 主机进程：`wsmprovhost.exe`、`winrshost.exe` 及其子进程；WinRM 远程执行通常在目标侧产生对应宿主进程。
- 网络与流量：5985/5986 的 WSMan HTTP/SOAP 请求、跨主机连接与异常频次；Suricata/Zeek 或防火墙日志可提供会话与载荷线索。

## 来源与许可

- 工具版本：Windows 10 Pro 19045（Windows PowerShell 5.1/7，隔离环境实测）、Evil-WinRM 4.1（`--help` 与本机隔离环境核对，2026-12-23）。
- Microsoft WinRM、PowerShell Remoting、WinRS 与 WSMan 文档；Evil-WinRM 4.1 帮助信息；相关检测通道按本机 Windows 日志实测核对。
- 许可：Microsoft 文档 CC BY 4.0；Evil-WinRM 按其仓库许可（MIT）；命令与输出按本地授权测试环境整理。
