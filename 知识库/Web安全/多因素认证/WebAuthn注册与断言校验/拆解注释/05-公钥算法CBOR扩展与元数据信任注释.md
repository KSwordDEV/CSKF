# 注释 05：公钥算法校验、CBOR 解码边界、扩展输出、元数据信任与 Related Origins

本注释静态阅读 WebAuthn 库中与密码材料和信任判断相关的支撑层：`webauthncose` 如何解析并门控 COSE 公钥与算法、`webauthncbor` 如何限定 CBOR 解码边界；`SessionExtensions`／`AuthenticationExtensionsClientOutputs.Verify`／`AuthenticatorExtensionOutputs` 如何记录请求的扩展并核对输出；元数据校验如何按 AAGUID 或证书密钥标识符查条目、检查证明类型、状态报告、信任锚与扩展校验；状态报告的生效、当前状态选择与期望／禁止状态匹配；元数据语句如何构造证书验证器；以及 Related Origins 文档的构造、归一化与缓存元数据提供者的初始化流程。全部内容为静态阅读，未运行任何 Go 代码或元数据请求。

固定上游：

- `go-webauthn/webauthn`，标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`），提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`（提交信息 `release: v0.18.2 (#803)`，提交日期 2026-09-19），许可 BSD-3-Clause（仓库根 `LICENSE`），取得日期 2026-12-22。

原文件（路径相对归档根 `上游原文/WebAuthn-v0.18.2/`）：

- `protocol/webauthncose/webauthncose.go`（本页节选）
- `protocol/webauthncbor/webauthncbor.go`（本页节选）
- `protocol/extensions_session.go`（本页节选）
- `protocol/extensions_authenticator.go`（本页节选）
- `protocol/metadata.go`（本页节选）
- `protocol/related_origins.go`（本页节选）
- `metadata/metadata.go`（本页节选）
- `metadata/status.go`（本页节选）
- `metadata/providers/cached/provider.go`（本页节选）

对应主文章节：第 5 章（认证器数据与证明对象）、第 8 章（证明格式、证书链与元数据信任）、第 9 章（扩展、Related Origins 与持久化边界）。

说明：代码块为上游原文逐行节选（归档文件为 LF 行尾，未改动代码字符）；中文说明写在代码块后的条目里。行号均指固定提交中 `WebAuthn-v0.18.2/` 下的原文件行号，不是本页行号。全部判断来自静态阅读，未安装、编译、导入或运行 Go 工具链、本库、任何认证器或依赖模块，未执行任何注册、登录、证明或元数据校验，未实测。

---

## 1. 公钥解析、算法映射与 CBOR 解码边界

`webauthncose` 把 CBOR 编码的 COSE 公钥解析为 OKP、EC2、RSA 或 AKP 结构，并在返回前检查算法与曲线的绑定关系、坐标长度与点是否在曲线上；`webauthncbor` 用固定的 CTAP2 解码模式限定重复映射键、嵌套层数、不定长与标签，并区分“必须恰好一个 CBOR 项”和“读取第一个 CBOR 项并返回消耗长度”两种入口。

### 1.1 ParsePublicKey、FIDO 公钥解析与算法查询

解析入口先按 `kty` 分派到具体公钥结构并重新解码，再调用对应校验函数；FIDO U2F 断言使用独立的 P-256 未压缩点解析入口。

原文件 `protocol/webauthncose/webauthncose.go` L190-246：
```go
// ParsePublicKey figures out what kind of COSE material was provided and create the data for the new key.
func ParsePublicKey(keyBytes []byte) (publicKey any, err error) {
	pk := PublicKeyData{}

	if err = webauthncbor.Unmarshal(keyBytes, &pk); err != nil {
		return nil, ErrUnsupportedKey
	}

	switch COSEKeyType(pk.KeyType) {
	case OctetKey:
		var o OKPPublicKeyData

		if err = webauthncbor.Unmarshal(keyBytes, &o); err != nil {
			return nil, err
		}

		o.PublicKeyData = pk

		if err = validateOKPPublicKey(&o); err != nil {
			return nil, err
		}

		return o, nil
	case EllipticKey:
		var e EC2PublicKeyData

		if err = webauthncbor.Unmarshal(keyBytes, &e); err != nil {
			return nil, err
		}

		e.PublicKeyData = pk

		if err = validateEC2PublicKey(&e); err != nil {
			return nil, err
		}

		return e, nil
	case RSAKey:
		var r RSAPublicKeyData

		if err = webauthncbor.Unmarshal(keyBytes, &r); err != nil {
			return nil, err
		}

		r.PublicKeyData = pk

		if _, err = validateRSAPublicKey(&r); err != nil {
			return nil, err
		}

		return r, nil
	case AKP:
		return parseAKPPublicKey(pk, keyBytes)
	default:
		return nil, ErrUnsupportedKey
	}
}
```

要点：

1. `ParsePublicKey` 先把 `keyBytes` 解码为 `PublicKeyData`（只含 `KeyType`、`Algorithm` 等公共字段），失败统一返回 `ErrUnsupportedKey`。
2. 按 `COSEKeyType(pk.KeyType)` 分派：`OctetKey` 解码为 `OKPPublicKeyData`，`EllipticKey` 解码为 `EC2PublicKeyData`，`RSAKey` 解码为 `RSAPublicKeyData`，`AKP` 交给 `parseAKPPublicKey`，未知 `kty` 返回 `ErrUnsupportedKey`。
3. 每种具体结构重新解码同一份 `keyBytes`（以读取该类型的 `crv`、`x`、`y`、`n`、`e` 等字段），然后把第一次得到的 `PublicKeyData` 赋回嵌入字段，最后调用对应 `validate*` 函数。
4. 三类结构的校验函数都返回错误；RSA 校验返回的指数值被丢弃（只检查合法性）；AKP 分支直接返回辅助函数结果，不在本函数内二次校验。
5. 该函数只做格式与密钥参数合法性检查，不验证签名，也不访问元数据或信任锚。

原文件 `protocol/webauthncose/webauthncose.go` L248-280：
```go
// ParseFIDOPublicKey is only used when the appID extension is configured by the assertion response.
func ParseFIDOPublicKey(keyBytes []byte) (data EC2PublicKeyData, err error) {
	key, err := ecdh.P256().NewPublicKey(keyBytes)
	if err != nil {
		return data, fmt.Errorf("failed to parse FIDO public key: %w", err)
	}

	// Raw bytes for an uncompressed P-256 point: 0x04 || x(32) || y(32).
	raw := key.Bytes()

	return EC2PublicKeyData{
		PublicKeyData: PublicKeyData{
			KeyType:   int64(EllipticKey),
			Algorithm: int64(AlgES256),
		},
		Curve:  int64(P256),
		XCoord: raw[1 : 1+ecCoordSize],
		YCoord: raw[1+ecCoordSize:],
	}, nil
}

func VerifySignature(key any, data []byte, sig []byte) (bool, error) {
	switch k := key.(type) {
	case OKPPublicKeyData:
		return k.Verify(data, sig)
	case EC2PublicKeyData:
		return k.Verify(data, sig)
	case RSAPublicKeyData:
		return k.Verify(data, sig)
	default:
		return verifyAKPSignature(key, data, sig)
	}
}
```

要点：

1. `ParseFIDOPublicKey` 仅用于 AppID 扩展生效的断言；输入不是 COSE CBOR，而是 65 字节未压缩 P-256 点（`0x04 || x || y`）。
2. 解析通过 `ecdh.P256().NewPublicKey(keyBytes)` 完成；失败返回包装错误 `failed to parse FIDO public key`。
3. 返回值把 `KeyType` 固定为 `EllipticKey`、`Algorithm` 固定为 `AlgES256`、`Curve` 固定为 `P256`，坐标从 `key.Bytes()` 切出，每段 `ecCoordSize` 字节（32 字节）。
4. `VerifySignature` 按具体类型调用 `OKP`／`EC2`／`RSA` 的 `Verify` 方法；其余类型一律交给 `verifyAKPSignature`，未知类型不会在此被拒绝，而是由 AKP 验证路径返回错误。
5. 两个入口都不接收签名策略；ECDSA 签名编码策略在调用它们之前的 `keyVerifySignature` 中已处理。

原文件 `protocol/webauthncose/webauthncose.go` L393-418：
```go
// SigAlgFromCOSEAlg return which signature algorithm is being used from the COSE Key.
func SigAlgFromCOSEAlg(coseAlg COSEAlgorithmIdentifier) x509.SignatureAlgorithm {
	d, ok := COSESignatureAlgorithmDetails[coseAlg]
	if !ok {
		return x509.UnknownSignatureAlgorithm
	}

	return d.sigAlg
}

// HasherFromCOSEAlg returns the hashing interface to be used for a given COSE algorithm, and whether this library
// has one registered for it. An unregistered algorithm yields no hash rather than a substituted one, so a caller
// which reaches this with an algorithm it has not itself constrained cannot hash with an algorithm the credential
// never named.
//
// An algorithm which signs the message itself rather than a digest of it, such as ML-DSA, registers no hash and is
// reported the same way. The availability of the registered hash is what decides this rather than its presence, as
// constructing an unavailable hash panics.
func HasherFromCOSEAlg(coseAlg COSEAlgorithmIdentifier) (hash.Hash, bool) {
	d, ok := COSESignatureAlgorithmDetails[coseAlg]
	if !ok || !d.hash.Available() {
		return nil, false
	}

	return d.hash.New(), true
}
```

要点：

