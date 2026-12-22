# Redis 键操作与危险命令（R-DB-10）

- 适用系统与版本：Linux；实测 Redis 8.0.6（Kali GNU/Linux Rolling 2026.3，WSL2）。Redis 6/7 行为相近。
- 前提：已能连上 Redis（靶场无认证实例 `127.0.0.1:16379`）。
- 占位符：`<HOST>`、`<PORT>`、`<KEY>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 274–298 行；`raw/run2.txt` 第 280–496 行）。

## 读键与类型

```bash
# 键空间遍历（SCAN 是游标式，生产更安全；KEYS * 简单粗暴会阻塞）
redis-cli -h <HOST> -p <PORT> SCAN 0 COUNT 100
redis-cli -h <HOST> -p <PORT> KEYS '*'
# 类型与取值
redis-cli -h <HOST> -p <PORT> TYPE <KEY>
redis-cli -h <HOST> -p <PORT> GET <KEY>
redis-cli -h <HOST> -p <PORT> HGETALL <KEY>
```

实测（`run1.txt:274-283`）：`SCAN 0` 首轮返回 `0`（游标归零）+ `session:alice`、`config:app`；`TYPE session:alice=string`、`GET session:alice=token-lab-0001`；`TYPE config:app=hash`、`HGETALL config:app` 输出 `db_host 127.0.0.1`。判读：会话令牌、配置项是最常见的敏感键命名；哈希键用 `HGETALL`，字符串用 `GET`，列表/集合用 `LRANGE`/`SMEMBERS`。

## 执行脚本与模块

```bash
# EVAL 内嵌 Lua，可读/写键、调命令；靶场允许
redis-cli -h <HOST> -p <PORT> EVAL "redis.call('SET', KEYS[1], ARGV[1]) return redis.call('GET', KEYS[1])" 1 lab:eval 1
# 模块加载（默认禁用，见下）
redis-cli -h <HOST> -p <PORT> MODULE LOAD /tmp/nonexist.so
# 查某命令的 flags（能看出是否 @admin/@dangerous）
redis-cli -h <HOST> -p <PORT> COMMAND INFO eval config module
```

实测（`run1.txt:285-297`、`run2.txt:280-300`）：`EVAL ... 1 lab:eval 1` 返回 `OK`；`MODULE LOAD /tmp/lab7/nonexist.so` 返回

```text
ERR MODULE command not allowed. If the enable-module-command option is set to "local", you can run it from a local connection, otherwise you need to set this option in the configuration file, and then restart the server.
```

`COMMAND INFO` 显示 `config|set`、`config|rewrite`、`module|load` 均带 `admin`、`@admin`、`@dangerous` 标志；`eval` 带 `@slow @scripting`。判读：**危险命令能不能用，先看 `COMMAND INFO` 的 flags 和 `CONFIG GET enable-module-command`**。本靶场 `enable-module-command` 未开，模块加载被拒。

## 写文件前必查的配置

```bash
# 写文件（持久化/模块落盘）依赖这两个；Redis 8 默认受保护
redis-cli -h <HOST> -p <PORT> CONFIG SET dir /tmp/lab7/redis
redis-cli -h <HOST> -p <PORT> CONFIG SET dbfilename lab7.rdb
# 允许的话可以配合写 crontab/authorized_keys 之类；本靶场实测被拒，见输出
redis-cli -h <HOST> -p <PORT> SAVE
redis-cli -h <HOST> -p <PORT> CONFIG GET save
```

实测（`run2.txt:280-300`）：

```text
ERR CONFIG SET failed (possibly related to argument 'dir') - can't set protected config
ERR CONFIG SET failed (possibly related to argument 'dbfilename') - can't set protected config
OK
... dump.rdb 191 bytes ...
save -> 3600 1 300 100 60 10000
```

判读：Redis 7+ 把 `dir`、`dbfilename` 等设为**protected config**，普通 `CONFIG SET` 修改被拒（需启动参数或 `CONFIG REWRITE` 搭配）。靶场实测 `SAVE` 成功（`OK`）并在 `dir` 下写出 `dump.rdb`；若 `dir` 不可改，写 crontab/ssh 的路径就走不通，只能接受「在 `dir` 里落一个 `.rdb`」这种有限写入。`CONFIG GET save` 显示默认持久化快照策略。

## 诊断类命令（信息收集）

```bash
redis-cli -h <HOST> -p <PORT> SLOWLOG GET 3
redis-cli -h <HOST> -p <PORT> CLIENT LIST | head -3
redis-cli -h <HOST> -p <PORT> LASTSAVE
redis-cli -h <HOST> -p <PORT> DEBUG
```

实测（`run2.txt:290-300`）：`SLOWLOG GET 3` 为空（无慢命令）；`CLIENT LIST` 输出一行含 `addr=127.0.0.1:34548 ... cmd=client|list user=default`；`LASTSAVE` 返回时间戳 `1797898049`；`DEBUG` 无参返回 `ERR wrong number of arguments for 'debug' command`；`DEBUG` 已在 Redis 8 受限，不能随便用。

## 失败输出与下一分支

- `ERR CONFIG SET failed ... can't set protected config` → 目标配置受保护；试 `CONFIG REWRITE`（需可写配置文件），或在启动参数里已给的项（用 `CONFIG GET` 确认）。
- `ERR MODULE command not allowed ...` → 未启用 `enable-module-command`；查 `CONFIG GET enable-module-command`；若是 `local` 仅本地连可执行。
- `ERR unknown command 'OTHER'` → 命令不存在或拼写错；用 `COMMAND`/`COMMAND INFO` 确认。
- `NOPERM ... has no permissions to run the '...' command` → ACL 用户缺命令权限；见 [Redis认证.md](Redis认证.md) 的 `ACL SETUSER`。
- `WRONGTYPE Operation against a key holding the wrong kind of value` → 对哈希键用了 `GET`；先 `TYPE` 再选 `GET`/`HGETALL`/`LRANGE`。

## 对应检测观测

- Redis 6+ 的 `ACL LOG`、`MONITOR` 可看到实际执行的 `CONFIG SET`/`EVAL`/`MODULE` 命令；服务端默认不落盘命令日志，需要开 `SLOWLOG` 或外部抓包。
- 未授权写入 `authorized_keys`/cron 的经典路径依赖可改 `dir`+`dbfilename`；在本靶场这种 protected config 配置下被挡，但旧版本仍可能成功——检测要覆盖版本与配置两类。
- 写出的 `dump.rdb` 是二进制，文件完整性监控应关注 Redis 数据目录下新出现的文件。

## 来源与许可

- 命令来自 Redis 8.0.6 实测与官方文档；Redis 为 RSALv2/SSPLv1 双许可（8.x）。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`、`raw/run2.txt`（本地）。
