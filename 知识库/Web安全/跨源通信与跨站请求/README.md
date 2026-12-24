# 跨源通信与跨站请求

本专题把「浏览器是否发送」「脚本能否读取」「服务端是否执行」「页面能否被嵌入或收消息」拆成四个正交问题，逐层对照 **WHATWG Fetch Living Standard**、**RFC 6265bis 草案**、**Fetch Metadata Request Headers**、**CSP Level 3**、**OWASP 速查表**与 **MDN 文档**的固定提交原文，说明 CORS、postMessage、嵌入页面、Cookie 与 CSRF 控制各自限制什么、互不替代在哪里。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 四层正交模型、Fetch `mode`/`credentials mode`/`main fetch`/预检/`CORS check`/过滤响应、RFC 6265bis SameSite 与检索算法、CSRF 与 Fetch Metadata、postMessage 与嵌入边界、综合决策矩阵与审计落点 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文源码与规范条款拆解入口 |
| [CORS 请求与凭证拆解](拆解注释/CORS请求与凭证-read_fetch_credentials_corscheck拆解.md) | `fetch.bs` 的 `main fetch`、`HTTP fetch`、`CORS check`、`includeCredentials`、凭证组合表与 Cookie 头附带 |
| [预检与过滤响应拆解](拆解注释/预检与过滤响应-preflight_safelisted_filtered拆解.md) | 安全列表请求/响应头、`CORS-preflight fetch` 与缓存、`no-cors` opaque、CORP check 与 COEP 推导 |
| [Cookie 发送与 SameSite 拆解](拆解注释/Cookie发送与SameSite-rfc6265bis_retrieval_samesite拆解.md) | SameSite 四态、`Lax` 局限与 `Lax-allowing-unsafe`、`__Secure-`/`__Host-` 前缀、存储与检索算法逐条件 |
| [postMessage 与嵌入边界拆解](拆解注释/postMessage与嵌入边界-owasp_csp_fetchmetadata拆解.md) | `targetOrigin` 与 `event.origin` 双向校验、`frame-ancestors` vs `frame-src`、`sandbox`、Fetch Metadata 重定向链与 Origin 回退 |
| [检测映射](检测映射.md) | 静态源码 D-01～D-14 判据、运行时策略建议、概念级逻辑骨架与误报治理（审计建议，非规范条款） |
| [上游原文清单](上游原文/README.md) | 32 个固定版本归档文件（Fetch 3、RFC 6265bis 2、Fetch Metadata 3、CSP 3、OWASP 6、MDN 15）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/跨源通信与跨站请求.md) | 独立来源登记、固定提交、许可边界、WHATWG HTML 8.18 MB 超限未归档说明、未运行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [CORS与跨域消息](../CORS与跨域消息/README.md)
- [CSRF防护](../CSRF防护/README.md)
- [Cookie与会话](../Cookie与会话/README.md)
- [浏览器边界](../浏览器边界/README.md)
- [XSS与输出编码](../XSS与输出编码/README.md)
- [WebSocket连接与消息](../WebSocket连接与消息/README.md)
- [GraphQL权限与预算](../GraphQL权限与预算/README.md)
- [gRPC与网关边界](../gRPC与网关边界/README.md)
- [检测响应](../../检测响应/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`whatwg/fetch` 提交 `a6bf6049c21a475a4eb11e747021201174f1d683`（CC-BY-4.0，源码 BSD-3-Clause）、`httpwg/http-extensions` `b3cbf06cc16c127e1353a303103cccdc1b330432`（IETF Trust 文档许可）、`w3c/webappsec-fetch-metadata` `388c204d54306eba416e850358bd8db2fa484a0d` 与 `w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装 Node.js/浏览器、未搭建跨源或 Cookie/CSRF 实验环境、未构造载荷或抓包，结论以固定提交为准。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
