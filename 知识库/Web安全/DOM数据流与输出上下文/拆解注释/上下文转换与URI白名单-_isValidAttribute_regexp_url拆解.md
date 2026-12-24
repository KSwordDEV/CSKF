# 逐段拆解：上下文转换与 URI 白名单（`_isValidAttribute` / `regexp.ts` / URL）

范围：`DOMPurify/src/purify.ts`（`:2110-2214`、`:2257-2285`、`:2332-2349`、`:2363-2509`）、`DOMPurify/src/regexp.ts`、`DOMPurify/src/attrs.ts`、`DOMPurify/src/config.ts`、`whatwg/url/url.bs`（`:2255-2292`、`:3234-3248`）、`OWASP/cheatsheets/DOM_based_XSS_Prevention_Cheat_Sheet.md`（`:77-112`、`:217-231`、`:409-413`）。行号对应 [上游原文](../上游原文/README.md) 固定提交。

## 1. 核心原则：先规范化，再按上下文白名单判定

OWASP 规则 #2 要求“在 HTML 属性子上下文前做 JavaScript 转义”（`DOM_based_XSS_Prevention_Cheat_Sheet.md:77-112`），规则 #5 要求“在 URL 属性子上下文前先 URL 编码再 JavaScript 转义”（`:217-231`），指南 #7 提醒 URL 编码要注意字符集问题（`:409-413`）。

DOMPurify 在属性层采用另一条等价但更可审计的路径：**不依赖对原始字符串做转义，而对解析后的 DOM 属性值做「规范化 → 白名单」判定**。规范侧，`url/url.bs:2255-2292` 定义 URL parser 与 basic URL parser；`:3234-3248` 的 note 明确说明 `data:` 与 `javascript:` 把数据放在 scheme 之后，并由消费规范决定是否百分号解码，且 HTML 对 `javascript:` URL 的 fragment 做完整百分号解码，使 `javascript://example.com/%0Aalert(1)` 变为注释加语句。因此**对 `javascript:` 字面量做黑名单注定脆弱**。

## 2. `regexp.ts` 关键表达式逐条

| 行号 | 常量 | 含义与安全作用 |
| --- | --- | --- |
| `:3-9` | `MUSTACHE_EXPR`、`ERB_EXPR`、`TMPLIT_EXPR`、`TMPL_MARKER`、`TMPL_MARKER_TRAILING` | `SAFE_FOR_TEMPLATES` 模式用于剥离 `{{ }}`、`<% %>`、`${ }`；`TMPL_MARKER_TRAILING` 处理跨文本节点边界的尾部标记 |
| `:10-13` | `NON_WHITESPACE`、`NUL`、`DATA_ATTR`、`ARIA_ATTR` | `data-*` 与 `aria-*` 命名规则；NUL 与空白正则供属性值规范化使用 |
| `:14-16` | `IS_ALLOWED_URI` | 协议正则：直接列出 `http/https/ftp/ftps/mailto/tel/callto/sms/cid/xmpp/matrix`，并以“首字符非 `[a-z]`”或“scheme 字符后紧跟非 `[a-z+.\-:]` 或行尾”放行相对 URL。该正则**不是穷尽 scheme 白名单**：相对路径分支会接受含数字等字符的 scheme（`custom1:payload` → `custom` + 非 scheme 字符 `1`，正则返回 `true`，而 `new URL('custom1:payload').protocol` 为 `custom1:`），详见下方注意（原式见代码块） |
| `:17` | `IS_SCRIPT_OR_DATA` | `/^(?:\w+script\|data):/i`：仅用于 `ALLOW_UNKNOWN_PROTOCOLS` 分支，拒绝 `*script:` 与 `data:` |

`regexp.ts:14-16` 原式：

```js
/^(?:(?:(?:f|ht)tps?|mailto|tel|callto|sms|cid|xmpp|matrix):|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))/i
```

注意：`IS_ALLOWED_URI` 只用于拦截明显的危险/未知协议，不是穷尽 scheme 允许列表。该正则会把 `custom1:payload` 判为匹配（scheme 字符段在数字 `1` 处停止，随后由 `[^a-z+.\-:]` 消耗 `1`），且 `_isValidAttribute` 在 `purify.ts:2185-2188` 直接返回 `true`，早于 `ALLOW_UNKNOWN_PROTOCOLS` 分支（`:2201-2209`）。若应用依赖穷尽协议白名单，必须用 WHATWG URL 解析后的 `protocol` 与显式允许集合比较，或提供严格锚定的 `ALLOWED_URI_REGEXP`。

