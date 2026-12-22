# PostgreSQL 备份与导出（R-DB-08）

- 适用系统与版本：Linux；实测 PostgreSQL 18.6、`pg_dump`/`pg_restore`/`pg_dumpall` 18.6（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：靶场 `postgres`（superuser）与 `app`（只 `SELECT users` + `CONNECT appdb`）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<DB>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run2.txt` 第 67–192 行）。

## 基本导出

```bash
# 列出工具（18 版附带一批新工具）
ls /usr/lib/postgresql/18/bin | tr '\n' ' '
# 只导结构
pg_dump -h <HOST> -p <PORT> -U postgres -d <DB> --schema-only > <OUT>/schema.sql
# 默认 plain 格式（SQL 文本）
pg_dump -h <HOST> -p <PORT> -U postgres -d <DB> > <OUT>/full.sql
# 自定义格式（可压缩、可选择性恢复）
pg_dump -h <HOST> -p <PORT> -U postgres -d <DB> -Fc -f <OUT>/db.dump
pg_restore -l <OUT>/db.dump | head -15
```

实测（`run2.txt:67-185`）：schema-only 1,863 字节，含 `CREATE TABLE public.users`、`CREATE SEQUENCE`、`ALTER TABLE ... OWNER TO postgres`、`GRANT SELECT ON TABLE public.users TO app`；plain 全量 2,194 字节含 `COPY public.users (id, name, passwd, role) FROM stdin;`；自定义 `-Fc` 3,094 字节，`pg_restore -l` 头部 `Archive created at ... Format: CUSTOM / TOC Entries: 13 / Compression: gzip`。注意 18 的 dump 文件带 `\restrict <随机串>` / `\unrestrict` 行（防注入），恢复需新版本 pg_restore。

## 全实例导出

```bash
pg_dumpall -h <HOST> -p <PORT> -U postgres > <OUT>/all.sql
grep -E '^CREATE ROLE|^CREATE DATABASE|^\\connect' <OUT>/all.sql
```

实测（`run2.txt:166-185`）：5,412 字节，含 `CREATE ROLE app;`、`CREATE ROLE postgres;`、`CREATE DATABASE appdb WITH TEMPLATE = template0 ENCODING = 'UTF8' LOCALE_PROVIDER = libc LOCALE = 'en_US.UTF-8';`、`\connect template1`、`\connect appdb`、`\connect postgres`。判读：`pg_dumpall` 导出**角色定义但不含角色口令**（`rolpassword` 不打进去），需另查 `pg_authid` 或 `pg_roles`。

## 普通角色会被拒的地方

```bash
PGPASSWORD='<PASSWORD>' pg_dump -h <HOST> -p <PORT> -U app -d appdb > app.sql
pg_dumpall -h <HOST> -p <PORT> -U app > all.sql
```

实测（`run2.txt:186-192`）：

```text
pg_dump: error: failed to get data for sequence "users_id_seq"; user may lack SELECT privilege on the sequence or the sequence may have been concurrently dropped
rc=1 size=0
pg_dumpall: error: query failed: ERROR:  permission denied for table pg_authid
pg_dumpall: detail: Query was: SELECT oid, rolname, rolsuper, ...
dumpall rc=1
```

判读：即使有表 `SELECT`，`pg_dump` 还会尝试读 `users_id_seq` 序列（`has_sequence_privilege`）与其它元数据，普通角色常在此失败；`pg_dumpall` 必读 `pg_authid`，普通角色必然 1142/42501 被拒。绕法：用 `psql -c "\copy (SELECT ...) TO STDOUT CSV"` 逐表导出，不依赖 `pg_dump`。

```bash
# 用 \copy 绕过 pg_dump 的元数据要求（只要该表 SELECT 权限）
psql -h <HOST> -p <PORT> -U app -d appdb -c "\copy (SELECT * FROM users) TO STDOUT WITH CSV HEADER"
```

## 失败输出与下一分支

- `failed to get data for sequence ...; user may lack SELECT privilege` → 给账号授序列 SELECT（`GRANT USAGE/SELECT ON SEQUENCE ... TO app`）或改用 `\copy`。
- `permission denied for table pg_authid` → `pg_dumpall` 需要 superuser；改逐库 `pg_dump` 或 `\copy`。
- `pg_restore: error: input file appears to be a text format dump. Please use psql.` → 拿 plain 格式喂给了 `pg_restore`；换 `psql -f`。
- `pg_dump: error: server version: 18.6; pg_dump version: ...` → 客户端比服务端旧，用同版 `pg_dump`。
- `\restrict` 语法错误（老版本 psql 恢复新 dump）→ 用与服务端同版本的 psql。

## 对应检测观测

- `pg_dump`/`pg_dumpall` 会在服务端建立长事务读取全库，`pg_stat_activity` 可见 `pg_dump` 类会话；服务端日志在 `log_statement` 开启时或错误级别留下记录。
- `pg_dumpall` 查询 `pg_authid` 被拒的报错会进 PG 日志，可作为「非授权账号尝试全量导出」的告警信号。

## 来源与许可

- 命令来自 PostgreSQL 18.6 实测与官方文档；PostgreSQL 为 PostgreSQL License。
- 原始输出在 `work/redteam/lab-20261227/raw/run2.txt`（本地）。
