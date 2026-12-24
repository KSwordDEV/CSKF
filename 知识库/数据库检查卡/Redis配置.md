# Redis 安全配置检查

核对 Redis 监听绑定地址（`bind`）、`protected-mode`、默认用户与 `requirepass`、ACL 用户权限与键空间范围、危险命令重命名/禁用情况、持久化目录与配置文件权限，以及近期 ACL 拒绝日志。以只读命令为主，不改配置、不重置 ACL 日志。

适用系统与版本：Redis 6.0–7.4（ACL 自 6.0 起引入；`ACL DRYRUN` 自 Redis 7.0 起提供；Linux 包安装/源码实例与 Valkey 7.x 部分命令兼容，Valkey 差异需单独核对） ｜ 权限与前提：客户端网络可达或本机 Unix 套接字访问；`ACL LIST`/`ACL GETUSER`/`ACL LOG`/`CONFIG GET` 默认仅允许管理员/高权限用户，普通 ACL 用户若未授予对应命令权限会返回 `NOPERM` ｜ 完整命令：`redis-cli` 执行 `PING`（无认证探测）、`CONFIG GET`、`ACL GETUSER`、`ACL LIST`、`ACL DRYRUN`、`ACL LOG`、`COMMAND INFO`、`INFO server`、`SLOWLOG GET`，配合 `ss -lntp` 与 `stat` ｜ 预期输出或字段样例：`protected-mode` 为 `yes`，非回环监听时 `requirepass`/ACL 已开启且 `default` 用户无 `nopass`，`bind` 不含无保护的 `0.0.0.0` ｜ 失败或空结果判据：无认证执行 `PING` 直接返回 `PONG` 且 `bind` 对外监听即为匿名可写面；`NOPERM` 说明当前账号权限不足以审计全部配置，不能当作配置正常 ｜ 对应事件与日志字段：`<LOG_PATH>`（`logfile` 或 systemd journald）中 `Possible SECURITY ATTACK detected`、受保护模式拒绝；Redis 内存 ACL 日志 `ACL LOG` 字段 `reason`、`object`、`username`、`context`、`client-info`、`count`、`age`；syslog/Windows 事件 `<EVENT_ID>` 按目标环境核对 ｜ 来源与许可：Redis 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Redis 6.0+：引入 ACL（`ACL LIST`、`ACL GETUSER`、`ACL LOG`）。`requirepass` 在 6.0+ 实质是默认用户 `default` 的口令别名，但仍可通过 `CONFIG GET requirepass` 检查是否为空。
- Redis 7.0+：支持 `ACL DRYRUN <user> <command> [arg ...]` 只读预检某用户对某命令/键是否有权限；支持 `ACL GETUSER` 返回键权限中的 `&` Pub/Sub 通道模式；7.0 起 `ACL LOG` 字段包含 `client-info`。
- 版本限制：`rename-command` 不是标准 `CONFIG GET` 可返回的配置项（`CONFIG GET rename-command` 通常返回空数组），必须通过 `COMMAND INFO <CMD>` 或磁盘配置文件文本核对；本卡按此口径写。

## 权限与前提

- 只读边界：只执行 `PING`、`INFO`、`CONFIG GET`、`ACL WHOAMI/LIST/GETUSER/LOG/DRYRUN`、`COMMAND INFO`、`SLOWLOG GET` 等查询。严禁在检查中执行 `ACL LOG RESET`、`CONFIG SET`、`FLUSHALL`、`DEBUG` 或 `MODULE LOAD`。
- 口令传递安全：优先在交互终端临时设置 `REDISCLI_AUTH` 环境变量或使用无口令客户端测试；避免把真实口令直接拼进命令行 `-a`（`redis-cli` 会警告口令出现在 argv 中，且可能被 `ps` 与其他本机用户看到）。记录输出时给 `requirepass`、证书私钥路径以外的敏感值打码，本卡示例不展示任何真实口令哈希。
- 占位符：`<TARGET_IP>`（目标 Redis 地址，示例 `192.0.2.20`）、`<REDIS_PORT>`（默认 `6379`）、`<REDIS_SOCK>`（Unix 套接字路径，如 `/run/redis/redis-server.sock`）、`<USER>`（ACL 用户名，如 `default` 或应用账号名）、`<PASS>`（口令占位符）、`<REDIS_CONF>`（配置文件路径，从 `INFO server` 的 `config_file` 字段取得）、`<REDIS_TLS_KEY>`（TLS 私钥路径占位符）、`<LOG_PATH>`。

## 完整命令

### 1. 无认证暴露与监听面检查（从已授权客户端或本机执行）

