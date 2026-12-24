# 逐段拆解：预检、安全列表与过滤响应

本篇对应 [机制与源码拆解](../机制与源码拆解.md) §4.3、§4.5，行号指向 `上游原文/fetch/fetch.bs`（`whatwg/fetch` `a6bf6049…`），并与 `上游原文/OWASP/cheatsheets/CORS_Security_Cheat_Sheet.md`、`上游原文/MDN/files/en-us/web/http/guides/cors/index.md` 对照。

## 1. 安全列表请求头：哪些头不会触发预检

`fetch.bs:1014-1055` 定义 `CORS-safelisted request-header` 判定：

1. `:1018-1019`：值字节长度 > 128 → `false`。
2. `:1022-1034`：按小写头名分支：
   - `accept`：不得含 CORS-unsafe request-header byte（`:1025-1027`）。
   - `accept-language`、`content-language`：仅允许数字、ASCII 字母与 `SP * , - . ; =`（`:1029-1034`）。
3. `:1037-1054`：`content-type` 需先不含 unsafe byte，再解析 MIME type，且 **essence** 必须为 `application/x-www-form-urlencoded`、`multipart/form-data` 或 `text/plain`（`:1048-1050`）。警告 `:1053-1054` 说明刻意不用宽松的 `extract a MIME type`；示例 `:1056-1060` 指出若用宽松解析，某些请求会绕过预检而被朴素服务端解析为 JSON。

**安全含义**：`Content-Type: application/json` 不是安全列表值，因此跨源 POST JSON 会触发预检；而 `text/plain` 表单式 POST 不触发预检，服务端若按表单/JSON 双模解析，就可能成为 CSRF 入口（OWASP `Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md:234-290`）。

## 2. 安全列表响应头与 `Access-Control-Expose-Headers`

`fetch.bs:1165-1179` 定义 `CORS-safelisted response-header name`：`Cache-Control`、`Content-Language`、`Content-Length`、`Content-Type`、`Expires`、`Last-Modified`、`Pragma`，再加上 `Access-Control-Expose-Headers` 列表中非 forbidden 的头名。

主 fetch 在 `fetch.bs:5072-5091` 据此构造 `CORS-exposed header-name list`：

- `credentials mode != include` 且 `Access-Control-Expose-Headers` 含 `*` → 展开为响应头列表中全部唯一头名（`:5079-5083`）。
- 否则取显式列表；此时 `*` 仅匹配字面名为 `*` 的头（`:5086-5090`）。

OWASP `CORS_Security_Cheat_Sheet.md:59` 提醒：像 `X-Total-Count` 这类自定义头默认对跨源脚本不可见，应只在 `Access-Control-Expose-Headers` 中列出确实要交给客户端的头。

## 3. 预检触发条件与路径

`fetch.bs:5840-5867`：当 `makeCORSPreflight == true` 且满足以下任一条件时执行 `CORS-preflight fetch`：

- 无 `method cache entry match`，且（方法不是 `CORS-safelisted method`，或 `use-CORS-preflight flag` 置位）（`:5843-5846`）；
- `CORS-unsafe request-header names` 中至少有一个头名没有 `header-name cache entry match`（`:5848-5850`）。

缓存命中则跳过预检（`:5863-5867`），因此**审计不能只靠「是否看到 OPTIONS」判断跨源请求是否安全**。

`CORS-preflight fetch`（`fetch.bs:7028-7162`）：

| 行号 | 行为 | 审计要点 |
| --- | --- | --- |
| `:7035-7048` | 新建 `OPTIONS` 请求，复制 URL/client/origin/referrer，`mode = cors`、`response tainting = cors` | 预检与真实请求共享 origin |
| `:7050-7051` | 走 `HTTP-network-or-cache fetch`，不经 `HTTP fetch` | 预检自身不会递归触发预检 |
| `:7053-7058` | 追加 `Accept: */*`、`Access-Control-Request-Method` | 服务端只需回答允许的方法 |
| `:7060-7072` | 追加 `Access-Control-Request-Headers`（逗号连接，非 `combine`） | `:7075-7076` 说明 `0x20` 跟在 `0x2C` 后的历史兼容处理 |
| `:7084-7090` | 对**原请求**执行 `CORS check` 且预检响应须为 ok status | `:7089-7090` 解释用原请求是为了正确的 `credentials mode` |
| `:7093-7116` | 核对 `Access-Control-Allow-Methods` | `include` 或列表不含 `*` 时，方法必须逐名列出 |
| `:7118-7121` | CORS non-wildcard request-header name（如 `Authorization`）必须逐名匹配 | `*` 不覆盖 `Authorization` |
| `:7123-7128` | 其余 unsafe 头名逐名匹配，除非 `credentials mode != include` 且 `Access-Control-Allow-Headers` 含 `*` | 凭证请求下 `*` 失效 |
| `:7130-7137` | `Access-Control-Max-Age` 缺失/失败取 5 秒，并受浏览器上限约束 | 策略变更生效延迟的来源 |
| `:7142-7158` | 更新/创建方法与头名缓存条目 | 缓存键关联原请求 origin、URL 与凭证模式 |
| `:7161` | 其他情况返回 `network error` | 预检失败不会发送真实请求 |

