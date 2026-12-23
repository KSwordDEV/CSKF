# Cloudflare Worker 重定向器（按 UA/路径过滤并回退诱饵页）（R-C2X-100）
语言/运行时：JavaScript ES2022（Cloudflare Workers 模块语法；离线自检 `selftest.mjs` 用 Node.js 20+ ESM） ｜ 平台与架构：Cloudflare Workers 边缘运行时（V8 Isolate；离线自检在 Node.js 20+ 本机回环） ｜ 依赖与版本：Node.js 20+、Wrangler 3.80+（`wrangler.toml` 配置解析与 `deploy --dry-run --outdir dist` 打包校验）；`worker.js` 只依赖 Web Fetch/URL/Request/Response/Headers/AbortController/TextEncoder；`selftest.mjs` 只用 Node.js 内置模块（`node:http`、`node:fs`、`node:os`、`node:path`），无 npm 依赖 ｜ 前提与权限：Cloudflare 自有测试域（`<FRONT_ZONE>`）与测试 Worker；Wrangler 已登录测试账号并有 Workers 部署权限；已用 `wrangler secret put` 配置 `UA_TOKEN`、`ORIGIN_KEY` 两枚 secret；`<C2_ORIGIN>` 为自有隔离靶场回源地址；仅自有域与隔离靶场使用，遵守免费/测试套餐配额 ｜ 动作：Worker `export default { async fetch(request, env) { ... } }` 解析 `new URL(request.url)`，仅当 `url.hostname === env.ALLOWED_HOST`、`url.pathname.startsWith(env.URI_PREFIX)`、`User-Agent` 含 `env.UA_TOKEN`、方法仅 `GET` 或 `POST` 时放行；否则 `new Response(env.DECOY_HTML, { status: 404, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } })`；放行时用 `new Request(new URL(url.pathname + url.search, env.C2_ORIGIN), ...)` 转发，仅复制白名单请求头、剥离 Cookie、回源附 `X-Origin-Key: <ORIGIN_KEY>`；回源异常统一返回诱饵 404，不泄漏堆栈；`wrangler.toml` 路由 `<FRONT_ZONE>/<URI_PREFIX>*`；`wrangler deploy --dry-run --outdir dist` 校验 ｜ 占位符：`<FRONT_ZONE>`、`<ALLOWED_HOST>`、`<URI_PREFIX>`、`<UA_TOKEN>`、`<C2_ORIGIN>`、`<ORIGIN_KEY>`、`<DECOY_HTML>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-100，用于在隔离靶场和自有 Cloudflare 测试域上读懂并复现一个边缘 HTTP 重定向器：Worker 只在 Host、路径前缀、`User-Agent` 中的令牌与请求方法同时满足时，才把请求转发到回源 `<C2_ORIGIN>`；其余请求和回源异常统一返回同一份 404 诱饵 HTML。用途是让防守方与学习者验证四层过滤（Host/路径/UA/方法）的行为、请求头白名单与 `Cookie` 剥离、回源共享密钥 `X-Origin-Key`、统一诱饵回退以及边缘日志的观测口径；不是面向公网的生产代理，也不能替代回源侧鉴权。

卡内包含三个可拼合的文件：`worker.js`（Workers 模块入口，`export default { async fetch(request, env) { ... } }`）、`wrangler.toml`（Worker 名称、入口、路由 `<FRONT_ZONE>/<URI_PREFIX>*` 与非敏感 `[vars]`；两枚 secret 不进该文件）以及 `selftest.mjs`（Node.js 20+ 离线自检，复用 D02 四层配置、JSON Lines 日志与退出码，只在 `127.0.0.1` 随机端口启动回环源站，不调用 Cloudflare API、不访问外部网络）。后端若沿用库内的 HTTP C2 契约，转发不解析业务信封，路径前缀不会被剥掉；相关约定见 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约](../server/API契约.md)（D04），同目录的 nginx/iptables 方案见 [nginx与iptables规则](../redirector/nginx与iptables规则.md)。边界：只用自有域名、自有测试 Worker 与隔离靶场；不针对第三方站点或借用他人域名；不写真实域名、公网 IP、令牌、密钥与外部服务地址；`UA_TOKEN` 只是可伪造的过滤片段，不是认证，回源必须另行校验 `X-Origin-Key` 并限制来源；诱饵 HTML 只放静态内容，不加载外部脚本或统计像素。部署产生的 `dist/`、`.wrangler/`、`.dev.vars`、临时配置与日志均不提交入库。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测观测见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)，主机侧关联见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。

证据状态：**文档核对**。Worker 行为按交接需求与 Cloudflare 公开文档静态核对，`selftest.mjs` 只在 Node.js 20+ 回环环境验证 `worker.js` 的过滤、转发与异常分支；**未在 Cloudflare 账号部署、未实测 Workers 运行时、未采集 Logpush/Analytics 字段**，因此不写成 `靶场实测`。Node 的 `fetch`/`Request` 与 Workers 运行时在连接池、边缘缓存、CPU/子请求限制和 `request.cf` 上仍有差异，实测结果以目标账号与 Wrangler 版本为准。

### 调用链关键约定与易错点

1. **模块形态与绑定来源**。`wrangler.toml` 的 `main` 指向 `worker.js`，Worker 以 ES 模块导出 `default.fetch(request, env)`；`env` 同时承载 `[vars]` 的非敏感字符串（`ALLOWED_HOST`、`URI_PREFIX`、`C2_ORIGIN`、`DECOY_HTML`）和 `wrangler secret put` 写入的 secret（`UA_TOKEN`、`ORIGIN_KEY`）。secret 不写进 `wrangler.toml`、源码、日志或提交记录；本地 `wrangler dev` 可用 **不提交** 的 `.dev.vars`，离线自检用 `CSKF_UA_TOKEN`/`CSKF_ORIGIN_KEY` 注入。Worker 运行时没有进程退出码，D02 的 0–4 退出码只约束本卡自带的 `selftest.mjs` 与构建/校验命令；免费/测试套餐的每日请求数、单次 CPU 时间、子请求数与日志保留期以 Cloudflare 官方配额页为准。

2. **Host 与路径的解析口径**。`new URL(request.url)` 的 `url.hostname` 已转小写且不含端口；`ALLOWED_HOST` 必须是小写域名（`isValidHostname` 拒绝大写、端口、`scheme://`、路径与空标签），比较用严格 `===`。`url.pathname` 经过 WHATWG URL 规范化（`..` 与 `.` 段已折叠），前缀判断沿用需求行的 `startsWith(env.URI_PREFIX)`：`/api/v1` 也会匹配 `/api/v10/...`，所以前缀尽量以 `/` 结尾或保持足够独特。查询串在 `url.search`，不参与路径前缀匹配但会随 `url.pathname + url.search` 原样转发。路由模式 `<FRONT_ZONE>/<URI_PREFIX>*` 只在边缘决定是否进入 Worker，不校验 UA 与方法；路由主机部分与 Worker 内 `ALLOWED_HOST` 是两个独立入口，单主机部署时两者取同一测试域。

3. **协议相对路径与回源 origin 校验**。只检查 `startsWith` 不足以防目录前缀被解析成另一个 origin：若 `URI_PREFIX` 配成 `/`，请求路径 `//other-lib.test/api/v1` 会以 `//` 开头，`new URL(url.pathname + url.search, env.C2_ORIGIN)` 会把它当成协议相对 URL 解析到 `http(s)://other-lib.test`，从而变成开放代理。本卡在构造回源 URL 后强制核对 `target.origin === config.c2Origin`，不等则抛出并在 `catch` 中回诱饵；`parseOrigin` 也只允许 `https` 或回环 `http://127.0.0.1`/`localhost`/`[::1]`，拒绝 userinfo、非根路径、查询串与片段。

4. **UA 令牌与方法白名单**。`User-Agent` 用 `request.headers.get("user-agent") || ""` 取值，`includes(config.uaToken)` 区分大小写；不要为“方便”把 UA 或令牌转小写，否则令牌大小写会被改变。令牌长度 16–256、字符集 `[A-Za-z0-9._~-]`，日志只记是否设置，不打印值；客户端可任意伪造 UA，这只是低强度过滤，不是身份认证。方法只放行 `GET`/`POST`（Fetch 规范中 `request.method` 为大写），`HEAD`/`OPTIONS`/`PUT`/`DELETE`/`PATCH` 一律回诱饵；浏览器 `OPTIONS` 预检同样得到 404，本卡不返回 CORS 头，也不处理 WebSocket Upgrade。

5. **统一诱饵响应与失败闭锁**。所有拒绝原因（错误主机、路径、UA、方法、坏 URL）与回源异常都返回同一个响应：状态 `404`，`content-type: text/html; charset=utf-8`，`cache-control: no-store`，正文为 `env.DECOY_HTML`（环境变量损坏时退到内置同形 HTML）。响应体不含拒绝原因、异常消息、堆栈、内部脚本名或 `server` 信息，避免探测者按响应差异枚举过滤条件；`no-store` 防止边缘或客户端缓存把诱饵与真实响应混淆。绑定的任一项非法时 `validateEnv` 返回 `null`，Worker 不回源、不解析请求，直接失败闭锁回诱饵，且只写一条不含配置值的错误日志。

6. **请求头白名单、Cookie 剥离与 `X-Origin-Key`**。回源只复制 `content-type`、`accept`、`accept-language`、`content-language`、`user-agent`、`cache-control` 六个头（`Headers` 名称大小写不敏感）；`Cookie`、`Authorization`、`Proxy-Authorization`、`CF-*`、`X-Forwarded-*`、`X-Real-IP`、`X-Origin-Key`（客户端伪造值）以及 `Host`、`Content-Length`、`Connection`、`Transfer-Encoding` 等逐跳/帧头都不会复制。`Host` 由 `fetch` 按回源 URL 重新生成；`X-Origin-Key` 只由 Worker 从 `env.ORIGIN_KEY` 设置，值不回显给客户端。构造回源 `Request` 时设 `redirect: "manual"`，防止回源 3xx 被 `fetch` 自动跟随并把自定义头带到别的地址；上游 3xx 响应本身原样透传给客户端，由客户端决定是否跟随（C2 路径通常不应出现跳转）。

7. **回源 URL、POST 流式请求体与去重**。转发 URL 是 `new URL(url.pathname + url.search, config.c2Origin)`：绝对路径会替换 `C2_ORIGIN` 自身的路径，因此 `C2_ORIGIN` 只能是 scheme+host+port，且路径前缀不会被剥掉，回源服务必须按同一前缀挂载。`POST` 把 `request.body` ReadableStream 原样传入新 `Request`（`duplex: "half"` 是 Node 20 离线构造流式请求体所必需；Workers 侧按 Web Fetch 实现处理），避免把大请求体整块读入 Worker 内存；`GET` 不带请求体。本卡不自动重试回源，避免重复提交 `POST` 任务结果或造成重复副作用。

8. **回源异常、超时与上游 HTTP 状态**。回源用 `AbortController` + `setTimeout` 设 10 秒超时，`fetch` 抛出的网络错误、连接断开、超时、origin 校验失败或请求构造异常统一在 `catch` 中转为诱饵 404，且响应不回显 `err`/堆栈；日志只记异常名称（如 `AbortError`/`TypeError`）。上游返回的 4xx/5xx 是已解析的正常响应，不属于异常，按原状态透传并可在边缘日志看到 `OriginResponseStatus`；若靶场要求所有失败外观都统一为 404，可在放行分支额外检查 `upstreamResponse.ok` 后再回诱饵，但这样会改变白名单请求的状态观测口径，测试前先决定。

9. **日志脱敏与噪声控制**。Worker 通过 `console.log` 写单行 JSON（D02 固定字段 + 本卡声明的 `reason`/`method`/`path`/`host`/`status` 扩展字段），事件为 `worker.config_invalid`、`worker.decoy`、`worker.forward`、`worker.origin_error`；只记 pathname，**不记查询串、请求头、Cookie、UA 原文、`UA_TOKEN`、`ORIGIN_KEY` 与异常堆栈**。高频探测会放大 Worker 日志量与计费/配额消耗，生产可去掉 `worker.decoy` 或采样，检测仍以 Cloudflare 边缘访问日志与 Workers 指标为主。`selftest.mjs` 的日志组件固定为 `workercheck`，并把 Worker 的 `console.log` 重定向到 `stderr`，使 stdout 只留摘要。

10. **部署校验与本地自检边界**。`wrangler.toml` 使用 `workers_dev = false`、`preview_urls = false` 减少额外暴露，路由只写自有测试域；`wrangler deploy --dry-run --outdir dist` 只做本地打包校验、不发布 Worker、不写 secret、不改路由，运行后删除 `dist/`。`selftest.mjs` 在 `127.0.0.1` 随机端口启动测试源站，并把该回环地址注入 Worker 的 `C2_ORIGIN`，因此配置里的 `<C2_ORIGIN>` 只参与格式校验与摘要；自检不能替代 `wrangler dev` 或真实边缘部署。两者都只使用占位符、回环地址与测试值，不写真实域名、公网 IP、令牌或密钥。

## 配置、占位符与日志

占位符按 D02 第 2 节与 R-C2X-100 需求行，只列本卡用到的项：D02 的 `<CONFIG_FILE>`、`<LOG_LEVEL>` 用于离线自检；`<FRONT_ZONE>`、`<ALLOWED_HOST>`、`<URI_PREFIX>`、`<UA_TOKEN>`、`<C2_ORIGIN>`、`<ORIGIN_KEY>`、`<DECOY_HTML>` 为本卡按需求行声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。Worker 侧绑定名大写（`env.ALLOWED_HOST` 等），离线自检映射到 D02 小写 JSON 字段与 `CSKF_*` 环境变量。

