# Redis List/键空间 C2 通道（认证、TTL、命名空间伪装的测试环境）（R-C2X-126）
语言/运行时：Python 3.11+（单文件 `redis_list_channel.py`；`--selftest`/`--emit-config` 仅用标准库，`--controller`/`--run` 需 `redis-py` 5.x；服务端为 Redis 7.2+ 测试实例） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；生成的 `redis.conf` 与 `users.acl` 供本机或隔离靶场 Redis 7.2+ 使用） ｜ 依赖与版本：Python 3.11+ 标准库；`redis-py` 5.x（PyPI 包名 `redis`，安装 `python3 -m pip install "redis>=5.0,<6"`，离线安装前核对 PyPI 公布的 SHA-256）；Redis 7.2+（`BLMOVE`、`ACL DRYRUN`、TLS/ACL 按 Redis 7.2 官方命令文档核对）；`redis-cli` 7.2+ 与 `openssl` 3.5 LTS（自建测试 CA 与证书） ｜ 前提与权限：仅已授权隔离靶场或本机回环；自建测试 CA、服务端与客户端证书；`redis.conf` 关闭明文端口（`port 0`）、启用 `tls-port <REDIS_TLS_PORT>` 与 `tls-auth-clients yes`、`aclfile /etc/redis/users.acl`、`maxmemory-policy noeviction`；ACL 用户仅获三个键前缀与清单行指定命令，`user default off`；普通用户权限，对 `<CONFIG_FILE>` 与 `--emit-config` 输出目录有读写权限；口令经 `CSKF_REDIS_PASS` 运行时注入，不写入源码与提交文件 ｜ 动作：渲染并校验 `redis.conf` 与 `users.acl` → 用 `redis-cli --tls --cacert <CA_PEM> ACL DRYRUN` 校验授权 → 控制器 `LPUSH <NS>:tasks:<IMPLANT_ID> <TASK_JSON>`、`LTRIM ... 0 <MAX_QUEUE_INDEX>`、`EXPIRE ... <TTL>` → 客户端 `redis.Redis(host, port, ssl=True, ssl_ca_certs=<CA_PEM>, ssl_certfile=<CLIENT_CERT>, ssl_keyfile=<CLIENT_KEY>, username=<REDIS_USER>, password=<REDIS_PASS>)` 循环 `BLMOVE <NS>:tasks:<IMPLANT_ID> <NS>:processing:<IMPLANT_ID> LEFT RIGHT 15` 原子取任务 → 按 `task_id` 幂等执行受限教学任务 → `LREM <NS>:processing:<IMPLANT_ID> 1 <TASK_JSON>`、`RPUSH <NS>:results:<IMPLANT_ID> <RESULT_JSON>` 并 `EXPIRE`；空队列重试、断线退避、测试后 `DEL` 限定键并轮换 ACL 口令 ｜ 占位符：`<REDIS_HOST>`、`<REDIS_TLS_PORT>`、`<NS>`、`<IMPLANT_ID>`、`<REDIS_USER>`、`<REDIS_PASS>`、`<CA_PEM>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<TTL>`、`<MAX_QUEUE>`、`<MAX_QUEUE_INDEX>`、`<TASK_JSON>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-126 的单文件 Python 实现与 Redis 7.2+ 配置样本，源文件保存为 `redis_list_channel.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码演示「自建测试 CA 与 mTLS 证书 → `redis.conf` 关闭明文端口并启用 TLS/ACL → `users.acl` 把普通缓存命名空间下三个 List 键前缀的读写权限绑定给单个 ACL 用户 → 控制器 `LPUSH`/`LTRIM`/`EXPIRE` 下发任务 → 客户端 `BLMOVE` 原子地把任务从 `tasks` 移到 `processing`、按 `task_id` 幂等执行、`LREM` 清理 `processing`、`RPUSH` 回传结果并刷新 TTL → 断线退避与 `ACL DRYRUN` 授权校验」的完整链路，并保留 `ACL LOG`、`CLIENT LIST`/`INFO`、`MONITOR`/slowlog、TLS 证书指纹等可观测行为，便于在隔离环境中逐项核对检测假设。

边界与安全约束：

- **只触达自建 Redis 测试实例与回环/隔离网段。** `<REDIS_HOST>` 默认 `127.0.0.1`、`<REDIS_TLS_PORT>` 默认 `6380`；不写真实云 Redis 地址、公网 IP、真实域名、真实证书内容、令牌或凭据。`redis.conf` 固定 `port 0`、`bind <REDIS_HOST>`，不在不可信网络绑定 `0.0.0.0`；不提供明文降级或跳过证书校验的开关。
- **命名空间伪装练习不冒用第三方真实前缀。** `<NS>` 默认 `cskf-lab`，仅为测试环境普通缓存命名空间，禁止使用 `aws`、`azure`、`gcp`、`cloudflare`、`slack` 等真实服务前缀；键名固定为 `<NS>:tasks:<IMPLANT_ID>`、`<NS>:processing:<IMPLANT_ID>`、`<NS>:results:<IMPLANT_ID>`，三个前缀均由 `<NS>` 与 16 位小写十六进制 `<IMPLANT_ID>` 拼接，避免 Redis ACL glob 通配符注入。
- **ACL 最小权限与认证分层。** `user default off` 关闭默认用户；`<REDIS_USER>` 仅具备清单行所列三个键前缀与 `+ping +quit +blmove +lrem +lpush +rpush +lrange +ltrim +expire +ttl` 十条命令，不含 `+del`、`+acl`、`+monitor`、`+client|setname`。因此客户端不能自设 `CLIENT LIST` 客户端名，也不能读 `ACL LOG` 或执行 `MONITOR`；`ACL DRYRUN`、`ACL LOG`、`CLIENT LIST` 与 `MONITOR` 须由另设的、仅回环可用的靶场管理员账号执行，该账号不参与通道收发并在测试后删除。
- **不执行系统命令、不投递真实载荷。** 客户端仅解析 UTF-8 JSON 任务，只支持 `ping`（返回 `pong`）与 `echo`（回显不超过 8192 字符的测试文本）；不支持 shell、`subprocess` 执行任务内容、`eval` 或任意命令执行。任务与结果 JSON 不放凭据、令牌、私钥或真实资产信息。
- **TTL 与内存策略是通道生命周期边界。** `maxmemory-policy noeviction` 使内存超限时 Redis 直接返回 `OOM` 错误而非静默淘汰键，因此键的存活只由 `<TTL>` 约束；控制器每次下发刷新 `tasks` 的 TTL，客户端每次回传刷新 `results` 的 TTL，`BLMOVE` 目标 `processing` 键由 Redis 在创建时获得 TTL（本卡在 `BLMOVE` 后显式用 `EXPIRE` 刷新，避免处理耗时较长时队列提前消失）。
- **证据状态为 `文档核对`。** 本文按 Redis 7.2 官方命令/配置文档、`redis-py` 5.x 公开 API 语义、D02 约定与 Python 3.11+ 文档静态编写；撰写过程未安装 `redis-py`、未启动 Redis、未生成证书、未打开网络套接字，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线自检、配置生成与授权校验方式。

