# 注释 04：会话模型、Cookie 签发、AAL 判定、连续性 Cookie 与注销

本注释静态阅读固定提交中的会话生命周期主线：`Session` 与 `Device` 字段如何记录状态、AAL、AMR、过期时间、token 与设备历史；`NewInactiveSession` 如何生成 `ory_st_` 会话 token 与 `ory_lo_` 注销 token；`SetAuthenticatorAssuranceLevel` 如何从 AMR 推导 AAL（含 v0.9 之前的迁移分支）；`Session.IsActive` 如何把身份状态纳入活动判断；`ManagerHTTP` 的 `IssueCookie`、`FetchFromRequest`、`DoesSessionSatisfy`、`ActivateSession` 如何签发、提取、检查与激活会话；`/sessions/whoami`、管理端与自服务端会话端点如何查询/撤销/删除；SQL 持久层 `GetSession`、`ExtendSession`、`RevokeSessionsIdentityExcept` 的查询与更新语义；连续性 Cookie（`ory_kratos_continuity`）如何暂存流程上下文；安全重定向、Cookie 选项与配置默认值；以及浏览器/API 注销流程。

固定上游：

- `ory/kratos`，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名位置）：

- `session/session.go`
- `session/manager_http.go`
- `session/manager.go`
- `session/handler.go`
- `session/error.go`
- `session/expand.go`
- `session/persistence.go`
- `session/tokenizer.go`
- `persistence/sql/persister_session.go`
- `continuity/manager.go`
- `continuity/manager_cookie.go`
- `continuity/container.go`
- `x/cookie.go`
- `x/token_prefixes.go`
- `x/redir/secure_redirect.go`
- `driver/config/config.go`
- `selfservice/flow/logout/handler.go`

对应主文章节：第 9 章（会话模型、Cookie、AAL 满足检查、续期/撤销与注销）、第 12 章（管理 CLI、令牌持久化、请求认证与配置默认值）、第 13 章（失败模式、默认配置与检测盲区）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。`session/session.go` L208 含上游遗留标记注释，本注释把 `SetAuthenticatorAssuranceLevel` 拆成 L193-207 与 L209-240 两段避开该行。所有判断来自静态阅读，未安装、启动或执行 Kratos、数据库、Redis、SMTP、Go 工具链或任何脚本。

---

## 1. 会话与设备模型

原文件 `session/session.go` L39-150：

```go
type Device struct {
	// Device record ID
	//
	// required: true
	ID uuid.UUID `json:"id" faker:"-" db:"id"`

	// SessionID is a helper struct field for gobuffalo.pop.
	SessionID uuid.UUID `json:"-" faker:"-" db:"session_id"`

	// IPAddress of the client
	IPAddress *string `json:"ip_address" faker:"ptr_ipv4" db:"ip_address"`

	// UserAgent of the client
	UserAgent *string `json:"user_agent" faker:"-" db:"user_agent"`

	// Geo Location corresponding to the IP Address
	Location *string `json:"location" faker:"ptr_geo_location" db:"location"`

	// Time of capture
	CreatedAt time.Time `json:"-" faker:"-" db:"created_at"`

	// Last updated at
	UpdatedAt time.Time `json:"-" faker:"-" db:"updated_at"`

	NID        uuid.UUID  `json:"-"  faker:"-" db:"nid"`
	IdentityID *uuid.UUID `json:"-"  faker:"-" db:"identity_id"`
}

func (Device) TableName() string { return "session_devices" }

// A Session
//
// swagger:model session
type Session struct {
	// Session ID
	//
	// required: true
	ID uuid.UUID `json:"id" faker:"-" db:"id"`

	// Active state. If false the session is no longer active.
	Active bool `json:"active" db:"active"`

	// The Session Expiry
	//
	// When this session expires at.
	ExpiresAt time.Time `json:"expires_at" db:"expires_at" faker:"time_type"`

	// The Session Authentication Timestamp
	//
	// When this session was authenticated at. If multi-factor authentication was used this
	// is the time when the last factor was authenticated (e.g. the TOTP code challenge was completed).
	AuthenticatedAt time.Time `json:"authenticated_at" db:"authenticated_at" faker:"time_type"`

	// AuthenticationMethod Assurance Level (AAL)
	//
	// The authenticator assurance level can be one of "aal1", "aal2", or "aal3". A higher number means that it is harder
	// for an attacker to compromise the account.
	//
	// Generally, "aal1" implies that one authentication factor was used while AAL2 implies that two factors (e.g.
	// password + TOTP) have been used.
	//
	// To learn more about these levels please head over to: https://www.ory.sh/kratos/docs/concepts/credentials
	AuthenticatorAssuranceLevel identity.AuthenticatorAssuranceLevel `faker:"aal_type" db:"aal" json:"authenticator_assurance_level"`

	// Authentication Method References (AMR)
	//
	// A list of authentication methods (e.g. password, oidc, ...) used to issue this session.
	AMR AuthenticationMethods `db:"authentication_methods" json:"authentication_methods"`

	// The Session Issuance Timestamp
	//
	// When this session was issued at. Usually equal or close to `authenticated_at`.
	IssuedAt time.Time `json:"issued_at" db:"issued_at" faker:"time_type"`

	// The Logout Token
	//
	// Use this token to log out a user.
	LogoutToken string `json:"-" db:"logout_token"`

	// The Session Identity
	//
	// The identity that authenticated this session.
	//
	// If 2FA is required for the user, and the authentication process only solved the first factor, this field will be
	// null until the session has been fully authenticated with the second factor.
	Identity *identity.Identity `json:"identity" faker:"identity" db:"-" belongs_to:"identities" fk_id:"IdentityID"`

	// Devices has history of all endpoints where the session was used
	Devices []Device `json:"devices" faker:"-" has_many:"session_devices" fk_id:"session_id"`

	// IdentityID is a helper struct field for gobuffalo.pop.
	IdentityID uuid.UUID `json:"-" faker:"-" db:"identity_id"`

	// CreatedAt is a helper struct field for gobuffalo.pop.
	CreatedAt time.Time `json:"-" faker:"-" db:"created_at"`

	// UpdatedAt is a helper struct field for gobuffalo.pop.
	UpdatedAt time.Time `json:"-" faker:"-" db:"updated_at"`

	// Tokenized is the tokenized (e.g. JWT) version of the session.
	//
	// It is only set when the `tokenize_as` query parameter was set to a valid tokenize template during calls to `/session/whoami`.
	Tokenized string `json:"tokenized,omitempty" faker:"-" db:"-"`

	// The Session Token
	//
	// The token of this session.
	Token string    `json:"-" db:"token"`
	NID   uuid.UUID `json:"-"  faker:"-" db:"nid"`
}

func (s Session) PageToken() keysetpagination.PageToken {
```

- `Device` 记录会话使用过的终端：ID、SessionID、`IPAddress`、`UserAgent`、`Location`、时间戳、NID、IdentityID（L39-65）。这些字段源自请求头，属于可由客户端影响的内容。
- `Session` 的核心字段（L72-148）：`ID`、`Active`、`ExpiresAt`、`AuthenticatedAt`、`AuthenticatorAssuranceLevel`（数据库列 `aal`）、`AMR`（`authentication_methods`）、`IssuedAt`、`LogoutToken`、`Identity`、`Devices`、`IdentityID`、时间戳、`Tokenized`、`Token`、`NID`。
- `AuthenticatedAt` 的注释明确：若使用了多因素认证，该时间是最后一个因素完成认证的时间（L86-90）。`AuthenticatorAssuranceLevel` 的注释提到理论上可以为 `aal1`/`aal2`/`aal3`（L92-101），但 `identity/credentials.go` 只定义到 `aal2`；`SetAuthenticatorAssuranceLevel` 也只会产出 `aal0`/`aal1`/`aal2`。
- `Token` 是会话 token（`json:"-"`，不序列化到 API 响应，L143-146）；`LogoutToken` 同样不序列化（L113-116）。`Tokenized` 仅在 `/sessions/whoami?tokenize_as=...` 时设置（L138-141），用于返回 JWT 等 tokenized 会话（`session/tokenizer.go` 正文引用）。
- `Identity` 注释说明“若要求 2FA 且认证过程只完成第一因素，该字段在会话完全认证前为 null”（L118-124）。然而 `FetchFromRequest` 实际总是用 `ExpandEverything` 展开身份；会话对象在 AAL1 阶段仍会带上身份，只是 `DoesSessionSatisfy` 判定其未满足更高 AAL。

## 2. AMR 记录、AAL 推导与新会话构造

原文件 `session/session.go` L193-207：

```go
func (s *Session) SetAuthenticatorAssuranceLevel() {
	if len(s.AMR) == 0 {
		// No AMR is set
		s.AuthenticatorAssuranceLevel = identity.NoAuthenticatorAssuranceLevel
	}

	var isAAL1, isAAL2 bool
	for _, amr := range s.AMR {
		switch amr.AAL {
		case identity.AuthenticatorAssuranceLevel1:
			isAAL1 = true
		case identity.AuthenticatorAssuranceLevel2:
			isAAL2 = true
		// The following section is a graceful migration from Ory Kratos v0.9.
		//
```

