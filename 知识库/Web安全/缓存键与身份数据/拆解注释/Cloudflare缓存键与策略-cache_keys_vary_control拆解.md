# 逐段拆解：Cloudflare 缓存键、Vary 与策略开关

本文逐段拆解 [上游原文](../上游原文/README.md) 中 `cloudflare/cloudflare-docs@1a32f045` 的 12 个文件。行号对应固定提交原文，均为厂商公开文档正文；本文不连接 Cloudflare 服务、不发送真实请求，文中「审计建议」为本库补写。

## 1. 默认缓存键：完整 URL + Origin + 方法覆盖与转发头

`cloudflare/src/content/docs/cache/how-to/cache-keys.mdx:19-29` 定义缓存键与缓存键模板，并列出默认缓存键：

1. 完整 URL：`scheme`、`host`、带查询串的 URI（`:23-26`）；
2. 客户端发送的 `Origin` 头（为支持 CORS，`:27`）；
3. `x-http-method-override`、`x-http-method`、`x-method-override`（`:28`）；
4. `x-forwarded-host`、`x-host`、`x-forwarded-scheme`（除非为 http 或 https）、`x-original-url`、`x-rewrite-url`、`forwarded`（`:29`）。

**审计含义**：默认键已含身份相关与代理相关头，但**不含 `Authorization` 与 `Cookie`**。如果应用依据 `Cookie` 或 `Authorization` 改变响应，且响应未禁止共享缓存，则默认键不足以隔离身份。

`:59-67` 补充 `$scheme` 变量的语义分裂：默认缓存键中 `$scheme` 指**回源协议**（Cloudflare 连接源站使用的协议），自定义缓存键中指**访客协议**；Flexible SSL 下访客 HTTPS 与源站 HTTP 在默认键中相同，SSL 设置切换会触发整站缓存失效。

`:75-77` 说明 `Cache Level: Ignore Query String` 会去掉查询串；`:184-188` 说明 Rules simulator 可查看实际生效的缓存键属性，Prefetch 与自定义缓存键不兼容（Prefetch 始终使用默认键，导致键不匹配）。

## 2. 自定义缓存键模板的五类字段

`cache-keys.mdx:79-168` 逐项列出模板字段：

- **Query String**（`:83-95`）：`include` 指定参数时把参数**值**写入键（`:89`）；`include: "*"` 包含全部（默认），`exclude: "*"` 忽略全部，或 `exclude` 少数保留其余；自定义配置最多 100 个查询参数（`cache-rules/settings.mdx:201`）。
- **Headers**（`:99-137`）：受限头 `accept`、`accept-charset`、`accept-encoding`、`accept-datetime`、`accept-language`、`referer`、`user-agent` 只能按 1～10 个指定值纳入（`:103-111`）；`:113-115` 警告**大小写敏感的子串匹配**，`text/plain` 可误匹配 `text/plaintext`，但不匹配 `Text/Plain`；`:117` 支持仅「检查存在性」而不纳入值；`:119` 说明 `Origin` 默认始终入键、仅可显式排除；`:121-137` 列出禁止纳入的类别（缓存/代理控制头如 `cache-control`/`range`/`if-none-match`、`cookie`、`host`、`cf-*` 前缀头与已在模板中出现的头）。
- **Host**（`:139-144`）：`Use original host` 用发往源站的 `Host`；`Resolved host` 用解析源站 IP 时所用的 `Host`，可能与 Origin Rule 改写后的实际 `Host` 不同。
- **Cookie**（`:146-152`）：可按 Cookie 值或仅按存在性纳入；`__cf` 前缀的 Cloudflare 自有 Cookie 不可纳入。
- **User**（`:154-163`）：如按设备类型、国家、语言入键。

`cache-rules/settings.mdx:197-225` 补充：键无显式长度上限，但请求总大小受限；把 Cookie 等大值纳入键会增加每请求延迟（`:201`）；可开关 Cache deception armor、Cache by device type、Sort query string（`:205`）；`:225` 再次强调启用 URL 归一化时建议同时启用 Normalize URLs to origin，使缓存键 URL 与回源 URL 一致，以防投毒。

## 3. Vary 与缓存键：`Vary: *` 与三种动作

`cloudflare/src/content/docs/cache/concepts/vary.mdx:11-21`：默认缓存键由 URL 与少量固定头组成，Cache Rules 可提前加入请求属性；源站返回的 `Vary` 决定哪些头在收到响应后参与键；**`Vary: *` 总是绕过缓存**；Workers 子请求可用 `cf.vary`。

