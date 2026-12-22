# Caldera HTTP/DNS 接触点服务
语言/运行时：Python 3.10+（卡内自检单元仅用标准库；上游 Caldera 服务端要求 Python 3.11+，见库内 README 第 57–64 行） ｜ 平台与架构：Linux/macOS/Windows（自检单元跨平台；上游服务端按 README 面向 Linux/macOS；HTTP 用 aiohttp，DNS 用 asyncio UDP） ｜ 依赖与版本：库内 Caldera 源码固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20）；`contact_http.py` 依赖 `aiohttp==3.14.4`（`requirements.txt` 第 2 行），`contact_dns.py` 只用标准库；自检单元为 Python 3.10+ 标准库 ｜ 前提与权限：仅已授权隔离靶场或本地回环；实验网内可达 `<C2_HOST>:<C2_PORT>`（HTTP）与 `<DNS_SERVER>`（UDP）；服务端不校验令牌，须限制来源；监听 1024 以下端口需管理员/root ｜ 动作：对照 `contact_http.py`、`contact_dns.py` 说明 `beacon → 心跳/ability 匹配 → 指令下发 → 结果回传`，计算下次联系 `sleep`，辨析 `jitter` 与 `encryption` 字段的实际归属，并给出标准库自检单元校验 Base64 JSON、QNAME 分片与 TXT 重组 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<DOMAIN>`、`<DNS_SERVER>` ｜ 证据状态：文档核对

## 用途、版本与适用条件

本卡对应交接需求 R-C2X-05，用于离线读懂 Apache Caldera（原 MITRE Caldera）固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 HTTP 与 DNS 服务端接触点：`POST /beacon` 的 Base64 JSON 心跳、`handle_heartbeat` 中的 agent 注册/结果保存/指令队列、`contact_dns.py` 的 QNAME 标签与 TXT 分片，以及下一次心跳 `sleep` 的来源。上游原文按原相对路径保存在库内 [Caldera/](../../Caldera/README.md)：核心文件为 [contact_http.py](../../Caldera/app/contacts/contact_http.py)（38 行）、[contact_dns.py](../../Caldera/app/contacts/contact_dns.py)（650 行）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（212 行），配套为 [c_agent.py](../../Caldera/app/objects/c_agent.py)、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)、[planning_svc.py](../../Caldera/app/service/planning_svc.py)、[c_operation.py](../../Caldera/app/objects/c_operation.py)、[agents.yml](../../Caldera/conf/agents.yml)。发布者、仓库地址、许可与选定范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)；逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，写卡时核对 `contact_http.py`、`contact_dns.py`、`contact_svc.py`、`c_agent.py`、`agents.yml` 与清单一致。

本卡证据状态为**文档核对**：只阅读库内源码、上游固定提交文件与官方文档；没有安装依赖、没有启动 Caldera 服务端或 agent、没有向任何 HTTP/DNS 服务发送请求。唯一实际运行的是卡内“自检单元”脚本（只含标准库，写卡时在 Python 3.13.14 上通过，输出 `self-check ok`，见 `校验：`），它不联网、不打开监听端口、不导入 Caldera 或 aiohttp。

版本与适用条件：

- 上游运行要求见 [Caldera/README.md](../../Caldera/README.md) 第 59–64 行（Linux 或 macOS、Python 3.11+）；本卡只对照固定提交的 `contact_http.py`、`contact_dns.py` 与上述文件，不推断其他版本。HTTP 服务端依赖 `aiohttp==3.14.4`（[requirements.txt](../../Caldera/requirements.txt) 第 2 行）；DNS 服务端只用 `asyncio`、`json`、`random` 等标准库和 `app.utility.base_world.BaseWorld`。
- 仅用于已授权隔离靶场或单机回环。上游 README 第 199–201 行建议把 Caldera 放在受控网络、不要暴露到互联网，并说明 Web 界面只有基础认证；第 209 行记录 CVE-2025-27364（v5.1.0+ 修复）。`contact_http.py` 的 `/beacon` 与 `contact_dns.py` 的 UDP 入口都不校验令牌，`<AUTH_TOKEN>` 在本卡不适用；隔离依赖一次性虚拟机/快照、主机防火墙和仅回环或私网监听。
- 本卡不提供 Caldera 的安装、启动、agent 部署或真实 ability 执行步骤（属规划中的 R-C2X-D06 与配方 D09，见 [代码卡 README](../README.md) 第 14、50 行）；自检单元不导入 aiohttp、不打开套接字，只在本机内存中编码和校验示例报文。

### 固定提交源码事实校正（run_contact、encryption、jitter）

- **`run_contact` 不在两个 contact 文件中。** 库内 `Caldera/app/contacts/` 的 9 个 `contact_*.py` 未出现 `run_contact` 名称；`contact_http.py` 第 17–18 行只注册 aiohttp 路由，`contact_dns.py` 第 23–27 行只创建 UDP 数据报端点，二者都是服务端模块。“轮询与下次联系时间”在 agent 侧：Caldera 的 `plugins/sandcat` 子模块（[来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md) 第 27 行记录锁定提交 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`，本库未归档其内容）在 `gocat/core/core.go` 的 `runAgent` 中循环调用 `Beacon()`，用响应 `sleep` 设置 `sleepDuration` 并 `Sleep(sleepDuration)`，失败 beacon 时退回 15 秒；`gocat/contact/api.go` 的 HTTP 通道把 JSON profile 做 Base64 后 POST 到 `/beacon`，只设置 `User-Agent` 头，回传结果时在同一 `/beacon` 请求的 profile 副本中加 `results` 数组。以上 Sandcat 细节是 2026-12-22 在 GitHub 固定提交在线核对，仅作机制对照，不计入库内归档证据。
- **`encryption` 不是这两个 contact 的报文字段。** `contact_http.py` 第 22、36 行通过 `contact_svc.decode_bytes` / `encode_string` 只做 Base64 编解码（二者继承自未归档的 `app/utility/base_world.py`：先 `b64decode` 再 UTF-8 解码并去换行，编码为 `b64encode` 文本）；`contact_dns.py` 用十六进制 QNAME 标签与 Base64 TXT 数据。库内 `conf/default.yml` 有 `encryption_key`（[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 51 行、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md) 第 45 行说明为上游演示/占位值、用于数据加密），但两个 contact 文件均未引用它；`contact_http.py` 是明文 HTTP，源码无 TLS 配置，HTTPS 需外部反向代理或插件终止，不在本卡范围。
- **`jitter` 有两处，算法都不是 D02 的百分比公式。** 第一处是 agent 心跳：`c_agent.py` 第 175–176 行 `calculate_sleep()` 把 `sleep_min`/`sleep_max` 拼成 `'30/60'` 交给 `BaseWorld.jitter()`（固定提交 `app/utility/base_world.py`，库内未归档），后者按 `/` 分割、`min > max` 时交换，再用 `randint(min, max)` 取整数秒；默认 30–60 秒随机，响应字段名是 `sleep`。第二处是 operation/link：operation 默认 `jitter='2/8'`（[c_operation.py](../../Caldera/app/objects/c_operation.py) 第 134 行），`planning_svc.py` 第 356–358 行用 `self.jitter(operation.jitter)` 取整数秒写入 `Link.jitter`，`contact_svc.py` 第 191 行再作为每条指令的 `sleep` 下发，表示执行完该指令后的暂停秒数，不是心跳间隔。HTTP 与 DNS 的 beacon 响应都没有 `jitter` 字段。

### 与自研 D03/D04 的差异

| 方面 | Caldera HTTP/DNS contact（固定提交） | 自研 [D03](../协议与帧格式约定.md) / [D04](../server/API契约.md) |
| --- | --- | --- |
| 帧与信封 | HTTP 请求/响应均为 `Base64(JSON)` 文本，单层扁平对象；DNS 请求为 QNAME 标签、响应为 A/TXT 记录。没有 `v`/`type`/`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`data` 信封头，也没有 4 字节长度前缀 | 4 字节大端长度前缀（可选 HTTP JSON）+ `v`/`type`/`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`data` 信封，`result`/`error` 带 `rc` 与 `err` |
| 端点与动作 | HTTP 只有 `POST /beacon`；DNS 只有 UDP 数据报。注册、心跳取指令、回传结果共用一个入口：首次无 `paw` 视为注册，回传结果放在同一请求的 `results` 数组 | `/register`、`/poll`、`/result` 分立；DNS/WS 按 D04 对应语义；`/poll` 无任务返回 204 |
| 会话与任务标识 | `paw` 由 `_sanitize_paw` 保留 `\w`、`.`、`-`，新 agent 生成 6 位小写字母（`c_agent.py` 第 121 行）；指令 `id` 是 link 的 `unique`（`c_link.py` 第 107–109 行） | `sid`、`tid` 固定为 16 位小写十六进制；`seq`/`total` 分片计数 |
| 编码与鉴权 | HTTP 双向 Base64；DNS 请求数据十六进制、响应与 TXT Base64；无令牌、无 TLS（源码） | `Authorization: Bearer <AUTH_TOKEN>`、`enc` 字段、`<TLS_CA>`/`<TLS_CERT>`/`<TLS_KEY>` 与自签证书配置 |
| 分片与重试 | DNS 按 `chunk_index`/`num_chunks` 分片；HTTP 无分片；指令下发即写 `link.collect`，无租约、无超时重投 | `<MAX_FRAME>`/`<MAX_CHUNK>`、`<LEASE_SECONDS>`、`<MAX_ATTEMPTS>`、`E_FRAG`/`E_TIMEOUT` 等 |
| 日志与错误 | Python `logging`（`contact_http`、`contact_svc` 的 DEBUG/ERROR 文本行）；HTTP 异常分支未返回 Response，由 aiohttp 以 500 结束；不使用 D02 JSON Lines | D02 第 4、5 节的 JSON Lines 字段、退出码 0–4 与 `E_*` 短码 |

本卡不复用 D03 信封或 D04 API，也不要求把 Caldera 改造成 D03；D02 的占位符、环境变量与退出码只用于卡内自检脚本。若把 Caldera 接入自研编排，需要在服务端或代理层另做协议适配，不能把 `/beacon` 直接当 D04 的 `/register`、`/poll`、`/result`。

### 占位符与配置映射

| 占位符 | D02 默认 | 在本卡中的映射与取值 | 自检单元环境变量 |
| --- | --- | --- | --- |
| `<C2_HOST>` | `127.0.0.1` | `app.contact.http` 的主机部分；示例用回环或私网地址 | `CSKF_C2_HOST` |
| `<C2_PORT>` | `8443`（D02 默认） | `app.contact.http` 的端口部分；Caldera 上游默认 8888（[README](../../Caldera/README.md) 第 124 行示例与上游文档），本卡示例取 8888；D02 的 8443 是自研服务端默认值，本卡不覆盖 | `CSKF_C2_PORT` |
| `<BEACON_INTERVAL>` | `60` 秒 | 只作 D02 基线间隔，用于自检对照 `interval ×（1 ± jitter/100）`；Caldera 实际下一次 `sleep` 来自 `agents.yml` 的 `sleep_min`/`sleep_max`（默认 30/60） | `CSKF_BEACON_INTERVAL` |
| `<JITTER>` | `20`（百分比，0–90） | 只作 D02 抖动百分比，用于自检对照；Caldera 的区间随机 sleep 与 operation/link jitter（默认 `2/8` 秒）见上文 | `CSKF_JITTER` |
| `<DOMAIN>` | `lab.test` | `app.contact.dns.domain`；QNAME 必须等于该域或以 `.` + 该域结尾，否则 NXDOMAIN | `CSKF_DOMAIN` |
| `<DNS_SERVER>` | `127.0.0.1:53` | `app.contact.dns.socket` 的 `addr:port` 示例；`contact_dns.py` 第 26 行按 `:` 拆成两段，IPv6 字面量不适用 | `CSKF_DNS_SERVER` |

