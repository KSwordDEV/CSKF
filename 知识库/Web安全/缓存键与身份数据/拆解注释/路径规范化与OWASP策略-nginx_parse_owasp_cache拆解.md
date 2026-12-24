# 逐段拆解：路径规范化、OWASP 缓存策略与 MDN 对照

本文逐段拆解 [上游原文](../上游原文/README.md) 中 `nginx/nginx@2c612a9a` 的 `ngx_http_parse.c` 与 `ngx_http_core_module.c`、`OWASP/CheatSheetSeries@43afc3e6` 的 4 份速查表，以及 `mdn/content@bf3ae29c` 的 HTTP 缓存指南。行号对应固定提交原文；本文静态阅读，未编译运行 nginx，未向任何站点发送探测请求。

## 1. RFC 9110 的 URI 等价判定留白

`httpcore/rfc9110.xml:1134-1181`（http(s) Normalization and Comparison）：

- `:1136-1139`：按 RFC 3986 §6 与 http/https 默认规则归一化与比较。
- `:1141-1145`：**HTTP 不要求使用特定方法判定等价**；缓存键可以按纯字符串、语法归一化后或方案归一化后的形式比较。
- `:1147-1165`：方案归一化额外规则——省略默认端口、空路径等价于 `/`、scheme/host 大小写不敏感且通常小写、非保留字符与其百分号编码等价且规范形式是不编码。
- `:1167-1173`：三个等价 URI 示例（`http://example.com:80/~smith/home.html`、`http://EXAMPLE.com/%7Esmith/home.html`、`http://EXAMPLE.com:/%7esmith/home.html`）。
- `:1175-1179`：归一化后等价的两个 URI 可假定标识同一资源，任何 HTTP 组件都可执行归一化；因此不同资源不应使用归一化后等价的 URI 标识。

这段留白解释了为什么「源站与应用自己做了归一化、CDN 却按原始字符串入键」会造成缓存键混淆：规范本身不强制哪一种。

## 2. nginx 的 `ngx_http_parse_complex_uri` 逐段读

`nginx/src/http/ngx_http_parse.c:1285-1315` 定义函数签名与初始状态：

```c
ngx_http_parse_complex_uri(ngx_http_request_t *r, ngx_uint_t merge_slashes)
```

状态枚举包括 `sw_usual`、`sw_slash`、`sw_dot`、`sw_dot_dot`、`sw_quoted`、`sw_quoted_second`（`:1288-1295`），`p = r->uri_start`、`u = r->uri.data`（`:1303-1304`），即**原地改写 `r->uri`**，并清空 `r->uri_ext` 与 `r->args_start`（`:1305-1306`）；若 `r->empty_path_in_uri` 为真先补 `/`（`:1308-1310`）。

### 2.1 重复斜杠与点段入口

`sw_slash` 分支（`:1405-1425`）：

- `case '/'`（`:1410-1414`）：若 `merge_slashes` 为假才保留斜杠，为真则直接吞掉（合并 `//`）。
- `case '.'`（`:1415-1418`）：进入 `sw_dot` 并先写出 `.`。
- `case '%'`（`:1419-1422`）：记下 `quoted_state = state`，进入 `sw_quoted` 解码。

### 2.2 单段 `.` 归约

`sw_dot` 分支（`:1440-1482`）：普通字符回到 `sw_usual`；遇到 `/`（`:1453-1456`）、`?`（`:1465-1468`）、`#`（`:1469-1471`）时指针 `u--` 抹掉刚写的 `.` 并切换状态；遇到第二个 `.`（`:1457-1460`）进入 `sw_dot_dot`；遇到 `%`（`:1461-1464`）进入百分号解码；`case '+'` 设置 `r->plus_in_uri = 1`（`:1472-1474`）。

### 2.3 双段 `..` 归约与越界拒绝

`sw_dot_dot` 分支（`:1484-1510`）：遇到 `/`、`?`、`#` 时 `u -= 4` 回退 `..` 与其前导 `/`，然后循环向上寻找 `/`（`:1500-1509`）；若 `u < r->uri.data` 直接返回 `NGX_HTTP_PARSE_INVALID_REQUEST`（`:1502-1504`）。函数收尾（`:1596-1615`）还会处理未闭合的 `%` 编码（返回 `NGX_HTTP_PARSE_INVALID_REQUEST`）、末尾 `sw_dot` 回退 `u--`、末尾 `sw_dot_dot` 同样向上归约并拒绝越界。

### 2.4 百分号解码

`:1530-1580` 的 `sw_quoted` / `sw_quoted_second` 逐字符解析 `%HH`：先取高 4 位（`:1540-1548`）再取低 4 位（`:1556-1576`），合成 `ch = (decoded << 4) + ...` 后回到 `quoted_state` 重新参与路径状态机。这意味着 `%2e%2e` 会被解码为 `..` 并执行双点段归约，`%2f` 会被解码为 `/` 并参与斜杠与合并逻辑。

