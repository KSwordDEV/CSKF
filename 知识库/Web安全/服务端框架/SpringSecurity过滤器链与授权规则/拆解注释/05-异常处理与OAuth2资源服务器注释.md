# 拆解注释 05：异常处理、认证过滤器与 OAuth2 资源服务器

本篇围绕 Spring Security `7.2.1`（标签 `7.2.1`，tag object `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`，归档取得日期 2026-12-22）的`ExceptionHandlingConfigurer` 与 `ExceptionTranslationFilter` 的异常分派、匿名认证与登录入口、表单/Basic 认证过滤器，以及 Bearer/JWT 资源服务器的令牌解析、解码、默认校验器与 401/403 响应，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee` 的仓库相对路径，代码块由构建脚本从 `上游原文/spring-security-7.2.1/` 的归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Spring Security，未运行任何测试或请求，结论未执行、未实测。

## 一、异常处理分派与访问被拒响应

### 1. `ExceptionHandlingConfigurer.configure` 装配异常翻译过滤器

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/ExceptionHandlingConfigurer.java` L231-241：
```java
	@Override
	public void configure(H http) {
		AuthenticationEntryPoint entryPoint = getAuthenticationEntryPoint(http);
		ExceptionTranslationFilter exceptionTranslationFilter = new ExceptionTranslationFilter(entryPoint,
				getRequestCache(http));
		AccessDeniedHandler deniedHandler = getAccessDeniedHandler(http);
		exceptionTranslationFilter.setAccessDeniedHandler(deniedHandler);
		exceptionTranslationFilter.setSecurityContextHolderStrategy(getSecurityContextHolderStrategy());
		exceptionTranslationFilter = postProcess(exceptionTranslationFilter);
		http.addFilter(exceptionTranslationFilter);
	}
```

`configure` 用 `getAuthenticationEntryPoint(http)` 与 `getRequestCache(http)` 构造 `ExceptionTranslationFilter`，设置 `getAccessDeniedHandler(http)` 与安全上下文策略，`postProcess` 后加入过滤器链。默认配置下 entry point 由 `createDefaultEntryPoint` 决定，accessDeniedHandler 由 `createDefaultDeniedHandler` 决定。

### 2. `ExceptionHandlingConfigurer` 的默认拒绝处理器与默认入口

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/ExceptionHandlingConfigurer.java` L273-300：
```java
	private AccessDeniedHandler createDefaultDeniedHandler(H http) {
		AccessDeniedHandler defaults = createDefaultAccessDeniedHandler(http);
		if (this.missingAuthoritiesHandlerBuilder == null) {
			return defaults;
		}
		DelegatingMissingAuthorityAccessDeniedHandler deniedHandler = this.missingAuthoritiesHandlerBuilder.build();
		deniedHandler.setRequestCache(getRequestCache(http));
		deniedHandler.setDefaultAccessDeniedHandler(defaults);
		return deniedHandler;
	}

	private AccessDeniedHandler createDefaultAccessDeniedHandler(H http) {
		if (this.defaultDeniedHandlerMappings.isEmpty()) {
			return new AccessDeniedHandlerImpl();
		}
		if (this.defaultDeniedHandlerMappings.size() == 1) {
			return this.defaultDeniedHandlerMappings.values().iterator().next();
		}
		return new RequestMatcherDelegatingAccessDeniedHandler(this.defaultDeniedHandlerMappings,
				new AccessDeniedHandlerImpl());
	}

	private AuthenticationEntryPoint createDefaultEntryPoint(H http) {
		if (this.defaultEntryPoint == null) {
			return new Http403ForbiddenEntryPoint();
		}
		return this.defaultEntryPoint.build();
	}
```

`createDefaultDeniedHandler` 先取 `createDefaultAccessDeniedHandler` 作为默认；若配置了 missingAuthoritiesHandlerBuilder，则构建 `DelegatingMissingAuthorityAccessDeniedHandler` 并注入 requestCache 与默认处理器。`createDefaultAccessDeniedHandler`：映射为空返回 `new AccessDeniedHandlerImpl()`；只有一项时直接返回该项；多项时用 `RequestMatcherDelegatingAccessDeniedHandler` 加默认 `AccessDeniedHandlerImpl`。`createDefaultEntryPoint`：未配置 defaultEntryPoint 时返回 `Http403ForbiddenEntryPoint`（未归档），否则 build。

### 3. `ExceptionTranslationFilter.doFilter` 的异常查找顺序

原文件 `web/src/main/java/org/springframework/security/web/access/ExceptionTranslationFilter.java` L123-149：
```java
	private void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws IOException, ServletException {
		try {
			chain.doFilter(request, response);
		}
		catch (IOException ex) {
			throw ex;
		}
		catch (Exception ex) {
			// Try to extract a SpringSecurityException from the stacktrace
			Throwable[] causeChain = this.throwableAnalyzer.determineCauseChain(ex);
			RuntimeException securityException = (AuthenticationException) this.throwableAnalyzer
				.getFirstThrowableOfType(AuthenticationException.class, causeChain);
			if (securityException == null) {
				securityException = (AccessDeniedException) this.throwableAnalyzer
					.getFirstThrowableOfType(AccessDeniedException.class, causeChain);
			}
			if (securityException == null) {
				rethrow(ex);
			}
			if (response.isCommitted()) {
				throw new ServletException("Unable to handle the Spring Security Exception "
						+ "because the response is already committed.", ex);
			}
			handleSpringSecurityException(request, response, chain, securityException);
		}
	}
```

`doFilter` 只包裹 `chain.doFilter`：IOException 原样重抛；其他 Exception 先用 `throwableAnalyzer.determineCauseChain` 展开原因链，优先查找 `AuthenticationException`，找不到才查 `AccessDeniedException`；两类都没有则 `rethrow(ex)`；响应已提交时抛 `ServletException("Unable to handle the Spring Security Exception because the response is already committed.", ex)`；否则交给 `handleSpringSecurityException`。

### 4. `handleAccessDeniedException` 的匿名/记住我分派与 `sendStartAuthentication`

原文件 `web/src/main/java/org/springframework/security/web/access/ExceptionTranslationFilter.java` L188-222：
```java
	private void handleAccessDeniedException(HttpServletRequest request, HttpServletResponse response,
			FilterChain chain, AccessDeniedException exception) throws ServletException, IOException {
		Authentication authentication = this.securityContextHolderStrategy.getContext().getAuthentication();
		boolean isAnonymous = this.authenticationTrustResolver.isAnonymous(authentication);
		if (isAnonymous || this.authenticationTrustResolver.isRememberMe(authentication)) {
			if (logger.isTraceEnabled()) {
				logger.trace(LogMessage.format("Sending %s to authentication entry point since access is denied",
						authentication), exception);
			}
			AuthenticationException ex = new InsufficientAuthenticationException(
					this.messages.getMessage("ExceptionTranslationFilter.insufficientAuthentication",
							"Full authentication is required to access this resource"),
					exception);
			ex.setAuthenticationRequest(authentication);
			sendStartAuthentication(request, response, chain, ex);
		}
		else {
			if (logger.isTraceEnabled()) {
				logger.trace(
						LogMessage.format("Sending %s to access denied handler since access is denied", authentication),
						exception);
			}
			this.accessDeniedHandler.handle(request, response, exception);
		}
	}

	protected void sendStartAuthentication(HttpServletRequest request, HttpServletResponse response, FilterChain chain,
			AuthenticationException reason) throws ServletException, IOException {
		// SEC-112: Clear the SecurityContextHolder's Authentication, as the
		// existing Authentication is no longer considered valid
		SecurityContext context = this.securityContextHolderStrategy.createEmptyContext();
		this.securityContextHolderStrategy.setContext(context);
		this.requestCache.saveRequest(request, response);
		this.authenticationEntryPoint.commence(request, response, reason);
	}
