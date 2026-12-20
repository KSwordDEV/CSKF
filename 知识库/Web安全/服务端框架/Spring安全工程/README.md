# Spring Security：CORS 与安全响应头

[返回服务端框架](../README.md)

新增保存两篇完整官方技术章：CORS、Security HTTP Response Headers。两页原 HTML 自报文档版本 **7.2.1**；使用可变 `reference` 地址，没有固定源码提交，不推断本机依赖版本。

## CORS：先确定过滤顺序，再配置来源

预检请求通常不带会话 Cookie，若先按认证请求处理，可能在 CORS 决策前就被拒绝。先看原章开头的过滤顺序，再看三个配置场景：

1. `Providing a CorsConfigurationSource`：按路径指定来源和方法，核对示例使用的 `UrlBasedCorsConfigurationSource` 类型。
2. `Spring MVC Integration`：确定安全过滤链是否复用 MVC 已配置的规则，避免两处各自维护不一致的允许范围。
3. `Per-Chain Configuration`：有多条 `SecurityFilterChain` 或多个配置源 Bean 时，逐链指定使用哪一份，不依赖模糊的自动选择。

原文另含 `PreFlightRequestHandler`、`PreFlightRequestFilter` 说明，接入前确认实际依赖版本。关闭 Spring Security 的 CORS 支持不会取消浏览器的跨源限制；遇到浏览器错误要追查预检、实际响应和配置源，不能只把相关支持关闭。

## 响应头：默认项、业务策略和历史机制分开

- 先读 `Default Security Headers`，区分保留默认配置、单项调整和只启用显式列出项。原章含关闭默认项的演示，不能抽出单块当成加固基线。
- 按问题查看缓存控制、`X-Content-Type-Options`、HSTS 与 `X-Frame-Options`。代理终止 TLS 时还需结合服务端如何判断安全请求核对。
- CSP 由应用选择策略；区分执行策略和报告策略。不要把原文示例域名当作业务允许列表。
- Referrer Policy、Permissions Policy、Clear Site Data 的用途不同，应按页面功能、来源和清理场景决定，不能统一套用。
- 自定义响应头见 Static Headers、Headers Writer 和 `DelegatingRequestMatcherHeaderWriter`，注意匹配条件决定哪些请求得到响应头。
- HPKP、Feature Policy、X-XSS-Protection 等历史机制原样保留。HPKP 原章明确不再推荐，不作为新项目建议；旧浏览器行为不能自动延伸到当前版本。

浏览器机制和相邻条件可展开[MDN 浏览器安全](../../浏览器边界/MDN浏览器安全/README.md)及[常规 Web 漏洞与变体](../../常见漏洞与变体/README.md)。

## 本机全文与核验

本机入口：`知识库/Web安全/服务端框架/Spring安全工程/本地阅读/README.md`。每章分别保存原始 HTML、Markdown 阅读稿、来源和图片清单，全文许可待核，不随公开仓库分发。原 HTML 只作原件，不直接执行。

主会话独立核对两章 **22 个标题、110 段正文、68 个代码块**：代码内容、缩进、空行及顺序相同，Java、Kotlin、XML、HTTP 示例分支全部保留。CORS 有 1 个提示表（1 行、2 格），Markdown 补的空表头不算原数据；不是一张独立业务数据表。4 项原文/阅读稿摘要与本地链接通过，正文 `img` 为 0。

CSRF 候选触发采集器挑战判定后停止该来源，响应体未保留，不能确认真实挑战还是误匹配。CSRF、会话、请求授权和错误响应章不在本批实收范围。没有编译、启动应用或运行配置测试；示例含省略号，不是完整项目。原章一处 AsciiDoc 交叉引用未解析，保留原样。

## 出处

- [Spring Security — CORS](https://docs.spring.io/spring-security/reference/servlet/integrations/cors.html)
- [Spring Security — Security HTTP Response Headers](https://docs.spring.io/spring-security/reference/servlet/exploits/headers.html)
- 发布者：Spring Security 官方文档；2026-12-20 UTC 取得。版本依据为原 HTML 的 `data-page-version="7.2.1"`，不将 HTTP 日期当作发表日期。
- 作者、固定提交与网页许可待核；精确取得时间、HTTP 信息及 SHA-256 保留于各篇本机来源说明。
- 本页中文导读为本项目补写，MIT；不改变第三方全文的许可状态。
