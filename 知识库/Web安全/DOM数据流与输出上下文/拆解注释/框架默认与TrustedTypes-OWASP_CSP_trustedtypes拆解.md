# 逐段拆解：框架默认处理与 Trusted Types / CSP

范围：`OWASP/cheatsheets/DOM_based_XSS_Prevention_Cheat_Sheet.md`、`OWASP/cheatsheets/Content_Security_Policy_Cheat_Sheet.md`、`w3c/webappsec-csp/index.bs`、`w3c/webappsec-trusted-types/spec/index.bs`、`trusted-types/explainer.md`、`MDN/files/en-us/web/api/*`。行号对应 [上游原文](../上游原文/README.md) 固定提交。

## 1. OWASP 七条 DOM 输出规则：默认边界在哪里

`DOM_based_XSS_Prevention_Cheat_Sheet.md` 的核心问题是“数据进入 DOM 的哪个子上下文”。七条规则逐层收窄：

| 规则 | 行号 | 子上下文 | 要求 |
| --- | --- | --- | --- |
| RULE #1 | `:38-77` | 执行上下文中的 HTML 子上下文 | 先 HTML 转义再 JavaScript 转义；`:42-57` 点名 `document.write`、`innerHTML`、属性赋值等危险方法；`:58-76` 给出指南 |
| RULE #2 | `:77-112` | HTML 属性子上下文 | JavaScript 转义；`:85-112` 对比“SAFE but BROKEN”与“SAFE and FUNCTIONALLY CORRECT”示例，说明单纯编码可能破坏功能或留下引号逃逸 |
| RULE #3 | `:113-206` | 事件处理器与 JavaScript 代码子上下文 | 不把不可信数据放进执行上下文；`:184-206` 解释“HTML 编码的解除武装性质”——实体在 JS 解析前已解码 |
| RULE #4 | `:206-217` | CSS 属性子上下文 | JavaScript 转义；实际工程更推荐枚举白名单而非通用转义 |
| RULE #5 | `:217-231` | URL 属性子上下文 | 先 URL 编码再 JavaScript 转义，并校验协议 |
| RULE #6 | `:232-244` | DOM 构建 | 用 `document.createElement`、`setAttribute`、`appendChild` 等安全 API，不要用字符串拼接标记 |
| RULE #7 | `:244-262` | 修复既有 DOM XSS | 定位 sink 并按上下文修复，而不是全局套一层转义 |

十条指南（`:262-444`）进一步明确默认处理范围：不可信数据只当显示文本（GUIDELINE #1，`:268`）、模板化 JS 中用带引号字符串并 JS 编码（#2，`:272`）、用安全 DOM API（#3，`:280`）、避免 HTML 渲染方法（#4，`:290`）、避免隐式 `eval`（#5，`:299`）、仅在表达式右侧使用不可信数据（#6，`:399`）、URL 编码注意字符集（#7，`:409`）、限制 `object[x]` 属性访问（#8，`:413`）、HTML 清洗与 JS 执行分离（#9，`:434`）、不用 `eval` 解析 JSON（#10，`:438`）。

