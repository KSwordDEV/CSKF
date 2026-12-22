# 03-JWK 解析轮换与证书链注释

本注释围绕 JWK 解析、JWKS 集合、密钥验证、PEM 与 X.509 证书链、导入导出扩展点及轮换相关接口展开。节选均取自固定提交的归档原文，行号即归档文件行号；本专题只进行静态阅读与文本分析，未安装 Go 工具链、未编译、未执行、未实测任何 JWK 或证书处理流程。

## 01. 解析器的三项默认策略

原文件 `jwk/jwk.go` L36-60：
```go
// maxKeys bounds the number of keys accepted by Parse() from a single
// input. It applies to both the JSON `keys` array and the PEM block
// stream: each entry triggers a probe + unmarshal + validation, and
// callers cannot predict that amplification from the raw input size
// alone. Tunable via WithMaxKeys / Settings(WithMaxKeys(...)).
var maxKeys atomic.Int64

// rejectDuplicateKID makes Parse/UnmarshalJSON fail when the JWKS
// carries two or more keys with the same non-empty "kid". Default is
// false (RFC 7517 allows duplicates; LookupKeyID returns the first).
// Tunable via WithRejectDuplicateKID / Settings(WithRejectDuplicateKID(...)).
var rejectDuplicateKID atomic.Bool

// strictKeySetParsing makes Parse/UnmarshalJSON fail the whole set when
// any single entry in the "keys" array cannot be parsed. Default is
// false: unparseable entries are retained as UnsupportedKey placeholders
// (RFC 7517 §5). Tunable via WithStrictKeySetParsing /
// Settings(WithStrictKeySetParsing(...)).
var strictKeySetParsing atomic.Bool

func init() {
	maxKeys.Store(1000)

	if err := RegisterProbeField[string]("Kty", "kty"); err != nil {
		panic(fmt.Errorf("failed to register mandatory probe for 'kty' field: %w", err))
```

JWK 解析的全局默认包含每输入最多 1000 个密钥、默认不因重复的非空 kid 失败、默认不因 JWKS 中单个条目无法解析而让整集失败。三项都是可调的进程级原子值；其中 maxKeys 的注释特别指出每个条目都会触发 probe、反序列化与验证，所以限制的是条目放大而不是原始字节大小。

## 02. PublicSetOf 对对称键与不支持键的默认拒绝

原文件 `jwk/jwk.go` L215-266：
```go
// By default, if the input set contains a symmetric (oct) key, this
// function returns an error: a symmetric key has no public form, and
// its "public" representation would be the secret itself. Publishing
// such a set (e.g. as `/.well-known/jwks.json`) would leak secret
// material. Callers who explicitly want the legacy pass-through
// behavior can opt in with `jwk.WithAllowSymmetric(true)`.
//
// Be aware that for asymmetric private keys, all fields will be
// copied onto the new public key. It is the caller's responsibility
// to remove any fields, if necessary.
func PublicSetOf(v Set, options ...PublicSetOption) (Set, error) {
	var allowSymmetric bool
	var omitUnsupported bool
	for _, opt := range options {
		switch opt.Ident() {
		case identAllowSymmetric{}:
			allowSymmetric = option.MustGet[bool](opt)
		case identOmitUnsupportedKeys{}:
			omitUnsupported = option.MustGet[bool](opt)
		}
	}

	newSet := NewSet()

	n := v.Len()
	for i := range n {
		k, ok := v.Key(i)
		if !ok {
			return nil, fmt.Errorf(`key not found`)
		}
		if uk, ok := k.(UnsupportedKey); ok {
			if omitUnsupported {
				continue
			}
			kid, _ := uk.KeyID()
			return nil, fmt.Errorf(`jwk.PublicSetOf: input set contains an unsupported key (kid=%q, index=%d) that could not be parsed; there is no way to prove it holds no private material, so it is not passed through. Pass jwk.WithOmitUnsupportedKeys(true) to drop such entries from the output: %w`, kid, i, uk.Reason())
		}
		if k.KeyType() == jwa.OctetSeq() && !allowSymmetric {
			kid, _ := k.KeyID()
			return nil, fmt.Errorf(`jwk.PublicSetOf: input set contains a symmetric key (kid=%q, index=%d); symmetric keys have no public form and would leak secret material if published. Remove symmetric keys from the set before calling PublicSetOf, or pass jwk.WithAllowSymmetric(true) to opt into legacy pass-through behavior`, kid, i)
		}
		pubKey, err := PublicKeyOf(k)
		if err != nil {
			return nil, fmt.Errorf(`failed to get public key of %T: %w`, k, err)
		}
		if err := newSet.AddKey(pubKey); err != nil {
			return nil, fmt.Errorf(`failed to add key to public key set: %w`, err)
		}
	}

	return newSet, nil
}
```

PublicSetOf 默认拒绝包含 oct 对称键的集合，因为对称键没有可公开形式，直接输出等同泄漏共享密钥；同时默认拒绝 UnsupportedKey，因为无法证明其不含私有材料，但允许显式选项丢弃占位项。对非对称私钥转换为公钥时会复制全部字段，文档把清理多余字段的责任留给调用方，这意味着 kid 或自定义私有字段可能被带入公钥输出。

## 03. PublicKeyOf 的原样返回语义

原文件 `jwk/jwk.go` L268-298：
```go
// PublicKeyOf returns the corresponding public version of the jwk.Key.
// If `v` is a SymmetricKey, then the same value is returned.
// If `v` is already a public key, the key itself is returned.
//
// If `v` is a private key type that has a `PublicKey()` method, be aware
// that all fields will be copied onto the new public key. It is the caller's
// responsibility to remove any fields, if necessary
//
// If `v` is a raw key, the key is first converted to a `jwk.Key`.
//
// Symmetric (oct) key pass-through: a symmetric key has no distinct public
// counterpart, so `PublicKeyOf` returns it unchanged. This is intentional,
// but it means the returned value is NOT safe to publish: doing so would
// leak the shared secret. Callers who intend to publish the result (for
// example as part of a `/.well-known/jwks.json` document) must filter out
// symmetric keys themselves, or use `PublicSetOf`, which rejects symmetric
// keys by default and requires an explicit `jwk.WithAllowSymmetric(true)`
// opt-in for the legacy pass-through behavior.
func PublicKeyOf(v any) (Key, error) {
	// This should catch all jwk.Key instances
	if pk, ok := v.(PublicKeyer); ok {
		return pk.PublicKey()
	}

	jk, err := doImport(v)
	if err != nil {
		return nil, fmt.Errorf(`jwk.PublicKeyOf: failed to convert key into JWK: %w`, err)
	}

	return jk.PublicKey()
}
```

PublicKeyOf 对已经是公钥的对象直接返回，对原始密钥先导入再取公钥。文档特意警告对称键会原样返回，调用方若把该结果直接发布到 JWKS 端点就会暴露共享密钥；需要发布集合时应使用默认拒绝对称键的 PublicSetOf。这里体现单键转换函数与集合发布函数的安全默认值不同。

## 04. Parse 的逐调用覆盖与模式优先级

