# 02-JWS 签发验签与密钥选择注释

本注释覆盖 JWS 的签名入口、紧凑格式解析、签名输入构造、验签上下文、关键头校验、密钥提供器、jku 远程取键、快速路径以及底层密码学辅助。所有节选均来自固定提交的归档原文，仅做静态阅读与文本分析，未安装 Go 工具链、未编译、未执行任何签名或验签操作、未实测。每处汉字说明只归纳源码可见的控制流、默认值和失败分支。

## 01. jws.Sign 的默认格式与多签名限制

原文件 `jws/jws.go` L143-220：
```go
func Sign(payload []byte, options ...SignOption) ([]byte, error) {
	sc := signContextPool.Get()
	defer signContextPool.Put(sc)

	sc.payload = payload

	if err := sc.ProcessOptions(options); err != nil {
		return nil, makeSignError(prefixJwsSign, `failed to process options: %w`, err)
	}

	lsigner := len(sc.sigbuilders)
	if lsigner == 0 {
		return nil, makeSignError(prefixJwsSign, `no signers available. Specify an algorithm and a key using jws.WithKey()`)
	}

	// Design note: while we could have easily set format = fmtJSON when
	// lsigner > 1, I believe the decision to change serialization formats
	// must be explicitly stated by the caller. Otherwise, I'm pretty sure
	// there would be people filing issues saying "I get JSON when I expected
	// compact serialization".
	//
	// Therefore, instead of making implicit format conversions, we force the
	// user to spell it out as `jws.Sign(..., jws.WithJSON(), jws.WithKey(...), jws.WithKey(...))`
	if sc.format == fmtCompact && lsigner != 1 {
		return nil, makeSignError(prefixJwsSign, `cannot have multiple signers (keys) specified for compact serialization. Use only one jws.WithKey()`)
	}

	if sc.payloadReader != nil {
		return sc.signStreaming()
	}

	// For compact single-signature (the overwhelmingly common case),
	// bypass Message construction and Compact() entirely.
	// Build() returns the signing input buffer (base64(hdr).base64(payload))
	// so we can append the signature directly without re-encoding.
	if sc.format == fmtCompact {
		sb := sc.sigbuilders[0]
		if sc.validateKey {
			if err := validateKeyBeforeUse(sb.key); err != nil {
				return nil, makeSignError(prefixJwsSign, `failed to validate key for signature: %w`, err)
			}
		}

		br, err := sb.Build(sc, sc.payload)
		if err != nil {
			return nil, makeSignError(prefixJwsSign, `failed to build signature: %w`, err)
		}

		if sc.detached {
			// Detached: output is base64(hdr)..base64(sig) (empty payload segment).
			// The combined buffer is base64(hdr).base64(payload), so slice
			// up to and including the period to get base64(hdr). and append
			// the signature after that.
			idx := bytes.IndexByte(br.combined, '.')
			result := jwsbb.AppendSignature(br.combined[:idx+1], br.sig.signature, sc.encoder)
			return result, nil
		}

		// Non-detached: append .base64(sig) to the existing signing buffer.
		result := jwsbb.AppendSignature(br.combined, br.sig.signature, sc.encoder)
		return result, nil
	}

	// JSON serialization path - needs full Message construction
	var result Message

	if err := sc.PopulateMessage(&result); err != nil {
		return nil, makeSignError(prefixJwsSign, `failed to populate message: %w`, err)
	}
	switch sc.format {
	case fmtJSON:
		return json.Marshal(result)
	case fmtJSONPretty:
		return json.MarshalIndent(result, "", "  ")
	default:
		return nil, makeSignError(prefixJwsSign, `invalid serialization format`)
	}
}
```

Sign 从上下文应用选项，默认产生紧凑格式。只有一个签名者时，紧凑输出通过拼接头部、载荷与签名得到；存在多个签名者却要求紧凑格式时直接报错，因为紧凑序列化只能承载一个签名。分离载荷模式会清空紧凑串的载荷段，而普通模式下若签名输入需要 base64 载荷，也在这里统一决定最终输出形式。

## 02. Verify 文档中的算法与 none 语义

原文件 `jws/jws.go` L222-273：
```go
// Verify checks if the given JWS message is verifiable using `alg` and `key`.
// `key` may be a "raw" key (e.g. rsa.PublicKey) or a jwk.Key
//
// If the verification is successful, `err` is nil, and the content of the
// payload that was signed is returned. If you need more fine-grained
// control of the verification process, manually generate a
// `Verifier` in `verify` subpackage, and call `Verify` method on it.
// If you need to access signatures and JOSE headers in a JWS message,
// use `Parse` function to get `Message` object.
//
// Because the use of "none" (jwa.NoSignature) algorithm is strongly discouraged,
// this function DOES NOT consider it a success when `{"alg":"none"}` is
// encountered in the message (it would also be counterintuitive when the code says
// it _verified_ something when in fact it did no such thing). If you want to
// accept messages with "none" signature algorithm, use `jws.Parse` to get the
// raw JWS message.
//
// By default, Verify rejects a JWS whose protected header "alg" does not
// exactly equal the algorithm actually used to verify it. The verification
// algorithm is resolved from the key or provider you supply (jws.WithKey,
// jws.WithKeySet, jws.WithVerifyAuto, or a custom jws.WithKeyProvider); if the
// protected header advertises a different "alg", verification fails even when
// the signature would otherwise be cryptographically valid. The match is plain
// string equality, with no aliasing: the deprecated polymorphic "EdDSA" and the
// fully-specified "Ed25519"/"Ed448" identifiers are distinct per RFC 9864 and
// are not interchangeable. This check fires only when the protected header
// carries an "alg" — messages that place "alg" only in the unprotected header
// (or omit it) are unaffected. Pass jws.WithSkipAlgorithmMatch(true) to bypass
// the check for non-conforming producers. The compact fast path
// [VerifyCompactFast] performs an equivalent cross-check against its explicitly
// supplied algorithm.
//
// The error returned by this function is of type can be checked against
// `jws.VerifyError()` and `jws.VerificationError()`. The latter is returned
// when the verification process itself fails (e.g. invalid signature, wrong key),
// while the former is returned when any other part of the `jws.Verify()`
// function fails.
//
// When `jws.WithDetachedPayloadReader()` is used, the payload is streamed
// from the caller's `io.Reader` and is not extracted from the JWS envelope.
// In that case, the returned `[]byte` is a non-nil zero-length slice on
// success; the verified bytes are whatever the caller read from the Reader.
// Do not treat the returned slice as "the payload is empty" — callers that
// need the payload bytes must retain their own copy.
//
// Context cancellation is governed by [WithContext]. The slow-path verify
// loop checks ctx.Err() between each signature, each key provider, and
// each (alg, key) attempt; jkuProvider passes ctx to its underlying
// jwk.Fetcher; the streaming path checks ctx between payload Reads.
// staticKeyProvider and keySetProvider do not consult ctx inside
// FetchKeys themselves (their backing data is already in memory) — see
// the [WithContext] godoc for the full per-layer breakdown.
```

文档明确不得通过 Verify 接受 none 算法；受保护头中的 alg 与实际用于验证的算法必须严格字符串相等，并且 EdDSA 与 Ed25519 不互为别名。若受保护头未携带 alg 则不会触发这条算法匹配检查；调用方可用跳过选项关闭匹配。文档还说明分离载荷的 Reader 成功时返回空载荷切片，并提示上下文取消是在签名循环之间检查的。

## 03. 紧凑 JWS 解析与宽容 base64 分支

原文件 `jws/jws.go` L413-482：
```go
func parseCompact(data []byte) (m *Message, err error) {
	protected, payload, signature, err := jwsbb.SplitCompact(data)
	if err != nil {
		return nil, makeParseError(`jws.Parse`, `invalid compact serialization format: %w`, err)
	}
	return parse(protected, payload, signature)
}

func parse(protected, payload, signature []byte) (*Message, error) {
	decodedHeader, err := base64.Decode(protected)
	if err != nil {
		return nil, fmt.Errorf(`failed to decode protected headers: %w`, err)
	}

	hdr := NewHeaders()
	if err := json.Unmarshal(decodedHeader, hdr); err != nil {
		return nil, fmt.Errorf(`failed to parse JOSE headers: %w`, err)
	}

	var decodedPayload []byte
	b64 := getB64Value(hdr)
	if !b64 {
		decodedPayload = payload
	} else {
		v, err := base64.Decode(payload)
		if err != nil {
			return nil, fmt.Errorf(`failed to decode payload: %w`, err)
		}
		decodedPayload = v
	}

	// The payload decode above and the signature decode below intentionally use
	// the auto-detecting base64 decoder, which tolerates non-standard variants
	// (e.g. padded base64url, standard base64) in addition to RFC 7515's raw
	// base64url. This leniency is deliberate: jws.Verify is the interop path,
	// whereas VerifyCompactFast strictly decodes the payload and signature
	// (RFC 4648 §5 raw base64url, no padding) and its godoc directs callers whose
	// JWS uses non-standard encoding to use jws.Verify instead. The cost is that
	// serialized-JWS strings are
	// non-canonical/malleable (a signature re-encoded in a different base64
	// variant decodes to the same bytes but yields a different compact string).
	// This does NOT affect signature validity or enable forgery; it only matters
	// to systems that key replay/dedup on the raw compact-JWS string, which should
	// instead key on the verified payload/claims. This is a deliberate won't-fix:
	// do NOT switch this to strict decoding; callers needing strict raw base64url
	// decoding of the payload and signature should use VerifyCompactFast.
	decodedSignature, err := base64.Decode(signature)
	if err != nil {
		return nil, fmt.Errorf(`failed to decode signature: %w`, err)
	}
	if len(decodedSignature) == 0 {
		alg, ok := hdr.Algorithm()
		if !ok || alg != jwa.NoSignature() {
			return nil, fmt.Errorf(`empty compact signature requires protected header "alg" to be "none"`)
		}
	}

	var msg Message
	msg.payload = decodedPayload
	// Compact serialization has no way to express "present but empty":
	// an empty middle segment is genuinely absent (detached). Presence is
	// therefore simply whether the middle segment carried any bytes.
	msg.payloadPresent = len(payload) > 0
	msg.signatures = append(msg.signatures, &Signature{
		protected: hdr,
		signature: decodedSignature,
	})
	msg.b64 = b64
	return &msg, nil
}
```

