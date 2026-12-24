# 逐段拆解：解析与序列化边界（`_initDocument` / `sanitize`）

范围：`DOMPurify/src/purify.ts`（`:1327-1395`、`:2518-2570`、`:2710-2919`、`:2921`）、`DOMPurify/src/in-place.ts`、`MDN/files/en-us/web/api/*` 五个 sink 页面、`dom/dom.bs:4895-4930`。行号对应本专题 [上游原文](../上游原文/README.md) 固定提交。

## 1. 为什么要从“字符串 → DOM → 字符串”看

OWASP 的 DOM XSS 规则 #1 直接点名危险 HTML 方法（`DOM_based_XSS_Prevention_Cheat_Sheet.md:38-77`）：`innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`DOMParser.parseFromString` 都接受字符串并触发 HTML 解析。MDN 在 `element/innerhtml/index.md:53-70` 给出同样的安全注意事项，并指出在 Trusted Types 下该属性要求 `TrustedHTML`；`insertadjacenthtml/index.md:77-86` 与 `document/write/index.md:81-88` 分别说明位置参数不改变解析事实、以及 `Document.write` 的解析时机风险；`domparser/parsefromstring/index.md:75-89` 说明 `mimeType` 与 Trusted Types 要求。

规范侧的安全出口是 `dom/dom.bs` 的 `textContent`：`get text content`（`:4895-4908`）对 `DocumentFragment`/`Element` 取后代文本、对 `Attr` 取 `value`、对 `CharacterData` 取 `data`；`string replace all`（`:4910-4921`）与 `set text content`（`:4923-4930`）只创建并替换文本节点，不经过 HTML 解析器。

## 2. `_initDocument`（`purify.ts:1327-1395`）逐段

| 行号 | 代码要点 | 拆解 |
| --- | --- | --- |
| `:1327-1338` | 函数签名 `dirty: string`，`FORCE_BODY` 时前置 `'<remove></remove>'`，否则 `LEADING_WHITESPACE`（`regexp.ts:38`）捕获并稍后手工插回 | 前导空白会影响 HTML 解析器插入模式；前置哨兵标签让解析从 `body` 内稳定开始，随后 `_removeForceBodyMarker` 清除（`:1375-1377`） |
| `:1340-1349` | `PARSER_MEDIA_TYPE === 'application/xhtml+xml'` 且 `NAMESPACE === HTML_NAMESPACE` 时补 `<html xmlns=...><head></head><body>` | XHTML/XML 解析要求根元素带 xmlns 声明；否则 `DOMParser` 直接报错 |
| `:1351` | `dirtyPayload = trustedTypesPolicy ? _createTrustedHTML(dirty) : dirty` | `_createTrustedHTML`（`:371`）用 `trustedTypesPolicy.createHTML` 生成受信任类型；若策略直接透传字符串，则此处不提供额外净化 |
| `:1356-1360` | 仅当 `NAMESPACE === HTML_NAMESPACE` 时 `new DOMParser().parseFromString(dirtyPayload, PARSER_MEDIA_TYPE)`，`catch` 忽略异常 | 默认路径用浏览器原生解析器，避免自己实现 HTML 解析；注释（`:1353-1355`）指出多根 SVG 场景 DOMParser 不适用 |
| `:1364-1371` | 回退 `implementation.createDocument(NAMESPACE, 'template', null)` + `doc.documentElement.innerHTML = dirtyPayload` | 回退路径确实调用 `innerHTML`，因此后续 `_sanitizeElements`/`_sanitizeAttributes`/`_checkValidNamespace` 是必需层而非冗余 |
| `:1373-1384` | `const body = doc.body \|\| doc.documentElement`；`FORCE_BODY` 清理哨兵；重新插入前导空白文本节点 | 保留输出语义，同时把前导空白约束为纯文本节点 |
| `:1386-1394` | HTML 命名空间返回 `getElementsByTagName(doc, WHOLE_DOCUMENT ? 'html' : 'body')[0]`；其余返回 `WHOLE_DOCUMENT ? doc.documentElement : body` | 遍历根由此确定；`WHOLE_DOCUMENT` 默认 `false`（`:496`、`:770`） |

