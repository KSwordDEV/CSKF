# PostgreSQL 日志与审计检查

核对 PostgreSQL 连接日志、语句日志、慢语句阈值、`log_line_prefix` 可归属字段、日志轮转与保留策略，以及 `pgaudit` 扩展是否真正加载并配置审计类别。只读查询与读取日志文件，不修改 `postgresql.conf`、不执行 `ALTER SYSTEM` 或 `pg_reload_conf()`。

适用系统与版本：PostgreSQL 13–18（Linux 包安装/源码编译实例；`jsonlog` 自 PostgreSQL 15 起可用，pgaudit 1.x–2.x 对应 PG 13–18） ｜ 权限与前提：读取 `pg_settings` 大部分普通用户可读，但 `log_directory` 绝对路径解析、`SHOW log_*` 部分参数与查看日志文件内容需超级用户、`pg_read_all_settings`/`pg_read_server_files` 或本机 root/`sudo` 读日志目录权限 ｜ 完整命令：`psql` 查 `pg_settings`、`pg_extension` 与 `pg_available_extensions`，`ls`/`find` 统计日志文件时间跨度，`cat` 读取 `/etc/logrotate.d/` 配置，`grep` 抽查 `AUDIT:` 与连接日志行，`journalctl`/`wevtutil` 查系统日志通道 ｜ 预期输出或字段样例：`log_connections=on`、`log_disconnections=on`、`log_line_prefix` 含 `%m %u %d %h`（或 `%p`），`shared_preload_libraries` 含 `pgaudit` 时 `pgaudit.log` 非空 ｜ 失败或空结果判据：`log_statement=none` 且 `log_min_duration_statement=-1` 且未加载 `pgaudit` 表示无语句级审计；`SHOW pgaudit.log` 有值但 `shared_preload_libraries` 不含 `pgaudit` 或扩展未建时不生效 ｜ 对应事件与日志字段：`<LOG_PATH>`（`postgresql-*.log`/`*.csv`/`*.json`）、`journald`（`postgresql@*`）、Windows `Application` 日志来源 `PostgreSQL`（`<EVENT_ID>` 写卡时核对）；字段 `%m %p %u %d %h %r %a`、`duration:`、`statement:`、`execute` 与 `AUDIT: SESSION,...` ｜ 来源与许可：PostgreSQL 官方文档、pgAudit 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- PostgreSQL 13–18；`log_connections`/`log_disconnections`/`log_statement`/`log_min_duration_statement`/`log_rotation_*` 为核心 GUC，无需扩展。
- `csvlog` 需同时启用 `logging_collector = on`；`jsonlog` 自 PostgreSQL 15 起可用（输出为 JSON Lines，每行一条 JSON）。
- pgAudit 各主版本严格绑定 PostgreSQL 大版本（如 pgAudit 1.7 对应 PG 17、pgAudit 2.x/1.6 对应相应历史版本，实际版本对应表以 pgAudit 发布说明为准）；`pgaudit` 必须同时满足加入 `shared_preload_libraries`（重启生效）与数据库内 `CREATE EXTENSION pgaudit`（或依赖项存在）才实际产生审计日志。

## 权限与前提

- 全程只读。`pg_settings` 对公众开放大部分行，但标记 `GUC_SUPERUSER_ONLY` 的参数（如 `log_directory` 以外的文件路径类参数、部分安全参数）在非授权角色下可能隐藏或不可 `SHOW`；`pg_read_all_settings` 可放开查看设置。
- 读取 `<LOG_PATH>` 文件通常需要 root 或 `postgres` 系统组权限（文件权限常为 `0640`/`0600`，目录 `0700`/`0750`）。禁止为了取证临时把日志文件权限改成 `0777` 或全局可读。
- 占位符：`<DATA_DIR>`（`SHOW data_directory` 结果）、`<LOG_DIR>`（实际日志目录，由 `log_directory` 与 `data_directory` 拼出）、`<LOG_PATH>`（单个日志文件路径）、`<PG_MAJOR>`、`<CLUSTER>`、`<USER>`、`<DB>`。
- 日志和审计记录可能包含 SQL 语句字面量、个人数据甚至参数值（开启 `log_parameter_max_length_on_error` 或 `pgaudit.log_parameter` 时）；抽查只看条数与模板，不在检查卡中记录真实敏感值。