本卡不使用的 D02 占位符：`<URI>`（HTTP 路径写死为 `/beacon`，DNS 无 URI）、`<AUTH_TOKEN>`（两个 contact 均不校验令牌）、`<MAX_FRAME>`/`<MAX_CHUNK>`（Caldera 自有协议不做 D03 分帧）、`<LOG_FILE>`（自检单元只向 stdout/stderr 打印，不写日志文件）。表中 `127.0.0.1`、`lab.test`、`60`、`20` 仅作隔离靶场示例，不是可部署的真实配置。

## 代码单元

以下摘录 [contact_http.py](../../Caldera/app/contacts/contact_http.py) 第 17–38 行（固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`）：`start()` 注册唯一路由 `POST /beacon`，`_beacon()` 读取请求体 → Base64 解码 → JSON 解析 → 心跳处理 → 组装并返回 Base64 JSON 响应。中文注释为本卡补写，代码块仅作注释摘录，不是可直接运行的上游原文件。
```python
    async def start(self):  # L17
        self.app_svc.application.router.add_route('POST', '/beacon', self._beacon)  # L18：唯一入口，路径固定 /beacon

    async def _beacon(self, request):  # L20
        try:
            # L22：取原始请求体 → contact_svc.decode_bytes（Base64 解码、UTF-8、去换行）→ json.loads
            profile = json.loads(self.contact_svc.decode_bytes(await request.read()))
            profile['paw'] = profile.get('paw')  # L23：缺失或为空时保留 None；新 agent 的 paw 由服务端生成
            profile['contact'] = profile.get('contact', self.name)  # L24：未带 contact 时记为 'http'
            agent, instructions = await self.contact_svc.handle_heartbeat(**profile)  # L25：注册/更新、存结果、取指令
            response = dict(paw=agent.paw,  # L26：响应字段一：agent 标识
                            sleep=await agent.calculate_sleep(),  # L27：下一次心跳前 sleep 秒数
                            watchdog=agent.watchdog,  # L28：watchdog 秒数，0 按官方文档表示失联时不自杀
                            instructions=json.dumps([json.dumps(i.display) for i in instructions]))  # L29：两层 JSON 编码
            if agent.pending_contact != agent.contact:  # L30：待切换的接触点与当前不同
                response['new_contact'] = agent.pending_contact  # L31：附带切换目标
                self.log.debug('Sending agent instructions to switch from C2 channel %s to %s' % (agent.contact, agent.pending_contact))  # L32
            if agent.executor_change_to_assign:  # L33：有待分配的 executor 变更
                response['executor_change'] = agent.assign_pending_executor_change()  # L34：取出并清空待分配值
                self.log.debug('Asking agent to update executor: %s', response.get('executor_change'))  # L35
            return web.Response(text=self.contact_svc.encode_string(json.dumps(response)))  # L36：JSON 字符串 → Base64 文本
        except Exception as e:  # L37：解析/心跳/编码任一步异常
            self.log.error('Malformed beacon: %s' % e)  # L38：只记日志，没有 return web.Response
```
条件：仅在已授权隔离靶场使用；客户端必须先把 profile 序列化为 JSON 再整段 Base64 后 POST，直接发送裸 JSON 会走 L37–L38；本卡未运行该服务。
检测/噪声：HTTP 访问日志中周期性的 `POST /beacon`；请求/响应体是 Base64 文本，`web.Response(text=...)` 默认 `text/plain; charset=utf-8`；`contact_http` 日志 DEBUG 记录 L32 的接触点切换与 L35 的 executor 变更，ERROR 记录 `Malformed beacon: ...`。
以下摘录 [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 57–93 行：`handle_heartbeat` 是 HTTP 与 DNS 共用的心跳入口，负责清洗 `paw`、更新已有 agent、保存 `results`、为新 agent 套用 `agents.yml` 默认值并生成首批指令；注意 L75–76 在回传结果时不附带新指令，L79–82 以 `dict(sleep_min=..., **kwargs)` 构造新 agent。
```python
    @report  # L57：装饰器把本次下发的命令明文追加到内存 self.report（见下一单元）
    async def handle_heartbeat(self, **kwargs):  # L58：kwargs 即 profile 全部字段，另有 results
        results = kwargs.pop('results', [])  # L59：取出结果数组，不当作 agent 字段
        old_paw = kwargs.get('paw')  # L60
        if old_paw:
            kwargs['paw'] = await self._sanitize_paw(old_paw)  # L62：只保留 \w、.、-，其他字符删除
        for agent in await self.get_service('data_svc').locate('agents', dict(paw=kwargs.get('paw', None))):  # L63：按 paw 查已有 agent
            await agent.heartbeat_modification(**kwargs)  # L64：刷新 last_seen 与 host/platform 等动态字段
            self.log.debug('Incoming %s beacon from %s' % (agent.contact, agent.paw))  # L65：每次心跳的 DEBUG 日志
            for result in results:  # L66：逐条保存回传结果
                self.log.debug('Received result for link %s from agent %s via contact %s' % (result['id'], agent.paw,
                                                                                             agent.contact))  # L67-68：需要 result['id']
                await self._save(Result(**result))  # L69：Result 至少需要 id、output（c_result.py 第 30 行）
                operation = await self.get_service('app_svc').find_op_with_link(result['id'])  # L70
                access = operation.access if operation else self.Access.RED  # L71
                await self.get_service('event_svc').fire_event(exchange='link', queue='completed', agent=agent.display,
                                                               pid=result['pid'], link_id=result['id'],
                                                               access=access.value)  # L72-74：需要 result['pid']
            if results:  # L75：本次是回传结果
                return agent, []  # L76：不再附带新指令
            return agent, await self._get_instructions(agent)  # L77：普通心跳按队列取指令
        agent = await self.get_service('data_svc').store(  # L78：未找到已有 paw → 新建 agent
            Agent.load(dict(sleep_min=self.get_config(name='agents', prop='sleep_min'),  # L79：来自 agents.yml，默认 30
                            sleep_max=self.get_config(name='agents', prop='sleep_max'),  # L80：默认 60
                            watchdog=self.get_config(name='agents', prop='watchdog'),  # L81：默认 0
                            **kwargs))  # L82：profile 若已含同名键，这里会触发 TypeError
        )
        await self._add_agent_to_operation(agent)  # L84：加入未结束且同组的 operation
        self.log.debug('First time %s beacon from %s' % (agent.contact, agent.paw))  # L85：首次心跳日志
        data_svc = self.get_service('data_svc')  # L86
        await agent.bootstrap(data_svc)  # L87：按 agents.yml 的 bootstrap_abilities 生成首批 link
        if agent.deadman_enabled:  # L88：agent 声明支持 deadman 才下发
            self.log.debug("Agent %s can accept deadman abilities. Will return any available deadman abilities." %
                           agent.paw)  # L89-90
            await agent.deadman(data_svc)  # L91
        await self.get_service('event_svc').fire_event(exchange='agent', queue='added', agent=agent.display)  # L92
        return agent, await self._get_instructions(agent)  # L93：返回新 agent 与待执行指令
```
条件：仅隔离靶场；首次心跳建议只带 `paw`（可缺）/`platform`/`executors`/`host` 等 profile 字段，不要带 `sleep_min`/`sleep_max`/`watchdog`，否则新 agent 走 L79–L82 时可能与显式关键字冲突；回传结果时 `results` 每项需含 `id`、`output`、`pid`、`status`。
检测/噪声：应用日志（需 DEBUG）出现 `First time http beacon from <paw>`、`Incoming http beacon from <paw>`、`Received result for link <id> from agent <paw> via contact http`；`event_svc` 的 `agent/added`、`link/completed` 事件是否落盘取决于部署配置（库内未含事件服务实现）。
以下摘录 [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 114–132 行：`_save` 把回传结果写回对应 link（pid、finish、status、agent_reported_time），将 Base64 的 `output`/`stderr` 解码后与 `exit_code` 组装成 JSON，再 Base64 写入结果文件；`Result` 的字段定义见 [c_result.py](../../Caldera/app/objects/secondclass/c_result.py) 第 6–13、30–38 行。
```python
    async def _save(self, result):  # L114：result 是 c_result.Result 实例
        try:
            loop = asyncio.get_event_loop()  # L116
            link = await self.get_service('app_svc').find_link(result.id)  # L117：用结果 id 找对应 link
            if link:
                link.pid = int(result.pid)  # L119：结果里的 pid 转 int
                link.finish = self.get_service('data_svc').get_current_timestamp()  # L120
                link.status = int(result.status)  # L121：0 成功 / 1 错误 / 124 超时（c_link.py 第 120–128 行）
                if result.agent_reported_time:  # L122
                    link.agent_reported_time = self.get_timestamp_from_string(result.agent_reported_time)  # L123
                if result.output or result.stderr:  # L124：有输出或错误输出
                    link.output = True  # L125
                    result.output = await self._postprocess_link_result(result.output, link)  # L126：按 ability HOOKS 后处理
                    command_results = json.dumps(dict(  # L127：整理为 stdout/stderr/exit_code 对象
                        stdout=self.decode_bytes(result.output, strip_newlines=False),  # L128：Base64 → 文本，保留换行
                        stderr=self.decode_bytes(result.stderr, strip_newlines=False),  # L129
                        exit_code=result.exit_code))  # L130
                    encoded_command_results = self.encode_string(command_results)  # L131：整段 JSON 再 Base64
                    self.get_service('file_svc').write_result_file(result.id, encoded_command_results)  # L132：写入结果文件
```
条件：仅隔离靶场；`results[].output`/`stderr` 应按官方文档给 Base64 文本，`id` 对应已下发指令的 link id；无 `output`/`stderr` 时不写结果文件；L146–L152 的 `else` 分支在找不到 link 时仍会写结果文件，只是不更新 link。
检测/噪声：Caldera 服务端结果文件写入（路径与格式由 `file_svc` 决定，库内快照未含 `file_svc`）；主机侧表现为应用目录文件创建/修改；网络侧该阶段只是一次带 `results` 的 `POST /beacon`（HTTP）或 `be` QNAME（DNS），内容不在流量中明文可见（Base64/hex 编码）。
以下摘录 [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 16–24 行与第 175–198 行：`@report` 把每次下发的命令明文记入内存 `self.report`，`_get_instructions` 从“未结束 operation 的 chain + agent.links”现场筛选未领取且状态为 `EXECUTE`（-3）的 link，`_convert_link_to_instruction` 置 `collect` 时间戳并构造指令；这里没有独立持久队列，也没有租约/超时重投。
```python
def report(func):  # L16：接触点指令下发记录装饰器
    async def wrapper(*args, **kwargs):  # L17
        agent, instructions = await func(*args, **kwargs)  # L18
        log = dict(paw=agent.paw, instructions=[BaseWorld.decode_bytes(i.command) for i in instructions],
                   date=BaseWorld.get_current_timestamp())  # L19-20：解码每条命令并记 UTC 时间
        args[0].report[agent.contact.upper()].append(log)  # L21：按键 HTTP/DNS 追加到内存列表
        return agent, instructions  # L22
    return wrapper  # L24

    async def _get_instructions(self, agent):  # L175：按 operation.chain / agent.links 现场筛选
        ops = await self.get_service('data_svc').locate('operations', match=dict(finish=None))  # L176：未结束的 operation
        instructions = []  # L177
        for link in [c for op in ops for c in op.chain  # L178
                     if c.paw == agent.paw and not c.collect and c.status == c.states['EXECUTE']]:  # L179：本 agent、未领取、待执行(-3)
            instructions.append(self._convert_link_to_instruction(link))  # L180
        for link in [s_link for s_link in agent.links if not s_link.collect]:  # L181：agent 直属 links（bootstrap/deadman 等）
            instructions.append(self._convert_link_to_instruction(link))  # L182
        return instructions  # L183

    @staticmethod
    def _convert_link_to_instruction(link):  # L186
        link.collect = datetime.now(timezone.utc)  # L187：下发即标记已领取；无租约/超时重投
        payloads = [] if link.cleanup else link.executor.payloads  # L188：cleanup link 不带 payload
        uploads = [] if link.cleanup else link.executor.uploads  # L189
        return Instruction(id=link.unique,  # L190：指令 id 即 link.unique（c_link.py 第 107–109 行）
                           sleep=link.jitter,  # L191：执行后暂停秒数（operation jitter 采样值），不是心跳间隔
                           command=link.command,  # L192：Base64 命令
                           executor=link.executor.name,  # L193
                           timeout=link.executor.timeout,  # L194
                           payloads=payloads,  # L195
                           uploads=uploads,  # L196
                           deadman=link.deadman,  # L197
                           delete_payload=link.ability.delete_payload)  # L198
