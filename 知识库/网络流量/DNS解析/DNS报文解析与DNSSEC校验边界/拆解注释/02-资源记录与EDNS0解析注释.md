# 拆解注释 02：资源记录类型、EDNS0 选项与区域文件解析

本篇围绕 miekg/dns `v1.1.74` 的资源记录接口与类型表、典型 RR 结构体及生成打包/解包代码、EDNS0 选项编解码、以及文本区域文件解析中的 `$INCLUDE` 与 TXT 切分，节选 28 处上游源码并逐段说明。所有行号均对应固定提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`（轻量标签 `v1.1.74`，提交日期 `2026-12-02T13:04:19+01:00`，作者/提交者 `Miek Gieben <miek@miek.nl>`）的仓库相对路径；代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，仅去除行尾回车符，未改动任何字符。全部内容为静态阅读，未安装 Go 工具链或 miekg/dns，未编译、未运行任何解析测试或 DNS 查询，结论未执行、未实测。

## 一、RR 接口、常量与包头字段

### 1. 全局尺寸常量与 Error 类型

原文件 `dns.go` L8-18：
```go
const (
	year68     = 1 << 31 // For RFC1982 (Serial Arithmetic) calculations in 32 bits.
	defaultTtl = 3600    // Default internal TTL.

	// DefaultMsgSize is the standard default for messages larger than 512 bytes.
	DefaultMsgSize = 4096
	// MinMsgSize is the minimal size of a DNS packet.
	MinMsgSize = 512
	// MaxMsgSize is the largest possible DNS packet.
	MaxMsgSize = 65535
)
```

`dns.go` 顶部定义五个基础常量：`year68 = 1 << 31` 用于 RFC 1982 序列号算术，`defaultTtl = 3600` 是文本解析与内部默认 TTL，`DefaultMsgSize = 4096` 是较大消息的默认缓冲，`MinMsgSize = 512` 是经典 DNS 最小报文尺寸，`MaxMsgSize = 65535` 是 16 位长度字段极限。紧随其后的 `Error` 以 `err` 字段保存消息，`Error()` 方法在接收者为 nil 时返回 `dns: <nil>`，否则加上 `dns: ` 前缀，因此可用哨兵错误精确比较。

### 2. RR 接口与 RR_Header

原文件 `dns.go` L31-73：
```go
type RR interface {
	// Header returns the header of an resource record. The header contains
	// everything up to the rdata.
	Header() *RR_Header
	// String returns the text representation of the resource record.
	String() string

	// copy returns a copy of the RR
	copy() RR

	// len returns the length (in octets) of the compressed or uncompressed RR in wire format.
	//
	// If compression is nil, the uncompressed size will be returned, otherwise the compressed
	// size will be returned and domain names will be added to the map for future compression.
	len(off int, compression map[string]struct{}) int

	// pack packs the records RDATA into wire format. The header will
	// already have been packed into msg.
	pack(msg []byte, off int, compression compressionMap, compress bool) (off1 int, err error)

	// unpack unpacks an RR from wire format.
	//
	// This will only be called on a new and empty RR type with only the header populated. It
	// will only be called if the record's RDATA is non-empty.
	unpack(msg []byte, off int) (off1 int, err error)

	// parse parses an RR from zone file format.
	//
	// This will only be called on a new and empty RR type with only the header populated.
	parse(c *zlexer, origin string) *ParseError

	// isDuplicate returns whether the two RRs are duplicates.
	isDuplicate(r2 RR) bool
}

// RR_Header is the header all DNS resource records share.
type RR_Header struct {
	Name     string `dns:"cdomain-name"`
	Rrtype   uint16
	Class    uint16
	Ttl      uint32
	Rdlength uint16 // Length of data after header.
}
```

`RR` 接口要求实现 `Header()`、`String()`、深拷贝 `copy()`、长度估算 `len()`、wire 打包 `pack()`、wire 解包 `unpack()`、区域文件解析 `parse()` 与去重判定 `isDuplicate()`；接口注释说明 `unpack` 只会作用于仅填好头部的新建空 RR，且只在 RDATA 非空时调用。`RR_Header` 包含 `Name`（标签 `dns:"cdomain-name"`，可压缩）、`Rrtype`、`Class`、`Ttl` 与 `Rdlength`，是所有具体 RR 的第一个字段；`RR_Header.len` 以 `domainNameLen(..., true)` 加固定 10 字节计算头部长度，`pack`/`unpack`/`parse` 对裸头类型直接返回或 panic，表示它不应单独作为数据 RR 参与这些路径。

### 3. ToRFC3597 与 fromRFC3597 转换

原文件 `dns.go` L116-158：
```go
func (rr *RFC3597) ToRFC3597(r RR) error {
	buf := make([]byte, Len(r))
	headerEnd, off, err := packRR(r, buf, 0, compressionMap{}, false)
	if err != nil {
		return err
	}
	buf = buf[:off]

	*rr = RFC3597{Hdr: *r.Header()}
	rr.Hdr.Rdlength = uint16(off - headerEnd)

	if noRdata(rr.Hdr) {
		return nil
	}

	_, err = rr.unpack(buf, headerEnd)
	return err
}

