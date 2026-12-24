# PostgreSQL 提权条件（R-DB-07）

- 服务：PostgreSQL ｜ 端口：5432/tcp（自定义 `<PORT>`） ｜ 动作：角色属性与成员关系、扩展安装、SECURITY DEFINER 与 `COPY PROGRAM` 提权条件核查 ｜ 工具：`psql` ｜ 适用系统与版本：PostgreSQL 18.x（13+ 的 trusted 扩展机制） ｜ 前提：已有可登录角色（无特权普通角色或 superuser） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>` ｜ 证据状态：靶场实测

## 角色属性与版本

`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT rolname,rolsuper,rolcreaterole,rolcreatedb,rolcanlogin FROM pg_roles ORDER BY 1;'`
条件：以可读 `pg_roles` 的账号连接，盘点每个角色的属性。
作用：`rolsuper`/`rolcreaterole`/`rolcreatedb`/`rolcanlogin` 标出超级用户、建角色、建库与登录属性，是提权的目标属性；同时可看到 `pg_execute_server_program`、`pg_read_server_files`、`pg_write_server_files` 等内置角色。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT version();'`
条件：评估可利用面之前先确认大版本。
作用：`version()` 返回完整版本串；不同版本对 `public` schema 权限、`COPY PROGRAM`、扩展默认权限有差异。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT r.rolname AS role, m.rolname AS member FROM pg_auth_members am JOIN pg_roles r ON r.oid=am.roleid JOIN pg_roles m ON m.oid=am.member;'`
条件：需要查看所有角色成员关系、判断当前角色能否越权时使用。
作用：`pg_auth_members` 保存角色授权关系，`role` 是被授予的角色、`member` 是成员；普通角色若出现在某个高权限角色的 `member` 列即可继承其权限。

判读：若当前角色能加入 `pg_execute_server_program`、`pg_read_server_files`、`pg_write_server_files` 中任一，权限立刻升级。

## 扩展安装前提

`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT name,default_version,installed_version FROM pg_available_extensions ORDER BY name;'`
条件：需要列出可安装扩展及是否已安装时使用。
作用：`pg_available_extensions` 给出扩展名、默认版本与已安装版本（`installed_version` 为空表示未安装）。
`PGPASSWORD='<PASS>' psql -h <TARGET_IP> -p <PORT> -U <USER> -d <DB> -c 'CREATE EXTENSION dblink;'`
条件：用普通角色尝试创建扩展，验证是否具备安装权限。
作用：`CREATE EXTENSION` 需要 superuser 或该扩展的 `CREATE` 权限；非 trusted 扩展被拒时报 `ERROR: permission denied to create extension "dblink"` 与 `HINT: Must be superuser to create this extension.`，`rc=1`。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'CREATE EXTENSION IF NOT EXISTS dblink; SELECT extname,extversion FROM pg_extension;'`
条件：以 superuser 安装扩展并确认安装结果时使用（`dblink` 可用于后续外连）。
作用：`IF NOT EXISTS` 避免重复安装报错，`pg_extension` 列出已安装扩展与版本。

判读：**只有 superuser 能装未标记 trusted 的扩展**；PostgreSQL 13+ 有些扩展标为 trusted（如 `pgcrypto`、`hstore`），普通角色在 schema 有 `CREATE` 时也能装，可在 `pg_available_extension_versions` 查 `trusted` 列。

## SECURITY DEFINER 与非安全配置

`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c 'SELECT proname,prosecdef FROM pg_proc WHERE prosecdef LIMIT 10;'`
条件：需要查找以定义者权限执行的函数（潜在提权/后门点）时使用。
作用：`pg_proc.prosecdef=true` 表示 SECURITY DEFINER 函数，执行时以定义者权限运行；结果为 0 行说明该库没有此类函数。
`psql -h <TARGET_IP> -p <PORT> -U postgres -d postgres -c "COPY (SELECT 1) TO PROGRAM 'id';"`
条件：以 superuser 验证 `COPY ... PROGRAM` 执行系统命令能力时使用；普通角色会被拒。
作用：`COPY ... TO PROGRAM '<命令>'` 在服务器上以 postgres 进程身份执行 shell 命令；需要 superuser 或 `pg_execute_server_program` 角色。

判读：SECURITY DEFINER 函数与 `COPY TO PROGRAM` 都是条件路径——没有对应函数或无 superuser/内置角色时不可用。服务端配置（`data_directory`、`hba_file`、`config_file`、`ssl`、`listen_addresses`）可在 `pg_settings` 中查到，用于判断能否经配置文件继续利用。

## 预期输出与失败分支

- `permission denied to create extension "..."` + `HINT: Must be superuser` → 该扩展非 trusted；改找 trusted 扩展或其它路径。
- `permission denied for function ...` → 缺对应内置角色；查 `pg_roles`/`pg_auth_members` 确认是否有可利用的成员关系。
- `must be superuser or have privileges of pg_execute_server_program` → `COPY PROGRAM` 被拒。
- `permission denied for schema public` → 18.x 默认收紧；不是提权入口，换 `pg_temp` 或找有价值的 schema。
- `no function of name ... exists with compatible arguments` → 参数类型不匹配；用 `\df` 看函数签名。

## 对应检测观测

- `CREATE EXTENSION`、`COPY ... PROGRAM`、`pg_read_file` 属于高权限操作，审计日志（`pgaudit` 或 `log_statement='all'`）应重点监控。
- `pg_proc.prosecdef` 中非预期新增的 SECURITY DEFINER 函数是持久化后门点。
- `pg_extension` 里未在变更单出现的 `dblink`、`plpython3u` 等扩展值得核查。

## 来源与许可

- 命令来自 PostgreSQL 18.x 实测与官方文档；PostgreSQL 为 PostgreSQL License。
