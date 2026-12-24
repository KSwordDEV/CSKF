# Spring Security 过滤器链与授权规则

本专题以 Spring Security 开源仓库（标签 `7.2.1`，标注标签对象 `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`）为样本，拆解 Servlet 请求从进入 Spring Security 到被授权或拒绝的完整机制链路：`@EnableWebSecurity` 与 `WebSecurityConfiguration` 的装配入口、`WebSecurity`/`HttpSecurity` 构建状态机与默认 Configurer、`FilterOrderRegistration` 排序、`FilterChainProxy` 多链首匹配、`StrictHttpFirewall`/`DefaultHttpFirewall` 默认拒绝面、`RequestMatcher` 与 `PathPatternRequestMatcher` 路径语义、`AuthorizeHttpRequestsConfigurer` 与 `RequestMatcherDelegatingAuthorizationManager` 映射规则、`AuthorizationFilter`、内置授权管理器与表达式、`@EnableMethodSecurity` 与四类方法拦截器、`SecurityContextHolderFilter` 与默认仓储的加载/保存条件、`SessionManagementConfigurer` 与 `SessionManagementFilter`、CSRF 令牌匹配/仓库/XOR 掩码与 `spa()`、`ExceptionTranslationFilter` 异常分派、匿名认证与表单/Basic 认证过滤器、Bearer/JWT 资源服务器（`DefaultBearerTokenResolver`、`BearerTokenAuthenticationFilter`、`JwtAuthenticationProvider`、`NimbusJwtDecoder`、`JwtValidators` 与 401/403 响应）。重点不在“如何配置某个过滤器”，而在“一次请求经过哪些链选择、默认值、顺序约束、首匹配与失败分支，以及哪些静态可见的配置边界”。