1. `SigAlgFromCOSEAlg` 在 `COSESignatureAlgorithmDetails` 中查表，返回对应的 `x509.SignatureAlgorithm`；未注册算法返回 `x509.UnknownSignatureAlgorithm`。
2. 证明格式处理器用它把 `attStmt.alg` 映射为证书验签算法，再交给 `certCheckSignature`；因此未知算法在格式处理器处就被拒绝。
3. `HasherFromCOSEAlg` 同样查表，但额外要求该算法关联的 `hash.Hash` 可用（`d.hash.Available()` 为真），否则返回 nil 与 false。
4. 注释说明：未注册的算法不返回替代哈希，避免调用方用凭据从未声明的算法计算哈希；像 ML-DSA 这类直接对消息签名而不预哈希的算法不注册哈希，也同样返回不支持。
5. 可用性检查是必要的，因为对不可用的哈希调用 `New()` 会导致 panic。

### 1.2 曲线绑定与 OKP／EC2／RSA 公钥校验

`validateKeyCurve` 按规范 §5.8.5 检查算法与 `crv` 的绑定；各公钥类型校验再把坐标长度、曲线成员关系或模数／指数合法性补上。

原文件 `protocol/webauthncose/webauthncose.go` L436-462：
```go
func validateKeyCurve(keyType string, algorithm, curve int64) error {
	alg := COSEAlgorithmIdentifier(algorithm)

	expected, ok := coseAlgorithmCurves[alg]
	if !ok {
		return nil
	}

	crv := COSEEllipticCurve(curve)

	if crv == expected.curve {
		return nil
	}

	// The zero value is the reserved curve identifier, which is how an absent crv parameter decodes.
	if crv == EllipticCurveReserved && !expected.required {
		return nil
	}

	specified := "curve " + crv.String()

	if crv == EllipticCurveReserved {
		specified = "no curve"
	}

	return ErrUnsupportedKey.WithDetails(fmt.Sprintf("%s key with algorithm %s must specify curve %s but it specified %s", keyType, alg, expected.curve, specified))
}
```

要点：

1. `validateKeyCurve` 按算法编号查 `coseAlgorithmCurves` 表；表中未覆盖的算法直接返回 nil（不做曲线绑定检查，交由后续算法支持检查处理）。
2. `crv` 等于该算法要求的曲线时通过；若 `crv` 为零值（保留曲线标识，等同于缺少 `crv` 参数）且该算法不要求必须携带 `crv`，也通过。
3. 其余情况返回 `ErrUnsupportedKey`，详情写明密钥类型、算法、期望曲线与实际“curve X”或“no curve”。
4. 错误详情由 `crv.String()` 生成曲线名称，零值特判为 `no curve`，保证错误文本不出现空的曲线名。

原文件 `protocol/webauthncose/webauthncose.go` L464-524：
```go
func validateOKPPublicKey(k *OKPPublicKeyData) error {
	// The algorithm is gated before anything else, as [validateEC2PublicKey] gates its own. Without this an OKP key
	// naming any algorithm at all is accepted and then verified with Ed25519 regardless of what it named, since
	// Ed25519 is the only OKP curve implemented. It also keeps an OKP key out of the case [validateKeyCurve] passes
	// over, because every algorithm accepted here is one that map covers.
	switch alg := COSEAlgorithmIdentifier(k.Algorithm); alg {
	case AlgEdDSA, AlgEd25519:
		// Both name the Ed25519 curve, the generic identifier by way of the crv parameter the next check enforces.
	default:
		return ErrUnsupportedAlgorithm.WithDetails(fmt.Sprintf("OKP key has unsupported algorithm %s", alg))
	}

	// The curve is checked before the key material so that both key structures report what the key declares about
	// itself before what it carries.
	if err := validateKeyCurve("OKP", k.Algorithm, k.Curve); err != nil {
		return err
	}

	if len(k.XCoord) != ed25519.PublicKeySize {
		return ErrUnsupportedKey.WithDetails(fmt.Sprintf("OKP key x coordinate has invalid length %d, expected %d", len(k.XCoord), ed25519.PublicKeySize))
	}

	return nil
}

func validateEC2PublicKey(k *EC2PublicKeyData) error {
	curve := ec2AlgCurve(k.Algorithm)
	if curve == nil {
		return ErrUnsupportedAlgorithm.WithDetails("Unsupported EC2 algorithm")
	}

	if err := validateKeyCurve("EC2", k.Algorithm, k.Curve); err != nil {
		return err
	}

	byteLen := (curve.Params().BitSize + 7) / 8

	if len(k.XCoord) != byteLen || len(k.YCoord) != byteLen {
		return ErrUnsupportedKey.WithDetails("EC2 key x or y coordinate has invalid length")
	}

	// A secp256k1 point is checked by the same parser which verification uses, so the two agree on what a valid
	// key is. It additionally rejects a coordinate which is not reduced modulo the field prime, where the generic
	// curve reduces it and reports the resulting point as valid.
	if COSEAlgorithmIdentifier(k.Algorithm) == AlgES256K {
		if _, err := secp256k1.ParsePubKey(secp256k1PointUncompressed(k)); err != nil {
			return ErrUnsupportedKey.WithDetails("EC2 key point is not on curve")
		}

		return nil
	}

	x := new(big.Int).SetBytes(k.XCoord)
	y := new(big.Int).SetBytes(k.YCoord)

	if !curve.IsOnCurve(x, y) {
		return ErrUnsupportedKey.WithDetails("EC2 key point is not on curve")
	}

	return nil
}
```

要点：

1. `validateOKPPublicKey` 先限制算法只能是 `AlgEdDSA` 或 `AlgEd25519`，其他算法返回 `ErrUnsupportedAlgorithm`；注释解释若不先限制，未识别的 OKP 算法仍会用 Ed25519 验签。
2. OKP 接着调用 `validateKeyCurve`（EdDSA 要求 `crv` 为 Ed25519，Ed25519 算法允许省略 `crv`），然后要求 `XCoord` 长度恰为 `ed25519.PublicKeySize`（32 字节）。
3. `validateEC2PublicKey` 先由 `ec2AlgCurve` 得到期望曲线（ES512/ESP512→P-521，ES384/ESP384→P-384，ES256/ESP256→P-256，ES256K→secp256k1 适配器，其他返回 nil）。
4. EC2 随后检查算法与 `crv` 绑定、坐标长度等于 `(BitSize+7)/8`；普通曲线用 `IsOnCurve(x, y)` 检查点是否在曲线上。
5. 对 `AlgES256K` 单独使用 `secp256k1.ParsePubKey(secp256k1PointUncompressed(k))` 检查点；注释说明该解析器与验签使用同一实现，并且会拒绝未按域素数约简的坐标，而通用曲线接口会先约简再判为有效。
6. 两个函数都只返回校验错误，不修改密钥数据。

原文件 `protocol/webauthncose/webauthncose.go` L526-562：
```go
func validateRSAPublicKey(k *RSAPublicKeyData) (e int, err error) {
	n := new(big.Int).SetBytes(k.Modulus)
	if n.Sign() <= 0 {
		return e, ErrUnsupportedKey.WithDetails("RSA key contains zero or empty modulus")
	}

	if e, err = ParseRSAPublicKeyDataExponent(k); err != nil {
		return e, ErrUnsupportedKey.WithDetails(fmt.Sprintf("RSA key contains invalid exponent: %v", err))
	}

	return e, nil
}

// ParseRSAPublicKeyDataExponent safely parses the exponent value of the provided RSAPublicKeyData.
func ParseRSAPublicKeyDataExponent(k *RSAPublicKeyData) (exp int, err error) {
	if k == nil {
		return 0, fmt.Errorf("invalid key")
	}

	if len(k.Exponent) == 0 {
		return 0, fmt.Errorf("invalid exponent length")
	}

	for _, b := range k.Exponent {
		if exp > (math.MaxInt >> 8) {
			return 0, ErrUnsupportedKey
		}

		exp = (exp << 8) | int(b)
	}

	if exp <= 0 {
		return 0, ErrUnsupportedKey
	}

	return exp, nil
}
```

要点：

1. `validateRSAPublicKey` 把 `Modulus` 解释为大端整数，必须大于 0；空或全零模数报 `RSA key contains zero or empty modulus`。
2. 指数解析委托 `ParseRSAPublicKeyDataExponent`；失败包装为 `RSA key contains invalid exponent`。函数签名返回指数值，但 `ParsePublicKey` 调用处将其丢弃。
3. `ParseRSAPublicKeyDataExponent` 对 nil 密钥、空指数报普通错误 `invalid key`／`invalid exponent length`。
4. 指数按大端逐字节累加，累加前检查 `exp > (math.MaxInt >> 8)` 防止移位溢出，超出返回 `ErrUnsupportedKey`。
5. 最终指数必须大于 0，否则返回 `ErrUnsupportedKey`；该函数只保证指数能装入 `int` 且为正，不检查常用指数值或模数位数下限。

### 1.3 CBOR 解码模式与消费长度

`webauthncbor` 固定解码选项：拒绝重复映射键、限制嵌套 5 层、禁止不定长与 CBOR 标签；`Unmarshal` 要求数据恰好一个 CBOR 项，`UnmarshalFirst` 返回实际消耗字节数。

