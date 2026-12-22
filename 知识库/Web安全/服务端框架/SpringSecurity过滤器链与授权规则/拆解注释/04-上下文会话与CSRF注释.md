# 拆解注释 04：SecurityContext、会话与 CSRF

本篇围绕 Spring Security `7.2.1`（标签 `7.2.1`，tag object `04d776c5399fdb94c6150572a1d7adfb33f272d3`，解引用提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee`，提交日期 `2026-12-10T08:06:03+00:00`，归档取得日期 2026-12-22）的`SecurityContextConfigurer` 的 `requireExplicitSave` 分支、两个上下文过滤器、默认仓储与 `HttpSessionSecurityContextRepository` 的保存条件、会话策略与 `SessionManagementFilter`，以及 `CsrfFilter` 默认匹配、XOR 令牌、两种令牌仓库与 `CsrfConfigurer.spa()`，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `b21fb6d69a1392ed3b0d83ebd8e931bf2670faee` 的仓库相对路径，代码块由构建脚本从 `上游原文/spring-security-7.2.1/` 的归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Spring Security，未运行任何测试或请求，结论未执行、未实测。

## 一、SecurityContext 过滤器与默认仓储

### 1. `SecurityContextConfigurer` 的默认仓储选择

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SecurityContextConfigurer.java` L70-106：
```java
	private boolean requireExplicitSave = true;

	/**
	 * Creates a new instance.
	 * @see HttpSecurity#securityContext(Customizer)
	 */
	public SecurityContextConfigurer() {
	}

	/**
	 * Specifies the shared {@link SecurityContextRepository} that is to be used.
	 * @param securityContextRepository the {@link SecurityContextRepository} to use
	 * @return the {@link HttpSecurity} for further customizations
	 */
	public SecurityContextConfigurer<H> securityContextRepository(SecurityContextRepository securityContextRepository) {
		getBuilder().setSharedObject(SecurityContextRepository.class, securityContextRepository);
		return this;
	}

	public SecurityContextConfigurer<H> requireExplicitSave(boolean requireExplicitSave) {
		this.requireExplicitSave = requireExplicitSave;
		return this;
	}

	boolean isRequireExplicitSave() {
		return this.requireExplicitSave;
	}

	SecurityContextRepository getSecurityContextRepository() {
		SecurityContextRepository securityContextRepository = getBuilder()
			.getSharedObject(SecurityContextRepository.class);
		if (securityContextRepository == null) {
			securityContextRepository = new DelegatingSecurityContextRepository(
					new RequestAttributeSecurityContextRepository(), new HttpSessionSecurityContextRepository());
		}
		return securityContextRepository;
	}
```

字段 `requireExplicitSave` 默认 true（7.x 默认不自动回写上下文）；`securityContextRepository(...)` 把仓储写入 builder 的共享对象；`getSecurityContextRepository` 优先取共享对象，未设置时构造 `DelegatingSecurityContextRepository(new RequestAttributeSecurityContextRepository(), new HttpSessionSecurityContextRepository())`，请求属性优先于 HttpSession。

### 2. `SecurityContextConfigurer.configure` 的显式保存分支

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SecurityContextConfigurer.java` L110-132：
```java
	public void configure(H http) {
		SecurityContextRepository securityContextRepository = getSecurityContextRepository();
		if (this.requireExplicitSave) {
			SecurityContextHolderFilter securityContextHolderFilter = postProcess(
					new SecurityContextHolderFilter(securityContextRepository));
			securityContextHolderFilter.setSecurityContextHolderStrategy(getSecurityContextHolderStrategy());
			http.addFilter(securityContextHolderFilter);
		}
		else {
			SecurityContextPersistenceFilter securityContextFilter = new SecurityContextPersistenceFilter(
					securityContextRepository);
			securityContextFilter.setSecurityContextHolderStrategy(getSecurityContextHolderStrategy());
			SessionManagementConfigurer<?> sessionManagement = http.getConfigurer(SessionManagementConfigurer.class);
			SessionCreationPolicy sessionCreationPolicy = (sessionManagement != null)
					? sessionManagement.getSessionCreationPolicy() : null;
			if (SessionCreationPolicy.ALWAYS == sessionCreationPolicy) {
				securityContextFilter.setForceEagerSessionCreation(true);
				http.addFilter(postProcess(new ForceEagerSessionCreationFilter()));
			}
			securityContextFilter = postProcess(securityContextFilter);
			http.addFilter(securityContextFilter);
		}
	}
```

先取仓储。`requireExplicitSave=true` 时后处理并添加 `SecurityContextHolderFilter`，并设置安全上下文策略；false 时构造旧版 `SecurityContextPersistenceFilter`，若共享的 `SessionManagementConfigurer` 策略为 `SessionCreationPolicy.ALWAYS` 则开启 `forceEagerSessionCreation` 并额外添加 `ForceEagerSessionCreationFilter`，随后后处理持久化过滤器并加入链。

### 3. `SecurityContextHolderFilter.doFilter` 只加载与清理，不保存

原文件 `web/src/main/java/org/springframework/security/web/context/SecurityContextHolderFilter.java` L72-88：
```java
	private void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws ServletException, IOException {
		if (request.getAttribute(FILTER_APPLIED) != null) {
			chain.doFilter(request, response);
			return;
		}
		request.setAttribute(FILTER_APPLIED, Boolean.TRUE);
		Supplier<SecurityContext> deferredContext = this.securityContextRepository.loadDeferredContext(request);
		try {
			this.securityContextHolderStrategy.setDeferredContext(deferredContext);
			chain.doFilter(request, response);
		}
		finally {
			this.securityContextHolderStrategy.clearContext();
			request.removeAttribute(FILTER_APPLIED);
		}
	}
```

防重入（`FILTER_APPLIED` 属性存在时直接放行）；置属性后用 `securityContextRepository.loadDeferredContext(request)` 取得延迟 Supplier，`setDeferredContext` 交给策略，再 `chain.doFilter`；finally 清空上下文并移除属性。整段没有任何 `saveContext` 调用，认证后的持久化必须由认证过滤器或应用显式完成。

### 4. `SecurityContextPersistenceFilter.doFilter` 退出时保存上下文

原文件 `web/src/main/java/org/springframework/security/web/context/SecurityContextPersistenceFilter.java` L90-127：
```java
	private void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws IOException, ServletException {
		// ensure that filter is only applied once per request
		if (request.getAttribute(FILTER_APPLIED) != null) {
			chain.doFilter(request, response);
			return;
		}
		request.setAttribute(FILTER_APPLIED, Boolean.TRUE);
		if (this.forceEagerSessionCreation) {
			HttpSession session = request.getSession();
			if (this.logger.isDebugEnabled() && session.isNew()) {
				this.logger.debug(LogMessage.format("Created session %s eagerly", session.getId()));
			}
		}
		HttpRequestResponseHolder holder = new HttpRequestResponseHolder(request, response);
		SecurityContext contextBeforeChainExecution = this.repo.loadContext(holder);
		try {
			this.securityContextHolderStrategy.setContext(contextBeforeChainExecution);
			if (contextBeforeChainExecution.getAuthentication() == null) {
				logger.debug("Set SecurityContextHolder to empty SecurityContext");
			}
			else {
				if (this.logger.isDebugEnabled()) {
					this.logger
						.debug(LogMessage.format("Set SecurityContextHolder to %s", contextBeforeChainExecution));
				}
			}
			chain.doFilter(holder.getRequest(), holder.getResponse());
		}
		finally {
			SecurityContext contextAfterChainExecution = this.securityContextHolderStrategy.getContext();
			// Crucial removal of SecurityContextHolder contents before anything else.
			this.securityContextHolderStrategy.clearContext();
			this.repo.saveContext(contextAfterChainExecution, holder.getRequest(), holder.getResponse());
			request.removeAttribute(FILTER_APPLIED);
			this.logger.debug("Cleared SecurityContextHolder to complete request");
		}
	}
