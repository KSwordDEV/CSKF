# 拆解注释 02：OIDC 发现、ProviderVerifier 与令牌验证

本篇围绕 oauth2-proxy `v7.15.6` 的 Provider 接口与构造分派、OIDC Discovery、ProviderVerifier 组装、签名算法交集、自定义 audience 校验、OIDC Provider 的登录/换取/刷新/校验实现以及 claim 提取与邮箱验证，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`（标签 `v7.15.6`，提交日期 2026-11-05）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 oauth2-proxy，未连接任何 OIDC 提供方、未运行任何测试，结论未执行、未实测。

## 一、Provider 接口与构造分派

### 1. `Provider` 接口的九个方法

原文件 `providers/providers.go` L21-33：
```go
// Provider represents an upstream identity provider implementation
type Provider interface {
	Data() *ProviderData
	GetLoginURL(redirectURI, finalRedirect, nonce string, extraParams url.Values) string
	Redeem(ctx context.Context, redirectURI, code, codeVerifier string) (*sessions.SessionState, error)
	// Deprecated: Migrate to EnrichSession
	GetEmailAddress(ctx context.Context, s *sessions.SessionState) (string, error)
	EnrichSession(ctx context.Context, s *sessions.SessionState) error
	Authorize(ctx context.Context, s *sessions.SessionState) (bool, error)
	ValidateSession(ctx context.Context, s *sessions.SessionState) bool
	RefreshSession(ctx context.Context, s *sessions.SessionState) (bool, error)
	CreateSessionFromToken(ctx context.Context, token string) (*sessions.SessionState, error)
}
```

`Provider` 把所有身份提供方抽象为九个方法：`Data`、`GetLoginURL`、`Redeem`、已标记废弃的 `GetEmailAddress`、`EnrichSession`、`Authorize`、`ValidateSession`、`RefreshSession` 与 `CreateSessionFromToken`。登录起点用 `GetLoginURL` 生成授权地址，回调阶段依次调用 `Redeem`、`EnrichSession`、`ValidateSession`、`Authorize`，中间件还会调用 `ValidateSession`、`RefreshSession`，Bearer 令牌登录路径调用 `CreateSessionFromToken`。OIDC 与其它 provider 的差异都封装在这个接口后面。

### 2. `NewProvider` 的 17 类分派

原文件 `providers/providers.go` L35-78：
```go
func NewProvider(providerConfig options.Provider) (Provider, error) {
	providerData, err := newProviderDataFromConfig(providerConfig)
	if err != nil {
		return nil, fmt.Errorf("could not create provider data: %v", err)
	}
	switch providerConfig.Type {
	case options.ADFSProvider:
		return NewADFSProvider(providerData, providerConfig), nil
	case options.AzureProvider:
		return NewAzureProvider(providerData, providerConfig.AzureConfig), nil
	case options.MicrosoftEntraIDProvider:
		return NewMicrosoftEntraIDProvider(providerData, providerConfig), nil
	case options.BitbucketProvider:
		return NewBitbucketProvider(providerData, providerConfig.BitbucketConfig), nil
	case options.CidaasProvider:
		return NewCIDAASProvider(providerData, providerConfig), nil
	case options.DigitalOceanProvider:
		return NewDigitalOceanProvider(providerData), nil
	case options.FacebookProvider:
		return NewFacebookProvider(providerData), nil
	case options.GitHubProvider:
		return NewGitHubProvider(providerData, providerConfig.GitHubConfig), nil
	case options.GitLabProvider:
		return NewGitLabProvider(providerData, providerConfig)
	case options.GoogleProvider:
		return NewGoogleProvider(providerData, providerConfig.GoogleConfig)
	case options.KeycloakProvider:
		return NewKeycloakProvider(providerData, providerConfig.KeycloakConfig), nil
	case options.KeycloakOIDCProvider:
		return NewKeycloakOIDCProvider(providerData, providerConfig), nil
	case options.LinkedInProvider:
		return NewLinkedInProvider(providerData), nil
	case options.LoginGovProvider:
		return NewLoginGovProvider(providerData, providerConfig.LoginGovConfig)
	case options.NextCloudProvider:
		return NewNextcloudProvider(providerData), nil
	case options.OIDCProvider:
		return NewOIDCProvider(providerData, providerConfig.OIDCConfig), nil
	case options.SourceHutProvider:
		return NewSourceHutProvider(providerData), nil
	default:
		return nil, fmt.Errorf("unknown provider type %q", providerConfig.Type)
	}
}
```

`NewProvider` 先调用 `newProviderDataFromConfig` 生成共享的 `*ProviderData`，失败时包装为 `could not create provider data`。随后按 `providerConfig.Type` 分派 17 种类型：ADFS、Azure、Microsoft Entra ID、Bitbucket、Cidaas、DigitalOcean、Facebook、GitHub、GitLab、Google、Keycloak、Keycloak OIDC、LinkedIn、LoginGov、Nextcloud、OIDC 与 SourceHut；每种类型把 `providerConfig` 及其子配置传给对应构造函数，未知类型立即返回 `unknown provider type`。哪些类型需要 OIDC `ProviderVerifier`、哪些类型复用 OIDC 流程，都由后续各构造函数与 `providerRequiresOIDCProviderVerifier` 决定。

### 3. `ProviderData` 初始化与 verifier 判定

原文件 `providers/providers.go` L80-95：
```go
func newProviderDataFromConfig(providerConfig options.Provider) (*ProviderData, error) {
	p := &ProviderData{
		Scope:                   providerConfig.Scope,
		ClientID:                providerConfig.ClientID,
		ClientSecret:            providerConfig.ClientSecret,
		ClientSecretFile:        providerConfig.ClientSecretFile,
		AuthRequestResponseMode: providerConfig.AuthRequestResponseMode,
		AdditionalClaims:        providerConfig.AdditionalClaims,
	}

	needsVerifier, err := providerRequiresOIDCProviderVerifier(providerConfig.Type)
	if err != nil {
		return nil, err
	}

	if needsVerifier {
```

`newProviderDataFromConfig` 先把 `Scope`、`ClientID`、`ClientSecret`、`ClientSecretFile`、`AuthRequestResponseMode`、`AdditionalClaims` 拷贝到新的 `ProviderData`，再调用 `providerRequiresOIDCProviderVerifier(providerConfig.Type)` 判断该 provider 类型是否需要 OIDC 验证器；返回错误则直接中止。该节选结束于 `if needsVerifier {`；下一节从第 97 行开始，中间的第 96 行（`NewProviderVerifier` 调用）未包含在本篇节选中。

### 4. `ProviderVerifier` 选项与 discovery 端点覆盖

原文件 `providers/providers.go` L97-122：
```go
			AudienceClaims:         providerConfig.OIDCConfig.AudienceClaims,
			ClientID:               providerConfig.ClientID,
			ExtraAudiences:         providerConfig.OIDCConfig.ExtraAudiences,
			IssuerURL:              providerConfig.OIDCConfig.IssuerURL,
			JWKsURL:                providerConfig.OIDCConfig.JwksURL,
			PublicKeyFiles:         providerConfig.OIDCConfig.PublicKeyFiles,
			SupportedSigningAlgs:   providerConfig.OIDCConfig.EnabledSigningAlgs,
			SkipDiscovery:          ptr.Deref(providerConfig.OIDCConfig.SkipDiscovery, options.DefaultSkipDiscovery),
			SkipIssuerVerification: ptr.Deref(providerConfig.OIDCConfig.InsecureSkipIssuerVerification, options.DefaultInsecureSkipIssuerVerification),
		})
		if err != nil {
			return nil, fmt.Errorf("error building OIDC ProviderVerifier: %v", err)
		}

		p.Verifier = pv.Verifier()
		if pv.DiscoveryEnabled() {
			// Use the discovered values rather than any specified values
			endpoints := pv.Provider().Endpoints()
			pkce := pv.Provider().PKCE()
			providerConfig.LoginURL = endpoints.AuthURL
			providerConfig.RedeemURL = endpoints.TokenURL
			providerConfig.ProfileURL = endpoints.UserInfoURL
			providerConfig.OIDCConfig.JwksURL = endpoints.JWKsURL
			p.SupportedCodeChallengeMethods = pkce.CodeChallengeAlgs
		}
	}
