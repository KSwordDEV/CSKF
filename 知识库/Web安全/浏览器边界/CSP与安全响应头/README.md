# CSP 与安全响应头绕过（R-AUDIT-11）

## 标题与范围

本文围绕 Content Security Policy（CSP）与浏览器安全响应头，拆解策略解析与生效优先级、`nonce`/`hash`/`'strict-dynamic'` 的版本差异与绕过条件、白名单/JSONP/base-uri 信任链、安全头缺失/重复/冲突/位置错误、`Connection` 跳一跳头剥离，以及在授权环境中可复核的验证方法。仅用于自有应用与隔离靶场，不对第三方站点投递执行型 XSS 载荷或诱导管理员提交 HSTS preload。

证据状态：**静态摘录**。上游 Google `csp-evaluator` 6 个 TypeScript 文件（Apache-2.0）与 OWASP WSTG 3 个章节（CC BY-SA 4.0）已原样归档于 [上游原文/](上游原文/README.md)，哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。非 MIT 上游均**独立归档，不并入自写 MIT 内容**。未在本机安装或运行 `csp-evaluator`，也未启动 Chrome/Firefox/Safari 多版本浏览器实测矩阵，涉及浏览器版本行为的表述区分「上游源码推导」与「待浏览器实测项」。

可复用库内材料：浏览器权限、混合内容与沙箱文档见 [MDN浏览器安全/README.md](../MDN浏览器安全/README.md)；DOM 注入点与输出上下文见 [DOM数据流与输出上下文/README.md](../../DOM数据流与输出上下文/README.md)；HTTP 头补充速查可参阅已归档 [HTTP_Headers_Cheat_Sheet.md](../../缓存与CDN/缓存投毒与欺骗/上游原文/CheatSheetSeries/HTTP_Headers_Cheat_Sheet.md)。CSP 绕过通常是 XSS/HTML 注入的「缓解层失效」，不等于页面本身存在注入点——上游也强调这一点（[10-Content_Security_Policy.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md) 第 105 行）。

## 1. 先建立正确的判定模型

评估 CSP 要同时回答四个问题，缺一不可：

1. **是否强制执行**：只有 `Content-Security-Policy` 响应头（或合规位置的 `<meta http-equiv>`）才拦截；`Content-Security-Policy-Report-Only` 只记录不拦截（上游 [10-Content_Security_Policy.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md) 第 21–26 行、第 147–149 行）。
2. **对哪个 CSP 版本生效**：同一串策略在 CSP1（不支持 nonce/`strict-dynamic`）、CSP2（支持 nonce/hash、忽略 `unsafe-inline`）、CSP3（支持 `strict-dynamic`、`script-src-elem` 等）下有效内容不同。`csp-evaluator` 用 `getEffectiveCsp(cspVersion)` 显式建模这一差异。
3. **有效指令与回退指令是什么**：`script-src` 不存在时回退到 `default-src`，但 `base-uri`、`form-action`、`frame-ancestors` 不回退到 `default-src`。
4. **有没有注入点与 gadget**：策略存在 JSONP/CDN 域名、缺 `base-uri` 或允许 `data:` 只是「可被利用的策略条件」，最终是否执行攻击者 JS 还取决于页面是否有可控 HTML/属性注入点或可信脚本内部 gadget（上游第 92–105 行提醒将工具输出当起点而非漏洞证明）。

## 2. 机制与材料拆解

### 2.1 策略解析：分号、重复指令与单引号语法

来源：[parser.ts](上游原文/csp-evaluator/parser.ts) 与 [checks/parser_checks.ts](上游原文/csp-evaluator/checks/parser_checks.ts)。

- **分号切分与同名指令首条生效**：`CspParser.parse` 先 `unparsedCsp.split(';')`，再取 `directiveName = directiveParts[0].toLowerCase()`（第 50–57 行）；关键判断是第 62–64 行 `if (directiveName in this.csp.directives) { continue; }`——同一策略字符串里同名指令第二次及以后被忽略。多值内部也会去重（`directiveValues.includes` 判断，第 69–76 行）。因此「写两条 `script-src`，以为第二条更宽松会覆盖第一条」是错误预期：在同一 policy 内第一条赢；而多条独立 policy（多个 HTTP 头或多条 `<meta>`）则是叠加执行、交集收紧。
- **值归一化保留 nonce/hash 大小写**：`normalizeDirectiveValue`（`parser.ts` 第 91–98 行）只对 keyword 和 URL scheme 转小写，其他值原样保留。Nonce 是 Base64 大小写敏感串，把 nonce 值当普通 token 统一转小写会导致校验/匹配不一致；解析器在这里做对了，自写中间件校验若粗暴 lowercase 整条 CSP 则会破坏 nonce/hash。
- **三类高频语法错误直接把指令变成无效字符串**：
  - `checkUnknownDirective`（`parser_checks.ts` 第 36–58 行）识别未知指令，并单独提示指令名末尾多冒号（如 `script-src:`）。
  - `checkMissingSemicolon`（第 70–92 行）检查值里是否出现已知指令名——例如漏掉 `object-src 'none'` 前的分号，`object-src` 会被当成 `script-src` 的一个值而静默失效。上游示例（第 62–66 行）正是 `script-src foo.bar object-src 'none'`。
  - `checkInvalidKeyword`（第 103–150 行）抓漏掉单引号的关键字或伪 nonce/hash：`keywordsNoTicks`（去掉引号的 `unsafe-inline` 等）或值以 `nonce-`、`sha256-`/`sha384-`/`sha512-` 开头时直接报「Did you forget to surround ... with single-ticks?」（第 113–122 行）。`nonce-xxx` 没包单引号时它不会作为合法 nonce 生效，反而可能退化为一个主机名源表达式或无效 token。

