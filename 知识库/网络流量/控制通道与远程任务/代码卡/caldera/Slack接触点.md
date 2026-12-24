# Caldera contact_slack 接触点（R-C2X-86）
语言/运行时：Python 3.10+（`--selftest` 仅标准库；`--run` 用 `aiohttp`；上游 Caldera 服务端按固定提交 README 第 59–64 行要求 Python 3.11+） ｜ 平台与架构：Linux/Windows（本卡单文件仅监听本机回环 `127.0.0.1`；上游服务端面向 Linux/Windows） ｜ 依赖与版本：库内 Caldera 源码固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20，`contact_slack.py` 303 行）；`aiohttp==3.14.4`（`Caldera/requirements.txt` 第 2 行） ｜ 前提与权限：仅已授权隔离靶场或本机回环；不访问外部网络，不写真实令牌；`--run` 只在 `127.0.0.1:<LOCAL_PORT>` 起自建 mock Slack Web API，使用测试 workspace 与私有频道占位；监听 1024 以下端口需管理员/root，端口占用或绑定被拒按 `E_PERM` 处理 ｜ 动作：对照 `contact_slack.py` 复现 `valid_config` 用 `xoxb-` 正则校验后启动 `slack_operation_loop` → `_get_slack` 每轮查 `conversations.history?channel=...&oldest=now-60` → `_get_slack_data` 按消息 `text` 的 ` | ` 切分首段前缀 `beacon`/`results` 过滤并 `chat.delete` 读后删除 → `handle_beacons` 置 `contact` 并调 `contact_svc.handle_heartbeat` → 下行 `_send_instructions` 用 `chat.postMessage` 发 `instructions-<paw> | <base64>`、`_send_payloads` 用 `files.upload`（`initial_comment` 同名）→ 上传分片经 `handle_uploads`/`_store_file_chunk`/`_ready_to_export`/`_submit_uploaded_file` 合并落盘，含 `_wait_for_paw` 去重 ｜ 占位符：`<SLACK_API_KEY>`、`<SLACK_CHANNEL_ID>`、`<SLACK_BOT_ID>`、`<AGENT_PAW>`、`<POLL_INTERVAL>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-86，对照 Apache Caldera（原 MITRE Caldera）固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 [contact_slack.py](../../Caldera/app/contacts/contact_slack.py)，帮助防守方与学习者在隔离靶场复现 Slack 接触点的传输行为并对照检测观测。上游接触点把授权测试 workspace 的私有频道当作信箱：服务端每 15 秒查询近 60 秒的频道消息，按 `text` 竖线分隔符切分后的首段过滤 `beacon`/`results`/`upload`，读取后立即 `chat.delete`；心跳交给 `contact_svc.handle_heartbeat`，再通过 `chat.postMessage` 与 `files.upload` 下发 `instructions-<paw>` 与载荷，并把分片上传合并写入外带目录。

上游 `contact_slack.py` 将 API 地址写死为外部 Slack Web API（`https://slack.com/api/...`），且 `api_access` 关闭 TLS 校验（`TCPConnector(verify_ssl=False)`）；这属于外部 SaaS 依赖，不适合离线教学直接运行。本卡的单文件程序 `slack_contact_lab.py` 在 `127.0.0.1:<LOCAL_PORT>` 上自建仅进程内存储的 mock Slack Web API，按同一端点路径、同一 `Authorization: Bearer` 请求头、同一 60 秒窗口、同一轮询顺序和同一竖线分隔符规则复现，不访问任何外部域名或公网地址。日志、占位符、配置合并和退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)；写法按 [写作规范](../../../../../项目文档/写作规范.md)。配套说明见 [HTTP接触点服务.md](HTTP接触点服务.md)、[Gist接触点.md](Gist接触点.md)、[部署与contact对照.md](部署与contact对照.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

安全边界：只使用本机回环地址、自建测试服务、测试频道与密钥占位；`cskf.json` 示例的 `slack_api_key` 留空，运行时用 `CSKF_SLACK_API_KEY` 注入**本地程序生成的假 `xoxb-` 形态占位值**（仅用于通过上游正则并让 mock 校验共享值），不得粘贴真实 Slack Bot Token、真实频道 ID、真实机器人 ID 或真实工作区地址。`--run` 仅在 mock 服务与接触点之间收发，不执行指令、不生成或运行载荷；`./slack-lab-exfil/` 仅保存测试分片拼接出的演示文件。本卡证据状态为**文档核对**：只静态阅读库内源码与公开资料，未访问真实 Slack 服务，未在编写环境运行 `--run` 或 `--selftest`（`校验：` 给出预期命令与结果，不写成靶场实测）。上游原文固定提交与逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，发布者、许可与选定范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。

### 调用链关键约定与易错点

1. **配置读取与启动校验（`start` L62–68、`valid_config` L77–78）**。`start()` 先 `await self.valid_config()`，通过后才读 `app.contact.slack.api_key`、`app.contact.slack.channel_id`、`app.contact.slack.bot_id` 并 `loop.create_task(self.slack_operation_loop())`；**校验失败静默不启动**，上游 `valid_config` 只返回正则匹配对象、不记日志。正则为 `xoxb-[0-9]{13,13}-[0-9]{13,13}-[a-zA-Z0-9]{24,24}` 且使用 `.match()`（只锚定开头、未写 `$`），并且 `get_config` 返回 `None` 时 `.match` 会抛 `TypeError`；本卡在配置层先确保 `api_key` 为字符串，并保留上游相同正则，日志中记 `contact.start` 说明是否启动。
2. **轮询顺序与窗口（`slack_operation_loop` L70–75、`_get_slack` L240–244）**。循环体固定为 `handle_beacons(await get_results())` → `handle_beacons(await get_beacons())` → `handle_uploads(await get_uploads())` → `await asyncio.sleep(15)`；每次 `_get_slack` 调 `conversations.history?channel={channelid}&oldest={int(time.time()-60)}`，只查最近 60 秒消息，不分页、不翻页、不设 `latest`。窗口意味着超过 60 秒未被消费的消息不会进入本接触点视野；本卡用 `<POLL_INTERVAL>` 复现休眠值（默认 15）。
3. **入站过滤与读后删除（`_get_raw_slack_data` L233–238、`_get_raw_slack_data_and_delete` L215–218、`_get_slack_data` L220–222）**。过滤条件为：消息首段（`text.split(' | ')[0]`）包含 `comm_type`，且要么**不含 `bot_id`**（视作 agent 发出），要么 `bot_id == self.botid`（上游服务自身机器人）。匹配后取全部 `ts` 逐条 `chat.delete`，再把每条 `text` 按 `' | '` 切分返回 `[1:]`；`get_results`/`get_beacons` 取 `g[0]` 即 Base64 段，用 `file_svc.decode_bytes` 解出 JSON。**易错点**：判断用的是子串包含而非前缀或精确相等，`results` 与 `beacon` 顺序处理且删除并非原子，删除失败时同一批消息可能下轮重读。
4. **心跳与下行（`handle_beacons` L80–89、`_send_instructions` L153–161、`_send_payloads` L173–186）**。`handle_beacons` 先 `beacon['contact'] = beacon.get('contact', self.name)`，再 `await contact_svc.handle_heartbeat(**beacon)`；**只有不含 `results` 键的心跳**才依次调用 `_send_payloads`、`_send_instructions`。`_send_instructions` 组装 `response = dict(paw, sleep=await agent.calculate_sleep(), watchdog, instructions=json.dumps([json.dumps(i.display) for i in instructions]))`，若 `pending_contact != contact` 再附 `new_contact`，整体 `encode_string(json.dumps(response).encode('utf-8'))`（Base64）后由 `_build_slack_message` 生成 `text='instructions-<paw> | <base64>'` 交给 `chat.postMessage`。`_send_payloads` 对每条指令的每个 payload 取内容，Base64 编码后调 `files.upload`，表单字段为 `channels`、`initial_comment='payloads-<paw>-<filename>'`、`content=<base64>`。
5. **`_wait_for_paw` 去重（L209–213）**。发 `instructions` 前以 `paw` 查，发 `payloads` 前以 `'<paw>-<filename>'` 查；它重新调一次 `_get_slack()`（不删除），检查是否存在 `'{}-{}'.format(comm_type, paw) == message['text'].split(' | ')[0]` 的消息，命中则跳过 POST。检查与 POST 之间没有锁；去重只看首段精确文本，不看内容或时间戳。本卡实验保留已发的 `instructions-<paw>` 消息，直接展示该去重行为。
6. **上传分片与落盘（`get_uploads` L141–151、`_get_slack_content` L224–231、`handle_uploads` L119–139、`_store_file_chunk` L188–207）**。`_get_slack_content` 取 `files[0]['url_private']` 拉回内容（Base64 文本），并返回 `[内容, text.split(' | ')[1], text.split(' | ')[0]]`；`get_uploads` 对首项 `b64decode`。`handle_uploads` 把第二项按 `:` 拆成至少 5 段（`[1]`=`upload_id`、`[2]`=Base64 文件名、`[3]`=`curr_chunk` 1 起始、`[4]`=`num_chunks`），把第三项按 `-` 拆，`paw_info[1]` 为 paw；故**频道消息首段必须既含子串 `upload` 又让 `-` 拆分的第 2 段为 paw**（本卡用 `upload-<paw>`）。元数据或 paw 段不足时记 ERROR 并直接 `return`，本轮剩余上传全部跳过。`_store_file_chunk` 以 `curr_chunk-1` 写定长槽、重复槽不覆盖；`_submit_uploaded_file` 用 `os.path.normpath('/' + paw).lstrip('/')` 建外带子目录，保存为 `<filename>-<upload_id[:10]>`；上游未校验 paw，本卡用 `PAW_RE` 与路径归一化拒绝越界值。
7. **REST 封装与 TLS 边界（`api_access` L14–20、L252–303）**。`api_access` 为每次调用新建 `aiohttp.ClientSession(headers=dict(Authorization='Bearer {}'.format(args[0].key)), connector=aiohttp.TCPConnector(verify_ssl=False))`，请求端点固定为 `conversations.history`、`chat.postMessage`、`files.upload`、`chat.delete` 与 `url_private`；全部底层方法用 `session.get`/`session.post` 并 `await response.text()`，**不检查 Slack 响应的 `ok` 字段**。本卡把这些端点映射到 `http://127.0.0.1:<LOCAL_PORT>` 的 mock，保留 `Bearer` 头与每次新建会话，同时补充 HTTP 状态映射、`ok` 字段检查与 `url_private` 本机白名单，避免把测试令牌发往非本机地址。
8. **agent 侧格式未归档**。库内未收录 Caldera 测试 agent 的 Slack 客户端实现；`beacon`/`results`/`upload` 三类上行消息的 `text` 布局由服务端过滤与解析代码反推：`cskf-beacon-<paw> | <base64 JSON>`、`cskf-results-<paw> | <base64 JSON>`、`upload-<paw> | upload:<UPLOAD_ID>:<base64 filename>:<curr>:<total>`（附 `files[0].url_private` 指向 Base64 分片内容）。本卡测试桩按此生成并在注释中标注为“由服务端代码推导”，不声称是上游客户端原文；`contact_slack.py` 没有 `stop()`，服务停止时轮询任务随事件循环结束。

## 配置、占位符与日志

只列本卡用到的占位符：5 个本卡新增项与 3 个 D02 已有项；D02 其他占位符（`<C2_HOST>`、`<C2_PORT>`、`<AUTH_TOKEN>`、`<TLS_CA>` 等）本卡不使用，不列。默认值只用于隔离靶场，不是可部署配置。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<SLACK_API_KEY>`（本卡新增） | secret，无默认；示例留空；通过 `valid_config` 时须匹配 `xoxb-[0-9]{13}-[0-9]{13}-[A-Za-z0-9]{24}`；空或格式不符时 `start` 不启动轮询 | `slack_api_key`（示例留空） | `CSKF_SLACK_API_KEY` | 不设命令行 | 测试密钥占位；`--run` 由本地程序生成假 `xoxb-` 形态值作为 mock 与 `Authorization: Bearer` 的共享测试值，不写真实令牌，不入源码，不入日志 |
| `<SLACK_CHANNEL_ID>`（本卡新增） | string，默认 `C0CSKFTEST`；`^[A-Za-z0-9_-]{1,64}$` | `slack_channel_id` | `CSKF_SLACK_CHANNEL_ID` | `--channel-id` | 测试频道占位，作为 `conversations.history` 的 `channel` 与 `chat.postMessage`/`files.upload` 的目标频道；不写真实频道 ID |
| `<SLACK_BOT_ID>`（本卡新增） | string，默认 `B0CSKFTEST`；`^[A-Za-z0-9_-]{1,64}$` | `slack_bot_id` | `CSKF_SLACK_BOT_ID` | `--bot-id` | 测试机器人占位，供 `_get_raw_slack_data` 区分服务自身发出的消息（`bot_id` 过滤）；不写真实机器人 ID |
| `<AGENT_PAW>`（本卡新增） | string，默认 `a1b2c3d4e5f6`；`^[A-Za-z0-9_.-]{1,64}$` | `agent_paw` | `CSKF_AGENT_PAW` | `--agent-paw` | 测试 agent 的 paw；预置 beacon、结果与上传消息，校验心跳中的 paw，并构成 `instructions-<paw>` 与上传消息首段 |
| `<POLL_INTERVAL>`（本卡新增） | uint32 秒，默认 `15`（1–3600） | `poll_interval` | `CSKF_POLL_INTERVAL` | `--poll-interval` | 复现上游 L75 `asyncio.sleep(15)`；实验可设 1 秒加速观察 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080`（1–65535） | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 本地回环 mock Slack Web API 监听端口，仅绑定 `127.0.0.1`；不与 `<C2_PORT>` 混用 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；未知字段记 WARN 不打印值 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤级别，低于该级别不写 `stderr` |

本卡程序自有选项：`--selftest`（默认模式，离线内存自检，不联网、不监听、不写文件）、`--run`（启动回环 mock 服务的实验模式）、`--rounds <N>`（1–100，默认 1；`--run --rounds 2` 完整覆盖 beacon→指令/载荷→results→分片上传）、`--help`；`<SLACK_API_KEY>` 只从环境变量或未入库配置文件读取，不设命令行选项。合并顺序 `命令行 > CSKF_* > JSON 字段 > 默认值`；环境变量整数解析失败、JSON 字段类型不符退出 3（`E_VERIFY`）；枚举或范围非法、显式配置不存在退出 1（`E_ARG`）；配置读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）。

隔离靶场 `cskf.json` 示例（合法 JSON，字段仅本卡用到项；`slack_api_key` 留空表示不在该文件提供，运行时由 `CSKF_SLACK_API_KEY` 注入测试占位令牌）：

