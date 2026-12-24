# 逐段拆解：postMessage、嵌入边界与 Fetch Metadata

本篇对应 [机制与源码拆解](../机制与源码拆解.md) §6、§7，覆盖 `上游原文/OWASP/cheatsheets/HTML5_Security_Cheat_Sheet.md`、`上游原文/MDN/files/en-us/web/api/window/postmessage/index.md`、`上游原文/csp/index.bs`、`上游原文/OWASP/cheatsheets/Clickjacking_Defense_Cheat_Sheet.md`、`上游原文/fetch-metadata/index.bs` 与 `上游原文/OWASP/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md`。

## 1. `postMessage`：与 HTTP CORS 完全独立的信任边界

`HTML5_Security_Cheat_Sheet.md:9-23`（Web Messaging）逐条给出：

| 行号 | 要求 | 失败模式 |
| --- | --- | --- |
| `:13` | 发送方第二参数写预期 `targetOrigin`，不用 `*` | 目标窗口重定向后数据发送给未知 origin |
| `:15` | 接收方校验发送者的 `origin` | 任意窗口可发消息 |
| `:20` | `event.origin` 与完整序列化 origin 严格相等（scheme + `://` + host + 非默认端口） | 与裸主机名比较永不匹配 |
| `:21` | 禁止部分匹配 | `indexOf(".owasp.org")` 被 `owasp.org.attacker.com` 命中 |
| `:22` | 拒绝 `event.origin === "null"`；必要时核对 `event.source` | 沙箱框（无 `allow-same-origin`）、`data:`/`file:` 文档可产生 `"null"`；`WindowProxy` 在导航后不变，`event.source` 标识框而非文档，不能单独授权敏感操作 |

MDN `files/en-us/web/api/window/postmessage/index.md:19-48` 给出 `postMessage(message, targetOrigin, transfer)` 语法，`:33-36` 明确要求提供具体 `targetOrigin`；`:52-71` 给出 `event.data`/`event.origin`/`event.source` 语义，`:69` 特别指出 `event.origin` 是**调用 `postMessage` 时**发送窗口的 origin，不保证是该窗口当前或未来的 origin（之后可能已导航）。

`:73-79` 的安全建议补充两点：

- 不需要跨站消息时**根本不要注册 `message` 监听**（`:75`），这是最彻底的防护。
- 即使验证了身份，**仍须校验消息语法**（`:77`）：受信任来源自身若存在漏洞，会借消息通道把 XSS 带进本页。
- 发送方始终指定精确 `targetOrigin`（`:79`），恶意站点可以通过改变窗口 location 截获数据。

规范锚点（未归档）：`whatwg/html` `#posting-messages`、`#ascii-serialisation-of-an-origin`、`#sandboxed-origin-browsing-context-flag`。**`postMessage` 不经过 Fetch，不读 `Access-Control-Allow-Origin`，也不受 Cookie `SameSite` 影响。**

## 2. 嵌入页面：方向相反的两组策略

### 2.1 被嵌页侧（`frame-ancestors` / `X-Frame-Options`）

`csp/index.bs:3644-3665`：`frame-ancestors` 限制哪些 URL 可通过 `<frame>`、`<iframe>`、`<object>`、`<embed>` 嵌入该资源，用于避免 UI Redressing（点击劫持）。语法为 `ancestor-source-list`（`:3651-3659`），`:3661-3662` 规定通过 `<meta>` 声明时**必须忽略**，`:3664-3665` 说明不回退到 `default-src`。检查发生在导航响应阶段 `should block navigation response`（`csp/index.bs:1353-1425`；注释 `:1369`、`:1398` 点名 `frame-ancestors`）。

