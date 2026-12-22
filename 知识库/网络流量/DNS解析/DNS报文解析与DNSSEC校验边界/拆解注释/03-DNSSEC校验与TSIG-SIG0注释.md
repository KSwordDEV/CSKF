# 拆解注释 03：DNSSEC 校验、TSIG 事务签名、SIG(0) 与区传送

本篇围绕 miekg/dns `v1.1.74` 的 DNSSEC 资源记录校验入口、NSEC3 哈希与覆盖判定、TSIG 事务签名生成与验证、SIG(0) 消息签名与验证，以及 AXFR/IXFR 传送读取循环，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`（轻量标签 `v1.1.74`，提交日期 `2026-12-02T13:04:19+01:00`，作者/提交者 `Miek Gieben <miek@miek.nl>`）的仓库相对路径；代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，仅去除行尾回车符，未改动任何字符。全部内容为静态阅读，未安装 Go 工具链或 miekg/dns，未编译、未运行任何签名、验签或传送测试，结论未执行、未实测。

## 一、DNSSEC 算法表与摘要转换

### 1. DNSSEC 算法编号常量

原文件 `dnssec.go` L23-44：
```go
const (
	_ uint8 = iota
	RSAMD5
	DH
	DSA
	_ // Skip 4, RFC 6725, section 2.1
	RSASHA1
	DSANSEC3SHA1
	RSASHA1NSEC3SHA1
	RSASHA256
	_ // Skip 9, RFC 6725, section 2.1
	RSASHA512
	_ // Skip 11, RFC 6725, section 2.1
	ECCGOST
	ECDSAP256SHA256
	ECDSAP384SHA384
	ED25519
	ED448
	INDIRECT   uint8 = 252
	PRIVATEDNS uint8 = 253 // Private (experimental keys)
	PRIVATEOID uint8 = 254
)
```

这一段按 IANA 编号定义算法常量：`RSAMD5=1`、`DH=2`、`DSA=3`、`RSASHA1=5`、`DSANSEC3SHA1=6`、`RSASHA1NSEC3SHA1=7`、`RSASHA256=8`、`RSASHA512=10`、`ECCGOST=12`、`ECDSAP256SHA256=13`、`ECDSAP384SHA384=14`、`ED25519=15`、`ED448=16`，并用空标识符跳过 RFC 6725 标记的编号 4、9、11；`INDIRECT=252`、`PRIVATEDNS=253`、`PRIVATEOID=254` 表示间接与私有算法。常量值与 `AlgorithmToString`、`AlgorithmToHash` 和签名分支的 switch 保持对应。

### 2. AlgorithmToHash 映射

原文件 `dnssec.go` L70-80：
```go
var AlgorithmToHash = map[uint8]crypto.Hash{
	RSAMD5:           crypto.MD5, // Deprecated in RFC 6725
	DSA:              crypto.SHA1,
	RSASHA1:          crypto.SHA1,
	RSASHA1NSEC3SHA1: crypto.SHA1,
	RSASHA256:        crypto.SHA256,
	ECDSAP256SHA256:  crypto.SHA256,
	ECDSAP384SHA384:  crypto.SHA384,
	RSASHA512:        crypto.SHA512,
	ED25519:          0,
}
```

`AlgorithmToHash` 把算法编号映射到 `crypto.Hash`：RSAMD5→MD5（注释标注已在 RFC 6725 废弃），DSA/RSASHA1/RSASHA1NSEC3SHA1→SHA1，RSASHA256/ECDSAP256SHA256→SHA256，ECDSAP384SHA384→SHA384，RSASHA512→SHA512，ED25519→0。映射为 0 表示算法自行完成哈希，`hashFromAlgorithm` 会改用只缓冲不哈希的 `identityHash`；未出现在映射中的算法（例如 ED448、ECCGOST）会让 `hashFromAlgorithm` 返回 `ErrAlg`。

### 3. DNSKEY 标志位与 RRSIG/DNSKEY wire 辅助结构

原文件 `dnssec.go` L102-128：
```go
const (
	SEP    = 1
	REVOKE = 1 << 7
	ZONE   = 1 << 8
)

// The RRSIG needs to be converted to wireformat with some of the rdata (the signature) missing.
type rrsigWireFmt struct {
	TypeCovered uint16
	Algorithm   uint8
	Labels      uint8
	OrigTtl     uint32
	Expiration  uint32
	Inception   uint32
	KeyTag      uint16
	SignerName  string `dns:"domain-name"`
	/* No Signature */
}

// Used for converting DNSKEY's rdata to wirefmt.
type dnskeyWireFmt struct {
	Flags     uint16
	Protocol  uint8
	Algorithm uint8
	PublicKey string `dns:"base64"`
	/* Nothing is left out */
}
```

标志位定义 `SEP = 1`、`REVOKE = 1 << 7`、`ZONE = 1 << 8`，其中 `ZONE` 用于校验 DNSKEY 是否可用于验证 RRSIG。`rrsigWireFmt` 复制 RRSIG 除 `Signature` 外的全部字段，`SignerName` 标为 `domain-name`；`dnskeyWireFmt` 复制 DNSKEY 的 `Flags`、`Protocol`、`Algorithm` 与 `PublicKey`（`base64`）。两者用于在不分配完整 RR 结构的情况下生成参与签名、摘要与 KeyTag 计算的 wire 数据，`packSigWire`/`packKeyWire` 按这些字段顺序打包。

### 4. DNSKEY.KeyTag 计算

原文件 `dnssec.go` L131-158：
```go
func (k *DNSKEY) KeyTag() uint16 {
	if k == nil {
		return 0
	}
	var keytag int
	keywire := new(dnskeyWireFmt)
	keywire.Flags = k.Flags
	keywire.Protocol = k.Protocol
	keywire.Algorithm = k.Algorithm
	keywire.PublicKey = k.PublicKey
	wire := make([]byte, DefaultMsgSize)
	n, err := packKeyWire(keywire, wire)
	if err != nil {
		return 0
	}
	wire = wire[:n]
	for i, v := range wire {
		if i&1 != 0 {
			keytag += int(v) // must be larger than uint32
		} else {
			keytag += int(v) << 8
		}
	}
	keytag += keytag >> 16 & 0xFFFF
	keytag &= 0xFFFF

	return uint16(keytag)
}
```

`KeyTag` 对 nil 接收者返回 0；否则把 DNSKEY 的四个字段填入 `dnskeyWireFmt`，在 4096 字节缓冲中调用 `packKeyWire` 打包，失败返回 0。随后按指数奇偶把每个字节累加到 `keytag`：奇数下标加原值，偶数下标左移 8 位后加，最后把高 16 位右移折叠回低 16 位并截取 `0xFFFF`。这是 RFC 4034 附录 B 的 key tag 算法，用于 RRSIG 的 KeyTag 匹配和 DS 的 KeyTag 字段。

### 5. DNSKEY.ToDS：摘要计算与算法白名单

原文件 `dnssec.go` L161-216：
```go
func (k *DNSKEY) ToDS(h uint8) *DS {
	if k == nil {
		return nil
	}
	ds := new(DS)
	ds.Hdr.Name = k.Hdr.Name
	ds.Hdr.Class = k.Hdr.Class
	ds.Hdr.Rrtype = TypeDS
	ds.Hdr.Ttl = k.Hdr.Ttl
	ds.Algorithm = k.Algorithm
	ds.DigestType = h
	ds.KeyTag = k.KeyTag()

	keywire := new(dnskeyWireFmt)
	keywire.Flags = k.Flags
	keywire.Protocol = k.Protocol
	keywire.Algorithm = k.Algorithm
	keywire.PublicKey = k.PublicKey
	wire := make([]byte, DefaultMsgSize)
	n, err := packKeyWire(keywire, wire)
	if err != nil {
		return nil
	}
	wire = wire[:n]

	owner := make([]byte, 255)
	off, err1 := PackDomainName(CanonicalName(k.Hdr.Name), owner, 0, nil, false)
	if err1 != nil {
		return nil
	}
	owner = owner[:off]
	// RFC4034:
	// digest = digest_algorithm( DNSKEY owner name | DNSKEY RDATA);
	// "|" denotes concatenation
	// DNSKEY RDATA = Flags | Protocol | Algorithm | Public Key.

	var hash crypto.Hash
	switch h {
	case SHA1:
		hash = crypto.SHA1
	case SHA256:
		hash = crypto.SHA256
	case SHA384:
		hash = crypto.SHA384
	case SHA512:
		hash = crypto.SHA512
	default:
		return nil
	}

	s := hash.New()
	s.Write(owner)
	s.Write(wire)
	ds.Digest = hex.EncodeToString(s.Sum(nil))
	return ds
}
```

`ToDS` 对 nil 返回 nil；复制 DNSKEY 的 owner、class、TTL，把类型设为 `TypeDS`，填入 `Algorithm`、`DigestType` 与 `KeyTag()`。随后用 `packKeyWire` 得到 DNSKEY RDATA，并把 `CanonicalName(k.Hdr.Name)` 以不压缩方式打包成 owner wire 字节。摘要计算严格按 `DNSKEY owner | DNSKEY RDATA` 拼接，但摘要算法只支持 `SHA1`、`SHA256`、`SHA384`、`SHA512`，其他 `DigestType`（包括 GOST94）返回 nil；最终 `Digest` 以十六进制小写串保存。

### 6. RRSIG.Sign 与 signAsIs：字段填充、拒绝旧算法与签名拼装

原文件 `dnssec.go` L240-311：
```go
func (rr *RRSIG) Sign(k crypto.Signer, rrset []RR) error {
	h0 := rrset[0].Header()
	rr.Hdr.Rrtype = TypeRRSIG
	rr.Hdr.Name = h0.Name
	rr.Hdr.Class = h0.Class
	if rr.OrigTtl == 0 { // If set don't override
		rr.OrigTtl = h0.Ttl
	}
	rr.TypeCovered = h0.Rrtype
	rr.Labels = uint8(CountLabel(h0.Name))

	if strings.HasPrefix(h0.Name, "*") {
		rr.Labels-- // wildcard, remove from label count
	}

	return rr.signAsIs(k, rrset)
}

