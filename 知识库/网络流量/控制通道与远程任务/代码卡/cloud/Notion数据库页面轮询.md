# Notion API 页面/数据库轮询通道（R-C2X-118）
语言/运行时：Python 3.11+（单文件 `notion_poll.py`；`--selftest`、`--mock`、`--run` 均只用标准库） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；自建 mock 仅绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库（`urllib.request`、`http.server`、`ssl`、`json`、`hashlib`、`email.utils`、`pathlib` 等）；无第三方包依赖；配置语法可用 `jq` 1.7+ 校验 ｜ 前提与权限：仅已授权隔离靶场与专用 Notion 测试工作区/测试数据库/测试页面（工作区只放测试数据）；内部集成令牌 `<NOTION_TOKEN>` 仅放环境变量（`NOTION_TOKEN` 或 `CSKF_NOTION_TOKEN`），只把 `<DATABASE_ID>` 或 `<PAGE_ID>` 分享给集成，集成能力仅 Read content、Update content、Insert content；真实 API 验证出站 TCP/443 到获准 Notion API（默认 `<NOTION_API_BASE>` 指向 `http://127.0.0.1` 回环 mock）；对 `<STATE_FILE>` 所在目录有读写权限 ｜ 动作：数据库分支按 `<POLL_INTERVAL>` 循环 `POST <NOTION_API_BASE>/v1/databases/<DATABASE_ID>/query`（头 `Authorization: Bearer <NOTION_TOKEN>`、`Notion-Version: 2022-06-28`，体按状态 `<TASK_STATUS_PENDING>` 过滤、`last_edited_time` 升序、`page_size=10`，按 `start_cursor`/`has_more` 翻页并记录 `next_cursor`）→ 解析页面属性 `task_id`、`op`、`args` → `PATCH /v1/pages/<PAGE_ID>` 标 `<TASK_STATUS_RUNNING>` → 教学执行 → `PATCH /v1/blocks/<PAGE_ID>/children` 追加结果代码块 → 再 `PATCH /v1/pages/<PAGE_ID>` 标 `<TASK_STATUS_DONE>` 或错误态 `<ERROR>`；纯页面分支轮询 `GET /v1/pages/<PAGE_ID>` 的 `last_edited_time`，变化时才拉 `GET /v1/blocks/<PAGE_ID>/children?page_size=100`；全程总速率不超过 3 请求/秒，429 读 `Retry-After`，409 重读后重试 ｜ 占位符：`<NOTION_API_BASE>`、`<NOTION_TOKEN>`、`<DATABASE_ID>`、`<PAGE_ID>`、`<TASK_STATUS_PENDING>`、`<TASK_STATUS_RUNNING>`、`<TASK_STATUS_DONE>`、`<POLL_INTERVAL>`、`<STATE_FILE>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-118 的单文件 Python 实现，源文件保存为 `notion_poll.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权隔离靶场学习者。它完整演示「第三方云文档 SaaS 作为双向控制通道」的两种常见组织方式：一是用**数据库行**当任务队列（状态列充当任务生命周期状态机，页面属性携带任务参数，页面正文代码块回传结果），二是用**单个页面正文**当任务信箱（靠 `last_edited_time` 变化检测外部写入，再拉取页面子块）。代码刻意保留真实的协议语义——`Notion-Version` 版本头、Bearer 集成令牌、分页游标、`rich_text` 2000 字符上限、平均速率限制、429 `Retry-After` 与 409 并发冲突——便于在受控代理、出口日志、主机遥测与 Notion 工作区审计中逐项核对观测特征。

边界与安全约束：

