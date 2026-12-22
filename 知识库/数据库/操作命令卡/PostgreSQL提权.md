# PostgreSQL 提权条件（R-DB-07）

- 适用系统与版本：Linux；实测 PostgreSQL 18.6（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：靶场 `app`（无特权角色）与 `postgres`（superuser），库 `appdb`/`postgres`。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<DB>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 195–228 行；`raw/run2.txt` 第 193–232 行）。

## 角色属性与版本

```bash
# 看每个角色的属性；rolsuper/rolcreaterole/rolcreatedb/rolbypassrls 是提权目标
psql -h <HOST> -p <PORT> -U postgres -d postgres -c \
 'SELECT rolname,rolsuper,rolcreaterole,rolcreatedb,rolcanlogin FROM pg_roles ORDER BY 1;'
# 当前版本（不同版本对 public schema、COPY PROGRAM、扩展默认权限有差异）
psql -h <HOST> -p <PORT> -U postgres -d postgres -c 'SELECT version();'
# 所有角色成员关系（看谁是谁的成员，可用于越权判断）
psql -h <HOST> -p <PORT> -U postgres -d postgres -c \
 'SELECT r.rolname AS role, m.rolname AS member FROM pg_auth_members am JOIN pg_roles r ON r.oid=am.roleid JOIN pg_roles m ON m.oid=am.member;'
```

实测（`run1.txt:195-228`）：只有 `postgres` 为 `Superuser/Create role/Create DB/Replication/Bypass RLS`；`app` 全为 f 但 `rolcanlogin=t`。`pg_roles` 共 18 行，含 `pg_execute_server_program`、`pg_read_server_files`、`pg_write_server_files` 等内置角色——若能让当前角色加入其中任一，权限立刻升级。

## 扩展安装前提

```bash
# 列出可装扩展与版本；installed_version 为空表示未安装
psql -h <HOST> -p <PORT> -U postgres -d postgres -c \
 'SELECT name,default_version,installed_version FROM pg_available_extensions ORDER BY name;'
# app 尝试创建扩展（需要 superuser 或对该扩展的 CREATE 权限）
PGPASSWORD='<PASSWORD>' psql -h <HOST> -p <PORT> -U app -d appdb -c 'CREATE EXTENSION dblink;'
# postgres 创建成功后可被用于 dblink 外连
psql -h <HOST> -p <PORT> -U postgres -d postgres -c 'CREATE EXTENSION IF NOT EXISTS dblink; SELECT extname,extversion FROM pg_extension;'
```

实测（`run1.txt:214-216`、`run2.txt:193-202`）：`pg_available_extensions` 有 `pgcrypto 1.4`、`dblink 1.2`（均未装）；app 执行 `CREATE EXTENSION dblink` 报：

```text
ERROR:  permission denied to create extension "dblink"
HINT:  Must be superuser to create this extension.
rc=1
```

postgres 执行成功（`plpgsql 1.0` + `dblink 1.2`）。判读：**只有 superuser 能装未标记 trusted 的扩展**；PG 13+ 有些扩展标 trusted（如 `pgcrypto`、`hstore`），这种情况下普通角色在 schema 有 CREATE 时能装——可在 `pg_available_extension_versions` 查 `trusted` 列。

## SECURITY DEFINER 与非安全配置

```bash
# 找 SECURITY DEFINER 函数（执行时以定义者权限运行）
psql -h <HOST> -p <PORT> -U postgres -d postgres -c 'SELECT proname,prosecdef FROM pg_proc WHERE prosecdef LIMIT 10;'
# 可被用来执行命令的 superuser 函数：COPY ... PROGRAM 需要 superuser 或 pg_execute_server_program
psql -h <HOST> -p <PORT> -U postgres -d postgres -c "COPY (SELECT 1) TO PROGRAM 'id';"
```

实测（`run1.txt:217-218`）：`prosecdef` 查得 0 行（该库没有任何 SECURITY DEFINER 函数）——所以 SECURITY DEFINER 路径在本靶场不可用，只记为条件。`COPY TO PROGRAM` 只有 superuser 角色可调用；普通角色同样被 `permission denied to COPY to a file`/`permission denied` 拒绝。查 `pg_settings` 的 `data_directory/hba_file/config_file/ssl` 可见（`run2.txt:203-213`，配置在 `/tmp/lab7/pg/data`，`ssl=off`，`listen_addresses=127.0.0.1`）。

## 失败输出与下一分支

- `permission denied to create extension "..."` + `HINT: Must be superuser` → 该扩展非 trusted；改找 trusted 扩展或其它路径。
- `permission denied for function ...` → 缺对应内置角色；查 `pg_roles` 确认是否有成员关系可利用。
- `must be superuser or have privileges of pg_execute_server_program` → `COPY PROGRAM` 被拒。
- `permission denied for schema public` → 18.x 默认收紧；不是提权入口，换 `pg_temp` 或找有价值 schema。
- `no function of name ... exists with compatible arguments` → 参数类型不匹配；用 `\df` 看签名。

## 对应检测观测

- `CREATE EXTENSION`、`COPY ... PROGRAM`、`pg_read_file` 属于高权限操作，audit 日志（`pgaudit` 或 `log_statement='all'`）应重点监控。
- `pg_proc.prosecdef` 中非预期新增的 SECURITY DEFINER 函数是持久化后门点。
- `pg_extension` 里未在变更单出现的 `dblink`、`plpython3u` 等扩展值得核查。

## 来源与许可

- 命令来自 PostgreSQL 18.6 实测与官方文档；PostgreSQL 为 PostgreSQL License。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`、`raw/run2.txt`（本地）。
