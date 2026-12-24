# Caldera contact_udp 接触点（R-C2X-82）

语言/运行时：Python 3.10+（卡内离线自检单元仅用标准库与 `asyncio` datagram 模型；上游 Caldera 服务端要求 Python 3.11+，见库内 README 第 57–64 行） ｜ 平台与架构：Linux/Windows（服务端与自检单元跨平台；`contact_udp.py` 纯标准库，回调发送套接字固定 `AF_INET`/`SOCK_DGRAM`） ｜ 依赖与版本：库内 Caldera 源码固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20）的 `Caldera/app/contacts/contact_udp.py`（47 行）与 `Caldera/app/contacts/handles/h_beacon.py`（18 行）；无第三方依赖 ｜ 前提与权限：仅已授权隔离靶场或本机回环；UDP `<C2_HOST>:<UDP_CONTACT_PORT>` 可达，回调端口 `<CALLBACK_PORT>` 可达；服务端不校验令牌，监听 1024 以下端口需管理员/root；`app.contact.udp` 上游默认 `0.0.0.0:7011`，靶场改为回环或隔离网段 ｜ 动作：对照 `Contact.start` 读 `app.contact.udp` 并 `loop.create_datagram_endpoint(lambda: self.handler, local_addr=(addr, port))`；`Handler.datagram_received` 起任务 `json.loads(data.decode())`、`message.pop('tag')` 与 `Handle(tag='beacon')` 匹配 → `Handle.run` 取 `callback`、按逗号拆 `executors`、置 `contact='udp'` → `contact_svc.handle_heartbeat(**message)`；若带 `callback` 则新建 `SOCK_DGRAM` 向 `(caller, int(callback))` 发 `roger`；失败仅在 DEBUG 日志记异常；卡内说明数据报大小上限与无序性，并附离线内存自检单元 ｜ 占位符：`<C2_HOST>`、`<UDP_CONTACT_PORT>`、`<CALLBACK_PORT>`、`<AGENT_PAW>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-82，用于离线读懂 Apache Caldera 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 UDP 服务端接触点 `contact_udp.py` 与消息处理 `handles/h_beacon.py`：`Contact.start` 监听 `app.contact.udp`，每个 UDP 数据报在 `Handler.datagram_received` 中被复制成一个异步任务，经 `json.loads(data.decode())` 解析、`message.pop('tag')` 与 `Handle(tag='beacon')` 匹配后，由 `Handle.run` 取出可选 `callback`、按逗号拆分 `executors`、置 `contact='udp'` 并调用 `contact_svc.handle_heartbeat(**message)`；消息带 `callback` 时另建 `AF_INET`/`SOCK_DGRAM` 套接字向来源 IP 的 `int(callback)` 端口发单个 `b'roger'` 数据报，其余异常只在 `udp_handler` 的 DEBUG 日志中记录。上游原文按原相对路径保存在库内 [Caldera/](../../Caldera/README.md)：核心文件为 [contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（47 行）、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（18 行）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（212 行，心跳逻辑 L57–93、停止 L171–173）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（心跳字段更新 L210–233）与 [default.yml](../../Caldera/conf/default.yml)（L25 `app.contact.udp: 0.0.0.0:7011`）。它与 [HTTP接触点服务.md](HTTP接触点服务.md)（R-C2X-05）并列：HTTP/DNS 接触点分别用 Base64 JSON 与 QNAME/TXT 分片，UDP 接触点则让**一个数据报直接承载一条完整 UTF-8 JSON**，没有应用层长度前缀、分片、序号或重传。

本卡附带的 `udp_contact_check.py` 是可离线运行的**内存行为模型与自检单元**：它按固定提交逐句复现 `split(':')`、`json.loads(data.decode())`、`message.pop('tag')` 的列表推导、`Handle.run` 的字段处理、`handle_heartbeat(**message)` 调用与 `roger` 发送参数，同时用 Python `asyncio` 任务模拟每数据报建任务及异常只记 DEBUG 的行为；它**不会创建真实 socket、不绑定端口、不发包、不启动 Caldera、不调用任何外部服务**。配置读取、JSON Lines 日志、占位符注入与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）执行；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。

安全边界：全部示例只使用 `127.0.0.1` 回环地址、占位符端口（默认 `7011`/`7013`）、测试 paw 与自签/虚构日志，不写真实 C2 地址、公网 IP、域名、令牌、凭据与密钥。实际部署验证仅在已授权隔离虚拟机或一次性容器内进行，且先给靶场打快照；`contact_udp` 没有鉴权与加密，任何能向监听端口发 UDP 数据报的主体都能提交 `beacon`，因此监听地址与防火墙边界必须限制在回环或隔离网段。

证据状态：**文档核对**。上游行号、字段与默认配置来自库内固定提交源码；官方与标准内容按文末出处核对；所附自检脚本只做了静态语法与逻辑核对，**写卡时未在本机执行**（运行方式与期望输出见 `校验：` 行），也未启动 Caldera、未发送 UDP 数据报、未采集真实网络遥测。

### 调用链关键约定与易错点

1. **监听与停止**。`Contact.__init__`（`contact_udp.py` 第 10–16 行）设置 `name='udp'`、`description='Accept streaming messages via UDP'`，用 `create_logger('contact_udp')` 建日志器，保存 `contact_svc` 与同一个 `Handler(services)` 实例，`transport=None`。`Contact.start`（第 18–22 行）用 `asyncio.get_event_loop()` 取事件循环，读 `self.get_config('app.contact.udp')`，以 `addr, port = udp.split(':')` 拆成两段，再 `await loop.create_task(loop.create_datagram_endpoint(lambda: self.handler, local_addr=(addr, port)))`——注意 `port` **仍是字符串**，直接交给 `local_addr` 由底层 `getaddrinfo` 解析；配置必须是单个冒号分隔的 `host:port`，IPv6 字面量或多个冒号会触发 `ValueError`（服务端上游没有为这种失败补 try/except；自检模型按 `E_ARG` 显式拒绝）。`lambda` 每次返回的是**同一个** `self.handler`，因此所有客户端共享一个 `handles` 列表与日志器。`stop`（第 24–26 行）仅 `transport.close()`；`ContactService._stop_c2_channel` 用 `hasattr(contact, 'stop')` 判断后调用（`contact_svc.py` 第 171–173 行），关闭监听不会向已部署 agent 发任何终止通知。

2. **单数据报完整 JSON、无帧层**。`Handler.datagram_received(self, data, addr)`（`contact_udp.py` 第 39–47 行）是同步回调，内部定义 `async def handle_msg()` 立刻 `asyncio.get_event_loop().create_task(handle_msg())` 返回；**每个 UDP 数据报各自一个任务**，任务间没有顺序保证或共享状态锁。`handle_msg` 在 `try` 中执行 `message = json.loads(data.decode())`——按 UTF-8 严格解码后解析 JSON，数据报边界就是消息边界，没有长度前缀、分片序号、粘包拆包或校验和重算；一条消息必须是单个 JSON 对象并带 `tag`。UDP 载荷上限由 IP 层决定：IPv4 为 `65535 − 20 − 8 = 65507` 字节，IPv6 为 `65535 − 8 = 65527` 字节（不含 jumbogram）；标准以太网 MTU 1500 下，UDP 载荷超过 `1500 − 20 − 8 = 1472` 字节就会触发 IP 分片（设置 DF 时可能被丢弃），接收端若缓冲区/内核队列满则丢包，应用层没有重传或重组。JSON 因含 `tag`、`paw`、`platform`、`executors`、`callback` 等字段，通常远小于上限；但 agent 若把大段 `results.output` 塞进一个数据报，需自行控制总字节数，上游源码不检查长度。

3. **`tag` 匹配与 `pop` 副作用**。第 42–44 行为 `message = json.loads(data.decode())` 后执行 `for handle in [h for h in self.handles if h.tag == message.pop('tag')]: await handle.run(message, self.services, addr[0])`。`message.pop('tag')` 写在列表推导的条件里：**每比较一个 handle 都会 pop 一次**。固定提交的 `self.handles` 只有 `[Handle(tag='beacon')]`（第 34–36 行），所以只 pop 一次、恰好匹配 `beacon`；若以后有人往 `handles` 追加第二个 handler，第一个元素比较后 `tag` 已被移除，第二个元素再 `message.pop('tag')` 会抛 `KeyError`，被外层 `except Exception` 捕获后只写 debug 日志，并且两个 handler 都不会执行。`tag` 缺失同样抛 `KeyError`；`tag` 不是 `beacon`（如 `ping`）时列表为空，消息被静默丢弃，既不调用心跳也不报错（自检模型额外写一条 INFO `datagram.skipped` 便于观察）。

4. **`Handle.run` 字段规范化与返回值丢弃**。`h_beacon.py` 第 10–18 行的 `Handle.run` 是 `@staticmethod`，按序执行：`callback = message.pop('callback', None)`（无论回调是否有效，`callback` 都不进入 `handle_heartbeat`，也不会写入 agent 字段）；`message['executors'] = [e for e in message.get('executors', '').split(',') if e]`（期望 `executors` 是逗号字符串如 `'sh,psh'`，空段被过滤，缺失字段得到 `[]`；若消息里 `executors` 显式为 `null`、列表、对象或数字，`.split` 抛 `AttributeError`，整个消息进入 debug 日志且心跳不执行）；`message['contact'] = 'udp'`；`await services.get('contact_svc').handle_heartbeat(**message)`。`contact_svc.handle_heartbeat`（`contact_svc.py` 第 57–93 行）按 `paw` 查找 agent：已有 agent 走 `heartbeat_modification(**kwargs)` 更新 `contact`/`executors` 等字段并返回 `(agent, instructions)`，不存在则用 `agents.yml` 的 `sleep_min`/`sleep_max`/`watchdog` 新建 agent（`paw` 缺省时 `Agent` 随机生成 6 位小写字母）并加入未结束 operation。**关键点：`h_beacon.py` 第 14 行 `await ...handle_heartbeat(**message)` 忽略返回值**，UDP 接触点不回到发送方发 `paw`/`sleep`/`watchdog`/`instructions`；因此这份固定提交中 UDP 只承担上行心跳与结果提交，指令不会经 UDP 数据报下发，`roger` 只是收包回执而不是指令或控制确认。

5. **可选 `roger` 回执**。`h_beacon.py` 第 16–18 行在 `if callback:` 为真时执行 `sock = socket.socket(family=socket.AF_INET, type=socket.SOCK_DGRAM)`，再 `sock.sendto('roger'.encode(), (caller, int(callback)))`。要点：`caller` 是 `addr[0]`，即**数据报源 IP**（不是消息内任何字段，也不能由消息指定目标 IP）；`int(callback)` 把消息的 `callback` 转整数，非数字字符串在该行抛 `ValueError`、端口越界或 IPv6 caller 会在 `sendto` 抛 `OSError`，这些异常都发生在 `handle_heartbeat` 之后，被外层 `except Exception` 接收后只记 debug。假值 `callback`（缺失、`null`、空串 `""`、数字 `0`）不发送回执；字符串 `"0"` 为真值，会继续 `int("0")=0` 并交给 `sendto`。代码**没有显式 `close()`**，套接字依赖对象回收；每次回执新建无连接 UDP 套接字，源端口由操作系统分配为临时端口，因而抓包可见的 `roger` 不是从监听端口 `<UDP_CONTACT_PORT>` 发出。`roger` 固定 5 字节 ASCII，只发 1 包、不等应答、不重传；`sendto` 成功只表示本地发出，不保证对端收到，对端不可达可能异步返回 ICMP port unreachable（未连接 UDP 套接字通常不读取该错误）。`roger` 也掩盖了 `handle_heartbeat` 的耗时/结果，agent 收到它只说明服务端已解析并进入回调分支。

6. **失败处理、无序性与安全假设**。`handle_msg` 把解析、匹配、`handle.run`（包括 `handle_heartbeat` 与 `sendto`）全部包在 `except Exception as e: self.log.debug(e)` 里（第 45–46 行）；因此畸形 UTF-8、非法 JSON、缺 `tag`、非对象 JSON、`executors` 类型错误、回调端口非法、`contact_svc` 内部异常都**只写 debug 日志，不回包、不崩溃、不改调用方的状态**。`udp` 本身不保证有序、不重复、不丢包补发：数据报可能丢掉、重复、乱序，服务端也没有序号、去重或事务；`handle_msg` 对每条数据报独立 `create_task`，即使到达顺序固定，异步任务在 `await handle_heartbeat` 处交错也可改变心跳完成顺序。上游也没有在 `create_task` 后保存任务引用，任务未完成前可能被垃圾回收（CPython 事件循环只持弱引用）。`contact_udp` 无鉴权、无加密、无来源校验，`default.yml` 默认绑定 `0.0.0.0:7011` 到所有接口；只能用于隔离靶场，不能暴露到真实或不可信网络。`Contact.__init__` 的 `self.log = create_logger('contact_udp')` 在 `start`/`stop` 中未写业务日志，实际异常日志来自 `Handler` 的 `udp_handler` 日志器；`contact_svc` 的心跳/结果日志是 DEBUG 级 Python logging 文本行，不是 D02 JSON Lines。

## 配置、占位符与日志

占位符命名、四层注入（命令行 > 环境变量 `CSKF_<NAME>` > JSON 字段 > 编译期默认宏）按 D02 第 2、3、6 节。本卡用到的 `<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定表项；`<UDP_CONTACT_PORT>`、`<CALLBACK_PORT>`、`<AGENT_PAW>` 由需求行指定、D02 第 2 节尚未列出，按 D02 同一命名规则在卡内声明字段名、环境变量与默认值（跨卡复用前应先登记到 D02 并同步术语表）。服务端配置键是 Caldera 的 `app.contact.udp`，值为 `"<C2_HOST>:<UDP_CONTACT_PORT>"` 形式的字符串；本卡的 JSON 配置用分字段保存，自检模型再拼成该字符串并用 `split(':')` 还原。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1`；1–253 字符，IPv4 或 `[A-Za-z0-9.-]` 域名，不含协议、端口与路径 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `app.contact.udp` 的主机段/监听地址；靶场用回环或私网（`10/8`、`172.16/12`、`192.168/16`），域名用 `.test`；IPv6 字面量因 `split(':')` 不支持而拒绝 |
| `<UDP_CONTACT_PORT>` | uint16，`7011`；1–65535 | `udp_contact_port` | `CSKF_UDP_CONTACT_PORT` | `CSKF_UDP_CONTACT_PORT_DEFAULT` | `app.contact.udp` 的端口段与 UDP 监听端口；`7011` 取自 `conf/default.yml` 第 25 行，非管理员建议 1024–65535 |
| `<CALLBACK_PORT>` | uint16，`7013`；1–65535 | `callback_port` | `CSKF_CALLBACK_PORT` | `CSKF_CALLBACK_PORT_DEFAULT` | 消息 `callback` 字段的回执目标端口（仅本地示例值，上游无常量）；`roger` 发往 `(caller, int(callback))` |
| `<AGENT_PAW>` | string，`labpaw01`；1–64 字符，`[A-Za-z0-9_.-]` | `agent_paw` | `CSKF_AGENT_PAW` | `CSKF_AGENT_PAW_DEFAULT` | agent 标识；与 `contact_svc._sanitize_paw` 保留集合一致，避免被清洗成新 paw；真实新 agent 由服务端随机生成 6 位小写字母 |
| `<CONFIG_FILE>` | path，`./cskf.json`；≤260 字符 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 可选 JSON 配置路径；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在按 `E_ARG` 退出 1 |
| `<LOG_LEVEL>` | enum，`INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `stderr` JSON Lines 过滤阈值，低于该级别不写；配置加载失败时按默认 `INFO` 输出 `fatal` |

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可由 `jq -e .` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "c2_host": "127.0.0.1",
  "udp_contact_port": 7011,
  "callback_port": 7013,
  "agent_paw": "labpaw01",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场一次性临时目录使用，测试后删除，不提交入库；`c2_host`/`udp_contact_port` 拼成 Caldera 的 `app.contact.udp`（上游默认 `0.0.0.0:7011`，靶场改为 `127.0.0.1:7011`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），未知字段忽略并记一次 WARN，端口越界、paw 非法或主机格式不符退出 1（`E_ARG`）。