- **默认只触达本机回环。** `<NOTION_API_BASE>` 默认 `http://127.0.0.1:8080`，源码与配置示例不写真实 Notion API 域名、公网 IP、真实集成令牌或外部服务地址；明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost`，非回环主机强制 `https`（真实测试工作区验证时由测试方在获准环境显式把 `<NOTION_API_BASE>` 设为 HTTPS 基址，对应出站 TCP/443）。`--mock` 强制客户端基址指向本进程在 `127.0.0.1:<LOCAL_PORT>` 启动的自建 mock 服务，不访问任何外部网络。
- **令牌只走环境变量，不进命令行、URL 与 JSON。** `<NOTION_TOKEN>` 只从 `NOTION_TOKEN`（优先）或 D02 风格别名 `CSKF_NOTION_TOKEN` 环境变量读取；显式拒绝 `--notion-token` 命令行参数，配置文件中出现非空 `notion_token` 也直接拒绝（退出 1 `E_ARG`），避免凭据进入进程命令行（Sysmon 1 / 安全日志 4688）或落盘。日志、异常与 `err` 字段统一把令牌原文、`secret_...`/`ntn_...` 形态串与 `Bearer ...` 头值替换为 `***`。HTTP 客户端禁用自动重定向，防止 Bearer 头被跨源重定向带走；HTTPS 固定使用 `ssl.create_default_context()` 校验证书链与主机名，不提供 `verify=False` 或 `<INSECURE>` 降级开关。
- **最小权限与最小分享范围。** 真实测试工作区只需为内部集成开启 **Read content、Update content、Insert content** 三项能力，不开启用户信息读取或工作区管理类能力；只在测试数据库或测试页面的 Connections 中把该集成分享给 `<DATABASE_ID>` 或 `<PAGE_ID>`，不把整个工作区或其他无关页面分享给集成。测试工作区与页面中只放合成测试数据。
- **不执行系统命令。** `op` 严格白名单只允许教学用的 `ping`（返回 `pong`）与 `echo`（回显 `args` 文本，截断到 8192 字符）；代码中不导入 `subprocess`、不调用 `os.system`/`eval`/`exec`，不解析或运行任何 shell 命令。任务与结果只是 Notion 页面属性、状态选项和 `language="plain text"` 的代码块文本。
- **证据状态为 `文档核对`。** 本文按 Notion API `2022-06-28` 公开接口语义、D02 约定与 Python 3.11 标准库文档静态编写核对；编写过程未联网抓取 Notion 文档新快照、未注册真实 Notion 工作区或集成、未连接真实 Notion API、未执行 `--run`/`--mock`/`--selftest`，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线自检与回环 mock 验证方法。

本卡不使用自研 D03 信封或 D04 `/poll`、`/result` 接口：载荷结构就是 Notion API 自身的 database/page/block JSON 对象，仅配置四层注入、JSON Lines 日志、退出码与错误短码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头与分段格式沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。云通道的测试账号、最小权限、限流与吊销要求在本卡「用途与边界」「调用链关键约定」与「清理与回滚」中落实（对应 D13 云信标与 SaaS 套件配方的目标，D13 独立文档尚未入库）。同目录对照卡：[TelegramBot轮询通道](TelegramBot轮询通道.md)、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)、[Discord网关与Webhook通道](Discord网关与Webhook通道.md)，以及通用 [云SaaS轮询](../channel/云SaaS轮询.md) 与 [控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **请求头与 API 版本固定。** 所有请求（含 GET、POST、PATCH）都携带 `Authorization: Bearer <NOTION_TOKEN>` 与 `Notion-Version: 2022-06-28`，带请求体时另带 `Content-Type: application/json`。`2022-06-28` 是清单指定的稳定版本，该版本下数据库状态列类型为 `status`，查询过滤与页面属性更新默认写 `status: {...}` 结构；若目标列实为 `select`（下拉单选），用本卡自有参数 `--status-type select` 切换过滤键与写入键为 `select`，不要混用导致 400 `validation_error`。令牌只放在 `Authorization` 头而不在 URL 路径里，因此 TLS 终止后的反向代理访问日志默认不会因路径泄漏令牌，但请求头若被完整记录（如调试代理 dump 全部 headers）仍会泄漏——采集侧必须对 `Authorization` 脱敏。
2. **数据库 query 请求体与 `page_size=10`。** `POST <NOTION_API_BASE>/v1/databases/<DATABASE_ID>/query` 体固定含三部分：`filter` 为 `{"property": "<状态列名>", "status": {"equals": "<TASK_STATUS_PENDING>"}}`（`--status-type select` 时内层键换为 `select`），`sorts` 为 `[{"timestamp": "last_edited_time", "direction": "ascending"}]`，`page_size` 固定为 `10`（Notion API 允许 1–100，本卡按清单锁死 10，便于观测固定批次大小）。状态列名默认 `Status`，可用 `--status-property` 指定为工作区测试库实际列名（如 `状态`）；`<TASK_STATUS_PENDING>` 等状态选项名必须与数据库 schema 中**已存在**的选项名完全一致，不存在时 Notion 返回 400 `validation_error` 而不是自动创建选项。
3. **`start_cursor`/`has_more`/`next_cursor` 翻页与记录。** 响应 `results` 为页面数组，`has_more` 为布尔值，`next_cursor` 为字符串或 `null`。只要 `has_more` 为真，就把本轮响应的 `next_cursor` 作为下一次请求体的 `start_cursor` 继续拉取，直到 `has_more=false` 后传 `null`；若出现 `has_more=true` 但 `next_cursor` 为空/缺失，属于协议矛盾，按退出 3 `E_VERIFY` 中止而不是死循环重发。`next_cursor` 是不透明分页游标（常见形态为 UUID），本卡把它写入 `<STATE_FILE>` 的 `next_cursor` 字段并在 `query.batch` 日志 `msg` 中原样记录。注意：它是**单次查询结果集内部**的游标，不是跨轮增量水位（不像邮件 deltaLink 或 Telegram offset），新一轮轮询必须重新从 `start_cursor` 缺省的第一页查起，否则可能漏掉上一轮之后新投递且排在游标之前的任务；`<STATE_FILE>` 中的 `next_cursor` 主要用于排查「上一次翻页进行到哪一页/中断在哪页」。
4. **边翻页边改 `last_edited_time` 会推挤游标（关键易错点）。** 清单指定按 `last_edited_time` **升序**排序，而对某行执行 `PATCH` 标 `<RUNNING>` 会更新该行的 `last_edited_time`、把它从 `<PENDING>` 过滤集中移除并把它推向排序末尾。如果「拉一页就立即改这 10 行的状态，再用旧 `next_cursor` 拉下一页」，依赖实时过滤/偏移的服务端可能跳过部分任务或返回错位游标。本卡 `poll_db_once` 采用**先翻页收齐本轮快照、再逐个处理**的两阶段顺序：阶段一只做 query 翻页（不改任何页面属性），把全部 `results` 收集并按页面 `id` 去重，每页把 `next_cursor` 持久化到 `<STATE_FILE>`；阶段二才对收齐的任务列表逐个执行「RUNNING → 执行 → 追加结果 → DONE/ERROR」。这样排序字段在处理期间不变，翻页游标稳定，且每轮查询上限 100 页防止异常服务端无限 `has_more=true`。
5. **数据库分支 `<PAGE_ID>` 与 `<ERROR>` 的落点。** 清单中 `PATCH /v1/pages/<PAGE_ID>` 与 `PATCH /v1/blocks/<PAGE_ID>/children` 在数据库分支里的 `<PAGE_ID>` 指 **query 返回的每一个任务页面自身的 `id`**（即 `results[].id`，代码变量 `pid`），不是固定配置的那一个 `<PAGE_ID>`；配置里的 `<PAGE_ID>` 供纯页面分支使用。状态流转顺序严格为 `<TASK_STATUS_PENDING>`（查询条件）→ `<TASK_STATUS_RUNNING>`（认领）→ 执行与追加结果代码块 → 成功标 `<TASK_STATUS_DONE>`，教学执行被拒绝（如不支持的 `op`）或结果追加失败时标错误态 `<ERROR>`。因清单只给出三个状态占位符，`<ERROR>` 的具体选项名由本卡自有参数 `--error-status`（JSON `error_status`、环境变量 `CSKF_ERROR_STATUS`，默认 `Error`）给出，同样要求预先在测试库状态列中建好该选项。若客户端在标 `<RUNNING>` 之后崩溃，该行会停留在 `<RUNNING>` 而不再被 `<PENDING>` 查询捞到——这是基于状态机认领的固有恢复边界，需靶场管理员按超时阈值（如 `last_edited_time` 超过若干周期未变）人工改回 `<PENDING>` 重投，本卡不自动重抢 Running 任务以免双跑。
6. **独立页面不能写数据库 `status` 属性。** 纯页面分支的 `<PAGE_ID>` 通常是一个独立分享页面（不属于数据库），它没有数据库 schema 里的 `Status` 属性；对其 `PATCH /v1/pages/<PAGE_ID>` 发送 `properties` 状态字段会被拒绝。因此纯页面分支只调用 `GET /v1/pages/<PAGE_ID>`、`GET /v1/blocks/<PAGE_ID>/children?page_size=100` 与追加结果 code 块的 `PATCH /v1/blocks/<PAGE_ID>/children`，**不修改页面状态属性**，任务完成与否只通过结果代码块和本地 `<STATE_FILE>` 表达。
7. **页面属性解析与 D02 日志 `task_id` 映射。** 清单要求解析 `task_id`、`op`、`args` 三个页面属性。Notion 属性值按 `type` 分派提取文本：`title`/`rich_text` 拼接其数组元素的 `plain_text`（缺省回退 `text.content`），`select`/`status` 取 `.name`，`number` 转十进制字符串。`task_id` 若是 16 位小写十六进制（`^[0-9a-f]{16}$`）直接填入 D02 日志 `task_id` 字段；若是业务可读字符串（如 `T-1001`），Notion 结果块里保留清洗后的原标识，而 D02 日志 `task_id` 用其 UTF-8 字节 SHA-256 的前 16 位十六进制，满足 D02 第 4.1 节格式约束。用于结果块 `CSKF-RESULT task_id=<值>` 标记的 `task_id` 只允许 `[A-Za-z0-9_.:-]` 且 ≤64 字符（防换行注入破坏结果块首行格式），不合法的 `task_id` 回退为页面 `id` 哈希派生值。
8. **追加结果代码块与 `rich_text` 2000 字符上限。** 结果通过 `PATCH /v1/blocks/<PAGE_ID>/children`（Notion 追加子块使用 HTTP `PATCH` 而非 `POST`）写入 `type: "code"` 块，结构为 `{"object":"block","type":"code","code":{"rich_text":[{"type":"text","text":{"content":...}}],"language":"plain text"}}`。易错点有三：① 单个 `rich_text` 元素的 `text.content` 上限为 **2000 字符**，超限返回 400；本卡把结果全文切成 ≤2000 字符的片段放进同一个 code 块的多个 `rich_text` 元素（每块最多 100 个元素，8192 字符的教学回显最多只需 5 个元素），重组时按序拼接即可无损还原；② 单次 `children` 数组最多 100 个块；③ 结果首行固定为 `CSKF-RESULT task_id=<tid> status=ok|error`，`language` 固定 `plain text`（不传 `python` 等语言名避免目标语言枚举校验差异）。回传成功后再发第二次 `PATCH /v1/pages/<id>` 标 `<TASK_STATUS_DONE>` 或 `<TASK_STATUS_ERROR>` 对应的错误态；若追加结果这一步本身遇到非权限类失败，程序尽力尝试标一次错误态后抛出原始错误，避免把已执行的任务静默留成 Running。
9. **纯页面分支的 `last_edited_time` 与「自触发回环」。** 纯页面轮询先 `GET /v1/pages/<PAGE_ID>` 读 `last_edited_time`（ISO 8601 字符串），与 `<STATE_FILE>` 保存的上次水位相等时**直接结束本轮，不发 `GET /v1/blocks/.../children`**，这是该分支最重要的流量减负与观测特征。变化时才拉 `GET /v1/blocks/<PAGE_ID>/children?page_size=100`（同样按 `start_cursor`/`has_more` 翻完，单次最多 20 页），扫描 `paragraph` 或 `code` 块中以 `CSKF-TASK ` 开头的行并解析其后 JSON（`task_id`/`op`/`args`）。关键陷阱是：**客户端自己追加结果代码块也会改变页面 `last_edited_time`**，若处理完只记录追加前的时间戳，下一轮会因「自己造成的变化」再次拉取 children 甚至重复执行。本卡用三层防护：① `<STATE_FILE>` 的 `processed_block_ids`（有界保留最近 2048 个块 ID）跳过已处理块；② 执行前检查已拉取的块里是否已存在同一 `task_id` 的 `CSKF-RESULT` 结果标记，存在则只补记块 ID 不重复执行（覆盖「结果已追加但进程在保存状态前崩溃」的窗口）；③ 本轮有写入时重新 `GET /v1/pages/<PAGE_ID>` 读取追加后的最新 `last_edited_time` 作为水位并原子保存。含 `CSKF-TASK` 前缀但 JSON 非法或不是对象的块记一次 `page.task_rejected` 警告并标记块 ID 已处理，防止「毒丸块」在每轮反复阻塞。
10. **总速率不超过 3 请求/秒（全局限速器）。** Notion 公开 API 对集成公开的平均速率限制基准为每秒约 3 个请求（允许短暂突发，超限返回 429 `rate_limited`），且限流按集成维度统计，**不是只限 query 接口**。本卡所有 API 调用——query、`GET page` 轮询、`PATCH page` 状态、`PATCH children` 追加、`GET children` 重读与分页——都经过同一个 `RateLimiter`：每次真实 HTTP 尝试（含每次 429/409/5xx 重试的内部迭代）开始前检查与上一次请求发出时刻的间隔，不足 `0.35` 秒先休眠差额，稳态速率 `1/0.35 ≈ 2.86` 请求/秒，严格低于 3 请求/秒。注意轮询间隔 `<POLL_INTERVAL>` 只控制两轮业务循环之间的等待，不能替代单次请求之间的限速；即使 `<POLL_INTERVAL>` 很短或一次轮询内连续翻页+改状态，单次请求间隔仍被限速器约束。
11. **429 读 `Retry-After` 与退避。** 收到 HTTP 429（Notion 错误体 `code` 为 `rate_limited`）时，优先解析响应头 `Retry-After`：既支持十进制秒数（如 `1`、`0.5`），也支持 RFC 9110 HTTP-date（用 `email.utils.parsedate_to_datetime` 换算为相对当前 UTC 时间的秒数，负值夹到 0）；响应头缺失或非法时回退读错误 JSON 的 `retry_after` 数值字段，再缺省用 `5.0` 秒。等待时长封顶 3600 秒安全上限，并按 ≤2 秒切片休眠以便 Ctrl+C 及时中断。退避期间不发送任何请求（限速器与 429 休眠叠加，不会在退避结束后立刻连发两枪）。日志记 `WARN` 级 `http.rate_limited`，`rc=2`、短码 `E_RATE_LIMIT`；连续 429 重试超过 6 次未恢复则进程退出 2（`E_RATE_LIMIT`），不做无限重试。
12. **409 先重读再重试（并区分 D02 的 409 语义）。** Notion 返回 HTTP 409 `conflict_error` 通常表示并发更新冲突或对象状态在写入期间被他人修改。本卡收到 409 后不盲目原样重发 PATCH：先执行 `re_read` 回调——改页面状态时调用 `GET /v1/pages/<id>` 重读页面最新 `last_edited_time` 与属性；追加结果块时则翻读 `GET /v1/blocks/<id>/children` 检查 `CSKF-RESULT task_id=<tid> ` 标记是否已存在（幂等核对：若 409 响应途中其实已写入成功，直接视为成功返回而不重复追加），确认未写入后再重试 PATCH。每次 409 后另做 `2、4、8` 秒（封顶 8 秒）短退避，连续 3 次仍 409 则退出 2（`E_NET`），日志短码写 `E_NET: HTTP 409 conflict_error`。**短码说明**：D02 第 5.2 节把 HTTP 409 分配给 `E_TIMEOUT`（服务端任务租约过期/重投冲突）与 `E_FRAG`（分片冲突），那是自研 D03/D04 服务端响应契约；本卡是 Notion API 的客户端，不挪用这两个短码描述 SaaS 并发冲突，而归为远端暂态不可用 `rc=2`/`E_NET` 并在 `msg`/`err` 中明确保留 `HTTP 409` 与 `conflict_error` 原文标识，与 Telegram 轮询卡对 409 的处理口径一致。
13. **HTTP 错误码、未分享页面的 404 陷阱与 `request_id` 关联。** Notion 错误响应体统一为 `{"object":"error","status":...,"code":"...","message":"...","request_id":"..."}`。本卡映射：401（`unauthorized`）→ 退出 4 `E_AUTH`（令牌错误、过期或被吊销）；403（`restricted_resource` 等）→ 退出 4 `E_PERM`（集成能力不足，如只开 Read content 未开 Update/Insert content）；404（`object_not_found`）→ 退出 1 `E_NOT_FOUND`——**特别注意 Notion 为避免泄露对象是否存在，对「没有分享给当前集成的数据库/页面」也常返回 404 `object_not_found` 而非 403**，在靶场看到 404 时优先检查目标 Connections 是否添加了该集成，而不是先怀疑 URL 拼错；400（`validation_error`）→ 退出 1 `E_ARG`（属性名/类型/状态选项不匹配、游标非法等）；301–399 重定向因禁用自动跳转而归退出 2 `E_NET`；500/502/503 等服务端错误按 `2、4、8、16` 秒（封顶 30 秒）指数退避重试最多 5 次，耗尽退出 2 `E_INTERNAL`。解析错误体或响应头里的 `request_id`（同时兼容 `x-request-id` 响应头）并写入 JSONL 日志 `msg`/`err`，这是向 Notion 官方支持核对请求、或与工作区侧记录对齐时间线的关键关联字段。
14. **教学动作与状态一致性边界。** `op` 仅接受精确字符串 `ping`（回 `pong`）与 `echo`（回显 `args`，超过 8192 字符截断）；空 `op`、大小写不符或任何其他字符串一律走 `<ERROR>` 分支回传 `status=error` 代码块而不执行任何系统操作。追加结果块与最终状态 PATCH 是两个独立的 HTTP 请求，网络在中间断开时可能出现「结果块已追加但状态仍是 Running」或「状态已 Done 但本地日志没来得及写」的不一致，因此防守方在页面里看到结果代码块比只看状态列更可靠；程序对追加块做了 `CSKF-RESULT task_id=...` 幂等检查，减少重试产生的重复代码块。

## 配置、占位符与日志

占位符只列本卡用到的项。`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 直接沿用 D02 第 2 节定义；其余 9 个（含 `<NOTION_TOKEN>`）为交接清单指定的本通道占位符，按 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（其中 `<NOTION_TOKEN>` 为 secret，**只允许环境变量注入**，JSON 字段不接受非空值、不提供编译期默认宏与命令行参数；D02/D18 总表登记由维护者合并，本卡不修改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<NOTION_API_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `notion_api_base` | `CSKF_NOTION_API_BASE` | `--notion-api-base` | API 基址，长度 ≤512、无 userinfo/query/`#`、末尾不带 `/`；可带路径前缀；`http` 仅限 `127.0.0.1`/`::1`/`localhost`，其他主机强制 `https`（真实 API 走 443）；`--mock` 强制改为 `http://127.0.0.1:<LOCAL_PORT>` |
| `<NOTION_TOKEN>`（本卡新增，secret） | secret，无默认值；内部集成令牌前缀常见 `secret_` 或 `ntn_` | 禁止非空（写了非空 `notion_token` 退出 1） | `NOTION_TOKEN`（主）、`CSKF_NOTION_TOKEN`（D02 别名，次优先） | **不提供**（传 `--notion-token` 退出 1） | 正则 `^(?:secret_|ntn_)[A-Za-z0-9_-]{20,160}$`（`--run` 强制校验）；只进内存与 `Authorization: Bearer` 头，日志记 `***`；`--run` 必填，`--mock` 缺省时内存派生仅本地 mock 认识的 `secret_` 假令牌 |
| `<DATABASE_ID>`（本卡新增） | string UUID（或 32 位十六进制），默认合成 `11111111-1111-1111-1111-111111111111` | `database_id` | `CSKF_DATABASE_ID` | `--database-id` | 测试数据库 ID；只把该数据库分享给集成；`--branch db` 时必填非空并通过 UUID/32hex 格式校验 |
| `<PAGE_ID>`（本卡新增） | string UUID（或 32 位十六进制），默认合成 `22222222-2222-2222-2222-222222222222` | `page_id` | `CSKF_PAGE_ID` | `--page-id` | 纯页面分支轮询的目标页面 ID（只把该页面分享给集成）；`--branch page` 时使用；数据库分支内各任务行的页面 `id` 来自 query `results[].id` |
| `<TASK_STATUS_PENDING>`（本卡新增） | string，默认 `Pending` | `task_status_pending` | `CSKF_TASK_STATUS_PENDING` | `--task-status-pending` | 待处理状态选项名，1–64 字符、非纯空白、无换行/NUL；作为 query `filter` 的 `equals` 值，须与测试库 `Status` 列预设选项完全一致 |
| `<TASK_STATUS_RUNNING>`（本卡新增） | string，默认 `Running` | `task_status_running` | `CSKF_TASK_STATUS_RUNNING` | `--task-status-running` | 执行中状态选项名，约束同上；认领任务时写入，不能与 PENDING/DONE 相同（防止状态机自覆盖） |
| `<TASK_STATUS_DONE>`（本卡新增） | string，默认 `Done` | `task_status_done` | `CSKF_TASK_STATUS_DONE` | `--task-status-done` | 成功完成状态选项名，约束同上；结果代码块追加成功后写入 |
| `<POLL_INTERVAL>`（本卡新增） | uint32 秒，默认 `15` | `poll_interval` | `CSKF_POLL_INTERVAL` | `--poll-interval` | 两轮业务轮询之间的休眠秒数，正常范围 1–86400；仅 `--mock`/`--selftest` 内部允许 0 表示不额外等待（单次请求间 0.35 秒限速仍独立生效） |
| `<STATE_FILE>`（本卡新增） | path，默认 `./state/notion-channel-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 `next_cursor`、`page_last_edited_time`、`processed_block_ids` 的 JSON 文件；长度 ≤260、无 NUL 与 `..` 路径段；同目录临时文件 + `fsync` + `os.replace` 原子替换；已存在但损坏退出 3，不静默清零 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：自建 mock Notion API 绑定 `127.0.0.1` 的端口（1–65535）；端口被占用或绑定被拒退出 4 `E_PERM` |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键与 `NaN/Infinity`；显式 `--config` 或 `CSKF_CONFIG` 指定但不存在退出 1（`--selftest` 不读盘） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不输出；未变化轮询、普通请求明细等高频事件为 `DEBUG` |

本卡自有程序选项（命令行专有，不是 D02 占位符）：运行模式 `--selftest`（纯标准库内存自检，不联网、不读写磁盘、不需要令牌）、`--mock`（回环自建 mock Notion API + 真实 `urllib` HTTP 客户端跑数据库与纯页面双分支故障场景，内存状态不落盘）、`--run`（向配置的 `<NOTION_API_BASE>` 轮询，必须提供 `NOTION_TOKEN` 环境变量），三者必须**三选一**，未指定或同时指定多个按 `E_ARG` 退出 1，防止误连远端。其余选项：`--branch db|page`（`--run` 选择数据库分支或纯页面分支，默认 `db`；`--mock` 固定把两个分支各跑一遍场景）、`--error-status`（`<ERROR>` 对应的选项名，默认 `Error`，也支持 JSON `error_status` 与环境变量 `CSKF_ERROR_STATUS`）、`--status-property`（状态列名，默认 `Status`，支持 JSON `status_property`/`CSKF_STATUS_PROPERTY`）、`--status-type`（`status` 或 `select`，默认 `status`）、`--max-polls <N>`（`--run` 最大业务轮数，`0` 为持续轮询直到 Ctrl+C，默认 `0`）与 `--help`（退出 0）。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值常量（对应 D02 编译期默认宏层）」；`<NOTION_TOKEN>` 例外地只走 `NOTION_TOKEN` → `CSKF_NOTION_TOKEN` 环境变量顺序。错误归类：未知参数、缺值、三选模式缺失/冲突、CLI 数字语法错、数值范围越界、枚举/URL/UUID/路径/状态名格式非法、显式配置不存在、JSON 中出现非空 `notion_token` 均退出 1（`E_ARG`）；环境变量或 JSON 字段类型不符、数字解析失败退出 3（`E_VERIFY`）；配置/状态 JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；配置或 `<STATE_FILE>` 读写遇 `PermissionError` 退出 4（`E_PERM`）。JSON 中未识别的字段忽略，并在启动后 `WARN` 记一次数量（不打印键名或字段值）。

隔离靶场 `cskf.json` 示例（合法 JSON；ID 为合成 UUID，令牌不在文件中出现）：

```json
{
  "notion_api_base": "http://127.0.0.1:8080",
  "database_id": "11111111-1111-1111-1111-111111111111",
  "page_id": "22222222-2222-2222-2222-222222222222",
  "task_status_pending": "Pending",
  "task_status_running": "Running",
  "task_status_done": "Done",
  "error_status": "Error",
  "status_property": "Status",
  "status_type": "status",
  "poll_interval": 15,
  "state_file": "./state/notion-channel-state.json",
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；运行时测试令牌通过当前 shell 会话临时设置 `NOTION_TOKEN` 注入（`--mock` 与 `--selftest` 无需设置真实令牌），配置文件权限仅当前用户可读写，用后删除，不提交入库。语法可用 `jq -e . cskf.json >/dev/null` 校验。
检测/噪声：读取本地配置不产生网络流量；JSON 字段值不会直接出现在自产日志中（`config.loaded` 只记基址、分支、模式与 `notion_token=***`），但若有人违规把真实令牌写入 `notion_token` 字段，程序会在读盘后因拒绝该字段而退出 1——文件本身仍可能被 EDR 文件内容扫描或备份看到，故必须提前保持令牌不落盘。

测试数据库与测试任务格式约定（供读者在测试工作区建 schema 或编写 mock 对照）：

- 测试数据库属性列：状态列默认名 `Status`（类型 `Status`，预设选项 `Pending`、`Running`、`Done`、`Error`；若用 `Select` 类型列则同时传 `--status-type select`），以及 `task_id`（`rich_text` 或 `title`，如 `0f1e2d3c4b5a6978`）、`op`（`select` 或 `rich_text`，值 `ping` 或 `echo`）、`args`（`rich_text`，回显文本）。客户端 query 只拉 `Status == <TASK_STATUS_PENDING>` 的行；执行后写回对应行的状态选项并在该行页面正文追加 `code` 块。
- 纯页面任务指令：在 `<PAGE_ID>` 页面正文新增一个段落（paragraph）或代码块（code），其中一行写 `CSKF-TASK {"task_id":"0f1e2d3c4b5a6978","op":"echo","args":"hello notion lab"}`（JSON 紧凑或带空格均可，但须在单行内）。结果以 `CSKF-RESULT task_id=... status=ok` 开头的 `code` 块追加到同一页面正文末尾。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `notionpoll`）、`event`、`session_id`（固定 `""`）、`task_id`（任务上下文为 16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行序列化后远低于 4 KiB。主要事件：`config.loaded`、`config.unknown_fields`、`query.batch`、`http.request`（DEBUG）、`http.rate_limited`、`http.conflict`、`http.conflict_dedup`、`http.retry`、`http.server_error`、`task.running`、`result.appended`、`task.done`、`task.error`、`task.dedup`、`page.unchanged`（DEBUG）、`page.polled`、`page.task_rejected`、`poll.done`、`poll.stop`、`mock.done`、`selftest.ok`、`fatal`。以下为虚构时间戳与示意数值的日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"notionpoll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock branch=both base=http://127.0.0.1:8080 poll_interval=0 log_level=INFO notion_token=***"}
{"ts":"2026-12-23T08:00:00.350Z","level":"WARN","component":"notionpoll","event":"http.rate_limited","session_id":"","task_id":"","rc":2,"msg":"HTTP 429 path=/v1/databases/11111111-1111-1111-1111-111111111111/query retry_after=1.0s req_id=req-000001","err":"E_RATE_LIMIT: code=rate_limited"}
{"ts":"2026-12-23T08:00:02.000Z","level":"WARN","component":"notionpoll","event":"http.conflict","session_id":"","task_id":"","rc":2,"msg":"HTTP 409 conflict_error path=/v1/pages/00000010-0000-4000-8000-000000001001 req_id=req-000004; re-read before retry","err":"E_NET: HTTP 409 conflict_error"}
{"ts":"2026-12-23T08:00:03.050Z","level":"INFO","component":"notionpoll","event":"query.batch","session_id":"","task_id":"","rc":0,"msg":"query results=2 has_more=1 next_cursor=00000010-0000-4000-8000-000000001002 page_size=10","bytes":4210}
{"ts":"2026-12-23T08:00:04.200Z","level":"INFO","component":"notionpoll","event":"task.running","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"claim page=00000010-0000-4000-8000-000000001001 status=Running"}
{"ts":"2026-12-23T08:00:04.900Z","level":"INFO","component":"notionpoll","event":"task.done","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result appended and status=Done","bytes":4}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用完删除、不提交入库；可用 `jq -c .` 逐行校验。上例时间戳、`request_id` 与字节数为示意值，`next_cursor` 与页面 ID 均为 mock 合成 UUID。
检测/噪声：本卡 JSONL 是客户端自产记录，不是 Notion 服务端审计日志或工作区审计导出；日志行不含 `Authorization` 头、令牌原文、完整任务 `args` 或结果正文（`result.appended` 只记字节数）。自产日志正常不代表外部链路未被记录——受控 TLS 解密代理、出口防火墙与 Notion 服务端各自留有独立记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--mock` 双分支场景与不变量核对通过；`--run` 达到 `--max-polls` 正常结束或运行中收到 Ctrl+C（已持久化的 `<STATE_FILE>` 保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未三选一模式或多模式混用；未知参数/缺值；传 `--notion-token` 或 JSON 非空 `notion_token`；显式 `--config` 不存在；`poll_interval`/`local_port`/`max_polls`/`log_level`/`branch`/`status_type`/URL/UUID/状态名/路径格式或范围非法；`--run` 缺 `NOTION_TOKEN` 或令牌格式不符；API 返回 400 `validation_error`（`E_ARG`）或 404 `object_not_found`（`E_NOT_FOUND`，含未把库/页分享给集成的情况） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接被拒、DNS 失败、重置、超时或网络类 `NotionApiError` 经 5 次指数退避仍失败（`E_NET`/`E_TIMEOUT`）；HTTP 409 `conflict_error` 连续 3 次重读重试未恢复（`E_NET`，见第 12 条短码说明）；429 连续 6 次退避未恢复（`E_RATE_LIMIT`）；HTTP 5xx 连续 5 次退避未恢复（`E_INTERNAL`）；非预期重定向或未知非 2xx 状态（`E_NET`）；未捕获异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置/`<STATE_FILE>` JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；环境/JSON 字段类型不符或数字解析失败（`E_VERIFY`）；`<STATE_FILE>` 结构字段类型非法（`E_VERIFY`）；2xx 响应非合法 JSON 对象、`results` 非数组、`has_more` 非布尔、`has_more=true` 但 `next_cursor` 为空、翻页页数超安全上限、纯页面缺 `last_edited_time`、响应体超 4 MiB（`E_VERIFY` 或 `E_FRAME`）；`--selftest`/`--mock` 不变量断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | API 返回 401（令牌无效/吊销，`E_AUTH`）；API 返回 403（集成能力或权限不足，`E_PERM`）；配置文件/`<STATE_FILE>` 读写 `PermissionError`、`<STATE_FILE>` 原子替换被拒、`--mock` 端口绑定失败或地址占用（`E_PERM`） |

构建：`python3 -m py_compile notion_poll.py`（Python 3.11+；`py_compile` 仅标准库即可检查全部 17 段拼合后的语法；会在 `__pycache__/` 生成 `.pyc`，用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile notion_poll.py`）。

校验：`python3 notion_poll.py --selftest`（Python 3.11+ 纯标准库离线自检：不联网、不读写磁盘文件、不需要令牌；预期 `stdout` 输出 `self-check ok`、`stderr` 有 `selftest.ok` 且不含令牌原文、退出码 0；本卡编写过程未运行，证据状态为 `文档核对`）。另可在隔离靶场做纯回环 HTTP 栈验证：`python3 notion_poll.py --mock --log-level DEBUG`（仅连接 `127.0.0.1:<LOCAL_PORT>`，进程内虚拟时钟驱动退避与限速断言，不写 `<STATE_FILE>`，成功时 `stdout` 输出 `mock ok: ...` 并退出 0；用后可删除 `python3 -m py_compile` 生成的 `__pycache__/`）。

## 代码单元

源码按职责分为 17 段，文件名 `notion_poll.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/17 段」的 `#` 注释即可，作为普通 Python 注释保留也同样可运行）即得完整单文件程序；所有段边界都落在类或函数定义边界，同一函数不跨块。顶层只导入标准库，保证 `--selftest` 与 `--mock` 在离线隔离机器上可直接运行。

### 1. 文件头、导入、常量与受控异常类型

本段给出模块说明、标准库导入、D02 退出码与日志常量、Notion `2022-06-28` 协议常量（2000 字符 `rich_text` 上限、`page_size`、限速间隔）以及受控异常 `CardError` 和 HTTP/API 错误载体 `NotionApiError`。`CardError` 携带 D02 退出码（0–4）与短码交给 `main` 统一输出 `fatal`；`NotionApiError` 专门在传输层抛出本地网络错误（`status=0`），交由上层重试状态机分类。

以下为 `notion_poll.py` 第 1/17 段，内容从文件头到两个异常类结束。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# notion_poll.py 第 1/17 段：文件头、导入、常量与受控异常类型
"""Notion API 数据库/页面轮询通道（R-C2X-118，仅隔离靶场教学与防守观测）。

模式：
  --selftest  纯标准库内存自检，不联网、不读写磁盘、不需要令牌；
  --mock      在 127.0.0.1 启动自建 mock Notion API，用 urllib 跑通双分支场景；
  --run       向配置的 <NOTION_API_BASE> 轮询，令牌仅从 NOTION_TOKEN 环境变量注入。

安全边界：默认回环；令牌不进 URL/命令行/JSON/日志；任务仅 ping/echo 回执，不执行系统命令。
"""
from __future__ import annotations

import email.utils
import hashlib
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

# D02 第 5.1 节退出码：0 成功、1 参数/未找到、2 网络或远端不可用、3 校验/JSON、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# D02 日志组件名与级别阈值；main 合并配置后更新 LOG_LEVEL_THRESHOLD。
COMPONENT = "notionpoll"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
LOG_LEVEL_THRESHOLD = LEVEL_NUM["INFO"]

# Notion 2022-06-28 协议常量：query 固定 page_size=10，子块列表固定 page_size=100。
NOTION_VERSION = "2022-06-28"
DB_PAGE_SIZE = 10
BLOCK_PAGE_SIZE = 100
# rich_text 单元素 content 上限 2000 字符、单块最多 100 个 rich_text、单次追加最多 100 个块。
RICH_TEXT_MAX = 2000
RICH_TEXT_MAX_ITEMS = 100
BLOCK_APPEND_MAX = 100

# 全局限速：请求起始最小间隔 0.35 秒 -> 稳态约 2.86 请求/秒，严格低于 3 请求/秒上限。
RATE_MIN_INTERVAL = 0.35
MAX_CONFIG_BYTES = 1024 * 1024
MAX_STATE_BYTES = 1024 * 1024
MAX_BODY_BYTES = 4 * 1024 * 1024
STATE_PATH_MAX = 260
MAX_ECHO_CHARS = 8192            # 教学 echo 回显最大字符数，限制结果代码块体积
MAX_PROCESSED_BLOCKS = 2048      # 纯页面分支记忆的已处理块 ID 上限，防状态文件无限增长
MAX_429_STREAK = 6               # 单请求连续 429 退避上限
MAX_409_RETRIES = 3              # 单请求 409 重读后重试上限
MAX_TRANSIENT_RETRIES = 5        # 网络异常或 5xx 的连续重试上限
MAX_RETRY_AFTER_SEC = 3600.0     # 单次 Retry-After 安全封顶（秒）
DEFAULT_RETRY_AFTER_SEC = 5.0    # 429 缺 Retry-After 时的回退等待秒数
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# 格式正则：Notion ID（带连字符 UUID 或 32 位 hex）、集成令牌、状态名、任务标记与日志 task_id。
UUID_RE = re.compile(r"^(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$")
TOKEN_RE = re.compile(r"^(?:secret_|ntn_)[A-Za-z0-9_-]{20,160}$")
TID_HEX_RE = re.compile(r"^[0-9a-f]{16}$")
STATUS_RE = re.compile(r"^[^\r\n\x00]{1,64}$")
RAW_TID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
BEARER_RE = re.compile(r"Bearer\s+[^\s\"']+")
TOKEN_LIKE_RE = re.compile(r"(?:secret_|ntn_)[A-Za-z0-9_-]{12,}")

# 纯页面任务指令行前缀与结果代码块标记：客户端追加结果也带固定标记以便幂等去重。
TASK_LINE_PREFIX = "CSKF-TASK "
RESULT_LINE_PREFIX = "CSKF-RESULT"

# 第 4 层默认值（对应 D02 默认宏层）：只含回环地址与合成 UUID/状态名，无真实地址与令牌。
DEFAULT_NOTION_API_BASE = "http://127.0.0.1:8080"
DEFAULT_DATABASE_ID = "11111111-1111-1111-1111-111111111111"
DEFAULT_PAGE_ID = "22222222-2222-2222-2222-222222222222"
DEFAULT_PENDING = "Pending"
DEFAULT_RUNNING = "Running"
DEFAULT_DONE = "Done"
DEFAULT_ERROR_STATUS = "Error"
DEFAULT_POLL_INTERVAL = 15
DEFAULT_STATE_FILE = "./state/notion-channel-state.json"
DEFAULT_STATUS_PROPERTY = "Status"
DEFAULT_STATUS_TYPE = "status"
DEFAULT_LOCAL_PORT = 8080
DEFAULT_CONFIG_FILE = "./cskf.json"
DEFAULT_LOG_LEVEL = "INFO"


class CardError(Exception):
    """受控业务/配置错误：code 为 D02 退出码（0-4），short 为短码，detail 为单行说明。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        # 保证退出码只落在 0-4 内，错误说明压成单行并限长 240 字符，避免日志膨胀。
        self.code = code if code in (0, 1, 2, 3, 4) else EXIT_NET
        self.short = short
        self.detail = str(detail).replace("\r", " ").replace("\n", " ")[:240]


class NotionApiError(Exception):
    """传输层网络错误载体：status=0 表示未拿到 HTTP 响应；HTTP 4xx/5xx 由 TransportResponse 返回。"""

    def __init__(self, status: int, code: str, message: str,
                 retry_after: Optional[float] = None, request_id: str = "") -> None:
        super().__init__(message)
        # 只存必要诊断字段；message 调用方不得直接拼未脱敏的底层异常文本。
        self.status, self.code, self.message = status, code, message
        self.retry_after, self.request_id = retry_after, request_id
```
条件：见卡头前提；本段仅用 Python 3.11+ 标准库；拼合后作为整个 `notion_poll.py` 的头部生效，所有默认值均为回环或合成示例。
检测/噪声：纯常量与异常类声明，不产生文件、网络或进程行为；`--run` 源码中不含任何真实 API 域名或硬编码令牌。

### 2. 令牌脱敏、D02 JSON Lines 日志、退避解析与严格 JSON

本段实现四个基础工具：`scrub_text` 对令牌原文、`Bearer` 头值和 `secret_`/`ntn_` 形态串做替换并去控制字符；`emit_log` 按 D02 第 4 节固定字段向 `stderr` 写单行 JSONL；`sleep_slices` 把长退避切成不超过 2 秒的小段以便 Ctrl+C 中断；`parse_retry_after` 解析 `Retry-After` 秒数或 HTTP-date；`loads_strict` 解析 JSON 并拒绝重复键和 `NaN/Infinity`。写日志异常被静默忽略，防止日志管道断裂掩盖业务返回码。

以下为 `notion_poll.py` 第 2/17 段，紧接第 1 段。

```python
# notion_poll.py 第 2/17 段：令牌脱敏、D02 JSON Lines 日志、退避解析与严格 JSON

def scrub_text(value: Any, secret: str = "", limit: int = 256) -> str:
    """脱敏并压成单行文本；输入任意对象，输出截断到 limit 字符的安全字符串。"""
    text = "" if value is None else str(value)
    # 先替换精确令牌原文，再用正则兜底常见令牌形态与 Bearer 头值，顺序不可颠倒。
    if secret:
        text = text.replace(secret, "***")
    text = TOKEN_LIKE_RE.sub("***", text)
    text = BEARER_RE.sub("Bearer ***", text)
    # C0 控制字符（含换行、制表、NUL）统一换成空格，保证 JSONL 一行一个完整对象。
    return "".join(" " if ord(ch) < 0x20 else ch for ch in text)[:limit]


def emit_log(level: str, event: str, rc: int, msg: str, *, task_id: str = "",
             err: Optional[str] = None, bytes_count: Optional[int] = None,
             duration_ms: Optional[int] = None, stream: Any = None,
             secret: str = "") -> None:
    """按 D02 4.1 写一行 JSON Lines 到 stderr（或测试流）；失败静默忽略，不抛异常。"""
    # 按当前全局阈值过滤；未知识别级别按 INFO 处理。
    if LEVEL_NUM.get(level, 1) < LOG_LEVEL_THRESHOLD:
        return
    # 时间戳取 UTC 毫秒并以 Z 结尾；session_id 本通道恒为空串。
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    obj: dict[str, Any] = {
        "ts": ts, "level": level if level in LEVEL_NUM else "INFO", "component": COMPONENT,
        "event": scrub_text(event, secret, 64), "session_id": "",
        "task_id": task_id if TID_HEX_RE.fullmatch(task_id or "") else "",
        "rc": rc if rc in (0, 1, 2, 3, 4) else 0, "msg": scrub_text(msg, secret, 256),
    }
    # 可选字段仅在适用时出现，不写 null 占位；err 同步脱敏限长。
    if err is not None:
        obj["err"] = scrub_text(err, secret, 240)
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
        # BrokenPipeError 或编码异常不覆盖主流程结果。
        pass


def sleep_slices(sleep_fn: Callable[[float], None], seconds: float) -> None:
    """把 seconds 秒休眠切成不超过 2 秒的片段调用 sleep_fn；seconds<=0 立即返回。"""
    remaining = max(0.0, float(seconds))
    while remaining > 0.0:
        step = min(remaining, 2.0)
        sleep_fn(step)
        remaining -= step


def parse_retry_after(header_val: Optional[str], body: Optional[dict] = None,
                      now_epoch: Optional[float] = None) -> float:
    """解析 429 的 Retry-After（秒数或 HTTP-date），回退 body.retry_after 再回退 5 秒，封顶 3600 秒。"""
    raw = (header_val or "").strip()
    seconds: Optional[float] = None
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        # 十进制秒数分支：直接转 float，拒绝负号与科学计数法歧义。
        seconds = float(raw)
    elif raw:
        try:
            # HTTP-date 分支：解析 RFC 7231 日期并与当前 epoch 求差；无时区时按 UTC 处理。
            dt = email.utils.parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            base = time.time() if now_epoch is None else now_epoch
            seconds = max(0.0, dt.timestamp() - base)
        except (TypeError, ValueError, OverflowError):
            seconds = None
    # 响应头缺失或非法时回退错误体中的 retry_after 数值字段。
    if seconds is None and isinstance(body, dict):
        bval = body.get("retry_after")
        if isinstance(bval, (int, float)) and not isinstance(bval, bool) and bval >= 0:
            seconds = float(bval)
    if seconds is None:
        seconds = DEFAULT_RETRY_AFTER_SEC
    # 单次等待封顶 3600 秒且不小于 0，避免异常服务端让进程永久睡死。
    return min(MAX_RETRY_AFTER_SEC, max(0.0, seconds))


def loads_strict(text: str) -> Any:
    """严格 JSON 解析：拒绝重复键与 NaN/Infinity；语法错误抛 ValueError 子类。"""
    def no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError("duplicate key")
            out[k] = v
        return out

    def bad_const(_c: str) -> Any:
        raise ValueError("non-finite number")

    # 交给标准库 json 扫描器并挂两个钩子；调用方负责捕获 ValueError 归类退出码。
    return json.loads(text, object_pairs_hook=no_dup, parse_constant=bad_const)
```
条件：见卡头前提；本段为纯内存函数，不读环境、不访问网络；`emit_log` 的 `secret` 参数由调用方传入当前令牌以便替换。
检测/噪声：无独立外部行为，随主流程（配置加载、API 请求、重试与轮询）触发；`parse_retry_after` 只计算秒数不自行休眠，休眠由 `sleep_slices` 完成。

### 3. 全局限速器与格式/状态字典校验

本段定义 `RateLimiter`（所有 API 调用共享一个实例，在每次真实 HTTP 尝试前强制最小起始间隔 0.35 秒）以及配置与状态校验函数：`parse_int`（区分类型错误退出 3 与范围越界退出 1）、`validate_base_url`（禁 userinfo/query/fragment，非回环强制 HTTPS）、`validate_path_str`、`validate_status_name` 与 `validate_state_dict`。`RateLimiter` 支持注入 `clock` 与 `sleep_fn`，因此 `--selftest` 与 `--mock` 可用虚拟时钟精确断言间隔而无需真实等待。

以下为 `notion_poll.py` 第 3/17 段。

```python
# notion_poll.py 第 3/17 段：全局限速器与格式/状态字典校验

class RateLimiter:
    """全局请求起始限速器：保证任意两次真实 HTTP 尝试的启动间隔 >= min_interval 秒。"""

    def __init__(self, min_interval: float = RATE_MIN_INTERVAL,
                 clock: Callable[[], float] = time.monotonic,
                 sleep_fn: Callable[[float], None] = time.sleep) -> None:
        # 保存间隔、单调时钟与休眠函数；last_start 为 None 表示尚未发出过请求。
        self.min_interval, self.clock, self.sleep_fn = min_interval, clock, sleep_fn
        self.last_start: Optional[float] = None
        self.requests = 0

    def before_request(self) -> None:
        """在每次 HTTP 尝试（含重试与重读）前调用；若距上次启动不足间隔则先补睡差额。"""
        now = self.clock()
        if self.last_start is not None:
            wait = self.min_interval - (now - self.last_start)
            if wait > 0.0:
                # 休眠结束后重新读取时钟作为本次真实启动时刻，避免补偿累积误差。
                self.sleep_fn(wait)
        self.last_start = self.clock()
        self.requests += 1


def parse_int(value: Any, name: str, lo: int, hi: int, bad_code: int = 3) -> int:
    """严格解析十进制非负整数并校验闭区间 [lo, hi]；类型/语法错退出码由 bad_code 决定。"""
    # 先拒绝 bool（Python 中 bool 是 int 子类）与非整数类型；字符串只接受纯数字。
    if isinstance(value, bool):
        raise CardError(bad_code, "E_VERIFY", f"{name} must be integer, not bool")
    if isinstance(value, str):
        if not re.fullmatch(r"\d+", value):
            raise CardError(bad_code, "E_VERIFY" if bad_code == 3 else "E_ARG", f"{name} not decimal integer")
        n = int(value, 10)
    elif isinstance(value, int):
        n = value
    else:
        raise CardError(bad_code, "E_VERIFY", f"{name} has non-integer type")
    # 数值范围越界统一归 E_ARG（退出 1），与 D02 第 3 节一致。
    if not lo <= n <= hi:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} out of range [{lo},{hi}]")
    return n


def validate_base_url(url: Any) -> str:
    """校验 <NOTION_API_BASE>：仅 http/https、无 userinfo/query/fragment，http 仅限回环；返回去尾斜杠基址。"""
    if not isinstance(url, str) or not url or len(url) > 512:
        raise CardError(EXIT_ARG, "E_ARG", "notion_api_base invalid length or type")
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise CardError(EXIT_ARG, "E_ARG", "notion_api_base must have http(s) scheme and host")
    # 禁止 user:pass@ 与查询串/片段，防止凭据混入基址或拼接路径出错。
    if u.username is not None or u.password is not None or u.query or u.fragment:
        raise CardError(EXIT_ARG, "E_ARG", "notion_api_base must not contain userinfo/query/fragment")
    if ".." in u.path.split("/"):
        raise CardError(EXIT_ARG, "E_ARG", "notion_api_base path must not contain '..'")
    # 明文 HTTP 只允许本机回环；出站真实 API 必须走 HTTPS（对应 443）。
    if u.scheme == "http" and u.hostname not in LOOPBACK_HOSTS:
        raise CardError(EXIT_ARG, "E_ARG", "plain http notion_api_base only allowed on loopback")
    return url.rstrip("/")


def validate_path_str(p: Any, name: str = "state_file") -> str:
    """校验本地路径占位符：1-260 字符、不含 NUL、路径段不含 '..'；不解析软链接。"""
    if not isinstance(p, str) or not (1 <= len(p) <= STATE_PATH_MAX) or "\x00" in p:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} invalid length or NUL")
    if ".." in re.split(r"[\\/]+", p):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must not contain '..' segments")
    return p


def validate_status_name(s: Any, name: str) -> str:
    """校验状态选项名或状态列名：非空、1-64 字符、无换行与 NUL；允许中文等非 ASCII 选项名。"""
    if not isinstance(s, str) or not s.strip() or not STATUS_RE.fullmatch(s):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} invalid status/property name")
    return s


def default_state_dict() -> dict[str, Any]:
    """返回空的本地状态字典：记录翻页 next_cursor、纯页面水位与已处理块 ID。"""
    return {"next_cursor": None, "page_last_edited_time": None, "processed_block_ids": []}


def validate_state_dict(obj: Any) -> dict[str, Any]:
    """校验从磁盘读到的 <STATE_FILE> 结构；类型不符抛 CardError(3, E_VERIFY)，绝不静默重置。"""
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state file top level must be object")
    nc, ts, bids = obj.get("next_cursor"), obj.get("page_last_edited_time"), obj.get("processed_block_ids")
    # next_cursor 与水位时间戳允许为 None；块 ID 列表必须是字符串列表且有界。
    if nc is not None and (not isinstance(nc, str) or len(nc) > 128):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state next_cursor must be string or null")
    if ts is not None and not isinstance(ts, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state page_last_edited_time must be string or null")
    if not isinstance(bids, list) or len(bids) > 4096 or not all(isinstance(x, str) for x in bids):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state processed_block_ids invalid")
    # 只保留三个受控键，多余的旧键被丢弃并回写为规范结构。
    return {"next_cursor": nc, "page_last_edited_time": ts,
            "processed_block_ids": bids[-MAX_PROCESSED_BLOCKS:]}
```
条件：见卡头前提；本段除 `RateLimiter` 调用注入的 `sleep_fn` 外均为纯内存计算；`validate_base_url` 在连接建立前执行。
检测/噪声：`RateLimiter` 是 3 请求/秒总速率约束的唯一执行点，防守方在出口观察到的请求间隔下界（0.35 秒）正来自本段；无独立文件或网络事件。

### 4. 命令行解析、帮助与配置文件读取

本段实现 `print_usage`、`parse_args`（手工扫描以显式拦截 `--notion-token`，支持 `--opt value` 与 `--opt=value` 两种写法）和 `load_config_file`。命令行显式指定 `--config` 或环境变量 `CSKF_CONFIG` 但文件不存在时退出 1；默认 `./cskf.json` 不存在则跳过文件层。`--selftest` 分支在 `main` 中提前进入，不调用 `load_config_file`。

以下为 `notion_poll.py` 第 4/17 段。

```python
# notion_poll.py 第 4/17 段：命令行解析、帮助与配置文件读取

def print_usage() -> None:
    """向 stdout 打印简短用法与运行模式说明；不含任何令牌值。"""
    print("Notion database/page polling (R-C2X-118, isolated lab only)\n"
          "  modes (pick one): --selftest | --mock | --run\n"
          "  --config <file>            JSON config (CLI > CSKF_* env > JSON > default)\n"
          "  --branch db|page           run branch for --run (default db)\n"
          "  --notion-api-base <url>    API base; http allowed only on loopback\n"
          "  --database-id <uuid>       shared test database ID\n"
          "  --page-id <uuid>           shared test page ID for page branch\n"
          "  --task-status-pending <s>  default Pending; --task-status-running default Running\n"
          "  --task-status-done <s>     default Done; --error-status default Error\n"
          "  --poll-interval <sec>      1..86400 (default 15)\n"
          "  --state-file <path>        default ./state/notion-channel-state.json\n"
          "  --local-port <port>        mock listen port on 127.0.0.1 (default 8080)\n"
          "  --max-polls <N>            run rounds for --run, 0 = until Ctrl+C (default 0)\n"
          "  token is read ONLY from NOTION_TOKEN env (or CSKF_NOTION_TOKEN)")


def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析命令行为原始字典；未知参数、缺值、多模式或 --notion-token 均抛 CardError(1, E_ARG)。"""
    value_opts = {
        "--config": "config", "--log-level": "log_level",
        "--notion-api-base": "notion_api_base", "--database-id": "database_id",
        "--page-id": "page_id", "--task-status-pending": "task_status_pending",
        "--task-status-running": "task_status_running", "--task-status-done": "task_status_done",
        "--error-status": "error_status", "--poll-interval": "poll_interval",
        "--state-file": "state_file", "--local-port": "local_port",
        "--max-polls": "max_polls", "--branch": "branch",
        "--status-property": "status_property", "--status-type": "status_type",
    }
    out: dict[str, Any] = {}
    i = 0
    while i < len(argv):
        arg = argv[i]
        # 显式拦截令牌命令行参数（含 --notion-token=xxx），防止令牌进入进程列表。
        if arg == "--notion-token" or arg.startswith("--notion-token="):
            raise CardError(EXIT_ARG, "E_ARG", "do not pass token on CLI; use NOTION_TOKEN env var")
        i += 1
        # 支持 --opt=value：拆出键名后统一走值参数分支。
        inline_val: Optional[str] = None
        if arg not in value_opts and "=" in arg and arg.split("=", 1)[0] in value_opts:
            arg, inline_val = arg.split("=", 1)
        if arg in value_opts:
            if inline_val is not None:
                val = inline_val
            elif i < len(argv):
                val = argv[i]
                i += 1
            else:
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            out[value_opts[arg]] = val
        elif arg in ("--selftest", "--mock", "--run"):
            # 三种运行模式互斥；重复同一模式也拒绝以免误读。
            if "mode" in out:
                raise CardError(EXIT_ARG, "E_ARG", "modes --selftest/--mock/--run are mutually exclusive")
            out["mode"] = arg[2:]
        elif arg == "--help":
            out["help"] = True
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {scrub_text(arg, limit=40)}")
    # 除 --help 外必须显式选定一种模式，防止无参启动误连外部地址。
    if not out.get("help") and "mode" not in out:
        raise CardError(EXIT_ARG, "E_ARG", "specify one of --selftest, --mock, --run")
    out["explicit_config"] = "config" in out
    return out


def load_config_file(explicit_path: Optional[str], env_path: Optional[str]) -> tuple[dict[str, Any], str]:
    """读取 JSON 配置文件层；返回 (字段字典, 实际路径)。不存在默认文件返回空字典。"""
    path = explicit_path or env_path or DEFAULT_CONFIG_FILE
    explicit = bool(explicit_path or env_path)
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        # 显式指定路径不存在按 E_ARG(1)；默认路径不存在跳过文件层。
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found")
        return {}, path
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"config read failed ({type(exc).__name__})") from exc
    # 大小、BOM 与 UTF-8 编码校验：超 1 MiB 或带 BOM 归 E_JSON(3)。
    if len(raw) > MAX_CONFIG_BYTES or raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB or has UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
        obj = loads_strict(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON syntax/encoding invalid") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be object")
    return obj, path