```bash
# 1) 不带任何口令测试 PING：若直接返回 PONG，说明服务端允许无认证执行命令。
redis-cli -h <TARGET_IP> -p <REDIS_PORT> --connect-timeout 3 PING

# 2) 本机检查实际监听 TCP 地址与端口：关注是否绑在 0.0.0.0 或 [::] 上。
ss -lntp 2>/dev/null | grep -E ':(6379|<REDIS_PORT>)\b' || netstat -lntp 2>/dev/null | grep -E ':(6379|<REDIS_PORT>)\b'

# 3) 本机优先走 Unix 套接字认证后读取关键配置（若部署了 Unix socket）。
sudo redis-cli -s <REDIS_SOCK> CONFIG GET bind
```

若第 1 步返回 `-NOAUTH Authentication required.` 或 `-WRONGPASS`，说明服务端要求认证；若返回 `-DENIED Redis is running in protected mode...`，说明 `protected-mode` 正在拦截非回环无口令访问。若直接返回 `PONG`，立即结合第 2 步 `bind` 地址判断暴露面。

### 2. 认证态下的配置、ACL 与危险命令检查（bash）

```bash
# 按需导出一次性环境变量（仅本进程环境可见；共享终端用后执行 unset REDISCLI_AUTH）。
export REDISCLI_AUTH='<PASS>'
# 若认证的是 default 用户，可去掉 --user 参数。
CLI="redis-cli -h <TARGET_IP> -p <REDIS_PORT> --user <USER>"

# 1) 绑定地址、保护模式、端口、TLS 端口与客户端认证要求、ACL 外部文件路径、持久化位置。
$CLI CONFIG GET bind
$CLI CONFIG GET protected-mode
$CLI CONFIG GET port
$CLI CONFIG GET tls-port
$CLI CONFIG GET tls-auth-clients
$CLI CONFIG GET aclfile
$CLI CONFIG GET dir
$CLI CONFIG GET dbfilename
$CLI CONFIG GET appendonly

# 2) requirepass 是否为空：--raw 输出第 1 行为键名 requirepass、第 2 行为口令值；
#    下面 awk 只取第 2 行长度，不打印真实口令（长度 0 或缺第 2 行即视为未设置）。
PASS_LEN="$($CLI --raw CONFIG GET requirepass 2>/dev/null | awk 'NR==2{print length($0)}')"
PASS_LEN="${PASS_LEN:-0}"
if [ "$PASS_LEN" -eq 0 ]; then
  echo 'requirepass: EMPTY_OR_UNSET'
else
  echo "requirepass: SET (password_length=${PASS_LEN})"
fi

# 3) 默认用户与用户列表：查看 flags 是否含 nopass、commands 权限集与 keys 键模式。
$CLI ACL WHOAMI
$CLI ACL GETUSER default
$CLI ACL LIST

# 4) 指定应用账号权限核对（将 <USER> 换成待审业务账号）。
$CLI ACL GETUSER <USER>

# 5) 危险命令重命名/禁用核查：rename-command 不体现在 CONFIG GET 中，必须查 COMMAND INFO 和配置文件文本。
$CLI COMMAND INFO FLUSHALL FLUSHDB CONFIG DEBUG SHUTDOWN KEYS MODULE

# 6) 配置文件与数据目录/ACL 文件权限（路径先通过 INFO server 确认，勿猜测直接读其他实例文件）。
$CLI INFO server | tr -d '\r' | grep -E '^(redis_version|redis_mode|os|config_file|tcp_port|tls_port):'

# 7) Redis 7.0+ 只读权限预检（不改变数据）：检查某账号能否执行 FLUSHALL、CONFIG SET、读取所有键。
#    语法：ACL DRYRUN <USER> <COMMAND> [ARG...]；返回 OK 表示该用户有权执行该模拟命令。
$CLI ACL DRYRUN <USER> FLUSHALL
$CLI ACL DRYRUN <USER> CONFIG SET dir /tmp
$CLI ACL DRYRUN <USER> GET sample_key

# 8) 读取内存中的 ACL 安全事件日志（最近 50 条，只读；切勿加 ACL LOG RESET）。
$CLI ACL LOG 50

# 9) 慢日志前 20 条：识别是否有人执行 KEYS *、大范围扫描或超长 Lua 脚本（仅读取记录，不执行这些命令）。
$CLI SLOWLOG GET 20
unset REDISCLI_AUTH
```

上述配置文件 `rename-command` 文本核对（在拿到 `config_file` 路径后执行，不在 Redis 数据目录写任何文件）：