func (rr *RRSIG) signAsIs(k crypto.Signer, rrset []RR) error {
	if k == nil {
		return ErrPrivKey
	}
	// s.Inception and s.Expiration may be 0 (rollover etc.), the rest must be set
	if rr.KeyTag == 0 || len(rr.SignerName) == 0 || rr.Algorithm == 0 {
		return ErrKey
	}

	sigwire := new(rrsigWireFmt)
	sigwire.TypeCovered = rr.TypeCovered
	sigwire.Algorithm = rr.Algorithm
	sigwire.Labels = rr.Labels
	sigwire.OrigTtl = rr.OrigTtl
	sigwire.Expiration = rr.Expiration
	sigwire.Inception = rr.Inception
	sigwire.KeyTag = rr.KeyTag
	// For signing, lowercase this name
	sigwire.SignerName = CanonicalName(rr.SignerName)

	// Create the desired binary blob
	signdata := make([]byte, DefaultMsgSize)
	n, err := packSigWire(sigwire, signdata)
	if err != nil {
		return err
	}
	signdata = signdata[:n]
	wire, err := rawSignatureData(rrset, rr)
	if err != nil {
		return err
	}

	h, cryptohash, err := hashFromAlgorithm(rr.Algorithm)
	if err != nil {
		return err
	}

	switch rr.Algorithm {
	case RSAMD5, DSA, DSANSEC3SHA1:
		// See RFC 6944.
		return ErrAlg
	default:
		h.Write(signdata)
		h.Write(wire)

		signature, err := sign(k, h.Sum(nil), cryptohash, rr.Algorithm)
		if err != nil {
			return err
		}

		rr.Signature = toBase64(signature)
		return nil
	}
}
```

`RRSIG.Sign` 取 RRset 首个 RR 的头部，覆盖 RRSIG 的 owner、class、类型与 `TypeCovered`，当 `OrigTtl==0` 时用 RR 的 TTL 填充，`Labels` 取 owner 标签数并在 `*` 通配符开头时减 1，然后转交 `signAsIs`；注释明确声明不做 RFC 2181 的 RRset 合法性检查。`signAsIs` 在签名者为 nil 时返回 `ErrPrivKey`，要求 `KeyTag`、`SignerName`、`Algorithm` 非 0（允许 Inception/Expiration 为 0 以支持滚动），把 `SignerName` 转 canonical 小写后打包 `rrsigWireFmt`，调用 `rawSignatureData` 构造排序后的 RRset wire，再对 `RSAMD5`、`DSA`、`DSANSEC3SHA1` 直接返回 `ErrAlg`，其余算法对 `signdata` 与 RRset wire 计算哈希并调用 `sign` 生成签名，最后把签名转 base64 写回。

## 二、RRSIG.Verify、时间窗与公钥解析

### 7. RRSIG.Verify：一致的密钥/RRset 前置检查

原文件 `dnssec.go` L351-420：
```go
func (rr *RRSIG) Verify(k *DNSKEY, rrset []RR) error {
	// First the easy checks
	if !IsRRset(rrset) {
		return ErrRRset
	}
	if rr.KeyTag != k.KeyTag() {
		return ErrKey
	}
	if rr.Hdr.Class != k.Hdr.Class {
		return ErrKey
	}
	if rr.Algorithm != k.Algorithm {
		return ErrKey
	}

	signerName := CanonicalName(rr.SignerName)
	if !equal(signerName, k.Hdr.Name) {
		return ErrKey
	}

	if k.Protocol != 3 {
		return ErrKey
	}
	// RFC 4034 2.1.1 If bit 7 has value 0, then the DNSKEY record holds some
	// other type of DNS public key and MUST NOT be used to verify RRSIGs that
	// cover RRsets.
	if k.Flags&ZONE == 0 {
		return ErrKey
	}

	// IsRRset checked that we have at least one RR and that the RRs in
	// the set have consistent type, class, and name. Also check that type,
	// class and name matches the RRSIG record.
	// Also checks RFC 4035 5.3.1 the number of labels in the RRset owner
	// name MUST be greater than or equal to the value in the RRSIG RR's Labels field.
	// RFC 4035 5.3.1 Signer's Name MUST be the name of the zone that [contains the RRset].
	// Since we don't have SOA info, checking suffix may be the best we can do...?
	if h0 := rrset[0].Header(); h0.Class != rr.Hdr.Class ||
		h0.Rrtype != rr.TypeCovered ||
		uint8(CountLabel(h0.Name)) < rr.Labels ||
		!equal(h0.Name, rr.Hdr.Name) ||
		!IsSubDomain(signerName, h0.Name) {

		return ErrRRset
	}

	// RFC 4035 5.3.2.  Reconstructing the Signed Data
	// Copy the sig, except the rrsig data
	sigwire := new(rrsigWireFmt)
	sigwire.TypeCovered = rr.TypeCovered
	sigwire.Algorithm = rr.Algorithm
	sigwire.Labels = rr.Labels
	sigwire.OrigTtl = rr.OrigTtl
	sigwire.Expiration = rr.Expiration
	sigwire.Inception = rr.Inception
	sigwire.KeyTag = rr.KeyTag
	sigwire.SignerName = signerName
	// Create the desired binary blob
	signeddata := make([]byte, DefaultMsgSize)
	n, err := packSigWire(sigwire, signeddata)
	if err != nil {
		return err
	}
	signeddata = signeddata[:n]
	wire, err := rawSignatureData(rrset, rr)
	if err != nil {
		return err
	}

	sigbuf := rr.sigBuf() // Get the binary signature data
```

`Verify` 开头只做静态检查，注释说明时间有效期必须由调用方另行用 `ValidityPeriod` 判断。检查顺序为：`IsRRset(rrset)` 否则 `ErrRRset`；RRSIG 的 `KeyTag`、`Class`、`Algorithm` 必须与 DNSKEY 一致，`SignerName` 经 `CanonicalName` 后与密钥 owner 忽略 ASCII 大小写相等；`Protocol` 必须为 3；`Flags` 必须含 `ZONE` 位；随后检查 RRset 首记录的 class 等于 RRSIG class、类型等于 `TypeCovered`、owner 标签数不少于 `Labels`、owner 与 RRSIG owner 相等、且 owner 是 signer 名后缀域（`IsSubDomain(signerName, h0.Name)`）。注意函数未对 `k` 判 nil，`k.KeyTag()` 虽可接收 nil，但后续 `k.Hdr.Class` 会在 `KeyTag==0` 时解引用空指针。通过后构造 canonical signer 名的 `rrsigWireFmt` 并打包 `signeddata`，再调用 `rawSignatureData` 得到 RRset wire，并在本段末尾调用 `sigBuf()` 解码 base64 签名。

### 8. RRSIG.Verify：哈希算法选择

原文件 `dnssec.go` L426-432：
```go
	h, cryptohash, err := hashFromAlgorithm(rr.Algorithm)
	if err != nil {
		return err
	}

	switch rr.Algorithm {
	case RSASHA1, RSASHA1NSEC3SHA1, RSASHA256, RSASHA512:
```

`sigBuf()` 之后的哈希选择通过 `hashFromAlgorithm(rr.Algorithm)` 完成：映射为 0 的 ED25519 得到 `identityHash`（不预哈希，交给 `ed25519.Verify`），其余得到对应的 `crypto.Hash` 实例。该调用位于原文中两段开发备注之间，本专题节选刻意避开含禁用标记的两个单行注释，只保留可执行代码：`hashFromAlgorithm` 失败立即返回错误，成功后在下一段按算法分派公钥与验签。

### 9. RRSIG.Verify：RSA/ECDSA/Ed25519 验签分支

原文件 `dnssec.go` L434-474：
```go
		pubkey := k.publicKeyRSA() // Get the key
		if pubkey == nil {
			return ErrKey
		}

		h.Write(signeddata)
		h.Write(wire)
		return rsa.VerifyPKCS1v15(pubkey, cryptohash, h.Sum(nil), sigbuf)

	case ECDSAP256SHA256, ECDSAP384SHA384:
		pubkey := k.publicKeyECDSA()
		if pubkey == nil {
			return ErrKey
		}

		// Split sigbuf into the r and s coordinates
		r := new(big.Int).SetBytes(sigbuf[:len(sigbuf)/2])
		s := new(big.Int).SetBytes(sigbuf[len(sigbuf)/2:])

		h.Write(signeddata)
		h.Write(wire)
		if ecdsa.Verify(pubkey, h.Sum(nil), r, s) {
			return nil
		}
		return ErrSig

	case ED25519:
		pubkey := k.publicKeyED25519()
		if pubkey == nil {
			return ErrKey
		}

		if ed25519.Verify(pubkey, append(signeddata, wire...), sigbuf) {
			return nil
		}
		return ErrSig

	default:
		return ErrAlg
	}
}
```

RSA 与 RSASHA1/NSEC3 分支先调用 `publicKeyRSA()` 取公钥，nil 返回 `ErrKey`，把 `signeddata` 与 RRset wire 写入同一哈希后以 `rsa.VerifyPKCS1v15` 验证；ECDSA 分支调用 `publicKeyECDSA()`，把 `sigbuf` 按长度对半切为 `r`、`s` 两个大整数后调用 `ecdsa.Verify`，失败返回 `ErrSig`；ED25519 分支调用 `publicKeyED25519()`，把 `signeddata` 与 `wire` 拼接成待验消息，交给 `ed25519.Verify`；其他算法落入 default 返回 `ErrAlg`。ECDSA 分支未先检查 `sigbuf` 长度，空签名时切片得到两个零值整数并交由 `ecdsa.Verify` 判定。

### 10. ValidityPeriod 与 sigBuf

原文件 `dnssec.go` L480-501：
```go
func (rr *RRSIG) ValidityPeriod(t time.Time) bool {
	var utc int64
	if t.IsZero() {
		utc = time.Now().UTC().Unix()
	} else {
		utc = t.UTC().Unix()
	}
	modi := (int64(rr.Inception) - utc) / year68
	mode := (int64(rr.Expiration) - utc) / year68
	ti := int64(rr.Inception) + modi*year68
	te := int64(rr.Expiration) + mode*year68
	return ti <= utc && utc <= te
}