```

`needsVerifier` 为真时，代码以 `AudienceClaims`、`ClientID`、`ExtraAudiences`、`IssuerURL`、`JWKsURL`、`PublicKeyFiles`、`SupportedSigningAlgs`（来自 `EnabledSigningAlgs`）、`SkipDiscovery` 与 `SkipIssuerVerification` 构造 `ProviderVerifierOptions`，其中两个跳过开关用 `ptr.Deref` 回退到默认值；构造失败包装为 `error building OIDC ProviderVerifier`。成功后把 `pv.Verifier()` 存入 `p.Verifier`。若 `pv.DiscoveryEnabled()` 为真，则用发现文档返回的 `AuthURL`、`TokenURL`、`UserInfoURL`、`JWKsURL` 覆盖 `providerConfig` 的 `LoginURL`、`RedeemURL`、`ProfileURL` 和 `OIDCConfig.JwksURL`，并把 `code_challenge_methods_supported` 记录到 `SupportedCodeChallengeMethods`。这些覆盖只作用于本次构造使用的配置副本，5 个 URL 到下一节才统一解析。

### 5. 五个 URL 解析、登录参数编译与 PKCE 提示

原文件 `providers/providers.go` L124-163：
```go
	errs := []error{}
	for name, u := range map[string]struct {
		dst **url.URL
		raw string
	}{
		"login":    {dst: &p.LoginURL, raw: providerConfig.LoginURL},
		"redeem":   {dst: &p.RedeemURL, raw: providerConfig.RedeemURL},
		"profile":  {dst: &p.ProfileURL, raw: providerConfig.ProfileURL},
		"validate": {dst: &p.ValidateURL, raw: providerConfig.ValidateURL},
		"resource": {dst: &p.ProtectedResource, raw: providerConfig.ProtectedResource},
	} {
		var err error
		*u.dst, err = url.Parse(u.raw)
		if err != nil {
			errs = append(errs, fmt.Errorf("could not parse %s URL: %v", name, err))
		}
	}
	// handle LoginURLParameters
	errs = append(errs, p.compileLoginParams(providerConfig.LoginURLParameters)...)

	if len(errs) > 0 {
		return nil, errors.Join(errs...)
	}

	// Make the OIDC options available to all providers that support it
	p.AllowUnverifiedEmail = ptr.Deref(providerConfig.OIDCConfig.InsecureAllowUnverifiedEmail, options.DefaultInsecureAllowUnverifiedEmail)
	p.EmailClaim = providerConfig.OIDCConfig.EmailClaim
	p.GroupsClaim = providerConfig.OIDCConfig.GroupsClaim
	p.SkipClaimsFromProfileURL = ptr.Deref(providerConfig.SkipClaimsFromProfileURL, options.DefaultSkipClaimsFromProfileURL)

	// Set PKCE enabled or disabled based on discovery and force options
	p.CodeChallengeMethod = parseCodeChallengeMethod(providerConfig)
	if len(p.SupportedCodeChallengeMethods) != 0 && p.CodeChallengeMethod == "" {
		logger.Printf("Warning: Your provider supports PKCE methods %+q, but you have not enabled one with --code-challenge-method", p.SupportedCodeChallengeMethods)
	}

	if providerConfig.OIDCConfig.UserIDClaim == "" {
		providerConfig.OIDCConfig.UserIDClaim = "email"
	}

```

这里把 `login`、`redeem`、`profile`、`validate`、`resource` 五个 URL 逐一双双解析，错误聚合到 `errs` 后以 `errors.Join` 返回；登录参数由 `compileLoginParams` 编译，重复参数或非法规则同样加入 `errs`。错误检查之后，`AllowUnverifiedEmail`、`EmailClaim`、`GroupsClaim` 与 `SkipClaimsFromProfileURL` 从 `OIDCConfig` 复制到 `ProviderData`，对所有支持这些选项的 provider 生效而不只 OIDC。`CodeChallengeMethod` 只由 `parseCodeChallengeMethod(providerConfig)` 按显式配置产生，若发现文档声明支持 PKCE 而配置未启用，只打印一条 warning。`UserIDClaim` 为空时默认成 `"email"`；该节选止于第 163 行，后续行是旧的 claim 兼容调整。

## 二、OIDC Discovery 与 ProviderVerifier

### 6. Discovery 数据结构与 `NewProvider`

原文件 `pkg/providers/oidc/provider.go` L12-75：
```go
// providerJSON represents the information we need from an OIDC discovery
type providerJSON struct {
	Issuer               string   `json:"issuer"`
	AuthURL              string   `json:"authorization_endpoint"`
	TokenURL             string   `json:"token_endpoint"`
	JWKsURL              string   `json:"jwks_uri"`
	UserInfoURL          string   `json:"userinfo_endpoint"`
	CodeChallengeAlgs    []string `json:"code_challenge_methods_supported"`
	SupportedSigningAlgs []string `json:"id_token_signing_alg_values_supported"`
}

// Endpoints represents the endpoints discovered as part of the OIDC discovery process
// that will be used by the authentication providers.
type Endpoints struct {
	AuthURL     string
	TokenURL    string
	JWKsURL     string
	UserInfoURL string
}

// PKCE holds information relevant to the PKCE (code challenge) support of the
// provider.
type PKCE struct {
	CodeChallengeAlgs []string
}

// DiscoveryProvider holds information about an identity provider having
// used OIDC discovery to retrieve the information.
type DiscoveryProvider interface {
	Endpoints() Endpoints
	PKCE() PKCE
	SupportedSigningAlgs() []string
}

