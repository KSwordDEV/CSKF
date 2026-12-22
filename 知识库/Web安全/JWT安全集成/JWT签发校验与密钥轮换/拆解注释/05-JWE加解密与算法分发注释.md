# 05-JWE 加解密与算法分发注释

本注释围绕 JWE 的全局限制、接收者构建、加解密选项、关键头校验、多接收者尝试、内容密钥与内容解密、算法族分发、消息解析与序列化，以及压缩和密码学参数展开。节选均取自固定提交的归档原文；本专题仅做静态阅读与文本分析，未安装 Go 工具链、未编译、未运行任何加密、解密或压缩解压代码，全部结论未执行、未实测。

## 01. JWE 的五类全局默认限制

原文件 `jwe/jwe.go` L37-55：
```go
var maxPBES2Count atomic.Int64
var minPBES2Count atomic.Int64
var pbes2Count atomic.Int64
var maxRecipients atomic.Int64
var maxDecompressBufferSize atomic.Int64
var disabledKeyAlgs atomic.Pointer[map[string]struct{}]

func init() {
	// maxPBES2Count: 1_000_000 covers OWASP 2023's 600k HS256 floor with
	// headroom for peers that ship higher. PBES2 decrypt is only reachable
	// when the caller explicitly configures a password key, so this cap
	// gates per-attempt cost, not exposure.
	maxPBES2Count.Store(1_000_000)
	minPBES2Count.Store(1000)
	// pbes2Count: 0 means "no global override" — the per-variant default
	// in jwebb.KeyEncryptPBES2 applies.
	pbes2Count.Store(0)
	maxRecipients.Store(100)
	maxDecompressBufferSize.Store(10 * 1024 * 1024) // 10MB
```

默认上限包括 PBES2 最大迭代数 100 万、最小迭代数 1000、全局 PBES2 迭代数为 0 表示沿用算法变体默认、最多 100 个接收者、解压后缓冲最多 10 MB。注释说明 PBES2 上界覆盖 OWASP 2023 的 60 万 HS256 基线并留出空间，且 PBES2 解密仅当调用方显式以口令密钥调用时可达。

## 02. Settings 的全局写入方式与禁用算法替换

原文件 `jwe/jwe.go` L58-90：
```go
// Settings configures process-global behavior for JWE operations.
func Settings(options ...GlobalOption) error {
	for _, opt := range options {
		switch opt.Ident() {
		case identMaxPBES2Count{}:
			maxPBES2Count.Store(int64(option.MustGet[int](opt)))
		case identMinPBES2Count{}:
			minPBES2Count.Store(int64(option.MustGet[int](opt)))
		case identPBES2Count{}:
			// 0 means "reset to per-variant defaults"; clamp negatives.
			v := max(option.MustGet[int](opt), 0)
			pbes2Count.Store(int64(v))
		case identMaxRecipients{}:
			maxRecipients.Store(int64(option.MustGet[int](opt)))
		case identMaxDecompressBufferSize{}:
			maxDecompressBufferSize.Store(option.MustGet[int64](opt))
		case identCBCBufferSize{}:
			aescbc.SetMaxBufferSize(option.MustGet[int64](opt))
		case identDisabledKeyAlgorithms{}:
			algs := option.MustGet[[]jwa.KeyEncryptionAlgorithm](opt)
			if len(algs) == 0 {
				disabledKeyAlgs.Store(nil)
				continue
			}
			m := make(map[string]struct{}, len(algs))
			for _, alg := range algs {
				m[alg.String()] = struct{}{}
			}
			disabledKeyAlgs.Store(&m)
		}
	}
	return nil
}
```

Settings 依次写入各上限，PBES2 全局迭代数负值会被钳为零，CBC 缓冲上限交给内部 CBC 包设置。禁用密钥加密算法集合每次调用都整体替换：传空列表会清除禁用集，传多个算法则重建名称集合。该选项是部署层策略钩子，禁用的算法仍保留在 JWA 注册表中以便解析与诊断。

## 03. recipientBuilder 自定义加密器与 jwk 导出

原文件 `jwe/jwe.go` L141-193：
```go
func (b *recipientBuilder) Build(r Recipient, cek []byte, calg jwa.ContentEncryptionAlgorithm) ([]byte, error) {
	if isKeyAlgorithmDisabled(b.alg) {
		return nil, fmt.Errorf(`jwe.Encrypt: key encryption algorithm %q is disabled by jwe.WithDisabledKeyAlgorithms`, b.alg)
	}
	// Resolve the key to its raw form and extract key ID.
	resolvedKey := b.key

	var keyID string
	if ke, ok := b.key.(KeyEncrypter); ok {
		// Custom key encrypter (e.g. HSM) — handle directly without
		// going through the normal encrypter dispatch.
		if kider, ok := ke.(KeyIDer); ok {
			if v, ok := kider.KeyID(); ok {
				keyID = v
			}
		}

		hdr, err := b.recipientHeaders(r)
		if err != nil {
			return nil, err
		}

		if err := hdr.Set(AlgorithmKey, b.alg); err != nil {
			return nil, fmt.Errorf(`failed to set header: %w`, err)
		}
		if keyID != "" {
			if err := hdr.Set(KeyIDKey, keyID); err != nil {
				return nil, fmt.Errorf(`failed to set header: %w`, err)
			}
		}

		encrypted, err := ke.EncryptKey(cek)
		if err != nil {
			return nil, fmt.Errorf(`failed to encrypt key: %w`, err)
		}
		if err := r.SetEncryptedKey(encrypted); err != nil {
			return nil, fmt.Errorf(`failed to set encrypted key: %w`, err)
		}
		return nil, nil
	}

	if jwkKey, ok := b.key.(jwk.Key); ok {
		if v, ok := jwkKey.KeyID(); ok {
			keyID = v
		}

		raw, err := jwk.Export[any](jwkKey)
		if err != nil {
			return nil, fmt.Errorf(`jwe.Encrypt: recipientBuilder: failed to retrieve raw key out of %T: %w`, b.key, err)
		}

		resolvedKey = raw
	}
```

构建接收者时先检查算法是否被全局禁用，禁用则立即报错。若密钥实现自定义 KeyEncrypter，则直接从其 KeyID 取 kid，写入 alg 与 kid 后调用其 EncryptKey，绕过标准算法分派并把密钥加密全权交给调用方。对 jwk.Key 则读取 kid 并通过 Export 导出原始密钥，导出失败会中止。

## 04. 自动写 alg/kid、直接 CEK 与参数回填

原文件 `jwe/jwe.go` L194-256：
```go

	// Extract ECDH-ES specific parameters if needed.
	var apu, apv []byte

	hdr, err := b.recipientHeaders(r)
	if err != nil {
		return nil, err
	}

	if val, ok := hdr.AgreementPartyUInfo(); ok {
		apu = val
	}

	if val, ok := hdr.AgreementPartyVInfo(); ok {
		apv = val
	}

	// Populate headers with stuff that we automatically set.
	// Use setNoLock when possible since the header is either freshly
	// created or owned exclusively by this builder.
	if sh, ok := hdr.(*stdHeaders); ok {
		if err := sh.setNoLock(AlgorithmKey, b.alg); err != nil {
			return nil, fmt.Errorf(`failed to set header: %w`, err)
		}
		if keyID != "" {
			if err := sh.setNoLock(KeyIDKey, keyID); err != nil {
				return nil, fmt.Errorf(`failed to set header: %w`, err)
			}
		}
	} else {
		if err := hdr.Set(AlgorithmKey, b.alg); err != nil {
			return nil, fmt.Errorf(`failed to set header: %w`, err)
		}
		if keyID != "" {
			if err := hdr.Set(KeyIDKey, keyID); err != nil {
				return nil, fmt.Errorf(`failed to set header: %w`, err)
			}
		}
	}

	// Handle the encrypted key
	var rawCEK []byte
	enckey, err := encryptKey(cek, b.alg, calg, resolvedKey, apu, apv, b.pbes2Count)
	if err != nil {
		return nil, fmt.Errorf(`failed to encrypt key: %w`, err)
	}
	if jwebb.IsDirectCEK(b.alg.String()) {
		rawCEK = enckey.Bytes()
	} else {
		if err := r.SetEncryptedKey(enckey.Bytes()); err != nil {
			return nil, fmt.Errorf(`failed to set encrypted key: %w`, err)
		}
	}

	// finally, anything specific should go here
	if hp, ok := enckey.(populater); ok {
		if err := hp.Populate(hdr); err != nil {
			return nil, fmt.Errorf(`failed to populate: %w`, err)
		}
	}

	return rawCEK, nil
}
```

构建器从头部读取 ECDH 的 apu 与 apv，自动写入 alg 和 keyID，然后调用 encryptKey 完成密钥加密。对于 DIRECT、裸 ECDH-ES 和直接 ML-KEM 这类直接产生 CEK 的算法，不设置 encrypted_key，而是把结果作为 rawCEK 返回给上层；其它算法把加密后的密钥写入接收者。最后若结果实现参数回填接口，则把算法产生的头部参数写入接收者头。

## 05. 解密上下文默认值与 WithKey 类型要求