parseCompact 按句点拆分并分别解码受保护头、载荷与签名，随后解析头部 JSON。它区分载荷段为空与载荷段存在，并且只有在签名段为空且头部 alg 恰好为 none 时才放行空签名；这里使用较宽容的 base64 解码路径，注释明确说明不修复某些非规范输入，这会影响畸形 token 在快速路径与完整路径之间的不同表现。

## 04. validateAlgorithmForKey 的形状预检

原文件 `jws/jws.go` L648-710：
```go
// validateAlgorithmForKey checks that alg is compatible with key.
// Three classification failures are intentionally allowed through:
//
// (a) a nil key, used by keyless algorithms (see GH910);
// (b) any key handed to an algorithm with a user-registered custom
// [Signer] or [Verifier] — custom implementations may accept arbitrary
// key types that keyalg.Candidates cannot classify;
// (c) an opaque crypto.Signer whose .Public() is itself a crypto.Signer,
// the one case keyalg.Candidates refuses to recurse into.
//
// Every other classification failure is surfaced so callers get a crisp
// option-boundary rejection instead of a deep-stack error.
//
// A jwk.UnsupportedKey placeholder is rejected before any carve-out is
// considered: it carries no usable key material, so not even a custom
// Signer/Verifier may receive it.
//
// Carve-out (b) is OR-symmetric across the two registries: hasCustomSigVerifier
// checks both signerDB and verifierDB, so registering EITHER a custom Signer
// OR a custom Verifier loosens the gate for that alg on BOTH the sign and
// verify paths. Importing a verifier-only extension therefore also affects
// jws.Sign-path validation. This is intentional: downstream dispatchers in
// jws/jwsbb re-gate the key shape (via keyconv.KeyAs[T] or
// signer.Public().(*concrete)) before any cryptographic call, so a loose
// validateAlgorithmForKey verdict can only produce a deeper-stack
// type-mismatch error, never a forged signature.
func validateAlgorithmForKey(alg jwa.SignatureAlgorithm, key any) error {
	if key == nil {
		return nil
	}
	// A jwk.UnsupportedKey placeholder must never reach a Signer or
	// Verifier — including a custom-registered one, whose carve-out (b)
	// below would otherwise skip key classification entirely and hand
	// the placeholder to the callback as key material.
	if err := unsupportedKeyError(key, "signing or verification"); err != nil {
		return fmt.Errorf(`jws.WithKey: %w`, err)
	}
	algs, err := keyalg.Candidates(key)
	if err != nil {
		if hasCustomSigVerifier(alg) {
			return nil
		}
		// A malformed ed25519 key (typed-nil or wrong-length, value or
		// pointer form) satisfies crypto.Signer but panics in Public().
		// Surface the classification error directly instead of probing it.
		if shapeErr := keyalg.ValidateEd25519KeyShape(key); shapeErr != nil {
			return fmt.Errorf(`jws.WithKey: %w`, err)
		}
		if signer, ok := key.(crypto.Signer); ok {
			if _, isSigner := signer.Public().(crypto.Signer); isSigner {
				return nil
			}
		}
		return fmt.Errorf(`jws.WithKey: %w`, err)
	}
	if !slices.Contains(algs, alg) {
		if hasCustomSigVerifier(alg) {
			return nil
		}
		return fmt.Errorf(`jws.WithKey: algorithm %q is not compatible with key type %T`, alg, key)
	}
	return nil
}
```

该函数在选项阶段检查密钥形状与算法是否兼容，但会为传入自定义签名器或验证器的情形留出豁免；UnsupportedKey 占位对象会被直接拒绝。对 Ed25519 有专门的公钥形状检查，随后通过 keyalg.Candidates 计算密钥可支持的算法集合，若给定算法不在集合中则提前失败，避免无效密钥进入实际密码调用。

## 05. VerifyCompactFast 的最小头门槛

原文件 `jws/jws.go` L850-908：
```go
	if err := validateAlgorithmForKey(alg, key); err != nil {
		return nil, makeVerifyError(`%w`, err)
	}

	algstr := alg.String()

	// Split the serialized JWS into its components
	hdr, payload, encodedSig, err := jwsbb.SplitCompact(compact)
	if err != nil {
		return nil, makeVerifyError("failed to split compact: %w", err)
	}

	// Decode the protected header ourselves (rather than via
	// HeaderParseCompact) so we can inspect the raw JSON for escape
	// sequences before parsing it.
	decodedHdr, err := base64.Decode(hdr)
	if err != nil {
		return nil, makeVerifyError("failed to decode protected header: %w", err)
	}

	// Preserve the fast-path contract by deferring any protected header
	// containing a JSON escape sequence to jws.Verify. The field probe keeps
	// duplicates for the shape check below. The header parameter names the
	// fast path handles (alg/typ/kid/cty) never require escaping; an escape
	// in a value (e.g. a "kid" containing a quote or a control char) is
	// simply deferred to jws.Verify, which handles it.
	if bytes.IndexByte(decodedHdr, '\\') >= 0 {
		return nil, verifyError{fmt.Errorf(`%w (header contains a JSON escape sequence)`, errNonMinimalHeader)}
	}

	// Header probing uses the jwx-internal jwsbb package directly: the
	// enumeration primitive (HeaderForEachKey) the minimal-shape gate below needs
	// is intentionally not part of the public jwsbb facade.
	parsedHdr := jwsbbi.HeaderParse(decodedHdr)

	// Refuse crit-bearing messages: the fast path has no WithCritExtension
	// allowlist, so accepting them would silently violate RFC 7515 §4.1.11.
	// Callers that wrap VerifyCompactFast can detect this via
	// errors.Is(err, jws.ErrCritPresent()) and fall through to jws.Verify.
	// The sentinel is wrapped in verifyError so the same error also matches
	// errors.Is(err, jws.VerifyError()) — fast-path refusals are a verify
	// error, just one with a more specific classification available.
	if jwsbbi.HeaderHas(parsedHdr, CriticalKey) {
		return nil, verifyError{errCritPresent}
	}

	// Refuse "b64"-bearing messages, regardless of whether "crit" also
	// lists it. The signing-input reconstruction and the post-verify
	// base64 decode both assume the default b64=true encoding; a
	// b64=false JWS that the fast path "verified" would either fail the
	// post-verify base64 decode with a misleading error, or — worse —
	// return base64-decoded garbage as the payload while the producer's
	// raw bytes silently disagree. jws.Verify has the WithDetachedPayload
	// / WithCritExtension machinery to handle b64=false correctly. As with
	// the crit refusal above, the sentinel is wrapped in verifyError so the
	// same error matches both jws.ErrB64Present() and jws.VerifyError().
	if jwsbbi.HeaderHas(parsedHdr, B64Key) {
		return nil, verifyError{errB64Present}
	}
```

快速路径先做算法与密钥兼容性校验，然后拒绝受保护头中出现反斜杠转义、crit 字段和 b64 字段。原因是快速路径没有完整的扩展关键头白名单，也不处理 b64 语义；相较之下完整 jws.Verify 会按权威 JSON 解析器和关键头规则处理这些情况。这些拒绝会返回可识别的哨兵错误，供上层回退到完整路径。

## 06. 最小头的精确形状与重复成员拒绝

