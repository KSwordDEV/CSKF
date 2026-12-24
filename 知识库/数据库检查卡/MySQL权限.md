# MySQL 账户与权限基线检查（B-DB-01）

适用系统与版本：MySQL 8.0.x / 8.4.x（Oracle 官方社区版与企业版；MariaDB 10.x 大部分查询兼容但字段名有差异）｜ 权限与前提：需要只读账户具备 `SELECT` on `mysql.*` 或 `SELECT` on `information_schema`、`SHOW DATABASES`（最小复核用 `SELECT` 系统库权限）；无权限时需要 DBA 导出或使用本地高权限账户只读执行；本卡不修改授权 ｜ 完整命令：`mysql` 客户端执行只读 SQL（`SELECT`/`SHOW`）与 `SHOW VARIABLES`，配合 `ss`/`sshd` 配置或文件系统只读查看 ｜ 预期输出或字段样例：`mysql.user` 账户清单、空用户名匿名账户、`Super_priv/File_priv` 为 `Y` 的账户、`secure_file_priv` 路径、`bind_address` 值、`ssl_type` 与 `account_locked` ｜ 失败或空结果判据：`ERROR 1045` 认证失败、`ERROR 1142` 命令拒权、`mysql.user` 不可见需换 `performance_schema`/DBA 导出、无 `secure_file_priv` 行说明版本/配置差异 ｜ 对应事件与日志字段：MySQL 错误日志 `<LOG_PATH>`（认证失败 `Access denied for user`）、通用/审计插件日志（如启用）、`performance_schema` 账户与连接统计、主机 `sshd`/防火墙日志；无原生登录审计时需启用审计插件或代理侧日志 ｜ 来源与许可：MySQL 8.0/8.4 官方文档（Privileges、Security、Server System Variables）、CIS MySQL Benchmark 思路；文档核对 ｜ 证据状态：文档核对

## 适用系统与版本

- MySQL 8.0/8.4：账户存放在 `mysql.user`，认证插件字段 `plugin`（如 `caching_sha2_password`、`auth_socket`、`mysql_native_password`）；`SHOW VARIABLES`、`INFORMATION_SCHEMA.PLUGINS`、`performance_schema` 可用。
- 8.0 起默认 `caching_sha2_password`；`mysql_native_password` 在 8.4 默认禁用/移除（按实际版本核对），弱认证插件应登记。
- `secure_file_priv` 在 8.0/8.4 为只读系统变量，值可为目录路径、`NULL`（禁用导入导出）或空字符串（不限制，危险）；`bind_address` 默认 `*`（全部地址）在部分发行版配置中被覆盖，以实际为准。
- MariaDB 10.x：账户视图列不同（如 `mysql.user` 部分字段为 `Password` 或 `authentication_string`），`SHOW GRANTS` 语法接近，使用前按版本核对。

## 权限与前提

- 只读：本卡所有 SQL 只做 `SELECT`/`SHOW`，不执行 `GRANT`/`REVOKE`/`CREATE USER`/`ALTER USER`/`FLUSH`；需修改时另走变更流程。
- 认证：命令中的 `<DB_USER>`、`<DB_PASS>` 为占位符；在实际执行时通过交互式 `-p` 或受保护的环境变量输入，避免在命令行历史中留存明文密码；不把真实账号密码写入本卡或日志。
- 远程访问核对：从管理网/跳板机以授权只读账户尝试连接 `<TARGET_IP>:3306`，仅用于核对网络暴露面，需目标授权；无授权时只查本机配置与监听。
- 建议把输出重定向到临时文件后脱敏（隐藏主机名、真实用户），原始输出保留在实验记录。

## 完整命令

### 1. 账户清单、匿名账户与锁定状态

```sql
-- 只读：列出所有账户及认证插件、锁定/过期状态（8.0/8.4）
SELECT user, host, plugin, account_locked, password_expired, password_last_changed
FROM mysql.user
ORDER BY user, host;

-- 匿名账户（user 为空字符串）应不存在；出现即为高风险
SELECT user, host, plugin, account_locked
FROM mysql.user
WHERE user = '';

-- 使用过时或弱认证插件的账户（mysql_native_password / sha256_password 等按基线与版本判断）
SELECT user, host, plugin
FROM mysql.user
WHERE plugin IN ('mysql_native_password','sha256_password','auth_socket');

-- 无密码或空认证字符串账户（仅当认证字符串为空且非 socket 插件时需关注）
SELECT user, host, plugin
FROM mysql.user
WHERE authentication_string = '' AND plugin NOT IN ('auth_socket');
```

