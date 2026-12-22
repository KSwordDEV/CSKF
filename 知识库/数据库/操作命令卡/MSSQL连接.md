# MSSQL 连接与枚举（R-DB-15）

- 服务：MSSQL（SQL Server） ｜ 端口：1433/tcp（自定义 `<PORT>`；命名实例由 SQL Browser 1434 解析） ｜ 动作：连接、交互执行与 SQL 侧枚举 ｜ 工具：`impacket-mssqlclient`、`mssqlpwner`、`nmap`（`ms-sql-*` NSE）、`sqlcmd` ｜ 适用系统与版本：SQL Server 2012+；Impacket 0.13.x；nmap 7.9x ｜ 前提：目标端口可达；有账号口令、域凭据或 NTLM 哈希 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DOMAIN>`、`<USER>`、`<PASS>`、`<HASH>`、`<DB>`、`<SQL_FILE>` ｜ 证据状态：文档核对

## 连接命令行（impacket-mssqlclient）

`impacket-mssqlclient -h | head -5`
条件：核对本地 impacket 版本与支持的选项时使用。
作用：`-h` 打印帮助与版本行，`head -5` 只看开头。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -db '<DB>'`
条件：已有域/SQL 账号口令，且知道要连的库时使用；位置参数格式为 `[[domain/]username[:password]@]target`。
作用：口令登录，`-db` 指定默认数据库。
`impacket-mssqlclient '<DOMAIN>/<USER>@<TARGET_IP>'`
条件：不想把口令放在命令行时使用，避免进入进程列表与历史。
作用：省略口令，连接时交互提示输入。
`impacket-mssqlclient -windows-auth '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>'`
条件：目标走 Windows 认证（NTLM/Kerberos 域账号）而非 SQL 登录时使用。
作用：`-windows-auth` 强制 Windows 认证而不是 SQL 账号认证。
`impacket-mssqlclient -hashes :<HASH> '<DOMAIN>/<USER>@<TARGET_IP>'`
条件：已拿到 NTLM 哈希且无需明文口令时使用。
作用：`-hashes LMHASH:NTHASH` 做哈希传递，这里 LM 部分留空只给 NTLM 哈希。
`impacket-mssqlclient -k -no-pass '<DOMAIN>/<USER>@<TARGET_IP>' -port <PORT>`
条件：本地已有可用 Kerberos 票据（KRB5CCNAME）且目标为自定义端口时使用。
作用：`-k` 用 Kerberos 认证，`-no-pass` 不提示口令，`-port` 指定目标端口。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command 'SELECT @@VERSION'`
条件：做非交互单条/多条 SQL 验证时使用。
作用：`-command` 后接 SQL；整段 SQL 用引号包住，多条用分号隔开。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -file <SQL_FILE>`
条件：待执行语句较多或含引号嵌套时使用。
作用：`-file` 从文件逐条读取 SQL，比 `-command` 更稳。

`impacket-mssqlclient -h` 列出的选项：`-db DB`、`-windows-auth`、`-debug`、`-ts`、`-show`、`-command [COMMAND ...]`、`-file FILE`、`--host-name`、`--app-name`、`-hashes LMHASH:NTHASH`、`-no-pass`、`-k`、`-aesKey hex key`、`-dc-ip`、`-target-ip`、`-port`。判读：`-command` 只接受若干参数（用引号包住整段 SQL）；`-file` 更稳。

## 交互式 SQL shell 命令

进入 `impacket-mssqlclient` 后（来自 impacket 源码与官方 README）：

- `help`：列出 shell 内建命令；`!whoami`：执行本地系统命令。
- `EXEC sp_databases`：列库；`EXEC sp_tables`：列当前库表；`EXEC sp_columns users`：列结构。
- `SELECT @@VERSION`：版本；`SELECT SYSTEM_USER, IS_SRVROLEMEMBER('sysadmin')`：当前身份与是否 sysadmin。
- `EXEC sp_helplogins`：登录名与角色；`USE master`：切换库；`exit`：退出。
- `EXEC xp_cmdshell 'whoami'`：需先开启 `xp_cmdshell`（见 [MSSQL命令执行.md](MSSQL命令执行.md)）。

## 枚举与查询（SQL 侧）

