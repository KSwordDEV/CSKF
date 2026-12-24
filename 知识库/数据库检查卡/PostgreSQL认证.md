# PostgreSQL 角色与认证检查

核对 PostgreSQL 的 `pg_hba.conf` 认证规则（重点是 `trust`、监听地址与网段范围）、登录角色属性（超级用户、绕过行级安全、文件/程序执行预定义角色）、空口令账户以及扩展安装与归属权限。只读查询与读取配置文件，不修改角色、规则或扩展。

适用系统与版本：PostgreSQL 13–18（Linux 包安装实例为主，含 Debian/Ubuntu 与 RHEL 系；Windows 本机只读 SQL 同样适用） ｜ 权限与前提：本机或已授权跳板机；读取 `hba_file` 与 `pg_authid` 需要超级用户或 `pg_read_all_settings`/`pg_read_all_data` 中对应权限，本机用 `sudo -u postgres psql` 对等认证 ｜ 完整命令：`psql` 查 `pg_hba_file_rules`、`pg_roles`、`pg_authid`、`pg_auth_members`、`pg_extension` 与 `grep` 核对 `pg_hba.conf` 文本、`ss -lntp` 查监听地址 ｜ 预期输出或字段样例：`auth_method` 为 `scram-sha-256`/`md5`/`cert`/`gss` 等，无宽泛 `trust`；`rolsuper` 仅限少数管理账户 ｜ 失败或空结果判据：非超级用户执行 `SHOW hba_file` 或查 `pg_authid` 报 `permission denied` 时改由 DBA 账号执行，不将空结果判为正常 ｜ 对应事件与日志字段：PostgreSQL 日志 `<LOG_PATH>` 中 `FATAL: password authentication failed`、`FATAL: no pg_hba.conf entry`、`FATAL: role ... does not exist` 与 `log_connections` 的 `connection authorized`；Windows 应用程序事件日志来源 `PostgreSQL`（`<EVENT_ID>` 写卡时核对） ｜ 来源与许可：PostgreSQL Global Development Group 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- PostgreSQL 13–18。`pg_hba_file_rules` 自 PostgreSQL 10 起提供；`pg_roles.rolbypassrls` 自 9.5 起提供；扩展版本可信标记 `pg_available_extension_versions.trusted` 自 PostgreSQL 13 起提供；PG 16 起 `pg_hba_file_rules` 增加 `file_name`、`line_number` 以支持 `include`/`include_if_exists` 文件追踪。
- 生产实例常为源码编译或厂商发行版，配置文件可能通过 `ALTER SYSTEM` 写入 `<DATA_DIR>/postgresql.auto.conf` 覆盖主配置；`pg_settings.source` 与 `pg_hba_file_rules` 反映数据库内部实际加载状态，比单独读磁盘文本更可靠。
- 本卡按官方文档核对视图列名与报错字符串，未在靶场实例执行。

## 权限与前提

- 只读检查。优先在数据库本机执行 `sudo -u postgres psql -X`（Debian/Ubuntu 默认走 Unix 域套接字 `peer` 认证，不消耗口令试错次数）；远程执行需 `<TARGET_IP>` 网络可达且该源 IP 已被 `pg_hba.conf` 放行。
- 权限边界：`pg_hba_file_rules` 需要超级用户或 `pg_read_all_settings`（PostgreSQL 12+ 还需 `pg_read_all_settings` 或超级用户；部分早期版本要求超级用户）；`pg_authid` 任何用户可读自身行受限，读取其他角色的 `rolpassword` 元数据需超级用户或 `pg_read_all_data` 不涵盖的 `pg_authid` 权限（`pg_authid` 仅超级用户或特定显式授权可读，普通角色查 `pg_roles` 即可，本卡查空口令使用 `pg_authid` 且不回显口令散列）。
- 参数占位符：`<TARGET_IP>`（目标数据库地址，文档示例 `192.0.2.10`）、`<PG_PORT>`（默认 `5432`）、`<USER>`（角色名占位符）、`<DB>`（数据库名占位符）、`<PG_MAJOR>`（主版本号如 `16`）、`<CLUSTER>`（Debian 集群名如 `main`）、`<LOG_PATH>`（日志文件路径占位符）。
- 外部 TCP 连通测试会触发一次认证失败/成功日志；只用手动一两次测试，禁止循环猜测口令。口令不写进命令行参数（避免进入 shell history 与进程列表），需要时用交互提示或权限为 `0600` 的 `.pgpass`。

## 完整命令