参数说明：`mysql.user` 为系统授权表，MySQL 8.0 通过 `authentication_string` 保存凭据哈希（不显示明文）；`plugin` 指定认证方式；`account_locked` 为 `Y` 表示锁定。

### 2. 权限与授权范围核对

```sql
-- 高权限账户清单：Super/File/Grant/Process/Create_user/Shutdown/Replication 等特权
SELECT user, host,
       Select_priv, Insert_priv, Update_priv, Delete_priv, Create_priv,
       Drop_priv, Reload_priv, Shutdown_priv, Process_priv, File_priv,
       Grant_priv, Super_priv, Create_user_priv, Repl_slave_priv, Repl_client_priv
FROM mysql.user
WHERE user <> '' AND (
  Super_priv='Y' OR File_priv='Y' OR Grant_priv='Y' OR Create_user_priv='Y'
  OR Shutdown_priv='Y' OR Repl_slave_priv='Y' OR Process_priv='Y')
ORDER BY Super_priv DESC, user;

-- 查看某个账户的完整授权（把 <DB_USER> 与 <DB_HOST_PATTERN> 换成实际账户与来源主机）
SHOW GRANTS FOR '<DB_USER>'@'<DB_HOST_PATTERN>';

-- ALL PRIVILEGES 是否被授予到非预期库/表（USER_PRIVILEGES 为全局，SCHEMA_PRIVILEGES 为库级）
SELECT GRANTEE, PRIVILEGE_TYPE
FROM information_schema.SCHEMA_PRIVILEGES
ORDER BY GRANTEE, TABLE_SCHEMA, PRIVILEGE_TYPE;

-- 哪些账户可从此类来源访问（host 字段为通配 % 或宽网段需重点核对）
SELECT user, host FROM mysql.user
WHERE host IN ('%','0.0.0.0/0') OR host LIKE '%/%' ORDER BY host, user;
```

说明：`SHOW GRANTS` 需有对应账户权限或全局权限；`SCHEMA_PRIVILEGES` 表显示库级授权，`USER_PRIVILEGES` 显示全局授权（在 MySQL 8.0 中授权表视图可用）。发现 `GRANT ALL ON *.*` 给普通应用账户、或 `File_priv='Y'` 给非 DBA 账户应登记为基线风险。

### 3. 文件导入导出与远程访问配置

```sql
-- secure_file_priv：NULL 禁用文件导入导出；路径限定目录；空串不限制（高危）
SHOW VARIABLES LIKE 'secure_file_priv';

-- 网络绑定、端口、名称解析、TLS 强制
SHOW VARIABLES WHERE Variable_name IN
 ('bind_address','port','skip_name_resolve','require_secure_transport','have_ssl','tls_version','local_infile');

-- 需要 TLS 的账户与实际 TLS 连接统计
SELECT user, host, ssl_type FROM mysql.user WHERE ssl_type = '';
SHOW STATUS LIKE 'Ssl_%';

-- 连接来源统计（performance_schema 可用时；历史连接需依赖日志/审计）
SELECT USER, HOST, CURRENT_CONNECTIONS, TOTAL_CONNECTIONS
FROM performance_schema.accounts
ORDER BY TOTAL_CONNECTIONS DESC LIMIT 20;
```

参数说明：
- `secure_file_priv` 为目录时，`LOAD DATA`/`SELECT ... INTO OUTFILE`/`LOAD_FILE()` 仅能访问该目录（受限也需核对目录权限）；为 `NULL` 完全禁用以外的非授文件操作；为空串表示不限制，应视为高风险配置。
- `bind_address` 为 `*` 或 `0.0.0.0`、`::` 表示监听所有接口；应结合主机防火墙与业务需求判断是否需要公网监听。
- `skip_name_resolve` 为 `ON` 时账户基于 IP 匹配，可避免 DNS 欺骗影响授权；`require_secure_transport=ON` 强制 TLS。
- `local_infile=ON` 允许客户端本地文件导入，生产环境通常建议 `OFF`。

### 4. 主机侧监听与配置只读核对

```bash
# 监听端口与绑定地址（只读）
ss -lntp | grep -E ':(3306|33060)\b' || true

# 配置文件中 bind-address、skip-networking、local-infile、secure_file_priv（用 grep 只读查找）
grep -RniE '^\s*(bind[-_]address|skip[-_]networking|local[-_]infile|secure[-_]file[-_]priv|require[-_]secure[-_]transport)' \
  /etc/mysql/ /etc/my.cnf 2>/dev/null | head -30

# 数据目录授权表文件权限（只读；确保 mysql 系统表不可被其他用户读写）
ls -ld /var/lib/mysql 2>/dev/null
```

远程暴露面核对（仅在已授权且从管理网发起时执行，使用只读测试账户）：