## 完整命令

### 1. 核对核心日志参数与 `pending_restart`（SQL）

```bash
sudo -u postgres psql -x -X -d postgres <<'SQL'
-- 1) 日志与审计核心参数：source 显示来自配置文件/ALTER SYSTEM/默认值，pending_restart=t 表示改了但还没重启生效。
SELECT name, setting, unit, source, pending_restart
FROM pg_settings
WHERE name IN ('logging_collector', 'log_destination', 'log_directory', 'log_filename',
               'log_connections', 'log_disconnections', 'log_statement',
               'log_min_duration_statement', 'log_duration', 'log_line_prefix',
               'log_rotation_age', 'log_rotation_size', 'log_truncate_on_rotation',
               'log_hostname', 'log_timezone', 'log_error_verbosity', 'shared_preload_libraries')
ORDER BY name;

-- 2) 查看 ALTER SYSTEM 写入的覆盖项，防止只看 postgresql.conf 文本漏掉自动覆盖值。
SELECT name, setting, sourcefile FROM pg_file_settings
WHERE name LIKE 'log%' OR name = 'shared_preload_libraries' OR name LIKE 'pgaudit.%'
ORDER BY name, seqno;
SQL
```

参数就地说明：`pg_settings.unit` 对时间类参数常返回 `ms`（`log_min_duration_statement`、`log_rotation_age` 显示为毫秒数值，需换算成分钟/天判读，如 `60000` ms = 1 分钟）；`pg_file_settings` 展示磁盘各配置文件解析后的原始项，`sourcefile` 能区分 `postgresql.conf`、`postgresql.auto.conf` 与 `conf.d` 包含文件。

### 2. 日志目录、文件保留跨度、轮转与 logrotate 检查（Linux bash）

```bash
# 1) 解析绝对日志目录：log_directory 若以 / 开头即绝对路径，否则拼在 data_directory 下。
DATA_DIR="$(sudo -u postgres psql -AtX -d postgres -c 'SHOW data_directory')"
LOG_DIR="$(sudo -u postgres psql -AtX -d postgres -c 'SHOW log_directory')"
case "$LOG_DIR" in /*) ABS_LOG_DIR="$LOG_DIR" ;; *) ABS_LOG_DIR="$DATA_DIR/$LOG_DIR" ;; esac
printf 'ABS_LOG_DIR=%s\n' "$ABS_LOG_DIR"

# 2) 列最近 30 个日志文件大小与修改时间，并统计最早与最晚文件时间跨度（判断保留时长是否满足制度）。
sudo ls -lh --time-style=long-iso "$ABS_LOG_DIR" 2>/dev/null | tail -n 30
sudo find "$ABS_LOG_DIR" -maxdepth 2 -type f \( -name '*.log' -o -name '*.csv' -o -name '*.json' \) \
  -printf '%TY-%Tm-%TdT%TH:%TM:%TS %10s %p\n' 2>/dev/null | sort | awk 'NR==1{print "EARLIEST:",$0} {last=$0; n++} END{print "LATEST:",last; print "COUNT:",n}'

# 3) 目录权限：生产日志不应全局可写（0777）或数据库普通用户以外账户任意改写。
sudo stat -c '%a %U:%G %n' "$ABS_LOG_DIR"

# 4) 外部 logrotate 配置：核对 rotate 份数、周期、maxage 与是否 copytruncate。
sudo grep -R -n -E 'postgresql|pg_log|rotate|maxage|daily|weekly|monthly|copytruncate|maxsize' /etc/logrotate.d/ 2>/dev/null

# 5) 若 log_destination 含 syslog 或发行版直接写 journald，查 journald 中该实例单元保留情况（不修改日志）。
journalctl -u postgresql --no-pager -n 50 2>/dev/null || journalctl -u 'postgresql@*' --no-pager -n 50
```

### 3. pgAudit 加载与配置核查（区分「参数有值」与「扩展已生效」）