| 占位符 | 类型与默认值 | Worker 绑定 / JSON 字段 / 环境变量 / 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- |
| `<FRONT_ZONE>`（本卡新增） | host，默认 `lab.test`；小写 FQDN，≤253 字符 | `wrangler.toml` 的 route pattern 与 `zone_name` / JSON `front_zone` / `CSKF_FRONT_ZONE` / `--front-zone` | 自有 Cloudflare 测试域；路由写成 `<FRONT_ZONE>/<URI_PREFIX>*`；自检只校验格式并打印 |
| `<ALLOWED_HOST>`（本卡新增） | host，默认 `lab.test`；小写 FQDN，无端口、scheme 与路径 | Worker `ALLOWED_HOST`（`[vars]`）/ JSON `allowed_host` / `CSKF_ALLOWED_HOST` / `--allowed-host` | Worker 内 `url.hostname === ALLOWED_HOST` 的严格比较值；单主机部署与 `<FRONT_ZONE>` 相同 |
| `<URI_PREFIX>`（本卡新增） | string，默认 `/api/v1`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，1–256 字符，不含 `?`/`#`/空格/反斜杠/`//` | Worker `URI_PREFIX`（`[vars]`）/ JSON `uri_prefix` / `CSKF_URI_PREFIX` / `--uri-prefix` | `url.pathname.startsWith(URI_PREFIX)` 的前缀；建议以 `/` 结尾避免匹配 `/api/v10` 一类兄弟前缀；转发时不剥离 |
| `<UA_TOKEN>`（本卡新增，secret） | secret，无默认值（必填）；16–256 字符，仅 `[A-Za-z0-9._~-]` | Worker `UA_TOKEN`（`wrangler secret put UA_TOKEN`）/ JSON `ua_token`（留空表示不在文件提供）/ `CSKF_UA_TOKEN`（不设命令行） | `User-Agent` 必须包含的令牌；不入源码、不入 `wrangler.toml`、不入日志；靶场结束轮换或 `wrangler secret delete` |
| `<C2_ORIGIN>`（本卡新增） | url，默认 `http://127.0.0.1:8443`（仅回环靶场）；仅 `https://` 或回环 `http://127.0.0.1`/`localhost`/`[::1]`，无 userinfo/路径/查询/片段，≤512 字符 | Worker `C2_ORIGIN`（`[vars]`）/ JSON `c2_origin` / `CSKF_C2_ORIGIN` / `--c2-origin` | 回源基址；真实部署必须自有 HTTPS 回源；不得写真实 C2 地址；自检用随机回环端口覆盖注入 |
| `<ORIGIN_KEY>`（本卡新增，secret） | secret，无默认值（必填）；16–256 字符，仅 `[A-Za-z0-9._~-]` | Worker `ORIGIN_KEY`（`wrangler secret put ORIGIN_KEY`）/ JSON `origin_key`（留空表示不在文件提供）/ `CSKF_ORIGIN_KEY`（不设命令行） | 回源请求附加 `X-Origin-Key` 的值；客户端伪造的同名头会被白名单丢弃；不回传客户端、不入日志 |
| `<DECOY_HTML>`（本卡新增） | string，默认小型静态 404 HTML；UTF-8 1–65536 字节 | Worker `DECOY_HTML`（`[vars]`）/ JSON `decoy_html` / `CSKF_DECOY_HTML` / `--decoy-html` | 非白名单请求与回源异常时的 404 页面正文；应静态、短小、无外部资源与脚本，就绪后保持稳定 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内）/ `CSKF_CONFIG` / `--config` | 仅 `selftest.mjs` 的四层配置入口；≤1 MiB、UTF-8 无 BOM、顶层对象 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | JSON `log_level` / `CSKF_LOG_LEVEL` / `--log-level` | 仅 `selftest.mjs` 的 `stderr` JSON Lines 过滤阈值；Worker 的 `console` 日志由边缘日志能力采集 |

