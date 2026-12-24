# MySQL / MariaDB 连接与信息（R-DB-01）

- 服务：MySQL / MariaDB ｜ 端口：3306/tcp（自定义 `<PORT>`） ｜ 动作：连接、版本与当前用户信息查看、授权范围核对 ｜ 工具：`mariadb` / `mysql` ｜ 适用系统与版本：MariaDB 11.8.x（客户端 `mariadb` 15.x）、MySQL 8.x ｜ 前提：目标端口可达；有账号口令 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<DB>` ｜ 证据状态：靶场实测

## 版本与连接

`mysql --version`
条件：确认 MySQL 客户端版本时使用。
作用：打印客户端版本与发行信息后退出。
`mariadb --version`
条件：确认 MariaDB 客户端版本时使用。
作用：打印客户端版本与发行信息后退出。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT VERSION(), CURRENT_USER(), @@port, @@bind_address;'`
条件：已有账号口令，连接后确认真实服务端版本与监听信息。
作用：`-h` 主机、`-P` 端口（大写 P；小写 `-p` 后接口令且不能有空格）、`-u` 用户；`VERSION()` 为服务端版本，`CURRENT_USER()` 是服务端匹配到的 `user@host` 授权记录，`@@port`/`@@bind_address` 为监听端口与绑定地址。
`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p -D <DB>`
条件：需要交互式登录并指定默认库时使用。
作用：`-p` 后不带口令会交互提示输入，`-D` 选择默认数据库。

判读：`CURRENT_USER()` 显示的是服务端匹配到的 `user@host` 记录，而不是你从哪里连接；授权记录写的是具体 IP 的账号会显示为 `user@<该IP>`，只授权 `localhost` 的账号即使以 TCP 连接也会显示为 `user@localhost`。

## 口令错误与权限

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -pwrongpw -e 'SELECT 1;'`
条件：验证口令错误时的报错形态与退出码时使用。
作用：`-pwrongpw` 故意给错误口令，客户端报 `ERROR 1045 (28000): Access denied for user '<USER>'@'<主机名>' (using password: YES)` 并返回 `rc=1`。

判读：报错里的 `'<USER>'@'localhost'` 是服务端反解到的来源主机名，不等于你是从 localhost 连的——TCP 连接也可能显示 `localhost`。

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'status; SHOW GRANTS;'`
条件：已登录，需要查看连接状态、TLS 与当前账号授权范围时使用。
作用：`status`（或 `\s`）输出当前连接信息（Connection、Protocol version、TCP port、SSL 等）；`SHOW GRANTS` 列出该账号的授权语句。

判读：`SHOW GRANTS` 中的 `GRANT USAGE ON *.*` 是「无任何权限」的占位，后面才是实际授权（如某库的 `SELECT, INSERT, UPDATE`）；带 `*` 的 41 位串是 `PASSWORD()` 哈希（`mysql_native_password`），可拿去离线撞口令；`IDENTIFIED BY PASSWORD` 形式属于旧式语法。

`mariadb -h <TARGET_IP> -P <PORT> -u <USER> -p'<PASS>' -e 'SELECT user,host,plugin FROM mysql.user;'`
条件：验证普通账号能否读取 `mysql.user` 时使用；无权限时会报错。
作用：查询账号表，普通账号返回 `ERROR 1142 (42000) ... SELECT command denied to user ... for table 'mysql'.'user'` 属正常拒绝。

## 预期输出与失败分支

- `ERROR 1045 (28000): Access denied for user ... (using password: YES)` → 口令错或该用户未从该来源主机授权；确认 `user@host` 是 `%` 还是 `localhost`/具体 IP。
- `ERROR 2003 (HY000): Can't connect to MySQL server on '<TARGET_IP>' (111)` → 端口未监听或被拒；先用 [数据库指纹.md](数据库指纹.md) 确认端口。
- `ERROR 1044 (42000): Access denied ... to database '<DB>'` → 已登录但对该库无权限；用 `SHOW GRANTS` 看实际授权范围。
- `ERROR 1130 (HY000): Host '<来源IP>' is not allowed to connect` → 来源主机不在 `user.host` 允许范围；常见于只授权了 `localhost`。
- `ERROR 2002 (HY000): Can't connect to local MySQL server through socket` → 忘了 `-h`，客户端走了 socket 而不是 TCP；补 `-h <TARGET_IP> -P <PORT>`。

## 对应检测观测

- MySQL 错误日志（`log_error` 项，路径见配置）记录认证失败与连接；可搜 `Access denied for user`。
- 明文口令在命令行里会出现在进程列表（`ps -ef`）与 shell history；取证时先查 `~/.mysql_history`、`~/.bash_history`。
- `mysql` 客户端连接建立后握手里的账号名在服务端 `general_log`（若开启）可见，但默认 `general_log=OFF`。

## 来源与许可

- 命令来自 MariaDB 11.8.x 实测与 `mariadb --help`；MariaDB 服务端与客户端为 GPL-2.0。
- 机制原文见 [数据库/Redis](../Redis/README.md) 与 [Web安全/安全测试方法](../../Web安全/安全测试方法/README.md)。
