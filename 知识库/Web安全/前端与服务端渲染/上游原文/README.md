# Next.js 服务端渲染攻击面：上游原文清单

本目录归档 `vercel/next.js` 标签 `v15.2.3` 的 6 个 TypeScript 源码文件与包内 MIT 许可证，覆盖 Server Actions 的 Origin/Host 校验、动作查找与参数反序列化、请求体上限、内部重定向/跨 worker fetch、绑定参数加密、`allowedOrigins` 通配符匹配、中间件内部头与子请求过滤、中间件递归深度跳过，以及 Image Optimization 参数与上游拉取逻辑。

另对照核对了 `v15.5.9`（commit `c5de33e93ccccaf3bee60cf50603e2152f9886e1`）同名源码以确认版本演进差异（正文注明哪些行号属于哪个 tag），`v15.5.9` 文件未混入本目录以免行号混淆。所有归档文件以 `git archive v15.2.3` 原样导出；摘要见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 项目 | 来源 URL | 固定 tag 与 commit | tag 提交时间 | 取得时间 | 许可 |
| --- | --- | --- | --- | --- | --- |
| vercel/next.js | `https://github.com/vercel/next.js` | tag `v15.2.3`（annotated tag 对象 `33872c708a8333640bf4201fed86ccb4c56cb63b`），commit `535e26d3c69de49df8bd17618a424cbe65ec897b` | `2025-03-17T23:55:38Z` | 2026-12-24 | MIT（原文件路径 `packages/next/license.md`，归档复制为 [nextjs/LICENSE](nextjs/LICENSE)，内容字节不变，1,079 字节） |

- 补充对照 tag：`v15.5.9`（commit `c5de33e93ccccaf3bee60cf50603e2152f9886e1`，提交时间 `2025-12-11T14:51:51-08:00`），仅在正文中用于说明 15.5.9 已移除 `x-middleware-subrequest` 消费逻辑的版本差异。
- 自写中文分析与补写为 MIT；上游源码按 MIT 保留许可证文本。`nextjs/LICENSE` 与上游 `packages/next/license.md` 内容一致，仅文件名统一为 `LICENSE`。

## 文件说明（相对上游 `packages/next/src/server/`）

| 库内文件 | 上游原始路径（均在 `packages/next/src/server/` 下） | 角色与核心锚点 |
| --- | --- | --- |
| [action-handler.ts](nextjs/packages/next/src/server/app-render/action-handler.ts) | `app-render/action-handler.ts` | `getForwardedHeaders` 合并 Cookie 并过滤 `transfer-encoding`（95–113）；`createForwardedActionResponse` 用 `__NEXT_PRIVATE_ORIGIN` 或 `proto://host.value` 构造 POST fetch 且 `redirect: 'manual'`（157–247）；`getAppRelativeRedirectUrl` 与 `createRedirectRenderResult` 对相对/绝对重定向的处理及带 RSC 头才回传 body 的 `fetch`（256–374）；`parseHostHeader` 优先取 `x-forwarded-host` 首值（399–435）；`handleAction` Origin 缺失仅告警、不一致交 `isCsrfOriginAllowed` 否则抛错（521–601）；`bodySizeLimit` 默认 1MB/超限 413（760–791），edge 分支 `:654` 留 `TODO: add body limit`；`decodeReply`/`decodeAction`/`decodeFormState` 与 `actionHandler.apply` 调用（656–940）；`x-action-redirect`/303 分支（950–982）；`getActionModIdOrError` 查 `serverModuleMap`（1057–1083） |
| [csrf-protection.ts](nextjs/packages/next/src/server/app-render/csrf-protection.ts) | `app-render/csrf-protection.ts` | `matchWildcardDomain` 段匹配与 `*`/`**` 位置规则（6–76）与 `isCsrfOriginAllowed`（78–88） |
| [encryption.ts](nextjs/packages/next/src/server/app-render/encryption.ts) | `app-render/encryption.ts` | `decodeActionBoundArg` 取 16 字节 IV、AES-GCM 解密并要求明文以 `actionId` 开头（35–57）；`encodeActionBoundArg` 生成 16 字节随机 IV、加密 `actionId + arg` 后 Base64（63–83）；`encryptActionBoundArgs` 用 `renderToReadableStream` 将参数序列化为 Flight 流再加密（89–119 起） |
| [image-optimizer.ts](nextjs/packages/next/src/server/image-optimizer.ts) | `image-optimizer.ts` | `validateParams` 中 `url` 必填/非数组/长度 3072、禁 `//`、相对路径查 `localPatterns` 且禁 `/_next/image` 递归、绝对 URL 限 `http:`/`https:` 并查 `hasRemoteMatch`（234–285）、`w`/`q` 白名单与范围（287–350）；`fetchExternalImage` `fetch(href, { signal: AbortSignal.timeout(7_000) })` 无重定向限制、无私网 IP/DNS 校验（588–618）；`fetchInternalImage` 进程内 `handleRequest` 并复制 `_req.headers`（620–662）；SVG/`dangerouslyAllowSVG` 与 `image/` 类型校验（703–756）；响应设置 `Content-Type`、`Content-Disposition` 与 `Content-Security-Policy`（877–888） |
| [utils.ts](nextjs/packages/next/src/server/lib/server-ipc/utils.ts) | `lib/server-ipc/utils.ts`（归档名 `utils.ts` 位于对应子目录） | `ipcForbiddenHeaders`、`actionsForbiddenHeaders` 与 `filterReqHeaders`（1–38）；`INTERNAL_HEADERS`（`x-middleware-rewrite` 等 8 个头）与 `filterInternalHeaders` 对 `x-middleware-subrequest` 的 `x-middleware-subrequest-id` 会话随机值比对删除逻辑（40–72） |
| [sandbox.ts](nextjs/packages/next/src/server/web/sandbox/sandbox.ts) | `web/sandbox/sandbox.ts` | Edge 沙箱 `run` 读取 `x-middleware-subrequest`，按 `:` 切分统计与 `params.name` 相同项次数，`MAX_RECURSION_DEPTH = 5` 时返回带 `x-middleware-next: 1` 的空响应从而跳过中间件（94–114） |
| [LICENSE](nextjs/LICENSE) | `packages/next/license.md` | MIT 许可证全文 |