### 2.2 nonce、hash 与浏览器版本忽略规则（`getEffectiveCsp`）

核心证据：[csp.ts](上游原文/csp-evaluator/csp.ts) 第 83–155 行，`getEffectiveCsp` 只处理 `script-src`、`script-src-attr`、`script-src-elem` 三个有效指令对应的解析结果：

- **CSP2+ 存在脚本 nonce 或 hash 时忽略 `'unsafe-inline'`**：第 93–106 行判断 `policyHasScriptNonces(directive) || policyHasScriptHashes(directive)` 且 `cspVersion >= Version.CSP2` 时，从有效策略移除 `'unsafe-inline'` 并生成 `unsafe-inline is ignored if a nonce or a hash is present. (CSP2 and above)` 的 `IGNORED` 提示。
  - 攻防含义：看到策略里同时有 `'unsafe-inline'` 和 `'nonce-...'`，**不能直接报 XSS 可利用**——在不支持 nonce 的现代旧版以外（CSP2+）`'unsafe-inline'` 被忽略；但反过来，**CSP1 浏览器**的行为正好相反。
- **CSP1 浏览器反向忽略 nonce 与 hash**：第 107–114 行 `else` 分支在 `cspVersion < Version.CSP2` 时删除所有以 `'nonce-` 或 `'sha` 开头的值（注释 `remove nonces and hashes (not supported in CSP < v2)`）。此时如果策略里写了回退用的 `'unsafe-inline'`（见下），CSP1 浏览器会放行内联脚本；如果不写回退，CSP1 浏览器会连正常脚本也阻断。这就是为什么不能拿现代浏览器一次拦截成功推断所有客户端都安全，也不能看到策略带 `'unsafe-inline'` 就脱离版本断言现代浏览器受影响。
- **`strict-dynamic` 在 CSP3 与旧浏览器的分叉**：`csp.ts` 第 117–138 行：
  - `cspVersion >= Version.CSP3` 且 `policyHasStrictDynamic`：移除 host-source、scheme-source 以及 `'self'` 和 `'unsafe-inline'`（代码判断 `!value.startsWith('\'') || value === Keyword.SELF || value === Keyword.UNSAFE_INLINE`，第 125–127 行；注意 `'nonce-...'`、`'sha256-...'` 等以单引号开头且不属于 `'self'`/`'unsafe-inline'` 的项被保留），日志说明「Because of strict-dynamic this entry is ignored in CSP3 and above」。
  - `cspVersion < Version.CSP3`：只移除 `'strict-dynamic'` 本身（第 135–137 行），策略回退到剩下的白名单和 nonce/hash。
  - **绕过前提**：在支持 `'strict-dynamic'` 的浏览器里，`'nonce-<N>'` 脚本动态加载的外部脚本也会被信任（信任沿 DOM `script` 节点加载链传播，上游 WSTG 第 59–63 行：「trust propagates from nonce- or hash-based scripts」，并警告「If a trusted script loads attacker-controlled resources, the protection may be weakened」，第 133–135 行）。若被 nonce 放行的业务脚本根据 `location.hash`、URL 参数或 DOM 属性拼接加载另一个脚本 URL，攻击者就能让受信任脚本替自己加载攻击者代码——这在 CSP3 下连白名单域名都不能限制它，因为白名单已被 `strict-dynamic` 忽略。在旧浏览器里，若回退白名单写了 `https:` 或 `*.cdn.com` 等宽域，又会被回退白名单里的 JSONP/用户内容绕过。
- **CSP3 专属指令在 `<CSP3` 被整体删掉**：`csp.ts` 第 141–152 行删除 `report-to`、`worker-src`、`manifest-src`、`trusted-types`、`require-trusted-types-for`、`script-src-attr`、`script-src-elem`、`style-src-attr`、`style-src-elem`。含义：`script-src-elem` 里单独写的严格限制在 CSP2 浏览器不生效，而 `script-src` 回退若更宽则成为 CSP2 实际边界；`require-trusted-types-for` 同理只在支持它的浏览器生效。

`strict-dynamic` 配置检查侧补充（[strictcsp_checks.ts](上游原文/csp-evaluator/checks/strictcsp_checks.ts)）：

- `checkStrictDynamic`（第 43–60 行）：策略含 host/scheme 白名单但没有 `'strict-dynamic'` 时给出建议——白名单常被绕过。
- `checkStrictDynamicNotStandalone`（第 71–86 行）：有 `'strict-dynamic'` 但无脚本 nonce/hash 时报 `'strict-dynamic' without a CSP nonce/hash will block all scripts.`——单独加 `strict-dynamic` 不提供放行入口，只会把正常脚本一起拦掉。
- 向后兼容回退（第 99–152 行）：`checkUnsafeInlineFallback` 建议在策略含 nonce/hash 时附 `'unsafe-inline'`（因为新浏览器忽略它）；`checkAllowlistFallback` 建议在 `'strict-dynamic'` 下保留 `https:`、`http:` 或 `*`（第 141–149 行，检查值是否在 `['http:', 'https:', '*']` 或含 `.`）作为旧浏览器回退。**安全审计时必须同时看回退项本身**：回退存在让旧浏览器不坏，但回退写成 `https:` 或 `*` 意味着旧浏览器策略极宽；注意第 142–143 行 `checkAllowlistFallback` 只看是否「已存在任意含 `.` 的值」就视为已有 allowlist，因此工具不报 `ALLOWLIST_FALLBACK` 不代表回退范围足够窄或足够宽，必须人工看具体域名。

