# 上游原文说明：Spring Security 7.2.1

本目录是专题 [Spring Security 过滤器链与授权规则](../README.md) 的上游原文归档。内容为 GitHub 仓库 `spring-projects/spring-security` 标签 `7.2.1`（标签对象 `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`）的 90 个选定文件，按仓库相对路径原样保存在 `spring-security-7.2.1/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 Spring Security 或任何 JDK、构建工具与依赖，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/spring-projects/spring-security>，标签 `7.2.1` 为 annotated tag，标签对象 `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`；标签时间 `2026-12-18T00:46:08+00:00`，tagger 为 `Spring Builds <spring-builds@users.noreply.github.com>`。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "7.2.1^{}"` 均返回该提交。
- 根目录许可：Apache License 2.0（SPDX：`Apache-2.0`）。归档随附 `spring-security-7.2.1/LICENSE.txt`（Apache-2.0 许可正文，11,359 字节，按 `\n` 计 201 行；文件无末尾换行，按原字节保留）与 `spring-security-7.2.1/notice.txt`（Apache 2.0 第 4(d) 条 NOTICE，1,045 字节、20 行）。所选源文件、文档与元数据未改动任何字符；各源文件头部保留 Apache-2.0 许可声明。
- 归档同时保留 `spring-security-7.2.1/README.adoc`（101 行、4,919 字节，项目说明与文档入口）、`spring-security-7.2.1/gradle.properties`（23 行、849 字节，项目版本与构建属性），以及 `docs/modules/ROOT/pages/` 下 6 篇官方文档：`servlet/architecture.adoc`（过滤器链与架构）、`servlet/authorization/architecture.adoc`（授权架构）、`servlet/authorization/authorize-http-requests.adoc`（请求授权配置）、`servlet/authorization/method-security.adoc`（方法安全）、`servlet/exploits/csrf.adoc`（CSRF 防护）、`servlet/oauth2/resource-server/jwt.adoc`（OAuth2 资源服务器 JWT），用于核对项目定位、配置语义与默认行为说明。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 Apache-2.0 条款与本库自写 Markdown 的许可约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)。

## 选取与排除

