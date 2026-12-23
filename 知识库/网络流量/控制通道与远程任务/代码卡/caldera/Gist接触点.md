# Caldera contact_gist 接触点（R-C2X-85）
语言/运行时：Python 3.10+（`--selftest` 仅标准库；`--run` 用 `aiohttp`；上游 Caldera 服务端按固定提交 README 第 59–64 行要求 Python 3.11+） ｜ 平台与架构：Linux/Windows/macOS（本卡单文件仅监听本机回环 `127.0.0.1`；上游服务端面向 Linux/macOS） ｜ 依赖与版本：库内 Caldera 源码固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20，`contact_gist.py` 286 行）；`aiohttp==3.14.4`（`Caldera/requirements.txt` 第 2 行） ｜ 前提与权限：仅已授权隔离靶场或本机回环；不访问外部网络，不写真实令牌；`--run` 只在 `127.0.0.1:<LOCAL_PORT>` 起自建 mock Gist REST 服务；监听 1024 以下端口需管理员/root，端口被占用或绑定被拒按 `E_PERM` 处理 ｜ 动作：对照 `contact_gist.py` 复现 `start` 读 `app.contact.gist` 并按 `VALID_TOKEN_FORMATS` 正则校验（失败仅记日志不启动）→ `gist_operation_loop` 每 `<POLL_INTERVAL>` 秒依次处理 `results`/`beacon`/`upload` gist（按 `description` 子串过滤、`_fetch_content` 取 raw、`_delete_gists` 清理、base64 解 JSON）→ `handle_beacons` 置 `contact` 并调 `handle_heartbeat` → `_send_payloads`/`_send_instructions` 以 `payloads-<paw>`/`instructions-<paw>` 描述创建 `public=False` 私有 gist → `handle_uploads` 分片 `_store_file_chunk`→`_ready_to_export`→`_submit_uploaded_file`；REST 头 `Authorization: token <GIST_TOKEN>`，含 `_wait_for_paw` 去重 ｜ 占位符：`<GIST_TOKEN>`、`<GIST_DESCRIPTION_PREFIX>`、`<AGENT_PAW>`、`<POLL_INTERVAL>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-85，对照 Apache Caldera（原 MITRE Caldera）固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 [contact_gist.py](../../Caldera/app/contacts/contact_gist.py)，帮助防守方与学习者在隔离靶场复现 Gist 接触点的传输过程并对照检测观测。上游接触点把第三方 Gist 服务当作信箱：服务端每 15 秒列出 gist，按 `description` 含 `results`/`beacon`/`upload` 过滤，读取原文后删除，用 Base64 JSON 与 agent 交换心跳、指令、载荷、结果和上传分片；下游发送用 `description='instructions-<paw>'` 或 `'payloads-<paw>'` 的私有 gist（`public=False`）。

上游 `contact_gist.py` 把服务地址写死为外部 Gist API（`https://api.github.com/gists`，检测观测节按源文件事实列出），并设置 `Authorization: token <TOKEN>` 与 `TCPConnector(verify_ssl=False)`；这属于外部 SaaS 依赖，不适合离线教学直接运行。本卡的单文件程序 `gist_contact_lab.py` 在 `127.0.0.1:<LOCAL_PORT>` 上自建仅进程内存储的 mock Gist REST 服务，按同一 URL 结构（`/gists`、`/gists/<id>`、gist 响应里的 `raw_url`）、同一请求头、同一轮询顺序和同一描述规则复现，不访问任何外部域名或公网地址。日志、占位符、配置合并和退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)；写法按 [写作规范](../../../../../项目文档/写作规范.md)。配套说明见 [HTTP接触点服务.md](HTTP接触点服务.md)、[部署与contact对照.md](部署与contact对照.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

安全边界：只使用本机回环地址、自建测试服务和占位符；`cskf.json` 示例的 `gist_token` 留空，运行时用 `CSKF_GIST_TOKEN` 注入**测试令牌占位**（如自行生成的假值），不得粘贴真实 GitHub 令牌、密码或私有资源标识。`--run` 仅在 mock 服务与接触点之间收发，不执行指令、不生成或运行载荷；`./gist-lab-exfil/` 只保存测试分片拼接出的演示文件。本卡证据状态为**文档核对**：只静态阅读库内源码与官方文档，未访问真实 Gist 服务，未在编写环境运行 `--run` 或 `--selftest`（`校验：` 给出预期命令与结果，不写成靶场实测）。上游原文固定提交与逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，发布者、许可与选定范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。

### 调用链关键约定与易错点

1. **启动校验（`start` / `valid_config`）**。`start()`（L62–72）读取 `self.get_config('app.contact.gist', '').strip()`；令牌为空时记 INFO `No Github Gist personal API token provided. Gist C2 contact will not be started.`，非空但 `valid_config` 为假时记 INFO `Invalid Github Gist personal API token provided. Gist C2 contact will not be started.`，两种情况都**不启动轮询**。`VALID_TOKEN_FORMATS`（L25）为 `^[a-fA-F0-9]{40,255}$` 与 `^ghp_[A-Za-z0-9_]{36,251}$`，`valid_config` 用 `re.compile(pattern).match(token)` 逐条匹配；注意 Python 正则的 `$` 可匹配末尾换行前，上游靠先 `.strip()` 规避，本卡合并配置时同样先 strip。校验通过后才赋 `self.token` 并调用 `_start_operation_loop()`。
2. **轮询顺序与间隔（`gist_operation_loop`，L78–83）**。循环体固定顺序：`handle_beacons(await get_results())` → `handle_beacons(await get_beacons())` → `handle_uploads(await get_uploads())` → `await asyncio.sleep(15)`，间隔写死 15 秒、没有抖动配置；本卡用 `<POLL_INTERVAL>` 复现该休眠值，默认仍为 15。三个 `get_*` 都各自 `try/except Exception`，异常时记 ERROR 并以空列表返回（轮询继续）；上游异常文本含接触点类名，本卡日志只记事件与异常类名。
3. **入站过滤、取 raw 与读后删除（`_get_gist_data`，L215–240）**。`_get_raw_gist_info(comm_type)` 先 `GET /gists`，按 `comm_type in g['description']` 做**子串**过滤（不是前缀或精确比较），再把每个 gist 的每个文件展开成 `(raw_url, id, description, filename)`；`_fetch_content(raw_url)` 用同一带令牌会话读取原文；读完所有匹配项后 `_delete_gists` 逐个 `DELETE /gists/<id>`。易错点：同一 gist 有多个文件会生成多条记录，删除时对同一 id 重复删除；`_delete_gists` 没有逐项 `try/except`，中途删除失败会让整个 `_get_gist_data` 抛异常、外层 `get_*` 返回空列表，本轮已读到的内容被丢弃；读后删不是原子操作，删除失败会在下一轮重复读取同一 gist。
4. **心跳与下行（`handle_beacons` L88–96、`_send_instructions` L157–168、`_send_payloads` L179–192）**。`handle_beacons` 先 `beacon['contact'] = beacon.get('contact', 'gist')`，再 `await contact_svc.handle_heartbeat(**beacon)` 取 `(agent, instructions)`，随后**无论指令是否为空**都依次调用 `_send_payloads` 和 `_send_instructions`。`_send_instructions` 组装 `response = dict(paw, sleep=await agent.calculate_sleep(), watchdog, instructions=json.dumps([json.dumps(i.display) for i in instructions]))`，可选 `new_contact`（`pending_contact != contact`）与 `executor_change`（`executor_change_to_assign` 消耗后附带），整体先 `encode_string(json.dumps(response).encode('utf-8'))` 即 Base64，再发 `description='instructions-<paw>'`、`public=False`、文件名键为随机 `uuid4()` 的 gist。`_send_payloads` 逐指令逐 payload 取内容，把 `'<paw>-<filename>'` 传给 `_post_payloads`，最终描述为 `'payloads-<paw>-<filename>'`。
5. **`_wait_for_paw` 去重（L226–230）**。发 `instructions`/`payloads` 前都先调用 `_wait_for_paw(paw, comm_type)`：它再 `GET /gists` 一次并检查是否存在 `description` **精确等于** `'{}-{}'.format(comm_type, paw)` 的 gist，命中则不 POST。注意事项：去重只看已有描述，不看内容、属主或时间，也不缓存列表；检查与 POST 之间没有锁，存在竞态；payload 分支的 `paw` 参数实际是 `'<paw>-<filename>'`，所以查的是 `'payloads-<paw>-<filename>'`；带 `results` 的 beacon 在 `handle_heartbeat` 返回空指令后仍会走到 `_send_instructions`，可能先创建一条 `instructions: "[]"` 的 gist，若同轮稍后处理 beacon 又要发真实指令，会被该同名描述挡住，直到 agent 消费并删除旧 gist 后才能再发（agent 侧删除不在 `contact_gist.py` 中）。
6. **上传分片（`handle_uploads` L124–143、`_store_file_chunk` L194–213）**。`get_uploads` 过滤含 `upload` 的 gist，返回 `(b64decode(raw), description, filename_field)`；`handle_uploads` 把 `description` 按 `:` 拆成至少 5 段：`[0]` 含 `upload`、`[1]`=`upload_id`、`[2]`=Base64 文件名、`[3]`=`curr_chunk`（1 起始）、`[4]`=`num_chunks`；文件名按 `-` 拆，`paw = filename_field.split('-')[1]`，因此 gist 文件名第 2 个 `-` 段必须是 paw（本卡 `<GIST_DESCRIPTION_PREFIX>` 因此不含 `-`）。元数据或 paw 段不足时记 ERROR 后**直接 `return`**，本轮剩余上传都不处理；`_store_file_chunk` 以 `curr_chunk-1` 写定长槽位，重复槽位不覆盖；`_ready_to_export` 要求齐套且未导出；`_submit_uploaded_file` 用 `os.path.normpath('/' + paw).lstrip('/')` 建目录（上游未校验 paw，存在路径拼接风险；本卡用 `PAW_RE` 与分隔符检查拦下），保存为 `<filename>-<upload_id[:10]>`。
7. **REST 封装与 TLS 边界（`api_access` L14–20、L252–286）**。`api_access` 为每次调用新建 `aiohttp.ClientSession(headers=dict(Authorization='token {}'.format(self.token)), connector=aiohttp.TCPConnector(verify_ssl=False))`；上游方法固定请求 `https://api.github.com/gists`（列表/创建）和 `/gists/<id>`（删除），raw 内容取 gist JSON 的 `raw_url`。因此上游每次列表都会拉取令牌可见的全部 gist（无 `since`/`per_page`/`ETag`），调用方账号 gist 越多列表响应越大；`verify_ssl=False` 关闭证书校验，存在中间人风险。本卡把这些方法改为访问 `http://127.0.0.1:<LOCAL_PORT>` 的 mock 端，保留 `Authorization: token <GIST_TOKEN>` 头、每次新建会话、响应文本与 Base64 规则；`raw_url` 必须属于本机 mock 基址，拒绝跳到其他地址。
8. **agent 侧格式未归档**。库内未收录 Sandcat 的 Gist 客户端实现；`beacon`/`results`/`upload` 三类上行 gist 的描述与内容格式由服务端过滤和解析代码反推：`description` 需含对应子串，文件内容为 Base64 的 JSON 文本（上传内容为 Base64 的分片字节），上传 gist 描述与文件名按第 6 条布局。本卡测试桩按此生成并在日志/注释中标注为“由服务端代码推导”，不虚假声称是上游客户端原文；`contact_gist.py` 没有 `stop()`，服务停止时轮询任务随事件循环结束，接触点不会向 agent 下发终止消息。

## 配置、占位符与日志

只列本卡用到的占位符：4 个本卡新增项与 3 个 D02 已有项；D02 其他占位符（`<C2_HOST>`、`<C2_PORT>`、`<AUTH_TOKEN>`、`<TLS_CA>` 等）本卡不使用，不列。默认值只用于隔离靶场，不是可部署配置。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<GIST_TOKEN>`（本卡新增） | secret，无默认；空或格式不符时 `start` 只记日志不启动；格式对齐上游 `VALID_TOKEN_FORMATS`（40–255 位十六进制或 `ghp_`+36–251 位 `[A-Za-z0-9_]`） | `gist_token`（示例留空） | `CSKF_GIST_TOKEN` | 不设命令行 | 测试令牌占位，作为 mock 服务与 `Authorization: token <GIST_TOKEN>` 的共享测试值；不写真实令牌，不入源码，不入日志 |
| `<GIST_DESCRIPTION_PREFIX>`（本卡新增） | string，默认 `cskf`；`^[a-z0-9]{1,32}$`，不可含 `-` 或 `:` | `gist_description_prefix` | `CSKF_GIST_DESCRIPTION_PREFIX` | `--description-prefix` | 测试 agent 上行 gist 描述前缀（`<prefix>-beacon-<paw>`、`<prefix>-results-<paw>`、上传文件名 `<prefix>-<paw>`）；服务端下行固定 `instructions-<paw>`/`payloads-<paw>`，不随它变化 |
| `<AGENT_PAW>`（本卡新增） | string，默认 `a1b2c3d4e5f6`；`^[A-Za-z0-9_.-]{1,64}$` | `agent_paw` | `CSKF_AGENT_PAW` | `--agent-paw` | 测试 agent 的 paw；预置 beacon、结果与上传 gist，并校验心跳中的 paw |
| `<POLL_INTERVAL>`（本卡新增） | uint32 秒，默认 `15`（1–3600） | `poll_interval` | `CSKF_POLL_INTERVAL` | `--poll-interval` | 复现上游 L83 `asyncio.sleep(15)`；实验可设 1 秒加速观察 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080`（1–65535） | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 本地回环 mock Gist 服务监听端口，仅绑定 `127.0.0.1`；不与 `<C2_PORT>` 混用 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；未知字段记 WARN 不打印值 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤级别，低于该级别不写 `stderr` |

本卡程序自有选项：`--selftest`（默认模式，离线内存自检，不联网、不监听、不写文件）、`--run`（启动回环 mock 服务的实验模式）、`--rounds <N>`（1–100，默认 1；`--run --rounds 2` 完整覆盖 beacon→指令/载荷→results→分片上传）、`--help`；`<GIST_TOKEN>` 只从环境变量或未入库配置文件读取，不设命令行选项。合并顺序 `命令行 > CSKF_* > JSON 字段 > 默认值`；环境变量整数解析失败、JSON 字段类型不符退出 3（`E_VERIFY`）；枚举或范围非法、显式配置不存在退出 1（`E_ARG`）；配置读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）。

隔离靶场 `cskf.json` 示例（合法 JSON，字段仅本卡用到项；`gist_token` 留空表示不在该文件提供，运行时由 `CSKF_GIST_TOKEN` 注入测试占位令牌）：

