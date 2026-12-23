# Caldera agent 心跳与指令协议（R-C2X-88）
语言/运行时：Python 3.10+（卡内程序仅用标准库与 `asyncio`；上游 Caldera 服务端要求 Python 3.11+） ｜ 平台与架构：Linux/Windows 本机回环（仅 `127.0.0.1`，与 CPU 架构无关） ｜ 依赖与版本：Python 3.10+ 标准库；对照 Caldera 4.x 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0）的服务端源码 ｜ 前提与权限：仅已授权本地隔离靶场；`127.0.0.1` 的 HTTP/UDP 高端口（默认 `18888`/`17011`，均 ≥1024）空闲且可写临时结果目录；最小测试 agent 只回显模拟输出，不执行系统命令 ｜ 动作：对照 `contact_svc.py`、`c_agent.py`、`c_result.py`、`h_beacon.py` 复现 `handle_heartbeat`（`_sanitize_paw`、按 paw 查 agent、`Agent.load` 与 `agents` 配置缺省、`_add_agent_to_operation`、`heartbeat_modification`、`_get_instructions`、`_convert_link_to_instruction`、`Result`/`_save` 与结果文件）及 `calculate_sleep`，并在回环 HTTP `POST /beacon` 与 UDP `h_beacon` 上运行自写最小测试 agent 验证首报、轮询、`status` 0/1 回传、`sleep`/`watchdog` 字段变化、时钟偏移与 `roger` 回执 ｜ 占位符：`<AGENT_PAW>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<CONTACT_NAME>`（另用 D02 `<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`） ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-88 的单文件教学实现，源文件保存为 `caldera_agent_protocol.py`（UTF-8 无 BOM）。它帮助防守方与学习者在隔离靶场复现 Caldera agent 与接触点服务端之间的**心跳注册、指令领取、结果回传、休眠与看门狗参数下发**协议，并对照访问日志、应用日志、结果文件与 link 状态理解检测观测。程序分两层：一层是按固定提交逐行语义编写的内存版 `ContactService`/`Agent`/`Result`/`Instruction`/`Link` 模型（`LabContactService` 等，方法名与上游保持一致）；另一层是真实绑定在 `127.0.0.1` 上的最小 HTTP 与 UDP 服务端接触点，加上库内归档缺失的自写最小测试 agent，只走回环、不执行任何真实 ability 或 shell 命令。

上游原文按原相对路径保存在库内 [Caldera/](../../Caldera/README.md)：核心对照文件为 [contact_svc.py](../../Caldera/app/service/contact_svc.py)（212 行）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（372 行）、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)（38 行）、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（18 行），配套为 [contact_http.py](../../Caldera/app/contacts/contact_http.py)（38 行）、[contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（47 行）、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[c_operation.py](../../Caldera/app/objects/c_operation.py)、[agents.yml](../../Caldera/conf/agents.yml)（`sleep_min: 30`、`sleep_max: 60`、`untrusted_timer: 90`、`watchdog: 0` 见第 5–8 行）与 [default.yml](../../Caldera/conf/default.yml)（`client_max_size_mb: 25`、`app.contact.http: http://0.0.0.0:8888`、`app.contact.udp: 0.0.0.0:7011`）。上游固定提交与许可见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)（Apache-2.0，库内取得日期 2026-12-20），逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)（写卡时未重算）。相邻卡对照见 [HTTP接触点服务](HTTP接触点服务.md)、[TCP接触点](TCP接触点.md)、[UDP接触点](UDP接触点.md)。

安全边界：源码、配置与日志只使用 `127.0.0.1`、虚构主机名 `lab-host`、虚构用户名 `labuser` 与固定测试 PID `4321`（不读取本机真实主机名与真实进程 PID）；HTTP 与 UDP 监听地址强制 `127.0.0.1`，端口限制在 `1024–65535`。测试 agent 从不调用 `subprocess`、`os.system` 或 shell，结果中的 `output`/`stderr` 是固定测试文本的 Base64 编码。上游 `default.yml` 的默认口令、API key 与 `encryption_key` 不在本卡复述或写入任何配置；接触点源码本身无令牌校验与 TLS，因此严禁把监听地址改成 `0.0.0.0` 或接入不可信网络。配置注入、JSON Lines 日志与退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）；卡头与代码单元格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。