```

取当前 Authentication，用 `authenticationTrustResolver` 判断匿名或记住我：是则 trace `Sending %s to authentication entry point since access is denied`，构造 `InsufficientAuthenticationException("Full authentication is required to access this resource", exception)`、调用 `setAuthenticationRequest` 后走 `sendStartAuthentication`；否则 trace `Sending %s to access denied handler since access is denied` 并交 `accessDeniedHandler.handle`。`sendStartAuthentication` 先以新的空上下文替换当前上下文（SEC-112 注释：原认证不再视为有效），再 `requestCache.saveRequest` 保存请求，最后 `authenticationEntryPoint.commence`。

### 5. `AccessDeniedHandlerImpl.handle` 的 403 与错误页转发

原文件 `web/src/main/java/org/springframework/security/web/access/AccessDeniedHandlerImpl.java` L54-74：
```java
	public void handle(HttpServletRequest request, HttpServletResponse response,
			AccessDeniedException accessDeniedException) throws IOException, ServletException {
		if (response.isCommitted()) {
			logger.trace("Did not write to response since already committed");
			return;
		}
		if (this.errorPage == null) {
			logger.debug("Responding with 403 status code");
			response.sendError(HttpStatus.FORBIDDEN.value(), HttpStatus.FORBIDDEN.getReasonPhrase());
			return;
		}
		// Put exception into request scope (perhaps of use to a view)
		request.setAttribute(WebAttributes.ACCESS_DENIED_403, accessDeniedException);
		// Set the 403 status code.
		response.setStatus(HttpStatus.FORBIDDEN.value());
		// forward to error page.
		if (logger.isDebugEnabled()) {
			logger.debug(LogMessage.format("Forwarding to %s with status code 403", this.errorPage));
		}
		request.getRequestDispatcher(this.errorPage).forward(request, response);
	}
```

响应已提交时 trace `Did not write to response since already committed` 直接返回；`errorPage` 为 null 时 debug `Responding with 403 status code` 并 `sendError(403, "Forbidden")`；配置了 errorPage 时把异常写入请求属性 `WebAttributes.ACCESS_DENIED_403`、`setStatus(403)`、debug `Forwarding to %s with status code 403` 后 forward 到该页面。

## 二、匿名认证、登录入口与认证过滤器

### 6. `AnonymousAuthenticationFilter.doFilter` 延迟写入匿名认证

原文件 `web/src/main/java/org/springframework/security/web/authentication/AnonymousAuthenticationFilter.java` L95-133：
```java
	@Override
	public void doFilter(ServletRequest req, ServletResponse res, FilterChain chain)
			throws IOException, ServletException {
		Supplier<SecurityContext> deferredContext = this.securityContextHolderStrategy.getDeferredContext();
		this.securityContextHolderStrategy
			.setDeferredContext(defaultWithAnonymous((HttpServletRequest) req, deferredContext));
		chain.doFilter(req, res);
	}

	private Supplier<SecurityContext> defaultWithAnonymous(HttpServletRequest request,
			Supplier<SecurityContext> currentDeferredContext) {
		return SingletonSupplier.of(() -> {
			SecurityContext currentContext = currentDeferredContext.get();
			return defaultWithAnonymous(request, currentContext);
		});
	}

	private SecurityContext defaultWithAnonymous(HttpServletRequest request, SecurityContext currentContext) {
		Authentication currentAuthentication = currentContext.getAuthentication();
		if (currentAuthentication == null) {
			Authentication anonymous = createAuthentication(request);
			if (this.logger.isTraceEnabled()) {
				this.logger.trace(LogMessage.of(() -> "Set SecurityContextHolder to " + anonymous));
			}
			else {
				this.logger.debug("Set SecurityContextHolder to anonymous SecurityContext");
			}
			SecurityContext anonymousContext = this.securityContextHolderStrategy.createEmptyContext();
			anonymousContext.setAuthentication(anonymous);
			return anonymousContext;
		}
		else {
			if (this.logger.isTraceEnabled()) {
				this.logger.trace(LogMessage.of(() -> "Did not set SecurityContextHolder since already authenticated "
						+ currentAuthentication));
			}
		}
		return currentContext;
	}
```

`doFilter` 读取策略中的延迟上下文，用 `defaultWithAnonymous` 再包一层 `SingletonSupplier` 设置回去，然后放行；被解析时若当前 Authentication 为 null 则 `createAuthentication(request)` 创建匿名认证，trace `Set SecurityContextHolder to <anonymous>` 或 debug `Set SecurityContextHolder to anonymous SecurityContext`，新建上下文并放入匿名认证；已有认证时 trace `Did not set SecurityContextHolder since already authenticated` 并原样返回当前上下文。

### 7. `LoginUrlAuthenticationEntryPoint.commence` 的重定向与前向

原文件 `web/src/main/java/org/springframework/security/web/authentication/LoginUrlAuthenticationEntryPoint.java` L154-189：
```java
	@Override
	public void commence(HttpServletRequest request, HttpServletResponse response,
			AuthenticationException authException) throws IOException, ServletException {
		if (!this.useForward) {
			// redirect to login page. Use https if forceHttps true
			String redirectUrl = buildRedirectUrlToLoginPage(request, response, authException);
			this.redirectStrategy.sendRedirect(request, response, redirectUrl);
			return;
		}
		String redirectUrl = null;
		if (requiresRewrite(request)) {
			// First redirect the current request to HTTPS. When that request is received,
			// the forward to the login page will be used.
			redirectUrl = buildHttpsRedirectUrlForRequest(request);
		}
		if (redirectUrl != null) {
			this.redirectStrategy.sendRedirect(request, response, redirectUrl);
			return;
		}
		String loginForm = determineUrlToUseForThisRequest(request, response, authException);
		logger.debug(LogMessage.format("Server side forward to: %s", loginForm));
		RequestDispatcher dispatcher = request.getRequestDispatcher(loginForm);
		dispatcher.forward(request, response);
	}

	protected String buildRedirectUrlToLoginPage(HttpServletRequest request, HttpServletResponse response,
			AuthenticationException authException) {
		String loginForm = determineUrlToUseForThisRequest(request, response, authException);
		if (UrlUtils.isAbsoluteUrl(loginForm)) {
			return loginForm;
		}
		if (requiresRewrite(request)) {
			return httpsUri(request, loginForm);
		}
		return this.favorRelativeUris ? loginForm : absoluteUri(request, loginForm).getUrl();
	}
