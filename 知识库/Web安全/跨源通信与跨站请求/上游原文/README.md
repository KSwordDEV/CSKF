# 跨源通信与跨站请求：上游原文清单

本目录归档专题所依赖的 6 个固定版本上游仓库文件，共 **32 个文件 / 1,121,320 字节**，全部原样保存、未改写、未转换行尾。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源、许可与未运行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/跨源通信与跨站请求.md)。

| 来源 | 固定版本 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| `whatwg/fetch` | `a6bf6049c21a475a4eb11e747021201174f1d683`（分支 `main`，committer 2026-12-21T07:36:04Z） | CC-BY-4.0 / 源码 BSD-3-Clause（`LICENSE`） | `fetch/` | 3 | 465,924 |
| `httpwg/http-extensions` | `b3cbf06cc16c127e1353a303103cccdc1b330432`（分支 `main`，committer 2026-12-22T09:59:53Z） | IETF Trust 文档许可（`LICENSE.md` 指向贡献指引） | `rfc6265bis/` | 2 | 113,602 |
| `w3c/webappsec-fetch-metadata` | `388c204d54306eba416e850358bd8db2fa484a0d`（分支 `main`，committer 2026-09-21T08:24:09Z） | W3C Software and Document License（`LICENSE.md`） | `fetch-metadata/` | 3 | 33,096 |
| `w3c/webappsec-csp` | `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（分支 `main`，committer 2026-12-08T13:17:50Z） | W3C Software and Document License（`LICENSE.md`） | `csp/` | 3 | 226,832 |
| `OWASP/CheatSheetSeries` | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（分支 `main`，committer 2026-12-23T06:12:29Z） | CC-BY-SA-4.0（`LICENSE.md`） | `OWASP/` | 6 | 127,035 |
| `mdn/content` | `bf3ae29c839071db41d54ba917e01b5571a809fc`（分支 `main`，committer 2026-12-22T11:09:00Z） | CC-BY-SA-2.5 等（`LICENSE.md`） | `MDN/` | 15 | 154,831 |
| 合计 | — | — | — | **32** | **1,121,320** |

## 归档文件与角色

### `fetch/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 16,315 | WHATWG 许可（CC-BY-4.0；源码部分 BSD-3-Clause） |
| `README.md` | 4,815 | WHATWG Fetch 规范仓库说明 |
| `fetch.bs` | 444,794 | Fetch Living Standard 源文：request mode、credentials mode、CORS check、CORS-preflight、过滤响应、CORP check、Cookie 头 |

### `rfc6265bis/`（2 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 120 | IETF 文档许可指引（指向 CONTRIBUTING.md） |
| `draft-ietf-httpbis-rfc6265bis.md` | 113,482 | RFC 6265bis 草案源文：Set-Cookie、SameSite、Cookie 前缀、存储与检索算法 |

### `fetch-metadata/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 167 | W3C Software and Document License 说明 |
| `README.md` | 10,128 | Fetch Metadata Request Headers 规范仓库说明 |
| `index.bs` | 22,801 | Fetch Metadata 规范源文：Sec-Fetch-Dest/Mode/Site/User 的设置与重定向语义 |

### `csp/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 167 | W3C Software and Document License 说明 |
| `README.md` | 274 | CSP 规范仓库说明 |
| `index.bs` | 226,391 | CSP Level 3 源文：frame-ancestors、sandbox、form-action 与导航响应检查 |

### `OWASP/`（6 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 18,637 | CC-BY-SA-4.0 许可全文 |
| `cheatsheets/CORS_Security_Cheat_Sheet.md` | 10,225 | CORS 速查表：CORS 不做什么、Origin 白名单、凭证、预检与内网服务 |
| `cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md` | 54,008 | CSRF 防护速查表：令牌、Fetch Metadata、简单请求、客户端 CSRF、SameSite 与 Origin 校验 |
| `cheatsheets/Clickjacking_Defense_Cheat_Sheet.md` | 18,026 | 点击劫持防护速查表：frame-ancestors、X-Frame-Options、SameSite 与 DoubleClickjacking |
| `cheatsheets/HTML5_Security_Cheat_Sheet.md` | 17,359 | HTML5 安全速查表：Web Messaging/postMessage、CORS、SSE、沙箱框 |
| `cheatsheets/Cookie_Theft_Mitigation_Cheat_Sheet.md` | 8,780 | Cookie 窃取缓解速查表：HttpOnly、Secure、SameSite 与前缀 |

