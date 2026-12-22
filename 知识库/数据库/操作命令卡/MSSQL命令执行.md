# MSSQL 命令执行条件（R-DB-16）

- 适用系统与版本：本文标签为「文档核对」。本机 Kali WSL 无 MSSQL 服务端（`sqlcmd` 未装、无 `sqlservr`），命令写成来自 SQL Server 官方文档与 impacket 0.13.1 实际 `-h` 输出，未经服务端实测。
- 前提：已能连上 MSSQL（按 [MSSQL连接.md](MSSQL连接.md) 连接）；需要 `sysadmin` 或 `xp_cmdshell` 执行权限。
- 占位符：`<HOST>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`。
- 证据状态：文档核对。

## xp_cmdshell 开关链

```bash
# 查当前状态：value=1 表示开启
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC sp_configure 'show advanced options'; SELECT value_in_use FROM sys.configurations WHERE name='xp_cmdshell';"
# 开启：先开 show advanced options，再改 xp_cmdshell，最后 RECONFIGURE
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC sp_configure 'show advanced options', 1; RECONFIGURE; EXEC sp_configure 'xp_cmdshell', 1; RECONFIGURE;"
# 执行命令（需 sysadmin；结果以行返回）
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC xp_cmdshell 'whoami';"
# 关回去（不留痕的相反是留痕，审计需要确认时开）
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC sp_configure 'xp_cmdshell', 0; RECONFIGURE;"
```

文档要点：
- `xp_cmdshell` 默认关闭（SQL Server 2005+），要经 `sp_configure` 两层开关（`show advanced options` 与 `xp_cmdshell`）再 `RECONFIGURE`。
- 执行进程是 SQL Server 服务账户（默认 `MSSQLSERVER` 或域账户）的身份，在 `C:\Windows\System32` 下作为子进程；不是 `SYSTEM`。
- 返回的每行是 `output` 列，失败时首列 `NULL` 带错误信息。

## 其它执行面（文档核对）

```bash
# 1) OLE Automation 存储过程（需开启 Ole Automation Procedures）
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC sp_configure 'Ole Automation Procedures', 1; RECONFIGURE;"
# 2) CLR 集成（需启用 clr enabled 并导入程序集）
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "EXEC sp_configure 'clr enabled', 1; RECONFIGURE;"
# 3) 通过 linked server 执行（见 MSSQL文件与链接.md）
# 4) SQL Agent job（SQL Server Agent 服务需运行、需 msdb 角色）
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "SELECT job_id, name FROM msdb.dbo.sysjobs;"
# 5) 直接复用 impacket 交互 shell 的 cmd/shell 命令（impacket mssqlclient 内建 proxy 命令）
```

impacket 交互 shell 还提供（来自 impacket 的 `mssqlclient.py` 内建命令，文档核对）：
- `help` 看内建命令；`cmd`/`shell` 依赖 `xp_cmdshell` 开关；`enable_xp_cmdshell`/`disable_xp_cmdshell` 是 impacket 为方便而封装的开关；`enum_changed_pw`、`get_tcp_port` 等辅助命令。

## 痕迹与审计（文档核对）

- `xp_cmdshell` 调用在 SQL Server SQL 错误日志与 `sys.dm_exec_requests` 中可见；如果开启了 SQL Server Audit，`EXEC xp_cmdshell` 是 `AUDIT_ACTION` 事件。
- Windows 侧：事件 4688（进程创建）记录 `cmd.exe /c ...` 子进程，父进程为 `sqlservr.exe`；Sysmon Event ID 1 更细（命令行、父进程）。
- `sp_configure` 的改动留在 `sys.configurations` 里（`value_in_use`），`xp_cmdshell=1` 本身就是持久化线索；关闭操作也会变更该值。
- 执行账户是 SQL Server 服务账户；查服务账户身份用 `whoami /all`（在 `xp_cmdshell` 里运行）或服务管理器。

## 失败输出与下一分支（文档核对）

- `Msg 15281, Level 16, State 1: SQL Server blocked access to procedure 'sys.xp_cmdshell' ...` → 还没开 `xp_cmdshell`；按上面开关链打开。
- `Msg 5808 / Msg 15123: The configuration option 'xp_cmdshell' does not exist` → `show advanced options` 没开，`xp_cmdshell` 这个选项还没可见/不可改。
- `Msg 15404 / Login failed for user` → 执行账户或 impersonation 失败。
- `Msg 15247: User does not have permission to perform this action` → 需要 `sysadmin` 或 `ALTER SETTINGS` 服务器权限。
- `xp_cmdshell` 返回 NULL/无输出 → 命令执行成功但无 stdout，或服务账户无权限访问目标路径。

## 检测要点（可执行观测）

```sql
-- 1) 在 SQL 里直接查 xp_cmdshell 是否被打开（基线巡检）
SELECT name, value, value_in_use FROM sys.configurations WHERE name IN ('xp_cmdshell','show advanced options','Ole Automation Procedures','clr enabled');
-- 2) 查当前正在执行的会话与最近的查询（sys.dm_exec_requests 需要 VIEW SERVER STATE）
SELECT session_id, status, command, blocking_session_id, wait_type, sql_text FROM sys.dm_exec_requests CROSS APPLY sys.dm_exec_sql_text(sql_handle);
```

- Windows 进程审计里找 `sqlservr.exe` 的 `cmd.exe`/`powershell.exe` 子进程（4688 EventID 1 Sysmon）；非计划维护时间的这类子进程是高价值告警。
- SQL Server 默认跟踪（Default Trace）记录对象/配置变更，可查 `sys.fn_trace_gettable` 的 `EventClass=92/93` 等。

## 来源与许可

- 命令与选项来自 SQL Server 官方文档（`xp_cmdshell`、`sp_configure`、`Ole Automation Procedures`、`clr enabled`）与 Impacket v0.13.1 `impacket-mssqlclient -h` 输出（2026-12-21）；Impacket 为 BSD-3-Clause。
- 本卡无本机服务端实测，**标「文档核对」**；首次在真实环境使用前请先执行 `SELECT @@VERSION` 与 `sp_configure 'xp_cmdshell'` 只读确认。