### 2.3 nonce 与 hash 自身的失效条件

- **长度与字符集**：`checkNonceLength`（[security_checks.ts](上游原文/csp-evaluator/checks/security_checks.ts) 第 522–552 行）用 `^'nonce-(.+)'$` 提取值，长度 `< 8` 报 MEDIUM `Nonces should be at least 8 characters long.`，且用 `isNonce(value, true)` 校验 Base64 字符集（`STRICT_NONCE_PATTERN` 在 `csp.ts` 第 378–379 行：`^'nonce-[a-zA-Z0-9+/_-]+[=]{0,2}'$`，注意包含 URL-safe 的 `-`/`_`）。8 字符只是静态检查最低下限；生产应按密码学随机数（如 128 bit 熵）生成。
- **复用与可预测**：WSTG [10-Content_Security_Policy.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md) 第 49–50、129–131 行要求确认 nonce 密码学随机、每响应重生成、不跨响应复用。若服务端把同一个 nonce 缓存给所有页面、或嵌进静态 HTML 缓存页（CDN 把带 nonce 的 HTML 缓存后发给所有访客），攻击者只需先请求一次页面读出当前 nonce，再把它写进注入标签即可在缓存有效期内绕过。与 `action-handler`/HTML 缓存头配合核对：带按请求生成 nonce 的 HTML 响应不应被共享缓存原样复用。
- **hash 的精确性与 gadget**：上游 WSTG 第 53–57 行指出 hash 必须匹配内联脚本/样式**包括空白字符**的精确内容（改一个空格就失配），并定义了 hash gadget——「an existing, hash-allowlisted inline script that can be reused or whose behavior can be influenced (e.g. via a DOM sink) to execute attacker logic without needing a new hash」。例如被 hash 放行的内联脚本读取 URL hash 参数再 `eval` 或写入 `innerHTML`，攻击者无需新 hash 即可借它的执行权限运行逻辑。
- **`'unsafe-hashes'` 的边界扩张**：WSTG 第 35 行与 `security_checks.ts` 第 73–77 行（报 MEDIUM_MAYBE 而非 HIGH）说明：默认 hash 只放行内联 `<script>`/`<style>` 块，`'unsafe-hashes'` 额外让匹配的 hash 能放行内联事件处理器（`onclick` 等）和 `style` 属性。审计时不能只数 hash 个数，必须确认每个被允许的 hash 对应的字符串是不是攻击者能通过 DOM 属性触发的短事件片段；同时 `'unsafe-hashes'` 并不放行普通未哈希的内联脚本。
- **`checkScriptUnsafeInline` 的入参陷阱**：`security_checks.ts` 第 45–58 行注释明确写了「unsafe-inline is ignored in the presence of a nonce or a hash. This check does not account for this and therefore the effectiveCsp needs to be passed.」若二次开发或自写脚本把原始 `parsedCsp` 而不是 `getEffectiveCsp` 结果传给 `checkScriptUnsafeInline`，会对「nonce + unsafe-inline 回退」策略误报高危。同理检查 `script-src-attr`/`script-src-elem` 时 `getEffectiveDirective`（`csp.ts` 第 164–185 行）先回退到 `script-src`，再对 `FETCH_DIRECTIVES` 回退到 `default-src`。

### 2.4 指令回退、`base-uri` 与非脚本指令缺口

- **`default-src` 只兜底 fetch 指令**：`csp.ts` 第 164–185 行 `getEffectiveDirective` 只有在指令属于 `FETCH_DIRECTIVES` 时才返回 `DEFAULT_SRC`。WSTG 第 41 行写得很直白：缺失 `object-src` 只有在 `default-src` 也没限制它时才算缺口（`object-src`、`script-src` 等 fetch 指令会回退到 `default-src`），而 **`base-uri`、`form-action`、`frame-ancestors` 不回退到 `default-src`**，所以 `default-src 'none'` 单独一条并不能保护这三项。审计脚本若把「缺 `object-src`」一律判漏洞，遇到 `default-src 'self'` 就是误报。
- **缺 `base-uri` 与 nonce/hash CSP 的组合绕过**：`checkMultipleMissingBaseUriDirective`（[security_checks.ts](上游原文/csp-evaluator/checks/security_checks.ts) 第 221–239 行）在策略「有脚本 nonce，或同时有脚本 hash 与 `strict-dynamic`」且无 `base-uri` 时给出 HIGH：说明「Missing base-uri allows the injection of base tags. They can be used to set the base URL for all relative (script) URLs to an attacker controlled domain」。机制是：nonce/`strict-dynamic` 放行的是页面里的脚本加载行为，如果攻击者能注入 `<base href="https://<攻击者主机>/">`（或改变相对路径解析基准），带 nonce 的 `<script src="/static/app.js">` 会被浏览器解析成从攻击者域加载——脚本节点携带合法 nonce，于是 CSP 放行它。因此 WSTG 第 139–145、160–163 行建议显式设置 `base-uri 'none'`（或 `'self'`）、`object-src 'none'` 和 `frame-ancestors`。
- **白名单、通配符与 scheme 细节**：WSTG 第 33–39、121–127 行给出精确边界：
  - 裸 `*` 在 HTTP(S) 页面匹配任意 `http:`/`https:`，但不匹配 `data:` 或 `blob:`（它们只有显式列出才匹配）；`https://*` 对 HTTPS 加载与 `*` 一样宽，而 `*.cdn.com` 匹配子域**不匹配裸域 `cdn.com`**。
  - `connect-src` 中的 WebSocket scheme 要单独看：`https://*` 不覆盖 `wss:`，但 `wss:`、`wss://*` 或 `ws:` 可放行任意主机的 WebSocket 连接——数据外发审计不能只看 `https://`。
  - 白名单域若托管 JSONP 或用户上传内容，就成了脚本执行跳板（第 121–123 行）；CSP 允许某域下所有路径时，无法只按「目录」隔离可信脚本（CSP 3 的 path 匹配有严格限制且带查询/重定向时常常失效，本库未展开规范条款，标记「写卡时核对」）。