```json
{
  "slack_api_key": "",
  "slack_channel_id": "C0CSKFTEST",
  "slack_bot_id": "B0CSKFTEST",
  "agent_paw": "a1b2c3d4e5f6",
  "poll_interval": 15,
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`--run` 时 `CSKF_SLACK_API_KEY` 填本地程序生成的假 `xoxb-` 形态值（先运行 `--selftest` 后按提示格式自造测试值，不含真实凭据），测试结束后删除该变量与临时配置，不提交入库。
检测/噪声：读取配置文件本身不产生网络流量；若磁盘上留有含令牌副本，文件审计或备份可见明文，需用后删除并检查权限；可用 `jq -e . cskf.json` 校验 JSON 语法。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `slack`）、`event`、`session_id`（空串）、`task_id`（空串或测试指令 ID `0f1e2d3c4b5a6978`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`、`remote_addr`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`contact.start`、`poll.done`、`poll.stop`、`slack.filter`、`slack.results`、`slack.beacons`、`slack.uploads`、`slack.dedup`、`slack.history`、`slack.post`、`slack.upload`、`slack.delete`、`http.request`、`heartbeat.beacon`、`heartbeat.results`、`instruction.dedup`、`instruction.post`、`payload.dedup`、`payload.post`、`upload.recv`、`upload.chunk`、`upload.complete`、`mock.start`、`mock.history`、`mock.post`、`mock.upload`、`mock.delete`、`mock.content`、`lab.summary`。一条虚构的成功流程示例（时间戳、字节数与耗时是示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"slack","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=run config_loaded=1 slack_api_key=*** token_present=1 channel=C0CSKFTEST bot=B0CSKFTEST paw=a1b2c3d4e5f6 poll_interval=1 local_port=8080 log_level=INFO"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"slack","event":"mock.start","session_id":"","task_id":"","rc":0,"msg":"local mock Slack Web API listening on 127.0.0.1:8080"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"slack","event":"slack.post","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"posted instructions-a1b2c3d4e5f6 via chat.postMessage","bytes":214,"duration_ms":3}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"slack","event":"upload.complete","session_id":"","task_id":"","rc":0,"msg":"uploaded file saved for paw a1b2c3d4e5f6","bytes":15}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`slack_api_key` 固定写 `***`，不打印 `Authorization` 头、请求体原文、载荷内容与令牌长度之外的凭据信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功输出 `self-check ok`；`--run` 完成指定轮次；`--run` 中 `slack_api_key` 为空或格式不符时 `Contact.start()` 记 `contact.start` INFO 并返回，不创建监听与轮询 |
| 1 | `E_ARG` | 未知参数或缺值；`--selftest` 与 `--run` 同时给出；`--rounds`/`--poll-interval`/`--local-port` 非数字或越界；`--channel-id`/`--bot-id`/`--agent-paw` 格式不符；`log_level` 非枚举；显式 `--config`/`CSKF_CONFIG` 不存在或非普通文件；配置文件其他读取失败；exfil 落盘其他 I/O 错误 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接本地 mock 被拒或客户端错误（`E_NET`）；单次请求超过 10 秒（`E_TIMEOUT`）；mock 返回 429（`E_RATE_LIMIT`）或 5xx（`E_INTERNAL`）；未预期异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符、环境变量整数解析失败、mock 响应非 JSON 或 `ok=false`、非法 Base64、心跳 paw 不匹配、上传分片越界/分片数变化、exfil 路径不安全、缺少 `aiohttp` 依赖（`E_VERIFY`）；单次响应体或载荷超 1 MiB（`E_FRAME`） |
| 4 | `E_PERM` / `E_AUTH` | mock 返回 401（`E_AUTH`）或 403；绑定 `127.0.0.1:<LOCAL_PORT>` 被拒或端口占用；配置文件或 exfil 目录写被拒（`E_PERM`） |

构建：`python3 -m py_compile slack_contact_lab.py`（Python 3.10+；标准库即可通过语法检查；`--run` 需 `python3 -m pip install aiohttp==3.14.4`；生成的 `__pycache__` 用后删除，不提交）。

校验：`python3 slack_contact_lab.py --selftest`（Python 3.10+，仅标准库，不需要令牌、不联网、不监听、不写文件；预期 stdout 输出 `self-check ok`、退出码 0；本卡未在编写环境运行，证据状态为文档核对）。

## 代码单元

源码按职责分为 12 段，文件名 `slack_contact_lab.py`；下方每段依次给出解析、代码块与条件/检测说明，按段序拼合（去掉各块首行段标注注释）即得可被 `构建：`/`校验：` 命令处理的单文件程序。

### 1. 文件头、常量与 D02 JSON Lines 日志

本段给出 `slack_contact_lab.py` 的用途说明、标准库导入、D02 退出码与日志级别、上游 `xoxb-` 正则、隔离默认值、内存与请求上限、`CardError` 受控错误类型和 `emit_log` 单行 JSON 日志函数。`emit_log` 不输出令牌、`Authorization` 头与载荷原文，写失败不影响退出码。

本段代码为文件头、常量声明与日志函数，`--selftest` 与 `--run` 共用。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# slack_contact_lab.py 第 1/12 段：文件头、常量与 D02 JSON Lines 日志
"""Caldera contact_slack 接触点复现（R-C2X-86，仅本地隔离靶场与回环模拟服务）。

对照 Apache Caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b 的
app/contacts/contact_slack.py：在 127.0.0.1 上启动自建 mock Slack Web API，
复现 valid_config、slack_operation_loop、conversations.history 的 60 秒窗口、
竖线分隔符过滤与 chat.delete 读后删除、chat.postMessage/files.upload 下行、
instructions-<paw> 去重与上传分片合并。不访问外部网络，不写真实令牌与凭据。
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

# D02 第 5.1 节退出码；结果码 rc 与进程退出码只在 0–4 数值一致
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 固定日志组件名，卡内全部事件共用；session_id 恒为空串
COMPONENT = "slack"
# D02 第 4 节日志级别映射，低于阈值的日志不输出
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
# 上游 contact_slack.py 第 78 行的令牌正则；刻意不带 $，与上游 .match 行为一致
SLACK_TOKEN_PATTERN = r"xoxb-[0-9]{13,13}-[0-9]{13,13}-[a-zA-Z0-9]{24,24}"
# 上游第 222、257 行固定使用 " | " 作消息元数据与载荷的分隔符
SEPARATOR = " | "
# 仅用于本地 mock 的测试频道与机器人标识占位，不是真实 Slack 资源 ID
DEFAULT_CHANNEL_ID = "C0CSKFTEST"
DEFAULT_BOT_ID = "B0CSKFTEST"
DEFAULT_AGENT_PAW = "a1b2c3d4e5f6"
DEFAULT_POLL_INTERVAL = 15  # 复现上游第 75 行 asyncio.sleep(15)
DEFAULT_LOCAL_PORT = 8080   # D02 <LOCAL_PORT> 默认值，mock 只绑定 127.0.0.1
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_CONFIG_FILE = "./cskf.json"
HISTORY_WINDOW_SECONDS = 60  # 上游第 243 行 int(time.time()-60) 的 60 秒查询窗口
MAX_CONFIG_BYTES = 1048576   # D02 <CONFIG_FILE> 上限 1 MiB
MAX_HTTP_BODY = 1048576      # 单次 mock 响应体上限，超限按 E_FRAME 拒绝
MAX_UPLOAD_CHUNKS = 1024     # 上传分片总数上限，避免 num_chunks 过大占满内存
HTTP_TIMEOUT = 10.0          # 单次本地 mock 请求超时秒数，超时映射 E_TIMEOUT
# 占位符校验正则：paw 对齐 contact_svc._sanitize_paw 保留字符集
PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
# 允许出现在 cskf.json 的字段；未知字段只记 WARN，不打印字段值
KNOWN_CONFIG_KEYS = {"slack_api_key", "slack_channel_id", "slack_bot_id",
                     "agent_paw", "poll_interval", "local_port", "log_level"}


class CardError(Exception):
    """携带 D02 退出码与短码的受控错误；由 main 捕获并输出 fatal 日志。"""

    def __init__(self, code: int, short: str, message: str):
        super().__init__(message)
        self.code = code      # D02 第 5.1 节退出码 0–4 之一
        self.short = short    # D02 第 5.2 节错误短码，如 E_ARG/E_VERIFY


# 日志阈值在 set_log_level 中按配置更新；默认 INFO 保证配置加载告警也可记录
_LOG_THRESHOLD = LOG_LEVELS[DEFAULT_LOG_LEVEL]


def set_log_level(name: str) -> None:
    """按配置设置全局日志阈值；输入级别名，非法值按 E_ARG 拒绝。"""
    global _LOG_THRESHOLD
    if name not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    _LOG_THRESHOLD = LOG_LEVELS[name]


def _utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z），不使用本地时区。"""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)


def emit_log(level: str, event: str, rc: int, msg: str, *, err: Optional[str] = None,
             task_id: str = "", bytes_: Optional[int] = None,
             duration_ms: Optional[int] = None, remote_addr: Optional[str] = None) -> None:
    """按 D02 第 4 节向 stderr 写单行 JSON Lines；不输出令牌、Authorization 头与载荷原文。"""
    lvl = LOG_LEVELS.get(level, 3)
    # 低于当前阈值的日志直接丢弃，不构造 JSON
    if lvl < _LOG_THRESHOLD:
        return
    # 固定字段逐条写入；session_id 固定空串，task_id 仅在带任务上下文时传入
    record: dict[str, Any] = {"ts": _utc_now(), "level": level, "component": COMPONENT,
                              "event": event, "session_id": "", "task_id": task_id,
                              "rc": rc, "msg": msg[:256]}
    if err:
        record["err"] = err[:256]
    if bytes_ is not None:
        record["bytes"] = bytes_
    if duration_ms is not None:
        record["duration_ms"] = duration_ms
    if remote_addr:
        # 只写 IP:端口，不写 URL userinfo 或查询串
        record["remote_addr"] = remote_addr
    # json.dumps 会把换行与引号转义，保证每行是完整单行 JSON；ensure_ascii=False 保留中文
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except OSError:
        # 重定向目标写失败不改变业务退出码，也不递归记录日志
        pass
```
条件：见卡头前提；本段另需 `stderr` 可写；日志只含阶段、计数、HTTP 状态与异常类名，不含令牌、`Authorization`、请求体与载荷原文。
检测/噪声：无独立行为，随主流程（配置加载、自检、mock 服务与轮询）触发；日志为本程序自产记录而非系统遥测。

### 2. 命令行参数解析与用法

本段定义 `usage_text` 与 `parse_args`：`--help`、`--selftest`、`--run`、`--rounds`、`--config`、`--log-level`、`--channel-id`、`--bot-id`、`--agent-paw`、`--poll-interval`、`--local-port`。未知参数、缺值、数值越界与模式冲突均按 `E_ARG` 拒绝；未显式选择模式时默认走只读自检。

本段代码负责 argv 到选项字典的转换，不含配置合并。

```python
# slack_contact_lab.py 第 2/12 段：命令行参数解析与用法

def usage_text() -> str:
    """返回 --help 用法文本；不包含真实地址、令牌或外部 URL。"""
    return (
        "slack_contact_lab.py - Caldera contact_slack loopback lab (R-C2X-86)\n"
        "Usage:\n"
        "  python3 slack_contact_lab.py [--selftest | --run [--rounds N]] [options]\n"
        "Modes:\n"
        "  --selftest             offline stdlib self-check (default when neither mode is given)\n"
        "  --run                  start 127.0.0.1 mock Slack Web API and run contact_slack loop\n"
        "  --rounds <N>           1..100 loop rounds in --run mode (default 1; 2 covers full flow)\n"
        "Options:\n"
        "  --config <PATH>        JSON config file (default ./cskf.json)\n"
        "  --log-level <LEVEL>    DEBUG/INFO/WARN/ERROR (default INFO)\n"
        "  --channel-id <ID>      test channel placeholder (default C0CSKFTEST)\n"
        "  --bot-id <ID>          test bot placeholder (default B0CSKFTEST)\n"
        "  --agent-paw <PAW>      test agent paw (default a1b2c3d4e5f6)\n"
        "  --poll-interval <SEC>  1..3600 seconds (default 15)\n"
        "  --local-port <PORT>    1..65535 on 127.0.0.1 only (default 8080)\n"
        "Environment:\n"
        "  CSKF_SLACK_API_KEY, CSKF_SLACK_CHANNEL_ID, CSKF_SLACK_BOT_ID,\n"
        "  CSKF_AGENT_PAW, CSKF_POLL_INTERVAL, CSKF_LOCAL_PORT,\n"
        "  CSKF_CONFIG, CSKF_LOG_LEVEL\n"
        "Merge order: cli > CSKF_* > JSON > default; no real token or address is used.\n"
    )


def _parse_uint(raw: str, name: str, low: int, high: int) -> int:
    """把十进制字符串解析为闭区间内的整数；格式或范围错误按 E_ARG 拒绝。"""
    if not re.fullmatch(r"[0-9]+", raw):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must be a decimal integer")
    value = int(raw)
    # 上限检查防止端口或轮次越界，0 值按 E_ARG 而非 E_VERIFY 处理
    if value < low or value > high:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must be in {low}..{high}")
    return value