- `SetAuthenticatorAssuranceLevel` 首先判断 `len(s.AMR) == 0`：此时把 AAL 设为 `aal0`（L194-197）。但函数没有在此分支 `return`，会继续执行后面的循环与兜底判断；因为 `AMR` 为空，循环不执行，`len(s.AMR) > 0` 也为假，`aal0` 得以保留。这是静态阅读可见的“无 return 但结果正确”写法。
- 随后遍历 `AMR`，将任意 `AAL=aal1` 记为 `isAAL1`、任意 `AAL=aal2` 记为 `isAAL2`（L199-205）。L206-208 原为 v0.9 之前缺少 AAL 字段的会话迁移分支注释与上游遗留标记注释，本段在 L207 结束，下一段从 L209 的 `case "":` 继续。

原文件 `session/session.go` L209-240：

```go
		case "":
			// Sessions before Ory Kratos 0.9 did not have the AAL
			// be part of the AMR.
			switch amr.Method {
			case identity.CredentialsTypeRecoveryLink:
			case identity.CredentialsTypeRecoveryCode:
				isAAL1 = true
			case identity.CredentialsTypeOIDC:
				isAAL1 = true
			case "v0.6_legacy_session":
				isAAL1 = true
			case identity.CredentialsTypePassword:
				isAAL1 = true
			case identity.CredentialsTypeWebAuthn:
				isAAL2 = true
			case identity.CredentialsTypeTOTP:
				isAAL2 = true
			case identity.CredentialsTypeLookup:
				isAAL2 = true
			}
		}
	}

	if isAAL1 && isAAL2 {
		s.AuthenticatorAssuranceLevel = identity.AuthenticatorAssuranceLevel2
	} else if isAAL1 {
		s.AuthenticatorAssuranceLevel = identity.AuthenticatorAssuranceLevel1
	} else if len(s.AMR) > 0 {
		// A fallback. If an AMR is set, but we did not satisfy the above, gracefully fall back to level 1.
		s.AuthenticatorAssuranceLevel = identity.AuthenticatorAssuranceLevel1
	}
}
```

- 对缺少 AAL 的旧 AMR 项（`case ""`），按方法名推断等级（L209-229）：`recovery_link`、`recovery_code`、`oidc`、`v0.6_legacy_session`、`password` 记为 AAL1；`webauthn`、`totp`、`lookup_secret` 记为 AAL2。注意 `recovery_link` 的 switch 分支为空——它没有设置 `isAAL1`（与 `recovery_code` 不同）；这是静态可见的不对称行为，旧恢复链接会话在该分支下不会提升 `isAAL1`，最终由 `len(s.AMR) > 0` 的兜底落到 AAL1。
- 汇总规则（L232-239）：同时有 AAL1 与 AAL2 方法 → `aal2`；只有 AAL1 → `aal1`；只要有 AMR 但上述都不满足 → 兜底 `aal1`。这意味着“任意一项 AAL2 方法 + 任意 AAL1 方法”即判定为 AAL2；`lookup_secret`/`totp`/`webauthn` 在 AMR 中会把会话推到 AAL2。

原文件 `session/session.go` L242-300：

```go
func NewInactiveSession() *Session {
	return &Session{
		ID:                          uuid.Nil,
		Token:                       x.OrySessionToken + randx.MustString(32, randx.AlphaNum),
		LogoutToken:                 x.OryLogoutToken + randx.MustString(32, randx.AlphaNum),
		Active:                      false,
		AuthenticatorAssuranceLevel: identity.NoAuthenticatorAssuranceLevel,
	}
}

func (s *Session) SetSessionDeviceInformation(r *http.Request) {
	device := Device{
		SessionID:  s.ID,
		IdentityID: new(s.IdentityID),
		IPAddress:  new(httpx.ClientIP(r)),
	}

	agent := r.Header["User-Agent"]
	if len(agent) > 0 {
		device.UserAgent = new(strings.Join(agent, " "))
	}

	var clientGeoLocation []string
	if r.Header.Get("Cf-Ipcity") != "" {
		clientGeoLocation = append(clientGeoLocation, r.Header.Get("Cf-Ipcity"))
	}
	if r.Header.Get("Cf-Ipcountry") != "" {
		clientGeoLocation = append(clientGeoLocation, r.Header.Get("Cf-Ipcountry"))
	}
	loc := strings.Join(clientGeoLocation, ", ")
	device.Location = &loc

	s.Devices = append(s.Devices, device)
}

func (s Session) Declassified() *Session {
	s.Identity = s.Identity.CopyWithoutCredentials()
	return &s
}

func (s *Session) IsActive() bool {
	return s.Active && s.ExpiresAt.After(time.Now()) && (s.Identity == nil || s.Identity.IsActive())
}

func (s *Session) Refresh(ctx context.Context, c lifespanProvider) *Session {
	s.ExpiresAt = time.Now().Add(c.SessionLifespan(ctx)).UTC()
	return s
}

func (s *Session) MarshalJSON() ([]byte, error) {
	type ss Session
	out := ss(*s)
	out.Active = s.IsActive()
	return json.Marshal(out)
}

func (s *Session) CanBeRefreshed(ctx context.Context, c refreshWindowProvider) bool {
	return s.ExpiresAt.Add(-c.SessionRefreshMinTimeLeft(ctx)).Before(time.Now())
}
```

- `NewInactiveSession` 生成 `Token = "ory_st_" + 32 位字母数字`、`LogoutToken = "ory_lo_" + 32 位字母数字`、`Active=false`、AAL 为 `aal0`，`ID` 为 `uuid.Nil`（L242-250）；前缀定义在 `x/token_prefixes.go` L6-7（`OrySessionToken="ory_st_"`、`OryLogoutToken="ory_lo_"`）。会话 ID 直到持久化时才分配。
- `SetSessionDeviceInformation` 取 `httpx.ClientIP(r)` 写入 IP；把 `r.Header["User-Agent"]` 数组用空格连接写入 UserAgent（L259-262）；若存在 `Cf-Ipcity` 与 `Cf-Ipcountry` 头则拼接为 Location（L264-272）；最后追加到 `s.Devices`（L274）。注意 Location 依赖 Cloudflare 头，攻击者可直接发送这两个头伪造设备地理信息；`User-Agent` 为空时保持 nil。
- `Declassified()` 通过 `CopyWithoutCredentials` 去掉身份中的凭证（L277-280），用于把会话交给 hook/日志/响应时避免泄露凭证 config；`PostLoginHook` 把完整会话存入 `classified` 并将去凭证版传给 hook（见注释 03）。
- `IsActive()` 返回 `s.Active && s.ExpiresAt.After(time.Now()) && (s.Identity == nil || s.Identity.IsActive())`（L282-284）。这行是把身份 `state` 纳入会话有效性的关键：持久化的 `active=true` 且未过期的会话，只要加载了身份且身份为 `inactive`，就判定为不活动。
- `Refresh` 把 `ExpiresAt` 设为 `now + SessionLifespan`（默认 24 小时，见第 6 节，L286-289）；`CanBeRefreshed` 判断 `ExpiresAt - SessionRefreshMinTimeLeft` 是否早于当前时间（L298-300），`SessionRefreshMinTimeLeft` 默认等于 `SessionLifespan`（`driver/config/config.go` L1410-1412）。默认配置下，会话在刚签发时 `ExpiresAt - 24h ≈ now`，几乎任何时刻都满足可刷新条件；若把该配置设短，则需要会话剩余时间小于阈值才允许延长。

## 3. Cookie 签发与请求取会话

原文件 `session/manager_http.go` L138-192：

