# Web 缓存投毒与缓存欺骗（R-AUDIT-05）

本页面向授权测试、代码审计与检测工程，拆解「缓存键与 `Vary`、未认证或个性化响应的共享缓存、`Host`/`:authority` 与路径归一化混淆、CDN 规则与应用级缓存差异」这条链路，并给出可核对的上游条款、日志字段、误报边界与修复检查项。

证据状态：**文档核对**。内容来自 RFC 9111、RFC 9110 与 OWASP CheatSheetSeries 的静态阅读，未在真实 CDN、第三方站点或生产代理上测试，也不提供针对真实域名的利用步骤。所有实验仅限已授权的隔离靶场、回环或私网地址（`127.0.0.1`、`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、文档网段 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`，测试域名 `lab.test`）。

## 1. 范围与占位符

- 覆盖：共享缓存（CDN、反向代理）与浏览器/应用私有缓存的判定差异；缓存键组成；`Vary` 失配；未认证响应与带 `Set-Cookie`/`Authorization` 的响应；`Host`/`:authority`/`Forwarded` 与路径后缀混淆；缓存投毒与缓存欺骗的检测和修复。
- 不在范围：真实第三方 CDN/站点探测、绕过真实鉴权、投毒真实用户流量、真实域名或凭据。
- 占位符：`<TARGET_HOST>`、`<TARGET_URL>`、`<CACHE_KEY>`、`<PATH>`、`<HEADER_NAME>`、`<HEADER_VALUE>`、`<SESSION_A>`、`<SESSION_B>`、`<TEST_TENANT>`。示例主机只用 `lab.test` 或 `127.0.0.1:<PORT>`。
- 相关入口：[缓存相关测试](../../操作命令卡/缓存测试.md)、[Web Cache 欺骗笔记](../../机制与测试教程/Web安全学习笔记/source/vuln/webcache.rst)。另有本地阅读材料 `HackTricks-Web专题/src/pentesting-web/cache-deception/cache-poisoning-via-url-discrepancies.md`（该目录受 Git 忽略规则管理，不纳入公开导航链接）。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 缓存键与 `Vary`

RFC 9111 第 251-264 行（[rfc9111.txt](上游原文/RFC9111/rfc9111.txt)）定义缓存键由请求方法和目标 URI 等组成，并指出常见缓存只按 URI 为 GET 响应建键：

> The "cache key" is the information a cache uses to choose a response and is composed from, at a minimum, the request method and target URI used to retrieve the stored response; ... many HTTP caches in common use today only cache GET responses and therefore only use the URI as the cache key.

同一规范第 4.1 节（第 526-537 行）要求：若已存响应含 `Vary`，缓存必须把其中列出的请求头与原请求逐项匹配，否则不得直接重用；第 556-557 行规定含 `*` 的 `Vary` 永不匹配；第 540-554 行把规范化后的头值比较与“缺失字段”也纳入匹配条件。也就是说，业务若按 `Accept-Language`、`X-Device`、`Cookie` 等头改变响应内容，却未把这些头纳入缓存键（或未在 `Vary` 声明、或上游代理未转发），不同用户或不同头部变体就会读到同一个键下的旧响应。

OWASP CheatSheet（[Web_Cache_Security_Cheat_Sheet.md](上游原文/CheatSheetSeries/Web_Cache_Security_Cheat_Sheet.md) 第 47-64 行）把规则写成“每个能改变缓存响应的请求输入，要么进入缓存键，要么在该路由被拒绝”。注意两点：

- `Vary: Cookie` 不能当作通用授权边界，个性化响应应直接禁止共享缓存。
- 应用级缓存键不要放会话令牌、API Key 等秘密，因为键常出现在日志和管理界面；应按环境、资源版本、租户、资源类型、资源 ID 组成结构化键（同文第 59-62 行）。

### 2.2 未认证响应、`Authorization` 与缓存指令

RFC 9111 第 282-300 行（[rfc9111.txt](上游原文/RFC9111/rfc9111.txt)）给出缓存存储响应的硬条件，其中共享缓存部分要求：

> * if the cache is shared: the private response directive is either not present or allows a shared cache to store a modified response; ...
> * if the cache is shared: the Authorization header field is not present in the request ... or a response directive is present that explicitly allows shared caching (see Section 3.5) ...

第 3.5 节（第 455-462 行）进一步规定：带 `Authorization` 的请求，共享缓存不得用已存响应满足后续请求，除非响应含 `must-revalidate`、`public` 或 `s-maxage` 等明确允许共享存储的指令。第 1321-1350 行的 `private` 说明共享缓存不得存储未限定 `private` 的响应；第 1369-1380 行的 `public` 即使对带 `Authorization` 的请求也显式标记可缓存；第 1384-1390 行的 `s-maxage` 只针对共享缓存覆盖 `max-age`/`Expires`。