### 2.5 白名单与 JSONP 绕过：不是所有条目在任何策略下都成立

来源：[jsonp.ts](上游原文/csp-evaluator/allowlist_bypasses/jsonp.ts) 与 [security_checks.ts](上游原文/csp-evaluator/checks/security_checks.ts)。

- `jsonp.ts` 维护两个不同性质的列表：
  - `NEEDS_EVAL`（第 30–35 行）注释「Some JSONP-like bypasses only work if the CSP allows 'eval()'」，列出的域名若策略不允许 `'unsafe-eval'`，这一类绕过路径就不成立（例如某些域名下的脚本依赖动态代码求值）。审计看到工具命中某域时，必须连带检查 `'unsafe-eval'` 是否在有效策略里。
  - `URLS`（第 45–75 行起）列出常见可 JSONP/回调注入的路径（含 `suggest.taobao.com`、`translate.google.com`、Google Analytics/DoubleClick 等条目），但其上方注释（第 40–44 行）明确：「Only most common paths are listed here. Hence there might still be other paths on these domains that would allow a bypass.」所以 `URLS` 没收录的路径不代表该域绝对安全，收录了也不代表目标上下文可注入 `<script src>`。
- 验证边界：白名单匹配结果只说明「浏览器策略层允许从这个 URL 加载脚本」，还需要页面存在能把攻击者控制的 URL 放进 `<script src>` 的注入点，且回调参数确实被服务端未过滤地反射为可执行 JS（例如 `?callback=<表达式>` 而非被强制标识符过滤）。验证时只用靶场自建的 JSONP 模拟端点或自有测试域，不要向真实第三方 CDN/统计域发送注入回调。

### 2.6 Trusted Types、`<meta>` CSP 与报告通道

来源：WSTG [10-Content_Security_Policy.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md)。

- **Trusted Types 强制与命名空间**（第 65–73 行）：声明 `trusted-types policyA` 只限制允许创建的 policy 名字，真正强制 DOM sink 接收 `TrustedHTML`/`TrustedScript`/`TrustedScriptURL` 的是 `require-trusted-types-for 'script'`（第 69 行）。若命名策略 `createHTML` 实现是透传（直接返回输入字符串）、或策略写了 `trusted-types *` / 允许过宽的 `default` policy（第 70–71 行），DOM XSS 防护形同虚设。Trusted Types 也不防服务端模板拼 HTML 的 markup 注入（第 72–73 行）。
- **`<meta>` 交付的边界**：第 25–26 行指出 HTTP 头优先，`<meta>` CSP 不支持 `frame-ancestors`、`report-uri`、`report-to`、`sandbox`。进一步核对（补写澄清，供浏览器实测确认）：上游 [12-Additional_Browser_Security_Controls.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/12-Additional_Browser_Security_Controls.md) 第 40 行与第 114–117 行使用了「META tag value might override ... HTTP header」「HTTP header ... not inadvertently overridden by the META tag」的措辞。按 CSP 规范的多策略处理模型，多个 CSP 是**叠加强制（任一策略阻断即阻断）**，松散 `<meta>` 不会把 HTTP 头里的 `script-src 'none'` 放宽成可执行；真正会造成安全错觉的是三种情况：① `<meta>` 插在已被注入或已加载的脚本之后才出现，浏览器不会追溯拦截之前的资源；② `<meta>` 写了 `frame-ancestors`/`sandbox` 等 meta 不支持指令而运维误以为生效；③ 测试者只查 DOM 里存在 `<meta http-equiv="Content-Security-Policy">` 就判有 CSP，没区分响应头与 meta 的指令能力。因此报告时应写「meta 不能替代 header 承载这些指令，双写也不会放宽 header 策略（多策略合并的具体表现以目标浏览器实测核对）」，不照抄「meta 会覆盖 header 使其失效」的字面误读。
- **`report-to` 静默丢报告与隐私面**：第 75–90 行指出 `report-to` 引用的组名必须匹配 `Reporting-Endpoints`（或旧 `Report-To` 头）声明的 endpoint，否则「violations are silently dropped」（第 89 行）；`report-uri` 与 `report-to` 并存时应指向等价目的地。报告内容本身也可能泄露敏感 URL 查询串（`blocked-uri`/`document-uri` 带 token），且上报端点若缺限流可被报告洪泛打满（第 79–81 行）。