```json
{
  "gist_token": "",
  "gist_description_prefix": "cskf",
  "agent_paw": "a1b2c3d4e5f6",
  "poll_interval": 15,
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；运行前用 `export CSKF_GIST_TOKEN='<GIST_TOKEN>'`（PowerShell 用 `$env:CSKF_GIST_TOKEN='<GIST_TOKEN>'`）注入假测试令牌，测试结束后删除该变量与临时配置，不提交入库。
检测/噪声：读取配置文件本身不产生网络流量；若磁盘上留有含令牌副本，文件审计或备份可见明文，需用后删除并检查权限；可用 `jq -e . cskf.json` 校验 JSON 语法。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `gist`）、`event`、`session_id`（空串）、`task_id`（空串或测试指令 ID `0f1e2d3c4b5a6978`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`、`remote_addr`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`contact.start`、`poll.done`、`poll.stop`、`gist.filter`、`gist.results`、`gist.beacons`、`gist.uploads`、`gist.dedup`、`gist.create`、`gist.delete`、`http.request`、`heartbeat.beacon`、`heartbeat.results`、`instruction.dedup`、`instruction.post`、`payload.dedup`、`payload.post`、`agent.switch`、`agent.executor`、`upload.recv`、`upload.chunk`、`upload.complete`、`mock.start`、`mock.list`、`mock.create`、`mock.delete`、`agent.instructions`、`agent.payloads`、`agent.push`、`lab.summary`。一条虚构的成功流程示例（时间戳、字节数与耗时是示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"gist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=run config_loaded=0 gist_token=*** token_present=1 prefix=cskf paw=a1b2c3d4e5f6 poll_interval=1 local_port=8080 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"gist","event":"mock.start","session_id":"","task_id":"","rc":0,"msg":"local mock gist API listening on 127.0.0.1:8080"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"gist","event":"gist.create","session_id":"","task_id":"","rc":0,"msg":"created gist description=instructions-a1b2c3d4e5f6 public=False","bytes":214,"duration_ms":3}
{"ts":"2026-12-22T08:00:00.150Z","level":"INFO","component":"gist","event":"upload.complete","session_id":"","task_id":"","rc":0,"msg":"uploaded file saved for paw a1b2c3d4e5f6","bytes":15}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`gist_token` 固定写 `***`，不打印 `Authorization` 头、请求体原文、载荷内容与令牌长度之外的凭据信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功输出 `self-check ok`；`--run` 完成指定轮次；`--run` 中令牌为空或格式不符时 `Contact.start()` 记 `contact.start` INFO 并返回，不创建监听 |
| 1 | `E_ARG` | 未知参数或缺值；`--selftest` 与 `--run` 同时给出；`--rounds`/`--poll-interval`/`--local-port` 非数字或越界；`--description-prefix`/`--agent-paw` 格式不符；`log_level` 非枚举；显式 `--config`/`CSKF_CONFIG` 不存在或非普通文件；配置文件其他读取失败；exfil 落盘其他 I/O 错误 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接本地 mock 被拒或客户端错误（`E_NET`）；单次请求超过 10 秒（`E_TIMEOUT`）；mock 返回 429（`E_RATE_LIMIT`）或 5xx（`E_INTERNAL`）；未预期异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符、环境变量整数解析失败、mock 响应非 JSON 或结构不符、非法 Base64、心跳 paw 不匹配、上传分片越界/分片数变化、exfil 路径不安全、缺少 `aiohttp` 依赖（`E_VERIFY`）；单次响应体或载荷超 1 MiB（`E_FRAME`） |
| 4 | `E_PERM` / `E_AUTH` | mock 返回 401（`E_AUTH`）或 403；绑定 `127.0.0.1:<LOCAL_PORT>` 被拒或端口占用；配置文件或 exfil 目录写被拒（`E_PERM`） |

构建：`python3 -m py_compile gist_contact_lab.py`（Python 3.10+；标准库即可通过语法检查；`--run` 需 `python3 -m pip install aiohttp==3.14.4`；生成的 `__pycache__` 用后删除，不提交）。

校验：`python3 gist_contact_lab.py --selftest`（Python 3.10+，仅标准库，不需要令牌、不联网、不监听、不写文件；预期 stdout 输出 `self-check ok`、退出码 0；本卡未在编写环境运行，证据状态为文档核对）。

## 代码单元

源码按职责分为 13 段，文件名 `gist_contact_lab.py`；下方每段依次给出解析、代码块与条件/检测说明，按段序拼合（去掉各块首行段标注注释）即得可被 `构建：`/`校验：` 命令处理的单文件程序。

### 1. 文件头、常量与 D02 JSON Lines 日志

本段给出 `gist_contact_lab.py` 的用途说明、标准库导入、D02 退出码与日志级别、上游令牌格式正则、隔离默认值、内存与请求上限、`CardError` 受控错误类型和 `emit_log` 单行 JSON 日志函数。`emit_log` 不输出令牌、`Authorization` 头与载荷原文，写失败不影响退出码。

本段代码为文件头、常量声明与日志函数，`--selftest` 与 `--run` 共用。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# gist_contact_lab.py 第 1/13 段：文件头、常量与 D02 JSON Lines 日志
"""Caldera contact_gist 接触点复现（R-C2X-85，仅本地隔离靶场与回环模拟服务）。

对照 Apache Caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b 的
app/contacts/contact_gist.py：在 127.0.0.1 上启动自建 mock Gist REST 服务，
复现 start/valid_config、轮询、results/beacon/upload 过滤与读后删除、
instructions-<paw> 与 payloads-<paw> 私有 gist 下发、上传分片合并及
_wait_for_paw 去重逻辑。不访问外部网络，不写真实令牌、地址与凭据。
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
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

# D02 第 5.1 节退出码；结果码 rc 与进程退出码只在 0–4 数值一致
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 固定日志组件名，卡内全部事件共用；session_id 恒为空串
COMPONENT = "gist"
# D02 第 4 节日志级别映射，低于阈值的日志不输出
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
# 上游 contact_gist.py 第 25 行的令牌格式；第一项匹配 40–255 位十六进制，第二项匹配 ghp_ 前缀
VALID_TOKEN_FORMATS = (r"^[a-fA-F0-9]{40,255}$", r"^ghp_[A-Za-z0-9_]{36,251}$")
# 本卡隔离靶场默认值（不是可部署的真实值）：前缀不可含 '-'，上传文件名按 '-' 取 paw 段
DEFAULT_DESCRIPTION_PREFIX = "cskf"
DEFAULT_AGENT_PAW = "a1b2c3d4e5f6"
DEFAULT_POLL_INTERVAL = 15  # 复现上游第 83 行 asyncio.sleep(15)
DEFAULT_LOCAL_PORT = 8080   # D02 <LOCAL_PORT> 默认值，mock 只绑定 127.0.0.1
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_CONFIG_FILE = "./cskf.json"
MAX_CONFIG_BYTES = 1048576  # D02 <CONFIG_FILE> 上限 1 MiB
MAX_HTTP_BODY = 1048576     # 单次 mock 响应体上限，超限按 E_FRAME 拒绝
MAX_UPLOAD_CHUNKS = 1024    # 上传分片总数上限，避免 num_chunks 过大占满内存
HTTP_TIMEOUT = 10.0         # 单次本地 mock 请求超时秒数，超时映射 E_TIMEOUT
# 占位符校验正则：paw 对齐 contact_svc._sanitize_paw 保留字符集；前缀不允许 '-' 和 ':'
PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
PREFIX_RE = re.compile(r"^[a-z0-9]{1,32}$")
# 允许出现在 cskf.json 的字段；未知字段只记 WARN，不打印字段值
KNOWN_CONFIG_KEYS = {"gist_token", "gist_description_prefix", "agent_paw",
                     "poll_interval", "local_port", "log_level"}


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

本段定义 `usage_text` 与 `parse_args`：`--help`、`--selftest`、`--run`、`--rounds`、`--config`、`--log-level`、`--description-prefix`、`--agent-paw`、`--poll-interval`、`--local-port`。未知参数、缺值、数值越界与模式冲突均按 `E_ARG` 拒绝；未显式选择模式时默认走只读自检。

本段代码负责 argv 到选项字典的转换，不含配置合并。

```python
# gist_contact_lab.py 第 2/13 段：命令行参数解析与用法

def usage_text() -> str:
    """返回 --help 用法文本；不包含真实地址、令牌或外部 URL。"""
    return (
        "gist_contact_lab.py - Caldera contact_gist loopback lab (R-C2X-85)\n"
        "Usage:\n"
        "  python3 gist_contact_lab.py [--selftest | --run [--rounds N]] [options]\n"
        "Modes:\n"
        "  --selftest             offline stdlib self-check (default when neither mode is given)\n"
        "  --run                  start 127.0.0.1 mock Gist API and run contact_gist loop\n"
        "  --rounds <N>           1..100 operation-loop rounds in --run mode (default 1; 2 covers full flow)\n"
        "Options:\n"
        "  --config <file>        JSON config path (D02: --config > CSKF_CONFIG > ./cskf.json)\n"
        "  --log-level <L>        DEBUG|INFO|WARN|ERROR\n"
        "  --description-prefix <P>  ^[a-z0-9]{1,32}$ (default cskf)\n"
        "  --agent-paw <P>        ^[A-Za-z0-9_.-]{1,64}$ (default a1b2c3d4e5f6)\n"
        "  --poll-interval <N>    1..3600 seconds (default 15)\n"
        "  --local-port <N>       1..65535 loopback mock port (default 8080)\n"
        "  --help                 print this message\n"
    )


def _parse_cli_uint(text: str, option: str, lo: int, hi: int) -> int:
    """解析命令行无符号十进制整数并做范围校验；非数字或越界抛 CardError(1,E_ARG)。"""
    if not re.fullmatch(r"[0-9]+", text):
        raise CardError(EXIT_ARG, "E_ARG", f"{option} must be a decimal integer")
    value = int(text, 10)
    # 越界在进入业务前拒绝，避免把非法端口或轮询间隔带入监听/休眠
    if not lo <= value <= hi:
        raise CardError(EXIT_ARG, "E_ARG", f"{option} out of range {lo}..{hi}")
    return value


def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析命令行；未知参数、缺值或数值越界抛 E_ARG。--help 直接返回，不读取配置。"""
    opts: dict[str, Any] = {
        "help": False, "selftest": False, "run": False, "config": None, "log_level": None,
        "description_prefix": None, "agent_paw": None, "poll_interval": None,
        "local_port": None, "rounds": 1,
    }
    # 值选项到 opts 键的映射，统一在循环中取下一项作为参数值
    value_options = {"--config": "config", "--log-level": "log_level",
                     "--description-prefix": "description_prefix", "--agent-paw": "agent_paw",
                     "--poll-interval": "poll_interval", "--local-port": "local_port",
                     "--rounds": "rounds"}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--help":
            opts["help"] = True
            i += 1
            continue
        if arg in ("--selftest", "--run"):
            # 两种模式互斥，具体冲突在循环结束后统一判断
            opts["selftest" if arg == "--selftest" else "run"] = True
            i += 1
            continue
        if arg in value_options:
            # 缺少参数值时立即失败，不把下一个选项误当作值
            if i + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            value = argv[i + 1]
            key = value_options[arg]
            if key in ("poll_interval", "local_port", "rounds"):
                # 三个数值选项分别校验上下界；rounds 上限 100 防止实验长时间运行
                lo, hi = (1, 100) if key == "rounds" else (1, 3600) if key == "poll_interval" else (1, 65535)
                opts[key] = _parse_cli_uint(value, arg, lo, hi)
            else:
                opts[key] = value
            i += 2
            continue
        # 未知参数直接拒绝，避免拼写错误被静默忽略
        raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
    if opts["help"]:
        return opts
    if opts["selftest"] and opts["run"]:
        raise CardError(EXIT_ARG, "E_ARG", "--selftest and --run are mutually exclusive")
    if not opts["selftest"] and not opts["run"]:
        # 未显式选择模式时默认只读自检，避免误启动回环监听
        opts["selftest"] = True
    return opts
```
条件：见卡头前提；本段只读 argv，不读配置文件、不联网、不监听；`--rounds` 仅对 `--run` 有意义，与 `--selftest` 同给时不改变自检行为。
检测/噪声：无独立行为，随主流程（配置加载与模式分派）触发；`--help` 打印用法后退出 0，非法参数统一由 `main` 记 `fatal` 并返回 1。

### 3. JSON 配置读取、四层合并与校验

本段实现 D02 的配置读取与合并：`read_config_file` 校验 ≤1 MiB、无 BOM、UTF-8、无重复键与 `NaN/Infinity`、顶层对象；`load_config` 按命令行、`CSKF_*`、JSON 字段、默认值合并 `gist_token`、`gist_description_prefix`、`agent_paw`、`poll_interval`、`local_port`、`log_level`，并做最终格式与范围校验。令牌只在此 strip，不在合并阶段判格式，交由 `Contact.start()` 按上游分支处理。

本段代码给出配置读取、类型校验与合并函数。

```python
# gist_contact_lab.py 第 3/13 段：JSON 配置读取、四层合并与校验

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：遇到重复键抛 ValueError，由 read_config_file 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    """parse_constant：拒绝 NaN/Infinity/-Infinity，按 RFC 8259 非法 JSON 处理。"""
    raise ValueError(f"non-standard JSON constant: {value}")


