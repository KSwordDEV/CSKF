# Caldera/Stockpile 本地隔离部署与 contact 对照说明

语言/运行时：Python 3.11+（固定提交 README 第 61–62 行；`conf/default.yml` 第 55–59 行要求 3.11.0） ｜ 平台与架构：服务端面向 Linux/macOS（README 第 61 行）；接触点监听回环或隔离网段 ｜ 依赖与版本：Caldera 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`、Stockpile 固定提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`；`Caldera/requirements.txt`（`aiohttp==3.14.4`、`aioftp==0.27.2`、`websockets==15.0`、`asyncssh==2.24.1` 等）、`Stockpile/requirements.txt`（`donut-shellcode==1.0.2`、`networkx==2.8.5`、`numpy>=1.20`、`matplotlib>=3.5.2`） ｜ 前提与权限：仅已授权隔离靶场或本机回环；部署须使用上游完整检出（库内快照不含 `server.py`、`Dockerfile`、`plugins/` 与多个服务实现）；不改生产网络 ｜ 动作：固定版本、逐文件列出 9 个 `contact_*.py` 的入口/配置键/轮询与报文编码、核对 `run_contact` 名称、说明本地隔离部署与清理、建立与 Stockpile YAML 的字段对应及观测点 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<DOMAIN>`、`<DNS_SERVER>`、`<LISTEN_HOST>`、`<USER>`、`<PASS>` ｜ 证据状态：文档核对

## 1. 简介、适用版本与边界

本文对应交接需求 R-C2X-D06，供离线查阅 Caldera/Stockpile 的接触点实现、配置来源、隔离部署步骤和检测观测点，并与 [HTTP接触点服务.md](HTTP接触点服务.md)（R-C2X-05）配套。全部结论来自库内固定提交文件或 2026-12-22 对官方文档的只读核对；没有在编写环境安装依赖、启动 `server.py`、部署 agent、运行 ability、扫描端口或发送测试报文。下文命令与配置块用于读者在隔离靶场复现，属于文档核对结果，不是本机实测。

安全边界：示例地址只用 `127.0.0.1` 与回环端口，主机/账号/口令用 `<USER>`、`<PASS>` 等占位符；不写真实令牌、密码、密钥、主机与域名。上游 `conf/default.yml` 第 4–5、10、29、60–65 行等位置的演示口令与 API key 均为上游默认值，本文不复述其值，也不得在靶场沿用。所有操作只在一次性虚拟机或隔离网段执行。

版本固定与来源：

| 组件 | 仓库与发布者 | 固定提交 | 库内版本标记 | 许可 | 库内入口 |
| --- | --- | --- | --- | --- | --- |
| Apache Caldera (Incubating) | 原 MITRE Caldera，现 Apache Software Foundation 孵化项目；`https://github.com/apache/caldera`（`mitre/caldera` 重定向到同一提交） | `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` | 取得日期 2026-12-20（[来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md) 第 22、27 行） | Apache-2.0（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)） | [README](../../Caldera/README.md)、[requirements.txt](../../Caldera/requirements.txt)、[校验清单.sha256](../../校验清单.sha256) |
| Stockpile 插件 | MITRE（Caldera 默认 TTP 插件）；`https://github.com/mitre/stockpile` | `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc` | `VERSION.txt` 为 `2.9.0-70f4d5475f63faec164aeaf9f49d8ad7`（[VERSION.txt](../../Stockpile/VERSION.txt) 第 1 行） | Apache-2.0（[LICENSE](../../Stockpile/LICENSE)） | [README](../../Stockpile/README.md)、[requirements.txt](../../Stockpile/requirements.txt)、[conf/default.yml](../../Stockpile/conf/default.yml) |

库内快照只含选定文件：Caldera 43 个、Stockpile 265 个，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。Caldera 快照缺少 `server.py`、`Dockerfile`、`plugins/` 子模块内容、`app/utility/base_world.py`、`data_svc`、`file_svc`、`event_svc`、`rest_api` 及 Web/API 其余代码（[来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md) 第 28–29 行）；Stockpile 快照缺少 `app/parsers/`、`hook.py`、`payloads/` 下的二进制与脚本载荷（同文件第 40–41 行）。因此不能直接用库内目录启动服务；第 5 节的部署步骤要求按同一提交取得上游完整仓库，库内文件用于核对。

适用条件与写法约定：

