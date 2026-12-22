# MSSQL 连接与枚举（R-DB-15）

- 适用系统与版本：本文标签为「文档核对」。本机 Kali WSL 无 MSSQL 服务端（`sqlcmd`/`mssql-cli` 未安装，`run3.txt:186-187`），实测部分缺失；命令与参数对照 `impacket-mssqlclient -h`（Impacket v0.13.1，2026-12-21 核对）与 `mssqlpwner -h` 写成。到真实 MSSQL 环境时需重新验证。
- 前提：可达的 MSSQL 端口（默认 1433）；有账号或可用 `-windows-auth`/hash。`impacket-mssqlclient` 已装（`/usr/bin/impacket-mssqlclient`）。
- 占位符：`<HOST>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<DB>`。
- 证据状态：文档核对（`impacket-mssqlclient -h` 实际输出于 2026-12-21；无服务端实测）。

## 连接命令行（impacket-mssqlclient）

```bash
# 版本
python3 -c "import impacket; print(impacket.__path__)"
impacket-mssqlclient -h | head -5
# 口令登录：[[domain/]username[:password]@]target
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -db '<DB>'
# 不写口令，交互提示
impacket-mssqlclient '<DOMAIN>/<USER>@<HOST>'
# Windows 认证（NTLM/Kerberos 走域账号）
impacket-mssqlclient -windows-auth '<DOMAIN>/<USER>:<PASSWORD>@<HOST>'
# 哈希传递（LMHASH:NTHASH），不带口令
impacket-mssqlclient -hashes :<NTHASH> '<DOMAIN>/<USER>@<HOST>'
# 指定端口、Krb5 缓存
impacket-mssqlclient -k -no-pass '<DOMAIN>/<USER>@<HOST>' -port 1433
# 非交互执行：-command 多语句；-file 从文件读命令
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command 'SELECT @@VERSION'
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -file queries.sql
```

实测的 `-h` 选项（`2026-12-21`）：`-db DB`、`-windows-auth`、`-debug`、`-ts`、`-show`、`-command [COMMAND ...]`、`-file FILE`、`--host-name`、`--app-name`、`-hashes LMHASH:NTHASH`、`-no-pass`、`-k`、`-aesKey hex key`、`-dc-ip`、`-target-ip`、`-port`。位置参数 `target` 形如 `[[domain/]username[:password]@]<targetName or address>`。判读：`-command` 只接受若干参数（用引号包住整段 SQL）；`-file` 更稳。

## 交互式 SQL shell 命令

进入 `impacket-mssqlclient` 后（文档核对，来自 impacket 源码与官方 README）：

```text
SQL> help                 # 列出 shell 内建命令
SQL> !whoami              # 本地系统命令
SQL> EXEC sp_databases    # 列库
SQL> EXEC sp_tables       # 列当前库表
SQL> EXEC sp_columns users   # 列结构
SQL> SELECT @@VERSION      # 版本
SQL> SELECT SYSTEM_USER, IS_SRVROLEMEMBER('sysadmin')   # 角色
SQL> EXEC sp_helplogins    # 登录名与角色
SQL> EXEC xp_cmdshell 'whoami'   # 需开启 xp_cmdshell（见 MSSQL命令执行.md）
SQL> USE master            # 切换库
SQL> exit
```

## 枚举与查询（SQL 侧）

```bash
# 一条命令拿库列表与本机身份
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command 'SELECT name FROM sys.databases; SELECT @@SERVERNAME, @@VERSION;'
# 当前账号是否 sysadmin、是否有服务器角色
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -command "SELECT SYSTEM_USER, IS_SRVROLEMEMBER('sysadmin'); SELECT r.name FROM sys.server_principals p JOIN sys.server_role_members m ON p.principal_id=m.member_principal_id JOIN sys.server_principals r ON r.principal_id=m.role_principal_id WHERE p.name=SYSTEM_USER;"
# 当前库用户与权限
impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' -db '<DB>' -command "SELECT USER_NAME(), IS_MEMBER('db_owner'); SELECT name FROM sys.database_principals;"
```