```go
func (s *ManagerHTTP) IssueCookie(ctx context.Context, w http.ResponseWriter, r *http.Request, session *Session) (err error) {
	ctx, span := s.r.Tracer(ctx).Tracer().Start(ctx, "sessions.ManagerHTTP.IssueCookie")
	defer otelx.End(span, &err)

	cookie, err := s.r.CookieManager(ctx).Get(r, s.cookieName(ctx))
	// Fix for https://github.com/ory/kratos/issues/1695
	if err != nil && cookie == nil {
		return errors.WithStack(err)
	}

	if s.r.Config().SessionPath(ctx) != "" {
		cookie.Options.Path = s.r.Config().SessionPath(ctx)
	}

	if domain := s.r.Config().SessionDomain(ctx); domain != "" {
		cookie.Options.Domain = domain
	}

	if alias := s.r.Config().SelfPublicURL(ctx); s.r.Config().SelfPublicURL(ctx).String() != alias.String() {
		// If a domain alias is detected use that instead.
		cookie.Options.Domain = alias.Hostname()
		cookie.Options.Path = alias.Path
	}

	old, err := s.FetchFromRequest(ctx, r)
	if err != nil {
		// No session was set prior -> regenerate anti-csrf token
		_ = s.r.CSRFHandler().RegenerateToken(w, r)
	} else if old.Identity.ID != session.Identity.ID {
		// No session was set prior -> regenerate anti-csrf token
		_ = s.r.CSRFHandler().RegenerateToken(w, r)
	}

	if s.r.Config().SessionSameSiteMode(ctx) != 0 {
		cookie.Options.SameSite = s.r.Config().SessionSameSiteMode(ctx)
	}

	cookie.Options.MaxAge = 0
	if s.r.Config().SessionPersistentCookie(ctx) {
		if session.ExpiresAt.IsZero() {
			cookie.Options.MaxAge = int(s.r.Config().SessionLifespan(ctx).Seconds())
		} else {
			cookie.Options.MaxAge = int(time.Until(session.ExpiresAt).Seconds())
		}
	}

	cookie.Values["session_token"] = session.Token
	cookie.Values["expires_at"] = session.ExpiresAt.UTC().Format(time.RFC3339Nano)
	cookie.Values["nonce"] = randx.MustString(8, randx.Alpha) // Guarantee new kratos session identifier

	if err := cookie.Save(r, w); err != nil {
		return errors.WithStack(err)
	}
	return nil
}
```

- `IssueCookie` 通过 gorilla sessions 管理器获取/新建 cookie，按配置设置 `Path`、`Domain`；若 `SelfPublicURL` 与当前配置存在别名，会用该 URL 的 hostname 与 path 覆盖 cookie 域/路径（L142-160）。源码中 `SelfPublicURL.String() != alias.String()` 两边是同一表达式，静态上该条件看似恒假；此处按原文保留，不推断运行时一定不生效。
- 签发前调用 `FetchFromRequest`：若此前没有会话，或旧会话身份与新会话身份不同，则重新生成 CSRF token（L162-169）。这是登录/身份切换时的防会话固定措施之一；若旧会话无效但 cookie 仍存在，也会重新生成 CSRF。
- SameSite 若配置非零则覆盖（L171-173）；`MaxAge` 默认 0（浏览器会话 cookie），仅当 `SessionPersistentCookie` 为真时才设为 `SessionLifespan` 秒或到 `ExpiresAt` 的剩余秒数（L175-182）。默认配置下 cookie 是会话 cookie，但服务器端会话仍有 24 小时过期时间。
- 写入 cookie 的值包括 `session_token`、`expires_at`（RFC3339Nano UTC）与 `nonce`（8 位字母，L184-186）。`RefreshCookie`（L113-136，正文引用）仅在 cookie 省略的 `expires_at` 早于会话 `ExpiresAt` 时重新保存，用于 `/sessions/whoami` 时顺带延长浏览器 cookie 中的过期时间（而非数据库过期时间）。
- cookie 载荷由 gorilla sessions 的存储方式（默认 cookie store 或其它 `CookieManager` 配置）编码/签名；本专题未归档 `x/cookie_store` 与密钥配置，cookie 是否加密、是否能被客户端读取取决于部署的 `secrets.cookie` 与 `cookies` 设置，不能假设默认一定加密。

原文件 `session/manager_http.go` L211-277：

```go
func (s *ManagerHTTP) extractToken(r *http.Request) string {
	ctx, span := s.r.Tracer(r.Context()).Tracer().Start(r.Context(), "sessions.ManagerHTTP.extractToken")
	defer span.End()

	if token := r.Header.Get("X-Session-Token"); len(token) > 0 {
		return token
	}

	cookie, err := s.getCookie(r.WithContext(ctx))
	if err != nil {
		token, _ := bearerTokenFromRequest(r.WithContext(ctx))
		return token
	}

	token, ok := cookie.Values["session_token"].(string)
	if ok {
		return token
	}

	token, _ = bearerTokenFromRequest(r.WithContext(ctx))
	return token
}

func (s *ManagerHTTP) FetchFromRequestContext(ctx context.Context, r *http.Request) (_ *Session, err error) {
	ctx, span := s.r.Tracer(ctx).Tracer().Start(ctx, "sessions.ManagerHTTP.FetchFromRequestContext")
	otelx.End(span, &err)

	if sess, ok := ctx.Value(sessionInContextKey).(*Session); ok {
		return sess, nil
	}

	return s.FetchFromRequest(ctx, r)
}

func (s *ManagerHTTP) FetchFromRequest(ctx context.Context, r *http.Request) (_ *Session, err error) {
	ctx, span := s.r.Tracer(ctx).Tracer().Start(ctx, "sessions.ManagerHTTP.FetchFromRequest")
	defer func() {
		if e := new(ErrNoActiveSessionFound); errors.As(err, &e) {
			span.End()
		} else {
			otelx.End(span, &err)
		}
	}()

	token := s.extractToken(r.WithContext(ctx))
	if token == "" {
		return nil, errors.WithStack(NewErrNoCredentialsForSession())
	}

	se, err := s.r.SessionPersister().GetSessionByToken(ctx, token,
		// Don't change this unless you want bad performance down the line (because we constantly are unsure if we have the full data fetched or not).
		ExpandEverything, identity.ExpandEverything)
	if err != nil {
		if errors.Is(err, herodot.ErrNotFound) || errors.Is(err, sqlcon.ErrNoRows) {
			return nil, errors.WithStack(NewErrNoActiveSessionFound())
		}
		return nil, err
	}

	trace.SpanFromContext(ctx).AddEvent(events.NewSessionChecked(ctx, se.ID, se.IdentityID))

	if !se.IsActive() {
		return nil, errors.WithStack(NewErrNoActiveSessionFound())
	}

	return se, nil
}
```

- `extractToken`（L211-232）按优先级取 token：先请求头 `X-Session-Token`，再 cookie 中的 `session_token`，最后 `Authorization: Bearer`。任一来源命中即返回，因此同一请求同时带多种凭据时，优先级固定为头 > cookie > Bearer；检测上需要知道被采用的实际 token 才能准确对应会话。
- `FetchFromRequest` 取不到 token 时返回 `NewErrNoCredentialsForSession()`（无凭据而非无会话）；拿到 token 后调用 `GetSessionByToken(ctx, token, ExpandEverything, identity.ExpandEverything)`（L260-262），即在数据库查询时并行扩展设备和身份（`session/expand.go` 中 `ExpandEverything` 包含 Devices 与 Identity）。
- 查询无结果或不存在时返回 `NewErrNoActiveSessionFound()`，其它数据库错误原样返回（L263-268）；查到后记录 `NewSessionChecked` 事件（L270），再以 `se.IsActive()` 做最终活动判断，不活动同样返回 `NewErrNoActiveSessionFound()`（L272-274）。
- 因为 `GetSessionByToken` 会加载身份（`persister_session.go` L356-388 正文引用），`se.IsActive()` 中的 `s.Identity.IsActive()` 会把 `inactive` 身份过滤掉：即便数据库会话 `active=true` 且未过期，只要身份被 PATCH 为 `inactive`，该请求立即表现为无活动会话。反之，`GetSession` 只加载身份的条件是显式要求 `ExpandSessionIdentity`（见第 5 节）。

## 4. AAL 判定、会话激活与 HTTP 端点

原文件 `session/manager_http.go` L304-403：

