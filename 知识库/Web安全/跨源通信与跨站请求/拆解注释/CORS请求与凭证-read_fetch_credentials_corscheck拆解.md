# 逐段拆解：CORS 请求与凭证（main fetch、credentials mode、CORS check）

本篇对应 [机制与源码拆解](../机制与源码拆解.md) §4.1、§4.2、§4.4 与 §5.1，全部行号指向归档原文 `上游原文/fetch/fetch.bs`（`whatwg/fetch` `a6bf6049…`）。规范为 Bikeshed 源文，行号对应固定提交而非渲染后的网页段落编号。

## 1. 请求模式：先定「跨源脚本能做什么」

`fetch.bs:2060-2095` 定义 `request.mode` 六种取值与默认 `no-cors`（`:2060-2063`）：

| 行号 | 模式 | 规范语义 | 安全含义 |
| --- | --- | --- | --- |
| `:2067-2069` | `same-origin` | 非同源 URL 返回 `network error` | 主动拒绝跨源 |
| `:2071-2075` | `cors` | 将 `response tainting` 置为 `cors`，目标不理解 CORS 协议则 `network error` | 由响应头决定脚本能否读取 |
| `:2077-2080` | `no-cors` | 仅允许 CORS-safelisted 方法与请求头，成功返回 `opaque filtered response` | 请求发出但响应对脚本完全不可见 |
| `:2082-2083` | `navigate` | 仅文档导航使用 | 表单 POST、链接跳转走此类 |
| `:2085-2090` | `websocket` / `webtransport` | 协议专用 | 不属于 HTTP CORS 检查路径 |

注释 `:2093-2094` 明确「即使默认是 `no-cors`，新标准也不应再使用它，因为它相当不安全」。这条注释解释了为何现代 `fetch()` 默认 `mode: "cors"`，而 `<img>`、`<script>` 等遗留资源加载仍走 `no-cors`。

`use-CORS-preflight flag`（`fetch.bs:2097-2104`）默认 unset；当异步 `XMLHttpRequest` 带 body 且注册了 `XMLHttpRequestUpload` 监听，或请求体为 `ReadableStream` 时置位，从而强制触发预检。

## 2. 凭证模式：`omit` / `same-origin` / `include`

`fetch.bs:2106-2131`：

- `omit`（`:2113-2115`）：请求不带凭证，**响应中回传的凭证也忽略**（例如 `Set-Cookie` 不落盘）。
- `same-origin`（`:2117-2119`，默认）：仅同源请求带凭证与处理响应凭证。
- `include`（`:2121-2123`）：总是带凭证并处理响应凭证。
- `:2126-2130`：`mode == navigate` 时 `credentials mode` 被视为 `include`，Fetch 当前不处理其他取值。这是「表单 POST 可能带 Cookie」的规范源头，与 CORS 是否放行无关。

## 3. `main fetch`：从请求分流到过滤响应

`fetch.bs:4906-5105` 的关键步骤：

1. **前置阻断**（`:4918-4928`）：CSP 违规报告、HTTPS 升级、混合内容升级、bad port、CSP 与 Integrity Policy 任一返回 `blocked` → `network error`。**这些检查发生在任何 CORS 处理之前**，说明 CSP 与 CORS 是不同层。
2. **Referrer 与 HSTS**（`:4930-4970`）：确定 referrer、按 HSTS/SVCB 把 `http` 升到 `https`。
3. **并行执行与分流**（`:4972-5062`）：按 `fetchParams` 的 preloaded response candidate、非 HTTP(S) scheme、预检条件、默认分支决定 `response tainting` 与是否 `makeCORSPreflight = true`：
   - `:5032-5050`：`use-CORS-preflight flag` 置位，或 `unsafe-request flag` 且方法/头非安全列表 → `tainting = cors`，`override fetch` 传 `http-fetch` 与 `true`；若结果为 `network error`，`clear cache entries`（`:5046-5047`）。
   - `:5052-5061`：其余情况 → `tainting = cors`，普通 `http-fetch`。
4. **暴露头与过滤响应**（`:5066-5105`）：
   - `tainting == cors` 时读取 `Access-Control-Expose-Headers`（`:5075-5077`）；仅当 `credentials mode != include` 且列表含 `*` 时展开为全部响应头名（`:5079-5083`），否则 `*` 只匹配字面名为 `*` 的头（注释 `:5089-5090`）。
   - 按 `tainting` 生成 `basic` / `cors` / `opaque` filtered response（`:5093-5105`）。`opaque` 响应对脚本隐藏状态码、状态文本与全部头，body 为空。

## 4. `HTTP fetch`：预检、CORS check 与 CORP 的先后

`fetch.bs:5835-5903` 给出了顺序：