```bash
# 若 CONFIG GET dir 显示的目录与 redis.conf 不同，务必先确认 config_file 路径再读。
# 用占位符 <REDIS_CONF> 指向 INFO server 报出的 config_file；为空字符串（命令行启动）时检查进程启动参数。
ps -eo pid,user,args | grep '[r]edis-server'
sudo grep -nE '^[[:space:]]*(rename-command|bind|protected-mode|requirepass|aclfile|appendonly|dir|dbfilename)' <REDIS_CONF> 2>/dev/null \
  | sed -E 's/^([^:]+:[0-9]+:[[:space:]]*requirepass[[:space:]]+).*/\1<REDACTED>/'
sudo stat -c '%a %U:%G %n' <REDIS_CONF>
```

参数就地说明：`--user <USER>` 指定 ACL 用户名（缺省走 `default`）；`--raw` 让 `CONFIG GET` 只按行返回值便于 shell 判断；`tr -d '\r'` 去掉 Redis RESP 协议转换出的 `\r` 换行残留；`COMMAND INFO` 对未知命令或被 `rename-command ""` 禁用的命令返回空/nil 元素，若 `FLUSHALL` 返回空数组说明该名字已被禁用或改名，但仍需用 `grep rename-command` 找到新命令名再核 ACL 是否限制了新名字；`ACL GETUSER` 的 `flags` 中 `on` 表示启用、`off` 禁用、`nopass` 表示无口令即可认证、`noauth` 不是有效标记（注意区分），`keys` 列表里的 `~*` 表示匹配所有键、`%R~`/`%W~`（7.0+）分别表示读/写键模式。

## 预期输出或字段样例

`ACL GETUSER default`（RESP2 展开文本）合成样例：

```text
flags
on
sanitize-payload
passwords
...
```

更典型的风险/基线对照（合成）：

```text
# 风险样例：无口令 default 开放全命令全键
user default on nopass ~* &* +@all

# 收敛样例：default 关闭或强制口令，业务用户只读指定前缀并剔除危险命令
user default off -@all
user app_readonly on <sha256:...> ~app:cache:* -@all +@read +get +mget -keys
```

`ACL LOG` 返回字段合成样例（`--raw` 之外的默认键值展开形式）：

```text
1)  1) "count"
    2) (integer) 14
    3) "reason"
    4) "auth"
    5) "context"
    6) "toplevel"
    7) "object"
    8) "AUTH"
    9) "username"
   10) "default"
   11) "age-seconds"
   12) (integer) 42
   13) "client-info"
   14) "id=... addr=<TARGET_IP>:<SRC_PORT> ... db=0 ..."
```

判读要点：`reason` 为 `auth` 表示认证失败（口令错误或无口令访问受保护资源），`command` 表示 ACL 命令权限拒绝（对应客户端 `NOPERM`），`key` 表示访问了 ACL 键模式之外的键；`count` 是该条聚合记录的累计次数，`age-seconds` 是距首次记录的秒数，`client-info` 内嵌 `addr`（客户端源地址）。`context` 为 `toplevel`、`multi`（事务）或 `lua`（脚本内调用）。

## 失败或空结果判据

- 连接报 `Could not connect to Redis at <TARGET_IP>:<REDIS_PORT>: Connection refused` → 端口未监听或被主机防火墙丢弃；换 `<REDIS_SOCK>` 或从本机 `127.0.0.1` 复核，区分「未运行」与「只绑回环」。
- 无认证 `PING` 返回 `NOAUTH` → 认证已开启，这是符合预期的保护信号；但若 `bind` 为 `0.0.0.0` 且 Redis 版本存在已知未授权漏洞或 ACL 配置了弱口令用户，仍需继续核对 ACL 用户列表。
- 返回 `NOPERM this user has no permissions to run the 'config' command` / `'acl'` → 当前 `<USER>` 只是业务账号而非管理账号；`CONFIG GET` 和 `ACL LOG` 查不到属于权限受限，不能据此判定配置合规，应交持有 `+@admin` 的审计账号重跑。
- `ACL DRYRUN` 报 `ERR unknown command 'ACL'` 或子命令语法错误 → 目标版本低于 Redis 7.0 或为兼容层（部分代理型 Redis 不支持 ACL DRYRUN）；改用静态阅读 `ACL LIST`/`ACL GETUSER` 中的 `commands` 与 `keys` 规则，不实际发写命令测试。
- `ACL LOG` 返回空数组 → 只说明内存中尚未记录 ACL 拒绝事件（或刚重启/被人执行过 `ACL LOG RESET`），不代表没有发生过网络扫描或爆破；Redis 的 `ACL LOG` 在内存中循环保存有限条数，重启即失。
- `CONFIG GET requirepass` 非空但 `ACL GETUSER default` 含 `nopass` → 两者逻辑矛盾时应复查执行环境是否指向了不同实例（例如本机另一个端口/容器）；以 `ACL GETUSER default` 和实际无口令连接测试为准。
- `ACL LOG` 中大量 `auth` 失败 `client-info` 全来自内网应用 IP → 常见于应用口令轮换后旧实例未同步配置（良性误报主因），先按 `client-info` 中应用节点来源与变更窗口核对，再判定是否为爆破。

