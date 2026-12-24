# MySQL / MariaDB 导出与备份（R-DB-04）

- 服务：MySQL / MariaDB ｜ 端口：3306/tcp（自定义 `<PORT>`） ｜ 动作：全库/单表导出、受限账号绕过加锁、导出内容处理 ｜ 工具：`mysqldump`、`grep`、`gzip`、`sha256sum` ｜ 适用系统与版本：MariaDB 11.8.x（`mysqldump` 10.20 客户端）、MySQL 8.x ｜ 前提：可达端口与可用账号；`--all-databases` 需高权限，仅 `SELECT` 的账号需改加锁选项 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>`、`<OUT>` ｜ 证据状态：靶场实测

## 全库导出

`mysqldump -h <TARGET_IP> -P <PORT> -u root -p'<PASS>' --all-databases > <OUT>/all.sql`
条件：拥有高权限账号（如 `root`）并需连同 `mysql` 系统库一起导出时使用。
作用：`--all-databases` 导出所有库（含账号哈希与权限表）；`-h`/`-P`/`-u`/`-p` 与客户端一致，`-P` 大写为端口、`-p` 紧跟口令不能有空格，`>` 重定向到文件。
`grep -E '^CREATE DATABASE|^USE ' <OUT>/all.sql`
条件：导出完成后快速确认文件包含哪些库时使用。
作用：`grep -E` 按行首匹配 `CREATE DATABASE` 与 `USE` 语句，列出导出的库。
`tail -2 <OUT>/all.sql`
条件：需要确认导出是否完整结束时使用。
作用：正常结束的文件末行是 `-- Dump completed on ...`。

判读：`--all-databases` 会把账号哈希、权限表一起带走（`mysql` 库），是最有价值的导出；但它会触发大量 `LOCK TABLES`，无权限的账号会失败。

## 单表/单库导出与权限陷阱

`mysqldump -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' <DB> users > users.sql`
条件：只有 `SELECT` 而无 `LOCK TABLES` 权限的账号直接导出单表时会失败。
作用：默认导出会先对表加读锁；缺权限时报 `Got error: 1044 ... when doing LOCK TABLES`，`rc=2`，输出文件只有头部无数据。
`mysqldump -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' --single-transaction --skip-lock-tables <DB> users > users.sql`
条件：账号只有 `SELECT` 权限时使用；`--single-transaction` 对 InnoDB 有效。
作用：`--single-transaction` 用一致性快照代替加锁，`--skip-lock-tables` 明确不加锁，绕过 1044。
`mysqldump -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' mysql > /dev/null`
条件：验证该账号能否导出其他库时使用；结果应被拒。
作用：`mysql` 是目标库名，`>/dev/null` 丢弃输出只观察报错；无权限时返回 `Got error: 1044 ... when selecting the database`，`rc=2`。

判读：`LOCK TABLES` 需要 `LOCK TABLES` 权限（或 `SELECT`+`LOCK TABLES`）；只有 `SELECT` 的账号必须加 `--single-transaction`（InnoDB 有效；MyISAM 不支持一致性快照，但 `--skip-lock-tables` 也能导出）。

## 导出内容处理

`mysqldump -h <TARGET_IP> -P <PORT> -u root -p'<PASS>' --no-data <DB> > schema.sql`
条件：只需要表结构、不导数据时使用。
作用：`--no-data` 只输出建表语句。
`mysqldump -h <TARGET_IP> -P <PORT> -u root -p'<PASS>' --no-create-info <DB> > data.sql`
条件：只需要 `INSERT` 语句、便于检索敏感列时使用。
作用：`--no-create-info` 不输出建表语句，只保留数据。
`gzip -9 <OUT>/all.sql && sha256sum <OUT>/all.sql.gz`
条件：导出文件需要压缩留档并计算校验值时使用。
作用：`gzip -9` 最高压缩比压缩并替换原文件，`&&` 成功后 `sha256sum` 计算哈希。

## 预期输出与失败分支

- `Got error: 1044 ... when doing LOCK TABLES` → 加 `--single-transaction` 或 `--skip-lock-tables`（授权范围见 [MySQL连接.md](MySQL连接.md) 的 `SHOW GRANTS`）。
- `Got error: 1044 ... when selecting the database` → 该账号无目标库任何权限。
- `mysqldump: Couldn't execute 'SHOW VARIABLES LIKE ...'` → 账号缺元数据读取权限（视版本而定）。
- `ERROR 2013 (HY000) ... Lost connection` → 大表导出超时或被 kill；加 `--max_allowed_packet` 或 `--quick`。
- 导出文件为 0 字节或只有头部 → 导出早退，重定向会静默创建空文件；检查退出码 `echo $?`。

## 对应检测观测

- 一次大体积 `mysqldump` 会拉起长时间读事务与大量 `LOCK TABLES`（若加锁），在 `SHOW PROCESSLIST` 与慢查询日志中可见。
- 输出文件落地到本地磁盘，可用文件创建监控/EDR 观察 mysqldump 进程的写入路径。

## 来源与许可

- 命令来自 MariaDB 11.8.x 的 `mysqldump` 实测与官方文档；MariaDB 为 GPL-2.0。
