# 04-JWT 解析声明校验与序列化注释

本注释围绕 JWT 的全局设置、安全与快速解析路径、嵌套解析、签名与序列化、声明校验器、HTTP 请求提取、时间声明编解码和错误类型展开。所有节选均来自固定提交的归档原文，逐行核对；本专题仅做静态阅读和文本分析，未安装 Go 工具链、未编译、未运行任何解析、签名、校验或 HTTP 提取代码，所有结论未执行、未实测。

## 01. JWT 全局设置的截断与精度范围

原文件 `jwt/jwt.go` L33-97：
```go
func Settings(options ...GlobalOption) error {
	var flattenAudience *bool
	var parsePedantic *bool
	var parsePrecision = types.MaxPrecision + 1  // illegal value, so we can detect nothing was set
	var formatPrecision = types.MaxPrecision + 1 // illegal value, so we can detect nothing was set
	truncation := time.Duration(-1)
	for _, opt := range options {
		switch opt.Ident() {
		case identTruncation{}:
			truncation = option.MustGet[time.Duration](opt)
		case identFlattenAudience{}:
			b := option.MustGet[bool](opt)
			flattenAudience = &b
		case identNumericDateParsePedantic{}:
			b := option.MustGet[bool](opt)
			parsePedantic = &b
		case identNumericDateParsePrecision{}:
			v := option.MustGet[int](opt)
			if v < 0 || v > int(types.MaxPrecision) {
				return fmt.Errorf(`jwt.Settings: WithNumericDateParsePrecision(%d) is out of range; must be between 0 and %d (inclusive)`, v, types.MaxPrecision)
			}
			parsePrecision = uint32(v)
		case identNumericDateFormatPrecision{}:
			v := option.MustGet[int](opt)
			if v < 0 || v > int(types.MaxPrecision) {
				return fmt.Errorf(`jwt.Settings: WithNumericDateFormatPrecision(%d) is out of range; must be between 0 and %d (inclusive)`, v, types.MaxPrecision)
			}
			formatPrecision = uint32(v)
		}
	}

	muSettings.Lock()
	defer muSettings.Unlock()

	if parsePrecision <= types.MaxPrecision { // remember we set default to max + 1
		types.ParsePrecision.Store(parsePrecision)
	}

	if formatPrecision <= types.MaxPrecision { // remember we set default to max + 1
		types.FormatPrecision.Store(formatPrecision)
	}

	if parsePedantic != nil {
		var newVal uint32
		if *parsePedantic {
			newVal = 1
		}
		types.Pedantic.Store(newVal)
	}

	if flattenAudience != nil {
		opts := TokenOptionSet(defaultOptions.Load())
		if *flattenAudience {
			opts.Enable(FlattenAudience)
		} else {
			opts.Disable(FlattenAudience)
		}
		defaultOptions.Store(opts.Value())
	}

	if truncation >= 0 {
		defaultTruncation.Store(int64(truncation))
	}

	return nil
```

全局设置可改变时间截断、aud 数组压缩、数字日期解析的严格模式，以及解析与格式化的精度（0 到 9 位小数秒）。这些设置作用于进程内后续 JWT 操作，且数字日期精度会同时影响解析时接受的分数位和序列化输出；阅读时必须把它们与逐调用选项和 javax 时间裁切一起考虑，不能假设默认始终是整数秒。

## 02. Parse 的安全默认值与单密钥快速路径

原文件 `jwt/jwt.go` L111-173：
```go
// Parse parses the JWT token payload and creates a new `jwt.Token` object.
// The token must be encoded in JWS compact format, or a raw JSON form of JWT
// without any signatures.
//
// Signed input is verified by default. Pass `jwt.WithKey()`,
// `jwt.WithKeySet()`, `jwt.WithKeyProvider()`, or `jwt.WithVerifyAuto()`
// when verification is required. A bare `jwt.Parse()` call returns an error;
// to intentionally skip verification, pass `jwt.WithVerify(false)` or use
// `jwt.ParseInsecure()`.
//
// `Parse()` also accepts `ValidateOption` values. Validation runs by default
// after parsing, so `jwt.WithValidate(true)` is only needed to override a
// prior `jwt.WithValidate(false)` in the same option set. Pass
// `jwt.WithValidate(false)` if you need to defer validation and call
// `Validate()` yourself later.
//
// The default validators check only the time-based claims: `exp`
// (via `IsExpirationValid`), `nbf` (via `IsNbfValid`), and `iat`
// (via `IsIssuedAtValid`). Issuer (`iss`), audience (`aud`), subject
// (`sub`), and any other claim are NOT validated unless the caller
// explicitly requests it by passing the corresponding option, e.g.
// `jwt.WithIssuer()`, `jwt.WithAudience()`, `jwt.WithSubject()`, or a
// custom `jwt.WithValidator()`. See `jwt.Validate` for details.
//
// To produce nested JWTs, use
// `jwt.NewSerializer().Sign(...).Encrypt(...).Serialize(...)`. `Parse()` does
// not decrypt JWE envelopes; decrypt the outer JWE before calling it.
//
// During verification, if the JWS headers specify a key ID (`kid`), the
// key used for verification must match the specified ID. If you are somehow
// using a key without a `kid` (which is highly unlikely if you are working
// with a JWT from a well-known provider), you can work around this by
// modifying the `jwk.Key` and setting its `kid` field.
//
// This function takes both ParseOption and ValidateOption types:
// ParseOptions control parsing and verification behavior, and
// ValidateOptions are passed to `Validate()` when automatic validation is
// enabled.
//
// For the common case — a single `jwt.WithKey()` naming a concrete signature
// algorithm (no per-key suboptions), over a compact JWS — Parse verifies
// through an internal fast path (see `jws.VerifyCompactFast`) that avoids
// fully materializing the JWS message. This fast path is transparent: it
// applies only to a minimal protected header (`alg` once, an optional single
// `typ`/`kid`/`cty`, nothing else, no JSON escapes — see
// `jws.VerifyCompactFast` for the exact shape), and any other header —
// including one carrying duplicate, unknown, or key-source parameters,
// `crit`, or `b64`, or one with no `alg` — is automatically reverified
// through the full `jws.Verify` path, so the result matches what `jws.Verify`
// would return. In particular a protected header with duplicate parameter
// names is rejected, and a protected header with no `alg` is verified under
// the algorithm passed to `jwt.WithKey()`, as `jws.Verify` does.
//
// The fast path is a close but not byte-for-byte mirror of `jws.Verify`'s
// header parsing. It validates parameter names and that `alg`/`typ`/`kid`/`cty`
// are JSON strings, so the common divergences — duplicate names, non-string
// values — are rejected, matching `jws.Verify`. A residual gap remains only
// for value-level leniency the fast JSON parser tolerates but
// `encoding/json/v2` does not (e.g. a raw control character or invalid UTF-8
// inside a JSON string value); for byte-for-byte `jws.Verify` header
// validation, call `jws.Verify` directly. The signature is always verified, so
// any residual difference is a parser-strictness nuance, not a security bypass.
func Parse(s []byte, options ...ParseOption) (Token, error) {
```

Parse 文档说明默认开启验签与声明校验，但默认只校验 iat、exp、nbf，iss、aud、sub、jti 需要调用方显式提供相应选项才校验。仅传一个无权子选项的 WithKey 时会走紧凑格式快速路径；受保护头不是最小形状时回落到完整 jws.Verify，以保留 crit 与严格 JSON 重复名称拒绝等权威语义。

## 03. ParseInsecure 的拒绝清单