原文件 `jwk/jwk.go` L523-565：
```go
func Parse(src []byte, options ...ParseOption) (Set, error) {
	var parseX509 bool
	var localReg *json.Registry
	var ignoreParseError bool
	maxK := int(maxKeys.Load())
	rejectDupKid := rejectDuplicateKID.Load()
	strict := strictKeySetParsing.Load()
	var strictExplicit bool
	for _, opt := range options {
		switch opt.Ident() {
		case identX509{}:
			parseX509 = option.MustGet[bool](opt)
		case identIgnoreParseError{}:
			ignoreParseError = option.MustGet[bool](opt)
		case identStrictKeySetParsing{}:
			strict = option.MustGet[bool](opt)
			strictExplicit = true
		case identTypedField{}:
			pair := option.MustGet[typedFieldPair](opt)
			if localReg == nil {
				localReg = json.NewRegistry()
			}
			localReg.Register(pair.Name, pair.Value)
		case identMaxKeys{}:
			v := option.MustGet[int](opt)
			if v <= 0 {
				return nil, parseerr(`WithMaxKeys must be greater than zero, got %d`, v)
			}
			maxK = v
		case identRejectDuplicateKID{}:
			rejectDupKid = option.MustGet[bool](opt)
		}
	}

	// Precedence between the two parsing-mode options: an explicit
	// per-call option beats the global setting. A per-call
	// WithIgnoreParseError(true) therefore selects drop mode even when
	// the global strict setting is true. Only an explicit per-call
	// WithStrictKeySetParsing(true) in the same call keeps strict mode
	// (fail fast) ahead of drop mode.
	if ignoreParseError && !strictExplicit {
		strict = false
	}
```

Parse 先读取全局默认，再逐项应用调用选项：X.509 PEM 开关、忽略解析错误、集合严格模式、局部类型化字段、密钥数量上限与重复 kid 拒绝。显式 WithMaxKeys 必须大于零。若调用方同时给出忽略错误与严格模式，显式严格优先；否则忽略错误会压过全局严格设置，使单次调用主动选择丢弃模式。

## 05. PEM 多块输入的上限与校验路径

原文件 `jwk/jwk.go` L569-598：
```go
	if parseX509 {
		src = bytes.TrimSpace(src)
		var keyCount int
		for len(src) > 0 {
			raw, rest, err := decodeX509(src)
			if err != nil {
				return nil, parseerr(`failed to parse PEM encoded key: %w`, err)
			}
			key, err := convertRawKey(raw)
			if err != nil {
				return nil, parseerr(`failed to create jwk.Key from %T: %w`, raw, err)
			}
			if err := validateReturnedKey(key); err != nil {
				return nil, parseerr(`%w`, err)
			}
			if err := s.AddKey(key); err != nil {
				return nil, parseerr(`failed to add jwk.Key to set: %w`, err)
			}
			keyCount++
			if keyCount > maxK {
				return nil, parseerr(`too many keys in PEM input: max %d`, maxK)
			}
			src = bytes.TrimSpace(rest)
		}
		if rejectDupKid {
			if kid, dup := firstDuplicateKID(s); dup {
				return nil, parseerr(`duplicate "kid" %q in PEM input`, kid)
			}
		}
		return s, nil
```

开启 X.509 解析时，Parse 循环解码 PEM 块，逐块转换为 JWK、执行返回密钥校验并加入集合，每个密钥计数后与 maxKeys 比较，超过上限立即报错。该路径还会在开启重复 kid 拒绝时扫描整个集合。注意它只把 PEM 块转成密钥对象，不在此处做证书链信任、有效期、域名或扩展用途验证。

## 06. 单个 JWK 与 JWKS 的分派

原文件 `jwk/jwk.go` L636-670：
```go
	// Dispatch JWK-vs-JWKS up front. Set.UnmarshalJSON / UnmarshalJSONFrom
	// require JWKS shape; the bare-JWK convenience lives here.
	hasKeys, peekErr := json.HasField(src, "keys")
	if peekErr == nil && hasKeys {
		if err := json.Unmarshal(src, s); err != nil {
			return nil, parseerr(`failed to unmarshal JWK set: %w`, err)
		}
	} else {
		// WithStrictKeySetParsing is set-scoped: a bare single JWK has no
		// "keys" array to be strict about, so the option is consumed here
		// (ignored) rather than forwarded to doParseKey, which rejects it
		// as it does for direct ParseKey calls.
		keyOptions := make([]ParseOption, 0, len(options))
		for _, opt := range options {
			if opt.Ident() == (identStrictKeySetParsing{}) {
				continue
			}
			keyOptions = append(keyOptions, opt)
		}
		key, err := doParseKey(src, keyOptions...)
		if err != nil {
			return nil, parseerr(`failed to parse sole key: %w`, err)
		}
		if err := s.AddKey(key); err != nil {
			return nil, parseerr(`failed to add jwk.Key to set: %w`, err)
		}
	}

	if rejectDupKid {
		if kid, dup := firstDuplicateKID(s); dup {
			return nil, parseerr(`duplicate "kid" %q`, kid)
		}
	}

	return s, nil
```

Parse 先探测顶层是否存在 keys 字段，存在则按 JWKS 反序列化，否则按单个 JWK 解析后包成单键集合。单个 JWK 路径会把集合级严格选项过滤掉，避免该选项被当作单键解析选项拒绝。最终若启用重复 kid 拒绝，则检查集合中所有非空 kid，重复时整体失败。

## 07. AssignKeyID 的指纹派生与覆盖控制

原文件 `jwk/jwk.go` L716-755：
```go
// AssignKeyID is a convenience function to automatically assign the "kid"
// section of the key, if it already doesn't have one. It uses Key.Thumbprint
// method with crypto.SHA256 as the default hashing algorithm.
//
// By default, if the key already carries a `kid`, `AssignKeyID` leaves it
// alone and returns nil. Pass `jwk.WithForceAssign(true)` to force
// recomputation (for example, when upgrading to a stronger thumbprint hash
// via `jwk.WithThumbprintHash`).
func AssignKeyID(key Key, options ...AssignKeyIDOption) error {
	if uk, ok := key.(UnsupportedKey); ok {
		kid, _ := uk.KeyID()
		return fmt.Errorf(`jwk.AssignKeyID: cannot assign a key ID to an unsupported key (kty=%q, kid=%q) that could not be parsed; its thumbprint cannot be computed: %w`, uk.KeyType().String(), kid, uk.Reason())
	}

	hash := crypto.SHA256
	var force bool
	for _, opt := range options {
		switch opt.Ident() {
		case identThumbprintHash{}:
			hash = option.MustGet[crypto.Hash](opt)
		case identForceAssign{}:
			force = option.MustGet[bool](opt)
		}
	}

	if !force && key.Has(KeyIDKey) {
		return nil
	}

	h, err := key.Thumbprint(hash)
	if err != nil {
		return fmt.Errorf(`failed to generate thumbprint: %w`, err)
	}

	if err := key.Set(KeyIDKey, base64.EncodeToString(h)); err != nil {
		return fmt.Errorf(`failed to set "kid": %w`, err)
	}

	return nil
}
```

AssignKeyID 默认使用 SHA-256 计算 JWK Thumbprint 并把 base64url 结果写入 kid，已有 kid 时默认保持不变；只有显式强制选项才重算。它拒绝 UnsupportedKey 因为无法计算指纹，并允许改变摘要算法。由于默认不覆盖已有 kid，密钥轮换时若沿用相同 kid，需要调用方自行发现冲突或启用强制重算。

## 08. jwk.Settings 的全局校验限制

原文件 `jwk/jwk.go` L885-925：
```go
// Settings is used to configure global behavior of the jwk package.
//
// Returns a non-nil error and applies no changes if any option fails
// validation (for example, a non-positive [WithMaxKeys]). Extension
// modules calling this from init() must check the return value and
// panic on failure.
func Settings(options ...GlobalOption) error {
	var newMaxKeys int64
	for _, opt := range options {
		switch opt.Ident() {
		case identMaxKeys{}:
			v := option.MustGet[int](opt)
			if v <= 0 {
				return fmt.Errorf(`jwk.Settings: WithMaxKeys must be greater than zero, got %d`, v)
			}
			newMaxKeys = int64(v)
		}
	}

	for _, opt := range options {
		switch opt.Ident() {
		case identMinRSAModulusBits{}:
			rsaMinModulusBits.Store(int64(option.MustGet[int](opt)))
		case identMinRSAPublicExponent{}:
			setMinRSAPublicExponent(option.MustGet[int](opt))
		case identStrictKeyUsage{}:
			strictKeyUsage.Store(option.MustGet[bool](opt))
		case identRejectDuplicateKID{}:
			rejectDuplicateKID.Store(option.MustGet[bool](opt))
		case identStrictKeySetParsing{}:
			strictKeySetParsing.Store(option.MustGet[bool](opt))
		case identRejectSmallOrderEd25519Keys{}:
			okp.SetRejectSmallOrder(option.MustGet[bool](opt))
		}
	}

	if newMaxKeys > 0 {
		maxKeys.Store(newMaxKeys)
	}
	return nil
}
```

