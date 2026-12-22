# PowerShell 远程与会话（R-WTOOL-19）

- 适用系统与版本：Windows 10/11（PowerShell 5.1 / pwsh 7）；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：WinRM 服务状态、监听器与凭据/信任关系都要满足；本机 WinRM 运行但本机连接被拒绝。
- 占位符：`<HOST>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run3.txt:121-158`、`run2.txt:648-675`。

## 查看 WinRM 状态

```powershell
Get-Service WinRM
winrm enumerate winrm/config/listener
```

实测（`run3.txt:121-139`）：`WinRM` 服务 `Status Running`、`StartType Automatic`；随后 `winrm enumerate winrm/config/listener` 报 `WSManFault ... Access is denied.`，错误编号 `-2147024891 0x80070005`。

## 本机远程连接（实测被拒绝的形态）

```powershell
Invoke-Command -ComputerName localhost -ScriptBlock { whoami }
New-PSSession -ComputerName localhost
```

实测（`run3.txt:140-158`）：`Invoke-Command` 报 `[localhost] 连接到远程服务器 localhost 失败，并显示以下错误消息: 拒绝访问`（`AccessDenied,PSSessionStateBroken`）；`New-PSSession` 同样 `AccessDenied,PSSessionOpenFailed`。判读：WinRM 服务运行 != 允许连接；本机没配监听器/信任时，即使服务起来也会拒绝。

## 工具边界

- `winrs` 用法（`run2.txt:648-675`，58 行帮助）可看 `winrs -r:<HOST> <COMMAND>` 的参数格式；它依赖 WinRM 配置。
- 远程执行前先确认：`Get-NetTCPConnection -LocalPort 5985`（HTTP）或 5986（HTTPS）是否监听、防火墙是否放行、目标是否在 `TrustedHosts` 或域内。
- 凭据可用 `-Credential (Get-Credential)` 或 `New-PSSession -Credential`。

## 失败输出与下一分支

- `AccessDenied,PSSessionStateBroken` → 检查 WinRM 监听器、`TrustedHosts`、目标账户权限。
- `winrm enumerate` 拒绝访问 → 管理员会话或检查 WinRM 服务配置（`winrm get winrm/config`）。
- 想用 WSMan 连接非域主机 → 客户端需 `Set-Item WSMan:\localhost\Client\TrustedHosts -Value <HOST>`（或域/证书认证）。

## 对应检测观测

- WinRM 连接对应 5985/5986 端口流量与 `Microsoft-Windows-WinRM/Operational` 日志；远程执行会在目标上留下 `wsmprovhost.exe` 子进程。
- 横向移动检测重点看：异常源 IP → 5985/5986、`wsmprovhost.exe` 派生 `powershell.exe`/`cmd.exe`。

## 来源与许可

- Microsoft WinRM/PowerShell Remoting 参考；本机实测 `run3.txt:121-158`、`run2.txt:648-675`。
- 项目自行补写，许可 MIT。
