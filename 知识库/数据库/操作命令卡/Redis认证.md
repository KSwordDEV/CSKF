# Redis 认证、ACL 与版本差异（R-DB-11）

- 服务：Redis ｜ 端口：6379/tcp（自定义 `<PORT>`） ｜ 动作：无口令/有口令认证对比、ACL 用户管理与权限验证、版本差异核对 ｜ 工具：`redis-cli` ｜ 适用系统与版本：Redis 6.x–8.x（ACL 自 6.0 起，8.x 新增内置模块） ｜ 前提：目标端口可达；实例可能设置了 `requirepass` 或 ACL 用户 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PASS>`、`<ACL_USER>` ｜ 证据状态：靶场实测

## 无口令与有口令的对比

`redis-cli -h <TARGET_IP> -p <PORT> PING`
条件：对无认证实例（未设 `requirepass`）直接探活。
作用：`PING` 正常返回 `PONG`；若实例要求认证则返回 `NOAUTH Authentication required.`。
`redis-cli -h <TARGET_IP> -p <PORT> -a '<PASS>' PING`
条件：实例已设 `requirepass` 且已知口令时使用。
作用：`-a` 在命令行携带口令认证后执行 `PING`；会打印不安全警告，口令可能进入 `ps` 与 history。
`redis-cli -h <TARGET_IP> -p <PORT> -a wrongpw PING`
条件：验证错误口令的报错形态时使用。
作用：`-a wrongpw` 故意给错口令，返回 `AUTH failed: WRONGPASS invalid username-password pair or user is disabled.`，随后 `NOAUTH Authentication required.`。
`redis-cli -h <TARGET_IP> -p <PORT> AUTH '<PASS>'`
条件：想避免把口令放进 `ps`/history 时使用，在交互式里先认证。
作用：`AUTH` 命令以口令认证当前连接，成功返回 `OK`。

判读：`NOAUTH` 是「实例要求认证」的准确信号；`WRONGPASS` 是口令错。`-a`/`--pass` 的警告提示明文口令会进 `ps` 与 history——优先用 `AUTH` 命令、`REDISCLI_AUTH` 环境变量或交互输入。

## ACL 用户与权限（Redis 6+）

`redis-cli -h <TARGET_IP> -p <PORT> ACL SETUSER <ACL_USER> on '><PASS>' '~app:*' '+get' '+set'`
条件：需要 `ACL` 命令权限（默认用户或管理员），在授权测试中创建一个受限用户。
作用：`ACL SETUSER` 新建/修改用户：`on` 启用、`'><PASS>'` 设置口令、`'~app:*'` 限定可访问键模式、`'+get' '+set'` 只授予这两个命令；成功返回 `OK`。
`redis-cli -h <TARGET_IP> -p <PORT> --user <ACL_USER> --pass '<PASS>' SET app:test hello`
条件：以新建的受限用户执行其被允许的写入命令。
作用：`--user`/`--pass` 以 ACL 用户认证，`SET` 写允许模式内的键，返回 `OK`。
`redis-cli -h <TARGET_IP> -p <PORT> --user <ACL_USER> --pass '<PASS>' GET app:test`
条件：读取权限模式内的键。
作用：`GET` 返回刚写入的值。
`redis-cli -h <TARGET_IP> -p <PORT> --user <ACL_USER> --pass '<PASS>' GET session:alice`
条件：验证键模式限制——访问 `~app:*` 之外的键应被拒。
作用：返回 `NOPERM No permissions to access a key`，说明权限模型把键也纳入控制。
`redis-cli -h <TARGET_IP> -p <PORT> --user <ACL_USER> --pass '<PASS>' CONFIG GET dir`
条件：验证命令级限制——未授予 `config|get` 时应被拒。
作用：返回 `NOPERM User ... has no permissions to run the 'config|get' command`，说明 ACL 按命令（含子命令）粒度拒绝。
`redis-cli -h <TARGET_IP> -p <PORT> --user <ACL_USER> --pass wrongpw PING`
条件：验证 ACL 用户错口令的返回。
作用：返回 `AUTH failed: WRONGPASS ...`。
`redis-cli -h <TARGET_IP> -p <PORT> ACL GETUSER <ACL_USER>`
条件：需要查看某用户的完整 ACL 定义时使用。
作用：输出 `on`、`sanitize-payload`、`passwords`（口令的 SHA256 十六进制，64 位）、`commands`（如 `-@all +get +set`）、`keys`（如 `~app:*`）等字段。
`redis-cli -h <TARGET_IP> -p <PORT> ACL LIST`
条件：需要一行式查看全部 ACL 用户时使用。
作用：每个用户输出一行规则；`nopass` 表示无口令。
`redis-cli -h <TARGET_IP> -p <PORT> ACL DELUSER <ACL_USER>`
条件：清理测试用户时使用。
作用：删除该 ACL 用户，返回删除的用户个数（如 `1`）。

判读：ACL 把权限拆成「命令（`+get`）」「键模式（`~app:*`）」「通道（`&*`）」三组；`ACL LIST` 中默认用户带 `nopass` 表示无口令。

## 带口令实例上的默认用户

`redis-cli -h <TARGET_IP> -p <PORT> -a '<PASS>' ACL WHOAMI`
条件：带口令实例认证后确认当前用户名。
作用：返回当前认证用户，未指定用户时为 `default`。
`redis-cli -h <TARGET_IP> -p <PORT> -a '<PASS>' ACL LIST`
条件：查看设了 `requirepass` 后默认用户的 ACL 形态。
作用：输出形如 `user default on sanitize-payload #<口令哈希> ~* &* +@all`。