内容全部来自公开仓库固定提交的源码、文档与元数据的静态阅读和文本分析。没有安装、编译、启动或执行 Spring Security、JDK、Maven、Gradle、Spring Boot 或任何应用服务器与测试；没有运行任何请求、认证、授权、方法调用、会话、CSRF 或 JWT 解码流程；没有对任何真实目标做探测。归档并逐字节保留 90 个选定上游文件（合计 1,091,249 字节、29,201 行，单文件最大 `docs/modules/ROOT/pages/servlet/authorization/method-security.adoc` 为 101,025 字节、3,350 行），根目录 `LICENSE.txt` 为 Apache-2.0（SPDX：`Apache-2.0`，11,359 字节、按换行符计数 201 行），并含 `notice.txt`（1,045 字节、20 行）。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位/固定版本/静态边界、仓库取舍与总体架构、过滤器链装配/构建状态机/默认配置、多链首匹配与 HTTP 防火墙、请求匹配器与路径语义、授权 DSL/映射管理器/`AuthorizationFilter`、内置授权管理器与表达式、授权失败配置与观测边界、方法安全、SecurityContext 持久化与仓储、会话管理、CSRF 防护、异常处理/匿名认证/认证过滤器、OAuth2 与 JWT 资源服务器、版本差异/常见错误配置/观测点与盲区 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-过滤器链装配与排序注释.md](拆解注释/01-过滤器链装配与排序注释.md) | `@EnableWebSecurity` 导入、`WebSecurityConfiguration`/`WebSecurity` 构建与回退、`HttpSecurityConfiguration` 默认链、`HttpSecurity` 过滤器注册与同位置语义、`FilterOrderRegistration` 顺序表、`AbstractConfiguredSecurityBuilder` 状态机、`FilterChainProxy` 首匹配与清理、`DefaultSecurityFilterChain`、`StrictHttpFirewall`/`DefaultHttpFirewall` 拒绝路径、`DefaultRequestRejectedHandler`（26 处节选） |
| [拆解注释/02-请求匹配器与授权首匹配注释.md](拆解注释/02-请求匹配器与授权首匹配注释.md) | `RequestMatcher` 与 `MatchResult`、`RequestMatchers` 组合器、`AndRequestMatcher`/`OrRequestMatcher`、`AbstractRequestMatcherRegistry` 的 anyRequest 与前导斜杠校验、`PathPatternRequestMatcher` 与 `HttpMethodRequestMatcher`、`RequestMatcherDelegatingAuthorizationManager` 首匹配与 Builder 断言、`AuthorizeHttpRequestsConfigurer` DSL 与 `hasVariable`、`AuthorizationFilter`、`AuthorizationManager`/`AuthorizationDecision`、`AuthorityAuthorizationManager`、`AuthenticatedAuthorizationManager`、`WebExpressionAuthorizationManager`、`WebSecurityExpressionRoot`、`ObservationAuthorizationManager`（28 处节选） |
| [拆解注释/03-方法安全注释.md](拆解注释/03-方法安全注释.md) | `@EnableMethodSecurity` 开关/代理模式/`offset`、`PrePostMethodSecurityConfiguration` 四个切点与可选注入、`DeferringMethodInterceptor`、`setImportMetadata`、`AuthorizationInterceptorsOrder`、`AuthorizationManagerBeforeMethodInterceptor`、`PreAuthorizeAuthorizationManager`、`PostAuthorizeAuthorizationManager`、`AuthorizationManagerAfterMethodInterceptor`、`PreFilterAuthorizationMethodInterceptor`、`PostFilterAuthorizationMethodInterceptor`、`DefaultMethodSecurityExpressionHandler`（19 处节选） |
| [拆解注释/04-上下文会话与CSRF注释.md](拆解注释/04-上下文会话与CSRF注释.md) | `SecurityContextConfigurer` 的 `requireExplicitSave` 分支与默认仓储、`SecurityContextHolderFilter`、`SecurityContextPersistenceFilter`、`SecurityContextRepository`、`HttpSessionSecurityContextRepository` 读取/保存条件、`DelegatingSecurityContextRepository` 优先级、`SessionManagementConfigurer` 与 `SessionManagementFilter`、`CsrfFilter` 默认匹配与常量时间比较、`CsrfConfigurer` 与 `spa()`、`HttpSessionCsrfTokenRepository`、`CookieCsrfTokenRepository`、`XorCsrfTokenRequestAttributeHandler`、`CsrfTokenRequestAttributeHandler`、`SpaCsrfTokenRequestHandler`（28 处节选） |
| [拆解注释/05-异常处理与OAuth2资源服务器注释.md](拆解注释/05-异常处理与OAuth2资源服务器注释.md) | `ExceptionHandlingConfigurer` 默认处理器/入口、`ExceptionTranslationFilter` 异常查找与分派、`AccessDeniedHandlerImpl`、`AnonymousAuthenticationFilter`、`LoginUrlAuthenticationEntryPoint`、`AbstractAuthenticationProcessingFilter`、`BasicAuthenticationFilter`、`UsernamePasswordAuthenticationFilter`、`BearerTokenAuthenticationFilter` 与 DPoP 拒绝、`DefaultBearerTokenResolver`、`BearerTokenAuthenticationEntryPoint`、`BearerTokenAccessDeniedHandler`、`JwtAuthenticationProvider`、`JwtAuthenticationConverter`、`JwtGrantedAuthoritiesConverter`、`NimbusJwtDecoder`、`JwtValidators`、`OAuth2ResourceServerConfigurer` 默认注册与 `JwtConfigurer.jwkSetUri`（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `7.2.1`、标签/提交与许可、选取与排除范围、9 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `spring-security-7.2.1/...`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为 `7.2.1`（`b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 2026-12-10），根目录许可 Apache-2.0；没有自定义 `SecurityFilterChain` Bean 时回退链为 `anyRequest().authenticated()` 加 formLogin/httpBasic；`HttpSecurityConfiguration` 默认启用 CSRF、headers、sessionManagement、securityContext、requestCache、anonymous、servletApi、默认登录页与 logout，仅当容器中存在 `UrlBasedCorsConfigurationSource` Bean 时自动启用 CORS；`HttpSecurity.performBuild` 按 order 排序，`addFilterAt` 同位置顺序不确定且不覆盖既有过滤器。
2. 读第 4～5 章与 [01 注释](拆解注释/01-过滤器链装配与排序注释.md)：`FilterChainProxy` 按 `filterChains` 顺序首匹配，命中后只执行一条链，`WebSecurity.ignoring()` 生成无过滤器空链并打 WARN；`StrictHttpFirewall` 默认使用大小写敏感的方法白名单（DELETE/GET/HEAD/OPTIONS/PATCH/POST/PUT）、编码/解码 URL 黑名单、路径规范化与可打印 ASCII 检查；`PathPatternRequestMatcher` 相对 contextPath 匹配，HTTP 方法比较区分大小写。
3. 读第 6～8 章与 [02 注释](拆解注释/02-请求匹配器与授权首匹配注释.md)：`AuthorizeHttpRequestsConfigurer` 要求至少一条映射且不能有未完成映射；`RequestMatcherDelegatingAuthorizationManager` 顺序首匹配，未命中任何映射返回 `DENY`；`AuthorizationFilter` 在未授予时抛 `AuthorizationDeniedException("Access Denied", result)`，取不到认证时抛 `AuthenticationCredentialsNotFoundException`；`hasRole` 自动拼接并拒绝 `ROLE_` 前缀，`hasVariable(...).equalTo(...)` 比较函数返回值与路径变量。
4. 读第 9 章与 [03 注释](拆解注释/03-方法安全注释.md)：`@EnableMethodSecurity` 默认只开启 pre/post 四类注解，`@Secured` 与 JSR-250 需显式开启；四拦截器顺序为 PRE_FILTER 100、PRE_AUTHORIZE 200、SECURED 300、JSR250 400、SECURE_RESULT 450、POST_AUTHORIZE 500、POST_FILTER 600，`offset` 叠加到四类 pre/post 拦截器；`PreFilter` 忽略 `filter` 返回值且拒绝数组目标，`PostFilter` 用返回值替换方法结果；拒绝默认交 `ThrowingMethodAuthorizationDeniedHandler`（未归档）。
5. 读第 10～12 章与 [04 注释](拆解注释/04-上下文会话与CSRF注释.md)：`requireExplicitSave` 默认 true，默认注册不自动保存的 `SecurityContextHolderFilter`，默认共享仓储为 `DelegatingSecurityContextRepository(RequestAttributeSecurityContextRepository, HttpSessionSecurityContextRepository)`；`HttpSessionSecurityContextRepository` 读取用 `getSession(false)`，保存跳过 `@Transient` 与空/匿名上下文；默认 `SessionManagementFilter` 不注册（`shouldRequireExplicitAuthenticationStrategy` 在无隐式属性时返回 true）；CSRF 默认放行 GET/HEAD/TRACE/OPTIONS，默认 `XorCsrfTokenRequestAttributeHandler`，`spa()` 切到非 HttpOnly Cookie 仓库加头明文/参数掩码分流。
6. 读第 13～14 章与 [05 注释](拆解注释/05-异常处理与OAuth2资源服务器注释.md)：`ExceptionTranslationFilter` 先找 `AuthenticationException` 再找 `AccessDeniedException`，匿名/rememberMe 的访问被拒转为 `InsufficientAuthenticationException` 走 entry point，其他走 `AccessDeniedHandler`；默认 `DefaultBearerTokenResolver` 只读 `Authorization` 头；`BearerTokenAuthenticationFilter` 对 converter 异常直接走 entry point、对 DPoP 绑定令牌以 `Invalid bearer token` 拒绝；`BearerTokenAuthenticationEntryPoint` 401 始终写 `resource_metadata`，`BearerTokenAccessDeniedHandler` 403 对 OAuth2 token 主体写 `insufficient_scope`；`JwtConfigurer.jwkSetUri` 直接构建默认 `JwtValidators.createDefault()` 的解码器（不含 issuer/audience 校验），只有 `withIssuerLocation` 才附加 `JwtIssuerValidator`。
7. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署规则；第 7 节列出未归档类与隔离验证设计，未执行。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入并按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容、许可与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)；[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `spring-projects/spring-security` 标签 `7.2.1`（标注标签对象 `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`，归档取得日期 2026-12-22）的 90 个选定文件（根目录/许可与官方文档 10 个；过滤器链代理与防火墙 9 个；`HttpSecurity` 构建器与 Configurer 14 个；请求匹配器 8 个；授权决策与首匹配 10 个；异常处理与认证过滤器 9 个；SecurityContext、会话与 CSRF 11 个；方法安全 10 个；OAuth2 与 JWT 资源服务器 9 个），共 1,091,249 字节、29,201 行（按换行符计数），单文件最大 `docs/modules/ROOT/pages/servlet/authorization/method-security.adoc`（101,025 字节、3,350 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、16,590 字节，SHA-256 为 `19c5a1d90134c092f25edbf920234a34ec927ce2a96e0792c6723f09024ff9a0`）。行号均相对 `上游原文/spring-security-7.2.1/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 129 处上游原文精确节选，代码字符未改动，覆盖去重后 70 个归档文件）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有过滤器装配、链匹配、授权、方法安全、上下文/会话、CSRF、异常分派、Bearer 解析与 JWT 解码语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Spring Security、JDK、Maven、Gradle、Spring Boot、Servlet 容器、Nimbus JOSE 或任何测试；未执行任何请求、认证、授权、方法调用、会话、CSRF、JWT 解码、探测或隔离验证（仅从 GitHub 克隆固定标签的 Git 对象并读取归档及本地文本校验）。
- 已知缺口：未归档测试与夹具、未选模块与大量被引用类（如 `HttpStatusRequestRejectedHandler`、`DefaultHttpSecurityExpressionHandler`、`AuthorizationManagers`、`AuthoritiesAuthorizationManager`、`MethodSecuritySelector`、`AuthorizationMethodPointcuts`、`ThrowingMethodAuthorizationDeniedHandler`、`BearerTokenAuthenticationConverter`、`OAuth2ProtectedResourceMetadataFilter`、`MappedJwtClaimSetConverter`、`JwtIssuerValidator`、`JwtTimestampValidator`、`JwtTypeValidator`、`X509CertificateThumbprintValidator`、`DefaultCsrfToken`、`Http403ForbiddenEntryPoint` 等），其行为只能以归档中的引用签名、默认值与异常文本为上限；静态边界包括无自定义链时的回退规则、`ignoring()` 无过滤器空链、`addFilterAt` 同位置顺序不确定且不覆盖、默认 `requireExplicitSave=true` 不自动保存、默认不注册 `SessionManagementFilter`、`DefaultRequiresCsrfMatcher` 方法名大小写敏感、`hasVariable(...).equalTo(...)` 函数返回 null 可能空指针、`JwtGrantedAuthoritiesConverter` 对 Collection 采用 unchecked 强转、`JwtConfigurer.jwkSetUri` 与 `JwtValidators.createDefault()` 不校验 issuer/audience、DPoP 绑定令牌按 Bearer 提交被拒、方法安全同类自调用不经过代理（基于 `mode=PROXY` 的静态推断）等；均未复现运行后果。详见 [机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)。