`:29-55` 给出与 RFC 9111 一致的基线：响应含 `Vary` 时列出的请求头成为该响应的缓存键一部分；Cache Rule 本身不会让所有响应按 Vary 分化，源站响应必须含 `Vary` 头；Cloudflare 再按配置动作处理每个列出的头；若响应含被配置为 `bypass` 的头名则不存储该响应。

`:61-65` 的三种动作：

| 动作 | 语义 | 文档建议场景 |
| --- | --- | --- |
| `normalize` | 归一化头值后选缓存版本；部分头还会把归一化值转发源站 | `Accept`、`Accept-Language`、`Accept-Encoding` |
| `passthrough` | 用原始头值选版本，字节不同即不同版本 | 精确字节差异必须影响响应时 |
| `bypass` | 源站响应 Vary 列出该头时不缓存 | 值过多、按用户变化或不应缓存的头 |

`:69-89` 举例：`Accept-Language: en, fr` 与 `en,fr` 在 `normalize` 下可共用版本，`fr, en;q=0.8` 产生另一版本；`passthrough` 下语义等价但字节不同的两个值会选不同版本。`:103-113` 说明归一化可能有损（重排、丢 q 值、小写、白名单过滤），且启用 Respect Strong ETags 时可能把归一化后的 `Accept*` 转发源站以保持一致。`:131-134` 说明请求头重写发生在收到源站响应之前、基于 Cache Rule 配置；缓存选择与绕过仍取决于响应 `Vary`。

`:167-171` 补充 Cloudflare 默认按启用的压缩算法覆盖 `Accept-Encoding`（启用 Brotli 时转发 `gzip, br`，否则 `gzip`），HTTPS 下未缓存的 GET Range 请求是例外；启用 Respect Strong ETags 可关闭该覆盖。

## 4. 默认可缓存性与 Origin Cache Control 开关

`cloudflare/src/content/docs/cache/concepts/default-cache-behavior.mdx:15-33`：除非 Edge Cache TTL 规则覆盖，Cloudflare 按源站缓存头顺序处理——`Cache-Control` 为 `private`/`no-store`/`no-cache`/`max-age=0` 或响应存在 `Set-Cookie` 时**不缓存**（`:17-19`）；`public` 且 `max-age > 0` 时缓存（`:21-22`）；无 `Cache-Control` 时仍按状态码缓存（`:26`）。`:47-49` 明确 Cloudflare 默认只按**文件扩展名**而非 MIME 类型判断静态资源，默认不缓存 HTML 或 JSON。

`cloudflare/src/content/docs/cache/concepts/cache-control.mdx:16,131-135`：Origin Cache Control 在 Free/Pro/Business 默认启用且不可关闭，Enterprise 可选。启用时严格遵循源站 `Cache-Control`；关闭时行为差异见 `:147-159` 表格：

| 指令 | Origin Cache Control 关闭 | 开启 |
| --- | --- | --- |
| `s-maxage=0` / `max-age=0` / `no-cache` | 不缓存 | 缓存并始终重验证（`no-cache` 不提供陈旧内容） |
| `no-cache=<headers>` | 不缓存 | 列出的头不存在时缓存；存在时始终重验证 |
| `Private=<headers>` | 不缓存 | 仅不缓存列出的头值 |
| `must-revalidate` / `proxy-revalidate` | 忽略，提供陈旧内容 | 不提供陈旧内容，须重验证 |
| `no-store` | 不缓存 | 不缓存 |

**身份关键条款** `cache-control.mdx:176-185`：

- 存在 `Authorization` 头时，**Origin Cache Control 关闭 → 内容可能被缓存**；**开启 → 仅当同时存在 `must-revalidate`、`public` 或 `s-maxage` 才缓存**。

对照 RFC 9111 `rfc9111.xml:472-487`：规范对共享缓存的基线是「带 Authorization 的请求默认不得存储，仅三类指令放开」，与 Cloudflare 开启 Origin Cache Control 的行为一致；关闭开关时「可能被缓存」则弱于 RFC 基线。这类差异不能靠阅读 RFC 推断，必须核对 CDN 实际生效开关。

`cache-control.mdx:99` 还规定 `stale-if-error` 仅由源站 `5xx`（500/502/503/504）触发，404 不视为此类错误而是直接替换陈旧内容；`:102` 说明 Always Online 启用时忽略 `stale-if-error`。

## 5. 响应状态与缓存证据

`cloudflare/src/content/docs/cache/how-to/configure-cache-status-code.mdx:13-15`：按源站响应状态码设置 TTL 会覆盖默认静态文件缓存行为与源站缓存指令；`:80-88` 给出 `status_code`（100–999 精确匹配）、`status_code_range`（`from`/`to`）、`value`（秒数、`no-store` = -1、`no-cache` = 0）与 Worker `cacheTtlByStatus` 示例 `{ "200-299": 86400, 404: 1, "500-599": 0 }`；`:90-101` 说明 304 未显式设 TTL 时自动沿用 200 的 TTL。