```
条件：见卡头前提；本段 `parse_args` 为纯内存操作，`load_config_file` 只读配置文件，不创建目录或文件。
检测/噪声：进程启动对应 Sysmon 1（ProcessCreate）与安全日志 4688 的命令行字段，本段保证 `CommandLine` 中不会出现令牌；读取 `cskf.json` 对应一次文件读句柄打开（默认无文件创建事件）。

### 5. 四层配置合并与最终校验

本段定义允许出现在 JSON 中的已知字段集合 `KNOWN_JSON_FIELDS`、仅用于本地 mock 的 `mock_token()`（用固定字符串的 SHA-256 生成符合 `secret_` 格式的 64 位十六进制假令牌，仅在 `--mock` 客户端与服务端内存共享）和 `build_config`。`build_config` 严格按四层优先级取值并做类型分流（CLI 数字语法错退出 1，环境/JSON 类型错退出 3），校验数据库/页面 ID、四个状态选项互不冲突与令牌注入约束。

以下为 `notion_poll.py` 第 5/17 段。

```python
# notion_poll.py 第 5/17 段：四层配置合并与最终校验

# JSON 层认识的字段白名单（不含 notion_token：令牌禁止写入 JSON）。
KNOWN_JSON_FIELDS = {
    "notion_api_base", "database_id", "page_id",
    "task_status_pending", "task_status_running", "task_status_done",
    "poll_interval", "state_file", "local_port", "log_level",
    "max_polls", "branch", "error_status", "status_property", "status_type",
}


def mock_token() -> str:
    """生成仅供本地回环 mock 使用的确定性假令牌（64 位 hex，符合 secret_ 形态，非真实凭据）。"""
    return "secret_" + hashlib.sha256(b"cskf-notion-mock-only").hexdigest()


def build_config(cli: dict[str, Any], file_cfg: dict[str, Any],
                 env: Mapping[str, str]) -> dict[str, Any]:
    """合并命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值，校验并返回最终配置字典。"""
    # 明确拒绝把令牌写进 JSON 文件：非空 notion_token 直接报错退出 1。
    if file_cfg.get("notion_token"):
        raise CardError(EXIT_ARG, "E_ARG", "non-empty notion_token in JSON is forbidden; use env")
    mode = str(cli.get("mode") or "selftest")

    def str_pick(key: str, env_key: str, default: str, cli_key: Optional[str] = None) -> str:
        # 按 CLI > 非空环境变量 > JSON 非 None 值 > 默认值顺序取值。
        ck = cli_key or key
        if ck in cli and cli[ck] is not None:
            v: Any = cli[ck]
        elif env.get(env_key):
            v = env[env_key]
        elif key in file_cfg and file_cfg[key] is not None:
            v = file_cfg[key]
        else:
            return default
        # JSON 或环境变量给错类型（如数字/布尔/数组）按 E_VERIFY 拒绝，不做隐式 str() 转换。
        if not isinstance(v, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be string")
        return v

    def num_pick(key: str, env_key: str, default: int, lo: int, hi: int) -> int:
        # 数字字段区分来源：CLI 语法错归退出码 1，环境变量/JSON 解析错归退出码 3。
        if key in cli and cli[key] is not None:
            return parse_int(cli[key], key, lo, hi, bad_code=1)
        if env.get(env_key):
            return parse_int(env[env_key], key, lo, hi, bad_code=3)
        if key in file_cfg and file_cfg[key] is not None:
            return parse_int(file_cfg[key], key, lo, hi, bad_code=3)
        return default

    branch = str_pick("branch", "CSKF_BRANCH", "db")
    if branch not in ("db", "page"):
        raise CardError(EXIT_ARG, "E_ARG", "branch must be db or page")
    # URL 与 ID 校验；--mock 后续会把 notion_api_base 强制覆盖为本进程回环端口。
    api_base = validate_base_url(str_pick("notion_api_base", "CSKF_NOTION_API_BASE", DEFAULT_NOTION_API_BASE))
    db_id = str_pick("database_id", "CSKF_DATABASE_ID", DEFAULT_DATABASE_ID)
    page_id = str_pick("page_id", "CSKF_PAGE_ID", DEFAULT_PAGE_ID)
    for label, val in (("database_id", db_id), ("page_id", page_id)):
        if val and not UUID_RE.fullmatch(val):
            raise CardError(EXIT_ARG, "E_ARG", f"{label} must be UUID or 32 hex digits")
    if branch == "db" and not db_id and mode != "mock":
        raise CardError(EXIT_ARG, "E_ARG", "database_id is required for db branch")
    if branch == "page" and not page_id and mode != "mock":
        raise CardError(EXIT_ARG, "E_ARG", "page_id is required for page branch")

    # 四个状态选项名：PENDING/RUNNING/DONE 必须两两不同，避免认领或完成状态被错误合并。
    st_pending = validate_status_name(
        str_pick("task_status_pending", "CSKF_TASK_STATUS_PENDING", DEFAULT_PENDING), "task_status_pending")
    st_running = validate_status_name(
        str_pick("task_status_running", "CSKF_TASK_STATUS_RUNNING", DEFAULT_RUNNING), "task_status_running")
    st_done = validate_status_name(
        str_pick("task_status_done", "CSKF_TASK_STATUS_DONE", DEFAULT_DONE), "task_status_done")
    err_status = validate_status_name(
        str_pick("error_status", "CSKF_ERROR_STATUS", DEFAULT_ERROR_STATUS), "error_status")
    if len({st_pending, st_running, st_done}) != 3:
        raise CardError(EXIT_ARG, "E_ARG", "pending/running/done status values must be distinct")

    status_prop = validate_status_name(
        str_pick("status_property", "CSKF_STATUS_PROPERTY", DEFAULT_STATUS_PROPERTY), "status_property")
    status_type = str_pick("status_type", "CSKF_STATUS_TYPE", DEFAULT_STATUS_TYPE)
    if status_type not in ("status", "select"):
        raise CardError(EXIT_ARG, "E_ARG", "status_type must be status or select")
    # poll_interval 正常为 1-86400 秒；mock/selftest 允许 0 以便快速验证多轮不等待。
    min_poll = 0 if mode in ("mock", "selftest") else 1
    poll_interval = num_pick("poll_interval", "CSKF_POLL_INTERVAL", DEFAULT_POLL_INTERVAL, min_poll, 86400)
    state_file = validate_path_str(str_pick("state_file", "CSKF_STATE_FILE", DEFAULT_STATE_FILE))
    local_port = num_pick("local_port", "CSKF_LOCAL_PORT", DEFAULT_LOCAL_PORT, 1, 65535)
    max_polls = num_pick("max_polls", "CSKF_MAX_POLLS", 0, 0, 1000000)
    log_level = str_pick("log_level", "CSKF_LOG_LEVEL", DEFAULT_LOG_LEVEL)
    if log_level not in LEVEL_NUM:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")

    # 令牌只从环境变量读取：优先 NOTION_TOKEN，其次 D02 命名 CSKF_NOTION_TOKEN；空串视为未设置。
    token = env.get("NOTION_TOKEN") or env.get("CSKF_NOTION_TOKEN") or ""
    if token and token != token.strip():
        raise CardError(EXIT_ARG, "E_ARG", "token must not have surrounding whitespace")
    if mode == "run" and not TOKEN_RE.fullmatch(token):
        raise CardError(EXIT_ARG, "E_ARG", "NOTION_TOKEN missing or format invalid (expect secret_/ntn_ token)")
    if mode == "mock" and not token:
        token = mock_token()

    # 统计未识别 JSON 键数量供 WARN 日志使用，但不打印键名与字段值。
    unknown_count = sum(1 for k in file_cfg if k not in KNOWN_JSON_FIELDS)
    return {
        "mode": mode, "branch": branch, "notion_api_base": api_base,
        "database_id": db_id, "page_id": page_id,
        "task_status_pending": st_pending, "task_status_running": st_running,
        "task_status_done": st_done, "error_status": err_status,
        "status_property": status_prop, "status_type": status_type,
        "poll_interval": poll_interval, "state_file": state_file,
        "local_port": local_port, "max_polls": max_polls, "log_level": log_level,
        "token": token, "unknown_fields": unknown_count,
    }
```
条件：见卡头前提；`build_config` 为纯函数不触网、不读写文件；`--selftest` 直接以受控字典调用本函数验证优先级。
检测/噪声：配置合并本身不产生外部可观测行为；`notion_token` 在返回值中仅作内存字段使用，后续所有日志输出都经 `scrub_text` 脱敏。

### 6. 状态存储与 `<STATE_FILE>` 原子写入

本段实现 `StateStore`：`persist=False` 时（`--selftest`、`--mock`）所有读写只发生在内存字典并累计 `saves` 计数；`persist=True` 时（`--run`）启动用 `load()` 读取并严格校验已有 `<STATE_FILE>`（损坏即退出 3，绝不静默清零重放旧任务），每次 `save()` 用同目录临时文件、`flush` + `os.fsync` 和 `os.replace` 原子替换，POSIX 下临时文件权限设为 `0600`。

以下为 `notion_poll.py` 第 6/17 段。

```python
# notion_poll.py 第 6/17 段：状态存储与 <STATE_FILE> 原子写入

class StateStore:
    """封装 next_cursor、page_last_edited_time、processed_block_ids 的内存与磁盘状态。"""

    def __init__(self, path: str, persist: bool = True) -> None:
        self.path, self.persist = path, persist
        self.data = default_state_dict()
        self.saves = 0

    def load(self) -> None:
        """启动加载已有状态文件；不存在则保持空状态，损坏/越界/权限错误抛 CardError。"""
        if not self.persist:
            return
        try:
            raw = Path(self.path).read_bytes()
        except FileNotFoundError:
            # 首次运行没有状态文件属于正常情况。
            return
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "state file read denied") from exc
        except OSError as exc:
            raise CardError(EXIT_NET, "E_INTERNAL", f"state read failed ({type(exc).__name__})") from exc
        # 大小与 BOM 检查在 JSON 解析之前完成。
        if len(raw) > MAX_STATE_BYTES or raw.startswith(b"\xef\xbb\xbf"):
            raise CardError(EXIT_VERIFY, "E_JSON", "state file too large or has BOM")
        try:
            obj = loads_strict(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise CardError(EXIT_VERIFY, "E_JSON", "state file JSON invalid") from exc
        # 交给结构校验器核对字段类型；校验失败绝不覆盖为新初始状态。
        self.data = validate_state_dict(obj)

    def save(self) -> None:
        """保存当前状态；非持久模式只累计计数，持久模式原子替换目标文件。"""
        self.saves += 1
        if not self.persist:
            return
        p = Path(self.path)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        try:
            # 先创建父目录；写临时文件并 fsync 确保落盘后再替换正式文件。
            p.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            # POSIX 下限制为仅当前用户可读写；状态文件虽不含令牌，仍按最小暴露面处理。
            if os.name == "posix":
                os.chmod(tmp, 0o600)
            os.replace(tmp, p)
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "state file write/replace denied") from exc
        except OSError as exc:
            raise CardError(EXIT_NET, "E_INTERNAL", f"state write failed ({type(exc).__name__})") from exc
        finally:
            # 异常退出时尽力清理残留临时文件；os.replace 成功后 tmp 已不存在，unlink 自动跳过。
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass

    def mark_block(self, block_id: str) -> None:
        """把已处理块 ID 加入列表并保持最多 MAX_PROCESSED_BLOCKS 条（先进先出截断）。"""
        if block_id and block_id not in self.data["processed_block_ids"]:
            self.data["processed_block_ids"].append(block_id)
            self.data["processed_block_ids"] = self.data["processed_block_ids"][-MAX_PROCESSED_BLOCKS:]

    def is_block_done(self, block_id: str) -> bool:
        """查询块 ID 是否已在已处理列表中；供纯页面分支跳过重复块。"""
        return block_id in self.data["processed_block_ids"]