OWASP CheatSheet 第 24-45 行的分级建议可直接对照配置核对：敏感响应使用 `Cache-Control: no-store`；仅私有缓存可存但复用前必须校验的用 `private, no-cache`；`no-cache` 允许存储但要求复用前成功校验，不等于“不存储”；`Set-Cookie` 本身不会阻止共享缓存；更改为 `no-store` 不会删除已缓存条目，必须显式清理。第 36-37 行的示例响应是 `Cache-Control: no-store` 与 `Cache-Control: private, no-cache`。

### 2.3 `Host`/`:authority` 混淆与路径后缀欺骗

RFC 9110 第 7.2 节（[rfc9110.txt](上游原文/RFC9110/rfc9110.txt) 第 2412-2437 行）说明 `Host` 提供目标 URI 的主机端口信息，HTTP/2/3 中部分场景由 `:authority` 取代，并明确警告：

> Since the host and port information acts as an application-level routing mechanism, it is a frequent target for malware seeking to poison a shared cache or redirect a request to an unintended server. An interception proxy is particularly vulnerable if it relies on the host and port information for redirecting requests to internal servers, or for use as a cache key in a shared cache, without first verifying that the intercepted connection is targeting a valid IP address for that host.

这条直接对应三类问题：缓存键与源站路由使用不同的 Host 归一化；上游信任客户端可注入的 `X-Forwarded-Host`/`Forwarded`；HTTP/2 `:authority` 与 `Host` 不一致时缓存层和源站各取一个。

路径侧，OWASP CheatSheet 第 78-86 行把缓存欺骗定义为让共享缓存在“看起来可缓存”的 URL 下存储个性化内容，并举例：

> Ensure that a request such as `/account/profile/image.css` cannot resolve to the same personalized handler as `/account/profile`.
> Verify that the URL extension and response `Content-Type` agree before caching a static asset.

本地阅读材料 `cache-poisoning-via-url-discrepancies.md`（位于 `安全测试方法/本地阅读/HackTricks-Web专题/`，不纳入公开导航）汇总了常见的解析差异来源：分号矩阵参数、点号格式选择、空字节/换行、点段与反斜杠归一化、编码字符、静态目录或静态扩展名分类。核对重点是缓存层与源站对同一原始 URI 的解析结果是否一致，而不是只检查某个框架的已知后缀。

### 2.4 缓存投毒与缓存欺骗的分界

- **缓存投毒**：一个不进入缓存键的输入（如请求头、`GET` 请求体、未校验的转发头）改变了可缓存响应，且该响应被存到正常键下，后续正常用户命中。CheatSheet 第 66-77 行要求“不进入缓存键的不可信输入不得影响可缓存响应”，并禁止把未校验的请求元数据反射进缓存的 HTML、JSON、重定向或响应头；若已发生投毒，先清理所有受影响缓存层并修正键或源站行为，再恢复缓存。
- **缓存欺骗**：响应本身是个性化的，但攻击者让缓存把该响应按“静态/可缓存 URL”存储，随后从同一键读取。CheatSheet 第 78-86 行给出以白名单路由和响应策略判定缓存资格、动态路由拒绝多余路径段与静态后缀、扩展名与 `Content-Type` 一致等要求。

### 2.5 CDN 规则与应用级缓存的差异

CheatSheet 第 88-97 行指出，源站安全的缓存策略会被 CDN 规则、反向代理覆盖或框架默认值削弱：CDN 可能按状态码、路径模式或扩展名覆盖源站 `Cache-Control`，也可能各自做 URL 归一化；要求“CDN 归一化缓存键时，把归一化后的形式也发给源站”，对缺失、格式错误或冲突的敏感路由策略采取 fail closed，并保留按 key/tag/路由组清理的机制。

第 99-109 行强调，即使关闭 HTTP 缓存，内存、数据库、分布式应用缓存仍可能泄露数据：缓存命中不能绕过对象级或租户级授权；授权决策若缓存，键必须包含完整主体、对象、动作、策略版本和短生命周期；键格式要版本化。本地笔记 [webcache.rst](../../机制与测试教程/Web安全学习笔记/source/vuln/webcache.rst) 则从“按扩展名缓存 + 忽略缓存头 + 不存在路径回退到动态页”给出经典缓存欺骗成因，可作为目标应用路由行为的对照说明。

## 3. 检测观测与核对清单

### 3.1 日志与事件字段