// NewProvider allows a user to perform an OIDC discovery and returns the DiscoveryProvider.
// We implement this here as opposed to using oidc.Provider so that we can override the Issuer verification check.
// As we have our own verifier and fetch the userinfo separately, the rest of the oidc.Provider implementation is not
// useful to us.
func NewProvider(ctx context.Context, issuerURL string, skipIssuerVerification bool) (DiscoveryProvider, error) {
	// go-oidc doesn't let us pass bypass the issuer check this in the oidc.NewProvider call
	// (which uses discovery to get the URLs), so we'll do a quick check ourselves and if
	// we get the URLs, we'll just use the non-discovery path.

	logger.Printf("Performing OIDC Discovery...")

	var p providerJSON
	requestURL := strings.TrimSuffix(issuerURL, "/") + "/.well-known/openid-configuration"
	if err := requests.New(requestURL).WithContext(ctx).Do().UnmarshalInto(&p); err != nil {
		return nil, fmt.Errorf("failed to discover OIDC configuration: %v", err)
	}

	if !skipIssuerVerification && p.Issuer != issuerURL {
		return nil, fmt.Errorf("oidc: issuer did not match the issuer returned by provider, expected %q got %q", issuerURL, p.Issuer)
	}

	return &discoveryProvider{
		authURL:              p.AuthURL,
		tokenURL:             p.TokenURL,
		jwksURL:              p.JWKsURL,
		userInfoURL:          p.UserInfoURL,
		codeChallengeAlgs:    p.CodeChallengeAlgs,
		supportedSigningAlgs: p.SupportedSigningAlgs,
	}, nil
}
```

`providerJSON` 只映射 oauth2-proxy 需要的字段：`issuer`、`authorization_endpoint`、`token_endpoint`、`jwks_uri`、`userinfo_endpoint`、`code_challenge_methods_supported` 与 `id_token_signing_alg_values_supported`；`Endpoints`、`PKCE` 与 `DiscoveryProvider` 接口向上层暴露这些结果。`NewProvider` 没有使用 go-oidc 自带的 discovery provider，而是自己拼接 `strings.TrimSuffix(issuerURL, "/") + "/.well-known/openid-configuration"` 发出 GET（`requests` 的 `UnmarshalInto` 要求响应 200），以此绕过 `oidc.NewProvider` 内部无法关闭的 issuer 校验。当 `skipIssuerVerification` 为假时，发现文档的 `issuer` 必须与传入的 `issuerURL` 字符串完全相等，末尾斜杠差异都会报错；为真时完全不比较 issuer，但请求 URL 仍做 `TrimSuffix`。

### 7. `ProviderVerifierOptions` 校验与 `oidc.Config` 映射

原文件 `pkg/providers/oidc/provider_verifier.go` L60-100：
```go
// validate checks that the required options are present before attempting to create
// the ProviderVerifier.
func (p ProviderVerifierOptions) validate() error {
	var errs []error

	if p.IssuerURL == "" {
		errs = append(errs, errors.New("missing required setting: issuer-url"))
	}

	if p.SkipDiscovery && p.JWKsURL == "" && len(p.PublicKeyFiles) == 0 {
		errs = append(errs, errors.New("missing required setting: jwks-url or public-key-files"))
	}

	if p.JWKsURL != "" && len(p.PublicKeyFiles) > 0 {
		errs = append(errs, errors.New("mutually exclusive settings: jwks-url and public-key-files"))
	}

	if len(errs) > 0 {
		return errors.Join(errs...)
	}
	return nil
}

// toVerificationOptions returns an IDTokenVerificationOptions based on the configured options.
func (p ProviderVerifierOptions) toVerificationOptions() IDTokenVerificationOptions {
	return IDTokenVerificationOptions{
		AudienceClaims: p.AudienceClaims,
		ClientID:       p.ClientID,
		ExtraAudiences: p.ExtraAudiences,
	}
}

// toOIDCConfig returns an oidc.Config based on the configured options.
func (p ProviderVerifierOptions) toOIDCConfig() *oidc.Config {
	return &oidc.Config{
		ClientID:             p.ClientID,
		SkipIssuerCheck:      p.SkipIssuerVerification,
		SkipClientIDCheck:    true,
		SupportedSigningAlgs: p.SupportedSigningAlgs,
	}
}
```

`validate` 检查三条约束：`IssuerURL` 必填；`SkipDiscovery` 为真时 `JWKsURL` 与 `PublicKeyFiles` 至少提供一个；`JWKsURL` 与 `PublicKeyFiles` 互斥。错误用 `errors.Join` 合并。`toVerificationOptions` 传递 `AudienceClaims`、`ClientID` 与 `ExtraAudiences`；`toOIDCConfig` 构造 go-oidc 的 `oidc.Config` 时设置 `ClientID`、`SkipIssuerCheck: SkipIssuerVerification`、`SkipClientIDCheck: true` 和 `SupportedSigningAlgs`。其中 `SkipClientIDCheck` 恒为真，因为 audience 校验被移到自定义 verifier 中按 `AudienceClaims` 完成，不使用 go-oidc 默认的单一 `aud` 规则。

### 8. `NewProviderVerifier` 组装

原文件 `pkg/providers/oidc/provider_verifier.go` L102-125：
```go
// NewProviderVerifier constructs a ProviderVerifier from the options given.
func NewProviderVerifier(ctx context.Context, opts ProviderVerifierOptions) (ProviderVerifier, error) {
	if err := opts.validate(); err != nil {
		return nil, fmt.Errorf("invalid provider verifier options: %w", err)
	}

	verifierBuilder, provider, err := getVerifierBuilder(ctx, opts)
	if err != nil {
		return nil, fmt.Errorf("could not get verifier builder: %w", err)
	}
	verifier := NewVerifier(verifierBuilder(opts.toOIDCConfig()), opts.toVerificationOptions())

	if provider == nil {
		// To avoid the possibility of nil pointers, always return an empty provider if discovery didn't occur.
		// Users are expected to check whether discovery was enabled before using the provider.
		provider = &discoveryProvider{}
	}

	return &providerVerifier{
		discoveryEnabled: !opts.SkipDiscovery,
		provider:         provider,
		verifier:         verifier,
	}, nil
}
```

`NewProviderVerifier` 先校验选项，再通过 `getVerifierBuilder` 同时取得构造闭包与（可选的）发现 provider，然后用 `NewVerifier(builder(toOIDCConfig()), toVerificationOptions())` 包装出自定义 verifier。若 `getVerifierBuilder` 返回 nil provider（`SkipDiscovery` 情形），这里用空的 `discoveryProvider{}` 占位，避免后续访问空指针；`discoveryEnabled` 直接由 `!opts.SkipDiscovery` 得出，因此调用方必须先用 `DiscoveryEnabled()` 判断，再读取发现到的端点。

### 9. `getVerifierBuilder` 的发现与非发现分支

原文件 `pkg/providers/oidc/provider_verifier.go` L127-167：
```go
type verifierBuilder func(*oidc.Config) *oidc.IDTokenVerifier

