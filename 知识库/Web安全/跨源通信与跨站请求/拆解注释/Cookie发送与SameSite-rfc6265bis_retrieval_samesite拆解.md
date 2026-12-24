# 逐段拆解：Cookie 发送与 SameSite（RFC 6265bis 与 Fetch 协同）

本篇对应 [机制与源码拆解](../机制与源码拆解.md) §5，行号分别指向 `上游原文/rfc6265bis/draft-ietf-httpbis-rfc6265bis.md`（`httpwg/http-extensions` `b3cbf06c…`）与 `上游原文/fetch/fetch.bs`（`whatwg/fetch` `a6bf6049…`），并对照 OWASP 与 MDN。

## 1. 两道闸门：Fetch 凭证开关 + Cookie 检索

Cookie 是否出现在跨站请求上，需要**同时通过两道闸门**：

1. **Fetch 层**（`fetch.bs:6145-6159`）：`includeCredentials` 为真，当且仅当 `credentials mode == include`，或 `credentials mode == same-origin` 且 `response tainting == basic`；还会被 `Cross-Origin-Embedder-Policy allows credentials` 强制关闭（`:6158-6159`）。
2. **Cookie 存储层**（`rfc6265bis` `:1942-1996`）：按 host/domain-match、path-match、secure-only、http-only、same-site-flag 过滤。

`fetch.bs:3499-3533` 是两层的连接点：`append a request Cookie header` 先调用 `determining the same-site mode`（`:3509`），再以 `isSecure = (scheme == https)`（`:3511-3512`）、`httpOnlyAllowed = true`（`:3515-3518`，因为由 fetch 而非 `document.cookie` getter 调用）调用 `retrieve cookies`（`:3521-3523`），最后序列化追加 `Cookie` 头（`:3529-3532`）。

因此「CORS 拒绝了」≠「Cookie 没发」：CORS check 在 `fetch.bs:5879-5886`，`includeCredentials` 在 `:6145-6159`，两者分属不同阶段。

## 2. SameSite 属性语义

`draft-ietf-httpbis-rfc6265bis.md:803-825`（服务端语义）：

- `Strict`（`:812`）：仅同站请求附带。
- `Lax`（`:813-814`）：同站请求 + 跨站顶层导航。
- `None`（`:815-816`）：同站与跨站都附带。
- 其他/缺省（`:817-820`）：默认 enforcement 等价 `Lax`，若浏览器采用 `Lax-allowing-unsafe` 则等价该模式。
- **创建侧限制**（`:822-825`）：`Lax`/`Strict` Cookie 不能在跨站子资源请求或跨站嵌套导航的响应中设置，但可在任意顶层导航（含跨站）中设置。

MDN `files/en-us/web/http/reference/headers/set-cookie/index.md:131-154` 给出等价的操作性描述：顶层导航意味着地址栏 URL 改变，因此排除 `fetch()`、`<img>`/`<script>` 子资源与 `iframe` 内导航（`:139-141`），包含顶层链接点击、`document.location` 赋值与表单提交（`:143`）；safe 方法排除 `POST`/`PUT`/`DELETE`（`:145`）。`:147` 说明部分浏览器以 `Lax` 为缺省，`:149-150` 说明缺省 Lax 的更宽松版本（2 分钟内新建 Cookie 也随 `POST` 发送）。

## 3. `Strict`/`Lax` 强制与 Lax 的边界

`draft-ietf-httpbis-rfc6265bis.md:1543-1560` 解析属性值为 `None`/`Strict`/`Lax`/`Default`（大小写不敏感）。

`"Strict" and "Lax" enforcement`（`:1562-1589`）：

- `Strict` 不随跨站文档触发的顶层导航发送（`:1564-1565`）。
- `Lax` 为缓解 CSRF 放行跨站顶层导航且使用 safe 方法的请求；若发生 301/302 改变方法，safe 性按**当前重定向跳**的方法判定（`:1569-1575`）。
- `:1577-1589` 明确 `Lax` 只是纵深防御、**不是完整 CSRF 方案**：攻击者可弹窗或触发顶层导航制造同站请求（`:1581-1583`），`<link rel='prerender'>` 等特性可无感知创建同站请求（`:1585-1586`）。

`Lax-allowing-unsafe`（`:1591-1632`）：不是独立 `SameSite` 取值（`:1603`），浏览器可对未显式指定 `SameSite` 的 Cookie 应用，通常限制为 2 分钟内的新 Cookie（`:1606-1610`），在检索算法的 safe 方法条件上放宽（`:1616-1632`）。对应 MDN `:149-150` 的注释。

## 4. `SameSite=None` 与前缀的存储强制

`draft-ietf-httpbis-rfc6265bis.md:1786-1830` 是 `Storage Model` 中的关键校验：