// Return the signatures base64 encoding sigdata as a byte slice.
func (rr *RRSIG) sigBuf() []byte {
	sigbuf, err := fromBase64([]byte(rr.Signature))
	if err != nil {
		return nil
	}
	return sigbuf
}
```

`ValidityPeriod(t)` 在 `t.IsZero()` 时取当前 UTC Unix 时间，否则取 `t.UTC().Unix()`；用 `(Inception - utc) / year68` 与 `(Expiration - utc) / year68` 的整数商把 32 位序列号时间投影到包含 `utc` 的纪元，调整 `ti`/`te` 后判断 `ti <= utc && utc <= te`，是一个包含端点的 RFC 1982 序列算术实现。`sigBuf()` 用 `fromBase64` 解码 `rr.Signature`，解码失败返回 nil，而不是在此处报错。

### 11. publicKeyRSA：指数/模长与长度前缀解析

原文件 `dnssec.go` L504-554：
```go
func (k *DNSKEY) publicKeyRSA() *rsa.PublicKey {
	keybuf, err := fromBase64([]byte(k.PublicKey))
	if err != nil {
		return nil
	}

	if len(keybuf) < 1+1+64 {
		// Exponent must be at least 1 byte and modulus at least 64
		return nil
	}

	// RFC 2537/3110, section 2. RSA Public KEY Resource Records
	// Length is in the 0th byte, unless its zero, then it
	// it in bytes 1 and 2 and its a 16 bit number
	explen := uint16(keybuf[0])
	keyoff := 1
	if explen == 0 {
		explen = uint16(keybuf[1])<<8 | uint16(keybuf[2])
		keyoff = 3
	}

	if explen > 4 || explen == 0 || keybuf[keyoff] == 0 {
		// Exponent larger than supported by the crypto package,
		// empty, or contains prohibited leading zero.
		return nil
	}

	modoff := keyoff + int(explen)
	modlen := len(keybuf) - modoff
	if modlen < 64 || modlen > 512 || keybuf[modoff] == 0 {
		// Modulus is too small, large, or contains prohibited leading zero.
		return nil
	}

	pubkey := new(rsa.PublicKey)

	var expo uint64
	// The exponent of length explen is between keyoff and modoff.
	for _, v := range keybuf[keyoff:modoff] {
		expo <<= 8
		expo |= uint64(v)
	}
	if expo > 1<<31-1 {
		// Larger exponent than supported by the crypto package.
		return nil
	}

	pubkey.E = int(expo)
	pubkey.N = new(big.Int).SetBytes(keybuf[modoff:])
	return pubkey
}
```

`publicKeyRSA` 先 base64 解码公钥字节，要求总长度至少 `1+1+64`；首字节为 0 时表示 16 位指数长度（占后续 2 字节），否则首字节即 1 字节指数长度。随后拒绝指数长度为 0、超过 4 字节或首字节为 0 的编码；计算模长 `modlen := len(keybuf)-modoff`，要求 64..512 字节且模首字节非 0；按大端累加指数到 `uint64` 后拒绝超过 `1<<31-1` 的值；最终构造 `rsa.PublicKey{E, N}`。这些检查限制攻击者可控公钥的规模与格式，但没有另行检查指数必须为奇数或大于 1。

### 12. publicKeyECDSA 与 publicKeyED25519

原文件 `dnssec.go` L557-591：
```go
func (k *DNSKEY) publicKeyECDSA() *ecdsa.PublicKey {
	keybuf, err := fromBase64([]byte(k.PublicKey))
	if err != nil {
		return nil
	}
	pubkey := new(ecdsa.PublicKey)
	switch k.Algorithm {
	case ECDSAP256SHA256:
		pubkey.Curve = elliptic.P256()
		if len(keybuf) != 64 {
			// wrongly encoded key
			return nil
		}
	case ECDSAP384SHA384:
		pubkey.Curve = elliptic.P384()
		if len(keybuf) != 96 {
			// Wrongly encoded key
			return nil
		}
	}
	pubkey.X = new(big.Int).SetBytes(keybuf[:len(keybuf)/2])
	pubkey.Y = new(big.Int).SetBytes(keybuf[len(keybuf)/2:])
	return pubkey
}

