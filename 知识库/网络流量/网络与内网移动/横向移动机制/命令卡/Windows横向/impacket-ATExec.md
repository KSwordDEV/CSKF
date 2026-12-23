# Impacket ATExec 远程计划任务执行（R-WIN-04）

- 服务：Task Scheduler RPC、SMB 输出回读 ｜ 端口：135/tcp 与动态 RPC 端口、445/tcp（读取 `ADMIN$` 输出时） ｜ 动作：通过任务计划 RPC 创建随机名称的一次性任务，以 LocalSystem 运行命令，读取并删除 `%windir%\Temp` 下输出文件，随后删除任务 ｜ 工具：`impacket-atexec`（Impacket v0.13.1，Kali/WSL）、`schtasks`、`Get-ScheduledTask` ｜ 适用系统与版本：面向 Windows 10/11、Windows Server；本地在 Windows 10 Pro 19045 与 Impacket v0.13.1 帮助/源码上核对 ｜ 前提：有效账户口令、NTLM 哈希或 Kerberos 票据；目标 Task Scheduler RPC 与 445/tcp 可达；账户具备远程任务创建/运行/删除权限；仅在授权隔离环境执行并核对任务与临时文件清理 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<DOMAIN>`、`<COMMAND>`、`<SESSION_ID>`、`<LMHASH>`、`<NTHASH>`、`<CODEC>` ｜ 证据状态：文档核对

## 基础执行与任务生命周期

`impacket-atexec -h`
条件：Kali/WSL 已安装 Impacket 0.13.1，需要确认 ATExec 的目标语法、会话、静默和认证参数时使用。
作用：显示 `target [command ...]` 及 `-session-id`、`-silentcommand`、`-codec`、`-hashes`、`-no-pass`、`-k`、`-dc-ip` 等选项；当前仅完成帮助与源码逻辑核对。
`impacket-atexec <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：目标为已授权 Windows 主机、任务计划 RPC 与 SMB 可达且账户具备远程任务权限时使用。
作用：通过任务计划 RPC 创建随机 8 位字母名称的隐藏任务，以 LocalSystem 运行 `cmd.exe /C <COMMAND> > %windir%\Temp\<随机>.tmp 2>&1`，取得最后运行信息后删除任务，再经 `ADMIN$\Temp` 读取并删除输出文件。
`impacket-atexec -session-id <SESSION_ID> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：需要把命令放到目标已有登录会话中运行，且不希望使用 `cmd.exe` 包装或回读输出时使用。
作用：启用 `TASK_RUN_USE_SESSION_ID` 并把 `<COMMAND>` 拆分为程序与参数直接运行；不产生输出文件，会话不存在时日志会提示会话无效。
`impacket-atexec -silentcommand <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：只需要创建并运行任务、不需要回读输出时使用。
作用：把 `<COMMAND>` 直接作为任务动作，跳过 `cmd.exe /C` 与 `%windir%\Temp` 输出回读；无法从工具确认命令返回码和标准输出。

## 认证与输出编码

