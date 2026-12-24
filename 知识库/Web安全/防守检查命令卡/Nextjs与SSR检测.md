# Next.js/SSR 专项检测

适用系统与版本：Next.js 13 App Router / 14 / 15（Pages Router 与 App Router 配置项有差异）、Node.js 18 LTS+、反向代理与 CDN 日志；以现场 `package.json` 与框架版本为准 ｜ 权限与前提：只读访问源码、构建产物、运行环境清单（不含密钥明文）、HTTP 响应头与服务端访问日志；不修改 `next.config.*`、不读取或打印 `.env` 中的密钥值、不触发写操作接口 ｜ 完整命令：见下节，覆盖路由与中间件清单、`NEXT_PUBLIC_` 与构建产物暴露、缓存与响应头核对、日志字段与回归检查项 ｜ 预期输出或字段样例：`next.config.*` 的 `headers`/`redirects`/`rewrites`/`middleware` matcher、`x-nextjs-cache`、`x-nextjs-prerender`、`cache-control`、`content-security-policy`、构建产物中的 `NEXT_PUBLIC_*` 键名与 `/_next/static/` 映射 ｜ 失败或空结果判据：构建产物缺失或未构建时无法核对产物暴露；响应头由反代/CDN 覆盖，需同时核对源站与边缘；日志缺少路由或缓存字段时先补采集核对而非判定无异常 ｜ 对应事件与日志字段：应用访问日志 `<APP_LOG_PATH>`、反代/CDN 日志 `<EDGE_LOG_PATH>`、Next.js 服务端日志 `<SERVER_LOG_PATH>`；字段 `url`/`pathname`、`status`、`method`、`x-nextjs-cache`、`x-nextjs-prerender`、`cache-control`、`route`、`serverDuration`、`host`；无通用标准事件 ID，写卡时核对应用埋点字段 ｜ 来源与许可：Next.js 官方文档（环境变量、Middleware、Caching、Security Headers、`next.config.js`）、Node.js 安全实践、OWASP ASVS/WSTG；库内自写 MIT；取得 2026-12-24；仅用于授权应用只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- Next.js 同时存在客户端与服务端边界：以 `NEXT_PUBLIC_` 开头的环境变量会嵌入客户端包；其余服务端环境变量与 `serverRuntimeConfig` 只应在服务端读取。检查重点是构建产物与客户端 JS 是否包含不应公开的键名/值、密钥名与非公开路由线索。
- App Router 与 Pages Router 的路由约定与 `middleware.ts` 匹配方式不同；Middleware  matcher 若未覆盖敏感路由（如 `/api/*`、服务端操作入口），鉴权/安全头可能未生效。
- SSR/ISR/静态生成的缓存语义差异直接影响响应头与数据新鲜度：`x-nextjs-cache`（如 `HIT`/`MISS`/`STALE`）、`x-nextjs-prerender`、`cache-control` 与 CDN `cache-status` 需与页面/API 的预期缓存策略对照。
- 常见暴露面：`/_next/static/` 之外的构建清单与 Source Map、`/_next/data/` 的页面数据端点、API 路由的 method/鉴权差异、默认 `x-powered-by` 头、缺失的 CSP/HSTS/`X-Content-Type-Options`、`serverActions` 与 `allowedOrigins` 配置。字段与头名称随 Next.js 版本变化，写规则前按现场版本核对。

## 权限与前提

- 只读读取源码、`package.json`、`next.config.*`、`.next/` 构建产物元数据、运行进程环境键名（不打印值）与 HTTP 响应头；对自有测试入口可用 `curl -sSI` 发 HEAD 请求。
- 不打印 `.env`、`process.env` 的值或完整客户端包内容；检索仅定位键名、路径与头字段，命中疑似密钥时记录文件与行号并转交处置流程。
- 应用日志可能位于容器、systemd journal 或集中平台；只读查询，注意脱敏请求参数与 Cookie。
- 占位符 `<SRC_DIR>`、`<BUILD_DIR>`、`<DOMAIN>`、`<APP_LOG_PATH>`、`<EDGE_LOG_PATH>`、`<SERVER_LOG_PATH>`、`<ROUTE>`、`<LOG_PATH>` 按现场替换。

## 完整命令