`Clickjacking_Defense_Cheat_Sheet.md:17-52` 给出 CSP `frame-ancestors` 示例与局限；`:53-98` 描述旧机制 `X-Frame-Options`，仅 `DENY` 与 `SAMEORIGIN` 有效，其他值被浏览器忽略；`:82-98` 列出常见实现错误与局限；`:99-112` 讨论 SameSite 在点击劫持中的局限；`:113-125` 覆盖 DoubleClickjacking；`:126-155` 为遗留 frame breaking 脚本（不作为推荐方案）。

`HTML5_Security_Cheat_Sheet.md:124` 与 `Clickjacking_Defense_Cheat_Sheet.md:82-98` 一致：不推荐 `framebusting` 脚本，优先 `frame-ancestors` / `X-Frame-Options`。

### 2.2 嵌入者侧（`frame-src` / `child-src` / `sandbox`）

- `csp/index.bs:2503-2571` 定义 `frame-src`，`:2079-2159` 定义 `child-src`。这是**本页允许加载什么框架**，与 `frame-ancestors`（**谁能嵌入本页**）方向相反。
- `csp/index.bs:3554-3572` 定义 `sandbox` 指令：像给 `<iframe sandbox>` 一样施加 HTML sandbox 策略；`:3570-3572` 规定该指令在 `Content-Security-Policy-Report-Only` 与 `<meta>` 中完全忽略。`csp/index.bs:1198-1199` 说明 sandbox 指令用于填充 CSP-derived sandboxing flags。
- `HTML5_Security_Cheat_Sheet.md:111-124` 说明沙箱框把标记视为唯一源，并把 `X-Frame-Options: DENY`/`SAMEORIGIN` 与 CSP `frame-ancestors` 列为防点击劫持手段。
- MDN `files/en-us/web/api/htmliframeelement/sandbox/index.md` 给出 `sandbox` 属性令牌与不透明源行为。

### 2.3 资源与窗口隔离（CORP / COOP / COEP）

`fetch.bs:4411-4495` 的 CORP check 决定 `no-cors` 资源与嵌套导航是否被阻断（见 `预检与过滤响应-preflight_safelisted_filtered拆解.md` §5）；MDN `cross-origin-resource-policy/index.md`、`cross-origin-opener-policy/index.md`、`cross-origin-embedder-policy/index.md` 分别给出三个头的部署语义。OWASP `CORS_Security_Cheat_Sheet.md:61-67` 特别指出：公网页面可诱导用户浏览器向 `localhost`/内网服务发请求；若内网服务返回 `Access-Control-Allow-Origin: *`，攻击者无需凭证即可读响应，所以内网服务必须鉴权且不发宽松 CORS 头。

## 3. Fetch Metadata：服务端上下文信号

`fetch-metadata/index.bs:53-78` 说明动机：浏览器总能带用户环境凭证（Cookie、内网位置）发起请求，简单 CSRF 与跨站搜索/时序攻击难以仅靠 CORS 解决，因此由浏览器附加请求上下文头，让服务端或反向代理在请求到达业务逻辑前 `a priori` 拒绝。

四个头与关键行号：

| 头 | 规范段 | 取值 / 语义 |
| --- | --- | --- |
| `Sec-Fetch-Dest` | `:108-160` | 请求 destination（如 `document`、`iframe`、`image`、`empty`） |
| `Sec-Fetch-Mode` | `:163-191` | `cors`、`navigate`、`no-cors`、`same-origin` 等 |
| `Sec-Fetch-Site` | `:194-238` | `cross-site`、`same-origin`、`same-site`、`none`；`:209-236` 为设置算法 |
| `Sec-Fetch-User` | `:241-273` | 用户激活导航时为 `?1` |

`:80-100` 给出两个示例：`<picture>` 产生 `Sec-Fetch-Dest: image` / `Sec-Fetch-Mode: no-cors` / `Sec-Fetch-Site: cross-site`；同源点击导航产生 `Sec-Fetch-Dest: document` / `Sec-Fetch-Mode: navigate` / `Sec-Fetch-Site: same-origin` / `Sec-Fetch-User: ?1`。