证据状态为 `文档核对`：只静态阅读了库内固定提交源码与文档，未安装 Caldera 或 marshmallow/aiohttp，未启动真实 `server.py` 或 Sandcat agent，未发送真实网络探测或抓包；下方 `caldera_agent_protocol.py` 在写卡时**未执行 `py_compile` 与 `--selftest`**（运行与校验方法见 `构建：`/`校验：` 行），不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **统一入口 `handle_heartbeat` 的四个分支顺序**（`contact_svc.py` 第 57–93 行）。先 `results = kwargs.pop('results', [])`（第 59 行，避免 `results` 进入 `Agent` 构造参数），若 `old_paw` 为真值则 `kwargs['paw'] = await self._sanitize_paw(old_paw)`（第 60–62 行）。随后按 `dict(paw=kwargs.get('paw', None))` 在 `data_svc` 中定位 agent（第 63 行）：命中时先 `agent.heartbeat_modification(**kwargs)` 刷新字段与 `last_seen`，再逐条保存 `results`（第 66–74 行），最后**若 `results` 非空直接返回 `(agent, [])`，本次绝不附带新指令**（第 75–76 行）；只有 `results` 为空才调 `_get_instructions(agent)`（第 77 行）。未命中则走新 agent 分支：用 `agents` 配置的 `sleep_min`/`sleep_max`/`watchdog` 与 `**kwargs` 构造字典并 `Agent.load(...)`（第 78–83 行）、`store`（第 78 行）、`_add_agent_to_operation`（第 84 行）、`bootstrap`（第 87 行）、若 `deadman_enabled` 再 `deadman`（第 88–91 行）、触发 `agent/added` 事件（第 92 行），最后仍返回 `_get_instructions(agent)`（第 93 行），所以首报也能立即领到已就绪 link。
2. **新 agent 的 `dict(sleep_min=..., **kwargs)` 重名关键字陷阱**。第 79–82 行写的是函数调用语法 `dict(sleep_min=..., sleep_max=..., watchdog=..., **kwargs)`，不是字典字面量 `{...}`。如果**首次** profile 自带 `sleep_min`、`sleep_max` 或 `watchdog`，Python 会在进入 `Agent.load` 前抛 `TypeError: got multiple values for keyword argument`，HTTP 接触点随之返回 500；而 `@report` 装饰器在 `await func` 处中断，本次不会写入 `self.report`。已有 agent 分支没有这句 `dict(...)`，心跳里带这些键只会被 `heartbeat_modification` 忽略，不会改服务端休眠区间也不报错。因此 HTTP 测试 agent 首报 profile 不带这三个键；缺省值来自 `agents` 配置（上游 `agents.yml` 为 `30`/`60`/`0`，卡内为了几秒内跑完靶场把内存配置的 `agents_sleep_min/max` 示例设为 `2`/`4`，可在 JSON 中改回 `30`/`60`）。
3. **`_sanitize_paw` 与 paw 稳定性**。第 106–112 行是 `re.sub(r'[^\w.\-]', '', input_paw)`：只剔除 `\w`、`.`、`-` 之外的字符（下划线 `_` 本就属于 `\w`）。注意 Python `re` 默认 Unicode 模式，`\w` 包含中文、重音字母等 Unicode 词字符，并非仅 ASCII；卡内配置项 `<AGENT_PAW>` 额外限制为 ASCII `[A-Za-z0-9_.-]`，便于日志与文件名核对。`paw` 为空或缺失时 `Agent.__init__` 调未归档 `BaseObject.generate_name(size=6)` 生成 6 位名称（第 121 行，已有核对说明为小写字母）。agent 一旦生成新 `paw` 就必须在后续请求中回传该值；若客户端忽略响应里的 `paw` 而每次带同一个被清洗后改变的脏 `paw`（或完全不保存返回的 `paw`），服务端会持续新建 agent、重复触发 bootstrap 并重复标记新 link 的 `collect`。
4. **`Agent.load` 与字段更新边界**。`load_schema = AgentSchema(partial=['paw', 'origin_link_id'])`（`c_agent.py` 第 77 行），`pre_load` 先删除值为 `None` 的键（第 53–55 行），再弹出只读属性 `display_name`/`created`/`last_seen`/`links`/`status`（第 57–64 行）；schema 未声明的未知键按 marshmallow 3 默认 `unknown=RAISE` 拒绝。`Agent.__init__` 把 `platform` 转小写（第 126 行），并把 `server` 用 `urlparse` 重组为 `scheme://hostname:port`（第 127–128 行）——`server` 应写成完整 URL（如 `http://127.0.0.1:8888`），端口非数字会让 `url.port` 抛 `ValueError`；若给的是裸 `unknown`，重组结果会变成 `://None:None`。`heartbeat_modification`（第 210–237 行）只更新 `pid/ppid/server/exe_name/location/privilege/host/username/architecture/platform/proxy_receivers/proxy_chain/deadman_enabled/contact/host_ip_addrs/upstream_dest` 与（在无待分配 executor 变更时的）`executors`，**不更新** `sleep_min/sleep_max/watchdog/group`；改休眠与看门狗走 `gui_modification`（第 239–242 行）或 `kill`（第 244–250 行，把 `watchdog` 置 1、`sleep_min/max` 置 3/3 并置 `_marked_for_stop`）。`BaseObject.update` 源码未归档，按局部心跳不抹空字段的语义只在值非 `None` 时覆盖。
5. **`_get_instructions` 两类来源与筛选条件差异**（第 175–183 行）。只查 `finish=None` 的未结束 operation（第 176 行）；第一遍从所有 `op.chain` 选 `c.paw == agent.paw and not c.collect and c.status == c.states['EXECUTE']`（`EXECUTE=-3`，状态全集见 `c_link.py` 第 120–128 行：`HIGH_VIZ=-5`、`UNTRUSTED=-4`、`DISCARD=-2`、`PAUSE=-1`、`SUCCESS=0`、`ERROR=1`、`TIMEOUT=124`）。第二遍从 `agent.links`（bootstrap/deadman 直属 link）只判断 `not s_link.collect`（第 181 行），**不再判断 `status == EXECUTE` 或 `paw`**。外层循环变量叫 `link`、列表推导变量叫 `s_link`，Python 3 列表推导变量不泄漏，第 182 行拿到的是外层 `for link in ...` 当前元素，不是上一遍残留值。若同一 link 同时在 chain 与 `agent.links` 中，第一遍转换已把 `collect` 置为时间，第二遍自然去重。
6. **下发即 `collect`，无租约与重投**（第 186–198 行）。`_convert_link_to_instruction` 先执行 `link.collect = datetime.now(timezone.utc)`，然后构造 `Instruction(id=link.unique, sleep=link.jitter, command=link.command, executor=link.executor.name, timeout=link.executor.timeout, payloads, uploads, deadman=link.deadman, delete_payload=link.ability.delete_payload)`。`cleanup` 非零时 `payloads=[]`、`uploads=[]`（第 188–189 行）；`id` 是 `link.unique`（`c_link.py` 第 107–109 行 `self.hash('%s' % self.id)`，不是原始 `link.id`），agent 回传结果时的 `Result.id` 必须填这个 `instruction.id`。一旦响应丢失，下一次心跳因 `collect` 已非空不再选中它——服务端没有 D02 式租约、超时或自动重投；`link.jitter` 是 `planning_svc` 从 operation `jitter`（默认 `'2/8'` 秒）采样的**本条指令执行后的暂停秒数**，与下次心跳 `sleep` 不同。`c_instruction.py` 与 `Instruction.display` 未归档：构造参数是 `payloads`（复数），官方 How to Build Agents 文字写作 `payload`，精确序列化键名以目标版本 `c_instruction.py` 为准；本卡模型按构造参数输出 `payloads` 并明确标注这一差异。
7. **`calculate_sleep` 的 `jitter('min/max')` 不是百分比抖动**。`c_agent.py` 第 175–176 行把 `sleep_min`/`sleep_max` 拼成 `'30/60'` 交给 `BaseWorld.jitter`：按 `/` 切成两个整数、`min > max` 时交换、`randint(lo, hi)` 闭区间取随机整数秒。`BaseWorld` 未归档，上述算法已由同库 [HTTP接触点服务](HTTP接触点服务.md) 第 20、440–444 行核对。它与 D02 `<BEACON_INTERVAL>`（秒）×（1 ± `<JITTER>`%）不是同一公式；HTTP 响应也没有 `jitter` 字段。agent 本地下一次心跳前休眠用响应 `sleep`；多条指令场景下还要加上各条 `instruction.sleep` 与执行耗时，所以访问日志里的间隔是“随机区间整数秒 + 执行与指令间暂停”，不是严格周期。agent 的 `status`（`c_agent.py` 第 91–103 行）在 `now - last_seen > sleep_max + untrusted_timer`（默认 60+90=150 秒）时判 `dead`；`kill` 后停止指令尚未送达且未超时（`_stop_delivered=False` 且 `expired=False`）时为 `'pending kill'`，一旦下一次心跳把 `_stop_delivered` 置为 `True`（或超时）即返回 `'dead'`。
8. **HTTP 信封的三层包装**（`contact_http.py` 第 20–36 行）。请求体是 `Base64(UTF-8 JSON(profile))`，路由只有 `POST /beacon`（第 18、22 行）；`_beacon` 强制 `profile['paw'] = profile.get('paw')`（缺省补 `None`）、`profile['contact'] = profile.get('contact', self.name)`（未带时为 `'http'`，所以 `<CONTACT_NAME>` 可改变 `agent.contact` 与 report 分组名）。响应 JSON 含 `paw`、`sleep=await agent.calculate_sleep()`、`watchdog=agent.watchdog`、`instructions=json.dumps([json.dumps(i.display) for i in instructions])`（第 26–29 行）——注意 `instructions` 的值是**字符串**，解析时要先 `json.loads` 得到列表，再对列表里每个 JSON 字符串各做一次 `json.loads`；整个响应 JSON 再做一次 Base64（第 36 行），即外层 Base64、内层 `instructions` 双重 JSON 字符串。可选字段 `new_contact`（第 30–32 行）与 `executor_change`（第 33–35 行）在相应状态存在时才出现。任何解析或心跳异常进入第 37–38 行只记 `Malformed beacon: ...` 且不返回 `Response`，由 aiohttp 以 HTTP 500 结束；上游成功响应默认 `Content-Type: text/plain; charset=utf-8`。
9. **`Result`、`_save`、结果文件与部分副作用**（`c_result.py` 第 6–38 行，`contact_svc.py` 第 66–74、114–155 行）。`Result.__init__(id, output, stderr='', exit_code='', pid=0, status=0, agent_reported_time=None)`：`id` 与 `output` 无默认值必填，其余可省；`ResultSchema` 把 `id/output/stderr/exit_code/pid/status` 声明为 `String()`，但 `handle_heartbeat` 第 69 行直接调 `Result(**result)` 而不走 schema load，因此 JSON 里的整数 `status` 会原样进对象，再由 `_save` 第 119、121 行 `int(result.pid)`、`int(result.status)` 转换；`results` 字典里多塞任何非构造参数的键都会触发 `TypeError`。结果字典缺 `id` 在第 67 行日志就失败；缺 `output` 在第 69 行 `Result(**result)` 失败；**缺 `pid` 更隐蔽——`_save`（含 link 更新与结果文件写入）已经执行完，才在第 73 行 `pid=result['pid']` 抛 `KeyError`**，随后 HTTP 返回 500，客户端若重发同一结果会再次覆盖 link 与文件。
10. **`_save` 落点、状态 0/1 与时间偏移**。找到 link 时更新 `pid`（int）、`finish`（服务端 `data_svc.get_current_timestamp()`）、`status`（int；`0` 成功、`1` 错误、`124` 超时，真实 `Link.status` setter 还会发状态变更事件，`c_link.py` 第 141–156 行），有 `agent_reported_time` 时经 `get_timestamp_from_string` 解析后写入 `link.agent_reported_time`（第 122–123 行）。`output` 或 `stderr` 任一非空才置 `link.output = True`（布尔标记）并写结果文件：先经 ability `HOOKS` 后处理（第 156–159 行，默认无 hook），再把 `output`/`stderr` 分别 Base64 解码（`strip_newlines=False`，保留换行）与 `exit_code` 组成 JSON，整段再 Base64 交给 `file_svc.write_result_file`（第 127–132 行）；`stdout`/`stderr` 若非法 Base64 会在文件写入前抛错，但 link 前面的 `pid/finish/status/agent_reported_time` 已经改掉。找不到 link（第 146–152 行 `else`）仍会写同名结果文件，只是不更新任何 link。整个 `_save` 被 `try/except Exception` 包住，失败只记 `Unexpected error occurred while saving link - ...` 不向心跳抛出。`agent_reported_time` 与 `link.finish` 的差值混有 agent 时钟偏差、执行后排队与网络延迟；`c_operation.py` 报告还并列 `collected_timestamp`/`finished_timestamp` 供计算链路耗时。结果文件的具体目录与扩展名由未归档 `file_svc` 决定，本卡模型写 `result_dir/<id>.result` 并同时在内存保留副本供自检断言。
11. **bootstrap/deadman、事件与 `_add_agent_to_operation`**。新 agent 的 `bootstrap` 按 `agents.yml` 的 `bootstrap_abilities`（默认含 `43b3754c-def4-4699-a673-1d85648fda6a`）找 ability 并生成测试 link 放入 `agent.links`（`c_agent.py` 第 268–311 行，`task()` 在 `executors` 为空时直接返回 `[]`）；`deadman` 仅在 `agent.deadman_enabled` 为真时跑 `deadman_abilities`（`contact_svc.py` 第 88–91 行）。本卡模型不加载 Stockpile ability、不混淆命令也不执行，只按相同入口在 `agent.links` 生成一个无害的 `echo` 文本 link 替身以观察 `agent.links` 分支。`_add_agent_to_operation`（第 200–212 行）遍历未结束 operation，在 `op.group == agent.group or not op.group` 时调 `op.update_operation_agents(self.get_services())`；卡内模型等价刷新 operation 成员列表，组不匹配的 operation 不加入。`event_svc.fire_event` 与 `_save` 后的 `learning_svc`/`link.parse` 分支只记录到内存事件列表，不启动后台学习任务。
12. **`h_beacon.py`（UDP beacon）丢弃返回指令与 `roger` 回执**。`contact_udp.py` 第 39–47 行每个数据报 `create_task` 一个协程，`json.loads(data.decode())` 后在 `[h for h in self.handles if h.tag == message.pop('tag')]` 中比较——`pop` 在列表推导条件里，若以后 `handles` 加了第二个 handler，第一个比较完 `tag` 已被弹掉，第二个会抛 `KeyError`（当前只有一个 `Handle(tag='beacon')`，只弹一次）。`Handle.run`（`h_beacon.py` 第 10–18 行）先 `callback = message.pop('callback', None)`，再把 `message['executors']` 按逗号字符串切成非空列表（传列表或 `null` 会抛 `AttributeError`），强制 `message['contact'] = 'udp'`，调用 `handle_heartbeat(**message)` 却**丢弃返回的 `(agent, instructions)`**；若 `callback` 为真值则新建 `AF_INET`/`SOCK_DGRAM` 套接字向 `(caller, int(callback))` 发 5 字节 `'roger'`（`caller` 取数据报源 IP，不是消息字段）。这意味着 UDP `beacon` 会执行 `_get_instructions` 并把选中的 link 标成 `collect`，却把指令留在服务端内存里不下发；回执又是从临时源端口发出的 `roger`，不是监听端口，也不带 `paw/sleep/watchdog/instructions`。所以本卡只用 UDP 阶段验证注册/字段改写/`roger` 与 `contact='udp'` 覆盖，正式指令领取与结果回传在 HTTP `/beacon` 阶段完成（若 UDP 阶段排在有未领取指令之前，那些指令会被悄悄消费掉）。`contact_udp` 的 `executors` 是逗号字符串，HTTP profile 的 `executors` 是字符串列表，两种格式不可混用。
13. **agent 客户端发送顺序（服务端期望核对）**。库内快照未归档 `plugins/sandcat`（`plugins/sandcat` 子模块锁定 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`，见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md) 第 27 行）。按服务端代码与官方 How to Build Agents 可确定的顺序是：① 组装 profile（`platform`、列表 `executors`、`host`、`username`、`architecture`、`privilege`、`pid` 等，不带 `sleep_min/max/watchdog`，可带或不带初始 `paw`）→ Base64 JSON `POST /beacon`；② 解码响应，保存返回的 `paw`、`sleep`、`watchdog`，把 `instructions` 做两层 `json.loads` 取出指令字典；③ 对每条指令按 `executor`/`timeout` 处理（本卡只模拟不执行），记录 `id`、`output`（Base64）、`stderr`（Base64 或空串）、`exit_code`、`pid`、`status`、`agent_reported_time`，在指令间按 `instruction.sleep` 暂停；④ 需要回传时把 `results` 数组放进同一入口的 JSON（携带已返回的 `paw`）再次 Base64 POST `/beacon`，接受本次返回空 `instructions`；⑤ 下一次普通心跳（无 `results`）再取新指令并应用新 `sleep`/`watchdog`。同卡 [HTTP接触点服务](HTTP接触点服务.md) 第 18、950 行记录了对固定 Sandcat 提交的在线核对：`runAgent` 用响应 `sleep` 设置下次休眠、失败时退回 15 秒，HTTP 通道把 profile Base64 后 POST `/beacon` 且只设 `User-Agent`，结果放在 profile 副本的 `results` 里回传——这些 Sandcat 细节属外部核对资料，不计入库内归档原文，本卡自写 agent 按上述服务端契约实现。

## 配置、占位符与日志

占位符命名与「命令行 > `CSKF_*` 环境变量 > JSON 小写下划线字段 > 默认宏（Python 中以模块常量 `DEFAULTS` 表示）」四层合并按 D02 第 2、3、6 节。下表只列本卡程序实际用到的 D02 固定项（`<C2_HOST>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`）以及交接行 R-C2X-88 指定但未登记在 D02 第 2 节的 `<AGENT_PAW>`、`<CONTACT_NAME>`；后两者沿用同一套四层注入规则。`<BEACON_INTERVAL>` 与 `<JITTER>` 在本卡用于计算 D02 基线间隔上下界和失败请求的参考退避值，写入日志与自检断言，**不会冒充 Caldera 原生 `sleep` 区间**。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 默认宏层（Python） | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<AGENT_PAW>` | string，`labpaw01`（本卡交接值） | `agent_paw` | `CSKF_AGENT_PAW` | `DEFAULTS['agent_paw']` | `--agent-paw` | 测试 agent 首报携带的 `paw`；1–64 字符且仅 `[A-Za-z0-9_.-]`，避免 `_sanitize_paw` 清洗后与服务端对象脱节 |
| `<BEACON_INTERVAL>` | uint32，`60`（D02） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `DEFAULTS['beacon_interval']` | `--beacon-interval` | 单位秒，1–86400；D02 基线间隔，用于对照上下界与失败参考退避，不改写服务端 `agents` 的 `sleep_min/max` |
| `<JITTER>` | int，`20`（D02） | `jitter` | `CSKF_JITTER` | `DEFAULTS['jitter']` | `--jitter` | 百分比 0–90；用于 D02 区间 `interval×(1±jitter/100)`，区别于 Caldera `jitter('min/max')` 与 `link.jitter` |
| `<CONTACT_NAME>` | string，`http`（本卡交接值） | `contact_name` | `CSKF_CONTACT_NAME` | `DEFAULTS['contact_name']` | `--contact-name` | HTTP profile 的 `contact` 初值，1–32 字符 `^[a-z][a-z0-9_-]*$`；决定 `agent.contact` 与 `report` 大写分组键（UDP 阶段会被 `h_beacon` 强制改为 `udp`） |
| `<C2_HOST>` | host，`127.0.0.1`（D02） | `c2_host` | `CSKF_C2_HOST` | `DEFAULTS['c2_host']` | `--c2-host` | HTTP/UDP 监听与连接地址；本卡安全边界强制等于 `127.0.0.1` |
| `<CONFIG_FILE>` | path，`./cskf.json`（D02） | —（入口） | `CSKF_CONFIG` | `./cskf.json` | `--config` | JSON 配置入口，≤1 MiB、UTF-8 无 BOM、顶层对象；`--config` > `CSKF_CONFIG` > 默认路径，显式指定不存在退出 1 |
| `<LOG_FILE>` | path，`./cskf.jsonl`（D02） | `log_file` | `CSKF_LOG_FILE` | `DEFAULTS['log_file']` | `--log-file` | D02 JSON Lines 追加写路径；`-` 或 `--selftest` 写 `stderr` 不落盘 |
| `<LOG_LEVEL>` | enum，`INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `DEFAULTS['log_level']` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不输出 |

本卡普通程序选项（不写成尖括号占位符）：`--http-port`（默认 `18888`，避开上游 HTTP 默认 `8888`）、`--udp-port`（默认 `17011`）、`--agents-sleep-min`/`--agents-sleep-max`（默认 `2`/`4`，仅作靶场内存 `agents` 配置，上游 `agents.yml` 为 `30`/`60`）、`--agents-watchdog`（默认 `0`，看门狗秒数，0 表示不自杀）、`--time-offset-ms`（默认 `-1500`，测试 agent 时钟偏移毫秒，用于观测 `agent_reported_time` 偏移）、`--no-bootstrap`（关闭模型 bootstrap link 替身，JSON 对应 `bootstrap_enabled: false`）与 `--selftest`。结果文件目录 JSON 字段 `result_dir` 默认 `./caldera_lab_results`（只允许相对/绝对安全路径且不含 `..` 段）。HTTP 服务端请求体上限取 `default.yml` 的 `client_max_size_mb: 25`（25 MiB），超限按 HTTP 413 处理。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，无注释与尾随逗号，可用 `jq -e . cskf.json` 校验）：

```json
{
  "c2_host": "127.0.0.1",
  "beacon_interval": 60,
  "jitter": 20,
  "agent_paw": "labpaw01",
  "contact_name": "http",
  "http_port": 18888,
  "udp_port": 17011,
  "agents_sleep_min": 2,
  "agents_sleep_max": 4,
  "agents_watchdog": 0,
  "time_offset_ms": -1500,
  "bootstrap_enabled": true,
  "result_dir": "./caldera_lab_results",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场一次性临时目录使用，不含真实令牌、凭据或主机名；默认配置文件不存在时跳过文件层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`）；BOM、非 UTF-8、重复键、非对象、超 1 MiB 退出 3（`E_JSON`）；数值字符串非十进制或字段类型不符退出 3（`E_VERIFY`），数值越界/枚举非法/非回环地址退出 1（`E_ARG`）；JSON 未知字段忽略并记一次 WARN（只记字段个数，不打印字段名与值之外的内容）。
检测/噪声：读取配置本身不产生网络包；`config.loaded` 只记录合并后的回环地址、基线 `beacon_interval`/`jitter` 与 `<CONTACT_NAME>`，不打印完整 profile、命令正文或 Base64 结果。

日志按 D02 第 4 节逐行输出 JSON Lines（UTF-8 无 BOM、`\n` 结尾、单条 ≤4 KiB），`component` 固定 `c2beacon`；固定字段 `ts`（UTC 毫秒 `Z`）、`level`、`event`、`session_id`（取 `short_hash(paw)` 的 16 位小写十六进制或无上下文时 `""`）、`task_id`（取 `link.unique`，16 位小写十六进制，无任务时 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符，不含换行），可选 `err`、`remote_addr`（仅 `IP:端口`）、`bytes`、`duration_ms`。不新增扩展字段；事件名包括 `config.loaded`、`config.unknown_fields`、`server.started`、`server.stopped`、`http.access`、`heartbeat.first`、`heartbeat.incoming`、`heartbeat.round`、`instruction.selected`、`beacon.malformed`、`beacon.failed`、`result.saved`、`result.file`、`result.reported`、`sleep.changed`、`udp.datagram`、`udp.roger`、`udp.error`、`selftest.ok`、`lab.ok`、`fatal`。上游真实服务写的是 Python `logging` 文本日志（如 `First time http beacon from <paw>`），本卡把这些关键短语放进 JSONL 的 `msg` 便于对照，但两者格式不同。

以下 JSONL 为虚构示意（非实测输出），展示首报、带 `sleep`/`watchdog` 的轮询、`status=0` 且含时间偏移的结果保存和畸形心跳 500 分支：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"c2beacon","event":"heartbeat.first","session_id":"9f86d081884c7d65","task_id":"","rc":0,"msg":"First time http beacon from labpaw01","remote_addr":"127.0.0.1:18888"}
{"ts":"2026-12-23T08:00:02.345Z","level":"INFO","component":"c2beacon","event":"heartbeat.round","session_id":"9f86d081884c7d65","task_id":"","rc":0,"msg":"paw=labpaw01 sleep=3 watchdog=0 instructions=2 contact=http d02_ref=48.0..72.0"}
{"ts":"2026-12-23T08:00:04.012Z","level":"INFO","component":"c2beacon","event":"result.saved","session_id":"9f86d081884c7d65","task_id":"2c26b46b68ffc68f","rc":0,"msg":"link status=0 finish-agent_reported_offset_ms=1501 written=1"}
{"ts":"2026-12-23T08:00:05.100Z","level":"ERROR","component":"c2beacon","event":"beacon.malformed","session_id":"","task_id":"","rc":3,"msg":"Malformed beacon: bad base64 input","err":"E_FRAME: HTTP /beacon returns 500","remote_addr":"127.0.0.1:18888"}
```
条件：仅在已授权隔离靶场运行时采集；日志文件放一次性临时目录并限制为当前用户可读写（POSIX 下程序设 `0600`），用完按清理节删除；每行用 `jq -c .` 校验为独立 JSON 对象。
检测/噪声：这些 JSONL 是本卡程序自产观测记录，不是 Caldera 原生日志格式；`msg` 只写 paw（测试标识）、长度、状态码与偏移毫秒，不写 Base64 载荷、解码命令正文或凭据。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线断言通过；回环端到端完成 HTTP 注册、取指令、0/1 结果回传、休眠区间变化与 UDP `roger` 并关闭监听 |
| 1 | `E_ARG` | 未知命令行参数或缺值（自定义 `ArgumentParser.error` 转 `E_ARG`）；非 `127.0.0.1`、端口/休眠区间/抖动越界、`agent_paw` 或 `contact_name` 格式非法、`log_level` 非枚举、`result_dir` 含 `..`；显式配置文件不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 端口被占用、回环连接失败或 socket 错误（`E_NET`）；整个靶场编排超过 60 秒外层护栏或读写超时（`E_TIMEOUT`）；未预期异常（`E_INTERNAL`）；测试 agent 在必需阶段收到非 200 心跳响应（`E_NET`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置文件语法错、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB（`E_JSON`）；数值解析/字段类型错误（`E_VERIFY`）；`--selftest` 断言不符或内部报文往返校验失败（`E_VERIFY`/`E_FRAME`）；服务端单条畸形 `/beacon` 请求只回 500 并记 `beacon.malformed`，不退出进程 |
| 4 | `E_PERM` | 配置文件读取被拒、日志文件打开被拒、绑定端口或写结果文件遇到 `PermissionError` |

构建：`python3 -m py_compile caldera_agent_protocol.py`（Python 3.10+ 标准库，无需第三方包；仅做字节码语法编译检查，生成 `__pycache__` 后按清理节删除；写卡时未运行）。

校验：`python3 caldera_agent_protocol.py --selftest --log-file -`（只读内存自检，不创建 socket、不写结果文件和日志文件；期望 stdout 输出 `selftest ok: ... no_network=1 no_files=1` 且退出码 0；写卡时未运行）。端到端回环复现运行 `python3 caldera_agent_protocol.py --config ./cskf.json`（只监听 `127.0.0.1:18888` 与 `127.0.0.1:17011`，完成后自动关闭监听，结果文件留在 `./caldera_lab_results/` 供核对后删除）。

## 代码单元

源码按职责分为 12 段；每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉每块首行段标注注释）即得完整 `caldera_agent_protocol.py`；第 7 段是 `LabContactService` 的续类方法，保持 4 空格缩进，拼合后同属一个类定义。

### 1. 文件头、协议常量、错误类型与编码/时间/抖动原语

本段声明单文件用途与安全边界，导入仅限 Python 标准库，集中给出 `LINK_STATES`（与 `c_link.py` 第 120–128 行一致）、D02/卡内 `DEFAULTS` 与 `CardError`。工具函数提供 UTC 时间格式化与解析、与 `BaseWorld` 对齐的 Base64 编解码、`BaseWorld.jitter('min/max')` 的闭区间整数采样，以及产生 16 位小写十六进制标识的 `short_hash`（供 `link.unique` 替身和 D02 `session_id`/`task_id` 使用）。

```python
# caldera_agent_protocol.py 第 1/12 段：文件头、协议常量、错误类型与编码/时间/抖动原语
"""R-C2X-88 Caldera agent 心跳与指令协议教学实现（仅 127.0.0.1 回环靶场）。

仅用 Python 3.10+ 标准库；测试 agent 不执行系统命令、不加载真实 ability。
输出 D02 JSON Lines 日志（stderr 或 --log-file），退出码 0-4 按 D02 第 5.1 节。
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import random
import re
import socket
import string
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

# MAX_CFG_BYTES 是 D02 配置文件 1 MiB 上限；MAX_BODY_BYTES 对应 default.yml 的 client_max_size_mb=25。
MAX_CFG_BYTES = 1048576
MAX_BODY_BYTES = 25 * 1024 * 1024
# 外层 wait_for 护栏只防测试编排挂死，不属于上游协议参数。
OUTER_TIMEOUT = 60
# LINK_STATES 与 c_link.py L120-128 完全一致；EXECUTE=-3 是链上待下发状态。
LINK_STATES = dict(HIGH_VIZ=-5, UNTRUSTED=-4, EXECUTE=-3, DISCARD=-2,
                   PAUSE=-1, SUCCESS=0, ERROR=1, TIMEOUT=124)
# 日志阈值映射，数值越小越详细；component 固定为小写短名。
LOG_LEVELS = {'DEBUG': 0, 'INFO': 1, 'WARN': 2, 'ERROR': 3}
# PAW_PATTERN 比 _sanitize_paw 的 \w 更严：卡配置只用 ASCII，避免跨端编码差异。
PAW_PATTERN = re.compile(r'^[A-Za-z0-9_.\-]{1,64}$')
CONTACT_PATTERN = re.compile(r'^[a-z][a-z0-9_-]{0,31}$')
RESULT_NAME_PATTERN = re.compile(r'^[A-Za-z0-9_.\-]{1,128}$')
# DEFAULTS 只含回环与虚构测试值，作为四层注入最低优先级（默认宏层）。
DEFAULTS: Dict[str, Any] = {
    'c2_host': '127.0.0.1', 'beacon_interval': 60, 'jitter': 20,
    'agent_paw': 'labpaw01', 'contact_name': 'http',
    'http_port': 18888, 'udp_port': 17011,
    'agents_sleep_min': 2, 'agents_sleep_max': 4, 'agents_watchdog': 0,
    'time_offset_ms': -1500, 'bootstrap_enabled': True,
    'result_dir': './caldera_lab_results', 'log_file': './cskf.jsonl',
    'log_level': 'INFO',
}


class CardError(Exception):
    """受控错误：code 为 D02 退出码 0-4，short 为第 5.2 节短码。

    输入 code/short/detail；由 main 统一捕获记 fatal 日志并返回 code。
    与上游心跳内部异常区分：非 CardError 在 HTTP 层转 500、在 _save 内按上游吞掉。
    """

    def __init__(self, code: int, short: str, detail: str):
        # 保留结构化退出码与错误短码，避免靠异常文本解析错误类别。
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def format_iso_z(dt: datetime) -> str:
    """把 datetime 转成 YYYY-MM-DDTHH:MM:SS.mmmZ；输入任意时区时间，输出 UTC 字符串，不失败。"""
    # 先转 UTC 再截断微秒到毫秒，保证 D02 与 Result 时间文本均带 Z。
    u = dt.astimezone(timezone.utc)
    return u.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (u.microsecond // 1000)


def utc_now() -> str:
    """返回当前 UTC 毫秒时间戳；无输入，输出带 Z 字符串，仅作时钟读取。"""
    return format_iso_z(datetime.now(timezone.utc))


def parse_agent_time(value: Any) -> datetime:
    """解析 agent_reported_time 为 UTC datetime；输入字符串，失败抛 ValueError 供 _save 捕获。

    精确 BaseObject.TIME_FORMAT 位于未归档 base_object.py，这里兼容带 Z/偏移 ISO-8601
    与空格分隔的无时区格式（无时区按 UTC 处理），不猜唯一字面格式。
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError('agent_reported_time must be non-empty string')
    text = value.strip()
    try:
        # Python 3.10 fromisoformat 不直接认结尾 Z，替换为 +00:00 后解析。
        dt = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        # 回退空格分隔格式，兼容 '%Y-%m-%d %H:%M:%S[.%f]' 风格。
        try:
            dt = datetime.strptime(text, '%Y-%m-%d %H:%M:%S.%f')
        except ValueError:
            dt = datetime.strptime(text, '%Y-%m-%d %H:%M:%S')
    # 无时区信息时按 UTC 解释，有时区则归一到 UTC，供后续偏移相减。
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def encode_b64(text: str) -> str:
    """对应 BaseWorld.encode_string：UTF-8 文本转 ASCII Base64；输入 str，返回 str。"""
    return base64.b64encode(text.encode('utf-8')).decode('ascii')


def decode_b64(data: Any, strip_newlines: bool = True) -> str:
    """对应 BaseWorld.decode_bytes：Base64 解码并按 UTF-8 还原；非法输入抛原生 ValueError 族异常。

    strip_newlines=True 时去 CR/LF 与首尾空白（report/命令展示用）；
    False 时保留换行（_save 解码 stdout/stderr 用，contact_svc.py L128-129）。
    """
    # b64decode 与上游一样使用默认参数；非 Base64 或非法 UTF-8 异常由调用方捕获。
    raw = base64.b64decode(data)
    text = raw.decode('utf-8')
    if strip_newlines:
        return text.replace('\r', '').replace('\n', '').strip()
    return text


def jitter_range(spec: str, rng: Any = random) -> int:
    """复现 BaseWorld.jitter('min/max')：按 '/' 拆两整数、倒置交换、randint 闭区间取整数秒。

    输入形如 '30/60'；格式错误或段数不为 2 抛 ValueError，不返回浮点秒。
    """
    parts = str(spec).split('/')
    if len(parts) != 2:
        raise ValueError('jitter spec must be min/max')
    lo, hi = int(parts[0]), int(parts[1])
    # min > max 时交换上下界，与已核对的 BaseWorld.jitter 行为一致。
    if lo > hi:
        lo, hi = hi, lo
    return rng.randint(lo, hi)


def short_hash(value: str) -> str:
    """link.unique 替身：对文本做 SHA-256 取前 16 位小写十六进制。

    BaseObject.hash 未归档，精确摘要算法待核实；16 hex 同时满足 D02 session_id/task_id 格式。
    """
    return hashlib.sha256(str(value).encode('utf-8')).hexdigest()[:16]
```
条件：见卡头前提；Python 3.10+ 标准库环境，`caldera_agent_protocol.py` 以 UTF-8 无 BOM 保存；`random` 仅用于休眠区间采样，不作安全用途。
检测/噪声：本段只定义常量与纯内存函数，不导入第三方库、不打开 socket、不写文件；导入标准库本身只产生普通模块读取。

### 2. D02 JSON Lines 日志器与严格 JSON 配置读取

本段实现 `JsonlLogger`（追加写 UTF-8 无 BOM JSONL，按级别过滤，可选字段不适用时省略）与 `load_config_file`（拒绝重复键、BOM、非 UTF-8、非顶层对象与超 1 MiB 配置）。日志器只关闭自己打开的文件流，`--selftest` 与 `--log-file -` 使用 `stderr`，不产生磁盘日志文件。

```python
# caldera_agent_protocol.py 第 2/12 段：D02 JSON Lines 日志器与严格 JSON 配置读取


class JsonlLogger:
    """D02 第 4 节 JSONL 日志器；输入日志路径（'-' 为 stderr）与级别名。

    权限不足抛 CardError(4, 'E_PERM')，其他打开错误抛 CardError(2, 'E_NET')；
    emit 永不打印载荷正文，close 幂等。
    """

    def __init__(self, log_file: str, level_name: str):
        # component 固定 c2beacon；min_level 保存阈值数值。
        self.component = 'c2beacon'
        self.min_level = LOG_LEVELS[level_name]
        self.stream = None
        if log_file == '-':
            self.stream = sys.stderr
            return
        try:
            # 追加写与 LF 换行避免 Windows 文本模式把换行改写为 CRLF 的歧义。
            self.stream = open(log_file, 'a', encoding='utf-8', newline='\n')
            if os.name != 'nt':
                os.chmod(log_file, 0o600)
        except PermissionError:
            raise CardError(4, 'E_PERM', 'log file open denied')
        except OSError as exc:
            raise CardError(2, 'E_NET', 'log file open failed: %s' % exc.strerror)

    def emit(self, level: str, event: str, rc: int = 0, msg: str = '',
             err: Optional[str] = None, session_id: str = '', task_id: str = '',
             remote_addr: Optional[str] = None, bytes_: Optional[int] = None,
             duration_ms: Optional[int] = None) -> None:
        """写一条 D02 日志；输入固定与可选字段，低级别直接返回，写失败向上抛由 main 兜底。"""
        if LOG_LEVELS[level] < self.min_level:
            return
        # msg 去换行并限长 256 字符，保证单行 JSON 与长度上限。
        clean_msg = msg.replace('\r', ' ').replace('\n', ' ')[:256]
        record: Dict[str, Any] = {
            'ts': utc_now(), 'level': level, 'component': self.component,
            'event': event, 'session_id': session_id, 'task_id': task_id,
            'rc': rc, 'msg': clean_msg,
        }
        # 可选字段仅在适用时加入，绝不写 null 占位。
        if err:
            record['err'] = err.replace('\r', ' ').replace('\n', ' ')[:256]
        if remote_addr is not None:
            record['remote_addr'] = remote_addr
        if bytes_ is not None:
            record['bytes'] = int(bytes_)
        if duration_ms is not None:
            record['duration_ms'] = max(0, int(duration_ms))
        self.stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        self.stream.flush()

    def close(self) -> None:
        """关闭本对象自建的日志文件；输入无，stderr 不关闭，重复调用无副作用。"""
        if self.stream is not None and self.stream is not sys.stderr:
            self.stream.close()
        if self.stream is not sys.stderr:
            self.stream = None


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """json.loads 的 object_pairs_hook：遇到重复键抛 CardError(3, 'E_JSON')，返回普通 dict。"""
    out: Dict[str, Any] = {}
    for key, value in pairs:
        # 不用 Python 默认的后者覆盖前者，防止同名配置被静默篡改。
        if key in out:
            raise CardError(3, 'E_JSON', 'duplicate JSON key rejected')
        out[key] = value
    return out


def load_config_file(path: str, explicit: bool) -> Dict[str, Any]:
    """读取 JSON 配置层；输入路径与是否显式指定标记，返回 dict（默认文件不存在返回 {}）。

    显式文件缺失 E_ARG(1)、读取拒绝 E_PERM(4)、其他 IO 错误 E_NET(2)；
    BOM/非 UTF-8/语法错/重复键/非顶层对象/超 1 MiB 均 E_JSON(3)。
    """
    if not os.path.exists(path):
        # 只有默认路径允许不存在；显式指定缺失必须显式报错。
        if explicit:
            raise CardError(1, 'E_ARG', 'explicit config file not found')
        return {}
    try:
        # 先查大小再读字节，避免超大文件整体读入内存。
        if os.path.getsize(path) > MAX_CFG_BYTES:
            raise CardError(3, 'E_JSON', 'config file exceeds 1 MiB')
        with open(path, 'rb') as handle:
            raw = handle.read()
    except PermissionError:
        raise CardError(4, 'E_PERM', 'config file read denied')
    except OSError as exc:
        raise CardError(2, 'E_NET', 'config file read failed: %s' % exc.strerror)
    # D02 明确禁止 UTF-8 BOM；非 UTF-8 或非法 JSON 同样归 E_JSON。
    if raw.startswith(b'\xef\xbb\xbf'):
        raise CardError(3, 'E_JSON', 'UTF-8 BOM is not allowed')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_duplicate_keys)
    except CardError:
        raise
    except (UnicodeDecodeError, ValueError):
        raise CardError(3, 'E_JSON', 'config is not valid UTF-8 JSON')
    if not isinstance(data, dict):
        raise CardError(3, 'E_JSON', 'config top level must be an object')
    return data
```
条件：见卡头前提；日志路径由调用方指向可写目录（`-` 写 stderr 无需目录），配置文件必须 ≤1 MiB 且为合法 UTF-8 JSON 对象。
检测/噪声：日志器在默认路径下打开 `<LOG_FILE>` 会产生文件创建/追加事件（Windows Sysmon 11、Linux 文件审计），`--selftest` 与 `--log-file -` 不写日志文件；读取配置只产生文件读访问。

### 3. 命令行解析、四层配置合并与参数校验

本段用 `LabArgumentParser` 把 `argparse` 默认退出码 2 改为 D02 的退出码 1（`E_ARG`），`--help` 仍由 argparse 正常退出 0。`merge_config` 按「命令行 > 环境变量 > JSON 文件 > `DEFAULTS`」合并，`validate_config` 统一把数字字符串按十进制转换，并区分类型/格式错误（退出 3，`E_VERIFY`）与范围/枚举错误（退出 1，`E_ARG`）。`c2_host` 强制 `127.0.0.1`，监听端口强制 `1024–65535`。

```python
# caldera_agent_protocol.py 第 3/12 段：命令行解析、四层配置合并与参数校验
# 环境变量名按 D02「CSKF_ + JSON 字段名大写」生成；非 D02 卡内选项沿用同一命名风格。
ENV_MAP = {
    'c2_host': 'CSKF_C2_HOST', 'beacon_interval': 'CSKF_BEACON_INTERVAL',
    'jitter': 'CSKF_JITTER', 'agent_paw': 'CSKF_AGENT_PAW',
    'contact_name': 'CSKF_CONTACT_NAME', 'http_port': 'CSKF_HTTP_PORT',
    'udp_port': 'CSKF_UDP_PORT', 'agents_sleep_min': 'CSKF_AGENTS_SLEEP_MIN',
    'agents_sleep_max': 'CSKF_AGENTS_SLEEP_MAX',
    'agents_watchdog': 'CSKF_AGENTS_WATCHDOG',
    'time_offset_ms': 'CSKF_TIME_OFFSET_MS', 'log_file': 'CSKF_LOG_FILE',
    'log_level': 'CSKF_LOG_LEVEL',
}


class LabArgumentParser(argparse.ArgumentParser):
    """覆盖 error：未知参数/缺值抛 CardError(1, 'E_ARG')；--help 仍走默认 exit(0)。"""

    def error(self, message: str) -> None:
        # 不把 argparse 默认 SystemExit(2) 泄漏给外层当网络错误处理。
        raise CardError(1, 'E_ARG', message)


def build_parser() -> LabArgumentParser:
    """构造命令行解析器；无输入，返回 parser，所有数值先按字符串收以便区分类型与范围错误。"""
    p = LabArgumentParser(description='Caldera agent heartbeat lab (R-C2X-88, loopback only)')
    p.add_argument('--config', help='JSON config path (CSKF_CONFIG)')
    p.add_argument('--c2-host', dest='c2_host', help='must be 127.0.0.1')
    p.add_argument('--beacon-interval', dest='beacon_interval', help='D02 baseline seconds')
    p.add_argument('--jitter', help='D02 jitter percent 0..90')
    p.add_argument('--agent-paw', dest='agent_paw', help='test paw [A-Za-z0-9_.-]')
    p.add_argument('--contact-name', dest='contact_name', help='initial contact label')
    p.add_argument('--http-port', dest='http_port', help='loopback HTTP port 1024..65535')
    p.add_argument('--udp-port', dest='udp_port', help='loopback UDP port 1024..65535')
    p.add_argument('--agents-sleep-min', dest='agents_sleep_min', help='lab agents sleep_min')
    p.add_argument('--agents-sleep-max', dest='agents_sleep_max', help='lab agents sleep_max')
    p.add_argument('--agents-watchdog', dest='agents_watchdog', help='lab agents watchdog')
    p.add_argument('--time-offset-ms', dest='time_offset_ms', help='agent clock offset ms')
    p.add_argument('--log-file', dest='log_file', help='JSONL path or - for stderr')
    p.add_argument('--log-level', dest='log_level', help='DEBUG|INFO|WARN|ERROR')
    p.add_argument('--no-bootstrap', action='store_true', help='disable bootstrap link stub')
    p.add_argument('--selftest', action='store_true', help='offline checks, no sockets/files')
    return p


def merge_config(argv: List[str]) -> Tuple[Dict[str, Any], List[str]]:
    """四层合并入口；输入 argv（不含程序名），返回 (合并字典, JSON 未知字段名列表)。

    本函数不打开 socket；配置文件错误由 load_config_file 抛 CardError。
    """
    args = build_parser().parse_args(list(argv))
    # CSKF_CONFIG 为空串视同未设置；显式来源标记决定是否允许文件缺失。
    env_cfg = os.environ.get('CSKF_CONFIG')
    explicit = bool(args.config or env_cfg)
    cfg_path = args.config or env_cfg or './cskf.json'
    file_data = load_config_file(cfg_path, explicit)
    merged = dict(DEFAULTS)
    # 只接受 DEFAULTS 已知键进入 JSON 层，未知键留给 WARN 日志计数。
    for key, value in file_data.items():
        if key in DEFAULTS:
            merged[key] = value
    unknown = sorted(k for k in file_data if k not in DEFAULTS)
    # 环境变量层只覆盖非空值，避免空串清掉下层配置。
    for key, env_name in ENV_MAP.items():
        value = os.environ.get(env_name)
        if value:
            merged[key] = value
    # 命令行层只覆盖显式给出的非 None 值。
    for key in DEFAULTS:
        cli_value = getattr(args, key, None)
        if cli_value is not None:
            merged[key] = cli_value
    merged['selftest_mode'] = bool(args.selftest)
    if args.no_bootstrap:
        merged['bootstrap_enabled'] = False
    return merged, unknown


def _decimal_int(value: Any, field: str) -> int:
    """把 JSON 整数或十进制字符串转成 int；布尔、浮点与带空格/字母文本抛 E_VERIFY(3)。"""
    # 允许负号（time_offset_ms 可为负），其余字符必须是 ASCII 数字。
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise CardError(3, 'E_VERIFY', field + ' has wrong type')
    text = str(value)
    if not re.fullmatch(r'-?[0-9]+', text):
        raise CardError(3, 'E_VERIFY', field + ' is not decimal integer')
    return int(text, 10)


def validate_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """校验最终配置并派生 server_url；输入合并字典，输出补齐派生键的同名字典。

    格式/越界/枚举非法抛 E_ARG(1)，数值或布尔类型不符抛 E_VERIFY(3)，不访问网络与磁盘。
    """
    host = cfg['c2_host']
    if not isinstance(host, str) or host != '127.0.0.1':
        raise CardError(1, 'E_ARG', 'c2_host must be loopback 127.0.0.1')
    ranges = {
        'beacon_interval': (1, 86400), 'jitter': (0, 90),
        'http_port': (1024, 65535), 'udp_port': (1024, 65535),
        'agents_sleep_min': (1, 86400), 'agents_sleep_max': (1, 86400),
        'agents_watchdog': (0, 86400), 'time_offset_ms': (-300000, 300000),
    }
    # 逐项转十进制并检查闭区间，写回规范化 int 供后续算术使用。
    for field, (lo, hi) in ranges.items():
        num = _decimal_int(cfg[field], field)
        if not lo <= num <= hi:
            raise CardError(1, 'E_ARG', '%s out of range' % field)
        cfg[field] = num
    if cfg['agents_sleep_min'] > cfg['agents_sleep_max']:
        raise CardError(1, 'E_ARG', 'agents_sleep_min exceeds agents_sleep_max')
    paw = cfg['agent_paw']
    if not isinstance(paw, str) or not PAW_PATTERN.fullmatch(paw):
        raise CardError(1, 'E_ARG', 'invalid agent_paw characters')
    contact = cfg['contact_name']
    if not isinstance(contact, str) or not CONTACT_PATTERN.fullmatch(contact):
        raise CardError(1, 'E_ARG', 'invalid contact_name')
    level = cfg['log_level']
    if not isinstance(level, str) or level not in LOG_LEVELS:
        raise CardError(1, 'E_ARG', 'invalid log_level enum')
    log_file = cfg['log_file']
    if not isinstance(log_file, str) or not log_file or len(log_file) > 260:
        raise CardError(1, 'E_ARG', 'invalid log_file path')
    result_dir = cfg['result_dir']
    if (not isinstance(result_dir, str) or not result_dir or len(result_dir) > 260
            or '..' in re.split(r'[/\\]+', result_dir)):
        raise CardError(1, 'E_ARG', 'result_dir invalid or contains parent traversal')
    if not isinstance(cfg['bootstrap_enabled'], bool):
        raise CardError(3, 'E_VERIFY', 'bootstrap_enabled must be boolean')
    # 完整 URL 供 Agent.__init__ 的 urlparse 重组为 scheme://host:port。
    cfg['server_url'] = 'http://127.0.0.1:%d' % cfg['http_port']
    return cfg
```
条件：见卡头前提；本段只在内存中合并与校验参数，不创建目录、不绑定端口；`--selftest` 仍完整走一遍四层合并与校验，确保自检覆盖真实配置入口。
检测/噪声：非法参数在打开 socket 与写结果文件前被拒绝，并输出一行 `fatal` JSONL（日志尚未打开时写 stderr 文本）；`config.loaded` 只含非敏感配置摘要。

### 4. Executor/Ability/Link/Instruction/Result/Operation 数据模型

本段给出服务端核心对象的最小等价数据类。`LabLink` 保留 `command`（Base64 文本）、`states`（类属性字典）、`collect`/`finish` 时间、`output` 布尔标记与 `cleanup`/`deadman`；`LabInstruction` 的构造参数名与 `contact_svc.py` 第 190–198 行完全一致；`LabResult` 的默认值与 `c_result.py` 第 30–38 行逐字一致；`LabExecutor.parsers` 与 `LabAbility.HOOKS` 是 `_save` 分支直接访问的属性，缺一个就会被 `_save` 的 `except` 静默吞掉。

```python
# caldera_agent_protocol.py 第 4/12 段：Executor/Ability/Link/Instruction/Result/Operation 数据模型


class LabExecutor:
    """Executor 替身：只提供 _convert_link_to_instruction 与 _save 读取的属性，不执行命令。"""

    def __init__(self, name: str = 'sh', timeout: int = 60,
                 payloads: Optional[List[Any]] = None, uploads: Optional[List[Any]] = None,
                 test: str = 'echo lab-test'):
        # name/timeout/payloads/uploads 进 Instruction；test 供 bootstrap 替身取文本。
        self.name = name
        self.timeout = int(timeout)
        self.payloads = list(payloads) if payloads else []
        self.uploads = list(uploads) if uploads else []
        self.test = test
        # _save L134/L138/L140 直接读 link.executor.parsers；空列表代表无输出解析器。
        self.parsers: List[Any] = []


class LabAbility:
    """Ability 替身：携带 delete_payload 与空 HOOKS，跳过真实能力后处理钩子。"""

    def __init__(self, ability_id: str = 'lab-ability-1', delete_payload: bool = True):
        # _postprocess_link_result 先判 HOOKS 真值；空字典表示不做外部后处理。
        self.ability_id = ability_id
        self.delete_payload = bool(delete_payload)
        self.HOOKS: Dict[str, Any] = {}


class LabLink:
    """c_link.Link 最小模型：status 默认 EXECUTE(-3)，collect 在转换指令时写 UTC datetime。"""

    # 类属性 states 让 c.states['EXECUTE'] 与上游写法一致。
    states = LINK_STATES

    def __init__(self, link_id: str, paw: str, command_text: str, executor: LabExecutor,
                 ability: Optional[LabAbility] = None, status: int = -3, jitter: int = 0,
                 cleanup: int = 0, deadman: bool = False, collect: Any = None):
        self.id = link_id
        self.paw = paw
        # 上游 link.command 保存 Base64 编码后的命令文本。
        self.command = encode_b64(command_text)
        self.executor = executor
        self.ability = ability if ability is not None else LabAbility()
        self.status = int(status)
        self.jitter = int(jitter)
        self.cleanup = cleanup
        self.deadman = bool(deadman)
        self.collect = collect
        self.finish: Optional[str] = None
        self.pid = 0
        # 上游 _save 写 link.output = True 布尔标记，不是保存 stdout 字符串。
        self.output = False
        self.agent_reported_time: Optional[datetime] = None
        # 教学观测附加字段：finish 与 agent_reported_time 的毫秒差，不参与上游逻辑。
        self.lab_clock_offset_ms: Optional[int] = None

    @property
    def unique(self) -> str:
        """返回 link.unique（BaseObject.hash(link.id) 的 16 hex 替身）；用于 Instruction.id。"""
        return short_hash(str(self.id))

    @property
    def raw_command(self) -> str:
        """解码 Base64 command 供内部核对；非法 Base64 抛异常，不在此吞掉。"""
        return decode_b64(self.command)


class LabInstruction:
    """Instruction 构造替身；参数顺序与名称严格对齐 contact_svc.py 第 190-198 行。"""

    def __init__(self, id: str, sleep: int, command: str, executor: str, timeout: int,
                 payloads: List[Any], uploads: List[Any], deadman: bool,
                 delete_payload: bool):
        self.id = id
        self.sleep = sleep
        self.command = command
        self.executor = executor
        self.timeout = timeout
        self.payloads = payloads
        self.uploads = uploads
        self.deadman = deadman
        self.delete_payload = delete_payload

    @property
    def display(self) -> Dict[str, Any]:
        """HTTP 响应中 json.dumps(i.display) 的对象替身；精确 display 键以未归档 c_instruction.py 为准。"""
        return dict(id=self.id, sleep=self.sleep, command=self.command,
                    executor=self.executor, timeout=self.timeout,
                    payloads=self.payloads, uploads=self.uploads,
                    deadman=self.deadman, delete_payload=self.delete_payload)


class LabResult:
    """c_result.Result 构造签名复刻：id/output 必填，其余默认与 c_result.py L30-38 一致。"""

    def __init__(self, id: str, output: str, stderr: str = '', exit_code: Any = '',
                 pid: Any = 0, status: Any = 0, agent_reported_time: Any = None):
        # 不做类型强转：Result(**result) 直连路径下强转发生在 _save 的 int()。
        self.id = id
        self.output = output
        self.stderr = stderr
        self.exit_code = exit_code
        self.pid = pid
        self.status = status
        self.agent_reported_time = agent_reported_time


class LabOperation:
    """未结束 operation 替身；finish=None 才会被 _get_instructions 与 _add_agent_to_operation 选中。"""

    def __init__(self, name: str, group: Optional[str] = None, jitter: str = '2/8',
                 access: str = 'RED'):
        self.name = name
        self.group = group
        self.jitter = jitter
        self.access = access
        self.finish: Optional[str] = None
        self.chain: List[LabLink] = []
        self.agents: List[Any] = []
```
条件：仅在隔离靶场模型内构造；`command_text` 必须是无害测试文本（如 `echo ...`），所有 executor 只携带元数据，从不启动子进程。
检测/噪声：纯内存对象分配，无独立网络或磁盘行为；只有在后续 `_save` 被调用并写入 `result_files` 或 `result_dir` 时才产生文件事件。

### 5. Agent 模型：初始化、Schema.load 过滤、心跳更新与 calculate_sleep

本段实现 `LabAgent`（对应 `c_agent.py`）。`__init__` 保留第 115–160 行参数默认值、`platform.lower()`、`urlparse` 规范化 `server`、6 位小写字母 `paw` 生成与 `created`/`last_seen`/`last_trusted_seen` 时间戳；`load` 复现 `pre_load` 去 `None`、弹只读键与未知键拒绝。`heartbeat_modification` 不碰 `sleep_min/sleep_max/watchdog`；`gui_modification` 与 `kill` 分别对应 GUI 参数调整和 kill 语义；`calculate_sleep` 用 `jitter_range('%d/%d')` 取整数秒。

```python
# caldera_agent_protocol.py 第 5/12 段：Agent 模型（初始化、load、心跳更新与休眠计算）
# AgentFieldsSchema 允许加载的键（c_agent.py L18-43、L49）；dump_only 键在 pre_load 被弹出。
AGENT_LOAD_FIELDS = {
    'paw', 'sleep_min', 'sleep_max', 'watchdog', 'group', 'architecture', 'platform',
    'server', 'upstream_dest', 'username', 'location', 'pid', 'ppid', 'trusted',
    'executors', 'privilege', 'exe_name', 'host', 'contact', 'proxy_receivers',
    'proxy_chain', 'origin_link_id', 'deadman_enabled', 'available_contacts',
    'host_ip_addrs', 'pending_contact',
}


class LabAgent:
    """c_agent.Agent 行为模型；不执行 ability，只维护字段、心跳时间与休眠/看门狗参数。"""

    def __init__(self, sleep_min: int = 30, sleep_max: int = 60, watchdog: int = 0,
                 platform: str = 'unknown', server: str = 'unknown', host: str = 'unknown',
                 username: str = 'unknown', architecture: str = 'unknown', group: str = 'red',
                 location: str = 'unknown', pid: int = 0, ppid: int = 0, trusted: bool = True,
                 executors: Any = (), privilege: str = 'User', exe_name: str = 'unknown',
                 contact: str = 'unknown', paw: Optional[str] = None,
                 proxy_receivers: Optional[Dict[str, Any]] = None,
                 proxy_chain: Optional[List[Any]] = None, origin_link_id: str = '',
                 deadman_enabled: bool = False,
                 available_contacts: Optional[List[str]] = None,
                 host_ip_addrs: Optional[List[str]] = None,
                 upstream_dest: Optional[str] = None, pending_contact: Optional[str] = None,
                 untrusted_timer: int = 90):
        # paw 为空时 generate_name(size=6) 用 6 位小写字母替身；非空原样使用（清洗已在 handle_heartbeat 做）。
        self.paw = paw if paw else ''.join(random.choice(string.ascii_lowercase) for _ in range(6))
        self.host = host
        self.username = username
        self.group = group
        self.architecture = architecture
        self.platform = platform.lower()
        # urlparse('unknown') 得到空 scheme/None 主机，与上游一样格式化为 '://None:None'。
        self.server = self._format_server(server)
        self.location = location
        self.pid = pid
        self.ppid = ppid
        self.trusted = trusted
        now = datetime.now(timezone.utc)
        self.created = now
        self.last_seen = now
        self.last_trusted_seen = now
        self.executors = executors
        self.privilege = privilege
        self.exe_name = exe_name
        self.sleep_min = int(sleep_min)
        self.sleep_max = int(sleep_max)
        self.watchdog = int(watchdog)
        self.contact = contact
        self.links: List[LabLink] = []
        self.access = 'BLUE' if group == 'blue' else 'RED'
        self.proxy_receivers = proxy_receivers if proxy_receivers else {}
        self.proxy_chain = proxy_chain if proxy_chain else []
        self.origin_link_id = origin_link_id
        self.deadman_enabled = deadman_enabled
        self.available_contacts = available_contacts if available_contacts else [contact]
        self.pending_contact = pending_contact if pending_contact else contact
        self.host_ip_addrs = host_ip_addrs if host_ip_addrs else []
        self.upstream_dest = self._format_server(upstream_dest) if upstream_dest else self.server
        # kill/GUI/executor 变更标志与上游私有字段一一对应；untrusted_timer 存自 agents 配置。
        self._executor_change_to_assign: Optional[Dict[str, str]] = None
        self._marked_for_stop = False
        self._stop_delivered = False
        self.untrusted_timer = int(untrusted_timer)

    @staticmethod
    def _format_server(url_text: str) -> str:
        """对应 c_agent.py L127-128：urlparse 后按 scheme://hostname:port 拼接，非法端口抛 ValueError。"""
        parsed = urlparse(url_text)
        return '%s://%s:%s' % (parsed.scheme, parsed.hostname, parsed.port)

    @classmethod
    def load(cls, data: Dict[str, Any], untrusted_timer: int = 90) -> 'LabAgent':
        """复现 Agent.load_schema.load：去 None、弹 dump_only、拒绝未知键后构造实例。

        输入 dict；返回 LabAgent；未知字段或 URL 端口非法抛 ValueError（由 HTTP 层转 500）。
        """
        if not isinstance(data, dict):
            raise ValueError('Agent.load expects dict')
        # remove_nulls：值为 None 的键全部去掉，避免覆盖 __init__ 默认值。
        cleaned = {k: v for k, v in data.items() if v is not None}
        # remove_properties：只读输出字段在进入 __init__ 前被静默弹出而非报错。
        for key in ('display_name', 'created', 'last_seen', 'links', 'status'):
            cleaned.pop(key, None)
        unknown = set(cleaned) - AGENT_LOAD_FIELDS
        if unknown:
            raise ValueError('unknown agent profile fields rejected')
        return cls(untrusted_timer=untrusted_timer, **cleaned)

    def update(self, name: str, value: Any) -> None:
        """模拟 BaseObject.update：值非 None 时写入实例属性，None 不覆盖已有字段（函数未归档说明见易错点 4）。"""
        if value is not None:
            setattr(self, name, value)

    async def heartbeat_modification(self, **kwargs: Any) -> None:
        """c_agent.py L210-237：刷新 last_seen/last_trusted_seen 与白名单动态字段，不改 sleep/watchdog。"""
        now = datetime.now(timezone.utc)
        self.last_seen = now
        # 只有 trusted agent 才同步推进 last_trusted_seen。
        if self.trusted:
            self.last_trusted_seen = now
        for field in ('pid', 'ppid', 'server', 'exe_name', 'location', 'privilege', 'host',
                      'username', 'architecture', 'platform', 'proxy_receivers',
                      'proxy_chain', 'deadman_enabled', 'contact', 'host_ip_addrs',
                      'upstream_dest'):
            self.update(field, kwargs.get(field))
        # 待分配 executor 变更期间忽略心跳上报的 executors，避免覆盖服务端意图。
        if not self._executor_change_to_assign:
            self.update('executors', kwargs.get('executors'))
        # 若已被标记 kill 且尚未送达停止，本次心跳视为停止指令已送达。
        if self._marked_for_stop and not self._stop_delivered:
            self._stop_delivered = True

    async def gui_modification(self, **kwargs: Any) -> None:
        """c_agent.py L239-242：仅允许 GUI 六字段修改休眠区间、watchdog、group/trusted/pending_contact。"""
        for key in ('group', 'trusted', 'sleep_min', 'sleep_max', 'watchdog', 'pending_contact'):
            if kwargs.get(key) is not None:
                value = int(kwargs[key]) if key in ('sleep_min', 'sleep_max', 'watchdog') else kwargs[key]
                self.update(key, value)

    async def kill(self) -> None:
        """c_agent.py L244-250：置 watchdog=1、sleep 3/3 与待停止标志；只在模型内测试不触发进程退出。"""
        self.update('watchdog', 1)
        self.update('sleep_min', 3)
        self.update('sleep_max', 3)
        self._marked_for_stop = True
        self._stop_delivered = False

    async def calculate_sleep(self) -> int:
        """c_agent.py L175-176：拼 'sleep_min/sleep_max' 交给区间 jitter，返回整数秒。"""
        return jitter_range('%d/%d' % (self.sleep_min, self.sleep_max))

    @property
    def status(self) -> str:
        """c_agent.py L91-103：按 sleep_max+untrusted_timer 超时与 kill 送达状态返回 alive/pending kill/dead。"""
        diff = (datetime.now(timezone.utc) - self.last_seen).total_seconds()
        expired = diff > int(self.sleep_max) + self.untrusted_timer
        if self._marked_for_stop:
            return 'dead' if self._stop_delivered or expired else 'pending kill'
        return 'dead' if expired else 'alive'

    @property
    def executor_change_to_assign(self) -> Optional[Dict[str, str]]:
        """返回待下发 executor 变更（HTTP _beacon L33 读取）。"""
        return self._executor_change_to_assign

    def assign_pending_executor_change(self) -> Dict[str, Any]:
        """取出并清空待下发 executor 变更（HTTP _beacon L34 调用）；无变更时返回空字典。"""
        current = self._executor_change_to_assign or {}
        self._executor_change_to_assign = None
        return current
```
条件：见卡头前提；`LabAgent.load` 输入 profile 不含 `results`（已由 `handle_heartbeat` 弹出）与未知自定义键，否则按 schema 拒绝；`kill` 只改变模型字段。
检测/噪声：模型内字段变化本身不产生网络包；在真实服务端对应场景里，`gui_modification`/`kill` 只改变下一次响应中的 `sleep`/`watchdog` 值，主机侧终止行为由 agent 本地评估（本卡测试 agent 不实现自杀）。

### 6. ContactService 上半：report 装饰器、首报/轮询/回传入口与 agent 入库

本段从模块级 `report` 装饰器（`contact_svc.py` 第 16–24 行）开始定义 `LabContactService`，覆盖 `__init__`、`get_config`、link 索引登记、`store`（对应 `c_agent.py` 第 162–173 行的 `store(ram)`）、`_sanitize_paw`、`_add_agent_to_operation`、bootstrap/deadman link 替身与核心 `handle_heartbeat`。结果循环保留上游精确的异常顺序：`result['id']` 在 `_save` 前读取，`result['pid']` 在 `_save` 完成后的事件参数里读取。

```python
# caldera_agent_protocol.py 第 6/12 段：report 装饰器、handle_heartbeat 与 agent 入库


def report(func):
    """复刻 contact_svc.py L16-24 @report：每次成功心跳把解码命令与 UTC 日期记入 self.report。

    按 agent.contact.upper() 分组；func 抛异常时不追加；返回值原样透传。
    """

    async def wrapper(*args: Any, **kwargs: Any):
        agent, instructions = await func(*args, **kwargs)
        log = dict(paw=agent.paw, instructions=[decode_b64(i.command) for i in instructions],
                   date=utc_now())
        args[0].report[agent.contact.upper()].append(log)
        return agent, instructions

    return wrapper


class LabContactService:
    """ContactService 内存等价模型；get_service('data_svc'/'app_svc') 用自身索引与列表代替。"""

    def __init__(self, cfg: Dict[str, Any], logger: JsonlLogger,
                 persist_files: Optional[bool] = None):
        # self.log/report/contacts/tunnels 对应上游 __init__；self.agents 按 paw 索引。
        self.cfg = cfg
        self.logger = logger
        self.log = logger
        self.contacts: List[Any] = []
        self.tunnels: List[Any] = []
        self.report: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.agents: Dict[str, LabAgent] = {}
        self.operations: List[LabOperation] = []
        self.link_index: Dict[str, LabLink] = {}
        self.events: List[Dict[str, Any]] = []
        self.result_files: Dict[str, str] = {}
        self.learning_notes: List[str] = []
        # selftest 显式关闭落盘；正常回环靶场默认把结果文件写进 result_dir。
        self.persist_files = (not cfg.get('selftest_mode', False)) if persist_files is None else persist_files
        self.result_dir = cfg['result_dir']
        self.services = {'contact_svc': self}
        # agents.yml 对应的 agents 命名空间配置；bootstrap 默认 UUID 照录 agents.yml L1-2。
        bootstrap_ids = ['43b3754c-def4-4699-a673-1d85648fda6a'] if cfg['bootstrap_enabled'] else []
        self.agents_conf = {
            'sleep_min': cfg['agents_sleep_min'], 'sleep_max': cfg['agents_sleep_max'],
            'watchdog': cfg['agents_watchdog'], 'untrusted_timer': 90,
            'bootstrap_abilities': bootstrap_ids, 'deadman_abilities': [],
        }

    def get_config(self, name: str = 'agents', prop: Optional[str] = None) -> Any:
        """模拟 self.get_config(name='agents', prop=...)：只支持 agents 命名空间，缺键抛 KeyError。"""
        if name != 'agents':
            raise KeyError('unsupported config namespace: %s' % name)
        return self.agents_conf[prop] if prop is not None else self.agents_conf

    def register_link(self, link: LabLink, operation: LabOperation) -> None:
        """把预置 link 放进 operation.chain 并登记 unique 索引，供 _get_instructions/_save 查找。"""
        operation.chain.append(link)
        self.link_index[link.unique] = link

    def store_agent(self, agent: LabAgent) -> LabAgent:
        """复现 c_agent.Agent.store(ram)（L162-173）：paw/unique 已存在时只更新白名单字段并返回旧对象。"""
        existing = self.agents.get(agent.paw)
        if existing is None:
            self.agents[agent.paw] = agent
            return agent
        for field in ('group', 'trusted', 'sleep_min', 'sleep_max', 'watchdog', 'pending_contact'):
            existing.update(field, getattr(agent, field))
        return existing

    async def _sanitize_paw(self, input_paw: str) -> str:
        """contact_svc.py L106-112：re.sub(r'[^\\w.\\-]', '', input_paw)，非 str 时由 re 抛 TypeError。"""
        return re.sub(r'[^\w.\-]', '', input_paw)

    async def _add_agent_to_operation(self, agent: LabAgent) -> None:
        """contact_svc.py L200-212：未结束 operation 中组相等或 op.group 为空时刷新 operation 成员。"""
        for op in [o for o in self.operations if o.finish is None]:
            if op.group == agent.group or not op.group:
                # 上游调用 op.update_operation_agents(self.get_services()) 经 rest_svc 重构组成员。
                if agent not in op.agents:
                    op.agents.append(agent)

    async def _bootstrap_links(self, agent: LabAgent, deadman: bool = False) -> List[LabLink]:
        """agent.bootstrap/deadman 的无害替身：不查 Stockpile ability，只生成一条 echo 测试 link 入 agent.links。"""
        conf_key = 'deadman_abilities' if deadman else 'bootstrap_abilities'
        if not self.agents_conf.get(conf_key) or not agent.executors:
            return []
        # 复现 _get_preferred_executor_name：psh 优先，其次 sh，否则 executors[0]。
        exec_name = 'psh' if 'psh' in agent.executors else ('sh' if 'sh' in agent.executors else agent.executors[0])
        text = 'echo deadman-check' if deadman else 'echo bootstrap-check'
        link_id = 'lab-bootstrap-%d' % (len(self.link_index) + 1)
        link = LabLink(link_id, agent.paw, text, LabExecutor(name=exec_name, test=text),
                       status=LINK_STATES['EXECUTE'], jitter=0, deadman=deadman)
        agent.links.append(link)
        self.link_index[link.unique] = link
        return [link]

    @report
    async def handle_heartbeat(self, **kwargs: Any) -> Tuple[LabAgent, List[LabInstruction]]:
        """contact_svc.py L57-93 主流程；输入 profile 展开键（含可选 results），输出 (agent, instructions)。

        新 agent 重复 sleep/watchdog 键抛 TypeError；results 非空返回空指令列表；
        result 缺 id/output 在保存前失败，缺 pid 在 _save 后的事件构造处抛 KeyError。
        """
        results = kwargs.pop('results', [])
        old_paw = kwargs.get('paw')
        if old_paw:
            kwargs['paw'] = await self._sanitize_paw(old_paw)
        lookup_paw = kwargs.get('paw', None)
        # data_svc.locate('agents', dict(paw=...))：None 不匹配任何已存非空 paw。
        found = [a for a in self.agents.values() if a.paw == lookup_paw] if lookup_paw is not None else []
        for agent in found:
            await agent.heartbeat_modification(**kwargs)
            self.logger.emit('DEBUG', 'heartbeat.incoming', session_id=short_hash(agent.paw),
                             msg='Incoming %s beacon from %s' % (agent.contact, agent.paw))
            for result in results:
                # L67-68 日志先取 result['id']，缺 id 在 Result/_save 之前抛 KeyError。
                self.logger.emit('DEBUG', 'result.recv', session_id=short_hash(agent.paw),
                                 msg='Received result for link %s from agent %s via contact %s'
                                     % (result['id'], agent.paw, agent.contact))
                # Result(**result) 多未知键抛 TypeError；_save 内部异常按上游自己吞掉。
                await self._save(LabResult(**result))
                operation = self._find_op_with_link(result['id'])
                access = operation.access if operation else 'RED'
                # L72-74 事件参数 result['pid'] 在 _save 之后读取：缺 pid 时结果已落盘但 HTTP 会报 500。
                self.events.append(dict(exchange='link', queue='completed',
                                        agent='%s$%s' % (agent.host, agent.username),
                                        pid=result['pid'], link_id=result['id'], access=access))
            if results:
                # L75-76：回传结果的心跳本次不下发新指令。
                return agent, []
            return agent, await self._get_instructions(agent)
        # L79-82：保持 dict(sleep_min=..., **kwargs) 函数调用语义，重名键真实抛 TypeError。
        agent_data = dict(sleep_min=self.get_config(name='agents', prop='sleep_min'),
                          sleep_max=self.get_config(name='agents', prop='sleep_max'),
                          watchdog=self.get_config(name='agents', prop='watchdog'),
                          **kwargs)
        loaded = LabAgent.load(agent_data, untrusted_timer=self.get_config(name='agents', prop='untrusted_timer'))
        agent = self.store_agent(loaded)
        await self._add_agent_to_operation(agent)
        self.logger.emit('INFO', 'heartbeat.first', session_id=short_hash(agent.paw),
                         msg='First time %s beacon from %s' % (agent.contact, agent.paw),
                         remote_addr='%s:%d' % (self.cfg['c2_host'], self.cfg['http_port']))
        # L87 bootstrap 与 L88-91 deadman 只在新建分支执行一次；模型仅写无害 link 替身。
        await self._bootstrap_links(agent, deadman=False)
        if agent.deadman_enabled:
            await self._bootstrap_links(agent, deadman=True)
        # L92 fire_event('agent', 'added')；agent.display 精确序列化在未归档基类，用 host$user 记录。
        self.events.append(dict(exchange='agent', queue='added',
                                agent='%s$%s' % (agent.host, agent.username)))
        return agent, await self._get_instructions(agent)
```
条件：见卡头前提；直接调用 `handle_heartbeat` 时 profile 中 `executors` 应为字符串列表（HTTP 路径天然是列表；若走 UDP `Handle.run`，先由它按逗号拆成列表）。
检测/噪声：对应上游应用 DEBUG 日志 `First time <contact> beacon from <paw>`（仅首报一次）、`Incoming <contact> beacon from <paw>`（后续每次心跳）与 `Received result for link ...`；`self.report` 只在内存中按 `agent.contact.upper()` 累积且重启即失，不能当作持久审计日志（见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 第 44 行）。

### 7. ContactService 下半：指令筛选转换、`_save` 与结果文件写入

本段紧接上段，仍以 4 空格缩进续写 `LabContactService` 的方法。`_get_instructions` 与 `_convert_link_to_instruction` 对齐 `contact_svc.py` 第 175–198 行；`_save` 对齐第 114–155 行，保留「先改 link 再解码/写文件、异常整体吞掉、找不到 link 也写文件」的顺序；真实解析器与学习器后台任务不执行，只把分支命中记入 `learning_notes` 供观察。

```python
# caldera_agent_protocol.py 第 7/12 段：_get_instructions、指令转换与 _save（续 LabContactService）

    async def _get_instructions(self, agent: LabAgent) -> List[LabInstruction]:
        """contact_svc.py L175-183：链上按 paw/未collect/EXECUTE 筛，agent.links 仅按未 collect 筛。"""
        ops = [op for op in self.operations if op.finish is None]
        instructions: List[LabInstruction] = []
        for link in [c for op in ops for c in op.chain
                     if c.paw == agent.paw and not c.collect and c.status == c.states['EXECUTE']]:
            instructions.append(self._convert_link_to_instruction(link))
        for link in [s_link for s_link in agent.links if not s_link.collect]:
            # 外层 for 变量名为 link，列表推导用 s_link，Python 3 中此处 link 就是当前 s_link。
            instructions.append(self._convert_link_to_instruction(link))
        return instructions

    @staticmethod
    def _convert_link_to_instruction(link: LabLink) -> LabInstruction:
        """contact_svc.py L186-198：先写 link.collect=now(UTC)，再按 cleanup 裁剪载荷列表构造 Instruction。"""
        # 下发即标记领取，无租约/超时重投；同一 link 第二次筛选会被 not c.collect 排除。
        link.collect = datetime.now(timezone.utc)
        payloads = [] if link.cleanup else link.executor.payloads
        uploads = [] if link.cleanup else link.executor.uploads
        return LabInstruction(id=link.unique, sleep=link.jitter, command=link.command,
                              executor=link.executor.name, timeout=link.executor.timeout,
                              payloads=payloads, uploads=uploads, deadman=link.deadman,
                              delete_payload=link.ability.delete_payload)

    def _find_link(self, result_id: str) -> Optional[LabLink]:
        """app_svc.find_link 替身：优先按 link.unique 命中（Instruction.id 即 unique），兼容原始 id。"""
        found = self.link_index.get(result_id)
        if found is not None:
            return found
        return next((l for l in self.link_index.values() if l.id == result_id), None)

    def _find_op_with_link(self, result_id: str) -> Optional[LabOperation]:
        """app_svc.find_op_with_link 替身：返回 chain 中包含该结果的 operation，找不到返回 None。"""
        target = self._find_link(result_id)
        if target is None:
            return None
        return next((op for op in self.operations if target in op.chain), None)

    async def _postprocess_link_result(self, result: str, link: LabLink) -> str:
        """contact_svc.py L156-159：仅在 ability.HOOKS 含该 executor 时调后处理；本卡 HOOKS 恒空直接原样返回。"""
        if link.ability.HOOKS and link.executor.name in link.ability.HOOKS:
            hook = link.ability.HOOKS[link.executor.name]
            processed = await hook.postprocess(base64.b64decode(result))
            return encode_b64(processed.decode('utf-8') if isinstance(processed, bytes) else str(processed))
        return result

    async def _save(self, result: LabResult) -> None:
        """contact_svc.py L114-155：更新 link、写 Base64(JSON(stdout/stderr/exit_code)) 结果文件并吞异常。"""
        try:
            link = self._find_link(result.id)
            if link:
                # L119-123：先写 pid/finish/status 与时间字段；int 转换失败直接跳到末尾 except。
                link.pid = int(result.pid)
                finish_dt = datetime.now(timezone.utc)
                link.finish = format_iso_z(finish_dt)
                previous_status = link.status
                link.status = int(result.status)
                if previous_status != link.status:
                    # c_link.py L142-156 status setter 触发状态变更事件；这里记入内存事件列表。
                    self.events.append(dict(exchange='link', queue='status_changed',
                                            link_id=link.unique, status=link.status))
                if result.agent_reported_time:
                    reported_dt = parse_agent_time(result.agent_reported_time)
                    link.agent_reported_time = reported_dt
                    # 正数表示 agent 报告时间早于服务端 finish（时钟慢或回传延迟）。
                    link.lab_clock_offset_ms = int(round((finish_dt - reported_dt).total_seconds() * 1000))
                if result.output or result.stderr:
                    link.output = True
                    result.output = await self._postprocess_link_result(result.output, link)
                    command_results = json.dumps(dict(
                        stdout=decode_b64(result.output, strip_newlines=False),
                        stderr=decode_b64(result.stderr, strip_newlines=False),
                        exit_code=result.exit_code))
                    self._write_result_file(result.id, encode_b64(command_results))
                    # L133-145 learning_svc / link.parse 分支只记命中说明，不创建真实后台任务。
                    operation = self._find_op_with_link(result.id)
                    if not operation and not link.executor.parsers:
                        self.learning_notes.append('learn:' + link.unique)
                    elif not operation:
                        self.learning_notes.append('parse-none:' + link.unique)
                    elif link.executor.parsers:
                        self.learning_notes.append('parse:' + link.unique)
                    elif getattr(operation, 'use_learning_parsers', False):
                        self.learning_notes.append('learn-op:' + link.unique)
                self.logger.emit('INFO', 'result.saved', session_id=short_hash(link.paw),
                                 task_id=link.unique,
                                 msg='link status=%d finish-agent_reported_offset_ms=%s written=%s'
                                     % (link.status, link.lab_clock_offset_ms,
                                        1 if link.output else 0))
            else:
                # L146-152：找不到 link 仍解码并写结果文件，即使 output/stderr 均为空也进入此分支。
                command_results = json.dumps(dict(
                    stdout=decode_b64(result.output, strip_newlines=False),
                    stderr=decode_b64(result.stderr, strip_newlines=False),
                    exit_code=result.exit_code))
                self._write_result_file(result.id, encode_b64(command_results))
        except Exception as exc:
            # L153-154 上游捕获一切异常只记日志、不向 handle_heartbeat 抛出；link 先前已写字段不回滚。
            self.logger.emit('ERROR', 'result.save_error', rc=3,
                             msg='Unexpected error occurred while saving link - %s' % type(exc).__name__,
                             err='E_VERIFY: result not fully saved')

    def _write_result_file(self, link_id: str, encoded_results: str) -> None:
        """file_svc.write_result_file 替身：内存留存并可选落盘 result_dir/<id>.result；拒绝路径分隔符。"""
        # result.id 来自客户端输入，落盘前必须禁止 '/'、'\\' 与 '..' 防止目录穿越。
        if not RESULT_NAME_PATTERN.fullmatch(link_id) or '..' in link_id:
            raise ValueError('unsafe result file id')
        self.result_files[link_id] = encoded_results
        if self.persist_files:
            os.makedirs(self.result_dir, exist_ok=True)
            path = os.path.join(self.result_dir, link_id + '.result')
            with open(path, 'w', encoding='ascii', newline='\n') as handle:
                handle.write(encoded_results + '\n')
            self.logger.emit('INFO', 'result.file', task_id=link_id,
                             msg='result file written name=%s bytes=%d' % (link_id + '.result', len(encoded_results)),
                             bytes_=len(encoded_results))
```
条件：段边界落在函数边界、续 `LabContactService` 类定义，拼合时保持 4 空格方法缩进；`result.output`/`stderr` 须为合法 Base64 文本，否则 `_save` 在写文件前捕获解码异常并返回（link 的 `status`/`finish` 已更新）。
检测/噪声：指令下发阶段在真实服务端表现为响应 `instructions` 非空、`link.collect` 时间被写入；结果阶段写结果文件（主机侧文件创建/修改审计，目录由 `file_svc` 决定）并改变 operation 报告中 `status`/`finish`/`agent_reported_time`（`c_operation.py` 同时导出 `collected_timestamp` 与 `finished_timestamp`）；未知 link id 也会留下结果文件这一异常迹象。

### 8. HTTP `POST /beacon` 接触点模型与访问日志

本段用标准库 `asyncio` 在 `127.0.0.1` 上实现真实回环 HTTP 端点：`CalderaHttpContact` 对应 `contact_http.py`（`POST /beacon`、Base64 请求/响应、成功 `200 text/plain; charset=utf-8`、异常返回 `None` 映射为 500 并记 `Malformed beacon`），并模拟 aiohttp 访问日志输出 `http.access` 事件与 `access_log` 列表。`beacon_body` 也可脱离 socket 在内存直接调用（自检用它验证三层编码）。

```python
# caldera_agent_protocol.py 第 8/12 段：回环 HTTP POST /beacon 接触点与访问日志


class CalderaHttpContact:
    """contact_http.Contact 的 stdlib 等价模型；name='http'，固定路由 POST /beacon，不校验令牌。"""

    def __init__(self, contact_svc: LabContactService, logger: JsonlLogger, name: str = 'http'):
        self.name = name
        self.description = 'Accept beacons through a REST API endpoint'
        self.contact_svc = contact_svc
        self.logger = logger
        self.server: Optional[asyncio.AbstractServer] = None
        self.access_log: List[Dict[str, Any]] = []

    async def start(self, host: str, port: int) -> None:
        """绑定回环 HTTP 监听（上游 start() 只注册路由，监听由 app_svc 建立，这里一并演示）。"""
        self.server = await asyncio.start_server(self._handle_client, host, port, limit=1048576)
        self.logger.emit('INFO', 'server.started', msg='http contact listening on loopback',
                         remote_addr='%s:%d' % (host, port))

    async def stop(self) -> None:
        """关闭监听 socket；上游 contact_http.py 没有 stop()，由宿主进程退出回收，本卡显式回收防残留。"""
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    async def beacon_body(self, raw_body: bytes, remote_addr: str = '') -> Optional[str]:
        """contact_http.py L20-38 _beacon：Base64 解码 JSON -> handle_heartbeat -> 组装信封再 Base64。

        成功返回 Base64 字符串；任何异常记 Malformed beacon 并返回 None（由外层映射 HTTP 500）。
        """
        try:
            profile = json.loads(decode_b64(raw_body.decode('ascii')))
            if not isinstance(profile, dict):
                raise ValueError('beacon profile must be JSON object')
            # L23-24：paw 缺省显式设 None；contact 未给时用接触点名，显式给 contact 值则保留。
            profile['paw'] = profile.get('paw')
            profile['contact'] = profile.get('contact', self.name)
            agent, instructions = await self.contact_svc.handle_heartbeat(**profile)
            response = dict(paw=agent.paw, sleep=await agent.calculate_sleep(),
                            watchdog=agent.watchdog,
                            instructions=json.dumps([json.dumps(i.display) for i in instructions]))
            if agent.pending_contact != agent.contact:
                response['new_contact'] = agent.pending_contact
            if agent.executor_change_to_assign:
                response['executor_change'] = agent.assign_pending_executor_change()
            return encode_b64(json.dumps(response))
        except Exception as exc:
            # 不输出 exc 原文以避免泄露畸形 profile 字段内容，保留异常类名与 Malformed beacon 短语。
            self.logger.emit('ERROR', 'beacon.malformed', rc=3,
                             msg='Malformed beacon: %s' % type(exc).__name__,
                             err='E_FRAME: HTTP /beacon returns 500', remote_addr=remote_addr or None)
            return None

    @staticmethod
    async def _write_response(writer: asyncio.StreamWriter, status: int, body: bytes) -> None:
        """写最小 HTTP/1.1 响应；成功 Content-Type 对齐 web.Response(text=...) 默认值。"""
        reasons = {200: 'OK', 400: 'Bad Request', 404: 'Not Found',
                   413: 'Request Entity Too Large', 500: 'Internal Server Error'}
        head = ('HTTP/1.1 %d %s\r\nContent-Type: text/plain; charset=utf-8\r\n'
                'Content-Length: %d\r\nConnection: close\r\n\r\n'
                % (status, reasons.get(status, 'Error'), len(body))).encode('ascii')
        writer.write(head + body)
        await writer.drain()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """处理单条 HTTP 连接：解析请求头与 Content-Length，按路由分派并记访问日志后关闭连接。"""
        peer = writer.get_extra_info('peername') or ('127.0.0.1', 0)
        remote = '%s:%s' % (peer[0], peer[1])
        started = time.monotonic()
        status, method, path, body, out = 500, '', '', b'', b''
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), timeout=10)
            lines = raw_head.decode('latin-1').split('\r\n')
            method, target, _ = lines[0].split()
            path = target.split('?', 1)[0]
            headers: Dict[str, str] = {}
            for line in lines[1:]:
                if ':' in line:
                    k, v = line.split(':', 1)
                    headers[k.strip().lower()] = v.strip()
            try:
                clen = int(headers.get('content-length', '0'))
            except ValueError:
                clen = -1
            if clen < 0:
                status = 400
            elif clen > MAX_BODY_BYTES:
                # 对应 aiohttp 按 client_max_size_mb 拒绝超限请求体。
                status = 413
            else:
                body = await asyncio.wait_for(reader.readexactly(clen), timeout=15) if clen else b''
                if method != 'POST' or path != '/beacon':
                    status = 404
                else:
                    encoded_resp = await self.beacon_body(body, remote)
                    # 上游 _beacon 异常无返回值，aiohttp 以 500 结束。
                    status, out = (200, encoded_resp.encode('ascii')) if encoded_resp is not None else (500, b'')
            await self._write_response(writer, status, out)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            status = 400
        except asyncio.TimeoutError:
            status = 408
        except OSError:
            status = 500
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass
        # 访问日志只记方法、路径、状态、字节数与耗时，不记 Base64 正文或 Cookie 等头。
        dur = int((time.monotonic() - started) * 1000)
        self.access_log.append(dict(ts=utc_now(), method=method, path=path, status=status,
                                    req_bytes=len(body), resp_bytes=len(out), duration_ms=dur))
        self.logger.emit('INFO' if status == 200 else 'WARN', 'http.access',
                         rc=0 if status == 200 else 3,
                         msg='%s %s status=%d resp_bytes=%d' % (method or '-', path or '-', status, len(out)),
                         remote_addr=remote, bytes_=len(body), duration_ms=dur)
```
条件：只在 `127.0.0.1` 绑定高端口运行；请求体必须是合法 Base64 JSON 才回 200。本模型不是 aiohttp，响应不含真实 aiohttp 的 `Server` 头与默认错误页正文，抓包比对时不要把这些差异当上游指纹。
检测/噪声：HTTP 侧产生 `POST /beacon` 访问日志与周期性回环短连接（每次响应 `Connection: close`，对应 Sysmon 3/Zeek `http.log`/`conn.log`）；畸形请求产生 `Malformed beacon` ERROR 与 HTTP 500（上游 aiohttp 同理）。

### 9. UDP `contact_udp` 与 `h_beacon` 处理及 `roger` 回执

本段实现 `BeaconHandle`、`LabUdpHandler` 与 `LabUdpContact` 三个类，对应 `contact_udp.py` 的 `Contact`/`Handler` 与 `h_beacon.py` 的 `Handle`。保留 `tag` 在列表推导条件中被 `pop`、逗号拆 `executors`、强制 `contact='udp'`、丢弃心跳返回指令与新建临时 UDP 套接字发 `roger` 的原语义，同时补充句柄显式关闭与任务强引用防 GC 两处清理加固（已在注释中标明）。

```python
# caldera_agent_protocol.py 第 9/12 段：UDP contact_udp 与 h_beacon 处理及 roger 回执


class BeaconHandle:
    """handles/h_beacon.py Handle：tag 默认 'beacon'，run 忽略心跳返回指令只可选发 roger。"""

    def __init__(self, tag: str = 'beacon'):
        self.tag = tag

    @staticmethod
    async def run(message: Dict[str, Any], services: Dict[str, Any], caller: str) -> None:
        """h_beacon.py L10-18 逐行对应；执行顺序为 pop callback -> 拆 executors -> contact=udp -> 心跳 -> roger。"""
        callback = message.pop('callback', None)
        # 若 message 中 executors 是列表或 None，.split(',') 抛 AttributeError 并被上层 debug 捕获。
        message['executors'] = [e for e in message.get('executors', '').split(',') if e]
        message['contact'] = 'udp'
        # 关键：返回的 (agent, instructions) 被丢弃，链上 link 的 collect 却已在 handle_heartbeat 内写入。
        await services.get('contact_svc').handle_heartbeat(**message)
        if callback:
            # 上游未显式 close（靠 CPython 引用计数回收），这里 finally close 避免句柄滞留，参数完全一致。
            sock = socket.socket(family=socket.AF_INET, type=socket.SOCK_DGRAM)
            try:
                # caller 来自数据报源 IP（不是消息内字段），目标端口 int(callback)，载荷固定 b'roger'。
                sock.sendto('roger'.encode(), (caller, int(callback)))
            finally:
                sock.close()


class LabUdpHandler(asyncio.DatagramProtocol):
    """contact_udp.py L29-47 Handler 模型：handles 固定 [Handle('beacon')]，异常只写 DEBUG 不回包。"""

    def __init__(self, services: Dict[str, Any], logger: JsonlLogger):
        super().__init__()
        self.services = services
        self.logger = logger
        self.handles = [BeaconHandle(tag='beacon')]
        self.tasks: set = set()
        self.transport: Optional[asyncio.DatagramTransport] = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        """asyncio 回调：保存 UDP transport 供 stop() 关闭。"""
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """同步收包回调：记录数据报元数据并 create_task 起异步处理协程，立即返回不阻塞 socket。"""
        self.logger.emit('DEBUG', 'udp.datagram', msg='udp datagram received', bytes_=len(data),
                         remote_addr='%s:%d' % (addr[0], addr[1]))
        task = asyncio.get_event_loop().create_task(self._handle_msg(data, addr))
        # 上游未保存 task 引用可能被 GC；本卡保留强引用直到完成，属教学加固而非协议变化。
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _handle_msg(self, data: bytes, addr: Tuple[str, int]) -> None:
        """复刻 L40-46：UTF-8 JSON -> 列表推导里 pop('tag') 匹配 handle -> run；异常只记 debug。"""
        try:
            message = json.loads(data.decode())
            for handle in [h for h in self.handles if h.tag == message.pop('tag')]:
                await handle.run(message, self.services, addr[0])
        except Exception as exc:
            # 不回包、不退出进程；上游 self.log.debug(e) 在默认 INFO 级别下甚至不落文本日志。
            self.logger.emit('DEBUG', 'udp.error', rc=3, msg='udp datagram error: %s' % type(exc).__name__)


class LabUdpContact:
    """contact_udp.Contact 包装：start 按 (host, port) 建 datagram endpoint，stop 关 transport 并收任务。"""

    def __init__(self, services: Dict[str, Any], logger: JsonlLogger):
        self.services = services
        self.logger = logger
        self.handler = LabUdpHandler(services, logger)
        self.transport: Optional[asyncio.DatagramTransport] = None

    async def start(self, host: str, port: int) -> None:
        """对应 Contact.start L18-22；host 已由配置校验锁定 127.0.0.1。"""
        loop = asyncio.get_event_loop()
        self.transport, _ = await loop.create_datagram_endpoint(
            lambda: self.handler, local_addr=(host, port))
        self.logger.emit('INFO', 'server.started', msg='udp contact listening on loopback',
                         remote_addr='%s:%d' % (host, port))

    async def stop(self) -> None:
        """关闭 UDP transport 并等待在途 handler 任务结束或取消，避免进程退出后悬挂。"""
        if self.transport is not None:
            self.transport.close()
            self.transport = None
        pending = list(self.handler.tasks)
        for task in pending:
            if not task.done():
                task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
```
条件：只在 `127.0.0.1` 绑定高端口运行；UDP 报文必须是 UTF-8 JSON 对象且带 `tag: 'beacon'`、字符串形式 `executors` 与可转换整数的 `callback` 才回 `roger`；UDP 测试应在 HTTP 指令已领取后执行，避免 `collect` 已写而指令被丢弃。
检测/噪声：UDP 侧可看到入站 JSON 数据报与从服务端临时源端口发往 `(caller, callback)` 的 5 字节 `roger` 出站数据报；`Handle` 把 `agent.contact` 改成 `'udp'`，后续普通 HTTP 心跳若不带显式 `contact` 又会被 `_beacon` 默认改回 `'http'`。

### 10. 自写最小测试 agent（仅本机回环、只回显模拟结果）

库内没有 agent 客户端源码，本段按服务端期望与官方 How to Build Agents 契约自写最小测试 agent。它发 HTTP `POST /beacon` 时 profile 用列表 `executors`，收到响应后更新 `paw/sleep/watchdog` 并对 `instructions` 做两层 `json.loads`；模拟“执行”只拼接固定文本与命令长度，绝不启动子进程；结果放进 `results` 走同一 `/beacon` 回传。UDP 测试把 `executors` 改为逗号字符串并接收 `roger`。

```python
# caldera_agent_protocol.py 第 10/12 段：本机回环最小测试 agent


class LabAgentClient:
    """按服务端期望编写的最小测试 agent；不读取真实主机名/PID，不调用任何命令执行 API。"""

    def __init__(self, cfg: Dict[str, Any], logger: JsonlLogger):
        self.cfg = cfg
        self.logger = logger
        self.paw: Optional[str] = cfg['agent_paw']
        self.contact: str = cfg['contact_name']
        self.sleep: Optional[int] = None
        self.watchdog: Optional[int] = None

    def build_profile(self) -> Dict[str, Any]:
        """构造 HTTP profile：含完整 server URL 与列表 executors，刻意不带 sleep_min/max/watchdog。"""
        # pid/ppid 用固定测试数值而非 os.getpid()，避免日志与数据库写入测试宿主真实 PID。
        return dict(paw=self.paw, platform='linux', architecture='amd64', host='lab-host',
                    username='labuser', pid=4321, ppid=100, privilege='User', executors=['sh'],
                    server=self.cfg['server_url'], exe_name='lab-agent', location='lab-test',
                    group='red', contact=self.contact, deadman_enabled=False)

    async def http_post_beacon(self, payload: Dict[str, Any]) -> Tuple[int, Optional[Dict[str, Any]]]:
        """把 profile Base64 后 POST /beacon 并解码响应；非 200 返回 (status, None) 不抛异常供失败观察。"""
        body = encode_b64(json.dumps(payload)).encode('ascii')
        started = time.monotonic()
        writer: Optional[asyncio.StreamWriter] = None
        try:
            # 目标固定 127.0.0.1，不复用任何外部代理或 DNS 解析。
            reader, writer = await asyncio.open_connection('127.0.0.1', self.cfg['http_port'])
            head = ('POST /beacon HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUser-Agent: lab-min-agent/1.0\r\n'
                    'Content-Length: %d\r\nConnection: close\r\n\r\n'
                    % (self.cfg['http_port'], len(body))).encode('ascii')
            writer.write(head + body)
            await writer.drain()
            status_line = await asyncio.wait_for(reader.readline(), timeout=10)
            parts = status_line.decode('latin-1').split()
            if len(parts) < 2 or not parts[0].startswith('HTTP/'):
                raise ValueError('invalid HTTP status line')
            status = int(parts[1])
            content_length = 0
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=10)
                if line in (b'\r\n', b'\n', b''):
                    break
                if b':' in line:
                    k, v = line.decode('latin-1').split(':', 1)
                    if k.strip().lower() == 'content-length':
                        content_length = int(v.strip())
            raw_resp = (await asyncio.wait_for(reader.readexactly(content_length), timeout=15)
                        if content_length else b'')
        except asyncio.TimeoutError as exc:
            raise CardError(2, 'E_TIMEOUT', 'http beacon response timeout') from exc
        except (OSError, ValueError) as exc:
            raise CardError(2, 'E_NET', 'http beacon connection/protocol error') from exc
        finally:
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass
        duration = int((time.monotonic() - started) * 1000)
        if status != 200:
            # D02 基线参考下界只用于观测对照日志，不冒充 Caldera 原生 sleep。
            d02_low = self.cfg['beacon_interval'] * (1.0 - self.cfg['jitter'] / 100.0)
            self.logger.emit('WARN', 'beacon.failed', rc=2, duration_ms=duration,
                             msg='beacon failed status=%d d02_ref_low=%.1f' % (status, d02_low))
            return status, None
        try:
            decoded = json.loads(decode_b64(raw_resp.decode('ascii')))
        except Exception as exc:
            raise CardError(3, 'E_VERIFY', 'beacon response Base64/JSON invalid') from exc
        if not isinstance(decoded, dict):
            raise CardError(3, 'E_VERIFY', 'beacon response JSON not an object')
        return status, decoded

    async def heartbeat(self, extra: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """发一次无 results 的普通心跳，更新 paw/sleep/watchdog，解开两层 JSON instructions。"""
        profile = self.build_profile()
        if extra:
            profile.update(extra)
        status, resp = await self.http_post_beacon(profile)
        if status != 200 or resp is None:
            raise CardError(2, 'E_NET', 'required heartbeat failed with HTTP status %s' % status)
        outer = json.loads(resp['instructions'])
        if not isinstance(outer, list) or any(not isinstance(s, str) for s in outer):
            raise CardError(3, 'E_VERIFY', 'instructions is not list of JSON strings')
        # 上游是 json.dumps([json.dumps(i.display) ...])：第一次得字符串列表，第二次得指令字典。
        instructions = [json.loads(item) for item in outer]
        if any(not isinstance(item, dict) for item in instructions):
            raise CardError(3, 'E_VERIFY', 'decoded instruction is not dict')
        # 必须采纳服务端返回的 paw；脏 paw 清洗或服务端生成 paw 都靠这一步收敛。
        self.paw = resp['paw']
        self.sleep = int(resp['sleep'])
        self.watchdog = int(resp['watchdog'])
        lo = self.cfg['beacon_interval'] * (1.0 - self.cfg['jitter'] / 100.0)
        hi = self.cfg['beacon_interval'] * (1.0 + self.cfg['jitter'] / 100.0)
        self.logger.emit('INFO', 'heartbeat.round', session_id=short_hash(self.paw or ''),
                         msg='paw=%s sleep=%d watchdog=%d instructions=%d contact=%s d02_ref=%.1f..%.1f'
                             % (self.paw, self.sleep, self.watchdog, len(instructions),
                                profile.get('contact', self.contact),
                                lo, hi))
        return resp, instructions

    async def simulate_instructions(self, instructions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """模拟执行返回 Result 七字段字典：首条 status=0，其余 status=1，以固定测试文本充当输出。"""
        results: List[Dict[str, Any]] = []
        for idx, ins in enumerate(instructions):
            # 只解码命令计算长度，不运行 shell/subprocess。
            cmd_text = decode_b64(ins['command'])
            status_code = 0 if idx == 0 else 1
            exit_code = '0' if status_code == 0 else '1'
            stderr_b64 = '' if status_code == 0 else encode_b64('lab simulated stderr')
            stdout_text = 'lab simulated stdout id=%s cmd_len=%d\n' % (ins['id'], len(cmd_text))
            # agent_reported_time 叠加配置的时钟偏移（默认 -1500ms 表示测试 agent 时钟偏慢）。
            agent_dt = datetime.fromtimestamp(time.time() + self.cfg['time_offset_ms'] / 1000.0,
                                              timezone.utc)
            # 严格只含 Result.__init__ 的七个参数名，避免 Result(**result) 触发未知关键字 TypeError。
            results.append(dict(id=ins['id'], output=encode_b64(stdout_text), stderr=stderr_b64,
                                exit_code=exit_code, pid='4321', status=status_code,
                                agent_reported_time=format_iso_z(agent_dt)))
            # 指令间暂停用 instruction.sleep（源自 link.jitter 秒数），与下次心跳 sleep 分开。
            pause = float(ins.get('sleep') or 0)
            if pause > 0:
                await asyncio.sleep(pause)
        return results

    async def report_results(self, results: List[Dict[str, Any]]) -> None:
        """把 results 放进同一 profile 副本回传 /beacon，并核对上游 L75-76 本次返回空指令列表。"""
        payload = self.build_profile()
        payload['results'] = results
        status, resp = await self.http_post_beacon(payload)
        if status != 200 or resp is None:
            raise CardError(2, 'E_NET', 'result report failed with HTTP status %s' % status)
        if json.loads(resp['instructions']) != []:
            raise CardError(3, 'E_VERIFY', 'results-bearing heartbeat returned non-empty instructions')
        self.logger.emit('INFO', 'result.reported', session_id=short_hash(self.paw or ''),
                         msg='reported %d results via /beacon; next instructions=0' % len(results))

    async def udp_beacon_once(self, udp_port: int) -> Tuple[bytes, int, int]:
        """向本机 UDP 接触点发 tag=beacon 数据报并收 roger；返回 (应答字节, 回执源端口, 本地回调端口)。"""
        loop = asyncio.get_event_loop()
        sock = socket.socket(family=socket.AF_INET, type=socket.SOCK_DGRAM)
        try:
            sock.bind(('127.0.0.1', 0))
            sock.setblocking(False)
            cb_port = sock.getsockname()[1]
            # UDP 用逗号分隔 executors 字符串；callback 用客户端临时端口接收回执。
            message = dict(tag='beacon', paw=self.paw, executors='sh,psh', platform='linux',
                           callback=cb_port, contact='client-supplied-but-overridden')
            raw = json.dumps(message).encode('utf-8')
            await loop.sock_sendto(sock, raw, ('127.0.0.1', udp_port))
            ack, src = await asyncio.wait_for(loop.sock_recvfrom(sock, 65535), timeout=5)
            self.logger.emit('INFO', 'udp.roger', session_id=short_hash(self.paw or ''),
                             msg='udp beacon handled; roger=%s src_port=%d cb_port=%d'
                                 % (ack.decode('ascii', 'replace'), src[1], cb_port),
                             remote_addr='%s:%d' % (src[0], src[1]), bytes_=len(ack))
            return ack, src[1], cb_port
        except asyncio.TimeoutError as exc:
            raise CardError(2, 'E_TIMEOUT', 'udp roger reply timeout') from exc
        finally:
            sock.close()
```
条件：只在 `127.0.0.1` 运行；UDP 阶段排在 HTTP 指令已全部领取并回传之后，避免 `h_beacon` 丢弃返回值导致未领 link 被 `collect` 消费；测试 agent 不对 `watchdog` 做进程自终止动作。
检测/噪声：HTTP 心跳与结果回传表现为发往同一回环端口 `/beacon` 的短连接 POST；同一 `paw` 跨多次请求复用；`agent_reported_time` 按 `time_offset_ms` 偏移，服务端 `finish - agent_reported_time` 可观测。进程侧只会看到 Python 测试进程与回环 socket（Sysmon 3），不会有 `sh`/`cmd`/`powershell` 子进程创建事件。

### 11. 场景数据构造与回环端到端编排

本段先布置三类 operation（`group='red'` 组匹配、`group=None` 空组通配、`group='blue'` 不匹配）与五类 chain link（两条应下发的普通/cleanup link、PAUSE 状态、他人 paw、已 `collect`），再依次跑首报取指令、`collect` 去重轮询、批量回传 `status` 0/1 并核对结果文件 Base64 往返、GUI 改休眠区间与 profile 改休眠被忽略验证、UDP `roger` 阶段，最后在 `finally` 关闭全部监听。

```python
# caldera_agent_protocol.py 第 11/12 段：靶场场景构造与回环端到端编排


def build_lab_operations(svc: LabContactService, agent_paw: str) -> Dict[str, Any]:
    """构造覆盖 _add_agent_to_operation 与 _get_instructions 各条件的内存场景，不发网络流量。"""
    # 三个组策略：红组精确匹配、group=None 通配、蓝组不匹配红 agent。
    op_red = LabOperation('lab-op-red', group='red', jitter='0/1')
    op_open = LabOperation('lab-op-open', group=None, jitter='2/8')
    op_blue = LabOperation('lab-op-blue', group='blue', jitter='2/8')
    svc.operations.extend([op_red, op_open, op_blue])
    # l1：普通 EXECUTE link，带 payloads/uploads；l2：cleanup=1，转换时载荷列表应为空。
    l1 = LabLink('lab-chain-001', agent_paw, 'echo lab-ok',
                 LabExecutor(name='sh', timeout=45, payloads=['lab-payload.bin'],
                             uploads=[{'source': 'up-src.txt', 'target': 'up-dst.txt'}]),
                 status=LINK_STATES['EXECUTE'], jitter=jitter_range(op_red.jitter))
    l2 = LabLink('lab-chain-002', agent_paw, 'echo lab-cleanup',
                 LabExecutor(name='sh', timeout=30, payloads=['cleanup-hide.bin'],
                             uploads=['cleanup-up.bin']),
                 status=LINK_STATES['EXECUTE'], jitter=0, cleanup=1)
    # 三个反例 link：PAUSE(-1)、属于别的 paw、已写 collect，均不应在普通心跳下发。
    l_paused = LabLink('lab-chain-paused', agent_paw, 'echo paused',
                       LabExecutor(name='sh'), status=LINK_STATES['PAUSE'])
    l_other = LabLink('lab-chain-other', 'otherpaw01', 'echo other',
                      LabExecutor(name='sh'), status=LINK_STATES['EXECUTE'])
    l_collected = LabLink('lab-chain-collected', agent_paw, 'echo collected',
                          LabExecutor(name='sh'), status=LINK_STATES['EXECUTE'],
                          collect=datetime.now(timezone.utc))
    for link in (l1, l2, l_paused, l_other, l_collected):
        svc.register_link(link, op_red)
    return {'ops': (op_red, op_open, op_blue), 'l1': l1, 'l2': l2,
            'excluded': [l_paused, l_other, l_collected]}


def _check(condition: bool, label: str) -> None:
    """教学断言辅助：条件为假时抛 CardError(3, 'E_VERIFY')，由 main 映射退出码 3。"""
    if not condition:
        raise CardError(3, 'E_VERIFY', 'lab assertion failed: ' + label)


async def run_lab(cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """在 127.0.0.1 上跑完整首报/轮询/回传/休眠变化/UDP 回执流程并回收监听；输出退出码 0 或抛 CardError。"""
    svc = LabContactService(cfg, logger)
    scene = build_lab_operations(svc, cfg['agent_paw'])
    http_contact = CalderaHttpContact(svc, logger)
    udp_contact = LabUdpContact(svc.services, logger)
    try:
        await http_contact.start(cfg['c2_host'], cfg['http_port'])
        await udp_contact.start(cfg['c2_host'], cfg['udp_port'])
        client = LabAgentClient(cfg, logger)
        # 1) 首报：无 results，领到 l1/l2 链上 link；若 bootstrap_enabled=True 还会附带 agent.links 替身 link。
        first_cfg_paw = cfg['agent_paw']
        _, ins1 = await client.heartbeat()
        got_ids = {i['id'] for i in ins1}
        expected_ids = {scene['l1'].unique, scene['l2'].unique}
        excluded_ids = {l.unique for l in scene['excluded']}
        _check(client.paw == first_cfg_paw, 'clean paw should stay unchanged')
        _check(expected_ids.issubset(got_ids) and not (got_ids & excluded_ids), 'instruction filter set')
        by_id = {i['id']: i for i in ins1}
        l1_instr, l2_instr = by_id[scene['l1'].unique], by_id[scene['l2'].unique]
        _check(bool(l1_instr['payloads']) and bool(l1_instr['uploads']), 'normal link keeps payloads/uploads')
        _check(l2_instr['payloads'] == [] and l2_instr['uploads'] == [], 'cleanup link clears payloads/uploads')
        _check(scene['l1'].collect is not None and scene['l2'].collect is not None, 'collect marked on send')
        # 立即再轮询：collect 已写且无租约重投，返回空指令列表。
        _, ins_empty = await client.heartbeat()
        _check(ins_empty == [], 'collected links must not be re-delivered')

        # 2) 模拟执行并回传 status 0/1 两条结果：响应 instructions 为空，link 状态与文件更新。
        results = await client.simulate_instructions(ins1)
        await client.report_results(results)
        l1, l2 = scene['l1'], scene['l2']
        _check((l1.status, l2.status) == (0, 1), 'link status 0/1 updated from results')
        _check(bool(l1.finish and l2.finish) and l1.output is True, 'link finish and output flag set')
        expected_offset = -cfg['time_offset_ms']
        _check(l1.lab_clock_offset_ms is not None
               and abs(l1.lab_clock_offset_ms - expected_offset) < 5000, 'agent_reported_time offset')
        # 解开写入文件（或内存）的 Base64 JSON，核对 stdout 保留换行与 stderr/exit_code。
        saved1 = json.loads(decode_b64(svc.result_files[l1.unique], strip_newlines=False))
        saved2 = json.loads(decode_b64(svc.result_files[l2.unique], strip_newlines=False))
        _check(saved1['stdout'].endswith('\n') and saved1['exit_code'] == '0', 'stdout newline and exit_code')
        _check(saved2['stderr'] == 'lab simulated stderr' and saved2['exit_code'] == '1', 'stderr roundtrip')

        # 3) GUI 改 sleep_min/max 后响应 sleep 落新区间；profile 自带 sleep/watchdog 不改已有 agent。
        agent = svc.agents[first_cfg_paw]
        await agent.gui_modification(sleep_min=5, sleep_max=7)
        _, ins_after = await client.heartbeat(extra={'sleep_min': 1, 'watchdog': 99})
        _check(agent.sleep_min == 5 and agent.sleep_max == 7 and ins_after == [], 'gui sleep range kept')
        _check(agent.watchdog == cfg['agents_watchdog'] and 5 <= int(client.sleep or 0) <= 7,
               'watchdog unchanged and sleep within 5..7')
        logger.emit('INFO', 'sleep.changed', session_id=short_hash(client.paw or ''),
                    msg='sleep/watchdog response observed: range=%d..%d sample_sleep=%d watchdog=%d'
                        % (agent.sleep_min, agent.sleep_max, int(client.sleep), int(client.watchdog)))

        # 4) 核对 operation 成员归属与 added/completed 事件记录。
        op_red, op_open, op_blue = scene['ops']
        _check(agent in op_red.agents and agent in op_open.agents and agent not in op_blue.agents,
               'operation group membership')
        _check(sum(1 for e in svc.events if e.get('queue') == 'completed') == len(results),
               'completed events count')

        # 5) UDP h_beacon 阶段：已无可领 link，不会丢指令；验证 executors 拆分、contact='udp' 与 roger。
        ack, reply_src_port, cb_port = await client.udp_beacon_once(cfg['udp_port'])
        _check(ack == b'roger' and reply_src_port != cfg['udp_port'] and reply_src_port != cb_port,
               'roger payload and ephemeral reply source port')
        _check(agent.contact == 'udp' and agent.executors == ['sh', 'psh']
               and len(svc.report.get('UDP', [])) >= 1, 'udp handle field normalization')
        logger.emit('INFO', 'lab.ok', session_id=short_hash(client.paw or ''),
                    msg='lab completed: http_access=%d saved_results=%d paw=%s'
                        % (len(http_contact.access_log), len(svc.result_files), client.paw))
        print('lab ok: paw=%s http_requests=%d saved_results=%d sleep_range=5..7 udp_ack=roger'
              % (client.paw, len(http_contact.access_log), len(svc.result_files)))
        return 0
    finally:
        # 先停 HTTP 再停 UDP，无论哪一步异常都执行，防止回环监听与任务残留。
        try:
            await http_contact.stop()
        finally:
            await udp_contact.stop()
```
条件：见卡头前提；`<C2_HOST>` 必须为 `127.0.0.1`，`--http-port`（默认 `18888`）与 `--udp-port`（默认 `17011`）在运行前未被占用；结果目录 `result_dir` 不存在时由程序自动创建。
检测/噪声：完整跑一轮会产生多次 `POST /beacon`（首报、立即轮询、结果回传、休眠变化轮询）加一次 UDP 数据报与一次 5 字节 `roger`；结果文件写入 `./caldera_lab_results/<unique>.result`，`Link.collect`/`status`/`finish`/`agent_reported_time` 均在服务端模型状态里改变。全程无外部网络访问与真实命令执行。

### 12. 只读离线自检、统一错误归类与程序入口

本段提供 `--selftest` 入口（全程不创建 socket、不写日志与结果文件）和统一 `main`。自检覆盖 `_sanitize_paw`（含 Unicode `\w`）、新 agent 重名 `sleep_min` 的 `TypeError` 与 report 不写入、已有 agent 忽略 `sleep_min`/`watchdog`、链上与 `agent.links` 筛选差异、`collect` 单次下发、`kill`/`gui_modification`、内存直调 HTTP `beacon_body` 的 Base64/双重 JSON 往返、`status` 0/1 与偏移落盘、缺 `pid` 在 `_save` 后抛错导致“500 但已保存”、孤儿结果文件与畸形 Base64 的 500 分支。负例测试会有意产生两条 `beacon.malformed` ERROR 日志，属于预期现象，最终退出码仍为 0。

```python
# caldera_agent_protocol.py 第 12/12 段：只读离线自检、错误归类与 main 入口


async def run_selftest(cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """纯内存自检全部服务端关键分支；不开 socket、不写结果文件，通过返回 0，断言失败抛 CardError。"""
    s_cfg = dict(cfg)
    s_cfg['selftest_mode'] = True
    s_cfg['bootstrap_enabled'] = False
    # persist_files=False 强制只写内存 result_files，确保自检零磁盘写入。
    svc = LabContactService(s_cfg, logger, persist_files=False)
    scene = build_lab_operations(svc, 'selfpaw01')
    # 字符清洗：空格与标点删除，保留 '.'/'-'/'_'，Unicode 字母 é 属于 \w 也保留。
    _check(await svc._sanitize_paw('ab cd!@#.-_é') == 'abcd.-_é', 'sanitize_paw exact set')
    default_res = LabResult(id='x', output=encode_b64('ok'))
    _check((default_res.stderr, default_res.exit_code, default_res.pid, default_res.status)
           == ('', '', 0, 0) and default_res.agent_reported_time is None, 'Result defaults')

    # 新 agent profile 带 sleep_min 触发 dict(...) TypeError，且 @report 不记录失败调用。
    before_reports = sum(len(v) for v in svc.report.values())
    type_error_seen = False
    try:
        await svc.handle_heartbeat(paw='newpaw99', sleep_min=5, contact='http')
    except TypeError:
        type_error_seen = True
    _check(type_error_seen and sum(len(v) for v in svc.report.values()) == before_reports,
           'new agent duplicate sleep_min TypeError and no report entry')

    agent, first_ins = await svc.handle_heartbeat(
        paw='selfpaw01', contact='http', executors=['sh'], platform='linux',
        host='lab-host', username='labuser', server=s_cfg['server_url'])
    _check(agent.paw == 'selfpaw01' and len(first_ins) == 2, 'initial chain EXECUTE selection')
    # 已在首次心跳 convert 后写 collect；第二轮即使把 PAUSE 状态 link 放进 agent.links 也只按 collect 过滤。
    l_direct = LabLink('lab-direct-1', agent.paw, 'echo direct', LabExecutor(name='sh'),
                       status=LINK_STATES['PAUSE'])
    agent.links.append(l_direct)
    svc.link_index[l_direct.unique] = l_direct
    direct_round = await svc._get_instructions(agent)
    _check(len(direct_round) == 1 and direct_round[0].id == l_direct.unique and l_direct.collect,
           'agent.links filters collect only, not status')
    _check(await svc._get_instructions(agent) == [], 'collect prevents second delivery')
    # 已有 agent 心跳里带 sleep_min/watchdog 不会抛 TypeError，也不会改这两个字段。
    await svc.handle_heartbeat(paw='selfpaw01', contact='http', sleep_min=99, watchdog=99)
    _check(agent.sleep_min == s_cfg['agents_sleep_min'] and agent.watchdog == s_cfg['agents_watchdog'],
           'heartbeat_modification ignores sleep/watchdog')

    # kill 与 gui_modification：kill 置 3/3 和 watchdog=1，下一次心跳置 _stop_delivered。
    k_agent = LabAgent(paw='killpaw1')
    await k_agent.kill()
    _check((k_agent.watchdog, k_agent.sleep_min, k_agent.sleep_max) == (1, 3, 3), 'kill sleep/watchdog')
    # c_agent.py L100：未送达且未超时先 pending kill；_stop_delivered=True 后即转 dead。
    _check(k_agent.status == 'pending kill', 'pending kill before delivery')
    await k_agent.heartbeat_modification()
    _check(k_agent._stop_delivered and k_agent.status == 'dead', 'stop delivered marks dead status')
    await k_agent.gui_modification(sleep_min=8, sleep_max=10, watchdog=4)
    for _ in range(20):
        sampled = await k_agent.calculate_sleep()
        _check(8 <= sampled <= 10, 'calculate_sleep sampled inside 8..10')
    _check(jitter_range('9/3') >= 3 and jitter_range('9/3') <= 9, 'jitter swaps reversed bounds')

    # 用内存直调 beacon_body 校验 HTTP 信封 Base64 与 instructions 两层 JSON，同时保存 status 0/1。
    l1, l2 = scene['l1'], scene['l2']
    reported_dt = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - 2.5, timezone.utc)
    results = [
        dict(id=l1.unique, output=encode_b64('line1\nline2\n'), stderr='', exit_code='0',
             pid='4321', status=0, agent_reported_time=format_iso_z(reported_dt)),
        dict(id=l2.unique, output=encode_b64(''), stderr=encode_b64('err-1'), exit_code='1',
             pid='4321', status=1, agent_reported_time=format_iso_z(reported_dt)),
    ]
    http_contact = CalderaHttpContact(svc, logger)
    raw_ok = encode_b64(json.dumps(dict(paw='selfpaw01', contact='http', results=results))).encode('ascii')
    encoded_resp = await http_contact.beacon_body(raw_ok)
    _check(encoded_resp is not None, 'valid result beacon returns body')
    assert encoded_resp is not None
    resp_obj = json.loads(decode_b64(encoded_resp))
    _check(resp_obj['paw'] == 'selfpaw01' and json.loads(resp_obj['instructions']) == [],
           'result-only response empty instructions')
    _check(isinstance(resp_obj['sleep'], int) and resp_obj['watchdog'] == 0, 'sleep/watchdog response fields')
    saved_one = json.loads(decode_b64(svc.result_files[l1.unique], strip_newlines=False))
    _check(l1.status == 0 and l2.status == 1 and l1.pid == 4321 and l1.output is True, 'link status 0/1 and int pid')
    _check(saved_one['stdout'] == 'line1\nline2\n' and saved_one['exit_code'] == '0', 'strip_newlines=False keeps LF')
    _check(l1.lab_clock_offset_ms is not None and 2000 < l1.lab_clock_offset_ms < 15000, 'reported time offset')

    # 缺 pid 的 result：_save 已更新 link 与结果文件，随后 result['pid'] 抛 KeyError，beacon_body 返回 None(500)。
    l_pid = LabLink('lab-self-pid', 'selfpaw01', 'echo pid', LabExecutor(name='sh'))
    svc.register_link(l_pid, scene['ops'][0])
    no_pid = dict(paw='selfpaw01', contact='http',
                  results=[dict(id=l_pid.unique, output=encode_b64('partial-ok'), status=1)])
    resp_missing_pid = await http_contact.beacon_body(encode_b64(json.dumps(no_pid)).encode('ascii'))
    _check(resp_missing_pid is None and l_pid.status == 1 and l_pid.unique in svc.result_files,
           'missing pid gives 500 after partial save')

    # 找不到 link 的孤儿结果仍写结果文件；非法 Base64 请求体在 HTTP 层转 None（上游为 500）。
    await svc._save(LabResult(id='0123456789abcdef', output=encode_b64('orphan')))
    _check('0123456789abcdef' in svc.result_files and svc._find_link('0123456789abcdef') is None,
           'orphan result file without link')
    _check(await http_contact.beacon_body(b'AB') is None, 'bad base64 malformed beacon returns None')

    logger.emit('INFO', 'selftest.ok', msg='offline selftest passed; no sockets or files opened', rc=0)
    print('selftest ok: sanitize=1 typeerror_new=1 collect_once=1 direct_links=1 save_status01=1 '
          'offset=1 partial_save_500=1 orphan=1 kill_gui=1 no_network=1 no_files=1')
    return 0


def _fatal(logger: Optional[JsonlLogger], code: int, short: str, detail: str) -> int:
    """统一 fatal 出口：尽量写 JSONL fatal 日志并打印 stderr 短行，返回退出码 code。"""
    if logger is not None:
        try:
            logger.emit('ERROR', 'fatal', rc=code, msg='fatal: %s' % detail, err='%s: %s' % (short, detail))
        except Exception:
            pass
    print('fatal [%s]: %s' % (short, detail), file=sys.stderr)
    return code


def main(argv: List[str]) -> int:
    """程序入口：argv 为不含程序名的参数列表；完成四层合并、日志初始化、模式执行与 D02 退出码归类。"""
    logger: Optional[JsonlLogger] = None
    try:
        merged, unknown = merge_config(argv)
        cfg = validate_config(merged)
        # selftest 强制日志去 stderr，确保 --selftest 不打开任何磁盘日志句柄。
        logger = JsonlLogger('-' if (cfg['selftest_mode'] or cfg['log_file'] == '-') else cfg['log_file'],
                             cfg['log_level'])
        if unknown:
            # 只记未知字段个数，不打印字段名与值。
            logger.emit('WARN', 'config.unknown_fields', msg='unknown config fields ignored',
                        bytes_=len(unknown))
        logger.emit('INFO', 'config.loaded',
                    msg='config loaded: host=%s interval=%d jitter=%d contact=%s'
                        % (cfg['c2_host'], cfg['beacon_interval'], cfg['jitter'], cfg['contact_name']),
                    remote_addr='%s:%d' % (cfg['c2_host'], cfg['http_port']))
        # 外层 wait_for 只作测试护栏，超时归 E_TIMEOUT(2)。
        coro = run_selftest(cfg, logger) if cfg['selftest_mode'] else run_lab(cfg, logger)
        return asyncio.run(asyncio.wait_for(coro, timeout=OUTER_TIMEOUT))
    except SystemExit:
        # argparse --help 的正常 SystemExit(0) 原样抛出。
        raise
    except CardError as exc:
        return _fatal(logger, exc.code, exc.short, exc.detail)
    except PermissionError:
        return _fatal(logger, 4, 'E_PERM', 'file or socket permission denied')
    except asyncio.TimeoutError:
        return _fatal(logger, 2, 'E_TIMEOUT', 'operation exceeded timeout guard')
    except OSError as exc:
        return _fatal(logger, 2, 'E_NET', 'socket error: %s' % exc.strerror)
    except Exception as exc:
        # 未预期异常只暴露类型名，不打印可能含 profile 内容的堆栈。
        return _fatal(logger, 2, 'E_INTERNAL', 'unexpected exception type=%s' % type(exc).__name__)
    finally:
        if logger is not None:
            logger.close()


# 仅在作为脚本直接运行时进入 main；被其他脚本 import 时不打开监听、不发包、不写文件。
if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只依赖 Python 3.10+ 标准库，运行 `--selftest --log-file -` 时 stderr 会出现 2 条预期的 `beacon.malformed` ERROR（分别来自缺 `pid` 与坏 Base64），属测试分支验证结果；判定成功看退出码 0 与 stdout 的 `selftest ok: ... no_network=1 no_files=1`。写卡时本段未实际运行。
检测/噪声：`--selftest` 不产生网络连接、监听端口或结果文件；若脚本落盘保存并执行，主机侧可见解释器进程启动（Sysmon 1 / Windows 4688）与脚本文件创建（Sysmon 11，若由工具写出）。正常回环模式（不带 `--selftest`）才会监听 `127.0.0.1` 高端口并写结果文件。

## 预期行为与失败分支

正常回环链路（默认 `python3 caldera_agent_protocol.py --config ./cskf.json`）：服务端先在内存建好三组 operation 与五个候选链上 link，再在 `127.0.0.1:18888` 和 `127.0.0.1:17011` 监听。测试 agent 首报携带 `<AGENT_PAW>`（`labpaw01`）与列表 `executors: ["sh"]`、不带 `sleep_min/max/watchdog`，服务端新建 agent（缺省 `sleep_min=2`、`sleep_max=4`、`watchdog=0` 来自内存 `agents` 配置）、把它加入 `red` 与空组 operation 而非 `blue` operation，返回 2 条链上 `EXECUTE` 指令（cleanup link 的 `payloads`/`uploads` 为 `[]`）；默认 JSON 里 `bootstrap_enabled: true` 还会触发模型 `bootstrap` 往 `agent.links` 放入 1 条 `echo bootstrap-check` 替身指令并一并下发（设 `bootstrap_enabled: false` 可只看链上指令）。agent 保存 `paw/sleep/watchdog` 并解开两层 JSON 的 `instructions`。紧接着一次空轮询拿到 `instructions=[]`（`collect` 已写，不重投）；随后回传两条 `results`（一条 `status=0`、一条 `status=1`，均带偏移 `-1500ms` 的 `agent_reported_time`），服务端更新 link、写结果文件且本次响应 `instructions` 为空。最后 GUI 把休眠区间改成 `5/7`，下一次响应 `sleep` 落在 `5..7` 且 profile 里的 `sleep_min=1/watchdog=99` 被忽略；UDP 阶段收到 5 字节 `roger`，agent `contact` 变为 `'udp'`，两个监听与所有 socket 关闭，进程退出 0 并打印 `lab ok: ... udp_ack=roger`。

| 场景 | 预期行为与失败结果 | 退出码 / 服务端表现 | 依据或说明 |
| --- | --- | --- | --- |
| `--help` | 打印用法并直接结束，不读 JSON 配置、不打开日志文件与端口 | 0（`E_OK`） | `argparse` 默认 `SystemExit(0)` |
| `--selftest --log-file -` | 纯内存跑上述分支断言；stderr 出现 2 条预期 `beacon.malformed` ERROR，stdout 末行 `selftest ok: ... no_network=1 no_files=1`；不建 socket、不写文件 | 0（`E_OK`）；断言不符为 3（`E_VERIFY`） | 卡内 `run_selftest`，`persist_files=False` |
| 首报不带 `paw` 或 `paw` 为空串 | `_sanitize_paw` 不执行（假值跳过），`Agent.__init__` 生成 6 位小写字母 `paw`；响应带回该 `paw`，客户端采纳后后续请求保持一致 | 0；只建 1 个新 agent | `contact_svc.py` 第 60–62、78–83 行；`c_agent.py` 第 121 行 |
| `<AGENT_PAW>` 含空格/符号（直接调服务端） | `_sanitize_paw` 删去非 `\w.\-` 字符；若清洗后 `paw` 与旧值不同且查不到已有 agent，会按新 paw 再注册一次；客户端若不回存响应 `paw` 会持续首报 | HTTP 200，但产生重复新 agent 与重复 bootstrap | `contact_svc.py` 第 60–63、106–112 行；卡配置层用 `PAW_PATTERN` 提前拒绝非法字符（退出 1） |
| **新 agent** profile 带 `sleep_min`/`sleep_max`/`watchdog` | 第 79–82 行 `dict(sleep_min=..., **kwargs)` 抛 `TypeError`；`@report` 不写本次日志；HTTP `/beacon` 捕获后无返回体（aiohttp 500，本模型 `beacon_body` 返回 `None`） | HTTP 500；本卡必需阶段测试 agent 收到非 200 时进程退出 2（`E_NET`） | `contact_svc.py` 第 79–82 行 Python 调用语义；`contact_http.py` 第 37–38 行 |
| **已有 agent** profile 带 `sleep_min`/`watchdog` | 进入 `heartbeat_modification`，字段不在白名单中被忽略，不抛错也不改变休眠与 watchdog | HTTP 200；`sleep` 仍按原 `sleep_min/max` 采样 | `contact_svc.py` 第 64 行；`c_agent.py` 第 210–237 行 |
| profile 缺 `platform`/`executors` 或 `executors=[]` | 仍可建 agent 和返回 200，`platform` 为 `unknown`、`executors` 空；bootstrap `task()` 因无 executors 返回 `[]`，正常 planner 也不会匹配到 executor，普通心跳 `instructions` 为 `[]` | HTTP 200，`instructions` 空 | `c_agent.py` 第 178–189、284–286 行；官方 How to Build Agents |
| profile 带未声明的额外键或非法 URL 端口 | `Agent.load` 遇未知键抛 `ValueError`（本模型）或 `url.port` 抛 `ValueError`；HTTP 层转 `Malformed beacon` 与 500 | HTTP 500（服务端进程继续） | `c_agent.py` 第 127–128 行；marshmallow 默认 `unknown=RAISE`；上游未归档基类时以目标版本实测为准 |
| `results` 非空的心跳 | 服务端保存全部结果并触发 `link/completed` 事件，随后直接 `return agent, []`；本次响应 `instructions` 是 `'[]'`（两层解码后为空列表） | HTTP 200；新 link 留到下一次无 `results` 心跳才下发 | `contact_svc.py` 第 66–77 行 |
| `results` 项缺 `id` 或缺 `output` | 缺 `id` 在日志行 `result['id']` 抛 `KeyError`（尚未 `_save`）；缺 `output` 在 `Result(**result)` 缺必填参数抛 `TypeError`（尚未 `_save`）；整条心跳中止，前面已保存的其他 results 不回滚 | HTTP 500（前面已保存的结果保留） | `contact_svc.py` 第 66–69 行；`c_result.py` 第 30 行 |
| `results` 项缺 `pid` 但含 `id`/`output` | `Result` 用默认 `pid=0` 执行 `_save` 并写好结果文件、更新 link，随后第 73 行事件参数 `result['pid']` 抛 `KeyError`，HTTP 返回 500；客户端重发会再次覆盖该 link | HTTP 500；**link 与结果文件已部分提交**（自检专门断言） | `contact_svc.py` 第 69、73 行 |
| `results` 项多塞额外键（如自定义备注字段） | `Result(**result)` 抛 `TypeError`（`Result` 不接收未知关键字） | HTTP 500，该项未进入 `_save` | `c_result.py` 第 30 行构造签名 |
| `result.output`/`stderr` 非合法 Base64 或非 UTF-8 | `_save` 已写好 `pid/finish/status/agent_reported_time`，在解码阶段抛异常被 `except Exception` 吞掉，不写结果文件也不向 HTTP 层抛错；响应仍为 200 | HTTP 200；link 状态已变但结果文件缺失/未更新，记 `Unexpected error occurred while saving link` | `contact_svc.py` 第 119–132、153–154 行 |
| 回传未知 `id`（孤儿结果） | `_save` 的 `else` 分支不更新任何 link，但仍把解码内容 Base64 后调 `write_result_file`；若 `id` 含路径穿越字符，本模型拒绝文件名并由 `_save` 捕获记错误 | HTTP 200；磁盘多出一个无对应 link 的结果文件 | `contact_svc.py` 第 146–152 行；本卡文件名安全加固 |
| 已下发 link 的响应丢失或 agent 崩溃 | `link.collect` 在转换时已写 UTC 时间，`_get_instructions` 不再选中；无租约、无超时自动重投；必须重建 link 或由服务端逻辑清理后才能再发 | HTTP 200，`instructions` 不再包含该 link | `contact_svc.py` 第 179、187 行 |
| 已结束的 operation（`finish` 非空）或组不匹配 | 已结束 operation 的 chain 完全不查；未结束但 `op.group` 与 `agent.group` 不同且 `op.group` 非空时，`_add_agent_to_operation` 不刷新该组成员 | HTTP 200；对应链 link 不下发给该 agent | `contact_svc.py` 第 176、210–212 行 |
| 同一 link 同时在 chain 与 `agent.links` | 链上第一遍先 convert 写 `collect`，`agent.links` 第二遍因 `not s_link.collect` 不成立自然去重 | 指令列表只出现一次 | `contact_svc.py` 第 178–182 行 |
| `agent.links` 内存在非 `EXECUTE` 状态 link | 上游 L181 只过滤 `not s_link.collect`，因此 `PAUSE`/`SUCCESS` 状态的直属 link 仍会被转换下发（自检断言此行为） | HTTP 200，指令被下发并写 `collect` | `contact_svc.py` 第 181 行与 L178–179 的条件差异 |
| GUI `gui_modification` 或 `kill()` 改参数 | 下一次 HTTP 响应的 `sleep` 按新区间随机整数变化、`watchdog` 改为新值；`kill()` 后未送达且未超时（`_stop_delivered=False` 且 `expired=False`）时 `status` 为 `'pending kill'`，下一次心跳使 `_stop_delivered=True`（或超时）后即转为 `'dead'`；普通失联超过 `sleep_max + untrusted_timer` 也为 `'dead'` | HTTP 200 携带新 `sleep`/`watchdog`；终止动作发生在 agent 侧 | `c_agent.py` 第 91–103、239–250 行；本卡 agent 不自终止 |
| `agent_reported_time` 为非法时间字符串 | `_save` 在 `get_timestamp_from_string`（本模型 `parse_agent_time`）抛 `ValueError` 被整体捕获，结果文件与 `finish` 之后逻辑不写，但此前 `pid/finish/status` 已改 | HTTP 200；记保存异常日志 | `contact_svc.py` 第 119–123、153–154 行 |
| 同一结果 `id` 重复回传/重放 | `_save` 不检查 `link.collect` 或 `link.finish` 是否已存在，直接再次更新 `status`、`finish`、`pid`、`agent_reported_time` 并重写结果文件 | HTTP 200；`finish` 被刷新、结果文件被覆盖，可用于观测重放/时钟操纵 | `contact_svc.py` 第 118–132 行无幂等判断 |
| UDP 缺 `tag`、非 `beacon` `tag`、非 UTF-8 JSON、`executors` 传列表 | 列表推导里 `pop('tag')` 缺键抛 `KeyError`、非匹配 `tag` 列表为空静默跳过、`executors` 列表 `.split` 抛 `AttributeError`；统一被 `contact_udp` 的 `except Exception` 捕获只记 DEBUG，不回包、不退出 | 无 UDP 应答；监听继续运行 | `contact_udp.py` 第 43–46 行；`h_beacon.py` 第 12 行 |
| UDP 带 `callback` 且格式正确 | `handle_heartbeat` 执行并忽略返回指令（但链上 link 已被写 `collect`），随后向 `(源 IP, int(callback))` 发 5 字节 `roger`；`callback` 为 `0`/`""`/`None` 时不回执，字符串 `"0"` 真值会导致 `sendto` 到端口 0 报错后仅记 DEBUG（此时心跳已执行） | 回 1 个 `roger`（源端口为临时端口，不是 UDP 监听端口） | `h_beacon.py` 第 11–18 行；`contact_udp.py` 第 44–46 行 |
| HTTP 请求非 Base64、非 JSON、非 `POST /beacon` 或超大 | 非 Base64/非 JSON 进入 `Malformed beacon` 回 500（本模型空响应体；aiohttp 默认错误页正文不同）；非 POST/错误路径 404；请求体超 `client_max_size_mb: 25`（25 MiB）由模型/aiohttp 按 413 拒绝 | HTTP 500 / 404 / 413；服务端进程不退出 | `contact_http.py` 第 18、20–22、37–38 行；`default.yml` 第 2 行 |
| 非回环 `c2_host`、端口越界、脏 `agent_paw`、结果目录含 `..` | 配置层直接拒绝，不创建日志与监听（若日志尚未初始化则 stderr 打印一行 `fatal [E_ARG]`） | 1（`E_ARG`） | 本卡 `validate_config` |
| 配置重复键/BOM/非 UTF-8/超 1 MiB，或字段类型非十进制 | 配置层拒绝；重复键/BOM/语法/编码问题归 `E_JSON`，字段类型错误归 `E_VERIFY` | 3（`E_JSON` / `E_VERIFY`） | 本卡 `load_config_file`/`_decimal_int` 与 D02 第 3.2 节 |
| 端口被占用、权限不足、显式配置缺失或运行卡死 | 端口占用或连接失败归 `E_NET`（2）；绑定/文件 `PermissionError` 归 `E_PERM`（4）；显式 `--config` 不存在归 `E_ARG`（1）；超过 60 秒外层护栏归 `E_TIMEOUT`（2），`finally` 关闭监听与日志 | 1 / 2 / 4，对应 `fatal` 日志 | 本卡 `main`、`run_lab` 的 `finally` |

未归档依赖的明确边界：`BaseObject.hash` 具体摘要算法（`link.unique` 与 `Agent.unique`）、`BaseObject.TIME_FORMAT` 精确格式串与 `get_timestamp_from_string` 实现、`BaseObject.update` 对 `None` 的处理细节、`Instruction.display` 的确切键名与序列化（构造参数为 `payloads`，官方文档文字写 `payload`）、`Executor` 默认 `timeout`/`uploads` 细节以及 `file_svc.write_result_file` 的磁盘目录与后缀，均不在库内快照中。本卡对这些点采用可构建的等价替身并在注释中逐一标注，部署真实 Caldera 后应核对该版本对应文件，不把替身的文件名后缀或摘要长度当作上游常量。

## 对应检测观测

以下观测点按库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 42–44、62、75–76、91–97 行、[部署与contact对照](部署与contact对照.md)、[HTTP接触点服务](HTTP接触点服务.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理。ATT&CK ID 本节已回填确认；规则阈值与误报未在本机实测。

### 相同 `paw` 的周期心跳与结果回传

- **访问日志特征**：aiohttp 或前置代理访问日志中出现同源地址周期性的 `POST /beacon`，无查询串（除非接触点配置或代理改写），合法响应为 `200` 与 `Content-Type: text/plain; charset=utf-8`，畸形心跳为 `500`。抓包或全包代理能看到请求体与响应体都是连续 Base64 文本（非标准 JSON 直传），长度随 `paw` 字符串、`results` 数组和 `instructions` 数量变化。Zeek 侧对应 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md) 中的 `method=POST`、`uri=/beacon`、`status_code`、`request_body_len`、`response_body_len`、`user_agent`。
- **同一 `paw` 串联会话**：注册或首次上报后，响应 JSON 的 `paw` 在后续每次请求 profile 的 `paw` 中原样复用；解码 Base64 后在同一来源上可关联一串相同 `paw` 的心跳。若同一来源在短窗口内不断换 `paw` 或反复出现“首报”日志，更像 `_sanitize_paw` 后脏值未收敛、客户端未保存返回 `paw` 或批量伪造注册。应用层 DEBUG 日志按序给出一次性 `First time http beacon from <paw>` 与反复出现的 `Incoming http beacon from <paw>`，回传结果时另有 `Received result for link <id> from agent <paw> via contact http`（`contact_svc.py` 第 65–68、85 行）。默认生产级别未开 DEBUG 时这些文本日志不可见，需靠访问日志、`report` 内存状态或数据库 link 记录关联。
- **“取指令 → 执行 → 回传结果 → 下一次取指令”节奏**：带非空 `results` 的心跳响应中 `instructions` 必为 `'[]'`（`contact_svc.py` 第 75–76 行），因此网络侧常见“一条响应体较大（含 Base64 `instructions`）的 POST”之后紧跟“一条请求体较大（含 Base64 `results`）的 POST、响应体很小（`instructions` 为 `'[]'` 时）”。批量返回多个结果时请求体更大、后续空轮询更短；不要把“结果回传必然单独换端点”作为前提，Caldera HTTP 注册、轮询、结果回传共用一个 `POST /beacon`。`self.report[contact.upper()]` 虽按时间记录了解码后的下发命令明文，但它只是进程内存列表、重启即失且没有防篡改与操作者身份，不能替代访问日志或数据库证据（[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 44 行）。

### `sleep`/`watchdog` 字段变化与任务节律

- **原生 `sleep` 来源与分布**：HTTP 响应 `sleep` 是服务端每次现场调 `agent.calculate_sleep()` 得到的随机整数秒（`c_agent.py` 第 175–176 行 → `BaseWorld.jitter('sleep_min/sleep_max')`）。默认来自 `agents.yml` 的 `30/60`（第 5–6 行），即 30–60 秒闭区间均匀整数，而不是固定 60 秒或 D02 的百分比抖动。客户端收到后把 `sleep` 用作下一次心跳前的休眠；同时每条指令后的 `instruction.sleep`（`link.jitter`，来自 operation `jitter` 默认 `'2/8'` 秒）还会插入额外停顿。因此两次 `POST /beacon` 的间隔分布是「`sleep` 区间整数 + 上轮指令条数 × 指令间暂停 + 执行耗时」，仅统计 1–2 个样本无法定性；观测窗口应覆盖多个最大休眠区间（默认至少数分钟）。D02 的 `interval × (1 ± jitter/100)` 只在本卡作对照日志与自检，不用于解释上游 `sleep`。
- **`sleep`/`watchdog` 突变点**：服务端 `gui_modification` 或操作员在 GUI 修改 `sleep_min/sleep_max/watchdog` 后，下一次心跳响应立即体现新值；`kill()` 把区间压成 `3/3` 且 `watchdog=1`（`c_agent.py` 第 244–250 行），表现为原本 30–60 秒节律的 agent 突然变成约 3 秒高频回连，随后心跳中断或进入 `pending kill`/`dead`。反向若 `watchdog` 从 0 变成非零，说明失联看门狗预算被下发；`watchdog` 的终止计时在 agent 本地执行（本卡测试 agent 只记录数值不自杀）。注意 UDP `h_beacon` 不回 `paw/sleep/watchdog` 也不下发指令，只看 UDP 回包永远看不到 `sleep`/`watchdog` 变化，只能看服务端记录或后续行为改变。
- **连接层节律与字段**：Zeek `conn.log`（字段读法见 [Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)）可统计同一 `id.orig_h` 到 `id.resp_h:resp_p` 的周期短连接频率、`duration` 与上下行字节差（回传结果时 `orig_bytes` 明显增大）。Suricata 可按 `http.uri`（`/beacon`）、`http.method`（POST）与 `flow` 方向字节做规则方向，规则语法见 [Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)，EVE 事件关联见 [按 EVE event_type 筛选告警并保留规则定位字段](../../../../网络流量/Suricata流量检测/按%20EVE%20event_type%20筛选告警并保留规则定位字段.md)。请求头 `User-Agent` 可被任意修改：外部核对的固定 Sandcat 默认 UA 是 Chrome 60 样式（可用 `-userAgent` 覆盖，见 [HTTP接触点服务](HTTP接触点服务.md) 第 950 行），本卡测试 agent 用的是 `lab-min-agent/1.0`，单独匹配任一 UA 都容易误报或漏报。

### `status` 0/1、`agent_reported_time` 偏移与文件/主机侧证据

- **link `status` 与 `exit_code` 区分**：`_save` 把 `Result.status` 转 int 写入 `link.status`（`contact_svc.py` 第 121 行）：`0` 对应 `SUCCESS`（成功）、`1` 对应 `ERROR`（报错），上游还可能出现 `124`（`TIMEOUT`，`c_link.py` 第 120–128 行）。`exit_code` 只是原样存进结果 JSON 的命令退出码字段（常为字符串 `'0'`/`'1'`），不要把它与 link `status` 混为一谈。`link.pid`（第 119 行 `int(result.pid)`）是回传结果里报告的子进程/执行 PID，与 agent 自身 profile 的 `pid` 不同；在真实执行场景可拿它与主机 Sysmon 1 / 4688 的 `ProcessId` 和命令行做时间线比对（本卡测试 agent 不执行命令，不产生这类子进程事件）。
- **`agent_reported_time` 偏移与重放**：`link.finish` 是服务端收到结果时的时钟（第 120 行 `data_svc.get_current_timestamp()`），`link.agent_reported_time` 来自 agent 上报字符串解析（第 122–123 行）。正常情况 `finish - agent_reported_time` 为小幅正值（agent 时钟略慢或回传延迟，通常秒级以内到几秒）；持续很大的正偏移可能是 agent 主机时钟未同步，负偏移（`agent_reported_time` 晚于服务端 `finish`）说明 agent 时钟偏快，极端大正负偏移也可能是伪造字段。由于 `/beacon` 无鉴权且 `_save` 不校验 `collect`/`finish` 是否已写，同一 link `id` 重放或他人代发结果会直接刷新 `finish`/`status`/`pid` 并覆盖结果文件——访问日志里同一 link 多次“结果型”心跳、服务端 `link/completed` 事件重复、结果文件反复改写都是异常信号。operation 报告中的 `collected_timestamp`/`finished_timestamp` 与 `agent_reported_time`（`c_operation.py`）可并排比较下发到完成的时间差。
- **结果文件与磁盘证据**：有 `output` 或 `stderr` 时 `_save` 把 `stdout`（Base64 解码、保留换行）、`stderr` 与 `exit_code` 组 JSON 再 Base64 后写结果文件（第 124–132 行）；找不到 link 也写文件（第 146–152 行）。真实路径与文件命名由未归档 `file_svc` 决定，部署后先确认实际目录再配采集；可观测文件创建/修改（Windows Sysmon 11 `FileCreate`、Linux auditd/fanotify 文件写审计）及其字节数变化。本卡模型在 `result_dir` 写 `<unique>.result`（内容为 Base64 文本加换行），直接触发本地文件创建事件。
- **主机侧采集前提与误报条件**：开启 Sysmon 后，agent 发起 HTTP 回连可见 Sysmon 3 `NetworkConnect`（`DestinationIp`、`DestinationPort`、`Image`、`Initiated`；Windows 对 `127.0.0.1` 回环流量的记录受采集配置与过滤策略影响，需在本机验证），脚本/进程启动可见 Sysmon 1 `ProcessCreate` 与 Windows 安全日志 4688；采集方法见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。误报主要来自合法轮询代理、健康检查、监控探针同样产生的 `POST` 周期短连接或 `/beacon` 同名路径；需要把「固定 `/beacon` 路径 + Base64 正文解码后字段结构（`paw/platform/executors` 或 `results` 七字段）+ `sleep` 区间与结果回传交替」与目标资产身份关联，单端口或单周期不定性。本卡未给 Suricata/Sigma 成品规则文件，候选规则方向为 `alert http $EXTERNAL_NET any -> $HOME_NET any (http.method; content:"POST"; http.uri; content:"/beacon"; endswith; ...)` 配合响应字节与节律基线，命中与误报须在隔离靶场用本地 Suricata 实测（本地标记实验参考 [用一条 Suricata 规则识别本地 HTTP 实验标记](../../../../检测响应/Suricata流量检测/用一条%20Suricata%20规则识别本地%20HTTP%20实验标记.md)，事件字段关联参考 [Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)）。

### ATT&CK 回填与库内检测映射衔接

- **主 ATT&CK 技术回填：`T1071` Application Layer Protocol（应用层协议），Command and Control 战术**，官方页 <https://attack.mitre.org/techniques/T1071/>。交接行中的「T1071 待核对」核对结论为：**`T1071` 父技术成立，HTTP `/beacon` 承载时应落到子技术 `T1071.001` Web Protocols**（官方页 <https://attack.mitre.org/techniques/T1071/001/>），依据是 `POST /beacon` 使用 HTTP 应用层协议传输 Base64 编码 JSON 心跳与结果（`contact_http.py` 第 18、22、36 行），与同库 [HTTP接触点服务](HTTP接触点服务.md) 第 965 行一致。UDP 接触点与 `h_beacon` 承载的是自定义 JSON 应用消息，按应用消息归类可记 `T1071`（自定义非 Web 应用层消息不宜写 `T1071.001`）；若分析者把裸 TCP/UDP 自定义帧归入传输层而非标准应用协议，也可参考 [TCP接触点](TCP接触点.md) 对 `T1095`（Non-Application Layer Protocol，<https://attack.mitre.org/techniques/T1095/>）与 `T1071` 并列讨论的取舍说明——Caldera 心跳核心事实是 HTTP 通道优先记 `T1071.001`（父级 `T1071`），不要写成 `T1095` 唯一结论。
- **库内检测映射衔接**：优先衔接 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 第 1、2.2、3 节——其中「观测层次总表」（网络包级、事务级、检测引擎与主机层各能看到什么）和 Malleable profile 的 URI/Header/请求响应长度与时间节律分析框架可直接复用到 `/beacon` 的 Base64 请求/响应长度与随机 `sleep` 节律上；该文件针对 dnscat2、Malleable profile、JA3/JA4 与 Stager 编写，**尚无 Caldera `/beacon` 专用成品规则**。管理面与接触点审计边界衔接 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 44、51、62、76、95 行；配置与操作员 REST 访问（带会话 Cookie/API key 的 `/api/...`）要与无认证 `POST /beacon` 的 agent 流量分开，不要混算周期。

## 清理与回滚

- **程序内自动回收**：`run_lab` 的 `finally` 无条件调用 `CalderaHttpContact.stop()`（`server.close()` + `wait_closed()`）与 `LabUdpContact.stop()`（关闭 UDP transport 并取消/等待残留任务），测试客户端的 TCP/UDP socket 与 `BeaconHandle` 的回调 socket 也都在 `finally` 中关闭。`main` 的 `finally` 调用 `logger.close()`。进程正常结束后不会残留 `18888` 或 `17011` 监听；但**结果文件 `./caldera_lab_results/` 会保留供核对**，需手动删除。
- **删除本卡测试产物**：在一次性测试目录执行（Bash：`rm -rf ./caldera_lab_results ./__pycache__ ./caldera_agent_protocol.py ./cskf.json ./cskf.jsonl`；PowerShell：`Remove-Item -Recurse -Force ./caldera_lab_results,./__pycache__,./caldera_agent_protocol.py,./cskf.json,./cskf.jsonl -ErrorAction SilentlyContinue`）。不要对不属于自己的目录执行通配删除；若把结果写到了自定义 `result_dir`，只删除本次创建的对应目录。
- **清除当前 shell 环境变量**：Bash 执行 `unset CSKF_CONFIG CSKF_C2_HOST CSKF_BEACON_INTERVAL CSKF_JITTER CSKF_AGENT_PAW CSKF_CONTACT_NAME CSKF_HTTP_PORT CSKF_UDP_PORT CSKF_AGENTS_SLEEP_MIN CSKF_AGENTS_SLEEP_MAX CSKF_AGENTS_WATCHDOG CSKF_TIME_OFFSET_MS CSKF_LOG_FILE CSKF_LOG_LEVEL`；PowerShell 执行 `Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue`（若会话里还有其他项目 `CSKF_*` 变量需保留，请按上面名单逐个 `Remove-Item Env:名称`）。
- **真实 Caldera 靶场回滚（如另做了本体部署）**：本卡默认不需要安装真实 Caldera；若在隔离虚拟机里另部署了真实服务端/Sandcat，先在运行 `server.py` 的终端 `Ctrl+C`，核对 `pgrep -af 'server.py|sandcat'` 无本次测试进程，删除临时 `venv`、一次性源码目录、`conf/local.yml` 改动（恢复部署前备份）及测试结果/日志目录。真实服务端关停监听**不会**让已部署 agent 自动退出（见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 62 行），若开过 `watchdog` 还要先通过沙箱/快照处置 agent 进程；最稳妥的恢复方式是直接回滚实验前虚拟机快照并复验网络隔离规则。
- **复验方法**：`ss -lntup | grep -E ':(18888|17011)\b'` 无输出（Windows：`netstat -ano | findstr "18888 17011"` 无匹配监听行；若改过端口替换对应端口号）；`pgrep -af caldera_agent_protocol.py` 无本次测试进程；临时配置、日志、`__pycache__` 与结果目录已删除；重新运行 `python3 caldera_agent_protocol.py --selftest --log-file -` 仍退出 0 且不创建任何目录或文件。

## 来源与许可

### 库内文件与上游原文

- 核心对照原文（Apache Caldera / 原 MITRE Caldera，固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`）：[contact_svc.py](../../Caldera/app/service/contact_svc.py)（`report` 第 16–24 行、`handle_heartbeat` 第 57–93 行、`_sanitize_paw` 第 106–112 行、`_save` 第 114–155 行、`_postprocess_link_result` 第 156–159 行、`_get_instructions` 第 175–183 行、`_convert_link_to_instruction` 第 185–198 行、`_add_agent_to_operation` 第 200–212 行）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（Schema 第 16–77 行、`status` 第 91–103 行、`__init__` 第 115–160 行、`store` 第 162–173 行、`calculate_sleep` 第 175–176 行、`heartbeat_modification` 第 210–237 行、`gui_modification` 第 239–242 行、`kill` 第 244–250 行、`bootstrap/deadman/task` 第 268–311 行）、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)（第 6–38 行）、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（第 4–18 行）。
- 配套上游文件：[contact_http.py](../../Caldera/app/contacts/contact_http.py)（第 8–38 行）、[contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（第 8–47 行）、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)（第 103–109、120–156 行）、[c_operation.py](../../Caldera/app/objects/c_operation.py)（`jitter` 默认 `'2/8'` 第 134 行及 operation 报告时间字段）、[link_result_schema.py](../../Caldera/app/api/v2/schemas/link_result_schema.py)（REST 结果 schema 字段，非 `/beacon` 入口）、[agents.yml](../../Caldera/conf/agents.yml)（第 1–8 行）、[default.yml](../../Caldera/conf/default.yml)（第 2、15、25 行；口令与 key 行未引用到本卡）、[requirements.txt](../../Caldera/requirements.txt)（`marshmallow==3.26.2` 第 14 行、`aiohttp==3.14.4` 第 2 行）、[README.md](../../Caldera/README.md)（Python 3.11+ 与受控网络运行要求）、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本与许可：仓库 `https://github.com/mitre/caldera`（发布页与归属指向 `https://github.com/apache/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，本库取得日期 2026-12-20；许可为 Apache License 2.0，版权归 The Apache Software Foundation（见 `LICENSE`/`NOTICE`）。发布者与选定范围依据 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)（第 18–30 行），逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)（写卡时未重算）。
- 未归档与外部对照说明：`app/utility/base_object.py`、`base_world.py`、`app/objects/secondclass/c_instruction.py`、`c_executor.py`、`file_svc` 实现及 `plugins/sandcat` 子模块内容（锁定提交 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`）不在库内快照。Sandcat `runAgent` 用响应 `sleep` 休眠、失败退回 15 秒、`POST /beacon` 只设 `User-Agent`、结果放 profile `results` 回传等描述，转引自库内已核对的 [HTTP接触点服务](HTTP接触点服务.md) 第 18、950 行（该卡于 2026-12-22 在线核对固定提交），本卡只作机制参考，未复制 Sandcat 代码。
- 库内约定与相邻资料：[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-88 需求行）、[代码卡 README](../README.md)、[HTTP接触点服务](HTTP接触点服务.md)、[TCP接触点](TCP接触点.md)、[UDP接触点](UDP接触点.md)、[部署与contact对照](部署与contact对照.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)、[Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（按库内已核对资料转引，取得/核对日期 2026-12-23）

本卡写卡时未重新联网打开外部网页；下表官方页面与标准的内容依据库内已核对卡片与 D02 文末记录转引。

| 来源 | URL | 核对或转引内容 |
| --- | --- | --- |
| Caldera How to Build Agents | <https://caldera.readthedocs.io/en/latest/How-to-Build-Agents.html> | `POST /beacon`、Base64 profile、响应 `paw/sleep/watchdog/instructions`、指令字段与 `watchdog: 0` 不自杀（按 [HTTP接触点服务](HTTP接触点服务.md) 第 993 行转引） |
| Caldera Server configuration | <https://caldera.readthedocs.io/en/readthedocs-test/Server-configuration.html> | `app.contact.http`、`app.contact.udp` 等配置键（按 [HTTP接触点服务](HTTP接触点服务.md) 第 994 行转引） |
| Python 标准库 `re` / `base64` / `asyncio` Streams | <https://docs.python.org/3/library/re.html> ；<https://docs.python.org/3/library/base64.html> ；<https://docs.python.org/3/library/asyncio-stream.html> | `re` 默认 Unicode `\w` 语义、`b64decode` 填充错误、`start_server`/`open_connection` 流式收发 |
| RFC 4648 | <https://www.rfc-editor.org/rfc/rfc4648> | Base64 字母表与填充编码规则（D02 第 8 节基线） |
| RFC 9110 | <https://www.rfc-editor.org/rfc/rfc9110> | HTTP 状态码语义（200、400、404、413、500 等，D02 已核对） |
| MITRE ATT&CK T1071 / T1071.001 / T1095 | <https://attack.mitre.org/techniques/T1071/> ；<https://attack.mitre.org/techniques/T1071/001/> ；<https://attack.mitre.org/techniques/T1095/> | Application Layer Protocol（Command and Control）及 Web Protocols 子技术；非应用层协议作对照 |

### 许可

本卡正文与 `caldera_agent_protocol.py` 单文件程序为项目原创内容（其中方法命名、字段默认值与分支顺序参照上游 Apache Caldera 源码事实补写），采用 MIT 许可，编写日期 2026-12-23。上游 Caldera 源码与文档版权归 The Apache Software Foundation，按 Apache License 2.0 使用并保留 [LICENSE](../../Caldera/LICENSE) 与 [NOTICE](../../Caldera/NOTICE) 归属；本卡未修改库内上游原文，也未复制 Sandcat 外部代码。示例中的 `127.0.0.1`、`18888`、`17011`、`labpaw01`、`lab-host`、`labuser`、`4321`、结果 JSONL 时间戳与哈希均为回环靶场或虚构值，不含真实 C2 地址、凭据、令牌或密钥。

取得日期：2026-12-23。