```bash
# 1) 版本与配置清单：确认 Next.js 版本、脚本与 next.config.* 项
node -e "const p=require('<SRC_DIR>/package.json'); console.log(p.dependencies?.next, p.scripts)" 2>/dev/null
rg -n "headers|redirects|rewrites|middleware|serverActions|allowedOrigins|poweredByHeader|output|basePath|assetPrefix|images" <SRC_DIR>/next.config.* 2>/dev/null | head -60

# 2) 路由与 Middleware：列出 App Router / Pages Router / API 路由与 matcher
find <SRC_DIR>/app <SRC_DIR>/pages <SRC_DIR>/src -type f \( -name 'page.*' -o -name 'route.*' -o -name 'middleware.*' -o -name 'layout.*' \) 2>/dev/null | head -60
rg -n "matcher|export (const|async function) (config|middleware)|NextResponse\.(next|redirect|rewrite)" <SRC_DIR> --glob '*middleware*' | head -40

# 3) 环境变量与构建产物暴露：只列键名与可疑前缀，不打印值
rg -o "NEXT_PUBLIC_[A-Z0-9_]+" <SRC_DIR> <BUILD_DIR> --glob '!*.map' 2>/dev/null | sort -u | head -40
rg -l "process\.env\.[A-Z0-9_]+" <SRC_DIR> --glob '*.{js,ts,tsx,mjs}' | head -40
# 构建产物清单与 Source Map 文件存在性（只列路径与大小）
find <BUILD_DIR> -maxdepth 4 -type f \( -name '*.map' -o -name 'build-manifest.json' -o -name 'routes-manifest.json' -o -name 'prerender-manifest.json' \) -printf '%p %s\n' 2>/dev/null | head -40

# 4) 响应头与缓存策略核对（仅限自有授权入口；HEAD 请求不触发业务写操作）
for p in '/' '/_next/static/' '/api/<ROUTE>'; do
  echo "=== $p ==="
  curl -sSI "https://<DOMAIN>$p" | grep -iE '^(HTTP/|x-nextjs-|cache-control|content-security-policy|strict-transport-security|x-content-type-options|x-frame-options|referrer-policy|content-type|server|x-powered-by|vary|surrogate-control):' || true
done

# 5) 应用与边缘日志：按路由、状态码与缓存命中聚合
awk '{print $7, $9}' <APP_LOG_PATH> | sort | uniq -c | sort -rn | head -30
grep -iE 'x-nextjs-cache|error|unhandled|middleware' <SERVER_LOG_PATH> | head -40
jq -r '[.timestamp, .path, .status, (.x_nextjs_cache // "-"), (.cache_status // "-")] | @tsv' <EDGE_LOG_PATH> 2>/dev/null | head -30
```

```powershell
# Windows 应用日志：按状态码与耗时聚合，定位 SSR 异常与慢路由
Import-Csv -LiteralPath '<APP_LOG_PATH>' -Delimiter ',' |
  Group-Object status | Sort-Object Count -Descending | Select-Object -First 10 Count, Name
```

参数就地说明：`rg -n` 在 `next.config.*` 中定位安全与构建相关键；`find` 枚举路由与构建清单文件；`rg -o "NEXT_PUBLIC_[A-Z0-9_]+"` 仅输出键名避免泄漏值；`curl -sSI` 以 HEAD 请求读取响应头；`awk`/`jq` 对只读日志按路由、状态码与缓存字段聚合。

## 预期输出或字段样例

- `next.config.*` 命中样例（合成）：`async headers() { return [{ source: '/(.*)', headers: [{ key: 'Content-Security-Policy', value: '...' }] }] }`；若没有覆盖 `/:path*` 或 `source` 与敏感路由不匹配，记录为响应头基线缺口。
- 环境变量键名样例（合成）：`NEXT_PUBLIC_API_BASE`、`NEXT_PUBLIC_ENV`；若客户端包出现 `NEXT_PUBLIC_DB_PASSWORD` 或服务端私有键名被写入客户端 bundle，需按暴露处置流程复核（不在卡内给出值）。
- 响应头样例（合成）：

```text
HTTP/2 200
x-nextjs-cache: HIT
x-nextjs-prerender: 1
cache-control: s-maxage=31536000, stale-while-revalidate
content-security-policy: default-src 'self'; frame-ancestors 'none'
x-content-type-options: nosniff
```

判读：含用户专属数据的 SSR 页面若出现 `x-nextjs-cache: HIT` 且 `cache-control` 允许共享缓存，需核对是否误缓存个性化内容；`/api/*` 的 `x-powered-by` 与缺失安全头需在应用或网关层核对。
- 日志聚合样例（合成）：

```text
  120 /api/<ROUTE> 200
   18 /api/<ROUTE> 403
    3 /_next/data/<BUILD_ID>/<PAGE>.json 500
```

## 失败或空结果判据

- `package.json` 读取失败或 `next` 版本未知：确认 `<SRC_DIR>` 与包管理器（npm/pnpm/yarn）；monorepo 需在应用子目录重复检查。
- `next.config.*` 无匹配：项目可能使用 `next.config.mjs`/`.ts` 或未显式配置，默认值与框架版本相关；核对实际配置文件与框架默认行为。
- `find` 路由为空：目录结构可能为 `src/app`、`src/pages` 或自定义 `basePath`；按实际源码树调整。
- 构建产物为空或无 `.next/`：尚未执行构建或产物在镜像其他层；无法核对客户端 bundle 暴露，先补齐只读产物访问。
- 响应头与 `next.config.*` 不一致：边缘代理/CDN 覆盖或增加了响应头；必须同时记录源站与边缘两侧结果，不把单侧头当成最终生效配置。
- 日志中无 `x-nextjs-cache` 字段：旧版本或自定义日志格式未记录；按版本核对缓存观测点，空结果不代表未使用缓存。
- `curl` 返回 403/401：可能受 WAF 或鉴权限制；记录状态码并按授权使用测试账号/入口，不以无响应判定配置正常。