```go
func (s *ManagerHTTP) DoesSessionSatisfy(ctx context.Context, sess *Session, requestedAAL string, opts ...ManagerOptions) (err error) {
	ctx, span := s.r.Tracer(ctx).Tracer().Start(ctx, "sessions.ManagerHTTP.DoesSessionSatisfy")
	defer otelx.End(span, &err)

	sess.SetAuthenticatorAssuranceLevel()

	// If we already have AAL2 there is no need to check further because it is the highest AAL.
	if sess.AuthenticatorAssuranceLevel == identity.AuthenticatorAssuranceLevel2 {
		return nil
	}

	managerOpts := &options{}
	for _, o := range opts {
		o(managerOpts)
	}

	loginURL := urlx.AppendPaths(s.r.Config().SelfPublicURL(ctx), "/self-service/login/browser")
	query := url.Values{
		"aal": {"aal2"},
	}

	// return to the requestURL if it was set
	if managerOpts.requestURL != "" {
		query.Set("return_to", managerOpts.requestURL)
	}

	loginURL.RawQuery = query.Encode()

	switch requestedAAL {
	case string(identity.AuthenticatorAssuranceLevel1):
		if sess.AuthenticatorAssuranceLevel >= identity.AuthenticatorAssuranceLevel1 {
			return nil
		}
		return NewErrAALNotSatisfied(loginURL.String())
	case config.HighestAvailableAAL:
		if sess.AuthenticatorAssuranceLevel == identity.AuthenticatorAssuranceLevel2 {
			// The session has AAL2, nothing to check.
			return nil
		}

		// The session is AAL1, we asked for `highest_available` AAL, so the only thing we can do
		// is actually check what authentication methods the identity has.
		if sess.Identity == nil {
			// This is nil if the session did not expand the identity field.
			sess.Identity, err = s.r.IdentityPool().GetIdentity(ctx, sess.IdentityID, identity.ExpandNothing)
			if err != nil {
				return err
			}
		}

		if aal, ok := sess.Identity.InternalAvailableAAL.ToAAL(); ok && aal == identity.AuthenticatorAssuranceLevel2 {
			// Identity gives us AAL2, but the session is still AAL1. We need to upgrade the session.
			return NewErrAALNotSatisfied(loginURL.String())
		}

		// Identity AAL is not 2, we refresh:

		// The identity was apparently fetched without credentials. Let's hydrate them.
		if len(sess.Identity.Credentials) == 0 {
			if err := s.r.PrivilegedIdentityPool().HydrateIdentityAssociations(ctx, sess.Identity, identity.ExpandCredentials); err != nil {
				return err
			}
		}

		// Great, now we determine the identity's available AAL
		if err := sess.Identity.SetAvailableAAL(ctx, s.r.IdentityManager()); err != nil {
			return err
		}

		// We override the result with our newly computed values
		available, valid := sess.Identity.InternalAvailableAAL.ToAAL()
		if !valid {
			// Unlikely to happen because SetAvailableAAL will either return an error, or a valid value - but not no error and an invalid value.
			return errors.WithStack(x.PseudoPanic.WithReasonf("Unable to determine available authentication methods for session: %s", sess.ID))
		}

		switch available {
		case identity.NoAuthenticatorAssuranceLevel:
			// The identity has AAL0, the session has AAL1, we're good.
			return nil
		case identity.AuthenticatorAssuranceLevel1:
			// The identity has AAL1, the session has AAL1, we're good.
			return nil
		case identity.AuthenticatorAssuranceLevel2:
			// The identity has AAL2, the session has AAL1, we need to upgrade the session.

			// Since we ended up here, it also means that `sess.Identity.InternalAvailableAAL` was `aal1` and is now `aal2`.
			// Let's update the database.
			if managerOpts.upsertAAL {
				if err := s.r.PrivilegedIdentityPool().UpdateIdentityColumns(ctx, sess.Identity, "available_aal"); err != nil {
					return err
				}
			}
		}

		return NewErrAALNotSatisfied(loginURL.String())
	}

	return errors.Errorf("requested unknown aal: %s", requestedAAL)
}
```

- `DoesSessionSatisfy` 先重新调用 `SetAuthenticatorAssuranceLevel()`（L308）。若会话已是 AAL2，直接返回 nil（L310-313），因为当前最高 AAL 为 2。
- 构造登录升级地址 `/self-service/login/browser?aal=aal2`，并可选附加 `return_to=requestURL`（L320-330）。`requestedAAL` 分支（L332-402）：
  - 请求 `aal1`：会话 AAL ≥ aal1 则通过，否则返回 `ErrAALNotSatisfied`（带登录升级 URL）。
  - 请求 `highest_available`：会话 AAL1 时，若身份未加载则按 `ExpandNothing` 加载身份（L346-352）；若身份 `InternalAvailableAAL` 为 aal2，返回 `ErrAALNotSatisfied`（L354-357）。
  - 若身份可用 AAL 未知，则用特权身份池补全凭证、调用 `SetAvailableAAL` 重新计算（L361-371）；计算后若为 `aal2`，在 `UpsertAAL` 选项下把 `available_aal` 回写数据库（L392-396），然后返回 `ErrAALNotSatisfied` 要求升级；若身份可用 AAL 是 `aal0`/`aal1`，会话 AAL1 已满足，返回 nil（L380-386）。
  - 其它 `requestedAAL` 值返回“requested unknown aal”错误（L402）。
- 静态注意点：`highest_available` 分支在身份可用 AAL 为 `aal2` 时始终返回升级错误，即使 `sess.Identity` 之前没有加载——这是设计上要求 AAL1 会话去完成第二因素；`SessionWhoAmIAAL` 的默认值是空字符串（配置未设），此时 `DoesSessionSatisfy` 会落入 `default` 返回 unknown aal；只有显式配置 `aal1`/`aal2`/`highest_available` 才生效（配置定义见 `driver/config/config.go` L99、L1386-1388）。

原文件 `session/manager_http.go` L454-490：

```go
func (s *ManagerHTTP) ActivateSession(r *http.Request, session *Session, i *identity.Identity, authenticatedAt time.Time) (err error) {
	ctx, span := s.r.Tracer(r.Context()).Tracer().Start(r.Context(), "sessions.ManagerHTTP.ActivateSession", trace.WithAttributes(
		attribute.String("session.id", session.ID.String()),
		attribute.String("identity.id", session.ID.String()),
		attribute.String("authenticated_at", session.ID.String()),
	))
	defer otelx.End(span, &err)

	if i == nil {
		return errors.WithStack(x.PseudoPanic.WithReasonf("Identity must not be nil when activating a session."))
	}

	if !i.IsActive() {
		return errors.WithStack(ErrIdentityDisabled.WithDetail("identity_id", i.ID))
	}

	if err := s.r.IdentityManager().RefreshAvailableAAL(ctx, i); err != nil {
		return err
	}

	session.Identity = i
	session.IdentityID = i.ID

	session.Active = true
	session.IssuedAt = authenticatedAt
	session.ExpiresAt = authenticatedAt.Add(s.r.Config().SessionLifespan(ctx))
	session.AuthenticatedAt = authenticatedAt

	session.SetSessionDeviceInformation(r.WithContext(ctx))
	session.SetAuthenticatorAssuranceLevel()

	span.SetAttributes(
		attribute.String("identity.available_aal", session.Identity.InternalAvailableAAL.String),
	)

	return nil
}
```

- `ActivateSession` 要求身份非 nil（nil 触发 `PseudoPanic`，L462-464）；要求 `i.IsActive()`，否则返回 `ErrIdentityDisabled`（L466-468；错误定义在 `session/error.go` L26，HTTP 401 “identity is disabled”）。
- 随后调用 `IdentityManager().RefreshAvailableAAL` 刷新身份可用 AAL（L470-472），把身份挂到会话并设置 `IdentityID`、`Active=true`、`IssuedAt=AuthenticatedAt=authenticatedAt`、`ExpiresAt=authenticatedAt + SessionLifespan`（L474-480）。
- 调用 `SetSessionDeviceInformation` 追加设备记录，并重新计算 AAL（L482-483）。由于 `AuthenticatedAt` 每次激活都被设为 `authenticatedAt`，AAL2 登录会刷新 `AuthenticatedAt`，从而重新获得完整的特权设置窗口（`SelfServiceFlowSettingsPrivilegedSessionMaxAge`）。
- L455-459 的 span 属性把 `identity.id` 与 `authenticated_at` 都设成了 `session.ID.String()`，是静态可见的遥测属性复制错误（不影响认证结果，但会让日志/追踪中的属性不可靠）。

原文件 `session/handler.go` L211-273：

```go
func (h *Handler) whoami(w http.ResponseWriter, r *http.Request) {
	ctx, span := h.r.Tracer(r.Context()).Tracer().Start(r.Context(), "sessions.Handler.whoami")
	defer span.End()

	s, err := h.r.SessionManager().FetchFromRequest(ctx, r)
	c := h.r.Config()
	if err != nil {
		// We cache errors (and set cache header only when configured) where no session was found.
		if noSess := new(ErrNoActiveSessionFound); c.SessionWhoAmICaching(ctx) && errors.As(err, &noSess) && noSess.CredentialsMissing {
			w.Header().Set("Ory-Session-Cache-For", fmt.Sprintf("%d", int64(time.Minute.Seconds())))
		}

		h.r.Logger().WithRequest(r).WithError(err).Info("No valid session found.")
		h.r.Writer().WriteError(w, r, ErrNoSessionFound.WithWrap(err))
		return
	}

	var aalErr *ErrAALNotSatisfied
	if err := h.r.SessionManager().DoesSessionSatisfy(ctx, s, c.SessionWhoAmIAAL(ctx),
		// For the time being we want to update the AAL in the database if it is unset.
		UpsertAAL,
	); errors.As(err, &aalErr) {
		h.r.Logger().WithRequest(r).WithError(err).Info("Session was found but AAL is not satisfied for calling this endpoint.")
		h.r.Writer().WriteError(w, r, err)
		return
	} else if err != nil {
		h.r.Logger().WithRequest(r).WithError(err).Info("No valid session cookie found.")
		h.r.Writer().WriteError(w, r, herodot.ErrUnauthorized.WithWrap(err).WithReasonf("Unable to determine AAL."))
		return
	}

	// s.Devices = nil
	s.Identity = s.Identity.CopyWithoutCredentials()

	tokenizeTemplate := r.URL.Query().Get("tokenize_as")
	if tokenizeTemplate != "" {
		if err := h.r.SessionTokenizer().TokenizeSession(ctx, tokenizeTemplate, s); err != nil {
			h.r.Writer().WriteError(w, r, err)
			return
		}
	}

	// Set userId as the X-Kratos-Authenticated-Identity-Id header.
	w.Header().Set("X-Kratos-Authenticated-Identity-Id", s.Identity.ID.String())

	// Set Cache header only when configured, and when no tokenization is requested.
	if c.SessionWhoAmICaching(ctx) && len(tokenizeTemplate) == 0 {
		expiry := time.Until(s.ExpiresAt)
		if c.SessionWhoAmICachingMaxAge(ctx) > 0 && expiry > c.SessionWhoAmICachingMaxAge(ctx) {
			expiry = c.SessionWhoAmICachingMaxAge(ctx)
		}

		w.Header().Set("Ory-Session-Cache-For", fmt.Sprintf("%0.f", expiry.Seconds()))
	}

	if err := h.r.SessionManager().RefreshCookie(ctx, w, r, s); err != nil {
		h.r.Logger().WithRequest(r).WithError(err).Info("Could not re-issue cookie.")
		h.r.Writer().WriteError(w, r, err)
		return
	}

	h.r.Writer().Write(w, r, s)
}
```

