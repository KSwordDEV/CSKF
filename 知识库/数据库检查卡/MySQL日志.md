# MySQL 日志与审计检查（B-DB-02）

适用系统与版本：MySQL 8.0.x / 8.4.x（Oracle 社区版/企业版；MariaDB 10.x 字段与插件不同，按版本核对）｜ 权限与前提：读取 `performance_schema`/`information_schema` 与 `SHOW VARIABLES`/`SHOW STATUS` 的只读账户或 DBA；读取错误日志文件需主机文件只读权限；启用/调整日志属于配置变更，本卡仅核对不修改 ｜ 完整命令：`SHOW VARIABLES`/`SHOW STATUS`、`SELECT` 查询 `mysql.general_log`/`mysql.slow_log`（`log_output` 为 `TABLE` 时）、`INFORMATION_SCHEMA.PLUGINS` 核对审计插件、主机侧 `ls`/`tail` 核对错误日志 ｜ 预期输出或字段样例：`log_error` 路径、`general_log` 开关、`slow_query_log` 与 `long_query_time`、`log_output`（`FILE`/`TABLE`/`NONE`）、`audit_log` 插件状态 ｜ 失败或空结果判据：`general_log=OFF` 或 `log_output=NONE` 时表为空；`mysql.general_log` 需 `SELECT` 权限且 `TABLE` 输出；企业版审计插件未安装时 `INFORMATION_SCHEMA.PLUGINS` 查无记录；`FLUSH` 属变更不可擅用 ｜ 对应事件与日志字段：错误日志 `<LOG_PATH>`、通用日志（`event_time`、`user_host`、`command_type`、`argument`）、慢日志（`query_time`、`sql_text`）、审计插件日志（`audit_log_file`，MySQL Enterprise Audit）；`performance_schema` 事件统计 ｜ 来源与许可：MySQL 8.0/8.4 官方文档（Error Log、General Query Log、Slow Query Log、Audit Log Plugin）、MySQL 8.0 安全指南；文档核对 ｜ 证据状态：文档核对

## 适用系统与版本

- MySQL 8.0/8.4 的日志类型：错误日志（默认始终开启，`log_error` 指定路径）；通用查询日志（`general_log`，默认 OFF，开销大）；慢查询日志（`slow_query_log`，默认 ON，`long_query_time` 默认 10 秒）；二进制日志（`log_bin`，8.0 默认 ON，用于时间点恢复而非审计）。
- 输出目标由 `log_output` 控制：`FILE`、`TABLE`、`NONE` 及组合（如 `FILE,TABLE`）；`TABLE` 写到 `mysql.general_log`/`mysql.slow_log`（引擎 CSV/BLACKHOLE 行为随版本，以 8.0 默认 `mysql` 库表为准）。
- 审计：社区版无内置企业审计插件；MySQL Enterprise Audit 提供 `audit_log` 插件（`plugin_audit` 类型）与 `audit_log_*` 变量（`audit_log_file`、`audit_log_policy`、`audit_log_format` 等）；8.0 起也提供审计日志过滤组件能力（`audit_log_filter`）。安装与启用属变更。
- 第三方审计：`MariaDB Audit Plugin`、代理层（如 ProxySQL 审计）或数据库防火墙，字段/开关不同，按产品文档核对。

## 权限与前提

- 只读检查：`SHOW VARIABLES`/`SHOW STATUS` 一般账户可读部分变量，敏感/全局变量可能需要 `SELECT` on `performance_schema` 或 DBA 权限；查询 `mysql.general_log`/`mysql.slow_log` 需相应 `SELECT` 权限（默认仅 DBA）。
- 不执行写日志配置、不 `SET GLOBAL`、不 `FLUSH LOGS`（会轮转日志并影响文件），如需启用审计/通用日志必须走变更审批并评估性能与隐私。
- 通用日志与审计日志可能包含明文 SQL、凭据/参数值，导出前脱敏且不把原始内容写入正式卡。
- 错误日志文件读取在主机侧用只读账号，避免修改属主或权限。

## 完整命令

### 1. 日志开关与路径只读核对

```sql
-- 错误日志与日志输出目标
SHOW VARIABLES WHERE Variable_name IN
 ('log_error','log_error_verbosity','log_output','log_timestamps','log_bin','log_bin_basename');

-- 通用查询日志
SHOW VARIABLES WHERE Variable_name IN
 ('general_log','general_log_file');

-- 慢查询日志与阈值
SHOW VARIABLES WHERE Variable_name IN
 ('slow_query_log','slow_query_log_file','long_query_time',
  'log_slow_admin_statements','log_queries_not_using_indexes','min_examined_row_limit','log_slow_extra');

-- 慢查询与连接状态（只读统计）
SHOW GLOBAL STATUS LIKE 'Slow_queries';
SHOW GLOBAL STATUS LIKE 'Questions';
SHOW GLOBAL STATUS LIKE 'Threads_connected';
SHOW GLOBAL STATUS LIKE 'Aborted_connects';

-- 审计相关变量（企业审计插件/过滤组件安装后才存在；无结果属预期）
SHOW VARIABLES LIKE 'audit_log%';
```