// fromRFC3597 converts an unknown RR representation from RFC 3597 to the known RR type.
func (rr *RFC3597) fromRFC3597(r RR) error {
	hdr := r.Header()
	*hdr = rr.Hdr

	// Can't overflow uint16 as the length of Rdata is validated in (*RFC3597).parse.
	// We can only get here when rr was constructed with that method.
	hdr.Rdlength = uint16(hex.DecodedLen(len(rr.Rdata)))

	if noRdata(*hdr) {
		// Dynamic update.
		return nil
	}

	// rr.pack requires an extra allocation and a copy so we just decode Rdata
	// manually, it's simpler anyway.
	msg, err := hex.DecodeString(rr.Rdata)
	if err != nil {
		return err
	}

	_, err = r.unpack(msg, 0)
	return err
}
```

`ToRFC3597` 把已知 RR 转成 RFC 3597 未知类型表示：按 `Len(r)` 分配缓冲，调用 `packRR(..., compress=false)` 得到未压缩 RDATA，复制头部并把 `Rdlength` 设为实际 RDATA 长度，零 RDATA 直接返回，否则用 `rr.unpack` 把原 RDATA 字节保存为十六进制串。`fromRFC3597` 反向复制头部、按 `hex.DecodedLen` 计算 RDATA 长度，空 RDATA 直接返回（动态更新场景），否则 `hex.DecodeString` 解码后调用具体类型的 `unpack` 从偏移 0 解包；注释说明长度不会溢出 `uint16`，因为 `RFC3597.parse` 已校验。

### 4. 类型常量表（节选至 TypeDS）

原文件 `types.go` L24-66：
```go
const (
	// valid RR_Header.Rrtype and Question.qtype

	TypeNone       uint16 = 0
	TypeA          uint16 = 1
	TypeNS         uint16 = 2
	TypeMD         uint16 = 3
	TypeMF         uint16 = 4
	TypeCNAME      uint16 = 5
	TypeSOA        uint16 = 6
	TypeMB         uint16 = 7
	TypeMG         uint16 = 8
	TypeMR         uint16 = 9
	TypeNULL       uint16 = 10
	TypePTR        uint16 = 12
	TypeHINFO      uint16 = 13
	TypeMINFO      uint16 = 14
	TypeMX         uint16 = 15
	TypeTXT        uint16 = 16
	TypeRP         uint16 = 17
	TypeAFSDB      uint16 = 18
	TypeX25        uint16 = 19
	TypeISDN       uint16 = 20
	TypeRT         uint16 = 21
	TypeNSAPPTR    uint16 = 23
	TypeSIG        uint16 = 24
	TypeKEY        uint16 = 25
	TypePX         uint16 = 26
	TypeGPOS       uint16 = 27
	TypeAAAA       uint16 = 28
	TypeLOC        uint16 = 29
	TypeNXT        uint16 = 30
	TypeEID        uint16 = 31
	TypeNIMLOC     uint16 = 32
	TypeSRV        uint16 = 33
	TypeATMA       uint16 = 34
	TypeNAPTR      uint16 = 35
	TypeKX         uint16 = 36
	TypeCERT       uint16 = 37
	TypeDNAME      uint16 = 39
	TypeOPT        uint16 = 41 // EDNS
	TypeAPL        uint16 = 42
	TypeDS         uint16 = 43
```

这一段是资源记录类型常量的开头，覆盖 `TypeA=1`、`TypeCNAME=5`、`TypeSOA=6`、`TypeMX=15`、`TypeTXT=16`、`TypeSIG=24`、`TypeAAAA=28`、`TypeSRV=33`、`TypeOPT=41`、`TypeDS=43` 等；文件后面还定义 `TypeRRSIG=46`、`TypeNSEC=47`、`TypeDNSKEY=48`、`TypeNSEC3=50`、`TypeNSEC3PARAM=51`、`TypeSVCB=64`、`TypeHTTPS=65`、`TypeTKEY=249`、`TypeTSIG=250`、仅用于 Question 的 `TypeIXFR=251`/`TypeAXFR=252`/`TypeANY=255` 以及 `TypeTA=32768`/`TypeDLV=32769` 等。类型常量是 `TypeToRR` 映射、文本解析与 wire 解包分派的共同依据。

### 5. Rcode 与 Opcode 常量

原文件 `types.go` L129-158：
```go
	RcodeSuccess                    = 0  // NoError   - No Error                          [DNS]
	RcodeFormatError                = 1  // FormErr   - Format Error                      [DNS]
	RcodeServerFailure              = 2  // ServFail  - Server Failure                    [DNS]
	RcodeNameError                  = 3  // NXDomain  - Non-Existent Domain               [DNS]
	RcodeNotImplemented             = 4  // NotImp    - Not Implemented                   [DNS]
	RcodeRefused                    = 5  // Refused   - Query Refused                     [DNS]
	RcodeYXDomain                   = 6  // YXDomain  - Name Exists when it should not    [DNS Update]
	RcodeYXRrset                    = 7  // YXRRSet   - RR Set Exists when it should not  [DNS Update]
	RcodeNXRrset                    = 8  // NXRRSet   - RR Set that should exist does not [DNS Update]
	RcodeNotAuth                    = 9  // NotAuth   - Server Not Authoritative for zone [DNS Update]
	RcodeNotZone                    = 10 // NotZone   - Name not contained in zone        [DNS Update/TSIG]
	RcodeStatefulTypeNotImplemented = 11 // DSOTypeNI - DSO-TYPE not implemented          [DNS Stateful Operations] https://www.rfc-editor.org/rfc/rfc8490.html#section-10.2
	RcodeBadSig                     = 16 // BADSIG    - TSIG Signature Failure            [TSIG]  https://www.rfc-editor.org/rfc/rfc6895.html#section-2.3
	RcodeBadVers                    = 16 // BADVERS   - Bad OPT Version                   [EDNS0] https://www.rfc-editor.org/rfc/rfc6895.html#section-2.3
	RcodeBadKey                     = 17 // BADKEY    - Key not recognized                [TSIG]
	RcodeBadTime                    = 18 // BADTIME   - Signature out of time window      [TSIG]
	RcodeBadMode                    = 19 // BADMODE   - Bad TKEY Mode                     [TKEY]
	RcodeBadName                    = 20 // BADNAME   - Duplicate key name                [TKEY]
	RcodeBadAlg                     = 21 // BADALG    - Algorithm not supported           [TKEY]
	RcodeBadTrunc                   = 22 // BADTRUNC  - Bad Truncation                    [TSIG]
	RcodeBadCookie                  = 23 // BADCOOKIE - Bad/missing Server Cookie         [DNS Cookies]

	// Message Opcodes. There is no 3.
	OpcodeQuery    = 0
	OpcodeIQuery   = 1
	OpcodeStatus   = 2
	OpcodeNotify   = 4
	OpcodeUpdate   = 5
	OpcodeStateful = 6
)
```

这一段列出 Rcode 与 Opcode 数值：`RcodeSuccess=0`、`RcodeFormatError=1`、`RcodeServerFailure=2`、`RcodeNameError=3`、`RcodeNotImplemented=4`、`RcodeRefused=5` 为常见响应码；`RcodeBadSig` 与 `RcodeBadVers` 同为 16，分别用于 TSIG 与 EDNS；TSIG 相关的 `RcodeBadKey=17`、`RcodeBadTime=18`、`RcodeBadTrunc=22` 与 DNS Cookie 的 `RcodeBadCookie=23` 也在其中。Opcode 仅有 `Query=0`、`IQuery=1`、`Status=2`、`Notify=4`、`Update=5`、`Stateful=6`，注释提示没有 3。

### 6. Header 结构与标志位掩码

原文件 `types.go` L198-216：
```go
type Header struct {
	Id                                 uint16
	Bits                               uint16
	Qdcount, Ancount, Nscount, Arcount uint16
}