原文件 `jwt/jwt.go` L181-211：
```go
// ParseInsecure is exactly the same as Parse(), but it disables
// signature verification and token validation.
//
// `jwt.WithVerify()` and `jwt.WithValidate()` may not be specified
// because they would conflict with the function's purpose. Likewise,
// the key-bearing options `jwt.WithKey()`, `jwt.WithKeySet()`,
// `jwt.WithKeyProvider()`, and `jwt.WithVerifyAuto()` are rejected so
// that typos like `jwt.ParseInsecure(data, jwt.WithKey(...))` cannot
// silently skip verification. Use `jwt.Parse` when a key is available.
//
// `jwt.WithVerifyOption()` is rejected whatever it wraps, because
// `jws.Verify()` is never called and the wrapped option would have no effect.
func ParseInsecure(s []byte, options ...ParseOption) (Token, error) {
	for _, opt := range options {
		switch opt.Ident() {
		case identVerify{}, identValidate{}:
			return nil, parseErrorf(`jwt.ParseInsecure`, `jwt.WithVerify() and jwt.WithValidate() may not be specified`)
		case identKey{}, identKeySet{}, identKeyProvider{}, identVerifyAuto{}:
			return nil, parseErrorf(`jwt.ParseInsecure`, `key-bearing options (jwt.WithKey, jwt.WithKeySet, jwt.WithKeyProvider, jwt.WithVerifyAuto) may not be specified; use jwt.Parse to verify with a key`)
		case identVerifyOption{}:
			return nil, parseErrorf(`jwt.ParseInsecure`, `jwt.WithVerifyOption() may not be specified; signatures are not verified, so it would have no effect`)
		}
	}

	options = append(options, WithVerify(false), WithValidate(false))
	tok, err := Parse(s, options...)
	if err != nil {
		return nil, parseErrorf(`jwt.ParseInsecure`, `failed to parse token: %w`, err)
	}
	return tok, nil
}
```

ParseInsecure 是显式的不安全入口，它拒绝调用方再传入验签、校验、密钥、密钥集、密钥提供器、自动取键或验签子选项，并强制关闭验签与声明校验。也就是说它不能与任何安全选项组合成半安全状态；调用方若只需跳过声明校验或验签，应使用显式选项而不是把它当作可叠加的宽松开关。

## 04. parseBytes 的默认开关与缺少密钥错误

原文件 `jwt/jwt.go` L230-331：
```go
type parseCtx struct {
	token              Token
	validateOpts       []ValidateOption
	verifyOpts         []jws.VerifyOption
	localReg           *json.Registry
	strictStringClaims *bool // per-call override; nil = use global
	pedantic           bool
	skipVerification   bool
	validate           bool
	lenientBase64      bool // when true, skip VerifyCompactFast to use lenient base64 decoding
	withKeyCount       int
	withKey            *withKey // this is used to detect if we have a WithKey option
}

func parseBytes(data []byte, options ...ParseOption) (Token, error) {
	// Fast path: exactly one WithKey option, data looks like compact JWS.
	data = bytes.TrimSpace(data)
	var fctx fastParseCtx
	if tryFastPath(&fctx, data, options) {
		return parseCompactFast(data, &fctx)
	}

	var ctx parseCtx

	// Validation is turned on by default. You need to specify
	// jwt.WithValidate(false) if you want to disable it
	ctx.validate = true

	// Verification is required (i.e., it is assumed that the incoming
	// data is in JWS format) unless the user explicitly asks for
	// it to be skipped.
	verification := true

	var verifyOpts []Option
	for _, o := range options {
		if v, ok := o.(ValidateOption); ok {
			ctx.validateOpts = append(ctx.validateOpts, v)
			// context is used for both verification and validation, so we can't just continue
			switch o.Ident() {
			case identContext{}:
			default:
				continue
			}
		}

		switch o.Ident() {
		case identKey{}:
			// it would be nice to be able to detect if ctx.verifyOpts[0]
			// is a WithKey option, but unfortunately at that point we have
			// already converted the options to a jws option, which means
			// we can no longer compare its Ident() to jwt.identKey{}.
			// So let's just count this here
			ctx.withKeyCount++
			if ctx.withKeyCount == 1 {
				ctx.withKey = option.MustGet[*withKey](o)
			}
			verifyOpts = append(verifyOpts, o)
		case identKeySet{}, identVerifyAuto{}, identVerifyOption{}, identKeyProvider{}, identBase64Encoder{}, identContext{}:
			verifyOpts = append(verifyOpts, o)
		case identToken{}:
			ctx.token = option.MustGet[Token](o)
		case identPedantic{}:
			ctx.pedantic = option.MustGet[bool](o)
		case identValidate{}:
			ctx.validate = option.MustGet[bool](o)
		case identVerify{}:
			verification = option.MustGet[bool](o)
		case identTypedClaim{}:
			pair := option.MustGet[claimPair](o)
			if ctx.localReg == nil {
				ctx.localReg = json.NewRegistry()
			}
			ctx.localReg.Register(pair.Name, pair.Value)
		case identStrictStringClaims{}:
			v := option.MustGet[bool](o)
			ctx.strictStringClaims = &v
		case identStrictBase64Encoding{}:
			if !option.MustGet[bool](o) {
				ctx.lenientBase64 = true
			}
		}
	}

	if !verification {
		ctx.skipVerification = true
	}

	lvo := len(verifyOpts)
	if lvo == 0 && verification {
		return nil, fmt.Errorf(`jwt.Parse: no keys for verification are provided (use jwt.WithVerify(false) to explicitly skip)`)
	}

	if lvo > 0 {
		converted, err := toVerifyOptions(verifyOpts...)
		if err != nil {
			return nil, fmt.Errorf(`jwt.Parse: failed to convert options into jws.VerifyOption: %w`, err)
		}
		ctx.verifyOpts = converted
	}

	return parse(&ctx, data)
}
```

parseBytes 在没有显式关闭时默认启用校验与验签；如果在需要验签时没有提供验签选项或密钥，会返回缺少验签密钥的错误而不是静默跳过。该函数还创建并传递解析上下文，随后按验签、载荷提取、JSON 反序列化顺序推进。安全默认的关键在于：调用方不传选项并不等于只解析不验证。

## 05. verifyJWS 的快慢路径与严格 base64 诊断

原文件 `jwt/jwt.go` L342-391：
```go
func verifyJWS(ctx *parseCtx, payload []byte) ([]byte, int, error) {
	lvo := len(ctx.verifyOpts)
	if lvo == 0 {
		return nil, _JwsVerifySkipped, nil
	}

	if lvo == 1 && ctx.withKeyCount == 1 && !ctx.lenientBase64 {
		wk := ctx.withKey
		alg, ok := wk.alg.(jwa.SignatureAlgorithm)
		if ok && len(wk.options) == 0 {
			verified, err := jws.VerifyCompactFast(wk.key, payload, alg)
			if err == nil {
				return verified, peekJWSNestedState(ctx, payload), nil
			}
			// VerifyCompactFast refuses any header outside its minimal
			// shape (crit and b64 are specific cases of this); on that
			// umbrella sentinel, fall through to jws.Verify below so the
			// full validateCritical rule set and json/v2's strict header
			// handling (e.g. duplicate-name rejection) apply.
			if !errors.Is(err, jws.ErrNonMinimalHeader()) {
				// The fast path uses strict base64url (RFC 7515).
				// On a strict-decode failure, surface a diagnosis
				// first ("input is not strict RFC 7515 base64url")
				// and only then mention the conditional remedy —
				// the failure shape can't distinguish a known-non-
				// conforming issuer from genuinely malformed /
				// tampered input, so the caller has to make that
				// call deliberately. Without the diagnosis-first
				// shape, the previous wording read as a fix-it
				// instruction and tilted users toward weakening
				// strictness reflexively.
				var corrupt base64.CorruptInputError
				if errors.As(err, &corrupt) {
					return nil, _JwsVerifyDone, fmt.Errorf(
						`jwt.Parse: base64url decode failed under strict RFC 7515 rule; if the issuer is known to emit padded or standard-base64 alphabet, retry with jwt.WithStrictBase64Encoding(false), otherwise treat the input as malformed: %w`,
						err,
					)
				}
				return nil, _JwsVerifyDone, err
			}
		}
	}

	verifyOpts := append(ctx.verifyOpts, jws.WithCompact())
	verified, err := jws.Verify(payload, verifyOpts...)
	if err != nil {
		return nil, _JwsVerifyDone, err
	}
	return verified, peekJWSNestedState(ctx, payload), nil
}
```

verifyJWS 在单个静态密钥且无子选项、未关闭严格 base64 时调用 jws.VerifyCompactFast；快速路径因非最小头拒绝时回落到完整 jws.Verify。严格解码失败会先返回明确的非严格 base64url 诊断，并提示只有在确认签发方已知使用填充或标准字母表时才可放宽；否则应把输入视为畸形或被篡改。

## 06. 嵌套 JWT 的层数上限与格式判断

