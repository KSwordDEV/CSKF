# Redis 键操作与危险命令（R-DB-10）

- 服务：Redis ｜ 端口：6379/tcp（自定义 `<PORT>`） ｜ 动作：键读写与类型判断、MONITOR 实时命令观测与 ACL 可见范围、`--scan` 游标批量匹配与限速、原始值读取及 `-e` 退出码控制 ｜ 工具：`redis-cli`（Kali 包名 `redis-tools`） ｜ 适用系统与版本：Redis 6.x–8.x（原 R-DB-10 实测 Redis 8.0.x；补写核对 Kali 源包 `redis` `8.0.6-3`、客户端版本 8.0.6 源码；7+ 起 `dir`/`dbfilename` 为 protected config） ｜ 前提：已能连上 Redis（无认证或已知口令/ACL 凭据）；MONITOR 需 ACL `@admin`/`@dangerous` 权限且仅限授权排障短时开启；写操作视实例配置；严禁将真实口令或 MONITOR/键扫描输出写入仓库 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<KEY>`、`<PATH>`、`<FILE>`、`<PATTERN>` ｜ 证据状态：文档核对（R-KALI-156 补写；原 R-DB-10 段落保留原靶场实测）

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

## 预期输出与失败分支

- `ERR CONFIG SET failed ... can't set protected config` → 目标配置受保护；试 `CONFIG REWRITE`（需可写配置文件），或看启动参数里是否已给该项（用 `CONFIG GET` 确认）。
- `ERR MODULE command not allowed ...` → 未启用 `enable-module-command`；查 `CONFIG GET enable-module-command`；值若为 `local` 则仅本地连接可执行。
- `ERR unknown command 'OTHER'` → 命令不存在或拼写错；用 `COMMAND`/`COMMAND INFO` 确认。
- `NOPERM ... has no permissions to run the '...' command` → ACL 用户缺命令权限；见 [Redis认证.md](Redis认证.md) 的 `ACL SETUSER`。
- `WRONGTYPE Operation against a key holding the wrong kind of value` → 对哈希键用了 `GET`；先 `TYPE` 再选 `GET`/`HGETALL`/`LRANGE`。

## 对应检测观测

- Redis 6+ 的 `ACL LOG`、`MONITOR` 可看到实际执行的 `CONFIG SET`/`EVAL`/`MODULE` 命令；服务端默认不落盘命令日志，需要 `SLOWLOG` 或外部抓包。
- 未授权写入 `authorized_keys`/cron 的经典路径依赖可改 `dir`+`dbfilename`；在 protected config 下被挡，但旧版本仍可能成功——检测要覆盖版本与配置两类。
- 写出的 `dump.rdb` 是二进制，文件完整性监控应关注 Redis 数据目录下新出现的文件。

