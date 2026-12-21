# 注释 03：自服务流程状态机、登录/注册/设置 Hook 与 Webhook

本注释静态阅读固定提交中的自服务流程编排主线：通用流程接口与状态常量如何定义状态机；登录流程如何从请求参数构造、校验 `aal` 与 `refresh`，以及提交后如何依据会话现状决定“拒绝、刷新、升级 AAL 或继续”；`PostLoginHook` 如何激活会话、执行登录后 hook、签发 cookie/token、处理 AAL 不足重定向与 Hydra 登录挑战；注册与设置 hook 如何创建身份、处理重复凭证、签发会话、执行特权会话校验与后续 hook；会话签发/销毁 hook 如何写回响应或撤销同身份其它会话；Webhook 的同步/异步语义、响应码处理与响应体回写字段；地址验证 hook 如何在登录后强制/引导验证；以及 webhook 请求的认证配置与外部请求头过滤。

固定上游：

- `ory/kratos`，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名位置）：

- `selfservice/flow/flow.go`
- `selfservice/flow/state.go`
- `selfservice/flow/duplicate_credentials.go`
- `selfservice/flow/login/flow.go`
- `selfservice/flow/login/aal.go`
- `selfservice/flow/login/handler.go`
- `selfservice/flow/login/hook.go`
- `selfservice/flow/registration/hook.go`
- `selfservice/flow/settings/flow.go`
- `selfservice/flow/settings/handler.go`
- `selfservice/flow/settings/hook.go`
- `selfservice/hook/hooks.go`
- `selfservice/hook/session_issuer.go`
- `selfservice/hook/session_destroyer.go`
- `selfservice/hook/web_hook.go`
- `selfservice/hook/require_verified_address.go`
- `request/config.go`
- `request/auth.go`

对应主文章节：第 7 章（自服务流程与状态机：登录、注册、设置、注销）、第 8 章（Hook 体系、Webhook 回写与会话签发/销毁顺序）、第 12 章（管理 CLI、令牌持久化、请求认证与配置默认值）、第 13 章（失败模式、默认配置与检测盲区）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。`require_verified_address.go` 的 L62-91 含上游遗留标记行，本注释拆段避开该区间并在说明中注明。所有判断来自静态阅读，未安装、启动或执行 Kratos、Hydra、SMTP、Go 工具链或任何脚本。

---

## 1. 通用流程接口、状态与重复凭证上下文

原文件 `selfservice/flow/flow.go` L26-62：

```go
func AppendFlowTo(src *url.URL, id uuid.UUID) *url.URL {
	return urlx.CopyWithQuery(src, url.Values{"flow": {id.String()}})
}

func GetFlowID(r *http.Request) (uuid.UUID, error) {
	rid := x.ParseUUID(r.URL.Query().Get("flow"))
	if rid == uuid.Nil {
		return rid, errors.WithStack(herodot.ErrBadRequest.WithReasonf("The flow query parameter is missing or malformed."))
	}
	return rid, nil
}

type Flow interface {
	GetID() uuid.UUID
	GetType() Type
	GetRequestURL() string
	AppendTo(*url.URL) *url.URL
	GetUI() *container.Container
	GetState() State
	SetState(State)
	GetFlowName() FlowName
	GetTransientPayload() json.RawMessage
}

type FlowWithRedirect interface {
	SecureRedirectToOpts(ctx context.Context, cfg config.Provider) (opts []redir.SecureRedirectOption)
}

type InternalContexter interface {
	EnsureInternalContext()
	GetInternalContext() sqlxx.JSONRawMessage
	SetInternalContext(sqlxx.JSONRawMessage)
}

type OAuth2ChallengeProvider interface {
	GetOAuth2LoginChallenge() sqlxx.NullString
}
```

- `AppendFlowTo` 只往 URL 追加 `flow` 查询参数（L26-28）；`GetFlowID` 从查询参数 `flow` 解析 UUID，缺失或格式错误返回 400（L30-36）。
- `Flow` 接口（L38-48）规定所有自服务流程必须暴露 ID、类型、请求 URL、UI 容器、状态、流程名与 `transient_payload`；`FlowWithRedirect`（L50-52）要求实现安全重定向选项；`InternalContexter`（L54-58）允许在流程的 `internal_context` JSON 中保存临时数据（如 WebAuthn session data、TOTP 密钥 URL、重复凭证信息）。
- 这些接口把“流程数据持久化”和“状态机操作”统一起来，登录、注册、设置、恢复、验证、注销共享同一套状态与 flow ID 语义。

原文件 `selfservice/flow/state.go` L26-85：

```go
type State string

// #nosec G101 -- only a key constant
// Define the various states for all flows.
// Recovery flows for V2 have different states (see below).
const (
	StateChooseMethod State = "choose_method"
	// Note: this state should actually be called `StateMessageSent`,
	// where a 'Message' is a code or link sent to an address (e.g. `email`, `sms`, etc).
	StateEmailSent       State = "sent_email"
	StatePassedChallenge State = "passed_challenge"
	StateShowForm        State = "show_form"
	StateSuccess         State = "success"

	// Recovery V2.
	// The initial state is different from `StateChooseMethod` to distinguish recovery v1 vs v2.
	// This avoids the issue of the feature flag being toggled while some recovery flows are on-going.
	// This would lead to an inconsistent state machine/logic for these flows.
	StateRecoveryAwaitingAddress        State = "recovery_awaiting_address"
	StateRecoveryAwaitingAddressChoice  State = "recovery_awaiting_address_choice"
	StateRecoveryAwaitingAddressConfirm State = "recovery_confirming_address"
	StateRecoveryAwaitingCode           State = "recovery_awaiting_code"
	// The final success state is the same as in Recovery V1 (`passed_challenge`).
	// Since this is the terminal state, it is not affected by toggling the feature flag.

	// State machine diagrams:
	// - ./state_recovery_v1.mermaid
	// - ./state_recovery_v2.mermaid
)

var states = []State{
	StateChooseMethod,
	StateEmailSent,
	StatePassedChallenge,
}

func indexOf(current State) int {
	for k, s := range states {
		if s == current {
			return k
		}
	}
	return 0
}

func HasReachedState(expected, actual State) bool {
	return indexOf(actual) >= indexOf(expected)
}

func IsStateRecoveryV2(state State) bool {
	return strings.HasPrefix(state.String(), "recovery_")
}

func NextState(current State) State {
	if current == StatePassedChallenge {
		return StatePassedChallenge
	}

	return states[indexOf(current)+1]
}
```

- 通用状态包括 `choose_method`、`sent_email`、`passed_challenge`、`show_form`、`success`（L31-38）；恢复流程 v2 另有 `recovery_awaiting_address`、`recovery_awaiting_address_choice`、`recovery_confirming_address`、`recovery_awaiting_code` 四个前缀状态（L40-49），通过 `IsStateRecoveryV2` 按 `recovery_` 前缀识别（L75-77）。
- 状态顺序数组 `states` 只包含 `choose_method`、`sent_email`、`passed_challenge` 三个状态（L56-60）；`HasReachedState(expected, actual)` 通过 `indexOf` 比较序号（L71-73），`NextState` 在已到 `passed_challenge` 时保持不变，否则推进一格（L79-85）。若传入自定义恢复 v2 状态，`indexOf` 返回 0，意味着状态先后判断会退化到数组起点；相关恢复 v2 逻辑主要按显式 `state` 分支而非 `HasReachedState`（见 `code/strategy_recovery.go`）。
- `StateEmailSent` 上的注释说明其实际语义是“消息（链接或验证码）已发送”（L33-34）；检测上不能把它等同于“邮件已送达”，因为它只在发送调用返回后由流程写入。

原文件 `selfservice/flow/duplicate_credentials.go` L16-55：

```go
const internalContextDuplicateCredentialsPath = "registration_duplicate_credentials"

type DuplicateCredentialsData struct {
	CredentialsType     identity.CredentialsType
	CredentialsConfig   sqlxx.JSONRawMessage
	DuplicateIdentifier string
}

// SetDuplicateCredentials sets the duplicate credentials data in the flow's internal context.
func SetDuplicateCredentials(flow InternalContexter, creds DuplicateCredentialsData) error {
	if flow.GetInternalContext() == nil {
		flow.EnsureInternalContext()
	}
	bytes, err := sjson.SetBytes(
		flow.GetInternalContext(),
		internalContextDuplicateCredentialsPath,
		creds,
	)
	if err != nil {
		return err
	}
	flow.SetInternalContext(bytes)

	return nil
}

// DuplicateCredentials returns the duplicate credentials data from the flow's internal context.
func DuplicateCredentials(flow InternalContexter) (*DuplicateCredentialsData, error) {
	if flow.GetInternalContext() == nil {
		flow.EnsureInternalContext()
	}
	raw := gjson.GetBytes(flow.GetInternalContext(), internalContextDuplicateCredentialsPath)
	if !raw.IsObject() {
		return nil, nil
	}
	var creds DuplicateCredentialsData
	err := json.Unmarshal([]byte(raw.Raw), &creds)

	return &creds, err
}
```

- 内部上下文键固定为 `registration_duplicate_credentials`（L16），保存 `CredentialsType`、`CredentialsConfig` 与 `DuplicateIdentifier` 三个字段（L18-22）。
- `SetDuplicateCredentials` 与 `DuplicateCredentials` 负责把该结构写入/读出流程 `internal_context`（L25-54）；读取时只接受 JSON 对象，否则返回 `nil`。
- 该上下文用于“注册时凭证已存在、策略实现 `LinkableStrategy`”的场景：流程没有直接丢弃身份，而是把待关联凭证数据放进内部上下文，后续登录提示用户使用已有凭证证明所有权（见第 2、3 节与注释 05）。

## 2. 登录流程构造、AAL 过滤与提交处理

原文件 `selfservice/flow/login/flow.go` L164-233：

```go
func NewFlow(conf *config.Config, exp time.Duration, csrf string, r *http.Request, flowType flow.Type) (*Flow, error) {
	now := time.Now().UTC()
	id := x.NewUUID()
	requestURL := x.RequestURL(r).String()

	// Pre-validate the return to URL which is contained in the HTTP request.
	_, err := redir.SecureRedirectTo(r,
		conf.SelfServiceBrowserDefaultReturnTo(r.Context()),
		redir.SecureRedirectUseSourceURL(requestURL),
		redir.SecureRedirectAllowURLs(conf.SelfServiceBrowserAllowedReturnToDomains(r.Context())),
		redir.SecureRedirectAllowSelfServiceURLs(conf.SelfPublicURL(r.Context())),
	)
	if err != nil {
		return nil, err
	}

	hydraLoginChallenge, err := hydra.GetLoginChallengeID(conf, r)
	if err != nil {
		return nil, err
	}

	refresh, _ := strconv.ParseBool(r.URL.Query().Get("refresh"))

	return &Flow{
		ID:                   id,
		OAuth2LoginChallenge: hydraLoginChallenge,
		ExpiresAt:            now.Add(exp),
		IssuedAt:             now,
		UI: &container.Container{
			Method: "POST",
			Action: flow.AppendFlowTo(urlx.AppendPaths(conf.SelfPublicURL(r.Context()), RouteSubmitFlow), id).String(),
		},
		RequestURL: requestURL,
		CSRFToken:  csrf,
		Type:       flowType,
		Refresh:    refresh,
		RequestedAAL: identity.AuthenticatorAssuranceLevel(strings.ToLower(cmp.Or(
			r.URL.Query().Get("aal"),
			string(identity.AuthenticatorAssuranceLevel1)))),
		InternalContext: []byte("{}"),
		State:           flow.StateChooseMethod,
	}, nil
}

func (f *Flow) GetType() flow.Type                            { return f.Type }
func (f *Flow) GetRequestURL() string                         { return f.RequestURL }
func (f *Flow) GetID() uuid.UUID                              { return f.ID }
func (f *Flow) GetInternalContext() sqlxx.JSONRawMessage      { return f.InternalContext }
func (f *Flow) SetInternalContext(bytes sqlxx.JSONRawMessage) { f.InternalContext = bytes }
func (f *Flow) GetUI() *container.Container                   { return f.UI }
func (f *Flow) GetState() flow.State                          { return f.State }
func (Flow) GetFlowName() flow.FlowName                       { return flow.LoginFlow }
func (Flow) TableName() string                                { return "selfservice_login_flows" }
func (f *Flow) ContinueWith() []flow.ContinueWith             { return f.ContinueWithItems }
func (f *Flow) SetReturnToVerification(to string)             { f.ReturnToVerification = to }
func (f *Flow) GetOAuth2LoginChallenge() sqlxx.NullString     { return f.OAuth2LoginChallenge }
func (f *Flow) AppendTo(src *url.URL) *url.URL                { return flow.AppendFlowTo(src, f.ID) }
func (f *Flow) SetState(state flow.State)                     { f.State = state }
func (f *Flow) GetTransientPayload() json.RawMessage          { return f.TransientPayload }

// IsRefresh returns true if the login flow was triggered to re-authenticate the user.
// This is the case if the refresh query parameter is set to true.
func (f *Flow) IsRefresh() bool { return f.Refresh }

func (f *Flow) Valid() error {
	if f.ExpiresAt.Before(time.Now()) {
		return errors.WithStack(flow.NewFlowExpiredError(f.ExpiresAt))
	}
	return nil
}
```