参数说明：`log_error` 为错误日志路径（可为相对数据目录路径）；`log_output` 决定慢/通用日志写入文件还是表；`long_query_time` 单位为秒，可按业务设为低于默认 10 秒；`log_bin` 是二进制日志（可用于变更追踪但不能替代审计）。`SHOW GLOBAL STATUS` 只读，计数器自实例启动累计。

### 2. 审计插件/组件启用状态核对

```sql
-- 已加载插件与审计插件状态（只读）
SELECT PLUGIN_NAME, PLUGIN_STATUS, PLUGIN_TYPE, PLUGIN_LIBRARY
FROM INFORMATION_SCHEMA.PLUGINS
WHERE PLUGIN_TYPE = 'AUDIT' OR PLUGIN_NAME LIKE '%audit%';

-- 审计过滤组件（MySQL 8.0 企业版能力；组件表在 mysql.component 中）
SELECT component_urn FROM mysql.component;

-- 是否安装了审计过滤表/函数（仅查看是否存在，按版本核对）
SELECT COUNT(*) AS audit_filter_tables
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'mysql' AND TABLE_NAME LIKE 'audit_log_filter%';
```

判读：`INFORMATION_SCHEMA.PLUGINS` 无 `AUDIT` 行且 `mysql.component` 无审计组件记录，说明未启用数据库层审计（属于缺口，不代表无其他日志）。启用审计涉及安装插件/组件与加载配置文件，需单独变更。

### 3. 通用/慢查询日志表内容核对（仅 `log_output` 含 `TABLE` 时）

```sql
-- 确认表是否存在可读（无权限会报 1142）
SELECT COUNT(*) AS general_rows FROM mysql.general_log;
SELECT COUNT(*) AS slow_rows FROM mysql.slow_log;

-- 通用日志最近事件（只看元数据列，避免输出完整 SQL 中的敏感参数）
SELECT event_time, user_host, thread_id, server_id, command_type, LEFT(argument, 120) AS arg_preview
FROM mysql.general_log
ORDER BY event_time DESC
LIMIT 20;

-- 慢日志最近条目
SELECT start_time, user_host, query_time, rows_examined, rows_sent, LEFT(sql_text, 120) AS sql_preview
FROM mysql.slow_log
ORDER BY start_time DESC
LIMIT 20;
```

说明：`LEFT(...,120)` 只截取预览避免在终端暴露完整语句；如 `log_output` 仅 `FILE`，这两张表可能不存在或为空——不是“无日志”，需去读文件（路径由 `general_log_file`/`slow_query_log_file` 给出）。

### 4. 主机侧错误日志与文件日志只读核对

```bash
# 从 MySQL 变量取得路径后可只读查看（默认常见路径 /var/log/mysql/error.log，按实际替换）
ls -l <LOG_PATH> 2>/dev/null
tail -n 50 <LOG_PATH> 2>/dev/null

# 关注近期错误日志中的认证失败、连接拒绝、表损坏、崩溃与重启记录（只读检索）
grep -E 'Access denied|Aborted connection|Got error|InnoDB: ERROR|ready for connections|starting as process' <LOG_PATH> 2>/dev/null | tail -40

# 日志文件权限与属主（日志含敏感信息，应仅 mysql 与受限组可读）
stat -c '%U %G %a %n' <LOG_PATH> 2>/dev/null

# 数据目录下日志文件（如 general/slow 写入文件时）；只读列表
ls -lh /var/lib/mysql/*.log 2>/dev/null | head -20
```

日志保留与轮转核对（只读查看配置，不触发轮转）：

```bash
# 常见 logrotate 配置与 cron（路径按发行版）
grep -RniE 'mysql|mysqld' /etc/logrotate.d/ /etc/logrotate.conf 2>/dev/null | head -20
ls -l /etc/cron.daily/logrotate 2>/dev/null
```

## 预期输出或字段样例

变量输出（合成）：

```text
Variable_name        Value
log_error            /var/log/mysql/error.log
log_output           FILE
general_log          OFF
general_log_file     /var/lib/mysql/general.log
slow_query_log       ON
slow_query_log_file  /var/lib/mysql/slow.log
long_query_time      2.000000
```

插件状态样例（未启用审计时为空集；启用时合成）：

