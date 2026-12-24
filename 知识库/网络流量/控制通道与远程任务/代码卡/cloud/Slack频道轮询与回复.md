# Slack Web API 频道轮询与回复通道（R-C2X-117）
语言/运行时：Python 3.11+（仅标准库：`urllib.request`、`http.server`、`json`、`hashlib`、`threading` 等） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；回环 mock 只绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库，无第三方包 ｜ 前提与权限：仅已授权隔离靶场；Slack 测试工作区与专用测试频道；Slack App bot token 经 `CSKF_SLACK_BOT_TOKEN` 或未入库配置注入；最小 scopes：公开频道 `channels:read` + `channels:history`，私有频道改 `groups:read` + `groups:history`，另加 `chat:write`；只把 `<CHANNEL_ID>` 纳入 bot 可用范围；不授 `chat:write.public`、`admin`、`channels:manage`；出站 TCP/443 到 Slack Web API（离线实验用 `127.0.0.1:<LOCAL_PORT>` 自建 mock）；普通用户权限，对 `<STATE_FILE>` 所在目录可读写 ｜ 动作：启动 `auth.test` 自检 → 轮询 `POST <SLACK_API_BASE>/api/conversations.history`（`Authorization: Bearer <SLACK_BOT_TOKEN>`，表单 `channel=<CHANNEL_ID>`、`oldest=<LAST_TS>`、`limit=20`、`inclusive=false`，按 `response_metadata.next_cursor` 翻页）→ 只处理无 `bot_id`、无 `subtype`、`user == <ALLOWED_USER_ID>`、文本以 `/<TASK_PREFIX>` 开头的消息 → 白名单任务执行 → `POST /api/chat.postMessage`（`channel`、`thread_ts`、`text`；长结果分片）→ 原子持久化已处理 `ts`；`ok=false` 按 `error` 分支（`not_in_channel` 提示邀请 bot、`missing_scope` 拒绝启动、`invalid_auth` 停轮询），429 读 `Retry-After`，网络错误指数退避 ｜ 占位符：`<SLACK_API_BASE>`、`<SLACK_BOT_TOKEN>`、`<CHANNEL_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>`、`<LAST_TS>`、`<NEXT_CURSOR>`、`<STATE_FILE>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-117，面向防守方、SOC/威胁狩猎人员与隔离靶场学习者，用最小可运行代码说明「以 Slack 测试工作区的 bot 身份轮询频道历史、按身份与命令前缀过滤、在线程内回复结果、持久化游标」这一机制的组成、运行条件与检测观测。源文件保存为 `slack_poll_lab.py`（UTF-8 无 BOM），默认 `--selftest` 只用标准库在内存中核对过滤、分片、错误映射与 ts 比较；`--mock` 在 `127.0.0.1:<LOCAL_PORT>` 启动自建 Slack Web API mock，并用真实 HTTP 客户端走通 `auth.test` → 翻页 `conversations.history` → 过滤 → 执行 → 分片 `chat.postMessage` → 写状态文件；`--run` 只指向配置的 `<SLACK_API_BASE>`，源码不写真实 Slack 域名、令牌或 workspace 标识。

边界与安全约束：

- **只用回环与 `.test` 测试地址。** `<SLACK_API_BASE>` 默认 `http://127.0.0.1:8080`（自建 mock），校验拒绝末尾 `/`、查询串、片段与 userinfo；明文 `http` 仅限 `127.0.0.1`、`::1`、`localhost`，其他主机强制 `https` 且主机名必须为回环或 `*.test` 保留域。真实 Slack 出站 443 只由测试方在获准靶场显式配置 `<SLACK_API_BASE>` 并信任测试 CA，本卡源码不写外部服务地址。
- **令牌只进内存与请求头。** `<SLACK_BOT_TOKEN>` 不设命令行参数（避免进入进程列表与命令行审计），只从 `CSKF_SLACK_BOT_TOKEN` 或未入库配置文件读取；日志、异常文本与 `fatal` 错误都经 `redact_text` 把令牌原文与 `xox?-` 形状串替换为 `***`；`Authorization` 头不打印、不落盘。
- **不执行任意 shell。** 任务只支持 `ping`、`echo <text>`、`help`、`hostinfo` 四个纯 Python 白名单分支，不调用 `subprocess`、`os.system` 或 `eval`，不生成、不下载载荷；真实靶场若需扩展执行能力，应在授权范围内自行替换 `execute_task` 并同步评估检测面。
- **不做文件上传路径。** 清单给出「长结果分片或文件上传」；文件上传需要额外 `files:write` scope，超出本卡最小权限集（`channels:read`/`channels:history` 或 `groups:read`/`groups:history` 加 `chat:write`），故代码采用 `chat.postMessage` 分片（每片 ≤3500 字符，预留 `(i/n)` 序号头，最多 8 片，超出截断），不调用 `files.getUploadURLExternal`/`completeUploadExternal` 或已弃用的 `files.upload`。
- **证据状态为 `文档核对`。** 本文按 Slack Web API 公开方法语义、D02 约定与 Python 标准库行为静态编写核对；编写过程未连接真实 Slack、未运行 `--selftest` 或 `--mock`，不标 `靶场实测`；`校验：` 给出读者在隔离环境应执行的离线检查与回环实验及预期结果。

配置注入、JSON Lines 日志与退出码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。相近的云通道对照卡见 [TelegramBot轮询通道.md](TelegramBot轮询通道.md)、[Discord网关与Webhook通道.md](Discord网关与Webhook通道.md) 与 [HTTP接触点服务.md](../caldera/HTTP接触点服务.md)；审计、隔离与停止条件见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **`auth.test` 启动自检。** 进入轮询前先 `POST <SLACK_API_BASE>/api/auth.test`（表单为空，仅带 `Authorization: Bearer <SLACK_BOT_TOKEN>`），要求 HTTP 200 且 `ok=true`，并至少返回字符串 `user_id` 与 `team_id`，否则不进入 `conversations.history`。Slack 的业务错误常以 HTTP 200 + `ok=false` 返回，`invalid_auth`/`not_authed`/`account_inactive`/`token_revoked` 直接退出 4（`E_AUTH`）并提示停轮询、轮换测试令牌；`missing_scope` 退出 4（`E_PERM`）并拒绝启动；`auth.test` 响应不校验时，后续每个请求都会带着错误凭据重复失败。
2. **表单参数与 `Authorization` 头。** `conversations.history` 与 `chat.postMessage` 都以 `application/x-www-form-urlencoded; charset=utf-8` 提交表单，鉴权头为 `Authorization: Bearer <SLACK_BOT_TOKEN>`。`conversations.history` 固定传 `channel=<CHANNEL_ID>`、`oldest=<LAST_TS>`、`limit=20`、`inclusive=false`，翻页时追加 `cursor=<NEXT_CURSOR>`；`inclusive=false` 使 `oldest` 成为排他下界，与本地 `ts_newer` 比较一致。`chat.postMessage` 只传 `channel`、`thread_ts`、`text` 三个字段：不传 `parse_mode` 避免 Markdown/HTML 解析差异，线程回复用原消息 `ts` 作 `thread_ts`，不使用 `chat:write.public` 向未加入的频道发消息。
3. **翻页与「先收集、再升序处理」。** Slack 的 `conversations.history` 返回消息按时间倒序（最新在前），单页大小受 `limit=20` 限制，`has_more` 为真时从 `response_metadata.next_cursor` 取下一页游标。若一边翻页一边把 `last_ts` 推进到第一页最新消息，第二页较旧的消息会被本地 `ts > last_ts` 过滤掉，造成漏任务；本卡固定本轮 `oldest=state.last_ts` 翻完全部页（页数上限 50 防游标自引用死循环），按 `ts` 去重合并后整体升序处理，再逐条推进游标并落盘，保证单调、不漏、可续跑。
4. **四重过滤与整词前缀。** 只处理同时满足「无 `bot_id`」「无 `subtype`」「`user == <ALLOWED_USER_ID>`」「`text` 以 `/<TASK_PREFIX>` 开头且前缀后为空白或文本结束」的消息。排除 `bot_id` 防止 bot 自己或其它 bot 的回执触发自激循环；排除 `subtype` 跳过 `channel_join` 等频道事件；前缀边界要求整词，避免 `<TASK_PREFIX>=cskf` 时把 `/cskf_extra` 误收为任务；只发 `/<TASK_PREFIX>` 无参数时按 `ping` 处理。被过滤的消息也推进 `last_ts`（不写 `processed_ts`），避免同一段频道闲聊每轮被重复拉取；`processed_ts` 只保留最近 256 条并在状态文件中持久化，用于重放保护。
5. **执行、分片回复与至少一次语义。** 授权消息的顺序固定为「解析白名单命令 → 执行 → 分片 `chat.postMessage` 全部成功 → 追加 `processed_ts`、推进 `last_ts` → 原子写 `<STATE_FILE>`」。`split_text` 按 `3500-16=3484` 有效宽度切片，发送时加上 `(i/n) ` 序号头，保证每片拼接后 ≤3500 字符、远低于 Slack `chat.postMessage` 的 40000 字符上限；最多 8 片，超出截断并追加 `...[truncated]` 与 `reply.truncated` 告警。若中途网络失败，该消息的 `last_ts` 尚未推进，重启后会重新执行并重复回传已发出的分片——这是用 `chat.postMessage` 无幂等键换「不丢任务」的明确取舍，检测侧可据此解释重复回复。
6. **`ok=false` 与 HTTP 状态的分支。** `classify_slack_error` 同时看 HTTP 状态与 JSON `error` 字段：`invalid_auth`/`not_authed`/`account_inactive`/`token_revoked` 与 HTTP 401 → 退出 4 `E_AUTH`（停轮询、轮换令牌）；`missing_scope` 与 `not_in_channel` → 退出 4 `E_PERM`，前进日志与 `fatal` 文本分别提示补 scope（公开频道 `channels:history`、私有频道 `groups:history`、发消息 `chat:write`）和把 bot 邀请进 `<CHANNEL_ID>`；`channel_not_found` → 退出 1 `E_NOT_FOUND`；`missing_argument`/`invalid_arguments`/`invalid_cursor` → 退出 1 `E_ARG`；5xx 与 `internal_error`/`fatal_error`/`service_unavailable` → 归 `E_INTERNAL` 按网络类重试；其余未知业务错误归退出 3 `E_VERIFY`，不重试。
7. **429 与网络退避。** `ratelimited` 可能伴随 HTTP 429（带 `Retry-After` 头）或 HTTP 200 + `ok=false`（带 JSON `retry_after`），二者统一归 `E_RATE_LIMIT`（`rc=2`）。退避时长优先取 `Retry-After` 头，其次 JSON `retry_after`，缺失或非法取 1 秒，单次封顶 3600 秒、下限 1 秒避免忙等；连续 429 超过 30 次退出 2。`E_NET`/`E_TIMEOUT` 与 5xx 按 2、4、8、16、30 秒指数退避（封顶 30 秒），同一请求连续 8 次仍失败退出 2；`chat.postMessage` 每片同样走该重试循环，已成功的前几片不重发，失败的那一片在下一次重试中单独重发。
8. **状态文件与 `<LAST_TS>` 的关系。** `<STATE_FILE>` 不存在时用配置中的 `<LAST_TS>`（默认 `0`）初始化 `last_ts`，首次轮询即从 `oldest=0` 拉取（教学靶场频道消息应很少）；文件存在时以其 `last_ts` 为准，因为它是已持久化的进度。状态文件采用同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，POSIX 权限 `0600`；文件损坏、BOM、非 JSON、`last_ts` 或 `processed_ts` 格式不符一律退出 3（`E_JSON`/`E_VERIFY`），绝不静默归零重放旧任务；读取/写入被拒退出 4（`E_PERM`）。
9. **CSRF/重定向与代理侧噪声。** HTTP 客户端通过 `urllib.request.build_opener(_NoRedirect())` 禁止自动跟随 3xx，防止带 `Authorization` 头与表单的请求被重定向到其他主机；3xx 会作为非 200 响应归 `E_VERIFY`。真实靶场若把 `<SLACK_API_BASE>` 指向受控 TLS 代理，代理与 Slack 侧会分别记录请求；Slack 审计日志、企业出口日志与主机进程/网络遥测需分开采集，不能用进程自产的 JSONL 代替外部遥测。
10. **权限最小化与 workspace 隔离。** 只创建测试用 Slack App 并安装到隔离测试工作区；bot 只加入一个专用测试频道 `<CHANNEL_ID>`，最小 scopes 为公开频道 `channels:read` + `channels:history` 或私有频道 `groups:read` + `groups:history`，再加 `chat:write`；不授 `chat:write.public`（避免无需入频道即可发消息）、`admin`、`channels:manage`（避免创建/归档/改主题等管理面动作）。`<ALLOWED_USER_ID>` 限定唯一操作者账号，避免频道内其他成员或 guest 发消息即触发执行。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOCAL_PORT>` 沿用 D02 第 2 节定义；其余 7 个为交接清单指定的 Slack 通道占位符，按 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（D02/D18 总表登记由维护者合并，本卡不修改公共文件）。所有默认值只用于隔离靶场或本机回环，不是可部署的真实配置。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<SLACK_API_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `slack_api_base` | `CSKF_SLACK_API_BASE` | 不设 | Web API 基址，末尾不带 `/`、无路径/查询/片段/userinfo；明文 `http` 仅回环，非回环强制 `https` 且限 `*.test`；拼接后路径为 `<base>/api/<method>` |
| `<SLACK_BOT_TOKEN>`（本卡新增） | secret，无默认（JSON 示例留空） | `slack_bot_token` | `CSKF_SLACK_BOT_TOKEN` | **不提供** | 测试工作区 bot token，16–256 字符 `[A-Za-z0-9._~-]`；空串视为未设置；`--run` 必填，`--mock` 为空时用内存假令牌 `lab-mock-bot-token-0001`；日志固定 `***` |
| `<CHANNEL_ID>`（本卡新增） | string，示例 `C0LAB000001`；`^[CGD][A-Z0-9]{6,24}$` | `channel_id` | `CSKF_CHANNEL_ID` | 不设 | 唯一测试频道 ID（公开 C、私有 G、私聊 D 开头）；用于 `conversations.history` 的 `channel` 与 `chat.postMessage` 的 `channel` |
| `<ALLOWED_USER_ID>`（本卡新增） | string，示例 `U0LABUSR001`；`^[UW][A-Z0-9]{6,24}$` | `allowed_user_id` | `CSKF_ALLOWED_USER_ID` | 不设 | 唯一允许下发任务的用户 ID，消息 `user` 字段必须精确相等 |
| `<TASK_PREFIX>`（本卡新增） | string，默认 `cskf`；`^[A-Za-z0-9_-]{1,32}$` | `task_prefix` | `CSKF_TASK_PREFIX` | 不设 | 命令前缀名（不含前导 `/`）；消息文本须以 `/<TASK_PREFIX>` 开头且前缀后为空白或结束 |
| `<LAST_TS>`（本卡新增） | string，默认 `0`；`0` 或 `^\d{10}\.\d{6}$` | `last_ts` | `CSKF_LAST_TS` | 不设 | 初始游标；`<STATE_FILE>` 不存在时作为 `oldest` 起点，文件存在时以文件内 `last_ts` 为准 |
| `<STATE_FILE>`（本卡新增） | path，默认 `./state/slack-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `last_ts` 与最近 `processed_ts` 的 JSON 文件；≤1 MiB、无 `..` 段；`--mock` 强制改用进程临时目录 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：自建 mock 在 `127.0.0.1` 的监听端口，绑定失败按 `E_PERM` 退出 4 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤级别，低于该级别不写 `stderr` |