const (
	headerSize = 12

	// Header.Bits
	_QR = 1 << 15 // query/response (response=1)
	_AA = 1 << 10 // authoritative
	_TC = 1 << 9  // truncated
	_RD = 1 << 8  // recursion desired
	_RA = 1 << 7  // recursion available
	_Z  = 1 << 6  // Z
	_AD = 1 << 5  // authenticated data
	_CD = 1 << 4  // checking disabled
)
```

`Header` 是 12 字节 wire 头的 Go 表示，字段依次为 `Id`、`Bits` 与四个 `uint16` 计数，`headerSize = 12`。位掩码定义 `_QR=1<<15`、`_AA=1<<10`、`_TC=1<<9`、`_RD=1<<8`、`_RA=1<<7`、`_Z=1<<6`、`_AD=1<<5`、`_CD=1<<4`；`Bits` 中 `Opcode` 占 4 位、`Rcode` 占低 4 位，打包与 `setHdr` 均按这些掩码读写。头部只有 12 字节固定布局，位域含义由掩码解释，`Msg.unpack` 与服务器接受策略均直接读取 `Header`。

### 7. Question 结构与长度估算

原文件 `types.go` L266-276：
```go
type Question struct {
	Name   string `dns:"cdomain-name"` // "cdomain-name" specifies encoding (and may be compressed)
	Qtype  uint16
	Qclass uint16
}

func (q *Question) len(off int, compression map[string]struct{}) int {
	l := domainNameLen(q.Name, off, compression, true)
	l += 2 + 2
	return l
}
```

`Question` 含 `Name`（`dns:"cdomain-name"` 可压缩）、`Qtype`、`Qclass` 三个字段；注释说明原始 RFC 允许多个问题但实践上服务器普遍视多问题为错误，推荐每个消息只放一个问题。`len()` 用 `domainNameLen(q.Name, off, compression, true)` 加 4 字节计算 Question 的 wire 长度，`String()` 按 `;name\tCLASS\tTYPE` 输出类似 dig 的文本形式。

## 二、典型 RR 结构与生成的 pack/unpack

### 8. SOA 与 TXT 结构

原文件 `types.go` L498-529：
```go
type SOA struct {
	Hdr     RR_Header
	Ns      string `dns:"cdomain-name"`
	Mbox    string `dns:"cdomain-name"`
	Serial  uint32
	Refresh uint32
	Retry   uint32
	Expire  uint32
	Minttl  uint32
}

func (rr *SOA) String() string {
	return rr.Hdr.String() + sprintName(rr.Ns) + " " + sprintName(rr.Mbox) +
		" " + strconv.FormatInt(int64(rr.Serial), 10) +
		" " + strconv.FormatInt(int64(rr.Refresh), 10) +
		" " + strconv.FormatInt(int64(rr.Retry), 10) +
		" " + strconv.FormatInt(int64(rr.Expire), 10) +
		" " + strconv.FormatInt(int64(rr.Minttl), 10)
}

// TXT RR. See RFC 1035.
type TXT struct {
	Hdr RR_Header
	Txt []string `dns:"txt"`
}

func (rr *TXT) String() string { return rr.Hdr.String() + sprintTxt(rr.Txt) }