## MONITOR、--scan 与原始读取补写（R-KALI-156）
`redis-cli -h <TARGET_IP> -p <PORT> -e MONITOR`
条件：在书面授权的实例上做短时实时排障（例如观察自己发起的一组测试命令在服务端实际收到的参数与来源连接），且所用账号具有 MONITOR 所需的 ACL 管理/危险权限时使用；`MONITOR` 会持续输出所有被广播的命令，不适合长时间挂着跑。
作用：加上 `-e` 后若权限不足返回 `NOPERM` 错误回复，`redis-cli` 会在 `cliReadReply`（源码 2321–2325 行）把错误写进 **stderr 并以退出码 1 立即结束**——而不加 `-e` 时 MONITOR 被拒只把错误文本打到标准输出，`monitor_mode` 被清 0 后正常退出循环返回 `REDIS_OK`（最终 shell 退出码为 **0**，脚本极易误判已在监听）。握手成功后服务端 `monitorCommand` 给当前连接打上 `CLIENT_SLAVE|CLIENT_MONITOR` 标志并加入监控列表、回一个 `OK` 确认（`src/server.c` 6474–6488 行）；此后每条被广播的命令以 RESP 简单字符串推流，`redis-cli` 每收到一条输出一行 Unix 时间戳加 DB 号与来源 IP 端口方括号、后接双引号包裹的命令名与参数的固定格式（Lua 脚本内部调用显示为 `[DB号 lua]`，本地 Unix socket 连接显示 `unix:` 加套接字路径），参数经 `sdscatrepr` 做双引号 C 转义（`replicationFeedMonitors` 在 `src/replication.c` 632–676 行）。在标准输出接到管道或文件时（非 tty）默认就是 raw 输出格式，MONITOR 行本身在加不加 `--raw` 时格式一致。命令行直接运行（非交互分支）**没有安装 SIGINT 自定义处理函数**（`signal(SIGINT, sigIntHandler)` 只在 `argc==0` 的交互 REPL 分支注册，`main` 10805–10808 行），按 Ctrl+C/SIGINT 会由信号 2 直接终止进程（bash 下 `$?` 为 **130**）。
`timeout 5s redis-cli -h <TARGET_IP> -p <PORT> -e MONITOR`
条件：需要固定采集一小段窗口（示例 5 秒）的实时命令流而不靠人工盯着 Ctrl+C 时使用；只在授权实例短时使用，必须提前评估实例每秒命令量。
作用：外层 `timeout` 看门狗在到期时发送默认 TERM 信号停止 `redis-cli`，GNU `timeout` 超时的进程退出码为 **124**（未超时被 MONITOR 错误断开且带 `-e`/I/O 失败则为 1）——**用 `timeout` 包 MONITOR 时要把 124 解释为“时间窗正常结束采样”，不要当成 Redis 故障**。`MONITOR` 会把每条匹配广播的命令字符串拼好后写给每一个监控客户端（`addReply` 进入客户端输出缓冲，`updateClientMemUsageAndBucket` 更新内存占用）；如果本机管道下游提前退出（例如接 `head` 看几行就关管道），非交互 `redis-cli` 未忽略 `SIGPIPE`（`signal(SIGPIPE, SIG_IGN)` 同样只在交互分支 10807 行设置），写端会收到 `SIGPIPE` 按信号退出。下游读得慢或网络慢时监控缓冲持续积压，可能触发服务端 replica 类客户端输出缓冲硬限制断开监控连接（表现为连接中断 `exit(1)`）。MONITOR 输出含业务键名、参数值等敏感明文（认证口令类参数除外，见后节），重定向留档文件必须限制权限且不得提交到仓库。
`redis-cli -h <TARGET_IP> -p <PORT> --scan --pattern '<PATTERN>' --count 100`
条件：需要按 Redis glob 模式（如前缀匹配）非阻塞地遍历列出当前选定逻辑库中匹配的键名，替代一次性阻塞全库的 `KEYS` 时使用；`<PATTERN>` 务必用单引号包起来，避免本机 shell 在发送前把星号展开成当前目录文件名。
作用：候选 `redis-cli -h <TARGET_IP> -p <PORT> --scan --pattern '<PATTERN>'` 参数核对**全部有效**（`--scan` 设 `scan_mode`，`--pattern` 设 `config.pattern`），`--count` 也真实存在（`--count` 值经 `atoi` 解析，`redis-cli.c` 2752–2758 行）。`scanMode`（9739–9760 行）从游标 0 开始反复调用 `sendScan` 发 `SCAN 游标 MATCH 模式 COUNT 数量`（`sendScan` 8970–9003 行源码里**无论用户写不写 `--count` 都会附带 `COUNT` 子句**，未指定时 CLI 默认 `config.count = 10`——`main` 10612 行；`COUNT` 只是给服务端每批工作量的提示值不是精确返回条数），每返回一批就把其中的键名逐行打印到标准输出，直到返回游标变回 0 自动结束并 `exit(0)`。所以 `--scan` 比手动敲一次 `SCAN 0` 多做了“自动追到游标归零并直接打印键列表”的动作。`--pattern` 走的是服务端 `MATCH` glob（支持 `*`、`?`、字符组 `[abc]` 与反斜杠转义，区分大小写），**不是正则表达式**；一个键都没匹配到时同样正常结束退出码 0 且 stdout 为空。权限上当前 ACL 用户需要有 `SCAN` 命令权限（`scan.json` 类别为 `@keyspace`），否则 `sendScan` 检测到 `REDIS_REPLY_ERROR` 会打印 `SCAN error: ...` 到 stderr 并直接 `exit(1)`（8984–8986 行）——注意这与普通命令不带 `-e` 时错误仍返回 0 的行为不同。
`redis-cli -h <TARGET_IP> -p <PORT> -n 0 --raw --scan --pattern '<PATTERN>' -i 0.05`
条件：键空间较大或需尽量减少对目标 CPU 抢占的授权盘点时使用 `-i` 在每轮 SCAN 之间插入限速间隔（示例 0.05 秒），并显式用 `-n` 指定要遍历的逻辑 DB 编号（示例 0 号库）；目标为集群时请明确连的是哪个节点。
作用：`-n 0` 把初始选库号设为 DB 0（源码 2695–2696 行设 `input_dbnum`，连接时自动发 `SELECT`）；服务端的 `SCAN` 只遍历**当前连接的当前选定 DB**，加 `--scan` 不会自动跨 DB 1..15 扫全部库。`-i` 在帮助文本（3121 行）明确写了除 `-r` 重复执行外 `is also used in --scan and --stat per cycle`：`scanMode` 9756 行每完成一轮 SCAN 后执行 `if (config.interval) usleep(config.interval);`，且 `-i` 用 `atof` 解析支持小数秒（如 `0.05`；默认 `config.interval = 0` 不睡）。`--scan` 输出格式在 raw（非 tty 默认）下用 `printf("%s\n", 键字符串指针)` 打印（9752 行）：**如果键名里含 NUL 字节会在 NUL 处被截断、含换行字节会被拆成多行**；而在交互终端标准格式（`OUTPUT_STANDARD`）下走 `sdscatrepr`（9747 行）反而会把特殊字节转义并加外层双引号。因此 `--scan` 文本行不适合无保护地当作任意二进制键名的无损清单——对账或取值操作建议只把键名当线索，关键值用显式已知 `<KEY>` 单独读取。
`redis-cli -h <TARGET_IP> -p <PORT> --raw GET <KEY>`
条件：读取已知为字符串类型的 `<KEY>` 值并希望输出不带外层双引号和转义、接近原始字节时使用；仅用于已授权只读场景，先确认类型（原卡 `TYPE <KEY>`）避免 `WRONGTYPE`。
作用：候选 `--raw GET` 参数真实有效：`--raw` 把 `config.output` 设为 `OUTPUT_RAW`（2713–2714 行）。但要注意：**stdout 不是 tty 时（重定向或管道给 grep/脚本），不写 `--raw` 源码 `main` 10668–10670 行也会默认把输出设成 `OUTPUT_RAW`**（`--no-raw` 才会强制恢复带引号的 `OUTPUT_STANDARD`），所以这条命令在终端手敲与在脚本管道里默认格式其实不同，显式写 `--raw` 可让两种环境一致。`cliFormatReplyRaw`（1990 行起）对字符串值用 `sdscatlen` 按长度原样拼接（值里含 NUL 字节也能完整写出到 stdout），最后统一追加外层响应分隔符 `config.cmd_delim`（默认换行 `\n`，可用大写 `-D` 改，小写 `-d` 改的是数组元素分隔符 `mb_delim`）。两个脚本常踩点：① 键不存在返回 `NIL` 时，`cliFormatReplyRaw` 的 `REDIS_REPLY_NIL` 分支注释 `Nothing...` **什么都不拼**，只追加末尾换行——即输出一个空行而**不是** `(nil)`（只有 TTY 标准模式才打印 `(nil)`），且退出码 0；② 键是哈希/列表等非字符串类型触发 `-WRONGTYPE` 时，**不加 `-e` 时错误文本作为普通输出打到 stdout 且退出码仍是 0**（`cliSendCommand` 2606 行无条件返回 `REDIS_OK`，`noninteractive` 3631 行据此返回 0）。
`redis-cli -h <TARGET_IP> -p <PORT> -e --raw GET <KEY>`
条件：在 shell/Python 自动化脚本里读取 `<KEY>`，需要靠进程退出码可靠识别 `WRONGTYPE`、ACL `NOPERM`、命令被禁用或语法错误，而不是去 grep stdout 里有没有英文错误文本时使用。
作用：`-e` 短选项在 `redis-cli.c` 2857–2858 行置 `config.set_errcode = 1`（帮助 3131 行写 `Return exit error code when command execution fails`）。非交互模式下 `cliReadReply` 2321–2326 行检查 `!config.interactive && config.set_errcode && reply->type == REDIS_REPLY_ERROR`：命中时**把错误信息写到 stderr 并直接 `exit(1)`**——所以“命令执行失败时的退出码”固定是数值 **1**，不是把 Redis 错误编号映射成退出码。本单元四种结果应精确记为：① 键存在且为字符串：stdout 输出原值加换行（除非 `-D` 改了分隔符）、stderr 无错误、rc **0**；② 键不存在：stdout 空行、rc **0**（`NIL` 不属于错误回复，`-e` 不会把键不存在判为失败）；③ `WRONGTYPE`/`NOPERM`/`unknown command` 等服务端错误回复：错误文本去 stderr、rc **1**；④ 端口不可达/连接被拒/I/O 失败：客户端连接或读取出错、rc **1**（无 `-e` 也是 1）。解析单个二进制值且不要末尾换行时可写 `-D ''` 清空外层分隔符（`-D` 参数在 2854–2855 行赋给 `cmd_delim`），但注意键不存在时也会变成完全 0 字节输出，区分空字符串值与不存在键仍需结合 `EXISTS`/`TYPE` 判断。