本卡自有选项（不是占位符）：三种模式 `--selftest`、`--mock`、`--run` 必须三选一，未指定或同时给出多个按 `E_ARG` 退出 1，防止默认误连远端；`--poll-interval <sec>`（轮次间等待，1–3600，默认 5；`--mock` 强制为 1）；`--max-polls <N>`（轮询轮次上限，0–1000，默认 0 表示 `--run` 持续轮询直到 Ctrl+C，`--mock` 默认只跑 1 轮）；`--inject <case>`（仅 `--mock`：空、`429`、`invalid_auth`、`missing_scope`、`not_in_channel`）；`--help` 输出用法并以 0 结束。

合并顺序为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」。错误归类：未知参数、缺值、CLI 整数语法错、范围/枚举/URL/路径/ID/前缀/ts 格式越界、显式配置不存在、`--run` 缺令牌均退出 1（`E_ARG`）；环境变量整数解析失败、JSON 字段类型不符退出 3（`E_VERIFY`）；JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；配置、状态文件读取或写入被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（合法 JSON，仅本卡字段；`slack_bot_token` 留空表示不在该文件提供，运行时由 `CSKF_SLACK_BOT_TOKEN` 注入本地测试占位值）：

```json
{
  "slack_api_base": "http://127.0.0.1:8080",
  "slack_bot_token": "",
  "channel_id": "C0LAB000001",
  "allowed_user_id": "U0LABUSR001",
  "task_prefix": "cskf",
  "last_ts": "0",
  "state_file": "./state/slack-state.json",
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；可用 `jq -e . cskf.json >/dev/null` 校验语法；`--selftest` 不要求令牌存在。
检测/噪声：读取本地配置不产生网络流量；`config.loaded` 只记合并后的基址、频道、用户、前缀、`last_ts` 与 `token=***`，不打印令牌原文或配置全文。

任务消息格式（发到测试频道的文本，由 `<ALLOWED_USER_ID>` 账号发出）：`/<TASK_PREFIX> ping`、`/<TASK_PREFIX> echo <任意文本>`、`/<TASK_PREFIX> help`、`/<TASK_PREFIX> hostinfo`；只发 `/<TASK_PREFIX>` 等价于 `ping`；其他命令返回 `CSKF-LAB REJECT: unsupported command (allowed: ping, echo, help, hostinfo)`。`echo` 结果最长 20000 字符，用于触发多片 `chat.postMessage`（例如 3600 字符拆成 2 片：3484 + 116）。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `slackpoll`）、`event`、`session_id`（固定 `""`）、`task_id`（任务上下文为 ts 的 SHA-256 前 16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.unknown`、`config.loaded`、`state.init`、`state.loaded`、`auth.ok`、`api.call`（DEBUG）、`api.rate_limited`、`api.net_backoff`、`poll.begin`（DEBUG）、`poll.done`（DEBUG）、`poll.stop`、`task.malformed`、`task.filtered`（DEBUG）、`task.recv`、`reply.sent`、`reply.truncated`、`state.saved`、`mock.start`、`mock.request`（DEBUG）、`fatal`。以下为虚构时间戳与示意数值的日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"slackpoll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock base=http://127.0.0.1:8080 channel=C0LAB000001 user=U0LABUSR001 prefix=cskf last_ts=0 token=***"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"slackpoll","event":"state.init","session_id":"","task_id":"","rc":0,"msg":"state file absent; start from last_ts=0"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"slackpoll","event":"auth.ok","session_id":"","task_id":"","rc":0,"msg":"auth.test ok user_id=U0LABBOT01 bot_id=B0LABBOT01"}
{"ts":"2026-12-23T08:00:00.140Z","level":"WARN","component":"slackpoll","event":"api.rate_limited","session_id":"","task_id":"","rc":2,"msg":"conversations.history HTTP 429; sleep 1.0s","err":"E_RATE_LIMIT: retry_after=1.0s"}
{"ts":"2026-12-23T08:00:01.160Z","level":"INFO","component":"slackpoll","event":"task.recv","session_id":"","task_id":"5f3c2a1b9d0e4c71","rc":0,"msg":"task accepted ts=1710000007.000100 cmd=echo","bytes":3612}
{"ts":"2026-12-23T08:00:01.190Z","level":"INFO","component":"slackpoll","event":"reply.sent","session_id":"","task_id":"5f3c2a1b9d0e4c71","rc":0,"msg":"chat.postMessage ok part=1/2 thread_ts=1710000007.000100 ts=1710000020.000100","bytes":3493}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录而非系统或 Slack 侧遥测；`msg`/`err` 只含方法名、ts、片序号与长度，不含令牌原文、`Authorization` 头、结果正文或外部 URL。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 输出 `self-check ok`；`--mock` 正常或 429 重试场景通过断言；`--run` 达到 `--max-polls` 或收到 Ctrl+C 正常停止（游标保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未三选模式或同时给出多个；未知参数、缺值、误传 `--slack-bot-token`；范围/枚举/URL/路径/ID/前缀/last_ts 格式非法；显式 `--config` 不存在；`--run` 缺令牌；API 返回 `channel_not_found`（`E_NOT_FOUND`）、`missing_argument`/`invalid_arguments`/`invalid_cursor`（`E_ARG`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接被拒/重置、DNS 失败（`E_NET`）；请求超时（`E_TIMEOUT`）；网络错误与 5xx 重试 8 次仍失败（`E_NET`/`E_TIMEOUT`/`E_INTERNAL`）；连续 429 超过 30 次（`E_RATE_LIMIT`）；翻页超过 50 页（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或状态文件 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；环境变量整数解析失败、JSON 字段类型不符、状态字段非法、响应非 JSON 或非对象、未知 `ok=false` 错误、`auth.test` 缺 `user_id`/`team_id`、mock 断言失败、`--selftest` 失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | `invalid_auth`/`not_authed`/`account_inactive`/`token_revoked` 或 HTTP 401（`E_AUTH`）；`missing_scope`、`not_in_channel` 或 HTTP 403（`E_PERM`）；配置文件/状态文件读写被拒、mock 端口绑定失败（`E_PERM`） |

构建：`python3 -m py_compile slack_poll_lab.py`（Python 3.11+，仅标准库；生成的 `__pycache__` 用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile slack_poll_lab.py`）。

校验：`python3 slack_poll_lab.py --selftest`（Python 3.11+ 纯标准库离线自检：不联网、不监听、不读写文件、不需要令牌；预期 stdout 输出 `self-check ok`、退出码 0）；回环链路可再执行 `python3 slack_poll_lab.py --mock --local-port 18080`（仅绑定 `127.0.0.1`，预期输出 `mock ok inject=none posts=3 history_calls=2 last_ts=1710000012.000100`、退出码 0；可加 `--inject missing_scope`、`--inject not_in_channel`、`--inject invalid_auth` 核对退出码 4，或 `--inject 429` 核对 1 秒退避后仍成功）。本卡未在编写环境运行，证据状态为文档核对。

## 代码单元

源码按职责分为 15 段，文件名 `slack_poll_lab.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/15 段」的 `#` 注释即可，作为普通 Python 注释保留也同样可运行）即得完整单文件程序；段边界都落在函数或类定义边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库导入、D02 退出码与短码常量、Slack 参数与资源上限、ID/ts/令牌正则、`CardError`/`SlackApiError` 两个异常类型与 `Config` 数据类。`CardError` 携带 D02 退出码与短码供统一出口记 `fatal`；`SlackApiError` 保存 HTTP 状态、Slack `error` 与 `retry_after`，供重试循环与轮询分支区分 429、鉴权/权限与其他错误。

`slack_poll_lab.py` 第 1/15 段从文件头到 `Config` 定义结束。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# slack_poll_lab.py 第 1/15 段：文件头、导入、常量与受控错误类型
"""Slack Web API conversations.history 轮询与 chat.postMessage 回复教学实现（R-C2X-117）。

模式（三选一）：
  --selftest  纯标准库内存自检，不联网、不监听、不写任何磁盘文件；
  --mock      在 127.0.0.1:<LOCAL_PORT> 启动自建 Slack Web API mock 并跑通完整链路；
  --run       向 <SLACK_API_BASE> 轮询（基址只允许回环或 *.test 测试地址）。
边界：任务只支持 ping/echo/help/hostinfo 白名单，不执行任意 shell；令牌只从
CSKF_SLACK_BOT_TOKEN 或未入库配置读取，日志中固定脱敏为 ***。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

# D02 第 5.1 节退出码：0 成功、1 参数错误、2 网络/远端不可用、3 校验失败、4 权限或鉴权失败
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
COMPONENT = "slackpoll"               # 日志 component 字段固定值
HISTORY_LIMIT = 20                    # conversations.history 的 limit=20，与清单约定一致
CHAT_CHUNK_LIMIT = 3500               # 单条 chat.postMessage 文本分片上限（Slack 上限 40000）
MAX_CHAT_CHUNKS = 8                   # 单条结果最多分 8 片，超出截断并加尾标记
HTTP_TIMEOUT_SEC = 15                 # 单次 HTTP 请求超时秒数
MAX_CONSECUTIVE_429 = 30              # 连续 429 次数上限，超过退出 2
MAX_NET_RETRIES = 8                   # 网络错误/超时重试上限，用尽退出 2
BACKOFF_BASE_SEC = 2                  # 指数退避起始秒数：2、4、8、16、30
BACKOFF_CAP_SEC = 30                  # 指数退避封顶秒数
RETRY_AFTER_CAP_SEC = 3600            # Retry-After 单次睡眠上限
MAX_BODY_BYTES = 1048576              # 配置文件、状态文件与响应体读取上限 1 MiB
PROCESSED_KEEP = 256                  # 状态文件保留最近已处理 ts 条数
PAGE_CURSOR_LIMIT = 50                # 单轮翻页页数上限，防止游标自引用死循环
MOCK_TOKEN = "lab-mock-bot-token-0001"  # mock 模式内存假令牌，不是真实凭据
TS_RE = re.compile(r"^(?:0|\d{10}\.\d{6})$")         # Slack ts 或初始值 0
CHANNEL_RE = re.compile(r"^[CGD][A-Z0-9]{6,24}$")    # 公开 C / 私有 G / 私聊 D
USER_RE = re.compile(r"^[UW][A-Z0-9]{6,24}$")        # 用户 ID 以 U 或 W 开头
PREFIX_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")     # 任务前缀，不含前导 /
TOKEN_RE = re.compile(r"^[A-Za-z0-9._~-]{16,256}$")  # 令牌字符集与长度（D02 secret）
AUTH_ERRORS = {"invalid_auth", "not_authed", "account_inactive", "token_revoked", "ekm_access_denied"}
PERM_ERRORS = {"missing_scope", "not_in_channel", "restricted_action", "not_allowed_token_type"}
INJECT_CASES = ("", "429", "invalid_auth", "missing_scope", "not_in_channel")

# 模块级运行状态：日志阈值与待脱敏令牌；只在单进程内存中使用，不落盘
_LOG_THRESHOLD = 1
_REDACT_TOKEN = ""


class CardError(Exception):
    """受控失败：code 取 D02 退出码 0–4，short 为 D02 错误短码，message 写可迁移原因。"""

    def __init__(self, code: int, short: str, message: str) -> None:
        super().__init__(f"{short}: {message}")
        self.code = code          # 进程退出码
        self.short = short        # E_* 短码
        self.message = message    # 日志与 stderr 说明


class SlackApiError(Exception):
    """Slack Web API 调用失败：保留 HTTP 状态、Slack error、retry_after 供轮询层分支。"""

    def __init__(self, code: int, short: str, detail: str, http_status: int = 0,
                 slack_error: str = "", retry_after: float = 0.0) -> None:
        super().__init__(f"{short}: {detail}")
        self.code = code
        self.short = short
        self.detail = detail
        self.http_status = http_status   # HTTP 状态码，传输层失败时为 0
        self.slack_error = slack_error   # ok=false 时的 error 字段
        self.retry_after = retry_after   # 429 退避秒数，其他错误为 0


@dataclass
class Config:
    """合并四层配置后的运行参数；字段名对应 JSON 小写下划线。"""
    api_base: str
    bot_token: str
    channel_id: str
    allowed_user_id: str
    task_prefix: str
    last_ts: str
    state_file: str
    local_port: int
    log_level: str
    poll_interval: int
    max_polls: int
    mode: str
    inject: str
```
条件：见卡头前提；本段另需 Python 3.11+ 解释器，字段正则与上限在段 4 校验；`--selftest` 不要求令牌。
检测/噪声：无独立行为，随主流程（配置合并、自检、轮询与 mock）触发；本段只有声明与静态常量，不产生文件、进程或网络事件。

### 2. 日志级别、脱敏与 JSON Lines 输出

本段实现 `stderr` 上的 D02 JSON Lines 日志：`set_log_level` 设置阈值，`set_redact_token` 登记当前令牌，`utc_now` 生成 RFC 3339 UTC 毫秒时间戳，`redact_text` 先字面替换已登记令牌再用正则兜底 `xox?-` 形状串，`emit_log` 按级别过滤并只输出固定字段与适用的可选字段。`msg`/`err` 截断到 256 字符，`stderr` 写失败不影响退出码。

以下为 `slack_poll_lab.py` 第 2/15 段，从 `LEVELS` 到 `emit_log` 结束。

```python
# slack_poll_lab.py 第 2/15 段：日志级别、脱敏与 JSON Lines 输出
LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}  # 与 D02 第 4 节枚举一致


def set_log_level(name: str) -> None:
    """设置全局日志阈值；调用方已在 build_config 中校验 name 属于 LEVELS。"""
    global _LOG_THRESHOLD
    _LOG_THRESHOLD = LEVELS[name]


def set_redact_token(token: str) -> None:
    """登记当前令牌供 redact_text 做字面替换；空串表示不登记。"""
    global _REDACT_TOKEN
    _REDACT_TOKEN = token or ""


def utc_now() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（带 Z），日志 ts 字段使用。"""
    now = _dt.datetime.now(_dt.timezone.utc)
    # 毫秒用 microsecond//1000 截断，固定输出三位数字
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def redact_text(text: str) -> str:
    """把文本里的令牌原文与 xox?- 形状串替换为 ***，日志和异常信息最终都过这一层。"""
    out = str(text)
    # 先替换已登记的令牌原文，避免前缀或后缀被单独匹配后残留片段
    if _REDACT_TOKEN:
        out = out.replace(_REDACT_TOKEN, "***")
    # 再用正则兜底捕捉未登记或由响应拼出的 Slack 形状令牌
    return re.sub(r"xox[abprs]-[A-Za-z0-9._~-]+", "***", out)


