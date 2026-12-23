# WMI 远程查询与进程启动（R-WIN-07）

- 服务：WMI/CIM、DCOM/RPC、Win32_Process ｜ 端口：135/tcp 及动态 RPC 端口 ｜ 动作：本机系统查询、进程启动、服务与类核对、Impacket WMI 远程执行语法、WMI 活动日志核对 ｜ 工具：`wmic`、`Invoke-CimMethod`、`Get-CimInstance`、`Get-CimClass`、`impacket-wmiexec`、`wevtutil` ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1/7）、Impacket 0.13.1（Kali/WSL） ｜ 前提：本机命令需相应 WMI/CIM 权限；远程 WMI 需目标 135/tcp 与动态 RPC 可达、账户有远程 WMI/DCOM 权限，通常为管理员组；执行命令仅在授权隔离环境中进行 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<DOMAIN>`、`<LMHASH>`、`<NTHASH>`、`<COMMAND>` ｜ 证据状态：靶场实测

## 本机查询与进程启动

`wmic os get Caption,Version /value`
条件：Windows 10/11 仍保留 WMIC 且用于确认系统版本与 WMI 可用性时使用。
作用：输出操作系统名称与版本；较新 Windows 版本可能已移除 WMIC，此时改用 CIM cmdlet，不把命令不存在当作 WMI 服务故障。
`wmic /node:<TARGET> computersystem get Name /value`
条件：具有目标远程 WMI 查询权限且网络与 RPC 可达时使用。
作用：通过 DCOM 查询远端 ComputerSystem 的 Name；认证失败、RPC 不可达与权限不足会返回不同错误，应分别核对。
`wmic process call create 'cmd.exe /c <COMMAND>'`
条件：本机 WMI 服务可用且仅在授权环境验证进程创建时使用。
作用：调用 `Win32_Process.Create` 启动子进程并返回 `ReturnValue` 与 `ProcessId`；`ReturnValue=0` 只代表请求被接受，不代表命令输出或后续权限成立。
`Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='cmd.exe /c <COMMAND>'}`
条件：PowerShell 3.0 及以上且 CIM/WMI 可用时使用，作为 WMIC 的替代写法。
作用：调用同一 WMI 类方法创建本地进程，输出 `ReturnValue` 与 `ProcessId`；命令参数中的引号与重定向需按 PowerShell 规则转义。
`Invoke-CimMethod -ComputerName <TARGET> -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='cmd.exe /c <COMMAND>'}`
条件：已有目标远程 WMI 权限且 135/tcp 与动态 RPC 通道可达时使用。
作用：跨主机调用 `Win32_Process.Create`；认证或 RPC 失败时先检查防火墙、名称解析与 DCOM 权限，不盲目重试。
`Get-CimInstance Win32_Service -Filter "Name='Winmgmt'"`
条件：需要确认 WMI 服务本身状态与启动配置时使用。
作用：返回 `Winmgmt` 的 State、StartMode 与 PathName；服务停止时多数 WMI/CIM 查询会失败。
`Get-CimClass -ClassName Win32_Process`
条件：需要确认本地 CIM 类元数据和方法可用性时使用。
作用：显示类名、方法和属性，用于确认 `Win32_Process` 可被查询与调用。

## 远程 WMI 工具语法

`impacket-wmiexec -h`
条件：Kali/WSL 已安装 Impacket 0.13.1 且需要核对外部 WMI 执行工具参数时使用。
作用：列出远程目标语法与选项，包括 `-share`、`-nooutput`、`-shell-type`、`-hashes`、`-no-pass`、`-k`、`-aesKey`、`-dc-ip`、`-target-ip`。
`impacket-wmiexec <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：已获得合法凭据、目标 135/tcp 与动态 RPC 可达且账户有 WMI 权限时使用。
作用：通过 WMI 创建远程进程并回读输出；认证失败通常提示 SMB 或 WMI 访问被拒绝，需核对凭据、共享与 DCOM/RPC 配置。
`impacket-wmiexec -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>@<TARGET>`
条件：已取得有效 NTLM 哈希且目标允许 NTLM 认证时使用。
作用：使用哈希进行远程 WMI 登录；`LMHASH` 可为空值时按工具要求提供占位格式，失败时核对哈希长度与目标认证策略。
`impacket-wmiexec -k -no-pass <DOMAIN>/<USER>@<TARGET>`
条件：已有有效 Kerberos 票据、DNS 与 KDC 配置正确并授权测试时使用。
作用：使用 Kerberos 认证调用 WMI；票据过期、时钟偏差或名称不匹配会导致认证失败。