原文件 `jwt/jwt.go` L424-480：
```go
func parse(ctx *parseCtx, data []byte) (Token, error) {
	payload := data
	const maxDecodeLevels = 2

	// If cty = `JWT`, we expect this to be a nested structure
	var expectNested bool

OUTER:
	for i := range maxDecodeLevels {
		switch kind := jwx.GuessFormat(payload); kind {
		case jwx.JWT:
			if ctx.pedantic {
				if expectNested {
					return nil, fmt.Errorf(`expected nested encrypted/signed payload, got raw JWT`)
				}
			}

			if i == 0 && !ctx.skipVerification {
				// We were NOT enveloped in other formats
				v, state, err := verifyJWS(ctx, payload)
				if err != nil {
					return nil, err
				}
				// Input that verifies is a JWS, whatever GuessFormat called
				// it (a JSON serialization may look like a JWT). Only the
				// verified payload may become the token.
				payload = v
				if !ctx.pedantic {
					continue
				}
				if state == _JwsVerifyExpectNested {
					expectNested = true
					continue OUTER
				}
			}

			break OUTER
		case jwx.InvalidFormat:
			return nil, UnknownPayloadTypeError()
		case jwx.UnknownFormat:
			// "Unknown" may include invalid JWTs, for example, those who lack "aud"
			// claim. We could be pedantic and reject these
			if ctx.pedantic {
				return nil, fmt.Errorf(`unknown JWT format (pedantic)`)
			}

			if i == 0 && !ctx.skipVerification {
				// We were NOT enveloped in other formats. As above, only
				// the verified payload may become the token.
				v, _, err := verifyJWS(ctx, payload)
				if err != nil {
					return nil, err
				}
				payload = v
				continue
			}
			break OUTER
```

解析器使用固定的两层层级上限控制嵌套解码；在 pedantic 模式下若检测到期望嵌套但输入是裸 JWT，会拒绝。校验成功后会用验签得到的载荷替换待解析内容，然后按格式猜测结果处理嵌套 JWT 或未知格式。格式猜测本身只是路由，真正安全性仍依赖已完成的验签和后续严格反序列化。

## 07. 嵌套载荷展开、JSON 反序列化与校验入口