```bash
sudo -u postgres psql -x -X -d postgres <<'SQL'
-- 1) shared_preload_libraries 必须含 pgaudit，且 pending_restart 为 f 才代表本次启动已加载预加载库。
SELECT name, setting, pending_restart FROM pg_settings WHERE name = 'shared_preload_libraries';

-- 2) 当前数据库内是否执行过 CREATE EXTENSION pgaudit（注意：每个要审计的数据库都要建或查扩展）。
SELECT e.extname, e.extversion, d.datname
FROM pg_extension e CROSS JOIN (SELECT current_database() AS datname) d
WHERE e.extname = 'pgaudit';

-- 3) 扩展是否出现在可用扩展列表中（未安装扩展包时下方 pgaudit.* 参数在重启后会直接报 unrecognized parameter）。
SELECT name, default_version, installed_version FROM pg_available_extensions WHERE name = 'pgaudit';

-- 4) pgaudit.* 运行参数：pg_settings 只有在扩展库已加载（或配置占位符已定义）时才出现 pgaudit.* 条目。
SELECT name, setting, source FROM pg_settings WHERE name LIKE 'pgaudit.%' ORDER BY name;
SQL

# 在现有日志文件中抽样核对是否确实出现 AUDIT 行与 connection 行（只读匹配前 20 条，避免全量扫描大文件拖慢 IO）。
sudo grep -m 20 -E 'AUDIT:|connection (authorized|authenticated)|duration:' "$ABS_LOG_DIR"/*.log 2>/dev/null | cut -c1-240

# 若 log_destination 含 csvlog/jsonlog，抽查首行字段名与一条脱敏结构（只看键名不展开参数值）。
# JSON 格式（PG 15+）单行可用 python3 读取键集合（只读）：
# python3 -c "import json,glob; f=sorted(glob.glob('<LOG_DIR>/*.json')); print(sorted(json.loads(open(f[-1]).readline()).keys()) if f else 'NO_JSON_FILES')"
```

参数与生效判据就地说明：`pgaudit.log` 常见类别有 `none`、`read`（SELECT）、`write`（INSERT/UPDATE/DELETE 等写操作）、`function`、`role`（CREATE/ALTER/DROP ROLE 与 GRANT/REVOKE 等权限变更）、`ddl`（除 ROLE 外的 DDL）、`misc`、`misc_set`、`all`；`pgaudit.log` 设为 `none` 或仅含 `read` 时不会记录权限变更 `role` 类事件，必须含 `role` 或 `all` 才覆盖授权审计。`pgaudit.log_parameter = on` 会记录语句参数，能提升溯源价值但会显著放大日志体积并记录敏感输入，需要同步核对访问控制与保留期。

### 4. Windows 事件日志通道（仅当 `log_destination` 含 `eventlog`）

```powershell
# 只读查询 Application 日志中来源为 PostgreSQL 的最近 30 条事件（Event ID 在目标系统核对，不预设固定编号）。
Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'PostgreSQL' } -MaxEvents 30 -ErrorAction Stop |
    Select-Object TimeCreated, Id, LevelDisplayName, @{n='Msg';e={ $_.Message.Substring(0, [Math]::Min(160, $_.Message.Length)) }} |
    Format-List
```

## 预期输出或字段样例

核心 `pg_settings` 合成样例：

```text
name        setting                      source             pending_restart
logging_collector   on                     configuration file f
log_connections     on                     configuration file f
log_disconnections  on                     configuration file f
log_statement       ddl                    configuration file f
log_line_prefix     %m [%p] %q%u@%d %h %a   configuration file f
```

`log_line_prefix` 字段符号核对表：

| 符号 | 含义 | 缺失时的影响 |
| --- | --- | --- |
| `%m`（或 `%t`） | 带毫秒的时间戳（或秒级时间戳） | 无法做精确时间线与慢语句耗时对齐；建议 `%m` |
| `%p` | 后端进程 PID | 多连接并发时难以把同一连接的上下文行串起来 |
| `%q` | 遇到非会话子进程日志时停止展开后续前缀 | 放在用户/库字段前可避免后台进程输出空 `@` 字段 |
| `%u` / `%d` | 数据库角色（用户）名 / 数据库名 | 无法知道是谁在哪个库执行了该语句 |
| `%h` 或 `%r` | 客户端主机 IP（或 IP:端口，主机名解析另受 `log_hostname` 影响） | 无法关联来源 IP，定位不了攻击源或异常应用节点 |
| `%a` | `application_name`（连接池/应用名） | 难以区分业务服务与人工管理工具连接 |

