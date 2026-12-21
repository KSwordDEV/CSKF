# 注释 05：OIDC 联邦、恢复令牌持久化、Courier 投递、CLI 身份命令与默认 Hook 装配

本注释静态阅读固定提交中的联邦与外围支撑子系统：OIDC 的 Claims 模型与声明校验；OIDC 回调中 state、provider、流程类型与连续性容器的校验，以及方法交换后按登录/注册/设置流程分流；OIDC 登录时“按 `provider:subject` 查不到凭证”触发的冲突身份策略（默认拒绝并转入注册、显式合并时仅追加凭证不覆盖 traits）；OIDC 注册时已存在身份的登录回退、Jsonnet 映射构造身份、已验证地址标记与凭证写入；恢复令牌的 HMAC 落库与一次性消费；Courier 的消息分发计数、失败重排与 SMTP/HTTP 两种投递通道；CLI 按文件或 STD_IN 批量导入与按 ID 批量删除身份；以及默认 hook 列表中 `session` 被强制排到最后、Webhook 配置解析与插件注入路径。

固定上游：

- `ory/kratos`，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名位置）：

- `selfservice/strategy/oidc/provider.go`
- `selfservice/strategy/oidc/strategy.go`
- `selfservice/strategy/oidc/strategy_login.go`
- `selfservice/strategy/oidc/strategy_registration.go`
- `identity/credentials_oidc.go`
- `persistence/sql/persister_recovery.go`
- `courier/courier_dispatcher.go`
- `courier/smtp.go`
- `courier/http_channel.go`
- `cmd/identities/import.go`
- `cmd/identities/delete.go`
- `driver/registry_default_hooks.go`

对应主文章节：第 6 章（恢复与验证：验证码、链接、管理端恢复链接与恢复会话）、第 8 章（Hook 体系、Webhook 回写与会话签发/销毁顺序）、第 10 章（OIDC 联邦：回调校验、冲突身份策略、注册映射与设置关联）、第 11 章（Courier、消息队列、模板与投递通道）、第 12 章（管理 CLI、令牌持久化、请求认证与配置默认值）、第 13 章（失败模式、默认配置与检测盲区）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。本注释节选的文件均不含禁用词，无拆段规避。所有判断来自静态阅读，未安装、启动或执行 Kratos、Hydra、Go 工具链、SMTP 服务器或任何脚本。

---

## 1. OIDC Claims 模型与声明校验

原文件 `selfservice/strategy/oidc/provider.go` L54-117：

```go
type Claims struct {
	Issuer            string `json:"iss,omitempty"`
	Subject           string `json:"sub,omitempty"`
	Object            string `json:"oid,omitempty"`
	Name              string `json:"name,omitempty"`
	GivenName         string `json:"given_name,omitempty"`
	FamilyName        string `json:"family_name,omitempty"`
	LastName          string `json:"last_name,omitempty"`
	MiddleName        string `json:"middle_name,omitempty"`
	Nickname          string `json:"nickname,omitempty"`
	PreferredUsername string `json:"preferred_username,omitempty"`
	Profile           string `json:"profile,omitempty"`
	Picture           string `json:"picture,omitempty"`
	Website           string `json:"website,omitempty"`
	Email             string `json:"email,omitempty"`
	// ConvertibleBoolean is used as Apple casually sends the email_verified field as a string.
	EmailVerified       x.ConvertibleBoolean   `json:"email_verified,omitempty"`
	Gender              string                 `json:"gender,omitempty"`
	Birthdate           string                 `json:"birthdate,omitempty"`
	Zoneinfo            string                 `json:"zoneinfo,omitempty"`
	Locale              Locale                 `json:"locale,omitempty"`
	PhoneNumber         string                 `json:"phone_number,omitempty"`
	PhoneNumberVerified bool                   `json:"phone_number_verified,omitempty"`
	UpdatedAt           int64                  `json:"updated_at,omitempty"`
	HD                  string                 `json:"hd,omitempty"`
	Team                string                 `json:"team,omitempty"`
	Nonce               string                 `json:"nonce,omitempty"`
	NonceSupported      bool                   `json:"nonce_supported,omitempty"`
	RawClaims           map[string]interface{} `json:"raw_claims,omitempty"`
}

type Locale string

func (l *Locale) UnmarshalJSON(data []byte) error {
	var linkedInLocale struct {
		Language string `json:"language"`
		Country  string `json:"country"`
	}
	if err := json.Unmarshal(data, &linkedInLocale); err == nil {
		switch {
		case linkedInLocale.Language == "":
			*l = Locale(linkedInLocale.Country)
		case linkedInLocale.Country == "":
			*l = Locale(linkedInLocale.Language)
		default:
			*l = Locale(strings.Join([]string{linkedInLocale.Language, linkedInLocale.Country}, "-"))
		}

		return nil
	}

	return json.Unmarshal(data, (*string)(l))
}

// Validate checks if the claims are valid.
func (c *Claims) Validate() error {
	if c.Subject == "" {
		return errors.WithStack(herodot.ErrUpstreamError.WithReasonf("provider did not return a subject"))
	}
	if c.Issuer == "" {
		return errors.WithStack(herodot.ErrUpstreamError.WithReasonf("issuer not set in claims"))
	}
	return nil
}
```

- `Claims` 结构与标准 OIDC 声明一一对应（L54-83）：`iss`（Issuer）、`sub`（Subject）、`oid`、姓名相关字段、`preferred_username`、`email`、`email_verified`、`phone_number`、`phone_number_verified`、`updated_at`、`hd`（Google 托管域）、`team`、`nonce`、`nonce_supported` 与 `raw_claims` 原始键值表。
- `EmailVerified` 使用 `x.ConvertibleBoolean` 而非原生 `bool`（L70），因为上游注释点明 Apple 会把 `email_verified` 以字符串形式返回；这种宽松反序列化意味着该字段的“真值”语义取决于 `ConvertibleBoolean` 的实现，未归档，存在把字符串 `"false"` 误判的风险点，应结合 Jsonnet 映射结果核查。
- `Locale` 类型带自定义 `UnmarshalJSON`（L87-106）：若输入是 `{language, country}` 对象则拼接为 `language-country` 或取单一字段；否则按普通字符串解析。这兼容了 LinkedIn 风格 locale 与普通 BCP 47 字符串两种上游返回。
- `Validate()` 只检查 `Subject` 与 `Issuer` 非空（L109-117），缺失时返回 `herodot.ErrUpstreamError`（“provider did not return a subject / issuer not set in claims”）。它不校验 `email_verified`、`nonce`、`aud`、`exp` 等声明，声明级别的可信性由各 provider 实现的 `Claims()` 与 OAuth2 库的 ID Token 验证流程负责（这些实现未归档）。
- 注意 `Validate` 的 `Issuer` 非空检查发生在策略层，与 provider 配置中声明的 issuer 是否一致并未在此处比对；跨 issuer 的主体绑定仅由 `provider:subject` 的凭证标识符承担（`OIDCUniqueID`，见 `identity/credentials_oidc.go` L111-113），若更换 provider 配置的 issuer 而保留相同 `provider` ID，旧身份仍按同一 `provider:subject` 命中。
- 紧随其后的 `UpstreamParameters`（L130-151，本段未节选）对可附加到授权 URL 的上游参数做白名单过滤，仅允许 `login_hint`、`hd`、`prompt`、`auth_type`、`acr_values`；这五个参数可影响上游登录/账号选择或组织域限制，检测上属于“登录请求侧输入”的一部分。

## 2. OIDC 回调校验：state、provider 与流程、连续性容器

原文件 `selfservice/strategy/oidc/strategy.go` L342-411：