## 3. `DOMPurify.sanitize`（`:2921`）主流程逐段

| 行号 | 代码要点 | 拆解 |
| --- | --- | --- |
| `:2712-2715` | `ACTIVE_CONFIG = CONFIG`、`DOMPurify.removed = []` | 每次调用重置移除记录，避免跨调用污染 |
| `:2719-2726` | 逐调用解析 `inPlace = IN_PLACE && typeof dirty !== 'string' && _isNode(dirty)`；`saveTracking()`；`SANITIZED_SHADOW_ROOTS = _isNode(dirty) ? setCreate() : null` | 注释指出 `setConfig()` 跳过 `_parseConfig`，因此不能把 `IN_PLACE` 写进模块状态而泄漏到后续调用；shadow root 集合只针对 DOM 输入 |
| `:2728-2753` | `IN_PLACE` 分支：`neutralizePatchLinkage`、`collectLiveNodes`，根标签不在 `ALLOWED_TAGS` 或在 `FORBID_TAGS` 则 `failClosed` 并抛 `TypeError`；根 `_isClobbered` 同样 fail-closed | 无父节点的根无法被移除，若被禁就会原样留在调用方树里，所以选择 fail-closed；`_readNodeName` 用缓存 getter 防子表单命名属性遮蔽（`:2732-2735`） |
| `:2754-2791` | DOM 节点分支：`body = _initDocument('<!---->')`，`importedNode = scratchDocument.importNode(dirty, true)`；`BODY`/`HTML` 根替换草稿文档对应节点，否则 `body.appendChild`；再 `_sanitizeAttachedShadowRoots(body)` | 把已有节点放进新文档，避免直接改动调用方 DOM；注释（`:2788-2790`）说明 `importNode` 会复制可克隆 shadow root，而 `NodeIterator` 不进入它们，因此需显式处理 |
| `:2794-2802` | 字符串快速路径：`!RETURN_DOM && !SAFE_FOR_TEMPLATES && !WHOLE_DOCUMENT && dirty.indexOf('<') === -1` → `_signOutput(dirty)` | 无 `<` 视为纯文本直接返回；`_signOutput`（`:380-382`）在启用 Trusted Types 且 `RETURN_TRUSTED_TYPE` 时包装为 `TrustedHTML` |
| `:2805-2810` | `body = _initDocument(dirty)`；失败时返回 `null` / `emptyHTML` / `''` | 解析失败不会进入遍历 |
| `:2814-2848` | `walkRoot = inPlace ? dirty : body`；`_createNodeIterator(walkRoot)` 循环调用 `_sanitizeNode`；非 `IN_PLACE` 走 `_sanitizeMirrorCopies(body)`，否则 `sanitizeUnvisitedNodes`；`catch` 中 `IN_PLACE` 调 `failClosed`；`finally` 恢复 tracking 与 mirrorObserver | 镜像防护源于浏览器会在遍历后复制 `<selectedcontent>` 中已选 `<option>`（`:2527-2536`）；`_sanitizeMirrorCopies`（`:2538-2556`）在 `ALLOWED_TAGS.selectedcontent` 或 `extraTagCheck` 启用时对这些副本再跑一遍 `_sanitizeNode` |
| `:2850-2864` | `IN_PLACE` 返回：`neutralizeDiscarded` 检查是否有无法安全移除的节点，否则抛错；`SAFE_FOR_TEMPLATES` 时 `_scrubTemplateExpressions`；返回原 `dirty` | `IN_PLACE` 失败时宁可报错也不返回半清洗树 |
| `:2867-2895` | `RETURN_DOM` 返回 `body` 或 `DocumentFragment`；若 `ALLOWED_ATTR.shadowroot` 或 `shadowrootmode` 则 `importNode` 到原文档（注释说明不用 `AdoptNode` 是为避开 HTMLFormElement past names map 状态） | 返回 DOM 可避免“清洗后再序列化 → 再被 innerHTML 解析”的二次解析风险 |
| `:2897-2903` | `SAFE_FOR_TEMPLATES` 时 `_scrubOwnCharacterData(body)`（注释：对树做清理而非对标记文本做正则，因为正则会切穿标签）；最终 `serializedHTML = WHOLE_DOCUMENT ? body.outerHTML : body.innerHTML` | **mXSS 关键边界**：这里是序列化出口；若调用方把结果再交给 `innerHTML`/`document.write`，语法角色由新上下文重新决定 |