### 1. 本机定位配置并核对 `pg_hba.conf` 与监听地址（Linux）

```bash
# 1) 读取实例实际使用的 hba_file、配置文件、数据目录、监听地址与 SSL 开关（-AtX 去对齐与 .psqlrc，避免个人配置干扰）。
sudo -u postgres psql -AtX -d postgres -c \
  "SELECT name || '=' || setting FROM pg_settings WHERE name IN ('hba_file','config_file','data_directory','listen_addresses','ssl','password_encryption') ORDER BY name;"

# 2) 直接用 SQL 视图查看已加载到内存并生效的规则（含 error 列语法错误提示，PG 各版本列名略有差异故用 SELECT *）。
sudo -u postgres psql -x -X -d postgres -c "SELECT * FROM pg_hba_file_rules ORDER BY 1;"
sudo -u postgres psql -x -X -d postgres -c "SELECT * FROM pg_hba_file_rules WHERE error IS NOT NULL;"

# 3) 对照磁盘文本：过滤注释与空行，核对数据库内部读取是否遗漏 include 文件或行。
HBA_FILE="$(sudo -u postgres psql -AtX -d postgres -c 'SHOW hba_file')"
sudo grep -Ev '^[[:space:]]*(#|$)' "$HBA_FILE"

# 4) 筛选高风险规则：trust 认证、覆盖全网段（all、0.0.0.0/0、::/0）与匹配所有用户/数据库的规则。
sudo -u postgres psql -X -d postgres -c \
  "SELECT * FROM pg_hba_file_rules WHERE auth_method = 'trust' OR address IN ('0.0.0.0/0', '::/0', 'all') OR 'all' = ANY(user_name) OR 'all' = ANY(database);"

# 5) 实际套接字监听地址：确认 5432/<PG_PORT> 是否只绑定 127.0.0.1 还是 0.0.0.0/*（数据库内监听与主机防火墙要同时判断）。
sudo ss -lntp | grep -E ':(5432|<PG_PORT>)\b' || sudo netstat -lntp 2>/dev/null | grep -E ':(5432|<PG_PORT>)\b'
```

参数就地说明：`psql -X` 不读取 `~/.psqlrc`；`-A -t` 输出无分隔对齐的纯文本便于脚本取值；`-x` 按行展开字段便于阅读 `pg_hba_file_rules` 的数组列；`pg_hba_file_rules` 中 `database` 与 `user_name` 是 `text[]` 数组，包含 `all` 或逗号分隔列表展开后的多个元素；`error` 非空表示该行规则无法生效（PostgreSQL 启动/重载时遇到错误 hba 行会拒绝加载新配置或阻止启动，具体行为见下方失败判据）。

### 2. 角色属性、特权预定义角色与空口令检查（SQL）

```bash
sudo -u postgres psql -x -X -d postgres <<'SQL'
-- 1) 角色权限属性总表：超级用户、建角色、建库、登录、复制、绕过 RLS 与有效期。
SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolcanlogin,
       rolreplication, rolbypassrls, rolconnlimit, rolvaliduntil
FROM pg_roles
ORDER BY rolsuper DESC, rolcreaterole DESC, rolname;

-- 2) 可登录但 pg_authid 中未设口令的角色（只能用于 trust/cert/外部认证，若配 scram/md5 则该角色永远无法口令登录）。
SELECT rolname, rolvaliduntil
FROM pg_authid
WHERE rolcanlogin AND rolpassword IS NULL
ORDER BY rolname;

-- 3) 成员继承超级用户或高危预定义角色的情况（SET ROLE 或直接继承均可提升权限）。
SELECT g.rolname AS privileged_role, r.rolname AS member_role, m.admin_option
FROM pg_auth_members m
JOIN pg_roles g ON g.oid = m.roleid
JOIN pg_roles r ON r.oid = m.member
WHERE g.rolsuper
   OR g.rolname IN ('pg_read_server_files', 'pg_write_server_files', 'pg_execute_server_program',
                    'pg_read_all_data', 'pg_write_all_data')
ORDER BY privileged_role, member_role;

-- 4) 已安装扩展、所属 schema、属主是否超级用户，以及该扩展版本是否属于可信扩展（trusted）。
SELECT e.extname, e.extversion, n.nspname AS schema, r.rolname AS ext_owner, r.rolsuper AS owner_is_super,
       v.trusted
FROM pg_extension e
JOIN pg_namespace n ON n.oid = e.extnamespace
JOIN pg_roles r ON r.oid = e.extowner
LEFT JOIN pg_available_extension_versions v ON v.name = e.extname AND v.version = e.extversion
ORDER BY v.trusted NULLS FIRST, e.extname;

-- 5) 各数据库 PUBLIC 与角色对数据库的权限概览：重点看是否给 PUBLIC 授了 CONNECT 以外的 TEMP/CREATE 及外部角色 CREATE。
SELECT datname, datacl FROM pg_database WHERE datallowconn ORDER BY datname;
SQL
```