原文件 `protocol/webauthncbor/webauthncbor.go` L12-27：
```go
const nestedLevelsAllowed = 5

// RawMessage is a raw encoded CBOR value, which callers can use to defer the decoding of a member whose shape
// depends on another member of the same structure. It is an alias so that a value of this type satisfies the
// underlying library's own marshalling interfaces, and exists so that consumers of this package do not have to
// import that library directly.
type RawMessage = cbor.RawMessage

// ctap2CBORDecMode is the cbor.DecMode following the CTAP2 canonical CBOR encoding form
// (https://fidoalliance.org/specs/fido-v2.0-ps-20190130/fido-client-to-authenticator-protocol-v2.0-ps-20190130.html#message-encoding)
var ctap2CBORDecMode, _ = cbor.DecOptions{
	DupMapKey:       cbor.DupMapKeyEnforcedAPF,
	MaxNestedLevels: nestedLevelsAllowed,
	IndefLength:     cbor.IndefLengthForbidden,
	TagsMd:          cbor.TagsForbidden,
}.DecMode()
```

要点：

1. `nestedLevelsAllowed` 固定为 5；注释说明 CTAP2 自身消息限制为 4 层，但 WebAuthn 的证明对象不是 CTAP 消息，且 Compound 证明语句需要 5 层。
2. 解码模式 `ctap2CBORDecMode` 设置 `DupMapKey: cbor.DupMapKeyEnforcedAPF`（重复映射键按规范报错）、`MaxNestedLevels: 5`、`IndefLength: cbor.IndefLengthForbidden`（禁止不定长编码）、`TagsMd: cbor.TagsForbidden`（禁止 CBOR 标签）。
3. 编码模式 `ctap2CBOREncMode` 由 `cbor.CTAP2EncOptions().EncMode()` 构造，按 CTAP2 规范形式排序与最小编码。
4. 两者都是包级变量，解码选项在建包时固定，调用方无法通过该封装放宽限制。

原文件 `protocol/webauthncbor/webauthncbor.go` L31-60：
```go
// Unmarshal parses the CBOR-encoded data into the value pointed to by v
// following the CTAP2 canonical CBOR encoding form.
// (https://fidoalliance.org/specs/fido-v2.0-ps-20190130/fido-client-to-authenticator-protocol-v2.0-ps-20190130.html#message-encoding)
//
// The data must hold exactly one CBOR item. Bytes which follow that item are malformed input rather than something to
// discard, so they are reported. Callers decoding an item embedded in a larger byte sequence want [UnmarshalFirst].
func Unmarshal(data []byte, v any) error {
	return ctap2CBORDecMode.Unmarshal(data, v)
}

// UnmarshalFirst parses the first CBOR-encoded item in data into the value pointed to by v following the CTAP2
// canonical CBOR encoding form, and returns the number of bytes of data which that item consumed. Callers which decode
// an item embedded in a larger byte sequence must use this rather than deriving a length from the re-encoded output of
// Marshal, as the encoded form is not guaranteed to be the same size as the form which was decoded.
func UnmarshalFirst(data []byte, v any) (n int, err error) {
	var rest []byte

	if rest, err = ctap2CBORDecMode.UnmarshalFirst(data, v); err != nil {
		return 0, err
	}

	return len(data) - len(rest), nil
}

// Marshal encodes the value pointed to by v
// following the CTAP2 canonical CBOR encoding form.
// (https://fidoalliance.org/specs/fido-v2.0-ps-20190130/fido-client-to-authenticator-protocol-v2.0-ps-20190130.html#message-encoding)
func Marshal(v any) ([]byte, error) {
	return ctap2CBOREncMode.Marshal(v)
}
```

要点：

1. `Unmarshal` 直接调用 `ctap2CBORDecMode.Unmarshal(data, v)`；注释要求输入恰好包含一个 CBOR 项，尾随字节视为格式错误而不是被丢弃。
2. `UnmarshalFirst` 调用 `ctap2CBORDecMode.UnmarshalFirst(data, v)`，通过比较剩余切片长度计算消耗字节数 `len(data) - len(rest)`。
3. `UnmarshalFirst` 的注释强调：解码嵌入在大字节序列中的项必须使用它，不能根据 `Marshal` 重编码结果推导长度，因为规范重编码后的长度不一定等于线上原始编码长度。
4. `Marshal` 使用 CTAP2 编码模式，没有额外的大小限制；该封装不提供流式读取或多次解码循环。

## 2. 扩展结果的记录、筛选与断言

扩展校验分两层：客户端扩展结果（`AuthenticationExtensionsClientOutputs`）由服务端在 Finish 时按会话中保存的 `SessionExtensions` 核对“是否请求过”与 `largeBlob` 读写一致性；认证器扩展输出（`AuthenticatorExtensionOutputs`）解码自被签名覆盖的认证器数据，注册时核对 `credProtect` 强制策略与 `credBlob` 是否实际存储。

### 2.1 会话扩展快照与客户端输出校验

`SessionExtensions` 只保存验证输出所需的输入，不保存 PRF 盐与 largeBlob 写入载荷；`Session()` 负责浅拷贝 `Extra` 映射。未请求输出策略零值为拒绝。

原文件 `protocol/extensions_session.go` L11-55：
```go
// SessionExtensions is the subset of [AuthenticationExtensions] a Relying Party must persist between the begin and
// finish steps of a ceremony in order to verify the extension outputs it receives.
//
// The per-ceremony PRF salts and the large blob write payload are deliberately excluded. The salts are secrets with
// no verification role and the payload can be large; both are represented by their identifier in Requested.
type SessionExtensions struct {
	// Requested lists the extension identifiers the Relying Party asked for, as reported by
	// [AuthenticationExtensions.Requested]. An extension output whose identifier is absent from this list was not
	// solicited.
	Requested []string `json:"requested,omitempty"`

	// AppID is the FIDO AppID Extension input, required to determine the Relying Party ID of a credential
	// registered through the legacy FIDO U2F JavaScript API.
	AppID string `json:"appid,omitempty"`

	// AppIDExclude is the FIDO AppID Exclusion Extension input.
	AppIDExclude string `json:"appidExclude,omitempty"`

	// LargeBlob is the large blob support requirement requested at registration. A value of
	// [LargeBlobSupportRequired] is asserted against the extension output.
	LargeBlob LargeBlobSupport `json:"largeBlob,omitempty"`

	// LargeBlobRead records that a large blob read was requested at authentication.
	LargeBlobRead bool `json:"largeBlobRead,omitempty"`

	// LargeBlobWrite records that a large blob write was requested at authentication. Only the intent is recorded;
	// the payload itself is excluded because it can be large and has no verification role beyond this flag.
	LargeBlobWrite bool `json:"largeBlobWrite,omitempty"`

	// CredentialProtectionPolicy is the CTAP credProtect policy requested at registration. It is asserted against
	// the authenticator extension output when EnforceCredentialProtectionPolicy is set.
	CredentialProtectionPolicy CredentialProtectionPolicy `json:"credentialProtectionPolicy,omitempty"`

	// EnforceCredentialProtectionPolicy records that the requested credential protection policy must be honoured.
	EnforceCredentialProtectionPolicy bool `json:"enforceCredentialProtectionPolicy,omitempty"`

	// CredBlob records that a blob was submitted for storage with the credential at registration. As with
	// LargeBlobWrite only the intent is recorded, because the blob is Relying Party data with no verification role
	// beyond this flag.
	CredBlob bool `json:"credBlob,omitempty"`

	// Extra carries the inputs of extensions this library does not model, so a Relying Party can verify the
	// outputs of its own extensions. Whatever is placed here is persisted verbatim; keep it small.
	Extra map[string]any `json:"extra,omitempty"`
}
```

要点：

1. 结构体注释说明 `SessionExtensions` 是依赖方在 Begin 与 Finish 之间必须保存的最小扩展输入集合；每次仪式的 PRF 盐与 largeBlob 写入载荷被刻意排除，只以标识符形式出现在 `Requested` 中。
2. `Requested` 记录请求过的扩展标识符；`AppID` 与 `AppIDExclude` 保存 FIDO AppID 扩展输入。
3. `LargeBlob` 保存注册时请求的 large blob 支持级别，`LargeBlobRead`／`LargeBlobWrite` 记录断言时读或写的意图（不保存写入数据）。
4. `CredentialProtectionPolicy` 保存注册请求的 credProtect 策略，`EnforceCredentialProtectionPolicy` 记录是否要求强制执行；`CredBlob` 记录注册时提交了 blob 存储请求。
5. `Extra` 保存库未建模扩展的输入，原样持久化供依赖方自行校验；注释提示应保持较小。

原文件 `protocol/extensions_session.go` L76-89：
```go
func (e AuthenticationExtensions) Session() SessionExtensions {
	return SessionExtensions{
		Requested:                         e.Requested(),
		AppID:                             e.AppID,
		AppIDExclude:                      e.AppIDExclude,
		LargeBlob:                         e.LargeBlob.Support,
		LargeBlobRead:                     e.LargeBlob.Read,
		LargeBlobWrite:                    len(e.LargeBlob.Write) != 0,
		CredentialProtectionPolicy:        e.CredentialProtectionPolicy,
		EnforceCredentialProtectionPolicy: e.EnforceCredentialProtectionPolicy,
		CredBlob:                          len(e.CredBlob) != 0,
		Extra:                             maps.Clone(e.Extra),
	}
}
```

要点：