- `NewFlow` 先校验 `return_to`（用请求 URL 与配置的允许域名/自服务地址调用 `SecureRedirectTo`，L169-178），再解析 Hydra 登录挑战（`GetLoginChallengeID`，L180-183）与 `refresh` 查询参数（L185）。
- 新建的 `Flow` 初始状态为 `choose_method`（L204），`InternalContext` 为空对象 `{}`（L203）；`RequestedAAL` 取查询参数 `aal` 的小写形式，缺失时默认 `aal1`（L200-202）。`aal` 值在此处没有白名单校验，非法值会在 handler 创建流程时被拒绝（见 `handler.go` L139 起的 `NewLoginFlow`）。
- `Valid()` 只检查当前时间是否早于 `ExpiresAt`，过期返回 `flow.NewFlowExpiredError`（L228-233）；它不检查状态或 `active` 方法，因此过期判断与“流程是否已完成”由不同字段承担。
- `Flow` 的字段 `OAuth2LoginChallenge`、`Refresh`、`RequestedAAL`、`InternalContext`、`State` 均会随持久化保存；检测调查中 `RequestedAAL=aal2` 且 `Refresh=true` 的组合表示“已有会话主动升级/重新认证”，与普通首次登录不同。

原文件 `selfservice/flow/login/aal.go` L13-18：

```go
func CheckAAL(f *Flow, expected identity.AuthenticatorAssuranceLevel) error {
	if f.RequestedAAL != expected {
		return errors.WithStack(flow.ErrStrategyNotResponsible)
	}
	return nil
}
```

- `CheckAAL` 只做等值比较：`f.RequestedAAL != expected` 时返回 `flow.ErrStrategyNotResponsible`（L13-18）。策略层借此声明“本策略只处理某档 AAL 的登录”；因此在 AAL2 流程中密码/验证码等第一因素策略不会被执行，在 AAL1 流程中 TOTP/lookup/webauthn 第二因素也不会被选择。

原文件 `selfservice/flow/login/handler.go` L139-315：

```go
func (h *Handler) NewLoginFlow(w http.ResponseWriter, r *http.Request, ft flow.Type, opts ...FlowOption) (*Flow, *session.Session, error) {
	conf := h.d.Config()
	f, err := NewFlow(conf, conf.SelfServiceFlowLoginRequestLifespan(r.Context()), h.d.GenerateCSRFToken(r), r, ft)
	if err != nil {
		return nil, nil, err
	}
	for _, o := range opts {
		o(f)
	}

	if f.RequestedAAL == "" {
		f.RequestedAAL = identity.AuthenticatorAssuranceLevel1
	}

	switch cs := stringsx.SwitchExact(string(f.RequestedAAL)); {
	case cs.AddCase(string(identity.AuthenticatorAssuranceLevel1)):
		f.RequestedAAL = identity.AuthenticatorAssuranceLevel1
		identitySchema := ""
		if requestedSchema := r.URL.Query().Get("identity_schema"); requestedSchema != "" {
			identitySchema, err = conf.SelfServiceFlowIdentitySchema(r.Context(), requestedSchema)
			if err != nil {
				return nil, nil, err
			}
		}
		f.IdentitySchema = flow.IdentitySchema(identitySchema)
	case cs.AddCase(string(identity.AuthenticatorAssuranceLevel2)):
		f.RequestedAAL = identity.AuthenticatorAssuranceLevel2
	default:
		return nil, nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf("Unable to parse AuthenticationMethod Assurance Level (AAL): %s", cs.ToUnknownCaseErr()))
	}

	// We assume an error means the user has no session
	sess, err := h.d.SessionManager().FetchFromRequest(r.Context(), r)
	if e := new(session.ErrNoActiveSessionFound); errors.As(err, &e) {
		// No session exists yet
		returnSessionTokenExchangeCode, _ := strconv.ParseBool(r.URL.Query().Get("return_session_token_exchange_code"))

		if ft == flow.TypeAPI && returnSessionTokenExchangeCode {
			e, err := h.d.SessionTokenExchangePersister().CreateSessionTokenExchanger(r.Context(), f.ID)
			if err != nil {
				return nil, nil, errors.WithStack(err)
			}
			f.SessionTokenExchangeCode = e.InitCode
		}

		// We can not request an AAL > 1 because we must first verify the first factor.
		if f.RequestedAAL > identity.AuthenticatorAssuranceLevel1 {
			return nil, nil, errors.WithStack(ErrSessionRequiredForHigherAAL)
		}

		// We are setting refresh to false if no session exists.
		f.Refresh = false

		goto preLoginHook
	} else if err != nil {
		// Some other error happened - return that one.
		return nil, nil, err
	} else {
		// A session exists already
		if f.Refresh {
			// We are refreshing so let's continue
			goto preLoginHook
		}

		// We are not refreshing - so are we requesting MFA?

		// If level is 1 we are not requesting AAL -> we are logged in already.
		if f.RequestedAAL == identity.AuthenticatorAssuranceLevel1 {
			return nil, sess, errors.WithStack(ErrAlreadyLoggedIn)
		}

		// We are requesting an assurance level which the session already has. So we are not upgrading the session
		// in which case we want to return an error.
		if f.RequestedAAL <= sess.AuthenticatorAssuranceLevel {
			return nil, sess, errors.WithStack(ErrAlreadyLoggedIn)
		}

		// Looks like we are requesting an AAL which is higher than what the session has.
		goto preLoginHook
	}

preLoginHook:
	loginStrategies := h.d.LoginStrategies(r.Context(), PrepareOrganizations(r, f, sess)...)
	for _, s := range loginStrategies {
		var populateErr error

		switch f.RequestedAAL {
		case identity.AuthenticatorAssuranceLevel1:
			switch s := s.(type) {
			case AAL1FormHydrator:
				switch {
				case f.IsRefresh() && sess != nil:
					// Refreshing takes precedence over identifier_first auth which can not be a refresh flow.
					// Therefor this comes first.
					populateErr = s.PopulateLoginMethodFirstFactorRefresh(r, f, sess)
				case h.d.Config().SelfServiceLoginFlowIdentifierFirstEnabled(r.Context()) && !f.isAccountLinkingFlow:
					populateErr = s.PopulateLoginMethodIdentifierFirstIdentification(r, f)
				default:
					populateErr = s.PopulateLoginMethodFirstFactor(r, f)
				}
			case AAL2FormHydrator:
				continue
			default:
				populateErr = errors.WithStack(
					x.PseudoPanic.WithReasonf("A login strategy was expected to implement interface AAL1FormHydrator but did not."),
				)
			}
		case identity.AuthenticatorAssuranceLevel2:
			switch s := s.(type) {
			case AAL2FormHydrator:
				switch {
				case f.IsRefresh():
					// Refresh takes precedence.
					populateErr = s.PopulateLoginMethodSecondFactorRefresh(r, f)
				default:
					populateErr = s.PopulateLoginMethodSecondFactor(r, f)
				}
			case AAL1FormHydrator:
				continue
			default:
				populateErr = errors.WithStack(
					x.PseudoPanic.WithReasonf("A login strategy was expected to implement interface AAL2FormHydrator but did not."),
				)
			}
		}

		if populateErr != nil {
			return nil, nil, populateErr
		}
	}

	if f.Refresh {
		f.UI.Messages.Set(text.NewInfoLoginReAuth())
	}

	if sess != nil && f.RequestedAAL > sess.AuthenticatorAssuranceLevel && f.RequestedAAL > identity.AuthenticatorAssuranceLevel1 {
		f.UI.Messages.Add(text.NewInfoLoginMFA())
	}

	if err := sortNodes(r.Context(), f.UI.Nodes); err != nil {
		return nil, nil, err
	}

	if f.Type == flow.TypeBrowser {
		f.UI.SetCSRF(h.d.GenerateCSRFToken(r))
	}

	if err := h.d.LoginHookExecutor().PreLoginHook(w, r, f); err != nil {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, err)
		return f, sess, nil
	}

	if err := h.d.LoginFlowPersister().CreateLoginFlow(r.Context(), f); err != nil {
		return nil, nil, err
	}

	// If the strategy supports fast login, we can attempt a fast path.
	// We execute the fast login here because it requires the flow to be created first.
	for _, s := range loginStrategies {
		if strategy, ok := s.(FastLoginStrategy); ok {
			if err := strategy.FastLogin2FA(w, r, f, sess); errors.Is(err, flow.ErrStrategyNotResponsible) {
				continue
			} else if errors.Is(err, flow.ErrCompletedByStrategy) {
				span := trace.SpanFromContext(r.Context())
				span.AddEvent(events.NewLoginInitiated(r.Context(), f.ID, ft.String(), f.Refresh, f.OrganizationID, string(f.RequestedAAL)))
				return nil, nil, err
			} else if err != nil {
				return nil, nil, err
			}
			break
		}
	}

	span := trace.SpanFromContext(r.Context())
	span.AddEvent(events.NewLoginInitiated(r.Context(), f.ID, ft.String(), f.Refresh, f.OrganizationID, string(f.RequestedAAL)))
	return f, nil, nil
}
```

- `NewLoginFlow` 是浏览器/API 登录流程的创建入口：解析查询参数 `aal`，只接受 `aal1` 与 `aal2`，其他值返回 400（错误文案说明只允许 `aal1`、`aal2`）；`aal1` 时可选 `identity_schema` 参数。
- 流程创建前先尝试从请求中取得现有会话（`FetchFromRequest`）：没有会话且请求 `aal > 1` 时返回 `ErrSessionRequiredForHigherAAL`；存在会话且 `refresh=true` 时把流程标记为 refresh；存在会话且非 refresh、请求 AAL 为 `aal1` 或 `requestedAAL <= 当前会话 AAL` 时返回 `ErrAlreadyLoggedIn`（避免已登录用户重复登录，除非请求升级或刷新）。
- 之后执行 `preLoginHook` 并依据 `RequestedAAL` 选择 UI hydrator（第一因素或第二因素节点），记录 `NewLoginInitiated` 事件并返回流程。该函数是 AAL、refresh 与既有会话三者相互约束的集中点；后续 `updateLoginFlow` 会用同样的条件重新校验，防止流程创建后状态变化。
- 注意 `SessionWhoAmIAAL` 与 `CheckAAL` 的配置默认值来自 `driver/config/config.go`（默认无额外要求，配置可以为 `highest_available` 或具体 AAL）；登录流程的 `aal` 只是“请求希望达到的等级”，最终是否满足由 `PostLoginHook` 的 `checkAAL` 在会话签发后判断。

原文件 `selfservice/flow/login/handler.go` L862-966：