- 选取原则：围绕“`@EnableWebSecurity` 装配过滤器链 → `HttpSecurity`/`WebSecurity` 构建器与 `FilterOrderRegistration` 排序 → `FilterChainProxy` 首匹配与防火墙 → 请求匹配器（`PathPatternRequestMatcher` 与组合器）→ `RequestMatcherDelegatingAuthorizationManager` 首匹配与未匹配拒绝 → 表达式/角色/认证状态授权 → 方法安全拦截器 → SecurityContext 持久化、会话管理与 CSRF → 异常处理与认证过滤器 → OAuth2/JWT 资源服务器”这条主线，选取直接参与这些机制的原始源码、官方文档、元数据与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、许可与官方文档（10 个）：`LICENSE.txt`、`notice.txt`、`README.adoc`、`gradle.properties`、`docs/modules/ROOT/pages/servlet/architecture.adoc`、`docs/modules/ROOT/pages/servlet/authorization/architecture.adoc`、`docs/modules/ROOT/pages/servlet/authorization/authorize-http-requests.adoc`、`docs/modules/ROOT/pages/servlet/authorization/method-security.adoc`、`docs/modules/ROOT/pages/servlet/exploits/csrf.adoc`、`docs/modules/ROOT/pages/servlet/oauth2/resource-server/jwt.adoc`；
  - 过滤器链代理与防火墙（9 个）：`web/src/main/java/org/springframework/security/web/FilterChainProxy.java`、`web/src/main/java/org/springframework/security/web/DefaultSecurityFilterChain.java`、`web/src/main/java/org/springframework/security/web/SecurityFilterChain.java`、`web/src/main/java/org/springframework/security/web/FilterInvocation.java`、`web/src/main/java/org/springframework/security/web/firewall/StrictHttpFirewall.java`、`web/src/main/java/org/springframework/security/web/firewall/DefaultHttpFirewall.java`、`web/src/main/java/org/springframework/security/web/firewall/FirewalledRequest.java`、`web/src/main/java/org/springframework/security/web/firewall/RequestRejectedException.java`、`web/src/main/java/org/springframework/security/web/firewall/DefaultRequestRejectedHandler.java`；
  - HttpSecurity 构建器与 Configurer（14 个）：`config/src/main/java/org/springframework/security/config/annotation/web/builders/HttpSecurity.java`、`config/src/main/java/org/springframework/security/config/annotation/web/builders/WebSecurity.java`、`config/src/main/java/org/springframework/security/config/annotation/web/builders/FilterOrderRegistration.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configuration/WebSecurityConfiguration.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configuration/HttpSecurityConfiguration.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configuration/EnableWebSecurity.java`、`config/src/main/java/org/springframework/security/config/annotation/AbstractConfiguredSecurityBuilder.java`、`config/src/main/java/org/springframework/security/config/annotation/SecurityConfigurerAdapter.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/AuthorizeHttpRequestsConfigurer.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/SecurityContextConfigurer.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/ExceptionHandlingConfigurer.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java`、`config/src/main/java/org/springframework/security/config/annotation/web/configurers/oauth2/server/resource/OAuth2ResourceServerConfigurer.java`；
  - 请求匹配器（8 个）：`web/src/main/java/org/springframework/security/web/util/matcher/RequestMatcher.java`、`web/src/main/java/org/springframework/security/web/util/matcher/RequestMatchers.java`、`web/src/main/java/org/springframework/security/web/util/matcher/AndRequestMatcher.java`、`web/src/main/java/org/springframework/security/web/util/matcher/OrRequestMatcher.java`、`web/src/main/java/org/springframework/security/web/util/matcher/NegatedRequestMatcher.java`、`web/src/main/java/org/springframework/security/web/util/matcher/AnyRequestMatcher.java`、`config/src/main/java/org/springframework/security/config/annotation/web/AbstractRequestMatcherRegistry.java`、`web/src/main/java/org/springframework/security/web/servlet/util/matcher/PathPatternRequestMatcher.java`；
  - 授权决策与首匹配（10 个）：`web/src/main/java/org/springframework/security/web/access/intercept/AuthorizationFilter.java`、`web/src/main/java/org/springframework/security/web/access/intercept/RequestMatcherDelegatingAuthorizationManager.java`、`web/src/main/java/org/springframework/security/web/access/intercept/RequestAuthorizationContext.java`、`web/src/main/java/org/springframework/security/web/access/expression/WebExpressionAuthorizationManager.java`、`web/src/main/java/org/springframework/security/web/access/expression/WebSecurityExpressionRoot.java`、`core/src/main/java/org/springframework/security/authorization/AuthorizationManager.java`、`core/src/main/java/org/springframework/security/authorization/AuthorizationDecision.java`、`core/src/main/java/org/springframework/security/authorization/AuthorityAuthorizationManager.java`、`core/src/main/java/org/springframework/security/authorization/AuthenticatedAuthorizationManager.java`、`core/src/main/java/org/springframework/security/authorization/ObservationAuthorizationManager.java`；
  - 异常处理与认证过滤器（9 个）：`web/src/main/java/org/springframework/security/web/access/ExceptionTranslationFilter.java`、`web/src/main/java/org/springframework/security/web/access/AccessDeniedHandlerImpl.java`、`web/src/main/java/org/springframework/security/web/access/AccessDeniedHandler.java`、`web/src/main/java/org/springframework/security/web/AuthenticationEntryPoint.java`、`web/src/main/java/org/springframework/security/web/authentication/LoginUrlAuthenticationEntryPoint.java`、`web/src/main/java/org/springframework/security/web/authentication/AnonymousAuthenticationFilter.java`、`web/src/main/java/org/springframework/security/web/authentication/AbstractAuthenticationProcessingFilter.java`、`web/src/main/java/org/springframework/security/web/authentication/www/BasicAuthenticationFilter.java`、`web/src/main/java/org/springframework/security/web/authentication/UsernamePasswordAuthenticationFilter.java`；
  - SecurityContext、会话与 CSRF（11 个）：`web/src/main/java/org/springframework/security/web/context/SecurityContextHolderFilter.java`、`web/src/main/java/org/springframework/security/web/context/SecurityContextPersistenceFilter.java`、`web/src/main/java/org/springframework/security/web/context/HttpSessionSecurityContextRepository.java`、`web/src/main/java/org/springframework/security/web/context/DelegatingSecurityContextRepository.java`、`web/src/main/java/org/springframework/security/web/context/SecurityContextRepository.java`、`web/src/main/java/org/springframework/security/web/session/SessionManagementFilter.java`、`web/src/main/java/org/springframework/security/web/csrf/CsrfFilter.java`、`web/src/main/java/org/springframework/security/web/csrf/HttpSessionCsrfTokenRepository.java`、`web/src/main/java/org/springframework/security/web/csrf/CookieCsrfTokenRepository.java`、`web/src/main/java/org/springframework/security/web/csrf/XorCsrfTokenRequestAttributeHandler.java`、`web/src/main/java/org/springframework/security/web/csrf/CsrfTokenRequestAttributeHandler.java`；
  - 方法安全（10 个）：`config/src/main/java/org/springframework/security/config/annotation/method/configuration/EnableMethodSecurity.java`、`config/src/main/java/org/springframework/security/config/annotation/method/configuration/PrePostMethodSecurityConfiguration.java`、`core/src/main/java/org/springframework/security/authorization/method/AuthorizationManagerBeforeMethodInterceptor.java`、`core/src/main/java/org/springframework/security/authorization/method/AuthorizationManagerAfterMethodInterceptor.java`、`core/src/main/java/org/springframework/security/authorization/method/PreAuthorizeAuthorizationManager.java`、`core/src/main/java/org/springframework/security/authorization/method/PostAuthorizeAuthorizationManager.java`、`core/src/main/java/org/springframework/security/authorization/method/PreFilterAuthorizationMethodInterceptor.java`、`core/src/main/java/org/springframework/security/authorization/method/PostFilterAuthorizationMethodInterceptor.java`、`core/src/main/java/org/springframework/security/authorization/method/AuthorizationInterceptorsOrder.java`、`core/src/main/java/org/springframework/security/access/expression/method/DefaultMethodSecurityExpressionHandler.java`；
  - OAuth2 与 JWT 资源服务器（9 个）：`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/authentication/BearerTokenAuthenticationFilter.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/DefaultBearerTokenResolver.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/BearerTokenAuthenticationEntryPoint.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/access/BearerTokenAccessDeniedHandler.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationProvider.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationConverter.java`、`oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtGrantedAuthoritiesConverter.java`、`oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/NimbusJwtDecoder.java`、`oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/JwtValidators.java`；
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/SpringSecurity过滤器链与授权规则.md)）：仓库其余源码与目录（包括但不限于认证/密码编码/RememberMe/Session 并发控制/Logout/CORS/Headers/RequestCache/WebAuthn/One-Time Token/SAML/CAS/X509/Channel 等模块与过滤器实现，以及本专题 90 个文件之外的 `web`、`config`、`core`、`oauth2` 源码）、其余文档与静态资源、`gradle/` 与 Gradle 脚本、示例与集成代码、测试文件与夹具、构建/打包/CI 配置（均未逐文件枚举）；第三方依赖（Spring Framework、Spring Boot、Spring Data、Micrometer、Nimbus JOSE+JWT、Jakarta Servlet、JSpecify、JUnit 等，由 Gradle 构建声明，本次未下载、未编译）；真实 Servlet 容器、HTTP 客户端、认证服务器、授权服务器、资源服务器与外部网络端点。测试、夹具、生成物与超限文件均未复制。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致。90 个文件中 89 个以 LF 结尾且全部为 LF 换行、0 个 CRLF、0 个 BOM；唯一无末尾换行的是上游 `LICENSE.txt`，按原字节保留。