检测/噪声：读取配置不产生网络包与监听端口；`config.loaded` 只记合并后的主机、端口、paw 与是否加载 JSON，不打印配置原文与任何凭据；未知字段日志只列字段名。

本卡自检程序把 JSON Lines 写到 `stderr`，按 D02 第 4 节输出固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `udpcheck`）、`event`、`session_id`（本卡无 D02 会话，固定空串）、`task_id`（空串）、`rc`（0–4，成功 0，参数错 1，校验错 3，权限错 4；未预期异常 2）、`msg`（单行 ≤256 字符）；可选字段 `err`、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`（本程序当前未写 duration）。事件名：`config.loaded`、`config.sources`（DEBUG）、`config.unknown_field`（WARN）、`datagram.received`、`datagram.skipped`、`beacon.matched`、`heartbeat.sent`、`callback.roger`、`datagram.error`（DEBUG，对应上游 `self.log.debug(e)`）、`selfcheck.ok`、`fatal`。这些是**自检单元自产日志**，不是 Caldera 服务端日志，也不代表真实网络流量。

一条虚构的成功回执与失败分支日志示例（时间戳、端口、字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"udpcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 udp_contact_port=7011 callback_port=7013 paw=labpaw01 json_loaded=true"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"udpcheck","event":"datagram.received","session_id":"","task_id":"","rc":0,"msg":"udp datagram received","remote_addr":"127.0.0.1:51000","bytes":104}
{"ts":"2026-12-23T08:00:00.201Z","level":"INFO","component":"udpcheck","event":"beacon.matched","session_id":"","task_id":"","rc":0,"msg":"tag matched: paw=labpaw01","remote_addr":"127.0.0.1:51000","bytes":104}
{"ts":"2026-12-23T08:00:00.202Z","level":"INFO","component":"udpcheck","event":"heartbeat.sent","session_id":"","task_id":"","rc":0,"msg":"heartbeat recorded: paw=labpaw01 executors=sh,psh contact=udp"}
{"ts":"2026-12-23T08:00:00.203Z","level":"INFO","component":"udpcheck","event":"callback.roger","session_id":"","task_id":"","rc":0,"msg":"roger ack queued for callback port","remote_addr":"127.0.0.1:7013","bytes":5}
{"ts":"2026-12-23T08:00:00.300Z","level":"DEBUG","component":"udpcheck","event":"datagram.error","session_id":"","task_id":"","rc":3,"msg":"datagram handling failed","err":"E_JSON: JSONDecodeError","remote_addr":"127.0.0.1:52000"}
```

条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `datagram.error` 与 `config.sources`。
检测/噪声：日志是自检程序记录，不是主机或网络遥测；`msg`/`err` 不含数据报正文、token 或密钥，`bytes` 对 `datagram.received`/`beacon.matched` 是数据报字节数，对 `callback.roger` 固定为 5；`callback.roger` 只表示内存模型记录了参数，不代表真实发出了 UDP 包。

| 退出码 | 短码 | 触发场景（本卡自检程序实际返回；上游常驻服务端不会因单条畸形数据报退出） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线场景通过并输出 `self-check ok` |
| 1 | `E_ARG` | 未知参数、缺值、空值、命令行端口非十进制整数；显式 `--config`/`CSKF_CONFIG` 路径不存在或超 260 字符；`c2_host` 格式错或公网 IPv4/非 `.test` 域名、端口越界、`agent_paw` 非法、`log_level` 非枚举；模型内 `app.contact.udp` 非 `host:port` |
| 2 | `E_INTERNAL` | `main` 兜底未预期异常；自检不联网、不打开 socket，因此不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置文件语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符或环境变量端口非整数（`E_VERIFY`）；构造数据报超 IPv4 `65507` 字节或空数据报（`E_FRAME`，仅内部函数与自检断言触发） |
| 4 | `E_PERM` | 配置文件存在但读取权限被拒（`E_PERM`）；本卡未使用 `E_AUTH` |

构建：无编译步骤（Python 3.10+ 仅标准库；保存为 `udp_contact_check.py` 后可用 `python3 -m py_compile udp_contact_check.py` 做语法检查，不产生需提交的二进制产物，`__pycache__` 不提交）

校验：`python3 udp_contact_check.py --selftest`（只做四层配置合并与内存数据报模型自检，不打开 socket、不联网；期望 `stdout` 最后一行 `self-check ok`、退出码 0；非法配置退出 1 或 3；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验）

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与 `条件：`、`检测/噪声：`；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `udp_contact_check.py`，其中第 1–4 段为 D02 配置与日志骨架，第 5–7 段为 `contact_udp`/`h_beacon` 内存模型与数据报构造，第 8–11 段为离线自检场景与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向，不改变上游语义。

### 1. 文件说明、常量、错误类型与配置结构

本段集中定义文件用途、D02 退出码、UDP 载荷上限、四层默认值、占位符到环境变量的映射与 `CheckError`/`Config` 两类数据结构，后续各段只使用这些具名常量，不在业务代码里散落数字或硬编码地址。

```python
# udp_contact_check.py 第 1/11 段：文件说明、常量、错误类型与配置结构
"""Caldera contact_udp 离线对照与自检单元（仅标准库，不打开 socket、不发包）。

对照库内 Caldera 固定提交的 contact_udp.py 与 handles/h_beacon.py：
- Contact.start 读取 app.contact.udp 并创建 asyncio datagram endpoint；
- Handler.datagram_received 为每个数据报创建任务，json.loads 后按 tag 匹配 Handle；
- Handle.run 取 callback、按逗号拆 executors、置 contact='udp' 并调用 handle_heartbeat；
- 带 callback 时新建 AF_INET/SOCK_DGRAM 套接字向 (caller, int(callback)) 发送 b'roger'；
- 任何异常只记 debug 日志，不回包、不使进程退出。
本程序把上述链路拆成可离线断言的内存模型，配置注入、JSON Lines 日志、退出码
与短码按 R-C2X-D02 公共约定执行；所有示例地址只使用回环或隔离靶场占位值。
"""
from __future__ import annotations

import asyncio
import datetime
import ipaddress
import json
import os
import re
import socket
import sys
from dataclasses import dataclass
from typing import Any

# D02 第 5.1 节退出码：成功、参数错、网络错、校验错、权限错。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_NET = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# 日志组件名固定为小写短名，同一张卡的 JSONL 日志保持一致。
COMPONENT = "udpcheck"
# 配置文件上限 1 MiB（D02 <CONFIG_FILE>），超过按 E_JSON(3) 拒绝。
MAX_CONFIG_BYTES = 1024 * 1024
# IPv4 与 IPv6 的 UDP 载荷上限：IP 总长 65535 减去 IP 头（IPv4 20B）与 UDP 头 8B。
UDP_PAYLOAD_MAX_V4 = 65507
UDP_PAYLOAD_MAX_V6 = 65527
# h_beacon.py 回执固定为 5 字节 ASCII 'roger'。
ROGER_PAYLOAD = b"roger"

# 四层配置默认值，仅用于隔离靶场的回环地址与 Caldera 上游默认端口。
DEFAULT_C2_HOST = "127.0.0.1"
DEFAULT_UDP_CONTACT_PORT = 7011
DEFAULT_CALLBACK_PORT = 7013
DEFAULT_AGENT_PAW = "labpaw01"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_CONFIG_FILE = "./cskf.json"

# 占位符到 JSON 字段、环境变量与默认值的映射；宏名在卡片中说明，Python 不编译宏。
FIELD_ENV = {
    "c2_host": "CSKF_C2_HOST",
    "udp_contact_port": "CSKF_UDP_CONTACT_PORT",
    "callback_port": "CSKF_CALLBACK_PORT",
    "agent_paw": "CSKF_AGENT_PAW",
    "log_level": "CSKF_LOG_LEVEL",
}
# 仅允许这些字段出现在 JSON 中；未知字段忽略并记一次 WARN，不输出字段值。
KNOWN_FIELDS = set(FIELD_ENV)
# paw 允许字符与上游 contact_svc._sanitize_paw 保留集合一致（字母数字、下划线、点、连字符）。
PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")


class CheckError(Exception):
    """受控错误：携带 D02 退出码、短码与单行说明，不包含配置原文或载荷。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        # code 取 0–4，与 D02 退出码分类一致；short 为 E_* 短码。
        self.code = code
        self.short = short
        self.detail = detail


@dataclass
class Config:
    """合并并校验后的配置快照；保存本卡用到的五项配置与配置来源标记。"""

    c2_host: str
    udp_contact_port: int
    callback_port: int
    agent_paw: str
    log_level: str
    config_path: str
    json_loaded: bool
```

条件：见卡头前提；本段只是常量、异常类型与数据类定义，导入标准库不访问文件、网络或系统配置；`<C2_HOST>` 等默认值只在隔离靶场使用，不得替换为真实地址。
检测/噪声：无独立行为，随主流程（配置加载、自检）触发，不产生文件、网络或进程事件。

### 2. D02 JSON Lines 日志

本段实现 D02 第 4 节要求的 JSON Lines 日志：固定字段与可选字段组装、UTC 毫秒时间戳、级别过滤、消息换行清理与截断，统一写到 `stderr` 并立即刷新，供配置阶段与自检场景共用。