```text
PLUGIN_NAME   PLUGIN_STATUS  PLUGIN_TYPE  PLUGIN_LIBRARY
audit_log     ACTIVE         AUDIT        audit_log.so
```

错误日志片段（合成）：

```text
2026-12-24T09:10:02.123456Z 8 [Note] [MY-010914] [Server] Aborted connection 8 to db: 'app' user: 'app_ro' host: '192.0.2.15' (Got timeout reading communication packets).
```

## 失败或空结果判据

- `general_log=OFF` 或 `log_output=NONE`：通用日志未启用或未落盘，`mysql.general_log` 查询无数据属预期；不能得出“无异常操作”，需核对审计插件/代理日志或按变更流程启用。
- `ERROR 1142 (42000): SELECT command denied to user ... for table 'general_log'`：当前账户无系统表读取权限；换 DBA 只读查询或请 DBA 导出，不要提权。
- `Table 'mysql.general_log' doesn't exist`：`log_output` 为 `FILE` 且未创建表，或版本/发行版差异；按 `general_log_file` 找到文件再只读查看。
- `INFORMATION_SCHEMA.PLUGINS` 无审计插件：社区版无内置企业审计或未安装；登记为缺口，评估启用审计插件/过滤组件或使用代理审计。
- `<LOG_PATH>` 不存在/权限不足：变量值可能是相对路径（相对 datadir）或符号链接；用 `SHOW VARIABLES LIKE 'datadir'` 拼出绝对路径，再以只读权限查看。
- 错误日志内容被清空或轮转过快：核对 logrotate 与 `log_error_verbosity`，历史事件可能已丢失；缺失不等于未发生。
- 插件的 `PLUGIN_STATUS` 为 `INACTIVE`/`DISABLED`：已安装未生效，应记录状态并按变更流程决定是否启用。

## 对应事件与日志字段

- 错误日志（`<LOG_PATH>`，`log_error`）：时间戳、线程 ID、错误码（如 `MY-010914`）、消息（认证失败、连接中止、崩溃/启动）；字段随 MySQL 8.0 版本格式略有差异（`log_timestamps` 可为 `UTC`/`SYSTEM`）。
- 通用查询日志：`event_time`、`user_host`、`thread_id`、`server_id`、`command_type`、`argument`；文件版为 `Time Id Command Argument` 文本行。
- 慢查询日志：`start_time`、`user_host`、`query_time`、`lock_time`、`rows_sent`、`rows_examined`、`sql_text`；文件版以 `# Time:`、`# User@Host:`、`# Query_time:` 注释行开头。
- 审计日志（启用时）：MySQL Enterprise Audit 写入 `audit_log_file`（默认 JSON 格式，`audit_log_format` 可设 XML），包含事件类别（`connection`、`query`、`table_access` 等），具体字段按 8.0/8.4 审计插件文档核对；`audit_log_policy` 控制 `ALL`/`LOGINS`/`QUERIES`/`NONE`。
- 主机与网络关联：MySQL 日志需与 `sshd`/跳板机日志、防火墙/安全组、[MySQL权限](MySQL权限.md) 的账户清单联合分析；网络侧连接访问见 [横向流量特征](../网络检查卡/横向流量特征.md)。
- 数据库资料入口见 [数据库总览](../数据库/README.md)。

## 来源与许可

- MySQL 8.0 Reference Manual：Error Log（`log_error`、`log_error_verbosity`）、General Query Log（`general_log`、`general_log_file`、`log_output`）、Slow Query Log（`slow_query_log`、`long_query_time`、`log_slow_extra`）、Audit Log Plugin（MySQL Enterprise Audit，`audit_log` 插件与 `audit_log_*` 变量），https://dev.mysql.com/doc/refman/8.0/en/server-logs.html 等章节；版本：8.0 文档，取得时间 2026-12-24；许可：Creative Commons Attribution 4.0（Oracle 文档，按页面声明）；适用条件：MySQL 8.0/8.4 社区与企业版差异（企业审计插件需单独授权/安装）。
- MySQL 8.4 Reference Manual（日志与审计相关章节），https://dev.mysql.com/doc/refman/8.4/en/ ；取得时间 2026-12-24；许可：同上；适用条件：8.4 变量默认值与审计组件行为。
- MySQL 8.0 `performance_schema` 状态变量文档，https://dev.mysql.com/doc/refman/8.0/en/server-status-variables.html ；取得时间 2026-12-24；许可：同上；适用条件：`Slow_queries`、`Questions`、`Aborted_connects` 等计数器。
- 本卡 SQL/命令为项目整理（MIT），示例输出为合成，未连接真实数据库或读取真实日志执行；所有命令仅只读或仅查看开关。