## MONITOR 可见范围、退出码与源码纠错补写（R-KALI-156）

- **关键源码纠错（原卡“MONITOR 可看到 CONFIG SET/EVAL/MODULE 命令”在 Redis 8.0.6 中不成立，原卡文字保留未动）**：服务端 `call()` 在给监控者广播前有一条硬性过滤（`src/server.c` 3742–3747 行）：只有 `update_command_stats && !reprocessing_command` 且 **`!(c->cmd->flags & (CMD_SKIP_MONITOR|CMD_ADMIN))`** 才调用 `replicationFeedMonitors`！逐条核对 `src/commands/*.json` 后结论如下：
  - `config-set.json`、`module-load.json`、`acl-setuser.json`、`debug.json`、`shutdown.json` 的 `command_flags` 均含 **`ADMIN`**——这些命令**根本不会被 `MONITOR` 推送给监控客户端**（注释写明“一些管理命令因为太危险不宜显示”）。要审计 `CONFIG SET`、`MODULE LOAD`、ACL 改密等管理操作，用 `ACL LOG`（需要 ACL 查询权限）、目标侧系统审计或网络侧观测，别指望 `MONITOR` 兜底。
  - `eval.json` 带 **`SKIP_MONITOR`** 标志——**`EVAL` 命令本身不出现在 MONITOR 中**；但 Lua 脚本内 `redis.call(...)` 调用的具体 Redis 子命令在脚本执行时会带 `CLIENT_SCRIPT` 标志进入广播（来源方括号打印成 `lua` 而非客户端 IP 端口，`replicationFeedMonitors` 644–646 行）。若脚本里调的是带 `ADMIN` 标志的内层命令，仍会被上面的 `CMD_ADMIN` 条件挡掉。
  - **`FLUSHALL`/`FLUSHDB` 反而可见**：它们的 `command_flags` 只有 `WRITE`（ACL 类别是 `KEYSPACE`/`DANGEROUS` 但**没有 `ADMIN` flag**），不在过滤条件内，所以 `MONITOR` 能看到清空库动作及 `GET`/`SET`/`DEL` 等普通命令。
  - **认证口令参数在 MONITOR 里是脱敏的**：`AUTH` 本身不是 `ADMIN`/`SKIP_MONITOR` 会进入广播，但 `authCommand`（`src/acl.c` 3242–3263 行）调用 `redactClientCommandArgument` 脱敏：第 3243 行无条件把索引 1 参数替换，三参数形式（AUTH 用户名 口令）再把索引 2 密码也替换（3263 行）为 `shared.redacted`（`src/server.c` 2087 行值为字符串 `"(redacted)"`），而 `MONITOR` 与 slowlog 取的正是 `original_argv`（`server.c` 3745–3746 行），所以监控端看到的是 `"AUTH" "(redacted)"` 或 `"AUTH" "(redacted)" "(redacted)"`（三参数形式下连用户名也隐藏），不会泄露明文口令（`CONFIG SET` 的敏感值参数也另有脱敏保护但它已被 `ADMIN` 整体过滤）。不过**普通业务键与值（如 `SET` 的会话 token、凭据字符串）没有任何自动脱敏**，照样明文出现在 MONITOR 行里——留档输出等同敏感数据。