### 2.7 安全响应头缺失、冲突与位置错误

来源：[12-Additional_Browser_Security_Controls.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/12-Additional_Browser_Security_Controls.md)。

- **头清单与各自职责**（第 18–30 行）：
  - `X-Frame-Options`（XFO）与 CSP `frame-ancestors` 防点击劫持。现代浏览器优先用 `frame-ancestors`；`X-Frame-Options: ALLOW-FROM ...` 不被现代浏览器支持（第 77 行），应改用 `frame-ancestors`。
  - `X-Content-Type-Options: nosniff` 阻止 MIME 嗅探（配合脚本/样式响应正确 `Content-Type` 才有意义；nosniff 本身不是 XSS 修复）。
  - `Referrer-Policy`（推荐值参考 `strict-origin-when-cross-origin` 或更严，第 66–74 行）控制跨源 Referer 泄露，防重置 token 等敏感 query 外发；`unsafe-url` 属于宽松反例（第 89 行）。
  - `Permissions-Policy`（如 `geolocation=(), camera=(), microphone=()`）限制浏览器 API 能力；`Clear-Site-Data: "cache","cookies","storage"` 只在登出或敏感状态切换端点发送（第 27、78 行），若在普通静态页或跳转链上误发会反复清空用户会话/存储，属于「配置存在但业务受损」的反例。
  - `Cross-Origin-Opener-Policy: same-origin`（COOP）与 `Cross-Origin-Embedder-Policy: require-corp`（COEP）组合才是跨源隔离前提（第 26 行）；单独加 COEP `require-corp` 会导致未带 CORP/CORS 头的第三方图片/脚本被阻断加载，部署前必须在 `Report-Only`（COEP 支持 `report-to` 观察的阶段）或靶场核对依赖资源。
- **废弃头不应再当防护计入覆盖率**：`X-XSS-Protection` 已废弃，现代浏览器禁用或移除，旧浏览器里它自身还可能引入 XSS（第 30 行）；HPKP（`Public-Key-Pins`）已废弃（第 30、38 行）。看到这两个头不能判定「有 XSS/证书保护」，反而应列入清理项。
- **缺失/配置错误的五种通用形态**（第 32–41 行）：
  1. 空值：头存在但值为空，可能被浏览器忽略（具体某指令空值的解析行为按浏览器核对）。
  2. 拼写错误：头名或值拼错直接不被识别。
  3. 过宽：通配或 `ALLOW-FROM` 失效值让防护空转。
  4. 重复冲突头：同名头发两次且值不同（例如两层反向代理各 `add_header` 一次），浏览器行为不一致或只处理特定一个（第 37 行「can lead to unpredictable browser behavior, potentially disabling the security measures entirely」）。多 CSP 头叠加是收紧，但 `X-Frame-Options`、`Strict-Transport-Security` 等非 CSP 重复头不能套用多 CSP 交集直觉，必须抓原始字节看重复顺序与浏览器实际行为。
  5. 位置与协议条件错误：HSTS 在明文 HTTP 响应里发送会被忽略（第 39 行，HSTS 章第 50 行再次确认），必须在终止 TLS 的外层 HTTPS 响应上返回。
- **`Connection` 跳一跳头剥离（安全头/身份头在反代链被剥掉）**：第 119–160 行解释了完整机制：当 `Connection` 头列出的头名属于 hop-by-hop（逐跳）语义时，遵守规则的中间代理会把这些头从转发请求里剥掉。若应用边缘依赖内部头（`X-Forwarded-For`、`X-Real-IP`、`X-Authenticated-User`）做 ACL 或身份传递，攻击者同时发送该头和 `Connection: close, <目标头名>`，代理剥掉后后端可能回退到直接对端地址或默认信任逻辑。上游给出两个测试示例（第 141–155 行）：`X-Forwarded-For: 203.0.113.10` 配 `Connection: close, X-Forwarded-For`（IP 属文档网段 203.0.113.0/24，可安全引用），以及 `X-Authenticated-User: victim_user` 配 `Connection: close, X-Authenticated-User`。安全表现是行为不变或代理直接 `400 Bad Request`（第 159–160 行）。注意上游第 132 行提到用 `/phpinfo`/`/debug`/`/env` 回显页侦察内部头，这也和源码/调试端点泄露面相连（库内另见案例与补丁方向材料）。

### 2.8 HSTS：TOFU、子域覆盖与 preload 回滚边界

来源：[06-HTTP_Strict_Transport_Security.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/06-HTTP_Strict_Transport_Security.md)。