### 2.5 `merge_slashes` 默认值

`nginx/src/http/ngx_http_core_module.c:269-274` 定义 `merge_slashes` 指令及其配置偏移；`:3602` 初始化为 `NGX_CONF_UNSET`；`:3648` 通过 `ngx_conf_merge_value(conf->merge_slashes, prev->merge_slashes, 1)` 给出**默认开启**。

**审计含义**：`/a/./b`、`/a//b`、`/%61/b` 在 nginx 默认配置（单点段归约、`merge_slashes on`、`%xx` 解码）下都会归约为同一 `r->uri`（`/a/b`），而 `/a/../b` 会归约为 `/b`——它与 `/b` 等价，并不属于 `/a/b` 这一组，设计等价断言时不能混在一起。若 CDN 按未归一化原始路径入键，或源站不同 location 对原始路径与归一化路径有不同鉴权逻辑，就会出现「键不同但资源同」或「键同但资源不同」的失配。OWASP 因此要求「在 CDN、反向代理与源站应用相同的 URL 归一化与参数处理」（`Web_Cache_Security_Cheat_Sheet.md:55,95`），Cloudflare 也明确建议启用 URL 归一化时同步 Normalize URLs to origin（`cache-keys.mdx:47`、`cache-rules/settings.mdx:225`）。

## 3. OWASP Web Cache Security 速查表逐节拆解

`OWASP/cheatsheets/Web_Cache_Security_Cheat_Sheet.md` 共 7 节 Best Practices + Do's and Don'ts，直接对应本专题研究问题：

| 节 | 行号 | 核心规则 |
| --- | --- | --- |
| 引言与风险分类 | `:7-17` | 敏感响应暴露、缓存投毒、缓存欺骗、缓存键混淆、跨租户泄漏五类风险；`:16` 明确键混淆源于缓存与源站在 URL 归一化、查询参数、头或路由上的分歧 |
| 原则 | `:22` | 把可缓存性与缓存键设计视为**应用授权模型的一部分** |
| 1 响应分类 | `:24-45` | 默认禁止认证/个性化/租户响应共享；`no-store` 禁止存储、`private` 仅私有缓存、`no-cache` 允许存储但须验证；`:31` 点名 `Set-Cookie` 不阻止缓存；`:33` 切到 `no-store` 时须清理旧条目 |
| 2 完整缓存键 | `:47-64` | 每个能改变可缓存响应的请求输入必须入键或被拒绝；含方法/scheme/host/归一化路径/相关查询串；Vary 用于表示选择头；`:53` **不要用 `Vary: Cookie` 当通用授权边界**；`:54` 租户与用户标识从服务端认证上下文导出；`:55-56` 各层归一化一致、拒绝歧义请求；`:64` 不要把令牌/API 密钥放进键（键常入日志） |
| 3 防投毒 | `:66-76` | 未入键输入不得影响可缓存响应（`:68`）；只缓存显式共享路由；不让未入键头或 GET body 改变响应（`:71`）；只信任可信代理写入的 `Forwarded`/`X-Forwarded-*`（`:72`）；规范 host/scheme 再生成链接或重定向（`:73`）；静态与动态路由按主机或明确路径命名空间隔离（`:75`） |
| 4 防欺骗 | `:78-86` | 缓存资格基于 allowlist 路由与响应策略，不只按扩展名（`:82`）；动态路由拒绝意外路径段与静态化后缀（`:83-84`）；校验扩展名与 `Content-Type` 一致（`:85`）；仅在证明不影响路由/授权/内容后才忽略查询串（`:86`） |
| 5 层间策略协同 | `:88-97` | 显式分别定义浏览器与共享缓存寿命；审查覆盖源站 `Cache-Control` 或按状态码/路径/扩展名缓存的 CDN 规则；给错误页、重定向、认证响应明确策略；各层归一化一致，CDN 归一化时同步回源；敏感路由策略缺失/畸形/冲突时 fail closed |
| 6 应用级缓存 | `:99-108` | HTTP 缓存关闭也不代表安全；返回缓存数据前仍执行授权；键含租户与授权维度；缓存命中不得绕过对象级/租户级检查；键格式版本化；限制管理接口 |
| 7 完整路径测试 | `:110-119` | 穿过生产 CDN/代理路径；双用户/双租户测试；逐项改动头/查询串/Cookie/路径验证缓存行为；追加静态后缀与意外路径段；测试授权变更、登出、内容更新与清理；记录缓存状态但不记录密钥与敏感响应体 |
| Do's and Don'ts | `:121-141` | `:128` 验证每个改变响应的输入入键或被拒绝；`:131` 双身份双租户穿生产路径；`:136` 反模式：假设认证/Cookie/TLS/Set-Cookie 自动阻止缓存；`:139` 反模式：把 `Vary: Cookie` 当授权设计；`:141` 反模式：以为清理单个投毒条目就修复了漏洞 |