原文件 `jws/jws.go` L910-1025：
```go
	// Minimal-shape gate. The field probe keeps duplicate object members and resolves
	// them first-wins, whereas encoding/json/v2 (jws.Verify) rejects duplicate
	// names — so a header with a duplicate or otherwise unusual parameter
	// could be read differently by the two paths (issue #2234). The fast path
	// therefore only handles the common minimal shape: "alg" exactly once, an
	// optional single "typ"/"kid"/"cty", and nothing else. Anything outside
	// that — a duplicate, a nested object, an unknown or key-source parameter
	// — is deferred to jws.Verify via errNonMinimalHeader, where json/v2's
	// strict recursive duplicate rejection and full header handling apply. A
	// *missing* "alg" is deferred the same way: jws.Verify verifies it under
	// the caller-supplied algorithm, so refusing it here as a verification
	// failure would make jwt.Parse answer differently depending on which path
	// its options select.
	//
	// Why gate-here-and-defer rather than teach the header parser to reject
	// duplicates itself:
	//   - The jwsbb header parser is deliberately spec-agnostic: it is a
	//     generic, reusable field-probe (shared with other call sites) that
	//     "does not care about the JWS specification". Baking RFC 7515 §4
	//     header rules into it would break that contract and silently change
	//     behavior for every other consumer.
	//   - A duplicate check inside the parser runs on *every* parse and needs
	//     a per-call set/map allocation, taxing the very hot path the fast
	//     path exists to keep cheap. The shape gate here is a single key sweep
	//     with fixed counters — allocation-free.
	//   - A parser-level top-level dedup would still miss *nested* duplicate
	//     names; deferring unusual headers to jws.Verify inherits json/v2's
	//     strict *recursive* rejection for free, so the two paths agree on
	//     more than just the top level.
	// Gating on shape and handing anything unusual to the authoritative slow
	// path is both cheaper and more complete than making the parser spec-aware.
	var algN, typN, kidN, ctyN, others int
	var firstOther string
	var haveOther bool
	if err := jwsbbi.HeaderForEachKey(parsedHdr, func(name []byte) {
		switch string(name) {
		case AlgorithmKey:
			algN++
		case TypeKey:
			typN++
		case KeyIDKey:
			kidN++
		case ContentTypeKey:
			ctyN++
		default:
			if !haveOther {
				// Capture the first unknown parameter for the diagnostic.
				// Use a bool sentinel (not firstOther == "") so a literal
				// empty-string key is still reported as the first one.
				firstOther = string(name)
				haveOther = true
			}
			others++
		}
	}); err != nil {
		// Header failed to parse or is not a JSON object; let jws.Verify
		// produce the authoritative error.
		return nil, verifyError{fmt.Errorf(`%w (protected header is not a valid JSON object)`, errNonMinimalHeader)}
	}
	// Refuse, naming the specific trigger so the refusal is debuggable. The
	// error still wraps errNonMinimalHeader, so errors.Is classification
	// (ErrNonMinimalHeader / VerifyError) is unchanged.
	if others > 0 || algN != 1 || typN > 1 || kidN > 1 || ctyN > 1 {
		var reason string
		switch {
		case others > 0:
			reason = fmt.Sprintf(`unexpected protected header parameter %q`, firstOther)
		case algN == 0:
			reason = `missing "alg"`
		case algN > 1:
			reason = `duplicate "alg"`
		case typN > 1:
			reason = `duplicate "typ"`
		case kidN > 1:
			reason = `duplicate "kid"`
		default: // ctyN > 1
			reason = `duplicate "cty"`
		}
		return nil, verifyError{fmt.Errorf(`%w (%s)`, errNonMinimalHeader, reason)}
	}

	// The optional descriptive parameters must be JSON strings, matching what
	// jws.Verify's typed encoding/json/v2 header decode accepts. Without this,
	// a genuinely-signed header like {"alg":"HS256","typ":123} would pass the
	// name-count gate here yet be rejected by jws.Verify — the same fast/slow
	// divergence the gate exists to prevent. HeaderGetStringBytes reports a
	// non-string value without copying it, so this stays allocation-free; only
	// headers that actually carry typ/kid/cty pay the (negligible) lookup.
	if typN == 1 {
		if _, err := jwsbbi.HeaderGetStringBytes(parsedHdr, TypeKey); err != nil {
			return nil, verifyError{fmt.Errorf(`%w (non-string "typ")`, errNonMinimalHeader)}
		}
	}
	if kidN == 1 {
		if _, err := jwsbbi.HeaderGetStringBytes(parsedHdr, KeyIDKey); err != nil {
			return nil, verifyError{fmt.Errorf(`%w (non-string "kid")`, errNonMinimalHeader)}
		}
	}
	if ctyN == 1 {
		if _, err := jwsbbi.HeaderGetStringBytes(parsedHdr, ContentTypeKey); err != nil {
			return nil, verifyError{fmt.Errorf(`%w (non-string "cty")`, errNonMinimalHeader)}
		}
	}

	// Cross-check the protected header "alg" against the caller-supplied
	// alg. The gate above guarantees exactly one "alg" is present. A
	// mismatch between what the message advertises and the discipline under
	// which we verify is the sort of silent divergence that downstream code
	// (e.g. JWT consumers) should not be asked to re-discover on its own.
	hdrAlg, err := jwsbbi.HeaderGetStringBytes(parsedHdr, AlgorithmKey)
	if err != nil {
		return nil, verifyError{verificationError{fmt.Errorf(`jws.Verify: failed to extract %q from protected header: %w`, AlgorithmKey, err)}}
	}
	if string(hdrAlg) != algstr {
		return nil, verifyError{verificationError{fmt.Errorf(`jws.Verify: protected header %q %q does not match caller-supplied algorithm %q`, AlgorithmKey, hdrAlg, algstr)}}
	}
```

快速路径要求 alg 恰好出现一次，typ、kid、cty 至多各出现一次，任何其他参数都会被拒绝；三者若出现必须是字符串。它还要求头部 alg 与调用方传入算法完全一致，否则报错。这一严格形状把重复键、嵌套对象、未知参数和转义键都挡在快速路径之外，避免字段探测的首个匹配语义与完整 JSON 解析语义出现分歧。

## 07. 快速路径的严格 base64url 解码

原文件 `jws/jws.go` L1027-1064：
```go
	// Decode signature into pooled buffer (strict base64url, no padding per RFC 7515)
	sigLen := base64.DecodedStrictLen(len(encodedSig))
	sigBuf := pool.ByteSlice().GetCapacity(sigLen)
	sigBuf = sigBuf[:sigLen]
	sigN, err := base64.DecodeStrict(sigBuf, encodedSig)
	if err != nil {
		pool.ByteSlice().Put(sigBuf)
		return nil, makeVerifyError("failed to decode signature: %w", err)
	}
	sigBuf = sigBuf[:sigN]
	defer pool.ByteSlice().Put(sigBuf)

	// Instead of appending, copy the data from hdr/payload
	lvb := len(hdr) + 1 + len(payload)
	verifyBuf := pool.ByteSlice().GetCapacity(lvb)
	verifyBuf = verifyBuf[:lvb]
	copy(verifyBuf, hdr)
	verifyBuf[len(hdr)] = tokens.Period
	copy(verifyBuf[len(hdr)+1:], payload)
	defer pool.ByteSlice().Put(verifyBuf)

	// Verify the signature
	verifier, err := VerifierFor(alg)
	if err != nil {
		return nil, makeVerifyError("failed to create verifier for %s: %w", algstr, err)
	}
	if err := verifier.Verify(key, verifyBuf, sigBuf); err != nil {
		return nil, verifyError{verificationError{fmt.Errorf("signature verification failed for %s: %w", algstr, err)}}
	}

	// Decode payload (strict base64url, no padding per RFC 7515)
	payloadLen := base64.DecodedStrictLen(len(payload))
	decodedPayload := make([]byte, payloadLen)
	payloadN, err := base64.DecodeStrict(decodedPayload, payload)
	if err != nil {
		return nil, makeVerifyError("failed to decode payload: %w", err)
	}
	return decodedPayload[:payloadN], nil
```

通过最小头校验后，签名与载荷使用 RawURLEncoding 严格解码，不再经过会探测编码变体的默认解码器。若输入带填充、标准 base64 符号或非法尾部位，会以损坏输入错误失败；上层 jwt 快速解析会据此给出严格编码提示并允许显式关闭严格模式。这里的边界行为与 parseCompact 的宽容解码形成静态可见差异。

## 08. 签名上下文的选项处理与互斥约束

原文件 `jws/sign_context.go` L54-143：
```go
func (sc *signContext) ProcessOptions(options []SignOption) error {
	for _, opt := range options {
		switch opt.Ident() {
		case identSerialization{}:
			sc.format = option.MustGet[int](opt)
		case identInsecureNoSignature{}:
			data := option.MustGet[*withInsecureNoSignature](opt)
			sb := signatureBuilderPool.Get()
			sb.alg = jwa.NoSignature()
			sb.protected = data.protected
			sb.signer = noneSigner{}
			sc.none = sb
			sc.sigbuilders = append(sc.sigbuilders, sb)

		case identKey{}:
			data := option.MustGet[*withKey](opt)

			alg, ok := data.alg.(jwa.SignatureAlgorithm)
			if !ok {
				return makeSignError(prefixJwsSign, `expected algorithm to be of type jwa.SignatureAlgorithm but got (%[1]q, %[1]T)`, data.alg)
			}

			// No, we don't accept "none" here.
			if alg == jwa.NoSignature() {
				return makeSignError(prefixJwsSign, `"none" (jwa.NoSignature) cannot be used with jws.WithKey`)
			}

			if !data.keyPrevalidated {
				if err := validateAlgorithmForKey(alg, data.key); err != nil {
					return makeSignError(prefixJwsSign, `%w`, err)
				}
			}

			// Surface any deferred error captured while precomputing the
			// fast-path header JSON (e.g. an algorithm name that would
			// require JSON escaping).
			if data.cachedHdrErr != nil {
				return makeSignError(prefixJwsSign, `%w`, data.cachedHdrErr)
			}

			sb := signatureBuilderPool.Get()
			sb.alg = alg
			sb.protected = data.protected
			sb.key = data.key
			sb.public = data.public
			sb.signer, _ = SignerFor(alg)
			sb.cachedHdrJSON = data.cachedHdrJSON

			sc.sigbuilders = append(sc.sigbuilders, sb)
		case identDetachedPayload{}:
			if sc.payloadReader != nil {
				return makeSignError(prefixJwsSign, `jws.WithDetachedPayload() and jws.WithDetachedPayloadReader() are mutually exclusive`)
			}
			if sc.payload != nil {
				return makeSignError(prefixJwsSign, `payload must be nil when jws.WithDetachedPayload() is specified`)
			}
			sc.payload = option.MustGet[[]byte](opt)
			sc.detached = true
		case identDetachedPayloadReader{}:
			if sc.payloadReader != nil {
				return makeSignError(prefixJwsSign, `jws.WithDetachedPayloadReader() specified more than once`)
			}
			if sc.detached {
				return makeSignError(prefixJwsSign, `jws.WithDetachedPayload() and jws.WithDetachedPayloadReader() are mutually exclusive`)
			}
			if sc.payload != nil {
				return makeSignError(prefixJwsSign, `the first argument to jws.Sign() must be nil when jws.WithDetachedPayloadReader() is used`)
			}
			sc.payloadReader = option.MustGet[io.Reader](opt)
			sc.detached = true
		case identValidateKey{}:
			sc.validateKey = option.MustGet[bool](opt)
		case identStrictECDSA{}:
			sc.strictECDSA = option.MustGet[bool](opt)
		case identBase64Encoder{}:
			sc.encoder = option.MustGet[Base64Encoder](opt)
		default:
			return makeSignError(prefixJwsSign, `invalid jws.SignOption %q passed`, `With`+strings.TrimPrefix(fmt.Sprintf(`%T`, opt.Ident()), `jws.ident`))
		}
	}

	// Streaming sign rejects WithInsecureNoSignature up-front so the
	// caller's payload Reader is not touched. The narrower streaming
	// signer used to catch this after touching the reader.
	if sc.payloadReader != nil && sc.none != nil {
		return makeSignError(prefixJwsSign, `jws.WithInsecureNoSignature() cannot be combined with jws.WithDetachedPayloadReader(); use jws.Sign with jws.WithInsecureNoSignature() if you really need an unsecured in-memory JWS`)
	}

	return nil
}
```

签名上下文默认使用紧凑格式和默认 base64 编码器；不安全无签名模式会创建 none 构造器，而显式密钥会拒绝 none 算法。WithDetachedPayload 要求普通载荷尚未设置，流式载荷与普通载荷路径互斥；处于流式模式时也不允许 none 签名。密钥会做算法兼容性预检并缓存头部构建错误，使错误在真正构建前暴露。

## 09. Build 的严格曲线检查与密钥 ID 注入