```
条件：仅在隔离靶场；`_convert_link_to_instruction` 会把 `link.collect` 置为当前 UTC 时间，同一 link 不会被第二次下发；`Instruction.display` 定义不在库内快照，响应中的指令字段按官方文档与 `Instruction` 构造实参核对。
检测/噪声：`self.report` 只在进程内存，重启即失；可持久观察的是服务端数据库/link 状态（`-3` 待执行，结束后 `0`/`1`/`124`）与 `collect` 时间戳；没有与 Sliver `audit.json` 对等的独立审计文件，见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 44 行。
以下摘录 [c_agent.py](../../Caldera/app/objects/c_agent.py) 第 115–121、175–176 行：`Agent` 的默认 `sleep_min=30`、`sleep_max=60`、`watchdog=0`，无 `paw` 时生成 6 位小写字母；`calculate_sleep()` 把区间交给 `BaseWorld.jitter()` 取随机整数秒，这就是 HTTP/DNS 响应 `sleep` 的来源（另见第 244–250 行 `kill()` 把 watchdog 置 1、sleep 区间置 3/3）。
```python
    def __init__(self, sleep_min=30, sleep_max=60, watchdog=0, platform='unknown', server='unknown', host='unknown',  # L115：默认 30/60/0
                 username='unknown', architecture='unknown', group='red', location='unknown', pid=0, ppid=0,
                 trusted=True, executors=(), privilege='User', exe_name='unknown', contact='unknown', paw=None,
                 proxy_receivers=None, proxy_chain=None, origin_link_id='', deadman_enabled=False,
                 available_contacts=None, host_ip_addrs=None, upstream_dest=None, pending_contact=None):
        super().__init__()  # L120
        self.paw = paw if paw else self.generate_name(size=6)  # L121：没有 paw 时生成 6 位小写字母

    async def calculate_sleep(self):  # L175
        return self.jitter('%d/%d' % (self.sleep_min, self.sleep_max))  # L176：拼成 '30/60' 交给 BaseWorld.jitter
```
条件：仅隔离靶场；[agents.yml](../../Caldera/conf/agents.yml) 第 5–6 行 `sleep_min: 30`、`sleep_max: 60` 决定新 agent 的随机区间；已有 agent 通过 GUI 改 `sleep_min`/`sleep_max`（`gui_modification`，第 239–242 行）或 `kill()` 修改，`heartbeat_modification` 不覆盖这两个字段。
检测/噪声：HTTP 心跳间隔在 30–60 秒间均匀随机取整数（不是固定 60 秒，也不是百分比抖动）；单次观察窗口短于约 2 分钟时可能只出现 1–2 次 `/beacon`。这是周期统计特征，误报来自任何 30–60 秒轮询的合法客户端。
以下摘录 [c_agent.py](../../Caldera/app/objects/c_agent.py) 第 178–208 行（省略 docstring）：ability 是否匹配由权限与 `executors`/`platform` 决定，`capabilities()` 过滤 ability，`get_preferred_executor()` 在可用 executor 中优先 `psh`、其次 `sh`，否则取第一个（`_get_preferred_executor_name`，第 367–372 行）。
```python
    async def capabilities(self, abilities):  # L178
        capabilities = []
        for ability in abilities:  # L186
            if self.privileged_to_run(ability) and ability.find_executors(self.executors, self.platform):  # L187：权限足够且存在匹配当前 executors/platform 的 executor
                capabilities.append(ability)  # L188
        return capabilities  # L189

    async def get_preferred_executor(self, ability):  # L191
        potential_executors = ability.find_executors(self.executors, self.platform)  # L200
        if not potential_executors:
            return None  # L202
        preferred_executor_name = self._get_preferred_executor_name()  # L204：psh > sh > executors[0]（第 367–372 行）
        for executor in potential_executors:  # L205
            if executor.name == preferred_executor_name:
                return executor  # L207
        return potential_executors[0]  # L208：首选不存在时退回第一个可用 executor
```
条件：仅隔离靶场；ability 来自 operation/adversary 计划与 bootstrap，agent 必须在 profile 中上报 `platform` 与 `executors`；缺少这两个字段或没有匹配 executor 时不会生成可下发指令。
检测/噪声：ability 匹配本身没有网络事件；可观测的是后续指令执行在主机上产生的进程/命令行（如 `sh`/`psh` 执行 Stockpile 能力），以及 `/beacon` 响应长度变化；没有主机采集时只有周期心跳。
以下摘录 [planning_svc.py](../../Caldera/app/service/planning_svc.py) 第 350–359 行：`_generate_new_links` 把匹配到的 ability/executor 落成 Link，命令取 `executor.test` 并 Base64 编码，status 用调用方传入的待执行状态，`jitter` 从 `operation.jitter`（默认 `'2/8'`，[c_operation.py](../../Caldera/app/objects/c_operation.py) 第 134 行）随机取整数秒。
```python
        for ability in await agent.capabilities(abilities):  # L350：只遍历匹配权限与 executor/platform 的 ability
            executor = await agent.get_preferred_executor(ability)  # L351
            if not executor:
                continue  # L353：无可用 executor 跳过
            await self._call_ability_plugin_hooks(ability, executor)  # L354
            if executor.command:  # L355：executor 定义了命令模板才生成 link
                link = Link.load(dict(command=self.encode_string(executor.test), paw=agent.paw, score=0,
                                      ability=ability, executor=executor, status=link_status,
                                      jitter=self.jitter(operation.jitter)))  # L356-358：jitter 从 operation.jitter 取随机整数秒
                links.append(link)  # L359
```
条件：仅隔离靶场；需要存在未结束 operation、agent 已被加入该 operation，且 ability 有匹配 executor 与非空命令模板；`link_status` 由上层 planner 传入（待执行对应 -3）。
检测/噪声：link 生成是服务端内部事件；下发与回传表现为下一次 `/beacon` 响应中的 `instructions`，以及 agent 执行后带 `results` 的 `/beacon`；服务端数据库/日志中的 link 状态变化可作为主机侧关联线索。
以下摘录 [contact_dns.py](../../Caldera/app/contacts/contact_dns.py) 第 13–31 行：DNS contact 从配置读 `app.contact.dns.domain` 与 `app.contact.dns.socket`，只创建 UDP 数据报端点，`stop()` 关闭 transport；没有 TCP 53 监听，也没有 `run_contact` 或 `POST` 路由。
```python
class Contact(BaseWorld):  # L13
    def __init__(self, services):  # L14
        self.name = 'dns'  # L15
        self.description = 'Accept DNS tunneling messages'  # L16
        self.log = self.create_logger('contact_dns')  # L17
        self.contact_svc = services.get('contact_svc')  # L18
        self.domain = self.get_config('app.contact.dns.domain')  # L19：隧道域，用于校验 QNAME 后缀
        self.handler = Handler(self.domain, services, self.name)  # L20：所有状态都在该 Handler 实例的内存字典里
        self.transport = None  # L21

    async def start(self):  # L23
        loop = asyncio.get_event_loop()  # L24
        dns = self.get_config('app.contact.dns.socket')  # L25：形如 addr:port 的字符串
        addr, port = dns.split(':')  # L26：只支持一个冒号，IPv6 字面量会拆出多段而报错
        self.transport, _ = await loop.create_datagram_endpoint(lambda: self.handler, local_addr=(addr, port))  # L27：仅 UDP

    async def stop(self):  # L29
        if self.transport:
            self.transport.close()  # L31：关闭 UDP 端点；不通知已部署 agent
```
条件：仅隔离靶场；`app.contact.dns.domain` 与 `app.contact.dns.socket` 必须在 Caldera 主配置中设置；UDP 端口 53 需管理员/root，建议改用高端口并在 `<DNS_SERVER>` 中写明；IPv6 地址不适用于 L26 的 `split(':')`。
检测/噪声：主机监听项为 UDP 端口（`ss -lunp` / `netstat -anup`）；DNS 请求只走 UDP，`contact_dns`/`contact_dns_handler` 日志在非隧道域、分片未齐、消息类型非法等分支记 WARNING；`stop()` 只关本地 transport，现有 agent 仍会按自身 sleep 继续发送查询。
以下摘录 [contact_dns.py](../../Caldera/app/contacts/contact_dns.py) 第 130–149 行与第 620–637 行：QNAME 线缆编码/解析按“1 字节长度 + 标签字节”逐段相加并以 0 结尾；QNAME 布局为 `message_id.message_type.chunk_index.total_chunks.hex_data.<domain>`（第 368–374 行注释示例 `281723.be.0.1.68656c6c6f20776f726c64.<domain>`），`_store_data_chunk` 只从 `labels[4]` 取一个十六进制数据标签，按 `chunk_index`/`num_chunks` 收齐（`TunneledMessage` 第 260–277 行）。
```python
    @staticmethod
    def _get_qname_bytes(qname_labels, byteorder='big'):  # L130-131：QNAME 线缆编码
        qname_bytes = b''
        for label in qname_labels:  # L133
            qname_bytes += len(label).to_bytes(1, byteorder=byteorder)  # L134：1 字节长度（未检查 ≤63，依赖调用方/数据符合 DNS 限制）
            qname_bytes += label.encode('ascii')  # L135：只接受 ASCII 标签
        qname_bytes += b'\x00'  # L136：结尾根标签
        return qname_bytes  # L137

    @staticmethod
    def _parse_qname_labels(data):  # L139-140：从 data 起始解析未压缩 QNAME
        remaining = data
        parts = []
        representation_length = 1  # L143：把结尾 0 字节计入消耗长度
        while remaining and int(remaining[0]):  # L144：遇到 0 或数据结束停止
            length = int(remaining[0])  # L145
            parts.append(remaining[1:1 + length].decode('utf-8'))  # L146：按 UTF-8 解码标签
            remaining = remaining[1 + length:]  # L147
            representation_length += 1 + length  # L148
        return parts, representation_length  # L149

    def _store_data_chunk(self, labels):  # L620：接收并收集隧道分片
        message_id = labels[0]  # L623
        message_type = self.MessageType(labels[1])  # L624：仅 be/id/pr/pf/pd/ur/ud，否则 ValueError → NXDOMAIN
        chunk_index = int(labels[2])  # L625
        num_chunks = int(labels[3])  # L626
        data = bytes.fromhex(labels[4])  # L627：只取 labels[4]；非十六进制 → ValueError → NXDOMAIN
        pending_message = self.pending_messages.get(message_id)  # L629
        if not pending_message:  # L630：首次出现该 message_id
            pending_message = self.TunneledMessage(message_id, message_type, num_chunks)  # L632：chunks=[None]*num_chunks
            self.pending_messages[message_id] = pending_message  # L633
        elif pending_message.message_type != message_type:  # L634：同 message_id 不同类型
            raise ValueError('New data chunk type %s does not match current message type %s for message ID %s'
                             % (pending_message.message_type.value, message_type.value, message_id))  # L635-636
        pending_message.add_chunk(chunk_index, data)  # L637：槽位空才写入；越界下标抛 IndexError（不被 L392 的 except ValueError 捕获）