```python
# udp_contact_check.py 第 2/11 段：D02 JSON Lines 日志
LEVEL_VALUES = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
# 全局过滤阈值，resolve_config 完成后由最终 log_level 设置。
_ACTIVE_LEVEL = LEVEL_VALUES["INFO"]


def utc_timestamp_ms() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（带 Z）；只用于日志 ts 字段。"""
    now = datetime.datetime.now(datetime.timezone.utc)
    millis = now.microsecond // 1000
    # strftime 不含毫秒时补三位，保证形如 2026-12-23T08:00:00.123Z。
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{millis:03d}Z"


def sanitize_msg(text: str) -> str:
    """清理日志文本：换行替换为空格并截断到 256 字符，防止 JSONL 断行。"""
    one_line = str(text).replace("\r", " ").replace("\n", " ")
    return one_line[:256]


def set_log_level(level_name: str) -> None:
    """设置全局日志阈值；调用前已校验 level_name 属于四种枚举。"""
    global _ACTIVE_LEVEL
    _ACTIVE_LEVEL = LEVEL_VALUES[level_name]


def emit_log(
    level: str,
    event: str,
    rc: int,
    msg: str,
    *,
    err: str | None = None,
    remote_addr: str | None = None,
    byte_count: int | None = None,
    duration_ms: int | None = None,
    session_id: str = "",
    task_id: str = "",
) -> None:
    """按 D02 第 4 节向 stderr 写一行 JSON Lines；低于当前级别的事件直接丢弃。"""
    # 级别过滤先于任何序列化，避免为被丢弃的 DEBUG 事件构造 JSON。
    if LEVEL_VALUES[level] < _ACTIVE_LEVEL:
        return
    # 固定字段每行必出；本卡自检无 D02 会话与任务，session_id/task_id 用空串。
    record: dict[str, Any] = {
        "ts": utc_timestamp_ms(),
        "level": level,
        "component": COMPONENT,
        "event": event,
        "session_id": session_id,
        "task_id": task_id,
        "rc": rc,
        "msg": sanitize_msg(msg),
    }
    # 可选字段仅在适用时出现，不使用 null 占位（D02 第 4.1 节）。
    if err:
        record["err"] = sanitize_msg(err)
    if remote_addr:
        record["remote_addr"] = remote_addr
    if byte_count is not None:
        record["bytes"] = int(byte_count)
    if duration_ms is not None:
        record["duration_ms"] = max(0, int(duration_ms))
    # 使用紧凑分隔符与 ensure_ascii=False，保证单行 UTF-8 JSON 且消息可读。
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    sys.stderr.write(line + "\n")
    # 立即刷新，避免进程退出或重定向时丢失最后一条 fatal/selfcheck.ok 日志。
    sys.stderr.flush()
```

条件：见卡头前提；日志只写 `stderr`，不写文件、不提交日志；`--log-level DEBUG` 时输出 `datagram.error` 与 `config.sources`，默认 `INFO` 只输出业务流程事件。
检测/噪声：`stderr` 重定向后会被文件系统记录一条文件写入（如 Sysmon 11 或 shell 重定向记录），日志内容是程序自产记录，不含载荷正文、令牌或密钥。

### 3. 命令行参数解析与 JSON 文件层

本段解析命令行标志与值选项，并按 D02 第 3.2 节读取 JSON 文件：处理默认路径跳过、显式路径缺失、权限拒绝、1 MiB 上限、UTF-8 BOM、非法编码、重复键、非标准常量与顶层非对象等情况，返回文件字段字典与是否加载标记。

```python
# udp_contact_check.py 第 3/11 段：命令行参数解析与 JSON 文件层

# 选项名到内部字段名的映射；--config 为配置入口，其余对应 D02 四层注入字段。
CLI_VALUE_OPTIONS = {
    "--config": "config_path",
    "--c2-host": "c2_host",
    "--udp-contact-port": "udp_contact_port",
    "--callback-port": "callback_port",
    "--agent-paw": "agent_paw",
    "--log-level": "log_level",
}


def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析命令行；未知参数、缺值、空值或非整数端口退出 1（E_ARG）。"""
    # 默认 None 表示该层未提供，后续按 env > JSON > default 合并。
    opts: dict[str, Any] = {
        "config_path": None, "c2_host": None, "udp_contact_port": None,
        "callback_port": None, "agent_paw": None, "log_level": None,
        "help": False, "selftest": False,
    }
    index = 0
    # 逐 token 扫描；--help/--selftest 是标志，其余选项都要求跟一个值。
    while index < len(argv):
        arg = argv[index]
        if arg in ("-h", "--help"):
            opts["help"] = True
            index += 1
            continue
        # --selftest 是默认动作，接受该开关以兼容其他代码卡的调用方式。
        if arg == "--selftest":
            opts["selftest"] = True
            index += 1
            continue
        if arg not in CLI_VALUE_OPTIONS:
            raise CheckError(EXIT_ARG, "E_ARG", f"unknown option: {arg}")
        # 缺失下一个 token 或下一个 token 以 -- 开头时视为缺值。
        if index + 1 >= len(argv) or argv[index + 1].startswith("--"):
            raise CheckError(EXIT_ARG, "E_ARG", f"missing value for {arg}")
        key = CLI_VALUE_OPTIONS[arg]
        value = argv[index + 1]
        # 空字符串不是有效主机、端口、paw、级别或路径，统一按参数语法错误拒绝。
        if value == "":
            raise CheckError(EXIT_ARG, "E_ARG", f"{arg} must not be empty")
        # 命令行端口在参数层解析：非十进制整数按 E_ARG(1)，不是 JSON 层的 E_VERIFY。
        if key in ("udp_contact_port", "callback_port"):
            if not value.isdigit():
                raise CheckError(EXIT_ARG, "E_ARG", f"{arg} must be decimal integer")
            opts[key] = int(value, 10)
        else:
            opts[key] = value
        index += 2
    return opts


def no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook；发现重复键抛 ValueError，由上层转为 E_JSON。"""
    obj: dict[str, Any] = {}
    for key, value in pairs:
        # D02 要求拒绝重复键，避免后值覆盖前值造成歧义。
        if key in obj:
            raise ValueError(f"duplicate key: {key}")
        obj[key] = value
    return obj


def reject_constant(token: str) -> Any:
    """拒绝 JSON 中的 NaN/Infinity 等非标准常量，对齐 RFC 8259。"""
    raise ValueError(f"non-standard constant: {token}")


def load_config_file(path: str, explicit: bool) -> tuple[dict[str, Any], bool]:
    """读取 JSON 文件层，返回 (字段字典, 是否存在)；显式指定不存在按 E_ARG 退出。"""
    # D02 限制配置文件路径不超过 260 字符，越界按参数错误处理。
    if len(path) > 260:
        raise CheckError(EXIT_ARG, "E_ARG", "config path exceeds 260 chars")
    try:
        # 多读 1 字节以便准确判断是否超过 1 MiB 上限。
        with open(path, "rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        # 默认路径不存在时跳过文件层；显式 --config 或 CSKF_CONFIG 不存在为参数错误。
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "config file not found") from None
        return {}, False
    except PermissionError:
        raise CheckError(EXIT_PERM, "E_PERM", "config file permission denied") from None
    except OSError:
        # 显式路径的其他读取失败（如目录）归 E_ARG；默认路径按未提供处理。
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "config file read failed") from None
        return {}, False
    # 超过 1 MiB 的文件拒绝解析，避免无界读取与解析开销。
    if len(raw) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
    # UTF-8 BOM 不是合法 JSON 空白，按 D02 明确拒绝。
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        # 非 UTF-8 配置归 E_JSON(3)，不尝试其他编码猜测。
        raise CheckError(EXIT_VERIFY, "E_JSON", "config file is not UTF-8") from None
    try:
        parsed = json.loads(
            text, object_pairs_hook=no_duplicate_keys, parse_constant=reject_constant
        )
    except ValueError as exc:
        # 语法错误、重复键或非标准常量统一归 E_JSON(3)。
        raise CheckError(EXIT_VERIFY, "E_JSON", f"invalid JSON: {exc}") from None
    # D02 要求顶层为对象；数组、字符串或数字一律 E_JSON(3)。
    if not isinstance(parsed, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "config top-level must be object")
    return parsed, True
```

条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层并继续；显式 `--config` 或非空 `CSKF_CONFIG` 路径不存在、超 260 字符或读取失败退出 1（`E_ARG`），权限拒绝退出 4（`E_PERM`）；JSON 语法、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）。
检测/噪声：`open/read` 只访问命令行指定的配置路径，不扫描目录、不写文件；错误日志只记短码与原因，不打印配置文件内容。

### 4. 环境变量、四层合并、最终校验与配置解析入口

本段收集 `CSKF_*` 环境变量，按「命令行 > 环境变量 > JSON 字段 > 默认值」合并五项配置，校验主机、端口、paw 与日志级别，并把 `app.contact.udp` 的主机/端口来源整理成 `Config`；未知 JSON 字段只保留名字供上层写一次 WARN。

```python
# udp_contact_check.py 第 4/11 段：环境变量、四层合并、最终校验与配置解析入口

def collect_layers(
    opts: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str], list[str], bool, str]:
    """按 CLI > CSKF_* 环境变量 > JSON 字段 > 默认值合并；返回值、来源、未知字段名。"""
    # JSON 层：路径解析遵循 --config > CSKF_CONFIG > ./cskf.json。
    explicit = opts["config_path"] is not None or bool(os.environ.get("CSKF_CONFIG"))
    config_path = opts["config_path"] or os.environ.get("CSKF_CONFIG") or DEFAULT_CONFIG_FILE
    json_values, json_loaded = load_config_file(config_path, explicit)
    unknown_fields: list[str] = []
    # 逐个检查 JSON 字段类型：未知字段只记名字，不参与合并，不打印值。
    for key, value in json_values.items():
        if key not in KNOWN_FIELDS:
            unknown_fields.append(key)
            continue
        if key in ("udp_contact_port", "callback_port"):
            # JSON bool 是 int 子类，必须排除；非整数按 D02 类型错误 E_VERIFY(3)。
            if isinstance(value, bool) or not isinstance(value, int):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{key} must be integer")
        elif not isinstance(value, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{key} must be string")
    # 环境变量层：CSKF_<NAME> 为空串视为未设置；端口解析失败按 E_VERIFY(3)。
    env_values: dict[str, Any] = {}
    for key, env_name in FIELD_ENV.items():
        env_text = os.environ.get(env_name)
        if env_text is None or env_text == "":
            continue
        if key in ("udp_contact_port", "callback_port"):
            try:
                env_values[key] = int(env_text, 10)
            except ValueError:
                raise CheckError(
                    EXIT_VERIFY, "E_VERIFY", f"{env_name} must be decimal integer"
                ) from None
        else:
            env_values[key] = env_text
    # 默认值只取隔离靶场回环地址与上游默认端口，不写真实资产。
    defaults: dict[str, Any] = {
        "c2_host": DEFAULT_C2_HOST,
        "udp_contact_port": DEFAULT_UDP_CONTACT_PORT,
        "callback_port": DEFAULT_CALLBACK_PORT,
        "agent_paw": DEFAULT_AGENT_PAW,
        "log_level": DEFAULT_LOG_LEVEL,
    }
    merged: dict[str, Any] = {}
    sources: dict[str, str] = {}
    # 对每项按 CLI → env → JSON → default 取首个非 None 值。
    for key, default_value in defaults.items():
        if opts.get(key) is not None:
            merged[key] = opts[key]
            sources[key] = "cli"
        elif key in env_values:
            merged[key] = env_values[key]
            sources[key] = "env"
        elif key in json_values:
            merged[key] = json_values[key]
            sources[key] = "json"
        else:
            merged[key] = default_value
            sources[key] = "default"
    return merged, sources, unknown_fields, json_loaded, config_path


def validate_values(values: dict[str, Any]) -> Config:
    """校验合并后的最终配置；格式、范围或枚举错误统一抛 E_ARG(1)。"""
    host = str(values["c2_host"])
    # 主机只允许 IPv4 或域名；上游 udp.split(':') 不支持 IPv6，含冒号直接拒绝。
    if ":" in host or not HOST_RE.match(host):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host must be IPv4 or hostname without port")
    try:
        ip = ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        ip = None
        is_ip = False
    # 公网 IPv4 不用于本卡示例与自检；仅允许回环、私网地址或 .test/localhost。
    if is_ip and ip is not None and ip.version == 4 and ip.is_global:
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host must be loopback or private")
    if not is_ip and host != "localhost" and not host.endswith(".test"):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host hostname must use .test in lab")
    udp_port = values["udp_contact_port"]
    callback_port = values["callback_port"]
    # 端口必须在 1..65535；类型错误已在 JSON/环境变量层拦截。
    if not (1 <= int(udp_port) <= 65535) or not (1 <= int(callback_port) <= 65535):
        raise CheckError(EXIT_ARG, "E_ARG", "ports must be 1..65535")
    paw = str(values["agent_paw"])
    # paw 字符集与上游 _sanitize_paw 保留集合一致，避免服务端悄悄清洗成新标识。
    if not PAW_RE.match(paw):
        raise CheckError(EXIT_ARG, "E_ARG", "agent_paw must match [A-Za-z0-9_.-]{1,64}")
    log_level = str(values["log_level"])
    if log_level not in LEVEL_VALUES:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    return Config(
        c2_host=host,
        udp_contact_port=int(udp_port),
        callback_port=int(callback_port),
        agent_paw=paw,
        log_level=log_level,
        config_path="",
        json_loaded=False,
    )


def resolve_config(opts: dict[str, Any]) -> tuple[Config, dict[str, str], list[str]]:
    """合并四层配置并校验，返回 (Config, 每项来源, 未知 JSON 字段名列表)。"""
    merged, sources, unknown_fields, json_loaded, config_path = collect_layers(opts)
    cfg = validate_values(merged)
    # 文件来源信息在校验后补入，只用于日志摘要，不改变已验证的值。
    cfg.config_path = config_path
    cfg.json_loaded = json_loaded
    return cfg, sources, sorted(unknown_fields)
```