def emit_log(level: str, event: str, rc: int, msg: str, err: str | None = None,
             bytes_: int | None = None, duration_ms: int | None = None,
             remote_addr: str | None = None, task_id: str = "") -> None:
    """按 D02 第 4 节向 stderr 写一行 JSON Lines；低于当前阈值直接返回。

    输入：级别名、事件名、rc（0–4）、短消息；可选 err、字节数、耗时、对端地址与 task_id。
    输出：无返回值；写 stderr 失败不影响主流程；msg/err 截断到 256 字符并脱敏。
    """
    if LEVELS.get(level, 1) < _LOG_THRESHOLD:
        return
    record: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": task_id, "rc": rc,
        "msg": redact_text(msg)[:256],
    }
    # 可选字段只在适用时出现，不写 null 占位（D02 4.1）
    if err:
        record["err"] = redact_text(err)[:256]
    if remote_addr:
        record["remote_addr"] = remote_addr
    if bytes_ is not None:
        record["bytes"] = int(bytes_)
    if duration_ms is not None:
        record["duration_ms"] = int(duration_ms)
    # separators 去空格并禁用 ensure_ascii，保持单行 UTF-8 JSON，行尾 \n
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except OSError:
        pass  # stderr 不可写时静默处理，日志失败不改变程序退出码
```
条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变流程与退出码，日志不含令牌原文、`Authorization` 头与结果正文。
检测/噪声：无独立行为，随主流程各阶段触发；重定向到文件时由调用方 shell 创建与写入，日志为本程序自产记录而非系统遥测。

### 3. 命令行解析与严格 JSON 配置读取

本段实现 `usage` 帮助文本、`parse_args` 手工参数解析与 `load_config_file` 严格 JSON 读取。手工解析保证未知参数、缺值、模式冲突与 `--slack-bot-token` 误传统一按 `E_ARG` 退出 1；JSON 读取拒绝超 1 MiB、UTF-8 BOM、非法编码、重复键、`NaN/Infinity`、尾随内容与顶层非对象，按失败原因分流 `E_ARG`/`E_PERM`/`E_JSON`。

以下为 `slack_poll_lab.py` 第 3/15 段，从 `usage` 到 `load_config_file` 结束。

```python
# slack_poll_lab.py 第 3/15 段：命令行解析与严格 JSON 配置读取


def usage() -> None:
    """向 stdout 打印本卡命令行用法与四层配置优先级。"""
    print("slack_poll_lab.py (R-C2X-117, lab only)\n"
          "  --selftest | --mock | --run   choose exactly one mode\n"
          "  --config <file>               JSON config (CLI > CSKF_* env > JSON > default)\n"
          "  --log-level <L>               DEBUG|INFO|WARN|ERROR\n"
          "  --local-port <port>           mock listen port on 127.0.0.1 (1..65535)\n"
          "  --state-file <path>           persisted last_ts/processed_ts JSON file\n"
          "  --poll-interval <sec>         seconds between polling rounds (1..3600)\n"
          "  --max-polls <N>               stop after N rounds, 0 = until Ctrl+C\n"
          "  --inject <case>               mock only: 429|invalid_auth|missing_scope|not_in_channel\n"
          "  --help                        print this message\n"
          "Token is read from CSKF_SLACK_BOT_TOKEN or an uncommitted config file only.")


def parse_args(argv: list[str]) -> dict[str, Any]:
    """顺序解析 argv，返回原始选项字典；未知参数、缺值、模式冲突抛 E_ARG。

    未给出的字符串选项保持 None，数值选项保留原始字符串，由 build_config
    按来源分别做类型与范围校验（CLI 语法错归 E_ARG）。
    """
    opts: dict[str, Any] = {
        "mode": "", "config": None, "log_level": None, "local_port": None,
        "state_file": None, "poll_interval": None, "max_polls": None, "inject": "",
    }
    modes: list[str] = []
    value_options = {"--config", "--log-level", "--local-port", "--state-file",
                     "--poll-interval", "--max-polls", "--inject"}
    index = 0
    while index < len(argv):
        arg = argv[index]
        # --help 不进入配置与网络流程，打印用法后以 0 结束
        if arg in ("-h", "--help"):
            usage()
            raise SystemExit(EXIT_OK)
        if arg == "--selftest":
            modes.append("selftest")
        elif arg == "--mock":
            modes.append("mock")
        elif arg == "--run":
            modes.append("run")
        elif arg == "--slack-bot-token":
            # 令牌不接受命令行参数，避免进入进程列表与命令行审计
            raise CardError(EXIT_ARG, "E_ARG", "pass the token via CSKF_SLACK_BOT_TOKEN, not argv")
        elif arg in value_options:
            if index + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            index += 1
            opts[arg[2:].replace("-", "_")] = argv[index]
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
        index += 1
    # 必须且只能选一种模式，防止误连远端或空跑
    if len(modes) != 1:
        raise CardError(EXIT_ARG, "E_ARG", "specify exactly one of --selftest, --mock, --run")
    opts["mode"] = modes[0]
    return opts


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一对象出现重复键即报错，避免后值静默覆盖前值。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _reject_constant(token: str) -> Any:
    """parse_constant 钩子：拒绝 NaN/Infinity/-Infinity 等非 RFC 8259 数值。"""
    raise ValueError(f"non-standard JSON constant: {token}")


def load_config_file(path: str, explicit: bool) -> dict[str, Any]:
    """读取并严格解析 JSON 配置；默认文件缺失返回空字典，其余按原因抛 CardError。

    失败分类：显式指定但不存在 → E_ARG；读取被拒 → E_PERM；超 1 MiB、BOM、
    非 UTF-8、语法错误、重复键、NaN/Infinity、顶层非对象 → E_JSON。
    """
    try:
        # 以二进制打开并多读 1 字节判断是否超限，避免超大文件整体进入内存
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BODY_BYTES + 1)
    except FileNotFoundError:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found")
        return {}
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied")
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"config read failed: {type(exc).__name__}")
    if len(raw) > MAX_BODY_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
    # UTF-8 BOM 与非法编码都归 E_JSON，避免解析器静默吞掉前缀
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config file has UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is not valid UTF-8")
    try:
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_pairs,
                         parse_constant=_reject_constant)
    except (ValueError, json.JSONDecodeError):
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON invalid")
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be an object")
    return obj
```
条件：见卡头前提；本段另需 `--config`/`CSKF_CONFIG` 指向的路径可读或不存在（默认路径不存在跳过文件层）；`--selftest` 不读取磁盘配置。
检测/噪声：参数解析只读 argv 与内存，不产生外部事件；读取配置只触发本机文件读取；错误路径在 `main` 记 `fatal` 日志并以 `E_ARG`/`E_PERM`/`E_JSON` 退出。

### 4. 四层配置合并与字段校验

本段定义 `validate_api_base`、`_check_state_path`、`_text_field`、`_int_field` 与 `build_config`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并 10 个占位符字段与本卡专有选项，校验基址主机范围、令牌字符集、频道/用户 ID、任务前缀、`last_ts`、状态路径与端口范围；JSON 字段类型与 env 整数解析失败归 `E_VERIFY`，CLI 语法与范围越界归 `E_ARG`。合并完成后登记令牌、输出脱敏的 `config.loaded` 并返回 `Config`。

以下为 `slack_poll_lab.py` 第 4/15 段，从 `validate_api_base` 到 `build_config` 结束。

```python
# slack_poll_lab.py 第 4/15 段：四层配置合并与字段校验


def validate_api_base(value: str) -> str:
    """校验 <SLACK_API_BASE>：无路径/查询/片段，回环可 http，其他主机强制 https 且限 *.test。"""
    if not isinstance(value, str) or not value or len(value) > 512:
        raise CardError(EXIT_ARG, "E_ARG", "slack_api_base must be 1-512 chars")
    # 末尾斜杠会拼出 //api/...，问号与井号会改变拼接语义，均直接拒绝
    if value.endswith("/") or "?" in value or "#" in value:
        raise CardError(EXIT_ARG, "E_ARG", "slack_api_base must not end with / or contain ?/#")
    parts = urllib.parse.urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CardError(EXIT_ARG, "E_ARG", "slack_api_base must be absolute http(s) URL")
    # 拒绝 user:pass@，也拒绝在基址后追加 /api 路径（调用方固定拼接 /api/<method>）
    if parts.username or parts.password or parts.path not in ("", "/"):
        raise CardError(EXIT_ARG, "E_ARG", "slack_api_base must not include userinfo or path")
    host = parts.hostname.lower()
    loopback = host in ("127.0.0.1", "::1", "localhost")
    # 明文 http 只允许回环自建 mock；非回环在靶场用测试证书走 https
    if parts.scheme == "http" and not loopback:
        raise CardError(EXIT_ARG, "E_ARG", "http is only allowed for loopback lab endpoints")
    if not loopback and not host.endswith(".test"):
        raise CardError(EXIT_ARG, "E_ARG", "slack_api_base host must be loopback or *.test")
    return value


def _check_state_path(path: str) -> str:
    """校验 <STATE_FILE> 路径：非空、≤260 字符、无 NUL、无 .. 路径段。"""
    if not isinstance(path, str) or not path or len(path) > 260:
        raise CardError(EXIT_ARG, "E_ARG", "state_file must be 1-260 chars")
    if "\x00" in path:
        raise CardError(EXIT_ARG, "E_ARG", "state_file contains NUL")
    # 同时按 / 与 \ 拆分，Windows 与 POSIX 的相对越界写法都拒绝
    segments = re.split(r"[/\\]", path)
    if any(seg == ".." for seg in segments):
        raise CardError(EXIT_ARG, "E_ARG", "state_file must not contain .. segments")
    return path


def _text_field(cli_val: str | None, env_name: str, js: dict[str, Any],
                key: str, default: str) -> str:
    """按 CLI > CSKF_* 环境变量 > JSON 字段 > 默认值取字符串；JSON 非字符串归 E_VERIFY。"""
    if cli_val is not None:
        return cli_val
    env_raw = os.environ.get(env_name)
    if env_raw is not None and env_raw != "":
        return env_raw
    if key in js:
        value = js[key]
        # JSON 字段类型不符与 D02 一致归 E_VERIFY，不静默转字符串
        if not isinstance(value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be a string")
        return value
    return default


def _int_field(cli_raw: str | None, env_name: str, js: dict[str, Any], key: str,
               default: int, lo: int, hi: int) -> int:
    """按四层优先级取整数并校验范围；CLI 语法错 E_ARG、env/JSON 类型错 E_VERIFY。"""
    if cli_raw is not None:
        try:
            value = int(str(cli_raw), 10)
        except ValueError:
            raise CardError(EXIT_ARG, "E_ARG", f"{key} must be a decimal integer")
    else:
        env_raw = os.environ.get(env_name) if env_name else None
        if env_raw is not None and env_raw != "":
            try:
                value = int(env_raw, 10)
            except ValueError:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"{env_name} must be a decimal integer")
        elif key in js:
            value = js[key]
            # bool 是 int 子类，必须单独排除，否则 true 会被当成 1
            if isinstance(value, bool) or not isinstance(value, int):
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be an integer")
        else:
            value = default
    if not lo <= value <= hi:
        raise CardError(EXIT_ARG, "E_ARG", f"{key} out of range {lo}..{hi}")
    return value


def build_config(cli: dict[str, Any]) -> Config:
    """合并四层配置并逐项校验，返回 Config；失败按 D02 归类抛 CardError。"""
    explicit_cfg = cli.get("config") is not None or bool(os.environ.get("CSKF_CONFIG"))
    cfg_path = cli.get("config") or os.environ.get("CSKF_CONFIG") or "./cskf.json"
    js = load_config_file(cfg_path, explicit_cfg)
    known = {"slack_api_base", "slack_bot_token", "channel_id", "allowed_user_id",
             "task_prefix", "last_ts", "state_file", "local_port", "log_level"}
    unknown_count = sum(1 for key in js if key not in known)
    if unknown_count:
        # 未知字段只记数量，不打印键名与字段值，避免配置内容外泄到日志
        emit_log("WARN", "config.unknown", EXIT_ARG,
                 f"{unknown_count} unknown config fields ignored")
    # 日志级别最先确定，后续告警才能按最终阈值过滤
    log_level = _text_field(cli.get("log_level"), "CSKF_LOG_LEVEL", js, "log_level", "INFO")
    if log_level not in LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    set_log_level(log_level)
    api_base = validate_api_base(_text_field(None, "CSKF_SLACK_API_BASE", js,
                                             "slack_api_base", "http://127.0.0.1:8080"))
    token = _text_field(None, "CSKF_SLACK_BOT_TOKEN", js, "slack_bot_token", "")
    if token and not TOKEN_RE.fullmatch(token):
        raise CardError(EXIT_ARG, "E_ARG", "slack_bot_token must be 16-256 of [A-Za-z0-9._~-]")
    channel_id = _text_field(None, "CSKF_CHANNEL_ID", js, "channel_id", "C0LAB000001")
    if not CHANNEL_RE.fullmatch(channel_id):
        raise CardError(EXIT_ARG, "E_ARG", "channel_id must look like C/G/D + 6-24 [A-Z0-9]")
    allowed_user = _text_field(None, "CSKF_ALLOWED_USER_ID", js,
                               "allowed_user_id", "U0LABUSR001")
    if not USER_RE.fullmatch(allowed_user):
        raise CardError(EXIT_ARG, "E_ARG", "allowed_user_id must look like U/W + 6-24 [A-Z0-9]")
    task_prefix = _text_field(None, "CSKF_TASK_PREFIX", js, "task_prefix", "cskf")
    if not PREFIX_RE.fullmatch(task_prefix):
        raise CardError(EXIT_ARG, "E_ARG", "task_prefix must be 1-32 of [A-Za-z0-9_-]")
    last_ts = _text_field(None, "CSKF_LAST_TS", js, "last_ts", "0")
    if not TS_RE.fullmatch(last_ts):
        raise CardError(EXIT_ARG, "E_ARG", "last_ts must be 0 or 10-digit.6-digit Slack ts")
    state_file = _check_state_path(_text_field(cli.get("state_file"), "CSKF_STATE_FILE", js,
                                               "state_file", "./state/slack-state.json"))
    local_port = _int_field(cli.get("local_port"), "CSKF_LOCAL_PORT", js,
                            "local_port", 8080, 1, 65535)
    # 轮询间隔与轮次上限属本卡命令行专有选项，不走 D02 占位符表
    poll_interval = _int_field(cli.get("poll_interval"), "", {}, "poll-interval", 5, 1, 3600)
    max_polls = _int_field(cli.get("max_polls"), "", {}, "max-polls", 0, 0, 1000)
    mode = str(cli.get("mode", ""))
    inject = str(cli.get("inject") or "")
    if inject not in INJECT_CASES:
        raise CardError(EXIT_ARG, "E_ARG",
                        "inject must be empty, 429, invalid_auth, missing_scope or not_in_channel")
    if inject and mode != "mock":
        raise CardError(EXIT_ARG, "E_ARG", "--inject is only valid with --mock")
    if mode == "run" and not token:
        raise CardError(EXIT_ARG, "E_ARG",
                        "slack_bot_token required for --run (set CSKF_SLACK_BOT_TOKEN)")
    # 登记令牌供后续日志脱敏；config.loaded 只写 token=*** 不写原文
    set_redact_token(token)
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"mode={mode} base={api_base} channel={channel_id} user={allowed_user} "
             f"prefix={task_prefix} last_ts={last_ts} token=***")
    return Config(api_base=api_base, bot_token=token, channel_id=channel_id,
                  allowed_user_id=allowed_user, task_prefix=task_prefix, last_ts=last_ts,
                  state_file=state_file, local_port=local_port, log_level=log_level,
                  poll_interval=poll_interval, max_polls=max_polls, mode=mode, inject=inject)