1. `:5840-5867`：满足缓存未命中条件时先执行 `CORS-preflight fetch`；失败直接返回 `network error`（`:5859-5860`）。
2. `:5876-5877`：执行 `HTTP-network-or-cache fetch` 得到真实网络响应。
3. `:5879-5886`：若 `tainting == cors` 且 `CORS check` 失败 → `network error`。注释 `:5884-5886` 说明 304/407 与 Service Worker 响应不在此检查，故放在该层。
4. `:5888-5889`：`TAO check` 失败仅置 `timing allow failed flag`，不阻断响应。
5. `:5892-5903`：若 `tainting` 或 `response.type` 为 `opaque`，再执行 `cross-origin resource policy check`，`blocked` 则 `network error`。注释 `:5900-5903` 强调此检查同时覆盖网络与 Service Worker 响应，与 CORS check 的 client/policy container 语境不同。

**审计含义**：`CORS check` 失败发生在**收到服务器真实响应之后**；而 `CORP check` 作用于 `opaque` 读取路径，属于另一条防线（详见 `预检与过滤响应-preflight_safelisted_filtered拆解.md` §5）。

## 5. `CORS check`：逐行判定

`fetch.bs:7272-7305`：

| 行号 | 判定 | 失败后果 |
| --- | --- | --- |
| `:7279-7281` | 取 `Access-Control-Allow-Origin` | — |
| `:7283-7286` | 为 `null`（头缺失）即 failure；注 `Null is not "null"` | 脚本读不到 |
| `:7288-7289` | `credentials mode != include` 且值为 `*` → success | — |
| `:7291-7292` | `byte-serializing a request origin` 与值不等 → failure | 脚本读不到 |
| `:7294-7295` | `credentials mode != include` → success | — |
| `:7297-7301` | `credentials mode == include` 时要求 `Access-Control-Allow-Credentials` 为 `true` | 否则 failure |
| `:7303` | 其余返回 failure | 脚本读不到 |

这里的 `byte-serializing a request origin` 输出形如 `https://example.com`（scheme、host、非默认端口），不含路径与尾斜杠，因此 `fetch.bs:3992-3996` 表中带尾斜杠的 `https://rabbit.invalid/` 会失败。

## 6. `CORS protocol and credentials`：凭证组合与 confused deputy

`fetch.bs:3925-4029` 是非规范性但极具审计价值的说明：

- `:3950-3955`：服务端未必能观察到 `credentials mode`，只有存在凭证时才可见；**`CORS-preflight request never includes credentials`**。
- `:3957-3963`：服务端须决定「是否共享带凭证的响应」与「是否允许需要预检的请求带凭证」；两者同时放开「rather unsafe」，须防范 confused deputy problem。
- `:3971-4023`：6 行合法/非法组合表（见主文档 §4.4）。关键三条：`omit` + `*` + `ACAC: true` 合法（忽略 `ACAC`）；`include` + `*` + `ACAC: true` 非法；`include` + 精确 origin + `True` 非法（字节大小写敏感）。
- `:4025-4029`：`Access-Control-Expose-Headers`、`Access-Control-Allow-Methods`、`Access-Control-Allow-Headers` 仅在 `credentials mode != include` 时可用 `*`。

## 7. `includeCredentials`：真正决定「是否发送 Cookie」的开关

`fetch.bs:6145-6159`：

- `includeCredentials = true` 当且仅当 `credentials mode == include`，或 `credentials mode == same-origin` 且 `response tainting == basic`（`:6146-6156`）。
- 若 `Cross-Origin-Embedder-Policy allows credentials` 返回 false，则强制 `includeCredentials = false`（`:6158-6159`）。

配套 `append a request Cookie header`（`fetch.bs:3499-3533`）：先按 `determining the same-site mode` 得到 `sameSite`（`:3509`），以 `isSecure = (scheme == https)`（`:3511-3512`）、`httpOnlyAllowed = true`（`:3515-3518`，因为由 fetch 调用而非 `document.cookie` getter）调用 `retrieve cookies`（`:3521-3523`），非空则序列化并追加 `Cookie` 头（`:3527-3532`）。

**一行总结**：`CORS check` 管的是「能不能读」，`includeCredentials` + Cookie 检索算法管的是「发不发」，两者在 `HTTP fetch` 中分处 `:5879` 与 `:6145`，互不替代。

## 8. 规范对照表

| 审计直觉 | 规范事实 | 行号 |
| --- | --- | --- |
| 「没返回 ACAO 就不会发请求」 | 错。CORS check 在收到响应后执行，请求已发出并由服务端处理 | `fetch.bs:5876-5886` |
| 「`ACAO: *` 加 `ACAC: true` 可支持带凭证跨域」 | 错。`include` 下 `*` 不可读作通配符 | `fetch.bs:4004-4010,7275-7303` |
| 「导航请求按 `same-origin` 不带 Cookie」 | 错。`mode == navigate` 时 `credentials mode` 视为 `include` | `fetch.bs:2126-2130` |
| 「COEP 只影响子资源加载」 | 不完整。COEP 还可把 `includeCredentials` 强制置 false | `fetch.bs:6158-6159` |
| 「`Vary: Origin` 是 CORS 协议强制要求」 | 不在本段；属缓存正确性建议，OWASP 明确要求随 `Origin` 变动时发送 | `CORS_Security_Cheat_Sheet.md:52-54` |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。