`pgaudit` 审计行合成样例（单行 CSV 风格文本，位于 `log_line_prefix` 之后）：

```text
<ISO_TIME> [<PID>] user=<USER> db=<DB> AUDIT: SESSION,1,1,DDL,ALTER ROLE,,,ALTER ROLE <USER> WITH PASSWORD <REDACTED>,<none>
```

字段顺序（pgAudit 官方说明）：`audit_type`（`SESSION` 或 `OBJECT`）、`statement_id`（主语句编号）、`substatement_id`（存储过程/规则内部子语句编号）、`class`（如 `DDL`、`DML`、`ROLE`）、`command`（如 `ALTER ROLE`、`CREATE TABLE`）、`object_type`（无对象级对象时为空）、`object_name`（无对象名时为空）、`statement`（SQL 文本，含逗号时用双引号包围并转义内部双引号）、`parameter`（参数列表或 `<none>`）。注意上面样例中的 `WITH PASSWORD` 字面量若生产环境未脱敏，任何能读日志的人都可能拿到口令哈希/明文，必须限制日志权限。

## 失败或空结果判据

- `log_statement = 'none'`、`log_min_duration_statement = -1`、`log_duration = off` 且未加载 `pgaudit` → 实例不记录任何语句内容，只能看到连接或错误日志；属于「语句审计缺口」，不能判定为「无异常 SQL 发生」。
- `log_connections` 或 `log_disconnections` 为 `off` → 无登录成功/断开审计源，认证爆破和短连接行为只能靠 `pgaudit` 或网络侧补充；若 `log_connections` 为 `off` 是人为临时修改且 `pending_restart` 状态异常，需核查最近配置变更记录。
- `shared_preload_libraries` 含 `pgaudit` 但某库 `pg_extension` 查不到 `pgaudit` → 该数据库未启用审计扩展对象，库内语句可能不产生 `AUDIT:` 输出（pgAudit 在非超级用户库级对象存在要求以官方文档为准，写报告时按各库实测/查询结果分别记录）；反之扩展已建但 `shared_preload_libraries` 不含 `pgaudit` → 扩展钩子未挂载，审计不生效。
- `pg_settings` 中出现 `pgaudit.*` 但 `source = 'default'` 或值为 `none` → 扩展库已加载但审计类别被关掉，不等于「已开启审计」。
- 日志目录文件最早时间与最晚时间跨度只有几小时/1 天，且 `log_filename` 不含日期占位或 `log_truncate_on_rotation = on` → 存在日志被同名覆盖或磁盘满触发清理的高风险；尤其检查 `log_filename = 'postgresql.log'` 固定名配合 `log_truncate_on_rotation = on` 会反复覆盖同一文件，导致只剩当前周期内容。
- `logging_collector` 为 `off` 且 `log_destination` 仅为 `stderr` → PostgreSQL 不会自行管理磁盘文件，stderr 由服务管理器决定去向；Systemd 下查 `journalctl` 的保留周期（`/etc/systemd/journald.conf` 的 `MaxRetentionSec`/`MaxUse`），不可直接判为「日志已落盘到 `<LOG_PATH>`」。
- `grep AUDIT` 无输出 → 先核对时间范围与文件路径（`csvlog`/`jsonlog` 后缀不同、日志按小时切分、写入被缓冲），再在授权隔离环境做一次无害 DDL（如 `SELECT` 对照 `ddl` 类别）验证；静态检查阶段只记「现有日志未检索到 AUDIT 记录」。

## 对应事件与日志字段