```
条件：见卡头前提；本段另需环境变量、配置文件字段与命令行值格式合法；`--run` 必须提供 `<SLACK_BOT_TOKEN>`，`--mock` 与 `--selftest` 可缺省。
检测/噪声：本段只读 argv、环境变量与可选配置文件，不发起网络请求；`config.loaded` 只记模式、基址、频道、用户、前缀与 `last_ts`，令牌固定为 `***`。

### 5. 游标比较与状态文件原子读写

本段定义 `State` 数据类与四个状态辅助：`ts_key` 把 Slack `ts`（`秒.微秒`）拆成整数元组比较，避免 `float` 在 `1e10` 附近丢精度；`ts_newer` 判断严格晚于；`load_state` 读取 `<STATE_FILE>`（缺失时用 `<LAST_TS>` 初始化，损坏按 `E_JSON`/`E_VERIFY` 拒绝）；`save_state` 用同目录临时文件加 `fsync` 与 `os.replace` 原子写入 `last_ts` 和最近 256 条 `processed_ts`。

以下为 `slack_poll_lab.py` 第 5/15 段，从 `State` 到 `save_state` 结束。

```python
# slack_poll_lab.py 第 5/15 段：游标比较与状态文件原子读写


@dataclass
class State:
    """持久化游标：last_ts 为本轮排他下界，processed 保留最近已处理 ts。"""
    last_ts: str = "0"
    processed: list[str] = field(default_factory=list)


def ts_key(ts: str) -> tuple[int, int]:
    """把 Slack ts '秒.微秒' 转为整数元组比较，避免 float 在 1e10 附近的精度损失。"""
    if not isinstance(ts, str) or not TS_RE.fullmatch(ts) or ts == "0":
        return (0, 0)
    seconds, micros = ts.split(".", 1)
    return (int(seconds), int(micros))


def ts_newer(left: str, right: str) -> bool:
    """判断 left 是否严格晚于 right（按 ts_key），用于 oldest/inclusive=false 的本地复核。"""
    return ts_key(left) > ts_key(right)


def load_state(cfg: Config) -> State:
    """读取 <STATE_FILE>；不存在时用 <LAST_TS> 初始化；文件损坏归 E_JSON/E_VERIFY。"""
    path = cfg.state_file
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BODY_BYTES + 1)
    except FileNotFoundError:
        # 首次运行：以配置的 <LAST_TS> 作为 oldest 起点
        emit_log("INFO", "state.init", EXIT_OK,
                 f"state file absent; start from last_ts={cfg.last_ts}")
        return State(last_ts=cfg.last_ts, processed=[])
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "state file read denied")
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"state read failed: {type(exc).__name__}")
    if len(raw) > MAX_BODY_BYTES or raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "state file too large or has BOM")
    try:
        # 与配置文件同口径严格解析，禁止重复键与非标准常量
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_pairs,
                         parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
        raise CardError(EXIT_VERIFY, "E_JSON", "state file is not valid JSON")
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state top level must be an object")
    last_ts = obj.get("last_ts")
    processed = obj.get("processed_ts", [])
    if not isinstance(last_ts, str) or not TS_RE.fullmatch(last_ts):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state last_ts invalid")
    if not isinstance(processed, list) or not all(
            isinstance(item, str) and TS_RE.fullmatch(item) for item in processed):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state processed_ts invalid")
    # 已存在状态文件时以文件内 last_ts 为准，不回退到配置里的初始 <LAST_TS>
    emit_log("INFO", "state.loaded", EXIT_OK,
             f"state loaded last_ts={last_ts} processed={len(processed)}")
    return State(last_ts=last_ts, processed=processed[-PROCESSED_KEEP:])


def save_state(path: str, state: State) -> None:
    """同目录临时文件 + fsync + os.replace 原子写状态；权限或路径问题归 E_PERM。"""
    parent = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(parent, exist_ok=True)
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "state directory denied")
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"state directory failed: {type(exc).__name__}")
    payload = json.dumps(
        {"last_ts": state.last_ts, "processed_ts": state.processed[-PROCESSED_KEEP:]},
        ensure_ascii=False, separators=(",", ":")) + "\n"
    tmp_path = f"{path}.tmp.{os.getpid()}"
    try:
        # 先写临时文件并落盘，避免进程崩溃留下半截 JSON
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        # POSIX 下收紧为仅当前用户可读写；Windows 继承目录 ACL
        if os.name == "posix":
            os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "state file write denied")
    except OSError as exc:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise CardError(EXIT_PERM, "E_PERM", f"state write failed: {type(exc).__name__}")
```
条件：见卡头前提；本段另需 `<STATE_FILE>` 所在目录可写（`--mock` 使用进程临时目录）；文件已存在时须为合法 JSON 且 `last_ts`/`processed_ts` 符合 ts 格式。
检测/噪声：`load_state` 只读本地文件，`save_state` 先写同目录 `*.tmp.<pid>` 再重命名覆盖目标；文件系统审计或 Sysmon 11 可见状态文件的创建/改名，内容只含 ts 与游标，不含令牌与任务正文。

### 6. HTTP 传输、Retry-After 解析与错误分类

本段实现 Slack Web API 的传输层与错误映射：`_NoRedirect` 禁用自动重定向，防止带 `Authorization` 头的表单请求被 3xx 带到其他主机；`_post_form_raw` 向 `<SLACK_API_BASE>/api/<method>` POST 表单并返回状态码、响应头与最多 1 MiB 的响应体；`_parse_retry_after` 依次读 `Retry-After` 头与 JSON `retry_after`；`classify_slack_error` 把 HTTP 状态与 `ok=false` 的 `error` 映射为 D02 短码与退出码分类。

以下为 `slack_poll_lab.py` 第 6/15 段，从 `_NoRedirect` 到 `classify_slack_error` 结束。

```python
# slack_poll_lab.py 第 6/15 段：HTTP 传输、Retry-After 解析与错误分类


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁用自动重定向：带 Authorization 头与表单的请求不得被 3xx 带到其他主机。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """urllib 收到 3xx 时调用；直接抛 HTTPError，让调用方按普通非 200 响应归类。"""
        raise urllib.error.HTTPError(req.full_url, code, "redirect blocked", headers, fp)


def _post_form_raw(cfg: Config, method: str, form: dict[str, str],
                   timeout: float = HTTP_TIMEOUT_SEC) -> tuple[int, dict[str, str], bytes]:
    """向 <SLACK_API_BASE>/api/<method> POST 表单；HTTP 错误码作为返回值，不在此抛出。"""
    url = f"{cfg.api_base}/api/{method}"
    # Slack Web API 读取 application/x-www-form-urlencoded；中文按 UTF-8 百分号编码
    body = urllib.parse.urlencode(form).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {cfg.bot_token}",
        "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
        "User-Agent": "cskf-lab-slackpoll/1.0",
    }
    request = urllib.request.Request(url, data=body, method="POST", headers=headers)
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(MAX_BODY_BYTES + 1)
            if len(raw) > MAX_BODY_BYTES:
                raise CardError(EXIT_VERIFY, "E_VERIFY", "response body exceeds 1 MiB")
            return response.status, dict(response.headers.items()), raw
    except urllib.error.HTTPError as exc:
        # 429/4xx/5xx 的响应体与 Retry-After 头交给 call_api 统一做 ok=false 分支判断
        raw = exc.read(MAX_BODY_BYTES + 1) or b""
        header_map = dict(exc.headers.items()) if exc.headers else {}
        return exc.code, header_map, raw


def _parse_retry_after(headers: dict[str, str], obj: dict[str, Any]) -> float:
    """从响应头 Retry-After 或 JSON retry_after 取秒数，缺失/非法回 1.0，封顶 3600。"""
    raw: Any = None
    # 头名大小写不固定，逐项不区分大小写匹配
    for key, value in (headers or {}).items():
        if key.lower() == "retry-after":
            raw = value
            break
    if raw is None:
        raw = obj.get("retry_after")
    if raw is None:
        return 1.0
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        return 1.0
    if seconds < 0:
        seconds = 0.0
    # 防止异常大的 Retry-After 让进程长时间沉睡，封顶 3600 秒
    return min(seconds, float(RETRY_AFTER_CAP_SEC))


def classify_slack_error(status: int, headers: dict[str, str],
                         obj: dict[str, Any]) -> SlackApiError:
    """把 HTTP 状态 + Slack ok=false 信封映射为 D02 短码与退出码分类。"""
    error = str(obj.get("error") or "")
    # 429 或 error=ratelimited 都归限流：保留 Retry-After 交给退避循环
    if status == 429 or error == "ratelimited":
        retry_after = _parse_retry_after(headers, obj)
        return SlackApiError(EXIT_NET, "E_RATE_LIMIT",
                             f"HTTP {status} ratelimited; retry_after={retry_after:.1f}s",
                             http_status=status, slack_error=error or "ratelimited",
                             retry_after=retry_after)
    # 令牌无效/吊销/账号停用：停止轮询，避免继续用失效凭据重试
    if error in AUTH_ERRORS or status == 401:
        return SlackApiError(EXIT_PERM, "E_AUTH", f"{error or 'HTTP 401'} auth rejected",
                             http_status=status, slack_error=error)
    # 缺 scope 与 bot 未入频道都归权限类，由上层给出补 scope / 邀请 bot 的提示
    if error in PERM_ERRORS or status == 403:
        detail = error or "HTTP 403"
        if error == "missing_scope":
            detail += f" (needed={obj.get('needed', '?')}, provided={obj.get('provided', '?')})"
        return SlackApiError(EXIT_PERM, "E_PERM", detail,
                             http_status=status, slack_error=error)
    # 频道不存在与参数错误属调用方配置问题，退出 1
    if error in ("channel_not_found", "not_found"):
        return SlackApiError(EXIT_ARG, "E_NOT_FOUND", error,
                             http_status=status, slack_error=error)
    if error in ("missing_argument", "invalid_arguments", "invalid_form_data", "invalid_cursor"):
        return SlackApiError(EXIT_ARG, "E_ARG", error, http_status=status, slack_error=error)
    # 5xx 与内部错误归远端暂不可用，交调用方按网络类重试
    if status >= 500 or error in ("internal_error", "fatal_error",
                                  "service_unavailable", "request_timeout"):
        return SlackApiError(EXIT_NET, "E_INTERNAL",
                             f"HTTP {status} {error or 'server error'}",
                             http_status=status, slack_error=error)
    # 其他未知业务错误按校验/协议不符归类，不计为成功也不重试
    return SlackApiError(EXIT_VERIFY, "E_VERIFY",
                         f"unexpected HTTP {status} error={error or 'unknown'}",
                         http_status=status, slack_error=error)
```
条件：见卡头前提；基址校验通过（回环或 `*.test`）；本段不直接抛网络错误，HTTP 非 2xx 通过返回值交给段 7；响应体上限 1 MiB。
检测/噪声：每次请求在受控代理、mock 或出口日志中表现为 `POST <base>/api/<method>`、`Content-Type: application/x-www-form-urlencoded` 与 `Authorization: Bearer`（头值不进本程序日志）；3xx 被客户端本地拦截并归 `E_VERIFY`。

### 7. API 调用、限流/网络重试与 auth.test 自检

本段把段 6 的传输结果包装为 `call_api`（解析 JSON、校验 `ok=true`、把传输异常映射为 `E_NET`/`E_TIMEOUT`、把非 JSON/非对象响应归 `E_VERIFY`），再实现 `call_with_retry`（429 按 `Retry-After` 至少 1 秒、最多连续 30 次；`E_NET`/`E_TIMEOUT` 按 2/4/8/16/30 秒指数退避、最多 8 次）、`extract_next_cursor`、`auth_test` 启动自检与 `slack_error_to_card` 操作提示转换。

以下为 `slack_poll_lab.py` 第 7/15 段，从 `call_api` 到 `slack_error_to_card` 结束。

```python
# slack_poll_lab.py 第 7/15 段：API 调用、限流/网络重试与 auth.test 自检


