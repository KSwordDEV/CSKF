# PostgreSQL 备份与导出（R-DB-08）

- 服务：PostgreSQL ｜ 端口：5432/tcp（自定义 `<PORT>`） ｜ 动作：逻辑备份导出（schema/plain/custom/全实例）与普通角色受限时的替代 ｜ 工具：`pg_dump`、`pg_restore`、`pg_dumpall`、`psql` ｜ 适用系统与版本：PostgreSQL 18.x ｜ 前提：端口可达与可用账号；全实例导出与 `pg_authid` 查询需 superuser ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>`、`<OUT>` ｜ 证据状态：靶场实测

## 基本导出

`ls /usr/lib/postgresql/18/bin | tr '\n' ' '`
条件：PostgreSQL 18 版附带一批新工具（如 `\restrict` 相关处理），需要确认本地安装了哪些配套工具时使用。
作用：列出该版本的工具目录，`tr '\n' ' '` 把逐行输出改为空格分隔一行显示。
`pg_dump -h <TARGET_IP> -p <PORT> -U postgres -d <DB> --schema-only > <OUT>/schema.sql`
条件：以高权限账号连接，只需要表结构时使用。
作用：`--schema-only` 只导出 DDL（`CREATE TABLE`、`CREATE SEQUENCE`、`ALTER TABLE ... OWNER`、`GRANT` 等），不导数据。
`pg_dump -h <TARGET_IP> -p <PORT> -U postgres -d <DB> > <OUT>/full.sql`
条件：需要默认 plain 格式（纯 SQL 文本）的全量导出时使用。
作用：默认格式输出 SQL 文本，数据部分为 `COPY ... FROM stdin;` 段。
`pg_dump -h <TARGET_IP> -p <PORT> -U postgres -d <DB> -Fc -f <OUT>/db.dump`
条件：需要可压缩、可选择性恢复的自定义格式时使用。
作用：`-Fc` 为 custom 格式（压缩、支持按对象恢复），`-f` 指定输出文件。
`pg_restore -l <OUT>/db.dump | head -15`
条件：已生成 custom 格式 dump，查看归档目录（TOC）时使用。
作用：`-l` 只列归档内容不恢复，头部会显示 `Archive created at ...`、`Format: CUSTOM`、`TOC Entries`、`Compression: gzip`。

判读：PostgreSQL 18 的 dump 文件带 `\restrict <随机串>` / `\unrestrict` 行（防注入），恢复需同版本或更新版本的 `pg_restore`/`psql`。

## 全实例导出

`pg_dumpall -h <TARGET_IP> -p <PORT> -U postgres > <OUT>/all.sql`
条件：以 superuser 连接，需要导出所有库与全局对象（角色、表空间）时使用。
作用：`pg_dumpall` 逐库调用导出并额外输出 `CREATE ROLE`、`CREATE DATABASE` 与 `\connect`。
`grep -E '^CREATE ROLE|^CREATE DATABASE|^\\connect' <OUT>/all.sql`
条件：导出完成后核对包含哪些角色、库与连接切换。
作用：按行首匹配全局对象语句与 `\connect` 行，`\\` 在正则中表示字面反斜杠。

判读：`pg_dumpall` 导出**角色定义但不含角色口令**（`rolpassword` 不写入），需另查 `pg_authid` 或 `pg_roles`。

## 普通角色会被拒的地方

`PGPASSWORD='<PASS>' pg_dump -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> > <OUT>/app.sql`
条件：用只有表 `SELECT` 权限的普通角色尝试导出时使用。
作用：`pg_dump` 还会读取序列与其它元数据，常报 `pg_dump: error: failed to get data for sequence "users_id_seq"; user may lack SELECT privilege on the sequence ...`，`rc=1`，输出文件为空。
`pg_dumpall -h <TARGET_IP> -p <PORT> -U <USER> > <OUT>/all.sql`
条件：用普通角色尝试全实例导出时使用；必然失败。
作用：`pg_dumpall` 需要读 `pg_authid`，普通角色报 `pg_dumpall: error: query failed: ERROR: permission denied for table pg_authid` 与 `pg_dumpall: detail: Query was: SELECT oid, rolname, rolsuper, ...`，`rc=1`。

判读：即使有表 `SELECT`，`pg_dump` 还会尝试读序列（`has_sequence_privilege`）与其它元数据；`pg_dumpall` 必读 `pg_authid`，普通角色必然被拒。绕法是用 `\copy` 逐表导出：

`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "\copy (SELECT * FROM users) TO STDOUT WITH CSV HEADER"`
条件：只要对该表有 `SELECT` 权限即可，用于绕过 `pg_dump` 的元数据要求。
作用：`\copy` 是客户端侧命令，`TO STDOUT WITH CSV HEADER` 把查询结果以带表头的 CSV 输出到标准输出（可重定向保存）。

## 预期输出与失败分支

- `failed to get data for sequence ...; user may lack SELECT privilege` → 给账号授序列权限（`GRANT USAGE/SELECT ON SEQUENCE ...`）或改用 `\copy`。
- `permission denied for table pg_authid` → `pg_dumpall` 需要 superuser；改逐库 `pg_dump` 或 `\copy`。
- `pg_restore: error: input file appears to be a text format dump. Please use psql.` → 拿 plain 格式喂给了 `pg_restore`；换 `psql -f`。
- `pg_dump: error: server version: ...; pg_dump version: ...` → 客户端比服务端旧；用同版或更新的 `pg_dump`。
- `\restrict` 语法错误（老版本 psql 恢复新 dump）→ 用与服务端同版本的 `psql`。

## 对应检测观测

- `pg_dump`/`pg_dumpall` 会在服务端建立长事务读取全库，`pg_stat_activity` 可见 `pg_dump` 类会话；服务端日志在 `log_statement` 开启时或错误级别留下记录。
- `pg_dumpall` 查询 `pg_authid` 被拒的报错会进 PG 日志，可作为「非授权账号尝试全量导出」的告警信号。

## 来源与许可

- 命令来自 PostgreSQL 18.x 实测与官方文档；PostgreSQL 为 PostgreSQL License。