def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析命令行参数为 {'mode','cli'}；未知选项、缺值与非法取值抛 E_ARG。"""
    result: dict[str, Any] = {"mode": "selftest", "cli": {}, "help": False}
    value_opts = {"--config": "config", "--log-level": "log_level",
                  "--channel-id": "slack_channel_id", "--bot-id": "slack_bot_id",
                  "--agent-paw": "agent_paw", "--poll-interval": "poll_interval",
                  "--local-port": "local_port", "--rounds": "rounds"}
    i = 0
    while i < len(argv):
        # 逐个读取选项，遇到未知项或缺值立即以 E_ARG 退出
        token = argv[i]
        if token == "--help" or token == "-h":
            result["help"] = True
            return result
        if token in ("--selftest", "--run"):
            if result["mode"] != "selftest" or "mode" in result["cli"]:
                raise CardError(EXIT_ARG, "E_ARG", "choose only one of --selftest or --run")
            result["mode"] = token[2:]
            result["cli"]["mode"] = token[2:]
            i += 1
            continue
        if token not in value_opts:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {token}")
        if i + 1 >= len(argv):
            raise CardError(EXIT_ARG, "E_ARG", f"missing value for {token}")
        key = value_opts[token]
        val = argv[i + 1]
        i += 2
        # 数值与枚举选项在解析阶段即校验，避免进入配置合并后才失败
        if key == "rounds":
            result["cli"][key] = _parse_uint(val, key, 1, 100)
        elif key == "poll_interval":
            result["cli"][key] = _parse_uint(val, key, 1, 3600)
        elif key == "local_port":
            result["cli"][key] = _parse_uint(val, key, 1, 65535)
        elif key == "log_level":
            if val not in LOG_LEVELS:
                raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
            result["cli"][key] = val
        elif key in ("slack_channel_id", "slack_bot_id"):
            if not ID_RE.fullmatch(val):
                raise CardError(EXIT_ARG, "E_ARG", f"{key} has invalid characters")
            result["cli"][key] = val
        elif key == "agent_paw":
            if not PAW_RE.fullmatch(val):
                raise CardError(EXIT_ARG, "E_ARG", "agent_paw has invalid characters")
            result["cli"][key] = val
        else:
            result["cli"][key] = val
    if result["cli"].get("mode") == "selftest" and any(k != "mode" for k in result["cli"]):
        # --selftest 设计为完全离线，禁止混入业务选项造成误解
        raise CardError(EXIT_ARG, "E_ARG", "--selftest does not accept lab options")
    return result
```
条件：见卡头前提；`--help` 在解析任何其他参数前即返回；未显式给模式时默认 `--selftest`。
检测/噪声：无独立行为，随入口 `main` 触发；解析阶段不改变文件系统、环境变量与网络状态。

### 3. 四层配置合并与严格 JSON 加载

本段实现 `load_config` 与 `merge_values`，按 D02 的 `命令行 > CSKF_* > JSON 字段 > 默认值` 合并配置；JSON 拒绝 BOM、重复键、`NaN/Infinity`、非 UTF-8、顶层非对象与超 1 MiB；最终值按类型与正则校验，`slack_api_key` 固定脱敏输出。

本段代码只处理配置输入，不发起任何网络请求。

```python
# slack_contact_lab.py 第 3/12 段：四层配置合并与严格 JSON 加载

def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：拒绝 JSON 对象中的重复键，避免配置合并歧义。"""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key: {key}")
        out[key] = value
    return out


def _reject_constant(token: str) -> Any:
    """parse_constant：按 RFC 8259 拒绝 NaN/Infinity 这类非标准 JSON 常量。"""
    raise ValueError(f"invalid JSON constant: {token}")


def load_json_config(path: Path, *, explicit: bool) -> dict[str, Any]:
    """读取并校验 JSON 配置；显式路径失败按 E_ARG/E_PERM，语法问题按 E_JSON。"""
    if not path.exists():
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file does not exist")
        # 默认路径缺失时跳过文件层，继续环境变量与默认值
        emit_log("WARN", "config.load", 0, "default config not found; continue", err="E_ARG")
        return {}
    if not path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", "config path is not a regular file")
    try:
        raw = path.read_bytes()
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_ARG, "E_ARG", f"config file read failed: {type(exc).__name__}") from exc
    # 大小上限与 BOM 检查在解码前完成，避免大文件进入解析器
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config has UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys,
                          parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid config JSON: {type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be an object")
    # 未知字段仅记 WARN 与字段名，不输出字段值
    for key in data:
        if key not in KNOWN_CONFIG_KEYS:
            emit_log("WARN", "config.load", 0, f"unknown config field ignored: {key}")
    return data


def merge_values(cli: dict[str, Any], env: dict[str, str],
                 json_cfg: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    """按 D02 优先级合并四层取值；环境变量空串不覆盖已有值。"""
    merged = dict(defaults)
    merged.update(json_cfg)
    # 环境变量层只接受非空字符串，整数类型在 load_config 中统一转换
    for key, raw in env.items():
        if raw != "":
            merged[key] = raw
    merged.update(cli)
    return merged


def _check_str(cfg: dict[str, Any], key: str, pattern: Optional[re.Pattern[str]] = None) -> str:
    """校验字符串字段类型与格式；类型不符归 E_VERIFY，格式非法归 E_ARG。"""
    value = cfg.get(key)
    if not isinstance(value, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be a string")
    if pattern is not None and not pattern.fullmatch(value):
        raise CardError(EXIT_ARG, "E_ARG", f"{key} format invalid")
    return value


def _check_uint(cfg: dict[str, Any], key: str, low: int, high: int) -> int:
    """校验无符号整数字段；布尔值不是整数，解析失败归 E_VERIFY、越界归 E_ARG。"""
    value = cfg.get(key)
    if isinstance(value, bool):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be an integer")
    if isinstance(value, int):
        num = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        num = int(value)
    else:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be a decimal integer")
    if num < low or num > high:
        raise CardError(EXIT_ARG, "E_ARG", f"{key} out of range {low}..{high}")
    return num


def redact_config(cfg: dict[str, Any]) -> str:
    """生成不含密钥原文的配置摘要，用于 config.loaded 日志。"""
    token_present = "1" if cfg.get("slack_api_key") else "0"
    # 只记录布尔存在性与非密字段，slack_api_key 固定脱敏为 ***
    return (f"slack_api_key=*** token_present={token_present} "
            f"channel={cfg['slack_channel_id']} bot={cfg['slack_bot_id']} "
            f"paw={cfg['agent_paw']} poll_interval={cfg['poll_interval']} "
            f"local_port={cfg['local_port']} log_level={cfg['log_level']}")


def load_config(args: dict[str, Any]) -> dict[str, Any]:
    """合并命令行、环境变量、JSON 与默认值，返回通过校验的最终配置字典。"""
    env_names = ("SLACK_API_KEY", "SLACK_CHANNEL_ID", "SLACK_BOT_ID", "AGENT_PAW",
                 "POLL_INTERVAL", "LOCAL_PORT", "LOG_LEVEL")
    env: dict[str, str] = {}
    # D02 环境变量命名规则：CSKF_ 加 JSON 字段名大写
    for field in env_names:
        raw = os.environ.get("CSKF_" + field)
        if raw is not None:
            env[field.lower()] = raw.strip() if field == "SLACK_API_KEY" else raw
    config_env = os.environ.get("CSKF_CONFIG")
    explicit = "config" in args["cli"] or bool(config_env)
    config_path = Path(args["cli"].get("config", config_env or DEFAULT_CONFIG_FILE))
    json_cfg = load_json_config(config_path, explicit=explicit)
    defaults = {"slack_api_key": "", "slack_channel_id": DEFAULT_CHANNEL_ID,
                "slack_bot_id": DEFAULT_BOT_ID, "agent_paw": DEFAULT_AGENT_PAW,
                "poll_interval": DEFAULT_POLL_INTERVAL, "local_port": DEFAULT_LOCAL_PORT,
                "log_level": DEFAULT_LOG_LEVEL}
    cfg = merge_values(args["cli"], env, json_cfg, defaults)
    # 最终类型与格式校验：密钥为空视为未设置（由 start 决定是否启动）
    cfg["slack_api_key"] = _check_str(cfg, "slack_api_key")
    cfg["slack_channel_id"] = _check_str(cfg, "slack_channel_id", ID_RE)
    cfg["slack_bot_id"] = _check_str(cfg, "slack_bot_id", ID_RE)
    cfg["agent_paw"] = _check_str(cfg, "agent_paw", PAW_RE)
    cfg["poll_interval"] = _check_uint(cfg, "poll_interval", 1, 3600)
    cfg["local_port"] = _check_uint(cfg, "local_port", 1, 65535)
    cfg["log_level"] = _check_str(cfg, "log_level")
    set_log_level(cfg["log_level"])
    cfg["rounds"] = args["cli"].get("rounds", 1)
    emit_log("INFO", "config.loaded", 0, "config loaded: mode=run "
             + redact_config(cfg))
    return cfg
```
条件：见卡头前提；`CSKF_SLACK_API_KEY` 与配置文件中的 `slack_api_key` 都只允许测试占位值；显式配置路径缺失退出 1，JSON 语法错误退出 3。
检测/噪声：无独立网络行为；配置读取与 `config.loaded` 日志可在主机文件审计与进程标准错误中观察到，日志不含密钥原文。

### 4. 本地假令牌、Base64 与上传元数据工具

本段提供 `fake_api_key`（生成仅通过上游正则的假测试值）、Base64 编解码、竖线切分与上传元数据解析、`safe_exfil_path` 路径检查。所有解析函数只处理内存字符串，不访问网络；非法分片或越界路径按 `E_VERIFY` 拒绝。

本段代码为后续心跳、上传与自检共用的纯函数。

```python
# slack_contact_lab.py 第 4/12 段：本地假令牌、Base64 与上传元数据工具

def fake_api_key() -> str:
    """生成仅用于 127.0.0.1 mock 的假 xoxb- 形态测试值，不含真实凭据。"""
    # 逐段拼接固定重复字符，形状满足上游第 78 行正则但绝不对应任何真实工作区
    return "xoxb-" + "1" * 13 + "-" + "2" * 13 + "-" + "a" * 24


def encode_bytes(data: bytes) -> str:
    """模拟 file_svc.encode_string / _encode_string：字节转标准 Base64 文本。"""
    return base64.b64encode(data).decode("ascii")


def decode_bytes(text: str) -> bytes:
    """模拟 file_svc.decode_bytes：标准 Base64 文本转字节；非法 Base64 按 E_VERIFY 拒绝。"""
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "invalid base64 payload") from exc


def encode_json(obj: Any) -> str:
    """把 JSON 对象序列化后再做 Base64，供上行 beacon/results 消息使用。"""
    return encode_bytes(json.dumps(obj, separators=(",", ":")).encode("utf-8"))


def decode_json_b64(text: str) -> Any:
    """把 Base64 文本解成 JSON 对象；解码或反序列化失败按 E_VERIFY 拒绝。"""
    raw = decode_bytes(text)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "invalid JSON in base64 payload") from exc


def split_message(text: str) -> list[str]:
    """按上游固定的 ' | ' 切分消息 text，返回各段；首段用于类型前缀匹配。"""
    return text.split(SEPARATOR)


def prefix_matches(comm_type: str, first_segment: str) -> bool:
    """复现 _get_raw_slack_data 的首段子串过滤；注意它不是精确前缀比较。"""
    return comm_type in first_segment


def wait_for_paw_match(comm_type: str, paw: str, first_segment: str) -> bool:
    """复现 _wait_for_paw 的精确比较：'{comm_type}-{paw}' 必须等于首段。"""
    return "{}-{}".format(comm_type, paw) == first_segment


def parse_upload_metadata(metadata: str, filename_field: str) -> dict[str, Any]:
    """解析上传消息的 metadata 段与首段，返回 paw/upload_id/filename/curr/total。"""
    # 上游 handle_uploads 把 metadata 按 ':' 拆成至少 5 段，首段按 '-' 拆取第 2 段作 paw
    parts = metadata.split(":")
    paw_parts = filename_field.split("-")
    if len(paw_parts) < 2 or len(parts) < 5:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload metadata segments insufficient")
    paw = paw_parts[1]
    upload_id = parts[1]
    filename = decode_bytes(parts[2]).decode("utf-8")
    try:
        curr_chunk = int(parts[3])
        total_chunks = int(parts[4])
    except ValueError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload chunk index not integer") from exc
    # 与 D02 分片上限对齐：1 起始、总数有限、当前片不超过总数
    if not (1 <= curr_chunk <= total_chunks <= MAX_UPLOAD_CHUNKS):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload chunk index out of range")
    if not PAW_RE.fullmatch(paw) or not ID_RE.fullmatch(upload_id):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload paw or id invalid")
    if "/" in filename or "\\" in filename or ".." in filename or not filename:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload filename unsafe")
    return {"paw": paw, "upload_id": upload_id, "filename": filename,
            "curr_chunk": curr_chunk, "total_chunks": total_chunks}


def safe_exfil_path(paw: str) -> str:
    """复现上游 os.path.normpath('/'+paw).lstrip('/') 并拒绝路径穿越。"""
    if not PAW_RE.fullmatch(paw) or ".." in paw:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "unsafe paw for exfil directory")
    # 归一化后再确认不含分隔符或父目录引用，避免写到工作目录之外
    created = os.path.normpath("/" + paw).lstrip("/")
    if not created or "/" in created or "\\" in created or created.startswith("."):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "exfil directory escaped workspace")
    return created
```
条件：见卡头前提；`fake_api_key()` 只构造本地假值，任何真实密钥不得传入；解析失败抛 `E_VERIFY`。
检测/噪声：无独立行为，随主流程（自检、心跳、上传解析）触发；不产生网络或文件可观测事件。

### 5. 回环 mock Slack Web API 服务

本段实现 `MockSlackState` 与 `MockSlackServer`，只在 `127.0.0.1:<LOCAL_PORT>` 提供 `conversations.history`、`chat.postMessage`、`files.upload`、`chat.delete` 与 `url_private` 下载五个端点，内存保存消息、文件与 `audit` 调用序列。请求需带 `Authorization: Bearer <测试值>` 与目标频道一致；绑定失败按 `E_PERM` 退出。

本段代码是 `--run` 模式的本地替身服务，不访问任何外部服务。

```python
# slack_contact_lab.py 第 5/12 段：回环 mock Slack Web API 服务