def call_api(cfg: Config, method: str, form: dict[str, str]) -> dict[str, Any]:
    """调用一个 Slack Web API 方法并校验 ok=true；传输/HTTP/解析失败抛 SlackApiError。"""
    started = time.monotonic()
    try:
        status, headers, raw = _post_form_raw(cfg, method, form)
    except CardError:
        raise
    except (socket.timeout, TimeoutError) as exc:
        raise SlackApiError(EXIT_NET, "E_TIMEOUT", f"{method} timeout: {type(exc).__name__}")
    except urllib.error.URLError as exc:
        # URLError.reason 可能是 socket.timeout、ConnectionRefusedError 等
        if isinstance(exc.reason, (socket.timeout, TimeoutError)):
            raise SlackApiError(EXIT_NET, "E_TIMEOUT", f"{method} timeout")
        raise SlackApiError(EXIT_NET, "E_NET",
                            f"{method} network error: {type(exc.reason).__name__}")
    except OSError as exc:
        raise SlackApiError(EXIT_NET, "E_NET", f"{method} network error: {type(exc).__name__}")
    duration_ms = int((time.monotonic() - started) * 1000)
    # 先按 JSON 解析响应体；非 JSON 响应无法判断 ok，归 E_VERIFY
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SlackApiError(EXIT_VERIFY, "E_VERIFY",
                            f"{method} returned non-JSON (HTTP {status})", http_status=status)
    if not isinstance(obj, dict):
        raise SlackApiError(EXIT_VERIFY, "E_VERIFY",
                            f"{method} returned non-object JSON (HTTP {status})",
                            http_status=status)
    # Slack 业务错误常以 HTTP 200 + ok=false 返回，必须同时检查两者
    if status != 200 or obj.get("ok") is not True:
        raise classify_slack_error(status, headers, obj)
    # 成功调用只在 DEBUG 记方法名、响应长度与耗时，不记录响应体
    emit_log("DEBUG", "api.call", EXIT_OK, f"{method} ok",
             bytes_=len(raw), duration_ms=duration_ms)
    return obj


def call_with_retry(cfg: Config, method: str, form: dict[str, str]) -> dict[str, Any]:
    """对 429 按 Retry-After、对网络错误按指数退避重试；超过上限原样抛 SlackApiError。"""
    rate_hits = 0
    net_hits = 0
    while True:
        try:
            return call_api(cfg, method, form)
        except SlackApiError as exc:
            if exc.short == "E_RATE_LIMIT":
                rate_hits += 1
                if rate_hits > MAX_CONSECUTIVE_429:
                    raise
                # Retry-After 至少 1 秒，避免 0 秒退避形成忙等循环
                wait = max(1.0, min(exc.retry_after, float(RETRY_AFTER_CAP_SEC)))
                emit_log("WARN", "api.rate_limited", EXIT_NET,
                         f"{method} HTTP 429; sleep {wait:.1f}s",
                         err=f"E_RATE_LIMIT: retry_after={wait:.1f}s")
                time.sleep(wait)
                continue
            if exc.short in ("E_NET", "E_TIMEOUT"):
                net_hits += 1
                if net_hits > MAX_NET_RETRIES:
                    raise
                # 指数退避：2、4、8、16、30 秒，封顶 30 秒
                wait = min(BACKOFF_CAP_SEC, BACKOFF_BASE_SEC * (2 ** (net_hits - 1)))
                emit_log("WARN", "api.net_backoff", EXIT_NET,
                         f"{method} {exc.short}; retry {net_hits}/{MAX_NET_RETRIES} in {wait}s",
                         err=f"{exc.short}: {exc.detail}")
                time.sleep(wait)
                continue
            # 其他错误（鉴权/权限/校验/未找到）不重试，直接交给上层分支
            raise


def extract_next_cursor(obj: dict[str, Any]) -> str:
    """取 response_metadata.next_cursor；缺失、空串或非字符串均返回空串表示末页。"""
    meta = obj.get("response_metadata")
    if not isinstance(meta, dict):
        return ""
    cursor = meta.get("next_cursor", "")
    return cursor.strip() if isinstance(cursor, str) else ""


def auth_test(cfg: Config) -> dict[str, Any]:
    """启动自检：POST /api/auth.test，确认 bot token 有效并返回 bot 自身标识。"""
    obj = call_with_retry(cfg, "auth.test", {})
    user_id = obj.get("user_id")
    team_id = obj.get("team_id")
    # 响应至少应包含 bot 自身 user_id 与 workspace team_id，否则视为协议异常
    if not isinstance(user_id, str) or not isinstance(team_id, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        "auth.test response missing user_id or team_id")
    # 只记 bot 自身 ID 与 bot_id，不打印 team 名称与令牌
    emit_log("INFO", "auth.ok", EXIT_OK,
             f"auth.test ok user_id={user_id} bot_id={obj.get('bot_id', '')}")
    return obj


def slack_error_to_card(exc: SlackApiError) -> CardError:
    """把轮询阶段的 SlackApiError 转成带操作提示的 CardError（D02 退出码 + 短码）。"""
    error = exc.slack_error
    if error == "missing_scope":
        # 明确列出公开/私有频道对应 scope 与 chat:write，避免只提示笼统的权限不足
        return CardError(EXIT_PERM, "E_PERM",
                         "missing_scope: grant channels:history (public) or groups:history "
                         f"(private) plus chat:write; {exc.detail}")
    if error == "not_in_channel":
        # 提示操作者把 bot 邀请进专用测试频道后重启轮询
        return CardError(EXIT_PERM, "E_PERM",
                         f"not_in_channel: invite the bot to <CHANNEL_ID> then restart; {exc.detail}")
    if error in AUTH_ERRORS:
        # 令牌失效时不再继续轮询，提示轮换/吊销测试令牌
        return CardError(EXIT_PERM, "E_AUTH", f"{error}: stop polling and rotate the test token")
    return CardError(exc.code, exc.short, exc.detail)
```
条件：见卡头前提；`auth.test` 需 HTTP 200 且 `ok=true` 并含 `user_id`/`team_id`；重试循环在 `--mock` 下由 `--inject` 触发 429 或错误分支；`--selftest` 不执行本段网络函数。
检测/噪声：`auth.test`、429 重试与退避等待表现为带 30 秒内间隔的重复 `POST /api/<method>`；`api.rate_limited`/`api.net_backoff` 为自产告警日志，`api.call` 仅在 DEBUG 输出；重试不改变令牌、不写状态文件。

### 8. 消息过滤、任务解析与 task_id 派生

本段实现消息准入与解析：`filter_reason` 依次检查 `bot_id`、`subtype`、`user == <ALLOWED_USER_ID>` 与 `/<TASK_PREFIX>` 整词前缀，返回空串表示可执行、其余为跳过原因；`parse_task` 把前缀后的文本拆成小写命令与剩余参数（空前缀内容按 `ping`）；`task_id_for_ts` 以 ts 的 SHA-256 前 16 位派生 D02 兼容的 `task_id`。

以下为 `slack_poll_lab.py` 第 8/15 段，从 `filter_reason` 到 `task_id_for_ts` 结束。

```python
# slack_poll_lab.py 第 8/15 段：消息过滤、任务解析与 task_id 派生


def filter_reason(msg: dict[str, Any], cfg: Config) -> str:
    """按清单四条件判定消息是否可执行；可执行返回空串，否则返回跳过原因。

    条件：无 bot_id、无 subtype、user == <ALLOWED_USER_ID>、text 以 /<TASK_PREFIX> 开头
    且前缀后为空白或文本结束（防止 /cskfx 被误当成 /cskf）。
    """
    # bot 自己或其它 bot 的消息一律跳过，防回执触发自激循环
    if msg.get("bot_id"):
        return "bot_id"
    # 频道事件（channel_join/channel_topic 等）没有可执行文本，统一跳过
    if msg.get("subtype"):
        return "subtype"
    if msg.get("user") != cfg.allowed_user_id:
        return "user"
    text = msg.get("text")
    if not isinstance(text, str):
        return "non_text"
    prefix = "/" + cfg.task_prefix
    # 前缀必须整词匹配：等于前缀、或后随空白；其余视为普通聊天
    if not (text == prefix or re.match(re.escape(prefix) + r"[ \t\r\n]", text)):
        return "prefix"
    return ""


def parse_task(msg: dict[str, Any], cfg: Config) -> tuple[str, str]:
    """把通过过滤的消息文本解析为 (command, arg)；空前缀后内容按 ping 处理。"""
    text = str(msg.get("text", ""))
    body = text[len("/" + cfg.task_prefix):].strip()
    if not body:
        return ("ping", "")
    # 第一个空白前为命令名并转小写，其余原样作为单个参数串
    pieces = body.split(None, 1)
    command = pieces[0].lower()
    arg = pieces[1].strip() if len(pieces) > 1 else ""
    return (command, arg)


def task_id_for_ts(ts: str) -> str:
    """由消息 ts 派生 16 位小写十六进制 task_id（D02 <TASK_ID> 格式），便于日志关联。"""
    return hashlib.sha256(ts.encode("utf-8")).hexdigest()[:16]
```
条件：见卡头前提；输入消息来自 `conversations.history` 的 `messages[]` 对象；`text` 须为字符串，前缀与 `<TASK_PREFIX>` 整词一致。
检测/噪声：纯内存字符串判断，无外部行为；命中的过滤原因在 DEBUG 级 `task.filtered` 中记录 `ts` 与原因，不记录消息正文。

### 9. 白名单教学任务执行器

本段实现 `execute_task`：只支持 `ping`、`echo`、`help`、`hostinfo` 四个纯 Python 分支，返回固定回执、截断到 20000 字符的回显、命令帮助或平台与 Python 版本；其他命令返回固定拒绝文本，不回显参数。不调用子进程、不读写业务文件、不访问网络。

以下为 `slack_poll_lab.py` 第 9/15 段，从 `ALLOWED_COMMANDS` 到 `execute_task` 结束。

```python
# slack_poll_lab.py 第 9/15 段：白名单教学任务执行器

ALLOWED_COMMANDS = ("ping", "echo", "help", "hostinfo")  # 允许执行的四个教学命令


def execute_task(command: str, arg: str) -> str:
    """执行白名单教学任务并返回文本结果；未知命令返回拒绝文本，不抛异常。

    输入为 parse_task 拆出的命令名与参数字符串；输出为待分片回传的文本。
    只做纯 Python 分支，不调用 subprocess、os.system 或 eval；真实靶场需要
    其它能力时应在授权范围内自行替换本函数并重估权限与检测面。
    """
    if command == "ping":
        # 最小回执：确认轮询→执行→回复链路连通
        return "pong"
    if command == "echo":
        # echo 回显参数，空参数给固定提示；上限 20000 字符，供分片链路验证
        return arg[:20000] if arg else "(empty)"
    if command == "help":
        # 列出允许命令，便于操作者在测试频道内自检
        return "commands: ping | echo <text> | help | hostinfo"
    if command == "hostinfo":
        # 只暴露平台与 Python 版本，不读取主机名、用户名、环境变量与文件
        return f"platform={sys.platform} python={sys.version_info[0]}.{sys.version_info[1]}"
    # 未知命令只回固定拒绝文本，不回显可能含控制字符的长参数
    return "CSKF-LAB REJECT: unsupported command (allowed: ping, echo, help, hostinfo)"
```
条件：见卡头前提；仅在消息通过段 8 过滤后由段 11 调用；`echo` 参数上限 20000 字符，其余命令忽略参数；不执行任何系统命令。
检测/噪声：本段自身无网络与子进程行为；可观测结果仅是随后 `chat.postMessage` 回复文本（`pong`、回显、命令表、平台字符串或固定拒绝文本），主机侧不应出现由本程序派生的子进程。

### 10. 长结果分片与 chat.postMessage 回复

本段实现 `split_text` 与 `post_result`：按 `CHAT_CHUNK_LIMIT - 16 = 3484` 的有效宽度切片，保留 16 字符给 `(i/n) ` 序号头，超过 8 片截断并追加 `...[truncated]`；`post_result` 逐片调用 `chat.postMessage`，表单只含 `channel`、`thread_ts`、`text`，每片记录 `reply.sent`（含片序号、线程 ts 与新消息 ts），截断时追加 `reply.truncated` 告警。

以下为 `slack_poll_lab.py` 第 10/15 段，从 `split_text` 到 `post_result` 结束。

```python
# slack_poll_lab.py 第 10/15 段：长结果分片与 chat.postMessage 回复


def split_text(text: str, limit: int = CHAT_CHUNK_LIMIT,
               max_chunks: int = MAX_CHAT_CHUNKS) -> tuple[list[str], bool]:
    """把结果文本切成 ≤limit 的多片并返回 (chunks, truncated)。

    每片预留 16 字符给 '(i/n) ' 序号头，长度按字符计数（中文与 ASCII 同权）；
    超过 max_chunks 时截断最后一片并追加 '...[truncated]' 标记。
    """
    effective = max(1, limit - 16)
    payload = text if isinstance(text, str) and text else "(empty)"
    # 按固定长度切片，保持顺序且不丢字符；空串已在上方归一为 (empty)
    chunks = [payload[index:index + effective] for index in range(0, len(payload), effective)]
    truncated = len(chunks) > max_chunks
    if truncated:
        chunks = chunks[:max_chunks]
        # 截断标记也占用最后一片的预留空间，保证拼接序号头后仍 ≤limit
        tail = "...[truncated]"
        chunks[-1] = chunks[-1][:max(1, effective - len(tail))] + tail
    return chunks, truncated


def post_result(cfg: Config, thread_ts: str, text: str, task_id: str = "") -> int:
    """把执行结果按片发到原消息线程（channel + thread_ts），返回实际发出的片数。

    每片都调用 POST /api/chat.postMessage，只带 channel/thread_ts/text 三个表单字段；
    不传 parse_mode 以免 Markdown/HTML 解析差异，不传 unfurl 选项保持响应体最小。
    """
    chunks, truncated = split_text(text)
    total = len(chunks)
    for index, piece in enumerate(chunks, start=1):
        # 序号头让操作者在线程里按序阅读多片结果，也便于测试核对片数
        form = {"channel": cfg.channel_id, "thread_ts": thread_ts,
                "text": f"({index}/{total}) {piece}"}
        obj = call_with_retry(cfg, "chat.postMessage", form)
        # 只记片序号、线程 ts 与新消息 ts，不记录结果正文
        emit_log("INFO", "reply.sent", EXIT_OK,
                 f"chat.postMessage ok part={index}/{total} thread_ts={thread_ts} "
                 f"ts={obj.get('ts', '')}",
                 bytes_=len(form["text"].encode("utf-8")), task_id=task_id)
    if truncated:
        # 截断属预期保护的降级行为，单独记 WARN 便于在实验输出中识别
        emit_log("WARN", "reply.truncated", EXIT_OK,
                 f"result truncated after {MAX_CHAT_CHUNKS} chunks", task_id=task_id)
    return total
