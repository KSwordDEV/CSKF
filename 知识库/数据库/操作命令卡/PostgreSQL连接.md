# PostgreSQL 连接与角色（R-DB-05）

- 服务：PostgreSQL ｜ 端口：5432/tcp（自定义 `<PORT>`） ｜ 动作：连接、口令传递方式、角色与库枚举 ｜ 工具：`psql` ｜ 适用系统与版本：PostgreSQL 18.x（客户端 `psql` 18.x） ｜ 前提：目标端口可达；有账号口令，或目标 `pg_hba.conf` 未强制口令（如 `trust`） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>` ｜ 证据状态：靶场实测

## 连接方式

`PGPASSWORD='<PASS>' psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c 'SELECT version(), current_user, inet_server_port();'`
条件：已有账号口令，想避免口令出现在命令行参数里时使用。
作用：`PGPASSWORD` 环境变量传口令（不出现在 `ps` 里）；`-c` 执行单条 SQL 后退出，`version()`、`current_user`、`inet_server_port()` 给出服务端版本、当前角色与实际监听端口。
`psql 'postgresql://<USER>:<PASS>@<TARGET_IP>:<PORT>/<DB>' -c 'SELECT 1;'`
条件：想用连接串（URI）形式一次给出全部连接参数时使用。
作用：`postgresql://用户:口令@主机:端口/库名` 为 libpq URI 格式，`-c 'SELECT 1;'` 仅验证连通。
`psql --version`
条件：确认本地客户端版本时使用。
作用：打印 `psql (PostgreSQL) <版本>` 后退出。

判读：`pg_hba.conf` 配置为 `host all all <网段> trust` 时，**错误口令也能连上**（认证被跳过，`rc=0`）；生产环境应核查 `pg_hba.conf` 是否误配 `trust`，用 `scram-sha-256` 才是口令校验；判读时不能只凭「能连上」就认定口令正确。

## 角色与库枚举

`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c '\du'`
条件：以超级用户或可读角色目录的账号连接，查看角色属性。
作用：`\du` 元命令列出角色名、属性（Superuser、Create role、Create DB、Replication、Bypass RLS）与成员关系。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c '\l'`
条件：需要列出库及其 ACL 时使用。
作用：`\l` 列出库名、属主、编码与访问权限（ACL 中 `c`=CONNECT、`T`=TEMPORARY、`C`=CREATE）。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c '\dn'`
条件：需要查看 schema 及属主时使用。
作用：`\dn` 列出 schema 名与属主（如 `public` 属 `pg_database_owner`）。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT rolname,rolsuper,rolcreaterole,rolcreatedb,rolcanlogin FROM pg_roles ORDER BY 1;'`
条件：`\du` 信息不够细或需要程序化判断时使用。
作用：查 `pg_roles` 系统视图，直接给出 `rolsuper`/`rolcreaterole`/`rolcreatedb`/`rolcanlogin` 等布尔属性。

判读：`pg_roles` 中还包含内置 `pg_*` 角色（`pg_read_all_data`、`pg_write_all_data`、`pg_execute_server_program`、`pg_read_server_files` 等），可用于判断「能否借角色成员关系提权」。

## 连接失败与认证方式

`PGPASSWORD='<PASS>' psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c 'SELECT current_user;'`
条件：验证指定口令能否通过认证、区分口令错误与 `pg_hba.conf` 放行时使用。
作用：显式给口令建立连接并返回当前角色；`trust` 下错误口令也会成功，`scram-sha-256` 下错误口令会报 FATAL。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c "SELECT name, setting FROM pg_settings WHERE name IN ('hba_file','config_file','data_directory','ssl','password_encryption');"`
条件：需要超级用户或本地可读权限，定位服务端配置与认证加密方式时使用。
作用：`pg_settings` 给出 `pg_hba.conf` 路径、主配置文件、数据目录、`ssl` 开关与 `password_encryption` 算法（如 `scram-sha-256`）。

判读：`pg_authid.rolpassword` 的前缀可判断哈希算法，`SCRAM-SHA-256$` 只能离线暴力、不能直接做哈希传递；`trust` 认证的用户在 `pg_authid` 中可能没有口令记录。

## 预期输出与失败分支

- `FATAL: password authentication failed for user "..."` → 口令错误；若确认口令正确，检查 `pg_hba.conf` 是否把该来源匹配到了 `trust` 以外的规则（看 `hba_file`）。
- `FATAL: no pg_hba.conf entry for host "...", user "...", database "...", no encryption` → 来源网段、用户或库不在 `pg_hba` 规则内。
- `FATAL: role "..." does not exist` → 用户名写错，或该角色只存在于同一主机的另一个实例（注意系统默认 5432 集群与自定义端口的另一集群是两套数据）。
- `psql: error: connection to server at ... failed: Connection refused` → 端口未监听或 `listen_addresses` 不是该地址。
- `FATAL: database "..." does not exist` → 库名错；用 `\l` 看真实库名。

## 对应检测观测

- PostgreSQL 的 `log_connections` 默认关闭；若开启（`log_connections=on`），日志会出现 `connection authorized: user=... database=...`。
- `trust` 配置本身是高危基线问题：检查 `pg_hba.conf` 每行的方法字段，`trust` 应仅限本地。
- 同一主机上可能存在默认 5432 集群与自定义端口的另一实例，排查时不要混在一起。

## 来源与许可

- 命令来自 PostgreSQL 18.x 实测与官方文档；PostgreSQL 为 PostgreSQL License（BSD 系）。
- 机制原文见 [PostgreSQL/](../PostgreSQL/README.md)。