补充两份 OWASP 速查表：

- `OWASP/cheatsheets/HTTP_Headers_Cheat_Sheet.md:78-89`：`Cache-Control` 用于对敏感响应发 `no-store` 禁止兼容缓存存储；`:89` 特别指出 `no-store` **不控制所有存储机制**（Cache API 不遵循 HTTP 缓存头），须显式把敏感响应排除在应用管理缓存外并清理已有条目。`:159-168` 说明当 `Access-Control-Allow-Origin` 依赖请求 `Origin` 时应发 `Vary: Origin`；`:395` 提醒 nginx `add_header` 的继承规则可能导致在 `location` 中新增 `add_header Cache-Control` 时静默丢失上层安全头。
- `OWASP/cheatsheets/Session_Management_Cheat_Sheet.md:73-75,101-107` 说明会话 ID 可通过 Cookie、URL 参数、GET 参数、隐藏表单或自定义头交换，应把接受机制收敛到仅 Cookie；这与「会话标识进入 URL 后可能被写入缓存键、日志与 Referer」直接相关。

## 4. MDN 缓存指南与头参考的对照

`MDN/files/en-us/web/http/guides/caching/index.md`：

- `:18-32`：区分私有缓存（浏览器）与共享缓存（代理、CDN）；个性化内容只应进入私有缓存，需 `private`；`:32` 明确「Cookie 的存在并不总意味着响应私有，单靠 Cookie 不使响应私有」。
- `:42-45`、`:354-365`：不推荐 kitchen-sink 头堆叠（`no-store, no-cache, max-age=0, must-revalidate, proxy-revalidate`），因为托管缓存可能有意不按 HTTP 规范运作，应阅读其文档并用其自身机制控制；担心共享缓存时可组合 `no-cache, private`。
- `:56-68`：托管缓存可按配置显式操控，此时 `Cache-Control: no-store` 只是对规范缓存的声明，不必然控制托管缓存行为。
- `:74-93`：启发式缓存与「建议几乎所有响应显式指定 `Cache-Control`」。
- `:153-182`：Vary 用于内容协商，但 `User-Agent` 变体过多会严重降低命中率；`:182` **应用用 Cookie 防止他人复用个性化内容时，应指定 `Cache-Control: private`，而不是把 Cookie 放进 Vary**。
- `:312-342`：`no-store` 防止存储但不删除已存储条目；`:368-374` 说明 `no-store` 会使浏览器失去 BFCache 等能力，因此不应急于滥用，可考虑 `private` + `no-cache`。
- `:482`：请求合并（collapsed requests）下，个性化响应应加 `private` 避免被合并共享。

## 5. 对照表：规范化与策略一致性

| 检查点 | 规范/源码依据 | 失配后果 | 审计动作 |
| --- | --- | --- | --- |
| 路径 `.`/`..`/`%xx`/重复 `/` 归约 | `ngx_http_parse.c:1285-1615`、`ngx_http_core_module.c:3648`；`rfc9110.xml:1141-1179` | 同资源多键或不同资源同键 | 对齐 CDN、代理、源站归一化并同步回源 URL |
| 查询参数裁剪 | `cache-keys.mdx:75-95`；`Web_Cache_Security_Cheat_Sheet.md:86` | 参数影响路由/鉴权却被忽略 → 投毒 | 逐参数证明不影响响应后才排除 |
| 主机与转发头 | `cache-keys.mdx:21-29,139-144`；`Web_Cache_Security_Cheat_Sheet.md:56,72-73` | 主机头反射进缓存响应 → 投毒 | 只信任可信代理写入的转发头，拒绝冲突主机信息 |
| 静态后缀与扩展名 | `cache-deception-armor.mdx:13-29`；`Web_Cache_Security_Cheat_Sheet.md:78-86` | 个性化响应被当静态缓存 → 欺骗 | 动态路由拒绝意外后缀，校验扩展名与 `Content-Type` |
| 敏感响应指令 | `rfc9111.xml:1979-1983`；`Web_Cache_Security_Cheat_Sheet.md:28-33`；`HTTP_Headers_Cheat_Sheet.md:78-89` | 旧条目或应用缓存泄漏 | `no-store` + 清理旧条目 + 应用级授权复核 |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`httpwg/http-core` 提交 `bde37f634681bd5462568b73aa722af9c9a3ef5e`（IETF Trust 文档许可）、`varnishcache/varnish-cache` `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e` 与 `nginx/nginx` `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（BSD-2-Clause）、`cloudflare/cloudflare-docs` `1a32f045780625361212566fe08c07ca1205bb79`（CC-BY-4.0）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或编译 Varnish/nginx、未配置 Cloudflare、未发送探测请求、未构造载荷或抓包，结论以固定提交为准。