常见误区节（`:445-561`）值得逐条对照：`Complex Contexts`（`:447-484`）、`Inconsistencies of Encoding Libraries`（`:485-500`）、`Encoding Misconceptions`（`:501-533`）、`Usually Safe Methods`（`:534-548`）、`Detect DOM XSS using variant analysis`（`:549-561`）。这解释了为什么“框架默认转义”无法一刀切：同一份数据可能在模板插值、属性、URL、内联脚本、DOM 改写之间多次换上下文，且不同编码库对 `'`、`` ` ``、`/`、`<`、`>` 的覆盖范围并不一致。

## 2. Trusted Types：把 sink 的入参从字符串变成类型

`trusted-types/explainer.md` 从问题定义（`:3-27`）、Trusted Types 概述（`:62-93`）、Policies 与默认策略（`:94-190`）、`javascript:` URLs（`:192-215`）、DOM Sinks 清单（`:216-291`）到采用路径（`:292`）完整给出设计动机。

规范正文 `trusted-types/spec/index.bs` 的关键机制：

| 条款 | 行号 | 内容 |
| --- | --- | --- |
| `TrustedType` 联合类型 | `:1678` | `TrustedHTML`、`TrustedScript`、`TrustedScriptURL` |
| Enforcement for scripts / Slot value verification | `:1699-1767` | 脚本槽位与属性槽位的受信值校验，含 parser 设置槽位与运行期赋值 |
| `require-trusted-types-for` | `:1770-1827` | CSP 指令，语法 `Content-Security-Policy: require-trusted-types-for 'script'`（`:1795`）；违规时阻止进入 sink |
| `trusted-types` | `:1828-1885` | 限制允许创建的策略名；`:1849` 示例 `require-trusted-types-for 'script'; trusted-types one two`；`:1858` 允许所有策略名；`:1865` `trusted-types 'none'` 禁止创建策略 |
| `Does sink type require trusted types?` / `Should sink type mismatch violation be blocked?` | `:1886-1934` | 逐条策略判定 sink 是否需要强制类型、类型不匹配是否阻断 |
| Security Considerations | `:1975-2046` | `:1985` 跨文档向量、`:2011` **script gadgets**、`:2024` 策略设计最佳实践；`:2042-2044` 提醒 `createParserOptions` 与 `DOMParser` 组合风险 |

与 MDN 的对应：`element/innerhtml/index.md:53-70`、`domparser/parsefromstring/index.md:75-89`、`document/write/index.md:81-88` 都明确写出 Trusted Types 要求；`window/postmessage/index.md:73-80` 则列出跨源消息的安全关注点（`targetOrigin` 与 `event.origin`）。

**责任边界**：Trusted Types 保证的是「只有经策略创建的对象能进入 sink」，不保证策略内容安全。若策略写成 `createHTML: s => s`，则只是把普通字符串包装成 `TrustedHTML`，防护为零；正确做法是在 `createHTML` 内调用 sanitizer（如 `DOMPurify.sanitize`），并用 `trusted-types <policy>` 把策略名收窄到最小集合，同时注意 `spec/index.bs:2011-2041` 的 script gadgets 风险。

## 3. CSP：执行层兜底与严格策略

`w3c/webappsec-csp/index.bs` 提供规范侧依据：
- Source Lists 与关键字（`:642-731`）：`'self'`、`'unsafe-inline'`、`'unsafe-eval'`、`'strict-dynamic'`、`'unsafe-hashes'`、`'wasm-unsafe-eval'`、`'trusted-types-eval'`（`:694-697`）。
- HTML integration / `should-block-inline`（`:1146-1282`）：对 `script`、`script attribute`、`style`、`style attribute` 的内联行为判定（`:1232-1242`）。
- ECMAScript integration / `can compile strings`（`:1483-1560`）：`eval`/`Function` 类执行与 `script-src` / `'trusted-types-eval'` 的关系。

`OWASP/cheatsheets/Content_Security_Policy_Cheat_Sheet.md` 给出部署视角：XSS 防御的四类约束（`:11-67`：限制内联脚本、远程脚本、不安全 JS、表单与对象提交）、纵深防御（`:74-81`）、策略投递（`:82-126`：Header 优先、Report-Only 与 `<meta>` 的差别及 WARNING `:124-127`）、严格 CSP（`:128-197`：nonce、hash、`strict-dynamic` 与其 Warning `:166-169`、Note `:184-187`）、细粒度指令（`:198-266`）与示例策略（`:267`）。

**关键点**：CSP `script-src` 限制的是脚本加载与内联执行，不替你清理 HTML 标记；`require-trusted-types-for 'script'` 才管到 DOM sink 的字符串入参。两者与 sanitizer 分属不同层，不能互相替代。

## 4. 分层责任模型（回答“框架默认处理覆盖到哪里”）

| 层级 | 默认能做什么 | 默认做不到什么 | 证据 |
| --- | --- | --- | --- |
| 前端框架模板插值 | 常见默认在 HTML 文本上下文做转义 | 不覆盖 `innerHTML`/原始 HTML 出口、URL/JS/CSS 子上下文、DOM 后续改写 | `OWASP/.../DOM_based_XSS_Prevention_Cheat_Sheet.md:38-77`、`:447-533` |
| 安全 DOM API | `textContent`/`createElement`/`appendChild` 不触发 HTML 解析 | `setAttribute('href', ...)` 仍按 URL 解释；`setAttribute('onclick', ...)` 仍会执行 | `dom/dom.bs:4907-4930`；OWASP RULE #2/#5 |
| DOMPurify | 标签/属性/命名空间白名单、URI 规范化、mXSS 与 Clobbering 防护、hooks | 清洗后再解析、自定义 hook `forceKeepAttr`、业务模板二次解释、CSS 细粒度语义 | `DOMPurify/src/purify.ts:1813-1858`、`:2110-2214`、`:2453-2456`、`:2903` |
| Trusted Types | sink 类型强制、策略名白名单 | 策略内容正确性、script gadgets、DOM Clobbering 链 | `trusted-types/spec/index.bs:1768-1865`、`:1975-2046` |
| CSP | 限制内联/远程脚本与 eval、`Report-Only` 观测 | 不清理 HTML 标记；`unsafe-inline` 仅在缺少有效 nonce/hash（或旧浏览器不支持 CSP2/3 覆盖行为）时才使内联防护失效 | `csp/index.bs:642-731`、`:1232-1282`、`:4385-4390`、`:5021-5027`；`Content_Security_Policy_Cheat_Sheet.md:11-67`、`:136-197` |

## 5. 审计落点

1. 在前端代码中先定位「原始 HTML 出口」（`innerHTML`、`outerHTML`、`insertAdjacentHTML`、`dangerouslySetInnerHTML`、`v-html`、`srcdoc`），再往上追溯数据来源与中间是否经过 sanitizer；不要只看模板插值是否默认转义。
2. 检查 `TrustedTypePolicy` 的 `createHTML` 实现：应调用 sanitizer 且不得递归调用 `DOMPurify.sanitize`（`DOMPurify/src/purify.ts:341-348` 对 `createScriptURL` 的递归问题有明确注释）。
3. 检查 CSP 是否至少含 `require-trusted-types-for 'script'` 与受限 `trusted-types <policy>`；若 `script-src` 仍含 `'unsafe-inline'`，确认是否存在有效 `nonce-source` 或 `hash-source`：CSP2/3 中任一匹配的 nonce/hash 会使 `'unsafe-inline'` 被忽略（`csp/index.bs:4385-4390`），兼容策略可同时写出二者（`:5021-5027`）；仅在没有有效 nonce/hash 或浏览器不支持该覆盖行为时内联防护才失效。
4. 用 `Content-Security-Policy-Report-Only` 与 Trusted Types 违规报告先做观测，再切换强制模式；把违规样本当作“未覆盖的输出上下文”清单回填到审计映射。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`cure53/DOMPurify` 提交 `ee0e09626b3cc0ecfec8ea426044fe8ceeb0c58f`（3.5.2，`(MPL-2.0 OR Apache-2.0)`）、`whatwg/dom` `b86566b9cb3a6bd21feaf0ebc9e8c61a78f68111` 与 `whatwg/url` `a08ef586d5425254f5555838ab91ef80445b5843`（CC-BY-4.0，源码 BSD-3-Clause）、`w3c/webappsec-csp` `a204fd8e7dbc8455d5efa43bbffde063aff04e4a` 与 `w3c/webappsec-trusted-types` `afcdd4634f6c85056e9c5f39fc1fe75486ea2bc5`（W3C Software and Document License）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-23 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或运行 DOMPurify、未启动浏览器/jsdom、未构造载荷，结论以固定提交为准。
