# MQTT 主题发布订阅通道（TLS、订阅发布、QoS）（R-C2X-125）
语言/运行时：Python 3.10+（单文件 `mqtt_topic_channel.py`；`--selftest`、`--emit-config`、`--check-broker` 只用标准库，`--run` 需 `paho-mqtt` 2.x；Broker 为 Mosquitto 2.x） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；生成的 `mosquitto.conf` 与 ACL 供本机或隔离靶场 Mosquitto 使用） ｜ 依赖与版本：Python 3.10+ 标准库（`ssl`、`json`、`subprocess`、`dataclasses` 等）；`paho-mqtt` 2.x（PyPI 包名 `paho-mqtt`，安装 `python3 -m pip install "paho-mqtt>=2.0,<3"`，离线安装前核对 PyPI 公布的 SHA-256；`--selftest` 不导入它）；Mosquitto 2.0+（配置与日志按库内归档 `v2.1.4` 源码/手册核对，`--check-broker` 调用本机 `mosquitto`） ｜ 前提与权限：仅已授权隔离靶场或本机回环；自建测试 CA、Broker 服务端证书与客户端证书；Broker 仅允许测试客户端网段访问 `<MQTT_PORT>`（默认绑定 `127.0.0.1`）；普通用户权限，对 `<CONFIG_FILE>` 与 `--emit-config` 输出目录有读写权限；不使用匿名或明文 1883；主题与载荷不放凭据；若改用用户名口令，ACL 换 `%u` 并启用 `password_file` ｜ 动作：生成 `listener 8883`、`cafile`/`certfile`/`keyfile`、`require_certificate true`、`allow_anonymous false`、`acl_file` 与 `pattern read <NS>/%c/cmd`、`pattern write <NS>/%c/res` 的 Broker 配置并用 `mosquitto -c <CONF> -v` 前台校验 → paho-mqtt 2.x `Client(CallbackAPIVersion.VERSION2, client_id=<IMPLANT_ID>, protocol=MQTTv5)` → `tls_set(ca_certs=<CA_PEM>, certfile=<CLIENT_CERT>, keyfile=<CLIENT_KEY>, tls_version=TLSv1_2)` → `connect(<MQTT_HOST>, <MQTT_PORT>, keepalive=30)` → `on_connect` 订阅 `<NS>/<IMPLANT_ID>/cmd`（QoS 1，非 retained）→ `on_message` 按 `task_id` 去重执行 → `publish("<NS>/<IMPLANT_ID>/res", payload, qos=<QOS>, retain=False, properties=Properties(PacketTypes.PUBLISH, ...))` 写结果并设 `MessageExpiryInterval=<MSG_TTL>`；断线自动重连并按 `Retry-After`/指数退避 ｜ 占位符：`<MQTT_HOST>`、`<MQTT_PORT>`、`<NS>`、`<IMPLANT_ID>`、`<CA_PEM>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<BROKER_CERT>`、`<BROKER_KEY>`、`<QOS>`、`<MSG_TTL>`、`<SESSION_TTL>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<EPOCH_MS>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-125 的单文件 Python 实现与 Mosquitto 2.x 配置样本，源文件保存为 `mqtt_topic_channel.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码演示「自建测试 CA 与 mTLS 证书 → Mosquitto 2.x `listener 8883` 与 ACL 文件按客户端 ID 绑定主题 → paho-mqtt 2.x MQTT 5 客户端建连并订阅 `<NS>/<IMPLANT_ID>/cmd`（QoS 1、非 retained）→ 按 `task_id` 去重后执行受限教学任务 → 向 `<NS>/<IMPLANT_ID>/res` 发布带 `MessageExpiryInterval` 的结果 → 断线重连与 `Retry-After`/指数退避」的完整链路，并保留订阅、发布、QoS 1 重投与 ACL 拒绝等可观测行为，便于在 Broker 日志、受控 TLS 终止侧与出口流量中逐项核对。

边界与安全约束：

- **只触达自建 Broker 与回环/隔离网段。** `<MQTT_HOST>` 默认 `127.0.0.1`、`<MQTT_PORT>` 默认 `8883`；代码与配置示例不写真实 MQTT 服务地址、公网 IP、真实 cert/key 内容、账号口令或令牌。配置层拒绝空值、非法主机名、非 8883 之外不规范端口与带 `..`、空白字符的证书路径；不使用匿名连接（`allow_anonymous false`）也不生成明文 `1883` 监听。所有示例只用测试 CA、占位符与合成十六进制 ID。
- **mTLS 与 ACL 双层授权。** Broker 端 `require_certificate true` 要求客户端出示由 `<CA_PEM>` 签发的证书；`use_identity_as_username true` 把客户端证书 CN 映射为 MQTT 用户名，使 `allow_anonymous false` 下的 mTLS-only 客户端不被当作无用户名匿名连接；ACL 文件只授予本客户端 ID 读 `<NS>/%c/cmd`、写 `<NS>/%c/res`，用 `%c` 绑定客户端标识而不是用户名。若改用用户名口令，ACL 模式换 `%u` 并按 Mosquitto `password_file` 配置；`%c` 绑定下，客户端 ID 含 `+`、`#`（以及插件预检的 `/`）会被 ACL 拒绝，本卡用 16 位小写十六进制 ID 规避注入通配符。
- **不执行系统命令。** 客户端只解析 `<NS>/<IMPLANT_ID>/cmd` 上的 UTF-8 JSON 任务，仅支持 `ping`（返回 `pong`）与 `echo`（回显不超过 8192 字符的文本）；不支持 shell、`subprocess`、`eval` 或任意命令执行。非法任务返回 `rc=1/3` 的拒绝结果或仅记日志；任务载荷、结果载荷与主题中不放凭据、令牌或真实资产信息。
- **TLS 不降级、QoS 结果可重投。** 客户端固定 `ssl.CERT_REQUIRED` 与 `tls_insecure_set(False)`，不提供跳过校验或 `<INSECURE>` 开关；`--run` 在单线程 `client.loop()` 中处理回调，发布结果只检查 `info.rc` 不在回调内调用 `wait_for_publish()`（会阻塞同线程的 PUBACK 处理）。QoS 1 为至少一次投递，Broker 重投带 `DUP=1` 的 PUBLISH；客户端按 `task_id` 去重并优先重发缓存结果，避免重复执行。
- **证据状态为 `文档核对`。** 本文按 Mosquitto 库内归档 `v2.1.4` 源码与手册、paho-mqtt 2.x 公开 API 语义、D02 约定与 Python 3.10+ 文档静态编写；撰写过程未安装 `paho-mqtt`、未启动 Mosquitto、未打开网络套接字、未连接任何 Broker，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线自检、Broker 配置校验与运行方式；写卡时未在目标环境执行。

配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。机制与 ACL 边界依据 [Mosquitto 消息代理解析与 ACL 边界](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/机制与源码拆解.md) 与 [拆解注释 04](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/拆解注释/04-ACL判定插件安全与配置网络边界注释.md)、[拆解注释 03](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/拆解注释/03-连接发布订阅与会话队列边界注释.md)（均为静态阅读）。相关对照卡：[TelegramBot轮询通道.md](TelegramBot轮询通道.md)（应用层轮询与退避）、[S3对象与SQS队列通道.md](S3对象与SQS队列通道.md)（主题/队列式 C2 去重与 at-least-once）、[WebSocketC2.md](../channel/WebSocketC2.md)（长连接通道）与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **Mosquitto 2.x 监听与 mTLS 配置。** 生成配置固定 `listener <MQTT_PORT> <MQTT_HOST>`（默认 `listener 8883 127.0.0.1`，只绑定回环或测试网卡地址，禁止在不可信网络绑定 `0.0.0.0`）、`cafile <CA_PEM>`、`certfile <BROKER_CERT>`、`keyfile <BROKER_KEY>`、`require_certificate true`、`allow_anonymous false`、`acl_file <ACL_PATH>`、`tls_version tlsv1.2`、`log_dest stderr`、`log_type all`、`connection_messages true`、`persistence false`。`require_certificate true` 只要求客户端出示有效证书；Mosquitto 手册说明若 `use_identity_as_username` 为 false，客户端仍须按 MQTT 正常认证（受 `password_file` 等约束），而 `allow_anonymous false` 拒绝无用户名连接，因此本卡显式加 `use_identity_as_username true`，把客户端证书 CN 映射为用户名，让只有证书、不带 MQTT 用户名口令的测试客户端能通过认证；ACL 仍用 `%c` 绑定 client_id，不依赖证书 CN 与 client_id 相等。若客户端证书 CN 含通配符字符，ACL 模式匹配会拒绝该客户端（源码 `acl_check.c` 对含 `+`/`#` 的 username 或 clientid 记日志并拒绝；`plugin_acl_check.c` 预检还包含 `/`），测试证书 CN 只用 `[A-Za-z0-9_-]`。
2. **ACL 文件方向与订阅语义。** `pattern read <NS>/%c/cmd` 授权该客户端 ID 接收下发主题的消息（Broker→客户端）；`pattern write <NS>/%c/res` 授权该客户端 ID 向结果主题发布（客户端→Broker）。`read`/`write` 不是对称直觉：发布 `cmd` 需要写权限、订阅 `res` 需要读权限，因此测试操作端若要与本客户端交互，须在另行维护的测试 ACL 中增加自己的 `user`/`topic` 规则（本卡生成的 ACL 按清单行只含这两条 `pattern`，`--selftest` 用 Broker 侧 `inject` 模拟授权操作端下发）。易错点：Mosquitto `v2.1.4` 的 `acl-file` 插件在 `acl_file__check` 中对订阅/取消订阅动作直接放行（源码节选与 [拆解注释 04](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/拆解注释/04-ACL判定插件安全与配置网络边界注释.md) 第 5 节），订阅请求本身可能得到成功 SUBACK，但分发时 `subs.c` 的 `MOSQ_ACL_READ` 检查会过滤无读权限的消息；不要用“SUBACK 成功”推断已获读权限。`pattern` 规则对所有客户端生效，不受前面 `user` 行作用域限制；ACL 行首 `#` 为注释，格式错误会让 Broker 启动失败（`acl_parse.c`），所以 `--check-broker` 需核对启动日志。
3. **TLS 参数与证书链。** 客户端 `client.tls_set(ca_certs=<CA_PEM>, certfile=<CLIENT_CERT>, keyfile=<CLIENT_KEY>, cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)`（清单行中的 `TLSv1_2` 在 Python 3.10+ 对应 `ssl.PROTOCOL_TLSv1_2`，会固定只协商 TLS 1.2，并已标记废弃；如需允许 TLS 1.3 同时设下限 1.2，可改用 `ssl.PROTOCOL_TLS_CLIENT` 并通过 `tls_set_context` 设置 `minimum_version=ssl.TLSVersion.TLSv1_2`），随后 `tls_insecure_set(False)`。证书路径不存在或不可读在 `--run` 前按 `E_ARG`/`E_PERM` 拒绝，证书链或主机名校验失败在握手阶段归 `E_VERIFY`；测试 CA 与服务端证书 SAN 应写 `<MQTT_HOST>` 对应的测试名/IP，示例只用 `127.0.0.1`、`lab.test` 与占位路径。客户端不提供明文降级或跳过校验开关。
4. **MQTT 5 会话与 QoS 1 订阅。** `Client(..., client_id=<IMPLANT_ID>, protocol=MQTTv5)` 建连时通过 `Properties(PacketTypes.CONNECT)` 设 `SessionExpiryInterval=<SESSION_TTL>`，`connect(..., keepalive=30, clean_start=False, properties=...)` 要求 Broker 保留会话与离线期间的 QoS 1 队列，重连时沿用同一客户端 ID；`on_connect` 每次都重新订阅 `<NS>/<IMPLANT_ID>/cmd`（幂等），因为 Broker 可能重启或会话已过期。订阅使用 `SubscribeOptions(qos=1, noLocal=False, retainAsPublished=False, retainHandling=2)`：`qos=1` 为至少一次、`retainHandling=2` 表示订阅时不发送保留消息，`on_message` 再显式跳过 `msg.retain` 为真的消息，确保“非 retained”的命令约定不被旧保留消息击穿。paho-mqtt 2.x 易错点：向 `client.subscribe(topic, options=...)` 传 `SubscribeOptions` 时 `qos` 参数须保持默认 0（实际 QoS 由 `options.qos=1` 指定），同时传 `qos=1` 会触发 `ValueError`。Broker 源码默认 `max_queued_messages=1000`、`max_inflight_messages=20`、`persistence false`（`src/conf.c` 第 340–344 行），示例不启用持久化，Broker 重启会丢会话和离线队列；正常退出时客户端在 DISCONNECT 属性中设 `SessionExpiryInterval=0` 立即清理会话，异常断线则等 `<SESSION_TTL>` 过期。
5. **`task_id` 去重、QoS 1 重投与结果缓存。** QoS 1 下 Broker 在 PUBLISH/PUBREL 重发时把 DUP 置 1（源码 `src/database.c` 第 1403–1420 行），断线重连或 PUBACK 丢失都可能再次投递同一任务；客户端按 16 位小写十六进制 `task_id` 去重，缓存上限 512 条，命中重复时不再执行 `ping`/`echo`，而是重发上次缓存的结果载荷，保证结果不因一次发布失败而丢失；被拒绝但带合法 `task_id` 的任务同样缓存拒绝结果，避免毒丸循环。新任务结果先写入缓存再调用发布；发布仅检查 `MQTTMessageInfo.rc`，单线程 `loop()` 下禁止在 `on_message` 内调用 `wait_for_publish()`。发布参数为 `qos=<QOS>`（默认 1，允许 0/1/2）、`retain=False`，并在 `Properties(PacketTypes.PUBLISH)` 设置 `MessageExpiryInterval=<MSG_TTL>` 与 `ContentType="application/json"`；Broker 按 `expiry_time = db.now_real_s + interval` 计算并在转发时递减过期时间（`src/database.c`），过期消息不会长期留在离线队列。
6. **断线重连、`Retry-After` 与退避。** 客户端不依赖 `loop_forever()` 的固定重连，而是每轮新建 `Client` 实例、`connect()` 后在本线程轮询 `client.loop(timeout=0.5)`；CONNACK 拒绝 `0x86`（Bad user name or password）、`0x87`（Not authorized）、`0x8A`（Banned）立即退出 4（`E_AUTH`），`0x88`（Server unavailable）、`0x89`（Server busy）与连接拒绝、超时、非正常断线进入重试，连续 8 次失败退出 2。**MQTT 5 规范没有名为 `Retry-After` 的 CONNACK/DISCONNECT 属性**；本卡把 `Retry-After` 实现为受控测试 Broker 插件或测试网关在 CONNACK/DISCONNECT `User Property` 中提供的秒数字段（不区分大小写，单次上限 3600 秒），存在时优先使用并记 `source=retry_after`，缺失时使用 1→2→4…封顶 120 秒的指数退避（`source=backoff`）。受控 TLS 终止代理若返回 HTTP `Retry-After`，应在测试侧转换为该字段或在运维层暂停启动。`--run --max-seconds` 到点后发送带 `SessionExpiryInterval=0` 的 DISCONNECT 并退出 0。
7. **主题与载荷格式。** 命名空间 `<NS>` 仅 `[A-Za-z0-9_-]{1,32}`，`<IMPLANT_ID>` 与 `task_id` 仅 16 位小写十六进制，命令主题 `<NS>/<IMPLANT_ID>/cmd`，结果主题 `<NS>/<IMPLANT_ID>/res`；不得在主题或载荷放口令、令牌、密钥或真实主机信息。任务载荷为 UTF-8 JSON 对象：`{"v":1,"task_id":"<TASK_ID>","command":"ping"}` 或 `{"v":1,"task_id":"<TASK_ID>","command":"echo","text":"..."}`；结果载荷为 `{"v":1,"type":"result","task_id":"<TASK_ID>","rc":0,"err":"E_OK","data":"pong","ts":<EPOCH_MS>}`。任务 JSON 经严格解析（拒绝非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、未知版本与非支持命令）；非法载荷超过 64 KiB 归 `E_FRAME`（3），语法错归 `E_JSON`（3），版本不符归 `E_VERSION`（3），其余参数类归 `E_ARG`（1）。客户端本身不发布 retained 消息，若收到 `retain=true` 的命令则记 `task.retained` 并忽略。
8. **Broker 日志、配置校验与观测前提。** `mosquitto -c <CONF> -v`（本卡 `--check-broker` 以约 2 秒超时运行后终止）会在前台打印配置与启动日志；配置错误（未知指令、证书/ACL 文件打不开、端口占用）使进程在超时前非零退出并归 `E_VERIFY`。连接日志为 `New connection from <ip>:<port> on port 8883.`（`src/net.c` 第 269 行）与 `New client connected from <ip>:<port> as <clientid> (p5, c0, k30, u'<username>')`（`src/handle_connect.c` 第 211–217 行），TLS 协商日志为 `Client <clientid> negotiated <version> cipher <name>`（第 233–237 行）；`Denied PUBLISH ...` 在 `src/handle_publish.c` 第 76–80、375–379 行以 DEBUG 级别输出，订阅成功日志 `%s %d %s`（客户端 ID、QoS、主题）仅在 `log_type subscribe` 启用时输出（`src/handle_subscribe.c` 第 249 行），因此检测采集需要 `log_type all` 或至少包含 `warning`/`notice`/`subscribe`/`debug`，否则只有连接与错误类日志。`persistence false` 下 Broker 重启后看不到旧保留消息与旧队列，但 `retain` 消息仍可在运行期内存中存在，客户端订阅已用 `retainHandling=2` 规避。
9. **生成配置的路径与主机约束。** `mosquitto.conf` 的 `cafile`/`certfile`/`keyfile`/`acl_file` 参数按空白分词，含空格路径会被截断；本卡在配置校验阶段拒绝路径空白字符与 `..` 段，`--emit-config` 输出目录也遵守同样检查，测试时从仓库工作目录运行 `mosquitto -c` 或把所有证书路径改为绝对路径。`listener` 绑定地址取 `<MQTT_HOST>`，默认回环；隔离靶场如 Broker 与客户端分机，把 `<MQTT_HOST>` 设为测试网段内的 Broker 地址并在主机防火墙只放行测试客户端网段到 `<MQTT_PORT>`，不要为方便改成 `0.0.0.0` 或开放明文 `1883`。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02 第 2.4 节；其余 12 个为本卡通道/Broker 占位符，按 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（D02/D18 总表由维护者登记合并，本卡不修改公共文件）。`<BROKER_CERT>`、`<BROKER_KEY>` 只用于生成的 Broker 配置，不参与客户端 TLS 握手；`<CLIENT_KEY>`/`<BROKER_KEY>` 只记路径，不读内容、不写日志。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<MQTT_HOST>`（本卡新增） | host，默认 `127.0.0.1` | `mqtt_host` | `CSKF_MQTT_HOST` | `--mqtt-host` | Broker 地址与生成配置的 `listener` 绑定地址；1–253 字符，`[A-Za-z0-9.-]`，不含 scheme、端口与路径；默认仅回环 |
| `<MQTT_PORT>`（本卡新增） | uint16，默认 `8883` | `mqtt_port` | `CSKF_MQTT_PORT` | `--mqtt-port` | Broker TLS 监听与客户端连接端口，1–65535；默认 8883，不使用明文 1883 |
| `<NS>`（本卡新增） | string，默认 `cskf-lab` | `ns` | `CSKF_NS` | `--ns` | 主题命名空间，`^[A-Za-z0-9_-]{1,32}$`；命令/结果主题为 `<NS>/<IMPLANT_ID>/cmd` 与 `/res`，ACL 为 `<NS>/%c/cmd`、`<NS>/%c/res` |
| `<IMPLANT_ID>`（本卡新增） | string，默认 `a1b2c3d4e5f60718` | `implant_id` | `CSKF_IMPLANT_ID` | `--implant-id` | MQTT 5 `client_id`、主题中段、日志 `session_id`；`^[0-9a-f]{16}$`，避免 `+`/`#`/`/` 等 ACL 模式危险字符 |
| `<CA_PEM>`（本卡新增） | path，默认 `./certs/ca.crt` | `ca_pem` | `CSKF_CA_PEM` | `--ca-pem` | 自建测试 CA 证书 PEM；客户端 `ca_certs` 与 Broker `cafile` 共用；长度 ≤260，无空白与控制字符，不含 `..` 段 |
| `<CLIENT_CERT>`（本卡新增） | path，默认 `./certs/client.crt` | `client_cert` | `CSKF_CLIENT_CERT` | `--client-cert` | 测试客户端证书 PEM（由测试 CA 签发，CN 映射为用户名）；仅路径，不提交含真实域名的证书 |
| `<CLIENT_KEY>`（本卡新增） | path，默认 `./certs/client.key` | `client_key` | `CSKF_CLIENT_KEY` | `--client-key` | 测试客户端私钥 PEM；权限仅当前用户可读；不提交、不日志、不进抓包归档 |
| `<BROKER_CERT>`（本卡新增） | path，默认 `./certs/broker.crt` | `broker_cert` | `CSKF_BROKER_CERT` | `--broker-cert` | Broker 服务端证书 PEM，写入生成配置 `certfile`；客户端按 `<CA_PEM>` 校验其链与 `<MQTT_HOST>` 匹配 |
| `<BROKER_KEY>`（本卡新增） | path，默认 `./certs/broker.key` | `broker_key` | `CSKF_BROKER_KEY` | `--broker-key` | Broker 服务端私钥 PEM，写入生成配置 `keyfile`；权限仅当前用户或 Mosquitto 运行用户可读，不提交 |
| `<QOS>`（本卡新增） | enum，默认 `1` | `qos` | `CSKF_QOS` | `--qos` | 结果发布 QoS，取值 `0`/`1`/`2`；默认 1 便于观察 QoS 1 重投与 `DUP`，订阅固定 QoS 1 |
| `<MSG_TTL>`（本卡新增） | uint32 秒，默认 `300`，范围 1–86400 | `msg_ttl` | `CSKF_MSG_TTL` | `--msg-ttl` | 结果 PUBLISH 的 MQTT 5 `MessageExpiryInterval` 秒数；Broker 转发时递减，过期不入离线队列 |
| `<SESSION_TTL>`（本卡新增） | uint32 秒，默认 `600`，范围 1–86400 | `session_ttl` | `CSKF_SESSION_TTL` | `--session-ttl` | CONNECT 的 MQTT 5 `SessionExpiryInterval` 秒数；断线期间 Broker 保留会话与 QoS 1 队列的上限；正常 DISCONNECT 置 0 立即清理 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`；显式指定但不存在退出 1（`--selftest` 不读磁盘配置） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不输出；`subscribe.requested`、`result.ack` 等高频事件为 `DEBUG` |

本卡自有命令行开关（非 D02 占位符）：`--selftest`（纯标准库内存自检，不导入 paho-mqtt、不联网、不读写磁盘）、`--emit-config <DIR>`（写出 `mosquitto.conf` 与 `acl`，默认目录常量 `./lab-mosquitto`）、`--check-broker <CONF>`（短暂运行 `mosquitto -c <CONF> -v` 校验配置）、`--run`（mTLS 连接并订阅），四种模式必须四选一，未指定或多选按 `E_ARG` 退出 1；`--max-seconds <N>`（`--run` 持续时间，1–86400，0 表示直到 Ctrl+C，默认 30）；`--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值常量（D02 默认宏层）」。错误归类：未知参数/缺值、CLI 数值语法或范围、主机/命名空间/客户端 ID/路径/枚举非法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符、环境变量整数解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；配置读取的其他 I/O 错误归 `E_INTERNAL`（2）。JSON 未知字段忽略并在 `config.loaded` 后记一次 `WARN` 数量，不打印键名或值。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成或回环测试值，不含证书内容、口令与令牌）：