- `whoami` 通过 `FetchFromRequest` 取会话；取不到时若 `SessionWhoAmICaching` 开启且错误为无活动会话（且 `CredentialsMissing` 为真）设置 `Ory-Session-Cache-For` 为 60 秒，并记录“No valid session found.”后返回无会话错误（L215-226）。这意味着缓存头可能让反向代理缓存 401 响应。
- 取得会话后调用 `DoesSessionSatisfy(s, SessionWhoAmIAAL, UpsertAAL)`；AAL 不满足时写回 `ErrAALNotSatisfied`（通常带重定向信息）并记录日志；其它错误映射为 401 “Unable to determine AAL.”（L228-240）。
- L243 调用 `s.Identity = s.Identity.CopyWithoutCredentials()`，在响应前移除身份凭证配置，避免把密码哈希、TOTP 密钥、OIDC 令牌等返回给客户端；随后处理 `tokenize_as` 查询参数，把会话换成 tokenized 形式（L245-251）。
- 设置响应头 `X-Kratos-Authenticated-Identity-Id` 为身份 ID（L253-254）；若启用 `SessionWhoAmICaching` 且未请求 tokenization，按会话剩余过期时间与 `SessionWhoAmICachingMaxAge` 设置 `Ory-Session-Cache-For`（L256-264）；最后调用 `RefreshCookie` 重新签发/续期 cookie 并写出会话 JSON（L266-272）。

原文件 `session/handler.go` L309-321：

```go
func (h *Handler) deleteIdentitySessions(w http.ResponseWriter, r *http.Request) {
	iID, err := uuid.FromString(r.PathValue("id"))
	if err != nil {
		h.r.Writer().WriteError(w, r, herodot.ErrBadRequest.WithError(err.Error()).WithDebug("could not parse UUID"))
		return
	}
	if err := h.r.SessionPersister().DeleteSessionsByIdentity(r.Context(), iID); err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	w.WriteHeader(http.StatusNoContent)
}
```

- 管理端 `DELETE /admin/identities/{id}/sessions` 解析身份 UUID 后调用 `SessionPersister().DeleteSessionsByIdentity`（L309-321），返回 204。
- 该端点是**物理删除**该身份所有会话（`persister_session.go` L325-344 中执行 `DELETE FROM sessions`，正文引用），与会话撤销（`active=false`）不同；数据库外键或其它表引用可能影响删除结果，源码在此处未做额外清理。

原文件 `session/handler.go` L550-563：

```go
func (h *Handler) disableSession(w http.ResponseWriter, r *http.Request) {
	sID, err := uuid.FromString(r.PathValue("id"))
	if err != nil {
		h.r.Writer().WriteError(w, r, herodot.ErrBadRequest.WithError(err.Error()).WithDebug("could not parse UUID"))
		return
	}

	if err := h.r.SessionPersister().RevokeSessionById(r.Context(), sID); err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	h.r.Writer().WriteCode(w, r, http.StatusNoContent, nil)
}
```

- 管理端 `DELETE /admin/sessions/{id}` 调用 `RevokeSessionById` 将会话标记为 `active=false`（L550-563），返回 204。与上一段对比：按身份删除会话是硬删除，按会话 ID 删除是软撤销，数据仍可在数据库中查到。

原文件 `session/handler.go` L696-711：

```go
func (h *Handler) deleteMySessions(w http.ResponseWriter, r *http.Request) {
	s, err := h.r.SessionManager().FetchFromRequest(r.Context(), r)
	if err != nil {
		h.r.Logger().WithRequest(r).WithError(err).Info("No valid session cookie found.")
		h.r.Writer().WriteError(w, r, herodot.ErrUnauthorized.WithWrap(err).WithReasonf("No valid session cookie found."))
		return
	}

	n, err := h.r.SessionPersister().RevokeSessionsIdentityExcept(r.Context(), s.IdentityID, s.ID)
	if err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	h.r.Writer().WriteCode(w, r, http.StatusOK, &deleteMySessionsCount{Count: n})
}
```

- 自服务端 `DELETE /sessions` 要求当前请求有有效会话（`FetchFromRequest` 失败返回 401），随后调用 `RevokeSessionsIdentityExcept(ctx, s.IdentityID, s.ID)` 撤销“除当前会话外”的同身份其它会话，并返回撤销数量 `{count: n}`（L696-711）。
- 结合 `SessionDestroyer` hook，形成两条“保留当前、撤销其它”路径：设置/登录/恢复 hook 主动撤销，或用户手动调用该端点。撤销为 `active=false`，不会改变当前会话 cookie。

原文件 `session/handler.go` L758-789：

```go
func (h *Handler) deleteMySession(w http.ResponseWriter, r *http.Request) {
	sid := r.PathValue("id")
	if sid == "whoami" {
		// Special case where we actually want to handle the whoami endpoint.
		h.whoami(w, r)
		return
	}

	s, err := h.r.SessionManager().FetchFromRequest(r.Context(), r)
	if err != nil {
		h.r.Logger().WithRequest(r).WithError(err).Info("No valid session cookie found.")
		h.r.Writer().WriteError(w, r, herodot.ErrUnauthorized.WithWrap(err).WithReasonf("No valid session cookie found."))
		return
	}

	sessionID, err := uuid.FromString(sid)
	if err != nil {
		h.r.Writer().WriteError(w, r, herodot.ErrBadRequest.WithError(err.Error()).WithDebug("could not parse UUID"))
		return
	}
	if sessionID == s.ID {
		h.r.Writer().WriteError(w, r, herodot.ErrBadRequest.WithError("cannot revoke current session").WithDebug("use the logout flow instead"))
		return
	}

	if err := h.r.SessionPersister().RevokeSession(r.Context(), s.Identity.ID, sessionID); err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	h.r.Writer().WriteCode(w, r, http.StatusNoContent, nil)
}
```

- `DELETE /sessions/{id}` 先处理 `id == "whoami"` 的特殊路由（转调 `whoami`），再要求当前会话有效（L758-771）；解析目标 UUID 后拒绝撤销当前会话本身（400 “cannot revoke current session”，并提示改用 logout flow，L778-781）。
- 通过 `RevokeSession(ctx, s.Identity.ID, sessionID)`（L783）撤销目标会话；持久层（`persister_session.go` L457-474，正文引用）在 `UPDATE sessions SET active = false WHERE id = ? AND identity_id = ? AND nid = ?` 中同时限定身份 ID 与网络 ID，防止跨身份撤销。
- 该端点不会真正删除会话数据；与注销端点（`/self-service/logout`）区别在于注销还会清 cookie、重新生成 CSRF 并重定向。

## 5. SQL 持久层：读取、延长与批量撤销

原文件 `persistence/sql/persister_session.go` L38-68：

```go
func (p *Persister) GetSession(ctx context.Context, sid uuid.UUID, expandables session.Expandables) (_ *session.Session, err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.GetSession")
	defer otelx.End(span, &err)

	var s session.Session
	s.Devices = make([]session.Device, 0)
	nid := p.NetworkID(ctx)

	q := p.GetConnection(ctx).Q()
	// if len(expandables) > 0 {
	if expandables.Has(session.ExpandSessionDevices) {
		q = q.Eager(expandables.ToEager()...)
	}

	if err := q.Where("id = ? AND nid = ?", sid, nid).First(&s); err != nil {
		return nil, sqlcon.HandleError(err)
	}

	if expandables.Has(session.ExpandSessionIdentity) {
		// This is needed because of how identities are fetched from the store (if we use eager not all fields are
		// available!).
		i, err := p.GetIdentity(ctx, s.IdentityID, identity.ExpandDefault)
		if err != nil {
			return nil, err
		}
		s.Identity = i
	}

	s.Active = s.IsActive()
	return &s, nil
}
```