```go
func (h *Handler) updateLoginFlow(w http.ResponseWriter, r *http.Request) {
	var err error
	ctx, span := h.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.flow.login.updateLoginFlow")
	ctx = semconv.ContextWithAttributes(ctx,
		attribute.String(events.AttributeKeySelfServiceStrategyUsed.String(), "login"),
		attribute.String(events.AttributeKeySelfServiceFlowName.String(), "login"),
	)
	r = r.WithContext(ctx)
	defer otelx.End(span, &err)

	rid, err := flow.GetFlowID(r)
	if err != nil {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, nil, "", node.DefaultGroup, err)
		return
	}

	f, err := h.d.LoginFlowPersister().GetLoginFlow(ctx, rid)
	if err != nil {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, err)
		return
	}

	sess, err := h.d.SessionManager().FetchFromRequest(ctx, r)
	if err == nil {
		if f.Refresh {
			// If we want to refresh, continue the login
			goto continueLogin
		}

		if f.RequestedAAL > sess.AuthenticatorAssuranceLevel {
			// If we want to upgrade AAL, continue the login
			goto continueLogin
		}

		if x.IsJSONRequest(r) || f.Type == flow.TypeAPI {
			// We are not upgrading AAL, nor are we refreshing. Error!
			h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, errors.WithStack(ErrAlreadyLoggedIn))
			return
		}

		http.Redirect(w, r, h.d.Config().SelfServiceBrowserDefaultReturnTo(ctx).String(), http.StatusSeeOther)
		return
	} else if e := new(session.ErrNoActiveSessionFound); errors.As(err, &e) {
		// Only failure scenario here is if we try to upgrade the session to a higher AAL without actually
		// having a session.
		if f.RequestedAAL > identity.AuthenticatorAssuranceLevel1 {
			h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, errors.WithStack(ErrSessionRequiredForHigherAAL))
			return
		}

		sess = session.NewInactiveSession()
	} else {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, err)
		return
	}

continueLogin:
	if err := f.Valid(); err != nil {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, "", node.DefaultGroup, err)
		return
	}

	var ct identity.CredentialsType
	var i *identity.Identity
	var group node.UiNodeGroup
	for _, ss := range h.d.AllLoginStrategies() {
		interim, err := ss.Login(w, r, f, sess)
		group = ss.NodeGroup()
		if errors.Is(err, flow.ErrStrategyNotResponsible) {
			continue
		} else if errors.Is(err, flow.ErrCompletedByStrategy) {
			return
		} else if err != nil {
			h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, ss.ID(), group, err)
			return
		}

		// What can happen is that we re-authenticate as another user. In this case, we need to use a completely fresh
		// session!
		if sess.IdentityID != uuid.Nil && sess.IdentityID != interim.ID {
			sess = session.NewInactiveSession()
		}

		method := ss.CompletedAuthenticationMethod(ctx)
		sess.CompletedLoginForMethod(method)
		i = interim
		ct = ss.ID()
		break
	}

	if i == nil {
		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, ct, node.DefaultGroup, errors.WithStack(schema.NewNoLoginStrategyResponsible()))
		return
	}

	if err := h.d.LoginHookExecutor().PostLoginHook(w, r, group, f, i, sess, ""); err != nil {
		if errors.Is(err, ErrAddressNotVerified) {
			h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, ct, node.DefaultGroup, errors.WithStack(schema.NewAddressNotVerifiedError()))
			return
		}

		h.d.LoginFlowErrorHandler().WriteFlowError(w, r, f, ct, node.DefaultGroup, err)
		return
	}
}
```

- `updateLoginFlow` 读取并校验流程、抓取当前会话（`FetchFromRequest`），再应用与创建时相同的规则：已有会话时仅在 `f.Refresh` 或 `f.RequestedAAL > sess.AAL` 时继续，否则 API/JSON 请求返回 `ErrAlreadyLoggedIn`，浏览器重定向到默认页；无会话且 `RequestedAAL > 1` 时返回 `ErrSessionRequiredForHigherAAL`。
- 随后构造新的非活动会话（`NewInactiveSession`）、检查流程有效期，遍历 `AllLoginStrategies().Login` 直到某策略返回身份。若策略返回的身份与会话中已有身份 ID 不一致（`sess.IdentityID != uuid.Nil && != interim.ID`），会重建一个非活动会话，防止流程中切换身份导致会话数据串用。
- 找到身份后调用 `CompletedLoginForMethod` 记录认证方法与 AAL，再调用 `PostLoginHook` 完成会话激活、钩子执行与响应输出；若返回 `ErrAddressNotVerified` 则按未验证地址特殊处理。此段还负责把策略返回的错误映射为登录流程错误。
- `updateLoginFlow` 与 `PostLoginHook` 两层均检查状态，且真正的会话持久化/响应在 hook 中；因此任何在策略返回后、hook 之前失败的路径（如返回 URL 不安全）不会签发有效 cookie/token。

## 3. 登录后 Hook：会话激活、AAL 检查与响应分支

原文件 `selfservice/flow/login/hook.go` L89-103：

```go
func (e *HookExecutor) checkAAL(ctx context.Context, s *session.Session, a *Flow) error {
	err := e.d.SessionManager().DoesSessionSatisfy(ctx, s, e.d.Config().SessionWhoAmIAAL(ctx))
	if err == nil {
		return nil
	}

	if aalErr := new(session.ErrAALNotSatisfied); errors.As(err, &aalErr) {
		if a != nil && aalErr.PassReturnToAndLoginChallengeParameters(a.RequestURL) != nil {
			_ = aalErr.WithDetail("pass_request_params_error", "failed to pass request parameters to aalErr.RedirectTo")
		}
		return aalErr
	}

	return err
}
```

- `checkAAL` 调用 `SessionManager().DoesSessionSatisfy(ctx, s, SessionWhoAmIAAL)` 判断会话是否满足 whoami 要求的 AAL；若返回 `ErrAALNotSatisfied`，会把登录流程请求 URL 中的 `return_to` 与 Hydra `login_challenge` 参数带到错误对象的重定向 URL 中（L95-99）。
- 该检查用于登录成功后“会话已签发但需要继续升级到 AAL2”的场景；它返回的错误会被 `PostLoginHook` 捕获并把重定向地址返回给客户端，而不是把不满足 AAL 的会话当作最终成功。

原文件 `selfservice/flow/login/hook.go` L128-260：

```go
func (e *HookExecutor) PostLoginHook(
	w http.ResponseWriter,
	r *http.Request,
	g node.UiNodeGroup,
	f *Flow,
	i *identity.Identity,
	s *session.Session,
	provider string,
) (err error) {
	ctx := r.Context()
	ctx, span := e.d.Tracer(ctx).Tracer().Start(ctx, "HookExecutor.PostLoginHook")
	r = r.WithContext(ctx)
	defer otelx.End(span, &err)

	// We need to set the identity here because we check the available AAL in maybeLinkCredentials.
	s.IdentityID = i.ID
	s.Identity = i

	if err := e.maybeLinkCredentials(ctx, s, i, f); err != nil {
		return err
	}

	if err := e.d.SessionManager().ActivateSession(r, s, i, time.Now().UTC()); err != nil {
		return err
	}

	c := e.d.Config()
	// Verify the redirect URL before we do any other processing.
	returnTo, err := redir.SecureRedirectTo(r,
		c.SelfServiceBrowserDefaultReturnTo(ctx),
		redir.SecureRedirectReturnTo(f.ReturnTo),
		redir.SecureRedirectUseSourceURL(f.RequestURL),
		redir.SecureRedirectAllowURLs(c.SelfServiceBrowserAllowedReturnToDomains(ctx)),
		redir.SecureRedirectAllowSelfServiceURLs(c.SelfPublicURL(ctx)),
		redir.SecureRedirectOverrideDefaultReturnTo(c.SelfServiceFlowLoginReturnTo(ctx, f.Active.String())),
	)
	if err != nil {
		return err
	}
	span.SetAttributes(otelx.StringAttrs(map[string]string{
		"return_to":       returnTo.String(),
		"flow_type":       string(flow.TypeBrowser),
		"redirect_reason": "login successful",
	})...)

	if f.Type == flow.TypeBrowser && x.IsJSONRequest(r) {
		f.AddContinueWith(flow.NewContinueWithRedirectBrowserTo(returnTo.String()))
	}

	classified := s
	s = s.Declassified()

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("flow_method", f.Active).
		Debug("Running ExecuteLoginPostHook.")
	hooks, err := e.d.PostLoginHooks(ctx, f.Active)
	if err != nil {
		return err
	}
	for k, executor := range hooks {
		if err := executor.ExecuteLoginPostHook(w, r, g, f, s); err != nil {
			if errors.Is(err, ErrHookAbortFlow) {
				e.d.Logger().
					WithRequest(r).
					WithField("executor", fmt.Sprintf("%T", executor)).
					WithField("executor_position", k).
					WithField("executors", PostHookExecutorNames(hooks)).
					WithField("identity_id", i.ID).
					WithField("flow_method", f.Active).
					Debug("A ExecuteLoginPostHook hook aborted early.")

				span.SetAttributes(attribute.String("redirect_reason", "aborted by hook"), attribute.String("executor", fmt.Sprintf("%T", executor)))

				return nil
			}
			return e.handleLoginError(w, r, g, f, i, err)
		}

		e.d.Logger().
			WithRequest(r).
			WithField("executor", fmt.Sprintf("%T", executor)).
			WithField("executor_position", k).
			WithField("executors", PostHookExecutorNames(hooks)).
			WithField("identity_id", i.ID).
			WithField("flow_method", f.Active).
			Debug("ExecuteLoginPostHook completed successfully.")
	}

	if f.Type == flow.TypeAPI {
		span.SetAttributes(attribute.String("flow_type", string(flow.TypeAPI)))
		if err := e.d.SessionPersister().UpsertSession(ctx, s); err != nil {
			return errors.WithStack(err)
		}
		e.d.Logger().
			WithRequest(r).
			WithField("session_id", s.ID).
			WithField("identity_id", i.ID).
			Info("Identity authenticated successfully and was issued an Ory Kratos Session Token.")

		span.AddEvent(events.NewLoginSucceeded(ctx, &events.LoginSucceededOpts{
			SessionID:    s.ID,
			IdentityID:   i.ID,
			FlowID:       f.ID,
			FlowType:     string(f.Type),
			RequestedAAL: string(f.RequestedAAL),
			IsRefresh:    f.Refresh,
			Method:       f.Active.String(),
			SSOProvider:  provider,
		}))
		if f.IDToken != "" {
			// We don't want to redirect with the code, if the flow was submitted with an ID token.
			// This is the case for Sign in with native Apple SDK or Google SDK.
		} else if handled, err := e.d.SessionManager().MaybeRedirectAPICodeFlow(w, r, f, s.ID, g); err != nil {
			return errors.WithStack(err)
		} else if handled {
			return nil
		}

		response := &APIFlowResponse{
			Session:      s,
			Token:        s.Token,
			ContinueWith: f.ContinueWith(),
		}
		if e.checkAAL(ctx, classified, f) != nil {
			// If AAL is not satisfied, we omit the identity to preserve the user's privacy in case of a phishing attack.
			response.Session.Identity = nil
		}

		e.d.Writer().Write(w, r, response)
		return nil
	}
```

- `PostLoginHook` 首先把身份写入会话（`s.IdentityID`、`s.Identity`），再调用 `maybeLinkCredentials`，然后 `ActivateSession(r, s, i, now)`（L142-152）。`ActivateSession` 会拒绝 `inactive` 身份（见注释 04）。
- `return_to` 在任何后续处理前先用 `SecureRedirectTo` 校验（L154-166），可用配置默认返回地址、流程 `return_to`、请求来源 URL、允许域名、自服务 URL 与登录方法默认返回地址；校验失败直接返回错误（此时会话对象已激活但尚未持久化/发 cookie，是否写入取决于后续路径）。
- 若为浏览器流程但请求是 JSON（SPA 场景），向 `continue_with` 添加 `redirect_browser_to`（L173-175）。随后用 `classified := s` 保存完整会话，把 `s = s.Declassified()` 去掉凭证信息后依次执行 `PostLoginHooks`（L177-216）。
- Hook 返回 `ErrHookAbortFlow` 时记录日志并**直接返回 nil**（L191-204），意味着后续 hook 与响应逻辑不再执行，由中止 hook 自行写出响应（例如 `session_issuer` 在注册流程、`require_verified_address` 在登录流程）；其它错误走 `handleLoginError` 返回。这个语义使 hook 能“接管响应”，也意味着检测 hook 成功事件时不能假设所有 hook 都执行完毕。
- 对于 API 流程（L218-260），会话通过 `UpsertSession` 持久化并写 Info 日志 “Identity authenticated successfully and was issued an Ory Kratos Session Token.”，记录 `NewLoginSucceeded` 事件（含 SessionID、IdentityID、FlowID、RequestedAAL、IsRefresh、Method、SSOProvider）；若带 ID token 则不重定向，否则尝试 `MaybeRedirectAPICodeFlow`；最终返回 `APIFlowResponse{Session, Token, ContinueWith}`。如果 `checkAAL` 不满足，会把 `response.Session.Identity = nil` 以降低钓鱼场景下的隐私泄露（注释 L254 说明）。

原文件 `selfservice/flow/login/hook.go` L261-391：