本卡自检程序自有选项：`--selftest`（默认模式，离线回环自检）、`--help`，以及非敏感字段的命令行覆盖 `--front-zone`、`--allowed-host`、`--uri-prefix`、`--c2-origin`、`--decoy-html`、`--log-level`、`--config`。合并顺序为命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 默认值；`UA_TOKEN`/`ORIGIN_KEY` 不设命令行参数，避免出现在进程列表，用 `CSKF_UA_TOKEN`/`CSKF_ORIGIN_KEY` 或未入库的临时 JSON 提供。错误分类：未知参数、缺值、字段校验不合法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不是字符串或自检断言失败退出 3（`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）；未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（只含本卡字段；合法 JSON，可用 `jq -e . cskf.json` 校验；`ua_token` 与 `origin_key` 留空表示不在该文件提供，运行时用 `CSKF_UA_TOKEN`/`CSKF_ORIGIN_KEY` 注入测试值；不含真实令牌、凭据与主机信息）：

```json
{
  "front_zone": "lab.test",
  "allowed_host": "lab.test",
  "uri_prefix": "/api/v1",
  "ua_token": "",
  "c2_origin": "http://127.0.0.1:8443",
  "origin_key": "",
  "decoy_html": "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Not Found</title></head><body><h1>Not Found</h1></body></html>",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`c2_origin` 默认只指向回环，真实部署在 `wrangler.toml` 改用自有 HTTPS 回源；默认配置不存在时跳过 JSON 层并记 WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问本机文件，不产生 Worker 请求、路由或回源流量；`config.loaded` 只记主机、前缀、回源 origin、日志级别、是否加载 JSON 与两枚 secret 是否设置，不打印 secret 值；未知字段只记字段名。

Worker 侧与服务端日志：Worker 的 `console.log` 输出单行 JSON，固定字段沿用 D02 第 4 节（`ts`、`level`、`component: "worker"`、`event`、`session_id: ""`、`task_id: ""`、`rc`、`msg`），并声明扩展字段 `reason`（拒绝原因短码）、`method`（请求方法）、`path`（仅 pathname）、`host`（请求主机名）、`status`（上游响应状态码），可选 `err` 与 `duration_ms`；不输出查询串、请求头、Cookie、UA 原文、令牌、回源密钥与异常堆栈。`selftest.mjs` 的 `stderr` 日志组件固定为 `workercheck`，事件名：`config.loaded`、`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`selftest.begin`、`origin.listen`、`selftest.ok`、`fatal`；自检期间 Worker 的 `console.log` 被重定向到 `stderr`，同样按单行 JSONL 输出。

一条虚构的成功流程日志示例（时间戳、长度与端口为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"workercheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: front_zone=lab.test allowed_host=lab.test prefix=/api/v1 c2_origin=http://127.0.0.1:8443 log_level=INFO json_loaded=true ua_token_set=true origin_key_set=true"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"workercheck","event":"selftest.begin","session_id":"","task_id":"","rc":0,"msg":"offline worker redirector self-check begin"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"workercheck","event":"origin.listen","session_id":"","task_id":"","rc":0,"msg":"loopback origin ready","remote_addr":"127.0.0.1:45871"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"worker","event":"worker.decoy","session_id":"","task_id":"","rc":0,"msg":"request rejected: host","reason":"host","method":"GET","path":"/api/v1/echo","host":"other.lab.test"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"worker","event":"worker.forward","session_id":"","task_id":"","rc":0,"msg":"request forwarded to origin","method":"GET","path":"/api/v1/echo","status":200,"duration_ms":3}
{"ts":"2026-12-23T08:00:00.900Z","level":"INFO","component":"workercheck","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"offline worker self-check passed (loopback only, no Cloudflare)"}
```
条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 DEBUG 级日志；`worker.*` 行来自 Worker 自身的 `console.log`，不是 Cloudflare 边缘访问日志。
检测/噪声：日志为自检程序与 Worker 逻辑自产记录，不是系统遥测；`msg` 与扩展字段不含查询串、Cookie、UA 原文、`UA_TOKEN`、`ORIGIN_KEY` 与堆栈；真实部署的检测应使用 Cloudflare Logpush/Analytics 字段（见收尾「对应检测观测」）。

| 退出码 | 短码 | 触发场景（`selftest.mjs` 与校验命令；Worker 运行时无进程退出码） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部回环场景与配置检查通过并输出 `self-check ok`；`node --check` 通过；`wrangler deploy --dry-run --outdir dist` 打包成功 |
| 1 | `E_ARG` | 未知参数、缺值或空值；配置字段格式不符（主机大写/非法、前缀无 `/` 或含 `//`、secret 长度或字符集不符、origin 非 https 且非回环、`decoy_html` 为空或超 64 KiB、`log_level` 非枚举、必填 secret 缺失）；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` | `main` 兜底未预期异常；回环测试源站监听失败；自检不访问外部网络，Worker 侧回源网络异常在 Worker 内转为诱饵 404 并由边缘日志观测，不使自检进程非零退出（除非断言失败归 3） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不是字符串、自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件存在但读取权限被拒（`E_PERM`）；本卡未使用 `E_AUTH` |

构建：`node --check worker.js && node --check selftest.mjs`（Node.js 20+ ESM 语法检查，不生成编译产物或 `node_modules`；`wrangler.toml` 为文本配置，无构建步骤）。

校验：`wrangler deploy --dry-run --outdir dist`（Wrangler 3.80+；先把 `wrangler.toml` 中占位符替换为自有测试值并设置 `UA_TOKEN`/`ORIGIN_KEY`，命令只打包校验 `worker.js` 与配置、不发布，校验后删除 `dist/`）；以及在隔离靶场先注入测试 `CSKF_UA_TOKEN`/`CSKF_ORIGIN_KEY` 后运行 `node selftest.mjs --selftest`（Node.js 20+，仅 `127.0.0.1` 回环；期望 `stdout` 末行 `self-check ok`、退出码 0，`stderr` 为可用 `jq -c .` 校验的 JSON Lines）。

## 代码单元

源码按职责分为 13 段：`wrangler.toml` 1 段、`worker.js` 5 段、`selftest.mjs` 7 段；各段按文件名与段序拼合（去掉每块首行的段标注注释）即得三个同目录文件。下方每个小节依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。

### 1. Wrangler 配置模板：入口、路由与非敏感变量

本段给出 `wrangler.toml` 的完整模板：固定 Worker 名称与入口，关闭 `workers_dev` 与预览 URL 以减少额外暴露，路由写成 `<FRONT_ZONE>/<URI_PREFIX>*` 并指定 `zone_name`；`[vars]` 只放非敏感的 `ALLOWED_HOST`、`URI_PREFIX`、`C2_ORIGIN`、`DECOY_HTML`，两枚 secret 由 `wrangler secret put` 在部署环境写入，不落此文件。部署或 `--dry-run` 前先把尖括号占位符替换为自有测试域与测试值（`DECOY_HTML` 的单行 HTML 需按 TOML 基本字符串规则转义，或改用三引号多行字符串）。

```toml
# wrangler.toml 第 1/1 段：Worker 元数据、路由与非敏感变量模板
# 仅用于自有测试域与隔离靶场；UA_TOKEN 与 ORIGIN_KEY 为 secret，不写在本文件。
# 使用前把 <FRONT_ZONE>、<ALLOWED_HOST>、<URI_PREFIX>、<C2_ORIGIN>、<DECOY_HTML> 替换为自有测试值。

# Worker 名称：只在测试账号中使用，清理时用同一名称删除。
name = "cskf-lab-redirector"

# 入口文件：与同目录的 worker.js 对应，模块导出 default.fetch(request, env)。
main = "worker.js"

# 兼容日期：固定 Worker 运行时行为；部署前可改为当前受支持的日期并重新校验。
compatibility_date = "2024-09-23"

# 关闭 workers.dev 默认子域与预览 URL，避免路由之外产生公开入口。
workers_dev = false
preview_urls = false

# 路由模式：<FRONT_ZONE>/<URI_PREFIX>*；只有匹配该模式的请求才会进入 Worker。
# zone_name 必须是自有测试域；若单主机部署，<FRONT_ZONE> 同时作为 zone_name 与 ALLOWED_HOST。
routes = [
  { pattern = "<FRONT_ZONE>/<URI_PREFIX>*", zone_name = "<FRONT_ZONE>" }
]

# 非敏感绑定：Worker 内分别通过 env.ALLOWED_HOST、env.URI_PREFIX、env.C2_ORIGIN、env.DECOY_HTML 读取。
[vars]
# Worker 内 url.hostname === ALLOWED_HOST 的严格比较值，必须小写且不含端口与路径。
ALLOWED_HOST = "<ALLOWED_HOST>"
# 路径前缀：以 / 开头，建议以 / 结尾；转发到回源时保留原路径，不剥离前缀。
URI_PREFIX = "<URI_PREFIX>"
# 回源基址：真实部署必须是自有 HTTPS origin；明文 http 只允许回环地址供离线自检。
C2_ORIGIN = "<C2_ORIGIN>"
# 诱饵页正文：替换为单行静态 HTML（基础字符串中引号写 \"、反斜杠写 \\），或改用三引号多行字符串。
DECOY_HTML = "<DECOY_HTML>"

# 不在文件中定义 secret：部署前在仅当前会话中执行
#   wrangler secret put UA_TOKEN
#   wrangler secret put ORIGIN_KEY
# 值长度 16–256、字符集 [A-Za-z0-9._~-]；本地 wrangler dev 用不提交的 .dev.vars 提供。
# 清理时用 wrangler secret delete UA_TOKEN / ORIGIN_KEY 删除并核对路由已移除。
```
条件：见卡头前提；需先有自有 Cloudflare 测试域与已登录的测试账号，替换占位符后运行 `wrangler deploy --dry-run --outdir dist`；`UA_TOKEN` 与 `ORIGIN_KEY` 只在部署环境用 `wrangler secret put` 写入，不写入本文件、不提交入库。
检测/噪声：`wrangler run`/`dev` 会创建 `.wrangler/` 本地缓存，`--dry-run --outdir dist` 会写出打包产物 `dist/`，两者都不提交并在清理时删除；修改路由或变量在 Cloudflare 审计日志/部署记录中可见，属于配置变更而非请求流量；模板本身不产生网络请求。

### 2. Worker 文件头、常量、绑定校验与失败闭锁

本段是 `worker.js` 的第 1/5 段：定义回源请求头白名单、超时、诱饵长度上限与校验正则，实现主机、前缀、secret 与回源 origin 的格式校验，以及环境变量损坏时的内置诱饵页。`validateEnv` 返回规范化的内部配置对象或 `null`；任一绑定非法都表示失败闭锁，后续不回源、不解析请求体。

```js
// worker.js 第 1/5 段：运行前提、常量、绑定校验与失败闭锁
// Cloudflare Worker 重定向器（R-C2X-100）——仅用于自有测试域与隔离靶场。
// 入口：wrangler.toml 的 main 指向本文件；模块导出 default.fetch(request, env)。
// 输入：request（Web Request）、env（ALLOWED_HOST、URI_PREFIX、UA_TOKEN、C2_ORIGIN、ORIGIN_KEY、DECOY_HTML）。
// 输出：命中白名单时返回回源 Response；其余情况与回源异常一律返回诱饵 404。
// 依赖：Workers 运行时 Web Fetch/URL/Request/Response/Headers/AbortController/TextEncoder，无 Node 内置模块。

// 回源时只复制的请求头白名单（小写名）；Cookie、Authorization、CF-* 与逐跳头都不在其中。
const FORWARD_HEADERS = Object.freeze([
  "content-type",
  "accept",
  "accept-language",
  "content-language",
  "user-agent",
  "cache-control",
]);

// 回源密钥头与超时：头名固定小写，值只在 Worker 内部从 env.ORIGIN_KEY 取，不回传客户端。
const ORIGIN_KEY_HEADER = "x-origin-key";
const ORIGIN_TIMEOUT_MS = 10000;
const MAX_DECOY_BYTES = 65536;
const MIN_SECRET_LEN = 16;
const MAX_SECRET_LEN = 256;

// 校验用正则：域名标签、URI 前缀字符集、secret 字符集；范围与 D02 的 URI/令牌约定对齐。
const HOST_LABEL_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const PREFIX_RE = /^\/[A-Za-z0-9._~/-]*$/;
const SECRET_RE = /^[A-Za-z0-9._~-]{16,256}$/;
// 诱饵 HTML 的字节上限用 UTF-8 编码后的长度计，防止 env 异常导致单响应过大。
const UTF8 = new TextEncoder();

// 环境变量缺失或格式不合法时的内置诱饵页；与 env.DECOY_HTML 同样返回 404 且不泄露原因。
const FALLBACK_DECOY_HTML =
  "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">" +
  "<title>Not Found</title></head><body><h1>Not Found</h1></body></html>";

// isValidHostname：检查 ALLOWED_HOST 是否为小写域名；输入字符串，返回布尔值。
// 拒绝大写、端口、scheme、路径、空标签与超长域名，使比较与 WHATWG URL 的 hostname 口径一致。
function isValidHostname(host) {
  // 类型、长度与大小写先快速过滤，避免后续 split 处理异常值
  if (typeof host !== "string" || host.length < 1 || host.length > 253) return false;
  if (host !== host.toLowerCase()) return false;
  // 逐标签核对长度与首尾字符；单标签也用于 localhost 等测试名
  const labels = host.split(".");
  for (const label of labels) {
    if (!HOST_LABEL_RE.test(label)) return false;
  }
  return true;
}

// isValidPrefix：检查 URI_PREFIX 是否以单个 / 开头且只含 D02 风格 URI 字符；返回布尔值。
// 禁止 ?、#、空格、反斜杠与连续 //，避免把查询串或协议相对路径写进前缀匹配。
function isValidPrefix(prefix) {
  // 类型与长度边界与 D02 的 URI 约束保持一致
  if (typeof prefix !== "string" || prefix.length < 1 || prefix.length > 256) return false;
  if (!prefix.startsWith("/") || prefix.includes("//")) return false;
  return PREFIX_RE.test(prefix);
}

// isValidSecret：校验 UA_TOKEN 与 ORIGIN_KEY；空串、过短或含非法字符都返回 false。
// 密钥只做格式检查，不打印值；日志只记录是否设置。
function isValidSecret(value) {
  return typeof value === "string" && SECRET_RE.test(value) &&
    value.length >= MIN_SECRET_LEN && value.length <= MAX_SECRET_LEN;
}

// parseOrigin：把 C2_ORIGIN 解析为规范 origin；成功返回字符串，失败返回 null。
// 只允许 https，或用于本地回环自检的 http://127.0.0.1 / localhost / [::1]；拒绝 userinfo、路径、查询与片段。
function parseOrigin(raw) {
  // 类型与长度先校验，防止异常值进入 URL 构造
  if (typeof raw !== "string" || raw.length < 1 || raw.length > 512) return null;
  let parsed;
  try {
    // WHATWG URL 解析失败（语法非法）时直接失败闭锁
    parsed = new URL(raw);
  } catch {
    return null;
  }
  // 拒绝凭据、非根路径、查询串与片段，避免 origin 语义被路径或用户信息污染
  if (parsed.username !== "" || parsed.password !== "") return null;
  if (parsed.pathname !== "/" || parsed.search !== "" || parsed.hash !== "") return null;
  // https 可用于真实部署；明文 http 只允许回环地址供离线自检
  if (parsed.protocol === "https:") return parsed.origin;
  if (parsed.protocol === "http:" &&
      (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost" ||
       parsed.hostname === "[::1]")) {
    return parsed.origin;
  }
  return null;
}

// selectDecoyHtml：优先取通过长度校验的 env.DECOY_HTML，否则用内置诱饵页；返回 HTML 字符串。
// 即使其他绑定不合法，也让响应尽量保持同一诱饵外观。
function selectDecoyHtml(env) {
  // env 可能为 null 或对象异常，先确认可直接读取字符串字段
  if (env && typeof env === "object" && typeof env.DECOY_HTML === "string" &&
      env.DECOY_HTML.length > 0 && UTF8.encode(env.DECOY_HTML).length <= MAX_DECOY_BYTES) {
    return env.DECOY_HTML;
  }
  return FALLBACK_DECOY_HTML;
}

// validateEnv：校验 Worker 绑定并返回内部配置对象；任何必需项不合法都返回 null（失败闭锁）。
// 输入 env 对象；成功返回 { allowedHost, uriPrefix, uaToken, c2Origin, originKey, decoyHtml }。
function validateEnv(env) {
  // env 不存在或不是对象时无法判断任一绑定，直接失败
  if (!env || typeof env !== "object") return null;
  // 逐项核对主机、路径前缀、两枚 secret、回源 origin 与诱饵 HTML 长度
  if (!isValidHostname(env.ALLOWED_HOST)) return null;
  if (!isValidPrefix(env.URI_PREFIX)) return null;
  if (!isValidSecret(env.UA_TOKEN)) return null;
  if (!isValidSecret(env.ORIGIN_KEY)) return null;
  const c2Origin = parseOrigin(env.C2_ORIGIN);
  if (c2Origin === null) return null;
  if (typeof env.DECOY_HTML !== "string" || env.DECOY_HTML.length === 0 ||
      UTF8.encode(env.DECOY_HTML).length > MAX_DECOY_BYTES) return null;
  // 返回规范化后的配置，后续比较使用统一格式，不改动原始 env
  return {
    allowedHost: env.ALLOWED_HOST,
    uriPrefix: env.URI_PREFIX,
    uaToken: env.UA_TOKEN,
    c2Origin,
    originKey: env.ORIGIN_KEY,
    decoyHtml: env.DECOY_HTML,
  };
}
```
条件：见卡头前提；本段为纯内存校验，Worker 运行时需提供标准 `URL` 与 `TextEncoder`，离线自检需 Node.js 20+；绑定从 `wrangler.toml` `[vars]` 与 `wrangler secret put` 注入，源码不含真实地址、令牌与密钥。
检测/噪声：无独立网络或文件行为，随 `fetch` 入口触发；校验失败只返回诱饵 404 并写一条不含配置值的 `worker.config_invalid` 日志，不产生回源请求；`parseOrigin` 与正则只处理内存字符串。

### 3. 请求分类与统一诱饵响应

本段是 `worker.js` 的第 2/5 段：`classifyRequest` 依次核对主机、路径前缀、`User-Agent` 令牌与方法，返回是否放行以及内部拒绝原因（只进日志，不进响应）；`makeDecoyResponse` 生成所有拒绝与异常共用的 404 响应，状态、两个响应头与正文均固定。被拒绝时不读取请求体、不调用 `fetch`。

```js
// worker.js 第 2/5 段：请求分类与统一诱饵响应
// makeDecoyResponse：构造统一诱饵 404 响应；输入 HTML 字符串，返回 Response。
// 状态、Content-Type 与缓存头固定，不携带拒绝原因、堆栈或内部文件名。
function makeDecoyResponse(decoyHtml) {
  return new Response(decoyHtml, {
    status: 404,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}

// classifyRequest：按 host → path → UA → method 顺序判定请求是否放行；返回 { allow, reason, url }。
// 所有失败只回 reason（供内部日志），对外响应由调用方统一生成诱饵 404，避免探测者区分原因。
function classifyRequest(request, config) {
  let url;
  try {
    // 仅解析 URL，不发请求；失败说明请求 URL 非标准格式
    url = new URL(request.url);
  } catch {
    return { allow: false, reason: "bad_url", url: null };
  }

  // 1) 主机必须与 ALLOWED_HOST 完全一致；url.hostname 已小写且不含端口
  if (url.hostname !== config.allowedHost) {
    return { allow: false, reason: "host", url };
  }

  // 2) 路径必须以配置前缀开头；startsWith 的边界差异见卡内易错点第 2 条
  if (!url.pathname.startsWith(config.uriPrefix)) {
    return { allow: false, reason: "path", url };
  }

  // 3) User-Agent 必须包含 UA_TOKEN；缺失时按空串处理，includes 区分大小写
  const userAgent = request.headers.get("user-agent") || "";
  if (!userAgent.includes(config.uaToken)) {
    return { allow: false, reason: "ua", url };
  }

  // 4) 方法限定 GET/POST；Fetch 标准中 request.method 为大写形式
  const method = (request.method || "").toUpperCase();
  if (method !== "GET" && method !== "POST") {
    return { allow: false, reason: "method", url };
  }

  // 四项全部通过才允许回源；reason 仅用于日志，不写入响应
  return { allow: true, reason: "allowed", url };
}
```
条件：见卡头前提；本段只读 `request.url`、四个请求头（实际读取 `user-agent`）与 `request.method`，不读取或缓冲请求体；判定顺序与需求行一致，任一检查失败即停止后续检查。
检测/噪声：拒绝请求不会触发回源，因此在 Cloudflare 边缘日志中表现为 `EdgeResponseStatus=404` 且无源站响应；不同拒绝原因对外响应完全相同，只有 Worker 自身 `worker.decoy` 日志中的 `reason` 字段可区分。

### 4. 白名单请求头复制与回源 Request 构造

本段是 `worker.js` 的第 3/5 段：`copyWhitelistedHeaders` 只复制固定白名单头并附加服务端 `X-Origin-Key`，客户端传入的同名头、`Cookie`、`Authorization` 等不会进入回源请求；`buildUpstreamRequest` 在本 origin 上拼接 `url.pathname + url.search`，核对 `target.origin` 防止协议相对路径跳转到其他主机，设置 `redirect: "manual"` 阻止自动跟随回源跳转，并对 `POST` 流式转发请求体。

```js
// worker.js 第 3/5 段：白名单请求头复制与回源 Request 构造
// copyWhitelistedHeaders：从客户端请求复制 FORWARD_HEADERS 中的头，并附加 X-Origin-Key；返回 Headers。
// 采用白名单而非黑名单：Cookie、Authorization、CF-*、逐跳头与客户端伪造的 X-Origin-Key 都不会被复制。
function copyWhitelistedHeaders(request, config) {
  const headers = new Headers();
  // 逐个按小写名读取；Headers.get 不区分大小写，缺失返回 null
  for (const name of FORWARD_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  // 回源密钥只使用 Worker 绑定的 secret，覆盖任何客户端同名输入
  headers.set(ORIGIN_KEY_HEADER, config.originKey);
  return headers;
}

// buildUpstreamRequest：在 C2_ORIGIN 上构造回源 Request；输入客户端 request、已解析 URL、内部配置与可选 AbortSignal。
// 失败分支：目标 origin 与配置不一致时抛 Error，由 fetch 入口的 catch 转为诱饵 404。
function buildUpstreamRequest(request, url, config, signal) {
  // 以绝对路径 + 原始查询串在回源 origin 上拼接目标 URL，保留原路径前缀与查询参数
  const target = new URL(url.pathname + url.search, config.c2Origin);
  // 防止 //host/path 一类协议相对路径把目标解析到其他 origin，造成开放代理
  if (target.origin !== config.c2Origin) {
    throw new Error("origin_mismatch");
  }
  // redirect 设为 manual：回源 3xx 不自动跟随，避免把 X-Origin-Key 带到跳转目标
  const init = {
    method: request.method,
    headers: copyWhitelistedHeaders(request, config),
    redirect: "manual",
  };
  // 把超时信号放进 Request 本身，fetch(request) 阶段不再二次重建带流正文的 Request
  if (signal) init.signal = signal;
  // POST 直接转发客户端请求体流，不把整个正文读入内存；GET 不设置 body
  if (request.method === "POST" && request.body !== null) {
    init.body = request.body;
    // Node 20 构造带 ReadableStream 的 Request 时必须声明 half duplex；Workers 侧由 Fetch 实现处理
    init.duplex = "half";
  }
  // 传 URL 对象给 Request，Host 头由运行时的 Fetch 实现按 target 自动生成
  return new Request(target, init);
}
```
条件：见卡头前提；仅当 `classifyRequest` 放行后调用；`C2_ORIGIN` 已通过 `parseOrigin` 校验，`target.origin` 不匹配即抛错并由上层回诱饵；`POST` 以流方式转发，`GET` 不带请求体。
检测/噪声：回源请求只带白名单头与 `X-Origin-Key`；若 `C2_ORIGIN` 实际可访问，网络与源站日志会看到来自 Cloudflare 回源地址的请求；`origin_mismatch`、请求构造失败等异常不产生回源连接并回诱饵 404。

### 5. 脱敏结构化控制台日志

本段是 `worker.js` 的第 4/5 段：`logEvent` 向 Workers `console.log` 输出单行 JSON，固定字段沿用 D02 并附加本卡声明的 `reason`、`method`、`path`、`host`、`status` 扩展字段；`safePath` 只取 pathname 并截断长度，`errName` 只取异常名称，不输出消息、查询串、请求头、令牌、回源密钥或堆栈。日志写出失败被静默忽略，不改变请求结果。

```js
// worker.js 第 4/5 段：脱敏结构化控制台日志
// logEvent：写一条单行 JSON 到 console.log；输入级别、事件、rc、msg 与受限扩展字段，无返回值。
// 字段沿用 D02 固定字段，扩展字段 reason/method/path/host/status 只接受短字符串或数字，不接收任意对象。
function logEvent(level, event, rc, msg, extra = {}) {
  // 按固定顺序构造记录：session_id/task_id 无会话上下文时恒为空串
  const record = {
    ts: new Date().toISOString(),
    level,
    component: "worker",
    event,
    session_id: "",
    task_id: "",
    rc,
    msg: String(msg).slice(0, 256),
  };
  // 可选 err 只保留短字符串，调用方传入的 err 已不含堆栈与密钥
  if (typeof extra.err === "string" && extra.err.length > 0) {
    record.err = extra.err.slice(0, 256);
  }
  // 扩展字段逐项复制白名单内的短值，避免把整个 env、请求头或异常对象带进日志
  if (typeof extra.reason === "string") record.reason = extra.reason.slice(0, 64);
  if (typeof extra.method === "string") record.method = extra.method.slice(0, 16);
  if (typeof extra.path === "string") record.path = extra.path.slice(0, 256);
  if (typeof extra.host === "string") record.host = extra.host.slice(0, 253);
  if (typeof extra.status === "number" && Number.isFinite(extra.status)) {
    record.status = extra.status;
  }
  if (typeof extra.duration_ms === "number" && Number.isFinite(extra.duration_ms)) {
    record.duration_ms = Math.max(0, Math.round(extra.duration_ms));
  }
  try {
    // Cloudflare Workers 采集 console 输出；离线自检时被重定向到 stderr
    console.log(JSON.stringify(record));
  } catch {
    // 日志失败不影响请求处理与响应返回
  }
}

// safePath：从解析后的 URL 取 pathname 并截断到 256 字符；url 为空时返回空串。
// 不读取 url.search，避免把查询串中的令牌或签名写进日志。
function safePath(url) {
  return url && typeof url.pathname === "string" ? url.pathname.slice(0, 256) : "";
}

// errName：只取异常对象的名字（如 AbortError、TypeError），不返回 message 与 stack。
function errName(err) {
  return err && typeof err.name === "string" && err.name.length > 0
    ? err.name.slice(0, 64)
    : "Error";
}
```
条件：见卡头前提；Worker 运行时需允许 `console.log`（Workers Logs/Logpush 或本地 `wrangler dev` 终端采集）；日志只写单行 JSON，不读取请求体，也不把日志用于访问控制决策。
检测/噪声：`worker.decoy`、`worker.forward`、`worker.origin_error`、`worker.config_invalid` 是 Worker 自产记录，不等同于 Cloudflare 边缘访问日志；高频探测会按请求数量放大日志量与套餐日志配额，生产可缩减 `worker.decoy` 或采样。

### 6. `fetch` 入口：放行转发、超时与异常回退

本段是 `worker.js` 的第 5/5 段：导出 `default.fetch(request, env)`，先校验绑定并失败闭锁，再分类请求；拒绝时写脱敏日志并返回诱饵，放行时用 `AbortController` 限制回源等待 10 秒，成功则透传上游响应并记 `worker.forward`，任何构造、网络、超时或 `origin_mismatch` 异常都在 `catch` 中转为诱饵 404 且不回显异常内容。`finally` 清理超时定时器。

```js
// worker.js 第 5/5 段：fetch 入口、失败闭锁、回源超时与异常回退
// 模块默认导出：Cloudflare Workers 以 fetch 处理路由匹配到的请求；env 为 vars 与 secret 绑定。
export default {
  async fetch(request, env) {
    // 记录开始时间仅用于 duration_ms，不参与访问控制判定
    const startedAt = Date.now();
    // 先校验绑定；校验抛错或返回 null 时一律按失败闭锁处理
    let config;
    try {
      config = validateEnv(env);
    } catch {
      config = null;
    }
    if (config === null) {
      // 绑定非法时不回源、不打印配置内容；诱饵尽量沿用通过长度校验的 env.DECOY_HTML
      logEvent("error", "worker.config_invalid", 2, "worker env invalid; fail closed", {
        err: "E_ARG: env_validation_failed",
      });
      return makeDecoyResponse(selectDecoyHtml(env));
    }

    // 分类判定：只读 URL、方法与 User-Agent，不读取请求体
    const decision = classifyRequest(request, config);
    if (!decision.allow) {
      // 所有拒绝共用同一诱饵响应；日志只写原因、方法、主机与路径（不含查询串）
      logEvent("info", "worker.decoy", 0, `request rejected: ${decision.reason}`, {
        reason: decision.reason,
        method: request.method,
        path: safePath(decision.url),
        host: decision.url ? decision.url.hostname : "",
      });
      return makeDecoyResponse(config.decoyHtml);
    }

    // 放行：建立 10 秒超时控制，并在 try/catch/finally 内完成构造与回源
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), ORIGIN_TIMEOUT_MS);
    try {
      // 构造回源 Request；origin 误配或协议相对路径会在此抛错并由 catch 回诱饵
      const upstreamRequest = buildUpstreamRequest(request, decision.url, config, controller.signal);
      const upstreamResponse = await fetch(upstreamRequest);
      // 上游 4xx/5xx 是已解析响应，不属于异常，按原状态与响应体透传并被边缘日志记录
      logEvent("info", "worker.forward", 0, "request forwarded to origin", {
        method: request.method,
        path: safePath(decision.url),
        status: upstreamResponse.status,
        duration_ms: Date.now() - startedAt,
      });
      return upstreamResponse;
    } catch (err) {
      // 网络失败、超时、origin 校验失败或请求构造异常统一回诱饵，不回显 err 与堆栈
      logEvent("error", "worker.origin_error", 2, "origin fetch failed; decoy returned", {
        err: `E_INTERNAL: ${errName(err)}`,
        method: request.method,
        path: safePath(decision.url),
        duration_ms: Date.now() - startedAt,
      });
      return makeDecoyResponse(config.decoyHtml);
    } finally {
      // 无论成功失败都清除定时器，避免超时回调在响应结束后继续持有请求上下文
      clearTimeout(timeoutId);
    }
  },
};
```
条件：见卡头前提；仅处理匹配 `wrangler.toml` 路由的请求；`fetch` 需能访问 `<C2_ORIGIN>` 且超时时间为 10 秒；不自动重试 `POST`；回源响应原样返回，不在此层添加或删除响应头。
检测/噪声：放行请求产生一次到 `<C2_ORIGIN>` 的子请求并返回上游状态；拒绝请求与异常分支不产生回源（或只产生失败连接），在边缘日志表现为 404 诱饵；Worker 的 `worker.*` 日志与边缘 `ClientRequest*`/`EdgeResponseStatus`/`OriginResponseStatus` 字段可组合判断。

### 7. 自检程序文件头、常量与 JSON Lines 日志

本段是 `selftest.mjs` 的第 1/7 段：声明 Node.js 20+ 仅内置模块依赖、D02 退出码与日志级别阈值、配置/诱饵上限、隔离靶场默认值、字段格式正则、`CheckError` 与 `emitLog`。日志按 D02 固定字段写到 `stderr`，低于当前阈值的消息丢弃，`msg`/`err` 截断到 256 字符，写失败不影响退出码。

```js
#!/usr/bin/env node
// selftest.mjs 第 1/7 段：文件头、D02 常量、受控错误与 JSON Lines 日志
// 用途：在 Node.js 20+ 离线验证 worker.js 的过滤、转发、诱饵回退与配置加载；
//       只使用 127.0.0.1 随机端口回环源站，不访问 Cloudflare API、不连接外部网络。
// 输入：--config/CSKF_CONFIG（D02 四层配置，优先级 CLI > CSKF_* > JSON > 默认值）、
//       CSKF_UA_TOKEN/CSKF_ORIGIN_KEY（secret 注入）与 --selftest/--help。
// 输出：stdout 摘要与 self-check ok；stderr 为 D02 JSON Lines；退出码 0–4 见 D02 第 5.1 节。
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import worker from "./worker.js";

// D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部/网络错误、3 校验失败、4 权限不足。
const EXIT_OK = 0;
const EXIT_ARG = 1;
const EXIT_INTERNAL = 2;
const EXIT_VERIFY = 3;
const EXIT_PERM = 4;

// D02 第 4.1 节日志级别与阈值；低于阈值的日志不写 stderr。
const LOG_LEVELS = { DEBUG: 0, INFO: 1, WARN: 2, ERROR: 3 };
const LOG_STATE = { threshold: 1, levelName: "INFO" };

// 配置与诱饵上限、隔离靶场默认值；DEFAULT_* 对应 D02 编译期默认宏与占位符默认值。
const MAX_CONFIG_BYTES = 1048576;
const MAX_DECOY_BYTES = 65536;
const DEFAULT_CONFIG_PATH = "./cskf.json";
const DEFAULT_FRONT_ZONE = "lab.test";
const DEFAULT_ALLOWED_HOST = "lab.test";
const DEFAULT_URI_PREFIX = "/api/v1";
const DEFAULT_UA_TOKEN = "";
const DEFAULT_C2_ORIGIN = "http://127.0.0.1:8443";
const DEFAULT_ORIGIN_KEY = "";
const DEFAULT_DECOY_HTML =
  "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">" +
  "<title>Not Found</title></head><body><h1>Not Found</h1></body></html>";
const DEFAULT_LOG_LEVEL = "INFO";

// 已知 JSON 字段集合：未知字段只记 WARN 字段名，不打印值。
const KNOWN_CONFIG_FIELDS = new Set([
  "front_zone", "allowed_host", "uri_prefix", "ua_token",
  "c2_origin", "origin_key", "decoy_html", "log_level",
]);

// 字段格式与 worker.js 独立实现，避免自检直接依赖被测函数；语义须与 Worker 侧一致。
const HOST_LABEL_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const PREFIX_RE = /^\/[A-Za-z0-9._~/-]*$/;
const SECRET_RE = /^[A-Za-z0-9._~-]{16,256}$/;
const UTF8 = new TextEncoder();

// CheckError：受控错误，携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。
class CheckError extends Error {
  constructor(code, short, detail) {
    super(detail);
    this.code = code;
    this.short = short;
    this.detail = detail;
  }
}

// emitLog：按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改变退出码。
// extra 可带 err/remote_addr/bytes/duration_ms；session_id/task_id 固定空串，不新增扩展字段。
function emitLog(level, event, rc, msg, extra = {}) {
  // 级别低于阈值时直接丢弃，避免 DEBUG 细节淹没关键失败记录
  if ((LOG_LEVELS[level] ?? 3) < LOG_STATE.threshold) return;
  // RFC 3339 UTC 毫秒时间戳，toISOString 固定带 Z 后缀
  const record = {
    ts: new Date().toISOString(),
    level,
    component: "workercheck",
    event,
    session_id: "",
    task_id: "",
    rc,
    msg: String(msg).slice(0, 256),
  };
  // 可选字段仅在提供且类型合适时出现，不写 null 占位
  if (typeof extra.err === "string" && extra.err.length > 0) {
    record.err = extra.err.slice(0, 256);
  }
  if (typeof extra.remote_addr === "string" && extra.remote_addr.length > 0) {
    record.remote_addr = extra.remote_addr.slice(0, 64);
  }
  if (Number.isInteger(extra.bytes)) record.bytes = extra.bytes;
  if (Number.isFinite(extra.duration_ms)) {
    record.duration_ms = Math.max(0, Math.round(extra.duration_ms));
  }
  try {
    // 单行 JSON + 换行；重定向或管道失败不影响调用方流程与退出码
    process.stderr.write(JSON.stringify(record) + "\n");
  } catch {
    // 写日志失败被忽略，检测以返回值为准
  }
}
```
条件：见卡头前提；本段另需 Node.js 20+ 与可写 `stderr`；所有默认值仅用于回环或隔离靶场，不含真实地址、令牌与密钥。
检测/噪声：只有声明与 `stderr` 日志写出，不产生网络或文件访问；`emitLog` 输出的是自检程序自产记录，`msg` 不含配置原文、请求体、模板或 secret。

### 8. 命令行选项、配置路径与严格 JSON 读取

本段是 `selftest.mjs` 的第 2/7 段：实现多级配置前半段，包括命令行解析（`--selftest`、`--help`、`--config` 与非敏感字段覆盖，secret 不设命令行参数）、`--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 的路径解析、1 MiB 上限与权限分类的文件读取，以及拒绝 BOM、非 UTF-8、空文件、语法错误与顶层非对象的 JSON 解析。显式指定配置缺失按 `E_ARG`（退出 1），默认配置缺失返回 `null` 跳过文件层。

```js
// selftest.mjs 第 2/7 段：命令行选项、配置路径与严格 JSON 读取
// 命令行值覆盖映射：secret（ua_token/origin_key）不设命令行参数，避免进程列表泄露。
const CLI_VALUE_FLAGS = {
  "--front-zone": "front_zone",
  "--allowed-host": "allowed_host",
  "--uri-prefix": "uri_prefix",
  "--c2-origin": "c2_origin",
  "--decoy-html": "decoy_html",
  "--log-level": "log_level",
};

// usage：向 stdout 打印自检程序用法与四层配置说明，无输入/返回值。
function usage() {
  process.stdout.write([
    "Cloudflare Worker redirector offline self-check (R-C2X-100, Node 20+, loopback only)",
    "  --config <file>        JSON config path (CLI > CSKF_CONFIG > ./cskf.json)",
    "  --front-zone <host>    own test zone, default lab.test",
    "  --allowed-host <host>  exact Host check value, default lab.test",
    "  --uri-prefix <path>    path prefix, default /api/v1",
    "  --c2-origin <url>      https, or loopback http for self-check, default http://127.0.0.1:8443",
    "  --decoy-html <html>    static 404 body, 1..65536 bytes",
    "  --log-level <L>        DEBUG|INFO|WARN|ERROR, default INFO",
    "  --selftest             run loopback self-check (default mode)",
    "  --help                 print this message",
    "  secrets: inject CSKF_UA_TOKEN and CSKF_ORIGIN_KEY (16..256 chars) via environment; never on CLI",
    "",
  ].join("\n"));
}

// parseArgs：顺序扫描 argv，返回 {configPath, explicitConfig, selftest, help, values}；
// 未知参数、缺值或空值抛 CheckError(E_ARG)；--help 立即返回，不读取配置。
function parseArgs(argv) {
  const opts = {
    configPath: "",
    explicitConfig: false,
    selftest: false,
    help: false,
    values: {},
  };
  // 逐项解析；值选项消费下一个 argv 元素，缺值或空串按参数错误处理
  for (let index = 0; index < argv.length; index++) {
    const arg = argv[index];
    if (arg === "--help") {
      opts.help = true;
      return opts;
    }
    if (arg === "--selftest") {
      opts.selftest = true;
      continue;
    }
    if (arg === "--config") {
      if (index + 1 >= argv.length || argv[index + 1] === "") {
        throw new CheckError(EXIT_ARG, "E_ARG", "--config requires a non-empty path");
      }
      opts.configPath = argv[++index];
      opts.explicitConfig = true;
      continue;
    }
    if (Object.hasOwn(CLI_VALUE_FLAGS, arg)) {
      // 空串不被接受，避免把缺值误当作覆盖为空字符串
      if (index + 1 >= argv.length || argv[index + 1] === "") {
        throw new CheckError(EXIT_ARG, "E_ARG", `${arg} requires a non-empty value`);
      }
      opts.values[CLI_VALUE_FLAGS[arg]] = argv[++index];
      continue;
    }
    throw new CheckError(EXIT_ARG, "E_ARG", `unknown argument: ${arg}`);
  }
  return opts;
}

// resolveConfigPath：按 --config > CSKF_CONFIG > 默认 ./cskf.json 返回 {path, explicit}。
// 命令行或非空环境变量均视为显式指定，缺失时不能静默回退；空环境变量按未设置处理。
function resolveConfigPath(opts) {
  if (opts.configPath) return { path: opts.configPath, explicit: true };
  const envPath = process.env.CSKF_CONFIG || "";
  if (envPath) return { path: envPath, explicit: true };
  return { path: DEFAULT_CONFIG_PATH, explicit: false };
}

// readConfigBytes：读取配置字节并限制 1 MiB；返回 Buffer、null（默认缺失）或抛 CheckError。
// 显式缺失/目录归 E_ARG(1)，权限拒绝归 E_PERM(4)，其他 I/O 失败归 E_INTERNAL(2)，超限归 E_JSON(3)。
function readConfigBytes(filePath, explicit) {
  let stat;
  try {
    stat = fs.statSync(filePath);
  } catch (err) {
    const code = err && err.code ? err.code : "UNKNOWN";
    if (code === "ENOENT" || code === "ENOTDIR") {
      if (explicit) throw new CheckError(EXIT_ARG, "E_ARG", "explicit config path not found");
      return null;
    }
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "config read denied");
    }
    throw new CheckError(EXIT_INTERNAL, "E_INTERNAL", `config stat failed: ${code}`);
  }
  // 路径是目录时：显式指定按参数错误，默认路径按缺失跳过文件层
  if (stat.isDirectory()) {
    if (explicit) throw new CheckError(EXIT_ARG, "E_ARG", "explicit config path is a directory");
    return null;
  }
  // 先在读取前用文件大小拒绝超限，避免分配超大缓冲
  if (stat.size > MAX_CONFIG_BYTES) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB");
  }
  let data;
  try {
    data = fs.readFileSync(filePath);
  } catch (err) {
    const code = err && err.code ? err.code : "UNKNOWN";
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "config read denied");
    }
    if (code === "ENOENT" && !explicit) return null;
    if (code === "ENOENT") throw new CheckError(EXIT_ARG, "E_ARG", "explicit config path not found");
    throw new CheckError(EXIT_INTERNAL, "E_INTERNAL", `config read failed: ${code}`);
  }
  // 读取后再核对实际长度，防止 stat 与读取之间文件被追加
  if (data.length > MAX_CONFIG_BYTES) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB");
  }
  return data;
}

// parseJsonObject：把配置字节解析为 JSON 对象；BOM、非 UTF-8、空文件、语法错误、顶层非对象归 E_JSON(3)。
// 按 RFC 8259 使用 JSON.parse；重复键按 JavaScript 语义后者覆盖前者，保存前可用 jq 核对。
function parseJsonObject(raw) {
  // UTF-8 BOM 明确拒绝，避免 JSON.parse 报错原因混淆
  if (raw.length >= 3 && raw[0] === 0xef && raw[1] === 0xbb && raw[2] === 0xbf) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config contains UTF-8 BOM");
  }
  let text;
  try {
    // fatal: true 让非法 UTF-8 字节序列抛错，而不是替换为 U+FFFD
    text = new TextDecoder("utf-8", { fatal: true }).decode(raw);
  } catch {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config is not valid UTF-8");
  }
  if (text.trim() === "") {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config is empty");
  }
  let obj;
  try {
    obj = JSON.parse(text);
  } catch {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config JSON syntax invalid");
  }
  // 顶层必须是对象；数组、null 与标量都不满足字段合并前置条件
  if (obj === null || typeof obj !== "object" || Array.isArray(obj)) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config top level is not an object");
  }
  return obj;
}

// envLookup：读取 CSKF_<字段名大写> 环境变量；空串与未设置都返回 null，让下层配置继续生效。
function envLookup(fieldName, environ = process.env) {
  const value = environ[`CSKF_${fieldName.toUpperCase()}`];
  return value === undefined || value === "" ? null : value;
}
```
条件：见卡头前提；本段只读 argv、进程环境与 `--config`/`CSKF_CONFIG` 指定的本地文件，不写文件、不联网；配置路径与测试值只使用临时目录或回环默认值。
检测/噪声：读取配置可能产生本机文件读取审计（如 Sysmon 11 FileCreate 仅在新建文件时，读取通常由 EDR/审计记录）；不产生 Worker 请求与网络流量；错误消息只含短码与字段/文件状态，不打印配置正文或 secret。

### 9. 四层配置合并、字段校验与运行配置加载

本段是 `selftest.mjs` 的第 3/7 段：按 D02 第 3.2 节实现「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并，JSON 字段非字符串归 `E_VERIFY`；`validateConfigValues` 对主机、路径前缀、两枚 secret、回源 origin、诱饵正文与日志级别逐项校验，失败归 `E_ARG`；`loadRuntimeConfig` 设置日志阈值、对未知字段与默认配置缺失记 WARN，并输出不含 secret 值的 `config.loaded` 摘要。返回的 `c2_origin` 为 `parseOrigin` 规范化后的 origin 字符串。

```js
// selftest.mjs 第 3/7 段：四层配置合并、字段校验与运行配置加载
// isValidHostname：检查小写域名；与 worker.js 的校验语义一致，拒绝大写、端口、路径与空标签。
function isValidHostname(host) {
  if (typeof host !== "string" || host.length < 1 || host.length > 253) return false;
  if (host !== host.toLowerCase()) return false;
  for (const label of host.split(".")) {
    if (!HOST_LABEL_RE.test(label)) return false;
  }
  return true;
}

// isValidPrefix：检查 URI 前缀以 / 开头、无连续 // 且只含约定字符；返回布尔值。
function isValidPrefix(prefix) {
  if (typeof prefix !== "string" || prefix.length < 1 || prefix.length > 256) return false;
  if (!prefix.startsWith("/") || prefix.includes("//")) return false;
  return PREFIX_RE.test(prefix);
}

// parseOrigin：解析并规范化 C2_ORIGIN；只允许 https 或回环 http，成功返回 origin，失败返回 null。
function parseOrigin(raw) {
  if (typeof raw !== "string" || raw.length < 1 || raw.length > 512) return null;
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return null;
  }
  // 拒绝 userinfo、非根路径、查询串与片段，保持 origin 只含 scheme/host/port
  if (parsed.username !== "" || parsed.password !== "") return null;
  if (parsed.pathname !== "/" || parsed.search !== "" || parsed.hash !== "") return null;
  if (parsed.protocol === "https:") return parsed.origin;
  if (parsed.protocol === "http:" &&
      (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost" ||
       parsed.hostname === "[::1]")) {
    return parsed.origin;
  }
  return null;
}

// mergeField：按「命令行 > CSKF_* > JSON 字段 > 默认值」取字符串字段；非字符串 JSON 字段抛 E_VERIFY。
function mergeField(fieldName, cliValues, jsonObj, defaultValue, environ = process.env) {
  // 命令行值最高优先，解析阶段已拒绝空串
  if (Object.hasOwn(cliValues, fieldName)) return cliValues[fieldName];
  // 其次是非空环境变量；空值与未设置等价
  const envValue = envLookup(fieldName, environ);
  if (envValue !== null) return envValue;
  // 再次是 JSON 字段；类型必须是字符串，数值/布尔/null/数组都按 E_VERIFY 拒绝
  if (Object.hasOwn(jsonObj, fieldName)) {
    const jsonValue = jsonObj[fieldName];
    if (typeof jsonValue !== "string") {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY",
        `config field ${fieldName} must be a string`);
    }
    return jsonValue;
  }
  // 四层都缺失时使用隔离靶场默认值
  return defaultValue;
}

// validateConfigValues：校验合并后的八个字段并返回规范化配置；任一不合法抛 CheckError(E_ARG)。
function validateConfigValues(values) {
  // 域名类字段必须小写、无端口/路径；front_zone 用于 wrangler 路由，allowed_host 用于 Worker 比较
  if (!isValidHostname(values.front_zone)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "front_zone must be a lowercase hostname");
  }
  if (!isValidHostname(values.allowed_host)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "allowed_host must be a lowercase hostname");
  }
  // 路径前缀不能含查询串、片段、空格、反斜杠或连续斜杠
  if (!isValidPrefix(values.uri_prefix)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "uri_prefix must start with / and contain only URI chars");
  }
  // 两枚 secret 必填且只能含安全字符；校验失败不打印值
  if (typeof values.ua_token !== "string" || !SECRET_RE.test(values.ua_token)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "ua_token must be 16..256 chars of [A-Za-z0-9._~-]");
  }
  if (typeof values.origin_key !== "string" || !SECRET_RE.test(values.origin_key)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "origin_key must be 16..256 chars of [A-Za-z0-9._~-]");
  }
  // 回源 origin 校验并返回规范形式，后续直接交给 Worker env
  const normalizedOrigin = parseOrigin(values.c2_origin);
  if (normalizedOrigin === null) {
    throw new CheckError(EXIT_ARG, "E_ARG", "c2_origin must be https or loopback http origin");
  }
  // 诱饵 HTML 必须有内容且 UTF-8 字节数不超过 64 KiB
  if (typeof values.decoy_html !== "string" || values.decoy_html.length === 0 ||
      UTF8.encode(values.decoy_html).length > MAX_DECOY_BYTES) {
    throw new CheckError(EXIT_ARG, "E_ARG", "decoy_html must be 1..65536 UTF-8 bytes");
  }
  // 日志级别必须严格命中 D02 枚举（不用 in，避免原型链属性误命中）
  if (!Object.hasOwn(LOG_LEVELS, values.log_level)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
  }
  return { ...values, c2_origin: normalizedOrigin };
}

// loadRuntimeConfig：完成 D02 配置加载与合并，返回校验后的 Config 对象；
// 失败分支由 readConfigBytes/parseJsonObject/mergeField/validateConfigValues 抛出，main 统一转退出码。
function loadRuntimeConfig(opts) {
  // 先确定路径并读取文件层；默认配置缺失时返回 null 并跳过 JSON
  const resolved = resolveConfigPath(opts);
  const raw = readConfigBytes(resolved.path, resolved.explicit);
  const jsonLoaded = raw !== null;
  const jsonObj = raw !== null ? parseJsonObject(raw) : {};
  // 逐字段按四层优先级合并；每个 mergeField 都可能因 JSON 类型不符抛 E_VERIFY
  const merged = {
    front_zone: mergeField("front_zone", opts.values, jsonObj, DEFAULT_FRONT_ZONE),
    allowed_host: mergeField("allowed_host", opts.values, jsonObj, DEFAULT_ALLOWED_HOST),
    uri_prefix: mergeField("uri_prefix", opts.values, jsonObj, DEFAULT_URI_PREFIX),
    ua_token: mergeField("ua_token", opts.values, jsonObj, DEFAULT_UA_TOKEN),
    c2_origin: mergeField("c2_origin", opts.values, jsonObj, DEFAULT_C2_ORIGIN),
    origin_key: mergeField("origin_key", opts.values, jsonObj, DEFAULT_ORIGIN_KEY),
    decoy_html: mergeField("decoy_html", opts.values, jsonObj, DEFAULT_DECOY_HTML),
    log_level: mergeField("log_level", opts.values, jsonObj, DEFAULT_LOG_LEVEL),
  };
  // 校验通过后才设置日志阈值，使配置阶段的错误日志按默认 INFO 过滤
  const cfg = validateConfigValues(merged);
  LOG_STATE.threshold = LOG_LEVELS[cfg.log_level];
  LOG_STATE.levelName = cfg.log_level;
  // 未知字段只记字段名，便于发现拼写错误且不打印可能误放的敏感值
  for (const key of Object.keys(jsonObj).sort()) {
    if (!KNOWN_CONFIG_FIELDS.has(key)) {
      emitLog("WARN", "config.unknown_field", EXIT_OK,
        `unknown config field ignored: ${key}`);
    }
  }
  // 默认配置不存在时提示使用默认值与环境变量，不视为错误
  if (!jsonLoaded) {
    emitLog("WARN", "config.default_missing", EXIT_OK,
      "default config missing; defaults and environment used");
  }
  // 摘要只打印非敏感字段与 secret 是否设置，不打印 secret 值或配置原文
  emitLog("INFO", "config.loaded", EXIT_OK,
    `config loaded: front_zone=${cfg.front_zone} allowed_host=${cfg.allowed_host} ` +
    `prefix=${cfg.uri_prefix} c2_origin=${cfg.c2_origin} log_level=${cfg.log_level} ` +
    `json_loaded=${jsonLoaded} ua_token_set=${cfg.ua_token.length > 0} ` +
    `origin_key_set=${cfg.origin_key.length > 0}`);
  return cfg;
}
```
条件：见卡头前提；配置只从本地文件、进程环境变量与 argv 读取，不写回配置；`ua_token`/`origin_key` 为空串时合并结果为空，校验必失败并退出 1，因此本地运行前先在当前会话注入测试值。
检测/噪声：本段只读环境与内存对象并写 `stderr` JSON Lines；`config.unknown_field` 只含字段名，`config.loaded` 不含 secret 值与配置原文；不产生网络流量、监听端口或文件修改。

### 10. 回环测试源站、测试绑定与断言辅助

本段是 `selftest.mjs` 的第 4/7 段：`startOriginServer` 在 `127.0.0.1` 随机端口启动仅本机可访问的 HTTP 测试源站，记录每次请求的方法、URL、请求头与正文，并按路径后缀提供正常 200 JSON、`/__500` 固定 500 与 `/__drop` 直接销毁连接三种行为；`buildTestEnv` 把配置映射为 Worker `env` 并用回环源站地址覆盖 `C2_ORIGIN`，其他辅助函数统一构造 `Request`、断言诱饵响应与清空命中记录。

```js
// selftest.mjs 第 4/7 段：回环测试源站、测试 env 与断言辅助
// check：自检断言，失败抛 CheckError(E_VERIFY)，不依赖可被运行参数移除的 assert。
function check(condition, detail) {
  if (!condition) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `self-check assertion failed: ${detail}`);
  }
}

// startOriginServer：在 127.0.0.1 随机端口启动回环源站；返回 {server, state, origin, close}。
// state.hits 记录每次到达源站的请求，供断言“拒绝请求没有回源”与“请求头白名单生效”。
function startOriginServer() {
  const state = { hits: [] };
  const server = http.createServer((req, res) => {
    // 收集请求体并设 2 MiB 自检上限，防止异常场景把测试进程撑爆
    const chunks = [];
    let total = 0;
    req.on("data", (chunk) => {
      total += chunk.length;
      if (total > 2 * 1024 * 1024) {
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => {
      const body = Buffer.concat(chunks).toString("utf8");
      // 深度复制请求头到命中记录；Node 已把请求头名转小写
      state.hits.push({
        method: req.method,
        url: req.url,
        headers: { ...req.headers },
        body,
      });
      // 用回环基址解析路径，避免依赖固定 URI_PREFIX
      const pathname = new URL(req.url, "http://127.0.0.1").pathname;
      // /__drop：直接销毁连接，不写任何响应，用于触发 Worker 的回源异常分支
      if (pathname.endsWith("/__drop")) {
        req.socket.destroy();
        return;
      }
      // /__500：返回固定 500，用于验证上游 HTTP 错误作为响应被透传
      if (pathname.endsWith("/__500")) {
        res.writeHead(500, { "content-type": "text/plain; charset=utf-8" });
        res.end("origin error");
        return;
      }
      // 默认 200：把方法、URL、请求头与正文回显为 JSON，测试端据此断言转发内容
      res.writeHead(200, { "content-type": "application/json; charset=utf-8" });
      res.end(JSON.stringify({ method: req.method, url: req.url, headers: req.headers, body }));
    });
  });
  return new Promise((resolve, reject) => {
    // 监听失败映射为 E_INTERNAL；端口 0 由系统分配，避免与靶场已有端口冲突
    server.once("error", (err) => {
      reject(new CheckError(EXIT_INTERNAL, "E_INTERNAL",
        `loopback origin listen failed: ${err && err.code ? err.code : "UNKNOWN"}`));
    });
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const origin = `http://127.0.0.1:${address.port}`;
      resolve({
        server,
        state,
        origin,
        // close：返回 Promise，等 server.close 回调完成后置零回环监听
        close: () => new Promise((done) => server.close(() => done())),
      });
    });
  });
}