## 分组体量

共 9 个分组、90 个文件、1,091,249 字节、29,201 行（行数按文件内 `\n` 计数）；单文件最大为 `method-security.adoc`（101,025 字节，3,350 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与官方文档 | 10 | 321,370 | 9,133 |
| 过滤器链代理与防火墙 | 9 | 73,160 | 2,130 |
| HttpSecurity 构建器与 Configurer | 14 | 286,792 | 7,264 |
| 请求匹配器 | 8 | 36,229 | 1,122 |
| 授权决策与首匹配 | 10 | 50,455 | 1,403 |
| 异常处理与认证过滤器 | 9 | 84,960 | 2,038 |
| SecurityContext、会话与 CSRF | 11 | 75,948 | 1,972 |
| 方法安全 | 10 | 69,972 | 1,773 |
| OAuth2 与 JWT 资源服务器 | 9 | 92,363 | 2,366 |
| 合计 | 90 | 1,091,249 | 29,201 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>spring-security-7.2.1/<相对路径>`，按路径字典序排序；它列出 `spring-security-7.2.1/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- 首行为 `7200000367e0e8b47822d563a5ddd2dd3a97cc05b32bd7dbcc7b4eeb92b76628  spring-security-7.2.1/LICENSE.txt`；末行为 `81a4e864be6d4cd738e309420724685368d4504640482cd7c1774e8ee78cd358  spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/RequestMatchers.java`。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 16,590 字节，其 SHA-256 为 `19c5a1d90134c092f25edbf920234a34ec927ce2a96e0792c6723f09024ff9a0`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Spring Security、JDK、Maven、Gradle 或 Servlet 容器。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、来源说明），另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_springsecurity/` 与工作区脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `spring-security-7.2.1/<路径>`），字节与行数按归档文件实际内容统计（行数按 `\n` 计数）：

### 根目录、许可与官方文档（10 个）

- `spring-security-7.2.1/LICENSE.txt` — 11,359 字节 / 201 行
- `spring-security-7.2.1/notice.txt` — 1,045 字节 / 20 行
- `spring-security-7.2.1/README.adoc` — 4,919 字节 / 101 行
- `spring-security-7.2.1/gradle.properties` — 849 字节 / 23 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/architecture.adoc` — 26,285 字节 / 447 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/authorization/architecture.adoc` — 26,133 字节 / 489 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/authorization/authorize-http-requests.adoc` — 44,987 字节 / 1,240 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/authorization/method-security.adoc` — 101,025 字节 / 3,350 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/exploits/csrf.adoc` — 51,454 字节 / 1,544 行
- `spring-security-7.2.1/docs/modules/ROOT/pages/servlet/oauth2/resource-server/jwt.adoc` — 53,314 字节 / 1,718 行