`cloudflare/src/content/docs/cache/concepts/cache-responses.mdx:13-18,23-57`：`CF-Cache-Status` 区分 `HIT`/`MISS`/`NONE`/`UNKNOWN`/`EXPIRED`/`STALE`/`BYPASS`，`Age` 在 `HIT`/`STALE`/`UPDATING` 上设置；若源站给不可缓存响应设 `Age`，Cloudflare 原样透传，因此 `DYNAMIC`/`BYPASS` 响应也可能带 `Age`。这提示审计时不能仅凭 `Age` 判断共享缓存命中，需结合 `CF-Cache-Status`。

`cloudflare/src/content/docs/cache/concepts/revalidation.mdx:22-30`：重新验证发送 `If-None-Match`（带缓存的 `ETag`）与 `If-Modified-Since`（带 `Last-Modified`）；源站匹配 `If-None-Match` 应回 `304`，内容变化必须改变 `ETag`；`:30` 指出若 200 响应重复旧 `ETag`，所有缓存会认为新旧内容可互换，导致陈旧内容在多层缓存中持续存在。

## 6. 投毒与缓存欺骗防护

`cloudflare/src/content/docs/cache/cache-security/avoid-web-poisoning.mdx:14-18`：投毒是用一个 HTTP 请求诱使源站产出与干净请求**共享缓存键**的有害资源，随后被分发给其他用户。核心规则在 `:34-41`：

- 不要依赖**未进入缓存键**的 HTTP 头值（例如反射到响应体造成 XSS）；
- Cloudflare 会缓存 GET 请求体，但 GET 请求体**不在缓存键中**，因此 GET body 应视为不可信、不得改变响应内容；
- `:25-30` 建议只缓存真正静态的文件。

`cloudflare/src/content/docs/cache/cache-security/cache-deception-armor.mdx:13-29`：欺骗是让认证用户访问「看似静态资源、实则动态个性化」的 URL，例如 `/newsfeed` 与 `/newsfeed/foo.jpg` 返回同一份用户专属内容，因后缀 `.jpg` 被默认缓存后攻击者直接读取。防护机制（`:21-29`）是在 Cache Rule 中校验 URL 扩展名与返回 `Content-Type` 是否一致，不一致则不缓存；但该机制依赖 Origin Cache Control，源站 `Cache-Control` 或 Edge Cache TTL 规则可能覆盖保护。

## 7. 与 RFC 的一致性对照表

| 检查项 | RFC 基线 | Cloudflare 固定提交文档 | 一致性 |
| --- | --- | --- | --- |
| `Vary: *` | 永不匹配，代理不得生成（`rfc9110.xml:6898-6904`、`rfc9111.xml:600-602`） | 总是绕过缓存（`vary.mdx:16`） | ✅ 方向一致 |
| Vary 头归一化 | 允许语义等价归一化（`rfc9111.xml:574-593`） | `normalize`/`passthrough`/`bypass` 显式可选（`vary.mdx:61-65`） | ⚠️ 由配置决定 |
| 带 `Authorization` 请求 | 共享缓存默认禁存（`rfc9111.xml:472-487`） | Origin Cache Control 开启时一致；关闭时「可能被缓存」（`cache-control.mdx:176-185`） | 🔴 关闭开关时冲突 |
| `Set-Cookie` | 不抑制缓存（`rfc9111.xml:1979-1983`） | 默认行为存在 `Set-Cookie` 不缓存（`default-cache-behavior.mdx:17-19`） | ⚠️ 更保守但不覆盖所有 Cache Rules |
| 错误响应缓存 | 404/405/410/414/501 可启发式缓存（`rfc9110.xml:8387-8391`） | 可按状态码设置 TTL，示例含 `404: 1`（`configure-cache-status-code.mdx:82-88`） | ⚠️ 需显式策略 |
| 归一化与回源一致 | 不强制但等价 URI 不应指向不同资源（`rfc9110.xml:1175-1179`） | 建议 URL 归一化同时 Normalize URLs to origin（`cache-keys.mdx:47`、`settings.mdx:225`） | ⚠️ 需实际核对 |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`httpwg/http-core` 提交 `bde37f634681bd5462568b73aa722af9c9a3ef5e`（IETF Trust 文档许可）、`varnishcache/varnish-cache` `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e` 与 `nginx/nginx` `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（BSD-2-Clause）、`cloudflare/cloudflare-docs` `1a32f045780625361212566fe08c07ca1205bb79`（CC-BY-4.0）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或编译 Varnish/nginx、未配置 Cloudflare、未发送探测请求、未构造载荷或抓包，结论以固定提交为准。