| `:18-20` | `ATTR_WHITESPACE` | `/[\u0000-\u0020\u00A0\u1680\u180E\u2000-\u2029\u205F\u3000]/g`：涵盖 C0 控制字符、空格及 Unicode 空白，判定前先从值中全部删除 |
| `:22` | `CUSTOM_ELEMENT` | `/^[a-z][.\w]*(-[.\w]+)+$/i`：basic custom element 名称判定 |
| `:27-38` | `ELEMENT_MARKUP_PROBE`、`COMMENT_UNSAFE`、`FALLBACK_TAG_CLOSE`、`SELF_CLOSING_TAG`、`ATTR_VALUE_BREAKOUT`、`LEADING_WHITESPACE` | mXSS 与序列化重解析探针；`ATTR_VALUE_BREAKOUT` 匹配 `((--!?\|])>)\|<\/(style\|script\|title\|xmp\|textarea\|noscript\|iframe\|noembed\|noframes)`（表格中 `\|` 为转义管道符） |

## 3. `_isValidAttribute`（`purify.ts:2110-2214`）判定链

| 顺序 | 行号 | 判定 | 为什么是这个顺序 |
| --- | --- | --- | --- |
| 1 | `:2115-2118` | `FORBID_ATTR[lcName]` → `false` | 显式黑名单优先于一切扩展规则，包括 `ADD_ATTR` 谓词 |
| 2 | `:2120-2127` | `_isPatchLinkageAttribute` → `false` | 声明式局部更新在解析/连接时已展开，丢弃 linkage 防止在调用方上下文再次展开 |
| 3 | `:2129-2136` | `SANITIZE_DOM` 且 `id`/`name` 值命中 `document` 或 `formElement` → `false` | 阻断能通过 `document.<name>` / `form.<name>` 遮蔽内置属性的 DOM Clobbering |
| 4 | `:2138-2149` | `ALLOW_DATA_ATTR` + `DATA_ATTR`、`ALLOW_ARIA_ATTR` + `ARIA_ATTR` → `true` | 名称受正则约束，值按规范不进入 URI 解释 |
| 5 | `:2151-2176` | `ALLOWED_ATTR[lcName]` 或 `extraAttrCheck`；否则只允许满足 `CUSTOM_ELEMENT_HANDLING` 的自定义元素属性或 `is` 属性 | **注意**：自定义元素分支直接返回，跳过后续所有值检查（`:2154-2156` 注释明确说明），因此 `CUSTOM_ELEMENT_HANDLING` 是信任边界 |
| 6 | `:2178-2181` | `URI_SAFE_ATTRIBUTES[lcName]` → `true` | 集合由 `attrs.ts` 定义，表示“值不会作为 URL/脚本解释”；`ADD_URI_SAFE_ATTR` 可扩大它（`config.ts:32-35` 标注 XSS 风险） |
| 7 | `:2183-2188` | `compactValue = stringReplace(value, ATTR_WHITESPACE, '')`；`IS_ALLOWED_URI.test(compactValue)` → `true` | 删除全部空白和控制字符后再做协议白名单，覆盖 `java\nscript:`、`java\tscript:`、`java&#x09;script:`（解码后）等拆分 |
| 8 | `:2190-2199` | `src`/`xlink:href`/`href` 且非 `script` 标签、值以 `data:` 开头、`DATA_URI_TAGS[lcTag]` → `true` | 仅允许配置中列出的标签使用 `data:` URI（图像等），并显式排除 `script` 标签防动态 gadget |
| 9 | `:2201-2209` | `ALLOW_UNKNOWN_PROTOCOLS` 且 `!IS_SCRIPT_OR_DATA.test(compactValue)` → `true` | 非默认开关；依赖外部协议处理器语义 |
| 10 | `:2211-2213` | `return !value` | 其余情况只有空值安全 |

`URI_SAFE_ATTRIBUTES` 与 `DATA_URI_TAGS` 在 `DOMPurify/src/attrs.ts` 与 `tags.ts` 中定义；`attrs.ts:3-122` 为 HTML 属性白名单（`href` `:49`、`id` `:51`、`name` `:71`、`src` `:107`、`srcset` `:108`、`style` `:110`、`xmlns` `:121`），`:124` 起为 SVG 属性白名单。`config.ts:6-230` 给出所有可覆盖项及风险注释，其中 `ALLOWED_URI_REGEXP`（`:77-84`）、`ALLOW_UNKNOWN_PROTOCOLS`（`:47-51`）、`ADD_URI_SAFE_ATTR`（`:32-35`）、`CUSTOM_ELEMENT_HANDLING`（`:86-110`）是审计重点。

## 4. `_sanitizeAttributes`（`purify.ts:2363-2509`）与 hook 信任边界