```
条件：见卡头前提；每片文本拼接序号头后不超过 3500 字符，远低于 Slack `chat.postMessage` 40000 字符上限；`thread_ts` 取原命令消息 ts；仅对已加入的 `<CHANNEL_ID>` 回复，不使用 `chat:write.public`。
检测/噪声：每个分片产生一次 `POST /api/chat.postMessage` 表单请求，同一 `thread_ts` 下出现带 `(1/n) ` 等序号头的连续消息；回复请求数与长度变化与 `reply.sent` 日志一致；截断时出现 `reply.truncated`。

### 11. 单轮翻页收集、消息处理与持续轮询

本段实现 `poll_once` 与 `run_polling`。`poll_once` 分两阶段：先以固定 `oldest=state.last_ts`、`limit=20`、`inclusive=false` 和 `cursor` 翻完所有页（页数上限 50），按 `ts` 去重合并；再按 ts 升序逐条处理——过滤消息只推进内存游标，授权消息执行白名单任务、分片回复全部成功后追加 `processed_ts`、推进 `last_ts` 并原子落盘，页末补写一次只含过滤消息的游标变化。`run_polling` 先执行 `auth.test`，再按 `--max-polls` 与 `--poll-interval` 循环，把 `SlackApiError` 转成带提示的 `CardError`，Ctrl+C 按正常停止处理。

以下为 `slack_poll_lab.py` 第 11/15 段，从 `poll_once` 到 `run_polling` 结束。

```python
# slack_poll_lab.py 第 11/15 段：单轮翻页收集、消息处理与持续轮询


def poll_once(cfg: Config, state: State) -> int:
    """执行一轮轮询：固定 oldest 翻完所有页 → 按 ts 升序处理 → 逐条持久化游标。

    两阶段收集避免在翻页途中推进 last_ts 而跳过较旧页中的未处理消息；
    返回本轮接受并回复的任务数。
    """
    emit_log("DEBUG", "poll.begin", EXIT_OK, f"poll round start last_ts={state.last_ts}")
    collected: dict[str, dict[str, Any]] = {}
    cursor = ""
    pages = 0
    # 阶段一：按 next_cursor 翻页收集，oldest 固定为本轮开始时的 state.last_ts
    while True:
        pages += 1
        if pages > PAGE_CURSOR_LIMIT:
            raise CardError(EXIT_NET, "E_INTERNAL", "history pagination exceeded page limit")
        # 表单字段名与清单一致：channel、oldest、limit=20、inclusive=false；翻页追加 cursor
        form = {"channel": cfg.channel_id, "oldest": state.last_ts,
                "limit": str(HISTORY_LIMIT), "inclusive": "false"}
        if cursor:
            form["cursor"] = cursor
        obj = call_with_retry(cfg, "conversations.history", form)
        messages = obj.get("messages")
        if not isinstance(messages, list):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "conversations.history missing messages list")
        # 同 ts 可能跨页重复出现，用 ts 作键去重；非法 ts 直接跳过并记 WARN
        for raw in messages:
            if not isinstance(raw, dict):
                continue
            ts = raw.get("ts")
            if not isinstance(ts, str) or not TS_RE.fullmatch(ts) or ts == "0":
                emit_log("WARN", "task.malformed", EXIT_VERIFY,
                         "message with invalid ts skipped")
                continue
            collected.setdefault(ts, raw)
        cursor = extract_next_cursor(obj)
        if not cursor:
            break
    # 阶段二：按 ts 升序处理，保证游标单调前进且不遗漏较旧页
    handled = 0
    dirty = False
    for ts in sorted(collected, key=ts_key):
        if ts in state.processed or not ts_newer(ts, state.last_ts):
            continue
        msg = collected[ts]
        reason = filter_reason(msg, cfg)
        if reason:
            # 过滤消息也推进 last_ts，避免同一段频道闲聊每轮被反复拉取
            emit_log("DEBUG", "task.filtered", EXIT_OK, f"skip ts={ts} reason={reason}")
            state.last_ts = ts
            dirty = True
            continue
        command, arg = parse_task(msg, cfg)
        task_id = task_id_for_ts(ts)
        # 记录任务 ts、命令名与文本字节数，不记录完整命令文本
        emit_log("INFO", "task.recv", EXIT_OK,
                 f"task accepted ts={ts} cmd={command}", task_id=task_id,
                 bytes_=len(str(msg.get("text", "")).encode("utf-8")))
        result = execute_task(command, arg)
        post_result(cfg, ts, result, task_id=task_id)
        # 回传全部成功后才登记 processed 并落盘游标，失败时重启可重放该消息
        state.processed.append(ts)
        state.processed = state.processed[-PROCESSED_KEEP:]
        state.last_ts = ts
        save_state(cfg.state_file, state)
        dirty = False
        handled += 1
        emit_log("INFO", "state.saved", EXIT_OK,
                 f"advanced last_ts={ts} processed={len(state.processed)}", task_id=task_id)
    if dirty:
        # 本轮只有被过滤消息时补一次落盘，防止重启后重复扫描同一段闲聊
        save_state(cfg.state_file, state)
    emit_log("DEBUG", "poll.done", EXIT_OK,
             f"round done pages={pages} messages={len(collected)} handled={handled}")
    return handled


def run_polling(cfg: Config, state: State) -> int:
    """启动自检后进入轮询循环，按 --max-polls 或 Ctrl+C 结束；错误分支转 CardError。"""
    auth_test(cfg)  # invalid_auth/missing_scope 等在启动自检阶段即失败退出
    rounds = 0
    try:
        while True:
            if cfg.max_polls and rounds >= cfg.max_polls:
                break
            rounds += 1
            try:
                poll_once(cfg, state)
            except SlackApiError as exc:
                # 把 missing_scope/not_in_channel/invalid_auth 等转成带提示的 D02 错误
                raise slack_error_to_card(exc)
            if cfg.max_polls and rounds >= cfg.max_polls:
                break
            # 轮次间等待 poll_interval 秒，模拟操作者在命令之间留出的空闲窗口
            time.sleep(cfg.poll_interval)
    except KeyboardInterrupt:
        # Ctrl+C 属正常停止，已持久化的游标保留供下次续跑
        emit_log("INFO", "poll.stop", EXIT_OK, f"interrupted; last_ts={state.last_ts}")
        return EXIT_OK
    emit_log("INFO", "poll.stop", EXIT_OK,
             f"polling finished rounds={rounds} last_ts={state.last_ts}")
    return EXIT_OK
```
条件：见卡头前提；`auth.test` 通过后方可轮询；翻页超过 50 页归 `E_INTERNAL`；`chat.postMessage` 失败时该消息游标不落盘，重启按至少一次语义重放。
检测/噪声：每轮按 `next_cursor` 发出 1–N 次 `POST /api/conversations.history`，执行后发出 `POST /api/chat.postMessage`，并伴随状态文件临时写入与改名；`task.recv`/`reply.sent`/`state.saved` 在 INFO 可见，`task.filtered`/`poll.begin`/`poll.done` 仅在 DEBUG 可见。

### 12. 回环 Slack Web API mock 服务

本段定义 `MockState`、`MockServer` 与 `MockHandler`：mock 只监听 `127.0.0.1:<LOCAL_PORT>`，实现 `/api/auth.test`、`/api/conversations.history`、`/api/chat.postMessage` 三个端点；所有请求先比对 `Authorization: Bearer <token>`，不匹配返回 Slack 风格的 HTTP 200 + `ok=false`/`invalid_auth`；`--inject` 可在 `auth.test` 注入 `invalid_auth`、在 `conversations.history` 注入 `missing_scope`/`not_in_channel` 或一次 HTTP 429（`Retry-After: 1`）；`conversations.history` 严格校验 `limit=20`、`inclusive=false`、`oldest` 与 `channel`，并按 `cursor` 返回两页脚本消息与 `response_metadata.next_cursor`；`chat.postMessage` 记录每次回复供断言。

以下为 `slack_poll_lab.py` 第 12/15 段，从 `MockState` 到 `MockHandler` 结束。

```python
# slack_poll_lab.py 第 12/15 段：回环 Slack Web API mock 服务


@dataclass
class MockState:
    """mock 服务端状态：校验令牌、记录调用次数与 chat.postMessage 结果供断言。"""
    token: str
    channel: str
    allowed_user: str
    prefix: str
    inject: str = ""
    history_calls: int = 0
    fired_429: bool = False
    posts: list[dict[str, str]] = field(default_factory=list)


class MockServer(ThreadingHTTPServer):
    """带 mock_state 的 ThreadingHTTPServer；daemon_threads 防止请求线程阻止退出。"""
    daemon_threads = True

    def __init__(self, addr: tuple[str, int], mock_state: MockState) -> None:
        super().__init__(addr, MockHandler)
        self.mock_state = mock_state


class MockHandler(BaseHTTPRequestHandler):
    """实现 auth.test / conversations.history / chat.postMessage 三个最小端点。"""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """覆盖默认访问日志，避免把请求行写到 stderr 干扰本程序 JSON Lines。"""
        return

    def _send_json(self, status: int, obj: dict[str, Any],
                   extra: dict[str, str] | None = None) -> None:
        """发送 JSON 响应，显式 Content-Length 让 urllib 正常读完连接。"""
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        """按路径分派三个 mock 端点，先校验 Bearer 令牌再解析表单。"""
        state: MockState = self.server.mock_state  # type: ignore[attr-defined]
        path = urllib.parse.urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._send_json(404, {"ok": False, "error": "unknown_method"})
            return
        method = path[len("/api/"):]
        # 令牌缺失或与 mock 不一致一律返回 Slack 风格的 HTTP 200 + ok=false
        if self.headers.get("Authorization", "") != f"Bearer {state.token}":
            self._send_json(200, {"ok": False, "error": "invalid_auth"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = -1
        if length < 0 or length > 65536:
            self._send_json(200, {"ok": False, "error": "invalid_form_data"})
            return
        raw = self.rfile.read(length) if length else b""
        # 表单按 urlencoded 解析，keep_blank_values 保留空文本便于校验参数存在性
        form = {key: values[0] for key, values in urllib.parse.parse_qs(
            raw.decode("utf-8", "replace"), keep_blank_values=True).items()}
        emit_log("DEBUG", "mock.request", EXIT_OK, f"mock received {method}")
        if method == "auth.test":
            self._handle_auth_test(state)
        elif method == "conversations.history":
            self._handle_history(state, form)
        elif method == "chat.postMessage":
            self._handle_post(state, form)
        else:
            self._send_json(200, {"ok": False, "error": "unknown_method"})

    def _handle_auth_test(self, state: MockState) -> None:
        """auth.test：注入 invalid_auth 时返回 ok=false，否则返回合成 bot 标识。"""
        if state.inject == "invalid_auth":
            self._send_json(200, {"ok": False, "error": "invalid_auth"})
            return
        # team/user/bot 标识均为合成测试值，不对应任何真实 workspace
        self._send_json(200, {"ok": True, "team_id": "T0LAB00001",
                              "user_id": "U0LABBOT01", "bot_id": "B0LABBOT01",
                              "team": "lab-test"})

    def _handle_history(self, state: MockState, form: dict[str, str]) -> None:
        """conversations.history：校验必选参数、注入错误、按 cursor 返回两页脚本消息。"""
        if state.inject == "missing_scope":
            self._send_json(200, {"ok": False, "error": "missing_scope",
                                  "needed": "channels:history", "provided": "channels:read"})
            return
        if state.inject == "not_in_channel":
            self._send_json(200, {"ok": False, "error": "not_in_channel"})
            return
        if state.inject == "429" and not state.fired_429:
            # 只注入一次 429，客户端按 Retry-After 退避后重试即可进入正常分页
            state.fired_429 = True
            self._send_json(429, {"ok": False, "error": "ratelimited"}, {"Retry-After": "1"})
            return
        if form.get("channel") != state.channel:
            self._send_json(200, {"ok": False, "error": "channel_not_found"})
            return
        # 严格校验清单要求的三个固定表单参数，避免客户端漏传被宽松 mock 掩盖
        if (form.get("limit") != str(HISTORY_LIMIT) or form.get("inclusive") != "false"
                or "oldest" not in form):
            self._send_json(200, {"ok": False, "error": "invalid_arguments"})
            return
        state.history_calls += 1
        page1, page2 = build_mock_pages(state.allowed_user, state.prefix)
        cursor = form.get("cursor", "")
        if cursor == "":
            batch, has_more, next_cursor = page1, True, "c2"
        elif cursor == "c2":
            batch, has_more, next_cursor = page2, False, ""
        else:
            self._send_json(200, {"ok": False, "error": "invalid_cursor"})
            return
        oldest = form.get("oldest", "0")
        # 模拟 inclusive=false：只返回严格晚于 oldest 的消息
        batch = [msg for msg in batch if ts_newer(msg["ts"], oldest)]
        self._send_json(200, {"ok": True, "messages": batch, "has_more": has_more,
                              "response_metadata": {"next_cursor": next_cursor}})

    def _handle_post(self, state: MockState, form: dict[str, str]) -> None:
        """chat.postMessage：检查 channel/thread_ts/text 并记录到 posts 供断言。"""
        if form.get("channel") != state.channel:
            self._send_json(200, {"ok": False, "error": "channel_not_found"})
            return
        text = form.get("text", "")
        thread_ts = form.get("thread_ts", "")
        if not text or not thread_ts:
            self._send_json(200, {"ok": False, "error": "invalid_arguments"})
            return
        # 生成 10 位秒+6 位微秒的合成 ts，从 1710000020 起递增便于核对顺序
        ts = f"{1710000020 + len(state.posts):010d}.000100"
        state.posts.append({"ts": ts, "thread_ts": thread_ts, "text": text})
        self._send_json(200, {"ok": True, "channel": state.channel, "ts": ts,
                              "message": {"type": "message", "ts": ts,
                                          "thread_ts": thread_ts, "text": text}})
```
条件：见卡头前提；仅用于 `--mock`，只绑定 `127.0.0.1:<LOCAL_PORT>`，不访问外部网络；测试令牌由 `--mock` 在内存派生或取配置值，`--inject` 仅改变 mock 响应序列。
检测/噪声：主机侧出现一次 `127.0.0.1:<LOCAL_PORT>` 监听与多轮短连接 `POST /api/...`；本段不写访问日志（`log_message` 为空），`mock.request` 仅在 DEBUG 输出方法名。

### 13. mock 脚本页、场景驱动与断言

本段给出 `build_mock_pages` 与 `run_mock`：`build_mock_pages` 构造两页（最新在前）共 6 条消息，覆盖 `bot_id`、`subtype`、`user`、`prefix` 四种跳过原因与 `ping`、3600 字符 `echo` 两个有效任务；`run_mock` 启动回环 mock、用临时目录保存状态文件、默认只跑一轮，正常与 429 重试场景断言 `posts=3`、`history_calls=2`、`last_ts=1710000012.000100`，结束时关闭服务并清理临时目录。

以下为 `slack_poll_lab.py` 第 13/15 段，从 `build_mock_pages` 到 `run_mock` 结束。

```python
# slack_poll_lab.py 第 13/15 段：mock 脚本页、场景驱动与断言


def build_mock_pages(allowed_user: str, prefix: str) -> tuple[list[dict[str, Any]],
                                                              list[dict[str, Any]]]:
    """构造两页模拟消息（Slack 返回顺序为最新在前）：覆盖 4 种跳过原因与 2 个有效任务。"""
    p = "/" + prefix
    page1 = [
        # 有效任务 1：授权用户、无 bot_id/subtype、前缀后为 ping
        {"ts": "1710000012.000100", "user": allowed_user, "text": p + " ping"},
        # 跳过原因 bot_id：bot 自己的回执，防止自激循环
        {"ts": "1710000011.000100", "user": allowed_user, "bot_id": "B0LABBOT01",
         "text": p + " ping"},
        # 跳过原因 subtype：频道加入事件
        {"ts": "1710000010.000100", "user": allowed_user, "subtype": "channel_join",
         "text": "joined"},
    ]
    page2 = [
        # 跳过原因 user：非 <ALLOWED_USER_ID>
        {"ts": "1710000009.000100", "user": "U0NOTUSR0001", "text": p + " ping"},
        # 跳过原因 prefix：前缀不在文本开头
        {"ts": "1710000008.000100", "user": allowed_user, "text": "note " + p + " ping"},
        # 有效任务 2：3600 字符 echo，触发 2 片 chat.postMessage 验证分片
        {"ts": "1710000007.000100", "user": allowed_user, "text": p + " echo " + "A" * 3600},
    ]
    return page1, page2


def run_mock(cfg: Config) -> int:
    """启动回环 mock Slack API，用真实 HTTP 客户端跑一轮并断言可观察结果。"""
    token = cfg.bot_token or MOCK_TOKEN
    set_redact_token(token)
    mock_state = MockState(token=token, channel=cfg.channel_id,
                           allowed_user=cfg.allowed_user_id, prefix=cfg.task_prefix,
                           inject=cfg.inject)
    try:
        server = MockServer(("127.0.0.1", cfg.local_port), mock_state)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM",
                        f"mock bind 127.0.0.1:{cfg.local_port} failed: {type(exc).__name__}")
    # serve_forever 放到 daemon 线程，主线程执行轮询逻辑，结束时 shutdown
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    with tempfile.TemporaryDirectory(prefix="cskf-slack-mock-") as tmpdir:
        # mock 强制指向回环 mock 与临时状态文件，避免污染配置里的真实路径与地址
        effective = replace(
            cfg, api_base=f"http://127.0.0.1:{server.server_address[1]}", bot_token=token,
            state_file=os.path.join(tmpdir, "slack-state.json"),
            # 未显式给 --max-polls 时 mock 只跑一轮，避免默认 0 表示无限轮询
            max_polls=cfg.max_polls or 1, poll_interval=1,
        )
        emit_log("INFO", "mock.start", EXIT_OK,
                 f"mock listening on {effective.api_base} channel={cfg.channel_id}")
        try:
            state = load_state(effective)
            run_polling(effective, state)
            # 正常与 429 重试场景都应完成 2 个任务、发出 3 片回复并推进到最新 ts
            if cfg.inject in ("", "429"):
                if len(mock_state.posts) != 3 or mock_state.history_calls != 2:
                    raise CardError(EXIT_VERIFY, "E_VERIFY",
                                    f"mock invariant failed posts={len(mock_state.posts)} "
                                    f"history_calls={mock_state.history_calls}")
                if state.last_ts != "1710000012.000100":
                    raise CardError(EXIT_VERIFY, "E_VERIFY",
                                    f"unexpected last_ts={state.last_ts}")
            print(f"mock ok inject={cfg.inject or 'none'} posts={len(mock_state.posts)} "
                  f"history_calls={mock_state.history_calls} last_ts={state.last_ts}")
        finally:
            server.shutdown()
            server.server_close()
    return EXIT_OK
```
条件：见卡头前提；`--mock` 仅绑定 `127.0.0.1:<LOCAL_PORT>` 且使用临时目录保存状态；`--inject` 对应分支下 `run_polling` 先抛出错误，由 `main` 映射为退出码 4。
检测/噪声：run 期间能看到 `mock.start`、`state.init`、`auth.ok`、`task.recv`/`reply.sent`/`state.saved`/`poll.stop` 与 `mock.request`（DEBUG）；测试目录在结束时删除；本段不访问 `127.0.0.1` 以外的地址。

### 14. 离线内存自检与断言

本段实现 `_expect` 与 `run_selftest`：不联网、不监听、不写文件、不需要令牌，覆盖过滤四条件与整词前缀边界、任务解析与执行器上限/拒绝、分片长度与截断标记、`classify_slack_error` 对 `invalid_auth`/`missing_scope`/`not_in_channel`/`ratelimited`/`channel_not_found`/5xx 的映射、操作提示文案、`ts` 比较与游标提取、基址校验的放行与拒绝用例。全部通过才输出 `self-check ok`，任一失败抛退出码 3 `E_VERIFY`。

以下为 `slack_poll_lab.py` 第 14/15 段，从 `_expect` 到 `run_selftest` 结束。

```python
# slack_poll_lab.py 第 14/15 段：离线内存自检与断言


def _expect(condition: bool, message: str) -> None:
    """自检断言：失败抛 E_VERIFY（退出 3），成功无返回值。"""
    if not condition:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"selftest failed: {message}")