```

`useForward` 为 false 时 `buildRedirectUrlToLoginPage` 计算目标并用 `redirectStrategy.sendRedirect` 重定向；`useForward` 为 true 时若 `requiresRewrite(request)`（forceHttps 且当前是 http）先构造 HTTPS 重定向并发送，否则 `determineUrlToUseForThisRequest` 取登录页地址、debug `Server side forward to: %s` 后 `RequestDispatcher.forward`。`buildRedirectUrlToLoginPage`：绝对 URL 原样返回；需要改写协议时走 `httpsUri`；否则按 `favorRelativeUris`（默认 true）返回相对登录路径或绝对 URL。

### 8. `AbstractAuthenticationProcessingFilter.doFilter` 的认证成功、失败与 MFA 合并

原文件 `web/src/main/java/org/springframework/security/web/authentication/AbstractAuthenticationProcessingFilter.java` L243-291：
```java
	private void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws IOException, ServletException {
		if (!requiresAuthentication(request, response)) {
			chain.doFilter(request, response);
			return;
		}
		try {
			Authentication authenticationResult = attemptAuthentication(request, response);
			if (authenticationResult == null) {
				if (this.continueChainWhenNoAuthenticationResult) {
					chain.doFilter(request, response);
					return;
				}
				// return immediately as subclass has indicated that it hasn't completed
				return;
			}
			Authentication current = this.securityContextHolderStrategy.getContext().getAuthentication();
			if (shouldPerformMfa(current, authenticationResult)) {
				authenticationResult = authenticationResult.toBuilder()
				// @formatter:off
					.authorities((a) -> {
						Set<String> newAuthorities = a.stream()
							.map(GrantedAuthority::getAuthority)
							.collect(Collectors.toUnmodifiableSet());
						for (GrantedAuthority currentAuthority : current.getAuthorities()) {
							if (!newAuthorities.contains(currentAuthority.getAuthority())) {
								a.add(currentAuthority);
							}
						}
					})
					.build();
					// @formatter:on
			}
			this.sessionStrategy.onAuthentication(authenticationResult, request, response);
			// Authentication success
			if (this.continueChainBeforeSuccessfulAuthentication) {
				chain.doFilter(request, response);
			}
			successfulAuthentication(request, response, chain, authenticationResult);
		}
		catch (InternalAuthenticationServiceException failed) {
			this.logger.error("An internal error occurred while trying to authenticate the user.", failed);
			unsuccessfulAuthentication(request, response, failed);
		}
		catch (AuthenticationException ex) {
			// Authentication failed
			unsuccessfulAuthentication(request, response, ex);
		}
	}
```

不匹配 `requiresAuthentication` 直接放行；`attemptAuthentication` 返回 null 时按 `continueChainWhenNoAuthenticationResult` 决定放行或立即返回；若当前上下文已有认证且 `shouldPerformMfa` 为真则用 `toBuilder().authorities(...)` 把旧权限中不重复的部分并入新认证；随后 `sessionStrategy.onAuthentication`，`continueChainBeforeSuccessfulAuthentication` 为真时先继续链，再 `successfulAuthentication`。捕获 `InternalAuthenticationServiceException` 时 error 级记录 `An internal error occurred while trying to authenticate the user.` 后走失败路径；其他 `AuthenticationException` 直接走 `unsuccessfulAuthentication`。

### 9. `successfulAuthentication` 与 `unsuccessfulAuthentication` 的上下文处理

原文件 `web/src/main/java/org/springframework/security/web/authentication/AbstractAuthenticationProcessingFilter.java` L393-428：
```java
	protected void successfulAuthentication(HttpServletRequest request, HttpServletResponse response, FilterChain chain,
			Authentication authResult) throws IOException, ServletException {
		SecurityContext context = this.securityContextHolderStrategy.createEmptyContext();
		context.setAuthentication(authResult);
		this.securityContextHolderStrategy.setContext(context);
		this.securityContextRepository.saveContext(context, request, response);
		if (this.logger.isDebugEnabled()) {
			this.logger.debug(LogMessage.format("Set SecurityContextHolder to %s", authResult));
		}
		this.rememberMeServices.loginSuccess(request, response, authResult);
		if (this.eventPublisher != null) {
			this.eventPublisher.publishEvent(new InteractiveAuthenticationSuccessEvent(authResult, this.getClass()));
		}
		this.successHandler.onAuthenticationSuccess(request, response, authResult);
	}

	/**
	 * Default behaviour for unsuccessful authentication.
	 * <ol>
	 * <li>Clears the {@link SecurityContextHolder}</li>
	 * <li>Stores the exception in the session (if it exists or
	 * <tt>allowSessionCreation</tt> is set to <tt>true</tt>)</li>
	 * <li>Informs the configured <tt>RememberMeServices</tt> of the failed login</li>
	 * <li>Delegates additional behaviour to the
	 * {@link AuthenticationFailureHandler}.</li>
	 * </ol>
	 */
	protected void unsuccessfulAuthentication(HttpServletRequest request, HttpServletResponse response,
			AuthenticationException failed) throws IOException, ServletException {
		this.securityContextHolderStrategy.clearContext();
		this.logger.trace("Failed to process authentication request", failed);
		this.logger.trace("Cleared SecurityContextHolder");
		this.logger.trace("Handling authentication failure");
		this.rememberMeServices.loginFail(request, response);
		this.failureHandler.onAuthenticationFailure(request, response, failed);
	}
```

`successfulAuthentication` 创建空上下文并设置认证结果，`setContext` 后立即 `securityContextRepository.saveContext(context, request, response)`（默认 `RequestAttributeSecurityContextRepository`），debug `Set SecurityContextHolder to %s`，调用 `rememberMeServices.loginSuccess`，有事件发布器时发布 `InteractiveAuthenticationSuccessEvent`，最后 `successHandler.onAuthenticationSuccess`。`unsuccessfulAuthentication` 清空上下文，trace `Failed to process authentication request`、`Cleared SecurityContextHolder`、`Handling authentication failure`，调用 `rememberMeServices.loginFail` 与 `failureHandler.onAuthenticationFailure`。

### 10. `BasicAuthenticationFilter.doFilterInternal` 的凭据处理与失败分支

原文件 `web/src/main/java/org/springframework/security/web/authentication/www/BasicAuthenticationFilter.java` L190-248：
```java
	@Override
	protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws IOException, ServletException {
		try {
			Authentication authRequest = this.authenticationConverter.convert(request);
			if (authRequest == null) {
				this.logger.trace("Did not process authentication request since failed to find "
						+ "username and password in Basic Authorization header");
				chain.doFilter(request, response);
				return;
			}
			String username = authRequest.getName();
			this.logger.trace(LogMessage.format("Found username '%s' in Basic Authorization header", username));
			if (authenticationIsRequired(username)) {
				Authentication authResult = this.authenticationManager.authenticate(authRequest);
				Authentication current = this.securityContextHolderStrategy.getContext().getAuthentication();
				if (shouldPerformMfa(current, authResult)) {
					authResult = authResult.toBuilder()
					// @formatter:off
						.authorities((a) -> {
							Set<String> newAuthorities = a.stream()
								.map(GrantedAuthority::getAuthority)
								.collect(Collectors.toUnmodifiableSet());
							for (GrantedAuthority currentAuthority : current.getAuthorities()) {
								if (!newAuthorities.contains(currentAuthority.getAuthority())) {
									a.add(currentAuthority);
								}
							}
						})
						.build();
						// @formatter:on
				}
				SecurityContext context = this.securityContextHolderStrategy.createEmptyContext();
				context.setAuthentication(authResult);
				this.securityContextHolderStrategy.setContext(context);
				if (this.logger.isDebugEnabled()) {
					this.logger.debug(LogMessage.format("Set SecurityContextHolder to %s", authResult));
				}
				this.rememberMeServices.loginSuccess(request, response, authResult);
				this.securityContextRepository.saveContext(context, request, response);
				onSuccessfulAuthentication(request, response, authResult);
			}
		}
		catch (AuthenticationException ex) {
			this.securityContextHolderStrategy.clearContext();
			this.logger.debug("Failed to process authentication request", ex);
			this.rememberMeServices.loginFail(request, response);
			onUnsuccessfulAuthentication(request, response, ex);
			if (this.ignoreFailure || this.authenticationEntryPoint == null) {
				chain.doFilter(request, response);
			}
			else {
				this.authenticationEntryPoint.commence(request, response, ex);
			}
			return;
		}

		chain.doFilter(request, response);
	}