原文件 `jws/signature_builder.go` L140-204：
```go
func (sb *signatureBuilder) Build(sc *signContext, payload []byte) (buildResult, error) {
	var br buildResult

	if sc.strictECDSA {
		if err := requireECDSACurve(sb.alg, sb.key); err != nil {
			return br, makeSignError(prefixJwsSign, `%w`, err)
		}
	}

	// Fast path: when header JSON is precomputed (no custom headers, no kid)
	// and we're producing compact serialization, skip NewHeaders(), Set(),
	// and MarshalJSON() entirely. The JSON serialization path needs
	// br.sig.protected to be populated, so we can't use this shortcut there.
	if sb.cachedHdrJSON != nil && sc.format == fmtCompact {
		hdrbuf := sb.cachedHdrJSON
		combined := jwsbb.SignBuffer(nil, hdrbuf, payload, sc.encoder, true)

		signature, err := sb.signer.Sign(sb.key, combined)
		if err != nil {
			return br, fmt.Errorf(`failed to sign payload: %w`, err)
		}

		br.hdrbuf = hdrbuf
		br.combined = combined
		br.sig.signature = signature
		br.b64 = true
		return br, nil
	}

	// Clone caller-provided headers before mutating so that re-using the
	// same Headers instance across multiple Sign calls does not cause
	// cross-contamination of alg/kid.
	var protected Headers
	if sb.protected != nil {
		cloned, err := sb.protected.Clone()
		if err != nil {
			return br, makeSignError(prefixJwsSign, `failed to clone protected headers: %w`, err)
		}
		protected = cloned
	} else {
		protected = NewHeaders()
	}

	if err := protected.Set(AlgorithmKey, sb.alg); err != nil {
		return br, makeSignError(prefixJwsSign, `failed to set "alg" header: %w`, err)
	}

	if key, ok := sb.key.(jwk.Key); ok {
		if kid, ok := key.KeyID(); ok && kid != "" {
			// If the caller already placed a kid into the protected
			// header via WithProtectedHeaders and it disagrees with
			// the jwk.Key's kid, fail loudly. Silently preferring
			// one is a footgun in multi-kid routing setups; callers
			// who want the override should strip kid from the key or
			// omit it from the custom headers.
			if existing, ok := protected.KeyID(); ok && existing != "" && existing != kid {
				return br, makeSignError(prefixJwsSign,
					`conflicting "kid" values: jws.WithProtectedHeaders carries %q but jws.WithKey's jwk.Key carries %q — remove one`,
					existing, kid)
			}
			if err := protected.Set(KeyIDKey, kid); err != nil {
				return br, makeSignError(prefixJwsSign, `failed to set "kid" header: %w`, err)
			}
		}
	}