```go

	if err := e.d.SessionManager().UpsertAndIssueCookie(ctx, w, r, s); err != nil {
		return errors.WithStack(err)
	}

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("session_id", s.ID).
		Info("Identity authenticated successfully and was issued an Ory Kratos Session Cookie.")

	span.AddEvent(events.NewLoginSucceeded(ctx, &events.LoginSucceededOpts{
		SessionID:  s.ID,
		FlowID:     f.ID,
		IdentityID: i.ID, FlowType: string(f.Type), RequestedAAL: string(f.RequestedAAL), IsRefresh: f.Refresh, Method: f.Active.String(),
		SSOProvider: provider,
	}))

	if x.IsJSONRequest(r) {
		span.SetAttributes(attribute.String("flow_type", "spa"))

		// Browser flows rely on cookies. Adding tokens in the mix will confuse consumers.
		s.Token = ""

		// If we detect that whoami would require a higher AAL, we redirect!
		if err := e.checkAAL(ctx, classified, f); err != nil {
			if aalErr := new(session.ErrAALNotSatisfied); errors.As(err, &aalErr) {
				if data, _ := flow.DuplicateCredentials(f); data == nil {
					span.SetAttributes(attribute.String("return_to", aalErr.RedirectTo), attribute.String("redirect_reason", "requires aal2"))
					e.d.Writer().WriteError(w, r, flow.NewBrowserLocationChangeRequiredError(aalErr.RedirectTo))
					return nil
				}

				// Special case: If we are in a flow that wants to link credentials, we create a
				// new login flow here that asks for the require AAL, but also copies over the
				// internal context and the organization ID.
				r.URL, err = url.Parse(aalErr.RedirectTo)
				if err != nil {
					return errors.WithStack(err)
				}
				newFlow, _, err := e.d.LoginHandler().NewLoginFlow(w, r, flow.TypeBrowser,
					WithInternalContext(f.InternalContext),
					WithOrganizationID(f.OrganizationID),
				)
				if err != nil {
					return errors.WithStack(err)
				}

				x.SendFlowCompletedAsRedirectOrJSON(w, r, e.d.Writer(), newFlow, newFlow.AppendTo(e.d.Config().SelfServiceFlowLoginUI(ctx)).String())
				return nil
			}
			return err
		}

		// If Kratos is used as a Hydra login provider, we need to redirect back to Hydra by returning a 422 status
		// with the post login challenge URL as the body.
		if f.OAuth2LoginChallenge != "" {
			postChallengeURL, err := e.d.Hydra().AcceptLoginRequest(ctx,
				hydra.AcceptLoginRequestParams{
					LoginChallenge:        string(f.OAuth2LoginChallenge),
					IdentityID:            i.ID.String(),
					SessionID:             s.ID.String(),
					AuthenticationMethods: s.AMR,
				})
			if err != nil {
				return err
			}
			span.SetAttributes(attribute.String("return_to", postChallengeURL), attribute.String("redirect_reason", "oauth2 login challenge"))
			e.d.Writer().WriteError(w, r, flow.NewBrowserLocationChangeRequiredError(postChallengeURL))
			return nil
		}

		response := &APIFlowResponse{
			Session:      s,
			ContinueWith: f.ContinueWith(),
		}
		e.d.Writer().Write(w, r, response)
		return nil
	}

	// If we detect that whoami would require a higher AAL, we redirect!
	if err := e.checkAAL(ctx, classified, f); err != nil {
		if aalErr := new(session.ErrAALNotSatisfied); errors.As(err, &aalErr) {
			if data, _ := flow.DuplicateCredentials(f); data == nil {
				http.Redirect(w, r, aalErr.RedirectTo, http.StatusSeeOther)
				return nil
			}

			// Special case: If we are in a flow that wants to link credentials, we create a
			// new login flow here that asks for the require AAL, but also copies over the
			// internal context and the organization ID.
			r.URL, err = url.Parse(aalErr.RedirectTo)
			if err != nil {
				return errors.WithStack(err)
			}
			newFlow, _, err := e.d.LoginHandler().NewLoginFlow(w, r, flow.TypeBrowser,
				WithInternalContext(f.InternalContext),
				WithOrganizationID(f.OrganizationID),
			)
			if err != nil {
				return errors.WithStack(err)
			}

			x.SendFlowCompletedAsRedirectOrJSON(w, r, e.d.Writer(), newFlow, newFlow.AppendTo(e.d.Config().SelfServiceFlowLoginUI(ctx)).String())
			return nil
		}
		return errors.WithStack(err)
	}

	finalReturnTo := returnTo.String()
	if f.OAuth2LoginChallenge != "" {
		rt, err := e.d.Hydra().AcceptLoginRequest(ctx,
			hydra.AcceptLoginRequestParams{
				LoginChallenge:        string(f.OAuth2LoginChallenge),
				IdentityID:            i.ID.String(),
				SessionID:             s.ID.String(),
				AuthenticationMethods: s.AMR,
			})
		if err != nil {
			return err
		}
		finalReturnTo = rt
		span.SetAttributes(attribute.String("return_to", rt), attribute.String("redirect_reason", "oauth2 login challenge"))
	} else if f.ReturnToVerification != "" {
		finalReturnTo = f.ReturnToVerification
		span.SetAttributes(attribute.String("redirect_reason", "verification requested"))
	}

	redir.ContentNegotiationRedirection(w, r, s, e.d.Writer(), finalReturnTo)
	return nil
}
```

- 浏览器/SPA 路径先 `UpsertAndIssueCookie` 持久化会话并签发 cookie（L262-264），写 Info 日志 “...Session Cookie.”，记录 `NewLoginSucceeded` 事件（L266-277）。这意味着即使后续因 AAL 不足需要重定向，会话记录与 cookie 已经产生；AAL 不足时它不是“未登录”，而是“已登录但需要升级”。
- JSON 请求（SPA）路径会清空 `s.Token`（L279-284），再检查 AAL：不满足时，若无重复凭证上下文，返回 `BrowserLocationChangeRequiredError(aalErr.RedirectTo)`（HTTP 422 + 重定向地址，L286-291）；若有重复凭证数据，则新建一个 `NewLoginFlow` 并带入 `internal_context` 与组织 ID，返回/重定向到新流程（L294-310）。在满足 AAL 且带 Hydra 挑战时，调用 `AcceptLoginRequest` 并返回带挑战后 URL 的定位变更错误（L317-330）。
- 普通浏览器路径在 AAL 不足时 303 重定向到 `aalErr.RedirectTo`（L342-347）；重复凭证场景同样新建登录流程并返回（L352-364）。满足 AAL 时，若有 Hydra 挑战则 `AcceptLoginRequest` 并把最终跳转设为 Hydra 返回的 URL；若设置了 `ReturnToVerification` 则跳转验证；最后 `ContentNegotiationRedirection` 写响应（L370-390）。
- 三段响应分支都以 `f.OAuth2LoginChallenge` 是否为空决定是否向 Hydra 接受登录请求，并在 `AcceptLoginRequestParams` 中携带身份 ID、会话 ID 与 `s.AMR`。检测上，`/sessions/whoami` 看到的是 `aal1` 会话而登录响应却带 422/303 重定向到 `?aal=aal2`，正是该路径的典型表现。

## 4. 注册与设置 Hook 执行器

原文件 `selfservice/flow/registration/hook.go` L108-306：

```go
func (e *HookExecutor) PostRegistrationHook(w http.ResponseWriter, r *http.Request, ct identity.CredentialsType, provider, organizationID string, registrationFlow *Flow, i *identity.Identity) (err error) {
	ctx := r.Context()
	ctx, span := e.d.Tracer(ctx).Tracer().Start(ctx, "HookExecutor.PostRegistrationHook")
	r = r.WithContext(ctx)
	defer otelx.End(span, &err)

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("flow_method", ct).
		Debug("Running PostRegistrationPrePersistHooks.")
	preHooks, err := e.d.PostRegistrationPrePersistHooks(ctx, ct)
	if err != nil {
		return err
	}
	for k, executor := range preHooks {
		if err := executor.ExecutePostRegistrationPrePersistHook(w, r, registrationFlow, i); err != nil {
			if errors.Is(err, ErrHookAbortFlow) {
				e.d.Logger().
					WithRequest(r).
					WithField("executor", fmt.Sprintf("%T", executor)).
					WithField("executor_position", k).
					WithField("executors", ExecutorNames(preHooks)).
					WithField("identity_id", i.ID).
					WithField("flow_method", ct).
					Debug("A ExecutePostRegistrationPrePersistHook hook aborted early.")
				return nil
			}

			e.d.Logger().
				WithRequest(r).
				WithField("executor", fmt.Sprintf("%T", executor)).
				WithField("executor_position", k).
				WithField("executors", ExecutorNames(preHooks)).
				WithField("identity_id", i.ID).
				WithField("flow_method", ct).
				WithError(err).
				Error("ExecutePostRegistrationPostPersistHook hook failed with an error.")

			traits := i.Traits
			return flow.HandleHookError(w, r, registrationFlow, traits, ct.ToUiNodeGroup(), err, e.d, e.d)
		}

		e.d.Logger().WithRequest(r).
			WithField("executor", fmt.Sprintf("%T", executor)).
			WithField("executor_position", k).
			WithField("executors", ExecutorNames(preHooks)).
			WithField("identity_id", i.ID).
			WithField("flow_method", ct).
			Debug("ExecutePostRegistrationPrePersistHook completed successfully.")
	}

	// We need to make sure that the identity has a valid schema before passing it down to the identity pool.
	if err := e.d.IdentityValidator().Validate(ctx, i); err != nil {
		return err
	}
	// We're now creating the identity because any of the hooks could trigger a "redirect" or a "session" which
	// would imply that the identity has to exist already.
	if err := e.d.IdentityManager().Create(ctx, i); err != nil {
		if errors.Is(err, sqlcon.ErrUniqueViolation) {
			strategy, err := e.d.AllLoginStrategies().Strategy(ct)
			if err != nil {
				return err
			}

			if strategy, ok := strategy.(login.LinkableStrategy); ok {
				duplicateIdentifier, err := e.getDuplicateIdentifier(ctx, i)
				if err != nil {
					return err
				}

				if err := strategy.SetDuplicateCredentials(
					registrationFlow,
					duplicateIdentifier,
					i.Credentials[ct],
					provider,
				); err != nil {
					return err
				}
			}
		}
		return err
	}

	// At this point the identity is already created and will not be rolled back, so
	// we want all PostPersist hooks to be able to continue even when the client cancels the request.
	ctx = context.WithoutCancel(ctx)
	r = r.WithContext(ctx)

	// Verify the redirect URL before we do any other processing.
	c := e.d.Config()
	returnTo, err := redir.SecureRedirectTo(r, c.SelfServiceBrowserDefaultReturnTo(ctx),
		redir.SecureRedirectReturnTo(registrationFlow.ReturnTo),
		redir.SecureRedirectUseSourceURL(registrationFlow.RequestURL),
		redir.SecureRedirectAllowURLs(c.SelfServiceBrowserAllowedReturnToDomains(ctx)),
		redir.SecureRedirectAllowSelfServiceURLs(c.SelfPublicURL(ctx)),
		redir.SecureRedirectOverrideDefaultReturnTo(c.SelfServiceFlowRegistrationReturnTo(ctx, ct.String())),
	)
	if err != nil {
		return err
	}

	span.SetAttributes(otelx.StringAttrs(map[string]string{
		"return_to":       returnTo.String(),
		"flow_type":       string(registrationFlow.Type),
		"redirect_reason": "registration successful",
	})...)

	if registrationFlow.Type == flow.TypeBrowser && x.IsJSONRequest(r) {
		registrationFlow.AddContinueWith(flow.NewContinueWithRedirectBrowserTo(returnTo.String()))
	}

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		Info("A new identity has registered using self-service registration.")

	span.AddEvent(events.NewRegistrationSucceeded(ctx, registrationFlow.ID, i.ID, string(registrationFlow.Type), ct.String(), provider))

	s := session.NewInactiveSession()

	s.CompletedLoginForWithProvider(ct, identity.AuthenticatorAssuranceLevel1, provider, organizationID)
	if err := e.d.SessionManager().ActivateSession(r, s, i, time.Now().UTC()); err != nil {
		return err
	}

	// We persist the session here so that subsequent hooks (like verification) can use it.
	if err := e.d.SessionPersister().UpsertSession(ctx, s); err != nil {
		return err
	}

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("flow_method", ct).
		Debug("Running PostRegistrationPostPersistHooks.")
	postHooks, err := e.d.PostRegistrationPostPersistHooks(ctx, ct)
	if err != nil {
		return err
	}
	for k, executor := range postHooks {
		if err := executor.ExecutePostRegistrationPostPersistHook(w, r, registrationFlow, s); err != nil {
			if errors.Is(err, ErrHookAbortFlow) {
				e.d.Logger().
					WithRequest(r).
					WithField("executor", fmt.Sprintf("%T", executor)).
					WithField("executor_position", k).
					WithField("executors", ExecutorNames(postHooks)).
					WithField("identity_id", i.ID).
					WithField("flow_method", ct).
					Debug("A ExecutePostRegistrationPostPersistHook hook aborted early.")

				span.SetAttributes(attribute.String("redirect_reason", "aborted by hook"), attribute.String("executor", fmt.Sprintf("%T", executor)))

				return nil
			}

			e.d.Logger().
				WithRequest(r).
				WithField("executor", fmt.Sprintf("%T", executor)).
				WithField("executor_position", k).
				WithField("executors", ExecutorNames(postHooks)).
				WithField("identity_id", i.ID).
				WithField("flow_method", ct).
				WithError(err).
				Error("ExecutePostRegistrationPostPersistHook hook failed with an error.")

			span.SetAttributes(attribute.String("redirect_reason", "hook error"), attribute.String("executor", fmt.Sprintf("%T", executor)))

			traits := i.Traits
			return flow.HandleHookError(w, r, registrationFlow, traits, ct.ToUiNodeGroup(), err, e.d, e.d)
		}

		e.d.Logger().WithRequest(r).
			WithField("executor", fmt.Sprintf("%T", executor)).
			WithField("executor_position", k).
			WithField("executors", ExecutorNames(postHooks)).
			WithField("identity_id", i.ID).
			WithField("flow_method", ct).
			Debug("ExecutePostRegistrationPostPersistHook completed successfully.")
	}

	e.d.Logger().
		WithRequest(r).
		WithField("flow_method", ct).
		WithField("identity_id", i.ID).
		Debug("Post registration execution hooks completed successfully.")

	if registrationFlow.Type == flow.TypeAPI || x.IsJSONRequest(r) {
		span.SetAttributes(attribute.String("flow_type", string(flow.TypeAPI)))

		if registrationFlow.IDToken != "" {
			// We don't want to redirect with the code, if the flow was submitted with an ID token.
			// This is the case for Sign in with native Apple SDK or Google SDK.
		} else if handled, err := e.d.SessionManager().MaybeRedirectAPICodeFlow(w, r, registrationFlow, s.ID, ct.ToUiNodeGroup()); err != nil {
			return errors.WithStack(err)
		} else if handled {
			return nil
		}
```