```

先用 `authenticationConverter.convert(request)` 取凭据，null 时 trace `Did not process authentication request since failed to find username and password in Basic Authorization header` 并放行；取用户名 trace `Found username '%s' in Basic Authorization header`；`authenticationIsRequired(username)` 为真时认证，按 MFA 规则合并旧权限，建上下文、`setContext`、debug、`rememberMeServices.loginSuccess`、`securityContextRepository.saveContext`、`onSuccessfulAuthentication`。捕获 `AuthenticationException` 时清空上下文、debug `Failed to process authentication request`、`loginFail`、`onUnsuccessfulAuthentication`，若 `ignoreFailure` 为真或 entry point 为 null 则放行，否则 `authenticationEntryPoint.commence` 并返回。

### 11. `UsernamePasswordAuthenticationFilter` 的默认路径与 `attemptAuthentication`

原文件 `web/src/main/java/org/springframework/security/web/authentication/UsernamePasswordAuthenticationFilter.java` L50-88：
```java
public class UsernamePasswordAuthenticationFilter extends AbstractAuthenticationProcessingFilter {

	public static final String SPRING_SECURITY_FORM_USERNAME_KEY = "username";

	public static final String SPRING_SECURITY_FORM_PASSWORD_KEY = "password";

	private static final RequestMatcher DEFAULT_PATH_REQUEST_MATCHER = PathPatternRequestMatcher.withDefaults()
		.matcher(HttpMethod.POST, "/login");

	private String usernameParameter = SPRING_SECURITY_FORM_USERNAME_KEY;

	private String passwordParameter = SPRING_SECURITY_FORM_PASSWORD_KEY;

	private boolean postOnly = true;

	public UsernamePasswordAuthenticationFilter() {
		super(DEFAULT_PATH_REQUEST_MATCHER);
	}

	public UsernamePasswordAuthenticationFilter(AuthenticationManager authenticationManager) {
		super(DEFAULT_PATH_REQUEST_MATCHER, authenticationManager);
	}

	@Override
	public Authentication attemptAuthentication(HttpServletRequest request, HttpServletResponse response)
			throws AuthenticationException {
		if (this.postOnly && !request.getMethod().equals("POST")) {
			throw new AuthenticationServiceException("Authentication method not supported: " + request.getMethod());
		}
		String username = obtainUsername(request);
		username = (username != null) ? username.trim() : "";
		String password = obtainPassword(request);
		password = (password != null) ? password : "";
		UsernamePasswordAuthenticationToken authRequest = UsernamePasswordAuthenticationToken.unauthenticated(username,
				password);
		// Allow subclasses to set the "details" property
		setDetails(request, authRequest);
		return this.getAuthenticationManager().authenticate(authRequest);
	}
```

默认 `DEFAULT_PATH_REQUEST_MATCHER` 为 `PathPatternRequestMatcher.withDefaults().matcher(HttpMethod.POST, "/login")`；参数名默认 `username` 与 `password`，`postOnly` 默认 true。`attemptAuthentication` 在 postOnly 且方法不是 POST 时抛 `AuthenticationServiceException("Authentication method not supported: " + method)`；用户名 trim（null 变空串）、密码 null 变空串，构造 `UsernamePasswordAuthenticationToken.unauthenticated(username, password)`，设置 details 后交 `AuthenticationManager.authenticate`。

## 三、Bearer 令牌过滤器、解析器与 401/403 响应

### 12. `BearerTokenAuthenticationFilter.doFilterInternal` 的令牌处理与 DPoP 拒绝

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/authentication/BearerTokenAuthenticationFilter.java` L162-217：
```java
	protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
			throws ServletException, IOException {
		Authentication authenticationRequest;
		try {
			authenticationRequest = this.authenticationConverter.convert(request);
		}
		catch (OAuth2AuthenticationException invalid) {
			this.logger.trace("Sending to authentication entry point since failed to resolve bearer token", invalid);
			this.authenticationEntryPoint.commence(request, response, invalid);
			return;
		}

		if (authenticationRequest == null) {
			this.logger.trace("Did not process request since did not find bearer token");
			filterChain.doFilter(request, response);
			return;
		}

		try {
			AuthenticationManager authenticationManager = this.authenticationManagerResolver.resolve(request);
			Authentication authenticationResult = authenticationManager.authenticate(authenticationRequest);
			if (isDPoPBoundAccessToken(authenticationResult)) {
				// Prevent downgraded usage of DPoP-bound access tokens,
				// by rejecting a DPoP-bound access token received as a bearer token.
				BearerTokenError error = BearerTokenErrors.invalidToken("Invalid bearer token");
				throw new OAuth2AuthenticationException(error);
			}
			Authentication current = this.securityContextHolderStrategy.getContext().getAuthentication();
			if (current != null && current.isAuthenticated() && declaresToBuilder(authenticationResult)
					&& current.getName().equals(authenticationResult.getName())) {
				authenticationResult = authenticationResult.toBuilder().authorities((a) -> {
					Set<String> newAuthorities = a.stream()
						.map(GrantedAuthority::getAuthority)
						.collect(Collectors.toUnmodifiableSet());
					for (GrantedAuthority currentAuthority : current.getAuthorities()) {
						if (!newAuthorities.contains(currentAuthority.getAuthority())) {
							a.add(currentAuthority);
						}
					}
				}).build();
			}
			SecurityContext context = this.securityContextHolderStrategy.createEmptyContext();
			context.setAuthentication(authenticationResult);
			this.securityContextHolderStrategy.setContext(context);
			this.securityContextRepository.saveContext(context, request, response);
			if (this.logger.isDebugEnabled()) {
				this.logger.debug(LogMessage.format("Set SecurityContextHolder to %s", authenticationResult));
			}
			filterChain.doFilter(request, response);
		}
		catch (AuthenticationException failed) {
			this.securityContextHolderStrategy.clearContext();
			this.logger.trace("Failed to process authentication request", failed);
			this.authenticationFailureHandler.onAuthenticationFailure(request, response, failed);
		}
	}
```

先 `authenticationConverter.convert(request)`：抛 `OAuth2AuthenticationException` 时 trace `Sending to authentication entry point since failed to resolve bearer token` 并直接 `authenticationEntryPoint.commence` 返回；返回 null 时 trace `Did not process request since did not find bearer token` 并放行。否则用 `authenticationManagerResolver.resolve(request)` 取 manager 并认证；若结果是 DPoP 绑定令牌则抛 `OAuth2AuthenticationException(BearerTokenErrors.invalidToken("Invalid bearer token"))`；已有同名且可 `toBuilder` 的已认证上下文时合并旧权限；随后新建上下文、`setContext`、`securityContextRepository.saveContext`（默认 `RequestAttributeSecurityContextRepository`）、debug `Set SecurityContextHolder to %s` 并放行。捕获 `AuthenticationException` 时清空上下文、trace `Failed to process authentication request` 并交 `authenticationFailureHandler`（默认委托 entry point）。

### 13. `isDPoPBoundAccessToken` 的 `cnf.jkt` 判定

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/authentication/BearerTokenAuthenticationFilter.java` L315-326：
```java
	private static boolean isDPoPBoundAccessToken(Authentication authentication) {
		if (!(authentication instanceof AbstractOAuth2TokenAuthenticationToken<?> accessTokenAuthentication)) {
			return false;
		}
		ClaimAccessor accessTokenClaims = accessTokenAuthentication::getTokenAttributes;
		String jwkThumbprintClaim = null;
		Map<String, Object> confirmationMethodClaim = accessTokenClaims.getClaimAsMap("cnf");
		if (!CollectionUtils.isEmpty(confirmationMethodClaim) && confirmationMethodClaim.containsKey("jkt")) {
			jwkThumbprintClaim = (String) confirmationMethodClaim.get("jkt");
		}
		return StringUtils.hasText(jwkThumbprintClaim);
	}
```

`isDPoPBoundAccessToken` 仅对 `AbstractOAuth2TokenAuthenticationToken` 检查：取令牌属性中的 `cnf` map，若包含 `jkt` 且其字符串值 `hasText` 则返回 true；其他 Authentication 类型直接返回 false。该判定用于阻止把 DPoP 绑定令牌当作普通 Bearer 令牌降级使用。

### 14. `DefaultBearerTokenResolver` 的默认开关与解析入口

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/DefaultBearerTokenResolver.java` L43-63：
```java
	private static final String ACCESS_TOKEN_PARAMETER_NAME = "access_token";

	private static final Pattern authorizationPattern = Pattern.compile("^Bearer (?<token>[a-zA-Z0-9-._~+/]+=*)$",
			Pattern.CASE_INSENSITIVE);

	private boolean allowFormEncodedBodyParameter = false;

	private boolean allowUriQueryParameter = false;

	private String bearerTokenHeaderName = HttpHeaders.AUTHORIZATION;

	@Override
	public @Nullable String resolve(final HttpServletRequest request) {
		// @formatter:off
		return resolveToken(
			resolveFromAuthorizationHeader(request),
			resolveAccessTokenFromQueryString(request),
			resolveAccessTokenFromBody(request)
		);
		// @formatter:on
	}
```

`authorizationPattern` 为 `^Bearer (?<token>[a-zA-Z0-9-._~+/]+=*)$` 并启用 `CASE_INSENSITIVE`；`allowFormEncodedBodyParameter` 与 `allowUriQueryParameter` 默认均为 false；`bearerTokenHeaderName` 默认 `Authorization`。`resolve` 合并来自请求头、查询串与表单体的三个候选并交 `resolveToken`。

### 15. `DefaultBearerTokenResolver` 的多令牌、空令牌与请求头解析

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/DefaultBearerTokenResolver.java` L65-104：
```java
	private static @Nullable String resolveToken(@Nullable String... accessTokens) {
		if (accessTokens == null || accessTokens.length == 0) {
			return null;
		}

		String accessToken = null;
		for (String token : accessTokens) {
			if (accessToken == null) {
				accessToken = token;
			}
			else if (token != null) {
				BearerTokenError error = BearerTokenErrors
					.invalidRequest("Found multiple bearer tokens in the request");
				throw new OAuth2AuthenticationException(error);
			}
		}

		if (accessToken != null && accessToken.isBlank()) {
			BearerTokenError error = BearerTokenErrors
				.invalidRequest("The requested token parameter is an empty string");
			throw new OAuth2AuthenticationException(error);
		}

		return accessToken;
	}