## 其他工具（本机可用性与范围）

```bash
# mssqlpwner：更自动化的枚举/代理/链式操作（已装 /usr/bin/mssqlpwner）
mssqlpwner -h | head -30
mssqlpwner '<DOMAIN>/<USER>:<PASSWORD>@<HOST>' enumerate
# nmap NSE（Kali 自带 /usr/share/nmap/scripts/）
nmap -Pn -p 1433 --script 'ms-sql-info,ms-sql-ntlm-info,ms-sql-empty-password' <HOST>
# sqlcmd（Windows 或装了 mssql-tools 的 Linux；本机缺失）
# sqlcmd -S <HOST>,1433 -U <USER> -P '<PASSWORD>' -Q 'SELECT @@VERSION'
```

实测工具可用性（`run3.txt:186-244`）：`sqlcmd`/`mssql-cli` 缺失；`impacket-mssqlclient` 与 `mssqlpwner` 有；NSE 里含 `ms-sql-info`、`ms-sql-empty-password`、`ms-sql-brute`、`ms-sql-config`、`ms-sql-query`、`ms-sql-tables`、`ms-sql-dump-hashes`、`ms-sql-hasdbaccess`、`ms-sql-xp-cmdshell`、`ms-sql-dac`、`ms-sql-ntlm-info`、`broadcast-ms-sql-discover`。`python3 -c "import impacket; impacket.__version__"` 在本机报 `AttributeError`（impacket 0.13.1 无 `__version__` 属性），不是安装问题；另 `/usr/bin/impacket-mssqlclient` 可用但 `python3 -m impacket.examples.mssqlclient` 报 `No module named`（Kali 用不同封装路径，走 `/usr/bin/impacket-mssqlclient` 即可）。

## 失败输出与下一分支

- `Login failed for user '...'` → 账号/口令错，或该登录名无权限；换 `-windows-auth` 或哈希。
- `Cannot open database "<DB>" requested by the login` → 该账号无库访问权；先 `SELECT name FROM sys.databases` 看可用库。
- `TCP Provider: Error code 0x2749` / `Connection refused` → 端口不可达或 SQL Browser 没开（命名实例用 `-port` 指定真实端口）。
- `The target principal name is incorrect`（Kerberos）→ SPN 问题；加 `-dc-ip <DC>` 或正确 `--host-name`。
- `Impacket v0.13.1` 的 `-h` 不列 `-command` 用法时 → 用 `-file` 或进交互 `SQL>` 输入。

## 对应检测观测

- SQL Server 默认错误日志 `ERRORLOG`（`C:\Program Files\Microsoft SQL Server\MSSQL*\MSSQL\Log\`）记录 `Login failed for user`；成功登录在 `sys.dm_exec_connections` / `sys.dm_exec_sessions` 里短暂可见。
- 大量 `sp_databases`、`SELECT name FROM sys.databases`、`IS_SRVROLEMEMBER` 查询属于枚举；SQL 审核规范或 Extended Events 可抓到。
- 从 Linux 发起的 impacket `TDS` 连接在 Windows 安全日志 4624/4625（登录类型 3）可对应；`-windows-auth` 与 SQL 登录审计字段不同。

## 来源与许可

- 参数来自 Impacket v0.13.1 `impacket-mssqlclient -h` 实际输出（2026-12-21）与 impacket 官方文档；Impacket 为 BSD-3-Clause。
- NSE 脚本路径与列表来自 Kali `/usr/share/nmap/scripts/` 实测（`raw/run3.txt`）。工具可用性来自 `raw/run3.txt:186-244`（本地）。
- 本卡因无 MSSQL 服务端，**所有 SQL 语句未在本机执行**，到真实环境执行请先跑 `-command 'SELECT 1'` 确认连通。