```go
func (s *Strategy) ValidateCallback(w http.ResponseWriter, r *http.Request) (flow.Flow, *oidcv1.State, *AuthCodeContainer, error) {
	var (
		codeParam  = cmp.Or(r.URL.Query().Get("code"), r.URL.Query().Get("authCode"))
		stateParam = r.URL.Query().Get("state")
		errorParam = r.URL.Query().Get("error")
	)

	if stateParam == "" {
		return nil, nil, nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the OpenID Provider did not return the state query parameter.`))
	}
	state, err := DecryptState(r.Context(), s.d.Cipher(r.Context()), stateParam)
	if err != nil {
		return nil, nil, nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the state parameter is invalid.`))
	}

	if providerFromURL := r.PathValue("provider"); providerFromURL != "" {
		// We're serving an OIDC callback URL with provider in the URL.
		if state.ProviderId == "" {
			// provider in URL, but not in state: compatiblity mode, remove this fallback later
			state.ProviderId = providerFromURL
		} else if state.ProviderId != providerFromURL {
			// provider in state, but URL with different provider -> something's fishy
			return nil, nil, nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow: provider mismatch between internal state and URL.`))
		}
	}
	if state.ProviderId == "" {
		// weird: provider neither in the state nor in the URL
		return nil, nil, nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow: provider could not be retrieved from state nor URL.`))
	}

	f, err := s.validateFlow(r.Context(), r, uuid.FromBytesOrNil(state.FlowId), state.FlowKind)
	if err != nil {
		return nil, state, nil, err
	}

	tokenCode, hasSessionTokenCode, err := s.d.SessionTokenExchangePersister().CodeForFlow(r.Context(), f.GetID())
	if err != nil {
		return nil, state, nil, err
	}

	cntnr := AuthCodeContainer{}
	if f.GetType() == flow.TypeBrowser || !hasSessionTokenCode {
		if _, err := s.d.ContinuityManager().Continue(r.Context(), w, r, sessionName,
			continuity.WithPayload(&cntnr),
			continuity.WithExpireInsteadOfDelete(time.Minute),
		); err != nil {
			return nil, state, nil, err
		}
		if stateParam != cntnr.State {
			return nil, state, &cntnr, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the query state parameter does not match the state parameter from the session cookie.`))
		}
	} else {
		// We need to validate the tokenCode here
		if !codeMatches(state, tokenCode.InitCode) {
			return nil, state, &cntnr, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the query state parameter does not match the state parameter from the code.`))
		}
		cntnr.State = stateParam
		cntnr.FlowID = uuid.FromBytesOrNil(state.FlowId).String()
	}

	if errorParam != "" {
		return f, state, &cntnr, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the OpenID Provider returned error "%s": %s`, r.URL.Query().Get("error"), r.URL.Query().Get("error_description")))
	}

	if codeParam == "" {
		return f, state, &cntnr, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to complete OpenID Connect flow because the OpenID Provider did not return the code query parameter.`))
	}

	return f, state, &cntnr, nil
}
```

- 回调参数来自查询串（L344-347）：`code`（兼容旧参数 `authCode`）、`state`、`error` 与后续说明中的 `error_description`。
- `state` 缺失直接 400（L349-351）；`state` 用 `DecryptState(..., s.d.Cipher(ctx), stateParam)` 解密，失败返回 400 “state parameter is invalid”（L352-355）。因此回调依赖开启加密 cipher（默认配置为 `noop`，见 `driver/config/config.go` L49-53 的默认值，配置检查见注释 04）。
- 若回调 URL 路径带 `{provider}`（`r.PathValue("provider")`），与 state 内的 `ProviderId` 比对：state 为空时兼容旧模式直接采用 URL 中的 provider；二者不一致返回 400 “provider mismatch between internal state and URL”；两处都取不到 provider 返回 400（L357-370）。这是对“拿另一个 provider 的 state 重放到当前回调路径”的防线。
- `validateFlow`（L299-340，未节选，见本文件）按 `state.FlowKind` 取对应持久层流程：登录流程取 `LoginFlowPersister`，注册取 `RegistrationFlowPersister`，设置取 `SettingsFlowPersister` 并额外 `SessionManager().FetchFromRequest(ctx, r)` 后调用 `sf.Valid(sess)`；未知 kind 则依次尝试三种类型做向后兼容回退。
- `SessionTokenExchangePersister().CodeForFlow(ctx, f.GetID())` 查找该流程是否已有会话令牌交换码（L377-380）。浏览器流程（`f.GetType() == flow.TypeBrowser`）或没有交换码的 API 流程，必须走连续性 cookie：`ContinuityManager().Continue(ctx, w, r, sessionName, ...)` 读取 `AuthCodeContainer`，并要求 `stateParam == cntnr.State`，同时设置 `WithExpireInsteadOfDelete(time.Minute)` 让容器短暂保留（L383-392）。这意味着浏览器回调的 CSRF/防重放绑定依赖 `ory_kratos_continuity` cookie（`continuity/manager_cookie.go` L24-29），没有该 cookie 或 state 不匹配即 400。
- 有会话令牌交换码的 API 流程不依赖连续性 cookie，而是要求 `codeMatches(state, tokenCode.InitCode)`，随后将 `cntnr.State = stateParam`、`cntnr.FlowID = flowID`（L393-399）；这条路径对应原生/API 客户端以 `session_token_exchange_code` 关联发起流程与回调（持久层实现未归档）。
- 之后才检查上游返回的 `error`（返回 400，带上 `error` 与 `error_description`）与 `code` 缺失（返回 400）（L402-408）。可见即便上游返回 `error`，也要先通过 state/provider/流程/连续性校验才被解释，避免未经验证的回调被用来探测流程或写入错误响应。
- 返回值为流程对象、解密后的 state、连续性容器与错误；返回值中的 `state.ProviderId` 会在 `HandleCallback` 的错误处理中被直接使用（L468、`HandleError(..., state.ProviderId, ...)`），说明 state 一旦通过解密即被视为可信。

## 3. OIDC 回调处理：换 token、claims 校验与按流程分流

原文件 `selfservice/strategy/oidc/strategy.go` L454-601：

```go
func (s *Strategy) HandleCallback(w http.ResponseWriter, r *http.Request) {
	var (
		code = cmp.Or(r.URL.Query().Get("code"), r.URL.Query().Get("authCode"))
		err  error
	)

	ctx := r.Context()
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "strategy.oidc.HandleCallback")
	defer otelx.End(span, &err)
	r = r.WithContext(ctx)

	req, state, cntnr, err := s.ValidateCallback(w, r)
	if err != nil {
		if req != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
		} else {
			s.d.SelfServiceErrorManager().Forward(ctx, w, r, s.HandleError(ctx, w, r, nil, "", nil, err))
		}
		return
	}

	if authenticated, err := s.alreadyAuthenticated(ctx, w, r, req); err != nil {
		s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
	} else if authenticated {
		return
	}

	provider, err := s.Provider(ctx, state.ProviderId)
	if err != nil {
		s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
		return
	}

	var claims *Claims
	var et *identity.CredentialsOIDCEncryptedTokens
	switch p := provider.(type) {
	case OAuth2Provider:
		t0 := time.Now()
		token, err := s.exchangeCode(ctx, p, code, PKCEVerifier(state))
		reqlog.AccumulateExternalLatency(ctx, time.Since(t0))
		if err != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
			return
		}

		et, err = s.encryptOAuth2Tokens(ctx, token)
		if err != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
			return
		}

		t0 = time.Now()
		claims, err = p.Claims(ctx, token, r.URL.Query())
		reqlog.AccumulateExternalLatency(ctx, time.Since(t0))
		if err != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
			return
		}
	case OAuth1Provider:
		t0 := time.Now()
		token, err := p.ExchangeToken(ctx, r)
		reqlog.AccumulateExternalLatency(ctx, time.Since(t0))
		if err != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
			return
		}

		t0 = time.Now()
		claims, err = p.Claims(ctx, token)
		reqlog.AccumulateExternalLatency(ctx, time.Since(t0))
		if err != nil {
			s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
			return
		}
	}

	if err = claims.Validate(); err != nil {
		s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, err))
		return
	}

	span.SetAttributes(attribute.StringSlice("claims", slices.Collect(maps.Keys(claims.RawClaims))))

	switch a := req.(type) {
	case *login.Flow:
		a.Active = s.ID()
		a.TransientPayload = cntnr.TransientPayload
		// For API/native flows, the continuity cookie is not available so
		// cntnr.TransientPayload is empty. Fall back to the value persisted
		// in InternalContext during Login().
		if len(a.TransientPayload) == 0 {
			if tp := gjson.GetBytes(a.GetInternalContext(), "transient_payload"); tp.Exists() {
				a.TransientPayload = json.RawMessage(tp.Raw)
			}
		}
		a.IdentitySchema = cntnr.IdentitySchema
		if ff, err := s.ProcessLogin(ctx, w, r, a, et, claims, provider, cntnr); err != nil {
			if errors.Is(err, flow.ErrCompletedByStrategy) {
				return
			}
			if ff != nil {
				s.forwardError(ctx, w, r, ff, err)
				return
			}
			s.forwardError(ctx, w, r, a, err)
		}
		return
	case *registration.Flow:
		a.Active = s.ID()
		a.TransientPayload = cntnr.TransientPayload
		// For API/native flows, the continuity cookie is not available so
		// cntnr.TransientPayload is empty. Fall back to the value persisted
		// in InternalContext during Register().
		if len(a.TransientPayload) == 0 {
			if tp := gjson.GetBytes(a.GetInternalContext(), "transient_payload"); tp.Exists() {
				a.TransientPayload = json.RawMessage(tp.Raw)
			}
		}
		a.IdentitySchema = cntnr.IdentitySchema
		if ff, err := s.processRegistration(ctx, w, r, a, et, claims, provider, cntnr); errors.Is(err, flow.ErrCompletedByStrategy) {
			return
		} else if err != nil {
			if ff != nil {
				s.forwardError(ctx, w, r, ff, err)
				return
			}
			s.forwardError(ctx, w, r, a, err)
		}
		return
	case *settings.Flow:
		a.Active = sqlxx.NullString(s.ID())
		a.TransientPayload = cntnr.TransientPayload
		sess, err := s.d.SessionManager().FetchFromRequest(ctx, r)
		if err != nil {
			s.forwardError(ctx, w, r, a, s.HandleError(ctx, w, r, a, state.ProviderId, nil, err))
			return
		}
		if err := s.linkProvider(ctx, w, r, &settings.UpdateContext{Session: sess, Flow: a}, et, claims, provider); err != nil {
			s.forwardError(ctx, w, r, a, s.HandleError(ctx, w, r, a, state.ProviderId, nil, err))
			return
		}
		return
	default:
		s.forwardError(ctx, w, r, req, s.HandleError(ctx, w, r, req, state.ProviderId, nil, errors.WithStack(x.PseudoPanic.
			WithDetailf("cause", "Unexpected type in OpenID Connect flow: %T", a))))
		return
	}
}
```

- `HandleCallback` 先调 `ValidateCallback`（L465-473）；失败时若已知道流程（`req != nil`）走 `forwardError`，否则走 `SelfServiceErrorManager().Forward` 并调用 `HandleError`。`alreadyAuthenticated`（L475-479，未节选）在已登录场景做短路处理，其细节需结合未归档的该函数判断。
- `s.Provider(ctx, state.ProviderId)` 解析 provider（L481-485）；按 provider 类型分支：OAuth2 用 `exchangeCode(ctx, p, code, PKCEVerifier(state))` 换 token（PKCE 校验器来自 state），把上游延迟累计到 `reqlog.AccumulateExternalLatency`；用 `encryptOAuth2Tokens` 加密 token 得到 `*identity.CredentialsOIDCEncryptedTokens`，再调用 `p.Claims(ctx, token, r.URL.Query())`（L490-511）。OAuth1 路径为 `ExchangeToken` + `Claims`（L512-527）。两条路径的换 token 与取 claims 耗时都单独打点，便于区分上游延迟与本地处理延迟。
- `claims.Validate()`（L530-533）再次确认 `sub` 与 `iss` 非空；`span.SetAttributes(attribute.StringSlice("claims", ...))` 只把 `claims.RawClaims` 的键名写入 trace 属性，不写值（L535）。但注意 `newIdentityFromClaims` 的 Debug 日志含 `WithSensitiveField("oidc_claims", claims)` 与 `mapper_jsonnet_output`（见第 5 节 L441-446），敏感值在 Debug 日志中的落盘风险取决于日志级别与脱敏配置。
- 随后按流程类型分流（L537-600）：共享处理是设置 `Active = s.ID()`（设置流程为 `sqlxx.NullString`）与 `TransientPayload = cntnr.TransientPayload`；当 `TransientPayload` 为空（API/native 流程没有连续性 cookie）时，从流程 `InternalContext` 的 `transient_payload` 键回退读取。这个回退使 API 流程里 `transient_payload` 能跨越“发起→回调”完整保留。
- 登录流程（L538-560）：设置 `IdentitySchema = cntnr.IdentitySchema` 后调用 `ProcessLogin`；若返回 `flow.ErrCompletedByStrategy` 视为已完成并直接返回，否则错误交由 `forwardError`。这意味着 `ProcessLogin` 内部若因冲突策略进入注册，也通过该错误/流程返回值向调用方表达“已由策略完成”。
- 注册流程（L561-582）：同样设置 `TransientPayload` 与 `IdentitySchema`，调用 `processRegistration`，错误处理模式与登录一致。
- 设置流程（L583-595）：用 `FetchFromRequest` 取当前会话（要求已登录），然后调用 `linkProvider(ctx, w, r, &settings.UpdateContext{Session: sess, Flow: a}, et, claims, provider)` 把 OIDC 凭证关联到当前身份；该函数内部的特权会话检查与“禁止解绑最后一个第一因素”见注释 02 中已归档的 `oidc/strategy_settings.go` 引用（该文件不在本注释原文件列表内，本注释不节选）。
- 其它类型走 `x.PseudoPanic`（L596-599），属于不应发生的类型错误。整个回调失败都经 `s.HandleError` 统一转换为错误响应；`forwardError` 可能带流程 UI 或重定向，具体行为未归档。

## 4. OIDC 登录：冲突身份策略与凭证匹配

原文件 `selfservice/strategy/oidc/strategy_login.go` L101-159：

```go
func (s *Strategy) handleConflictingIdentity(ctx context.Context, loginFlow *login.Flow, token *identity.CredentialsOIDCEncryptedTokens, claims *Claims, provider Provider, container *AuthCodeContainer) (verdict ConflictingIdentityVerdict, id *identity.Identity, credentials *identity.Credentials, err error) {
	if s.conflictingIdentityPolicy == nil {
		return ConflictingIdentityVerdictReject, nil, nil, nil
	}

	// Find out if there is a conflicting identity
	newIdentity, va, err := s.newIdentityFromClaims(ctx, claims, provider, container, loginFlow.IdentitySchema)
	if err != nil {
		return ConflictingIdentityVerdictReject, nil, nil, nil
	}

	// Validate the identity itself
	// We ignore the error here because the claims may not fulfil the requirements
	// of the identity schema.
	//
	// However, this is not a problem because the identity will be merged with the existing
	// identity and the existing identity will be updated with the new credentials, but not any traits.
	//
	// We do need the validation step however, to "hydrate" the verifiable address of the user, which is then
	// used in subsequent calls to match the existing with the new identity.
	_ = s.d.IdentityValidator().Validate(ctx, newIdentity)

	for n := range newIdentity.VerifiableAddresses {
		verifiable := &newIdentity.VerifiableAddresses[n]
		for _, verified := range va {
			if verifiable.Via == verified.Via && verifiable.Value == verified.Value {
				verifiable.Status = identity.VerifiableAddressStatusCompleted
				verifiable.Verified = true
				t := sqlxx.NullTime(time.Now().UTC().Round(time.Second))
				verifiable.VerifiedAt = &t
			}
		}
	}

	creds, err := identity.NewOIDCLikeCredentials(token, s.ID(), provider.Config().ID, claims.Subject, provider.Config().OrganizationID)
	if err != nil {
		return ConflictingIdentityVerdictUnknown, nil, nil, err
	}

	newIdentity.SetCredentials(s.ID(), *creds)

	existingIdentity, _, _, err := s.d.IdentityManager().ConflictingIdentity(ctx, newIdentity)
	if err != nil {
		return ConflictingIdentityVerdictReject, nil, nil, nil
	}

	verdict = s.conflictingIdentityPolicy(ctx, existingIdentity, newIdentity, provider, claims)
	if verdict == ConflictingIdentityVerdictMerge {
		if err = existingIdentity.MergeOIDCCredentials(s.ID(), *creds); err != nil {
			return ConflictingIdentityVerdictUnknown, nil, nil, err
		}

		if err = s.d.PrivilegedIdentityPool().UpdateIdentity(ctx, existingIdentity); err != nil {
			return ConflictingIdentityVerdictUnknown, nil, nil, err
		}
	}

	return verdict, existingIdentity, creds, nil
}
```

- `handleConflictingIdentity` 只在配置了 `conflictingIdentityPolicy` 时生效；策略为 nil 时直接返回 `ConflictingIdentityVerdictReject`（L102-104）。这对应“未配置/默认”情形：任何按 `provider:subject` 找不到凭证的 OIDC 回调都不会自动合并到已有身份。
- 冲突判定用 `newIdentityFromClaims` 从 claims 构造“候选新身份”，再用 `IdentityValidator().Validate` 校验：这里忽略校验错误（L121），原因写在注释中——校验的作用是“水合”可验证地址，以便随后按可验证地址与已有身份匹配，而不是要求 claims 满足 schema 的 traits 约束；后续若合并，只追加凭证、不写入 traits（L113-120）。
- 构造新身份后遍历其 `VerifiableAddresses`，把来自 claims/映射且被上游标记为已验证的地址（`va`）置为 `VerifiableAddressStatusCompleted`、`Verified=true`、`VerifiedAt=now(UTC, 秒级)`（L123-133）。这决定了冲突合并时地址验证状态的可信来源是 Jsonnet 映射输出中的已验证地址列表。
- 用 `identity.NewOIDCLikeCredentials(token, s.ID(), provider.Config().ID, claims.Subject, provider.Config().OrganizationID)` 生成凭证（L135-138）：标识符为 `provider:subject`，配置内含加密后的 OIDC token、provider、subject、organization（见 `identity/credentials_oidc.go` L70-101，本文件未节选但已归档）。
- `SetCredentials(s.ID(), *creds)` 后调用 `IdentityManager().ConflictingIdentity(ctx, newIdentity)`（L140-145）寻找冲突的已有身份；`ConflictingIdentity` 的查找顺序“凭证标识符→可验证地址→恢复地址”见注释 01（`identity/manager.go` L103-157）。
- 只有策略返回 `ConflictingIdentityVerdictMerge` 时才执行 `existingIdentity.MergeOIDCCredentials(s.ID(), *creds)` 并 `UpdateIdentity` 持久化（L147-156）；其它判决不写库，直接返回判决与已有身份。返回 `ConflictingIdentityVerdictUnknown` 或持久化错误时调用方会按错误处理。
- 检测视角：一次 OIDC 登录在 `provider:subject` 未命中时，是否最终给某个已有身份新增 OIDC 凭证，完全取决于部署方注入的 `conflictingIdentityPolicy` 函数；默认策略拒绝（见下节 `ProcessLogin` 行为）。

原文件 `selfservice/strategy/oidc/strategy_login.go` L161-258：

```go
func (s *Strategy) ProcessLogin(ctx context.Context, w http.ResponseWriter, r *http.Request, loginFlow *login.Flow, token *identity.CredentialsOIDCEncryptedTokens, claims *Claims, provider Provider, container *AuthCodeContainer) (_ *registration.Flow, err error) {
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.strategy.oidc.Strategy.processLogin")
	defer otelx.End(span, &err)

	i, c, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, s.ID(), identity.OIDCUniqueID(provider.Config().ID, claims.Subject))
	if err != nil {
		if errors.Is(err, sqlcon.ErrNoRows) {
			var verdict ConflictingIdentityVerdict
			verdict, i, c, err = s.handleConflictingIdentity(ctx, loginFlow, token, claims, provider, container)
			switch verdict {
			case ConflictingIdentityVerdictMerge:
				// Do nothing
			case ConflictingIdentityVerdictReject:
				// If no account was found we're "manually" creating a new registration flow and redirecting the browser
				// to that endpoint.

				// That will execute the "pre registration" hook which allows to e.g. disallow this request. The registration
				// ui however will NOT be shown, instead the user is directly redirected to the auth path. That should then
				// do a silent re-request. While this might be a bit excessive from a network perspective it should usually
				// happen without any downsides to user experience as the flow has already been authorized and should
				// not need additional consent/login.

				// This is kinda hacky but the only way to ensure seamless login/registration flows when using OIDC.
				s.d.
					Logger().
					WithField("provider", provider.Config().ID).
					WithField("subject", claims.Subject).
					Debug("Received successful OpenID Connect callback but user is not registered. Re-initializing registration flow now.")

				// If return_to was set before, we need to preserve it.
				var opts []registration.FlowOption
				if len(loginFlow.ReturnTo) > 0 {
					opts = append(opts, registration.WithFlowReturnTo(loginFlow.ReturnTo))
				}

				if loginFlow.OAuth2LoginChallenge.String() != "" {
					opts = append(opts, registration.WithFlowOAuth2LoginChallenge(loginFlow.OAuth2LoginChallenge.String()))
				}

				registrationFlow, err := s.d.RegistrationHandler().NewRegistrationFlow(w, r, loginFlow.Type, opts...)
				if err != nil {
					return nil, s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, err)
				}

				err = s.d.SessionTokenExchangePersister().MoveToNewFlow(ctx, loginFlow.ID, registrationFlow.ID)
				if err != nil {
					return nil, s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, err)
				}

				registrationFlow.OrganizationID = loginFlow.OrganizationID
				registrationFlow.IDToken = loginFlow.IDToken
				registrationFlow.RawIDTokenNonce = loginFlow.RawIDTokenNonce
				registrationFlow.TransientPayload = loginFlow.TransientPayload
				registrationFlow.Active = s.ID()
				registrationFlow.IdentitySchema = loginFlow.IdentitySchema

				// We are converting the flow here, but want to retain the original request URL.
				registrationFlow.RequestURL = loginFlow.RequestURL

				if _, err := s.processRegistration(ctx, w, r, registrationFlow, token, claims, provider, container); err != nil {
					return registrationFlow, err
				}

				return nil, nil
			case ConflictingIdentityVerdictUnknown:
				fallthrough
			default:
				// This should never happen if err == nil, but just for safety:
				if err != nil {
					return nil, err
				}
				return nil, errors.WithStack(herodot.ErrInternalServerError.WithReason("The OpenID Connect identity merge policy returned an unknown verdict without other error details, which prevents the sign up from completing. Please report this as a bug."))
			}

		} else {
			return nil, s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, err)
		}
	}

	var oidcCredentials identity.CredentialsOIDC
	if err := json.NewDecoder(bytes.NewBuffer(c.Config)).Decode(&oidcCredentials); err != nil {
		return nil, s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("The OpenID Connect credentials could not be decoded properly").WithDebug(err.Error())), i.ID))
	}

	sess := session.NewInactiveSession()
	sess.CompletedLoginForWithProvider(s.ID(), identity.AuthenticatorAssuranceLevel1, provider.Config().ID, provider.Config().OrganizationID)

	for _, c := range oidcCredentials.Providers {
		if c.Subject == claims.Subject && c.Provider == provider.Config().ID {
			if err = s.d.LoginHookExecutor().PostLoginHook(w, r, node.OpenIDConnectGroup, loginFlow, i, sess, provider.Config().ID); err != nil {
				return nil, x.WrapWithIdentityIDError(s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, err), i.ID)
			}
			return nil, nil
		}
	}

	return nil, s.HandleError(ctx, w, r, loginFlow, provider.Config().ID, nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Unable to find matching OpenID Connect credentials.").WithDebugf(`Unable to find credentials that match the given provider "%s" and subject "%s".`, provider.Config().ID, claims.Subject)), i.ID))
}
```

- `ProcessLogin` 首先用 `FindByCredentialsIdentifier(ctx, s.ID(), identity.OIDCUniqueID(provider.Config().ID, claims.Subject))` 精确查找身份（L165）。`OIDCUniqueID` 为 `fmt.Sprintf("%s:%s", provider, subject)`（`identity/credentials_oidc.go` L111-113），以明文拼接触发 `identity.credentials.identifier` 的唯一性约束。
- 查不到（`sqlcon.ErrNoRows`）时调用 `handleConflictingIdentity`（L167-169）；判决为 `Merge` 时什么也不做，继续走后续登录；判决为 `Reject` 时“手动”新建注册流程：保留原登录流程的 `ReturnTo` 与 Hydra 的 `OAuth2LoginChallenge`（L191-198），调用 `RegistrationHandler().NewRegistrationFlow`、`SessionTokenExchangePersister().MoveToNewFlow` 把登录流程的交换码迁移到新注册流程，并复制 `OrganizationID`、`IDToken`、`RawIDTokenNonce`、`TransientPayload`、`Active`、`IdentitySchema` 与原始 `RequestURL`（L200-218），随即调用 `processRegistration` 完成注册/登录（L220-222）。这条路径让“OIDC 登录但未注册”的用户在同一个回调里无缝转为注册，不展示注册 UI，注释也承认这是“hacky”的做法。
- `MoveToNewFlow` 是否使旧登录流程的交换码失效、未归档；但它把交换码关联到新流程 ID 是防止同一回调被重复用于另一个流程的关键步骤，属于检测上应关注的“流程转换”日志点。
- 其它查询错误直接返回 `HandleError`（L235-237）；`ConflictingIdentityVerdictUnknown` 或未知判决走 500 “returned an unknown verdict”（L225-233）。
- 找到身份后，把 `c.Config` 解码为 `identity.CredentialsOIDC`（L240-243），失败返回 500 并包裹身份 ID；然后 `session.NewInactiveSession()` 并 `CompletedLoginForWithProvider(s.ID(), identity.AuthenticatorAssuranceLevel1, provider.Config().ID, provider.Config().OrganizationID)`（L245-246）——OIDC 登录固定记为 AAL1 并写入 AMR 的 OIDC 方法与 provider/organization。
- 循环 `oidcCredentials.Providers`，找到 `Subject == claims.Subject && Provider == provider.Config().ID` 的条目才调用 `PostLoginHook(w, r, node.OpenIDConnectGroup, loginFlow, i, sess, provider.Config().ID)`（L248-255）。若凭证 JSON 中找不到匹配条目则返回 500 “Unable to find matching OpenID Connect credentials.”（L257）：这说明身份是按标识符找到的，但仍要求存储的凭证配置中确有对应 provider+subject 条目，避免标识符与配置不一致时被放行。
- `PostLoginHook` 继而执行登录后 hook（会话激活、AAL 检查、签发 cookie/token 等，见注释 03）。因此一次完整 OIDC 登录的检测链可串成：回调 `ValidateCallback` → claims 校验 → `FindByCredentialsIdentifier`（命中或转注册/合并）→ 凭证匹配 → `PostLoginHook` → 会话事件。

## 5. OIDC 注册：已注册回退、Jsonnet 映射与地址验证

原文件 `selfservice/strategy/oidc/strategy_registration.go` L322-448：

```go
func (s *Strategy) processRegistration(ctx context.Context, w http.ResponseWriter, r *http.Request, rf *registration.Flow, token *identity.CredentialsOIDCEncryptedTokens, claims *Claims, provider Provider, container *AuthCodeContainer) (_ *login.Flow, err error) {
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.strategy.oidc.Strategy.processRegistration")
	defer otelx.End(span, &err)

	if _, _, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, s.ID(), identity.OIDCUniqueID(provider.Config().ID, claims.Subject)); err == nil {
		// If the identity already exists, we should perform the login flow instead.

		// That will execute the "pre registration" hook which allows to e.g. disallow this flow. The registration
		// ui however will NOT be shown, instead the user is directly redirected to the auth path. That should then
		// do a silent re-request. While this might be a bit excessive from a network perspective it should usually
		// happen without any downsides to user experience as the request has already been authorized and should
		// not need additional consent/login.

		// This is kinda hacky but the only way to ensure seamless login/registration flows when using OIDC.
		s.d.Logger().WithRequest(r).WithField("Provider", provider.Config().ID).
			WithField("subject", claims.Subject).
			Debug("Received successful OpenID Connect callback but user is already registered. Re-initializing login flow now.")

		lf, err := s.registrationToLogin(ctx, w, r, rf)
		if err != nil {
			return nil, s.HandleError(ctx, w, r, rf, provider.Config().ID, nil, err)
		}

		if _, err := s.ProcessLogin(ctx, w, r, lf, token, claims, provider, container); err != nil {
			return lf, s.HandleError(ctx, w, r, rf, provider.Config().ID, nil, err)
		}

		return nil, nil
	}

	i, va, err := s.newIdentityFromClaims(ctx, claims, provider, container, rf.IdentitySchema)
	if err != nil {
		return nil, s.HandleError(ctx, w, r, rf, provider.Config().ID, nil, err)
	}

	// Validate the identity itself
	if err := s.d.IdentityValidator().Validate(ctx, i); err != nil {
		return nil, s.HandleError(ctx, w, r, rf, provider.Config().ID, i.Traits, err)
	}

	for n := range i.VerifiableAddresses {
		verifiable := &i.VerifiableAddresses[n]
		for _, verified := range va {
			if verifiable.Via == verified.Via && verifiable.Value == verified.Value {
				verifiable.Status = identity.VerifiableAddressStatusCompleted
				verifiable.Verified = true
				t := sqlxx.NullTime(time.Now().UTC().Round(time.Second))
				verifiable.VerifiedAt = &t
			}
		}
	}

	creds, err := identity.NewOIDCLikeCredentials(token, s.ID(), provider.Config().ID, claims.Subject, provider.Config().OrganizationID)
	if err != nil {
		return nil, s.HandleError(ctx, w, r, rf, provider.Config().ID, i.Traits, err)
	}

	i.SetCredentials(s.ID(), *creds)
	if err := s.d.RegistrationExecutor().PostRegistrationHook(w, r, s.ID(), provider.Config().ID, provider.Config().OrganizationID, rf, i); err != nil {
		return nil, s.HandleError(ctx, w, r, rf, provider.Config().ID, i.Traits, err)
	}

	return nil, nil
}

func (s *Strategy) newIdentityFromClaims(ctx context.Context, claims *Claims, provider Provider, container *AuthCodeContainer, schema flow.IdentitySchema) (_ *identity.Identity, _ []VerifiedAddress, err error) {
	fetch := fetcher.NewFetcher(fetcher.WithClient(s.d.HTTPClient(ctx)), fetcher.WithCache(jsonnetCache, 60*time.Minute))
	jsonnetSnippet, err := fetch.FetchContext(ctx, provider.Config().Mapper)
	if err != nil {
		return nil, nil, err
	}

	var jsonClaims bytes.Buffer
	var evaluated string
	if err = json.NewEncoder(&jsonClaims).Encode(claims); err != nil {
		return nil, nil, err
	}

	defer func() {
		if err != nil {
			trace.SpanFromContext(ctx).AddEvent(events.NewJsonnetMappingFailed(
				ctx, err, jsonClaims.Bytes(), evaluated, provider.Config().Provider, s.ID().String(),
			))
		}
	}()

	vm, err := s.d.JsonnetVM(ctx)
	if err != nil {
		return nil, nil, err
	}

	vm.ExtCode("claims", jsonClaims.String())
	evaluated, err = vm.EvaluateAnonymousSnippet(provider.Config().Mapper, jsonnetSnippet.String())
	if err != nil {
		return nil, nil, err
	}

	i := identity.NewIdentity(schema.ID(ctx, s.d.Config()))
	if err = s.setTraits(provider, container, evaluated, i); err != nil {
		return nil, nil, err
	}

	if err = s.setMetadata(evaluated, i, PublicMetadata); err != nil {
		return nil, nil, err
	}

	if err = s.setMetadata(evaluated, i, AdminMetadata); err != nil {
		return nil, nil, err
	}

	va, err := s.extractVerifiedAddresses(evaluated)
	if err != nil {
		return nil, nil, err
	}

	if orgID, parseErr := uuid.FromString(provider.Config().OrganizationID); parseErr == nil {
		i.OrganizationID = uuid.NullUUID{UUID: orgID, Valid: true}
	}

	s.d.Logger().
		WithField("oidc_provider", provider.Config().ID).
		WithSensitiveField("oidc_claims", claims).
		WithSensitiveField("mapper_jsonnet_output", evaluated).
		WithField("mapper_jsonnet_url", provider.Config().Mapper).
		Debug("OpenID Connect Jsonnet mapper completed.")
	return i, va, nil
}
```

- `processRegistration` 首先再次按 `OIDCUniqueID` 查身份（L326）：若已存在（`err == nil`），调用 `registrationToLogin` 转成登录流程并递归进入 `ProcessLogin`（L340-349），日志 Debug 标注“Received successful OpenID Connect callback but user is already registered”。这是与 `ProcessLogin` 相反方向的无缝转换：已注册用户误入注册流程时直接登录。
- 否则 `newIdentityFromClaims` 生成候选身份（L352-355），并用 `IdentityValidator().Validate` 严格校验（L357-360）；随后把 `va` 中已由上游确认的地址在 `i.VerifiableAddresses` 中标记为 `completed/verified/verified_at`（L362-372）。
- 构造 OIDC 凭证（`NewOIDCLikeCredentials`）、`SetCredentials`，最后调用 `RegistrationExecutor().PostRegistrationHook(w, r, s.ID(), provider.Config().ID, provider.Config().OrganizationID, rf, i)`（L374-384）。注册持久化、会话签发与 post-persist hook 均由该执行器完成（见注释 03 中 `flow/registration/hook.go` 的 PrePersist/Create/PostPersist 顺序）。
- `newIdentityFromClaims` 用 `fetcher.NewFetcher`（带 `s.d.HTTPClient(ctx)` 与 60 分钟 `jsonnetCache`）抓取 `provider.Config().Mapper` 指向的 Jsonnet 片段（L387-392）；把 claims 序列化为 JSON 后由 `vm.ExtCode("claims", ...)` 注入，再 `EvaluateAnonymousSnippet(mapper, snippet)` 求值（L408-417）。Mapper 是远程 URL 配置，抓取失败或求值失败会返回错误；defer 块在失败时记录 `events.NewJsonnetMappingFailed` 事件（L400-406）。
- 身份以 `identity.NewIdentity(schema.ID(ctx, s.d.Config()))` 创建（L419），依次 `setTraits`（要求求值结果含对象类型 `identity.traits`，见 L450-455 未节选）、`setMetadata` 写 `PublicMetadata`/`AdminMetadata`（L424-430）、`extractVerifiedAddresses(evaluated)` 抽取已验证地址（L432-435；其实现 L495-517 要求键为数组，对 email 类型地址做 `ToLower(strings.TrimSpace(...))`，否则反序列化错误返回 400）。
- 若 `provider.Config().OrganizationID` 能解析为 UUID，则写入 `i.OrganizationID`（L437-439）；非 UUID 字符串被静默忽略，不报错。
- Debug 日志（L441-446）记录 `oidc_provider`、`mapper_jsonnet_url` 以及 `WithSensitiveField` 包裹的 `oidc_claims` 与 `mapper_jsonnet_output`。“sensitive field”是否真正脱敏取决于日志配置；在调试级别开启时，claims 原始内容与映射结果可能进入日志，属于敏感信息暴露面。
- 对“已存在身份”回退到登录的分支没有任何冲突策略参与（`FindByCredentialsIdentifier` 命中即直接走 `ProcessLogin`），这与登录路径“未命中才看冲突策略”互补：两条路径都不会把新 claims 的 traits 写入已有身份。

## 6. 恢复令牌持久化：HMAC 存储与一次性消费

原文件 `persistence/sql/persister_recovery.go` L57-73：

```go
func (p *Persister) CreateRecoveryToken(ctx context.Context, token *link.RecoveryToken) (err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.CreateRecoveryToken")
	defer otelx.End(span, &err)

	t := token.Token
	token.Token = p.hmacValue(ctx, t)
	token.NID = p.NetworkID(ctx)

	// This should not create the request eagerly because otherwise we might accidentally create an address that isn't
	// supposed to be in the database.
	if err := p.GetConnection(ctx).Create(token); err != nil {
		return err
	}

	token.Token = t
	return nil
}
```

- `CreateRecoveryToken` 先取出明文 `t := token.Token`，将结构体里的 `Token` 替换为 `p.hmacValue(ctx, t)`，设置 `NID = p.NetworkID(ctx)` 后 `Create(token)` 落库，最后把结构体字段恢复为明文 `t` 返回（L57-73）。因此数据库只保存 HMAC 摘要，调用方拿到的仍是明文令牌用于发送链接。
- 注释说明“不提前创建关联的 recovery address”，原因是该地址可能并不应该存在于数据库中（L65-66）；即令牌创建本身不监督 `RecoveryAddressID` 是否存在，直到使用时才加载。
- `hmacValue` 依赖配置中的 secrets（`SecretsSession`），具体取哪个 secret 的规则未归档；第 9 节的 `UseRecoveryToken` 会遍历全部 secrets 计算 HMAC，二者配合支持密钥轮换。

原文件 `persistence/sql/persister_recovery.go` L75-111：

```go
func (p *Persister) UseRecoveryToken(ctx context.Context, fID uuid.UUID, token string) (_ *link.RecoveryToken, err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.UseRecoveryToken")
	defer otelx.End(span, &err)

	var rt link.RecoveryToken

	nid := p.NetworkID(ctx)
	if err := sqlcon.HandleError(p.Transaction(ctx, func(ctx context.Context, tx *pop.Connection) (err error) {
		for _, secret := range p.r.Config().SecretsSession(ctx) {
			if err = tx.Where("token = ? AND nid = ? AND NOT used AND selfservice_recovery_flow_id = ?", hmacValueWithSecret(token, secret), nid, fID).First(&rt); err != nil {
				if !errors.Is(sqlcon.HandleError(err), sqlcon.ErrNoRows) {
					return err
				}
			} else {
				break
			}
		}
		if err != nil {
			return err
		}

		var ra identity.RecoveryAddress
		if err := tx.Where("id = ? AND nid = ?", rt.RecoveryAddressID, nid).First(&ra); err != nil {
			if !errors.Is(sqlcon.HandleError(err), sqlcon.ErrNoRows) {
				return err
			}
		}
		rt.RecoveryAddress = &ra

		//#nosec G201 -- TableName is static
		return tx.RawQuery(fmt.Sprintf("UPDATE %s SET used=true, used_at=? WHERE id=? AND nid = ?", rt.TableName(ctx)), time.Now().UTC(), rt.ID, nid).Exec()
	})); err != nil {
		return nil, err
	}

	return &rt, nil
}
```

- `UseRecoveryToken(ctx, fID, token)` 在一个数据库事务里尝试所有 `SecretsSession(ctx)` 中的 secret：以 `hmacValueWithSecret(token, secret)` 匹配 `token = ? AND nid = ? AND NOT used AND selfservice_recovery_flow_id = ?`，遇到非 `ErrNoRows` 错误立即返回，匹配成功则 `break`（L82-94）。这说明令牌是“一次性”的：查询条件带 `NOT used` 且流程 ID 必须匹配。
- 匹配后按 `RecoveryAddressID` 与网络 ID 加载 `identity.RecoveryAddress`（L96-102）；找不到时不返回错误（只有非 `ErrNoRows` 才 return），此时 `ra` 为零值并挂到 `rt.RecoveryAddress` 上，后续调用方需自行处理空地址。
- 最后执行 `UPDATE <table> SET used=true, used_at=? WHERE id=? AND nid=?`（L105），把令牌标记为已用并写入 UTC 当前时间；表名来自 `rt.TableName(ctx)`（静态表名，`#nosec G201` 注释说明）。
- 并发窗口：查询与更新在同一事务内，但 SQL 语句本身没有类似 `UPDATE ... WHERE NOT used` 的条件更新或行锁；在默认隔离级别下两个并发请求可能同时读到 `NOT used` 并都继续。是否由后续逻辑（如流程状态校验、唯一约束或数据库隔离）兜底未归档，属于“一次性”语义的静态疑点。
- `DeleteRecoveryToken(ctx, token)`（L113-119，未节选）直接以传入的 `token` 原值执行 `DELETE FROM ... WHERE token=? AND nid=?`；由于创建时落库的是 HMAC 摘要，如果调用方传入的是明文令牌，该删除条件不会命中。这属于静态观察到的潜在不一致：真正能否删除取决于调用方是否已把 token 转换为 HMAC 后再调用，该调用方未归档。
- 与之配合的上层逻辑（创建/消费恢复链接、标记地址已验证、签发恢复会话）见注释 02 中 `selfservice/strategy/link/strategy_recovery.go` 与 `code/strategy_recovery.go`；本文件只负责令牌的持久化与一致性边界。

## 7. Courier：消息分发、重试与 SMTP/HTTP 通道

原文件 `courier/courier_dispatcher.go` L45-95：

```go
func (c *courier) DispatchMessage(ctx context.Context, msg Message) (err error) {
	ctx, span := c.deps.Tracer(ctx).Tracer().Start(ctx, "courier.DispatchMessage", trace.WithAttributes(
		attribute.Stringer("message.id", msg.ID),
		attribute.Stringer("message.nid", msg.NID),
		attribute.Stringer("message.type", msg.Type),
		attribute.String("message.template_type", string(msg.TemplateType)),
		attribute.Int("message.send_count", msg.SendCount),
	))
	defer otelx.End(span, &err)

	logger := c.deps.Logger().
		WithField("message_id", msg.ID).
		WithField("message_nid", msg.NID).
		WithField("message_type", msg.Type).
		WithField("message_template_type", msg.TemplateType).
		WithField("message_subject", msg.Subject).
		WithField("trace_id", span.SpanContext().TraceID())

	if err := c.deps.CourierPersister().IncrementMessageSendCount(ctx, msg.ID); err != nil {
		logger.
			WithError(err).
			Error(`Unable to increment the message's "send_count" field`)
		return err
	}

	channel, err := c.channels(ctx, msg.Channel.String())
	if err != nil {
		return err
	}

	span.SetAttributes(attribute.String("channel.id", channel.ID()))
	logger = logger.
		WithField("channel", channel.ID())

	if err := channel.Dispatch(ctx, msg); err != nil {
		return err
	}
	span.AddEvent(events.NewCourierMessageDispatched(ctx, msg.ID, msg.Channel.String(), string(msg.TemplateType)))

	if err := c.deps.CourierPersister().SetMessageStatus(ctx, msg.ID, MessageStatusSent); err != nil {
		logger.
			WithError(err).
			Error(`Unable to set the message status to "sent".`)
		return err
	}

	dispatchDuration := time.Since(msg.CreatedAt).Milliseconds()
	logger.WithField("dispatch_duration_ms", dispatchDuration).Debug("Courier sent out message.")

	return nil
}
```

- `DispatchMessage(ctx, msg)` 先 `IncrementMessageSendCount(ctx, msg.ID)`（L63-68）：每次尝试发送（包括会失败的尝试）都会把数据库中的发送计数加一，失败时该计数已增加，成为后续重试上限判定依据。
- `c.channels(ctx, msg.Channel.String())` 按 `Channel` 配置 ID 找通道（L70-73）；`channels()`（L18-43，未节选）按类型 `smtp` 构造带自定义模板的 SMTP 通道、`http` 构造 HTTP 通道，未知类型返回错误；找不到配置返回 “no courier channels configured for”。
- `channel.Dispatch(ctx, msg)` 成功后才记录 `events.NewCourierMessageDispatched` 事件并 `SetMessageStatus(ctx, msg.ID, MessageStatusSent)`（L79-89）；若置状态失败会返回错误（此时消息已真实发出但状态未更新，可能被再次投递）。成功日志带 `dispatch_duration_ms = time.Since(msg.CreatedAt).Milliseconds()`（L91-92），即“入队到成功发出”的总耗时，而非单次发送耗时。
- 任何一步失败直接返回错误，由 `DispatchQueue` 负责记失败日志并重置状态；本函数本身不做重试。

原文件 `courier/courier_dispatcher.go` L97-170：

```go
func (c *courier) DispatchQueue(ctx context.Context) (err error) {
	ctx, span := c.deps.Tracer(ctx).Tracer().Start(ctx, "courier.DispatchQueue")
	defer otelx.End(span, &err)
	maxRetries := c.deps.CourierConfig().CourierMessageRetries(ctx)
	pullCount := c.deps.CourierConfig().CourierWorkerPullCount(ctx)

	//nolint:gosec // disable G115
	messages, err := c.deps.CourierPersister().NextMessages(ctx, uint8(pullCount))
	if err != nil {
		if errors.Is(err, ErrQueueEmpty) {
			return nil
		}
		return err
	}
	span.SetAttributes(attribute.Int("messages_count", len(messages)))

	for k, msg := range messages {
		logger := c.deps.Logger().
			WithField("message_id", msg.ID).
			WithField("message_nid", msg.NID).
			WithField("message_type", msg.Type).
			WithField("message_template_type", msg.TemplateType).
			WithField("message_subject", msg.Subject)

		if msg.SendCount > maxRetries {
			if err := c.deps.CourierPersister().SetMessageStatus(ctx, msg.ID, MessageStatusAbandoned); err != nil {
				logger.
					WithError(err).
					Error(`Unable to set the retried message's status to "abandoned".`)
				return err
			}

			span.AddEvent(events.NewCourierMessageAbandoned(ctx, msg.ID, msg.Channel.String(), string(msg.TemplateType)))

			// Skip the message
			logger.
				Warnf(`Message was abandoned because it did not deliver after %d attempts`, msg.SendCount)
		} else if err := c.DispatchMessage(ctx, msg); err != nil {
			logger.
				WithError(err).
				Warn(`Unable to dispatch message.`)
			if err := c.deps.CourierPersister().RecordDispatch(ctx, msg.ID, CourierMessageDispatchStatusFailed, err); err != nil {
				logger.
					WithError(err).
					Error(`Unable to record failure log entry.`)
				if c.failOnDispatchError {
					return err
				}
			}

			for _, replace := range messages[k:] {
				if err := c.deps.CourierPersister().SetMessageStatus(ctx, replace.ID, MessageStatusQueued); err != nil {
					logger.
						WithError(err).
						Error(`Unable to reset the failed message's status to "queued".`)
					if c.failOnDispatchError {
						return err
					}
				}
			}

			if c.failOnDispatchError {
				return err
			}
		} else if err := c.deps.CourierPersister().RecordDispatch(ctx, msg.ID, CourierMessageDispatchStatusSuccess, nil); err != nil {
			logger.
				WithError(err).
				Error(`Unable to record success log entry.`)
			// continue with execution, as the message was successfully dispatched
		}
	}

	return nil
}
```

- `DispatchQueue` 读取 `CourierMessageRetries`（默认 5，`driver/config/config.go` L1182-1196 附近的 Courier 配置段）与 `CourierWorkerPullCount`（每轮拉取数量），`NextMessages(ctx, uint8(pullCount))` 取待发消息；队列空（`ErrQueueEmpty`）返回 nil（L100-110）。
- 遍历消息：若 `msg.SendCount > maxRetries`（注意是“大于”而非“大于等于”，且计数已在上一轮尝试前递增），将状态置为 `MessageStatusAbandoned`、记录 `NewCourierMessageAbandoned` 事件并 Warn 日志后跳过（L121-133）。因此实际最多尝试 `maxRetries + 1` 次左右（取决于 `NextMessages` 返回的消息与计数语义）。
- 否则调用 `DispatchMessage`：失败时 `RecordDispatch(failed)`；若 `RecordDispatch` 本身失败且 `failOnDispatchError` 为真则返回错误（L134-145）。随后把 `messages[k:]`（当前失败消息及其后的同批消息）全部重置为 `MessageStatusQueued`（L147-156），避免本批后续已被拉起的消息停留在非队列状态；`failOnDispatchError` 为真时再返回本轮错误。
- 成功时 `RecordDispatch(success, nil)`，失败仅记录 Error 日志并继续（L161-166）。
- 重试语义整体为“至少一次”投递：失败消息留在队列由下一次 `DispatchQueue` 重试，结合 `IncrementMessageSendCount` 达到上限后放弃；而成功但状态写库失败的消息也可能被再次投递，检测上应把同一收件人/同一模板的重复邮件与 `courier_messages.status`、`send_count` 的变化一起看。
- Courier 的启动循环（`courier/courier.go` 的 `NewCourier`/`watchMessages` 与退避重试）未归档于本注释原文件列表，`DispatchQueue` 的调用频率与并发 worker 数需结合 `driver/config/config.go` 的 worker 配置核实。

原文件 `courier/smtp.go` L29-97：

```go
func NewSMTPClient(deps Dependencies, cfg *config.SMTPConfig) (*SMTPClient, error) {
	uri, err := url.Parse(cfg.ConnectionURI)
	if err != nil {
		return nil, errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("The SMTP connection URI is malformed. Please contact a system administrator."))
	}

	var tlsCertificates []tls.Certificate

	if cfg.ClientCertPath != "" && cfg.ClientKeyPath != "" {
		clientCert, err := tls.LoadX509KeyPair(cfg.ClientCertPath, cfg.ClientKeyPath)
		if err == nil {
			tlsCertificates = append(tlsCertificates, clientCert)
		} else {
			deps.Logger().
				WithError(err).
				Error("Unable to load tls certificate and private key for smtp client.")
		}
	}

	password, _ := uri.User.Password()
	port, _ := strconv.ParseInt(uri.Port(), 10, 0)

	dialer := &gomail.Dialer{
		Host:      uri.Hostname(),
		Port:      int(port),
		Username:  uri.User.Username(),
		Password:  password,
		LocalName: cfg.LocalName,

		Timeout:      time.Second * 10,
		RetryFailure: true,
	}

	sslSkipVerify, _ := strconv.ParseBool(uri.Query().Get("skip_ssl_verify"))

	serverName := uri.Query().Get("server_name")
	if serverName == "" {
		serverName = uri.Hostname()
	}

	tlsConfig := &tls.Config{
		InsecureSkipVerify: sslSkipVerify, // #nosec G402 -- This is ok (and required!) because it is configurable and disabled by default.
		Certificates:       tlsCertificates,
		ServerName:         serverName,
		MinVersion:         tls.VersionTLS12,
	}

	// SMTP schemes
	// smtp: smtp clear text (with uri parameter) or with StartTLS (enforced by default)
	// smtps: smtp with implicit TLS (recommended way in 2021 to avoid StartTLS downgrade attacks
	//    and defaulting to fully-encrypted protocols https://datatracker.ietf.org/doc/html/rfc8314)
	switch uri.Scheme {
	case "smtp":
		// Enforcing StartTLS by default for security best practices (config review, etc.)
		skipStartTLS, _ := strconv.ParseBool(uri.Query().Get("disable_starttls"))
		if !skipStartTLS {
			dialer.TLSConfig = tlsConfig
			// Enforcing StartTLS
			dialer.StartTLSPolicy = gomail.MandatoryStartTLS
		}
	case "smtps":
		dialer.TLSConfig = tlsConfig
		dialer.SSL = true
	}

	return &SMTPClient{
		Dialer: dialer,
	}, nil
}
```

- `NewSMTPClient` 解析 `SMTPConfig.ConnectionURI`（L30-33），失败返回 `ErrMisconfiguration`。若同时配置 `ClientCertPath` 与 `ClientKeyPath`，用 `tls.LoadX509KeyPair` 加载客户端证书，失败只写 Error 日志并继续（L37-46），不阻止启动。
- 从 URI 解析用户名、密码、端口，构造 `gomail.Dialer`，`Timeout` 固定 10 秒，`RetryFailure: true`（L48-60）。即 gomail 内部还会对同一连接做失败重试，与 Courier 外层重试叠加。
- TLS 设置（L62-74）：查询参数 `skip_ssl_verify` 为真时设 `InsecureSkipVerify`（默认关闭，代码带 `#nosec G402` 说明）；`server_name` 可覆盖证书校验使用的 ServerName（默认取 URI 主机名）；`MinVersion` 固定 TLS 1.2。
- 协议分支（L80-92）：`smtp` 默认设置 `TLSConfig` 且 `StartTLSPolicy = gomail.MandatoryStartTLS`（注释称强制 StartTLS 防降级）；只有查询参数 `disable_starttls=true` 才跳过设置（此时仍可能以明文 SMTP 发送）；`smtps` 设置 `SSL = true` 走隐式 TLS。URI 中未带 `smtp`/`smtps` 等已知 scheme 时不会进入任何分支，`TLSConfig` 为空且不强制 StartTLS，连接行为由 gomail 默认值决定。
- 检测/加固视角：`ConnectionURI` 的查询参数（`skip_ssl_verify=1`、`disable_starttls=1`、`server_name=`）会直接削弱邮件通道的传输加密；这些参数通常出现在 Kratos 配置文件或环境变量里，属于配置审计项。凭据 `user:password@host` 也会以明文形式存在于同一 URI 中，需确认部署方如何保护配置与日志。