条件：见卡头前提；显式配置路径不存在退出 1、权限拒绝退出 4、JSON 错误退出 3、环境变量端口非十进制整数退出 3（`E_VERIFY`）；主机/端口/paw/日志级别校验失败退出 1（`E_ARG`）；未知字段只记名字并继续；公网 IPv4、非 `.test` 域名与含冒号 IPv6 字面量在本卡按 `E_ARG` 拒绝。
检测/噪声：`config.sources`（DEBUG）只列每项来源层名称；`config.loaded` 只在设置最终日志级别后写一条，两者均不含配置原文、令牌或密钥。

### 5. `app.contact.udp` 切分、`Handle.run`、心跳服务与 `roger` 回执内存模型

本段先复现 `Contact.start` 中 `udp.split(':')` 的切分，再实现 `Handle.run` 的字段处理顺序、`contact_svc.handle_heartbeat` 的记录替代品与 `roger` 回执发送器；与真实 socket 的唯一差别是发送器只记录 `(family, type, addr, payload)` 而不创建套接字。

```python
# udp_contact_check.py 第 5/11 段：app.contact.udp 切分与 Handle.run、心跳、roger 内存模型

def split_app_contact_udp(raw: str) -> tuple[str, str]:
    """复现 Contact.start 的 udp.split(':')：返回 (地址, 端口文本)；段数不为 2 时 E_ARG。"""
    parts = raw.split(":")
    # 上游 addr, port = udp.split(':') 在 0/1/3+ 段时抛 ValueError；这里转受控错误。
    if len(parts) != 2:
        raise CheckError(EXIT_ARG, "E_ARG", "app.contact.udp must be host:port")
    addr, port_text = parts
    # 空地址或空端口无法绑定；上游会把空串交给 asyncio 并在启动时报错。
    if not addr or not port_text:
        raise CheckError(EXIT_ARG, "E_ARG", "app.contact.udp has empty host or port")
    # 端口文本保持字符串，复现上游 local_addr=(addr, port) 直接把字符串交给 getaddrinfo。
    return addr, port_text


class FakeContactService:
    """替代 contact_svc.handle_heartbeat：记录关键字参数，不读数据库、不生成指令。"""

    def __init__(self, delays: dict[str, float] | None = None) -> None:
        # heartbeats 保存每次调用的 kwargs 与标记；delays 可按 paw 模拟异步处理延迟。
        self.heartbeats: list[dict[str, Any]] = []
        self.delays = dict(delays or {})

    async def handle_heartbeat(self, **kwargs: Any) -> tuple[dict[str, str], list[Any]]:
        """记录一次心跳；返回 (agent, instructions)，与真实 contact_svc 返回形状一致。"""
        # 真实 contact_svc 定位/创建 agent 时会 await data_svc 等异步 I/O，这里可按 paw 延迟。
        delay = float(self.delays.get(str(kwargs.get("paw", "")), 0.0))
        if delay > 0:
            await asyncio.sleep(delay)
        paw_was_missing = "paw" not in kwargs
        recorded = dict(kwargs)
        # 真实 contact_svc 对缺 paw 的新 agent 随机生成 6 位小写字母；模型用固定占位值。
        if paw_was_missing:
            recorded["paw"] = "labnew"
        self.heartbeats.append({"kwargs": recorded, "paw_was_missing": paw_was_missing})
        # 记录 D02 事件，只含 paw、executors、contact，不含消息体其他字段。
        executors_text = ",".join(str(item) for item in recorded.get("executors", []))
        emit_log(
            "INFO", "heartbeat.sent", 0,
            f"heartbeat recorded: paw={recorded['paw']} executors={executors_text} "
            f"contact={recorded.get('contact')}",
        )
        # 返回值在真实 h_beacon.Handle.run 中被丢弃；UDP 响应不携带 instructions。
        return {"paw": recorded["paw"]}, []


class RogerSender:
    """模拟 h_beacon.py 新建 AF_INET/SOCK_DGRAM 套接字发送 roger；只记录参数，不创建 socket。"""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def send_roger(self, caller_ip: str, port: int, payload: bytes) -> None:
        """记录一次 roger 发送；越界端口或载荷不是 b'roger' 时抛异常。"""
        # 真实 sock.sendto(..., (caller, int(callback))) 向源 IP 的回调端口发单个数据报。
        if not (1 <= int(port) <= 65535):
            raise OSError("callback port out of range 1..65535")
        if payload != ROGER_PAYLOAD:
            raise ValueError("roger payload must be b'roger'")
        # 记录套接字参数：真实代码每次回执新建 AF_INET/SOCK_DGRAM 套接字且不显式 close。
        self.sent.append({
            "family": socket.AF_INET,
            "type": socket.SOCK_DGRAM,
            "addr": (caller_ip, int(port)),
            "payload": payload,
        })
        # 记录回执目标与固定 5 字节长度，不打印消息正文。
        emit_log(
            "INFO", "callback.roger", 0, "roger ack queued for callback port",
            remote_addr=f"{caller_ip}:{int(port)}", byte_count=len(payload),
        )


class Handle:
    """复现 handles/h_beacon.py 的 Handle：tag 匹配后取 callback、拆 executors、置 contact。"""

    def __init__(self, tag: str) -> None:
        self.tag = tag

    @staticmethod
    async def run(message: dict[str, Any], services: dict[str, Any], caller: str,
                  roger_sender: RogerSender | None = None) -> None:
        """处理一条已匹配 tag 的消息；等价于上游 Handle.run，但用内存 sender 代替真实 socket。"""
        # 先 pop callback：该字段不会进入 handle_heartbeat 的关键字参数。
        callback = message.pop("callback", None)
        # 上游假定 executors 是逗号分隔字符串；显式 list/dict/None 会在 .split 处抛异常。
        raw_executors = message.get("executors", "")
        # 列表推导过滤空段：'sh,,psh,' -> ['sh','psh']；缺失字段 -> []。
        message["executors"] = [e for e in raw_executors.split(",") if e]
        # 强制标记 contact='udp'，使 contact_svc 覆盖 agent.contact 并影响后续指令队列选择。
        message["contact"] = "udp"
        # 调用心跳服务；真实实现会 await DB 操作并返回 (agent, instructions)，此返回值被忽略。
        service = services.get("contact_svc")
        if service is None:
            raise KeyError("contact_svc")
        await service.handle_heartbeat(**message)
        # 仅在 callback 为真值时回执：''、0、None 都不发送。
        if callback:
            # int(callback) 在真实代码中位于 sendto 调用内；非数字字符串抛 ValueError。
            port = int(callback)
            # 真实代码先新建 socket.socket(AF_INET, SOCK_DGRAM) 再 sendto，不显式 close。
            if roger_sender is not None:
                roger_sender.send_roger(caller, port, ROGER_PAYLOAD)
```

条件：见卡头前提；本段只在内存中执行，不创建套接字、不解析 DNS；`split_app_contact_udp` 对无冒号、多冒号、空主机或空端口抛 `E_ARG`；`Handle.run` 中 `executors` 必须为字符串（缺失按空串得到 `[]`），否则 `.split` 抛 `AttributeError` 由上层捕获；`callback` 为数字字符串或整数时转 `int` 并交给 `RogerSender`，越界端口抛 `OSError`。
检测/噪声：无独立真实网络行为；`heartbeat.sent` 与 `callback.roger` 是模型自产 JSONL 日志，`remote_addr` 只出现回环地址与占位端口，不写载荷正文。

### 6. `Handler.datagram_received` 任务派发与 `Contact.start/stop` 模型

本段实现 `Handler(asyncio.DatagramProtocol)` 的同步回调与每数据报异步任务：日志只记字节数与来源地址，解析按上游 `data.decode()`、`json.loads`、`message.pop('tag')` 列表推导、`Handle.run` 顺序执行，所有异常按上游只记 DEBUG；另以 `ContactModel` 记录 `start` 的 `local_addr` 与 `stop` 关闭行为，不绑定真实端口。

```python
# udp_contact_check.py 第 6/11 段：Handler 数据报派发与 Contact 生命周期模型

def classify_exception(exc: BaseException) -> str:
    """把 handle_msg 捕获的异常归类为 D02 短码，不打印原始数据报内容。"""
    # UTF-8 解码与 JSON 解析错误归 E_JSON；其余协议字段与类型错误归 E_VERIFY。
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)):
        return "E_JSON"
    # 回调端口转换 ValueError、端口越界 OSError、executors 非字符串 AttributeError 等。
    return "E_VERIFY"


class Handler(asyncio.DatagramProtocol):
    """复现 contact_udp.Handler：每个数据报创建一个任务，异常只记 debug 日志。"""

    def __init__(self, services: dict[str, Any], roger_sender: RogerSender | None = None,
                 handles: list[Handle] | None = None) -> None:
        super().__init__()
        self.services = services
        # 上游默认只注册一个 Handle(tag='beacon')；自检可传入多个验证 pop('tag') 的副作用。
        self.handles = handles if handles is not None else [Handle(tag="beacon")]
        self.roger_sender = roger_sender
        # 保存创建的任务引用供离线自检等待；上游未保存，任务完成前可能被 GC 回收。
        self.tasks: list[asyncio.Task[Any]] = []
        # 记录捕获的异常文本供自检断言；实际日志走 DEBUG 级 datagram.error。
        self.errors: list[str] = []

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        """数据报到达回调；同步返回，实际解析与处理在新任务中执行。"""
        # 到达事件只记字节数与来源 IP:端口，不打印数据报正文。
        emit_log(
            "INFO", "datagram.received", 0, "udp datagram received",
            remote_addr=f"{addr[0]}:{addr[1]}", byte_count=len(data),
        )

        # 内部异步函数与上游 handle_msg 结构一致：try 包住解析与 handle.run，异常只记 debug。
        async def handle_msg() -> None:
            try:
                # 上游 json.loads(data.decode())：先按 UTF-8 严格解码，再解析为 JSON。
                message = json.loads(data.decode("utf-8"))
                # 非对象 JSON 在下一行 .pop 时抛 AttributeError，被外层 except 捕获。
                # 列表推导条件中调用 message.pop('tag')：单个 Handle 只执行一次；多个 Handle 时
                # 第一次比较就移除了 tag，第二次比较会 KeyError，这是上游代码的隐含前提。
                matches = [h for h in self.handles if h.tag == message.pop("tag")]
                # tag 不匹配时列表为空：消息被静默丢弃，不调用心跳，也不回包。
                if not matches:
                    emit_log(
                        "INFO", "datagram.skipped", 0, "no handle matched tag",
                        remote_addr=f"{addr[0]}:{addr[1]}",
                    )
                    return
                # 命中后记录 paw 便于关联；缺失 paw 时真实 contact_svc 会生成新标识。
                paw_text = str(message.get("paw", ""))[:64]
                emit_log(
                    "INFO", "beacon.matched", 0,
                    f"tag matched: paw={paw_text or 'missing'}",
                    remote_addr=f"{addr[0]}:{addr[1]}", byte_count=len(data),
                )
                # addr[0] 作为 caller 传入；上游忽略 addr[1]，回调端口只来自消息 callback 字段。
                for handle in matches:
                    await handle.run(message, self.services, addr[0], self.roger_sender)
            except Exception as exc:  # noqa: BLE001 - 上游 catch Exception 后仅 self.log.debug(e)
                # 上游 self.log.debug(e)；本程序同时写 DEBUG 级 D02 JSONL 的 datagram.error。
                code_name = classify_exception(exc)
                self.errors.append(f"{type(exc).__name__}: {exc}")
                emit_log(
                    "DEBUG", "datagram.error", EXIT_VERIFY, "datagram handling failed",
                    err=f"{code_name}: {type(exc).__name__}",
                    remote_addr=f"{addr[0]}:{addr[1]}",
                )

        # 上游 asyncio.get_event_loop().create_task(handle_msg())；此处保存引用避免任务丢失。
        loop = asyncio.get_running_loop()
        task = loop.create_task(handle_msg())
        self.tasks.append(task)

    async def drain(self) -> None:
        """等待所有已派发数据报任务结束；任务内部已捕获异常，不会向调用方抛出。"""
        if self.tasks:
            await asyncio.gather(*self.tasks)
            self.tasks.clear()


class ContactModel:
    """复现 Contact.start/stop 的配置与生命周期：只解析 app.contact.udp，不绑定真实端口。"""

    def __init__(self, cfg: Config) -> None:
        self.name = "udp"
        self.description = "Accept streaming messages via UDP"
        self.transport: dict[str, Any] | None = None
        # 上游 Handler 持有 services 字典，通过 services.get('contact_svc') 取心跳服务。
        self.handler = Handler({"contact_svc": FakeContactService()})
        # app.contact.udp 的值由 c2_host 与 udp_contact_port 拼成 host:port。
        self.config_value = f"{cfg.c2_host}:{cfg.udp_contact_port}"

    async def start(self) -> dict[str, Any]:
        """解析 app.contact.udp 并记录将交给 create_datagram_endpoint 的参数。"""
        # 上游 udp.split(':') 得到端口字符串；这里通过同一 helper 得到相同结构。
        addr, port_text = split_app_contact_udp(self.config_value)
        # 记录模型 transport，不调用真实 loop.create_datagram_endpoint。
        self.transport = {"protocol": self.handler, "local_addr": (addr, port_text)}
        return self.transport

    def stop(self) -> None:
        """对应 Contact.stop：transport.close() 关闭监听；模型只清空 transport 引用。"""
        if self.transport is not None:
            self.transport = None
```