1. `AuthenticationExtensions.Session()` 把活动请求选项压缩为会话扩展：`Requested` 由 `e.Requested()` 生成，`AppID`、`AppIDExclude`、`CredentialProtectionPolicy`、`EnforceCredentialProtectionPolicy` 直接复制。
2. `LargeBlob` 只取 `e.LargeBlob.Support`；`LargeBlobRead` 取 `e.LargeBlob.Read`；`LargeBlobWrite` 根据 `len(e.LargeBlob.Write) != 0` 记录是否存在写入载荷。
3. `CredBlob` 根据 `len(e.CredBlob) != 0` 记录是否提交了 blob，不复制 blob 内容。
4. `Extra` 使用 `maps.Clone(e.Extra)` 浅拷贝；注释说明浅拷贝只能隔离顶层映射，嵌套引用类型在 Begin 之后被修改仍会影响 Finish 看到的输入，依赖方持久化会话时会经序列化消除共享。
5. 结构体 `IsZero` 仅在全部字段为零值时返回真，供 JSON `omitzero` 在会话中省略空扩展。

原文件 `protocol/extensions_session.go` L91-103：
```go
// UnsolicitedOutputPolicy determines how a client extension output that the Relying Party did not request is
// handled during the finish step of a ceremony.
type UnsolicitedOutputPolicy int

const (
	// UnsolicitedOutputPolicyReject fails the ceremony when the client returns an extension output the Relying
	// Party did not request. This is the zero value and therefore the default.
	UnsolicitedOutputPolicyReject UnsolicitedOutputPolicy = iota

	// UnsolicitedOutputPolicyIgnore accepts and ignores extension outputs the Relying Party did not request. Use
	// this only when a client is known to return outputs unprompted.
	UnsolicitedOutputPolicyIgnore
)
```

要点：

1. `UnsolicitedOutputPolicy` 决定客户端返回未请求扩展输出时的处理方式。
2. `UnsolicitedOutputPolicyReject` 是零值也是默认值：发现任何未请求输出即令仪式失败。
3. `UnsolicitedOutputPolicyIgnore` 接受并忽略未请求输出；注释建议仅在已知客户端会主动返回额外输出时使用。
4. 该策略只影响“未请求输出”检查，不影响 largeBlob 支持断言、会话不可用时的失败语义或认证器扩展输出校验。

原文件 `protocol/extensions_session.go` L123-159：
```go
func (o AuthenticationExtensionsClientOutputs) Verify(session SessionExtensions, ceremony CeremonyType, policy UnsolicitedOutputPolicy) error {
	var errs []error

	if policy != UnsolicitedOutputPolicyIgnore {
		for _, name := range o.Present() {
			if !slices.Contains(session.Requested, name) {
				errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("Client returned the %q extension output which was not requested", name)))
			}
		}
	}

	// The guard is written against AssertCeremony rather than CreateCeremony so an unrecognised ceremony still has
	// the required-support assertion applied, matching the policy guard above. Verify is exported, so the ceremony
	// is not necessarily one this package produced.
	if ceremony != AssertCeremony {
		if session.LargeBlob == LargeBlobSupportRequired {
			if o.LargeBlob == nil || o.LargeBlob.Supported == nil || !*o.LargeBlob.Supported {
				errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with support required but the client did not report it as supported", ExtensionLargeBlob)))
			}
		}
	} else {
		errs = append(errs, o.verifyLargeBlobAssertion(session)...)
	}

	if len(errs) == 0 {
		return nil
	}

	// errors.Join always wraps, even for a single error, so returning it directly would make this the only failure
	// path out of the finish step which does not yield an *Error. The joined error is kept as the cause, so
	// errors.As and errors.Is still reach each individual problem, and every problem is also named in the details.
	joined := errors.Join(errs...)

	return ErrBadRequest.
		WithDetails(fmt.Sprintf("Error validating the client extension outputs: %s", strings.ReplaceAll(joined.Error(), "\n", "; "))).
		WithError(joined)
}
```

要点：

1. 在策略不是 `Ignore` 时遍历 `o.Present()` 列出的每个输出名，若不在 `session.Requested` 中则追加错误，详情为 `Client returned the %q extension output which was not requested`；`Extra` 中的键与已建模成员同等参与检查。
2. 注册或未知仪式类型（`ceremony != AssertCeremony`）执行 largeBlob 支持断言：会话要求 `LargeBlobSupportRequired` 时，输出必须存在、`Supported` 必须非 nil 且为真，否则追加错误。
3. 断言仪式（`AssertCeremony`）改为调用 `verifyLargeBlobAssertion` 检查读／写一致性；注册仪式不做该检查。
4. 收集全部错误而不是遇到第一个就返回；`errors.Join` 保留全部内层错误作为 cause，同时把换行替换为分号后写入 `ErrBadRequest` 的详情。
5. 会话中 `Requested` 为空且未要求 largeBlob 时，任何客户端扩展输出在默认 Reject 策略下都会被拒绝。

原文件 `protocol/extensions_session.go` L173-192：
```go
func (o AuthenticationExtensionsClientOutputs) verifyLargeBlobAssertion(session SessionExtensions) (errs []error) {
	switch {
	case session.LargeBlobWrite:
		if o.LargeBlob == nil || o.LargeBlob.Written == nil {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to write but the client did not report whether it was written", ExtensionLargeBlob)))
		} else if !*o.LargeBlob.Written {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to write but the client reported it was not written", ExtensionLargeBlob)))
		}

		if o.LargeBlob != nil && len(o.LargeBlob.Blob) != 0 {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to write but the client returned a blob it read", ExtensionLargeBlob)))
		}
	case session.LargeBlobRead:
		if o.LargeBlob != nil && o.LargeBlob.Written != nil {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to read but the client reported the outcome of a write", ExtensionLargeBlob)))
		}
	}

	return errs
}
```

要点：

1. 会话记录请求写入 blob（`LargeBlobWrite`）时：客户端必须返回 `LargeBlob` 且 `Written` 非 nil；报告未写入（`*Written == false`）追加错误。
2. 写入请求下若客户端还返回了非空 `Blob`（即读取结果），追加错误 `returned a blob it read`，拒绝把读结果混入写响应。
3. 会话记录请求读取 blob（`LargeBlobRead`）时：若 `LargeBlob.Written` 非 nil，追加错误 `reported the outcome of a write`。
4. 读取请求允许返回空 blob；注释说明凭据上没有存储内容时返回空输出是合法结果。
5. 读与写两个分支互斥（`switch`）；两者都未请求时不检查任何 largeBlob 输出字段。

### 2.2 认证器扩展输出的解码与注册期断言

认证器扩展输出位于认证器数据的扩展区，受签名覆盖；解码容忍已识别标识符携带意外类型（存入 `Extra`），但对结构性错误与尾随字节严格拒绝。

原文件 `protocol/extensions_authenticator.go` L85-129：
```go
func ParseAuthenticatorExtensionOutputs(data []byte) (out *AuthenticatorExtensionOutputs, err error) {
	var (
		members map[string]any
		n       int
	)

	// The extension data is the remainder of the authenticator data, so the caller cannot bound it; anything after
	// the map is unaccounted for and must be rejected here or not at all.
	if n, err = webauthncbor.UnmarshalFirst(data, &members); err != nil {
		return nil, ErrBadRequest.
			WithDetails("Error decoding authenticator extension outputs").
			WithInfo(err.Error()).
			WithError(err)
	}

	if n != len(data) {
		return nil, ErrBadRequest.
			WithDetails("Leftover bytes decoding authenticator extension outputs").
			WithInfo(fmt.Sprintf("The extension output map consumed %d of %d bytes", n, len(data)))
	}

	out = &AuthenticatorExtensionOutputs{}

	// Both credProtect identifiers assign the same field, so a map carrying both would otherwise resolve by map
	// iteration order and yield a different policy from one parse to the next. ExtensionCredProtect is the
	// identifier authenticators actually echo, so it wins; the other is preserved in Extra rather than discarded,
	// leaving the conflict visible to a Relying Party which wants to inspect it.
	_, credProtect := members[ExtensionCredProtect]

	for key, value := range members {
		if key == ExtensionCredentialProtectionPolicy && credProtect {
			out.extra(key, value)

			continue
		}

		if out.assign(key, value) {
			continue
		}

		out.extra(key, value)
	}

	return out, nil
}
```

要点：

1. `ParseAuthenticatorExtensionOutputs` 用 `webauthncbor.UnmarshalFirst(data, &members)` 解码到 `map[string]any`，失败包装为 `ErrBadRequest` 详情 `Error decoding authenticator extension outputs`。
2. 返回的消耗长度 `n` 不等于 `len(data)` 时报 `Leftover bytes decoding authenticator extension outputs`；注释强调扩展区是认证器数据的剩余部分，调用方无法再限定边界，尾随字节必须在此拒绝。
3. 若映射同时包含 `credProtect` 与其别名 `credentialProtectionPolicy`，先记录 `credProtect` 存在，然后别名一律存入 `Extra`；这样解析结果不依赖 Go map 遍历顺序，且冲突对依赖方可见。
4. 其余键依次调用 `assign` 尝试写入已建模字段；无法识别或类型不符时由 `extra` 存入 `Extra`，不返回错误。
5. `assign` 对 `credProtect` 要求 CBOR 无符号整数 `uint64`，按映射表转为策略名；其他字段的类型要求见同文件后续实现。