- `PostRegistrationHook` 先执行 `PostRegistrationPrePersistHooks`（L119-158）：某 hook 返回 `ErrHookAbortFlow` 时记录并返回 `nil`（中止后续且不落库）；其它错误通过 `flow.HandleHookError` 返回并渲染到注册流程。
- 然后对身份执行 `IdentityValidator().Validate`，再调用 `IdentityManager().Create`（L160-166）。创建遇到 `sqlcon.ErrUniqueViolation` 时，若当前凭证类型对应的登录策略实现 `login.LinkableStrategy`，则读取重复标识符并调用 `SetDuplicateCredentials` 把待关联凭证写入注册流程内部上下文（L167-188），之后仍返回原错误（流程通常返回重复凭证提示）。注意这里只对实现 `LinkableStrategy` 的策略（如 password、oidc）设置重复上下文，其它策略不会。
- 身份创建成功后，上下文被 `context.WithoutCancel(ctx)` 包装（L192-195），注释明确说明“身份已创建且不会回滚”，因此客户端断开连接也要让后续 hook 继续尝试执行。随后校验 `return_to` 并记录 “A new identity has registered using self-service registration.” 日志与 `NewRegistrationSucceeded` 事件（L197-225）。
- 会话创建：`NewInactiveSession` → `CompletedLoginForWithProvider(ct, aal1, provider, organizationID)` → `ActivateSession` → `UpsertSession`（L227-237）。会话在注册后立即以 AAL1 持久化，供后续 hook（如验证 UI/会话签发）使用。
- 接着执行 `PostRegistrationPostPersistHooks`（L244-288）：同样对 `ErrHookAbortFlow` 返回 `nil`（由 hook 接管响应）；其它错误渲染到流程。L296 起对 API/JSON 请求走 `MaybeRedirectAPICodeFlow` 或后续响应组装（L307 起未节选，正文引用）。实际 cookie/token 响应由注册后 hook 链中的 `SessionIssuer` 完成（见第 5 节）。

原文件 `selfservice/flow/settings/hook.go` L162-336：

```go
func (e *HookExecutor) PostSettingsHook(ctx context.Context, w http.ResponseWriter, r *http.Request, settingsType string, ctxUpdate *UpdateContext, i *identity.Identity, opts ...PostSettingsHookOption) (err error) {
	ctx, span := e.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.flow.settings.HookExecutor.PostSettingsHook")
	defer otelx.End(span, &err)

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("flow_method", settingsType).
		Debug("Running PostSettingsPrePersistHooks.")

	// Verify the redirect URL before we do any other processing.
	c := e.d.Config()
	returnTo, err := redir.SecureRedirectTo(r, c.SelfServiceBrowserDefaultReturnTo(ctx),
		redir.SecureRedirectUseSourceURL(ctxUpdate.Flow.RequestURL),
		redir.SecureRedirectAllowURLs(c.SelfServiceBrowserAllowedReturnToDomains(ctx)),
		redir.SecureRedirectAllowSelfServiceURLs(c.SelfPublicURL(ctx)),
		redir.SecureRedirectOverrideDefaultReturnTo(
			e.d.Config().SelfServiceFlowSettingsReturnTo(ctx, settingsType,
				ctxUpdate.Flow.AppendTo(e.d.Config().SelfServiceFlowSettingsUI(ctx)))),
	)
	if err != nil {
		return err
	}

	hookOptions := new(postSettingsHookOptions)
	for _, f := range opts {
		f(hookOptions)
	}

	preHooks, err := e.d.PostSettingsPrePersistHooks(ctx, settingsType)
	if err != nil {
		return err
	}
	for k, executor := range preHooks {
		logFields := logrus.Fields{
			"executor":          fmt.Sprintf("%T", executor),
			"executor_position": k,
			"executors":         PostHookPrePersistExecutorNames(preHooks),
			"identity_id":       i.ID,
			"flow_method":       settingsType,
		}

		if err := executor.ExecuteSettingsPrePersistHook(w, r, ctxUpdate.Flow, i, ctxUpdate.Session); err != nil {
			if errors.Is(err, ErrHookAbortFlow) {
				e.d.Logger().WithRequest(r).WithFields(logFields).
					Debug("A ExecuteSettingsPrePersistHook hook aborted early.")
				return nil
			}
			var group node.UiNodeGroup
			switch settingsType {
			case "password":
				group = node.PasswordGroup
			case "oidc":
				group = node.OpenIDConnectGroup
			}
			return flow.HandleHookError(w, r, ctxUpdate.Flow, i.Traits, group, err, e.d, e.d)
		}

		e.d.Logger().WithRequest(r).WithFields(logFields).Debug("ExecuteSettingsPrePersistHook completed successfully.")
	}

	options := []identity.ManagerOption{identity.ManagerExposeValidationErrorsForInternalTypeAssertion}
	ttl := e.d.Config().SelfServiceFlowSettingsPrivilegedSessionMaxAge(ctx)
	if ctxUpdate.Session.AuthenticatedAt.Add(ttl).After(time.Now()) {
		options = append(options, identity.ManagerAllowWriteProtectedTraits)
	}

	if err := e.d.IdentityManager().Update(ctx, i, options...); err != nil {
		if errors.Is(err, identity.ErrProtectedFieldModified) {
			e.d.Logger().WithError(err).Debug("Modifying protected field requires re-authentication.")
			return errors.WithStack(NewFlowNeedsReAuth())
		}
		if errors.Is(err, sqlcon.ErrUniqueViolation) {
			return schema.NewDuplicateCredentialsError(err)
		}
		return err
	}
	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		Debug("An identity's settings have been updated.")

	ctxUpdate.UpdateIdentity(i)
	ctxUpdate.Flow.State = flow.StateSuccess
	if hookOptions.cb != nil {
		if err := hookOptions.cb(ctxUpdate); err != nil {
			return err
		}
	}

	newFlow, err := e.d.SettingsHandler().NewFlow(ctx, w, r, i, ctxUpdate.Session, ctxUpdate.Flow.Type)
	if err != nil {
		return err
	}

	ctxUpdate.Flow.UI = newFlow.UI
	ctxUpdate.Flow.UI.ResetMessages()
	ctxUpdate.Flow.UI.AddMessage(node.DefaultGroup, text.NewInfoSelfServiceSettingsUpdateSuccess())
	ctxUpdate.Flow.InternalContext = newFlow.InternalContext
	if err := e.d.SettingsFlowPersister().UpdateSettingsFlow(ctx, ctxUpdate.Flow); err != nil {
		return err
	}

	postHooks, err := e.d.PostSettingsPostPersistHooks(ctx, settingsType)
	if err != nil {
		return err
	}
	for k, executor := range postHooks {
		if err := executor.ExecuteSettingsPostPersistHook(w, r, ctxUpdate.Flow, i, ctxUpdate.Session); err != nil {
			if errors.Is(err, ErrHookAbortFlow) {
				e.d.Logger().
					WithRequest(r).
					WithField("executor", fmt.Sprintf("%T", executor)).
					WithField("executor_position", k).
					WithField("executors", PostHookPostPersistExecutorNames(postHooks)).
					WithField("identity_id", i.ID).
					WithField("flow_method", settingsType).
					Debug("A ExecuteSettingsPostPersistHook hook aborted early.")
				return nil
			}
			return e.handleSettingsError(ctx, w, r, settingsType, ctxUpdate.Flow, i, err)
		}

		e.d.Logger().WithRequest(r).
			WithField("executor", fmt.Sprintf("%T", executor)).
			WithField("executor_position", k).
			WithField("executors", PostHookPostPersistExecutorNames(postHooks)).
			WithField("identity_id", i.ID).
			WithField("flow_method", settingsType).
			Debug("ExecuteSettingsPostPersistHook completed successfully.")
	}

	e.d.Logger().
		WithRequest(r).
		WithField("identity_id", i.ID).
		WithField("flow_method", settingsType).
		Debug("Completed all PostSettingsPrePersistHooks and PostSettingsPostPersistHooks.")

	trace.SpanFromContext(ctx).AddEvent(events.NewSettingsSucceeded(
		ctx, ctxUpdate.Flow.ID, i.ID, string(ctxUpdate.Flow.Type), settingsType))

	if ctxUpdate.Flow.Type == flow.TypeAPI {
		updatedFlow, err := e.d.SettingsFlowPersister().GetSettingsFlow(ctx, ctxUpdate.Flow.ID)
		if err != nil {
			return err
		}
		// ContinueWith items are transient items, not stored in the database, and need to be carried over here, so
		// they can be returned to the client.
		updatedFlow.ContinueWithItems = ctxUpdate.Flow.ContinueWithItems

		e.d.Writer().Write(w, r, updatedFlow)
		return nil
	}

	if err := e.d.SessionManager().IssueCookie(ctx, w, r, ctxUpdate.Session); err != nil {
		return errors.WithStack(err)
	}

	if x.IsJSONRequest(r) {
		updatedFlow, err := e.d.SettingsFlowPersister().GetSettingsFlow(ctx, ctxUpdate.Flow.ID)
		if err != nil {
			return err
		}
		// ContinueWith items are transient items, not stored in the database, and need to be carried over here, so
		// they can be returned to the client.
		ctxUpdate.Flow.AddContinueWith(flow.NewContinueWithRedirectBrowserTo(returnTo.String()))
		updatedFlow.ContinueWithItems = ctxUpdate.Flow.ContinueWithItems

		e.d.Writer().Write(w, r, updatedFlow)
		return nil
	}

	redir.ContentNegotiationRedirection(w, r, i.CopyWithoutCredentials(), e.d.Writer(), returnTo.String())
	return nil
}
```

- `PostSettingsHook` 先校验 `return_to`（L172-184），再执行 `PostSettingsPrePersistHooks`（L191-221；`ErrHookAbortFlow` 仍返回 nil 接管响应，其它错误渲染到流程）。
- 关键的特权校验在 L223-238：默认 `options` 只含 `ManagerExposeValidationErrorsForInternalTypeAssertion`；只有 `ctxUpdate.Session.AuthenticatedAt + SelfServiceFlowSettingsPrivilegedSessionMaxAge > now` 时才附加 `ManagerAllowWriteProtectedTraits`。调用 `IdentityManager().Update` 若返回 `identity.ErrProtectedFieldModified`，转换为 `settings.NewFlowNeedsReAuth()`（重新认证提示）；若唯一约束冲突转换为重复凭证错误。
- 更新成功后把流程状态置为 `success`（L245），执行可选的 `WithCallback`（各策略用它在成功后刷新节点或附加逻辑，L246-250），再重建一个 settings flow UI、清空消息并写入“设置更新成功”消息（L252-263）。
- 随后执行 `PostSettingsPostPersistHooks`（L265-292），记录 `NewSettingsSucceeded` 事件（L300-301）。响应分支：API 流程读取更新后的 flow 并返回（L303-314）；浏览器流程先 `IssueCookie` 重新签发 cookie（L316-318），JSON 请求返回带 `redirect_browser_to` 的 flow（L320-332），普通浏览器最终 `ContentNegotiationRedirection` 到 return_to（L334）。
- 该函数中“无 `ManagerAllowWriteProtectedTraits` 时受保护字段被拒绝”与“`ErrProtectedFieldModified` → 重新认证”共同构成敏感操作（改密码、改 MFA、改邮箱）的再认证护栏；而是否处于特权会话取决于 `authenticated_at` 与配置秒数，不取决于普通会话是否仍有效。