- `GetSession` 只按 `id` + `nid` 查询会话（L52），先按 `ExpandSessionDevices` 决定是否 eager 加载设备（L48-50）；若要求 `ExpandSessionIdentity`，会额外用 `GetIdentity(..., ExpandDefault)` 加载身份并赋给 `s.Identity`（L56-64）。
- 最后一行 `s.Active = s.IsActive()`（L66）会用“数据库 active 字段 + 过期时间 + 已加载身份状态”覆盖内存 `Active`。这导致 `GetSession` 返回的 `active` 可能是计算后的 false，即使数据库列仍为 true；排查 API 返回 `active:false` 时应结合 `expires_at` 与身份 `state` 判断。
- 查询条件含 `nid`，多网络/多租户环境必须带正确网络 ID；本专题按单网络语义说明。

原文件 `persistence/sql/persister_session.go` L179-231：

```go
func (p *Persister) ExtendSession(ctx context.Context, sessionID uuid.UUID) (err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.ExtendSession")
	defer otelx.End(span, &err)

	nid := p.NetworkID(ctx)
	s := new(session.Session)
	var didRefresh bool
	if err := errors.WithStack(p.Transaction(ctx, func(ctx context.Context, tx *pop.Connection) (err error) {
		lockBehavior := ""
		if tx.Dialect.Name() == dbal.DriverCockroachDB {
			// SKIP LOCKED returns no rows if the row is locked by another transaction.
			lockBehavior = "FOR UPDATE SKIP LOCKED"
		}

		if err := tx.
			Where(
				// We make use of the fact that CRDB supports FOR UPDATE as part of the WHERE clause.
				fmt.Sprintf("id = ? AND nid = ? %s", lockBehavior),
				sessionID, nid,
			).First(s); err != nil {

			// This is a special case for CockroachDB. If the row is locked, we do not see the session. Therefor we return
			// a 404 not found error indicating to the user that the session might already be updated by someone else.
			if errors.Is(err, sqlcon.ErrNoRows) && tx.Dialect.Name() == dbal.DriverCockroachDB {
				return errors.WithStack(herodot.ErrNotFound.WithReason("The session you are trying to extend is already being extended by another request or does not exist."))
			}

			return sqlcon.HandleError(err)
		}

		if !s.CanBeRefreshed(ctx, p.r.Config()) {
			// This prevents excessive writes to the database.
			return nil
		}

		didRefresh = true
		s = s.Refresh(ctx, p.r.Config())

		if _, err := tx.Where("id = ? AND nid = ?", sessionID, nid).UpdateQuery(s, "expires_at"); err != nil {
			return sqlcon.HandleError(err)
		}

		return nil
	})); err != nil {
		return err
	}

	if didRefresh {
		trace.SpanFromContext(ctx).AddEvent(events.NewSessionLifespanExtended(ctx, s.ID, s.IdentityID, s.ExpiresAt))
	}

	return nil
}
```

- `ExtendSession` 在事务中读取会话；CockroachDB 下使用 `FOR UPDATE SKIP LOCKED`，若行被其它事务锁定则返回 404 “already being extended by another request or does not exist”（L187-206）。其它数据库（PostgreSQL/MySQL/SQLite）使用不带锁的查询，但仍在事务内。
- 只有 `CanBeRefreshed` 为真时才刷新 `ExpiresAt`（L209-215），避免过于频繁写库；刷新时只更新 `expires_at` 列（L217-219），不改 `authenticated_at`，也不延长 `AuthenticatedAt`，因此会话延长不等于重新认证。
- 刷新成功后记录 `NewSessionLifespanExtended` 事件（L226-228）。管理端 `PATCH /admin/sessions/{id}/extend`（`session/handler.go` L943-970，正文引用）调用本函数；默认 `FeatureFlagFasterSessionExtend` 为 false 时还会返回续期后的会话对象。
- 默认 `SessionRefreshMinTimeLeft = SessionLifespan`（24 小时），因此一个尚未过期的 24 小时会话在几乎任何时刻都可被延长；若配置为较短窗口，则仅在剩余时间低于该窗口时延长。延长后的过期时间从当前时间重新计算为 `now + SessionLifespan`。

原文件 `persistence/sql/persister_session.go` L476-494：

```go
// RevokeSessionsIdentityExcept marks all except the given session of an identity inactive.
func (p *Persister) RevokeSessionsIdentityExcept(ctx context.Context, iID, sID uuid.UUID) (res int, err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.RevokeSessionsIdentityExcept")
	defer otelx.End(span, &err)

	//#nosec G201 -- TableName is static
	count, err := p.GetConnection(ctx).RawQuery(fmt.Sprintf(
		"UPDATE %s SET active = false WHERE identity_id = ? AND id != ? AND nid = ?",
		session.Session{}.TableName(),
	),
		iID,
		sID,
		p.NetworkID(ctx),
	).ExecWithCount()
	if err != nil {
		return 0, sqlcon.HandleError(err)
	}
	return count, nil
}
```

- `RevokeSessionsIdentityExcept` 执行 `UPDATE sessions SET active = false WHERE identity_id = ? AND id != ? AND nid = ?`（L482-489），返回受影响行数。它不会检查过期时间，因此已过期但 `active=true` 的行也会被计入/更新。
- 该 SQL 没有限制只更新未过期会话，也不删除记录；会话数据保留供审计，但 `FetchFromRequest` 的 `IsActive()` 已因 `active=false` 拒绝。撤销操作本身没有事件日志（与 `ExtendSession` 不同），若需检测“批量撤销”只能依赖 API 访问日志或数据库审计。

## 6. 连续性 Cookie、重定向安全与配置默认值

原文件 `continuity/manager_cookie.go` L47-116：

```go
func (m *ManagerCookie) Pause(ctx context.Context, w http.ResponseWriter, r *http.Request, name string, opts ...ManagerOption) (err error) {
	ctx, span := m.d.Tracer(ctx).Tracer().Start(ctx, "continuity.ManagerCookie.Pause")
	defer otelx.End(span, &err)
	if len(name) == 0 {
		return errors.Errorf("continuity container name must be set")
	}

	o, err := newManagerOptions(opts)
	if err != nil {
		return err
	}
	c := NewContainer(name, *o)

	if err := m.d.ContinuityPersister().SaveContinuitySession(ctx, c); err != nil {
		return errors.WithStack(err)
	}

	if err := x.SessionPersistValues(w, r, m.d.ContinuityCookieManager(ctx), CookieName, map[string]interface{}{
		name: c.ID.String(),
	}); err != nil {
		return err
	}

	return nil
}

func (m *ManagerCookie) Continue(ctx context.Context, w http.ResponseWriter, r *http.Request, name string, opts ...ManagerOption) (container *Container, err error) {
	ctx, span := m.d.Tracer(ctx).Tracer().Start(ctx, "continuity.ManagerCookie.Continue")
	defer otelx.End(span, &err)

	container, err = m.container(ctx, w, r, name)
	if err != nil {
		return nil, err
	}

	o, err := newManagerOptions(opts)
	if err != nil {
		return nil, err
	}

	if err := container.Valid(o.iid); err != nil {
		return nil, err
	}

	if o.payloadRaw != nil && container.Payload != nil {
		if err := json.NewDecoder(bytes.NewBuffer(container.Payload)).Decode(o.payloadRaw); err != nil {
			return nil, errors.WithStack(err)
		}
	}

	if o.setExpiresIn > 0 {
		if err := m.d.ContinuityPersister().SetContinuitySessionExpiry(
			ctx,
			container.ID,
			time.Now().UTC().Add(o.setExpiresIn).Truncate(time.Second),
		); err != nil && !errors.Is(err, sqlcon.ErrNoRows) {
			return nil, err
		}
	} else {
		if err := x.SessionUnsetKey(w, r, m.d.ContinuityCookieManager(ctx), CookieName, name); err != nil {
			return nil, err
		}

		if err := m.d.ContinuityPersister().DeleteContinuitySession(ctx, container.ID); err != nil && !errors.Is(err, sqlcon.ErrNoRows) {
			return nil, err
		}
	}

	return container, nil
}
```

- `ManagerCookie` 使用固定 Cookie 名 `ory_kratos_continuity`（同文件 L29）在浏览器 cookie 中保存“流程暂停点”：`Pause` 生成 `Container` 并通过 `ContinuityPersister().SaveContinuitySession` 落库，再把 `name → container.ID` 写入 cookie（L47-71）。
- `Continue` 先从 cookie 读容器并做 `container.Valid(o.iid)` 校验（要求命名、过期时间与身份匹配，L73-89）；如提供 `payloadRaw` 则从容器 `Payload` 反序列化（L91-95）；若指定 `setExpiresIn` 则更新容器过期时间，否则删除 cookie 中该键并删除数据库容器（L97-113）。这使同一流程暂停点一次性使用（默认 `ttl` 10 分钟，`continuity/manager.go` L39-42）。
- 错误 `ErrNotResumable`（同文件 L24-27）文案把缺少/失效 cookie 视为“安全违规并被阻止”。连续性 cookie 不是认证凭据，但它可以把浏览器绑定回一个待完成的 OIDC/登录/设置流程上下文；若被窃取或预测，可能被用于流程劫持（需结合 cookie 存储密钥与会话绑定判断）。

