# Redis 连接与探查（R-DB-09）

- 适用系统与版本：Linux；实测 Redis 8.0.6、`redis-cli` 8.0.6（Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。Redis 6/7 的命令集兼容。
- 前提：可达的 Redis 端口（本靶场 `127.0.0.1:16379`，`protected-mode no`，无 `requirepass`）。
- 占位符：`<HOST>`、`<PORT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 229–298 行；`raw/run2.txt` 第 247–279 行）。

## 连接与探活

```bash
# 客户端版本、服务端版本
redis-cli --version
# -h 主机 -p 端口；不写 -h 默认连 127.0.0.1:6379
redis-cli -h <HOST> -p <PORT> PING
# 一次执行一条命令，避免进交互式
redis-cli -h <HOST> -p <PORT> INFO server | head -15
```

实测（`run1.txt:229-257`）：`redis-cli 8.0.6`；`PING` 返回 `PONG`；`INFO server` 关键行：

```text
redis_version:8.0.6
redis_mode:standalone
os:Linux 6.18.33.2-microsoft-standard-WSL2 x86_64
multiplexing_api:epoll
process_id:213890
run_id:ff1dd28bc52b72ad3cd82faaa5c51d19babd4564
tcp_port:16379
```

判读：能拿到 `INFO` 即**未授权访问**（没配置 `requirepass` 也没绑定 `protected-mode`）。`run_id` 每次重启会变，不能当稳定指纹；`tcp_port`/`redis_version` 直接给出端口和版本。

## 配置与键空间

```bash
# 关键配置项：目录、持久化文件名、内存、保护模式、绑定地址、口令
redis-cli -h <HOST> -p <PORT> CONFIG GET dir
redis-cli -h <HOST> -p <PORT> CONFIG GET dbfilename
redis-cli -h <HOST> -p <PORT> CONFIG GET protected-mode bind maxmemory requirepass
# 键数量与键列表（注意 KEYS 会阻塞，生产慎用；短时为靶场可接受）
redis-cli -h <HOST> -p <PORT> DBSIZE
redis-cli -h <HOST> -p <PORT> KEYS '*'
```

实测（`run1.txt:259-283`）：`dir=/tmp/lab7/redis`、`dbfilename=dump.rdb`、`maxmemory=0`、`protected-mode=no`、`bind=127.0.0.1`、`requirepass` 为空；`db0:keys=2,expires=0,avg_ttl=0`；`DBSIZE` 为 `2`；`KEYS *` 列出 `session:alice`、`config:app`。判读：`protected-mode no` + `requirepass` 为空 = 无认证，任何能连到端口的人都能读写。`CONFIG GET` 在 Redis 7+ 仍然可用，但 `CONFIG SET` 对某些受保护项（`dir`/`dbfilename`）默认被拒（见 [Redis危险命令.md](Redis危险命令.md)）。

## ACL 与模块

```bash
# 当前用户、完整 ACL、已加载模块、总命令数
redis-cli -h <HOST> -p <PORT> ACL WHOAMI
redis-cli -h <HOST> -p <PORT> ACL LIST
redis-cli -h <HOST> -p <PORT> MODULE LIST
redis-cli -h <HOST> -p <PORT> COMMAND COUNT
```

实测（`run1.txt:285-297`、`run2.txt:276-279`）：`ACL WHOAMI` 返回 `default`；`ACL LIST` 为 `user default on nopass sanitize-payload ~* &* +@all`（无口令、全键、全通道、全命令）；`MODULE LIST` 只有内置 `vectorset`（Redis 8 的向量集模块，`ver=1`）；`COMMAND COUNT` 为 `265`。判读：`nopass` 是未授权的最直接标志；`+@all` 说明默认用户什么权限都有。`COMMAND COUNT` 随版本变化（Redis 7 约 240+，8 约 265），可作为粗略版本侧写。

## 失败输出与下一分支

- `NOAUTH Authentication required.` → 设了 `requirepass`；走 [Redis认证.md](Redis认证.md)。
- `Could not connect to Redis at <host>:<port>: Connection refused` → 端口未监听（看 `redis.conf` 的 `bind`/`port`）。
- `(error) NOPERM User ... has no permissions to run the 'info' command` → 已连上但当前 ACL 用户受限；换默认用户或找别的入口。
- `(error) NOAUTH ...` 同时 `INFO` 不可用 → 可能是 CLIENT 认证失败后被拒；确认口令。
- `(error) ERR unknown command 'CONFIG'` → `rename-command` 禁用了该命令（Redis 6 前常见）；尝试 `INFO`/`KEYS` 是否也被重命名。

## 对应检测观测

- Redis 服务端日志（靶场 `/tmp/lab7/log/redis.log`）在启动时打印 `Running mode=standalone, port=...`、`Ready to accept connections`（`run3.txt:84-88`），但不记录每条命令；命令级审计需 `redis-cli MONITOR`（当事连接）或 ACL LOG（Redis 6+ 失败命令记录）。
- 大量 `KEYS *`/`CONFIG GET`/`INFO` 属于扫描特征；`INFO` 里的 `total_connections_received` 可用作连接量基线（`run3.txt:102` 实测 50）。

## 来源与许可

- 命令来自 Redis 8.0.6 实测与 `redis-cli --help`；Redis 为 RSALv2/SSPLv1 双许可（8.x），说明见官方仓库。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`、`raw/run2.txt`、`raw/run3.txt`（本地）。机制原文见 [Redis/](../Redis/README.md)。