	private @Nullable String resolveFromAuthorizationHeader(HttpServletRequest request) {
		String authorization = request.getHeader(this.bearerTokenHeaderName);
		if (!StringUtils.startsWithIgnoreCase(authorization, "bearer")) {
			return null;
		}

		Matcher matcher = authorizationPattern.matcher(authorization);
		if (!matcher.matches()) {
			BearerTokenError error = BearerTokenErrors.invalidToken("Bearer token is malformed");
			throw new OAuth2AuthenticationException(error);
		}

		return matcher.group("token");
	}
```

`resolveToken` 遍历候选：已有令牌时再出现非 null 令牌即抛 `invalid_request`，描述为 `Found multiple bearer tokens in the request`；最终令牌为空白字符串时抛 `invalid_request`，描述为 `The requested token parameter is an empty string`。`resolveFromAuthorizationHeader` 在请求头不以 `bearer`（忽略大小写）开头时返回 null；以 bearer 开头但与正则不匹配时抛 `invalid_token`，描述为 `Bearer token is malformed`；匹配则返回 `token` 捕获组。

### 16. `DefaultBearerTokenResolver` 的查询串与表单体来源

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/DefaultBearerTokenResolver.java` L106-127：
```java
	private @Nullable String resolveAccessTokenFromQueryString(HttpServletRequest request) {
		if (!this.allowUriQueryParameter || !HttpMethod.GET.name().equals(request.getMethod())) {
			return null;
		}

		return resolveToken(request.getParameterValues(ACCESS_TOKEN_PARAMETER_NAME));
	}

	private @Nullable String resolveAccessTokenFromBody(HttpServletRequest request) {
		if (!this.allowFormEncodedBodyParameter
				|| !MediaType.APPLICATION_FORM_URLENCODED_VALUE.equals(request.getContentType())
				|| HttpMethod.GET.name().equals(request.getMethod())) {
			return null;
		}

		String queryString = request.getQueryString();
		if (queryString != null && queryString.contains(ACCESS_TOKEN_PARAMETER_NAME)) {
			return null;
		}

		return resolveToken(request.getParameterValues(ACCESS_TOKEN_PARAMETER_NAME));
	}
```

查询串与表单体默认不读：`resolveAccessTokenFromQueryString` 仅在 `allowUriQueryParameter` 为真且方法为 GET 时读取参数 `access_token`；`resolveAccessTokenFromBody` 仅在 `allowFormEncodedBodyParameter` 为真、Content-Type 等于 `application/x-www-form-urlencoded` 且方法不是 GET 时读取，且原始 queryString 包含 `access_token` 时直接返回 null。

### 17. `BearerTokenAuthenticationEntryPoint.commence` 的 401 与 `WWW-Authenticate`

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/BearerTokenAuthenticationEntryPoint.java` L68-95：
```java
	public void commence(HttpServletRequest request, HttpServletResponse response,
			AuthenticationException authException) {
		HttpStatus status = HttpStatus.UNAUTHORIZED;
		Map<String, String> parameters = new LinkedHashMap<>();
		if (this.realmName != null) {
			parameters.put("realm", this.realmName);
		}
		if (authException instanceof OAuth2AuthenticationException oAuth2AuthenticationException) {
			OAuth2Error error = oAuth2AuthenticationException.getError();
			parameters.put("error", error.getErrorCode());
			if (StringUtils.hasText(error.getDescription())) {
				parameters.put("error_description", error.getDescription());
			}
			if (StringUtils.hasText(error.getUri())) {
				parameters.put("error_uri", error.getUri());
			}
			if (error instanceof BearerTokenError bearerTokenError) {
				if (StringUtils.hasText(bearerTokenError.getScope())) {
					parameters.put("scope", bearerTokenError.getScope());
				}
				status = bearerTokenError.getHttpStatus();
			}
		}
		parameters.put("resource_metadata", this.resourceMetadataParameterResolver.apply(request));
		String wwwAuthenticate = computeWWWAuthenticateHeaderValue(parameters);
		response.addHeader(HttpHeaders.WWW_AUTHENTICATE, wwwAuthenticate);
		response.setStatus(status.value());
	}
```

初始状态 401，参数表可包含 realm；若异常是 `OAuth2AuthenticationException` 则写入 error、error_description、error_uri，若 error 为 `BearerTokenError` 还写 scope 并用 `getHttpStatus()` 覆盖状态码；始终写入 `resource_metadata`（由 `resourceMetadataParameterResolver` 基于当前请求计算），最后 `computeWWWAuthenticateHeaderValue` 生成 `Bearer k="v", ...` 头、添加 `WWW-Authenticate` 并设置状态码。

### 18. `BearerTokenAccessDeniedHandler.handle` 的 403 与 `insufficient_scope`

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/web/access/BearerTokenAccessDeniedHandler.java` L61-76：
```java
	public void handle(HttpServletRequest request, HttpServletResponse response,
			AccessDeniedException accessDeniedException) {
		Map<String, String> parameters = new LinkedHashMap<>();
		if (this.realmName != null) {
			parameters.put("realm", this.realmName);
		}
		if (request.getUserPrincipal() instanceof AbstractOAuth2TokenAuthenticationToken) {
			parameters.put("error", BearerTokenErrorCodes.INSUFFICIENT_SCOPE);
			parameters.put("error_description",
					"The request requires higher privileges than provided by the access token.");
			parameters.put("error_uri", "https://tools.ietf.org/html/rfc6750#section-3.1");
		}
		String wwwAuthenticate = computeWWWAuthenticateHeaderValue(parameters);
		response.addHeader(HttpHeaders.WWW_AUTHENTICATE, wwwAuthenticate);
		response.setStatus(HttpStatus.FORBIDDEN.value());
	}
```

参数表可包含 realm；当 `request.getUserPrincipal()` 是 `AbstractOAuth2TokenAuthenticationToken` 时写入 `error=insufficient_scope`、`error_description=The request requires higher privileges than provided by the access token.` 与 RFC 6750 的 error_uri；随后写入 `WWW-Authenticate` 头并设置 403，未认证主体只返回带 realm 的 `Bearer` 头与 403。

## 四、JWT 认证转换与解码校验

### 19. `JwtAuthenticationProvider.authenticate` 的解码与异常转换

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationProvider.java` L86-116：
```java
	public Authentication authenticate(Authentication authentication) throws AuthenticationException {
		BearerTokenAuthenticationToken bearer = (BearerTokenAuthenticationToken) authentication;
		Jwt jwt = getJwt(bearer);
		AbstractAuthenticationToken token = this.jwtAuthenticationConverter.convert(jwt);
		Assert.notNull(token, "token cannot be null");
		if (token.getDetails() == null) {
			token.setDetails(bearer.getDetails());
		}
		this.logger.debug("Authenticated token");
		return token;
	}