**重定向链**（规范算法 `:225-233`，文档示例 `:310-327`）：`set-site` 遍历 `url list`，将每个 URL 与**请求发起者 origin（`request.origin`）**比较：任一 URL 与该 origin 跨站即 `cross-site`，全链同站才 `same-site`，全链同源才 `same-origin`。例如 `https://evil.test` 发起到 `https://victim.test/redirect` 再跳到 `https://victim.test/action`，即使后两个 URL 彼此同源，因与发起页 origin 不同仍为 `cross-site`；`https://example.com` 经 `https://example.net` 回跳 `https://example.com` 也保持 `cross-site`（`:321-327`）。

OWASP `Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md:118-233` 给出部署约束：

- `:120-127`：`Sec-Fetch-Site` 为主信号，其余三个头用于细化。
- `:122`：**强制要求标准 Origin 校验作为回退**（旧浏览器不发送 `Sec-Fetch-*`）；`:129` 要求对未知/未来取值保持前向兼容（忽略而非拒绝）。
- `:135-139`：现代浏览器覆盖率与回退策略。
- `:141-233`：服务端高层策略、需求、顾虑与灰度上线建议。

## 4. CSRF 防线的分层核对

`Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md` 中可直接映射到审计的段落：

| 章节 | 行号 | 要点 |
| --- | --- | --- |
| Synchronizer Token | `:40-70` | 会话绑定令牌；`:56-70` 讨论令牌传输方式 |
| Signed Double-Submit Cookie（推荐） | `:71-100` | HMAC 令牌生成与校验（`:81-100`） |
| Naive Double-Submit Cookie（不推荐） | `:101-117` | 无签名易被子域/同源漏洞绕过 |
| Fetch Metadata | `:118-233` | 轻量边缘拦截，**必须**有 Origin 回退 |
| Disallowing simple requests | `:234-290` | 自定义头/非简单 `Content-Type` 迫使预检；`:271-290` 与 CORS 白名单配合 |
| Client-side CSRF | `:291-354` | 攻击者操纵客户端请求参数，可信页代发；`:347-354` 缓解 |
| SameSite | `:355-393` | 纵深防御；`:372-393` 局限与何时可能足够 |
| Origin / Referer 与 Host 前缀 | `:394-466` | `:405-416` 来源识别、`:417-437` 目标 origin 识别、`:438-466` 用 Host 前缀识别 origin |

MDN `files/en-us/web/security/attacks/csrf/index.md` 提供面向开发者的 CSRF 概览，作为上述规范与 OWASP 条目的背景对照。

## 5. 规范对照表

| 审计直觉 | 规范/速查表事实 | 行号 |
| --- | --- | --- |
| 「`postMessage` 和 CORS 一样由响应头控制」 | 完全独立；JS 双向校验 `targetOrigin` 与 `event.origin` | `HTML5_Security_Cheat_Sheet.md:9-23`、`MDN postMessage:73-79` |
| 「`event.source` 是帧里的文档，可用来授权」 | `WindowProxy` 在导航后不变，标识框而非文档 | `HTML5_Security_Cheat_Sheet.md:22` |
| 「`frame-src` 与 `frame-ancestors` 作用相同」 | 方向相反：前者限制本页加载的框架，后者限制谁能嵌入本页 | `csp/index.bs:2503-2571`、`csp/index.bs:3644-3665` |
| 「`frame-ancestors` 可写在 `<meta>` 里」 | 必须忽略；`sandbox` 在 `<meta>` 与 Report-Only 中也忽略 | `csp/index.bs:3661-3662`、`csp/index.bs:3570-3572` |
| 「只看 `Sec-Fetch-Site` 就能防 CSRF」 | 缺标准 Origin 回退时不完整；还需处理重定向链与前向兼容 | `Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md:122,129`、`fetch-metadata/index.bs:310-327` |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。