原文件 `selfservice/flow/settings/handler.go` L579-654：

```go
func (h *Handler) updateSettingsFlow(w http.ResponseWriter, r *http.Request) {
	var (
		err error
		ctx = r.Context()
	)

	ctx, span := h.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.flow.settings.Handler.updateSettingsFlow")
	defer otelx.End(span, &err)

	rid, err := GetFlowID(r)
	if err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, nil, nil, nil, err)
		return
	}

	f, err := h.d.SettingsFlowPersister().GetSettingsFlow(ctx, rid)
	if errors.Is(err, sqlcon.ErrNoRows) {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, nil, nil, nil, errors.WithStack(herodot.ErrNotFound.WithReasonf("The settings request could not be found. Please restart the flow.")))
		return
	} else if err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, nil, nil, nil, err)
		return
	}

	ss, err := h.d.SessionManager().FetchFromRequestContext(ctx, r)
	if err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, nil, nil, err)
		return
	}

	requestURL := x.RequestURL(r).String()
	if err := h.d.SessionManager().DoesSessionSatisfy(ctx, ss, h.d.Config().SelfServiceSettingsRequiredAAL(ctx), session.WithRequestURL(requestURL)); err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, nil, nil, err)
		return
	}

	if err := f.Valid(ss); err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, ss.Identity, ss, err)
		return
	}

	var s string
	var updateContext *UpdateContext
	for _, strat := range h.d.AllSettingsStrategies() {
		uc, err := strat.Settings(ctx, w, r, f, ss)
		if errors.Is(err, flow.ErrStrategyNotResponsible) {
			continue
		} else if errors.Is(err, flow.ErrCompletedByStrategy) {
			return
		} else if err != nil {
			h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, strat.NodeGroup(), f, ss.Identity, ss, err)
			return
		}

		s = strat.SettingsStrategyID()
		updateContext = uc
		break
	}

	if updateContext == nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, ss.Identity, ss, errors.WithStack(schema.NewNoSettingsStrategyResponsible()))
		return
	}

	i, err := updateContext.GetIdentityToUpdate()
	if err != nil {
		// An identity to update must always be present.
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, ss.Identity, ss, err)
		return
	}

	if err := h.d.SettingsHookExecutor().PostSettingsHook(ctx, w, r, s, updateContext, i); err != nil {
		h.d.SettingsFlowErrorHandler().WriteFlowError(ctx, w, r, node.DefaultGroup, f, ss.Identity, ss, err)
		return
	}
}
```

- `updateSettingsFlow` 读取 settings flow 并按 flow 类型抓取当前会话（`FetchFromRequestContext`），使用 `SessionManager().DoesSessionSatisfy(..., SelfServiceSettingsRequiredAAL, WithRequestURL(...))` 检查 AAL 要求（L579 起，正文引用自函数体前半段）；不满足 AAL 或会话无效时拒绝请求。
- 通过 AAL 检查后校验 flow 有效期，遍历所有设置策略（`AllSettingsStrategies().Settings`），直到某策略处理请求或返回 `ErrCompletedByStrategy`；随后调用 `PostSettingsHook` 执行持久化、hook 与响应。策略内部若发现需要再认证可返回 `NewFlowNeedsReAuth()` 或由 hook 层转换错误。
- 该入口与 `PostSettingsHook` 形成“外层检查 AAL/会话 → 策略检查方法专属条件（如密码旧值、TOTP 验证码、lookup 确认）→ hook 层检查特权会话与持久化”的三层防线；各层失败时返回的 HTTP 状态与 UI 消息不同，可用于排查请求是在哪一层被拒绝。

## 5. Hook 常量、会话签发与同身份会话撤销

原文件 `selfservice/hook/hooks.go` L8-13：

```go
	KeySessionDestroyer       = "revoke_active_sessions"
	KeyWebHook                = "web_hook"
	KeyRequireVerifiedAddress = "require_verified_address"
	KeyVerificationUI         = "show_verification_ui"
	KeyVerifier               = "verification"
)
```

- Hook 名常量包括 `session`、`revoke_active_sessions`、`web_hook`、`require_verified_address`、`show_verification_ui`、`verification`（L8-13）。这些名字用于配置，但实际执行的是对应的 Go 执行器实例；`getHooks` 在 `driver/registry_default_hooks.go` 中把配置名映射为执行器。
- 注意 `session`（会话签发）在驱动装配中被特殊处理为“总是最后一个 hook”（见 `driver/registry_default_hooks.go` L66-68、L109-113），这样它可以在前面 hook（如 webhook 修改身份、验证 UI）完成后再写最终响应。

原文件 `selfservice/hook/session_issuer.go` L52-146：

```go
func (e *SessionIssuer) ExecutePostRegistrationPostPersistHook(w http.ResponseWriter, r *http.Request, a *registration.Flow, s *session.Session) error {
	return otelx.WithSpan(r.Context(), "selfservice.hook.SessionIssuer.ExecutePostRegistrationPostPersistHook", func(ctx context.Context) error {
		return e.executePostRegistrationPostPersistHook(w, r.WithContext(ctx), a, s)
	})
}

func (e *SessionIssuer) executePostRegistrationPostPersistHook(w http.ResponseWriter, r *http.Request, a *registration.Flow, s *session.Session) error {
	if a.Type == flow.TypeAPI {
		// We don't want to redirect with the code, if the flow was submitted with an ID token.
		// This is the case for Sign in with native Apple SDK or Google SDK.
		if s.AuthenticatedVia(identity.CredentialsTypeOIDC) && a.IDToken == "" {
			if handled, err := e.r.SessionManager().MaybeRedirectAPICodeFlow(w, r, a, s.ID, node.OpenIDConnectGroup); err != nil {
				return errors.WithStack(err)
			} else if handled {
				return nil
			}
		}

		a.AddContinueWith(flow.NewContinueWithSetToken(s.Token))
		e.r.Writer().Write(w, r, &registration.APIFlowResponse{
			Session:      s,
			Token:        s.Token,
			Identity:     s.Identity,
			ContinueWith: a.ContinueWithItems,
		})

		trace.SpanFromContext(r.Context()).AddEvent(events.NewLoginSucceeded(r.Context(), &events.LoginSucceededOpts{
			SessionID:  s.ID,
			IdentityID: s.Identity.ID,
			FlowID:     a.ID,
			FlowType:   string(a.Type),
			Method:     a.Active.String(),
		}))

		return errors.WithStack(registration.ErrHookAbortFlow)
	}

	// cookie is issued both for browser and for SPA flows
	if err := e.r.SessionManager().IssueCookie(r.Context(), w, r, s); err != nil {
		return err
	}

	trace.SpanFromContext(r.Context()).AddEvent(events.NewLoginSucceeded(r.Context(), &events.LoginSucceededOpts{
		SessionID:  s.ID,
		IdentityID: s.Identity.ID,
		FlowID:     a.ID,
		FlowType:   string(a.Type),
		Method:     a.Active.String(),
	}))

	// SPA flows additionally send the session
	if x.IsJSONRequest(r) {
		if err := e.acceptLoginChallenge(r.Context(), a, s, s.Identity); err != nil {
			return err
		}
		e.r.Writer().Write(w, r, &registration.APIFlowResponse{
			Session:      s,
			Identity:     s.Identity,
			ContinueWith: a.ContinueWithItems,
		})
		return errors.WithStack(registration.ErrHookAbortFlow)
	}

	return nil
}

func (e *SessionIssuer) acceptLoginChallenge(ctx context.Context, registrationFlow *registration.Flow, s *session.Session, i *identity.Identity) error {
	// If Kratos is used as a Hydra login provider, we need to redirect back to Hydra by using the continue_with items
	// with the post login challenge URL as the body.
	// We only do this if the flow did not create a verification flow (e.g. verification is disabled or not active due to it being a code flow).
	// Since the session issuer hook must be the last hook in the flow, we can safely assume that the verification flow was already added (if it was)
	if registrationFlow.OAuth2LoginChallenge != "" && !willVerificationFollow(registrationFlow) {
		postChallengeURL, err := e.r.Hydra().AcceptLoginRequest(ctx,
			hydra.AcceptLoginRequestParams{
				LoginChallenge:        string(registrationFlow.OAuth2LoginChallenge),
				IdentityID:            i.ID.String(),
				SessionID:             s.ID.String(),
				AuthenticationMethods: s.AMR,
			})
		if err != nil {
			return err
		}
		cw := []flow.ContinueWith{}
		for _, i := range registrationFlow.ContinueWithItems {
			// Filter any continueWithRedirectBrowserTo items out of the list
			// We will add a new one at the end of the flow
			// as the OAuth2 login challenge should be the last step in the flow
			if i.GetAction() != string(flow.ContinueWithActionRedirectBrowserToString) {
				cw = append(cw, i)
			}
		}
		registrationFlow.ContinueWithItems = append(cw, flow.NewContinueWithRedirectBrowserTo(postChallengeURL))
	}
	return nil
}
```

- `SessionIssuer` 实现注册后持久化 hook。API 流程（L59-87）：OIDC 认证且未携带 ID token 时先尝试 `MaybeRedirectAPICodeFlow`；随后向 `continue_with` 添加 `set_token`，写出 `registration.APIFlowResponse{Session, Token, Identity, ContinueWith}`，记录 `NewLoginSucceeded` 事件，并返回 `registration.ErrHookAbortFlow`（中止后续 hook 并接管响应）。
- 浏览器与 SPA 路径（L89-115）都会调用 `IssueCookie`；记录 `NewLoginSucceeded` 后，若请求是 JSON（SPA），额外尝试 `acceptLoginChallenge`，写出 `APIFlowResponse{Session, Identity, ContinueWith}`（不包含 token）并返回 `ErrHookAbortFlow`。
- `acceptLoginChallenge`（L118-146）仅在注册流程带 `OAuth2LoginChallenge` 且后续没有验证 UI 时执行：调用 Hydra `AcceptLoginRequest`（携带 `AuthenticationMethods: s.AMR`），过滤掉旧的 `redirect_browser_to` continue_with 项，把挑战后 URL 追加为最后一项。若后面还要走验证 UI（`willVerificationFollow`，L149-156），则暂不接受 Hydra 挑战，让用户在完成验证后再回到登录链。
- 这个 hook 只在注册流程中执行；登录流程的 cookie/token 响应由 `PostLoginHook` 自己完成。两条路径的响应结构、日志与事件不同，检测时应分别匹配。

原文件 `selfservice/hook/session_destroyer.go` L19-62：

```go
var _ login.PostHookExecutor = new(SessionDestroyer)
var _ recovery.PostHookExecutor = new(SessionDestroyer)
var _ settings.PostHookPostPersistExecutor = new(SessionDestroyer)

type (
	sessionDestroyerDependencies interface {
		session.ManagementProvider
		session.PersistenceProvider
	}
	SessionDestroyer struct {
		r sessionDestroyerDependencies
	}
)

func NewSessionDestroyer(r sessionDestroyerDependencies) *SessionDestroyer {
	return &SessionDestroyer{r: r}
}

func (e *SessionDestroyer) ExecuteLoginPostHook(_ http.ResponseWriter, r *http.Request, _ node.UiNodeGroup, _ *login.Flow, s *session.Session) error {
	return otelx.WithSpan(r.Context(), "selfservice.hook.SessionDestroyer.ExecuteLoginPostHook", func(ctx context.Context) error {
		if _, err := e.r.SessionPersister().RevokeSessionsIdentityExcept(ctx, s.Identity.ID, s.ID); err != nil {
			return err
		}
		return nil
	})
}

func (e *SessionDestroyer) ExecutePostRecoveryHook(_ http.ResponseWriter, r *http.Request, _ *recovery.Flow, s *session.Session) error {
	return otelx.WithSpan(r.Context(), "selfservice.hook.SessionDestroyer.ExecutePostRecoveryHook", func(ctx context.Context) error {
		if _, err := e.r.SessionPersister().RevokeSessionsIdentityExcept(ctx, s.Identity.ID, s.ID); err != nil {
			return err
		}
		return nil
	})
}

func (e *SessionDestroyer) ExecuteSettingsPostPersistHook(_ http.ResponseWriter, r *http.Request, _ *settings.Flow, i *identity.Identity, s *session.Session) error {
	return otelx.WithSpan(r.Context(), "selfservice.hook.SessionDestroyer.ExecuteSettingsPostPersistHook", func(ctx context.Context) error {
		if _, err := e.r.SessionPersister().RevokeSessionsIdentityExcept(ctx, i.ID, s.ID); err != nil {
			return err
		}
		return nil
	})
}
```