func getVerifierBuilder(ctx context.Context, opts ProviderVerifierOptions) (verifierBuilder, DiscoveryProvider, error) {
	ctx = oidc.ClientContext(ctx, requests.DefaultHTTPClient)

	if opts.SkipDiscovery {
		var keySet oidc.KeySet
		var err error

		if opts.JWKsURL != "" {
			keySet = oidc.NewRemoteKeySet(ctx, opts.JWKsURL)
		} else {
			keySet, err = newKeySetFromStatic(opts.PublicKeyFiles)
			if err != nil {
				return nil, nil, fmt.Errorf("error while parsing public keys: %w", err)
			}
		}
		// Instead of discovering the JWKs URL, it needs to be specified in the opts already
		return newVerifierBuilder(
			opts.IssuerURL,
			keySet,
			opts.SupportedSigningAlgs,
		), nil, nil
	}

	provider, err := NewProvider(ctx, opts.IssuerURL, opts.SkipIssuerVerification)
	if err != nil {
		return nil, nil, fmt.Errorf("error while discovery OIDC configuration: %w", err)
	}

	supportedSigningAlgs, err := intersectSigningAlgs(provider.SupportedSigningAlgs(), opts.SupportedSigningAlgs)
	if err != nil {
		return nil, nil, fmt.Errorf("error while determining supported signing algorithms: %w", err)
	}

	return newVerifierBuilder(
		opts.IssuerURL,
		oidc.NewRemoteKeySet(ctx, provider.Endpoints().JWKsURL),
		supportedSigningAlgs,
	), provider, nil
}
```

函数先把 `requests.DefaultHTTPClient` 注入 context（`oidc.ClientContext`），使 go-oidc 后续的发现与 JWKS 请求都走项目自己的 HTTP 客户端配置。`SkipDiscovery` 为真时：若配置了 `JWKsURL` 就用 `oidc.NewRemoteKeySet(ctx, opts.JWKsURL)`，否则调用 `newKeySetFromStatic(opts.PublicKeyFiles)` 解析静态公钥；该分支不访问发现文档，返回 builder 和 nil provider。启用 discovery 时，先 `NewProvider` 拉取发现文档，再 `intersectSigningAlgs` 合并发现与配置的签名算法，最后用发现的 JWKsURL 创建 `oidc.NewRemoteKeySet`，并把发现 provider 一并返回。

### 10. 签名算法交集 `intersectSigningAlgs`

原文件 `pkg/providers/oidc/provider_verifier.go` L169-197：
```go
// intersectSigningAlgs returns the intersecting list of signing algorithms from the oidc discovery
// and the signing algorithms provided through the options.
func intersectSigningAlgs(discoveredSigningAlgs, configuredSigningAlgs []string) ([]string, error) {
	if len(configuredSigningAlgs) == 0 {
		return discoveredSigningAlgs, nil
	}

	if len(discoveredSigningAlgs) == 0 {
		return configuredSigningAlgs, nil
	}

	discovered := make(map[string]struct{}, len(discoveredSigningAlgs))
	for _, signingAlg := range discoveredSigningAlgs {
		discovered[signingAlg] = struct{}{}
	}

	intersection := make([]string, 0, len(configuredSigningAlgs))
	for _, signingAlg := range configuredSigningAlgs {
		if _, ok := discovered[signingAlg]; ok {
			intersection = append(intersection, signingAlg)
		}
	}

	if len(intersection) == 0 {
		return nil, fmt.Errorf("no supported signing algorithms in common between provider and configuration: discovered=%v, configured=%v", discoveredSigningAlgs, configuredSigningAlgs)
	}

	return intersection, nil
}
```

规则分三种：配置列表为空时直接采用发现列表；发现列表为空时直接采用配置列表；两者都非空时按配置列表顺序保留同时出现在发现集合中的算法，交集为空则返回错误并在错误中列出两侧列表。静态上需要注意两侧都为空的情况会在第一个分支返回空的发现列表，不会触发“无交集”错误，之后 go-oidc 是否采用其内置默认算法取决于库行为，本专题未运行验证。

### 11. 静态公钥解析与 verifier builder

原文件 `pkg/providers/oidc/provider_verifier.go` L199-247：
```go
// GetPublicKeyFromBytes parses a PEM-encoded public key from a byte array
// and returns a crypto.PublicKey object.
func getPublicKeyFromBytes(bytes []byte) (crypto.PublicKey, error) {
	block, _ := pem.Decode(bytes)
	if block == nil {
		return nil, errors.New("failed to parse PEM block containing the public key")
	}
	publicKey, err := x509.ParsePKIXPublicKey(block.Bytes)
	if err != nil {
		return nil, fmt.Errorf("failed to parse public key: %w", err)
	}

	cryptoPublicKey, ok := publicKey.(crypto.PublicKey)
	if !ok {
		return nil, errors.New("failed to cast public key to crypto.PublicKey")
	}

	return cryptoPublicKey, nil
}

// newKeySetFromStatic create a StaticKeySet from a set of files
func newKeySetFromStatic(keys []string) (*oidc.StaticKeySet, error) {
	keySet := []crypto.PublicKey{}
	for _, keyFile := range keys {
		bytes, err := os.ReadFile(keyFile)
		if err != nil {
			return nil, fmt.Errorf("failed to read file: %w", err)
		}

		publicKey, err := getPublicKeyFromBytes(bytes)
		if err != nil {
			return nil, fmt.Errorf("failed to create keys: %w", err)
		}
		keySet = append(keySet, publicKey)
	}

	return &oidc.StaticKeySet{PublicKeys: keySet}, nil
}

// newVerifierBuilder returns a function to create a IDToken verifier from an OIDC config.
func newVerifierBuilder(issuerURL string, keySet oidc.KeySet, supportedSigningAlgs []string) verifierBuilder {
	return func(oidcConfig *oidc.Config) *oidc.IDTokenVerifier {
		if len(supportedSigningAlgs) > 0 {
			oidcConfig.SupportedSigningAlgs = supportedSigningAlgs
		}

		return oidc.NewVerifier(issuerURL, keySet, oidcConfig)
	}
}
```

`getPublicKeyFromBytes` 先用 `pem.Decode` 取 PEM 块（忽略返回的剩余数据），再 `x509.ParsePKIXPublicKey` 解析公钥；`newKeySetFromStatic` 逐个读取 `PublicKeyFiles` 并收集到 `oidc.StaticKeySet`，任何文件读取或解析失败立即报错。`newVerifierBuilder` 返回一个闭包：若 `supportedSigningAlgs` 非空就写入 `oidcConfig.SupportedSigningAlgs`（覆盖 `toOIDCConfig` 中的空列表），再调用 `oidc.NewVerifier(issuerURL, keySet, oidcConfig)`。因此即使跳过 discovery，issuer 与签名算法也都会被绑定进底层 verifier。

### 12. 自定义 `IDTokenVerifier` 与允许 audience 集合

原文件 `pkg/providers/oidc/verifier.go` L16-47：
```go
// idTokenVerifier allows an ID Token to be verified against the issue and provided keys.
type IDTokenVerifier interface {
	Verify(context.Context, string) (*oidc.IDToken, error)
}

// idTokenVerifier Used to verify an ID Token and extends oidc.idTokenVerifier from the underlying oidc library
type idTokenVerifier struct {
	verifier            *oidc.IDTokenVerifier
	verificationOptions IDTokenVerificationOptions
	allowedAudiences    map[string]struct{}
}

// IDTokenVerificationOptions options for the oidc.idTokenVerifier that are required to verify an ID Token
type IDTokenVerificationOptions struct {
	AudienceClaims []string
	ClientID       string
	ExtraAudiences []string
}