原文件 `courier/smtp.go` L99-148：

```go
func (c *courier) QueueEmail(ctx context.Context, t EmailTemplate) (uuid.UUID, error) {
	recipient, err := t.EmailRecipient()
	if err != nil {
		return uuid.Nil, errors.WithStack(err)
	}
	if _, err := mail.ParseAddress(recipient); err != nil {
		return uuid.Nil, errors.WithStack(err)
	}

	subject, err := t.EmailSubject(ctx)
	if err != nil {
		return uuid.Nil, errors.WithStack(err)
	}

	bodyPlaintext, err := t.EmailBodyPlaintext(ctx)
	if err != nil {
		return uuid.Nil, errors.WithStack(err)
	}

	templateData, err := json.Marshal(t)
	if err != nil {
		return uuid.Nil, errors.WithStack(err)
	}

	requestHeaders := []byte(`{}`)
	if t, ok := t.(RequestHeadersCarrier); ok {
		requestHeaders, err = json.Marshal(t.RequestHeaders())
		if err != nil {
			return uuid.Nil, err
		}
	}

	message := &Message{
		Status:         MessageStatusQueued,
		Type:           MessageTypeEmail,
		Channel:        "email",
		Recipient:      recipient,
		Body:           bodyPlaintext,
		Subject:        subject,
		TemplateType:   t.TemplateType(),
		TemplateData:   templateData,
		RequestHeaders: requestHeaders,
	}

	if err := c.deps.CourierPersister().AddMessage(ctx, message); err != nil {
		return uuid.Nil, errors.WithStack(err)
	}

	return message.ID, nil
}
```