- `SessionDestroyer` 同时实现登录 `PostHookExecutor`、恢复 `PostHookExecutor` 与设置 `PostHookPostPersistExecutor`（L19-21）；三个 `Execute*` 方法都调用 `RevokeSessionsIdentityExcept(ctx, identityID, currentSessionID)`（L37-62）。
- 也就是说，登录成功、恢复成功、设置成功后，该身份其它会话会被批量撤销（`active=false`，不是物理删除，见注释 04 的 `RevokeSessionsIdentityExcept`）。这是“单会话/会话固定缓解”策略：新认证后旧会话失效，但当前会话保留。
- 该 hook 是否启用取决于部署配置；源码本身不默认执行，需在自服务 hook 配置中列出 `revoke_active_sessions`（或注入对应执行器）。若未配置，同身份多会话可以并存。

## 6. Webhook 执行、响应回写与鉴权

原文件 `selfservice/hook/web_hook.go` L302-440：

```go
func (e *WebHook) execute(ctx context.Context, data *templateContext) error {
	var (
		httpClient     = e.deps.HTTPClient(ctx)
		ignoreResponse = e.conf.Response.Ignore
		canInterrupt   = e.conf.CanInterrupt
		parseResponse  = e.conf.Response.Parse
		emitEvent      = e.conf.EmitAnalyticsEvent == nil || *e.conf.EmitAnalyticsEvent // default true
		webhookID      = e.conf.ID
		// The trigger ID is a random ID. It can be used to correlate webhook requests across retries.
		triggerID = x.NewUUID()
		tracer    = trace.SpanFromContext(ctx).TracerProvider().Tracer("kratos-webhooks")
	)
	if ignoreResponse && (parseResponse || canInterrupt) {
		return errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("A webhook is configured to ignore the response but also to parse the response. This is not possible."))
	}

	makeRequest := func() (finalErr error) {
		if ignoreResponse {
			// This means we want to run this closure asynchronously and not be
			// canceled when the parent context is canceled.
			//
			// The webhook will still cancel after 30 seconds as that is the
			// configured timeout for the HTTP client.
			ctx = context.WithoutCancel(ctx)
		}
		ctx, span := tracer.Start(ctx, "selfservice.webhook")
		defer otelx.End(span, &finalErr)

		if emitEvent {
			InstrumentHTTPClientForEvents(ctx, httpClient, triggerID, webhookID)
		}

		defer func(startTime time.Time) {
			traceID, spanID := span.SpanContext().TraceID(), span.SpanContext().SpanID()
			logger := e.deps.Logger().WithField("otel", map[string]string{
				"trace_id": traceID.String(),
				"span_id":  spanID.String(),
			}).WithField("duration", time.Since(startTime))
			if finalErr != nil {
				if emitEvent && !errors.Is(finalErr, context.Canceled) {
					span.AddEvent(events.NewWebhookFailed(ctx, finalErr, triggerID, webhookID))
				}
				if ignoreResponse {
					logger.WithError(finalErr).Warning("Webhook request failed but the error was ignored because the configuration indicated that the upstream response should be ignored")
				} else {
					logger.WithError(finalErr).Error("Webhook request failed")
				}
			} else {
				logger.Info("Webhook request succeeded")
				if emitEvent {
					span.AddEvent(events.NewWebhookSucceeded(ctx, triggerID, webhookID))
				}
			}
		}(time.Now())

		builder, err := request.NewBuilder(ctx, e.conf, e.deps, request.WithCache(jsonnetCache))
		if err != nil {
			return err
		}

		span.SetAttributes(
			attribute.String("webhook.jsonnet.template-uri", builder.Config.TemplateURI),
			attribute.Bool("webhook.can_interrupt", canInterrupt),
			attribute.Bool("webhook.response.ignore", ignoreResponse),
			attribute.Bool("webhook.response.parse", parseResponse),
		)

		data.RequestHeaders = RemoveDisallowedHeaders(data.RequestHeaders, e.deps.Config().WebhookHeaderAllowlist(ctx))

		req, err := builder.BuildRequest(ctx, data)
		if errors.Is(err, request.ErrCancel) {
			span.SetAttributes(attribute.Bool("webhook.jsonnet.canceled", true))
			return nil
		} else if err != nil {
			return err
		}

		if data.Identity != nil {
			span.SetAttributes(
				attribute.String("webhook.identity.id", data.Identity.ID.String()),
				attribute.String("webhook.identity.nid", data.Identity.NID.String()),
			)
		}

		e.deps.Logger().WithRequest(req.Request).Info("Dispatching webhook")

		req = req.WithContext(ctx)

		resp, err := httpClient.Do(req)
		if err != nil {
			if IsTimeoutError(err) {
				return herodot.DefaultError{
					CodeField:     http.StatusGatewayTimeout,
					StatusField:   http.StatusText(http.StatusGatewayTimeout),
					GRPCCodeField: grpccodes.DeadlineExceeded,
					ErrorField:    err.Error(),
					ReasonField:   "A third-party upstream service could not be reached. Please try again later.",
				}.WithWrap(errors.WithStack(err))
			}
			return errors.WithStack(err)
		}
		defer func() { _ = resp.Body.Close() }()
		resp.Body = io.NopCloser(io.LimitReader(resp.Body, 5<<20)) // read at most 5 MB from the response
		span.SetAttributes(semconv.HTTPAttributesFromHTTPStatusCode(resp.StatusCode)...)

		if resp.StatusCode >= http.StatusBadRequest {
			span.SetStatus(codes.Error, "HTTP status code >= 400")
			if canInterrupt || parseResponse {
				if err := parseWebhookResponse(resp, data.Identity); err != nil {
					return err
				}
			}
			return herodot.DefaultError{
				CodeField:     http.StatusBadGateway,
				StatusField:   http.StatusText(http.StatusBadGateway),
				GRPCCodeField: grpccodes.Aborted,
				ReasonField:   "A third-party upstream service responded improperly. Please try again later.",
				ErrorField:    fmt.Sprintf("webhook failed with status code %v", resp.StatusCode),
			}
		}

		if parseResponse {
			return parseWebhookResponse(resp, data.Identity)
		}
		return nil
	}

	if !ignoreResponse {
		t0 := time.Now()
		err := makeRequest()
		reqlog.AccumulateExternalLatency(ctx, time.Since(t0))
		return err
	}
	go func() {
		// we cannot handle the error as we are running async, and it is logged anyway
		_ = makeRequest()
	}()
	return nil
}
```

- `execute` 读取配置：`ignoreResponse = Response.Ignore`、`canInterrupt`、`parseResponse = Response.Parse`、`emitEvent` 默认 true、`webhookID` 与随机 `triggerID`（L303-313）。若 `ignoreResponse` 与 `parseResponse` 或 `canInterrupt` 同时为真，直接返回配置错误（L314-316）。
- `ignoreResponse` 为真时在请求闭包中把 ctx 换成 `context.WithoutCancel`（L319-326），注释写明 HTTP 客户端超时为 30 秒；随后以 goroutine 异步执行并立即返回 nil（L435-439）。同步模式则计时并等待 `makeRequest()`（L429-434）。因此 `Response.Ignore=true` 的 webhook 失败不会阻断登录/注册/设置流程，也不会把错误回传给用户。
- 请求构造：`request.NewBuilder`（带 Jsonnet 缓存）按模板生成请求（L357-360）；通过 `RemoveDisallowedHeaders` 按配置 `WebhookHeaderAllowlist` 过滤原始请求头（L369、L442-452），只保留白名单头，避免把 Cookie/Authorization 等敏感头默认转发给第三方。
- 日志与事件：`InstrumentHTTPClientForEvents` 在启用事件时注入 `Ory-Webhook-Request-ID`/`Ory-Webhook-Trigger-ID` 并记录投递事件（L330-332）；失败（非 context.Canceled）添加 `NewWebhookFailed` 事件，忽略响应时仅 Warning、非忽略时 Error；成功记录 “Webhook request succeeded” 并添加 `NewWebhookSucceeded`（L334-355）。`Dispatching webhook`（L386）是请求发出前的日志点。
- 响应处理：响应体限制读取最多 5 MB（`io.LimitReader(resp.Body, 5<<20)`，L404）；状态码 ≥400 时，若 `canInterrupt` 或 `parseResponse` 为真，先调用 `parseWebhookResponse` 解析验证错误，否则统一返回 502 `BadGateway`（L407-421）；成功且 `parseResponse` 为真时也调用 `parseWebhookResponse` 尝试把响应中的 identity 字段写回当前身份对象（L423-425）。超时错误映射为 504 `GatewayTimeout`（L392-399）。
- 关键检测点：webhook 请求是服务端从 Kratos 发出的，源地址是 Kratos 服务；请求体由 Jsonnet 模板生成，可能包含身份特征、请求头快照与 Cookie（模板上下文 `templateContext` 定义在同文件 L74-114，正文引用）。`canInterrupt=true` 时 webhook 的 4xx/5xx 或返回的验证消息可以阻断流程，是外部系统影响认证结果的反向信任通道。

原文件 `selfservice/hook/web_hook.go` L455-547：

```go
func parseWebhookResponse(resp *http.Response, id *identity.Identity) (err error) {
	if resp == nil {
		return errors.Errorf("empty response provided from the webhook")
	}

	if resp.StatusCode == http.StatusOK {
		type localIdentity identity.Identity
		var hookResponse struct {
			Identity *localIdentity `json:"identity"`
		}
		// io.ReadAll is safe, because resp.Body is already a limited reader.
		body, err := io.ReadAll(resp.Body)
		if err != nil {
			return errors.Wrap(err, "webhook response body could not be read")
		}
		if err = json.Unmarshal(body, &hookResponse); err != nil {
			return errors.Wrap(err, "webhook response could not be unmarshalled properly from JSON")
		}

		if hookResponse.Identity == nil {
			return nil
		}

		if len(hookResponse.Identity.Traits) > 0 {
			id.Traits = hookResponse.Identity.Traits
		}

		if len(hookResponse.Identity.SchemaID) > 0 {
			id.SchemaID = hookResponse.Identity.SchemaID
		}

		if len(hookResponse.Identity.State) > 0 {
			id.State = hookResponse.Identity.State
		}

		if len(hookResponse.Identity.VerifiableAddresses) > 0 {
			id.VerifiableAddresses = hookResponse.Identity.VerifiableAddresses
		}

		if len(hookResponse.Identity.RecoveryAddresses) > 0 {
			id.RecoveryAddresses = hookResponse.Identity.RecoveryAddresses
		}

		if len(hookResponse.Identity.MetadataPublic) > 0 {
			id.MetadataPublic = hookResponse.Identity.MetadataPublic
		}

		if len(hookResponse.Identity.MetadataAdmin) > 0 {
			id.MetadataAdmin = hookResponse.Identity.MetadataAdmin
		}

		if gjson.GetBytes(body, "identity.external_id").Exists() {
			id.ExternalID = hookResponse.Identity.ExternalID
		}

		return nil
	} else if resp.StatusCode == http.StatusNoContent {
		return nil
	} else if resp.StatusCode >= http.StatusBadRequest {
		var hookResponse rawHookResponse
		if err := json.NewDecoder(resp.Body).Decode(&hookResponse); err != nil {
			return errors.Wrap(err, "webhook response could not be unmarshalled properly from JSON")
		}

		var validationErrs []*schema.ValidationError
		for _, msg := range hookResponse.Messages {
			messages := text.Messages{}
			for _, detail := range msg.DetailedMessages {
				var msgType text.UITextType
				if detail.Type == "error" {
					msgType = text.Error
				} else {
					msgType = text.Info
				}
				messages.Add(&text.Message{
					ID:      text.ID(detail.ID),
					Text:    detail.Text,
					Type:    msgType,
					Context: detail.Context,
				})
			}
			validationErrs = append(validationErrs, schema.NewHookValidationError(msg.InstancePtr, "a webhook target returned an error", messages))
		}

		if len(validationErrs) == 0 {
			return errors.New("error while parsing webhook response: got no validation errors")
		}

		return schema.NewValidationListError(validationErrs)
	}

	return nil
}
```

