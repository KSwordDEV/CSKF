# MySQL / MariaDB 库表枚举（R-DB-02）

- 适用系统与版本：Linux；实测 MariaDB 11.8.9（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：已有一个可登录账号（靶场为 `app@127.0.0.1`，仅授 `shop.*` 的 `SELECT,INSERT,UPDATE`）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<DB>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 57–95 行）。

## 库与表

```bash
# SHOW 系列：库、表、列结构
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SHOW DATABASES;'
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SHOW TABLES FROM <DB>;'
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SHOW COLUMNS FROM <DB>.users;'
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SHOW CREATE TABLE <DB>.users\G'
```

实测（`run1.txt:57-77`）：

```text
Database
information_schema
shop
Tables_in_shop
orders
users
Field	Type	Null	Key	Default	Extra
id	int(11)	NO	PRI	NULL	auto_increment
name	varchar(64)	YES		NULL	
passwd	varchar(128)	YES		NULL	
role	varchar(32)	YES		NULL	
```

判读：`SHOW DATABASES` 只列出该账号有权限的库（`information_schema` 永远可见）；`SHOW TABLES FROM` 同样受限。`id` 是 `PRI`+`auto_increment`。

## 读数据

```bash
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SELECT * FROM <DB>.users LIMIT 10;'
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SELECT * FROM <DB>.orders LIMIT 10;'
# 竖直排版，避免宽表错位
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SELECT * FROM <DB>.users LIMIT 1\G'
```

实测 `shop.users`（`run1.txt:70-76`）：

```text
id	name	passwd	role
1	alice	5f4dcc3b5aa765d61d8327deb882cf99	admin
2	bob	e10adc3949ba59abbe56e057f20f883e	user
```

`f91ad754...` 是 32 位十六进制 MD5（对 `password` 取 MD5 的结果），`e10adc...` 是 `123456` 的 MD5——均为常见弱口令哈希，可作为「口令算法一致性」的判据。

## information_schema 查询

```bash
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e \
 "SELECT table_schema,table_name,table_rows FROM information_schema.tables WHERE table_schema='shop';"
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e \
 "SELECT column_name,data_type FROM information_schema.columns WHERE table_name='users' AND table_schema='shop';"
```

实测（`run1.txt:78-87`）：`table_rows` 对 InnoDB 只是估算值（本靶场恰好 2，与真实行数一致但不保证）；列类型给出 `id int / name varchar / passwd varchar / role varchar`。information_schema 在 MySQL 8 里还包含 `processlist`、`innodb_*`、`tables` 等，按权限部分可见。

## 系统变量与版本差异

```bash
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e \
 'SELECT @@version, @@version_comment, @@version_compile_os, @@datadir, @@secure_file_priv;'
```

实测（`run1.txt:76`）：`@@secure_file_priv` 为 `NULL`、`@@version_compile_os=debian-linux-gnu`、`@@datadir=/tmp/lab7/mysql/data/`。判读：`secure_file_priv=NULL` 表示 `LOAD_FILE`/`INTO OUTFILE` **全部禁用**（与 MySQL 5.6+ 默认行为一致）；非 NULL 时还要看是目录还是空串（空串=全局可写）。

## 失败输出与下一分支

- `ERROR 1044 (42000): Access denied ... to database 'x'` → 无该库权限；用 `SHOW DATABASES` 看可用列表。
- `ERROR 1046 (3D000): No database selected` → 用了不带库名的表名；加 `<DB>.` 前缀或补 `-D <DB>`。
- `ERROR 1142 (42000): SELECT command denied ... for table 'mysql.user'` → 普通账号对系统表无权限；改用 information_schema 能看的部分。
- `SHOW TABLES` 为空但 `SHOW DATABASES` 有该库 → 对该库没有表级权限；只有 `USAGE` 收藏。

## 对应检测观测

- 大量对 `information_schema` 的查询、`SHOW TABLES` 遍历属于信息收集，会在慢日志/审计日志中出现 `information_schema` 关键字。
- 对业务表的批量 `SELECT` 与异常时段、异常源账号相关；`SELECT user,host,plugin FROM mysql.user` 命中 1142 时会记入错误日志。

## 来源与许可

- 命令来自 MariaDB 11.8.9 实测与官方文档；MariaDB 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`（本地）。机制原文见 [PostgreSQL 模式权限](../PostgreSQL/README.md)。