- `QueueEmail` 从模板对象依次获取收件人、主题、纯文本正文（L100-116）；收件人还会用 `mail.ParseAddress` 校验格式（L104-106），格式非法即返回错误且不创建消息。
- `templateData` 是模板对象整体的 JSON 序列化（L118-121）；`requestHeaders` 若模板实现了 `RequestHeadersCarrier` 则序列化其 `RequestHeaders()`，否则为空对象 `{}`（L123-129）。
- 构造 `Message`（L131-141）：`Status` 为 `queued`、`Type` 为 `email`、`Channel` 为字面量 `"email"`、`Recipient`、`Body` 为纯文本正文、`Subject`、`TemplateType = t.TemplateType()`、`TemplateData`、`RequestHeaders`；调用 `CourierPersister().AddMessage` 入队并返回消息 ID（L143-147）。
- 注意 `Channel` 字段固定为 `"email"`，而 `DispatchMessage` 用 `msg.Channel.String()` 去匹配 `CourierConfig().CourierChannels(ctx)` 中 `channel.ID`（见 `courier_dispatcher.go` L24-27）。这要求配置里的 SMTP/HTTP 通道 ID 必须有一个名为 `email` 的条目，否则分发会报 “no courier channels configured for: email”；通道 ID 的默认值在未归档的 courier 配置代码中，需以部署配置实际为准。
- 消息正文在入队时即渲染为纯文本并快照存储（`Body`、`TemplateData`），而 SMTP 通道在实际投递时是否再次渲染模板、以及 HTML 正文如何生成，取决于未节选的 SMTP `Dispatch` 实现（未归档于本注释原文件列表）。