Settings 对 WithMaxKeys 做正数校验，失败时不应用任何修改；随后把 RSA 最小模长、最小公钥指数、严格密钥用途、重复 kid、严格集合解析、小阶 Ed25519 拒绝等写入全局状态。除 maxKeys 在局部变量校验通过后才会落盘外，其余选项依赖各自的校验规则，因此进程级策略变更应由启动阶段集中完成。

## 09. defaultParseKey 按 kty 与私有字段分派结构

原文件 `jwk/parser.go` L63-114：
```go
func defaultParseKey(probe *KeyProbe, unmarshaler KeyUnmarshaler, data []byte) (Key, error) {
	var key Key
	ktyV, ok := probe.Field("Kty")
	if !ok {
		return nil, fmt.Errorf(`jwk.Parse: %w`, UnknownKeyTypeError{})
	}
	kty, ok := ktyV.(string)
	if !ok {
		return nil, fmt.Errorf(`jwk.Parse: "kty" hint is not a string`)
	}
	// We ignore errors from this field, as it's optional
	dV, _ := probe.Field("D")
	d, _ := dV.(json.RawMessage)
	switch v, _ := jwa.LookupKeyType(kty); v {
	case jwa.RSA():
		if d != nil {
			key = newRSAPrivateKey()
		} else {
			key = newRSAPublicKey()
		}
	case jwa.EC():
		if d != nil {
			key = newECDSAPrivateKey()
		} else {
			key = newECDSAPublicKey()
		}
	case jwa.OctetSeq():
		key = newSymmetricKey()
	case jwa.OKP():
		if d != nil {
			key = newOKPPrivateKey()
		} else {
			key = newOKPPublicKey()
		}
	case jwa.AKP():
		// AKP keys use "priv" instead of "d" for private key material
		privV, _ := probe.Field("Priv")
		priv, _ := privV.(json.RawMessage)
		if priv != nil {
			key = newAKPPrivateKey()
		} else {
			key = newAKPPublicKey()
		}
	default:
		return nil, UnknownKeyTypeError{KeyType: kty}
	}

	if err := unmarshaler.UnmarshalKey(data, key); err != nil {
		return nil, fmt.Errorf(`failed to unmarshal JSON into key (%T): %w`, key, err)
	}
	return key, nil
}
```

默认解析器先取得 kty，必须为字符串并命中 KeyType 注册表；RSA、EC、OKP 根据是否存在 d 字段区分私有或公开，oct 固定生成对称键，AKP 则按 priv 字段判断。分派完成后再把原始 JSON 反序列化进具体密钥结构。这里只根据字段是否存在选结构，具体字段合法性、长度与曲线验证要在后续验证阶段完成。

## 10. JWKS 流式解析在上限处提前拒绝

原文件 `jwk/set.go` L239-304：
```go
// UnmarshalJSONFrom streams the JWKS document via the supplied decoder.
// The "keys" array is read element-by-element with the per-Set cap
// (or the global default) enforced BEFORE the (cap+1)-th element is
// tokenized — an attacker-controlled input length cannot force
// allocation past the cap.
func (s *set) UnmarshalJSONFrom(dec *jsontext.Decoder) error {
	s.mu.Lock()
	defer s.mu.Unlock()

	s.privateParams = make(map[string]any)
	s.keys = nil

	var options []ParseOption
	var ignoreParseError bool
	if dc := s.dc; dc != nil {
		if localReg := dc.Registry(); localReg != nil {
			options = append(options, withLocalRegistry(localReg))
		}
		ignoreParseError = dc.IgnoreParseError()
	}

	maxK := s.maxKeys
	if maxK <= 0 {
		maxK = int(maxKeys.Load())
	}
	rejectDupKid := rejectDuplicateKID.Load()
	if s.rejectDuplicateKID != nil {
		rejectDupKid = *s.rejectDuplicateKID
	}
	strict := strictKeySetParsing.Load()
	if s.strictKeySetParsing != nil {
		strict = *s.strictKeySetParsing
	}

	tok, err := dec.ReadToken()
	if err != nil {
		return fmt.Errorf(`error reading token: %w`, err)
	}
	if tok.Kind() != '{' {
		return fmt.Errorf(`expected '{' but got '%c'`, tok.Kind())
	}
	for dec.PeekKind() != '}' {
		tok, err := dec.ReadToken()
		if err != nil {
			return fmt.Errorf(`error reading token: %w`, err)
		}
		fieldName := tok.String()
		switch fieldName {
		case "keys":
			tok, err := dec.ReadToken()
			if err != nil {
				return fmt.Errorf(`failed to decode "keys": %w`, err)
			}
			if tok.Kind() != '[' {
				return fmt.Errorf(`failed to decode "keys": expected '[' but got '%c'`, tok.Kind())
			}

			var seenKIDs map[string]struct{}
			if rejectDupKid {
				seenKIDs = make(map[string]struct{})
			}
			var i int
			for dec.PeekKind() != ']' {
				if i >= maxK {
					return fmt.Errorf(`too many keys in "keys" array: max %d`, maxK)
				}
```

集合反序列化逐元素读取 keys 数组，并在分词第 cap+1 个元素之前检查计数是否已达到 maxK，因此攻击者无法通过声明超长数组迫使解析器继续分配。该处同时解析局部注册表、忽略错误标志、maxKeys、重复 kid 与严格模式，且每个集合的局部值覆盖全局默认，从而把每次解析策略固定在该次调用内。

## 11. 单键失败的三级处理与顶层扩展字段

原文件 `jwk/set.go` L305-359：
```go
				raw, err := dec.ReadValue()
				if err != nil {
					return fmt.Errorf(`failed to decode "keys": %w`, err)
				}
				key, err := doParseKey([]byte(raw), options...)
				if err != nil {
					// Precedence: strict fails the whole set (legacy
					// behavior); else ignoreParseError drops the entry;
					// else the entry is retained as an UnsupportedKey
					// placeholder (RFC 7517 §5, new default). Parse has
					// already resolved per-call vs global for both modes
					// before this point (a per-call WithIgnoreParseError
					// beats a global strict); the values seen here are
					// final.
					if strict {
						return fmt.Errorf(`failed to decode key #%d in "keys": %w`, i, err)
					}
					if ignoreParseError {
						i++
						continue
					}
					// dec.ReadValue may reuse its buffer, so newUnsupportedKey
					// clones the raw bytes.
					key = newUnsupportedKey([]byte(raw), err)
				}
				if seenKIDs != nil {
					if kid, ok := key.KeyID(); ok && kid != "" {
						if _, dup := seenKIDs[kid]; dup {
							return fmt.Errorf(`duplicate "kid" %q in "keys" array`, kid)
						}
						seenKIDs[kid] = struct{}{}
					}
				}
				s.keys = append(s.keys, key)
				i++
			}
			if _, err := dec.ReadToken(); err != nil {
				return fmt.Errorf(`failed to decode "keys": %w`, err)
			}
		default:
			var v any
			raw, err := dec.ReadValue()
			if err != nil {
				return fmt.Errorf(`failed to read value for key %q: %w`, fieldName, err)
			}
			if err := json.Unmarshal(raw, &v); err != nil {
				return fmt.Errorf(`failed to decode value for key %q: %w`, fieldName, err)
			}
			s.privateParams[fieldName] = v
		}
	}
	if _, err := dec.ReadToken(); err != nil {
		return fmt.Errorf(`error reading closing token: %w`, err)
	}
	return nil