原文件 `jwt/jwt.go` L481-560：
```go
		case jwx.JWS:
			// Food for thought: This is going to break if you have multiple layers of
			// JWS enveloping using different keys. It is highly unlikely use case,
			// but it might happen.

			// skipVerification should only be set to true by us. It's used
			// when we just want to parse the JWT out of a payload
			if !ctx.skipVerification {
				// nested return value means:
				// false (next envelope _may_ need to be processed)
				// true (next envelope MUST be processed)
				v, state, err := verifyJWS(ctx, payload)
				if err != nil {
					return nil, err
				}

				if state != _JwsVerifySkipped {
					payload = v

					// We only check for cty (to detect nested JWTs) if the pedantic flag is enabled
					if !ctx.pedantic {
						continue
					}

					if state == _JwsVerifyExpectNested {
						expectNested = true
						continue OUTER
					}

					// if we're not nested, we found our target. bail out of this loop
					break OUTER
				}
			}

			// No verification. Parse the LOOP-LOCAL `payload` (not the
			// original `data`); for a 2-layer nested JWS, iter 2 must
			// see the inner JWS bytes that iter 1 produced, not re-
			// parse the outer envelope.
			m, err := jws.Parse(payload, jws.WithCompact())
			if err != nil {
				return nil, fmt.Errorf(`invalid jws message: %w`, err)
			}
			payload = m.Payload()
		default:
			return nil, fmt.Errorf(`unsupported format (layer: #%d)`, i+1)
		}
		expectNested = false
	}

	if ctx.token == nil {
		ctx.token = New()
	}

	if ctx.localReg != nil || ctx.strictStringClaims != nil {
		dcToken, ok := ctx.token.(TokenWithDecodeCtx)
		if !ok {
			return nil, fmt.Errorf(`typed claim or strict string claims was requested, but the token (%T) does not support DecodeCtx`, ctx.token)
		}

		var strict bool
		if ctx.strictStringClaims != nil {
			strict = *ctx.strictStringClaims
		}

		dc := json.NewDecodeCtxStrictStrings(ctx.localReg, strict)
		dcToken.SetDecodeCtx(dc)
		defer func() { dcToken.SetDecodeCtx(nil) }()
	}

	if err := json.Unmarshal(payload, ctx.token); err != nil {
		return nil, fmt.Errorf(`failed to parse token: %w`, err)
	}

	if ctx.validate {
		if err := Validate(ctx.token, ctx.validateOpts...); err != nil {
			return nil, err
		}
	}
	return ctx.token, nil
}
```

后半段在无验签路径下也会调用 jws.Parse 处理待解析载荷，因此它并不能提供签名真实性；有验签路径时载荷已由 verifyJWS 获得。随后把载荷反序列化为 Token，并在请求校验时调用 Validate。这里显示 Parse 的选项组合会把解析、验签、声明校验拆成三条可分别关掉的阶段，调用方必须明确自己关的是哪一条。

## 08. Sign 的快速路径资格与 kid 安全门禁

原文件 `jwt/jwt.go` L587-618：
```go
func Sign(t Token, options ...SignOption) ([]byte, error) {
	// fast path; can only happen if there is exactly one option
	if len(options) == 1 && (options[0].Ident() == identKey{}) {
		// The option must be a withKey option.
		wk := option.MustGet[*withKey](options[0])
		alg, ok := wk.alg.(jwa.SignatureAlgorithm)
		if !ok {
			return nil, fmt.Errorf(`jwt.Sign: invalid algorithm type %T. jwa.SignatureAlgorithm is required`, wk.alg)
		}

		// Check if option contains anything other than alg/key
		if len(wk.options) == 0 {
			// If the key carries a kid that would require JSON escaping,
			// skip the fast path (which concatenates kid raw into the
			// protected header) and fall through to jws.Sign.
			fastSafe := true
			if jwkKey, ok := wk.key.(jwk.Key); ok {
				if v, ok := jwkKey.KeyID(); ok && !fastPathKidSafe(v) {
					fastSafe = false
				}
			}
			if fastSafe {
				// yay, we have something we can put in the FAST PATH!
				return signFast(t, alg, wk.key)
			}
		}
		// fallthrough
	}

	var soptions []jws.SignOption
	if l := len(options); l > 0 {
		// we need to from SignOption to Option because ... reasons
```

jwt.Sign 仅在恰好传入一个 WithKey 且无额外子选项时考虑快速路径，算法必须是签名算法且密钥的 kid 若包含需要 JSON 转义的字符就放弃快速路径，回落到 jws 序列化器。这个门禁是因为快速路径直接拼接受保护头 JSON，若直接写入未转义 kid 会产生头部注入或语义分歧，说明性能捷径必须服从编码正确性。

## 09. Validate 的默认校验器与选项处理

原文件 `jwt/validate.go` L69-150：
```go
func Validate(t Token, options ...ValidateOption) error {
	if t == nil {
		return validateErrorf(`jwt.Validate: token is nil`)
	}

	// Fast path: no options means default validation (iat, exp, nbf)
	// with no skew, default truncation, and time.Now as clock.
	// This avoids context allocation, validator struct creation, and option iteration.
	if len(options) == 0 {
		return validateDefault(t)
	}

	ctx := context.Background()
	trunc := getDefaultTruncation()

	var defaultClock Clock = ClockFunc(time.Now)
	clock := defaultClock
	var skew time.Duration
	var baseValidators = []Validator{
		IsIssuedAtValid(),
		IsExpirationValid(),
		IsNbfValid(),
	}
	var extraValidators []Validator
	var resetValidators bool
	var collectErrors bool
	var ctxOpt context.Context
	for _, o := range options {
		switch o.Ident() {
		case identClock{}:
			// A nil Clock falls back to the default clock (the system
			// clock, time.Now). WithClock(nil) stores an untyped nil, so
			// option.Get reports ok=false; a typed-nil interface wrapping a
			// nil pointer reports ok=true but isNilValue catches it. In both
			// cases reset to the default so a later WithClock(nil) undoes an
			// earlier custom clock, matching the documented behavior and
			// avoiding a panic in clock.Now().
			c, ok := option.Get[Clock](o)
			if !ok || isNilValue(c) {
				clock = defaultClock
			} else {
				clock = c
			}
		case identAcceptableSkew{}:
			skew = option.MustGet[time.Duration](o)
			if skew < 0 {
				return fmt.Errorf(`jwt.Validate: WithAcceptableSkew() must not be negative`)
			}
		case identTruncation{}:
			trunc = option.MustGet[time.Duration](o)
		case identContext{}:
			ctxOpt = option.MustGet[context.Context](o) //nolint:fatcontext // not nesting; selecting from options
		case identResetValidators{}:
			resetValidators = option.MustGet[bool](o)
		case identCollectErrors{}:
			collectErrors = option.MustGet[bool](o)
		case identValidator{}:
			// A nil Validator (including a typed-nil interface wrapping a
			// nil pointer) would panic when its Validate method is called,
			// so reject it up front with a clear error.
			v, ok := option.Get[Validator](o)
			if !ok || isNilValue(v) {
				return validateErrorf(`jwt.WithValidator: nil Validator`)
			}
			switch v := v.(type) {
			case *isInTimeRange:
				if v.c1 != "" {
					if err := isSupportedTimeClaim(v.c1); err != nil {
						return err
					}
					extraValidators = append(extraValidators, IsRequired(v.c1))
				}
				if v.c2 != "" {
					if err := isSupportedTimeClaim(v.c2); err != nil {
						return err
					}
					extraValidators = append(extraValidators, IsRequired(v.c2))
				}
			}
			extraValidators = append(extraValidators, v)
		}
	}
```

Validate 在无选项时走内联默认路径；有选项时默认校验器集合固定为 iat、exp、nbf 三项，顺序与快速路径一致。时钟选项传入 nil 或包装 nil 的接口值时回退系统时钟，负 skew 直接报错，nil Validator 被拒绝。对时间范围验证器会自动追加其涉及时间声明的必填检查，避免缺失声明被当作极大负差而误通过。

## 10. 时间快照、重置校验器与错误收集

原文件 `jwt/validate.go` L152-195：
```go
	if ctxOpt != nil {
		ctx = ctxOpt
	}

	ctx = SetValidationCtxSkew(ctx, skew)
	ctx = SetValidationCtxClock(ctx, clock)
	ctx = SetValidationCtxTruncation(ctx, trunc)
	// Snapshot "now" once so all default validators observe the same
	// instant — matches the fast path in validateDefault and avoids
	// second-boundary inconsistency when a custom Clock is stepped
	// between validator calls.
	ctx = setValidationCtxNow(ctx, clock.Now().Truncate(trunc))

	var validators []Validator
	if !resetValidators {
		validators = append(baseValidators, extraValidators...)
	} else {
		if len(extraValidators) == 0 {
			return validateErrorf(`no validators specified: jwt.WithResetValidators(true) and no jwt.WithValidator() specified`)
		}
		validators = extraValidators
	}

	if collectErrors {
		var errs []error
		for _, v := range validators {
			if err := v.Validate(ctx, t); err != nil {
				errs = append(errs, err)
			}
		}
		if len(errs) > 0 {
			return validateErrorJoin(errs...)
		}
		return nil
	}

	for _, v := range validators {
		if err := v.Validate(ctx, t); err != nil {
			return validateErrorf(`validation failed: %w`, err)
		}
	}

	return nil
}
```

Validate 把 skew、clock、截断值写入上下文，并只取一次当前时间作为各默认校验器共享的快照，避免跨秒边界导致不一致。重置默认校验器时若没有任何自定义校验器会报错，防止误把校验集合清空后返回成功；收集错误模式把所有校验器的错误聚合返回，默认模式在第一个失败处立即停止。

## 11. 无选项默认路径的 iat、exp、nbf 顺序

原文件 `jwt/validate.go` L204-230：
```go
func validateDefault(t Token) error {
	trunc := getDefaultTruncation()
	now := time.Now().Truncate(trunc)

	// iat: issued-at must not be in the future
	if tv, ok := t.IssuedAt(); ok {
		if now.Before(tv.Truncate(trunc)) {
			return validateErrorf(`validation failed: %w`, newInvalidIssuedAtError(tv.Truncate(trunc), now, 0))
		}
	}

	// exp: expiration must be after now
	if tv, ok := t.Expiration(); ok {
		if !now.Before(tv.Truncate(trunc)) {
			return validateErrorf(`validation failed: %w`, newTokenExpiredError(tv.Truncate(trunc), now, 0))
		}
	}

	// nbf: not-before must not be in the future
	if tv, ok := t.NotBefore(); ok {
		if now.Before(tv.Truncate(trunc)) {
			return validateErrorf(`validation failed: %w`, newTokenNotYetValidError(tv.Truncate(trunc), now, 0))
		}
	}

	return nil
}
```

快速默认路径先截断当前时间，再按 iat、exp、nbf 固定顺序检查，且必须与慢路径产生相同的具体错误类型。iat 在未来、exp 等于或早于当前、nbf 在未来都会失败；注意 exp 的比较是当前时间不早于过期时刻即失败，也就是刚好等于过期时间已经被视为过期，而不是仍有效。

## 12. MaxDelta 与 MinDelta 的边界与缺失声明

原文件 `jwt/validate.go` L259-295：
```go
func (iitr *isInTimeRange) Validate(ctx context.Context, t Token) error {
	clock := ValidationCtxClock(ctx) // MUST be populated
	skew := ValidationCtxSkew(ctx)   // MUST be populated
	t1 := timeClaim(t, clock, iitr.c1)
	t2 := timeClaim(t, clock, iitr.c2)
	// Defensive: reject zero-value claims before computing delta. The
	// auto-IsRequired piggyback in WithValidator type-switches on the
	// concrete *isInTimeRange — wrapping this validator (e.g., in
	// ValidatorFunc) skips that piggyback, and a missing time claim
	// would silently produce a hugely-negative delta that trivially
	// satisfies the upper-bound check. Reject the missing claim
	// regardless of how the validator was wrapped.
	if t1.IsZero() {
		return missingRequiredClaimErrorf(iitr.c1)
	}
	if t2.IsZero() {
		return missingRequiredClaimErrorf(iitr.c2)
	}
	delta := t1.Sub(t2)

	var msg string
	if iitr.less {
		// t1 - t2 <= iitr.dur + skew
		if delta <= iitr.dur+skew {
			return nil
		}
		msg = fmt.Sprintf(`delta between %s and %s exceeds %s (skew %s)`, iitr.c1, iitr.c2, iitr.dur, skew)
	} else {
		// t1 - t2 >= iitr.dur - skew
		if delta >= iitr.dur-skew {
			return nil
		}
		msg = fmt.Sprintf(`delta between %s and %s is less than %s (skew %s)`, iitr.c1, iitr.c2, iitr.dur, skew)
	}

	return newTimeDeltaError(msg, iitr.c1, iitr.c2, t1, t2, delta, iitr.dur, skew)
}
```

时间范围验证器先检查两个声明是否为零值并返回缺失声明错误，注释特别说明这是为了在验证器被包装后仍能阻止缺失时间声明产生巨大负差而绕过上界。随后计算 t1 减 t2：最大差值要求差值小于等于 dur 加 skew，最小差值要求差值大于等于 dur 减 skew；边界包含等号且 skew 会放宽约束。

## 13. exp、iat、nbf 的偏斜与截断语义

原文件 `jwt/validate.go` L387-468：
```go
func isExpirationValid(ctx context.Context, t Token) error {
	tv, ok := t.Expiration()
	if !ok {
		return nil
	}

	clock := ValidationCtxClock(ctx)      // MUST be populated
	skew := ValidationCtxSkew(ctx)        // MUST be populated
	trunc := ValidationCtxTruncation(ctx) // MUST be populated

	now := validationCtxNow(ctx, clock, trunc)
	ttv := tv.Truncate(trunc)

	// expiration date must be after NOW
	if !now.Before(ttv.Add(skew)) {
		return newTokenExpiredError(ttv, now, skew)
	}
	return nil
}

// IsIssuedAtValid is one of the default validators that will be executed.
// It does not need to be specified by users, but it exists as an
// exported field so that you can check what it does.
//
// The supplied context.Context object must have the "clock" and "skew"
// populated with appropriate values using SetValidationCtxClock() and
// SetValidationCtxSkew()
func IsIssuedAtValid() Validator {
	return ValidatorFunc(isIssuedAtValid)
}

func isIssuedAtValid(ctx context.Context, t Token) error {
	tv, ok := t.IssuedAt()
	if !ok {
		return nil
	}

	clock := ValidationCtxClock(ctx)      // MUST be populated
	skew := ValidationCtxSkew(ctx)        // MUST be populated
	trunc := ValidationCtxTruncation(ctx) // MUST be populated

	now := validationCtxNow(ctx, clock, trunc)
	ttv := tv.Truncate(trunc)

	if now.Before(ttv.Add(-1 * skew)) {
		return newInvalidIssuedAtError(ttv, now, skew)
	}
	return nil
}

// IsNbfValid is one of the default validators that will be executed.
// It does not need to be specified by users, but it exists as an
// exported field so that you can check what it does.
//
// The supplied context.Context object must have the "clock" and "skew"
// populated with appropriate values using SetValidationCtxClock() and
// SetValidationCtxSkew()
func IsNbfValid() Validator {
	return ValidatorFunc(isNbfValid)
}

func isNbfValid(ctx context.Context, t Token) error {
	tv, ok := t.NotBefore()
	if !ok {
		return nil
	}

	clock := ValidationCtxClock(ctx)      // MUST be populated
	skew := ValidationCtxSkew(ctx)        // MUST be populated
	trunc := ValidationCtxTruncation(ctx) // MUST be populated

	// Truncation always happens even for trunc = 0 because
	// we also use this to strip monotonic clocks
	now := validationCtxNow(ctx, clock, trunc)
	ttv := tv.Truncate(trunc)

	// "now" cannot be before t - skew, so we check for now > t - skew
	if now.Before(ttv.Add(-1 * skew)) {
		return newTokenNotYetValidError(ttv, now, skew)
	}
	return nil
}
```

过期检查在 now 不早于 exp 加 skew 时失败；iat 与 nbf 检查在 now 早于声明时间减 skew 时失败。三个校验器都先按配置截断声明时间，当前时间来自上下文快照，注释说明即使截断值为零也要调用 Truncate 以剥离单调时钟读数。这使时钟偏斜、截断精度与边界等号共同决定最终接受或拒绝。

## 14. WithKeySet 的 kid 与密钥算法约束

原文件 `jwt/options.go` L156-187：
```go
type withKeySet struct {
	set     jwk.Set
	options []any
}

// WithKeySet forces the Parse method to verify the JWT message
// using one of the keys in the given key set.
//
// Key IDs (`kid`) in the JWS message and the JWK in the given `jwk.Set`
// must match in order for the key to be a candidate to be used for
// verification.
//
// This is for security reasons. If you must disable it, you can do so by
// specifying `jws.WithRequireKid(false)` in the suboptions. But we don't
// recommend it unless you know exactly what the security implications are
//
// When using this option, keys MUST have a proper 'alg' field
// set. This is because we need to know the exact algorithm that
// you (the user) wants to use to verify the token. We do NOT
// trust the token's headers, because they can easily be tampered with.
//
// However, there _is_ a workaround if you do understand the risks
// of allowing a library to automatically choose a signature verification strategy,
// and you do not mind the verification process having to possibly
// attempt using multiple times before succeeding to verify. See
// `jws.InferAlgorithmFromKey` option
func WithKeySet(set jwk.Set, options ...any) ParseOption {
	return &parseOption{option.New(identKeySet{}, &withKeySet{
		set:     set,
		options: options,
	})}
}
```

WithKeySet 文档表明默认要求令牌头携带 kid 且能匹配集合中的键，密钥自身应声明 alg；验证方不应根据令牌头声称的 alg 去挑选未固定算法的密钥，否则会给算法混淆留下空间。确有缺失 kid 的旧令牌时才显式放宽 kid 要求；集合中同 kid 多键或密钥缺少算法时的行为仍由 jws 密钥提供器决定。

## 15. WithVerifyAuto 的 jku 信任边界

原文件 `jwt/options.go` L293-326：
```go
// WithVerifyAuto specifies that the JWS verification should be attempted
// by using the data available in the JWS message. Currently the only
// verification method available is to use the keys at the JWKS URL
// specified in the `jku` field, via the provided jwk.Fetcher.
//
// # Security
//
// The `jku` header comes from the JWT's JWS envelope, which is
// untrusted input at the moment you are about to verify it. The
// expected pattern is to pass a jwkfetch.Client with a restrictive
// Whitelist:
//
//	import "github.com/jwx-go/jwkfetch/v4"
//
//	client := jwkfetch.NewClient(
//	    jwkfetch.WithWhitelist(
//	        jwkfetch.NewMapWhitelist().Add("https://issuer.example/jwks.json"),
//	    ),
//	)
//	jwt.Parse(signed, jwt.WithVerifyAuto(client))
//
// jwkfetch.Client enforces the whitelist on the initial URL AND
// every redirect hop, so a hostile JWKS host cannot bypass the
// allowlist via 302. jwx itself has no way to enforce this from its
// side — if you pass a fetcher with no whitelist, a hostile peer
// can point the library at any URL the fetcher can reach (SSRF) and
// have their own keys accepted as "the issuer's keys".
//
// See jws.WithVerifyAuto for the full contract, including the
// behavior of a nil fetcher (it errors at use time rather than
// silently falling back to any default).
func WithVerifyAuto(f jwk.Fetcher) ParseOption {
	return &parseOption{option.New(identVerifyAuto{}, jws.WithVerifyAuto(f))}
}
```

WithVerifyAuto 文档直接指出 jku 来自不受信任的 JWS 头，自动取键因此把 URL 选择权交给攻击者，可能形成服务端请求伪造，也会把攻击者返回的密钥当成签发方密钥。核心库不提供隐式拒绝包装，调用方必须传入带严格白名单的 Fetcher；传入 nil Fetcher 会在实际触发 jku 验证时出错，而不是使用某种默认取键器。

## 16. 严格 base64、严格字符串声明与默认开关

原文件 `jwt/options_gen.go` L479-541：
```go
// WithStrictBase64Encoding controls whether base64 decoding during
// JWT parsing uses strict base64url encoding (RFC 4648 §5, no padding)
// or auto-detects the encoding variant.
//
// By default this is true: the parser uses base64.RawURLEncoding directly,
// which is faster and matches RFC 7515. Set to false to enable auto-detection
// for compatibility with non-conformant providers that may use padded or
// standard base64 encoding.
//
// Caveat: strict decoding is applied on the fast path only. Messages
// whose protected header carries a "crit" list bypass the fast path
// (`jws.VerifyCompactFast` refuses them, see its godoc) and are
// re-verified through `jws.Verify`, which uses the lenient
// auto-detecting base64 decoder. As a result, "strict by default"
// applies only when the message has no "crit" header.
func WithStrictBase64Encoding(v bool) ParseOption {
	return &parseOption{option.New(identStrictBase64Encoding{}, v)}
}

// WithStrictStringClaims controls whether JSON null values for string
// claims (such as "iss", "sub", "jti") cause a parse error. By default,
// null is silently accepted as an empty string (matching Go's standard
// JSON decoding behavior). When set to true, null values are rejected
// per the RFC type definitions (e.g. StringOrURI).
//
// This option only affects JWT claims. JWK, JWE, and JWS fields are
// not subject to this check and will always accept null as an empty string.
func WithStrictStringClaims(v bool) ParseOption {
	return &parseOption{option.New(identStrictStringClaims{}, v)}
}

// WithToken specifies the token instance in which the resulting JWT is stored
// when parsing JWT tokens. The supplied token is fully reset (all claims,
// including private claims, are cleared) before the parsed token is stored into it.
func WithToken(v Token) ParseOption {
	return &parseOption{option.New(identToken{}, v)}
}

// WithTruncation specifies the amount that should be used when
// truncating time values used during time-based validation routines,
// and by default this is disabled.
//
// In v2 of this library, time values were truncated down to second accuracy, i.e.
// 1.0000001 seconds is truncated to 1 second. To restore this behavior, set
// this value to `time.Second`
//
// Since v3, this option can be passed to `jwt.Settings()` to set the truncation
// value globally, as well as per invocation of `jwt.Validate()`
func WithTruncation(v time.Duration) GlobalValidateOption {
	return &globalValidateOption{option.New(identTruncation{}, v)}
}

// WithValidate is passed to `Parse()` method to denote that the
// validation of the JWT token should be performed (or not) after
// a successful parsing of the incoming payload.
//
// This option is enabled by default.
//
// If you would like disable validation,
// you must use `jwt.WithValidate(false)` or use `jwt.ParseInsecure()`
func WithValidate(v bool) ParseOption {
	return &parseOption{option.New(identValidate{}, v)}
}
```

生成选项文档显示严格 base64 编码默认开启，且严格检查只在快速路径生效，带 crit 的消息会退回使用宽容解码器的完整路径。字符串声明的严格类型检查默认关闭，null 默认被静默接受为空串，只有显式开启严格模式后才按规范拒绝 null。校验与验签开关默认都为真，因此解析器默认拒绝未验签的令牌，除非调用方显式关闭。这些默认值与适用范围共同构成 Parse 的安全基线。

## 17. signFast 的安全字符检测与手工头部

原文件 `jwt/fastpath.go` L16-87：
```go
// fastPathKidSafe reports whether kid can be concatenated into a
// hand-built JSON header literal without escaping. Callers that
// receive false fall through to jws.Sign where encoding/json handles
// the escaping.
func fastPathKidSafe(kid string) bool {
	return tokens.IsJSONSafeASCII(kid)
}

// signFast reinvents the wheel a bit to avoid the overhead of
// going through the entire jws.Sign() machinery.
func signFast(t Token, alg jwa.SignatureAlgorithm, key any) ([]byte, error) {
	algstr := alg.String()
	// Unlike kid, an unsafe alg name cannot silently fall back to
	// jws.Sign: a caller that registered an algorithm with a name
	// containing JSON-special bytes is misconfigured, and slow-path
	// encoding would still produce output under that rogue alg.
	if !tokens.IsJSONSafeASCII(algstr) {
		return nil, fmt.Errorf(`jwt.signFast: algorithm name %q contains characters that would require JSON escaping`, algstr)
	}

	var kid string
	if jwkKey, ok := key.(jwk.Key); ok {
		if v, ok := jwkKey.KeyID(); ok && v != "" {
			kid = v
		}
	}

	// Setup headers
	// {"alg":"","typ":"JWT"}
	// 1234567890123456789012
	want := len(algstr) + 22
	// also, if kid != "", we need to add "kid":"$kid"
	if kid != "" {
		// "kid":""
		// 12345689
		want += len(kid) + 9
	}
	hdr := pool.ByteSlice().GetCapacity(want)
	hdr = append(hdr, '{', '"', 'a', 'l', 'g', '"', ':', '"')
	hdr = append(hdr, algstr...)
	hdr = append(hdr, '"')
	if kid != "" {
		hdr = append(hdr, ',', '"', 'k', 'i', 'd', '"', ':', '"')
		hdr = append(hdr, kid...)
		hdr = append(hdr, '"')
	}
	hdr = append(hdr, ',', '"', 't', 'y', 'p', '"', ':', '"', 'J', 'W', 'T', '"', '}')
	defer pool.ByteSlice().Put(hdr)

	// setup the buffer to sign with
	payload, err := json.Marshal(t)
	if err != nil {
		return nil, fmt.Errorf(`jwt.signFast: failed to marshal token payload: %w`, err)
	}

	encoder := base64.DefaultEncoder()
	combined := jwsbb.SignBuffer(nil, hdr, payload, encoder, true)
	signer, err := jws.SignerFor(alg)
	if err != nil {
		return nil, fmt.Errorf(`jwt.signFast: failed to get signer for %s: %w`, alg, err)
	}

	signature, err := signer.Sign(key, combined)
	if err != nil {
		return nil, fmt.Errorf(`jwt.signFast: failed to sign payload with %s: %w`, alg, err)
	}

	// Reuse the combined buffer (base64(hdr).base64(payload)) and append .base64(sig)
	// instead of re-encoding hdr and payload from scratch via JoinCompact
	serialized := jwsbb.AppendSignature(combined, signature, encoder)
	return serialized, nil
}
```

快速签发只允许 JSON 安全 ASCII 的 kid，算法名本身若含非安全字符则直接报错。它手工拼接只包含 alg、kid、typ 的受保护头 JSON，序列化令牌载荷后调用底层签名并追加签名段。由于头部只有固定字段，快速路径避免了通用头部序列化开销，但也意味着任何额外头部需求都必须离开该路径。

## 18. tryFastPath 的资格判定

原文件 `jwt/parse_fast.go` L21-77：
```go
// tryFastPath checks whether the fast path can be used.
// The fast path requires:
//  1. Exactly one WithKey(SignatureAlgorithm, key) with no suboptions,
//     optionally accompanied by WithValidate
//  2. The data is not JSON (first byte != '{')
//  3. The data has exactly two '.' separators (compact JWS format)
func tryFastPath(ctx *fastParseCtx, data []byte, options []ParseOption) bool {
	if len(options) < 1 || len(options) > 2 {
		return false
	}

	// Multiple keys need the full verification path, which tries each key.
	keyIdx := -1
	var skipValidate bool
	for i, opt := range options {
		switch opt.Ident() {
		case identKey{}:
			if keyIdx >= 0 {
				return false
			}
			keyIdx = i
		case identValidate{}:
			if !option.MustGet[bool](opt) {
				skipValidate = true
			}
		default:
			return false
		}
	}

	if keyIdx < 0 {
		return false
	}

	wk := option.MustGet[*withKey](options[keyIdx])
	alg, ok := wk.alg.(jwa.SignatureAlgorithm)
	if !ok || len(wk.options) > 0 {
		return false
	}

	if len(data) == 0 || data[0] == '{' {
		return false
	}

	if bytes.Count(data, []byte{'.'}) != 2 {
		return false
	}

	ctx.alg = alg
	ctx.key = wk.key
	ctx.skipValidate = skipValidate
	return true
}

// parseCompactFast is the fast path for parsing JWS compact JWTs.
// It bypasses format detection, option conversion, and the nested decode loop.
// Validation is performed unless ctx.skipValidate is true.
```

快速解析仅允许一个或两个选项：一个静态 WithKey 且无子选项，另可带一个关闭校验的 WithValidate；出现多个密钥、密钥提供器或任何其它选项都会回落完整路径。输入必须非空、首字节不是左花括号且恰好含两个句点。多密钥需要逐个尝试，因此不在快速路径范围内。

## 19. parseCompactFast 的回退与错误诊断

原文件 `jwt/parse_fast.go` L78-145：
```go
func parseCompactFast(data []byte, ctx *fastParseCtx) (Token, error) {
	payload, err := jws.VerifyCompactFast(ctx.key, data, ctx.alg)
	if err != nil {
		// VerifyCompactFast refuses any header outside its minimal shape
		// (crit and b64 are specific cases of this umbrella). jwt.Parse must
		// not be laxer than jws.Verify, so fall through to the full
		// jws.Verify path: it enforces validateCritical with the
		// default-strict (empty) WithCritExtension allowlist, plus json/v2's
		// strict header decoding (e.g. duplicate-name rejection, issue
		// #2234) that the fast path's minimal-shape gate defers to it.
		if errors.Is(err, jws.ErrNonMinimalHeader()) {
			return parseCompactSlowFallback(data, ctx)
		}
		// The fast path uses strict base64url (RFC 7515). On a
		// strict-decode failure, surface a diagnosis first ("input
		// is not strict RFC 7515 base64url") and only then mention
		// the conditional remedy — the failure shape can't
		// distinguish a known-non-conforming issuer from genuinely
		// malformed / tampered input, so the caller has to make
		// that call deliberately.
		var corrupt base64.CorruptInputError
		if errors.As(err, &corrupt) {
			return nil, parseErrorf(`jwt.Parse`,
				`base64url decode failed under strict RFC 7515 rule; if the issuer is known to emit padded or standard-base64 alphabet, retry with jwt.WithStrictBase64Encoding(false), otherwise treat the input as malformed: %w`, err)
		}
		return nil, parseErrorf(`jwt.Parse`, `%w`, err)
	}

	token := New()
	if err := json.Unmarshal(payload, token); err != nil {
		return nil, fmt.Errorf(`failed to parse token: %w`, err)
	}

	if !ctx.skipValidate {
		if err := Validate(token); err != nil {
			return nil, err
		}
	}

	return token, nil
}

// parseCompactSlowFallback routes a fast-path-eligible input through
// jws.Verify so the full RFC 7515 rule set applies: the §4.1.11 "crit"
// handling, and json/v2's strict header decoding (duplicate-name rejection
// etc.) that the fast path's minimal-shape gate defers here. Reached only
// when the protected header actually contains "crit", is non-minimal, or
// fails to split, so the extra cost is limited to adversarial / unusual
// inputs.
func parseCompactSlowFallback(data []byte, ctx *fastParseCtx) (Token, error) {
	payload, err := jws.Verify(data, jws.WithCompact(), jws.WithKey(ctx.alg, ctx.key))
	if err != nil {
		return nil, parseErrorf(`jwt.Parse`, `%w`, err)
	}

	token := New()
	if err := json.Unmarshal(payload, token); err != nil {
		return nil, fmt.Errorf(`failed to parse token: %w`, err)
	}

	if !ctx.skipValidate {
		if err := Validate(token); err != nil {
			return nil, err
		}
	}

	return token, nil
}
```

紧凑快速路径调用 jws.VerifyCompactFast，任何非最小头拒绝都会回退到完整的 jws.Verify，以执行默认严格关键头白名单与重复名称拒绝；严格 base64 失败则构造带有放宽提示的诊断错误。验签成功后反序列化载荷并按开关校验声明。慢回退与快速路径最终都使用相同的 Validate，确保安全语义不因路径不同而放宽。

## 20. 序列化步骤设置 typ、cty 与禁止 b64=false

原文件 `jwt/serialize.go` L108-171：
```go
func setTypeOrCty(ctx SerializeCtx, hdrs genericHeader) error {
	// cty and typ are common between JWE/JWS, so we don't use
	// the constants in jws/jwe package here
	const typKey = `typ`
	const ctyKey = `cty`

	if ctx.Step() == 1 {
		// We are executed immediately after json marshaling
		if !hdrs.Has(typKey) {
			if err := hdrs.Set(typKey, `JWT`); err != nil {
				return fmt.Errorf(`failed to set %s key to "JWT": %w`, typKey, err)
			}
		}
	} else {
		if ctx.Nested() {
			// If this is part of a nested sequence, we should set cty = 'JWT'
			// https://datatracker.ietf.org/doc/html/rfc7519#section-5.2
			if err := hdrs.Set(ctyKey, `JWT`); err != nil {
				return fmt.Errorf(`failed to set %s key to "JWT": %w`, ctyKey, err)
			}
		}
	}
	return nil
}

type jwsSerializer struct {
	options []jws.SignOption
}

func (s *jwsSerializer) Serialize(ctx SerializeCtx, v any) (any, error) {
	payload, ok := v.([]byte)
	if !ok {
		return nil, fmt.Errorf(`expected []byte as input`)
	}

	// s.options and the Headers inside them are shared with other calls and
	// with the caller. Header values added here go into per-call copies.
	options := slices.Clone(s.options)
	for i, opt := range options {
		pc, ok := option.Get[interface {
			CloneProtected() (jws.SignOption, jws.Headers, error)
		}](opt)
		if !ok {
			continue
		}
		cloned, hdrs, err := pc.CloneProtected()
		if err != nil {
			return nil, fmt.Errorf(`failed to copy sign option: %w`, err)
		}
		options[i] = cloned
		if err := setTypeOrCty(ctx, hdrs); err != nil {
			return nil, err // this is already wrapped
		}

		// JWTs MUST NOT use b64 = false
		// https://datatracker.ietf.org/doc/html/rfc7797#section-7
		if v, ok := hdrs.Field("b64"); ok {
			if b64, ok := v.(bool); ok && !b64 {
				return nil, fmt.Errorf(`b64 cannot be false for JWTs`)
			}
		}
	}
	return jws.Sign(payload, options...)
}
```

第一步序列化会在头部缺少 typ 时设置为 JWT；若是多步嵌套序列化则设置 cty 为 JWT。jwsSerializer 克隆每个签名选项的受保护头后再修改，避免污染调用方候选头；并明确拒绝受保护头里的 b64 为 false，因为 RFC 7797 不允许 JWT 使用未编码载荷。该检查发生在真正签名之前。

## 21. Serializer 的步骤管线与嵌套判断

原文件 `jwt/serialize.go` L249-274：
```go
func (s *Serializer) Serialize(t Token) ([]byte, error) {
	steps := make([]SerializeStep, len(s.steps)+1)
	steps[0] = jsonSerializer{}
	for i, step := range s.steps {
		steps[i+1] = step
	}

	var ctx serializeCtx
	ctx.nested = len(s.steps) > 1
	var payload any = t
	for i, step := range steps {
		ctx.step = i
		v, err := step.Serialize(&ctx, payload)
		if err != nil {
			return nil, fmt.Errorf(`failed to serialize token at step #%d: %w`, i+1, err)
		}
		payload = v
	}

	res, ok := payload.([]byte)
	if !ok {
		return nil, fmt.Errorf(`invalid serialization produced`)
	}

	return res, nil
}
```

Serializer 在调用方步骤前追加 JSON 序列化作为第零步，并把步骤数大于一的上下文标记为嵌套；随后依次把上一步输出作为下一步输入，最终要求结果必须是字节切片。这个管线可组合签名与加密等步骤，因此头部 typ 与 cty 的写入取决于步骤位置，任意步骤出错都会带步骤序号返回。

## 22. ParseRequest 的来源优先级与 Authorization 默认值

原文件 `jwt/http.go` L78-137：
```go
// ParseRequest searches a http.Request object for a JWT token.
//
// Specifying WithHeaderKey() will tell it to search under a specific
// header key. Specifying WithFormKey() will tell it to search under
// a specific form field.
//
// If none of jwt.WithHeaderKey()/jwt.WithCookieKey()/jwt.WithFormKey() is
// used, "Authorization" header will be searched. If any of these options
// are specified, you must explicitly re-enable searching for "Authorization" header
// if you also want to search for it.
//
//	// searches for "Authorization"
//	jwt.ParseRequest(req)
//
//	// searches for "x-my-token" ONLY.
//	jwt.ParseRequest(req, jwt.WithHeaderKey("x-my-token"))
//
//	// searches for "Authorization" AND "x-my-token"
//	jwt.ParseRequest(req, jwt.WithHeaderKey("Authorization"), jwt.WithHeaderKey("x-my-token"))
//
// Cookies are searched using (http.Request).Cookie(). If you have multiple
// cookies with the same name, and you want to search for a specific one that
// (http.Request).Cookie() would not return, you will need to implement your
// own logic to extract the cookie and use jwt.ParseString().
//
// When (and only when) at least one WithFormKey() option is supplied,
// ParseRequest will call (*http.Request).ParseForm() to read form fields
// from the request body. Callers that accept untrusted requests should
// wrap req.Body with http.MaxBytesReader before calling ParseRequest so
// that an oversized body does not exhaust memory during form parsing.
// Without WithFormKey() the request body is left untouched.
func ParseRequest(req *http.Request, options ...ParseOption) (Token, error) {
	var hdrkeys []string
	var formkeys []string
	var cookiekeys []string
	var parseOptions []ParseOption
	for _, opt := range options {
		switch opt.Ident() {
		case identHeaderKey{}:
			hdrkeys = append(hdrkeys, option.MustGet[string](opt))
		case identFormKey{}:
			formkeys = append(formkeys, option.MustGet[string](opt))
		case identCookieKey{}:
			cookiekeys = append(cookiekeys, option.MustGet[string](opt))
		default:
			parseOptions = append(parseOptions, opt)
		}
	}

	if len(hdrkeys) == 0 && len(formkeys) == 0 && len(cookiekeys) == 0 {
		hdrkeys = append(hdrkeys, "Authorization")
	}

	mhdrs := pool.KeyToErrorMap().Get()
	defer pool.KeyToErrorMap().Put(mhdrs)
	mfrms := pool.KeyToErrorMap().Get()
	defer pool.KeyToErrorMap().Put(mfrms)
	mcookies := pool.KeyToErrorMap().Get()
	defer pool.KeyToErrorMap().Put(mcookies)

```

文档说明只有在 Header、Form、Cookie 三类键都未指定时才默认查找 Authorization；一旦指定任意一类键，就失去默认 Authorization，需要调用方显式再添加。查找顺序是请求头、Cookie、表单，找到第一个成功解析的令牌即返回。仅存在表单键时才调用 ParseForm，避免无谓读取或耗尽请求体；不受信任请求应由调用方限制 body 大小。

## 23. ParseRequest 的顺序尝试与错误聚合前奏

原文件 `jwt/http.go` L138-189：
```go
	for _, hdrkey := range hdrkeys {
		// Check presence via a direct map lookup
		if _, ok := req.Header[http.CanonicalHeaderKey(hdrkey)]; !ok {
			// if non-existent, not error
			continue
		}

		tok, err := ParseHeader(req.Header, hdrkey, parseOptions...)
		if err != nil {
			mhdrs[hdrkey] = err
			continue
		}
		return tok, nil
	}

	for _, name := range cookiekeys {
		tok, err := ParseCookie(req, name, parseOptions...)
		if err != nil {
			mcookies[name] = err
			continue
		}
		return tok, nil
	}

	// Only touch the request body when the caller actually asked us
	// to look at form fields. Without this guard ParseRequest would
	// call req.ParseForm() on every request — for form-encoded bodies
	// that drains the body, leaving downstream handlers with an empty
	// io.Reader; for other Content-Types it is still wasted work on
	// the URL query. We DO NOT gate on ContentLength: chunked-transfer
	// requests have ContentLength == -1, and RFC 6750 §2.2 allows
	// form-borne bearer tokens including under chunked encoding.
	if len(formkeys) > 0 {
		if err := req.ParseForm(); err != nil {
			return nil, fmt.Errorf(`failed to parse form: %w`, err)
		}
	}

	for _, formkey := range formkeys {
		// Check presence via a direct map lookup
		if _, ok := req.Form[formkey]; !ok {
			// if non-existent, not error
			continue
		}

		tok, err := ParseForm(req.Form, formkey, parseOptions...)
		if err != nil {
			mfrms[formkey] = err
			continue
		}
		return tok, nil
	}
```

请求头循环先按规范键确认存在再调用 ParseHeader，解析失败记录错误并继续尝试后续来源；Cookie 和表单同理。表单路径在调用 ParseForm 之后按表单键直接查表。多条候选来源都可能失败，函数会把各来源错误保留下来并进入统一错误汇总，因此最终错误可能包含多个提取位置的信息，而不是只报告第一个来源。

## 24. 负小数秒向负无穷截断

原文件 `jwt/internal/types/date.go` L73-115：
```go
// parseEpochSeconds parses a decimal number of seconds since the epoch: an
// optional '-', one or more digits, and an optional fraction. The sign applies
// to the whole number, fraction included. Fractional digits beyond
// ParsePrecision are dropped, rounding toward negative infinity the same way
// NumericDate.String() and time.Unix do.
func parseEpochSeconds(x string) (time.Time, error) {
	digits := strings.TrimPrefix(x, "-")
	negative := len(digits) < len(x)
	whole, fractional, _ := strings.Cut(digits, string(tokens.Period))
	if whole == "" || strings.TrimLeft(whole, decimalDigits) != "" || strings.TrimLeft(fractional, decimalDigits) != "" {
		return time.Time{}, fmt.Errorf(`invalid number of seconds %q`, x)
	}

	// Parse the sign together with the whole part, so that the most
	// negative int64 still fits
	sec, err := strconv.ParseInt(x[:len(x)-len(digits)+len(whole)], 10, 64)
	if err != nil {
		return time.Time{}, fmt.Errorf(`failed to parse whole value %q: %w`, whole, err)
	}

	kept := fractional
	if precision := int(ParsePrecision.Load()); len(kept) > precision {
		kept = kept[:precision]
	}
	// unit ends up as the value of the last kept digit, in nanoseconds
	unit := int64(time.Second)
	var nsec int64
	for i := range len(kept) {
		unit /= 10
		nsec += int64(kept[i]-'0') * unit
	}

	if !negative {
		return time.Unix(sec, nsec).UTC(), nil
	}
	// Dropping digits moved a negative value toward zero, so move it one
	// unit back down. "-0" parses as 0, so the sign is applied through nsec,
	// and time.Unix carries it into the seconds.
	if strings.Trim(fractional[len(kept):], "0") != "" {
		nsec += unit
	}
	return time.Unix(sec, -nsec).UTC(), nil
}
```

解析数字日期时，整数秒与小数秒被分开处理；负闰秒或负小数部分按向负无穷取整，以保持时间线单调一致。代码还区分数字字符串与严格模式，非严格模式允许回退解析 RFC3339 字符串。时间声明以这种受控的数值转换进入 Token，边界上的小数、负数与精度设置会影响过期与生效比较。

## 25. NumericDate 反序列化与严格模式门禁

原文件 `jwt/internal/types/date.go` L246-303：
```go
func (n *NumericDate) UnmarshalJSON(data []byte) error {
	// Fast path: integer timestamps are the overwhelmingly common case in JWTs.
	// Parse them directly without going through json.Unmarshal → any → float64 → fmt.Sprintf → parseNumericString.
	if len(data) > 0 && data[0] >= '0' && data[0] <= '9' {
		// Check if it's a pure integer (no decimal point, no 'e' notation)
		isInt := true
		for _, b := range data {
			if b < '0' || b > '9' {
				isInt = false
				break
			}
		}
		if isInt {
			v, err := strconv.ParseInt(string(data), 10, 64)
			if err == nil {
				t := time.Unix(v, 0).UTC()
				if err := validateNumericDateTime(t); err != nil {
					return err
				}
				n.Time = t
				return nil
			}
		}
	}

	// Other numbers without an exponent are parsed from their digits too.
	// Decoding them into a float64 would keep only about 16 significant
	// digits, which at current timestamps is about 7 fractional digits.
	if isPlainDecimal(data) {
		t, err := parseEpochSeconds(string(data))
		if err != nil {
			return fmt.Errorf(`invalid value for NumericDate: %w`, err)
		}
		if err := validateNumericDateTime(t); err != nil {
			return err
		}
		n.Time = t
		return nil
	}

	// Slow path: handles exponents, strings, etc.
	var v any
	if err := json.Unmarshal(data, &v); err != nil {
		return fmt.Errorf(`failed to unmarshal date: %w`, err)
	}
	if Pedantic.Load() == 1 {
		if _, ok := v.(float64); !ok {
			return fmt.Errorf(`invalid JSON type for NumericDate: expected a number, got %T`, v)
		}
	}

	var n2 NumericDate
	if err := n2.Accept(v); err != nil {
		return fmt.Errorf(`invalid value for NumericDate: %w`, err)
	}
	*n = n2
	return nil
}
```

UnmarshalJSON 对整数提供快路径，对普通小数和指数/字符串走慢路径；在严格模式下只接受 JSON number，字符串会被拒绝。函数还校验数值秒转换的一致性，防止大整数或格式歧义被静默截断。这样声明的日期字段在解析阶段就有明确的数值约束与错误路径，而不是在比较时才暴露异常。

## 26. 过期与签发时间错误类型的语义

原文件 `jwt/errors.go` L173-239：
```go
type TokenExpiredError struct {
	error

	// Expiration is the token's exp claim value (after truncation).
	Expiration time.Time
	// Now is the time used for comparison (after truncation).
	Now time.Time
	// Skew is the acceptable skew duration.
	Skew time.Duration
}

func (err TokenExpiredError) Is(target error) bool {
	_, ok := target.(TokenExpiredError)
	return ok
}

func (err TokenExpiredError) Unwrap() error {
	return err.error
}

func newTokenExpiredError(expiration, now time.Time, skew time.Duration) error {
	return TokenExpiredError{
		error:      errors.New(`"exp" not satisfied: token is expired`),
		Expiration: expiration,
		Now:        now,
		Skew:       skew,
	}
}

//-------------------------------------------------------------------
// InvalidIssuedAtError
//-------------------------------------------------------------------

// InvalidIssuedAtError is returned when the iat claim is not satisfied.
type InvalidIssuedAtError struct {
	error

	// IssuedAt is the token's iat claim value (after truncation).
	IssuedAt time.Time
	// Now is the time used for comparison (after truncation).
	Now time.Time
	// Skew is the acceptable skew duration.
	Skew time.Duration
}

func (err InvalidIssuedAtError) Is(target error) bool {
	_, ok := target.(InvalidIssuedAtError)
	return ok
}

func (err InvalidIssuedAtError) Unwrap() error {
	return err.error
}

func newInvalidIssuedAtError(issuedAt, now time.Time, skew time.Duration) error {
	return InvalidIssuedAtError{
		error:    errors.New(`"iat" not satisfied`),
		IssuedAt: issuedAt,
		Now:      now,
		Skew:     skew,
	}
}

//-------------------------------------------------------------------
// TokenNotYetValidError
//-------------------------------------------------------------------

```

TokenExpiredError 记录过期时间、当前时间与允许 skew，InvalidIssuedAtError 记录签发时间、当前时间与 skew；二者实现错误链与错误消息接口，使调用方可按具体类型或哨兵错误区分失败原因。它们把比较时的截断后时间与偏斜量暴露给上层，便于审计判定边界，但不携带原始令牌或密钥材料。