- `:1786-1789`：写 `same-site-flag` 为最后一个 `Strict`/`Lax`/`None` 值，否则 `Default`。
- `:1791-1812`：`flag != None` 时，非 HTTP API 在跨站上下文调用、跨站子资源/嵌套导航响应中设置均被忽略；同站请求（`:1798-1800`）与顶层导航（`:1802-1810`）可设置——注释 `:1808-1810` 强调「顶层导航可创建任意 `SameSite` 值的 Cookie，即使该 Cookie 在导航前已存在时本不会被发送」。
- `:1814-1815`：`SameSite=None` 必须 `secure-only-flag == true`，否则整个 Cookie 被忽略。
- `:1817-1819`：`__Secure-` 前缀必须 `Secure`。
- `:1821-1830`：`__Host-` 前缀必须同时满足 `secure-only-flag`、`host-only-flag` 与 `Path=/`（即无 `Domain`）。

服务端语义见 `:827-895`。MDN `set-cookie/index.md:165-175` 还列出 `__Http-` 与 `__Host-Http-`（要求 `HttpOnly`）等较新的前缀提案，并警告不支持前缀的浏览器会直接接受这些 Cookie（`:174-175`）；与本次归档的 RFC 6265bis 草案相比，这类前缀**不在本归档规范中**，审计时不可当作跨浏览器保证。

## 5. 检索算法：逐条件拆解

`draft-ietf-httpbis-rfc6265bis.md:1942-1996` 对每个候选 Cookie 要求同时满足：

| 条件 | 行号 | 说明 |
| --- | --- | --- |
| host-only 完全相等，或非 host-only 且 domain-match | `:1955-1966` | domain 不得为 public suffix（若浏览器启用该检查） |
| path-match | `:1973` | 见 `:1091-1122` 的路径匹配算法 |
| `secure-only-flag` 为真时请求 URI 为 secure 连接 | `:1975-1982` | 注释 `:1978-1982` 指出 secure 定义由用户代理决定，通常 HTTPS 或 localhost |
| `http-only-flag` 为真时排除 `non-HTTP` 检索 | `:1984-1985` | `document.cookie` 不可见，但 fetch 的 `Cookie` 头可带 |
| `same-site-flag != None` 且 `cross-site` 时排除，除非四项全满足 | `:1987-1995` | HTTP 检索、flag 为 `Lax`/`Default`、safe 方法、目标为 active browsing context 或 top-level traversable |

排序（`:1997-2007`）：长路径优先、同长度按创建时间早优先；注释明确「并非所有用户代理都按此排序，历史上服务器曾错误依赖该顺序」。

## 6. 同站 ≠ 同源，以及审计落点

`draft-ietf-httpbis-rfc6265bis.md:1123-1145` 定义请求是否同站：非 UI 刷新触发，且当前 URL 的 origin 与 client 的 `site for cookies` 同站（或无 client）。`site for cookies` 按文档/Worker 类型分别在 `:1144-1234` 定义。

由此得出三条审计结论：

1. `SameSite=Lax` 只比较**站点**（scheme + registrable domain），不比较端口与子域；`a.example.com` → `b.example.com` 属同站跨源，`Lax` 不会拦截，跨源读取仍需 CORS 判定（`fetch.bs:7275-7303`）。
2. `Domain` 属性扩大 Cookie 到子域（`:1962-1966`），`__Host-` 可把 Cookie 钉在单 host（`:1821-1830`）；OWASP `Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md:438-466` 给出用 Host 前缀识别目标 origin 的做法。
3. `SameSite` 不能替代 CSRF 令牌或来源校验：OWASP `Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md:355-393` 与 `Clickjacking_Defense_Cheat_Sheet.md:99-112` 均把 SameSite 列为纵深防御，并给出其局限。

## 7. 规范对照表

| 审计直觉 | 规范事实 | 行号 |
| --- | --- | --- |
| 「`SameSite=None` 只需显式写出」 | 必须配合 `Secure`，否则存储时被整体忽略 | `draft-ietf-httpbis-rfc6265bis.md:815-816,1814-1815` |
| 「`SameSite=Lax` 禁止所有跨站 POST」 | 仅禁止跨站 POST 附带 Cookie；请求仍可发出，且存在 `Lax-allowing-unsafe` 兼容窗口 | `draft-ietf-httpbis-rfc6265bis.md:1577-1589,1591-1632` |
| 「`HttpOnly` 阻止 Cookie 被发送到跨站」 | 只阻止非 HTTP API 读取，不影响 HTTP 请求的 `Cookie` 头 | `draft-ietf-httpbis-rfc6265bis.md:1984-1985`、`fetch.bs:3515-3518` |
| 「`__Host-` 只是命名约定」 | 规范要求 `Secure` + `host-only` + `Path=/`，缺一即忽略 | `draft-ietf-httpbis-rfc6265bis.md:1821-1830` |
| 「跨站顶层导航可以设置任何 SameSite Cookie」 | 是，但 `SameSite=None` 仍须 `Secure`；跨站子资源/嵌套导航则不能设置 `Lax`/`Strict` | `draft-ietf-httpbis-rfc6265bis.md:822-825,1791-1815` |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。
