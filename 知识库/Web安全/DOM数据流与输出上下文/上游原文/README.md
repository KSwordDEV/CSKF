# DOM 数据流与输出上下文：上游原文清单

本目录归档专题所依赖的 7 个固定版本上游仓库文件，共 **39 个文件 / 1,575,648 字节**，全部原样保存、未改写、未转换行尾。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源、许可与未运行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/DOM数据流与输出上下文.md)。

| 来源 | 固定版本 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| `cure53/DOMPurify` | `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（分支 `main`，committer 2026-12-22T10:07:00Z） | `(MPL-2.0 OR Apache-2.0)`（`LICENSE`、`LICENSE-MPL`） | `DOMPurify/` | 15 | 339,458 |
| `whatwg/dom` | `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111`（分支 `main`，committer 2026-12-21T07:36:23Z） | CC-BY-4.0 / 源码 BSD-3-Clause（`LICENSE`） | `dom/` | 3 | 506,706 |
| `whatwg/url` | `a08ef586d5425254f5555838ab91ef80445b5843`（分支 `main`，committer 2026-12-08T12:35:17Z） | CC-BY-4.0 / 源码 BSD-3-Clause（`LICENSE`） | `url/` | 3 | 189,107 |
| `w3c/webappsec-csp` | `a204fd8e7dbc8455d5efa43bbffde063aff04e4a`（分支 `main`，committer 2026-12-08T13:17:50Z） | W3C Software and Document License（`LICENSE.md`） | `csp/` | 3 | 226,832 |
| `w3c/webappsec-trusted-types` | `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（分支 `main`，committer 2026-11-18T09:05:58Z） | W3C Software and Document License（`LICENSE.md`） | `trusted-types/` | 4 | 128,132 |
| `OWASP/CheatSheetSeries` | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（分支 `main`，committer 2026-12-23T06:12:29Z） | CC-BY-SA-4.0（`LICENSE.md`） | `OWASP/` | 5 | 112,651 |
| `mdn/content` | `bf3ae29c839071db41d54ba917e01b5571a809fc`（分支 `main`，committer 2026-12-22T11:09:00Z） | CC-BY-SA-2.5 等（`LICENSE.md`） | `MDN/` | 6 | 72,762 |
| 合计 | — | — | — | **39** | **1,575,648** |

## 归档文件与角色

### `DOMPurify/`（15 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 11,358 | Apache License 2.0 全文（双许可之一） |
| `LICENSE-MPL` | 16,726 | Mozilla Public License 2.0 全文（双许可之一） |
| `README.md` | 48,713 | DOMPurify 用法、配置与已知边界说明 |
| `SECURITY.md` | 6,746 | 漏洞报告与安全策略 |
| `package.json` | 7,079 | 包元数据：版本 3.5.2、许可 `(MPL-2.0 OR Apache-2.0)`、入口文件 |
| `src/attrs.ts` | 5,421 | HTML/SVG/MathML 属性白名单、URI 安全属性与数据 URI 标签集合 |
| `src/config.ts` | 7,899 | Config 接口：全部配置项与默认值语义注释 |
| `src/in-place.ts` | 16,213 | IN_PLACE 模式的树跟踪、Mirror 观察与 fail-closed 逻辑 |
| `src/license_header` | 192 | 源码文件头许可声明模板 |
| `src/purify.ts` | 99,903 | 主实现：_initDocument、_sanitizeElements、_isValidAttribute、_sanitizeAttributes、sanitize、hooks |
| `src/regexp.ts` | 2,133 | URI 协议正则、空白/控制字符规范化正则、mXSS 与注释探测正则 |
| `src/tags.ts` | 3,742 | HTML/SVG/MathML 标签白名单与可含数据 URI 标签集合 |
| `src/types.ts` | 9,014 | HookEvent、DOMPurifyI 等 TypeScript 类型定义 |
| `src/utils.ts` | 9,626 | 集合、冻结、正则重置等工具函数 |
| `dist/purify.es.mjs` | 94,693 | ESM 构建产物，便于对照 src 与发布代码 |