```

某个 keys 元素解析失败时，优先级为严格模式整集失败、忽略模式丢弃该条目、默认模式生成 UnsupportedKey 占位项；占位项会计入数量并保留原始 JSON 以便诊断。开启重复 kid 时，在加入集合前检查此前元素；keys 之外的顶层字段会保留为集合级私有参数。解析循环对数组结束和顶层结束都有显式闭合检查。

## 12. 查找、遍历快照与集合克隆

原文件 `jwk/set.go` L362-424：
```go
func (s *set) LookupKeyID(kid string) (Key, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	for _, key := range s.keys {
		gotkid, ok := key.KeyID()
		if ok && gotkid == kid {
			return key, true
		}
	}
	return nil, false
}

func (s *set) All() iter.Seq2[int, Key] {
	return func(yield func(int, Key) bool) {
		s.mu.RLock()
		keys := slices.Clone(s.keys)
		s.mu.RUnlock()
		for i, k := range keys {
			if !yield(i, k) {
				return
			}
		}
	}
}

func (s *set) Fields() iter.Seq2[string, any] {
	return func(yield func(string, any) bool) {
		s.mu.RLock()
		fields := maps.Clone(s.privateParams)
		s.mu.RUnlock()
		for k, v := range fields {
			if !yield(k, v) {
				return
			}
		}
	}
}

func (s *set) DecodeCtx() DecodeCtx {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.dc
}

func (s *set) SetDecodeCtx(dc DecodeCtx) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.dc = dc
}