配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡：[MQTT 主题发布订阅通道](MQTT主题发布订阅通道.md)（mTLS 与订阅发布）、[S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md)（队列式去重与至少一次投递）、[mTLS 双向证书通道](../transport/mTLS双向证书通道.md)（双向证书校验）、[协议与帧格式约定](../协议与帧格式约定.md) 与 [API 契约](../server/API契约.md)（自研 D03/D04 信封与退出码口径）；隔离前提见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **`redis.conf` 的 TLS、ACL 与内存策略。** 固定 `port 0`（关闭明文监听）、`tls-port <REDIS_TLS_PORT>`、`tls-cert-file <SERVER_CERT>`、`tls-key-file <SERVER_KEY>`、`tls-ca-cert-file <CA_PEM>`、`tls-auth-clients yes`、`aclfile /etc/redis/users.acl`（本地生成样本写 `--emit-config` 目录下的 `users.acl`）、`maxmemory-policy noeviction`，并 `bind <REDIS_HOST>` 仅监听回环或隔离网卡。Redis 7.2 在设置 `tls-ca-cert-file` 时默认要求客户端证书，仍显式写 `tls-auth-clients yes`，让服务端校验客户端证书链是否由 `<CA_PEM>` 签发；服务端证书 SAN 需覆盖 `<REDIS_HOST>`（例如 `IP:127.0.0.1` 或 `DNS:lab.test`）。`noeviction` 保证任务键不会被 LRU/LFU 静默淘汰，内存不足时命令明确报 `OOM`，由调用方按 `E_INTERNAL`（2）处理。
2. **ACL 文件方向、键前缀与命令集合。** `user default off` 禁用默认用户；`user <REDIS_USER> on ><REDIS_PASS> ~<NS>:tasks:<IMPLANT_ID>:* ~<NS>:processing:<IMPLANT_ID>:* ~<NS>:results:<IMPLANT_ID>:* +ping +quit +blmove +lrem +lpush +rpush +lrange +ltrim +expire +ttl` 中的 `>` 表示追加口令（Redis 7.2 中以 `>` 开头加密码、`<` 移除，`#` 后为哈希），`~pattern` 是键名 glob 白名单。易错点：`BLMOVE` 的源键与目标键**都**必须通过键模式校验，因此 `tasks` 与 `processing` 两个前缀都要列出；`LTRIM`/`EXPIRE`/`TTL` 作用于具体键名，同样需要对应前缀；`DEL` 未授予客户端，测试后由管理员用 `DEL` 删除限定键。`<NS>` 与 `<IMPLANT_ID>` 只用 `[A-Za-z0-9_-]` 与 16 位小写十六进制，避免 `*`、`?`、`[`、`]`、`\` 等 ACL glob 元字符扩大授权范围。
3. **`ACL DRYRUN` 的调用者权限与 mTLS 参数。** `redis-cli --tls --cacert <CA_PEM> ACL DRYRUN <REDIS_USER> BLMOVE <KEY> <KEY> LEFT RIGHT 1` 逐条验证「该用户执行该命令是否被允许」，返回 `OK` 或带拒绝原因的错误；`DRYRUN` 不执行命令、不改键空间，但**调用者**必须持有 `+acl`（`default off` 下不能用默认用户调用，需另设仅回环的靶场管理员账号），且因 `tls-auth-clients yes` 必须同时给 `redis-cli` 传 `--cert <CLIENT_CERT> --key <CLIENT_KEY>`。管理员口令经 `REDISCLI_AUTH` 环境变量传入，不放在命令行 argv。本卡 `--controller --acl-dryrun` 会先对 `BLMOVE`、`LPUSH`、`LTRIM`、`EXPIRE`、`RPUSH`、`LREM`、`LRANGE`、`TTL` 逐条做只读 DRYRUN，任一拒绝即退出 4（`E_AUTH`/`E_PERM`），避免半路写入任务。
4. **`redis-py` 5.x 的 TLS 构造与常见权限坑。** 客户端按清单行使用 `redis.Redis(host=<REDIS_HOST>, port=<REDIS_TLS_PORT>, ssl=True, ssl_ca_certs=<CA_PEM>, ssl_certfile=<CLIENT_CERT>, ssl_keyfile=<CLIENT_KEY>, username=<REDIS_USER>, password=<REDIS_PASS>)`；`redis-py` 5.x 默认 `ssl_cert_reqs="required"`，本卡另显式设 `ssl_check_hostname=True`（服务端证书 SAN 必须匹配 `<REDIS_HOST>`），不提供 `<INSECURE>` 开关。易错点一：`client_name=` 会让 `redis-py` 在连接时发送 `CLIENT SETNAME`，而 `<REDIS_USER>` 未获 `+client|setname`，会直接触发 `NOPERM`；因此本卡**不设置** `client_name`，`CLIENT LIST` 中该连接的 `name` 字段为空，仅能通过 `addr`、`idle`、`cmd=blmove` 与 `lib-name=redis-py` 观察。易错点二：`socket_timeout` 必须大于 `BLMOVE` 的 15 秒阻塞时间（本卡取 25 秒），否则长轮询会被本地读超时切断。
5. **控制器 `LPUSH` + `LTRIM` + `EXPIRE` 的顺序与语义。** `LPUSH <NS>:tasks:<IMPLANT_ID> <TASK_JSON>` 把新任务插到列表头部，`LTRIM ... 0 <MAX_QUEUE_INDEX>` 截断尾部超出上限的旧任务（列表长度上界为 `<MAX_QUEUE>`），`EXPIRE ... <TTL>` 刷新整个键的过期时间；顺序不能颠倒，否则新任务可能被 `LTRIM` 裁掉或旧 TTL 未刷新。`TTL` 须大于 `BLMOVE` 超时与单次执行耗时之和，本卡要求 `<TTL>` ≥ 20 秒。
6. **`BLMOVE` 原子领取与 `LREM` 精确回执。** `BLMOVE <NS>:tasks:<IMPLANT_ID> <NS>:processing:<IMPLANT_ID> LEFT RIGHT 15` 从 `tasks` 头部弹出并从 `processing` 尾部推入，是原子操作；空队列等待 15 秒后返回 `None`，进入空队列重试（`poll.empty`）。客户端保留 `BLMOVE` 返回的**原始字符串**，执行完成后用 `LREM <NS>:processing:<IMPLANT_ID> 1 <TASK_JSON>` 精确删除一个匹配元素；`LREM` 按序列化字节逐字匹配，若控制器与客户端对 JSON 的空格/键序处理不同则会匹配失败，故本卡全链路只传原始 JSON 字符串，不重新序列化后再 `LREM`。`LREM` 返回 0 记 `ack.missing`（`WARN`）而不使进程退出，因为 `processing` 的 TTL 可能已先一步到期。
7. **任务 ID 幂等与结果回传。** 每个 `TASK_JSON` 含 16 位小写十六进制 `task_id`；客户端用有界缓存（512 条）记录已处理 ID，重复投递时不再执行 `ping`/`echo`，而是复用缓存结果并记 `task.dedup`。结果用 `RPUSH <NS>:results:<IMPLANT_ID> <RESULT_JSON>` 尾部追加并 `EXPIRE ... <TTL>`；控制器用 `LRANGE <NS>:results:<IMPLANT_ID> 0 -1` 读取后逐条 `LREM ... 1 <RESULT_JSON>` 消费（不用 `LTRIM key 1 0` 整表清空，以免删掉读取期间并发写入的新结果）。`RESULT_JSON` 只含 `v`、`type`、`task_id`、`rc`、`err`、`data`、`ts`，不含凭据、载荷原文或私钥。
8. **空队列重试、断线退避与错误分类。** `BLMOVE` 返回 `None` 是正常空转，按 `DEBUG` 记 `poll.empty` 并继续下一轮；`redis.exceptions.AuthenticationError` 或 `ResponseError` 含 `NOAUTH`/`WRONGPASS`/`NOPERM` 归 `E_AUTH`/`E_PERM`（4）并终止，不无限重试；`ConnectionError`/`TimeoutError` 按 1→2→4…封顶 120 秒指数退避，连续 8 次失败退出 2（`E_NET`）；`OOM` 归 `E_INTERNAL`（2）；`--max-seconds` 到点或 Ctrl+C 正常退出 0。`--run` 与 `--controller` 四选一模式互斥，未选或多选按 `E_ARG`（1）退出。
9. **检测观测与 ATT&CK 对应关系。**出站 TLS 到 `<REDIS_TLS_PORT>` 的自定义端口、服务端证书指纹与自建 CA 签发链是首层网络特征；测试实例 `ACL LOG` 记录失败认证与命令拒绝（含 `NOPERM` 与键名），`CLIENT LIST`/`INFO clients` 可见长连接、来源地址、`idle`、`cmd=blmove` 与 `lib-name=redis-py`；测试实例启用 `MONITOR` 或 slowlog 可见 `BLMOVE`/`LPUSH`/`LREM`/`RPUSH`/`LTRIM`/`EXPIRE` 的固定模式与 `<NS>:{tasks,processing,results}:<IMPLANT_ID>` 键前缀。`MONITOR` 会输出命令明文且影响性能，仅限测试实例短时开启；`ACL LOG`/`CLIENT LIST`/`MONITOR` 均需管理员权限。对应 ATT&CK：`T1071`（Application Layer Protocol，应用层协议承载 C2）与 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，TLS 加密通道）。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02 第 2.4 节；其余 14 个按本清单行与 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（D02/D18 总表由维护者登记合并，本卡不修改公共文件）。`<REDIS_PASS>` 为 `secret` 类型，只经 `CSKF_REDIS_PASS` 或运行时输入注入，JSON 示例留空、不写真实口令、不打印到日志或命令行进程列表。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<REDIS_HOST>`（本卡新增） | host，默认 `127.0.0.1` | `redis_host` | `CSKF_REDIS_HOST` | `--redis-host` | Redis TLS 监听 `bind` 与客户端连接地址；1–253 字符 `[A-Za-z0-9.-]`，不含 scheme、端口与路径；默认仅回环 |
| `<REDIS_TLS_PORT>`（本卡新增） | uint16，默认 `6380` | `redis_tls_port` | `CSKF_REDIS_TLS_PORT` | `--redis-tls-port` | `tls-port` 与客户端连接端口，1–65535；`port 0` 关闭明文端口，6380 避开默认 6379 |
| `<NS>`（本卡新增） | string，默认 `cskf-lab` | `ns` | `CSKF_NS` | `--ns` | 普通缓存命名空间伪装练习；`^[A-Za-z0-9_-]{1,32}$`，不冒用第三方真实前缀 |
| `<IMPLANT_ID>`（本卡新增） | string，默认 `a1b2c3d4e5f60718` | `implant_id` | `CSKF_IMPLANT_ID` | `--implant-id` | 通道实例标识与日志 `session_id`；`^[0-9a-f]{16}$`，规避 ACL glob 元字符 |
| `<REDIS_USER>`（本卡新增） | string，默认 `cskf-lab-user` | `redis_user` | `CSKF_REDIS_USER` | `--redis-user` | ACL 用户名；`^[A-Za-z0-9_-]{1,64}$`，只用最小权限账号 |
| `<REDIS_PASS>`（本卡新增） | secret，默认空（`/run`、`/controller` 必填） | `redis_pass` | `CSKF_REDIS_PASS` | `--redis-pass`（不推荐，进程列表可见） | ACL 用户口令；`^[A-Za-z0-9._~-]{16,128}$`；仅运行时注入，日志固定脱敏，测试后轮换 |
| `<CA_PEM>`（本卡新增） | path，默认 `./certs/ca.crt` | `ca_pem` | `CSKF_CA_PEM` | `--ca-pem` | 自建测试 CA 证书 PEM；`tls-ca-cert-file` 与 `ssl_ca_certs`、`redis-cli --cacert` 共用 |
| `<SERVER_CERT>`（本卡新增） | path，默认 `./certs/server.crt` | `server_cert` | `CSKF_SERVER_CERT` | `--server-cert` | Redis 服务端证书 PEM，写入 `tls-cert-file`；SAN 须匹配 `<REDIS_HOST>` |
| `<SERVER_KEY>`（本卡新增） | path，默认 `./certs/server.key` | `server_key` | `CSKF_SERVER_KEY` | `--server-key` | Redis 服务端私钥 PEM，写入 `tls-key-file`；仅当前用户或 Redis 运行用户可读，不提交 |
| `<CLIENT_CERT>`（本卡新增） | path，默认 `./certs/client.crt` | `client_cert` | `CSKF_CLIENT_CERT` | `--client-cert` | 测试客户端证书 PEM，由 `<CA_PEM>` 签发；`ssl_certfile` 与 `redis-cli --cert` 共用 |
| `<CLIENT_KEY>`（本卡新增） | path，默认 `./certs/client.key` | `client_key` | `CSKF_CLIENT_KEY` | `--client-key` | 测试客户端私钥 PEM，由 `<CA_PEM>` 签发；`ssl_keyfile` 与 `redis-cli --key` 共用，不提交 |
| `<TTL>`（本卡新增） | uint32 秒，默认 `300`，范围 20–86400 | `ttl` | `CSKF_TTL` | `--ttl` | `EXPIRE` 的键过期秒数；须大于 `BLMOVE` 15 秒超时与单次执行耗时之和 |
| `<MAX_QUEUE>`（本卡新增） | uint32，默认 `64`，范围 1–10000 | `max_queue` | `CSKF_MAX_QUEUE` | `--max-queue` | `LTRIM ... 0 <MAX_QUEUE_INDEX>` 的 `tasks` 队列长度上限，结果队列回传时亦按此上限截断 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`；显式指定但不存在退出 1 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不输出；`poll.empty` 为 `DEBUG` |

本卡自有命令行开关（非 D02 占位符）：`--selftest`（纯标准库内存自检，不导入 `redis-py`、不联网、不读写磁盘）、`--emit-config <DIR>`（写出 `redis.conf` 与 `users.acl`）、`--controller`（下发任务并回收结果）、`--run`（客户端长轮询），四种模式必须四选一，未指定或多选按 `E_ARG` 退出 1；`--task-json '<TASK_JSON>'`（控制器下发的任务 JSON 字符串，缺省生成 `ping` 测试任务）、`--max-seconds <N>`（`--run`/`--controller` 持续时间，1–86400，0 表示直到 Ctrl+C，默认 30）、`--acl-dryrun`（控制器写任务前逐条校验 ACL 授权）、`--admin-user`（仅配合 `--acl-dryrun`，指定持 `+acl` 的靶场管理员账号）、`--help`（退出 0）。管理员口令固定读 `CSKF_REDIS_ADMIN_PASS` 并通过 `REDISCLI_AUTH` 传给 `redis-cli`，不写入配置文件与源码。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值常量（D02 默认宏层）」。错误归类：未知参数/缺值、模式多选、占位符格式/范围/路径/枚举非法、显式 `--config` 不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符、环境变量整数解析失败退出 3（`E_VERIFY`）；配置读取被拒或生成文件被拒退出 4（`E_PERM`）；配置读取其他 I/O 错误归 `E_INTERNAL`（2）；`--run`/`--controller` 未注入 `<REDIS_PASS>` 按必填项缺失退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成或回环测试值，不含证书内容、口令与令牌）：

```json
{
  "redis_host": "127.0.0.1",
  "redis_tls_port": 6380,
  "ns": "cskf-lab",
  "implant_id": "a1b2c3d4e5f60718",
  "redis_user": "cskf-lab-user",
  "redis_pass": "",
  "ca_pem": "./certs/ca.crt",
  "server_cert": "./certs/server.crt",
  "server_key": "./certs/server.key",
  "client_cert": "./certs/client.crt",
  "client_key": "./certs/client.key",
  "ttl": 300,
  "max_queue": 64,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`redis_pass` 留空，运行时由 `CSKF_REDIS_PASS` 注入；证书与私钥放在独立 `certs/` 目录且私钥仅当前用户与 Redis 运行用户可读，用完删除配置、证书与 ACL 副本，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生网络流量；JSON 只含路径、命名空间与数值，若误把口令或私钥写入配置会被磁盘审计、备份或 EDR 文件内容扫描看到，故本卡禁止在 JSON 中提供口令字段值。

`--emit-config ./lab-redis` 生成的 `redis.conf` 与 `users.acl` 示例（由 `render_redis_conf`/`render_acl` 按配置渲染，路径相对 Redis 启动工作目录）：

```conf
# generated by redis_list_channel.py --emit-config
bind 127.0.0.1
port 0
tls-port 6380
tls-cert-file ./certs/server.crt
tls-key-file ./certs/server.key
tls-ca-cert-file ./certs/ca.crt
tls-auth-clients yes
tls-protocols "TLSv1.2 TLSv1.3"
aclfile ./lab-redis/users.acl
maxmemory-policy noeviction
loglevel notice
```
条件：仅在隔离靶场；`bind` 取 `<REDIS_HOST>`（默认回环），`port 0` 关闭明文端口，跨机测试须在防火墙限定测试客户端网段访问 `<REDIS_TLS_PORT>`；证书路径含空白或 `..` 时配置校验退出 1。
检测/噪声：`redis.conf` 写盘会被文件完整性监控记录，启动日志出现 `ACL loaded from file` 与 TLS 监听信息；测试前先确认 6380 未被既有实例占用。

ACL 示例由 `--emit-config` 与 `redis.conf` 一同写出，仅授予最小权限账号三个键前缀与十条命令：

```acl
user default off
user cskf-lab-user on ><REDIS_PASS> ~cskf-lab:tasks:a1b2c3d4e5f60718:* ~cskf-lab:processing:a1b2c3d4e5f60718:* ~cskf-lab:results:a1b2c3d4e5f60718:* +ping +quit +blmove +lrem +lpush +rpush +lrange +ltrim +expire +ttl
```
条件：仅在隔离靶场；`users.acl` 中的 `<REDIS_PASS>` 由 `CSKF_REDIS_PASS` 渲染为实际测试口令，文件权限设为 0600（POSIX）且仅当前用户可读；打包安装时把 `aclfile` 改为 `/etc/redis/users.acl` 并同步调整工作目录或证书绝对路径。`ACL DRYRUN`/`MONITOR`/`ACL LOG`/`CLIENT LIST` 需另设持 `+acl` 等权限的回环管理员账号，该账号不写入生成的 `users.acl`，测试后连同测试用户一并删除。
检测/噪声：`port 0` 与 `tls-port` 使所有通道流量集中在单一 TLS 端口；`redis.conf` 与 `users.acl` 写盘会被文件完整性监控记录，测试中不得把真实口令或真实私钥写进这两个文件；启动日志出现 `ACL loaded from file` 与 TLS 监听信息。

任务与结果 JSON 示例（`<TASK_JSON>` 与 `<RESULT_JSON>`，`task_id` 为 16 位小写十六进制）：

```json
{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"ping"}
```
条件：任务只能由持 `LPUSH` 权限的测试操作端或控制器写入；客户端只接受 `ping` 与不超过 8192 字符的 `echo`；`task_id` 必须匹配 `^[0-9a-f]{16}$`，`v` 必须为 1；`LREM` 使用 `BLMOVE` 返回的原始字符串，故任务 JSON 序列化后不再改写。
检测/噪声：测试实例 `MONITOR` 与 slowlog 可见 `LPUSH` 参数及 `<NS>:tasks:<IMPLANT_ID>` 键前缀；载荷为 UTF-8 JSON 且不含凭据。

对应的结果 JSON 示例（由客户端 `RPUSH` 回传）：

```json
{"v":1,"type":"result","task_id":"0f1e2d3c4b5a6978","rc":0,"err":"E_OK","data":"pong","ts":1797984000000}
```
条件：客户端执行后用 `LREM` 清理 `processing` 键，再 `RPUSH` 结果并刷新 `<TTL>`；控制器用 `LRANGE 0 -1` 读取后逐条 `LREM` 消费。
检测/噪声：测试实例 `MONITOR` 与 slowlog 可见 `LREM`/`RPUSH` 及 `<NS>:results:<IMPLANT_ID>` 键前缀；载荷不含凭据，实际场景应视为通道元数据而非敏感数据。
检测/噪声：测试实例 `MONITOR` 与 slowlog 可见 `LPUSH`/`BLMOVE`/`LREM`/`RPUSH` 的参数及 `<NS>:{tasks,processing,results}:<IMPLANT_ID>` 键前缀；载荷为 UTF-8 JSON，不含凭据；若被用于真实场景应视为通道元数据而非敏感数据。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `redisc2`）、`event`、`session_id`（`<IMPLANT_ID>` 或空串）、`task_id`（16 位小写十六进制或 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`、`bytes`、`duration_ms`；单条 ≤4 KiB。主要事件：`config.loaded`、`config.unknown`、`emit.config`、`emit.acl`、`selftest.begin`、`selftest.ok`、`acl.dryrun`、`controller.enqueue`、`controller.result`、`controller.done`、`connect.attempt`、`connect.ok`、`poll.empty`、`task.recv`、`task.dedup`、`task.rejected`、`task.done`、`ack.missing`、`result.published`、`disconnect`、`reconnect.scheduled`、`run.done`、`fatal`。以下为虚构时间戳与示意数值的日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"redisc2","event":"config.loaded","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"mode=run host=127.0.0.1 port=6380 ns=cskf-lab ttl=300 max_queue=64 log_level=INFO tls=mtls"}
{"ts":"2026-12-23T08:00:00.250Z","level":"INFO","component":"redisc2","event":"connect.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"TLS mTLS handshake ok user=cskf-lab-user","remote_addr":"127.0.0.1:6380"}
{"ts":"2026-12-23T08:00:01.000Z","level":"INFO","component":"redisc2","event":"task.recv","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"BLMOVE task command=ping","remote_addr":"127.0.0.1:6380","bytes":56}
{"ts":"2026-12-23T08:00:01.006Z","level":"INFO","component":"redisc2","event":"result.published","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"RPUSH result ttl=300","remote_addr":"127.0.0.1:6380","bytes":112,"duration_ms":6}
{"ts":"2026-12-23T08:00:16.010Z","level":"DEBUG","component":"redisc2","event":"poll.empty","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"BLMOVE timeout=15 empty queue; retry","remote_addr":"127.0.0.1:6380"}
{"ts":"2026-12-23T08:00:45.000Z","level":"WARN","component":"redisc2","event":"disconnect","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"connection lost","err":"E_NET: ConnectionError","remote_addr":"127.0.0.1:6380"}
{"ts":"2026-12-23T08:00:45.020Z","level":"WARN","component":"redisc2","event":"reconnect.scheduled","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"reconnect in 1.0s source=backoff","err":"E_NET: reconnect","remote_addr":"127.0.0.1:6380"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。示例中的字节数、耗时与 `ts` 均为示意值，实际 `task_id` 与结果载荷以测试输入为准。
检测/噪声：本卡 JSONL 是进程自产记录而非 Redis 或系统遥测；行内不含 `<REDIS_PASS>`、证书/私钥内容、任务载荷原文或完整结果正文，只记键方向、`task_id`、长度与结果码。自产日志无告警不代表流量未被记录：Redis `ACL LOG`、`MONITOR`、出口防火墙与 TLS 终止侧仍各自留有记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--emit-config` 成功写出；`--controller`/`--run` 达到 `--max-seconds` 或收到 Ctrl+C 正常退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选模式；未知参数或缺值；任何占位符格式/范围/枚举/路径非法；显式 `--config` 不存在或指向非文件；`--run`/`--controller` 未注入 `<REDIS_PASS>`；任务 JSON 参数类错误写入结果 `rc=1` 不使进程退出 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 连接拒绝、重置、TLS 握手网络失败、断线重连连续 8 次失败（`E_NET`）；`BLMOVE`/连接本地超时（`E_TIMEOUT`）；Redis `OOM`、配置读写其他 I/O 错误、未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_VERSION` | 配置 JSON 语法/编码/重复键/顶层非对象/超 1 MiB（`E_JSON`）；环境变量数字解析失败或 JSON 字段类型不符（`E_VERIFY`）；任务或结果 JSON 超 64 KiB（`E_FRAME`）或 `v` 不符（`E_VERSION`）写入结果 `rc=3`；`--selftest` 断言失败归 `E_VERIFY` |
| 4 | `E_PERM` / `E_AUTH` | `NOAUTH`/`WRONGPASS`/`NOPERM`、`ACL DRYRUN` 返回拒绝或管理员鉴权失败（`E_AUTH`/`E_PERM`）；配置文件、证书、ACL 或输出目录读取/写入 `PermissionError`（`E_PERM`）；TLS 证书链或主机名校验失败归 `E_VERIFY`（3） |

构建：`python3 -m py_compile redis_list_channel.py`（Python 3.11+；`py_compile` 仅用标准库检查 13 段拼合后的语法，不要求本机安装 `redis-py`；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile redis_list_channel.py`）。

校验：`python3 redis_list_channel.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 `redis-py`、不打开套接字、不读写磁盘，用内存模拟核对四层配置合并与校验、`redis.conf`/`users.acl` 渲染、键前缀与 ACL 白名单、控制器/客户端命令序列、任务幂等与结果回传、错误分类与退避；预期 `stdout` 输出 `self-check ok`、退出码 0。隔离靶场另执行 `python3 redis_list_channel.py --emit-config ./lab-redis` 检查生成文件，用自建 CA 与证书启动 Redis 7.2+ 后执行 `redis-cli --tls --cacert <CA_PEM> --cert <CLIENT_CERT> --key <CLIENT_KEY> --user <ADMIN_USER> ACL DRYRUN <REDIS_USER> BLMOVE <KEY> <KEY> LEFT RIGHT 1` 校验授权；`--controller`/`--run` 需另装 `redis-py` 5.x 并准备测试证书。本卡未在编写环境运行，证据状态为 `文档核对`）。

## 代码单元

源码按职责分为 13 段，文件名 `redis_list_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/13 段」的注释即可，保留为普通注释也同样可运行）即得完整单文件程序；所有段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码、通道/载荷/退避边界常量、占位符默认值字典与 `CardError`/`ChannelConfig` 类型。顶层不导入 `redis-py`，保证 `--selftest` 在只装 Python 3.11+ 的离线机器上可运行；`ChannelConfig` 用属性派生三个 List 键名与 ACL glob 前缀，避免在多处重复拼接。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# redis_list_channel.py 第 1/13 段：文件头、导入、常量与受控错误类型
"""Redis List/键空间 C2 通道（R-C2X-126，仅授权隔离靶场教学）。

模式：
  --selftest                 纯标准库内存自检，不导入 redis-py、不联网、不读写磁盘；
  --emit-config <DIR>        生成 redis.conf 与 users.acl；
  --controller               用 redis-py 5.x 下发任务、校验授权并回收结果；
  --run                      用 redis-py 5.x 执行 BLMOVE 长轮询并返回结果。

安全边界：默认只连回环 127.0.0.1:6380 的自建 Redis；任务只执行 ping/echo；
不写真实地址、凭据、密钥；日志不记录任务与结果载荷原文。
"""
from __future__ import annotations

# 顶层只导入标准库；redis-py 在 require_redis() 中延迟导入，--selftest 不依赖它。
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable

# D02 第 5.1 节退出码：0 成功、1 参数、2 网络/远端不可用、3 校验/解析、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 日志组件短名（小写 [a-z0-9_-]+）与级别阈值，默认 INFO。
COMPONENT = "redisc2"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_THRESHOLD = LEVEL_NUM["INFO"]

# 通道边界常量；全部只面向隔离靶场，不引入生产默认值。
MAX_CONFIG_BYTES = 1024 * 1024        # D02 配置文件读取上限 1 MiB
PATH_MAX = 260                        # D02 path 长度上限
TASK_MAX_BYTES = 65536                # 单条任务 JSON 上限，超过归 E_FRAME
RESULT_MAX_BYTES = 65536              # 单条结果 JSON 上限，超过归 E_FRAME
ECHO_MAX_CHARS = 8192                 # echo 教学文本上限，防止超大结果堆积
BLMOVE_TIMEOUT_SEC = 15               # 清单行固定 15 秒阻塞等待
SOCKET_TIMEOUT_SEC = 25               # 必须大于 BLMOVE 超时，避免本地读超时切断长轮询
DEDUP_MAX = 512                       # task_id 缓存条数上限，超出淘汰最早条目
BACKOFF_MIN_SEC = 1.0                 # 指数退避起点
BACKOFF_MAX_SEC = 120.0               # 指数退避上限
MAX_RECONNECT_FAILURES = 8            # 连续失败上限，达到后退出 2
DEFAULT_MAX_SECONDS = 30              # --controller/--run 默认持续时间；0 表示直到 Ctrl+C
DEFAULT_EMIT_DIR = "./lab-redis"      # --emit-config 默认输出目录
DEFAULT_CONFIG_FILE = "./cskf.json"   # D02 配置默认路径
DRYRUN_TIMEOUT_SEC = 10               # 单条 redis-cli ACL DRYRUN 超时

# 占位符格式约束；<NS> 与 <IMPLANT_ID> 排除 Redis ACL glob 元字符 * ? [ ] \。
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
NS_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
ID_RE = re.compile(r"^[0-9a-f]{16}$")
USER_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PASS_RE = re.compile(r"^[A-Za-z0-9._~-]{16,128}$")

# ACL 授予的十条命令，供自检核对渲染结果与 DRYRUN 序列；与清单行逐字一致。
ACL_COMMANDS = ("ping", "quit", "blmove", "lrem", "lpush", "rpush",
                "lrange", "ltrim", "expire", "ttl")

# 第 4 层默认值：只指向回环与 ./certs 测试路径，不含真实地址、证书内容与凭据。
DEFAULTS: dict[str, Any] = {
    "redis_host": "127.0.0.1",
    "redis_tls_port": 6380,
    "ns": "cskf-lab",
    "implant_id": "a1b2c3d4e5f60718",
    "redis_user": "cskf-lab-user",
    "redis_pass": "",                  # secret 类型：留空表示必须运行时注入
    "ca_pem": "./certs/ca.crt",
    "server_cert": "./certs/server.crt",
    "server_key": "./certs/server.key",
    "client_cert": "./certs/client.crt",
    "client_key": "./certs/client.key",
    "ttl": 300,
    "max_queue": 64,
    "log_level": "INFO",
}
INT_FIELDS = frozenset({"redis_tls_port", "ttl", "max_queue"})
PATH_FIELDS = frozenset({"ca_pem", "server_cert", "server_key",
                         "client_cert", "client_key"})
MODES = ("selftest", "emit-config", "controller", "run")


class CardError(Exception):
    """受控错误类型：code 为 D02 退出码 0–4，short_code 为 E_* 短码，detail 写入 err 字段。"""

    def __init__(self, code: int, short_code: str, detail: str) -> None:
        # 参数由本卡内部构造；转入 main 统一写 fatal 日志并返回 code。
        super().__init__(detail)
        self.code = code
        self.short_code = short_code
        self.detail = detail


@dataclass
class ChannelConfig:
    """合并与校验后的最终配置；属性派生三个键名与 ACL 模式，供控制器与客户端共用。"""

    redis_host: str
    redis_tls_port: int
    ns: str
    implant_id: str
    redis_user: str
    redis_pass: str
    ca_pem: str
    server_cert: str
    server_key: str
    client_cert: str
    client_key: str
    ttl: int
    max_queue: int
    log_level: str

    @property
    def tasks_key(self) -> str:
        """控制器 LPUSH/BLMOVE 源键；受 ACL 模式 ~<NS>:tasks:<IMPLANT_ID>:* 约束。"""
        return f"{self.ns}:tasks:{self.implant_id}"

    @property
    def processing_key(self) -> str:
        """客户端 BLMOVE 目标键与 LREM 清理键；LREM 使用 BLMOVE 返回的原始字符串。"""
        return f"{self.ns}:processing:{self.implant_id}"

    @property
    def results_key(self) -> str:
        """客户端 RPUSH 结果键与控制器 LRANGE/LREM 消费键。"""
        return f"{self.ns}:results:{self.implant_id}"

    @property
    def remote_addr(self) -> str:
        """D02 日志 remote_addr 字段；只记 IP:端口，不含 userinfo 与 scheme。"""
        return f"{self.redis_host}:{self.redis_tls_port}"
```
条件：见卡头前提；本段只需 Python 3.11+ 标准库，`--selftest` 不依赖 `redis-py`；所有默认值仅用于回环靶场。
检测/噪声：无独立行为，随主流程（配置加载、模式执行）触发；本段只有声明与常量，不打开套接字、不写文件。

### 2. 日志输出与严格 JSON 辅助

本段实现 D02 第 4 节的 JSON Lines 日志输出与严格 JSON 编解码辅助：`utc_now` 生成 RFC 3339 UTC 毫秒时间戳，`emit_log` 按级别阈值向 `stderr` 写固定字段行，`strict_json_loads` 拒绝重复键与 `NaN`/`Infinity`，`strict_json_dumps` 产出无换行的紧凑 UTF-8 JSON。

```python
# redis_list_channel.py 第 2/13 段：日志输出与严格 JSON 辅助
# utc_now：返回 RFC 3339 UTC 毫秒时间戳（带 Z）；输入无，输出形如 2026-12-23T08:00:00.123Z。
def utc_now() -> str:
    """生成 D02 要求的 UTC 毫秒时间戳，不使用本地时区以免跨机对齐失败。"""
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def _emit(level: str, event: str, rc: int, msg: str,
          session_id: str = "", task_id: str = "",
          err: str | None = None, remote_addr: str | None = None,
          bytes_count: int | None = None, duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一行 JSONL；固定字段必出，不适用可选项省略。"""
    # 低于配置阈值的日志直接丢弃；级别表在第 1 段定义。
    if LEVEL_NUM[level] < LOG_THRESHOLD:
        return
    # 单行 msg 不超过 256 字符，err 不超过 256 字符，防止异常文本破坏日志结构。
    row: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": COMPONENT,
        "event": event, "session_id": session_id, "task_id": task_id,
        "rc": rc, "msg": msg[:256].replace("\n", " "),
    }
    # 可选字段只在有值时写入，不写 null 占位；bytes=0 是合法值。
    for key, val in (("err", err), ("remote_addr", remote_addr),
                     ("bytes", bytes_count), ("duration_ms", duration_ms)):
        if val is not None:
            row[key] = str(val)[:256] if key == "err" else val
    # json.dumps 保证单行 UTF-8；ensure_ascii=False 保留中文短句可读性。
    sys.stderr.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def emit_log(level: str, event: str, rc: int, msg: str, **kwargs: Any) -> None:
    """日志入口；统一收口可选字段，调用方只传本节定义的合法键。"""
    # 不传递未知字段，避免日志格式偏离 D02 固定字段集合。
    allowed = {"session_id", "task_id", "err", "remote_addr", "bytes_count", "duration_ms"}
    filtered = {k: v for k, v in kwargs.items() if k in allowed}
    _emit(level, event, rc, msg, **filtered)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：发现重复 JSON 键即抛 E_JSON，避免同名键覆盖绕过校验。"""
    # 用字典累积并检查键是否已存在，重复键属于非法配置输入。
    out: dict[str, Any] = {}
    for key, val in pairs:
        if key in out:
            raise CardError(EXIT_VERIFY, "E_JSON", "duplicate JSON key")
        out[key] = val
    return out


def _reject_constant(token: str) -> Any:
    """parse_constant：拒绝 NaN/Infinity/-Infinity，RFC 8259 不允许这些字面量。"""
    # json.loads 仅对这些非标准常量回调本函数，统一归 E_JSON。
    raise CardError(EXIT_VERIFY, "E_JSON", f"invalid JSON constant: {token}")


def strict_json_loads(text: str) -> Any:
    """解析严格 UTF-8 JSON 文本；语法错、重复键或非标准常量抛 CardError(3, E_JSON)。"""
    # 先捕获解释器层 JSONDecodeError，再透传本卡在钩子中抛出的 CardError。
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                          parse_constant=_reject_constant)
    except CardError:
        raise
    except (ValueError, TypeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "invalid JSON syntax") from exc


def strict_json_dumps(obj: Any) -> str:
    """序列化紧凑 UTF-8 JSON；allow_nan=False 与 loads 的严格口径对齐。"""
    # 不使用缩进，保证单行载荷与 D02 日志格式稳定。
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
```
条件：见卡头前提；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，日志按 `LOG_THRESHOLD` 过滤。
检测/噪声：日志为本程序自产记录而非系统遥测；`emit_log` 不输出 `<REDIS_PASS>`、证书私钥或任务/结果载荷原文，`msg` 截断到 256 字符且不含换行。

### 3. 命令行解析与四层配置合并

本段定义 `CliOptions`、`parse_args` 与 `load_config`：按 D02 第 2.1 节实现「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」四层合并，显式 `--config` 不存在按 `E_ARG` 退出 1，默认配置缺失跳过文件层，JSON 异常按 `E_JSON` 退出 3，未知字段仅在 `config.loaded` 后记 `WARN` 数量而不打印键名或值。

```python
# redis_list_channel.py 第 3/13 段：命令行解析与四层配置合并
@dataclass
class CliOptions:
    """命令行选项容器；placeholder 字段为 None 表示该层未提供覆盖值。"""

    mode: str
    config: str | None
    emit_dir: str
    overrides: dict[str, Any]
    task_json: str | None
    max_seconds: int
    acl_dryrun: bool
    admin_user: str | None


def _coerce(field_name: str, raw: Any) -> Any:
    """把环境变量或命令行传入的字符串按字段类型转换；失败按 E_VERIFY(3) 或 E_ARG(1)。"""
    # 数字字段按十进制解析，redis-py 与配置文件口径一致不接受十六进制或空串。
    if field_name in INT_FIELDS:
        if isinstance(raw, bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{field_name}: bool is not integer")
        try:
            return int(raw, 10) if isinstance(raw, str) else int(raw)
        except (ValueError, TypeError) as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{field_name}: invalid integer") from exc
    # 其余字段必须是字符串；命令行与环境变量不解析 JSON 对象。
    if not isinstance(raw, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{field_name}: expected string")
    return raw


def parse_args(argv: list[str]) -> CliOptions:
    """解析命令行参数并返回 CliOptions；未知参数、缺值或模式冲突抛 CardError(1, E_ARG)。"""
    # 关闭 argparse 自带 --help，统一 --help 退出 0 并记 E_OK。
    ap = argparse.ArgumentParser(prog="redis_list_channel.py", add_help=False)
    ap.add_argument("--help", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--emit-config", metavar="DIR", default=None)
    ap.add_argument("--controller", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--config", default=None)
    # 14 个占位符对应的命令行覆盖项；--redis-pass 不推荐使用，仅作隔离靶场便利入口。
    for key in DEFAULTS:
        ap.add_argument("--" + key.replace("_", "-"), default=None)
    ap.add_argument("--task-json", default=None)
    ap.add_argument("--max-seconds", default=None)
    ap.add_argument("--acl-dryrun", action="store_true")
    ap.add_argument("--admin-user", default=None)
    # argparse 失败时抛出 SystemExit(2)，按 D02 归为参数错误退出码 1。
    try:
        ns = ap.parse_args(argv)
    except SystemExit as exc:
        raise CardError(EXIT_ARG, "E_ARG", "invalid command line") from exc
    # --help 优先返回，模式计数为 0 时由调用方打印用法并退出 0。
    if ns.help:
        return CliOptions("help", ns.config, DEFAULT_EMIT_DIR, {}, None, 0, False, None)
    # 四种模式必须四选一，避免同一进程既下发又消费造成自环假阳性。
    chosen = [name for name, flag in (("selftest", ns.selftest),
                                      ("emit-config", ns.emit_config is not None),
                                      ("controller", ns.controller), ("run", ns.run)) if flag]
    if len(chosen) != 1:
        raise CardError(EXIT_ARG, "E_ARG", "select exactly one mode")
    # 数字开关在解析阶段校验范围，越界直接拒绝，不带入运行期。
    max_seconds = DEFAULT_MAX_SECONDS
    if ns.max_seconds is not None:
        try:
            max_seconds = int(ns.max_seconds, 10)
        except ValueError as exc:
            raise CardError(EXIT_ARG, "E_ARG", "--max-seconds: invalid integer") from exc
        if max_seconds < 0 or max_seconds > 86400:
            raise CardError(EXIT_ARG, "E_ARG", "--max-seconds: out of range 0..86400")
    # 仅收集本层显式提供的占位符覆盖值，None 表示交由下一层决定。
    overrides = {k: getattr(ns, k) for k in DEFAULTS if getattr(ns, k) is not None}
    emit_dir = ns.emit_config if ns.emit_config is not None else DEFAULT_EMIT_DIR
    return CliOptions(chosen[0], ns.config, emit_dir, overrides,
                      ns.task_json, max_seconds, ns.acl_dryrun, ns.admin_user)


def load_config(options: CliOptions) -> tuple[dict[str, Any], int, bool]:
    """按四层优先级合并配置；返回 (合并字典, 未知字段数, 是否显式指定配置路径)。"""
    # 入口路径优先级：--config > CSKF_CONFIG > 默认 ./cskf.json。
    env_config = os.environ.get("CSKF_CONFIG")
    explicit = options.config is not None or env_config is not None
    cfg_path = options.config or env_config or DEFAULT_CONFIG_FILE
    merged = DEFAULTS.copy()
    unknown_count = 0
    # 文件层：显式不存在按 E_ARG；默认不存在跳过；读取权限拒绝按 E_PERM。
    if explicit or os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "rb") as fh:
                raw = fh.read(MAX_CONFIG_BYTES + 1)
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
        except FileNotFoundError as exc:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config not found") from exc
        except OSError as exc:
            raise CardError(EXIT_NET, "E_INTERNAL", "config read failed") from exc
        # 超出 1 MiB 直接拒绝，避免把大文件当成配置解析。
        if len(raw) > MAX_CONFIG_BYTES:
            raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", "config is not UTF-8") from exc
        # UTF-8 BOM 在 RFC 8259 中非法，显式拒绝而不是静默剥离。
        if text.startswith("\ufeff"):
            raise CardError(EXIT_VERIFY, "E_JSON", "config has UTF-8 BOM")
        obj = strict_json_loads(text)
        if not isinstance(obj, dict):
            raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be object")
        # 只读取本卡声明的字段，未知字段计数并在 config.loaded 后告警，不打印其值。
        for key, val in obj.items():
            if key in DEFAULTS:
                if not isinstance(val, (str, int)) or isinstance(val, bool):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key}: invalid JSON field type")
                merged[key] = _coerce(key, val)
            else:
                unknown_count += 1
    # 环境变量层：CSKF_<FIELD_UPPER>，空串视为未设置（D02 secret 空值语义）。
    for key in DEFAULTS:
        env_val = os.environ.get("CSKF_" + key.upper())
        if env_val:
            merged[key] = _coerce(key, env_val)
    # 命令行层：优先级最高；类型转换失败仍归 E_VERIFY，范围校验留给 validate_config。
    for key, val in options.overrides.items():
        merged[key] = _coerce(key, val)
    return merged, unknown_count, explicit
```
条件：见卡头前提；显式 `--config` 或 `CSKF_CONFIG` 指向不存在文件退出 1，权限拒绝退出 4；`--help` 不读取磁盘配置。
检测/噪声：读取本地配置不产生 Redis 连接；`config.loaded` 只记合并后的非敏感字段与模式，`config.unknown` 只记未知字段数量，不打印键名、值或 `<REDIS_PASS>`。

### 4. 配置校验与派生键名

本段实现 `validate_config`：把第 3 段合并出的字典逐项按类型、格式与边界校验，再构造 `ChannelConfig`；同时提供 `require_secret` 检查 `<REDIS_PASS>` 已在运行时注入。校验失败按 D02 归 `E_ARG`（1）而非进入建连阶段，避免半配置连接触发服务端 `ACL LOG` 噪声。

```python
# redis_list_channel.py 第 4/13 段：配置校验与派生键名
def _validate_path(field_name: str, value: str) -> None:
    """校验证书等路径字段：长度 ≤260、无空白/控制字符、无 .. 段、不以 - 开头。"""
    # 空白会破坏 redis.conf 分词与 redis-cli 参数解析，.. 防止越出工作目录。
    if not value or len(value) > PATH_MAX or any(c.isspace() or ord(c) < 32 for c in value):
        raise CardError(EXIT_ARG, "E_ARG", f"{field_name}: invalid path")
    # 以 - 开头的路径会被 redis-cli 误判为选项，显式拒绝。
    if value.startswith("-") or ".." in value.replace("\\", "/").split("/"):
        raise CardError(EXIT_ARG, "E_ARG", f"{field_name}: unsafe path")


def validate_config(merged: dict[str, Any], mode: str) -> ChannelConfig:
    """校验最终合并值并返回 ChannelConfig；任何非法值抛 CardError(1, E_ARG)。"""
    # 主机名只允许回环/隔离地址的字符集合，不含 scheme、端口与路径。
    host = merged["redis_host"]
    if not HOST_RE.fullmatch(host) or host.startswith(("-", ".")) or host.endswith(("-", ".")) or ".." in host:
        raise CardError(EXIT_ARG, "E_ARG", "redis_host: invalid host")
    # 端口、TTL 与队列长度按各自边界校验；TTL 必须覆盖 15 秒 BLMOVE 超时。
    if not 1 <= merged["redis_tls_port"] <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", "redis_tls_port: out of range 1..65535")
    if not 20 <= merged["ttl"] <= 86400:
        raise CardError(EXIT_ARG, "E_ARG", "ttl: out of range 20..86400")
    if not 1 <= merged["max_queue"] <= 10000:
        raise CardError(EXIT_ARG, "E_ARG", "max_queue: out of range 1..10000")
    # 命名空间与实例 ID 排除 ACL glob 元字符，避免键模式越权。
    if not NS_RE.fullmatch(merged["ns"]):
        raise CardError(EXIT_ARG, "E_ARG", "ns: invalid namespace")
    if not ID_RE.fullmatch(merged["implant_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "implant_id: expected 16 lowercase hex")
    # ACL 用户名与日志级别按白名单校验，口令格式不含空格以防破坏 ACL 行。
    if not USER_RE.fullmatch(merged["redis_user"]):
        raise CardError(EXIT_ARG, "E_ARG", "redis_user: invalid user name")
    if merged["log_level"] not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level: invalid enum")
    if merged["redis_pass"] and not PASS_RE.fullmatch(merged["redis_pass"]):
        raise CardError(EXIT_ARG, "E_ARG", "redis_pass: invalid character set or length")
    # 五条证书/私钥路径逐项检查；私钥内容不在本程序读取范围内。
    for key in sorted(PATH_FIELDS):
        _validate_path(key, merged[key])
    # secret 字段在 controller/run 模式必填；selftest 用合成口令，emit-config 亦需渲染 ACL。
    if mode in ("controller", "run", "emit-config") and not merged["redis_pass"]:
        raise CardError(EXIT_ARG, "E_ARG", "redis_pass: inject via CSKF_REDIS_PASS")
    # dataclass 构造只接受已声明字段，防止合并字典带入未知键。
    return ChannelConfig(**{k: merged[k] for k in DEFAULTS})


def require_secret(cfg: ChannelConfig) -> None:
    """二次确认 secret 已注入；仅在运行期网络动作前调用，避免日志脱敏口径漂移。"""
    # emit-config 已把口令写入 0600 的 users.acl；controller/run 需要口令建连。
    if not cfg.redis_pass:
        raise CardError(EXIT_ARG, "E_ARG", "redis_pass: missing secret")


def check_acl_patterns(cfg: ChannelConfig) -> bool:
    """核对三个键名是否全部落在 ACL 白名单模式内；供 --selftest 与渲染前自检使用。"""
    # Redis ACL  glob 以 : 结尾通配后缀；三段前缀与生成键逐一比对。
    patterns = (f"{cfg.ns}:tasks:{cfg.implant_id}:*",
                f"{cfg.ns}:processing:{cfg.implant_id}:*",
                f"{cfg.ns}:results:{cfg.implant_id}:*")
    keys = (cfg.tasks_key, cfg.processing_key, cfg.results_key)
    # 每个模式用 fnmatch 语义的简化前缀匹配，避免依赖第三方 ACL 解析器。
    return all(key.startswith(pat[:-1]) for pat, key in zip(patterns, keys))
```
条件：见卡头前提；`--emit-config`/`--controller`/`--run` 均须通过 `CSKF_REDIS_PASS` 注入测试口令，`--selftest` 使用内存合成值。
检测/噪声：无独立网络行为，随配置合并触发；校验在连接前完成，非法配置不向 Redis 发送任何命令，因此不会在 `ACL LOG` 中留下认证失败记录。

### 5. `redis.conf` 与 `users.acl` 渲染与写出

本段按清单行渲染 `redis.conf`（`port 0`、`tls-port`、`tls-cert-file`、`tls-key-file`、`tls-ca-cert-file`、`tls-auth-clients yes`、`aclfile`、`maxmemory-policy noeviction`）与 `users.acl`（`user default off` 与最小权限用户），`emit_config_files` 将其写到 `--emit-config` 目录并把 ACL 文件权限收紧到 0600。渲染只拼接已校验字段，不把私钥内容写入任何文件。

```python
# redis_list_channel.py 第 5/13 段：redis.conf 与 users.acl 渲染与写出
def render_redis_conf(cfg: ChannelConfig, acl_dir: str = DEFAULT_EMIT_DIR) -> str:
    """返回合法的 redis.conf 文本；路径相对 Redis 启动工作目录，不含真实主机与凭据。"""
    # 关闭明文端口并只绑定回环或隔离地址，所有通道流量集中在 TLS 端口。
    lines = [
        "# generated by redis_list_channel.py --emit-config",
        f"bind {cfg.redis_host}",
        "port 0",
        f"tls-port {cfg.redis_tls_port}",
        f"tls-cert-file {cfg.server_cert}",
        f"tls-key-file {cfg.server_key}",
        f"tls-ca-cert-file {cfg.ca_pem}",
        "tls-auth-clients yes",
        'tls-protocols "TLSv1.2 TLSv1.3"',
        f"aclfile {acl_dir.rstrip('/')}/users.acl",
        "maxmemory-policy noeviction",
        "loglevel notice",
    ]
    # 末尾换行是配置文件常规要求，便于逐行 diff 与审计。
    return "\n".join(lines) + "\n"


def render_acl(cfg: ChannelConfig) -> str:
    """返回合法的 users.acl 文本；口令来自运行时注入，只用三个键前缀与十条命令。"""
    # user default off 关闭默认用户远程登录，杜绝无认证访问。
    lines = ["user default off"]
    # 三条 ~pattern 分别绑定 tasks/processing/results 前缀，与清单行逐字对应。
    patterns = " ".join([
        f"~{cfg.ns}:tasks:{cfg.implant_id}:*",
        f"~{cfg.ns}:processing:{cfg.implant_id}:*",
        f"~{cfg.ns}:results:{cfg.implant_id}:*",
    ])
    # +ping/+quit 用于存活性与优雅断开，其余八条覆盖 List 推送/领取/回执/结果/裁剪/TTL。
    cmds = " ".join("+" + name for name in ACL_COMMANDS)
    # '>' 表示追加明文口令；本文件按 0600 权限保存，测试结束删除并轮换口令。
    lines.append(f"user {cfg.redis_user} on >{cfg.redis_pass} {patterns} {cmds}")
    # 注释给出管理员行范式；本卡不启用，避免客户端凭证明细外扩。
    lines.append("# lab admin (loopback only, add +acl +monitor +client separately):")
    lines.append("# user cskf-lab-admin on ><ADMIN_PASS> ~* +@all")
    return "\n".join(lines) + "\n"


def emit_config_files(cfg: ChannelConfig, out_dir: str) -> tuple[str, str]:
    """写出 redis.conf 与 users.acl；返回两个路径，权限或写入失败抛 CardError。"""
    # 输出目录同样不接受空白、.. 或以 - 开头，防止误写或参数注入。
    _validate_path("emit_dir", out_dir)
    # 先核对生成键名与 ACL 前缀一致，再落盘，避免生成越权 ACL。
    if not check_acl_patterns(cfg):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "key patterns do not match ACL")
    conf_path = os.path.join(out_dir, "redis.conf")
    acl_path = os.path.join(out_dir, "users.acl")
    # 创建目录时遵循当前 umask；失败按权限或 I/O 分类。
    try:
        os.makedirs(out_dir, exist_ok=True)
        # newline="\n" 保证 Windows 与 Linux 生成的配置行尾一致。
        with open(conf_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_redis_conf(cfg, out_dir))
        with open(acl_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_acl(cfg))
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config output denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", "config output failed") from exc
    # POSIX 下收紧 ACL 文件权限；Windows 依赖目录 ACL，chmod 无副作用时忽略失败。
    try:
        os.chmod(acl_path, 0o600)
    except OSError:
        pass
    # 只返回路径，不把 ACL 文本或口令写入日志。
    return conf_path, acl_path
```
条件：见卡头前提；`--emit-config` 已通过 `CSKF_REDIS_PASS` 注入测试口令；生成的 `users.acl` 含该口令，仅用于隔离靶场并须在测试后删除与轮换。
检测/噪声：写盘行为被文件完整性监控记录；`emit.config`/`emit.acl` 日志只记输出路径与键前缀，不含口令与私钥内容；`users.acl` 权限收紧为 0600（POSIX）。

### 6. 载荷编解码与任务 ID 幂等缓存

本段定义 `TASK_JSON` 与 `RESULT_JSON` 的严格解析/构造以及 `DedupCache`：任务只支持 `ping` 与 `echo`，拒绝超长载荷、非法 `task_id` 与未知 `v`；`DedupCache` 以有界字典记录已处理的 `task_id → RESULT_JSON`，保证重复投递不重复执行且命中时复用上次结果字符串。

```python
# redis_list_channel.py 第 6/13 段：载荷编解码与任务 ID 幂等缓存
def make_task_json(command: str, text: str = "", task_id: str | None = None) -> str:
    """构造紧凑 UTF-8 任务 JSON；task_id 省略时由调用方注入，本函数不生成随机凭据。"""
    # task_id 由控制器或调用方提供；缺省用固定 16 位测试十六进制，便于离线自检复现。
    tid = task_id or "0f1e2d3c4b5a6978"
    obj: dict[str, Any] = {"v": 1, "task_id": tid, "command": command}
    # echo 附带文本，ping 不带 text 字段，避免无意义载荷。
    if command == "echo":
        obj["text"] = text
    return strict_json_dumps(obj)


def parse_task_json(raw: str) -> dict[str, Any]:
    """解析并校验 TASK_JSON；超限归 E_FRAME、语法归 E_JSON、版本归 E_VERSION、参数归 E_ARG。"""
    # 先做字节长度上限检查，防止大 JSON 进入解析器造成内存放大。
    if len(raw.encode("utf-8")) > TASK_MAX_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "task payload exceeds 65536 bytes")
    obj = strict_json_loads(raw)
    # 顶层必须是对象，v 固定为 1，避免不同版本任务格式混用。
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "task top level must be object")
    if obj.get("v") != 1:
        raise CardError(EXIT_VERIFY, "E_VERSION", "unsupported task version")
    tid = obj.get("task_id")
    # 任务 ID 只接受 16 位小写十六进制，进入日志与去重缓存前先定形。
    if not isinstance(tid, str) or not ID_RE.fullmatch(tid):
        raise CardError(EXIT_ARG, "E_ARG", "task_id: expected 16 lowercase hex")
    # 只支持 ping 与 echo 两种教学指令，不执行任何系统命令。
    command = obj.get("command")
    if command not in ("ping", "echo"):
        raise CardError(EXIT_ARG, "E_ARG", "command: only ping/echo supported")
    if command == "echo":
        text = obj.get("text")
        if not isinstance(text, str) or len(text) > ECHO_MAX_CHARS:
            raise CardError(EXIT_ARG, "E_ARG", "echo text: invalid or too long")
    return obj


def build_result_json(task_id: str, rc: int, err: str, data: str) -> str:
    """构造 RESULT_JSON；不包含任务原文、口令或载荷，仅回传状态与短文本。"""
    # 结果数据截断到 echo 上限，避免异常分支把超长文本推入结果队列。
    obj = {
        "v": 1, "type": "result", "task_id": task_id,
        "rc": rc, "err": err, "data": data[:ECHO_MAX_CHARS],
        "ts": int(time.time() * 1000),
    }
    payload = strict_json_dumps(obj)
    # 超过结果上限时只保留短拒绝文本，保证 RPUSH 不会因体积失败。
    if len(payload.encode("utf-8")) > RESULT_MAX_BYTES:
        obj["data"] = ""
        payload = strict_json_dumps(obj)
    return payload


def parse_result_json(raw: str) -> dict[str, Any]:
    """控制器侧解析 RESULT_JSON；字段或版本不符抛 CardError，归档前由调用方记录。"""
    # 与任务侧同样限制体积与严格 JSON，避免污染结果消费流程。
    if len(raw.encode("utf-8")) > RESULT_MAX_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "result payload exceeds 65536 bytes")
    obj = strict_json_loads(raw)
    if not isinstance(obj, dict) or obj.get("v") != 1 or obj.get("type") != "result":
        raise CardError(EXIT_VERIFY, "E_VERSION", "invalid result envelope")
    if not isinstance(obj.get("task_id"), str) or not ID_RE.fullmatch(obj["task_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "result task_id invalid")
    if not isinstance(obj.get("rc"), int) or not 0 <= obj["rc"] <= 4:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "result rc out of 0..4")
    return obj


class DedupCache:
    """有界 task_id 幂等缓存：命中返回缓存结果字符串，未命中返回 None。"""

    def __init__(self, capacity: int = DEDUP_MAX) -> None:
        # dict 保持插入顺序，超出上限时删除最早插入的条目实现简易 FIFO 淘汰。
        self.capacity = capacity
        self.items: dict[str, str] = {}

    def get(self, task_id: str) -> str | None:
        """查询已处理任务的结果；未命中返回 None，不改变缓存顺序。"""
        return self.items.get(task_id)

    def put(self, task_id: str, result_json: str) -> None:
        """记录任务结果与原始结果字符串；重复写入时先删旧键再插新键。"""
        # 命中重复 task_id 时不需要再执行，缓存结果供幂等重发使用。
        if task_id in self.items:
            del self.items[task_id]
        self.items[task_id] = result_json
        # 容量用尽淘汰最早条目，避免长时间运行内存无界增长。
        while len(self.items) > self.capacity:
            oldest = next(iter(self.items))
            del self.items[oldest]
```
条件：见卡头前提；任务与结果均为 UTF-8 JSON，`task_id` 为 16 位小写十六进制；`LREM` 使用 `BLMOVE` 返回的原始字符串，不重新序列化。
检测/噪声：无独立网络行为，随控制器下发与客户端执行触发；`task.dedup` 只记 `task_id` 与长度，不记 `echo` 文本或结果正文。

### 7. 离线自检 `--selftest`

本段提供 `FakeRedis` 内存模拟器与 `run_selftest`：用无第三方依赖的方式核对配置渲染、ACL 键前缀、控制器/客户端命令序列、任务幂等、空队列重试、结果消费、错误分类与退避序列。自检不导入 `redis-py`、不打开套接字、不读写磁盘，输出 `self-check ok` 后退出 0。

```python
# redis_list_channel.py 第 7/13 段：离线自检 --selftest
class FakeRedis:
    """内存 List 模拟器：按 ACL 白名单校验键名与命令并记录命令序列，供自检使用。"""

    def __init__(self, cfg: ChannelConfig) -> None:
        # 允许集合严格来自三个键前缀与清单行十条命令，越权即抛 E_PERM。
        self.cfg = cfg
        self.lists: dict[str, list[str]] = {}
        self.ttls: dict[str, int] = {}
        self.calls: list[tuple[str, str]] = []

    def _check(self, cmd: str, key: str) -> None:
        """校验命令与键前缀是否落在 ACL 白名单内；否则抛 E_PERM(4)。"""
        # 记录命令序列用于断言 LPUSH→LTRIM→EXPIRE 与 BLMOVE→LREM→RPUSH 顺序。
        self.calls.append((cmd, key))
        allowed_keys = {self.cfg.tasks_key, self.cfg.processing_key, self.cfg.results_key}
        if cmd not in ACL_COMMANDS or key not in allowed_keys:
            raise CardError(EXIT_PERM, "E_PERM", f"NOPERM {cmd} {key}")

    def lpush(self, key: str, val: str) -> int:
        """头插一个任务字符串；返回列表长度。"""
        self._check("lpush", key)
        self.lists.setdefault(key, []).insert(0, val)
        return len(self.lists[key])

    def ltrim(self, key: str, start: int, end: int) -> bool:
        """裁剪列表到 [start, end]；越界片段被丢弃，用于 <MAX_QUEUE> 上界。"""
        self._check("ltrim", key)
        self.lists[key] = self.lists.get(key, [])[start:end + 1]
        return True

    def expire(self, key: str, ttl: int) -> bool:
        """记录键 TTL；真实 Redis 返回 1 表示设置成功。"""
        self._check("expire", key)
        self.ttls[key] = ttl
        return True

    def blmove(self, src: str, dst: str, src_pos: str,
               dst_pos: str, timeout: int) -> str | None:
        """原子地把 src 一端元素移到 dst 另一端；空队列返回 None。"""
        # 源键与目标键都必须通过 ACL 校验，模拟 Redis BLMOVE 的双键检查。
        self._check("blmove", src)
        self._check("blmove", dst)
        qs = self.lists.get(src, [])
        if not qs:
            return None
        val = qs.pop(0) if src_pos == "LEFT" else qs.pop()
        target = self.lists.setdefault(dst, [])
        if dst_pos == "RIGHT":
            target.append(val)
        else:
            target.insert(0, val)
        return val

    def lrem(self, key: str, count: int, val: str) -> int:
        """精确删除 count 个匹配元素；返回实际删除数。"""
        self._check("lrem", key)
        items = self.lists.get(key, [])
        removed = 0
        # 与 Redis LREM count>0 语义一致：从头向尾删至多 count 个精确匹配项。
        while removed < count and val in items:
            items.remove(val)
            removed += 1
        return removed

    def rpush(self, key: str, val: str) -> int:
        """尾插一个结果字符串；返回列表长度。"""
        self._check("rpush", key)
        self.lists.setdefault(key, []).append(val)
        return len(self.lists[key])

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        """读取列表片段；end=-1 表示读到尾部。"""
        self._check("lrange", key)
        items = self.lists.get(key, [])
        return items[start:] if end == -1 else items[start:end + 1]


def _assert(condition: bool, label: str) -> None:
    """自检断言；失败抛 CardError(3, E_VERIFY)，由 main 写 fatal 并退出 3。"""
    # 自检只核对布尔条件，不输出被测值，避免把测试口令带入 stdout。
    if not condition:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"selftest failed: {label}")


def run_selftest(options: CliOptions) -> None:
    """纯内存自检：渲染、ACL、命令序列、幂等、空队列、错误分类与退避；无网络与磁盘 I/O。"""
    # 使用合成测试口令绕过 DEFAULTS 中的空 secret，绝不读取真实凭据。
    synthetic = dict(DEFAULTS, redis_pass="lab-test-pass-0123456789")
    cfg = validate_config(synthetic, "selftest")
    # 校验 redis.conf 必含清单行关键指令，且明文端口关闭。
    conf = render_redis_conf(cfg)
    for directive in ("port 0", f"tls-port {cfg.redis_tls_port}", "tls-auth-clients yes",
                      "maxmemory-policy noeviction", "aclfile "):
        _assert(directive in conf, "redis.conf directive " + directive)
    # 校验 users.acl 含 default off、三个键前缀与十条命令。
    acl = render_acl(cfg)
    for token in ("user default off", cfg.tasks_key, cfg.processing_key,
                  cfg.results_key, *( "+" + c for c in ACL_COMMANDS)):
        _assert(token in acl, "acl token " + token)
    _assert(check_acl_patterns(cfg), "acl key patterns")
    # 构造受 ACL 约束的内存实例，完整跑一轮控制器下发→客户端执行→结果回收。
    fake = FakeRedis(cfg)
    cache = DedupCache()
    raw = make_task_json("echo", "lab ok", "0f1e2d3c4b5a6978")
    controller_enqueue(fake, cfg, raw)
    _assert(fake.ttls.get(cfg.tasks_key) == cfg.ttl, "controller EXPIRE")
    # 空队列时 BLMOVE 等待 15 秒后返回 None，属于正常空转。
    _assert(fake.blmove(cfg.results_key, cfg.processing_key, "LEFT", "RIGHT", 15) is None,
            "empty queue or ACL check")
    # 客户端领取任务并验证 processing 键已设置 TTL。
    popped = client_claim(fake, cfg)
    _assert(popped == raw, "BLMOVE LEFT RIGHT")
    _assert(fake.ttls.get(cfg.processing_key) == cfg.ttl, "processing EXPIRE")
    # 首次执行任务并回传结果；重复 task_id 命中缓存不再执行。
    result = client_finish(fake, cfg, cache, popped)
    _assert(parse_result_json(result)["data"] == "lab ok", "result payload")
    _assert(client_finish(fake, cfg, cache, raw) is None, "task_id dedup")
    # 控制器逐条消费结果并确认队列清空。
    drained = controller_drain(fake, cfg)
    _assert(len(drained) == 1 and drained[0] == result, "controller drain")
    _assert(not fake.lists.get(cfg.results_key), "result queue empty")
    # 核对错误分类与退避序列；NOPERM 归 4、ConnectionError 归 2。
    _assert(classify_redis_error(CardError(EXIT_PERM, "E_PERM", "NOPERM"))[0] == EXIT_PERM,
            "E_PERM classification")
    delays = [backoff_delay(i) for i in range(MAX_RECONNECT_FAILURES)]
    _assert(delays == sorted(delays) and delays[-1] <= BACKOFF_MAX_SEC, "backoff monotonic")
    # self-check ok 只向 stdout 输出一次，不打印任何配置或口令内容。
    print("self-check ok")
```
条件：见卡头前提；`--selftest` 不导入 `redis-py`、不打开套接字、不读写磁盘，使用合成测试口令与内存 List 模拟器。
检测/噪声：无独立网络行为；`selftest.begin`/`selftest.ok` 只记静态断言结果，不触发 Redis `ACL LOG`、`MONITOR` 或出口 TLS 连接。

### 8. TLS 客户端构造与 `ACL DRYRUN`

本段延迟导入 `redis-py` 5.x，构造带 mTLS 与严格主机名校验的 `redis.Redis` 客户端（不设置 `client_name`，避免 `CLIENT SETNAME` 被 ACL 拒绝），并封装 `redis-cli --tls --cacert <CA_PEM> ACL DRYRUN` 的只读授权校验：管理员口令经 `REDISCLI_AUTH` 环境变量传递，不走命令行参数。

```python
# redis_list_channel.py 第 8/13 段：TLS 客户端构造与 ACL DRYRUN
def require_redis() -> Any:
    """延迟导入 redis-py 5.x；缺失或版本不符抛 CardError(3, E_VERIFY)。"""
    # 延迟导入使 --selftest 与 --emit-config 在无 redis-py 的离线机器上也能运行。
    try:
        import redis
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "redis-py 5.x is required") from exc
    # 5.x 才有 BLMOVE 与稳定的 ssl_check_hostname 参数口径；4.x 不在本卡基线内。
    version = tuple(int(x) for x in str(getattr(redis, "__version__", "0")).split(".")[:2] + ["0", "0"][:2])
    if version[0] < 5:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "redis-py >= 5.0 required")
    return redis