- **`MONITOR` 的权限、ACL 类别与连接伪装特征**：`monitor.json` 的 `command_flags` 为 `ADMIN`、`NOSCRIPT`、`LOADING`、`STALE`（源码 `LOADING`/`STALE` 是“数据加载中/陈旧副本也允许执行”的放行标志含义，不要望文生义当成拒绝条件）；`CMD_ADMIN` 在 `server.c` 3121–3122 行自动赋予 ACL 类别 **`@admin` 和 `@dangerous`**。因此没授这两类权限的受限 ACL 用户执行 MONITOR 会收到 `NOPERM`（请配合 `-e` 让退出码变 1）。由于 `monitorCommand` 设置的是 `CLIENT_SLAVE|CLIENT_MONITOR`，监控连接在服务端属于 replica 类客户端（`CLIENT LIST` 等连接管理里可辅助核对异常长连接与缓冲占用）。服务端只在 `server.loading` 为真或监控列表为空时快速返回不拼流（`replication.c` 634 行）；另外若客户端带 `CLIENT_DENY_BLOCKING` 标志，`monitorCommand` 会直接拒绝报 `MONITOR isn't allowed for DENY BLOCKING client`（普通 `redis-cli` 默认不会带该标志）。
- **`--scan` 的一致性、集群与 `--pattern` 作用域边界**：`SCAN` 是游标迭代而非快照——服务端官方语义保证“遍历全程一直存在的键至少被返回一次”，但遍历期间新写入或删除的键可能漏掉，哈希表扩容 rehash 或字典缩容重排过程中**同一个键可能被重复返回**；`redis-cli --scan` 的 `scanMode` 对每个返回元素直接 `printf` 不做客户端去重，统计总数不能直接把行数当去重键数。`MATCH` 模式匹配发生在服务端对每个被扫到键之后，**不会减少服务端需要检查的哈希桶数量**——匹配极少见的后缀模式时服务端仍要翻遍整个键空间（只是单批之间让出事件循环不长时间阻塞），大库高负载下配合 `-i` 分批限速更稳。`--pattern` 只对 `--scan` 及 `--bigkeys`/`--memkeys` 等特定模式生效（`config.pattern` 只被这些函数读取）：如果你写 `redis-cli --pattern '*abc*' KEYS '*'` 或省略 `--scan` 直接跑普通命令，`--pattern` 不会自动给后面的命令注入 `MATCH`。在 Redis Cluster 下，`--scan` 底层 `sendScan` 直接调 hiredis `redisCommand` 发 `SCAN`，只对当前连上的单个节点/分片执行，不会自动枚举集群所有主分片（盘点集群须分别对每个主节点执行 `--scan`；`-c` 的 MOVED 跟随逻辑在普通 `cliSendCommand` 路径，不在 `scanMode` 的 `sendScan` 循环里）。最后提醒退出码细节：`--scan` 正常扫完和按 Ctrl+C 中断都返回退出码 **0**（`scanMode` 注册 `longStatLoopModeStop` 信号函数置 `force_cancel_loop = 1`，跳出循环后统一 `exit(0)`，9759 行）——若必须确认完整扫描结果，请在留档中保留起止时间与游标完成记录或核对预期规模。
- **`redis-cli` 退出码与格式速查（Redis 8.0.6 源码静态核对汇总）**：
  - 普通非交互命令（如 `GET`）**默认不带 `-e`**：收到服务端错误回复（`WRONGTYPE`/`NOPERM`/`ERR`）时错误以普通格式打到 **stdout**、进程退出码为 **0**；只有连接失败、I/O 错误/断流才 `exit(1)`（`cliReadReply` 2256–2278 行）。带 `-e` 后错误回复转 **stderr** 并 `exit(1)`；键不存在（`NIL`）无论有无 `-e` 都不是错误（raw 格式输出空行，退出码 0）。交互式 REPL 内 `-e` 被 `!config.interactive` 条件排除不会退出交互会话。
  - `MONITOR`：成功进入监控后由 SIGINT/Ctrl+C 终止（命令行模式退出码 **130**，bash 信号码约定 `128+2`；若外层套了 `timeout 5s` 超时默认发 TERM，GNU `timeout` 自身返回 **124**）；权限被拒或首次回复即错误时无 `-e` 为 **0**、有 `-e` 为 **1**。
  - `--scan`：参数/ACL 被拒（如服务端返回语法错误或 `NOPERM`）在 `sendScan` 内直接 `exit(1)`（不依赖 `-e`）；游标归零自然结束或 Ctrl+C 置位取消均为 `exit(0)`。脚本自动化组合建议：`redis-cli -h <TARGET_IP> -p <PORT> -e ...` 处理单条命令返回值，同时校验 stderr 与 rc；批处理 `--scan` 不要仅凭 rc 0 判定全覆盖。