// NewVerifier constructs a new idTokenVerifier
func NewVerifier(iv *oidc.IDTokenVerifier, vo IDTokenVerificationOptions) IDTokenVerifier {
	allowedAudiences := make(map[string]struct{})
	allowedAudiences[vo.ClientID] = struct{}{}
	for _, extraAudience := range vo.ExtraAudiences {
		allowedAudiences[extraAudience] = struct{}{}
	}
	return &idTokenVerifier{
		verifier:            iv,
		verificationOptions: vo,
		allowedAudiences:    allowedAudiences,
	}
}
```

自定义 `IDTokenVerifier` 接口只有一个 `Verify(context.Context, string) (*oidc.IDToken, error)` 方法。`idTokenVerifier` 包装底层 `*oidc.IDTokenVerifier`、`IDTokenVerificationOptions` 和预构建的 `allowedAudiences` 集合。`NewVerifier` 会把 `ClientID` 与 `ExtraAudiences` 全部加入允许集合（`ExtraAudiences` 为空集时集合中仍包含 ClientID，尽管启动校验已要求 ClientID 非空）。

### 13. `Verify`：先底层验签再校验 audience

原文件 `pkg/providers/oidc/verifier.go` L49-66：
```go
// Verify verifies incoming ID Token
func (v *idTokenVerifier) Verify(ctx context.Context, rawIDToken string) (*oidc.IDToken, error) {
	token, err := v.verifier.Verify(ctx, rawIDToken)
	if err != nil {
		return nil, fmt.Errorf("failed to verify token: %v", err)
	}

	claims := map[string]interface{}{}
	if err := token.Claims(&claims); err != nil {
		return nil, fmt.Errorf("failed to parse default id_token claims: %v", err)
	}

	if isValidAudience, err := v.verifyAudience(token, claims); !isValidAudience {
		return nil, fmt.Errorf("%w: %w", ErrInvalidAudience, err)
	}

	return token, err
}
```

`Verify` 先调用 go-oidc 的 `Verify` 完成签名、issuer、有效期等检查，失败时包装为 `failed to verify token`；随后把所有 claims 解析到 `map[string]interface{}`，解析失败返回 `failed to parse default id_token claims`。接着调用 `verifyAudience`，不通过时用两个 `%w` 同时包装 `ErrInvalidAudience` 与内层错误，因此回调中的 `errors.Is(err, internaloidc.ErrInvalidAudience)` 能匹配并返回 403。通过后返回底层 `*oidc.IDToken`。

### 14. `verifyAudience` 与类型断言边界

原文件 `pkg/providers/oidc/verifier.go` L68-114：
```go
func (v *idTokenVerifier) verifyAudience(token *oidc.IDToken, claims map[string]interface{}) (bool, error) {
	for _, audienceClaim := range v.verificationOptions.AudienceClaims {
		if audienceClaimValue, audienceClaimExists := claims[audienceClaim]; audienceClaimExists {

			// audience claim value can be either interface{} or []interface{},
			// as per spec `aud` can be either a string or a list of strings
			switch audienceClaimValueType := audienceClaimValue.(type) {
			case []interface{}:
				token.Audience = v.interfaceSliceToString(audienceClaimValue)
			case interface{}:
				token.Audience = []string{audienceClaimValue.(string)}
			default:
				return false, fmt.Errorf("audience claim %s holds unsupported type %T",
					audienceClaim, audienceClaimValueType)
			}

			return v.isValidAudience(audienceClaim, token.Audience, v.allowedAudiences)
		}
	}

	return false, fmt.Errorf("audience claims %v do not exist in claims: %v",
		v.verificationOptions.AudienceClaims, claims)
}

func (v *idTokenVerifier) isValidAudience(claim string, audience []string, allowedAudiences map[string]struct{}) (bool, error) {
	for _, aud := range audience {
		if _, allowedAudienceExists := allowedAudiences[aud]; allowedAudienceExists {
			return true, nil
		}
	}

	return false, fmt.Errorf(
		"audience from claim %s with value %s does not match with any of allowed audiences %v",
		claim, audience, allowedAudiences)
}

func (v *idTokenVerifier) interfaceSliceToString(slice interface{}) []string {
	s := reflect.ValueOf(slice)
	if s.Kind() != reflect.Slice {
		panic(fmt.Sprintf("given a non-slice type %s", s.Kind()))
	}
	var strings []string
	for i := 0; i < s.Len(); i++ {
		strings = append(strings, s.Index(i).Interface().(string))
	}
	return strings
}
```

`verifyAudience` 按 `AudienceClaims` 顺序查找第一个存在于 claims 中的声明；值若为 `[]interface{}` 就逐项转成字符串放入 `token.Audience`，否则走单值分支直接断言为 `string` 并包成单元素切片；然后与 `allowedAudiences` 求交，任一匹配即返回 true。找不到任何声明或都不匹配时返回 false 与错误。静态边界在于：单值分支的 `audienceClaimValue.(string)` 与 `interfaceSliceToString` 中的 `s.Index(i).Interface().(string)` 都是未做 ok 检查的类型断言，当 claim 存在但类型不是字符串（如数字或数组含非字符串元素）时会 panic；此外 `case interface{}` 匹配所有非 slice 类型，使 `default` 分支实际不可达，`audienceClaimValueType` 在类型不匹配时也不会按预期返回错误。

## 三、OIDC Provider 的登录、换取、校验与刷新

### 15. `NewOIDCProvider` 默认值与 scope

原文件 `providers/oidc.go` L26-56：
```go
const oidcDefaultScope = "openid email profile"

// NewOIDCProvider initiates a new OIDCProvider
func NewOIDCProvider(p *ProviderData, opts options.OIDCOptions) *OIDCProvider {
	name := "OpenID Connect"

	if p.ProviderName != "" {
		name = p.ProviderName
	}

	oidcProviderDefaults := providerDefaults{
		name:        name,
		loginURL:    nil,
		redeemURL:   nil,
		profileURL:  nil,
		validateURL: nil,
		scope:       oidcDefaultScope,
	}

	if len(p.AllowedGroups) > 0 {
		oidcProviderDefaults.scope += " groups"
	}

	p.setProviderDefaults(oidcProviderDefaults)
	p.getAuthorizationHeaderFunc = makeOIDCHeader

	return &OIDCProvider{
		ProviderData: p,
		SkipNonce:    ptr.Deref(opts.InsecureSkipNonce, options.DefaultInsecureSkipNonce),
	}
}
```

OIDC 默认 scope 为 `openid email profile`，若配置了 `AllowedGroups` 还会追加 ` groups`。`providerDefaults` 中四个 URL 都是 nil，表示不提供默认端点，`setProviderDefaults` 只在配置为空时覆盖，因此默认必须由 discovery 或显式配置提供 endpoint 与 scope。`getAuthorizationHeaderFunc` 被设为 `makeOIDCHeader`，用于 userinfo/validate 请求的认证头。`SkipNonce` 取 `opts.InsecureSkipNonce` 的指针值，缺省回退 `options.DefaultInsecureSkipNonce`（true），即默认既不向 IdP 发送 nonce 也不校验 ID Token 的 nonce claim。

### 16. `GetLoginURL` 与 nonce/response_mode

原文件 `providers/oidc.go` L60-72：
```go
// GetLoginURL makes the LoginURL with optional nonce support
func (p *OIDCProvider) GetLoginURL(redirectURI, state, nonce string, extraParams url.Values) string {
	if !p.SkipNonce {
		extraParams.Add("nonce", nonce)
	}
	// Response mode should only be set if a non default mode is requested
	if p.AuthRequestResponseMode != "" {
		extraParams.Add("response_mode", p.AuthRequestResponseMode)
	}

	loginURL := makeLoginURL(p.Data(), redirectURI, state, extraParams)
	return loginURL.String()
}
```

仅当 `SkipNonce` 为假时，`GetLoginURL` 才把 nonce 参数加入 `extraParams`；配置了 `AuthRequestResponseMode` 时追加 `response_mode`。最终调用 `makeLoginURL(p.Data(), redirectURI, state, extraParams)` 生成带 `redirect_uri`、`scope`、`client_id`、`response_type=code`、`state` 的授权地址。由于默认 `SkipNonce=true`，默认登录跳转不携带 nonce；开启后回调与后续会话校验阶段会调用 `checkNonce` 校验 ID Token 的 nonce 声明。

### 17. `Redeem` 与 PKCE `code_verifier`

原文件 `providers/oidc.go` L74-102：
```go
// Redeem exchanges the OAuth2 authentication token for an ID token
func (p *OIDCProvider) Redeem(ctx context.Context, redirectURL, code, codeVerifier string) (*sessions.SessionState, error) {
	clientSecret, err := p.GetClientSecret()
	if err != nil {
		return nil, err
	}

	var opts []oauth2.AuthCodeOption
	if codeVerifier != "" {
		opts = append(opts, oauth2.SetAuthURLParam("code_verifier", codeVerifier))
	}

	c := oauth2.Config{
		ClientID:     p.ClientID,
		ClientSecret: clientSecret,
		Endpoint: oauth2.Endpoint{
			TokenURL: p.RedeemURL.String(),
		},
		RedirectURL: redirectURL,
	}

	ctx = oidc.ClientContext(ctx, requests.DefaultHTTPClient)
	token, err := c.Exchange(ctx, code, opts...)
	if err != nil {
		return nil, fmt.Errorf("token exchange failed: %v", err)
	}

	return p.createSession(ctx, token, false)
}
```

`Redeem` 先取 client secret（支持内联或文件来源），若 `codeVerifier` 非空则作为 `code_verifier` 表单参数加入 `oauth2.Config.Exchange`。配置只填 `ClientID`、`ClientSecret`、`TokenURL` 与 `RedirectURL`；调用前通过 `oidc.ClientContext` 注入 `requests.DefaultHTTPClient`，使换取请求遵循项目的 TLS/代理/超时设置。Exchange 失败统一包装为 `token exchange failed`，成功则调用 `createSession(ctx, token, false)`；上游返回的 `error`/`error_description` 不在这一层单独输出。

### 18. `EnrichSession` 与 `ValidateSession`

原文件 `providers/oidc.go` L104-144：
```go
// EnrichSession is called after Redeem to allow providers to enrich session fields
// such as User, Email, Groups with provider specific API calls.
func (p *OIDCProvider) EnrichSession(_ context.Context, s *sessions.SessionState) error {
	// If a mandatory email wasn't set, error at this point.
	if s.Email == "" {
		return errors.New("neither the id_token nor the profileURL set an email")
	}
	return nil
}