## 对应事件与日志字段

- HTTP 响应头（观测主面）：`x-nextjs-cache`、`x-nextjs-prerender`、`x-powered-by`、`cache-control`、`surrogate-control`、`vary`、`content-security-policy`、`strict-transport-security`、`x-content-type-options`、`x-frame-options`、`referrer-policy`、`content-type`、`etag`、`last-modified`。
- 应用/边缘日志 `<APP_LOG_PATH>`、`<EDGE_LOG_PATH>`、`<SERVER_LOG_PATH>`：`timestamp`、`method`、`path`/`url`、`status`、`route`、`host`、`cacheStatus`/`x_nextjs_cache`、`serverDuration`/`response_time`、`client_ip`、`request_id`、`error`/`stack`（仅使用脱敏摘要）。
- 构建与源码面：`<BUILD_DIR>` 中 `build-manifest.json`、`routes-manifest.json`、`prerender-manifest.json`、`.map` 文件；`package.json` 的 `dependencies.next`；`next.config.*` 的 `headers`/`redirects`/`rewrites`/`middleware`/`serverActions.allowedOrigins`；环境变量键名 `NEXT_PUBLIC_*`。
- 关联键：`request_id`、时间窗与 `path` 用于关联反代、Next.js 服务端与应用日志；跨源对齐见 [跨源对齐](../../检测响应/检测工程与证据/字段与事件/跨源对齐.md)。具体事件号与埋点字段名写卡时核对。

## 检测规则方向与误报对照

- 规则方向：
  - 暴露面：`NEXT_PUBLIC_*` 清单出现疑似凭据/内部地址命名；客户端 bundle 或 Source Map 包含服务端私有路径、内部主机名或密钥形态字符串（只登记位置与哈希，不输出明文）。
  - 缓存面：个性化路由（含用户标识、会话或账号数据）返回 `x-nextjs-cache: HIT` 或过长的共享 `s-maxage`；`/api/*` 与页面数据端点出现非预期缓存头。
  - 路由与中间件：敏感路由未命中 Middleware matcher；`redirects`/`rewrites` 形成开放重定向或绕过鉴权的路径别名；`serverActions.allowedOrigins` 过宽。
  - 响应头基线：缺失 CSP/HSTS/`nosniff`，或暴露 `x-powered-by`、Server 版本；与批准基线形成差异。
  - 回归检查项：版本升级、配置变更、构建产物更新后重跑上述只读检索与响应头核对，并保存字段差异。
- 误报来源：公开静态资源本就允许长缓存；测试环境刻意关闭安全头或开启 Source Map；CDN 统一注入的响应头与源站配置不同；App Router 与 Pages Router 缓存头默认值差异；健康检查与爬虫造成的高频 404/403。
- 调优：按「路由类型（静态/动态/API/Server Action）× 是否含用户数据」建立缓存与响应头期望表；只对含敏感数据的路由启用缓存偏离告警；对构建产物做键名与模式匹配而非通读明文；在发布流水线中将静态检索作为回归门禁，事件 ID 与字段名按目标框架版本复核。

## 来源与许可

- 来源：Next.js 官方文档，环境变量（<https://nextjs.org/docs/app/building-your-application/configuring/environment-variables>）、Middleware（<https://nextjs.org/docs/app/building-your-application/routing/middleware>）、Caching（<https://nextjs.org/docs/app/building-your-application/caching>）、Security Headers 与 `next.config.js` 参考（<https://nextjs.org/docs/app/api-reference/config/next-config-js/headers>）、Server Actions 安全配置（<https://nextjs.org/docs/app/api-reference/config/next-config-js/serverActions>）；OWASP ASVS/WSTG（<https://owasp.org/>）。
- 版本：按 2024–2026 年 Next.js 13–15 公开文档整理；`x-nextjs-cache`、Middleware 与 Server Actions 行为随小版本变化，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读命令，MIT 许可；Next.js 文档按 Vercel 文档许可使用，OWASP 材料按其许可使用，未复制原文。
- 适用条件：仅用于授权应用源码、构建产物与自有测试入口的只读检查；不打印密钥、令牌、Cookie 或个人数据，不触发业务写操作，不修改配置或重新构建生产产物。

## 证据状态

文档核对。命令、响应头、字段与回归检查项依据官方文档整理，未在真实 Next.js 应用或靶场执行，示例输出为合成值；上线前需在目标 Next.js/Node.js 版本与代理配置上核对头字段与日志格式。