**与凭证的关系**：`fetch.bs:3950-3955` 明确预检永不携带凭证；OWASP `CORS_Security_Cheat_Sheet.md:55-57` 记录 Chromium 在预检中发送 TLS 客户端证书、Firefox 有 `network.cors_preflight.allow_client_cert` 开关的实现差异。结论是**预检不得触发鉴权或状态变更**，真实请求必须独立鉴权。

## 4. `no-cors` 与过滤响应

`fetch.bs:2077-2080` 定义 `no-cors` 成功时返回 `opaque filtered response`；`fetch.bs:5066-5105` 按 `response tainting` 选定 `basic` / `cors` / `opaque` 过滤响应。配合 MDN `files/en-us/web/http/guides/cors/index.md`：

- `:19-37` 说明哪些请求使用 CORS（`fetch()`、`XMLHttpRequest`、部分字体/WebGL 资源等）。
- `:38-49` 概览「请求头由浏览器控制、响应头由服务器授权」的协作模型。
- `:50-147` 的 simple requests 与 `:148-260` 的 preflighted requests、`:261-281` 的预检重定向、`:282-376` 的凭证与第三方 Cookie、`:377-489` 的响应/请求头清单，是从发起者视角对照本规范的实践材料。

**关键区分**：`opaque` 隐藏的是响应（脚本读不到），不是请求（浏览器已发出）。OWASP `CORS_Security_Cheat_Sheet.md:11-12` 与 `HTML5_Security_Cheat_Sheet.md:25-29` 据此强调 CORS 不能防 CSRF。

## 5. CORP check：`no-cors` 侧的资源隔离

`fetch.bs:4411-4452` 定义 `cross-origin resource policy check`：读取 embedder policy（`:4419-4421`），先以 `unsafe-none` 做内部检查（避免误报 COEP 违规，`:4423-4429`），再以 report-only 值与正式值检查并排队违规报告（`:4431-4444`）。注释 `:4447-4451` 说明仅 HTML 嵌套导航以 `forNavigation=true` 调用，其他场景是 `opaque` 响应的内部响应。

`cross-origin resource policy internal check`（`fetch.bs:4455-4495` 起）：

- `:4464-4472`：取 `Cross-Origin-Resource-Policy`；无效值（如 `same-site, same-origin` 组合）或多条同名头无法匹配任何合法值，`policy` 被置为 null（`:4474-4475`）。在 `unsafe-none` 下 null 分支直接放行（`:4481-4482` 与 `:4501-4503`），**不是等价拒绝**；在 `credentialless`（响应含凭证或导航）或 `require-corp` 下才转为 `same-origin` 并阻断跨源读取（`:4484-4494`）。
- `:4474-4475`：非 `same-origin`/`same-site`/`cross-origin` 的值置 null。
- `:4477-4495`：策略为 null 时按 embedder policy 推导：`unsafe-none` 放行；`credentialless` 在响应 `request-includes-credentials` 为真或 `forNavigation` 为真时置 `same-origin`；`require-corp` 直接置 `same-origin`。

MDN `cross-origin-resource-policy/index.md` 给出 `same-origin`/`same-site`/`cross-origin` 的使用建议。CORP 与 CORS 的差别见 `fetch.bs:5900-5903` 注释：**CORP 在 `opaque`/`no-cors` 路径上工作且同时覆盖网络与 Service Worker 响应，CORS 只在 `tainting == cors` 的脚本读取路径上工作**。

## 6. 规范对照表

| 常见误解 | 规范事实 | 行号 |
| --- | --- | --- |
| 「预检是服务端鉴权」 | 预检不带凭证、不得有副作用；OWASP 要求鉴权真实请求 | `fetch.bs:3950-3955`、`CORS_Security_Cheat_Sheet.md:55-58` |
| 「`OPTIONS` 被拒绝所以请求没发出」 | 仅对触发预检的请求成立；简单请求无预检直接发出 | `fetch.bs:5840-5867`、`fetch.bs:1014-1055` |
| 「`Access-Control-Allow-Headers: *` 可用于任意请求」 | `include` 下 `*` 不作通配符；`Authorization` 永远需逐名列出 | `fetch.bs:7118-7128`、`fetch.bs:4025-4029` |
| 「`no-cors` 阻止浏览器发请求」 | 只把返回给脚本的响应变成 opaque；请求仍发出 | `fetch.bs:2077-2080`、`fetch.bs:5066-5105` |
| 「CORP 是 CORS 的另一种写法」 | 作用于 opaque 路径，按 embedder policy 推导默认策略 | `fetch.bs:4411-4495`、`fetch.bs:5892-5903` |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。