原文件 `jwe/jwe.go` L375-452：
```go
func allocDecryptContext() *decryptContext {
	return &decryptContext{
		critValidation: true,
		ctx:            context.Background(),
	}
}

func freeDecryptContext(dc *decryptContext) *decryptContext {
	dc.keyProviders = dc.keyProviders[:0]
	dc.keyUsed = nil
	dc.decryptedRecipient = nil
	dc.cek = nil
	dc.dst = nil
	dc.maxRecipients = 0
	dc.maxDecompressBufferSize = 0
	dc.maxPBES2Count = 0
	dc.minPBES2Count = 0
	dc.critValidation = true
	dc.criticalExtensions = dc.criticalExtensions[:0]
	dc.ctx = context.Background()
	return dc
}

func (dc *decryptContext) ProcessOptions(options []DecryptOption) error {
	dc.maxRecipients = int(maxRecipients.Load())
	dc.maxDecompressBufferSize = maxDecompressBufferSize.Load()
	dc.maxPBES2Count = int(maxPBES2Count.Load())
	dc.minPBES2Count = int(minPBES2Count.Load())

	var ctxOpt context.Context
	for _, opt := range options {
		switch opt.Ident() {
		case identMessage{}:
			dc.dst = option.MustGet[*Message](opt)
		case identKeyProvider{}:
			dc.keyProviders = append(dc.keyProviders, option.MustGet[KeyProvider](opt))
		case identKeyUsed{}:
			dc.keyUsed = option.MustGet[*any](opt)
		case identDecryptedRecipient{}:
			dc.decryptedRecipient = option.MustGet[*Recipient](opt)
		case identKey{}:
			pair := option.MustGet[*withKey](opt)
			alg, ok := pair.alg.(jwa.KeyEncryptionAlgorithm)
			if !ok {
				return fmt.Errorf("jwe.decrypt: WithKey() option must be specified using jwa.KeyEncryptionAlgorithm (got %T)", pair.alg)
			}
			if err := validateAlgorithmForKey(alg, pair.key); err != nil {
				return fmt.Errorf("jwe.WithKey: %w", err)
			}
			dc.keyProviders = append(dc.keyProviders, &staticKeyProvider{alg: alg, key: pair.key})
		case identCEK{}:
			dc.cek = option.MustGet[*[]byte](opt)
		case identMaxRecipients{}:
			dc.maxRecipients = option.MustGet[int](opt)
		case identMaxDecompressBufferSize{}:
			dc.maxDecompressBufferSize = option.MustGet[int64](opt)
		case identMaxPBES2Count{}:
			dc.maxPBES2Count = option.MustGet[int](opt)
		case identMinPBES2Count{}:
			dc.minPBES2Count = option.MustGet[int](opt)
		case identContext{}:
			ctxOpt = option.MustGet[context.Context](opt) //nolint:fatcontext // not nesting; selecting from options
		case identCritValidation{}:
			dc.critValidation = option.MustGet[bool](opt)
		case identCritExtension{}:
			dc.criticalExtensions = append(dc.criticalExtensions, option.MustGet[[]string](opt)...)
		}
	}
	if ctxOpt != nil {
		dc.ctx = ctxOpt
	}

	if len(dc.keyProviders) < 1 {
		return fmt.Errorf(`jwe.Decrypt: no decrypters available. Specify an algorithm and a key using jwe.WithKey() (or jwe.WithKeySet() or jwe.WithKeyProvider())`)
	}

	return nil
}
```

解密上下文默认开启关键头校验、使用后台上下文，并从全局设置读取各项上限。ProcessOptions 要求 WithKey 的算法必须是密钥加密算法，且必须通过密钥形状预检；它把静态密钥包装成密钥提供器，同时收集调用级上限、上下文、关键头开关与允许扩展。若最终没有任何密钥提供器则直接失败，避免无密钥时静默尝试。

## 06. validateCritical 的六项规则

原文件 `jwe/jwe.go` L467-505：
```go
func validateCritical(protected Headers, allowedExtensions []string) error {
	if !protected.Has(CriticalKey) {
		return nil
	}

	crit, _ := protected.Critical()
	if len(crit) == 0 {
		return makeDecryptError(`"crit" header must not be empty`)
	}

	seen := make(map[string]struct{}, len(crit))
	for _, name := range crit {
		if name == "" {
			return makeDecryptError(`"crit" header must not contain an empty extension name`)
		}
		if _, dup := seen[name]; dup {
			return makeDecryptError(`"crit" header must not contain duplicate extension %q`, name)
		}
		seen[name] = struct{}{}

		// RFC 7515 Section 4.1.11: "crit" MUST NOT include names defined
		// by the JOSE Header specification itself.
		if slices.Contains(stdHeaderNames, name) {
			return makeDecryptError(`"crit" header must not contain standard header parameter %q`, name)
		}

		// The extension must be present in the protected header.
		if !protected.Has(name) {
			return makeDecryptError(`"crit" header references extension %q, but it is not present in the protected header`, name)
		}

		// The recipient must have declared support for the extension.
		if !slices.Contains(allowedExtensions, name) {
			return makeDecryptError(`"crit" header references extension %q, but the recipient has not declared support for it (use jwe.WithCritExtension(%q))`, name, name)
		}
	}

	return nil
}
```

关键头校验要求 crit 列表非空、元素非空串且不重复，不允许包含标准 JOSE 头名，每个列出的扩展名必须实际出现在受保护头中，并且必须由调用方通过 WithCritExtension 声明支持。库只核对声明与存在性，不能理解扩展语义；调用方一旦声明支持，就必须在解密后自行执行扩展要求的检查或转换。

## 07. DecryptMessage 的关键头前置校验与多接收者循环