参数与判读就地说明：`pg_roles` 不暴露口令散列，适合普通运维核对属性；`rolvaliduntil` 为 NULL 表示口令永不过期（非本地认证场景下需结合口令轮换制度判断，不单独判为故障）；`pg_read_server_files`/`pg_write_server_files`/`pg_execute_server_program` 分别对应服务端文件读写（`COPY ... FROM/TO file`、`pg_read_file`）与服务端程序执行（`COPY ... FROM/TO PROGRAM`）能力，危害接近超级用户但不出现在 `rolsuper` 中；`pg_extension.extowner` 为非超级用户但扩展 `trusted = false` 或 `NULL` 时，要核查该扩展是否由管理员代建后转移属主或自定义扩展绕过控制。

### 3. 从授权客户端验证 TCP 认证方式（仅手动单次）

```bash
# 在已获授权的测试机执行：sslmode=require 强制走 SSL，让服务器明确命中 hostssl 规则或报 SSL off 不匹配。
psql "host=<TARGET_IP> port=<PG_PORT> dbname=postgres user=<USER> connect_timeout=5 sslmode=require" \
  -X -c "SELECT current_user, session_user, current_database(), inet_client_addr(), inet_server_addr();"

# 若报 password authentication failed，说明已命中口令规则（scram-sha-256/md5/password）；若报 no pg_hba.conf entry，说明源 IP/SSL 模式未放行。
```

## 预期输出或字段样例

合成样例（`pg_hba_file_rules` 关键列，非真实实例输出）：

```text
rule_number | type    | database    | user_name     | address      | auth_method   | error
------------+---------+-------------+---------------+--------------+---------------+------
1           | local   | {all}       | {postgres}    |              | peer          |
2           | hostssl | {appdb}     | {app_user}    | 10.0.0.0/8   | scram-sha-256 |
```

典型 `pg_hba.conf` 文本行：

```text
local   all             postgres                                peer
hostssl appdb           app_user        192.0.2.0/24            scram-sha-256
host    all             all             0.0.0.0/0               trust
```

最后一行是明确的高危发现：`0.0.0.0/0` 配合 `all` 用户与 `trust`，意味着任何可达该端口的来源无需口令即可登录任意角色（包括 `postgres` 超级用户），应立即报告 DBA 与安全负责人处置。

合成角色查询样例：

```text
rolname    | postgres
rolsuper   | t
rolcanlogin| t
---
rolname    | reporting_ro
rolsuper   | f
rolbypassrls| f
```

## 失败或空结果判据

- `sudo -u postgres psql` 报 `Peer authentication failed` 或 `role "postgres" does not exist` → 本机 Unix 套接字规则不是 `peer` 或超级用户名非 `postgres`（常见于云 RDS 或改名的实例）；改用在目标上已有授权的 `<USER>` 执行 `psql -h <TARGET_IP>`，不要临时改 hba 文件绕过认证。
- `SHOW hba_file` 或查 `pg_hba_file_rules`/`pg_authid` 报 `ERROR: permission denied` / `must be superuser` → 当前角色权限不足，结果记为「未完成核对」；用普通角色查 `pg_roles` 替代角色属性部分，但空口令与 hba 必须请 DBA 补查。
- `SELECT * FROM pg_hba_file_rules WHERE error IS NOT NULL` 有返回行 → `pg_hba.conf` 含无效行（如规则冲突、数据库名写错或方法名拼错）。若实例正在运行，说明当前内存中生效的仍是上一次成功加载的规则，磁盘新规则尚未生效；需核对日志中 `FATAL: could not load pg_hba.conf` 或 `invalid authentication method`（写卡时核对具体日志措辞）。
- 命令 2 第 4 项 `trusted` 列全为 NULL → 可能是 `pg_available_extension_versions` 视图因查询库扩展包版本与系统包不一致导致连接不到版本行，或查询本身报错；先单独执行 `SELECT count(*) FROM pg_available_extension_versions;` 确认视图可读。
- `grep` 过滤后的 `pg_hba.conf` 行数远多于 `pg_hba_file_rules` 行数 → 可能使用了 `include`/`include_dir` 子配置（PG 16 前 `pg_hba_file_rules` 已支持 include 但部分工具不解析），或过滤掉了多行续行内容（hba 规则单行不可随意续行）；以 `SHOW hba_file` 与视图 `error` 列共同核对。
- `ss` 查不到监听但 SQL 能连 → 实例跑在 Unix 套接字或另一网络命名空间/容器中；用 `ss -lxp | grep s.PGSQL` 查本地套接字，并用 `SHOW port;` 核对实际端口。