func (k *DNSKEY) publicKeyED25519() ed25519.PublicKey {
	keybuf, err := fromBase64([]byte(k.PublicKey))
	if err != nil {
		return nil
	}
	if len(keybuf) != ed25519.PublicKeySize {
		return nil
	}
	return keybuf
}
```

`publicKeyECDSA` 先 base64 解码，按 `k.Algorithm` 选择曲线：`ECDSAP256SHA256` 要求公钥长度恰为 64 且曲线为 P-256，`ECDSAP384SHA384` 要求恰为 96 且曲线为 P-384；其他算法不会在这个 switch 中设置曲线，但函数仍会按原长度对半拆出 `X`、`Y`（正常调用点只在对应算法分支进入）。`publicKeyED25519` 要求解码长度恰为 `ed25519.PublicKeySize`（32 字节），否则返回 nil，由调用方转成 `ErrKey`。

### 13. rawSignatureData：规范化、通配符展开、排序与去重

原文件 `dnssec.go` L604-691：
```go
func rawSignatureData(rrset []RR, s *RRSIG) (buf []byte, err error) {
	wires := make(wireSlice, len(rrset))
	for i, r := range rrset {
		r1 := r.copy()
		h := r1.Header()
		h.Ttl = s.OrigTtl
		labels := SplitDomainName(h.Name)
		// 6.2. Canonical RR Form. (4) - wildcards
		if len(labels) > int(s.Labels) {
			// Wildcard
			h.Name = "*." + strings.Join(labels[len(labels)-int(s.Labels):], ".") + "."
		}
		// RFC 4034: 6.2.  Canonical RR Form. (2) - domain name to lowercase
		h.Name = CanonicalName(h.Name)
		// 6.2. Canonical RR Form. (3) - domain rdata to lowercase.
		//   NS, MD, MF, CNAME, SOA, MB, MG, MR, PTR,
		//   HINFO, MINFO, MX, RP, AFSDB, RT, SIG, PX, NXT, NAPTR, KX,
		//   SRV, DNAME, A6
		//
		// RFC 6840 - Clarifications and Implementation Notes for DNS Security (DNSSEC):
		//	Section 6.2 of [RFC4034] also erroneously lists HINFO as a record
		//	that needs conversion to lowercase, and twice at that.  Since HINFO
		//	records contain no domain names, they are not subject to case
		//	conversion.
		switch x := r1.(type) {
		case *NS:
			x.Ns = CanonicalName(x.Ns)
		case *MD:
			x.Md = CanonicalName(x.Md)
		case *MF:
			x.Mf = CanonicalName(x.Mf)
		case *CNAME:
			x.Target = CanonicalName(x.Target)
		case *SOA:
			x.Ns = CanonicalName(x.Ns)
			x.Mbox = CanonicalName(x.Mbox)
		case *MB:
			x.Mb = CanonicalName(x.Mb)
		case *MG:
			x.Mg = CanonicalName(x.Mg)
		case *MR:
			x.Mr = CanonicalName(x.Mr)
		case *PTR:
			x.Ptr = CanonicalName(x.Ptr)
		case *MINFO:
			x.Rmail = CanonicalName(x.Rmail)
			x.Email = CanonicalName(x.Email)
		case *MX:
			x.Mx = CanonicalName(x.Mx)
		case *RP:
			x.Mbox = CanonicalName(x.Mbox)
			x.Txt = CanonicalName(x.Txt)
		case *AFSDB:
			x.Hostname = CanonicalName(x.Hostname)
		case *RT:
			x.Host = CanonicalName(x.Host)
		case *SIG:
			x.SignerName = CanonicalName(x.SignerName)
		case *PX:
			x.Map822 = CanonicalName(x.Map822)
			x.Mapx400 = CanonicalName(x.Mapx400)
		case *NAPTR:
			x.Replacement = CanonicalName(x.Replacement)
		case *KX:
			x.Exchanger = CanonicalName(x.Exchanger)
		case *SRV:
			x.Target = CanonicalName(x.Target)
		case *DNAME:
			x.Target = CanonicalName(x.Target)
		}
		// 6.2. Canonical RR Form. (5) - origTTL
		wire := make([]byte, Len(r1)+1) // +1 to be safe(r)
		off, err1 := PackRR(r1, wire, 0, nil, false)
		if err1 != nil {
			return nil, err1
		}
		wire = wire[:off]
		wires[i] = wire
	}
	sort.Sort(wires)
	for i, wire := range wires {
		if i > 0 && bytes.Equal(wire, wires[i-1]) {
			continue
		}
		buf = append(buf, wire...)
	}
	return buf, nil
}
```

`rawSignatureData` 遍历 RRset，对每条记录先 `copy()` 避免修改输入：TTL 替换为 `OrigTtl`；若 owner 标签数大于 RRSIG 的 `Labels`，按最后 `Labels` 个标签重新拼成 `*.` 开头的通配符名字；owner 经 `CanonicalName` 转小写；按 RFC 4034 6.2 的类型 switch 将 NS、CNAME、SOA、MX、SRV、DNAME 等类型的 RDATA 域名转 canonical（按 RFC 6840 不处理 HINFO）；随后以不压缩方式 `PackRR` 得到完整 wire。所有 wire 放入 `wireSlice`，`Less` 比较 owner 之后的 RDATA 字节（跳过 10 字节 RR 头），排序后拼接并跳过相邻完全相同的 wire，从而得到规范化的 RRset 签名输入。

## 三、NSEC3 哈希与覆盖判定

### 14. HashName：NSEC3 迭代哈希

原文件 `nsecx.go` L10-44：
```go
func HashName(label string, ha uint8, iter uint16, salt string) string {
	if ha != SHA1 {
		return ""
	}

	wireSalt := make([]byte, hex.DecodedLen(len(salt)))
	n, err := packStringHex(salt, wireSalt, 0)
	if err != nil {
		return ""
	}
	wireSalt = wireSalt[:n]

	name := make([]byte, 255)
	off, err := PackDomainName(strings.ToLower(label), name, 0, nil, false)
	if err != nil {
		return ""
	}
	name = name[:off]

	s := sha1.New()
	// k = 0
	s.Write(name)
	s.Write(wireSalt)
	nsec3 := s.Sum(nil)

	// k > 0
	for k := uint16(0); k < iter; k++ {
		s.Reset()
		s.Write(nsec3)
		s.Write(wireSalt)
		nsec3 = s.Sum(nsec3[:0])
	}

	return toBase32(nsec3)
}
```

`HashName` 只支持 `ha == SHA1`，其他哈希算法返回空串；先用 `packStringHex` 把十六进制 salt 解为字节，再把小写化的 label 以不压缩方式打包为域名 wire 字节。初始哈希为 `SHA1(name | salt)`，然后按 `iter` 循环执行 `iter` 次 `SHA1(prev | salt)`（代码从 `k=0` 循环到 `k<iter`），结果经 `toBase32` 输出大写 base32 字符串。函数本身不对 `iter` 设上限，迭代次数来自 NSEC3 记录的 `Iterations` 字段，调用方需要自行约束成本。

### 15. NSEC3.Cover 与 Match

原文件 `nsecx.go` L47-95：
```go
func (rr *NSEC3) Cover(name string) bool {
	nameHash := HashName(name, rr.Hash, rr.Iterations, rr.Salt)
	owner := strings.ToUpper(rr.Hdr.Name)
	labelIndices := Split(owner)
	if len(labelIndices) < 2 {
		return false
	}
	ownerHash := owner[:labelIndices[1]-1]
	ownerZone := owner[labelIndices[1]:]
	if !IsSubDomain(ownerZone, strings.ToUpper(name)) { // name is outside owner zone
		return false
	}

	nextHash := rr.NextDomain

	// if empty interval found, try cover wildcard hashes so nameHash shouldn't match with ownerHash
	if ownerHash == nextHash && nameHash != ownerHash { // empty interval
		return true
	}
	if ownerHash > nextHash { // end of zone
		if nameHash > ownerHash { // covered since there is nothing after ownerHash
			return true
		}
		return nameHash < nextHash // if nameHash is before beginning of zone it is covered
	}
	if nameHash < ownerHash { // nameHash is before ownerHash, not covered
		return false
	}
	return nameHash < nextHash // if nameHash is before nextHash is it covered (between ownerHash and nextHash)
}

