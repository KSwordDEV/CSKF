# Redis 键操作与危险命令（R-DB-10）

- 服务：Redis ｜ 端口：6379/tcp（自定义 `<PORT>`） ｜ 动作：键读写与类型判断、Lua 脚本、模块加载与写文件配置核查 ｜ 工具：`redis-cli` ｜ 适用系统与版本：Redis 6.x–8.x（7+ 起 `dir`/`dbfilename` 为 protected config） ｜ 前提：已能连上 Redis（无认证或已知口令）；写操作视实例配置 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<KEY>`、`<PATH>`、`<FILE>` ｜ 证据状态：靶场实测

## 读键与类型

`redis-cli -h <TARGET_IP> -p <PORT> SCAN 0 COUNT 100`
条件：需要遍历键空间时使用；`SCAN` 是游标式迭代，生产比 `KEYS` 安全。
作用：从游标 0 开始取一批键，`COUNT 100` 只是每轮提示数量；返回下一游标与键列表，游标回 0 表示遍历结束。
`redis-cli -h <TARGET_IP> -p <PORT> KEYS '*'`
条件：键少或授权测试时使用；会阻塞单线程，生产慎用。
作用：一次返回匹配 `*` 的全部键名。
`redis-cli -h <TARGET_IP> -p <PORT> TYPE <KEY>`
条件：取值前先确认键的数据类型。
作用：返回 `string`、`hash`、`list`、`set`、`zset` 等类型。
`redis-cli -h <TARGET_IP> -p <PORT> GET <KEY>`
条件：键为字符串类型时取值。
作用：返回字符串值；对非字符串键返回 `WRONGTYPE ...`。
`redis-cli -h <TARGET_IP> -p <PORT> HGETALL <KEY>`
条件：键为哈希类型时取全部字段。
作用：按 field、value 交替输出哈希所有字段。

判读：会话令牌、配置项是最常见的敏感键命名；哈希键用 `HGETALL`，字符串用 `GET`，列表/集合用 `LRANGE`/`SMEMBERS`。

## 执行脚本与模块

`redis-cli -h <TARGET_IP> -p <PORT> EVAL "redis.call('SET', KEYS[1], ARGV[1]) return redis.call('GET', KEYS[1])" 1 app:eval 1`
条件：授权测试中验证服务端是否允许 Lua 脚本（`EVAL`）。
作用：`EVAL <脚本> <KEYS 个数> <KEYS...> <ARGV...>`；脚本内用 `redis.call` 调 Redis 命令，`KEYS[1]=app:eval`、`ARGV[1]=1`，写入后立即读回。
`redis-cli -h <TARGET_IP> -p <PORT> MODULE LOAD <PATH>`
条件：验证模块加载是否被允许时使用；`<PATH>` 为服务器上已存在或将要上传的 `.so` 路径。
作用：`MODULE LOAD` 加载动态库；默认被拒，返回 `ERR MODULE command not allowed. If the enable-module-command option is set to "local", you can run it from a local connection, otherwise you need to set this option in the configuration file, and then restart the server.`
`redis-cli -h <TARGET_IP> -p <PORT> COMMAND INFO eval config module`
条件：动手前判断危险命令的 flags 与可用性。
作用：返回各命令的 arity 与 flags；`config|set`、`config|rewrite`、`module|load` 带 `admin`/`@admin`/`@dangerous`，`eval` 带 `@slow`/`@scripting`。

判读：**危险命令能不能用，先看 `COMMAND INFO` 的 flags 和 `CONFIG GET enable-module-command`**；`enable-module-command` 未开时模块加载被拒。

## 写文件前必查的配置

`redis-cli -h <TARGET_IP> -p <PORT> CONFIG SET dir <PATH>`
条件：验证能否改持久化目录；写文件（持久化/模块落盘）依赖它，Redis 7+ 默认受保护。
作用：`CONFIG SET dir` 修改 RDB/AOF 落盘目录；被保护时返回 `ERR CONFIG SET failed (possibly related to argument 'dir') - can't set protected config`。
`redis-cli -h <TARGET_IP> -p <PORT> CONFIG SET dbfilename <FILE>`
条件：验证能否改 RDB 文件名；同样受 protected config 保护。
作用：修改快照文件名；被拒时返回 `ERR CONFIG SET failed (possibly related to argument 'dbfilename') - can't set protected config`。
`redis-cli -h <TARGET_IP> -p <PORT> SAVE`
条件：需要立即触发一次 RDB 落盘、观察 `dir` 下是否写出文件时使用。
作用：同步把当前数据写入 `dir`/`dbfilename` 指定的 RDB 文件，成功返回 `OK`。
`redis-cli -h <TARGET_IP> -p <PORT> CONFIG GET save`
条件：查看当前自动快照策略。
作用：返回 `save` 配置，默认形如 `3600 1 300 100 60 10000`（时间与变更次数阈值）。