// ValidateSession checks that the session's id_token or access_token (when a ValidateURL is configured) is still valid
func (p *OIDCProvider) ValidateSession(ctx context.Context, s *sessions.SessionState) bool {
	ctx = oidc.ClientContext(ctx, requests.DefaultHTTPClient)

	// https://openid.net/specs/openid-connect-core-1_0.html#RefreshTokenResponse
	// The ID Token is optional in the Refresh Token Response
	if s.Refreshed {
		validateEndpointAvailable := p.Data().ValidateURL != nil && p.Data().ValidateURL.String() != ""
		if validateEndpointAvailable && !validateToken(ctx, p, s.AccessToken, makeOIDCHeader(s.AccessToken)) {
			logger.Errorf("access_token validation failed")
			return false
		}
		return true
	}

	if _, err := p.Verifier.Verify(ctx, s.IDToken); err != nil {
		logger.Errorf("id_token verification failed: %v", err)
		return false
	}

	if p.SkipNonce {
		return true
	}

	if err := p.checkNonce(s); err != nil {
		logger.Errorf("nonce verification failed: %v", err)
		return false
	}

	return true
}
```

`EnrichSession` 只检查 `s.Email` 非空，为空返回 `neither the id_token nor the profileURL set an email`，说明 OIDC 会话必须有邮箱。`ValidateSession` 分两条路径：若 `s.Refreshed` 为真（来自刷新令牌流程），只在配置了 `ValidateURL` 时用 `validateToken` 检查 access_token，否则直接返回 true，不再验证 ID Token 与 nonce；未刷新时先调用 `Verifier.Verify(ctx, s.IDToken)`，失败记日志返回 false；`SkipNonce` 为真直接返回 true，否则执行 `checkNonce`，失败记日志返回 false。该函数不判断 `ExpiresOn`/`CreatedAt`，会话过期由中间件层检查。

### 19. 刷新令牌的 OIDC 专用路径

原文件 `providers/oidc.go` L146-209：
```go
// RefreshSession uses the RefreshToken to fetch new Access and ID Tokens
func (p *OIDCProvider) RefreshSession(ctx context.Context, s *sessions.SessionState) (bool, error) {
	if s == nil || s.RefreshToken == "" {
		return false, nil
	}

	ctx = oidc.ClientContext(ctx, requests.DefaultHTTPClient)
	err := p.redeemRefreshToken(ctx, s)
	if err != nil {
		return false, fmt.Errorf("unable to redeem refresh token: %v", err)
	}

	return true, nil
}

// redeemRefreshToken uses a RefreshToken with the RedeemURL to refresh the
// Access Token and (optionally) the ID Token.
// https://openid.net/specs/openid-connect-core-1_0.html#RefreshTokenResponse
func (p *OIDCProvider) redeemRefreshToken(ctx context.Context, s *sessions.SessionState) error {
	clientSecret, err := p.GetClientSecret()
	if err != nil {
		return err
	}

	c := oauth2.Config{
		ClientID:     p.ClientID,
		ClientSecret: clientSecret,
		Endpoint: oauth2.Endpoint{
			TokenURL: p.RedeemURL.String(),
		},
	}
	t := &oauth2.Token{
		RefreshToken: s.RefreshToken,
		Expiry:       time.Now().Add(-time.Hour),
	}
	token, err := c.TokenSource(ctx, t).Token()
	if err != nil {
		return fmt.Errorf("failed to get token: %v", err)
	}

	newSession, err := p.createSession(ctx, token, true)
	if err != nil {
		return fmt.Errorf("unable create new session state from response: %v", err)
	}

	// It's possible that a refresh does not renew the ID Token.
	// If it doesn't, it's probably better to retain the old one.
	if newSession.IDToken != "" {
		s.IDToken = newSession.IDToken
		s.Email = newSession.Email
		s.User = newSession.User
		s.Groups = newSession.Groups
		s.PreferredUsername = newSession.PreferredUsername
		s.AdditionalClaims = newSession.AdditionalClaims
	}

	s.AccessToken = newSession.AccessToken
	s.RefreshToken = newSession.RefreshToken
	s.CreatedAt = newSession.CreatedAt
	s.ExpiresOn = newSession.ExpiresOn
	s.Refreshed = newSession.Refreshed

	return nil
}
```

`RefreshSession` 在 `s` 为 nil 或 `RefreshToken` 为空时返回 `(false, nil)`，中间件会把这种返回值当作“无需刷新且成功”。否则调用 `redeemRefreshToken`：用 `oauth2.Token{RefreshToken, Expiry: now-1h}` 强制 `TokenSource` 立即刷新，失败包装 `unable to redeem refresh token`；`createSession(ctx, token, true)` 允许响应中没有新的 ID Token。若响应带新 ID Token，则用新会话覆盖 `IDToken`、`Email`、`User`、`Groups`、`PreferredUsername`、`AdditionalClaims`；无论有没有新 ID Token，都会覆盖 `AccessToken`、`RefreshToken`、`CreatedAt`、`ExpiresOn` 与 `Refreshed`。刷新失败时中间件会检查错误文本是否包含 `invalid_grant` 或 `invalid_client` 来判断是否致命。

### 20. `createSession` 的 ID Token 强制性与字段填充

原文件 `providers/oidc.go` L239-270：
```go
// createSession takes an oauth2.Token and creates a SessionState from it.
// It alters behavior if called from Redeem vs Refresh
func (p *OIDCProvider) createSession(ctx context.Context, token *oauth2.Token, refresh bool) (*sessions.SessionState, error) {
	_, err := p.verifyIDToken(ctx, token)
	if err != nil {
		switch err {
		case ErrMissingIDToken:
			// IDToken is mandatory in Redeem but optional in Refresh
			if !refresh {
				return nil, errors.New("token response did not contain an id_token")
			}
		default:
			return nil, fmt.Errorf("could not verify id_token: %w", err)
		}
	}

	rawIDToken := getIDToken(token)
	ss, err := p.buildSessionFromClaims(rawIDToken, token.AccessToken)
	if err != nil {
		return nil, err
	}

	ss.AccessToken = token.AccessToken
	ss.RefreshToken = token.RefreshToken
	ss.IDToken = rawIDToken

	ss.CreatedAtNow()
	ss.SetExpiresOn(token.Expiry)
	ss.Refreshed = refresh

	return ss, nil
}
```

`createSession` 先 `verifyIDToken`：若缺 ID Token，非刷新流程返回 `token response did not contain an id_token`，刷新流程则容忍；其他验证错误返回 `could not verify id_token`，因此换取或刷新得到的新 ID Token 总会经过 `Verifier.Verify`。随后用 `buildSessionFromClaims(rawIDToken, accessToken)` 填用户字段，写入 `AccessToken`、`RefreshToken`、`IDToken`，再设置 `CreatedAtNow`、`ExpiresOn`（来自 oauth2 token 的过期时间）和 `Refreshed`。刷新且无新 ID Token 时 `rawIDToken` 为空，`buildSessionFromClaims` 返回空 SessionState，由调用方保留旧字段。

## 四、claims 提取、邮箱验证与 nonce

### 21. `verifyIDToken`

原文件 `providers/provider_data.go` L244-258：
```go
// ****************************************************************************
// These private OIDC helper methods are available to any providers that are
// OIDC compliant
// ****************************************************************************