def run_selftest(cfg: Config) -> None:
    """纯内存核对过滤、前缀、执行器、分片、错误映射与游标比较，不联网不写文件。"""
    # 1) 过滤条件：分别命中 bot_id、subtype、user、prefix，并核对两种合法形态
    valid_msg = {"ts": "1710000012.000100", "user": cfg.allowed_user_id,
                 "text": f"/{cfg.task_prefix} ping"}
    _expect(filter_reason(valid_msg, cfg) == "", "valid message must pass")
    _expect(filter_reason(dict(valid_msg, bot_id="B0LABBOT01"), cfg) == "bot_id",
            "bot_id skip")
    _expect(filter_reason(dict(valid_msg, subtype="channel_join"), cfg) == "subtype",
            "subtype skip")
    _expect(filter_reason(dict(valid_msg, user="U0NOTUSR0001"), cfg) == "user",
            "user skip")
    _expect(filter_reason(dict(valid_msg, text="note /" + cfg.task_prefix + " ping"),
                          cfg) == "prefix", "prefix skip")
    # 前缀整词边界：/cskfx 不能当 /cskf；只有前缀本身按 ping 处理
    _expect(filter_reason(dict(valid_msg, text="/" + cfg.task_prefix + "x ping"),
                          cfg) == "prefix", "boundary skip")
    _expect(filter_reason(dict(valid_msg, text="/" + cfg.task_prefix), cfg) == "",
            "bare prefix allowed")
    # 2) 任务解析与白名单执行器
    _expect(parse_task(valid_msg, cfg) == ("ping", ""), "parse ping")
    echo_msg = {"text": f"/{cfg.task_prefix}   ECHO hello world"}
    _expect(parse_task(echo_msg, cfg) == ("echo", "hello world"), "parse echo")
    _expect(execute_task("ping", "") == "pong", "exec ping")
    _expect(execute_task("echo", "x" * 30000) == "x" * 20000, "exec echo cap")
    _expect(execute_task("rm", "-rf /").startswith("CSKF-LAB REJECT"), "exec reject")
    # 3) 分片：3600 字符按 3484 有效宽度切成 2 片，拼序号头后每片 ≤3500
    chunks, truncated = split_text("A" * 3600)
    _expect(len(chunks) == 2 and not truncated, "split 3600 into 2 chunks")
    for index, piece in enumerate(chunks, start=1):
        _expect(len(f"({index}/2) {piece}") <= CHAT_CHUNK_LIMIT,
                "chunk with header fits limit")
    many, many_truncated = split_text("B" * 40000)
    _expect(len(many) == MAX_CHAT_CHUNKS and many_truncated, "long text truncated at 8 chunks")
    _expect(many[-1].endswith("...[truncated]"), "truncation marker present")
    # 4) 错误映射：ok=false 的 error 分支与 429 Retry-After
    e_auth = classify_slack_error(200, {}, {"ok": False, "error": "invalid_auth"})
    _expect((e_auth.code, e_auth.short) == (4, "E_AUTH"), "invalid_auth -> E_AUTH")
    e_scope = classify_slack_error(200, {}, {"ok": False, "error": "missing_scope",
                                            "needed": "channels:history",
                                            "provided": "channels:read"})
    _expect((e_scope.code, e_scope.short) == (4, "E_PERM")
            and "channels:history" in e_scope.detail, "missing_scope -> E_PERM")
    e_chan = classify_slack_error(200, {}, {"ok": False, "error": "not_in_channel"})
    _expect((e_chan.code, e_chan.short) == (4, "E_PERM"), "not_in_channel -> E_PERM")
    e_rate = classify_slack_error(429, {"Retry-After": "3"},
                                  {"ok": False, "error": "ratelimited"})
    _expect((e_rate.code, e_rate.short, e_rate.retry_after) == (2, "E_RATE_LIMIT", 3.0),
            "429 retry_after")
    e_nf = classify_slack_error(200, {}, {"ok": False, "error": "channel_not_found"})
    _expect((e_nf.code, e_nf.short) == (1, "E_NOT_FOUND"), "channel_not_found -> E_NOT_FOUND")
    e_500 = classify_slack_error(500, {}, {"ok": False, "error": "internal_error"})
    _expect((e_500.code, e_500.short) == (2, "E_INTERNAL"), "5xx -> E_INTERNAL")
    # 5) 退出提示文案：not_in_channel/missing_scope/invalid_auth 各自带操作建议
    _expect("invite" in slack_error_to_card(e_chan).message, "not_in_channel hint")
    _expect("missing_scope" in slack_error_to_card(e_scope).message, "missing_scope hint")
    _expect("stop polling" in slack_error_to_card(e_auth).message, "invalid_auth hint")
    # 6) 游标比较与翻页游标提取（整数元组比较，不受浮点精度影响）
    _expect(ts_newer("1710000012.000100", "1710000011.999999"), "ts order")
    _expect(not ts_newer("1710000011.000100", "1710000011.000100"), "ts equality")
    _expect(extract_next_cursor({"response_metadata": {"next_cursor": " c2 "}}) == "c2",
            "cursor extract")
    _expect(extract_next_cursor({"response_metadata": {}}) == "", "empty cursor")
    # 7) 基址校验：回环 http 与 .test https 通过，非回环 http/公网 https/带路径均拒绝
    _expect(validate_api_base("http://127.0.0.1:8080") == "http://127.0.0.1:8080",
            "loopback http ok")
    _expect(validate_api_base("https://lab.test") == "https://lab.test", ".test https ok")
    for bad in ("http://lab.test", "https://example.com",
                "http://127.0.0.1:8080/api", "http://user:pw@127.0.0.1"):
        try:
            validate_api_base(bad)
        except CardError as exc:
            _expect(exc.short == "E_ARG", f"bad api_base mapped E_ARG: {bad}")
            continue
        _expect(False, f"bad api_base accepted: {bad}")
    # 所有断言通过后才打印成功标记供校验行核对
    print("self-check ok")
```
条件：见卡头前提；仅使用内存对象与纯函数，不导入第三方包、不联网、不监听端口、不读写磁盘；默认配置即可运行，令牌可为空。
检测/噪声：本机执行不产生网络连接、监听端口与文件写入；若把脚本保存到磁盘，Windows 可能产生 Sysmon 11（FileCreate）或 Linux 文件创建审计；进程无持久化改动。

### 15. 入口与统一错误出口

本段实现 `main`：调用 `parse_args` 与 `build_config` 后按模式分派 `--selftest`、`--mock` 或 `--run`；`--run` 先从 `<STATE_FILE>` 或 `<LAST_TS>` 恢复游标再进入轮询。`CardError` 与启动阶段的 `SlackApiError` 统一转成 `fatal` JSONL 日志并返回 D02 退出码；Ctrl+C 以 0 结束并保留已持久化游标。

以下为 `slack_poll_lab.py` 第 15/15 段，从 `main` 到脚本入口结束。

```python
# slack_poll_lab.py 第 15/15 段：入口与统一错误出口


def main(argv: list[str]) -> int:
    """程序入口：按模式分派 self/mock/run，把受控异常映射为 D02 退出码并记 fatal 日志。"""
    try:
        cli = parse_args(argv)
        cfg = build_config(cli)
        if cfg.mode == "selftest":
            # 自检不读取状态文件、不发起网络请求
            run_selftest(cfg)
            return EXIT_OK
        if cfg.mode == "mock":
            return run_mock(cfg)
        # --run：从 <STATE_FILE> 或 <LAST_TS> 恢复游标后进入轮询
        state = load_state(cfg)
        return run_polling(cfg, state)
    except CardError as exc:
        # 受控错误：fatal 日志带短码与说明，进程以对应 0–4 退出码结束
        emit_log("ERROR", "fatal", exc.code, exc.message,
                 err=f"{exc.short}: {exc.message}")
        return exc.code
    except SlackApiError as exc:
        # 启动自检或未在轮询内转换的 API 错误统一落到这里
        card = slack_error_to_card(exc)
        emit_log("ERROR", "fatal", card.code, card.message,
                 err=f"{card.short}: {card.message}")
        return card.code
    except KeyboardInterrupt:
        # 交互环境 Ctrl+C 按正常停止处理，不改变已落盘状态
        emit_log("INFO", "fatal", EXIT_OK, "interrupted by user")
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；整卡 15 段按序拼合后即为可被 `构建：` 与 `校验：` 直接处理的 `slack_poll_lab.py`；Ctrl+C 仅在交互终端触发。
检测/噪声：无独立行为，随主流程触发；所有失败统一在 `fatal` 事件输出短码、原因与退出码，日志经 `redact_text` 脱敏。

## 预期行为与失败分支

