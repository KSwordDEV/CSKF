# Spring Security 6.5：按顺序匹配路由，末尾拒绝未列明请求

将以下规则放入 Spring Security 6.5 的 Servlet 安全链，沿用现有 `HttpSecurity` 和认证配置，且默认角色前缀未修改。请求按声明顺序选择首个匹配规则，未列出的请求在本链内默认拒绝。

```java
// 嵌入已有 SecurityFilterChain Bean；http 是该 Bean 接收的 HttpSecurity。
http.authorizeHttpRequests(auth -> auth
    // 按声明顺序选首个匹配规则，公开端点先列出。
    .requestMatchers("/health").permitAll()
    // hasRole 默认使用 ROLE_ 前缀，要求已建立的 Authentication 有 ROLE_ADMIN。
    .requestMatchers("/admin/**").hasRole("ADMIN")
    // 显式选择默认拒绝；新接口必须在本列表分配访问规则后才开放。
    .anyRequest().denyAll());
```

该片段保留现有认证机制和 CSRF 设置，不创建用户或认证方式。若已有多条 SecurityFilterChain，先确认请求进入本链；链级 securityMatcher 未覆盖的请求不受本段规则约束。只要求 authenticated 的默认规则不会替业务做资源所有权检查。

出处：[Spring Security 6.5 / Authorize HttpServletRequests / Authorizing Requests、Authorization rule matching](https://docs.spring.io/spring-security/reference/6.5/servlet/authorization/authorize-http-requests.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期本链内 `/health` 公开，`/admin/**` 要求 ROLE_ADMIN，其余请求拒绝。WebFlux、被其他安全链接管或完全未匹配安全链的请求不在此配置范围内。未启动 Java 应用。

## 本地参考原文

- [Spring请求授权：全文](../../参考资料/引用原文/Spring请求授权/原文正文.md)
