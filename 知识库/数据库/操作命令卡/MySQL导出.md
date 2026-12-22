# MySQL / MariaDB 导出与备份（R-DB-04）

- 适用系统与版本：Linux；实测 MariaDB 11.8.9、`mysqldump`（MariaDB 10.20 客户端，Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：靶场 `root@127.0.0.1`（全权限）、`app@127.0.0.1`（仅 `shop.*` 的 SELECT/INSERT/UPDATE，**无 LOCK TABLES**）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<DB>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run2.txt` 第 2–37 行；`raw/run3.txt` 第 2–6 行）。

## 全库导出

```bash
# --all-databases 导出所有库（含 mysql 系统库）；-h/-P/-u/-p 同客户端
mysqldump -h <HOST> -P <PORT> -u root -p'<PASSWORD>' --all-databases > <OUT>/all.sql
# 只看导出文件的结构
grep -E '^CREATE DATABASE|^USE ' <OUT>/all.sql
tail -2 <OUT>/all.sql
```

实测（`run2.txt:2-13`）：导出文件 2,518,751 字节，含 `CREATE DATABASE ... mysql`、`CREATE DATABASE ... shop` 与 177 条 `INSERT INTO`，末行 `-- Dump completed on 2026-12-21 20:07:27`。判读：`--all-databases` 会连账号哈希、权限表一起带走（`mysql` 库），是最有价值的导出；但也会触发大量 `LOCK TABLES`，无权限的账号会失败。

## 单表/单库导出与权限陷阱

```bash
# app 账号只导一张表：实测因缺 LOCK TABLES 失败（1044）
mysqldump -h <HOST> -P <PORT> -u app -p'<PASSWORD>' <DB> users > users.sql
# 绕过：--single-transaction 用一致性快照代替加锁；--skip-lock-tables 明确不加锁
mysqldump -h <HOST> -P <PORT> -u app -p'<PASSWORD>' --single-transaction --skip-lock-tables <DB> users > users.sql
# 导其它库
mysqldump -h <HOST> -P <PORT> -u app -p'<PASSWORD>' mysql > /dev/null
```

实测（`run2.txt:14-37`、`run3.txt:2-6`）：
- 不加选项时：`mysqldump: Got error: 1044: "Access denied for user 'app'@'127.0.0.1' to database 'shop'" when doing LOCK TABLES`，rc=2，输出文件只有 869 字节的头部（无数据）。
- 加 `--single-transaction --skip-lock-tables` 后 rc=0，2,276 字节，含 `CREATE TABLE` 与 `INSERT INTO`（`users_app.sql`）。
- 导 `mysql` 库：`Got error: 1044 ... to database 'mysql'" when selecting the database`，rc=2。

判读：`LOCK TABLES` 需要 `LOCK TABLES` 权限（或 `SELECT`+`LOCK TABLES`），只有 `SELECT` 的账号必须加 `--single-transaction`（InnoDB 有效；MyISAM 不支持一致性快照但有 `--skip-lock-tables` 也能导出）。

## 导出内容处理

```bash
# 只导结构不导数据
mysqldump -h <HOST> -P <PORT> -u root -p'<PASSWORD>' --no-data <DB> > schema.sql
# 只要 INSERT 看敏感列
mysqldump -h <HOST> -P <PORT> -u root -p'<PASSWORD>' --no-create-info <DB> > data.sql
# 压缩并计算哈希留档
gzip -9 all.sql && sha256sum all.sql.gz
```

## 失败输出与下一分支

- `Got error: 1044 ... when doing LOCK TABLES` → 加 `--single-transaction` 或 `--skip-lock-tables`（另见 [MySQL连接.md](MySQL连接.md) 的 `SHOW GRANTS`）。
- `Got error: 1044 ... when selecting the database` → 该账号无目标库任何权限。
- `mysqldump: Couldn't execute 'SHOW VARIABLES LIKE ...'` → 账号缺 `SELECT` 之外的元数据权限（8.0 后需 `EXPRESSIONDEF` 之类视版本而定）。
- `ERROR 2013 (HY000) ... Lost connection` → 大表导出超时/被 kill；加 `--max_allowed_packet` 或 `--quick`。
- 导出文件为 0 字节或只有头部 → 导出早退，重定向会静默创建空文件；检查退出码 `echo $?`。

## 对应检测观测

- 一次大体积 `mysqldump` 会拉起长时间读事务与大量 `LOCK TABLES`（若加锁），在 `SHOW PROCESSLIST` 与慢查询日志中可见。
- 输出文件落地到本机磁盘，可用文件创建监控/EDR 观察 mysqldump 进程的写入路径。

## 来源与许可

- 命令来自 MariaDB 11.8.9 的 `mysqldump` 实测与官方文档；MariaDB 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261227/raw/run2.txt`、`raw/run3.txt`（本地）。