### `dom/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 16,315 | WHATWG 许可（CC-BY-4.0；源码部分 BSD-3-Clause） |
| `README.md` | 4,793 | WHATWG DOM 规范仓库说明 |
| `dom.bs` | 485,598 | DOM Living Standard 源文：Node/Element/Attr、textContent、string replace all、MutationObserver |

### `url/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 16,315 | WHATWG 许可（CC-BY-4.0；源码部分 BSD-3-Clause） |
| `README.md` | 5,667 | WHATWG URL 规范仓库说明 |
| `url.bs` | 167,125 | URL Living Standard 源文：URL parser、special scheme、opaque path、data/javascript 序列化注释 |

### `csp/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 167 | W3C Software and Document License 说明 |
| `README.md` | 274 | CSP 规范仓库说明 |
| `index.bs` | 226,391 | Content Security Policy Level 3 源文：source list、inline 检查、ECMAScript 集成 |

### `trusted-types/`（4 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 294 | W3C Software and Document License 与 CLA 说明 |
| `README.md` | 4,813 | Trusted Types 规范仓库说明 |
| `explainer.md` | 14,404 | Trusted Types 设计说明与 sink 模型 |
| `spec/index.bs` | 108,621 | Trusted Types 规范源文：require-trusted-types-for、trusted-types、script gadgets 与最佳实践 |

### `OWASP/`（5 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 18,637 | CC-BY-SA-4.0 许可全文 |
| `cheatsheets/DOM_based_XSS_Prevention_Cheat_Sheet.md` | 29,288 | DOM XSS 七条规则与十条指南：输出上下文、安全 DOM API、编码误区 |
| `cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.md` | 31,826 | 输出编码按上下文分派规则 |
| `cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.md` | 13,973 | id/name 命名属性覆盖与防护 |
| `cheatsheets/Content_Security_Policy_Cheat_Sheet.md` | 18,927 | CSP 部署与 strict-dynamic/nonce 注意事项 |

### `MDN/`（6 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 23,775 | MDN 内容许可（正文 CC-BY-SA-2.5 等） |
| `files/en-us/web/api/element/innerhtml/index.md` | 8,548 | Element.innerHTML 语义与安全注意事项 |
| `files/en-us/web/api/element/insertadjacenthtml/index.md` | 7,396 | Element.insertAdjacentHTML 位置参数与安全注意事项 |
| `files/en-us/web/api/domparser/parsefromstring/index.md` | 9,978 | DOMParser.parseFromString mimeType 与 Trusted Types 要求 |
| `files/en-us/web/api/document/write/index.md` | 10,673 | Document.write 解析时机、注入风险与 TrustedHTML |
| `files/en-us/web/api/window/postmessage/index.md` | 12,392 | Window.postMessage targetOrigin 与 origin 校验 |

## 取得方式与校验

- 七个仓库均通过 GitHub REST API 读取分支 HEAD 确定固定提交 SHA，再用 `git/trees` 逐级解析路径到 blob SHA，最后以 `git/blobs/<sha>` + `Accept: application/vnd.github.raw` 逐文件下载原始字节。未克隆完整仓库。
- 每个文件解码后本地计算 `git blob SHA-1`（`sha1("blob " + 字节数 + "\0" + bytes)`），与 tree 返回的 blob SHA-1 和字节数一致才写入归档；再对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 39 个文件全部按固定提交逐文件下载并校验；`sha256sum -c SHA256SUMS.txt` 在本目录实测 39/39 OK。
- 版本边界：`DOMPurify` 为 `package.json` 中的 `3.5.2`；WHATWG DOM/URL 与 W3C CSP/Trusted Types 均为 Rolling Living Standard / Working Draft 的固定提交源文（`*.bs`），非已发布 HTML 快照；OWASP 与 MDN 文档为对应提交日期的正文。
- `whatwg/html` 的 `source` 单文件为 8,184,422 字节，超过仓库 5 MB 单文件上限，未按原文归档；HTML 解析与 fragment 序列化算法在正文中以在线规范锚点引用，并在来源说明中单独列明。

<!-- kb-navigation:start -->

- [DOMPurify/](DOMPurify/README.md)
- [MDN/](MDN/)
- [OWASP/](OWASP/)
- [csp/](csp/README.md)
- [dom/](dom/README.md)
- [trusted-types/](trusted-types/README.md)
- [url/](url/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