原文件 `jwe/jwe.go` L525-616：
```go
func (dc *decryptContext) DecryptMessage(buf []byte) ([]byte, error) {
	msg, err := parseJSONOrCompact(buf, true, dc.maxRecipients)
	if err != nil {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to parse buffer: %w`, err)
	}

	// Validate the "crit" header per RFC 7516 Section 4.1.13. The check
	// runs against the protected header only — RFC says "crit" MUST live
	// there — and short-circuits before any key-decrypt or content-decrypt
	// work happens.
	if dc.critValidation {
		if err := validateCritical(msg.protectedHeaders, dc.criticalExtensions); err != nil {
			return nil, err
		}
	}

	// Clone the shared (top-level) protected header as our working copy.
	// We deliberately do NOT merge msg.unprotectedHeaders (the shared,
	// top-level *unprotected* header) here: it is never covered by the
	// AEAD tag, so it must not contribute algorithm parameters.
	//
	// Per-recipient unprotected headers are a separate case — RFC 7516
	// §5.3 explicitly permits them to carry recipient-specific algorithm
	// parameters (alg, epk, p2s, p2c, iv, tag, apu, apv, …), and
	// decryptContent merges recipient.Headers() onto this base below.
	// That merge is bounded by WithMaxRecipients and, for PBES2, by
	// WithMaxPBES2Count (applied per recipient).
	h, err := msg.protectedHeaders.Clone()
	if err != nil {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to copy protected headers: %w`, err)
	}

	var aad []byte
	if aadContainer := msg.authenticatedData; aadContainer != nil {
		aad = base64.Encode(aadContainer)
	}

	var computedAad []byte
	if len(msg.rawProtectedHeaders) > 0 {
		computedAad = msg.rawProtectedHeaders
	} else {
		// this is probably not required once msg.Decrypt is deprecated
		var err error
		computedAad, err = msg.protectedHeaders.Encode()
		if err != nil {
			return nil, fmt.Errorf(`jwe.Decrypt: failed to encode protected headers: %w`, err)
		}
	}

	// for each recipient, attempt to match the key providers
	// if we have no recipients, pretend like we only have one
	recipients := msg.recipients
	if len(recipients) == 0 {
		r := NewRecipient()
		if err := r.SetHeaders(msg.protectedHeaders); err != nil {
			return nil, fmt.Errorf(`jwe.Decrypt: failed to set headers to recipient: %w`, err)
		}
		recipients = append(recipients, r)
	}

	errs := make([]error, 0, len(recipients))
	for _, recipient := range recipients {
		// Honor caller's deadline between recipients. Without this
		// check, a hostile JWE with many recipients keeps the loop
		// running long after the deadline. Symmetric with the
		// per-keyProvider and per-(alg,key) checks in tryRecipient.
		if err := dc.ctx.Err(); err != nil {
			return nil, makeDecryptError(`%w`, err)
		}

		decrypted, err := dc.tryRecipient(msg, recipient, h, aad, computedAad)
		if err != nil {
			errs = append(errs, makeRecipientError(err))
			continue
		}
		if dc.decryptedRecipient != nil {
			*dc.decryptedRecipient = recipient
		}
		if dc.dst != nil {
			*dc.dst = *msg
			dc.dst.rawProtectedHeaders = nil
			dc.dst.storeProtectedHeaders = false
		}
		return decrypted, nil
	}
	// Bound the joined-error count so a hostile JWE with many recipients
	// can't produce an unbounded error string. R×K errors at default
	// MaxRecipients=100 with a multi-key keyset can otherwise grow into
	// a log-spam vector. Keep the first decryptErrorJoinCap entries
	// verbatim and replace the rest with a single "... and N more" sentinel.
	return nil, fmt.Errorf(`jwe.Decrypt: failed to decrypt any of the recipients: %w`, joinDecryptErrors(errs))
}
```

DecryptMessage 解析消息后，在任何密钥解密或内容解密前先校验受保护头的 crit；它故意不把共享未保护头顶层合并进工作头，因为该头不受 AEAD 标签保护。它保存原始占位受保护头作为 AAD，按接收者逐个尝试并检查上下文取消；成功后写回使用的接收者与消息输出，全部失败时聚合错误且由调用方限制数量。

## 08. tryRecipient 的三级尝试与截止时间检查

原文件 `jwe/jwe.go` L635-693：
```go
func (dc *decryptContext) tryRecipient(msg *Message, recipient Recipient, protectedHeaders Headers, aad, computedAad []byte) ([]byte, error) {
	var tried int
	var attemptErrors []error
	for i, kp := range dc.keyProviders {
		// Honor caller's deadline between key providers.
		if err := dc.ctx.Err(); err != nil {
			return nil, err
		}

		var sink algKeySink
		fetchErr := kp.FetchKeys(dc.ctx, &sink, recipient, msg)
		if err := dc.ctx.Err(); err != nil {
			return nil, err
		}
		if fetchErr != nil {
			attemptErrors = append(attemptErrors, fmt.Errorf(`key provider %d failed: %w`, i, fetchErr))
			continue
		}

		for _, pair := range sink.list {
			// Honor caller's deadline between (alg,key) pairs.
			// Under WithRequireKid(false) + a large keyset, this
			// inner loop is the dominant cost — checking ctx
			// between attempts caps the post-deadline crypto
			// work at one operation.
			if err := dc.ctx.Err(); err != nil {
				return nil, err
			}

			tried++
			// alg is converted here because pair.alg is of type jwa.KeyAlgorithm.
			// this may seem ugly, but we're trying to avoid declaring separate
			// structs for `alg jwa.KeyEncryptionAlgorithm` and `alg jwa.SignatureAlgorithm`
			//nolint:forcetypeassert
			alg := pair.alg.(jwa.KeyEncryptionAlgorithm)
			key := pair.key

			decrypted, err := dc.decryptContent(msg, alg, key, recipient, protectedHeaders, aad, computedAad)
			if err != nil {
				attemptErrors = append(attemptErrors, err)
				continue
			}

			if dc.keyUsed != nil {
				*dc.keyUsed = key
			}
			return decrypted, nil
		}
	}
	// Preserve provider and per-key attempt errors via errors.Join so each constituent
	// remains reachable through errors.Is / errors.As on the outer error.
	// Cap the count so a hostile JWE with many keys per provider can't
	// produce unbounded error text. Top-level "jwe.Decrypt:" prefix is
	// added by the caller (Decrypt) via makeDecryptError.
	if err := joinDecryptErrors(attemptErrors); err != nil {
		return nil, fmt.Errorf(`tried %d keys, but failed to match any of the keys with recipient: %w`, tried, err)
	}
	return nil, fmt.Errorf(`tried %d keys, but failed to match any of the keys with recipient`, tried)
}
```

尝试顺序为密钥提供器、提供器产出的算法密钥对、每次实际解密，同时在提供器之间和密钥对之间检查上下文截止时间，使过期后额外密码运算至多再进行一次。每个提供器或密钥对的失败会被收集，若全部失败则聚合返回并带上尝试过的密钥数量。成功时记录使用的密钥并返回明文。

## 09. decryptContent 的 alg 混淆阻断

原文件 `jwe/jwe.go` L695-758：
```go
func (dc *decryptContext) decryptContent(msg *Message, alg jwa.KeyEncryptionAlgorithm, key any, recipient Recipient, protectedHeaders Headers, aad, computedAad []byte) ([]byte, error) {
	if isKeyAlgorithmDisabled(alg) {
		return nil, decryptError{fmt.Errorf(`jwe.Decrypt: key encryption algorithm %q is disabled by jwe.WithDisabledKeyAlgorithms`, alg)}
	}
	if jwkKey, ok := key.(jwk.Key); ok {
		raw, err := jwk.Export[any](jwkKey)
		if err != nil {
			return nil, fmt.Errorf(`failed to retrieve raw key from %T: %w`, key, err)
		}
		key = raw
	}

	ce, ok := msg.protectedHeaders.ContentEncryption()
	if !ok {
		return nil, decryptError{fmt.Errorf(`jwe.Decrypt: %w`, MissingContentEncryptionError{})}
	}

	// RFC 7516 §7.2.1 requires header parameter names to be disjoint
	// across the protected, shared-unprotected, and per-recipient
	// header locations. For "alg" specifically, allowing protected
	// and per-recipient headers to declare conflicting values is an
	// algorithm-confusion vector: an attacker who can rewrite the
	// per-recipient (unprotected) location can claim a different alg
	// than the integrity-protected one, and the alg-match loop below
	// would silently break on whichever it sees first.
	//
	// Compact-form JWE legitimately has the same alg value in both
	// places — parseCompact synthesizes a per-recipient header by
	// cloning the protected header (minus enc), so a strict-disjoint
	// check would reject every compact JWE. We therefore allow the
	// duplication when the values agree, and reject only when they
	// disagree. The shared unprotected header is ignored elsewhere
	// in this function (see comment at the top) and so does not
	// participate here either.
	if rh := recipient.Headers(); rh != nil {
		if recipAlg, recipHas := rh.Algorithm(); recipHas {
			if protectedAlg, protectedHas := protectedHeaders.Algorithm(); protectedHas && protectedAlg != recipAlg {
				return nil, decryptError{fmt.Errorf(`jwe.Decrypt: malformed JWE — "alg" header value differs between protected (%q) and per-recipient (%q) headers (RFC 7516 §7.2.1)`, protectedAlg, recipAlg)}
			}
		}
	}

	// The "alg" header can be in either protected or per-recipient
	// headers. With disjointness enforced above, only one location can
	// have it, so iteration order does not affect security; we keep
	// per-recipient first to match the historical preference for
	// recipient-specific algs in multi-recipient JWE.
	var algMatched bool
	for _, hdr := range []Headers{recipient.Headers(), protectedHeaders} {
		v, ok := hdr.Algorithm()
		if !ok {
			continue
		}

		if v == alg {
			algMatched = true
			break
		}
		// if we found something but didn't match, it's a failure
		return nil, decryptError{fmt.Errorf(`jwe.Decrypt: %w`, AlgorithmMismatchError{Expected: alg, Got: v})}
	}
	if !algMatched {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to find "alg" header in either protected or per-recipient headers`)
	}
```

内容解密先再次检查算法是否被禁用，并导出 jwk.Key 为原始密钥，随后要求受保护头存在 enc。为防止不受保护接收者头改写 alg 造成算法混淆，它比较受保护头与接收者头中的 alg：不一致立即拒绝，紧凑格式克隆导致的相同重复被允许。接着只在两处头中匹配实际尝试的算法，找不到或值不同都拒绝。

## 10. 头部合并、解密、仅受保护 zip 解压与 CEK 暴露时机

原文件 `jwe/jwe.go` L760-827：
```go
	// Merge protected and per-recipient headers for algorithm-specific param extraction.
	// When recipient headers are empty (common in compact format), skip the
	// expensive Clone+Merge and use protected headers directly.
	var h2 Headers
	recipientHdrs := recipient.Headers()
	if iz, ok := recipientHdrs.(isZeroer); ok && iz.isZero() {
		h2 = protectedHeaders
	} else {
		var err error
		h2, err = protectedHeaders.Clone()
		if err != nil {
			return nil, fmt.Errorf(`jwe.Decrypt: failed to copy headers (1): %w`, err)
		}
		h2, err = h2.Merge(recipientHdrs)
		if err != nil {
			return nil, fmt.Errorf(`jwe.Decrypt: failed to merge headers: %w`, err)
		}
	}

	// Create content cipher (needed by RSA-1.5 for key size, and for content decryption)
	contentCipher, err := jwebb.CreateContentCipher(ce.String())
	if err != nil {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to create content cipher: %w`, err)
	}

	// Decrypt the CEK using per-family dispatch.
	// Each function extracts its own algorithm-specific params from merged headers.
	cekCtx := &decryptCEKContext{
		maxPBES2Count: dc.maxPBES2Count,
		minPBES2Count: dc.minPBES2Count,
		ctalg:         ce,
		contentCipher: contentCipher,
	}
	cek, err := decryptCEK(alg, key, msg, recipient, h2, cekCtx)
	if err != nil {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to decrypt key: %w`, err)
	}

	// Decrypt the payload. When an external aad is present we must NOT
	// append into computedAad's backing array: computedAad aliases
	// msg.rawProtectedHeaders, and appending would mutate bytes past
	// its length in storage still referenced by the Message.
	computedAadFull := concatAAD(computedAad, aad)

	plaintext, err := contentCipher.Decrypt(cek, msg.initializationVector, msg.cipherText, msg.tag, computedAadFull)
	if err != nil {
		return nil, fmt.Errorf(`jwe.Decrypt: failed to decrypt payload: %w`, err)
	}

	// Read compression only from the protected header. The "zip" header in
	// the unprotected/per-recipient header is not covered by the AEAD, so
	// honoring it would let an attacker flip post-decryption decompression.
	if v, ok := protectedHeaders.Compression(); ok && v == jwa.Deflate() {
		buf, err := uncompress(plaintext, dc.maxDecompressBufferSize)
		if err != nil {
			return nil, fmt.Errorf(`jwe.Decrypt: failed to uncompress payload: %w`, err)
		}
		plaintext = buf
	}

	// Expose the CEK only after the content cipher has authenticated it.
	// Writing earlier would hand the caller an unverified CEK on AEAD
	// failure (JWE-021).
	if dc.cek != nil {
		*dc.cek = cek
	}

	return plaintext, nil