```

标有 `@Deprecated` 的旧过滤器：防重入；`forceEagerSessionCreation` 为真时提前 `request.getSession()` 并 debug `Created session %s eagerly`；用 `HttpRequestResponseHolder` 调 `repo.loadContext(holder)` 取前置上下文；try 中 `setContext` 并 debug（authentication 为 null 时输出 `Set SecurityContextHolder to empty SecurityContext`，否则 `Set SecurityContextHolder to %s`），以 holder 的请求/响应继续链；finally 在清空上下文之前取 `contextAfterChainExecution`，`clearContext()` 后调用 `repo.saveContext(contextAfterChainExecution, holder.getRequest(), holder.getResponse())`，移除属性并 debug `Cleared SecurityContextHolder to complete request`。

### 5. `SecurityContextRepository.loadDeferredContext` 的默认包装

原文件 `web/src/main/java/org/springframework/security/web/context/SecurityContextRepository.java` L68-88：
```java
	@Deprecated
	SecurityContext loadContext(HttpRequestResponseHolder requestResponseHolder);

	/**
	 * Defers loading the {@link SecurityContext} using the {@link HttpServletRequest}
	 * until it is needed by the application.
	 * @param request the {@link HttpServletRequest} to load the {@link SecurityContext}
	 * from
	 * @return a {@link DeferredSecurityContext} that returns the {@link SecurityContext}
	 * which cannot be null
	 * @since 5.8
	 */
	default DeferredSecurityContext loadDeferredContext(HttpServletRequest request) {
		Supplier<SecurityContext> supplier = () -> {
			@SuppressWarnings("NullAway") // fixed when remove deprecated method
			HttpRequestResponseHolder holder = new HttpRequestResponseHolder(request, null);
			return loadContext(holder);
		};
		return new SupplierDeferredSecurityContext(SingletonSupplier.of(supplier),
				SecurityContextHolder.getContextHolderStrategy());
	}
```

`loadContext(HttpRequestResponseHolder)` 标记 `@Deprecated`；默认 `loadDeferredContext` 用 lambda 包装旧方法（构造 `new HttpRequestResponseHolder(request, null)` 作为响应为 null 的占位），交给 `new SupplierDeferredSecurityContext(SingletonSupplier.of(supplier), SecurityContextHolder.getContextHolderStrategy())`，延迟到首次 `get()` 才真正读取。

### 6. `HttpSessionSecurityContextRepository`：延迟加载与会话写入分支

原文件 `web/src/main/java/org/springframework/security/web/context/HttpSessionSecurityContextRepository.java` L144-175：
```java
	@Override
	public DeferredSecurityContext loadDeferredContext(HttpServletRequest request) {
		Supplier<SecurityContext> supplier = () -> readSecurityContextFromSession(request.getSession(false));
		return new SupplierDeferredSecurityContext(supplier, this.securityContextHolderStrategy);
	}

	@Override
	public void saveContext(SecurityContext context, HttpServletRequest request, HttpServletResponse response) {
		SaveContextOnUpdateOrErrorResponseWrapper responseWrapper = WebUtils.getNativeResponse(response,
				SaveContextOnUpdateOrErrorResponseWrapper.class);
		if (responseWrapper == null) {
			saveContextInHttpSession(context, request);
			return;
		}
		responseWrapper.saveContext(context);
	}

	private void saveContextInHttpSession(SecurityContext context, HttpServletRequest request) {
		if (isTransient(context) || isTransient(context.getAuthentication())) {
			return;
		}
		SecurityContext emptyContext = generateNewContext();
		if (emptyContext.equals(context)) {
			HttpSession session = request.getSession(false);
			removeContextFromSession(context, session);
		}
		else {
			boolean createSession = this.allowSessionCreation;
			HttpSession session = request.getSession(createSession);
			setContextInSession(context, session);
		}
	}
```

`loadDeferredContext` 的 supplier 为 `readSecurityContextFromSession(request.getSession(false))`，不创建会话；`saveContext` 先尝试从响应上取原生 `SaveContextOnUpdateOrErrorResponseWrapper`，没有则直接 `saveContextInHttpSession`，有则委托 `responseWrapper.saveContext(context)`（保存时机绑定响应提交或更新）。`saveContextInHttpSession` 跳过 `@Transient` 的上下文与认证；空上下文只清理既有 session 属性，非空才 `getSession(allowSessionCreation)` 并写入。

### 7. `HttpSessionSecurityContextRepository`：会话读取与类型异常告警

原文件 `web/src/main/java/org/springframework/security/web/context/HttpSessionSecurityContextRepository.java` L195-242：
```java
	@Override
	public boolean containsContext(HttpServletRequest request) {
		HttpSession session = request.getSession(false);
		if (session == null) {
			return false;
		}
		return session.getAttribute(this.springSecurityContextKey) != null;
	}

	/**
	 * Reads the {@link SecurityContext} from the given session, if present.
	 * @param httpSession the session obtained from the request.
	 */
	private @Nullable SecurityContext readSecurityContextFromSession(HttpSession httpSession) {
		if (httpSession == null) {
			this.logger.trace("No HttpSession currently exists");
			return null;
		}
		// Session exists, so try to obtain a context from it.
		Object contextFromSession = httpSession.getAttribute(this.springSecurityContextKey);
		if (contextFromSession == null) {
			if (this.logger.isTraceEnabled()) {
				this.logger.trace(LogMessage.format("Did not find SecurityContext in HttpSession %s "
						+ "using the SPRING_SECURITY_CONTEXT session attribute", httpSession.getId()));
			}
			return null;
		}

		// We now have the security context object from the session.
		if (!(contextFromSession instanceof SecurityContext)) {
			this.logger.warn(LogMessage.format(
					"%s did not contain a SecurityContext but contained: '%s'; are you improperly "
							+ "modifying the HttpSession directly (you should always use SecurityContextHolder) "
							+ "or using the HttpSession attribute reserved for this class?",
					this.springSecurityContextKey, contextFromSession));
			return null;
		}

		if (this.logger.isTraceEnabled()) {
			this.logger
				.trace(LogMessage.format("Retrieved %s from %s", contextFromSession, this.springSecurityContextKey));
		}
		else if (this.logger.isDebugEnabled()) {
			this.logger.debug(LogMessage.format("Retrieved %s", contextFromSession));
		}
		// Everything OK. The only non-null return from this method.
		return (SecurityContext) contextFromSession;
	}
