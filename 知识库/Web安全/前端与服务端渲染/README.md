# 前端与服务端渲染攻击面：Next.js Server Actions、RSC 与 Image/中间件 SSRF（R-AUDIT-13）

## 标题与范围

本文以 `vercel/next.js` 固定标签 `v15.2.3`（commit `535e26d3c69de49df8bd17618a424cbe65ec897b`）为源码底本，拆解四类服务端渲染与边缘交互风险：Server Actions 的授权与参数绑定、RSC（React Server Components / Flight）反序列化数据流、Image Optimization 拉取外部/内部图片导致的 SSRF，以及中间件子请求头与重定向处理引发的授权绕过与 SSRF；对照 4 份官方安全公告核对版本与补丁区间，并用 `v15.5.9` 做版本演进对照。适用对象为已获书面授权的自研 Next.js 应用与隔离本地靶场；不对公网第三方实例做 PoC 重放。

证据状态：**静态摘录**。归档源码 6 个文件与包内 MIT `LICENSE` 位于 [上游原文/nextjs/](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文未启动 `next start`、未编译或发送任何运行时请求，运行时差异均给出前提条件与本地验证方法。相关库内已有材料见 [SSRF 与出口控制](../SSRF与出口控制/README.md)（通用出口限制、重定向阻断与客户端目标键映射，不在本文重复展开）。上游 Next.js 采用 MIT 许可，与本库自写 MIT 内容兼容；源码原件仍按原文件独立保存并保留许可证。

## 1. 攻击面与信任边界总览

- **Server Action 是公开 HTTP POST 入口**：只要模块 ID 进入 `serverModuleMap`，客户端就能绕过 UI 按钮直接 POST 调用它；`actionId` 是模块定位符，**不是授权令牌，也不是 CSRF Token**。
- **CSRF 检查依赖 `Origin` 与 `Host`/`X-Forwarded-Host` 比较**：两者都取自请求头，前置代理若不覆写外部传入的 `X-Forwarded-Host` 或 `Host`，`host.value` 就可能不可信；而缺失 `Origin` 时代码只设置告警字符串不直接阻断（第 536–539 行）。
- **框架层白名单只解决「字符串是否匹配」，不解决「网络目的地是否安全」**：`remotePatterns` 匹配域名与路径，不校验解析后的 IP 是否为私网/环回，也不限制重定向后的最终 URL；`allowedOrigins` 匹配 Origin 通配符，也不限制下游内部 fetch 的 `Host` 推导。

## 2. 机制与上游材料拆解

### 2.1 Server Actions 路由、Origin/Host 校验与请求体上限

来源：[action-handler.ts](上游原文/nextjs/packages/next/src/server/app-render/action-handler.ts) 与 [csrf-protection.ts](上游原文/nextjs/packages/next/src/server/app-render/csrf-protection.ts)（以下行号均对应本地归档 `v15.2.3` 文件）。

- **模块查找而非权限判断**：`getActionModIdOrError`（第 1057–1083 行）只做 `serverModuleMap?.[actionId]?.id` 映射查找；找不到时抛 `Failed to find Server Action "${actionId}"...` 并由调用方返回 `{ type: 'not-found' }`（第 700–708、855–862 行）。找到模块后框架按 Action 协议解码参数并执行 `actionHandler.apply(null, boundActionArguments)`（第 925 行），**没有任何统一的用户会话或角色鉴权调用**——业务开发者必须在每个 action 函数体内自行 `await auth()` 并校验对象级权限（如 `resource.ownerId === user.id`），只隐藏前端按钮完全无效。
- **Host 推导优先取 `X-Forwarded-Host`**：`parseHostHeader`（第 399–435 行）把 `x-forwarded-host` 按逗号取首值并 `.trim()`（第 403–407 行）；函数支持可选第二参 `originDomain` 做相等性过滤（第 410–422 行），但主流程第 525 行调用的是 `parseHostHeader(req.headers)`——**未传第二参**，因此只要请求带 `X-Forwarded-Host` 就优先返回它，否则回退 `Host`（第 424–434 行）。
- **Origin CSRF 分支的三种结果**（第 521–600 行）：
  1. `originDomain` 由 `new URL(req.headers['origin']).host` 提取（第 521–524 行）。**缺失 `Origin`**（`!originDomain`）只设置 `warning = 'Missing \`origin\` header from a forwarded Server Actions request.'`（第 536–539 行）而继续向下执行；浏览器跨站表单通常会带 `Origin`，但对非浏览器直接客户端（脚本/代理链路）省略 `Origin` 是合法请求形态，所以缺失 `Origin` 本身不是攻击证据，要结合后续日志与链路判断。
  2. `originDomain !== host.value` 且 `isCsrfOriginAllowed` 未命中时，打印 `` `<HostType>` header with value ... does not match `origin` header with value ... Aborting the action. ``（第 549–562 行）并抛 `Invalid Server Actions request.`：fetch action 设 `statusCode = 500` 并返回 rejected Flight（第 567–597 行），非 fetch 分支直接 `throw error`（第 599 行）。
  3. `isCsrfOriginAllowed` 命中 `serverActions.allowedOrigins` 时跳过阻断（第 544–545 行）——若误把不可信来源放进 `allowedOrigins`，CSRF 防护即被配置绕过。
- **`allowedOrigins` 通配符语义**（[csrf-protection.ts](上游原文/nextjs/packages/next/src/server/app-render/csrf-protection.ts) 第 6–88 行）：`isCsrfOriginAllowed` 仅做精确相等或 `matchWildcardDomain`（第 78–88 行）。`matchWildcardDomain` 要求 `domainParts.length >= patternParts.length`（第 15–18 行），用 `while (patternParts.length && depth++ < 2)` 从右往左校验**最后两段必须精确相等且不允许 `*`/`**`/空段**（第 20–39 行）；之后 `*` 只匹配一个非空 label（第 50–56 行），`**` 只允许出现在模式最左侧（`patternParts.length > 0` 时报 false，第 58–62 行）且递归匹配剩余非空前缀（第 64 行）。所以 `*.example.com` **不匹配**裸域 `example.com`，但配置 `allowedOrigins: ['*.vercel.app']` 这类多租户平台后缀会让**任意租户的同名后缀子域** Origin 都通过校验——`allowedOrigins` 应只写自有可控域。
- **Cache 与请求体限制**（[action-handler.ts](上游原文/nextjs/packages/next/src/server/app-render/action-handler.ts)）：第 651–654 行强制 `Cache-Control: no-cache, no-store, max-age=0, must-revalidate`，避免共享缓存复用 action 响应，但不提供认证。Node 分支 `defaultBodySizeLimit = '1 MB'`（第 760 行），流式读取累计字节 `size > bodySizeLimitBytes` 时抛 `ApiError` 413（第 775–785 行），multipart 的 busboy 配置 `limits: { fieldSize: bodySizeLimitBytes }`（第 795–799 行）；而 **edge 分支在第 654 行明确留有 `// TODO: add body limit` 注释**，不能假定 edge 部署天然享有同样的 1 MB 保护，需按实际运行时单独压测确认。

### 2.2 Server Actions SSRF：Host 污染、跨 worker 转发与重定向回读（CVE-2024-34351）

来源：[action-handler.ts](上游原文/nextjs/packages/next/src/server/app-render/action-handler.ts) 与官方公告 [GHSA-fr5h-rqp8-mj6g](https://github.com/vercel/next.js/security/advisories/GHSA-fr5h-rqp8-mj6g)。

- **跨 worker 转发链**（第 160–247、658–681 行）：`actionWasForwarded = Boolean(req.headers['x-action-forwarded'])`（第 658 行）与 `selectWorkerForForwarding` 决定是否把请求转给持有对应 action 的 worker。`createForwardedActionResponse` 先调用 `getForwardedHeaders`（合并请求与响应 cookie 到 `mergedHeaders['cookie']` 并删除 `transfer-encoding`，第 95–113 行），设置 `x-action-forwarded: 1`（第 179 行），构造 `origin = process.env.__NEXT_PRIVATE_ORIGIN || \`${proto}://${host.value}\``（第 185 行），再执行 `fetch(fetchUrl, { method: 'POST', body, duplex: 'half', headers: forwardedHeaders, redirect: 'manual', next: { internal: 1 } })`（第 214–224 行）——注意这里**显式设了 `redirect: 'manual'`**，且把请求 Cookie 一并转发给内部目标。
- **Action 内相对路径重定向回读**（第 256–374 行）：
  - `getAppRelativeRedirectUrl`（第 256–277 行）：`redirectUrl` 以 `/` 或 `.` 开头时直接 `new URL(\`${basePath}${redirectUrl}\`, 'http://n')`（第 261–264 行）作为相对 URL 放行；若为绝对 URL 则要求 `host?.value === parsedRedirectUrl.host`（第 268–270 行）且 `pathname.startsWith(basePath)`（第 274–276 行）。
  - `createRedirectRenderResult`（第 279–374 行）：对返回绝对重定向 URL 设置 `x-action-redirect` 头（值为 `` `${redirectUrl};${redirectType}` ``，第 288 行）；若解析为应用内相对 URL，内部 `origin` 同样取 `process.env.__NEXT_PRIVATE_ORIGIN || \`${proto}://${originalHost.value}\``（第 311–316 行），拼出 `fetchUrl` 后用 `fetch(fetchUrl, { method: 'GET', headers: forwardedHeaders, next: { internal: 1 } })` 发起请求（第 341–348 行）——**这里没有 `redirect: 'manual'`（默认跟随重定向）**，且删掉了 `NEXT_ROUTER_STATE_TREE_HEADER` 与 `ACTION_HEADER`（第 335–338 行，使内部请求被当作普通页面 RSC 请求而非再次触发 action），同时仍携带合并后的 Cookie 头。
  - **可读 SSRF 与盲 SSRF 分界**：回读响应只有在 `response.headers.get('content-type')?.startsWith(RSC_CONTENT_TYPE_HEADER)` 时才复制允许响应头（过滤 `actionsForbiddenHeaders`，即连接类头加 `content-length`/`set-cookie`，见 [utils.ts](上游原文/nextjs/packages/next/src/server/lib/server-ipc/utils.ts) 第 13–17 行）并返回 `FlightRenderResult`（第 350–362 行）；否则 `response.body?.cancel()` 并返回静态 `'{}'`（第 363–373 行）。因此非 RSC 类型的内网接口不会被原样读出正文（偏盲 SSRF，可用于内网探测或触发内部 GET 副作用）；若内部目标本身返回 RSC content-type（例如被攻击者控制的源再 302 跳到内部 RSC 路由），内容回显条件需结合目标响应头实测。
- **补丁与残余前提（CVE-2024-34351 / GHSA-fr5h-rqp8-mj6g，2024-05-09 发布）**：公告受影响 `>=13.4 <14.1.1`，修复 `14.1.1`（修复 PR `#62561`）。官方列出的触发条件：自托管 `next`、启用 Server Actions、action 执行以 `/` 开头的相对路径 `redirect`、请求 Host 头被修改；按 Host 路由的托管平台（如 Vercel）通常不受影响。归档 `v15.2.3` 已包含相对/绝对 URL 分支与绝对 URL host 相等性检查，但相对路径重定向的内部 `fetch` origin 在**未设置 `__NEXT_PRIVATE_ORIGIN`** 时仍取自请求 `host.value`（`x-forwarded-host` 优先）——因此补丁版本 ≠ 在所有代理配置下免疫，生产环境应同时设置 `__NEXT_PRIVATE_ORIGIN` 并在边缘代理强制覆写 `Host`、剥离或覆写客户端传入的 `X-Forwarded-Host`。另外 `serverActions.allowedOrigins` 检查的是 `Origin` 头，**不能**修复基于 `Host`/`X-Forwarded-Host` 的内部 fetch origin 污染。

### 2.3 RSC 数据流与序列化：`decodeReply`/`decodeAction` 与绑定参数加密

来源：[action-handler.ts](上游原文/nextjs/packages/next/src/server/app-render/action-handler.ts) 与 [encryption.ts](上游原文/nextjs/packages/next/src/server/app-render/encryption.ts)。

- **三条反序列化分支**（`decodeReply`/`decodeAction`/`decodeFormState` 在第 656–660 行解构自 React 服务端运行时）：
  - multipart fetch action：解析 FormData 后走 `decodeReplyFromBusboy`（第 803 行，经 `createTemporaryReferenceSet()` 第 755 行建立引用集）或 edge 分支的 `decodeReply`（第 670 行）；
  - MPA 非 fetch action：调用 `decodeAction(formData, serverModuleMap)`（第 676、831 行）并在之后调用 `warnBadServerActionRequest()`（第 679、834 行）——注意该函数只执行 `if (warning) warn(warning)`（第 529–533 行），**只打印告警不阻断流程**，审计 MPA action 分支时不要看到 `warnBadServerActionRequest()` 就误判为 Origin 不符已终止执行；
  - 普通非 multipart fetch action：先 `getActionModIdOrError`（第 700、855 行），再把 `req.body.getReader()` 循环累积的 Buffer 拼成 UTF-8 文本并 `decodeReply(actionData, serverModuleMap, { temporaryReferences })`（第 725–735、874–884 行）。
  最终参数作为数组展开进 `actionHandler.apply(null, boundActionArguments)`（第 925 行），返回值经 `finalizeAndGenerateFlight` 编码为 Flight 响应（第 935–940 行）。
- **不可信数据流的安全含义**：客户端提交的是 React Flight 编码结构（可含嵌套对象、数组、FormData 字段、临时引用引用标记等），服务端反序列化出来的参数**与普通 JSON body 一样完全不可信**。`{ temporaryReferences }` 限定了解码器可用于恢复引用的集合，但这属于对象图解析约束，不等于业务入参校验或权限校验；服务端 action 内必须用明确 schema 验证字段类型、长度、枚举值，并校验当前用户对目标对象的访问权。前端闭包里 `.bind()` 到组件上的 props 不等于所有调用参数都被绑定保护。
- **绑定参数加密机制**（[encryption.ts](上游原文/nextjs/packages/next/src/server/app-render/encryption.ts)）：
  - `decodeActionBoundArg`（第 35–57 行）：Base64 解码后取前 16 字节作 IV、其余为密文做 `decrypt`，要求解密后字符串 `startsWith(actionId)`（第 52–54 行），否则抛 `Invalid Server Action payload: failed to decrypt.`；返回 `decrypted.slice(actionId.length)`。把 `actionId` 前缀拼进明文再加密相当于提供跨 action 混淆保护——为 action A 生成的绑定密文不能被原样塞给 action B 当绑定参数。
  - `encodeActionBoundArg`（第 63–83 行）：每次 `crypto.getRandomValues` 生成新的 16 字节 IV，加密 `actionId + arg` 后 Base64 输出；`encryptActionBoundArgs`（第 89–119 行）先用 `renderToReadableStream`（第 109 行）把多参数序列化成 Flight 流再整体加密。这保护了 `.bind()` 绑定参数在客户端传输中的**机密性与完整性**，但普通参数仍由客户端自由构造，action 内依旧要重新做权限判断。
  - **密钥管理前提（跨文件事实，非本地归档文件）**：在 `v15.2.3` 的 [encryption-utils-server.ts 第 106–123 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/app-render/encryption-utils-server.ts#L106-L123) 中，密钥读取 `process.env.NEXT_SERVER_ACTIONS_ENCRYPTION_KEY`，未提供时通过 `crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, ...)` 现场生成临时密钥。后果：多实例 / 多容器 / 跨 worker 部署若不显式配置同一个 `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY`，不同实例生成的密钥不一致会导致 `.bind()` 绑定参数解密随机失败（`Invalid Server Action payload`），跨重启后旧页面提交的绑定表单也会解密失败；该 key 本身属于敏感秘密，应走密钥管理服务注入而非写进代码仓库或镜像。

### 2.4 Image Optimization SSRF：前提、内网回显边界与 GHSA-cjq9-62q9-8jv4

来源：[image-optimizer.ts](上游原文/nextjs/packages/next/src/server/image-optimizer.ts)、官方公告 [GHSA-cjq9-62q9-8jv4](https://github.com/vercel/next.js/security/advisories/GHSA-cjq9-62q9-8jv4)（2026-09-30 发布）。

- **参数与白名单入口（`validateParams` 第 235–285 行）**：`url` 必填且非数组（第 235–238 行）、长度不超过 3072（第 240–242 行）、禁止 `//` 协议相对 URL（第 244–248 行）。以 `/` 开头视为本地相对路径 `isAbsolute = false`，对解码后路径做 `/_next/image($|/)` 正则检查拒绝递归调用自身优化接口（第 255–263 行），并查 `hasLocalMatch(localPatterns, url)`（第 264 行；`image-config.ts` 中默认 `localPatterns: undefined` 表示本地路径均允许）。绝对 URL 用 `new URL(url)` 解析后协议仅限 `http:`/`https:`（第 278–280 行），再过 `hasRemoteMatch(domains, remotePatterns, hrefParsed)`（第 282–284 行）。宽高参数 `w` 必须在 `deviceSizes`/`imageSizes` 内，`q` 为 1–100 整数且若配置 `images.qualities` 必须在其中（第 287–350 行）——这些限制防的是缓存键爆炸，不防 SSRF。
- **`hasRemoteMatch` 匹配粒度**（未单独归档的 [match-remote-pattern.ts 第 5–51 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/shared/lib/match-remote-pattern.ts#L5-L51)）：`protocol`、`port`、`search` 都只在配置项 `!== undefined` 时才比对（第 6–16、28–32 行），`pathname` 默认按 `'**'` 匹配（第 35 行），`hostname` 用 picomatch `makeRe(pattern.hostname)`（第 23 行）；旧配置 `images.domains` 在 `hasRemoteMatch` 中只做 `url.hostname === domain` 比对（第 48 行），不限端口、协议和路径。因此只写 `hostname` 而不限定 `protocol`/`port`/`pathname` 的 `remotePatterns` 会放行该域任意端口和任意路径。
- **外部拉取链的缺口（`fetchExternalImage` 第 588–618 行）**：核心代码为 `fetch(href, { signal: AbortSignal.timeout(7_000) })`（第 589–591 行）——只有 7 秒超时：
  1. **默认跟随重定向**（未设 `redirect: 'manual'`）：即使初始 URL 指向白名单可信图床，只要图床存在开放重定向（或攻击者控制白名单域下某路径返回 `302`），就能跳到内网地址（如 `http://<PRIVATE_IP>:<PORT>/<PATH>`）；
  2. **无 DNS/IP 校验**：没有解析目标主机 IP 后检查环回、RFC1918 私网或链路本地段的逻辑，白名单域名的 DNS 记录若被攻击者控制（或域名本身指向可注册子域）即可直接解析到内网 IP；
  3. **无响应字节上限**：直接 `Buffer.from(await res.arrayBuffer())` 把整个响应读入内存（第 613 行），拉取超大或无限流内网响应可造成内存放大（非 2xx 在第 605–611 行抛 `ImageError`）。
- **本地相对 URL 与回显边界**：
  - `fetchInternalImage`（第 620–662 行）不发起外部网络连接，而是 `createRequestResponseMocks({ url: href, method: _req.method || 'GET', headers: _req.headers, socket: _req.socket })` 后进程内调用 `handleRequest`（第 631–639 行）——它走内部路由处理器并**透传原始请求头**（含 Cookie/Authorization 头进入内部路由处理链），审计内部路由时不要假定从 `/_next/image` 进来的请求头已被清洗。
  - 上游内容类型把关（第 705–756 行）：SVG 在 `!nextConfig.images.dangerouslyAllowSVG` 时抛 400（第 708–721 行，默认 `dangerouslyAllowSVG: false`）；动图与 `BYPASS_TYPES` 原样返回上游 buffer（第 722–744 行）；非 `image/` 或含 `,` 的 Content-Type 抛 400 `"The requested resource isn't a valid image."`（第 745–755 行）。因此普通文本/JSON 元数据接口不会被直接回显给攻击者（多为盲 SSRF），**但内网截图服务、监控图表、内网摄像头或内部图片接口返回的图片会被正常优化并回显图片字节**，造成内网视觉数据泄露。响应设置 `Content-Disposition`（默认 `'attachment'`）与 `Content-Security-Policy: script-src 'none'; frame-src 'none'; sandbox;`（第 877–887 行，默认值见 `image-config.ts`）抑制直接脚本执行风险。
- **GHSA-cjq9-62q9-8jv4 原文口径与本地代码的对照**：公告 Impact 原文为 `An attacker-controlled, allow-listed remote URL can lead to server-side request forgery (e.g. to private IPs) during Image Optimization.`，与上面「白名单 URL 可控 DNS 或重定向 → 私网 IP」完全对应。注意公告页面上的版本字段本身保留了未填完的问号占位：**Affected versions 原文为 `>= 16.0.0 < 16.3.?`，Patched versions 原文为 `16.3.?`**——本库原样照录，不自行编造具体补丁号，升级前应核对官方 Releases 确认实际的 16.3.x 补丁发布号。公告 Workaround 写「审计 `images.remotePatterns` 中主机的 DNS 是否可信，未配置 `images.remotePatterns` 不受影响」；但本地 `v15.2.3` 代码第 282 行同时把旧 `images.domains` 传进 `hasRemoteMatch`，因此仍使用 `images.domains` 的版本也应按同一标准审计 `domains` 的 DNS 与重定向风险，而不是只按公告文字里没提 `domains` 就认定安全。

### 2.5 中间件子请求头、授权绕过与重定向 SSRF（CVE-2025-29927、CVE-2025-57822）

来源：[utils.ts](上游原文/nextjs/packages/next/src/server/lib/server-ipc/utils.ts)、[sandbox.ts](上游原文/nextjs/packages/next/src/server/web/sandbox/sandbox.ts)、公告 [GHSA-f82v-jwr5-mffw](https://github.com/vercel/next.js/security/advisories/GHSA-f82v-jwr5-mffw)、官方复盘 [CVE-2025-29927](https://nextjs.org/blog/cve-2025-29927) 与公告 [GHSA-4342-x723-ch2f](https://github.com/vercel/next.js/security/advisories/GHSA-4342-x723-ch2f)。

- **设计意图：防止中间件递归自调用**：`web/sandbox/sandbox.ts` 的 `run` 读取 `subreq = params.request.headers['x-middleware-subrequest']`，按 `:` 切分，在 `MAX_RECURSION_DEPTH = 5` 下统计等于 `params.name` 的段数 `depth`；当 `depth >= MAX_RECURSION_DEPTH` 时直接返回 body 为空、带 `x-middleware-next: '1'` 的 Response（第 96–114 行），路由层据此跳过本次中间件直接执行后续处理。中间件沙箱内部向外发起 fetch 时，`context.ts`（未归档，[v15.2.3 第 368–384 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/web/sandbox/context.ts#L368-L384)）会带上 `x-middleware-subrequest`、设置 `x-middleware-subrequest-id` 并把 `options.moduleName` 用 `:` 追加进去。
- **外部传入头的过滤链（`v15.2.3`）**：`lib/router-server.ts`（未归档，[第 169–173 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/lib/router-server.ts#L169-L173)）启动时用 `crypto.getRandomValues` 生成 8 字节随机 hex 存入 `Symbol.for('@next/middleware-subrequest-id')`；`requestHandlerImpl` 中 `if (!process.env.NEXT_PRIVATE_TEST_HEADERS) filterInternalHeaders(req.headers)`（[第 186–187 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/lib/router-server.ts#L186-L187)）。归档的 `filterInternalHeaders`（[utils.ts](上游原文/nextjs/packages/next/src/server/lib/server-ipc/utils.ts) 第 53–72 行）删除 8 个内部控制头（`x-middleware-rewrite`、`x-middleware-redirect`、`x-middleware-set-cookie`、`x-middleware-skip`、`x-middleware-next`、`x-now-route-matches` 等，`INTERNAL_HEADERS` 第 42–51 行），并且对 `x-middleware-subrequest` 仅当其 `x-middleware-subrequest-id` **不等于**进程内随机值时才删除（第 64–70 行）。
  - 成立前提：① 流量确实经过 `router-server.ts` 这条入口过滤（自定义 server、某些独立部署拓扑或前置注入需要单独确认）；② 生产环境**绝不可设置** `NEXT_PRIVATE_TEST_HEADERS`（一旦设置就整体跳过 `filterInternalHeaders`，随机 ID 校验形同虚设）；③ 攻击者不知道每进程随机生成的 8 字节 ID。不要把鉴权只放在 Middleware 里：官方复盘明确建议不要只依赖 Middleware 保护受控路由，页面/接口服务端仍要鉴权。
- **CVE-2025-29927（GHSA-f82v-jwr5-mffw，2025-03-21 公开）**：攻击者通过外部构造 `x-middleware-subrequest` 直接触发第 96–114 行的递归跳过逻辑，绕过写在 Middleware 里的鉴权跳转。官方公告受影响区间（原文标签写作 `=>` 的起始版本按语义归一为 `>=`）：`>=11.1.4 <12.3.5`、`>=13.0.0 <13.5.9`、`>=14.0 <14.2.25`、`>=15.0 <15.2.3`；修复版本 `12.3.5`、`13.5.9`、`14.2.25`、`15.2.3`。官方复盘部署边界：自托管 `next start` 与 `output: 'standalone'` 受影响；Vercel 因路由层解耦不受影响，Netlify/Cloudflare Workers 从未受影响；`11.x` 无正式补丁版本只能在前置网关拦截外部 `x-middleware-subrequest` 头。归档 `v15.2.3` 正是 15.x 的修复版（加入 `x-middleware-subrequest-id` 随机值比对）。
- **版本演进对照：`v15.5.9` 已彻底移除 `x-middleware-subrequest` 消费**：对额外对照 tag `v15.5.9`（commit `c5de33e93ccccaf3bee60cf50603e2152f9886e1`，未混入本地归档）静态核对显示，`server/` 下 `x-middleware-subrequest` 0 匹配：[`filterInternalHeaders`](https://github.com/vercel/next.js/blob/v15.5.9/packages/next/src/server/lib/server-ipc/utils.ts#L53-L61) 只剩删除 `INTERNAL_HEADERS`（utils.ts 第 53–61 行）；[`sandbox.ts`](https://github.com/vercel/next.js/blob/v15.5.9/packages/next/src/server/web/sandbox/sandbox.ts#L104-L112) 直接取 `_ENTRIES[\`middleware_${params.name}\`]` 执行、无 `MAX_RECURSION_DEPTH` 段（sandbox.ts 第 104–112 行）；`context.ts` 也不再写入该请求头。说明后续版本把中间件调用与递归控制迁到了服务端内部请求元数据（`middlewareInvoke` 等），外部 `x-middleware-subrequest` 头在 `15.5.9` 不再被消费——因此检测规则与漏洞验证必须按版本分支判断，不能拿 2025-03 的 payload 去断言新版本仍然存在同一绕过。
- **CVE-2025-57822（GHSA-4342-x723-ch2f，2025-08-29 公开）：归档 `v15.2.3` 尚未修复**：公告受影响 `<14.2.32, <15.4.7`，修复 `14.2.32, 15.4.7`。官方描述前提是**自托管**，且**自定义中间件把请求头直接传入 `NextResponse.next()`**，使特定敏感请求头被反射进响应并导致 SSRF。代码侧机制对应：中间件响应头在 `lib/router-utils/resolve-routes.ts`（未归档，[第 580 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/lib/router-utils/resolve-routes.ts#L580)）经 `filterReqHeaders(middlewareHeaders, ipcForbiddenHeaders)` 过滤后进入内部转发头，而 `ipcForbiddenHeaders`（[utils.ts](上游原文/nextjs/packages/next/src/server/lib/server-ipc/utils.ts) 第 1–11 行）只含 `accept-encoding`、`keepalive`、`keep-alive`、`content-encoding`、`transfer-encoding`、`connection`、`expect`——**不包含 `host`、`cookie`、`authorization` 等业务敏感头**；`x-middleware-rewrite` 目标也由中间件输出处理（[resolve-routes.ts 第 606–609 行](https://github.com/vercel/next.js/blob/v15.2.3/packages/next/src/server/lib/router-utils/resolve-routes.ts#L606-L609)）。因此即便 `v15.2.3` 已修 CVE-2025-29927，仍落在 CVE-2025-57822 受影响范围内；修复方法是升级至 `>=14.2.32` 或 `>=15.4.7`（以及对应后续大版本补丁），并在业务中间件里禁止把入站 `request.headers` 整体透传给 `NextResponse.next({ headers })` 或写入重定向目标。

## 3. 版本补丁核对与本地验证方法

### 3.1 版本与补丁核对表（公告于 2026-12-24 核对）

| 编号 / GHSA | 受影响区间（公告口径） | 修复版本 | 核心前提 | 归档 `v15.2.3` 状态 |
| --- | --- | --- | --- | --- |
| CVE-2024-34351 / `GHSA-fr5h-rqp8-mj6g` | `>=13.4 <14.1.1` | `14.1.1` | 自托管 + Server Action 相对路径 `redirect` + Host 被改 + 托管层不按 Host 路由 | 已修基础补丁；若 `__NEXT_PRIVATE_ORIGIN` 未设且代理不清洗 `Host`/`X-Forwarded-Host`，内部 fetch origin 仍依赖请求头 |
| CVE-2025-29927 / `GHSA-f82v-jwr5-mffw` | `>=11.1.4 <12.3.5`；`>=13.0.0 <13.5.9`；`>=14.0 <14.2.25`；`>=15.0 <15.2.3` | `12.3.5`、`13.5.9`、`14.2.25`、`15.2.3` | 自托管 `next start`/`standalone`，中间件承担唯一鉴权；依赖 `x-middleware-subrequest` | 已修（`15.2.3` 起校验 `x-middleware-subrequest-id`）；`15.5.9` 起该头不再消费 |
| CVE-2025-57822 / `GHSA-4342-x723-ch2f` | `<14.2.32, <15.4.7` | `14.2.32, 15.4.7` | 自托管 + 自定义中间件把请求头直接传给 `NextResponse.next()` 致敏感头反射 | **受影响未修**（`<15.4.7`），需升级或改代码并避免透传入站头 |
| Image Optimization SSRF / `GHSA-cjq9-62q9-8jv4` | 原文 `>= 16.0.0 < 16.3.?`（原样保留问号） | 原文 `16.3.?` | 配置了允许攻击者可控 URL 的 `remotePatterns`（或代码同时覆盖的旧 `domains`）+ 主机 DNS 指向私网或白名单内开放重定向 | 归档源码中 `fetchExternalImage` 同样无重定向/IP 限制；公告区间只列 16.x，跨大版本适用性以官方公告更新与实测为准，不可据此假定 15.x 天然免疫 |

### 3.2 仅回环隔离靶场的静态/动态核对步骤

先在**本地隔离环境**起一个仅监听 `127.0.0.1` 的测试实例与一个回环观测 HTTP 服务（`<PORT>`、`<CALLBACK_PORT>` 均为本地端口），验证框架行为而不触碰任何外部主机：

```bash
BASE="http://127.0.0.1:<PORT>"
# 1) 对比 Origin 缺失 / Origin 与 Host 一致 / Origin 不一致三种情况的响应码与 Flight 返回
curl -sS -i -X POST "$BASE/<ROUTE>" -H 'Content-Type: text/plain;charset=UTF-8' -H "Origin: $BASE" \
  -H 'next-action: <ACTION_ID>' --data '["<TEST_VALUE>"]'
curl -sS -i -X POST "$BASE/<ROUTE>" -H 'Content-Type: text/plain;charset=UTF-8' -H "Origin: http://<DOMAIN>" \
  -H "Host: 127.0.0.1:<PORT>" -H 'next-action: <ACTION_ID>' --data '["<TEST_VALUE>"]'
# 2) Image Optimization 参数边界（仅指向回环回调端口，观察是否跟随 302 与 content-type 回显差异）
curl -sS -i "$BASE/_next/image?url=$(python -c "import urllib.parse;print(urllib.parse.quote('http://127.0.0.1:<CALLBACK_PORT>/redirect-test',safe=''))")&w=64&q=75"
# 3) 确认外部直接发送 x-middleware-subrequest 在无匹配随机 id 时已被剥离（观察响应是否被跳过）
curl -sS -i "$BASE/<PROTECTED_ROUTE>" -H 'x-middleware-subrequest: middleware:middleware:middleware:middleware:middleware'
```

说明：上面 `<DOMAIN>` 占位符仅替换为测试用的 Origin 比较字符串（该 curl 的连接目标仍是 `http://127.0.0.1:<PORT>`，不会向 `<DOMAIN>` 建连）；重定向回读测试若验证外部 host 推导，应在隔离内网 DNS/hosts 中把测试域解析到 `127.0.0.1`，且仅在获授权的测试应用上执行。结果判定时同时检查：返回的 `Content-Type` 是否为 Flight（`text/x-component`）、响应头 `x-action-redirect`、以及应用服务端控制台是否打印 `does not match \`origin\` header` 或 `failed to get redirect response`。

### 3.3 上线前配置与代码核对清单补充项

- 反向代理/负载均衡显式覆写 `Host` 为固定上游域名，丢弃客户端传入的 `X-Forwarded-Host` 或固定覆写为受信值；服务端环境显式配置 `__NEXT_PRIVATE_ORIGIN`（指向固定的内部回环/内网地址）与统一的 `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY`。
- 生产环境变量确认**不存在** `NEXT_PRIVATE_TEST_HEADERS`；`serverActions.allowedOrigins` 不写共享托管平台通配后缀（如 `*.vercel.app`）。
- 每个 Server Action 第一行做身份与对象级授权；导出在 `serverModuleMap` 中的 action 一律视为公网可直达 API，检查是否误把「只有内部页面才 import 的 helper action」暴露给未授权角色。
- 关闭生产源码映射的公网可访问性，并检查构建上下文没有把 `.env`、`.pem` 打进静态资源目录（构建产物泄露见 [源码与配置泄露](../案例与补丁/源码与配置泄露/README.md)）。

## 4. 检测观测与核对清单

### 4.1 信号、日志字段与误报边界

| 监测点 | 日志/事件字段 | 可疑信号 | 误报边界 |
| --- | --- | --- | --- |
| 反代 / CDN / WAF（Server Actions） | 请求方法 `POST`、`content_type`（`text/plain` 或 `multipart/form-data`）、`next-action` 头存在与值哈希、`origin`、外部传入的 `x-forwarded-host`、状态码、响应 `content_type` | 同一来源对同一 `next-action` ID 高频 POST 并改参数越权探测；出现 `next-action` 的 POST 携带异常外部 `Origin` 或与 `Host` 不匹配；大量带 `next-action` 但返回 `Failed to find Server Action` 的 404（版本偏斜扫描或猜测 action ID） | 正常页面 Server Action 表单提交本身就走 `POST` + `next-action`；部署滚动期新旧客户端 action ID 不一致会正常触发 `Failed to find Server Action`（代码注释第 521–523 行也指出未开启 skew protection 时属预期） |
| Next.js 服务端控制台日志 | `console.error`/`warn` 文本模板（含 `` `...` header with value `...` does not match `origin` header ``、`Missing \`origin\` header from a forwarded Server Actions request.`、`failed to get redirect response`） | 短时间大量 `origin` 不匹配 `Aborting the action`；同一请求 ID 链上出现非预期内部 `fetch` 失败或超时 | 合法跨域前端（配置漏了 `allowedOrigins`）、爬虫提交 MPA 表单（MPA 非 fetch 分支 warning 不阻断，只产生告警日志）、代理健康检查不带 `Origin` |
| Image Optimization 端点与出网日志 | `GET /_next/image` query 中的 `url`（完整解析后 host/port/path，query 中秘密需脱敏）、`w`/`q`、响应状态码（400/504/502）、出网连接目的 IP:port、出网字节数 | `url` 解码后主机解析到环回/私网/链路本地 IP；同一 `url` 参数先指向白名单域但随后对内部 IP 发起重定向请求；内部非 Web 端口收到来自 Next.js 进程的 `GET`；响应 400 日志反复出现 `"url" parameter is not allowed` 或 `isn't a valid image` | 业务正常代理白名单 CDN 图片、图片优化缓存 miss 时对图床的集中回源（与回源 CDN 清单一致）；`url` 编码本身合法导致的普通 400 参数错误 |
| 中间件与重写路径 | 入站请求是否含 `x-middleware-subrequest`、`x-middleware-rewrite` 等 `INTERNAL_HEADERS`；边缘清洗动作日志；中间件输出后的 `x-middleware-rewrite` / `x-middleware-redirect` | 公网入站出现 `x-middleware-subrequest`（尤其 `:` 重复 5 次同一名字）或 `x-middleware-subrequest-id`；命中受保护路由却直接返回受保护内容且无鉴权会话 | 若请求来自 Next.js 沙箱内部回环自调用且 `x-middleware-subrequest-id` 与进程随机值一致属正常机制，边缘日志应在剥离前打点区分来源；自定义 server 不走 `router-server` 过滤时需单独验证 |

ATT&CK 对照（防御分类参考）：利用面向公网的 Next.js 组件漏洞（SSRF、中间件鉴权绕过）方向对应 `T1190`（Exploit Public-Facing Application）；SSRF 对内网进一步探测本身在 ATT&CK 中的细分编号归属未在本次核对中确认，**写卡时核对**，不要硬填未核实的编号。

### 4.2 逐项核对清单

- [ ] 锁定 `next` 实际部署版本（以 `package.json` 锁定文件与容器镜像内 `node_modules/next/package.json` 版本为准，不只看镜像 tag 名），按第 3.1 节表逐项比对 4 个公告区间；确认 `GHSA-cjq9-62q9-8jv4` 的 `16.3.?` 已在官方 Releases 中核到具体补丁发布号。
- [ ] 生产环境未设置 `NEXT_PRIVATE_TEST_HEADERS`；设置了固定 `__NEXT_PRIVATE_ORIGIN`；边缘代理覆写 `Host` 并剥离/覆写外部 `X-Forwarded-Host`。
- [ ] `serverActions.allowedOrigins` 仅含自有域、不含共享 SaaS 通配后缀；理解缺失 `Origin` 只告警不阻断，不能把它当主要防线。
- [ ] 每个 Server Action 内部都独立做身份认证与对象级权限校验；action 参数做严格 schema 校验；不把「按钮不可见」当权限控制。
- [ ] 多实例/容器部署显式配置统一的 `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` 并妥善保管；轮换该 key 前评估在线表单失效影响。
- [ ] 非 edge 分支确认 `serverActions.bodySizeLimit` 符合业务需要（默认 1 MB）；使用 edge runtime action 时单独测试大 body 与 multipart 字段大小限制（代码第 654 行仍有 `TODO: add body limit`）。
- [ ] 中间件重写/转发时不把入站 `request.headers` 整体传给 `NextResponse.next({ headers })`；确认是否落在 CVE-2025-57822 受影响区间并及时升级；受保护 API/页面在 handler 内二次鉴权。
- [ ] `images.domains` 与 `images.remotePatterns` 最小化（明确 `protocol: 'https'`、`hostname` 精确域、`pathname` 前缀，按需限 `port`/`search`）；审计白名单主机是否允许用户可控开放重定向或 DNS 变更；确认 `dangerouslyAllowSVG` 保持默认 `false`。
- [ ] Next.js 服务器出网有网络层出口控制（阻断访问环回、私网与云元数据链路本地地址），`/_next/image` 即使存在应用层绕过也无法触达内网敏感端口。

## 5. 来源与许可

- **上游源码与固定版本**：`vercel/next.js`，仓库 `https://github.com/vercel/next.js`，主归档 tag **`v15.2.3`**（annotated tag 对象 `33872c708a8333640bf4201fed86ccb4c56cb63b`，commit `535e26d3c69de49df8bd17618a424cbe65ec897b`，提交时间 `2025-03-17T23:55:38Z`），取得时间 **2026-12-24**。归档 6 个 TypeScript 文件于 `上游原文/nextjs/packages/next/src/server/`（`app-render/action-handler.ts`、`app-render/csrf-protection.ts`、`app-render/encryption.ts`、`image-optimizer.ts`、`lib/server-ipc/utils.ts`、`web/sandbox/sandbox.ts`）及包内许可证（上游路径 `packages/next/license.md`，复制为 [nextjs/LICENSE](上游原文/nextjs/LICENSE)，内容字节不变），哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，清单说明见 [上游原文/README.md](上游原文/README.md)。
- **版本对照与公告来源（均于 2026-12-24 核对）**：
  - 对照 tag `v15.5.9`（commit `c5de33e93ccccaf3bee60cf50603e2152f9886e1`，提交时间 `2025-12-11T14:51:51-08:00`）：通过 `git show` 只读核对其 `sandbox.ts`、`server-ipc/utils.ts`、`context.ts` 等 blob 行号，未写入本目录归档以免行号混淆；未归档的 `router-server.ts`、`resolve-routes.ts`、`context.ts`（`v15.2.3`）与 `match-remote-pattern.ts` 同上以 GitHub tag 固定行链接给出。
  - 官方安全公告与复盘：`GHSA-fr5h-rqp8-mj6g`（CVE-2024-34351）、`GHSA-f82v-jwr5-mffw`（CVE-2025-29927）与官方复盘 `https://nextjs.org/blog/cve-2025-29927`、`GHSA-4342-x723-ch2f`（CVE-2025-57822）、`GHSA-cjq9-62q9-8jv4`（Image Optimization SSRF，URL 均为 `https://github.com/vercel/next.js/security/advisories/<GHSA-ID>`）。`GHSA-cjq9-62q9-8jv4` 的 `16.3.?` 按页面原文保留。
- **许可**：上游 Next.js 为 **MIT License**（`上游原文/nextjs/LICENSE`），与本项目自写内容许可兼容；上游代码以函数与行号引用并配短句摘录，不改动原文件。本文自写中文拆解、验证命令、表格与核对清单由本项目补写，采用 MIT 许可；所有示例地址均为回环 `127.0.0.1` 或占位符。
- **适用条件与证据状态**：证据状态为 **`静态摘录`**。所有本地行号对应 `v15.2.3` 归档源码；GHSA 受影响区间按 2026-12-24 抓取核对时的公告页面记录，公告后续修订（尤其 `GHSA-cjq9-62q9-8jv4` 的 `?` 占位补齐与是否扩列其他大版本）应以最新官方公告为准。本文未运行 Next.js 服务、未实测 PoC，运行时是否可利用取决于部署形态（Vercel/自托管/standalone/自定义 server）、代理头清洗与具体 action 代码。