```
条件：见卡头前提；`persist=True` 时对 `<STATE_FILE>` 父目录有创建与读写权限，对目标文件所在目录有重命名权限。
检测/噪声：`--run` 在任务游标更新与每个纯页面任务完成后写 `<STATE_FILE>`（同目录 `.tmp` 创建后原子重命名），对应 Sysmon 11（FileCreate）或 Linux auditd `openat`/`rename` 事件；`--selftest` 与 `--mock` 使用 `persist=False`，不产生磁盘写入。

### 7. HTTP 传输层与响应 JSON 解码

本段定义 `TransportResponse`（统一保存状态码、小写键响应头与原始字节体）、`build_headers`（集中构造 `Authorization` 与 `Notion-Version` 头，供真实 `urllib` 与自检内存桩共用，保证自检覆盖相同头字段）、禁重定向的 `NoRedirectHandler` 与真实传输 `UrllibTransport`。所有 4xx/5xx/3xx HTTP 响应都作为 `TransportResponse` 返回交给上层状态机分类，只有未拿到 HTTP 响应的网络异常才抛 `NotionApiError(status=0)`，且异常消息只带异常类名不带可能含敏感信息的底层原文。

以下为 `notion_poll.py` 第 7/17 段。

```python
# notion_poll.py 第 7/17 段：HTTP 传输层与响应 JSON 解码

class TransportResponse:
    """一次已收到 HTTP 响应的数据载体；headers 的键统一转小写便于大小写无关读取。"""

    def __init__(self, status: int, headers: Mapping[str, str], body: bytes) -> None:
        self.status = int(status)
        self.headers = {str(k).lower(): str(v) for k, v in headers.items()}
        self.body = body


def try_json_dict(resp: TransportResponse) -> dict[str, Any]:
    """尽力把响应体解析为 JSON 对象；非 UTF-8、语法错误或顶层非对象返回 {}（用于 4xx/5xx 错误体）。"""
    try:
        obj = loads_strict(resp.body.decode("utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (UnicodeDecodeError, ValueError):
        return {}


def require_json_dict(resp: TransportResponse) -> dict[str, Any]:
    """解析 2xx 成功响应体并要求顶层为 JSON 对象；失败抛 CardError(3, E_VERIFY)。"""
    try:
        obj = loads_strict(resp.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "2xx response is not valid UTF-8 JSON") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "2xx response JSON top level is not object")
    return obj


def build_headers(token: str, has_body: bool) -> dict[str, str]:
    """构造 Notion API 公共请求头：Bearer 令牌、固定 Notion-Version、JSON Accept/UA 与可选 Content-Type。"""
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Accept": "application/json",
        # 显式 UA 便于靶场归因；真实部署的脚本可改为任意字符串，UA 可伪造只作辅助特征。
        "User-Agent": "cskf-notion-lab/1.0",
    }
    if has_body:
        headers["Content-Type"] = "application/json"
    return headers


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """禁用自动 HTTP 重定向：redirect_request 返回 None 使 urllib 抛出 HTTPError 而不跟随新地址。"""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> None:
        # 返回 None 阻止跨源跳转时把 Authorization 头带到重定向目标。
        return None