```

`containsContext` 只看 `getSession(false)` 是否存在且 `SPRING_SECURITY_CONTEXT` 属性非 null。`readSecurityContextFromSession` 在无会话时 trace `No HttpSession currently exists` 返回 null；属性缺失 trace 并返回 null；属性不是 `SecurityContext` 时打 WARN（提示不要直接改写 HttpSession、应使用 SecurityContextHolder）并返回 null；正常时 trace `Retrieved %s from %s` 或 debug `Retrieved %s` 后返回。

### 8. `SaveToSessionResponseWrapper.saveContext` 的空/匿名与变更判定

原文件 `web/src/main/java/org/springframework/security/web/context/HttpSessionSecurityContextRepository.java` L395-436：
```java
		@Override
		protected void saveContext(SecurityContext context) {
			if (isTransient(context)) {
				return;
			}
			final Authentication authentication = context.getAuthentication();
			if (isTransient(authentication)) {
				return;
			}
			HttpSession httpSession = this.request.getSession(false);
			String springSecurityContextKey = HttpSessionSecurityContextRepository.this.springSecurityContextKey;
			// See SEC-776
			if (authentication == null
					|| HttpSessionSecurityContextRepository.this.trustResolver.isAnonymous(authentication)) {
				if (httpSession != null && this.authBeforeExecution != null) {
					// SEC-1587 A non-anonymous context may still be in the session
					// SEC-1735 remove if the contextBeforeExecution was not anonymous
					httpSession.removeAttribute(springSecurityContextKey);
					this.isSaveContextInvoked = true;
				}
				if (this.logger.isDebugEnabled()) {
					if (authentication == null) {
						this.logger.debug("Did not store empty SecurityContext");
					}
					else {
						this.logger.debug("Did not store anonymous SecurityContext");
					}
				}
				return;
			}
			httpSession = (httpSession != null) ? httpSession : createNewSessionIfAllowed(context);
			// If HttpSession exists, store current SecurityContext but only if it has
			// actually changed in this thread (see SEC-37, SEC-1307, SEC-1528)
			if (httpSession != null) {
				// We may have a new session, so check also whether the context attribute
				// is set SEC-1561
				if (contextChanged(context) || httpSession.getAttribute(springSecurityContextKey) == null) {
					HttpSessionSecurityContextRepository.this.saveContextInHttpSession(context, this.request);
					this.isSaveContextInvoked = true;
				}
			}
		}
```

响应包装器的 `saveContext`：跳过 `@Transient`；当 authentication 为 null 或匿名时，若请求开始时存在 session 且 `authBeforeExecution != null` 则移除 `SPRING_SECURITY_CONTEXT` 并标记 `isSaveContextInvoked=true`（SEC-1587/SEC-1735 注释），debug `Did not store empty SecurityContext` 或 `Did not store anonymous SecurityContext` 后返回；否则取既有 session 或 `createNewSessionIfAllowed(context)`，在 `contextChanged(context)` 或 session 中尚无属性时调用 `saveContextInHttpSession` 并标记已保存。

### 9. `DelegatingSecurityContextRepository.loadDeferredContext` 的组合顺序

原文件 `web/src/main/java/org/springframework/security/web/context/DelegatingSecurityContextRepository.java` L69-85：
```java
	@Override
	public DeferredSecurityContext loadDeferredContext(HttpServletRequest request) {
		DeferredSecurityContext deferredSecurityContext = null;
		for (SecurityContextRepository delegate : this.delegates) {
			if (deferredSecurityContext == null) {
				deferredSecurityContext = delegate.loadDeferredContext(request);
			}
			else {
				DeferredSecurityContext next = delegate.loadDeferredContext(request);
				deferredSecurityContext = new DelegatingDeferredSecurityContext(deferredSecurityContext, next);
			}
		}
		if (deferredSecurityContext == null) {
			throw new IllegalStateException("No deferredSecurityContext found");
		}
		return deferredSecurityContext;
	}
```

按 delegates 顺序加载：第一个结果直接保存，后续每个 delegate 的结果包装为 `DelegatingDeferredSecurityContext(previous, next)`；若 delegates 为空导致结果为 null 则抛 `IllegalStateException("No deferredSecurityContext found")`。

### 10. `DelegatingDeferredSecurityContext` 的先前优先语义

原文件 `web/src/main/java/org/springframework/security/web/context/DelegatingSecurityContextRepository.java` L104-129：
```java
	static final class DelegatingDeferredSecurityContext implements DeferredSecurityContext {

		private final DeferredSecurityContext previous;

		private final DeferredSecurityContext next;

		DelegatingDeferredSecurityContext(DeferredSecurityContext previous, DeferredSecurityContext next) {
			this.previous = previous;
			this.next = next;
		}

		@Override
		public SecurityContext get() {
			SecurityContext securityContext = this.previous.get();
			if (!this.previous.isGenerated()) {
				return securityContext;
			}
			return this.next.get();
		}

		@Override
		public boolean isGenerated() {
			return this.previous.isGenerated() && this.next.isGenerated();
		}

	}
```

`get()` 先取 `previous.get()`，若 `!previous.isGenerated()` 说明前一个仓储返回了实际存在的上下文，直接返回；否则取 `next.get()`。`isGenerated()` 要求 previous 与 next 都 generated 才为真，即只有前面的仓储没有上下文时才回退到后面的仓储。

## 二、会话管理配置与 SessionManagementFilter

### 11. `SessionManagementConfigurer.init` 的仓储与策略设置

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java` L361-395：
```java
	@Override
	public void init(H http) {
		SecurityContextRepository securityContextRepository = http.getSharedObject(SecurityContextRepository.class);
		boolean stateless = isStateless();
		if (securityContextRepository == null) {
			if (stateless) {
				http.setSharedObject(SecurityContextRepository.class, new RequestAttributeSecurityContextRepository());
				this.sessionManagementSecurityContextRepository = new NullSecurityContextRepository();
			}
			else {
				HttpSessionSecurityContextRepository httpSecurityRepository = new HttpSessionSecurityContextRepository();
				httpSecurityRepository.setDisableUrlRewriting(!this.enableSessionUrlRewriting);
				httpSecurityRepository.setAllowSessionCreation(isAllowSessionCreation());
				AuthenticationTrustResolver trustResolver = http.getSharedObject(AuthenticationTrustResolver.class);
				if (trustResolver != null) {
					httpSecurityRepository.setTrustResolver(trustResolver);
				}
				this.sessionManagementSecurityContextRepository = httpSecurityRepository;
				DelegatingSecurityContextRepository defaultRepository = new DelegatingSecurityContextRepository(
						httpSecurityRepository, new RequestAttributeSecurityContextRepository());
				http.setSharedObject(SecurityContextRepository.class, defaultRepository);
			}
		}
		else {
			this.sessionManagementSecurityContextRepository = securityContextRepository;
		}
		RequestCache requestCache = http.getSharedObject(RequestCache.class);
		if (requestCache == null) {
			if (stateless) {
				http.setSharedObject(RequestCache.class, new NullRequestCache());
			}
		}
		http.setSharedObject(SessionAuthenticationStrategy.class, getSessionAuthenticationStrategy(http));
		http.setSharedObject(InvalidSessionStrategy.class, getInvalidSessionStrategy());
	}
```