原文件 `x/token_prefixes.go` L1-7：

```go
// Copyright © 2023 Ory Corp
// SPDX-License-Identifier: Apache-2.0

package x

const OrySessionToken = "ory_st_"
const OryLogoutToken = "ory_lo_"
```

- 会话 token 固定前缀 `ory_st_`（L6），注销 token 固定前缀 `ory_lo_`（L7）。结合 `NewInactiveSession` 的 32 位 `randx.MustString(..., randx.AlphaNum)` 随机部分，token 总长度为 39 字符。
- 检测时可通过前缀在日志、请求头、URL（注销链接）中识别 Kratos 会话/注销 token；但不应把“出现该前缀”当作泄露证据，因为它是正常协议格式。

原文件 `x/redir/secure_redirect.go` L105-150：

```go
func SecureRedirectTo(r *http.Request, defaultReturnTo *url.URL, opts ...SecureRedirectOption) (returnTo *url.URL, err error) {
	o := &secureRedirectOptions{defaultReturnTo: defaultReturnTo}
	for _, opt := range opts {
		opt(o)
	}

	if len(o.allowlist) == 0 {
		return o.defaultReturnTo, nil
	}

	source := x.RequestURL(r)
	if o.sourceURL != "" {
		source, err = url.ParseRequestURI(o.sourceURL)
		if err != nil {
			return nil, errors.WithStack(herodot.ErrInternalServerError.WithWrap(err).WithReasonf("Unable to parse the original request URL: %s", err))
		}
	}

	rawReturnTo := cmp.Or(o.returnTo, source.Query().Get("return_to"))
	if rawReturnTo == "" {
		return o.defaultReturnTo, nil
	}

	returnTo, err = url.Parse(rawReturnTo)
	if err != nil {
		return nil, errors.WithStack(herodot.ErrBadRequest.WithWrap(err).WithReasonf("Unable to parse the return_to query parameter as an URL: %s", err))
	}

	returnTo.Host = cmp.Or(returnTo.Host, o.defaultReturnTo.Host)
	returnTo.Scheme = cmp.Or(returnTo.Scheme, o.defaultReturnTo.Scheme)

	for _, allowed := range o.allowlist {
		if strings.EqualFold(allowed.Scheme, returnTo.Scheme) &&
			SecureRedirectToIsAllowedHost(returnTo, allowed) &&
			strings.HasPrefix(
				cmp.Or(returnTo.Path, "/"),
				cmp.Or(allowed.Path, "/")) {
			return returnTo, nil
		}
	}

	return nil, errors.WithStack(herodot.ErrBadRequest.
		WithID(text.ErrIDRedirectURLNotAllowed).
		WithReasonf("Requested return_to URL %q is not allowed.", returnTo),
	)
}
```

- `SecureRedirectTo` 在没有 allowlist 时直接返回默认 return_to（L111-113），即若配置 `selfservice.allowed_return_urls` 为空且没有传入其它允许 URL，则不校验？实际上调用方通常会同时传入 `SecureRedirectAllowSelfServiceURLs(SelfPublicURL)` 等选项，使 allowlist 至少包含自服务 URL（见注释 03 各 `SecureRedirectTo` 调用）。
- 读取 `return_to`（options 显式值或来源 URL 查询参数，L123-126）；若为空返回默认；解析后对缺失的 host/scheme 用默认返回地址补齐（L128-134）。
- 校验要求 scheme 大小写不敏感相等、host 匹配 `SecureRedirectToIsAllowedHost`、且路径前缀以允许 URL 的路径开头（L136-144）；不匹配返回 400 `ErrIDRedirectURLNotAllowed`（L146-149）。这防止了常见开放重定向，但 `return_to` 中的查询参数、片段不参与路径前缀校验；若允许域名本身配置过宽，风险由配置承担。
- `SecureRedirectToIsAllowedHost` 与 `TakeOverReturnToParameter` 在同文件 L74-103（正文引用），分别处理子域匹配与把旧 URL 的 return_to 迁移到新 URL；本注释未逐行节选。

原文件 `driver/config/config.go` L998-1005：

```go
// SessionLifespan returns time.Hour*24 when the value is not set.
func (p *Config) SessionLifespan(ctx context.Context) time.Duration {
	return p.GetProvider(ctx).DurationF(ViperKeySessionLifespan, time.Hour*24)
}

func (p *Config) SessionPersistentCookie(ctx context.Context) bool {
	return p.GetProvider(ctx).Bool(ViperKeySessionPersistentCookie)
}
```

- `SessionLifespan` 默认 24 小时（`time.Hour*24`，L998-1001）；`SessionPersistentCookie` 无默认值，读取布尔配置（未设即 false，L1003-1005）。
- 同文件 L1038-1048 把登录、设置、注册请求流程的默认有效期都设为 1 小时（`SelfServiceFlowLoginRequestLifespan`、`SelfServiceFlowSettingsFlowLifespan`、`SelfServiceFlowRegistrationRequestLifespan`）；L1316-1318 的 `LinkLifespan` 默认 1 小时、L1324-1330 的 `CodeLifespan` 默认 1 小时且 `CodeMaxSubmissions` 默认 5（正文引用，未单独节选）。这些默认值直接决定验证码/链接与流程过期窗口。

原文件 `driver/config/config.go` L1348-1412：

```go
func (p *Config) SelfServiceFlowSettingsPrivilegedSessionMaxAge(ctx context.Context) time.Duration {
	return p.GetProvider(ctx).DurationF(ViperKeySelfServiceSettingsPrivilegedAuthenticationAfter, time.Hour)
}

func (p *Config) SessionSameSiteMode(ctx context.Context) http.SameSite {
	if !p.GetProvider(ctx).Exists(ViperKeySessionSameSite) {
		return p.CookieSameSiteMode(ctx)
	}

	switch p.GetProvider(ctx).StringF(ViperKeySessionSameSite, "Lax") {
	case "Lax":
		return http.SameSiteLaxMode
	case "Strict":
		return http.SameSiteStrictMode
	case "None":
		return http.SameSiteNoneMode
	}
	return http.SameSiteDefaultMode
}

func (p *Config) SessionDomain(ctx context.Context) string {
	if !p.GetProvider(ctx).Exists(ViperKeySessionDomain) {
		return p.CookieDomain(ctx)
	}
	return p.GetProvider(ctx).String(ViperKeySessionDomain)
}

func (p *Config) SessionCookieSecure(ctx context.Context) bool {
	if !p.GetProvider(ctx).Exists(ViperKeySessionSecure) {
		return !p.IsInsecureDevMode(ctx)
	}
	return p.GetProvider(ctx).Bool(ViperKeySessionSecure)
}

func (p *Config) CookieDomain(ctx context.Context) string {
	return p.GetProvider(ctx).String(ViperKeyCookieDomain)
}

func (p *Config) SessionWhoAmIAAL(ctx context.Context) string {
	return p.GetProvider(ctx).String(ViperKeySessionWhoAmIAAL)
}

func (p *Config) SessionWhoAmICaching(ctx context.Context) bool {
	return p.GetProvider(ctx).Bool(ViperKeySessionWhoAmICaching)
}

func (p *Config) FeatureFlagFasterSessionExtend(ctx context.Context) bool {
	return p.GetProvider(ctx).Bool(ViperKeyFeatureFlagFasterSessionExtend)
}

func (p *Config) SessionWhoAmICachingMaxAge(ctx context.Context) time.Duration {
	return p.GetProvider(ctx).DurationF(ViperKeySessionWhoAmICachingMaxAge, 0)
}

func (p *Config) UseContinueWithTransitions(ctx context.Context) bool {
	return p.GetProvider(ctx).Bool(ViperKeyUseContinueWithTransitions)
}

func (p *Config) ChooseRecoveryAddress(ctx context.Context) bool {
	return p.GetProvider(ctx).Bool(ViperKeyChooseRecoveryAddress)
}

func (p *Config) SessionRefreshMinTimeLeft(ctx context.Context) time.Duration {
	return p.GetProvider(ctx).DurationF(ViperKeySessionRefreshMinTimeLeft, p.SessionLifespan(ctx))
}
```