条件：见卡头前提；本段只运行在 `asyncio.run` 提供的事件循环内，不绑定套接字；`datagram_received` 对每条数据报建一个任务，解析/匹配/心跳/回执任一环节的 `Exception` 都只记 `datagram.error`（DEBUG）并继续处理其他数据报；`ContactModel.start` 对非 `host:port` 配置抛 `E_ARG`。
检测/噪声：无真实网络行为；`datagram.received`/`datagram.skipped`/`beacon.matched` 为 INFO 事件，`datagram.error` 仅 `--log-level DEBUG` 输出；`errors` 列表只在进程内存中供自检断言。

### 7. 测试数据报构造、UDP 载荷上限与分片提示

本段提供测试用 JSON 数据报构造器与长度检查：一条数据报直接序列化一个紧凑 JSON 对象，`tag`、`paw`、`platform`、`executors` 为基础字段，`callback` 可选，`padding` 用于逼近 IPv4 65507 字节上限；超限或空数据报按 `E_FRAME`(3) 拒绝，另给出 MTU 1472 字节的分片提示，不参与实际发送。

```python
# udp_contact_check.py 第 7/11 段：测试数据报构造、UDP 载荷上限与分片提示

def ensure_datagram_size(data: bytes) -> None:
    """检查单个 UDP 载荷不超过 IPv4 65507 字节且非空；超限或空按 E_FRAME(3) 拒绝。"""
    # IPv4 场景对应 Caldera 默认 AF_INET 回调套接字与本卡默认回环地址。
    if len(data) > UDP_PAYLOAD_MAX_V4:
        raise CheckError(EXIT_VERIFY, "E_FRAME", f"datagram {len(data)} bytes exceeds 65507")
    # 空数据报在服务端会因 UTF-8/JSON 解析失败进入 debug 日志分支，这里不作为构造成功。
    if len(data) == 0:
        raise CheckError(EXIT_VERIFY, "E_FRAME", "empty datagram cannot carry JSON")


def build_beacon_datagram(
    paw: str,
    executors: Any = "sh,psh",
    callback: Any = None,
    *,
    tag: str = "beacon",
    platform: str = "linux",
    extra: dict[str, Any] | None = None,
    padding: int = 0,
) -> bytes:
    """构造一条完整 JSON 数据报；一个 UDP 数据报承载一条 JSON，不拆帧、无长度前缀。"""
    # 字段顺序固定，便于日志与人工比对；tag 由调用方给出以匹配上游 pop('tag')。
    message: dict[str, Any] = {"tag": tag, "paw": paw, "platform": platform}
    # executors 为 None 时省略字段（模拟缺失字段 -> Handle.run 得到 []）；list 等原样写入以测异常。
    if executors is not None:
        message["executors"] = executors
    # extra 可覆盖或删除字段（如 extra={"tag": None} 删除 tag 以测 KeyError）。
    if extra:
        for key, value in extra.items():
            if value is None and key in message:
                message.pop(key, None)
            else:
                message[key] = value
    # callback 仅在调用方给出非 None 时写入；空字符串、0 仍写入以验证 if callback 的真值分支。
    if callback is not None:
        message["callback"] = callback
    # padding 生成确定性字符串字段，用于逼近 UDP 载荷上限的边界测试。
    if padding > 0:
        message["pad"] = "A" * padding
    # 紧凑 JSON + UTF-8：上游 data.decode() 与 json.loads 可直接解析该字节串。
    raw = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 构造阶段按 IPv4 UDP 上限校验，超限抛 E_FRAME(3)，不尝试发送。
    ensure_datagram_size(raw)
    return raw


def fragment_note(data_len: int) -> str:
    """返回只用于自检输出的长度说明：超过 1472 字节会触发 IPv4 分片或 DF 丢包。"""
    # 标准以太网 MTU 1500 减去 IPv4 头 20 与 UDP 头 8，单包不分片上限为 1472 字节。
    if data_len <= 1472:
        return "single_ip_packet"
    return "ip_fragment_or_df_drop"
```

条件：见卡头前提；`build_beacon_datagram` 只构造内存字节串，不发送；`padding=65000` 生成的示例仍在 IPv4 65507 字节上限内，`padding=66000` 超限抛 `E_FRAME`(3)；`<C2_HOST>` 为回环 IP 时数据报不触发 DNS 查询，改用 `.test` 域名则由 agent 侧解析器先行解析。
检测/噪声：无独立真实行为；若将这些字节串用于真实发送，抓包会看到一个 UDP 数据报内含完整明文 JSON 对象，字段名 `tag`/`paw`/`executors`/`callback` 可直接由载荷内容读取，没有 TLS/自定义帧头可掩盖。

### 8. 自检场景一：正常链路、无回执与 tag 不匹配

本段实现自检前半部分：`deliver` 按顺序把数据报交给 `Handler.datagram_received` 并等待任务结束；`check_normal_flow` 覆盖带 callback 的完整链路、无 callback、空字符串 callback、未知 tag，以及 `app.contact.udp` 切分与 `ContactModel.start/stop`，用断言固定字段规范化、`roger` 目标与不匹配时的静默行为。

```python
# udp_contact_check.py 第 8/11 段：自检场景一（正常链路、无回执与 tag 不匹配）

async def deliver(handler: Handler, items: list[tuple[bytes, tuple[str, int]]]) -> None:
    """按给定顺序把数据报交给 Handler.datagram_received，并等待全部任务完成。"""
    # Handler 同步返回，任务在事件循环中排队；drain 保证断言前所有处理结束。
    for payload, addr in items:
        handler.datagram_received(payload, addr)
    await handler.drain()


async def check_normal_flow(cfg: Config) -> dict[str, Any]:
    """场景 1–5：带 callback 的正常 beacon、无 callback、空 callback、未知 tag 与启动配置。"""
    # 场景 1：带 callback 字符串端口，完整走通 tag 匹配 -> Handle.run -> 心跳 -> roger。
    service = FakeContactService()
    sender = RogerSender()
    handler = Handler({"contact_svc": service}, sender)
    beacon = build_beacon_datagram(
        paw=cfg.agent_paw, executors="sh,psh,", callback=str(cfg.callback_port)
    )
    await deliver(handler, [(beacon, ("127.0.0.1", 51000))])
    # 断言 1：心跳字段已规范化，callback 被移除且 contact 被强制置为 udp。
    assert not handler.errors, handler.errors
    assert len(service.heartbeats) == 1
    heartbeat = service.heartbeats[0]["kwargs"]
    assert heartbeat["paw"] == cfg.agent_paw
    assert heartbeat["platform"] == "linux"
    assert heartbeat["executors"] == ["sh", "psh"]
    assert heartbeat["contact"] == "udp"
    assert "callback" not in heartbeat
    # 断言 2：roger 只发 1 包，目标是来源 IP（caller）+ callback 端口，载荷固定 5 字节。
    assert len(sender.sent) == 1
    sent = sender.sent[0]
    assert sent["family"] == socket.AF_INET
    assert sent["type"] == socket.SOCK_DGRAM
    assert sent["addr"] == ("127.0.0.1", cfg.callback_port)
    assert sent["payload"] == b"roger"
    # 场景 2：无 callback 字段时心跳照常，不创建回执。
    service_no_cb = FakeContactService()
    sender_no_cb = RogerSender()
    handler_no_cb = Handler({"contact_svc": service_no_cb}, sender_no_cb)
    beacon_no_cb = build_beacon_datagram(paw=cfg.agent_paw, executors="sh", callback=None)
    await deliver(handler_no_cb, [(beacon_no_cb, ("127.0.0.1", 51001))])
    assert not handler_no_cb.errors
    assert len(service_no_cb.heartbeats) == 1
    assert service_no_cb.heartbeats[0]["kwargs"]["executors"] == ["sh"]
    assert sender_no_cb.sent == []
    # 场景 3：callback 为空字符串属于假值，同样不回执但字段已被 pop。
    service_empty_cb = FakeContactService()
    sender_empty_cb = RogerSender()
    handler_empty_cb = Handler({"contact_svc": service_empty_cb}, sender_empty_cb)
    beacon_empty_cb = build_beacon_datagram(paw=cfg.agent_paw, executors="sh,", callback="")
    await deliver(handler_empty_cb, [(beacon_empty_cb, ("127.0.0.1", 51002))])
    assert not handler_empty_cb.errors
    assert len(service_empty_cb.heartbeats) == 1
    assert "callback" not in service_empty_cb.heartbeats[0]["kwargs"]
    assert sender_empty_cb.sent == []
    # 场景 4：tag 不是 beacon 时列表推导无匹配，心跳与回执均不发生，也不记录错误。
    service_unknown = FakeContactService()
    sender_unknown = RogerSender()
    handler_unknown = Handler({"contact_svc": service_unknown}, sender_unknown)
    beacon_unknown = build_beacon_datagram(
        paw=cfg.agent_paw, executors="sh", callback=str(cfg.callback_port), tag="other"
    )
    await deliver(handler_unknown, [(beacon_unknown, ("127.0.0.1", 51003))])
    assert not handler_unknown.errors
    assert service_unknown.heartbeats == []
    assert sender_unknown.sent == []
    # 场景 5：app.contact.udp 切分与 local_addr 端口字符串；IPv6 多冒号被拒绝。
    addr, port_text = split_app_contact_udp(f"{cfg.c2_host}:{cfg.udp_contact_port}")
    assert addr == cfg.c2_host and port_text == str(cfg.udp_contact_port)
    contact = ContactModel(cfg)
    transport = await contact.start()
    assert transport["local_addr"] == (cfg.c2_host, str(cfg.udp_contact_port))
    contact.stop()
    assert contact.transport is None
    try:
        split_app_contact_udp("::1:7011")
        raise AssertionError("IPv6 地址应因多冒号被 split 拒绝")
    except CheckError as exc:
        assert exc.code == EXIT_ARG and exc.short == "E_ARG"
    # 返回场景统计供汇总输出，不含配置原文或载荷正文。
    return {
        "normal_heartbeats": 1,
        "normal_roger": 1,
        "no_callback_roger": 0,
        "empty_callback_roger": 0,
        "unknown_tag_heartbeats": 0,
    }
```

条件：仅已授权隔离靶场或本机离线解释器运行；`check_normal_flow` 只操作内存对象、不打开 socket、不读写业务文件；任何断言失败抛 `AssertionError` 由 `main` 按未预期异常处理（退出 2，`E_INTERNAL`）。
检测/噪声：本段不产生网络包与监听端口；若把脚本保存到磁盘，Windows 可能产生 Sysmon 11（FileCreate），Linux 可能产生文件创建审计；`stderr` 出现模型自产的 JSONL 事件。

### 9. 自检场景二：畸形报文、非法 callback、executors 类型与多 Handle 副作用

本段覆盖失败分支：UTF-8/JSON 错误、缺 `tag`、`executors` 为列表、`callback` 非数字字符串、`callback` 端口越界、`executors` 缺失得到空列表，以及给 `Handler.handles` 放入两个 handler 后 `message.pop('tag')` 被重复求值引发的 `KeyError`；所有失败都只进入 `handler.errors`，不触发心跳或回执。