class MockSlackState:
    """保存 mock 私有频道的内存消息、上传文件正文与按时间排序的 API 审计记录。"""

    def __init__(self, key: str, channel: str, bot_id: str, base_url: str, local_port: int):
        self.key = key              # 本地假令牌共享值，仅用于 Bearer 校验
        self.channel = channel      # 测试频道占位 ID
        self.bot_id = bot_id        # 测试机器人占位 ID，用于区分服务下行消息
        self.base_url = base_url    # 仅 127.0.0.1 的 mock 基址
        self.local_port = local_port
        self.messages: list[dict[str, Any]] = []
        self.files: dict[str, dict[str, str]] = {}
        self.audit: list[str] = []
        self.seq = 0

    def _next_ts(self) -> str:
        """生成 Slack 风格的浮点时间戳字符串，供 conversations.history 的 oldest 过滤。"""
        return "{:.6f}".format(time.time())

    def _next_id(self, prefix: str) -> str:
        """生成本轮内存唯一 ID，仅在同一进程内有效。"""
        self.seq += 1
        return "{}{:06d}".format(prefix, self.seq)

    def seed_message(self, text: str, *, bot_id: Optional[str] = None,
                     files: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
        """向测试频道预置一条 agent 上行消息（无 bot_id），模拟 Slack 历史中的一条记录。"""
        msg: dict[str, Any] = {"ts": self._next_ts(), "text": text, "files": files or []}
        if bot_id is not None:
            msg["bot_id"] = bot_id
        self.messages.append(msg)
        return msg

    def seed_upload(self, paw: str, upload_id: str, filename: str,
                    curr_chunk: int, total_chunks: int, chunk_bytes: bytes) -> dict[str, Any]:
        """按服务端解析代码反推的布局预置一条上传分片消息与对应 url_private 文件。"""
        file_id = self._next_id("F")
        # text 首段必须既含 'upload' 又让 '-' 拆分的第 2 段为 paw，见 handle_uploads
        first = "upload-{}".format(paw)
        b64_name = encode_bytes(filename.encode("utf-8"))
        meta = "upload:{}:{}:{}:{}".format(upload_id, b64_name, curr_chunk, total_chunks)
        self.files[file_id] = {"content": encode_bytes(chunk_bytes),
                               "comment": "{} | {}".format(first, meta), "name": filename}
        return self.seed_message("{} | {}".format(first, meta),
                                 files=[{"id": file_id,
                                         "url_private": "{}/files/{}".format(self.base_url, file_id)}])

    def history(self, channel: str, oldest: float) -> list[dict[str, Any]]:
        """返回 oldest 窗口内频道消息；模拟上游 conversations.history?oldest=now-60。"""
        self.audit.append("conversations.history(channel={},oldest={})".format(channel, int(oldest)))
        emit_log("INFO", "mock.history", 0, "history query window=60s",
                 remote_addr="127.0.0.1:{}".format(self.local_port))
        return [dict(m) for m in self.messages if float(m["ts"]) >= oldest]

    def post_message(self, channel: str, text: str) -> dict[str, Any]:
        """记录 chat.postMessage 下行的 instructions-<paw> 消息并标记为本机器人发出。"""
        msg = {"ts": self._next_ts(), "text": text, "bot_id": self.bot_id, "files": []}
        self.messages.append(msg)
        self.audit.append("chat.postMessage(channel={},prefix={})".format(channel, split_message(text)[0]))
        emit_log("INFO", "mock.post", 0, "message posted prefix={}".format(split_message(text)[0]),
                 bytes_=len(text.encode("utf-8")),
                 remote_addr="127.0.0.1:{}".format(self.local_port))
        return {"ok": True, "channel": channel, "ts": msg["ts"], "message": msg}

    def upload_file(self, channel: str, comment: str, content: str) -> dict[str, Any]:
        """记录 files.upload 下行的载荷文件，返回可供 _fetch_content 读取的 url_private。"""
        file_id = self._next_id("F")
        self.files[file_id] = {"content": content, "comment": comment, "name": "payload"}
        msg = {"ts": self._next_ts(), "text": comment, "bot_id": self.bot_id,
               "files": [{"id": file_id,
                          "url_private": "{}/files/{}".format(self.base_url, file_id)}]}
        self.messages.append(msg)
        self.audit.append("files.upload(channel={},initial_comment={})".format(channel, comment))
        emit_log("INFO", "mock.upload", 0, "file uploaded comment={}".format(comment),
                 bytes_=len(content.encode("utf-8")),
                 remote_addr="127.0.0.1:{}".format(self.local_port))
        return {"ok": True, "file": {"id": file_id, "name": "payload",
                                     "url_private": "{}/files/{}".format(self.base_url, file_id)}}

    def delete_message(self, channel: str, ts: str) -> None:
        """按 ts 删除频道消息并记入审计，体现上游读后即删的痕迹。"""
        self.messages = [m for m in self.messages if m["ts"] != ts]
        self.audit.append("chat.delete(channel={},ts={})".format(channel, ts))
        emit_log("INFO", "mock.delete", 0, "message deleted by ts",
                 remote_addr="127.0.0.1:{}".format(self.local_port))
```
```python
# slack_contact_lab.py 第 5/12 段（续）：MockSlackServer 回环路由服务
class MockSlackServer:
    """aiohttp 回环 Web API 服务器，接受 Bearer 假令牌并映射上游五个 Slack 端点。"""

    def __init__(self, state: MockSlackState):
        self.state = state
        self._runner: Any = None
        self._site: Any = None

    async def start(self) -> None:
        """绑定 127.0.0.1:<LOCAL_PORT> 并注册 mock 端点；绑定失败按 E_PERM 退出。"""
        aiohttp = _import_aiohttp()
        app = aiohttp.web.Application()
        app.router.add_get("/api/conversations.history", self._history)
        app.router.add_post("/api/chat.postMessage", self._post_message)
        app.router.add_post("/api/files.upload", self._upload)
        app.router.add_post("/api/chat.delete", self._delete)
        app.router.add_get("/files/{file_id}", self._content)
        self._runner = aiohttp.web.AppRunner(app)
        await self._runner.setup()
        self._site = aiohttp.web.TCPSite(self._runner, "127.0.0.1", self.state.local_port)
        try:
            await self._site.start()
        except OSError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "loopback bind failed or port in use") from exc
        emit_log("INFO", "mock.start", 0, "local mock Slack Web API listening on 127.0.0.1:{}".format(
            self.state.local_port), remote_addr="127.0.0.1:{}".format(self.state.local_port))

    async def stop(self) -> None:
        """清理回环监听与 AppRunner，供 finally 块调用。"""
        if self._site is not None:
            await self._site.stop()
            self._site = None
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    def _auth_error(self, request: Any, aiohttp: Any) -> Optional[Any]:
        """核对 Authorization: Bearer <假测试值>；不符时返回 401 JSON 响应。"""
        expected = "Bearer " + self.state.key
        if request.headers.get("Authorization") != expected:
            return aiohttp.web.json_response({"ok": False, "error": "invalid_auth"}, status=401)
        return None

    async def _history(self, request: Any) -> Any:
        """GET /api/conversations.history：按 channel 与 oldest 秒级窗口返回消息。"""
        aiohttp = _import_aiohttp()
        err = self._auth_error(request, aiohttp)
        if err is not None:
            return err
        channel = request.query.get("channel", "")
        if channel != self.state.channel:
            return aiohttp.web.json_response({"ok": False, "error": "channel_not_found"}, status=400)
        # oldest 为 float 时间戳；缺失时退化为 0，仅用于对照实验
        oldest = float(request.query.get("oldest", "0"))
        emit_log("DEBUG", "slack.history", 0, "conversations.history fetched",
                 bytes_=len(json.dumps(self.state.messages).encode("utf-8")))
        return aiohttp.web.json_response({"ok": True, "messages": self.state.history(channel, oldest)})

    async def _post_message(self, request: Any) -> Any:
        """POST /api/chat.postMessage：接收 JSON 表单并写入频道，返回 ok 与 ts。"""
        aiohttp = _import_aiohttp()
        err = self._auth_error(request, aiohttp)
        if err is not None:
            return err
        try:
            body = await request.json()
        except ValueError:
            return aiohttp.web.json_response({"ok": False, "error": "invalid_json"}, status=400)
        if body.get("channel") != self.state.channel:
            return aiohttp.web.json_response({"ok": False, "error": "channel_not_found"}, status=400)
        return aiohttp.web.json_response(self.state.post_message(body["channel"], body["text"]))

    async def _upload(self, request: Any) -> Any:
        """POST /api/files.upload：读取 channels/initial_comment/content 表单项并存文件。"""
        aiohttp = _import_aiohttp()
        err = self._auth_error(request, aiohttp)
        if err is not None:
            return err
        form = await request.post()
        channel = str(form.get("channels", "")).split(",")[0]
        comment = str(form.get("initial_comment", ""))
        content = str(form.get("content", form.get("file", "")))
        if channel != self.state.channel:
            return aiohttp.web.json_response({"ok": False, "error": "channel_not_found"}, status=400)
        return aiohttp.web.json_response(self.state.upload_file(channel, comment, content))

    async def _delete(self, request: Any) -> Any:
        """POST /api/chat.delete：按 channel 与 ts 删除消息，返回 ok。"""
        aiohttp = _import_aiohttp()
        err = self._auth_error(request, aiohttp)
        if err is not None:
            return err
        form = await request.post()
        if str(form.get("channel", "")) != self.state.channel:
            return aiohttp.web.json_response({"ok": False, "error": "channel_not_found"}, status=400)
        self.state.delete_message(self.state.channel, str(form.get("ts", "")))
        return aiohttp.web.json_response({"ok": True})

    async def _content(self, request: Any) -> Any:
        """GET /files/{file_id}：返回 files.upload 或上传分片的 Base64 正文文本。"""
        aiohttp = _import_aiohttp()
        err = self._auth_error(request, aiohttp)
        if err is not None:
            return err
        # 从路径参数取文件 ID，只查内存字典不读磁盘
        file_id = request.match_info["file_id"]
        item = self.state.files.get(file_id)
        if item is None:
            return aiohttp.web.json_response({"ok": False, "error": "not_found"}, status=404)
        # 返回 Base64 正文文本，供 _fetch_content/get_uploads 解码
        emit_log("DEBUG", "mock.content", 0, "private file content fetched",
                 bytes_=len(item["content"].encode("utf-8")))
        return aiohttp.web.Response(text=item["content"], content_type="text/plain")
```
条件：见卡头前提；`MockSlackServer.start()` 仅绑定 `127.0.0.1:<LOCAL_PORT>`，不接受非本机地址配置；`Authorization` 使用本地假值。
检测/噪声：`--run` 产生本机回环 TCP 连接与五个 Slack 端点路径，以及 `mock.history`/`mock.post`/`mock.upload`/`mock.delete`/`mock.content` 日志；`audit` 列表记录“60 秒窗口查询→读后删除→下行发送”的完整顺序。

### 6. api_access 与 HTTP 客户端封装

本段复现上游 `api_access` 装饰器：每次 API 调用新建 `aiohttp.ClientSession`，设置 `Authorization: Bearer <测试值>` 与 `TCPConnector(ssl=False)`；`_fetch`/`_post`/`_post_form`/`_fetch_content` 统一限制目标必须属于本机 mock 基址，检查响应大小、`ok` 字段与 HTTP 状态，并按 D02 映射短码与退出码。

本段代码是 `Contact` 与回环 mock 之间的唯一网络层。

```python
# slack_contact_lab.py 第 6/12 段：api_access 与 HTTP 客户端封装

def _import_aiohttp() -> Any:
    """延迟导入 aiohttp：--selftest 只用标准库，缺少依赖时按 E_VERIFY 退出。"""
    try:
        import aiohttp  # type: ignore
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "aiohttp is required for --run") from exc
    return aiohttp


def _map_http_status(status: int) -> tuple[int, str]:
    """把 mock HTTP 状态码映射到 D02 退出码与错误短码。"""
    # 401/403 属权限类；429 与 5xx 属远端不可用类；其余 4xx 归校验失败
    if status == 401:
        return EXIT_PERM, "E_AUTH"
    if status == 403:
        return EXIT_PERM, "E_PERM"
    if status == 429:
        return EXIT_NET, "E_RATE_LIMIT"
    if status >= 500:
        return EXIT_NET, "E_INTERNAL"
    return EXIT_VERIFY, "E_VERIFY"


def api_access(func: Callable[..., Any]) -> Callable[..., Any]:
    """复现上游 api_access：为每次调用新建带 Bearer 头的会话并在退出时关闭。"""

    async def process(*args: Any, **kwargs: Any) -> Any:
        # args[0] 为 Contact 实例；与上游一致从 self.key 读取 Bearer 值
        contact = args[0]
        aiohttp = _import_aiohttp()
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT)
        headers = dict(Authorization="Bearer {}".format(contact.key))
        # ssl=False 对照上游 TCPConnector(verify_ssl=False)；本卡实际仅走回环 http
        connector = aiohttp.TCPConnector(ssl=False)
        async with aiohttp.ClientSession(headers=headers, timeout=timeout,
                                         connector=connector) as session:
            kwargs["session"] = session
            return await func(*args, **kwargs)

    return process


class _ApiClient:
    """只访问本机 mock 基址的 HTTP 请求辅助类，集中处理 URL 白名单与错误映射。"""

    def __init__(self, base_url: str, local_port: int):
        self.base_url = base_url.rstrip("/")  # 形如 http://127.0.0.1:8080
        self.local_port = local_port

    def _check_url(self, url: str) -> None:
        """拒绝任何非本机 mock 的目标 URL，防止把 Bearer 测试值发往外部地址。"""
        if not url.startswith(self.base_url + "/"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "request target is not local mock service")

    async def _request(self, method: str, url: str, session: Any, *,
                       json_body: Optional[dict[str, Any]] = None,
                       form_body: Optional[dict[str, Any]] = None,
                       event: str = "http.request") -> str:
        """执行一次请求，校验响应大小、HTTP 状态与 JSON ok 字段并返回文本。"""
        self._check_url(url)
        started = time.monotonic()
        try:
            # 按调用形态选择 JSON 或表单提交，与上游 _post/_post_form 对齐
            if json_body is not None:
                cm = session.post(url, json=json_body)
            elif form_body is not None:
                cm = session.post(url, data=form_body)
            else:
                cm = session.get(url)
            async with cm as response:
                body = await response.text()
                elapsed = int((time.monotonic() - started) * 1000)
                # 响应体超限按 E_FRAME 截断处理，避免异常放大
                if len(body.encode("utf-8")) > MAX_HTTP_BODY:
                    raise CardError(EXIT_VERIFY, "E_FRAME", "mock response exceeds 1 MiB")
                if response.status >= 400:
                    code, short = _map_http_status(response.status)
                    raise CardError(code, short, "mock HTTP status {}".format(response.status))
                emit_log("DEBUG", event, 0, "mock request ok status={}".format(response.status),
                         bytes_=len(body.encode("utf-8")), duration_ms=elapsed,
                         remote_addr="127.0.0.1:{}".format(self.local_port))
                return body
        except (CardError, asyncio.TimeoutError):
            raise
        except aiohttp_client_error() as exc:
            # 连接被拒、重置等客户端错误统一映射 E_NET(2)
            raise CardError(EXIT_NET, "E_NET", "mock connection failed: {}".format(type(exc).__name__)) from exc

    async def fetch_json(self, url: str, session: Any) -> Any:
        """GET 并解析 mock JSON 响应；ok=false 或结构非法按 E_VERIFY 拒绝。"""
        text = await self._request("GET", url, session, event="slack.history")
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "mock response is not JSON") from exc
        if not isinstance(data, dict) or data.get("ok") is not True:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "mock response ok is not true")
        return data

    async def post_json(self, url: str, body: dict[str, Any], session: Any) -> Any:
        """向 mock 端点 POST JSON 并返回解析后的响应对象。"""
        text = await self._request("POST", url, session, json_body=body, event="slack.post")
        try:
            return json.loads(text)
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "mock post response is not JSON") from exc

    async def post_form(self, url: str, body: dict[str, Any], session: Any) -> Any:
        """向 mock 端点 POST 表单并返回解析后的响应对象。"""
        text = await self._request("POST", url, session, form_body=body, event="slack.delete")
        try:
            return json.loads(text)
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "mock form response is not JSON") from exc

    async def fetch_text(self, url: str, session: Any) -> str:
        """GET url_private 下载 Base64 文本；仅允许本机 mock 基址。"""
        return await self._request("GET", url, session, event="slack.content")