## WMI 活动日志核对

`wevtutil qe Microsoft-Windows-WMI-Activity/Operational /c:2 /f:text`
条件：当前账户有权限读取 WMI-Activity/Operational 日志时使用。
作用：查看最近 WMI 操作事件；本机实测该通道已启用并可读，事件包含 ClientMachine、ClientProcessId、Operation 与 ResultCode 等字段。

判读：本机隔离环境（Windows 10 Pro 19045，非提权）中 `wmic os get Caption,Version /value` 和 `wmic /node:<TARGET> computersystem get Name /value` 对环回端点成功返回系统信息；`wmic process call create` 返回 `ReturnValue=0` 与进程号，`Invoke-CimMethod` 在本地与 `-ComputerName` 形式下同样返回 0，且子进程实际写出并读回标记内容。`Win32_Service` 显示 Winmgmt 为 Running/Auto，`Get-CimClass` 可列出 `Win32_Process`。`WMI-Activity/Operational` 已启用、记录数非零，可读事件 5858 的 ClientMachine、ClientProcessId、Operation、ResultCode 字段。`impacket-wmiexec -h` 已核对参数；远程 WMI 认证与外部凭据登录未在隔离环境执行，需在授权靶机验证。`ReturnValue=0` 仅表示 WMI 接受调用，命令是否成功、子进程是否存在及输出内容需另行验证。

## 预期输出与失败分支

- `0x800706BA` 或 `RPC server is unavailable`：目标 RPC 服务未运行、135/tcp 或动态 RPC 端口被防火墙阻断、名称解析失败；检查网络与服务状态后再重试。
- `0x80070005`、`Access denied` 或 `Not authorized`：当前账户无本地/远程 WMI 权限、DCOM 配置拒绝或目标 UAC/策略限制；使用授权管理员账户，避免反复尝试未知凭据。
- `Invalid class` 或 `Invalid namespace`：目标 WMI 服务异常、类不存在或查询范围错误；先用 `Get-CimClass` 或 `Get-CimInstance` 验证基础查询。
- `wmic` 命令不存在：较新 Windows 版本可能已移除 WMIC；使用 `Get-CimInstance`、`Invoke-CimMethod` 查询，不据此判定目标不可达。
- `impacket-wmiexec` 返回 `STATUS_ACCESS_DENIED`、`SMB connection failed` 或认证错误：凭据、哈希、SMB 445/tcp、NTLM 策略或目标防火墙不满足；核对目标主机名/IP 与协议前置条件。
- `Invoke-CimMethod` 返回非零 `ReturnValue`：进程创建被拒绝或参数/路径无效；结合返回码与 WMI 日志排查，不能把非零结果写成命令执行成功。
- WMI 日志读取被拒绝或没有记录：账户权限不足或日志通道未启用；使用授权的日志读取方式，并结合其他主机遥测判断。

## 对应检测观测

- `Microsoft-Windows-WMI-Activity/Operational`：5857、5858、5860、5861 等事件及字段（Operation、ClientMachine、ClientProcessId、ResultCode）；本机隔离环境实测 5858 可读。
- Security 日志：4624（网络登录类型 3）、4672（管理员登录）、4688/4689（进程创建与退出）；WMI 启动的子进程常表现为 `WmiPrvSE.exe` 的子进程。
- Sysmon（若部署）：事件 1 进程创建（父进程为 `WmiPrvSE.exe`）、3 网络连接、11 文件创建；Sysmon 与 EDR 可补充完整命令行与父进程链。
- 网络与 RPC：DCOM/RPC 的 135/tcp 及动态端口连接、SMB 445/tcp 会话、异常高频 `Win32_Process.Create` 调用。
- WMI 持久化相关对象（若环境中存在）：`__EventFilter`、`CommandLineEventConsumer` 等订阅对象与 WMI 日志组合核对；不要仅凭对象名称误判为恶意。

## 来源与许可

- 工具版本：Windows 10 Pro 19045（PowerShell 5.1/7，隔离环境实测）、Impacket 0.13.1（`impacket-wmiexec -h` 核对，2026-12-23）。
- Microsoft Win32_Process、WMI/CIM、DCOM 与 WMI-Activity 日志文档；Impacket `wmiexec` 帮助信息；相关事件字段按本机隔离环境日志实测核对。
- 许可：Microsoft 文档 CC BY 4.0；Impacket 按其仓库 Apache 2.0 许可；命令按本地授权测试环境整理。