## 对应事件与日志字段

- Redis 服务端日志文件 `<LOG_PATH>`：由 `CONFIG GET logfile` 给出（值为空字符串 `""` 表示写 stdout/stderr，Linux systemd 服务查 `journalctl -u redis-server`（Debian/Ubuntu）或 `journalctl -u redis`（RHEL））。日志行格式大致为 `<PID>:<M|S> <DD Mon YYYY HH:MM:SS.mmm> <级别符> <消息>`，其中角色 `M` 为主节点、`S` 为副本，级别符 `.`（verbose）、`-`（notice）、`*`（warning）。
- 日志文本关键模式：
  - `Possible SECURITY ATTACK detected`：收到 `POST` 或 `Host:` 开头的跨协议攻击载荷，是暴露公网被 HTTP 扫描器/CSRF 探测的典型信号。
  - `Configuration loaded` / `Server initialized` / `DB saved on disk`：重启或持久化节点；重启时间点前后的认证配置变化要留意 `CONFIG REWRITE` 记录（`CONFIG REWRITE executed with success`）。
  - TLS/连接异常文本：含 `SSL` 或 `Error accepting a client connection` 的 `*`（warning）级行（具体 OpenSSL 错误串随 OpenSSL 版本变化）。
- 内存 ACL 审计源：`ACL LOG`（字段 `reason`、`context`、`object`、`username`、`client-info.addr`、`count`、`age`）；它不是持久化日志文件，取证或持续监控应定期采集外发（用只读 `ACL LOG` 采集脚本），不要指望事后在 `<LOG_PATH>` 找到所有 `NOPERM`（Redis 默认不把每次客户端命令级 `NOPERM` 写入磁盘日志）。
- 平台事件占位：若通过 syslog 转发或 Windows 版 Redis（如 Memurai）落 Windows `Application` 事件日志，日志来源统一记 `<LOG_PATH>`、事件编号记 `<EVENT_ID>`（按目标环境核对具体编号），保留字段 `hostname`、`user`（对应 `username`）、`src_ip`（从 `client-info` 的 `addr` 提取）与 `reason`。

## 来源与许可

- 来源：Redis Ltd. / Redis Open Source，官方文档：
  - ACL 与 ACL 命令（`ACL LIST`、`GETUSER`、`LOG`、`DRYRUN` 及 ACL LOG 字段）：<https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/>、<https://redis.io/docs/latest/commands/acl-log/>、<https://redis.io/docs/latest/commands/acl-dryrun/>（DRYRUN 页面标明自 Redis 7.0.0 起可用）。
  - Redis 安全配置指南（protected-mode、bind、requirepass、rename-command、危险命令）：<https://redis.io/docs/latest/operate/oss_and_stack/management/security/> 及配置文件说明 <https://redis.io/docs/latest/operate/oss_and_stack/management/config/>。
  - `CONFIG GET`、`COMMAND INFO`、`SLOWLOG GET` 命令参考：<https://redis.io/docs/latest/commands/config-get/>、<https://redis.io/docs/latest/commands/command-info/>、<https://redis.io/docs/latest/commands/slowlog-get/>。
  - 版本：Redis 6.0–7.4 现行文档；取得时间：2026-12-24；许可：Redis 文档内容按其站点条款/Redis 官方许可说明提供（代码采用 RSALv2/SSPLv1 或 AGPLv3 双许可等新许可策略，版本间许可不同），本卡仅核对事实不复制大段原文；适用条件：授权环境只读基线核对。
- 项目补写部分（命令组合、requirepass 脱敏判断、rename-command 核对方法与判据）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[Redis 目录与 ACL 示例](../数据库/Redis/README.md)、[数据库证书与加密](加密配置.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。命令与字段按 Redis 官方文档核对，`rename-command` 不通过 `CONFIG GET` 返回的行为按 Redis 配置机制与社区通行核对方式说明；未在靶场 Redis 实例执行命令。