`_sanitizeNode`（`:2518-2525`）只有三步：`_sanitizeElements` → `_sanitizeAttributes` → `node.content` 为 `DocumentFragment` 时 `_sanitizeShadowDOM`（`:2570-2610`，遍历 `<template>` 内容与开放 shadow roots，hooks 为 `beforeSanitizeShadowDOM`/`uponSanitizeShadowNode`/`afterSanitizeShadowDOM`）。

## 4. 规范与实现对照

| 问题 | 规范 / 文档 | DOMPurify 实现 |
| --- | --- | --- |
| 字符串进入 DOM 时谁解析？ | `MDN/.../element/innerhtml/index.md:38-70`、`domparser/parsefromstring/index.md:59-89`、`document/write/index.md:59-88` | `_initDocument` 用 `DOMParser` + `<template>.innerHTML` 回退（`:1356-1371`） |
| 不解析 HTML 的安全出口是什么？ | `dom/dom.bs:4907-4930`；`OWASP/.../DOM_based_XSS_Prevention_Cheat_Sheet.md:232-244` | 提供 `RETURN_DOM`/`RETURN_DOM_FRAGMENT`（`:2867-2895`）把结果留在 DOM 节点形态 |
| 清洗结果还能不能再解析？ | OWASP 规则 #6、GUIDELINE #4（`:232-244`、`:290-299`） | 字符串路径必然序列化（`:2903`），调用方需自行保证不再二次解析；`SAFE_FOR_XML` 与 `_isUnsafeNode` 只是缓解，不是承诺 |

## 5. 审计落点

- 找 `DOMPurify.sanitize(...)` 的**返回值去向**：`DOMPurify/README.md:73` 明确允许把未修改的清洗结果写进 `innerHTML` 或 `document.write`；风险出现在清洗**之后**再修改标记、把结果交给会改写 HTML 的库，或换到不兼容的输出上下文（`DOMPurify/README.md:82`）。审计应检查清洗后是否存在二次拼接/改写/换上下文；若需要 DOM 操作，优先 `RETURN_DOM_FRAGMENT` + `appendChild`，但不能把“正常插入未修改的 sanitize 结果”本身直接判为缺陷。
- 找 `RETURN_DOM`、`IN_PLACE`、`SAFE_FOR_TEMPLATES`、`WHOLE_DOCUMENT` 的组合：任一改变返回形态或允许 `html`/`head`/`body`（`:928-929`）都可能扩大可保留结构。
- 找自定义 `TrustedTypePolicy.createHTML`：若直接 `return s` 或调用 `DOMPurify.sanitize` 造成递归（源码 `:341-348` 已对 `createScriptURL` 做递归防护提示），策略即失效。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`cure53/DOMPurify` 提交 `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（3.5.2，`(MPL-2.0 OR Apache-2.0)`）、`whatwg/dom` `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111` 与 `whatwg/url` `a08ef586d5425254f5555838ab91ef80445b5843`（CC-BY-4.0，源码 BSD-3-Clause）、`w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a` 与 `w3c/webappsec-trusted-types` `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-23 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或运行 DOMPurify、未启动浏览器/jsdom、未构造载荷，结论以固定提交为准。
