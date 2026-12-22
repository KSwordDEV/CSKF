# 01-JWA 算法注册与全局入口注释

本注释围绕 jwx 根包入口、全局设置、格式猜测、JWA 算法注册表与基础编码实现展开。所有节选均来自固定提交 `0a1397fdce4e9c960859d246b66fb051bec5a760`（标签 `v4.7.2`）的归档原文，仅静态阅读，未安装、未编译、未执行、未实测。每处节选保留原文逐行内容，下面的中文说明只讨论静态可见的默认值、分支和边界。

## 01. 包级技术与构建前提

原文件 `jwx.go` L6-28：
```go
// Package jwx contains tools that deal with the various JWx (JOSE)
// technologies such as JWT, JWS, JWE, etc in Go.
//
//	JWS (https://tools.ietf.org/html/rfc7515)
//	JWE (https://tools.ietf.org/html/rfc7516)
//	JWK (https://tools.ietf.org/html/rfc7517)
//	JWA (https://tools.ietf.org/html/rfc7518)
//	JWT (https://tools.ietf.org/html/rfc7519)
//
// # Requirements
//
// v4 requires Go 1.26.10 or later (see go.mod for the exact minimum) and uses
// the encoding/json/v2 API. Whether that needs extra build configuration
// depends on the toolchain:
//
//   - Go 1.27 and later ship encoding/json/v2 in the standard library. Build
//     normally and leave GOEXPERIMENT unset. Naming an experiment the
//     toolchain already ships rebuilds the standard library under a
//     non-default configuration for no benefit.
//   - Go 1.26 keeps encoding/json/v2 behind GOEXPERIMENT=jsonv2, which must be
//     set for every `go build`, `go test`, `go run`, and `go generate`
//     invocation. Without it the toolchain reports `build constraints exclude
//     all Go files` and the module will not build.
```

包文档把 JWS、JWE、JWK、JWA、JWT 五个 RFC 并列为本库的对象范围，并明确 v4 至少要求 Go 1.26.10。Go 1.26 必须为每条构建、测试和生成命令开启 jsonv2 实验开关，Go 1.27 则默认自带 encoding/json/v2；这意味着同一份源码在两类工具链上的可见构建行为不同，静态阅读时不能把 Go 1.27 的默认条件外推到所有环境。

## 02. 缓冲区取向的全局设计决定

原文件 `jwx.go` L48-72：
```go
// implementationNoteStreaming documents a library-wide design decision:
// jwx remains buffer-oriented for parse/sign/verify/encrypt/decrypt paths
// even when an io.Reader helper exists as an input convenience.
//
// We investigated true streaming support across the core packages and
// companion modules, including PQC algorithms. Some signature families can
// share an incremental core because the underlying crypto signs or verifies a
// digest or other compact representative rather than the full message:
// HMAC, RSA, ECDSA, ES256K, and the composite-signature companion all fit
// that model. ML-DSA is also more nuanced than its top-level message-based
// API suggests because the underlying library supports external-mu signing.
//
// That is still not enough for a coherent library-wide streaming design.
// Other supported signature algorithms such as Ed25519 and Ed448 are exposed
// as whole-message operations at the crypto-library surface, and JWE content
// encryption is the decisive blocker: the supported content-encryption stack,
// especially AES-GCM via cipher.AEAD, is fundamentally exposed through
// one-shot buffer APIs. As long as any required primitive in the supported
// stack remains non-streaming, true streaming support would force split code
// paths and algorithm-specific execution models.
//
// jwx intentionally avoids that divergence. Until the full supported
// primitive set supports a coherent streaming model end to end, the public
// JOSE operations stay byte-slice/buffer oriented.
type implementationNoteStreaming struct{}
```

该内部说明明确声称库在解析、签名、验签、加解密路径上保持面向缓冲区，即使存在 io.Reader 辅助入口也不等于端到端流式处理。注释给出的技术理由是部分签名族与 AES-GCM 等底层原语只提供一次性缓冲区接口；因此阅读上层 Reader API 时，必须把它理解为输入便利层，而不是内存占用上界或流式密码学保证。

## 03. jwx.Settings 的两阶段校验与应用

原文件 `jwx.go` L76-113：
```go
// Settings configures global settings for the jwx package.
//
// All options accepted here have process-global effect and are intended
// to be applied exactly once at program startup, before any goroutine
// begins parsing JWx payloads. See the godoc on individual GlobalOption
// constructors (e.g. [WithUseNumber]) for the concurrency contract of
// each setting.
//
// Returns a non-nil error and applies no changes if any option fails
// validation (for example, a nil [WithBase64Encoder] or [WithBase64Decoder]).
func Settings(options ...GlobalOption) error {
	// Validate first so the call is all-or-nothing on error.
	// For interface-typed options, a nil value is unwrapped when passed
	// through any, so option.Get returns ok=false — treat that as "nil".
	for _, opt := range options {
		switch opt.Ident() {
		case identBase64Encoder{}:
			if v, ok := option.Get[Base64Encoder](opt); !ok || v == nil {
				return fmt.Errorf(`jwx.Settings: WithBase64Encoder must not be nil`)
			}
		case identBase64Decoder{}:
			if v, ok := option.Get[Base64Decoder](opt); !ok || v == nil {
				return fmt.Errorf(`jwx.Settings: WithBase64Decoder must not be nil`)
			}
		}
	}

	for _, opt := range options {
		switch opt.Ident() {
		case identUseNumber{}:
			json.SetUseNumber(option.MustGet[bool](opt))
		case identBase64Encoder{}:
			base64.SetEncoder(option.MustGet[Base64Encoder](opt))
		case identBase64Decoder{}:
			base64.SetDecoder(option.MustGet[Base64Decoder](opt))
		}
	}
	return nil
```

Settings 先遍历所有选项做空值校验，再在第二阶段统一写入，因此任一编码器或解码器选项为 nil 时整次调用失败且不产生部分修改。它修改的 UseNumber、Base64 编码器和解码器都是进程级全局状态；文档要求调用方在启动阶段一次性配置，并提示运行期并发解析可能看到新旧值混合，这属于配置隔离问题而非加锁即可消除的语义风险。

## 04. WithUseNumber 的数值精度与并发契约

原文件 `options.go` L21-37：
```go
// WithUseNumber controls whether the jwx package should unmarshal
// JSON numbers in private/custom fields as json.Number instead of
// float64. This preserves numeric precision for large integers.
//
// This setting has process-global effect and must be applied once
// at program startup (typically from func init() or early in main())
// before any goroutine begins parsing JWx payloads. The underlying
// flag is read atomically, so toggling it at runtime is race-free,
// but any in-flight or subsequent decoders will observe a mix of
// float64 and json.Number values in concurrently-decoded custom
// fields — callers that type-assert on those values will break
// non-deterministically. There is no per-call override.
//
// Default is false.
func WithUseNumber(v bool) GlobalOption {
	return &globalOption{option.New(identUseNumber{}, v)}
}
```

WithUseNumber 控制自定义或私有 JSON 字段中的数字是保留为 json.Number 还是 float64，默认关闭。文档明确指出底层标志虽然原子读取无数据竞争，但并发解码时不同调用会看到不同类型，依赖类型断言的上层代码可能非确定失败；精度保护与类型稳定性之间存在权衡，且没有逐调用覆盖接口。

## 05. 全局 Base64 编解码器覆盖

原文件 `options.go` L41-70：
```go
// WithBase64Encoder replaces the base64 encoder used by the library.
// The default implementation uses encoding/base64.RawURLEncoding.
//
// This setting has process-global effect and must be applied once
// at program startup (typically from func init() or early in main())
// before any goroutine begins encoding JWx payloads. The underlying
// encoder is read atomically, so swapping it at runtime is race-free,
// but any in-flight or subsequent encoders will observe a mix of
// backends in concurrently-encoded outputs. There is no per-call
// override at this layer; per-operation overrides exist on the
// jws/jwt packages (see jws.WithBase64Encoder / jwt.WithBase64Encoder).
func WithBase64Encoder(v Base64Encoder) GlobalOption {
	return &globalOption{option.New(identBase64Encoder{}, v)}
}

type identBase64Decoder struct{}

// WithBase64Decoder replaces the base64 decoder used by the library.
// The default implementation detects the encoding variant of the input
// and decodes accordingly.
//
// This setting has process-global effect and must be applied once
// at program startup (typically from func init() or early in main())
// before any goroutine begins decoding JWx payloads. The underlying
// decoder is read atomically, so swapping it at runtime is race-free,
// but any in-flight or subsequent decoders will observe a mix of
// backends for concurrently-decoded inputs. There is no per-call
// override.
func WithBase64Decoder(v Base64Decoder) GlobalOption {
	return &globalOption{option.New(identBase64Decoder{}, v)}
```

默认编码器是 encoding/base64.RawURLEncoding，默认解码器会探测编码变体；两个设置都通过原子读取避免数据竞争，但进程全局替换会让并发操作混合使用不同后端。文档还指出 jws 与 jwt 存在逐操作覆盖入口，而最底层内部 base64 层没有逐调用覆盖，因此调用方若不显式传入操作级选项，就无法把编码行为限定在单次调用内。

## 06. GuessFormat 的启发式分支

原文件 `format.go` L52-103：
```go
func GuessFormat(payload []byte) FormatKind {
	// The check against kty, keys, and aud are something this library
	// made up. for the distinctions between JWE and JWS, we used
	// https://datatracker.ietf.org/doc/html/rfc7516#section-9.
	//
	// The above RFC described several ways to distinguish between
	// a JWE and JWS JSON, but we're only using one of them

	payload = bytes.TrimSpace(payload)
	if len(payload) <= 0 {
		return UnknownFormat
	}

	if payload[0] != tokens.OpenCurlyBracket {
		// Compact format. It's probably a JWS or JWE
		sep := []byte{tokens.Period} // I want to const this :/

		// Note: this counts the number of occurrences of the
		// separator, but the RFC talks about the number of segments.
		// number of tokens.Period == segments - 1, so that's why we have 2 and 4 here
		switch count := bytes.Count(payload, sep); count {
		case 2:
			return JWS
		case 4:
			return JWE
		default:
			return InvalidFormat
		}
	}

	// If we got here, we probably have JSON.
	var h formatHint
	if err := json.Unmarshal(payload, &h); err != nil {
		return UnknownFormat
	}

	if h.Audience != nil {
		return JWT
	}
	if h.KeyType != nil {
		return JWK
	}
	if h.Keys != nil {
		return JWKS
	}
	if h.Ciphertext != nil {
		return JWE
	}
	if h.Signatures != nil && h.Payload != nil {
		return JWS
	}
	return UnknownFormat
```

GuessFormat 先去除首尾空白，再按首个非空白字节是否为左花括号分流。紧凑格式只统计句点数量，2 个点判 JWS、4 个点判 JWE，其余判无效；JSON 则按 aud、kty、keys、ciphertext、signatures 与 payload 的字段存在顺序猜测类型。这里只检查字段是否存在而不验证完整结构或业务语义，因此它适合作为路由提示，不能替代对应包的严格解析与认证。

## 07. 算法名校验与错误预览上限

原文件 `jwa/jwa.go` L13-63：
```go
const maxKeyAlgorithmErrorPreview = 64

// KeyAlgorithm is a workaround for jwk.Key being able to contain different
// types of algorithms in its `alg` field.
//
// Previously the storage for the `alg` field was represented as a string,
// but this caused some users to wonder why the field was not typed appropriately
// like other fields.
//
// Ideally we would like to keep track of Signature Algorithms and
// Key Encryption Algorithms separately, and force the APIs to
// type-check at compile time, but this allows users to pass a value from a
// jwk.Key directly
type KeyAlgorithm interface {
	String() string
	IsDeprecated() bool
}

var errInvalidKeyAlgorithm = errors.New(`invalid key algorithm`)

func ErrInvalidKeyAlgorithm() error {
	return errInvalidKeyAlgorithm
}

func formatInvalidKeyAlgorithmValue(v string) string {
	// Collect at most maxKeyAlgorithmErrorPreview decoded runes without
	// materializing []rune(v) for the whole string. For an
	// attacker-controllable v this bounds the transient allocation to
	// the preview window rather than the entire input.
	//
	// Ranging over a string decodes invalid UTF-8 to utf8.RuneError
	// (U+FFFD), so the preview is byte-for-byte identical to the naive
	// string([]rune(v)[:maxKeyAlgorithmErrorPreview]) implementation,
	// including the U+FFFD substitution for malformed bytes within the
	// window.
	preview := make([]rune, 0, maxKeyAlgorithmErrorPreview)
	truncated := false
	for _, r := range v {
		if len(preview) == maxKeyAlgorithmErrorPreview {
			truncated = true
			break
		}
		preview = append(preview, r)
	}
	if !truncated {
		// v has maxKeyAlgorithmErrorPreview runes or fewer: render in full.
		return fmt.Sprintf("%q", v)
	}

	return fmt.Sprintf("%q", string(preview)+`...`)
}
```

格式化非法算法名时最多收集 64 个解码后的 rune，超过部分用省略号表示，避免对攻击者可控的长字符串整体构造 rune 切片。注释还说明非法 UTF-8 会按 range 语义替换为 U+FFFD，保持与简单截断实现一致；这体现错误诊断输出本身也有内存与日志膨胀边界。

## 08. 三种算法类别共享单一命名空间

原文件 `jwa/jwa.go` L65-108：
```go
// algorithmKind tags entries in the shared algRegistry so the
// per-kind public Register/Lookup/Unregister/<Kind>s functions can
// dispatch through one map without losing the typed identity of each
// algorithm.
type algorithmKind uint8

const (
	algKindUnknown algorithmKind = iota
	algKindSignature
	algKindKeyEncryption
	algKindContentEncryption
)

func (k algorithmKind) String() string {
	switch k {
	case algKindSignature:
		return "SignatureAlgorithm"
	case algKindKeyEncryption:
		return "KeyEncryptionAlgorithm"
	case algKindContentEncryption:
		return "ContentEncryptionAlgorithm"
	default:
		return "unknown algorithm kind"
	}
}

type algRegistryEntry struct {
	kind    algorithmKind
	alg     KeyAlgorithm
	builtin bool
}

// algRegistry is the single shared namespace for the three
// KeyAlgorithm-implementing kinds. Independent per-kind maps would
// let an extension register the same name as both (say) a
// SignatureAlgorithm and a KeyEncryptionAlgorithm, after which
// KeyAlgorithmFrom("X") would resolve to whichever kind was tried
// first — silently flipping with import order. Funnelling all three
// through one map turns that collision into a loud Register* error
// at the conflicting init() call site.
var (
	muAlgRegistry sync.RWMutex
	algRegistry   = map[string]algRegistryEntry{}
)
```

签名、密钥加密和内容加密算法虽然有各自类型，但注册表统一为按名称索引的 algRegistry，并记录类别与是否为内置值。注释解释若拆成独立映射，同名跨类别注册会在 KeyAlgorithmFrom 中依赖查找顺序，污染解析结果；统一表把冲突提前变成注册期错误，同时保留算法强类型身份。

## 09. registerAlgorithm 的覆盖与拒绝规则

原文件 `jwa/jwa.go` L110-143：
```go
// registerAlgorithm is the shared backend for the three public
// Register{Signature,KeyEncryption,ContentEncryption}Algorithm
// functions.
//
// Behavior:
//   - Re-registering the exact same value (same kind, same alg) is a
//     no-op. Mirrors the pre-unification behavior where calling
//     RegisterSignatureAlgorithm(ES256()) twice was harmless.
//   - Cross-kind collision is rejected with a structured error
//     naming both the existing kind and the requested kind.
//   - Replacing a built-in is rejected with the existing
//     "reserved for a built-in value" error.
//   - Same-kind, non-builtin re-registration with a different value
//     silently overwrites. This preserves the pre-unification
//     behavior of the per-kind Register* functions; tightening this
//     is a separate UX concern.
func registerAlgorithm(kind algorithmKind, alg KeyAlgorithm) error {
	name := alg.String()
	muAlgRegistry.Lock()
	defer muAlgRegistry.Unlock()
	if existing, ok := algRegistry[name]; ok {
		if existing.kind == kind && existing.alg == alg {
			return nil
		}
		if existing.kind != kind {
			return fmt.Errorf(`jwa: %q is already registered as %s; cannot register as %s`, name, existing.kind, kind)
		}
		if existing.builtin {
			return fmt.Errorf(`jwa: %s %q is reserved for a built-in value`, kind, name)
		}
	}
	algRegistry[name] = algRegistryEntry{kind: kind, alg: alg}
	return nil
}
```

同一类别、同一算法值重复注册直接返回成功；跨类别同名注册报错并同时指出已有类别与目标类别；试图改写内置算法报保留错误；同类别但不同值的非内置算法会被静默覆盖。最后一点是静态可见的扩展面：扩展模块可通过重新注册同名非内置算法替换其元数据，调用方需要控制 init 顺序与扩展信任。

## 10. 内置标记、注销与按类枚举

原文件 `jwa/jwa.go` L145-198：
```go
// markBuiltin flips the builtin flag on an already-registered name.
// Called by the per-kind generated init() after the bulk Register*
// pass, preserving the existing two-phase init pattern.
func markBuiltin(name string) {
	muAlgRegistry.Lock()
	defer muAlgRegistry.Unlock()
	if entry, ok := algRegistry[name]; ok {
		entry.builtin = true
		algRegistry[name] = entry
	}
}

// unregisterAlgorithm is the shared backend for the three public
// Unregister*Algorithm functions. No-op for built-ins, no-op for a
// kind mismatch, no-op for unknown names — same surface contract as
// the pre-unification per-kind Unregister*.
func unregisterAlgorithm(kind algorithmKind, name string) {
	muAlgRegistry.Lock()
	defer muAlgRegistry.Unlock()
	if entry, ok := algRegistry[name]; ok && entry.kind == kind && !entry.builtin {
		delete(algRegistry, name)
	}
}

// lookupAlgorithm returns the registered KeyAlgorithm for name iff it
// is registered as the requested kind. Used by the per-kind
// generated Lookup* wrappers.
func lookupAlgorithm(kind algorithmKind, name string) (KeyAlgorithm, bool) {
	muAlgRegistry.RLock()
	defer muAlgRegistry.RUnlock()
	if entry, ok := algRegistry[name]; ok && entry.kind == kind {
		return entry.alg, true
	}
	return nil, false
}

// listAlgorithmsByKind returns every registered algorithm of the
// given kind, sorted by name. Used by the per-kind generated
// <Kind>s() functions. The pre-unification implementation kept a
// dedicated cached slice rebuilt on each Register/Unregister; here
// we just iterate the shared map and sort, which is cheap for the
// <50-entry registries jwa exposes.
func listAlgorithmsByKind(kind algorithmKind) []KeyAlgorithm {
	muAlgRegistry.RLock()
	defer muAlgRegistry.RUnlock()
	out := make([]KeyAlgorithm, 0, len(algRegistry))
	for _, entry := range algRegistry {
		if entry.kind == kind {
			out = append(out, entry.alg)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].String() < out[j].String() })
	return out
}
```

markBuiltin 在批量注册之后给内置项打标，形成两阶段初始化；注销只删除类别匹配且非内置的条目，因此内置算法无法被 Unregister 移除。查找要求类别匹配，枚举按名称排序返回快照；这些函数都受读写锁保护，但枚举结果是当前注册状态的静态切片，不承诺后续并发注册可见性。

## 11. KeyAlgorithmFrom 的输入归一化与拒绝路径

原文件 `jwa/jwa.go` L200-243：
```go
// KeyAlgorithmFrom takes either a string, `jwa.SignatureAlgorithm`,
// `jwa.KeyEncryptionAlgorithm`, or `jwa.ContentEncryptionAlgorithm`,
// and returns a `jwa.KeyAlgorithm`.
//
// String inputs resolve through the shared algorithm registry: the
// returned KeyAlgorithm holds the concrete typed value (Signature,
// KeyEncryption, or ContentEncryption) for whichever kind owns the
// name. Cross-kind name reuse is structurally impossible — the
// registry refuses it at registration time — so KeyAlgorithmFrom no
// longer needs precedence rules.
//
// Typed inputs whose String() is empty (for example a zero-value
// `var sa jwa.SignatureAlgorithm`) are rejected with
// ErrInvalidKeyAlgorithm. Without this check the typed arms accepted
// names that would never resolve through any registry, surfacing as
// confusing failures far from the call site.
func KeyAlgorithmFrom(v any) (KeyAlgorithm, error) {
	switch v := v.(type) {
	case SignatureAlgorithm:
		if v.String() == "" {
			return nil, fmt.Errorf(`invalid key value: zero-value %T: %w`, v, errInvalidKeyAlgorithm)
		}
		return v, nil
	case KeyEncryptionAlgorithm:
		if v.String() == "" {
			return nil, fmt.Errorf(`invalid key value: zero-value %T: %w`, v, errInvalidKeyAlgorithm)
		}
		return v, nil
	case ContentEncryptionAlgorithm:
		if v.String() == "" {
			return nil, fmt.Errorf(`invalid key value: zero-value %T: %w`, v, errInvalidKeyAlgorithm)
		}
		return v, nil
	case string:
		muAlgRegistry.RLock()
		entry, ok := algRegistry[v]
		muAlgRegistry.RUnlock()
		if !ok {
			return nil, fmt.Errorf(`invalid key value: %s: %w`, formatInvalidKeyAlgorithmValue(v), errInvalidKeyAlgorithm)
		}
		return entry.alg, nil
	default:
		return nil, fmt.Errorf(`invalid key type: %T: %w`, v, errInvalidKeyAlgorithm)
	}
```

KeyAlgorithmFrom 接受字符串或三种强类型算法；强类型但 String 为空（零值）会被拒绝，避免一个永远无法在注册表中解析的名称流向后续阶段。字符串输入查找共享注册表，未知名称返回带截断预览的无效算法错误；其他类型直接报类型错误，因此这里不会猜测或回退到默认算法。

## 12. 15 个内置签名算法

原文件 `jwa/signature_gen.go` L12-37：
```go
func init() {
	// builtin values for SignatureAlgorithm
	algorithms := make([]SignatureAlgorithm, 15)
	algorithms[0] = NewSignatureAlgorithm("ES256")
	algorithms[1] = NewSignatureAlgorithm("ES384")
	algorithms[2] = NewSignatureAlgorithm("ES512")
	algorithms[3] = NewSignatureAlgorithm("EdDSA", WithDeprecated(true))
	algorithms[4] = NewSignatureAlgorithm("Ed25519")
	algorithms[5] = NewSignatureAlgorithm("HS256", WithIsSymmetric(true))
	algorithms[6] = NewSignatureAlgorithm("HS384", WithIsSymmetric(true))
	algorithms[7] = NewSignatureAlgorithm("HS512", WithIsSymmetric(true))
	algorithms[8] = NewSignatureAlgorithm("none")
	algorithms[9] = NewSignatureAlgorithm("PS256")
	algorithms[10] = NewSignatureAlgorithm("PS384")
	algorithms[11] = NewSignatureAlgorithm("PS512")
	algorithms[12] = NewSignatureAlgorithm("RS256")
	algorithms[13] = NewSignatureAlgorithm("RS384")
	algorithms[14] = NewSignatureAlgorithm("RS512")

	if err := RegisterSignatureAlgorithm(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin SignatureAlgorithm: %s", err))
	}
	for _, alg := range algorithms {
		markBuiltin(alg.String())
	}
}
```

内置列表包含 ES256、ES384、ES512，EdDSA 与 Ed25519，HS256、HS384、HS512，none，以及 PS 与 RS 的 256、384、512 系列。EdDSA 在构造时带 deprecated 标记，HS 系列标记为对称；none 也被注册为合法算法对象，因此注册表层面允许它存在，是否拒绝使用由上层签发与验签流程决定。

## 13. EdDSA 弃用名与 Ed25519 名称分离

原文件 `jwa/signature_gen.go` L54-62：
```go
// EdDSA returns an object representing EdDSA signature algorithms (deprecated by RFC 9864, use EdDSAEd25519 or EdDSAEd448).
func EdDSA() SignatureAlgorithm {
	return lookupBuiltinSignatureAlgorithm("EdDSA")
}

// EdDSAEd25519 returns an object representing EdDSA signature algorithm using Ed25519 (RFC 9864). The function name is tentative and may change in future releases.
func EdDSAEd25519() SignatureAlgorithm {
	return lookupBuiltinSignatureAlgorithm("Ed25519")
}
```

EdDSA 构造函数注明已由 RFC 9864 弃用，而 EdDSAEd25519 实际返回名称 Ed25519 的对象。两者是注册表中不同的算法名，后续验签文档也强调 EdDSA 与 Ed25519 不互为别名。调用方不能依赖把 EdDSA 头自动解释为 Ed25519，必须显式选择并匹配算法名。

## 14. 签名算法注册边界与 JSON 解码

原文件 `jwa/signature_gen.go` L172-228：
```go
// RegisterSignatureAlgorithm registers a new SignatureAlgorithm. The signature value must be immutable
// and safe to be used by multiple goroutines, as it is going to be shared with all other users of this library.
//
// Registration is process-global. Built-in identifiers such as RS256 are
// reserved and cannot be replaced by callers after init has completed; use a
// distinct name for third-party algorithms.
//
// SignatureAlgorithm, KeyEncryptionAlgorithm, and ContentEncryptionAlgorithm
// share a single algorithm-name namespace so that KeyAlgorithmFrom can
// resolve unambiguously. Registering a name that is already registered as a
// different kind returns an error naming both the existing and the requested
// kind.
func RegisterSignatureAlgorithm(algorithms ...SignatureAlgorithm) error {
	for _, alg := range algorithms {
		if err := registerAlgorithm(algKindSignature, alg); err != nil {
			return err
		}
	}
	return nil
}

// UnregisterSignatureAlgorithm unregisters a SignatureAlgorithm from its known database.
// Non-existent entries, as well as built-in algorithms will silently be ignored.
func UnregisterSignatureAlgorithm(algorithms ...SignatureAlgorithm) {
	for _, alg := range algorithms {
		unregisterAlgorithm(algKindSignature, alg.String())
	}
}

// SignatureAlgorithms returns a list of all available values for SignatureAlgorithm.
func SignatureAlgorithms() []SignatureAlgorithm {
	raw := listAlgorithmsByKind(algKindSignature)
	out := make([]SignatureAlgorithm, len(raw))
	for i, alg := range raw {
		out[i] = alg.(SignatureAlgorithm)
	}
	return out
}

// MarshalJSON serializes the SignatureAlgorithm object to a JSON string.
func (s SignatureAlgorithm) MarshalJSON() ([]byte, error) {
	return json.Marshal(s.String())
}

// UnmarshalJSON deserializes the JSON string to a SignatureAlgorithm object.
func (s *SignatureAlgorithm) UnmarshalJSON(data []byte) error {
	var name string
	if err := json.Unmarshal(data, &name); err != nil {
		return fmt.Errorf(`failed to unmarshal SignatureAlgorithm: %w`, err)
	}
	v, ok := LookupSignatureAlgorithm(name)
	if !ok {
		return fmt.Errorf(`unknown SignatureAlgorithm: %q`, name)
	}
	*s = v
	return nil
}
```

RegisterSignatureAlgorithm 把内置名占位语义与共享命名空间约束写入文档；Unregister 对不存在项和内置项静默忽略。JSON 解码会先按字符串读取，再查注册表，未知名称直接报 unknown SignatureAlgorithm；因此算法字段不会被无校验地保存为任意字符串，反序列化阶段就会拒绝未注册标识。

## 15. 五种内置密钥类型

原文件 `jwa/key_type_gen.go` L21-36：
```go
func init() {
	// builtin values for KeyType
	algorithms := make([]KeyType, 5)
	algorithms[0] = NewKeyType("AKP")
	algorithms[1] = NewKeyType("EC")
	algorithms[2] = NewKeyType("OKP")
	algorithms[3] = NewKeyType("oct")
	algorithms[4] = NewKeyType("RSA")

	if err := RegisterKeyType(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin KeyType: %s", err))
	}
	for _, alg := range algorithms {
		builtinKeyType[alg.String()] = struct{}{}
	}
}
```

KeyType 注册表包含 AKP、EC、OKP、oct、RSA，其中 AKP 注释说明用于后量子 KEM 或签名密钥。初始化完成后记录内置集合；之后的注册函数会拒绝覆盖内置 KeyType 的不同值。key_type 是 JWK 解析分派与密钥形状检查的根标识，错误或未知 kty 会直接影响后续能否识别密钥。

## 16. 25 个内置密钥加密算法

原文件 `jwa/key_encryption_gen.go` L13-48：
```go
func init() {
	// builtin values for KeyEncryptionAlgorithm
	algorithms := make([]KeyEncryptionAlgorithm, 25)
	algorithms[0] = NewKeyEncryptionAlgorithm(tokens.A128GCMKW, WithIsSymmetric(true))
	algorithms[1] = NewKeyEncryptionAlgorithm(tokens.A128KW, WithIsSymmetric(true))
	algorithms[2] = NewKeyEncryptionAlgorithm(tokens.A192GCMKW, WithIsSymmetric(true))
	algorithms[3] = NewKeyEncryptionAlgorithm(tokens.A192KW, WithIsSymmetric(true))
	algorithms[4] = NewKeyEncryptionAlgorithm(tokens.A256GCMKW, WithIsSymmetric(true))
	algorithms[5] = NewKeyEncryptionAlgorithm(tokens.A256KW, WithIsSymmetric(true))
	algorithms[6] = NewKeyEncryptionAlgorithm(tokens.DIRECT, WithIsSymmetric(true))
	algorithms[7] = NewKeyEncryptionAlgorithm(tokens.ECDH_ES)
	algorithms[8] = NewKeyEncryptionAlgorithm(tokens.ECDH_ES_A128KW)
	algorithms[9] = NewKeyEncryptionAlgorithm(tokens.ECDH_ES_A192KW)
	algorithms[10] = NewKeyEncryptionAlgorithm(tokens.ECDH_ES_A256KW)
	algorithms[11] = NewKeyEncryptionAlgorithm(tokens.HPKE_0_KE)
	algorithms[12] = NewKeyEncryptionAlgorithm(tokens.HPKE_1_KE)
	algorithms[13] = NewKeyEncryptionAlgorithm(tokens.HPKE_2_KE)
	algorithms[14] = NewKeyEncryptionAlgorithm(tokens.HPKE_3_KE)
	algorithms[15] = NewKeyEncryptionAlgorithm(tokens.HPKE_4_KE)
	algorithms[16] = NewKeyEncryptionAlgorithm(tokens.HPKE_7_KE)
	algorithms[17] = NewKeyEncryptionAlgorithm(tokens.PBES2_HS256_A128KW, WithIsSymmetric(true))
	algorithms[18] = NewKeyEncryptionAlgorithm(tokens.PBES2_HS384_A192KW, WithIsSymmetric(true))
	algorithms[19] = NewKeyEncryptionAlgorithm(tokens.PBES2_HS512_A256KW, WithIsSymmetric(true))
	algorithms[20] = NewKeyEncryptionAlgorithm(tokens.RSA1_5, WithDeprecated(true))
	algorithms[21] = NewKeyEncryptionAlgorithm(tokens.RSA_OAEP)
	algorithms[22] = NewKeyEncryptionAlgorithm(tokens.RSA_OAEP_256)
	algorithms[23] = NewKeyEncryptionAlgorithm(tokens.RSA_OAEP_384)
	algorithms[24] = NewKeyEncryptionAlgorithm(tokens.RSA_OAEP_512)

	if err := RegisterKeyEncryptionAlgorithm(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin KeyEncryptionAlgorithm: %s", err))
	}
	for _, alg := range algorithms {
		markBuiltin(alg.String())
	}
}
```

列表覆盖 AES-GCM 包裹、AES-KW、直接使用 CEK 的 dir、ECDH-ES 系列、HPKE 多个模式、PBES2 口令系列、已弃用的 RSA1_5 以及 RSA-OAEP 各哈希变体。对称算法带 IsSymmetric 标记，RSA1_5 带 deprecated 标记；其中 RSA1_5 和 HPKE 的实际使用还会受到 JWE 层算法校验、单接收者条件与扩展模块可用性的共同约束。

## 17. 六种内置内容加密算法

原文件 `jwa/content_encryption_gen.go` L13-29：
```go
func init() {
	// builtin values for ContentEncryptionAlgorithm
	algorithms := make([]ContentEncryptionAlgorithm, 6)
	algorithms[0] = NewContentEncryptionAlgorithm(tokens.A128CBC_HS256)
	algorithms[1] = NewContentEncryptionAlgorithm(tokens.A128GCM)
	algorithms[2] = NewContentEncryptionAlgorithm(tokens.A192CBC_HS384)
	algorithms[3] = NewContentEncryptionAlgorithm(tokens.A192GCM)
	algorithms[4] = NewContentEncryptionAlgorithm(tokens.A256CBC_HS512)
	algorithms[5] = NewContentEncryptionAlgorithm(tokens.A256GCM)

	if err := RegisterContentEncryptionAlgorithm(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin ContentEncryptionAlgorithm: %s", err))
	}
	for _, alg := range algorithms {
		markBuiltin(alg.String())
	}
}
```

内容加密注册表包含三种 AES-GCM 与三种 AES-CBC-HMAC 组合，名称在解析 JSON 时同样必须命中注册表。JWE 的内容加密实现依赖算法具体要求的 CEK 长度、IV 长度、认证标签长度及 CBC 的 MAC 截断规则；这里只负责登记合法名称，具体尺寸约束在 content cipher 构造和加密入口中再次校验。

## 18. 椭圆曲线名称与内置集合

原文件 `jwa/elliptic_gen.go` L21-37：
```go
func init() {
	// builtin values for EllipticCurveAlgorithm
	algorithms := make([]EllipticCurveAlgorithm, 6)
	algorithms[0] = NewEllipticCurveAlgorithm("Ed25519")
	algorithms[1] = NewEllipticCurveAlgorithm("P-256")
	algorithms[2] = NewEllipticCurveAlgorithm("P-384")
	algorithms[3] = NewEllipticCurveAlgorithm("P-521")
	algorithms[4] = NewEllipticCurveAlgorithm("X25519")
	algorithms[5] = NewEllipticCurveAlgorithm("X448")

	if err := RegisterEllipticCurveAlgorithm(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin EllipticCurveAlgorithm: %s", err))
	}
	for _, alg := range algorithms {
		builtinEllipticCurveAlgorithm[alg.String()] = struct{}{}
	}
}
```

内置曲线名为 Ed25519、P-256、P-384、P-521、X25519、X448。后两者服务于 ECDH 或 HPKE 类场景，前几项服务于签名或密钥模型；注意 Ed25519 同时出现在签名算法名和曲线名中，但它们属于不同注册表与不同类型。扩展模块可以为非标准曲线补充注册与点校验器。

## 19. Go 1.27 构建标签下的 ML-DSA 注册

原文件 `jwa/signature_go127_gen.go` L1-24：
```go
//go:build go1.27

// Code generated by tools/cmd/genjwa/main.go. DO NOT EDIT.

package jwa

import (
	"fmt"
)

func init() {
	// builtin values for SignatureAlgorithm
	algorithms := make([]SignatureAlgorithm, 3)
	algorithms[0] = NewSignatureAlgorithm("ML-DSA-44")
	algorithms[1] = NewSignatureAlgorithm("ML-DSA-65")
	algorithms[2] = NewSignatureAlgorithm("ML-DSA-87")

	if err := RegisterSignatureAlgorithm(algorithms...); err != nil {
		panic(fmt.Sprintf("jwa: failed to register builtin SignatureAlgorithm: %s", err))
	}
	for _, alg := range algorithms {
		markBuiltin(alg.String())
	}
}
```

文件顶部使用 go1.27 构建标签，因此在更低工具链上整个文件不参与编译，ML-DSA 算法名也不会进入内置表。启用时注册 ML-DSA-44、ML-DSA-65、ML-DSA-87 并标记为内置；后续签名器初始化跳过已有用途专用实现，避免依赖同包文件初始化顺序。