- `SelfServiceFlowSettingsPrivilegedSessionMaxAge` 默认 1 小时（L1348-1350）：特权设置操作要求 `AuthenticatedAt + 该时长 > now`。
- `SessionSameSiteMode` 若未显式配置 `session.cookie.same_site`，回退到全局 `CookieSameSiteMode`（L1352-1355）；`SessionDomain`、`SessionPath` 同样回退到全局 cookie 配置（L1368-1373、L1430-1435）；`SessionCookieSecure` 在未配置时返回 `!IsInsecureDevMode`（L1375-1380），即默认要求 HTTPS，除非处于不安全的开发模式。
- `SessionWhoAmIAAL` 直接读取字符串，无默认（L1386-1388）；`SessionWhoAmICaching` 无默认（false，L1390-1392）；`SessionWhoAmICachingMaxAge` 默认 0（L1398-1400）；`UseContinueWithTransitions` 无默认（false，L1402-1404）；`ChooseRecoveryAddress` 无默认（false，L1406-1408）。
- `SessionRefreshMinTimeLeft` 默认取 `SessionLifespan`（即 24 小时，L1410-1412）；`SelfServiceSettingsRequiredAAL` 直接读字符串无默认（L1414-1416）；全局 `CookieSameSiteMode` 默认 `Lax`（L1418-1428）；`CookieSecure` 默认 `!IsInsecureDevMode`（L1441-1446）。
- 这说明默认部署下 `SameSite=Lax`、`Secure=true`（非 dev）；若会话 cookie 在跨站 POST 场景需要发送，部署方可能显式设为 `None`（通常还要求 `Secure`），这会改变 CSRF 防护边界；检测/审计应核对实际配置而非假设默认。

## 7. 注销流程

原文件 `selfservice/flow/logout/handler.go` L233-265：

```go
func (h *Handler) performNativeLogout(w http.ResponseWriter, r *http.Request) {
	var p performNativeLogoutBody
	if err := decoderx.Decode(r, &p,
		decoderx.HTTPJSONDecoder(),
		decoderx.HTTPDecoderAllowedMethods("DELETE")); err != nil {
		h.d.Writer().WriteError(w, r, err)
		return
	}
	sess, err := h.d.SessionPersister().GetSessionByToken(r.Context(), p.SessionToken, session.ExpandNothing, identity.ExpandNothing)
	if err != nil {
		if errors.Is(err, sqlcon.ErrNoRows) {
			h.d.Writer().WriteError(w, r, errors.WithStack(herodot.ErrForbidden.WithReason("The provided Ory Session Token could not be found, is invalid, or otherwise malformed.")))
			return
		}

		h.d.Writer().WriteError(w, r, err)
		return
	}

	if err := h.d.SessionPersister().RevokeSessionByToken(r.Context(), p.SessionToken); err != nil {
		if errors.Is(err, sqlcon.ErrNoRows) {
			h.d.Writer().WriteError(w, r, errors.WithStack(herodot.ErrForbidden.WithReason("The provided Ory Session Token could not be found, is invalid, or otherwise malformed.")))
			return
		}

		h.d.Writer().WriteError(w, r, err)
		return
	}

	trace.SpanFromContext(r.Context()).AddEvent(events.NewSessionRevoked(r.Context(), sess.ID, sess.IdentityID))

	w.WriteHeader(http.StatusNoContent)
}
```

- API 注销端点 `DELETE /self-service/logout/api`（`performNativeLogout`）：从请求体读取 `session_token`，按 token 查询会话，不存在返回 403“token 无法找到/无效”（L241-250）；随后 `RevokeSessionByToken` 将会话置 `active=false`，若更新 0 行返回 403（L252-260）。
- 成功后记录 `NewSessionRevoked` 事件（带会话 ID 与身份 ID，L262），返回 204（L264）。该端点不需要 cookie、也不需要 CSRF（`logout/handler.go` L57 忽略该路径的 CSRF），凭 session token 即可撤销会话；若 token 泄露且会话未过期，攻击者可直接注销以拒绝服务，但不能借此获得会话。

原文件 `selfservice/flow/logout/handler.go` L327-377：

```go
func (h *Handler) updateLogoutFlow(w http.ResponseWriter, r *http.Request) {
	expected := r.URL.Query().Get("token")
	if len(expected) == 0 {
		h.d.SelfServiceErrorManager().Forward(r.Context(), w, r, errors.WithStack(herodot.ErrBadRequest.WithReason("Please include a token in the URL query.")))
		return
	}

	sess, err := h.d.SessionManager().FetchFromRequest(r.Context(), r)
	if err != nil {
		// We could handle `session.ErrNoActiveSessionFound` gracefully with `h.completeLogout()` here but that would
		// actually be an issue as it incorrectly indicates to clients that the session has been removed even if
		// `RevokeSessionByToken` has not actually been called.
		h.d.SelfServiceErrorManager().Forward(r.Context(), w, r, err)
		return
	}

	if sess.LogoutToken != expected {
		h.d.SelfServiceErrorManager().Forward(r.Context(), w, r, errors.WithStack(herodot.ErrForbidden.WithReason("Unable to log out because the logout token in the URL query does not match the session cookie.")))
		return
	}

	if err := h.d.SessionManager().PurgeFromRequest(r.Context(), w, r); err != nil {
		h.d.SelfServiceErrorManager().Forward(r.Context(), w, r, err)
		return
	}

	trace.SpanFromContext(r.Context()).AddEvent(events.NewSessionRevoked(r.Context(), sess.ID, sess.IdentityID))

	h.completeLogout(w, r)
}

func (h *Handler) completeLogout(w http.ResponseWriter, r *http.Request) {
	_ = h.d.CSRFHandler().RegenerateToken(w, r)

	ret, err := redir.SecureRedirectTo(r, h.d.Config().SelfServiceFlowLogoutRedirectURL(r.Context()),
		redir.SecureRedirectUseSourceURL(r.RequestURI),
		redir.SecureRedirectAllowURLs(h.d.Config().SelfServiceBrowserAllowedReturnToDomains(r.Context())),
		redir.SecureRedirectAllowSelfServiceURLs(h.d.Config().SelfPublicURL(r.Context())),
	)
	if err != nil {
		h.d.SelfServiceErrorManager().Forward(r.Context(), w, r, err)
		return
	}

	if x.IsJSONRequest(r) {
		w.WriteHeader(http.StatusNoContent)
		return
	}

	http.Redirect(w, r, ret.String(), http.StatusSeeOther)
}
```

- 浏览器注销 `GET /self-service/logout`（`updateLogoutFlow`）：必须带查询参数 `token`（L328-332），用 `FetchFromRequest` 取得当前会话，再要求 `sess.LogoutToken == expected`，不匹配返回 403（L334-346）。因此浏览器注销需要同时持有会话 cookie 与从初始化注销流程接口（`GET /self-service/logout/browser`）获得的 logout token，避免第三方站点仅凭 `<img src=...>` 之类的 GET 请求强制注销。
- 校验通过后调用 `PurgeFromRequest`（L348-351）：若请求是 Bearer 吊销 token，否则吊销 cookie 中 `session_token` 并把 cookie `MaxAge=-1`（`manager_http.go` L279-302，正文引用）；随后记录 `NewSessionRevoked` 并进入 `completeLogout`（L353-355）。
- `completeLogout` 重新生成 CSRF token（L359），用 `SecureRedirectTo` 校验注销后的跳转地址（L361-369），JSON 请求返回 204，浏览器 303 重定向（L371-376）。`createBrowserLogoutFlow`（L139-183，正文引用）负责返回 `logout_url` 与 `logout_token`；该 token 属于会话级敏感信息，不应出现在可被第三方读取的响应或日志中。

## 8. 未覆盖范围与复验方法

- 未逐段节选但已归档的相关文件：`session/manager.go`、`session/error.go`、`session/expand.go`、`session/persistence.go`、`session/tokenizer.go`、`continuity/manager.go`、`continuity/container.go`、`x/cookie.go`。其中 `session/expand.go` 定义 `ExpandEverything`（Devices+Identity），`session/tokenizer.go` 实现 `tokenize_as` 的 JWT 声明填充（`SetSubjectClaim` 以 `session.IdentityID` 为默认 `sub`，见 `anonymous_sessions.md` L65-80 引用的设计分析），`continuity/container.go` 的 `Valid(identity)` 校验容器所有者与过期。
- 未归档的相关实现：`session/manager_cookie.go` 之外的 `x/cookies` 配置与存储实现、`persistence/sql/persister_continuity.go`、`x/redir` 的 host 匹配细节（`SecureRedirectToIsAllowedHost` 已归档但未逐行节选）、`x/events/events.go` 的事件投递目标、`driver/config/config.go` 中 `IsInsecureDevMode` 的判定（L1272 附近，正文引用）。因此 cookie 是否加密、连续性 cookie 的签名密钥强度、事件是否实际写入追踪后端均未逐项核对。
- 上游遗留标记行：`session/session.go` L208 为遗留标记注释，本注释拆段避开（L193-207 与 L209-240）；`x/cookie.go` 与其它节选段内未发现禁用词。
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（或 Python `hashlib.sha256`）核对 90 个归档文件；按每个代码块前的 `路径` 与 `L起-止` 在上游固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` 中定位原文；若行号或字符不符，以固定提交原文为准并在专题修订时更正。
- 本注释未运行 Kratos、数据库、Redis、SMTP、Go 测试或任何登录/会话/注销请求；关于过期判定、身份停用对会话的影响、Cookie 选项、AAL 升级、连续性 cookie 与注销校验的结论均来自上述静态原文与配置默认值。
