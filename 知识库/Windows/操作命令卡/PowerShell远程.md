# PowerShell 远程与会话（R-WTOOL-19）

- 服务：WinRM / PowerShell Remoting ｜ 端口：5985/tcp（HTTP）、5986/tcp（HTTPS） ｜ 动作：检查 WinRM 服务与监听器，发起远程命令与会话并识别拒绝访问形态 ｜ 工具：`Get-Service`、`winrm`、`Invoke-Command`、`New-PSSession`、`winrs`、`Get-NetTCPConnection`、`Set-Item` ｜ 适用系统与版本：Windows 10/11；PowerShell 5.1 / PowerShell 7（pwsh），客户端与服务端同代或兼容 ｜ 前提：WinRM 服务运行、存在监听器、防火墙放行、客户端具备凭据与信任关系（域、`TrustedHosts` 或证书）；查看监听器需管理员 ｜ 占位符：`<TARGET_IP>` ｜ 证据状态：靶场实测

## 查看 WinRM 状态

`Get-Service WinRM`
条件：在客户端本机或目标上确认 WinRM 服务是否安装并运行。
作用：输出 `Status`（`Running`/`Stopped`）与 `StartType`；`Running` 只说明服务在跑，不等于允许远程连接。
`winrm enumerate winrm/config/listener`
条件：管理员会话下查看本机 WinRM 监听器（传输方式、地址、端口）时使用。
作用：列出每个监听器的 `Address`、`Transport`、`Port` 等；非管理员报 `WSManFault ... Access is denied.`，错误编号 `-2147024891 0x80070005`。
`Get-NetTCPConnection -LocalPort 5985`
条件：远程执行前确认本机（或目标）是否在监听 5985；HTTPS 用 5986。
作用：`-LocalPort` 过滤本地端口，输出 `State` 与 `OwningProcess`；无输出表示没有进程监听该端口。

## 远程连接与拒绝访问形态

`Invoke-Command -ComputerName <TARGET_IP> -ScriptBlock { whoami }`
条件：目标 5985/5986 可达、客户端已通过 Kerberos、`TrustedHosts` 或证书取得信任，并有可用凭据时使用。
作用：`-ComputerName` 指定目标，`-ScriptBlock` 在远端执行并返回输出（成功时返回远端身份）；拒绝时报 `AccessDenied`（`PSSessionStateBroken`），文本形如“连接到远程服务器失败…拒绝访问”。
`New-PSSession -ComputerName <TARGET_IP>`
条件：需要建立可复用的远程会话时使用；当前登录身份不足时加 `-Credential`。
作用：成功返回会话对象，可交给 `Enter-PSSession` 或 `Invoke-Command -Session`；失败报 `AccessDenied`（`PSSessionOpenFailed`）。
`New-PSSession -ComputerName <TARGET_IP> -Credential (Get-Credential)`
条件：需要以另一组凭据认证目标时使用，运行时交互输入凭据。
作用：`-Credential` 显式指定认证凭据；凭据错误同样表现为 `AccessDenied` 或登录失败。
`Set-Item WSMan:\localhost\Client\TrustedHosts -Value <TARGET_IP>`
条件：客户端以 NTLM/协商认证连接非域主机、且已获授权时使用；需管理员权限，会放宽本机对目标的信任校验，仅限受控环境。
作用：把目标地址加入本机客户端 `TrustedHosts` 列表；改用域账户或证书认证可避免这一改动。
`winrs -r:<TARGET_IP> whoami`
条件：WinRM 配置与信任关系已满足，需要用 WinRS 做远程命令冒烟验证时使用。
作用：`-r:` 指定远端主机，其后为要执行的命令；失败时返回 WinRM 错误码（如拒绝访问）而非命令输出。

## 预期输出与失败分支

- `Get-Service WinRM` 为 `Running` 但 `Invoke-Command`/`New-PSSession` 报 `AccessDenied`：服务运行不等于允许连接，依次检查监听器（`winrm enumerate winrm/config/listener`）、`TrustedHosts`、目标账户权限与防火墙。
- `winrm enumerate` 拒绝访问 → 换管理员会话，或用 `winrm get winrm/config` 查看配置。
- 想用 WSMan 连接非域主机 → 客户端需 `Set-Item WSMan:\localhost\Client\TrustedHosts -Value <TARGET_IP>`，或改用域/证书认证。
- `winrs` 帮助给出 `winrs -r:<host> <command>` 的参数格式，它依赖同一套 WinRM 配置与信任关系。

## 对应检测观测

- WinRM 连接对应 5985/5986 端口流量与 `Microsoft-Windows-WinRM/Operational` 日志；远程执行会在目标上留下 `wsmprovhost.exe` 子进程。
- 横向移动检测重点看：异常源 IP → 5985/5986，以及 `wsmprovhost.exe` 派生 `powershell.exe`/`cmd.exe`。

## 来源与许可

- Microsoft WinRM / PowerShell Remoting 官方文档与 `winrm`、`winrs`、`Invoke-Command`、`New-PSSession` 帮助。
- 项目自行补写，许可 MIT。