```bash
# 测试从管理机连接目标端口（成功仅表示网络可达/认证成功，不修改任何数据）
mysql --protocol=TCP -h <TARGET_IP> -P 3306 -u <DB_USER> -p \
  --connect-timeout=5 -e "SELECT CURRENT_USER(), @@hostname, @@version;"
echo "rc=$?"
```

## 预期输出或字段样例

`mysql.user` 查询（合成）：

```text
user        host        plugin                 account_locked  password_expired
----------  ----------  ---------------------  --------------  ----------------
app_ro      10.0.%      caching_sha2_password  N               N
backup      localhost   caching_sha2_password  N               N
''          %           mysql_native_password  N               Y
dba         localhost   auth_socket            N               N
```

匿名账户筛选应返回空集；`secure_file_priv` 样例：

```text
Variable_name      Value
secure_file_priv   /var/lib/mysql-files/
```

`bind_address`：

```text
Variable_name  Value
bind_address   127.0.0.1
```

## 失败或空结果判据

- `ERROR 1045 (28000): Access denied for user ...`：凭据或来源主机不匹配；核对账户 `host` 模式与当前来源 IP，不要反复尝试触发锁定或告警。
- `ERROR 1142 (42000): SELECT command denied ...`：当前账户无读取 `mysql.user` 权限；改用 DBA 导出或仅用有权限的 `information_schema`/`performance_schema`，不能将“查询被拒”当作“无风险”。
- `mysql.user` 某些列不存在（MariaDB/旧版本）：按 `SELECT * FROM mysql.user LIMIT 0` 或 `DESCRIBE mysql.user` 核对列名，改用对应字段。
- `secure_file_priv` 查询为空：可能当前版本/发行版变量名不同或查询错误（`SHOW VARIABLES LIKE` 区分大小写不影响值），用 `SHOW VARIABLES LIKE '%secure%'` 核对。
- 匿名账户或弱插件为空集时仅表示该维度未命中，不代表账户权限基线合格；需结合 `SHOW GRANTS` 与主机层访问控制。
- 无 `performance_schema.accounts` 数据：`performance_schema` 未启用或为 0（`SHOW VARIABLES LIKE 'performance_schema'`），不能据此断言无异常连接。

## 对应事件与日志字段

- MySQL 错误日志 `<LOG_PATH>`（路径由 `SHOW VARIABLES LIKE 'log_error'` 获取，常见 `/var/log/mysql/error.log`）：认证失败包含 `Access denied for user '<USER>'@'<HOST>'`、`Got error` 等，可用于与账户清单一同核对爆破/未授权来源。
- MySQL 通用日志/慢日志/审计插件日志（如已启用）：字段随 `log_output` 与插件不同；MySQL Enterprise Audit 产出 JSON/XML 审计事件，需单独核对启用状态（见 [MySQL日志](MySQL日志.md)）。
- MySQL 8.0 `performance_schema`：`accounts`、`users`、`host_cache`（若启用）、`socket_instances`；`SHOW STATUS LIKE 'Ssl_%'`、`Connections`、`Aborted_connects`、`Connection_errors_%`。
- 主机与网络：`/var/log/auth.log`（sshd 登录到数据库跳板机）、防火墙/安全组拒绝日志、`ss -lntp` 监听结果；网络侧可用 [横向流量特征](../网络检查卡/横向流量特征.md) 检查 3306 端口访问模式。
- 数据库文档入口见 [数据库总览](../数据库/README.md)。

## 来源与许可

- MySQL 8.0 Reference Manual：Privileges、Security Guidelines、Server System Variables（`secure_file_priv`、`bind_address`、`local_infile`、`require_secure_transport`、`skip_name_resolve`）、`mysql.user` 表结构，https://dev.mysql.com/doc/refman/8.0/en/ ；版本：8.0 文档（8.4 手册同类条目），取得时间 2026-12-24；许可：Creative Commons Attribution 4.0（Oracle 文档，按页面声明）；适用条件：MySQL 8.0/8.4，MariaDB 差异按版本核对。
- MySQL 8.4 Reference Manual，https://dev.mysql.com/doc/refman/8.4/en/ ；取得时间 2026-12-24；许可：同上；适用条件：8.4 默认认证插件与变量行为。
- CIS MySQL 8.0 Benchmark（账户与权限控制项思路），https://www.cisecurity.org/benchmark/mysql ；取得时间 2026-12-24；许可：CIS Benchmark 使用条款（仅思路引用，不复制正文）；适用条件：基线项按组织版本调整。
- 本卡 SQL/命令为项目整理（MIT），示例输出为合成，未连接真实数据库执行；所有查询均只读。