```

Build 在开启严格 ECDSA 时要求曲线与算法匹配；若先前已缓存合法头部 JSON 可以走快速路径。否则克隆受保护头、写入 alg，并在密钥为 jwk.Key 时将其 kid 注入头部；若调用方已自定义同名 kid 且与密钥值冲突则报错。密钥 ID 自动注入只对 jwk.Key 生效，外部密钥对象不会获得同等推理。

## 10. b64 扩展、分离载荷与签名输入

原文件 `jws/signature_builder.go` L205-264：
```go

	// RFC 7797 §3 requires producers that set "b64":false to also list
	// "b64" in "crit". Auto-declare it in the protected header so a
	// caller who set b64=false but forgot the crit declaration does not
	// emit a non-conformant stream that strict verifiers (including
	// jws.Verify itself, since #2101) refuse. Idempotent: if "b64" is
	// already in crit, the list is unchanged. If crit is unset, it is
	// created with just "b64".
	if !getB64Value(protected) {
		crit, _ := protected.Critical()
		if !slices.Contains(crit, "b64") {
			crit = append(crit, "b64")
			if err := protected.Set(CriticalKey, crit); err != nil {
				return br, makeSignError(prefixJwsSign, `failed to set "crit" header: %w`, err)
			}
		}
	}

	// JSON serialization transmits public headers separately, so only the
	// protected header belongs in the signing input. Compact serialization
	// merges both headers into the single protected header it transmits.
	hdrs := protected
	if sb.public != nil && sc.format == fmtCompact {
		var err error
		hdrs, err = mergeHeaders(sb.public, protected)
		if err != nil {
			return br, makeSignError(prefixJwsSign, `failed to merge headers: %w`, err)
		}
	}

	// raw, json format headers
	hdrbuf, err := json.Marshal(hdrs)
	if err != nil {
		return br, fmt.Errorf(`failed to marshal headers: %w`, err)
	}

	// check if we need to base64 encode the payload
	b64 := getB64Value(hdrs)
	if !b64 && !sc.detached {
		if bytes.IndexByte(payload, tokens.Period) != -1 {
			return br, fmt.Errorf(`compact serialization with b64=false requires payload to contain no "." characters per RFC 7797 §5.2; use jws.WithDetachedPayload to keep the payload out of the wire format`)
		}
	}

	combined := jwsbb.SignBuffer(nil, hdrbuf, payload, sc.encoder, b64)

	br.sig.protected = protected
	br.sig.headers = sb.public
	br.hdrbuf = hdrbuf
	br.combined = combined
	br.b64 = b64

	signature, err := sb.signer.Sign(sb.key, combined)
	if err != nil {
		return br, fmt.Errorf(`failed to sign payload: %w`, err)
	}
	br.sig.signature = signature

	return br, nil
}
```

当受保护头设置 b64 为 false 时，构建器自动把 b64 加入 crit；若载荷值本身包含句点且不是分离载荷，则拒绝编码以避免紧凑串歧义。紧凑格式与 JSON 格式的签名输入也不同：JSON 格式只对受保护头参与签名字节，公开或非受保护头不进入签名输入。最后根据载荷模式调用 SignBuffer 或签名器生成签名。

## 11. 验签上下文选项与密钥来源要求

原文件 `jws/verify_context.go` L70-173：
```go
func (vc *verifyContext) ProcessOptions(options []VerifyOption) error {
	var ctxOpt context.Context
	for _, opt := range options {
		switch opt.Ident() {
		case identMessage{}:
			vc.dst = option.MustGet[*Message](opt)
		case identDetachedPayload{}:
			if vc.payloadReader != nil {
				return makeVerifyError(`jws.WithDetachedPayload() and jws.WithDetachedPayloadReader() are mutually exclusive`)
			}
			vc.detachedPayload = option.MustGet[[]byte](opt)
			// RFC 7797 "b64" auto-declaration. Detached-payload
			// verification is the canonical use case for b64=false,
			// and the jws package implements b64=false handling
			// natively, so requiring callers to also pass
			// jws.WithCritExtension("b64") is busywork. We declare
			// it implicitly here so application code stays focused
			// on its own crit extensions. This does not relax any
			// other validateCritical check — the b64 header still
			// has to appear in the protected header, the crit list
			// still has to be non-empty / no duplicates / no
			// standard names, etc. Only the "is in the caller's
			// allowlist" check is short-circuited for "b64", and
			// only when WithDetachedPayload was passed.
			vc.criticalExtensions = append(vc.criticalExtensions, "b64")
		case identDetachedPayloadReader{}:
			if vc.detachedPayload != nil {
				return makeVerifyError(`jws.WithDetachedPayload() and jws.WithDetachedPayloadReader() are mutually exclusive`)
			}
			vc.payloadReader = option.MustGet[io.Reader](opt)
			// Same RFC 7797 "b64" auto-declaration as for
			// identDetachedPayload; the streaming path is the other
			// canonical use case for b64=false.
			vc.criticalExtensions = append(vc.criticalExtensions, "b64")
		case identKey{}:
			pair := option.MustGet[*withKey](opt)

			alg, ok := pair.alg.(jwa.SignatureAlgorithm)
			if !ok {
				return makeVerifyError(`expected algorithm to be of type jwa.SignatureAlgorithm but got (%[1]q, %[1]T)`, pair.alg)
			}

			if err := validateAlgorithmForKey(alg, pair.key); err != nil {
				return makeVerifyError(`%w`, err)
			}

			vc.keyProviders = append(vc.keyProviders, &staticKeyProvider{
				alg: alg,
				key: pair.key,
			})
		case identKeyProvider{}:
			vc.keyProviders = append(vc.keyProviders, option.MustGet[KeyProvider](opt))
		case identKeyUsed{}:
			vc.keyUsed = option.MustGet[*any](opt)
		case identVerifiedSignature{}:
			vc.verifiedSignature = option.MustGet[**Signature](opt)
		case identContext{}:
			ctxOpt = option.MustGet[context.Context](opt) //nolint:fatcontext // not nesting; selecting from options
		case identValidateKey{}:
			vc.validateKey = option.MustGet[bool](opt)
		case identStrictECDSA{}:
			vc.strictECDSA = option.MustGet[bool](opt)
		case identCritValidation{}:
			vc.critValidation = option.MustGet[bool](opt)
		case identSkipAlgorithmMatch{}:
			vc.skipAlgorithmMatch = option.MustGet[bool](opt)
		case identCritExtension{}:
			vc.criticalExtensions = append(vc.criticalExtensions, option.MustGet[[]string](opt)...)
		case identSerialization{}:
			po, ok := opt.(ParseOption)
			if !ok {
				return makeVerifyError(`invalid jws.VerifyOption: expected ParseOption`)
			}
			vc.parseOptions = append(vc.parseOptions, po)
		case identBase64Encoder{}:
			vc.encoder = option.MustGet[Base64Encoder](opt)
		default:
			return makeVerifyError(`invalid jws.VerifyOption %q passed`, `With`+strings.TrimPrefix(fmt.Sprintf(`%T`, opt.Ident()), `jws.ident`))
		}
	}
	if ctxOpt != nil {
		vc.ctx = ctxOpt
	}

	if len(vc.keyProviders) < 1 {
		return makeVerifyError(`no verifiers available. Specify an algorithm and a key using jws.WithKey() (or jws.WithKeySet(), jws.WithKeyProvider(), or jws.WithVerifyAuto())`)
	}

	// Streaming verify has a narrower option surface than the full
	// jws.Verify. The check used to fire deep inside verifyStreaming
	// after Parse; hoist it here so a malformed option combination
	// rejects before the caller's payload Reader is touched and
	// before any parse work is done.
	if vc.payloadReader != nil {
		if len(vc.keyProviders) != 1 {
			return makeVerifyError(`jws.WithDetachedPayloadReader() requires exactly one jws.WithKey(); jws.WithKeySet(), jws.WithKeyProvider() and jws.WithVerifyAuto() are not supported on the streaming path`)
		}
		if _, ok := vc.keyProviders[0].(*staticKeyProvider); !ok {
			return makeVerifyError(`jws.WithDetachedPayloadReader() requires exactly one jws.WithKey(); jws.WithKeySet(), jws.WithKeyProvider() and jws.WithVerifyAuto() are not supported on the streaming path`)
		}
	}

	return nil
}
```

验签上下文默认启用关键头校验、使用默认编码器与后台上下文。分离载荷与普通载荷互斥，使用分离载荷时会自动把 b64 加入可接受的关键头白名单。显式密钥必须携带签名算法并通过形状预检；密钥提供器负责动态选择。没有任何密钥来源会在选项处理阶段报错，而流式验签只允许单个静态密钥提供器。

## 12. VerifyMessage 的关键头与载荷重建

原文件 `jws/verify_context.go` L175-248：
```go
func (vc *verifyContext) VerifyMessage(buf []byte) ([]byte, error) {
	if vc.payloadReader != nil {
		return vc.verifyStreaming(buf)
	}

	msg, err := Parse(buf, vc.parseOptions...)
	if err != nil {
		return nil, makeVerifyError(`failed to parse jws: %w`, err)
	}
	defer msg.clearRaw()

	if vc.detachedPayload != nil {
		// Reject when a "payload" member was present on the wire, even if
		// it decoded to empty bytes. A JSON JWS carrying "payload":"" is
		// an in-band JWS over an empty payload, not a detached one; only a
		// truly absent payload member (RFC 7515 Appendix F) may be
		// satisfied by a caller-supplied detached payload.
		if msg.payloadPresent {
			return nil, makeVerifyError(`can't specify detached payload for JWS with payload`)
		}

		msg.payload = vc.detachedPayload
	}

	verifyBuf := pool.ByteSlice().Get()

	// Because deferred functions bind to the current value of the variable,
	// we can't just use `defer pool.ByteSlice().Put(verifyBuf)` here.
	// Instead, we use a closure to reference the _variable_.
	// it would be better if we could call it directly, but there are
	// too many place we may return from this function
	defer func() {
		pool.ByteSlice().Put(verifyBuf)
	}()

	errs := pool.ErrorSlice().Get()
	defer func() {
		pool.ErrorSlice().Put(errs)
	}()
	for idx, sig := range msg.signatures {
		// Honor caller's deadline between signatures. Without this
		// check, a hostile JWS with many signatures keeps the loop
		// running long after the deadline; only kp.FetchKeys had
		// visibility into vc.ctx, and not every key provider observes
		// it. Cheap (~1ns) on the success path.
		if err := vc.ctx.Err(); err != nil {
			return nil, makeVerifyError(`%w`, err)
		}

		var rawHeaders []byte
		if rbp, ok := sig.protected.(interface{ rawBuffer() []byte }); ok {
			if raw := rbp.rawBuffer(); raw != nil {
				rawHeaders = raw
			}
		}

		if rawHeaders == nil {
			protected, err := json.Marshal(sig.protected)
			if err != nil {
				return nil, makeVerifyError(`failed to marshal "protected" for signature #%d: %w`, idx+1, err)
			}
			rawHeaders = protected
		}

		if vc.critValidation {
			if err := validateB64InCritIfFalse(sig.protected); err != nil {
				errs = append(errs, makeVerifyError(`signature #%d: %w`, idx+1, err))
				continue
			}
			if err := validateCritical(sig.protected, vc.criticalExtensions); err != nil {
				errs = append(errs, makeVerifyError(`signature #%d has invalid "crit" header: %w`, idx+1, err))
				continue
			}
		}
```

VerifyMessage 对分离载荷要求消息本身不带内嵌载荷；每个签名都使用原始受保护头字节参与校验。若载荷为原始字节，会先依据是否启用 b64 及是否分离载荷重建签名输入，再调用 SignBuffer；开启关键头校验时，先检查 b64 为 false 是否在 crit 中声明，再执行完整的受保护头关键参数校验。

## 13. 多密钥尝试与错误聚合

原文件 `jws/verify_context.go` L249-302：
```go

		verifyBuf = verifyBuf[:0]
		verifyBuf = jwsbb.SignBuffer(verifyBuf, rawHeaders, msg.payload, vc.encoder, msg.b64)
		var attempts int
		for i, kp := range vc.keyProviders {
			// Honor caller's deadline between key providers.
			if err := vc.ctx.Err(); err != nil {
				return nil, makeVerifyError(`%w`, err)
			}

			var sink algKeySink
			if err := kp.FetchKeys(vc.ctx, &sink, sig, msg); err != nil {
				errs = append(errs, makeVerifyError(`signature #%d: key provider %d failed: %w`, idx+1, i, err))
				continue
			}

			for _, pair := range sink.list {
				// Honor caller's deadline between (alg,key) pairs.
				// Under WithRequireKid(false) + WithInferAlgorithmFromKey(true)
				// + a large JWKS, this inner loop is the dominant
				// cost — checking ctx between attempts caps the
				// post-deadline crypto work at one operation.
				if err := vc.ctx.Err(); err != nil {
					return nil, makeVerifyError(`%w`, err)
				}

				attempts++
				alg := pair.alg
				key := pair.key

				if err := vc.tryKey(verifyBuf, alg, key, msg, sig); err != nil {
					errs = append(errs, makeVerifyError(`failed to verify signature #%d with key %T: %w`, idx+1, key, err))
					continue
				}

				return msg.payload, nil
			}
		}
		// When loose keySet options widened the candidate set above the
		// usual "kid + alg pin" of 1, name them so the operator can see
		// why a single Verify call paid N× the cost. An option-blind
		// "could not be verified with any of the keys" is the kind of
		// thing operators mis-diagnose by adding more keys instead of
		// fixing the JWS or tightening the config.
		if looseOpts := vc.namedLooseKeySetOptions(); len(looseOpts) > 0 && attempts > 1 {
			errs = append(errs, makeVerifyError(
				`signature #%d could not be verified with any of %d (alg,key) pair(s); %s widened the candidate set`,
				idx+1, attempts, strings.Join(looseOpts, " and ")))
		} else {
			errs = append(errs, makeVerifyError(`signature #%d could not be verified with any of the keys`, idx+1))
		}
	}
	return nil, makeVerifyError(`could not verify message using any of the signatures or keys: %w`, errors.Join(errs...))
}
```

验签循环针对每个签名从密钥提供器获取候选键，逐个调用 tryKey，只要任一候选成功即接受该签名。每个签名尝试都会检查上下文是否取消；所有候选都失败时用错误聚合返回，因此调用方能看到失败原因集合，但错误文本数量会随候选键数量增长。需要所有签名都成功，而不是只验证其中一个。

## 14. tryKey 的受保护算法一致性与密钥校验

原文件 `jws/verify_context.go` L304-367：
```go
func (vc *verifyContext) tryKey(verifyBuf []byte, alg jwa.SignatureAlgorithm, key any, msg *Message, sig *Signature) error {
	// Reject jwk.UnsupportedKey placeholders before any verifier —
	// including a custom-registered one — is selected. tryKey is the
	// single chokepoint every (alg, key) candidate funnels through, so
	// this also covers candidates from custom KeyProviders, which never
	// pass through validateAlgorithmForKey.
	if err := unsupportedKeyError(key, "signature verification"); err != nil {
		return err
	}

	// Enforce that the algorithm we are about to verify under exactly matches
	// the "alg" advertised in this signature's protected header. tryKey is the
	// single chokepoint every (alg, key) candidate funnels through, so this
	// covers all key sources (WithKey, WithKeySet, WithVerifyAuto, and
	// custom WithKeyProvider) — a provider cannot verify a message under an
	// algorithm that contradicts the message's own protected "alg". The match
	// is plain string equality: the deprecated polymorphic "EdDSA" and the
	// fully-specified "Ed25519"/"Ed448" identifiers are distinct per RFC 9864
	// and do NOT alias one another. The check fires only when the protected
	// header carries an "alg"; if "alg" is absent (for example a JSON JWS that
	// places it only in the unprotected header) we fall through unchanged.
	// VerifyCompactFast performs the equivalent cross-check on the fast path.
	// Use WithSkipAlgorithmMatch to bypass this for non-conforming producers.
	if !vc.skipAlgorithmMatch && sig.protected != nil {
		if hdrAlg, ok := sig.protected.Algorithm(); ok && hdrAlg.String() != alg.String() {
			return verifyError{verificationError{fmt.Errorf(`protected header %q %q does not match verification algorithm %q`, AlgorithmKey, hdrAlg, alg)}}
		}
	}

	if vc.validateKey {
		if err := validateKeyBeforeUse(key); err != nil {
			return fmt.Errorf(`failed to validate key before verification: %w`, err)
		}
	}
	if vc.strictECDSA {
		if err := validateECDSAVerificationCurve(alg, key); err != nil {
			return verificationError{err}
		}
	}

	verifier, err := VerifierFor(alg)
	if err != nil {
		return fmt.Errorf(`failed to get verifier for algorithm %q: %w`, alg, err)
	}

	if err := verifier.Verify(key, verifyBuf, sig.signature); err != nil {
		return verificationError{err}
	}

	// Verification succeeded
	if vc.keyUsed != nil {
		*vc.keyUsed = key
	}

	if vc.verifiedSignature != nil {
		*vc.verifiedSignature = sig
	}

	if vc.dst != nil {
		*(vc.dst) = *msg
	}

	return nil
}
```

tryKey 先拒绝 UnsupportedKey，再比较受保护头 alg 与实际验证算法，字符串不等即拒绝，且未做 EdDSA 与 Ed25519 的别名归一。随后验证密钥本身并做可选严格 ECDSA 曲线检查，再选择验证器执行。成功后记录使用的密钥、已验签标志与输出缓冲；失败返回包装后的错误，供多候选循环聚合。

## 15. b64 与 crit 的规则执行

原文件 `jws/verify_context.go` L390-483：
```go
// validateB64InCritIfFalse enforces RFC 7797 §3: producers that set
// b64=false in the protected header MUST also list "b64" in the protected
// header's "crit" array. The check runs alongside (and before)
// validateCritical so a non-conformant b64=false JWS is rejected up front
// regardless of whether the caller has supplied a crit allowlist via
// jws.WithCritExtension. Without this check, jws.Verify silently honors
// b64=false on the wire and computes its signing input differently from a
// strictly conformant verifier — exactly the cross-implementation
// disagreement RFC 7797 §6 was designed to prevent. VerifyCompactFast
// rejects any b64-bearing message outright via jws.ErrB64Present(); this
// helper is the slow-path mirror that targets only the non-conformant
// shape rather than blanket-refusing b64=false.
func validateB64InCritIfFalse(protected Headers) error {
	if getB64Value(protected) {
		return nil
	}
	if !protected.Has(CriticalKey) {
		return makeVerifyError(`protected header has "b64":false but no "crit"; RFC 7797 §3 requires producers that set "b64":false to list "b64" in "crit"`)
	}
	crit, _ := protected.Critical()
	if !slices.Contains(crit, "b64") {
		return makeVerifyError(`protected header has "b64":false but "crit" does not list "b64"; RFC 7797 §3 requires producers that set "b64":false to list "b64" in "crit"`)
	}
	return nil
}

