# MySQL / MariaDB 文件读写与提权条件（R-DB-03）

- 服务：MySQL / MariaDB ｜ 端口：3306/tcp（自定义 `<PORT>`） ｜ 动作：`LOAD_FILE`/`INTO OUTFILE` 文件读写测试、UDF 提权前提核查 ｜ 工具：`mariadb` / `mysql` ｜ 适用系统与版本：MariaDB 11.8.x、MySQL 8.x ｜ 前提：可登录账号；读文件需 `FILE` 权限且 `secure_file_priv` 允许 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<PATH>` ｜ 证据状态：靶场实测

## 先看目录与文件权限开关

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT @@secure_file_priv, @@plugin_dir, @@local_infile;'`
条件：已有可登录账号，先确认文件读写与 UDF 落点的相关开关。
作用：`-e` 执行单条 SQL 后退出；`secure_file_priv` 为 `NULL` 表示全禁、空串表示全开、路径表示只允许该目录；`plugin_dir` 是 UDF 的 `.so` 落点目录；`local_infile` 控制 `LOAD DATA LOCAL INFILE`。

判读：`local_infile=1` 只影响 `LOAD DATA LOCAL INFILE`（客户端读文件并上传）；`LOAD_FILE`/`INTO OUTFILE` 受 `secure_file_priv` 与 `FILE` 权限约束。

## LOAD_FILE 与 INTO OUTFILE

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e "SELECT LOAD_FILE('<PATH>');"`
条件：验证当前账号能否读服务器文件；有 `FILE` 权限且 `secure_file_priv` 允许才可能读出。
作用：`LOAD_FILE('<PATH>')` 返回文件内容；无 `FILE` 权限时静默返回 `NULL`，不报错。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e "SELECT 'x' INTO OUTFILE '<PATH>';"`
条件：验证当前账号能否向服务器写文件（仅授权测试）；需 `FILE` 权限且目标路径允许。
作用：`INTO OUTFILE` 把查询结果写入服务器文件；无 `FILE` 权限时报 `ERROR 1227 (42000) ... the FILE privilege(s)`。

判读：不要只看 `secure_file_priv` 下结论——`secure_file_priv=NULL` 时 `INTO OUTFILE` 通常直接失败（典型报错 `ERROR 1290 (HY000): ... --secure-file-priv option`），但 `LOAD_FILE` 是否同样被禁随版本而异，应分别以实际账号试 `LOAD_FILE` 与 `INTO OUTFILE`。有 `FILE` 权限的账号在 `secure_file_priv` 非 `NULL` 时可读出或写出内容。

`mariadb -h <TARGET_IP> -P <PORT> -u root -p'<PASS>' -e "SELECT HEX(LOAD_FILE('<PATH>')) LIMIT 1;"`
条件：需要读取二进制或含不可打印字符的文件时使用。
作用：`HEX()` 把文件内容转成十六进制字符串，`LIMIT 1` 只取一行结果。

## UDF 提权前提检查

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT * FROM mysql.func;'`
条件：确认是否已加载 UDF、当前账号是否有 `mysql.func` 的读权限时使用。
作用：`mysql.func` 记录已加载的 UDF；普通账号查询常报 `ERROR 1142 ... denied ... for table 'mysql.func'`。
`mariadb -h <TARGET_IP> -P <PORT> -u root -p'<PASS>' -e "SELECT * FROM mysql.func; SHOW VARIABLES LIKE 'plugin_dir';"`
条件：用高权限账号查看已加载 UDF 与 `plugin_dir` 路径时使用。
作用：前半句看是否有现成 UDF，后半句取插件目录路径，用于判断是否具备可写的 UDF 落点。

判读：走 UDF 需要「对 `plugin_dir` 有写权限（或通过 `INTO DUMPFILE` 把 `.so` 写到该目录）+ `CREATE FUNCTION ... SONAME` 权限 + 库所在 OS 可加载合法 ELF」；若当前账号对插件目录没有写入能力，该路径只是条件判断而非已复现。

## 预期输出与失败分支

- `@@secure_file_priv=NULL` → `INTO OUTFILE` 通常报 `ERROR 1290 (HY000): The MySQL server is running with the --secure-file-priv option so it cannot execute this statement`；`LOAD_FILE` 需分别实测。
- `ERROR 1227 (42000): Access denied; you need (at least one of) the FILE privilege(s)` → 账号缺 `FILE`；找有 `FILE` 权限的账号（查 `SHOW GRANTS`）。
- `ERROR 1142 (42000) ... mysql.func` → 无系统表权限，UDF 路径基本走不通。
- `LOAD_FILE` 返回 NULL 但文件存在 → 多数是 `FILE` 权限问题，也可能是路径不存在或 `secure_file_priv` 限制。
- `INTO OUTFILE` 报 `File '...' already exists` → 文件已存在，换路径或先删（需 OS 权限）。

## 对应检测观测

- 错误日志出现 `ERROR 1227`/`ERROR 1290` 与 `LOAD_FILE`/`INTO OUTFILE` 语句；`general_log` 开启时可见完整 SQL。
- 写入 `plugin_dir` 或 `secure_file_priv` 允许目录的新 `.so` 可被文件完整性监控抓到；UDF 加载会在 `mysql.func` 留下行记录。
- OS 侧：mysqld 进程读写非数据目录文件（如 `/etc/passwd`、`/tmp`）属于异常，可用 auditd 对 mysqld 进程的 open/read 监控。

## 来源与许可

- 命令来自 MariaDB 11.8.x 实测与 `LOAD_FILE`/`INTO OUTFILE` 官方文档；MariaDB 为 GPL-2.0。