原文件 `protocol/extensions_authenticator.go` L163-196：
```go
func (o *AuthenticatorExtensionOutputs) Verify(session SessionExtensions, ceremony CeremonyType) error {
	// Both rules cover registration extensions, so there is nothing to assert for an assertion ceremony.
	if ceremony == AssertCeremony {
		return nil
	}

	var errs []error

	if err := o.verifyCredentialProtectionPolicy(session); err != nil {
		errs = append(errs, err)
	}

	// A blob the authenticator did not store is a silent failure: the Relying Party would otherwise believe its
	// data is held against the credential and only discover otherwise when a later getCredBlob returns nothing.
	if session.CredBlob {
		if o == nil || o.CredBlobSet == nil {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to store but the authenticator did not report whether it was stored", ExtensionCredBlob)))
		} else if !*o.CredBlobSet {
			errs = append(errs, ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with a blob to store but the authenticator reported it was not stored", ExtensionCredBlob)))
		}
	}

	if len(errs) == 0 {
		return nil
	}

	// As with the client extension outputs, the joined error is kept as the cause so errors.As and errors.Is reach
	// each individual problem while the caller still receives an *Error.
	joined := errors.Join(errs...)

	return ErrBadRequest.
		WithDetails(fmt.Sprintf("Error validating the authenticator extension outputs: %s", strings.ReplaceAll(joined.Error(), "\n", "; "))).
		WithError(joined)
}
```

要点：

1. 断言仪式直接返回 nil：credProtect 与 credBlob 两项规则都属于注册扩展，登录断言不检查认证器扩展输出。
2. 非断言仪式（含注册与未知仪式类型）先调用 `verifyCredentialProtectionPolicy`，错误追加到列表。
3. 若会话记录提交了 credBlob 写入请求（`session.CredBlob` 为真），认证器必须返回 `CredBlobSet` 且值为真：输出对象为 nil 或字段为 nil 报“未报告是否存储”，字段为 false 报“报告未存储”。
4. 全部错误经 `errors.Join` 合并为 cause，并以 `ErrBadRequest` 返回，详情为 `Error validating the authenticator extension outputs: ...`。
5. 与客户端扩展校验不同，该函数不接收未请求输出策略：认证器扩展区中未知标识符被保存在 `Extra` 中而不影响校验。

原文件 `protocol/extensions_authenticator.go` L200-222：
```go
func (o *AuthenticatorExtensionOutputs) verifyCredentialProtectionPolicy(session SessionExtensions) error {
	if !session.EnforceCredentialProtectionPolicy || session.CredentialProtectionPolicy == "" {
		return nil
	}

	requested, ok := session.CredentialProtectionPolicy.Value()
	if !ok {
		return ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with enforcement but the requested policy %q is not a known policy", ExtensionCredentialProtectionPolicy, session.CredentialProtectionPolicy))
	}

	if o == nil || o.CredProtect == nil {
		return ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with enforcement but the authenticator did not report the policy it applied", ExtensionCredentialProtectionPolicy))
	}

	// A parsed CredProtect is always one of the known policies; assign only sets it from the same map Value walks.
	applied, _ := o.CredProtect.Value()

	if applied < requested {
		return ErrBadRequest.WithDetails(fmt.Sprintf("The %q extension was requested with enforcement of policy %q but the authenticator applied the less restrictive policy %q", ExtensionCredentialProtectionPolicy, session.CredentialProtectionPolicy, *o.CredProtect))
	}

	return nil
}
```

要点：

1. 只有会话设置 `EnforceCredentialProtectionPolicy` 且 `CredentialProtectionPolicy` 非空时才检查；未强制要求的策略仅为建议，不参与断言。
2. 会话请求的策略必须是已知策略（`Value()` 返回 ok）；未知策略值直接报错，避免非法输入被当作最宽松或最严格策略。
3. 认证器必须实际返回 `CredProtect`：输出对象为 nil 或 `CredProtect` 为 nil 均报“未报告所应用策略”。
4. 用 `Value()` 把已应用策略转为整数序号（1 可选、2 可选且需凭据 ID 列表、3 必须用户验证）；只有 `applied >= requested` 才通过，允许认证器应用比请求更严格的策略。
5. 注释强调认证器数据受证明签名覆盖，因此这里核对的 credProtect 值是可信的；客户端扩展中的同名字段不参与此断言。

## 3. 元数据查询、状态报告与信任锚

`ValidateMetadataWithAuthenticatorData` 是注册与凭证复验共同进入的元数据校验入口：先按 AAGUID（零 AAGUID 时可按证书密钥标识符）查条目，再按提供者开关依次检查证明类型、状态报告、信任锚与扩展校验；`metadata.Statement.Verifier` 用元数据语句中的根证书与传入的中间证书构造 `x509.VerifyOptions`；状态报告模块按生效时间、当前状态与期望／禁止状态集合给出判定。

### 3.1 元数据条目解析、状态、信任锚与扩展校验

提供者可以只实现基础 `Provider`，也可以实现 `ExtendedProvider` 开启按证书密钥标识符查条目、证书范围状态报告与多项认证器数据校验；每个开关返回假时对应检查被跳过。

原文件 `protocol/metadata.go` L36-99：
```go
func ValidateMetadataWithAuthenticatorData(ctx context.Context, mds metadata.Provider, aaguid uuid.UUID, attestationType, attestationFormat string, x5cs []any, authData *AuthenticatorData) (protoErr *Error) {
	if mds == nil {
		return nil
	}

	if AttestationFormat(attestationFormat) == AttestationFormatNone {
		return nil
	}

	extended, _ := mds.(metadata.ExtendedProvider)

	var (
		entry *metadata.Entry
		certs []*x509.Certificate
		err   error
	)

	// The trust path is only parsed when a validation requires it, so a malformed trust path is only rejected when it
	// would be used.
	parsed := false

	parse := func() (protoErr *Error) {
		if parsed {
			return nil
		}

		parsed = true

		certs, protoErr = metadataParseX5C(aaguid, x5cs)

		return protoErr
	}

	if entry, err = mds.GetEntry(ctx, aaguid); err != nil {
		return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. Error occurred retrieving the metadata entry: %+v", aaguid, err))
	}

	if entry == nil && aaguid == uuid.Nil && len(x5cs) != 0 && extended != nil && extended.GetValidateEntryKeyIdentifier(ctx) {
		if protoErr = parse(); protoErr != nil {
			return protoErr
		}

		for _, keyIdentifier := range metadataKeyIdentifiers(certs[0]) {
			if entry, err = extended.GetEntryByKeyIdentifier(ctx, keyIdentifier); err != nil {
				return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Attestation Certificate Key Identifier '%s'. Error occurred retrieving the metadata entry: %+v", keyIdentifier, err))
			}

			if entry != nil {
				break
			}
		}
	}

	if entry == nil {
		if aaguid == uuid.Nil && mds.GetValidateEntryPermitZeroAAGUID(ctx) {
			return nil
		}

		if mds.GetValidateEntry(ctx) {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The authenticator has no registered metadata.", aaguid))
		}

		return nil
	}
```

要点：

1. `mds == nil` 或证明格式为 `none` 时立即返回 nil，不执行任何元数据校验。
2. 若提供者实现 `ExtendedProvider`，记录 `extended`；否则为 nil。信任路径解析延迟到真正需要时执行（`parse` 闭包只解析一次）。
3. 先调用 `mds.GetEntry(ctx, aaguid)`；返回错误包装为 `ErrMetadata` 并附带失败原因。
4. 仅当 `entry == nil`、`aaguid` 为零、`x5cs` 非空、`extended != nil` 且 `GetValidateEntryKeyIdentifier` 为真时，才解析证书并用 `metadataKeyIdentifiers(certs[0])` 逐个调用 `GetEntryByKeyIdentifier`；查询出错立即返回，查到条目即停止。
5. 仍未找到条目时：零 AAGUID 且 `GetValidateEntryPermitZeroAAGUID` 为真则通过；否则若 `GetValidateEntry` 为真返回 `ErrMetadata`（“没有已注册元数据”）；否则（不强制要求条目）返回 nil。
6. 条目找到后继续执行证明类型、状态与信任锚检查；`GetValidateEntry` 只在“条目不存在”时起作用。

原文件 `protocol/metadata.go` L101-164：
```go
	if attestationType != "" && attestationType != stmtTypNone && mds.GetValidateAttestationTypes(ctx) {
		found := false

		for _, atype := range entry.MetadataStatement.AttestationTypes {
			if string(atype) == attestationType {
				found = true

				break
			}
		}

		if !found {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The attestation type '%s' is not known to be used by this authenticator.", aaguid.String(), attestationType))
		}
	}

	if mds.GetValidateStatus(ctx) {
		reports := entry.StatusReports

		if len(x5cs) != 0 && extended != nil && extended.GetValidateStatusCertificateScope(ctx) {
			if protoErr = parse(); protoErr != nil {
				return protoErr
			}

			reports = metadataStatusReportsInScope(reports, certs)
		}

		if err = mds.ValidateStatusReports(ctx, reports); err != nil {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. Error occurred validating the authenticator status: %+v", aaguid, err))
		}
	}

	if mds.GetValidateTrustAnchor(ctx) && len(x5cs) != 0 {
		if protoErr = parse(); protoErr != nil {
			return protoErr
		}

		x5c, x5cis := certs[0], certs[1:]

		// Only the Attestation Identity Key of the TPM format requires preparation, other formats such as FIDO U2F may
		// also convey AttCA but their attestation certificates carry no TPM Subject Alternative Name.
		if attestationType == string(metadata.AttCA) && AttestationFormat(attestationFormat) == AttestationFormatTPM {
			if x5c, x5cis, protoErr = tpmParseAIKAttCA(x5c, x5cis); protoErr != nil {
				return ErrMetadata.WithDetails(protoErr.Details).WithInfo(protoErr.DevInfo).WithError(protoErr)
			}
		}

		if x5c != nil {
			if !entry.MetadataStatement.AttestationTypes.HasCertificateTrustPath() {
				return ErrMetadata.WithDetails(fmt.Sprintf("Failed to validate attestation statement signature during attestation validation for Authenticator Attestation GUID '%s'. Attestation was provided in the full format but the authenticator doesn't support the full attestation format.", aaguid))
			}

			if _, err = x5c.Verify(entry.MetadataStatement.Verifier(x5cis)); err != nil {
				return ErrMetadata.WithDetails(fmt.Sprintf("Failed to validate attestation statement signature during attestation validation for Authenticator Attestation GUID '%s'. The attestation certificate could not be verified due to an error validating the trust chain against the Metadata Service.", aaguid)).WithError(err)
			}
		}
	}

	if extended == nil {
		return nil
	}

	return validateMetadataExtended(ctx, extended, entry, aaguid, attestationFormat, authData)
}
```

