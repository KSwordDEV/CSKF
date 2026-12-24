# 跨源通信与跨站请求：拆解注释索引

四篇逐段中文拆解，覆盖 Fetch 规范源文、RFC 6265bis 草案、Fetch Metadata 规范、CSP Level 3、OWASP 速查表与 MDN 页面。所有行号均对应 [上游原文](../上游原文/README.md) 的固定提交文件，外部 HTML/URL 规范仅给在线锚点。

| 拆解 | 覆盖文件与行号 | 核心问题 |
| --- | --- | --- |
| [CORS 请求与凭证：main fetch、credentials mode、CORS check 拆解](CORS请求与凭证-read_fetch_credentials_corscheck拆解.md) | `fetch.bs:2060-2131,3499-3533,3925-4029,4906-5105,5835-5903,6145-6159,7272-7305` | 请求模式与凭证模式、`main fetch` 分流、CORS check 逐行判定、凭证组合表、`includeCredentials` 与 Cookie 头附带 |
| [预检与过滤响应：preflight、safelisted、filtered 拆解](预检与过滤响应-preflight_safelisted_filtered拆解.md) | `fetch.bs:1014-1055,1165-1179,2077-2080,4411-4495,5066-5105,5840-5867,7028-7162`；OWASP CORS、MDN CORS 指南 | 安全列表头、预检触发与缓存、`no-cors` opaque、CORP 与 COOP/COEP 资源隔离 |
| [Cookie 发送与 SameSite：RFC 6265bis 存储与检索拆解](Cookie发送与SameSite-rfc6265bis_retrieval_samesite拆解.md) | `draft-ietf-httpbis-rfc6265bis.md:803-895,1123-1145,1543-1632,1786-1830,1942-1996`；`fetch.bs:3499-3533,6145-6159`；MDN Set-Cookie | SameSite 四态、Lax 局限、`Lax-allowing-unsafe` 兼容窗口、`__Secure-`/`__Host-` 前缀、检索算法逐条件 |
| [postMessage 与嵌入边界：OWASP、CSP、Fetch Metadata 拆解](postMessage与嵌入边界-owasp_csp_fetchmetadata拆解.md) | `HTML5_Security_Cheat_Sheet.md:9-23,111-124`；`MDN postMessage:19-80`；`csp/index.bs:1353-1425,2079-2159,2503-2571,3554-3665`；`fetch-metadata/index.bs:53-100,108-280,310-327`；OWASP CSRF 与 Clickjacking | `targetOrigin`/`event.origin` 双向校验、`frame-ancestors` 与 `frame-src` 方向、`sandbox`、Fetch Metadata 重定向链与 Origin 回退 |

## 阅读建议

1. 先读 [CORS 请求与凭证](CORS请求与凭证-read_fetch_credentials_corscheck拆解.md) 的 §3 与 §7，把「响应读取」与「凭证发送」拆开。
2. 再读 [预检与过滤响应](预检与过滤响应-preflight_safelisted_filtered拆解.md)，理解为什么「无预检」不等于「无副作用」。
3. 接着读 [Cookie 发送与 SameSite](Cookie发送与SameSite-rfc6265bis_retrieval_samesite拆解.md)，核对同站与同源的差别。
4. 最后读 [postMessage 与嵌入边界](postMessage与嵌入边界-owasp_csp_fetchmetadata拆解.md)，把消息与嵌入信任从 HTTP CORS 中彻底分离。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。

<!-- kb-navigation:start -->

- [CORS请求与凭证-read_fetch_credentials_corscheck拆解.md](CORS请求与凭证-read_fetch_credentials_corscheck拆解.md)
- [Cookie发送与SameSite-rfc6265bis_retrieval_samesite拆解.md](Cookie发送与SameSite-rfc6265bis_retrieval_samesite拆解.md)
- [postMessage与嵌入边界-owasp_csp_fetchmetadata拆解.md](postMessage与嵌入边界-owasp_csp_fetchmetadata拆解.md)
- [预检与过滤响应-preflight_safelisted_filtered拆解.md](预检与过滤响应-preflight_safelisted_filtered拆解.md)

<!-- kb-navigation:end -->