func sprintName(s string) string {
	var dst strings.Builder

	for i := 0; i < len(s); {
```

`SOA` 的 `Ns` 与 `Mbox` 标记为 `cdomain-name`（可压缩），其余 `Serial`、`Refresh`、`Retry`、`Expire`、`Minttl` 为 `uint32`，`String()` 按 `Ns Mbox Serial Refresh Retry Expire Minttl` 顺序拼接。`TXT` 仅含 `Hdr` 与 `Txt []string`（标签 `dns:"txt"`），长度与打包由 `unpackStringTxt`/`packStringTxt` 按每段 255 字节上限处理；`sprintTxt` 负责给各段加引号与转义。两个结构是后续生成 `pack`/`unpack` 代码与区域文件解析的字段依据。

### 9. SIG、RRSIG 与 NSEC 结构

原文件 `types.go` L919-961：
```go
type SIG struct {
	RRSIG
}

// RRSIG RR. See RFC 4034 and RFC 3755.
type RRSIG struct {
	Hdr         RR_Header
	TypeCovered uint16
	Algorithm   uint8
	Labels      uint8
	OrigTtl     uint32
	Expiration  uint32
	Inception   uint32
	KeyTag      uint16
	SignerName  string `dns:"domain-name"`
	Signature   string `dns:"base64"`
}

func (rr *RRSIG) String() string {
	s := rr.Hdr.String()
	s += Type(rr.TypeCovered).String()
	s += " " + strconv.Itoa(int(rr.Algorithm)) +
		" " + strconv.Itoa(int(rr.Labels)) +
		" " + strconv.FormatInt(int64(rr.OrigTtl), 10) +
		" " + TimeToString(rr.Expiration) +
		" " + TimeToString(rr.Inception) +
		" " + strconv.Itoa(int(rr.KeyTag)) +
		" " + sprintName(rr.SignerName) +
		" " + rr.Signature
	return s
}

// NXT RR. See RFC 2535.
type NXT struct {
	NSEC
}

// NSEC RR. See RFC 4034 and RFC 3755.
type NSEC struct {
	Hdr        RR_Header
	NextDomain string   `dns:"domain-name"`
	TypeBitMap []uint16 `dns:"nsec"`
}
```

`SIG` 直接嵌入 `RRSIG` 以复用字段，注释说明 SIG 仅用于 SIG(0)；`RRSIG` 含 `TypeCovered`、`Algorithm`、`Labels`、`OrigTtl`、`Expiration`、`Inception`、`KeyTag`、`SignerName`（`dns:"domain-name"`，不可压缩）与 `Signature`（`dns:"base64"`）。`NSEC` 含 `NextDomain`（`domain-name`）与 `TypeBitMap []uint16`（`dns:"nsec"`），其 `len()` 分别调用 `domainNameLen(..., false)` 与 `typeBitMapLen`；`String()` 把类型列表逐个转成类型名。

### 10. DS 结构

原文件 `types.go` L985-991：
```go
type DS struct {
	Hdr        RR_Header
	KeyTag     uint16
	Algorithm  uint8
	DigestType uint8
	Digest     string `dns:"hex"`
}
```

`DS` 是委托签名记录，字段为 `KeyTag`、`Algorithm`、`DigestType` 与 `Digest string`（标签 `dns:"hex"`，wire 中按十六进制解码为摘要字节）；`String()` 将 `Digest` 转为大写输出。`DLV` 与 `CDS` 通过嵌入 `DS` 复用字段与打包逻辑，`ToCDS` 只修改 `Rrtype`。`Digest` 的 `hex` 标签会在生成的 `unpack` 中分派到 `unpackStringHex`，并用 `RDATA` 边界约束解码长度。

### 11. DNSKEY 结构

原文件 `types.go` L1065-1071：
```go
type DNSKEY struct {
	Hdr       RR_Header
	Flags     uint16
	Protocol  uint8
	Algorithm uint8
	PublicKey string `dns:"base64"`
}
```

`DNSKEY` 含 `Flags`、`Protocol`、`Algorithm` 与 `PublicKey string`（标签 `dns:"base64"`）；`KEY` 与 `CDNSKEY` 同过嵌入 `DNSKEY` 复用结构。`String()` 依次输出 flags、protocol、algorithm 与 base64 公钥。`dnssec.go` 对 `Flags` 的 `ZONE`、`SEP`、`REVOKE` 位与 `Protocol==3` 的检查，以及 `publicKeyRSA/ECDSA/ED25519` 的解析都建立在这一字段布局与 `base64` 标签之上。

### 12. NSEC3 与 NSEC3PARAM 结构

原文件 `types.go` L1168-1208：
```go
type NSEC3 struct {
	Hdr        RR_Header
	Hash       uint8
	Flags      uint8
	Iterations uint16
	SaltLength uint8
	Salt       string `dns:"size-hex:SaltLength"`
	HashLength uint8
	NextDomain string   `dns:"size-base32:HashLength"`
	TypeBitMap []uint16 `dns:"nsec"`
}

func (rr *NSEC3) String() string {
	s := rr.Hdr.String()
	s += strconv.Itoa(int(rr.Hash)) +
		" " + strconv.Itoa(int(rr.Flags)) +
		" " + strconv.Itoa(int(rr.Iterations)) +
		" " + saltToString(rr.Salt) +
		" " + rr.NextDomain
	for _, t := range rr.TypeBitMap {
		s += " " + Type(t).String()
	}
	return s
}

func (rr *NSEC3) len(off int, compression map[string]struct{}) int {
	l := rr.Hdr.len(off, compression)
	l += 6 + len(rr.Salt)/2 + 1 + len(rr.NextDomain) + 1
	l += typeBitMapLen(rr.TypeBitMap)
	return l
}

// NSEC3PARAM RR. See RFC 5155.
type NSEC3PARAM struct {
	Hdr        RR_Header
	Hash       uint8
	Flags      uint8
	Iterations uint16
	SaltLength uint8
	Salt       string `dns:"size-hex:SaltLength"`
}
```

`NSEC3` 含 `Hash`、`Flags`、`Iterations`、`SaltLength` 与 `Salt`（`dns:"size-hex:SaltLength"`）、`HashLength` 与 `NextDomain`（`dns:"size-base32:HashLength"`）以及 `TypeBitMap`（`nsec`）；生成器会把 `size-hex`/`size-base32` 分派到带显式结束边界的解包函数。`len()` 按 6 字节固定字段、盐长度的一半、下一哈希长度与位图长度估算；`NSEC3PARAM` 复用前六个字段，不包含 `NextDomain` 与位图。

### 13. 生成的 CNAME.unpack

原文件 `zmsg.go` L1439-1448：
```go
func (rr *CNAME) unpack(msg []byte, off int) (off1 int, err error) {
	rdStart := off
	_ = rdStart

	rr.Target, off, err = UnpackDomainName(msg, off)
	if err != nil {
		return off, fmt.Errorf("CNAME.Target: %w", err)
	}
	return off, nil
}
```

`zmsg.go` 由 `msg_generate.go` 生成，此处 `CNAME.unpack` 保存起始偏移到 `rdStart`（用于长度前缀字段，本类型未使用）并调用 `UnpackDomainName` 解出 `Target`，错误包装为 `CNAME.Target: %w`。生成代码本身不检查消费是否精确匹配 RDLENGTH，这一校验由外层 `UnpackRRWithHeader` 在调用 `rr.unpack` 后比较 `off` 与 `end` 完成。

### 14. 生成的 TXT.pack

原文件 `zmsg.go` L1151-1157：
```go
func (rr *TXT) pack(msg []byte, off int, compression compressionMap, compress bool) (off1 int, err error) {
	off, err = packStringTxt(rr.Txt, msg, off)
	if err != nil {
		return off, err
	}
	return off, nil
}
```

`TXT.pack` 直接委托 `packStringTxt(rr.Txt, msg, off)`：逐段调用 `packTxtString` 写入长度字节与内容，每段最多 255 字节，缓冲不足返回 `ErrBuf`；`TXT` 不含域名，因此没有使用传入的压缩映射与 `compress` 参数。这是生成器对切片标签 `dns:"txt"` 的典型分派结果。

### 15. 生成的 TXT.unpack

原文件 `zmsg.go` L2978-2985：
```go
func (rr *TXT) unpack(msg []byte, off int) (off1 int, err error) {
	rdStart := off
	_ = rdStart

	rr.Txt, off, err = unpackStringTxt(msg, off)
	if err != nil {
		return off, fmt.Errorf("TXT.Txt: %w", err)
	}
```

`TXT.unpack` 调用 `unpackStringTxt(msg, off)` 循环读取一段或多段字符串，直到耗尽传入的 RDATA 子切片；出错时把错误包装为 `TXT.Txt: %w`。由于 `unpackStringTxt` 自身只处理单段 `unpackString` 的错误，若 RDATA 内含多余或截断的长度字节会在此路径报 `ErrBuf`，而外层 `UnpackRRWithHeader` 仍会检查最终偏移是否等于 `end`。

### 16. 生成的 SVCB.pack

原文件 `zmsg.go` L1003-1017：
```go
func (rr *SVCB) pack(msg []byte, off int, compression compressionMap, compress bool) (off1 int, err error) {
	off, err = packUint16(rr.Priority, msg, off)
	if err != nil {
		return off, err
	}
	off, err = packDomainName(rr.Target, msg, off, compression, false)
	if err != nil {
		return off, err
	}
	off, err = packDataSVCB(rr.Value, msg, off)
	if err != nil {
		return off, err
	}
	return off, nil
}
```

`SVCB.pack` 依次写入 `Priority`（uint16）、`Target` 域名（调用 `packDomainName(..., compression, false)`，明确禁用压缩）与 `Value` 键值对列表（调用 `packDataSVCB`，内部会克隆、按键排序、拒绝重复键）。SVCB/HTTPS 的 Target 不允许压缩符合 RFC 9460 的 wire 约束；任一字段错误立即返回，由外层 `packRR` 负责计算并回填 RDLENGTH。

### 17. 生成的 SVCB.unpack

原文件 `zmsg.go` L2743-2775：
```go
func (rr *SVCB) unpack(msg []byte, off int) (off1 int, err error) {
	rdStart := off
	_ = rdStart

	rr.Priority, off, err = unpackUint16(msg, off)
	if err != nil {
		return off, fmt.Errorf("SVCB.Priority: %w", err)
	}
	if off == len(msg) {
		return off, nil
	}
	rr.Target, off, err = UnpackDomainName(msg, off)
	if err != nil {
		return off, fmt.Errorf("SVCB.Target: %w", err)
	}
	if off == len(msg) {
		return off, nil
	}
	rr.Value, off, err = unpackDataSVCB(msg, off)
	if err != nil {
		return off, fmt.Errorf("SVCB.Value: %w", err)
	}
	return off, nil
}

func (rr *TA) unpack(msg []byte, off int) (off1 int, err error) {
	rdStart := off
	_ = rdStart

	rr.KeyTag, off, err = unpackUint16(msg, off)
	if err != nil {
		return off, fmt.Errorf("TA.KeyTag: %w", err)
	}
```

`SVCB.unpack` 先读 `Priority`，若恰好到达 RDATA 子切片末尾则提前返回 nil；否则解 `Target`，再次检查是否到达末尾；最后把剩余部分交给 `unpackDataSVCB`，逐项解出键值对。每次错误都带字段名前缀包装；提前返回与 `UnpackRRWithHeader` 的 `off == end` 检查共同允许某些前缀字段存在而后续字段缺省的情况被接受。

## 三、EDNS0 OPT 记录与选项

### 18. EDNS0 选项码与 DO/CO 标志常量

原文件 `edns.go` L13-33：
```go
const (
	EDNS0LLQ          = 0x1     // long lived queries: http://tools.ietf.org/html/draft-sekar-dns-llq-01
	EDNS0UL           = 0x2     // update lease draft: http://files.dns-sd.org/draft-sekar-dns-ul.txt
	EDNS0NSID         = 0x3     // nsid (See RFC 5001)
	EDNS0ESU          = 0x4     // ENUM Source-URI draft: https://datatracker.ietf.org/doc/html/draft-kaplan-enum-source-uri-00
	EDNS0DAU          = 0x5     // DNSSEC Algorithm Understood
	EDNS0DHU          = 0x6     // DS Hash Understood
	EDNS0N3U          = 0x7     // NSEC3 Hash Understood
	EDNS0SUBNET       = 0x8     // client-subnet (See RFC 7871)
	EDNS0EXPIRE       = 0x9     // EDNS0 expire
	EDNS0COOKIE       = 0xa     // EDNS0 Cookie
	EDNS0TCPKEEPALIVE = 0xb     // EDNS0 tcp keep alive (See RFC 7828)
	EDNS0PADDING      = 0xc     // EDNS0 padding (See RFC 7830)
	EDNS0EDE          = 0xf     // EDNS0 extended DNS errors (See RFC 8914)
	EDNS0REPORTING    = 0x12    // EDNS0 reporting (See RFC 9567)
	EDNS0ZONEVERSION  = 0x13    // EDNS0 Zone Version (See RFC 9660)
	EDNS0LOCALSTART   = 0xFDE9  // Beginning of range reserved for local/experimental use (See RFC 6891)
	EDNS0LOCALEND     = 0xFFFE  // End of range reserved for local/experimental use (See RFC 6891)
	_DO               = 1 << 15 // DNSSEC OK
	_CO               = 1 << 14 // Compact Answers OK
)
```

这一段定义 EDNS0 选项码：`EDNS0LLQ=0x1`、`EDNS0UL=0x2`、`EDNS0NSID=0x3`、`EDNS0ESU=0x4`、`EDNS0DAU=0x5`、`EDNS0DHU=0x6`、`EDNS0N3U=0x7`、`EDNS0SUBNET=0x8`、`EDNS0EXPIRE=0x9`、`EDNS0COOKIE=0xa`、`EDNS0TCPKEEPALIVE=0xb`、`EDNS0PADDING=0xc`、`EDNS0EDE=0xf`、`EDNS0REPORTING=0x12`、`EDNS0ZONEVERSION=0x13`，本地实验范围为 `0xFDE9`..`0xFFFE`。`_DO=1<<15` 与 `_CO=1<<14` 是 OPT 的 TTL 字段中的标志位，分别表示 DNSSEC OK 与 Compact Answers OK。

### 19. OPT 的 Version、ExtendedRcode 与 UDPSize 访问器

原文件 `edns.go` L161-190：
```go
func (rr *OPT) Version() uint8 {
	return uint8(rr.Hdr.Ttl & 0x00FF0000 >> 16)
}

// SetVersion sets the version of EDNS. This is usually zero.
func (rr *OPT) SetVersion(v uint8) {
	rr.Hdr.Ttl = rr.Hdr.Ttl&0xFF00FFFF | uint32(v)<<16
}

// ExtendedRcode returns the EDNS extended RCODE field (the upper 8 bits of the TTL).
func (rr *OPT) ExtendedRcode() int {
	return int(rr.Hdr.Ttl&0xFF000000>>24) << 4
}

// SetExtendedRcode sets the EDNS extended RCODE field.
//
// If the RCODE is not an extended RCODE, will reset the extended RCODE field to 0.
func (rr *OPT) SetExtendedRcode(v uint16) {
	rr.Hdr.Ttl = rr.Hdr.Ttl&0x00FFFFFF | uint32(v>>4)<<24
}

// UDPSize returns the UDP buffer size.
func (rr *OPT) UDPSize() uint16 {
	return rr.Hdr.Class
}

// SetUDPSize sets the UDP buffer size.
func (rr *OPT) SetUDPSize(size uint16) {
	rr.Hdr.Class = size
}
```

`OPT` 复用 `RR_Header` 的 `Ttl` 与 `Class` 存放 EDNS 元数据：`Version()` 取 TTL 的 16..23 位，`SetVersion` 清该字节后写入；`ExtendedRcode()` 取 TTL 高 8 位并左移 4 位，与低 4 位 Rcode 拼接为 12 位扩展响应码，`SetExtendedRcode(v)` 取 `v>>4` 写入高 8 位并在非扩展码时自动清零；`UDPSize()`/`SetUDPSize()` 直接读写 `Hdr.Class`。这些位操作与 `Msg.packBufferWithCompressionMap`、`Msg.unpack` 的扩展 Rcode 处理相对应。

### 20. OPT 的 Do/SetDo 与 Co/SetCo

原文件 `edns.go` L193-230：
```go
func (rr *OPT) Do() bool {
	return rr.Hdr.Ttl&_DO == _DO
}

// SetDo sets the DO (DNSSEC OK) bit.
// If we pass an argument, set the DO bit to that value.
// It is possible to pass 2 or more arguments, but they will be ignored.
func (rr *OPT) SetDo(do ...bool) {
	if len(do) == 1 {
		if do[0] {
			rr.Hdr.Ttl |= _DO
		} else {
			rr.Hdr.Ttl &^= _DO
		}
	} else {
		rr.Hdr.Ttl |= _DO
	}
}

// Co returns the value of the CO (Compact Answers OK) bit.
func (rr *OPT) Co() bool {
	return rr.Hdr.Ttl&_CO == _CO
}

// SetCo sets the CO (Compact Answers OK) bit.
// If we pass an argument, set the CO bit to that value.
// It is possible to pass 2 or more arguments, but they will be ignored.
func (rr *OPT) SetCo(co ...bool) {
	if len(co) == 1 {
		if co[0] {
			rr.Hdr.Ttl |= _CO
		} else {
			rr.Hdr.Ttl &^= _CO
		}
	} else {
		rr.Hdr.Ttl |= _CO
	}
}
```

`Do()`/`Co()` 分别检查 `Hdr.Ttl` 的 `_DO` 与 `_CO` 位；`SetDo(do ...bool)` 与 `SetCo(co ...bool)` 在传入恰好一个布尔值时按值置位或清位，不传参数或传入多个参数时一律置位，多余参数被忽略。变参设计允许 `opt.SetDo()` 简写为开启，也允许 `opt.SetDo(false)` 清除；`Z()`/`SetZ()` 另行维护 TTL 低 14 位。

### 21. EDNS0_SUBNET.pack：地址族、掩码与截断字节

原文件 `edns.go` L319-368：
```go
func (e *EDNS0_SUBNET) pack() ([]byte, error) {
	switch e.Family {
	case 0:
		// "dig" sets AddressFamily to 0 if SourceNetmask is also 0
		// We might don't need to complain either
		if e.SourceNetmask != 0 {
			return nil, errors.New("bad address family")
		}
		b := make([]byte, 4)
		b[3] = e.SourceScope
		return b, nil
	case 1:
		if e.SourceNetmask > net.IPv4len*8 {
			return nil, errors.New("bad netmask")
		}
		ip4 := e.Address.To4()
		if len(ip4) != net.IPv4len {
			return nil, errors.New("bad address")
		}
		needLength := (e.SourceNetmask + 8 - 1) / 8 // division rounding up
		b := make([]byte, 4+needLength)
		binary.BigEndian.PutUint16(b[0:], e.Family)
		b[2] = e.SourceNetmask
		b[3] = e.SourceScope
		if needLength > 0 {
			ip := ip4.Mask(net.CIDRMask(int(e.SourceNetmask), net.IPv4len*8))
			copy(b[4:], ip[:needLength])
		}
		return b, nil
	case 2:
		if e.SourceNetmask > net.IPv6len*8 {
			return nil, errors.New("bad netmask")
		}
		if len(e.Address) != net.IPv6len {
			return nil, errors.New("bad address")
		}
		needLength := (e.SourceNetmask + 8 - 1) / 8 // division rounding up
		b := make([]byte, 4+needLength)
		binary.BigEndian.PutUint16(b[0:], e.Family)
		b[2] = e.SourceNetmask
		b[3] = e.SourceScope
		if needLength > 0 {
			ip := e.Address.Mask(net.CIDRMask(int(e.SourceNetmask), net.IPv6len*8))
			copy(b[4:], ip[:needLength])
		}
		return b, nil
	default:
		return nil, errors.New("bad address family")
	}
}
```

`EDNS0_SUBNET.pack` 按 `Family` 分支：`0` 仅允许 `SourceNetmask==0`，返回 4 字节且第 4 字节写 `SourceScope`；`1` 检查 IPv4 掩码不超过 32 且 `Address.To4()` 有效，计算向上取整的 `needLength`，写入 family、netmask、scope 与按掩码截断后的高位地址字节；`2` 对 IPv6 检查掩码不超过 128 且地址长度为 16，同样截断负载。其他地址族、越界掩码或错误地址均返回明确错误。

### 22. EDNS0_SUBNET.unpack：最小长度与掩码校验

原文件 `edns.go` L370-403：
```go
func (e *EDNS0_SUBNET) unpack(b []byte) error {
	if len(b) < 4 {
		return ErrBuf
	}
	e.Family = binary.BigEndian.Uint16(b)
	e.SourceNetmask = b[2]
	e.SourceScope = b[3]
	switch e.Family {
	case 0:
		// "dig" sets AddressFamily to 0 if SourceNetmask is also 0
		// It's okay to accept such a packet
		if e.SourceNetmask != 0 {
			return errors.New("bad address family")
		}
		e.Address = net.IPv4(0, 0, 0, 0)
	case 1:
		if e.SourceNetmask > net.IPv4len*8 || e.SourceScope > net.IPv4len*8 {
			return errors.New("bad netmask")
		}
		addr := make(net.IP, net.IPv4len)
		copy(addr, b[4:])
		e.Address = addr.To16()
	case 2:
		if e.SourceNetmask > net.IPv6len*8 || e.SourceScope > net.IPv6len*8 {
			return errors.New("bad netmask")
		}
		addr := make(net.IP, net.IPv6len)
		copy(addr, b[4:])
		e.Address = addr
	default:
		return errors.New("bad address family")
	}
	return nil
}
```

`EDNS0_SUBNET.unpack` 首先要求选项数据至少 4 字节，否则返回 `ErrBuf`；读取 `Family`、`SourceNetmask`、`SourceScope` 后按族分派：`0` 要求掩码为 0 并设地址为 `0.0.0.0`；`1` 要求 netmask 与 scope 都不超过 32 并复制剩余字节到 4 字节地址再 `To16()`；`2` 要求两者不超过 128 并复制到 16 字节地址；未知族返回 `bad address family`。值得注意的是 IPv4 分支用 `make(net.IP, 4)` 后复制 `b[4:]`，缺少的字节保持 0，这使短于 4 字节的地址负载也被接受。

### 23. EDNS0_COOKIE 结构与方法

原文件 `edns.go` L445-462：
```go
type EDNS0_COOKIE struct {
	Code   uint16 // always EDNS0COOKIE
	Cookie string // hex encoded cookie data
}

func (e *EDNS0_COOKIE) pack() ([]byte, error) {
	h, err := hex.DecodeString(e.Cookie)
	if err != nil {
		return nil, err
	}
	return h, nil
}

// Option implements the EDNS0 interface.
func (e *EDNS0_COOKIE) Option() uint16        { return EDNS0COOKIE }
func (e *EDNS0_COOKIE) unpack(b []byte) error { e.Cookie = hex.EncodeToString(b); return nil }
func (e *EDNS0_COOKIE) String() string        { return e.Cookie }
func (e *EDNS0_COOKIE) copy() EDNS0           { return &EDNS0_COOKIE{e.Code, e.Cookie} }
```

`EDNS0_COOKIE` 只有 `Code` 与 `Cookie string` 两个字段；`pack()` 用 `hex.DecodeString` 解码十六进制 Cookie，非法十六进制直接返回错误；`unpack(b)` 把任意长度字节编码为十六进制字符串，未强制 8..40 字节长度约束；`Option()` 固定返回 `EDNS0COOKIE`；`copy()` 复制值。注释说明 Cookie 由 8 字节 client cookie 与可选的 8..32 字节 server cookie 组成，但实现本身不做长度校验，语义检查留给上层。

### 24. EDNS0_EDE 的 pack/unpack

原文件 `edns.go` L870-884：
```go
func (e *EDNS0_EDE) pack() ([]byte, error) {
	b := make([]byte, 2+len(e.ExtraText))
	binary.BigEndian.PutUint16(b[0:], e.InfoCode)
	copy(b[2:], e.ExtraText)
	return b, nil
}

func (e *EDNS0_EDE) unpack(b []byte) error {
	if len(b) < 2 {
		return ErrBuf
	}
	e.InfoCode = binary.BigEndian.Uint16(b[0:])
	e.ExtraText = string(b[2:])
	return nil
}
```

`EDNS0_EDE` 保存 `InfoCode` 与 `ExtraText`：`pack()` 分配 `2+len(ExtraText)` 字节，前两字节写 `InfoCode` 大端值，其余复制文本字节；`unpack(b)` 要求至少 2 字节否则返回 `ErrBuf`，读取 `InfoCode` 后把剩余字节整体作为 `ExtraText`。`String()` 会在 `ExtendedErrorCodeToString` 命中时附加可读名称。该选项没有额外转义或字符集检查，文本按原字节保存。

### 25. EDNS0_ZONEVERSION 的 pack/unpack

原文件 `edns.go` L928-970：
```go
type EDNS0_ZONEVERSION struct {
	// always EDNS0ZONEVERSION (19)
	Code uint16
	// An unsigned 1-octet Label Count indicating
	// the number of labels for the name of the zone that VERSION value refers to.
	LabelCount uint8
	// An unsigned 1-octet type number distinguishing the format and meaning of version.
	// 0 SOA-SERIAL, 1-245 Unassigned, 246-255 Reserved for private use, see RFC 9660.
	Type uint8
	// An opaque octet string conveying the zone version data (VERSION).
	Version string
}

func (e *EDNS0_ZONEVERSION) Option() uint16 { return EDNS0ZONEVERSION }
func (e *EDNS0_ZONEVERSION) String() string { return e.Version }
func (e *EDNS0_ZONEVERSION) copy() EDNS0 {
	return &EDNS0_ZONEVERSION{e.Code, e.LabelCount, e.Type, e.Version}
}
func (e *EDNS0_ZONEVERSION) pack() ([]byte, error) {
	b := []byte{
		// first octet label count
		e.LabelCount,
		// second octet is type
		e.Type,
	}
	if len(e.Version) > 0 {
		b = append(b, []byte(e.Version)...)
	}
	return b, nil
}
func (e *EDNS0_ZONEVERSION) unpack(b []byte) error {
	if len(b) < 2 {
		return ErrBuf
	}
	e.LabelCount = b[0]
	e.Type = b[1]
	if len(b) > 2 {
		e.Version = string(b[2:])
	} else {
		e.Version = ""
	}
	return nil
}
```

`EDNS0_ZONEVERSION` 含 `Code`、`LabelCount`、`Type` 与不透明的 `Version string`。`pack()` 固定写 2 字节（标签计数与类型），`Version` 非空时追加原始字节；`unpack(b)` 要求至少 2 字节，否则 `ErrBuf`，读取前两字节后把第 3 字节起作为字符串保存，正好 2 字节时置空串。注释说明 RFC 9660 中 `Type=0` 为 SOA-SERIAL、1..245 未分配、246..255 保留给私有使用，但实现不解释 `Version` 内容。

## 四、区域文件解析与 TXT 词法切分

### 26. ZoneParser.SetIncludeAllowed 与 SetIncludeFS 的安全说明

原文件 `scan.go` L223-252：
```go
// SetIncludeAllowed controls whether $INCLUDE directives are
// allowed. $INCLUDE directives are not supported by default.
//
// The $INCLUDE directive will open and read from a user controlled
// file on the system. Even if the file is not a valid zonefile, the
// contents of the file may be revealed in error messages, such as:
//
//	/etc/passwd: dns: not a TTL: "root:x:0:0:root:/root:/bin/bash" at line: 1:31
//	/etc/shadow: dns: not a TTL: "root:$6$<redacted>::0:99999:7:::" at line: 1:125
func (zp *ZoneParser) SetIncludeAllowed(v bool) {
	zp.includeAllowed = v
}

// SetIncludeFS provides an [fs.FS] to use when looking for the target of
// $INCLUDE directives.  ($INCLUDE must still be enabled separately by calling
// [ZoneParser.SetIncludeAllowed].)  If fsys is nil, [os.Open] will be used.
//
// When fsys is an on-disk FS, the ability of $INCLUDE to reach files from
// outside its root directory depends upon the FS implementation.  For
// instance, [os.DirFS] will refuse to open paths like "../../etc/passwd",
// however it will still follow links which may point anywhere on the system.
//
// FS paths are slash-separated on all systems, even Windows.  $INCLUDE paths
// containing other characters such as backslash and colon may be accepted as
// valid, but those characters will never be interpreted by an FS
// implementation as path element separators.  See [fs.ValidPath] for more
// details.
func (zp *ZoneParser) SetIncludeFS(fsys fs.FS) {
	zp.fsys = fsys
}
```

`SetIncludeAllowed` 的文档注释明确指出 `$INCLUDE` 默认不支持，一旦允许会打开并读取用户控制的系统文件，即使文件不是合法区域文件，其内容也可能通过错误消息泄露，注释给出 `/etc/passwd` 与 `/etc/shadow` 被当作 TTL 解析失败的示例。`SetIncludeFS` 允许传入 `fs.FS` 限制查找根，但注释提醒 `os.DirFS` 会拒绝 `../../etc/passwd` 这类路径却仍会跟随指向系统任意位置的符号链接；FS 路径始终用 `/` 分隔，反斜杠和冒号不会被当作路径分隔符。

### 27. $INCLUDE 指令处理：开关、深度、路径拼接与子解析器

原文件 `scan.go` L400-476：
```go
		case zExpectDirIncludeBl:
			if l.value != zBlank {
				return zp.setParseError("no blank after $INCLUDE-directive", l)
			}

			st = zExpectDirInclude
		case zExpectDirInclude:
			if l.value != zString {
				return zp.setParseError("expecting $INCLUDE value, not this...", l)
			}

			neworigin := zp.origin // There may be optionally a new origin set after the filename, if not use current one
			switch l, _ := zp.c.Next(); l.value {
			case zBlank:
				l, _ := zp.c.Next()
				if l.value == zString {
					name, ok := toAbsoluteName(l.token, zp.origin)
					if !ok {
						return zp.setParseError("bad origin name", l)
					}

					neworigin = name
				}
			case zNewline, zEOF:
				// Ok
			default:
				return zp.setParseError("garbage after $INCLUDE", l)
			}

			if !zp.includeAllowed {
				return zp.setParseError("$INCLUDE directive not allowed", l)
			}
			if zp.includeDepth >= maxIncludeDepth {
				return zp.setParseError("too deeply nested $INCLUDE", l)
			}

			// Start with the new file
			includePath := l.token
			var r1 io.Reader
			var e1 error
			if zp.fsys != nil {
				// fs.FS always uses / as separator, even on Windows, so use
				// path instead of filepath here:
				if !path.IsAbs(includePath) {
					includePath = path.Join(path.Dir(zp.file), includePath)
				}

				// os.DirFS, and probably others, expect all paths to be
				// relative, so clean the path and remove leading / if
				// present:
				includePath = strings.TrimLeft(path.Clean(includePath), "/")

				r1, e1 = zp.fsys.Open(includePath)
			} else {
				if !filepath.IsAbs(includePath) {
					includePath = filepath.Join(filepath.Dir(zp.file), includePath)
				}
				r1, e1 = os.Open(includePath)
			}
			if e1 != nil {
				var as string
				if includePath != l.token {
					as = fmt.Sprintf(" as `%s'", includePath)
				}
				zp.parseErr = &ParseError{
					file:       zp.file,
					wrappedErr: fmt.Errorf("failed to open `%s'%s: %w", l.token, as, e1),
					lex:        l,
				}
				return nil, false
			}

			zp.sub = NewZoneParser(r1, neworigin, includePath)
			zp.sub.defttl, zp.sub.includeDepth, zp.sub.r = zp.defttl, zp.includeDepth+1, r1
			zp.sub.SetIncludeAllowed(true)
			zp.sub.SetIncludeFS(zp.fsys)
			return zp.subNext()
```

解析到 `$INCLUDE` 后先检查空白与字符串参数，可选再读取一个 origin；随后依次检查 `includeAllowed`（否则报 `$INCLUDE directive not allowed`）与嵌套深度 `includeDepth >= maxIncludeDepth`（上限为 7，否则报 `too deeply nested $INCLUDE`）。路径处理分两路：设置 `fsys` 时用 `path.IsAbs`/`path.Join`/`path.Clean` 并 `TrimLeft` 去掉前导 `/` 再调用 `fsys.Open`；否则用 `filepath.IsAbs`/`filepath.Join` 与 `os.Open`。打开失败会构造含原路径与解析后路径的 `failed to open` 错误；成功后创建子 `ZoneParser`，继承默认 TTL、深度加 1、共享 `fsys` 并强制开启 `SetIncludeAllowed(true)`，通过 `subNext()` 继续读取。

### 28. endingToTxtSlice：TXT 多段切分与转义偏移

原文件 `scan_rr.go` L36-94：
```go
func endingToTxtSlice(c *zlexer, errstr string) ([]string, *ParseError) {
	// Get the remaining data until we see a zNewline
	l, _ := c.Next()
	if l.err {
		return nil, &ParseError{err: errstr, lex: l}
	}

	// Build the slice
	s := make([]string, 0)
	quote := false
	empty := false
	for l.value != zNewline && l.value != zEOF {
		if l.err {
			return nil, &ParseError{err: errstr, lex: l}
		}
		switch l.value {
		case zString:
			empty = false
			// split up tokens that are larger than 255 into 255-chunks
			sx := []string{}
			p := 0
			for {
				i, ok := escapedStringOffset(l.token[p:], 255)
				if !ok {
					return nil, &ParseError{err: errstr, lex: l}
				}
				if i != -1 && p+i != len(l.token) {
					sx = append(sx, l.token[p:p+i])
				} else {
					sx = append(sx, l.token[p:])
					break

				}
				p += i
			}
			s = append(s, sx...)
		case zBlank:
			if quote {
				// zBlank can only be seen in between txt parts.
				return nil, &ParseError{err: errstr, lex: l}
			}
		case zQuote:
			if empty && quote {
				s = append(s, "")
			}
			quote = !quote
			empty = true
		default:
			return nil, &ParseError{err: errstr, lex: l}
		}
		l, _ = c.Next()
	}

	if quote {
		return nil, &ParseError{err: errstr, lex: l}
	}

	return s, nil
}
```

`endingToTxtSlice` 收集一行内直到换行或 EOF 的 TXT 片段：遇到 `zString` 时用一个循环调用 `escapedStringOffset(l.token[p:], 255)` 定位不破坏转义的 255 字节切分点，逐块追加直到末尾；`zBlank` 出现在引号内时报错，引号外忽略；`zQuote` 维护引号开关并在空引号时追加空串；其他词法单元类型报错。循环结束后若引号仍未闭合返回错误。该函数把文本层长字符串切分为每段不超过 255 字节的切片，直接喂给 `packTxtString` 的单段限制。

## 静态观察与未执行声明

本篇 28 处节选展示了资源记录从结构体标签到 wire 编解码的静态链路：`cdomain-name` 与 `domain-name` 决定域名能否压缩，`size-hex`/`size-base32` 决定带长度前缀字段的解包边界，`txt`/`nsec`/`pairs` 等切片标签分派到专用解析器；EDNS0 选项由 `OPT` 的 `Class`/`Ttl` 位域承载，各选项的 `unpack` 对长度和字段约束宽严不一；区域文件解析中 `$INCLUDE` 默认关闭、深度上限 7，开启后会读取用户可控路径并可能通过解析错误暴露文件片段。以上结论均来自固定提交源码的静态阅读，未安装、未编译、未执行、未实测 Go 工具链、miekg/dns 或任何区域解析测试。
