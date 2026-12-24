# 逐段拆解：mXSS 与 DOM Clobbering（`_isUnsafeNode` / `_isClobbered`）

范围：`DOMPurify/src/purify.ts`（`:1121-1156`、`:1406-1422`、`:1685-1716`、`:1813-1858`、`:1897-1935`、`:1999-2099`、`:2332-2349`、`:2538-2556`、`:2570-2610`）、`DOMPurify/src/regexp.ts:24-38`、`DOMPurify/src/config.ts:199-217`、`OWASP/cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.md`。行号对应 [上游原文](../上游原文/README.md) 固定提交。

## 1. 两类结构性威胁，不能只靠标签/属性白名单

| 威胁 | 机制 | 为什么白名单不够 |
| --- | --- | --- |
| mXSS（mutation XSS） | 清洗时 DOM 树里是“无害文本/注释/属性值”，序列化后再次被 HTML 解析器解释时变成标签、属性或提前闭合 raw-text | 白名单检查的是**当前树**；重解析发生在调用方把字符串再次交给 `innerHTML`/`document.write` 时，状态机已不同 |
| DOM Clobbering | 带 `id`/`name` 的元素成为 `document`/`form` 的命名属性，遮蔽内置属性或方法（如 `attributes`、`childNodes`、`nodeType`、`removeAttribute`） | 标签 `<form>`/`<input>` 本身可能在白名单内；危险来自命名属性与 JS 全局/内置对象的碰撞 |

OWASP 的 DOM Clobbering 速查表给出背景与两类攻击示例（`DOM_Clobbering_Prevention_Cheat_Sheet.md:11-64`）、指南汇总（`:65-84`），并把 **HTML Sanitization** 列为第一缓解手段、点名 DOMPurify（`:85-109`），其次为 CSP（`:122-128`）；安全编码指南强调不把 `document`/`window` 当全局变量、不未经校验信任内置 API、用显式变量声明与严格模式（`:134-186`）。

## 2. `_isUnsafeNode`（`purify.ts:1813-1858`）逐段

注释（`:1801-1805`）说明这是**结构与威胁检查，先于白名单，检查顺序有意义**。

| 行号 | 判定 | 拆解 |
| --- | --- | --- |
| `:1822-1832` | `SAFE_FOR_XML && nodeType === element && !(tagName === 'body' && parent === root) && hasChildNodes() && !firstElementChild && ELEMENT_MARKUP_PROBE.test(textContent) && ELEMENT_MARKUP_PROBE.test(innerHTML)` | 命名空间混淆 mXSS：元素看似只有文本（无子元素），但 `textContent` 与 `innerHTML` 都出现 `<[/\w!]`（`regexp.ts:27`），说明存在会在序列化/再解析时重获标签含义的内容。遍历根下的 `body` 豁免，因为其文本会被序列化转义且子节点会逐个检查 |
| `:1834-1841` | `SAFE_FOR_XML && _isMalformedElement(currentNode, tagName)` | 移除解析器不可能产生的畸形元素状态（`_isMalformedElement` 见 `:1765-1799` 附近） |
| `:1843-1846` | `nodeType === processingInstruction` | 无条件移除处理指令（不受 `SAFE_FOR_XML` 限制） |
| `:1848-1855` | `SAFE_FOR_XML && nodeType === comment && COMMENT_UNSAFE.test(data)` | 删除含 `<[/\w]`、`^-?>`、`--!?>`、`<!-$` 的注释（`regexp.ts:29-31`），对应“HTML 序列化写入但解析器提前结束”或内含标记的注释 |

`FALLBACK_TAG_CLOSE`（`regexp.ts:32`）另在 `_sanitizeElements` 中针对 `<noscript>`/`<noembed>`/`<noframes>` 的 `innerHTML` 单独检查（`purify.ts:2071-2080`），防旧浏览器 fallback-tag mXSS；`ALLOW_SELF_CLOSE_IN_ATTR` **默认 `true`**（`purify.ts:483,767`），仅当调用方显式设为 `false` 时才在 `:2464-2471` 移除属性值中的 `/>`（旧 jQuery 3.0 mXSS 变通，`config.ts:53-57`）；`_isUnsafeAttributeValue`（`:2332-2349`）用 `ATTR_VALUE_BREAKOUT`（`regexp.ts:35-37`）拒绝 `((--!?|])>)|</(style|script|title|xmp|textarea|noscript|iframe|noembed|noframes)` 一类值，并拒绝 `attributename` 含 `href` 的 SVG 动画属性。

**关键配置警告**：`SAFE_FOR_XML` 默认 `true`（`purify.ts:769`），`config.ts:199-205` 明确写明“仅当确定只处理 HTML、无 SVG/MathML 时才可设 `false`；从 `true` 改为 `false` 会导致本方式或其他方式的 XSS”。关闭它会同时关闭上面第 1、2、4 项与属性 breakout 检查。

## 3. `_isClobbered`（`purify.ts:1685-1716`）与命名属性防护

`_isClobbered` 只在 `transformCaseFunc(realTagName) === 'form'` 时继续（`:1693-1695`），随后逐项对比原型方法与缓存 getter 读取结果：