def build_redis_client(cfg: ChannelConfig) -> Any:
    """按清单行构造 mTLS 客户端；不设置 client_name，避免 NOPERM 于 CLIENT SETNAME。"""
    redis = require_redis()
    # 显式启用证书链校验与主机名匹配，ssl_cert_reqs 默认 required 仍写明便于审计。
    return redis.Redis(
        host=cfg.redis_host,
        port=cfg.redis_tls_port,
        ssl=True,
        ssl_ca_certs=cfg.ca_pem,
        ssl_certfile=cfg.client_cert,
        ssl_keyfile=cfg.client_key,
        ssl_cert_reqs="required",
        ssl_check_hostname=True,
        username=cfg.redis_user,
        password=cfg.redis_pass,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=SOCKET_TIMEOUT_SEC,
        retry_on_timeout=False,
    )


def _cli_dryrun_one(cfg: ChannelConfig, admin_user: str, command: list[str]) -> str:
    """调用 redis-cli ACL DRYRUN 校验一条命令；返回 stdout 文本，拒绝则抛 E_AUTH/E_PERM。"""
    # 固定 argv 列表且 shell=False，所有路径来自已校验配置，避免命令注入。
    argv = [
        "redis-cli", "--tls", "--cacert", cfg.ca_pem,
        "--cert", cfg.client_cert, "--key", cfg.client_key,
        "-h", cfg.redis_host, "-p", str(cfg.redis_tls_port),
        "--user", admin_user, "ACL", "DRYRUN", cfg.redis_user, *command,
    ]
    # 管理员口令只经 REDISCLI_AUTH 环境变量传给子进程，不出现在进程列表。
    env = os.environ.copy()
    admin_pass = env.get("CSKF_REDIS_ADMIN_PASS", "")
    if not admin_pass:
        raise CardError(EXIT_ARG, "E_ARG", "CSKF_REDIS_ADMIN_PASS missing for ACL DRYRUN")
    env["REDISCLI_AUTH"] = admin_pass
    # 短超时前台执行；DRYRUN 只读，不修改任何键空间内容。
    try:
        proc = subprocess.run(argv, env=env, capture_output=True, text=True,
                              timeout=DRYRUN_TIMEOUT_SEC, check=False)
    except FileNotFoundError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "redis-cli not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise CardError(EXIT_NET, "E_TIMEOUT", "ACL DRYRUN timed out") from exc
    # OK 表示授权通过；其余输出按权限拒绝归类，不回显口令与完整 stderr。
    out = (proc.stdout or "").strip()
    if proc.returncode != 0 or out != "OK":
        raise CardError(EXIT_PERM, "E_AUTH", "ACL DRYRUN denied: " + (out[:120] or "error"))
    return out