- **TOFU 首访缺口**：第 44–50 行明确 HSTS 是 Trust On First Use——浏览器必须先见过某主机的 HTTPS 响应 HSTS 头才会强制后续 HTTPS；首次访问或 `max-age` 过期后的访问仍可能从 HTTP 开始并被拦截剥离。必须验证 `http://` 返回 `301/308` 跳到 HTTPS 等价 URL 且 HTTPS 响应带 HSTS；只有真正进入 Chromium HSTS preload list 才能彻底闭合首访窗口。
- **`max-age` 与 `includeSubDomains`**：第 33–35 行建议 `max-age` 至少 `31536000`（1 年）或提交 preload 时 `63072000`（2 年）；`max-age=0` 在非主动回滚场景要标记。`includeSubDomains` 的作用域跟随**发送头的主机**（`example.com` 覆盖 `mail.example.com`，而 `app.example.com` 只覆盖 `app.example.com` 以下），开启或加 preload 前必须抽查邮件、内部工具、staging 等所有子域 HTTPS 证书与服务可用，否则浏览器会把它们强跳到不可用的 HTTPS。注意：`includeSubDomains` 只能保护「发送 HSTS 的那个域的子树」，在 `app.<DOMAIN>` 上发 `includeSubDomains` 管不到兄弟节点 `api.<DOMAIN>`。
- **`preload` 指令本身无浏览器效果**：第 36–42 行强调「the `preload` directive itself has no browser effect; only actual list membership matters」，共享消费方是 Chrome、Firefox、Safari、Edge。要查预加载状态需查 `https://hstspreload.org/api/v2/status?domain=<DOMAIN>`（外网查询需授权与出网条件，离线库仅记录方法）；有 `preload` 指令但未进列表时确认是在途提交还是残留无效指令。
- **回滚难度与授权红线**：第 58–65 行指出提交 preload 是人工带外步骤，且列表随浏览器版本分发、从旧缓存浏览器移除可能耗时数月（「removal can take months」），应视为单向组织决策；**测试评估期间不得替目标提交 HSTS preload**。第 52 行还提醒 HSTS 会静默升级本机 `http://` 链接从而掩盖硬编码明文链接问题，不能把「页面上看跳转正常」当成链接已修好；`includeSubDomains`/HSTS 也不保护指向未加入 HSTS 的其他域名的混合内容。

## 3. 浏览器版本差异与验证方法（授权靶场）

### 3.1 静态分层验证（先跑工具模型，不碰目标）

用固定版本 `csp-evaluator`（按 [上游原文/csp-evaluator/](上游原文/csp-evaluator/) 中 `parser.ts`/`csp.ts` 逻辑另在隔离目录构建）分别输入 `Version.CSP1`、`Version.CSP2`、`Version.CSP3` 计算 `getEffectiveCsp` 与检查器输出，记录每个版本下：
1. `'unsafe-inline'` 是否被移除；nonce/hash 是否被移除；`'strict-dynamic'` 与白名单哪些项被移除。
2. `getEffectiveDirective('script-src-elem')`、`getEffectiveDirective('object-src')`、`getEffectiveDirective('base-uri')` 分别落到哪条指令。
3. `parser_checks` 是否报缺分号/无效 keyword；`base-uri` 是否缺失；nonce 长度/字符集与 `allowedOrigins`/白名单项。

### 3.2 动态浏览器验证矩阵（只对自有/授权站点）

上游 WSTG 给了 `curl` 检查与受控绕过方向（[10-Content_Security_Policy.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md) 第 92–101 行、 [12-Additional_Browser_Security_Controls.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/12-Additional_Browser_Security_Controls.md) 第 51–60 行）。建议矩阵：

| 核对维度 | 样本设置 | 观测与判定（只看现象，不提前假定） |
| --- | --- | --- |
| 策略投递方式 | ① 仅 HTTP `Content-Security-Policy`；② 仅 `Report-Only`；③ 仅 `<meta>`（放 `<head>` 最前）；④ `<meta>` 放在首段内联脚本之后；⑤ 双 HTTP 头冲突 | 用 Playwright/浏览器 DevTools 抓「原始响应头 + 实际生效文档策略（`document.querySelector` 不够，看 Security 面板与 violation 事件）+ 测试脚本是否真实执行副作用（如给 `window.__cspProbe = 1` 赋值）」 |
| 版本/引擎差异 | 现代 Chromium、Firefox、Safari（当前支持版本）；另在隔离虚拟机保留一个不支持 `strict-dynamic` 或仅 CSP1 的旧浏览器镜像 | 对比 `script-src 'nonce-<R>' 'strict-dynamic' https: 'unsafe-inline'` 在不同引擎下：带正确 nonce 的脚本是否执行、不带 nonce 的内联脚本是否执行、由 nonce 脚本动态插入的 `<script src="https://<测试CDN>/a.js">` 是否执行 |
| nonce 缓存复用 | 连续请求同一 URL（含带缓存层/无缓存层两种路径）20 次，对比 HTML 中的 `nonce="..."` | 若所有请求 nonce 相同或来自 CDN HIT 页面，判复用风险候选；同时确认新随机 nonce 不被共享缓存跨用户分发 |
| `base-uri` 基址劫持 | 在自有测试页的有注入点区域放入指向靶场另一端口/测试域的 `<base href="http://127.0.0.1:<PORT2>/">` | 观察带合法 nonce 的相对 `<script src="/probe.js">` 是否被请求到 `<PORT2>`；若 `base-uri 'none'` 生效应在请求发出前阻断 |
| 安全头逐跳核对 | 对 CDN -> WAF -> Nginx -> 应用 四层分别抓出口响应头 | 比较每层是否新增/覆盖/重复同一头；HSTS 是否只出现在内层源站而边缘缺失（HSTS 章第 54 行专门提醒确认头加在终止用户 TLS 的边缘） |
| `Connection` 剥离 | 在授权测试代理链上发送 `Connection: close, X-Test-Internal` 与 `X-Test-Internal: probe` | 后端回显收到的 `X-Test-Internal` 是否存在或代理是否直接返回 `400`；若代理未剥导致内部头透传，另查反代 `Connection` 头透传配置 |
| HSTS 首访与回滚 | 全新干净浏览器 profile 先访问 `http://<测试域>` | 观察第一跳是否为明文请求、HTTPS 响应是否带目标 `max-age` 与 `includeSubDomains`；全程只在本地 hosts/测试域做，绝不向公共 preload 列表提交 |