// buildTestEnv：把 selftest 配置映射为 Worker env；C2_ORIGIN 用回环源站地址覆盖。
// 配置里的 c2_origin 已在 loadRuntimeConfig 校验并通过摘要打印，自检不访问该地址。
function buildTestEnv(config, originUrl) {
  return {
    ALLOWED_HOST: config.allowed_host,
    URI_PREFIX: config.uri_prefix,
    UA_TOKEN: config.ua_token,
    C2_ORIGIN: originUrl,
    ORIGIN_KEY: config.origin_key,
    DECOY_HTML: config.decoy_html,
  };
}

// joinPath：把 URI 前缀与子路径拼成单斜杠路径；前缀以 / 结尾时先去掉尾斜杠，兼容 / 与 /api/v1/。
function joinPath(prefix, suffix) {
  const base = prefix.endsWith("/") ? prefix.slice(0, -1) : prefix;
  return `${base}${suffix}`;
}

// makeRequest：构造发往 Worker 的测试 Request；host 默认 ALLOWED_HOST，路径默认前缀下 /echo。
// spec 可覆盖 host/path/method/ua/headers/body；测试 URL 只解析不连接，不产生外部 DNS。
function makeRequest(env, spec = {}) {
  const host = spec.host ?? env.ALLOWED_HOST;
  const reqPath = spec.path ?? joinPath(env.URI_PREFIX, "/echo");
  const headers = new Headers(spec.headers || {});
  if (spec.ua !== undefined) headers.set("user-agent", spec.ua);
  const init = { method: spec.method ?? "GET", headers };
  if (spec.body !== undefined) init.body = spec.body;
  return new Request(`https://${host}${reqPath}`, init);
}