原文件 `courier/http_channel.go` L65-133：

```go
func (c *httpChannel) Dispatch(ctx context.Context, msg Message) (err error) {
	ctx, span := c.d.Tracer(ctx).Tracer().Start(ctx, "courier.httpChannel.Dispatch")
	defer otelx.End(span, &err)

	builder, err := request.NewBuilder(ctx, c.requestConfig, c.d)
	if err != nil {
		return errors.WithStack(err)
	}

	tmpl, err := newTemplate(c.d, msg)
	if err != nil {
		return errors.WithStack(err)
	}

	td := httpDataModel{
		Recipient:      msg.Recipient,
		Subject:        msg.Subject,
		Body:           msg.Body,
		TemplateType:   msg.TemplateType,
		TemplateData:   tmpl,
		RequestHeaders: msg.RequestHeaders,
		MessageType:    msg.Type.String(),
	}

	c.tryPopulateHTMLBody(ctx, tmpl, &td)

	req, err := builder.BuildRequest(ctx, td)
	if err != nil {
		return errors.WithStack(err)
	}
	req = req.WithContext(ctx)

	res, err := c.d.HTTPClient(ctx,
		// fail fast and let the courier retry if needed instead of blocking the queue
		httpx.ResilientClientWithMaxRetry(0),
		httpx.ResilientClientWithConnectionTimeout(10*time.Second),
	).Do(req)
	if err != nil {
		return errors.WithStack(err)
	}
	defer func() { _ = res.Body.Close() }()
	res.Body = io.NopCloser(io.LimitReader(res.Body, 1024))

	logger := c.d.Logger().
		WithField("http_server", c.requestConfig.URL).
		WithField("message_id", msg.ID).
		WithField("message_nid", msg.NID).
		WithField("message_type", msg.Type).
		WithField("message_template_type", msg.TemplateType).
		WithField("message_subject", msg.Subject)

	if res.StatusCode >= 200 && res.StatusCode < 300 {
		logger.Debug("Courier sent out mailer.")
		return nil
	}

	err = errors.Errorf(
		"unable to dispatch mail delivery because upstream server replied with status code %d",
		res.StatusCode,
	)

	body, _ := io.ReadAll(res.Body)
	logger.
		WithError(err).
		WithField("http_response_body", string(body)).
		Error("sending mail via HTTP failed.")

	return errors.WithStack(err)
}
```

