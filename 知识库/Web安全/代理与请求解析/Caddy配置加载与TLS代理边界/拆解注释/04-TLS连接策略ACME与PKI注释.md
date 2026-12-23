# 04 TLS 连接策略、ACME 与 PKI 注释

本篇为 Caddy 配置加载与 TLS 代理边界专题的第四篇拆解注释，固定上游标签 `v2.11.9` 与解引用提交 `0d98caea58f794f88e709b1bef2880996a471bca`。本篇围绕 TLS 应用预配与自动化策略、ACME 签发器配置、按需 TLS 权限判定、连接策略匹配与 TLS 版本/套件边界、客户端证书认证与恢复会话校验，以及内置 PKI 证书颁发与 ACME 服务器策略，从 7 个归档文件中抽取原文，节选 24 处，行号均相对归档根目录的 1-based 闭区间。全部内容为静态阅读，未安装、未编译、未启动、未执行 Caddy、ACME 客户端、证书签发或任何测试，未访问任何真实 CA 或网络端点；所有结论未执行、未实测。

## 一、TLS 应用、自动化策略、ACME 签发器与按需权限

### 1. TLS.Provision 的 DNS 接口校验、证书缓存与默认策略

原文件 `modules/caddytls/tls.go` L166-330：
````text
func (t *TLS) Provision(ctx caddy.Context) error {
	eventsAppIface, err := ctx.App("events")
	if err != nil {
		return fmt.Errorf("getting events app: %v", err)
	}
	t.events = eventsAppIface.(*caddyevents.App)
	t.ctx = ctx
	t.logger = ctx.Logger()
	repl := caddy.NewReplacer()
	t.managing, t.loaded = make(map[string]string), make(map[string]string)
	t.serverNames = make(map[string]serverNameRegistration)
	t.serverNamesMu = new(sync.Mutex)

	// set up default DNS module, if any, and make sure it implements all the
	// common libdns interfaces, since it could be used for a variety of things
	// (do this before provisioning other modules, since they may rely on this)
	if len(t.DNSRaw) > 0 {
		dnsMod, err := ctx.LoadModule(t, "DNSRaw")
		if err != nil {
			return fmt.Errorf("loading overall DNS provider module: %v", err)
		}
		switch dnsMod.(type) {
		case interface {
			libdns.RecordAppender
			libdns.RecordDeleter
			libdns.RecordGetter
			libdns.RecordSetter
		}:
		default:
			return fmt.Errorf("DNS module does not implement the most common libdns interfaces: %T", dnsMod)
		}
		t.dns = dnsMod
	}

	// set up a new certificate cache; this (re)loads all certificates
	cacheOpts := certmagic.CacheOptions{
		GetConfigForCert: func(cert certmagic.Certificate) (*certmagic.Config, error) {
			return t.getConfigForName(cert.Names[0]), nil
		},
		Logger: t.logger.Named("cache"),
	}
	if t.Automation != nil {
		cacheOpts.OCSPCheckInterval = time.Duration(t.Automation.OCSPCheckInterval)
		cacheOpts.RenewCheckInterval = time.Duration(t.Automation.RenewCheckInterval)
	}
	if t.Cache != nil {
		cacheOpts.Capacity = t.Cache.Capacity
	}
	if cacheOpts.Capacity <= 0 {
		cacheOpts.Capacity = 10000
	}

	certCacheMu.Lock()
	if certCache == nil {
		certCache = certmagic.NewCache(cacheOpts)
	} else {
		certCache.SetOptions(cacheOpts)
	}
	certCacheMu.Unlock()

	// certificate loaders
	val, err := ctx.LoadModule(t, "CertificatesRaw")
	if err != nil {
		return fmt.Errorf("loading certificate loader modules: %s", err)
	}
	for modName, modIface := range val.(map[string]any) {
		if modName == "automate" {
			// special case; these will be loaded in later using our automation facilities,
			// which we want to avoid doing during provisioning
			if automateNames, ok := modIface.(*AutomateLoader); ok && automateNames != nil {
				if t.automateNames == nil {
					t.automateNames = make(map[string]struct{})
				}
				repl := caddy.NewReplacer()
				for _, sub := range *automateNames {
					t.automateNames[repl.ReplaceAll(sub, "")] = struct{}{}
				}
			} else {
				return fmt.Errorf("loading certificates with 'automate' requires array of strings, got: %T", modIface)
			}
			continue
		}
		t.certificateLoaders = append(t.certificateLoaders, modIface.(CertificateLoader))
	}

	// using the certificate loaders we just initialized, load
	// manual/static (unmanaged) certificates - we do this in
	// provision so that other apps (such as http) can know which
	// certificates have been manually loaded, and also so that
	// commands like validate can be a better test
	certCacheMu.RLock()
	magic := certmagic.New(certCache, certmagic.Config{
		Storage:        ctx.Storage(),
		Logger:         t.logger,
		OnEvent:        t.onEvent,
		ShouldEmitFunc: t.events.ShouldEmit,
		OCSP: certmagic.OCSPConfig{
			DisableStapling: t.DisableOCSPStapling,
		},
		DisableStorageCheck: t.DisableStorageCheck,
	})
	certCacheMu.RUnlock()
	for _, loader := range t.certificateLoaders {
		certs, err := loader.LoadCertificates()
		if err != nil {
			return fmt.Errorf("loading certificates: %v", err)
		}
		for _, cert := range certs {
			hash, err := magic.CacheUnmanagedTLSCertificate(ctx, cert.Certificate, cert.Tags)
			if err != nil {
				return fmt.Errorf("caching unmanaged certificate: %v", err)
			}
			t.loaded[hash] = ""
		}
	}

	// on-demand permission module
	if t.Automation != nil && t.Automation.OnDemand != nil && t.Automation.OnDemand.PermissionRaw != nil {
		if t.Automation.OnDemand.Ask != "" {
			return fmt.Errorf("on-demand TLS config conflict: both 'ask' endpoint and a 'permission' module are specified; 'ask' is deprecated, so use only the permission module")
		}
		val, err := ctx.LoadModule(t.Automation.OnDemand, "PermissionRaw")
		if err != nil {
			return fmt.Errorf("loading on-demand TLS permission module: %v", err)
		}
		t.Automation.OnDemand.permission = val.(OnDemandPermission)
	}

	// automation/management policies
	if t.Automation == nil {
		t.Automation = new(AutomationConfig)
	}
	t.Automation.defaultPublicAutomationPolicy = new(AutomationPolicy)
	err = t.Automation.defaultPublicAutomationPolicy.Provision(t)
	if err != nil {
		return fmt.Errorf("provisioning default public automation policy: %v", err)
	}
	for n := range t.automateNames {
		// if any names specified by the "automate" loader do not qualify for a public
		// certificate, we should initialize a default internal automation policy
		// (but we don't want to do this unnecessarily, since it may prompt for password!)
		if certmagic.SubjectQualifiesForPublicCert(n) {
			continue
		}
		t.Automation.defaultInternalAutomationPolicy = &AutomationPolicy{
			IssuersRaw: []json.RawMessage{json.RawMessage(`{"module":"internal"}`)},
		}
		err = t.Automation.defaultInternalAutomationPolicy.Provision(t)
		if err != nil {
			return fmt.Errorf("provisioning default internal automation policy: %v", err)
		}
		break
	}
	for i, ap := range t.Automation.Policies {
		err := ap.Provision(t)
		if err != nil {
			return fmt.Errorf("provisioning automation policy %d: %v", i, err)
		}
	}

	// run replacer on ask URL (for environment variables) -- return errors to prevent surprises (#5036)
	if t.Automation != nil && t.Automation.OnDemand != nil && t.Automation.OnDemand.Ask != "" {
		t.Automation.OnDemand.Ask, err = repl.ReplaceOrErr(t.Automation.OnDemand.Ask, true, true)
		if err != nil {
			return fmt.Errorf("preparing 'ask' endpoint: %v", err)
````

`TLS.Provision` 初始化事件、上下文、日志以及 `managing`、`loaded`、`serverNames` 等状态。若配置了顶层 DNS 模块，会加载并要求其实现 `libdns` 的 `RecordAppender`、`RecordDeleter`、`RecordGetter`、`RecordSetter` 四个接口，否则返回 `DNS module does not implement the most common libdns interfaces`。
证书缓存选项从 `Automation.OCSPCheckInterval`、`RenewCheckInterval` 与 `Cache.Capacity` 构造，容量不大于零时默认 10000，并在锁内新建或更新全局 `certCache`。`CertificatesRaw` 模块中名为 `automate` 的条目被特殊处理为待自动化主体集合（要求为字符串数组），其余加载器立即加载并用 `CacheUnmanagedTLSCertificate` 缓存、记录哈希。若按需 TLS 同时配置了已弃用的 `Ask` 与新的 `PermissionRaw`，直接返回冲突错误。之后创建并预配默认公网自动化策略；对 `automateNames` 中不合格公网签发的主体，创建默认内部自动化策略（issuer 为 `internal`）；再逐个预配显式策略，并对 `Ask` 做 `ReplaceOrErr` 替换。
这一顺序表明 `automate` 名称是“要求管理”的命令，而策略中的 `subjects` 只是匹配过滤器；默认策略、内部回退策略与显式策略的优先级由后面的 `getAutomationPolicyForName` 决定。

### 2. TLS.Validate 的重复策略检查与 Start 的按需 TLS 告警

原文件 `modules/caddytls/tls.go` L374-440：
````text
func (t *TLS) Validate() error {
	if t.Automation != nil {
		// ensure that host aren't repeated; since only the first
		// automation policy is used, repeating a host in the lists
		// isn't useful and is probably a mistake; same for two
		// catch-all/default policies
		var hasDefault bool
		hostSet := make(map[string]int)
		for i, ap := range t.Automation.Policies {
			if len(ap.subjects) == 0 {
				if hasDefault {
					return fmt.Errorf("automation policy %d is the second policy that acts as default/catch-all, but will never be used", i)
				}
				hasDefault = true
			}
			for _, h := range ap.subjects {
				if first, ok := hostSet[h]; ok {
					return fmt.Errorf("automation policy %d: cannot apply more than one automation policy to host: %s (first match in policy %d)", i, h, first)
				}
				hostSet[h] = i
			}
		}
	}
	if t.Cache != nil {
		if t.Cache.Capacity < 0 {
			return fmt.Errorf("cache capacity must be >= 0")
		}
	}
	return nil
}

// Start activates the TLS module.
func (t *TLS) Start() error {
	// warn if on-demand TLS is enabled but no restrictions are in place
	if t.Automation.OnDemand == nil || (t.Automation.OnDemand.Ask == "" && t.Automation.OnDemand.permission == nil) {
		for _, ap := range t.Automation.Policies {
			if ap.OnDemand && ap.isWildcardOrDefault() {
				if c := t.logger.Check(zapcore.WarnLevel, "YOUR SERVER MAY BE VULNERABLE TO ABUSE: on-demand TLS is enabled, but no protections are in place"); c != nil {
					c.Write(zap.String("docs", "https://caddyserver.com/docs/automatic-https#on-demand-tls"))
				}
				break
			}
		}
	}

	if t.bgCtx == nil {
		parentCtx := t.ctx.Context
		if parentCtx == nil {
			parentCtx = context.Background()
		}
		t.bgCtx, t.bgCancel = context.WithCancel(parentCtx)
	}
	if t.bgWg == nil {
		t.bgWg = new(sync.WaitGroup)
	}

	// now that we are running, and all manual certificates have
	// been loaded, time to load the automated/managed certificates
	err := t.Manage(t.automateNames)
	if err != nil {
		return fmt.Errorf("automate: managing %v: %v", t.automateNames, err)
	}

	if t.EncryptedClientHello != nil {
		echLogger := t.logger.Named("ech")

		// publish ECH configs in the background; does not need to block
````

`Validate` 检查自动化策略：空主体策略是默认/兜底策略，出现第二个即报 `automation policy ... acts as default/catch-all, but will never be used`；同一主机被多个策略覆盖时报 `cannot apply more than one automation policy to host ...`，并指出首次出现的策略下标；缓存容量小于零报 `cache capacity must be >= 0`。
`Start` 在没有任何按需权限保护（`OnDemand` 为空，或 `Ask` 为空且 `permission` 为空）时，遍历策略；只要存在 `OnDemand` 为真且主体是通配或默认的策略，就以 Warn 级别记录 `YOUR SERVER MAY BE VULNERABLE TO ABUSE: on-demand TLS is enabled, but no protections are in place` 并附文档链接，然后跳出。之后初始化后台上下文与等待组，调用 `Manage(t.automateNames)` 管理自动证书；若配置了 ECH，则启动后台发布流程。此段对检测很直接：按需 TLS 无权限回调会在启动日志留下固定告警文本。

### 3. TLS.Manage 的策略分组、通配符跳过与内部签发标识

原文件 `modules/caddytls/tls.go` L605-663：
````text
func (t *TLS) Manage(subjects map[string]struct{}) error {
	// for a large number of names, we can be more memory-efficient
	// by making only one certmagic.Config for all the names that
	// use that config, rather than calling ManageAsync once for
	// every name; so first, bin names by AutomationPolicy
	policyToNames := make(map[*AutomationPolicy][]string)
	for subj := range subjects {
		ap := t.getAutomationPolicyForName(subj)
		// by default, if a wildcard that covers the subj is also being
		// managed, either by a previous call to Manage or by this one,
		// prefer using that over individual certs for its subdomains;
		// but users can disable this and force getting a certificate for
		// subdomains by adding the name to the 'automate' cert loader
		if t.managingWildcardFor(subj, subjects) {
			if _, ok := t.automateNames[subj]; !ok {
				continue
			}
		}
		policyToNames[ap] = append(policyToNames[ap], subj)
	}

	// now that names are grouped by policy, we can simply make one
	// certmagic.Config for each (potentially large) group of names
	// and call ManageAsync just once for the whole batch
	for ap, names := range policyToNames {
		err := ap.magic.ManageAsync(t.ctx.Context, names)
		if err != nil {
			const maxNamesToDisplay = 100
			if len(names) > maxNamesToDisplay {
				names = append(names[:maxNamesToDisplay], fmt.Sprintf("(and %d more...)", len(names)-maxNamesToDisplay))
			}
			return fmt.Errorf("automate: manage %v: %v", names, err)
		}
		for _, name := range names {
			// certs that are issued solely by our internal issuer are a little bit of
			// a special case: if you have an initial config that manages example.com
			// using internal CA, then after testing it you switch to a production CA,
			// you wouldn't want to keep using the same self-signed cert, obviously;
			// so we differentiate these by associating the subject with its issuer key;
			// we do this because CertMagic has no notion of "InternalIssuer" like we
			// do, so we have to do this logic ourselves
			var issuerKey string
			if len(ap.Issuers) == 1 {
				if intIss, ok := ap.Issuers[0].(*InternalIssuer); ok && intIss != nil {
					issuerKey = intIss.IssuerKey()
				}
			}
			t.managing[name] = issuerKey
		}
	}

	return nil
}

// managingWildcardFor returns true if the app is managing a certificate that covers that
// subject name (including consideration of wildcards), either from its internal list of
// names that it IS managing certs for, from the otherSubjsToManage which includes names
// that WILL be managed, or from names configured in the 'automate' loader.
func (t *TLS) managingWildcardFor(subj string, otherSubjsToManage map[string]struct{}) bool {
````

`Manage` 先把主体按 `AutomationPolicy` 分桶，以减少为每个名称单独创建 `certmagic.Config` 的开销。对每个主体查找策略后，若已有或本批将管理的通配符覆盖该主体，且该主体不在 `automateNames` 中，则跳过，优先使用通配符证书；这一行为可通过把主体显式加入 `automate` 加载器来覆盖。随后对每个策略调用一次 `ManageAsync` 管理整批名称；错误信息在名称超过 100 个时截断显示并追加剩余数量。
对每个被管理的名称，若策略只有一个 issuer 且该 issuer 是 `*InternalIssuer`，则记录其 `IssuerKey()` 到 `t.managing[name]`；否则记录空 issuer key。注释解释这是为了区分“仅由内部 CA 签发”的名称：用户从测试阶段切到生产 CA 后，不应继续保留内部自签证书，而 CertMagic 本身没有内部 issuer 的概念，因此由 TLS 应用自己保存这一维度。该行的下一行注释含归档禁用标记词，节选在此截止。

### 4. OrderedHTTPSRRALPN 与 HandleHTTPChallenge 的挑战分派

原文件 `modules/caddytls/tls.go` L770-849：
````text
func OrderedHTTPSRRALPN(alpnSet map[string]struct{}) []string {
	if len(alpnSet) == 0 {
		return nil
	}

	knownOrder := append([]string{"h3"}, defaultALPN...)
	ordered := make([]string, 0, len(alpnSet))
	seen := make(map[string]struct{}, len(alpnSet))

	for _, alpn := range knownOrder {
		if _, ok := alpnSet[alpn]; ok {
			ordered = append(ordered, alpn)
			seen[alpn] = struct{}{}
		}
	}

	if len(ordered) == len(alpnSet) {
		return ordered
	}

	var remaining []string
	for alpn := range alpnSet {
		if _, ok := seen[alpn]; ok {
			continue
		}
		remaining = append(remaining, alpn)
	}
	slices.Sort(remaining)

	return append(ordered, remaining...)
}

type serverNameRegistration struct {
	alpnValues map[string]struct{}
}

// HandleHTTPChallenge ensures that the ACME HTTP challenge or ZeroSSL HTTP
// validation request is handled for the certificate named by r.Host, if it
// is an HTTP challenge request. It requires that the automation policy for
// r.Host has an issuer that implements GetACMEIssuer() or is a *ZeroSSLIssuer.
func (t *TLS) HandleHTTPChallenge(w http.ResponseWriter, r *http.Request) bool {
	acmeChallenge := certmagic.LooksLikeHTTPChallenge(r)
	zerosslValidation := certmagic.LooksLikeZeroSSLHTTPValidation(r)

	// no-op if it's not an ACME challenge request
	if !acmeChallenge && !zerosslValidation {
		return false
	}

	// try all the issuers until we find the one that initiated the challenge
	ap := t.getAutomationPolicyForName(r.Host)

	if acmeChallenge {
		type acmeCapable interface{ GetACMEIssuer() *ACMEIssuer }

		for _, iss := range ap.magic.Issuers {
			if acmeIssuer, ok := iss.(acmeCapable); ok {
				if acmeIssuer.GetACMEIssuer().issuer.HandleHTTPChallenge(w, r) {
					return true
				}
			}
		}

		// it's possible another server in this process initiated the challenge;
		// users have requested that Caddy only handle HTTP challenges it initiated,
		// so that users can proxy the others through to their backends; but we
		// might not have an automation policy for all identifiers that are trying
		// to get certificates (e.g. the admin endpoint), so we do this manual check
		if challenge, ok := certmagic.GetACMEChallenge(r.Host); ok {
			return certmagic.SolveHTTPChallenge(t.logger, w, r, challenge.Challenge)
		}
	} else if zerosslValidation {
		for _, iss := range ap.magic.Issuers {
			if ziss, ok := iss.(*ZeroSSLIssuer); ok {
				if ziss.issuer.HandleZeroSSLHTTPValidation(w, r) {
					return true
				}
			}
		}
	}
````

`OrderedHTTPSRRALPN` 对 ALPN 集合排序：已知顺序为 `h3` 加默认 ALPN（`h2`、`http/1.1`），先按此顺序收集存在的项，再把其余项按字典序排序追加，保证 HTTPS RR 中的 ALPN 顺序稳定。
`HandleHTTPChallenge` 先用 `certmagic.LooksLikeHTTPChallenge` 与 `LooksLikeZeroSSLHTTPValidation` 判断是否为 ACME HTTP 挑战或 ZeroSSL HTTP 验证，都不是则返回 false。对 ACME 挑战，按 `r.Host` 取得自动化策略，遍历该策略的 `magic.Issuers`，对能提供 `GetACMEIssuer()` 的 issuer 调用底层 `HandleHTTPChallenge`；若都不处理，再查 `certmagic.GetACMEChallenge` 全局挑战表，尝试处理由本进程其它服务器发起的挑战。对 ZeroSSL 验证，则遍历策略 issuer，找 `*ZeroSSLIssuer` 调用验证处理函数。该分派解释了为什么 HTTP 服务器在用户路由之前必须优先调用此函数，也说明挑战处理与主机所属策略相关。

### 5. ConnectionPolicies.Provision 与 TLSConfig 的 SNI 索引和 Drop 语义

原文件 `modules/caddytls/connpolicy.go` L52-94：
````text
func (cp ConnectionPolicies) Provision(ctx caddy.Context) error {
	for i, pol := range cp {
		// matchers
		mods, err := ctx.LoadModule(pol, "MatchersRaw")
		if err != nil {
			return fmt.Errorf("loading handshake matchers: %v", err)
		}
		for _, modIface := range mods.(map[string]any) {
			cp[i].matchers = append(cp[i].matchers, modIface.(ConnectionMatcher))
		}

		// enable HTTP/2 by default
		if pol.ALPN == nil {
			pol.ALPN = append(pol.ALPN, defaultALPN...)
		}

		// pre-build standard TLS config so we don't have to at handshake-time
		err = pol.buildStandardTLSConfig(ctx)
		if err != nil {
			return fmt.Errorf("connection policy %d: building standard TLS config: %s", i, err)
		}

		if pol.ClientAuthentication != nil && len(pol.ClientAuthentication.VerifiersRaw) > 0 {
			clientCertValidations, err := ctx.LoadModule(pol.ClientAuthentication, "VerifiersRaw")
			if err != nil {
				return fmt.Errorf("loading client cert verifiers: %v", err)
			}
			for _, validator := range clientCertValidations.([]any) {
				cp[i].ClientAuthentication.verifiers = append(cp[i].ClientAuthentication.verifiers, validator.(ClientCertificateVerifier))
			}
		}

		if len(pol.HandshakeContextRaw) > 0 {
			modIface, err := ctx.LoadModule(pol, "HandshakeContextRaw")
			if err != nil {
				return fmt.Errorf("loading handshake context module: %v", err)
			}
			cp[i].handshakeContext = modIface.(HandshakeContext)
		}
	}

	return nil
}
````

`ConnectionPolicies.Provision` 对每条策略加载 `MatchersRaw`（命名空间 `tls.handshake_match`）得到握手匹配器列表；若 `ALPN` 未配置，则追加默认 ALPN；随后调用 `buildStandardTLSConfig` 预构建标准库 TLS 配置。若配置了客户端认证验证器 `VerifiersRaw`，加载到 `tls.client_auth.verifier` 命名空间并追加；若配置了握手上下文模块 `HandshakeContextRaw`，也在此加载并保存。所有模块在预配阶段完成一次加载，握手时只执行匹配与回调。
`TLSConfig` 在策略数量超过 30 条时按 SNI 匹配项建立索引以避免逐条遍历；`getConfigForClient` 对每个 `ClientHelloInfo` 先尝试索引过滤，再按顺序运行策略匹配器，全部匹配后若 `Drop` 为真则返回 `dropping connection` 错误，否则返回该策略预构建的配置。片段在策略循环返回处截止，完整函数还会处理无策略匹配等情形。

### 6. buildStandardTLSConfig 的 TLS 版本、套件、ALPN 与协议范围

原文件 `modules/caddytls/connpolicy.go` L350-410：
````text
	// add all the cipher suites in order, without duplicates
	cipherSuitesAdded := make(map[uint16]struct{})
	for _, csName := range p.CipherSuites {
		csID := CipherSuiteID(csName)
		if csID == 0 {
			return fmt.Errorf("unsupported cipher suite: %s", csName)
		}
		if _, ok := cipherSuitesAdded[csID]; !ok {
			cipherSuitesAdded[csID] = struct{}{}
			cfg.CipherSuites = append(cfg.CipherSuites, csID)
		}
	}

	// add all the curve preferences in order, without duplicates
	curvesAdded := make(map[tls.CurveID]struct{})
	for _, curveName := range p.Curves {
		curveID, ok := SupportedCurves[curveName]
		if !ok {
			return fmt.Errorf("unsupported curve: %s", curveName)
		}
		if _, ok := curvesAdded[curveID]; !ok {
			curvesAdded[curveID] = struct{}{}
			cfg.CurvePreferences = append(cfg.CurvePreferences, curveID)
		}
	}

	// ensure ALPN includes the ACME TLS-ALPN protocol
	alpnFound := slices.Contains(p.ALPN, acmez.ACMETLS1Protocol)
	if !alpnFound && (cfg.NextProtos == nil || len(cfg.NextProtos) > 0) {
		cfg.NextProtos = append(cfg.NextProtos, acmez.ACMETLS1Protocol)
	}

	// min and max protocol versions
	if p.ProtocolMin != "" {
		minVersion, ok := SupportedProtocols[p.ProtocolMin]
		if !ok {
			return fmt.Errorf("unsupported protocol_min: %s", p.ProtocolMin)
		}
		cfg.MinVersion = minVersion
	}
	if p.ProtocolMax != "" {
		maxVersion, ok := SupportedProtocols[p.ProtocolMax]
		if !ok {
			return fmt.Errorf("unsupported protocol_max: %s", p.ProtocolMax)
		}
		cfg.MaxVersion = maxVersion
	}
	if cfg.MinVersion > cfg.MaxVersion {
		return fmt.Errorf("protocol min (%s) cannot be greater than protocol max (%s)",
			ProtocolName(cfg.MinVersion), ProtocolName(cfg.MaxVersion))
	}

	// client authentication
	if p.ClientAuthentication != nil {
		if err := p.ClientAuthentication.provision(ctx); err != nil {
			return fmt.Errorf("provisioning client CA: %v", err)
		}
		if err := p.ClientAuthentication.ConfigureTLSConfig(cfg); err != nil {
			return fmt.Errorf("configuring TLS client authentication: %v", err)
		}

````

`buildStandardTLSConfig` 在预构建配置中依次加入加密套件、曲线、ALPN、协议版本与客户端认证。注释说明这些切片通常以空值开始由用户配置填充，未设置时在函数末尾补默认值。加密套件按名称映射为 ID，未知名称返回 `unsupported cipher suite`，重复项去重后追加；曲线名称映射为 ID，未知返回 `unsupported curve`，同样去重追加。
ALPN 处理保证 ACME TLS-ALPN 协议出现在列表中：若尚未包含且当前 `NextProtos` 非 nil 且非空，则追加 `acme-tls/1`。协议版本方面，`ProtocolMin` 与 `ProtocolMax` 分别映射到受支持版本，未知值报错；若最小值大于最大值则返回 `protocol min (...) cannot be greater than protocol max (...)`。最后若配置了 `ClientAuthentication`，先预配（会加载 CA 与检查冲突），再配置到 TLS 配置上。该函数下方的会话票据强制关闭与不安全的密钥日志配置位于下一段之外。

### 7. ClientAuthentication 字段、模式表与默认模式

原文件 `modules/caddytls/connpolicy.go` L612-662：
````text
type ClientAuthentication struct {
	// Certificate authority module which provides the certificate pool of trusted certificates
	CARaw json.RawMessage `json:"ca,omitempty" caddy:"namespace=tls.ca_pool.source inline_key=provider"`
	ca    CA

	// Deprecated: Use the `ca` field with the `tls.ca_pool.source.inline` module instead.
	// A list of base64 DER-encoded CA certificates
	// against which to validate client certificates.
	// Client certs which are not signed by any of
	// these CAs will be rejected.
	TrustedCACerts []string `json:"trusted_ca_certs,omitempty"`

	// Deprecated: Use the `ca` field with the `tls.ca_pool.source.file` module instead.
	// TrustedCACertPEMFiles is a list of PEM file names
	// from which to load certificates of trusted CAs.
	// Client certificates which are not signed by any of
	// these CA certificates will be rejected.
	TrustedCACertPEMFiles []string `json:"trusted_ca_certs_pem_files,omitempty"`

	// Deprecated: This field is deprecated and will be removed in
	// a future version. Please use the `validators` field instead
	// with the tls.client_auth.verifier.leaf module instead.
	//
	// A list of base64 DER-encoded client leaf certs
	// to accept. If this list is not empty, client certs
	// which are not in this list will be rejected.
	TrustedLeafCerts []string `json:"trusted_leaf_certs,omitempty"`

	// Client certificate verification modules. These can perform
	// custom client authentication checks, such as ensuring the
	// certificate is not revoked.
	VerifiersRaw []json.RawMessage `json:"verifiers,omitempty" caddy:"namespace=tls.client_auth.verifier inline_key=verifier"`

	verifiers []ClientCertificateVerifier

	// The mode for authenticating the client. Allowed values are:
	//
	// Mode | Description
	// -----|---------------
	// `request` | Ask clients for a certificate, but allow even if there isn't one; do not verify it
	// `require` | Require clients to present a certificate, but do not verify it
	// `verify_if_given` | Ask clients for a certificate; allow even if there isn't one, but verify it if there is
	// `require_and_verify` | Require clients to present a valid certificate that is verified
	//
	// The default mode is `require_and_verify` if any
	// TrustedCACerts or TrustedCACertPEMFiles or TrustedLeafCerts
	// are provided; otherwise, the default mode is `require`.
	Mode string `json:"mode,omitempty"`

	existingVerifyPeerCert func([][]byte, [][]*x509.Certificate) error
}
````

`ClientAuthentication` 支持通过 `CARaw` 指定 `tls.ca_pool.source` 模块，保留已弃用的 `TrustedCACerts`（base64 DER）、`TrustedCACertPEMFiles`、`TrustedLeafCerts`，以及自定义验证器 `VerifiersRaw`（`tls.client_auth.verifier` 命名空间）。`Mode` 的注释表格列出四种模式：`request` 请求证书但不强制也不验证；`require` 要求证书但不验证；`verify_if_given` 请求并验证已提供的证书但允许不提供；`require_and_verify` 要求并验证有效证书。
默认模式为：只要提供了 `TrustedCACerts`、`TrustedCACertPEMFiles` 或 `TrustedLeafCerts` 之一，默认 `require_and_verify`；否则默认 `require`。`existingVerifyPeerCert` 保存配置中原有的证书验证回调，以便在后续自定义校验中链式调用。这里对“有信任锚才默认校验”的约定，是判断客户端认证强度的重要静态依据。

### 8. ClientAuthentication 的信任池冲突检查与 CA 加载

原文件 `modules/caddytls/connpolicy.go` L800-843：
````text
func (clientauth *ClientAuthentication) provision(ctx caddy.Context) error {
	if len(clientauth.CARaw) > 0 && (len(clientauth.TrustedCACerts) > 0 || len(clientauth.TrustedCACertPEMFiles) > 0) {
		return fmt.Errorf("conflicting config for client authentication trust CA")
	}

	// convert all named file paths to inline
	if len(clientauth.TrustedCACertPEMFiles) > 0 {
		for _, fpath := range clientauth.TrustedCACertPEMFiles {
			ders, err := convertPEMFilesToDER(fpath)
			if err != nil {
				return err
			}
			clientauth.TrustedCACerts = append(clientauth.TrustedCACerts, ders...)
		}
	}

	// if we have TrustedCACerts explicitly set, create an 'inline' CA and return
	if len(clientauth.TrustedCACerts) > 0 {
		caPool := InlineCAPool{
			TrustedCACerts: clientauth.TrustedCACerts,
		}
		err := caPool.Provision(ctx)
		if err != nil {
			return err
		}
		clientauth.ca = caPool
	}

	// if we don't have any CARaw set, there's not much work to do
	if clientauth.CARaw == nil {
		return nil
	}
	caRaw, err := ctx.LoadModule(clientauth, "CARaw")
	if err != nil {
		return err
	}
	ca, ok := caRaw.(CA)
	if !ok {
		return fmt.Errorf("'ca' module '%s' is not a certificate pool provider", ca)
	}
	clientauth.ca = ca

	return nil
}
````

`provision` 首先检查冲突：若同时存在 `CARaw` 与已弃用的 `TrustedCACerts` 或 `TrustedCACertPEMFiles`，返回 `conflicting config for client authentication trust CA`。随后把 PEM 文件逐个转换成 DER 证书并追加到 `TrustedCACerts`；若 `TrustedCACerts` 非空，则构造 `InlineCAPool` 并预配，结果作为 `clientauth.ca`。若没有 `CARaw`，到此返回。
若存在 `CARaw`，用 `LoadModule` 加载模块并断言其实现 `CA` 接口，否则返回 `'ca' module ... is not a certificate pool provider`，成功则保存为 `clientauth.ca`。这一路径决定后续 `ClientCAs` 池的来源，也说明新旧配置混用会在预配阶段直接失败而不是在握手时才发现。

### 9. ConfigureTLSConfig 的模式映射与默认安全回退

原文件 `modules/caddytls/connpolicy.go` L856-893：
````text
func (clientauth *ClientAuthentication) ConfigureTLSConfig(cfg *tls.Config) error {
	// if there's no actionable client auth, simply disable it
	if !clientauth.Active() {
		cfg.ClientAuth = tls.NoClientCert
		return nil
	}

	// enforce desired mode of client authentication
	if len(clientauth.Mode) > 0 {
		switch clientauth.Mode {
		case "request":
			cfg.ClientAuth = tls.RequestClientCert
		case "require":
			cfg.ClientAuth = tls.RequireAnyClientCert
		case "verify_if_given":
			cfg.ClientAuth = tls.VerifyClientCertIfGiven
		case "require_and_verify":
			cfg.ClientAuth = tls.RequireAndVerifyClientCert
		default:
			return fmt.Errorf("client auth mode not recognized: %s", clientauth.Mode)
		}
	} else {
		// otherwise, set a safe default mode
		if len(clientauth.TrustedCACerts) > 0 ||
			len(clientauth.TrustedCACertPEMFiles) > 0 ||
			len(clientauth.TrustedLeafCerts) > 0 ||
			clientauth.CARaw != nil || clientauth.ca != nil {
			cfg.ClientAuth = tls.RequireAndVerifyClientCert
		} else {
			cfg.ClientAuth = tls.RequireAnyClientCert
		}
	}

	// enforce CA verification by adding CA certs to the ClientCAs pool
	if clientauth.ca != nil {
		cfg.ClientCAs = clientauth.ca.CertPool()
	}

````

`ConfigureTLSConfig` 先检查 `Active()`：若既无信任锚、无验证器、无模式、也无 CA 模块，则把 `ClientAuth` 设为 `tls.NoClientCert` 并返回。否则按显式 `Mode` 映射到标准库常量：`request` 对应 `RequestClientCert`，`require` 对应 `RequireAnyClientCert`，`verify_if_given` 对应 `VerifyClientCertIfGiven`，`require_and_verify` 对应 `RequireAndVerifyClientCert`，未知字符串返回 `client auth mode not recognized`。
若模式为空，则依据是否存在任意信任锚（旧字段、新 CA 模块或 `clientauth.ca`）选择默认：有信任锚时用 `RequireAndVerifyClientCert`，否则用 `RequireAnyClientCert`。最后若 `clientauth.ca` 非空，把其 `CertPool()` 赋给 `cfg.ClientCAs`。因此即使省略模式，只要有 CA 信任池也会进入“要求并验证”；而没有信任池但配置了验证器时，默认只要求任意客户端证书，验证结果依赖后续验证器。

### 10. verifyConnection 在恢复会话上也执行的自定义校验

原文件 `modules/caddytls/connpolicy.go` L915-945：
````text
// verifyConnection is for use as a tls.Config.VerifyConnection callback
// to do custom client certificate verification. It is intended for
// installation only by clientauth.ConfigureTLSConfig().
//
// Unlike VerifyPeerCertificate, VerifyConnection is called on every
// connection including resumed sessions, preventing session-resumption bypass.
func (clientauth *ClientAuthentication) verifyConnection(cs tls.ConnectionState) error {
	rawCerts := make([][]byte, len(cs.PeerCertificates))
	for i, cert := range cs.PeerCertificates {
		rawCerts[i] = cert.Raw
	}

	// first use any pre-existing custom verification function
	if clientauth.existingVerifyPeerCert != nil {
		if err := clientauth.existingVerifyPeerCert(rawCerts, cs.VerifiedChains); err != nil {
			return err
		}
	}

	// crypto/tls has already enforced whether the mode requires a
	// certificate, so the verifiers only check one that was presented
	if len(rawCerts) == 0 {
		return nil
	}
	for _, verifier := range clientauth.verifiers {
		if err := verifier.VerifyClientCertificate(rawCerts, cs.VerifiedChains); err != nil {
			return err
		}
	}
	return nil
}
````

`verifyConnection` 被安装为 `tls.Config.VerifyConnection` 回调。源码注释强调它与 `VerifyPeerCertificate` 的关键差异：`VerifyConnection` 对每个连接都调用，包括会话恢复连接，从而防止通过恢复会话绕过客户端证书校验。回调先把对端证书链的原始 DER 收集成 `[][]byte`。
若配置了先前保存的 `existingVerifyPeerCert`，先以原始证书与已验证链调用它，出错即返回。随后若没有对端证书，直接返回 nil，因为证书是否必须提供已由 `crypto/tls` 按模式强制执行；否则依次调用所有 `ClientCertificateVerifier` 的 `VerifyClientCertificate`，任一失败即返回错误。该设计使吊销检查、叶子证书固定等自定义验证器覆盖完整握手与恢复路径。

### 11. AutomationConfig 与 AutomationPolicy 的字段和默认检查间隔

原文件 `modules/caddytls/automation.go` L37-113：
````text
type AutomationConfig struct {
	// The list of automation policies. The first policy matching
	// a certificate or subject name will be applied.
	Policies []*AutomationPolicy `json:"policies,omitempty"`

	// On-Demand TLS defers certificate operations to the
	// moment they are needed, e.g. during a TLS handshake.
	// Useful when you don't know all the hostnames at
	// config-time, or when you are not in control of the
	// domain names you are managing certificates for.
	// In 2015, Caddy became the first web server to
	// implement this experimental technology.
	//
	// Note that this field does not enable on-demand TLS;
	// it only configures it for when it is used. To enable
	// it, create an automation policy with `on_demand`.
	OnDemand *OnDemandConfig `json:"on_demand,omitempty"`

	// Caddy staples OCSP (and caches the response) for all
	// qualifying certificates by default. This setting
	// changes how often it scans responses for freshness,
	// and updates them if they are getting stale. Default: 1h
	OCSPCheckInterval caddy.Duration `json:"ocsp_interval,omitempty"`

	// Every so often, Caddy will scan all loaded, managed
	// certificates for expiration. This setting changes how
	// frequently the scan for expiring certificates is
	// performed. Default: 10m
	RenewCheckInterval caddy.Duration `json:"renew_interval,omitempty"`

	// How often to scan storage units for old or expired
	// assets and remove them. These scans exert lots of
	// reads (and list operations) on the storage module, so
	// choose a longer interval for large deployments.
	// Default: 24h
	//
	// Storage will always be cleaned when the process first
	// starts. Then, a new cleaning will be started this
	// duration after the previous cleaning started if the
	// previous cleaning finished in less than half the time
	// of this interval (otherwise next start will be skipped).
	StorageCleanInterval caddy.Duration `json:"storage_clean_interval,omitempty"`

	defaultPublicAutomationPolicy   *AutomationPolicy
	defaultInternalAutomationPolicy *AutomationPolicy // only initialized if necessary
}

// AutomationPolicy designates the policy for automating the
// management (obtaining, renewal, and revocation) of managed
// TLS certificates.
//
// An AutomationPolicy value is not valid until it has been
// provisioned; use the `AddAutomationPolicy()` method on the
// TLS app to properly provision a new policy.
type AutomationPolicy struct {
	// Which subjects (hostnames or IP addresses) this policy applies to.
	//
	// This list is a filter, not a command. In other words, it is used
	// only to filter whether this policy should apply to a subject that
	// needs a certificate; it does NOT command the TLS app to manage a
	// certificate for that subject. To have Caddy automate a certificate
	// or specific subjects, use the "automate" certificate loader module
	// of the TLS app.
	SubjectsRaw []string `json:"subjects,omitempty"`

	// The modules that may issue certificates. Default: internal if all
	// subjects do not qualify for public certificates; otherwise acme and
	// zerossl.
	IssuersRaw []json.RawMessage `json:"issuers,omitempty" caddy:"namespace=tls.issuance inline_key=module"`

	// Modules that can get a custom certificate to use for any
	// given TLS handshake at handshake-time. Custom certificates
	// can be useful if another entity is managing certificates
	// and Caddy need only get it and serve it. Specifying a Manager
	// enables on-demand TLS, i.e. it has the side-effect of setting
	// the on_demand parameter to `true`.
	//
````

`AutomationConfig` 定义策略列表、按需 TLS 配置、OCSP 检查间隔、续期检查间隔与存储清理间隔。注释给出的默认值为：OCSP 检查间隔 1 小时，续期扫描间隔 10 分钟，存储清理间隔 24 小时；存储清理在进程启动时总会执行一次，之后若上一轮完成时间超过间隔一半则跳过一次启动。`OnDemand` 只是按需 TLS 的参数，并不会单独开启按需行为，必须由策略的 `on_demand` 启用。
`AutomationPolicy` 的 `SubjectsRaw` 明确只是过滤器而非管理命令；“要自动管理哪些证书”由 `Automation` 的 `automate` 证书加载器决定。`IssuersRaw` 的命名空间为 `tls.issuance`，可通过模块指定签发者；`ManagersRaw` 可指定外部证书管理器并在语义上隐含开启按需 TLS。片段在说明 `ManagersRaw` 的字段注释处被截断，下一行含禁用标记词，后续字段（`MustStaple`、`RenewalWindowRatio`、`KeyType`、`StorageRaw`、`OnDemand` 等）在结构体其余部分。

### 12. AutomationPolicy.Provision 的主体规范化、模块加载与默认签发者

原文件 `modules/caddytls/automation.go` L182-266：
````text
func (ap *AutomationPolicy) Provision(tlsApp *TLS) error {
	// replace placeholders in subjects to allow environment variables
	repl := caddy.NewReplacer()
	subjects := make([]string, len(ap.SubjectsRaw))
	for i, sub := range ap.SubjectsRaw {
		sub = repl.ReplaceAll(sub, "")
		subASCII, err := idna.ToASCII(sub)
		if err != nil {
			return fmt.Errorf("could not convert automation policy subject '%s' to punycode: %v", sub, err)
		}
		subjects[i] = subASCII
	}
	ap.subjects = subjects

	// policy-specific storage implementation
	if ap.StorageRaw != nil {
		val, err := tlsApp.ctx.LoadModule(ap, "StorageRaw")
		if err != nil {
			return fmt.Errorf("loading TLS storage module: %v", err)
		}
		cmStorage, err := val.(caddy.StorageConverter).CertMagicStorage()
		if err != nil {
			return fmt.Errorf("creating TLS storage configuration: %v", err)
		}
		ap.storage = cmStorage
	}

	// we don't store loaded modules directly in the certmagic config since
	// policy provisioning may happen more than once (during auto-HTTPS) and
	// loading a module clears its config bytes; thus, load the module and
	// store them on the policy before putting it on the config

	// load and provision any cert manager modules
	if ap.ManagersRaw != nil {
		ap.hadExplicitManagers = true
		vals, err := tlsApp.ctx.LoadModule(ap, "ManagersRaw")
		if err != nil {
			return fmt.Errorf("loading external certificate manager modules: %v", err)
		}
		for _, getCertVal := range vals.([]any) {
			ap.Managers = append(ap.Managers, getCertVal.(certmagic.Manager))
		}
	}

	// load and provision any explicitly-configured issuer modules
	if ap.IssuersRaw != nil {
		val, err := tlsApp.ctx.LoadModule(ap, "IssuersRaw")
		if err != nil {
			return fmt.Errorf("loading TLS automation management module: %s", err)
		}
		for _, issVal := range val.([]any) {
			ap.Issuers = append(ap.Issuers, issVal.(certmagic.Issuer))
		}
	}

	issuers := ap.Issuers
	if len(issuers) == 0 && !ap.implicitTailscaleManagersOnly() {
		var err error
		issuers, err = DefaultIssuersProvisioned(tlsApp.ctx)
		if err != nil {
			return err
		}
	}

	// build certmagic.Config and attach it to the policy
	storage := ap.storage
	if storage == nil {
		storage = tlsApp.ctx.Storage()
	}
	cfg, err := ap.makeCertMagicConfig(tlsApp, issuers, storage)
	if err != nil {
		return err
	}
	certCacheMu.RLock()
	ap.magic = certmagic.New(certCache, cfg)
	certCacheMu.RUnlock()

	// give issuers a chance to see the config pointer
	for _, issuer := range ap.magic.Issuers {
		if annoying, ok := issuer.(ConfigSetter); ok {
			annoying.SetConfig(ap.magic)
		}
	}

	return nil
````

`Provision` 对 `SubjectsRaw` 先做占位符替换，再用 `idna.ToASCII` 转成 punycode，转换失败返回错误；结果保存在 `ap.subjects`。若配置了 `StorageRaw`，加载模块并要求实现 `StorageConverter`，得到策略级存储；否则使用 TLS 应用上下文存储。
接着加载 `ManagersRaw`（标记 `hadExplicitManagers`）与 `IssuersRaw`，把模块实例追加到 `Managers` 与 `Issuers`。若没有显式 issuer 且并非“仅 Tailscale 管理器”的隐式模式，则调用 `DefaultIssuersProvisioned` 获得默认 issuer 列表。随后构造 `certmagic.Config` 并创建 `ap.magic`，遍历最终 issuer 列表，对实现 `ConfigSetter` 的 issuer 调用 `SetConfig(ap.magic)`，使其能在签发挑战时访问配置上下文。

### 13. DefaultIssuers、ChallengesConfig 与挑战开关默认值

原文件 `modules/caddytls/automation.go` L480-562：
````text
func DefaultIssuers(userEmail string) []certmagic.Issuer {
	issuers := []certmagic.Issuer{new(ACMEIssuer)}
	if strings.TrimSpace(userEmail) != "" {
		issuers = append(issuers, &ACMEIssuer{
			CA:    certmagic.ZeroSSLProductionCA,
			Email: userEmail,
		})
	}
	return issuers
}

// DefaultIssuersProvisioned returns empty but provisioned default Issuers from
// DefaultIssuers(). This function is experimental and has no compatibility promises.
func DefaultIssuersProvisioned(ctx caddy.Context) ([]certmagic.Issuer, error) {
	issuers := DefaultIssuers("")
	for i, iss := range issuers {
		if prov, ok := iss.(caddy.Provisioner); ok {
			err := prov.Provision(ctx)
			if err != nil {
				return nil, fmt.Errorf("provisioning default issuer %d: %T: %v", i, iss, err)
			}
		}
	}
	return issuers, nil
}

// ChallengesConfig configures the ACME challenges.
type ChallengesConfig struct {
	// HTTP configures the ACME HTTP challenge. This
	// challenge is enabled and used automatically
	// and by default.
	HTTP *HTTPChallengeConfig `json:"http,omitempty"`

	// TLSALPN configures the ACME TLS-ALPN challenge.
	// This challenge is enabled and used automatically
	// and by default.
	TLSALPN *TLSALPNChallengeConfig `json:"tls-alpn,omitempty"`

	// Configures the ACME DNS challenge. Because this
	// challenge typically requires credentials for
	// interfacing with a DNS provider, this challenge is
	// not enabled by default. This is the only challenge
	// type which does not require a direct connection
	// to Caddy from an external server.
	//
	// NOTE: DNS providers are currently being upgraded,
	// and this API is subject to change, but should be
	// stabilized soon.
	DNS *DNSChallengeConfig `json:"dns,omitempty"`

	// Optionally customize the host to which a listener
	// is bound if required for solving a challenge.
	BindHost string `json:"bind_host,omitempty"`

	// Whether distributed solving is enabled. This is
	// enabled by default, so this is only used to
	// disable it, which should only need to be done if
	// you cannot reliably or affordably use storage
	// backend for writing/distributing challenge info.
	// (Applies to HTTP and TLS-ALPN challenges.)
	// If set to false, challenges can only be solved
	// from the Caddy instance that initiated the
	// challenge, with the exception of HTTP challenges
	// initiated with the same ACME account that this
	// config uses. (Caddy can still solve those challenges
	// without explicitly writing the info to storage.)
	//
	// Default: true
	Distributed *bool `json:"distributed,omitempty"`
}

// HTTPChallengeConfig configures the ACME HTTP challenge.
type HTTPChallengeConfig struct {
	// If true, the HTTP challenge will be disabled.
	Disabled bool `json:"disabled,omitempty"`

	// An alternate port on which to service this
	// challenge. Note that the HTTP challenge port is
	// hard-coded into the spec and cannot be changed,
	// so you would have to forward packets from the
	// standard HTTP challenge port to this one.
	AlternatePort int `json:"alternate_port,omitempty"`
}
````

`DefaultIssuers` 始终包含一个默认 `ACMEIssuer`（使用其默认 CA，即 Let's Encrypt 生产目录）；若传入的邮箱非空，再追加一个指向 `certmagic.ZeroSSLProductionCA` 且带该邮箱的 `ZeroSSLIssuer` 对应配置。`DefaultIssuersProvisioned` 对默认列表逐个调用 `Provision` 并返回，失败时包装 issuer 下标与类型。
`ChallengesConfig` 默认启用 HTTP 与 TLS-ALPN 挑战，DNS 挑战因需要 provider 凭据默认不启用；`BindHost` 可指定挑战监听绑定主机；`Distributed` 默认 true，设为假时禁用分布式求解（HTTP 与 TLS-ALPN 挑战）。HTTP 与 TLS-ALPN 挑战配置可分别 `Disabled` 或设置 `AlternatePort`，注释强调标准挑战端口由规范固定，只能通过端口转发把流量导向替代端口。`DNSChallengeConfig` 的注释声明该 API 仍属实验性，后续字段在片段之外。

### 14. ACMEIssuer 字段与默认 CA、测试 CA、账户与挑战配置

原文件 `modules/caddytls/acmeissuer.go` L45-119：
````text
type ACMEIssuer struct {
	// The URL to the CA's ACME directory endpoint. Default:
	// https://acme-v02.api.letsencrypt.org/directory
	CA string `json:"ca,omitempty"`

	// The URL to the test CA's ACME directory endpoint.
	// This endpoint is only used during retries if there
	// is a failure using the primary CA. Default:
	// https://acme-staging-v02.api.letsencrypt.org/directory
	TestCA string `json:"test_ca,omitempty"`

	// Your email address, so the CA can contact you if necessary.
	// Not required, but strongly recommended to provide one so
	// you can be reached if there is a problem. Your email is
	// not sent to any Caddy mothership or used for any purpose
	// other than ACME transactions.
	Email string `json:"email,omitempty"`

	// Optionally select an ACME profile to use for certificate
	// orders. Must be a profile name offered by the ACME server,
	// which are listed at its directory endpoint.
	//
	// EXPERIMENTAL: Subject to change.
	// See https://datatracker.ietf.org/doc/draft-aaron-acme-profiles/
	Profile string `json:"profile,omitempty"`

	// If you have an existing account with the ACME server, put
	// the private key here in PEM format. The ACME client will
	// look up your account information with this key first before
	// trying to create a new one. You can use placeholders here,
	// for example if you have it in an environment variable.
	AccountKey string `json:"account_key,omitempty"`

	// If using an ACME CA that requires an external account
	// binding, specify the CA-provided credentials here.
	ExternalAccount *acme.EAB `json:"external_account,omitempty"`

	// Time to wait before timing out an ACME operation.
	// Default: 0 (no timeout)
	ACMETimeout caddy.Duration `json:"acme_timeout,omitempty"`

	// Configures the various ACME challenge types.
	Challenges *ChallengesConfig `json:"challenges,omitempty"`

	// An array of files of CA certificates to accept when connecting to the
	// ACME CA. Generally, you should only use this if the ACME CA endpoint
	// is internal or for development/testing purposes.
	TrustedRootsPEMFiles []string `json:"trusted_roots_pem_files,omitempty"`

	// Preferences for selecting alternate certificate chains, if offered
	// by the CA. By default, the first offered chain will be selected.
	// If configured, the chains may be sorted and the first matching chain
	// will be selected.
	PreferredChains *ChainPreference `json:"preferred_chains,omitempty"`

	// The validity period to ask the CA to issue a certificate for.
	// Default: 0 (CA chooses lifetime).
	// This value is used to compute the "notAfter" field of the ACME order;
	// therefore the system must have a reasonably synchronized clock.
	// NOTE: Not all CAs support this. Check with your CA's ACME
	// documentation to see if this is allowed and what values may
	// be used. EXPERIMENTAL: Subject to change.
	CertificateLifetime caddy.Duration `json:"certificate_lifetime,omitempty"`

	// Forward proxy module
	NetworkProxyRaw json.RawMessage `json:"network_proxy,omitempty" caddy:"namespace=caddy.network_proxy inline_key=from"`

	rootPool  *x509.CertPool
	logger    *zap.Logger
	httpProxy func(*http.Request) (*url.URL, error)

	template certmagic.ACMEIssuer  // set at Provision
	magic    *certmagic.Config     // set at PreCheck
	issuer   *certmagic.ACMEIssuer // set at PreCheck; result of template + magic
}
````

`ACMEIssuer` 的 `CA` 默认是 Let's Encrypt ACME v2 目录；`TestCA` 是失败重试时使用的测试目录，默认 Let's Encrypt staging；`Email` 用于 ACME 联系；`Profile` 可选 ACME 配置名；`AccountKey` 为 PEM 账户私钥（支持占位符）；`ExternalAccount` 提供 CA 要求的外部账户绑定凭据；`ACMETimeout` 默认 0 即无超时；`Challenges` 配置挑战；`TrustedRootsPEMFiles` 为连接 ACME CA 时额外信任的根证书文件；`PreferredChains` 控制备用证书链选择；`CertificateLifetime` 默认 0 即由 CA 决定，用于在订单的 `notAfter` 中请求有效期；`NetworkProxyRaw` 可选前向代理模块。
内部字段保存根池、日志器、HTTP 代理函数、预配阶段的 `template`、`PreCheck` 阶段的 `magic` 与最终 `issuer`。这说明 ACME issuer 采用“配置模板 + 每配置实例化”的结构，模板在 `Provision` 构造，真实客户端在 `PreCheck` 时才结合 `certmagic.Config` 生成。

### 15. ACMEIssuer.Provision 的占位符展开、DNS 求解器与信任根

原文件 `modules/caddytls/acmeissuer.go` L130-253：
````text
func (iss *ACMEIssuer) Provision(ctx caddy.Context) error {
	iss.logger = ctx.Logger()

	repl := caddy.NewReplacer()

	// expand email address, if non-empty
	if iss.Email != "" {
		email, err := repl.ReplaceOrErr(iss.Email, true, true)
		if err != nil {
			return fmt.Errorf("expanding email address '%s': %v", iss.Email, err)
		}
		iss.Email = email
	}

	// expand CA endpoint, if non-empty
	if iss.CA != "" {
		ca, err := repl.ReplaceOrErr(iss.CA, true, true)
		if err != nil {
			return fmt.Errorf("expanding CA endpoint '%s': %v", iss.CA, err)
		}
		iss.CA = ca
	}

	// expand TestCA endpoint, if non-empty
	if iss.TestCA != "" {
		testca, err := repl.ReplaceOrErr(iss.TestCA, true, true)
		if err != nil {
			return fmt.Errorf("expanding TestCA endpoint '%s': %v", iss.TestCA, err)
		}
		iss.TestCA = testca
	}

	// expand EAB credentials, if non-empty
	if iss.ExternalAccount != nil {
		if iss.ExternalAccount.KeyID != "" {
			keyID, err := repl.ReplaceOrErr(iss.ExternalAccount.KeyID, true, true)
			if err != nil {
				return fmt.Errorf("expanding EAB key ID '%s': %v", iss.ExternalAccount.KeyID, err)
			}
			iss.ExternalAccount.KeyID = keyID
		}
		if iss.ExternalAccount.MACKey != "" {
			macKey, err := repl.ReplaceOrErr(iss.ExternalAccount.MACKey, true, true)
			if err != nil {
				return fmt.Errorf("expanding EAB MAC key (redacted): %v", err)
			}
			iss.ExternalAccount.MACKey = macKey
		}
	}

	// expand account key, if non-empty
	if iss.AccountKey != "" {
		accountKey, err := repl.ReplaceOrErr(iss.AccountKey, true, true)
		if err != nil {
			return fmt.Errorf("expanding account key PEM '%s': %v", iss.AccountKey, err)
		}
		iss.AccountKey = accountKey
	}

	// expand DNS override domain, if non-empty
	if iss.Challenges != nil && iss.Challenges.DNS != nil && iss.Challenges.DNS.OverrideDomain != "" {
		overrideDomain, err := repl.ReplaceOrErr(iss.Challenges.DNS.OverrideDomain, true, true)
		if err != nil {
			return fmt.Errorf("expanding DNS override domain '%s': %v", iss.Challenges.DNS.OverrideDomain, err)
		}
		iss.Challenges.DNS.OverrideDomain = overrideDomain
	}

	// DNS challenge provider, if not already established
	if iss.Challenges != nil && iss.Challenges.DNS != nil && iss.Challenges.DNS.solver == nil {
		var prov certmagic.DNSProvider
		if iss.Challenges.DNS.ProviderRaw != nil {
			// a challenge provider has been locally configured - use it
			val, err := ctx.LoadModule(iss.Challenges.DNS, "ProviderRaw")
			if err != nil {
				return fmt.Errorf("loading DNS provider module: %v", err)
			}
			prov = val.(certmagic.DNSProvider)
		} else if tlsAppIface, err := ctx.AppIfConfigured("tls"); err == nil {
			// no locally configured DNS challenge provider, but if there is
			// a global DNS module configured with the TLS app, use that
			tlsApp := tlsAppIface.(*TLS)
			if tlsApp.dns != nil {
				prov = tlsApp.dns.(certmagic.DNSProvider)
			}
		}
		if prov == nil {
			return fmt.Errorf("DNS challenge enabled, but no DNS provider configured")
		}
		iss.Challenges.DNS.solver = &certmagic.DNS01Solver{
			DNSManager: certmagic.DNSManager{
				DNSProvider:        prov,
				TTL:                time.Duration(iss.Challenges.DNS.TTL),
				PropagationDelay:   time.Duration(iss.Challenges.DNS.PropagationDelay),
				PropagationTimeout: time.Duration(iss.Challenges.DNS.PropagationTimeout),
				Resolvers:          iss.Challenges.DNS.Resolvers,
				OverrideDomain:     iss.Challenges.DNS.OverrideDomain,
				Logger:             iss.logger.Named("dns_manager"),
			},
		}
	}

	// add any custom CAs to trust store
	if len(iss.TrustedRootsPEMFiles) > 0 {
		iss.rootPool = x509.NewCertPool()
		for _, pemFile := range iss.TrustedRootsPEMFiles {
			pemData, err := os.ReadFile(pemFile)
			if err != nil {
				return fmt.Errorf("loading trusted root CA's PEM file: %s: %v", pemFile, err)
			}
			if !iss.rootPool.AppendCertsFromPEM(pemData) {
				return fmt.Errorf("unable to add %s to trust pool: %v", pemFile, err)
			}
		}
	}

	var err error
	iss.template, err = iss.makeIssuerTemplate(ctx)
	if err != nil {
		return err
	}

	return nil
}
````

`Provision` 对所有可配置字符串用 `ReplaceOrErr(..., true, true)` 做严格占位符展开，包括 `Email`、`CA`、`TestCA`、外部账户 `KeyID`、`MACKey`（错误信息中对 MAC 脱敏）、`AccountKey` 以及 DNS 挑战的 `OverrideDomain`；任何替换失败都会返回错误而不是保留原串。
DNS 挑战若已启用但尚无求解器，则先尝试用 `ProviderRaw` 加载本地 DNS provider；否则在 TLS 应用已配置时取全局 DNS 模块作为 `certmagic.DNSProvider`；两者都没有时返回 `DNS challenge enabled, but no DNS provider configured`。求解器用 `certmagic.DNS01Solver` 包装，传入 provider、TTL、传播延迟/超时、解析器、覆盖域名与日志器。若配置了 `TrustedRootsPEMFiles`，逐个读文件并追加到新根池，读取或追加失败返回错误。最后调用 `makeIssuerTemplate` 生成模板。

### 16. makeIssuerTemplate 的代理、挑战映射与 ZeroSSL EAB 自动生成

原文件 `modules/caddytls/acmeissuer.go` L255-323：
````text
func (iss *ACMEIssuer) makeIssuerTemplate(ctx caddy.Context) (certmagic.ACMEIssuer, error) {
	template := certmagic.ACMEIssuer{
		CA:                iss.CA,
		TestCA:            iss.TestCA,
		Email:             iss.Email,
		Profile:           iss.Profile,
		AccountKeyPEM:     iss.AccountKey,
		CertObtainTimeout: time.Duration(iss.ACMETimeout),
		TrustedRoots:      iss.rootPool,
		ExternalAccount:   iss.ExternalAccount,
		NotAfter:          time.Duration(iss.CertificateLifetime),
		Logger:            iss.logger,
	}

	// LoadModule clears NetworkProxyRaw, so keep the proxy for when the
	// issuer is provisioned again (e.g. by the HTTP app's auto-HTTPS)
	if len(iss.NetworkProxyRaw) != 0 {
		proxyMod, err := ctx.LoadModule(iss, "NetworkProxyRaw")
		if err != nil {
			return template, fmt.Errorf("failed to load network_proxy module: %v", err)
		}
		if m, ok := proxyMod.(caddy.ProxyFuncProducer); ok {
			iss.httpProxy = m.ProxyFunc()
		} else {
			return template, fmt.Errorf("network_proxy module is not `(func(*http.Request) (*url.URL, error))``")
		}
	}
	template.HTTPProxy = iss.httpProxy

	if iss.Challenges != nil {
		if iss.Challenges.HTTP != nil {
			template.DisableHTTPChallenge = iss.Challenges.HTTP.Disabled
			template.AltHTTPPort = iss.Challenges.HTTP.AlternatePort
		}
		if iss.Challenges.TLSALPN != nil {
			template.DisableTLSALPNChallenge = iss.Challenges.TLSALPN.Disabled
			template.AltTLSALPNPort = iss.Challenges.TLSALPN.AlternatePort
		}
		if iss.Challenges.DNS != nil {
			template.DNS01Solver = iss.Challenges.DNS.solver
		}
		template.ListenHost = iss.Challenges.BindHost
		if iss.Challenges.Distributed != nil {
			template.DisableDistributedSolvers = !*iss.Challenges.Distributed
		}
	}

	if iss.PreferredChains != nil {
		template.PreferredChains = certmagic.ChainPreference{
			Smallest:       iss.PreferredChains.Smallest,
			AnyCommonName:  iss.PreferredChains.AnyCommonName,
			RootCommonName: iss.PreferredChains.RootCommonName,
		}
	}

	// ZeroSSL requires EAB, but we can generate that automatically (requires an email address be configured)
	if strings.HasPrefix(iss.CA, "https://acme.zerossl.com/") {
		template.NewAccountFunc = func(ctx context.Context, acmeIss *certmagic.ACMEIssuer, acct acme.Account) (acme.Account, error) {
			if acmeIss.ExternalAccount != nil {
				return acct, nil
			}
			var err error
			acmeIss.ExternalAccount, acct, err = iss.generateZeroSSLEABCredentials(ctx, acct)
			return acct, err
		}
	}

	return template, nil
}
````

`makeIssuerTemplate` 把字段映射到 `certmagic.ACMEIssuer` 模板：CA、测试 CA、邮箱、配置名、账户私钥、获取超时、信任根池、外部账户、证书有效期与日志器。配置了 `NetworkProxyRaw` 时加载 `caddy.network_proxy` 模块并断言其实现 `ProxyFuncProducer`，否则返回类型错误；取得的代理函数保存到 `iss.httpProxy` 并写入模板，注释说明 `LoadModule` 会清空原始 JSON，因此必须保留函数以便再次预配（例如 HTTP 应用自动 HTTPS 触发时）。
挑战配置映射为禁用标志、替代端口、DNS 求解器、`ListenHost` 以及 `DisableDistributedSolvers`（当 `Distributed` 显式设为假时取反）。`PreferredChains` 映射到证书链偏好字段。若 `CA` 以 `https://acme.zerossl.com/` 开头，则设置 `NewAccountFunc`：已有外部账户则原样返回，否则调用 `generateZeroSSLEABCredentials` 自动生成 EAB 凭据。该自动生成依赖 ZeroSSL 的账户交互，本专题未执行任何实际调用。

### 17. OnDemandConfig 与权限接口及 PermissionByHTTP 约定

原文件 `modules/caddytls/ondemand.go` L44-92：
````text
type OnDemandConfig struct {
	// Deprecated. WILL BE REMOVED SOON. Use 'permission' instead with the `http` module.
	Ask string `json:"ask,omitempty"`

	// REQUIRED. A module that will determine whether a
	// certificate is allowed to be loaded from storage
	// or obtained from an issuer on demand.
	PermissionRaw json.RawMessage `json:"permission,omitempty" caddy:"namespace=tls.permission inline_key=module"`
	permission    OnDemandPermission
}

// OnDemandPermission is a type that can give permission for
// whether a certificate should be allowed to be obtained or
// loaded from storage on-demand.
// EXPERIMENTAL: This API is experimental and subject to change.
type OnDemandPermission interface {
	// CertificateAllowed returns nil if a certificate for the given
	// name is allowed to be either obtained from an issuer or loaded
	// from storage on-demand.
	//
	// The context passed in has the associated *tls.ClientHelloInfo
	// value available at the certmagic.ClientHelloInfoCtxKey key.
	//
	// In the worst case, this function may be called as frequently
	// as every TLS handshake, so it should return as quick as possible
	// to reduce latency. In the normal case, this function is only
	// called when a certificate is needed that is not already loaded
	// into memory ready to serve.
	CertificateAllowed(ctx context.Context, name string) error
}

// PermissionByHTTP determines permission for a TLS certificate by
// making a request to an HTTP endpoint.
type PermissionByHTTP struct {
	// The endpoint to access. It should be a full URL.
	// A query string parameter "domain" will be added to it,
	// containing the domain (or IP) for the desired certificate,
	// like so: `?domain=example.com`. Generally, this endpoint
	// is not exposed publicly to avoid a minor information leak
	// (which domains are serviced by your application).
	//
	// The endpoint must return a 200 OK status if a certificate
	// is allowed; anything else will cause it to be denied.
	// Redirects are not followed.
	Endpoint string `json:"endpoint"`

	logger   *zap.Logger
	replacer *caddy.Replacer
}
````

`OnDemandConfig` 中 `Ask` 已标记弃用并将移除，新配置应使用 `PermissionRaw`（命名空间 `tls.permission`）的 `permission` 模块。`OnDemandPermission` 接口的 `CertificateAllowed(ctx, name)` 返回 nil 表示允许按需签发或从存储加载证书；注释说明上下文在 `certmagic.ClientHelloInfoCtxKey` 下带有 `*tls.ClientHelloInfo`，并提醒该函数在最坏情况下可能每个 TLS 握手都被调用，应尽快返回。
`PermissionByHTTP` 实现该接口，`Endpoint` 为完整 URL；请求时会附加 `domain` 查询参数。注释约定端点仅在允许时返回 200 OK，其它状态一律拒绝，且不跟随重定向；端点通常不应公开暴露以避免泄露服务域名。字段还保留日志器与替换器供 `Provision` 初始化。

### 18. PermissionByHTTP.CertificateAllowed 与 10 秒无重定向客户端

原文件 `modules/caddytls/ondemand.go` L119-184：
````text
func (p PermissionByHTTP) CertificateAllowed(ctx context.Context, name string) error {
	// run replacer on endpoint URL (for environment variables) -- return errors to prevent surprises (#5036)
	askEndpoint, err := p.replacer.ReplaceOrErr(p.Endpoint, true, true)
	if err != nil {
		return fmt.Errorf("preparing 'ask' endpoint: %v", err)
	}

	askURL, err := url.Parse(askEndpoint)
	if err != nil {
		return fmt.Errorf("parsing ask URL: %v", err)
	}
	qs := askURL.Query()
	qs.Set("domain", name)
	askURL.RawQuery = qs.Encode()
	askURLString := askURL.String()

	var remote string
	if chi, ok := ctx.Value(certmagic.ClientHelloInfoCtxKey).(*tls.ClientHelloInfo); ok && chi != nil {
		remote = chi.Conn.RemoteAddr().String()
	}

	if c := p.logger.Check(zapcore.DebugLevel, "asking permission endpoint"); c != nil {
		c.Write(
			zap.String("remote", remote),
			zap.String("domain", name),
			zap.String("url", askURLString),
		)
	}

	resp, err := onDemandAskClient.Get(askURLString)
	if err != nil {
		return fmt.Errorf("checking %v to determine if certificate for hostname '%s' should be allowed: %v",
			askEndpoint, name, err)
	}
	resp.Body.Close()

	if c := p.logger.Check(zapcore.DebugLevel, "response from permission endpoint"); c != nil {
		c.Write(
			zap.String("remote", remote),
			zap.String("domain", name),
			zap.String("url", askURLString),
			zap.Int("status", resp.StatusCode),
		)
	}

	if resp.StatusCode < 200 || resp.StatusCode > 299 {
		return fmt.Errorf("%s: %w %s - non-2xx status code %d", name, ErrPermissionDenied, askEndpoint, resp.StatusCode)
	}

	return nil
}

// ErrPermissionDenied is an error that should be wrapped or returned when the
// configured permission module does not allow a certificate to be issued,
// to distinguish that from other errors such as connection failure.
var ErrPermissionDenied = errors.New("certificate not allowed by permission module")

// These perpetual values are used for on-demand TLS.
var (
	onDemandAskClient = &http.Client{
		Timeout: 10 * time.Second,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			return fmt.Errorf("following http redirects is not allowed")
		},
	}
)
````

`CertificateAllowed` 先对 `Endpoint` 做严格占位符替换，解析 URL 后设置 `domain` 查询参数并编码；若上下文带 `ClientHelloInfo`，取其连接远端地址用于日志。调试日志 `asking permission endpoint` 记录 remote、domain 与 URL；随后用包级 `onDemandAskClient.Get` 发起 GET，错误时返回包含端点、名称与错误的包装信息，得到响应后立即关闭响应体。
调试日志 `response from permission endpoint` 记录 remote、domain、URL 与状态码；只要状态码不在 200 到 299 之间，就返回包装 `ErrPermissionDenied` 的错误，文本包含名称、状态码与端点。包级客户端超时为 10 秒，`CheckRedirect` 无条件返回 `following http redirects is not allowed`，因此任何 3xx 都被视为失败而不是跟随。`ErrPermissionDenied` 单独定义以便调用方区分“被策略拒绝”与网络错误。

## 二、连接策略、客户端认证与握手边界

### 19. CA.Provision 的默认值、根与中间证书加载及生命周期约束

原文件 `modules/caddypki/ca.go` L99-180：
````text
func (ca *CA) Provision(ctx caddy.Context, id string, log *zap.Logger) error {
	ca.mu = new(sync.RWMutex)
	ca.log = log.Named("ca." + id)
	ca.ctx = ctx

	if id == "" {
		return fmt.Errorf("CA ID is required (use 'local' for the default CA)")
	}
	ca.mu.Lock()
	ca.ID = id
	ca.mu.Unlock()

	if ca.StorageRaw != nil {
		val, err := ctx.LoadModule(ca, "StorageRaw")
		if err != nil {
			return fmt.Errorf("loading storage module: %v", err)
		}
		cmStorage, err := val.(caddy.StorageConverter).CertMagicStorage()
		if err != nil {
			return fmt.Errorf("creating storage configuration: %v", err)
		}
		ca.storage = cmStorage
	}
	if ca.storage == nil {
		ca.storage = ctx.Storage()
	}

	if ca.Name == "" {
		ca.Name = defaultCAName
	}
	if ca.RootCommonName == "" {
		ca.RootCommonName = defaultRootCommonName
	}
	if ca.IntermediateCommonName == "" {
		ca.IntermediateCommonName = defaultIntermediateCommonName
	}
	if ca.IntermediateLifetime == 0 {
		ca.IntermediateLifetime = caddy.Duration(defaultIntermediateLifetime)
	}
	if ca.MaintenanceInterval == 0 {
		ca.MaintenanceInterval = caddy.Duration(defaultMaintenanceInterval)
	}
	if ca.RenewalWindowRatio <= 0 || ca.RenewalWindowRatio > 1 {
		ca.RenewalWindowRatio = defaultRenewalWindowRatio
	}

	// load the certs and key that will be used for signing
	var rootCert *x509.Certificate
	var rootCertChain, interCertChain []*x509.Certificate
	var rootKey, interKey crypto.Signer
	var err error
	if ca.Root != nil {
		if ca.Root.Format == "" || ca.Root.Format == "pem_file" {
			ca.rootCertPath = ca.Root.Certificate
		}
		rootCertChain, rootKey, err = ca.Root.Load()
		if err != nil {
			return err
		}
		rootCert = rootCertChain[0]
	} else {
		ca.rootCertPath = "storage:" + ca.storageKeyRootCert()
		rootCert, rootKey, err = ca.loadOrGenRoot()
	}
	if err != nil {
		return err
	}

	if ca.Intermediate != nil {
		interCertChain, interKey, err = ca.Intermediate.Load()
	} else {
		actualRootLifetime := time.Until(rootCert.NotAfter)
		if time.Duration(ca.IntermediateLifetime) >= actualRootLifetime {
			return fmt.Errorf("intermediate certificate lifetime must be less than actual root certificate lifetime (%s)", actualRootLifetime)
		}

		interCertChain, interKey, err = ca.loadOrGenIntermediate(rootCert, rootKey)
	}
	if err != nil {
		return err
	}

````

`CA.Provision` 初始化锁、日志器与上下文，要求 CA ID 非空（默认 CA 使用 `local`）。存储可以通过 `StorageRaw` 模块提供并要求实现 `StorageConverter`，否则使用上下文存储。随后补齐默认值：名称、根与中间证书 CommonName、中间证书生命周期、维护间隔与续期窗口比例；比例不在 0 到 1 范围时回到默认值。
根证书方面：若 `ca.Root` 已配置，则默认按 `pem_file` 格式记录证书路径并调用 `Root.Load` 取得链与签名密钥；否则用 `loadOrGenRoot` 从存储加载或生成。中间证书方面：显式配置 `ca.Intermediate` 时直接加载；否则先比较 `IntermediateLifetime` 与根证书实际剩余有效期，若中间生命周期不小于根剩余时间则返回错误，然后加载或生成中间证书。该检查避免签发一个比其签发根活得更久的中间证书。

### 20. NewAuthority 的根签名与动态中间签名器

原文件 `modules/caddypki/ca.go` L222-275：
````text
func (ca *CA) NewAuthority(authorityConfig AuthorityConfig) (*authority.Authority, error) {
	// get the root certificate and the issuer cert+key
	rootCert := ca.RootCertificate()

	// set up the signer; cert/key which signs the leaf certs
	var signerOption authority.Option
	if authorityConfig.SignWithRoot {
		// if we're signing with root, we can just pass the
		// cert/key directly, since it's unlikely to expire
		// while Caddy is running (long lifetime)
		var issuerCert *x509.Certificate
		var issuerKey crypto.Signer
		issuerCert = rootCert
		var err error
		issuerKey, err = ca.RootKey()
		if err != nil {
			return nil, fmt.Errorf("loading signing key: %v", err)
		}
		signerOption = authority.WithX509Signer(issuerCert, issuerKey)
	} else {
		// if we're signing with intermediate, we need to make
		// sure it's always fresh, because the intermediate may
		// renew while Caddy is running (medium lifetime)
		signerOption = authority.WithX509SignerFunc(func() ([]*x509.Certificate, crypto.Signer, error) {
			issuerChain := ca.IntermediateCertificateChain()
			issuerCert := issuerChain[0]
			issuerKey := ca.IntermediateKey()
			ca.log.Debug("using intermediate signer",
				zap.String("serial", issuerCert.SerialNumber.String()),
				zap.String("not_before", issuerCert.NotBefore.String()),
				zap.String("not_after", issuerCert.NotAfter.String()))
			return issuerChain, issuerKey, nil
		})
	}

	opts := []authority.Option{
		authority.WithConfig(&authority.Config{
			AuthorityConfig: authorityConfig.AuthConfig,
		}),
		signerOption,
		authority.WithX509RootCerts(rootCert),
	}

	// Add a database if we have one
	if authorityConfig.DB != nil {
		opts = append(opts, authority.WithDatabase(*authorityConfig.DB))
	}
	auth, err := authority.NewEmbedded(opts...)
	if err != nil {
		return nil, fmt.Errorf("initializing certificate authority: %v", err)
	}

	return auth, nil
}
````

`NewAuthority` 从 CA 取根证书，并根据 `AuthorityConfig.SignWithRoot` 选择签名方式。为真时直接用根证书与根私钥构造 `authority.WithX509Signer`，源码注释假设根的剩余寿命较长、运行期间不太可能过期。为假时使用 `authority.WithX509SignerFunc`：每次签名时从 CA 读取最新的中间证书链与中间私钥，使中间证书在运行期间轮换后签发仍使用新证书；记录包含序列号、`not_before`、`not_after` 的调试日志。
随后组装 `authority.Config`、签名器选项与根证书选项；若配置了数据库对象则追加 `authority.WithDatabase`，最后调用 `authority.NewEmbedded` 创建嵌入式证书颁发机构。返回的 `*authority.Authority` 会被内置 ACME 服务器用于签发叶子证书。

### 21. genIntermediate 的证书与私钥依次落盘及存储键布局

原文件 `modules/caddypki/ca.go` L383-420：
````text
func (ca CA) genIntermediate(rootCert *x509.Certificate, rootKey crypto.Signer) (interCert *x509.Certificate, interKey crypto.Signer, err error) {
	repl := ca.newReplacer()

	interCert, interKey, err = generateIntermediate(repl.ReplaceAll(ca.IntermediateCommonName, ""), rootCert, rootKey, time.Duration(ca.IntermediateLifetime))
	if err != nil {
		return nil, nil, fmt.Errorf("generating CA intermediate: %v", err)
	}
	interCertPEM, err := pemEncodeCert(interCert.Raw)
	if err != nil {
		return nil, nil, fmt.Errorf("encoding intermediate certificate: %v", err)
	}
	err = ca.storage.Store(ca.ctx, ca.storageKeyIntermediateCert(), interCertPEM)
	if err != nil {
		return nil, nil, fmt.Errorf("saving intermediate certificate: %v", err)
	}
	interKeyPEM, err := certmagic.PEMEncodePrivateKey(interKey)
	if err != nil {
		return nil, nil, fmt.Errorf("encoding intermediate key: %v", err)
	}
	err = ca.storage.Store(ca.ctx, ca.storageKeyIntermediateKey(), interKeyPEM)
	if err != nil {
		return nil, nil, fmt.Errorf("saving intermediate key: %v", err)
	}

	return interCert, interKey, nil
}

func (ca CA) storageKeyCAPrefix() string {
	return path.Join("pki", "authorities", certmagic.StorageKeys.Safe(ca.ID))
}

func (ca CA) storageKeyRootCert() string {
	return path.Join(ca.storageKeyCAPrefix(), "root.crt")
}

func (ca CA) storageKeyRootKey() string {
	return path.Join(ca.storageKeyCAPrefix(), "root.key")
}
````

`genIntermediate` 用占位符替换后的 `IntermediateCommonName`、根证书、根密钥与配置的生命周期调用 `generateIntermediate` 生成中间证书与私钥；随后把证书编码成 PEM 并调用 `storage.Store` 写入存储，再把私钥编码为 PEM 并写入另一存储键。两个写入是顺序的：若证书写入成功而私钥写入失败，中间证书已落盘而私钥缺失，源码上方注释也提示尚未要求全部资产原子写入；后续加载路径需要同时读到证书与私钥才能使用。
存储键统一位于 `pki/authorities/<安全化 ID>/` 下：`root.crt`、`root.key`、`intermediate.crt`、`intermediate.key`。`certmagic.StorageKeys.Safe` 对 CA ID 做安全化处理，使 ID 中的特殊字符不会形成额外路径层级。该布局说明运维必须像保护私钥一样保护底层存储，也解释多 CA 时如何按 ID 隔离文件。

### 22. 内置 ACME 服务器的默认值、策略告警与 provisioner 声明

原文件 `modules/caddypki/acmeserver/acmeserver.go` L126-235：
````text
func (ash *Handler) Provision(ctx caddy.Context) error {
	ash.ctx = ctx
	ash.logger = ctx.Logger()

	// set some defaults
	if ash.CA == "" {
		ash.CA = caddypki.DefaultCAID
	}
	if ash.PathPrefix == "" {
		ash.PathPrefix = defaultPathPrefix
	}
	if ash.Lifetime == 0 {
		ash.Lifetime = caddy.Duration(12 * time.Hour)
	}
	if len(ash.Challenges) > 0 {
		if err := ash.Challenges.validate(); err != nil {
			return err
		}
	}

	ash.warnIfPolicyAllowsAll()

	// get a reference to the configured CA
	appModule, err := ctx.App("pki")
	if err != nil {
		return err
	}
	pkiApp := appModule.(*caddypki.PKI)
	ca, err := pkiApp.GetCA(ctx, ash.CA)
	if err != nil {
		return err
	}

	// make sure leaf cert lifetime is less than the intermediate cert lifetime. this check only
	// applies for caddy-managed intermediate certificates
	if ca.Intermediate == nil && ash.Lifetime >= ca.IntermediateLifetime {
		return fmt.Errorf("certificate lifetime (%s) should be less than intermediate certificate lifetime (%s)", time.Duration(ash.Lifetime), time.Duration(ca.IntermediateLifetime))
	}

	database, err := ash.openDatabase()
	if err != nil {
		return err
	}

	authorityConfig := caddypki.AuthorityConfig{
		SignWithRoot: ash.SignWithRoot,
		AuthConfig: &authority.AuthConfig{
			Provisioners: provisioner.List{
				&provisioner.ACME{
					Name:       ash.CA,
					Challenges: ash.Challenges.toSmallstepType(),
					Options: &provisioner.Options{
						X509: ash.Policy.normalizeRules(),
					},
					Type: provisioner.TypeACME.String(),
					Claims: &provisioner.Claims{
						MinTLSDur:     &provisioner.Duration{Duration: 5 * time.Minute},
						MaxTLSDur:     &provisioner.Duration{Duration: 24 * time.Hour * 365},
						DefaultTLSDur: &provisioner.Duration{Duration: time.Duration(ash.Lifetime)},
					},
				},
			},
		},
		DB: database,
	}

	ash.acmeAuth, err = ca.NewAuthority(authorityConfig)
	if err != nil {
		return err
	}

	ash.acmeDB, err = acmeNoSQL.New(ash.acmeAuth.GetDatabase().(nosql.DB))
	if err != nil {
		return fmt.Errorf("configuring ACME DB: %v", err)
	}

	ash.acmeClient, err = ash.makeClient()
	if err != nil {
		return err
	}

	ash.acmeLinker = acme.NewLinker(
		ash.Host,
		strings.Trim(ash.PathPrefix, "/"),
	)

	// extract its http.Handler so we can use it directly
	r := chi.NewRouter()
	r.Route(ash.PathPrefix, func(r chi.Router) {
		api.Route(r)
	})
	ash.acmeEndpoints = r

	return nil
}

func (ash *Handler) warnIfPolicyAllowsAll() {
	allow := ash.Policy.normalizeAllowRules()
	deny := ash.Policy.normalizeDenyRules()
	if allow != nil || deny != nil {
		return
	}

	allowWildcardNames := ash.Policy != nil && ash.Policy.AllowWildcardNames
	ash.logger.Warn(
		"acme_server policy has no allow/deny rules; order identifiers are unrestricted (allow-all)",
		zap.String("ca", ash.CA),
		zap.Bool("allow_wildcard_names", allowWildcardNames),
	)
}
````

`Handler.Provision` 设置默认值：CA 默认 `local`，路径前缀默认 `/acme/`，证书生命周期默认 12 小时；若配置了挑战则先校验证书挑战类型。`warnIfPolicyAllowsAll` 在 `Policy` 未给出任何 allow/deny 规范化规则时记录告警 `acme_server policy has no allow/deny rules; order identifiers are unrestricted (allow-all)`，并附带 CA 名称与是否允许通配符名称。
随后取得 `pki` 应用及指定 CA；当 CA 没有外部配置的中间证书时，要求叶子证书生命周期严格小于 CA 的中间证书生命周期，否则返回错误。打开数据库并构造 `AuthorityConfig`：ACME provisioner 的名称为 CA ID，挑战转换为 smallstep 类型，`Options.X509` 使用 `Policy.normalizeRules()`，声明 `MinTLSDur` 5 分钟、`MaxTLSDur` 365 天、`DefaultTLSDur` 为配置的生命周期。之后创建权威机构、ACME 数据库、客户端、链接器，并把 ACME API 路由挂载到 `PathPrefix` 下的 chi 路由器。

### 23. 内置 ACME 服务器的路由前缀分发与数据库键清理

原文件 `modules/caddypki/acmeserver/acmeserver.go` L237-277：
````text
func (ash Handler) ServeHTTP(w http.ResponseWriter, r *http.Request, next caddyhttp.Handler) error {
	if strings.HasPrefix(r.URL.Path, ash.PathPrefix) {
		acmeCtx := acme.NewContext(
			r.Context(),
			ash.acmeDB,
			ash.acmeClient,
			ash.acmeLinker,
			nil,
		)
		acmeCtx = authority.NewContext(acmeCtx, ash.acmeAuth)
		r = r.WithContext(acmeCtx)

		ash.acmeEndpoints.ServeHTTP(w, r)
		return nil
	}
	return next.ServeHTTP(w, r)
}

func (ash Handler) getDatabaseKey() string {
	key := ash.CA
	key = strings.ToLower(key)
	key = strings.TrimSpace(key)
	return keyCleaner.ReplaceAllLiteralString(key, "")
}

// Cleanup implements caddy.CleanerUpper and closes any idle databases.
func (ash Handler) Cleanup() error {
	key := ash.getDatabaseKey()
	deleted, err := databasePool.Delete(key)
	if deleted {
		if c := ash.logger.Check(zapcore.DebugLevel, "unloading unused CA database"); c != nil {
			c.Write(zap.String("db_key", key))
		}
	}
	if err != nil {
		if c := ash.logger.Check(zapcore.ErrorLevel, "closing CA database"); c != nil {
			c.Write(zap.String("db_key", key), zap.Error(err))
		}
	}
	return err
}
````

`ServeHTTP` 只在请求路径以 `PathPrefix` 开头时接管：把带有 ACME 数据库、客户端、链接器与空账户上下文的 `acme.NewContext`，再叠加 `authority.NewContext` 的权威机构上下文写入请求，然后交给内部 `acmeEndpoints` 路由处理并返回 nil；路径不匹配则原样调用下一处理器。这意味着内置 ACME 服务作为 HTTP 中间件挂载在站点路由中，前缀之外的请求继续按原链处理。
`getDatabaseKey` 对 CA 名做小写、去首尾空白并移除不符合 `keyCleaner` 的字符，用作数据库池键与目录名；`Cleanup` 调用 `databasePool.Delete(key)` 卸载空闲数据库并记录 `unloading unused CA database`，关闭出错时记录 `closing CA database` 并返回错误。前缀匹配、键清洗与清理是理解该服务可被哪些路径触达、数据库文件落在何处以及热重载生命周期的关键。

### 24. openDatabase 的 bbolt 库路径、文件锁与 makeClient 的解析器回退

原文件 `modules/caddypki/acmeserver/acmeserver.go` L279-345：
````text
func (ash Handler) openDatabase() (*db.AuthDB, error) {
	key := ash.getDatabaseKey()
	database, loaded, err := databasePool.LoadOrNew(key, func() (caddy.Destructor, error) {
		dbFolder := filepath.Join(caddy.AppDataDir(), "acme_server", key)
		dbPath := filepath.Join(dbFolder, "db")

		err := os.MkdirAll(dbFolder, 0o755)
		if err != nil {
			return nil, fmt.Errorf("making folder for CA database: %v", err)
		}

		dbConfig := &db.Config{
			Type:       "bbolt",
			DataSource: dbPath,
		}
		database, err := db.New(dbConfig)
		if errors.Is(err, bolterrors.ErrTimeout) {
			// bbolt holds an exclusive file lock, so something else has this database open
			err = fmt.Errorf("%w: CA database %s is already locked; this is usually another running Caddy instance, in which case use 'caddy reload' to apply config changes to it", err, dbPath)
		}
		return databaseCloser{&database}, err
	})

	if loaded {
		if c := ash.logger.Check(zapcore.DebugLevel, "loaded preexisting CA database"); c != nil {
			c.Write(zap.String("db_key", key))
		}
	}

	return database.(databaseCloser).DB, err
}

// makeClient creates an ACME client which will use a custom
// resolver instead of net.DefaultResolver.
func (ash Handler) makeClient() (acme.Client, error) {
	// If no local resolvers are configured, check for global resolvers from TLS app
	resolversToUse := ash.Resolvers
	if len(resolversToUse) == 0 {
		tlsAppIface, err := ash.ctx.App("tls")
		if err == nil {
			tlsApp := tlsAppIface.(*caddytls.TLS)
			if len(tlsApp.Resolvers) > 0 {
				resolversToUse = tlsApp.Resolvers
			}
		}
	}

	for _, v := range resolversToUse {
		addr, err := caddy.ParseNetworkAddressWithDefaults(v, "udp", 53)
		if err != nil {
			return nil, err
		}
		if addr.PortRangeSize() != 1 {
			return nil, fmt.Errorf("resolver address must have exactly one address; cannot call %v", addr)
		}
		ash.resolvers = append(ash.resolvers, addr)
	}

	var resolver *net.Resolver
	if len(ash.resolvers) != 0 {
		dialer := &net.Dialer{
			Timeout: 2 * time.Second,
		}
		resolver = &net.Resolver{
			PreferGo: true,
			Dial: func(ctx context.Context, network, address string) (net.Conn, error) {
				//nolint:gosec
````

`openDatabase` 使用数据库键从全局 `databasePool` 加载或新建；新建时把目录设为 `caddy.AppDataDir()/acme_server/<key>`，`MkdirAll` 权限 0o755，数据库文件为目录下 `db`，类型为 bbolt。若打开失败且错误为 `bolterrors.ErrTimeout`，就包装提示：CA 数据库已被其它进程持有排他文件锁，通常是另一个运行中的 Caddy 实例，应改用 `caddy reload` 应用配置。加载已有数据库时以调试级别记录 `loaded preexisting CA database`。
`makeClient` 优先使用本 Handler 的 `Resolvers`，为空时回退到 TLS 应用的全局 `Resolvers`；每个解析器用 `ParseNetworkAddressWithDefaults(v, "udp", 53)` 解析，要求端口范围大小为 1，否则报错；收集完成后构造 `net.Resolver`，`PreferGo` 为真，拨号超时 2 秒，从解析器地址中选择并拨号。该自定义解析器用于内置 ACME 服务在自检或链接生成时的域名解析，与主 ACME 客户端的网络路径分开配置。