// assertDecoy：断言响应是统一诱饵 404；输入 response、期望 HTML 与断言标签，失败抛 E_VERIFY。
function assertDecoy(response, decoyHtml, label) {
  check(response.status === 404, `${label}: expected 404, got ${response.status}`);
  check(response.headers.get("content-type") === "text/html; charset=utf-8",
    `${label}: content-type must be text/html; charset=utf-8`);
  check(response.headers.get("cache-control") === "no-store",
    `${label}: cache-control must be no-store`);
  const body = await response.text();
  // 正文必须与 DECOY_HTML 完全一致，确保没有追加原因、异常消息或堆栈
  check(body === decoyHtml, `${label}: decoy body mismatch`);
  return body;
}

// resetOrigin：清空回环源站命中记录，供每个场景独立断言回源次数。
function resetOrigin(origin) {
  origin.state.hits.length = 0;
}
```
条件：见卡头前提；回环源站只监听 `127.0.0.1` 随机端口并在 `runSelftest` 结束时关闭；测试 `Request` 使用 `https://<ALLOWED_HOST>/...` 仅作为 Worker 解析输入，Worker 实际只向回环 `C2_ORIGIN` 发请求。
检测/噪声：自检期间本机短暂出现一个仅回环监听的 HTTP 端口与若干回环连接；不访问 Cloudflare、不回源到 `<C2_ORIGIN>` 配置值；测试请求的 UA 与请求头由测试代码生成，不含真实身份。