`init` 读取共享 `SecurityContextRepository` 与 `isStateless()`：无共享仓储且 stateless 时共享设为 `RequestAttributeSecurityContextRepository`、会话管理用 `NullSecurityContextRepository`；非 stateless 时新建 `HttpSessionSecurityContextRepository`，按配置设置 `disableUrlRewriting=!enableSessionUrlRewriting`、`allowSessionCreation` 与可选 trustResolver，共享仓储设为 `DelegatingSecurityContextRepository(httpRepo, RequestAttributeSecurityContextRepository)`；已有共享仓储时管理仓储复用共享对象。无 RequestCache 且 stateless 时设为 `NullRequestCache`，最后把 `SessionAuthenticationStrategy` 与 `InvalidSessionStrategy` 设为共享对象。

### 12. `SessionManagementConfigurer.configure` 按配置添加四个过滤器

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java` L397-415：
```java
	@Override
	public void configure(H http) {
		SessionManagementFilter sessionManagementFilter = createSessionManagementFilter(http);
		if (sessionManagementFilter != null) {
			http.addFilter(sessionManagementFilter);
		}
		if (isConcurrentSessionControlEnabled()) {
			ConcurrentSessionFilter concurrentSessionFilter = createConcurrencyFilter(http);

			concurrentSessionFilter = postProcess(concurrentSessionFilter);
			http.addFilter(concurrentSessionFilter);
		}
		if (!this.enableSessionUrlRewriting) {
			http.addFilter(new DisableEncodeUrlFilter());
		}
		if (this.sessionPolicy == SessionCreationPolicy.ALWAYS) {
			http.addFilter(new ForceEagerSessionCreationFilter());
		}
	}
```

`createSessionManagementFilter(http)` 非 null 才添加 `SessionManagementFilter`；开启并发会话控制时后处理并添加 `ConcurrentSessionFilter`；`enableSessionUrlRewriting=false`（默认）时添加 `DisableEncodeUrlFilter`；会话策略为 `ALWAYS` 时添加 `ForceEagerSessionCreationFilter`。

### 13. `shouldRequireExplicitAuthenticationStrategy` 的默认值与冲突异常

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java` L417-433：
```java
	private boolean shouldRequireExplicitAuthenticationStrategy() {
		boolean defaultRequireExplicitAuthenticationStrategy = this.propertiesThatRequireImplicitAuthentication
			.isEmpty();
		if (this.requireExplicitAuthenticationStrategy == null) {
			// explicit is not set, use default
			return defaultRequireExplicitAuthenticationStrategy;
		}
		if (this.requireExplicitAuthenticationStrategy && !defaultRequireExplicitAuthenticationStrategy) {
			// explicit disabled and implicit requires it
			throw new IllegalStateException(
					"Invalid configuration that explicitly sets requireExplicitAuthenticationStrategy to "
							+ this.requireExplicitAuthenticationStrategy
							+ " but implicitly requires it due to the following properties being set: "
							+ this.propertiesThatRequireImplicitAuthentication);
		}
		return this.requireExplicitAuthenticationStrategy;
	}
```

`propertiesThatRequireImplicitAuthentication` 为空时默认要求显式策略（返回 true）；显式值未设置时用默认值；显式设为 true 但存在需要隐式策略的属性时抛 `IllegalStateException`，消息为 `Invalid configuration that explicitly sets requireExplicitAuthenticationStrategy to ... but implicitly requires it due to the following properties being set: ...`。

### 14. `createSessionManagementFilter` 默认返回 null

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/SessionManagementConfigurer.java` L435-460：
```java
	private SessionManagementFilter createSessionManagementFilter(H http) {
		if (shouldRequireExplicitAuthenticationStrategy()) {
			return null;
		}
		SecurityContextRepository securityContextRepository = this.sessionManagementSecurityContextRepository;
		SessionManagementFilter sessionManagementFilter = new SessionManagementFilter(securityContextRepository,
				getSessionAuthenticationStrategy(http));
		if (this.sessionAuthenticationErrorUrl != null) {
			sessionManagementFilter.setAuthenticationFailureHandler(
					new SimpleUrlAuthenticationFailureHandler(this.sessionAuthenticationErrorUrl));
		}
		InvalidSessionStrategy strategy = getInvalidSessionStrategy();
		if (strategy != null) {
			sessionManagementFilter.setInvalidSessionStrategy(strategy);
		}
		AuthenticationFailureHandler failureHandler = getSessionAuthenticationFailureHandler();
		if (failureHandler != null) {
			sessionManagementFilter.setAuthenticationFailureHandler(failureHandler);
		}
		AuthenticationTrustResolver trustResolver = http.getSharedObject(AuthenticationTrustResolver.class);
		if (trustResolver != null) {
			sessionManagementFilter.setTrustResolver(trustResolver);
		}
		sessionManagementFilter.setSecurityContextHolderStrategy(getSecurityContextHolderStrategy());
		return postProcess(sessionManagementFilter);
	}
