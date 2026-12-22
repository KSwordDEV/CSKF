# MySQL / MariaDB 库表枚举（R-DB-02）

- 服务：MySQL / MariaDB ｜ 端口：3306/tcp（自定义 `<PORT>`） ｜ 动作：库表结构枚举、数据读取、`information_schema` 与系统变量查询 ｜ 工具：`mariadb` / `mysql` ｜ 适用系统与版本：MariaDB 11.8.x、MySQL 8.x ｜ 前提：已有一个可登录账号（如仅被授予某业务库 `SELECT,INSERT,UPDATE` 的账号） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>` ｜ 证据状态：靶场实测

## 库与表

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SHOW DATABASES;'`
条件：登录后先列出当前账号可见的库。
作用：`-e` 执行单条 SQL 后退出；`SHOW DATABASES` 只列出该账号有权限的库（`information_schema` 永远可见）。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SHOW TABLES FROM <DB>;'`
条件：已知库名，列出其下的表。
作用：`SHOW TABLES FROM` 同样受权限限制，无表级权限时结果为空。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SHOW COLUMNS FROM <DB>.users;'`
条件：需要查看表的列名、类型、键与默认值时使用。
作用：`SHOW COLUMNS FROM` 输出 Field/Type/Null/Key/Default/Extra；`PRI` 表示主键，`auto_increment` 表示自增。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SHOW CREATE TABLE <DB>.users\G'`
条件：需要完整建表语句（含索引、引擎）时使用。
作用：`SHOW CREATE TABLE` 返回建表 DDL，`\G` 让客户端按竖排输出、避免宽行错位。

判读：`SHOW DATABASES`、`SHOW TABLES FROM` 的结果取决于账号授权范围；`SHOW COLUMNS` 能看出字段类型与主键。

## 读数据

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT * FROM <DB>.users LIMIT 10;'`
条件：确认 `users` 表可读后抽样查看数据。
作用：`LIMIT 10` 只取前 10 行，避免一次拉回整表。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT * FROM <DB>.orders LIMIT 10;'`
条件：确认 `orders` 表可读后抽样查看数据。
作用：同上，限制返回行数，观察业务字段。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT * FROM <DB>.users LIMIT 1\G'`
条件：宽表或字段较长时使用，便于阅读单行。
作用：`\G` 把每条记录按列名分行竖排显示。

判读：`users` 类表的 `passwd` 列常为 32 位十六进制 MD5；若与常见弱口令的 MD5 一致，可作为「口令算法一致性/弱口令」判据。

## information_schema 查询

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e "SELECT table_schema,table_name,table_rows FROM information_schema.tables WHERE table_schema='<DB>';"`
条件：`SHOW` 结果受限或需要批量统计各表行数时使用。
作用：`information_schema.tables` 列出表名与估算行数 `table_rows`（对 InnoDB 只是估算值，不保证准确）。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e "SELECT column_name,data_type FROM information_schema.columns WHERE table_name='users' AND table_schema='<DB>';"`
条件：需要在不依赖 `SHOW COLUMNS` 的情况下取列名与类型时使用。
作用：`information_schema.columns` 给出列名与数据类型。

判读：`information_schema` 在 MySQL 8 里还包含 `processlist`、`innodb_*` 等视图，按权限部分可见；大量查询 `information_schema` 属于信息收集。

## 系统变量与版本差异

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT @@version, @@version_comment, @@version_compile_os, @@datadir, @@secure_file_priv;'`
条件：需要做版本与运行环境侧写、判断文件读写开关时使用。
作用：`@@version`/`@@version_comment`/`@@version_compile_os` 给出服务端版本与编译平台，`@@datadir` 是数据目录，`@@secure_file_priv` 决定文件读写目录限制。

判读：`secure_file_priv=NULL` 表示 `LOAD_FILE`/`INTO OUTFILE` 全部禁用（与 MySQL 5.6+ 默认行为一致）；非 NULL 时还要看是具体目录还是空串（空串=全局可写）。

## 失败输出与下一分支

- `ERROR 1044 (42000): Access denied ... to database 'x'` → 无该库权限；用 `SHOW DATABASES` 看可用列表。
- `ERROR 1046 (3D000): No database selected` → 用了不带库名的表名；加 `<DB>.` 前缀或补 `-D <DB>`。
- `ERROR 1142 (42000): SELECT command denied ... for table 'mysql.user'` → 普通账号对系统表无权限；改用 `information_schema` 能看的部分。
- `SHOW TABLES` 为空但 `SHOW DATABASES` 有该库 → 对该库没有表级权限，只有 `USAGE` 占位。

## 对应检测观测

- 大量对 `information_schema` 的查询、`SHOW TABLES` 遍历属于信息收集，会在慢日志/审计日志中出现 `information_schema` 关键字。
- 对业务表的批量 `SELECT` 与异常时段、异常源账号相关；`SELECT user,host,plugin FROM mysql.user` 命中 `1142` 时会记入错误日志。

## 来源与许可

- 命令来自 MariaDB 11.8.x 实测与官方文档；MariaDB 为 GPL-2.0。
- 机制原文见 [PostgreSQL 模式权限](../PostgreSQL/README.md)。