`curl` 快速核查模板（只读 GET/HEAD，输出头不落敏感 token）：

```bash
# 查看原始响应头（--http1.1 便于观察 Connection 头与重复头；不要用 -I 替代所有检查，部分后端对 HEAD 配置不同）
curl --http1.1 -sS -D - -o /dev/null "https://<DOMAIN>/"

# 检查明文 HTTP 首跳是否 301/308 到 HTTPS，以及 HTTPS 跳转目标是否带 HSTS
curl -sS -D - -o /dev/null "http://<DOMAIN>/"
curl -sS -D - -o /dev/null "http://127.0.0.1:<PORT>/admin" -H "Connection: close, X-Forwarded-For" -H "X-Forwarded-For: 198.51.100.23"
```

## 4. 检测观测与核对清单

### 4.1 信号与日志字段

| 观测源 | 关键字段（建议字段名，按现场采集映射） | 异常/攻击信号 | 误报边界与注意事项 |
| --- | --- | --- | --- |
| CSP Violation 上报（`report-uri`/`report-to` 接收端） | 时间戳、客户端标识哈希（脱敏）、`violated-directive`、`effective-directive`、`disposition`（`enforce`/`report`）、`blocked-uri`（去 query/fragment）、`document-uri`（去 query）、`source-file`、`line-number`、`sample`（按需脱敏/限长）、`status-code` | 大量来自同一内部 session 或同一罕见 `script-src` 违规的 `disposition: report` 与实际攻击路径重合；`blocked-uri` 出现陌生外部域或 `data:`；`require-trusted-types-for` 违规突增（DOM sink 被注入字符串） | 浏览器扩展（密码管理器、翻译插件）注入脚本常产生大量 CSP 违规，其 `blocked-uri`/`source-file` 带扩展 scheme 或陌生固定指纹，属于最常见误报源；爬虫不带 Cookie 预取页面触发 CORS/CSP 失败；`report` 模式下的违规本来就允许执行，不能把 `disposition: report` 当成攻击已被拦截；上报量本身可被恶意刷取（洪泛），需对上报端点限流 |
| 代理/访问日志安全头审计（离线或定期探测结果入库） | 目标 host、URL path、响应 `content-security-policy` 哈希/长度、`report-only` 存在布尔、重复安全头计数、`strict-transport-security` 值、`x-frame-options` 值、`x-content-type-options` 值 | 敏感业务路径突然从强制 CSP 变为 Report-Only；新部署版本响应多出重复的 `X-Frame-Options` 或 `Content-Security-Policy`；HTTPS 响应丢 HSTS | 灰度发布/canary 节点配置不同步、按 User-Agent 分流到旧版本、静态 CDN 资源与动态 HTML 头策略不同都会造成差异；静态图片/JS 文件不需要 `frame-ancestors`，按内容类型区分审计范围 |
| 边缘到后端请求头剥离监控（后端访问/审计日志） | 边缘看到的 `connection` 头原始值（长度受限）、后端收到的 `x-forwarded-for`/`x-authenticated-user` 是否存在及其与边缘计算值是否一致 | 请求带 `Connection` 含非 hop-by-hop 标准扩展 token（如自定义内部身份头名），且后端内部头消失或值与边缘写入值不符 | 客户端或代理正常发送 `Connection: close`/`keep-alive` 极常见，不能见到 `Connection` 就告警；只有当 `Connection` 的 token 列表包含非标准自定义内部头名时才可疑 |
| 配置静态扫描 / `csp-evaluator` 检查输出 | `rule_type`（如 `SCRIPT_UNSAFE_INLINE`、`MISSING_DIRECTIVES`）、`severity`、`directive`、`value`、解析所用 `cspVersion` | `SCRIPT_UNSAFE_INLINE` 在对应版本 `effectiveCsp` 上仍命中；`NONCE_LENGTH` <8；nonce 在 CDN 缓存页中出现 | 未先跑 `getEffectiveCsp` 就对原始策略跑 `checkScriptUnsafeInline` 会误报；`ALLOWLIST_FALLBACK`/`UNSAFE_INLINE_FALLBACK` 属于旧浏览器兼容提示（`Severity.STRICT_CSP`），不等于现代浏览器存在 XSS 漏洞；`jsonp.ts` 的 `URLS` 命中只代表白名单域上已知存在 JSONP 端点，未验证注入点前只算潜在条件 |

ATT&CK 映射（防御侧分类）：CSP 被绕过且页面注入点执行攻击者 JavaScript 时，脚本执行行为对应 `T1059.007`（Command and Scripting Interpreter: JavaScript）。CSP/安全头缺失本身不是攻击技术而是防护配置弱点，不要给「检测到 CSP 过宽」硬配攻击 technique；需要映射投递环节时再按具体入口核对或写「写卡时核对」。

### 4.2 核对清单