func (s *set) Clone() (Set, error) {
	s2 := newSet()

	s.mu.RLock()
	defer s.mu.RUnlock()

	s2.keys = make([]Key, len(s.keys))
	copy(s2.keys, s.keys)

	maps.Copy(s2.privateParams, s.privateParams)

	return s2, nil
```

LookupKeyID 持读锁返回第一个 kid 匹配的密钥，这解释了重复 kid 默认只取首个的可见行为。All 与 Fields 在持锁期间先复制切片或映射，再在锁外迭代；Clone 复制密钥切片与私有参数，但密钥元素本身是共享引用而非深拷贝。轮换时若保留并修改旧集合，可能影响已获取的副本或并发读取。

## 13. RSA 模长、指数与平台位宽校验

原文件 `jwk/rsa.go` L130-165：
```go
func validateRSAModulusAndExponent(n, e []byte) (*big.Int, error) {
	n = trimLeadingZeroBytes(n)
	if len(n) == 0 {
		return nil, fmt.Errorf(`missing "n" value`)
	}

	bigN := new(big.Int).SetBytes(n)
	minBits := int(rsaMinModulusBits.Load())
	if minBits > 0 && bigN.BitLen() < minBits {
		return nil, fmt.Errorf(`rsa modulus too small: got %d bits, need at least %d`, bigN.BitLen(), minBits)
	}

	e = trimLeadingZeroBytes(e)
	if len(e) == 0 {
		return nil, fmt.Errorf(`missing "e" value`)
	}

	bigE := new(big.Int).SetBytes(e)
	minExponent := rsaMinPublicExponent.Load()
	if bigE.Sign() <= 0 || bigE.Bit(0) == 0 {
		return nil, fmt.Errorf(`invalid rsa public exponent: must be a positive odd integer`)
	}
	if minExponent != nil && bigE.Cmp(minExponent) < 0 {
		return nil, fmt.Errorf(`invalid rsa public exponent: got %s, need at least %s`, bigE.String(), minExponent.String())
	}

	// rsa.PublicKey.E is a Go int. Reject exponents that do not fit on the
	// current platform (e.g. GOARCH=386). Without this guard, Int64()/int()
	// silently truncates, causing the materialized key to disagree with the
	// JSON bytes and breaking RFC 7638 thumbprint uniqueness.
	if bigE.BitLen() >= bits.UintSize {
		return nil, fmt.Errorf(`rsa public exponent too large for this platform: %d bits (max %d)`, bigE.BitLen(), bits.UintSize-1)
	}

	return bigE, nil
}
```

RSA 校验先去除前导零，要求模长位长不低于全局最小值（默认 2048 位），指数必须为正奇数且不小于最小指数（默认 3）。指数还必须能放入当前平台的 Go int 位宽，否则会因截断导致内存中的公钥与 JSON 字节不一致，进而破坏 RFC 7638 指纹唯一性。这里不检查素性、p、q 或 CRT 参数。

## 14. RSA 私钥只要求非空 d 的原因说明

原文件 `jwk/rsa.go` L417-451：
```go
func validateRSAKey(key interface {
	N() ([]byte, bool)
	E() ([]byte, bool)
}, checkPrivate bool) error {
	n, ok := key.N()
	if !ok {
		return fmt.Errorf(`missing "n" value`)
	}

	e, ok := key.E()
	if !ok {
		return fmt.Errorf(`missing "e" value`)
	}
	if _, err := validateRSAModulusAndExponent(n, e); err != nil {
		return err
	}
	if checkPrivate {
		// For private keys we only require a non-empty "d". We intentionally do
		// NOT validate p, q, the CRT values, primality, n == p*q, or e*d ≡ 1
		// (mod λ(n)) here: RFC 7517/7518 do not mandate such parse-time checks and
		// they are expensive. A malformed private key is caught by crypto/rsa's own
		// consistency checks (p*q == n, d*e ≡ 1) the moment it is used to sign or
		// decrypt, and the public thumbprint/export uses only n and e (validated
		// just above). Do not add full RSA private-parameter validation here.
		if priv, ok := key.(keyWithD); ok {
			if d, ok := priv.D(); !ok || len(d) == 0 {
				return fmt.Errorf(`missing "d" value`)
			}
		} else {
			return fmt.Errorf(`missing "d" value`)
		}
	}

	return nil
}
```

私钥校验复用公钥的 n 与 e 校验，对私有部分只要求 d 非空，明确不验证 p、q、CRT、素性、n 等于 p 乘 q 或 e 与 d 的模关系。注释的解释是这些检查开销大且规范未强制解析期完成，真正的签名或解密会由 crypto/rsa 的一致性检查拦下，而指纹与导出只用已校验的 n 与 e。

## 15. ECDSA 曲线、坐标与私钥标量边界

原文件 `jwk/ecdsa.go` L498-561：
```go
func ecdsaValidateKey(k interface {
	Crv() (jwa.EllipticCurveAlgorithm, bool)
	X() ([]byte, bool)
	Y() ([]byte, bool)
}, checkPrivate bool) error {
	crvtyp, ok := k.Crv()
	if !ok {
		return fmt.Errorf(`missing "crv" field`)
	}

	crv, err := ourecdsa.CurveFromAlgorithm(crvtyp)
	if err != nil {
		return fmt.Errorf(`invalid curve algorithm %q: %w`, crvtyp, err)
	}

	keySize := ecutil.CalculateKeySize(crv)
	xbuf, ok := k.X()
	if !ok || len(xbuf) != keySize {
		return fmt.Errorf(`invalid "x" length (%d) for curve %q`, len(xbuf), crv.Params().Name)
	}

	ybuf, ok := k.Y()
	if !ok || len(ybuf) != keySize {
		return fmt.Errorf(`invalid "y" length (%d) for curve %q`, len(ybuf), crv.Params().Name)
	}

	var x, y big.Int
	x.SetBytes(xbuf)
	y.SetBytes(ybuf)
	if err := validateECDSAPoint(crv, &x, &y); err != nil {
		return err
	}

	if checkPrivate {
		// This validates only the length of "d"; it intentionally does NOT
		// verify that "d" derives the stored public point (d*G == (x, y)), nor
		// that the scalar is in canonical range (0 < d < N). Neither omission is
		// exploitable:
		//
		//   - A public point that does not match "d" is self-defeating: every
		//     operation uses "d" (ECDSA signs under d*G; ECDH derives the shared
		//     secret from d) while (x, y) is advertised metadata, so the key
		//     produces signatures/ciphertext that fail to verify/decrypt against
		//     its own advertised public key. It cannot make a verification or
		//     decryption wrongly succeed.
		//   - An out-of-range scalar is left for the signing path (crypto/ecdsa)
		//     to handle as the authority on scalar validity: depending on the Go
		//     version and key path it either rejects the key or treats the scalar
		//     as its in-range equivalent. Either way the only outcomes are that
		//     the key's own operations fail or behave as some in-range key —
		//     never that an invalid scalar forges a signature or decryption that
		//     verifies against a key the holder does not legitimately control.
		//
		// Do NOT add a d*G == (x, y) or a 0 < d < N check here.
		if priv, ok := k.(keyWithD); ok {
			if d, ok := priv.D(); !ok || len(d) != keySize {
				return fmt.Errorf(`invalid "d" length (%d) for curve %q`, len(d), crv.Params().Name)
			}
		} else {
			return fmt.Errorf(`missing "d" value`)
		}
	}
	return nil
}
```

ECDSA 校验要求曲线存在、x 与 y 长度符合曲线尺寸并验证公钥点；私钥 d 仅检查长度，注释明确不验证 d 乘 G 是否等于已存公钥点，也不检查 d 是否落在标准范围内。其理由是错误公钥只会让自身签名或派生失败，不会让攻击者伪造通过验证的结果；底层 crypto/ecdsa 会在实际操作中充当标量合法性权威。

## 16. OKP 密钥长度与派生关系缺口

原文件 `jwk/okp.go` L457-493：
```go
func validateOKPKey(key interface {
	Crv() (jwa.EllipticCurveAlgorithm, bool)
	X() ([]byte, bool)
}) error {
	crv, ok := key.Crv()
	if !ok || crv == jwa.InvalidEllipticCurve() {
		return fmt.Errorf(`invalid curve algorithm`)
	}

	x, ok := key.X()
	if !ok || len(x) == 0 {
		return fmt.Errorf(`missing "x" field`)
	}
	if err := validateOKPPublicKeySize(crv, x); err != nil {
		return err
	}

	if priv, ok := key.(keyWithD); ok {
		// This validates the length of "d" but intentionally does NOT verify
		// that the public key "x" is derived from "d". A mismatch is
		// self-defeating, not exploitable: it can never make a signature
		// verification or a decryption wrongly succeed. Ed25519 signs under d's
		// real public key, so a signature fails to verify against a mismatched
		// advertised "x". X25519 derives the shared secret from "d" (against the
		// peer's key), so the local "x" is never consulted in the operation and
		// cannot influence its outcome; "x" is public metadata either way. Do
		// NOT add an "x derives from d" check here.
		d, ok := priv.D()
		if !ok || len(d) == 0 {
			return fmt.Errorf(`missing "d" field`)
		}
		if err := validateOKPPrivateKeySize(crv, d); err != nil {
			return err
		}
	}
	return nil
}
```

OKP 校验要求曲线有效、x 非空且长度符合曲线；有 d 时检查 d 长度但不验证 x 是否由 d 推导。注释举 Ed25519 与 X25519 两种情况说明不匹配属于自败而非可利用：Ed25519 签名按 d 对应公钥验证，X25519 计算共享密钥只用 d 与对端密钥。该设计与 ECDSA 的解析期验证策略一致。

## 17. UnsupportedKey 占位项的最小提取

原文件 `jwk/unsupported.go` L81-126：
```go
// newUnsupportedKey builds a placeholder from the verbatim entry bytes
// and the error that prevented parsing. raw is cloned because the
// decoder buffer it came from may be reused.
func newUnsupportedKey(raw []byte, reason error) *unsupportedKey {
	k := &unsupportedKey{
		raw:    bytes.Clone(raw),
		reason: reason,
	}
	k.parseBestEffort()
	return k
}

// parseBestEffort re-parses the minimum set of members needed to make
// the placeholder discoverable and nameable: "kid" (LookupKeyID and the
// duplicate-kid check), "kty" (error messages, KeyType()), and "alg"
// (error messages). A member that fails to parse is simply left absent.
// Everything else stays unparsed — the raw JSON is the entry's
// authoritative representation.
func (k *unsupportedKey) parseBestEffort() {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(k.raw, &fields); err != nil {
		return
	}

	if raw, ok := fields[KeyTypeKey]; ok {
		var s string
		if err := json.Unmarshal(raw, &s); err == nil {
			k.rawKty = s
			k.ktyPresent = true
		}
	}
	if raw, ok := fields[KeyIDKey]; ok {
		var s string
		if err := json.Unmarshal(raw, &s); err == nil {
			k.keyID = &s
		}
	}
	if raw, ok := fields[AlgorithmKey]; ok {
		var s string
		if err := json.Unmarshal(raw, &s); err == nil {
			if alg, err := jwa.KeyAlgorithmFrom(s); err == nil {
				k.algorithm = &alg
			}
		}
	}
}
```

占位项从原始条目字节克隆并保存失败原因，再尽力解析 kty、kid、alg 三个字段，使它能参与集合长度、kid 查找与重复 kid 检查以及错误信息构造。其余字段保持未解析，原始 JSON 是权威表示；若这三个成员本身无法解析则静默缺失。任何密码操作、导出或指纹计算都应先识别并拒绝这种占位对象。

## 18. key_ops 白名单解析

原文件 `jwk/key_ops.go` L12-58：
```go
func (ops *KeyOperationList) Accept(v any) error {
	switch x := v.(type) {
	case string:
		return ops.Accept([]string{x})
	case []any:
		l := make([]string, len(x))
		for i, e := range x {
			if es, ok := e.(string); ok {
				l[i] = es
			} else {
				return fmt.Errorf(`invalid list element type: expected string, got %T`, v)
			}
		}
		return ops.Accept(l)
	case []string:
		list := make(KeyOperationList, len(x))
		for i, e := range x {
			switch e := KeyOperation(e); e {
			case KeyOpSign, KeyOpVerify, KeyOpEncrypt, KeyOpDecrypt, KeyOpWrapKey, KeyOpUnwrapKey, KeyOpDeriveKey, KeyOpDeriveBits:
				list[i] = e
			default:
				return fmt.Errorf(`invalid keyoperation %v`, e)
			}
		}

		*ops = list
		return nil
	case []KeyOperation:
		list := make(KeyOperationList, len(x))
		for i, e := range x {
			switch e {
			case KeyOpSign, KeyOpVerify, KeyOpEncrypt, KeyOpDecrypt, KeyOpWrapKey, KeyOpUnwrapKey, KeyOpDeriveKey, KeyOpDeriveBits:
				list[i] = e
			default:
				return fmt.Errorf(`invalid keyoperation %v`, e)
			}
		}

		*ops = list
		return nil
	case KeyOperationList:
		*ops = x
		return nil
	default:
		return fmt.Errorf(`invalid value %T`, v)
	}
}
```

KeyOperationList 只接受八个规范操作名：sign、verify、encrypt、decrypt、wrapKey、unwrapKey、deriveKey、deriveBits；其它字符串元素会返回 invalid keyoperation 错误。输入可为字符串、数组或强类型列表，列表会构造新切片并在校验通过后替换接收者。这说明未知或扩展操作名在解析期即被拒绝，不会保留为不可解释的操作需求。

## 19. use 字段的严格白名单与扩展注册

原文件 `jwk/usage.go` L9-69：
```go
var strictKeyUsage = atomic.Bool{}
var keyUsageNames = map[string]struct{}{}
var muKeyUsageName sync.RWMutex

// RegisterKeyUsage registers a possible value that can be used for KeyUsageType.
// Normally, key usage (or the "use" field in a JWK) is either "sig" or "enc",
// but other values may be used.
//
// While this module only works with "sig" and "enc", it is possible that
// systems choose to use other values. This function allows users to register
// new values to be accepted as valid key usage types. Values are case sensitive.
//
// Furthermore, the check against registered values can be completely turned off
// by setting the global option `jwk.WithStrictKeyUsage(false)`.
//
// The error return is reserved for future validation. The current
// implementation always returns nil, but callers — especially extension
// modules calling this from init() — must check the return value and panic
// on failure to stay forward-compatible.
func RegisterKeyUsage(v string) error {
	muKeyUsageName.Lock()
	defer muKeyUsageName.Unlock()
	keyUsageNames[v] = struct{}{}
	return nil
}

// UnregisterKeyUsage removes v from the allowlist maintained by
// [RegisterKeyUsage]. The error return is reserved for future
// validation (for example, refusing to unregister a built-in usage
// value like "sig" or "enc") and is always nil today. Callers
// scripting Register/Unregister cycles should check the returned
// value and propagate on failure to stay forward-compatible,
// matching the convention on [RegisterKeyUsage].
func UnregisterKeyUsage(v string) error {
	muKeyUsageName.Lock()
	defer muKeyUsageName.Unlock()
	delete(keyUsageNames, v)
	return nil
}

func init() {
	strictKeyUsage.Store(true)
	if err := RegisterKeyUsage("sig"); err != nil {
		panic(fmt.Sprintf("jwk: failed to register builtin KeyUsage: %s", err))
	}
	if err := RegisterKeyUsage("enc"); err != nil {
		panic(fmt.Sprintf("jwk: failed to register builtin KeyUsage: %s", err))
	}
}

func isValidUsage(v string) bool {
	// This function can return true if strictKeyUsage is false
	if !strictKeyUsage.Load() {
		return true
	}

	muKeyUsageName.RLock()
	defer muKeyUsageName.RUnlock()
	_, ok := keyUsageNames[v]
	return ok
}
```

相比 key_ops，use 字段的严格校验默认开启，内置只注册 sig 与 enc，但允许扩展通过 RegisterKeyUsage 添加自定义值，关闭严格模式后所有值都通过。校验表受读写锁保护，严格开关是原子值。需要区分：use 是粗粒度用途，key_ops 是具体操作约束，两者在 JWS 与 JWE 的密钥选择中各有不同检查路径。

## 20. 导出器的两级身份与逆序尝试

原文件 `jwk/convert.go` L155-204：
```go
// RegisterKeyExporter registers a [KeyExporter] for the given [KeyKind] identity.
//
// When [Export] is called, the library resolves exporters in two steps:
//
//  1. If the key implements [KeyKinder], its KeyKind() value is used to look up
//     exporters registered for that specific identity (e.g. "OKP:Ed448").
//  2. If no exporter is found (or the key does not implement KeyKinder), the
//     library falls back to exporters registered for the key type string alone
//     (i.e. KeyKind(key.KeyType().String()), e.g. "OKP").
//
// This two-level dispatch allows extension modules to register exporters for
// specific curves or algorithms without interfering with built-in exporters.
//
// For most key types, pass KeyKind(kty.String()) as the identity:
//
//	// Handles all RSA keys.
//	jwk.RegisterKeyExporter(jwk.KeyKind("RSA"), myRSAExporter)
//
// For curve- or algorithm-specific exporters, use a compound identity that
// matches the value returned by the key's KeyKind() method:
//
//	// Handles only OKP keys whose curve is Ed448.
//	// Built-in OKP keys return "OKP:<curve>" from KeyKind().
//	jwk.RegisterKeyExporter(jwk.KeyKind("OKP:Ed448"), myEd448Exporter)
//
// The identity is normalized to uppercase before storage, so registration
// is case-insensitive: KeyKind("OKP:Ed448") and KeyKind("okp:ed448") refer
// to the same entry.
//
// Multiple exporters can be registered for the same identity. They are tried
// in reverse registration order (last registered is tried first). An exporter
// can return [ContinueError] to decline a key and let the next exporter try.
//
// The error return is reserved for future validation. The current
// implementation always returns nil, but callers — especially extension
// modules calling this from init() — must check the return value and panic
// on failure to stay forward-compatible.
func RegisterKeyExporter(ident KeyKind, conv KeyExporter) error {
	muKeyExporters.Lock()
	defer muKeyExporters.Unlock()
	norm := ident.normalize()
	convs, ok := keyExporters[norm]
	if !ok {
		convs = []KeyExporter{conv}
	} else {
		convs = append([]KeyExporter{conv}, convs...)
	}
	keyExporters[norm] = convs
	return nil
}
```

导出器先按 KeyKind 精确身份查找，找不到再按 KeyType 回退；同一身份可注册多个导出器，按后注册先尝试的顺序执行，导出器返回特定继续错误时让给下一个。这个设计允许扩展按曲线或算法覆盖某类密钥的导出，同时保留通用回退；覆盖权由导入图中的扩展 init 调用决定，调用方需要审计依赖。

## 21. Export 的类型断言与占位项拒绝

原文件 `jwk/convert.go` L502-581：
```go
func Export[T any](key Key) (T, error) {
	var zero T
	v, err := doExport(key, any(*new(T)))
	if err != nil {
		return zero, err
	}
	result, ok := v.(T)
	if !ok {
		return zero, fmt.Errorf(`jwk.Export: %w`, KeyTypeMismatchError{
			Got:  reflect.TypeOf(v),
			Want: reflect.TypeFor[T](),
		})
	}
	return result, nil
}

// ExportAll exports every key in the given [Set] to type T, preserving
// insertion order. It is the plural counterpart to [Export] and fails
// fast on the first key whose raw representation cannot be asserted to
// T.
//
// For a heterogeneous [Set] whose members don't share a concrete raw
// type, use `T = any`:
//
//	raws, err := jwk.ExportAll[any](set)
//
// Each element's dynamic type then matches the source key's raw form
// (e.g. *rsa.PrivateKey, *ecdsa.PrivateKey, ed25519.PrivateKey).
//
// Use a concrete T when every member shares a representation:
//
//	privkeys, err := jwk.ExportAll[*rsa.PrivateKey](set)
//
// An empty [Set] returns an empty slice and a nil error.
func ExportAll[T any](set Set) ([]T, error) {
	if set == nil {
		return nil, fmt.Errorf(`jwk.ExportAll: set must not be nil`)
	}
	// Index with Len/Key: Set.All copies the key slice on every iteration.
	n := set.Len()
	out := make([]T, 0, n)
	for i := range n {
		k, ok := set.Key(i)
		if !ok {
			// The set shrank while we were exporting it.
			break
		}
		v, err := Export[T](k)
		if err != nil {
			return nil, fmt.Errorf(`jwk.ExportAll: key #%d: %w`, i, err)
		}
		out = append(out, v)
	}
	return out, nil
}

func doExport(key Key, hint any) (any, error) {
	if uk, ok := key.(UnsupportedKey); ok {
		kid, _ := uk.KeyID()
		return nil, fmt.Errorf(`jwk.Export: cannot export an unsupported key (kty=%q, kid=%q) that could not be parsed; an extension module may be required: %w`, uk.KeyType().String(), kid, uk.Reason())
	}

	muKeyExporters.RLock()
	exporters := findExporters(key)
	muKeyExporters.RUnlock()

	if len(exporters) == 0 {
		return nil, fmt.Errorf(`jwk.Export: no exporters registered for key type '%T'`, key)
	}
	for _, conv := range exporters {
		v, err := conv.Export(key, hint)
		if err != nil {
			if errors.Is(err, ContinueError()) {
				continue
			}
			return nil, fmt.Errorf(`jwk.Export: failed to export jwk.Key to raw format: %w`, err)
		}
		return v, nil
	}
	return nil, fmt.Errorf(`jwk.Export: no suitable exporter found for key type '%T'`, key)
```

Export 通过类型提示查导出器并把结果断言为调用方请求的 Go 类型，不匹配时返回类型不匹配错误；ExportAll 复用逐键导出并在第一个失败键处停止。doExport 首先拒绝 UnsupportedKey 并提示可能需要扩展模块，再按身份查找导出器。由于导出会跨越 Go 原生密钥边界，类型断言是错误防线而不是信任增强。

## 22. 默认 PEM 解码器与证书只取公钥

原文件 `jwk/jwkbb/x509_registry.go` L99-169：
```go
func init() {
	// Default decoders — one per stdlib PEM block type. Splitting the
	// historical block-type switch into discrete registrations is what
	// lets extension modules add new PEM formats (ML-DSA, ML-KEM, …)
	// just by calling RegisterX509Decoder[T] with their block type.
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[*rsa.PrivateKey](RSAPrivateKeyBlockType, X509DecodeFunc[*rsa.PrivateKey](decodeRSAPrivateKey)))
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[*rsa.PublicKey](RSAPublicKeyBlockType, X509DecodeFunc[*rsa.PublicKey](decodeRSAPublicKey)))
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[*ecdsa.PrivateKey](ECPrivateKeyBlockType, X509DecodeFunc[*ecdsa.PrivateKey](decodeECPrivateKey)))
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[any](PrivateKeyBlockType, X509DecodeFunc[any](decodePKCS8PrivateKey)))
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[any](PublicKeyBlockType, X509DecodeFunc[any](decodePKIXPublicKey)))
	panicIfRegisterDefaultDecoderFailed(RegisterX509Decoder[any](CertificateBlockType, X509DecodeFunc[any](decodeCertificate)))

	// Default encoders — same story on the encode side, keyed by
	// runtime Go type instead of block type.
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[*rsa.PrivateKey](X509EncodeFunc[*rsa.PrivateKey](rsaPrivateKeyEncoder)))
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[*ecdsa.PrivateKey](X509EncodeFunc[*ecdsa.PrivateKey](ecdsaPrivateKeyEncoder)))
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[ed25519.PrivateKey](X509EncodeFunc[ed25519.PrivateKey](ed25519PrivateKeyEncoder)))
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[*rsa.PublicKey](X509EncodeFunc[*rsa.PublicKey](rsaPublicKeyEncoder)))
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[*ecdsa.PublicKey](X509EncodeFunc[*ecdsa.PublicKey](ecdsaPublicKeyEncoder)))
	panicIfRegisterDefaultEncoderFailed(RegisterX509Encoder[ed25519.PublicKey](X509EncodeFunc[ed25519.PublicKey](ed25519PublicKeyEncoder)))
}