def acl_dryrun_checks(cfg: ChannelConfig, admin_user: str) -> None:
    """逐条校验控制器与客户端所需命令；BLMOVE 使用 <KEY> <KEY> 与清单行同形。"""
    # 用户名来自 --admin-user，须为持 +acl 的回环管理员账号，不是 <REDIS_USER>。
    if not USER_RE.fullmatch(admin_user or ""):
        raise CardError(EXIT_ARG, "E_ARG", "--admin-user: invalid user name")
    k = cfg.tasks_key
    # 每条命令都带真实键名与参数，DRYRUN 仅检查 ACL 而不实际执行。
    checks = [
        ["BLMOVE", k, k, "LEFT", "RIGHT", "1"],
        ["LPUSH", k, "{}"],
        ["LTRIM", k, "0", str(cfg.max_queue - 1)],
        ["EXPIRE", k, str(cfg.ttl)],
        ["RPUSH", cfg.results_key, "{}"],
        ["LREM", cfg.processing_key, "1", "{}"],
        ["LRANGE", cfg.results_key, "0", "-1"],
        ["TTL", k],
    ]
    # 任一条拒绝即中止，避免控制器在缺失权限时写下孤立任务。
    for command in checks:
        _cli_dryrun_one(cfg, admin_user, command)
    emit_log("INFO", "acl.dryrun", EXIT_OK, f"ACL DRYRUN ok commands={len(checks)}",
             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
```
条件：见卡头前提；`--controller --acl-dryrun` 另需 `--admin-user` 与 `CSKF_REDIS_ADMIN_PASS`，且调用者持有 `+acl`；客户端证书由 `<CA_PEM>` 签发。
检测/噪声：`ACL DRYRUN` 不写键空间，但会在 Redis 管理侧产生 `ACL DRYRUN` 命令记录（若开启 `MONITOR`），并在 `INFO stats` 的 `total_commands_processed` 中计数；`acl.dryrun` 日志只记通过条数，不记管理员口令与键名。

### 9. 控制器任务下发与结果回收

本段实现 `controller_enqueue`、`controller_drain` 与 `run_controller`：按 `LPUSH → LTRIM 0 <MAX_QUEUE_INDEX> → EXPIRE <TTL>` 顺序下发任务，再按 `LRANGE 0 -1` 与逐条 `LREM ... 1 <RESULT_JSON>` 消费结果；`--controller --acl-dryrun` 在写任务前先做只读授权校验，避免半路写入孤立任务。

```python
# redis_list_channel.py 第 9/13 段：控制器任务下发与结果回收
def controller_enqueue(r: Any, cfg: ChannelConfig, raw_task: str) -> None:
    """按 LPUSH→LTRIM→EXPIRE 顺序下发原始任务字符串；不重新序列化，保证 LREM 精确匹配。"""
    # 任务体积在写入前校验，超限不进入 Redis，避免污染队列。
    if len(raw_task.encode("utf-8")) > TASK_MAX_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "task payload exceeds 65536 bytes")
    # LPUSH 插到头部；LTRIM 只保留最新 <MAX_QUEUE> 条，超出部分从尾部丢弃。
    r.lpush(cfg.tasks_key, raw_task)
    r.ltrim(cfg.tasks_key, 0, cfg.max_queue - 1)
    # EXPIRE 刷新整键 TTL，确保队列不会因长时间无人领取而永久驻留。
    r.expire(cfg.tasks_key, cfg.ttl)
    task_id = ""
    try:
        task_id = parse_task_json(raw_task)["task_id"]
    except CardError:
        # 非法任务仍由控制器显式下发时，日志不填 task_id 也不阻断后续回收。
        pass
    emit_log("INFO", "controller.enqueue", EXIT_OK,
             f"LPUSH LTRIM EXPIRE key={cfg.tasks_key} max_queue={cfg.max_queue} ttl={cfg.ttl}",
             session_id=cfg.implant_id, task_id=task_id,
             remote_addr=cfg.remote_addr, bytes_count=len(raw_task.encode("utf-8")))