1. `beforeSanitizeAttributes`（`:2368`）与 `uponSanitizeAttribute`（`:2425`）允许读写 `hookEvent.attrName`、`attrValue`、`keepAttr`、`forceKeepAttr`、`allowedAttributes`；`ALLOWED_ATTR` 在调用 hook 前 fork（`:2383-2388`），避免 hook 扩大共享数组影响后续调用。
2. `SANITIZE_NAMED_PROPS`（`:2431-2444`）对 `id`/`name` 加 `user-content-` 前缀（`:543`），方法是先 `_removeAttribute` 再在写回阶段重建，并精确回退 `DOMPurify.removed` 记录（`:2496-2498`）。
3. `_isUnsafeAttributeValue`（`:2448-2451`、`:2332-2349`）：`SAFE_FOR_XML` 下用 `ATTR_VALUE_BREAKOUT` 拒绝注释闭合与 raw-text 结束标签；另拒绝 `attributename` 含 `href`（防 SVG 动画 href，`GHSA-c6gr-qvv4-5v3f`）。
4. `forceKeepAttr`（`:2453-2456`）**直接 `continue`，跳过 `_isValidAttribute` 与后续自闭合检查**；`keepAttr === false`（`:2458-2462`）删除属性。因此任何业务自定义 `uponSanitizeAttribute` 若设置 `forceKeepAttr = true`，等于接管了 URI 校验责任。
5. `ALLOW_SELF_CLOSE_IN_ATTR`（`:483`、`:767`、`:2464-2471`，**默认 `true`**）仅当调用方显式设为 `false` 时才移除值中的 `/>`（jQuery 3.0 mXSS 变通，`config.ts:53-57`）；`SAFE_FOR_TEMPLATES`（`:2473-2476`）剥离模板表达式。
6. `_isValidAttribute`（`:2478-2482`）通过后，`_applyTrustedTypesToAttribute`（`:2484-2485`、`:2257-2285`）按 `trustedTypes.getAttributeType(lcTag, lcName)` 将值包装成 `TrustedHTML` 或 `TrustedScriptURL`；若值被改动则 `_setAttributeValue` 写回（`:2488-2499`），写回引入 clobbering 会移除元素（`:2287-2299`）。
7. `afterSanitizeAttributes`（`:2503`）后再次检查节点是否已被 hook 分离（`:2505-2508`）。

## 5. 上下文对照与审计落点

| 上下文 | 规范/OWASP 要求 | 本实现落点 | 审计建议 |
| --- | --- | --- | --- |
| HTML 属性 | OWASP 规则 #2（`:77-112`）：JS 转义并加引号 | `purify.ts:2363-2509`、`:2110-2214` | 检查 `hookEvent.forceKeepAttr`、`ADD_URI_SAFE_ATTR`、`FORBID_ATTR` |
| URL 属性 | OWASP 规则 #5（`:217-231`）；`url.bs:3234-3248` | `regexp.ts:14-20`、`purify.ts:2185-2209` | 不覆写 `ALLOWED_URI_REGEXP` 为宽松式；不开 `ALLOW_UNKNOWN_PROTOCOLS`；`data:` 仅保留必要 `DATA_URI_TAGS` |
| 事件处理器 / JS | OWASP 规则 #3（`:113-184`）：不进入执行上下文 | `attrs.ts` 白名单不含 `on*`；`_isValidAttribute` 值检查 | 确认 `ADD_ATTR`/`ALLOWED_ATTR` 未加入 `on*`；Trusted Types 下 `setAttribute` 需匹配 sink 类型 |
| 属性值重解析 | `regexp.ts:29-37`、`purify.ts:2332-2349` | `ATTR_VALUE_BREAKOUT`、`ALLOW_SELF_CLOSE_IN_ATTR` | 保持 `SAFE_FOR_XML = true`；若下游依赖旧 jQuery 缓和，显式设 `ALLOW_SELF_CLOSE_IN_ATTR = false`（默认 `true`，`:483`、`:767`） |
| 协议严格白名单 | `regexp.ts:14-16`、`purify.ts:2185-2188` | 默认正则匹配常见 scheme 与相对路径，但 `custom1:` 等含数字 scheme 也会通过 | 需要穷尽协议集合时用 `new URL(value).protocol` 与允许集合比较，或自定义严格 `ALLOWED_URI_REGEXP` |

一个值得追问的点：为什么 `IS_ALLOWED_URI` 用正则白名单而不是“不存在 `javascript:` 就算安全”？因为 `url.bs:3234-3248` 说明 scheme 后的数据语义由消费规范决定，空白、控制字符、实体解码和 `data:`/`javascript:` 的 opaque path 都可能改变最终解释；只有把可接受的 scheme 集合限死，并在规范化之后判定，才能让结论不依赖浏览器对各协议处理器的差异。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`cure53/DOMPurify` 提交 `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（3.5.2，`(MPL-2.0 OR Apache-2.0)`）、`whatwg/dom` `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111` 与 `whatwg/url` `a08ef586d5425254f5555838ab91ef80445b5843`（CC-BY-4.0，源码 BSD-3-Clause）、`w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a` 与 `w3c/webappsec-trusted-types` `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-23 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或运行 DOMPurify、未启动浏览器/jsdom、未构造载荷，结论以固定提交为准。