func panicIfRegisterDefaultDecoderFailed(err error) {
	if err != nil {
		panic(fmt.Sprintf("jwkbb: failed to register default X509 decoder: %s", err))
	}
}

func panicIfRegisterDefaultEncoderFailed(err error) {
	if err != nil {
		panic(fmt.Sprintf("jwkbb: failed to register default X509 encoder: %s", err))
	}
}

// Default decoder implementations. Each handles exactly one PEM block
// type and returns the concrete Go value stdlib produces for that
// format.

func decodeRSAPrivateKey(block *pem.Block) (*rsa.PrivateKey, error) {
	return x509.ParsePKCS1PrivateKey(block.Bytes)
}

func decodeRSAPublicKey(block *pem.Block) (*rsa.PublicKey, error) {
	return x509.ParsePKCS1PublicKey(block.Bytes)
}

func decodeECPrivateKey(block *pem.Block) (*ecdsa.PrivateKey, error) {
	return x509.ParseECPrivateKey(block.Bytes)
}

// PKCS#8 wraps any of RSA/ECDSA/Ed25519 private keys; stdlib sniffs
// the OID internally, so the return type here is legitimately `any`.
func decodePKCS8PrivateKey(block *pem.Block) (any, error) {
	return x509.ParsePKCS8PrivateKey(block.Bytes)
}