### 11. 拒绝分支、无效绑定与前缀边界场景

本段是 `selftest.mjs` 的第 5/7 段：构造错误 Host、错误路径、缺少令牌的 UA、非 GET/POST 方法、`OPTIONS`/`DELETE` 等拒绝场景，逐一断言返回同一诱饵 404 且回环源站命中数为 0；再测试绑定缺失（`UA_TOKEN` 为空）时的失败闭锁，以及 `startsWith` 语义下 `URI_PREFIX` 未以 `/` 结尾时兄弟前缀（如 `/api/v1` 与 `/api/v10`）也会被匹配的现象，后者在摘要中以 `prefix_sibling_allowed` 明示，提醒部署时使用 `/api/v1/` 一类前缀。

```js
// selftest.mjs 第 5/7 段：拒绝分支、无效绑定与 startsWith 兄弟前缀场景
// okUa：构造含 UA_TOKEN 的测试 User-Agent；令牌来自运行时的测试配置，不写入源码。
function okUa(config) {
  return `CSKF-Lab-Agent/1.0 (${config.ua_token})`;
}

// scenarioRejections：逐一验证拒绝条件返回同一诱饵 404 且不回源；返回拒绝计数与兄弟前缀结果。
// 所有测试只用回环源站与配置测试值，不访问外部网络。
async function scenarioRejections(config, env, origin) {
  const results = { decoyPages: 0, prefixSiblingAllowed: 0 };
  const validUa = okUa(config);
  // 固定一组拒绝输入：主机、路径、UA 与方法四个维度，外加预检/删除方法
  const cases = [
    {
      label: "wrong host",
      spec: { host: "other.lab.test", path: joinPath(config.uri_prefix, "/echo"), ua: validUa, method: "GET" },
    },
    {
      label: "wrong path",
      spec: { path: "/not-the-prefix/echo", ua: validUa, method: "GET" },
    },
    {
      label: "missing ua token",
      spec: { path: joinPath(config.uri_prefix, "/echo"), ua: "lab-browser/1.0", method: "GET" },
    },
    {
      label: "put method",
      spec: { path: joinPath(config.uri_prefix, "/echo"), ua: validUa, method: "PUT" },
    },
    {
      label: "options preflight",
      spec: { path: joinPath(config.uri_prefix, "/echo"), ua: validUa, method: "OPTIONS" },
    },
    {
      label: "delete method",
      spec: { path: joinPath(config.uri_prefix, "/echo"), ua: validUa, method: "DELETE" },
    },
  ];
  for (const item of cases) {
    // 每个场景独立清空命中记录，避免前一个场景的回源影响断言
    resetOrigin(origin);
    const response = await worker.fetch(makeRequest(env, item.spec), env);
    // 对外响应必须与 DECOY_HTML 完全一致，且不得触发回源
    await assertDecoy(response, env.DECOY_HTML, item.label);
    check(origin.state.hits.length === 0, `${item.label}: origin must not be called`);
    results.decoyPages += 1;
  }

  // 绑定缺失（UA_TOKEN 为空）时 validateEnv 必须失败闭锁：仍回同一诱饵且不回源
  resetOrigin(origin);
  const brokenEnv = { ...env, UA_TOKEN: "" };
  const brokenResponse = await worker.fetch(makeRequest(env, { path: joinPath(config.uri_prefix, "/echo"), ua: validUa }), brokenEnv);
  await assertDecoy(brokenResponse, env.DECOY_HTML, "invalid env missing UA_TOKEN");
  check(origin.state.hits.length === 0, "invalid env: origin must not be called");
  results.decoyPages += 1;

  // startsWith 边界演示：前缀未以 / 结尾时，"前缀 + 0" 也能进入放行分支
  if (!config.uri_prefix.endsWith("/")) {
    resetOrigin(origin);
    const siblingPath = `${config.uri_prefix}0/echo`;
    const siblingResponse = await worker.fetch(
      makeRequest(env, { path: siblingPath, ua: validUa, method: "GET" }), env);
    check(siblingResponse.status === 200,
      `prefix sibling expected 200 from startsWith semantics, got ${siblingResponse.status}`);
    check(origin.state.hits.length === 1, "prefix sibling expected one origin hit");
    results.prefixSiblingAllowed = 1;
  }
  return results;
}
```
条件：见卡头前提；回环源站只监听本机随机端口；所有拒绝场景的 HTTP 方法、路径与主机均为测试值，`other.lab.test` 只用于构造 Worker 输入 URL，不实际解析。
检测/噪声：拒绝场景的每个请求在 Worker 内产生一条 `worker.decoy` 日志但不产生回源；绑定缺失场景产生一条 `worker.config_invalid` 日志；自检进程的断言失败会抛 `E_VERIFY` 并退出 3。

### 12. 放行转发、请求头白名单与回源异常场景

本段是 `selftest.mjs` 的第 6/7 段：`scenarioForwarding` 用合法 GET 与 POST 请求验证回源 URL 保留路径与查询串、方法一致、`POST` 正文完整、`X-Origin-Key` 由 Worker 注入、`Host` 被改写为回源主机，以及 `Cookie`、`Authorization`、`X-Forwarded-For`、自定义头与客户端伪造 `X-Origin-Key` 全部被剥离；`scenarioOriginBehavior` 用 `/__drop` 让源站销毁连接验证异常回退诱饵 404，用 `/__500` 验证上游 5xx 作为正常响应透传。

```js
// selftest.mjs 第 6/7 段：放行转发、请求头白名单与回源异常场景
// scenarioForwarding：验证合法 GET/POST 的回源 URL、方法、查询串、正文与头白名单；返回摘要字段。
async function scenarioForwarding(config, env, origin) {
  const info = { getStatus: 0, postBodyBytes: 0 };
  const validUa = okUa(config);
  // 合法 GET：同时携带允许复制的头、应剥离的 Cookie/Authorization/自定义头与伪造 X-Origin-Key
  resetOrigin(origin);
  const queryPath = joinPath(config.uri_prefix, "/echo?x=1&token=lab-query-value");
  const getResponse = await worker.fetch(makeRequest(env, {
    path: queryPath,
    ua: validUa,
    method: "GET",
    headers: {
      "content-type": "application/json",
      "accept": "application/json",
      "cookie": "session=lab-cookie",
      "authorization": "Bearer lab-browser-token",
      "x-custom": "must-not-forward",
      "x-origin-key": "client-forged-key",
      "x-forwarded-for": "127.0.0.1",
    },
  }), env);
  check(getResponse.status === 200, `valid GET expected 200, got ${getResponse.status}`);
  check(origin.state.hits.length === 1, "valid GET expected exactly one origin hit");
  const hit = origin.state.hits[0];
  // 方法与路径/查询串：Worker 在 C2_ORIGIN 上拼接原 pathname 与原 search，不剥离前缀
  check(hit.method === "GET", "origin method must be GET");
  check(hit.url === queryPath, "origin path and query must be retained");
  // 密钥：只保留 Worker 注入的值，客户端伪造值被白名单丢弃
  check(hit.headers["x-origin-key"] === config.origin_key,
    "origin key header must be injected from env");
  // 剥离项：Cookie、Authorization、自定义头与转发头都不应到达源站
  check(hit.headers["cookie"] === undefined, "cookie must be stripped");
  check(hit.headers["authorization"] === undefined, "authorization must be stripped");
  check(hit.headers["x-custom"] === undefined, "non-whitelisted header must be stripped");
  check(hit.headers["x-forwarded-for"] === undefined, "x-forwarded-for must be stripped");
  // 白名单项：content-type 与 accept 原样复制；Host 由 Fetch 按目标 URL 重写
  check(hit.headers["content-type"] === "application/json", "content-type must be forwarded");
  check(hit.headers["accept"] === "application/json", "accept must be forwarded");
  check(hit.headers["host"] === new URL(env.C2_ORIGIN).host, "host must be rewritten to origin");
  // 响应体来自回环 200 JSON，确认上游响应被原样透传
  const echoed = await getResponse.json();
  check(echoed.url === queryPath, "client should receive origin response body");
  info.getStatus = getResponse.status;

  // 合法 POST：验证请求体按流转发、方法与 content-type 保留
  resetOrigin(origin);
  const postBody = JSON.stringify({ hello: "lab", n: 1 });
  const postResponse = await worker.fetch(makeRequest(env, {
    method: "POST",
    path: joinPath(config.uri_prefix, "/echo"),
    ua: validUa,
    headers: { "content-type": "application/json" },
    body: postBody,
  }), env);
  check(postResponse.status === 200, `valid POST expected 200, got ${postResponse.status}`);
  check(origin.state.hits.length === 1, "valid POST expected one origin hit");
  const postHit = origin.state.hits[0];
  check(postHit.method === "POST", "origin method must be POST");
  check(postHit.body === postBody, "POST body must be forwarded intact");
  check(postHit.headers["content-type"] === "application/json",
    "POST content-type must be forwarded");
  info.postBodyBytes = Buffer.byteLength(postBody, "utf8");
  return info;
}

// scenarioOriginBehavior：验证回源连接中断回诱饵 404、上游 500 作为响应透传；返回摘要字段。
async function scenarioOriginBehavior(config, env, origin) {
  const info = { originErrorDecoy: 0, upstream500Passed: 0 };
  const validUa = okUa(config);
  // /__drop：回环源站销毁连接，Worker 的 fetch 抛错后由 catch 转诱饵 404
  resetOrigin(origin);
  const dropResponse = await worker.fetch(makeRequest(env, {
    method: "POST",
    path: joinPath(config.uri_prefix, "/__drop"),
    ua: validUa,
    headers: { "content-type": "application/json" },
    body: "{}",
  }), env);
  await assertDecoy(dropResponse, env.DECOY_HTML, "origin drop");
  check(origin.state.hits.length === 1, "origin drop request must reach origin once");
  info.originErrorDecoy = 1;

  // /__500：源站返回 500 是已解析响应，不属于异常，应按原状态透传
  resetOrigin(origin);
  const response500 = await worker.fetch(makeRequest(env, {
    path: joinPath(config.uri_prefix, "/__500"),
    ua: validUa,
    method: "GET",
  }), env);
  check(response500.status === 500, `upstream 500 expected 500, got ${response500.status}`);
  check(origin.state.hits.length === 1, "upstream 500 request must reach origin once");
  info.upstream500Passed = 1;
  return info;
}
```
条件：见卡头前提；回源全部指向本机随机回环源站，不访问真实 `<C2_ORIGIN>`；`POST` 流式转发依赖 Node.js 20 的 Fetch 实现对 `duplex: "half"` 的支持；`/__drop` 与 `/__500` 只存在于自检源站。
检测/噪声：合法请求产生 `worker.forward` 日志与一次回环连接；`/__drop` 触发 `worker.origin_error` 并回诱饵；`/__500` 保持 500 状态透传；回环源站的命中记录含 `x-origin-key` 测试值，但只留在进程内存，不写入日志或磁盘。