def controller_drain(r: Any, cfg: ChannelConfig) -> list[str]:
    """读取并逐条消费结果队列；返回原始结果字符串列表，非法结果只记 WARN 不中断。"""
    # LRANGE 0 -1 取当前快照；逐条 LREM 避免删掉读取期间并发写入的新结果。
    raw_results = r.lrange(cfg.results_key, 0, -1)
    consumed: list[str] = []
    for raw in raw_results:
        try:
            obj = parse_result_json(raw)
            tid, rc = obj["task_id"], obj["rc"]
            emit_log("INFO", "controller.result", EXIT_OK,
                     f"result consumed rc={rc} err={obj.get('err', '')}",
                     session_id=cfg.implant_id, task_id=tid,
                     remote_addr=cfg.remote_addr, bytes_count=len(raw.encode("utf-8")))
        except CardError as exc:
            # 单条结果解析失败归 rc=3，记录短码后仍从队列删除以维持队列可收敛。
            tid, rc = "", EXIT_VERIFY
            emit_log("WARN", "controller.result", EXIT_VERIFY,
                     "result rejected by controller", session_id=cfg.implant_id,
                     err=f"{exc.short_code}: {exc.detail}", remote_addr=cfg.remote_addr)
        # LREM count=1 精确移除本条原始字符串；返回 0 表示已被 TTL 或并发消费清除。
        removed = r.lrem(cfg.results_key, 1, raw)
        if removed:
            consumed.append(raw)
        else:
            emit_log("WARN", "controller.result", EXIT_OK,
                     "result already removed", session_id=cfg.implant_id,
                     task_id=tid, remote_addr=cfg.remote_addr)
    return consumed