### `MDN/`（15 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 23,775 | MDN 内容许可（正文 CC-BY-SA-2.5 等） |
| `files/en-us/web/http/guides/cors/index.md` | 31,908 | MDN CORS 指南：简单请求、预检、凭证与通配符、响应/请求头 |
| `files/en-us/web/http/guides/cors/errors/index.md` | 9,437 | MDN CORS 错误解释与常见原因 |
| `files/en-us/web/api/window/postmessage/index.md` | 12,392 | Window.postMessage 语法、targetOrigin 与 event.origin 校验 |
| `files/en-us/web/api/htmliframeelement/sandbox/index.md` | 1,563 | iframe sandbox 令牌与不透明源 |
| `files/en-us/web/security/attacks/csrf/index.md` | 13,584 | MDN CSRF 说明与防护概述 |
| `files/en-us/web/http/reference/headers/set-cookie/index.md` | 16,268 | Set-Cookie 属性、SameSite 与 Cookie 前缀说明 |
| `files/en-us/web/http/reference/headers/access-control-allow-origin/index.md` | 3,363 | Access-Control-Allow-Origin 语法与通配符/凭证规则 |
| `files/en-us/web/http/reference/headers/origin/index.md` | 4,593 | Origin 请求头语法与 null/跨源场景 |
| `files/en-us/web/http/reference/headers/cross-origin-resource-policy/index.md` | 1,764 | Cross-Origin-Resource-Policy 取值与 no-cors 资源防护 |
| `files/en-us/web/http/reference/headers/cross-origin-opener-policy/index.md` | 12,158 | Cross-Origin-Opener-Policy 与跨源窗口隔离 |
| `files/en-us/web/http/reference/headers/cross-origin-embedder-policy/index.md` | 10,531 | Cross-Origin-Embedder-Policy 与凭证开关 |
| `files/en-us/web/http/reference/headers/sec-fetch-site/index.md` | 3,546 | Sec-Fetch-Site 取值说明 |
| `files/en-us/web/http/reference/headers/sec-fetch-mode/index.md` | 3,143 | Sec-Fetch-Mode 取值说明 |
| `files/en-us/web/http/reference/headers/sec-fetch-dest/index.md` | 6,806 | Sec-Fetch-Dest 取值说明 |

## 取得方式与校验

- 六个仓库均通过 GitHub REST API 读取分支 HEAD 确定固定提交 SHA，再用 `git/trees` 逐级解析路径到 blob SHA，最后以 `git/blobs/<sha>` + `Accept: application/vnd.github.raw` 逐文件下载原始字节。未克隆完整仓库。
- 每个文件解码后本地计算 `git blob SHA-1`（`sha1("blob " + 字节数 + "\0" + bytes)`），与 tree 返回的 blob SHA-1 和字节数一致才写入归档；再对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 32 个文件全部按固定提交逐文件下载并校验；`sha256sum -c SHA256SUMS.txt` 在本目录实测 32/32 OK。
- 版本边界：`fetch/fetch.bs`、`rfc6265bis/draft-ietf-httpbis-rfc6265bis.md`、`fetch-metadata/index.bs`、`csp/index.bs` 均为 Rolling Living Standard / Working Draft / Internet-Draft 的固定提交源文，非已发布快照；OWASP 与 MDN 文档为对应提交日期的正文。
- `whatwg/html` HEAD `dfb63a41172a0a91253f9165cf6db69cd6a396ca` 的 `source` 单文件为 8,184,422 字节，超过仓库 5 MB 单文件上限，未按原文归档；HTML 中 `postMessage`、site for cookies、sandbox browsing context flag 与 origin 序列化算法在正文中以在线规范锚点引用，并在来源说明中单独列明。
- 阅读方式：本目录的 `.bs`（Bikeshed 规范源码）为 UTF-8 纯文本，已由 `工具/kb.py` 的 `TEXT_FORMATS` 纳入 `kb.py show` 与 `Library` 阅读/检索（例如 `python 工具/kb.py show 知识库/Web安全/跨源通信与跨站请求/上游原文/fetch/fetch.bs --lines 20`），不需要克隆上游仓库或运行 Bikeshed。

<!-- kb-navigation:start -->

- [MDN/](MDN/)
- [OWASP/](OWASP/)
- [csp/](csp/README.md)
- [fetch/](fetch/README.md)
- [fetch-metadata/](fetch-metadata/README.md)
- [rfc6265bis/](rfc6265bis/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