```

`createSessionManagementFilter` 在 `shouldRequireExplicitAuthenticationStrategy()` 为真时返回 null——默认配置下不会注册 `SessionManagementFilter`；否则以管理用仓储与 `getSessionAuthenticationStrategy(http)` 构造过滤器，按配置设置 `sessionAuthenticationErrorUrl`、`InvalidSessionStrategy`、失败处理器、trustResolver 与上下文策略，最后 `postProcess` 返回。

### 15. `SessionManagementFilter.doFilter` 的会话认证与失效会话处理

原文件 `web/src/main/java/org/springframework/security/web/session/SessionManagementFilter.java` L89-133：
```java
	private void doFilter(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws IOException, ServletException {
		if (request.getAttribute(FILTER_APPLIED) != null) {
			chain.doFilter(request, response);
			return;
		}
		request.setAttribute(FILTER_APPLIED, Boolean.TRUE);
		if (!this.securityContextRepository.containsContext(request)) {
			Authentication authentication = this.securityContextHolderStrategy.getContext().getAuthentication();
			if (this.trustResolver.isAuthenticated(authentication)) {
				// The user has been authenticated during the current request, so call the
				// session strategy
				try {
					this.sessionAuthenticationStrategy.onAuthentication(authentication, request, response);
				}
				catch (SessionAuthenticationException ex) {
					// The session strategy can reject the authentication
					this.logger.debug("SessionAuthenticationStrategy rejected the authentication object", ex);
					this.securityContextHolderStrategy.clearContext();
					this.failureHandler.onAuthenticationFailure(request, response, ex);
					return;
				}
				// Eagerly save the security context to make it available for any possible
				// re-entrant requests which may occur before the current request
				// completes. SEC-1396.
				this.securityContextRepository.saveContext(this.securityContextHolderStrategy.getContext(), request,
						response);
			}
			else {
				// No security context or authentication present. Check for a session
				// timeout
				if (request.getRequestedSessionId() != null && !request.isRequestedSessionIdValid()) {
					if (this.logger.isDebugEnabled()) {
						this.logger.debug(LogMessage.format("Request requested invalid session id %s",
								request.getRequestedSessionId()));
					}
					if (this.invalidSessionStrategy != null) {
						this.invalidSessionStrategy.onInvalidSessionDetected(request, response);
						return;
					}
				}
			}
		}
		chain.doFilter(request, response);
	}
```

防重入后，仅当 `!repository.containsContext(request)` 时处理：若 `trustResolver.isAuthenticated(authentication)` 为真，调用 `sessionAuthenticationStrategy.onAuthentication`，捕获 `SessionAuthenticationException` 时 debug `SessionAuthenticationStrategy rejected the authentication object`、清空上下文、调 failureHandler 并返回；成功后立即 `repository.saveContext`（注释称 SEC-1396，便于重入请求看到上下文）。未认证时若请求带有 requestedSessionId 且无效，debug `Request requested invalid session id %s`，配置了 `invalidSessionStrategy` 则回调并返回；其余情况继续 `chain.doFilter`。

## 三、CSRF 过滤器与令牌仓库

### 16. `CsrfFilter` 的默认匹配器、拒绝处理器与请求处理器

原文件 `web/src/main/java/org/springframework/security/web/csrf/CsrfFilter.java` L65-90：
```java
	/**
	 * The default {@link RequestMatcher} that indicates if CSRF protection is required or
	 * not. The default is to ignore GET, HEAD, TRACE, OPTIONS and process all other
	 * requests.
	 */
	public static final RequestMatcher DEFAULT_CSRF_MATCHER = new DefaultRequiresCsrfMatcher();

	/**
	 * The attribute name to use when marking a given request as one that should not be
	 * filtered.
	 * <p>
	 * To use, set the attribute on your {@link HttpServletRequest}: <pre>
	 * 	CsrfFilter.skipRequest(request);
	 * </pre>
	 */
	private static final String SHOULD_NOT_FILTER = "SHOULD_NOT_FILTER" + CsrfFilter.class.getName();

	private final Log logger = LogFactory.getLog(getClass());

	private final CsrfTokenRepository tokenRepository;

	private RequestMatcher requireCsrfProtectionMatcher = DEFAULT_CSRF_MATCHER;

	private AccessDeniedHandler accessDeniedHandler = new AccessDeniedHandlerImpl();

	private CsrfTokenRequestHandler requestHandler = new XorCsrfTokenRequestAttributeHandler();
```

默认 `DEFAULT_CSRF_MATCHER = new DefaultRequiresCsrfMatcher()`（javadoc：忽略 GET/HEAD/TRACE/OPTIONS，处理其他所有请求）；`SHOULD_NOT_FILTER` 为私有跳过属性名；`requireCsrfProtectionMatcher` 默认即该 matcher；默认 `accessDeniedHandler` 为 `AccessDeniedHandlerImpl`，默认 `requestHandler` 为 `XorCsrfTokenRequestAttributeHandler`。

### 17. `CsrfFilter.doFilterInternal` 的令牌加载、比较与失败分支

原文件 `web/src/main/java/org/springframework/security/web/csrf/CsrfFilter.java` L106-135：
```java
	@Override
	protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
			throws ServletException, IOException {
		DeferredCsrfToken deferredCsrfToken = this.tokenRepository.loadDeferredToken(request, response);
		request.setAttribute(DeferredCsrfToken.class.getName(), deferredCsrfToken);
		this.requestHandler.handle(request, response, deferredCsrfToken);
		if (!this.requireCsrfProtectionMatcher.matches(request)) {
			if (this.logger.isTraceEnabled()) {
				this.logger.trace("Did not protect against CSRF since request did not match "
						+ this.requireCsrfProtectionMatcher);
			}
			filterChain.doFilter(request, response);
			return;
		}
		CsrfToken csrfToken = deferredCsrfToken.get();
		String actualToken = this.requestHandler.resolveCsrfTokenValue(request, csrfToken);
		if (actualToken != null && this.logger.isTraceEnabled()) {
			this.logger.trace(LogMessage.format("Found a CSRF token in the request"));
		}
		if (!equalsConstantTime(csrfToken.getToken(), actualToken)) {
			boolean missingToken = deferredCsrfToken.isGenerated();
			this.logger
				.debug(LogMessage.of(() -> "Invalid CSRF token found for " + UrlUtils.buildFullRequestUrl(request)));
			AccessDeniedException exception = (!missingToken) ? new InvalidCsrfTokenException(csrfToken, actualToken)
					: new MissingCsrfTokenException(actualToken);
			this.accessDeniedHandler.handle(request, response, exception);
			return;
		}
		filterChain.doFilter(request, response);
	}
```

`doFilterInternal` 从仓储 `loadDeferredToken` 并把 `DeferredCsrfToken` 放入请求属性，交 `requestHandler.handle` 暴露令牌；若 matcher 不匹配则 trace `Did not protect against CSRF since request did not match ...` 直接放行；否则 `deferredCsrfToken.get()` 与 `requestHandler.resolveCsrfTokenValue` 解析请求令牌，trace 记录 `Found a CSRF token in the request`；常量时间比较不通过时，`missingToken = deferred.isGenerated()` 决定抛 `MissingCsrfTokenException(actualToken)`（令牌是新生成）或 `InvalidCsrfTokenException(csrfToken, actualToken)`，debug `Invalid CSRF token found for <完整 URL>` 后交 `accessDeniedHandler.handle` 并返回；通过才放行。

### 18. `equalsConstantTime` 与 `DefaultRequiresCsrfMatcher`

原文件 `web/src/main/java/org/springframework/security/web/csrf/CsrfFilter.java` L193-220：
```java
	private static boolean equalsConstantTime(String expected, @Nullable String actual) {
		if (expected == actual) {
			return true;
		}
		if (expected == null || actual == null) {
			return false;
		}
		// Encode after ensure that the string is not null
		byte[] expectedBytes = Utf8.encode(expected);
		byte[] actualBytes = Utf8.encode(actual);
		return MessageDigest.isEqual(expectedBytes, actualBytes);
	}

	private static final class DefaultRequiresCsrfMatcher implements RequestMatcher {

		private final HashSet<String> allowedMethods = new HashSet<>(Arrays.asList("GET", "HEAD", "TRACE", "OPTIONS"));

		@Override
		public boolean matches(HttpServletRequest request) {
			return !this.allowedMethods.contains(request.getMethod());
		}

		@Override
		public String toString() {
			return "IsNotHttpMethod " + this.allowedMethods;
		}

	}
```

`equalsConstantTime`：同一引用返回 true；任一 null 返回 false；否则 Utf8 编码后用 `MessageDigest.isEqual` 比较字节数组。`DefaultRequiresCsrfMatcher` 保存 `GET/HEAD/TRACE/OPTIONS` 的 HashSet，`matches` 返回 `!allowedMethods.contains(request.getMethod())`，HTTP 方法名大小写敏感；`toString` 为 `IsNotHttpMethod` 加集合内容。

### 19. `CsrfConfigurer.spa()` 与 `configure` 的组件接线

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java` L232-268：
```java
	public CsrfConfigurer<H> spa() {
		this.csrfTokenRepository = CookieCsrfTokenRepository.withHttpOnlyFalse();
		this.requestHandler = new SpaCsrfTokenRequestHandler();
		return this;
	}

	@SuppressWarnings("unchecked")
	@Override
	public void configure(H http) {
		CsrfFilter filter = new CsrfFilter(this.csrfTokenRepository);
		RequestMatcher requireCsrfProtectionMatcher = getRequireCsrfProtectionMatcher();
		if (requireCsrfProtectionMatcher != null) {
			filter.setRequireCsrfProtectionMatcher(requireCsrfProtectionMatcher);
		}
		AccessDeniedHandler accessDeniedHandler = createAccessDeniedHandler(http);
		ObservationRegistry registry = getObservationRegistry();
		if (!registry.isNoop()) {
			ObservationMarkingAccessDeniedHandler observable = new ObservationMarkingAccessDeniedHandler(registry);
			accessDeniedHandler = new CompositeAccessDeniedHandler(observable, accessDeniedHandler);
		}
		if (accessDeniedHandler != null) {
			filter.setAccessDeniedHandler(accessDeniedHandler);
		}
		LogoutConfigurer<H> logoutConfigurer = http.getConfigurer(LogoutConfigurer.class);
		if (logoutConfigurer != null) {
			logoutConfigurer.addLogoutHandler(new CsrfLogoutHandler(this.csrfTokenRepository));
		}
		SessionManagementConfigurer<H> sessionConfigurer = http.getConfigurer(SessionManagementConfigurer.class);
		if (sessionConfigurer != null) {
			sessionConfigurer.addSessionAuthenticationStrategy(getSessionAuthenticationStrategy());
		}
		if (this.requestHandler != null) {
			filter.setRequestHandler(this.requestHandler);
		}
		filter = postProcess(filter);
		http.addFilter(filter);
	}
```

`spa()` 切换为 `CookieCsrfTokenRepository.withHttpOnlyFalse()` 与 `SpaCsrfTokenRequestHandler`。`configure` 用当前仓库新建 `CsrfFilter`；设置 `getRequireCsrfProtectionMatcher()`；取得 `createAccessDeniedHandler(http)`，ObservationRegistry 非 noop 时再包一层 `CompositeAccessDeniedHandler(ObservationMarkingAccessDeniedHandler, ...)`；向 `LogoutConfigurer` 添加 `CsrfLogoutHandler`、向 `SessionManagementConfigurer` 添加 `getSessionAuthenticationStrategy()`；设置 requestHandler 后 `postProcess` 并加入过滤器链。

### 20. `getRequireCsrfProtectionMatcher` 对忽略路径的排除

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java` L275-281：
```java
	private RequestMatcher getRequireCsrfProtectionMatcher() {
		if (this.ignoredCsrfProtectionMatchers.isEmpty()) {
			return this.requireCsrfProtectionMatcher;
		}
		return new AndRequestMatcher(this.requireCsrfProtectionMatcher,
				new NegatedRequestMatcher(new OrRequestMatcher(this.ignoredCsrfProtectionMatchers)));
	}
```

未配置忽略路径时直接返回默认或自定义的 require matcher；配置了忽略列表时返回 `AndRequestMatcher(require, NegatedRequestMatcher(OrRequestMatcher(ignored)))`——先满足需要保护的请求，再排除命中任一忽略 matcher 的请求。

### 21. `createAccessDeniedHandler` 只把缺失令牌视作会话失效

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java` L331-342：
```java
	private AccessDeniedHandler createAccessDeniedHandler(H http) {
		InvalidSessionStrategy invalidSessionStrategy = getInvalidSessionStrategy(http);
		AccessDeniedHandler defaultAccessDeniedHandler = getDefaultAccessDeniedHandler(http);
		if (invalidSessionStrategy == null) {
			return defaultAccessDeniedHandler;
		}
		InvalidSessionAccessDeniedHandler invalidSessionDeniedHandler = new InvalidSessionAccessDeniedHandler(
				invalidSessionStrategy);
		LinkedHashMap<Class<? extends AccessDeniedException>, AccessDeniedHandler> handlers = new LinkedHashMap<>();
		handlers.put(MissingCsrfTokenException.class, invalidSessionDeniedHandler);
		return new DelegatingAccessDeniedHandler(handlers, defaultAccessDeniedHandler);
	}
```

无 `InvalidSessionStrategy` 时返回默认处理器；有时把 `MissingCsrfTokenException` 映射到 `InvalidSessionAccessDeniedHandler(invalidSessionStrategy)`，其余异常仍走默认处理器（`DelegatingAccessDeniedHandler`）。也就是说只有“缺失令牌”才会被当作会话失效引导，错误令牌仍走 403。

### 22. `HttpSessionCsrfTokenRepository` 的保存、加载与生成

原文件 `web/src/main/java/org/springframework/security/web/csrf/HttpSessionCsrfTokenRepository.java` L50-76：
```java
	@Override
	public void saveToken(@Nullable CsrfToken token, HttpServletRequest request, HttpServletResponse response) {
		if (token == null) {
			HttpSession session = request.getSession(false);
			if (session != null) {
				session.removeAttribute(this.sessionAttributeName);
			}
		}
		else {
			HttpSession session = request.getSession();
			session.setAttribute(this.sessionAttributeName, token);
		}
	}

	@Override
	public @Nullable CsrfToken loadToken(HttpServletRequest request) {
		HttpSession session = request.getSession(false);
		if (session == null) {
			return null;
		}
		return (CsrfToken) session.getAttribute(this.sessionAttributeName);
	}

	@Override
	public CsrfToken generateToken(HttpServletRequest request) {
		return new DefaultCsrfToken(this.headerName, this.parameterName, createNewToken());
	}
```

`saveToken` 传 null 时只在会话已存在时移除属性，不主动建会话；传非 null 时 `request.getSession()` 创建会话并写入属性。`loadToken` 用 `getSession(false)`，无会话返回 null，否则取 `sessionAttributeName` 属性。`generateToken` 返回 `new DefaultCsrfToken(headerName, parameterName, createNewToken())`，默认头名、参数名与 UUID 生成逻辑见类字段。

### 23. `CookieCsrfTokenRepository.saveToken` 的 Cookie 构造与移除标记

原文件 `web/src/main/java/org/springframework/security/web/csrf/CookieCsrfTokenRepository.java` L89-123：
```java
	@Override
	public void saveToken(@Nullable CsrfToken token, HttpServletRequest request, HttpServletResponse response) {
		String tokenValue = (token != null) ? token.getToken() : "";

		ResponseCookie.ResponseCookieBuilder cookieBuilder = ResponseCookie.from(this.cookieName, tokenValue)
			.secure((this.secure != null) ? this.secure : request.isSecure())
			.path(StringUtils.hasLength(this.cookiePath) ? this.cookiePath : this.getRequestContext(request))
			.maxAge((token != null) ? this.cookieMaxAge : 0)
			.httpOnly(this.cookieHttpOnly)
			.domain(this.cookieDomain);

		this.cookieCustomizer.accept(cookieBuilder);

		ResponseCookie responseCookie = cookieBuilder.build();
		if (!StringUtils.hasLength(responseCookie.getSameSite())) {
			Cookie cookie = mapToCookie(responseCookie);
			response.addCookie(cookie);
		}
		else if (request.getServletContext().getMajorVersion() > 5) {
			Cookie cookie = mapToCookie(responseCookie);
			response.addCookie(cookie);
		}
		else {
			response.addHeader(HttpHeaders.SET_COOKIE, responseCookie.toString());
		}

		// Set request attribute to signal that response has blank cookie value,
		// which allows loadToken to return null when token has been removed
		if (!StringUtils.hasLength(tokenValue)) {
			request.setAttribute(CSRF_TOKEN_REMOVED_ATTRIBUTE_NAME, Boolean.TRUE);
		}
		else {
			request.removeAttribute(CSRF_TOKEN_REMOVED_ATTRIBUTE_NAME);
		}
	}
```

`saveToken` 的 tokenValue 在 token 为 null 时取空字符串；用 `ResponseCookie.from(cookieName, tokenValue)` 设置 secure（显式值优先，否则 `request.isSecure()`）、path（显式 cookiePath 或 `getRequestContext(request)`）、maxAge（有 token 用 cookieMaxAge，无 token 为 0）、httpOnly 与 domain，再交 `cookieCustomizer`；`SameSite` 为空或 Servlet 主版本大于 5 时通过 `response.addCookie(mapToCookie(...))`，否则直接 `addHeader(SET_COOKIE, ...)`。tokenValue 为空时设置 `CSRF_TOKEN_REMOVED_ATTRIBUTE_NAME` 请求属性为 true，否则移除该标记。

### 24. `CookieCsrfTokenRepository.loadToken` 的移除标记与空值检查

原文件 `web/src/main/java/org/springframework/security/web/csrf/CookieCsrfTokenRepository.java` L125-141：
```java
	@Override
	public @Nullable CsrfToken loadToken(HttpServletRequest request) {
		// Return null when token has been removed during the current request
		// which allows loadDeferredToken to re-generate the token
		if (Boolean.TRUE.equals(request.getAttribute(CSRF_TOKEN_REMOVED_ATTRIBUTE_NAME))) {
			return null;
		}
		Cookie cookie = WebUtils.getCookie(request, this.cookieName);
		if (cookie == null) {
			return null;
		}
		String token = cookie.getValue();
		if (!StringUtils.hasLength(token)) {
			return null;
		}
		return new DefaultCsrfToken(this.headerName, this.parameterName, token);
	}
```

请求属性 `CSRF_TOKEN_REMOVED_ATTRIBUTE_NAME` 为 true 时返回 null（允许后续重新生成）；用 `WebUtils.getCookie` 取 cookie，不存在或值为空返回 null；否则返回 `DefaultCsrfToken(headerName, parameterName, token)`。

## 四、CSRF 令牌请求处理器

### 25. `XorCsrfTokenRequestAttributeHandler.handle` 与解析入口

原文件 `web/src/main/java/org/springframework/security/web/csrf/XorCsrfTokenRequestAttributeHandler.java` L58-84：
```java
	@Override
	public void handle(HttpServletRequest request, HttpServletResponse response,
			Supplier<CsrfToken> deferredCsrfToken) {
		Assert.notNull(request, "request cannot be null");
		Assert.notNull(response, "response cannot be null");
		Assert.notNull(deferredCsrfToken, "deferredCsrfToken cannot be null");
		Supplier<CsrfToken> updatedCsrfToken = deferCsrfTokenUpdate(deferredCsrfToken);
		super.handle(request, response, updatedCsrfToken);
	}

	private Supplier<CsrfToken> deferCsrfTokenUpdate(Supplier<CsrfToken> csrfTokenSupplier) {
		return new CachedCsrfTokenSupplier(() -> {
			CsrfToken csrfToken = csrfTokenSupplier.get();
			Assert.state(csrfToken != null, "csrfToken supplier returned null");
			String updatedToken = createXoredCsrfToken(this.secureRandom, csrfToken.getToken());
			return new DefaultCsrfToken(csrfToken.getHeaderName(), csrfToken.getParameterName(), updatedToken);
		});
	}

	@Override
	public @Nullable String resolveCsrfTokenValue(HttpServletRequest request, CsrfToken csrfToken) {
		String actualToken = super.resolveCsrfTokenValue(request, csrfToken);
		if (actualToken == null) {
			return null;
		}
		return getTokenValue(actualToken, csrfToken.getToken());
	}
```

`handle` 断言三个参数非 null，把 Supplier 包进 `deferCsrfTokenUpdate`（`CachedCsrfTokenSupplier`）：首次取令牌时经 `createXoredCsrfToken(secureRandom, token)` 生成掩码后的新 `DefaultCsrfToken`，并断言原 token 非 null。`resolveCsrfTokenValue` 先用父类从请求头或参数取原样值，为 null 返回 null，否则 `getTokenValue(actualToken, csrfToken.getToken())` 还原。

### 26. `getTokenValue` 与 `createXoredCsrfToken` 的掩码格式

原文件 `web/src/main/java/org/springframework/security/web/csrf/XorCsrfTokenRequestAttributeHandler.java` L86-127：
```java
	private static @Nullable String getTokenValue(String actualToken, String token) {
		byte[] actualBytes;
		try {
			actualBytes = Base64.getUrlDecoder().decode(actualToken);
		}
		catch (Exception ex) {
			logger.trace(LogMessage.format("Not returning the CSRF token since it's not Base64-encoded"), ex);
			return null;
		}

		byte[] tokenBytes = Utf8.encode(token);
		int tokenSize = tokenBytes.length;
		if (actualBytes.length != tokenSize * 2) {
			logger.trace(LogMessage.format(
					"Not returning the CSRF token since its Base64-decoded length (%d) is not equal to (%d)",
					actualBytes.length, tokenSize * 2));
			return null;
		}

		// extract token and random bytes
		byte[] xoredCsrf = new byte[tokenSize];
		byte[] randomBytes = new byte[tokenSize];

		System.arraycopy(actualBytes, 0, randomBytes, 0, tokenSize);
		System.arraycopy(actualBytes, tokenSize, xoredCsrf, 0, tokenSize);

		byte[] csrfBytes = xorCsrf(randomBytes, xoredCsrf);
		return Utf8.decode(csrfBytes);
	}

	private static String createXoredCsrfToken(SecureRandom secureRandom, String token) {
		byte[] tokenBytes = Utf8.encode(token);
		byte[] randomBytes = new byte[tokenBytes.length];
		secureRandom.nextBytes(randomBytes);

		byte[] xoredBytes = xorCsrf(randomBytes, tokenBytes);
		byte[] combinedBytes = new byte[tokenBytes.length + randomBytes.length];
		System.arraycopy(randomBytes, 0, combinedBytes, 0, randomBytes.length);
		System.arraycopy(xoredBytes, 0, combinedBytes, randomBytes.length, xoredBytes.length);

		return Base64.getUrlEncoder().encodeToString(combinedBytes);
	}
```

`getTokenValue` 用 Base64 URL 解码，失败 trace `Not returning the CSRF token since it's not Base64-encoded` 返回 null；解码长度必须等于 `tokenSize * 2`，否则 trace 长度不匹配并返回 null；前一半是随机字节、后一半是掩码后的令牌，逐字节 XOR 后 UTF-8 解码。`createXoredCsrfToken` 生成等长随机字节，XOR 后按 random 拼接 xored 的顺序组合，再做 Base64 URL 编码。

### 27. `CsrfTokenRequestAttributeHandler.handle` 暴露两个请求属性

原文件 `web/src/main/java/org/springframework/security/web/csrf/CsrfTokenRequestAttributeHandler.java` L58-73：
```java
	@Override
	public void handle(HttpServletRequest request, HttpServletResponse response,
			Supplier<CsrfToken> deferredCsrfToken) {
		Assert.notNull(request, "request cannot be null");
		Assert.notNull(response, "response cannot be null");
		Assert.notNull(deferredCsrfToken, "deferredCsrfToken cannot be null");

		CsrfToken csrfToken = new SupplierCsrfToken(deferredCsrfToken);
		request.setAttribute(CsrfToken.class.getName(), csrfToken);
		String csrfAttrName = (this.csrfRequestAttributeName != null) ? this.csrfRequestAttributeName
				: csrfToken.getParameterName();
		request.setAttribute(csrfAttrName, csrfToken);

		logger.trace(LogMessage.format("Wrote a CSRF token to the following request attributes: [%s, %s]", csrfAttrName,
				CsrfToken.class.getName()));
	}
```

断言参数非 null 后把延迟 Supplier 包成 `SupplierCsrfToken`，先设 `CsrfToken.class.getName()` 属性，再设 `csrfRequestAttributeName`（为 null 时取 `csrfToken.getParameterName()`，默认 `_csrf`）属性，并 trace `Wrote a CSRF token to the following request attributes: [%s, %s]`。

### 28. `SpaCsrfTokenRequestHandler` 的明文与掩码分流

原文件 `config/src/main/java/org/springframework/security/config/annotation/web/configurers/CsrfConfigurer.java` L395-416：
```java
	private static final class SpaCsrfTokenRequestHandler implements CsrfTokenRequestHandler {

		private final CsrfTokenRequestAttributeHandler plain = new CsrfTokenRequestAttributeHandler();

		private final CsrfTokenRequestAttributeHandler xor = new XorCsrfTokenRequestAttributeHandler();

		SpaCsrfTokenRequestHandler() {
			this.xor.setCsrfRequestAttributeName(null);
		}

		@Override
		public void handle(HttpServletRequest request, HttpServletResponse response, Supplier<CsrfToken> csrfToken) {
			this.xor.handle(request, response, csrfToken);
		}

		@Override
		public String resolveCsrfTokenValue(HttpServletRequest request, CsrfToken csrfToken) {
			String headerValue = request.getHeader(csrfToken.getHeaderName());
			return (StringUtils.hasText(headerValue) ? this.plain : this.xor).resolveCsrfTokenValue(request, csrfToken);
		}

	}
```

`SpaCsrfTokenRequestHandler` 同时持有 plain 与 xor，构造时 `xor.setCsrfRequestAttributeName(null)` 使 xor 使用的属性名回退到参数名；`handle` 一律走 xor 输出掩码令牌；`resolveCsrfTokenValue` 读取 `csrfToken.getHeaderName()` 的请求头，有文本则用 plain 处理器解析，否则用 xor 还原。因此 SPA 从头里提交原样 cookie 令牌、从参数提交时须提交 XOR 掩码值。

## 静态观察与未执行声明

- `SecurityContextConfigurer.requireExplicitSave` 默认 true，默认注册 `SecurityContextHolderFilter`（延迟加载，finally 清理，不保存）；只有显式设为 false 才注册 `@Deprecated` 的 `SecurityContextPersistenceFilter`（退出时保存）。
- 默认共享仓储为 `DelegatingSecurityContextRepository(new RequestAttributeSecurityContextRepository(), new HttpSessionSecurityContextRepository())`，请求属性优先于 HttpSession；stateless 时会话管理仓储改为 `NullSecurityContextRepository`，共享仓储改为 `RequestAttributeSecurityContextRepository`，无 RequestCache 时用 `NullRequestCache`。
- `HttpSessionSecurityContextRepository` 读取用 `getSession(false)`（不创建会话），保存时跳过 `@Transient` 与空/匿名上下文，匿名时若请求前已有非匿名属性会移除会话属性；`SaveContextOnUpdateOrErrorResponseWrapper` 把保存时机绑定到响应提交或更新；属性类型不是 `SecurityContext` 时只打 WARN 并视为无上下文。
- `SessionManagementConfigurer.shouldRequireExplicitAuthenticationStrategy` 在无隐式属性时返回 true，`createSessionManagementFilter` 随即返回 null——默认不注册 `SessionManagementFilter`；需要失效会话跳转、会话认证错误 URL 等属性时才注册。
- CSRF 默认只放行 GET/HEAD/TRACE/OPTIONS（大小写敏感），其余请求要求令牌；默认令牌请求处理器为 `XorCsrfTokenRequestAttributeHandler`，比较使用 `MessageDigest.isEqual`；`spa()` 使用非 HttpOnly 的 `CookieCsrfTokenRepository`，解析时请求头有值走明文、否则走 XOR 掩码。
- 以上结论全部来自固定提交源码的静态阅读；未安装、未编译、未运行 Spring Security，未运行任何会话、CSRF 或过滤器测试，所有行为未执行、未实测。
