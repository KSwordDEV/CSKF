# Telegram Bot API 轮询通道（getUpdates/sendMessage，令牌占位）（R-C2X-113）
语言/运行时：Python 3.11+（`requests` 用于 `--run` 与 `--mock` 的 HTTP 传输；`--selftest` 仅用标准库与内存桩） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；回环 mock 仅绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库（`http.server`、`urllib.parse`、`json`、`hashlib`、`pathlib`、`dataclasses` 等）；`requests` 2.32+ 且 <3（PyPI 包名 `requests`，Apache-2.0，安装 `python3 -m pip install "requests>=2.32,<3"`，离线 wheel 安装前核对 PyPI 公布的 SHA-256；`--selftest` 不导入 `requests`） ｜ 前提与权限：仅已授权隔离靶场；回环模式用自建 mock Bot API 与运行时生成的本地假令牌；真实 Bot API 验证仅限自有测试 Bot 与专用测试私聊/群（关闭 privacy mode 或用私聊测试，群内命令需符合 privacy mode 规则），出站 TCP/443 到获准的 Telegram Bot API；普通用户权限，对 `<STATE_FILE>` 所在目录有读写权限；全程只处理授权测试数据 ｜ 动作：启动 `getMe` 自检 → 循环 `GET <TELEGRAM_API_BASE>/bot<BOT_TOKEN>/getUpdates`（`timeout=<LONG_POLL_SEC>`、`offset=<NEXT_UPDATE_ID>`、`allowed_updates` 仅 `message` 与 `channel_post`）→ 只接受 `chat.id == <CHAT_ID>`、`from.id == <ALLOWED_USER_ID>`、文本以 `/<TASK_PREFIX>` 开头的消息，解析任务并落盘 → `POST <TELEGRAM_API_BASE>/bot<BOT_TOKEN>/sendMessage` 回传（`chat_id`、`text`、`reply_to_message_id`，超 4096 字符分片）→ 成功后持久化 `offset = update_id + 1`；空响应继续轮询，429 按 `retry_after` 退避并尊重 `ok=false` 的 `description`，409 经 `getWebhookInfo` 确认并按授权 `deleteWebhook` 移除测试 bot webhook 后再轮询；token 只在 URL 路径与内存，禁止日志记录完整 URL ｜ 占位符：`<TELEGRAM_API_BASE>`、`<BOT_TOKEN>`、`<CHAT_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>`、`<LONG_POLL_SEC>`、`<UPDATE_ID>`、`<STATE_FILE>`、`<CONFIG_FILE>`、`<LOCAL_PORT>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-113 的单文件 Python 实现，源文件保存为 `telegram_bot_poll.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码展示「以 Bot API 长轮询拉取消息 → 身份与前缀过滤 → 任务落盘 → 引用回复回传结果 → 持久化游标」的完整链路，并保留 429 限流退避、409 webhook 冲突、长连接复用和 URL 路径携带令牌等真实协议行为，便于在受控代理、出口日志和主机遥测中逐项核对观测特征。

边界与安全约束：

- **默认只触达本机回环。** `<TELEGRAM_API_BASE>` 默认 `http://127.0.0.1:8080`，代码与配置示例不写真实 API 域名、公网 IP、真实令牌或外部服务地址；明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost`，非回环地址强制 `https`（真实 Bot API 出站 TCP/443 由测试方在获准环境显式配置 `<TELEGRAM_API_BASE>`，本卡源码不写该域名常量）。`--mock` 强制把客户端基址指向本进程在 `127.0.0.1:<LOCAL_PORT>` 启动的自建 mock 服务，不访问外部网络。
- **令牌只在内存与 URL 路径。** `<BOT_TOKEN>` 不设命令行选项（避免进入进程命令行、Sysmon 1 与安全日志 4688），只从 `CSKF_BOT_TOKEN` 环境变量或未入库的 `bot_token` JSON 字段读取；`--mock` 在内存中派生仅本地有效的假令牌。HTTP 传输禁用自动重定向（`allow_redirects=False`），防止含 `/bot<TOKEN>/` 的请求路径被重定向到第三方主机；所有异常、`requests` 报错文本、`ok=false` 的 `description` 与 JSONL 日志都经过令牌替换与 `/bot…` 路径掩码，日志只写 `getUpdates` 等方法名而不写完整 URL。
- **不执行系统命令。** 程序收到授权任务后只做严格解析与原子落盘（写入 `<STATE_FILE>` 同级的 `<stem>-tasks/update-<UPDATE_ID>.json`），回执只生成固定 `ping` 文本或有长度上限（≤12000 字符）的 `echo` 文本，供教学验证分片与引用回复；不支持 shell、`subprocess`、`eval` 或任意命令执行。文件名只由整数 `update_id` 派生，杜绝路径穿越。
- **TLS 不降级。** 传输层固定证书校验（不提供 `verify=False` 或 `<INSECURE>` 开关）。自建 HTTPS mock 或受控 TLS 解密代理应把自签测试 CA 导入系统/会话信任库；客户端默认复用 `requests.Session` 的 TCP/TLS 连接池，受控代理或出口超时小于长轮询周期时可能出现每轮新建连接，属可观测的正常差异。
- **证据状态为 `文档核对`。** 本文按 Bot API 公开接口语义、D02 约定与 Python/`requests` 文档静态编写核对；编写过程未安装依赖、未运行 `--selftest` 或 `--mock`、未连接真实 Bot API，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线检查与预期结果。

本卡不采用自研 D03 信封或 D04 `/poll`、`/result` 接口：下行与上行都是 Telegram Bot API 自身的 Update/Message JSON 结构，但配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头与分段格式沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡：[云SaaS轮询.md](../channel/云SaaS轮询.md)（通用 SaaS 信箱轮询）、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)（HTTP 接触点对照）与 [控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **`getMe` 启动自检与 bot 身份确认。** 进入轮询前先 `GET <TELEGRAM_API_BASE>/bot<BOT_TOKEN>/getMe`，要求 HTTP 成功且 JSON 顶层 `ok == true`、`result.is_bot == true`，否则不进入 `getUpdates`。401 说明令牌无效或已吊销（退出 4 `E_AUTH`），404 常见于令牌路径写错或端点不存在（退出 1 `E_NOT_FOUND`），`is_bot=false` 说明响应不是预期的 bot 对象（退出 3 `E_VERIFY`）。自检同时确认了当前 `<BOT_TOKEN>` 对应的 bot 主体，后续 409 清理 webhook 只作用于这同一个客户端实例（同一基址、同一令牌），不跨 bot 操作。日志只记 `getMe ok is_bot=1`，不打印 bot `username`、令牌或完整 URL。
2. **令牌在 URL 路径而非请求头。** Telegram Bot API 的调用路径形如 `<TELEGRAM_API_BASE>/bot<BOT_TOKEN>/<method>`，令牌含冒号（`数字串:密钥串`），因此不能直接套用 D02 `<AUTH_TOKEN>` 的 `Bearer` 头字符集与位置规则。后果有两面：一方面网络边界抓包在 TLS 内看不到路径，令牌不随 SNI 明文暴露；另一方面一旦 TLS 终止（受控 TLS 代理、反向代理、Bot API 本地服务访问日志）或客户端抛出含 URL 的异常，路径里就是完整凭据。本卡显式把 URL 拼接限制在 `BotApiClient._call` 内，`requests` 异常只记录异常类名而不拼接 `str(exc)`（`requests` 的 `ConnectionError` 文本常含完整请求 URL）；`emit_log` 再做一层正则 `/bot[^/\s?]+ → /bot***` 兜底。
3. **`getUpdates` 三个参数与 HTTP 读取超时的关系。** 主循环固定发 `GET .../getUpdates`，查询参数为 `timeout=<LONG_POLL_SEC>`（默认 25 秒、范围 1–50，超过 50 在本地按 `E_ARG` 拒绝）、`offset=<NEXT_UPDATE_ID>` 与 `allowed_updates`。`allowed_updates` 以紧凑 JSON 数组字符串 `["message","channel_post"]` 传给查询参数，避免不同 HTTP 库把数组编码成重复键或逗号串而产生解析差异；它同时约束 Telegram 服务端只投递 `message` 与 `channel_post` 两类更新。客户端 HTTP 读取超时设为 `<LONG_POLL_SEC> + 15` 秒（连接超时 10 秒）：若读取超时等于或小于长轮询 `timeout`，客户端会在服务端正常挂起期间提前断开并重连，既制造异常重试，也在出口日志上形成密集的短连接而非约 25 秒一轮的长连接。
4. **空响应、`offset` 确认与服务端确认的区别。** `getUpdates` 返回 `{"ok":true,"result":[]}` 是正常空闲结果，不记错误、不推进 offset，继续下一轮长轮询。`offset` 的语义是「希望收到的第一个更新的 `update_id`」，所以成功处理一条更新后持久化 `offset = update_id + 1`（批量返回多条时按返回顺序逐条处理，每次取 `max(已持久化值, update_id + 1)`，升序场景即 `update_id + 1`）。Telegram 服务端只有在下一次收到更高 `offset` 的 `getUpdates` 时才把对应旧更新标记为已确认；本地 `<STATE_FILE>` 是客户端自己的持久游标。两者都要保存一致：本地游标写入成功才更新内存值，重启后从 `<STATE_FILE>` 读取 `next_offset` 再发给 `getUpdates`。`<STATE_FILE>` 存在但内容损坏时退出 3（`E_JSON`/`E_VERIFY`），绝不静默归零重放旧任务。
5. **身份过滤与 `channel_post` 的 `from` 陷阱。** 客户端即使通过 `allowed_updates` 限制了类型，仍在本地逐条复核三重条件：`chat.id == <CHAT_ID>`（整数精确相等，非字符串）、`from.id == <ALLOWED_USER_ID>` 且发送者 `is_bot` 不为 `True`、文本以 `/<TASK_PREFIX>` 开头。`channel_post` 虽然被列入 `allowed_updates`，但 Telegram 的频道广播消息可能没有个人发送者 `from`（或 `from` 不代表个人用户），这类消息会被 `from.id` 条件明确跳过——所以测试教学建议优先用专用私聊，`channel_post` 样本在回环 mock 中专门演示「有匹配 `from` 才收、无 `from` 必跳过」。群内 privacy mode 未关闭时 bot 收不到普通群消息，命令消息还可能带 `@BotUsername` 后缀；本卡允许 `/<TASK_PREFIX>@用户名 ...` 形式剥离提及后缀，但要求前缀后边界为空白、`@` 或结尾，避免 `<TASK_PREFIX>` 为 `cskf` 时把 `/cskf_extra` 误收为任务。
6. **过滤跳过、任务拒绝与真正失败的三类处理。** 「过滤跳过」（非目标 `chat.id`、非授权 `from.id`、非前缀、非文本、`is_bot` 发送者）和「任务格式拒绝」（JSON 非法、不支持的 `command`、超长 `text`）都不会无限卡住队列：前者计数并推进游标越过该 `update_id`；后者落盘 `status="rejected"` 任务记录并回一条简短 `REJECT` 消息，回传成功后同样推进 offset，以抵御「毒丸消息」阻塞后续任务。真正的瞬时失败（网络断开、客户端读取超时、HTTP 5xx）不推进当前失败项的 offset，外层按指数退避重试；连续 8 次仍失败退出 2。本地落盘 `PermissionError` 直接退出 4（`E_PERM`）且不推进 offset。
7. **落盘、回传与 offset 的先后次序及至少一次语义。** 单条授权更新的顺序固定为「构造任务记录并原子落盘 → 分片 `sendMessage` 回传全部成功 → 原子写入 `<STATE_FILE>` 新 offset」，每条更新独立提交游标。这样一批消息处理到中途网络断开时，已完成的更新游标已落盘，重试只会重取失败项及之后的更新；进程在回传前崩溃时任务记录已在磁盘、重启可凭落盘记录核对，而 offset 未推进使任务不会静默丢失。代价是 **at-least-once**：若 3 个分片已发出 2 个后网络中断，重启后该更新会重新处理并重新回传（已落盘文件名按 `update_id` 固定，覆盖写入内容确定），可能产生重复回复分片；`sendMessage` 没有幂等键，这是用重复换不丢的明确取舍。本地落盘采用同目录临时文件 + `flush`/`fsync` + `os.replace` 原子替换，POSIX 下临时文件权限设为 `0600`。
8. **`sendMessage` 参数、4096 字符分片与 `reply_to_message_id`。** 回传使用 `POST .../sendMessage`，JSON 请求体只含 `chat_id`、`text`、`reply_to_message_id` 三个字段：不传 `parse_mode`，避免 Markdown/HTML 实体解析报错或实体解析前后字符数不一致；`chat_id` 传整数 `<CHAT_ID>`；每一片的 `reply_to_message_id` 都指向原命令消息的 `message_id`，便于在测试会话里把多片结果关联回原任务。`split_message` 按不超过 4096 切分，同时检查 UTF-16 码元数也不超过 4096（emoji 等补充平面字符占 2 个 UTF-16 码元），不会把代理对拆到两片。Telegram 文档对 `text` 上限的表述是「entities 解析后 1–4096 字符」，纯文本无 entities 时不超过 4096 即可。版本提示：较新 Bot API 版本引入了 `reply_parameters`，`reply_to_message_id` 在部分新文档中标记为旧字段；本卡按任务契约使用 `reply_to_message_id`，自部署/本地 Bot API Server 若基于特定版本裁剪过字段，应按该版本文档核对兼容性。
9. **429 退避：`retry_after` 与 `ok=false` 的 `description`。** Telegram 限流既看 HTTP 状态码 429，也看 JSON 信封里的 `ok=false`、`error_code=429` 与 `parameters.retry_after`（秒），本卡自检专门覆盖 HTTP 200 但 `ok=false` 且 `error_code=429` 的样本。`BotApiClient` 对 HTTP 非 2xx 但响应体仍是 JSON 信封、或 HTTP 200 但 `ok=false` 的情况统一提取 `ok`、`error_code`、`description` 和 `retry_after`，不会因为只看 HTTP 码而漏掉 `ok=false` 的应用层错误。`retry_after` 缺失时回退读取 `Retry-After` 响应头，再缺省用 5 秒；退避时长取 `retry_after`（单次封顶 3600 秒安全上限）并用 ≤2 秒切片休眠以便 Ctrl+C 及时中断。日志 `WARN` 事件记录脱敏后的 `description`（例如 `Too Many Requests: retry after 1`），`err` 用 D02 短码 `E_RATE_LIMIT`（`rc=2`），偏移保持不变。`getUpdates` 的 429 重试不会丢更新；`sendMessage` 某一片遇到 429 只重试该分片（单片最多连续重试 10 次），避免已发出的前几片立即重发。
10. **409 webhook 冲突与「先确认再移除」。** 同一测试 bot 已设置 webhook（或另一个进程/webhook 接收端占用更新流）时，`getUpdates` 会返回 HTTP 409、`ok=false`、`description` 含 `Conflict: can't use getUpdates method while webhook is active...`。本卡收到 409 后先调用 `getWebhookInfo` 核实 `result.url` 是否非空：若 `url` 为空则只重试轮询；若非空，在 `--mock`（本地假 bot）或操作者显式传入 `--allow-delete-webhook` 的前提下，才调用 `POST .../deleteWebhook` 并固定发送 `{"drop_pending_updates": false}`——保留未确认更新，绝不顺带丢弃队列。未显式授权时抛退出 2（不删 webhook、不改 offset）；连续多次清理后仍 409（上限 5 次）退出 2，防止死循环。D02 短码表中的 `E_FRAG`/`E_TIMEOUT` 的 HTTP 409 分别限定于服务端分片与租约语义，本卡不挪用：409 webhook 冲突在客户端日志与退出码中归为 `rc=2` / 退出 2 的 `E_NET`（远端通道状态冲突导致暂不可用），`msg`/`err` 中明确写出 `HTTP 409 webhook conflict` 与脱敏 `description`。
11. **服务端/mock 访问日志同样不能泄漏 URL。** Python `http.server.BaseHTTPRequestHandler` 默认把完整请求行（含 `/bot<TOKEN>/getUpdates`）打印到 `stderr`，`getWebhookInfo` 返回的 `result.url` 也可能内嵌接收端密钥路径。本卡 mock 处理器覆写 `log_message` 为空实现，阻止默认请求行落盘；客户端与 mock 日志都不输出 webhook URL，只记录 `webhook_present=0/1` 这类布尔事实。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOCAL_PORT>`、`<LOG_LEVEL>` 直接沿用 D02 第 2 节定义；其余 7 个为本卡/交接清单指定的通道占位符，按 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（其中 `<BOT_TOKEN>` 作为 secret 不设默认值宏、不接受命令行注入；D02/D18 总表登记由维护者合并，本卡不修改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<TELEGRAM_API_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `telegram_api_base` | `CSKF_TELEGRAM_API_BASE` | `--telegram-api-base` | Bot API 基址，末尾不带 `/`；拼接后路径为 `<base>/bot<BOT_TOKEN>/<method>`；无 userinfo、查询串与 `#`；`http` 仅限 `127.0.0.1`/`::1`/`localhost`，其他主机强制 `https`；`--mock` 强制改为 `http://127.0.0.1:<LOCAL_PORT>` |
| `<BOT_TOKEN>`（本卡新增） | secret，无默认（JSON 示例留空） | `bot_token` | `CSKF_BOT_TOKEN` | **不提供** | 测试 bot 令牌，形如 `^\d{5,16}:[A-Za-z0-9_-]{20,64}$`；空字符串视为未设置；只进内存与 URL 路径 `/bot<token>/`，日志固定写 `***`；`--run` 必填，`--mock` 为空时内存派生假令牌 |
| `<CHAT_ID>`（本卡新增） | int64，示例 `1000000001`（合成值） | `chat_id` | `CSKF_CHAT_ID` | `--chat-id` | 只接受的会话 `chat.id`；允许负数群/频道 ID（非 0），正整数适合测试私聊；JSON 中必须是整数不能是字符串，bool 拒绝 |
| `<ALLOWED_USER_ID>`（本卡新增） | int64，示例 `1000000002`（合成值） | `allowed_user_id` | `CSKF_ALLOWED_USER_ID` | `--allowed-user-id` | 只接受的 `from.id`；正整数 `1`–`2^63-1`；字符串/浮点/bool 或 0 拒绝 |
| `<TASK_PREFIX>`（本卡新增） | string，默认 `cskf` | `task_prefix` | `CSKF_TASK_PREFIX` | `--task-prefix` | 命令前缀名（**不含**前导 `/`），正则 `^[A-Za-z0-9_]{1,32}$`；消息文本需以 `/<TASK_PREFIX>` 开头 |
| `<LONG_POLL_SEC>`（本卡新增） | uint32 秒，默认 `25` | `long_poll_sec` | `CSKF_LONG_POLL_SEC` | `--long-poll-sec` | `getUpdates` 的 `timeout` 秒数，范围 1–50（建议 25，不超过 50）；HTTP 读取超时为其值 + 15 秒 |
| `<STATE_FILE>`（本卡新增） | path，默认 `./state/telegram-offset.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `next_offset` 的 JSON 文件（≤1 MiB 读取校验），长度 ≤260、禁止 NUL 与 `..` 路径段；任务落盘目录自动取同级 `<stem>-tasks/` |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：自建 mock Bot API 在 `127.0.0.1` 的监听端口（1–65535，绑定冲突按 `E_PERM` 退出 4） |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口字段） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键与 `NaN/Infinity`；`--config` 或 `CSKF_CONFIG` 显式指定但不存在退出 1（`--selftest` 不读取磁盘配置文件） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于该级别的日志不输出；空轮询等高频事件为 `DEBUG` |

本卡自有命令行开关（不是 D02 占位符）：`--run`（向配置的 `<TELEGRAM_API_BASE>` 轮询）、`--mock`（回环自建 mock + 真实 HTTP 客户端实验，需 `requests`）、`--selftest`（纯标准库内存自检，不联网、不导入 `requests`、不读取或写入磁盘文件）；三种模式必须三选一，未指定时按 `E_ARG` 退出 1，防止误连远端。其余选项为 `--max-polls <N>`（`getUpdates` 请求轮次上限，含 409/429 重试轮次；默认 `--run` 为 0 表示持续轮询直到 Ctrl+C，`--mock` 默认 40 轮安全上限并由场景完成条件提前结束）、`--allow-delete-webhook`（仅对显式授权的测试 bot 允许在 409 时删除 webhook；`--mock` 对本地假 bot 自动开启）和 `--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值常量（对应 D02 默认宏层；`bot_token` 无默认层且空串视为未设置）」。错误归类：未知参数、缺值、数字 CLI 参数语法错、范围/枚举/URL/前缀格式越界、显式配置不存在、JSON 中必填格式非法均退出 1（`E_ARG`/`E_NOT_FOUND` 中的参数类归 `E_ARG`）；环境变量数字解析失败、JSON 字段类型不符、环境或配置中的数字不是十进制整数退出 3（`E_VERIFY`）；配置 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；配置读取 `PermissionError` 退出 4（`E_PERM`）。JSON 中未知字段忽略并在 `WARN` 记一次数量（不打印键名或字段值）。