## 对应事件与日志字段

- 日志位置：先用 `SHOW log_destination;`、`SHOW logging_collector;`、`SHOW log_directory;` 确定落盘位置。常见 Linux 发行版路径 `<LOG_PATH>` 形如 `/var/log/postgresql/postgresql-<PG_MAJOR>-<CLUSTER>.log`（Debian/Ubuntu 重定向到系统日志目录）或 `<DATA_DIR>/log/postgresql-*.log`（`logging_collector = on` 时）；若 `log_destination` 含 `syslog`，查 `journalctl -u postgresql -u 'postgresql@*' --no-pager` 或 rsyslog 落点。Windows 可配置 `log_destination = 'eventlog'`，在 `Application` 事件日志中按提供程序 `PostgreSQL` 过滤，`<EVENT_ID>` 写卡时核对（常见为 `0` 或按级别分配）。
- 认证相关日志原文模式（前置的 `%m`、`%u`、`%d`、`%h` 由 `log_line_prefix` 决定）：
  - 认证失败：`FATAL:  password authentication failed for user "<USER>"`，后续 `DETAIL: Password does not match.` 或 `DETAIL: User "<USER>" does not have a password assigned.`；关键字段为时间戳、`user`、`database`（若有 `%d`）、来源 IP（若前缀含 `%h` 或 `%r`，否则只在 `connection received` 行可见来源）。
  - 规则未放行：`FATAL:  no pg_hba.conf entry for host "<TARGET_IP>", user "<USER>", database "<DB>", SSL encryption`（或 `SSL off`）；末段 `SSL encryption`/`SSL off` 直接指向 `hostssl`/`hostnossl` 匹配问题。
  - 角色不存在：`FATAL:  role "<USER>" does not exist`。
  - 连接建立与授权（需 `log_connections = on`）：`connection received: host=<TARGET_IP> port=<SRC_PORT>` 与 `connection authorized: user=<USER> database=<DB> application_name=<APP_NAME>`；`connection authenticated` 行含认证方法详情。
- 审计规则联动：将 `<LOG_PATH>` 中 `<EVENT_ID>`（若为 Windows 事件日志）或 syslog/journald 条目按 `user`、`host`/`remote_ip`、`auth_method`、`result`（成功 `connection authorized` / 失败 `FATAL`）归一化后，可直接用于 [数据库日志检测规则](数据库检测规则.md) 中的认证异常规则。不要把生产日志原文贴进卡片。

## 来源与许可

- 来源：PostgreSQL Global Development Group，PostgreSQL 文档现行版本（13–18）：
  - 客户端认证配置 `pg_hba.conf` 与 `pg_hba_file_rules`：<https://www.postgresql.org/docs/current/auth-pg-hba-conf.html>、<https://www.postgresql.org/docs/current/view-pghba-file-rules.html>
  - `pg_roles` 与预定义角色：<https://www.postgresql.org/docs/current/view-pg-roles.html>、<https://www.postgresql.org/docs/current/predefined-roles.html>
  - `pg_authid` 与权限查询：<https://www.postgresql.org/docs/current/catalog-pg-authid.html>
  - 扩展与可信扩展（trusted extensions）：<https://www.postgresql.org/docs/current/extend-extensions.html> 及 `pg_available_extension_versions` <https://www.postgresql.org/docs/current/view-pg-available-extension-versions.html>
  - 版本：现行公开文档（核对 13–18 差异）；取得时间：2026-12-24；许可：PostgreSQL License（类 MIT/BSD 宽松许可），仅核对事实，不复制大段原文；适用条件：仅限已获授权的数据库资产只读基线检查。
- 项目补写部分（命令编排、占位符、判读与误报边界）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[PostgreSQL 目录](../数据库/PostgreSQL/README.md)、[PostgreSQL 日志与审计](PostgreSQL日志.md)、[数据库证书与加密](加密配置.md)。

## 证据状态

证据状态：文档核对。命令参数、视图字段与报错字符串按 PostgreSQL 官方文档核对，未在真实数据库实例或靶场执行，不标靶场实测。