正常链路：`--mock` 下程序先 `auth.test` 得到 `ok=true`（记录 `auth.ok`），随后以 `limit=20`、`inclusive=false`、`oldest=0` 请求 `conversations.history` 第一页，按 `response_metadata.next_cursor=c2` 取第二页；合并去重后按 ts 升序处理 6 条消息，其中 4 条分别因 `bot_id`、`subtype`、`user`、`prefix` 被跳过，2 条有效任务为 `ping`（1 片 `pong`）与 3600 字符 `echo`（2 片，每片拼 `(i/2) ` 序号头且 ≤3500 字符），共发出 3 次 `chat.postMessage` 在线程 `1710000007.000100` 与 `1710000012.000100` 内回复；每条有效任务回传成功后原子写临时状态文件并推进 `last_ts`，最终 `last_ts=1710000012.000100`、`processed_ts` 含两个 ts，输出 `mock ok inject=none posts=3 history_calls=2 last_ts=1710000012.000100` 并以 0 退出。`--run` 下进入持续轮询（默认每 5 秒一轮）直到 `--max-polls` 或 Ctrl+C；真实工作区中 bot 只看到已加入的 `<CHANNEL_ID>` 且在所需 scope 范围内保留历史消息。

| 场景 | 预期行为或失败结果 | 依据 |
| --- | --- | --- |
| `auth.test` 返回 `ok=false`/`invalid_auth` 或 HTTP 401 | 不进 `conversations.history`，`fatal` 含 `invalid_auth: stop polling and rotate the test token`，退出 4（`E_AUTH`） | 段 7 `auth_test`、段 6 `classify_slack_error`、段 15 `main` |
| 缺 `channels:history`/`groups:history`（`missing_scope`，HTTP 200 + `ok=false` 或 403） | `missing_scope` 提示补 scope 并拒绝启动/停止，退出 4（`E_PERM`）；`auth.test` 在缺 `chat:write` 等 scope 时也可能直接返回 `missing_scope` | 段 6、段 7 `slack_error_to_card` |
| bot 未加入 `<CHANNEL_ID>`（`not_in_channel`） | 历史或回复调用失败，提示 `invite the bot to <CHANNEL_ID> then restart`，退出 4（`E_PERM`） | 段 6、段 7、段 11 |
| `<CHANNEL_ID>` 写错或频道已归档（`channel_not_found`） | 退出 1（`E_NOT_FOUND`），不重试 | 段 6 `classify_slack_error` |
| HTTP 429 带 `Retry-After` 或 HTTP 200 + `error=ratelimited` + JSON `retry_after` | 记 `api.rate_limited`（`rc=2`），按 `max(1, retry_after)` 秒睡眠后重试同一请求；连续超过 30 次退出 2（`E_RATE_LIMIT`） | 段 6 `_parse_retry_after`、段 7 `call_with_retry` |
| 网络拒绝/重置/DNS 失败、请求超时、HTTP 5xx | 记 `api.net_backoff`，按 2/4/8/16/30 秒退避，最多 8 次；用尽退出 2（`E_NET`/`E_TIMEOUT`/`E_INTERNAL`） | 段 6、段 7 |
| 无新消息或消息 ts 不大于 `<LAST_TS>` | 本轮 `handled=0`，不改 `last_ts`，不写状态文件（无过滤消息时），下一轮继续 | 段 11 `poll_once` |
| 只有被过滤消息（bot/subtype/他人/非前缀闲聊） | 每轮只拉取一次，升序推进 `last_ts` 并在页末落盘，不回复、不追加 `processed_ts` | 段 8 `filter_reason`、段 11 |
| 消息文本为 `/<TASK_PREFIX>`、`/<TASK_PREFIX> ping` 等 | 空内容按 `ping` 返回 `pong`；前缀后无空白字符（如 `/cskfx`）被跳过，不误触发 | 段 8、段 14 自检 |
| 白名单外命令（如 `/<TASK_PREFIX> rm -rf /`） | 不执行系统命令，回复 `CSKF-LAB REJECT: unsupported command (allowed: ping, echo, help, hostinfo)` 并正常推进游标 | 段 9 `execute_task` |
| `chat.postMessage` 第 2 片失败（429 用尽或网络断开） | 该消息 `processed_ts`/`last_ts` 不落盘，进程退出 2；重启后重放该任务，已发出的第 1 片可能重复（至少一次语义） | 段 10、段 11 |
| 回复超过 8 片能力（约 27,872 字符以上有效文本） | 只发 8 片，末片追加 `...[truncated]` 并记 `reply.truncated` | 段 10 `split_text`、`post_result` |
| `--inject 429`（仅 mock） | 首次 `conversations.history` 返回 HTTP 429 `Retry-After: 1`，退避后重试成功，仍得 `posts=3 history_calls=2`，退出 0 | 段 12 `_handle_history`、段 13 `run_mock` |
| `--inject invalid_auth/missing_scope/not_in_channel`（仅 mock） | 分别以退出码 4 的 `E_AUTH`/`E_PERM`/`E_PERM` 结束，mock 服务在 `finally` 中关闭 | 段 12、段 13、段 15 |
| `<STATE_FILE>` 已存在但损坏、带 BOM、非法 JSON 或字段不符 | 退出 3（`E_JSON`/`E_VERIFY`），不静默归零重放旧任务 | 段 5 `load_state` |
| 状态文件读/写被拒、mock 端口被占用 | 退出 4（`E_PERM`），不进入轮询或退出前提示绑定失败 | 段 5、段 13 |
| 参数或配置非法（未选模式、未知参数、范围/正则越界、显式配置不存在、`--run` 缺令牌） | 退出 1（`E_ARG`）；显式配置缺失不跳过文件层；JSON 语法/类型错分别退出 3（`E_JSON`/`E_VERIFY`） | 段 3、段 4 |

## 对应检测观测

### Slack 侧审计与访问日志

- **方法调用与频次**：Slack 工作区审计日志（Audit Logs，需企业版/合规导出）与自建 mock/受控代理访问日志中，可观测 `auth.test` 启动调用、周期性 `conversations.history`（伴随 `cursor` 翻页）、任务执行后的 `chat.postMessage`。`conversations.history` 读取的是频道历史，`chat.postMessage` 以 `thread_ts` 在原消息下形成回复串；mock 访问日志与真实工作区审计记录的字段粒度不同，应以测试工作区实际导出核对。
- **应用安装与令牌来源**：新装 Slack App（`app_installed` 类审计事件）、bot token 的 OAuth 授权记录、`auth.test` 调用来源 IP（同时检查企业出口 NAT/代理与 EDR 网络连接记录）。测试 App 只授予 `channels:read`/`channels:history`（私有频道为 `groups:read`/`groups:history`）+ `chat:write`；出现 `chat:write.public`、`admin`、`channels:manage` 等 scope 变更、token 出现在非预期主机或短时间多 IP 复用，应作为高优先级线索。
- **错误码信号**：429（`ratelimited`）与 `Retry-After`、`missing_scope`（响应含 `needed`/`provided`）、`invalid_auth`/`token_revoked`、`not_in_channel`、`channel_not_found` 等响应；客户端自产 `api.rate_limited`/`api.net_backoff`/`fatal` 只在被控主机侧可见，服务端审计/代理日志中的错误状态与之时间对应。
- **出站周期与流量**：到 Slack Web API 的 HTTPS 出站（TCP/443，测试环境为 `127.0.0.1:<LOCAL_PORT>`），轮询间隔由 `--poll-interval` 或真实操作者命令节奏决定；每轮请求体是短小的 `application/x-www-form-urlencoded` 表单（`channel`、`oldest`、`limit=20`、`inclusive=false`、可选 `cursor`），回复请求随分片数线性增加且每片文本 ≤3500 字符。TLS 内路径/表单不可见时，可用目的域名、SNI、连接周期、请求/响应体大小与工作区已知 App 关联；受控 TLS 代理或 mock 直接记录 `POST /api/conversations.history` 与 `POST /api/chat.postMessage`。

### 主机与网络遥测、ATT&CK 与库内资料

- **主机进程与网络**：`stderr` JSONL 中出现 `slackpoll` 组件的 `auth.ok`、`task.recv`、`reply.sent`、`state.saved`；命令行审计（Sysmon 1、Windows 4688、Linux auditd `execve`）可见 `python ... slack_poll_lab.py --run`，但令牌不在 argv（本卡拒绝 `--slack-bot-token`）；状态文件创建/改名可由 Sysmon 11 与文件审计观察；网络侧可用 Sysmon 3（Network Connect）、Zeek `conn.log`/`http.log` 或代理日志核对到 API 基址的周期连接与请求体长度。库内参照 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。
- **ATT&CK 映射**：以第三方 Web 服务承载轮询与回复对应 `T1102.002`（Web Service: Bidirectional Communication，Command and Control，2026-12-23 核对官方页面）；以标准 Web API/HTTP 表单作为应用层协议对应 `T1071.001`（Application Layer Protocol: Web Protocols，Command and Control）；工作区审计日志中应用安装与令牌滥用可并记凭据/账户相关技术，但本卡不展开。检测映射总表见 [检测映射.md](../../C2流量与协议特征/检测映射.md)，未针对 Slack Web API 编写成品 Sigma/Suricata 规则，专用规则写卡时回填。
- **误报与基线**：合法的 Slack 集成/监控机器人同样周期性调用 `conversations.history` 与 `chat.postMessage`，并可能使用相同 scope 集合；单看方法名或 429 不能定性，应结合「仅单频道历史轮询 + 仅单用户前缀触发 + 线程内 `(i/n)` 分片回复 + 状态文件游标」组合特征，并与工作区已登记集成清单比对。`task.recv` 等自产日志可被攻击者伪造或关闭，只能作辅助证据。

## 清理与回滚

本卡默认 `--selftest` 与 `--mock` 不改系统；以下是真实隔离靶场测试后的清理与复验步骤，写卡时未执行。

- **准备与快照**：在一次性隔离虚拟机内测试并先打快照；只创建专用测试工作区与专用测试频道，记录 `<CHANNEL_ID>`、`<ALLOWED_USER_ID>` 与测试 App 名称；使用临时目录保存 `cskf.json`、`<STATE_FILE>` 与抓包，不触碰真实工作区与生产凭据。
- **吊销令牌与卸载应用**：测试结束后在 Slack App 管理页吊销/轮换 bot token，从测试工作区卸载测试 App；若曾授予 `chat:write.public`/`admin`/`channels:manage` 等非最小 scope，先撤销对应权限再卸载，并核对审计日志确认不再有新调用。
- **移除 bot 与清理频道**：将 bot 从 `<CHANNEL_ID>` 移出（`/remove` 或在频道成员管理移除），归档或删除仅用于测试的频道与测试消息；确认没有其它集成复用该 App。
- **删除本地临时物**：删除临时目录中的 `cskf.json`、`<STATE_FILE>` 及 `*.tmp.*`、`__pycache__`、mock 运行日志与抓包文件；`--mock` 的临时目录由 `tempfile.TemporaryDirectory` 自动清理，若中途异常终止需手工核对 `cskf-slack-mock-*` 残留并删除。删除临时保存的 `slack_poll_lab.py`（若只从卡复制到磁盘试用）。
- **环境变量与防火墙**：在当前会话与用户/系统级环境中移除 `CSKF_SLACK_BOT_TOKEN`、`CSKF_SLACK_API_BASE`、`CSKF_CHANNEL_ID`、`CSKF_ALLOWED_USER_ID`、`CSKF_TASK_PREFIX`、`CSKF_LAST_TS`、`CSKF_STATE_FILE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_LOCAL_PORT`；删除靶场主机为测试临时放行的到 Slack Web API 的 443 规则；若用自签测试 CA 或受控代理，移除对应信任与代理配置。
- **复验**：测试工作区审计日志不再出现该 App 的 `auth.test`/`conversations.history`/`chat.postMessage`；本机 `127.0.0.1:<LOCAL_PORT>` 无监听；临时目录、配置文件、状态文件与 `__pycache__` 已删除；恢复快照后系统与网络状态和测试前一致。

## 来源与许可

### 库内文件与约定

- 项目约定：[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-117）。
- 库内对照卡与导读：[TelegramBot轮询通道.md](TelegramBot轮询通道.md)、[Discord网关与Webhook通道.md](Discord网关与Webhook通道.md)、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[检测映射.md](../../C2流量与协议特征/检测映射.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Slack Web API `auth.test` | <https://api.slack.com/methods/auth.test> | 启动自检方法名、`Authorization: Bearer` 头、`ok`/`error`、`user_id`/`team_id`/`bot_id` 字段 |
| Slack Web API `conversations.history` | <https://api.slack.com/methods/conversations.history> | 表单参数 `channel`、`oldest`、`limit`、`inclusive`、`cursor`；`messages[]`、`has_more`、`response_metadata.next_cursor`；所需 `channels:history`/`groups:history` scope 与 `not_in_channel`/`missing_scope` 错误 |
| Slack Web API `chat.postMessage` | <https://api.slack.com/methods/chat.postMessage> | `channel`、`thread_ts`、`text` 参数、文本上限与 `chat:write` scope；`chat:write.public` 的额外含义 |
| Slack Web API 分页与限流说明 | <https://api.slack.com/docs/pagination>；<https://api.slack.com/apis/rate-limits> | `response_metadata.next_cursor` 翻页约定；429 与 `Retry-After`/`retry_after` 退避语义 |
| Slack 权限范围（Scopes） | <https://api.slack.com/scopes> | `channels:read`/`channels:history`/`groups:read`/`groups:history`/`chat:write`/`chat:write.public`/`admin`/`channels:manage` 的用途与最小权限取舍 |
| Slack 审计日志 API | <https://api.slack.com/admins/audit-logs> | 工作区审计日志可观测的方法调用、应用安装、令牌来源与权限变更类事件（企业版功能） |
| MITRE ATT&CK T1102.002 | <https://attack.mitre.org/techniques/T1102/002/> | Web Service: Bidirectional Communication，Command and Control |
| MITRE ATT&CK T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols，Command and Control |
| RFC 8259 / RFC 9110 / RFC 6585 | <https://www.rfc-editor.org/rfc/rfc8259>；<https://www.rfc-editor.org/rfc/rfc9110>；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法；HTTP 语义；429 Too Many Requests 与 `Retry-After` |

### 许可

本卡文字与 `slack_poll_lab.py` 示例为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。Slack、Slack Web API 与相关方法名称归 Slack Technologies, LLC 所有，本卡只作机制教学与检测说明，未复制 Slack SDK 源码；MITRE ATT&CK 技术编号与名称归 The MITRE Corporation 所有。示例中的 `127.0.0.1`、`8080`、`C0LAB000001`、`U0LABUSR001`、`lab-mock-bot-token-0001`、`1710000012.000100`、`T0LAB00001`、`U0LABBOT01`、`B0LABBOT01` 等均为回环或虚构测试值，不含真实域名、公网 IP、令牌、凭据与工作区信息。

取得日期：2026-12-23。
