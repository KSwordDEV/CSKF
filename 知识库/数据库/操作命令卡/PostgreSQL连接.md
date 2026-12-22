# PostgreSQL 连接与角色（R-DB-05）

- 适用系统与版本：Linux；实测 PostgreSQL 18.6（Debian 18.6-3，客户端 `psql` 18.6，Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可达的 PG 端口（本靶场 `127.0.0.1:15432`，用户态实例，`pg_hba.conf` 为 `host all all 127.0.0.1/32 trust`）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<DB>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 96–150 行）。

## 连接方式

```bash
# 口令用环境变量 PGPASSWORD 传（不暴露在 ps 里）；-c 执行单条 SQL
PGPASSWORD='<PASSWORD>' psql -h <HOST> -p <PORT> -U <USER> -d <DB> -c 'SELECT version(), current_user, inet_server_port();'
# 连接串形式（URI）
psql 'postgresql://<USER>:<PASSWORD>@<HOST>:<PORT>/<DB>' -c 'SELECT 1;'
# 客户端/服务端版本
psql --version
```

实测（`run1.txt:96-115`）：`psql (PostgreSQL) 18.6 (Debian 18.6-3)`；连 `postgres` 用户返回 `PostgreSQL 18.6 ... postgres | 15432`；连 `app` 返回 `app | appdb`。

> 注意：本靶场 `pg_hba.conf` 为 `trust`，**错误口令也能连上**（`run1.txt:116-123`：`PGPASSWORD=wrong psql ... -U postgres` 返回 `1`，rc=0）。生产环境应核查 `pg_hba.conf` 是否误配 `trust`；用 `scram-sha-256` 才是口令校验。判读时不能只凭「能连上」就认定口令正确。

## 角色与库枚举

```bash
# \du 角色属性、\l 库列表与 ACL、\dn 模式
psql -h <HOST> -p <PORT> -U postgres -d postgres -c '\du'
psql -h <HOST> -p <PORT> -U postgres -d postgres -c '\l'
psql -h <HOST> -p <PORT> -U postgres -d postgres -c '\dn'
# SQL 版本：pg_roles 比 \du 信息更细（rolsuper/rolcreaterole/rolcreatedb/rolcanlogin）
psql -h <HOST> -p <PORT> -U postgres -d postgres -c 'SELECT rolname,rolsuper,rolcreaterole,rolcreatedb,rolcanlogin FROM pg_roles ORDER BY 1;'
```

实测（`run1.txt:124-150`、195-228`）：`\du` 显示 `postgres` 为 `Superuser, Create role, Create DB, Replication, Bypass RLS`，`app` 无属性；`\l` 列出 4 个库，`appdb` 的 ACL 是 `=Tc/postgres, postgres=CTc/postgres, app=c/postgres`（`c`=CONNECT）；`\dn` 显示 `public` 属 `pg_database_owner`；`pg_roles` 共 18 行，其中内置 `pg_*` 角色（`pg_read_all_data`、`pg_write_all_data`、`pg_execute_server_program` 等）已存在，可用于判断「能否借角色提权」。

## 连接失败与认证方式

```bash
# 强制指定认证方式或查 hba 是否需要
PGPASSWORD='<PASSWORD>' psql -h <HOST> -p <PORT> -U <USER> -d <DB> -c 'SELECT current_user;'
# 服务端配置文件位置（需 superuser 或本地可读）
psql -h <HOST> -p <PORT> -U postgres -d postgres -c "SELECT name, setting FROM pg_settings WHERE name IN ('hba_file','config_file','data_directory','ssl','password_encryption');"
```

实测（`run2.txt:193-232`）：`password_encryption=scram-sha-256`；`pg_authid` 里 `app` 的 `rolpassword` 以 `SCRAM-SHA-256$` 开头（`postgres` 无口令记录，因为 trust）。判读：`rolpassword` 前缀可判断哈希算法；`SCRAM-SHA-256` 只能离线暴力，不能直接当哈希传递。

## 失败输出与下一分支

- `FATAL: password authentication failed for user "..."` → 口令错误或 `pg_hba.conf` 要求口令而你用了 trust 路径（看 `hba_file`）。
- `FATAL: no pg_hba.conf entry for host "...", user "...", database "...", no encryption` → 来源段/用户/库不在 `pg_hba` 规则内。
- `FATAL: role "..." does not exist` → 用户名写错或该角色只存在于另一个实例（注意系统自带 5432 实例与本靶场 15432 是两个集群）。
- `psql: error: connection to server at ... failed: Connection refused` → 端口未监听或 `listen_addresses` 不是该地址。
- `FATAL: database "..." does not exist` → 库名错；用 `\l` 看真实库名。

## 对应检测观测

- PG 的 `log_connections` 默认关闭；若开启（`log_connections=on`），`pg.log` 会出现 `connection authorized: user=... database=...`。
- `trust` 配置本身是高危基线问题：检查 `pg_hba.conf` 每行的方法字段，`trust` 应仅限本地。
- 系统上通常同时跑着 5432 的默认集群（本机由 `postgres` 用户运行，见 `run3.txt:114-130`），排查时别把靶场实例与系统实例混在一起。

## 来源与许可

- 命令来自 PostgreSQL 18.6 实测与官方文档；PostgreSQL 为 PostgreSQL License（BSD 系）。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`、`raw/run2.txt`、`raw/run3.txt`（本地）。机制原文见 [PostgreSQL/](../PostgreSQL/README.md)。