def read_config_file(path_text: str, explicit: bool) -> tuple[dict[str, Any], bool]:
    """读取 JSON 配置；显式路径不存在 E_ARG，读取被拒 E_PERM，BOM/非 UTF-8/非法 JSON/超限 E_JSON。"""
    path = Path(path_text)
    if not path.exists():
        # 默认路径缺失跳过文件层；显式 --config/CSKF_CONFIG 缺失按 D02 退出 1
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found")
        emit_log("WARN", "config.load", EXIT_ARG, "default config missing; skipped")
        return {}, False
    if not path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", "config path is not a regular file")
    try:
        if path.stat().st_size > MAX_CONFIG_BYTES:
            raise CardError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
        raw = path.read_bytes()
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_ARG, "E_ARG", "config file read failed") from exc
    # D02 要求 UTF-8 无 BOM；BOM 与非 UTF-8 都归 E_JSON 退出 3
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config file has UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is not UTF-8") from exc
    try:
        data = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                          parse_constant=_reject_constant)
    except (ValueError, json.JSONDecodeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON invalid") from exc
    if not isinstance(data, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be a JSON object")
    return data, True


def _json_str(data: dict[str, Any], key: str, default: str) -> str:
    """取 JSON 字符串字段；存在但类型不符抛 E_VERIFY（退出 3），缺省用默认值。"""
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be a string")
    return value


def _json_int(data: dict[str, Any], key: str, lo: int, hi: int, default: int) -> int:
    """取 JSON 整数字段；bool 与字符串按类型不符 E_VERIFY，数值越界按 E_ARG。"""
    if key not in data:
        return default
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be an integer")
    if not lo <= value <= hi:
        raise CardError(EXIT_ARG, "E_ARG", f"{key} out of range {lo}..{hi}")
    return value


def _env_int(name: str) -> Optional[int]:
    """读取 CSKF_* 整数环境变量；未设置或空串返回 None，非十进制整数按 E_VERIFY 退出 3。"""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return None
    if not re.fullmatch(r"-?[0-9]+", raw.strip()):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} is not a decimal integer")
    return int(raw.strip(), 10)


def validate_prefix(value: str) -> str:
    """校验 <GIST_DESCRIPTION_PREFIX>：1–32 位小写字母数字，不含 '-' 与 ':'；非法抛 E_ARG。"""
    if not isinstance(value, str) or not PREFIX_RE.fullmatch(value):
        raise CardError(EXIT_ARG, "E_ARG", "gist_description_prefix must match ^[a-z0-9]{1,32}$")
    return value


def validate_paw(value: str) -> str:
    """校验 <AGENT_PAW>：1–64 位 [A-Za-z0-9_.-]，与 _sanitize_paw 保留字符集一致；非法抛 E_ARG。"""
    if not isinstance(value, str) or not PAW_RE.fullmatch(value):
        raise CardError(EXIT_ARG, "E_ARG", "agent_paw must match ^[A-Za-z0-9_.-]{1,64}$")
    return value


def validate_uint(name: str, value: Any, lo: int, hi: int) -> int:
    """校验合并后的数值字段：非整数（含 bool）抛 E_VERIFY，越界抛 E_ARG。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} must be an integer")
    if not lo <= value <= hi:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} out of range {lo}..{hi}")
    return value


def load_config(cli: dict[str, Any]) -> dict[str, Any]:
    """按 D02 四层顺序合并配置并校验：命令行 > CSKF_* > JSON 字段 > 默认值；令牌只 strip 不在此判断格式。"""
    env_cfg = os.environ.get("CSKF_CONFIG", "")
    if cli.get("config") is not None:
        config_path, explicit = cli["config"], True
    elif env_cfg:
        config_path, explicit = env_cfg, True
    else:
        config_path, explicit = DEFAULT_CONFIG_FILE, False
    data, loaded = read_config_file(config_path, explicit)
    # 未知 JSON 字段按 D02 记一次 WARN，不输出字段值；键名截断防止异常长名
    unknown = sorted(set(data) - KNOWN_CONFIG_KEYS)
    if unknown:
        emit_log("WARN", "config.load", EXIT_ARG, "unknown config fields ignored",
                 err="E_ARG: " + ",".join(unknown)[:120])
    # 第三层：JSON 字段（缺省用本卡默认值）；类型不符在辅助函数内归 E_VERIFY
    token = _json_str(data, "gist_token", "")
    prefix = _json_str(data, "gist_description_prefix", DEFAULT_DESCRIPTION_PREFIX)
    paw = _json_str(data, "agent_paw", DEFAULT_AGENT_PAW)
    poll = _json_int(data, "poll_interval", 1, 3600, DEFAULT_POLL_INTERVAL)
    port = _json_int(data, "local_port", 1, 65535, DEFAULT_LOCAL_PORT)
    log_level = _json_str(data, "log_level", DEFAULT_LOG_LEVEL)
    # 第二层：CSKF_* 环境变量；空串视为未设置，不覆盖 JSON 层
    env_token = os.environ.get("CSKF_GIST_TOKEN", "")
    if env_token:
        token = env_token
    env_prefix = os.environ.get("CSKF_GIST_DESCRIPTION_PREFIX", "")
    if env_prefix:
        prefix = env_prefix
    env_paw = os.environ.get("CSKF_AGENT_PAW", "")
    if env_paw:
        paw = env_paw
    env_poll = _env_int("CSKF_POLL_INTERVAL")
    if env_poll is not None:
        poll = env_poll
    env_port = _env_int("CSKF_LOCAL_PORT")
    if env_port is not None:
        port = env_port
    env_level = os.environ.get("CSKF_LOG_LEVEL", "")
    if env_level:
        log_level = env_level
    # 第一层：命令行显式值覆盖一切下层；令牌不设命令行选项，避免出现在进程列表
    if cli.get("description_prefix") is not None:
        prefix = cli["description_prefix"]
    if cli.get("agent_paw") is not None:
        paw = cli["agent_paw"]
    if cli.get("poll_interval") is not None:
        poll = cli["poll_interval"]
    if cli.get("local_port") is not None:
        port = cli["local_port"]
    if cli.get("log_level") is not None:
        log_level = cli["log_level"]
    # 最终校验：strip 令牌后保留原值，空或格式不符由 Contact.start 按上游分支处理
    token = token.strip()
    prefix = validate_prefix(prefix)
    paw = validate_paw(paw)
    poll = validate_uint("poll_interval", poll, 1, 3600)
    port = validate_uint("local_port", port, 1, 65535)
    if log_level not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    # 返回合并后的运行配置；rounds/mode 仅来自命令行与模式默认
    return {"config_path": config_path, "config_loaded": loaded, "gist_token": token,
            "description_prefix": prefix, "agent_paw": paw, "poll_interval": poll,
            "local_port": port, "log_level": log_level,
            "rounds": int(cli.get("rounds", 1)),
            "mode": "selftest" if cli.get("selftest") else "run"}
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层；`CSKF_GIST_TOKEN` 只在运行时注入，空串不覆盖配置文件值；本段不联网、不监听、不写文件。
检测/噪声：无独立行为，随主流程（配置加载与命令分派）触发；`config.load` 只记录未知字段键名，`config.loaded` 只记录令牌 `***` 与是否提供。

### 4. 编解码辅助、gist 描述匹配与 GistUpload 分片容器

本段给出纯函数辅助：`valid_token_format` 复现上游令牌正则匹配，`encode_string`/`decode_bytes_text` 复现 Base64 文本编解码，`description_matches`/`wait_for_paw_match` 复现子串过滤与 `_wait_for_paw` 精确比对，`parse_upload_descriptor` 复现上传描述与文件名的拆分规则，`_import_aiohttp` 延迟导入 `aiohttp` 使自检不依赖第三方包。`GistUpload` 类保存定长分片槽位，重复槽位不覆盖，`export_contents` 在齐套后拼接字节。

本段代码为 `Contact` 与自检共用的纯辅助和分片容器。

```python
# gist_contact_lab.py 第 4/13 段：编解码辅助、gist 描述匹配与 GistUpload 分片容器

def _import_aiohttp() -> Any:
    """延迟导入 aiohttp；--selftest 只用标准库不需要它，--run 缺少时按 E_VERIFY 退出 3。"""
    try:
        import aiohttp  # type: ignore
    except ImportError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        "aiohttp is required for --run; install aiohttp==3.14.4") from exc
    return aiohttp


def valid_token_format(token: str) -> bool:
    """复现上游 valid_config：按 VALID_TOKEN_FORMATS 逐条 re.compile(...).match 校验令牌。"""
    # 注意 Python 的 '$' 可匹配末尾换行前；上游已在 start() 先 strip()，本卡在合并配置时同样 strip
    return any(re.compile(pattern).match(token) for pattern in VALID_TOKEN_FORMATS)


def encode_string(data: bytes) -> str:
    """复现上游 _encode_string：字节串 Base64 编码为 UTF-8 文本，用于 gist 文件内容。"""
    return base64.b64encode(data).decode("utf-8")


def decode_bytes_text(text: str) -> str:
    """复现未归档 BaseWorld.decode_bytes：Base64 解码为文本、UTF-8 忽略非法字节并去掉 CR/LF。"""
    try:
        decoded = base64.b64decode(text.encode("ascii")).decode("utf-8", errors="ignore")
    except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
        # 非法 Base64 归 E_VERIFY（退出 3）；调用方在 get_* 外层的 try/except 记 ERROR
        raise CardError(EXIT_VERIFY, "E_VERIFY", "invalid base64 payload") from exc
    return decoded.replace("\r\n", "").replace("\n", "")


def description_matches(description: str, comm_type: str) -> bool:
    """复现上游第 221 行过滤：comm_type 作为 description 子串出现即匹配，不是前缀或精确比较。"""
    return comm_type in description


def wait_for_paw_match(descriptions: Iterable[str], paw: str, comm_type: str) -> bool:
    """复现上游第 226–230 行 _wait_for_paw：存在 description 精确等于 '<comm_type>-<paw>' 返回 True。"""
    expected = f"{comm_type}-{paw}"
    # 只比较 description 字符串，不检查文件内容、属主或更新时间
    return any(desc == expected for desc in descriptions)


def parse_upload_descriptor(description: str, filename_field: str) -> Optional[tuple[str, str, str, int, int]]:
    """解析上传 gist：description 按 ':' 拆 5 段，文件名按 '-' 取第 2 段 paw；失败返回 None。"""
    metadata = description.split(":")
    paw_info = filename_field.split("-")
    # 上游 L129：不足 5 段或 paw 段不足 2 段即判解析失败，调用方记 ERROR 并结束本轮上传处理
    if len(paw_info) < 2 or len(metadata) < 5:
        return None
    paw, upload_id = paw_info[1], metadata[1]
    try:
        filename = decode_bytes_text(metadata[2])
        curr_chunk = int(metadata[3])
        num_chunks = int(metadata[4])
    except (CardError, ValueError):
        # 文件名为非法 Base64 或分片号为非整数时按解析失败处理
        return None
    return paw, upload_id, filename, curr_chunk, num_chunks


class GistUpload:
    """复现上游 Contact.GistUpload：定长槽位按 chunk_index 收集分片，齐套后拼接导出。"""

    def __init__(self, upload_id: str, filename: str, num_chunks: int):
        self.upload_id = upload_id      # 上传会话标识，来自 description 第 2 段
        self.filename = filename        # 解码后的原始文件名
        self.chunks: list[Optional[bytes]] = [None] * num_chunks
        self.required_chunks = num_chunks
        self.completed_chunks = 0
        self.exported = False           # 导出标记，_ready_to_export 据此避免重复写盘

    def add_chunk(self, chunk_index: int, contents: bytes) -> None:
        """写入分片；槽位已有内容时不覆盖也不重复计数，与上游第 36–39 行一致。"""
        if self.chunks[chunk_index] is None:
            self.chunks[chunk_index] = contents
            self.completed_chunks += 1

    def is_complete(self) -> bool:
        """齐套条件：已收集分片数等于声明分片数。"""
        return self.completed_chunks == self.required_chunks

    def export_contents(self) -> bytes:
        """标记已导出并按序号拼接分片；调用方须先确认 is_complete，否则 b''.join 遇 None 抛 TypeError。"""
        self.exported = True
        return b"".join(self.chunks)  # type: ignore[arg-type]
```
条件：见卡头前提；本段为纯内存函数与容器，不联网、不写文件；`parse_upload_descriptor` 只做格式解析，不校验 paw 字符集，安全目录名检查在 `_submit_uploaded_file` 进行。
检测/噪声：无独立行为，随主流程（轮询读取、下行投递、上传合并与 `--selftest`）触发。

### 5. Contact 初始化、令牌校验、启动与轮询循环

本段定义 `Contact` 的构造函数、`valid_config`、`start`、`_start_operation_loop`、`gist_operation_loop` 与 `run_cycle`、`handle_beacons`。`start` 忠实复现上游空令牌/格式不符只记 INFO 日志并返回 False 的分支；`gist_operation_loop` 按 `results`→`beacon`→`upload` 顺序处理并每轮休眠 `<POLL_INTERVAL>` 秒，`max_rounds` 来自 `--rounds`，轮次间可选钩子供实验模拟 agent 使用。

本段代码定义接触点状态与轮询调度，网络请求方法在后续两段。

```python
# gist_contact_lab.py 第 5/13 段：Contact 初始化、令牌校验、启动与轮询循环

class Contact:
    """对照 contact_gist.py 的接触点核心；只连接本机回环 mock Gist REST 服务，不访问外部网络。"""

    VALID_TOKEN_FORMATS = VALID_TOKEN_FORMATS

    def __init__(self, config: dict[str, Any], heartbeat: Any,
                 payload_reader: Optional[Callable[[str, Any], bytes]] = None) -> None:
        """保存配置、心跳桩与回环基址；pending_uploads 按 paw→upload_id 两级字典记录分片。"""
        self.name = "gist"
        self.description = "Use gist for C2"
        self.config = config
        self.heartbeat = heartbeat
        self.token = ""                 # 只有 start() 校验通过后才写入，日志从不输出
        self.base_url = f"http://127.0.0.1:{config['local_port']}"
        self.poll_interval = int(config["poll_interval"])
        self.max_rounds = int(config.get("rounds", 1)) if config.get("mode") == "run" else 0
        self.payload_reader = payload_reader or (lambda name, beacon: b"")
        self.pending_uploads: defaultdict[str, dict[str, GistUpload]] = defaultdict(dict)
        self.exfil_root = Path("./gist-lab-exfil")
        self.after_cycle: Optional[Callable[["Contact"], Any]] = None  # 仅实验编排使用的轮次间钩子
        self._loop_task: Optional[asyncio.Task[None]] = None
        self._rounds_done = 0

    def valid_config(self, token: str) -> bool:
        """按 VALID_TOKEN_FORMATS 用 re.compile(...).match 校验令牌，任一正则命中即通过。"""
        return any(re.compile(pattern=token_regex).match(token)
                   for token_regex in self.VALID_TOKEN_FORMATS)

    async def start(self) -> bool:
        """复现上游 L62–72：读取并 strip 令牌；空或格式不符仅记 INFO 日志、不启动，返回 False。"""
        token = (self.config.get("gist_token") or "").strip()
        if not token:
            # 上游空令牌分支：只记日志不启动，不抛异常
            emit_log("INFO", "contact.start", 0,
                     "No Github Gist personal API token provided. Gist C2 contact will not be started.")
            return False
        if not self.valid_config(token):
            # 上游格式不符分支：同样只记日志不启动；不记录令牌本身或 Authorization 头
            emit_log("INFO", "contact.start", 0,
                     "Invalid Github Gist personal API token provided. Gist C2 contact will not be started.")
            return False
        self.token = token
        emit_log("DEBUG", "contact.start", 0,
                 "Github Gist personal API token format accepted. Starting Gist C2 contact.")
        self._start_operation_loop()
        return True

    def _start_operation_loop(self) -> None:
        """上游 L74–76：在事件循环上创建后台任务运行 gist_operation_loop；本卡保存任务句柄供编排等待。"""
        loop = asyncio.get_running_loop()
        self._loop_task = loop.create_task(self.gist_operation_loop())

    async def gist_operation_loop(self) -> None:
        """上游 L78–83：每轮依次处理 results/beacon/upload，轮次完成后按 poll_interval 休眠。"""
        while True:
            # 顺序固定为 results → beacon → upload；results 先处理时可能先生成空 instructions gist
            await self.run_cycle()
            self._rounds_done += 1
            if self.after_cycle is not None:
                # 实验模拟 agent 在轮次间消费 gist 并注入后续消息；生产语义无此步骤
                await self.after_cycle(self)
            if self.max_rounds and self._rounds_done >= self.max_rounds:
                emit_log("INFO", "poll.done", 0,
                         f"gist operation loop finished {self._rounds_done} rounds")
                return
            await asyncio.sleep(self.poll_interval)

    async def run_cycle(self) -> None:
        """执行一轮上游循环体：handle_beacons(get_results)、handle_beacons(get_beacons)、handle_uploads(get_uploads)。"""
        await self.handle_beacons(await self.get_results())
        await self.handle_beacons(await self.get_beacons())
        await self.handle_uploads(await self.get_uploads())

    async def handle_beacons(self, beacons: list[dict[str, Any]]) -> None:
        """上游 L88–96：逐条补 contact 默认值，调 handle_heartbeat，再依次发 payloads 与 instructions。"""
        for beacon in beacons:
            # 上游不覆盖已有 contact 字段；缺失时记为 'gist'
            beacon["contact"] = beacon.get("contact", self.name)
            agent, instructions = await self.heartbeat.handle_heartbeat(**beacon)
            # 即使 instructions 为空也会走这两个下发入口；由 _wait_for_paw 决定是否真正 POST
            await self._send_payloads(agent, instructions)
            await self._send_instructions(agent, instructions)
```
条件：见卡头前提；`start` 在令牌为空或格式不符时不创建任务、不建监听；`--run` 的轮次数由 `--rounds` 控制，`--selftest` 不调用本类。
检测/噪声：`start` 校验通过后记 `contact.start` DEBUG 日志；随后轮询表现为对回环 mock 的周期 `GET /gists`、`GET /raw/...`、`DELETE /gists/<id>` 与 `POST /gists`（`instructions-<paw>`/`payloads-<paw>`，`public=False`）。

### 6. 入站 gist 过滤、raw 读取、读后删除与 base64 解码

本段实现上游 `get_results`、`get_beacons`、`get_uploads`、`_get_raw_gist_info`、`_get_gist_data` 与 `_wait_for_paw`：先列举 gist，按 `description` 子串过滤并展开每个文件，用 `raw_url` 取原文，全部读取后调用 `_delete_gists` 删除匹配 id，最后把 Base64 文本解为 JSON 或把上传内容解码为分片字节。各 `get_*` 吞掉异常记 ERROR 并返回空列表，与上游一致；`_wait_for_paw` 每次重新列举并按精确描述比对。

本段代码定义入站读取与去重查询方法。

```python
# gist_contact_lab.py 第 6/13 段：入站 gist 过滤、raw 读取、读后删除与 base64 解码

    async def get_results(self) -> list[dict[str, Any]]:
        """上游 L98–109：拉 description 含 results 的 gist，raw 文本 base64 解出 JSON 后返回列表。"""
        try:
            encoded_blobs = [item[0] for item in await self._get_gist_data(comm_type="results")]
            # file_svc.decode_bytes 等价实现：Base64→UTF-8 文本（忽略非法字节、去 CR/LF），再 json.loads
            return [json.loads(decode_bytes_text(blob)) for blob in encoded_blobs]
        except Exception as exc:
            # 上游吞掉所有异常、记 ERROR 后返回空列表，轮询继续
            emit_log("ERROR", "gist.results", EXIT_VERIFY,
                     "Retrieving results over c2 (Contact) failed", err=f"E_VERIFY: {type(exc).__name__}")
            return []

    async def get_beacons(self) -> list[dict[str, Any]]:
        """上游 L111–122：拉 description 含 beacon 的 gist，raw 文本 base64 解出 JSON 后返回列表。"""
        try:
            encoded_blobs = [item[0] for item in await self._get_gist_data(comm_type="beacon")]
            return [json.loads(decode_bytes_text(blob)) for blob in encoded_blobs]
        except Exception as exc:
            emit_log("ERROR", "gist.beacons", EXIT_VERIFY,
                     "Retrieving beacons over c2 (Contact) failed", err=f"E_VERIFY: {type(exc).__name__}")
            return []

    async def get_uploads(self) -> list[tuple[bytes, str, str]]:
        """上游 L145–155：拉 description 含 upload 的 gist，返回 (base64 解码后的分片字节, description, 文件名)。"""
        try:
            upload_gists = await self._get_gist_data(comm_type="upload")
            # 上游列表推导式 (b64decode(g[0]), g[2], g[3])：分片内容在这里已 b64decode
            return [(base64.b64decode(g[0]), g[2], g[3]) for g in upload_gists]
        except Exception as exc:
            emit_log("ERROR", "gist.uploads", EXIT_VERIFY,
                     "Receiving file uploads over c2 (Contact) failed", err=f"E_VERIFY: {type(exc).__name__}")
            return []

    async def _get_raw_gist_info(self, comm_type: str) -> list[tuple[str, str, str, str]]:
        """上游 L215–221：GET /gists 后按 description 子串过滤，展开每个文件为 (raw_url, id, description, filename)。"""
        gists = await self._get_gists()
        out: list[tuple[str, str, str, str]] = []
        for gist in gists:
            description = gist.get("description") or ""
            files = gist.get("files") or {}
            if not isinstance(files, dict):
                # 响应结构不符按 E_VERIFY 处理，由 get_* 外层捕获
                raise CardError(EXIT_VERIFY, "E_VERIFY", "gist files field is not an object")
            for file_key, file_meta in files.items():
                # 上游对每个 gist 的每个文件都产出条目，只要 description 含 comm_type
                if not isinstance(file_meta, dict):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "gist file metadata is not an object")
                if description_matches(description, comm_type):
                    out.append((str(file_meta.get("raw_url", "")), str(gist.get("id", "")),
                                description, str(file_meta.get("filename", file_key))))
        # 记一条 DEBUG 汇总，便于对照每轮列表结果；不打印 raw_url 查询串
        emit_log("DEBUG", "gist.filter", 0,
                 f"gist filter comm_type={comm_type} matched={len(out)}")
        return out

    async def _get_gist_data(self, comm_type: str) -> list[tuple[str, str, str, str]]:
        """上游 L232–240：取匹配 gist 的 raw 原文，随后按 id 删除这些 gist，返回 (content, id, description, filename)。"""
        raw_infos = await self._get_raw_gist_info(comm_type=comm_type)
        gist_data: list[tuple[str, str, str, str]] = []
        for raw_url, gist_id, description, filename in raw_infos:
            # raw_url 必须是本机 mock 基址；_fetch_content 会再做前缀校验
            content = await self._fetch_content(raw_url)
            gist_data.append((content, gist_id, description, filename))
        # 先读后删：所有匹配 gist 在读取后统一删除；删除异常会中断本次返回（见卡片失败分支）
        await self._delete_gists(gist_ids=[item[1] for item in raw_infos])
        return gist_data

    async def _wait_for_paw(self, paw: str, comm_type: str) -> bool:
        """上游 L226–230：GET /gists 检查是否存在 description 精确等于 '<comm_type>-<paw>' 的 gist 用于去重。"""
        gists = await self._get_gists()
        descriptions = [str(gist.get("description", "")) for gist in gists]
        matched = wait_for_paw_match(descriptions, paw, comm_type)
        if matched:
            emit_log("DEBUG", "gist.dedup", 0, f"existing gist description matches {comm_type}-{paw}")
        return matched
```
条件：见卡头前提；所有请求指向 `127.0.0.1:<LOCAL_PORT>` 的 mock 端；单个 gist 多文件会产生多条记录并对同一 id 重复删除；`_delete_gists` 无逐项捕获，删除失败会导致 `get_*` 整批返回空列表。
检测/噪声：轮询产生周期性 `GET /gists` 与 `GET /raw/<id>/<name>`、紧随其后的 `DELETE /gists/<id>`；`description` 为 `<prefix>-beacon-<paw>`、`<prefix>-results-<paw>`、`upload:...`；去重查询额外增加一次 `GET /gists`。

### 7. 下行指令与载荷 gist 投递

本段实现 `_send_instructions`、`_post_instructions`、`_send_payloads`、`_post_payloads`、`_get_payload_content` 与 `_build_gist_content`。响应对象含 `paw`、`sleep`（`agent.calculate_sleep()`）、`watchdog` 与两层 JSON 编码的 `instructions`，可选 `new_contact`、`executor_change`，整体 Base64 后投递 `instructions-<paw>`；载荷先 Base64 再投递 `payloads-<paw>-<filename>`。两者在 POST 前都用 `_wait_for_paw` 去重，异常吞掉记 WARN。

本段代码定义下行构造、去重与发送方法。

```python
# gist_contact_lab.py 第 7/13 段：下行指令与载荷 gist 投递

    async def _send_instructions(self, agent: Any, instructions: list[Any]) -> None:
        """上游 L157–168：组装心跳响应，可选 new_contact/executor_change，Base64 编码后投递 instructions-<paw> gist。"""
        response = dict(paw=agent.paw,
                        sleep=await agent.calculate_sleep(),
                        watchdog=agent.watchdog,
                        instructions=json.dumps([json.dumps(i.display) for i in instructions]))
        # 待切换接触点与当前不同时附带 new_contact，并记 DEBUG（同上游 L162–164）
        if agent.pending_contact != agent.contact:
            response["new_contact"] = agent.pending_contact
            emit_log("DEBUG", "agent.switch", 0,
                     f"Sending agent instructions to switch from C2 channel {agent.contact} to {agent.pending_contact}")
        # 有待分配 executor 变更时取出并清空，附带 executor_change（同上游 L165–167）
        if agent.executor_change_to_assign:
            response["executor_change"] = agent.assign_pending_executor_change()
            emit_log("DEBUG", "agent.executor", 0, "Asking agent to update executor")
        # 整个响应 JSON 先 UTF-8 编码再 Base64（_encode_string），作为 gist 文件文本内容
        await self._post_instructions(encode_string(json.dumps(response).encode("utf-8")), agent.paw)

    async def _post_instructions(self, text: str, paw: str) -> Any:
        """上游 L170–177：_wait_for_paw 去重后创建 description='instructions-<paw>'、public=False 的 gist。"""
        try:
            if await self._wait_for_paw(paw, comm_type="instructions"):
                # 已有同描述 gist 时保留原 gist，不重复 POST（上游直接 return None）
                emit_log("DEBUG", "instruction.dedup", 0,
                         f"instructions-{paw} exists; skip posting duplicate")
                return None
            # 文件名键用随机 uuid4，避免与已有文件冲突；上游第 175 行同样处理
            files = {str(uuid.uuid4()): dict(content=text)}
            return await self._post_gist(self._build_gist_content(comm_type="instructions",
                                                                   paw=paw, files=files))
        except Exception as exc:
            # 上游吞掉异常并记 WARNING，返回 None；下一轮可能再次尝试
            emit_log("WARN", "instruction.post", EXIT_NET,
                     "Posting instructions over c2 (Contact) failed!",
                     err=f"E_NET: {type(exc).__name__}")
            return None

    async def _send_payloads(self, agent: Any, instructions: list[Any]) -> None:
        """上游 L179–183：逐条指令的每个 payload 读取内容，按 '<paw>-<filename>' 作为描述后缀投递。"""
        for instruction in instructions:
            for payload in getattr(instruction, "payloads", []) or []:
                filename, payload_contents = await self._get_payload_content(payload, agent)
                # 上游把 paw 形参传成 '<paw>-<filename>'，最终描述为 'payloads-<paw>-<filename>'
                await self._post_payloads(filename, payload_contents, f"{agent.paw}-{filename}")

    async def _post_payloads(self, filename: str, payload_contents: bytes, paw: str) -> Any:
        """上游 L185–192：以 payload 文件名建单文件私有 gist；_wait_for_paw 按传入的 paw 参数精确比对描述。"""
        try:
            files = {filename: dict(content=encode_string(payload_contents))}
            # len(files)<1 在单文件构造下不会成立，仍保留以对应上游条件
            if len(files) < 1 or await self._wait_for_paw(paw, comm_type="payloads"):
                emit_log("DEBUG", "payload.dedup", 0,
                         "payload gist exists; skip posting duplicate")
                return None
            return await self._post_gist(self._build_gist_content(comm_type="payloads",
                                                                   paw=paw, files=files))
        except Exception as exc:
            emit_log("WARN", "payload.post", EXIT_NET,
                     "Posting payload over c2 (Contact) failed!",
                     err=f"E_NET: {type(exc).__name__}")
            return None

    async def _get_payload_content(self, payload: str, beacon: Any) -> tuple[str, bytes]:
        """上游 L242–246：读取 payload 内容；本卡只允许自备测试载荷读取器，不接 special_payloads 动态生成。"""
        try:
            data = self.payload_reader(payload, beacon)
        except Exception as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "payload reader failed") from exc
        if not isinstance(data, (bytes, bytearray)):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "payload content must be bytes")
        # 限制单载荷大小与响应体同上限，避免测试服务内存异常
        if len(data) > MAX_HTTP_BODY:
            raise CardError(EXIT_VERIFY, "E_FRAME", "payload content exceeds 1 MiB")
        return payload, bytes(data)

    @staticmethod
    def _build_gist_content(comm_type: str, paw: str, files: dict[str, Any]) -> dict[str, Any]:
        """上游 L248–250：description='<comm_type>-<paw>'，public=False，files 为 Gist API 文件映射。"""
        return dict(description=f"{comm_type}-{paw}", public=False, files=files)
```
条件：见卡头前提；仅 `--run` 使用；载荷由自备测试读取器返回固定演示字节，不读磁盘、不执行；`instructions` 含双层 JSON 编码，解码须两次 `json.loads`。
检测/噪声：对回环 mock 的 `POST /gists` 请求，描述分别为 `instructions-<paw>` 与 `payloads-<paw>-<filename>`、`public=False`、文件内容为 Base64 文本；真实环境中对应 Gist 创建 API 与私有 gist 写入。

### 8. 上传 gist 解析、分片收集、合并与落盘

本段实现 `handle_uploads`、`_store_file_chunk`、`_ready_to_export` 与 `_submit_uploaded_file`。`handle_uploads` 用 `parse_upload_descriptor` 解析描述与文件名，失败时按上游记 ERROR 并 `return` 结束本轮剩余上传；`_store_file_chunk` 按 `paw`→`upload_id` 建 `GistUpload` 并以 `curr_chunk-1` 写槽位（本卡另校验分片范围与分片数一致）；齐套且未导出时 `_submit_uploaded_file` 在 `./gist-lab-exfil/<paw>/` 保存 `<filename>-<upload_id[:10]>`。

本段代码定义上传解析、合并与本地落盘方法。

```python
# gist_contact_lab.py 第 8/13 段：上传 gist 解析、分片收集、合并与落盘

    async def handle_uploads(self, upload_gist_info: list[tuple[bytes, str, str]]) -> None:
        """上游 L124–143：解析上传描述 5 段元数据与文件名 paw 段，存分片，齐套后提交文件中转。"""
        for upload in upload_gist_info:
            file_contents, description, filename_field = upload[0], upload[1], upload[2]
            parsed = parse_upload_descriptor(description, filename_field)
            if parsed is None:
                # 上游 L129–131 记 ERROR 后直接 return：本轮剩余上传不再处理
                emit_log("ERROR", "upload.recv", EXIT_VERIFY,
                         "Parsing GIST upload data failed. Paw information not provided.")
                return
            paw, upload_id, filename, curr_chunk, num_chunks = parsed
            emit_log("DEBUG", "upload.recv", 0,
                     f"Received uploaded file chunk {curr_chunk} out of {num_chunks} for paw {paw}, upload ID {upload_id}, filename {filename}")
            try:
                # 写入分片：上游传 curr_chunk-1（1 起始转 0 起始）；本卡额外校验范围
                await self._store_file_chunk(paw, upload_id, filename, file_contents, curr_chunk, num_chunks)
            except (IndexError, ValueError, CardError) as exc:
                # 分片越界/内存上限/描述变更等异常分片记 ERROR 后跳过该片，不影响其余条目
                emit_log("ERROR", "upload.chunk", EXIT_VERIFY, "upload chunk rejected",
                         err=f"E_VERIFY: {exc}")
                continue
            if await self._ready_to_export(paw, upload_id):
                # 该 upload_id 首次齐套时提交；GistUpload.exported 防止重复写盘
                await self._submit_uploaded_file(paw, upload_id)

    async def _store_file_chunk(self, paw: str, upload_id: str, filename: str,
                                contents: bytes, curr_chunk: int, total_chunks: int) -> None:
        """上游 L194–200：按 paw→upload_id 取/建 GistUpload，把分片放入 curr_chunk-1 槽位。"""
        # 本卡防护：分片总数 1–1024、分片编号 1..total_chunks，避免上游未校验的 IndexError/内存放大
        if total_chunks < 1 or total_chunks > MAX_UPLOAD_CHUNKS:
            raise ValueError("num_chunks out of range")
        if curr_chunk < 1 or curr_chunk > total_chunks:
            raise ValueError("curr_chunk out of range")
        pending_upload = self.pending_uploads[paw].get(upload_id)
        if not pending_upload:
            # 新上传：按 total_chunks 建定长槽位数组
            pending_upload = GistUpload(upload_id, filename, total_chunks)
            self.pending_uploads[paw][upload_id] = pending_upload
        elif pending_upload.required_chunks != total_chunks:
            # 同一 upload_id 的分片数变化时拒绝，避免重组长度错位
            raise ValueError("num_chunks changed for upload_id")
        # 上游第 200 行：add_chunk(curr_chunk - 1, contents)；重复槽位不覆盖
        pending_upload.add_chunk(curr_chunk - 1, contents)

    async def _ready_to_export(self, paw: str, upload_id: str) -> bool:
        """上游 L202–204：分片齐套且尚未导出时返回 True。"""
        pending_upload = self.pending_uploads[paw].get(upload_id)
        return (pending_upload is not None and pending_upload.is_complete()
                and not pending_upload.exported)

    async def _submit_uploaded_file(self, paw: str, upload_id: str) -> None:
        """上游 L206–213：按 paw 建 exfil 子目录，保存 '<filename>-<upload_id[:10]>' 合并文件。"""
        upload_info = self.pending_uploads[paw].get(upload_id)
        if upload_info is None:
            return
        # 上游用 normpath('/'+paw).lstrip('/') 构造目录名；本卡要求 paw 只含安全字符且不含路径分隔符
        if not PAW_RE.fullmatch(paw) or "/" in paw or "\\" in paw or ".." in paw:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "upload paw is not a safe directory name")
        # 合并文件名前缀取 upload_id 前 10 字符；校验文件名不含路径分隔符或 '..'
        unique_filename = f"{upload_info.filename}-{upload_id[0:10]}"
        if "/" in unique_filename or "\\" in unique_filename or ".." in unique_filename:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "upload filename is unsafe")
        data = upload_info.export_contents()
        # 写入本地 exfil 目录；目录创建与写盘被拒归 E_PERM(4)，其他 I/O 错误归 E_ARG(1)
        try:
            target_dir = self.exfil_root / paw
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / unique_filename).write_bytes(data)
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "exfil file write denied") from exc
        except OSError as exc:
            raise CardError(EXIT_ARG, "E_ARG", "exfil file write failed") from exc
        emit_log("INFO", "upload.complete", 0,
                 f"uploaded file saved for paw {paw}", bytes_=len(data))
        emit_log("DEBUG", "upload.complete", 0,
                 f"Uploaded file {paw}/{unique_filename}")
```
条件：见卡头前提；`--run` 且 `--rounds 2` 时才会收到模拟上传并写 `./gist-lab-exfil/<paw>/<filename>-<upload_id[:10]>`；写盘前校验 paw 与文件名不含路径分隔符或 `..`；上游在 paw 段不足时直接 `return` 跳过本轮剩余上传。
检测/噪声：本机文件系统出现 `./gist-lab-exfil/<paw>/` 目录与合并文件（Windows 可产生 Sysmon 11 `FileCreate`，Linux 可产生文件创建审计）；mock 端先有 `GET /gists`、`GET /raw/...`、`DELETE /gists/<id>`，服务端无额外网络行为。

### 9. 回环 mock Gist REST 客户端

本段实现 `_auth_headers`、`_url`、`_request`、`_post_gist`、`_get_gists`、`_delete_gists` 与 `_fetch_content`，对应上游 `api_access` 装饰器与 `_post_gist`、`_get_gists`、`_delete_gists`、`_fetch_content`、`_delete`、`_fetch`、`_post`。每次请求新建 `aiohttp.ClientSession`，带 `Authorization: token <GIST_TOKEN>` 头（与上游一致），并校验目标必须属于 `http://127.0.0.1:<LOCAL_PORT>`，按 HTTP 状态映射 `E_AUTH`/`E_PERM`/`E_RATE_LIMIT`/`E_INTERNAL`/`E_NOT_FOUND`/`E_VERIFY`/`E_FRAME` 与超时/连接错误。

本段代码定义 `Contact` 的 REST 请求方法。

```python
# gist_contact_lab.py 第 9/13 段：回环 mock Gist REST 客户端

    def _auth_headers(self) -> dict[str, str]:
        """复现上游 api_access 的请求头：Authorization: token <TOKEN>；不含查询串与 userinfo。"""
        return {"Authorization": f"token {self.token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "cskf-gist-lab/1.0"}

    def _url(self, path: str) -> str:
        """把相对路径拼到回环 mock 基址；只用于 127.0.0.1 上的自建服务。"""
        return self.base_url.rstrip("/") + path

    async def _request(self, method: str, url: str, json_body: Optional[dict[str, Any]] = None) -> str:
        """统一 REST 请求：每次调用新建会话（同上游 api_access），按 HTTP 状态映射 D02 短码与退出码。"""
        aiohttp = _import_aiohttp()
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT)
        # 仅访问回环 mock；禁止把 Authorization 发到非本机地址（raw_url 也走此检查）
        if not url.startswith(self.base_url.rstrip("/") + "/"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "request target is not local mock gist service")
        started = time.monotonic()
        try:
            # 与上游 api_access 一致：每次请求新建 ClientSession 并关闭 TLS 校验
            # 本卡传输为回环 http；ssl=False 仅用于将来替换自签测试证书时与原逻辑对照
            async with aiohttp.ClientSession(headers=self._auth_headers(), timeout=timeout,
                                             connector=aiohttp.TCPConnector(ssl=False)) as session:
                async with session.request(method, url, json=json_body) as response:
                    body = await response.text()
                    # 响应体超限按 E_FRAME(3) 拒绝，避免异常放大
                    if len(body.encode("utf-8")) > MAX_HTTP_BODY:
                        raise CardError(EXIT_VERIFY, "E_FRAME", "mock response exceeds 1 MiB")
                    # 401 映射 E_AUTH、403 映射 E_PERM；两者都不重试
                    if response.status in (401, 403):
                        short = "E_AUTH" if response.status == 401 else "E_PERM"
                        raise CardError(EXIT_PERM, short, f"mock gist API returned {response.status}")
                    # 429 映射 E_RATE_LIMIT、5xx 映射 E_INTERNAL；均为退出码 2
                    if response.status == 429:
                        raise CardError(EXIT_NET, "E_RATE_LIMIT", "mock gist API rate limited")
                    if response.status >= 500:
                        raise CardError(EXIT_NET, "E_INTERNAL", f"mock gist API returned {response.status}")
                    # 404 按 E_NOT_FOUND(1)，其余 4xx 按 E_VERIFY(3)
                    if response.status >= 400:
                        short = "E_NOT_FOUND" if response.status == 404 else "E_VERIFY"
                        code = EXIT_ARG if response.status == 404 else EXIT_VERIFY
                        raise CardError(code, short, f"mock gist API returned {response.status}")
                    elapsed = int((time.monotonic() - started) * 1000)
                    emit_log("DEBUG", "http.request", 0,
                             f"mock gist API {method} status={response.status}",
                             bytes_=len(body.encode("utf-8")), duration_ms=elapsed)
                    return body
        except CardError:
            raise
        except asyncio.TimeoutError as exc:
            # 请求或读取超时归 E_TIMEOUT(2)，不写响应内容
            raise CardError(EXIT_NET, "E_TIMEOUT", "mock gist API request timeout") from exc
        except aiohttp.ClientConnectorError as exc:
            # 连接被拒/回环服务未启动归 E_NET(2)
            raise CardError(EXIT_NET, "E_NET", "cannot connect to local mock gist service") from exc
        except aiohttp.ClientError as exc:
            # 其余客户端网络错误归 E_NET(2)，只记异常类名与简短原因
            raise CardError(EXIT_NET, "E_NET", f"mock gist API client error: {type(exc).__name__}") from exc

    async def _post_gist(self, gist_content: dict[str, Any]) -> str:
        """上游 L252–254 对应：POST /gists 创建 gist 并返回响应文本；本卡基址为回环 mock。"""
        started = time.monotonic()
        body = await self._request("POST", self._url("/gists"), json_body=gist_content)
        description = str(gist_content.get("description", ""))
        public_flag = bool(gist_content.get("public", False))
        emit_log("INFO", "gist.create", 0,
                 f"created gist description={description} public={public_flag}",
                 bytes_=len(body.encode("utf-8")),
                 duration_ms=int((time.monotonic() - started) * 1000))
        return body

    async def _get_gists(self) -> list[dict[str, Any]]:
        """上游 L256–258 对应：GET /gists 列出令牌可见 gist，解析 JSON 数组；非数组归 E_JSON。"""
        body = await self._request("GET", self._url("/gists"))
        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", "gist list response is not JSON") from exc
        if not isinstance(data, list):
            raise CardError(EXIT_VERIFY, "E_JSON", "gist list response is not a JSON array")
        return data

    async def _delete_gists(self, gist_ids: list[str]) -> None:
        """上游 L260–263 对应：逐个 DELETE /gists/<id>；与上游一致无单项捕获，失败会中断整个读取流程。"""
        for gist_id in gist_ids:
            await self._request("DELETE", self._url(f"/gists/{gist_id}"))
            # 删除成功记一条 DEBUG；不记录返回文本（上游 _delete 返回 ISO-8859-1 文本但未使用）
            emit_log("DEBUG", "gist.delete", 0, "gist deleted after read")

    async def _fetch_content(self, url: str) -> str:
        """上游 L265–267 对应：GET raw_url 取 gist 文件原文；本卡只接受回环 mock 生成的 raw_url。"""
        # _request 会再次校验前缀；这里提前给出清晰错误信息，避免误访问外部地址
        if not url.startswith(self.base_url.rstrip("/") + "/"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "gist raw_url is not served by local mock")
        return await self._request("GET", url)
```
条件：见卡头前提；`--run` 需 `aiohttp==3.14.4`；所有 URL 必须是 `http://127.0.0.1:<LOCAL_PORT>` 前缀，配置不允许外部基址；上游的 `_delete`/`_fetch`/`_post` 静态封装由本段 `_request` 统一实现。
检测/噪声：本段对应真实环境中的周期性 `GET /gists`、`GET /raw/<id>/<file>`、`DELETE /gists/<id>` 与 `POST /gists`，并把 `Authorization: token <GIST_TOKEN>` 头写入每个请求；测试时网络侧仅见回环流量，日志不输出该头。

### 10. 本机回环模拟 Gist REST 服务

本段实现 `MockGistState` 与 `create_mock_gist_app`：内存保存 gist 元数据、文件原文与审计条目；`GET /gists` 返回 gist 数组（含按当前回环 origin 生成的 `raw_url`），`POST /gists` 创建 gist（记录 `description` 与 `public`），`DELETE /gists/<id>` 删除，`GET /raw/<id>/<name>` 返回原文字符串；所有路由先校验 `Authorization: token <expected_token>`，不匹配返回 401。服务仅由 `run_lab` 绑定 `127.0.0.1`，访问日志关闭，不持久化。

本段代码定义 mock 服务状态与路由处理函数。

```python
# gist_contact_lab.py 第 10/13 段：本机回环模拟 Gist REST 服务与审计记录

class MockGistState:
    """进程内 mock Gist 存储：gists、raw 文本内容与请求审计列表；不持久化、不访问外部网络。"""

    def __init__(self, expected_token: str) -> None:
        self.expected_token = expected_token
        self.gists: dict[str, dict[str, Any]] = {}
        self.contents: dict[tuple[str, str], str] = {}
        self.audit: list[dict[str, Any]] = []
        self.counter = 0
        self.simulated_rounds = 0

    def create_gist(self, description: str, files: dict[str, Any], public: bool, origin: str) -> dict[str, Any]:
        """在内存创建 gist 并返回带回环 raw_url 的对象；files 值为 {content: 文本}。"""
        self.counter += 1
        gist_id = f"mock{self.counter:08d}"  # 本地唯一 id，模拟 Gist API 的 gist id
        gist_files: dict[str, dict[str, Any]] = {}
        for filename, meta in files.items():
            # 调用方传 {content: 文本}；非 dict 时按字符串转存，保持宽松以复现 API 适配
            content = meta.get("content", "") if isinstance(meta, dict) else str(meta)
            if not isinstance(content, str):
                content = str(content)
            self.contents[(gist_id, filename)] = content
            gist_files[filename] = {"filename": filename,
                                    "raw_url": f"{origin}/raw/{gist_id}/{filename}",
                                    "size": len(content.encode("utf-8"))}
        gist = {"id": gist_id, "description": description, "public": bool(public), "files": gist_files}
        self.gists[gist_id] = gist
        return gist


def create_mock_gist_app(state: MockGistState, aiohttp_mod: Any) -> Any:
    """构造 aiohttp.web 应用：GET/POST /gists、DELETE /gists/{id}、GET /raw/{id}/{name}，全部校验 token 头。"""
    web = aiohttp_mod.web

    def check_auth(request: Any) -> bool:
        """校验 Authorization 头是否精确等于 'token <expected_token>'；不打印头内容。"""
        return request.headers.get("Authorization", "") == f"token {state.expected_token}"

    async def list_gists(request: Any) -> Any:
        """GET /gists：返回当前 gist 数组；记录审计条目（方法、路径、描述列表）。"""
        if not check_auth(request):
            state.audit.append({"method": "GET", "path": "/gists", "status": 401})
            return web.json_response({"message": "Bad credentials"}, status=401)
        items = []
        for gist in state.gists.values():
            files = {}
            for fn, meta in gist["files"].items():
                # raw_url 在响应时按当前回环 origin 重建，确保客户端只访问 127.0.0.1
                files[fn] = {"filename": meta["filename"],
                             "raw_url": f"{request.scheme}://{request.host}/raw/{gist['id']}/{fn}",
                             "size": meta["size"]}
            items.append({"id": gist["id"], "description": gist["description"],
                          "public": gist["public"], "files": files})
        state.audit.append({"method": "GET", "path": "/gists", "status": 200,
                            "count": len(items),
                            "descriptions": [g["description"] for g in items]})
        emit_log("DEBUG", "mock.list", 0, f"mock gist list returned {len(items)} gists")
        return web.json_response(items)

    async def create_gist(request: Any) -> Any:
        """POST /gists：校验 token 与请求体，创建 gist 并返回 201；模拟私有 gist 创建。"""
        if not check_auth(request):
            state.audit.append({"method": "POST", "path": "/gists", "status": 401})
            return web.json_response({"message": "Bad credentials"}, status=401)
        try:
            payload = await request.json()
        except Exception:
            state.audit.append({"method": "POST", "path": "/gists", "status": 400})
            return web.json_response({"message": "invalid JSON"}, status=400)
        # 只接受对象且 files 为对象；不校验文件内容是否 Base64（与上游服务端宽松一致）
        if not isinstance(payload, dict) or not isinstance(payload.get("files"), dict):
            return web.json_response({"message": "invalid gist body"}, status=400)
        origin = f"{request.scheme}://{request.host}"
        gist = state.create_gist(str(payload.get("description", "")), payload["files"],
                                 bool(payload.get("public", False)), origin)
        state.audit.append({"method": "POST", "path": "/gists", "status": 201,
                            "description": gist["description"], "public": gist["public"]})
        emit_log("DEBUG", "mock.create", 0,
                 f"mock gist created description={gist['description']} public={gist['public']}")
        return web.json_response(gist, status=201)

    async def delete_gist(request: Any) -> Any:
        """DELETE /gists/{id}：校验 token，删除内存 gist 并返回 204；不存在返回 404。"""
        if not check_auth(request):
            state.audit.append({"method": "DELETE", "path": request.path, "status": 401})
            return web.json_response({"message": "Bad credentials"}, status=401)
        gist_id = request.match_info["gist_id"]
        if gist_id not in state.gists:
            return web.json_response({"message": "Not Found"}, status=404)
        state.gists.pop(gist_id, None)
        # 同时清理 raw 内容，避免已删除 gist 的 raw 仍可读取
        for key in [k for k in state.contents if k[0] == gist_id]:
            state.contents.pop(key, None)
        state.audit.append({"method": "DELETE", "path": request.path, "status": 204, "gist_id": gist_id})
        emit_log("DEBUG", "mock.delete", 0, f"mock gist deleted id={gist_id}")
        return web.Response(status=204)

    async def fetch_raw(request: Any) -> Any:
        """GET /raw/{id}/{filename}：校验 token 后返回文件原文文本；不含令牌与外部跳转。"""
        if not check_auth(request):
            state.audit.append({"method": "GET", "path": request.path, "status": 401})
            return web.json_response({"message": "Bad credentials"}, status=401)
        gist_id, filename = request.match_info["gist_id"], request.match_info["filename"]
        content = state.contents.get((gist_id, filename))
        if content is None:
            return web.Response(status=404, text="Not Found")
        state.audit.append({"method": "GET", "path": request.path, "status": 200,
                            "bytes": len(content.encode("utf-8"))})
        return web.Response(text=content, content_type="text/plain")

    # 路由与上游 REST 语义对应：列表、创建、删除与 raw 读取；全部只在本机回环提供
    app = web.Application()
    app.router.add_get("/gists", list_gists)
    app.router.add_post("/gists", create_gist)
    app.router.add_delete("/gists/{gist_id}", delete_gist)
    app.router.add_get("/raw/{gist_id}/{filename}", fetch_raw)
    return app
```
条件：见卡头前提；只由 `run_lab` 绑定 `127.0.0.1:<LOCAL_PORT>`，不对外监听；`check_auth` 要求精确匹配 `token <GIST_TOKEN>`，不匹配返回 401；文件内容只在进程内存，进程退出即失。
检测/噪声：本段为本地测试替身，网络侧仅回环 HTTP；`state.audit` 在内存记录每次调用的方法、路径、状态、描述与 `public` 标记，用于对照真实 Gist API 的请求序列（列表→raw 读取→删除、创建私有 `instructions-<paw>`/`payloads-<paw>`）。

### 11. 最小心跳桩、测试载荷读取器与轮次间模拟 agent

本段实现最小 `LabAgent`、`LabInstruction`、`LabHeartbeat` 与 `lab_payload_reader`，并给出轮次间钩子 `simulate_agent_round`。心跳桩只接受配置的 `<AGENT_PAW>`：无 `results` 时首次下发一条测试指令（含一个测试载荷名），带 `results` 时记录结果并返回空指令列表，对应 `contact_svc.handle_heartbeat` 的核心分支；模拟 agent 在首轮结束后读取 `instructions-<paw>`（两层 JSON 解码）并保留该 gist 供下一轮验证 `_wait_for_paw` 去重，同时注入 results gist 与 2 片 upload gist。

本段代码为实验模式提供最小 agent 侧替身，不执行任何指令或载荷。

```python
# gist_contact_lab.py 第 11/13 段：最小心跳桩、模拟指令与实验轮次间模拟 agent

class LabAgent:
    """最小 Agent 桩：只提供 contact_gist 下行所需的 paw/watchdog/contact/executor_change 字段。"""

    def __init__(self, paw: str, contact: str = "gist") -> None:
        self.paw = paw
        self.contact = contact
        self.watchdog = 0
        self.pending_contact = contact
        self.executor_change_to_assign: Optional[dict[str, Any]] = None

    async def calculate_sleep(self) -> int:
        """固定返回 30 秒作为可重复测试值；上游 c_agent.py 第 175–176 行在 sleep_min/sleep_max 间随机取整数。"""
        return 30

    def assign_pending_executor_change(self) -> dict[str, Any]:
        """取出并清空待分配的 executor 变更，对应 c_agent.assign_pending_executor_change。"""
        change = self.executor_change_to_assign or {}
        self.executor_change_to_assign = None
        return change


class LabInstruction:
    """最小 Instruction 桩：字段对齐 contact_svc._convert_link_to_instruction 的 display 输出。"""

    def __init__(self, instruction_id: str, command: str, executor: str = "sh",
                 payloads: Optional[list[str]] = None) -> None:
        self.id = instruction_id
        self.payloads = list(payloads or [])
        # 与上游两层 JSON 编码搭配：每条指令的 display 由 _send_instructions 再 json.dumps 一次
        self.display = {"id": instruction_id, "sleep": 2,
                        "command": base64.b64encode(command.encode("utf-8")).decode("ascii"),
                        "executor": executor, "timeout": 60, "payloads": self.payloads,
                        "uploads": [], "deadman": False, "delete_payload": True}


class LabHeartbeat:
    """最小 handle_heartbeat 桩：清洗 paw、收到 results 只记录并返回空指令，首次心跳下发一条测试指令。"""

    def __init__(self, expected_paw: str) -> None:
        self.expected_paw = expected_paw
        self.agents: dict[str, LabAgent] = {}
        self.results: list[dict[str, Any]] = []
        self.injected_instruction = False

    async def handle_heartbeat(self, **profile: Any) -> tuple[LabAgent, list[LabInstruction]]:
        """模拟 contact_svc.py 第 57–93 行核心分支；只接受配置的 <AGENT_PAW>，不创建真实任务。"""
        results = profile.pop("results", [])
        old_paw = profile.get("paw")
        # 上游 _sanitize_paw 用 re.sub(r'[^\w.\-]', '', paw) 清洗；本卡再用 PAW_RE 校验结果
        paw = re.sub(r"[^\w.\-]", "", old_paw) if isinstance(old_paw, str) and old_paw else ""
        if not paw or paw != self.expected_paw or not PAW_RE.fullmatch(paw):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "heartbeat paw does not match configured agent_paw")
        agent = self.agents.get(paw)
        if agent is None:
            # 首次心跳建对象；上游按 agents.yml 填 sleep_min/sleep_max/watchdog，本卡只保留下行所需字段
            agent = LabAgent(paw, str(profile.get("contact", "gist")))
            self.agents[paw] = agent
        if results:
            # 上游第 66–76 行：逐条保存结果后直接返回空指令列表，不附带新指令
            for result in results:
                if isinstance(result, dict):
                    self.results.append(result)
            emit_log("INFO", "heartbeat.results", 0,
                     f"lab heartbeat stored {len(results)} result(s) for paw {paw}")
            return agent, []
        instructions: list[LabInstruction] = []
        if not self.injected_instruction:
            # 仅首次无结果心跳下发一条指令，避免实验循环不断产生新任务
            self.injected_instruction = True
            instructions.append(LabInstruction("0f1e2d3c4b5a6978", "id", "sh",
                                               ["cskf-demo-payload.bin"]))
        emit_log("INFO", "heartbeat.beacon", 0,
                 f"lab heartbeat processed for paw {paw} instructions={len(instructions)}",
                 task_id="0f1e2d3c4b5a6978" if instructions else "")
        return agent, instructions


def lab_payload_reader(payload_name: str, beacon: Any) -> bytes:
    """自备测试载荷读取器：只返回固定演示字节，不读磁盘、不生成/执行任何代码。"""
    if not isinstance(payload_name, str) or not payload_name or len(payload_name) > 128:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload name invalid")
    # 固定短字节串，仅用于验证 payloads-<paw> gist 的 Base64 内容与文件名
    return f"CSKF lab payload: {payload_name}\n".encode("utf-8")


async def simulate_agent_round(state: MockGistState, contact: Any, origin: str,
                               config: dict[str, Any]) -> None:
    """轮次间模拟测试 agent：读取下行 instructions、保留该 gist 供下一轮去重，并投递 results 与 2 片上传。"""
    if state.simulated_rounds > 0:
        return
    state.simulated_rounds += 1
    paw = config["agent_paw"]
    prefix = config["description_prefix"]
    # 读取 contact 刚写入的 instructions-<paw> 并解码验证（两层 JSON 编码的 instructions）
    for gist in list(state.gists.values()):
        if gist["description"] != f"instructions-{paw}":
            continue
        for fn, meta in gist["files"].items():
            raw = state.contents.get((gist["id"], fn), "")
            decoded = json.loads(decode_bytes_text(raw))
            count = len(json.loads(decoded.get("instructions", "[]")))
            emit_log("INFO", "agent.instructions", 0,
                     f"lab agent read instructions-{paw} public={gist['public']} instruction_count={count}")
            # 同时核对 payloads-<paw>-<filename> 已先于 instructions 写入
            payload_desc = f"payloads-{paw}-cskf-demo-payload.bin"
            payload_exists = any(g["description"] == payload_desc for g in state.gists.values())
            emit_log("DEBUG", "agent.payloads", 0, f"payload gist present={payload_exists}")
    # 结果 gist：description 含 results；内容为 base64(JSON dict)，与 get_results 解码路径一致
    result_profile = {"paw": paw, "results": [{
        "id": "0f1e2d3c4b5a6978", "output": encode_string(b"lab-ok"), "pid": 1234,
        "status": 0, "agent_reported_time": "2026-12-22T08:00:00Z"}]}
    state.create_gist(f"{prefix}-results-{paw}",
                      {"results": {"content": encode_string(json.dumps(result_profile).encode("utf-8"))}},
                      False, origin)
    # 上传 gist：2 片；description='upload:<upload_id>:<base64(filename)>:<chunk>:<total>'
    # 文件名 '<prefix>-<paw>' 使 description 之外的文件名按 '-' 切分后第 2 段正好是 paw
    upload_id = "up1deadbeef"
    encoded_name = encode_string(b"lab-upload.txt")
    for chunk_index, chunk in enumerate((b"hello-", b"gist-lab\n"), start=1):
        description = f"upload:{upload_id}:{encoded_name}:{chunk_index}:2"
        state.create_gist(description,
                          {f"{prefix}-{paw}": {"content": encode_string(chunk)}},
                          False, origin)
    emit_log("INFO", "agent.push", 0,
             "lab agent posted results gist and 2 upload chunk gists")
```
条件：见卡头前提；仅 `--run` 使用，`--rounds 2` 时钩子才在首轮后触发一次；心跳桩只接受 `<AGENT_PAW>`，其他 paw 抛 `E_VERIFY`；上传 gist 文件名依赖 `<GIST_DESCRIPTION_PREFIX>` 不含 `-`，否则 paw 段解析到前缀内部。
检测/噪声：本段是 agent 侧测试替身，不产生外部网络；注入的 results 与 upload gist 描述模式、Base64 JSON/分片内容对应真实 agent 上行特征；`agent.instructions` 日志证明下行 `instructions-<paw>` 被读取，`public=False` 字段同时被核对。

### 12. 本地回环实验编排（mock 服务、预置消息与 Contact 轮询）

本段实现 `run_lab`：先按令牌空/格式不符走 `Contact.start()` 的上游日志分支且不创建监听；令牌有效时创建 `MockGistState`，预置一条 `<(prefix)>-beacon-<paw>` 私有 gist，绑定 `127.0.0.1:<LOCAL_PORT>` 的 `aiohttp.web` 服务，注册轮次间钩子，调用 `start()` 并等待轮询任务完成指定轮次，最后记录 mock 审计条数、剩余 gist 数与已记录结果数，并在 `finally` 中清理监听。

本段代码为 `--run` 模式的总编排。

```python
# gist_contact_lab.py 第 12/13 段：本地回环实验编排（mock 服务 + 预置消息 + Contact 轮询）

async def run_lab(config: dict[str, Any]) -> int:
    """--run 主流程：先按上游 start 分支处理令牌，再起回环 mock 服务、预置 beacon 并运行指定轮次；返回 0。"""
    aiohttp_mod = _import_aiohttp()
    token = (config["gist_token"] or "").strip()
    heartbeat = LabHeartbeat(config["agent_paw"])
    contact = Contact(config, heartbeat, payload_reader=lab_payload_reader)
    # 令牌为空或格式不符时不创建监听，直接走 Contact.start() 的上游日志分支
    if not token or not contact.valid_config(token):
        await contact.start()
        return EXIT_OK
    state = MockGistState(expected_token=token)
    origin = f"http://127.0.0.1:{config['local_port']}"
    # 预置首轮 beacon：description='<prefix>-beacon-<paw>'、public=False、内容为 base64(JSON profile)
    profile = {"paw": config["agent_paw"], "platform": "linux", "executors": ["sh"],
               "host": "lab-agent", "username": "lab-user", "architecture": "amd64"}
    state.create_gist(f"{config['description_prefix']}-beacon-{config['agent_paw']}",
                      {"beacon": {"content": encode_string(json.dumps(profile).encode("utf-8"))}},
                      False, origin)
    runner = None
    try:
        # 仅绑定回环地址；端口冲突或权限不足由 OSError 转成 E_PERM(4)
        app = create_mock_gist_app(state, aiohttp_mod)
        runner = aiohttp_mod.web.AppRunner(app, access_log=None)
        await runner.setup()
        site = aiohttp_mod.web.TCPSite(runner, "127.0.0.1", config["local_port"])
        try:
            await site.start()
        except OSError as exc:
            raise CardError(EXIT_PERM, "E_PERM",
                            f"cannot bind 127.0.0.1:{config['local_port']}") from exc
        emit_log("INFO", "mock.start", 0,
                 f"local mock gist API listening on 127.0.0.1:{config['local_port']}")
        # 注册轮次间钩子：模拟 agent 读取下行并注入 results/upload；仅实验使用
        async def after_cycle(current: Any) -> None:
            await simulate_agent_round(state, current, origin, config)
        contact.after_cycle = after_cycle
        started = await contact.start()
        if not started or contact._loop_task is None:
            return EXIT_OK
        try:
            await contact._loop_task
        except asyncio.CancelledError:
            emit_log("WARN", "poll.stop", 0, "polling task cancelled")
        emit_log("INFO", "lab.summary", 0,
                 f"mock requests={len(state.audit)} gists_left={len(state.gists)} "
                 f"results={len(heartbeat.results)} exfil_dir={contact.exfil_root.as_posix()}")
        return EXIT_OK
    finally:
        # 无论成功或异常都清理监听；本轮落盘文件位于 ./gist-lab-exfil，由清理步骤删除
        if runner is not None:
            await runner.cleanup()
```
条件：见卡头前提；`--run` 需 `aiohttp==3.14.4`，监听只绑定 `127.0.0.1`；端口 8080 被占用时退出 4（`E_PERM`），可用 `<LOCAL_PORT>` 或 `--local-port` 换端口；`--rounds 2` 时首轮后钩子注入 results 与 2 片上传，次轮完成结果保存、去重跳过与分片合并落盘。
检测/噪声：仅回环地址出现 HTTP 监听与请求；`mock.start`、`lab.summary` 与 mock 审计条目可核对请求数量、剩余未删 gist（首轮后保留的 `instructions-<paw>` 与 `payloads-<paw>-...`）及结果记录数；退出时 `finally` 清理监听，不遗留端口。

### 13. 离线自检与程序入口

本段实现 `run_self_check` 与 `main`：自检只用标准库在内存中校验令牌正则接受/拒绝样例、占位符格式、Base64 往返与非法输入、gist 描述子串过滤、`_wait_for_paw` 精确匹配（含 payload 参数拼接）、`_build_gist_content` 的 `instructions-<paw>` 与 `public=False`、上传描述解析（含前缀带 `-` 会解析到错误 paw 的断言）及 `GistUpload` 重复槽位/齐套导出；`main` 解析参数、合并配置、输出脱敏 `config.loaded`，分派自检或 `run_lab`，统一捕获 `CardError`、`KeyboardInterrupt` 与未预期异常并返回 D02 退出码。

本段代码给出自检断言与 `if __name__ == "__main__"` 入口。

```python
# gist_contact_lab.py 第 13/13 段：离线自检与程序入口

def run_self_check() -> None:
    """离线内存自检：令牌正则、占位符校验、编解码、过滤/去重规则与 GistUpload；不联网、不写文件。"""
    # 1) 令牌正则：接受 40/64 位十六进制与 ghp_ 前缀；拒绝过短、格式不符与越界长度
    assert valid_token_format("a" * 40)
    assert valid_token_format("A1" * 32)
    assert valid_token_format("ghp_" + "A" * 36)
    assert not valid_token_format("")
    assert not valid_token_format("ghp_" + "A" * 35)
    assert not valid_token_format("ghp_" + "!" * 36)
    assert not valid_token_format("a" * 256)
    # start() 先 strip 再走正则；测试占位令牌只在内存生成，不写盘、不打印
    assert valid_token_format(("ghp_" + "T" * 36 + "\n").strip())
    # 2) 占位符校验：前缀不允许 '-'/':'（上传文件名按 '-' 切 paw），paw 对齐保留字符集
    assert validate_prefix("cskf") == "cskf"
    assert validate_paw("a1b2c3d4e5f6") == "a1b2c3d4e5f6"
    for bad_prefix in ("", "cskf-lab", "CSKF", "a" * 33):
        try:
            validate_prefix(bad_prefix)
            raise AssertionError("应拒绝非法前缀")
        except CardError as exc:
            assert exc.code == EXIT_ARG and exc.short == "E_ARG"
    for bad_paw in ("", "bad paw", "a" * 65, "p/a"):
        try:
            validate_paw(bad_paw)
            raise AssertionError("应拒绝非法 paw")
        except CardError as exc:
            assert exc.code == EXIT_ARG
    # 3) Base64 编解码往返：与上游 _encode_string / decode_bytes 行为一致，非法内容归 E_VERIFY
    sample = {"paw": "a1b2c3d4e5f6", "instructions": "[]"}
    encoded = encode_string(json.dumps(sample).encode("utf-8"))
    assert json.loads(decode_bytes_text(encoded)) == sample
    assert decode_bytes_text(encoded + "\r\n") == json.dumps(sample)
    try:
        decode_bytes_text("a")
        raise AssertionError("应拒绝非法 Base64")
    except CardError as exc:
        assert exc.code == EXIT_VERIFY and exc.short == "E_VERIFY"
    # 4) gist 描述过滤：上游是子串匹配；相同描述可同时匹配多个类别，按 results→beacon→upload 顺序各读一次
    assert description_matches("cskf-beacon-a1b2c3d4e5f6", "beacon")
    assert description_matches("upload:up1:eA==:1:2", "upload")
    assert not description_matches("instructions-a1b2c3d4e5f6", "beacon")
    assert description_matches("beacon-and-results", "results")
    # 5) _wait_for_paw 去重：只接受精确 '<comm_type>-<paw>'，前缀或额外后缀都不算命中
    descs = ["cskf-beacon-a1b2c3d4e5f6", "instructions-a1b2c3d4e5f6"]
    assert wait_for_paw_match(descs, "a1b2c3d4e5f6", "instructions")
    assert not wait_for_paw_match(descs, "a1b2c3d4e5f6", "results")
    assert not wait_for_paw_match(["cskf-instructions-a1b2c3d4e5f6"], "a1b2c3d4e5f6", "instructions")
    assert not wait_for_paw_match(["instructions-a1b2c3d4e5f6-extra"], "a1b2c3d4e5f6", "instructions")
    # payload 去重时 paw 入参为 '<paw>-<filename>'，描述因此是 'payloads-<paw>-<filename>'
    assert wait_for_paw_match(["payloads-a1b2c3d4e5f6-p.bin"], "a1b2c3d4e5f6-p.bin", "payloads")
    # 6) 下行 gist 结构：instructions-<paw>、public=False；单文件 JSON 响应再 Base64
    content = Contact._build_gist_content("instructions", "a1b2c3d4e5f6",
                                          {"f": {"content": encoded}})
    assert content["description"] == "instructions-a1b2c3d4e5f6" and content["public"] is False
    # 7) 上传描述解析：description 5 段、文件名第 2 段取 paw；不足 5 段或非法整数返回 None
    b64_name = encode_string(b"lab-upload.txt")
    parsed = parse_upload_descriptor(f"upload:up1:{b64_name}:2:3", "cskf-a1b2c3d4e5f6")
    assert parsed == ("a1b2c3d4e5f6", "up1", "lab-upload.txt", 2, 3)
    assert parse_upload_descriptor("upload:up1:abc:1", "cskf-a1b2c3d4e5f6") is None
    assert parse_upload_descriptor(f"upload:up1:{b64_name}:x:2", "cskf-a1b2c3d4e5f6") is None
    # 前缀若含 '-'，文件名第 2 段会解析成前缀内部片段而非 paw：这正是前缀正则禁止 '-' 的原因
    parsed_bad = parse_upload_descriptor(f"upload:up1:{b64_name}:1:2", "cskf-lab-a1b2c3d4e5f6")
    assert parsed_bad is not None and parsed_bad[0] == "lab"
    # 8) GistUpload 分片：重复槽位不覆盖、不重复计数；齐套后才 complete；导出的字节与顺序一致
    upload = GistUpload("up1", "lab-upload.txt", 3)
    upload.add_chunk(0, b"aa")
    upload.add_chunk(0, b"WRONG")  # 重复槽位被忽略
    assert not upload.is_complete() and upload.chunks[0] == b"aa"
    upload.add_chunk(2, b"cc")
    upload.add_chunk(1, b"bb")
    assert upload.is_complete() and upload.export_contents() == b"aabbcc" and upload.exported
    # 9) 错误模型：退出码 0–4 与 D02 一致
    err = CardError(EXIT_PERM, "E_AUTH", "rejected")
    assert err.code == 4 and err.short == "E_AUTH"


def main(argv: list[str]) -> int:
    """程序入口：解析参数、合并配置、分派 --selftest/--run；统一捕获 CardError 并返回 D02 退出码。"""
    try:
        cli = parse_args(argv)
        if cli["help"]:
            # --help 不读取配置、不联网、不监听
            print(usage_text(), end="")
            return EXIT_OK
        config = load_config(cli)
        set_log_level(config["log_level"])
        # 合并后记配置摘要：令牌只写 *** 与是否提供，不写值
        token_present = 1 if config["gist_token"] else 0
        emit_log("INFO", "config.loaded", 0,
                 f"config loaded: mode={config['mode']} config_loaded={int(config['config_loaded'])} "
                 f"gist_token=*** token_present={token_present} "
                 f"prefix={config['description_prefix']} paw={config['agent_paw']} "
                 f"poll_interval={config['poll_interval']} local_port={config['local_port']} "
                 f"log_level={config['log_level']}")
        if config["mode"] == "selftest":
            emit_log("INFO", "selftest.begin", 0, "offline self-check begin")
            run_self_check()
            emit_log("INFO", "selftest.ok", 0, "self-check ok")
            print("self-check ok")
            return EXIT_OK
        return asyncio.run(run_lab(config))
    except CardError as exc:
        # 受控错误：输出短码与简短原因，返回 0–4 退出码
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc}")
        return exc.code
    except KeyboardInterrupt:
        emit_log("WARN", "poll.stop", 0, "interrupted by user")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常按 E_INTERNAL(2) 兜底，不输出堆栈中的敏感内容
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只用标准库，不导入 `aiohttp`、不打开套接字、不读写业务文件，仅生成内存中的假令牌与示例报文；`--run` 需 `aiohttp==3.14.4`；`--help` 不读取配置。
检测/噪声：`--selftest` 无网络连接与监听端口；若把文件保存到磁盘，Windows 可能留下 Sysmon 11（FileCreate）记录，`py_compile` 会生成 `__pycache__`；脚本无持久化改动。

## 预期行为与失败分支

正常链路（`--run --rounds 2 --poll-interval 1`）：`config.loaded` 后，`run_lab` 在 `127.0.0.1:<LOCAL_PORT>` 启动 mock Gist 服务并预置 `cskf-beacon-<paw>`；`Contact.start()` 校验令牌通过后启动轮询。第 1 轮 `get_beacons` 列出并读取 beacon raw、删除该 gist、Base64 解码出 profile；`handle_beacons` 补 `contact='gist'` 调 `handle_heartbeat` 得到一条测试指令，`_send_payloads` 先创建 `payloads-<paw>-cskf-demo-payload.bin` 私有 gist，`_send_instructions` 再创建 `instructions-<paw>` 私有 gist（文件内容为 Base64 的响应 JSON，`instructions` 为两层编码）。轮次间钩子读取并解码 `instructions-<paw>`、核对 payload gist 已存在、保留 `instructions-<paw>` 以验证去重，并注入 `cskf-results-<paw>` 与两片 `upload:<id>:<b64 filename>:1:2`、`...:2:2` gist。第 2 轮 `get_results` 读取并删除 results gist，`handle_beacons` 记录结果并返回空指令（`_send_instructions` 尝试创建空指令 gist 时被 `_wait_for_paw` 命中已有 `instructions-<paw>` 而跳过）；`get_uploads` 读取并删除两片上传 gist，`handle_uploads` 合并分片并写入 `./gist-lab-exfil/<paw>/lab-upload.txt-up1deadbee`；轮次达到 `--rounds` 后记 `poll.done`，输出 `lab.summary` 并清理监听，退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网、不监听 | 0 | `E_OK` |
| `--selftest` | 内存断言全部通过，stdout 输出 `self-check ok`；不导入 `aiohttp`、不联网、不写文件 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--run` 令牌为空 | 走 `Contact.start()` 空令牌分支，记 INFO `contact.start`，不创建监听与任务 | 0 | `E_OK`（同上游仅记日志不启动） |
| `--run` 令牌格式不符 | 走 `Contact.start()` 格式不符分支，记 INFO `contact.start`，不创建监听与任务 | 0 | `E_OK`（同上；上游 `valid_config` 仅支持十六进制 40–255 位或 `ghp_`+36–251 位） |
| `--run` 令牌有效 | 绑定回环 mock、启动轮询；`--rounds 1` 仅完成首轮 beacon（上传与 results 留待下轮或进程退出丢失），`--rounds 2` 覆盖完整链路 | 0 | `E_OK`（`mock.start`、`gist.create`、`upload.complete`、`poll.done`、`lab.summary`） |
| 未知参数、缺值、`--selftest` 与 `--run` 同给、数值越界、前缀/PAW 格式不符、`log_level` 非枚举、显式配置不存在 | 立即退出，不联网、不监听 | 1 | `E_ARG`（`fatal`） |
| 默认 `./cskf.json` 不存在 | 跳过文件层并记 `config.load` WARN，使用默认值与环境变量 | —（继续） | WARN `E_ARG`（仅日志） |
| 配置 BOM、非 UTF-8、JSON 语法错误、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB；mock 列表响应非 JSON 数组 | 拒绝执行 | 3 | `E_JSON`（`fatal` 或 `gist.results`/`gist.beacons`/`gist.uploads` ERROR 后返回空列表） |
| JSON 字段类型不符、环境变量整数解析失败、缺少 `aiohttp`、心跳 PAW 不匹配、上传分片越界/分片数变化、exfil 路径不安全 | 字段/环境问题在启动前退出；心跳与上传异常按所在流程处理（`get_*` 外层捕获后返回空列表，`handle_uploads` 记 ERROR 跳过该片） | 3 | `E_VERIFY` |
| 单次响应体或载荷超 1 MiB | 请求阶段拒绝 | 3 | `E_FRAME` |
| `_delete_gists` 中途返回 404/401/5xx | 异常中断 `_get_gist_data`，外层 `get_*` 记 ERROR 返回空列表（已取内容丢弃，匹配 gist 可能留待下轮重复读取）；`_post_*` 吞异常记 WARN 后下轮重试 | 0（轮询继续；退出由后续轮次决定） | `gist.delete`/`http.request`/`gist.results` ERROR 或 `instruction.post`/`payload.post` WARN |
| 令牌有效但 mock 返回 401/403 | 对应请求抛 `E_AUTH`/`E_PERM`，但被 `get_*`/`_post_*` 的宽泛 `except Exception` 捕获并记日志，轮询不中断；仅 `handle_uploads` 提交写盘等类外异常会直接上抛 | 通常 0（轮询继续）；类外上抛为 4 | `E_AUTH`/`E_PERM`（日志） |
| mock 服务未启动或连接失败、请求超 10 秒、429、5xx | 单次请求映射 `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL`；多数被 `get_*`/`_post_*` 吞掉，轮询继续；`_fetch_content` 的 target 校验失败按 `E_VERIFY` 上抛到 `get_*` | 0（继续）；未预期异常兜底为 2 | `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL` |
| 绑定 `127.0.0.1:<LOCAL_PORT>` 失败（占用、权限） | 不进入轮询，退出 | 4 | `E_PERM`（`fatal`） |
| 配置读取被拒、exfil 目录创建/写盘被拒 | 启动前或上传提交时退出 | 4 | `E_PERM` |
| 上传描述不足 5 段或 paw 段不足 2 段 | 上游 L129–131 记录 ERROR 并 `return`，**本轮剩余上传全部跳过**（`handle_uploads` 的循环直接结束） | 0（若未被后续异常打断） | `upload.recv` ERROR（`E_VERIFY`） |
| 用户 Ctrl+C | 记 `poll.stop` WARN，`asyncio.run` 取消任务后返回 0；监听在 `finally` 中清理 | 0 | — |
| 真实环境（非本卡 mock）列表/读取/删除/创建失败 | 与上游一致：`get_*` 记 ERROR 返回空列表、`_post_*` 记 WARNING；`_delete_gists` 无逐项捕获，一次失败影响整批读取 | 依上游调用方 | 上游为 Python `logging` 文本行，非 D02 JSON Lines |

说明：上游 `contact_gist.py` 的 `start()` 对空/非法令牌只记日志不启动（本卡保留该行为并以退出 0 表示未进入实验）；上游没有 `stop()` 方法，也没有租约/超时重投与去重锁。`_wait_for_paw` 只在发送前检查已有 `description`，多个 `results`/`beacon` 在同一轮按固定顺序处理，`results` 返回空指令时也会尝试发送 `instructions: "[]"`，容易被同名 gist 去重挡住，本卡测试流程用“保留旧 instructions gist”直接展示了这一去重行为。

## 对应检测观测

以下按库内源码与公开资料整理，供授权方在自己的云审计、出站网络与主机日志中核对；本卡未对真实 Gist 服务实测，具体审计事件名、字段与规则名**写卡时回填**，不把未验证的名称写成已确认事实。本卡 `--run` 时观测目标为 `127.0.0.1:<LOCAL_PORT>` 的自建 mock，下列真实服务面用于对照理解和在合法授权测试租户中校验。

- **上游请求面与域名**：`contact_gist.py` 将服务地址写死为 `https://api.github.com`，调用 `GET /gists`（第 258 行）、`POST /gists`（第 254 行）与 `DELETE /gists/<id>`（第 263 行）；gist 响应中的 `raw_url` 再被 `_fetch_content` 用同一会话读取（通常位于 `gist.githubusercontent.com` 等 raw 主机，以测试账号返回为准）。HTTPS 下请求路径、`Authorization` 头与正文只在 TLS 终止点（代理、GitHub 服务端）可见；出站 DNS、代理 CONNECT 日志、防火墙与 TLS SNI 可看到对 `api.github.com` 与 raw 主机的访问。`api.github.com` 是正常开发与 CI 也大量访问的服务，单凭域名不能定性。
- **周期与请求序列**：`gist_operation_loop` 固定 15 秒一轮（本卡用 `<POLL_INTERVAL>` 复现，默认 15）；每轮依次触发 `results`、`beacon`、`upload` 三次列表（`_get_gist_data` 各调一次 `_get_gists`），加上下行前的 `_wait_for_paw` 每次再列一次，故单轮可能出现 4 次以上 `GET /gists`；取到匹配 gist 后紧接着对每个文件 `GET raw_url`，随后对匹配 id 逐个 `DELETE /gists/<id>`；有指令/载荷时出现 `POST /gists`。列表无 `since`/`per_page`/`ETag` 条件参数，令牌账号 gist 越多响应越大；若在抓包或审计中看到“短周期列表→raw 读取→删除”且描述模式稳定，优先与日历/CI 对比并核对令牌主体。
- **gist 描述与内容特征**：下行创建 `description='instructions-<paw>'`、`public=False` 的私有 gist，文件内容为 Base64 的 JSON 文本，解码后含 `paw`、`sleep`、`watchdog`、`instructions`（字符串内是 JSON 数组，元素为字符串化指令对象），可选 `new_contact`、`executor_change`；载荷 gist 描述为 `payloads-<paw>-<filename>`，文件内容为 Base64 载荷字节。上行由服务端接受 `description` 含 `results`/`beacon`/`upload` 子串的 gist（本卡测试用 `cskf-beacon-<paw>`、`cskf-results-<paw>`、`upload:<upload_id>:<b64 filename>:<chunk>:<total>`，对应服务端子串过滤与上传解析）；内容为 Base64 JSON 或 Base64 分片，解码后可见 `paw`、`results`、指令/结果字段。描述与文件内容均为明文（仅 Base64，不是加密），在服务端日志/审计或 TLS 检查中可直接识别；若使用本卡前缀以外的字符串仍以服务端子串匹配为准。
- **请求头与客户端特征**：每次调用由 `api_access` 新建 `aiohttp.ClientSession`，设置 `Authorization: token <TOKEN>`（注意不是 `Bearer`）与 `TCPConnector(verify_ssl=False)`；源码未自定义 `User-Agent`，真实部署会呈现 aiohttp 默认 UA（版本随环境变化）；连接未复用、无 ETag 条件请求。`verify_ssl=False` 关闭证书校验，使流量可被中间人读取/改写，也意味着受害主机上正常客户端也会出现类似 TLS 行为，判断时应结合令牌归属、请求序列与进程（`python`/`server.py`）。
- **GitHub 云审计与组织/账号日志**：在测试账号或组织的 audit log、API request logs / log streaming（若计划支持）中核对令牌主体、来源 IP、时间与操作类型，关注自建私有 gist 的创建（`instructions-<paw>`/`payloads-<paw>-...` 描述）、列出与删除（读后删通常紧跟创建与读取）；Gist API 的列表、raw 读取与删除是否逐条进入审计取决于账号计划与 GitHub 实际记录，具体 `action` 名称与字段**写卡时回填**。账号安全页面、令牌使用记录与告警邮件（如新 IP 访问、令牌异常使用）也可作为旁证；不要在验证中打印或提交真实令牌。
- **出站网络与主机日志**：出站侧可核对代理访问日志、Zeek/Suricata/防火墙与 DNS 日志中的 `api.github.com` 及 raw 主机访问、周期、请求次数与响应字节数；HTTPS 下只能看到 SNI/主机/字节数与时间模式。主机侧可核对运行 Caldera 的 `python server.py` 进程、`contact_gist` 日志（上游为 Python `logging` 文本行：`contact_gist` 启动/格式日志、`contact_svc` 的 `Incoming gist beacon from <paw>`、`First time gist beacon from <paw>`、`Received result for link <id> from agent <paw> via contact gist` 等，DEBUG 级别与部署配置决定是否落盘，**写卡时回填**实际日志采集路径），以及 `exfil_dir` 下落盘的上传文件（`contact_gist.py` 第 206–213 行通过 `file_svc` 写 `<paw>/<filename>-<upload_id[:10]>`）。主机采集前提见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。
- **ATT&CK 与库内检测映射**：第三方 Web 服务承载双向通信对应 `T1102.002`（Web Service: Bidirectional Communication，Command and Control；<https://attack.mitre.org/techniques/T1102/002/>，父技术 `T1102` Web Service；2026-12-22 核对页面）。库内可衔接 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)（第 83–97 行对 Caldera 接触点日志范围与库内资料的关联，标注未实测）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[云SaaS轮询.md](../channel/云SaaS轮询.md)（其「对应检测观测」节已回填 T1102/T1102.002 与 DET0425 检测策略及库内映射链接）；指纹可参考 [Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md) 与 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)（`method`、`uri`、`host`、`status_code`、`request_body_len`、`response_body_len`）。库内没有 Caldera Gist 接触点专用 Sigma/Suricata 规则，专属规则名与阈值**写卡时回填**；通用 Web 服务滥用检测项可按 `T1102.002` 方向采集，规则命中与误报未实测。
- **本卡 mock 的可观测替身**：`--run` 只产生回环流量与内存 `state.audit` 记录；`mock.list`/`mock.create`/`mock.delete` DEBUG 日志、`lab.summary` 计数和本机 `./gist-lab-exfil/<paw>/` 文件可直接验证“周期列表→raw 读取→删除→私有 gist 创建→分片上传落盘”的完整顺序，而不向外部服务发送任何请求或写入任何真实令牌。

## 清理与回滚

本卡只写一个 Markdown 文件，未改动系统配置；以下步骤用于清理在隔离虚拟机或一次性目录实际运行 `gist_contact_lab.py --run` 后留下的本地状态，以及（若读者在授权测试租户另行验证真实 Gist 服务）清理远端测试资源。

- **停止程序**：前台运行按 `Ctrl+C`（记 `poll.stop` WARN 并退出 0），确认没有残留的 Python 进程（`ps -ef | grep gist_contact_lab` 或 Windows `Get-Process python`）；`--run --rounds 2` 在轮次完成后自动退出，mock 监听在 `finally` 中清理。
- **清理本地文件**：删除运行生成的 `./gist-lab-exfil/` 整个目录（含 `<paw>/lab-upload.txt-*` 等测试上传文件）、重定向的 JSONL 日志文件、临时 `cskf.json`（尤其含测试令牌的副本）、`python -m py_compile` 生成的 `__pycache__`；若保存了 `gist_contact_lab.py`，用后也删除或不提交。核对仓库中只保留本卡 Markdown，无日志、配置、二进制或 exfil 残留。
- **清理环境变量**：清除测试 shell 中的 `CSKF_GIST_TOKEN`、`CSKF_GIST_DESCRIPTION_PREFIX`、`CSKF_AGENT_PAW`、`CSKF_POLL_INTERVAL`、`CSKF_LOCAL_PORT`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（Bash `unset ...`，PowerShell `Remove-Item Env:CSKF_*`）；在新会话确认不再存在。
- **端口与网络复验**：确认 `127.0.0.1:<LOCAL_PORT>` 不再监听（Linux `ss -lntp | grep -E ':8080\b'`、Windows `netstat -ano | findstr 127.0.0.1:8080` 无本次进程）；mock 服务不修改系统代理、防火墙、DNS 或证书存储，若为测试临时改过这些设置，按备份恢复；程序本身不安装开机启动项、服务、计划任务或注册表项。
- **远端测试资源与凭据（仅授权测试租户）**：若按上游源码在真实测试账号环境验证过，先在账号设置吊销/轮换本轮测试令牌，再删除本轮创建的全部测试 gist（按 `instructions-<paw>`、`payloads-<paw>-...`、`cskf-beacon-...`、`cskf-results-...`、`upload:...` 描述只删自建内容），核对组织/账号审计与 API 日志、出站代理日志中的记录后归档脱敏副本；不要把令牌、含令牌日志、抓包或截图提交入库。若令牌曾出现在屏幕、聊天或提交历史，按已泄露处理并先吊销。
- **快照回滚**：在隔离虚拟机中实验前打快照，结束后可直接恢复快照覆盖上述临时文件、包安装（`aiohttp`）与环境变量改动，并复验工作目录无 `gist-lab-exfil/`、`__pycache__`、临时配置与日志。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[contact_gist.py](../../Caldera/app/contacts/contact_gist.py)（286 行，本卡对照主体）、[README.md](../../Caldera/README.md)（第 59–64 行 Python 与平台要求）、[requirements.txt](../../Caldera/requirements.txt)（第 2 行 `aiohttp==3.14.4`）、[default.yml](../../Caldera/conf/default.yml)（第 13 行 `app.contact.gist`）、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)；关联服务与对象为 [contact_svc.py](../../Caldera/app/service/contact_svc.py)（`handle_heartbeat` 与 `_save` 分支）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（`paw` 与 `calculate_sleep`）、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)。
- 上游版本：仓库 `https://github.com/apache/caldera`（`https://github.com/mitre/caldera` 重定向到同一提交），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，取得日期 2026-12-20；逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，来源、许可与选定范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。许可为 Apache License 2.0。
- 库内导读与约定：[控制通道与远程任务 README](../../README.md)、[控制通道与远程任务代码卡 README](../README.md)、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[HTTP接触点服务.md](HTTP接触点服务.md)、[部署与contact对照.md](部署与contact对照.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-85 行）。

### 官方文档与外部资料（作为对照引用，未在本卡中逐项联网核对）

| 来源 | 地址 | 本卡引用内容 |
| --- | --- | --- |
| GitHub 令牌格式更新公告 | <https://github.blog/changelog/2021-03-31-authentication-token-format-updates-are-generally-available/> | 上游 `contact_gist.py` 第 24–25 行注释引用；`VALID_TOKEN_FORMATS` 中 `ghp_` 前缀正则来自该说明 |
| GitHub REST API：Gists | <https://docs.github.com/en/rest/gists/gists> | 对照 `/gists` 列表、创建、删除与 gist 响应 `files`/`raw_url` 字段语义；审计与限流字段以账号计划为准，**写卡时回填** |
| MITRE ATT&CK T1102.002 | <https://attack.mitre.org/techniques/T1102/002/> | Web Service: Bidirectional Communication（命令与控制）；T1102 父技术；2026-12-22 核对 |

### 许可

本卡文字与所附 `gist_contact_lab.py` 源码为项目原创内容，采用 MIT 许可，编写日期 2026-12-23（来源说明与参考卡取得日期 2026-12-22）。上游 Caldera 源码版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用其固定提交文件名、函数名、正则与行为描述，并保留 LICENSE/NOTICE 链接；本卡源码按上游行为重写为回环教学版本，未整段复制上游文件。示例中的 `127.0.0.1`、`8080`、`cskf`、`a1b2c3d4e5f6`、`0f1e2d3c4b5a6978`、`up1deadbeef`、日志时间戳与虚构命令输出均为隔离靶场或示意值，不含真实令牌、凭据、域名或公网地址。

取得日期：2026-12-23。