- [ ] 区分 `Content-Security-Policy` 与 `Content-Security-Policy-Report-Only`，确认敏感路由全部下发强制策略且没有被重复头意外覆盖。
- [ ] 用 `CspParser` 规则检查漏分号、末尾多冒号、漏单引号的 `nonce-`/`sha256-`/`unsafe-inline`、同名指令重复（首条生效导致第二条预期配置失效）。
- [ ] 分别在 CSP1/CSP2/CSP3 下计算 `getEffectiveCsp`，确认现代浏览器下 `'unsafe-inline'` 已因 nonce/hash 被忽略，旧浏览器回退路径（`'unsafe-inline'`、`https:`/`http:`/`*` 白名单）不过宽。
- [ ] nonce 每响应由 CSPRNG 生成（≥128 bit 熵，静态检查至少 ≥8 字符且 Base64 字符集），HTML 响应不被共享缓存跨请求复用 nonce。
- [ ] hash 来源确认无「hash gadget」（被放行内联脚本读取可控输入拼代码）；`unsafe-hashes` 对应的 hash 不指向攻击者可触发的通用事件片段。
- [ ] 检查 `script-src-attr`/`script-src-elem` 回退链：确认 `script-src` 或 `default-src` 本身不含允许内联/宽白名单的意外值。
- [ ] 使用 nonce 或 hash+`strict-dynamic` 时显式设置 `base-uri 'none'`（或 `'self'`）防 `<base>` 劫持相对脚本 URL；单独设置 `object-src 'none'`、`form-action`、`frame-ancestors`（不依赖 `default-src` 回退）。
- [ ] 不依赖 `trusted-types` 声明而不配 `require-trusted-types-for 'script'`；审计每个 Trusted Types policy 的 `createHTML`/`createScript` 实现无透传，禁 `trusted-types *` 或宽松 `default` policy。
- [ ] `<meta>` CSP 放在 `<head>` 前部，且不把 `frame-ancestors`/`sandbox`/`report-uri`/`report-to` 交给 `<meta>` 承载；理解多 CSP 叠加收紧而非「meta 放宽覆盖 header」。
- [ ] `report-to` 组名在 `Reporting-Endpoints` 头中有对应声明；`report-uri`/`report-to` 目的地一致；上报端点有限流、报告采集对 URL query 脱敏。
- [ ] 白名单逐域排查 JSONP、用户可控上传内容与解析器绕过；命中 `NEEDS_EVAL` 的绕过面额外核对 `'unsafe-eval'` 是否开启。
- [ ] 安全头无空值、拼写错误、同名冲突重复；移除废弃 `X-XSS-Protection`、`Public-Key-Pins` 与 `X-Frame-Options: ALLOW-FROM`；`Clear-Site-Data` 只在登出/敏感变更端点发送；COOP/COEP 与第三方资源 CORP/CORS 匹配。
- [ ] 反代链正确覆盖客户端 `Connection` 与内部 `X-Forwarded-*`/`X-Authenticated-User` 头，外部 `Connection: close, <内部头名>` 被 `400` 拒绝或干净剥离且后端只信任来自可信代理的身份头。
- [ ] HSTS 在终止用户 TLS 的 HTTPS 边缘响应下发，`max-age >= 31536000`；HTTP 首跳 301/308 到 HTTPS 等价 URL；开启 `includeSubDomains`/考虑 preload 前确认所有子域 HTTPS 可用，preload 提交由组织明确授权（评估人员不代交）。

## 5. 来源与许可

- **上游来源与固定版本**：
  - `google/csp-evaluator`，`https://github.com/google/csp-evaluator`，固定 commit `ad530f3ae5473f9e03c8bf500ee0ada8d9e9b822`（提交时间 `2026-05-26T05:52:14-07:00`），取得时间 2026-12-24；库内路径 `上游原文/csp-evaluator/`，许可 Apache License 2.0（`csp-evaluator/LICENSE`）。
  - `OWASP/wstg`，`https://github.com/OWASP/wstg`，固定 commit `9416755578669d3ba84bfcd95b88f32581debaa3`（提交时间 `2026-12-23T17:51:44-05:00`），取得时间 2026-12-24；库内路径 `上游原文/wstg/`，许可 CC BY-SA 4.0（`wstg/LICENSE`）。
  - 归档文件逐字节哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，文件角色说明见 [上游原文/README.md](上游原文/README.md)。
- **许可**：`csp-evaluator` 为 Apache-2.0，WSTG 为 CC BY-SA 4.0，均非 MIT，**独立归档，不并入自写 MIT 内容**；对上游的引用限于说明机制所需的短句摘录、代码函数与行号定位。本文自写中文分析与核对表由本项目补写，采用 MIT 许可。
- **适用条件与证据状态**：证据状态为 **`静态摘录`**。`csp-evaluator` 源码行号对应上述固定 commit，其 `getEffectiveCsp` 是对规范行为的建模，不等同于每一款浏览器真实实现（尤其 C1 极旧浏览器、CSP 草案期实现或 WebKit 历史版本对 `wss:`/`strict-dynamic` 的细微差异）；WSTG 中关于 meta/header 关系的个别宽泛措辞已按多策略叠加模型在正文中说明，最终判定以目标浏览器矩阵实测为准。所有验证样例仅限隔离授权环境，不得提交真实 preload 或向未授权第三方投递载荷。