要点：

1. 证明类型检查：当 `attestationType` 非空且不是 `none`，并且 `GetValidateAttestationTypes` 为真时，条目 `AttestationTypes` 必须包含该证明类型字符串，否则返回 `ErrMetadata`。
2. 状态检查：`GetValidateStatus` 为真时取 `entry.StatusReports`；若 `x5cs` 非空、实现扩展接口且 `GetValidateStatusCertificateScope` 为真，则解析证书并用 `metadataStatusReportsInScope` 过滤只保留适用于该信任路径的报告；随后调用 `mds.ValidateStatusReports(ctx, reports)`，失败包装为 `ErrMetadata`。
3. 信任锚检查：`GetValidateTrustAnchor` 为真且 `x5cs` 非空时解析 `x5cs`；第一张为叶证书，其余为中间证书。
4. 仅当证明类型为 `attca` 且格式为 `tpm` 时调用 `tpmParseAIKAttCA` 预处理 AIK 证书与中间链；否则不使用该分支。
5. 若叶证书非 nil：先要求条目的 `AttestationTypes.HasCertificateTrustPath()` 为真（`basic_full`、`attca`、`anonca` 之一），否则报“认证器不支持完整证明格式”；再用 `entry.MetadataStatement.Verifier(x5cis)` 构造验证选项并调用 `x5c.Verify`，失败包装为 `ErrMetadata`。
6. 若提供者未实现 `ExtendedProvider` 则到此返回 nil；否则进入 `validateMetadataExtended` 检查 AAGUID 一致性、证明格式、备份标志、算法、扩展输出与用户验证能力。

原文件 `protocol/metadata.go` L167-226：
```go
func validateMetadataExtended(ctx context.Context, mds metadata.ExtendedProvider, entry *metadata.Entry, aaguid uuid.UUID, attestationFormat string, authData *AuthenticatorData) (protoErr *Error) {
	statement := &entry.MetadataStatement

	if mds.GetValidateAAGUID(ctx) {
		for _, value := range []uuid.UUID{entry.AaGUID, statement.AaGUID, statement.AuthenticatorGetInfo.AaGUID} {
			if value != uuid.Nil && value != aaguid {
				return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The metadata contains the mismatched Authenticator Attestation GUID '%s'.", aaguid, value))
			}
		}
	}

	if mds.GetValidateAttestationFormats(ctx) && AttestationFormat(attestationFormat) != AttestationFormatCompound {
		if formats := statement.AuthenticatorGetInfo.AttestationFormats; len(formats) != 0 && !slices.Contains(formats, attestationFormat) {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The attestation format '%s' is not known to be used by this authenticator.", aaguid, attestationFormat))
		}

		if statement.ProtocolFamily == metadataProtocolFamilyU2F && AttestationFormat(attestationFormat) != AttestationFormatFIDOUniversalSecondFactor {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The attestation format '%s' can not be produced by an authenticator with the protocol family '%s'.", aaguid, attestationFormat, statement.ProtocolFamily))
		}
	}

	if authData == nil {
		return nil
	}

	flags := authData.Flags

	if mds.GetValidateBackupEligibility(ctx) {
		switch statement.MultiDeviceCredentialSupport {
		case "", metadata.MultiDeviceCredentialUnsupported:
			if flags.HasBackupEligible() || flags.HasBackupState() {
				return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The credential is backup eligible but the authenticator does not support multi-device credentials.", aaguid))
			}
		}
	}

	if mds.GetValidateAlgorithms(ctx) && flags.HasAttestedCredentialData() && len(authData.AttData.CredentialPublicKey) != 0 {
		var key webauthncose.PublicKeyData

		if err := webauthncbor.Unmarshal(authData.AttData.CredentialPublicKey, &key); err != nil {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. Error occurred decoding the credential public key: %+v", aaguid, err)).WithError(err)
		}

		if alg := webauthncose.COSEAlgorithmIdentifier(key.Algorithm); !metadataAlgorithmSupported(statement, alg) {
			return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The credential public key algorithm '%s' is not known to be supported by this authenticator.", aaguid, alg))
		}
	}

	if mds.GetValidateExtensions(ctx) && flags.HasExtensions() && len(authData.ExtData) != 0 {
		if protoErr = metadataValidateExtensions(statement, aaguid, authData.ExtData); protoErr != nil {
			return protoErr
		}
	}

	if mds.GetValidateUserVerification(ctx) && flags.HasUserVerified() && !metadataUserVerificationCapable(statement) {
		return ErrMetadata.WithInfo(fmt.Sprintf("Failed to validate authenticator metadata for Authenticator Attestation GUID '%s'. The user was verified but the authenticator is not known to be capable of user verification.", aaguid))
	}

	return nil
}
```

要点：

1. `GetValidateAAGUID` 要求条目自身的 `AaGUID`、语句内的 `AaGUID` 与 `AuthenticatorGetInfo.AaGUID` 三个值中每个非零值都等于本次的 `aaguid`，不一致返回 `ErrMetadata`。
2. `GetValidateAttestationFormats` 且格式不是 `compound` 时：若 `AuthenticatorGetInfo.AttestationFormats` 非空，本次格式必须命中列表；协议族为 `u2f` 时格式必须是 `fido-u2f`。
3. `authData == nil` 时到此返回 nil（仅校验条目不依赖认证器数据）；否则读取 `authData.Flags`。
4. `GetValidateBackupEligibility`：当 `MultiDeviceCredentialSupport` 为空或 `unsupported` 时，认证器数据的 BE 或 BS 任一置位都会报错；其他取值不做检查。
5. `GetValidateAlgorithms` 且 AT 标志置位、凭据公钥非空时：解码 `PublicKeyData` 并用 `metadataAlgorithmSupported` 检查凭据算法是否在元数据声明支持范围内。
6. `GetValidateExtensions` 且 ED 标志置位、`ExtData` 非空时调用 `metadataValidateExtensions`：未知扩展标识符会令校验失败；最后 `GetValidateUserVerification` 且 UV 置位时要求 `metadataUserVerificationCapable` 为真。

原文件 `protocol/metadata.go` L254-273：
```go
func metadataKeyIdentifiers(cert *x509.Certificate) (keyIdentifiers []string) {
	if len(cert.SubjectKeyId) != 0 {
		keyIdentifiers = append(keyIdentifiers, hex.EncodeToString(cert.SubjectKeyId))
	}

	var spki struct {
		Algorithm pkix.AlgorithmIdentifier
		PublicKey asn1.BitString
	}

	if _, err := asn1.Unmarshal(cert.RawSubjectPublicKeyInfo, &spki); err == nil {
		sum := sha1.Sum(spki.PublicKey.Bytes) //nolint:gosec // SHA-1 is mandated for the RFC5280 method 1 key identifier.

		if keyIdentifier := hex.EncodeToString(sum[:]); !slices.Contains(keyIdentifiers, keyIdentifier) {
			keyIdentifiers = append(keyIdentifiers, keyIdentifier)
		}
	}

	return keyIdentifiers
}
```

要点：

1. `metadataKeyIdentifiers` 生成用于查 U2F 条目的候选证书密钥标识符。
2. 若证书含 Subject Key Identifier 扩展（`cert.SubjectKeyId` 非空），把其十六进制小写编码加入结果。
3. 随后对 `cert.RawSubjectPublicKeyInfo` 做 ASN.1 解码，取 `PublicKey` 位串内容计算 SHA-1，并把十六进制结果加入结果（已存在则不重复）；注释标明这是 RFC 5280 §4.2.1.2 方法 1。
4. ASN.1 解码失败时只保留已得到的 SKI 结果；两个标识符都没有时返回空切片，按密钥标识符查条目将遍历不到任何键。
5. 该函数不截断、不做大小写归一化之外的变换；十六进制由 `hex.EncodeToString` 生成（小写）。