- **凭据输入与许可更正**：不要把真实 Redis 口令写进 `-a`/`--pass` 或 `-u redis://...` 后留在 shell 历史与笔记里——`-a` 虽在 `parseOptions` 后把口令存进 `config.conn_info.auth`，进程启动参数对同机进程可见且默认会打 `Warning: Using a password with '-a' or '-u' option...` 警告（`--no-auth-warning` 只是关掉警告文本，并不能保护命令行）；优先用 `REDISCLI_AUTH` 环境变量（宏 `REDIS_CLI_AUTH_ENV` 定义于 `redis-cli.c` 63 行，3059 行 `getenv` 读取，但子进程环境同样要注意最小范围传递）或 `--askpass` 提示输入（2699–2700 行），启用 TLS 传输加 `--tls`（Kali `redis-tools` 依赖含 `libssl3t64`），私有 CA 用 `--cacert`，`--insecure`（2969 行）仅限隔离测试环境。Kali `redis-cli` 来自二进制包 **`redis-tools`**（当前 Kali rolling 版本 `5:8.0.6-3`；`kali-linux-headless` 默认 Depends 未直接列 `redis-tools`，使用前可 `command -v redis-cli` 核对，未安装时 `apt install redis-tools` 会与 `redis-server` 版本精确同步）。许可更正：原卡末尾写“8.x 为 RSALv2/SSPLv1 双许可”是旧许可信息——核对上游 `LICENSE.txt` 首段与 Kali `debian/copyright`（`License: Licensed under your choice of (a) RSALv2; or (b) SSPLv1; or (c) AGPLv3`），**Redis 8 起改为三许可择一（RSALv2、SSPLv1 或 AGPLv3）**（原卡来源行保留未改，特此更正）；部分历史/依赖文件仍为 BSD/MIT 条款，`redis-cli` 同属该源码包许可。补写文字 MIT。