### 13. 配置自检、自检编排与程序入口

本段是 `selftest.mjs` 的第 7/7 段：`runConfigChecks` 离线验证 JSON 解析拒绝项、四层优先级、字段校验拒绝项与显式配置缺失；`runSelftest` 启动回环源站并按序运行拒绝、放行、回源异常与配置检查，向 `stdout` 输出计数摘要并写 `selftest.ok`；`main` 解析参数、加载配置、把 Worker 的 `console.log` 重定向到 `stderr` 后运行自检，统一把 `CheckError` 与未预期异常映射为 D02 退出码与 `fatal` 日志。

```js
// selftest.mjs 第 7/7 段：配置自检、自检编排与程序入口
// runConfigChecks：验证 JSON 拒绝项、字段类型、四层优先级、字段校验与显式缺失；返回各项计数。
function runConfigChecks() {
  const counts = { jsonRejects: 0, precedence: 0, validationRejects: 0, explicitMissing: 0 };
  // expectError：断言 fn 抛出指定退出码与短码的 CheckError，否则归 E_VERIFY
  const expectError = (fn, code, short) => {
    let caught = null;
    try {
      fn();
    } catch (err) {
      caught = err;
    }
    check(caught instanceof CheckError, `expected ${short} but no CheckError was thrown`);
    check(caught.code === code && caught.short === short,
      `expected ${short}(${code}), got ${caught.short}(${caught.code})`);
  };

  // JSON 解析拒绝：BOM、语法错误、顶层数组、空文件、非法 UTF-8 均归 E_JSON(3)
  expectError(() => parseJsonObject(Buffer.from([0xef, 0xbb, 0xbf, 0x7b, 0x7d])), EXIT_VERIFY, "E_JSON");
  counts.jsonRejects += 1;
  expectError(() => parseJsonObject(Buffer.from("{\"a\":1", "utf8")), EXIT_VERIFY, "E_JSON");
  counts.jsonRejects += 1;
  expectError(() => parseJsonObject(Buffer.from("[1,2]", "utf8")), EXIT_VERIFY, "E_JSON");
  counts.jsonRejects += 1;
  expectError(() => parseJsonObject(Buffer.from("", "utf8")), EXIT_VERIFY, "E_JSON");
  counts.jsonRejects += 1;
  expectError(() => parseJsonObject(Buffer.from([0xff, 0xfe, 0x00])), EXIT_VERIFY, "E_JSON");
  counts.jsonRejects += 1;

  // JSON 字段类型非字符串归 E_VERIFY(3)
  expectError(() => mergeField("allowed_host", {}, { allowed_host: 123 },
    DEFAULT_ALLOWED_HOST, {}), EXIT_VERIFY, "E_VERIFY");
  counts.validationRejects += 1;

  // 四层优先级：命令行 > CSKF_* > JSON 字段 > 默认值
  check(mergeField("allowed_host", { allowed_host: "cli.lab.test" },
    { allowed_host: "json.lab.test" }, "default.lab.test",
    { CSKF_ALLOWED_HOST: "env.lab.test" }) === "cli.lab.test", "cli precedence");
  counts.precedence += 1;
  check(mergeField("allowed_host", {},
    { allowed_host: "json.lab.test" }, "default.lab.test",
    { CSKF_ALLOWED_HOST: "env.lab.test" }) === "env.lab.test", "env precedence");
  counts.precedence += 1;
  check(mergeField("allowed_host", {},
    { allowed_host: "json.lab.test" }, "default.lab.test", {}) === "json.lab.test",
    "json precedence");
  counts.precedence += 1;
  check(mergeField("allowed_host", {}, {}, "default.lab.test", {}) === "default.lab.test",
    "default precedence");
  counts.precedence += 1;

  // 字段校验拒绝：用重复字母构造 20 位测试值，不写任何像真实凭据的字面量
  const base = {
    front_zone: "lab.test",
    allowed_host: "lab.test",
    uri_prefix: "/api/v1",
    ua_token: "t".repeat(20),
    origin_key: "k".repeat(20),
    c2_origin: "https://origin.lab.test",
    decoy_html: "<h1>404</h1>",
    log_level: "INFO",
  };
  const badCases = [
    ["front_zone uppercase", { ...base, front_zone: "Lab.Test" }],
    ["allowed_host with port", { ...base, allowed_host: "lab.test:443" }],
    ["uri_prefix missing slash", { ...base, uri_prefix: "api/v1" }],
    ["uri_prefix double slash", { ...base, uri_prefix: "/api//v1" }],
    ["ua_token too short", { ...base, ua_token: "short" }],
    ["origin_key illegal char", { ...base, origin_key: "bad key with spaces!" }],
    ["http non-loopback origin", { ...base, c2_origin: "http://origin.lab.test" }],
    ["decoy empty", { ...base, decoy_html: "" }],
    ["log level invalid", { ...base, log_level: "TRACE" }],
  ];
  for (const [, values] of badCases) {
    expectError(() => validateConfigValues(values), EXIT_ARG, "E_ARG");
    counts.validationRejects += 1;
  }

  // 显式配置缺失归 E_ARG(1)，默认配置缺失返回 null 以跳过文件层
  const missingPath = path.join(os.tmpdir(), `cskf-missing-${process.pid}-${Date.now()}.json`);
  expectError(() => readConfigBytes(missingPath, true), EXIT_ARG, "E_ARG");
  counts.explicitMissing += 1;
  check(readConfigBytes(missingPath, false) === null, "default missing config should return null");
  return counts;
}

// runSelftest：运行拒绝、放行、回源异常与配置自检，输出摘要和 self-check ok；失败抛 CheckError。
async function runSelftest(config) {
  emitLog("INFO", "selftest.begin", EXIT_OK, "offline worker redirector self-check begin");
  // 只监听 127.0.0.1 随机端口；close 放在 finally 中确保异常路径也不残留监听
  const origin = await startOriginServer();
  try {
    const env = buildTestEnv(config, origin.origin);
    emitLog("INFO", "origin.listen", EXIT_OK, "loopback origin ready", {
      remote_addr: origin.origin.replace(/^http:\/\//, ""),
    });
    // 依次运行场景；任一断言失败抛 E_VERIFY 并由 main 输出 fatal
    const rejections = await scenarioRejections(config, env, origin);
    const forwarding = await scenarioForwarding(config, env, origin);
    const originBehavior = await scenarioOriginBehavior(config, env, origin);
    const checks = runConfigChecks();

    emitLog("INFO", "selftest.ok", EXIT_OK,
      "offline worker self-check passed (loopback only, no Cloudflare)");
    // stdout 只写摘要，最后一行固定为 self-check ok，供校验命令判断
    process.stdout.write(
      `worker check: front_zone=${config.front_zone} allowed_host=${config.allowed_host} ` +
      `prefix=${config.uri_prefix} c2_origin=${config.c2_origin}\n`);
    process.stdout.write(
      `rejections: decoy_404=${rejections.decoyPages} ` +
      `prefix_sibling_allowed=${rejections.prefixSiblingAllowed}\n`);
    process.stdout.write(
      `forwarding: get_status=${forwarding.getStatus} ` +
      `post_body_bytes=${forwarding.postBodyBytes} origin_key_injected=1 cookie_stripped=1\n`);
    process.stdout.write(
      `origin behavior: error_decoy=${originBehavior.originErrorDecoy} ` +
      `upstream_500_passed=${originBehavior.upstream500Passed}\n`);
    process.stdout.write(
      `config checks: json_rejects=${checks.jsonRejects} precedence=${checks.precedence} ` +
      `validation_rejects=${checks.validationRejects} explicit_missing=${checks.explicitMissing}\n`);
    process.stdout.write("self-check ok\n");
  } finally {
    // 关闭回环源站并等待回调完成，避免测试进程残留监听端口
    await origin.close();
  }
}

// main：入口；--help 只打印用法并退出 0；其余加载配置后运行自检，受控错误按 D02 退出码返回。
async function main(argv) {
  // 保存 console.log 原引用，自检期间把 Worker 日志改写到 stderr，保持 stdout 只有摘要
  const savedConsoleLog = console.log;
  try {
    const opts = parseArgs(argv);
    if (opts.help) {
      usage();
      return EXIT_OK;
    }
    const config = loadRuntimeConfig(opts);
    console.log = (...args) => {
      process.stderr.write(`${args.map((arg) => String(arg)).join(" ")}\n`);
    };
    await runSelftest(config);
    return EXIT_OK;
  } catch (err) {
    // 受控错误原样透传 code/short/detail；未预期异常只记类型名归 E_INTERNAL(2)
    const controlled = err instanceof CheckError;
    const code = controlled ? err.code : EXIT_INTERNAL;
    const short = controlled ? err.short : "E_INTERNAL";
    const detail = controlled ? err.detail : `${err && err.name ? err.name : "Error"}`;
    emitLog("ERROR", "fatal", code, "aborted", { err: `${short}: ${detail}` });
    process.stderr.write(`self-check failed [${short}]: ${detail}\n`);
    return code;
  } finally {
    // 恢复 console.log，避免影响同进程中的其他调用者
    console.log = savedConsoleLog;
  }
}

// 顶层入口：用 process.exitCode 而非 process.exit，让 stdout/stderr 完整刷新
const exitCode = await main(process.argv.slice(2));
process.exitCode = exitCode;
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 只运行回环模型，不联网、不写磁盘（读取可选配置与临时缺失路径检查除外）；显式配置缺失或字段非法退出 1，JSON/断言失败退出 3，配置读取权限被拒退出 4，未预期异常兜底退出 2。
检测/噪声：`--help` 与成功自检只产生回环连接、`stderr` JSON Lines 与 `stdout` 摘要；若脚本保存在磁盘并运行，可能出现文件读取审计与短暂回环监听；`fatal` 日志只含短码与简短原因，不含配置原文、请求体或 secret 值；`stdout` 摘要不是系统遥测。

## 预期行为与失败分支

Worker 侧（`worker.js`，Cloudflare 运行时无进程退出码，以响应与边缘日志判断）：

| 情况 | Worker 行为 | 响应与日志 |
| --- | --- | --- |
| Host、路径前缀、UA 令牌、方法四项全满足且为 GET 或 POST | 复制白名单头、剥离 Cookie、附加 `X-Origin-Key`，向 `<C2_ORIGIN><pathname><search>` 回源 | 原样返回上游响应；`worker.forward` 记录方法、pathname、上游状态与耗时 |
| Host 不等于 `ALLOWED_HOST` | `classifyRequest` 返回 `reason=host`，不回源 | 统一诱饵 404（`text/html; charset=utf-8`、`no-store`）；`worker.decoy`；`OriginResponseStatus` 无值 |
| 路径不以 `URI_PREFIX` 开头（或 URL 解析失败） | `reason=path`/`bad_url`，不回源 | 同上；`worker.decoy` |
| `User-Agent` 缺失或不含 `UA_TOKEN`（区分大小写） | `reason=ua`，不回源 | 同上；`worker.decoy` |
| 方法不是 GET/POST（含 HEAD、OPTIONS、PUT、DELETE、PATCH） | `reason=method`，不回源 | 同上；`worker.decoy` |
| 请求路径以 `//` 开头导致目标解析到别的 origin | `buildUpstreamRequest` 抛 `origin_mismatch` | `catch` 回诱饵 404，不泄漏异常；`worker.origin_error` |
| 绑定缺失或非法（secret 为空/格式错、`C2_ORIGIN` 远端明文、`DECOY_HTML` 缺失或超限） | `validateEnv` 返回 `null`，失败闭锁，不回源 | 诱饵 404（尽量沿用合法的 `DECOY_HTML`，否则内置同形页）；`worker.config_invalid`（rc=2） |
| 回源连接失败、被断开、DNS/连接异常、10 秒超时 | `fetch` 抛错，`catch` 转诱饵，不回显 `err`/堆栈 | 诱饵 404；`worker.origin_error`，`err` 只含异常名称 |
| 回源返回 4xx/5xx | 不属于异常，按原状态与响应体透传 | 返回上游状态；`worker.forward`，边缘日志可见 `OriginResponseStatus` |
| 回源返回 3xx | `redirect: "manual"` 不自动跟随，3xx 响应透传客户端 | 保持上游状态；不会自动把 `X-Origin-Key` 带到新地址 |
| 前缀未以 `/` 结尾且请求路径为兄弟前缀（如 `/api/v1` 与 `/api/v10/...`） | `startsWith` 语义下被放行（自检摘要 `prefix_sibling_allowed=1` 明示） | 若其余条件满足则回源；部署时应使用 `/api/v1/` 一类前缀 |
| POST 请求体 | 以 `request.body` 流式转发，`duplex: "half"` 兼容 Node 20；不自动重试 | 上游收到原正文与允许的 `content-type`；`worker.forward` |

`selftest.mjs` 侧（默认 `lab.test` 配置、注入测试 secret 时）：