原文件 `protocol/metadata.go` L277-332：
```go
func metadataStatusReportsInScope(reports []metadata.StatusReport, certs []*x509.Certificate) (scoped []metadata.StatusReport) {
	inPath := func(cert *x509.Certificate) bool {
		return slices.ContainsFunc(certs, cert.Equal)
	}

	for _, report := range reports {
		if report.Certificate == nil && report.BatchCertificate == nil {
			scoped = append(scoped, report)

			continue
		}

		if (report.Certificate != nil && inPath(report.Certificate)) || (report.BatchCertificate != nil && inPath(report.BatchCertificate)) {
			scoped = append(scoped, report)
		}
	}

	return scoped
}

// metadataAlgorithmSupported returns true if the algorithm is known to be supported by the authenticator, or if the
// metadata does not describe the supported algorithms well enough to determine otherwise.
func metadataAlgorithmSupported(statement *metadata.Statement, alg webauthncose.COSEAlgorithmIdentifier) bool {
	info, algs := statement.AuthenticatorGetInfo.Algorithms, statement.AuthenticationAlgorithms

	if len(info) == 0 && len(algs) == 0 {
		return true
	}

	alg = metadataPolymorphicAlgorithm(alg)

	for _, param := range info {
		if metadataPolymorphicAlgorithm(param.Alg) == alg {
			return true
		}
	}

	unknown := false

	for _, a := range algs {
		value, ok := a.COSEAlgorithmIdentifier()
		if !ok {
			unknown = true

			continue
		}

		if value == alg {
			return true
		}
	}

	// An algorithm which is not known to this library can't be ruled out as the algorithm of the credential unless
	// the authenticatorGetInfo algorithms, which are COSE algorithm identifiers, describe the supported algorithms.
	return unknown && len(info) == 0
}
```

要点：

1. `metadataStatusReportsInScope` 接收条目全部状态报告与已解析信任路径证书：不带 `Certificate` 且不带 `BatchCertificate` 的报告无条件保留。
2. 带证书的报告只有在 `Certificate` 或 `BatchCertificate` 与路径中某张证书相等（`cert.Equal`）时才保留；凭据路径不含该证书时报告被过滤掉。
3. `metadataAlgorithmSupported` 合并 `AuthenticatorGetInfo.Algorithms` 与 `AuthenticationAlgorithms` 两个来源；两者都为空时视为元数据未描述算法能力，返回 true。
4. 比较前用 `metadataPolymorphicAlgorithm` 归一多态算法标识：ESP256→ES256、ESP384→ES384、ESP512→ES512、Ed25519→EdDSA。
5. 先遍历 `AuthenticatorGetInfo.Algorithms` 匹配；再遍历 `AuthenticationAlgorithms`：能转换为 COSE 标识符且相等即返回 true，无法转换时标记 `unknown`。
6. 最终仅当算法未知且 `AuthenticatorGetInfo.Algorithms` 为空时返回 true（无法据此排除），否则返回 false。

### 3.2 状态报告的生效时间、当前状态选择与期望／禁止状态

状态报告只在生效期内参与判断；`desired` 只与“当前状态报告”比较，`undesired` 则与所有生效报告比较。

原文件 `metadata/status.go` L16-26：
```go
func (r StatusReport) InEffectAt(at time.Time) bool {
	if r.EffectiveDate != nil && r.EffectiveDate.After(at) {
		return false
	}

	if r.SunsetDate != nil && !r.SunsetDate.After(at) {
		return false
	}

	return true
}
```

要点：

1. `InEffectAt(at)` 先检查 `EffectiveDate`：非 nil 且晚于 `at` 时返回 false（尚未生效）。
2. 再检查 `SunsetDate`：非 nil 且不晚于 `at`（`!After(at)`）时返回 false，即到达 sunset 时刻立即失效。
3. 两个日期都为 nil 或满足区间时返回 true；`EffectiveDate` 为 nil 表示当前生效，`SunsetDate` 为 nil 表示没有预定失效时间。
4. 所有时间比较使用调用方传入的 `at`，不在函数内部读取当前时间。

原文件 `metadata/status.go` L46-68：
```go
// currentStatusReport returns the report reflecting the current status from a set of reports already known to be in
// effect, or nil if there are none.
//
// MDS3 requires that the latest entry reflects the current status, so the last element wins by default. Where both
// candidates carry an effective date that date is preferred over the document order, which keeps the selection correct
// for a blob whose reports are not listed oldest first. Ties resolve to the later element.
func currentStatusReport(effective []StatusReport) (current *StatusReport) {
	for i := range effective {
		report := &effective[i]

		if current == nil || current.EffectiveDate == nil || report.EffectiveDate == nil {
			current = report

			continue
		}

		if !report.EffectiveDate.Before(*current.EffectiveDate) {
			current = report
		}
	}

	return current
}
```

要点：

1. `currentStatusReport` 从未经筛选的“已生效”报告切片中选出当前状态报告；切片为空时返回 nil。
2. 循环规则：当 `current == nil`、`current.EffectiveDate == nil` 或当前候选的 `EffectiveDate == nil` 时，直接用候选替换 `current`（文档顺序后者胜出）。
3. 两个候选都带生效日期时，只有候选日期不早于当前日期（`!report.EffectiveDate.Before(*current.EffectiveDate)`）才替换，日期相等时后者胜出。
4. 注释说明 MDS3 要求最后一条反映当前状态，因此默认取最后一条；若文档顺序并非由旧到新，日期优先可保持选择正确。
5. 函数返回指向输入切片元素的指针，不复制结构体。

原文件 `metadata/status.go` L96-151：
```go
func ValidateStatusReportsAt(reports []StatusReport, desired, undesired []AuthenticatorStatus, at time.Time) (err error) {
	if len(desired) == 0 && len(undesired) == 0 {
		return nil
	}

	effective := EffectiveStatusReports(reports, at)

	var present []string

	if len(undesired) != 0 {
		seen := make(map[AuthenticatorStatus]struct{}, len(undesired))

		for _, report := range effective {
			if _, ok := seen[report.Status]; ok {
				continue
			}

			if hasStatus(report.Status, undesired) {
				seen[report.Status] = struct{}{}

				present = append(present, string(report.Status))
			}
		}
	}

	var (
		current     *StatusReport
		unsatisfied bool
	)

	if len(desired) != 0 {
		current = currentStatusReport(effective)

		unsatisfied = current == nil || !hasStatus(current.Status, desired)
	}

	switch {
	case len(present) == 0 && !unsatisfied:
		return nil
	case len(present) != 0 && !unsatisfied:
		return &Error{
			Type:    "invalid_status",
			Details: fmt.Sprintf("The following undesired status reports were present: %s", strings.Join(present, ", ")),
		}
	case len(present) == 0:
		return &Error{
			Type:    "invalid_status",
			Details: describeDesiredUnsatisfied(current, desired),
		}
	default:
		return &Error{
			Type:    "invalid_status",
			Details: fmt.Sprintf("The following undesired status reports were present: %s; %s", strings.Join(present, ", "), describeDesiredUnsatisfied(current, desired)),
		}
	}
}
```

要点：

1. 期望与禁止状态列表都为空时立即返回 nil；否则先按 `at` 过滤出所有生效报告（未生效与已失效的都被排除）。
2. 禁止状态检查遍历全部生效报告：按 `Status` 去重后检查是否在 `undesired` 中，收集命中状态的字符串；不在生效期内的历史禁止状态不再命中。
3. 期望状态检查只取 `currentStatusReport(effective)` 所选的当前状态报告；`current == nil` 或当前状态不在 `desired` 中即视为不满足（历史上曾满足的认证等级不能抵消后续撤销类报告）。
4. 两种错误同时存在时合并为一条详情：先列出命中的禁止状态，再接期望不满足的原因。
5. 返回值为 `*Error`，`Type` 固定为 `invalid_status`，`Details` 由 `describeDesiredUnsatisfied` 或字符串拼接生成。
6. 该函数不感知本次证明的证书：带 `Certificate`／`BatchCertificate` 的报告若生效且命中禁止状态，会保守地作用于该型号所有认证器（证书范围过滤由调用方在 `protocol` 层先行完成）。

### 3.3 元数据语句构造信任锚验证选项

`Statement.Verifier` 把元数据语句中声明的根证书与调用方传入的中间证书装入验证选项，用途密钥设为 `ExtKeyUsageAny`，不包含主机名或时间字段。

原文件 `metadata/metadata.go` L441-463：
```go
func (s *Statement) Verifier(x5cis []*x509.Certificate) (opts x509.VerifyOptions) {
	roots := x509.NewCertPool()

	for _, root := range s.AttestationRootCertificates {
		roots.AddCert(root)
	}

	var intermediates *x509.CertPool

	if len(x5cis) > 0 {
		intermediates = x509.NewCertPool()

		for _, x5c := range x5cis {
			intermediates.AddCert(x5c)
		}
	}

	return x509.VerifyOptions{
		Roots:         roots,
		Intermediates: intermediates,
		KeyUsages:     []x509.ExtKeyUsage{x509.ExtKeyUsageAny},
	}
}
```

要点：

1. `Statement.Verifier(x5cis)` 新建根证书池并把 `s.AttestationRootCertificates` 中每张证书加入；元数据语句未提供根证书时根池为空，验证不会信任任何链。
2. 只有 `len(x5cis) > 0` 时才创建中间证书池并把传入证书逐一加入；否则 `Intermediates` 为 nil。
3. 返回的 `x509.VerifyOptions` 只设置 `Roots`、`Intermediates` 与 `KeyUsages: [ExtKeyUsageAny]`；`DNSName` 为空，`CurrentTime` 为零值（标准库按当前时间验证）。
4. 该方法不缓存证书池，每次调用都重新构造；也不校验元数据根证书本身是否过期或自签。

## 4. Related Origins 与缓存元数据提供者

`RelatedOrigins` 文档用于声明与依赖方关联的其他来源（WebAuthn Related Origins），构造时归一化每个来源、去重并按可注册域名标签计数限制数量；缓存元数据提供者在初始化时优先读取本地缓存文件，缺失、过期或强制更新时下载并原子替换后交给内部提供者实现处理。

### 4.1 Related Origins 构造与来源归一化

`NewRelatedOriginsWithLabeler` 保证至少一个来源、来源归一后去重、标签数量不超过 `MaximumRelatedOriginLabels`；`relatedOriginNormalize` 只保留小写 scheme 与 host，并移除默认端口。