- HTTP 通道 `Dispatch` 用 `request.NewBuilder(ctx, c.requestConfig, c.d)` 基于请求配置（URL、方法、模板、认证、请求头，见注释 03 的 `request/config.go` 与 `request/auth.go`）构建请求模板；`newTemplate(c.d, msg)` 从消息的 `TemplateType` 与 `TemplateData` 还原模板对象（L69-77）。
- 发给下游 HTTP 服务的数据模型 `httpDataModel` 包含收件人、主题、正文、模板类型、模板数据、请求头与消息类型（L79-87）；若模板实现 `EmailTemplate` 则 `tryPopulateHTMLBody` 尝试补 HTML 正文（L89、L135-140）。
- `builder.BuildRequest(ctx, td)` 生成真实请求（L91-94）；HTTP 客户端配置 `ResilientClientWithMaxRetry(0)` 与 `ResilientClientWithConnectionTimeout(10*time.Second)`（L97-101）——注释明确“快速失败，把重试交给 Courier 队列，避免阻塞队列”，即 HTTP 通道自身不重试、连接超时 10 秒。
- 响应体被 `io.LimitReader(res.Body, 1024)` 截断到 1 KiB 后再读取（L106、L126），避免日志写入无界响应；2xx 视为成功并 Debug 日志（L116-119）。
- 非 2xx 构造错误并把状态码写入错误文案，同时把最多 1 KiB 的响应体写入 Error 日志字段 `http_response_body`（L121-132）。这意味着下游 HTTP 端点返回的错误详情会进入 Kratos 日志，下游若回显敏感信息需注意日志访问控制。
- 与 Webhook（`selfservice/hook/web_hook.go`）的区别：Courier HTTP 通道只判断 2xx/非 2xx，不解析响应体、不做字段回写、不支持 `can_interrupt` 控制流程；其失败仅影响消息状态与重试。