def aiohttp_client_error() -> tuple[type[Exception], ...]:
    """返回 aiohttp 客户端异常类型元组；延迟求值避免 --selftest 导入 aiohttp。"""
    aiohttp = _import_aiohttp()
    return (aiohttp.ClientError, OSError)
```
条件：见卡头前提；`--run` 需 `aiohttp==3.14.4`；每个请求的目标 URL 必须以 `http://127.0.0.1:<LOCAL_PORT>/` 开头，否则按 `E_VERIFY` 拒绝。
检测/噪声：每次调用新建 TCP 连接并发送 `Authorization: Bearer <测试值>`，在回环抓包或代理日志中可见短连接、`/api/conversations.history?channel=...&oldest=...`、`/api/chat.postMessage`、`/api/files.upload`、`/api/chat.delete` 与 `/files/<id>` 路径；真实 Slack 场景中的 `verify_ssl=False` 行为见「对应检测观测」。

### 7. Contact 骨架、SlackUpload 与启动轮询

本段定义 `Contact` 与嵌套类 `SlackUpload`：`__init__` 取 `file_svc`/`contact_svc` 并初始化 `pending_uploads`；`start` 先 `valid_config` 用 `xoxb-` 正则校验，通过后读取三个 `app.contact.slack.*` 配置并创建 `slack_operation_loop` 任务；`slack_operation_loop` 固定按 `results → beacon → upload` 顺序每轮处理一次并休眠 `<POLL_INTERVAL>`。

本段代码保留上游方法名与调用顺序，仅为离线实验加入轮次上限与轮次钩子。

```python
# slack_contact_lab.py 第 7/12 段：Contact 骨架、SlackUpload 与启动轮询

class Contact:
    """对照 upstream Contact(BaseWorld) 的 Slack 接触点，仅连接本机 mock 服务。"""

    class SlackUpload:
        """以定长槽位保存单个上传任务的全部分片，齐套后一次性拼接导出。"""

        def __init__(self, upload_id: str, filename: str, num_chunks: int):
            self.upload_id = upload_id
            self.filename = filename
            self.chunks: list[Optional[bytes]] = [None] * num_chunks
            self.required_chunks = num_chunks
            self.completed_chunks = 0
            self.exported = False

        def add_chunk(self, chunk_index: int, contents: bytes) -> None:
            """写入一个分片；槽位越界或已有内容时不覆盖，避免重复片计数错乱。"""
            if 0 <= chunk_index < len(self.chunks) and self.chunks[chunk_index] is None:
                self.chunks[chunk_index] = contents
                self.completed_chunks += 1

        def is_complete(self) -> bool:
            """判断全部分片是否已到齐，供 _ready_to_export 使用。"""
            return self.completed_chunks == self.required_chunks

        def export_contents(self) -> bytes:
            """标记已导出并按槽位顺序拼接字节；调用方只应调用一次。"""
            self.exported = True
            return b"".join(c for c in self.chunks if c is not None)

    def __init__(self, services: dict[str, Any], *, api_base: str, local_port: int,
                 config: dict[str, str], poll_interval: int,
                 max_rounds: Optional[int] = None,
                 round_hook: Optional[Callable[[int], Any]] = None):
        # 与上游一致从服务字典取 file_svc 与 contact_svc，避免耦合具体测试桩
        self.name = "slack"
        self.description = "Use slack for C2"
        self.file_svc = services.get("file_svc")
        self.contact_svc = services.get("contact_svc")
        self.key = ""
        self.channelid = ""
        self.botid = ""
        # 按 paw 分组保存进行中的上传：paw -> upload_id -> SlackUpload
        self.pending_uploads: dict[str, dict[str, Contact.SlackUpload]] = defaultdict(dict)
        self._config = dict(config)
        self._client = _ApiClient(api_base, local_port)
        self.poll_interval = poll_interval
        self.max_rounds = max_rounds
        self.round_hook = round_hook
        self.loop_task: Optional[asyncio.Task[Any]] = None
        self.rounds_done = 0

    def get_config(self, name: str, default: str = "") -> str:
        """模拟 BaseWorld.get_config：从注入的 app.contact.slack.* 字典读取配置。"""
        return self._config.get(name, default)

    async def valid_config(self) -> bool:
        """复现上游 L77–78：用 xoxb- 正则匹配 api_key，匹配成功才启动轮询。"""
        pattern = re.compile(pattern=SLACK_TOKEN_PATTERN)
        return bool(pattern.match(self.get_config("app.contact.slack.api_key", "")))

    async def start(self) -> None:
        """校验配置后读取三个配置键并创建 slack_operation_loop 后台任务。"""
        if await self.valid_config():
            # 与上游 L64–66 一致，只在校验通过后赋值
            self.key = self.get_config("app.contact.slack.api_key")
            self.channelid = self.get_config("app.contact.slack.channel_id")
            self.botid = self.get_config("app.contact.slack.bot_id")
            self.loop_task = asyncio.get_event_loop().create_task(self.slack_operation_loop())
            emit_log("INFO", "contact.start", 0, "slack contact loop started")
        else:
            # 上游校验失败静默不启动；本卡记 INFO 便于离线观察失败分支
            emit_log("INFO", "contact.start", 0,
                     "invalid slack api key format; contact loop not started")

    async def _one_round(self) -> None:
        """执行单轮固定顺序：results 心跳、beacon 心跳、上传分片处理。"""
        await self.handle_beacons(await self.get_results())
        await self.handle_beacons(await self.get_beacons())
        await self.handle_uploads(await self.get_uploads())

    async def slack_operation_loop(self) -> None:
        """无限轮询循环；实验模式在 max_rounds 轮后退出并记 poll.done。"""
        while True:
            await self._one_round()
            self.rounds_done += 1
            # 轮次钩子由实验驱动注入，用于核对下行消息并预置下一轮上行
            if self.round_hook is not None:
                await self.round_hook(self.rounds_done)
            if self.max_rounds is not None and self.rounds_done >= self.max_rounds:
                emit_log("INFO", "poll.done", 0,
                         "operation loop finished rounds={}".format(self.rounds_done))
                return
            await asyncio.sleep(self.poll_interval)
```
条件：见卡头前提；`api_key` 格式不符时 `start()` 不创建任务、不访问 mock 服务；`max_rounds=None` 时与上游一致无限循环。
检测/噪声：`contact.start` 日志标识是否进入轮询；`poll.done` 表示实验轮次结束；后台任务本身不产生外部网络流量，请求由后续段落触发。

### 8. 上行消息读取、过滤与读后删除

本段实现 `_get_slack`（`conversations.history?channel=...&oldest=now-60`）、`_get_raw_slack_data` 的 `bot_id` 与首段子串过滤、`_get_raw_slack_data_and_delete`（逐条 `chat.delete`）、`_get_slack_data` 与 `_get_slack_content` 的竖线切分，以及 `get_results`/`get_beacons`/`get_uploads` 三个入口；每个入口捕获异常并记录 ERROR 后返回空列表，与上游一致。

本段代码对应上游第 91–117、141–151、215–244 行。

```python
# slack_contact_lab.py 第 8/12 段：上行消息读取、过滤与读后删除

    @api_access
    async def _get_slack(self, session: Any) -> list[dict[str, Any]]:
        """查询最近 60 秒频道消息；URL 查询参数与上游 L243 完全一致，仅主机换成回环 mock。"""
        url = self._client.base_url + "/api/conversations.history?channel={0}&oldest={1}".format(
            self.channelid, int(time.time() - HISTORY_WINDOW_SECONDS))
        data = await self._client.fetch_json(url, session)
        return data["messages"]

    async def _get_raw_slack_data(self, comm_type: str) -> list[dict[str, Any]]:
        """按首段子串与 bot_id 过滤消息；无 bot_id 视为 agent 发出，bot_id 须等于本机器人。"""
        raw = await self._get_slack()
        matched = []
        for message in raw:
            first = split_message(message.get("text", ""))[0]
            if not prefix_matches(comm_type, first):
                continue
            # 上游逻辑：(bot_id == self.botid) 或 (不含 bot_id 键)，其余机器人消息忽略
            is_own_bot = ("bot_id" in message and message["bot_id"] == self.botid)
            is_agent = ("bot_id" not in message)
            if is_own_bot or is_agent:
                matched.append(message)
        emit_log("INFO", "slack.filter", 0,
                 "filtered messages comm_type={} matched={}".format(comm_type, len(matched)))
        return matched

    @api_access
    async def _delete_slack_messages(self, timestamps: list[str], session: Any) -> None:
        """对每个 ts 逐条调用 chat.delete；不检查响应 ok 字段，与上游行为对齐。"""
        for ts in timestamps:
            body = dict(channel=self.channelid, ts=ts)
            await self._client.post_form(self._client.base_url + "/api/chat.delete", body, session)
            emit_log("INFO", "slack.delete", 0, "deleted message ts={}".format(ts))

    async def _get_raw_slack_data_and_delete(self, comm_type: str) -> list[dict[str, Any]]:
        """先取匹配消息，再按其 ts 删除，最后返回已读消息列表。"""
        data = await self._get_raw_slack_data(comm_type=comm_type)
        await self._delete_slack_messages(timestamps=[m["ts"] for m in data])
        return data

    async def _get_slack_data(self, comm_type: str) -> list[list[str]]:
        """返回每条 beacon/results 消息按 ' | ' 切分后的 [1:] 段列表。"""
        data = await self._get_raw_slack_data_and_delete(comm_type=comm_type)
        return [split_message(m["text"])[1:] for m in data]

    async def _get_slack_content(self, comm_type: str) -> list[list[str]]:
        """返回上传消息的三元组：[Base64 分片正文, metadata 段, 首段(paw 信息)]。"""
        data = await self._get_raw_slack_data_and_delete(comm_type=comm_type)
        out = []
        for message in data:
            # 只取第一个附件；缺 files 时按 E_VERIFY 由外层记录并跳过整批
            url = message["files"][0]["url_private"]
            parts = split_message(message["text"])
            content = await self._fetch_content(url)
            out.append([content, parts[1], parts[0]])
        return out

    @api_access
    async def _fetch_content(self, url: str, session: Any) -> str:
        """下载 url_private 指向的 Base64 文本；_ApiClient 会确认目标属于本机 mock。"""
        return await self._client.fetch_text(url, session)

    async def get_results(self) -> list[dict[str, Any]]:
        """读取 results 消息并解 Base64 JSON；失败记 ERROR 返回空列表。"""
        try:
            s = await self._get_slack_data(comm_type="results")
            return [decode_json_b64(g[0]) for g in s]
        except Exception as exc:
            emit_log("ERROR", "slack.results", EXIT_VERIFY, "retrieving results failed",
                     err="E_VERIFY: {}".format(type(exc).__name__))
            return []

    async def get_beacons(self) -> list[dict[str, Any]]:
        """读取 beacon 消息并解 Base64 JSON；失败记 ERROR 返回空列表。"""
        try:
            s = await self._get_slack_data(comm_type="beacon")
            return [decode_json_b64(g[0]) for g in s]
        except Exception as exc:
            emit_log("ERROR", "slack.beacons", EXIT_VERIFY, "retrieving beacons failed",
                     err="E_VERIFY: {}".format(type(exc).__name__))
            return []

    async def get_uploads(self) -> list[tuple[bytes, str, str]]:
        """读取上传分片返回 (分片字节, metadata 段, 首段)；失败记 ERROR 返回空列表。"""
        try:
            upload_slacks = await self._get_slack_content(comm_type="upload")
            return [(decode_bytes(g[0]), g[1], g[2]) for g in upload_slacks]
        except Exception as exc:
            emit_log("ERROR", "slack.uploads", EXIT_VERIFY, "receiving uploads failed",
                     err="E_VERIFY: {}".format(type(exc).__name__))
            return []
```
条件：见卡头前提；`url_private` 必须属于 `http://127.0.0.1:<LOCAL_PORT>/`，否则 `_ApiClient` 以 `E_VERIFY` 拒绝；`chat.delete` 在读完之后逐条发出。
检测/噪声：一轮内可见 `conversations.history?channel=<测试频道>&oldest=<NOW_MINUS_60>`、紧随匹配消息的 `chat.delete` 序列与可选 `/files/<id>` 下载；`slack.filter`/`slack.history`/`slack.delete` 日志与 `state.audit` 可直接对照“60 秒窗口查询 + 消息发送后即时删除”的检测特征。

### 9. 心跳处理与 chat.postMessage / files.upload 下行

本段实现 `handle_beacons` 的非 `results` 分支与下行发送链：`_send_instructions` 组装 `paw`/`sleep`/`watchdog`/`instructions` 响应并 Base64 编码，经 `_wait_for_paw` 去重后用 `chat.postMessage` 发 `instructions-<paw> | <base64>`；`_send_payloads` 逐条取载荷以 `files.upload` 发 `payloads-<paw>-<filename>`（`initial_comment` 同名字段）。发送异常按上游记 WARN 不中断轮询。

本段代码对应上游第 80–89、153–186、209–213、252–258、264–270、301–303 行。