	private Jwt getJwt(BearerTokenAuthenticationToken bearer) {
		try {
			return this.jwtDecoder.decode(bearer.getToken());
		}
		catch (BadJwtException failed) {
			this.logger.debug("Failed to authenticate since the JWT was invalid");
			throw new InvalidBearerTokenException((failed.getMessage() != null) ? failed.getMessage() : "Invalid token",
					failed);
		}
		catch (JwtException failed) {
			throw new AuthenticationServiceException(
					(failed.getMessage() != null) ? failed.getMessage() : "Invalid token", failed);
		}
	}

	@Override
	public boolean supports(Class<?> authentication) {
		return BearerTokenAuthenticationToken.class.isAssignableFrom(authentication);
	}
```

`authenticate` 把请求强转为 `BearerTokenAuthenticationToken`，`getJwt(bearer)` 调 decoder decode，再交 `jwtAuthenticationConverter.convert(jwt)`，断言结果非 null，details 为空时复制 bearer 的 details，debug `Authenticated token`。`getJwt` 中 `BadJwtException` debug `Failed to authenticate since the JWT was invalid` 并转抛 `InvalidBearerTokenException`（消息取原消息或 `Invalid token`）；其他 `JwtException` 转抛 `AuthenticationServiceException`。`supports` 仅支持 `BearerTokenAuthenticationToken` 及其子类。

### 20. `JwtAuthenticationConverter.convert` 的权限合并

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtAuthenticationConverter.java` L45-60：
```java
public class JwtAuthenticationConverter implements Converter<Jwt, AbstractAuthenticationToken> {

	private static final String AUTHORITY = FactorGrantedAuthority.BEARER_AUTHORITY;

	private Converter<Jwt, OAuth2AuthenticatedPrincipal> jwtPrincipalConverter = JwtAuthenticatedPrincipal::new;

	private Converter<Jwt, Collection<GrantedAuthority>> jwtGrantedAuthoritiesConverter = new JwtGrantedAuthoritiesConverter();

	@Override
	public final AbstractAuthenticationToken convert(Jwt jwt) {
		Collection<GrantedAuthority> authorities = new HashSet<>(this.jwtGrantedAuthoritiesConverter.convert(jwt));
		authorities.add(FactorGrantedAuthority.fromAuthority(AUTHORITY));
		OAuth2AuthenticatedPrincipal principal = this.jwtPrincipalConverter.convert(jwt);
		authorities.addAll(principal.getAuthorities());
		return new JwtAuthenticationToken(jwt, principal, authorities);
	}
```

`AUTHORITY` 常量取 `FactorGrantedAuthority.BEARER_AUTHORITY`（未归档）；默认 principal 转换器为 `JwtAuthenticatedPrincipal::new`，默认权限转换器为 `new JwtGrantedAuthoritiesConverter()`。`convert` 用 `HashSet` 合并权限转换器结果、追加 `FactorGrantedAuthority.fromAuthority(AUTHORITY)`、再合并 principal 自带的权限，最后返回 `new JwtAuthenticationToken(jwt, principal, authorities)`。`JwtAuthenticatedPrincipal` 默认以 `sub` 为名称 claim。

### 21. `JwtGrantedAuthoritiesConverter` 的前缀与默认 claim

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtGrantedAuthoritiesConverter.java` L47-71：
```java
	private static final String DEFAULT_AUTHORITY_PREFIX = "SCOPE_";

	private static final String DEFAULT_AUTHORITIES_CLAIM_DELIMITER = " ";

	private static final Collection<String> WELL_KNOWN_AUTHORITIES_CLAIM_NAMES = Arrays.asList("scope", "scp");

	private String authorityPrefix = DEFAULT_AUTHORITY_PREFIX;

	private String authoritiesClaimDelimiter = DEFAULT_AUTHORITIES_CLAIM_DELIMITER;

	private Collection<String> authoritiesClaimNames = WELL_KNOWN_AUTHORITIES_CLAIM_NAMES;

	/**
	 * Extract {@link GrantedAuthority}s from the given {@link Jwt}.
	 * @param jwt The {@link Jwt} token
	 * @return The {@link GrantedAuthority authorities} read from the token scopes
	 */
	@Override
	public Collection<GrantedAuthority> convert(Jwt jwt) {
		Collection<GrantedAuthority> grantedAuthorities = new ArrayList<>();
		for (String authority : getAuthorities(jwt)) {
			grantedAuthorities.add(new SimpleGrantedAuthority(this.authorityPrefix + authority));
		}
		return grantedAuthorities;
	}
```

默认前缀 `SCOPE_`、分隔符空格、claim 名顺序为 `scope` 后 `scp`；`convert` 对 `getAuthorities(jwt)` 的每一项创建 `SimpleGrantedAuthority(authorityPrefix + authority)`。JWT 中的 `scope` 或 `scp` 字符串因此会变成带 `SCOPE_` 前缀的权限。

### 22. `getAuthorities` 的 String/Collection 分支与未校验强转

原文件 `oauth2/oauth2-resource-server/src/main/java/org/springframework/security/oauth2/server/resource/authentication/JwtGrantedAuthoritiesConverter.java` L109-143：
```java
	private @Nullable String getAuthoritiesClaimName(Jwt jwt) {
		for (String claimName : this.authoritiesClaimNames) {
			if (jwt.hasClaim(claimName)) {
				return claimName;
			}
		}
		return null;
	}

	private Collection<String> getAuthorities(Jwt jwt) {
		String claimName = getAuthoritiesClaimName(jwt);
		if (claimName == null) {
			this.logger.trace("Returning no authorities since could not find any claims that might contain scopes");
			return Collections.emptyList();
		}
		if (this.logger.isTraceEnabled()) {
			this.logger.trace(LogMessage.format("Looking for scopes in claim %s", claimName));
		}
		Object authorities = jwt.getClaim(claimName);
		if (authorities instanceof String) {
			if (StringUtils.hasText((String) authorities)) {
				return Arrays.asList(((String) authorities).split(this.authoritiesClaimDelimiter));
			}
			return Collections.emptyList();
		}
		if (authorities instanceof Collection) {
			return castAuthoritiesToCollection(authorities);
		}
		return Collections.emptyList();
	}