| 被检查的成员 | 行号 | 遮蔽后果 |
| --- | --- | --- |
| `nodeName`、`textContent`、`namespaceURI` 类型 | `:1698-1700`、`:1709` | 无法读取真实节点身份 |
| `element.attributes !== getAttributes(element)` | `:1701-1702` | 子元素 `name="attributes"` 遮蔽 `HTMLFormElement.attributes`，导致遍历/删除属性失效 |
| `removeAttribute`、`removeAttributeNode`、`getAttributeNode`、`setAttribute` | `:1703-1708` | 注释指出没有 `removeAttributeNode`/`getAttributeNode` 时回退为按名删除，会漏掉大小写保留的属性名 |
| `insertBefore`、`hasChildNodes`、`childNodes !== getChildNodes(element)` | `:1710-1714` | DOM 结构操作被命名属性劫持 |

命中后 `_sanitizeElements` 直接 `_forceRemove`（`:2013-2016`），`_sanitizeAttributes` 直接返回（`:2378-2380`），`IN_PLACE` 根则 fail-closed（`:2746-2751`）。

另一层是**属性级** Clobbering 防护：
- `SANITIZE_DOM`（`purify.ts:2130-2136`）：当 `id`/`name` 的值命中 `document` 或 `formElement` 上的属性时拒绝该属性；这是默认值 `true` 的轻量防护（OWASP 速查表 `:97-108` 讨论 DOMPurify 的清洗能力）。
- `SANITIZE_NAMED_PROPS`（`purify.ts:2431-2444`，默认 `false`，`config.ts:212-217`）：开启后对所有 `id`/`name` 强制加 `user-content-` 前缀（`:543`），实现 JS 命名空间与 HTML 命名属性的强隔离；源码采用 remove + recreate 并精确回退 `DOMPurify.removed`（`:2414-2418`、`:2496-2498`）。
- 写回时 `_setAttributeValue`（`:2297-2310`）若发现写入引入 clobbering，会移除元素（注释 `:2287-2296`）。

## 4. 命名空间与遍历完整性

| 机制 | 行号 | 目的 |
| --- | --- | --- |
| `_checkValidNamespace` | `:1121-1156` | 用 `_readNamespaceURI`/`_readNodeName` 缓存 getter（注释引用 `GHSA-x4vx-rjvf-j5p4`）防同域属性遮蔽；按 `ALLOWED_NAMESPACES` 与 HTML/SVG/MathML 各自规则校验，其余仅在 XHTML/XML 允许 |
| `_createNodeIterator` | `:1406-1422` | `SHOW_ELEMENT \| SHOW_COMMENT \| SHOW_TEXT \| SHOW_PROCESSING_INSTRUCTION \| SHOW_CDATA_SECTION`；`ownerDocument` 通过缓存 getter 读取（注释 `:1398-1401` 指出 `form` 子元素 `name="ownerDocument"` 会让直接读取抛错） |
| `_sanitizeShadowDOM` | `:2570-2610` | 递归处理 `<template>.content` 与附加 shadow roots；`NodeIterator` 不进入 shadow tree，需单独迭代 |
| `_sanitizeMirrorCopies` | `:2538-2556` | 浏览器把选中 `<option>` 复制进 `<selectedcontent>`；遍历后新产生的副本需再清洗一遍，否则可能保留未处理内容 |
| `IN_PLACE` 跟踪 | `src/in-place.ts`、`purify.ts:2728-2753`、`:2818-2848` | 记录已访问节点、观察 mirror 目标、异常 `failClosed`，避免把半清洗树交还调用方 |

## 5. 审计落点

| 检查项 | 关注点 |
| --- | --- |
| `SAFE_FOR_XML` 是否被置 `false` | 一旦关闭，mXSS 结构探针与属性 breakout 检查同时关闭（`purify.ts:769`、`:1823`、`:1850`、`:2338`） |
| 清洗结果是否二次解析 | `body.innerHTML` 序列化（`:2903`）后再赋给 `innerHTML`/`document.write` 会重新进入解析器；优先 `RETURN_DOM_FRAGMENT` |
| `id`/`name` 命名属性 | 默认 `SANITIZE_DOM` 只是命中 `document`/`formElement` 时拒绝；若页面用 `document.forms[0].<name>` 或全局 `window.<name>` 传递安全状态，考虑开启 `SANITIZE_NAMED_PROPS` 并按 OWASP 指南 `:142-186` 消除对全局命名属性的依赖 |
| `FORBID_CONTENTS` 与 `KEEP_CONTENT` | `_sanitizeDisallowedNode`（`:1897-1935`）在被禁标签时默认把子节点上移而非整棵删除；若业务期望“整块移除”，需显式设置 `KEEP_CONTENT = false` 或 `FORBID_CONTENTS` |
| 自定义 hook 顺序 | `_isUnsafeNode` 在 `uponSanitizeElement` 之后、`afterSanitizeElements` 之前（`:2032-2094`）；hook 分离节点后 `_handleHookDetachedNode` 会短路，避免继续处理游离节点 |

回到最初的问题：为什么 `_isUnsafeNode` 必须同时检查 `textContent` 和 `innerHTML`？因为只有两者都含标记探针，才说明“文本节点内容里出现了本不该在当前语法状态下出现的标记”——这正是当前 DOM 树与序列化再解析结果不一致的信号；单看其中一个要么误报正常文本，要么漏掉已被实体化/命名空间切换伪装的标记。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`cure53/DOMPurify` 提交 `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（3.5.2，`(MPL-2.0 OR Apache-2.0)`）、`whatwg/dom` `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111` 与 `whatwg/url` `a08ef586d5425254f5555838ab91ef80445b5843`（CC-BY-4.0，源码 BSD-3-Clause）、`w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a` 与 `w3c/webappsec-trusted-types` `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-23 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或运行 DOMPurify、未启动浏览器/jsdom、未构造载荷，结论以固定提交为准。