## 官方安全公告核对（未作为源码文件入库）

以下官方公告页面用 `Invoke-WebRequest` 于 2026-12-24 抓取核对受影响与修复版本区间，正文按公告原文区间引用；HTML 属中间核对材料，未混入源码目录：

- `GHSA-fr5h-rqp8-mj6g` / CVE-2024-34351（Server Actions SSRF）：`https://github.com/vercel/next.js/security/advisories/GHSA-fr5h-rqp8-mj6g`；影响 `>=13.4 <14.1.1`，修复 `14.1.1`（PR `#62561`），条件为自托管、使用 Server Actions、动作重定向到以 `/` 开头的相对路径、Host 被改且托管层不按 Host 路由。
- `GHSA-f82v-jwr5-mffw` / CVE-2025-29927（Middleware 授权绕过）：`https://github.com/vercel/next.js/security/advisories/GHSA-f82v-jwr5-mffw`；影响 `>=11.1.4 <12.3.5`、`>=13.0.0 <13.5.9`、`>=14.0 <14.2.25`、`>=15.0 <15.2.3`，修复 `12.3.5`、`13.5.9`、`14.2.25`、`15.2.3`；官方复盘 `https://nextjs.org/blog/cve-2025-29927` 说明自托管 `next start`/`output: 'standalone'` 受影响，Vercel 托管与 Netlify/Cloudflare Workers 未受影响。
- `GHSA-4342-x723-ch2f` / CVE-2025-57822（中间件重定向处理 SSRF）：`https://github.com/vercel/next.js/security/advisories/GHSA-4342-x723-ch2f`；影响 `<14.2.32, <15.4.7`，修复 `14.2.32, 15.4.7`；前提为自托管且自定义中间件把请求头直接传入 `NextResponse.next()` 导致特定敏感头反射。
- `GHSA-cjq9-62q9-8jv4`（Image Optimization SSRF，2026-09-30 发布）：`https://github.com/vercel/next.js/security/advisories/GHSA-cjq9-62q9-8jv4`；公告受影响栏原文写作 `>= 16.0.0 < 16.3.?`、Patched versions 原文写作 `16.3.?`（原样保留问号占位，不自行改写为具体补丁号）；描述为“allow-listed remote URL”可被攻击者控制指向私网 IP，缓解为审计 `images.remotePatterns` 中主机 DNS 可信度，未配置 `images.remotePatterns` 不受影响。

## 排除与边界

- 未归档整个 Next.js 仓库或编译产物 `dist/`；仅保留 6 个直接支撑结论的源文件与包内 LICENSE。
- 部分跨文件常量（如 `router-server.ts` 生成 8 字节随机 `middleware-subrequest-id`、`encryption-utils-server.ts` 读取 `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY`、`match-remote-pattern.ts` 的 `hasRemoteMatch`）未单独归档；正文引用时给出对应 tag 的 GitHub 精确行链接或仅作代码事实说明，并在本地归档文件中链接直接证据点。

证据状态：`静态摘录`（源码拆解部分）。所有本地行号均对应 `v15.2.3` 固定归档文件；未启动 Next.js 实例、未发送 PoC 请求。