```

算法参数提取前把受保护头与接收者头合并，合并后创建内容密码并分发解密 CEK，再用受保护头原始字节加外部 AAD 解密载荷。压缩解压只读取受保护头中的 zip，因为未保护头的 zip 没有认证覆盖。CEK 只在内容密码认证成功后才暴露给调用方，避免认证失败时返回未经验证的 CEK。

## 11. 加密上下文默认 A256GCM 与选项收集

原文件 `jwe/jwe.go` L844-918：
```go
func allocEncryptContext() *encryptContext {
	return &encryptContext{
		calg:        jwa.A256GCM(),
		compression: jwa.NoCompress(),
		format:      fmtCompact,
	}
}

func freeEncryptContext(ec *encryptContext) *encryptContext {
	ec.calg = jwa.A256GCM()
	ec.compression = jwa.NoCompress()
	ec.format = fmtCompact
	ec.pbes2Count = 0
	ec.authenticatedData = nil
	ec.builders = ec.builders[:0]
	ec.protected = nil
	ec.builderBuf[0] = recipientBuilder{}
	return ec
}

func (ec *encryptContext) ProcessOptions(options []EncryptOption) error {
	ec.pbes2Count = int(pbes2Count.Load())
	var mergeProtected bool
	var useRawCEK bool
	for _, opt := range options {
		switch opt.Ident() {
		case identPBES2Count{}:
			v := option.MustGet[int](opt)
			if v > 0 {
				ec.pbes2Count = v
			}
		case identKey{}:
			wk := option.MustGet[*withKey](opt)
			v, ok := wk.alg.(jwa.KeyEncryptionAlgorithm)
			if !ok {
				return fmt.Errorf("jwe.encrypt: WithKey() option must be specified using jwa.KeyEncryptionAlgorithm (got %T)", wk.alg)
			}
			if err := validateAlgorithmForKey(v, wk.key); err != nil {
				return fmt.Errorf("jwe.WithKey: %w", err)
			}
			if jwebb.IsDirectCEK(v.String()) {
				useRawCEK = true
			}
			var rb *recipientBuilder
			if len(ec.builders) == 0 {
				rb = &ec.builderBuf[0]
			} else {
				rb = &recipientBuilder{}
			}
			rb.alg = v
			rb.key = wk.key
			rb.headers = wk.headers
			ec.builders = append(ec.builders, rb)
		case identContentEncryptionAlgorithm{}:
			ec.calg = option.MustGet[jwa.ContentEncryptionAlgorithm](opt)
		case identCompress{}:
			ec.compression = option.MustGet[jwa.CompressionAlgorithm](opt)
		case identAuthenticateData{}:
			ec.authenticatedData = option.MustGet[[]byte](opt)
		case identMergeProtectedHeaders{}:
			mergeProtected = option.MustGet[bool](opt)
		case identProtectedHeaders{}:
			hdrs := option.MustGet[Headers](opt)
			if !mergeProtected || ec.protected == nil {
				ec.protected = hdrs
			} else {
				merged, err := ec.protected.Merge(hdrs)
				if err != nil {
					return fmt.Errorf(`failed to merge headers: %w`, err)
				}
				ec.protected = merged
			}
		case identSerialization{}:
			ec.format = option.MustGet[int](opt)
		}
```

加密上下文默认使用 A256GCM、无压缩、紧凑格式；ProcessOptions 逐项处理 PBES2 迭代数、WithKey 算法与密钥校验、内容算法、压缩、外部认证数据、受保护头合并方式与序列化格式。每次 WithKey 会追加一个接收者构建器并记录是否使用直接 CEK 模式；mergeProtected 控制重复传入受保护头时是替换还是合并。

## 12. 加密选项的组合约束

原文件 `jwe/jwe.go` L919-942：
```go
	}

	// We need to have at least one builder
	switch l := len(ec.builders); {
	case l == 0:
		return fmt.Errorf(`no encrypters available. Specify an algorithm and a key using jwe.WithKey()`)
	case l > 1:
		if ec.format == fmtCompact {
			return fmt.Errorf(`cannot use compact serialization when multiple recipients exist (check the number of WithKey() argument, or use WithJSON())`)
		}
	}

	if len(ec.authenticatedData) > 0 && ec.format == fmtCompact {
		return fmt.Errorf(`cannot use compact serialization with external authenticated data (use WithJSON())`)
	}

	if useRawCEK {
		if len(ec.builders) != 1 {
			return fmt.Errorf(`multiple recipients for ECDH-ES/DIRECT mode are not supported`)
		}
	}

	return nil
}
```

加密选项处理末尾执行四类组合检查：至少一个接收者构建器；多接收者时必须使用 JSON 序列化；紧凑格式不能携带外部认证数据；存在 DIRECT 或裸 ECDH-ES 等直接 CEK 模式时只能有一个接收者。这些组合条件避免多个接收者对同一 CEK 的直接派生产生语义冲突，也避免紧凑格式无处承载外部 AAD 或接收者头。

## 13. EncryptMessage 的 CEK 生成与直接模式覆盖

原文件 `jwe/jwe.go` L1009-1072：
```go
func (ec *encryptContext) EncryptMessage(payload []byte, cek []byte) ([]byte, error) {
	// Get protected headers from pool and copy contents from context.
	// We use the concrete *stdHeaders type to enable lock-free field
	// access since pool-obtained headers are not shared.
	protected, _ := headerPool.Get().(*stdHeaders)
	if userSupplied := ec.protected; userSupplied != nil {
		ec.protected = nil // Clear from context
		if src, ok := userSupplied.(*stdHeaders); ok {
			src.copyNoLock(protected)
		} else {
			if err := userSupplied.Copy(protected); err != nil {
				return nil, fmt.Errorf(`failed to copy protected headers: %w`, err)
			}
		}
	}

	// There is exactly one content encrypter.
	contentcrypt, err := content_crypt.NewGeneric(ec.calg)
	if err != nil {
		return nil, fmt.Errorf(`failed to create AES encrypter: %w`, err)
	}

	// Generate CEK if not provided
	if len(cek) <= 0 {
		bk, err := keygen.Random(contentcrypt.KeySize())
		if err != nil {
			return nil, fmt.Errorf(`failed to generate key: %w`, err)
		}
		cek = bk.Bytes()
	}

	var useRawCEK bool
	for _, builder := range ec.builders {
		if jwebb.IsDirectCEK(builder.alg.String()) {
			useRawCEK = true
			break
		}
	}

	lbuilders := len(ec.builders)
	recipients := recipientSlicePool.GetCapacity(lbuilders)
	defer recipientSlicePool.Put(recipients)

	for i, builder := range ec.builders {
		builder.pbes2Count = ec.pbes2Count
		r := recipientPool.Get()
		defer recipientPool.Put(r)

		rawCEK, err := builder.Build(r, cek, ec.calg)
		if err != nil {
			return nil, fmt.Errorf(`failed to create recipient #%d: %w`, i, err)
		}
		recipients = append(recipients, r)

		// Kinda feels weird, but if useRawCEK == true, we asserted earlier
		// that len(builders) == 1, so this is OK
		if useRawCEK {
			cek = rawCEK
		}
	}

	if len(cek) != contentcrypt.KeySize() {
		return nil, fmt.Errorf(`content encryption key length %d does not match enc %q (expected %d bytes)`, len(cek), ec.calg.String(), contentcrypt.KeySize())
	}
```

加密入口先从池复制受保护头并创建内容密码；若调用方未提供 CEK，则按内容算法所需长度随机生成。随后检查是否存在直接 CEK 算法的构建器，并在接收者循环中把对应构建器返回的 rawCEK 覆盖当前 CEK。循环结束后校验 CEK 长度必须与 enc 要求一致，否则在写入 enc 和加密载荷前失败。

## 14. 头部写入、压缩、序列化合并与 AEAD 加密

原文件 `jwe/jwe.go` L1074-1176：
```go
	if err := protected.setNoLock(ContentEncryptionKey, ec.calg); err != nil {
		return nil, fmt.Errorf(`failed to set "enc" in protected header: %w`, err)
	}

	if ec.compression != jwa.NoCompress() {
		payload, err = compress(payload)
		if err != nil {
			return nil, fmt.Errorf(`failed to compress payload before encryption: %w`, err)
		}
		if err := protected.setNoLock(CompressionKey, ec.compression); err != nil {
			return nil, fmt.Errorf(`failed to set "zip" in protected header: %w`, err)
		}
	}

	// fmtCompact does not have per-recipient headers, nor a "header" field.
	// In this mode, we're going to have to merge everything to the protected
	// header.
	if ec.format == fmtCompact {
		// We have already established that the number of builders is 1 in
		// ec.ProcessOptions(). But we're going to be pedantic
		if lbuilders != 1 {
			return nil, fmt.Errorf(`internal error: expected exactly one recipient builder (got %d)`, lbuilders)
		}

		// when we're using compact format, we can safely merge per-recipient
		// headers into the protected header in-place (we own it from pool).
		// Fast path: both are *stdHeaders owned exclusively, skip Keys/Field/Set overhead.
		if src, ok := recipients[0].Headers().(*stdHeaders); ok {
			src.mergeIntoNoLock(protected)
		} else if err := recipients[0].Headers().Copy(protected); err != nil {
			return nil, fmt.Errorf(`failed to merge protected headers for compact serialization: %w`, err)
		}
	} else {
		// If it got here, it's JSON (could be pretty mode, too).
		if lbuilders == 1 {
			// If it got here, then we're doing flattened JSON serialization.
			// In this mode, we should merge per-recipient headers into the protected header,
			// but we also need to make sure that the "header" field is reset so that
			// it does not contain the same fields as the protected header.
			merged, err := protected.Merge(recipients[0].Headers())
			if err != nil {
				return nil, fmt.Errorf(`failed to merge protected headers for flattenend JSON format: %w`, err)
			}
			protected, _ = merged.(*stdHeaders)

			if err := recipients[0].SetHeaders(NewHeaders()); err != nil {
				return nil, fmt.Errorf(`failed to clear per-recipient headers after merging: %w`, err)
			}
		}
	}

	protectedAAD, err := protected.Encode()
	if err != nil {
		return nil, fmt.Errorf(`failed to base64 encode protected headers: %w`, err)
	}

	contentAAD := concatAAD(protectedAAD, base64.Encode(ec.authenticatedData))
	iv, ciphertext, tag, err := contentcrypt.Encrypt(cek, payload, contentAAD)
	if err != nil {
		return nil, fmt.Errorf(`failed to encrypt payload: %w`, err)
	}

	// For compact format, bypass Message construction entirely.
	// The protected header is already fully merged (per-recipient headers
	// were copied into protected above), so we can build the compact
	// serialization directly from the raw parts.
	if ec.format == fmtCompact {
		return jwebb.JoinCompact(base64.DefaultEncoder(), protectedAAD, recipients[0].EncryptedKey(), iv, ciphertext, tag), nil
	}

	msg := msgPool.Get()
	defer msgPool.Put(msg)

	if err := msg.Set(CipherTextKey, ciphertext); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, CipherTextKey, err)
	}
	if err := msg.Set(InitializationVectorKey, iv); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, InitializationVectorKey, err)
	}
	if err := msg.Set(ProtectedHeadersKey, protected); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, ProtectedHeadersKey, err)
	}
	if err := msg.Set(RecipientsKey, recipients); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, RecipientsKey, err)
	}
	if err := msg.Set(TagKey, tag); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, TagKey, err)
	}
	if len(ec.authenticatedData) > 0 {
		if err := msg.Set(AuthenticatedDataKey, ec.authenticatedData); err != nil {
			return nil, fmt.Errorf(`failed to set %s: %w`, AuthenticatedDataKey, err)
		}
	}

	switch ec.format {
	case fmtJSON:
		return json.Marshal(msg)
	case fmtJSONPretty:
		return json.MarshalIndent(msg, "", "  ")
	default:
		return nil, fmt.Errorf(`invalid serialization`)
	}
}
```

设置 enc 后，若启用压缩则压缩载荷并写入 zip；紧凑格式把接收者头合并进受保护头，扁平 JSON 在单接收者时同样合并并清空接收者头。随后编码受保护头作为 AAD，拼接外部 AAD 并执行内容加密，再按格式输出紧凑串或 JSON。JSON 输出会写入密文、IV、受保护头、接收者、标签及可选外部 AAD。

## 15. JSON 与紧凑格式的路由及接收者上限

原文件 `jwe/jwe.go` L1248-1271：
```go
func parseJSONOrCompact(buf []byte, storeProtectedHeaders bool, maxR int) (*Message, error) {
	buf = bytes.TrimSpace(buf)
	if len(buf) == 0 {
		return nil, makeParseError(`jwe.Parse`, `empty buffer`)
	}

	var msg *Message
	var err error
	if buf[0] == tokens.OpenCurlyBracket {
		msg, err = parseJSON(buf, storeProtectedHeaders)
	} else {
		msg, err = parseCompact(buf, storeProtectedHeaders)
	}

	if err != nil {
		return nil, makeParseError(`jwe.Parse`, `%w`, err)
	}

	if maxR > 0 && len(msg.recipients) > maxR {
		return nil, makeParseError(`jwe.Parse`, `too many recipients in JWE message (%d > %d)`, len(msg.recipients), maxR)
	}

	return msg, nil
}
```

parseJSONOrCompact 先去除首尾空白，空缓冲报错；首字节为左花括号则按 JSON 解析，否则按紧凑格式解析。解析完成后统一检查接收者数量是否超过上限，超过则报错。路由只看首字节，不先验证整体结构；真正字段与格式合法性由后续解析器和字段校验负责。

## 16. 紧凑 JWE 的五段切分与保护头保存

原文件 `jwe/jwe.go` L1308-1374：
```go
func parseCompact(buf []byte, storeProtectedHeaders bool) (*Message, error) {
	var parts [5][]byte
	var ok bool

	for i := range 4 {
		parts[i], buf, ok = bytes.Cut(buf, []byte{tokens.Period})
		if !ok {
			return nil, fmt.Errorf(`compact JWE format must have five parts (%d)`, i+1)
		}
	}
	// Validate that the last part does not contain more dots
	if bytes.ContainsRune(buf, tokens.Period) {
		return nil, errors.New(`compact JWE format must have five parts, not more`)
	}
	parts[4] = buf

	hdrbuf, err := base64.Decode(parts[0])
	if err != nil {
		return nil, fmt.Errorf(`failed to parse first part of compact form: %w`, err)
	}

	protected := NewHeaders()
	if err := json.Unmarshal(hdrbuf, protected); err != nil {
		return nil, fmt.Errorf(`failed to parse header JSON: %w`, err)
	}

	ivbuf, err := base64.Decode(parts[2])
	if err != nil {
		return nil, fmt.Errorf(`failed to base64 decode iv: %w`, err)
	}

	ctbuf, err := base64.Decode(parts[3])
	if err != nil {
		return nil, fmt.Errorf(`failed to base64 decode content: %w`, err)
	}

	tagbuf, err := base64.Decode(parts[4])
	if err != nil {
		return nil, fmt.Errorf(`failed to base64 decode tag: %w`, err)
	}

	m := NewMessage()
	if err := m.Set(CipherTextKey, ctbuf); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, CipherTextKey, err)
	}
	if err := m.Set(InitializationVectorKey, ivbuf); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, InitializationVectorKey, err)
	}
	if err := m.Set(ProtectedHeadersKey, protected); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, ProtectedHeadersKey, err)
	}

	if err := m.makeDummyRecipient(string(parts[1]), protected); err != nil {
		return nil, fmt.Errorf(`failed to setup recipient: %w`, err)
	}

	if err := m.Set(TagKey, tagbuf); err != nil {
		return nil, fmt.Errorf(`failed to set %s: %w`, TagKey, err)
	}

	if storeProtectedHeaders {
		// This is later used for decryption.
		m.rawProtectedHeaders = parts[0]
	}

	return m, nil
}
```

紧凑解析要求恰好五个由句点分隔的段，最后一段不能再包含句点；随后解码受保护头 JSON、IV、密文和标签，构造带虚拟接收者的消息，虚拟接收者头由受保护头复制而来。需要保存原始受保护头时还会记录第一段的原始 base64 文本，供解密时作为认证数据，避免重新序列化引入字节差异。

## 17. decryptCEK 的直接模式空加密密钥约束

原文件 `jwe/decrypt.go` L27-78：
```go
func decryptCEK(alg jwa.KeyEncryptionAlgorithm, key any, msg *Message, recipient Recipient, headers Headers, ctx *decryptCEKContext) ([]byte, error) {
	algStr := alg.String()
	recipientKey := recipient.EncryptedKey()

	// Direct-mode key management (RFC 7518 §4.5 "dir", §4.6 bare ECDH-ES, and
	// direct ML-KEM) derives the CEK without an encrypted key, so the JWE
	// Encrypted Key must be the empty octet sequence. Enforce this here, before
	// the KeyDecrypter branch, so a tampered message carrying a stray
	// encrypted_key is rejected on every path -- including caller-supplied
	// custom decrypters. IsMLKEMDirect consults a runtime registry that is
	// empty unless the ML-KEM companion module is imported, so this clause is a
	// no-op in builds without ML-KEM.
	directMode := jwebb.IsDirect(algStr) || jwebb.IsMLKEMDirect(algStr)
	if !directMode && jwebb.IsECDHES(algStr) {
		// ECDH-ES+A*KW (keywrap == true) legitimately carries an encrypted_key;
		// only bare ECDH-ES is direct. Reuse the same helper the ECDH-ES path
		// uses to determine keywrap.
		if _, _, keywrap, err := jwebb.KeyEncryptionECDHESKeySize(algStr, ctx.ctalg.String()); err == nil {
			directMode = !keywrap
		}
	}
	if directMode && len(recipientKey) != 0 {
		return nil, fmt.Errorf(`jwe: decrypt key: %q requires an empty encrypted_key`, algStr)
	}

	if kd, ok := key.(KeyDecrypter); ok {
		return kd.DecryptKey(alg, recipientKey, recipient, msg)
	}

	switch {
	case jwebb.IsDirect(algStr):
		return decryptKeyDirect(recipientKey, algStr, key)
	case jwebb.IsPBES2(algStr):
		return decryptKeyPBES2(recipientKey, algStr, key, headers, ctx.maxPBES2Count, ctx.minPBES2Count)
	case jwebb.IsAESGCMKW(algStr):
		return decryptKeyAESGCMKW(recipientKey, algStr, key, headers)
	case jwebb.IsECDHES(algStr):
		return decryptKeyECDHES(recipientKey, algStr, ctx.ctalg, key, headers)
	case jwebb.IsMLKEM(algStr):
		return decryptKeyMLKEM(recipientKey, algStr, ctx.ctalg, key, headers)
	case jwebb.IsHPKE(algStr):
		return decryptKeyHPKE(recipientKey, algStr, ctx.ctalg, key, headers)
	case jwebb.IsRSA15(algStr):
		return decryptKeyRSA15(recipientKey, algStr, key, ctx.contentCipher)
	case jwebb.IsRSAOAEP(algStr):
		return decryptKeyRSAOAEP(recipientKey, algStr, key)
	case jwebb.IsAESKW(algStr):
		return decryptKeyAESKW(recipientKey, algStr, key)
	default:
		return nil, fmt.Errorf(`jwe: decrypt key: unsupported algorithm (%s)`, algStr)
	}
}
```

decryptCEK 在进入自定义 KeyDecrypter 分支之前先判定直接模式，包括 dir、直接 ML-KEM、以及非 keywrap 的裸 ECDH-ES；这些模式要求 encrypted_key 必须为空，否则即使调用方提供自定义解密器也会被拒绝。通过后若密钥实现自定义解密器则交由其处理，否则按算法族分派到 PBES2、AESGCMKW、ECDH-ES、ML-KEM、HPKE、RSA1_5、RSA-OAEP 或 AESKW。

## 18. PBES2 的 p2c 整数边界与 p2s 硬下限

原文件 `jwe/decrypt.go` L90-167：
```go
func decryptKeyPBES2(recipientKey []byte, alg string, key any, headers Headers, maxCount, minCount int) ([]byte, error) {
	password, err := requireByteKey(key, alg)
	if err != nil {
		return nil, err
	}

	saltV, ok := headers.Field(SaltKey)
	if !ok {
		return nil, fmt.Errorf(`jwe: decrypt key: missing %q field for PBES2`, SaltKey)
	}
	saltB64, ok := saltV.(string)
	if !ok {
		return nil, fmt.Errorf(`jwe: decrypt key: %q field is not a string`, SaltKey)
	}

	countV, ok := headers.Field(CountKey)
	if !ok {
		return nil, fmt.Errorf(`jwe: decrypt key: missing %q field for PBES2`, CountKey)
	}

	// Parse p2c into int64 directly. Float64 cannot represent integers
	// above 2^53 exactly; comparing a parsed value against a high
	// MaxPBES2Count cap in float-space and then casting via int(...) lets
	// out-of-range values silently round into the accepted range, which
	// would defeat the cap when callers raise it past 2^53. int64 keeps
	// the bound check exact.
	var count int64
	switch v := countV.(type) {
	case float64:
		if math.IsNaN(v) || math.IsInf(v, 0) || math.Trunc(v) != v {
			return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2c' value: not a positive integer (got %v)`, v)
		}
		// Reject values outside int64 range before casting; the cast
		// of an out-of-range float to int is implementation-defined.
		// Use explicit float-domain bounds (2^63 / -2^63) instead of
		// math.MaxInt64 / MinInt64 so the comparison is independent
		// of the platform's int width and the constants do not need
		// implicit conversion.
		const (
			int64MaxAsFloat = float64(1 << 63) // 2^63, the smallest float > MaxInt64
			int64MinAsFloat = -int64MaxAsFloat // -2^63, exact float = MinInt64
		)
		if v >= int64MaxAsFloat || v < int64MinAsFloat {
			return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2c' value: not representable as int64 (got %v)`, v)
		}
		count = int64(v)
	case stdjson.Number:
		c, err := v.Int64()
		if err != nil {
			return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2c' value: %q is not a valid integer: %w`, v.String(), err)
		}
		count = c
	default:
		return nil, fmt.Errorf(`jwe: decrypt key: %q field is not a number`, CountKey)
	}

	if count < int64(minCount) {
		return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2c' value: %d is below WithMinPBES2Count=%d (RFC 7518 §4.8.1.2 floor; loosen via jwe.WithMinPBES2Count)`, count, minCount)
	}
	if count > int64(maxCount) {
		return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2c' value: %d exceeds WithMaxPBES2Count=%d (DoS amplification cap; raise via jwe.WithMaxPBES2Count)`, count, maxCount)
	}

	saltBytes, err := base64.DecodeString(saltB64)
	if err != nil {
		return nil, fmt.Errorf(`jwe: decrypt key: failed to decode 'p2s': %w`, err)
	}

	// RFC 7518 §4.8.1.1 requires the salt input to be at least 8 octets.
	// This is a hard floor and is not loosenable via an option.
	if len(saltBytes) < 8 {
		return nil, fmt.Errorf(`jwe: decrypt key: invalid 'p2s' value: salt is %d octets, RFC 7518 §4.8.1.1 requires at least 8`, len(saltBytes))
	}

	salt := []byte(alg)
	salt = append(salt, byte(0))
	salt = append(salt, saltBytes...)
	return jwebb.KeyDecryptPBES2(recipientKey, recipientKey, alg, password, salt, int(count))
```

PBES2 从合并头读取 p2s 与 p2c，要求均为字符串或数字类型。p2c 直接按 int64 解析并拒绝 NaN、无穷、非整数与超出 int64 范围的浮点值，防止大数舍入绕过上界；随后检查调用级最小与最大迭代数。p2s 必须能 base64 解码且至少 8 字节，这是不可放宽的规范硬下限，最终盐为算法名加零字节再加 p2s。

## 19. ECDH-ES 的 epk、apu、apv 与派生器构造

原文件 `jwe/decrypt.go` L200-249：
```go
func decryptKeyECDHES(recipientKey []byte, alg string, ctalg jwa.ContentEncryptionAlgorithm, key any, headers Headers) ([]byte, error) {
	ctalgStr := ctalg.String()
	derivedAlg, keysize, keywrap, err := jwebb.KeyEncryptionECDHESKeySize(alg, ctalgStr)
	if err != nil {
		return nil, fmt.Errorf(`jwe: decrypt key: failed to determine ECDH-ES key size: %w`, err)
	}

	// RFC 7518 §4.6: for bare ECDH-ES (keywrap == false) the CEK is derived
	// directly and the JWE Encrypted Key must be the empty octet sequence.
	// That invariant is enforced in decryptCEK ahead of the KeyDecrypter
	// branch so it covers every path; ECDH-ES+A*KW legitimately carries an
	// encrypted_key.

	// Extract ephemeral public key from headers
	epkV, ok := headers.Field(EphemeralPublicKeyKey)
	if !ok {
		return nil, fmt.Errorf(`jwe: decrypt key: missing 'epk' field for ECDH-ES`)
	}

	var pubkey any
	switch epk := epkV.(type) {
	case jwk.ECDSAPublicKey:
		pubkey, err = jwk.Export[*ecdsa.PublicKey](epk)
		if err != nil {
			return nil, fmt.Errorf(`jwe: decrypt key: failed to export ECDSA public key: %w`, err)
		}
	case jwk.OKPPublicKey:
		pubkey, err = jwk.Export[any](epk)
		if err != nil {
			return nil, fmt.Errorf(`jwe: decrypt key: failed to export OKP public key: %w`, err)
		}
	default:
		return nil, fmt.Errorf("jwe: decrypt key: unexpected 'epk' type %T for %s", epk, alg)
	}

	var apu, apv []byte
	if v, ok := headers.AgreementPartyUInfo(); ok && len(v) > 0 {
		apu = v
	}
	if v, ok := headers.AgreementPartyVInfo(); ok && len(v) > 0 {
		apv = v
	}

	deriver, err := jwebb.NewECDHESKeyDeriver(key)
	if err != nil {
		return nil, fmt.Errorf(`jwe: decrypt key: %w`, err)
	}

	return jwebb.KeyDecryptECDHESCustom(recipientKey, derivedAlg, apu, apv, deriver, pubkey, keysize, keywrap)
}
```

ECDH-ES 先计算派生算法、密钥长度与是否 keywrap，要求头部存在 epk，并且只接受 ECDSA 公钥或 OKP 公钥两种 JWK 类型，其他类型报错。它读取可选的 apu 与 apv，从本地私钥构造 ECDH 派生器，再结合对端临时公钥完成密钥派生或解包。缺失 epk 或类型不符合都在进入密码学操作前失败。

## 20. RSA1_5 的期望 CEK 长度

原文件 `jwe/decrypt.go` L298-301：
```go
func decryptKeyRSA15(recipientKey []byte, _ string, key any, contentCipher content_crypt.Cipher) ([]byte, error) {
	keysize := contentCipher.KeySize() / 2
	return jwebb.KeyDecryptRSA15(recipientKey, recipientKey, key, keysize)
}
```

RSA1_5 解密把期望密钥长度设为内容密码密钥长度的一半，然后转交给内部密钥解密函数。这个减半逻辑对应 AES-CBC 与 HMAC 组合的 CEK 布局以及 AES-GCM 的标准长度，也解释了为什么 RSA1_5 的兼容路径必须与内容算法绑定而不能独立调用。

## 21. validateAlgorithmForKey 的密钥形状检查与豁免

原文件 `jwe/encrypt.go` L129-186：
```go
func validateAlgorithmForKey(alg jwa.KeyEncryptionAlgorithm, key any) error {
	if key == nil {
		return nil
	}
	// jwk.Key wrappers: defer to dispatch-time kty validation.
	if _, ok := key.(jwk.Key); ok {
		return nil
	}
	// Caller-supplied KeyEncrypter / KeyDecrypter implementations
	// take responsibility for their own key-shape validation. Defer.
	if _, ok := key.(KeyEncrypter); ok {
		return nil
	}
	if _, ok := key.(KeyDecrypter); ok {
		return nil
	}
	// HPKE raw key types implementing the HPKE key interfaces are
	// extension-pluggable; defer.
	if _, ok := key.(jwebb.HPKEKeyEncrypter); ok {
		return nil
	}
	if _, ok := key.(jwebb.HPKEKeyDecrypter); ok {
		return nil
	}

	algStr := alg.String()
	switch {
	case jwebb.IsHPKE(algStr) || jwebb.IsMLKEM(algStr) || jwebb.IsMLKEMDirect(algStr):
		// Extension-pluggable; key shape is the extension's contract.
		return nil
	case jwebb.IsDirect(algStr):
		// "dir" requires a byte slice (the CEK) or a symmetric jwk.
		if _, ok := key.([]byte); !ok {
			return fmt.Errorf(`algorithm %q requires a []byte key (got %T)`, algStr, key)
		}
	case jwebb.IsAESKW(algStr) || jwebb.IsAESGCMKW(algStr) || jwebb.IsPBES2(algStr):
		if _, ok := key.([]byte); !ok {
			return fmt.Errorf(`algorithm %q requires a []byte key (got %T)`, algStr, key)
		}
	case jwebb.IsRSA15(algStr) || jwebb.IsRSAOAEP(algStr):
		switch key.(type) {
		case *rsa.PublicKey, rsa.PublicKey, *rsa.PrivateKey, rsa.PrivateKey:
		default:
			return fmt.Errorf(`algorithm %q requires an RSA key (got %T)`, algStr, key)
		}
	case jwebb.IsECDHES(algStr):
		switch key.(type) {
		case *ecdsa.PublicKey, ecdsa.PublicKey, *ecdsa.PrivateKey, ecdsa.PrivateKey,
			*ecdh.PublicKey, ecdh.PublicKey, *ecdh.PrivateKey, ecdh.PrivateKey:
		default:
			return fmt.Errorf(`algorithm %q requires an ECDSA or ECDH key (got %T)`, algStr, key)
		}
	default:
		// Unknown algorithm family: defer to dispatch.
		return nil
	}
	return nil
}
```

该函数在选项阶段按算法族检查原始密钥形状：dir、AES-KW、AES-GCMKW、PBES2 要求字节切片，RSA 要求 RSA 公私钥，ECDH-ES 要求 ECDSA 或 ECDH 公私钥。对 jwk.Key、自定义加解密器、HPKE 与 ML-KEM 扩展接口、以及未知算法族则直接放行，把形状责任留给后续分派或扩展实现，因此这里不是完整的密钥类型门禁。

## 22. JWE JSON 的受保护头双重解码

原文件 `jwe/message.go` L333-357：
```go
func (m *Message) UnmarshalJSON(buf []byte) error {
	var proxy messageMarshalProxy
	proxy.UnprotectedHeaders = NewHeaders()

	if err := json.Unmarshal(buf, &proxy); err != nil {
		return fmt.Errorf(`failed to unmashal JSON into message: %w`, err)
	}

	// Get the string value
	var protectedHeadersStr string
	if err := json.Unmarshal(proxy.ProtectedHeaders, &protectedHeadersStr); err != nil {
		return fmt.Errorf(`failed to decode protected headers (1): %w`, err)
	}

	// It's now in _quoted_ base64 string. Decode it
	protectedHeadersRaw, err := base64.DecodeString(protectedHeadersStr)
	if err != nil {
		return fmt.Errorf(`failed to base64 decoded protected headers buffer: %w`, err)
	}

	h := NewHeaders()
	if err := json.Unmarshal(protectedHeadersRaw, h); err != nil {
		return fmt.Errorf(`failed to decode protected headers (2): %w`, err)
	}

```

Message 反序列化先把 JSON 读入代理结构，要求 protected 成员是字符串再 base64url 解码得到受保护头 JSON，然后再次反序列化为 Headers。任何一步失败都返回对应阶段的错误。该代理方式把 load 责任放在消息层，同时保留受保护头的原始编码供后续解密路径作为认证数据使用。

## 23. 扁平与通用 JSON 结构、必填密文与原始受保护头

原文件 `jwe/message.go` L360-455：
```go
	if proxy.Headers != nil || len(proxy.EncryptedKey) > 0 {
		recipient := NewRecipient()

		// `"headers"` could be empty. If that's the case, just skip the
		// following unmarshaling step
		if proxy.Headers != nil {
			hdrs := NewHeaders()
			if err := json.Unmarshal(proxy.Headers, hdrs); err != nil {
				return fmt.Errorf(`failed to decode headers field: %w`, err)
			}

			if err := recipient.SetHeaders(hdrs); err != nil {
				return fmt.Errorf(`failed to set new headers: %w`, err)
			}
		}

		if v := proxy.EncryptedKey; len(v) > 0 {
			buf, err := base64.DecodeString(v)
			if err != nil {
				return fmt.Errorf(`failed to decode encrypted key: %w`, err)
			}
			if err := recipient.SetEncryptedKey(buf); err != nil {
				return fmt.Errorf(`failed to set encrypted key: %w`, err)
			}
		}

		m.recipients = append(m.recipients, recipient)
	} else {
		for i, recipientbuf := range proxy.Recipients {
			recipient := NewRecipient()
			if err := json.Unmarshal(recipientbuf, recipient); err != nil {
				return fmt.Errorf(`failed to decode recipient at index %d: %w`, i, err)
			}

			m.recipients = append(m.recipients, recipient)
		}
	}

	if src := proxy.AuthenticatedData; len(src) > 0 {
		v, err := base64.DecodeString(src)
		if err != nil {
			return fmt.Errorf(`failed to decode "aad": %w`, err)
		}
		m.authenticatedData = v
	}

	// RFC 7516 §7.2 requires a ciphertext member, but AES-GCM may produce
	// empty ciphertext for empty plaintext. Distinguish an empty string
	// from an absent or null member. IV and tag must remain non-empty.
	if proxy.CipherText == nil {
		return fmt.Errorf(`missing or null "ciphertext" field`)
	}
	ctbuf, err := base64.DecodeString(*proxy.CipherText)
	if err != nil {
		return fmt.Errorf(`failed to decode "ciphertext": %w`, err)
	}
	m.cipherText = ctbuf

	if len(proxy.InitializationVector) == 0 {
		return fmt.Errorf(`missing or empty "iv" field`)
	}
	ivbuf, err := base64.DecodeString(proxy.InitializationVector)
	if err != nil {
		return fmt.Errorf(`failed to decode "iv": %w`, err)
	}
	m.initializationVector = ivbuf

	if len(proxy.Tag) == 0 {
		return fmt.Errorf(`missing or empty "tag" field`)
	}
	tagbuf, err := base64.DecodeString(proxy.Tag)
	if err != nil {
		return fmt.Errorf(`failed to decode "tag": %w`, err)
	}
	m.tag = tagbuf

	m.protectedHeaders = h
	if m.storeProtectedHeaders {
		// this is later used for decryption
		m.rawProtectedHeaders = base64.Encode(protectedHeadersRaw)
	}

	if iz, ok := proxy.UnprotectedHeaders.(isZeroer); ok {
		if !iz.isZero() {
			m.unprotectedHeaders = proxy.UnprotectedHeaders
		}
	}

	if len(m.recipients) == 0 {
		if err := m.makeDummyRecipient(proxy.EncryptedKey, m.protectedHeaders); err != nil {
			return fmt.Errorf(`failed to setup recipient: %w`, err)
		}
	}

	return nil
}
```

若存在 header 或非空 encrypted_key，消息按扁平结构构造单个接收者；否则遍历 recipients 数组。aad 若存在则解码为外部认证数据。ciphertext 成员必须存在且非 null 但允许空串，iv 与 tag 必须非空；受保护头若开启保存则记录重新编码后的原始 base64 文本。无接收者时会基于受保护头与 encrypted_key 合成虚拟接收者。

## 24. Compact 合并头部并限制单接收者

原文件 `jwe/message.go` L491-546：
```go
func Compact(m *Message, _ ...CompactOption) ([]byte, error) {
	if len(m.recipients) != 1 {
		return nil, fmt.Errorf(`wrong number of recipients for compact serialization`)
	}

	recipient := m.recipients[0]

	// The protected header must be a merge between the message-wide
	// protected header AND the recipient header

	// There's something wrong if m.protectedHeaders is nil, but
	// it could happen
	if m.protectedHeaders == nil {
		return nil, fmt.Errorf(`invalid protected header`)
	}

	hcopy, err := m.protectedHeaders.Clone()
	if err != nil {
		return nil, fmt.Errorf(`failed to copy protected header: %w`, err)
	}
	hcopy, err = hcopy.Merge(m.unprotectedHeaders)
	if err != nil {
		return nil, fmt.Errorf(`failed to merge unprotected header: %w`, err)
	}
	hcopy, err = hcopy.Merge(recipient.Headers())
	if err != nil {
		return nil, fmt.Errorf(`failed to merge recipient header: %w`, err)
	}

	protected, err := hcopy.Encode()
	if err != nil {
		return nil, fmt.Errorf(`failed to encode header: %w`, err)
	}

	encryptedKey := base64.Encode(recipient.EncryptedKey())
	iv := base64.Encode(m.initializationVector)
	cipher := base64.Encode(m.cipherText)
	tag := base64.Encode(m.tag)

	buf := pool.BytesBuffer().Get()
	defer pool.BytesBuffer().Put(buf)

	buf.Grow(len(protected) + len(encryptedKey) + len(iv) + len(cipher) + len(tag) + 4)
	buf.Write(protected)
	buf.WriteByte(tokens.Period)
	buf.Write(encryptedKey)
	buf.WriteByte(tokens.Period)
	buf.Write(iv)
	buf.WriteByte(tokens.Period)
	buf.Write(cipher)
	buf.WriteByte(tokens.Period)
	buf.Write(tag)

	result := bytes.Clone(buf.Bytes())
	return result, nil
}
```

Compact 要求消息恰好有一个接收者，随后把受保护头、未保护头和接收者头依次合并编码为最终 protected 段，再编码加密密钥、IV、密文与标签并拼接五段。由于紧凑格式只能表达一个受保护头，合并会把未保护头信息带入 protected 段；调用方若使用该函数应明确哪些头本来不受完整性保护。

## 25. 解压流式读取与上限检查

原文件 `jwe/compress.go` L12-40：
```go
func uncompress(src []byte, maxBufferSize int64) ([]byte, error) {
	var dst bytes.Buffer
	r := flate.NewReader(bytes.NewReader(src))
	defer r.Close()
	var buf [16384]byte
	var sofar int64
	for {
		n, readErr := r.Read(buf[:])
		sofar += int64(n)
		if sofar > maxBufferSize {
			return nil, fmt.Errorf(`decompressed payload exceeds WithMaxDecompressBufferSize=%d (saw %d bytes after a %d-byte read)`, maxBufferSize, sofar, n)
		}
		if readErr != nil {
			// if we have a read error, and it's not EOF, then we need to stop
			if readErr != io.EOF {
				return nil, fmt.Errorf(`failed to read inflated data: %w`, readErr)
			}
		}

		if _, err := dst.Write(buf[:n]); err != nil {
			return nil, fmt.Errorf(`failed to write inflated data: %w`, err)
		}

		if readErr != nil {
			// if it got here, then readErr == io.EOF, we're done
			return dst.Bytes(), nil
		}
	}
}
```

解压函数从 flate 读取器按 16 KiB 分块读取，累加解压后的字节数，在写入目标缓冲前先判断是否超过传入上限；超过就返回包含上限与已读字节数的错误。它不限制压缩输入本身大小，但把解压放大限制在上限附近并中止读取，是防止压缩炸弹的核心路径。压缩端使用 flate 级别 1 并克隆输出缓冲。

## 26. AES-CBC 的统一错误与 256 MiB 缓冲默认值

原文件 `jwe/internal/aescbc/aescbc.go` L19-42：
```go
const (
	NonceSize = 16
)

const defaultBufSize int64 = 256 * 1024 * 1024

var maxBufSize atomic.Int64

// errInvalidCiphertext is the single opaque error returned by Hmac.Open for
// every failure mode (pre-MAC structural checks and post-MAC tag mismatch).
// Keeping one value across all paths prevents a structural-vs-cryptographic
// oracle on remote decrypt endpoints.
var errInvalidCiphertext = errors.New("invalid ciphertext")

func init() {
	SetMaxBufferSize(defaultBufSize)
}

func SetMaxBufferSize(siz int64) {
	if siz <= 0 {
		siz = defaultBufSize
	}
	maxBufSize.Store(siz)
}
```

该包定义 16 字节非零随机数长度和默认 256 MiB 内部缓冲上限，设置非正数会恢复默认。注释说明 Open 对所有失败模式统一返回同一个无效密文错误，避免远程解密接口因结构检查失败与标签不匹配返回不同错误而暴露填充或结构预言。统一错误与缓冲上限共同构成 CBC 解密侧的观测和资源边界。

## 27. 内容算法的 CEK 与标签尺寸

原文件 `jwe/internal/cipher/cipher.go` L51-79：
```go
func NewAES(alg string) (*AesContentCipher, error) {
	var keysize int
	var tagsize int
	var fetcher Fetcher
	switch alg {
	case tokens.A128GCM:
		keysize = 16
		tagsize = 16
		fetcher = gcm
	case tokens.A192GCM:
		keysize = 24
		tagsize = 16
		fetcher = gcm
	case tokens.A256GCM:
		keysize = 32
		tagsize = 16
		fetcher = gcm
	case tokens.A128CBC_HS256:
		tagsize = 16
		keysize = tagsize * 2
		fetcher = cbc
	case tokens.A192CBC_HS384:
		tagsize = 24
		keysize = tagsize * 2
		fetcher = cbc
	case tokens.A256CBC_HS512:
		tagsize = 32
		keysize = tagsize * 2
		fetcher = cbc
```

AES-GCM 的密钥长度分别为 16、24、32 字节，标签均为 16 字节；AES-CBC-HMAC 的标签长度为 16、24、32 字节，密钥长度为标签长度的两倍，分别对应 32、48、64 字节。这些尺寸决定加密时随机 CEK 的长度、解密时密钥长度校验以及 RSA1_5 的期望 CEK 长度，不同实现不能混用。

## 28. JWE 密钥集提供器的 JWK 算法回退

原文件 `jwe/key_provider.go` L123-200：
```go
	if v, ok := key.Algorithm(); ok {
		kalg, ok := jwa.LookupKeyEncryptionAlgorithm(v.String())
		if !ok {
			return fmt.Errorf(`invalid key encryption algorithm %s`, v)
		}

		sink.Key(kalg, key)
		return nil
	}

	// The JWK has no "alg" — common for IdP-published encryption keys.
	// Fall back to the recipient's declared "alg" (per-recipient header,
	// then protected header), matching the preference order used when
	// jwe.Decrypt verifies the chosen key's algorithm against the message.
	// jwe.Decrypt re-checks agreement before use, so trusting the header
	// alg here does not widen the attack surface.
	for _, hdr := range []Headers{r.Headers(), msg.ProtectedHeaders()} {
		if hdr == nil {
			continue
		}
		v, ok := hdr.Algorithm()
		if !ok {
			continue
		}
		kalg, ok := jwa.LookupKeyEncryptionAlgorithm(v.String())
		if !ok {
			continue
		}
		sink.Key(kalg, key)
		return nil
	}

	kid, _ := key.KeyID()
	return fmt.Errorf(`key %q in set has no "alg" field and the JWE message has no recoverable "alg" header; declare "alg" on the JWK or use jwe.WithKey(alg, key) directly`, kid)
}

func (kp *keySetProvider) FetchKeys(_ context.Context, sink KeySink, r Recipient, msg *Message) error {
	if kp.requireKid {
		var key jwk.Key

		wantedKid, ok := r.Headers().KeyID()
		if !ok || wantedKid == "" {
			return fmt.Errorf(`failed to find matching key: no key ID ("kid") specified in token but multiple keys available in key set`)
		}
		// Otherwise we better be able to look up the key, baby.
		v, ok := kp.set.LookupKeyID(wantedKid)
		if !ok {
			return fmt.Errorf(`failed to find key with key ID %q in key set`, wantedKid)
		}
		key = v

		return kp.selectKey(sink, key, r, msg)
	}

	// Collect per-key errors and surface them via errors.Join when
	// nothing produced a usable (alg, key) pair. Without this, a
	// caller debugging "why didn't my keyset match" got no signal —
	// the descriptive error in selectKey ("key %q in set has no
	// 'alg' field...") was constructed but silently swallowed.
	var perKeyErrs []error
	var emitted bool
	for i := range kp.set.Len() {
		key, ok := kp.set.Key(i)
		if !ok {
			break // The set shrank after Len; retain candidates already emitted.
		}
		err := kp.selectKey(sink, key, r, msg)
		if err != nil {
			perKeyErrs = append(perKeyErrs, err)
			continue
		}
		emitted = true
	}
	if !emitted && len(perKeyErrs) > 0 {
		return fmt.Errorf(`failed to select any usable key from set of %d (no key produced a usable (alg, key) pair): %w`, kp.set.Len(), errors.Join(perKeyErrs...))
	}
	return nil
}
```

selectKey 在 JWK 声明 alg 时解析为密钥加密算法并产出密钥；若 JWK 没有 alg，则依次回退到接收者头与受保护头声明的 alg，两者都没有时报错。FetchKeys 默认要求 kid：缺失或找不到对应键都会失败；关闭 kid 要求后遍历集合逐个 selectKey，全部失败时用错误连接返回每个键的原因。回退使用头 alg 的安全性依赖后续解密阶段对受保护头的再次核对。