// validateCritical checks the "crit" header per RFC 7515 Section 4.1.11.
// It enforces:
//   - the list is non-empty
//   - no entry is the empty string
//   - no entry duplicates another
//   - no entry names a standard JOSE header parameter
//   - every entry appears as a header parameter in the protected header
//   - every entry is in the caller-supplied allowedExtensions allowlist
//
// The last check is the central RFC requirement: recipients MUST reject
// any "crit" extension they do not understand, and the only way the
// library knows which extensions the caller understands is via the
// allowlist (populated from jws.WithCritExtension()).
//
// As a convenience, the RFC 7797 "b64" extension is auto-declared into
// allowedExtensions whenever the caller passes jws.WithDetachedPayload
// — see the identDetachedPayload case in ProcessOptions. The auto-
// declaration only short-circuits the allowlist check; every other
// rule above still applies to the "b64" entry.
func validateCritical(protected Headers, allowedExtensions []string) error {
	if !protected.Has(CriticalKey) {
		return nil
	}

	crit, _ := protected.Critical()
	if len(crit) == 0 {
		return makeVerifyError(`"crit" header must not be empty`)
	}

	seen := make(map[string]struct{}, len(crit))
	for _, name := range crit {
		if name == "" {
			return makeVerifyError(`"crit" header must not contain an empty extension name`)
		}
		if _, dup := seen[name]; dup {
			return makeVerifyError(`"crit" header must not contain duplicate extension %q`, name)
		}
		seen[name] = struct{}{}

		// RFC 7515 Section 4.1.11: "crit" MUST NOT include names defined
		// by the JOSE Header specification itself. The "b64" parameter
		// is RFC 7797, not RFC 7515 — listing it in "crit" is the
		// canonical use of the field per RFC 7797 §3 — so exclude it
		// from this check even though it is a typed field on stdHeaders.
		if name != B64Key && slices.Contains(stdHeaderNames, name) {
			return makeVerifyError(`"crit" header must not contain standard header parameter %q`, name)
		}

		// The extension must be present in the protected header.
		if !protected.Has(name) {
			return makeVerifyError(`"crit" header references extension %q, but it is not present in the protected header`, name)
		}

		// The recipient must have declared support for the extension.
		if !slices.Contains(allowedExtensions, name) {
			if name == B64Key {
				// b64=false is the canonical RFC 7797 case. The
				// auto-declare only fires for WithDetachedPayload /
				// WithDetachedPayloadReader; in-band b64=false still
				// requires the caller to opt in explicitly.
				return makeVerifyError(`"crit" header references extension "b64", but the recipient has not declared support for it; pass jws.WithCritExtension("b64") to accept in-band b64=false (auto-declare only fires for jws.WithDetachedPayload / jws.WithDetachedPayloadReader)`)
			}
			return makeVerifyError(`"crit" header references extension %q, but the recipient has not declared support for it (use jws.WithCritExtension(%q))`, name, name)
		}
	}

	return nil
}
```

b64 为 false 时必须存在 crit 且 crit 列出 b64；关键参数校验则要求 crit 非空、元素非空串且不重复，不得包含标准头，且列出的每个扩展参数必须实际出现在受保护头并位于调用方白名单中。b64 单独作为允许出现在 crit 的标准头例外处理；未声明 b64 却使用 b64 关键头会得到专门诊断。

## 16. selectKey 的用途与算法判定

原文件 `jws/key_provider.go` L123-171：
```go
func (kp *keySetProvider) selectKey(sink KeySink, key jwk.Key, sig *Signature, _ *Message) (bool, error) {
	if uk, ok := key.(jwk.UnsupportedKey); ok {
		kid, _ := uk.KeyID()
		return false, fmt.Errorf(`key with kid %q has unsupported key type %q and cannot be used for signature verification; an extension module may be required to parse it: %w`, kid, uk.KeyType().String(), uk.Reason())
	}

	if usage, ok := key.KeyUsage(); ok {
		// it's okay if use: "". we'll assume it's "sig"
		if usage != "" && usage != jwk.ForSignature.String() {
			kid, _ := key.KeyID()
			return false, fmt.Errorf(`key with kid %q is marked use=%q, not usable for signature verification (expected %q)`, kid, usage, jwk.ForSignature.String())
		}
	}

	if v, ok := key.Algorithm(); ok {
		salg, ok := jwa.LookupSignatureAlgorithm(v.String())
		if !ok {
			return false, fmt.Errorf(`invalid signature algorithm %q`, v)
		}

		sink.Key(salg, key)
		return true, nil
	}

	if kp.inferAlgorithm {
		algs, err := keyalg.Candidates(key)
		if err != nil {
			return false, fmt.Errorf(`failed to get a list of signature methods for key type %s: %w`, key.KeyType(), err)
		}

		// bail out if the JWT has a `alg` field, and it doesn't match
		if tokAlg, ok := sig.ProtectedHeaders().Algorithm(); ok {
			for _, alg := range algs {
				if tokAlg == alg {
					sink.Key(alg, key)
					return true, nil
				}
			}
			return false, fmt.Errorf(`algorithm in the message does not match any of the inferred algorithms`)
		}

		// Yes, you get to try them all!!!!!!!
		for _, alg := range algs {
			sink.Key(alg, key)
		}
		return len(algs) > 0, nil
	}
	return false, nil
}
```

selectKey 拒绝 UnsupportedKey，并在密钥声明了 use 时要求其为签名用途。若密钥自身带 alg，则该 alg 必须能解析为签名算法，否则直接报错；若密钥没有 alg 且未开启推导，候选会被跳过；开启推导时通过 keyalg.Candidates 计算候选集，且若消息受保护头已指定 alg，候选集必须包含它，否则拒绝。

## 17. 默认要求 kid 的静态密钥集查找

原文件 `jws/key_provider.go` L173-246：
```go
func (kp *keySetProvider) FetchKeys(_ context.Context, sink KeySink, sig *Signature, msg *Message) error {
	if kp.requireKid {
		wantedKid, ok := sig.ProtectedHeaders().KeyID()
		if !ok {
			// If the kid is NOT specified... kp.useDefault needs to be true, and the
			// JWKs must have exactly one key in it
			if !kp.useDefault {
				return fmt.Errorf(`failed to find matching key: no key ID ("kid") specified in token`)
			} else if kp.useDefault && kp.set.Len() > 1 {
				return fmt.Errorf(`failed to find matching key: no key ID ("kid") specified in token but multiple keys available in key set`)
			}

			// if we got here, then useDefault == true AND there is exactly
			// one key in the set.
			key, ok := kp.set.Key(0)
			if !ok {
				return fmt.Errorf(`failed to get key at index 0 (empty JWKS?)`)
			}
			_, err := kp.selectKey(sink, key, sig, msg)
			return err
		}

		// Otherwise we better be able to look up the key.
		// <= v2.0.3 backwards compatible case: only match a single key
		// whose key ID matches `wantedKid`
		if !kp.multipleKeysPerKeyID {
			key, ok := kp.set.LookupKeyID(wantedKid)
			if !ok {
				return fmt.Errorf(`failed to find key with key ID %q in key set`, wantedKid)
			}
			_, err := kp.selectKey(sink, key, sig, msg)
			return err
		}

		// if multipleKeysPerKeyID is true, we attempt all keys whose key ID matches
		// the wantedKey
		var matched, emitted bool
		var errs []error
		for i := range kp.set.Len() {
			key, ok := kp.set.Key(i)
			if !ok {
				break // The set shrank after Len; retain candidates already emitted.
			}
			if kid, ok := key.KeyID(); !ok || kid != wantedKid {
				continue
			}
			matched = true

			ok, err := kp.selectKey(sink, key, sig, msg)
			if err != nil {
				errs = append(errs, fmt.Errorf(`key #%d: %w`, i, err))
				continue
			}
			if ok {
				emitted = true
			}
			// continue processing so that we try all keys with the same key ID
		}
		if !emitted {
			// No candidate reached the sink. Surface the collected
			// per-key errors (e.g. an unsupported-key placeholder's
			// named rejection) instead of discarding them just because
			// some other kid-matching key was skipped without error.
			if len(errs) > 0 {
				return fmt.Errorf(`failed to select any key with key ID %q: %w`, wantedKid, errors.Join(errs...))
			}
			if !matched {
				return fmt.Errorf(`failed to find key with key ID %q in key set`, wantedKid)
			}
		}
		return nil
	}

	// Otherwise just try all keys.
```

默认配置下从令牌读取 kid：令牌没有 kid 且未启用 useDefault 时返回找不到匹配密钥；启用 useDefault 时仅当集合恰好有一个密钥才回退。否则按 kid 在集合中查找，并支持一个 kid 对应多个密钥的遍历模式。每个候选仍会再次经过用途、算法与密钥类型筛选，因此集合中存在同 kid 多键时可能产生多次验证尝试。

## 18. jkuProvider 的自动取键边界

原文件 `jws/key_provider.go` L302-377：
```go
type jkuProvider struct {
	fetcher jwk.Fetcher
}

func (kp jkuProvider) FetchKeys(ctx context.Context, sink KeySink, sig *Signature, _ *Message) error {
	if kp.fetcher == nil {
		return fmt.Errorf(`jku verification requires a non-nil jwk.Fetcher (see jws.WithVerifyAuto)`)
	}

	kid, ok := sig.ProtectedHeaders().KeyID()
	if !ok {
		return fmt.Errorf(`use of "jku" requires that the payload contain a "kid" field in the protected header`)
	}

	// errors here can't be reliably passed to the consumers.
	// it's unfortunate, but if you need this control, you are
	// going to have to write your own fetcher
	u, ok := sig.ProtectedHeaders().JWKSetURL()
	if !ok || u == "" {
		return fmt.Errorf(`use of "jku" field specified, but the field is empty`)
	}
	uo, err := url.Parse(u)
	if err != nil {
		return fmt.Errorf(`failed to parse "jku": %w`, err)
	}
	if uo.Scheme != "https" {
		return fmt.Errorf(`url in "jku" must be HTTPS`)
	}

	set, err := kp.fetcher.Fetch(ctx, u)
	if err != nil {
		return fmt.Errorf(`failed to fetch %q: %w`, u, err)
	}

	key, ok := set.LookupKeyID(kid)
	if !ok {
		return fmt.Errorf(`jku: key with "kid" %q not found in JWKS fetched from %q`, kid, u)
	}

	if uk, ok := key.(jwk.UnsupportedKey); ok {
		return fmt.Errorf(`jku: key with "kid" %q from %q has unsupported key type %q and cannot be used for signature verification; an extension module may be required to parse it: %w`, kid, u, uk.KeyType().String(), uk.Reason())
	}

	if usage, ok := key.KeyUsage(); ok {
		if usage != "" && usage != jwk.ForSignature.String() {
			return fmt.Errorf(`key with kid %q is marked use=%q, not usable for signature verification (expected %q)`, kid, usage, jwk.ForSignature.String())
		}
	}

	algs, err := keyalg.Candidates(key)
	if err != nil {
		return fmt.Errorf(`failed to get a list of signature methods for key type %s: %w`, key.KeyType(), err)
	}

	hdrAlg, ok := sig.ProtectedHeaders().Algorithm()
	if !ok {
		// The jku provider routes a key by matching both "kid" and
		// "alg" against the JWS protected header. With no alg in the
		// header there's nothing to pin the signature algorithm to,
		// so reject explicitly rather than returning no keys and
		// letting the outer verify loop surface a generic "could not
		// be verified with any of the keys" message.
		return fmt.Errorf(`use of "jku" requires that the protected header contain an "alg" field`)
	}

	for _, alg := range algs {
		if hdrAlg != alg {
			continue
		}

		sink.Key(alg, key)
		return nil
	}

	return fmt.Errorf(`algorithm %q in JWS header does not match any algorithm for key type %s from jku`, hdrAlg, key.KeyType())
}
```

jkuProvider 在没有配置 fetcher 时直接报错；它要求受保护头包含 kid，读取 jku 后解析 URL 并只接受 https 协议，然后调用 fetcher.Fetch 获取集合并按 kid 查找。获取到的密钥拒绝 UnsupportedKey、非签名用途，且受保护头必须有 alg 并落入候选算法集。它自身只检查 https 与 kid，主机白名单、重定向和响应大小依赖外部 fetcher 实现。

## 19. Candidates 的密钥形态与 ECDH 拒绝

原文件 `jws/internal/keyalg/keyalg.go` L148-215：
```go
func Candidates(key any) ([]jwa.SignatureAlgorithm, error) {
	var kty jwa.KeyType
	var crv jwa.EllipticCurveAlgorithm
	var hasCrv bool

	switch key := key.(type) {
	case jwk.Key:
		kty = key.KeyType()
		type curver interface {
			Crv() (jwa.EllipticCurveAlgorithm, bool)
		}
		if ck, ok := key.(curver); ok {
			crv, hasCrv = ck.Crv()
		}
	case rsa.PublicKey, *rsa.PublicKey, rsa.PrivateKey, *rsa.PrivateKey:
		kty = jwa.RSA()
	case ecdsa.PublicKey, *ecdsa.PublicKey, ecdsa.PrivateKey, *ecdsa.PrivateKey:
		kty = jwa.EC()
	case ed25519.PublicKey, ed25519.PrivateKey:
		// Candidates classifies by key type to report which algorithms a
		// key *could* be used with; it is not a key validator. Value-form
		// ed25519 keys are []byte aliases with no length invariant, so a
		// wrong-length key is intentionally NOT rejected here — it would still
		// be reported as [EdDSA Ed25519]. Key validity (correct length) is
		// enforced where it matters, at Sign/Verify time. Do NOT add a length
		// check to this advisory classifier.
		kty = jwa.OKP()
		crv = jwa.Ed25519()
		hasCrv = true
	case *ed25519.PublicKey, *ed25519.PrivateKey:
		// Pointer-form ed25519 keys satisfy crypto.Signer, so without an
		// explicit case here a typed-nil or wrong-length pointer would
		// fall through to the default branch and panic inside
		// signer.Public(). Validate length/nil up front instead.
		if err := ValidateEd25519KeyShape(key); err != nil {
			return nil, fmt.Errorf(`%w: %w`, ErrUnclassifiableKey, err)
		}
		kty = jwa.OKP()
		crv = jwa.Ed25519()
		hasCrv = true
	case *ecdh.PublicKey, ecdh.PublicKey, *ecdh.PrivateKey, ecdh.PrivateKey:
		// ecdh keys are for key agreement (X25519/X448), not signing.
		// Reject at the API boundary instead of returning a misleading
		// algorithm list that would fail deeper in the signing stack.
		return nil, fmt.Errorf(`%w: key type %T cannot be used for signing (ecdh keys are key-agreement only)`, ErrUnclassifiableKey, key)
	case []byte:
		kty = jwa.OctetSeq()
	default:
		// For crypto.Signer from external packages (e.g. KMS-backed signers),
		// extract the underlying public key type via .Public().
		// Standard library types (*rsa.PrivateKey, etc.) are already handled
		// by the concrete cases above.
		var signerPubErr error
		if signer, ok := key.(crypto.Signer); ok {
			pub := signer.Public()
			// A custom crypto.Signer may hand back a malformed (wrong-length or
			// typed-nil) ed25519.PublicKey. Classifying that as OKP would let it
			// reach the EdDSA verify path, which panics ("ed25519: bad public key
			// length"). Reject it here instead.
			if err := ValidateEd25519KeyShape(pub); err != nil {
				return nil, fmt.Errorf(`%w: %w`, ErrUnclassifiableKey, err)
			}
			// Guard: only recurse if the public key is not itself a crypto.Signer,
			// to prevent infinite recursion from pathological implementations.
			if _, isSigner := pub.(crypto.Signer); !isSigner {
				algs, err := Candidates(pub)
				if err == nil {
					return algs, nil
```

Candidates 统一接受 jwk.Key、原始 crypto 密钥、crypto.Signer 及可导入值，并基于密钥类型或曲线返回候选算法集。对于 ECDH 专用密钥会被明确拒绝；无法归类的密钥返回不可分类哨兵错误。该集合是选项预检与无 alg 密钥推导的共同基础，因此一条密钥若能被上层接受，必须先在这里得到可解释的候选算法。

## 20. Candidates 的筛选与曲线过滤

原文件 `jws/internal/keyalg/keyalg.go` L216-259：
```go
				}
				// Save the inner classification error so a
				// downstream Import-fallback failure can surface
				// both diagnostics. A successful Import discards
				// signerPubErr — only the eventual failure path
				// joins them.
				signerPubErr = err
			}
		}
		imported, err := jwk.Import[jwk.Key](key)
		if err != nil {
			outer := fmt.Errorf(`%w: unknown key type %T`, ErrUnclassifiableKey, key)
			if signerPubErr != nil {
				return nil, errors.Join(outer, signerPubErr)
			}
			return nil, outer
		}
		kty = imported.KeyType()
		type curver interface {
			Crv() (jwa.EllipticCurveAlgorithm, bool)
		}
		if ck, ok := imported.(curver); ok {
			crv, hasCrv = ck.Crv()
		}
	}

	mu.RLock()
	defer mu.RUnlock()

	ktyAlgs, ok := keyTypeToAlgorithms[kty]
	if !ok {
		return nil, fmt.Errorf(`%w: unregistered key type %q`, ErrUnclassifiableKey, kty)
	}

	// If we know the curve and there are curve-specific registrations,
	// return only key-type-level algorithms (those not registered under
	// any curve) plus curve-specific algorithms for this curve.
	if hasCrv {
		crvAlgs := curveToAlgorithms[crv]
		return filterForCurve(ktyAlgs, crvAlgs), nil
	}

	return ktyAlgs, nil
}
```

后半段根据 Go 运行时密钥类型与导入 fallback 计算候选，并针对 EC 密钥调用曲线过滤函数。曲线过滤只做正向约束：明确映射的 NIST 曲线必须匹配对应 ES 算法，而 ES256K 或无法读取曲线的密钥会被放行，再由底层实现决定。这里体现算法推导不是白名单封闭集合，扩展曲线需要额外校验。

## 21. 受保护头的探测与首个匹配语义

原文件 `jws/internal/jwsbb/header.go` L71-119：
```go
func HeaderParseCompact(buf []byte) Header {
	decoded, err := base64.Decode(buf)
	if err != nil {
		return &header{err: err}
	}
	return HeaderParse(decoded)
}

// HeaderParse parses a JWS header from a byte slice containing the decoded JSON.
// You will need to call HeaderGet* functions to extract the values from the header.
//
// Unlike HeaderParseCompact, this function does not perform any base64 decoding.
// JSON strings must contain valid UTF-8 and properly escaped control characters.
// Duplicate object members are retained; field lookup returns the first match.
// This function is experimental and may change or be removed in the future.
func HeaderParse(decoded []byte) Header {
	v, err := json.ParseFieldProbe(decoded)
	if err != nil {
		return &header{err: err}
	}
	return &header{
		v: v,
	}
}

// HeaderForEachKey calls fn once for each top-level parameter name in the
// parsed header, in document order. Duplicate parameter names are reported
// once per occurrence, so callers can detect duplicates. The name slice
// passed to fn is only valid for the duration of the call; do not retain it.
//
// An error is returned if the header failed to parse or does not decode to a
// JSON object.
//
// This enumeration primitive exists so that jwx-internal callers which need
// RFC-level header rules — e.g. rejecting duplicate parameter names per
// RFC 7515 §4, or restricting a fast path to a known set of parameters — can
// enforce those rules themselves. HeaderParse stays deliberately spec-agnostic
// (see the [Header] doc): the policy lives in the caller, not in this generic,
// shared field-probe. It is deliberately NOT re-exported by the public jwsbb
// facade — enumerating raw header parameter names is a jwx-internal concern,
// not an end-user one.
func HeaderForEachKey(h Header, fn func(name []byte)) error {
	//nolint:forcetypeassert
	hh := h.(*header) // we _know_ this can't be another type
	if hh.err != nil {
		return hh.err
	}
	return hh.v.ForEachKey(fn)
}
```

紧凑头解析先解码再通过字段探测解析；字段探测允许重复成员并保留文档顺序，而 Get 返回第一个匹配项。注释说明完整 JSON 路径会拒绝重复名称，因此快速路径必须把有重复、嵌套或转义键的头退回完整解析，否则两条路径可能读取到不同 alg。HeaderForEachKey 则只遍历顶层对象成员。

## 22. 严格 ECDSA 曲线映射的放行边界

原文件 `jws/internal/jwsbb/ecdsacurve.go` L27-75：
```go
// RequireECDSACurve reports whether key sits on the curve RFC 7518 Section
// 3.4 binds joseAlg to. It returns nil -- never an error -- when the binding
// cannot be established: dsigAlg is an ECDSA-family algorithm outside the
// three JOSE built-ins (e.g. ES256K from an extension module), or key
// carries no readable curve. Only positive evidence of a mismatch is an
// error.
func RequireECDSACurve(joseAlg, dsigAlg string, key any) error {
	want, ok := curveForDsigAlgorithm(dsigAlg)
	if !ok {
		return nil
	}

	pub := ecdsaPublicKeyOf(key)
	if pub == nil || pub.Curve == nil {
		return nil
	}

	if pub.Curve == want {
		return nil
	}
	gotParams := pub.Curve.Params()
	if gotParams == nil {
		return nil
	}
	wantParams := want.Params()
	if wantParams != nil && gotParams.Name == wantParams.Name {
		return nil
	}

	return fmt.Errorf(`ECDSA curve mismatch: key is on %s, algorithm %q requires %s`,
		curveName(pub.Curve), joseAlg, curveName(want))
}

// curveForDsigAlgorithm maps a dsig ECDSA algorithm name to the curve RFC
// 7518 Section 3.4 requires for it. Only the three JOSE built-ins are
// known; anything else (custom-curve extensions such as ES256K) misses
// deliberately, so the caller passes the key through unchecked.
func curveForDsigAlgorithm(dsigAlg string) (elliptic.Curve, bool) {
	switch dsigAlg {
	case dsig.ECDSAWithP256AndSHA256:
		return elliptic.P256(), true
	case dsig.ECDSAWithP384AndSHA384:
		return elliptic.P384(), true
	case dsig.ECDSAWithP521AndSHA512:
		return elliptic.P521(), true
	default:
		return nil, false
	}
}
```

RequireECDSACurve 只建立 ES256 对 P-256、ES384 对 P-384、ES512 对 P-521 三组映射，且仅在确认曲线不匹配时返回错误；ES256K 与无法解析曲线的密钥不会被该函数拒绝。这意味着严格曲线选项并非对所有曲线族都构成完整门禁，非内置曲线必须由其扩展注册与验证器提供约束。

## 23. ECDSA 验证故意不强制 low-S

原文件 `jws/jwsbb/ecdsa.go` L136-157：
```go
// ecdsaVerify uses the standard library's ecdsa.Verify, which intentionally
// accepts both low-S and high-S signatures (it only checks that 0 < r,s < N).
// jwx deliberately does NOT enforce canonical/low-S signatures: RFC 7515
// imposes no low-S requirement, so a high-S signature is a valid JWS ECDSA
// signature. Rejecting high-S on verify would reject legitimate signatures from
// conformant signers — including Go's own randomized crypto/ecdsa.Sign, which
// does not canonicalize S — which would be a broad interop break.
//
// The resulting malleability ((r,s) vs (r, N-s) both verify) does not affect
// signature validity or enable forgery: an attacker still cannot sign new
// messages. It only matters to systems that replay/dedup on the raw signature
// or compact-JWS bytes, which should instead key on the verified payload/claims.
// This is a deliberate won't-fix: do not "harden" this by enforcing low-S.
func ecdsaVerify(key *ecdsa.PublicKey, buf []byte, h crypto.Hash, r, s *big.Int) error {
	hasher := h.New()
	hasher.Write(buf)
	digest := hasher.Sum(nil)
	if !ecdsa.Verify(key, digest, r, s) {
		return fmt.Errorf("jwsbb.ECDSAVerifier: invalid ECDSA signature")
	}
	return nil
}
```

注释说明标准库 ecdsa.Verify 同时接受 low-S 与 high-S，而 RFC 7515 没有 low-S 要求，因此本库有意不拒绝高 S 签名。可变性不影响签名有效性或伪造能力，但若系统按原始签名或紧凑 JWS 字节做重放去重，就可能把等价签名当成不同对象；文档建议用已验证载荷与声明作为去重键。

## 24. JSON 序列化中分离载荷与空串的区分

原文件 `jws/message.go` L297-333：
```go
	// mup.Payload is json.RawMessage, so we can distinguish an omitted
	// "payload" member (nil) from one that is present on the wire (non-nil),
	// including the present-but-null case. encoding/json decodes both an
	// omitted member and "payload":null to a nil *string, so a *string field
	// could not tell "payload":null apart from a true detached JWS.
	if mup.Payload == nil {
		m.detached = true
	} else {
		// The "payload" member was present on the wire. Track this
		// independently of whether it decodes to empty bytes: a JSON
		// JWS that carries "payload":"" is an in-band JWS over an empty
		// payload, NOT a detached JWS (RFC 7515 Appendix F omits the
		// member entirely for detached). Detached verification must be
		// able to tell the two apart.
		m.payloadPresent = true

		// RFC 7515 requires the "payload" member value to be a base64url
		// (or, with b64=false, raw) string. Reject JSON null and any
		// non-string value (number/object/array/bool) rather than letting
		// a null be silently mistaken for a detached payload.
		var payload *string
		if err := json.Unmarshal(mup.Payload, &payload); err != nil {
			return fmt.Errorf(`invalid "payload" value: must be a string: %w`, err)
		}
		if payload == nil {
			return fmt.Errorf(`invalid "payload" value: must be a string`)
		}

		if !b64 { // NOT base64 encoded
			m.payload = []byte(*payload)
		} else {
			decoded, err := base64.DecodeString(*payload)
			if err != nil {
				return fmt.Errorf(`failed to base64 decode payload: %w`, err)
			}
			m.payload = decoded
		}
```

JSON JWS 解析时，payload 成员缺失表示分离载荷；payload 成员存在且为空串时不算分离载荷，载荷内容为空但 present 标志为真；null 或非字符串载荷会被拒绝。b64 为 false 时载荷按原始字节保留，默认则做 base64url 解码。该区分会直接影响后续 VerifyMessage 是否接受分离载荷以及签名输入的构造。

## 25. 非最小头哨兵错误的设计

原文件 `jws/errors.go` L10-43：
```go
// errNonMinimalHeader is the umbrella sentinel for every VerifyCompactFast
// header refusal: the protected header is not in the minimal shape the fast
// path handles ("alg" exactly once, an optional single "typ"/"kid"/"cty", no
// JSON escape sequences, and no other parameters). A header with no "alg" is
// refused too, because jws.Verify verifies it under the caller-supplied
// algorithm instead of rejecting it. The field probe used by the
// fast path keeps duplicate object members and resolves them first-wins, whereas
// encoding/json/v2 (used by jws.Verify) rejects duplicate names outright — so
// a header carrying a duplicate, a nested object, an unknown or key-source
// parameter, or an escaped key could be read differently by the two paths
// (see issue #2234). Refusing such headers defers them to jws.Verify, whose
// strict, recursive duplicate rejection and full header handling are the
// authoritative behavior.
//
// The crit and b64 refusals (errCritPresent, errB64Present) are specific
// reasons that wrap this sentinel, so a single errors.Is(err,
// jws.ErrNonMinimalHeader()) check classifies every fast-path header refusal,
// while errors.Is(err, jws.ErrCritPresent()) still identifies the precise
// cause. The sentinel is wrapped in verifyError at the return site, so the
// resulting error also matches errors.Is(err, jws.VerifyError()).
var errNonMinimalHeader = errors.New(`VerifyCompactFast: protected header is not in the fast-path minimal shape; use jws.Verify`)

// ErrNonMinimalHeader returns the umbrella sentinel that VerifyCompactFast
// returns for every protected-header refusal: a missing "alg", a duplicate, a
// nested object, an unknown or key-source parameter, an escaped key, or the
// more specific "crit"/"b64" cases (see ErrCritPresent / ErrB64Present, which
// both match this sentinel too). Treat it as "the fast path declined this header; retry
// through jws.Verify". Errors returned from VerifyCompactFast that wrap this
// sentinel additionally match jws.VerifyError() (they are wrapped in
// verifyError at the return site); the bare sentinel value returned here does
// not.
func ErrNonMinimalHeader() error {
	return errNonMinimalHeader
}
```

这段注释系统列出快速路径所有会拒绝受保护头的情形：缺少 alg、重复成员、嵌套对象、未知或密钥来源参数、转义键名，以及 crit 与 b64 专门分支。统一哨兵使上层能用一次错误判断识别是否需要回退到 jws.Verify；注释还强调完整解析使用 encoding/json/v2 的重复名称拒绝语义，因此两条路径的权威性分工清晰。