// PKIX/SPKI similarly wraps any public key type; return shape is `any`.
func decodePKIXPublicKey(block *pem.Block) (any, error) {
	return x509.ParsePKIXPublicKey(block.Bytes)
}

// decodeCertificate extracts the embedded public key. Chain validation,
// expiration, CN/SAN, EKU, etc. are intentionally not performed here —
// they are an application-level concern.
func decodeCertificate(block *pem.Block) (any, error) {
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return nil, fmt.Errorf(`failed to parse certificate: %w`, err)
	}
	return cert.PublicKey, nil
}
```

内置解码器覆盖 PKCS#1 RSA 私钥与公钥、SEC1 EC 私钥、PKCS#8 私钥、PKIX 公钥以及 CERTIFICATE 块。证书解码只调用 ParseCertificate 并返回其中内嵌的公钥，注释明确不校验证书链、有效期、CN、SAN 或 EKU；因此以 PEM 证书导入密钥时，证书本身的信任元数据不会进入密钥对象，也不会在此被验证。

## 23. PEM 解码器的特权覆盖点

原文件 `jwk/jwkbb/x509_registry.go` L231-267：
```go
// # Privileged extension point
//
// This registry is an extension point on purpose: extensions need to
// override the built-in decoders to teach the PEM path about key
// material the stdlib cannot parse. The canonical example is the
// ES256K extension (github.com/jwx-go/es256k), which takes ownership
// of "EC PRIVATE KEY", "PRIVATE KEY", and "PUBLIC KEY" so PEM blocks
// carrying the secp256k1 OID — which Go's crypto/x509 rejects with
// "x509: unknown elliptic curve" — can be parsed via the dcred
// backend. Non-secp256k1 blocks are delegated back to stdlib. Any
// future curve or key-format extension follows the same pattern.
//
// Because override is the design, this function does NOT refuse
// re-registration of built-in block types and does NOT verify the
// caller's intent. Anything that is in your import graph at init()
// can replace any decoder. The supply-chain risk this implies lives
// one layer up: audit your transitive dependencies, pin your
// go.mod, and treat extensions that touch this registry the same way
// you would treat any other init()-time hook into your crypto path.
// jwx itself cannot programmatically distinguish a legitimate
// ES256K-style override from an attacker's substitution, so a
// programmatic check would either break legitimate extensions or be
// trivially bypassable. (Contrast with [github.com/lestrrat-go/jwx/v4/jwk/ecdsa.RegisterCurve],
// which DOES refuse to re-register built-ins because no legitimate
// extension wants to swap a built-in NIST curve.)
func RegisterX509Decoder[T any](blockType string, decoder X509Decoder[T]) error {
	if blockType == "" {
		return errors.New(`jwkbb.RegisterX509Decoder: blockType must not be empty`)
	}
	if decoder == nil {
		return errors.New(`jwkbb.RegisterX509Decoder: decoder must not be nil`)
	}
	muX509.Lock()
	defer muX509.Unlock()
	x509Decoders[blockType] = &x509DecoderAdapter[T]{dec: decoder}
	return nil
}
```

RegisterX509Decoder 允许后注册者覆盖同名 PEM 块类型，包括内置类型；注释将其定性为特权扩展点，典型例子是扩展模块接管 EC 私钥等块以支持非标准曲线。文档明确不会也难以为调用方判断覆盖是否合法，供应链风险由依赖审计与 go.mod 锁定承担。这与 ECDSA 曲线注册拒绝覆盖内置值形成对比。

## 24. x5c 证书链反序列化限制

原文件 `cert/chain.go` L43-92：
```go
func (cc *Chain) UnmarshalJSON(data []byte) error {
	dec := json.NewDecoder(bytes.NewReader(data))
	tok, err := dec.Token()
	if err != nil {
		return fmt.Errorf(`failed to unmarshal certificate chain: %w`, err)
	}

	delim, ok := tok.(json.Delim)
	if !ok || delim != '[' {
		return fmt.Errorf(`failed to unmarshal certificate chain: expected JSON array`)
	}

	var certs [][]byte
	for dec.More() {
		if err := validateChainLength(len(certs) + 1); err != nil {
			return fmt.Errorf(`failed to unmarshal certificate chain: %w`, err)
		}

		var cert string
		if err := dec.Decode(&cert); err != nil {
			return fmt.Errorf(`failed to decode certificate at index %d: %w`, len(certs), err)
		}

		normalized, err := normalizeAndValidateChainCertificate([]byte(cert))
		if err != nil {
			return fmt.Errorf(`failed to decode certificate at index %d: %w`, len(certs), err)
		}
		certs = append(certs, normalized)
	}

	tok, err = dec.Token()
	if err != nil {
		return fmt.Errorf(`failed to unmarshal certificate chain: %w`, err)
	}

	delim, ok = tok.(json.Delim)
	if !ok || delim != ']' {
		return fmt.Errorf(`failed to unmarshal certificate chain: expected closing array`)
	}

	if _, err := dec.Token(); err != io.EOF {
		if err != nil {
			return fmt.Errorf(`failed to unmarshal certificate chain: %w`, err)
		}
		return fmt.Errorf(`failed to unmarshal certificate chain: unexpected trailing data`)
	}

	cc.certificates = certs
	return nil
}
```

证书链从 JSON 数组解析，每个元素读取前先检查链长上限（默认 10），随后要求元素是字符串、规范化并验证为 base64 编码的 DER X.509 证书；末尾必须恰好关闭数组且没有尾随数据。它验证每张证书本身可解析并受大小上限约束，但和 PEM 解码一样不验证链签名、根信任、有效期或用途。

## 25. Chain.Add 的 PEM 与 base64 DER 双入口

原文件 `cert/chain.go` L125-157：
```go
// Add appends a certificate to the chain.
//
// Input may be either a PEM `CERTIFICATE` block or a base64-encoded DER value
// as stored in JOSE `x5c` fields. The certificate is validated as X.509 and is
// subject to the global limits configured by `cert.Settings()`.
func (cc *Chain) Add(der []byte) error {
	if err := validateChainLength(len(cc.certificates) + 1); err != nil {
		return fmt.Errorf(`cert.Chain.Add: %w`, err)
	}

	der = bytes.TrimSpace(der)
	// Accept a PEM-encoded CERTIFICATE block and convert it to the
	// base64(DER) form that x5c requires.
	if block, _ := pem.Decode(der); block != nil && block.Type == "CERTIFICATE" {
		if _, err := validateDERCertificate(block.Bytes); err != nil {
			return fmt.Errorf(`cert.Chain.Add: %w`, err)
		}

		encoded := make([]byte, base64.StdEncoding.EncodedLen(len(block.Bytes)))
		base64.StdEncoding.Encode(encoded, block.Bytes)
		cc.certificates = append(cc.certificates, encoded)
		return nil
	}

	// Non-PEM input must be base64(DER). Strip any internal whitespace
	// (callers commonly pass multi-line base64 literals) and validate.
	normalized, err := normalizeAndValidateChainCertificate(der)
	if err != nil {
		return fmt.Errorf(`cert.Chain.Add: %w`, err)
	}
	cc.certificates = append(cc.certificates, normalized)
	return nil
}
```

Add 追加前先检查链长；若输入是 PEM 的 CERTIFICATE 块则解析 DER、校验证书并重新编码成标准 base64 存为 x5c 形式；否则按连续 base64 DER 处理，去除内部空白并验证。两个入口都会执行证书大小与可解析性检查，并统一保存规范化后的 base64 文本，因此下游看到的 x5c 形式不保留原 PEM 头尾或内部空白。

## 26. 曲线注册拒绝覆盖内置点校验器

原文件 `jwk/ecdsa/ecdsa.go` L72-113：
```go
// RegisterCurve registers a jwa.EllipticCurveAlgorithm constant, its
// corresponding elliptic.Curve object, and a PointValidator that checks
// public-key coordinates on that curve. Users do not need to call this
// unless they are registering a new ECDSA key type from an extension
// module.
//
// The validator must not be nil. jwk uses the registered validator in
// place of calling crypto/elliptic.Curve.IsOnCurve (deprecated in
// Go 1.21) so that custom curves can plug in their own, non-deprecated
// point-membership check. Passing a nil validator returns an error and
// does not register the curve.
//
// RegisterCurve refuses to re-register an alg or curve that is already
// in the registry. This is a deliberate defense-in-depth measure: the
// stdlib NIST P-curves are registered from jwk's init() with
// ecdh-backed validators, and silently allowing a later init() in a
// compromised dependency to overwrite that entry with a weaker or
// no-op validator would disable JWK-003 point validation without any
// observable symptom. Callers that genuinely need to replace an entry
// must unregister it first; this package does not expose an
// unregister API, which keeps the built-in NIST entries effectively
// sealed once jwk is imported.
func RegisterCurve(alg jwa.EllipticCurveAlgorithm, crv elliptic.Curve, validator PointValidator) error {
	if validator == nil {
		return fmt.Errorf(`jwk/ecdsa: RegisterCurve: validator must not be nil`)
	}

	muCurves.Lock()
	defer muCurves.Unlock()

	if _, exists := algToCurveMap[alg]; exists {
		return fmt.Errorf(`jwk/ecdsa: RegisterCurve: algorithm %q is already registered`, alg)
	}
	if _, exists := curveToAlgMap[crv]; exists {
		return fmt.Errorf(`jwk/ecdsa: RegisterCurve: curve %q is already registered`, crv.Params().Name)
	}

	algToCurveMap[alg] = curveInfo{curve: crv, validator: validator}
	curveToAlgMap[crv] = alg
	rebuildCurves()
	return nil
}
```

RegisterCurve 要求提供非空 PointValidator，并拒绝重复注册同一算法或同一曲线；注释解释这是防止后加载的恶意或错误依赖覆盖 NIST 曲线的点校验器，从而悄无声息地禁用无效曲线攻击防线。该包不提供注销接口，使内置曲线在导入后实质封存；扩展新曲线仍可注册独立名称与校验器。

## 27. Fetcher 接口的传输与策略剥离

原文件 `jwk/fetcher.go` L5-16：
```go
// Fetcher retrieves a JWK Set from a URL. The main jwx module is
// transport-agnostic: there is no concrete implementation of this
// interface in `jwk` itself. Use a companion such as
// `github.com/jwx-go/jwkfetch` to construct a concrete fetcher, or
// implement this interface directly on your own type.
//
// All transport and policy concerns (HTTP client, whitelist, body-size
// caps, caching) are the implementation's responsibility — this
// interface takes no options on purpose.
type Fetcher interface {
	Fetch(ctx context.Context, url string) (Set, error)
}
```

核心 jwk 包只定义单方法 Fetcher，接收上下文与 URL 并返回密钥集，不含 HTTP 客户端、白名单、响应大小限制或缓存实现。所有传输与策略责任被明确推给外部伴生模块或调用方自定义实现；因此仅凭核心库确保不了 jku 自动取键的网络安全，安全性取决于注入的 Fetcher 实现。