判读：Redis 7+ 把 `dir`、`dbfilename` 等设为 **protected config**，普通 `CONFIG SET` 修改被拒（需启动参数或 `CONFIG REWRITE` 搭配）。若 `dir` 不可改，写 crontab/authorized_keys 的经典路径就走不通，只能接受「在 `dir` 里落一个 `.rdb`」这种有限写入。

## 诊断类命令（信息收集）

`redis-cli -h <TARGET_IP> -p <PORT> SLOWLOG GET 3`
条件：查看最近三慢命令；空结果表示没有命中慢日志的记录。
作用：`SLOWLOG GET` 返回慢查询条目，`3` 为条数上限。
`redis-cli -h <TARGET_IP> -p <PORT> CLIENT LIST | head -3`
条件：查看当前客户端连接（来源地址、命令、用户）。
作用：`CLIENT LIST` 每行一个连接，含 `addr`、`cmd`、`user` 等字段；`head -3` 只看前几行。
`redis-cli -h <TARGET_IP> -p <PORT> LASTSAVE`
条件：需要看最近一次成功保存 RDB 的时间戳。
作用：返回 Unix 时间戳。
`redis-cli -h <TARGET_IP> -p <PORT> DEBUG`
条件：验证 `DEBUG` 是否可用；Redis 8 已受限，不能随便用。
作用：无参调用返回 `ERR wrong number of arguments for 'debug' command`。

## 失败输出与下一分支

- `ERR CONFIG SET failed ... can't set protected config` → 目标配置受保护；试 `CONFIG REWRITE`（需可写配置文件），或看启动参数里是否已给该项（用 `CONFIG GET` 确认）。
- `ERR MODULE command not allowed ...` → 未启用 `enable-module-command`；查 `CONFIG GET enable-module-command`；值若为 `local` 则仅本地连接可执行。
- `ERR unknown command 'OTHER'` → 命令不存在或拼写错；用 `COMMAND`/`COMMAND INFO` 确认。
- `NOPERM ... has no permissions to run the '...' command` → ACL 用户缺命令权限；见 [Redis认证.md](Redis认证.md) 的 `ACL SETUSER`。
- `WRONGTYPE Operation against a key holding the wrong kind of value` → 对哈希键用了 `GET`；先 `TYPE` 再选 `GET`/`HGETALL`/`LRANGE`。

## 对应检测观测

- Redis 6+ 的 `ACL LOG`、`MONITOR` 可看到实际执行的 `CONFIG SET`/`EVAL`/`MODULE` 命令；服务端默认不落盘命令日志，需要 `SLOWLOG` 或外部抓包。
- 未授权写入 `authorized_keys`/cron 的经典路径依赖可改 `dir`+`dbfilename`；在 protected config 下被挡，但旧版本仍可能成功——检测要覆盖版本与配置两类。
- 写出的 `dump.rdb` 是二进制，文件完整性监控应关注 Redis 数据目录下新出现的文件。

## 来源与许可

- 命令来自 Redis 8.0.x 实测与官方文档；Redis 为 RSALv2/SSPLv1 双许可（8.x）。