func (p *ProviderData) verifyIDToken(ctx context.Context, token *oauth2.Token) (*oidc.IDToken, error) {
	rawIDToken := getIDToken(token)
	if strings.TrimSpace(rawIDToken) == "" {
		return nil, ErrMissingIDToken
	}
	if p.Verifier == nil {
		return nil, ErrMissingOIDCVerifier
	}
	return p.Verifier.Verify(ctx, rawIDToken)
}
```

`verifyIDToken` 从 `oauth2.Token` 取出原始 ID Token，`strings.TrimSpace` 后为空返回 `ErrMissingIDToken`；`p.Verifier` 为 nil 返回 `ErrMissingOIDCVerifier`；否则调用 `Verifier.Verify` 完成验签与 audience 校验并返回 `*oidc.IDToken`。这里只判空，未对 JWT 形态做额外检查；nonce 校验不在此函数内，而由调用方在需要时单独执行。

### 22. `buildSessionFromClaims`

原文件 `providers/provider_data.go` L260-281：
```go
// buildSessionFromClaims uses IDToken claims to populate a fresh SessionState
// with non-Token related fields.
func (p *ProviderData) buildSessionFromClaims(rawIDToken, accessToken string) (*sessions.SessionState, error) {
	ss := &sessions.SessionState{}

	if rawIDToken == "" {
		return ss, nil
	}

	extractor, err := p.getClaimExtractor(rawIDToken, accessToken)
	if err != nil {
		return nil, err
	}

	// Use a slice of a struct (vs map) here in case the same claim is used twice
	for _, c := range []struct {
		claim string
		dst   interface{}
	}{
		{p.UserClaim, &ss.User},
		{p.EmailClaim, &ss.Email},
		{p.GroupsClaim, &ss.Groups},
```

`rawIDToken` 为空时直接返回空 `SessionState`。否则先用 `getClaimExtractor(rawIDToken, accessToken)` 构造提取器（内部解析 ID Token payload 并准备 profile URL 与认证头），再按结构体切片顺序调用 `GetClaimInto` 填充 `UserClaim`→`User`、`EmailClaim`→`Email`、`GroupsClaim`→`Groups`。源码注释说明使用切片而不是 map 是为了允许同一个 claim 名赋给多个字段。该节选到 `GroupsClaim` 行为止，后续的 `preferred_username` 与 `AdditionalClaims` 处理未包含在内。

### 23. `email_verified` 的检查语义

原文件 `providers/provider_data.go` L290-311：
```go
	if p.AdditionalClaims != nil {
		p.extractAdditionalClaims(extractor, ss)
	}

	// `email_verified` must be present and explicitly set to `false` to be
	// considered unverified.
	verifyEmail := (p.EmailClaim == options.OIDCEmailClaim) && !p.AllowUnverifiedEmail

	if verifyEmail {
		var verified bool
		exists, err := extractor.GetClaimInto("email_verified", &verified)
		if err != nil {
			return nil, err
		}

		if exists && !verified {
			return nil, fmt.Errorf("%w: email in id_token (%s) isn't verified", ErrEmailNotVerified, ss.Email)
		}
	}

	return ss, nil
}
```

存在 `AdditionalClaims` 配置时先调用 `extractAdditionalClaims`（内部失败只记日志，不影响主流程）。`verifyEmail` 仅当 `EmailClaim == "email"` 且 `AllowUnverifiedEmail` 为假时为真；此时读取 `email_verified` 到 bool，只有该声明存在且值为 false 才返回 `ErrEmailNotVerified` 并带上邮箱。也就是说 `email_verified` 缺失被当作已验证，而 `GetClaimInto` 在类型不匹配时返回错误，字符串等非布尔值会使流程直接报错。若把 `EmailClaim` 改为其他声明，则整个 `email_verified` 检查被跳过，这正是 `--insecure-allow-unverified-email` 之外的另一种降低邮箱保证的配置路径。

### 24. `checkNonce`

原文件 `providers/provider_data.go` L343-358：
```go
// checkNonce compares the session's nonce with the IDToken's nonce claim
func (p *ProviderData) checkNonce(s *sessions.SessionState) error {
	extractor, err := p.getClaimExtractor(s.IDToken, "")
	if err != nil {
		return fmt.Errorf("id_token claims extraction failed: %v", err)
	}
	var nonce string
	if _, err := extractor.GetClaimInto("nonce", &nonce); err != nil {
		return fmt.Errorf("could not extract nonce from ID Token: %v", err)
	}

	if !s.CheckNonce(nonce) {
		return errors.New("id_token nonce claim does not match the session nonce")
	}
	return nil
}
```

`checkNonce` 用 `s.IDToken` 构造 claim extractor 并读取 `nonce` 声明，读取失败返回 `could not extract nonce from ID Token`；随后调用 `s.CheckNonce(nonce)`（即 `encryption.CheckNonce(s.Nonce, nonce)`），不一致返回 `id_token nonce claim does not match the session nonce`。静态上需要注意：当 `nonce` 声明缺失时 `GetClaimInto` 返回 exists=false、err=nil、nonce 为空串，函数会把空串送入比较并得到“不匹配”错误；该路径只在 `SkipNonce=false` 时由 `ValidateSession` 触发。

### 25. `claimExtractor.GetClaim`

原文件 `pkg/providers/util/claim_extractor.go` L58-84：
```go
// GetClaim will return the value claim if it exists.
// It will only return an error if the profile URL needs to be fetched due to
// the claim not being present in the ID Token.
func (c *claimExtractor) GetClaim(claim string) (any, bool, error) {
	if claim == "" {
		return nil, false, nil
	}

	if value := getClaimFrom(claim, c.tokenClaims); value != nil {
		return value, true, nil
	}

	if c.profileClaims == nil {
		profileClaims, err := c.loadProfileClaims()
		if err != nil {
			return nil, false, fmt.Errorf("failed to fetch claims from profile URL: %v", err)
		}

		c.profileClaims = profileClaims
	}

	if value := getClaimFrom(claim, c.profileClaims); value != nil {
		return value, true, nil
	}

	return nil, false, nil
}
```

claim 名为空直接返回 `(nil, false, nil)`。非空时先在 ID Token claims 中查找（`getClaimFrom` 支持单键与点路径），命中即返回；未命中且 `profileClaims` 为 nil 时调用 `loadProfileClaims` 并缓存结果（空对象也会缓存，避免重复请求），请求失败返回带上下文的错误。之后在 profile claims 中查找，仍找不到返回 `(nil, false, nil)`。因此 ID Token 中缺少 claim 不会报错，只有真正需要访问 userinfo 端点且请求失败时才会产生错误。

### 26. `loadProfileClaims` 与 `application/jwt` 处理

原文件 `pkg/providers/util/claim_extractor.go` L86-121：
```go
// loadProfileClaims will fetch the profileURL using the provided headers as
// authentication.
func (c *claimExtractor) loadProfileClaims() (*simplejson.Json, error) {
	if c.profileURL == nil || c.profileURL.String() == "" || c.requestHeaders == nil {
		// When no profileURL is set, we return a non-empty map so that
		// we don't attempt to populate the profile claims again.
		// If there are no headers, the request would be unauthorized so we also skip
		// in this case too.
		return simplejson.New(), nil
	}

	builder := requests.New(c.profileURL.String()).
		WithContext(c.ctx).
		WithHeaders(c.requestHeaders).
		Do()

	// We first check if the result is a JWT token
	// https://openid.net/specs/openid-connect-core-1_0-final.html#UserInfoResponse
	mediaType, _, parseErr := mime.ParseMediaType(builder.Headers().Get("Content-Type"))

	if parseErr == nil && mediaType == "application/jwt" {
		// Decode and use JWT payload as profile claims
		if pl, err := parseJWT(string(builder.Body())); err == nil {
			return simplejson.NewJson(pl)
		}
	}

	// Otherwise, process as normal JSON payload
	claims, err := builder.UnmarshalSimpleJSON()

	if err != nil {
		return nil, fmt.Errorf("error making request to profile URL: %v", err)
	}

	return claims, nil
}
```

当 `profileURL` 为空、字符串为空或 `requestHeaders` 为 nil 时，函数返回空 `simplejson` 对象并缓存，既避免无认证头的请求也避免反复重试。否则以 `requests.New(profileURL).WithContext(ctx).WithHeaders(requestHeaders).Do()` 发起 GET；若响应 `Content-Type` 的 media type 是 `application/jwt`，就调用 `parseJWT` 解出第二段 payload 的 JSON（不验签）；解析失败则继续当作普通 JSON，由 `UnmarshalSimpleJSON` 解析（后者要求状态码 200）。静态上，userinfo 返回 JWT 时其签名不被验证，安全性依赖 TLS 与端点本身可信；OIDC 的请求头由 `makeOIDCHeader` 生成，内容为 `Authorization: Bearer <access_token>` 与 `Accept: application/json`。

### 27. Keycloak OIDC 的角色到组映射

原文件 `providers/keycloak_oidc.go` L16-47：
```go
// KeycloakOIDCProvider creates a Keycloak provider based on OIDCProvider
type KeycloakOIDCProvider struct {
	*OIDCProvider
}

// NewKeycloakOIDCProvider makes a KeycloakOIDCProvider using the ProviderData
func NewKeycloakOIDCProvider(p *ProviderData, opts options.Provider) *KeycloakOIDCProvider {
	p.setProviderDefaults(providerDefaults{
		name: keycloakOIDCProviderName,
	})

	provider := &KeycloakOIDCProvider{
		OIDCProvider: NewOIDCProvider(p, opts.OIDCConfig),
	}

	provider.addAllowedRoles(opts.KeycloakConfig.Roles)
	return provider
}

var _ Provider = (*KeycloakOIDCProvider)(nil)

// addAllowedRoles sets Keycloak roles that are authorized.
// Assumes `SetAllowedGroups` is already called on groups and appends to that
// with `role:` prefixed roles.
func (p *KeycloakOIDCProvider) addAllowedRoles(roles []string) {
	if p.AllowedGroups == nil {
		p.AllowedGroups = make(map[string]struct{})
	}
	for _, role := range roles {
		p.AllowedGroups[formatRole(role)] = struct{}{}
	}
}
```

`KeycloakOIDCProvider` 内嵌 `*OIDCProvider`，默认名为 `Keycloak OIDC`，构造时先设置默认名再调用 `NewOIDCProvider(p, opts.OIDCConfig)` 复用全部 OIDC 登录、换取、校验与刷新流程。随后 `addAllowedRoles` 把 `KeycloakConfig.Roles` 中每个角色以 `role:<role>` 形式追加到 `AllowedGroups`，保留已有组配置。由于角色在放入 `Groups` 时也带 `role:` 前缀，授权匹配时 `allowed-role` 与显式书写 `role:` 前缀的 `allowed-group` 能命中，而普通 groups 声明中的同名值不会与角色混淆。

### 28. `makeLoginURL` 的参数拼装

原文件 `providers/util.go` L37-52：
```go
func makeLoginURL(p *ProviderData, redirectURI, state string, extraParams url.Values) url.URL {
	a := *p.LoginURL
	params, _ := url.ParseQuery(a.RawQuery)
	params.Set("redirect_uri", redirectURI)
	params.Add("scope", p.Scope)
	params.Set("client_id", p.ClientID)
	params.Set("response_type", "code")
	params.Add("state", state)
	for n, p := range extraParams {
		for _, v := range p {
			params.Add(n, v)
		}
	}
	a.RawQuery = params.Encode()
	return a
}
```

`makeLoginURL` 复制 `LoginURL` 并解析其原有 query；`redirect_uri`、`client_id`、`response_type=code` 通过 `Set` 覆盖已有同名参数，`scope` 与 `state` 通过 `Add` 追加（若登录 URL 原本已带同名参数会产生多值），`extraParams` 的每个键的每个值也依次 `Add`。最后 `params.Encode()` 写回 `RawQuery`。因此授权端点原有的固定参数会被保留，而 `LoginURLParams` / 请求 query 覆盖只能追加或替换同名键中的内容，多值参数会原样出现在最终跳转 URL 中。

## 静态观察与未执行声明

- 本篇所有接口、构造分派、discovery 拉取、签名算法交集、audience 校验、令牌换取/刷新与 claim 提取逻辑均来自固定提交 `v7.15.6` 的源码文本；未安装、未编译、未启动 oauth2-proxy，未向任何 IdP 发起 discovery、JWKS、token 或 userinfo 请求，未运行任何测试，全部结论未执行、未实测。
- 静态可见边界：`verifyAudience` 对非字符串 audience 值的类型断言缺少 ok 检查，可能 panic；`loadProfileClaims` 对 `application/jwt` 响应只解 payload 不验签；`InsecureSkipNonce` 默认为 true，默认关闭 nonce 防护；`email_verified` 缺失视为已验证；`UserIDClaim` 默认 `email`；`parseCodeChallengeMethod` 不因发现文档支持 PKCE 而自动启用。以上均未在运行环境复现。