class UrllibTransport:
    """基于 urllib.request 的同步 HTTP 传输；复用 opener、固定 SSL 证书校验、限制响应体最大 4 MiB。"""

    def __init__(self, base_url: str, token: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        # 固定加载系统信任库并校验主机名；插入 NoRedirectHandler 后不再自动跟随 301/302/307/308。
        self.opener = urllib.request.build_opener(
            NoRedirectHandler(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def request(self, method: str, target: str, body: Optional[dict]) -> TransportResponse:
        """发送一次 HTTP 请求并返回 TransportResponse；网络/TLS/超时错误抛 NotionApiError(0,...)。"""
        # target 以 / 开头的相对路径拼到基址；令牌只进 Authorization 头，绝不拼进 URL。
        url = self.base_url + target
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=build_headers(self.token, data is not None), method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read(MAX_BODY_BYTES + 1)
                status = int(resp.status)
                hdrs = {str(k).lower(): str(v) for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            # HTTPError 是 URLError 子类，必须先捕获；非 2xx 响应同样带状态码、头与错误体返回上层。
            status = int(exc.code)
            try:
                raw = exc.read(MAX_BODY_BYTES + 1)
            except OSError:
                raw = b""
            hdrs = {str(k).lower(): str(v) for k, v in (exc.headers.items() if exc.headers else [])}
            exc.close()
        except (urllib.error.URLError, TimeoutError, socket.timeout, ssl.SSLError, OSError) as exc:
            # 网络、超时与 TLS 证书校验失败统一转成传输异常；只记异常类名避免原始文本夹带敏感串。
            reason = getattr(exc, "reason", None)
            is_tls = isinstance(exc, ssl.SSLError) or isinstance(reason, ssl.SSLError) or "SSL" in type(exc).__name__
            kind = "tls_verify" if is_tls else "network"
            raise NotionApiError(0, "network_error", f"{kind} error ({type(exc).__name__})") from None
        # 响应体超过 4 MiB 上限拒绝解析，防止异常响应耗尽内存。
        if len(raw) > MAX_BODY_BYTES:
            raise CardError(3, "E_FRAME", "HTTP response body exceeds 4 MiB cap")
        return TransportResponse(status, hdrs, raw)
```
条件：见卡头前提；`UrllibTransport` 只在 `call` 被调用且通过限速器后才真正发出请求；HTTPS 目标使用系统 CA 信任库做证书与主机名校验，无降级开关。
检测/噪声：真实出站产生目标 `IP:443`（或显式 HTTPS 端口）的 TCP/TLS 连接与 HTTP 请求；若发生证书不受信任或主机名不匹配，握手在 TLS 层失败，不发送应用层 HTTP 请求。

### 8. API 请求重试状态机（限速、429、409 重读与 5xx）

本段实现 `NotionHttp.call`：每次循环先调用 `limiter.before_request()` 再发请求（限速覆盖所有重试）。收到 2xx 解析并返回 JSON 对象；429 按 `parse_retry_after` 结果切片休眠后重试；409 调用 `re_read` 重读回调（`dedup=True` 时若回调返回非空字典表示目标副作用已达成，立即按成功返回避免重复追加），随后短退避再重试。401/403/404/400 映射到 D02 对应退出码与短码，网络异常和 5xx 共用指数退避预算。

以下为 `notion_poll.py` 第 8/17 段。

```python
# notion_poll.py 第 8/17 段：API 请求重试状态机（限速、429、409 重读与 5xx）

class NotionHttp:
    """带全局限速与 429/409/5xx 重试状态机的请求执行器；业务方法不直接碰 transport。"""

    def __init__(self, transport: Any, limiter: RateLimiter,
                 sleep_fn: Callable[[float], None], token: str = "") -> None:
        self.transport, self.limiter = transport, limiter
        self.sleep_fn, self.token = sleep_fn, token

    def call(self, method: str, path: str, body: Optional[dict] = None,
             re_read: Optional[Callable[[], Optional[dict]]] = None,
             dedup: bool = False) -> dict[str, Any]:
        """执行一次逻辑 API 调用并按需重试；耗尽预算或遇确定性 4xx 抛 CardError，成功返回 dict。"""
        n429 = n409 = ntrans = 0
        # path 去掉查询串只保留路径部分写日志，避免游标参数刷爆 msg 字段。
        safe_path = scrub_text(path.split("?", 1)[0], self.token, 120)
        while True:
            # 限速器放在循环最前面：每一枪真实 HTTP 请求（含重发）都受 0.35 秒最小间隔约束。
            self.limiter.before_request()
            t0 = self.limiter.clock()
            try:
                resp = self.transport.request(method, path, body)
            except NotionApiError as exc:
                # 本地网络/超时/TLS 错误：无 HTTP 响应，占用 ntrans 退避预算并指数退避。
                ntrans += 1
                emit_log("WARN", "http.retry", 2, f"network error on {method} {safe_path} attempt={ntrans}",
                         err=f"E_NET: {scrub_text(exc.message, self.token, 80)}", secret=self.token)
                if ntrans > MAX_TRANSIENT_RETRIES:
                    raise CardError(EXIT_NET, "E_NET", f"network retries exhausted on {safe_path}") from None
                sleep_slices(self.sleep_fn, min(2.0 ** ntrans, 30.0))
                continue
            # 计算请求耗时（虚拟时钟下真实往返不推进时钟时可能为 0，属预期）。
            dur_ms = int(max(0.0, self.limiter.clock() - t0) * 1000)
            if 200 <= resp.status < 300:
                obj = require_json_dict(resp)
                emit_log("DEBUG", "http.request", 0, f"{method} {safe_path} status={resp.status} req_ok=1",
                         bytes_count=len(resp.body), duration_ms=dur_ms, secret=self.token)
                return obj

            # 非 2xx：解析 Notion error 信封字段并提取 request_id 供审计关联。
            b = try_json_dict(resp)
            code = scrub_text(b.get("code") or "unknown", self.token, 48)
            req_id = scrub_text(b.get("request_id") or resp.headers.get("x-request-id") or "", self.token, 64)
            msg_safe = scrub_text(b.get("message") or "", self.token, 140)

            if resp.status == 429:
                # 429：读取 Retry-After 休眠后重发同一请求，不改变请求体与游标参数。
                n429 += 1
                ra = parse_retry_after(resp.headers.get("retry-after"), b)
                emit_log("WARN", "http.rate_limited", 2,
                         f"HTTP 429 path={safe_path} retry_after={ra}s req_id={req_id}",
                         err=f"E_RATE_LIMIT: code={code}", secret=self.token)
                if n429 > MAX_429_STREAK:
                    raise CardError(EXIT_NET, "E_RATE_LIMIT", f"429 retry streak exhausted on {safe_path}")
                sleep_slices(self.sleep_fn, ra)
                continue

            if resp.status == 409:
                # 409 conflict_error：先重读再重试；幂等场景重读发现已写入则直接返回已达成结果。
                n409 += 1
                emit_log("WARN", "http.conflict", 2,
                         f"HTTP 409 {code} path={safe_path} req_id={req_id}; re-read before retry",
                         err=f"E_NET: HTTP 409 {code} (conflict)", secret=self.token)
                early: Optional[dict] = None
                if re_read is not None:
                    try:
                        early = re_read()
                    except CardError as rerr:
                        # 重读本身失败只记 WARN 不中断主重试计数；权限类重读失败留给下次尝试或直接耗尽。
                        emit_log("WARN", "http.retry", rerr.code, "409 re-read failed",
                                 err=f"{rerr.short}: {rerr.detail}", secret=self.token)
                if dedup and isinstance(early, dict):
                    emit_log("INFO", "http.conflict_dedup", 0, f"409 re-read found result already applied path={safe_path}",
                             secret=self.token)
                    return early
                if n409 > MAX_409_RETRIES:
                    raise CardError(EXIT_NET, "E_NET", f"HTTP 409 {code} retries exhausted on {safe_path}")
                sleep_slices(self.sleep_fn, min(float(2 ** n409), 8.0))
                continue

            # 确定性 4xx 不进入自动重试：按 D02 退出码分类立即抛出。
            if resp.status == 401:
                raise CardError(EXIT_PERM, "E_AUTH", f"HTTP 401 {code} req_id={req_id}")
            if resp.status == 403:
                raise CardError(EXIT_PERM, "E_PERM", f"HTTP 403 {code} (check capabilities) req_id={req_id}")
            if resp.status == 404:
                raise CardError(EXIT_ARG, "E_NOT_FOUND", f"HTTP 404 {code} (missing or not shared) req_id={req_id}")
            if resp.status == 400:
                raise CardError(EXIT_ARG, "E_ARG", f"HTTP 400 {code}: {msg_safe} req_id={req_id}")
            if 300 <= resp.status < 400:
                raise CardError(EXIT_NET, "E_NET", f"HTTP {resp.status} redirect blocked")
            if resp.status >= 500:
                # 5xx 服务端错误：按指数退避重试，共用 ntrans 预算。
                ntrans += 1
                emit_log("WARN", "http.server_error", 2, f"HTTP {resp.status} {code} path={safe_path} req_id={req_id}",
                         err="E_INTERNAL: upstream server error", secret=self.token)
                if ntrans > MAX_TRANSIENT_RETRIES:
                    raise CardError(EXIT_NET, "E_INTERNAL", f"HTTP {resp.status} retries exhausted on {safe_path}")
                sleep_slices(self.sleep_fn, min(2.0 ** ntrans, 30.0))
                continue
            raise CardError(EXIT_NET, "E_NET", f"unexpected HTTP {resp.status} on {safe_path}")
```
条件：见卡头前提；本段每次重试都先经过 `limiter` 限速，`re_read` 回调内部的 API 调用也通过同一个 `NotionHttp` 实例发出而再次受限速器约束。
检测/噪声：可观测到 429 响应后紧跟至少 `Retry-After` 秒的无请求静默窗口再重发原请求；409 响应后紧跟一次 `GET` 重读（页面或子块列表），间隔退避后再重发原 `PATCH`。本段不挪用语义不同的 `E_FRAG`/`E_TIMEOUT` 短码，409 冲突记 `E_NET`（`rc=2`）并保留 `HTTP 409` 字样。

### 9. 富文本/属性解析与 Notion 端点方法封装

本段先给出 `join_rich_text`、`block_text`、`prop_text` 三个纯解析函数（按 Notion 属性 `type` 提取文本），再实现 `NotionApi` 对五类 REST 端点的薄封装：`query_database` 固定组 `filter`/`sorts`/`page_size=10`/`start_cursor`；`patch_page_status` 在 409 时通过 `re_read` 先 `GET` 页面重读再重试；`list_children` 固定 `page_size=100`；`append_children` 在提供 `dedup_marker` 时用子块重读做幂等保护。

以下为 `notion_poll.py` 第 9/17 段。

```python
# notion_poll.py 第 9/17 段：富文本/属性解析与 Notion 端点方法封装

def join_rich_text(items: Any) -> str:
    """拼接 rich_text 或 title 数组的纯文本：优先 plain_text，缺失回退 text.content；总量限 65536 字符。"""
    if not isinstance(items, list):
        return ""
    out: list[str] = []
    for item in items:
        # 跳过非对象元素，防止异常响应结构触发 AttributeError。
        if not isinstance(item, dict):
            continue
        plain = item.get("plain_text")
        if isinstance(plain, str):
            out.append(plain)
            continue
        t = item.get("text")
        if isinstance(t, dict) and isinstance(t.get("content"), str):
            out.append(t["content"])
    return "".join(out)[:65536]


def block_text(b: Any) -> str:
    """提取 block 正文文本（code 与 paragraph 均存放在各自同名键的 rich_text 中）。"""
    if not isinstance(b, dict):
        return ""
    btype = b.get("type")
    payload = b.get(btype) if isinstance(btype, str) else None
    if not isinstance(payload, dict):
        return ""
    return join_rich_text(payload.get("rich_text"))


def prop_text(prop: Any) -> str:
    """从 Notion page property 对象提取字符串值：支持 title/rich_text/select/status/number/url。"""
    if not isinstance(prop, dict):
        return ""
    t = prop.get("type")
    if t in ("title", "rich_text"):
        return join_rich_text(prop.get(t))
    if t in ("select", "status"):
        inner = prop.get(t)
        return str(inner.get("name") or "") if isinstance(inner, dict) else ""
    if t == "number":
        val = prop.get("number")
        return str(val) if val is not None and not isinstance(val, bool) else ""
    if t in ("url", "email", "phone_number"):
        val = prop.get(t)
        return str(val) if val is not None else ""
    # 未带 type 或未知类型时做保守回退：尝试 rich_text/title 数组。
    return join_rich_text(prop.get("rich_text") or prop.get("title"))


class NotionApi:
    """面向清单链路的五个端点方法封装；所有 HTTP 细节与重试交由内部 NotionHttp 处理。"""

    def __init__(self, http: NotionHttp) -> None:
        self.http = http

    def query_database(self, database_id: str, status_prop: str, status_type: str,
                       pending_status: str, start_cursor: Optional[str] = None) -> dict[str, Any]:
        """POST /v1/databases/<DATABASE_ID>/query：按状态过滤、last_edited_time 升序、page_size=10 与游标翻页。"""
        body: dict[str, Any] = {
            # status_type 为 "status" 时生成 {"property":...,"status":{"equals":...}}；select 列换 select 键。
            "filter": {"property": status_prop, status_type: {"equals": pending_status}},
            "sorts": [{"timestamp": "last_edited_time", "direction": "ascending"}],
            "page_size": DB_PAGE_SIZE,
        }
        # 首页不带 start_cursor；后续页只在游标非空时加入该字段。
        if start_cursor:
            body["start_cursor"] = start_cursor
        return self.http.call("POST", f"/v1/databases/{database_id}/query", body)

    def get_page(self, page_id: str) -> dict[str, Any]:
        """GET /v1/pages/<PAGE_ID>：读取页面属性与 last_edited_time。"""
        return self.http.call("GET", f"/v1/pages/{page_id}")

    def patch_page_status(self, page_id: str, status_prop: str, status_type: str, value: str) -> dict[str, Any]:
        """PATCH /v1/pages/<PAGE_ID> 更新状态列；409 时先 GET 重读页面属性与 last_edited_time 再重试。"""
        body = {"properties": {status_prop: {status_type: {"name": value}}}}
        # dedup=False：重读只刷新冲突上下文，重读返回的页面对象不当作 PATCH 结果，仍重发 PATCH。
        re_read = lambda: self.get_page(page_id)
        return self.http.call("PATCH", f"/v1/pages/{page_id}", body, re_read=re_read, dedup=False)

    def list_children(self, block_id: str, page_size: int = BLOCK_PAGE_SIZE,
                      start_cursor: Optional[str] = None) -> dict[str, Any]:
        """GET /v1/blocks/<PAGE_ID>/children?page_size=100（可带 start_cursor）读取页面子块列表。"""
        params = {"page_size": str(page_size)}
        if start_cursor:
            params["start_cursor"] = start_cursor
        target = f"/v1/blocks/{block_id}/children?{urllib.parse.urlencode(params)}"
        return self.http.call("GET", target)

    def append_children(self, block_id: str, children: list[dict],
                        dedup_marker: Optional[str] = None) -> dict[str, Any]:
        """PATCH /v1/blocks/<PAGE_ID>/children 追加子块；带 marker 时 409 重读检查是否已写入实现幂等。"""
        re_read: Optional[Callable[[], Optional[dict]]] = None
        if dedup_marker:
            marker = dedup_marker

            def check_existing() -> Optional[dict]:
                # 最多回查前 5 页子块；发现同一任务结果标记说明此前追加已生效，返回合成成功响应。
                cur: Optional[str] = None
                for _ in range(5):
                    resp = self.list_children(block_id, BLOCK_PAGE_SIZE, start_cursor=cur)
                    items = resp.get("results")
                    if isinstance(items, list):
                        for b in items:
                            if marker in block_text(b):
                                return {"object": "list", "results": [], "has_more": False,
                                        "next_cursor": None, "already_applied": True}
                    if not resp.get("has_more") or not isinstance(resp.get("next_cursor"), str):
                        break
                    cur = str(resp["next_cursor"])
                # 未找到已写入标记：返回 None 让上层在退避后重发 PATCH。
                return None

            re_read = check_existing
        payload = {"children": children}
        return self.http.call("PATCH", f"/v1/blocks/{block_id}/children", payload,
                              re_read=re_read, dedup=bool(dedup_marker))
```
条件：见卡头前提；`database_id`/`page_id`/`block_id` 均已在配置或响应校验中约束为 UUID 形态再拼入路径；`status_type` 只取 `status` 或 `select`。
检测/噪声：直接对应清单中的 REST 调用序列——`POST .../query`、`GET .../pages/<id>`、`PATCH .../pages/<id>`、`GET .../blocks/<id>/children?page_size=100` 与 `PATCH .../blocks/<id>/children`；路径和 `Notion-Version` 头只在受控 TLS 解密或本地 mock 视角明文可见。

### 10. 结果代码块分片、任务解析与教学执行器

本段实现 `task_log_id`（非 16hex 任务号映射为 SHA-256 前 16 位）、`clean_raw_tid`（清洗结果标记中的任务号字符集）、`chunk_text`（按 2000 字符无损切分）、`build_result_blocks`（构造带 `CSKF-RESULT` 首行的 `plain text` 代码块）、`parse_db_task`、`parse_page_block_tasks`（识别 `CSKF-TASK ` 指令行）与 `execute_op`（严格只处理 `ping`/`echo` 的纯函数）。

以下为 `notion_poll.py` 第 10/17 段。

```python
# notion_poll.py 第 10/17 段：结果代码块分片、任务解析与教学执行器

def task_log_id(raw_tid: str) -> str:
    """返回符合 D02 日志 task_id 格式的 16 位小写 hex：已是该格式直接用，否则取 SHA-256 前 16 位。"""
    return raw_tid if TID_HEX_RE.fullmatch(raw_tid) else hashlib.sha256(raw_tid.encode("utf-8")).hexdigest()[:16]


def clean_raw_tid(raw: Any, fallback: str) -> str:
    """校验用于 CSKF-RESULT 首行标记的任务号：只允许 [A-Za-z0-9_.:-] 且 <=64 字符，否则哈希派生安全回退。"""
    if isinstance(raw, str) and RAW_TID_RE.fullmatch(raw):
        return raw
    # 回退标识只取字符哈希，绝不把含空格/换行的原始字段直接写进标记行。
    return "t" + hashlib.sha256(str(fallback).encode("utf-8")).hexdigest()[:15]


def chunk_text(s: str, size: int = RICH_TEXT_MAX) -> list[str]:
    """把 Python 字符串按码点切成不超过 size（默认 2000）的片段；顺序拼接严格还原原文。"""
    if size < 1:
        raise ValueError("chunk size must be positive")
    return [s[i:i + size] for i in range(0, len(s), size)]


def build_result_blocks(raw_tid: str, ok: bool, detail: str) -> list[dict[str, Any]]:
    """构造追加结果用的 code 块列表：首行 CSKF-RESULT 标记 + 正文，按 2000 字符/100 项分装。"""
    status_word = "ok" if ok else "error"
    content = f"{RESULT_LINE_PREFIX} task_id={raw_tid} status={status_word}\n{detail}"
    pieces = chunk_text(content, RICH_TEXT_MAX) or [""]
    blocks: list[dict[str, Any]] = []
    # 每 RICH_TEXT_MAX_ITEMS(100) 个 rich_text 元素装进一个 code 块；8192 字符输入最多 1 个块 5 个元素。
    for start in range(0, len(pieces), RICH_TEXT_MAX_ITEMS):
        group = pieces[start:start + RICH_TEXT_MAX_ITEMS]
        rich = [{"type": "text", "text": {"content": p}} for p in group]
        blocks.append({"object": "block", "type": "code",
                       "code": {"rich_text": rich, "language": "plain text"}})
    # 单次追加不超过 API 的 100 块硬上限；教学输入上限下这里恒为 1。
    return blocks[:BLOCK_APPEND_MAX]


def has_result_for(existing_texts: list[str], raw_tid: str) -> bool:
    """判断已有文本列表中是否已存在同一任务号的结果标记（带尾部空格防止前缀误匹配）。"""
    needle = f"{RESULT_LINE_PREFIX} task_id={raw_tid} "
    return any(needle in t for t in existing_texts)


def parse_db_task(page: dict[str, Any]) -> tuple[str, str, str]:
    """从 query 返回的 page 对象解析 (raw_tid, op, args) 三个属性；缺失属性按空串交给执行器判拒绝。"""
    props = page.get("properties")
    if not isinstance(props, dict):
        props = {}
    pid = str(page.get("id") or "unknown-page")
    raw_tid = clean_raw_tid(prop_text(props.get("task_id")), pid)
    op = prop_text(props.get("op")).strip()
    args = prop_text(props.get("args"))
    return raw_tid, op, args


def execute_op(op: str, args: str) -> tuple[bool, str]:
    """教学执行器：仅支持 ping->pong 与 echo->args(<=8192 字符)，返回 (是否成功, 输出文本)；永不调用系统命令。"""
    # 刻意只用纯字符串计算：源码不含 subprocess、os.system、eval 或 exec。
    if op == "ping":
        return True, "pong"
    if op == "echo":
        return True, args[:MAX_ECHO_CHARS]
    # 未知/空 op 归为可回传的教学失败（驱动页面状态进入 <ERROR>），不抛未捕获异常。
    return False, f"unsupported op {scrub_text(op, limit=40)!r}; allowed only ping, echo"


def parse_page_block_tasks(blocks: list[Any]) -> list[tuple[str, Optional[dict[str, Any]]]]:
    """扫描纯页面子块：返回含 CSKF-TASK 行的 (block_id, 解析出的JSON对象或None) 列表，每块取首条指令。"""
    found: list[tuple[str, Optional[dict[str, Any]]]] = []
    for b in blocks:
        if not isinstance(b, dict) or b.get("type") not in ("code", "paragraph"):
            continue
        bid = b.get("id")
        if not isinstance(bid, str) or not bid:
            continue
        for line in block_text(b).splitlines():
            # 结果代码块以 CSKF-RESULT 开头，不会命中 CSKF-TASK 前缀。
            if not line.startswith(TASK_LINE_PREFIX):
                continue
            raw_json = line[len(TASK_LINE_PREFIX):].strip()
            try:
                obj = loads_strict(raw_json)
            except ValueError:
                obj = None
            # JSON 非对象（如数组、数字）也视为非法指令，返回 None 由调用方拒绝并标记已读。
            found.append((bid, obj if isinstance(obj, dict) else None))
            break
    return found
```
条件：见卡头前提；本段全部为纯内存函数，不执行外部命令、不访问文件与网络。
检测/噪声：`build_result_blocks` 决定追加到 Notion 页面的代码块形态——`language="plain text"`、`CSKF-RESULT` 首行与按 2000 字符切分的多个 `rich_text` 元素，是受控代理/页面历史中可识别的结构指纹；`execute_op` 本身不产生子进程或脚本执行事件（这与执行真实 shell 命令的控制通道有明显主机侧差异）。

### 11. 数据库分支：状态迁移与两阶段翻页轮询

本段实现数据库分支的核心链路：`process_db_task` 先 `PATCH` 状态为 `<TASK_STATUS_RUNNING>`，再执行教学 `op` 并 `PATCH /v1/blocks/<PAGE_ID>/children` 追加结果代码块，最后标 `<TASK_STATUS_DONE>` 或错误态；若追加结果阶段遇到非权限类失败，先尽力标一次错误态再抛出原异常。`poll_db_once` 按第 4 条易错点采用两阶段：先只用 `start_cursor`/`has_more`/`next_cursor` 翻完整个 `<TASK_STATUS_PENDING>` 查询快照（每页把 `next_cursor` 写进 `<STATE_FILE>` 并打日志），再逐个处理收齐的任务。

以下为 `notion_poll.py` 第 11/17 段。

```python
# notion_poll.py 第 11/17 段：数据库分支状态迁移与两阶段翻页轮询

def process_db_task(api: NotionApi, cfg: dict[str, Any], store: StateStore, page: Any) -> str:
    """处理单个数据库任务行：RUNNING -> 教学执行 -> 追加结果代码块 -> DONE 或错误态；返回 done/error。"""
    if not isinstance(page, dict) or not isinstance(page.get("id"), str) or not page["id"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "query result item missing valid page id")
    pid = page["id"]
    raw_tid, op, args = parse_db_task(page)
    ltid = task_log_id(raw_tid)
    sp, st = cfg["status_property"], cfg["status_type"]
    token = cfg["token"]

    # 第一步：PATCH 状态列为 <TASK_STATUS_RUNNING> 完成认领（该页随之退出下一次 PENDING 过滤集）。
    api.patch_page_status(pid, sp, st, cfg["task_status_running"])
    emit_log("INFO", "task.running", 0, f"claim page={pid} status={cfg['task_status_running']}",
             task_id=ltid, secret=token)

    # 第二步：纯内存教学执行（ping/echo），不产生系统命令或子进程。
    ok, detail = execute_op(op, args)
    blocks = build_result_blocks(raw_tid, ok, detail)
    marker = f"{RESULT_LINE_PREFIX} task_id={raw_tid} "
    try:
        # 第三步：PATCH /v1/blocks/<pid>/children 追加结果 code 块，带 marker 使 409 重读具备幂等性。
        api.append_children(pid, blocks, dedup_marker=marker)
    except CardError as exc:
        # 结果追加失败且非权限/鉴权终止类错误：尽力把页面标为错误态避免静默滞留 Running，再抛原异常。
        if exc.code != EXIT_PERM:
            try:
                api.patch_page_status(pid, sp, st, cfg["error_status"])
            except CardError:
                pass
        raise

    emit_log("INFO", "result.appended", 0, f"result code block appended to page={pid}",
             task_id=ltid, bytes_count=len(detail.encode("utf-8")), secret=token)
    # 第四步：按执行结果标 <TASK_STATUS_DONE> 或错误态（默认 Error）。
    if ok:
        api.patch_page_status(pid, sp, st, cfg["task_status_done"])
        emit_log("INFO", "task.done", 0, f"task finished status={cfg['task_status_done']}",
                 task_id=ltid, bytes_count=len(detail.encode("utf-8")), secret=token)
        return "done"
    api.patch_page_status(pid, sp, st, cfg["error_status"])
    # 毒丸/非法指令不阻塞队列：标错误态后返回，让本轮后续任务继续处理。
    emit_log("WARN", "task.error", 1, f"task rejected status={cfg['error_status']}",
             task_id=ltid, err=f"E_ARG: {scrub_text(detail, token, 150)}", secret=token)
    return "error"


def poll_db_once(api: NotionApi, cfg: dict[str, Any], store: StateStore) -> dict[str, int]:
    """执行一轮数据库轮询：阶段一收齐 PENDING 分页快照并记录 next_cursor，阶段二逐个处理。"""
    pending: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    cursor: Optional[str] = None   # 新一轮查询永远从头开始；start_cursor 只用于本轮翻页
    batches = 0

    # 阶段一：只发 POST query，不修改任何行状态，保证 last_edited_time 排序与游标位置稳定。
    while True:
        resp = api.query_database(cfg["database_id"], cfg["status_property"], cfg["status_type"],
                                  cfg["task_status_pending"], start_cursor=cursor)
        results = resp.get("results")
        has_more = resp.get("has_more")
        nc = resp.get("next_cursor")
        if not isinstance(results, list) or not isinstance(has_more, bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "query response missing results list or bool has_more")
        if nc is not None and not isinstance(nc, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "query next_cursor must be string or null")
        for item in results:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "query result entry missing string id")
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                pending.append(item)
        # 游标推进与持久化：has_more=false 后本地 next_cursor 归零为 None（本轮已翻完）。
        cursor = nc if has_more else None
        if has_more and not cursor:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "has_more=true but next_cursor is empty")
        store.data["next_cursor"] = cursor
        store.save()
        emit_log("INFO", "query.batch", 0,
                 f"query results={len(results)} has_more={int(has_more)} next_cursor={cursor or 'null'} page_size={DB_PAGE_SIZE}",
                 bytes_count=len(json.dumps(results)), secret=cfg["token"])
        batches += 1
        if not has_more:
            break
        if batches >= 100:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "query pagination exceeded 100 batches safety cap")

    # 阶段二：快照已收齐，再逐行执行 RUNNING -> 结果块 -> DONE/ERROR；未恢复的单项错误向上抛出由 main 收束。
    done_n = err_n = 0
    for page in pending:
        outcome = process_db_task(api, cfg, store, page)
        if outcome == "done":
            done_n += 1
        else:
            err_n += 1
    return {"tasks": len(pending), "done": done_n, "error": err_n, "batches": batches}
```
条件：见卡头前提；目标数据库已分享给集成且状态列存在 `<TASK_STATUS_PENDING>`、`<TASK_STATUS_RUNNING>`、`<TASK_STATUS_DONE>` 与错误态选项；数据库分支内 `pid` 取自 `results[].id`。
检测/噪声：每轮至少一次 `POST /v1/databases/<DATABASE_ID>/query`；有 N 个待处理任务时产生 N 组「`PATCH page`（Running）→ `PATCH blocks/<pid>/children` → `PATCH page`（Done/Error）」三连写序列，这是与普通只读同步脚本最显著的行为差异。两阶段翻页使多页时先连续出现若干次 `POST query`，随后才开始密集的 PATCH。

### 12. 纯页面分支与轮询主循环

本段实现 `poll_page_once`（读 `GET /v1/pages/<PAGE_ID>` 的 `last_edited_time`，未变化直接返回不拉子块；变化才分页拉 `GET /v1/blocks/<PAGE_ID>/children?page_size=100` 并解析 `CSKF-TASK` 指令、去重执行、追加结果块、最后重读页面刷新水位）和 `run_poll_loop`（按 `--branch` 选择分支、按 `<POLL_INTERVAL>` 等待并支持 `--max-polls` 轮数与 Ctrl+C 中断）。

以下为 `notion_poll.py` 第 12/17 段。

```python
# notion_poll.py 第 12/17 段：纯页面分支与轮询主循环

def poll_page_once(api: NotionApi, cfg: dict[str, Any], store: StateStore) -> dict[str, int]:
    """纯页面分支单轮：比较 last_edited_time，变化才拉 children 处理任务，写完结果刷新水位防自触发。"""
    pid = cfg["page_id"]
    page = api.get_page(pid)
    ts = page.get("last_edited_time")
    if not isinstance(ts, str) or not ts:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "page response missing last_edited_time")
    # 水位未变：不调用 GET children，本轮只产生 1 次轻量 GET page 请求。
    if store.data["page_last_edited_time"] == ts:
        emit_log("DEBUG", "page.unchanged", 0, "last_edited_time unchanged; skip children fetch", secret=cfg["token"])
        return {"children_fetched": 0, "executed": 0, "answered": 0, "rejected": 0, "unchanged": 1}

    # last_edited_time 变化或首次运行：分页拉取全部子块，固定 page_size=100。
    blocks: list[Any] = []
    cur: Optional[str] = None
    pages = 0
    while True:
        resp = api.list_children(pid, BLOCK_PAGE_SIZE, start_cursor=cur)
        items = resp.get("results")
        has_more = resp.get("has_more")
        nc = resp.get("next_cursor")
        if not isinstance(items, list) or not isinstance(has_more, bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "children response missing results/has_more")
        blocks.extend(items)
        cur = nc if has_more else None
        if has_more and (not cur or not isinstance(cur, str)):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "children has_more=true without valid next_cursor")
        pages += 1
        if not has_more:
            break
        if pages >= 20:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "children pagination exceeded 20 pages safety cap")
    store.data["next_cursor"] = cur

    # 缓存已存在的结果块文本，用于崩溃恢复后的结果标记幂等判断。
    existing_texts = [block_text(b) for b in blocks if isinstance(b, dict) and block_text(b)]
    executed = answered = rejected = 0
    for bid, obj in parse_page_block_tasks(blocks):
        if store.is_block_done(bid):
            continue
        if obj is None:
            # 毒丸块：记警告、标记块 ID 已处理并落盘，后续轮次不再因它拉取或报错。
            store.mark_block(bid)
            rejected += 1
            store.save()
            emit_log("WARN", "page.task_rejected", 3, f"invalid CSKF-TASK block_id={bid}",
                     err="E_JSON: task line is not a valid JSON object", secret=cfg["token"])
            continue
        raw_tid = clean_raw_tid(obj.get("task_id"), bid)
        ltid = task_log_id(raw_tid)
        op = obj.get("op") if isinstance(obj.get("op"), str) else ""
        raw_args = obj.get("args")
        args = raw_args if isinstance(raw_args, str) else (json.dumps(raw_args, ensure_ascii=False) if raw_args is not None else "")

        # 已有结果标记说明本任务此前已回传（例如上次在保存状态前退出），只补记块 ID 不重复执行。
        if has_result_for(existing_texts, raw_tid):
            store.mark_block(bid)
            answered += 1
            store.save()
            emit_log("INFO", "task.dedup", 0, f"skip block={bid}: result already present", task_id=ltid, secret=cfg["token"])
            continue
        ok, detail = execute_op(op, args)
        # 独立纯页面没有数据库状态列，只向页面正文追加结果代码块。
        api.append_children(pid, build_result_blocks(raw_tid, ok, detail),
                            dedup_marker=f"{RESULT_LINE_PREFIX} task_id={raw_tid} ")
        store.mark_block(bid)
        existing_texts.append(f"{RESULT_LINE_PREFIX} task_id={raw_tid} status=ok")
        store.save()
        executed += 1
        emit_log("INFO" if ok else "WARN", "task.done" if ok else "task.error", 0 if ok else 1,
                 f"page branch task finished ok={int(ok)}", task_id=ltid,
                 err=None if ok else f"E_ARG: {scrub_text(detail, cfg['token'], 150)}", secret=cfg["token"])

    # 自有追加结果会刷新页面 last_edited_time：写过后重读页面拿最新水位保存，避免下一轮被自身写入触发。
    new_ts = ts
    if executed > 0:
        fresh = api.get_page(pid).get("last_edited_time")
        if isinstance(fresh, str) and fresh:
            new_ts = fresh
    store.data["page_last_edited_time"] = new_ts
    store.save()
    emit_log("INFO", "page.polled", 0,
             f"children={len(blocks)} executed={executed} answered={answered} rejected={rejected}", secret=cfg["token"])
    return {"children_fetched": len(blocks), "executed": executed, "answered": answered,
            "rejected": rejected, "unchanged": 0}


def run_poll_loop(api: NotionApi, cfg: dict[str, Any], store: StateStore) -> None:
    """按 --branch 循环执行数据库或纯页面单轮轮询，直到 --max-polls 达到或外部 Ctrl+C。"""
    rounds = 0
    while True:
        if cfg["branch"] == "db":
            stats = poll_db_once(api, cfg, store)
        else:
            stats = poll_page_once(api, cfg, store)
        rounds += 1
        emit_log("INFO", "poll.done", 0, f"round={rounds} stats={json.dumps(stats, sort_keys=True)}",
                 secret=cfg["token"])
        # max_polls=0 表示 --run 持续轮询；达到指定轮数则正常返回由 main 退出 0。
        if cfg["max_polls"] > 0 and rounds >= cfg["max_polls"]:
            return
        # 轮间等待 <POLL_INTERVAL>，使用 <=2 秒切片保证 Ctrl+C 延迟不超过 2 秒。
        sleep_slices(time.sleep, float(cfg["poll_interval"]))
```
条件：见卡头前提；纯页面分支要求 `<PAGE_ID>` 已分享给集成并允许 Insert content；`<STATE_FILE>` 在 `--run` 下持久保存水位，删除该文件会使下一轮把当前页面内容当作「首次见到」重新检查（已有 `CSKF-RESULT` 标记的任务仍由幂等逻辑跳过）。
检测/噪声：空闲轮次的特征为周期固定（`<POLL_INTERVAL>`）的单次 `GET /v1/pages/<PAGE_ID>` 小响应；有写入的轮次出现 `GET page` → `GET blocks/.../children?page_size=100` → 若干 `PATCH blocks/.../children` → 收尾 `GET page` 序列。若页面上同时有人类协作者编辑，页面 `last_edited_time` 也会被推动，但块 ID 去重使无关文本块不会触发任务执行。

### 13. 共享内存模型 `FakeNotionBackend`（一）：数据模型与序列化

为让 `--selftest`（直接内存调用、零套接字）与 `--mock`（真实 HTTP 服务监听 `127.0.0.1`）验证**同一套** Notion 语义，本段实现内存模型后端的数据部分：页面简表、子块列表、逻辑时间戳（每次写入递增秒，保证 `last_edited_time` 单调且排序可预期）、合成 UUID 生成、`rich_text` 构造与 `page_json` 序列化。`server_page_cap` 可把服务端单页返回条数压低到 2，用来在客户端固定请求 `page_size=10` 的情况下触发 `has_more=true` 与 `start_cursor` 翻页。

以下为 `notion_poll.py` 第 13/17 段。

```python
# notion_poll.py 第 13/17 段：共享内存模型 FakeNotionBackend（一）数据模型与序列化