| 情况 | 自检行为 | 退出码与短码 |
| --- | --- | --- |
| `--help` | 只打印用法，不读配置、不监听端口 | 0，`E_OK` |
| 六个拒绝场景 + 无效绑定 | 逐一断言诱饵 404 与零回源；摘要 `decoy_404=7 prefix_sibling_allowed=1`（默认前缀未以 `/` 结尾） | 0，`E_OK` |
| 合法 GET/POST、头白名单与密钥注入、`/__drop`、`/__500` | 断言查询串与正文保留、Cookie/Authorization/伪造头被剥离、`X-Origin-Key` 正确、异常回诱饵、500 透传；摘要 `get_status=200 post_body_bytes=21 error_decoy=1 upstream_500_passed=1` | 0，`E_OK` |
| 配置自检 | JSON 拒绝 5 项、优先级 4 项、字段校验拒绝 10 项、显式缺失 1 项；摘要 `json_rejects=5 precedence=4 validation_rejects=10 explicit_missing=1` | 0，`E_OK` |
| 未知参数、缺值、格式非法、显式配置不存在/是目录、secret 缺失 | 不启动自检，输出 `fatal` | 1，`E_ARG` |
| 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB | 不启动自检 | 3，`E_JSON` |
| JSON 字段类型不是字符串、任一自检断言失败 | 停止自检并输出 `fatal` | 3，`E_VERIFY` |
| 配置文件存在但读取权限被拒 | 不启动自检 | 4，`E_PERM` |
| 未预期异常、回环源站监听失败 | 输出 `fatal`，不含配置原文 | 2，`E_INTERNAL` |

按默认配置与测试 secret 运行 `node selftest.mjs --selftest` 时，期望 `stdout` 形如（端口、时间、secret 不打印；写卡时只做静态核对，实际以本地运行为准）：

```text
worker check: front_zone=lab.test allowed_host=lab.test prefix=/api/v1 c2_origin=http://127.0.0.1:8443
rejections: decoy_404=7 prefix_sibling_allowed=1
forwarding: get_status=200 post_body_bytes=21 origin_key_injected=1 cookie_stripped=1
origin behavior: error_decoy=1 upstream_500_passed=1
config checks: json_rejects=5 precedence=4 validation_rejects=10 explicit_missing=1
self-check ok
```

`wrangler deploy --dry-run --outdir dist` 期望退出 0 并在当前目录生成 `dist/` 打包产物；占位符未替换、`main` 缺失或配置语法错误时命令非零退出，按 Wrangler 报错修正后重跑，校验完删除 `dist/`。

## 对应检测观测

以下观测点来自 R-C2X-100 需求行、Cloudflare 公开日志/指标口径与库内 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 第 2.5 节；本卡为文档核对，**未在 Cloudflare 账号实测**，字段可用性随套餐、Logpush 数据集与控制台版本变化，规则名与阈值**写卡时回填**。

- **边缘 HTTP 请求日志（Logpush HTTP requests 数据集，Zone 级）**：重点字段 `ClientRequestHost`、`ClientRequestPath`、`ClientRequestMethod`、`UserAgent`、`EdgeResponseStatus`、`OriginResponseStatus`、`RayID`，辅以 `ClientIP`、`EdgeStartTimestamp`、`ClientRequestBytes`、`EdgeResponseBytes`。正常判据：非白名单请求稳定返回 `EdgeResponseStatus=404` 且 `OriginResponseStatus` 为空/0（没有回源）；只有满足 Host、路径前缀、UA 令牌与 GET/POST 的请求才出现 `OriginResponseStatus=200`（或上游 4xx/5xx），且 `EdgeResponseStatus` 与源站状态一致。若某请求 `EdgeResponseStatus=404` 但 `OriginResponseStatus=200/5xx`，说明命中了放行后被改写或回源异常映射策略，应与本卡默认实现不符，需检查配置变更。
- **Workers 指标与日志（Workers Analytics / Workers Logs / Workers Trace Events）**：观测 Worker 脚本名（对应 `wrangler.toml` 的 `name`）、`Outcome`（`ok`/`exception`/`exceededCpu`/`canceled` 等）、`CPUTimeMs`、`WallTimeMs`、请求量、错误率与子请求数；结合 `RayID` 可与 Zone HTTP 日志关联。本卡 Worker 转发请求体流并等待回源，CPU 时间通常较低，但大量并发、大请求体或回源超时（10 秒）会拉高 `WallTimeMs`、子请求等待与错误率；`worker.origin_error` 与控制台日志只在开启 Workers Logs/配好 Logpush 时可见，且高频探测会放大日志量。免费/测试套餐的每日请求数、单次 CPU 时间与子请求配额耗尽时会出现平台限流/错误，需与攻击流量区分。
- **单 IP/单 ASN 高频探测与比例异常**：同一 `ClientIP` 或同一 ASN 在短时间内对 `<URI_PREFIX>` 下的多个路径、多个 `User-Agent`、多种方法（OPTIONS/PUT/HEAD）发起请求，几乎全部得到 404 诱饵，构成扫描/过滤枚举信号；正常业务/监控访问该路径时通常有稳定 UA、方法、周期与来源。按 `ClientIP` 聚合“404 诱饵数 / 源站 200 数”与 `ClientRequestPath` 分布，可发现有人正试错 UA 令牌或路径前缀；同时留意 404 总量突增导致 Worker 请求配额消耗过快、触发 Cloudflare 边缘 429/平台限制（不同套餐错误页不同）。误报：普通站点 404、扫描器对整个域的例行扫描、健康检查、浏览器预检（本卡对 OPTIONS 也回 404）。
- **源站侧关联**：回源只接受带正确 `X-Origin-Key` 的请求并应限制来源为 Cloudflare 回源网段；源站访问日志应记录来源 IP/时间/方法/路径/UA/是否有密钥头（**不要记录密钥值**），用于与边缘日志按时间、路径、状态对齐。没有密钥或密钥错误的请求应在源站被拒（403/404），不应落到 C2 业务；若源站看到来自非 Cloudflare IP 的直连，说明回源地址暴露，应排查 DNS/防火墙。白名单请求在源站出现 200 而边缘为 404，或源站出现大量 404/401，都意味着边缘与回源配置不一致或 `ORIGIN_KEY` 轮换不同步。
- **主机侧与 DNS/出口**：客户端只解析并连接自有前置域 `<FRONT_ZONE>`，不直接解析回源 `<C2_ORIGIN>` 主机；主机侧 DNS 查询、TLS SNI 与 HTTP `Host` 通常同为 `<FRONT_ZONE>`，与“Host/SNI 不一致”的域前置形态不同；若在隔离靶场用 hosts 文件或本地 DNS 指向测试前端，可在 DNS 日志与主机日志中看到固定周期请求。结合 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 与出口代理/Zeek 日志，可把前置域连接与主机进程关联；误报来自正常访问同一 CDN 域的业务流量。
- **ATT&CK 回填**：`T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090/004/>；边缘路由与回源分离的代理形态，本卡不借用第三方域、仅在自有测试域演示过滤与回源）、`T1090.002`（Proxy: External Proxy，<https://attack.mitre.org/techniques/T1090/002/>；Cloudflare Worker 作为外部跳板隐藏真实回源）、`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>；HTTP(S) 承载 C2）。库内 [检测映射](../../C2流量与协议特征/检测映射.md) 的“域前置与重定向”行与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 给出观测层分工；本卡专属 Sigma/Logpush 规则名、查询语句与阈值**写卡时回填**。

## 清理与回滚

- **删除测试 Worker 与路由**：在含替换后 `wrangler.toml` 的临时目录执行 `wrangler delete --name cskf-lab-redirector`（或按提示确认删除），随后在 Cloudflare 控制台的 Workers Routes 页面核对 `<FRONT_ZONE>/<URI_PREFIX>*` 已移除；若配置过自定义域或 DNS 记录一并删除。复验：从隔离靶场执行 `curl -sS -o /dev/null -w '%{http_code}\n' "https://<FRONT_ZONE><URI_PREFIX>/probe"`，预期连接失败、DNS 无记录或不再是 Worker 响应；不要对任何非自有域名执行该命令。
- **删除 secret 与本地凭据**：执行 `wrangler secret delete UA_TOKEN` 与 `wrangler secret delete ORIGIN_KEY`（旧版 Wrangler 无该子命令时在控制台删除绑定，或删除 Worker 本身使其失效），确认控制台 Secrets 列表为空；若同一测试值还用在别处，立即轮换。删除 `.dev.vars`、临时 `cskf.json`、重定向的 `stderr` 日志与任何包含测试 secret 的 shell 历史/备忘；不要把 secret 写入提交记录或卡片。
- **清理本地打包与缓存产物**：删除 `wrangler deploy --dry-run --outdir dist` 生成的 `dist/`、`wrangler`/`wrangler dev` 生成的 `.wrangler/` 与临时日志；本卡未安装 npm 依赖，不应出现 `node_modules/`；若另行复制了 `worker.js`/`selftest.mjs`，连同 `.mjs` 副本一并删除。核对仓库只保留本卡 Markdown。
- **恢复本机测试环境**：回环源站在 `selftest.mjs` 结束时由 `finally` 关闭，异常退出后可用 `ss -lnt`（Linux）或 `Get-NetTCPConnection -State Listen`（Windows）核对无残留随机端口；清除当前会话临时设置的 `CSKF_CONFIG`、`CSKF_FRONT_ZONE`、`CSKF_ALLOWED_HOST`、`CSKF_URI_PREFIX`、`CSKF_C2_ORIGIN`、`CSKF_DECOY_HTML`、`CSKF_UA_TOKEN`、`CSKF_ORIGIN_KEY`、`CSKF_LOG_LEVEL`（Bash `unset`，PowerShell `Remove-Item Env:CSKF_*`）；清空后运行 `node selftest.mjs --selftest` 应因缺少 secret 退出 1（`E_ARG`），可确认测试值未残留。
- **回源与账号侧回滚**：停止按卡搭建的测试回源服务，恢复测试前的防火墙/安全组规则，撤销为测试放行的 Cloudflare 回源网段；删除源站上测试会话、任务与日志副本，轮换源站用于校验 `X-Origin-Key` 的测试密钥；若为测试创建了临时 API Token，在 Cloudflare 控制台撤销并核对账号审计日志中的 Worker/路由/secret 变更；删除导出的 Logpush 日志副本与本地分析文件，确认免费/测试套餐不再产生与测试 Worker 相关的请求计费。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-100 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`重定向器/` 计划路径；本次按限制只写卡文件，未改 README 与交接表）。
- [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)（R-C2X-11 自建边缘反代与回退对照）、[协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）、[server/API契约](../server/API契约.md)（R-C2X-D04）、[Caldera contact_html 接触点](../caldera/HTML接触点.md)（R-C2X-87 D02 自检写法对照）。
- [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)（第 2.5 节域前置与重定向观测）、[C2流量与协议特征/机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[控制通道与远程任务 README](../../README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)（主机侧关联观测）。

### 官方文档、标准与外部核对

| 来源 | 地址 | 核对内容 |
| --- | --- | --- |
| Cloudflare Workers Runtime API：Request | <https://developers.cloudflare.com/workers/runtime-apis/request/> | `Request` 构造、方法、请求头与请求体流语义 |
| Cloudflare Workers Runtime API：Response | <https://developers.cloudflare.com/workers/runtime-apis/response/> | `Response` 状态、响应头与正文构造 |
| Cloudflare Workers Runtime API：Fetch | <https://developers.cloudflare.com/workers/runtime-apis/fetch/> | `fetch(request, init)`、子请求与异常行为 |
| Cloudflare Workers Routing：Routes | <https://developers.cloudflare.com/workers/configuration/routing/routes/> | 路由 pattern 与 `zone_name` 配置口径 |
| Cloudflare Workers Configuration：Secrets | <https://developers.cloudflare.com/workers/configuration/secrets/> | `wrangler secret put` 与 secret 绑定，不入配置文件 |
| Cloudflare Wrangler Commands | <https://developers.cloudflare.com/workers/wrangler/commands/> | `wrangler deploy --dry-run --outdir`、`delete`、`secret` 命令 |
| Cloudflare Wrangler Configuration | <https://developers.cloudflare.com/workers/wrangler/configuration/> | `wrangler.toml` 的 `name`/`main`/`compatibility_date`/`routes`/`[vars]` |
| Cloudflare Workers Observability：Logs | <https://developers.cloudflare.com/workers/observability/logs/> | Workers Logs 与控制台日志采集 |
| Cloudflare Workers Observability：Logpush | <https://developers.cloudflare.com/workers/observability/logs/logpush/> | Workers Trace Events 与 Logpush 启用方式 |
| Cloudflare Workers Observability：Metrics and analytics | <https://developers.cloudflare.com/workers/observability/metrics-and-analytics/> | 请求量、错误率、CPU 时间与 `Outcome` 指标 |
| Cloudflare Workers Platform：Limits | <https://developers.cloudflare.com/workers/platform/limits/> | 免费/付费套餐请求数、CPU 时间、子请求与日志配额 |
| Node.js Downloads | <https://nodejs.org/en/download/> | Node.js 20+ 与内置 `node:http`/`fetch`/Web API 基线 |
| RFC Editor：RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置不接受注释与尾随逗号 |
| RFC Editor：RFC 9110 | <https://www.rfc-editor.org/rfc/rfc9110> | HTTP 语义与 404 等状态码含义 |
| MITRE ATT&CK：T1090.004 Proxy: Domain Fronting | <https://attack.mitre.org/techniques/T1090/004/> | 技术编号与名称，仅作出处标注 |
| MITRE ATT&CK：T1090.002 Proxy: External Proxy | <https://attack.mitre.org/techniques/T1090/002/> | 技术编号与名称，仅作出处标注 |
| MITRE ATT&CK：T1071.001 Application Layer Protocol: Web Protocols | <https://attack.mitre.org/techniques/T1071/001/> | HTTP(S) 承载控制通道的关联技术编号 |

以上官方页面只列作入口与核对依据，页面路径、字段名与命令参数可能随 Cloudflare/Node/Wrangler 版本调整；本卡未联网抓取、未执行 `wrangler deploy`、未在 Cloudflare 账号实测，部署前以目标账号的控制台、Wrangler 帮助输出与套餐文档为准。

### 许可

本文与所附 `worker.js`、`wrangler.toml`、`selftest.mjs` 示例为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Cloudflare Workers/Wrangler、Node.js、MITRE ATT&CK 名称、字段名与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件的使用遵守其原许可。示例中的 `lab.test`、`other.lab.test`、`origin.lab.test`、`127.0.0.1`、`/api/v1`、`X-Origin-Key`、`45871` 等域名、路径、端口与时间戳均为隔离靶场占位或虚构值，不包含真实域名、公网 IP、令牌、凭据、密钥与主机信息。

取得日期：2026-12-23。