```python
# slack_contact_lab.py 第 9/12 段：心跳处理与 chat.postMessage / files.upload 下行

    async def handle_beacons(self, beacons: list[dict[str, Any]]) -> None:
        """把 beacon/results 交给 contact_svc；只有非 results 心跳触发下行发送。"""
        for beacon in beacons:
            # 上游 L85：未显式指定 contact 时补为 'slack'
            beacon["contact"] = beacon.get("contact", self.name)
            agent, instructions = await self.contact_svc.handle_heartbeat(**beacon)
            if "results" not in beacon:
                await self._send_payloads(agent, instructions)
                await self._send_instructions(agent, instructions)

    async def _send_instructions(self, agent: Any, instructions: list[Any]) -> None:
        """组装心跳响应 JSON 并 Base64 编码，发往 instructions-<paw> 消息。"""
        response = dict(paw=agent.paw,
                        sleep=await agent.calculate_sleep(),
                        watchdog=agent.watchdog,
                        instructions=json.dumps([json.dumps(i.display) for i in instructions]))
        # 与上游 L158–160 一致：pending_contact 不同则附带 new_contact 切换提示
        if agent.pending_contact != agent.contact:
            response["new_contact"] = agent.pending_contact
            emit_log("INFO", "agent.switch", 0,
                     "agent switch from {} to {}".format(agent.contact, agent.pending_contact))
        text = self._encode_string(json.dumps(response).encode("utf-8"))
        await self._post_instructions(text, agent.paw)

    async def _post_instructions(self, text: str, paw: str) -> Any:
        """发送前用 _wait_for_paw 去重，命中则跳过，否则 chat.postMessage。"""
        try:
            if await self._wait_for_paw(paw, comm_type="instructions"):
                emit_log("INFO", "instruction.dedup", 0,
                         "instructions already present for paw={}".format(paw))
                return None
            body = self._build_slack_message(comm_type="instructions", paw=paw, data=text)
            response = await self._post_slack_message(body)
            emit_log("INFO", "instruction.post", 0,
                     "posted instructions-{} via chat.postMessage".format(paw),
                     bytes_=len(text.encode("utf-8")))
            return response
        except Exception as exc:
            # 上游 L170–171 记 WARNING 后继续轮询，不终止接触点
            emit_log("WARN", "instruction.post", EXIT_NET, "posting instructions failed",
                     err="E_NET: {}".format(type(exc).__name__))
            return None

    async def _send_payloads(self, agent: Any, instructions: list[Any]) -> None:
        """遍历指令的 payloads 列表，按文件名逐个上传到测试频道。"""
        for instruction in instructions:
            for payload in instruction.payloads:
                filename, payload_contents = await self._get_payload_content(payload, agent)
                await self._post_payloads(filename, payload_contents,
                                          "{}-{}".format(agent.paw, filename))

    async def _post_payloads(self, filename: str, payload_contents: bytes, paw: str) -> Any:
        """以 initial_comment='payloads-<paw>-<filename>' 上传 Base64 载荷。"""
        try:
            if await self._wait_for_paw(paw, comm_type="payloads"):
                emit_log("INFO", "payload.dedup", 0,
                         "payload already present for paw={}".format(paw))
                return None
            body = self._build_slack_content(comm_type="payloads", paw=paw,
                                             files=self._encode_string(payload_contents))
            response = await self._post_slack(body)
            emit_log("INFO", "payload.post", 0,
                     "uploaded payloads-{} via files.upload".format(paw),
                     bytes_=len(payload_contents))
            return response
        except Exception as exc:
            # 上游 L185–186 记 WARNING 后继续，不抛出
            emit_log("WARN", "payload.post", EXIT_NET, "posting payload failed",
                     err="E_NET: {}".format(type(exc).__name__))
            return None

    async def _get_payload_content(self, payload: str, beacon: Any) -> tuple[str, bytes]:
        """从 file_svc 读取普通或 special_payloads 内容，返回文件名与字节。"""
        if payload in self.file_svc.special_payloads:
            # 上游传的是 agent 对象；用 getattr 兼容 dict/agent 两种入参
            platform = (beacon.get("platform") if isinstance(beacon, dict)
                        else getattr(beacon, "platform", "linux"))
            generated = await self.file_svc.special_payloads[payload](
                dict(file=payload, platform=platform or "linux"))
            return generated, await self.file_svc.read_file(generated)
        return payload, await self.file_svc.read_file(payload)

    @api_access
    async def _post_slack(self, message_content: dict[str, Any], session: Any) -> Any:
        """POST /api/files.upload：表单字段 channels/initial_comment/content，与上游 L266 一致。"""
        return await self._client.post_form(self._client.base_url + "/api/files.upload",
                                            message_content, session)

    @api_access
    async def _post_slack_message(self, message_content: dict[str, Any], session: Any) -> Any:
        """POST /api/chat.postMessage：JSON 字段 channel/text，与上游 L270 一致。"""
        return await self._client.post_json(self._client.base_url + "/api/chat.postMessage",
                                            message_content, session)

    async def _wait_for_paw(self, paw: str, comm_type: str) -> bool:
        """再次拉取频道历史，若首段精确等于 '<comm_type>-<paw>' 则视为已下发。"""
        for message in await self._get_slack():
            first = split_message(message.get("text", ""))[0]
            if wait_for_paw_match(comm_type, paw, first):
                emit_log("INFO", "slack.dedup", 0,
                         "dedup hit for {}-{}".format(comm_type, paw))
                return True
        return False

    def _build_slack_content(self, comm_type: str, paw: str, files: str) -> dict[str, Any]:
        """构造 files.upload 表单：channels、initial_comment 与 Base64 content。"""
        return dict(channels=self.channelid,
                    initial_comment="{}-{}".format(comm_type, paw), content=files)

    def _build_slack_message(self, comm_type: str, paw: str, data: str) -> dict[str, Any]:
        """构造 chat.postMessage 的 JSON 体：text 为 '<comm_type>-<paw> | <data>'。"""
        return dict(channel=self.channelid, text="{}-{} | {}".format(comm_type, paw, data))

    def _build_slack_file(self, comm_type: str, paw: str, files: str) -> dict[str, Any]:
        """保留上游 L260–262 的旧表单构造器（使用 file 字段），当前下行走 _build_slack_content。"""
        return dict(channels=self.channelid,
                    initial_comment="{}-{}".format(comm_type, paw), file=files)

    @staticmethod
    def _encode_string(s: bytes) -> str:
        """复现上游 L301–303：把字节转 Base64 字符串，不写真实载荷内容到日志。"""
        return str(base64.b64encode(s), "utf-8")
```
条件：见卡头前提；`--run` 中 `handle_heartbeat` 由本地测试桩实现，不执行任何真实命令；`_wait_for_paw` 在发送前额外触发一次 `conversations.history`。
检测/噪声：下行产生 `chat.postMessage`（`instructions-<paw> | <base64>`）与 `files.upload`（`initial_comment='payloads-<paw>-<filename>'`）调用；`instruction.dedup`/`payload.dedup` 命中时无新消息创建；`_wait_for_paw` 使单轮 `conversations.history` 调用次数多于 3 次。

### 10. 上传分片合并与外带落盘

本段实现 `handle_uploads`、`_store_file_chunk`、`_ready_to_export` 与 `_submit_uploaded_file`：把 `metadata` 按 `:` 拆成 5 段、首段按 `-` 取 paw，按 1 起始片号写入 `SlackUpload` 定长槽，齐套且未导出时经 `file_svc` 写入 `./slack-lab-exfil/<paw>/<filename>-<upload_id[:10]>`。上游元数据不足时直接 `return`，本卡保留该行为并用 `safe_exfil_path` 拦住非法 paw。

本段代码对应上游第 119–139、188–207 行。

```python
# slack_contact_lab.py 第 10/12 段：上传分片合并与外带落盘

    async def handle_uploads(self, upload_slack_info: list[tuple[bytes, str, str]]) -> None:
        """逐片解析元数据与 paw，写入待合并缓冲，齐套后调用 _submit_uploaded_file。"""
        for upload in upload_slack_info:
            emit_log("INFO", "upload.recv", 0, "handling upload chunk")
            file_contents = upload[0]
            metadata = upload[1].split(":")
            paw_info = upload[2].split("-")
            # 与上游 L125–131 一致：段数不足记 ERROR 并直接 return（本轮剩余上传跳过）
            if len(paw_info) < 2 or len(metadata) < 5:
                emit_log("ERROR", "upload.recv", EXIT_VERIFY,
                         "parsing slack upload data failed: paw info not provided",
                         err="E_VERIFY: metadata segments insufficient")
                return
            paw = paw_info[1]
            upload_id = metadata[1]
            # 文件名第 3 段为 Base64，先解码为 UTF-8 文件名
            filename = self.file_svc.decode_bytes(metadata[2]).decode("utf-8")
            curr_chunk = int(metadata[3])
            num_chunks = int(metadata[4])
            emit_log("INFO", "upload.chunk", 0,
                     "received chunk {} of {} for paw={} upload_id={}".format(
                         curr_chunk, num_chunks, paw, upload_id),
                     bytes_=len(file_contents))
            await self._store_file_chunk(paw, upload_id, filename, file_contents,
                                         curr_chunk, num_chunks)
            if await self._ready_to_export(paw, upload_id):
                emit_log("INFO", "upload.complete", 0,
                         "upload {} complete for paw={}".format(upload_id, paw),
                         bytes_=sum(len(c or b"") for c in
                                    self.pending_uploads[paw][upload_id].chunks))
                await self._submit_uploaded_file(paw, upload_id)

    async def _store_file_chunk(self, paw: str, upload_id: str, filename: str,
                                contents: bytes, curr_chunk: int, total_chunks: int) -> None:
        """首次分片创建 SlackUpload，并按 curr_chunk-1 的 0 起始下标写入槽位。"""
        pending_upload = self.pending_uploads[paw].get(upload_id)
        if not pending_upload:
            # 上游 L191–193：新 upload_id 按给定 total_chunks 建定长槽
            pending_upload = self.SlackUpload(upload_id, filename, total_chunks)
            self.pending_uploads[paw][upload_id] = pending_upload
        pending_upload.add_chunk(curr_chunk - 1, contents)

    async def _ready_to_export(self, paw: str, upload_id: str) -> bool:
        """判断指定上传是否已齐套且未被导出，避免重复写盘。"""
        pending_upload = self.pending_uploads[paw].get(upload_id)
        return (pending_upload is not None and pending_upload.is_complete()
                and not pending_upload.exported)

    async def _submit_uploaded_file(self, paw: str, upload_id: str) -> None:
        """合并分片并通过 file_svc 写入外带子目录；paw 非法时按 E_VERIFY 拒绝。"""
        upload_info = self.pending_uploads[paw].get(upload_id)
        if upload_info is not None:
            created_dir = safe_exfil_path(paw)
            saveto_dir = await self.file_svc.create_exfil_sub_directory(dir_name=created_dir)
            unique_filename = "".join([upload_info.filename, "-", upload_id[0:10]])
            await self.file_svc.save_file(unique_filename, upload_info.export_contents(), saveto_dir)
            emit_log("INFO", "upload.complete", 0,
                     "uploaded file saved for paw {}".format(paw),
                     bytes_=sum(len(c or b"") for c in upload_info.chunks))
```
条件：见卡头前提；上传消息首段须含 `upload` 且按 `-` 拆分的第 2 段为 `<AGENT_PAW>`；元数据第二项须为 `upload:<id>:<Base64 文件名>:<起始 1 的片号>:<总片数>`；`paw` 只允许 `PAW_RE` 字符集。
检测/噪声：`/files/<id>` 下载与 `chat.delete` 成对出现；合并完成后 `./slack-lab-exfil/<paw>/<filename>-<upload_id[:10]>` 落盘（Windows 可见 Sysmon 11 FileCreate，Linux 可见文件创建审计）；`upload.chunk`/`upload.complete` 日志仅记片号与字节数，不写分片正文。

### 11. 本地测试桩与轮次钩子

本段提供 `FakeFileSvc`、`Instruction`、`FakeAgent`、`FakeContactSvc` 与 `lab_hook`：测试桩只提供演示载荷、固定测试指令和结果接收，不执行系统命令；`lab_hook` 在首轮后核对 `chat.postMessage` 与 `files.upload` 已发生，按服务端解析布局反推并预置 `results` 消息、两片上传分片与第二个 `beacon`，从而在次轮同时验证读后删除、分片合并与 `_wait_for_paw` 去重。

本段代码是离线复现的 agent 侧替身，不是上游客户端源码。

```python
# slack_contact_lab.py 第 11/12 段：本地测试桩与轮次钩子

EXFIL_ROOT = Path("./slack-lab-exfil")  # 仅保存演示分片拼接结果的本地目录


class FakeFileSvc:
    """file_svc 替身：Base64 编解码、内置演示载荷读取与外带文件落盘。"""

    def __init__(self):
        # 与上游 special_payloads 字典同名；本卡不生成任何可执行载荷
        self.special_payloads: dict[str, Callable[..., Any]] = {}
        self._files = {"cskf-demo-payload.bin": b"cskf-demo-payload-content"}

    async def read_file(self, name: str) -> bytes:
        """按文件名返回内置演示字节；不存在按 E_NOT_FOUND(1) 拒绝。"""
        if name not in self._files:
            raise CardError(EXIT_ARG, "E_NOT_FOUND", "demo payload not found")
        return self._files[name]

    def decode_bytes(self, text: str) -> bytes:
        """复现 file_svc.decode_bytes：标准 Base64 解码，非法输入按 E_VERIFY 拒绝。"""
        return decode_bytes(text)

    def encode_string(self, data: bytes) -> str:
        """复现 file_svc.encode_string：字节转 Base64 文本。"""
        return encode_bytes(data)

    async def create_exfil_sub_directory(self, dir_name: str) -> str:
        """在 EXFIL_ROOT 下按 paw 创建外带子目录，返回目录字符串。"""
        # 再次归一化，防止 dir_name 含分隔符或父目录引用
        target = EXFIL_ROOT / safe_exfil_path(dir_name)
        target.mkdir(parents=True, exist_ok=True)
        return str(target)

    async def save_file(self, filename: str, contents: bytes, saveto_dir: str) -> None:
        """把合并后的演示内容写到外带目录；路径越界按 E_VERIFY，写被拒按 E_PERM。"""
        base = Path(saveto_dir).resolve()
        root = EXFIL_ROOT.resolve()
        if base != root and root not in base.parents:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "exfil directory escaped workspace")
        if not filename or any(sep in filename for sep in ("/", "\\", "..")):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "exfil filename unsafe")
        try:
            (base / filename).write_bytes(contents)
        except OSError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "exfil file write denied") from exc
        emit_log("INFO", "upload.complete", 0,
                 "saved exfil file bytes={}".format(len(contents)), bytes_=len(contents))


class Instruction:
    """最小指令对象：display 供 _send_instructions 序列化，payloads 供 _send_payloads 取文件。"""

    def __init__(self, ident: str, command: str, payloads: list[str]):
        self.display = {"id": ident, "command": command,
                        "executor": "sh", "payloads": list(payloads)}
        self.payloads = list(payloads)


class FakeAgent:
    """最小 agent 对象：提供 paw、watchdog、contact、pending_contact 与 calculate_sleep。"""

    def __init__(self, paw: str, contact: str = "slack", watchdog: int = 0,
                 pending_contact: str = "slack", sleep_min: int = 1):
        self.paw = paw
        self.contact = contact
        self.pending_contact = pending_contact
        self.watchdog = watchdog
        self.sleep_min = sleep_min

    async def calculate_sleep(self) -> int:
        """返回固定测试心跳间隔秒数；不查询真实 agent 配置。"""
        return self.sleep_min


class FakeContactSvc:
    """contact_svc 替身：校验 paw、保存 results 并返回固定测试指令，不执行任何命令。"""

    def __init__(self, file_svc: FakeFileSvc, agent_paw: str):
        self.file_svc = file_svc
        self.agent_paw = agent_paw
        self.agents: dict[str, FakeAgent] = {}
        self.results_seen: list[dict[str, Any]] = []

    async def handle_heartbeat(self, **beacon: Any) -> tuple[FakeAgent, list[Instruction]]:
        """按 results 是否存在分支：结果心跳收下 results，普通心跳返回一条测试指令。"""
        paw = beacon.get("paw", "")
        if paw != self.agent_paw:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "unexpected agent paw in heartbeat")
        agent = self.agents.setdefault(paw, FakeAgent(paw))
        if "results" in beacon:
            # 结果心跳由 _send_instructions 处理空指令，但 handle_beacons 不会触发下行
            self.results_seen.extend(beacon["results"])
            emit_log("INFO", "heartbeat.results", 0,
                     "results accepted count={}".format(len(beacon["results"])),
                     task_id="0f1e2d3c4b5a6978")
            return agent, []
        emit_log("INFO", "heartbeat.beacon", 0,
                 "beacon accepted contact={}".format(beacon.get("contact", "slack")))
        return agent, [Instruction("0f1e2d3c4b5a6978", "cskf-demo-cmd",
                                   ["cskf-demo-payload.bin"])]


async def lab_hook(round_no: int, *, state: MockSlackState, cfg: dict[str, Any]) -> None:
    """在每轮结束后校验下行并按服务端格式反推注入下一轮上行消息。"""
    paw = cfg["agent_paw"]
    if round_no == 1:
        # 首轮必须出现 chat.postMessage 与 files.upload 两类下行 API
        if "chat.postMessage" not in "\n".join(state.audit) or "files.upload" not in "\n".join(state.audit):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "downlink API sequence incomplete")
        # 注入 results、两片上传与第二个 beacon；保留 instructions-<paw> 供次轮去重
        results = [{"id": "0f1e2d3c4b5a6978", "output": "cskf-demo-output", "status": 0}]
        state.seed_message("cskf-results-{} | {}".format(paw, encode_json(results)))
        state.seed_upload(paw, "up1deadbeef", "lab-upload.txt", 1, 2, b"cskf-upload-")
        state.seed_upload(paw, "up1deadbeef", "lab-upload.txt", 2, 2, b"part-two-contents")
        profile = {"paw": paw, "platform": "linux", "contact": "slack"}
        state.seed_message("cskf-beacon-{} | {}".format(paw, encode_json(profile)))
        emit_log("INFO", "agent.push", 0, "seeded results, 2 upload chunks and second beacon")
    elif round_no >= 2:
        # 次轮应读完所有上行消息，并因同名首段命中 _wait_for_paw 去重
        remaining = [split_message(m.get("text", ""))[0] for m in state.messages
                     if "bot_id" not in m]
        if remaining:
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "unconsumed agent messages remain: {}".format(len(remaining)))
        emit_log("INFO", "lab.summary", 0, "agent messages consumed and dedup path reached")
```
条件：见卡头前提；测试桩不执行 `cskf-demo-cmd`，`cskf-demo-payload.bin` 与 `lab-upload.txt` 都是演示文本；轮次钩子只在 `--run` 模式调用。
检测/噪声：本段本身不新增网络端点；首轮后注入的消息会在次轮产生 60 秒窗口查询、`/files/<id>` 下载、`chat.delete` 读后删除与 `instruction.dedup`/`payload.dedup` 跳过日志。