def make_rich_items(text: str) -> list[dict[str, Any]]:
    """构造符合 Notion 结构的 rich_text 数组（按 2000 字符分片，含 plain_text 与 text.content）。"""
    return [{"type": "text", "text": {"content": p}, "plain_text": p} for p in chunk_text(text)]


class FakeNotionBackend:
    """内存版最小 Notion 语义模型：支持数据库 query、page 读写、子块读写及 429/409 故障注入。"""

    def __init__(self, db_id: str, page_id: str, token: str, server_page_cap: int = 0) -> None:
        self.db_id, self.page_id, self.token = db_id, page_id, token
        self.server_page_cap = server_page_cap
        self.status_prop_name, self.status_type = "Status", "status"
        self.simple: dict[str, dict[str, Any]] = {}
        self.blocks: dict[str, list[dict[str, Any]]] = {}
        # 预置纯页面分支目标页：in_db=False 使其不出现在数据库 query 结果中。
        base_edited = "2026-12-23T08:00:00Z"
        self.simple[page_id] = {"status": "", "task_id": "", "op": "", "args": "",
                                "in_db": False, "edited": base_edited, "status_type": "status"}
        self.blocks[page_id] = []
        self.seq, self.clock_n, self.req_n = 1000, 0, 0
        self.audit: list[dict[str, Any]] = []
        # 故障注入旋钮：首 N 次 query 回 429，首 N 次页面 PATCH 回 409。
        self.inject_429_queries = 0
        self.retry_after_sec = 1
        self.inject_409_patch = 0
        self.stats = {"n429": 0, "n409": 0, "queries": 0}

    @staticmethod
    def _id(prefix: int, n: int) -> str:
        """按前缀序号生成满足 UUID 正则的合成十六进制标识（不含真实对象 ID）。"""
        return f"{prefix:08d}-0000-4000-8000-{n:012d}"

    def _tick(self) -> str:
        """推进逻辑时钟并返回 YYYY-MM-DDTHH:MM:SSZ 字符串（同秒递增保证字典序即时间序）。"""
        self.clock_n += 1
        return f"2026-12-23T08:{self.clock_n // 60:02d}:{self.clock_n % 60:02d}Z"

    def add_task_page(self, task_id: str, op: str, args: str, status: str = "Pending") -> str:
        """向测试数据库预置一行任务页并返回其合成页面 ID。"""
        self.seq += 1
        pid = self._id(10, self.seq)
        self.simple[pid] = {"status": status, "task_id": task_id, "op": op, "args": args,
                            "in_db": True, "edited": self._tick(), "status_type": "status"}
        self.blocks[pid] = []
        return pid

    def add_block(self, pid: str, btype: str, text: str) -> str:
        """模拟测试人员或外部编辑器向页面追加一个段落/代码块并刷新页面 last_edited_time。"""
        if pid not in self.simple or btype not in ("code", "paragraph"):
            raise ValueError("unknown page or block type")
        self.seq += 1
        bid = self._id(20, self.seq)
        body: dict[str, Any] = {"rich_text": make_rich_items(text)}
        if btype == "code":
            body["language"] = "plain text"
        self.blocks[pid].append({"object": "block", "id": bid, "type": btype, btype: body})
        self.simple[pid]["edited"] = self._tick()
        return bid

    def page_json(self, pid: str) -> dict[str, Any]:
        """把内部任务简表序列化为 Notion page 对象（Status、task_id、op、args 四列）。"""
        s = self.simple[pid]
        st, st_type = s["status"], s["status_type"]
        props: dict[str, Any] = {
            self.status_prop_name: {"id": "st", "type": st_type, st_type: {"name": st}},
            "task_id": {"id": "t", "type": "rich_text", "rich_text": make_rich_items(s["task_id"])},
            # op 为空时按 Notion 习惯用 select=None 表示未设置。
            "op": {"id": "o", "type": "select", "select": {"name": s["op"]} if s["op"] else None},
            "args": {"id": "a", "type": "rich_text", "rich_text": make_rich_items(s["args"])},
        }
        return {"object": "page", "id": pid, "created_time": "2026-12-23T08:00:00Z",
                "last_edited_time": s["edited"], "archived": False, "properties": props}
```
条件：见卡头前提；本段纯内存数据结构，只在 `--selftest` 与 `--mock` 内实例化（实际实例化的是第 14 段子类 `MockNotionModel`），`--run` 不创建。
检测/噪声：无独立外部行为；页面 ID 前缀为 `00000010-...`、块 ID 前缀为 `00000020-...`（均为 `00000000-4000-8000` 中段的合成 UUID），不会与真实 Notion 对象混淆。

### 14. 共享内存模型 `FakeNotionBackend`（二）路由、分页与故障注入 + 内存传输桩

本段子类 `MockNotionModel` 实现 `handle`：按 `Authorization` Bearer 与 `Notion-Version` 校验请求头，记录每次请求（方法、路径、查询串、体、状态码）到 `audit` 供不变量断言使用；实现三个核心路由（query、page GET/PATCH、blocks children GET/PATCH），并在 query 时按位置游标在 `last_edited_time` 升序全集上切分。同段给出 `MemoryTransport`，让 `NotionHttp` 无需套接字即可通过 `MockNotionModel` 跑完整协议流程。

以下为 `notion_poll.py` 第 14/17 段。

```python
# notion_poll.py 第 14/17 段：FakeNotionBackend 路由与 MemoryTransport 内存传输桩

# 通过子类把 HTTP 路由补齐到第 13 段的数据模型上，保持段边界落在类边界而不拆分单个类定义。
class MockNotionModel(FakeNotionBackend):
    """在 FakeNotionBackend 数据模型上补齐 HTTP 路由入口 handle。"""

    def handle(self, method: str, target: str,
               body: dict[str, Any], headers: Mapping[str, str]) -> tuple[int, dict[str, Any], dict[str, str]]:
        """处理一个 API 请求并返回 (HTTP状态码, 响应JSON对象, 附加响应头)；记录审计序列。"""
        h = {str(k).lower(): str(v) for k, v in headers.items()}
        u = urllib.parse.urlsplit(target)
        path, qs = u.path, urllib.parse.parse_qs(u.query)
        self.req_n += 1
        rid = f"req-{self.req_n:06d}"
        extra: dict[str, str] = {"x-request-id": rid}
        auth_ok = h.get("authorization") == f"Bearer {self.token}"
        ver = h.get("notion-version", "")
        entry: dict[str, Any] = {"method": method, "path": path, "target": target, "query": u.query,
                                 "body": body, "status": 0, "auth_ok": auth_ok, "version": ver}
        self.audit.append(entry)

        def finish(st: int, obj: dict[str, Any]) -> tuple[int, dict[str, Any], dict[str, str]]:
            entry["status"] = st
            return st, obj, extra

        def err(st: int, code: str, msg: str) -> dict[str, Any]:
            return {"object": "error", "status": st, "code": code, "message": msg, "request_id": rid}

        # 先校验 Bearer 令牌与 Notion-Version 头：任何漏头/错头都会返回真实形态的 401/400。
        if not auth_ok:
            return finish(401, err(401, "unauthorized", "invalid bearer token"))
        if ver != NOTION_VERSION:
            return finish(400, err(400, "validation_error", f"Notion-Version must be {NOTION_VERSION}"))

        # 路由一：POST /v1/databases/<DATABASE_ID>/query（状态过滤 + last_edited_time 升序 + 位置游标）。
        m_db = re.fullmatch(r"/v1/databases/([^/]+)/query", path)
        if m_db and method == "POST":
            if m_db.group(1) != self.db_id:
                return finish(404, err(404, "object_not_found", "database not shared or missing"))
            self.stats["queries"] += 1
            if self.inject_429_queries > 0:
                # 注入限流：带 Retry-After 响应头与 rate_limited 错误体。
                self.inject_429_queries -= 1
                self.stats["n429"] += 1
                extra["Retry-After"] = str(self.retry_after_sec)
                return finish(429, err(429, "rate_limited", "rate limited, slow down"))
            flt = body.get("filter") if isinstance(body.get("filter"), dict) else {}
            st_in = flt.get(self.status_type) or flt.get("status") or flt.get("select")
            want = st_in.get("equals") if isinstance(st_in, dict) else None
            self.status_prop_name = str(flt.get("property") or self.status_prop_name)
            sorts = body.get("sorts")
            if (not isinstance(sorts, list) or not sorts or not isinstance(sorts[0], dict)
                    or sorts[0].get("timestamp") != "last_edited_time" or sorts[0].get("direction") != "ascending"):
                return finish(400, err(400, "validation_error", "sorts must order by last_edited_time ascending"))
            # 在全部数据库行的 (last_edited_time, id) 升序全集上按 start_cursor 定位后切位置，模拟位置游标。
            all_sorted = sorted([p for p, s in self.simple.items() if s["in_db"]],
                                key=lambda p: (self.simple[p]["edited"], p))
            start = body.get("start_cursor")
            pos = 0
            if start:
                if not isinstance(start, str) or start not in all_sorted:
                    return finish(400, err(400, "validation_error", "invalid start_cursor"))
                pos = all_sorted.index(start) + 1
            matched = [p for p in all_sorted[pos:] if self.simple[p]["status"] == want]
            req_size = body.get("page_size") or 10
            eff = min(int(req_size), self.server_page_cap) if self.server_page_cap else int(req_size)
            take = matched[:eff]
            hm = len(matched) > len(take)
            nc = take[-1] if hm and take else None
            return finish(200, {"object": "list", "results": [self.page_json(p) for p in take],
                                "has_more": hm, "next_cursor": nc, "type": "page", "page": {}})

        # 路由二：GET/PATCH /v1/pages/<id>。
        m_pg = re.fullmatch(r"/v1/pages/([^/]+)", path)
        if m_pg and method in ("GET", "PATCH"):
            pid = m_pg.group(1)
            if pid not in self.simple:
                return finish(404, err(404, "object_not_found", "page not found"))
            if method == "GET":
                return finish(200, self.page_json(pid))
            if self.inject_409_patch > 0:
                # 注入一次并发冲突 409，测试客户端重读页面再重试的分支。
                self.inject_409_patch -= 1
                self.stats["n409"] += 1
                return finish(409, err(409, "conflict_error", "page updated concurrently"))
            props = body.get("properties")
            if not isinstance(props, dict):
                return finish(400, err(400, "validation_error", "properties object required"))
            for k, v in props.items():
                inner = (v.get("status") or v.get("select")) if isinstance(v, dict) else None
                if isinstance(inner, dict) and isinstance(inner.get("name"), str):
                    self.status_prop_name = k
                    self.simple[pid]["status"] = inner["name"]
                    self.simple[pid]["status_type"] = "status" if "status" in v else "select"
                    self.simple[pid]["edited"] = self._tick()
            return finish(200, self.page_json(pid))

        # 路由三：GET/PATCH /v1/blocks/<id>/children。
        m_bl = re.fullmatch(r"/v1/blocks/([^/]+)/children", path)
        if m_bl and method in ("GET", "PATCH"):
            bid = m_bl.group(1)
            if bid not in self.blocks:
                return finish(404, err(404, "object_not_found", "block parent not found"))
            lst = self.blocks[bid]
            if method == "GET":
                try:
                    ps = int(qs.get("page_size", ["100"])[0])
                except ValueError:
                    return finish(400, err(400, "validation_error", "bad page_size"))
                cur = qs.get("start_cursor", [None])[0]
                idx = 0
                if cur:
                    pos_list = [i for i, b in enumerate(lst) if b.get("id") == cur]
                    if not pos_list:
                        return finish(400, err(400, "validation_error", "bad children start_cursor"))
                    idx = pos_list[0] + 1
                part = lst[idx:idx + ps]
                hm = len(lst) > idx + len(part)
                nc = part[-1]["id"] if hm and part else None
                return finish(200, {"object": "list", "results": part, "has_more": hm,
                                    "next_cursor": nc, "type": "block", "block": {}})
            children = body.get("children")
            if not isinstance(children, list) or not (1 <= len(children) <= BLOCK_APPEND_MAX):
                return finish(400, err(400, "validation_error", "children must be 1..100 blocks"))
            added: list[dict[str, Any]] = []
            for item in children:
                if not isinstance(item, dict) or item.get("type") not in ("code", "paragraph"):
                    return finish(400, err(400, "validation_error", "only code/paragraph blocks supported"))
                # 深拷贝请求块避免调用方后续修改影响模型，并分配独立块 ID。
                nb = json.loads(json.dumps(item))
                self.seq += 1
                nb["object"], nb["id"] = "block", self._id(20, self.seq)
                lst.append(nb)
                added.append(nb)
            self.simple[bid]["edited"] = self._tick()
            return finish(200, {"object": "list", "results": added, "has_more": False, "next_cursor": None})
        return finish(404, err(404, "object_not_found", "unknown route"))


class MemoryTransport:
    """把 NotionHttp 的 HTTP 调用直接转给 MockNotionModel，不打开套接字；记录每次构造出的请求头。"""

    def __init__(self, backend: MockNotionModel, token: str) -> None:
        self.backend, self.token = backend, token
        self.seen_headers: list[dict[str, str]] = []

    def request(self, method: str, target: str, body: Optional[dict]) -> TransportResponse:
        """构造与真实 urllib 完全一致的请求头调用模型，并把响应 JSON 重新编码为字节体。"""
        headers = build_headers(self.token, body is not None)
        self.seen_headers.append(headers)
        status, obj, extra = self.backend.handle(method, target, body or {}, headers)
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return TransportResponse(status, {k.lower(): v for k, v in extra.items()}, raw)
```
条件：见卡头前提；`MockNotionModel` 通过继承把数据模型与路由方法分开放在两个代码块中，保证段边界落在类边界且拼接后 `MockNotionModel` 继承 `FakeNotionBackend` 直接可用；仅 `--selftest` 与 `--mock` 使用。
检测/噪声：模型在 `audit` 中完整记录每次请求的方法、`target`（含 `page_size=100` 等查询串）、状态码以及 `Notion-Version` 与 Bearer 校验结果，供自检与 `--mock` 断言读取，不向磁盘或外部发送数据。

### 15. `--selftest` 离线自检

本段实现 `ensure`（显式断言助手，失败抛 `E_VERIFY` 而非可被 `python -O` 剥离的裸 `assert`）、`expect_card`（断言指定函数抛出指定退出码与短码的 `CardError`）和 `run_selftest`。自检覆盖：四层优先级、拒绝 `--notion-token` 与 JSON `notion_token`、非回环 HTTP 拒绝、令牌脱敏、严格 JSON、`Retry-After` 两种格式、0.35 秒限速器数学间隔、2000 字符无损分片、带 429/409 注入与两页游标的数据库全流程（含 `<ERROR>` 分支和 409 后先重读顺序断言）、纯页面 `last_edited_time` 不变不拉子块与防自触发断言。全程只用内存状态与内存传输桩。

以下为 `notion_poll.py` 第 15/17 段。

```python
# notion_poll.py 第 15/17 段：--selftest 离线自检

def ensure(cond: bool, msg: str) -> None:
    """显式条件断言：失败抛 CardError(3, E_VERIFY)，不受 python -O 影响。"""
    if not cond:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"self-check failed: {msg}")


def expect_card(fn: Callable[[], Any], code: int, short: str = "") -> None:
    """断言 fn 抛出指定退出码（及可选短码）的 CardError；未抛出或码不符均判自检失败。"""
    try:
        fn()
    except CardError as exc:
        ensure(exc.code == code and (not short or exc.short == short),
               f"expected CardError {code}/{short}, got {exc.code}/{exc.short}")
        return
    raise CardError(EXIT_VERIFY, "E_VERIFY", f"expected CardError {code} but none raised")


def make_virtual_clock(start: float = 1000.0) -> tuple[list[float], list[float], Callable[[], float], Callable[[float], None]]:
    """构造虚拟时钟辅助：返回四元组 (时钟列表, 睡眠记录列表, clock函数, sleep函数)，sleep 推进时钟不真睡。"""
    vt = [start]
    slept: list[float] = []

    def vsleep(sec: float) -> None:
        slept.append(sec)
        vt[0] += max(0.0, float(sec))

    return vt, slept, lambda: vt[0], vsleep


def run_selftest() -> None:
    """离线自检总入口：不联网、不读写磁盘、不需要真实令牌；全部通过打印 self-check ok。"""
    tok = mock_token()
    # 1) 四层配置合并优先级与禁用令牌 CLI/JSON/非回环明文 HTTP。
    cfg_cli = build_config({"mode": "run", "poll_interval": "45"},
                           {"poll_interval": 30, "log_level": "WARN"}, {"NOTION_TOKEN": tok})
    ensure(cfg_cli["poll_interval"] == 45 and cfg_cli["log_level"] == "WARN", "CLI overrides JSON")
    cfg_env = build_config({"mode": "run"}, {"poll_interval": 30},
                           {"CSKF_POLL_INTERVAL": "22", "CSKF_NOTION_TOKEN": tok})
    ensure(cfg_env["poll_interval"] == 22 and cfg_env["token"] == tok, "env overrides JSON token alias")
    expect_card(lambda: parse_args(["--selftest", "--run"]), 1, "E_ARG")
    expect_card(lambda: parse_args(["--notion-token", "x"]), 1, "E_ARG")
    expect_card(lambda: build_config({"mode": "run"}, {"notion_token": tok}, {}), 1, "E_ARG")
    expect_card(lambda: build_config({"mode": "run"}, {}, {}), 1, "E_ARG")
    expect_card(lambda: validate_base_url("http://10.0.0.5:8080"), 1, "E_ARG")
    ensure(validate_base_url("https://api.lab.test:8443/prefix/") == "https://api.lab.test:8443/prefix", "https base ok")

    # 2) 脱敏、严格 JSON、Retry-After 与 emit_log 输出测试（写入内存缓冲而非 stderr）。
    buf_obj: dict[str, str] = {"s": ""}
    class _Buf:
        def write(self, x: str) -> None:
            buf_obj["s"] += x
        def flush(self) -> None:
            return None
    scrubbed = scrub_text(f"Authorization: Bearer {tok} raw={tok}", tok)
    ensure(tok not in scrubbed and "***" in scrubbed, "token scrubbed")
    emit_log("INFO", "test.scrub", 0, f"tok={tok}", stream=_Buf(), secret=tok)
    ensure(tok not in buf_obj["s"], "log line has no raw token")
    for bad in ('{"a":1,"a":2}', '{"x":NaN}'):
        try:
            loads_strict(bad)
            raise CardError(EXIT_VERIFY, "E_VERIFY", "bad JSON accepted")
        except ValueError:
            pass
    ensure(parse_retry_after("3") == 3.0, "retry-after seconds")
    http_date = email.utils.formatdate(1007, usegmt=True)
    ensure(parse_retry_after(http_date, now_epoch=1000.0) == 7.0, "retry-after HTTP-date")
    ensure(validate_state_dict({"processed_block_ids": []})["next_cursor"] is None, "state defaults")
    try:
        validate_state_dict({"next_cursor": 123})
        raise CardError(EXIT_VERIFY, "E_VERIFY", "bad state accepted")
    except CardError as exc:
        ensure(exc.code == 3 and exc.short == "E_VERIFY", "bad state verify code")

    # 3) 全局限速器虚拟时钟测试：10 次请求首尾间隔恰好 >= 9*0.35 秒。
    vt, _, vclock, vsleep = make_virtual_clock(100.0)
    rl = RateLimiter(RATE_MIN_INTERVAL, clock=vclock, sleep_fn=vsleep)
    for _ in range(10):
        rl.before_request()
    ensure(rl.requests == 10 and abs(vt[0] - (100.0 + 9 * RATE_MIN_INTERVAL)) < 1e-6, "rate limiter spacing")

    # 4) 2000 字符分片与代码块结构：含 emoji 与汉字的 4500 字符无损切分。
    text4500 = ("汉😀abc" * 1200)[:4500]
    pieces = chunk_text(text4500)
    ensure(len(pieces) == 3 and "".join(pieces) == text4500 and all(len(p) <= 2000 for p in pieces), "chunk lossless")
    rblocks = build_result_blocks("0f1e2d3c4b5a6978", True, text4500)
    ensure(len(rblocks) == 1 and rblocks[0]["code"]["language"] == "plain text", "code block shape")
    ensure(execute_op("ping", "") == (True, "pong") and not execute_op("whoami", "")[0], "op allowlist")

    # 5) 数据库全流程（内存传输桩 + 位置游标 cap=2 强制两批翻页 + 429/409 注入 + Done/Error 分支）。
    db = MockNotionModel(DEFAULT_DATABASE_ID, DEFAULT_PAGE_ID, tok, server_page_cap=2)
    p1 = db.add_task_page("0f1e2d3c4b5a6978", "ping", "")
    p2 = db.add_task_page("1a2b3c4d5e6f7081", "echo", "Z" * 4500)
    p3 = db.add_task_page("2b3c4d5e6f708192", "shell", "id")
    pd = db.add_task_page("3c4d5e6f708192a3", "bad_op", "", status="Done")
    db.inject_429_queries, db.inject_409_patch = 1, 1
    mcfg = build_config({"mode": "mock", "poll_interval": "0"}, {}, {"NOTION_TOKEN": tok})
    vt2, sleeps, vc2, vs2 = make_virtual_clock()
    mt = MemoryTransport(db, tok)
    api = NotionApi(NotionHttp(mt, RateLimiter(RATE_MIN_INTERVAL, vc2, vs2), vs2, token=tok))
    store = StateStore("./selftest-not-persisted.json", persist=False)
    stats = poll_db_once(api, mcfg, store)
    ensure(stats["tasks"] == 3 and stats["done"] == 2 and stats["error"] == 1 and stats["batches"] == 2, "db stats")
    ensure(store.data["next_cursor"] is None and store.saves >= 2, "next_cursor persisted then cleared at end")
    ensure(db.simple[p1]["status"] == "Done" and db.simple[p2]["status"] == "Done", "done statuses")
    ensure(db.simple[p3]["status"] == "Error" and db.simple[pd]["status"] == "Done", "error and untouched done")
    ensure(db.stats["n429"] == 1 and db.stats["n409"] == 1 and any(s >= 1.0 for s in sleeps), "429/409 handled")
    # 校验 409 后对同一页面的下一次操作是 GET 重读，再之后才重发 PATCH。
    i409 = next(i for i, e in enumerate(db.audit) if e["status"] == 409)
    p1_after = [e["method"] for e in db.audit[i409 + 1:] if e["path"] == f"/v1/pages/{p1}"]
    ensure(p1_after and p1_after[0] == "GET", "409 followed by GET re-read before PATCH retry")
    joined_b = "\n".join(block_text(b) for b in db.blocks[p2] if b.get("type") == "code")
    ensure("Z" * 4500 in joined_b, "4500-char echo reassembled from code block rich_text")
    ensure(all(e["auth_ok"] and e["version"] == NOTION_VERSION for e in db.audit), "auth & version headers on all calls")
    ensure(all(isinstance(h.get("Authorization"), str) for h in mt.seen_headers), "transport auth header present")

    # 6) 纯页面分支：基线 -> 不变不拉 children -> 外部写入触发 -> 自身追加结果不引发重复执行。
    pg = MockNotionModel(DEFAULT_DATABASE_ID, DEFAULT_PAGE_ID, tok)
    pcfg = dict(mcfg, branch="page")
    mtp = MemoryTransport(pg, tok)
    api_p = NotionApi(NotionHttp(mtp, RateLimiter(RATE_MIN_INTERVAL, vc2, vs2), vs2, token=tok))
    pstore = StateStore("./selftest-page-not-persisted.json", persist=False)
    poll_page_once(api_p, pcfg, pstore)
    get_child_cnt = sum(1 for e in pg.audit if e["method"] == "GET" and "/children" in e["path"])
    r_unch = poll_page_once(api_p, pcfg, pstore)
    ensure(r_unch["unchanged"] == 1 and get_child_cnt == sum(1 for e in pg.audit if e["method"] == "GET" and "/children" in e["path"]), "unchanged page skips children")
    pg.add_block(DEFAULT_PAGE_ID, "code", TASK_LINE_PREFIX + '{"task_id":"4d5e6f708192a3b4","op":"ping","args":""}')
    r_ext = poll_page_once(api_p, pcfg, pstore)
    ensure(r_ext["executed"] == 1, "external page edit executed")
    code_cnt = sum(1 for b in pg.blocks[DEFAULT_PAGE_ID] if b.get("type") == "code")
    r_self = poll_page_once(api_p, pcfg, pstore)
    ensure(r_self["unchanged"] == 1 and sum(1 for b in pg.blocks[DEFAULT_PAGE_ID] if b.get("type") == "code") == code_cnt,
           "own result append does not re-trigger")
    emit_log("INFO", "selftest.ok", 0, "all self-check assertions passed", secret=tok)
    print("self-check ok")