```python
# udp_contact_check.py 第 9/11 段：自检场景二（失败分支、executors 类型与多 Handle 副作用）

async def check_failure_branches(cfg: Config) -> dict[str, Any]:
    """场景 6–10：畸形报文、非法 callback、executors 缺失/非字符串与多 Handle 副作用。"""
    # 场景 6：畸形 UTF-8、非法 JSON、缺 tag、executors 为 list 全部只记错误、不触发心跳。
    service = FakeContactService()
    sender = RogerSender()
    handler = Handler({"contact_svc": service}, sender)
    malformed = [
        (b"{not-json", ("127.0.0.1", 52000)),
        (b"\xff\xfe", ("127.0.0.1", 52001)),
        (build_beacon_datagram(cfg.agent_paw, extra={"tag": None}), ("127.0.0.1", 52002)),
        (build_beacon_datagram(cfg.agent_paw, executors=["sh"], callback=cfg.callback_port),
         ("127.0.0.1", 52003)),
    ]
    # 连续投递四条数据报，各自由独立任务处理；drain 等全部异常写入 errors。
    for payload, addr in malformed:
        handler.datagram_received(payload, addr)
    await handler.drain()
    # 四条失败数据报都未到达 handle_heartbeat；每条各产生一次 error 记录。
    assert len(service.heartbeats) == 0
    assert sender.sent == []
    assert len(handler.errors) == 4
    # 场景 7：callback 非数字时心跳已先完成，随后 int(callback) 失败，roger 不发送。
    service_bad_cb = FakeContactService()
    sender_bad_cb = RogerSender()
    handler_bad_cb = Handler({"contact_svc": service_bad_cb}, sender_bad_cb)
    bad_cb = build_beacon_datagram(cfg.agent_paw, executors="sh", callback="not-a-port")
    await deliver(handler_bad_cb, [(bad_cb, ("127.0.0.1", 52004))])
    assert len(service_bad_cb.heartbeats) == 1
    assert sender_bad_cb.sent == []
    assert len(handler_bad_cb.errors) == 1
    # 场景 8：callback 端口越界（70000）时 int() 成功，发送模型抛 OSError 并被捕获。
    service_range = FakeContactService()
    sender_range = RogerSender()
    handler_range = Handler({"contact_svc": service_range}, sender_range)
    out_of_range = build_beacon_datagram(cfg.agent_paw, executors="sh", callback="70000")
    await deliver(handler_range, [(out_of_range, ("127.0.0.1", 52005))])
    assert len(service_range.heartbeats) == 1
    assert sender_range.sent == []
    assert len(handler_range.errors) == 1
    # 场景 9：executors 缺失按空字符串处理得到 []；Handle.run 不报错。
    service_missing = FakeContactService()
    handler_missing = Handler({"contact_svc": service_missing}, RogerSender())
    missing_exec = build_beacon_datagram(cfg.agent_paw, executors=None, callback=None)
    await deliver(handler_missing, [(missing_exec, ("127.0.0.1", 52006))])
    assert not handler_missing.errors
    assert service_missing.heartbeats[0]["kwargs"]["executors"] == []
    # 场景 10：两个 Handle 时列表推导第二次比较会再次 pop('tag')，触发 KeyError，无心跳。
    service_multi = FakeContactService()
    handler_multi = Handler(
        {"contact_svc": service_multi}, RogerSender(),
        handles=[Handle("beacon"), Handle("other")],
    )
    multi_beacon = build_beacon_datagram(cfg.agent_paw, executors="sh", callback=None)
    await deliver(handler_multi, [(multi_beacon, ("127.0.0.1", 52007))])
    assert service_multi.heartbeats == []
    assert len(handler_multi.errors) == 1
    # 返回失败分支统计用于 stdout 摘要。
    return {
        "failure_datagrams": 4,
        "callback_errors": 2,
        "missing_executors_ok": 1,
        "multi_handle_errors": 1,
    }
```

条件：见卡头前提；本段全部在内存中执行，`executors` 为列表时按上游 `.split` 抛 `AttributeError`，`callback` 非数字抛 `ValueError`、端口 70000 在模型发送器中抛 `OSError`，三者都被 `handle_msg` 的 `except Exception` 接收并记 `datagram.error`（DEBUG）；多 Handle 场景只用于说明固定提交 `handles` 仅一个元素这一前提，不改变上游源码。
检测/噪声：无独立真实行为；失败分支只在 `--log-level DEBUG` 时输出 `datagram.error`，默认 `INFO` 下 `stderr` 不显示异常明细，这与上游 `self.log.debug(e)` 的低可见性一致。

### 10. 自检场景三：重复、并发重排、数据报大小边界与非法配置拒绝

本段验证 UDP 无语义保证与配置校验：同一数据报重复投递会两次触发心跳与两次回执（无去重），先投慢 paw 再投快 paw 时独立任务可因 `handle_heartbeat` 中的 `await` 重排完成顺序；同时检查 IPv4/IPv6 载荷上限常量、65000 字节填充可构造而 66000 字节被 `E_FRAME` 拒绝，并验证公网 IPv4、越界端口与非法 paw 被 `validate_values` 统一按 `E_ARG` 拒绝。

```python
# udp_contact_check.py 第 10/11 段：自检场景三（重复/并发重排、大小边界与配置拒绝）

async def check_udp_semantics_and_limits(cfg: Config) -> dict[str, Any]:
    """场景 11–14：重复与逆序不幂等、并发任务可重排、数据报大小边界与非法配置拒绝。"""
    # 场景 11：重复数据报不做去重，两次都触发心跳与两次 roger。
    service_dup = FakeContactService()
    sender_dup = RogerSender()
    handler_dup = Handler({"contact_svc": service_dup}, sender_dup)
    dup_beacon = build_beacon_datagram(
        cfg.agent_paw, executors="sh", callback=str(cfg.callback_port)
    )
    dup_addr = ("127.0.0.1", 52008)
    await deliver(handler_dup, [(dup_beacon, dup_addr), (dup_beacon, dup_addr)])
    assert len(service_dup.heartbeats) == 2
    assert len(sender_dup.sent) == 2
    # 场景 12：先送慢 paw 再送快 paw，独立任务在 handle_heartbeat 的 await 处可重排。
    service_order = FakeContactService(delays={"slowpaw": 0.02, "fastpaw": 0.0})
    handler_order = Handler({"contact_svc": service_order}, RogerSender())
    slow = build_beacon_datagram("slowpaw", executors="sh", callback=None)
    fast = build_beacon_datagram("fastpaw", executors="sh", callback=None)
    await deliver(handler_order, [
        (slow, ("127.0.0.1", 52009)),
        (fast, ("127.0.0.1", 52010)),
    ])
    ordered_paws = [entry["kwargs"]["paw"] for entry in service_order.heartbeats]
    assert ordered_paws == ["fastpaw", "slowpaw"]
    # 场景 13：数据报大小边界与 IPv6 常量；65000 字节填充在 IPv4 上限内，66000 被拒绝。
    near_max = build_beacon_datagram(cfg.agent_paw, padding=65000)
    assert len(near_max) <= UDP_PAYLOAD_MAX_V4
    assert UDP_PAYLOAD_MAX_V6 == 65527
    try:
        build_beacon_datagram(cfg.agent_paw, padding=66000)
        raise AssertionError("超过 65507 字节应被 E_FRAME 拒绝")
    except CheckError as exc:
        assert exc.code == EXIT_VERIFY and exc.short == "E_FRAME"
    # 场景 14：配置校验拒绝公网 IPv4、越界端口与非法 paw，统一 E_ARG(1)。
    bad_configs = [
        {"c2_host": "8.8.8." + "8", "udp_contact_port": 7011, "callback_port": 7013,
         "agent_paw": "labpaw01", "log_level": "INFO"},
        {"c2_host": "127.0.0.1", "udp_contact_port": 70000, "callback_port": 7013,
         "agent_paw": "labpaw01", "log_level": "INFO"},
        {"c2_host": "127.0.0.1", "udp_contact_port": 7011, "callback_port": 7013,
         "agent_paw": "bad paw", "log_level": "INFO"},
    ]
    for bad_values in bad_configs:
        try:
            validate_values(bad_values)
            raise AssertionError("非法配置应被 E_ARG 拒绝")
        except CheckError as exc:
            assert exc.code == EXIT_ARG and exc.short == "E_ARG"
    # 返回 UDP 语义与大小测试统计，不包含数据报正文（near_max 只保留长度）。
    return {
        "duplicate_heartbeats": 2,
        "reordered_paw": ",".join(ordered_paws),
        "near_max_bytes": len(near_max),
        "fragment_note": fragment_note(len(near_max)),
        "max_v4": UDP_PAYLOAD_MAX_V4,
        "max_v6": UDP_PAYLOAD_MAX_V6,
    }
```

条件：见卡头前提；本段全部在内存中执行，场景 12 依赖事件循环里 `asyncio.sleep(0.02)` 的短延迟体现重排，不依赖网络时序；场景 13 的 65000/66000 字节为构造字符串长度，不发送；场景 14 直接调用校验函数，不改进程环境变量或配置文件。
检测/噪声：无独立真实行为；`heartbeat.sent` 会在重复与重排场景中多次出现，均为模型自产日志；65000 字节数据报若在真实网络中以标准 MTU 发送，会触发 IPv4 分片或 DF 丢包，自检输出用 `fragment_note` 提示该观察。

### 11. 自检汇总、命令行入口与异常兜底

本段把三组离线场景串成 `build_selfcheck_report`，实现 `run` 的配置合并、日志初始化、`config.loaded`/`config.unknown_field` 记录与固定 `stdout` 摘要，并在 `main` 中按 D02 统一捕获 `CheckError` 与未预期异常，输出 `fatal` JSONL 并返回 0–4 退出码。

