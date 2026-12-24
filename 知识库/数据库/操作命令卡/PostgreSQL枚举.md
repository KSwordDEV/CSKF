# PostgreSQL 枚举与文件（R-DB-06）

- 服务：PostgreSQL ｜ 端口：5432/tcp（自定义 `<PORT>`） ｜ 动作：表结构枚举、权限查询、文件读写与 `COPY` 测试 ｜ 工具：`psql` ｜ 适用系统与版本：PostgreSQL 18.x ｜ 前提：已有可登录角色（普通角色如仅对某表有 `SELECT`，或 superuser 角色） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<DB>`、`<PATH>` ｜ 证据状态：靶场实测

## 表结构枚举

`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c '\dt'`
条件：已连上业务库，列出当前 schema 下的表。
作用：`\dt` 元命令列出当前库中可见的表。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c '\d users'`
条件：已知表名，查看列、索引与约束。
作用：`\d <表>` 显示列定义（类型、默认值、非空）、索引与主键；`\d+` 输出更详细。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema='public';"`
条件：不想依赖 `psql` 元命令（或需在 SQL 里处理结果）时使用。
作用：`information_schema.tables` 列出 `public` schema 下的表。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "SELECT column_name,data_type FROM information_schema.columns WHERE table_name='users';"`
条件：需要列名与数据类型清单时使用。
作用：`information_schema.columns` 给出列名与类型（如 `id integer`、`name text`）。

判读：`\d` 能看出主键与序列默认值（如 `nextval('users_id_seq')`）；`information_schema` 的结果与元命令一致，且不依赖客户端。

## 当前权限

`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "SELECT current_user, has_table_privilege('users','select'), has_function_privilege('pg_read_file(text)','execute');"`
条件：登录后直接向服务器询问当前角色能否读表、能否调用某函数。
作用：`has_table_privilege` 返回 `t`/`f` 表示有无表权限；`has_function_privilege` 判断函数执行权限，`pg_read_file` 默认为 `pg_read_server_files` 角色（superuser）可用。

判读：`has_table_privilege('users','select')=t` 才能读该表；`has_function_privilege('pg_read_file(text)','execute')=f` 说明 `pg_read_file` 不可直接调用。

## 写操作与系统函数被拒

`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c 'CREATE TABLE t1(x int);'`
条件：验证普通角色能否在目标 schema 建表；只做最小写入测试。
作用：`CREATE TABLE` 测试 `CREATE` 权限；无权限时返回 `ERROR: permission denied for schema public`。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "SELECT pg_read_file('/etc/passwd');"`
条件：验证普通角色能否调用服务器端文件读取函数。
作用：`pg_read_file` 读取服务器绝对路径文本文件；无权限时返回 `ERROR: permission denied for function pg_read_file`。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "COPY (SELECT 1) TO '<PATH>';"`
条件：验证能否把查询结果写到服务器文件；仅授权测试。
作用：`COPY ... TO '<文件>'` 在服务端写文件，需要 `pg_write_server_files` 角色；无权限时返回 `ERROR: permission denied to COPY to a file`，`DETAIL: Only roles with privileges of the "pg_write_server_files" role may COPY to a file.`。
`psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c "\copy (SELECT * FROM users) TO STDOUT WITH CSV HEADER"`
条件：任何能 `SELECT` 该表的账号都可用，用来把结果落到客户端本地文件（`TO STDOUT` 重定向即可）。
作用：`\copy` 是 psql 客户端侧命令，不做服务端文件读写，因此不受 `pg_write_server_files` 限制。

判读：PostgreSQL 18.x 新建库默认收回 `public` schema 的 `CREATE` 权限（属主为 `pg_database_owner`），普通角色不能建表；服务端 `COPY TO/FROM` 文件需要 `pg_write_server_files`/`pg_read_server_files`。

`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c "SELECT pg_read_file('/etc/hostname');"`
条件：以 superuser 连接，验证高权限角色可读服务器文件。
作用：`pg_read_file` 直接返回文件内容（如主机名），是 superuser 可读任意文本文件的证据。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c "COPY (SELECT 1) TO '<PATH>';"`
条件：以 superuser 连接，验证可向服务器文件系统写入。
作用：`COPY ... TO` 成功时返回 `COPY 1` 并在目标路径生成文件。

## 预期输出与失败分支

- `permission denied for schema public` → 该角色无 `CREATE`；找 `pg_database_owner` 成员或有 `CREATE` 授权的角色。
- `permission denied for function pg_read_file` → 无 `pg_read_server_files` 或 superuser；可试 `pg_ls_dir`、`pg_stat_file` 看是否有同样拒绝。
- `permission denied to COPY to a file` → 用 `\copy`（客户端侧）替代。
- `relation "users" does not exist` → 未设 `search_path` 或库连错；用 `public.users` 全名。
- `ERROR: function has_table_privilege(text, unknown) does not exist` → 参数类型没匹配；照上面写 `has_table_privilege('users','select')`。

## 对应检测观测

- superuser 调用 `pg_read_file`、`COPY TO` 写服务器文件会在 PG 日志（`log_statement='all'` 时）留下完整 SQL；默认只记错误级别。
- 普通账号大量查询 `information_schema` 与 `has_*_privilege` 属于权限探测，可结合 `pg_stat_activity` 和审计扩展（如 `pgaudit`）发现。

## 来源与许可

- 命令来自 PostgreSQL 18.x 实测与官方文档；PostgreSQL 为 PostgreSQL License。