def run_controller(r: Any, cfg: ChannelConfig, options: CliOptions) -> None:
    """控制器模式编排：可选 ACL DRYRUN、PING、下发一次任务并按 --max-seconds 回收结果。"""
    # 写任务前先验证 ACL，防止缺权限时仍向队列塞入无法被消费的任务。
    if options.acl_dryrun:
        acl_dryrun_checks(cfg, options.admin_user or "")
    # PING 只验证链路与认证，不产生键空间写入；失败由调用方按错误分类处理。
    r.ping()
    emit_log("INFO", "connect.ok", EXIT_OK, "TLS mTLS handshake ok",
             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
    # 显式 --task-json 按原样校验后下发；缺省生成 ping 测试任务，task_id 为固定合成值。
    raw_task = options.task_json if options.task_json is not None else make_task_json("ping")
    parse_task_json(raw_task)
    controller_enqueue(r, cfg, raw_task)
    # 轮询回收结果直到到期或收到 Ctrl+C；0 表示持续运行。
    deadline = time.monotonic() + options.max_seconds if options.max_seconds > 0 else None
    received = 0
    while True:
        received += len(controller_drain(r, cfg))
        # 到期即退出，controller 不在退出时删除键，清理由管理员按限定键执行。
        if deadline is not None and time.monotonic() >= deadline:
            break
        time.sleep(1.0)
    emit_log("INFO", "controller.done", EXIT_OK,
             f"results consumed={received} duration_limit={options.max_seconds}",
             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
```
条件：见卡头前提；`--controller --acl-dryrun` 另需 `--admin-user` 与 `CSKF_REDIS_ADMIN_PASS`；显式 `--task-json` 须为合法严格 JSON 且仅含 `ping`/`echo`。
检测/噪声：`MONITOR`/slowlog 可见 `LPUSH`、`LTRIM`、`EXPIRE`、`LRANGE`、`LREM` 与 `<NS>:{tasks,results}:<IMPLANT_ID>` 键前缀；`controller.enqueue`/`controller.result` 只记键名、`task_id`、长度与 rc，不记任务与结果正文。

### 10. 客户端任务执行与结果回传

本段实现 `execute_task`、`client_claim` 与 `client_finish`：客户端用 `BLMOVE ... LEFT RIGHT 15` 原子领取任务，执行仅 `ping`/`echo` 的教学指令，随后 `LREM <NS>:processing:<IMPLANT_ID> 1 <TASK_JSON>` 清理回执并 `RPUSH` + `EXPIRE` 回传结果；`task_id` 幂等缓存命中时不再执行。

```python
# redis_list_channel.py 第 10/13 段：客户端任务执行与结果回传
def execute_task(task: dict[str, Any]) -> tuple[int, str, str]:
    """执行受限教学任务；返回 (rc, err, data)，不调用 shell 或子进程。"""
    command = task["command"]
    # ping 只回固定 pong，用于链路与端到端时序验证。
    if command == "ping":
        return EXIT_OK, "E_OK", "pong"
    # echo 回显不超过 ECHO_MAX_CHARS 的文本，用于观察载荷长度与 TTL。
    if command == "echo":
        return EXIT_OK, "E_OK", task.get("text", "")
    # 理论上 parse_task_json 已拦截其他命令，此处保留兜底拒绝分支。
    return EXIT_ARG, "E_ARG", ""


def client_claim(r: Any, cfg: ChannelConfig) -> str | None:
    """用 BLMOVE 原子领取一条任务；空队列返回 None 并记 DEBUG poll.empty。"""
    # LEFT→RIGHT 表示从 tasks 头部弹出、推入 processing 尾部，15 秒无任务返回 None。
    raw = r.blmove(cfg.tasks_key, cfg.processing_key, "LEFT", "RIGHT", BLMOVE_TIMEOUT_SEC)
    if raw is None:
        emit_log("DEBUG", "poll.empty", EXIT_OK,
                 f"BLMOVE timeout={BLMOVE_TIMEOUT_SEC} empty queue; retry",
                 session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
        return None
    # 目标 processing 键首次由 BLMOVE 创建，显式刷新 TTL 避免处理耗时较长时提前过期。
    r.expire(cfg.processing_key, cfg.ttl)
    tid = ""
    try:
        tid = parse_task_json(raw)["task_id"]
    except CardError:
        # 非法任务仍领取并进入 client_finish 的拒绝分支，避免卡在 processing 中。
        pass
    emit_log("INFO", "task.recv", EXIT_OK, "BLMOVE task claimed",
             session_id=cfg.implant_id, task_id=tid, remote_addr=cfg.remote_addr,
             bytes_count=len(raw.encode("utf-8")))
    return raw


def client_finish(r: Any, cfg: ChannelConfig,
                  cache: DedupCache, raw_task: str) -> str | None:
    """清理 processing 并回传结果；重复 task_id 命中缓存时仅返回 None，不重复执行。"""
    # 解析失败只清理 processing 并记 WARN，不回传无 task_id 的孤儿结果。
    try:
        task = parse_task_json(raw_task)
        tid = task["task_id"]
    except CardError as exc:
        r.lrem(cfg.processing_key, 1, raw_task)
        emit_log("WARN", "task.rejected", exc.code, "invalid task payload",
                 session_id=cfg.implant_id, err=f"{exc.short_code}: {exc.detail}",
                 remote_addr=cfg.remote_addr, bytes_count=len(raw_task.encode("utf-8")))
        return None
    # 幂等检查：同一 task_id 已执行过则只清理 processing，不再回传重复结果。
    if cache.get(tid) is not None:
        r.lrem(cfg.processing_key, 1, raw_task)
        emit_log("INFO", "task.dedup", EXIT_OK, "duplicate task_id; skip execution",
                 session_id=cfg.implant_id, task_id=tid, remote_addr=cfg.remote_addr)
        return None
    # 执行教学任务；只产生内存字符串，不影响宿主进程或文件系统。
    rc, err, data = execute_task(task)
    result = build_result_json(tid, rc, err, data)
    # LREM count=1 用 BLMOVE 返回的原始字符串精确删除，返回 0 记 WARN 而非致命。
    removed = r.lrem(cfg.processing_key, 1, raw_task)
    if not removed:
        emit_log("WARN", "ack.missing", EXIT_OK, "LREM processing matched 0 items",
                 session_id=cfg.implant_id, task_id=tid, remote_addr=cfg.remote_addr)
    # RPUSH 结果并刷新 TTL；控制器用 LRANGE/LREM 消费。
    r.rpush(cfg.results_key, result)
    r.expire(cfg.results_key, cfg.ttl)
    if tid:
        cache.put(tid, result)
    emit_log("INFO", "result.published", EXIT_OK,
             f"RPUSH result ttl={cfg.ttl} rc={rc}",
             session_id=cfg.implant_id, task_id=tid, remote_addr=cfg.remote_addr,
             bytes_count=len(result.encode("utf-8")))
    emit_log("INFO", "task.done", EXIT_OK, "task executed",
             session_id=cfg.implant_id, task_id=tid, remote_addr=cfg.remote_addr)
    return result
```
条件：见卡头前提；`<REDIS_USER>` 必须获 `+blmove +lrem +rpush +expire`，且 `processing`/`results` 前缀在 ACL 白名单内；任务仅 `ping`/`echo`。
检测/噪声：`MONITOR` 可见 `BLMOVE` 15 秒阻塞、随后 `EXPIRE`/`LREM`/`RPUSH`/`EXPIRE` 的固定序列；`CLIENT LIST` 长轮询期间 `cmd=blmove`；日志不记 `echo` 文本与完整结果正文。

### 11. 错误分类与断线退避

本段把 `redis-py` 异常与受控 `CardError` 统一映射到 D02 退出码与 `E_*` 短码，并提供指数退避计算：`NOAUTH`/`WRONGPASS`/`NOPERM` 归 4 并终止，连接与超时类按 1→2→4…封顶 120 秒重试，连续 8 次失败退出 2；自检路径只触发 `CardError` 分支，无需导入 `redis-py`。

```python
# redis_list_channel.py 第 11/13 段：错误分类与断线退避
def classify_redis_error(exc: Exception) -> tuple[int, str, str]:
    """把异常映射为 (退出码 0–4, E_* 短码, 简短原因)；原因不含口令与载荷。"""
    # 本卡内部抛出的 CardError 原样透传，避免丢失短码与退出码。
    if isinstance(exc, CardError):
        return exc.code, exc.short_code, exc.detail
    # 仅在真实网络异常路径延迟导入 redis-py，保持 --selftest 纯标准库。
    redis = require_redis()
    # 认证或 ACL 拒绝属于不可重试的致命分支，避免刷爆 ACL LOG。
    if isinstance(exc, redis.exceptions.AuthenticationError):
        return EXIT_PERM, "E_AUTH", "authentication rejected"
    if isinstance(exc, redis.exceptions.ResponseError):
        text = str(exc)
        upper = text.upper()
        if "NOAUTH" in upper or "WRONGPASS" in upper or "NOPERM" in upper:
            return EXIT_PERM, "E_AUTH" if "NOPERM" not in upper else "E_PERM", "ACL denied"
        # maxmemory-policy noeviction 下的 OOM 是明确的容量错误，归内部/远端不可用。
        if "OOM" in upper:
            return EXIT_NET, "E_INTERNAL", "redis OOM"
        return EXIT_NET, "E_INTERNAL", "redis response error"
    # 连接拒绝、重置与 TLS 握手网络层失败归 E_NET，交由退避重试。
    if isinstance(exc, redis.exceptions.ConnectionError):
        return EXIT_NET, "E_NET", "connection lost"
    if isinstance(exc, redis.exceptions.TimeoutError):
        return EXIT_NET, "E_TIMEOUT", "operation timed out"
    # 响应解码异常归校验失败，不重试，防止相同非法响应反复进入。
    if isinstance(exc, redis.exceptions.DataError):
        return EXIT_VERIFY, "E_VERIFY", "response decode error"
    # 未预期异常统一归 E_INTERNAL(2)，不回显异常全文以免泄漏内部信息。
    return EXIT_NET, "E_INTERNAL", "unexpected redis client error"


def backoff_delay(failures: int) -> float:
    """按连续失败次数返回指数退避秒数；1→2→4…封顶 BACKOFF_MAX_SEC。"""
    # failures 从 1 开始；失败次数非法时按首轮 1 秒处理。
    if failures < 1:
        return BACKOFF_MIN_SEC
    # 指数右移上限 10，避免 2**N 在长时间运行时产生超大整数。
    exponent = min(failures - 1, 10)
    return min(BACKOFF_MAX_SEC, BACKOFF_MIN_SEC * (2 ** exponent))


def is_fatal_auth(exit_code: int) -> bool:
    """判断退出码是否属不可重试的鉴权/权限错误（4）。"""
    # 认证失败继续重试只会增加 ACL LOG 噪声，故直接终止进程。
    return exit_code == EXIT_PERM
```
条件：见卡头前提；`classify_redis_error` 与 `backoff_delay` 为纯函数，真实网络异常分支需安装 `redis-py` 5.x。
检测/噪声：认证失败类退出前不重复建连，减少 `ACL LOG` 中 `WRONGPASS`/`NOPERM` 条目；断线退避期间产生周期性 `reconnect.scheduled` 日志，但不向 Redis 发送命令，出口 TLS 连接数呈间隔脉冲。

### 12. 客户端主循环

本段实现 `client_loop`：持续 `BLMOVE` 长轮询、按 `task_id` 幂等执行与回传，空队列重试不视为错误；网络异常进入指数退避，连续 8 次失败退出 2（`E_NET`），认证与 ACL 拒绝立即退出 4 不重试；`--max-seconds` 到点或 Ctrl+C 正常退出 0。

```python
# redis_list_channel.py 第 12/13 段：客户端主循环
def client_loop(r: Any, cfg: ChannelConfig, options: CliOptions) -> None:
    """客户端长轮询主循环；空队列重试、网络异常退避、鉴权拒绝立即退出。"""
    # 幂等缓存只在当前进程内有效；进程重启后的重复投递由控制器 task_id 侧核对。
    cache = DedupCache()
    failures = 0
    deadline = time.monotonic() + options.max_seconds if options.max_seconds > 0 else None
    # 主循环每轮先取任务，取不到即空转，取到后执行、清理 processing 并回传结果。
    while True:
        # --max-seconds 到点即正常退出，不做强制杀连接，由 Redis 自行回收 TCP 会话。
        if deadline is not None and time.monotonic() >= deadline:
            emit_log("INFO", "run.done", EXIT_OK,
                     "client loop finished by duration limit",
                     session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
            return
        try:
            raw = client_claim(r, cfg)
            if raw is not None:
                client_finish(r, cfg, cache, raw)
            # 一次成功往返（含空队列超时返回）说明链路正常，重置连续失败计数。
            failures = 0
        except Exception as exc:
            # 统一映射到 D02 退出码与短码，日志仅记短码与简短原因。
            code, short_code, detail = classify_redis_error(exc)
            emit_log("WARN", "disconnect", code, "redis operation failed",
                     session_id=cfg.implant_id, err=f"{short_code}: {detail}",
                     remote_addr=cfg.remote_addr)
            # 鉴权/权限拒绝不可重试，立刻终止，防止反复触发 ACL LOG 告警。
            if is_fatal_auth(code):
                raise CardError(code, short_code, detail) from exc
            failures += 1
            if failures >= MAX_RECONNECT_FAILURES:
                # 连续失败达到上限，按 E_NET(2) 退出，由外部守护决定是否重启。
                emit_log("ERROR", "run.done", EXIT_NET, "reconnect limit reached",
                         session_id=cfg.implant_id, err="E_NET: reconnect limit reached",
                         remote_addr=cfg.remote_addr)
                raise CardError(EXIT_NET, "E_NET", "reconnect limit reached") from exc
            # 指数退避期间不向 Redis 发命令，产生可观测的连接间隔脉冲。
            delay = backoff_delay(failures)
            emit_log("WARN", "reconnect.scheduled", code,
                     f"reconnect in {delay:.1f}s source=backoff",
                     session_id=cfg.implant_id, err=f"{short_code}: reconnect",
                     remote_addr=cfg.remote_addr)
            # 退避睡眠仍受 --max-seconds 约束，避免到点后继续等待 120 秒。
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    emit_log("INFO", "run.done", EXIT_OK,
                             "client loop finished during backoff",
                             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
                    return
                time.sleep(min(delay, remaining))
            else:
                time.sleep(delay)
```
条件：见卡头前提；`--max-seconds` 为 0 时直到 Ctrl+C；`socket_timeout` 25 秒大于 `BLMOVE` 15 秒，避免把正常空转误判为断线。
检测/噪声：出口 TLS 呈现约 15 秒周期的空队列往返与断线时的 1/2/4…秒连接脉冲；`CLIENT LIST` 可见长连接与 `cmd=blmove`，`INFO clients` 可见 `connected_clients` 变化；日志不记任务与结果正文。

### 13. 模式编排与 `main` 异常兜底

本段包含 `usage`、`run` 与 `main`：按四层合并结果设置日志级别、分派 `--selftest`/`--emit-config`/`--controller`/`--run`，统一捕获 `CardError` 与未预期异常，按 D02 第 5.1 节返回退出码 0–4；`main` 把 Ctrl+C 视为正常停止并返回 0。

```python
# redis_list_channel.py 第 13/13 段：模式编排与 main 异常兜底
def usage() -> str:
    """返回 --help 的用法文本；不输出真实主机、凭据或证书内容。"""
    # 只列本卡模式与关键开关，其余占位符参数按 --<json_field> 同名规则提供。
    return "\n".join([
        "usage: redis_list_channel.py [--selftest | --emit-config DIR | --controller | --run]",
        "  --config FILE            D02 JSON 配置入口（--config > CSKF_CONFIG > ./cskf.json）",
        "  --redis-host / --redis-tls-port / --ns / --implant-id / --redis-user / --redis-pass",
        "  --ca-pem / --server-cert / --server-key / --client-cert / --client-key",
        "  --ttl / --max-queue / --log-level",
        "  --task-json JSON         --controller 下发的任务 JSON（缺省 ping）",
        "  --max-seconds N          运行上限秒数，0 表示直到 Ctrl+C（默认 30）",
        "  --acl-dryrun --admin-user USER   --controller 写任务前逐条校验 ACL",
        "  --selftest               纯标准库内存自检，不联网、不读写磁盘",
    ])


def run(argv: list[str]) -> int:
    """程序主入口编排；成功返回 0，受控错误返回 CardError.code，未预期异常返回 2。"""
    global LOG_THRESHOLD
    # 解析命令行并先处理 --help，不读取磁盘配置、不导入 redis-py。
    options = parse_args(argv)
    if options.mode == "help":
        print(usage())
        return EXIT_OK
    # 四层配置合并；未知字段只在日志中记数量，不打印键名或值。
    merged, unknown_count, _ = load_config(options)
    LOG_THRESHOLD = LEVEL_NUM[merged["log_level"]]
    cfg = validate_config(merged, options.mode)
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"mode={options.mode} host={cfg.redis_host} port={cfg.redis_tls_port} "
             f"ns={cfg.ns} ttl={cfg.ttl} max_queue={cfg.max_queue} "
             f"log_level={cfg.log_level} tls=mtls",
             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
    if unknown_count:
        # 未知字段忽略但提示一次，避免静默接受拼写错误的配置项。
        emit_log("WARN", "config.unknown", EXIT_OK,
                 f"ignored {unknown_count} unknown config field(s)",
                 session_id=cfg.implant_id)
    # --selftest 与 --emit-config 不建连，前者甚至不需要 redis_pass 真实值。
    if options.mode == "selftest":
        emit_log("INFO", "selftest.begin", EXIT_OK, "offline self-check started")
        run_selftest(options)
        emit_log("INFO", "selftest.ok", EXIT_OK, "offline self-check passed")
        return EXIT_OK
    if options.mode == "emit-config":
        conf_path, acl_path = emit_config_files(cfg, options.emit_dir)
        emit_log("INFO", "emit.config", EXIT_OK, f"written {conf_path}",
                 session_id=cfg.implant_id)
        emit_log("INFO", "emit.acl", EXIT_OK, f"written {acl_path} mode=0600",
                 session_id=cfg.implant_id)
        return EXIT_OK
    # 网络模式必须注入 secret，随后按 mTLS 参数构造客户端。
    require_secret(cfg)
    emit_log("INFO", "connect.attempt", EXIT_OK, "TLS mTLS connect",
             session_id=cfg.implant_id, remote_addr=cfg.remote_addr)
    r = build_redis_client(cfg)
    if options.mode == "controller":
        run_controller(r, cfg, options)
    else:
        client_loop(r, cfg, options)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """进程入口；分层捕获 CardError、Ctrl+C 与未预期异常，统一写 fatal 并返回 0–4。"""
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except CardError as exc:
        # 受控错误按自带退出码与短码输出 fatal，err 字段不含口令与载荷。
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short_code}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        # Ctrl+C 视为正常停止；连接由 Redis 侧超时回收，返回 0。
        emit_log("INFO", "fatal", EXIT_OK, "stopped by keyboard interrupt")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常统一归 E_INTERNAL(2)，不回显异常对象内容以免泄漏配置。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err="E_INTERNAL: unexpected exception")
        return EXIT_NET


if __name__ == "__main__":
    # 脚本直接执行时把 main 的退出码交还操作系统，满足 D02 退出码约定。
    sys.exit(main())
```
条件：见卡头前提；`--selftest` 与 `--emit-config` 不建立 TLS 连接；`--controller`/`--run` 需 `redis-py` 5.x 与自建测试证书。
检测/噪声：成功路径产生 `config.loaded` 与对应模式结束日志（`selftest.ok`/`emit.acl`/`controller.done`/`run.done`）；`fatal` 按 `CardError` 的 code/shortCode 或 `E_INTERNAL` 输出 rc=0–4，不含 `<REDIS_PASS>`、私钥与载荷原文。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不导入 `redis-py` | 0 | `E_OK` |
| `--selftest` | 纯标准库内存自检：渲染指令、ACL 白名单、控制器/客户端命令序列、幂等、空队列、错误分类与退避；`stdout` 输出 `self-check ok` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`）；断言失败 3 `E_VERIFY` |
| `--emit-config <DIR>` | 写出 `redis.conf` 与 0600 权限 `users.acl`，含 `port 0`、`tls-port`、mTLS、ACL 与 `noeviction` | 0 | `E_OK`（`emit.config`/`emit.acl`） |
| `--controller` 下发与回收 | `LPUSH`→`LTRIM ... 0 <MAX_QUEUE_INDEX>`→`EXPIRE` 下发，`LRANGE 0 -1` + 逐条 `LREM` 回收结果 | 0 | `E_OK`（`controller.enqueue`/`controller.result`/`controller.done`） |
| `--run` 正常长轮询 | 循环 `BLMOVE ... LEFT RIGHT 15`，空队列 `poll.empty` 后重试；领取后 `EXPIRE`、`LREM`、`RPUSH`、`EXPIRE` | 0 | `E_OK`（`poll.empty`/`task.recv`/`result.published`/`run.done`） |
| 重复 `task_id` 任务 | 缓存命中，跳过执行与结果回传，仅 `LREM` 清理 `processing` | 0 | `E_OK`（`task.dedup`） |
| `LREM processing` 返回 0 | 记 `ack.missing` 并继续，不使进程退出（TTL 可能已先到期） | 0 | `E_OK`（`ack.missing`） |
| 未注入 `<REDIS_PASS>` | 配置校验阶段拒绝，不发起连接 | 1 | `E_ARG`（`fatal`） |
| `--acl-dryrun` 有命令被拒或缺 `CSKF_REDIS_ADMIN_PASS` | 写任务前停止，不留下孤立任务 | 1 或 4 | `E_ARG` / `E_AUTH`、`E_PERM` |
| `WRONGPASS`/`NOAUTH`/`NOPERM` | 立即终止，不重试以免刷爆 `ACL LOG` | 4 | `E_AUTH` / `E_PERM`（`disconnect`/`fatal`） |
| 连接拒绝、重置、TLS 握手网络失败 | 按 1→2→4…封顶 120 秒退避，连续 8 次失败退出 | 2 | `E_NET`（`reconnect.scheduled`/`run.done`） |
| Redis `OOM`（`noeviction` 触顶） | 不淘汰任务键，命令报错并按远端不可用归类 | 2 | `E_INTERNAL`（`fatal`） |
| 任务/结果 JSON 超 64 KiB、语法错、版本错、参数错 | 客户端拒绝非法任务并清理 `processing`；控制器拒绝非法结果并记录 WARN | 3 或 1 | `E_FRAME` / `E_JSON` / `E_VERSION` / `E_ARG`（`task.rejected`/`controller.result`） |
| 证书链不受 `<CA_PEM>` 信任或 SAN 不匹配 `<REDIS_HOST>` | TLS 握手失败，不降级、不跳过校验 | 3 | `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在、占位符非法、模式多选、未安装 `redis-py` 5.x | 参数/依赖校验失败，不建连 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| 配置文件、证书、ACL 或输出目录访问被拒 | 不写文件、不建连 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点按清单行与 Redis 7.2 命令/配置语义整理，全部针对自建测试实例；本卡只做文档核对，未实机采集日志，规则名与阈值**写卡时回填**。

- **出站 TLS 到 Redis TLS 端口**：客户端在 `<REDIS_HOST>:<REDIS_TLS_PORT>`（默认 `127.0.0.1:6380`）发起 TLS 双向认证连接，明文端口已由 `port 0` 关闭。防火墙/Proxy/NetFlow 可见非标准 Redis TLS 端口的持续出站连接与约 15 秒周期的读等待；TLS 握手中可见自建 `<CA_PEM>` 签发的服务端证书指纹（JA3/JA3S 随 `redis-py` 5.x 与 OpenSSL 版本变化，应在靶场采集后按实际客户端基线对照，不按单一指纹直接定性）。回环地址本身不产生出口流量，跨机靶场才会在边界设备出现该特征。
- **`ACL LOG` 的认证失败与命令拒绝**：`ACL LOG` 需管理员账号（持 `+acl`）读取，记录 `reason`（`wrong-pass`、`auth`、`command`、`key`）、`context`（`toplevel`/`multi`）、`object`（被拒命令名）与键名。未授权客户端尝试 `DEL`、`ACL`、`MONITOR`、`CLIENT SETNAME` 或使用非白名单键前缀时，会留下 `NOPERM` 条目；`<REDIS_USER>` 的正常 `BLMOVE`/`LPUSH`/`LREM`/`RPUSH` 不产生 `ACL LOG` 条目。因此「无 `ACL LOG` 命中」不代表通道未被使用，须结合 `CLIENT LIST` 与 `MONITOR` 判读。
- **`CLIENT LIST` / `INFO clients` 的长连接与客户端名**：长轮询连接持续存在，`CLIENT LIST` 可见 `addr`、`fd`、`idle`、`age`、`cmd=blmove`、`lib-name=redis-py`、`lib-ver` 与 `name=`（本卡未授予 `+client|setname`，故 `name` 为空；不要用「存在自定义客户端名」作为本卡检测条件，仅当靶场管理员另行授予 `+client|setname` 时才会出现名称）。`INFO clients` 的 `connected_clients`、`blocked_clients` 在 `BLMOVE` 等待期间升高，空队列返回后回落；正常业务缓存客户端通常不会固定阻塞在 `blmove`。
- **测试实例 `MONITOR` 与 slowlog 的命令模式**：`MONITOR` 需 `+monitor` 且只限测试实例短时开启（会输出命令明文并影响性能）；slowlog 由 `slowlog-log-slower-than` 决定，`BLMOVE` 阻塞 15 秒通常**不会**计入慢查询（Redis slowlog 统计命令执行时间，不含阻塞等待时长），因此不能只用 slowlog 断言无 `BLMOVE`。`MONITOR` 可见 `LPUSH <NS>:tasks:<ID> <TASK_JSON>` + `LTRIM` + `EXPIRE`、`BLMOVE <NS>:tasks:<ID> <NS>:processing:<ID> LEFT RIGHT 15`、`LREM <NS>:processing:<ID> 1 <TASK_JSON>`、`RPUSH <NS>:results:<ID> <RESULT_JSON>` + `EXPIRE` 的固定顺序与键前缀；`ACL DRYRUN` 也以管理员身份出现在 `MONITOR` 中。
- **TLS 证书指纹与配置侧特征**：服务端证书由自建 `<CA_PEM>` 签发且 SAN 匹配 `<REDIS_HOST>`，`tls-auth-clients yes` 使客户端必须出示同 CA 签发的证书；在可控 TLS 终止侧或抓包中可核对证书序列号、Subject、Issuer 与指纹（不在日志中记录私钥内容）。配置侧 `port 0`、`tls-port`、`aclfile` 与三前缀 ACL 行构成靶场可复核的部署指纹。
- **ATT&CK 对应**：`T1071`（Application Layer Protocol，复用 Redis 应用协议承载命令与结果，见 MITRE ATT&CK 官方页面）与 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，TLS 双向证书加密通道）。本卡不推断横向移动、持久化或权限提升等未实现的战术；库内该卡专属检测规则映射条目与具体规则名**写卡时回填**，不编造 Sigma 规则名或阈值。

## 清理与回滚

- **删除限定键（管理员账号执行，客户端无 `+del`）**：测试结束用持 `+del` 的回环管理员账号连接后仅删除本卡三个键，不使用 `FLUSHDB`/`FLUSHALL`：`DEL <NS>:tasks:<IMPLANT_ID> <NS>:processing:<IMPLANT_ID> <NS>:results:<IMPLANT_ID>`；用 `EXISTS <NS>:tasks:<IMPLANT_ID> <NS>:processing:<IMPLANT_ID> <NS>:results:<IMPLANT_ID>` 复验返回 0。若 `<TTL>` 已自然到期，键已不存在，`DEL` 返回 0 属正常。
- **轮换口令与撤销 ACL 用户**：用 `ACL SETUSER <REDIS_USER> ><NEW_PASS>` 追加新测试口令（`>` 为 Redis ACL 追加口令语法）后用 `ACL DELUSER <REDIS_USER>` 删除测试用户；若仅轮换不删除，需同步更新 `CSKF_REDIS_PASS` 并确认旧口令已失效（`ACL LIST`/`ACL GETUSER` 不复现旧哈希）。删除为 `ACL DRYRUN`/`MONITOR` 临时创建的回环管理员账号，并用 `CONFIG REWRITE` 前先备份 `redis.conf`，避免把临时设置写回正式配置。
- **停止测试实例与删除生成物**：停止由本卡 `--emit-config` 启动的 `redis-server` 进程（前台进程用 Ctrl+C，或 `redis-cli --tls --cacert <CA_PEM> --cert <CLIENT_CERT> --key <CLIENT_KEY> -h <REDIS_HOST> -p <REDIS_TLS_PORT> --user <ADMIN_USER> SHUTDOWN NOSAVE` 仅用于隔离测试实例），删除 `./lab-redis/redis.conf`、`./lab-redis/users.acl`、临时 `cskf.json`、重定向的 `stderr` 日志、`__pycache__/` 与自建测试证书目录 `certs/`；核对仓库中只保留本卡 Markdown，无配置、日志、私钥或二进制残留。
- **恢复环境设置**：清除测试 shell 中临时设置的 `CSKF_*` 变量（Bash `unset CSKF_REDIS_PASS CSKF_REDIS_ADMIN_PASS CSKF_CONFIG CSKF_LOG_LEVEL`；PowerShell `Remove-Item Env:CSKF_*`）；若短时开启 `MONITOR` 或调整 `slowlog-log-slower-than`，恢复原配置并删除采集到的日志副本；复验 `redis-cli ... INFO clients` 的 `connected_clients` 回到基线、`ACL LIST` 无本卡测试账号、对应 TLS 端口不再监听。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-126 需求行与交付约定）。
- [MQTT 主题发布订阅通道](MQTT主题发布订阅通道.md)（mTLS、ACL 与离线自检结构对照）、[S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md)（队列式去重与至少一次投递）、[mTLS 双向证书通道](../transport/mTLS双向证书通道.md)（双向证书校验）、[协议与帧格式约定](../协议与帧格式约定.md) 与 [API 契约](../server/API契约.md)（D02 退出码与短码口径）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离靶场与停止条件）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Redis `BLMOVE` / `LPUSH` / `LTRIM` / `EXPIRE` / `LREM` / `RPUSH` / `LRANGE` 命令文档 | Redis Ltd. | <https://redis.io/docs/latest/commands/> | Redis 7.2+ 命令语义（按官方命令页核对） | 文档 CC BY 4.0（以页面声明为准） |
| Redis `ACL` / `ACL DRYRUN` / `ACL LOG` 与 ACL 规则文档 | Redis Ltd. | <https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/> | Redis 7.2+ | 文档 CC BY 4.0（以页面声明为准） |
| Redis TLS 与 `redis.conf` 配置说明（`port 0`、`tls-port`、`tls-auth-clients`、`aclfile`、`maxmemory-policy`） | Redis Ltd. | <https://redis.io/docs/latest/operate/oss_and_stack/management/security/tls/> | Redis 7.2+ | 文档 CC BY 4.0（以页面声明为准） |
| redis-py 5.x 客户端文档与 API 参考 | redis-py contributors | <https://redis-py.readthedocs.io/en/stable/> | `redis>=5.0,<6` | MIT（上游包许可） |
| Python 3.11 文档（`json`、`ssl`、`subprocess` 标准库） | Python Software Foundation | <https://docs.python.org/3.11/> | Python 3.11+ | PSF License Agreement |
| OpenSSL 3.5 LTS（自建测试 CA 与证书生成） | OpenSSL Project | <https://www.openssl.org/source/> | 3.5 LTS（D02 第 8 节基线） | Apache-2.0（3.0 起） |
| RFC 8446：The Transport Layer Security (TLS) Protocol Version 1.3 | IETF | <https://www.rfc-editor.org/rfc/rfc8446> | 2018-08 | IETF Trust Provisions |
| MITRE ATT&CK：T1071 Application Layer Protocol；T1573.002 Encrypted Channel: Asymmetric Cryptography | The MITRE Corporation | <https://attack.mitre.org/techniques/T1071/> ；<https://attack.mitre.org/techniques/T1573.002/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Redis、redis-py、Python、OpenSSL、MITRE ATT&CK 名称、命令与编号、URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件的使用与分发遵守其原许可。文中不包含真实 C2 地址、令牌、凭据、密钥、私钥或真实恶意代码，示例时间戳、摘要、测试口令与任务 ID 均为虚构或运行时派生。
取得日期：2026-12-23。