```python
# udp_contact_check.py 第 11/11 段：自检汇总、命令行入口与异常兜底

def build_selfcheck_report(cfg: Config) -> dict[str, Any]:
    """运行全部离线场景并返回统计；不打开 socket、不绑定端口、不进行真实网络交互。"""
    # 两次 asyncio.run 各自创建独立事件循环，场景间不共享 Handler/服务实例。
    normal = asyncio.run(check_normal_flow(cfg))
    failures = asyncio.run(check_failure_branches(cfg))
    semantics = asyncio.run(check_udp_semantics_and_limits(cfg))
    return {"normal": normal, "failures": failures, "semantics": semantics}


def print_usage() -> None:
    """打印命令行用法；只在 --help 时输出到 stdout。"""
    print(
        "usage: udp_contact_check.py [--config PATH] [--c2-host HOST] "
        "[--udp-contact-port PORT] [--callback-port PORT] [--agent-paw PAW] "
        "[--log-level LEVEL] [--selftest] [--help]"
    )


def run(argv: list[str]) -> int:
    """解析参数、合并配置、设置日志并运行离线自检；返回 D02 退出码 0–4。"""
    opts = parse_args(argv)
    # --help 在任何配置读取前返回，保证坏配置不会阻塞查看用法。
    if opts["help"]:
        print_usage()
        return EXIT_OK
    cfg, sources, unknown_fields = resolve_config(opts)
    # 先设置最终日志阈值，后续 config.loaded 与场景事件才按正确级别过滤。
    set_log_level(cfg.log_level)
    if unknown_fields:
        # 未知 JSON 字段只列字段名（最多 8 个），不打印字段值，符合 D02 第 3.1 节。
        names = ",".join(unknown_fields[:8])
        emit_log(
            "WARN", "config.unknown_field", 0, "unknown config fields ignored",
            err=f"ignored: {names}",
        )
    # 配置摘要只含最终地址、端口、paw 与是否加载 JSON，不含令牌或密钥。
    emit_log(
        "INFO", "config.loaded", 0,
        f"config loaded: host={cfg.c2_host} udp_contact_port={cfg.udp_contact_port} "
        f"callback_port={cfg.callback_port} paw={cfg.agent_paw} json_loaded={cfg.json_loaded}",
    )
    # 来源标记只在 DEBUG 级别输出，方便排查 CLI/环境变量/JSON/默认值哪一层生效。
    source_text = ",".join(f"{key}={sources[key]}" for key in sorted(sources))
    emit_log("DEBUG", "config.sources", 0, f"config sources: {source_text}")
    report = build_selfcheck_report(cfg)
    normal = report["normal"]
    failures = report["failures"]
    semantics = report["semantics"]
    # stdout 输出固定摘要，便于脚本比对；具体事件写 stderr 的 JSON Lines。
    print(
        f"contact_udp check: host={cfg.c2_host} udp_port={cfg.udp_contact_port} "
        f"callback_port={cfg.callback_port} paw={cfg.agent_paw}"
    )
    print(
        f"normal flow: heartbeats={normal['normal_heartbeats']} roger={normal['normal_roger']} "
        f"no_callback_roger={normal['no_callback_roger']} "
        f"unknown_tag_heartbeats={normal['unknown_tag_heartbeats']}"
    )
    print(
        f"failure branches: bad_datagrams={failures['failure_datagrams']} "
        f"callback_errors={failures['callback_errors']}"
    )
    print(
        f"udp semantics: duplicate_heartbeats={semantics['duplicate_heartbeats']} "
        f"reordered_paw={semantics['reordered_paw']}"
    )
    print(
        f"size limits: ipv4_max={semantics['max_v4']} ipv6_max={semantics['max_v6']} "
        f"near_max_bytes={semantics['near_max_bytes']} note={semantics['fragment_note']}"
    )
    print("no socket opened: 1")
    emit_log("INFO", "selfcheck.ok", 0, "offline contact_udp self-check passed (no socket opened)")
    print("self-check ok")
    return EXIT_OK


def main(argv: list[str]) -> int:
    """入口：捕获受控错误与未预期异常，统一写 fatal JSONL 并返回 D02 退出码。"""
    try:
        return run(argv)
    except CheckError as exc:
        # 受控错误按自带 code/shortCode 输出 fatal，不输出配置原文或载荷。
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，归 E_INTERNAL(2)
        # 未预期异常按 E_INTERNAL(2) 处理；只记类型，不打印可能含路径的异常栈。
        emit_log(
            "ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
            err=f"E_INTERNAL: {type(exc).__name__}",
        )
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`--help` 不读配置、不运行自检并退出 0；正常 `--selftest` 只执行内存场景并输出 7 行摘要（末行 `self-check ok`）与 `stderr` JSONL；显式配置不存在、参数错误或校验失败退出 1（`E_ARG`），JSON/类型错误退出 3（`E_JSON`/`E_VERIFY`），配置权限拒绝退出 4（`E_PERM`），断言失败等未预期异常退出 2（`E_INTERNAL`）。
检测/噪声：`--help` 与自检成功均不产生网络连接与监听端口；若把脚本保存到磁盘，可能产生文件创建审计或 Sysmon 11；`fatal` 日志只含短码与简短说明，不含配置原文或数据报正文。

## 预期行为与失败分支

正常链路（上游固定提交）：`Contact.__init__` 创建 `Handler`，其 `handles` 初始为 `[Handle(tag='beacon')]`；`Contact.start` 读取 `app.contact.udp`（上游 `conf/default.yml` 第 25 行为 `0.0.0.0:7011`，靶场示例 `127.0.0.1:7011`），`udp.split(':')` 得到 `addr='127.0.0.1'`、`port='7011'`（字符串），以 `local_addr=(addr, port)` 调用 `loop.create_datagram_endpoint(lambda: self.handler, ...)` 并把返回的 transport 存入 `self.transport`。agent 把一个完整 UTF-8 JSON 对象放进单个 UDP 数据报（至少含 `tag='beacon'`、`paw`、`platform`、`executors` 逗号字符串，可选 `callback`），发到 `<UDP_CONTACT_PORT>`。`Handler.datagram_received` 为该数据报创建 `handle_msg` 任务；任务 `json.loads(data.decode())`，在列表推导中 `message.pop('tag')` 与唯一 handle 的 `beacon` 比较，命中后调用 `Handle.run`：`callback` 被 `pop` 出、`executors` 按逗号拆成去空列表、`contact` 设为 `'udp'`，随后 `await contact_svc.handle_heartbeat(**message)`（已有 agent 更新字段与保存 `results` 并取待发指令，新 agent 生成 6 位小写 paw 并加入 operation；返回值被 `h_beacon.py` 丢弃）。若 `callback` 为真值，再新建 `AF_INET`/`SOCK_DGRAM` 套接字并 `sendto(b'roger', (addr[0], int(callback)))` 发 1 个 5 字节数据报，不等待也不关闭；否则不回任何包。整个 UDP 响应没有 `paw`/`sleep`/`watchdog`/`instructions` 字段，正常链路看不到指令下行。

| 情况 | 预期行为或失败结果 | 源码依据 |
| --- | --- | --- |
| 数据报非 UTF-8（非法字节/截断多字节） | `data.decode()` 抛 `UnicodeDecodeError`，被 `handle_msg` 的 `except Exception` 捕获，只写 `udp_handler` DEBUG 日志；无响应、进程不退出 | `contact_udp.py` 第 42、45–46 行 |
| 数据报 UTF-8 但 JSON 语法非法 | `json.loads` 抛 `JSONDecodeError`，同上只写 DEBUG 日志；不尝试修复或回包 | `contact_udp.py` 第 42、45–46 行 |
| JSON 顶层为数组/字符串/数字/布尔/`null` | 下一行 `message.pop('tag')` 抛 `AttributeError`/`TypeError`，只写 DEBUG 日志，不调用心跳 | `contact_udp.py` 第 43–46 行 |
| JSON 对象缺 `tag` 字段 | `message.pop('tag')` 抛 `KeyError`，只写 DEBUG 日志；无响应 | `contact_udp.py` 第 43、45–46 行 |
| `tag` 不是 `beacon`（如 `ping`、大写 `Beacon`） | 列表推导无匹配，消息被静默丢弃，不调用心跳、不回包、通常也不留日志（大小写敏感） | `contact_udp.py` 第 34–36、43–44 行 |
| `handles` 含多个 Handle | 列表推导条件里 `message.pop('tag')` 每比较一次就执行一次：首个元素匹配后 `tag` 被移除，第二个元素比较抛 `KeyError`，被捕获后所有 handler 都不执行；固定提交只有一个 handle，不触发 | `contact_udp.py` 第 34–36、43–46 行（静态推导） |
| `executors` 缺失 | `message.get('executors', '').split(',')` 从空串得到 `[]`，心跳照常 | `h_beacon.py` 第 12 行 |
| `executors` 为 `null`、数组、对象或数字 | `.split` 抛 `AttributeError`，只写 DEBUG 日志；心跳未调用，`callback` 已先被 pop，但 `callback` 尚未处理故不会回执 | `h_beacon.py` 第 11–12 行；`contact_udp.py` 第 45–46 行 |
| `executors` 含空段或首尾逗号（如 `sh,,psh,`） | 过滤空段得到 `['sh', 'psh']`，心跳正常 | `h_beacon.py` 第 12 行 |
| `callback` 缺失、`null`、`""` 或数字 `0` | `message.pop('callback', None)` 得到假值，`if callback:` 不成立，不发送 `roger`；`callback` 不进入心跳 kwargs | `h_beacon.py` 第 11、16–18 行 |
| `callback` 为非数字字符串（如 `"not-a-port"`） | 心跳已经完成，随后 `int(callback)` 抛 `ValueError`，被外层捕获只写 DEBUG 日志；不发送 `roger` | `h_beacon.py` 第 11、14、18 行；`contact_udp.py` 第 45–46 行 |
| `callback` 可转整数但超出 1–65535（如 `"70000"`、`"0"`、负数） | 端口在 `socket(AF_INET)` 已创建之后交给 `sendto`，系统抛 `OSError`/`OverflowError`，被捕获只写 DEBUG 日志；套接字未显式关闭，依赖回收 | `h_beacon.py` 第 17–18 行；`contact_udp.py` 第 45–46 行 |
| 数据报来源为 IPv6 地址但回执套接字为 `AF_INET` | `socket(AF_INET)` 向 IPv6 caller 发送时抛地址族/目标错误，被捕获只写 DEBUG 日志；服务监听若为 IPv6 且 `app.contact.udp` 用 `host:port` 单冒号格式本身也受限 | `h_beacon.py` 第 17–18 行；`contact_udp.py` 第 21 行 |
| 回执目标不可达或 `roger` 丢失 | 无连接 UDP 的 `sendto` 通常只在本地返回，不保证对端收到；不重传、不等 ACK；对端 ICMP port unreachable 对未连接套接字通常不反馈给 `sendto`；服务端不记录投递结果 | `h_beacon.py` 第 16–18 行；RFC 768 |
| `handle_heartbeat` 内部抛出异常（如数据库/对象构造失败或非预期 kwargs） | 异常向上冒泡到 `handle_msg` 的 `except Exception`，只写 DEBUG 日志；不发送 `roger`，本次心跳不返回指令 | `h_beacon.py` 第 14 行；`contact_udp.py` 第 45–46 行；`contact_svc.py` 第 57–93 行 |
| 同一数据报重复到达 | 无序列号/去重/事务：每个数据报独立建任务，重复会重复调用 `handle_heartbeat`，有 `callback` 时也重复发送 `roger` | `contact_udp.py` 第 39–47 行；`h_beacon.py` 第 14–18 行 |
| 数据报乱序或任务并发 | 无序号与排序保证；每数据报 `create_task`，任务在 `await handle_heartbeat` 处交错，心跳完成顺序可能与到达顺序不同；`create_task` 返回值未保存引用 | `contact_udp.py` 第 39–47 行；`h_beacon.py` 第 14 行 |
| 数据报在网络中丢失 | UDP 不重传，服务端无超时表、无 ack 帧；丢失完全静默，agent 侧需自行重发或下一轮重试 | `contact_udp.py` 全文无重传逻辑；RFC 768 |
| 单个数据报载荷超 UDP 上限（IPv4 65507 / IPv6 65527 字节）或超 MTU 1472 字节 | 上游不做应用层长度校验；超 IP 上限无法作为单个 UDP 数据报发送，超 MTU 会触发 IP 分片（DF 置位时可能被丢弃）；服务端只处理内核交付到 `datagram_received` 的完整数据报 | `contact_udp.py` 第 39–42 行；RFC 768 |
| `app.contact.udp` 缺冒号、多冒号（含 IPv6 字面量）或空段 | `Contact.start` 内 `udp.split(':')`/解包抛 `ValueError`；由于 `_start_c2_channel` 用 `create_task(contact.start())` 不 await，异常留在未取回的任务中，监听未建立 | `contact_udp.py` 第 20–22 行；`contact_svc.py` 第 35–40、161–164 行 |
| 调用 `Contact.stop` | `transport.close()` 关闭监听，已创建的处理任务继续；不向 agent 发终止通知，agent 下一轮心跳无响应（可能看到 ICMP port unreachable，取决于操作系统与套接字） | `contact_udp.py` 第 24–26 行；`contact_svc.py` 第 42–48、171–173 行 |
| 自检脚本参数/配置错误 | `--help` 退出 0；未知参数/缺值/空值/非整数命令行端口/显式配置不存在/校验失败退出 1（`E_ARG`）；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符或环境变量端口非整数退出 3（`E_VERIFY`）；配置权限拒绝退出 4（`E_PERM`）；断言失败等未预期异常退出 2（`E_INTERNAL`） | 本卡自检单元 `parse_args`/`load_config_file`/`collect_layers`/`validate_values`/`main` |

自检脚本的期望 `stdout`（写卡时只做静态核对，未在本机执行，实际输出以本地运行为准；行内数字为示例输入 `127.0.0.1`/`7011`/`7013`/`labpaw01` 的结果）：

```text
contact_udp check: host=127.0.0.1 udp_port=7011 callback_port=7013 paw=labpaw01
normal flow: heartbeats=1 roger=1 no_callback_roger=0 unknown_tag_heartbeats=0
failure branches: bad_datagrams=4 callback_errors=2
udp semantics: duplicate_heartbeats=2 reordered_paw=fastpaw,slowpaw
size limits: ipv4_max=65507 ipv6_max=65527 near_max_bytes=65082 note=ip_fragment_or_df_drop
no socket opened: 1
self-check ok
```

`near_max_bytes` 由 JSON 字段长度决定（示例 `padding=65000` 时 `{"tag":"beacon","paw":"labpaw01","platform":"linux","executors":"sh,psh","pad":"AAAA…"}` 共 65082 字节，写卡时只静态计算、未运行确认）；`stderr` 包含 `config.loaded`、多条 `datagram.*`、`heartbeat.sent`、`callback.roger`、`selfcheck.ok` 等 JSON Lines，默认 `INFO` 不显示 `datagram.error` 与 `config.sources`。

## 对应检测观测

以下观测点按 `contact_udp.py`、`h_beacon.py` 源码字段、库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与网络/主机日志资料整理；本卡只在库内固定提交上做文档核对，**未在隔离靶场实际发送 UDP 报文或采集遥测**，专用规则名、阈值与字段版本差异写在对应条目中，未入库部分标注「写卡时回填」。误报基线需在靶场采集正常 UDP 流量后确定。

### 网络流量与主机关联

- **单个数据报承载完整明文 JSON、无连接短交互**。与 HTTP 接触点的 Base64 JSON 不同，`contact_udp` 直接 `json.loads(data.decode())`：抓包/NetFlow 中看到的是发往 `<C2_HOST>:<UDP_CONTACT_PORT>`（上游默认 UDP 7011）的一个 UDP 数据报，载荷通常以 `{` 开头，可读字段有 `tag`（应为 `beacon`）、`paw`、`platform`、`executors`（逗号字符串，如 `sh,psh`）、可选 `callback`（端口文本或数字），若 agent 提交结果还会带 `results` 数组。没有 TCP 三次握手、TLS 记录层、HTTP 请求行/头、自定义帧头或长度前缀；一个数据报就是一条消息，无需重组。默认链路可只有一个方向的一个包；带 `callback` 时出现第二个 UDP 数据报，载荷固定 5 字节 ASCII `roger`。抓包即便只捕获到其中一个包，也可从明文 JSON 键判断协议归属；把 `contact_udp` 的报文与浏览器/QUIC/STUN 等正常 UDP 混在一起时，应以载荷结构、端口与进程关联判断，不要只靠“UDP 小包”这一弱特征。
- **可选 `roger` 单包回执与独立源端口**。`h_beacon.py` 第 16–18 行在 `if callback:` 为真时**新建** `AF_INET`/`SOCK_DGRAM` 套接字向 `(caller, int(callback))` 发送 `b'roger'`，不是复用监听 transport，因此抓包/NetFlow 中该回执的**源端口是操作系统分配的临时端口，不是 `<UDP_CONTACT_PORT>`**，目的 IP 是发送 beacon 的来源 IP，目的端口来自消息 `callback`；回执长度 5 字节、无重传、无连接状态清理（`sendto` 后未显式 close）。若 `callback` 指向的端口无监听，ICMP port unreachable 或防火墙拒绝可能出现在网络日志；服务端本地无投递确认日志。检测上应把「内网主机 → 服务器 UDP 7011 的单包 JSON」与「数毫秒内服务器临时端口 → 该主机 `callback` 端口的 5 字节 UDP」按时间/主机对关联，不能把 `roger` 误认为独立服务；`callback` 缺失时只有单向包。误报面包括 NTP（123）、DNS（53）、mDNS/SSDP、QUIC（UDP 443）、STUN/VoIP、监控探针等常见 UDP，应先用端口白名单与载荷特征排除。
- **NetFlow / 防火墙与主机 DNS-无关出站**。NetFlow v5/v9/IPFIX 通常按五元组汇总 UDP 流，可见 `src/dst IP`、`src/dst port`、`protocol=17`、`packets`、`octets`、`start/end` 或 `duration`；单个 beacon 可能表现为仅 1 个包的短流，带回执时为两个方向的 1 包计数（且回执是不同的源端口流），部分导出器对单包 UDP 的采样或流老化会漏记，需以抓包或 `conn.log` 交叉验证；重复 beacon 在同一五元组上会相加计数，观测窗口应覆盖 agent 自身心跳周期（`contact_udp` 不返回 `sleep`，周期由 agent 侧循环与配置决定，不能假定固定秒数；`conf/agents.yml` 第 5–6 行为默认 `sleep_min: 30`、`sleep_max: 60`，只作 Caldera 一般默认参考）。若 `<C2_HOST>` 为 IP 字面量（本卡默认 `127.0.0.1`），发出该 UDP 前通常没有 DNS 查询，`dns.log` 无对应 `query`/`answers`，Windows Sysmon 22（DnsQuery）也没有记录；若 `<C2_HOST>` 改为 `.test` 域名，agent 首次解析时才会出现 DNS 查询。这种「非 53 端口的周期 UDP + 无对应 DNS 解析」的组合比单独看 UDP 更有判别力。道理同 [读取 Zeek conn.log 的方向、字节与缺口字段](../../../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)：`conn.log` 关注 `proto=udp`、`id.orig_h/id.resp_h`、`id.orig_p/id.resp_p`、`orig_pkts/resp_pkts`、`orig_bytes/resp_bytes`、`duration`、`conn_state`、`history`（UDP 的 `history` 字符与 `conn_state` 取值随 Zeek 版本和单向/双向观察变化，需现场核对）；`roger` 因源端口为临时端口会落在另一条连接记录中。Windows 主机侧可查过滤平台审核事件 5156（允许连接）/5157（阻止连接，需开启 WFP 审核）的事件字段（方向、协议 UDP、源/目标地址与端口、进程路径）以及 Windows 防火墙日志（若启用 `pfirewall.log`，记录 action/protocol/src/dst/ports/size）；Sysmon 3（NetworkConnect）对 UDP 的覆盖取决于 Sysmon 版本与配置，默认配置下不是所有 UDP 都记录，必须先在目标环境核对基线，参考 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。Linux 侧用 auditd/`ss -unp`/eBPF 观察到 Python 服务端进程绑定 UDP 7011 或客户端进程向远端 UDP 端口调用 `sendto`/`sendmmsg` 才有进程归因。
- **服务端/客户端应用日志**。Caldera 固定提交的 UDP 路径默认不写成功日志：`Contact.__init__` 创建 `contact_udp` 日志器，但 `start`/`stop` 中未使用；`Handler` 用 `udp_handler` 日志器，只有 `datagram_received` 的 `except Exception` 执行 `self.log.debug(e)`（第 45–46 行）。真正的心跳记录来自 `contact_svc`（`contact_svc.py` 第 65、67–68、85 行）：DEBUG 级 `Incoming udp beacon from <paw>`、`Received result for link <id> from agent <paw> via contact udp`、`First time udp beacon from <paw>`，以及 `report` 装饰器把 `paw`/解码后的指令/时间写入内存 `self.report['UDP']`（第 16–24 行，重启丢失，不等于磁盘审计）。这些是 Python `logging` 文本行，不是 D02 JSON Lines；默认日志级别为 INFO 时不会出现上述 DEBUG 心跳/异常明细，是否落盘取决于部署的 logging 配置（库内未归档 `app_svc` 日志配置）。若在隔离靶场启用 DEBUG，可用 `udp_handler` 异常日志定位格式错误的 UDP 探测；但不要把它当作完整访问日志。
- **主机与 ATT&CK 回填**。`contact_udp` 服务端本身在收到数据报时不创建进程、不写文件、不改注册表，只在内存中更新 agent/结果；主机侧可见性主要来自 Python 进程的 UDP 网络绑定/收发（Linux `ss -lunp`/auditd、Windows 防火墙 5156 或 Sysmon 3，取决于采集能力）以及随后 ability 执行的动作。ATT&CK 对应 **`T1095` Non-Application Layer Protocol**（Command and Control 战术，<https://attack.mitre.org/techniques/T1095/>）：本卡为裸 UDP 承载明文 JSON 心跳/回执，不使用自定义帧层或应用层协议，库内 `UDP_beacon重传去重`、`TCP反向Shell`、`WireGuard通道` 等卡已按 2026-12-22/23 核对并回填同一技术号；本卡沿用该核对结果，未另行抓取官方页面。若靶场使用非标准端口（上游默认 7011 已非 53/123 等常见 UDP 服务端口），可同时参考 `T1571` Non-Standard Port 作为辅助标注，但本卡不把端口与 T1571 绑定为唯一判定。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层次、§3.4 Zeek 字段落地、§4 盲区）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（接触点日志范围与停止条件），两者均未针对 Caldera UDP 做成品规则或实测；针对 `tag":"beacon"` + `callback` + 5 字节 `roger` 的 Suricata/Zeek 脚本、Sigma 规则名与阈值**写卡时回填**，上线前在隔离靶场采集基线与误报。库内没有 Caldera UDP 专用 Sigma 规则；Sigma 规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。

## 清理与回滚

本卡的 `udp_contact_check.py` 只在内存中运行，不创建 socket、不写业务文件；以下步骤分别覆盖自检脚本与在隔离靶场实际部署 Caldera UDP 接触点后的清理，写卡时未执行 Caldera 部署与实际报文发送。

- **停止自检与删除临时产物**：`udp_contact_check.py` 运行结束即退出；删除临时保存的脚本（若在离线目录另存）、`__pycache__` 与 `udp_contact_check.*.pyc`、重定向得到的 `verify.jsonl` 或 `stderr.log`、以及临时 `cskf.json`；核对仓库与工作目录只保留本卡 Markdown 与库内固定提交原文。
- **清除环境变量**：若测试时设置过 `CSKF_CONFIG`、`CSKF_C2_HOST`、`CSKF_UDP_CONTACT_PORT`、`CSKF_CALLBACK_PORT`、`CSKF_AGENT_PAW`、`CSKF_LOG_LEVEL`，在 Bash 执行 `unset CSKF_CONFIG CSKF_C2_HOST CSKF_UDP_CONTACT_PORT CSKF_CALLBACK_PORT CSKF_AGENT_PAW CSKF_LOG_LEVEL`，PowerShell 执行 `Remove-Item Env:CSKF_*`；若写到用户级/系统级环境变量，用测试前备份恢复并确认 `Get-ChildItem Env:CSKF_*` 为空。
- **停止 Caldera 与 UDP 监听**：在运行 `server.py` 的隔离靶场终端按 `Ctrl+C`；只用自己启动的进程核对 `pgrep -af 'server.py'`（或 Windows 任务管理器/`Get-Process`）无残留。确认监听关闭：`ss -lunp | grep -E ':(<UDP_CONTACT_PORT>)\b'` 或 `netstat -anup | grep ':7011'` 无输出；Windows 可用 `Get-NetUDPEndpoint -LocalPort <UDP_CONTACT_PORT>` 确认无绑定。若另行写过测试 UDP 客户端/回执接收脚本，一并停止并确认其临时监听端口关闭。
- **回滚靶场网络与配置**：删除一次性目录（venv、源码、`__pycache__`、`conf/local.yml`、测试日志/抓包、`exfil_dir`/`reports_dir` 中测试文件）；恢复部署前的备份或直接回滚隔离虚拟机快照；若为实验临时添加过允许 `<UDP_CONTACT_PORT>/UDP` 或 `<CALLBACK_PORT>/UDP` 的防火墙规则（如自建名称 `CSKF-UDP-Lab`），Windows 用 `Get-NetFirewallRule -DisplayName "CSKF-UDP-Lab" | Remove-NetFirewallRule`，Linux 用对应 `nft`/`iptables`/`ufw` 删除自己新增的条目，并复核对规则列表与默认策略；若设置过本地 DNS/hosts 或代理，恢复原值。
- **凭据与上游默认值**：`conf/default.yml` 中的演示口令、API key、`encryption_key` 等是上游默认值，不得在靶场沿用或写入日志/抓包归档；若临时生成本地配置或令牌，只放在不入库的一次性目录，结束后删除并轮换。不得把含真实地址、令牌或抓包的日志提交入库。
- **复验**：`python3 udp_contact_check.py --selftest` 在无网络环境退出 0 且不打开监听；`ss -lunp`/`Get-NetUDPEndpoint` 无 `<UDP_CONTACT_PORT>` 绑定；`Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 为空；一次性目录、抓包、日志与临时脚本已删除；防火墙/DNS/代理恢复测试前状态；卡片内相对链接逐条可打开。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[README.md](../../Caldera/README.md)、[contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（47 行）、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（18 行）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（`handle_heartbeat` L57–93、`_start_c2_channel` L161–164、`_stop_c2_channel` L171–173）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（`heartbeat_modification` L210–233）、[default.yml](../../Caldera/conf/default.yml)（L25 `app.contact.udp: 0.0.0.0:7011`）、[agents.yml](../../Caldera/conf/agents.yml)、[requirements.txt](../../Caldera/requirements.txt)、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本：仓库 `https://github.com/mitre/caldera`（发布页指向 `https://github.com/apache/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，GitHub API 核对提交日期 2026-12-18；本库取得日期 2026-12-20，来源与许可依据见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。许可为 Apache License 2.0（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)）；`plugins/sandcat` 为子模块（锁定 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`），本库未归档其内容，本卡不对 agent 侧 UDP 实现作具体断言。
- 库内导读与约定：[HTTP接触点服务.md](HTTP接触点服务.md)（R-C2X-05，HTTP/DNS 对照）、[部署与contact对照.md](部署与contact对照.md)（D06，9 个接触点入口与配置键）、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道与远程任务 README](../../README.md)、[控制通道与远程任务代码卡 README](../README.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）、[协议与帧格式约定](../协议与帧格式约定.md)（D03，仅作对照，本卡 UDP 报文不使用 D03 信封）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-82）。
- 检测观测衔接资料（仅相对链接，未复制正文）：[读取 Zeek conn.log 的方向、字节与缺口字段](../../../../网络流量/Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)、[Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)、[Zeek 日志框架与字段](../../../../网络流量/Zeek日志/Zeek日志框架与字段/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../../网络流量/DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。

### 官方文档与标准（文档核对）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 |
| --- | --- | --- | --- |
| RFC 768（User Datagram Protocol） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc768> | UDP 数据报格式、无连接、不保证可靠/有序/去重（本卡引用的 UDP 语义依据） |
| RFC 8259（The JavaScript Object Notation Data Interchange Format） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法、UTF-8、禁止注释/尾随逗号/NaN 等非标准常量 |
| asyncio DatagramProtocol / loop.create_datagram_endpoint | Python Software Foundation | <https://docs.python.org/3/library/asyncio-protocol.html#asyncio.DatagramProtocol>、<https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.create_datagram_endpoint> | `datagram_received(data, addr)` 回调、`local_addr=(host, port)` 参数与 transport close 语义（Python 3.10+ 文档） |
| socket — Low-level networking interface | Python Software Foundation | <https://docs.python.org/3/library/socket.html> | `AF_INET`、`SOCK_DGRAM`、`sendto` 与 `socket.socket` 参数 |
| MITRE ATT&CK T1095: Non-Application Layer Protocol | The MITRE Corporation | <https://attack.mitre.org/techniques/T1095/> | 战术 Command and Control；库内既有 UDP/TCP 传输卡按 2026-12-22/23 核对并回填该编号（本卡沿用，未另行联网抓取） |
| Sysmon events（NetworkConnect / DnsQuery） | Microsoft Learn / Sysinternals | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 3（NetworkConnect）与 22（DnsQuery）的字段与 UDP 覆盖限制说明（仅在检测章节引用） |

### 许可

本卡文字与自检脚本 `udp_contact_check.py` 为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。上游 Caldera 源码摘录版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用并保留提交、LICENSE 与 NOTICE 链接；本卡只在说明与注释中引用其逻辑，未修改库内上游原文，未把上游源码整段并入自检脚本。RFC 归 IETF/RFC Editor，Python 文档归 Python Software Foundation，ATT&CK 编号与名称归 The MITRE Corporation，Sysmon 文档归 Microsoft，仅作出处标注与事实核对；第三方组件的使用与分发遵守其原许可。示例中的 `127.0.0.1`、`7011`、`7013`、`labpaw01`、时间戳与日志内容均为隔离靶场默认值或虚构示例，不含真实 C2 地址、公网 IP、令牌、凭据与密钥。

取得日期：2026-12-23。