## 来源与许可摘要

- 上游：<https://github.com/spring-projects/spring-security>，标签 `7.2.1`（标注标签对象 `04d776c5399fdb94c6150572a1d7adfb33f272d3`），解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 2026-12-10T08:06:03+00:00，标签时间 2026-12-18T00:46:08+00:00，取得日期 2026-12-22。根目录 `LICENSE.txt` 为 Apache License 2.0 正文（11,359 字节；按换行符计数 201 行，`splitlines()` 为 202 行，无末尾换行，归档保留原字节），`notice.txt` 为 NOTICE（1,045 字节、20 行）；SPDX 许可标识为 `Apache-2.0`。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/spring-security-7.2.1/` 共 90 个文件、1,091,249 字节、29,201 行，单文件最大 `docs/modules/ROOT/pages/servlet/authorization/method-security.adoc`（101,025 字节），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；无 CRLF、无 BOM，仅 `LICENSE.txt` 无末尾换行。
- 仅登记未复制：仓库其余模块、测试与夹具、构建/CI 配置、第三方依赖（Spring Framework、Jakarta Servlet、Nimbus JOSE+JWT 等）源码、真实 Servlet 容器与应用服务，以及任何 Sigma/YARA/Suricata 等检测规则；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 Apache-2.0 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)。