### 过滤器链代理与防火墙（9 个）

- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/FilterChainProxy.java` — 18,921 字节 / 482 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/DefaultSecurityFilterChain.java` — 4,168 字节 / 129 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/SecurityFilterChain.java` — 1,152 字节 / 39 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/FilterInvocation.java` — 10,199 字节 / 363 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/firewall/StrictHttpFirewall.java` — 29,936 字节 / 868 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/firewall/DefaultHttpFirewall.java` — 4,608 字节 / 118 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/firewall/FirewalledRequest.java` — 1,854 字节 / 56 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/firewall/RequestRejectedException.java` — 1,021 字节 / 35 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/firewall/DefaultRequestRejectedHandler.java` — 1,301 字节 / 40 行

### HttpSecurity 构建器与 Configurer（14 个）

- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/builders/HttpSecurity.java` — 80,613 字节 / 2,164 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/builders/WebSecurity.java` — 22,990 字节 / 538 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/builders/FilterOrderRegistration.java` — 8,124 字节 / 180 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configuration/WebSecurityConfiguration.java` — 15,716 字节 / 402 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configuration/HttpSecurityConfiguration.java` — 13,469 字节 / 328 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configuration/EnableWebSecurity.java` — 3,435 字节 / 96 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/AbstractConfiguredSecurityBuilder.java` — 15,641 字节 / 467 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/SecurityConfigurerAdapter.java` — 4,476 字节 / 130 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/AuthorizeHttpRequestsConfigurer.java` — 17,852 字节 / 452 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/SecurityContextConfigurer.java` — 5,518 字节 / 134 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/ExceptionHandlingConfigurer.java` — 12,921 字节 / 318 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java` — 16,233 字节 / 418 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java` — 33,860 字节 / 780 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/configurers/oauth2/server/resource/OAuth2ResourceServerConfigurer.java` — 35,944 字节 / 857 行

### 请求匹配器（8 个）

- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/RequestMatcher.java` — 3,528 字节 / 117 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/RequestMatchers.java` — 2,229 字节 / 66 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/AndRequestMatcher.java` — 3,302 字节 / 113 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/OrRequestMatcher.java` — 3,021 字节 / 108 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/NegatedRequestMatcher.java` — 2,133 字节 / 74 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/util/matcher/AnyRequestMatcher.java` — 1,458 字节 / 57 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/web/AbstractRequestMatcherRegistry.java` — 8,722 字节 / 225 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/servlet/util/matcher/PathPatternRequestMatcher.java` — 11,836 字节 / 362 行

### 授权决策与首匹配（10 个）

- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/intercept/AuthorizationFilter.java` — 7,734 字节 / 211 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/intercept/RequestMatcherDelegatingAuthorizationManager.java` — 10,650 字节 / 292 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/intercept/RequestAuthorizationContext.java` — 2,088 字节 / 73 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/expression/WebExpressionAuthorizationManager.java` — 6,609 字节 / 174 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/expression/WebSecurityExpressionRoot.java` — 3,636 字节 / 98 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/AuthorizationManager.java` — 2,182 字节 / 59 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/AuthorizationDecision.java` — 1,276 字节 / 48 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/AuthorityAuthorizationManager.java` — 5,803 字节 / 153 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/AuthenticatedAuthorizationManager.java` — 5,767 字节 / 170 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/ObservationAuthorizationManager.java` — 4,710 字节 / 125 行

### 异常处理与认证过滤器（9 个）

- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/ExceptionTranslationFilter.java` — 12,277 字节 / 281 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/AccessDeniedHandlerImpl.java` — 3,477 字节 / 88 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/access/AccessDeniedHandler.java` — 1,615 字节 / 46 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/AuthenticationEntryPoint.java` — 1,956 字节 / 52 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/authentication/LoginUrlAuthenticationEntryPoint.java` — 11,831 字节 / 304 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/authentication/AnonymousAuthenticationFilter.java` — 6,567 字节 / 167 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/authentication/AbstractAuthenticationProcessingFilter.java` — 24,647 字节 / 566 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/authentication/www/BasicAuthenticationFilter.java` — 15,624 字节 / 364 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/authentication/UsernamePasswordAuthenticationFilter.java` — 6,966 字节 / 170 行