```
条件：见卡头前提；本段只依赖前述内存类与函数，运行 `python3 notion_poll.py --selftest` 不需要真实 `<NOTION_TOKEN>`、网络或磁盘可写权限（所有 `StateStore` 均为 `persist=False`）。第 2 小节中用 `try/except` 显式测试 `loads_strict` 的 ValueError 分支，与 `CardError` 辅助器分开。
检测/噪声：自检过程不打开任何套接字、不产生外部连接；仅在 stdout 打印一行 `self-check ok`，并在 stderr 输出 `selftest.ok` JSONL（以及 `query.batch` 等 INFO 事件，级别默认 INFO 时 `DEBUG` 事件被过滤）。

### 16. 回环 HTTP mock 服务与 `--mock` 双分支场景

本段实现 `MockNotionHandler`（基于 `http.server` 的最小 JSON HTTP 处理器，覆写 `log_message` 防止默认访问日志把路径/头写向未控终端）和 `run_mock`。`--mock` 强制把客户端基址改到 `127.0.0.1:<LOCAL_PORT>` 上刚启动的服务端，用真实 `UrllibTransport` 跑通：数据库分支的 `page_size=10` 请求体校验、模拟服务端小页触发的 `start_cursor` 翻页、429 `Retry-After` 退避、409 重读后重试、`Done` 与 `Error` 状态迁移、4500 字符长回显无损回传；以及纯页面分支的水位不变跳过、外部写入触发与自身结果追加不自触发验证。状态全部保存在内存，不写 `<STATE_FILE>`。

以下为 `notion_poll.py` 第 16/17 段。

```python
# notion_poll.py 第 16/17 段：回环 HTTP mock 服务与 --mock 双分支场景

class MockNotionHandler(BaseHTTPRequestHandler):
    """把 HTTP 请求转给服务器实例上的 backend.handle；默认 HTTP/1.0 每请求关闭，避免 keep-alive 挂线程。"""

    def _handle(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self.send_response(413)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        raw = self.rfile.read(length) if length > 0 else b""
        body_obj: dict[str, Any] = {}
        if raw:
            try:
                parsed = loads_strict(raw.decode("utf-8"))
                body_obj = parsed if isinstance(parsed, dict) else {}
            except (UnicodeDecodeError, ValueError):
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                bad = b'{"object":"error","status":400,"code":"validation_error","message":"bad json"}'
                self.send_header("Content-Length", str(len(bad)))
                self.end_headers()
                self.wfile.write(bad)
                return
        backend = getattr(self.server, "backend")
        hdrs = {k: v for k, v in self.headers.items()}
        status, obj, extra = backend.handle(self.command, self.path, body_obj, hdrs)
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        for k, v in extra.items():
            self.send_header(k, str(v))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PATCH(self) -> None:
        self._handle()

    def log_message(self, fmt: str, *args: Any) -> None:
        # 禁止 BaseHTTPRequestHandler 默认把请求行打到 stderr；结构化审计统一在 backend.audit。
        return None


def run_mock(cfg: dict[str, Any]) -> None:
    """在 127.0.0.1:<LOCAL_PORT> 启动 mock Notion API，用真实 HTTP 客户端跑双分支场景并断言不变量。"""
    token = cfg["token"]
    # server_page_cap=2：客户端仍发 page_size=10，服务端模拟每次只回 2 条以强制 has_more/start_cursor 翻页。
    backend = MockNotionModel(cfg["database_id"], cfg["page_id"], token, server_page_cap=2)
    backend.inject_429_queries, backend.inject_409_patch = 1, 1
    a_id = backend.add_task_page("0f1e2d3c4b5a6978", "ping", "", status=cfg["task_status_pending"])
    b_id = backend.add_task_page("1a2b3c4d5e6f7081", "echo", "N" * 4500, status=cfg["task_status_pending"])
    c_id = backend.add_task_page("2b3c4d5e6f708192", "unsupported_op", "", status=cfg["task_status_pending"])
    d_id = backend.add_task_page("3c4d5e6f708192a3", "bad_if_ran", "", status=cfg["task_status_done"])

    try:
        # 绑定失败（含端口占用与权限不足）按 E_PERM(4) 退出，客户端不会发出任何外部请求。
        srv = ThreadingHTTPServer(("127.0.0.1", cfg["local_port"]), MockNotionHandler)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"mock bind failed on 127.0.0.1:{cfg['local_port']} ({type(exc).__name__})") from exc
    setattr(srv, "backend", backend)
    srv.daemon_threads = True
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        # 客户端基址强制指向本进程回环监听端口；虚拟时钟让 429/0.35s 限速断言无需真实等待。
        port = int(srv.server_address[1])
        mcfg = dict(cfg, notion_api_base=f"http://127.0.0.1:{port}", poll_interval=0, branch="db")
        vt, sleeps, vc, vs = make_virtual_clock()
        store = StateStore(mcfg["state_file"], persist=False)
        transport = UrllibTransport(mcfg["notion_api_base"], token)
        api = NotionApi(NotionHttp(transport, RateLimiter(RATE_MIN_INTERVAL, vc, vs), vs, token=token))

        # 场景一：数据库分支。收齐两批 query 后执行 3 个 PENDING 任务。
        st = poll_db_once(api, mcfg, store)
        ensure(st == {"tasks": 3, "done": 2, "error": 1, "batches": 2}, "mock db stats mismatch")
        ensure(backend.simple[a_id]["status"] == cfg["task_status_done"], "task A Done")
        ensure(backend.simple[b_id]["status"] == cfg["task_status_done"], "task B Done")
        ensure(backend.simple[c_id]["status"] == cfg["error_status"], "task C Error status")
        d_patch = [e for e in backend.audit if e["method"] == "PATCH" and e["path"] == f"/v1/pages/{d_id}"]
        ensure(not d_patch, "Done row must be excluded by PENDING filter")
        ensure(backend.stats["n429"] == 1 and any(s >= 1.0 for s in sleeps), "429 Retry-After slept >= 1s")
        ensure(backend.stats["n409"] == 1, "409 injected once")
        # 409 后针对该页面的下一次请求必须是 GET 重读。
        i409 = next(i for i, e in enumerate(backend.audit) if e["status"] == 409)
        p409 = backend.audit[i409]["path"]
        after_ops = [e["method"] for e in backend.audit[i409 + 1:] if e["path"] == p409]
        ensure(after_ops and after_ops[0] == "GET", "409 re-read GET before retry")
        # 校验客户端发出的 query 请求体完全符合清单 page_size=10、过滤与排序约定。
        q_bodies = [e["body"] for e in backend.audit if e["method"] == "POST"]
        ensure(bool(q_bodies) and all(q.get("page_size") == 10 for q in q_bodies), "query page_size=10")
        ensure(all(q["sorts"][0]["timestamp"] == "last_edited_time" and q["sorts"][0]["direction"] == "ascending"
                   for q in q_bodies), "query sorts last_edited_time asc")
        ensure(q_bodies[0]["filter"]["property"] == mcfg["status_property"], "query filter property")
        joined_b = "\n".join(block_text(b) for b in backend.blocks[b_id] if b.get("type") == "code")
        ensure("N" * 4500 in joined_b, "long echo code block reassembles losslessly")

        # 场景二：纯页面分支（last_edited_time 水位 + 外部 CSKF-TASK 写入 + 防自触发）。
        pcfg = dict(mcfg, branch="page")
        pstore = StateStore(pcfg["state_file"], persist=False)
        poll_page_once(api, pcfg, pstore)
        r_unch = poll_page_once(api, pcfg, pstore)
        ensure(r_unch["unchanged"] == 1, "unchanged page skipped children fetch")
        backend.add_block(cfg["page_id"], "paragraph",
                          TASK_LINE_PREFIX + '{"task_id":"5e6f708192a3b4c5","op":"ping","args":""}')
        r_ext = poll_page_once(api, pcfg, pstore)
        ensure(r_ext["executed"] == 1, "external page task executed")
        ensure(any(e["method"] == "GET" and "children?page_size=100" in e["target"] for e in backend.audit),
               "children requested with page_size=100")
        n_blocks = len(backend.blocks[cfg["page_id"]])
        r_self = poll_page_once(api, pcfg, pstore)
        ensure(r_self["unchanged"] == 1 and len(backend.blocks[cfg["page_id"]]) == n_blocks, "no self-trigger loop")
        ensure(all(e["auth_ok"] and e["version"] == NOTION_VERSION for e in backend.audit), "headers verified")

        emit_log("INFO", "mock.done", 0, "db and page branch scenarios passed", secret=token)
        print("mock ok: db_tasks=3 page_tasks=1 n429=1 n409=1 no_self_retrigger=1")
    finally:
        # 无论成功还是断言失败都关闭监听 socket 并等待服务线程退出，不留后台监听端口。
        srv.shutdown()
        srv.server_close()
        th.join(timeout=5.0)
```
条件：见卡头前提；`--mock` 只在 `127.0.0.1` 监听 `<LOCAL_PORT>`（需本机该端口空闲，占用时退出 4 `E_PERM`），客户端 `notion_api_base` 被强制改写为该回环地址，不会连外部网络；预置任务页初始状态自动取合并后的 `cfg["task_status_pending"]`，终态断言取 `cfg["task_status_done"]` 与 `cfg["error_status"]`，自定义状态名时只要 mock 内存模型接受即可一致运行（mock 不校验状态名是否在 schema 预设中）。
检测/噪声：回环连接在本机 `127.0.0.1:<LOCAL_PORT>` 上发生真实 TCP 连接（默认常被 Sysmon 3 过滤配置排除，审计需显式核对）；所有请求带 `Notion-Version: 2022-06-28` 和本地假令牌 Bearer 头；不写 `<STATE_FILE>`、不留 `*.tmp` 文件，结束时关闭监听端口。

### 17. 程序入口、异常收束与退出码

本段实现 `main`：先解析命令行并处理 `--help` 与无需配置的 `--selftest`；其余模式加载 JSON 文件层并调用 `build_config` 合并四层配置，更新日志阈值、输出一次脱敏的 `config.loaded` 后按模式进入 `run_mock` 或 `--run` 循环。异常统一在此收束：`KeyboardInterrupt` 保留已落盘状态退出 0，`CardError` 按自带退出码与短码写 `fatal` 日志退出，其余未预期异常只记异常类名退出 3 或 2，避免原始异常文本泄漏令牌。

以下为 `notion_poll.py` 第 17/17 段（最后一段）。

```python
# notion_poll.py 第 17/17 段：程序入口、异常收束与退出码

def main(argv: Optional[list[str]] = None) -> int:
    """程序主入口；返回 D02 退出码 0-4，由 __main__ 交给 SystemExit。"""
    global LOG_LEVEL_THRESHOLD
    # 预先取一次环境令牌用于致命错误日志兜底脱敏（即便配置合并中途失败也能替换令牌原文）。
    secret = os.environ.get("NOTION_TOKEN") or os.environ.get("CSKF_NOTION_TOKEN") or ""
    try:
        cli = parse_args(sys.argv[1:] if argv is None else list(argv))
        if cli.get("help"):
            print_usage()
            return EXIT_OK
        # --selftest 完全绕过配置文件与环境合并，不受宿主机旧 cskf.json 干扰。
        if cli.get("mode") == "selftest":
            run_selftest()
            return EXIT_OK

        file_cfg, _cfg_path = load_config_file(cli.get("config"), os.environ.get("CSKF_CONFIG"))
        cfg = build_config(cli, file_cfg, os.environ)
        LOG_LEVEL_THRESHOLD = LEVEL_NUM[cfg["log_level"]]
        secret = cfg["token"]
        if cfg["unknown_fields"]:
            emit_log("WARN", "config.unknown_fields", 1,
                     f"ignored unknown JSON fields count={cfg['unknown_fields']}", secret=secret)
        # 启动摘要只记模式、分支、基址、轮询间隔与 token=***；不打印状态文件内容或令牌。
        emit_log("INFO", "config.loaded", 0,
                 f"mode={cfg['mode']} branch={cfg['branch']} base={cfg['notion_api_base']} "
                 f"poll_interval={cfg['poll_interval']} log_level={cfg['log_level']} notion_token=***",
                 secret=secret)
        if cfg["mode"] == "mock":
            run_mock(cfg)
            return EXIT_OK

        # --run：加载已有持久状态并连接配置的 <NOTION_API_BASE>（默认回环，真实 API 由测试方显式设 HTTPS）。
        store = StateStore(cfg["state_file"], persist=True)
        store.load()
        transport = UrllibTransport(cfg["notion_api_base"], cfg["token"])
        limiter = RateLimiter(RATE_MIN_INTERVAL, clock=time.monotonic, sleep_fn=time.sleep)
        api = NotionApi(NotionHttp(transport, limiter, time.sleep, token=cfg["token"]))
        run_poll_loop(api, cfg, store)
        return EXIT_OK
    except KeyboardInterrupt:
        # 操作员 Ctrl+C 主动停止：已原子写入的 <STATE_FILE> 与已标 Running/Done 页面状态保留。
        emit_log("WARN", "poll.stop", 0, "interrupted by user; persisted state kept", secret=secret)
        return EXIT_OK
    except CardError as exc:
        # 受控失败：原样输出退出码与短码，detail 再经一次令牌脱敏。
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {scrub_text(exc.detail, secret, 180)}", secret=secret)
        return exc.code
    except Exception as exc:
        # 未预期异常只输出类名不输出 str(exc)，防止底层库错误文本携带敏感内容；不堆栈进日志。
        is_assert = isinstance(exc, AssertionError)
        code = EXIT_VERIFY if is_assert else EXIT_NET
        short = "E_VERIFY" if is_assert else "E_INTERNAL"
        emit_log("ERROR", "fatal", code, f"unexpected exception class={type(exc).__name__}",
                 err=f"{short}: unhandled {type(exc).__name__}", secret=secret)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
```
条件：见卡头前提；`--run` 必须在当前环境变量中设置有效 `<NOTION_TOKEN>`（建议先在当前 shell `export NOTION_TOKEN=...` 或 `$env:NOTION_TOKEN='...'`，测完立即清除）；真实 Notion API 验证还需把 `<NOTION_API_BASE>` 显式设为获准的 HTTPS 基址并保证测试库/页状态列选项与配置一致。
检测/噪声：程序启动产生进程创建事件（命令行不含令牌）；`--run` 对 `<NOTION_API_BASE>` 目标发起长周期 HTTPS/TCP 连接，任何致命失败写一条带 `E_*` 短码与 `rc` 的 `fatal` JSONL 后按对应退出码结束。

## 预期行为与失败分支

正常链路（数据库分支）：`--run --branch db` 启动后按四层配置合并参数，读取已有 `<STATE_FILE>`（不存在则新建空状态），每轮循环先进入两阶段 `poll_db_once`：阶段一反复 `POST <NOTION_API_BASE>/v1/databases/<DATABASE_ID>/query`（`filter` 按 `<TASK_STATUS_PENDING>`、`sorts` 按 `last_edited_time` 升序、`page_size=10`），每翻一页把 `next_cursor` 写入 `<STATE_FILE>` 并在 `query.batch` 日志中记录，直到 `has_more=false`；阶段二对每个收集到的页面执行 `PATCH /v1/pages/<id>` 标 `<TASK_STATUS_RUNNING>` → 解析 `task_id`/`op`/`args` 做教学 `ping`/`echo` → `PATCH /v1/blocks/<id>/children` 追加 `plain text` 结果代码块（单 `rich_text` ≤2000 字符）→ 再 `PATCH /v1/pages/<id>` 标 `<TASK_STATUS_DONE>`（成功）或错误态 `<ERROR>`（如 `Error`）。全部请求共享一个最小间隔 0.35 秒的全局限速器（≤2.86 请求/秒，低于 3 请求/秒上限）。

正常链路（纯页面分支）：`--run --branch page` 每 `<POLL_INTERVAL>` 秒调用一次 `GET /v1/pages/<PAGE_ID>` 比对 `last_edited_time`；与 `<STATE_FILE>` 中水位相同则不发 `GET children` 直接进入下一轮。变化时才调用 `GET /v1/blocks/<PAGE_ID>/children?page_size=100`（含必要的游标翻页），解析 `CSKF-TASK {...}` 行、跳过已处理块与已有 `CSKF-RESULT` 标记的任务，执行后追加结果代码块并重读 `GET /v1/pages/<PAGE_ID>` 保存最新 `last_edited_time` 水位，避免被自身写入反复触发。以下预期均为静态推导与自检设计目标（编写环境未实际运行，证据状态为 `文档核对`）：

| 场景 | 程序行为 | 退出码 | 短码 / 主要日志事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法说明，不读配置、不联网、不写文件 | 0 | `E_OK` |
| `--selftest` 全部通过 | 纯内存跑完 6 组断言；`stdout` 输出 `self-check ok`，`stderr` 有 `selftest.ok` | 0（断言失败为 3） | `E_OK` / `E_VERIFY`（`selftest.ok` 或 `fatal`） |
| `--mock` 默认场景通过 | 仅连 `127.0.0.1:<LOCAL_PORT>` 自建 mock；跑完 429、409、两批游标、长 echo、`Error` 分支与纯页面防自触发；内存状态不落盘 | 0（不变量失败为 3，绑定失败为 4） | `E_OK`（`mock.done`）/ `E_VERIFY` / `E_PERM` |
| `query` 返回空 `results` 且 `has_more=false` | 阶段一 1 次 query 即结束，不执行任何 PATCH，空闲继续下一轮 | 持续运行（正常结束为 0） | `E_OK`（`query.batch` `results=0`） |
| 页面属性缺失/非法 `op` 或 JSON 毒丸块 | 数据库分支仍标 Running → 追加 `status=error` 代码块 → 标错误态 `<ERROR>`；纯页面坏 JSON 块只记警告并标记块 ID 已处理 | 持续运行（不因单个毒丸退出） | `E_ARG` / `E_JSON`（`task.error` / `page.task_rejected`，`rc=1/3`） |
| 翻页中途网络断开或 5xx 重试耗尽 | 内部退避预算耗尽后抛 `CardError` 由 `main` 收束，进程退出 2；`<STATE_FILE>` 保留最后已翻页的 `next_cursor`；因阶段一不改状态，未进入阶段二的 Pending 行在重启重新从首页查询时仍会被取到，不丢未执行行 | 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL`（`http.retry`/`http.server_error` → `fatal`） |
| HTTP 429 `rate_limited` | 读取 `Retry-After`（秒或 HTTP-date）切片休眠后重发同一请求；连续 6 次退避未恢复才退出 | 恢复则继续；耗尽为 2 | `E_RATE_LIMIT`（`http.rate_limited`，`rc=2`） |
| HTTP 409 `conflict_error` | 先 `GET` 重读页面或重读子块查结果标记，再短退避重发 PATCH；若重读发现结果块已存在则直接视为成功不重复追加；连续 3 次未恢复退出 | 恢复则继续；耗尽为 2 | `E_NET`（`http.conflict` / `http.conflict_dedup`，`msg` 含 `HTTP 409`） |
| 401 `unauthorized`（令牌错/吊销） | 当前请求立即失败并终止进程；写 `fatal` 日志，不含令牌原文 | 4 | `E_AUTH`（`fatal`） |
| 403 `restricted_resource`（只读能力或权限不足） | 当前请求立即失败并终止进程，提示检查能力/权限 | 4 | `E_PERM`（`fatal`） |
| 404 `object_not_found`（对象不存在或未分享给集成） | 不自动重试，终止进程并在错误说明中提示 `missing or not shared` | 1 | `E_NOT_FOUND`（`fatal`） |
| 400 `validation_error`（状态选项名不存在、列类型与 `status`/`select` 不符、游标非法） | 不自动重试，终止进程并在错误说明中带脱敏 `message` 与 `request_id` | 1 | `E_ARG`（`fatal`） |
| `<STATE_FILE>` 已存在但语法坏、`next_cursor` 类型错或 `processed_block_ids` 非数组 | 启动 `load()` 阶段直接拒绝，绝不静默清空重放旧任务 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件或状态文件读写被拒（`PermissionError`） | 终止当前操作；磁盘临时文件尽力清理；若发生在结果追加后状态保存前，重启靠 `CSKF-RESULT` 标记去重 | 4 | `E_PERM`（`fatal`） |
| 显式 `--config` 不存在、JSON 语法坏/BOM/重复键/`NaN`、CLI 传 `--notion-token` 或 JSON 写 `notion_token`、参数越界 | 在发起任何网络连接前拒绝退出 | 1（JSON/类型类为 3） | `E_ARG` / `E_JSON` / `E_VERIFY`（`fatal`） |
| TLS 证书不受信或主机名不匹配（HTTPS 基址） | `ssl` 握手阶段失败，归网络错误指数退避；不降级为不校验证书，5 次重试耗尽退出 | 2 | `E_NET`（`http.retry` → `fatal`） |
| 标 `<RUNNING>` 后进程崩溃或被强杀 | 该行停留在 `<RUNNING>`，后续 `<PENDING>` query 不再捞到；需人工核对超时 Running 页并重置为 `<PENDING>` 重投 | —（非自动恢复路径） | 页面侧可见滞留 `Running` 状态与半截编辑历史 |