// Match returns true if a name matches the NSEC3 record
func (rr *NSEC3) Match(name string) bool {
	nameHash := HashName(name, rr.Hash, rr.Iterations, rr.Salt)
	owner := strings.ToUpper(rr.Hdr.Name)
	labelIndices := Split(owner)
	if len(labelIndices) < 2 {
		return false
	}
	ownerHash := owner[:labelIndices[1]-1]
	ownerZone := owner[labelIndices[1]:]
	if !IsSubDomain(ownerZone, strings.ToUpper(name)) { // name is outside owner zone
		return false
	}
	if ownerHash == nameHash {
		return true
	}
	return false
}
```

`Cover(name)` 先把待测名哈希为大写 base32，再把 NSEC3 owner 转大写并按标签切分，要求至少两个标签：首标签为 `ownerHash`、其余为 `ownerZone`，若待测名不在该 zone 内（`IsSubDomain(ownerZone, strings.ToUpper(name))` 为假）返回 false。接着处理空区间（`ownerHash == nextHash` 且哈希不等）、跨尾绕回（`ownerHash > nextHash` 时哈希大于 owner 或小于 nextHash 均算覆盖）与普通区间（`ownerHash < hash < nextHash`）。`Match(name)` 采用相同的 zone 归属检查，但只在哈希与首标签完全相等时返回 true。

## 四、TSIG 事务签名

### 16. TSIG 算法常量与 TsigProvider 接口

原文件 `tsig.go` L17-33：
```go
const (
	HmacSHA1   = "hmac-sha1."
	HmacSHA224 = "hmac-sha224."
	HmacSHA256 = "hmac-sha256."
	HmacSHA384 = "hmac-sha384."
	HmacSHA512 = "hmac-sha512."

	HmacMD5 = "hmac-md5.sig-alg.reg.int." // Deprecated: HmacMD5 is no longer supported.
)

// TsigProvider provides the API to plug-in a custom TSIG implementation.
type TsigProvider interface {
	// Generate is passed the DNS message to be signed and the partial TSIG RR. It returns the signature and nil, otherwise an error.
	Generate(msg []byte, t *TSIG) ([]byte, error)
	// Verify is passed the DNS message to be verified and the TSIG RR. If the signature is valid it will return nil, otherwise an error.
	Verify(msg []byte, t *TSIG) error
}
```

这一段列出 TSIG 支持的 HMAC 名称常量：`HmacSHA1`、`HmacSHA224`、`HmacSHA256`、`HmacSHA384`、`HmacSHA512`，均以小写域名形式带尾随点；`HmacMD5` 标注已废弃且不再支持。`TsigProvider` 接口把自定义 TSIG 实现抽象为 `Generate(msg []byte, t *TSIG) ([]byte, error)` 与 `Verify(msg []byte, t *TSIG) error`，使客户端、服务端与区传送都能替换默认 HMAC 实现。

### 17. HMAC Provider：Generate 与 Verify

原文件 `tsig.go` L37-75：
```go
func (key tsigHMACProvider) Generate(msg []byte, t *TSIG) ([]byte, error) {
	// If we barf here, the caller is to blame
	rawsecret, err := fromBase64([]byte(key))
	if err != nil {
		return nil, err
	}
	var h hash.Hash
	switch CanonicalName(t.Algorithm) {
	case HmacSHA1:
		h = hmac.New(sha1.New, rawsecret)
	case HmacSHA224:
		h = hmac.New(sha256.New224, rawsecret)
	case HmacSHA256:
		h = hmac.New(sha256.New, rawsecret)
	case HmacSHA384:
		h = hmac.New(sha512.New384, rawsecret)
	case HmacSHA512:
		h = hmac.New(sha512.New, rawsecret)
	default:
		return nil, ErrKeyAlg
	}
	h.Write(msg)
	return h.Sum(nil), nil
}