## 相邻目录

- 上级导航：[服务端框架](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Spring安全工程](../Spring安全工程/README.md)（Spring Security CORS 过滤链与响应头，可与本专题过滤器链装配与响应头顺序对照）
- 相邻专题：[CSRF防护](../../CSRF防护/README.md)（同步器令牌与 Double Submit 思路，可与 `CsrfFilter`/`XorCsrfTokenRequestAttributeHandler` 对照）
- 相邻专题：[Cookie与会话](../../Cookie与会话/README.md)（Cookie 属性、签名与存储语义，可与 `CookieCsrfTokenRepository` 与 HttpSession 对照）
- 相邻专题：[JWT安全集成](../../JWT安全集成/README.md)（JWT 验签与 claims 校验，可与 `NimbusJwtDecoder`/`JwtValidators` 对照）
- 相邻专题：[OAuth与OIDC](../../OAuth与OIDC/README.md)（OAuth2/OIDC 流程与代理会话，可与 Bearer 资源服务器对照）
- 相邻专题：[登录与恢复](../../登录与恢复/README.md)（认证入口、表单登录与恢复流程，可与认证过滤器与 `ExceptionTranslationFilter` 对照）
- 相邻专题：[安全响应头](../../安全响应头/README.md)（响应头策略，可与 `HeaderWriterFilter` 在链中的位置对照）
- 相邻专题：[CORS与跨域消息](../../CORS与跨域消息/README.md)（CORS 规则与预检处理，可与 `CorsFilter` 顺序对照）
- 相邻专题：[代理与请求解析](../../代理与请求解析/README.md)（路径归一化与转发头语义，可与 `StrictHttpFirewall` 与 `PathPatternRequestMatcher` 对照）
- 相邻专题：[多因素认证](../../多因素认证/README.md)（多因素流程，可与认证成功后的权限合并分支对照）
- 相邻专题：[对象权限](../../对象权限/README.md)（资源级授权，可与 `AuthorizationManager` 与表达式授权对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