## 8. CLI 身份导入/删除与默认 Hook 装配

原文件 `cmd/identities/import.go` L31-97：

```go
func NewImportIdentitiesCmd() *cobra.Command {
	return &cobra.Command{
		Use:   "identities file-1.json [file-2.json] [file-3.json] [file-n.json]",
		Short: "Import one or more identities from files or STD_IN",
		Example: `Create an example identity:

	cat > ./file.json <<EOF
	{
	    "schema_id": "default",
	    "traits": {
	        "email": "foo@example.com"
	    }
	}
	EOF

	{{ .CommandPath }} file.json

Alternatively:

	cat file.json | {{ .CommandPath }}`,
		Long: `Import identities from files or STD_IN.

Files can contain only a single or an array of identities. The validity of files can be tested beforehand using "... identities validate".`,
		RunE: func(cmd *cobra.Command, args []string) error {
			c, err := cliclient.NewClient(cmd)
			if err != nil {
				return err
			}

			imported := make([]kratos.Identity, 0, len(args))
			failed := make(map[string]error)

			is, err := readIdentities(cmd, args)
			if err != nil {
				return err
			}

			for src, i := range is {
				var params kratos.CreateIdentityBody
				err = json.Unmarshal([]byte(i), &params)
				if err != nil {
					_, _ = fmt.Fprintln(cmd.ErrOrStderr(), "STD_IN: Could not parse identity")
					return cmdx.FailSilently(cmd)
				}

				ident, _, err := c.IdentityAPI.CreateIdentity(cmd.Context()).CreateIdentityBody(params).Execute()
				if err != nil {
					failed[src] = cmdx.PrintOpenAPIError(cmd, err)
				} else {
					imported = append(imported, *ident)
				}
			}

			if len(imported) == 1 {
				cmdx.PrintRow(cmd, (*outputIdentity)(&imported[0]))
			} else {
				cmdx.PrintTable(cmd, &outputIdentityCollection{Identities: imported})
			}
			cmdx.PrintErrors(cmd, failed)

			if len(failed) != 0 {
				return cmdx.FailSilently(cmd)
			}

			return nil
		},
	}
```

- `NewImportCmd`（L19-28，未节选）注册 `identities import`，其下仅 `identities` 子命令；`NewImportIdentitiesCmd` 支持一个或多个 JSON 文件参数或 STD_IN（L31-53，`readIdentities` 实现未归档，文件可含单个或身份数组）。
- 先 `cliclient.NewClient(cmd)` 构造 API 客户端（L55-58）；读取并逐个 `json.Unmarshal` 到 `kratos.CreateIdentityBody`，任一文件解析失败会打印 “STD_IN: Could not parse identity” 并立即 `cmdx.FailSilently(cmd)` 返回，**不继续**处理后续身份（L68-74）。因此批量导入是“先全部反序列化，再逐个创建”，语法错误会中止整批。
- 对每个身份调用 `c.IdentityAPI.CreateIdentity(cmd.Context()).CreateIdentityBody(params).Execute()`（L76-81）：这是经 HTTP 调用 Kratos 管理 API（创建身份端点，见注释 01 的 `identity/handler.go` `create`，默认 `state=active`、密码哈希等由服务端处理）。成功加入 `imported`，失败记录 `failed[src]` 并调用 `cmdx.PrintOpenAPIError`，不中断循环——即“部分成功”语义。
- 输出阶段（L84-93）：单个成功用 `PrintRow`，多个用 `PrintTable` 打印 `outputIdentityCollection`；随后 `PrintErrors` 输出失败映射；只要 `failed` 非空就返回 `cmdx.FailSilently`（退出码非零）。
- 观测含义：CLI 导入走的是与普通 HTTP 相同的管理 API，服务端审计/日志/事件与直接调 API 无差别；但命令行参数/STD_IN 中的身份数据（traits、可能的密码明文——`CreateIdentityBody` 是否含明文密码字段取决于导入文件，`handler_import.go` 的 `password` 凭证导入逻辑见注释 01）可能留在 shell 历史、终端或文件中，需要在操作审计中单独考虑。
- 导入文件是否支持身份数组、文件编码与大小限制由 `readIdentities` 决定，该函数未归档，无法从本注释确认。

原文件 `cmd/identities/delete.go` L27-72：

