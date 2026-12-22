# Redis 认证、ACL 与版本差异（R-DB-11）

- 适用系统与版本：Linux；实测 Redis 8.0.6，同时对比**无 `requirepass`**（`16379`）与**带 `requirepass`**（`16479`，临时实例）两种配置。Redis 6+ 才有 ACL。
- 前提：靶场两个实例 `127.0.0.1:16379`（无认证）和 `127.0.0.1:16479`（`requirepass lab_redis_pw`）。
- 占位符：`<HOST>`、`<PORT>`、`<PASSWORD>`、`<USER>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run2.txt` 第 247–279 行、第 497–517 行）。

## 无口令与有口令的对比

```bash
# 无认证实例：直接能 INFO
redis-cli -h 127.0.0.1 -p 16379 PING
# 有认证实例：不带口令
redis-cli -h 127.0.0.1 -p 16479 PING
# 带口令（-a 会打印不安全警告）
redis-cli -h 127.0.0.1 -p 16479 -a '<PASSWORD>' PING
# 错口令
redis-cli -h 127.0.0.1 -p 16479 -a wrongpw PING
# 交互式里用 AUTH 命令（避免把口令放命令行参数）
redis-cli -h 127.0.0.1 -p 16479 AUTH '<PASSWORD>'
```

实测（`run2.txt:497-516`）：

```text
-- no auth --
NOAUTH Authentication required.
-- with auth -a --
Warning: Using a password with '-a' or '-u' option on the command line interface may not be safe.
PONG
-- wrong auth --
Warning: Using a password with '-a' or '-u' option on the command line interface may not be safe.
AUTH failed: WRONGPASS invalid username-password pair or user is disabled.
NOAUTH Authentication required.
-- AUTH cmd --
OK
```

判读：`NOAUTH` 是「实例要求认证」的准确信号；`WRONGPASS` 是口令错。`-a`/`--pass` 的警告提示明文口令会进 `ps` 与 history——优先用 `AUTH` 命令、`REDISCLI_AUTH` 环境变量或交互输入。

## ACL 用户与权限（Redis 6+）

```bash
# 无认证实例上创建受限用户：只允许读/写 lab:* 键，只能 get/set
redis-cli -h <HOST> -p <PORT> ACL SETUSER labuser on '>labuserpw' '~lab:*' '+get' '+set'
# 用该用户执行：允许、越权键、越权命令、错口令
redis-cli -h <HOST> -p <PORT> --user labuser --pass labuserpw GET lab:test
redis-cli -h <HOST> -p <PORT> --user labuser --pass labuserpw SET lab:test hello
redis-cli -h <HOST> -p <PORT> --user labuser --pass labuserpw GET session:alice
redis-cli -h <HOST> -p <PORT> --user labuser --pass labuserpw CONFIG GET dir
redis-cli -h <HOST> -p <PORT> --user labuser --pass wrongpw PING
# 看用户定义（口令以 SHA256 呈现）与删除
redis-cli -h <HOST> -p <PORT> ACL GETUSER labuser
redis-cli -h <HOST> -p <PORT> ACL LIST
redis-cli -h <HOST> -p <PORT> ACL DELUSER labuser
```

实测（`run2.txt:247-279`）：`ACL SETUSER` 返回 `OK`；`SET lab:test hello` 返回 `OK`；`GET session:alice` 返回 `NOPERM No permissions to access a key`；`CONFIG GET dir` 返回 `NOPERM User labuser has no permissions to run the 'config|get' command`；错口令返回 `AUTH failed: WRONGPASS ...`；`ACL GETUSER labuser` 显示 `on`、`sanitize-payload`、`passwords 697a68e7...`（64 位 hex，实为对 `labuserpw` 的 SHA256）、`commands -@all +get +set`、`keys ~lab:*`；`ACL LIST` 一行式；`ACL DELUSER` 返回 `1`（删 1 个用户）。判读：ACL 把权限拆成「命令（`+get`）」「键模式（`~lab:*`）」「通道（`&*`）」三组；`ACL LIST` 的 `nopass` 表示无口令。

```bash
# 带口令实例上看默认用户的 ACL 形态
redis-cli -h 127.0.0.1 -p 16479 -a '<PASSWORD>' ACL WHOAMI
redis-cli -h 127.0.0.1 -p 16479 -a '<PASSWORD>' ACL LIST
```

实测（`run2.txt:511-513`）：`default`；`user default on sanitize-payload #1d6510eaf7bdef201cf3f555b73ad77d3bae179a9b09c9bba08a82cba6954300 ~* &* +@all`。判读：设了 `requirepass` 后默认用户从 `nopass` 变成 `#<sha256>`；`~* &* +@all` 仍全开。

## 版本差异与命令可用性

```bash
redis-cli -h <HOST> -p <PORT> INFO server | grep redis_version
redis-cli -h <HOST> -p <PORT> ACL WHOAMI   # 6.x 之前：ERR unknown command 'ACL'
redis-cli -h <HOST> -p <PORT> COMMAND INFO acl
```

- Redis 5 及更早：没有 `ACL`、`ACL LOG`、`--user`；只有 `requirepass` + `AUTH`（单口令）。`CONFIG SET dir` 可改（未受保护）。
- Redis 6：引入 ACL、`--user`、`ACL LOG`、`ACL SETUSER`；`CONFIG SET dir` 仍允许，是未授权写文件的主要路径。
- Redis 7+：`dir`/`dbfilename` 等成为 protected config，`MODULE LOAD` 受 `enable-module-command` 控制；`ACL` 完善。
- Redis 8：新增例如 `vectorset` 等内置模块（`MODULE LIST` 可见，`run1.txt:287`）。

## 失败输出与下一分支

- `NOAUTH Authentication required.` → 实例有口令；用 `-a` 或 `AUTH`。
- `AUTH failed: WRONGPASS ...` → 口令错或是 ACL 用户未启用（`off`）。
- `NOPERM No permissions to access a key` → 权限模型是把键也纳入权限的；换 `~*` 用户或找可写键。
- `NOPERM User ... has no permissions to run the 'config|get' command` → 命令级拒绝。
- `ERR unknown command 'ACL'` → 版本 < 6，只能用 `AUTH`。
- `(error) ERR Client sent AUTH, but no password is set` → 实例根本没设 `requirepass`，别用 `-a`。

## 对应检测观测

- Redis 6+ `ACL LOG` 记录认证失败与 `NOPERM` 拒绝（默认保留 128 条）；`INFO stats` 的 `total_connections_received` 可发现暴力尝试。
- 默认用户带 `nopass`、带 `requirepass` 但 `default` 仍 `+@all`、以及 `CONFIG GET protected-mode` 为 `no`，都是基线告警项。
- 命令行带 `-a`/`--pass` 会让口令出现在 `ps`、bash history、`~/.rediscli_history`；排查泄露时优先查这些位置。

## 来源与许可

- 命令来自 Redis 8.0.6 实测与 `redis-cli --help`、官方 ACL 文档；Redis 为 RSALv2/SSPLv1 双许可（8.x）。
- 原始输出在 `work/redteam/lab-20261227/raw/run2.txt`（本地）。