```json
{
  "mqtt_host": "127.0.0.1",
  "mqtt_port": 8883,
  "ns": "cskf-lab",
  "implant_id": "a1b2c3d4e5f60718",
  "ca_pem": "./certs/ca.crt",
  "client_cert": "./certs/client.crt",
  "client_key": "./certs/client.key",
  "broker_cert": "./certs/broker.crt",
  "broker_key": "./certs/broker.key",
  "qos": 1,
  "msg_ttl": 300,
  "session_ttl": 600,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；证书与私钥放在独立 `certs/` 目录且私钥仅当前用户与 Mosquitto 运行用户可读，密码/私钥内容不进入该 JSON；用完删除配置与证书副本，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生网络流量；JSON 只含路径与数值，若误把真实证书私钥或口令写入配置会被磁盘审计、备份或 EDR 文件内容扫描看到，故本卡禁止放入任何密钥/令牌字段。

`--emit-config ./lab-mosquitto` 生成的 Broker 配置与 ACL 示例（由 `render_mosquitto_conf`/`render_acl` 按配置渲染，路径相对执行目录）：

```ini
# generated by mqtt_topic_channel.py --emit-config
per_listener_settings false
allow_anonymous false
persistence false
listener 8883 127.0.0.1
cafile ./certs/ca.crt
certfile ./certs/broker.crt
keyfile ./certs/broker.key
require_certificate true
use_identity_as_username true
tls_version tlsv1.2
acl_file ./lab-mosquitto/acl
log_dest stderr
log_type all
connection_messages true
```
条件：仅隔离靶场；`listener` 绑定 `<MQTT_HOST>`（默认回环），如跨机测试须在防火墙限定测试客户端网段访问 `<MQTT_PORT>`；证书路径含空白或 `..` 时配置校验退出 1。
检测/噪声：`mosquitto -c ./lab-mosquitto/mosquitto.conf -v` 前台启动会在 `stderr` 打印配置与监听日志；测试前先确认 8883 未被既有 Broker 占用。

ACL 示例由 `--emit-config` 与 `mosquitto.conf` 一同写出，仅授权本客户端 ID 的 cmd 读与 res 写：

```text
# generated by mqtt_topic_channel.py --emit-config
# %c = MQTT client identifier; read = broker->client, write = client->broker.
pattern read cskf-lab/%c/cmd
pattern write cskf-lab/%c/res
```
条件：仅隔离靶场；`listener` 绑定 `<MQTT_HOST>`（默认回环），如跨机测试须在防火墙限定测试客户端网段访问 `<MQTT_PORT>`；证书路径含空白或 `..` 时配置校验退出 1；`--check-broker ./lab-mosquitto/mosquitto.conf` 以约 2 秒前台运行校验，配置错误退出 3。
检测/噪声：Broker 启动后在 `stderr` 打印配置与监听日志；`--check-broker` 会在约 2 秒内终止测试进程，正常路径不残留监听；若端口已被既有 Broker 占用，`mosquitto -c ... -v` 会启动失败并归 `E_VERIFY`，测试前先确认 8883 未被占用。

任务与结果 JSON 示例（主题 `<NS>/<IMPLANT_ID>/cmd` 与 `<NS>/<IMPLANT_ID>/res`）：

```json
{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"echo","text":"mqtt lab ok"}
```
条件：任务只能由具备 ACL 写权限的测试操作端或 Broker 侧注入产生；本卡客户端只接受 `ping` 与不超过 8192 字符的 `echo`；`task_id` 必须为 16 位小写十六进制。
检测/噪声：任务 JSON 在受控 TLS 终止侧或 Broker 调试日志可见，主题结构 `<NS>/<IMPLANT_ID>/cmd` 与 `task_id` 是候选网络特征；载荷不含凭据。

对应的结果 JSON 示例（由客户端发布到结果主题）：

```json
{"v":1,"type":"result","task_id":"0f1e2d3c4b5a6978","rc":0,"err":"E_OK","data":"mqtt lab ok","ts":1797984000000}
```
条件：结果由客户端在 `on_message` 内发布，`qos=<QOS>`、`retain=False` 并带 `MessageExpiryInterval=<MSG_TTL>`；重复 `task_id` 重发缓存结果。
检测/噪声：结果主题 `<NS>/<IMPLANT_ID>/res` 与响应载荷结构在受控 TLS 终止侧或 Broker 调试日志可见；不含凭据，实际场景应视为通道元数据而非敏感数据。
检测/噪声：载荷与主题在受控 TLS 终止侧或 Broker 调试日志可见；主题结构 `<NS>/<IMPLANT_ID>/{cmd,res}` 与任务/结果 JSON 字段是候选网络特征；不含凭据，但若被用于真实场景应视为通道元数据而非敏感数据。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `mqttc2`）、`event`、`session_id`（`<IMPLANT_ID>` 或空串）、`task_id`（16 位小写十六进制或 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`、`bytes`、`duration_ms`；单条 ≤4 KiB。主要事件：`config.loaded`、`config.unknown`、`broker.config_written`、`broker.check`、`selftest.begin`、`selftest.ok`、`connect.attempt`、`connect.ok`、`connect.failed`、`subscribe.requested`、`subscribe.ok`、`subscribe.failed`、`subscribe.denied`、`task.recv`、`task.dedup`、`task.rejected`、`task.failed`、`task.retained`、`result.published`、`result.publish_failed`、`result.ack`、`disconnect`、`reconnect.scheduled`、`run.done`、`stop`、`fatal`。以下为虚构时间戳与示意数值的成功/重连日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"mqttc2","event":"config.loaded","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"mode=run host=127.0.0.1 port=8883 ns=cskf-lab implant_id=a1b2c3d4e5f60718 qos=1 msg_ttl=300 session_ttl=600 log_level=INFO tls=mtls"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"mqttc2","event":"connect.attempt","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"TLS connect keepalive=30 client_id=a1b2c3d4e5f60718","remote_addr":"127.0.0.1:8883"}
{"ts":"2026-12-23T08:00:00.350Z","level":"INFO","component":"mqttc2","event":"connect.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"CONNACK ok session_present=0 keepalive=30","remote_addr":"127.0.0.1:8883"}
{"ts":"2026-12-23T08:00:00.380Z","level":"INFO","component":"mqttc2","event":"subscribe.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"SUBACK granted_qos=[1] topic=cskf-lab/a1b2c3d4e5f60718/cmd","remote_addr":"127.0.0.1:8883"}
{"ts":"2026-12-23T08:00:01.000Z","level":"INFO","component":"mqttc2","event":"task.recv","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task received command=ping","remote_addr":"127.0.0.1:8883","bytes":48}
{"ts":"2026-12-23T08:00:01.005Z","level":"INFO","component":"mqttc2","event":"result.published","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result published qos=1 retain=0 ttl=300","remote_addr":"127.0.0.1:8883","bytes":109}
{"ts":"2026-12-23T08:00:01.006Z","level":"INFO","component":"mqttc2","event":"task.done","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task executed command=ping","remote_addr":"127.0.0.1:8883","bytes":109,"duration_ms":6}
{"ts":"2026-12-23T08:00:01.600Z","level":"INFO","component":"mqttc2","event":"task.dedup","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"duplicate task_id; republish cached result","remote_addr":"127.0.0.1:8883","bytes":109}
{"ts":"2026-12-23T08:00:30.000Z","level":"WARN","component":"mqttc2","event":"disconnect","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"unexpected disconnect rc=0x8e","err":"E_NET: broker connection lost","remote_addr":"127.0.0.1:8883"}
{"ts":"2026-12-23T08:00:30.050Z","level":"WARN","component":"mqttc2","event":"reconnect.scheduled","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"reconnect in 1.0s source=backoff","err":"E_NET: reconnect","remote_addr":"127.0.0.1:8883"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。示例中的字节数、耗时与 `ts` 均为示意值，实际 `task_id` 与结果载荷以测试输入为准。
检测/噪声：本卡 JSONL 是进程自产记录而非 Broker 或系统遥测；行内不含证书/私钥内容、口令、令牌、任务载荷原文或完整结果正文，只记主题方向、`task_id`、长度与结果码。自产日志无告警不代表流量未被记录：Broker 日志、受控 TLS 终止侧与出口防火墙仍各自留有记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--emit-config` 成功写出；`--check-broker` 启动后前台校验通过；`--run` 达到 `--max-seconds` 或收到 Ctrl+C 正常退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选模式；未知参数或缺值；任何占位符格式/范围/枚举/路径非法；显式 `--config` 不存在或指向非文件；`--run` 证书路径不存在（`E_ARG`）；任务解析参数类错误写入结果 `rc=1` 不使进程退出 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | TCP/连接错误、连接重置、CONNACK 服务器不可用/忙、重连超过 8 次（`E_NET`）；CONNACK 超时（`E_TIMEOUT`）；配置读写其他 I/O 错误、未预期异常（`E_INTERNAL`）；单个任务结果发布失败只记 `result.publish_failed` 不使进程退出 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_VERSION` | 配置 JSON 语法/编码/重复键/顶层非对象/超 1 MiB（`E_JSON`）；环境变量数字解析失败或 JSON 类型不符（`E_VERIFY`）；`paho-mqtt` 2.x 缺失、`tls_set`/TLS 握手失败、证书链或主机名校验失败、CONNACK 其他拒绝码、`mosquitto` 不存在、Broker 配置校验失败（`E_VERIFY`）；任务载荷超 64 KiB（`E_FRAME`）或版本不符（`E_VERSION`）写入结果 `rc=3` |
| 4 | `E_PERM` / `E_AUTH` | CONNACK `0x86`/`0x87`/`0x8A` 鉴权拒绝、SUBACK 拒绝（`E_AUTH`/`E_PERM`）；配置文件/证书/输出目录读取或写入 `PermissionError`、`mosquitto` 执行被拒（`E_PERM`）；`--selftest` 断言失败归 `E_VERIFY`（3） |

构建：`python3 -m py_compile mqtt_topic_channel.py`（Python 3.10+；`py_compile` 仅用标准库检查 15 段拼合后的语法，不要求本机安装 `paho-mqtt`；生成的 `__pycache__/` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile mqtt_topic_channel.py`）。

校验：`python3 mqtt_topic_channel.py --selftest`（Python 3.10+ 纯标准库离线自检：不导入 `paho-mqtt`、不打开套接字、不读写磁盘，用内存模拟验证配置合并/校验、Broker 配置与 ACL 渲染、主题通配与 ACL 判定、任务解析/去重/结果发布与 QoS 1 重投、退避与 `Retry-After`；预期 `stdout` 输出 `self-check ok`、退出码 0。Broker 侧另执行 `python3 mqtt_topic_channel.py --emit-config ./lab-mosquitto && mosquitto -c ./lab-mosquitto/mosquitto.conf -v`（或 `--check-broker ./lab-mosquitto/mosquitto.conf`）确认配置有效；`--run` 需另装 `paho-mqtt` 2.x 并准备自建测试 CA、服务端与客户端证书。本卡未在编写环境运行，证据状态为 `文档核对`）。

## 代码单元

源码按职责分为 15 段，文件名 `mqtt_topic_channel.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/15 段」的 `#` 注释即可，保留为普通注释也同样可运行）即得完整单文件程序；所有段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码、主题/任务/退避常量、占位符默认值常量、正则与 `CardError`/`ChannelConfig`/`CliOptions` 三个类型。顶层不导入 `paho-mqtt`，保证 `--selftest` 在只装 Python 3.10+ 的离线机器上可运行；`ChannelConfig` 以属性派生 `cmd_topic`/`res_topic` 与 `remote_addr`，避免在多处重复拼接主题。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# mqtt_topic_channel.py 第 1/15 段：文件头、导入、常量与受控错误类型
"""MQTT 5 主题发布订阅 C2 通道（R-C2X-125，仅授权隔离靶场教学）。

模式：
  --selftest                 纯标准库内存自检，不导入 paho-mqtt、不联网、不读写磁盘；
  --emit-config <DIR>        生成 mosquitto.conf 与 acl 文件；
  --check-broker <CONF>      短暂运行 mosquitto -c <CONF> -v 校验配置；
  --run                      paho-mqtt 2.x 以 mTLS 连接并订阅/发布 MQTT 5 主题。

安全边界：默认只连回环 127.0.0.1:8883 的自建测试 Broker；任务只执行 ping/echo；
不写真实地址、凭据、密钥；日志不记录载荷原文与私钥内容。
"""
from __future__ import annotations

# 仅使用标准库顶层导入；paho-mqtt 在 require_paho() 中延迟导入，--selftest 不依赖它。
import collections
import dataclasses
import datetime
import json
import os
import re
import ssl
import subprocess
import sys
import time
from typing import Any, Callable

# D02 第 5.1 节退出码：0 成功、1 参数、2 网络/远端不可用、3 校验/解析、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 日志组件短名（小写 [a-z0-9_-]+）与级别阈值，默认 INFO。
COMPONENT = "mqttc2"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_THRESHOLD = LEVEL_NUM["INFO"]
DEFAULT_SESSION_ID = ""

# 配置、载荷、去重与重连边界；全部只面向隔离靶场，不引入生产默认值。
MAX_CONFIG_BYTES = 1024 * 1024        # D02 配置文件读取上限 1 MiB
PATH_MAX = 260                        # D02 path 长度上限
TASK_MAX_BYTES = 65536                # 单条任务 JSON 上限，超过归 E_FRAME
ECHO_MAX_CHARS = 8192                 # echo 教学文本上限
DEDUP_MAX = 512                       # task_id 缓存条数，淘汰最旧结果
KEEPALIVE_SEC = 30                    # MQTT keepalive 秒数，清单行固定 30
RECONNECT_MIN_SEC = 1.0               # 指数退避起点
RECONNECT_MAX_SEC = 120.0             # 指数退避上限
RETRY_AFTER_CAP_SEC = 3600.0          # Retry-After 提示单次上限
MAX_RECONNECT_FAILURES = 8            # 连续失败上限，达到后退出 2
CONNACK_TIMEOUT_SEC = 15.0            # 连接后等待 CONNACK 的本地超时
DEFAULT_MAX_SECONDS = 30              # --run 默认持续时间；0 表示直到 Ctrl+C
DEFAULT_BROKER_DIR = "./lab-mosquitto"  # --emit-config 默认输出目录
DEFAULT_CONFIG_FILE = "./cskf.json"   # D02 配置默认路径

# 主题后缀与占位符格式；<NS>、<IMPLANT_ID> 的取值避免 MQTT 主题与 ACL 模式注入。
TOPIC_SUFFIX_CMD = "cmd"
TOPIC_SUFFIX_RES = "res"
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
NS_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
IMPLANT_ID_RE = re.compile(r"^[0-9a-f]{16}$")
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")

# 第 4 层默认值：只指向回环与 ./certs 测试路径，不含真实地址、证书内容与凭据。
DEFAULTS: dict[str, Any] = {
    "mqtt_host": "127.0.0.1",
    "mqtt_port": 8883,
    "ns": "cskf-lab",
    "implant_id": "a1b2c3d4e5f60718",
    "ca_pem": "./certs/ca.crt",
    "client_cert": "./certs/client.crt",
    "client_key": "./certs/client.key",
    "broker_cert": "./certs/broker.crt",
    "broker_key": "./certs/broker.key",
    "qos": 1,
    "msg_ttl": 300,
    "session_ttl": 600,
    "log_level": "INFO",
}
INT_FIELDS = {"mqtt_port", "qos", "msg_ttl", "session_ttl"}
PATH_FIELDS = {"ca_pem", "client_cert", "client_key", "broker_cert", "broker_key"}


class CardError(Exception):
    """受控错误：携带 D02 退出码 code、短码 short 与已清洗的单行 detail。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        # 清洗控制字符并截断到 240 字符，避免异常文本破坏 JSONL 单行结构。
        clean = str(detail).replace("\r", " ").replace("\n", " ").replace("\x00", " ")[:240]
        super().__init__(clean)
        # code 仅允许 D02 的 0–4；非法值按网络/内部分类 2 兜底。
        self.code = code if code in (0, 1, 2, 3, 4) else EXIT_NET
        self.short = short
        self.detail = clean


@dataclasses.dataclass(frozen=True)
class ChannelConfig:
    """配置合并与校验后的只读结果；主题与地址由字段派生，构造后不可修改。"""

    mqtt_host: str
    mqtt_port: int
    ns: str
    implant_id: str
    ca_pem: str
    client_cert: str
    client_key: str
    broker_cert: str
    broker_key: str
    qos: int
    msg_ttl: int
    session_ttl: int
    log_level: str

    @property
    def cmd_topic(self) -> str:
        """任务下行主题：<NS>/<IMPLANT_ID>/cmd，客户端对其只读不写。"""
        return f"{self.ns}/{self.implant_id}/{TOPIC_SUFFIX_CMD}"

    @property
    def res_topic(self) -> str:
        """结果上行主题：<NS>/<IMPLANT_ID>/res，客户端对其只写不读。"""
        return f"{self.ns}/{self.implant_id}/{TOPIC_SUFFIX_RES}"

    @property
    def remote_addr(self) -> str:
        """日志用对端 IP:端口；默认主机为 IPv4/域名，不含 URL userinfo。"""
        return f"{self.mqtt_host}:{self.mqtt_port}"


@dataclasses.dataclass
class CliOptions:
    """命令行解析结果；overrides 保存待合并的 CLI 原字符串，数值转换在配置层完成。"""

    mode: str
    mode_arg: str = ""
    config_path: str = ""
    explicit_config: bool = False
    overrides: dict[str, str] = dataclasses.field(default_factory=dict)
    max_seconds: int = DEFAULT_MAX_SECONDS
```
条件：见卡头前提；本段仅标准库常量、类型与默认值，拼接后作为整个文件头部生效；不依赖 `paho-mqtt` 或 Mosquitto。
检测/噪声：纯常量与类型声明，不产生文件、进程或网络行为；默认值与格式约束不包含真实地址、证书内容、口令与令牌。

### 2. D02 JSON Lines 日志、文本清洗与 Retry-After 提示解析

本段实现 `clean_text`、`utc_now`、`emit_log` 与 `parse_retry_after`：`emit_log` 按 D02 第 4 节输出固定字段 JSON Lines 到 `stderr`，过滤低于 `LOG_THRESHOLD` 的级别，对 `msg`/`err` 单行化并截断；`parse_retry_after` 从 MQTT 5 `CONNACK`/`DISCONNECT` 的 `User Property` 中读取受控测试方约定的 `Retry-After` 秒数，缺失或非法返回 `None`。日志写入失败不抛出异常，避免日志管道关闭中断连接清理。

```python
# mqtt_topic_channel.py 第 2/15 段：D02 JSON Lines 日志、文本清洗与 Retry-After 提示解析
def clean_text(value: Any, limit: int = 256) -> str:
    """把任意值转为单行短文本；输入值可能含 CR/LF/NUL，返回去控制字符并截断到 limit 字符的字符串。"""
    # 将换行、回车与 NUL 替换为空格，确保 msg/err 不破坏 JSONL 一行一对象规则。
    text = str(value).replace("\r", " ").replace("\n", " ").replace("\x00", " ")
    return text[:limit]


def utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入为系统时钟，无失败分支，供 ts 固定字段使用。"""
    # 取 UTC 当前时间并保留毫秒；strftime 输出秒以下用 3 位毫秒补齐。
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level: str, event: str, rc: int, msg: str, *, err: str | None = None,
             remote_addr: str | None = None, bytes_: int | None = None,
             duration_ms: int | None = None, task_id: str = "",
             session_id: str | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；输入为级别/事件/结果码/消息与可选扩展字段，无返回值。

    失败分支：level 非枚举按 INFO 处理；低于 LOG_THRESHOLD 直接丢弃；stderr 不可写时静默忽略。
    session_id 缺省取配置后的默认值；task_id 非 16 位十六进制时写空串。
    """
    # 级别过滤：低于阈值的事件不序列化，减少 DEBUG 日志对输出与性能的影响。
    numeric_level = LEVEL_NUM.get(level.upper(), LEVEL_NUM["INFO"])
    if numeric_level < LOG_THRESHOLD:
        return
    # rc 只取 D02 0–4；非法值按内部/网络错误 2 兜底，防止破坏日志字段约束。
    safe_rc = rc if rc in (0, 1, 2, 3, 4) else EXIT_NET
    # session_id 缺省用植入体 ID（16 位十六进制），不合格式则写空串。
    sid = DEFAULT_SESSION_ID if session_id is None else session_id
    if sid and not IMPLANT_ID_RE.fullmatch(sid):
        sid = ""
    # task_id 仅保留合法 16 位小写十六进制，其余写空串。
    tid = task_id if task_id and TASK_ID_RE.fullmatch(task_id) else ""
    # 按固定字段顺序构造对象；后续可选字段在非空/非负时才加入，不写 null 占位。
    record: dict[str, Any] = {
        "ts": utc_now(),
        "level": level.upper() if level.upper() in LEVEL_NUM else "INFO",
        "component": COMPONENT,
        "event": clean_text(event, 64),
        "session_id": sid,
        "task_id": tid,
        "rc": safe_rc,
        "msg": clean_text(msg, 256),
    }
    # 可选字段 err 截断到 256 字符；remote_addr 只写主机:端口，避免带 URL userinfo。
    if err:
        record["err"] = clean_text(err, 256)
    if remote_addr:
        record["remote_addr"] = clean_text(remote_addr, 128)
    # bytes 与 duration_ms 只接受非负整数，避免布尔值或负值混入统计字段。
    if isinstance(bytes_, int) and not isinstance(bytes_, bool) and bytes_ >= 0:
        record["bytes"] = bytes_
    if isinstance(duration_ms, int) and not isinstance(duration_ms, bool) and duration_ms >= 0:
        record["duration_ms"] = duration_ms
    # 序列化为 UTF-8 单行；优先 unbuffered 写 stderr.buffer，失败时回退文本层。
    try:
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        sys.stderr.buffer.write(line.encode("utf-8"))
        sys.stderr.buffer.flush()
    except (AttributeError, OSError, UnicodeEncodeError):
        try:
            print(json.dumps(record, ensure_ascii=True, separators=(",", ":")), file=sys.stderr, flush=True)
        except OSError:
            pass


def parse_retry_after(properties: Any) -> float | None:
    """从 MQTT 5 属性对象的 UserProperty 中读取 Retry-After 秒数；输入可能为 None，非法返回 None。"""
    # properties 缺失或没有 UserProperty 时直接返回 None，走指数退避默认路径。
    if properties is None:
        return None
    raw = getattr(properties, "UserProperty", None)
    if not raw:
        return None
    # paho 的 UserProperty 可能是 (k, v) 或 [(k, v), ...]，统一成列表逐个检查。
    pairs = raw if isinstance(raw, list) else [raw]
    for item in pairs:
        try:
            key, value = item
        except (TypeError, ValueError):
            continue
        # 仅接受名为 Retry-After 的键（不区分大小写）；值须为十进制浮点字符串。
        if str(key).strip().lower() != "retry-after":
            continue
        try:
            seconds = float(str(value).strip())
        except ValueError:
            return None
        # 仅接受正数且不超过 3600 秒的提示，防止异常 Broker 让客户端无限等待。
        if 0.0 < seconds <= RETRY_AFTER_CAP_SEC:
            return seconds
        return None
    return None
```
条件：见卡头前提；本段另需 `stderr` 可写；`Retry-After` 是受控测试 Broker 插件/网关约定的 MQTT 5 User Property，MQTT 5 标准 CONNACK/DISCONNECT 属性中没有该字段，缺失时由上层指数退避兜底。
检测/噪声：无独立行为，随主流程（配置加载、自检、运行与重连）触发；日志为本程序自产 JSONL，不写载荷原文、私钥或凭据。

### 3. 命令行选项解析与用法说明

本段定义 `VALUE_OPTIONS` 映射、`parse_uint_text`、`usage` 与 `parse_args`：解析四种互斥模式、`--config`、`--max-seconds` 及 13 个字段覆盖项，未知参数、缺值、多模式与越界数值都按 `E_ARG`（退出 1）拒绝；`--help` 打印用法后直接以 0 退出。模式参数值不能为空字符串，避免 `--emit-config ""` 之类输入落到文件系统报错。

```python
# mqtt_topic_channel.py 第 3/15 段：命令行选项解析与用法说明
# 可映射到配置字段的命令行选项；值的类型与范围在 finalize_config 统一校验。
VALUE_OPTIONS = {
    "--mqtt-host": "mqtt_host",
    "--mqtt-port": "mqtt_port",
    "--ns": "ns",
    "--implant-id": "implant_id",
    "--ca-pem": "ca_pem",
    "--client-cert": "client_cert",
    "--client-key": "client_key",
    "--broker-cert": "broker_cert",
    "--broker-key": "broker_key",
    "--qos": "qos",
    "--msg-ttl": "msg_ttl",
    "--session-ttl": "session_ttl",
    "--log-level": "log_level",
}
MODE_FLAGS = {"--selftest": "selftest", "--run": "run", "--emit-config": "emit", "--check-broker": "check"}


def parse_uint_text(text: str) -> int | None:
    """解析纯十进制非负整数；输入字符串，仅 [0-9]{1,10} 合法，返回整数或 None。"""
    # 只接受 ASCII 数字，拒绝符号、空白与小数；长度上限避免超大整数拖慢解析。
    if not re.fullmatch(r"[0-9]{1,10}", text):
        return None
    return int(text, 10)


def usage() -> None:
    """向 stdout 打印命令行用法与四层配置优先级说明；无输入/返回值，不接触网络或磁盘。"""
    print("MQTT 5 topic pub/sub C2 channel (R-C2X-125, isolated lab only)\n"
          "  --selftest                  offline stdlib self-check (no network, no paho)\n"
          "  --emit-config <DIR>         write mosquitto.conf and acl for the lab broker\n"
          "  --check-broker <CONF>       run mosquitto -c <CONF> -v briefly to validate\n"
          "  --run                       mTLS connect with paho-mqtt 2.x and subscribe\n"
          "  --config <FILE>             JSON config (CLI > CSKF_* > JSON > defaults)\n"
          "  --max-seconds <N>           --run duration 0..86400 (0 = until Ctrl+C, default 30)\n"
          "  --mqtt-host/--mqtt-port/--ns/--implant-id/--qos/--msg-ttl/--session-ttl\n"
          "  --ca-pem/--client-cert/--client-key/--broker-cert/--broker-key/--log-level\n"
          "  --help                      print this message\n")


def parse_args(argv: list[str]) -> CliOptions:
    """顺序扫描 argv 返回 CliOptions；缺值、未知参数、多模式、数值越界均抛 CardError(1, "E_ARG")。"""
    # 初始化空模式；后续遇到模式开关时写入，重复指定即拒绝。
    options = CliOptions(mode="")
    i = 0
    while i < len(argv):
        token = argv[i]
        # --help 不进入配置与文件检查，打印用法后以 0 退出。
        if token == "--help":
            usage()
            raise SystemExit(EXIT_OK)
        # 无参数模式开关；若此前已有模式或后续又出现模式则报参数错误。
        if token in ("--selftest", "--run"):
            if options.mode:
                raise CardError(EXIT_ARG, "E_ARG", "multiple modes specified")
            options.mode = MODE_FLAGS[token]
        # 带路径参数的模式开关；缺值或空值均按 E_ARG 拒绝。
        elif token in ("--emit-config", "--check-broker"):
            if options.mode:
                raise CardError(EXIT_ARG, "E_ARG", "multiple modes specified")
            if i + 1 >= len(argv) or not argv[i + 1]:
                raise CardError(EXIT_ARG, "E_ARG", f"{token} requires a non-empty path")
            options.mode = MODE_FLAGS[token]
            options.mode_arg = argv[i + 1]
            i += 1
        # --config 标记显式配置来源：路径不存在时按 E_ARG 拒绝，而非静默跳过。
        elif token == "--config":
            if i + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", "--config requires a path")
            options.config_path = argv[i + 1]
            options.explicit_config = True
            i += 1
        # --max-seconds 只控制 --run 持续时间，允许 0 表示无限直到 Ctrl+C。
        elif token == "--max-seconds":
            if i + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", "--max-seconds requires a value")
            value = parse_uint_text(argv[i + 1])
            if value is None or value > 86400:
                raise CardError(EXIT_ARG, "E_ARG", "--max-seconds must be 0..86400")
            options.max_seconds = value
            i += 1
        # 字段覆盖项：保留原字符串，数值转换在配置层按 CLI 来源归 E_ARG。
        elif token in VALUE_OPTIONS:
            if i + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", f"{token} requires a value")
            options.overrides[VALUE_OPTIONS[token]] = argv[i + 1]
            i += 1
        # 其他一律视为未知参数，避免拼写错误被静默忽略。
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {token}")
        i += 1
    # 未指定任何模式时拒绝，防止误连远端或误写文件。
    if not options.mode:
        raise CardError(EXIT_ARG, "E_ARG", "one of --selftest/--emit-config/--check-broker/--run is required")
    return options
```
条件：见卡头前提；`--emit-config` 与 `--check-broker` 的模式参数必须非空；`--max-seconds` 仅对 `--run` 生效，其他模式忽略该值。
检测/噪声：参数解析阶段只读 argv，不写文件、不建连、不执行 Mosquitto；非法参数统一抛 `CardError(1, "E_ARG")` 并在 `main` 记 `fatal`。

### 4. 严格 JSON 读取与配置文件加载

本段实现 `_no_duplicate_pairs`、`_reject_constant`、`strict_json_loads` 与 `read_config_file`：严格解析配置文件与任务载荷的 JSON，拒绝重复键、`NaN`/`Infinity`，按 D02 限制配置 ≤1 MiB、UTF-8 无 BOM、顶层对象；显式配置不存在或路径非文件退出 1，权限拒绝退出 4，其他 I/O 错误退出 2，JSON 语法/编码/超限退出 3。`read_config_file` 返回 `(对象, 是否找到文件)`，默认路径不存在时跳过文件层。

```python
# mqtt_topic_channel.py 第 4/15 段：严格 JSON 读取与配置文件加载
def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：把 JSON 对象键值对转字典并在发现重复键时抛 ValueError。"""
    obj: dict[str, Any] = {}
    for key, value in pairs:
        # 重复键在配置与任务中均视为非法，避免后写值覆盖前值造成歧义。
        if key in obj:
            raise ValueError(f"duplicate key: {key}")
        obj[key] = value
    return obj


def _reject_constant(value: str) -> Any:
    """parse_constant：拒绝 NaN、Infinity、-Infinity 等非 RFC 8259 数值。"""
    raise ValueError(f"non-finite number: {value}")


def strict_json_loads(text: str) -> Any:
    """按 RFC 8259 严格解析 JSON 文本；输入 str，返回解析对象，重复键或非有限数抛 ValueError。"""
    # json.loads 自身抛 JSONDecodeError（ValueError 子类），调用方统一归 E_JSON。
    return json.loads(text, object_pairs_hook=_no_duplicate_pairs,
                      parse_constant=_reject_constant)


def read_config_file(path: str, explicit: bool) -> tuple[dict[str, Any], bool]:
    """读取并校验配置 JSON；输入路径与是否显式指定，返回 (顶层对象, 是否读到文件)。

    失败分支：显式路径不存在/非文件 E_ARG(1)，读取被拒 E_PERM(4)，其他 I/O 错误 E_INTERNAL(2)，
    超 1 MiB、BOM、非 UTF-8、JSON 语法错或顶层非对象 E_JSON(3)。
    """
    # 路径不存在：显式指定必须报错；默认路径按 D02 跳过文件层继续。
    if not os.path.exists(path):
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "config file not found")
        return {}, False
    # 路径存在但不是普通文件时拒绝，避免把目录或设备文件当 JSON 读取。
    if not os.path.isfile(path):
        raise CardError(EXIT_ARG, "E_ARG", "config path is not a file")
    # 二进制读取多 1 字节用于判断是否超过 1 MiB；读取失败按权限与其他 I/O 分流。
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"config read failed: {type(exc).__name__}") from exc
    # 大小、BOM 与 UTF-8 校验在解析前完成，对应 D02 的 E_JSON 归类。
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config has UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config is not valid UTF-8") from exc
    # 空文件、注释、尾随逗号与重复键都会在严格解析阶段被拒绝。
    try:
        data = strict_json_loads(text)
    except (ValueError, json.JSONDecodeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON invalid") from exc
    # 顶层必须是对象，数组/标量直接拒绝，避免后续字段合并产生歧义。
    if not isinstance(data, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top-level must be object")
    return data, True
```
条件：见卡头前提；本段另需配置文件存在且当前用户可读；`strict_json_loads` 也会被任务解析复用，因此对任务载荷同样拒绝重复键与非有限数。
检测/噪声：无独立行为，随配置加载或任务解析触发；只读打开本地文件，不写磁盘、不产生网络连接；权限拒绝或文件内容异常在 `fatal` 日志中只记短句，不打印文件内容。

### 5. 四层配置合并、类型与范围校验

本段实现 `validate_path_field`、`finalize_config` 与 `load_config`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并 13 个字段，CLI 数值语法/范围错误归 `E_ARG`（1），环境变量数值解析失败与 JSON 字段类型不符归 `E_VERIFY`（3），格式/范围非法归 `E_ARG`（1）；合并后同步设置全局日志阈值与会话 ID，并返回未知 JSON 字段数量供上层记一条 `WARN`。`--selftest` 直接调用 `finalize_config`，不读取磁盘配置。

```python
# mqtt_topic_channel.py 第 5/15 段：四层配置合并、类型与范围校验
def env_var_name(field: str) -> str:
    """把 JSON 小写下划线字段名转为 D02 环境变量名 CSKF_<NAME>。"""
    return "CSKF_" + field.upper()


def validate_path_field(name: str, value: str) -> None:
    """校验证书/私钥路径占位符；仅接受长度 ≤260、无空白与控制字符、不含 .. 段的字符串。"""
    # 空值、超长或在 mosquitto.conf 中会被空白分词的路径直接拒绝。
    if not value or len(value) > PATH_MAX or any(ch.isspace() for ch in value):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} path invalid or contains whitespace")
    # NUL/换行会破坏文件路径与生成的配置行，必须拒绝。
    if any(ch in value for ch in "\x00\r\n"):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} path contains control characters")
    # 路径分段不得出现 ..，避免越出工作目录写入或读取意外文件。
    if any(part == ".." for part in re.split(r"[\\/]+", value)):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} path must not contain ..")
    return


def finalize_config(cli_overrides: dict[str, str], file_values: dict[str, Any],
                    env_values: dict[str, str]) -> tuple[ChannelConfig, int]:
    """合并三层输入与默认值并校验；输入为 CLI/JSON/环境变量原始值，返回 (ChannelConfig, 未知字段数)。

    失败分支：CLI 数值/格式/范围非法 E_ARG(1)；环境变量数值解析失败或 JSON 类型不符 E_VERIFY(3)。
    """
    # 未知 JSON 字段只计数不报错，由调用方在日志阈值生效后记一条 WARN。
    unknown = len(set(file_values) - set(DEFAULTS))
    merged: dict[str, Any] = {}
    for field, default in DEFAULTS.items():
        source = "default"
        raw: Any = default
        # 优先级 1：命令行原字符串，数值解析失败归 CLI 参数错误 E_ARG。
        if field in cli_overrides:
            source = "cli"
            raw = cli_overrides[field]
        # 优先级 2：CSKF_* 环境变量，空字符串按未设置处理，数值解析失败归 E_VERIFY。
        elif env_values.get(field) not in (None, ""):
            source = "env"
            raw = env_values[field]
        # 优先级 3：JSON 文件字段，保持原始类型交给下方类型检查。
        elif field in file_values:
            source = "json"
            raw = file_values[field]
        # 按字段类型转换；bool 是 int 子类，必须单独排除，防止 true 被当作 1。
        if field in INT_FIELDS:
            if source in ("cli", "env"):
                value = parse_uint_text(str(raw))
                if value is None:
                    code, short = (EXIT_ARG, "E_ARG") if source == "cli" else (EXIT_VERIFY, "E_VERIFY")
                    raise CardError(code, short, f"{field} is not a decimal integer")
            elif source == "json":
                if isinstance(raw, bool) or not isinstance(raw, int):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", f"{field} must be an integer in JSON")
                value = raw
            else:
                value = int(default)
        else:
            if source in ("cli", "env", "json"):
                if not isinstance(raw, str):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", f"{field} must be a string")
                value = raw
            else:
                value = str(default)
        merged[field] = value
    # 主机、端口、命名空间、客户端 ID、QoS 与 TTL 的范围/格式校验；失败归 E_ARG。
    if not HOST_RE.fullmatch(merged["mqtt_host"]):
        raise CardError(EXIT_ARG, "E_ARG", "mqtt_host must be host/IP without scheme or port")
    if not 1 <= merged["mqtt_port"] <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", "mqtt_port must be 1..65535")
    if not NS_RE.fullmatch(merged["ns"]):
        raise CardError(EXIT_ARG, "E_ARG", "ns must match ^[A-Za-z0-9_-]{1,32}$")
    if not IMPLANT_ID_RE.fullmatch(merged["implant_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "implant_id must be 16 lowercase hex characters")
    if merged["qos"] not in (0, 1, 2):
        raise CardError(EXIT_ARG, "E_ARG", "qos must be 0, 1 or 2")
    if not 1 <= merged["msg_ttl"] <= 86400:
        raise CardError(EXIT_ARG, "E_ARG", "msg_ttl must be 1..86400 seconds")
    if not 1 <= merged["session_ttl"] <= 86400:
        raise CardError(EXIT_ARG, "E_ARG", "session_ttl must be 1..86400 seconds")
    if merged["log_level"] not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    # 五个路径字段统一检查；只校验格式，不在配置阶段要求文件存在（--selftest 无证书）。
    for field in PATH_FIELDS:
        validate_path_field(field, merged[field])
    # 按固定字段构造不可变配置对象；属性 cmd_topic/res_topic 在类型内派生。
    cfg = ChannelConfig(
        mqtt_host=merged["mqtt_host"],
        mqtt_port=merged["mqtt_port"],
        ns=merged["ns"],
        implant_id=merged["implant_id"],
        ca_pem=merged["ca_pem"],
        client_cert=merged["client_cert"],
        client_key=merged["client_key"],
        broker_cert=merged["broker_cert"],
        broker_key=merged["broker_key"],
        qos=merged["qos"],
        msg_ttl=merged["msg_ttl"],
        session_ttl=merged["session_ttl"],
        log_level=merged["log_level"],
    )
    return cfg, unknown


def load_config(cli: CliOptions) -> tuple[ChannelConfig, int]:
    """解析配置路径、读取文件与环境变量并合并；输入已解析的 CliOptions，返回 (配置, 未知字段数)。"""
    # 配置路径优先级：--config > CSKF_CONFIG > 默认 ./cskf.json；后两者存在时都视为显式。
    env_config = os.environ.get("CSKF_CONFIG")
    if cli.config_path:
        config_path, explicit = cli.config_path, True
    elif env_config:
        config_path, explicit = env_config, True
    else:
        config_path, explicit = DEFAULT_CONFIG_FILE, False
    # 读取 JSON 文件层；默认路径缺失返回空字典，显式路径缺失由 read_config_file 抛错。
    file_values, _ = read_config_file(config_path, explicit)
    # 收集本卡字段对应的 CSKF_* 环境变量；空字符串按未设置处理。
    env_values: dict[str, str] = {}
    for field in DEFAULTS:
        raw = os.environ.get(env_var_name(field))
        if raw not in (None, ""):
            env_values[field] = raw
    # 合并与校验；校验失败在日志阈值更新前抛出，main 用原 INFO 阈值仍会输出 ERROR fatal。
    cfg, unknown = finalize_config(cli.overrides, file_values, env_values)
    # 更新全局日志阈值与默认 session_id，供本进程后续 emit_log 使用。
    global LOG_THRESHOLD, DEFAULT_SESSION_ID
    LOG_THRESHOLD = LEVEL_NUM[cfg.log_level]
    DEFAULT_SESSION_ID = cfg.implant_id
    return cfg, unknown
```
条件：见卡头前提；环境变量仅在当前会话临时设置，不写入用户级或系统级配置；默认路径不存在时跳过文件层；`--config` 或 `CSKF_CONFIG` 显式指定但不存在/不可读按 `E_ARG`/`E_PERM` 退出。
检测/噪声：读取配置与环境变量不产生网络连接；`config.loaded` 只输出合并后的主机、端口、命名空间、ID、QoS、TTL 与日志级别，不输出证书/私钥内容或环境变量原值。

### 6. 主题通配匹配、ACL 模式渲染与内存 ACL 判定

本段实现 `topic_matches`、`acl_patterns`、`acl_lines` 与 `acl_allows`：`topic_matches` 按 MQTT 通配语义匹配 `+`/`#`；`acl_patterns` 生成两条 `pattern read <NS>/%c/cmd`、`pattern write <NS>/%c/res`；`acl_allows` 在内存中复现 Mosquitto `v2.1.4` 文件 ACL 的 `%c` 替换、`+`/`#`/`/` 危险客户端 ID 拒绝与读写方向判定，供 `--selftest` 与 `InMemoryBroker` 使用，不替代真实 Broker 的 ACL 解析器。

```python
# mqtt_topic_channel.py 第 6/15 段：主题通配匹配、ACL 模式渲染与内存 ACL 判定
def topic_matches(topic_filter: str, topic: str) -> bool:
    """按 MQTT 主题过滤规则匹配；输入过滤器与发布主题，返回是否命中。"""
    # 空过滤器或空主题在 MQTT 中不合法，直接视为不匹配。
    if not topic_filter or not topic:
        return False
    # 逐级比较；'#' 只能位于最后一级并匹配剩余层级（包括零层）。
    filter_parts = topic_filter.split("/")
    topic_parts = topic.split("/")
    i = 0
    while i < len(filter_parts):
        part = filter_parts[i]
        if part == "#":
            return i == len(filter_parts) - 1
        # 过滤器层级多于主题层级时无法匹配。
        if i >= len(topic_parts):
            return False
        # '+' 匹配任意单层；普通层级须完全相等。
        if part != "+" and part != topic_parts[i]:
            return False
        i += 1
    # 过滤器耗尽后主题也必须恰好耗尽，不能多出层级。
    return i == len(topic_parts)


def acl_patterns(cfg: ChannelConfig) -> list[tuple[str, str]]:
    """返回本客户端的两条 ACL 模式（访问类型, 模式）；顺序固定为命令行读、结果写。"""
    return [
        ("read", f"{cfg.ns}/%c/{TOPIC_SUFFIX_CMD}"),
        ("write", f"{cfg.ns}/%c/{TOPIC_SUFFIX_RES}"),
    ]


def acl_lines(cfg: ChannelConfig) -> list[str]:
    """把 ACL 模式渲染成 Mosquitto acl_file 行；每行形式为 pattern <access> <topic>。"""
    return [f"pattern {access} {pattern}" for access, pattern in acl_patterns(cfg)]


def acl_allows(patterns: list[tuple[str, str]], client_id: str, topic: str, access: str) -> bool:
    """内存复现文件 ACL 判定；输入模式表、客户端 ID、主题与 read/write，返回是否允许。

    Mosquitto acl_check.c 对含 +/# 的 clientid 直接拒绝，plugin_acl_check.c 预检还拒绝 /；
    本函数同时拒绝这三类字符，且仅支持本卡用到的 %c（遇到 %u 模式因无用户名返回不匹配）。
    """
    # 客户端 ID 为空或含通配符/斜杠时，ACL 模式展开不安全，按源码语义拒绝。
    if not client_id or any(ch in client_id for ch in "+#/"):
        return False
    # 逐条匹配：访问类型需覆盖请求动作，模式展开 %c 后再做主题通配匹配。
    for pattern_access, pattern in patterns:
        if pattern_access != "readwrite" and pattern_access != access:
            continue
        if "%u" in pattern:
            continue
        expanded = pattern.replace("%c", client_id)
        if topic_matches(expanded, topic):
            return True
    # 没有任何允许项命中时默认拒绝，与 Mosquitto ACL 总入口的默认拒绝兜底一致。
    return False
```
条件：见卡头前提；本段为纯内存字符串计算，不接触 Broker；`acl_allows` 只覆盖本卡两条 `%c` 模式与 deny 缺失的简化子集，真实 Broker 还执行 `$SYS` 预检、ACL 行解析与按监听器设置，需以 `mosquitto -c ... -v` 与 Broker 日志为准。
检测/噪声：无独立行为，随 `--selftest` 与 `InMemoryBroker` 触发；不产生网络、文件或进程事件。

### 7. 任务解析、结果构造、去重缓存与退避策略

本段实现 `TaskRejected`、`extract_task`、`execute_task`、`build_result_payload`、`DedupCache` 与 `Backoff`：`extract_task` 严格解析任务 JSON 并校验 `task_id`/版本/命令/文本长度，错误携带 D02 分类 `rc`、短码与已识别的 `task_id`；`build_result_payload` 生成紧凑结果 JSON；`DedupCache` 以 `OrderedDict` 保存最近 512 个 `task_id` 到结果载荷的映射；`Backoff` 提供 1→2→4…封顶 120 秒的指数退避与 `Retry-After` 优先路径。

```python
# mqtt_topic_channel.py 第 7/15 段：任务解析、结果构造、去重缓存与退避策略
class TaskRejected(Exception):
    """任务解析/校验失败：携带结果 rc、错误短码、说明与可选的已识别 task_id。"""

    def __init__(self, rc: int, short: str, detail: str, task_id: str | None = None) -> None:
        super().__init__(detail)
        # rc 取 D02 分类值 1/2/3；err 写短码，由结果 JSON 与日志共用。
        self.rc = rc
        self.err = short
        self.detail = detail
        self.task_id = task_id


def extract_task(payload: bytes) -> tuple[str, str, str]:
    """解析任务载荷；输入原始字节，返回 (task_id, command, text)，失败抛 TaskRejected。"""
    # 大小上限先于解码检查，超限归 E_FRAME(3)；UTF-8 解码失败归 E_JSON(3)。
    if len(payload) > TASK_MAX_BYTES:
        raise TaskRejected(3, "E_FRAME", "task payload exceeds 64 KiB")
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TaskRejected(3, "E_JSON", "task payload is not UTF-8") from exc
    if not text.strip():
        raise TaskRejected(3, "E_JSON", "task payload is empty")
    # 严格 JSON 解析：拒绝重复键与非有限数，语法错归 E_JSON(3)。
    try:
        obj = strict_json_loads(text)
    except (ValueError, json.JSONDecodeError) as exc:
        raise TaskRejected(3, "E_JSON", "task JSON invalid") from exc
    # 顶层必须是对象，否则无法读取 task_id 与 command。
    if not isinstance(obj, dict):
        raise TaskRejected(3, "E_VERIFY", "task top-level must be object")
    # task_id 先校验：合法后作为后续拒绝结果的关联 ID；非法时无法关联，返回空。
    task_id = obj.get("task_id")
    if not isinstance(task_id, str) or not TASK_ID_RE.fullmatch(task_id):
        raise TaskRejected(1, "E_ARG", "task_id missing or invalid")
    # 版本必须为整数 1；bool True 在 Python 中等于 1，需单独排除。
    version = obj.get("v")
    if isinstance(version, bool) or version != 1:
        raise TaskRejected(3, "E_VERSION", "unsupported task version", task_id)
    # 只允许 ping 与 echo 两个教学命令，其他命令以 rc=1 拒绝但不退出进程。
    command = obj.get("command")
    if command not in ("ping", "echo"):
        raise TaskRejected(1, "E_ARG", "unsupported command", task_id)
    # echo 需要字符串 text 且不超过 8192 字符；ping 不读取 text。
    echo_text = ""
    if command == "echo":
        raw_text = obj.get("text")
        if not isinstance(raw_text, str) or len(raw_text) > ECHO_MAX_CHARS:
            raise TaskRejected(1, "E_ARG", "echo text missing or too long", task_id)
        echo_text = raw_text
    return task_id, command, echo_text


def execute_task(command: str, text: str) -> str:
    """执行受限教学任务；输入 command 与 text，返回 data 字符串；不支持 shell 或任意命令。"""
    # ping 返回固定 pong；echo 原样回显已限长的文本。
    if command == "ping":
        return "pong"
    if command == "echo":
        return text
    # 正常情况下 extract_task 已拦截未知命令，此处作为防御性兜底。
    raise ValueError(f"unsupported command: {command}")


def build_result_payload(task_id: str, rc: int, err: str, data: str,
                         ts_ms: int | None = None) -> bytes:
    """构造结果 JSON 字节；输入 task_id/rc/短码/data 与可选毫秒时间戳，返回 UTF-8 紧凑 JSON。"""
    # ts 缺省取当前 UTC epoch 毫秒；载荷字段与卡内任务/结果示例保持一致。
    timestamp = int(time.time() * 1000) if ts_ms is None else ts_ms
    obj = {
        "v": 1,
        "type": "result",
        "task_id": task_id,
        "rc": rc,
        "err": err,
        "data": data,
        "ts": timestamp,
    }
    # ensure_ascii=False 保留中文回显，separators 去除多余空白，便于观察字节数。
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class DedupCache:
    """有界 task_id→结果载荷缓存；满 512 条时淘汰最旧项，避免无限占用内存。"""

    def __init__(self, limit: int = DEDUP_MAX) -> None:
        self.limit = limit
        # OrderedDict 维持插入/访问顺序，popitem(last=False) 淘汰最旧。
        self._items: collections.OrderedDict[str, bytes] = collections.OrderedDict()

    def get(self, task_id: str) -> bytes | None:
        """查询已缓存结果；命中返回载荷字节，未命中返回 None。"""
        return self._items.get(task_id)

    def put(self, task_id: str, result_payload: bytes) -> None:
        """写入或刷新 task_id 结果，并把条目移到最新端；超出上限时淘汰最旧项。"""
        # 重复写入时覆盖旧结果并移到末尾，保持最近使用项不被优先淘汰。
        self._items[task_id] = result_payload
        self._items.move_to_end(task_id)
        # 循环淘汰直到不超过 limit；limit 固定 512，循环至多执行一次。
        while len(self._items) > self.limit:
            self._items.popitem(last=False)

    def __len__(self) -> int:
        """返回当前缓存条目数，供调试与自检断言。"""
        return len(self._items)


class Backoff:
    """断线重连退避：默认 1→2→4…封顶 120 秒；收到 Retry-After 提示时优先采用提示值。"""

    def __init__(self, base: float = RECONNECT_MIN_SEC, cap: float = RECONNECT_MAX_SEC,
                 hint_cap: float = RETRY_AFTER_CAP_SEC) -> None:
        self.base = base
        self.cap = cap
        self.hint_cap = hint_cap
        # 当前下一次普通退避值；reset() 恢复到 base。
        self._next = base

    def reset(self) -> None:
        """连接成功后重置指数退避序列。"""
        self._next = self.base

    def next_delay(self, retry_after: float | None = None) -> tuple[float, str]:
        """计算下次等待秒数与来源；输入可选 Retry-After 秒数，返回 (秒数, "retry_after"|"backoff")。"""
        # Retry-After 为正数时优先采用并封顶 3600 秒，不推进普通指数序列。
        if retry_after is not None and retry_after > 0:
            return min(float(retry_after), self.hint_cap), "retry_after"
        # 普通路径返回当前值后倍增，封顶 120 秒；返回来源标签用于日志区分。
        delay = self._next
        self._next = min(self._next * 2.0, self.cap)
        return delay, "backoff"
```
条件：见卡头前提；本段为纯内存计算，不接触网络或磁盘；`extract_task` 只接受 `ping`/`echo` 与 16 位十六进制 `task_id`，`echo` 文本不超过 8192 字符；`DedupCache` 淘汰最旧结果后，同一旧任务若再次投递会重新执行幂等教学命令。
检测/噪声：无独立行为，随 `ChannelEngine` 处理消息或 `--selftest` 触发；不产生网络、文件或进程事件。

### 8. 通道引擎：去重执行、结果缓存与发布

本段实现 `ChannelEngine`，把 paho 回调与内存模拟共用的业务逻辑集中到 `handle_payload` 与 `_publish_result`：解析任务、命中缓存则重发缓存结果、新任务则执行并先缓存再发布；对带合法 `task_id` 的拒绝任务发布 `rc=1/3` 结果，对无法关联 ID 的非法载荷只记日志；发布器为可注入回调（`publisher(topic, payload, qos, msg_ttl)`），在 `--run` 中绑定 paho 的 `publish`，在 `--selftest` 中绑定内存记录器。

```python
# mqtt_topic_channel.py 第 8/15 段：通道引擎（去重执行、结果缓存与发布）
class ChannelEngine:
    """任务处理核心：与 paho 客户端解耦，输入原始任务字节，经 publisher 发布结果。"""

    def __init__(self, cfg: ChannelConfig, publisher: Callable[[str, bytes, int, int], None],
                 remote_addr: str = "") -> None:
        self.cfg = cfg
        self.publisher = publisher
        self.dedup = DedupCache()
        # remote_addr 用于日志关联对端；缺省取配置主机:端口。
        self.remote_addr = remote_addr or cfg.remote_addr

    def handle_payload(self, payload: bytes) -> None:
        """处理一条任务载荷；输入原始字节，无返回值；解析失败与执行失败均在内部记日志并收束。"""
        # 解析任务：失败时若已识别合法 task_id，则发布对应 rc 的拒绝结果并缓存。
        try:
            task_id, command, echo_text = extract_task(payload)
        except TaskRejected as exc:
            emit_log("WARN" if exc.rc < 3 else "ERROR", "task.rejected", exc.rc,
                     f"task rejected: {exc.detail}", err=f"{exc.err}: {exc.detail}",
                     task_id=exc.task_id or "", bytes_=len(payload), remote_addr=self.remote_addr)
            # 无法关联 task_id 的载荷没有结果主题的关联 ID，只记日志不发布。
            if exc.task_id:
                rejected = build_result_payload(exc.task_id, exc.rc, exc.err, exc.detail)
                self.dedup.put(exc.task_id, rejected)
                self._publish_result(exc.task_id, rejected)
            return
        # 去重命中：不重复执行命令，只重发缓存结果，抵御 QoS 1 重投或重连补发。
        cached = self.dedup.get(task_id)
        if cached is not None:
            emit_log("INFO", "task.dedup", 0, "duplicate task_id; republish cached result",
                     task_id=task_id, bytes_=len(cached), remote_addr=self.remote_addr)
            self._publish_result(task_id, cached)
            return
        # 新任务：记录接收日志并执行受限命令，异常按 E_INTERNAL(2) 生成失败结果。
        emit_log("INFO", "task.recv", 0, f"task received command={command}",
                 task_id=task_id, bytes_=len(payload), remote_addr=self.remote_addr)
        started = time.monotonic()
        try:
            data = execute_task(command, echo_text)
        except Exception as exc:
            failed = build_result_payload(task_id, EXIT_NET, "E_INTERNAL", "task execution failed")
            self.dedup.put(task_id, failed)
            emit_log("ERROR", "task.failed", EXIT_NET, "task execution failed",
                     err=f"E_INTERNAL: {type(exc).__name__}", task_id=task_id,
                     remote_addr=self.remote_addr)
            self._publish_result(task_id, failed)
            return
        # 正常结果先写入缓存再发布，确保发布失败时重复投递可补发同一结果。
        result_payload = build_result_payload(task_id, EXIT_OK, "E_OK", data)
        self.dedup.put(task_id, result_payload)
        self._publish_result(task_id, result_payload)
        # 记录执行耗时与结果字节数；duration_ms 为执行与构造结果耗时，不含网络等待。
        elapsed_ms = int((time.monotonic() - started) * 1000)
        emit_log("INFO", "task.done", 0, f"task executed command={command}",
                 task_id=task_id, bytes_=len(result_payload), duration_ms=elapsed_ms,
                 remote_addr=self.remote_addr)

    def _publish_result(self, task_id: str, result_payload: bytes) -> None:
        """调用注入的发布器写结果主题；发布器抛异常时记 WARN/ERROR 但不向上抛出。"""
        # 发布参数固定为配置的结果主题、QoS 与消息过期秒数；retain 由发布器固定为 False。
        try:
            self.publisher(self.cfg.res_topic, result_payload, self.cfg.qos, self.cfg.msg_ttl)
        except Exception as exc:
            emit_log("ERROR", "result.publish_failed", EXIT_NET, "result publish failed",
                     err=f"E_NET: {type(exc).__name__}", task_id=task_id,
                     bytes_=len(result_payload), remote_addr=self.remote_addr)
            return
        # 发布入队成功（QoS 1 的 PUBACK 可能稍后到达）时记录日志，不写结果正文。
        emit_log("INFO", "result.published", 0,
                 f"result published qos={self.cfg.qos} retain=0 ttl={self.cfg.msg_ttl}",
                 task_id=task_id, bytes_=len(result_payload), remote_addr=self.remote_addr)
```
条件：见卡头前提；本段只做内存解析、缓存与调用发布器，不直接访问套接字；结果载荷中 `data` 仅来自 `ping`/`echo`，拒绝结果只含短码与说明；发布失败不使进程退出，重复投递由缓存补发。
检测/噪声：本段经 `emit_log` 产生 `task.*` 与 `result.published`/`result.publish_failed` 自产日志；在 `--run` 中每次新任务对应一次向 `<NS>/<IMPLANT_ID>/res` 的 `PUBLISH`（QoS `<QOS>`、`retain=False`、带 `MessageExpiryInterval`），重复任务对应重复发布但不重复执行。

### 9. Mosquitto 配置与 ACL 渲染、写出及前台校验

本段实现 `render_acl`、`render_mosquitto_conf`、`_write_text`、`emit_broker_config` 与 `check_broker_config`：渲染包含 `listener <MQTT_PORT> <MQTT_HOST>`、`cafile`、`certfile`、`keyfile`、`require_certificate true`、`allow_anonymous false`、`use_identity_as_username true`、`tls_version tlsv1.2`、`acl_file`、`log_dest stderr`、`log_type all` 的配置与两条 `pattern` ACL；`--emit-config` 以 UTF-8 写出 `mosquitto.conf` 与 `acl`；`--check-broker` 运行 `mosquitto -c <CONF> -v` 约 2 秒后终止，借启动状态判断配置是否可用。

```python
# mqtt_topic_channel.py 第 9/15 段：Mosquitto 配置与 ACL 渲染、写出及前台校验
def render_acl(cfg: ChannelConfig) -> str:
    """渲染 Mosquitto acl_file 文本；输入配置，返回含两条 pattern 规则的字符串。"""
    # 行首 # 为 ACL 注释（acl_parse.c 跳过），解释 %c 与读写方向；随后输出两条模式规则。
    lines = [
        "# generated by mqtt_topic_channel.py --emit-config",
        "# %c = MQTT client identifier; read = broker->client, write = client->broker.",
    ]
    lines.extend(acl_lines(cfg))
    return "\n".join(lines) + "\n"


def render_mosquitto_conf(cfg: ChannelConfig, acl_path: str) -> str:
    """渲染 Mosquitto 2.x 配置；输入配置与 ACL 路径，返回完整配置文件文本。

    失败分支：任一生成路径含空白字符时抛 CardError(1, "E_ARG")，因为 mosquitto.conf 按空白分词。
    """
    # 四个写入配置的路径必须无空白；否则 mosquitto 会把路径截断成多段参数。
    for label, path in (("ca_pem", cfg.ca_pem), ("broker_cert", cfg.broker_cert),
                        ("broker_key", cfg.broker_key), ("acl_path", acl_path)):
        if any(ch.isspace() for ch in path):
            raise CardError(EXIT_ARG, "E_ARG", f"{label} must not contain whitespace")
    # 逐行列出监听、mTLS、匿名关闭、证书 CN 作用户名、TLS 下限、ACL 与日志设置。
    lines = [
        "# generated by mqtt_topic_channel.py --emit-config",
        "per_listener_settings false",
        "allow_anonymous false",
        "persistence false",
        f"listener {cfg.mqtt_port} {cfg.mqtt_host}",
        f"cafile {cfg.ca_pem}",
        f"certfile {cfg.broker_cert}",
        f"keyfile {cfg.broker_key}",
        "require_certificate true",
        "use_identity_as_username true",
        "tls_version tlsv1.2",
        f"acl_file {acl_path}",
        "log_dest stderr",
        "log_type all",
        "connection_messages true",
    ]
    # 以 LF 结尾；rsplit 只去掉末尾单个换行，保留配置内换行结构。
    return "\n".join(lines) + "\n"


def _write_text(path: str, text: str) -> None:
    """以 UTF-8 无 BOM、LF 写文件；输入路径与文本，失败按权限/其他 I/O 抛 CardError。"""
    try:
        # newline="\n" 保证跨平台生成 LF 行尾；写入失败时由异常映射到 D02 分类。
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"write denied: {os.path.basename(path)}") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"write failed: {type(exc).__name__}") from exc


def emit_broker_config(cfg: ChannelConfig, out_dir: str) -> tuple[str, str]:
    """写出 mosquitto.conf 与 acl；输入配置与输出目录，返回 (conf_path, acl_path)。

    失败分支：目录或文件创建被拒 E_PERM(4)，其他 OSError E_INTERNAL(2)，路径含空白或非法 E_ARG(1)。
    """
    # 输出目录必须非空且无空白，避免生成的 acl_file 路径在 mosquitto.conf 中被分词截断。
    if not out_dir or any(ch.isspace() for ch in out_dir):
        raise CardError(EXIT_ARG, "E_ARG", "out_dir must be non-empty without whitespace")
    try:
        # exist_ok=True 允许复用空目录；权限不足与其他 I/O 错误分别归类。
        os.makedirs(out_dir, exist_ok=True)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "cannot create output directory") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"cannot create output dir: {type(exc).__name__}") from exc
    # 组装同目录下的 mosquitto.conf 与 acl 路径；目录分隔符使用当前平台的 os.path.join。
    conf_path = os.path.join(out_dir, "mosquitto.conf")
    acl_path = os.path.join(out_dir, "acl")
    # 先渲染再写文件：渲染失败（如 whitespace 路径）不会留下半套配置。
    acl_text = render_acl(cfg)
    conf_text = render_mosquitto_conf(cfg, acl_path)
    _write_text(acl_path, acl_text)
    _write_text(conf_path, conf_text)
    # 日志只记文件数量与字节数，不打印私钥内容；stdout 给出可复制的校验命令。
    emit_log("INFO", "broker.config_written", 0,
             f"mosquitto.conf and acl written files=2 acl_lines=2",
             bytes_=len(conf_text.encode("utf-8")) + len(acl_text.encode("utf-8")))
    print(f"mosquitto.conf: {conf_path}")
    print(f"acl: {acl_path}")
    print(f"validate: mosquitto -c {conf_path} -v")
    return conf_path, acl_path


def check_broker_config(conf_path: str, timeout: float = 2.0) -> dict[str, Any]:
    """运行 mosquitto -c <conf> -v 短暂校验配置；返回启动摘要，配置错误/缺少二进制抛 CardError。

    判定：进程在 timeout 内退出视为配置或监听失败，归 E_VERIFY(3) 并带最后一行日志；
    进程仍在运行说明已进入前台监听，随后终止进程并归成功。
    """
    # 配置文件必须存在且为普通文件，否则按参数错误退出 1。
    if not conf_path or not os.path.isfile(conf_path):
        raise CardError(EXIT_ARG, "E_ARG", "broker config file not found")
    # 仅调用系统 PATH 中的 mosquitto；不拼接 shell，避免命令注入。
    command = ["mosquitto", "-c", conf_path, "-v"]
    started = time.monotonic()
    try:
        # subprocess 以文本方式捕获 stdout/stderr，便于把错误行带入诊断。
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "mosquitto binary not found") from exc
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "mosquitto execution denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"mosquitto exec failed: {type(exc).__name__}") from exc
    try:
        # 若进程在 timeout 内结束，说明配置解析或端口绑定失败；取最后一行作为原因。
        stdout, stderr = proc.communicate(timeout=timeout)
        lines = [ln.strip() for ln in (stderr or stdout or "").splitlines() if ln.strip()]
        snippet = clean_text(lines[-1] if lines else "no output", 200)
        emit_log("ERROR", "broker.check", EXIT_VERIFY,
                 f"mosquitto exited before timeout rc={proc.returncode}",
                 err=f"E_VERIFY: {snippet}", duration_ms=int((time.monotonic() - started) * 1000))
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"mosquitto config check failed: {snippet}")
    except subprocess.TimeoutExpired:
        # 仍在运行是预期结果：先 terminate，再在有限时间内回收；超时则 kill 防残留。
        proc.terminate()
        try:
            stdout, stderr = proc.communicate(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate(timeout=2.0)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        emit_log("INFO", "broker.check", 0,
                 "mosquitto started in foreground; terminated after check",
                 duration_ms=elapsed_ms)
        # 返回截断后的前 1 KiB 文本，调用方只打印行数摘要，不把密钥路径逐行回显。
        return {"seconds": round(elapsed_ms / 1000.0, 2),
                "stdout": clean_text(stdout or "", 1024),
                "stderr": clean_text(stderr or "", 1024)}
```
条件：见卡头前提；本段另需 `mosquitto` 2.x 在 `PATH` 中、目标 `<MQTT_PORT>` 未被其他进程占用、生成配置引用的证书/私钥路径可被当前工作目录下的 Mosquitto 进程读取；`--check-broker` 只做短暂前台校验，不代替完整起服与客户端联调。
检测/噪声：`--emit-config` 在输出目录创建 `mosquitto.conf` 与 `acl` 两个文本文件（Windows 可能产生 Sysmon 11 文件创建记录）；`--check-broker` 启动并终止一个 `mosquitto` 进程，可能短暂监听 `<MQTT_PORT>`，正常结束时无残留监听。

### 10. 自检用内存 Broker、假时钟与属性/消息替身

本段实现 `--selftest` 使用的内存 Broker 与基础替身对象：`InMemoryBroker` 复现 Mosquitto 文件 ACL 的写拒绝（`Denied PUBLISH` 对应记录）与分发时的读过滤、保留消息保存与 QoS 1 重投（`dup=True`）；`FakeClock` 提供不阻塞的单调时钟与延迟记录；`FakeProperties`/`FakeMessage`/`FakeSubscribeOptions`/`FakePublishInfo`/`FakeConnectFlags` 与 `BrokerMessage` 保留自检要断言的字段，不导入 `paho-mqtt`、不打开套接字。

```python
# mqtt_topic_channel.py 第 10/15 段：自检用内存 Broker、假时钟与属性/消息替身
@dataclasses.dataclass
class BrokerMessage:
    """内存 Broker 队列中的一条 PUBLISH；qos=1 且 dup=True 表示 QoS 1 重传。"""

    topic: str
    payload: bytes
    qos: int = 1
    retain: bool = False
    dup: bool = False


class InMemoryBroker:
    """--selftest 用内存 Broker：复现 ACL 写拒绝、订阅分发读过滤、保留消息与 QoS 1 重投。"""

    def __init__(self, cfg: ChannelConfig) -> None:
        # 复用第 6 段的 ACL 模式与判定，保证自检与生成 ACL 文本同源。
        self.patterns = acl_patterns(cfg)
        self.subscriptions: dict[str, list[tuple[str, int]]] = {}
        self.inbox: dict[str, list[BrokerMessage]] = {}
        self.last_delivered: dict[str, BrokerMessage] = {}
        self.retained: dict[str, BrokerMessage] = {}
        self.denied_publishes: list[tuple[str, str]] = []

    def subscribe(self, client_id: str, topic_filter: str, qos: int = 1) -> tuple[int, int]:
        """记录订阅并返回 (result=0, granted_qos)；与 acl-file 插件一致，订阅请求本身放行。"""
        # 不在订阅时按 READ 过滤；分发阶段再检查 acl_allows(..., "read")（subs.c）。
        granted = min(max(int(qos), 0), 2)
        self.subscriptions.setdefault(client_id, []).append((topic_filter, granted))
        return 0, granted

    def _deliver(self, topic: str, payload: bytes, qos: int, retain: bool) -> int:
        """按订阅表与 READ ACL 分发消息；无读权限的客户端不投递，返回投递次数。"""
        delivered = 0
        for client_id, subs in self.subscriptions.items():
            # Mosquitto 在分发前检查 MOSQ_ACL_READ；ACL 拒绝只影响投递、不影响订阅记录。
            if not acl_allows(self.patterns, client_id, topic, "read"):
                continue
            for topic_filter, sub_qos in subs:
                if not topic_matches(topic_filter, topic):
                    continue
                # 生效 QoS 取发布与订阅的较小值；同一客户端只投一次（简化重叠订阅）。
                message = BrokerMessage(topic, payload, min(qos, sub_qos), retain, False)
                self.inbox.setdefault(client_id, []).append(message)
                delivered += 1
                break
        return delivered

    def inject(self, topic: str, payload: bytes, qos: int = 1, retain: bool = False) -> int:
        """测试操作端注入任务（不受本客户端 ACL 限制），保存保留消息并分发给订阅者。"""
        # inject 改在 Broker 侧，绕开本客户端仅有的读 cmd/写 res 两条 pattern。
        if retain:
            self.retained[topic] = BrokerMessage(topic, payload, qos, True, False)
        return self._deliver(topic, payload, qos, retain)

    def publish(self, client_id: str, topic: str, payload: bytes, qos: int = 0,
                retain: bool = False) -> bool:
        """客户端发布：先检查 WRITE ACL；被拒记录 denied_publishes 并返回 False。"""
        # 无写权限对应 Broker 的 Denied PUBLISH 日志路径，不进入分发。
        if not acl_allows(self.patterns, client_id, topic, "write"):
            self.denied_publishes.append((client_id, topic))
            return False
        if retain:
            self.retained[topic] = BrokerMessage(topic, payload, qos, True, False)
        self._deliver(topic, payload, qos, retain)
        return True

    def poll(self, client_id: str) -> BrokerMessage | None:
        """取出该客户端收件箱队首消息并记为最近投递；空队列返回 None。"""
        queue = self.inbox.get(client_id) or []
        if not queue:
            return None
        message = queue.pop(0)
        self.last_delivered[client_id] = message
        return message

    def redeliver(self, client_id: str, count: int = 1) -> int:
        """模拟 PUBACK 丢失：把最近投递的 QoS 1 消息置 dup=True 后重新入队。"""
        base = self.last_delivered.get(client_id)
        if base is None or base.qos == 0:
            return 0
        # Broker 重传时置 DUP=1（database.c），客户端应按任务 ID 去重后重发缓存结果。
        queue = self.inbox.setdefault(client_id, [])
        for _ in range(max(1, count)):
            queue.append(dataclasses.replace(base, dup=True))
        return max(1, count)


class FakeClock:
    """自检用单调时钟：FakeClient.loop 推进时间，sleep 记录请求延迟并推进时间。"""

    def __init__(self, start: float = 0.0, loop_advance: float = 0.1) -> None:
        self.now = float(start)
        self.loop_advance = float(loop_advance)
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        """返回当前假时间，供 run_channel 计算截止点。"""
        return self.now

    def sleep(self, seconds: float) -> None:
        """记录请求的睡眠秒数并推进假时间，不真正阻塞。"""
        value = float(seconds)
        self.sleeps.append(value)
        self.now += value


@dataclasses.dataclass
class FakeSubscribeOptions:
    """SubscribeOptions 替身，保留自检断言的四个字段。"""

    qos: int = 1
    noLocal: bool = False
    retainAsPublished: bool = False
    retainHandling: int = 2


@dataclasses.dataclass
class FakeProperties:
    """MQTT 5 属性替身，用于 CONNECT/PUBLISH/DISCONNECT 与 UserProperty 断言。"""

    SessionExpiryInterval: int | None = None
    MessageExpiryInterval: int | None = None
    ContentType: str | None = None
    UserProperty: list[tuple[str, str]] | None = None


@dataclasses.dataclass
class FakePublishInfo:
    """paho MQTTMessageInfo 替身，仅保留 rc。"""

    rc: int = 0


@dataclasses.dataclass
class FakeConnectFlags:
    """on_connect 的 ConnectFlags 替身。"""

    session_present: bool = False


@dataclasses.dataclass
class FakeMessage:
    """paho MQTTMessage 替身；dup=True 对应 QoS 1 重投。"""

    topic: str
    payload: bytes
    qos: int = 1
    retain: bool = False
    dup: bool = False
    mid: int = 1
```

条件：见卡头前提；本段全部为内存对象，不打开套接字、不读写磁盘、不导入 `paho-mqtt`；`InMemoryBroker` 只模拟本卡两条 ACL 与简化 QoS 1 重投，不替代 Mosquitto 的持久化、保留过期与主题别名等实现。
检测/噪声：无独立系统行为，仅在 `--selftest` 中随断言与回调触发；对象创建与发布只改内存列表，不产生真实网络连接、证书读取或文件写入。

### 11. paho 客户端替身、paho-mqtt 2.x 延迟导入与原因码分类

本段实现自检客户端与 paho 接入的基础件：`FakeClient` 以与 paho 2.x `CallbackAPIVersion.VERSION2` 相同的回调签名记录 `tls_set`、`connect`、`subscribe`、`publish`、`disconnect` 调用，并按脚本分阶段触发 CONNACK、SUBACK、消息与非预期断线；`require_paho` 延迟导入 `paho-mqtt` 2.x 并核对主版本；`reason_value`、`classify_connack`、`classify_suback` 把原因码映射为可重试性、D02 退出码与短码；`RuntimeState`、`ClientBundle`、`AttemptOutcome` 承载一次连接尝试的状态、属性与结果，供第 12–13 段回调与主循环使用。

```python
# mqtt_topic_channel.py 第 11/15 段：paho 客户端替身、paho-mqtt 2.x 延迟导入与原因码分类
class FakeClient:
    """paho 2.x Client 替身：记录调用并用行为脚本分阶段触发 VERSION2 回调。"""

    def __init__(self, clock: FakeClock, behavior: dict[str, Any]) -> None:
        self.clock = clock
        self.behavior = behavior
        # 回调由自检工厂用 make_callbacks 绑定，与真实 paho 走同一套回调实现。
        self.on_connect: Any = None
        self.on_message: Any = None
        self.on_disconnect: Any = None
        self.on_subscribe: Any = None
        self.on_publish: Any = None
        self.tls_args: dict[str, Any] = {}
        self.tls_insecure: bool | None = None
        self.connect_args: dict[str, Any] = {}
        self.subscribe_calls: list[tuple[str, Any]] = []
        self.published: list[tuple[str, bytes, int, bool, Any]] = []
        self.disconnect_args: dict[str, Any] | None = None
        self.disconnect_count = 0
        self.loop_calls = 0
        # stage 0=待 CONNACK，1=待 SUBACK，2=投递消息，99=已断开不再触发回调。
        self._stage = 0
        self._messages = list(behavior.get("messages", []))
        self._dropped = False

    def tls_set(self, **kwargs: Any) -> None:
        """记录 tls_set 关键字参数；行为脚本可给 tls_error 触发 E_VERIFY 映射。"""
        error = self.behavior.get("tls_error")
        if error is not None:
            raise error
        self.tls_args = dict(kwargs)

    def tls_insecure_set(self, value: bool) -> None:
        """记录 tls_insecure_set；自检断言必须为 False 且未跳过主机名校验。"""
        self.tls_insecure = bool(value)

    def connect(self, host: str, port: int, keepalive: int = 60, clean_start: bool = True,
                properties: Any = None) -> None:
        """记录 connect 参数；脚本 connect_error 用于模拟 TCP 拒绝或超时。"""
        error = self.behavior.get("connect_error")
        if error is not None:
            raise error
        self.connect_args = {"host": host, "port": port, "keepalive": keepalive,
                             "clean_start": clean_start, "properties": properties}

    def subscribe(self, topic: str, qos: int = 0, options: Any = None) -> tuple[int, int]:
        """记录订阅参数；按 paho 语义禁止同时传 qos 与 options，返回 (result, mid)。"""
        # 与 paho 相同：同时给出非 0 qos 与 options 会抛 ValueError。
        if options is not None and qos != 0:
            raise ValueError("qos must not be given with options")
        self.subscribe_calls.append((topic, options))
        return 0, len(self.subscribe_calls)

    def publish(self, topic: str, payload: bytes = b"", qos: int = 0, retain: bool = False,
                properties: Any = None) -> FakePublishInfo:
        """记录发布参数并返回 rc；脚本 publish_rc 非 0 时模拟发布失败。"""
        self.published.append((topic, payload, qos, retain, properties))
        return FakePublishInfo(int(self.behavior.get("publish_rc", 0)))

    def disconnect(self, reasoncode: Any = None, properties: Any = None) -> None:
        """记录 DISCONNECT 原因码与属性，并把客户端置为终态。"""
        self.disconnect_args = {"reasoncode": reasoncode, "properties": properties}
        self.disconnect_count += 1
        self._stage = 99

    def _fire_connect(self) -> None:
        """首次 loop 触发 on_connect：使用脚本 connack_rc、connack_props 与 session_present。"""
        rc = int(self.behavior.get("connack_rc", 0))
        props = self.behavior.get("connack_props")
        flags = FakeConnectFlags(bool(self.behavior.get("session_present", False)))
        if self.on_connect is not None:
            self.on_connect(self, None, flags, rc, props)

    def _fire_subscribe(self) -> None:
        """第二次 loop 触发 on_subscribe（若已发起订阅）：使用脚本 suback_rcs。"""
        if not self.subscribe_calls or self.on_subscribe is None:
            return
        rcs = list(self.behavior.get("suback_rcs", [1]))
        self.on_subscribe(self, None, 1, rcs, None)

    def loop(self, timeout: float = 0.1) -> None:
        """推进假时钟并分阶段触发回调；消息耗尽后可按脚本触发非预期断线。"""
        self.loop_calls += 1
        self.clock.now += float(self.behavior.get("advance_per_loop", self.clock.loop_advance))
        # 已断开（含 close_bundle 优雅关闭后的刷新 loop）不再触发任何回调。
        if self._stage == 99:
            return
        if self._stage == 0:
            self._fire_connect()
            self._stage = 1
            return
        if self._stage == 1:
            self._fire_subscribe()
            self._stage = 2
            return
        # stage 2：每轮投递一条消息；耗尽后一次性触发带脚本原因码与属性的断线回调。
        if self._messages:
            message = self._messages.pop(0)
            if self.on_message is not None:
                self.on_message(self, None, message)
            return
        if self.behavior.get("drop_after_messages") and not self._dropped:
            self._dropped = True
            if self.on_disconnect is not None:
                self.on_disconnect(self, None, None, int(self.behavior.get("drop_rc", 0x8E)),
                                   self.behavior.get("drop_props"))


def require_paho() -> dict[str, Any]:
    """延迟导入 paho-mqtt 2.x；缺失抛 E_VERIFY(3)，主版本非 2 抛 E_VERSION(3)。"""
    try:
        # 仅 --run 需要 paho；--selftest 与其它模式不导入，保持纯标准库可运行。
        import paho.mqtt as paho_mqtt
        import paho.mqtt.client as mqtt
        from paho.mqtt.enums import CallbackAPIVersion
        from paho.mqtt.packettypes import PacketTypes
        from paho.mqtt.properties import Properties
        from paho.mqtt.subscribeoptions import SubscribeOptions
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        "paho-mqtt 2.x is required; install 'paho-mqtt>=2.0,<3'") from exc
    # 主版本必须为 2；paho 1.x 缺上列符号会先 ImportError，版本串缺失按已导入 2.x 接受。
    version = str(getattr(paho_mqtt, "__version__", "") or getattr(mqtt, "__version__", ""))
    if version and version.split(".", 1)[0] != "2":
        raise CardError(EXIT_VERIFY, "E_VERSION", f"paho-mqtt 2.x required, found {version}")
    return {"mqtt": mqtt, "CallbackAPIVersion": CallbackAPIVersion,
            "PacketTypes": PacketTypes, "Properties": Properties,
            "SubscribeOptions": SubscribeOptions}


def reason_value(reason_code: Any) -> int:
    """把 paho ReasonCode 或整数原因码转成整数；无法转换返回 0x80（失败兜底）。"""
    # paho 2.x 的 ReasonCode 带 .value；FakeClient 可直接传 int，两种都兼容。
    raw = getattr(reason_code, "value", reason_code)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0x80


def classify_connack(value: int) -> dict[str, Any]:
    """按 MQTT 5 CONNACK 原因码分类：返回是否可重试、退出码、短码与说明。"""
    # 鉴权类拒绝立即退出 4；服务器不可用/忙/迁移/限流计入重试；其余归 E_VERIFY(3)。
    if value in (0x86, 0x87, 0x8A):
        return {"retry": False, "code": EXIT_PERM, "short": "E_AUTH",
                "detail": f"CONNACK rejected rc=0x{value:02x} (not authorized)"}
    if value in (0x88, 0x89, 0x9C, 0x9D, 0x9F):
        short = "E_RATE_LIMIT" if value == 0x9F else "E_NET"
        return {"retry": True, "code": EXIT_NET, "short": short,
                "detail": f"CONNACK retryable rc=0x{value:02x}"}
    return {"retry": False, "code": EXIT_VERIFY, "short": "E_VERIFY",
            "detail": f"CONNACK rejected rc=0x{value:02x}"}


def classify_suback(values: list[int]) -> tuple[bool, str]:
    """检查 SUBACK 原因码列表；全部 <0x80 返回 (True, "E_OK")，否则给出拒绝短码。"""
    # 0x86/0x87 视为鉴权授权失败（E_AUTH），其余 >=0x80 视为权限/订阅失败（E_PERM）。
    for value in values:
        if value >= 0x80:
            return False, "E_AUTH" if value in (0x86, 0x87) else "E_PERM"
    return True, "E_OK"


class RuntimeState:
    """单次连接尝试的运行时状态：回调写入、run_channel 轮询读取，不跨尝试复用。"""

    def __init__(self) -> None:
        # CONNACK/SUBACK 与断线信息由回调写入；fatal 非空表示需要退出而非重试。
        self.connack_value: int | None = None
        self.connack_retry_after: float | None = None
        self.subscribed_mid: int | None = None
        self.fatal: CardError | None = None
        self.unexpected_disconnect = False
        self.disconnect_value: int | None = None
        self.disconnect_retry_after: float | None = None
        self.manual = False


@dataclasses.dataclass
class ClientBundle:
    """一次连接尝试的客户端与属性构造器；真实 paho 与 FakeClient 共用同一包装。"""

    client: Any
    connect_properties: Any = None
    disconnect_properties: Any = None
    publish_properties: Callable[[int], Any] | None = None


@dataclasses.dataclass
class AttemptOutcome:
    """单次建连结果：result=connected/retry/fatal，含 Retry-After 提示、致命错误与重试短码。"""

    result: str
    retry_after: float | None = None
    fatal: CardError | None = None
    short: str = "E_NET"
    detail: str = ""
```
条件：见卡头前提；`FakeClient` 与分类/状态类型为纯内存对象；`require_paho` 仅在 `--run` 由 `run_channel` 调用，`--selftest` 不触发导入；CONNACK/SUBACK 分类遵循卡内退出码表（鉴权拒绝 4、可重试 2、其他拒绝 3），`Retry-After` 仅来自受控 Broker 的 `User Property`。
检测/噪声：`FakeClient` 的 `tls_set`/`connect`/`publish` 等只记录内存调用，不产生网络或磁盘事件；`require_paho` 仅在 `--run` 失败时映射 `E_VERIFY`/`E_VERSION`，本身不发起网络连接。

### 12. paho-mqtt 2.x 回调与客户端工厂

本段实现 `make_callbacks` 与 `paho_client_factory`：`make_callbacks` 用 `CallbackAPIVersion.VERSION2` 签名构造 `on_connect`、`on_subscribe`、`on_message`、`on_publish`、`on_disconnect` 五个回调，`on_connect` 记录 CONNACK 并以 `SubscribeOptions(qos=1, retainHandling=2)` 订阅 `<NS>/<IMPLANT_ID>/cmd`，`on_message` 忽略 `retain=true` 与意外主题后把载荷交给 `ChannelEngine`，`on_disconnect` 记录非预期断线原因码与 `Retry-After` 提示；`paho_client_factory` 创建 `Client(CallbackAPIVersion.VERSION2, client_id=<IMPLANT_ID>, protocol=MQTTv5)`，设置 `tls_set(ca_certs, certfile, keyfile, cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)` 与 `tls_insecure_set(False)`，构造 `CONNECT`（`SessionExpiryInterval=<SESSION_TTL>`）、`DISCONNECT`（`SessionExpiryInterval=0`）与每条 `PUBLISH`（`MessageExpiryInterval=<MSG_TTL>`、`ContentType=application/json`）的 `Properties` 对象，并绑定五个回调。自检用假工厂复用同一 `make_callbacks`，仅替换客户端与属性实例。

```python
# mqtt_topic_channel.py 第 12/15 段：paho-mqtt 2.x 回调与客户端工厂
def make_callbacks(cfg: ChannelConfig, engine: ChannelEngine, state: RuntimeState,
                   subscribe_options: Any) -> dict[str, Callable[..., None]]:
    """构造 paho 2.x VERSION2 回调；回调只更新 state 与调用 engine，禁止阻塞同线程 loop。"""

    def on_connect(client: Any, userdata: Any, flags: Any, reason_code: Any,
                   properties: Any) -> None:
        # 记录 CONNACK 原因码与 Retry-After 提示；run_channel 据此决定重试或退出。
        value = reason_value(reason_code)
        state.connack_value = value
        state.connack_retry_after = parse_retry_after(properties)
        if value != 0:
            return
        # 记录 session_present 并重订阅命令主题；options 已含 qos=1，不能另传 qos 实参。
        session_present = int(bool(getattr(flags, "session_present", 0)))
        emit_log("INFO", "connect.ok", 0,
                 f"CONNACK ok session_present={session_present} keepalive={KEEPALIVE_SEC}",
                 remote_addr=cfg.remote_addr)
        try:
            result, mid = client.subscribe(cfg.cmd_topic, options=subscribe_options)
        except Exception as exc:
            state.fatal = CardError(EXIT_NET, "E_NET",
                                    f"subscribe request failed: {type(exc).__name__}")
            emit_log("ERROR", "subscribe.failed", EXIT_NET, "subscribe request failed",
                     err=f"E_NET: {type(exc).__name__}", remote_addr=cfg.remote_addr)
            return
        if result != 0:
            state.fatal = CardError(EXIT_NET, "E_NET", f"subscribe request rc={result}")
            emit_log("ERROR", "subscribe.failed", EXIT_NET, f"subscribe request rc={result}",
                     err="E_NET: subscribe request rejected", remote_addr=cfg.remote_addr)
            return
        state.subscribed_mid = int(mid)
        emit_log("DEBUG", "subscribe.requested", 0,
                 f"mid={mid} topic={cfg.cmd_topic} qos=1 retain_handling=2",
                 remote_addr=cfg.remote_addr)

    def on_subscribe(client: Any, userdata: Any, mid: Any, reason_code_list: Any,
                     properties: Any) -> None:
        # SUBACK 任一项 >=0x80 即订阅被拒：置 fatal 让 run_channel 以 4 退出。
        values = [reason_value(item) for item in (reason_code_list or [])]
        ok, short = classify_suback(values)
        if not ok:
            state.fatal = CardError(EXIT_PERM, short,
                                    f"SUBACK rejected codes={[hex(v) for v in values]}")
            emit_log("ERROR", "subscribe.denied", EXIT_PERM,
                     f"SUBACK rejected topic={cfg.cmd_topic}",
                     err=f"{short}: subscription not authorized", remote_addr=cfg.remote_addr)
            return
        emit_log("INFO", "subscribe.ok", 0,
                 f"SUBACK granted_qos={values} topic={cfg.cmd_topic}",
                 remote_addr=cfg.remote_addr)

    def on_message(client: Any, userdata: Any, message: Any) -> None:
        # 保留消息与意外主题不进入任务解析；命令主题固定为非 retained。
        topic = str(getattr(message, "topic", ""))
        payload = getattr(message, "payload", b"") or b""
        if bool(getattr(message, "retain", False)):
            emit_log("WARN", "task.retained", 0, f"retained cmd ignored topic={topic}",
                     bytes_=len(payload), remote_addr=cfg.remote_addr)
            return
        if topic != cfg.cmd_topic:
            emit_log("WARN", "task.rejected", EXIT_ARG, "unexpected topic ignored",
                     err="E_ARG: unexpected topic", bytes_=len(payload),
                     remote_addr=cfg.remote_addr)
            return
        # 业务交给 ChannelEngine；发布只检查入队 rc，禁止在回调中 wait_for_publish。
        engine.handle_payload(payload)

    def on_publish(client: Any, userdata: Any, mid: Any, reason_code: Any,
                   properties: Any) -> None:
        # QoS 1 PUBACK/PUBCOMP 到达只记 DEBUG，避免高频日志噪音；记录原因码便于核对。
        emit_log("DEBUG", "result.ack", 0,
                 f"publish ack mid={mid} rc=0x{reason_value(reason_code):02x}",
                 remote_addr=cfg.remote_addr)

    def on_disconnect(client: Any, userdata: Any, disconnect_flags: Any, reason_code: Any,
                      properties: Any) -> None:
        # 主动优雅断开时不置位；非预期断线记录原因码与 Retry-After 供重连调度。
        if state.manual:
            return
        state.unexpected_disconnect = True
        state.disconnect_value = reason_value(reason_code)
        state.disconnect_retry_after = parse_retry_after(properties)

    # 回调按 paho 2.x VERSION2 参数顺序注册；返回字典便于真实客户端与 FakeClient 共用绑定。
    return {"on_connect": on_connect, "on_subscribe": on_subscribe,
            "on_message": on_message, "on_publish": on_publish,
            "on_disconnect": on_disconnect}


def paho_client_factory(paho: dict[str, Any], cfg: ChannelConfig, engine: ChannelEngine,
                        state: RuntimeState) -> ClientBundle:
    """创建 paho 2.x 客户端：mTLS、MQTT 5 会话属性、VERSION2 回调与发布属性构造器。"""
    mqtt = paho["mqtt"]
    # Client：CallbackAPIVersion.VERSION2 + client_id=<IMPLANT_ID> + MQTTv5；不传 clean_session。
    client = mqtt.Client(paho["CallbackAPIVersion"].VERSION2, client_id=cfg.implant_id,
                         protocol=mqtt.MQTTv5)
    try:
        # 固定 CERT_REQUIRED 与 TLS 1.2（清单行要求）；不提供跳过校验或明文回退。
        client.tls_set(ca_certs=cfg.ca_pem, certfile=cfg.client_cert, keyfile=cfg.client_key,
                       cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)
        client.tls_insecure_set(False)
    except (ValueError, ssl.SSLError, OSError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"tls_set failed: {type(exc).__name__}") from exc
    # CONNECT 带 SessionExpiryInterval=<SESSION_TTL>；正常 DISCONNECT 置 0 立即清理会话。
    connect_props = paho["Properties"](paho["PacketTypes"].CONNECT)
    connect_props.SessionExpiryInterval = cfg.session_ttl
    disconnect_props = paho["Properties"](paho["PacketTypes"].DISCONNECT)
    disconnect_props.SessionExpiryInterval = 0

    def publish_properties(msg_ttl: int) -> Any:
        # 每条结果 PUBLISH 新建属性对象，带 MessageExpiryInterval 与 ContentType。
        props = paho["Properties"](paho["PacketTypes"].PUBLISH)
        props.MessageExpiryInterval = msg_ttl
        props.ContentType = "application/json"
        return props

    # 订阅固定 QoS 1、retainHandling=2（订阅时不发保留消息）；paho 2.x 不可再传 qos 实参。
    sub_options = paho["SubscribeOptions"](qos=1, noLocal=False, retainAsPublished=False,
                                           retainHandling=2)
    # 绑定 VERSION2 回调；on_publish 用于 DEBUG 记录结果确认，不阻塞发布调用。
    for name, callback in make_callbacks(cfg, engine, state, sub_options).items():
        setattr(client, name, callback)
    return ClientBundle(client=client, connect_properties=connect_props,
                        disconnect_properties=disconnect_props,
                        publish_properties=publish_properties)
```
条件：见卡头前提；真实路径另需 `paho-mqtt` 2.x、可读的 `<CA_PEM>`/`<CLIENT_CERT>`/`<CLIENT_KEY>` 与证书 SAN 匹配 `<MQTT_HOST>`；回调在调用 `client.loop()` 的同线程执行，连接/发布不跨线程；自检路径注入 `FakeClient` 时不调用本段的 `paho_client_factory`，但复用 `make_callbacks`。
检测/噪声：回调本身不产生额外网络流量；每次连接在 Broker 侧对应 `New connection from`、`New client connected ... (p5, ...)` 与 `Client ... negotiated TLSv1.2 cipher ...`，订阅成功对应 `MOSQ_LOG_SUBSCRIBE` 的 `<clientid> 1 <NS>/<IMPLANT_ID>/cmd`（需 `log_type subscribe`/`all`），QoS 1 结果对应 `PUBLISH` 与 PUBACK；`result.ack` 只在 `DEBUG` 级别输出。

### 13. 证书预检、连接尝试、单线程会话与重连等待辅助

本段实现 `run_channel` 使用的六个辅助函数：`check_cert_paths` 在建连前确认 `<CA_PEM>`、`<CLIENT_CERT>`、`<CLIENT_KEY>` 存在（缺失 `E_NOT_FOUND`/退出 1）且可读（`E_PERM`/退出 4）；`wait_connack` 以 `CONNACK_TIMEOUT_SEC`（15 秒）为本地上限轮询 `client.loop(0.1)`，把结果归为 `ok`/`rejected`/`timeout`/`error`/`fatal`；`connect_once` 执行一次 `connect(host, port, keepalive=30, clean_start=False, properties=...)` 并按异常类型与原因码返回 `AttemptOutcome`（TLS/参数错误 fatal、TCP 拒绝/超时/服务器忙可重试、鉴权拒绝 fatal 4、CONNACK 超时 `E_TIMEOUT`、服务器繁忙/限流保留 `Retry-After`）；`run_session` 在已连接后以 `loop(0.5)` 单线程轮询至到点、回调致命错误或非预期断线；`wait_reconnect` 在 `--max-seconds` 截止时间前等待退避或 `Retry-After` 提示；`close_bundle` 优雅关闭时发送带 `SessionExpiryInterval=0` 的 `DISCONNECT` 并刷新一次 `loop`，非优雅路径直接 `disconnect()` 且吞掉异常。

```python
# mqtt_topic_channel.py 第 13/15 段：证书预检、连接尝试、单线程会话与重连等待辅助
def check_cert_paths(cfg: ChannelConfig) -> None:
    """--run 前确认 CA、客户端证书与私钥存在且可读；缺失 E_ARG(1)，不可读 E_PERM(4)。"""
    # 只检查路径与读权限，不读取或记录证书/私钥内容；--selftest 与假工厂不调用本函数。
    for label, path in (("ca_pem", cfg.ca_pem), ("client_cert", cfg.client_cert),
                        ("client_key", cfg.client_key)):
        if not os.path.isfile(path):
            raise CardError(EXIT_ARG, "E_ARG", f"{label} not found")
        if not os.access(path, os.R_OK):
            raise CardError(EXIT_PERM, "E_PERM", f"{label} not readable")


def close_bundle(bundle: ClientBundle, state: RuntimeState, graceful: bool) -> None:
    """关闭客户端；graceful=True 发送带 SessionExpiryInterval=0 的 DISCONNECT，异常一律吞掉。"""
    # 优雅退出前置 manual，避免 on_disconnect 把主动断开误判为非预期断线。
    if graceful:
        state.manual = True
    try:
        if graceful:
            bundle.client.disconnect(reasoncode=0, properties=bundle.disconnect_properties)
            # 给 paho 一次 loop 机会刷新 DISCONNECT 写缓冲；FakeClient 已进入终态不再触发回调。
            bundle.client.loop(timeout=0.1)
        else:
            bundle.client.disconnect()
    except Exception:
        # 关闭阶段的套接字错误不影响既定退出路径。
        pass


def wait_connack(client: Any, state: RuntimeState, monotonic_fn: Callable[[], float],
                 timeout: float = CONNACK_TIMEOUT_SEC) -> str:
    """轮询 client.loop 等待 CONNACK 回调；返回 ok/rejected/timeout/error/fatal。"""
    # 本地超时限制等待；loop(0.1) 让同线程回调处理网络事件。
    limit = monotonic_fn() + timeout
    while state.connack_value is None and state.fatal is None and monotonic_fn() < limit:
        try:
            client.loop(timeout=0.1)
        except ssl.SSLError as exc:
            # 握手期 TLS 错误置 fatal，由 connect_once 归 E_VERIFY。
            state.fatal = CardError(EXIT_VERIFY, "E_VERIFY",
                                    f"TLS handshake failed: {type(exc).__name__}")
            break
        except OSError:
            # CONNACK 前套接字断开视为可重试连接失败。
            return "error"
    if state.fatal is not None:
        return "fatal"
    if state.connack_value is None:
        return "timeout"
    return "ok" if state.connack_value == 0 else "rejected"


def run_session(client: Any, state: RuntimeState, deadline: float | None,
                monotonic_fn: Callable[[], float]) -> str:
    """CONNACK 成功后单线程轮询；返回 deadline/fatal/dropped。"""
    # 每 0.5 秒进入 paho 事件循环；回调只置标志或调用 engine，不阻塞 loop。
    while True:
        if state.fatal is not None:
            return "fatal"
        if state.unexpected_disconnect:
            return "dropped"
        if deadline is not None and monotonic_fn() >= deadline:
            return "deadline"
        try:
            client.loop(timeout=0.5)
        except ssl.SSLError as exc:
            # 会话期 TLS 错误属于本地/协议校验失败，不进入重连。
            state.fatal = CardError(EXIT_VERIFY, "E_VERIFY",
                                    f"TLS error: {type(exc).__name__}")
            return "fatal"
        except OSError:
            # 套接字读写错误按非预期断线处理，由 run_channel 记 disconnect 并退避重连。
            state.unexpected_disconnect = True
            state.disconnect_value = None
            return "dropped"


def wait_reconnect(delay: float, deadline: float | None, sleep_fn: Callable[[float], None],
                   monotonic_fn: Callable[[], float]) -> bool:
    """等待重连延迟；输入延迟与可选截止时间，返回是否还能继续（False 表示到点结束）。"""
    # 若延迟越过 --max-seconds 截止时间，只睡到截止点并返回 False，由调用方优雅结束。
    if deadline is not None:
        remaining = deadline - monotonic_fn()
        if remaining <= 0:
            return False
        if delay > remaining:
            sleep_fn(remaining)
            return False
    sleep_fn(delay)
    return True


def connect_once(cfg: ChannelConfig, bundle: ClientBundle, state: RuntimeState,
                 monotonic_fn: Callable[[], float]) -> AttemptOutcome:
    """执行一次 TCP+TLS 建连并等待 CONNACK；失败在内部记 connect.failed 日志。"""
    # 记录开始时间用于日志 duration_ms；客户端与 CONNECT 属性来自 bundle。
    started = monotonic_fn()
    try:
        bundle.client.connect(cfg.mqtt_host, cfg.mqtt_port, keepalive=KEEPALIVE_SEC,
                              clean_start=False, properties=bundle.connect_properties)
    except ssl.SSLError as exc:
        # TLS 握手/证书链/主机名校验失败归 E_VERIFY(3)，不重试。
        emit_log("ERROR", "connect.failed", EXIT_VERIFY, "TLS handshake failed",
                 err=f"E_VERIFY: {type(exc).__name__}", remote_addr=cfg.remote_addr,
                 duration_ms=int((monotonic_fn() - started) * 1000))
        return AttemptOutcome("fatal", fatal=CardError(
            EXIT_VERIFY, "E_VERIFY", f"TLS handshake failed: {type(exc).__name__}"))
    except ValueError as exc:
        # 参数/协议配置异常不重试；正常配置校验后不应到达。
        emit_log("ERROR", "connect.failed", EXIT_VERIFY, "connect rejected",
                 err=f"E_VERIFY: {type(exc).__name__}", remote_addr=cfg.remote_addr,
                 duration_ms=int((monotonic_fn() - started) * 1000))
        return AttemptOutcome("fatal", fatal=CardError(
            EXIT_VERIFY, "E_VERIFY", f"connect rejected: {type(exc).__name__}"))
    except OSError as exc:
        # TCP 连接拒绝/超时/域名解析失败：可重试，无 Retry-After 提示。
        emit_log("WARN", "connect.failed", EXIT_NET, "connect failed",
                 err=f"E_NET: {type(exc).__name__}", remote_addr=cfg.remote_addr,
                 duration_ms=int((monotonic_fn() - started) * 1000))
        return AttemptOutcome("retry", short="E_NET", detail="TCP connect failed")
    # 等待 CONNACK：轮询至回调置位、致命错误或本地超时。
    kind = wait_connack(bundle.client, state, monotonic_fn)
    elapsed_ms = int((monotonic_fn() - started) * 1000)
    if kind == "fatal":
        return AttemptOutcome("fatal", fatal=state.fatal or CardError(
            EXIT_VERIFY, "E_VERIFY", "callback fatal"))
    if kind in ("timeout", "error"):
        # CONNACK 超时归 E_TIMEOUT；轮询中的套接字错误归 E_NET；两者都计入连续失败。
        is_timeout = kind == "timeout"
        emit_log("WARN", "connect.failed", EXIT_NET,
                 "CONNACK timeout" if is_timeout else "connect failed",
                 err="E_TIMEOUT: connack timeout" if is_timeout else "E_NET: connection error",
                 remote_addr=cfg.remote_addr, duration_ms=elapsed_ms)
        return AttemptOutcome("retry", retry_after=None,
                              short="E_TIMEOUT" if is_timeout else "E_NET",
                              detail="CONNACK timeout" if is_timeout else "connection error")
    if kind == "rejected":
        # CONNACK 非 0：鉴权拒绝直接 fatal(4)，服务器不可用/忙/限流可重试。
        value = state.connack_value or 0
        info = classify_connack(value)
        if not info["retry"]:
            emit_log("ERROR", "connect.failed", info["code"], f"CONNACK rejected rc=0x{value:02x}",
                     err=f"{info['short']}: {info['detail']}", remote_addr=cfg.remote_addr,
                     duration_ms=elapsed_ms)
            return AttemptOutcome("fatal", fatal=CardError(
                info["code"], info["short"], info["detail"]))
        emit_log("WARN", "connect.failed", EXIT_NET, f"CONNACK retryable rc=0x{value:02x}",
                 err=f"{info['short']}: {info['detail']}", remote_addr=cfg.remote_addr,
                 duration_ms=elapsed_ms)
        return AttemptOutcome("retry", retry_after=state.connack_retry_after,
                              short=info["short"], detail=info["detail"])
    # CONNACK=0：返回 connected，由 run_channel 重置失败计数并进入会话循环。
    return AttemptOutcome("connected")
```
条件：见卡头前提；`check_cert_paths` 仅做 `stat`/权限检查，不读取私钥内容；真实路径另需目标 TCP 可达、CA 与主机名匹配；`wait_connack` 依赖 `monotonic_fn` 单调递增，`run_session` 依赖 `client.loop` 在调用线程串行执行回调；`wait_reconnect` 的 `sleep_fn` 在真实路径为 `time.sleep`，自检路径为 `FakeClock.sleep`。
检测/噪声：本段不新增网络连接；`connect_once` 产生 `connect.failed`（坏 TLS/拒绝码/超时/连接错误）日志，`close_bundle` 优雅关闭在 Broker 侧对应正常 DISCONNECT 与 `Client <clientid> disconnected.`；非优雅路径可能因未发 DISCONNECT 而在 Broker 侧留下 `socket error`/`Client ... disconnected due to ...` 记录。

### 14. 通道运行主循环（建连、会话、断线重连）与命令行入口

本段实现 `run_channel` 与 `main`：`run_channel` 在真实路径先做证书预检与 `paho-mqtt` 2.x 延迟导入，用注入工厂（自检用假工厂）构建客户端；整个运行期共享一个 `ChannelEngine` 以跨重连保留 `task_id` 结果缓存，发布器每次读取当前 `ClientBundle` 并以 `retain=False`、`qos=<QOS>`、`PROP.MessageExpiryInterval=<MSG_TTL>` 发布；循环以 `connect_once` 建连，致命结果直接抛 `CardError`，可重试结果（TCP 拒绝、CONNACK 0x88/0x89/0x9C/0x9D/0x9F、CONNACK 超时、非预期断线）累计连续失败并按 `Retry-After` 或 1→2→4…封顶 120 秒退避，连续 8 次失败退出 2；会话到 `--max-seconds` 或 Ctrl+C 时发送带 `SessionExpiryInterval=0` 的 `DISCONNECT` 并记录 `run.done`，返回 `attempts`/`reason`/`cached` 摘要。`main` 先分派 `--selftest`（不加载磁盘配置），其余模式加载四层配置、记录 `config.loaded` 与未知字段 `WARN`、按 `--emit-config`/`--check-broker`/`--run` 分派，捕获 `CardError` 输出 `fatal` JSONL 并映射退出码，兜底异常返回 2。

```python
# mqtt_topic_channel.py 第 14/15 段：通道运行主循环、断线重连与命令行入口
def run_channel(cfg: ChannelConfig, max_seconds: int,
                client_factory: Callable[..., ClientBundle] | None = None,
                sleep_fn: Callable[[float], None] = time.sleep,
                monotonic_fn: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    """运行 MQTT 通道直到 --max-seconds 到点或 Ctrl+C；返回摘要 dict，致命错误抛 CardError。"""
    # 真实路径先检查证书再延迟导入 paho；--selftest 注入工厂跳过文件与 paho。
    if client_factory is None:
        check_cert_paths(cfg)
        paho = require_paho()

        def factory(c: ChannelConfig, e: ChannelEngine, s: RuntimeState) -> ClientBundle:
            # 真实工厂闭包：把已导入的 paho 模块字典传给 paho_client_factory。
            return paho_client_factory(paho, c, e, s)
    else:
        factory = client_factory
    # 引擎覆盖整个 run：去重缓存跨重连保留；发布器读取当前 bundle，未连接时拒绝发布。
    box: dict[str, ClientBundle | None] = {"current": None}

    def publisher(topic: str, payload: bytes, qos: int, msg_ttl: int) -> None:
        # 发布结果主题：retain 固定 False、QoS=<QOS>；属性构造器由 bundle 工厂提供。
        bundle_now = box["current"]
        if bundle_now is None:
            raise RuntimeError("client not ready")
        maker = bundle_now.publish_properties
        props = maker(msg_ttl) if maker is not None else None
        info = bundle_now.client.publish(topic, payload=payload, qos=qos, retain=False,
                                         properties=props)
        if getattr(info, "rc", 0) != 0:
            raise RuntimeError(f"publish rc={getattr(info, 'rc', -1)}")

    engine = ChannelEngine(cfg, publisher)
    backoff = Backoff()
    started = monotonic_fn()
    # max_seconds=0 表示直到 Ctrl+C；否则按单调时钟计算截止点。
    deadline = None if max_seconds <= 0 else started + float(max_seconds)
    failures = 0
    attempts = 0
    stop_reason = "deadline"

    while True:
        # 到点后不再发起新尝试；所有退出路径都落到循环底的 run.done 日志。
        if deadline is not None and monotonic_fn() >= deadline:
            stop_reason = "deadline"
            break
        attempts += 1
        state = RuntimeState()
        bundle = factory(cfg, engine, state)
        box["current"] = bundle
        client = bundle.client
        emit_log("INFO", "connect.attempt", 0,
                 f"TLS connect keepalive={KEEPALIVE_SEC} client_id={cfg.implant_id}",
                 remote_addr=cfg.remote_addr)
        try:
            outcome = connect_once(cfg, bundle, state, monotonic_fn)
        except KeyboardInterrupt:
            # 建连/等待 CONNACK 期间收到 Ctrl+C 也按正常停止处理。
            stop_reason = "signal"
            emit_log("INFO", "stop", 0, "stop requested by signal", remote_addr=cfg.remote_addr)
            box["current"] = None
            close_bundle(bundle, state, graceful=True)
            break
        # 致命建连结果：先关闭客户端再抛出，由 main 输出 fatal。
        if outcome.result == "fatal":
            box["current"] = None
            close_bundle(bundle, state, graceful=False)
            raise outcome.fatal or CardError(EXIT_VERIFY, "E_VERIFY", "connect failed")
        if outcome.result == "retry":
            # 重试路径：关闭本次客户端，更新连续失败计数，按 Retry-After/指数退避等待。
            box["current"] = None
            close_bundle(bundle, state, graceful=False)
            failures += 1
            if failures >= MAX_RECONNECT_FAILURES:
                raise CardError(EXIT_NET, outcome.short, outcome.detail or "reconnect failed")
            delay, source = backoff.next_delay(outcome.retry_after)
            emit_log("WARN", "reconnect.scheduled", EXIT_NET,
                     f"reconnect in {delay:.1f}s source={source}", err="E_NET: reconnect",
                     remote_addr=cfg.remote_addr)
            try:
                if not wait_reconnect(delay, deadline, sleep_fn, monotonic_fn):
                    stop_reason = "deadline"
                    break
            except KeyboardInterrupt:
                stop_reason = "signal"
                emit_log("INFO", "stop", 0, "stop requested by signal", remote_addr=cfg.remote_addr)
                break
            continue
        # CONNACK=0：重置失败计数与退避序列，进入单线程会话循环。
        failures = 0
        backoff.reset()
        try:
            session = run_session(client, state, deadline, monotonic_fn)
        except KeyboardInterrupt:
            stop_reason = "signal"
            emit_log("INFO", "stop", 0, "stop requested by signal", remote_addr=cfg.remote_addr)
            box["current"] = None
            close_bundle(bundle, state, graceful=True)
            break
        # 会话出口一/二：回调致命错误（SUBACK 拒绝等）或到点优雅退出。
        if session == "fatal":
            box["current"] = None
            close_bundle(bundle, state, graceful=False)
            raise state.fatal or CardError(EXIT_PERM, "E_PERM", "callback fatal")
        if session == "deadline":
            stop_reason = "deadline"
            box["current"] = None
            close_bundle(bundle, state, graceful=True)
            break
        # 会话出口三：非预期断线，记原因码并按 DISCONNECT Retry-After 或指数退避重连。
        value = state.disconnect_value
        rc_text = f"rc=0x{value:02x}" if value is not None else "rc=unknown"
        emit_log("WARN", "disconnect", EXIT_NET, f"unexpected disconnect {rc_text}",
                 err="E_NET: broker connection lost", remote_addr=cfg.remote_addr)
        failures += 1
        box["current"] = None
        close_bundle(bundle, state, graceful=False)
        if failures >= MAX_RECONNECT_FAILURES:
            raise CardError(EXIT_NET, "E_NET", "connection lost too many times")
        delay, source = backoff.next_delay(state.disconnect_retry_after)
        emit_log("WARN", "reconnect.scheduled", EXIT_NET,
                 f"reconnect in {delay:.1f}s source={source}", err="E_NET: reconnect",
                 remote_addr=cfg.remote_addr)
        try:
            if not wait_reconnect(delay, deadline, sleep_fn, monotonic_fn):
                stop_reason = "deadline"
                break
        except KeyboardInterrupt:
            stop_reason = "signal"
            emit_log("INFO", "stop", 0, "stop requested by signal", remote_addr=cfg.remote_addr)
            break
    # 正常结束：记录尝试次数与停止原因（deadline/signal），返回摘要。
    emit_log("INFO", "run.done", 0, f"run finished reason={stop_reason} attempts={attempts}",
             remote_addr=cfg.remote_addr)
    return {"attempts": attempts, "reason": stop_reason, "cached": len(engine.dedup)}


def main(argv: list[str]) -> int:
    """入口：解析参数、加载配置、分派四种模式并输出 fatal 日志；返回 D02 退出码。"""
    try:
        # --help 在 parse_args 内打印用法后抛 SystemExit(0)，不进入配置与运行。
        cli = parse_args(argv)
        # --selftest 先于配置加载分派，保证纯内存自检不读取磁盘配置与环境变量。
        if cli.mode == "selftest":
            run_selftest()
            return EXIT_OK
        cfg, unknown = load_config(cli)
        # 配置生效后记录摘要（不含证书/私钥内容），未知字段只记数量不记键名。
        emit_log("INFO", "config.loaded", 0,
                 f"mode={cli.mode} host={cfg.mqtt_host} port={cfg.mqtt_port} ns={cfg.ns} "
                 f"implant_id={cfg.implant_id} qos={cfg.qos} msg_ttl={cfg.msg_ttl} "
                 f"session_ttl={cfg.session_ttl} log_level={cfg.log_level} tls=mtls")
        if unknown:
            emit_log("WARN", "config.unknown", 0, f"unknown config fields ignored count={unknown}")
        # 分派模式：emit/check/run 各自读配置；成功统一返回 0。
        if cli.mode == "emit":
            emit_broker_config(cfg, cli.mode_arg)
        elif cli.mode == "check":
            check_broker_config(cli.mode_arg)
        elif cli.mode == "run":
            run_channel(cfg, cli.max_seconds)
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unsupported mode: {cli.mode}")
        return EXIT_OK
    except CardError as exc:
        # 受控错误：输出 fatal JSONL 并返回其 D02 退出码；detail 已单行化。
        emit_log("ERROR", "fatal", exc.code, exc.detail, err=f"{exc.short}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        # 配置加载等非连接阶段的 Ctrl+C 也按正常中断处理，不打印堆栈。
        emit_log("INFO", "stop", 0, "stop requested by signal")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常：不打印载荷或证书，兜底返回内部/网络类退出码 2。
        emit_log("ERROR", "fatal", EXIT_NET, f"unexpected error: {type(exc).__name__}",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET
```
条件：见卡头前提；真实 `--run` 另需 `paho-mqtt` 2.x 与可读证书，目标 Broker 为隔离靶场中按第 9 段配置启动的 Mosquitto 2.x；`--max-seconds` 为 0 时只靠 Ctrl+C 停止；连续失败上限 8 次、`Retry-After` 单次上限 3600 秒；`run_channel` 默认参数使用 `time.sleep`/`time.monotonic`，自检注入 `FakeClock` 后不真实等待。
检测/噪声：`--run` 产生向 `<MQTT_HOST>:<MQTT_PORT>` 的 TLS 1.2 出向连接、`CONNECT`/`SUBSCRIBE <NS>/<IMPLANT_ID>/cmd`（QoS 1）/`PUBLISH <NS>/<IMPLANT_ID>/res`（QoS `<QOS>`、非 retained、`MessageExpiryInterval=<MSG_TTL>`）与 `DISCONNECT`；重连期间按 1→2→4…秒重试（或采用受控 Broker `Retry-After`），在出口流量中表现为周期性 TLS 握手与 `New connection from` 重复记录；自产日志覆盖 `connect.attempt`/`connect.failed`/`connect.ok`/`subscribe.*`/`task.*`/`result.*`/`disconnect`/`reconnect.scheduled`/`run.done`/`fatal`。

### 15. 纯标准库离线自检与程序入口

本段实现 `_check`、`_expect_card_error`、`_fake_publish_properties`、`run_selftest` 与 `if __name__` 入口：`run_selftest` 不导入 `paho-mqtt`、不打开套接字、不读写磁盘，用内存对象验证七组断言——四层配置合并与 `E_ARG`/`E_VERIFY` 分类、Broker 配置与 ACL 渲染及空白路径拒绝、主题通配与内存 ACL 方向、内存 Broker 上任务执行/结果发布/QoS 1 重投去重与写拒绝、退避序列与 `Retry-After` 解析、注入 `FakeClient` 的 `run_channel`（TCP 拒绝退避 1 秒 → CONNACK 0x89 按 `Retry-After` 等 7 秒 → 成功连接并发布结果与优雅断开置 `SessionExpiryInterval=0`）、CONNACK 0x87 立即退出 4 与连续 8 次 TCP 失败退出 2；全部通过后 `stderr` 写 `selftest.ok`、`stdout` 输出 `self-check ok`，断言失败抛 `CardError(EXIT_VERIFY, "E_VERIFY")` 由 `main` 记 `fatal` 退出 3。入口在全部定义之后调用 `main(sys.argv[1:])`。

```python
# mqtt_topic_channel.py 第 15/15 段：纯标准库离线自检与程序入口
def _check(condition: bool, label: str) -> None:
    """自检断言：条件为假时抛 CardError(E_VERIFY=3)，label 指出失败断言。"""
    if not condition:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"self-check failed: {label}")


def _expect_card_error(fn: Callable[[], Any], code: int, short: str, label: str) -> None:
    """断言 fn 抛出指定退出码与短码的 CardError；未抛出或分类不符归 E_VERIFY。"""
    # 仅捕获受控 CardError；其他异常继续向上暴露为测试失败。
    try:
        fn()
    except CardError as exc:
        _check(exc.code == code and exc.short == short, label)
        return
    _check(False, label)


def _fake_publish_properties(ttl: int) -> FakeProperties:
    """自检用发布属性构造器，字段与真实 paho PUBLISH 属性一致。"""
    return FakeProperties(MessageExpiryInterval=ttl, ContentType="application/json")


def run_selftest() -> None:
    """离线自检：不导入 paho、不打开套接字、不写磁盘；失败抛 CardError(E_VERIFY=3)。"""
    emit_log("INFO", "selftest.begin", 0, "offline self-check started")
    # 1) 四层配置合并与校验：CLI > env > JSON > 默认；未知字段计数；非法值分类。
    base, unknown = finalize_config({}, {}, {})
    _check(unknown == 0 and base.mqtt_port == 8883 and base.qos == 1, "defaults")
    _check(base.cmd_topic == "cskf-lab/a1b2c3d4e5f60718/cmd", "cmd topic")
    merged, unknown = finalize_config(
        {"mqtt_port": "8883", "qos": "1"},
        {"mqtt_port": 9999, "qos": 0, "log_level": "DEBUG", "x_unknown": 1, "ns": "json-ns"},
        {"qos": "2", "ns": "env-ns"})
    _check(unknown == 1 and merged.mqtt_port == 8883 and merged.qos == 1, "merge cli wins")
    _check(merged.ns == "env-ns" and merged.log_level == "DEBUG", "env over json")
    _expect_card_error(lambda: finalize_config({"qos": "3"}, {}, {}), 1, "E_ARG", "qos range")
    _expect_card_error(lambda: finalize_config({}, {}, {"mqtt_port": "x"}), 3, "E_VERIFY", "env int")
    _expect_card_error(lambda: finalize_config({"ca_pem": "../k.pem"}, {}, {}), 1, "E_ARG", "dotdot path")
    # 2) Broker 配置与 ACL 渲染：方向、mTLS/匿名关闭、路径空白拒绝。
    acl_text = render_acl(base)
    conf_text = render_mosquitto_conf(base, "./lab-mosquitto/acl")
    _check("pattern read cskf-lab/%c/cmd" in acl_text, "acl read line")
    _check("pattern write cskf-lab/%c/res" in acl_text, "acl write line")
    _check("listener 8883 127.0.0.1" in conf_text and "allow_anonymous false" in conf_text, "conf listener")
    _check("require_certificate true" in conf_text and "use_identity_as_username true" in conf_text, "conf mtls")
    _check("acl_file ./lab-mosquitto/acl" in conf_text and "tls_version tlsv1.2" in conf_text, "conf acl tls")
    _expect_card_error(lambda: render_mosquitto_conf(base, "./bad dir/acl"), 1, "E_ARG", "whitespace path")
    # 3) 主题通配与内存 ACL：本客户端读写允许、反向拒绝、危险客户端 ID 拒绝。
    patterns = acl_patterns(base)
    _check(topic_matches("cskf-lab/+/cmd", base.cmd_topic), "topic plus match")
    _check(not topic_matches("cskf-lab/+/cmd", "cskf-lab/x/y/cmd"), "topic plus no slash")
    _check(acl_allows(patterns, base.implant_id, base.cmd_topic, "read"), "acl cmd read")
    _check(acl_allows(patterns, base.implant_id, base.res_topic, "write"), "acl res write")
    _check(not acl_allows(patterns, base.implant_id, base.res_topic, "read"), "acl res read denied")
    _check(not acl_allows(patterns, "a1b2c3d4e5f6071+", base.cmd_topic, "read"), "acl wildcard id denied")
    # 4) 内存 Broker + ChannelEngine：任务执行、结果发布、ACL 写检查与 QoS 1 重投去重。
    broker = InMemoryBroker(base)
    _check(broker.subscribe(base.implant_id, base.cmd_topic, 1) == (0, 1), "broker subscribe")
    task_a = b'{"v":1,"task_id":"0f1e2d3c4b5a6978","command":"ping"}'
    _check(broker.inject(base.cmd_topic, task_a, qos=1) == 1, "broker inject")
    first = broker.poll(base.implant_id)
    _check(first is not None and first.dup is False, "poll first")
    published: list[tuple[str, bytes, int, int]] = []

    def record_publish(topic: str, payload: bytes, qos: int, msg_ttl: int) -> None:
        # 内存发布器：经 Broker ACL 写检查后记录结果，不真实发布。
        _check(broker.publish(base.implant_id, topic, payload, qos=qos), "broker res write")
        published.append((topic, payload, qos, msg_ttl))

    engine = ChannelEngine(base, record_publish)
    engine.handle_payload(first.payload)
    result_obj = json.loads(published[0][1].decode("utf-8"))
    _check(len(published) == 1 and published[0][0] == base.res_topic, "result topic")
    _check(result_obj["rc"] == 0 and result_obj["data"] == "pong", "result payload")
    _check(broker.redeliver(base.implant_id, 1) == 1, "redeliver enqueue")
    dup = broker.poll(base.implant_id)
    _check(dup is not None and dup.dup is True, "redeliver dup flag")
    engine.handle_payload(dup.payload)
    _check(len(published) == 2 and published[1][1] == published[0][1], "dedup cached result")
    _check(len(engine.dedup) == 1, "dedup cache size")
    _check(not broker.publish(base.implant_id, base.cmd_topic, b"x"), "acl write cmd denied")
    # 5) 退避与 Retry-After：1→2→4…封顶 120；提示优先并封顶 3600；UserProperty 解析。
    backoff = Backoff()
    delays = [backoff.next_delay()[0] for _ in range(8)]
    _check(delays == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 120.0], "backoff sequence")
    _check(backoff.next_delay(7) == (7.0, "retry_after"), "retry_after delay")
    _check(backoff.next_delay(99999) == (3600.0, "retry_after"), "retry_after cap")
    hint = FakeProperties(UserProperty=[("Retry-After", "5")])
    _check(parse_retry_after(hint) == 5.0, "parse retry_after")
    # 6) 运行时（注入 FakeClient）：TCP 拒绝退避 1s → 可重试 CONNACK 优先 7s → 成功并发布。
    clock = FakeClock(loop_advance=0.1)
    attempts: list[FakeClient] = []
    scripts: list[dict[str, Any]] = [
        {"connect_error": OSError("refused")},
        {"connack_rc": 0x89, "connack_props": FakeProperties(UserProperty=[("Retry-After", "7")])},
        {"connack_rc": 0, "messages": [FakeMessage(
            base.cmd_topic,
            b'{"v":1,"task_id":"1111222233334444","command":"echo","text":"hi"}',
            1, False, False)]},
    ]

    def fake_factory(c: ChannelConfig, e: ChannelEngine, s: RuntimeState) -> ClientBundle:
        # 自检工厂：按脚本创建 FakeClient，绑定与 paho 相同的回调、TLS 参数与属性构造器。
        behavior = scripts.pop(0) if scripts else {"connack_rc": 0}
        client = FakeClient(clock, behavior)
        client.tls_set(ca_certs=c.ca_pem, certfile=c.client_cert, keyfile=c.client_key,
                       cert_reqs=ssl.CERT_REQUIRED, tls_version=ssl.PROTOCOL_TLSv1_2)
        client.tls_insecure_set(False)
        for name, callback in make_callbacks(c, e, s, FakeSubscribeOptions()).items():
            setattr(client, name, callback)
        attempts.append(client)
        return ClientBundle(
            client=client,
            connect_properties=FakeProperties(SessionExpiryInterval=c.session_ttl),
            disconnect_properties=FakeProperties(SessionExpiryInterval=0),
            publish_properties=_fake_publish_properties)

    summary = run_channel(base, 12, client_factory=fake_factory,
                          sleep_fn=clock.sleep, monotonic_fn=clock.monotonic)
    _check(summary["attempts"] == 3 and summary["reason"] == "deadline", "runtime summary")
    _check(clock.sleeps == [1.0, 7.0], "runtime retry sleeps")
    _check(attempts[1].connect_args["clean_start"] is False, "connect clean_start")
    _check(attempts[1].connect_args["properties"].SessionExpiryInterval == base.session_ttl, "session expiry")
    ok_client = attempts[2]
    _check(ok_client.tls_args.get("cert_reqs") == ssl.CERT_REQUIRED and ok_client.tls_insecure is False, "tls verify")
    _check(ok_client.subscribe_calls[0][0] == base.cmd_topic, "subscribe topic")
    sub_opts = ok_client.subscribe_calls[0][1]
    _check(sub_opts.qos == 1 and sub_opts.retainHandling == 2, "subscribe options")
    _check(len(ok_client.published) == 1 and ok_client.published[0][0] == base.res_topic, "publish topic")
    pub_props = ok_client.published[0][4]
    _check(ok_client.published[0][3] is False and pub_props.MessageExpiryInterval == base.msg_ttl, "publish props")
    _check(ok_client.disconnect_args["properties"].SessionExpiryInterval == 0, "disconnect clears session")
    # 7) 鉴权拒绝（CONNACK 0x87）立即退出 4；连续 8 次 TCP 失败退出 2 且只睡 7 次。
    def auth_factory(c: ChannelConfig, e: ChannelEngine, s: RuntimeState) -> ClientBundle:
        # 鉴权失败工厂：CONNACK 返回 0x87，用于验证不重试直接 E_AUTH(4)。
        client = FakeClient(FakeClock(), {"connack_rc": 0x87})
        for name, callback in make_callbacks(c, e, s, FakeSubscribeOptions()).items():
            setattr(client, name, callback)
        return ClientBundle(client=client,
                            connect_properties=FakeProperties(SessionExpiryInterval=c.session_ttl))

    _expect_card_error(lambda: run_channel(base, 5, client_factory=auth_factory), 4, "E_AUTH", "auth rejection")
    fail_clock = FakeClock()

    def fail_factory(c: ChannelConfig, e: ChannelEngine, s: RuntimeState) -> ClientBundle:
        # 失败工厂：每次 TCP 都抛 OSError，用于验证连续 8 次失败退出 2。
        client = FakeClient(fail_clock, {"connect_error": OSError("refused")})
        return ClientBundle(client=client,
                            connect_properties=FakeProperties(SessionExpiryInterval=c.session_ttl))

    _expect_card_error(
        lambda: run_channel(base, 0, client_factory=fail_factory,
                            sleep_fn=fail_clock.sleep, monotonic_fn=fail_clock.monotonic),
        2, "E_NET", "failure exhaustion")
    _check(fail_clock.sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0], "exhaustion sleeps")
    # 全部断言通过：输出固定 stdout 文本并收尾。
    emit_log("INFO", "selftest.ok", 0, "all offline checks passed")
    print("self-check ok")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只用 Python 3.10+ 标准库，不导入 `paho-mqtt`、不打开套接字、不读写磁盘，也不加载 `cskf.json`/`CSKF_*` 环境变量；断言失败退出 3（`E_VERIFY`），通过时 `stdout` 输出 `self-check ok`、退出 0；本卡未在编写环境实际执行，证据状态为 `文档核对`。
检测/噪声：`--selftest` 仅向 `stderr` 输出程序自产 JSONL（`selftest.begin`、`selftest.ok`，以及内存引擎触发的 `task.recv`/`result.published`/`task.done`/`task.dedup` 与回调日志）并写一行 `stdout`；不产生网络连接、文件创建或子进程。

## 预期行为与失败分支

| 场景 | 输入/条件 | 预期行为 | 退出码 / 短码 |
| --- | --- | --- | --- |
| 离线自检 | `--selftest` | 不导入 paho、不联网、不读写磁盘；七组断言覆盖配置合并、渲染/ACL、引擎去重、退避/`Retry-After`、假客户端运行时与失败分类；`stdout` 输出 `self-check ok` | 0 / `E_OK` |
| 生成配置与 ACL | `--emit-config ./lab-mosquitto` | 写出 `mosquitto.conf`（`listener 8883 127.0.0.1`、mTLS、`allow_anonymous false`、`use_identity_as_username true`、`log_type all`）与两条 `pattern` ACL；`stdout` 给出可复制的 `mosquitto -c ... -v` 校验命令 | 0 / `E_OK` |
| Broker 配置校验 | `--check-broker ./lab-mosquitto/mosquitto.conf` | `mosquitto` 在前台启动约 2 秒后被终止并记 `broker.check`；配置语法错、证书/ACL 路径不可读或端口被占用时以最后一行日志归 `E_VERIFY` | 0 / `E_OK`；3 / `E_VERIFY` |
| 正常会话 | `--run --max-seconds 30`，Broker 就绪且 mTLS/ACL 正确 | `CONNECT`（`SessionExpiryInterval=<SESSION_TTL>`、`clean_start=False`）→ `CONNACK 0` → `SUBSCRIBE <NS>/<IMPLANT_ID>/cmd`（QoS 1、`retainHandling=2`）→ `ping`/`echo` 任务按 `task_id` 去重执行 → `PUBLISH <NS>/<IMPLANT_ID>/res`（QoS `<QOS>`、`retain=False`、`MessageExpiryInterval=<MSG_TTL>`）→ 到点或 Ctrl+C 发 `DISCONNECT`（`SessionExpiryInterval=0`） | 0 / `E_OK` |
| 配置/证书/参数非法 | 配置路径不存在或非文件；路径含空白或 `..`；端口/命名空间/ID/QoS/TTL 非法；`--run` 缺 `<CA_PEM>`/`<CLIENT_CERT>`/`<CLIENT_KEY>` | 配置合并阶段按来源归 `E_ARG`（CLI）/`E_VERIFY`（环境变量与 JSON 类型）/`E_JSON`（语法、BOM、重复键、超 1 MiB）；`--run` 证书预检失败不建连；读取/写入被拒归 `E_PERM` | 1 / `E_ARG`；3 / `E_JSON`/`E_VERIFY`；4 / `E_PERM` |
| TLS 或证书校验失败 | CA 不匹配、证书过期、SAN 不含 `<MQTT_HOST>`、`tls_set` 或握手异常 | 不降级到明文、不跳过主机名校验；记 `connect.failed` 后停止，不进入重试循环 | 3 / `E_VERIFY` |
| 鉴权/授权拒绝 | CONNACK `0x86`/`0x87`/`0x8A`；SUBACK `>=0x80`；Broker ACL 拒绝发布或读到保留消息命令 | CONNACK 鉴权码立即退出 4；SUBACK 拒绝写 `subscribe.denied` 后退出 4（`E_AUTH`/`E_PERM`）；`retain=true` 命令写 `task.retained` 并忽略；客户端发布被 ACL 拒绝时 Broker 记 `Denied PUBLISH`，本程序只记 `result.publish_failed` 不退出 | 4 / `E_AUTH`/`E_PERM` |
| 可重试建连失败 | TCP 拒绝/超时/解析失败、CONNACK `0x88`/`0x89`/`0x9C`/`0x9D`/`0x9F`，或 15 秒内无 CONNACK | 关闭本次客户端，按 CONNACK 的 `Retry-After` 提示（若有）或 1→2→4…封顶 120 秒退避重试；连续 8 次失败后退出 2（超时 `E_TIMEOUT`、限流 `E_RATE_LIMIT`、其余 `E_NET`） | 2 / `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT` |
| 非预期断线 | Broker 断开、网络中断、`0x8E` 会话被另一客户端接管 | 写 `disconnect` 与 `reconnect.scheduled`，以同一 `<IMPLANT_ID>` 重建连接并重新订阅；`ChannelEngine` 的去重缓存跨重连保留，重复任务重发缓存结果而不重复执行 | 重试成功 0；重试耗尽 2 / `E_NET` |
| 重复或畸形任务 | QoS 1 `DUP=1` 重投；超 64 KiB；非 UTF-8/重复键/`NaN`/版本不符/未知命令 | 重复任务写 `task.dedup` 并重发缓存结果；畸形载荷写 `task.rejected`，带合法 `task_id` 时发布 `rc=1/3` 拒绝结果，无法关联时只记日志；进程不退出 | 会话继续退出 0；结果载荷内 `rc=1/3` |
| 未预期异常 | 程序内部错误 | `main` 记 `fatal` 并返回 2，不打印载荷或证书内容 | 2 / `E_INTERNAL` |

## 对应检测观测

- **ATT&CK 映射。** 通道行为对应 T1071.005（应用层协议：发布/订阅协议，MQTT 主题订阅与发布）与 T1573.002（加密通道：非对称加密，TLS 1.2 双向证书认证）；编号与名称以 MITRE ATT&CK 当前条目为准，仅作检测映射，不替代本地规则基线。
- **出口流量与 TLS 元数据。** 客户端对 `<MQTT_HOST>:<MQTT_PORT>`（默认 `127.0.0.1:8883`）建立长期 TCP 连接，TLS 1.2 双向认证（客户端证书由 `<CA_PEM>` 签发），证书 CN 被 Broker 映射为用户名；keepalive=30 秒，连接空闲时约每 30 秒出现一次 PINGREQ/PINGRESP；断线重连呈 1→2→4→8…秒的间隔抖动（或受控 Broker `Retry-After` 指定的等待）。出入口防火墙、NetFlow 与 TLS 解析设备可记录目标端口 8883、连接时长/上下行字节数、JA3/JA3S 指纹与证书主题/颁发者；不出现明文 1883 监听或连接。注意：TLS 加密下看不到主题与载荷，只有受控 TLS 终止代理、已导入测试 CA 的解密侧或 Broker 日志能提供主题级证据。
- **Mosquitto Broker 日志（需 `log_type all` 或至少 `notice`/`subscribe`/`debug`）。** 连接：`New connection from <ip>:<port> on port 8883.`（`src/net.c` 第 269 行）与 `New client connected from <ip>:<port> as <IMPLANT_ID> (p5, c0, k30, u'<证书CN>').`（`src/handle_connect.c` 第 211–217 行）；TLS 协商：`Client <IMPLANT_ID> negotiated TLSv1.2 cipher <name>`（第 233–237 行）；订阅成功：`<IMPLANT_ID> 1 <NS>/<IMPLANT_ID>/cmd`（`src/handle_subscribe.c` 第 249 行，仅在启用 subscribe 日志时输出）；结果发布：`Received PUBLISH from <IMPLANT_ID> (d0, q1, r0, m1, '<NS>/<IMPLANT_ID>/res', ... (N bytes))` 与 `Sending PUBLISH to ...`/`Sending PUBACK ...`（`src/handle_publish.c` 第 386 行等，DEBUG 级别，需 `log_type debug`/`all`）；发布被 ACL 拒绝：`Denied PUBLISH from <IMPLANT_ID> (d0, q1, r0, m0, '<topic>', ... (N bytes))`（第 76–80、375–379 行，DEBUG）；异常终止可见 `Client <IMPLANT_ID> disconnected.` 或 socket error/disconnect 原因码；启动期 ACL 语法/文件错误会让 `mosquitto -c ... -v` 以非零退出并打印错误行，对应 `--check-broker` 的 `E_VERIFY`。
- **受控 TLS 终止/测试网关侧。** 在隔离靶场把客户端连接到实验网关或启用抓包解密时，可看到明文 MQTT 5 控制报文：CONNECT（client_id 为 16 位十六进制、clean_start=0、keepalive=30、`SessionExpiryInterval=<SESSION_TTL>`）、CONNACK（`0x87`/`0x88`/`0x89`/`0x8E` 等异常码）、SUBSCRIBE（主题过滤器 `<NS>/<IMPLANT_ID>/cmd`、QoS 1、retainHandling=2、noLocal=0）、PUBLISH（主题 `<NS>/<IMPLANT_ID>/res`、QoS 1、retain=0、`MessageExpiryInterval=<MSG_TTL>`、ContentType=`application/json`、DUP=1 重投）、DISCONNECT（正常关闭时 `SessionExpiryInterval=0`）。若测试网关在 CONNACK/DISCONNECT 的 `User Property` 中写入 `Retry-After`，也会在明文侧可见；MQTT 标准本身没有该属性，出现时应核查是否自建网关/插件注入。
- **异常主题、连接抖动与保留消息。** 异常主题命名包括：客户端 ID 或主题层级含 `+`/`#`/`/` 等 ACL 模式危险字符、主题不在 `<NS>/<IMPLANT_ID>/{cmd,res}` 命名结构内、对 `res` 发起订阅或对 `cmd` 发布（应被 ACL 拒绝并可能出现 `Denied PUBLISH` 或 SUBACK 拒绝码）、访问 `$SYS/#` 管理主题。异常保留消息包括：向 `cmd` 或 `res` 发布 `retain=1` 的消息、订阅时请求保留消息（`retainHandling=0/1`）、Broker 运行期保留存储增长或客户端收到 `task.retained` 日志；本卡客户端固定 `retain=False` 与 `retainHandling=2`。连接抖动包括：短时间反复 CONNECT/CONNACK 拒绝、1→2→4…退避重试、`0x8E` 会话接管、持续 keepalive 超时断开、同一 `<IMPLANT_ID>` 在多个源 IP 同时出现；合法长连接通常表现为稳定低流量、每 30 秒心跳与偶发任务/结果往返。
- **主机与进程遥测。** 进程命令行可见 `python3 mqtt_topic_channel.py --run`/`--emit-config`/`--check-broker`/`--selftest`；`--emit-config` 写入 `mosquitto.conf` 与 `acl`（Windows 可对应 Sysmon 11 文件创建）；`--check-broker` 短暂派生 `mosquitto -c <conf> -v` 子进程；`--run` 读取证书与私钥文件并向 8883 建连；自产 `stderr` JSONL（`component=mqttc2`）含 `connect.attempt`/`connect.ok`/`subscribe.ok`/`task.*`/`result.published`/`disconnect`/`reconnect.scheduled`/`run.done` 等事件，可作为主机侧补充证据，但本身不是 Broker 或 EDR 遥测。具备 MQTT 解析器的 Zeek/Suricata 可提取 client_id、主题与 QoS 字段，但仅在未加密或解密/终止侧有效；Sigma 类规则可围绕“非常用端口长连接 TLS + 周期性握手 + 证书 CN 与 MQTT 用户名一致 + 非浏览器进程”组合降噪。

## 清理与回滚

- **停止客户端。** 在 `--run` 终端按 Ctrl+C，或等待 `--max-seconds` 到点；预期日志出现 `stop`（信号路径）或 `run.done reason=deadline`，退出码 0，客户端发送带 `SessionExpiryInterval=0` 的 `DISCONNECT` 立即清理会话；若进程被强杀未发 DISCONNECT，Broker 侧会话与离线 QoS 1 队列最多保留 `<SESSION_TTL>` 秒（`persistence false` 下 Broker 重启即清空）。
- **停止测试 Broker 与核对残留。** 前台运行的 `mosquitto -c ./lab-mosquitto/mosquitto.conf -v` 用 Ctrl+C 终止；`--check-broker` 会在约 2 秒内自行 terminate/kill；随后用 `ss -ltnp | grep 8883`（Linux）或 `netstat -ano | findstr :8883`（Windows）确认无进程监听 `<MQTT_PORT>`，并确认没有残留 `mosquitto` 或 `mqtt_topic_channel.py` 进程。
- **删除本卡生成的临时文件。** 删除 `./lab-mosquitto/mosquitto.conf`、`./lab-mosquitto/acl`、临时 `cskf.json` 副本、`./certs/` 下的测试 CA/服务端/客户端证书与私钥（尤其 CA 私钥）、`stderr` 日志副本、`__pycache__/` 与任何 ACL 备份；移除仅为该实验添加的防火墙放行规则；仅删除本次实验目录中的生成物，不删除仓库中他人材料或唯一原件，不删除本代码卡文件。
- **回滚 Broker 与凭据。** 若测试前备份了既有 `mosquitto.conf`/`acl`，停止测试 Broker 后恢复备份并重启；重启 Broker 可清空运行期保留消息与内存会话队列；从 `cafile` 移除测试 CA 并撤销测试证书，若测试证书或私钥曾离开隔离目录则作废重签；清理当前会话设置的 `CSKF_MQTT_HOST`/`CSKF_CONFIG`/`CSKF_*` 等环境变量；需要时在隔离虚拟环境卸载 `paho-mqtt`（`python3 -m pip uninstall paho-mqtt`），不影响系统其他项目。
- **证据留存顺序。** 清理前按事件响应规范复制必要的自产 JSONL、Broker 日志与受控 TLS 终止侧抓包到证据目录并标注合成/示意值，再执行删除；不要在未授权的环境保留可复用的测试 CA 私钥或客户端证书。

## 来源与许可

库内依据（静态阅读，核对日期 2026-12-23）：

| 来源 | 用途 | 版本 | 许可与适用条件 |
| --- | --- | --- | --- |
| [Mosquitto 消息代理解析与 ACL 边界](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/机制与源码拆解.md) 与 [拆解注释 04](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/拆解注释/04-ACL判定插件安全与配置网络边界注释.md)、[拆解注释 03](../../../IoT与OT安全/Mosquitto消息代理解析与ACL边界/拆解注释/03-连接发布订阅与会话队列边界注释.md) | mTLS/ACL 语义、订阅放行与分发读过滤、QoS 1 重投、日志字段核对 | 库内当前版本 | 仓库原创内容 MIT；仅用于授权隔离靶场教学 |
| `知识库/网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/mosquitto-v2.1.4/` 中的 `mosquitto.conf.5.xml`、`src/handle_connect.c`、`src/handle_publish.c`、`src/handle_subscribe.c`、`src/net.c`、`src/conf.c`、`src/database.c`、`plugins/acl-file/` | 核对默认值（`max_inflight_messages`/`max_queued_messages`/`persistence`）、连接/发布/订阅日志格式、ACL 规则与 `%c` 替换边界 | Mosquitto v2.1.4 | 上游 EPL-2.0 / EDL-1.0；本卡只静态核对行为与日志格式，未复制其源码片段 |
| [数据契约](../../../../../项目文档/数据契约.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[写作规范](../../../../../项目文档/写作规范.md) | 卡头、代码单元、四层配置、JSON Lines 日志、退出码与收尾四节格式 | 仓库当前版本 | 仓库原创内容 MIT |

外部公开来源（网络访问/核对日期 2026-12-23；仅引用接口语义、编号与公开规范）：

| 来源 | 用途 | 版本/条款 | 许可与适用条件 |
| --- | --- | --- | --- |
| MQTT Version 5.0（OASIS Standard），<https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html> | 核对 CONNECT/SUBSCRIBE/PUBLISH/DISCONNECT 属性、`SessionExpiryInterval`、`MessageExpiryInterval`、`Retain Handling`、CONNACK/SUBACK 原因码与 DUP 语义 | MQTT 5.0 OASIS Standard（页面当前版本） | OASIS 公开标准文本；仅引用语义，未复制规范正文 |
| Eclipse Paho MQTT Python Client，<https://github.com/eclipse-paho/paho.mqtt.python>、<https://pypi.org/project/paho-mqtt/> | 核对 `CallbackAPIVersion.VERSION2`、`Client(..., protocol=MQTTv5)`、`tls_set`/`tls_insecure_set`、`Properties(PacketTypes.*)`、`SubscribeOptions`、`connect`/`disconnect`/`loop` 公开 API 语义 | paho-mqtt 2.x（核对文档/仓库当前 2.x 版本） | Eclipse Public License 2.0 / Eclipse Distribution License 1.0；本卡不复制其源码，仅按公开 API 编写教学样例 |
| Eclipse Mosquitto 上游，<https://github.com/eclipse/mosquitto> | 交叉核对 `mosquitto.conf(5)` 指令、ACL 文件语法与日志行为（库内归档 v2.1.4 为主依据） | Mosquitto 2.x（v2.1.4 核对） | 上游 EPL-2.0 / EDL-1.0；仅引用文档化行为 |
| MITRE ATT&CK：T1071.005（<https://attack.mitre.org/techniques/T1071/005/>）、T1573.002（<https://attack.mitre.org/techniques/T1573/002/>） | 检测观测的编号与名称对照 | Enterprise 条目页面当前版本（访问日期 2026-12-23） | CC BY-NC-SA 4.0（MITRE ATT&CK 使用条款）；仅作编号/名称映射，未复制条目正文 |

原创与许可说明：本卡正文、`mqtt_topic_channel.py` 全部 15 段代码与内存自检为原创教学样例，按仓库原创内容采用 MIT 许可，允许在保留出处的前提下用于防守检测与隔离靶场教学；第三方材料遵守其原许可，本卡未打包其源码、证书或二进制。所有地址、证书路径、客户端 ID 与任务 ID 均为回环或合成值，不含真实凭据、令牌或证书内容。**证据状态：`文档核对`**（2026-12-23 编写；未在编写环境安装 `paho-mqtt`、运行 `--selftest`、启动 Mosquitto 或连接任何 Broker；读者须在已授权的隔离靶场按 `校验：` 与 `构建：` 行列复核，并在取得实测日志后再升级证据状态）。