`impacket-atexec -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已取得有效 NTLM 哈希、目标允许 NTLM 认证且已获授权时使用。
作用：用 NTLM 哈希认证任务计划 RPC 与 SMB；哈希格式或凭据错误会在认证阶段失败。
`impacket-atexec -k -no-pass <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已持有有效 Kerberos 票据、DNS/KDC 可达且目标接受 Kerberos 时使用。
作用：使用 ccache 等 Kerberos 票据认证；票据过期、SPN/主机名不匹配或时钟偏差会导致认证失败。
`impacket-atexec -codec <CODEC> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：回读输出出现乱码或解码错误，且已知目标控制台代码页时使用。
作用：指定输出文件解码方式（默认 UTF-8）；编码不匹配时仍会失败或输出替换字符，应先确认目标代码页。

## 清理核对

`schtasks /query /fo LIST`
条件：测试结束后需要核对是否残留随机名称任务时使用。
作用：列出本机计划任务；重点检查不属于基线、名称为 8 位随机字母或创建时间与测试窗口一致的任务，删除前再次核对任务动作与路径。
`Get-ScheduledTask | Where-Object { $_.TaskName -match '^[A-Za-z]{8}$' }`
条件：需要在 PowerShell 中筛选可疑的 8 位随机名称任务并进一步查看动作时使用。
作用：按任务名模式筛选计划任务；确认属于本次测试后再使用 `Unregister-ScheduledTask` 或任务计划 RPC 删除，不能仅凭名称误删其他任务。
`cmd /c dir \\<TARGET>\ADMIN$\Temp\*.tmp`
条件：授权环境中需要核对目标 `%windir%\Temp` 是否残留 ATExec 输出文件时使用。
作用：列出目标管理共享 `Temp` 目录下的临时文件；确认对应测试时间与随机文件名后清理，并记录是否残留。

## 预期输出与失败分支

- 成功时先输出创建任务、运行任务、删除任务与读取 `ADMIN$\Temp\<随机>.tmp` 的日志，随后打印命令输出；返回码非零时仍需核对任务执行结果。
- `STATUS_ACCESS_DENIED`、`rpc_s_access_denied` 或任务注册失败：账户缺少远程任务计划 RPC 权限、UAC 限制或目标任务计划服务策略拒绝；核对授权账户与目标服务状态。
- `STATUS_OBJECT_NAME_NOT_FOUND` 或读取临时文件超时：命令未生成输出文件、`%windir%\Temp` 路径不可用、共享访问被拒或命令仍在运行；查看任务最后运行结果并等待后重试读取。
- 任务创建成功但运行失败：目标任务计划 RPC、Principal/权限策略或安全软件拦截；检查残留任务并删除，必要时先验证简单的 `cmd /c whoami`。
- `-session-id` 提示会话不存在：目标没有对应登录会话或注销后会话 ID 已变化；改用默认模式或先核对实际会话号。
- 工具异常退出后任务或 `Temp` 临时文件仍在：必须使用 `schtasks`/`Get-ScheduledTask` 和共享目录核对，删除本次任务与输出文件并记录。

## 对应检测观测

- Security 4698（计划任务创建）、4699（删除）、4700（启用）、4702（更新）；Security 4688（`schtasks` 或服务派生进程，关注 LocalSystem 运行的 `cmd.exe` 与命令行）。
- `Microsoft-Windows-TaskScheduler/Operational`：任务注册、运行、完成、删除事件（如 106、111、200、201、102 等），字段中的随机任务名、LocalSystem 主体与触发时间；通道未启用时需结合其他遥测。
- Sysmon：事件 1（任务计划服务或 `svchost.exe` 派生的 `cmd.exe`/`powershell.exe`）、事件 11（`%windir%\Temp` 下随机 `.tmp` 文件）、事件 13（任务计划注册表键写入）。
- 文件与网络：`ADMIN$\Temp` 的 SMB 访问（Security 5140/5145）、135/tcp 及动态 RPC 的任务计划 RPC 调用、445/tcp 会话。
- EDR：随机任务名、隐藏任务、LocalSystem 高权限运行、`%windir%\Temp` 临时输出文件组合通常具有较高检出价值。

## 来源与许可

- 工具版本与帮助：Impacket v0.13.1 `impacket-atexec -h`（2026-12-23 在 WSL 核对）；`atexec.py` 显示随机 8 位字母任务名、LocalSystem、`cmd.exe /C ... > %windir%\Temp\<随机>.tmp`、任务删除及 `ADMIN$\Temp` 输出文件清理逻辑。
- Microsoft 文档：Task Scheduler RPC、计划任务事件 4698/4699/4700/4702、TaskScheduler Operational 日志与 Windows 安全审计；Sysmon 事件模型。
- 许可：Impacket 按其仓库 Apache-2.0 许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权隔离演练与防御验证。