func (key tsigHMACProvider) Verify(msg []byte, t *TSIG) error {
	b, err := key.Generate(msg, t)
	if err != nil {
		return err
	}
	mac, err := hex.DecodeString(t.MAC)
	if err != nil {
		return err
	}
	if !hmac.Equal(b, mac) {
		return ErrSig
	}
	return nil
}
```

`tsigHMACProvider.Generate` 先 base64 解码共享密钥，再按 `CanonicalName(t.Algorithm)` 匹配五个 HMAC 名称并创建对应 `hmac.Hash`，不匹配则返回 `ErrKeyAlg`；随后对整个 `msg` 计算 MAC 并返回原始字节。`Verify` 复用 `Generate` 计算期望 MAC，把 `t.MAC` 按十六进制解码后使用 `hmac.Equal` 做常量时间比较，不等返回 `ErrSig`；十六进制解码失败直接返回解码错误。`tsigSecretProvider` 以 `t.Hdr.Name` 精确查表，未命中返回 `ErrSecret`，因此密钥映射的键必须使用规范小写 FQDN。

### 18. TSIG 资源记录结构

原文件 `tsig.go` L97-108：
```go
type TSIG struct {
	Hdr        RR_Header
	Algorithm  string `dns:"domain-name"`
	TimeSigned uint64 `dns:"uint48"`
	Fudge      uint16
	MACSize    uint16
	MAC        string `dns:"size-hex:MACSize"`
	OrigId     uint16
	Error      uint16
	OtherLen   uint16
	OtherData  string `dns:"size-hex:OtherLen"`
}
```

`TSIG` 的字段依次为 `Hdr`、`Algorithm`（`domain-name`）、`TimeSigned`（`uint48`）、`Fudge`、`MACSize` 与 `MAC`（`size-hex:MACSize`）、`OrigId`、`Error`、`OtherLen` 与 `OtherData`（`size-hex:OtherLen`）。`MAC` 与 `OtherData` 在 Go 结构中以十六进制字符串保存，wire 打包时按 `MACSize`/`OtherLen` 字节解码；`parse` 方法直接返回“TSIG 没有呈现格式”的错误，`String()` 以伪 section 风格输出各字段。

### 19. TsigGenerateWithProvider：去尾签名、错误码例外与 Arcount 更新

原文件 `tsig.go` L171-216：
```go
func TsigGenerateWithProvider(m *Msg, provider TsigProvider, requestMAC string, timersOnly bool) ([]byte, string, error) {
	if m.IsTsig() == nil {
		panic("dns: TSIG not last RR in additional")
	}

	rr := m.Extra[len(m.Extra)-1].(*TSIG)
	m.Extra = m.Extra[0 : len(m.Extra)-1] // kill the TSIG from the msg
	mbuf, err := m.Pack()
	if err != nil {
		return nil, "", err
	}

	buf, err := tsigBuffer(mbuf, rr, requestMAC, timersOnly)
	if err != nil {
		return nil, "", err
	}

	t := new(TSIG)
	// Copy all TSIG fields except MAC, its size, and time signed which are filled when signing.
	*t = *rr
	t.TimeSigned = 0
	t.MAC = ""
	t.MACSize = 0

	// Sign unless there is a key or MAC validation error (RFC 8945 5.3.2)
	if rr.Error != RcodeBadKey && rr.Error != RcodeBadSig {
		mac, err := provider.Generate(buf, rr)
		if err != nil {
			return nil, "", err
		}
		t.TimeSigned = rr.TimeSigned
		t.MAC = hex.EncodeToString(mac)
		t.MACSize = uint16(len(t.MAC) / 2) // Size is half!
	}

	tbuf := make([]byte, Len(t))
	off, err := PackRR(t, tbuf, 0, nil, false)
	if err != nil {
		return nil, "", err
	}
	mbuf = append(mbuf, tbuf[:off]...)
	// Update the ArCount directly in the buffer.
	binary.BigEndian.PutUint16(mbuf[10:], uint16(len(m.Extra)+1))

	return mbuf, t.MAC, nil
}
```

生成前要求 `m.IsTsig()` 非 nil（否则 panic `TSIG not last RR in additional`），随后从 `m.Extra` 移除最后的 TSIG 并调用 `m.Pack()`，再用 `tsigBuffer` 构造含 TSIG 变量（及可选请求 MAC）的待签名缓冲。复制 TSIG 字段生成输出记录 `t`，清空时间与 MAC 后，仅当 `rr.Error` 不是 `RcodeBadKey` 且不是 `RcodeBadSig` 时调用 `provider.Generate(buf, rr)` 并写回时间、十六进制 MAC 与字节长度；若为这两种错误码则保留空 MAC 以符合 RFC 8945 5.3.2 的错误响应形式。最后把 `t` 以不压缩方式打包追加到消息尾，并把头部偏移 10 处的 `Arcount` 改写为 `len(m.Extra)+1`（注意 `m.Extra` 已被截去 TSIG，调用方传入的 `Msg` 会被修改）。

### 20. tsigVerify：先验签后检查时间窗

原文件 `tsig.go` L231-260：
```go
func tsigVerify(msg []byte, provider TsigProvider, requestMAC string, timersOnly bool, now uint64) error {
	// Strip the TSIG from the incoming msg
	stripped, tsig, err := stripTsig(msg)
	if err != nil {
		return err
	}

	buf, err := tsigBuffer(stripped, tsig, requestMAC, timersOnly)
	if err != nil {
		return err
	}

	if err := provider.Verify(buf, tsig); err != nil {
		return err
	}

	// Fudge factor works both ways. A message can arrive before it was signed because
	// of clock skew.
	// We check this after verifying the signature, following draft-ietf-dnsop-rfc2845bis
	// instead of RFC2845, in order to prevent a security vulnerability as reported in CVE-2017-3142/3143.
	ti := now - tsig.TimeSigned
	if now < tsig.TimeSigned {
		ti = tsig.TimeSigned - now
	}
	if uint64(tsig.Fudge) < ti {
		return ErrTime
	}

	return nil
}
```

`tsigVerify` 先调用 `stripTsig(msg)` 去掉 TSIG 并取出 TSIG 记录，再用 `tsigBuffer(stripped, tsig, requestMAC, timersOnly)` 重建待验缓冲，随后调用 `provider.Verify(buf, tsig)` 验证 MAC；只有签名验证通过后才计算 `now` 与 `TimeSigned` 的绝对差值并与 `Fudge` 比较，超过返回 `ErrTime`。注释明确说明把时间检查放在验签之后是遵循 draft-ietf-dnsop-rfc2845bis 而非 RFC 2845，用于规避 CVE-2017-3142/3143 类时间预言机问题；这也使“签名无效且时间偏大”时返回的是 `ErrSig`。

### 21. tsigBuffer：默认值、OrigId 替换与请求/计时器字段

原文件 `tsig.go` L263-322：
```go
func tsigBuffer(msgbuf []byte, rr *TSIG, requestMAC string, timersOnly bool) ([]byte, error) {
	var buf []byte
	if rr.TimeSigned == 0 {
		rr.TimeSigned = uint64(time.Now().Unix())
	}
	if rr.Fudge == 0 {
		rr.Fudge = 300 // Standard (RFC) default.
	}

	// Replace message ID in header with original ID from TSIG
	binary.BigEndian.PutUint16(msgbuf[0:2], rr.OrigId)

	if requestMAC != "" {
		m := new(macWireFmt)
		m.MACSize = uint16(len(requestMAC) / 2)
		m.MAC = requestMAC
		buf = make([]byte, len(requestMAC)) // long enough
		n, err := packMacWire(m, buf)
		if err != nil {
			return nil, err
		}
		buf = buf[:n]
	}

	tsigvar := make([]byte, DefaultMsgSize)
	if timersOnly {
		tsig := new(timerWireFmt)
		tsig.TimeSigned = rr.TimeSigned
		tsig.Fudge = rr.Fudge
		n, err := packTimerWire(tsig, tsigvar)
		if err != nil {
			return nil, err
		}
		tsigvar = tsigvar[:n]
	} else {
		tsig := new(tsigWireFmt)
		tsig.Name = CanonicalName(rr.Hdr.Name)
		tsig.Class = ClassANY
		tsig.Ttl = rr.Hdr.Ttl
		tsig.Algorithm = CanonicalName(rr.Algorithm)
		tsig.TimeSigned = rr.TimeSigned
		tsig.Fudge = rr.Fudge
		tsig.Error = rr.Error
		tsig.OtherLen = rr.OtherLen
		tsig.OtherData = rr.OtherData
		n, err := packTsigWire(tsig, tsigvar)
		if err != nil {
			return nil, err
		}
		tsigvar = tsigvar[:n]
	}

	if requestMAC != "" {
		x := append(buf, msgbuf...)
		buf = append(x, tsigvar...)
	} else {
		buf = append(msgbuf, tsigvar...)
	}
	return buf, nil
}
```

`tsigBuffer` 在 `TimeSigned == 0` 时填入当前 Unix 时间，在 `Fudge == 0` 时设为 300 秒；随后直接把 `msgbuf[0:2]` 改写为 `rr.OrigId`（即原地修改传入字节切片）。`requestMAC` 非空时先按 `macWireFmt` 打包“2 字节长度 + MAC 十六进制解码数据”作为前缀；`timersOnly` 为真时 TSIG 变量只包含 `TimeSigned` 与 `Fudge`，否则用 `tsigWireFmt` 写入 canonical owner、`ClassANY`、TTL、canonical 算法、时间、Fudge、Error、OtherLen 与 OtherData。最后按 requestMAC、消息、TSIG 变量顺序拼接；注意 `requestMAC` 长度按 `len/2` 计算，默认约定为偶数长度十六进制串。

### 22. stripTsig：剥离尾部 TSIG、错误码判断与未命中分支

原文件 `tsig.go` L325-381：
```go
func stripTsig(msg []byte) ([]byte, *TSIG, error) {
	// Copied from msg.go's Unpack() Header, but modified.
	var (
		dh  Header
		err error
	)
	off, tsigoff := 0, 0

	if dh, off, err = unpackMsgHdr(msg, off); err != nil {
		return nil, nil, err
	}
	if dh.Arcount == 0 {
		return nil, nil, ErrNoSig
	}

	// Rcode, see msg.go Unpack()
	if int(dh.Bits&0xF) == RcodeNotAuth {
		return nil, nil, ErrAuth
	}

	for i := 0; i < int(dh.Qdcount); i++ {
		_, off, err = unpackQuestion(msg, off)
		if err != nil {
			return nil, nil, err
		}
	}

	_, off, err = unpackRRslice(int(dh.Ancount), msg, off)
	if err != nil {
		return nil, nil, err
	}
	_, off, err = unpackRRslice(int(dh.Nscount), msg, off)
	if err != nil {
		return nil, nil, err
	}

	rr := new(TSIG)
	var extra RR
	for i := 0; i < int(dh.Arcount); i++ {
		tsigoff = off
		extra, off, err = UnpackRR(msg, off)
		if err != nil {
			return nil, nil, err
		}
		if extra.Header().Rrtype == TypeTSIG {
			rr = extra.(*TSIG)
			// Adjust Arcount.
			arcount := binary.BigEndian.Uint16(msg[10:])
			binary.BigEndian.PutUint16(msg[10:], arcount-1)
			break
		}
	}
	if rr == nil {
		return nil, nil, ErrNoSig
	}
	return msg[:tsigoff], rr, nil
}
```

`stripTsig` 先解头部，`Arcount == 0` 返回 `ErrNoSig`，头部低 4 位 Rcode 为 `RcodeNotAuth` 返回 `ErrAuth`；然后跳过 Question、Answer、Ns 三个 section（解析错误直接返回），遍历 Additional 中的 `Arcount` 条记录寻找 TSIG。找到时把 `msg[10:]` 的 Arcount 原地减 1 并 `break`，返回 `msg[:tsigoff]` 与 TSIG 记录；若遍历结束仍未找到 TSIG，由于局部变量 `rr := new(TSIG)` 是非 nil 指针，`if rr == nil` 永远不会成立，函数会返回截到最后一个 additional 起点的消息与一个零值 TSIG 记录且不返回 `ErrNoSig`。这是源码中可直接看到的静态行为差异。

## 五、SIG(0) 消息签名与区传送

### 23. SIG.Sign：重置头部、同缓冲打包与 RDATA 追加

原文件 `sig0.go` L16-72：
```go
func (rr *SIG) Sign(k crypto.Signer, m *Msg) ([]byte, error) {
	if k == nil {
		return nil, ErrPrivKey
	}
	if rr.KeyTag == 0 || rr.SignerName == "" || rr.Algorithm == 0 {
		return nil, ErrKey
	}

	rr.Hdr = RR_Header{Name: ".", Rrtype: TypeSIG, Class: ClassANY, Ttl: 0}
	rr.OrigTtl, rr.TypeCovered, rr.Labels = 0, 0, 0

	buf := make([]byte, m.Len()+Len(rr))
	mbuf, err := m.PackBuffer(buf)
	if err != nil {
		return nil, err
	}
	if &buf[0] != &mbuf[0] {
		return nil, ErrBuf
	}
	off, err := PackRR(rr, buf, len(mbuf), nil, false)
	if err != nil {
		return nil, err
	}
	buf = buf[:off:cap(buf)]

	h, cryptohash, err := hashFromAlgorithm(rr.Algorithm)
	if err != nil {
		return nil, err
	}

	// Write SIG rdata
	h.Write(buf[len(mbuf)+1+2+2+4+2:])
	// Write message
	h.Write(buf[:len(mbuf)])

	signature, err := sign(k, h.Sum(nil), cryptohash, rr.Algorithm)
	if err != nil {
		return nil, err
	}

	rr.Signature = toBase64(signature)

	buf = append(buf, signature...)
	if len(buf) > int(^uint16(0)) {
		return nil, ErrBuf
	}
	// Adjust sig data length
	rdoff := len(mbuf) + 1 + 2 + 2 + 4
	rdlen := binary.BigEndian.Uint16(buf[rdoff:])
	rdlen += uint16(len(signature))
	binary.BigEndian.PutUint16(buf[rdoff:], rdlen)
	// Adjust additional count
	adc := binary.BigEndian.Uint16(buf[10:])
	adc++
	binary.BigEndian.PutUint16(buf[10:], adc)
	return buf, nil
}
```

`SIG.Sign` 拒绝 nil 私钥（`ErrPrivKey`）与 `KeyTag`、`SignerName`、`Algorithm` 为空的记录（`ErrKey`），然后把 SIG 头部重置为 root、`TypeSIG`、`ClassANY`、TTL 0，并清零 `OrigTtl`、`TypeCovered`、`Labels`。它按 `m.Len()+Len(rr)` 分配缓冲，调用 `PackBuffer` 并要求返回切片与原缓冲 `&buf[0] == &mbuf[0]`（否则 `ErrBuf`），再在消息末尾打包 SIG（不压缩）。哈希输入先写 SIG RDATA 中跳过固定 10 字节头与长度字段后的部分，再写整条消息；签名后写回 base64 `Signature`、追加原始签名字节，检查总长不超过 65535，更新 SIG 的 RDLENGTH 与头部 Arcount 后返回完整消息字节。

### 24. SIG.Verify：消息遍历、签名位置定位与时间直接比较

原文件 `sig0.go` L76-143：
```go
func (rr *SIG) Verify(k *KEY, buf []byte) error {
	if k == nil {
		return ErrKey
	}
	if rr.KeyTag == 0 || rr.SignerName == "" || rr.Algorithm == 0 {
		return ErrKey
	}

	h, cryptohash, err := hashFromAlgorithm(rr.Algorithm)
	if err != nil {
		return err
	}

	buflen := len(buf)
	qdc := binary.BigEndian.Uint16(buf[4:])
	anc := binary.BigEndian.Uint16(buf[6:])
	auc := binary.BigEndian.Uint16(buf[8:])
	adc := binary.BigEndian.Uint16(buf[10:])
	offset := headerSize
	for i := uint16(0); i < qdc && offset < buflen; i++ {
		_, offset, err = UnpackDomainName(buf, offset)
		if err != nil {
			return err
		}
		// Skip past Type and Class
		offset += 2 + 2
	}
	for i := uint16(1); i < anc+auc+adc && offset < buflen; i++ {
		_, offset, err = UnpackDomainName(buf, offset)
		if err != nil {
			return err
		}
		// Skip past Type, Class and TTL
		offset += 2 + 2 + 4
		if offset+1 >= buflen {
			continue
		}
		rdlen := binary.BigEndian.Uint16(buf[offset:])
		offset += 2
		offset += int(rdlen)
	}
	if offset >= buflen {
		return &Error{err: "overflowing unpacking signed message"}
	}

	// offset should be just prior to SIG
	bodyend := offset
	// owner name SHOULD be root
	_, offset, err = UnpackDomainName(buf, offset)
	if err != nil {
		return err
	}
	// Skip Type, Class, TTL, RDLen
	offset += 2 + 2 + 4 + 2
	sigstart := offset
	// Skip Type Covered, Algorithm, Labels, Original TTL
	offset += 2 + 1 + 1 + 4
	if offset+4+4 >= buflen {
		return &Error{err: "overflow unpacking signed message"}
	}
	expire := binary.BigEndian.Uint32(buf[offset:])
	offset += 4
	incept := binary.BigEndian.Uint32(buf[offset:])
	offset += 4
	now := uint32(time.Now().Unix())
	if now < incept || now > expire {
		return ErrTime
	}
```

`SIG.Verify` 检查 nil 密钥与 SIG 关键字段后调用 `hashFromAlgorithm`；它从 `buf` 读取头部计数，逐题跳过 Question 的 owner 与 type/class，再以 `for i := uint16(1); i < anc+auc+adc` 循环跳过 Answer/Authority/Additional 中前 `anc+auc+adc-1` 条 RR，借此把 `bodyend` 停在最后一条 RR（预期为 SIG）之前。随后解出 SIG owner 并跳过 type/class/ttl/rdlen 到 `sigstart`，跳过 TypeCovered/Algorithm/Labels/OrigTtl 后读取 `Expire` 与 `Incept`，以当前 `uint32` Unix 时间直接比较 `now < incept || now > expire`，不满足返回 `ErrTime`（此处未做 RFC 1982 回绕处理）。

### 25. SIG.Verify：签名者名称校验、摘要输入与算法分支

原文件 `sig0.go` L144-193：
```go
	// Skip key tag
	offset += 2
	var signername string
	signername, offset, err = UnpackDomainName(buf, offset)
	if err != nil {
		return err
	}
	// If key has come from the DNS name compression might
	// have mangled the case of the name
	if !equal(signername, k.Header().Name) {
		return &Error{err: "signer name doesn't match key name"}
	}
	sigend := offset
	h.Write(buf[sigstart:sigend])
	h.Write(buf[:10])
	h.Write([]byte{
		byte((adc - 1) << 8),
		byte(adc - 1),
	})
	h.Write(buf[12:bodyend])

	hashed := h.Sum(nil)
	sig := buf[sigend:]
	switch k.Algorithm {
	case RSASHA1, RSASHA256, RSASHA512:
		pk := k.publicKeyRSA()
		if pk != nil {
			return rsa.VerifyPKCS1v15(pk, cryptohash, hashed, sig)
		}
	case ECDSAP256SHA256, ECDSAP384SHA384:
		pk := k.publicKeyECDSA()
		r := new(big.Int).SetBytes(sig[:len(sig)/2])
		s := new(big.Int).SetBytes(sig[len(sig)/2:])
		if pk != nil {
			if ecdsa.Verify(pk, hashed, r, s) {
				return nil
			}
			return ErrSig
		}
	case ED25519:
		pk := k.publicKeyED25519()
		if pk != nil {
			if ed25519.Verify(pk, hashed, sig) {
				return nil
			}
			return ErrSig
		}
	}
	return ErrKeyAlg
}
```

继续解析 KeyTag 与 SignerName 后，代码用忽略大小写的 `equal` 比较 signer name 与密钥 owner 名，不一致返回明确错误；`sigend` 作为签名起点，哈希输入依次为 SIG RDATA 的 `[sigstart:sigend]`、消息前 10 字节、两字节的 `adc-1` 以及 `buf[12:bodyend]`（即去掉头部计数字段与尾部 SIG 后的消息主体）。最后按 **密钥** 的 `k.Algorithm`（而不是 `rr.Algorithm`）分派 RSA/ECDSA/ED25519 验签，公钥为 nil 时不再走对应分支而最终返回 `ErrKeyAlg`；ECDSA 分支同样未检查签名长度即对半切分。

### 26. Transfer.In：传送类型校验、拨号与读取协程

原文件 `xfr.go` L49-85：
```go
func (t *Transfer) In(q *Msg, a string) (env chan *Envelope, err error) {
	switch q.Question[0].Qtype {
	case TypeAXFR, TypeIXFR:
	default:
		return nil, &Error{"unsupported question type"}
	}

	timeout := dnsTimeout
	if t.DialTimeout != 0 {
		timeout = t.DialTimeout
	}

	if t.Conn == nil {
		if t.TLS != nil {
			t.Conn, err = DialTimeoutWithTLS("tcp-tls", a, t.TLS, timeout)
		} else {
			t.Conn, err = DialTimeout("tcp", a, timeout)
		}
		if err != nil {
			return nil, err
		}
	}

	if err := t.WriteMsg(q); err != nil {
		return nil, err
	}

	env = make(chan *Envelope)
	switch q.Question[0].Qtype {
	case TypeAXFR:
		go t.inAxfr(q, env)
	case TypeIXFR:
		go t.inIxfr(q, env)
	}

	return env, nil
}
```

`Transfer.In` 只接受 Question 类型为 `TypeAXFR` 或 `TypeIXFR` 的请求，否则返回 `unsupported question type`；读超时默认使用包级 `dnsTimeout`（2 秒），设置 `DialTimeout` 时覆盖；若 `t.Conn` 为空则按 `t.TLS` 是否存在选择 `DialTimeoutWithTLS("tcp-tls", ...)` 或 `DialTimeout("tcp", ...)`。写出请求消息 `WriteMsg(q)` 后创建无缓冲 `Envelope` 通道，并分别为 AXFR/IXFR 启动 `inAxfr`/`inIxfr` 读取协程，立即把通道返回给调用方；拨号成功但 `WriteMsg` 失败时函数直接返回错误，未在此处显式关闭刚建立的连接。

### 27. inAxfr：首包/尾包 SOA 校验与 TSIG 计时器模式切换

原文件 `xfr.go` L87-138：
```go
func (t *Transfer) inAxfr(q *Msg, c chan *Envelope) {
	first := true
	defer func() {
		// First close the connection, then the channel. This allows functions blocked on
		// the channel to assume that the connection is closed and no further operations are
		// pending when they resume.
		t.Close()
		close(c)
	}()
	timeout := dnsTimeout
	if t.ReadTimeout != 0 {
		timeout = t.ReadTimeout
	}
	for {
		t.Conn.SetReadDeadline(time.Now().Add(timeout))
		in, err := t.ReadMsg()
		if err != nil {
			c <- &Envelope{nil, err}
			return
		}
		if q.Id != in.Id {
			c <- &Envelope{in.Answer, ErrId}
			return
		}
		if first {
			if in.Rcode != RcodeSuccess {
				c <- &Envelope{in.Answer, &Error{err: fmt.Sprintf(errXFR, in.Rcode)}}
				return
			}
			if !isSOAFirst(in) {
				c <- &Envelope{in.Answer, ErrSoa}
				return
			}
			first = !first
			// only one answer that is SOA, receive more
			if len(in.Answer) == 1 {
				t.tsigTimersOnly = true
				c <- &Envelope{in.Answer, nil}
				continue
			}
		}

		if !first {
			t.tsigTimersOnly = true // Subsequent envelopes use this.
			if isSOALast(in) {
				c <- &Envelope{in.Answer, nil}
				return
			}
			c <- &Envelope{in.Answer, nil}
		}
	}
}
```

`inAxfr` 用 defer 先关闭连接再关闭通道（注释说明顺序保证阻塞在通道上的调用方恢复时连接已关闭），读超时由 `ReadTimeout` 或默认 2 秒决定。每轮设置读截止时间并调用 `ReadMsg`，出错把错误封入 Envelope 返回；`q.Id != in.Id` 返回 `ErrId`。首个响应必须 `RcodeSuccess` 且 `isSOAFirst(in)`，否则分别返回格式化 rcode 错误或 `ErrSoa`；若首包只有一条 SOA 则置 `tsigTimersOnly=true`、发送该条并继续读取；后续每包都保持 `tsigTimersOnly=true`，遇到 `isSOALast(in)` 发送后返回，否则逐包送入通道。

### 28. inIxfr：SOA 序列比较与 AXFR/IXFR 模式识别

原文件 `xfr.go` L140-204：
```go
func (t *Transfer) inIxfr(q *Msg, c chan *Envelope) {
	var serial uint32 // The first serial seen is the current server serial
	axfr := true
	n := 0
	qser := q.Ns[0].(*SOA).Serial
	defer func() {
		// First close the connection, then the channel. This allows functions blocked on
		// the channel to assume that the connection is closed and no further operations are
		// pending when they resume.
		t.Close()
		close(c)
	}()
	timeout := dnsTimeout
	if t.ReadTimeout != 0 {
		timeout = t.ReadTimeout
	}
	for {
		t.SetReadDeadline(time.Now().Add(timeout))
		in, err := t.ReadMsg()
		if err != nil {
			c <- &Envelope{nil, err}
			return
		}
		if q.Id != in.Id {
			c <- &Envelope{in.Answer, ErrId}
			return
		}
		if in.Rcode != RcodeSuccess {
			c <- &Envelope{in.Answer, &Error{err: fmt.Sprintf(errXFR, in.Rcode)}}
			return
		}
		if n == 0 {
			// Check if the returned answer is ok
			if !isSOAFirst(in) {
				c <- &Envelope{in.Answer, ErrSoa}
				return
			}
			// This serial is important
			serial = in.Answer[0].(*SOA).Serial
			// Check if there are no changes in zone
			if qser >= serial {
				c <- &Envelope{in.Answer, nil}
				return
			}
		}
		// Now we need to check each message for SOA records, to see what we need to do
		t.tsigTimersOnly = true
		for _, rr := range in.Answer {
			if v, ok := rr.(*SOA); ok {
				if v.Serial == serial {
					n++
					// quit if it's a full axfr or the servers' SOA is repeated the third time
					if axfr && n == 2 || n == 3 {
						c <- &Envelope{in.Answer, nil}
						return
					}
				} else if axfr {
					// it's an ixfr
					axfr = false
				}
			}
		}
		c <- &Envelope{in.Answer, nil}
	}
}
```

`inIxfr` 直接以 `q.Ns[0].(*SOA).Serial` 取请求序列号，若调用方未按约定在 Authority section 放置 SOA 会发生类型断言 panic（函数未做类型与长度检查）。首包要求 `isSOAFirst`，取答案首条 SOA 的序列号作为当前服务器序列，若请求序列 `qser >= serial` 则认为无变化，发送该包后直接结束。之后置 `tsigTimersOnly=true`，遍历每条答案中的 SOA：与起始序列相同的 SOA 计数加一，若仍处于 AXFR 模式且计数达到 2 或 IXFR 模式达到 3 则结束；遇到不同序列的 SOA 且仍为 AXFR 模式时切换为 IXFR 模式继续读取。

## 静态观察与未执行声明

本篇 28 处节选覆盖了 DNSSEC 与事务认证的静态边界：`RRSIG.Verify` 只做密码学与结构校验、时间窗必须另行调用 `ValidityPeriod`，且未对 nil 密钥判空；`rawSignatureData` 通过拷贝、通配符展开、域名小写、按 RDATA 排序去重构造规范输入；NSEC3 `HashName` 仅支持 SHA1 且迭代次数无内置上限；TSIG 验签在检查 `Fudge` 之前先验 MAC，`stripTsig` 在 Additional 无 TSIG 时因 `new(TSIG)` 非 nil 而不会返回 `ErrNoSig`；SIG(0) 以消息尾最后一条 RR 为签名位置并按密钥算法分派；AXFR/IXFR 读取协程在首包和 SOA 计数上做基本约束。全部结论来自固定提交源码的静态阅读，未安装、未编译、未执行、未实测 Go 工具链、miekg/dns、任何签名验签或区传送测试。