	@SuppressWarnings("unchecked")
	private Collection<String> castAuthoritiesToCollection(Object authorities) {
		return (Collection<String>) authorities;
	}
```

`getAuthoritiesClaimName` 返回第一个 `jwt.hasClaim(claimName)` 的 claim 名，都没有返回 null；`getAuthorities` 在名称为 null 时 trace 并返回空列表；claim 值为 String 且 `hasText` 才按分隔符切分，空串返回空；为 Collection 时直接 `castAuthoritiesToCollection` 做 unchecked 强转 `Collection<String>`（不检查元素类型）；其他类型返回空列表。

### 23. `NimbusJwtDecoder.decode` 与 `parse` 的未签名令牌和畸形令牌

原文件 `oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/NimbusJwtDecoder.java` L139-160：
```java
	public Jwt decode(String token) throws JwtException {
		JWT jwt = parse(token);
		if (jwt instanceof PlainJWT) {
			this.logger.trace("Failed to decode unsigned token");
			throw new BadJwtException("Unsupported algorithm of " + jwt.getHeader().getAlgorithm());
		}
		Jwt createdJwt = createJwt(token, jwt);
		return validateJwt(createdJwt);
	}

	private JWT parse(String token) {
		try {
			return JWTParser.parse(token);
		}
		catch (Exception ex) {
			this.logger.trace("Failed to parse token", ex);
			if (ex instanceof ParseException) {
				throw new BadJwtException(String.format(DECODING_ERROR_MESSAGE_TEMPLATE, "Malformed token"), ex);
			}
			throw new BadJwtException(String.format(DECODING_ERROR_MESSAGE_TEMPLATE, ex.getMessage()), ex);
		}
	}
```

`decode` 先 `parse(token)`；若解析结果是 `PlainJWT`（未签名）则 trace `Failed to decode unsigned token` 并抛 `BadJwtException("Unsupported algorithm of " + alg)`；否则 `createJwt` 验签并转换后 `validateJwt`。`parse` 用 `JWTParser.parse`，`ParseException` 映射为 `Malformed token`，其他异常映射为带原消息的 `BadJwtException`，消息模板为 `An error occurred while attempting to decode the Jwt: %s`。

### 24. `NimbusJwtDecoder.validateJwt` 的校验失败消息

原文件 `oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/NimbusJwtDecoder.java` L195-212：
```java
	private Jwt validateJwt(Jwt jwt) {
		OAuth2TokenValidatorResult result = this.jwtValidator.validate(jwt);
		if (result.hasErrors()) {
			Collection<OAuth2Error> errors = result.getErrors();
			String validationErrorString = getJwtValidationExceptionMessage(errors);
			throw new JwtValidationException(validationErrorString, errors);
		}
		return jwt;
	}

	private String getJwtValidationExceptionMessage(Collection<OAuth2Error> errors) {
		for (OAuth2Error oAuth2Error : errors) {
			if (StringUtils.hasLength(oAuth2Error.getDescription())) {
				return String.format(DECODING_ERROR_MESSAGE_TEMPLATE, oAuth2Error.getDescription());
			}
		}
		return "Unable to validate Jwt";
	}
```

`validateJwt` 调 `jwtValidator.validate(jwt)`，有错误时取错误集合，`getJwtValidationExceptionMessage` 返回第一条带非空 description 的错误格式化消息（模板 `An error occurred while attempting to decode the Jwt: %s`），全部没有 description 时返回 `Unable to validate Jwt`；随后抛 `JwtValidationException(message, errors)`。通过则原样返回 Jwt。

### 25. `NimbusJwtDecoder.withIssuerLocation` 自动附加 issuer 校验器

原文件 `oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/NimbusJwtDecoder.java` L230-240：
```java
	public static JwkSetUriJwtDecoderBuilder withIssuerLocation(String issuer) {
		return new JwkSetUriJwtDecoderBuilder((rest) -> {
			Map<String, Object> configuration = JwtDecoderProviderConfigurationUtils
				.getConfigurationForIssuerLocation(issuer, rest);
			JwtDecoderProviderConfigurationUtils.validateIssuer(configuration, issuer);
			Object jwksUri = configuration.get("jwks_uri");
			Assert.notNull(jwksUri, "The public JWK Set URI must not be null");
			return jwksUri.toString();
		}, JwtDecoderProviderConfigurationUtils::getJWSAlgorithms)
			.validator(JwtValidators.createDefaultWithIssuer(issuer));
	}
```

`withIssuerLocation(issuer)` 构建 `JwkSetUriJwtDecoderBuilder`：通过 `JwtDecoderProviderConfigurationUtils.getConfigurationForIssuerLocation` 获取配置、`validateIssuer` 校验配置中的 issuer 与入参一致、断言 `jwks_uri` 非 null 并返回其字符串；随后调用 `.validator(JwtValidators.createDefaultWithIssuer(issuer))`，把 issuer 校验加入默认校验器。

### 26. `JwtValidators` 的三个工厂与默认校验器范围

原文件 `oauth2/oauth2-jose/src/main/java/org/springframework/security/oauth2/jwt/JwtValidators.java` L61-112：
```java
	public static OAuth2TokenValidator<Jwt> createDefaultWithIssuer(String issuer) {
		return createDefaultWithValidators(new JwtIssuerValidator(issuer));
	}

	/**
	 * <p>
	 * Create a {@link Jwt} Validator that contains all standard validators.
	 * </p>
	 * <p>
	 * User's wanting to leverage the defaults plus additional validation can add the
	 * result of this method to {@code DelegatingOAuth2TokenValidator} along with the
	 * additional validators.
	 * </p>
	 * @return - a delegating validator containing all standard validators as well as any
	 * supplied
	 */
	public static OAuth2TokenValidator<Jwt> createDefault() {
		return new DelegatingOAuth2TokenValidator<>(Arrays.asList(JwtTypeValidator.jwt(), new JwtTimestampValidator(),
				new X509CertificateThumbprintValidator(
						X509CertificateThumbprintValidator.DEFAULT_X509_CERTIFICATE_SUPPLIER)));
	}