- `parseWebhookResponse` 对 `200 OK`（L460-510）把响应体解析为 `{identity: {...}}`，若存在 `identity` 且字段非空，则把 `Traits`、`SchemaID`、`State`、`VerifiableAddresses`、`RecoveryAddresses`、`MetadataPublic`、`MetadataAdmin` 覆盖写回传入的身份对象（L478-504）；若响应体 JSON 中存在 `identity.external_id` 键，还会覆盖 `ExternalID`（L506-508）。这意味着 webhook 可在登录/注册/设置流程中改写身份的 traits、状态、可验证/恢复地址与管理元数据；覆盖后的对象是否通过 schema 校验取决于后续 `IdentityManager().Update`/`Create` 的校验。
- 对 `204 No Content` 直接返回 nil（L511-512）；对其他 ≥400 的响应，解析 `messages[].detailed_messages[]`，把 `detail.Type == "error"` 映射为错误文本、其余映射为信息文本，构造 `schema.NewHookValidationError(msg.InstancePtr, ...)` 并返回 `schema.NewValidationListError`（L513-544）；若没有任何 validation message，返回普通错误（L539-541），由调用方映射为 502。
- 结合第 6 节 `execute` 的调用顺序：状态码 ≥400 时先解析（得到校验错误则直接返回给流程 UI），否则返回 502。因此一个能控制 webhook 响应的外部服务可以通过 `messages` 把任意文本注入流程的字段错误提示；其 `instance_ptr` 由 webhook 响应控制。

## 7. 地址验证 Hook 与请求认证配置

原文件 `selfservice/hook/require_verified_address.go` L33-61：

```go
var _ login.PostHookExecutor = new(AddressVerifier)

type (
	addressVerifierDependencies interface {
		config.Provider
		nosurfx.CSRFTokenGeneratorProvider
		nosurfx.CSRFProvider
		verification.StrategyProvider
		verification.FlowPersistenceProvider
		identity.PrivilegedPoolProvider
		httpx.WriterProvider
		otelx.Provider
	}
	AddressVerifier struct {
		r addressVerifierDependencies
	}
)

func NewAddressVerifier(r addressVerifierDependencies) *AddressVerifier {
	return &AddressVerifier{
		r: r,
	}
}

func (e *AddressVerifier) ExecuteLoginPostHook(w http.ResponseWriter, r *http.Request, _ node.UiNodeGroup, f *login.Flow, s *session.Session) (err error) {
	ctx, span := e.r.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.hook.Verifier.do")
	r = r.WithContext(ctx)
	defer otelx.End(span, &err)

```

- `AddressVerifier` 是登录后 hook，依赖配置、CSRF 生成器、验证策略提供者、验证流程持久层、特权身份池与 writer（L35-55）；`ExecuteLoginPostHook` 创建 span 后进入验证逻辑（L57-60）。
- 紧随本段之后的 L62-91 是对 `UseLegacyRequireVerifiedLoginError` 特性开关的两次检查：旧行为下仅对 `password` 方法生效、且未验证时直接返回 `login.ErrAddressNotVerified`；因原文含上游遗留标记行，本注释未把 L62-91 作为代码块节选，按原文静态阅读说明。L92 起进入新行为。

原文件 `selfservice/hook/require_verified_address.go` L93-150：

```go
	i := s.Identity
	for k := range i.VerifiableAddresses {
		address := &i.VerifiableAddresses[k]
		if address.Value == "" {
			continue
		}

		verificationFlow, err := verification.NewPostHookFlow(e.r.Config(),
			e.r.Config().SelfServiceFlowVerificationRequestLifespan(ctx),
			e.r.GenerateCSRFToken(r), r, strategies, f)
		if err != nil {
			return err
		}

		verificationFlow.State = flow.StateEmailSent
		for _, strategy := range strategies {
			if ps, isPrimary := strategy.(verification.PrimaryStrategy); isPrimary {
				verificationFlow.Active = sqlxx.NullString(ps.NodeGroup())
			}
			if err := strategy.PopulateVerificationMethod(r, verificationFlow); err != nil {
				return err
			}
		}

		verificationFlow.SessionID = uuid.NullUUID{UUID: s.ID, Valid: true}
		verificationFlow.IdentityID = uuid.NullUUID{UUID: s.Identity.ID, Valid: true}

		verificationFlow.UI.Nodes.Append(
			node.NewInputField(address.Via, address.Value, node.CodeGroup, node.InputAttributeTypeSubmit).
				WithMetaLabel(text.NewInfoNodeResendOTP()),
		)

		if err := e.r.VerificationFlowPersister().CreateVerificationFlow(ctx, verificationFlow); err != nil {
			return err
		}

		if err := primaryStrategy.SendVerificationCode(ctx, verificationFlow, i, address); err != nil {
			return err
		}

		flowURL := verificationFlow.AppendTo(e.r.Config().SelfServiceFlowVerificationUI(ctx)).String()
		continueWith := flow.NewContinueWithVerificationUI(verificationFlow.ID, address.Value, flowURL)
		f.AddContinueWith(continueWith)

		if x.IsJSONRequest(r) {
			e.r.Writer().WriteErrorCode(w, r, http.StatusForbidden, flow.ErrorWithContinueWith(login.ErrAddressNotVerified, continueWith))
			return errors.WithStack(login.ErrHookAbortFlow)
		}

		if x.IsBrowserRequest(r) {
			http.Redirect(w, r, flowURL, http.StatusSeeOther)
			return errors.WithStack(login.ErrHookAbortFlow)
		}

		return errors.WithStack(login.ErrHookAbortFlow)
	}

	return login.ErrAddressNotVerified
```

- 在 `len(s.Identity.VerifiableAddresses) == 0` 时返回 `ErrMisconfiguration`（500 配置错误，L71-73 在节选段之前）；循环检查任意地址 `Verified` 为 true 则直接放行（L75-79）。
- 否则获取当前启用的验证策略与主策略（L81-84），对每个非空可验证地址新建 `NewPostHookFlow` 验证流程：状态直接设为 `sent_email`，`Active` 设为主策略节点组，调用所有策略的 `PopulateVerificationMethod`（L100-115），把 `SessionID`/`IdentityID` 写入流程（L117-118），追加“重发验证码”输入节点（L120-123），创建流程并调用 `primaryStrategy.SendVerificationCode` 发送验证码（L125-131）。
- 对每个地址都生成 `continue_with` 的验证 UI 项（L133-135）；JSON 请求返回 403 `ErrAddressNotVerified` 并带 `continue_with`，浏览器请求 303 重定向到验证 flow UI，随后都返回 `login.ErrHookAbortFlow` 中止后续 hook（L137-147）。因此登录后“未验证地址”会把用户导向验证流程，而不是直接签发可用的最终响应（若 SessionIssuer 等后续 hook 被中止）。
- 该 hook 未在循环外对“发送失败”做降级；`SendVerificationCode` 返回错误会直接返回错误，流程可能停在已创建验证流程但未发送的状态。

原文件 `request/config.go` L1-33：

```go
// Copyright © 2023 Ory Corp
// SPDX-License-Identifier: Apache-2.0

package request

import (
	"net/http"
)

type (
	AuthConfig = struct {
		Type   string         `json:"type" koanf:"type"`
		Config map[string]any `json:"config" koanf:"config"`
	}
	ResponseConfig = struct {
		Parse  bool `json:"parse" koanf:"parse"`
		Ignore bool `json:"ignore" koanf:"ignore"`
	}
	Config struct {
		ID                 string            `json:"id" koanf:"id"`
		Method             string            `json:"method" koanf:"method"`
		URL                string            `json:"url" koanf:"url"`
		TemplateURI        string            `json:"body" koanf:"body"`
		Headers            map[string]string `json:"headers" koanf:"headers"`
		Auth               AuthConfig        `json:"auth" koanf:"auth"`
		EmitAnalyticsEvent *bool             `json:"emit_analytics_event" koanf:"emit_analytics_event"`
		CanInterrupt       bool              `json:"can_interrupt" koanf:"can_interrupt"`
		Response           ResponseConfig    `json:"response" koanf:"response"`

		auth   AuthStrategy
		header http.Header
	}
)
```

- Webhook 与 courier HTTP 通道共用的请求配置 `Config` 字段包括 `ID`、`Method`、`URL`、`TemplateURI`（正文模板）、`Headers`、`Auth`、`EmitAnalyticsEvent`、`CanInterrupt` 与 `Response{Parse, Ignore}`（L17-32）。
- `CanInterrupt` 与 `Response.Parse/Ignore` 的组合决定失败是否阻断流程、响应是否参与回写；`EmitAnalyticsEvent` 为 `*bool`，未设置时在 webhook 执行处默认 true（`web_hook.go` L308）。

原文件 `request/auth.go` L24-57：

```go
	AuthStrategy interface {
		apply(req *retryablehttp.Request)
	}
)

func authStrategy(typ string, config map[string]any) (AuthStrategy, error) {
	switch typ {
	case "":
		return NewNoopAuthStrategy(), nil
	case "api_key":
		name, ok := config["name"].(string)
		if !ok {
			return nil, fmt.Errorf("api_key auth strategy requires a string name")
		}
		value, ok := config["value"].(string)
		if !ok {
			return nil, fmt.Errorf("api_key auth strategy requires a string value")
		}
		in, _ := config["in"].(string) // in is optional
		return NewAPIKeyStrategy(in, name, value), nil
	case "basic_auth":
		user, ok := config["user"].(string)
		if !ok {
			return nil, fmt.Errorf("basic_auth auth strategy requires a string user")
		}
		password, ok := config["password"].(string)
		if !ok {
			return nil, fmt.Errorf("basic_auth auth strategy requires a string password")
		}
		return NewBasicAuthStrategy(user, password), nil
	}

	return nil, fmt.Errorf("unsupported auth type: %s", typ)
}
```

- `authStrategy` 支持三种类型：空字符串返回 noop；`api_key` 要求 `name` 与 `value` 为非空字符串、`in` 可选；`basic_auth` 要求 `user` 与 `password` 为非空字符串；其它类型报错（L29-57）。
- `api_key` 的 `in` 决定凭据放在 cookie（`cookie`）还是 header（`header` 或空，默认 header；L84-93，其中 L89 是上游遗留标记行未节选）。注意源码对 `in` 的值没有白名单校验，非 `cookie` 的任意值都会落到 header 分支；配置值来自 Kratos 自身配置，若配置被篡改则 webhook 请求可携带任意自定义凭据头。

## 8. 未覆盖范围与复验方法

- 未逐段节选但已归档的相关文件：`selfservice/flow/settings/flow.go`（定义设置流程字段与 `NewFlow`）、`selfservice/flow/logout/handler.go`（注销流程与 token，见注释 04）、`selfservice/hook/hooks.go` 之外的 `verification` 相关执行器（`selfservice/hook/verification.go` 未归档）。因此注销流程与发送验证邮件的细节在本注释中仅按引用说明。
- 未归档的相关实现：`selfservice/flow/recovery/*`、`selfservice/flow/verification/*` 完整 handler/hook、`selfservice/hook/verification.go`、`selfservice/hook/show_verification_ui.go`、`selfservice/hook/password_migration_hook.go`、`request/builder.go`、`driver/registry_default.go`、`x/redir/secure_redirect.go` 之外的 `x/` 重定向实现、`hydra` 客户端与 `events` 实现。因此 `SecureRedirectTo` 的完整校验规则、Jsonnet 模板求值细节、Hydra 客户端行为与事件投递去向未逐行核对。
- 上游遗留标记行：`selfservice/hook/require_verified_address.go` L62、L69、L86、L91 与 `selfservice/hook/web_hook.go` L555、L566、L574、`request/auth.go` L89 含遗留标记注释，本注释节选均避开；`selfservice/flow/login/hook.go` 与其它文件中的普通注释均在节选范围内（不含禁用词）。
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（或 Python `hashlib.sha256`）核对 90 个归档文件；按每个代码块前的 `路径` 与 `L起-止` 在上游固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` 中定位原文；若行号或字符不符，以固定提交原文为准并在专题修订时更正。
- 本注释未运行 Kratos、Hydra、SMTP、Go 测试或任何登录/注册/设置/webhook 请求；所有关于流程分支、hook 中止、响应结构、webhook 回写与地址验证行为的判断均来自上述静态原文与配置默认值。