## 对应检测观测

以下观测点面向防守方按 R-C2X-118 清单整理；本卡证据状态为 `文档核对`，未在真实工作区或实机采集日志，具体 SIEM/Sigma 规则 ID 与告警阈值**写卡时回填**。Notion API 同时承载大量合法内部集成、工作流自动化与数据同步脚本，任何单点指标（例如「访问了 Notion 443」或「带 `Notion-Version` 头」）都不能单独定性，应结合**令牌来源 IP、集成创建时间与能力、被分享对象范围、固定轮询节奏、query/PATCH/blocks 序列关联**综合研判。

### 1. Notion 工作区审计日志（套餐支持时）与集成活动

- **工作区审计日志的可见范围与限制**：Notion 的工作区审计日志（Audit log）仅在支持该功能的高阶套餐（通常为 Enterprise）中提供导出或审计日志 API，且审计事件主要面向成员/权限、页面分享与集成配置等管理动作（具体事件名称、字段与是否包含第三方集成写入活动以目标工作区实际导出为准）。**不能把「审计日志里没看到每条 query」当作没有发生轮询**——高频的内容级 `POST .../query` 与普通页面读取未必逐条落入管理向审计日志。应重点审计：新内部集成被创建/授权、页面或数据库被分享给集成（Connections 变更）、集成权限能力变更与成员/角色异常变更。
- **集成活动与页面历史（Page history）交叉核对**：页面右上角 Connections 面板可见当前页面/数据库连接了哪些集成；页面历史版本（Page history）中由集成 API 写入的修改，编辑者显示为该**集成名称**而非具体人类成员，且时间戳呈现固定间隔（`<POLL_INTERVAL>`）或毫秒/秒级密集修改簇。防守方可用两条线索定位「非人类直接编辑」：① 页面历史里同一集成账号在无人值守时段持续按周期写入；② 单行/单页状态列在短时间内连续经历 `Pending → Running → Done/Error` 并在正下方多出 `code` 代码块。核对页面历史与导出审计日志中的操作主体、时间与分享范围是否吻合。
- **数据库行级元数据**：页面属性 `created_time`/`last_edited_time` 与页面正文末尾的追加顺序也可用于事后取证；但攻击者可用普通 PATCH 改状态，因此 `last_edited_time` 只能作为线索不能作为防篡改凭证，关键证据应依赖工作区审计导出、代理日志与网络侧记录三方对齐。

### 2. `Notion-Version` 版本头、数据库 query 频率与请求体指纹（受控解密/网关视角）

- **可见前提**：`/v1/...` 路径、请求体 JSON 与 `Notion-Version` 请求头都在 HTTPS 内传输；纯边界 PCAP（不解密）看不到路径和头，只能在**受控 TLS 解密代理（企业 SSL 检查、靶场反向代理或自建 mock）**或客户端侧观测到。做 TLS 检查时应让客户端信任测试 CA，切勿建议关闭证书校验。
- **`Notion-Version` 与鉴权结构**：本卡固定发送 `Notion-Version: 2022-06-28` 与 `Authorization: Bearer secret_.../ntn_...`。Notion 官方网页/桌面客户端走的是面向前端的内部接口与实时通信通道，不会以这种「公开 REST `/v1/databases/.../query` + 固定 `Notion-Version: 2022-06-28` + Bearer 内部集成令牌」的脚本化形态访问；带固定旧版本头（如长期不变 `2022-06-28`）也是第三方自研脚本的常见特征（官方新版 SDK 会随升级改变版本头）。代理 `http.log` 若记录请求头，必须对 `Authorization` 做脱敏存储（见公共约定第 4.3 节）。
- **query 频率与请求体结构**：周期约 `<POLL_INTERVAL>`（默认 15 秒）的 `POST /v1/databases/<DATABASE_ID>/query`，请求体高度稳定：`"filter":{"property":"Status","status":{"equals":"Pending"}}`、`"sorts":[{"timestamp":"last_edited_time","direction":"ascending"}]`、`"page_size":10`。空闲时响应很小（`results: []`），因此呈现**固定周期的同尺寸小包 POST → 小包响应**；一旦出现 `has_more:true`，紧随其后的下一页 `POST .../query` 间隔恰好受 0.35 秒限速器约束（≥350 毫秒且很接近该值），带 `start_cursor` 字段，与普通用户手动翻页的间隔分布不同。
- **纯页面分支的请求形态**：每轮固定 1 次 `GET /v1/pages/<PAGE_ID>`（响应小）；当人类或另一进程改了该页（`last_edited_time` 变化）后才紧跟 `GET /v1/blocks/<PAGE_ID>/children?page_size=100`。无写入时段呈现「只有 GET page、没有 GET children」的稀疏流量模式；有外部任务写入时则出现 `GET page` 紧接 `GET children?page_size=100` 再紧接 `PATCH children` 的明显串行序列。

### 3. blocks 追加、状态流转序列与异常响应（429/409）关联

- **数据库三连 PATCH 序列（高辨识度）**：单个任务页（固定 `<PAGE_ID>`）在极短时间内依次产生：① `PATCH /v1/pages/<id>`（体含 `properties.Status.status.name = Running`）→ ② `PATCH /v1/blocks/<id>/children`（`children` 为 `type:"code"`、`language:"plain text"`，首行文本为 `CSKF-RESULT task_id=...`，长结果含多个恰好 2000 字符的 `rich_text` 元素）→ ③ `PATCH /v1/pages/<id>`（状态名改为 `Done` 或 `Error`）。3 次写请求间隔约为限速间隔（≥0.35 秒，秒级内完成整套三连），且同一 `<id>` 先后作为 page 路径与 block children 父路径出现。合法文档同步工具通常会批量更新或更新固定业务字段，极少在单个数据库行上按固定周期重复这种三态状态机 + 代码块结果回传模式。
- **追加块与速率耦合**：受 0.35 秒全局限速约束，「追加 children」与相邻「PATCH 状态」之间的间隔不会小于约 350 ms（突发重试还会拉长），这个下限间隔分布可以作为辅助指纹。每次响应都带 `x-request-id`（错误体里也有 `request_id`），自产日志与受控代理日志可通过 `request_id` 对齐。
- **429 与 `Retry-After`**：触发限流时出现响应状态 `429`（Notion 错误码 `rate_limited`）和 `Retry-After: N` 响应头；随后该来源对同一基址的请求进入约 `N` 秒完全静默，再发出与 429 前完全相同路径与请求体的重试。自产日志对应 `http.rate_limited`（`rc=2`、`E_RATE_LIMIT`）。在代理上同时统计其他正常同步流量区分：其他集成可能同时段也收到 429，因为限流按集成令牌维度统计。
- **409 重读序列**：响应出现 HTTP 409（`conflict_error`）后，紧跟着一次针对同一对象的 `GET /v1/pages/<id>`（页面 PATCH 冲突）或 `GET /v1/blocks/<id>/children`（子块幂等重读），再经短暂退避（约 2/4/8 秒）重发原 PATCH。未授权/高频并发操作多个客户端共用同一测试集成令牌时，出口能看到 409 与重读重试频率升高。令牌被吊销后则表现为立即 401 并停止轮询（而非无休止重试）。以上规则条件与阈值**写卡时回填**。

### 4. 出站到 Notion API、令牌来源 IP、主机侧遥测与权限范围

- **出站 TLS 与 SNI（未解密视角）**：真实 API 验证走 TCP/443 出站到获准 Notion API 地址，TLS ClientHello 带对应 SNI（本卡源码与示例不写真实 API 域名，由靶场在获准环境显式配置 `<NOTION_API_BASE>`）。Python `urllib`（OpenSSL）的 JA3/JA4/TLS 扩展顺序与 Chrome/Edge 浏览器不同，可用于在同主机流量里把脚本访问与人员浏览区分开（JA4 受 Python/OpenSSL 版本影响，只作聚合特征）。Zeek `conn.log` 可观察长驻 Python 进程到固定 443 目的地址的周期连接（本卡连接非长轮询，每请求较快关闭，`duration` 短而请求间隔呈周期分布），字段与工具参考 [Zeek日志 README](../../../Zeek日志/README.md) 与 [读取 Zeek conn.log 的方向、字节与缺口字段](../../../Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)。Sysmon 3（Network Connect，`Image=python.exe`/`python3`、`DestinationPort=443`；回环 `--mock` 默认常被过滤配置排除）与 Sysmon 22（DnsQuery）提供主机侧目的地址线索。
- **集成令牌来源 IP**：同一内部集成令牌正常只被授权运维脚本在固定出口 IP（NAT 固定公网出口、堡垒机或 CI runner）使用。若发现同一集成令牌的活动来源 IP 突然变为陌生办公网段、云主机/代理出口或跨境地址（Notion 服务端可观测来源 IP，防守侧也可通过出口防火墙/NAT 会话日志把「使用特定测试令牌的进程出口」与「其他来源」对比），应视为高优先级调查信号。企业内合法多副本部署集成也会有多来源 IP，因此需先登记测试集成的预期出口白名单。
- **主机侧进程、环境变量与磁盘痕迹**：进程创建对应 Sysmon 1 与安全日志 4688（`CommandLine` 中**不含令牌**，只有脚本名、`--branch`、`--config` 等参数）。`<NOTION_TOKEN>` 驻留在 Python 进程环境块（`os.environ`）与内存字符串中：Linux 可用 `auditd` 监控非自身读取 `/proc/<pid>/environ` 的 `openat`，或用 EDR 检测跨进程内存读取；Windows 上外部进程读取 Python 进程内存对应 Sysmon 10（ProcessAccess，`GrantedAccess`）或 ETW-TI 句柄事件（字段随版本而定，参考 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)）。`--run` 写 `<STATE_FILE>`（内容含 `next_cursor`/`processed_block_ids` 而非令牌）与 `.tmp` 原子替换对应 Sysmon 11（FileCreate）与 auditd `rename`。若排查中发现有人绕过本卡约束用 curl 在命令行直接带 `Authorization: Bearer secret_...`，则命令行本身会在 Sysmon 1/4688 中暴露令牌，需立即轮换。
- **新增集成与被分享页面范围**：在工作区「Settings → Connections / Integrations」中，核查是否出现**新创建的内部集成**（尤其是非工作流 owner 账号创建、无清晰业务命名的集成）、其勾选能力是否恰好为 **Read content + Update content + Insert content** 最小三件套，以及它实际被分享到的页面/数据库范围是否**只有 1 个数据库或 1 个页面**。被分享对象的特征同样明显：数据库只有 `Status`（含 `Pending/Running/Done/Error` 选项）、`task_id`、`op`、`args` 四列且行正文堆满 `code` 结果块；或一个正文里反复出现 `CSKF-TASK` 与 `CSKF-RESULT` 代码块的独立页面。分享范围检查应在实验后立即核对并撤销多余分享。
- **ATT&CK 映射与库内衔接**：对应 `T1102.002`（Web Service: Bidirectional Communication，利用第三方在线文档/数据库 SaaS 既下指令又回传结果）与 `T1071.001`（Application Layer Protocol: Web Protocols，HTTPS/443 上标准 REST HTTP GET/POST/PATCH 轮询），编号与名称出处见文末官方表。库内方法衔接：[C2 流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)（TLS/HTTP 指纹与周期信标）、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（代理/Zeek 字段到规则映射）、[控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)（SaaS 通道停止与审计边界）、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（代理与进程规则编写参考）。本卡暂无专属入库 Sigma 规则，专用规则 ID 与阈值**写卡时回填**；同主题相邻通道可对照 [TelegramBot轮询通道](TelegramBot轮询通道.md)、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md) 与 [云SaaS轮询](../channel/云SaaS轮询.md)。常见误报：企业合法的 Notion 数据同步 ETL、工单双向同步机器人或告警归档脚本（同样带 `Notion-Version`、周期性 query 与 PATCH）——排除依据是登记过的集成主体、固定来源 IP、目标数据库业务 schema（没有 `task_id`/`op`/`args` 任务列）与可解释的变更单。

## 清理与回滚

本卡编写过程未运行 `--run`/`--mock`、未注册任何 Notion 集成、未在磁盘生成状态文件或编译缓存；以下步骤供读者在隔离靶场实际执行后完整回滚。程序不改注册表、不建系统服务或计划任务，影响面仅限本地状态/配置文件、会话环境变量、回环监听端口与 Notion 测试工作区内的测试集成/测试数据。

1. **停止进程并核对回环端口**：在 `--run` 或 `--mock` 终端按 `Ctrl+C`（程序捕获后保存已有 `<STATE_FILE>` 并以退出码 0 结束；`--mock` 正常场景自行退出且 `finally` 关闭监听）。确认进程退出后复验端口：Linux `ss -ltnp | grep ':<LOCAL_PORT> '` 或 Windows `netstat -ano | findstr ":<LOCAL_PORT>"`，应看不到 `127.0.0.1:<LOCAL_PORT>` 的 LISTEN 记录；若仍有残留，只结束自己启动并已核对命令行的 Python 进程。
2. **清理本地状态、配置与日志**：确认路径属于本次实验后，删除 `<STATE_FILE>`（默认 `./state/notion-channel-state.json`）及空目录 `./state/`，以及未入库的临时 `cskf.json`、调用方重定向保存的 `stderr` JSONL 文件、`python3 -m py_compile` 生成的 `__pycache__/`。特别注意下次实验若想验证全新游标与纯页面基线，必须先删除旧 `<STATE_FILE>`，否则会沿用上次的 `processed_block_ids` 和 `page_last_edited_time`。若抓包或受控代理导出里保留了未脱敏的 `Authorization` 请求头或完整错误调试 dump，先脱敏或删除副本，绝不提交仓库。
3. **清除会话环境变量**：只清理当前测试 shell 的变量，不写入用户级或系统级持久环境：
   - Bash：`unset NOTION_TOKEN CSKF_NOTION_TOKEN CSKF_NOTION_API_BASE CSKF_DATABASE_ID CSKF_PAGE_ID CSKF_TASK_STATUS_PENDING CSKF_TASK_STATUS_RUNNING CSKF_TASK_STATUS_DONE CSKF_POLL_INTERVAL CSKF_STATE_FILE CSKF_CONFIG CSKF_LOCAL_PORT CSKF_LOG_LEVEL CSKF_ERROR_STATUS CSKF_STATUS_PROPERTY CSKF_STATUS_TYPE CSKF_BRANCH CSKF_MAX_POLLS`；用 `env | grep -E '^(CSKF_|NOTION_TOKEN)'` 复验无输出。
   - PowerShell（当前会话）：`Remove-Item Env:NOTION_TOKEN,Env:CSKF_NOTION_TOKEN,Env:CSKF_NOTION_API_BASE,Env:CSKF_DATABASE_ID,Env:CSKF_PAGE_ID,Env:CSKF_TASK_STATUS_PENDING,Env:CSKF_TASK_STATUS_RUNNING,Env:CSKF_TASK_STATUS_DONE,Env:CSKF_POLL_INTERVAL,Env:CSKF_STATE_FILE,Env:CSKF_CONFIG,Env:CSKF_LOCAL_PORT,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；用 `Get-ChildItem Env:CSKF_*,Env:NOTION_TOKEN -ErrorAction SilentlyContinue` 复验为空。
4. **Notion 测试工作区回滚与令牌吊销**：
   - 在测试数据库中删除（或移入回收站/归档）实验期间创建的测试任务页，或把状态列改回初始值；在测试页面正文中删除实验追加的 `CSKF-RESULT` 结果代码块与 `CSKF-TASK` 测试块，恢复测试页面原始正文；若页面历史需要干净基线，直接恢复实验前的工作区/页面备份或销毁重建该测试数据库。
   - 在测试数据库/测试页面的 Connections 设置里，移除本次测试集成的连接关系（解除分享）；再进入工作区设置 → Connections（集成管理），**删除或撤销该内部集成**——删除内部集成即吊销其 `<NOTION_TOKEN>`，旧令牌随后调用 API 会返回 401 `unauthorized`。若同一集成在实验前还有其他测试用途需保留，使用工作区的令牌轮换/重新生成 secret 功能（以官方当前界面提供的轮换能力为准）并让旧 secret 失效，同时核对能力仍只有 Read content、Update content、Insert content，且只分享给原定测试对象。
   - 复验吊销效果：在隔离终端对旧令牌发一次只读 `GET`（或重新运行本卡指向自建 401 桩）确认返回 401 `unauthorized`、退出码 4 `E_AUTH`，且工作区 Connections 列表中该集成已被移除。全程只操作测试工作区，不影响其他集成。
5. **代理、测试 CA 与快照恢复**：若为了观察 `Notion-Version`、query 频率与三连 PATCH 在受控 TLS 解密代理启用了 SSL 解密或向测试虚拟机信任库导入了自签测试 CA，实验后导出备份恢复原代理策略并删除该测试 CA 证书及其私钥副本；若设置了 `HTTPS_PROXY`/`HTTP_PROXY` 会话变量一并清理。一次性靶场虚拟机可直接恢复快照覆盖本地文件、证书与网络状态，恢复快照后在宿主机外重新运行 `python3 notion_poll.py --selftest`（离线、退出 0、输出 `self-check ok`）确认脚本源码完好。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头 7 字段、代码单元分段、构建/校验与收尾四节约定）、[写作规范](../../../../../项目文档/写作规范.md)（直接说明事实操作与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段与脱敏、退出码 0–4 与 `E_*` 短码表）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-118 需求行与 D13 云套件/交付约定；本次按要求只写卡文件，未改 README 与交接表）。
- 对照卡与隔离资料：[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)（同目录参考卡）、[TelegramBot轮询通道.md](TelegramBot轮询通道.md)（R-C2X-113，429/409 与令牌脱敏口径）、[Graph邮件与OneDrive轮询.md](Graph邮件与OneDrive轮询.md)（R-C2X-115，最小权限与 `Retry-After` 写法）、[Discord网关与Webhook通道.md](Discord网关与Webhook通道.md)（R-C2X-114）、[云SaaS轮询](../channel/云SaaS轮询.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 检测衔接：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[Zeek日志 README](../../../Zeek日志/README.md) 与 [读取 Zeek conn.log 的方向、字节与缺口字段](../../../Zeek日志/读取%20Zeek%20conn.log%20的方向、字节与缺口字段.md)。以上链接用于方法与字段对照，不代表库内已有 Notion 专用成品规则。

### 官方文档与标准（静态核对，整理日期 2026-12-23）

本卡依据 R-C2X-118 交接契约、Notion API `2022-06-28` 公开接口语义与下列公开标准/文档入口静态核对；编写时未联网抓取新页面快照、未注册工作区、未实测调用，页面当前版本与套餐细则以官方站点当前发布为准。

| 标题 | 发布者 | 原始地址 | 核对内容 | 许可/条款 |
| --- | --- | --- | --- | --- |
| Notion API Reference（入口，含 Query a database、Retrieve a page、Update a page、Append block children、Retrieve block children、Rate limits、Errors、Request limits 子页） | Notion Labs, Inc. | <https://developers.notion.com/reference> | `/v1/databases/{id}/query`（`filter` status/select、`sorts` timestamp `last_edited_time` ascending、`page_size`、`start_cursor`/`has_more`/`next_cursor`）、`PATCH /v1/pages/{id}` 属性更新、`PATCH /v1/blocks/{id}/children` 追加 code 块、`GET /v1/pages/{id}` `last_edited_time`、`GET /v1/blocks/{id}/children?page_size=100`、头 `Authorization: Bearer` 与 `Notion-Version: 2022-06-28`、集成能力 Read/Update/Insert content、404 `object_not_found`、400 `validation_error`、409 `conflict_error`、429 `rate_limited` 与 `Retry-After`、平均 3 请求/秒速率基准、rich_text 2000 字符与 100 块上限、错误体 `request_id`、工作区审计日志套餐限制 | 文档与 API 使用遵守 Notion 官方条款（仅引用接口事实与参数名，未复制文档正文） |
| Python 3.11 Documentation | Python Software Foundation | <https://docs.python.org/3.11/> | `urllib.request`（`Request`、`build_opener`、`HTTPRedirectHandler`、`HTTPSHandler`）、`ssl.create_default_context`、`http.server`（`BaseHTTPRequestHandler`、`ThreadingHTTPServer`）、`json.loads` 钩子、`email.utils.parsedate_to_datetime`、`pathlib` 与 `os.replace` | PSF License |
| RFC 8259 / RFC 9110 / RFC 6585 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法（禁 `NaN`、BOM 处理参考）、HTTP 状态码与 `Retry-After` 头语义、429 Too Many Requests | IETF Trust 相关许可（仅引用标准编号与事实） |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication；T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1102/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | 双向 Web 服务通信与 Web 协议承载的 technique 编号与名称 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。Python 标准库以其原许可 PSF License 使用，本卡未复制或并入第三方库源码；Notion、Notion API、`Notion-Version` 头名、Python、MITRE ATT&CK 编号与 RFC 编号归各自发布方所有，仅作出处标注与协议事实说明。卡内所有地址仅为 `127.0.0.1` 回环、`10.0.0.5` 私网反例与 `.test`/`.invalid` 保留测试后缀，所有数据库/页面/块 ID 均为固定合成 UUID 或哈希派生值，令牌为仅本地 mock 有效的 SHA-256 派生字符串或格式占位说明，不含真实域名、公网 IP、令牌、密钥、凭据与真实恶意代码。

取得日期：2026-12-23。