- 主日志文件 `<LOG_PATH>`：由 `log_line_prefix` 展开的文本字段 + 消息正文；常见消息模式：
  - 连接审计：`connection received: host=<TARGET_IP> port=<SRC_PORT>`、`connection authorized: user=<USER> database=<DB> ...`、`disconnection: session time: 0:01:23.456 user=<USER> database=<DB> host=<TARGET_IP> port=<SRC_PORT>`（需 `log_disconnections=on`）。
  - 语句审计：`statement: <SQL_TEXT>`（`log_statement` 触发）、`duration: 1234.567 ms  plan:` 与 `duration: 1234.567 ms execute <STMT_NAME>: <SQL_TEXT>`（`log_min_duration_statement` 或 `log_duration` 触发；`log_statement=all` 与 `log_duration` 同开时可能产生重复语句记录）。
  - pgAudit：消息正文以 `AUDIT:` 起始，字段解析规则见上文；可用 `split` 或 SIEM 正则按固定 9 段抽取（SQL 文本本身可能含逗号与引号，必须用支持双引号转义的 CSV 解析器解析最后几段，不可简单按第一个逗号切 9 刀）。
- 结构化日志（`csvlog` / `jsonlog`）：`csvlog` 列依次为 `log_time, user_name, database_name, process_id, connection_from, session_id, session_line_num, command_tag, session_start_time, virtual_transaction_id, transaction_id, error_severity, sql_state_code, message, detail, hint, internal_query, internal_query_pos, context, query, query_pos, location, application_name, backend_type, leader_pid, query_id`（后几列随大版本扩展，核对时用 `head -n 1` 看表头行）；`jsonlog`（PG 15+）与 `csvlog` 字段名并不完全相同：`jsonlog` 常用键名为 `timestamp`、`user`、`dbname`、`pid`、`remote_host`、`remote_port`、`session_id`、`line_num`、`ps`、`session_start`、`vxid`、`txid`、`error_severity`、`sql_code`、`message`、`detail`、`hint`、`context`、`query`、`application_name`、`backend_type` 等（例如 `csvlog` 的 `log_time`/`user_name`/`database_name` 在 `jsonlog` 中对应 `timestamp`/`user`/`dbname`）。写解析规则前务必先用首行 JSON 打印 `keys()` 核对目标版本键名。
- Windows 事件日志：`Application` 通道、`ProviderName = 'PostgreSQL'`，`<EVENT_ID>` 与消息文本按目标版本核对（Windows 事件字段集中在 `Message` 与 `Properties`）。Linux journald 字段：`MESSAGE`、`_PID`、`_COMM`/`_SYSTEMD_UNIT`、`SYSLOG_IDENTIFIER`（常为 `postgres`）。
- 供 [数据库日志检测规则](数据库检测规则.md) 使用的统一字段建议：`ts`（对应 `%m`/`log_time`）、`user`（`%u`/`user_name`）、`db`（`%d`/`database_name`）、`src_ip`（`%h`/`connection_from` 拆分端口）、`pid`（`%p`/`process_id`）、`msg`（消息正文/audit statement）。

## 来源与许可

- 来源：
  - PostgreSQL Global Development Group，PostgreSQL 文档「Error Reporting and Logging」（13–18）：<https://www.postgresql.org/docs/current/runtime-config-logging.html>；`jsonlog` 与 `csvlog` 字段说明见同页 Logging Destination / File Locations 与 `pg_log` 结构表；`pg_file_settings` <https://www.postgresql.org/docs/current/view-pg-file-settings.html>。版本：现行公开文档；取得时间：2026-12-24；许可：PostgreSQL License；适用条件：授权数据库实例只读审计核查。
  - pgAudit（PostgreSQL 审计扩展官方仓库）：<https://github.com/pgaudit/pgaudit>（README 中 Configuration 与 Audit Log 输出格式章节）。版本：pgaudit 1.x–2.x（对应 PG 13–18）；取得时间：2026-12-24；许可：PostgreSQL License；适用条件：仅核对配置与字段格式，未在本机安装扩展实测。
- 项目补写部分（命令编排、字段归属建议与失败判据）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[PostgreSQL 目录](../数据库/PostgreSQL/README.md)、[PostgreSQL 角色与认证检查](PostgreSQL认证.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。参数名、视图与日志字段按官方文档核对，未在靶场实例开启 `pgaudit` 或采集真实日志；`jsonlog` 具体键名与 Windows 事件 `<EVENT_ID>` 已明确要求使用前先按实例实际输出核对。