隔离靶场 `cskf.json` 示例（合法 JSON；全部数值 ID 均为合成示意值，`bot_token` 留空）：

```json
{
  "telegram_api_base": "http://127.0.0.1:8080",
  "bot_token": "",
  "chat_id": 1000000001,
  "allowed_user_id": 1000000002,
  "task_prefix": "cskf",
  "long_poll_sec": 25,
  "state_file": "./state/telegram-offset.json",
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；运行时测试令牌经当前会话临时设置 `CSKF_BOT_TOKEN` 注入（`--mock` 无需真实令牌），配置文件权限仅当前用户可读写，用后删除，不提交入库。配置语法可用 `jq -e . cskf.json >/dev/null` 校验。
检测/噪声：读取本地配置不产生网络流量；若误把真实测试令牌写进 JSON 落盘，磁盘文件审计、备份或 EDR 文件内容扫描可能看到明文，这也是推荐环境变量优先的原因。

任务消息格式（发给测试私聊/群的文本）支持两种写法：

- 简写：`/cskf ping`（或只发 `/cskf` 也视为 `ping`），以及 `/cskf 你好，回环测试`（前缀后非 `{` 开头的普通文本按 `echo` 处理，`text` 为该文本）。
- JSON 对象：`/cskf {"tid":"0f1e2d3c4b5a6978","command":"echo","text":"..."}`。`command` 仅允许 `ping` 或 `echo`；`tid` 可省略，省略时由 `update_id` 的 SHA-256 前 16 位十六进制派生（恰好符合 D02 `task_id` 的 16 位小写十六进制格式）；`echo` 的 `text` 不超过 12000 字符，便于实测多片 `sendMessage`（例如 `"A"×6000 + "😀"×2500` 共 8500 字符、11000 个 UTF-16 码元，会按 4096 双上限拆成 3 片）。其他 `command` 一律回 `CSKF-LAB REJECT` 且不执行。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `tgbot`）、`event`、`session_id`（固定 `""`）、`task_id`（任务上下文为 16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。单条日志行序列化后控制在 4 KiB 内。主要事件：`config.load`、`config.loaded`、`api.call`（DEBUG）、`getme.ok`、`poll.batch`、`poll.empty`（DEBUG）、`poll.backoff`、`poll.rate_limited`、`poll.done`、`poll.stop`、`task.filtered`、`task.recv`、`task.rejected`、`result.sent`、`result.rate_limited`、`offset.saved`、`webhook.conflict`、`webhook.deleted`、`mock.done`、`selftest.ok`、`fatal`。以下为虚构时间戳与示意数值的成功/退避日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"tgbot","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock base=http://127.0.0.1:8080 chat_set=1 token_present=1 bot_token=*** long_poll_sec=25 allow_delete_webhook=1"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"tgbot","event":"getme.ok","session_id":"","task_id":"","rc":0,"msg":"getMe ok is_bot=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"WARN","component":"tgbot","event":"webhook.conflict","session_id":"","task_id":"","rc":2,"msg":"HTTP 409 webhook conflict; checking getWebhookInfo","err":"E_NET: HTTP 409: Conflict: can't use getUpdates method while webhook is active"}
{"ts":"2026-12-23T08:00:00.150Z","level":"WARN","component":"tgbot","event":"poll.rate_limited","session_id":"","task_id":"","rc":2,"msg":"getUpdates 429; sleep retry_after=1s description=Too Many Requests: retry after 1","err":"E_RATE_LIMIT: retry_after=1.0s"}
{"ts":"2026-12-23T08:00:01.400Z","level":"INFO","component":"tgbot","event":"task.recv","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task saved kind=message command=echo update_id=5006 chars=8500","bytes":8600}
{"ts":"2026-12-23T08:00:01.420Z","level":"INFO","component":"tgbot","event":"result.sent","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"sendMessage chunk ok part=2/3 reply_to_message_id=880006","bytes":4120,"duration_ms":4}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。上例 `chat_id`、消息 ID、字节数与耗时均为示意值，若自检/实验配置 `log_level=DEBUG` 还会看到 `poll.empty` 与 `api.call` 等详细事件。
检测/噪声：本卡 JSONL 是进程自产记录而非系统或 Telegram 侧遥测；任何一行都不含完整 URL、`/bot<token>/`、令牌原文、请求/响应消息正文或 `Authorization` 头。注意自产日志正常不代表外部链路未被记录——受控 TLS 代理、出口防火墙与 Telegram 服务端仍各自留有记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--mock` 跑完场景且 mock 不变量成立；`--run` 达到 `--max-polls` 正常结束或运行中收到 Ctrl+C（已持久化 offset 保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未三选运行模式或同时给出多个模式；未知参数或缺值；误传 `--bot-token`（提示改用 `CSKF_BOT_TOKEN`）；`chat_id`/`allowed_user_id`/`task_prefix`/`long_poll_sec`（超 1–50）/`local_port`/`log_level` 范围或格式非法；非回环 `http` 基址或 URL 含 userinfo/query；显式 `--config` 不存在；`--run` 未提供 `<BOT_TOKEN>` 或令牌格式不符；API 返回 404（`E_NOT_FOUND`，如 `getMe` 路径/令牌形态不存在） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | `getUpdates` 或任务回传网络异常/超时经连续 8 次指数退避（2、4、8…封顶 30 秒）仍失败退出（`E_NET`/`E_TIMEOUT`）；远端持续 5xx（`E_INTERNAL`）；连续 30 轮 `getUpdates` 429 退避未恢复（`E_RATE_LIMIT`）；`sendMessage` 单片连续 10 次 429 未恢复（`E_RATE_LIMIT`）；409 未获 `--allow-delete-webhook` 授权、清理后连续 5 次仍冲突或 `getWebhookInfo`/`deleteWebhook` 失败（`E_NET`/`E_INTERNAL` 等映射值）；未预期异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；环境变量整数解析失败、JSON 字段类型不符（`E_VERIFY`）；`<STATE_FILE>` 已存在但 JSON 损坏或 `next_offset` 非非负整数（`E_JSON`/`E_VERIFY`，不自动清零）；API 响应非 JSON 对象、`getMe` 的 `result.is_bot` 非 `true`、`deleteWebhook` 未返回 `true`、`sendMessage`/`getUpdates` 返回 `ok=false` 的其他 4xx（`E_VERIFY`）；`--run`/`--mock` 环境缺少 `requests` 包（`E_VERIFY`）；`--selftest` 断言失败或 `--mock` 不变量断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | API 返回 401 `Unauthorized`（令牌无效/吊销，`E_AUTH`）；API 返回 403（如 bot 被移出测试会话或禁止发言，`E_PERM`）；配置文件/`<STATE_FILE>`/任务记录读取或写入 `PermissionError`、`--mock` 回环端口绑定失败或占用（`E_PERM`） |

构建：`python3 -m py_compile telegram_bot_poll.py`（Python 3.11+；`py_compile` 仅用标准库即可检查全部 14 段拼合后的语法，不要求本机已装 `requests`；会在 `__pycache__/` 生成 `.pyc`，用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile telegram_bot_poll.py`）。

校验：`python3 telegram_bot_poll.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 `requests`、不打开套接字、不读写磁盘文件、不需要令牌；预期 `stdout` 输出 `self-check ok`、`stderr` 有 `selftest.ok` 且不含令牌原文、退出码 0；本卡未在编写环境运行，证据状态为 `文档核对`）。另可用回环实验观察真实 HTTP 栈：先执行 `python3 -m pip install "requests>=2.32,<3"`，再执行 `python3 telegram_bot_poll.py --mock --long-poll-sec 2 --log-level DEBUG`（仅连 `127.0.0.1`，运行后按「清理与回滚」删除生成的 state 与 tasks 目录）。

## 代码单元

源码按职责分为 14 段，文件名 `telegram_bot_poll.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/14 段」的 `#` 注释即可，作为普通 Python 注释保留也同样可运行）即得完整单文件程序；所有段边界都落在函数或类定义边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码、Bot API 参数边界、占位符默认值常量与 `CardError`/`ApiCallError` 两个异常类型。顶层刻意不导入 `requests`，保证 `--selftest` 在只装 Python 3.11+ 的离线机器上可运行。`CardError` 保存 D02 退出码（0–4）与 `E_*` 短码；`ApiCallError` 保存 Bot API 返回的 HTTP 状态、`error_code`、脱敏 `description` 与 `retry_after`，供轮询层区分 429、409 与其他错误。

以下为 `telegram_bot_poll.py` 第 1/14 段，内容从文件头到两个异常类结束。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# telegram_bot_poll.py 第 1/14 段：文件头、导入、常量与受控错误类型
"""Telegram Bot API getUpdates/sendMessage 轮询通道（R-C2X-113，仅隔离靶场教学）。

模式：
  --selftest  纯标准库内存自检，不导入 requests、不联网、不读写文件；
  --mock      在 127.0.0.1 启动自建 mock Bot API，用真实 requests HTTP 客户端跑通完整链路；
  --run       向配置的 <TELEGRAM_API_BASE> 轮询，令牌经 CSKF_BOT_TOKEN 环境变量注入。

安全边界：令牌只出现在内存与 URL 路径 /bot<token>/，不写日志、不进命令行参数；
任务只做解析、原子落盘与 ping/echo 教学回执，从不执行系统命令。
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

# D02 第 5.1 节退出码：0 成功、1 参数、2 网络/远端不可用、3 校验/解析、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# D02 日志组件短名（^[a-z0-9_-]+$）与级别阈值；默认 INFO=1。
COMPONENT = "tgbot"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_LEVEL_THRESHOLD = LEVEL_NUM["INFO"]

# Bot API 协议与卡片边界常量：allowed_updates 只请求 message 与 channel_post。
ALLOWED_UPDATES = ("message", "channel_post")
MSG_CHAR_LIMIT = 4096          # sendMessage text 上限（本卡同时约束 UTF-16 码元数 ≤4096）
ECHO_MAX_CHARS = 12000         # 教学 echo 最大输入字符数，限制单次最多产生少量回传分片
MAX_CONFIG_BYTES = 1024 * 1024 # D02 配置文件与状态文件读取上限 1 MiB
STATE_PATH_MAX = 260           # D02 path 长度上限
# <LONG_POLL_SEC> 建议 25、不超过 50；客户端 HTTP 读取超时额外加 15 秒网络裕量。
LONG_POLL_DEFAULT, LONG_POLL_MIN, LONG_POLL_MAX, READ_TIMEOUT_MARGIN = 25, 1, 50, 15
CONNECT_TIMEOUT_SEC = 10.0
# 429/退避/409 的安全上限：防止异常服务端让进程永久挂在单一状态。
MAX_429_PER_CHUNK = 10         # sendMessage 单个分片连续 429 最大重试次数
MAX_429_POLL_STREAK = 30       # getUpdates 连续 429 退避轮次上限
MAX_NET_FAILURES = 8           # 连续网络/远端 5xx 失败上限，达到后退出 2
MAX_CONFLICT_STREAK = 5        # 清理 webhook 后仍连续 409 的上限
MAX_RETRY_AFTER_SEC = 3600.0   # 单次 retry_after 安全封顶（正常限流只有数秒）

# 令牌与前缀格式：Telegram token 含冒号，不放进 D02 AUTH_TOKEN 的字符集假设里。
TOKEN_RE = re.compile(r"^\d{5,16}:[A-Za-z0-9_-]{20,64}$")
PREFIX_RE = re.compile(r"^[A-Za-z0-9_]{1,32}$")
TID_RE = re.compile(r"^[0-9a-f]{16}$")
MENTION_RE = re.compile(r"^@[A-Za-z0-9_]{1,64}")
# 兜底掩码：匹配 /bot 后直到斜杠、空白或 ? 的令牌段，替换为 /bot***。
BOT_PATH_RE = re.compile(r"/bot[^/\s?]+")
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# 第 4 层默认值（对应 D02 默认宏层）：全部只指向回环或合成示例，不含真实地址与凭据。
DEFAULT_TELEGRAM_API_BASE = "http://127.0.0.1:8080"
DEFAULT_CHAT_ID = 1000000001
DEFAULT_ALLOWED_USER_ID = 1000000002
DEFAULT_TASK_PREFIX = "cskf"
DEFAULT_STATE_FILE = "./state/telegram-offset.json"
DEFAULT_LOCAL_PORT = 8080
DEFAULT_CONFIG_FILE = "./cskf.json"


class CardError(Exception):
    """受控错误：携带 D02 退出码 code、短码 short 与已脱敏的单行 detail。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        # 先清洗控制字符与 /bot<token>/ 路径段，防止异常文本把令牌带进 main 的 fatal 日志。
        clean = BOT_PATH_RE.sub("/bot***", str(detail)).replace("\r", " ").replace("\n", " ")
        super().__init__(clean[:240])
        self.code = code if code in (0, 1, 2, 3, 4) else EXIT_NET
        self.short = short
        self.detail = clean[:240]


class ApiCallError(Exception):
    """Bot API 返回非成功信封（HTTP 错误或 ok=false）时抛出；description 已脱敏截断。"""

    def __init__(self, http_status: int, api_error_code: int, description: str,
                 retry_after: float, method_name: str) -> None:
        super().__init__(description)
        self.http_status = http_status          # 原始 HTTP 状态码（可能为 200 但 ok=false）
        self.api_error_code = api_error_code    # 响应 JSON 的 error_code，缺失时回退为 HTTP 状态
        self.description = description[:200]    # 已去掉令牌与换行的短说明
        self.retry_after = retry_after          # 429 建议等待秒数，缺失时为回退值
        self.method_name = method_name          # 只保存 getUpdates 等方法名，不保存 URL
```
条件：见卡头前提；本段仅用 Python 3.11+ 标准库，拼接后作为整个文件头部生效。
检测/噪声：纯常量与类型声明，不产生文件、进程或网络行为；`CardError` 的脱敏在异常构造时即生效，降低后续日志泄漏令牌的概率。

### 2. 脱敏、D02 JSON Lines 日志与 4096 字符分片

本段实现 `clean_text`（令牌字面值替换、`/bot…` 路径掩码与单行截断）、`emit_log`（D02 固定字段 JSONL 输出与级别过滤）、`sleep_slices`（可响应 Ctrl+C 的分片休眠）以及 `utf16_units`/`split_message`（同时满足字符数与 UTF-16 码元数不超过 4096 的无损分片）。`emit_log` 写日志失败不抛出异常，避免日志管道关闭反过来打断正在收尾的状态持久化。

以下为 `telegram_bot_poll.py` 第 2/14 段，紧接第 1 段。

```python
# telegram_bot_poll.py 第 2/14 段：脱敏、D02 JSON Lines 日志与 4096 字符分片

def clean_text(value: Any, secret: str = "", limit: int = 256) -> str:
    """脱敏并压成单行：替换令牌原文与 /bot… 路径段，去掉换行和控制字符，最后按字符数截断。

    输入为任意异常/描述文本与可选令牌原文；输出不含外层引号，供 msg 与 err 字段二次 JSON 编码。
    """
    text = "" if value is None else str(value)
    # 先替换长串（令牌本身），再做 /bot 路径模式替换，顺序不可颠倒以免先改坏匹配边界。
    if secret:
        text = text.replace(secret, "***")
    text = BOT_PATH_RE.sub("/bot***", text)
    # 将所有 C0 控制字符替换为空格，保证 msg 不含换行且符合 D02 单行要求。
    text = "".join(" " if ord(ch) < 0x20 else ch for ch in text)
    return text[:limit]


def emit_log(level: str, event: str, rc: int, msg: str, *, task_id: str = "",
             err: Optional[str] = None, bytes_count: Optional[int] = None,
             duration_ms: Optional[int] = None, stream: Any = None,
             secret: str = "") -> None:
    """按 D02 第 4 节写一行 JSON Lines 到 stderr（或指定测试流）；失败静默忽略，不影响退出码。"""
    # 低于当前 <LOG_LEVEL> 阈值的事件直接丢弃；未知识别级别按 INFO 处理以防漏过滤。
    threshold = LEVEL_NUM.get(level, 1)
    if threshold < LOG_LEVEL_THRESHOLD:
        return
    # ts 使用 UTC 毫秒并带 Z；session_id 本通道不建立会话故恒为空串。
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    obj: dict[str, Any] = {
        "ts": ts, "level": level if level in LEVEL_NUM else "INFO", "component": COMPONENT,
        "event": clean_text(event, secret, 64), "session_id": "",
        "task_id": task_id if TID_RE.fullmatch(task_id or "") else "", "rc": rc if rc in (0, 1, 2, 3, 4) else 0,
        "msg": clean_text(msg, secret, 256),
    }
    # 可选字段只在有值时出现；err 额外加 240 字符截断，保证整行远低于 4 KiB。
    if err is not None:
        obj["err"] = clean_text(err, secret, 240)
    if bytes_count is not None and bytes_count >= 0:
        obj["bytes"] = int(bytes_count)
    if duration_ms is not None and duration_ms >= 0:
        obj["duration_ms"] = int(duration_ms)
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    try:
        target = stream if stream is not None else sys.stderr
        target.write(line + "\n")
        target.flush()
    except Exception:
        # BrokenPipeError 或编码异常不掩盖主流程的返回码与状态文件。
        pass


def sleep_slices(sleep_fn: Callable[[float], None], seconds: float) -> None:
    """把退避等待切成不超过 2 秒的小段调用 sleep_fn；seconds ≤0 时直接返回，便于 Ctrl+C 中断。"""
    remaining = max(0.0, float(seconds))
    while remaining > 0.0:
        step = min(remaining, 2.0)
        sleep_fn(step)
        remaining -= step


def utf16_units(text: str) -> int:
    """返回 text 按 UTF-16 编码后的码元个数（BMP 字符为 1，emoji 等补充平面字符为 2）。"""
    return len(text.encode("utf-16-le")) // 2


def split_message(text: str, limit: int = MSG_CHAR_LIMIT) -> list[str]:
    """把 text 切成不超过 limit 个字符且不超过 limit 个 UTF-16 码元的片段，顺序拼接严格等于原文。

    采用逐码点贪心累积：从不截断多字节 UTF-8 字符或 UTF-16 代理对；空文本返回 [""] 由调用方替换。
    若调用方传入 limit < 1 属编程错误，抛 ValueError。
    """
    if limit < 1:
        raise ValueError("limit must be >= 1")
    chunks: list[str] = []
    buf: list[str] = []
    used_chars, used_units = 0, 0
    for ch in text:
        # 每个码点的 UTF-16 宽度只可能是 1 或 2；先用单字判断避免频繁编码整段缓冲区。
        w = 2 if ord(ch) > 0xFFFF else 1
        # 任一维度超限就先把当前缓冲落为一片，再把当前字符放进新片首字符。
        if buf and (used_chars + 1 > limit or used_units + w > limit):
            chunks.append("".join(buf))
            buf, used_chars, used_units = [], 0, 0
        buf.append(ch)
        used_chars += 1
        used_units += w
    # 收尾保留最后一片；原文为空时给出空片让纯函数满足 split/join 恒等性质。
    if buf or not chunks:
        chunks.append("".join(buf))
    return chunks
```
条件：见卡头前提；`stream` 参数供 `--selftest` 传入 `io.StringIO` 以捕获日志并断言无令牌泄漏，正常运行一律写 `sys.stderr`。
检测/噪声：`split_message` 为纯内存计算；日志文件若由调用方重定向创建，主机侧表现为 `python`/`python3` 进程打开并追加写目标日志文件（Windows 可对应 Sysmon 11 或对象访问审计，取决于审计策略）。

### 3. 命令行解析（手动解析，保证参数错误退出 1）

本段实现 `parse_args`：手动扫描 `argv` 而不直接用 `argparse` 默认行为，因为 `argparse` 遇到非法参数默认以退出码 2 结束，违反 D02「参数错误退出 1（`E_ARG`）」的约定。解析器显式拦截 `--bot-token` 并提示改用 `CSKF_BOT_TOKEN`；所有数值先记录原始字符串与来源，整数转换与范围校验放到 `build_config` 统一按来源分类。三种运行模式 `--run`、`--mock`、`--selftest` 必须恰好出现一个。

以下为 `telegram_bot_poll.py` 第 3/14 段。

```python
# telegram_bot_poll.py 第 3/14 段：命令行解析（手动解析，保证参数错误退出 1）

def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析命令行参数为字典；输入 argv（不含程序名），返回含 cli/env 覆盖值的模式与显式标记。

    失败分支：缺值、未知参数、--bot-token 或模式不互斥均抛 CardError(EXIT_ARG, E_ARG)；
    --help 只返回 help=True，不读取配置也不联网。
    """
    # opts 保存合并层用的原始 CLI 值；modes 统计三个互斥模式开关。
    opts: dict[str, Any] = {}
    modes: list[str] = []
    # 带一个值的选项映射到 build_config 使用的内部键名；注意这里没有 --bot-token。
    value_flags = {
        "--config": "config", "--telegram-api-base": "telegram_api_base",
        "--chat-id": "chat_id", "--allowed-user-id": "allowed_user_id",
        "--task-prefix": "task_prefix", "--long-poll-sec": "long_poll_sec",
        "--state-file": "state_file", "--local-port": "local_port",
        "--log-level": "log_level", "--max-polls": "max_polls",
    }
    i = 0
    while i < len(argv):
        arg = argv[i]
        # 帮助标志立即记录，后面参数照常做语法检查但不执行任何业务动作。
        if arg == "--help":
            opts["help"] = True
            i += 1
            continue
        # 令牌不接受命令行注入：进程列表、Sysmon 1 与 4688 都会记录命令行全文。
        if arg == "--bot-token":
            raise CardError(EXIT_ARG, "E_ARG", "--bot-token is forbidden; set CSKF_BOT_TOKEN instead")
        if arg in ("--run", "--mock", "--selftest"):
            modes.append(arg[2:])
            i += 1
            continue
        if arg == "--allow-delete-webhook":
            opts["allow_delete_webhook"] = True
            i += 1
            continue
        if arg in value_flags:
            # 缺下一个值或下一个值本身是已知选项时拒绝，避免把 --mock 当成路径字符串。
            if i + 1 >= len(argv) or argv[i + 1] in value_flags or argv[i + 1] in ("--run", "--mock", "--selftest"):
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            opts[value_flags[arg]] = argv[i + 1]
            i += 2
            continue
        # 任何未列出的位置参数或选项都视为参数错误。
        raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")

    # --help 允许单独使用；非 help 模式必须恰好选择一种运行方式，默认不隐式联网。
    if opts.get("help"):
        return opts
    if len(modes) != 1:
        raise CardError(EXIT_ARG, "E_ARG", "choose exactly one of --run, --mock or --selftest")
    opts["mode"] = modes[0]
    # 合并层标记：CLI 是否显式给了某项值已由键存在性表达。
    return opts
```
条件：见卡头前提；调用方传入 `sys.argv[1:]`；`--help` 与模式参数同给时只打印帮助后退出 0，不触发网络与文件操作。
检测/噪声：只读内存中的 `argv`；命令行参数本身会进入操作系统进程审计（如 Sysmon 1、安全日志 4688 的 `CommandLine`），因此禁止通过本程序命令行传令牌。

### 4. 严格 JSON 解析与配置四层合并、字段校验

本段实现 `parse_json_config_bytes`（拒绝 BOM、重复键、`NaN/Infinity`、非 UTF-8 与超 1 MiB）、`load_config_file`（D02 配置路径优先级与显式缺失退出 1）以及 `build_config`（按命令行 > `CSKF_*` 环境变量 > JSON > 默认值合并，并按来源区分类型错误 `E_VERIFY` 与范围错误 `E_ARG`）。环境变量与文件内容都通过参数传入 `build_config`，使自检无需修改真实进程环境。

以下为 `telegram_bot_poll.py` 第 4/14 段。

```python
# telegram_bot_poll.py 第 4/14 段：严格 JSON 解析与配置四层合并、字段校验

# 字段规范：(JSON 键, 环境变量名, 第 4 层默认值)；bot_token 默认值为 None 且不接受空串覆盖。
FIELD_SPECS: dict[str, tuple[str, str, Any]] = {
    "telegram_api_base": ("telegram_api_base", "CSKF_TELEGRAM_API_BASE", DEFAULT_TELEGRAM_API_BASE),
    "bot_token": ("bot_token", "CSKF_BOT_TOKEN", None),
    "chat_id": ("chat_id", "CSKF_CHAT_ID", DEFAULT_CHAT_ID),
    "allowed_user_id": ("allowed_user_id", "CSKF_ALLOWED_USER_ID", DEFAULT_ALLOWED_USER_ID),
    "task_prefix": ("task_prefix", "CSKF_TASK_PREFIX", DEFAULT_TASK_PREFIX),
    "long_poll_sec": ("long_poll_sec", "CSKF_LONG_POLL_SEC", LONG_POLL_DEFAULT),
    "state_file": ("state_file", "CSKF_STATE_FILE", DEFAULT_STATE_FILE),
    "local_port": ("local_port", "CSKF_LOCAL_PORT", DEFAULT_LOCAL_PORT),
    "log_level": ("log_level", "CSKF_LOG_LEVEL", "INFO"),
}


def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook：发现重复键立即抛 ValueError，避免后者静默覆盖前者。"""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate object key")
        out[key] = value
    return out


def _reject_constant(name: str) -> Any:
    """json.loads 的 parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"non-finite constant {name}")


def parse_json_config_bytes(raw: bytes) -> dict[str, Any]:
    """把原始字节解析为严格 JSON 对象；任何语法、编码、大小或重复键问题统一抛 E_JSON(3)。"""
    if len(raw) == 0 or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_JSON", "JSON file is empty or exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(3, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8", errors="strict")
        data = json.loads(text, object_pairs_hook=_no_duplicate_pairs, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        # 不回显原文片段，防止配置文件里的敏感值随错误信息进入日志。
        raise CardError(3, "E_JSON", "invalid UTF-8 JSON or duplicate keys") from None
    if not isinstance(data, dict):
        raise CardError(3, "E_JSON", "top-level JSON value must be an object")
    return data


def load_config_file(cli_config: Optional[str], env_config: Optional[str]) -> tuple[dict[str, Any], bool]:
    """按 --config > CSKF_CONFIG > ./cskf.json 读取配置，返回 (字典, 是否加载了文件)。"""
    # 空字符串环境变量按未设置处理；任一显式来源存在即标记 explicit=True。
    explicit = bool((cli_config and cli_config.strip()) or (env_config and env_config.strip()))
    chosen = cli_config if cli_config and cli_config.strip() else (
        env_config if env_config and env_config.strip() else DEFAULT_CONFIG_FILE)
    path = Path(chosen)
    if not path.exists():
        if explicit:
            raise CardError(1, "E_ARG", "explicit config file does not exist")
        emit_log("WARN", "config.load", 1, "default config missing; skipped", err="E_ARG: default missing")
        return {}, False
    try:
        raw = path.read_bytes()
    except PermissionError:
        raise CardError(4, "E_PERM", "config read permission denied") from None
    except OSError:
        raise CardError(1, "E_ARG", "explicit config path unreadable") from None
    return parse_json_config_bytes(raw), True


def _as_int(raw: Any, source: str, field_name: str) -> int:
    """按来源严格解析整数：JSON 字符串/浮点/bool 与 env 非数字串报 E_VERIFY(3)，CLI 非法报 E_ARG(1)。"""
    bad_code, bad_short = (EXIT_ARG, "E_ARG") if source == "cli" else (EXIT_VERIFY, "E_VERIFY")
    if isinstance(raw, bool):
        raise CardError(bad_code, bad_short, f"{field_name} must be an integer, not bool")
    if isinstance(raw, int):
        return raw
    # 命令行与环境变量天然是字符串故允许十进制文本；JSON 字段必须原生写整数。
    if source in ("cli", "env") and isinstance(raw, str) and re.fullmatch(r"[+-]?\d+", raw.strip()):
        return int(raw.strip(), 10)
    raise CardError(bad_code, bad_short, f"{field_name} decimal integer parse/type failed")


def _validate_base_url(raw: Any) -> str:
    """校验并规范化 <TELEGRAM_API_BASE>：去末尾斜杠，禁 userinfo/query/fragment，http 仅限回环。"""
    if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > 512:
        raise CardError(1, "E_ARG", "telegram_api_base must be a non-empty URL <=512 chars")
    value = raw.strip()
    if any(ch.isspace() for ch in value):
        raise CardError(1, "E_ARG", "telegram_api_base contains whitespace")
    try:
        parts = urllib.parse.urlsplit(value)
        _ = parts.port  # 触发非法端口（如 :99999）的 ValueError 提前暴露。
    except ValueError:
        raise CardError(1, "E_ARG", "telegram_api_base URL/port syntax invalid") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CardError(1, "E_ARG", "telegram_api_base requires http(s) scheme and host")
    if parts.username is not None or parts.password is not None:
        raise CardError(1, "E_ARG", "telegram_api_base userinfo is forbidden")
    if parts.query or parts.fragment:
        raise CardError(1, "E_ARG", "telegram_api_base must not contain query or fragment")
    host = parts.hostname.lower()
    if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
        raise CardError(1, "E_ARG", "plaintext http is allowed only for loopback mock endpoints")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def build_config(cli: dict[str, Any], file_cfg: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    """合并并校验四层配置；输出可直接驱动轮询器的 cfg 字典。

    空字符串对 bot_token 视为未设置；其他字符串字段空值在后续格式校验中报 E_ARG。
    """
    # 未知 JSON 字段只统计数量记一次 WARN，不输出键名或字段值（D02 3.1）。
    known_json = {spec[0] for spec in FIELD_SPECS.values()}
    unknown = sum(1 for k in file_cfg if k not in known_json)
    if unknown:
        emit_log("WARN", "config.load", 0, f"ignored unknown json fields count={unknown}")

    def pick(key: str) -> tuple[Any, str]:
        """按 CLI > env > JSON > 默认值取出某字段原始值与来源标签（内部辅助）。"""
        json_key, env_key, default_val = FIELD_SPECS[key]
        if key in cli:
            return cli[key], "cli"
        if env.get(env_key):
            return env[env_key], "env"
        if json_key in file_cfg and not (key == "bot_token" and file_cfg[json_key] == ""):
            return file_cfg[json_key], "json"
        return default_val, "default"

    cfg: dict[str, Any] = {}
    # 基址、令牌与四个整数项按来源解析；整数解析错误按来源区分 E_ARG 与 E_VERIFY。
    cfg["telegram_api_base"] = _validate_base_url(pick("telegram_api_base")[0])
    token_raw, _ = pick("bot_token")
    if token_raw is not None and not isinstance(token_raw, str):
        raise CardError(3, "E_VERIFY", "bot_token must be a string")
    cfg["bot_token"] = (token_raw or "").strip()
    cfg["chat_id"] = _as_int(pick("chat_id")[0], pick("chat_id")[1], "chat_id")
    cfg["allowed_user_id"] = _as_int(pick("allowed_user_id")[0], pick("allowed_user_id")[1], "allowed_user_id")
    cfg["long_poll_sec"] = _as_int(pick("long_poll_sec")[0], pick("long_poll_sec")[1], "long_poll_sec")
    cfg["local_port"] = _as_int(pick("local_port")[0], pick("local_port")[1], "local_port")
    cfg["task_prefix"] = pick("task_prefix")[0]
    cfg["state_file"] = pick("state_file")[0]
    cfg["log_level"] = pick("log_level")[0]

    # 范围与格式统一归 E_ARG(1)：布尔值先排除，避免 Python 中 True==1 通过范围比较。
    if not (1 <= abs(cfg["chat_id"]) < 2**63):
        raise CardError(1, "E_ARG", "chat_id must be a non-zero int64")
    if not (1 <= cfg["allowed_user_id"] < 2**63):
        raise CardError(1, "E_ARG", "allowed_user_id must be a positive int64")
    if not LONG_POLL_MIN <= cfg["long_poll_sec"] <= LONG_POLL_MAX:
        raise CardError(1, "E_ARG", "long_poll_sec must be an integer in 1..50")
    if not 1 <= cfg["local_port"] <= 65535:
        raise CardError(1, "E_ARG", "local_port must be an integer in 1..65535")
    if not isinstance(cfg["task_prefix"], str) or not PREFIX_RE.fullmatch(cfg["task_prefix"]):
        raise CardError(1, "E_ARG", "task_prefix must match ^[A-Za-z0-9_]{1,32}$ without leading slash")
    if not isinstance(cfg["log_level"], str) or cfg["log_level"] not in LEVEL_NUM:
        raise CardError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")

    # state_file 路径长度与 .. 越界检查；相对路径基于当前工作目录。
    if (not isinstance(cfg["state_file"], str) or not cfg["state_file"] or "\x00" in cfg["state_file"]
            or len(cfg["state_file"]) > STATE_PATH_MAX or ".." in Path(cfg["state_file"]).parts):
        raise CardError(1, "E_ARG", "state_file must be a safe relative/absolute path <=260 chars")

    max_polls = _as_int(cli.get("max_polls", 0), "cli", "max_polls")
    if max_polls < 0:
        raise CardError(1, "E_ARG", "max_polls must be >= 0")
    cfg["max_polls"] = max_polls
    cfg["allow_delete_webhook"] = bool(cli.get("allow_delete_webhook", False))
    cfg["mode"] = cli.get("mode", "run")

    # --run 强制要求非空且形态合法的令牌；--mock/--selftest 允许空令牌由模式代码生成假值。
    if cfg["mode"] == "run" and (not cfg["bot_token"] or not TOKEN_RE.fullmatch(cfg["bot_token"])):
        raise CardError(1, "E_ARG", "bot_token required in valid format via CSKF_BOT_TOKEN for --run")
    if cfg["bot_token"] and not TOKEN_RE.fullmatch(cfg["bot_token"]):
        raise CardError(1, "E_ARG", "bot_token format must be digits:20-64 url-safe chars")
    return cfg
```
条件：见卡头前提；`pick` 对同一字段多次调用读取的是同一不可变映射，无副作用；`build_config` 在 `--selftest` 中被直接传入合成字典测试。
检测/噪声：本段只读写内存配置字典；仅 `load_config_file` 对显式路径执行 `Path.exists`/`read_bytes`（只读文件访问，不修改内容）。配置文件若含令牌，磁盘明文可被文件审计看到，故示例 `bot_token` 留空。

### 5. 原子写盘与 `OffsetStore`、`TaskSink`

本段实现原子 JSON 落盘与两种存储抽象：`OffsetStore` 持久化 `next_offset`，`TaskSink` 把解析后的任务记录写入 `<STATE_FILE>` 同级 `<stem>-tasks/` 目录。两者在构造参数传 `None` 时退化为纯内存模式，供 `--selftest` 验证完整流程而不触碰磁盘；正式 `--run` 与 `--mock` 均传入真实路径。

以下为 `telegram_bot_poll.py` 第 5/14 段。

```python
# telegram_bot_poll.py 第 5/14 段：原子写盘与 OffsetStore、TaskSink

def atomic_write_json(path: Path, obj: Mapping[str, Any]) -> None:
    """同目录写临时文件 → flush/fsync → os.replace 原子替换；POSIX 下权限 0600。

    PermissionError 归 E_PERM(4)，其他 I/O 失败归 E_INTERNAL(2)；失败时尽力清理临时文件。
    """
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        # 父目录按需创建；权限不足由下面的 PermissionError 分支统一归类。
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        with open(tmp, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            # Windows 不支持 POSIX 权限位时静默忽略；POSIX 下阻止同机其他用户读任务/游标。
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise CardError(EXIT_PERM, "E_PERM", "state/task write permission denied") from None
    except OSError:
        # 清理临时文件也包在保护里，避免二次异常覆盖原始归类。
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise CardError(EXIT_NET, "E_INTERNAL", "state/task atomic write failed") from None


class OffsetStore:
    """<STATE_FILE> 游标读写：path 为 None 时仅保存在内存；损坏文件拒绝静默归零。"""

    def __init__(self, path: Optional[Path]) -> None:
        self.path = path
        self.memory_next = 0

    def load(self) -> int:
        """读取已持久化的 next_offset；文件不存在返回 0，存在则必须是非负整数 next_offset。"""
        if self.path is None:
            return self.memory_next
        if not self.path.exists():
            return 0
        try:
            raw = self.path.read_bytes()
        except PermissionError:
            raise CardError(EXIT_PERM, "E_PERM", "state_file read permission denied") from None
        except OSError:
            raise CardError(EXIT_NET, "E_INTERNAL", "state_file read failed") from None
        # 复用严格 JSON 解析（含 1 MiB 上限、BOM 与重复键检查）。
        data = parse_json_config_bytes(raw)
        value = data.get("next_offset")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CardError(3, "E_VERIFY", "state_file next_offset must be a non-negative integer")
        return value

    def save(self, next_offset: int) -> None:
        """持久化新游标；只有磁盘写入成功后才更新内存中的 memory_next 镜像。"""
        if next_offset < 0:
            raise CardError(1, "E_ARG", "next_offset must be >= 0")
        if self.path is not None:
            atomic_write_json(self.path, {"next_offset": int(next_offset)})
        self.memory_next = int(next_offset)


class TaskSink:
    """任务记录落盘：文件名只由整数 update_id 生成，用户文本不参与路径构造。"""

    def __init__(self, directory: Optional[Path]) -> None:
        self.directory = directory
        self.records: list[dict[str, Any]] = []  # 内存模式保存全部记录，供 --selftest 断言

    def write(self, record: Mapping[str, Any]) -> str:
        """原子写入 update-<12位update_id>.json 或追加到内存列表，返回短标签（不含绝对路径）。"""
        label = f"update-{int(record['update_id']):012d}.json"
        if self.directory is None:
            self.records.append(dict(record))
            return label
        atomic_write_json(self.directory / label, record)
        return label


def task_dir_for(state_file: str) -> Path:
    """由 <STATE_FILE> 推导任务目录：<父目录>/<主文件名>-tasks/，避免新增配置占位符。"""
    p = Path(state_file)
    return p.parent / f"{p.stem or 'state'}-tasks"
```
条件：见卡头前提；写入目录须允许当前用户创建子目录与原子替换文件；若对同一 `<STATE_FILE>` 启动两个进程并发轮询，原子替换只能保证单文件不撕裂，不能保证两个进程游标互不覆盖——因此同一 bot 应只运行一个消费者。
检测/噪声：产生本地文件创建/重命名与写入字节（Windows Sysmon 11 FileCreate、ETW FileIO，或 Linux auditd `openat`/`rename` 监控）；文件内容不含令牌，只含 `next_offset` 或任务元数据与授权测试文本。

### 6. HTTP 传输层 `RequestsTransport` 与 `BotApiClient`

本段把网络 IO 与 Bot API 语义分开：`RequestsTransport` 是唯一真正打开套接字的类，延迟导入 `requests`、复用 `Session`、禁用重定向并强制校验 TLS 证书；`BotApiClient` 负责拼 `/bot<token>/<method>` 路径、组织 `getUpdates`/`sendMessage`/`getMe`/`getWebhookInfo`/`deleteWebhook` 参数，并统一解析 `ok=false` 与限流字段。`ScriptedTransport`（第 13 段）实现相同 `request` 接口供离线自检替换网络层。

以下为 `telegram_bot_poll.py` 第 6/14 段。

```python
# telegram_bot_poll.py 第 6/14 段：HTTP 传输层 RequestsTransport 与 BotApiClient

MAX_API_BODY_BYTES = 16 * 1024 * 1024  # 单次 API 响应体读取上限 16 MiB，防止异常对端撑爆内存


@dataclass
class HttpResponse:
    """与传输实现无关的 HTTP 响应：状态码、原始字节、小写键响应头与耗时毫秒。"""
    status: int
    body: bytes
    headers: dict[str, str]
    elapsed_ms: int


class RequestsTransport:
    """基于 requests.Session 的真实 HTTP 传输；只在 --run/--mock 实例化时导入 requests。"""

    def __init__(self) -> None:
        try:
            import requests  # 局部导入：--selftest 与 py_compile 不需要本机安装 requests。
        except ImportError:
            raise CardError(3, "E_VERIFY", "requests>=2.32,<3 required for --run/--mock") from None
        self._req = requests
        self.session = requests.Session()
        # 明确实验 UA 便于授权方在出口日志中识别测试流量；证书校验默认开启且固定 verify=True。
        self.session.headers.update({"User-Agent": "cskf-telegram-lab/1.0", "Accept": "application/json"})
        self.session.verify = True
        # trust_env 保持默认 True：受控 TLS 代理环境可通过 HTTPS_PROXY 路由测试流量。

    def request(self, method: str, url: str, *, params: Optional[dict[str, Any]] = None,
                json_body: Optional[dict[str, Any]] = None,
                timeout: tuple[float, float] = (CONNECT_TIMEOUT_SEC, 40.0)) -> HttpResponse:
        """发一次 HTTP 请求并返回 HttpResponse；禁重定向，网络异常只保留异常类名不带 URL。"""
        try:
            resp = self.session.request(
                method, url, params=params, json=json_body, timeout=timeout,
                allow_redirects=False, verify=True)
        except self._req.exceptions.Timeout as exc:
            # requests 的超时/连接异常字符串常包含完整 /bot<token>/ URL，严禁把 str(exc) 写进日志。
            raise CardError(2, "E_TIMEOUT", f"http timeout ({type(exc).__name__})") from None
        except self._req.exceptions.RequestException as exc:
            raise CardError(2, "E_NET", f"http transport error ({type(exc).__name__})") from None
        content = resp.content
        if len(content) > MAX_API_BODY_BYTES:
            raise CardError(3, "E_VERIFY", "API response body exceeds 16 MiB cap")
        headers = {str(k).lower(): str(v) for k, v in resp.headers.items()}
        # 优先用响应自带耗时；自定义适配器没有 elapsed 时记 0，不额外估算误导分析。
        elapsed_ms = int(resp.elapsed.total_seconds() * 1000) if getattr(resp, "elapsed", None) else 0
        return HttpResponse(int(resp.status_code), content, headers, elapsed_ms)

    def close(self) -> None:
        """关闭连接池中的 TCP 套接字；重复调用安全。"""
        self.session.close()


class BotApiClient:
    """Telegram Bot API 方法封装；令牌只保存在私有属性与 _call 拼接的局部 URL 变量中。"""

    def __init__(self, base_url: str, token: str, transport: Any, long_poll_sec: int) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self.transport = transport
        self.long_poll_sec = long_poll_sec

    def _call(self, method_name: str, http_method: str, *, params: Optional[dict[str, Any]] = None,
              payload: Optional[dict[str, Any]] = None, read_timeout: float = 30.0) -> Any:
        """调用一个 Bot API 方法：成功返回 result 字段，失败抛 ApiCallError 或网络类 CardError。"""
        # 令牌唯一进入 URL 的位置：/bot<TOKEN>/<method_name>，查询参数与 JSON 体都不放令牌。
        url = f"{self._base_url}/bot{self._token}/{method_name}"
        timeout = (CONNECT_TIMEOUT_SEC, read_timeout)
        try:
            resp = self.transport.request(http_method, url, params=params, json_body=payload, timeout=timeout)
        except CardError as exc:
            # 重新带上方法名方便定位，detail 已由 CardError 脱敏，不含 URL。
            raise CardError(exc.code, exc.short, f"{method_name}: {exc.detail}") from None

        # 先尝试把响应体解析为 JSON 对象；解析失败不抛原文，只在后续按 HTTP 状态归类。
        doc: Optional[dict[str, Any]] = None
        try:
            candidate = json.loads(resp.body.decode("utf-8", errors="strict"))
            if isinstance(candidate, dict):
                doc = candidate
        except (UnicodeDecodeError, ValueError):
            doc = None

        # 必须同时满足 HTTP 2xx 与 JSON ok is True 才算成功；HTTP 200 + ok:false 也走失败分支。
        if 200 <= resp.status < 300 and doc is not None and doc.get("ok") is True:
            emit_log("DEBUG", "api.call", 0, f"{method_name} ok status={resp.status}",
                     bytes_count=len(resp.body), duration_ms=resp.elapsed_ms, secret=self._token)
            return doc.get("result")

        # 错误信封字段提取：error_code 与 parameters.retry_after 仅在类型正确且非 bool 时采用。
        code_raw = doc.get("error_code") if doc is not None else None
        err_code = code_raw if isinstance(code_raw, int) and not isinstance(code_raw, bool) else resp.status
        desc_raw = doc.get("description") if doc is not None else None
        desc = desc_raw if isinstance(desc_raw, str) else f"HTTP {resp.status} non-JSON error response"
        desc = clean_text(desc, self._token, 160)

        retry_after = 5.0  # 回退默认值；优先级 parameters.retry_after > Retry-After 头 > 5 秒。
        extra = doc.get("parameters") if doc is not None else None
        ra_raw = extra.get("retry_after") if isinstance(extra, dict) else None
        if isinstance(ra_raw, (int, float)) and not isinstance(ra_raw, bool) and ra_raw >= 0:
            retry_after = float(ra_raw)
        else:
            header_ra = resp.headers.get("retry-after")
            try:
                if header_ra is not None and float(header_ra) >= 0:
                    retry_after = float(header_ra)
            except ValueError:
                pass
        raise ApiCallError(resp.status, err_code, desc, retry_after, method_name)

    def get_me(self) -> Any:
        """GET /bot<token>/getMe，启动自检当前令牌对应的 bot 身份。"""
        return self._call("getMe", "GET")

    def get_updates(self, offset: int, long_poll_sec: int) -> Any:
        """GET .../getUpdates：timeout、offset 与 JSON 数组形式的 allowed_updates；读超时加长轮询裕量。"""
        query = {
            "timeout": int(long_poll_sec),
            "offset": int(offset),
            "allowed_updates": json.dumps(list(ALLOWED_UPDATES), separators=(",", ":")),
        }
        return self._call("getUpdates", "GET", params=query,
                          read_timeout=float(long_poll_sec) + READ_TIMEOUT_MARGIN)

    def send_message(self, chat_id: int, text: str, reply_to_message_id: int) -> Any:
        """POST .../sendMessage：JSON 体含 chat_id、text、reply_to_message_id，不传 parse_mode。"""
        body = {"chat_id": int(chat_id), "text": text, "reply_to_message_id": int(reply_to_message_id)}
        return self._call("sendMessage", "POST", payload=body, read_timeout=30.0)

    def get_webhook_info(self) -> Any:
        """GET .../getWebhookInfo：409 冲突后核实当前 webhook url 是否非空。"""
        return self._call("getWebhookInfo", "GET")

    def delete_webhook(self) -> Any:
        """POST .../deleteWebhook：固定 drop_pending_updates=False，防止误删未确认更新。"""
        return self._call("deleteWebhook", "POST", payload={"drop_pending_updates": False})


def map_api_error(exc: ApiCallError, context: str) -> CardError:
    """把非 429/409 的 ApiCallError 映射为 D02 CardError（HTTP 列约束服务端，这里只取短码归类）。"""
    prefix = f"{context} HTTP={exc.http_status} code={exc.api_error_code} {exc.description}"
    if exc.api_error_code == 401 or exc.http_status == 401:
        return CardError(EXIT_PERM, "E_AUTH", prefix)
    if exc.api_error_code == 403 or exc.http_status == 403:
        return CardError(EXIT_PERM, "E_PERM", prefix)
    if exc.http_status == 404 or exc.api_error_code == 404:
        return CardError(1, "E_NOT_FOUND", prefix)
    if exc.http_status >= 500 or exc.api_error_code >= 500:
        return CardError(EXIT_NET, "E_INTERNAL", prefix)
    if exc.http_status == 429 or exc.api_error_code == 429:
        return CardError(EXIT_NET, "E_RATE_LIMIT", prefix)
    return CardError(EXIT_VERIFY, "E_VERIFY", prefix)
```
条件：见卡头前提；`--run` 与 `--mock` 需要 `requests>=2.32,<3`；`--selftest` 用同签名假传输对象替换，绝不调用 `RequestsTransport`。
检测/噪声：`requests.Session` 默认复用 TLS 连接（keep-alive），`User-Agent: cskf-telegram-lab/1.0` 为测试标识；`getUpdates` 单连接最长挂起约 `timeout` 秒，`sendMessage` 通常立即返回；若经过 `HTTPS_PROXY` 指定的受控 TLS 代理，代理解密后可见 `/bot…/getUpdates` 与 `/bot…/sendMessage` 路径（代理日志应同样对 `/bot` 后段脱敏）。

### 7. 更新过滤、任务解析与回执构造

本段实现纯函数 `filter_update`、`derive_task_id`、`parse_task_body` 与 `make_task_and_reply`，输入为 JSON 字典，输出过滤结论、任务记录和待回传文本，不做网络或磁盘 IO。过滤顺序固定为更新 ID 合法 → `message`/`channel_post` → `chat.id` → `from.id`（且非 bot 发送者）→ 文本以 `/<TASK_PREFIX>` 开头 → 前缀边界与可选 `@提及` 后缀检查；`message_id` 必须是整数以保证 `reply_to_message_id` 合法。

以下为 `telegram_bot_poll.py` 第 7/14 段。

```python
# telegram_bot_poll.py 第 7/14 段：更新过滤、任务解析与回执构造

def _int_field(value: Any) -> Optional[int]:
    """辅助：仅接受 Python int 且排除 bool（JSON true 在 Python 中 isinstance 为 int）。"""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def filter_update(upd: Any, chat_id: int, allowed_user_id: int,
                  task_prefix: str) -> tuple[Optional[dict[str, Any]], str]:
    """按 chat.id、from.id 与前缀过滤一条 Update；通过时返回上下文 dict，否则返回原因短码字符串。"""
    if not isinstance(upd, dict):
        return None, "update_not_object"
    uid = _int_field(upd.get("update_id"))
    if uid is None or uid < 0:
        return None, "invalid_update_id"
    # allowed_updates 请求服务端只给这两类，这里仍做客户端二次类型白名单。
    if isinstance(upd.get("message"), dict):
        msg, kind = upd["message"], "message"
    elif isinstance(upd.get("channel_post"), dict):
        msg, kind = upd["channel_post"], "channel_post"
    else:
        return None, "unsupported_update_type"

    # chat.id 整数精确相等；字符串 ID 不会匹配整数配置。
    chat = msg.get("chat")
    cid = _int_field(chat.get("id")) if isinstance(chat, dict) else None
    if cid is None or cid != chat_id:
        return None, "chat_mismatch"
    # from.id 精确相等且拒绝 bot 自己/其他 bot 发言；匿名频道消息缺 from 在此被跳过。
    sender = msg.get("from")
    sid = _int_field(sender.get("id")) if isinstance(sender, dict) else None
    if sid is None or sid != allowed_user_id:
        return None, "from_mismatch"
    if sender.get("is_bot") is True:
        return None, "bot_sender"

    # 文本必须以 /<TASK_PREFIX> 开头，并要求前缀后是空白、@ 提及或字符串结尾。
    text = msg.get("text")
    marker = "/" + task_prefix
    if not isinstance(text, str) or not text.startswith(marker):
        return None, "prefix_mismatch_or_nontext"
    rest = text[len(marker):]
    if rest and rest[0] not in " \t\r\n@":
        return None, "prefix_boundary_mismatch"
    # 群聊命令常写成 /cskf@BotName 参数；仅剥离合规的 @字母数字下划线 提及段。
    if rest.startswith("@"):
        m = MENTION_RE.match(rest)
        if not m:
            return None, "bad_mention_suffix"
        tail = rest[m.end():]
        if tail and tail[0] not in " \t\r\n":
            return None, "bad_mention_boundary"
        rest = tail

    mid = _int_field(msg.get("message_id"))
    if mid is None:
        return None, "invalid_message_id"
    return {"update_id": uid, "kind": kind, "message_id": mid, "body": rest.strip()}, ""


def derive_task_id(update_id: int) -> str:
    """由 update_id 确定性派生 16 位小写十六进制 task_id（符合 D02 task_id 字段格式）。"""
    return hashlib.sha256(f"cskf-tg-update-{update_id}".encode("ascii")).hexdigest()[:16]


def parse_task_body(body: str, update_id: int) -> tuple[dict[str, Any], Optional[str], str]:
    """解析前缀后的任务正文：空正文/纯文本/JSON 三种形态；只接受 ping 与 echo，不执行命令。

    返回 (任务字段 dict, 拒绝原因或 None, 16 位 task_id)。解析失败时 task_id 仍可用于回执与落盘关联。
    """
    task_id = derive_task_id(update_id)
    stripped = body.strip()
    if not stripped:
        return {"command": "ping", "text": ""}, None, task_id
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped, object_pairs_hook=_no_duplicate_pairs, parse_constant=_reject_constant)
        except ValueError:
            return {}, "invalid_task_json", task_id
        if not isinstance(obj, dict):
            return {}, "task_json_not_object", task_id
        # 可选 tid 必须严格 16 位小写十六进制；非法 tid 拒绝而不静默替换，便于测试者发现笔误。
        if "tid" in obj:
            tid_val = obj["tid"]
            if not isinstance(tid_val, str) or not TID_RE.fullmatch(tid_val):
                return {}, "invalid_tid", task_id
            task_id = tid_val
        cmd = obj.get("command")
        if not isinstance(cmd, str) or not cmd:
            return {}, "missing_command", task_id
        if cmd not in ("ping", "echo"):
            return {}, "unsupported_command", task_id
        echo_text = obj.get("text", "")
        if not isinstance(echo_text, str):
            return {}, "echo_text_type_mismatch", task_id
        if len(echo_text) > ECHO_MAX_CHARS:
            return {}, "echo_text_too_long", task_id
        return {"command": cmd, "text": echo_text}, None, task_id

    # 非 JSON 的普通文本按 echo 处理，方便在测试私聊中直接输入 /cskf 文本 观察回传。
    if len(stripped) > ECHO_MAX_CHARS:
        return {}, "echo_text_too_long", task_id
    return {"command": "echo", "text": stripped}, None, task_id


def make_task_and_reply(info: Mapping[str, Any], task_obj: Mapping[str, Any],
                        task_err: Optional[str], task_id: str) -> tuple[dict[str, Any], str]:
    """组装落盘任务记录与回执文本；返回 (记录 dict, 回执文本)。

    记录保存摘要哈希与授权测试 echo_text（本地持久化所需），不保存完整原始 Update 或无关用户信息。
    """
    base = {
        "update_id": info["update_id"], "kind": info["kind"], "message_id": info["message_id"],
        "task_id": task_id,
    }
    if task_err is not None:
        base.update({"status": "rejected", "reason": task_err})
        reply = f"CSKF-LAB REJECT update={info['update_id']} reason={task_err}"
        return base, reply
    command = str(task_obj["command"])
    text = str(task_obj.get("text", ""))
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    base.update({"status": "accepted", "command": command, "text_chars": len(text), "text_sha256": digest})
    if command == "echo":
        base["echo_text"] = text
        return base, (text if text else "(empty echo)")
    # ping（含空正文默认 ping）返回固定短文本，不暴露主机名、用户名或绝对路径。
    reply = f"CSKF-LAB OK task={task_id} pong update={info['update_id']}"
    return base, reply
```
条件：见卡头前提；仅对 `chat.id`、`from.id` 与 `/` 前缀同时满足的消息调用 `parse_task_body`；频道消息无个人 `from` 时按设计跳过。
检测/噪声：纯函数无独立外部事件；解析后的任务文本仅写入受权限保护的本地任务 JSON 文件与回传给同一 `<CHAT_ID>` 的 `sendMessage` 中（仅在 `echo` 时回显授权测试文本，从不写入日志）。

### 8. 结果分片回传与单条更新处理

本段实现 `send_long_text` 与 `process_update`，把「过滤 → 解析 → 任务落盘 → 分片回传 → 计算下一游标」串成单条更新的事务单元。`send_long_text` 只对 429 在单片粒度内按 `retry_after` 重发，其他 API 错误与网络错误直接向上抛出；`process_update` 在磁盘写入或任一分片回传失败时抛 `CardError`，绝不返回新游标，保证游标持久化不会越过未完成的消息。

以下为 `telegram_bot_poll.py` 第 8/14 段。

```python
# telegram_bot_poll.py 第 8/14 段：结果分片回传与单条更新处理

def send_long_text(client: BotApiClient, chat_id: int, text: str, reply_to_message_id: int,
                   task_id: str, *, sleep_fn: Callable[[float], None] = time.sleep,
                   secret: str = "") -> int:
    """按 ≤4096 字符（同时 ≤4096 UTF-16 码元）分片 POST sendMessage，全部成功返回发送片数。

    每个分片都带同一个 reply_to_message_id；单片 429 按 retry_after 重试（最多 MAX_429_PER_CHUNK 次），
    其他 ApiCallError 经 map_api_error 转为 CardError 向上抛出，网络类 CardError 直接向上抛出。
    """
    # 空字符串替换为非空占位文本，保证满足 Bot API text 至少 1 字符约束。
    chunks = split_message(text if text else "(empty)")
    for idx, chunk in enumerate(chunks, start=1):
        attempts = 0
        while True:
            attempts += 1
            try:
                # POST JSON 只含 chat_id、text、reply_to_message_id，不设置 parse_mode。
                client.send_message(chat_id, chunk, reply_to_message_id)
            except ApiCallError as exc:
                # 仅 429 触发单片退避重发，避免整批已发出的分片立即重复发送。
                if exc.api_error_code == 429 or exc.http_status == 429:
                    if attempts > MAX_429_PER_CHUNK:
                        raise CardError(EXIT_NET, "E_RATE_LIMIT",
                                        f"sendMessage chunk {idx}/{len(chunks)} 429 retries exhausted") from None
                    delay = min(max(0.0, exc.retry_after), MAX_RETRY_AFTER_SEC)
                    emit_log("WARN", "result.rate_limited", 2,
                             f"sendMessage 429 part={idx}/{len(chunks)} sleep={delay:g}s description={exc.description}",
                             task_id=task_id, err=f"E_RATE_LIMIT: retry_after={delay:g}s", secret=secret)
                    sleep_slices(sleep_fn, delay)
                    continue
                # 非 429 的应用层错误按状态码映射后终止本次回传，调用方不推进游标。
                raise map_api_error(exc, "sendMessage") from None
            # 分片发送成功：只记字节数、片序和原消息 ID，不记回执正文。
            emit_log("INFO", "result.sent", 0,
                     f"sendMessage chunk ok part={idx}/{len(chunks)} reply_to_message_id={reply_to_message_id}",
                     task_id=task_id, bytes_count=len(chunk.encode("utf-8")), secret=secret)
            break
    return len(chunks)


def process_update(upd: Any, current_offset: int, client: BotApiClient, cfg: Mapping[str, Any],
                   task_sink: TaskSink, sleep_fn: Callable[[float], None] = time.sleep) -> int:
    """处理一条 Update 并返回建议的新游标（调用方负责持久化后才更新 next_offset）。

    过滤跳过（chat/from/前缀不符或非法 Update）记 task.filtered 并允许游标越过该 update_id；
    解析拒绝落盘 status=rejected 并回 REJECT；解析接受落盘 status=accepted 并回 ping/echo。
    磁盘写入失败或回传失败抛 CardError，由 poll_loop 决定退避重试还是终止退出。
    """
    secret = str(cfg.get("bot_token", ""))
    info, reason = filter_update(upd, int(cfg["chat_id"]), int(cfg["allowed_user_id"]), str(cfg["task_prefix"]))
    if info is None:
        # 无合法 update_id 的异常对象无法推导游标，只记原因并保持当前游标。
        uid = _int_field(upd.get("update_id")) if isinstance(upd, dict) else None
        emit_log("INFO", "task.filtered", 0, f"update skipped reason={reason}" + (f" update_id={uid}" if uid is not None else ""),
                 secret=secret)
        return max(current_offset, uid + 1) if uid is not None else current_offset

    # 任务解析只产生 ping/echo 或拒绝原因；task_id 用于 D02 日志关联与落盘文件名核对。
    task_obj, task_err, task_id = parse_task_body(str(info["body"]), int(info["update_id"]))
    record, reply = make_task_and_reply(info, task_obj, task_err, task_id)
    task_sink.write(record)
    if task_err is not None:
        # 格式非法的授权任务仍回一条短拒绝原因并推进游标，防止毒丸消息永久阻塞队列。
        emit_log("WARN", "task.rejected", 1, f"task rejected reason={task_err} update_id={info['update_id']}",
                 task_id=task_id, err=f"E_ARG: {task_err}", secret=secret)
    else:
        emit_log("INFO", "task.recv", 0,
                 f"task saved kind={info['kind']} command={task_obj['command']} update_id={info['update_id']} "
                 f"chars={len(str(task_obj.get('text', '')))}",
                 task_id=task_id, bytes_count=len(str(info["body"]).encode("utf-8")), secret=secret)
    # 回传全部成功后才返回 update_id+1；任何异常都在此行之前抛出。
    send_long_text(client, int(cfg["chat_id"]), reply, int(info["message_id"]), task_id,
                   sleep_fn=sleep_fn, secret=secret)
    return max(current_offset, int(info["update_id"]) + 1)
```
条件：见卡头前提；`task_sink` 在真实模式下把文件写入 `<STATE_FILE>` 同级 `<stem>-tasks/`；过滤跳过与解析拒绝都会推进游标，只有传输/写入/权限失败阻止推进。
检测/噪声：每条落盘任务产生一次本地原子写文件（Sysmon 11）与 1 到多次 `POST .../sendMessage`（引用同一 `reply_to_message_id`）；过滤跳过只产生 `getUpdates` 后的 offset 变化，不产生 `sendMessage`。

### 9. `getMe` 自检、409 webhook 处置与长轮询主循环

本段实现 `get_me_checked`、`ensure_webhook_clear` 与 `poll_loop`。`poll_loop` 先完成 `getMe` 自检并从 `<STATE_FILE>` 读取游标，随后循环 `getUpdates`：空数组直接继续；429 读取 `retry_after` 退避且保留 `description`；409 先查 `getWebhookInfo` 再按授权决定是否 `deleteWebhook`（固定 `drop_pending_updates=False`）；网络/超时/5xx 走指数退避。每条成功处理的更新立即持久化游标，因此一批中途失败不会重发已完成的更新。

以下为 `telegram_bot_poll.py` 第 9/14 段。

```python
# telegram_bot_poll.py 第 9/14 段：getMe 自检、409 webhook 处置与长轮询主循环

def get_me_checked(client: BotApiClient) -> None:
    """启动 getMe 自检：要求 ok=true 且 result.is_bot 为 True；失败抛 CardError，不进入 getUpdates。"""
    try:
        me = client.get_me()
    except ApiCallError as exc:
        raise map_api_error(exc, "getMe") from None
    if not isinstance(me, dict) or me.get("is_bot") is not True:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "getMe result.is_bot is not true")
    # 不打印 bot username/id 等身份信息，只记录自检结论。
    emit_log("INFO", "getme.ok", 0, "getMe ok is_bot=1")


def ensure_webhook_clear(client: BotApiClient, cfg: Mapping[str, Any],
                         sleep_fn: Callable[[float], None] = time.sleep) -> None:
    """处理一次 409：先 getWebhookInfo 核实 url；非空且获授权才 deleteWebhook(drop_pending_updates=False)。"""
    secret = str(cfg.get("bot_token", ""))
    emit_log("WARN", "webhook.conflict", 2, "HTTP 409 webhook conflict; checking getWebhookInfo",
             err="E_NET: HTTP 409 webhook conflict", secret=secret)
    try:
        info = client.get_webhook_info()
    except ApiCallError as exc:
        raise map_api_error(exc, "getWebhookInfo") from None
    raw_url = info.get("url") if isinstance(info, dict) else None
    webhook_url = raw_url if isinstance(raw_url, str) else ""
    if not webhook_url:
        # url 为空说明 409 可能来自并发轮询而非 webhook；不调用 deleteWebhook，仅短暂退避后重试。
        emit_log("INFO", "webhook.conflict", 2, "HTTP 409 with empty webhook url; retry getUpdates after backoff",
                 secret=secret)
        sleep_slices(sleep_fn, 1.0)
        return
    # 未获显式授权时不删除远端 webhook：防止误改共用测试 bot 或其他系统的接收配置。
    if not cfg.get("allow_delete_webhook"):
        emit_log("WARN", "webhook.conflict", 2, "webhook url present but delete not authorized; refusing",
                 err="E_NET: HTTP 409 webhook conflict requires --allow-delete-webhook", secret=secret)
        raise CardError(EXIT_NET, "E_NET",
                        "HTTP 409 webhook conflict: pass --allow-delete-webhook only for owned test bot")
    try:
        deleted = client.delete_webhook()
    except ApiCallError as exc:
        raise map_api_error(exc, "deleteWebhook") from None
    if deleted is not True:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "deleteWebhook result is not true")
    # webhook url 本身可能含接收端密钥路径，只记录布尔事实不记 url。
    emit_log("INFO", "webhook.deleted", 0, "deleteWebhook ok drop_pending_updates=0 webhook_present=0", secret=secret)


def poll_loop(client: BotApiClient, cfg: Mapping[str, Any], offset_store: OffsetStore,
              task_sink: TaskSink, sleep_fn: Callable[[float], None] = time.sleep,
              done_fn: Optional[Callable[[], bool]] = None) -> int:
    """执行长轮询主循环，返回结束时已持久化的 next_offset。

    空响应继续轮询；429 按 retry_after 退避；409 交 ensure_webhook_clear；网络/5xx 指数退避最多 8 次；
    单条更新失败不推进该项游标。max_polls > 0 时限制 getUpdates 请求轮次；done_fn 供 mock/自检提前结束。
    """
    next_offset = offset_store.load()
    max_polls = int(cfg.get("max_polls", 0))
    secret = str(cfg.get("bot_token", ""))
    long_poll_sec = int(cfg["long_poll_sec"])
    polls = net_fail_streak = rate_streak = conflict_streak = 0

    def transient_backoff(short: str, detail: str) -> bool:
        """累计一次网络/5xx 瞬时失败并退避；达到 MAX_NET_FAILURES 返回 False，否则返回 True。"""
        nonlocal net_fail_streak
        net_fail_streak += 1
        if net_fail_streak >= MAX_NET_FAILURES:
            return False
        delay = min(float(2 ** net_fail_streak), 30.0)
        emit_log("WARN", "poll.backoff", EXIT_NET,
                 f"transient poll failure streak={net_fail_streak}; backoff {delay:g}s",
                 err=f"{short}: {detail}", secret=secret)
        sleep_slices(sleep_fn, delay)
        return True

    get_me_checked(client)
    while True:
        # 每轮先检查外部完成条件与最大轮次，避免退出前多打一次空轮询。
        if done_fn is not None and done_fn():
            break
        if max_polls > 0 and polls >= max_polls:
            break
        polls += 1
        try:
            updates = client.get_updates(next_offset, long_poll_sec)
        except CardError as exc:
            # transport 层超时/连接失败：不推进游标，指数退避；超过上限则向上抛原错误。
            if not transient_backoff(exc.short, exc.detail):
                raise
            continue
        except ApiCallError as exc:
            if exc.api_error_code == 429 or exc.http_status == 429:
                # 429 可能以 HTTP 200 + ok=false 形式出现，BotApiClient 已统一转成 ApiCallError。
                rate_streak += 1
                if rate_streak > MAX_429_POLL_STREAK:
                    raise CardError(EXIT_NET, "E_RATE_LIMIT", "getUpdates 429 streak exceeded") from None
                delay = min(max(0.0, exc.retry_after), MAX_RETRY_AFTER_SEC)
                emit_log("WARN", "poll.rate_limited", 2,
                         f"getUpdates 429; sleep retry_after={delay:g}s description={exc.description}",
                         err=f"E_RATE_LIMIT: retry_after={delay:g}s", secret=secret)
                sleep_slices(sleep_fn, delay)
                continue
            if exc.http_status == 409 or exc.api_error_code == 409:
                conflict_streak += 1
                if conflict_streak > MAX_CONFLICT_STREAK:
                    raise CardError(EXIT_NET, "E_NET", "HTTP 409 conflict persists after webhook checks") from None
                ensure_webhook_clear(client, cfg, sleep_fn)
                continue
            if exc.http_status >= 500 or exc.api_error_code >= 500:
                if not transient_backoff("E_INTERNAL", f"HTTP {exc.http_status} {exc.description}"):
                    raise map_api_error(exc, "getUpdates") from None
                continue
            # 401/403/404/其他 4xx 不是抖动，立即按鉴权/参数/校验类退出。
            raise map_api_error(exc, "getUpdates") from None

        # 只有拿到合法列表才算轮询恢复，重置三类连续计数器。
        if not isinstance(updates, list):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "getUpdates result is not a list")
        net_fail_streak = rate_streak = conflict_streak = 0
        if not updates:
            emit_log("DEBUG", "poll.empty", 0, "getUpdates empty; continue polling", secret=secret)
            continue
        emit_log("INFO", "poll.batch", 0, f"getUpdates returned count={len(updates)}", secret=secret)

        for upd in updates:
            uid = _int_field(upd.get("update_id")) if isinstance(upd, dict) else None
            # 防御性跳过小于当前已持久化游标的陈旧项，避免重复落盘旧任务。
            if uid is not None and uid < next_offset:
                continue
            try:
                candidate = process_update(upd, next_offset, client, cfg, task_sink, sleep_fn)
            except CardError as exc:
                # 瞬时回传/网络错误：本项游标不动（前面已完成的项已各自落盘），稍后重取。
                if exc.code == EXIT_NET and exc.short in ("E_NET", "E_TIMEOUT", "E_INTERNAL", "E_RATE_LIMIT"):
                    emit_log("WARN", "poll.backoff", 2, "transient task failure; failed update offset unchanged",
                             err=f"{exc.short}: {exc.detail}", secret=secret)
                    sleep_slices(sleep_fn, 2.0)
                    break
                # 权限、鉴权、JSON 或验证失败属于确定性错误，直接终止。
                raise
            next_offset = candidate
            offset_store.save(next_offset)
            emit_log("INFO", "offset.saved", 0, f"next_offset persisted value={next_offset}", secret=secret)

    emit_log("INFO", "poll.done", 0, f"poll loop finished polls={polls} next_offset={next_offset}", secret=secret)
    return next_offset
```
条件：见卡头前提；`getMe` 必须返回 `is_bot=true` 才会发出第一次 `getUpdates`；`--allow-delete-webhook` 只应作用于自有测试 bot；`--run` 收到 Ctrl+C 由 `main` 捕获并保留已持久化游标。
检测/噪声：出口可见约 `<LONG_POLL_SEC>` 秒一轮的 `GET .../getUpdates`（`timeout`、`offset`、`allowed_updates` 查询参数）；异常期会出现 429/409 后的退避重试、连续 5xx 重试间隔拉长，以及 `getWebhookInfo`/`deleteWebhook` 调用；游标推进在本地对应 `<STATE_FILE>` 原子替换写入。

### 10. 回环 mock 状态机与故障注入场景

本段实现 `MockBotState`，仅在内存中保存一个测试 bot 的消息队列与脚本化故障序列：第一次 `getUpdates` 回 409（模拟 webhook 占用），第二次回 429（带 `parameters.retry_after=1` 与 `ok=false`），随后下发 7 条覆盖四类过滤跳过、授权 `ping`、多片长 `echo` 与「毒丸」拒绝的 `update_id=5001..5007`。`channel_post` 匿名样本专门验证无 `from` 必被跳过。状态更新都加 `lock`，支持多线程 HTTP 服务并发访问。

以下为 `telegram_bot_poll.py` 第 10/14 段。

```python
# telegram_bot_poll.py 第 10/14 段：回环 mock 状态机与故障注入场景

MOCK_FIRST_UPDATE_ID = 5001
MOCK_LAST_UPDATE_ID = 5007
MOCK_EXPECTED_OFFSET = MOCK_LAST_UPDATE_ID + 1  # 期望最终持久化游标为 5008


class MockBotState:
    """自建回环 Bot API 的内存状态：只服务 127.0.0.1，不向外发任何请求。

    输入为期望的 chat_id、allowed_user_id、任务前缀与运行时假令牌；所有可变计数加 self.lock 保护。
    """

    def __init__(self, chat_id: int, allowed_user_id: int, prefix: str, token: str) -> None:
        self.lock = threading.Lock()
        self.chat_id = chat_id
        self.allowed_user_id = allowed_user_id
        self.prefix = prefix
        self.token = token
        # webhook url 只是状态字符串（指向 127.0.0.1:9 回环废弃端口），mock 从不主动连接它。
        self.webhook_url = "http://127.0.0.1:9/lab-webhook-placeholder"
        # step 0=注入 409，step 1=注入 429，step 2=正常返回 getUpdates 队列。
        self.step = 0
        self.long_echo_text = "A" * 6000 + "😀" * 2500  # 8500 字符/11000 UTF-16 码元，预期拆成 3 片
        self.updates = self._build_updates()
        # 审计与断言计数器：不记录完整请求行，也不把令牌写入日志。
        self.get_me_calls = 0
        self.get_updates_calls = 0
        self.get_webhook_info_calls = 0
        self.delete_webhook_calls = 0
        self.drop_pending_values: list[bool] = []
        self.bad_allowed_updates = 0
        self.bad_token_requests = 0
        self.max_seen_offset = 0
        self.send_message_calls: list[dict[str, Any]] = []

    def _build_updates(self) -> list[dict[str, Any]]:
        """构造 7 条合成 Update；只含虚构 ID 与测试文本，不含真实用户或真实消息。"""

        def mk_msg(uid: int, mid: int, text: str, cid: int, fid: Optional[int],
                   channel: bool = False) -> dict[str, Any]:
            """组装 message 或 channel_post 的 Update 字典；fid=None 表示模拟无个人 from 的频道帖。"""
            inner: dict[str, Any] = {"message_id": mid, "chat": {"id": cid}, "text": text}
            if fid is not None:
                inner["from"] = {"id": fid, "is_bot": False, "first_name": "LabUser"}
            return {"update_id": uid, "channel_post" if channel else "message": inner}

        p = "/" + self.prefix
        cid, uid_ok = self.chat_id, self.allowed_user_id
        echo_json = json.dumps({"tid": "0f1e2d3c4b5a6978", "command": "echo", "text": self.long_echo_text},
                               ensure_ascii=False)
        return [
            mk_msg(5001, 880001, f"{p} ping", cid + 100, uid_ok),              # chat.id 不符 → 跳过
            mk_msg(5002, 880002, f"{p} ping", cid, uid_ok + 999),              # from.id 不符 → 跳过
            mk_msg(5003, 880003, f"{p} ping", cid, None, channel=True),        # channel_post 无 from → 跳过
            mk_msg(5004, 880004, f"{p}_extra hi", cid, uid_ok),                # 前缀边界不符 → 跳过
            mk_msg(5005, 880005, f"{p} ping", cid, uid_ok),                    # 合法 ping → 1 片回复
            mk_msg(5006, 880006, f"{p} {echo_json}", cid, uid_ok),             # 合法长 echo → 3 片回复
            mk_msg(5007, 880007, f"{p} " + json.dumps({"command": "forbidden_lab_cmd"}),
                   cid, uid_ok),                                              # 不支持命令 → REJECT 后推进游标
        ]

    def is_complete(self) -> bool:
        """供 poll_loop 的 done_fn 判断场景是否已收尾（下一次带新 offset 的空轮询已到达）。"""
        with self.lock:
            return (self.max_seen_offset >= MOCK_EXPECTED_OFFSET and self.step >= 2
                    and len(self.send_message_calls) >= 5 and self.delete_webhook_calls == 1)

    def handle_get_updates(self, query: dict[str, list[str]]) -> tuple[int, dict[str, Any], float]:
        """处理 getUpdates：返回 (HTTP 状态, JSON 对象, 发送前挂起秒数)；参数语法错抛 ValueError。"""
        timeout = float(query.get("timeout", [str(LONG_POLL_DEFAULT)])[0])
        offset = int(query.get("offset", ["0"])[0], 10)
        if timeout < 0 or timeout > 50 or offset < 0:
            raise ValueError("invalid timeout or offset")
        with self.lock:
            self.get_updates_calls += 1
            self.max_seen_offset = max(self.max_seen_offset, offset)
            # 客户端必须把 allowed_updates 传成紧凑 JSON 数组 ["message","channel_post"]。
            if query.get("allowed_updates", [""])[0] != json.dumps(list(ALLOWED_UPDATES), separators=(",", ":")):
                self.bad_allowed_updates += 1
            if self.step == 0:
                self.step = 1
                return 409, {"ok": False, "error_code": 409,
                             "description": "Conflict: can't use getUpdates method while webhook is active"}, 0.0
            if self.step == 1:
                self.step = 2
                return 429, {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 1",
                             "parameters": {"retry_after": 1}}, 0.0
            pending = [u for u in self.updates if u["update_id"] >= max(0, offset)]
            if pending:
                return 200, {"ok": True, "result": pending}, 0.0
            # 空队列按真实长轮询语义挂起后再回空数组；为加快靶场演示把挂起封顶 1 秒。
            hold = min(max(timeout, 0.0), 1.0)
            return 200, {"ok": True, "result": []}, hold
```
条件：见卡头前提；本段只在内存构造与更新状态，不绑定端口、不读写文件、不访问外部地址。
检测/噪声：mock 自身的队列推进不产生外部流量；当后续由 HTTP 处理器包装时，客户端可观察到「409 → getWebhookInfo → deleteWebhook → 429 退避 1 秒 → 拉取 7 条 Update → 5 次 sendMessage → 带 offset=5008 的空轮询」完整时序。

### 11. 回环 mock HTTP 处理器与服务启停

本段实现 `MockHandler` 与 `MockServer`，把 `MockBotState` 包装成标准 HTTP JSON 服务。处理器严格核对 `/bot<TOKEN>/<method>` 路径中的令牌段，不匹配一律回 404 且不回显路径；`log_message` 被显式置空，避免 `http.server` 默认把含令牌的完整请求行写进 `stderr`。服务只绑定 `127.0.0.1`，端口占用或权限不足按 `E_PERM` 退出 4。

以下为 `telegram_bot_poll.py` 第 11/14 段。

```python
# telegram_bot_poll.py 第 11/14 段：回环 mock HTTP 处理器与服务启停

class MockServer(ThreadingHTTPServer):
    """携带 MockBotState 的多线程回环 HTTP 服务；daemon_threads 避免退出时残留工作线程阻塞。"""

    daemon_threads = True

    def __init__(self, addr: tuple[str, int], state: MockBotState) -> None:
        self.mock_state = state
        super().__init__(addr, MockHandler)


class MockHandler(BaseHTTPRequestHandler):
    """自建 mock 请求处理器：只实现 getMe/getUpdates/sendMessage/getWebhookInfo/deleteWebhook。"""

    server_version = "CSKFLabBotMock/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def state(self) -> MockBotState:
        """取所属 MockServer 上的状态对象。"""
        return self.server.mock_state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:
        """覆写默认访问日志为空：默认实现会把 /bot<token>/ 请求行打到 stderr 造成令牌泄漏。"""
        return

    def _send_json(self, status: int, obj: Mapping[str, Any]) -> None:
        """发送 JSON 响应并写 Content-Length；客户端提前断开时静默忽略 BrokenPipe。"""
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # 长轮询被客户端超时主动断开属预期现象，不让服务端线程打印堆栈。
            pass

    def _read_json_obj(self) -> dict[str, Any]:
        """读取 POST JSON 体（上限 2 MiB）；空体返回 {}，非对象抛 ValueError。"""
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length < 0 or length > 2 * 1024 * 1024:
            raise ValueError("invalid Content-Length")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8")) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError("JSON body must be object")
        return data

    def _route(self, http_method: str) -> None:
        """按 URL 方法名分派到对应 Bot API 模拟逻辑；未知方法或错误令牌统一回 404。"""
        parsed = urllib.parse.urlsplit(self.path)
        prefix = f"/bot{self.state.token}/"
        if not parsed.path.startswith(prefix):
            with self.state.lock:
                self.state.bad_token_requests += 1
            self._send_json(404, {"ok": False, "error_code": 404, "description": "Not Found"})
            return
        method_name = parsed.path[len(prefix):]
        if "/" in method_name or not method_name:
            self._send_json(404, {"ok": False, "error_code": 404, "description": "Not Found"})
            return

        if http_method == "GET" and method_name == "getMe":
            with self.state.lock:
                self.state.get_me_calls += 1
            self._send_json(200, {"ok": True, "result": {"id": 780000001, "is_bot": True, "first_name": "LabBot"}})
        elif http_method == "GET" and method_name == "getUpdates":
            status, obj, hold = self.state.handle_get_updates(urllib.parse.parse_qs(parsed.query))
            # 挂起放在锁外执行，避免空轮询阻塞并发的 sendMessage 或其他请求。
            if hold > 0:
                time.sleep(hold)
            self._send_json(status, obj)
        elif http_method == "POST" and method_name == "sendMessage":
            body = self._read_json_obj()
            chat_id = body.get("chat_id")
            text = body.get("text")
            reply_id = body.get("reply_to_message_id")
            if not isinstance(chat_id, int) or isinstance(chat_id, bool) or not isinstance(text, str) or not text:
                self._send_json(400, {"ok": False, "error_code": 400, "description": "Bad Request: invalid fields"})
                return
            with self.state.lock:
                self.state.send_message_calls.append(
                    {"chat_id": chat_id, "text": text, "reply_to_message_id": reply_id})
                seq = len(self.state.send_message_calls)
            self._send_json(200, {"ok": True, "result": {"message_id": 990000 + seq}})
        elif http_method == "GET" and method_name == "getWebhookInfo":
            with self.state.lock:
                self.state.get_webhook_info_calls += 1
                url = self.state.webhook_url
            self._send_json(200, {"ok": True, "result": {"url": url}})
        elif http_method == "POST" and method_name == "deleteWebhook":
            body = self._read_json_obj()
            drop = body.get("drop_pending_updates", False)
            if not isinstance(drop, bool):
                self._send_json(400, {"ok": False, "error_code": 400, "description": "Bad Request: drop_pending_updates"})
                return
            with self.state.lock:
                self.state.delete_webhook_calls += 1
                self.state.drop_pending_values.append(drop)
                self.state.webhook_url = ""
            self._send_json(200, {"ok": True, "result": True})
        else:
            self._send_json(404, {"ok": False, "error_code": 404, "description": "Not Found"})

    def do_GET(self) -> None:
        """HTTP GET 入口；参数/JSON 语法错统一回 400 ok=false，不输出异常原文。"""
        try:
            self._route("GET")
        except (ValueError, TypeError):
            self._send_json(400, {"ok": False, "error_code": 400, "description": "Bad Request"})

    def do_POST(self) -> None:
        """HTTP POST 入口；参数/JSON 语法错统一回 400 ok=false，不输出异常原文。"""
        try:
            self._route("POST")
        except (ValueError, TypeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "error_code": 400, "description": "Bad Request"})


def start_mock_server(state: MockBotState, port: int) -> tuple[MockServer, threading.Thread]:
    """在 127.0.0.1:port 启动后台 mock 服务线程；端口绑定失败抛 E_PERM(4)。"""
    try:
        server = MockServer(("127.0.0.1", port), state)
    except OSError:
        # 权限不足或端口已被占用都归 E_PERM(4)，不回显系统错误里的敏感路径。
        raise CardError(EXIT_PERM, "E_PERM", f"mock bind failed on 127.0.0.1:{port} (in use or denied)") from None
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return server, thread


def stop_mock_server(server: MockServer, thread: threading.Thread) -> None:
    """停止 mock 监听并回收后台线程；重复调用安全。"""
    server.shutdown()
    server.server_close()
    thread.join(timeout=5.0)
```
条件：见卡头前提；仅监听 `127.0.0.1:<LOCAL_PORT>`，无公网/局域网暴露；`protocol_version="HTTP/1.1"` 配合 `Content-Length` 支持 `requests.Session` 长连接复用。
检测/噪声：主机侧在 `127.0.0.1:<LOCAL_PORT>` 出现短时 TCP 监听与回环连接（Loopback 流量通常不经过外部出口网卡；Sysmon 3 Network Connect 默认过滤回环或需显式包含）；`log_message` 置空使 stderr 不出现 `/bot<token>/` 访问行。

### 12. `--run` 与 `--mock` 运行入口及场景不变量核对

本段实现 `run_poll_session`、`run_mock_session` 与 `verify_mock_results`。`--run` 用真实 `<BOT_TOKEN>` 与 `<TELEGRAM_API_BASE>` 构造客户端并进入长轮询；`--mock` 强制把基址改写为 `http://127.0.0.1:<LOCAL_PORT>`，自动生成运行时假令牌，跑完场景后核对服务端计数、分片可重组性、游标持久化值与磁盘任务文件集合——其中被过滤的 4 条消息绝不能留下任务文件。

以下为 `telegram_bot_poll.py` 第 12/14 段。

```python
# telegram_bot_poll.py 第 12/14 段：--run 与 --mock 运行入口及场景不变量核对

def run_poll_session(cfg: Mapping[str, Any], sleep_fn: Callable[[float], None] = time.sleep) -> int:
    """运行 --run：连接配置的 <TELEGRAM_API_BASE>，持久化游标与任务到 <STATE_FILE> 所在目录。"""
    transport = RequestsTransport()
    try:
        client = BotApiClient(str(cfg["telegram_api_base"]), str(cfg["bot_token"]), transport, int(cfg["long_poll_sec"]))
        store = OffsetStore(Path(str(cfg["state_file"])))
        sink = TaskSink(task_dir_for(str(cfg["state_file"])))
        return poll_loop(client, cfg, store, sink, sleep_fn=sleep_fn)
    finally:
        # 正常结束、Ctrl+C 或异常退出都关闭 requests.Session 中的 TCP 连接池。
        transport.close()


def run_mock_session(cfg: Mapping[str, Any], sleep_fn: Callable[[float], None] = time.sleep) -> None:
    """运行 --mock：仅连 127.0.0.1 自建服务，自动跑完 409→429→过滤→分片→拒绝→游标推进场景。"""
    cfg = dict(cfg)
    # 内存派生仅本地有效的假令牌：数字前缀取自合成常量与 chat_id 模值，后缀含 SHA-256 十六进制。
    digits = f"8{abs(int(cfg['chat_id'])) % 100000000:08d}"
    digest = hashlib.sha256(f"{cfg['chat_id']}:{cfg['allowed_user_id']}".encode("ascii")).hexdigest()[:24]
    if not cfg["bot_token"]:
        cfg["bot_token"] = f"{digits}:LabFakeToken_{digest}"
    # 强制覆盖为回环地址：即便配置里写了其他基址，--mock 也绝不访问外部网络。
    cfg["telegram_api_base"] = f"http://127.0.0.1:{int(cfg['local_port'])}"
    if int(cfg["max_polls"]) == 0:
        cfg["max_polls"] = 40  # 安全轮次上限；正常情况下 done_fn 在第 4 次 getUpdates 后即结束
    cfg["allow_delete_webhook"] = True  # 只对本地假 bot 开放自动 deleteWebhook

    state = MockBotState(int(cfg["chat_id"]), int(cfg["allowed_user_id"]), str(cfg["task_prefix"]), str(cfg["bot_token"]))
    server, thread = start_mock_server(state, int(cfg["local_port"]))
    transport = RequestsTransport()
    try:
        client = BotApiClient(str(cfg["telegram_api_base"]), str(cfg["bot_token"]), transport, int(cfg["long_poll_sec"]))
        store = OffsetStore(Path(str(cfg["state_file"])))
        sink = TaskSink(task_dir_for(str(cfg["state_file"])))
        final_offset = poll_loop(client, cfg, store, sink, sleep_fn=sleep_fn, done_fn=state.is_complete)
    finally:
        transport.close()
        stop_mock_server(server, thread)

    verify_mock_results(state, cfg, final_offset)


def verify_mock_results(state: MockBotState, cfg: Mapping[str, Any], final_offset: int) -> None:
    """核对 --mock 的不变量；任何一项不符抛 CardError(3, E_VERIFY)，避免把错误链路误报为成功。"""

    def check(cond: bool, detail: str) -> None:
        """内部断言：条件不成立即抛 E_VERIFY(3)。"""
        if not cond:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"mock invariant failed: {detail}")

    with state.lock:
        check(state.get_me_calls >= 1, "getMe startup check missing")
        check(state.delete_webhook_calls == 1, "deleteWebhook must run exactly once")
        check(state.drop_pending_values == [False], "deleteWebhook must keep drop_pending_updates=False")
        check(state.get_webhook_info_calls >= 1, "getWebhookInfo confirmation missing before deleteWebhook")
        check(state.bad_allowed_updates == 0, "allowed_updates must be [message, channel_post]")
        check(state.bad_token_requests == 0, "all requests must use the expected token path")
        # 5 次回传分别属于 880005（1 片）、880006（3 片）与 880007（1 片 REJECT）。
        calls = list(state.send_message_calls)
        check(len(calls) == 5, f"expected 5 sendMessage calls, got {len(calls)}")

    # 所有回传必须发往授权 chat_id，且每片满足字符数与 UTF-16 码元数双上限。
    by_reply: dict[int, list[str]] = {}
    for item in calls:
        check(item["chat_id"] == int(cfg["chat_id"]), "reply sent to unexpected chat_id")
        check(isinstance(item["reply_to_message_id"], int), "reply_to_message_id missing or not integer")
        text = item["text"]
        check(len(text) <= MSG_CHAR_LIMIT and utf16_units(text) <= MSG_CHAR_LIMIT, "chunk exceeds 4096 limit")
        by_reply.setdefault(int(item["reply_to_message_id"]), []).append(text)

    check(set(by_reply) == {880005, 880006, 880007}, "unexpected reply_to_message_id set (filtered message replied?)")
    check(len(by_reply.get(880005, [])) == 1 and len(by_reply.get(880007, [])) == 1, "ping/reject chunk counts")
    check(len(by_reply.get(880006, [])) == 3, "long echo must be split into exactly 3 chunks")
    check("".join(by_reply.get(880006, [])) == state.long_echo_text, "reordered or corrupted echo chunks")

    # 磁盘核对：持久化游标为 5008，任务目录里只有 5005/5006/5007 三个文件（5001–5004 已过滤不落盘）。
    state_path = Path(str(cfg["state_file"]))
    check(OffsetStore(state_path).load() == MOCK_EXPECTED_OFFSET and final_offset == MOCK_EXPECTED_OFFSET,
          "persisted next_offset must equal 5008")
    task_dir = task_dir_for(str(cfg["state_file"]))
    expected_names = {
        f"update-{MOCK_FIRST_UPDATE_ID + 4:012d}.json",
        f"update-{MOCK_FIRST_UPDATE_ID + 5:012d}.json",
        f"update-{MOCK_FIRST_UPDATE_ID + 6:012d}.json",
    }
    names = {p.name for p in task_dir.glob("*.json")}
    check(names == expected_names, "task directory contains missing or unexpected task files")
    for fname, expected_status in zip(sorted(expected_names), ("accepted", "accepted", "rejected")):
        rec = json.loads((task_dir / fname).read_text(encoding="utf-8"))
        check(rec.get("status") == expected_status, f"{fname} status mismatch")
    emit_log("INFO", "mock.done", 0, "loopback mock scenario verified: 409->429->filter->3 chunks->offset=5008")
```
条件：见卡头前提；`--mock` 需要 `requests` 与本地可写目录，若 `<STATE_FILE>` 已存在旧游标（如非 0）则按续传语义处理，重复实验建议先删旧状态文件或使用独立临时路径；若用户手动把 `--max-polls` 调得小于场景所需轮次，不变量核对会按 `E_VERIFY(3)` 报错。
检测/噪声：`--mock` 全流程只访问 `127.0.0.1:<LOCAL_PORT>`，产生本地回环连接与 1 个游标文件 + 3 个任务文件写入；运行结束后 mock 监听关闭，`mock.done` 不含绝对路径与令牌。

### 13. 离线自检：内存传输桩与纯函数断言

本段提供 `ScriptedTransport`（与 `RequestsTransport` 相同 `request` 接口，按脚本返回 `HttpResponse` 并完整记录请求参数与 JSON 体供泄漏检查）、`http_json`、`expect_card_error` 以及纯函数层面的断言 `selftest_helpers`。它覆盖 D02 四层优先级、类型与范围错误码区分、`--bot-token` 拒绝、严格 JSON（BOM/重复键/`NaN`）拒绝、双上限分片与日志脱敏。

以下为 `telegram_bot_poll.py` 第 13/14 段。

```python
# telegram_bot_poll.py 第 13/14 段：离线自检：内存传输桩与纯函数断言

def http_json(status: int, obj: Any, headers: Optional[dict[str, str]] = None) -> HttpResponse:
    """把 Python 对象编码成 HttpResponse 供脚本化测试使用；headers 键统一转小写。"""
    hdrs = {"content-type": "application/json; charset=utf-8"}
    for k, v in (headers or {}).items():
        hdrs[k.lower()] = v
    return HttpResponse(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), hdrs, 0)


class ScriptedTransport:
    """内存脚本传输桩：不打开套接字；按 URL 末尾方法名消费队列并记录每次调用的参数与 JSON 体。"""

    def __init__(self, script: dict[str, list[Any]]) -> None:
        self.script: dict[str, list[Any]] = {k: list(v) for k, v in script.items()}
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str, url: str, *, params: Optional[dict[str, Any]] = None,
                json_body: Optional[dict[str, Any]] = None,
                timeout: tuple[float, float] = (CONNECT_TIMEOUT_SEC, 40.0)) -> HttpResponse:
        """消费 method_name 队列中的一个响应（或回调）；队列耗尽抛 AssertionError 暴露多发请求。"""
        method_name = url.rsplit("/", 1)[-1]
        self.calls.append({"http_method": method, "url": url, "params": params, "json": json_body})
        queue = self.script.get(method_name, [])
        if not queue:
            raise AssertionError(f"unexpected scripted HTTP call: {method_name}")
        item = queue.pop(0)
        result = item(url, params, json_body) if callable(item) else item
        if not isinstance(result, HttpResponse):
            raise AssertionError(f"scripted item for {method_name} is not HttpResponse")
        return result

    def pending(self, method_name: str) -> int:
        """返回指定方法尚未消费的脚本条数。"""
        return len(self.script.get(method_name, []))


def expect_card_error(code: int, short: Optional[str], fn: Callable[[], Any]) -> CardError:
    """断言 fn() 抛出指定退出码（与可选短码）的 CardError；未抛出或码不符均抛 AssertionError。"""
    try:
        fn()
    except CardError as exc:
        if exc.code != code:
            raise AssertionError(f"expected CardError code {code}, got {exc.code} ({exc.short})") from None
        if short is not None and exc.short != short:
            raise AssertionError(f"expected short {short}, got {exc.short}") from None
        return exc
    raise AssertionError(f"expected CardError({code}, {short}) but no exception raised")


def selftest_helpers() -> None:
    """离线纯函数与配置断言：分片边界、脱敏、四层合并、严格 JSON 与 Update 过滤。"""
    ftok = "123456789:UnitTestFakeSecret_0123456789abcdef"
    # 1) 双上限分片：4000 个 A + 4097 个 emoji 保证拼接恒等、每片 ≤4096 字符与 ≤4096 UTF-16 码元。
    text = "a" * 4096 + "😀" * 4097
    parts = split_message(text)
    assert "".join(parts) == text and len(parts) >= 3
    assert all(len(p) <= 4096 and utf16_units(p) <= 4096 for p in parts)
    emoji_parts = split_message("😀" * 4096)  # 8192 个 UTF-16 码元 → 2 片，每片 2048 个 emoji
    assert len(emoji_parts) == 2 and all(len(p) == 2048 and utf16_units(p) == 4096 for p in emoji_parts)
    assert split_message("") == [""] and split_message("abc") == ["abc"]

    # 2) 日志脱敏：完整 URL 中的令牌必须被替换，且 JSON 行字段类型与长度合规。
    cleaned = clean_text(f"GET http://127.0.0.1:8080/bot{ftok}/getUpdates?timeout=25 failed for {ftok}", ftok)
    assert ftok not in cleaned and "/bot***" in cleaned
    sink = io.StringIO()
    emit_log("ERROR", "fatal", 3, f"url=http://127.0.0.1/bot{ftok}/sendMessage token={ftok}",
             stream=sink, secret=ftok)
    raw_line = sink.getvalue().strip()
    obj = json.loads(raw_line)
    assert ftok not in raw_line and obj["rc"] == 3 and obj["component"] == "tgbot"

    # 3) 四层优先级：CLI > env > JSON > 默认值；JSON 中 bot_token 空串视为未设置。
    assert build_config({"mode": "selftest", "chat_id": "111"}, {"chat_id": 222}, {"CSKF_CHAT_ID": "333"})["chat_id"] == 111
    assert build_config({"mode": "selftest"}, {"chat_id": 222}, {"CSKF_CHAT_ID": "333"})["chat_id"] == 333
    assert build_config({"mode": "selftest"}, {"chat_id": 222}, {})["chat_id"] == 222
    assert build_config({"mode": "selftest"}, {}, {})["chat_id"] == DEFAULT_CHAT_ID
    assert build_config({"mode": "mock", "long_poll_sec": 2}, {}, {})["long_poll_sec"] == 2
    # 类型错误归 E_VERIFY(3)，范围/格式错误归 E_ARG(1)；JSON 里整数写成字符串也归 E_VERIFY(3)。
    expect_card_error(3, "E_VERIFY", lambda: build_config({"mode": "selftest"}, {}, {"CSKF_CHAT_ID": "abc"}))
    expect_card_error(3, "E_VERIFY", lambda: build_config({"mode": "selftest"}, {"chat_id": "222"}, {}))
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "selftest", "long_poll_sec": "51"}, {}, {}))
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "selftest", "long_poll_sec": "0"}, {}, {}))
    # 非回环明文 http 拒绝；--run 缺令牌拒绝；--bot-token 命令行注入拒绝；模式不互斥拒绝。
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "run", "bot_token": ftok,
                                                        "telegram_api_base": "http://10.0.0.5:8080"}, {}, {}))
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "run"}, {}, {}))
    expect_card_error(1, "E_ARG", lambda: parse_args(["--run", "--bot-token", ftok]))
    expect_card_error(1, "E_ARG", lambda: parse_args([]))
    expect_card_error(1, "E_ARG", lambda: parse_args(["--run", "--mock"]))
    expect_card_error(1, "E_ARG", lambda: parse_args(["--mock", "--max-polls"]))
    assert parse_args(["--help"]).get("help") is True

    # 4) 严格 JSON：BOM、重复键、NaN、顶层非对象与超 1 MiB 全部 E_JSON(3)。
    expect_card_error(3, "E_JSON", lambda: parse_json_config_bytes(b'\xef\xbb\xbf{"a":1}'))
    expect_card_error(3, "E_JSON", lambda: parse_json_config_bytes(b'{"a":1,"a":2}'))
    expect_card_error(3, "E_JSON", lambda: parse_json_config_bytes(b'{"a":NaN}'))
    expect_card_error(3, "E_JSON", lambda: parse_json_config_bytes(b'[1,2]'))
    expect_card_error(3, "E_JSON", lambda: parse_json_config_bytes(b'{"a":"' + b'x' * MAX_CONFIG_BYTES + b'"}'))

    # 5) 更新过滤与任务解析：匿名 channel_post、bot 发送者、前缀粘连被拒；@提及剥离与坏 JSON 拒绝正确。
    cid, uid = DEFAULT_CHAT_ID, DEFAULT_ALLOWED_USER_ID
    anon = {"update_id": 1, "channel_post": {"message_id": 1, "chat": {"id": cid}, "text": "/cskf ping"}}
    assert filter_update(anon, cid, uid, "cskf")[0] is None
    bot_sender = {"update_id": 2, "message": {"message_id": 2, "chat": {"id": cid}, "from": {"id": uid, "is_bot": True},
                                              "text": "/cskf ping"}}
    assert filter_update(bot_sender, cid, uid, "cskf")[0] is None
    bad_prefix = {"update_id": 3, "message": {"message_id": 3, "chat": {"id": cid}, "from": {"id": uid, "is_bot": False},
                                              "text": "/cskf_extra hi"}}
    assert filter_update(bad_prefix, cid, uid, "cskf")[0] is None
    mention = {"update_id": 4, "message": {"message_id": 4, "chat": {"id": cid}, "from": {"id": uid, "is_bot": False},
                                           "text": "/cskf@LabBot ping"}}
    info, _ = filter_update(mention, cid, uid, "cskf")
    assert info is not None and info["body"] == "ping"
    _, err, tid = parse_task_body("{not-json", 99)
    assert err == "invalid_task_json" and TID_RE.fullmatch(tid)

    # 6) 内存存储模式：OffsetStore 与 TaskSink 在 path=None 时不触碰磁盘。
    mem_store, mem_sink = OffsetStore(None), TaskSink(None)
    assert mem_store.load() == 0
    mem_store.save(77)
    assert mem_store.load() == 77 and len(mem_sink.records) == 0
```
条件：见卡头前提；`selftest_helpers` 全部由 `run_selftest` 在 `contextlib.redirect_stderr` 捕获下调用，不向真实 stderr 打印测试中的故意错误日志。
检测/噪声：纯内存断言不打开套接字、不读写文件；唯一外部可见行为是 Python 解释器进程运行本身。

### 14. 端到端内存流程自检与命令行入口

本段实现 `selftest_flow`（用 `ScriptedTransport` 驱动真实 `poll_loop`/`BotApiClient` 验证空轮询、HTTP 200 下 `ok=false` 的 429、`Retry-After` 头回退、409 未授权拒绝删除与授权删除、`Reply_to` 分片、游标与日志脱敏）、`run_selftest` 与 `main`。`main` 统一把 `CardError` 映射为 D02 退出码 0–4、把 Ctrl+C 收敛为退出 0、把自检断言失败收敛为退出 3。

以下为 `telegram_bot_poll.py` 第 14/14 段。

```python
# telegram_bot_poll.py 第 14/14 段：端到端内存流程自检与命令行入口

def selftest_flow() -> None:
    """用 ScriptedTransport 驱动真实 BotApiClient 与 poll_loop，覆盖清单要求的协议与失败分支。"""
    ftok = "123456789:UnitTestFakeSecret_0123456789abcdef"
    cid, uid = DEFAULT_CHAT_ID, DEFAULT_ALLOWED_USER_ID

    # A) 409 未授权删除：必须先查 getWebhookInfo，未给 --allow-delete-webhook 时绝不调 deleteWebhook。
    tr_a = ScriptedTransport({
        "getMe": [http_json(200, {"ok": True, "result": {"is_bot": True}})],
        "getUpdates": [http_json(409, {"ok": False, "error_code": 409, "description": "Conflict: webhook active"})],
        "getWebhookInfo": [http_json(200, {"ok": True, "result": {"url": "http://127.0.0.1:9/hook"}})],
    })
    cfg_a = build_config({"mode": "run", "bot_token": ftok, "long_poll_sec": "5"}, {}, {})
    expect_card_error(2, "E_NET", lambda: poll_loop(
        BotApiClient("http://127.0.0.1:8080", ftok, tr_a, 5), cfg_a, OffsetStore(None), TaskSink(None),
        sleep_fn=lambda s: None))
    assert tr_a.pending("deleteWebhook") == 0 and not any(c["url"].endswith("/deleteWebhook") for c in tr_a.calls)

    # B) retry_after 回退链：body 无 parameters.retry_after 时读 Retry-After 响应头，再缺省 5 秒。
    for hdrs, expected_ra in (({"Retry-After": "3"}, 3.0), ({}, 5.0)):
        tr_b = ScriptedTransport({"getUpdates": [http_json(429, {"ok": False, "error_code": 429,
                                                                   "description": "Too Many Requests"}, headers=hdrs)]})
        client_b = BotApiClient("http://127.0.0.1:8080", ftok, tr_b, 5)
        try:
            client_b.get_updates(0, 5)
            raise AssertionError("expected ApiCallError for 429")
        except ApiCallError as exc:
            assert exc.api_error_code == 429 and exc.retry_after == expected_ra

    # C) 完整主链路：空轮询 → HTTP 200 + ok=false 的 429 → 409 授权删 webhook → 混合批次 3 条处理。
    long_text = "A" * 6000 + "😀" * 2500
    echo_body = f"/cskf {json.dumps({'command': 'echo', 'text': long_text}, ensure_ascii=False)}"
    batch = [
        {"update_id": 100, "channel_post": {"message_id": 10, "chat": {"id": cid}, "text": "/cskf ping"}},
        {"update_id": 101, "message": {"message_id": 11, "chat": {"id": cid},
                                       "from": {"id": uid, "is_bot": False}, "text": "/cskf ping"}},
        {"update_id": 102, "message": {"message_id": 12, "chat": {"id": cid},
                                       "from": {"id": uid, "is_bot": False}, "text": echo_body}},
    ]
    tr_c = ScriptedTransport({
        "getMe": [http_json(200, {"ok": True, "result": {"is_bot": True}})],
        "getUpdates": [
            http_json(200, {"ok": True, "result": []}),
            http_json(200, {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 0",
                            "parameters": {"retry_after": 0}}),
            http_json(409, {"ok": False, "error_code": 409, "description": "Conflict: webhook is active"}),
            http_json(200, {"ok": True, "result": batch}),
        ],
        "getWebhookInfo": [http_json(200, {"ok": True, "result": {"url": "http://127.0.0.1:9/hook"}})],
        "deleteWebhook": [http_json(200, {"ok": True, "result": True})],
        "sendMessage": [http_json(200, {"ok": True, "result": {"message_id": 900 + i}}) for i in range(4)],
    })
    cfg_c = build_config({"mode": "run", "bot_token": ftok, "allow_delete_webhook": True, "long_poll_sec": "5"}, {}, {})
    store_c, sink_c = OffsetStore(None), TaskSink(None)
    final_c = poll_loop(BotApiClient("http://127.0.0.1:8080", ftok, tr_c, 5), cfg_c, store_c, sink_c,
                        sleep_fn=lambda s: None, done_fn=lambda: store_c.memory_next >= 103)
    assert final_c == 103 and store_c.memory_next == 103 and tr_c.pending("getUpdates") == 0
    assert [r["update_id"] for r in sink_c.records] == [101, 102]  # 100 为匿名频道帖只过滤不落盘
    send_calls = [c for c in tr_c.calls if c["url"].endswith("/sendMessage")]
    assert len(send_calls) == 4 and tr_c.pending("sendMessage") == 0
    assert send_calls[0]["json"]["reply_to_message_id"] == 11
    assert [c["json"]["reply_to_message_id"] for c in send_calls[1:]] == [12, 12, 12]
    assert "".join(c["json"]["text"] for c in send_calls[1:]) == long_text
    assert all(len(c["json"]["text"]) <= 4096 and utf16_units(c["json"]["text"]) <= 4096 for c in send_calls)
    assert all(set(c["json"]) == {"chat_id", "text", "reply_to_message_id"} and c["json"]["chat_id"] == cid
               for c in send_calls)
    del_calls = [c for c in tr_c.calls if c["url"].endswith("/deleteWebhook")]
    assert len(del_calls) == 1 and del_calls[0]["json"] == {"drop_pending_updates": False}
    poll_call = next(c for c in tr_c.calls if c["url"].endswith("/getUpdates"))
    assert poll_call["http_method"] == "GET" and poll_call["params"]["timeout"] == 5
    assert poll_call["params"]["allowed_updates"] == '["message","channel_post"]' and "offset" in poll_call["params"]
    # 令牌只在 URL 路径出现，绝不进入查询参数或 JSON 请求体。
    for call in tr_c.calls:
        assert f"/bot{ftok}/" in call["url"]
        assert ftok not in json.dumps(call["params"] or {}) and ftok not in json.dumps(call["json"] or {})

    # D) sendMessage 单片 429 只重发该单片：脚本 2 条响应消费完且返回片数仍为 1。
    tr_d = ScriptedTransport({"sendMessage": [
        http_json(429, {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 0",
                        "parameters": {"retry_after": 0}}),
        http_json(200, {"ok": True, "result": {"message_id": 901}}),
    ]})
    client_d = BotApiClient("http://127.0.0.1:8080", ftok, tr_d, 5)
    assert send_long_text(client_d, cid, "short reply", 12, "0f1e2d3c4b5a6978", sleep_fn=lambda s: None, secret=ftok) == 1
    assert tr_d.pending("sendMessage") == 0

    # E) 启动 getMe 返回 401：按 E_AUTH(4) 立即退出，绝不发出第一次 getUpdates。
    tr_e = ScriptedTransport({"getMe": [http_json(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})],
                              "getUpdates": []})
    expect_card_error(4, "E_AUTH", lambda: poll_loop(
        BotApiClient("http://127.0.0.1:8080", ftok, tr_e, 5), cfg_c, OffsetStore(None), TaskSink(None),
        sleep_fn=lambda s: None))
    assert not any(c["url"].endswith("/getUpdates") for c in tr_e.calls)


def run_selftest() -> None:
    """离线自检入口：捕获全部测试日志到 StringIO 并逐行校验 JSON 格式与脱敏，最后打印 self-check ok。"""
    global LOG_LEVEL_THRESHOLD
    old_threshold = LOG_LEVEL_THRESHOLD
    buf = io.StringIO()
    try:
        # 临时把阈值降到 DEBUG，确保 api.call 与 poll.empty 等 DEBUG 分支也接受脱敏检查。
        LOG_LEVEL_THRESHOLD = 0
        with contextlib.redirect_stderr(buf):
            selftest_helpers()
            selftest_flow()
    finally:
        LOG_LEVEL_THRESHOLD = old_threshold

    raw_logs = buf.getvalue()
    assert "UnitTestFakeSecret_" not in raw_logs
    for line in raw_logs.splitlines():
        # 除已掩码的 /bot*** 外，日志行不允许残留任何 /bot 路径段。
        assert "/bot" not in line.replace("/bot***", "")
        rec = json.loads(line)
        assert isinstance(rec, dict) and rec["component"] == "tgbot"
        assert rec["level"] in LEVEL_NUM and rec["rc"] in (0, 1, 2, 3, 4)
        assert rec["session_id"] == "" and (rec["task_id"] == "" or TID_RE.fullmatch(rec["task_id"]))
        assert isinstance(rec["msg"], str) and len(rec["msg"]) <= 256 and "\n" not in rec["msg"]
        assert rec["ts"].endswith("Z") and len(rec["ts"]) == 24

    emit_log("INFO", "selftest.ok", 0, "offline self-check passed: filter, chunking, 409/429, cursor and redaction")
    print("self-check ok")


def print_usage() -> None:
    """向 stdout 打印命令行用法与三种模式说明；不包含真实地址与凭据。"""
    print(
        "Telegram Bot API polling lab (R-C2X-113, isolated lab only)\n"
        "  --selftest                   offline in-memory check (stdlib only, no disk/network)\n"
        "  --mock                       loopback mock Bot API on 127.0.0.1 + real HTTP client (needs requests)\n"
        "  --run                        poll <TELEGRAM_API_BASE> (token via CSKF_BOT_TOKEN only)\n"
        "  --config <path>              JSON config (CLI > CSKF_* env > JSON > defaults)\n"
        "  --telegram-api-base <url>    Bot API base URL (http allowed only on loopback)\n"
        "  --chat-id <int>              required chat.id\n"
        "  --allowed-user-id <int>      required from.id\n"
        "  --task-prefix <name>         prefix without leading slash (default cskf)\n"
        "  --long-poll-sec <1..50>      getUpdates timeout seconds (default 25)\n"
        "  --state-file <path>          persisted next_offset JSON path\n"
        "  --local-port <1..65535>      mock listen port on 127.0.0.1 (default 8080)\n"
        "  --log-level <level>          DEBUG|INFO|WARN|ERROR\n"
        "  --max-polls <N>              max getUpdates rounds (0 = unlimited for --run, auto for --mock)\n"
        "  --allow-delete-webhook       allow deleteWebhook on 409 for owned test bot\n"
        "  --help                       show this help\n"
        "Note: --bot-token is intentionally unsupported; use CSKF_BOT_TOKEN environment variable."
    )


def main(argv: Optional[list[str]] = None) -> int:
    """程序入口：解析参数并分派模式；统一把异常收敛为 D02 退出码 0–4 且不泄漏令牌。"""
    global LOG_LEVEL_THRESHOLD
    try:
        cli = parse_args(sys.argv[1:] if argv is None else list(argv))
        if cli.get("help"):
            print_usage()
            return EXIT_OK
        # --selftest 不读取磁盘上的 cskf.json，也不受本机环境变量里的旧值干扰。
        if cli.get("mode") == "selftest":
            run_selftest()
            return EXIT_OK

        file_cfg, _ = load_config_file(cli.get("config"), os.environ.get("CSKF_CONFIG"))
        cfg = build_config(cli, file_cfg, os.environ)
        LOG_LEVEL_THRESHOLD = LEVEL_NUM[str(cfg["log_level"])]
        emit_log("INFO", "config.loaded", 0,
                 f"mode={cfg['mode']} base={cfg['telegram_api_base']} long_poll_sec={cfg['long_poll_sec']} "
                 f"log_level={cfg['log_level']} bot_token=***", secret=str(cfg["bot_token"]))
        if cfg["mode"] == "run":
            run_poll_session(cfg)
        else:
            run_mock_session(cfg)
        return EXIT_OK
    except KeyboardInterrupt:
        # 操作员按 Ctrl+C 属于主动停止：已逐条持久化的 offset 保留，退出码按契约返回 0。
        emit_log("WARN", "poll.stop", 0, "interrupted by user; persisted offset kept")
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except AssertionError as exc:
        # 自检断言或脚本桩顺序不符统一归 E_VERIFY(3)，不把断言原文中的潜在数据带进日志。
        emit_log("ERROR", "fatal", EXIT_VERIFY, "self-check assertion failed", err=f"E_VERIFY: {type(exc).__name__}")
        return EXIT_VERIFY
    except Exception as exc:
        # 兜底不打印 str(exc)（requests/OSError 文本可能包含带令牌的完整 URL），只记异常类名。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception", err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    raise SystemExit(main())
```
条件：见卡头前提；`--selftest` 不需要 `requests`、不需要网络与令牌；`--mock` 需要 `requests>=2.32,<3` 与 `<LOCAL_PORT>` 空闲；`--run` 只在已授权靶场对自有测试 bot 运行并须由环境变量注入 `<BOT_TOKEN>`。
检测/噪声：程序启动即产生 Sysmon 1 / 安全日志 4688（`Image`、`CommandLine`，命令行不含令牌）；`--selftest` 只产生 stdout `self-check ok` 与 stderr `selftest.ok`；`--run` 对目标 443 发起 TLS 连接并循环访问 `getUpdates`/`sendMessage`；异常退出写一条 `fatal` JSONL，含 D02 短码与退出码。

## 预期行为与失败分支

正常链路：`--run` 启动后先 `GET .../getMe` 确认 `ok=true` 且 `result.is_bot=true`，随后从 `<STATE_FILE>` 读取上次持久化的 `next_offset`（不存在则从 0 开始），循环发 `GET .../getUpdates`（`timeout=<LONG_POLL_SEC>`、`offset=<NEXT_UPDATE_ID>`、`allowed_updates=["message","channel_post"]`）。授权消息通过三重过滤后先原子写入任务文件，再按 ≤4096 字符/码元分片 `POST .../sendMessage`（每片带 `reply_to_message_id` 指向原消息），全部成功后把 `offset = update_id + 1` 原子写入 `<STATE_FILE>`；下一条更新在下一次轮询前完成该提交。`--mock` 在同一进程 `127.0.0.1` 上提供自建服务端，自动演示 `409 → getWebhookInfo → deleteWebhook → 429(retry_after=1) → 7 条混合 Update → 5 次 sendMessage → offset=5008 确认`，退出前核对所有不变量。

| 场景 | 程序行为 | 退出码 | 短码/日志事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网、不写文件 | 0 | `E_OK` |
| `--selftest` | 纯标准库内存跑通分片、过滤、配置优先级、429/409/401 与脱敏断言；不读写磁盘、不导入 `requests`；stdout 输出 `self-check ok` | 0（断言失败为 3） | `E_OK` / `E_VERIFY`（`selftest.ok` / `fatal`） |
| `--mock` 默认场景 | 仅连 `127.0.0.1:<LOCAL_PORT>`，覆盖全部故障注入与 5 片回传，核对 `next_offset=5008`、3 个任务文件与 3 片可重组后退出 | 0（不变量失败为 3） | `E_OK` / `E_VERIFY`（`mock.done`） |
| `getUpdates` 空数组 `result:[]` | 正常空闲，不记错误、不推进 offset，继续下一轮长轮询 | 持续运行（0 若正常结束） | `E_OK`（DEBUG `poll.empty`） |
| 过滤跳过（chat/from/前缀不符、匿名 `channel_post`、bot 发送者） | 不落任务文件、不发 `sendMessage`，游标允许越过该 `update_id` | 持续运行 | `task.filtered`（INFO） |
| 授权用户发送格式非法任务（坏 JSON、未知 `command`、`text` 超 12000 字符） | 落盘 `status="rejected"` 记录并回 `CSKF-LAB REJECT` 1 片，成功后推进游标，避免毒丸阻塞 | 持续运行（回传失败除外） | `task.rejected`（WARN，rc=1） |
| 长 `echo` 结果超过 4096 | 拆成多片，每片 `reply_to_message_id` 都指向原消息；中途崩溃后重取该 update 会整组重发（at-least-once） | 持续运行 | `result.sent`（多行 part=1/N…N/N） |
| 网络断开、读取超时或 HTTP 5xx（含回传阶段） | 不推进失败项游标；指数退避 `2、4、8、16、30、30…` 秒；连续 8 次仍失败退出 | 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL`（`poll.backoff` → `fatal`） |
| HTTP 429 或 HTTP 200 + `ok=false` + `error_code=429` | 读取 `parameters.retry_after`（缺失回退 `Retry-After` 头，再缺省 5 秒）退避并保留脱敏 `description`；`getUpdates` 连续 30 轮或 `sendMessage` 单片连续 10 次未恢复则退出 | 2（恢复则继续运行） | `E_RATE_LIMIT`（`poll.rate_limited` / `result.rate_limited`） |
| HTTP 409 webhook 冲突，`getWebhookInfo` 返回 `url` 非空 | 默认不删除、不改 offset，报错退出 2；给出 `--allow-delete-webhook`（或 `--mock`）时调用 `deleteWebhook`（`drop_pending_updates=false`）后重试；连续 5 次仍冲突退出 2 | 2 | `E_NET`（`webhook.conflict` / `webhook.deleted`） |
| HTTP 409 但 `getWebhookInfo` 返回 `url` 为空 | 说明 409 可能来自其他并发 `getUpdates` 消费者；不调用 `deleteWebhook`，退避 1 秒后重试（超 5 次仍冲突退出 2） | 2（恢复则继续运行） | `E_NET`（`webhook.conflict`） |
| 启动 `getMe` 返回 401 / 403 / 404，或 `result.is_bot != true` | 启动自检失败，不进入 `getUpdates`：401 → 4 `E_AUTH`，403 → 4 `E_PERM`，404 → 1 `E_NOT_FOUND`，`is_bot` 非真 → 3 `E_VERIFY` | 4 / 4 / 1 / 3 | `E_AUTH` / `E_PERM` / `E_NOT_FOUND` / `E_VERIFY`（`fatal`） |
| `sendMessage` 返回 403（bot 被踢出群或禁止发言） | 回传权限失败为确定性错误，游标不越过该消息，终止轮询 | 4 | `E_PERM`（`fatal`） |
| `<STATE_FILE>` 已存在但损坏、非 JSON 或 `next_offset` 为负/非整数 | 启动读取时拒绝，绝不静默归零重放旧任务 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 任务文件或 `<STATE_FILE>` 写入/读取被拒（`PermissionError`） | 写游标发生在回传成功后；写任务失败在回传前终止，游标不变 | 4 | `E_PERM`（`fatal`） |
| 配置文件错误（显式路径不存在、BOM、重复键、`NaN`、非 UTF-8、超 1 MiB）或字段格式越界 | 发起网络连接前终止：语法/编码类 `E_JSON(3)`，类型解析类 `E_VERIFY(3)`，格式/范围/缺失类 `E_ARG(1)` | 3 或 1 | `E_JSON` / `E_VERIFY` / `E_ARG`（`fatal`） |
| TLS 证书不受信任或主机名不匹配（`<TELEGRAM_API_BASE>` 为 HTTPS） | `requests` 抛出 SSL 相关异常被归为网络类，不降级为 `verify=False`；连续 8 次退避后退出 | 2 | `E_NET` / `E_TIMEOUT`（`poll.backoff` → `fatal`） |
| `--mock` 的 `<LOCAL_PORT>` 被占用或绑定被拒 | mock 启动前终止，客户端不发出外部请求 | 4 | `E_PERM`（`fatal`） |
| `--run` 缺少 `requests` 包 | 实例化 `RequestsTransport` 时延迟导入失败，不发请求 | 3 | `E_VERIFY`（`fatal`） |
| 运行中收到 Ctrl+C | 中断当前等待（含 ≤2 秒分片退避），保留最后一次已持久化 `next_offset` 退出 | 0 | `E_OK`（`poll.stop`） |

## 对应检测观测

以下观测点面向防守方，按 R-C2X-113 清单与 D02/D03/D04 口径整理；本卡证据状态为 `文档核对`，未在实机采集事件，具体规则名与阈值**写卡时回填**。在真实环境中，Bot API 客户端与大量合法运维机器人、CI 通知脚本和 Telegram 官方客户端共用同一 SaaS 基础设施，任何单点指标（如「访问 443」「长连接」）都不能单独定性，须结合路径（解密后）、周期、进程身份与令牌位置综合判断。

### 1. 出站 TLS/SNI 与约 25 秒一轮的长连接（未解密视角）

- **目的与 SNI**：真实 Bot API 验证出站走 TCP/443，TLS ClientHello 带目标域 SNI（具体域名由靶场在获准环境显式配置，本卡不写真实域名）；回环 `--mock` 为明文 HTTP 且只连 `127.0.0.1`，不产生外部 SNI。Python `requests`（底层 urllib3/OpenSSL）的 TLS 指纹（JA3/JA4、密码套件顺序、扩展列表）不同于 Chrome/浏览器客户端，可用 JA4/JA3 聚合同一主机上非浏览器的 HTTPS 客户端；证书指纹与库版本相关，不作为唯一判据。Zeek `ssl.log` 关注 `server_name`、`version`、`cipher`、`ja3`/`ja4`（取决于 Zeek 版本与脚本启用情况），字段说明见 [Zeek 日志 README](../../../Zeek日志/README.md)。
- **长连接时长与字节形态**：客户端默认复用 `requests.Session` TCP/TLS 连接池，且读取超时为 `<LONG_POLL_SEC> + 15`（默认 40 秒）大于服务端长轮询 `timeout`（默认 25 秒），因此一次空闲轮询在链路上表现为**请求发出后约 25 秒服务端才返回小包**（`{"ok":true,"result":[]}` 数十至百余字节）。`offset` 不带新消息时不产生 `sendMessage` 上行，单轮上下行字节数很小且对称稳定；任务下发与回传轮次则会出现下行 Update JSON 增大与紧随的多次 `sendMessage` 上行。
- **代理/出口空闲超时导致的差异**：若 NAT 会话超时、企业代理或出口防火墙的空闲超时小于 25 秒，连接会在服务端正常应答前被切断，客户端随后重连，观测特征从「单连接挂起约 25 秒」变成「约 20–30 秒间隔的反复新建 TLS 连接」（此时伴随新的 TCP SYN 与 TLS 握手，SNI 重复出现）。Zeek `conn.log` 可用 `duration`、`orig_bytes`、`resp_bytes`、`conn_state` 与固定目的 IP:443 聚合观察连接周期分布，参考 [Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)。`conn_state` 若大量出现 `RSTR`/`S1` 超时截断而非正常 `SF`，提示中间链路超时过短。阈值与周期规则**写卡时回填**。

### 2. `getUpdates`/`sendMessage` 路径与周期（受控 TLS 代理/出口日志视角）

- **可见前提**：HTTP 路径与 JSON 请求体在 TLS 内传输。纯边界 PCAP（无密钥/解密）看不到 `/bot.../getUpdates` 字样；只有在**受控 TLS 解密代理**（企业 SSL 检查、靶场反向代理、自部署本地 Bot API Server 访问日志或客户端侧受控日志）下才能看到路径与方法。本卡不提供关闭证书校验的开关，代理做 TLS 解密时须使用客户端信任的测试 CA 证书。
- **解密后的请求特征**：
  - 轮询：`GET /bot<TOKEN>/getUpdates?timeout=25&offset=<单调递增整数>&allowed_updates=%5B%22message%22%2C%22channel_post%22%5D`。URL 编码随客户端编码方式略有差异，但 `timeout=`、`offset=` 与 `allowed_updates` 三键组合、`offset` 逐批递增、`timeout` 固定在 1–50（典型 25）是强结构线索。
  - 回传：`POST /bot<TOKEN>/sendMessage`，`Content-Type: application/json`，体仅含 `chat_id`、`text`、`reply_to_message_id` 三个键（无 `parse_mode`）。一条长结果被拆成 2–3 个间隔极短（毫秒级）的 `POST .../sendMessage`，且 `reply_to_message_id` 完全相同、`chat_id` 固定，是「引用回复分片回传」的高辨识行为。
  - 启动与异常端点：进程启动后立即出现一次 `getMe`；409 后出现 `getWebhookInfo` 及可能的 `deleteWebhook`（`{"drop_pending_updates":false}`）。`getMe` → 周期性 `getUpdates` → 间歇性 `sendMessage` 的路径序列本身即可与普通浏览/管理 API 区分。
- **User-Agent**：本卡显式设为 `cskf-telegram-lab/1.0` 以便靶场归因；真实攻击者或第三方库常保留 `python-requests/2.32.x`、`TelegramBotAPI/...` 或任意自定义 UA，UA 可任意伪造，只作辅助过滤条件。Zeek `http.log` 字段（`method`、`uri`、`host`、`user_agent`、`status_code`、`request_body_len`、`response_body_len`）用法见 [ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)。注意 `uri` 字段在解密流量里含 `/bot<TOKEN>/` 凭据段，**SIEM/代理日志入库前必须对 `/bot<段>/` 做脱敏与访问控制**（公共约定第 4.3 节同样要求 URL 去令牌）。

### 3. 429、409 与异常重试观测

- **429 限流**：TLS 解密后可看到响应 `{"ok":false,"error_code":429,"description":"Too Many Requests: retry after N","parameters":{"retry_after":N}}` 及可选 `Retry-After` 响应头；客户端随后静默等待约 `N` 秒再重发同一 `offset` 的 `getUpdates`（期间没有新 offset 推进）。本卡自产日志对应 `poll.rate_limited`（`rc=2`、`E_RATE_LIMIT`）与 `result.rate_limited`。在受控代理统计里表现为 `status_code=429` 伴随紧接一段退避窗口的同方法重试。
- **409 冲突**：响应 `description` 含 `Conflict: can't use getUpdates method while webhook is active`（或与其他轮询实例冲突）；紧随其后的 `getWebhookInfo` 与（若授权）`deleteWebhook` 是明确的处置序列。未授权时本卡只重试 `getWebhookInfo` 后退避或直接退出，不会在未授权状态下自动清除 webhook。若两个进程共用同一测试 bot token 同时跑 `getUpdates`（一方还设了 webhook），出口会出现双来源（或多实例）交替 `getUpdates` 与反复 409。
- **异常重试与 401/5xx**：令牌吊销后 `getMe`/`getUpdates` 返回 401（`description` 为 `Unauthorized`），本卡启动即退不进入重试风暴；若运行期令牌被吊销或会话被踢出，则出现 `sendMessage` 401/403 后进程停止。网络抖动与 5xx 使轮询间隔从规律的约 25 秒变为 2/4/8/16/30 秒指数退避尖峰（本卡 `poll.backoff` 日志可逐次对齐）。SIGKILL 或主机睡眠恢复后，若 `<STATE_FILE>` 未推进到最新 update，客户端重启会带旧 `offset` 重新拉取并产生重复 `sendMessage` 回复（at-least-once 的可观测重复）。以上规则条件与阈值**写卡时回填**。

### 4. Bot token 在进程环境/内存中的访问与主机侧遥测

- **环境变量与进程访问**：本卡通过 `CSKF_BOT_TOKEN` 注入令牌。攻击视角与授权测试视角下，令牌都会驻留在 Python 进程的环境块与堆内存（`BotApiClient._token`、`_call` 局部 `url` 字符串、`requests` PreparedRequest 对象）中，且 URL 形态固定为 `/bot<token>/<method>`，内存 dump 可用正则 `\d{5,16}:[A-Za-z0-9_-]{20,64}` 或路径前缀 `/bot` 检索。防守观测手段：Linux `auditd` 对 `/proc/<pid>/environ` 的 `openat` 读取监控或 `ptrace` 系统调用审计（关注非调试器父进程读取 Python 进程环境）、EDR 的进程内存读取事件；Windows 上读取其他进程内存对应 Sysmon 10（ProcessAccess，`GrantedAccess` 如 `0x1010`/`0x1410`）或 ETW-TI `OpenProcess` 遥测——具体字段取决于 EDR 与 ETW provider 版本。
- **命令行与进程创建**：本卡故意禁止 `--bot-token`，因此正常情况下 Sysmon 1（ProcessCreate）与安全日志 4688 的 `CommandLine` 只含脚本路径、`--config`、ID 与 `long_poll_sec` 等，**不含令牌**。若审计看到命令行里直接出现 `/bot` 或 `数字:密钥` 形态参数（例如其他脚本用 curl 调 Bot API），应优先判读为凭据暴露风险并轮换令牌；同时 curl 命令行拉取 `getUpdates` 也是靶场常见的对照行为。
- **磁盘与文件事件**：`<STATE_FILE>`（JSON `{"next_offset": ...}`）与 `<stem>-tasks/update-*.json` 的创建、`.tmp` 临时文件写入后原子重命名对应 Sysmon 11（FileCreate，注意 Sysmon 11 记录最终文件名与部分临时名）与 Linux auditd `openat`/`rename` 监控。`<STATE_FILE>` 与任务文件**不含令牌**，但若操作员把 `bot_token` 填进未入库的 `cskf.json`，该 JSON 文件即为明文凭据落盘点，EDR 文件内容扫描与备份都可能采集到。Sysmon 3（Network Connect）在真实出站时可记录 `Image` 为 `python.exe`/`python3` 连 `DestinationPort=443`、`DestinationIp` 为目标地址（回环 `127.0.0.1` 连接默认常被 Sysmon 配置排除，实验回环连接需在靶场单独核对过滤规则）；Sysmon 22（DnsQuery）记录目标 API 域名解析。采集配置与字段以 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 和目标平台 Sysmon manifest 为准。
- **综合关联与误报**：高置信狩猎思路是「Python/非浏览器进程 + 443 长连接或约 25 秒周期 + 解密代理下 `/bot*/getUpdates` 与 `/bot*/sendMessage` 配对 + `offset` 单调递增与 `reply_to_message_id` 聚集 + 环境变量或内存中的 bot token」。常见误报：企业内部合法的 Telegram 通知/审批机器人（同样轮询同一 API）、运维监控脚本用 `curl` 定时调 `getUpdates`（`curl` UA 且常伴固定 `timeout=0` 短轮询）、Telegram 官方桌面/移动客户端（长连接但走 MTProto 专用端口或不同 TLS 栈/路径，不走 `/bot<TOKEN>/getUpdates`）。排查时应先排除白名单运维机器人来源 IP 与固定脚本路径，再对未知 Python 进程做代理侧路径核实。
- **ATT&CK 与库内检测资料回填**：对应 `T1102.002`（Web Service: Bidirectional Communication，借助第三方 SaaS Bot 会话在同一通道完成指令下发与结果回传）与 `T1071.001`（Application Layer Protocol: Web Protocols，HTTPS/443 上的 REST GET/POST 轮询与回传），编号与名称出处见文末官方表。库内衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（TLS/HTTP 指纹与周期信标方法）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（代理/Zeek 字段到规则映射）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（SaaS 审计面与停止边界）、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（代理与进程规则编写参考）。本卡目前没有专属入库 Sigma/Suricata 规则，专用规则 ID 与阈值**写卡时回填**；相近 SaaS 信箱通道对照见 [云SaaS轮询](../channel/云SaaS轮询.md) 与 [Discord网关与Webhook通道](Discord网关与Webhook通道.md)。

## 清理与回滚

本卡编写过程未运行 `--run`/`--mock`、未创建 bot、未写本地状态文件；以下步骤供读者在隔离靶场实际执行后回滚。本卡不执行 shell 命令、不改注册表、不建服务或计划任务，系统改动面仅限于运行目录文件、临时环境变量、网络连接及测试 bot 自身的 webhook/令牌状态。

1. **停止进程并核对回环端口**：`--run` 或 `--mock` 终端按 `Ctrl+C`（程序捕获后以退出码 0 结束并保留 `<STATE_FILE>`）；核对自建进程已退出（Linux `pgrep -af telegram_bot_poll.py`，只结束自己启动的进程；Windows 核对任务管理器或 `Get-CimInstance Win32_Process -Filter "Name like 'python%'"` 的命令行）。复验 mock 端口不再监听：`ss -ltnp | grep ':<LOCAL_PORT> '`（Linux）或 `netstat -ano | findstr ":<LOCAL_PORT>"`（Windows）应无 `127.0.0.1:<LOCAL_PORT>` 的 LISTEN 项。
2. **清理本地状态、任务与临时配置**：确认路径确属本次实验后，删除 `<STATE_FILE>` 及其同级 `<stem>-tasks/` 目录（例如默认的 `./state/telegram-offset.json` 与 `./state/telegram-offset-tasks/`，或整个临时实验目录 `./state`）。若下次实验想验证全新游标，必须先删旧 `<STATE_FILE>`，否则会从上次的 `next_offset` 续传。一并删除未入库的临时 `cskf.json`、`python3 -m py_compile` 生成的 `__pycache__/`、调用方重定向的 `stderr` 日志文件，以及任何包含未脱敏 `/bot<TOKEN>/` 路径的抓包或代理导出副本（抓包副本不提交仓库）。
3. **清理会话环境变量**：只清理当前测试 shell 内临时设置的变量，不写入用户级/系统级持久环境变量：
   - Bash：`unset CSKF_BOT_TOKEN CSKF_TELEGRAM_API_BASE CSKF_CHAT_ID CSKF_ALLOWED_USER_ID CSKF_TASK_PREFIX CSKF_LONG_POLL_SEC CSKF_STATE_FILE CSKF_CONFIG CSKF_LOCAL_PORT CSKF_LOG_LEVEL`
   - PowerShell（当前会话逐个清除）：`Remove-Item Env:CSKF_BOT_TOKEN,Env:CSKF_TELEGRAM_API_BASE,Env:CSKF_CHAT_ID,Env:CSKF_ALLOWED_USER_ID,Env:CSKF_TASK_PREFIX,Env:CSKF_LONG_POLL_SEC,Env:CSKF_STATE_FILE,Env:CSKF_CONFIG,Env:CSKF_LOCAL_PORT,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`
   - 复验：`env | grep '^CSKF_'`（Bash）或 `Get-ChildItem Env:CSKF_*`（PowerShell）确认无残留。
4. **测试 Bot 侧回滚与令牌吊销**：若实验中执行过 `--allow-delete-webhook`（或 mock 外的 `deleteWebhook`），测试 bot 的 webhook 已被移除且 `drop_pending_updates=false` 保留了队列；若靶场前该 bot 有专用 webhook，需要管理员按原备份重新设置（本卡不自动恢复旧 webhook URL），实验结束后建议直接在 BotFather 撤销/轮换测试 bot 的 `<BOT_TOKEN>` 并废弃旧令牌。把测试 bot 移出非专用测试群（或删除专用测试群/频道）、恢复 privacy mode 默认设置、清理测试私聊/群中的 `/cskf` 任务与回执消息；若有临时设置的其他 bot 命令菜单，一并核对恢复。
5. **代理、证书与快照回滚**：若为观察 `getUpdates`/`sendMessage` 路径在受控 TLS 代理上启用了 SSL 解密或向测试环境信任库导入了自签测试 CA，实验结束后导出备份恢复代理策略与系统/会话信任库，删除临时测试 CA 私钥与证书副本；若配置了 `HTTPS_PROXY`/`HTTP_PROXY` 环境变量，清理对应会话变量。靶场为一次性虚拟机时，直接恢复快照可一次性覆盖所有文件、证书与网络设置，再用 `python3 telegram_bot_poll.py --selftest` 验证脚本本身可离线运行（退出 0、输出 `self-check ok`）。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头 7 字段、分段、构建/校验与收尾四节约定）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段与脱敏、退出码 0–4 与错误短码、依赖版本基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-113 需求行；本次按限制只写卡文件，未改 README 与交接表）。
- 对照卡与隔离约定：[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)、[云SaaS轮询.md](../channel/云SaaS轮询.md)、[Discord网关与Webhook通道](Discord网关与Webhook通道.md)（同目录 R-C2X-114，令牌脱敏与 ATT&CK 写法对照）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 检测衔接：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [Zeek 连接方向与计数说明](../../../Zeek日志/Zeek连接方向与计数/说明.md)。以上库内链接均用于方法与字段对照，不代表已有 Telegram 专用成品规则。

### 官方文档与标准（静态核对，整理日期 2026-12-23）

本卡依据 R-C2X-113 交接契约、Bot API 公开接口语义与下列公开文档静态核对；编写时未联网抓取新页面快照、未注册 Bot、未实测调用，页面具体版本号以官方站点当前发布为准。

| 标题 | 发布者 | 原始地址 | 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| Telegram Bot API | Telegram | <https://core.telegram.org/bots/api> | `getMe`、`getUpdates`（`offset`/`limit`/`timeout`/`allowed_updates`）、`sendMessage`（1–4096 字符、`reply_to_message_id`/`reply_parameters`）、`getWebhookInfo`、`deleteWebhook`（`drop_pending_updates`）、`Update`/`Message` 的 `chat.id`/`from.id`/`is_bot`、`ok`/`error_code`/`description`/`parameters.retry_after` 信封与 409/429 语义 | 文档以官方站点条款为准（仅引用接口事实，未复制文档正文） |
| Python 3.11 Documentation | Python Software Foundation | <https://docs.python.org/3.11/> | `http.server`（`ThreadingHTTPServer`、`log_message` 默认行为）、`json`（`object_pairs_hook`/`parse_constant`）、`urllib.parse`、`pathlib`/`os.replace` | PSF License |
| Requests Documentation | Python Software Foundation / Kenneth Reitz 等 | <https://requests.readthedocs.io/> | `Session` 连接池复用、`timeout=(connect, read)` 元组、`allow_redirects=False`、`verify=True`、异常类层次（异常字符串含 URL 的风险） | Apache-2.0 |
| RFC 8259 / RFC 9110 / RFC 6585 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法（禁 `NaN`/注释/BOM 处理参考）、HTTP 状态码语义、429 Too Many Requests 与 `Retry-After` | IETF Trust 相关许可（仅引用标准编号与事实） |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication；T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1102/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | 双向 Web 服务通信与 Web 协议承载的 technique 编号与名称 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。`requests` 作为外部依赖以其原许可 Apache-2.0 使用，本卡未复制或并入其源码；Telegram、Bot API 方法名、Python、MITRE ATT&CK 编号与 RFC 编号归各自发布方所有，仅作出处标注与协议事实说明。卡内所有地址仅为 `127.0.0.1` 回环与 `10.0.0.5` 私网校验反例，所有 `chat_id`/`from.id`/`message_id`/`update_id` 均为合成示意整数，令牌字符串为测试断言用的虚构格式样例或运行时哈希派生值，不含真实域名、公网 IP、令牌、密钥与凭据。
取得日期：2026-12-23。