### SecurityContext、会话与 CSRF（11 个）

- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/context/SecurityContextHolderFilter.java` — 4,088 字节 / 101 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/context/SecurityContextPersistenceFilter.java` — 5,955 字节 / 144 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/context/HttpSessionSecurityContextRepository.java` — 20,216 字节 / 481 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/context/DelegatingSecurityContextRepository.java` — 4,180 字节 / 131 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/context/SecurityContextRepository.java` — 4,541 字节 / 106 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/session/SessionManagementFilter.java` — 7,803 字节 / 180 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/csrf/CsrfFilter.java` — 8,285 字节 / 222 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/csrf/HttpSessionCsrfTokenRepository.java` — 3,605 字节 / 112 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/csrf/CookieCsrfTokenRepository.java` — 7,772 字节 / 226 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/csrf/XorCsrfTokenRequestAttributeHandler.java` — 5,718 字节 / 160 行
- `spring-security-7.2.1/web/src/main/java/org/springframework/security/web/csrf/CsrfTokenRequestAttributeHandler.java` — 3,785 字节 / 109 行

### 方法安全（10 个）

- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/method/configuration/EnableMethodSecurity.java` — 3,836 字节 / 100 行
- `spring-security-7.2.1/config/src/main/java/org/springframework/security/config/annotation/method/configuration/PrePostMethodSecurityConfiguration.java` — 11,201 字节 / 215 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/AuthorizationManagerBeforeMethodInterceptor.java` — 11,596 字节 / 304 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/AuthorizationManagerAfterMethodInterceptor.java` — 8,184 字节 / 215 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/PreAuthorizeAuthorizationManager.java` — 4,126 字节 / 99 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/PostAuthorizeAuthorizationManager.java` — 5,172 字节 / 118 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/PreFilterAuthorizationMethodInterceptor.java` — 6,051 字节 / 171 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/PostFilterAuthorizationMethodInterceptor.java` — 5,032 字节 / 150 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/authorization/method/AuthorizationInterceptorsOrder.java` — 1,647 字节 / 73 行
- `spring-security-7.2.1/core/src/main/java/org/springframework/security/access/expression/method/DefaultMethodSecurityExpressionHandler.java` — 13,127 字节 / 328 行

### OAuth2 与 JWT 资源服务器（9 个）

- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/authentication/BearerTokenAuthenticationFilter.java` — 14,973 字节 / 328 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/DefaultBearerTokenResolver.java` — 5,745 字节 / 164 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/BearerTokenAuthenticationEntryPoint.java` — 5,883 字节 / 147 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/access/BearerTokenAccessDeniedHandler.java` — 4,082 字节 / 103 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationProvider.java` — 4,937 字节 / 124 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationConverter.java` — 4,795 字节 / 131 行
- `spring-security-7.2.1/oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtGrantedAuthoritiesConverter.java` — 5,314 字节 / 145 行
- `spring-security-7.2.1/oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/NimbusJwtDecoder.java` — 36,416 字节 / 945 行
- `spring-security-7.2.1/oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/JwtValidators.java` — 10,218 字节 / 279 行

<!-- kb-navigation:start -->

- [spring-security-7.2.1/](spring-security-7.2.1/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
