# MySQL / MariaDB 连接与信息（R-DB-01）

- 适用系统与版本：Linux；实测 MariaDB 11.8.9（客户端 `mariadb` 15.2 for debian-linux-gnu，Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。MySQL 8.x 可用同名参数与 `mysql` 客户端。
- 前提：可达的 MySQL/MariaDB 端口（本靶场 `127.0.0.1:13306`，MariaDB 11.8.9）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 2–55 行）。

## 版本与连接

```bash
# 客户端与服务端版本
mysql --version
mariadb --version
# -h 主机 -P 端口（注意大写 P；小写 -p 接口令，且 -p 与口令之间不能有空格）
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'SELECT VERSION(), CURRENT_USER(), @@port, @@bind_address;'
# 指定默认库并交互登录
mariadb -h <HOST> -P <PORT> -u <USER> -p -D shop
```

实测 root 通过 TCP 连本机 13306（`run1.txt:6-10`）：

```text
VERSION()	CURRENT_USER()	@@port	@@bind_address
11.8.9-MariaDB-2 from Debian	root@localhost	13306	127.0.0.1
```

实测 app 用户（`run1.txt:11-15`）：`CURRENT_USER()=app@127.0.0.1`，`DATABASE()` 为 NULL。注意 `CURRENT_USER()` 显示的是服务端匹配到的 `user@host` 记录（这里 `app` 只授权给了 `127.0.0.1`，所以显示 `app@127.0.0.1`）。

## 口令错误与权限

```bash
# 错误口令：返回 1045，退出码 1
mariadb -h <HOST> -P <PORT> -u app -pwrongpw -e 'SELECT 1;'
```

实测（`run1.txt:16-19`）：

```text
ERROR 1045 (28000): Access denied for user 'app'@'localhost' (using password: YES)
rc=1
```

判读：报错里的 `'app'@'localhost'` 是服务端反解到的来源主机名，不等于你是从 localhost 连的——TCP 连接也会显示 `localhost`。

```bash
# 在交互/批处理里看连接状态、TLS、权限
mariadb -h <HOST> -P <PORT> -u <USER> -p'<PASSWORD>' -e 'status; SHOW GRANTS;'
```

实测（`run1.txt:20-56`）关键行：`Connection: 127.0.0.1 via TCP/IP`、`Protocol version: 10`、`TCP port: 13306`、`SSL: Cipher in use is TLS_AES_256_GCM_SHA384, cert is OK`；`SHOW GRANTS` 给出

```text
GRANT USAGE ON *.* TO `app`@`127.0.0.1` IDENTIFIED BY PASSWORD '*F9322F89C545B20EC399D6810D05BA08F60F183E'
GRANT SELECT, INSERT, UPDATE ON `shop`.* TO `app`@`127.0.0.1`
```

判读：`USAGE` 是「无任何权限」的占位，说明该用户只有 `shop` 库的增改查。带 `*...` 的 41 位串是 `PASSWORD()` 哈希（`mysql_native_password`），可拿去撞口令；`IDENTIFIED BY PASSWORD` 形式的输出属于旧式语法，见文档。

```bash
# 普通用户查 mysql.user 会被拒（实测 1142）
mariadb -h <HOST> -P <PORT> -u app -p'<PASSWORD>' -e 'SELECT user,host,plugin FROM mysql.user;'
```

```text
ERROR 1142 (42000) at line 1: SELECT command denied to user 'app'@'localhost' for table `mysql`.`user`
```

## 失败输出与下一分支

- `ERROR 1045 (28000): Access denied for user ... (using password: YES)` → 口令错或该用户未从该来源主机授权；确认 `user@host` 是 `%` 还是 `127.0.0.1`。
- `ERROR 2003 (HY000): Can't connect to MySQL server on '<HOST>' (111)` → 端口未监听或被拒；先 [数据库指纹.md](数据库指纹.md) 确认端口。
- `ERROR 1044 (42000): Access denied ... to database '<db>'` → 已登录但对该库无权限；用 `SHOW GRANTS` 看实际授权范围。
- `ERROR 1130 (HY000): Host '<ip>' is not allowed to connect` → 来源主机不在 `user.host` 允许范围；常见于只授权了 `localhost`。
- `ERROR 2002 (HY000): Can't connect to local MySQL server through socket` → 忘了 `-h`，客户端走了 socket 而不是 TCP；补 `-h <HOST> -P <PORT>`。

## 对应检测观测

- MySQL 错误日志（`log_error`，靶场为 `/tmp/lab7/log/mysql.err`）记录认证失败与连接；可搜 `Access denied for user`。
- 明文口令在命令行里会出现在进程列表（`ps -ef`）与 shell history；取证时先查 `~/.mysql_history`、`~/.bash_history`。
- `mysql` 客户端连接建立后握手里的账号名在服务端 `general_log`（若开启）可见，但默认 `general_log=OFF`（`run3.txt:7-25`）。

## 来源与许可

- 命令来自 MariaDB 11.8.9 实测与 `mariadb --help`；MariaDB 服务端与客户端为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`（本地）。机制原文见 [数据库/Redis](../Redis/README.md) 与 [Web安全/安全测试方法](../../Web安全/安全测试方法/README.md)。
