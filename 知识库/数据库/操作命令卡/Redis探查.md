# Redis 连接与探查（R-DB-09）

- 服务：Redis ｜ 端口：6379/tcp（自定义 `<PORT>`） ｜ 动作：连接探活、配置与键空间查看、ACL 与模块信息收集 ｜ 工具：`redis-cli` ｜ 适用系统与版本：Redis 6.x–8.x（`redis-cli` 8.x） ｜ 前提：目标端口可达；实例无认证或已知口令 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 连接与探活

`redis-cli --version`
条件：开始前确认本地客户端版本。
作用：打印 `redis-cli` 版本后退出。
`redis-cli -h <TARGET_IP> -p <PORT> PING`
条件：端口可达，先做最简单的连通与认证探活。
作用：`-h` 主机、`-p` 端口（不写 `-h` 默认连本地 6379）；返回 `PONG` 说明可无认证访问，返回 `NOAUTH` 说明需要口令。
`redis-cli -h <TARGET_IP> -p <PORT> INFO server | head -15`
条件：需要确认版本、运行模式与监听端口时使用。
作用：`INFO server` 取服务端段信息（`redis_version`、`redis_mode`、`tcp_port` 等），`head -15` 只看开头。

判读：能无条件拿到 `INFO` 即**未授权访问**（未配置 `requirepass` 也未靠 `protected-mode` 限制）。`run_id` 每次重启会变，不能当稳定指纹；`tcp_port`/`redis_version` 直接给出端口和版本。

## 配置与键空间

`redis-cli -h <TARGET_IP> -p <PORT> CONFIG GET dir`
条件：已确认可访问，查看持久化文件落盘目录（写文件路径判断的关键项）。
作用：`CONFIG GET` 读取配置项当前值，`dir` 是 RDB/AOF 与相对路径的基准目录。
`redis-cli -h <TARGET_IP> -p <PORT> CONFIG GET dbfilename`
条件：查看 RDB 快照文件名。
作用：返回 `dbfilename` 当前值（默认 `dump.rdb`）。
`redis-cli -h <TARGET_IP> -p <PORT> CONFIG GET protected-mode bind maxmemory requirepass`
条件：一次核对保护模式、绑定地址、内存上限与口令是否设置。
作用：`CONFIG GET` 支持多参数，返回各配置项当前值；`requirepass` 为空表示无口令。
`redis-cli -h <TARGET_IP> -p <PORT> DBSIZE`
条件：需要快速知道当前库键数量时使用。
作用：返回当前数据库的键数量。
`redis-cli -h <TARGET_IP> -p <PORT> KEYS '*'`
条件：键数量少或授权测试时使用；`KEYS` 会阻塞单线程，生产慎用。
作用：`KEYS '*'` 返回全部键名，适合快速发现会话、配置类命名。

判读：`protected-mode no` + `requirepass` 为空 = 无认证，任何能连到端口的人都能读写。`CONFIG GET` 在 Redis 7+ 仍可用，但 `CONFIG SET` 对 `dir`/`dbfilename` 等受保护项默认被拒（见 [Redis危险命令.md](Redis危险命令.md)）。

## ACL 与模块

`redis-cli -h <TARGET_IP> -p <PORT> ACL WHOAMI`
条件：Redis 6+ 下确认当前认证用户。
作用：返回当前用户名，未认证/默认用户时为 `default`。
`redis-cli -h <TARGET_IP> -p <PORT> ACL LIST`
条件：查看所有用户的 ACL 规则。
作用：每个用户输出一行，如 `user default on nopass sanitize-payload ~* &* +@all`；`nopass` 是无口令的直接标志。
`redis-cli -h <TARGET_IP> -p <PORT> MODULE LIST`
条件：Redis 4+ 下查看已加载模块。
作用：返回已加载模块名与版本；Redis 8 默认含内置 `vectorset`（`ver=1`）。
`redis-cli -h <TARGET_IP> -p <PORT> COMMAND COUNT`
条件：需要粗略判断版本或命令面大小时使用。
作用：返回服务端命令总数，随版本变化（Redis 7 约 240+，Redis 8 约 265），可作粗略版本侧写。

## 预期输出与失败分支

- `NOAUTH Authentication required.` → 设了 `requirepass`；走 [Redis认证.md](Redis认证.md)。
- `Could not connect to Redis at <TARGET_IP>:<PORT>: Connection refused` → 端口未监听（看 `redis.conf` 的 `bind`/`port`）。
- `(error) NOPERM User ... has no permissions to run the 'info' command` → 已连上但当前 ACL 用户受限；换默认用户或找别的入口。
- `(error) NOAUTH ...` 且 `INFO` 不可用 → 连接需要认证；确认口令。
- `(error) ERR unknown command 'CONFIG'` → `rename-command` 禁用了该命令（Redis 6 前常见）；尝试 `INFO`/`KEYS` 是否也被重命名。

## 对应检测观测

- Redis 服务端日志在启动时打印 `Running mode=standalone, port=...`、`Ready to accept connections`，但不记录每条命令；命令级审计需 `redis-cli MONITOR`（当事连接）或 `ACL LOG`（Redis 6+ 失败命令记录）。
- 大量 `KEYS *`/`CONFIG GET`/`INFO` 属于扫描特征；`INFO` 里的 `total_connections_received` 可用作连接量基线。

## 来源与许可

- 命令来自 Redis 8.0.x 实测与 `redis-cli --help`；Redis 为 RSALv2/SSPLv1 双许可（8.x），说明见官方仓库。
- 机制原文见 [Redis/](../Redis/README.md)。