`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command 'SELECT name FROM sys.databases; SELECT @@SERVERNAME, @@VERSION;'`
条件：登录成功后，一条命令拿库列表与实例身份。
作用：`sys.databases` 列可见库，`@@SERVERNAME` 与 `@@VERSION` 给出实例名与版本。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -command "SELECT SYSTEM_USER, IS_SRVROLEMEMBER('sysadmin'); SELECT r.name FROM sys.server_principals p JOIN sys.server_role_members m ON p.principal_id=m.member_principal_id JOIN sys.server_principals r ON r.principal_id=m.role_principal_id WHERE p.name=SYSTEM_USER;"`
条件：需要确认当前账号是否 sysadmin、拥有哪些服务器角色时使用。
作用：`IS_SRVROLEMEMBER('sysadmin')` 返回 1/0；后半句经角色成员关系表列出当前登录所属的服务器角色。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' -db '<DB>' -command "SELECT USER_NAME(), IS_MEMBER('db_owner'); SELECT name FROM sys.database_principals;"`
条件：需要查看当前库用户、是否 `db_owner` 及库内主体时使用。
作用：`USER_NAME()` 给出当前库用户，`IS_MEMBER('db_owner')` 判断库角色，`sys.database_principals` 列出库内用户与角色。

## 其他工具

`mssqlpwner -h | head -30`
条件：核对 mssqlpwner 版本与可用模块时使用。
作用：`-h` 打印用法与模块列表，`head -30` 截取开头。
`mssqlpwner '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' enumerate`
条件：已安装 mssqlpwner 且凭据可用时使用，做自动化枚举。
作用：按模块枚举实例信息、登录与权限。
`nmap -Pn -p 1433 --script 'ms-sql-info,ms-sql-ntlm-info,ms-sql-empty-password' <TARGET_IP>`
条件：不需要凭据，先确认端口、实例信息与是否空口令时使用。
作用：`-Pn` 跳过主机发现，`-p 1433` 指定端口，`--script` 调用对应 NSE 脚本。
`sqlcmd -S <TARGET_IP>,<PORT> -U <USER> -P '<PASS>' -Q 'SELECT @@VERSION'`
条件：在 Windows 或装有 mssql-tools 的 Linux 上使用；`-S` 的端口用逗号分隔。
作用：`sqlcmd` 单条查询，`-Q` 执行后退出。

nmap NSE 中与 MSSQL 相关的脚本包括 `ms-sql-info`、`ms-sql-empty-password`、`ms-sql-brute`、`ms-sql-config`、`ms-sql-query`、`ms-sql-tables`、`ms-sql-dump-hashes`、`ms-sql-hasdbaccess`、`ms-sql-xp-cmdshell`、`ms-sql-dac`、`ms-sql-ntlm-info`、`broadcast-ms-sql-discover`。此外 `python3 -c "import impacket; impacket.__version__"` 会报 `AttributeError`（impacket 0.13.x 无 `__version__` 属性），不是安装问题；Kali 下经 `/usr/bin/impacket-mssqlclient` 包装脚本调用即可。

## 失败输出与下一分支

- `Login failed for user '...'` → 账号/口令错，或该登录名无权限；换 `-windows-auth` 或哈希。
- `Cannot open database "<DB>" requested by the login` → 该账号无库访问权；先 `SELECT name FROM sys.databases` 看可用库。
- `TCP Provider: Error code 0x2749` / `Connection refused` → 端口不可达或 SQL Browser 没开（命名实例用 `-port` 指定真实端口）。
- `The target principal name is incorrect`（Kerberos）→ SPN 问题；加 `-dc-ip` 或正确 `--host-name`。
- `-h` 未列出 `-command` 用法或 `-command` 参数被拆分 → 用 `-file` 或进入交互 `SQL>` 输入。

## 对应检测观测

- SQL Server 默认错误日志 `ERRORLOG`（`C:\Program Files\Microsoft SQL Server\MSSQL*\MSSQL\Log\`）记录 `Login failed for user`；成功登录在 `sys.dm_exec_connections` / `sys.dm_exec_sessions` 里短暂可见。
- 大量 `sp_databases`、`SELECT name FROM sys.databases`、`IS_SRVROLEMEMBER` 查询属于枚举；SQL 审核规范或 Extended Events 可抓到。
- 从 Linux 发起的 impacket TDS 连接在 Windows 安全日志 4624/4625（登录类型 3）可对应；`-windows-auth` 与 SQL 登录审计字段不同。

## 来源与许可

- 参数来自 Impacket 0.13.x `impacket-mssqlclient -h` 核对输出与 impacket 官方文档；Impacket 为 BSD-3-Clause。
- NSE 脚本清单来自 Kali 自带 `/usr/share/nmap/scripts/`。
- 本卡无 MSSQL 服务端环境，**所有 SQL 语句未经服务端实测**，到真实环境执行请先跑 `-command 'SELECT 1'` 确认连通。
