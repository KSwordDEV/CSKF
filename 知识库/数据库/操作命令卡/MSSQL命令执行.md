# MSSQL 命令执行条件（R-DB-16）

- 服务：MSSQL（SQL Server） ｜ 端口：1433/tcp（自定义 `<PORT>`） ｜ 动作：`xp_cmdshell` 开关与命令执行、其他执行面核查 ｜ 工具：`impacket-mssqlclient` ｜ 适用系统与版本：SQL Server 2005+（`xp_cmdshell` 默认关闭）、Impacket 0.13.x ｜ 前提：已能连上 MSSQL（见 [MSSQL连接.md](MSSQL连接.md)）；需要 `sysadmin` 或 `ALTER SETTINGS` 服务器权限 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PASS>` ｜ 证据状态：文档核对

## xp_cmdshell 开关链

`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC sp_configure 'show advanced options'; SELECT value_in_use FROM sys.configurations WHERE name='xp_cmdshell';"`
条件：已有可用登录，先只读确认当前状态时使用。
作用：`-command` 执行一段 SQL；`sp_configure 'show advanced options'` 不带值时只显示当前值，`sys.configurations.value_in_use=1` 表示 `xp_cmdshell` 已开启。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC sp_configure 'show advanced options', 1; RECONFIGURE; EXEC sp_configure 'xp_cmdshell', 1; RECONFIGURE;"`
条件：需要 `sysadmin` 或 `ALTER SETTINGS` 权限且目标尚未开启 `xp_cmdshell` 时使用。
作用：先打开 `show advanced options` 使 `xp_cmdshell` 选项可见，再改值为 1；每步改动后用 `RECONFIGURE` 生效。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC xp_cmdshell 'whoami';"`
条件：`xp_cmdshell` 已开启且有权限执行时使用；命令返回以行形式的输出。
作用：`EXEC xp_cmdshell '<命令>'` 以 SQL Server 服务账户身份拉起系统子进程并回显 stdout。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC sp_configure 'xp_cmdshell', 0; RECONFIGURE;"`
条件：测试结束后恢复原状、减少持久痕迹时使用。
作用：把 `xp_cmdshell` 改回 0 并 `RECONFIGURE` 生效。

文档要点：
- `xp_cmdshell` 默认关闭（SQL Server 2005+），要经 `sp_configure` 两层开关（`show advanced options` 与 `xp_cmdshell`）再 `RECONFIGURE`。
- 执行进程是 SQL Server 服务账户（默认 `MSSQLSERVER` 或域账户）的身份，在 `C:\Windows\System32` 下作为子进程；不是 `SYSTEM`。
- 返回的每行是 `output` 列，命令本身失败时可能返回 `NULL` 并附带错误信息。

## 其它执行面（文档核对）

`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC sp_configure 'Ole Automation Procedures', 1; RECONFIGURE;"`
条件：需要 `sysadmin`；目标是 OLE Automation 存储过程（`sp_OACreate` 等）执行面时使用。
作用：打开 `Ole Automation Procedures` 配置项，为后续 OLE 自动化调用做准备。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "EXEC sp_configure 'clr enabled', 1; RECONFIGURE;"`
条件：需要 `sysadmin`；目标是 CLR 集成（导入程序集后执行 .NET 代码）时使用。
作用：打开 `clr enabled` 配置项，之后还需导入并注册程序集。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "SELECT job_id, name FROM msdb.dbo.sysjobs;"`
条件：SQL Server Agent 服务在运行、当前登录有 `msdb` 角色权限时使用。
作用：列出 SQL Agent 作业，可作为计划任务方式的执行入口或排查线索。

- 通过 linked server 执行见 [MSSQL文件与链接.md](MSSQL文件与链接.md)。
- impacket 交互 shell 还提供内建命令：`help` 查看内建命令；`cmd`/`shell` 依赖 `xp_cmdshell` 开关；`enable_xp_cmdshell`/`disable_xp_cmdshell` 是 impacket 封装的开关；另有 `enum_changed_pw`、`get_tcp_port` 等辅助命令。

## 痕迹与审计（文档核对）

- `xp_cmdshell` 调用在 SQL Server SQL 错误日志与 `sys.dm_exec_requests` 中可见；若开启 SQL Server Audit，`EXEC xp_cmdshell` 属于可审计事件。
- Windows 侧：事件 4688（进程创建）记录 `cmd.exe /c ...` 子进程，父进程为 `sqlservr.exe`；Sysmon Event ID 1 更细（命令行、父进程）。
- `sp_configure` 的改动留在 `sys.configurations`（`value_in_use`）里，`xp_cmdshell=1` 本身就是持久化线索；关闭操作也会变更该值。
- 执行账户是 SQL Server 服务账户；服务身份可用 `whoami /all`（在 `xp_cmdshell` 里运行）或服务管理器确认。

## 预期输出与失败分支（文档核对）

- `Msg 15281, Level 16, State 1: SQL Server blocked access to procedure 'sys.xp_cmdshell' ...` → 还没开 `xp_cmdshell`；按上面的开关链打开。
- `Msg 5808 / Msg 15123: The configuration option 'xp_cmdshell' does not exist` → `show advanced options` 没开，`xp_cmdshell` 选项尚不可见/不可改。
- `Msg 15404 / Login failed for user` → 执行账户或 impersonation 失败。
- `Msg 15247: User does not have permission to perform this action` → 需要 `sysadmin` 或 `ALTER SETTINGS` 服务器权限。
- `xp_cmdshell` 返回 NULL 或无输出 → 命令执行成功但无 stdout，或服务账户无权限访问目标路径。

## 对应检测观测（可执行观测）

`SELECT name, value, value_in_use FROM sys.configurations WHERE name IN ('xp_cmdshell','show advanced options','Ole Automation Procedures','clr enabled');`
条件：在 SQL 会话中执行，作为基线巡检确认这几个高危配置项是否被打开。
作用：`value` 是配置值，`value_in_use` 是运行中生效值，两者不一致说明改了但未 `RECONFIGURE`。
`SELECT session_id, status, command, blocking_session_id, wait_type, text AS sql_text FROM sys.dm_exec_requests CROSS APPLY sys.dm_exec_sql_text(sql_handle);`
条件：需要 `VIEW SERVER STATE` 权限；查看当前正在执行的会话与语句时使用。
作用：`sys.dm_exec_requests` 提供活动请求，`CROSS APPLY sys.dm_exec_sql_text(sql_handle)` 还原对应 SQL 文本。

- Windows 进程审计里找 `sqlservr.exe` 的 `cmd.exe`/`powershell.exe` 子进程（4688 / Sysmon Event ID 1）；非计划维护时间的这类子进程是高价值告警。
- SQL Server 默认跟踪（Default Trace）记录对象与配置变更，可查 `sys.fn_trace_gettable` 中 `EventClass=92/93` 等事件。

## 来源与许可

- 命令与选项来自 SQL Server 官方文档（`xp_cmdshell`、`sp_configure`、`Ole Automation Procedures`、`clr enabled`）与 Impacket 0.13.x `impacket-mssqlclient -h` 核对输出；Impacket 为 BSD-3-Clause。
- 本卡未做服务端实测，证据状态为文档核对；首次在真实环境使用前先执行 `SELECT @@VERSION` 与只读查看 `sp_configure 'xp_cmdshell'` 确认。