| 日志源 | 关键字段 | 用途 |
| --- | --- | --- |
| CDN/反向代理访问日志 | `ts`、`remote_addr`、`host`、`method`、`uri`、`status`、`cache_status`/`X-Cache`、`age`、`content_type`、`vary`、`upstream_addr`、`request_time`、`cache_key`/标签、`bytes_sent` | 判断同一键是否被错误复用；对齐缓存命中与源站路由 |
| 源站访问日志 | `host`、`request_uri`、`status`、`content_type`、`cache_control`、`vary`、`set_cookie`（只记存在性）、`authorization_present`（布尔）、`upstream_route` | 核对响应是否含敏感会话标记、扩展名与内容类型是否一致 |
| 代理/网关重写与审计 | 路由规则 ID、Host 归一化结果、清理（purge）事件、转发头清洗标记 | 发现规则覆盖、异常清除、Host/路径归一化差异 |
| WAF/边缘安全日志 | 规则 ID、命中头名、动作、状态码 | 发现异常 `Host`/转发头/路径段探测；不要记录 Cookie 与令牌值 |

日志脱敏要求：不得落盘 `Cookie`、`Authorization`、会话 ID、完整查询串中的令牌；只保留头名或“是否存在”的布尔值。

### 3.2 判据与误报边界

| 可疑信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 认证/个性化路由出现 `cache_status=HIT` 且响应含 `Set-Cookie` 或 HTML | 用两个测试会话（`<SESSION_A>`、`<SESSION_B>`）在授权靶场交叉核对，确认是否 A 的内容被 B 读到 | 公共页面、登录页壳层、CDN 统一错误页 |
| 单个异常请求后，正常用户命中同一键的异常内容 | 观察异常请求的未键控头/路径变体与随后 `HIT` 的时间关系，记录 `cache_key` | A/B 测试、设备适配、灰度规则、合规地理页面 |
| 静态后缀 URL 返回 `text/html` 且正文含账户字段 | 检查扩展名与 `Content-Type` 不一致、动态路由是否接收多余路径段 | 前端路由回退、单页应用、图片占位页 |
| `Cache-Control`/`Vary` 与源站实际输出不一致 | 对比应用下发的头、代理转换后的头与 CDN 规则日志 | 代理按规范重写 `Age`、合并 `Vary`、补充 `Accept-Encoding` |
| 清除（purge）或缓存键变更后再次出现旧内容 | 检查 purge 范围、标签过期、边缘节点未同步 | 发布回滚、长 TTL 公共静态资源、健康检查缓存 |

ATT&CK 映射：本页只描述 Web 缓存缺陷的机制与检测，不凭猜测填 Technique ID；**写卡时核对**具体行为与最终编号。

### 3.3 核对清单

- [ ] 每个路由有显式缓存策略；认证、个性化、租户相关响应默认 `no-store` 或 `private`，不误标 `public`/`s-maxage`。
- [ ] 所有能改变响应的请求头/参数都进入缓存键或有 `Vary` 且被代理原样转发；不把 `Vary: Cookie` 当授权边界。
- [ ] 缓存层、反向代理与源站使用同一套 Host、scheme、路径、参数归一化规则；拒绝冲突 Host、重复参数与畸形路径编码。
- [ ] 动态路由拒绝意外路径段与静态后缀；缓存前核对 URL 扩展名与该响应的 `Content-Type`。
- [ ] CDN 规则不静默覆盖源站 `Cache-Control`；对敏感路由缺失/冲突策略 fail closed；清理流程可按 key/tag 验证。
- [ ] 应用级缓存键包含环境、租户、资源与授权相关维度，不把令牌/密钥写入键；命中后仍执行对象级授权。
- [ ] 在隔离靶场用 `<SESSION_A>`/`<SESSION_B>` 两个测试账号按同一路径请求，确认任一响应不包含另一账号数据；记录日志字段与结论，不把单次响应差异直接判为漏洞。
- [ ] 监控覆盖认证路由的异常命中、静态后缀返回 HTML、异常 `Host`/转发头探测与 purge 事件。

## 4. 来源与许可

- 上游原文：OWASP CheatSheetSeries（<https://github.com/OWASP/CheatSheetSeries>，固定提交 `43afc3e61edbd454d7ac72597a95602bd13d16f0`，取得日期 2026-12-24，许可 CC BY-SA 4.0，见 [LICENSE.md](上游原文/CheatSheetSeries/LICENSE.md)）；RFC 9111（<https://www.rfc-editor.org/rfc/rfc9111.txt>，2022 年 6 月，取得日期 2026-12-24）；RFC 9110（<https://www.rfc-editor.org/rfc/rfc9110.txt>，2022 年 6 月，取得日期 2026-12-24）。上游为非 MIT 许可，**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**文档核对**。适用条件：仅用于授权隔离靶场、资产自查与日志核对；不构成对真实第三方站点的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
