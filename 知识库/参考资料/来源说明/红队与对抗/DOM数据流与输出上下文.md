# DOM 数据流与输出上下文：来源说明

本说明对应专题 [DOM 数据流与输出上下文](../../../Web安全/DOM数据流与输出上下文/README.md)，归档与整理日期为 **2026-12-23**。本专题只保存公开的 WHATWG/W3C 规范源文、DOMPurify 固定提交源码、OWASP 速查表与 MDN 文档正文，以及本库补写的中文机制拆解、源码注释与检测映射；未保存任何真实站点响应、Cookie、令牌、用户数据或生产环境配置。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定版本 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | ---: |
| Cure53（DOMPurify） | <https://github.com/cure53/DOMPurify> | `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（分支 `main`，2026-12-22T10:07:00Z，`package.json` 版本 `3.5.2`） | `(MPL-2.0 OR Apache-2.0)`（随附 `LICENSE`、`LICENSE-MPL`） | 15 |
| WHATWG（DOM） | <https://github.com/whatwg/dom> | `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111`（分支 `main`，2026-12-21T07:36:23Z） | CC-BY-4.0；源码部分 BSD-3-Clause（`LICENSE`） | 3 |
| WHATWG（URL） | <https://github.com/whatwg/url> | `a08ef586d5425254f5555838ab91ef80445b5843`（分支 `main`，2026-12-08T12:35:17Z） | CC-BY-4.0；源码部分 BSD-3-Clause（`LICENSE`） | 3 |
| W3C（CSP Level 3） | <https://github.com/w3c/webappsec-csp> | `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（分支 `main`，2026-12-08T13:17:50Z） | W3C Software and Document License（`LICENSE.md`） | 3 |
| W3C（Trusted Types） | <https://github.com/w3c/webappsec-trusted-types> | `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（分支 `main`，2026-11-18T09:05:58Z） | W3C Software and Document License（`LICENSE.md`） | 4 |
| OWASP（CheatSheetSeries） | <https://github.com/OWASP/CheatSheetSeries> | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（分支 `main`，2026-12-23T06:12:29Z） | CC-BY-SA-4.0（`LICENSE.md`） | 5 |
| MDN（content） | <https://github.com/mdn/content> | `bf3ae29c839071db41d54ba917e01b5571a809fc`（分支 `main`，2026-12-22T11:09:00Z） | CC-BY-SA-2.5 等（`LICENSE.md`；代码样例另有许可，见该文件） | 6 |

合计 **39 个文件、1,575,648 字节**；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../Web安全/DOM数据流与输出上下文/上游原文/SHA256SUMS.txt)，逐文件字节与角色见 [上游原文清单](../../../Web安全/DOM数据流与输出上下文/上游原文/README.md)。各仓库许可原文随上游一并保存。

## 2. 取得方式与校验

- 先用 GitHub REST API 读取七个仓库分支 HEAD，固定 commit SHA；再用 `git/trees` 逐级解析目标路径到 blob SHA，最后以 `git/blobs/<sha>` + `Accept: application/vnd.github.raw` 逐文件下载原始字节。未克隆完整仓库。
- 每个文件解码后本地计算 git blob SHA-1（`sha1("blob " + 字节数 + "\0" + bytes)`），与 tree 返回的 blob SHA-1 和字节数核对一致才写入归档；随后对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 归档范围：`DOMPurify` 取 `src/` 全部实现、`dist/purify.es.mjs`、包元数据与许可/安全说明；WHATWG DOM/URL 与 W3C CSP/Trusted Types 取 `*.bs` 源文及许可/README（Trusted Types 另取 `explainer.md`）；OWASP 取 4 份与本专题直接相关的速查表与许可；MDN 取 5 个 DOM sink 页面正文与许可。未取测试套件、构建脚本、CSS/字体、历史发布快照、翻译目录与无关页面。

## 3. 外部规范引用（未归档）

| 规范 | 锚点 | 未归档原因 |
| --- | --- | --- |
| WHATWG HTML Living Standard | <https://html.spec.whatwg.org/multipage/parsing.html#html-fragment-parsing-algorithm>、<https://html.spec.whatwg.org/multipage/dynamic-markup-insertion.html#dom-document-write>、`#sanitization` 等 | `whatwg/html` 分支 `dfb63a41172a0a91253f9165cf6db69cd6a396ca` 的 `source` 单文件为 8,184,422 字节，超过仓库 5 MB 单文件上限；正文中仅引用在线锚点，不把截断片段冒充原文 |
| WHATWG Fetch Standard | <https://fetch.spec.whatwg.org/#concept-filtered-response-cors> | 跨源读取规则属相邻专题「跨源通信与跨站请求」，本专题仅在上下文差异处提及，不展开也不归档 |

## 4. 加工说明与证据状态

- **原文**：原样保存，不改写、不重排、不加注释；所有文件保持上游字节与行尾。源码与规范行号引用均对应归档的固定提交文件；外部 HTML 规范仅给在线锚点，不标本地行号。
- **自写内容**：专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 下索引与 4 篇逐段拆解。文中“审计建议”“检测映射”均标注为建议，不冒充规范条款或 DOMPurify 官方承诺。
- **证据状态**：仅为**静态阅读与源码/规范条款核对**。未安装 Node.js/npm，未安装、编译或运行 DOMPurify，未启动浏览器、jsdom 或 DOMParser/DOM 环境，未构造 mXSS/DOM Clobbering 载荷，未抓包或回放流量，未执行任何检测规则；不含“本机实测”或“来源报告”层。

## 5. 已知缺口与未覆盖范围

- 未按浏览器引擎逐项核对 Chromium/Gecko/WebKit 的 HTML 解析器差异；`mXSS` 与命名空间混淆的实际可利用性依赖浏览器版本与序列化/再解析链路，本文只记录上游源码中的结构性防护与实际代码位置。
- 未归档 DOMPurify 的 `test/` 与 `website/`、jsdom 或浏览器实现、Trusted Types 的 WPT 测试文件；未对 `IN_PLACE` 的 MutationObserver 镜像与 `CUSTOM_ELEMENT_HANDLING` 做动态绕过验证。
- 未覆盖前端框架（React、Vue、Angular、Svelte）的模板编译器与自动转义策略实现；`框架默认处理覆盖到哪里` 一节以 OWASP 与 MDN 中可核对的 DOM API 边界为限，框架细节标为待补。
- 未覆盖 CSS `style` 属性值的细粒度词法分析、SVG/MathML 全量属性语义、CSP 在真实部署中与内联事件处理器/`eval` 的交互差异；相关处仅给出规范与上游源码中可核对的边界。
- 本专题聚焦「输出上下文与 DOM 改写」，与既有 `XSS与输出编码/` 的教学速查、`浏览器边界/` 的 MDN 选集互补；CORS、postMessage 跨源信任与 Cookie/CSRF 控制属「跨源通信与跨站请求」细方向，不在本专题展开。