- 任务信封、占位符和短码由 [数据契约](../../../../../项目文档/数据契约.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）和 [server/API契约.md](../server/API契约.md)（R-C2X-D04）定义；Caldera 自有 `/beacon` 与 QNAME 报文不复用 D03/D04 的信封，对照见 [HTTP接触点服务.md](HTTP接触点服务.md) 第 22–33 行与本文第 3 节。
- 本文不安排运行任何 Stockpile ability；所有 ability/adversary 仅作为 YAML 字段与加载路径的示例。检测点给出日志前提和误报条件，未在库内检测规则上实测。

## 2. 组件关系

```text
server.py（未归档）
  ├─ aiohttp application / Web UI / REST API（未归档）
  ├─ 服务注册与插件加载（未归档）
  │    ├─ contact_svc.py：按心跳分发 agent 与指令（L57–93、L175–198）
  │    ├─ planning_svc.py + app/planners/atomic.py：按 adversary.atomic_ordering 生成 link
  │    ├─ file_svc / data_svc / event_svc（未归档）
  │    └─ plugins/stockpile（库内 Stockpile/）：data/abilities、data/adversaries、data/sources、data/planners
  └─ app/contacts/contact_*.py：各接触点注册到 contact_svc，按各自协议收发
agent（Sandcat 未归档，子模块提交见来源说明第 27 行）
  └─ 以 paw 周期联系接触点 → 心跳换指令 → 回传 results
```

| 组件 | 库内文件与关键行 | 职责 |
| --- | --- | --- |
| 接触点服务 | [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 27–33、57–93、114–132、175–198 行 | `handle_heartbeat` 处理新/旧 agent、保存结果、取指令；`self.report` 只存内存，重启即失（第 16–24、33 行） |
| 规划服务 | [planning_svc.py](../../Caldera/app/service/planning_svc.py) 第 335–360 行 | `_generate_new_links` 过滤可执行 ability/executor，生成 `Link`，用 `operation.jitter` 采样 `link.jitter`（第 358 行） |
| 默认 planner | [atomic.py](../../Caldera/app/planners/atomic.py) 第 9–29、35–42 行 | 按 `adversary.atomic_ordering` 顺序为每个 agent 选第一条可用 link；无 link 时把 `next_bucket` 置 `None`（第 29 行） |
| Agent 对象 | [c_agent.py](../../Caldera/app/objects/c_agent.py) 第 115–121、175–176、178–208、244–250、268–273 行 | 默认 `paw` 生成 6 位小写字母；`calculate_sleep()` 取 `sleep_min/sleep_max` 区间随机秒；ability 匹配与 executor 选择；`kill()` 把 watchdog 置 1、sleep 区间置 3/3 |
| Ability 对象 | [c_ability.py](../../Caldera/app/objects/c_ability.py) 第 14–46、49–120、128–153 行 | schema 字段与 `id`→`ability_id` 映射；executor 匹配由平台与 executor 名决定 |
| Adversary 对象 | [c_adversary.py](../../Caldera/app/objects/c_adversary.py) 第 12–51、62–68 行 | `atomic_ordering` 是 ability id 列表；兼容旧 `phases`；未指定 objective 时用默认值（第 9、68 行） |
| Operation / Link | [c_operation.py](../../Caldera/app/objects/c_operation.py) 第 134–157 行、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py) 第 104–128、224–226 行 | operation 默认 `jitter='2/8'`；link 状态定义在 `c_link.py` 第 120–128 行 |
| Stockpile 插件 | [README.md](../../Stockpile/README.md) 第 5–12 行、[stockpile_svc.py](../../Stockpile/app/stockpile_svc.py) 第 9–35 行 | 通过 `plugins/stockpile/data/*` 提供 abilities、adversaries、planners、facts；`dynamically_compile` 把编译输出写到插件 `data/payloads/`（第 22–28 行） |

固定提交的接触点共 9 个 `contact_*.py`，另有 `handles/h_beacon.py`、`tunnels/tunnel_ssh.py`、`utility/c_tcp_session.py` 三个辅助文件；没有第 10 个 `contact_*.py`，也没有 `run_contact` 函数（第 4.1 节）。

## 3. `contact_*.py` 对照

### 3.1 入口、配置键与轮询方式

| 文件（行数） | 入口类与函数（行号） | 读取的配置键（`conf/default.yml` 行） | 触发或服务器轮询 | 响应中的下次联系/状态字段 |
| --- | --- | --- | --- | --- |
| [contact_http.py](../../Caldera/app/contacts/contact_http.py)（38） | `Contact` L8；`start` L17–18；`_beacon` L20–38 | 文件内不调用 `get_config`；`app.contact.http`（L15）由部署/ability 使用 | 请求驱动：`POST /beacon`（L18）；无服务器循环 | `paw`、`sleep=await agent.calculate_sleep()`（L27）、`watchdog`、双层 JSON 编码的 `instructions`（L26–29）；可选 `new_contact`（L30–32）、`executor_change`（L33–35） |
| [contact_html.py](../../Caldera/app/contacts/contact_html.py)（32） | `Contact` L8；`start` L16–17；`_accept_beacon` L19–32 | `app.contact.html`（L14，默认 `/weather`） | 请求驱动：任意方法路由到 `app.contact.html`（L17），渲染 `weather.html`（L19）；无循环 | 与 HTTP 相同的 `paw/sleep/watchdog/instructions`（L26–29），整体 Base64 放入模板变量 `instructions`（L30）；异常返回空列表（L31–32） |
| [contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（47） | `Contact` L8；`start` L18–22；`Handler` L29–47 | `app.contact.udp`（L25，默认 `0.0.0.0:7011`） | UDP 数据报驱动：`create_datagram_endpoint`（L22）；`datagram_received`（L39–47）建任务处理；无轮询 | 本文件不返回心跳响应；`handles/h_beacon.py` 第 10–18 行调用 `handle_heartbeat` 后忽略其返回值，仅在有 `callback` 时向该端口回 `roger` |
| [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)（43） | `Contact` L7；`start` L17–24；`stop` L26–27；`Handler` L30–43 | `app.contact.websocket`（L26，默认 `0.0.0.0:7012`） | `websockets.serve`（L20）等待连接，`await self.stop_future`（L21）保持服务；无轮询 | 文件内无报文编码与响应构造；`Handler.handles` 初始化为空列表（L34），按路径第一段前缀匹配 handler（L39–41），固定提交没有注册的 handler |
| [contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py)（162） | `Contact` L12；`start` L25–29；`operation_loop` L53–66；`handle_sessions` L68–86；`TcpSessionHandler` L89–162 | `app.contact.tcp`（L19，默认 `0.0.0.0:7010`） | 服务器主动轮询：`operation_loop` 每 20 秒（L58）执行 `refresh`（L56）与 `handle_sessions`（L57） | 每个会话调用 `handle_heartbeat(paw=session.paw)`（L70），逐条下发指令（L74–78），回传 results（L79–81），再 `sleep(instruction.sleep)`（L82）；无 `sleep/watchdog` 心跳响应 |
| [contact_dns.py](../../Caldera/app/contacts/contact_dns.py)（650） | `Contact` L13；`start` L23–27；`stop` L29–31；`Handler` L247；`datagram_received` L348–349；`_get_response_for_dns_request` L363–403；`_store_data_chunk` L620–637；`_process_beacon` L550–562；`_get_beacon_response` L564–577 | `app.contact.dns.domain`（L6）与 `app.contact.dns.socket`（L7，默认 `0.0.0.0:8853`） | UDP 数据报驱动（L27）；每条查询创建任务处理（L348–349），无服务器定时循环 | Beacon 的 A 响应只表示“可来取”；响应 JSON 按 message_id 存入 `pending_instructions`（L558、L579–582），由后续 TXT 查询按 254 字节分片取走（L540–548）；响应字段同 HTTP（L566–576） |
| [contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py)（222） | `Contact` L26；`start` L42–44；`stop` L46–48；`check_config` L90–100；`FtpHandler` L103；`handle_agent_file` L163–180；`create_beacon_response` L188–197 | `app.contact.ftp.host`（L8）、`port`（L9）、`server.dir`（L11）、`user`（L12）、`pword`（L10）；常量默认值在 L14–23 | 被动 FTP 服务：aioftp 监听并处理 `stor`（L116–161）；无轮询循环 | 把含 `paw/sleep/watchdog/instructions` 的 JSON 写入 `ftp_dir/<paw>/Response.txt`（L167–168、L188–197）；有 `new_contact`，没有 `executor_change` |
| [contact_gist.py](../../Caldera/app/contacts/contact_gist.py)（286） | `Contact` L23；`start` L62–72；`gist_operation_loop` L78–83；`handle_beacons` L88–96；`_send_instructions` L157–168 | `app.contact.gist`（L13，GitHub token） | 服务器主动轮询：每 15 秒（L83）拉 results、beacons、uploads；token 为空或格式不符时不启动（L63–72） | 通过 GitHub Gist 回写 Base64 JSON 响应，字段同 HTTP 加 `new_contact`、`executor_change`（L158–167） |
| [contact_slack.py](../../Caldera/app/contacts/contact_slack.py)（303） | `Contact` L23；`start` L62–68；`slack_operation_loop` L70–75；`handle_beacons` L80–89；`_send_instructions` L153–161 | `app.contact.slack.api_key`（L16）、`bot_id`（L17）、`channel_id`（L18）；token 格式校验在 L77–78 | 服务器主动轮询：每 15 秒（L75）拉 results、beacons、uploads；token 格式不符时不启动（L62–68） | 通过 Slack 消息发送 Base64 JSON 响应，字段为 `paw/sleep/watchdog/instructions` 与可选 `new_contact`（L154–160），不含 `executor_change`；带 `results` 的 beacon 不回发指令（L87–89） |

### 3.2 报文编码、鉴权/加密字段与外网依赖

| 文件 | 上行解码 / 下行编码 | 鉴权、加密字段与 TLS | 是否需要外网服务 | 固定提交中的其他事实 |
| --- | --- | --- | --- | --- |
| [contact_http.py](../../Caldera/app/contacts/contact_http.py) | 请求体经 `contact_svc.decode_bytes` 再 `json.loads`（L22）；响应 `json.dumps` 后经 `encode_string`（L36），即双向 Base64 JSON 文本 | 不校验令牌，无 TLS 配置；不读取 `encryption` 字段；使用 `conf/default.yml` 的 `encryption_key` 也不在本文件 | 否 | 唯一路由 `POST /beacon`（L18）；异常只记日志无响应（L37–38），aiohttp 以 500 结束 |
| [contact_html.py](../../Caldera/app/contacts/contact_html.py) | `await request.text()` 后 `decode_bytes`（L22），响应 `encode_string(json.dumps(response))`（L30） | 不校验令牌，无 TLS | 否 | 异常一律返回空 `instructions`（L31–32）；响应嵌入 `weather.html` 模板 |
| [contact_udp.py](../../Caldera/app/contacts/contact_udp.py) | `json.loads(data.decode())`（L42），明文 JSON；`h_beacon.py` 把 `executors` 按逗号拆列表（L12） | 无鉴权、无加密 | 否 | 消息必须带 `tag` 字段，目前只注册 `beacon`（L34–36、L43）；解析异常仅 debug 日志（L45–46） |
| [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py) | 文件内无 JSON/Base64 编解码 | 无鉴权；日志记录器级别设为 100（L13），常规日志被抑制 | 否 | `Handler.handles = []`（L34）；只按 `connection.request.path` 首段匹配，未匹配或异常仅 debug（L40–43） |
| [contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py) | 握手为一行 JSON（L145–147）；指令按明文行发送（L131）；读取响应后 `json.loads`（L134–135）；上行结果字段 `id/output/status/agent_reported_time`（L79–80，未带 `pid`） | 无鉴权、无 TLS | 否 | `accept` 把 `executors` 拆成列表、`contact='tcp'`（L113–115）；`send` 写空格、短暂 sleep 后写 `cmd+\n`（L129–131）；`_attempt_connection` 中 `time.sleep(0.1)` 为阻塞调用（L152）；结果缺少 `pid` 与 `contact_svc.py` 第 73 行 `result['pid']` 的读取不一致，首次回传可能抛 `KeyError` |
| [contact_dns.py](../../Caldera/app/contacts/contact_dns.py) | 请求为 QNAME 十六进制标签（L627）；Beacon 为 UTF-8 JSON 的 hex（L551、L589–595）；响应 JSON 先 Base64（L581），再按 TXT 分片返回；TXT 每片数据 254 字节 + `.`/`,` 后缀（L540–548） | 无鉴权，无 TLS/DoT；无 `encryption` 字段 | 否 | A/TXT TTL 均为 300（L180、L413、L548、L587、L612）；`max_txt_size=255`（L179）；AAAA 返回随机 IPv6（L411–414）；域外 QNAME 回 NXDOMAIN（L376–381） |
| [contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py) | FTP 文件内容为明文 JSON：`Alive.txt` 是 profile（L164–168）、`Results.txt` 是结果（L174–176）、`Payload.txt` 是取 payload 请求（L169–173）；`Response.txt` 内 `instructions` 是 Base64 字符串的 JSON（L188–197） | FTP 用户名/口令来自配置（L34–39）；无显式 TLS 配置；另建只读匿名账户 `/anon`（L13、L73–84） | 否 | 上传文件存到 exfil 子目录（L214–218）；`check_config` 在配置缺失时写入 `0.0.0.0`、默认账号/口令等值（L90–100），因此不能靠删配置关闭该监听 |
| [contact_gist.py](../../Caldera/app/contacts/contact_gist.py) | 入站 gist 内容 Base64 解码后 `json.loads`（L105–106、L118–119）；下行 `_encode_string(json.dumps(response))` 为 Base64（L168、L285–286）；文件上传由 `curl`/分片元数据拼接（L124–143、L194–213） | 请求头 `Authorization: token <GITHUB_TOKEN>`（L16）；`verify_ssl=False`（L17）；token 格式正则校验（L25、L85–86） | 是：`https://api.github.com/gists`（L254、L258、L263） | 轮询间隔 15 秒（L83）；每次读取后删除对应 gist（L239）；说明与代码均依赖外部网络 |
| [contact_slack.py](../../Caldera/app/contacts/contact_slack.py) | 消息正文 `|` 分隔，数据段 Base64 JSON（L100、L113、L220–222、L257）；上传内容 Base64 解码（L148） | 请求头 `Authorization: Bearer <SLACK_TOKEN>`（L16）；`verify_ssl=False`（L17）；token 正则校验（L78） | 是：`slack.com/api/chat.postMessage`、`files.upload`、`chat.delete`、`conversations.history`（L243、L266、L270、L275） | 轮询间隔 15 秒（L75）；只取最近 60 秒消息（L243）；文件读取 `url_private`（L227） |

各文件的 `encryption_key`（`conf/default.yml` 第 29 行）与 `crypt_salt`（第 28 行）没有被上述 contact 文件引用；`encryption_key` 的注释用途是文件加密，真正读取它的 `BaseWorld` 未归档。HTTP 与 DNS 的报文只做 Base64/十六进制编码，不含 TLS、HMAC 或逐报文加密字段；需要 HTTPS 时应按官方文档使用 SSL 插件或反向代理，二者均不在库内快照中。

### 3.3 关键函数说明

**HTTP 与 HTML（请求驱动）**：`contact_http.py` 第 17–18 行只把 `POST /beacon` 挂到 `app_svc.application.router`；`_beacon`（第 20–38 行）完成“读原始体 → Base64 解码 → `json.loads` → 取 `paw`/`contact` → `handle_heartbeat` → 组装响应”的完整链路。响应中的 `instructions` 经过 `json.dumps([json.dumps(i.display) for i in instructions])`（第 29 行），客户端需解码两次。`contact_html.py` 第 16–32 行与 HTTP 逻辑相同，但路由键来自 `app.contact.html`、`contact` 固定写 `'html'`、响应交给 Jinja2 模板 `weather.html`（第 19、30 行），异常时静默返回空指令（第 31–32 行）。

**UDP 与 WebSocket（数据报/长连接）**：`contact_udp.py` 第 39–47 行把收到的 datagram 解析为 JSON，弹出 `tag` 后交给匹配的 `Handle`；[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py) 第 10–14 行把 `executors` 逗号串拆成列表、把 `contact` 设为 `udp` 后调用 `handle_heartbeat`，第 16–18 行仅在消息带 `callback` 时向来源 IP 的该 UDP 端口发 `roger`。`contact_websocket.py` 第 17–27 行用 `websockets.serve` 阻塞运行，`stop()` 通过 `stop_future.set_result('')` 结束；`Handler` 没有内置消息格式，`handles` 列表为空（第 34 行），其实际扩展需要另行注册 handler（快照中不存在），因此库内无法确认该接触点可完成一次完整心跳。

**TCP（服务器主动轮询）**：`contact_tcp.py` 第 25–29 行同时启动 `start_server` 与 `operation_loop` 两个 task；`operation_loop` 第 53–66 行每 20 秒调用 `refresh`（向各会话写一个空格，失败即移除会话，第 96–104 行）和 `handle_sessions`。`handle_sessions` 第 68–86 行对每个会话先 `handle_heartbeat(paw=session.paw)` 取指令，逐条调用 `TcpSessionHandler.send`（第 74–78 行），把返回内容包装成 `results` 再调 `handle_heartbeat`（第 79–81 行），最后按 `instruction.sleep` 休眠（第 82 行）。`accept`（第 106–118 行）先读一行 JSON 作为握手 profile（`_handshake` 第 145–147 行），建 `TCPSession` 后调用 `send(new_session.id, agent.paw, timeout=5)`（第 118 行）。`send`（第 120–142 行）的响应解析期望 JSON，包含 `status/pwd/response/agent_reported_time`（第 134–135 行）；`_attempt_connection`（第 149–162 行）以 4096 字节缓冲读取直到短读。该接触点没有心跳响应包，也没有把 `watchdog` 或新的 `sleep` 回传给对端。

**DNS（QNAME 分片与 TXT 下发）**：`contact_dns.py` 第 23–27 行读 `app.contact.dns.socket`，按第一个 `:` 拆分地址与端口后创建 UDP 端点（IPv6 字面量不适用）。`Handler` 的内存字典集中保存 `pending_messages`、`completed_messages`、`pending_instructions`、`pending_payloads`、`pending_payload_names`、`pending_uploads`（第 309–343 行），重启即失。`_get_response_for_dns_request`（第 363–403 行）先校验 QNAME 等于配置域或以 `.` + 配置域结尾，否则记 warning 并回 NXDOMAIN（第 376–381 行）；AAAA 回随机 IPv6（第 382–383 行）；非 A/TXT 的其他类型回空 SUCCESS（第 384–386 行）；A/TXT 进入 `_store_data_chunk`（第 391 行），非法类型/十六进制/整数被 `except ValueError` 捕获并回 NXDOMAIN（第 392–395 行）；A 查询分片未齐时返回末字节为偶数的随机 IPv4，齐套或非 A 查询处理消息并返回末字节为奇数的随机 IPv4 表示“可继续”（第 398–403、584–587、640–646 行）。`_store_data_chunk`（第 620–637 行）按 `labels[0..4]` 取 `message_id`、`message_type`、`chunk_index`、`num_chunks`、`hex_data`，`MessageType` 定义在 `Handler` 第 251–258 行（`be`、`id`、`pr`、`pf`、`pd`、`ur`、`ud`）；同 `message_id` 类型不一致抛 `ValueError`（第 634–636 行），`chunk_index` 越界会抛 `IndexError`，不被第 392 行捕获。`_process_beacon`（第 550–562 行）从完整分片解出 UTF-8 JSON（不是 Base64），调用 `_get_beacon_response`（第 564–577 行）生成与 HTTP 相同字段的响应，Base64 后按 message_id 暂存（第 579–582 行）；取指令必须用 TXT 查询复用同一 message_id（`_process_download_request_via_txt` 第 528–538 行），`_generate_data_chunk_txt_response`（第 540–548 行）每次读最多 254 字节（`max_txt_size - 1`，第 179、541 行），未读完追加 `.`（0x2E），最后一片追加 `,`（0x2C）并删除缓存项（第 248–249、544–545 行）；TXT RDATA 首字节为内容长度（第 601–604 行）。

**FTP（文件形态的心跳）**：`contact_ftp.py` 第 27–40 行读取五个配置键；`check_config`（第 90–100 行）在缺省时写回默认监听 `0.0.0.0`、端口 2222、默认演示账号/口令与 `ftp_dir`（默认常量见第 14–23 行），这会让未配置该接触点的隔离机也监听 2222，部署时必须显式改回环并自设账号口令。`FtpHandler.stor`（第 116–161 行）把上传文件读入内存后交给 `handle_agent_file`（第 163–180 行）：`Alive.txt` 触发心跳并把响应写到 `Response.txt`；`Payload.txt` 取 payload 并写回以 `paw` 命名的文件；`Results.txt` 直接作为结果心跳；其他文件名按 `paw/filename` 存到 exfil 目录（第 178–180、214–218 行）。`create_beacon_response`（第 188–197 行）缺少 HTTP 中的 `executor_change` 分支。

**Gist 与 Slack（外部 SaaS 轮询）**：两个文件的 `api_access` 装饰器（`contact_gist.py` 第 14–20 行、`contact_slack.py` 第 14–20 行）都为每次 API 调用新建 `aiohttp.ClientSession` 并设 `verify_ssl=False`。`gist_operation_loop`（`contact_gist.py` 第 78–83 行）与 `slack_operation_loop`（`contact_slack.py` 第 70–75 行）每轮按 results、beacons、uploads 顺序读取后 `asyncio.sleep(15)`；下行指令分别以 `instructions-<paw>` 为 gist 描述（第 249–250、174–175 行）或以 `instructions-<paw> | <base64>` 写入 Slack 消息（第 256–257、167–168 行），并在发送前用 `_wait_for_paw` 去重（gist 第 226–230、170–175 行；slack 第 209–213、163–168 行）。两者都需要外网和第三方令牌，不能在不联网的隔离靶场完成验收。

## 4. `run_contact`、轮询、下次联系时间与状态流转

### 4.1 `run_contact` 名称核对

对库内 `Caldera/` 与 `Stockpile/` 全目录检索，9 个 `contact_*.py` 及所有已归档 Python 文件中都没有 `run_contact` 函数或字符串；`run_contact` 只出现在本目录的 [代码卡/README.md](../README.md) 第 14 行（R-C2X-05 行）和 [HTTP接触点服务.md](HTTP接触点服务.md) 第 18 行的说明中。固定提交的接触点没有名为 `run_contact` 的统一入口，接触点侧也不是“单函数轮询”结构：

- **请求/数据报驱动**：`contact_http.py`、`contact_html.py`、`contact_udp.py`、`contact_dns.py` 只在收到 HTTP 请求、UDP 数据报时执行一次处理函数，没有 while 循环。
- **服务器侧轮询任务**：`contact_tcp.py` 的 `operation_loop`（第 53–66 行，20 秒）、`contact_gist.py` 的 `gist_operation_loop`（第 78–83 行，15 秒）、`contact_slack.py` 的 `slack_operation_loop`（第 70–75 行，15 秒）；`contact_websocket.py` 由 `websockets.serve` 长驻；`contact_ftp.py` 由 aioftp 事件循环等待连接。
- **agent 侧循环**：库内未归档 Sandcat 子模块（[来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md) 第 27 行记录提交 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`）；[HTTP接触点服务.md](HTTP接触点服务.md) 第 18 行记录其 2026-12-22 在线核对结果：`gocat/core/core.go` 的 `runAgent` 循环调用 `Beacon()`，用响应 `sleep` 设置 `sleepDuration` 后休眠，失败时退回 15 秒；`gocat/contact/api.go` 将 profile 做 Base64 后 POST `/beacon`，结果放在同一请求 profile 副本的 `results` 数组。该部分不计入库内归档证据，库内能核对的是服务器 `/beacon` 与响应字段。

### 4.2 下次联系时间的计算

HTTP、HTML、DNS、FTP 的响应都包含 `sleep`，来源是 `agent.calculate_sleep()`（`contact_http.py` 第 27 行、`contact_html.py` 第 27 行、`contact_dns.py` 第 567 行、`contact_ftp.py` 第 190 行、`contact_gist.py` 第 159 行、`contact_slack.py` 第 155 行）：[c_agent.py](../../Caldera/app/objects/c_agent.py) 第 175–176 行把 `sleep_min/sleep_max` 拼成 `'30/60'` 交给未归档的 `BaseWorld.jitter()`，按 `/` 分割后在下界与上界之间取随机整数秒；默认值来自 [conf/agents.yml](../../Caldera/conf/agents.yml) 第 5–6 行（`sleep_max: 60`、`sleep_min: 30`），新 agent 首次入库存入（`contact_svc.py` 第 79–81 行），`c_agent.py` 第 115 行构造默认值亦为 30/60、`watchdog=0`。这不是 D02 的百分比抖动公式（`interval × (1 ± jitter/100)`），也没有 `jitter` 响应字段；单次观察到的间隔在 30–60 秒间随机，加上指令执行耗时。`watchdog`（响应字段，默认 0）按官方文档表示失联多少秒后自终止，0 为不限制；服务端 `c_agent.py` 第 94–102 行用 `sleep_max + untrusted_timer` 计算 agent 是否标记为 dead，`untrusted_timer` 默认 90（`agents.yml` 第 7 行）。

指令内的 `sleep` 是另一回事：`planning_svc.py` 第 358 行用 `self.jitter(operation.jitter)` 生成 `link.jitter`，`operation.jitter` 默认 `'2/8'`（`c_operation.py` 第 134、147 行），`contact_svc.py` 第 191 行把它写入 `Instruction(sleep=link.jitter, ...)`，表示该条指令执行后的暂停秒数，不是心跳间隔。TCP 接触点由服务器主动推送，不使用心跳响应中的 `sleep`，而是在每条指令后 `await asyncio.sleep(instruction.sleep)`（`contact_tcp.py` 第 82 行）。

### 4.3 一次心跳与状态流转

1. **首次心跳**：`contact_svc.handle_heartbeat`（第 57–93 行）取出 `results`，清洗旧 `paw`（只保留 `\w`、`.`、`-`，第 60–62、106–112 行）。未找到已有 agent 时，用配置中的 `sleep_min/sleep_max/watchdog` 加 profile 构造新 agent（第 78–83 行），`c_agent.py` 第 121 行在无 `paw` 时生成 6 位小写字母；`_add_agent_to_operation` 把 agent 加入未结束且同组的 operation（第 84 行、`contact_svc.py` 第 200–212 行）；`agent.bootstrap()` 按 `agents.yml` 的 `bootstrap_abilities` 生成首批 link（第 87 行、`c_agent.py` 第 268–273 行）；`deadman_enabled` 为真时再生成 deadman link（第 88–91 行）；最后触发 `agent/added` 事件并返回 `_get_instructions(agent)`（第 92–93 行）。
2. **已有 agent 心跳**：`heartbeat_modification` 更新 `last_seen` 等字段（`contact_svc.py` 第 64 行、`c_agent.py` 第 210 行起），逐条调用 `_save(Result(**result))`（第 66–69 行），再用 `find_op_with_link` 查所属 operation 并触发 `link/completed` 事件（第 70–74 行）。本次带 `results` 时直接返回空指令列表（第 75–76 行）；不带结果时才调用 `_get_instructions`（第 77 行）。
3. **结果写回**：`_save`（第 114–132 行）按 `result.id` 找到 link，写入 `pid`、`finish`（当前 UTC 时间）、`status=int(result.status)` 和可选 `agent_reported_time`（第 117–123 行）；有 `output` 或 `stderr` 时标记 `link.output=True`，按 ability hook 后处理（第 126、156–159 行），把 `stdout/stderr/exit_code` 组装为 JSON 再 Base64 写入结果文件（第 127–132 行）。写入路径由未归档的 `file_svc.write_result_file` 决定。
4. **取指令与标记领取**：`_get_instructions`（第 175–183 行）从所有 `finish=None` 的 operation 中筛选 `c.paw == agent.paw`、`not c.collect` 且 `c.status == EXECUTE(-3)` 的 link，再合并 `agent.links` 中未领取的 link（bootstrap/deadman）。`_convert_link_to_instruction`（第 185–198 行）把 `link.collect` 置为当前 UTC 时间并构造 `Instruction`（`id=link.unique`、`sleep=link.jitter`、`command`、`executor`、`timeout`、`payloads`、`uploads`、`deadman`、`delete_payload`）。下发即写 `collect`，没有租约字段、过期时间或超时重投；若 agent 收到指令后失联，link 保持已领取状态。
5. **link 状态**：[c_link.py](../../Caldera/app/objects/secondclass/c_link.py) 第 120–128 行定义 `HIGH_VIZ=-5`、`UNTRUSTED=-4`、`EXECUTE=-3`、`DISCARD=-2`、`PAUSE=-1`、`SUCCESS=0`、`ERROR=1`、`TIMEOUT=124`；`Link.__init__` 默认 `status=-3`（第 162 行），`is_finished` 以 `DISCARD/SUCCESS/ERROR/TIMEOUT` 为结束（第 224–226 行）。状态变更会由 setter（第 141–160 行）发出 `status_changed` 事件（第 101、235–244 行）。规划侧的结束条件见 [atomic.py](../../Caldera/app/planners/atomic.py) 第 24–29 行：有 link 时等待完成，无 link 时把 `next_bucket` 置 `None`；[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 73–75 行记录了同一机制。停止服务器不会向 agent 下发退出指令：心跳响应只有 `paw/sleep/watchdog/instructions/new_contact/executor_change`，没有“自杀/卸载”字段，清理见第 8 节。

与 Sliver/Caldera 与自研 D03/D04 的差异已由 [协议与帧格式约定](../协议与帧格式约定.md) 第 288–293 行和 [HTTP接触点服务.md](HTTP接触点服务.md) 第 22–33 行整理：Caldera HTTP 是单层 Base64 JSON、没有 `v/type/sid/tid/seq/total/enc/ts` 信封与长度前缀；DNS 是 QNAME 标签 + TXT 分片，不是 D03/D04 的 Base64url 字符表与 `seq/total`；`/beacon` 不能直接当成 D04 的 `/register`、`/poll`、`/result`，如需接入自研编排须在代理或服务端另做协议适配。

## 5. 配置键来源与逐项说明

### 5.1 `conf/default.yml`

`conf/default.yml` 共 65 行，是 Caldera 的默认配置模板；官方 Server Configuration 说明实际运行时使用 `conf/local.yml`（首次启动生成），`--insecure` 才改用 `conf/default.yml`，且配置文件须在停服时修改，运行中的修改会被覆盖。下表列出库内该文件全部键及读取位置（未归档的 `server.py` 等服务不臆测实现，标为“服务层读取”）。

| 配置键（行号） | 含义、读取位置与固定提交默认 | 隔离靶场处理 |
| --- | --- | --- |
| `ability_refresh`（L1） | ability YAML 重新扫描周期（秒），默认 60；服务层读取 | 保留 60 |
| `client_max_size_mb`（L2）、`api_upload_max_size_mb`（L3） | 客户端请求体/API 上传大小上限（MB），默认 25；服务层读取，contact 文件未引用 | 保留默认，按需下调 |
| `api_key_blue`（L4）、`api_key_red`（L5） | 蓝/红 API key，演示默认值为上游公开值；`/api/rest` 以 `KEY` 头使用，服务层读取 | 改为本地随机值，不写入仓库、日志或截图 |
| `app.contact.dns.domain`（L6） | DNS 隧道域名，`contact_dns.py` 第 19 行读取；上游默认是占位域，实际改为自有测试域 | 设为 `<DOMAIN>`（如 `lab.test`） |
| `app.contact.dns.socket`（L7） | DNS 监听地址与端口，`contact_dns.py` 第 25–26 行读取并按第一个 `:` 拆分；上游默认 `0.0.0.0:8853` | 改为 `127.0.0.1:8853`，非 root 使用高端口 |
| `app.contact.ftp.host`（L8）、`ftp.port`（L9） | FTP 监听地址/端口，`contact_ftp.py` 第 34–35 行读取；上游默认 `0.0.0.0`/`2222` | 改为 `127.0.0.1`；不用时用防火墙限制 |
| `app.contact.ftp.pword`（L10）、`ftp.user`（L12） | FTP 账号与口令，`contact_ftp.py` 第 38–39 行读取；上游为演示默认值 | 改为本机随机 `<USER>`/`<PASS>`，不复述默认值 |
| `app.contact.ftp.server.dir`（L11） | 相对工作目录的 FTP 根目录，`contact_ftp.py` 第 36–37 行读取，默认 `ftp_dir` | 保留在临时工作目录，便于清理 |
| `app.contact.gist`（L13） | GitHub Gist token；`contact_gist.py` 第 63 行读取，空或格式不符时不启动 | 留空 `""`，隔离环境不启用 |
| `app.contact.html`（L14） | HTML 接触点路由，`contact_html.py` 第 17 行读取，默认 `/weather` | 保留或改为专用路径 |
| `app.contact.http`（L15） | 对外通告的 HTTP 接触点 URL，供部署与 ability 变量使用（如 Ragdoll YAML 第 12 行 `#{app.contact.http}`）；`contact_http.py` 不直接读取 | 改为 `http://127.0.0.1:8888` |
| `app.contact.slack.api_key`（L16）、`bot_id`（L17）、`channel_id`（L18） | Slack 令牌、机器人 id、频道 id；`contact_slack.py` 第 64–66、78 行读取，API key 不匹配正则则不启动 | 填不匹配格式的占位字符串（如 `DISABLED`），不启用 |
| `app.contact.tcp`（L19） | TCP 监听，`contact_tcp.py` 第 27–28 行读取；上游默认 `0.0.0.0:7010` | 改为 `127.0.0.1:7010` |
| `app.contact.tunnel.ssh.host_key_file`（L20）、`host_key_passphrase`（L21）、`socket`（L22）、`user_name`（L23）、`user_password`（L24） | SSH 隧道（非 `contact_*.py`，读取见 [tunnel_ssh.py](../../Caldera/app/contacts/tunnels/tunnel_ssh.py) 第 14–24 行）；找不到私钥文件时会生成临时 RSA 密钥（第 26–27 行）；上游默认监听 `0.0.0.0:8022` | 改回环；私钥/口令用本地临时值，清理时删除；不用时不开放 8022 |
| `app.contact.udp`（L25） | UDP 监听，`contact_udp.py` 第 20–21 行读取；上游默认 `0.0.0.0:7011` | 改为 `127.0.0.1:7011` |
| `app.contact.websocket`（L26） | WebSocket 监听，`contact_websocket.py` 第 18 行读取；上游默认 `0.0.0.0:7012` | 改为 `127.0.0.1:7012` |
| `auth.login.handler.module`（L27） | 登录处理器，默认 `default`；服务层读取 | 保留默认 |
| `crypt_salt`（L28）、`encryption_key`（L29） | 文件加密盐与密钥，注释说明用于文件加密；服务层/未归档 BaseWorld 读取，contact 文件未引用 | 改为本地随机值，不使用上游演示值 |
| `session_expiration_days`（L30） | 会话过期天数，默认 7；服务层读取 | 保留 |
| `exfil_dir`（L31） | `/file/upload` 与接触点上传落盘目录，上游默认 `/tmp/caldera`；`c_operation.py` 第 373 行以 `reports_dir` 建事件日志子目录，`contact_ftp`/`gist`/`slack` 通过未归档 `file_svc` 写入 | 改为一次性临时目录，清理时整目录删除 |
| `host`（L32）、`port`（L45） | 服务端监听地址/端口，上游默认 `0.0.0.0:8888`；服务层读取 | 改为 `127.0.0.1:8888` |
| `objects.planners.default`（L33） | 默认 planner，值为 `atomic`；服务层读取 | 保留 `atomic` |
| `plugins`（L34–44） | 加载的插件列表：access、atomic、compass、debrief、fieldmanual、manx、response、sandcat、stockpile、training；插件加载器未归档 | 隔离验收只保留 `sandcat`、`stockpile`，其余移除以减少监听与外部依赖 |
| `reachable_host_traits`（L46–48） | 可达主机特征，值为 `remote.host.fqdn`、`remote.host.ip`；服务层读取 | 保留 |
| `reports_dir`（L49） | 报告/事件日志目录，上游默认 `/tmp`；`c_operation.py` 第 373 行读取 | 改为一次性临时目录，清理时删除 |
| `requirements`（L50–59） | 启动时的环境检查：Go 1.19、Python 3.11.0（`sys.version` 模块属性）；与 README 第 61–64 行“Python 3.11+、推荐 Go 1.24+”并存，Go 仅动态编译 agent 时需要 | 用 Python 3.11+ 虚拟环境满足 |
| `users`（L60–65） | 登录网页/界面的红蓝账号映射，上游为演示账号与口令 | 改为自设 `<USER>`/`<PASS>`，不沿用演示值 |

### 5.2 `conf/agents.yml`、`conf/payloads.yml` 与 Stockpile 配置

| 文件与行号 | 键与作用 | 读取位置 | 隔离靶场处理 |
| --- | --- | --- | --- |
| [agents.yml](../../Caldera/conf/agents.yml) L1–2 | `bootstrap_abilities`：默认一个 ability id，对应 Stockpile [defense-evasion/43b3754c…yml](../../Stockpile/data/abilities/defense-evasion/43b3754c-def4-4699-a673-1d85648fda6a.yml) 第 3–9 行的 `Avoid logs`（T1070.003，清空 shell 历史）；新 agent 首次心跳时执行（`c_agent.py` 第 268–273 行） | `contact_svc.py` 第 87 行 → `c_agent.bootstrap` | 置为空列表 `[]`，避免验收时自动执行能力 |
| `agents.yml` L3–4 | `implant_name`、`architecture`；部署/编译 agent 时的默认名与架构 | 服务层/部署流程，已归档 contact 文件未读取 | 按需保留，不影响接触点验收 |
| `agents.yml` L5–8 | `sleep_max: 60`、`sleep_min: 30`、`untrusted_timer: 90`、`watchdog: 0`；新 agent 默认休眠区间、失联多久标记 dead、失联多少秒自终止 | `sleep_min/sleep_max/watchdog` 由 `contact_svc.py` 第 79–81 行读取；`untrusted_timer` 由 `c_agent.py` 第 94 行读取；`watchdog` 随响应下发（`contact_http.py` 第 28 行等） | 保留 30/60、90、0；不要在验收中打开 watchdog |
| `agents.yml` L9–12 | `deployments`：三个部署项 id（含 Sandcat、Manx、Ragdoll 注释）；库内只有 Ragdoll 的 `0ab383be…` 能对应到 Stockpile ability，另两个 id 仅在 `agents.yml` 中出现 | 服务层/部署插件（未归档） | 不验证部署插件；保留或裁剪不影响接触点 |
| [payloads.yml](../../Caldera/conf/payloads.yml) L1–3 | `special_payloads`、`standard_payloads`、`extensions` 均为空映射；插件 payload 通过各自 `data/payloads` 注册 | 服务层/插件加载器（未归档） | 不修改 |
| [Stockpile/conf/default.yml](../../Stockpile/conf/default.yml) L1–2 | 仅有 `gist_api_key: {}`，为空映射 | Stockpile 插件服务层（未归档） | 不填任何 token |
| Stockpile 数据目录 | `data/abilities/` 11 个战术目录共 209 个 YAML；`data/adversaries/` 18 个 + `packs/` 9 个；`data/planners/` 5 个；`data/sources/` 3 个；`data/payloads/` 1 个描述 YAML | Stockpile README 第 5–12 行说明组件来自 `plugins/stockpile/data/*`；具体加载器未归档 | 使用上游完整插件目录，不把库内不完整副本直接挂载为插件 |

## 6. 本地隔离部署步骤

以下步骤只在独立测试虚拟机或隔离网段执行，主机只监听回环或主机防火墙允许的靶场地址；命令按固定提交 README 第 69–121 行与官方文档整理，未在编写环境执行。

### 6.1 取得固定版本与依赖

库内快照不能直接启动，先取得完整仓库并核对插件提交（[.gitmodules](../../Caldera/.gitmodules) 第 1–6 行声明 `plugins/sandcat`、`plugins/stockpile` 子模块；来源说明第 27 行记录 `plugins/stockpile` 锁定到 `996ec41…`）：

```bash
# 仅在隔离虚拟机的工作目录执行；以下为文档核对步骤
git clone https://github.com/apache/caldera.git --recursive caldera-lab
cd caldera-lab
git checkout c6de8f6ae31e4913e7fe7903cf04e6923bb0296b
git submodule update --init --recursive
git -C plugins/stockpile rev-parse HEAD
# 期望输出：996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc（与库内 Stockpile 固定提交一致）
```

Python 版本按固定提交要求 3.11+（`README.md` 第 61–62 行；`conf/default.yml` 第 55–59 行写 3.11.0）。官方 Installing Caldera 页面当前仍写 Python 3.8+（见第 9 节），与固定提交 README 及默认配置不一致；以固定提交要求的 3.11+ 为准。Linux/macOS 上建虚拟环境并安装依赖（`README.md` 第 69–121 行）：

```bash
python3 --version                    # 期望 Python 3.11.x 或更高
python3 -m venv .calderavenv
. .calderavenv/bin/activate
pip3 install -r requirements.txt
# 只在保留 debrief 插件时安装（默认启用但需要额外依赖）：
# pip3 install -r plugins/debrief/requirements.txt
# Stockpile 的 requirements.txt 固定 donut-shellcode/networkx/numpy/matplotlib；
# 仅当启用需要这些库的功能时安装，并确认目标架构支持（ARM 不支持 donut-shellcode）：
# pip3 install -r plugins/stockpile/requirements.txt
```

离线靶场可按官方 Offline Installation 页的做法，在有网的同平台/Python 版本机器上 `pip3 download -r requirements.txt --dest python_deps`，复制后使用 `pip3 install --no-index --find-links python_deps -r requirements.txt`。`--build` 首次需要 NodeJS v16+ 构建前端（`README.md` 第 65、124 行）；不构建前端时仅影响 Web UI，不影响 `/beacon` 路由，但快照未含 `server.py`，该点未在本库验证。

### 6.2 生成本地配置并限制监听

首次启动会生成 `conf/local.yml`（官方 Server Configuration），服务停止后再编辑。不要使用 `--insecure`：该参数让服务读取 `conf/default.yml`，其中监听 `0.0.0.0` 且带有上游演示口令/API key。仅在隔离机保留以下与接触点相关的键，其余保留生成值并改为本地随机值：

```yaml
# conf/local.yml（仅隔离机，不入库；值为占位与回环示例）
host: 127.0.0.1
port: 8888
plugins:
  - sandcat
  - stockpile
objects.planners.default: atomic
ability_refresh: 60
exfil_dir: /tmp/caldera-lab/exfil
reports_dir: /tmp/caldera-lab/reports
app.contact.http: http://127.0.0.1:8888
app.contact.html: /weather
app.contact.tcp: 127.0.0.1:7010
app.contact.udp: 127.0.0.1:7011
app.contact.websocket: 127.0.0.1:7012
app.contact.dns.domain: lab.test
app.contact.dns.socket: 127.0.0.1:8853
app.contact.ftp.host: 127.0.0.1
app.contact.ftp.port: 2222
app.contact.ftp.server.dir: ftp_dir
app.contact.ftp.user: <USER>
app.contact.ftp.pword: <PASS>
app.contact.gist: ""
app.contact.slack.api_key: "DISABLED"
app.contact.slack.bot_id: ""
app.contact.slack.channel_id: ""
app.contact.tunnel.ssh.socket: 127.0.0.1:8022
app.contact.tunnel.ssh.host_key_file: REPLACE_WITH_LOCAL_KEY_FILE
app.contact.tunnel.ssh.host_key_passphrase: REPLACE_WITH_LOCAL_PASSPHRASE
app.contact.tunnel.ssh.user_name: <USER>
app.contact.tunnel.ssh.user_password: <PASS>
crypt_salt: REPLACE_WITH_LOCAL_RANDOM
encryption_key: REPLACE_WITH_LOCAL_RANDOM
api_key_red: REPLACE_WITH_LOCAL_RANDOM
api_key_blue: REPLACE_WITH_LOCAL_RANDOM
```

`REPLACE_WITH_LOCAL_*` 是文字占位，需在本地用随机值替换；`users` 中的红蓝账号和口令也改为自设 `<USER>`/`<PASS>`（首次生成的 `conf/local.yml` 已含这些键）。说明：

- `app.contact.http` 只是对外通告 URL；实际 HTTP 监听由服务层 `host`/`port` 决定（`contact_http.py` 第 18 行只注册路由）。`address` 设为 `127.0.0.1` 时只有本机能访问 `/beacon`；若 agent 在另一台隔离虚拟机，需改为该隔离网卡地址并用防火墙限定来源，不能回到 `0.0.0.0` 暴露到办公网。
- `app.contact.gist: ""` 使 `contact_gist.start` 记录未提供 token 并跳过启动（第 62–72 行）；Slack 的 `DISABLED` 不匹配正则 `xoxb-...`（第 78 行），不会启动轮询任务。两处都不填真实令牌。
- FTP 的 `check_config` 会在缺失时写入 `0.0.0.0` 和默认演示账号/口令（第 90–100 行），所以必须显式写 `127.0.0.1` 与自设 `<USER>`/`<PASS>`；FTP 无 TLS 且始终创建只读匿名 `/anon` 账户（第 73–84 行），验收后即停止并限制端口。
- SSH 隧道不是 `contact_*.py`；如果服务加载了隧道且未提供 `host_key_file`，`tunnel_ssh.py` 会生成临时 RSA 密钥并监听（第 20–30 行）。不使用时不开放 8022，或在主机防火墙屏蔽；私钥与口令只放本地临时目录并在清理时删除。
- 加密与自签：库内 9 个 contact 文件均无 TLS 配置，HTTP/HTML/TCP/UDP/FTP 在接触点层为明文；`encryption_key`/`crypt_salt` 只用于文件加密且读取代码未归档。若靶场需要 HTTPS/WSS，只能按官方文档另用 SSL 插件或反向代理终止 TLS，使用自签测试证书（不提交证书与私钥、不在文档写真实域名）；该插件与证书配置不在库内、本文未验证。仅在回环 `127.0.0.1` 上做协议验收时可暂用明文 HTTP，但不得扩展到不可信网段。

### 6.3 Docker 方案（可选）

库内 [docker-compose.yml](../../Caldera/docker-compose.yml) 第 1–25 行定义了 `caldera` 服务：本地 `Dockerfile` 构建（`VARIANT: full`）、挂载 `./:/usr/src/app`、命令 `--log DEBUG`，并映射 8888、8443、7010、7011/udp、7012、8853、8022、2222（第 14–21 行）。其中 `"8853:8853"` 未标 `/udp`（第 19 行），DNS 使用 UDP 端口时该映射不会转发 UDP；另外默认映射暴露全部端口且没有绑定回环。隔离环境应从固定提交本地构建（不使用标签会漂移的预构建镜像），并把端口限定为回环，例如仅暴露 HTTP 与 DNS 时使用 `-p 127.0.0.1:8888:8888 -p 127.0.0.1:8853:8853/udp`，或修改 compose 的映射并确保 `conf/local.yml` 中的监听地址与容器内地址一致。`Dockerfile` 未归档，构建参数与离线镜像变体按上游 README 第 130–190 行核对；本次未构建镜像。停止容器用 `docker stop caldera` 或 `docker compose down`（不要随手加 `-v` 删除卷）。

### 6.4 `conf/agents.yml` 与 Stockpile 能力/对手加载

停服后编辑 `conf/agents.yml`：将 `bootstrap_abilities` 改为 `[]`（否则首个新 agent 心跳会执行第 5.2 节所述 `Avoid logs` 能力），保留 `sleep_min: 30`、`sleep_max: 60`、`untrusted_timer: 90`、`watchdog: 0`；`implant_name`/`architecture` 与 `deployments` 按验收目标保留或裁剪。`conf/agents.yml` 随 Caldera 仓库存在，不属于 Stockpile 插件；官方 Basic Usage 说明这些值对应新建 agent 的休眠、守护与引导能力。

Stockpile 作为 `plugins/stockpile` 启用后，能力从 `plugins/stockpile/data/abilities/<tactic>/*.yml` 加载、adversary 从 `plugins/stockpile/data/adversaries` 加载（[Stockpile README](../../Stockpile/README.md) 第 5–12 行）；`ability_refresh: 60` 表示磁盘能力 YAML 的刷新周期（官方 Basic Usage 说明）。固定提交有 209 个 ability（11 个战术目录）、18 个 adversary 与 9 个 `packs/` 文件、5 个 planner、3 个 source、1 个 payload 描述 YAML。加载验证只读进行：启动后通过只读界面/API 查看 ability 与 adversary 列表数量是否与上述一致；若前端不可用，可在停服状态核对 `plugins/stockpile/data` 目录文件数，不要为了“验证加载”而运行任何能力。新增测试能力时，照第 7 节字段放入上述目录并重启或等待刷新；示例只引用库内 YAML，不在本文写可执行命令。

### 6.5 启动与验收观察

```bash
# 首次可按 README 构建 UI 后退出；生成的 conf/local.yml 按 6.2 修改
python3 server.py --build
# 修改 conf/local.yml 后以前台 DEBUG 日志启动（不要加 --insecure）
python3 server.py --log DEBUG
```

验收按以下顺序观察，全部为只读或本机回环测试：

1. **监听与进程**：另一终端执行 `ss -lntup | grep -E ':(8888|7010|7011|7012|8022|2222|8853)\b'`，确认监听地址为 `127.0.0.1`（或隔离网卡地址）而非 `0.0.0.0`；只出现配置启用的端口。`contact_ftp`/`contact_slack` 等未禁用时会各自建监听或外部连接，发现多余端口先停服改配置。
2. **启动日志**：前台 `--log DEBUG` 输出 Python `logging` 文本行（不是 D02 的 JSON Lines）；确认没有 `contact_gist`/`contact_slack` 启动日志、没有端口绑定错误。`contact_websocket` 第 13 行把日志级别设为 100，连接错误不会在常规日志出现。
3. **本地 HTTP 心跳（不执行能力）**：在 `bootstrap_abilities: []` 且没有运行中 operation 时，向回环 `/beacon` 发送一个不含任务的 profile，只验证注册与响应字段。该请求只生成一个本地测试 agent，不应收到任何指令：
   ```bash
   printf '%s' '{"platform":"linux","executors":["sh"],"host":"lab-agent","username":"labuser","architecture":"amd64","server":"http://127.0.0.1:8888"}' | base64 -w0 > /tmp/caldera-lab-beacon.txt
   curl -sS -X POST --data-binary @/tmp/caldera-lab-beacon.txt http://127.0.0.1:8888/beacon | base64 -d
   ```
   预期解码后是 JSON：`paw` 为 6 位小写字母，`sleep` 为 30–60 的整数，`watchdog` 为 0，`instructions` 为字符串形式的空数组 `"[]"`（或 `"[\"...\"]"` 形式；无排队 link 时应为空）。服务端日志应出现 `First time http beacon from <paw>`；用同一 `paw` 再发一次应出现 `Incoming http beacon from <paw>`（`contact_svc.py` 第 65、85 行）。若响应不是 Base64 JSON，检查客户端是否用了 `base64 -w0`（带换行的 Base64 在部分实现中会触发 `Malformed beacon` 日志，第 38 行）。
4. **队列与 link 状态**：没有运行 operation 时不应生成 link；只读查看界面 Agents/Operations 或服务端数据库/日志中的 agent、operation 与 link 记录。若后续在授权的独立演练中运行 operation，按第 4.3 节核对 link 的 `status`（`-3` 待执行 → `0/1/124`）与 `collect`/`finish` 时间戳；Caldera 不提供租约超时重投，link 长期停在 `collect` 已写入但无 `finish` 表示指令可能未被 agent 执行。
5. **其他接触点**：UDP/TCP/DNS/FTP/HTML 的验收必须在无敏感数据的隔离机进行，且不要启动真实 agent 或执行能力；可用官方文档描述的“如何构建 agent”字段构造最小测试报文，只检查服务端日志与状态。DNS 测试需把 `<DOMAIN>` 的查询指向本机 8853/UDP 或隔离 DNS 转发器，不得使用真实域名与公网解析。Gist/Slack 需要外网和第三方账号，隔离靶场不验收。

## 7. 与 Stockpile YAML 的字段对应

### 7.1 Ability YAML

固定提交 209 个 ability 中，190 个使用 `platforms` 映射，19 个使用旧式 `executors` 列表；190 个使用 `technique: {attack_id, name}`，19 个旧式文件使用 `technique_id`/`technique_name`。实际文件字段与 Caldera 对象字段对应如下（对象 schema 见 [c_ability.py](../../Caldera/app/objects/c_ability.py) 第 14–46 行）：

| YAML 字段（库内实际出现） | Caldera 对象 / schema 对应 | 说明与示例 |
| --- | --- | --- |
| `id` | `ability_id`（`fix_id` 第 36–40 行把 `id` 改为 `ability_id`） | UUID；adversary 的 `atomic_ordering` 与 `agents.yml` 的 `bootstrap_abilities` 用该值引用 |
| `name`、`description` | `Ability.name`、`Ability.description`（schema 第 23–24 行） | 展示与日志用 |
| `tactic` | `Ability.tactic`（第 20、69 行，构造时转小写） | 11 个战术目录名与 YAML `tactic` 对应：collection、command-and-control、credential-access、defense-evasion、discovery、execution、exfiltration、impact、lateral-movement、persistence、privilege-escalation |
| `technique: {attack_id, name}` | `technique_id`、`technique_name`（schema 第 21–22、42–46 行；`technique` 的展开依赖未归档加载器） | 示例 [Ragdoll](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml) 第 5–7 行：`attack_id: T1071.001`；[Enumerate VMs](../../Stockpile/data/abilities/discovery/0093c0e0-68b6-4cab-b0d4-2b40b3c78f71.yml) 第 7–9 行：`attack_id: T1673` |
| 旧式 `technique_name`、`technique_id` | 同 `technique_name`/`technique_id`（第 21–22 行） | 示例 [Hide Agent Executable](../../Stockpile/data/abilities/defense-evasion/0d2f63ff-6b77-46b3-83e5-080e445fa651.yml) 第 2–3 行 |
| `platforms.<linux\|windows\|darwin>.<executor>` | 每个平台/执行器组合对应一个 `Executor`，经 `Ability.add_executors` 建 `_executor_map`（第 75–76、155–169 行）；`find_executors` 按 agent 的 executor 顺序匹配（第 128–153 行） | 实际 executor 名有 `sh`、`psh`、`cmd`，少量 `pwsh`、`osa`、`native`、`shellcode_amd64`；示例 [Advanced File Search and Stager](../../Stockpile/data/abilities/collection/10fad81e-3f68-47be-83b6-fbee7711c6a9.yml) 第 15–50 行同时有 windows/psh 与 linux/sh |
| 执行器下的 `command` | `executor.command`（生成 link 时要求非空，`planning_svc.py` 第 355 行） | 命令中可出现 `#{trait}` 变量与 `#{app.contact.http}` 等全局变量；`c_agent.py` 第 254–266 行只替换部分保留变量，其余由未归档的变量替换逻辑处理；`planning_svc.py` 第 356 行用 `self.encode_string(executor.test)` 写入 link.command |
| 执行器下的 `cleanup` | 清理命令，供 operation 结束生成 cleanup link（`planning_svc.py` 第 362–391 行） | 示例 Ragdoll 第 16–17、25–26 行（`pkill` 只结束进程，不删除下载的脚本）；`contact_svc.py` 第 188–189 行对 cleanup link 不下发 payloads/uploads |
| 执行器下的 `payloads`、`uploads` | `executor.payloads`、`executor.uploads`（`contact_svc.py` 第 188–196 行随指令下发；cleanup link 为空） | 本库 ability YAML 中 `payloads` 出现 48 处、未统计到 `uploads` 键；示例见 Advanced File Search 第 25–26、44–45 行 |
| 执行器下的 `timeout` | `executor.timeout`（`contact_svc.py` 第 194 行） | 秒；示例第 24、43 行 `timeout: 300` |
| 执行器下的 `parsers` | 以解析器模块名为键的映射，条目含 `source`（必填）、`edge`、`target`、`custom_parser_vals` 等 | 示例 [Enumerate VMs](../../Stockpile/data/abilities/discovery/0093c0e0-68b6-4cab-b0d4-2b40b3c78f71.yml) 第 15–17 行 `source: hypervisor.vm.name`；Advanced File Search 第 33–35、48–50 行 `source: host.dir.staged`；解析器实现 `app/parsers/` 未归档 |
| `requirements` | `Ability.requirements`（schema 第 26 行；示例 [paw_provenance 需求](../../Stockpile/data/abilities/collection/1f7ff232-ebf8-42bf-a3c4-657855794cfe.yml) 第 15–17 行） | 需求模块在 `Stockpile/app/requirements/`；能力是否可执行受 requirement 与 `Agent.capabilities`（`c_agent.py` 第 178–189 行）共同约束 |
| `privilege`、`repeatable`、`singleton`、`delete_payload` | `Ability.privilege`、`repeatable`、`singleton`、`delete_payload`（schema 第 27–34 行；`delete_payload` 默认 true，第 66、89 行；`repeatable` 可被 adversary 检查，`c_adversary.py` 第 110–111 行） | 与权限过滤、重复执行、payload 清理有关，不改变接触点协议 |
| `buckets`、`additional_info`、`access`、`plugin` | 同名 schema 字段（第 29–33 行） | `buckets` 供 buckets planner；`plugin` 标记来源插件；`access` 控制红蓝可见性 |
| 旧式 `executors` 列表 | 每项含 `name`、`platform`、`command`、`timeout`、`parsers`、`payloads`、`uploads`、`cleanup` 等（schema 第 25 行与 `ExecutorSchema` 未归档） | 示例 Hide Agent Executable 第 6–19 行；加载器兼容旧式结构 |

`Executor` 与 `data_svc` 加载器不在库内，`technique` 嵌套字段到 `technique_id` 的展开、`#{...}` 变量替换与 `executor.test` 的计算路径未在库内核到实现；表中只写 YAML 实际字段与已归档对象/服务的直接引用。

### 7.2 Adversary、source、planner 与 payload 描述

| YAML 类型与字段 | 对应对象/加载位置 | 库内示例与要点 |
| --- | --- | --- |
| Adversary：`id`、`name`、`description`、`atomic_ordering`、`objective`、`tags`、旧式 `phases` | `AdversarySchema`（[c_adversary.py](../../Caldera/app/objects/c_adversary.py) 第 12–51 行）；`id`→`adversary_id`（第 26–30 行）；`phases` 展平为 `atomic_ordering`（第 32–42 行）；无 `objective` 用默认值（第 9、68 行） | [Advanced Thief via DropBox](../../Stockpile/data/adversaries/01c96671-afd3-47d4-8d31-8c116cc0221a.yml) 第 3–8 行：`atomic_ordering` 是三个 ability UUID；`verify`（第 87–99 行）对缺失 ability/objective 只记 warning 并回退默认 objective |
| Adversary `packs/` | 与普通 adversary 同构（`id/name/description/atomic_ordering`） | 9 个 pack 文件如 [Windows Worm #1](../../Stockpile/data/adversaries/packs/0b5636cf-f019-4ec9-aa7c-6e4f55505374.yml) 第 3–17 行；固定提交的文件里没有 `packs` 字段，`atomic_ordering` 项均注释为 ability 名 |
| Planner：`id`、`name`、`description`、`module`、`params`、`stopping_conditions` | `PlannerSchema`（[c_planner.py](../../Caldera/app/objects/c_planner.py) 第 10–16、41–49 行）；`stopping_conditions` 在 `_set_stopping_conditions` 转为 Fact（第 71–73 行） | 5 个 Stockpile planner YAML 的 `id` 值末尾带 `.yml`（固定提交原样，如 [look ahead](../../Stockpile/data/planners/254c7035-de7d-4d76-a888-2c09ba594eca.yml) 第 3 行）；`module` 指向 `plugins.stockpile.app.planners.*`（第 11 行）；`objects.planners.default: atomic` 使用 Caldera 核心 [atomic.py](../../Caldera/app/planners/atomic.py) |
| Source：`id`、`name`、`facts`、`adjustments`、`rules`、`relationships` | `SourceSchema`（[c_source.py](../../Caldera/app/objects/c_source.py) 第 28–36、39–53 行）；事实以 `trait`/`value` 列表给出 | 示例 [Exfil Operation](../../Stockpile/data/sources/2ccb822c-088a-4664-8976-91be8879bc1d.yml) 第 3–101 行（大量注释掉的占位 token/路径，属上游演示值，不复用）；[basic](../../Stockpile/data/sources/ed32b9c3-9593-4c33-b0db-e2007315096b.yml) 第 1–32 行含 facts/adjustments/rules |
| Payload 描述：`id`、`name`、`standard_payloads`、`special_payloads`、`extensions` | 插件加载器读取（未归档）；`special_payloads` 条目的 `service/function` 对应 `stockpile_svc.py` 的 `dynamically_compile`（第 22–28 行） | [70632d81…yml](../../Stockpile/data/payloads/70632d81-bb39-40dd-bfba-cfd1f8196eb6.yml) 第 1–85 行只描述文件名、id 与扩展，不含二进制；对应可执行载荷文件不在库内 |

## 8. 观测日志字段、检测点与误报

### 8.1 可观测日志与字段

| 观测面 | 位置与字段 | 采集前提与限制 |
| --- | --- | --- |
| Caldera 应用日志（stdout/容器日志） | Python `logging` 文本行；`contact_http` 记录接触点切换/executor 变更 DEBUG 与 `Malformed beacon: ...` ERROR（[contact_http.py](../../Caldera/app/contacts/contact_http.py) 第 32、35、38 行）；`contact_svc` 记录 `Incoming <contact> beacon from <paw>`、`Received result for link <id> from agent <paw> via contact <contact>`、`First time <contact> beacon from <paw>`、deadman DEBUG（[contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 65、67–68、85、89–90 行）；`contact_dns_handler` 对域外 QNAME、非法消息类型/记录类型、空 beacon、取不到 payload 等记 WARNING（`contact_dns.py` 第 378–380、385、394、509、514、521、531–537、561 行）；`contact_tcp` 记录 `TCP instruction: <id>` 与握手/取消 DEBUG（第 45–50、60–65、73、103、107、111、151 行） | 需 `--log DEBUG` 才看到 DEBUG 行；行内没有统一 JSON 字段、没有操作者身份，`contact_websocket` 第 13 行把日志级别设为 100；日志随终端/容器生命周期，需在启动时重定向到隔离临时文件或集中采集 |
| 内存 `ContactService.report` | `contact_svc.py` 第 16–24、33 行：按接触点键记录 `paw`、解码后的指令命令与 UTC 时间 | 只在进程内存，重启即失；适合在 UI 调试，不适合事后取证（[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 44 行） |
| HTTP 入口与访问日志 | 植入体入口 `POST /beacon`（`contact_http.py` 第 18 行）；HTML 路由 `app.contact.html` 默认 `/weather`（第 17 行）；管理/文件路径 `/api/v2/*`、已废弃的 `/api/rest`、`/file/download`、`/file/upload`（官方文档与 D03 第 288–293 行；快照未含路由实现） | `contact_http.py` 本身不写访问日志；服务端 aiohttp 访问日志是否开启取决于未归档的启动配置，应在反向代理、Zeek/Suricata 或主机抓包侧采集：方法、路径、状态码、请求体字节数、响应 `Content-Type`（`web.Response(text=...)` 默认 `text/plain; charset=utf-8`）、`KEY`/`Cookie` 头是否存在（不记录其值） |
| DNS 事务 | UDP 8853（`app.contact.dns.socket`）；QNAME 5 段 + 配置域；A/TXT 交替；A 应答为随机 IPv4（末字节偶数表示分片未齐、奇数表示可继续，`contact_dns.py` 第 584–587、606–612、639–646 行）；TXT 应答 TTL 300、每片 ≤254 字节 Base64 数据 + `.`/`,` 标记（第 540–548、601–604 行）；非法/域外查询回 NXDOMAIN（第 376–381、392–395 行） | 需要解析器/出口 DNS 日志保留完整 QNAME、QTYPE、TTL、RCODE；只看内网递归日志时需确保不截断长名称；TTL 300 与随机 A 记录是服务端实现特征，但被中间 DNS 缓存改写后可能消失 |
| 主机进程与文件 | ability 通过 `sh`/`psh`/`cmd` 等执行时产生进程创建、命令行与文件改动（能力命令在 Stockpile YAML 中，本文不复述）；FTP 在 `ftp_dir/<paw>/` 写 `Response.txt` 与上传文件（`contact_ftp.py` 第 199–209、214–218 行）；HTTP 结果写结果文件（`contact_svc.py` 第 127–132 行，路径由未归档 `file_svc` 决定）；Gist/Slack/DNS/FTP 文件上传落到 `file_svc.create_exfil_sub_directory`（`contact_gist.py` 第 206–213 行、`contact_slack.py` 第 200–207 行、`contact_dns.py` 第 487–492 行） | 需要主机审计（Linux auditd/execve、Windows 4688/Sysmon）与文件完整性采集；本库未实测具体事件号与规则命中 |

### 8.2 检测点、ATT&CK technique 与误报条件

| 检测点 | 可观测特征（库内依据） | 误报条件 / 判定限制 | 可回填 ATT&CK |
| --- | --- | --- | --- |
| HTTP `/beacon` 心跳与结果 | 同一主机周期性 `POST /beacon`，间隔约 30–60 秒随机；请求/响应体是 Base64 文本而非 JSON；响应带 `paw/sleep/watchdog/instructions` 结构（`contact_http.py` 第 22–36 行） | 任何使用 `/beacon` 路径的遥测、埋点或自研 API 都可能重合；Base64 文本在企业 API 中常见；若经反向代理改写路径或使用自定义 contact 名，固定路径不再成立；单看一次请求不足以定性，应结合周期、UA 一致性、响应体 Base64 JSON 结构与主机侧进程 | T1071.001（Application Layer Protocol: Web Protocols；Ragdoll YAML 第 6 行也标注该 `attack_id`） |
| HTML `/weather` 页面接触点 | 任意方法访问 `app.contact.html`（默认 `/weather`），响应是 `weather.html` 模板，页面中嵌入 Base64 JSON 的 `paw/sleep/watchdog/instructions`（`contact_html.py` 第 17–30 行） | 普通天气站点、静态路由也使用 `/weather`；需检查响应正文是否出现 Base64 长串与固定字段解码结果 | T1071.001（应用层 Web 协议，推断；库内该文件无 `attack_id`） |
| `/file/download` 与 `/file/upload` | 能力命令常以 `POST /file/download` 配合 `file` 头下载文件，`/file/upload` 使用 `X-Request-Id` 头（官方文档 The-REST-API；Ragdoll YAML 第 12–15 行引用 `/file/download`） | 合法文件管理与上传接口也会使用同名路径或头；需结合目标、时间线与文件哈希 | T1105（Ingress Tool Transfer；机制对应，库内 YAML 未写该 ID） |
| 管理面 `/api/rest`、`/api/v2/*` | 旧接口 `/api/rest` 已标记废弃，使用 `KEY` 头且 `localhost` 外必须带 key；v2 接口通过登录 Cookie 或 API 会话访问（官方 The-REST-API、Core System API；快照未含路由代码） | 授权红队演练、管理员操作与自动化集成都会访问，不能只凭路径告警；应记录来源 IP、认证主体与操作对象 | 不属于特定 technique；属操作面审计 |
| TCP 7010 | 明文 JSON 行握手（含 `executors` 逗号串与 `contact: tcp`）、随后服务器周期性写空格与换行结尾的明文指令、响应为 JSON（`contact_tcp.py` 第 113–115、129–135 行） | 正常 TCP JSON 行协议、健康检查、端口扫描也会出现；命令内容在明文流中可见，但需要抓包或支持 TCP 流重组 | T1071（应用层协议，推断；库内无 `attack_id`） |
| UDP 7011 | 明文 JSON 数据报，含 `tag: beacon`、`executors` 逗号串、可选 `callback`；服务端向 `callback` 端口回 `roger`（`contact_udp.py` 第 42–44 行、`h_beacon.py` 第 11–18 行） | 自定义 UDP JSON 服务、游戏/监控探针可能出现相似结构；`roger` 文本本身区分度有限 | T1071（应用层协议，推断） |
| WebSocket 7012、FTP 2222 | WebSocket：连接端口 7012，固定提交 handler 列表为空，无消息格式可核对；FTP：控制/数据连接，出现 `Alive.txt`/`Response.txt`/`Payload.txt`/`Results.txt` 文件名与 `ftp_dir/<paw>/` 目录（`contact_ftp.py` 第 163–180、199–209 行） | FTP 可能来自合法内部文件交换；WebSocket 端口可能被其他服务占用；两者在明文流量中可见，但异常加密/隧道化部署可能改变特征 | 无库内 `attack_id`，不强行回填 |
| DNS 隧道（UDP 8853） | 配置域或其子域下的 5 段标签 QNAME：`message_id.message_type.chunk_index.num_chunks.hex_data.<domain>`（`contact_dns.py` 第 368–374 行注释、第 620–637 行）；`message_type` 属 7 个两字母码；A/TXT 交替且 TXT 含 Base64 数据与 `.`/`,` 尾字节；A 应答为随机地址且 TTL 300；AAAA 回随机 IPv6；域外查询 NXDOMAIN 并记 WARNING | CDN、反恶意软件、云服务与随机子域也会产生长而高熵的 QNAME；合法 TXT 记录（SPF/DKIM/验证）同样有 TXT 查询；递归解析器可能不记录完整 QNAME、TTL 或 QTYPE；应结合配置域后缀、标签位置结构、A/TXT 比例与时间节律，不能只看“长域名” | T1071.004（Application Layer Protocol: DNS） |
| 外部 SaaS（Gist/Slack） | 周期性（15 秒）访问 `api.github.com` 或 `slack.com` API，消息/文件内容为 Base64 JSON，`instructions-<paw>` 描述或 `|` 分隔文本（`contact_gist.py` 第 78–83、249–250 行；`contact_slack.py` 第 70–75、256–257 行） | 正常 GitHub/Slack 使用量很大，必须结合令牌主体、目标 gist 私有属性、频道消息结构与主机侧行为；TLS 校验被显式关闭（`verify_ssl=False`）但正常客户端也可能如此 | T1071.001（HTTPS 通道，推断） |
| 主机侧能力执行 | Stockpile YAML 自带 `technique.attack_id` 与 `technique.name`；不同 ability 对应不同主机行为（例如示例 Ragdoll T1071.001、Avoid logs T1070.003、Advanced File Search T1119、Enumerate VMs T1673） | 命令常复用系统自带工具，运维脚本也会出现相同进程；需结合父进程、下载源、时间线与文件改动判断 | 按被执行的 ability YAML 的 `technique.attack_id` 回填；库内没有针对这些能力的专用检测规则，本文不把这些 ID 写成已验证的检测映射 |

检测点与库内资料衔接：流量侧可参考 [Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)、[Zeek 隧道与封装](../../../../网络流量/Zeek日志/Zeek隧道与封装/说明.md)、[用 TShark 导出 DNS 查询名与查询类型](../../../../网络流量/DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../../../网络流量/DNS解析/区分%20DNS%20NXDOMAIN%20响应与未见响应.md)；主机侧可参考 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Wazuh 检测工程](../../../../检测响应/Wazuh检测工程/README.md)。这些资料是通用采集与规则写法，并非为 Caldera 专门编写，误报条件按现场日志前提验证。

## 9. 官方文档核对（2026-12-22）

以下页面于 2026-12-22 通过 WebSearch/WebFetch 读取，只用于核对版本要求、配置项、启动方式和路径说明：

| 来源与 URL | 核对内容 |
| --- | --- |
| Apache Caldera 文档首页：https://caldera.readthedocs.io/en/latest/ | 项目定位（核心系统 + 插件）、文档目录包含 Installing Caldera、Server Configuration、How to Build Agents、Core System API 等 |
| Installing Caldera：https://caldera.readthedocs.io/en/latest/Installing-Caldera.html | 写下 Linux 或 macOS、Python 3.8 or later（与固定提交 README 的 3.11+ 不一致，已在上文并列）、NodeJS v16+、安装命令、Docker 端口映射与离线安装步骤 |
| Server Configuration：https://caldera.readthedocs.io/en/latest/Server-Configuration.html | 运行配置为 `conf/local.yml`（首次运行生成），`--insecure` 使用 `conf/default.yml`（不推荐）；优先级 `-E/--environment` > `conf/local.yml` > `conf/default.yml`；停服修改配置；启动参数 `--log`、`--fresh`、`--plugins`；`app.contact.*` 配置说明 |
| How to Build Agents（5.2.0）：https://caldera.readthedocs.io/en/5.2.0/How-to-Build-Agents.html | 接触点由独立 Python 模块注册到 `contact_svc`，列出 http、tcp、udp、websocket、gist、dns；`POST /beacon` 的 profile 字段、响应 `sleep/watchdog/instructions`、指令字段（id/sleep/command/executor/timeout/payload/uploads）与结果字段（id/output/stderr/exit_code/status/pid） |
| Basic Usage（4.1.0）：https://caldera.readthedocs.io/en/4.1.0/Basic-Usage.html | Stockpile 的 abilities/adversaries 位于 `plugins/stockpile/data/*`；ability 的 `technique.attack_id`、`platforms` 与 executor；adversary 的 `atomic_ordering`；bootstrap/deadman 与 `conf/agents.yml`；fact source 与 atomic planner |
| The REST API（latest）：https://caldera.readthedocs.io/en/latest/The-REST-API.html | 原始 REST API `/api/rest` 已标记 deprecated，v2 文档在 Core System API 或界面 “api docs”；`/api/rest` 的 `index` 参数与 `KEY` 头要求；`/file/upload` 与 `X-Request-Id` 头；DNS 页面链接 |
| GitHub apache/caldera：https://github.com/apache/caldera | README 要求 Linux/macOS、Python 3.11+、推荐 Go 1.24+、NodeJS v16+；安装与 Docker 说明；安全建议（受控网络、不暴露互联网、仅基础认证）；CVE-2025-27364 在 v5.1.0+ 修复的提示 |

未能从库内确认的事项：`server.py` 的启动参数解析与默认端口配置、aiohttp 访问日志是否默认开启、`/api/v2` 各端点的精确路径与鉴权实现、`data_svc`/`file_svc` 的加载与落盘路径、Stockpile `app/parsers/` 与 `hook.py` 的行为、`BaseWorld.jitter()`/`decode_bytes()`/`encode_string()` 的实现、Sandcat 的具体轮询实现（仅见 HTTP 接触点卡第 18 行的在线核对记录）、库内 `Caldera能力链与adversary配置注释.md` 的逐行内容（编写时未作为引用依据）。这些缺口不影响本文对 9 个 contact 文件、`conf/default.yml`、`conf/agents.yml` 与 Stockpile YAML 字段的静态核对；实际部署前应按第 9 节官方页面与上游完整源码复核。

## 10. 清理与回滚

按“停止服务 → 清数据与配置 → 检查端口 → 恢复网络与快照”的顺序执行，先确认没有其他实例占用同一目录：

1. **停止服务**：前台启动的 `server.py` 用 `Ctrl-C` 中断；容器用 `docker stop caldera` 或 `docker compose down`（不删除卷/镜像时不用 `-v` 或 `--rmi all`）。用 `pgrep -af "server.py"` 与 `docker ps -a` 确认没有残留进程或容器。停止接触点只关闭监听，已部署 agent 不会收到退出指令（第 4.3 节），必须回到 agent 测试虚拟机处理。
2. **处理 agent 与测试载荷**：恢复 agent 测试虚拟机快照，或删除该一次性虚拟机；删除本轮下载的 agent、`ragdoll.py` 等测试文件与临时目录。不要尝试用接触点响应“关闭” agent，因为响应没有自杀/卸载字段。
3. **清理配置与密钥**：删除测试用的 `conf/local.yml`（或删除其中自设的 `users`/`api_key_*`/`crypt_salt`/`encryption_key`/FTP 账号/SSH 口令），删除 `conf/ssh_keys/` 下本轮生成的临时私钥与任何自签测试证书/私钥；确认没有把配置、令牌、抓包或截图复制到仓库、聊天或工单。删除 `/tmp/caldera-lab*` 临时文件与 beacon 文本。
4. **清理数据与缓存**：删除 `exfil_dir`（默认 `/tmp/caldera-lab/exfil` 或上游 `/tmp/caldera`）与 `reports_dir` 下本轮生成的上传文件、结果文件、报告和 `event_logs`；删除 Caldera 运行时生成的 agent/operation/link 数据、`data/backup`（若用过 `--fresh`，先确认无需回滚）与 `__pycache__`；删除 Stockpile 动态编译写入 `plugins/stockpile/data/payloads/<name>-<platform>` 的产物（`stockpile_svc.py` 第 22–28 行）及 `ftp_dir/` 中测试文件；若只做静态阅读，直接删除整个临时检出与 `.calderavenv`，库内目录不改动。
5. **端口与进程复验**：执行 `ss -lntup | grep -E ':(8888|8443|7010|7011|7012|8022|8853|2222)\b'`，应无匹配输出；确认没有残留 `server.py` 进程、容器、Python 虚拟环境激活进程与反向代理站点。若返回非空，按端口对应进程逐项停止，不要直接强杀未知进程。
6. **恢复网络与环境**：删除为 `<DOMAIN>`（如 `lab.test`）添加的本地 DNS 记录/解析器转发、防火墙放行规则和端口映射；恢复测试前的主机网络配置；如修改过 `conf/agents.yml`，用版本库原文恢复（或删除临时检出）；用快照核对主机回到基线。库内文件未改动时无需回滚；仅本文档为新增文件。

## 来源与许可

### 库内文件

- 版本与来源：[来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)（第 18–43 行记录 Caldera/Stockpile 提交、取得日期、许可与选定范围）、[校验清单.sha256](../../校验清单.sha256)；[Caldera/LICENSE](../../Caldera/LICENSE)、[Caldera/NOTICE](../../Caldera/NOTICE)、[Caldera/README.md](../../Caldera/README.md)、[Caldera/.gitmodules](../../Caldera/.gitmodules)、[Caldera/requirements.txt](../../Caldera/requirements.txt)、[Caldera/docker-compose.yml](../../Caldera/docker-compose.yml)；[Stockpile/LICENSE](../../Stockpile/LICENSE)、[Stockpile/README.md](../../Stockpile/README.md)、[Stockpile/VERSION.txt](../../Stockpile/VERSION.txt)、[Stockpile/requirements.txt](../../Stockpile/requirements.txt)。
- 配置：[Caldera/conf/default.yml](../../Caldera/conf/default.yml)、[Caldera/conf/agents.yml](../../Caldera/conf/agents.yml)、[Caldera/conf/payloads.yml](../../Caldera/conf/payloads.yml)、[Stockpile/conf/default.yml](../../Stockpile/conf/default.yml)。
- 接触点与辅助文件：[contact_http.py](../../Caldera/app/contacts/contact_http.py)、[contact_html.py](../../Caldera/app/contacts/contact_html.py)、[contact_udp.py](../../Caldera/app/contacts/contact_udp.py)、[contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)、[contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py)、[contact_dns.py](../../Caldera/app/contacts/contact_dns.py)、[contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py)、[contact_gist.py](../../Caldera/app/contacts/contact_gist.py)、[contact_slack.py](../../Caldera/app/contacts/contact_slack.py)、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)、[c_tcp_session.py](../../Caldera/app/contacts/utility/c_tcp_session.py)、[tunnel_ssh.py](../../Caldera/app/contacts/tunnels/tunnel_ssh.py)。
- 对象与服务：[contact_svc.py](../../Caldera/app/service/contact_svc.py)、[planning_svc.py](../../Caldera/app/service/planning_svc.py)、[atomic.py](../../Caldera/app/planners/atomic.py)、[c_agent.py](../../Caldera/app/objects/c_agent.py)、[c_ability.py](../../Caldera/app/objects/c_ability.py)、[c_adversary.py](../../Caldera/app/objects/c_adversary.py)、[c_operation.py](../../Caldera/app/objects/c_operation.py)、[c_planner.py](../../Caldera/app/objects/c_planner.py)、[c_source.py](../../Caldera/app/objects/c_source.py)、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[stockpile_svc.py](../../Stockpile/app/stockpile_svc.py)。
- Stockpile YAML 示例：[Ragdoll](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml)、[Advanced File Search and Stager](../../Stockpile/data/abilities/collection/10fad81e-3f68-47be-83b6-fbee7711c6a9.yml)、[Enumerate VMs](../../Stockpile/data/abilities/discovery/0093c0e0-68b6-4cab-b0d4-2b40b3c78f71.yml)、[Avoid logs](../../Stockpile/data/abilities/defense-evasion/43b3754c-def4-4699-a673-1d85648fda6a.yml)、[Hide Agent Executable](../../Stockpile/data/abilities/defense-evasion/0d2f63ff-6b77-46b3-83e5-080e445fa651.yml)、[paw_provenance 需求示例](../../Stockpile/data/abilities/collection/1f7ff232-ebf8-42bf-a3c4-657855794cfe.yml)、[Advanced Thief via DropBox](../../Stockpile/data/adversaries/01c96671-afd3-47d4-8d31-8c116cc0221a.yml)、[Windows Worm #1](../../Stockpile/data/adversaries/packs/0b5636cf-f019-4ec9-aa7c-6e4f55505374.yml)、[look ahead](../../Stockpile/data/planners/254c7035-de7d-4d76-a888-2c09ba594eca.yml)、[Exfil Operation](../../Stockpile/data/sources/2ccb822c-088a-4664-8976-91be8879bc1d.yml)、[basic](../../Stockpile/data/sources/ed32b9c3-9593-4c33-b0db-e2007315096b.yml)、[payload 描述](../../Stockpile/data/payloads/70632d81-bb39-40dd-bfba-cfd1f8196eb6.yml)。
- 相关说明与契约：[README.md](../../README.md)、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[HTTP接触点服务.md](HTTP接触点服务.md)、[代码卡/README.md](../README.md)、[协议与帧格式约定.md](../协议与帧格式约定.md)、[server/API契约.md](../server/API契约.md)、[公共约定.md](../../../../../项目文档/代码卡组装/公共约定.md)、[数据契约.md](../../../../../项目文档/数据契约.md)、[写作规范.md](../../../../../项目文档/写作规范.md)。

### 上游来源与官方文档

- Apache Caldera（原 MITRE Caldera）：仓库 `https://github.com/apache/caldera`（来源说明记录 `https://github.com/mitre/caldera` 重定向到同一提交），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，Apache License 2.0，Copyright 2026 The Apache Software Foundation（NOTICE），取得日期 2026-12-20。
- Stockpile：仓库 `https://github.com/mitre/stockpile`，固定提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`，Apache License 2.0，取得日期 2026-12-20。
- 官方文档核对（取得日期 2026-12-22）：https://caldera.readthedocs.io/en/latest/ 、https://caldera.readthedocs.io/en/latest/Installing-Caldera.html 、https://caldera.readthedocs.io/en/latest/Server-Configuration.html 、https://caldera.readthedocs.io/en/5.2.0/How-to-Build-Agents.html 、https://caldera.readthedocs.io/en/4.1.0/Basic-Usage.html 、https://caldera.readthedocs.io/en/latest/The-REST-API.html 、https://github.com/apache/caldera 。
- 本文为项目原创整理，采用 MIT 许可；引用的上游源码、配置、YAML、工具与文档名称、版本号和 URL 归各自发布方所有，仅作出处标注。上游原文保持原样，第三方组件的使用与再分发遵守 Apache-2.0 的保留版权、许可与 NOTICE 要求。
- 取得日期：2026-12-22。