原文件 `protocol/related_origins.go` L90-133：
```go
func NewRelatedOriginsWithLabeler(labeler RelatedOriginLabeler, origins ...string) (related *RelatedOrigins, err error) {
	if len(origins) == 0 {
		return nil, errors.New("error validating related origins: at least one origin is required")
	}

	if labeler == nil {
		labeler = DefaultRelatedOriginLabeler
	}

	var (
		normalized []string
		origin     string
		label      string
	)

	seen := make(map[string]struct{}, len(origins))
	labels := make(map[string]struct{}, len(origins))

	for _, raw := range origins {
		if origin, err = relatedOriginNormalize(raw); err != nil {
			return nil, fmt.Errorf("error validating related origin '%s': %w", raw, err)
		}

		if _, ok := seen[origin]; ok {
			continue
		}

		seen[origin] = struct{}{}

		if label, err = labeler(origin); err != nil {
			return nil, fmt.Errorf("error validating related origin '%s': error determining the registrable domain label: %w", raw, err)
		}

		labels[label] = struct{}{}

		normalized = append(normalized, origin)
	}

	if n := len(labels); n > MaximumRelatedOriginLabels {
		return nil, fmt.Errorf("error validating related origins: the origins have %d distinct registrable domain labels but clients only process %d of them, so origins beyond that limit are ignored", n, MaximumRelatedOriginLabels)
	}

	return &RelatedOrigins{Origins: normalized}, nil
}
```

要点：

1. 未提供任何来源时返回错误 `at least one origin is required`；`labeler` 为 nil 时使用 `DefaultRelatedOriginLabeler`。
2. 每个来源先经 `relatedOriginNormalize` 归一化，失败时错误中包含原始来源文本；归一后与已见集合 `seen` 比较，重复项被跳过且不改变顺序。
3. 对每个新来源调用 `labeler(origin)` 得到可注册域名标签；labeler 返回错误时立即失败；标签存入 `labels` 集合。
4. 最终统计不同标签数量，超过 `MaximumRelatedOriginLabels` 时返回错误：注释说明客户端处理到上限即停止，超出部分的来源会在生产环境中被忽略且没有信号，因此构造阶段直接拒绝。
5. 成功返回只含归一化来源切片的 `RelatedOrigins`，不保留原始输入或标签映射。

原文件 `protocol/related_origins.go` L444-489：
```go
// relatedOriginNormalize reduces an origin to the scheme and host which identify it, rejecting values which are not
// an origin a client could match a ceremony against.
func relatedOriginNormalize(origin string) (normalized string, err error) {
	var uri *url.URL

	if uri, err = url.Parse(origin); err != nil || uri.Scheme == "" {
		return "", errors.New("the origin must be an absolute URL with a http or https scheme")
	}

	scheme := strings.ToLower(uri.Scheme)

	switch scheme {
	case "http", "https":
		break
	default:
		return "", fmt.Errorf("the scheme must be either http or https but it is '%s'", uri.Scheme)
	}

	if uri.Hostname() == "" {
		return "", errors.New("the origin must have a host component")
	}

	host := strings.ToLower(uri.Host)

	if port := uri.Port(); port == "" {
		// A host may carry a colon with no port after it, which is not part of the serialization of an origin.
		host = strings.TrimSuffix(host, ":")
	} else {
		var number int

		if number, err = strconv.Atoi(port); err != nil || number > maximumPort {
			return "", fmt.Errorf("the port must be no greater than %d but it is '%s'", maximumPort, port)
		}
	}

	// The default port of the scheme is not part of the serialization of an origin. Trimming the suffix rather than
	// rebuilding from the hostname preserves the brackets of an IPv6 address literal.
	switch scheme {
	case "http":
		host = strings.TrimSuffix(host, ":80")
	case "https":
		host = strings.TrimSuffix(host, ":443")
	}

	return (&url.URL{Scheme: scheme, Host: host}).String(), nil
}
```

要点：

1. 用 `url.Parse` 解析来源；解析失败或 scheme 为空报 `the origin must be an absolute URL with a http or https scheme`。
2. scheme 转小写后只允许 `http` 与 `https`；其他 scheme（包括大小写混合归一后仍非法的）返回带原值的错误。
3. 要求 `uri.Hostname()` 非空；host 取自 `uri.Host` 并转小写（包含端口部分一并转小写）。
4. 无端口时（`uri.Port()` 为空）去掉 host 末尾可能存在的孤立冒号；有端口时要求能解析为十进制整数且不超过 `maximumPort`。
5. 按 scheme 去掉默认端口的字符串后缀（http 去 `:80`、https 去 `:443`）；注释说明用后缀裁剪而非按主机名重建，是为了保留 IPv6 地址字面量的方括号。
6. 返回 `(&url.URL{Scheme: scheme, Host: host}).String()`：路径、查询、片段与用户信息都被丢弃，端口若非默认值则保留在 host 中。

### 4.2 缓存元数据提供者的初始化与回退顺序

`cached.New` 填充默认下载地址、更新开关、解码器与时钟后调用 `init`；`init` 优先使用未过期的本地缓存，否则下载并原子替换缓存文件，再把解析出的元数据交给 `newup` 构造实际提供者。

原文件 `metadata/providers/cached/provider.go` L65-93：
```go
func (p *Provider) init() (err error) {
	var mds *metadata.Metadata

	if !p.force {
		if mds, err = p.cached(); err != nil {
			return err
		}

		if mds != nil && !p.outdated(mds) {
			return p.setup(mds)
		}
	}

	var data []byte

	if data, err = p.get(); err != nil {
		return err
	}

	if mds, err = p.parseBytes(data); err != nil {
		return err
	}

	if err = doAtomicReplace(p.name, data); err != nil {
		return err
	}

	return p.setup(mds)
}
```

要点：

1. `init` 在 `force` 为假时先调用 `cached()` 读取本地文件：文件不存在返回 `(nil, nil)`，读取或解析错误则直接返回错误。
2. 若读到了元数据且 `outdated(mds)` 为假，则直接调用 `setup(mds)`，不发起网络请求。
3. 缓存缺失、已过期或 `force` 为真时：调用 `p.get()` 下载数据，`parseBytes(data)` 解析，失败直接返回错误。
4. 解析成功后调用 `doAtomicReplace(p.name, data)` 原子替换缓存文件，失败则不切换提供者；最后 `setup(mds)`。
5. `cached()` 打开文件后 `defer Close()` 并调用 `p.parse(f)`；只区分 `os.IsNotExist` 与其他打开错误，不在此关闭或清理文件。
6. `setup` 调用 `p.newup(mds)`（默认 `defaultNew`）构造内部 `metadata.Provider` 并存入嵌入字段；若未调用 `setup` 失败，提供者的嵌入接口保持 nil。

## 未覆盖范围与静态观察

- 未节选但相关：`protocol/webauthncose/webauthncose.go` 的 `PublicKeyData`／`EC2`／`RSA`／`OKP` 结构与 `Verify`、`ToECDSA` 方法、`AKP` 解析与验签辅助函数、算法常量表与 `coseAlgorithmCurves`／`COSESignatureAlgorithmDetails` 映射表；`metadata/metadata.go` 的 BLOB 下载 `Fetch`、解码器、`Entry`／`Statement`／`StatusReport`／`AuthenticatorGetInfo` 结构及 JSON 解析、默认禁止状态列表；`metadata/types.go` 的 `Provider`／`ExtendedProvider` 接口全部方法说明、状态常量、证明类型常量；`metadata/providers/cached/provider.go` 的 `New`、`get`、`outdated`、选项与原子替换实现；`metadata/providers/memory` 提供者；`protocol/related_origins.go` 的文档 JSON 编码、HTTP 处理器、`DefaultRelatedOriginLabeler`、`OpaqueOriginPrefixes` 与不透明来源判断；`protocol/extensions_authenticator.go` 的 `assign` 其余字段映射、`Value` 与 `Extra` 辅助；`protocol/metadata.go` 的 `metadataValidateExtensions` 与 `metadataUserVerificationCapable` 实现；需要完整上下文时查阅归档原文。
- 静态观察：`ParsePublicKey` 对 OKP 先限制算法再查曲线与坐标长度，而 `validateKeyCurve` 对映射表未覆盖的算法直接放行，实际算法支持由具体校验函数与验签函数把关；`Unmarshal` 严格要求单一 CBOR 项，`UnmarshalFirst` 用剩余长度计算消耗量；未请求客户端扩展输出默认拒绝，`credProtect` 与 `credBlob` 强制只在注册仪式生效且允许比请求更严格的 credProtect；元数据按证书密钥标识符查条目仅在零 AAGUID 时触发，`GetValidateEntry` 只在条目缺失时决定是否失败；证书范围状态报告过滤依赖扩展提供者开关，而 `ValidateStatusReportsAt` 本身把证书报告保守作用于全部认证器；`Statement.Verifier` 不设 `DNSName` 与 `CurrentTime`；`relatedOriginNormalize` 丢弃路径、查询、片段与用户信息并移除默认端口；缓存提供者在缓存过期且下载失败时直接返回错误，不会回退使用过期缓存。
- 未执行：未解析任何 COSE 公钥或 CBOR 数据，未调用任何扩展校验、元数据查询、状态报告匹配、证书链验证或 Related Origins 构造函数，未读取或下载任何 MDS BLOB，未运行缓存提供者初始化；所有行为描述均来自源码静态阅读。