	/**
	 * <p>
	 * Create a {@link Jwt} default validator with standard validators and additional
	 * validators.
	 * </p>
	 * @param validators additional validators
	 * @return - a delegating validator containing all standard validators with additional
	 * validators
	 * @since 6.3
	 */
	public static OAuth2TokenValidator<Jwt> createDefaultWithValidators(List<OAuth2TokenValidator<Jwt>> validators) {
		Assert.notEmpty(validators, "validators cannot be null or empty");
		List<OAuth2TokenValidator<Jwt>> tokenValidators = new ArrayList<>(validators);
		X509CertificateThumbprintValidator x509CertificateThumbprintValidator = CollectionUtils
			.findValueOfType(tokenValidators, X509CertificateThumbprintValidator.class);
		if (x509CertificateThumbprintValidator == null) {
			tokenValidators.add(0, new X509CertificateThumbprintValidator(
					X509CertificateThumbprintValidator.DEFAULT_X509_CERTIFICATE_SUPPLIER));
		}
		JwtTimestampValidator jwtTimestampValidator = CollectionUtils.findValueOfType(tokenValidators,
				JwtTimestampValidator.class);
		if (jwtTimestampValidator == null) {
			tokenValidators.add(0, new JwtTimestampValidator());
		}
		JwtTypeValidator typeValidator = CollectionUtils.findValueOfType(tokenValidators, JwtTypeValidator.class);
		if (typeValidator == null) {
			tokenValidators.add(0, JwtTypeValidator.jwt());
		}
		return new DelegatingOAuth2TokenValidator<>(tokenValidators);
	}
```

`createDefaultWithIssuer(issuer)` 等价于 `createDefaultWithValidators(new JwtIssuerValidator(issuer))`。`createDefault()` 只包含 `JwtTypeValidator.jwt()`、`new JwtTimestampValidator()` 与 `new X509CertificateThumbprintValidator(DEFAULT_X509_CERTIFICATE_SUPPLIER)`——不含 issuer 与 audience 校验。`createDefaultWithValidators` 复制入参列表，并依次检查缺少 `X509CertificateThumbprintValidator`、`JwtTimestampValidator`、`JwtTypeValidator` 时在索引 0 处补齐，最后返回 `DelegatingOAuth2TokenValidator`。

### 27. `OAuth2ResourceServerConfigurer` 的默认拒绝处理、入口与 CSRF 忽略注册

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/oauth2/server/resource/OAuth2ResourceServerConfigurer.java` L357-396：
```java
	private void registerDefaultAccessDeniedHandler(H http) {
		ExceptionHandlingConfigurer<H> exceptionHandling = http.getConfigurer(ExceptionHandlingConfigurer.class);
		if (exceptionHandling != null) {
			exceptionHandling.defaultAccessDeniedHandlerFor(this.accessDeniedHandler, this.requestMatcher);
		}
	}

	private void registerDefaultEntryPoint(H http) {
		ExceptionHandlingConfigurer<H> exceptionHandling = http.getConfigurer(ExceptionHandlingConfigurer.class);
		if (exceptionHandling != null) {
			ContentNegotiationStrategy contentNegotiationStrategy = http
				.getSharedObject(ContentNegotiationStrategy.class);
			if (contentNegotiationStrategy == null) {
				contentNegotiationStrategy = new HeaderContentNegotiationStrategy();
			}
			MediaTypeRequestMatcher restMatcher = new MediaTypeRequestMatcher(contentNegotiationStrategy,
					MediaType.APPLICATION_ATOM_XML, MediaType.APPLICATION_FORM_URLENCODED, MediaType.APPLICATION_JSON,
					MediaType.APPLICATION_OCTET_STREAM, MediaType.APPLICATION_XML, MediaType.MULTIPART_FORM_DATA,
					MediaType.TEXT_XML);
			restMatcher.setIgnoredMediaTypes(Collections.singleton(MediaType.ALL));
			MediaTypeRequestMatcher allMatcher = new MediaTypeRequestMatcher(contentNegotiationStrategy, MediaType.ALL);
			allMatcher.setUseEquals(true);
			RequestMatcher notHtmlMatcher = new NegatedRequestMatcher(
					new MediaTypeRequestMatcher(contentNegotiationStrategy, MediaType.TEXT_HTML));
			RequestMatcher restNotHtmlMatcher = new AndRequestMatcher(Arrays.asList(notHtmlMatcher, restMatcher));
			RequestMatcher preferredMatcher = new OrRequestMatcher(
					Arrays.asList(this.requestMatcher, X_REQUESTED_WITH, restNotHtmlMatcher, allMatcher));
			exceptionHandling.defaultAuthenticationEntryPointFor(this.authenticationEntryPoint, preferredMatcher);
			exceptionHandling.defaultDeniedHandlerForMissingAuthority(
					(ep) -> ep.addEntryPointFor(this.authenticationEntryPoint, preferredMatcher),
					FactorGrantedAuthority.BEARER_AUTHORITY);
		}
	}

	private void registerDefaultCsrfOverride(H http) {
		CsrfConfigurer<H> csrf = http.getConfigurer(CsrfConfigurer.class);
		if (csrf != null) {
			csrf.ignoringRequestMatchers(this.requestMatcher);
		}
	}
```

`registerDefaultAccessDeniedHandler` 把配置的 accessDeniedHandler 以 `defaultAccessDeniedHandlerFor(handler, requestMatcher)` 注册给 `ExceptionHandlingConfigurer`。`registerDefaultEntryPoint` 组合 `requestMatcher`（Bearer 请求）、`X_REQUESTED_WITH`、`restNotHtmlMatcher`（非 HTML 且媒体类型属于 REST 集合）与 `allMatcher`（`MediaType.ALL` 且 useEquals）为 `preferredMatcher`，以 `defaultAuthenticationEntryPointFor` 注册 entry point，并用 `defaultDeniedHandlerForMissingAuthority` 为 `FactorGrantedAuthority.BEARER_AUTHORITY` 追加 entry point。`registerDefaultCsrfOverride` 让 `CsrfConfigurer` 忽略 `this.requestMatcher` 匹配的请求。

### 28. `JwtConfigurer.jwkSetUri` 直接构建默认校验解码器

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/oauth2/server/resource/OAuth2ResourceServerConfigurer.java` L472-475：
```java
		public JwtConfigurer jwkSetUri(String uri) {
			this.decoder = NimbusJwtDecoder.withJwkSetUri(uri).build();
			return this;
		}
```

`JwtConfigurer.jwkSetUri(uri)` 直接执行 `this.decoder = NimbusJwtDecoder.withJwkSetUri(uri).build()`：只配置 JWK Set URI 的解码器使用 `NimbusJwtDecoder` 字段默认的 `JwtValidators.createDefault()`（仅 typ、时间戳与 x5t 校验），不会自动附加 issuer 或 audience 校验器；需要 issuer 校验时应改用 `withIssuerLocation`、传入 `decoder(...)` 或显式 `jwtValidator(...)`。

## 静态观察与未执行声明

- `ExceptionTranslationFilter` 按 cause chain 先找 `AuthenticationException` 再找 `AccessDeniedException`；响应已提交时抛 `ServletException`；`AccessDeniedException` 且当前认证为匿名或 rememberMe 时转 `InsufficientAuthenticationException` 走 entry point，否则走 `AccessDeniedHandler`。
- `AccessDeniedHandlerImpl` 无 errorPage 时 `sendError(403, "Forbidden")`，有 errorPage 时写请求属性、`setStatus(403)` 并 forward；`ExceptionHandlingConfigurer` 默认 entry point 为 `Http403ForbiddenEntryPoint`（未归档）。
- 认证过滤器默认保存到 `RequestAttributeSecurityContextRepository`：`AbstractAuthenticationProcessingFilter`、`BasicAuthenticationFilter`、`BearerTokenAuthenticationFilter` 都只在成功时保存到请求属性，不自动写入 HttpSession；失败时清空 SecurityContextHolder。
- `DefaultBearerTokenResolver` 默认只接受 `Authorization: Bearer ...` 头（正则忽略大小写但仅允许 `[a-zA-Z0-9-._~+/]+=*` 字符集），query 与 form 默认关闭；多个令牌、空白令牌抛 `invalid_request`，畸形头抛 `invalid_token`。
- `BearerTokenAuthenticationFilter` 遇到 converter 抛出的 `OAuth2AuthenticationException` 直接走 entry point 并终止；DPoP 绑定令牌（`cnf.jkt`）作为 Bearer 提交时以 `Invalid bearer token` 拒绝；`BearerTokenAuthenticationEntryPoint` 始终写 `resource_metadata`，`BearerTokenAccessDeniedHandler` 对 OAuth2 token 认证写 `insufficient_scope`。
- `JwtAuthenticationConverter` 默认权限为 `SCOPE_` 前缀的 scope/scp（集合元素类型未校验）加 `FactorGrantedAuthority.BEARER_AUTHORITY` 加 principal 自带权限；`NimbusJwtDecoder.withJwkSetUri(...).build()` 与 `JwtValidators.createDefault()` 默认不含 issuer/audience 校验，只有 `withIssuerLocation` 会添加 `JwtIssuerValidator`。
- 以上结论全部来自固定提交源码的静态阅读；未安装、未编译、未运行 Spring Security，未运行任何认证、JWT 解码或授权测试，所有行为未执行、未实测。