```
条件：仅隔离靶场；QNAME 至少 5 段并且以配置域或其子域结尾；每个分片的数据必须完整放在单个标签内（按 RFC 1035 标签 ≤63 字节，单个十六进制标签最多 62 个十六进制字符，即 31 字节原始数据）；`chunk_index` 必须为 `0..num_chunks-1`，hex 字符串长度为偶数。
检测/噪声：DNS 日志中配置域左侧出现 5 段结构化标签：数字型 `message_id`、两字母类型（`be`/`id` 等）、小整数 `chunk_index`/`num_chunks`、长十六进制标签；A 查询用于上行与取指令，TXT 查询用于取指令。合法 CDN/随机子域也会出现长域名，需结合固定后缀、两字母类型位置与 A/TXT 交替判断。
以下摘录 [contact_dns.py](../../Caldera/app/contacts/contact_dns.py) 第 363–403 行：`_get_response_for_dns_request` 是 UDP 请求的总分派，先校验域名后缀，再按 qtype 分支（AAAA 返回随机 IPv6、其他非 A/TXT 返回空 SUCCESS、A/TXT 进入分片存储），最后决定 NXDOMAIN、完成处理或“未齐套”应答。
```python
    async def _get_response_for_dns_request(self, dns_request_packet):  # L363
        labels = dns_request_packet.qname_labels  # L375
        if dns_request_packet.qname.lower() != self.domain.lower() \
                and not dns_request_packet.qname.lower().endswith('.' + self.domain.lower()):  # L376-377：只接受配置域本身或其子域
            self.log.warning('Received request for qname %s that is not the C2 DNS tunneling domain %s' %
                             (dns_request_packet.qname, self.domain))  # L378-379
            self.log.warning('Sending NXDOMAIN response.')  # L380
            return self._generate_nxdomain_response(dns_request_packet)  # L381：域外名字 → NXDOMAIN
        if dns_request_packet.record_type == DnsRecordType.AAAA:  # L382：AAAA 返回随机 IPv6 占位
            return self._generate_dummy_ipv6_response(dns_request_packet)  # L383
        elif dns_request_packet.record_type not in (DnsRecordType.A, DnsRecordType.TXT):  # L384：仅 A/TXT 进入隧道
            self.log.warning('Received unsupported DNS record type request %d' % dns_request_packet.record_type.value)  # L385
            return self._generate_empty_response(dns_request_packet)  # L386：其他 qtype → NOERROR 空应答
        message_id = labels[0]  # L388
        try:
            self._store_data_chunk(labels)  # L391：解析并存储分片，ValueError 由下面捕获
        except ValueError as e:  # L392
            self.log.warning('Invalid dns tunneling message type received from client. Full error: %s' % e)  # L394
            return self._generate_nxdomain_response(dns_request_packet)  # L395：类型/十六进制/整数非法 → NXDOMAIN
        if self._message_complete(message_id) or dns_request_packet.record_type != DnsRecordType.A:  # L398：A 查询需齐套；非 A 直接视为完成
            self._store_completed_message(message_id)  # L399：从 pending_messages 移到 completed_messages
            return await self._generate_response_for_completed_message(message_id, dns_request_packet)  # L400：按消息类型分发
        else:
            return self._generate_response_for_incomplete_message(dns_request_packet)  # L403：A 分片未齐 → 偶数末位随机 A 记录
```
条件：仅隔离靶场；`contact_dns.py` 仅对配置域及其子域响应；非法消息类型/十六进制/整数字符串由 L392 捕获并回 NXDOMAIN；若 `chunk_index` 越界抛 `IndexError`，不会被该 `except` 捕获，`_handle_msg`（第 351–356 行）记录错误且不发送应答。
检测/噪声：配置域外查询收到 NXDOMAIN 并在 `contact_dns_handler` 日志产生 WARNING；AAAA 查询得到随机 IPv6、其他类型得到 NOERROR 空应答；A 记录应答为随机 IPv4，偶数末位表示分片未齐、奇数末位表示服务端已处理完消息（第 584–587、606–612、639–646 行）。这些随机应答不同于正常静态解析，但只在配置域或其子域上出现。
以下摘录 [contact_dns.py](../../Caldera/app/contacts/contact_dns.py) 第 540–562、579–582、601–604、639–646 行：`_process_beacon` 解出 UTF-8 JSON（非 Base64，`_unpack_json` 第 589–595 行）并调用 `_get_beacon_response` 生成与 HTTP 相同的响应字段（第 564–577 行），把 Base64 后的响应 JSON 暂存在 `pending_instructions[message_id]`；取指令时按 254 字节切片，未读完追加 `.`，最后一片追加 `,` 并删除该项；A/TXT 默认 TTL 300（`DnsResponse.default_ttl`，第 180 行，`max_txt_size=255` 第 179 行）。
```python
    def _generate_data_chunk_txt_response(self, data_repo, request_context, stored_response):  # L540
        data = bytearray(stored_response.read_data(DnsResponse.max_txt_size - 1))  # L541：每次取最多 254 字节
        if stored_response.finished_reading():  # L542：已读完
            data.append(self._completed_data_suffix)  # L544：追加 ','（0x2C）
            data_repo.pop(request_context.request_id)  # L545：删除 pending_instructions 中该项
        else:
            data.append(self._remaining_data_suffix)  # L547：追加 '.'（0x2E）
        return self._generate_txt_response(request_context.dns_request, data, DnsResponse.default_ttl)  # L548：TTL 300

    async def _process_beacon(self, request_context):  # L550
        profile = self._unpack_json(request_context.request_contents)  # L551：DNS 请求体是 UTF-8 JSON 的十六进制标签解码结果（非 Base64）
        if profile:
            profile['paw'] = profile.get('paw')  # L553
            profile['contact'] = profile.get('contact', self.name)  # L554：默认记为 'dns'
            beacon_response = await self._get_beacon_response(profile)  # L555：与 HTTP 相同的 paw/sleep/watchdog/instructions 等字段
            self._store_beacon_response(request_context.request_id, beacon_response)  # L558：按 message_id 暂存响应
            return self._generate_server_ready_ipv4_response(request_context.dns_request)  # L559：奇数末位 A 记录表示可以来取
        else:
            self.log.warning('Empty profile received from beacon message ID %s' % request_context.request_id)  # L561
            return self._generate_nxdomain_response(request_context.dns_request)  # L562：空/非法 JSON → NXDOMAIN

    def _store_beacon_response(self, beacon_id, response_dict):  # L579
        response_bytes = b64encode(json.dumps(response_dict).encode('utf-8'))  # L581：响应 JSON → Base64 字节
        self.pending_instructions[beacon_id] = self.StoredResponse(response_bytes)  # L582：键是 beacon 的 message_id

    def _generate_txt_response(self, dns_request_packet, txt_bytes, ttl):  # L601
        payload = len(txt_bytes).to_bytes(1, byteorder='big') + txt_bytes  # L602：TXT RDATA = 1 字节长度（≤255）+ 内容
        answer_obj = DnsAnswerObj(DnsRecordType.TXT, dns_request_packet.dns_class, ttl, payload)  # L603
        return DnsResponse.generate_response_for_query(dns_request_packet, DnsResponseCodes.SUCCESS, [answer_obj])  # L604

    @staticmethod
    def _generate_random_ipv4_response(last_octet_even):  # L640
        random_ip_int = random.randrange(1, 0xffffffff)  # L643
        if (random_ip_int % 2 == 0 and not last_octet_even) or (random_ip_int % 2 == 1 and last_octet_even):  # L644：保证末字节奇偶
            random_ip_int += 1  # L645
        return random_ip_int.to_bytes(4, byteorder='big')  # L646