## 来源与许可

- 命令来自 Redis 8.0.x 实测与官方文档；Redis 为 RSALv2/SSPLv1 双许可（8.x）。
- R-KALI-156 补写来源与许可更正（取得 2026-12-30，静态核对未连接任何 Redis 实例）：Kali 源包 `redis` `8.0.6-3`（<https://http.kali.org/kali/pool/main/r/redis/>，Kali rolling 二进制包 `redis-tools`/`redis-server` 版本 `5:8.0.6-3`；本地重算 SHA-256 与 `.dsc` 完全一致：上游 `redis_8.0.6.orig.tar.gz` = `763bf3005bcbf77c1d8145016a9627e45219665f99cf5a736bc73ec70faf0c8e`，`redis_8.0.6-3.debian.tar.xz` = `1534f644abae0af8a61b1a19a7874b57056decce90b8ed80c0cfd2a7439c8116`）中的 `src/redis-cli.c`（`parseOptions` 的 `-e`/`-i`/`-n`/`--raw`/`--no-raw`/`--scan`/`--pattern`/`--count`/`--quoted-pattern`/`-D`/`-d` 分支、`sendScan` 固定附 COUNT 与错误 `exit(1)`、`scanMode` 循环与 `exit(0)`、`longStatLoopModeStop` 取消标志、`sigIntHandler` 只在交互分支注册、`cliSendCommand` MONITOR 分支与本地 `output_raw`、默认输出模式按 `isatty` 选择 `OUTPUT_RAW`/`OUTPUT_STANDARD`、`cliFormatReplyRaw` 的 NIL 空输出与错误行输出、`cliReadReply` 的 `-e` 即 `set_errcode` 分支 stderr 加 `exit(1)`、`noninteractive` 返回码、`--askpass`/`--no-auth-warning`/`REDISCLI_AUTH` 与 `--tls`/`--cacert`/`--insecure` 选项）、`src/server.c`（`monitorCommand` 设置 `CLIENT_SLAVE|CLIENT_MONITOR`、`call()` 3742–3747 行 `CMD_SKIP_MONITOR|CMD_ADMIN` 过滤与取 `original_argv` 广播、`shared.redacted` 值、`CMD_ADMIN` 映射 `@admin`+`@dangerous`）、`src/replication.c`（`replicationFeedMonitors` 输出格式拼接与 `lua`/`unix:` 前缀、内部命令过滤）、`src/networking.c`（`redactClientCommandArgument` 改 `original_argv`、`addReply` 对 SDS 原样直写缓冲、`helloCommand` AUTH 参数脱敏）、`src/acl.c`（`authCommand` 口令参数脱敏、`aclCommand` SETUSER 脱敏）、`src/commands/` 下 `monitor.json`、`auth.json`、`config-set.json`、`module-load.json`、`acl-setuser.json`、`eval.json`、`flushall.json`、`flushdb.json`、`scan.json`、`get.json`（核对 `command_flags` 与 `acl_categories`）、上游 `LICENSE.txt` 与 Kali `debian/copyright`、`debian/control`。许可更正：Redis 8.0.6 主体为 RSALv2、SSPLv1 或 AGPLv3 **三许可任选其一**（原卡行保留原文，在此更正双许可旧表述），部分文件 BSD-3/BSD-2/MIT；本补写文字 MIT。