```go
func NewDeleteIdentityCmd() *cobra.Command {
	return &cobra.Command{
		Use:   "identity id-0 [id-1] [id-2] [id-n]",
		Short: "Delete one or more identities by their ID(s)",
		Long: fmt.Sprintf(`This command deletes one or more identities by ID. To delete an identity by some selector, e.g. the recovery email address, use the list command in combination with jq.

%s`, clihelpers.WarningJQIsComplicated),
		Example: `To delete the identity with the recovery email address "foo@bar.com", run:

	{{ .CommandPath }} $({{ .Root.Name }} list identities --format json | jq -r 'map(select(.recovery_addresses[].value == "foo@bar.com")) | .[].id')`,
		Args: cobra.MinimumNArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			c, err := cliclient.NewClient(cmd)
			if err != nil {
				return err
			}

			var (
				deleted = make([]cmdx.OutputIder, 0, len(args))
				failed  = make(map[string]error)
			)

			for _, a := range args {
				_, err := c.IdentityAPI.DeleteIdentity(cmd.Context(), a).Execute()
				if err != nil {
					failed[a] = cmdx.PrintOpenAPIError(cmd, err)
					continue
				}
				deleted = append(deleted, cmdx.OutputIder(a))
			}

			if len(deleted) == 1 {
				cmdx.PrintRow(cmd, &deleted[0])
			} else if len(deleted) > 1 {
				cmdx.PrintTable(cmd, &cmdx.OutputIderCollection{Items: deleted})
			}

			cmdx.PrintErrors(cmd, failed)
			if len(failed) != 0 {
				return cmdx.FailSilently(cmd)
			}

			return nil
		},
	}
}
```

- `NewDeleteIdentityCmd` 接受至少 1 个身份 ID（`cobra.MinimumNArgs(1)`，L37），构建 `cliclient.NewClient(cmd)` 后逐个调用 `IdentityAPI.DeleteIdentity(ctx, a).Execute()`（L49-56）；每个失败记入 `failed[a]` 并 `continue`，其余 ID 继续删除，同样是部分成功语义。
- 删除成功的 ID 用 `cmdx.OutputIder` 包装，1 个用 `PrintRow`，多个用 `PrintTable`；打印错误后若有失败则 `FailSilently`（L58-68）。
- 与 API 路径一致，CLI 删除调用 `DELETE /admin/identities/{id}`，对应服务端 `identity/handler.go` 的 `delete`（只调用 `PrivilegedIdentityPool().DeleteIdentity`，SQL 层为 `DELETE FROM identities WHERE id=? AND nid=?`，见注释 01），级联清理依赖未归档的数据库迁移；CLI 本身无二次确认、无 `--yes` 或 dry-run，脚本中误用会直接删除身份。
- 命令示例提示可用 `list identities --format json | jq` 先按恢复邮箱筛 ID 再删除（L34-36），说明该命令定位为配合列表命令使用的批量工具。

原文件 `driver/registry_default_hooks.go` L59-116：

```go
func getHooks[T any](m *RegistryDefault, credentialsType string, configs []config.SelfServiceHook) ([]T, error) {
	hooks := make([]T, 0, len(configs))

	var addSessionIssuer bool
allHooksLoop:
	for _, h := range configs {
		switch h.Name {
		case hook.KeySessionIssuer:
			// The session issuer hook always needs to come last.
			addSessionIssuer = true
		case hook.KeySessionDestroyer:
			if h, ok := any(m.HookSessionDestroyer()).(T); ok {
				hooks = append(hooks, h)
			}
		case hook.KeyWebHook:
			cfg := request.Config{}
			if err := json.Unmarshal(h.Config, &cfg); err != nil {
				m.l.WithError(err).WithField("raw_config", string(h.Config)).Error("failed to unmarshal hook configuration, ignoring hook")
				return nil, errors.WithStack(fmt.Errorf("failed to unmarshal webhook configuration for %s: %w", credentialsType, err))
			}
			if h, ok := any(hook.NewWebHook(m, &cfg)).(T); ok {
				hooks = append(hooks, h)
			}
		case hook.KeyRequireVerifiedAddress:
			if h, ok := any(m.HookAddressVerifier()).(T); ok {
				hooks = append(hooks, h)
			}
		case hook.KeyVerificationUI:
			if h, ok := any(m.HookShowVerificationUI()).(T); ok {
				hooks = append(hooks, h)
			}
		case hook.KeyVerifier:
			if h, ok := any(m.HookVerifier()).(T); ok {
				hooks = append(hooks, h)
			}
		default:
			for name, m := range m.injectedSelfserviceHooks {
				if name == h.Name {
					if h, ok := m(h).(T); ok {
						hooks = append(hooks, h)
					}
					continue allHooksLoop
				}
			}
			m.l.
				WithField("for", credentialsType).
				WithField("hook", h.Name).
				Warn("A configuration for a non-existing hook was found and will be ignored.")
		}
	}
	if addSessionIssuer {
		if h, ok := any(m.HookSessionIssuer()).(T); ok {
			hooks = append(hooks, h)
		}
	}

	return hooks, nil
}
```

- `getHooks[T any]` 是按凭证类型的泛型 hook 装配函数（L59-60）：`configs` 来自凭证方法或 identity schema 配置的 `hooks` 列表，例如登录后 `password`/`oidc`/`code` 方法各自配置的 hook 链。
- `case hook.KeySessionIssuer`（即 `session`）不立即追加，而是设 `addSessionIssuer = true`，循环结束后再追加 `m.HookSessionIssuer()`（L66-68、L109-113）。源码注释明确“session issuer hook always needs to come last”：即便配置把 `session` 写在最前面，实际执行顺序也在其它 hook（含 `web_hook`、`require_verified_address`、`revoke_active_sessions`）之后。这支撑了注释 03 中“`web_hook` 可在会话签发前中止流程”的结论。
- `KeySessionDestroyer`（`revoke_active_sessions`，见注释 03）直接追加 `HookSessionDestroyer()`；`KeyWebHook` 把 `h.Config` 反序列化为 `request.Config`，失败时记录 `raw_config` 错误日志并返回包装错误（导致整个装配失败，而不是忽略该 hook）；随后 `hook.NewWebHook(m, &cfg)` 并做类型断言 `.(T)`（L69-81）。
- `KeyRequireVerifiedAddress`→`HookAddressVerifier()`；`KeyVerificationUI`→`HookShowVerificationUI()`；`KeyVerifier`→`HookVerifier()`。这些名称常量定义在 `selfservice/hook/hooks.go` L8-13（见注释 03）。
- `default` 分支遍历 `m.injectedSelfserviceHooks`（由 `WithHooks` 注入，L52-54）：名称匹配则调用工厂函数并用 `.(T)` 适配当前 hook 接口；找不到匹配的配置 hook 名记录 Warn 日志 “A configuration for a non-existing hook was found and will be ignored.”（L94-107），不报错。这解释了为什么配置里写错 hook 名会被静默忽略而不会启动失败——从配置审计看，未知 hook 名只存在于 Warn 日志中。
- `.(T)` 类型断言不匹配时该 hook 会被静默跳过（例如某些 hook 只实现登录后接口或只实现设置后接口）；因此“配置了某 hook”不等于“每个流程都会执行它”，需结合该 hook 注册的接口类型与执行器调用点（`LoginHookExecutor`、`RegistrationExecutor`、`SettingsExecutor`）判断。
- 装配结果只返回 `[]T`，没有去重逻辑：同一 hook 名在配置中重复出现会被追加多次，可能导致 Webhook 被重复触发或地址验证 hook 重复执行；这是配置侧需要留意的点。

## 9. 未覆盖范围与复验方法

- 未节选但已归档且与本注释主题相关的文件：`identity/credentials_oidc.go`（第 4、5 节正文引用了其 `CredentialsOIDC`/`NewOIDCLikeCredentials`/`OIDCUniqueID` 定义，未作为代码块节选）、`identity/credentials.go`（AAL 与凭证类型常量）、`selfservice/hook/hooks.go`（hook 名称常量，见注释 03）、`driver/config/config.go`（Courier 重试、Session 默认值等，见注释 04）。
- 未归档的关键实现（本注释仅按调用关系说明，不做逐行断言）：`selfservice/strategy/oidc/strategy_settings.go`（`linkProvider` 与解绑逻辑，注释 02 引用过其片段但不在本注释原文件列表）、OIDC 各 provider 实现（`provider_oauth2.go`、`provider_oauth1.go` 等，含换取 token、ID Token 验签、nonce 校验）、`DecryptState` 与 `AuthCodeContainer` 定义、`SessionTokenExchangePersister`（`CodeForFlow`、`MoveToNewFlow`、`codeMatches` 的实现）、`oidc/strategy_login.go` 的 `alreadyAuthenticated` 与 `registrationToLogin`、`oidc/strategy_registration.go` 的 `setTraits`/`setMetadata` 剩余部分、`courier/courier.go`（worker 启动与退避）、courier 持久层（`NextMessages`、`IncrementMessageSendCount`、`RecordDispatch`、`SetMessageStatus`）、`courier/smtp.go` 的实际发送与模板渲染代码（`SMTPChannel.Dispatch` 等）、`request/builder.go`（HTTP 通道请求构建细节）、`cmd/identities/import.go` 的 `readIdentities` 与 `cliclient` 端点选择、`driver/registry_default.go` 的 `HookSessionIssuer` 等单例构造细节、`identity/manager.go` 的 `MergeOIDCCredentials`（若不在本注释已读文件内）。
- 上游遗留标记行：本注释 16 处节选均已由构建脚本校验无禁用词；`selfservice/strategy/oidc/strategy_login.go`、`strategy_registration.go`、`strategy.go`、`provider.go`、`courier/*.go`、`persister_recovery.go`、`cmd/identities/*.go`、`registry_default_hooks.go` 的这些区间内无上游遗留标记行。
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（或 Python `hashlib.sha256` 逐文件复算）核对 90 个归档文件；按每个代码块前的 `路径` 与 `L起-止` 在上游固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` 中定位原文（可用 `git show v26.2.0:<path>` 或直接读 `上游原文/Kratos-v26.2.0/<path>`）；若行号或字符不符，以固定提交原文为准并在专题修订时更正。
- 本注释未运行 Kratos、Hydra、OIDC provider、SMTP 服务器、Courier worker、Go 测试或任何 CLI 命令；所有关于回调校验、冲突合并、注册映射、令牌消费、投递重试、CLI 行为与 hook 装配顺序的判断均来自上述静态原文与已归档的配置默认值。