```
条件：仅隔离靶场；DNS beacon 数据必须是原始 JSON 的十六进制编码，不能先 Base64；取指令的 TXT 查询必须复用 beacon 的 `message_id`（`pending_instructions` 按它索引），读完最后一片后该项被删除，再取同一 `message_id` 返回 NXDOMAIN；`StoredResponse.read_data`（第 285–294 行）按偏移顺序读，乱序/重复请求会得到当前偏移的数据。
检测/噪声：TXT 应答为 `1 字节长度 + ≤254 字节数据 + 1 字节标记`，标记 `.`/`,` 是明显的自定义结束约定；一次 beacon 响应的 TXT 查询数 = `ceil(len(Base64(JSON)) / 254)`；A/TXT TTL 均为 300；服务端没有待取指令的 TTL 清理，只有最后一片被取走才 `pop`。
以下为卡内自检/校验单元：仅用 Python 3.10+ 标准库，复现 `contact_http.py` 第 22、26–36、29 行的 Base64 JSON 双向编解码与字段校验（`paw`、`sleep`、`watchdog`、两层编码的 `instructions`、可选的 `new_contact`/`executor_change`，并显式标出源码不读取的 `encryption`），以及 `contact_dns.py` 第 130–149、260–277、540–548、579–604、620–646 行的 QNAME 标签编解码、按 `chunk_index`/`num_chunks` 分片重组和 TXT 分片重组；不导入 aiohttp、不打开套接字、不启动 Caldera。占位符通过 D02 环境变量读取，默认使用回环/示例值。
```python
#!/usr/bin/env python3
"""Caldera HTTP/DNS 接触点报文自检（Python 3.10+，仅标准库，不联网、不启动 Caldera）。

对照 mitre/caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b：
  - app/contacts/contact_http.py 第 17-38 行：POST /beacon 的 Base64 JSON 收发；
  - app/contacts/contact_dns.py 第 130-149、540-548、579-637 行：QNAME 标签编解码、
    chunk 重组与 TXT 分片；
  - app/service/contact_svc.py 第 57-93、175-198 行：心跳、指令队列与结果回传字段。
占位符按项目文档/代码卡组装/公共约定.md 的 CSKF_* 环境变量读取；未设置时使用回环示例默认值。
退出码沿用 D02：0 成功，1 参数错误（E_ARG），3 校验失败（E_VERIFY）。
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import struct
import sys
from typing import Any

EXIT_OK = 0
EXIT_ARG = 1
EXIT_VERIFY = 3

# Caldera 的 DNS 消息类型（contact_dns.py 第 251-258 行）；自检只用到 be 与 id。
MESSAGE_TYPES = {"be", "id", "pr", "pf", "pd", "ur", "ud"}
# 单个 DNS 标签上限 63 字节（RFC 1035 第 2.3.4 节）。数据以十六进制放在一个标签里，
# 62 个十六进制字符 = 31 字节原始数据，标签长度留 1 字节余量。
HEX_CHARS_PER_LABEL = 62
# contact_dns.py 第 541 行每次读取 max_txt_size - 1 = 254 字节，再追加 1 字节结束/续传标记。
TXT_DATA_BYTES = 254
SUFFIX_MORE = 0x2E   # '.'：还有后续 TXT 分片（contact_dns.py 第 248 行）
SUFFIX_LAST = 0x2C   # ','：最后一个 TXT 分片，服务端同时删除 pending_instructions 项（第 249、545 行）


class CheckError(Exception):
    """带 D02 退出码与短码的自检错误。"""

    def __init__(self, code: int, short: str, message: str):
        super().__init__(message)
        self.code = code
        self.short = short


def load_config() -> dict[str, Any]:
    """读取 D02 占位符对应的环境变量并校验范围；非法值不进入后续自检。"""
    def env_int(name: str, default: int) -> int:
        raw = os.environ.get(name)
        if raw is None or raw == "":
            return default
        try:
            return int(raw, 10)
        except ValueError as exc:  # D02：类型解析失败 → 退出码 3，E_VERIFY
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{name} 不是十进制整数") from exc

    host = os.environ.get("CSKF_C2_HOST", "127.0.0.1").strip()
    # <C2_HOST> 按 D02：主机名或 IP，不含 scheme、端口与路径；自检只做基本检查。
    if not host or "://" in host or "/" in host or (":" in host and not host.startswith("[")):
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_C2_HOST 格式不符合 <C2_HOST>")
    port = env_int("CSKF_C2_PORT", 8888)  # 上游 app.contact.http 默认端口为 8888
    interval = env_int("CSKF_BEACON_INTERVAL", 60)
    jitter = env_int("CSKF_JITTER", 20)
    if not 1 <= port <= 65535:
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_C2_PORT 必须在 1-65535")
    if not 1 <= interval <= 86400:
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_BEACON_INTERVAL 必须在 1-86400")
    if not 0 <= jitter <= 90:
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_JITTER 必须在 0-90")
    domain = os.environ.get("CSKF_DOMAIN", "lab.test").strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]{1,253}", domain) or domain.startswith(".") or domain.endswith("."):
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_DOMAIN 不是小写 FQDN")
    dns_server = os.environ.get("CSKF_DNS_SERVER", "127.0.0.1:53").strip()
    if not re.fullmatch(r"[0-9A-Fa-f.:]+", dns_server):
        raise CheckError(EXIT_ARG, "E_ARG", "CSKF_DNS_SERVER 只作示例展示，需为 IP 或 IP:端口")
    return {"host": host, "port": port, "interval": interval, "jitter": jitter,
            "domain": domain, "dns_server": dns_server}


# ---------- contact_http.py：Base64 JSON 收发与字段校验 ----------

def encode_b64_json(obj: Any) -> bytes:
    """复现 contact_http.py 第 36 行的响应编码：json.dumps → Base64 文本。"""
    return base64.b64encode(json.dumps(obj).encode("utf-8"))


def decode_b64_json(body: bytes) -> Any:
    """复现 contact_http.py 第 22 行：Base64 文本 → UTF-8 文本 → json.loads。

    上游 BaseWorld.decode_bytes（app/utility/base_world.py，库内快照未收录）先 b64decode，
    再按 UTF-8 解码（忽略非法字节）并去掉 CR/LF；contact_http.py 把结果交给 json.loads。
    b64decode 默认忽略空白，所以文档示例中 base64 行尾的空格不会报错。
    """
    try:
        text = body.decode("ascii")
        decoded = base64.b64decode(text.encode("ascii")).decode("utf-8", errors="ignore")
        decoded = decoded.replace("\r\n", "").replace("\n", "")  # 与 BaseWorld.decode_bytes 一致
        return json.loads(decoded)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"beacon 报文不是合法 Base64 JSON：{exc}") from exc


PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
REQUIRED_RESULT_KEYS = ("id", "output", "pid", "status")


def validate_beacon_request(profile: Any) -> list[str]:
    """按 contact_http.py 第 22-25 行与 contact_svc.py 第 57-93 行校验请求顶层字段。

    返回非致命提示列表（例如出现源码不读取的字段或有冲突的字段）。
    """
    notes: list[str] = []
    if not isinstance(profile, dict):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "beacon JSON 顶层必须是对象")
    paw = profile.get("paw")
    if paw is not None:
        if not isinstance(paw, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "paw 必须是字符串")
        if not PAW_RE.fullmatch(paw):
            # contact_svc.py 第 106-112 行会用 re.sub(r'[^\w.\-]', '', paw) 清洗旧 paw，
            # 含其他字符会被静默改写成另一个 ID，客户端会表现为每次都是新 agent。
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "paw 含有会被 _sanitize_paw 删除的字符")
    for key in ("platform", "host", "group", "username", "architecture", "contact", "server"):
        if key in profile and not isinstance(profile[key], str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{key} 必须是字符串")
    if "executors" in profile:
        executors = profile["executors"]
        if (not isinstance(executors, list) or not executors
                or not all(isinstance(e, str) and e for e in executors)):
            # 文档：没有 platform 与 executors 时服务端无法匹配可执行指令（不报错，只是拿不到指令）。
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "executors 必须是非空字符串列表")
    for key in ("sleep_min", "sleep_max", "watchdog"):
        if key in profile:
            if isinstance(profile[key], bool) or not isinstance(profile[key], int) or profile[key] < 0:
                raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{key} 必须是非负整数")
            if key in ("sleep_min", "sleep_max"):
                # contact_svc.py 第 79-82 行以 dict(sleep_min=..., **kwargs) 构造新 agent；
                # 请求同时带同名键时 Python 会抛 TypeError，被 contact_http.py 第 37 行捕获后没有响应体。
                notes.append(f"{key} 与 contact_svc.py 第 79-82 行显式参数冲突，新 agent 首次心跳可能失败")
    if "sleep_min" in profile and "sleep_max" in profile and profile["sleep_min"] > profile["sleep_max"]:
        notes.append("sleep_min > sleep_max；BaseWorld.jitter 会交换上下界后再取随机数")
    if "encryption" in profile:
        notes.append("encryption 不是 contact_http.py 读取的字段：源码只做 Base64 编解码，没有加密开关")
    if "results" in profile:
        results = profile["results"]
        if not isinstance(results, list):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "results 必须是列表")
        for idx, item in enumerate(results):
            if not isinstance(item, dict):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", f"results[{idx}] 必须是对象")
            missing = [k for k in REQUIRED_RESULT_KEYS if k not in item]
            if missing:
                # contact_svc.py 第 67 行读 result['id']，第 69 行 Result(**result) 需要 id/output，
                # 第 73 行读 result['pid']；缺任一键会在服务端抛 KeyError/TypeError。
                raise CheckError(EXIT_VERIFY, "E_VERIFY", f"results[{idx}] 缺少字段 {missing}")
            for k in ("id", "output"):
                if not isinstance(item[k], str):
                    raise CheckError(EXIT_VERIFY, "E_VERIFY", f"results[{idx}].{k} 必须是字符串")
    if paw is None:
        notes.append("请求未带 paw：服务端按 Agent.__init__（c_agent.py 第 121 行）生成 6 位小写字母新 paw")
    return notes


def validate_beacon_response(body: bytes, expected_paw: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """按 contact_http.py 第 26-36 行校验响应，并解开两层 JSON 编码的 instructions。"""
    response = decode_b64_json(body)
    if not isinstance(response, dict):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "beacon 响应 JSON 顶层必须是对象")
    for key in ("paw", "sleep", "watchdog", "instructions"):
        if key not in response:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"beacon 响应缺少字段 {key}")
    if not isinstance(response["paw"], str) or not response["paw"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "响应 paw 必须是非空字符串")
    if expected_paw is not None and response["paw"] != expected_paw:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "响应 paw 与请求不一致")
    for key in ("sleep", "watchdog"):
        value = response[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"响应 {key} 必须是非负整数")
    if "encryption" in response:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "encryption 不是 contact_http.py 构造的响应字段")
    outer = response["instructions"]
    if not isinstance(outer, str):
        # 第 29 行：json.dumps([json.dumps(i.display) ...]) 让 instructions 成为“字符串里的 JSON 数组字符串”。
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "instructions 必须是 JSON 字符串")
    try:
        raw_items = json.loads(outer)
    except json.JSONDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions 第一层解码失败：{exc}") from exc
    if not isinstance(raw_items, list):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "instructions 第一层必须是数组")
    instructions: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_items):
        if not isinstance(raw, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions[{idx}] 必须是 JSON 字符串（第二层编码）")
        try:
            item = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions[{idx}] 第二层解码失败：{exc}") from exc
        if not isinstance(item, dict):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions[{idx}] 必须是对象")
        # 字段名按 How-to-Build-Agents 文档与 contact_svc.py 第 190-198 行的实参核对；
        # Instruction.display 的源码不在库内快照中，因此只把核心字段作为必需项。
        for key, typ in (("id", str), ("executor", str), ("command", str),
                         ("sleep", (int, float)), ("timeout", (int, float))):
            if key not in item or isinstance(item[key], bool) or not isinstance(item[key], typ):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions[{idx}].{key} 缺失或类型不符")
        if item["sleep"] < 0 or item["timeout"] < 0:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"instructions[{idx}] 的 sleep/timeout 不能为负")
        instructions.append(item)
    if "new_contact" in response and not isinstance(response["new_contact"], str):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "new_contact 必须是字符串")
    if "executor_change" in response:
        change = response["executor_change"]
        if (not isinstance(change, dict) or change.get("action") not in ("remove", "update_path")
                or not isinstance(change.get("executor"), str)):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "executor_change 不符合 c_agent.py 第 330、344 行的结构")
    return response, instructions


def caldera_next_sleep(sleep_min: int, sleep_max: int, rng: random.Random) -> int:
    """复现 c_agent.py 第 175-176 行 → BaseWorld.jitter('min/max')：取 [min,max] 随机整数秒。"""
    lo, hi = (sleep_max, sleep_min) if sleep_min > sleep_max else (sleep_min, sleep_max)
    return rng.randint(lo, hi)


def d02_interval_bounds(interval: int, jitter_pct: int) -> tuple[float, float]:
    """D02 第 2.2 节的 interval×(1±jitter/100) 上下界，仅用于与 Caldera 的随机区间对照。"""
    return interval * (1 - jitter_pct / 100.0), interval * (1 + jitter_pct / 100.0)


# ---------- contact_dns.py：QNAME 标签编码、分片与 TXT 分片 ----------

def encode_qname_labels(labels: list[str]) -> bytes:
    """复现 contact_dns.py 第 130-137 行 _get_qname_bytes：1 字节长度 + ASCII 标签，末尾 0x00。"""
    out = bytearray()
    for label in labels:
        raw = label.encode("ascii")
        if not 1 <= len(raw) <= 63:  # RFC 1035 第 2.3.4 节：单个标签 ≤63 字节
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"DNS 标签长度非法：{len(raw)}")
        out.append(len(raw))
        out.extend(raw)
    out.append(0)
    if len(out) > 255:  # RFC 1035 第 3.1 节：域名线缆表示（含长度字节与根零字节）≤255 字节
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "QNAME 线缆长度超过 255 字节")
    return bytes(out)


def decode_qname_labels(data: bytes) -> tuple[list[str], int]:
    """复现 contact_dns.py 第 139-149 行 _parse_qname_labels：逐段读长度+标签，遇 0 结束。

    上游只处理未压缩的标签序列；返回 (labels, 含末尾零字节的消耗字节数)。
    指向报文前部的压缩指针（0xC0）不在上游实现范围内，本函数同样不解析。
    """
    labels: list[str] = []
    offset = 0
    consumed = 1  # 上游 representation_length 从 1 开始，把结尾的 0 字节计入长度
    while offset < len(data):
        length = data[offset]
        if length == 0:
            break
        if length > 63 or offset + 1 + length > len(data):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "QNAME 标签长度非法或数据截断")
        try:
            labels.append(data[offset + 1: offset + 1 + length].decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "QNAME 标签不是 UTF-8") from exc
        offset += 1 + length
        consumed += 1 + length
    if offset >= len(data) or data[offset] != 0:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "QNAME 缺少结尾零字节")
    return labels, consumed


def build_query_packet(labels: list[str], qtype: int = 1, txid: int = 0x1234) -> bytes:
    """构造最小 DNS 查询报文（12 字节头 + QNAME + QTYPE + QCLASS=IN），只用于自检线缆编码。"""
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)  # flags: RD=1；QDCOUNT=1
    qname = encode_qname_labels(labels)
    return header + qname + struct.pack(">HH", qtype, 1)


def parse_query_packet(packet: bytes) -> tuple[list[str], int]:
    """解析自检构造的 DNS 查询：返回 (labels, qtype)。"""
    if len(packet) < 12:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "DNS 报文不足 12 字节")
    labels, consumed = decode_qname_labels(packet[12:])
    qtype_offset = 12 + consumed
    if qtype_offset + 4 > len(packet):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "DNS 查询缺少 QTYPE/QCLASS")
    qtype, qclass = struct.unpack(">HH", packet[qtype_offset:qtype_offset + 4])
    if qclass != 1:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "DNS CLASS 不是 IN(1)")
    return labels, qtype


def build_beacon_qnames(message_id: str, payload: bytes, domain: str) -> list[list[str]]:
    """按 contact_dns.py 第 368-374、620-637 行的 QNAME 布局切分 'be' 消息。

    labels = [message_id, message_type, chunk_index, num_chunks, hex_data, *domain_labels]
    上游 _store_data_chunk 只读取 labels[4] 作为十六进制数据，因此每个 chunk 的数据必须放在单个标签内；
    本函数按 HEX_CHARS_PER_LABEL=62 切分，每片最多 31 字节原始数据。
    """
    hex_payload = payload.hex()
    chunks = [hex_payload[i:i + HEX_CHARS_PER_LABEL] for i in range(0, len(hex_payload), HEX_CHARS_PER_LABEL)] or [""]
    domain_labels = domain.split(".")
    qnames: list[list[str]] = []
    for idx, chunk_hex in enumerate(chunks):
        if not chunk_hex:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "chunk 数据不能为空标签（DNS 标签长度至少 1）")
        labels = [message_id, "be", str(idx), str(len(chunks)), chunk_hex, *domain_labels]
        # 先用线缆编码校验每段长度与整名长度，避免只在实际发包时才发现标签超长。
        encode_qname_labels(labels)
        qnames.append(labels)
    return qnames


def build_download_qname(message_id: str, domain: str) -> list[str]:
    """指令下载请求（'id'）：按 _store_data_chunk 要求仍带第 5 段十六进制数据占位 '00'。

    上游 _store_data_chunk（第 623-627 行）对所有 A/TXT 请求都执行 bytes.fromhex(labels[4])；
    下载类请求不需要额外数据，自检用 '00' 占位；上游 Sandcat DNS 扩展源码不在库内快照，实际取值以客户端为准。
    """
    labels = [message_id, "id", "0", "1", "00", *domain.split(".")]
    encode_qname_labels(labels)
    return labels


def store_chunk(state: dict[str, dict[str, Any]], labels: list[str]) -> str:
    """复现 contact_dns.py 第 620-637 行 _store_data_chunk 的分片收集，并补上范围检查。"""
    if len(labels) < 5:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "隧道 QNAME 至少需要 5 段标签")
    message_id, message_type, idx_s, total_s, hex_data = labels[:5]
    if message_type not in MESSAGE_TYPES:
        # 上游第 624 行 MessageType(labels[1]) 抛 ValueError，第 392-395 行捕获后回 NXDOMAIN。
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"未知 DNS 消息类型 {message_type!r}")
    try:
        chunk_index, num_chunks = int(idx_s, 10), int(total_s, 10)
        data = bytes.fromhex(hex_data)
    except ValueError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"chunk_index/num_chunks/hex 解析失败：{exc}") from exc
    if num_chunks < 1 or not 0 <= chunk_index < num_chunks:
        # 上游第 637 行直接写下标，越界会抛 IndexError（不被第 392 行的 except ValueError 捕获）。
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "chunk_index 超出 num_chunks 或 num_chunks 非正")
    entry = state.get(message_id)
    if entry is None:
        entry = {"type": message_type, "chunks": [None] * num_chunks, "required": num_chunks, "completed": 0}
        state[message_id] = entry
    elif entry["type"] != message_type:
        # 上游第 634-636 行：同一 message_id 的类型不一致抛 ValueError → NXDOMAIN。
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "同一 message_id 的消息类型不一致")
    elif entry["required"] != num_chunks:
        # 上游未校验同 message_id 的 num_chunks 是否变化；自检取更严格口径，避免按错误分片数重组。
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "同一 message_id 的 num_chunks 不一致")
    if data and entry["chunks"][chunk_index] is None:
        entry["chunks"][chunk_index] = data
        entry["completed"] += 1
    return message_id


def take_completed_message(state: dict[str, dict[str, Any]], message_id: str) -> bytes | None:
    """复现 TunneledMessage.is_complete/export_contents（第 273-277 行）与第 416-424 行出队。"""
    entry = state.get(message_id)
    if entry is None or entry["completed"] != entry["required"]:
        return None
    state.pop(message_id, None)
    if any(part is None for part in entry["chunks"]):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "分片计数已满但仍有空片")
    return b"".join(entry["chunks"])


def split_txt_response(data: bytes) -> list[bytes]:
    """复现 contact_dns.py 第 540-548 行与第 601-604 行的 TXT 分片格式。

    每片最多 TXT_DATA_BYTES(254) 字节；未读完追加 '.'(0x2E)，最后一片追加 ','(0x2C)。
    返回值每项是 1 字节长度前缀 + 数据 + 后缀（即 TXT RDATA），单个 character-string 内容 ≤255 字节。
    """
    if not data:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "TXT 响应数据不能为空")
    chunks: list[bytes] = []
    for start in range(0, len(data), TXT_DATA_BYTES):
        piece = bytearray(data[start:start + TXT_DATA_BYTES])
        piece.append(SUFFIX_LAST if start + TXT_DATA_BYTES >= len(data) else SUFFIX_MORE)
        chunks.append(bytes([len(piece)]) + bytes(piece))
    return chunks


def reassemble_txt_response(rdatas: list[bytes]) -> bytes:
    """按后缀 '.'/',' 重组 TXT 分片；只有 ',' 表示最后一片（contact_dns.py 第 542-547 行）。

    上游服务端每次只读 254 字节并追加标记；按标记拼接是客户端侧行为，本函数用于校验分片协议。
    """
    out = bytearray()
    for idx, rdata in enumerate(rdatas):
        if len(rdata) < 2 or rdata[0] != len(rdata) - 1:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"TXT 分片 {idx} 的长度前缀不匹配")
        body = rdata[1:]
        suffix = body[-1]
        if suffix not in (SUFFIX_MORE, SUFFIX_LAST):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"TXT 分片 {idx} 后缀不是 '.' 或 ','")
        is_last_chunk = idx == len(rdatas) - 1
        if (suffix == SUFFIX_LAST) != is_last_chunk:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "TXT 分片结束标记与分片顺序不一致（提前结束或缺少 ','）")
        out.extend(body[:-1])
    return bytes(out)


# ---------- 自检主流程 ----------

def run_self_check(cfg: dict[str, Any]) -> None:
    """用示例值跑通 HTTP beacon 与 DNS beacon/指令下载的编码、分片与校验；不做任何网络访问。"""
    rng = random.Random(20261222)  # 固定种子只为让自检输出可重复，不影响生产语义
    paw = "a1b2c3d4e5f6"  # 示例 paw（12 位十六进制字符，满足 _sanitize_paw 保留字符集）

    # 1) HTTP 请求：profile → Base64(JSON)，模拟 contact_http.py 第 22 行的输入。
    profile = {
        "paw": paw,
        "platform": "linux",
        "executors": ["sh"],
        "host": "lab-target",
        "username": "lab-user",
        "architecture": "amd64",
        "server": f"http://{cfg['host']}:{cfg['port']}",
    }
    request_body = encode_b64_json(profile)
    decoded_profile = decode_b64_json(request_body)
    notes = validate_beacon_request(decoded_profile)
    assert decoded_profile == profile
    assert not notes, notes  # 示例不带 sleep_min/encryption 等会触发提示的字段

    # 2) 下一次联系时间：agents.yml 默认 sleep_min=30、sleep_max=60（第 5-6 行）。
    sleep_min, sleep_max = 30, 60
    sleep_from_server = caldera_next_sleep(sleep_min, sleep_max, rng)
    assert sleep_min <= sleep_from_server <= sleep_max
    d02_lo, d02_hi = d02_interval_bounds(cfg["interval"], cfg["jitter"])
    assert 0 < d02_lo <= d02_hi

    # 3) HTTP 响应：paw/sleep/watchdog/instructions（contact_http.py 第 26-29 行）。
    instruction = {
        "id": "00000000-0000-4000-8000-000000000001",  # 示例 link id（UUID 形式）
        "executor": "sh",
        "command": base64.b64encode(b"id").decode("ascii"),
        "sleep": 2,
        "timeout": 60,
        "payloads": [],
        "uploads": [],
        "deadman": False,
        "delete_payload": True,
    }
    response_obj = {
        "paw": paw,
        "sleep": sleep_from_server,
        "watchdog": 0,
        "instructions": json.dumps([json.dumps(instruction)]),
    }
    response_body = encode_b64_json(response_obj)
    parsed_response, instructions = validate_beacon_response(response_body, expected_paw=paw)
    assert parsed_response["sleep"] == sleep_from_server
    assert instructions[0]["executor"] == "sh" and instructions[0]["sleep"] == 2

    # 4) DNS beacon：把同一 profile 的 JSON 文本按 QNAME 分片发送并重组。
    dns_payload = json.dumps(profile).encode("utf-8")
    message_id = "281723"  # 上游注释示例中的 6 位十进制 message_id（contact_dns.py 第 369 行）
    qnames = build_beacon_qnames(message_id, dns_payload, cfg["domain"])
    assert len(qnames) >= 2  # JSON 超过 31 字节，会切成多个 A 查询分片
    state: dict[str, dict[str, Any]] = {}
    for labels in qnames:
        packet = build_query_packet(labels, qtype=1)  # A 查询携带 'be'
        parsed_labels, qtype = parse_query_packet(packet)
        assert parsed_labels == labels and qtype == 1
        store_chunk(state, parsed_labels)
    body = take_completed_message(state, message_id)
    assert body is not None and json.loads(body.decode("utf-8")) == profile

    # 5) DNS 指令下载：服务端把 beacon 响应 JSON 做 Base64 后放入 pending_instructions，
    #    再用 TXT 分片返回（contact_dns.py 第 579-582、540-548 行）。
    response_bytes = base64.b64encode(json.dumps(response_obj).encode("utf-8"))
    txt_rdatas = split_txt_response(response_bytes)
    fetch_qname = build_download_qname(message_id, cfg["domain"])
    fetch_state: dict[str, dict[str, Any]] = {}
    store_chunk(fetch_state, fetch_qname)
    assert take_completed_message(fetch_state, message_id) is not None  # TXT 查询按非 A 记录直接视为完成
    rebuilt = reassemble_txt_response(txt_rdatas)
    assert rebuilt == response_bytes
    dns_response, dns_instructions = validate_beacon_response(rebuilt, expected_paw=paw)
    assert dns_response["sleep"] == sleep_from_server and dns_instructions[0]["id"] == instruction["id"]
    txt_queries_needed = len(response_bytes) // TXT_DATA_BYTES + (1 if len(response_bytes) % TXT_DATA_BYTES else 0)
    assert txt_queries_needed == len(txt_rdatas)

    # 6) 可选字段、提示与失败分支：缺 paw/出现 encryption 时给出提示；非法 Base64 JSON、非法消息类型报错。
    optional_response, _ = validate_beacon_response(encode_b64_json(dict(
        response_obj, new_contact="dns", executor_change={"action": "remove", "executor": "sh"})), expected_paw=paw)
    assert optional_response["new_contact"] == "dns" and optional_response["executor_change"]["action"] == "remove"
    try:
        validate_beacon_response(encode_b64_json(dict(response_obj, encryption=True)), expected_paw=paw)
        raise AssertionError("应拒绝源码未定义的 encryption 响应字段")
    except CheckError as exc:
        assert exc.short == "E_VERIFY"
    notes_missing_paw = validate_beacon_request({"platform": "linux", "executors": ["sh"]})
    assert any("paw" in n for n in notes_missing_paw)
    notes_extra = validate_beacon_request(dict(profile, encryption=True, sleep_min=5))
    assert any("encryption" in n for n in notes_extra) and any("sleep_min" in n for n in notes_extra)
    for bad_body in (b"not-base64-json", b"@@@@"):
        try:
            decode_b64_json(bad_body)
            raise AssertionError("应拒绝非法报文")
        except CheckError as exc:
            assert exc.code == EXIT_VERIFY
    bad_labels = [message_id, "zz", "0", "1", "00", *cfg["domain"].split(".")]
    try:
        store_chunk({}, bad_labels)
        raise AssertionError("应拒绝未知消息类型")
    except CheckError as exc:
        assert exc.short == "E_VERIFY"

    # 仅打印示例端点与统计结果，不发起连接。
    print(f"http endpoint: http://{cfg['host']}:{cfg['port']}/beacon (POST, body=Base64(JSON))")
    print(f"dns endpoint: udp://{cfg['dns_server']} domain={cfg['domain']}")
    print(f"next sleep: caldera random {sleep_from_server}s in [{sleep_min},{sleep_max}]; "
          f"D02 bounds {d02_lo:.1f}-{d02_hi:.1f}s (comparison only)")
    print(f"dns beacon: {len(qnames)} A queries -> {len(dns_payload)} bytes reassembled")
    print(f"dns instruction fetch: {len(txt_rdatas)} TXT queries -> {len(response_bytes)} base64 bytes")


def main(argv: list[str]) -> int:
    if len(argv) > 1 and argv[1] not in ("-h", "--help"):
        print("usage: caldera_contact_check.py [--help]", file=sys.stderr)
        return EXIT_ARG
    if len(argv) > 1:
        print(__doc__)
        return EXIT_OK
    try:
        run_self_check(load_config())
    except CheckError as exc:
        print(f"self-check failed [{exc.short}]: {exc}", file=sys.stderr)
        return exc.code
    print("self-check ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```
条件：仅在已授权隔离靶场或本机离线解释器运行；脚本不联网、不启动 Caldera、不读写业务文件，只校验内存中的示例报文；写卡时在 Python 3.13.14 上运行输出 `self-check ok` 并以 0 退出（未启动 Caldera 本体）。
检测/噪声：本机执行不产生网络连接与监听端口；若把脚本保存到磁盘，Windows 可能产生 Sysmon 11（FileCreate）记录，Linux 可能产生文件创建审计；脚本无持久化改动。
校验：将上一代码块保存为 `caldera_contact_check.py`，执行 `python3 caldera_contact_check.py`（Python 3.10+，仅标准库；期望 6 行输出、末行 `self-check ok`、退出码 0；非法环境变量时退出码 1 或 3）；可先执行 `python3 -m py_compile caldera_contact_check.py` 检查语法。写卡时在 Python 3.13.14 上通过；未启动 Caldera、未联网。

## 预期行为与失败分支

正常链路（HTTP）：首次 `POST /beacon` 的 profile 不带 `paw` 时，`handle_heartbeat` 将其当作新 agent，按 `agents.yml` 的 `sleep_min`/`sleep_max`/`watchdog` 建对象（`contact_svc.py` 第 78–83 行），`Agent.__init__` 生成 6 位小写字母 `paw`（`c_agent.py` 第 121 行），响应返回 `paw`、`sleep`、`watchdog`、`instructions`；之后客户端每次都带该 `paw`。操作员创建未结束 operation 并生成匹配 ability 的 link（`status=-3`、`collect` 为空）后，下一次 `/beacon` 的 `instructions` 返回这些指令并把 link 标记为已领取（`contact_svc.py` 第 178–198 行）；客户端执行后把 `results`（含 `id`、`output`、`pid`、`status` 等）放回同一个 `/beacon` 请求，本次响应不再带新指令（第 75–77 行），结果保存并更新 link（第 114–132 行），下一次心跳取后续指令。

正常链路（DNS）：agent 先把 beacon profile 序列化为 JSON 文本再转十六进制，按 `message_id.be.chunk_index.num_chunks.hex_data.<domain>` 拆成多个 A 查询（每片一个标签，最多 31 字节原始数据）；服务端未齐套时回偶数末位随机 A 记录，齐套后处理并回奇数末位随机 A 记录，同时把 Base64 响应 JSON 存入 `pending_instructions[message_id]`；agent 用同一 `message_id` 发 `id` 类型 TXT 查询，按 254 字节一片取回，片尾 `.` 表示还有、`,` 表示最后一片并删除缓存；响应内容与 HTTP 的响应 JSON 字段相同（`paw`/`sleep`/`watchdog`/两层编码的 `instructions` 等），只是整体先 Base64 再走 TXT。

| 场景 | 预期行为或失败结果 | 源码依据 |
| --- | --- | --- |
| HTTP 请求体不是 Base64 或解码后不是合法 JSON | `_beacon` 进入 `except`，只写 ERROR 日志 `Malformed beacon: ...`，不构造响应；aiohttp 以 500 结束该请求（无 D02 错误信封） | `contact_http.py` 第 22、37–38 行 |
| 新 agent 首次 profile 带 `sleep_min`/`sleep_max`/`watchdog` | `dict(sleep_min=..., **kwargs)` 出现重名关键字，抛 `TypeError`，进入同上 500 分支；建议首次心跳只带基础 profile | `contact_svc.py` 第 79–82 行（由 Python `dict()` 语义推导） |
| `paw` 含 `_sanitize_paw` 不保留的字符 | 清洗后变成另一个 `paw`，服务端按新 agent 处理并生成新标识；客户端若不采用响应 `paw`，每次心跳都像新 agent | `contact_svc.py` 第 60–62、106–112 行 |
| profile 缺 `platform` 或 `executors` | 不报错，但 `capabilities()` 找不到可用 executor，`instructions` 为空数组字符串；agent 拿不到指令 | `c_agent.py` 第 178–189、200–208 行；官方 How to Build Agents 文档 |
| `results` 缺 `id`、`output`、`pid` 或 `status` | `result['id']`（第 67 行）、`Result(**result)`（第 69 行，至少需 `id` 与 `output`）或 `result['pid']`（第 73 行）抛异常，进入 500 分支；不会保存该结果 | `contact_svc.py` 第 66–74 行、`c_result.py` 第 30 行 |
| 同一 link 已下发但响应丢失 | `link.collect` 已写入时间（第 187 行），下一次 `_get_instructions` 不再选中它；没有租约或超时重投，需要重新创建 link/operation | `contact_svc.py` 第 179、187 行 |
| 管理员把 `pending_contact` 改为其他接触点 | 响应附加 `new_contact`；客户端不处理时继续走原接触点 | `contact_http.py` 第 30–32 行；`c_agent.py` 第 150 行、第 351–358 行 |
| 服务端设置 executor 变更 | 响应附加 `executor_change` 并从待分配字段清空；客户端不处理时保持原 executors | `contact_http.py` 第 33–35 行；`c_agent.py` 第 321–358 行 |
| DNS QNAME 不在配置域或其子域 | 记 WARNING，返回 NXDOMAIN | `contact_dns.py` 第 376–381 行 |
| DNS AAAA 或其他非 A/TXT 查询 | AAAA 返回随机 IPv6 AAAA；其他 qtype 返回 NOERROR 空应答；都不进入分片处理 | `contact_dns.py` 第 382–386、411–414 行 |
| DNS 消息类型非法、hex 非法、整数非法 | `_store_data_chunk` 抛 `ValueError`，被第 392 行捕获，记 WARNING 并回 NXDOMAIN | `contact_dns.py` 第 389–395、623–627 行 |
| DNS `chunk_index` 越界或为负 | `TunneledMessage.add_chunk` 下标访问抛 `IndexError`，不被 `except ValueError` 捕获，`_handle_msg` 记录异常且不回包（客户端超时） | `contact_dns.py` 第 268–271、351–356、392、637 行 |
| 分片未齐就发 TXT 查询 | 非 A 记录在第 398 行被直接视为“完成”，随后 `export_contents()` 对 `None` 分片 `b''.join` 会抛 `TypeError`，`_handle_msg` 记录异常且不回包；取指令应在 A 分片齐套后再发 | `contact_dns.py` 第 276–277、351–356、397–400 行 |
| DNS 取指令 `message_id` 不对或已取完 | `pending_instructions` 无该项，返回 NXDOMAIN | `contact_dns.py` 第 528–538、545 行 |
| DNS 服务重启或处理中丢片 | `pending_messages`/`pending_instructions` 等均在内存字典（第 319–343 行），重启全部丢失；未完成分片无 TTL/条数上限，持续累积直到进程退出 | `contact_dns.py` 第 309–343 行 |
| 停止接触点 | DNS `stop()` 关闭 UDP transport；`contact_http.py` 没有 `stop()` 方法，`ContactService._stop_c2_channel` 以 `hasattr(contact, 'stop')` 判断，HTTP 路由不由此处撤销；已部署 agent 是否停止由自身 heartbeat/watchdog 与后续清理任务决定，心跳响应没有终止指令 | `contact_dns.py` 第 29–31 行；`contact_http.py` 第 8–38 行；`contact_svc.py` 第 42–48、171–173 行；`c_agent.py` 第 244–250 行 |
| 自检脚本环境变量非法 | `CSKF_C2_PORT` 越界等返回退出码 1（E_ARG）；非整数返回 3（E_VERIFY）；未知参数返回 1；`--help` 返回 0；正常输出 `self-check ok` 返回 0 | 卡内自检单元 `load_config`/`main` |

`watchdog` 的 0 表示按官方文档不因失联自杀（How to Build Agents 第 Part #5 节）；`c_agent.kill()` 将 `watchdog` 置 1、`sleep_min`/`sleep_max` 置 3，这只是服务端把新值放进后续响应，终止动作在 agent 侧（Sandcat `evaluateWatchdog`，外部核对）。

## 对应检测观测

### HTTP 服务端日志、请求与周期

- **服务端访问日志**：aiohttp/前置反向代理记录 `POST /beacon`；路径固定、无查询串；合法请求 200，解析/心跳异常因未返回 Response 呈 500。请求与响应体都是 Base64 文本，响应默认 `Content-Type: text/plain; charset=utf-8`。
- **应用日志（需 DEBUG 级别才有心跳明细）**：`contact_svc` 输出 `First time http beacon from <paw>`（首跳）、`Incoming http beacon from <paw>`（后续心跳）、`Received result for link <id> from agent <paw> via contact http`（回传结果）；`contact_http` 输出 `Malformed beacon: ...`（ERROR）、`Sending agent instructions to switch from C2 channel ...`、`Asking agent to update executor: ...`（DEBUG）。这些是 Python `logging` 文本行，不是 D02 JSON Lines；日志是否落盘取决于部署的 logging 配置（库内未归档 `app_svc` 日志配置）。
- **请求头与 User-Agent**：在锁定提交的 Sandcat `gocat/contact/api.go` 中，HTTP `/beacon` 请求只设置 `User-Agent` 头，没有 `Authorization` 或 `Content-Type`；`gocat/sandcat.go` 默认 UA 为 `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3112.113 Safari/537.36`，可用 `-userAgent` 参数覆盖（2026-12-22 在 GitHub 固定提交在线核对，本库未归档 Sandcat）。UA 可被任意修改，单独出现不能定性；应与 `POST /beacon` 路径、周期和主机进程关联。
- **周期**：默认 `sleep_min: 30`、`sleep_max: 60`（[agents.yml](../../Caldera/conf/agents.yml) 第 5–6 行），响应 `sleep` 每次在 30–60 秒间均匀随机；若一次响应里有多条指令，agent 在每条指令后还会按 `instruction.sleep`（operation jitter 默认 `2/8`，即 2–8 秒随机整数）暂停。短窗口内只看 1–2 次心跳时，不能据此断言固定周期；观察至少覆盖数个默认间隔。
- **`/api/rest` 重复请求**：库内快照只归档 `app/api/v2/schemas/link_result_schema.py`，未包含 REST 路由、认证、前端或 API 轮询代码；Caldera 管理面路径（旧资料常写 `/api/rest`，本提交目录为 `app/api/v2`）与重复请求周期**写卡时未核对**。若代理/服务端日志出现固定周期、带会话 Cookie 或 API key、来自管理端浏览器/脚本的 `/api/rest` 或 `/api/v2/...` 重复请求，应先按管理面轮询处理，不要与植入体发起的无认证 `POST /beacon` 混同；具体端点与频率写卡时回填。可衔接 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 94 行（管理面行为需依赖访问日志）的读法。

### DNS 观测

- **传输与端口**：仅 UDP（`contact_dns.py` 第 27 行 `create_datagram_endpoint`），无 TCP 53 监听；目的端口取 `app.contact.dns.socket`，库内实际值以 [default.yml](../../Caldera/conf/default.yml) 为准，示例用 `<DNS_SERVER>`。
- **QNAME 结构**：`<message_id>.<be|id|pr|pf|pd|ur|ud>.<chunk_index>.<num_chunks>.<hex_data>.<domain>`（第 368–374、620–637 行）；第 2 段是两字母类型，第 5 段是十六进制数据，末尾为配置域。上行 beacon 与取指令下载都带这 5 段；下载类 `id` 也要求第 5 段为合法十六进制（见自检单元用 `00` 占位）。
- **记录类型与应答**：仅 A 与 TXT 进入隧道；AAAA 得到随机 IPv6，其他 qtype 得到 NOERROR 空应答；域外名字得到 NXDOMAIN。A 记录应答是随机 IPv4，末字节偶数表示分片未齐，奇数表示消息已处理（第 584–587、606–612、639–646 行）；TXT RDATA 为 `1 字节长度（≤255）+ 内容`，内容最后 1 字节为 `.`（还有后续）或 `,`（最后一片）；A 与 TXT 默认 TTL 300（第 180 行）。
- **轮询周期与查询数**：服务端不主动轮询，频率由 agent 的 `sleep` 决定（默认 30–60 秒随机，与 HTTP 相同）。每轮 beacon 至少包含上行 A 查询与取指令 TXT 查询：按 RFC 1035 标签 ≤63 字节，单个十六进制标签最多 62 个十六进制字符（31 字节原始数据），上行 A 查询数约为 `ceil(hex(JSON 请求) / 可放十六进制字符数)`；响应 JSON 先 Base64，TXT 查询数为 `ceil(len(Base64(JSON 响应)) / 254)`。库内未归档 Sandcat 的 DNS 扩展（`gocat-extensions/contact/dns_tunneling.go`），实际 message_id 生成、标签切分与并发顺序写卡时回填；检测上不要把“一轮 beacon = 1 个 DNS 查询”当作前提。
- **主机与解析器关联**：Windows 可用 Sysmon 22（DNS Query，字段 `QueryName`、`QueryResults`）和 Sysmon 3（Network Connect）；Linux 用解析器查询日志/auditd/Zeek `dns.log`。查询名结构特征需完整 QNAME，部分解析器会截断长名或只记父域，见 [用 TShark 导出 DNS 查询名与查询类型](../../../../网络流量/DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../../网络流量/DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)。随机 A 记录、随机 AAAA 与固定 TTL 300 只在配置域上出现才有意义。

### 流量字段、ATT&CK 与库内检测资料

- **流量/代理字段**：Zeek `http.log` 关注 `method=POST`、`uri=/beacon`、`host`、`user_agent`、`status_code`、`request_body_len`、`response_body_len`，见 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)；`conn.log` 关注同一目的地址的周期性短连接、字节数与包数（[Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)）；`dns.log` 关注 `query`、`qtype_name`、`rcode_name`、`answers`、`TTLs`。Suricata 的 `http.uri`、`dns.query`、`dns.rrname`、`dns.qtype` 与 `eve.json` 字段可做规则方向，语法与字段以部署版本为准（[Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)、[Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)）。
- **ATT&CK**：HTTP 通道对应 `T1071.001` Application Layer Protocol: Web Protocols；DNS 通道对应 `T1071.004` Application Layer Protocol: DNS，均为 Command and Control 战术（2026-12-22 核对官方页面，见 [T1071.001](https://attack.mitre.org/techniques/T1071/001/)、[T1071.004](https://attack.mitre.org/techniques/T1071/004/)）。若改用非标准端口可另记 `T1571`，本卡未在源码中固定非标准端口，不展开。
- **库内检测映射**：[检测映射.md](../../C2流量与协议特征/检测映射.md) 覆盖 dnscat2 类 DNS 隧道、Malleable profile、TLS 指纹与 Zeek/Suricata 字段读法，未针对 Caldera 编写成品规则；[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 83–97 行把 Caldera 的接触点日志范围、HTTP 心跳字段与库内资料做了关联，均标注未实测。建议把本卡的 `/beacon` 路径 + 请求体 Base64、30–60 秒随机心跳、配置域 QNAME 的 5 段结构、TXT 末尾 `.`/`,`、TTL 300 与随机 A/AAAA 作为候选特征，先在隔离靶场采集基线再定阈值。
- **Sigma 示例（库内已有，均非 Caldera 专用）**：[lnx_auditd_susp_c2_commands.yml](../../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/lnx_auditd_susp_c2_commands.yml) 基于 auditd 对 curl/wget/base64/nc 等工具的 execve 审计（规则说明自 2026-04 起仅匹配旧版 auditd 配置）；[win_security_cobaltstrike_service_installs.yml](../../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_cobaltstrike_service_installs.yml) 针对 EventID 4697 的 Cobalt Strike 风格服务安装，不匹配 Caldera。主机命令行/服务日志写法可参考 [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../../../检测响应/Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[为 System 7045 写服务路径候选规则](../../../../检测响应/Sigma规则/为%20System%207045%20写服务路径候选规则.md)；Sigma 规则目录见 [Sigma 规则说明](../../../../检测响应/Sigma规则/README.md) 与 [SigmaHQ 原文规则库](../../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/README.md)。库内没有 Caldera `/beacon` 或 HTTP beacon 专用 Sigma 规则，专用规则写卡时回填；规则命中与误报未实测。
- **主机侧**：指令由 `sh`/`psh`/`cmd` 等 executor 执行后，主机可见对应进程与命令行；payload 下载/上传走 `/file/download`、`/file/upload`（官方文档说明，源码未在库内快照）。采集前提见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)；`self.report` 不是审计日志，磁盘上的 link 状态/结果文件与代理访问日志需分别保存。

## 清理与回滚

本卡只做静态阅读与本地内存自检，未改动系统；以下步骤用于在隔离虚拟机或一次性临时目录实际部署/验证 Caldera 后的清理，写卡时未执行 Caldera 部署。

- **准备与快照**：部署前给隔离虚拟机打快照并记录网络拓扑（仅靶场网段/回环）；只在一次性目录（例如 `$HOME/caldera-lab`）克隆或解压源码、创建 venv；不要复用宿主机的真实配置、凭据或代理设置。
- **停止进程与监听**：在运行 `server.py` 的终端按 `Ctrl+C`；核对自己启动的进程已退出（`pgrep -af 'server.py'` 无输出；只清理自己启动的 PID，不对宿主机执行宽泛 `pkill -f`）。核对配置端口不再监听：`ss -lunpt | grep -E ':(<C2_PORT>|<DNS_SERVER 端口>)\b'`（或 `netstat -anup`）无输出；若为 HTTPS 加了反向代理/插件，一并停止并关闭其端口。
- **删除临时数据与配置**：删除一次性目录内的 venv、源码、`__pycache__`、`conf/local.yml`（或恢复部署前备份）、`exfil_dir`/`reports_dir` 与结果/日志文件、测试下载的 payload 与上传文件；清除测试产生的本地 DNS 区域/转发条目、`/etc/hosts` 改动、防火墙放行规则与系统/会话代理设置；恢复快照可一次覆盖上述改动并复验。
- **凭据轮换**：若在靶场临时生成过登录口令、API key、`encryption_key`、`crypt_salt` 等测试值，只放在未入库的临时配置或环境变量中，结束后删除并轮换；不要把含真实值的配置、日志或抓包提交入库；正式卡与仓库中不得出现这些值。
- **自检脚本清理**：删除临时保存的 `caldera_contact_check.py` 和 `__pycache__`；如果设置过 `CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_BEACON_INTERVAL`、`CSKF_JITTER`、`CSKF_DOMAIN`、`CSKF_DNS_SERVER`，在当前 shell 执行 `unset`，并在新会话确认不再存在。
- **复验**：`pgrep -af 'server.py|sandcat'` 无本次测试进程；上述端口均未监听；一次性目录、配置、日志、结果文件与自检脚本已删除；靶场 DNS/防火墙/代理恢复原状；快照恢复后系统状态与部署前一致。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[README.md](../../Caldera/README.md)、[contact_http.py](../../Caldera/app/contacts/contact_http.py)、[contact_dns.py](../../Caldera/app/contacts/contact_dns.py)、[contact_svc.py](../../Caldera/app/service/contact_svc.py)、[c_agent.py](../../Caldera/app/objects/c_agent.py)、[planning_svc.py](../../Caldera/app/service/planning_svc.py)、[c_operation.py](../../Caldera/app/objects/c_operation.py)、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)、[agents.yml](../../Caldera/conf/agents.yml)、[default.yml](../../Caldera/conf/default.yml)、[requirements.txt](../../Caldera/requirements.txt)、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本：仓库 `https://github.com/mitre/caldera`（发布页与提交归属为 `https://github.com/apache/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，GitHub API 核对提交日期 2026-12-18；本库取得日期 2026-12-20，来源与许可依据见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)、哈希见 [校验清单.sha256](../../校验清单.sha256)。许可为 Apache License 2.0（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)）。`plugins/sandcat` 是子模块（锁定 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`），本库未归档内容；本卡对其 `runAgent`、`gocat/contact/api.go`、`gocat/core/core.go` 的说明来自 GitHub 固定提交在线核对（2026-12-22），只作对照。
- 库内导读与约定：[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道与远程任务 README](../../README.md)、[控制通道与远程任务代码卡 README](../README.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-05）。

### 官方文档、标准与外部仓库核对（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Caldera How to Build Agents | <https://caldera.readthedocs.io/en/latest/How-to-Build-Agents.html> | `POST /beacon`；profile 以 Base64 发送；响应返回 sleep、watchdog、instructions（指令列表 Base64）；每条 instruction 含 id、sleep、command、executor、timeout、payload、uploads；`/file/download`、`/file/upload` 的说明 |
| Caldera Server configuration | <https://caldera.readthedocs.io/en/readthedocs-test/Server-configuration.html> | `app.contact.http`、`app.contact.dns.domain`（其他域返回 NXDOMAIN）、`app.contact.dns.socket` 的说明；`en/latest/Server-configuration.html` 在核对时返回 404，实际打开该可用页 |
| RFC 1035 | <https://www.rfc-editor.org/rfc/rfc1035> | §2.3.4/§3.1 标签 ≤63 字节、域名 ≤255 字节；§3.2.2 TXT 类型值 16 |
| MITRE ATT&CK T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols，Command and Control（子技术属于 T1071） |
| MITRE ATT&CK T1071.004 | <https://attack.mitre.org/techniques/T1071/004/> | Application Layer Protocol: DNS，Command and Control（子技术属于 T1071） |
| Sandcat（外部子模块仓库） | <https://github.com/mitre/sandcat/tree/ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082> | `gocat/core/core.go` 的 `runAgent` 睡眠/watchdog 循环；`gocat/contact/api.go` 的 `/beacon` Base64 请求、仅设 `User-Agent`、结果同入口回传；`gocat/sandcat.go` 的默认 UA 与 `-userAgent`（按固定提交 raw 文件核对） |

### 许可

本卡文字与自检脚本为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。上游 Caldera 源码摘录版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用并保留提交、LICENSE 与 NOTICE 链接；本卡只在摘录中补写中文注释，未修改库内上游原文。Sandcat 为独立仓库（Apache-2.0），本卡只作机制对照，未复制其代码。示例中的 `127.0.0.1`、`8888`、`lab.test`、`a1b2c3d4e5f6`、`281723` 等均为隔离靶场或虚构值，不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-22。