### 12. 离线自检、实验编排与入口

本段实现 `run_selftest`（纯标准库内存断言：正则、` | ` 切分、Base64、上传元数据、分片重组、配置优先级、脱敏与状态映射）、`run_lab`（启动回环 mock、预置首条 beacon、等待 `slack_operation_loop`、在 `finally` 停监听并输出 `lab.summary`）及 `main` 的分层异常兜底。

本段代码是 `slack_contact_lab.py` 的最后一段，拼合后可直接 `python3 -m py_compile` 与 `--selftest`。

```python
# slack_contact_lab.py 第 12/12 段：离线自检、实验编排与入口

def run_selftest() -> None:
    """执行纯内存自检；不导入 aiohttp、不联网、不监听、不写文件。"""
    emit_log("INFO", "selftest.begin", 0, "offline self-check started")
    # 1) 上游 xoxb- 正则与本地假测试值
    key = fake_api_key()
    pattern = re.compile(pattern=SLACK_TOKEN_PATTERN)
    assert pattern.match(key), "fake test key must match upstream pattern"
    assert not pattern.match("xoxb-short"), "short key must be rejected"
    assert not pattern.match(""), "empty key must be rejected"
    # 2) Base64 JSON 与 ' | ' 分隔符切分
    profile = {"paw": DEFAULT_AGENT_PAW, "platform": "linux", "contact": "slack"}
    blob = encode_json(profile)
    assert decode_json_b64(blob) == profile, "base64 JSON roundtrip failed"
    assert split_message("instructions-{} | {}".format(DEFAULT_AGENT_PAW, blob))[0] == (
        "instructions-" + DEFAULT_AGENT_PAW), "separator split failed"
    # 3) 入站子串过滤与 _wait_for_paw 精确比较
    assert prefix_matches("beacon", "cskf-beacon-" + DEFAULT_AGENT_PAW)
    assert not prefix_matches("results", "cskf-beacon-" + DEFAULT_AGENT_PAW)
    assert wait_for_paw_match("instructions", DEFAULT_AGENT_PAW,
                              "instructions-" + DEFAULT_AGENT_PAW)
    assert not wait_for_paw_match("instructions", DEFAULT_AGENT_PAW, "instructions-other")
    # 4) 上传元数据解析与安全外带路径
    meta = parse_upload_metadata(
        "upload:up1deadbeef:{}:1:2".format(encode_bytes(b"lab-upload.txt")),
        "upload-" + DEFAULT_AGENT_PAW)
    assert meta["paw"] == DEFAULT_AGENT_PAW and meta["filename"] == "lab-upload.txt"
    assert meta["curr_chunk"] == 1 and meta["total_chunks"] == 2
    assert safe_exfil_path(DEFAULT_AGENT_PAW) == DEFAULT_AGENT_PAW
    try:
        safe_exfil_path("../escape")
        raise AssertionError("path traversal must be rejected")
    except CardError:
        pass
    # 5) SlackUpload 定长槽位、重复片不覆盖与按序拼接
    upload = Contact.SlackUpload("up1deadbeef", "lab-upload.txt", 2)
    upload.add_chunk(0, b"cskf-upload-")
    upload.add_chunk(0, b"ignored")
    upload.add_chunk(1, b"part-two-contents")
    assert upload.is_complete()
    assert upload.export_contents() == b"cskf-upload-part-two-contents"
    # 6) D02 配置优先级与密钥脱敏
    merged = merge_values({"local_port": 9090}, {"LOCAL_PORT": "8081"},
                          {"local_port": 8082}, {"local_port": 8080})
    assert merged["local_port"] == 9090, "cli must override all other layers"
    summary = redact_config({"slack_api_key": key, "slack_channel_id": DEFAULT_CHANNEL_ID,
                             "slack_bot_id": DEFAULT_BOT_ID, "agent_paw": DEFAULT_AGENT_PAW,
                             "poll_interval": 15, "local_port": 8080, "log_level": "INFO"})
    assert "***" in summary and key not in summary, "token leaked in config summary"
    # 7) HTTP 状态映射与参数冲突检查
    assert _map_http_status(401) == (EXIT_PERM, "E_AUTH")
    assert _map_http_status(429) == (EXIT_NET, "E_RATE_LIMIT")
    assert _map_http_status(503) == (EXIT_NET, "E_INTERNAL")
    assert parse_args([])["mode"] == "selftest"
    try:
        parse_args(["--selftest", "--run"])
        raise AssertionError("conflicting modes must be rejected")
    except CardError as exc:
        assert exc.code == EXIT_ARG
    emit_log("INFO", "selftest.ok", 0, "self-check ok")
    print("self-check ok")


async def run_lab(cfg: dict[str, Any]) -> int:
    """启动回环 mock 与 Contact 轮询，按 cfg['rounds'] 运行并在 finally 清理。"""
    key = fake_api_key()  # 本地假测试值，不读取或写入真实令牌
    base_url = "http://127.0.0.1:{}".format(cfg["local_port"])
    state = MockSlackState(key, cfg["slack_channel_id"], cfg["slack_bot_id"],
                           base_url, cfg["local_port"])
    server = MockSlackServer(state)
    await server.start()
    contact: Optional[Contact] = None
    try:
        # 预置首条 agent 上行 beacon；text 布局由服务端过滤与解析代码反推
        profile = {"paw": cfg["agent_paw"], "platform": "linux",
                   "sleep_min": 1, "sleep_max": 2, "contact": "slack"}
        state.seed_message("cskf-beacon-{} | {}".format(cfg["agent_paw"],
                                                        encode_json(profile)))
        file_svc = FakeFileSvc()
        contact_svc = FakeContactSvc(file_svc, cfg["agent_paw"])
        contact = Contact({"file_svc": file_svc, "contact_svc": contact_svc},
                          api_base=base_url, local_port=cfg["local_port"],
                          config={"app.contact.slack.api_key": key,
                                  "app.contact.slack.channel_id": cfg["slack_channel_id"],
                                  "app.contact.slack.bot_id": cfg["slack_bot_id"]},
                          poll_interval=cfg["poll_interval"], max_rounds=cfg["rounds"],
                          round_hook=lambda n: lab_hook(n, state=state, cfg=cfg))
        await contact.start()
        if contact.loop_task is not None:
            await contact.loop_task
    finally:
        # 先取消可能仍在运行的轮询任务，再关闭监听，确保不残留回环端口
        if contact is not None and contact.loop_task is not None and not contact.loop_task.done():
            contact.loop_task.cancel()
            try:
                await contact.loop_task
            except asyncio.CancelledError:
                pass
        await server.stop()
        # 汇总五个 Slack 端点的调用次数，用于核对检测观测所需的 API 序列
        counts: dict[str, int] = defaultdict(int)
        for entry in state.audit:
            counts[entry.split("(")[0]] += 1
        emit_log("INFO", "lab.summary", 0,
                 "api calls conversations.history={} chat.postMessage={} files.upload={} "
                 "chat.delete={}".format(counts["conversations.history"],
                                         counts["chat.postMessage"],
                                         counts["files.upload"], counts["chat.delete"]))
    return EXIT_OK


def main(argv: list[str]) -> int:
    """程序入口：解析参数并选择自检或回环实验；统一输出 fatal 日志与 D02 退出码。"""
    try:
        args = parse_args(argv)
        if args["help"]:
            print(usage_text(), end="")
            return EXIT_OK
        if args["mode"] == "selftest":
            run_selftest()
            return EXIT_OK
        cfg = load_config(args)
        return asyncio.run(run_lab(cfg))
    except CardError as exc:
        # 受控错误按 CardError 自带退出码与短码输出 fatal
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err="{}: {}".format(exc.short, exc))
        return exc.code
    except KeyboardInterrupt:
        emit_log("WARN", "poll.stop", 0, "interrupted by user")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常按 E_INTERNAL(2) 兜底，不输出堆栈中的敏感内容
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err="E_INTERNAL: {}".format(type(exc).__name__))
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只用标准库且不写文件；`--run` 需 `aiohttp==3.14.4`，只绑定 `127.0.0.1:<LOCAL_PORT>`；`--rounds 2` 覆盖完整链路。
检测/噪声：`--selftest` 无网络连接与监听端口；`--run` 产生 `mock.start`、`lab.summary` 与 `poll.done` 日志；`py_compile` 会生成 `__pycache__`，脚本无持久化改动。

## 预期行为与失败分支

正常链路（`--run --rounds 2 --poll-interval 1`）：`config.loaded` 后，`run_lab` 在 `127.0.0.1:<LOCAL_PORT>` 启动 mock Slack Web API 并预置 `cskf-beacon-<paw> | <base64 profile>`；`Contact.start()` 通过 `xoxb-` 正则后启动 `slack_operation_loop`。第 1 轮 `get_results` 与 `get_beacons` 均以 `conversations.history?channel=...&oldest=now-60` 查询，取到 beacon 后 `chat.delete` 删除、Base64 解出 profile；`handle_beacons` 补 `contact='slack'` 调 `handle_heartbeat` 得到一条测试指令，`_send_payloads`（先 `_wait_for_paw` 再 `files.upload`，`initial_comment='payloads-<paw>-cskf-demo-payload.bin'`）与 `_send_instructions`（先 `_wait_for_paw` 再 `chat.postMessage`，`text='instructions-<paw> | <base64 response>'`）依次执行，其中 `instructions` 为 `json.dumps([json.dumps(i.display) ...])` 的双层 JSON 字符串。轮次钩子保留 `instructions-<paw>` 与 payload 文件消息，注入 `cskf-results-<paw>`、两片 `upload-<paw> | upload:...` 与第二个 `cskf-beacon-<paw>`。第 2 轮 `get_results` 读后删 results 并提交心跳（不触发下行）；`get_beacons` 读后删第二个 beacon，其下行被 `_wait_for_paw` 精确首段命中而跳过；`get_uploads` 下载两片 Base64 分片并 `chat.delete`，`handle_uploads` 按 `curr_chunk-1` 写槽、齐套后经 `_submit_uploaded_file` 合并写入 `./slack-lab-exfil/<paw>/lab-upload.txt-up1deadbeef`；达到 `--rounds` 后记 `poll.done` 与 `lab.summary`，关闭监听并退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网、不监听 | 0 | `E_OK` |
| `--selftest` | 内存断言全部通过，stdout 输出 `self-check ok`；不导入 `aiohttp`、不联网、不写文件 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--run` 密钥为空或格式不符 | 走 `Contact.start()` 的 `valid_config` 失败分支，记 `contact.start` INFO，不创建监听与轮询任务 | 0 | `E_OK`（同上游仅静默不启动） |
| `--run` 密钥通过正则 | 绑定回环 mock 并启动轮询；`--rounds 1` 仅完成首轮 beacon 与下行，`--rounds 2` 覆盖 results、分片上传与去重 | 0 | `E_OK`（`mock.start`、`instruction.post`、`payload.post`、`upload.complete`、`poll.done`、`lab.summary`） |
| 未知参数、缺值、`--selftest` 与 `--run` 同给、数值越界、频道/机器人/paw 格式不符、`log_level` 非枚举、显式配置不存在 | 立即退出，不联网、不监听 | 1 | `E_ARG`（`fatal`） |
| 默认 `./cskf.json` 不存在 | 跳过文件层并记 `config.load` WARN，使用默认值与环境变量 | —（继续） | WARN `E_ARG`（仅日志） |
| 配置 BOM、非 UTF-8、JSON 语法错误、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB；mock 响应非 JSON 或 `ok=false` | 拒绝执行 | 3 | `E_JSON`（`fatal`）或 `E_VERIFY`（`http.request`） |
| JSON 字段类型不符、环境变量整数解析失败、缺少 `aiohttp`、心跳 paw 不匹配、上传分片越界、exfil 路径不安全、非本机 `url_private` | 字段/环境问题在启动前退出；心跳与上传异常按所在流程处理（`get_*` 外层捕获后返回空列表，`handle_uploads` 记 ERROR 后 `return`） | 3 | `E_VERIFY` |
| 单次响应体超 1 MiB | 请求阶段拒绝 | 3 | `E_FRAME` |
| mock 返回 401/403、绑定 `127.0.0.1:<LOCAL_PORT>` 被拒或端口占用、配置文件或 exfil 目录写被拒 | 401 映射 `E_AUTH`，403/绑定/写盘映射 `E_PERM`；多数发送异常被 `_post_*` 的宽泛 `except Exception` 吞掉记 WARN 后继续轮询 | 4（或轮询继续 0） | `E_AUTH`/`E_PERM`（`fatal` 或 `instruction.post`/`payload.post` WARN） |
| 本地 mock 连接失败、请求超 10 秒、429、5xx | 单次请求映射 `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL`；发送侧被 `_post_*` 吞掉记 WARN，轮询继续；未预期异常兜底为 2 | 0（继续）或 2 | 对应短码日志 |
| 上传元数据不足 5 段或 paw 段不足 2 段 | 上游 L125–131 记 ERROR 并 `return`，**本轮剩余上传全部跳过**（循环直接结束） | 0（若未被后续异常打断） | `upload.recv` ERROR（`E_VERIFY`） |
| 用户 Ctrl+C | 记 `poll.stop` WARN，`asyncio.run` 取消任务后返回 0；mock 监听在 `finally` 中清理 | 0 | — |
| 真实 Slack 环境（非本卡 mock）列表/读取/删除/创建失败 | 与上游一致：`get_*` 记 ERROR 返回空列表、`_post_*` 记 WARNING；`_delete_slack_messages` 无逐项捕获，一次失败影响整批读取；上游不检查响应 `ok` 字段 | 依上游调用方 | 上游为 Python `logging` 文本行，非 D02 JSON Lines |