判读：设了 `requirepass` 后默认用户从 `nopass` 变成 `#<口令哈希>`；`~* &* +@all` 仍为全开，单一口令并不等于权限收紧。

## 版本差异与命令可用性

`redis-cli -h <TARGET_IP> -p <PORT> INFO server | grep redis_version`
条件：需要先确认服务端大版本时使用。
作用：`INFO server` 取服务端信息，`grep redis_version` 只留版本行。
`redis-cli -h <TARGET_IP> -p <PORT> ACL WHOAMI`
条件：在低版本上验证 `ACL` 是否可用。
作用：Redis 6 之前返回 `ERR unknown command 'ACL'`。
`redis-cli -h <TARGET_IP> -p <PORT> COMMAND INFO acl`
条件：需要确认某命令是否存在及标志位时使用。
作用：返回命令的 arity 与 flags；命令不存在时返回空。

- Redis 5 及更早：没有 `ACL`、`ACL LOG`、`--user`；只有 `requirepass` + `AUTH`（单口令）。`CONFIG SET dir` 可改（未受保护）。
- Redis 6：引入 ACL、`--user`、`ACL LOG`、`ACL SETUSER`；`CONFIG SET dir` 仍允许，是未授权写文件的主要路径。
- Redis 7+：`dir`/`dbfilename` 等成为 protected config，`MODULE LOAD` 受 `enable-module-command` 控制，`ACL` 更完善。
- Redis 8：新增 `vectorset` 等内置模块（`MODULE LIST` 可见）。

## 预期输出与失败分支

- `NOAUTH Authentication required.` → 实例有口令；用 `-a` 或 `AUTH`。
- `AUTH failed: WRONGPASS ...` → 口令错或是 ACL 用户未启用（`off`）。
- `NOPERM No permissions to access a key` → 权限模型把键纳入控制；换 `~*` 用户或找可写键。
- `NOPERM User ... has no permissions to run the 'config|get' command` → 命令级拒绝。
- `ERR unknown command 'ACL'` → 版本低于 6，只能用 `AUTH`。
- `(error) ERR Client sent AUTH, but no password is set` → 实例根本没设 `requirepass`，别用 `-a`。

## 对应检测观测

- Redis 6+ 的 `ACL LOG` 记录认证失败与 `NOPERM` 拒绝（默认保留 128 条）；`INFO stats` 的 `total_connections_received` 可发现暴力尝试。
- 默认用户带 `nopass`、带 `requirepass` 但 `default` 仍 `+@all`、`CONFIG GET protected-mode` 为 `no`，都是基线告警项。
- 命令行带 `-a`/`--pass` 会让口令出现在 `ps`、bash history、`~/.rediscli_history`；排查泄露时优先查这些位置。

## 来源与许可

- 命令来自 Redis 8.0.x 实测与 `redis-cli --help`、官方 ACL 文档；Redis 为 RSALv2/SSPLv1 双许可（8.x）。