说明：上游 `contact_slack.py` 的 `valid_config()` 只返回正则匹配对象，未匹配时 `start()` 静默返回；本卡保留该行为并补 `contact.start` INFO 日志。上游没有 `stop()`、`_post_*` 的 `except Exception` 会吞掉鉴权与网络错误，`_get_slack` 固定 60 秒窗口且没有分页；这些在上游对应真实 Slack 服务时都会造成“错误不中断轮询、旧消息被自然过滤”的运行特征。

## 对应检测观测

以下按库内源码与公开资料整理，供授权方在自己的云审计、出站网络与主机日志中核对；本卡未对真实 Slack 服务实测，具体审计事件名、字段与规则名**写卡时回填**，不把未验证的名称写成已确认事实。本卡 `--run` 时观测目标为 `127.0.0.1:<LOCAL_PORT>` 的自建 mock，下列真实服务面用于对照理解和在合法授权测试 workspace 中校验。

- **Slack API 调用序列与 60 秒窗口**：`contact_slack.py` 将端点写死为 `https://slack.com/api/...`，`slack_operation_loop`（L70–75）每 15 秒一轮、固定按 `results → beacon → upload` 处理；`_get_slack`（L243）每类消息各调一次 `GET /api/conversations.history?channel=<SLACK_CHANNEL_ID>&oldest=<NOW_MINUS_60>`，无分页、无 `latest`；`_wait_for_paw`（L210）在每次 `chat.postMessage` 与 `files.upload` 前又各追加一次 `conversations.history`。匹配消息按 `ts` 逐个 `POST /api/chat.delete`（L273–275），下行用 `POST /api/chat.postMessage`（L270）与 `POST /api/files.upload`（L266），上传文件正文经 `url_private` GET 拉取（L278–279）。可观测特征是“固定 60 秒滑窗的历史查询 → 读取/下载 → 发送后即时删除 → 下行创建消息或文件”，在真实服务中表现为短周期、成对的 `conversations.history` 与 `chat.delete` 计数；单凭周期查询会与正常 Slack 机器人轮询混淆，需结合删除与频道归属判断。
- **消息发送后即时删除与文本格式**：上游把读到的 `beacon`/`results`/`upload` 消息在取正文后立即 `chat.delete`；下行 `chat.postMessage` 的 `text` 为 `instructions-<paw> | <Base64(JSON)>`（JSON 内 `instructions` 是字符串化的指令数组，含 `paw`、`sleep`、`watchdog`，可选 `new_contact`），`files.upload` 表单的 `initial_comment` 为 `payloads-<paw>-<filename>`、`content` 为 Base64 载荷。Base64 是编码不是加密，在 TLS 终止点、Slack 服务端或被授权采集的审计/导出中可直接识别竖线分隔符与 `instructions-`/`payloads-` 前缀；上行文本按同一分隔符布局（本卡测试用 `cskf-beacon-<paw> | ...`、`cskf-results-<paw> | ...`、`upload-<paw> | upload:<id>:<b64 filename>:<curr>:<total>`）。消息存活时间短，仅依赖频道内容巡检容易漏检，应以 API 调用审计与出站元数据为主。
- **请求头与 TLS 边界**：`api_access`（L14–20）每次调用新建 `aiohttp.ClientSession`，设置 `Authorization: Bearer <SLACK_API_KEY>` 与 `TCPConnector(verify_ssl=False)`，无连接复用、无自定义 `User-Agent`（呈现 aiohttp 默认 UA，版本随环境变化）。`verify_ssl=False` 关闭证书校验，使流量可被中间人读取/改写，也意味着受害主机上正常客户端可能出现类似 TLS 行为；判断时应结合令牌归属、请求序列、调用进程（`python`/`server.py`）与频道私有属性，不能只凭证书校验开关定性。
- **云审计与出站日志**：在授权测试 workspace 的审计日志、API 调用记录与 Bot Token 使用记录中核对机器人主体、来源 IP、时间与 `conversations.history`/`chat.postMessage`/`files.upload`/`chat.delete` 操作，关注私有频道中 `instructions-<paw>`/`payloads-<paw>-...` 消息与文件创建、紧随其后的删除以及分片上传合并（`exfil_dir` 落盘位于 `<paw>/<filename>-<upload_id[:10]>`，见 L200–207）。Slack 具体审计事件名、是否逐条记录某类 API 与保留周期取决于工作区计划与官方实际实现，**写卡时回填**。出站侧可核对代理访问日志、Zeek/Suricata/防火墙与 DNS 日志中的 `slack.com` 访问、SNI、周期、请求次数与响应字节数；HTTPS 下请求路径与正文只在 TLS 终止点可见，单凭域名不构成检测结论。
- **主机侧观测**：主机可核对运行 Caldera 的 `python server.py` 进程、回环或出向 TCP 连接与 `contact_slack` 日志（上游为 Python `logging` 文本行，如 `contact_svc` 的 `Incoming slack beacon from <paw>`、`Received result for link <id> from agent <paw> via contact slack`、`contact_slack` 的上传/解析 DEBUG 行与 `Retrieving ... failed` ERROR 行；采集路径与级别**写卡时回填**），以及外带目录下出现的 `<paw>/<filename>-<upload_id[:10]>` 文件（Windows 可见 Sysmon 11 FileCreate，Linux 见文件创建审计）。主机采集前提见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。
- **ATT&CK 与库内检测映射**：第三方 Web 服务承载双向通信对应 `T1102.002`（Web Service: Bidirectional Communication，Command and Control；<https://attack.mitre.org/techniques/T1102/002/>，父技术 `T1102` Web Service；2026-12-22 核对页面）。库内可衔接 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)（Caldera 接触点日志范围与库内资料的关联，标注未实测）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[云SaaS轮询.md](../channel/云SaaS轮询.md)（其「对应检测观测」节已回填 T1102/T1102.002 与 DET0425 检测策略及库内映射链接）；指纹可参考 [Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md) 与 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)（`method`、`uri`、`host`、`status_code`、`request_body_len`、`response_body_len`）。库内没有 Caldera Slack 接触点专用 Sigma/Suricata 规则，专属规则名与阈值**写卡时回填**；通用 Web 服务滥用检测项可按 `T1102.002` 方向采集，规则命中与误报未实测。
- **本卡 mock 的可观测替身**：`--run` 只产生回环流量与内存 `state.audit` 记录；`mock.history`/`mock.post`/`mock.upload`/`mock.delete`/`mock.content` 日志、`lab.summary` 的端点计数与本机 `./slack-lab-exfil/<paw>/` 文件可直接验证“60 秒窗口查询→读后删除→`chat.postMessage`/`files.upload` 下行→分片下载合并”的完整顺序，而不向外部服务发送任何请求或写入任何真实令牌。

## 清理与回滚

本卡只写一个 Markdown 文件，未改动系统配置；以下步骤用于清理在隔离虚拟机或一次性目录实际运行 `slack_contact_lab.py --run` 后留下的本地状态，以及（若读者在授权测试 workspace 另行验证真实 Slack 服务）清理远端测试资源。

- **停止程序**：前台运行按 `Ctrl+C`（记 `poll.stop` WARN 并退出 0），确认没有残留的 Python 进程（`ps -ef | grep slack_contact_lab` 或 Windows `Get-Process python`）；`--run --rounds 2` 在轮次完成后自动退出，mock 监听在 `finally` 中清理。
- **清理本地文件**：删除运行生成的 `./slack-lab-exfil/` 整个目录（含 `<paw>/lab-upload.txt-*` 等测试上传文件）、重定向的 JSONL 日志文件、临时 `cskf.json`（尤其含测试令牌占位值的副本）、`python -m py_compile` 生成的 `__pycache__`；若保存了 `slack_contact_lab.py`，用后也删除或不提交。核对仓库中只保留本卡 Markdown，无日志、配置、二进制或 exfil 残留。
- **清理环境变量**：清除测试 shell 中的 `CSKF_SLACK_API_KEY`、`CSKF_SLACK_CHANNEL_ID`、`CSKF_SLACK_BOT_ID`、`CSKF_AGENT_PAW`、`CSKF_POLL_INTERVAL`、`CSKF_LOCAL_PORT`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（Bash `unset ...`，PowerShell `Remove-Item Env:CSKF_*`）；在新会话确认不再存在。
- **端口与网络复验**：确认 `127.0.0.1:<LOCAL_PORT>` 不再监听（Linux `ss -lntp | grep -E ':8080\b'`、Windows `netstat -ano | findstr 127.0.0.1:8080` 无本次进程）；mock 服务不修改系统代理、防火墙、DNS 或证书存储，若为测试临时改过这些设置，按备份恢复；程序本身不安装开机启动项、服务、计划任务或注册表项。
- **远端测试资源与凭据（仅授权测试 workspace）**：若按上游源码在真实测试租户验证过，先吊销/轮换本轮测试 Bot Token，再清理本轮测试私有频道中的 `instructions-<paw>`、`payloads-<paw>-...` 与测试上传文件，核对 workspace 审计日志、出站代理日志中的记录后归档脱敏副本；不要把令牌、含令牌日志、抓包或截图提交入库。若测试值曾出现在屏幕、聊天或提交历史，按已泄露处理并先吊销。
- **快照回滚**：在隔离虚拟机中实验前打快照，结束后可直接恢复快照覆盖上述临时文件、包安装（`aiohttp`）与环境变量改动，并复验工作目录无 `slack-lab-exfil/`、`__pycache__`、临时配置与日志。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[contact_slack.py](../../Caldera/app/contacts/contact_slack.py)（303 行，本卡对照主体）、[README.md](../../Caldera/README.md)（第 59–64 行 Python 与平台要求）、[requirements.txt](../../Caldera/requirements.txt)（第 2 行 `aiohttp==3.14.4`）、[default.yml](../../Caldera/conf/default.yml)（`app.contact.slack` 配置键）、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)；关联服务与对象为 [contact_svc.py](../../Caldera/app/service/contact_svc.py)（`handle_heartbeat` 与 `_save` 分支）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（`paw` 与 `calculate_sleep`）、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)。
- 上游版本：仓库 `https://github.com/apache/caldera`（`https://github.com/mitre/caldera` 重定向到同一提交），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，取得日期 2026-12-20；逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，来源、许可与选定范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。许可为 Apache License 2.0。
- 库内导读与约定：[控制通道与远程任务 README](../../README.md)、[控制通道与远程任务代码卡 README](../README.md)、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[HTTP接触点服务.md](HTTP接触点服务.md)、[Gist接触点.md](Gist接触点.md)、[部署与contact对照.md](部署与contact对照.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-86 行）。

### 官方文档与外部资料（作为对照引用，未在本卡中逐项联网核对）

| 来源 | 地址 | 本卡引用内容 |
| --- | --- | --- |
| Slack Web API：conversations.history | <https://api.slack.com/methods/conversations.history> | `channel`、`oldest`、`messages` 与 `ts` 字段语义；实际审计与限流行为以测试 workspace 为准，**写卡时回填** |
| Slack Web API：chat.postMessage / chat.delete / files.upload | <https://api.slack.com/methods/chat.postMessage> ；<https://api.slack.com/methods/chat.delete> ；<https://api.slack.com/methods/files.upload> | `channel`/`text`、`channel`/`ts`、`channels`/`initial_comment`/`content` 与 `url_private` 字段语义（含 `files.upload` 旧版表单接口）；具体响应字段以测试 workspace 为准 |
| MITRE ATT&CK T1102.002 | <https://attack.mitre.org/techniques/T1102/002/> | Web Service: Bidirectional Communication（命令与控制）；T1102 父技术；2026-12-22 核对 |

### 许可

本卡文字与所附 `slack_contact_lab.py` 源码为项目原创内容，采用 MIT 许可，编写日期 2026-12-23（来源说明与参考卡取得日期 2026-12-22）。上游 Caldera 源码版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用其固定提交文件名、函数名、正则与行为描述，并保留 LICENSE/NOTICE 链接；本卡源码按上游行为重写为回环教学版本，未整段复制上游文件。示例中的 `127.0.0.1`、`8080`、`C0CSKFTEST`、`B0CSKFTEST`、`a1b2c3d4e5f6`、`up1deadbeef`、假 `xoxb-` 形态测试值、日志时间戳与虚构命令输出均为隔离靶场或示意值，不含真实令牌、凭据、工作区、频道或公网地址。

取得日期：2026-12-23。
