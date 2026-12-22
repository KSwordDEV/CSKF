# 拆解注释 02：metadata、消息限额、超时与状态错误

本篇围绕 grpc-go `v1.86.0` 的 metadata、消息帧与大小限制、超时编码以及状态/错误码处理，从 11 个文件节选 28 处原文并逐段说明。所有行号均对应固定提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`（标签 `v1.86.0`）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 grpc-go、Go 工具链、protoc、测试、服务或任何载荷，结论未执行、未实测。

### 1. metadata 日志脱敏白名单与 String 输出

原文件 `metadata/metadata.go` L104-162：
```go
var loggableMetadataKeys = map[string]bool{
	"content-type":               true,
	"te":                         true,
	"user-agent":                 true,
	"grpc-encoding":              true,
	"grpc-accept-encoding":       true,
	"grpc-timeout":               true,
	"grpc-status":                true,
	"grpc-message-type":          true,
	"grpc-previous-rpc-attempts": true,
	"grpc-retry-pushback-ms":     true,
}

// String implements fmt.Stringer to allow metadata to be printed when stored in
// a context.
//
// To avoid accidentally leaking credentials or other sensitive data (for
// example via log(md), or by logging a value that happens to contain metadata),
// String reports only keys on an allowlist of standardized, non-sensitive
// protocol headers (see loggableMetadataKeys). Every other key is omitted
// entirely, along with its values, because a key name may itself be sensitive;
// only the number of omitted keys is reported, as "<N redacted>". This is a
// best-effort guard against accidents, not a security boundary: a caller that
// genuinely wants the full contents can still print map[string][]string(md)
// directly.
//
// Note that this only affects verbs that use the Stringer, such as %v and %s.
// The %#v verb prints the underlying map with all values and is not redacted.
// Users should not rely on the output of this method to be stable
// # Experimental
//
// Notice: This API is EXPERIMENTAL and may be changed or removed in a later
// release.
func (md MD) String() string {
	keys := make([]string, 0, len(md))
	for k := range md {
		if loggableMetadataKeys[strings.ToLower(k)] {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)

	var sb strings.Builder
	sb.WriteString("map[")
	for i, k := range keys {
		if i > 0 {
			sb.WriteByte(' ')
		}
		fmt.Fprintf(&sb, "%s:%v", k, md[k])
	}
	if redacted := len(md) - len(keys); redacted > 0 {
		if len(keys) > 0 {
			sb.WriteByte(' ')
		}
		fmt.Fprintf(&sb, "<%d redacted>", redacted)
	}
	sb.WriteByte(']')
	return sb.String()
}
```

`loggableMetadataKeys` 只列出 `content-type`、`te`、`user-agent`、`grpc-encoding`、`grpc-accept-encoding`、`grpc-timeout`、`grpc-status`、`grpc-message-type`、`grpc-previous-rpc-attempts`、`grpc-retry-pushback-ms` 十个协议头。`String` 对键做小写匹配后排序输出已知键值，其余键连同键名全部省略，只在末尾输出 `<N redacted>`。注释明确这是防误用的“尽力而为”保护而非安全边界：直接打印 `map[string][]string(md)` 或用 `%#v` 仍会暴露全部内容；键名本身也可能敏感，因此不输出被隐藏键的名字。

### 2. 入站/出站 context 的 metadata 挂载与追加

原文件 `metadata/metadata.go` L233-263：
```go
// NewIncomingContext creates a new context with incoming md attached. md must
// not be modified after calling this function.
func NewIncomingContext(ctx context.Context, md MD) context.Context {
	return context.WithValue(ctx, mdIncomingKey{}, md)
}

// NewOutgoingContext creates a new context with outgoing md attached. If used
// in conjunction with AppendToOutgoingContext, NewOutgoingContext will
// overwrite any previously-appended metadata. md must not be modified after
// calling this function.
func NewOutgoingContext(ctx context.Context, md MD) context.Context {
	return context.WithValue(ctx, mdOutgoingKey{}, rawMD{md: md})
}

// AppendToOutgoingContext returns a new context with the provided kv merged
// with any existing metadata in the context. Please refer to the documentation
// of Pairs for a description of kv.
func AppendToOutgoingContext(ctx context.Context, kv ...string) context.Context {
	if len(kv)%2 == 1 {
		panic(fmt.Sprintf("metadata: AppendToOutgoingContext got an odd number of input pairs for metadata: %d", len(kv)))
	}
	md, _ := ctx.Value(mdOutgoingKey{}).(rawMD)
	added := make([][]string, len(md.added)+1)
	copy(added, md.added)
	kvCopy := make([]string, 0, len(kv))
	for i := 0; i < len(kv); i += 2 {
		kvCopy = append(kvCopy, strings.ToLower(kv[i]), kv[i+1])
	}
	added[len(added)-1] = kvCopy
	return context.WithValue(ctx, mdOutgoingKey{}, rawMD{md: md.md, added: added})
}
```

`NewIncomingContext` 与 `NewOutgoingContext` 直接把传入的 MD 存入 context，注释要求调用后不得再修改该 MD，否则会与读取方产生数据竞争。`NewOutgoingContext` 用 `rawMD{md: md}` 覆盖既有出站 metadata 与先前追加项。`AppendToOutgoingContext` 要求参数个数为偶数，否则直接 panic；它复制已有 `added` 切片、将新键转小写后作为一组新 kv 追加到 `added` 末尾，同时保留原 `md` 引用。这种 raw 表示让发送路径可以区分原 map 与追加 kv，也解释了重复调用时的合并顺序。

### 3. FromIncomingContext 的复制与小写归一

原文件 `metadata/metadata.go` L265-282：
```go
// FromIncomingContext returns the incoming metadata in ctx if it exists.
//
// All keys in the returned MD are lowercase.
func FromIncomingContext(ctx context.Context) (MD, bool) {
	md, ok := ctx.Value(mdIncomingKey{}).(MD)
	if !ok {
		return nil, false
	}
	out := make(MD, len(md))
	for k, v := range md {
		// We need to manually convert all keys to lower case, because MD is a
		// map, and there's no guarantee that the MD attached to the context is
		// created using our helper functions.
		key := strings.ToLower(k)
		out[key] = copyOf(v)
	}
	return out, true
}
```

`FromIncomingContext` 从 context 取出 MD，未找到返回 nil 与 false；找到后新建 map，把每个键用 `strings.ToLower` 转小写，并用 `copyOf` 复制值切片。即使调用方此前通过 map 字面量挂入了大小写混杂的键，返回值也保证键全小写且与原 map 不共享底层切片，避免调用方修改返回值影响其他读者。该函数是服务端 handler 读取客户端 metadata 的常规入口。

### 4. FromOutgoingContext 的合并与大小写处理

原文件 `metadata/metadata.go` L328-361：
```go
// FromOutgoingContext returns the outgoing metadata in ctx if it exists.
//
// All keys in the returned MD are lowercase.
func FromOutgoingContext(ctx context.Context) (MD, bool) {
	raw, ok := ctx.Value(mdOutgoingKey{}).(rawMD)
	if !ok {
		return nil, false
	}

	mdSize := len(raw.md)
	for i := range raw.added {
		mdSize += len(raw.added[i]) / 2
	}

	out := make(MD, mdSize)
	for k, v := range raw.md {
		// We need to manually convert all keys to lower case, because MD is a
		// map, and there's no guarantee that the MD attached to the context is
		// created using our helper functions.
		key := strings.ToLower(k)
		out[key] = copyOf(v)
	}
	for _, added := range raw.added {
		if len(added)%2 == 1 {
			panic(fmt.Sprintf("metadata: FromOutgoingContext got an odd number of input pairs for metadata: %d", len(added)))
		}

		for i := 0; i < len(added); i += 2 {
			key := strings.ToLower(added[i])
			out[key] = append(out[key], added[i+1])
		}
	}
	return out, ok
}
```

`FromOutgoingContext` 取出 `rawMD` 后，先统计原 `md` 与所有 `added` 组的条目数，再创建容量匹配的新 map；原 map 的键转小写并复制值切片，追加项逐对处理并继续转小写后追加到同键列表末尾。若某个 `added` 组长度为奇数会 panic，这是对内部不变式的兜底检查。与 `ValueFromOutgoingContext` 相比，本函数会复制整份 outgoing metadata，适合需要完整遍历的场景。

### 5. metadata 键值合法性校验规则

原文件 `internal/metadata/metadata.go` L89-144：
```go
// hasNotPrintable return true if msg contains any characters which are not in %x20-%x7E
func hasNotPrintable(msg string) bool {
	// for i that saving a conversion if not using for range
	for i := 0; i < len(msg); i++ {
		if msg[i] < 0x20 || msg[i] > 0x7E {
			return true
		}
	}
	return false
}

// ValidateKey validates a key with the following rules (pseudo-headers are
// skipped):
// - the key must contain one or more characters.
// - the characters in the key must be in [0-9 a-z _ - .].
func ValidateKey(key string) error {
	// key should not be empty
	if key == "" {
		return fmt.Errorf("there is an empty key in the header")
	}
	// pseudo-header will be ignored
	if key[0] == ':' {
		return nil
	}
	// check key, for i that saving a conversion if not using for range
	for i := 0; i < len(key); i++ {
		r := key[i]
		if !(r >= 'a' && r <= 'z') && !(r >= '0' && r <= '9') && r != '.' && r != '-' && r != '_' {
			return fmt.Errorf("header key %q contains illegal characters not in [0-9a-z-_.]", key)
		}
	}
	return nil
}

// ValidatePair validates a key-value pair with the following rules
// (pseudo-header are skipped):
//   - the key must contain one or more characters.
//   - the characters in the key must be in [0-9 a-z _ - .].
//   - if the key ends with a "-bin" suffix, no validation of the corresponding
//     value is performed.
//   - the characters in every value must be printable (in [%x20-%x7E]).
func ValidatePair(key string, vals ...string) error {
	if err := ValidateKey(key); err != nil {
		return err
	}
	if strings.HasSuffix(key, "-bin") {
		return nil
	}
	// check value
	for _, val := range vals {
		if hasNotPrintable(val) {
			return fmt.Errorf("header key %q contains value with non-printable ASCII characters", key)
		}
	}
	return nil
}
```

`hasNotPrintable` 逐字节检查是否落在 `0x20` 到 `0x7E` 之外。`ValidateKey` 拒绝空键，对以 `:` 开头的伪头直接放行；其余键只允许小写字母、数字、点、连字符和下划线，即 `[0-9a-z-_.]`，大写字母也会被拒绝。`ValidatePair` 先调用键校验，若键以 `-bin` 结尾则跳过全部值校验（二进制值可含任意字节），否则逐个值检查可打印 ASCII，不允许控制字符或非 ASCII 字节。`Validate` 对整份 MD 逐个键值调用 `ValidatePair`，任何一项失败即返回错误。

### 6. 方法名解析要求前导斜杠与末段方法

原文件 `internal/grpcutil/method.go` L28-39：
```go
func ParseMethod(methodName string) (service, method string, _ error) {
	if !strings.HasPrefix(methodName, "/") {
		return "", "", errors.New("invalid method name: should start with /")
	}
	methodName = methodName[1:]

	pos := strings.LastIndex(methodName, "/")
	if pos < 0 {
		return "", "", errors.New("invalid method name: suffix /method is missing")
	}
	return methodName[:pos], methodName[pos+1:], nil
}
```

`ParseMethod` 要求方法名以 `/` 开头，否则返回 `invalid method name: should start with /`；随后去掉首个斜杠，用 `LastIndex` 查找最后一个 `/`，找不到返回 `suffix /method is missing`。返回的服务名为最后一个斜杠之前的部分，方法名为之后部分；因此 `/a/b/c` 会被拆成服务 `a/b` 与方法 `c`。函数只做这两个必要条件检查，并不验证空服务、空方法或字符集是否合法。

### 7. gRPC content-type 子类型解析

原文件 `internal/grpcutil/method.go` L46-78：
```go
const baseContentType = "application/grpc"

// ContentSubtype returns the content-subtype for the given content-type.  The
// given content-type must be a valid content-type that starts with
// "application/grpc". A content-subtype will follow "application/grpc" after a
// "+" or ";". See
// https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md#requests for
// more details.
//
// If contentType is not a valid content-type for gRPC, the boolean
// will be false, otherwise true. If content-type == "application/grpc",
// "application/grpc+", or "application/grpc;", the boolean will be true,
// but no content-subtype will be returned.
//
// contentType is assumed to be lowercase already.
func ContentSubtype(contentType string) (string, bool) {
	if contentType == baseContentType {
		return "", true
	}
	if !strings.HasPrefix(contentType, baseContentType) {
		return "", false
	}
	// guaranteed since != baseContentType and has baseContentType prefix
	switch contentType[len(baseContentType)] {
	case '+', ';':
		// this will return true for "application/grpc+" or "application/grpc;"
		// which the previous validContentType function tested to be valid, so we
		// just say that no content-subtype is specified in this case
		return contentType[len(baseContentType)+1:], true
	default:
		return "", false
	}
}
```

基础类型常量为 `application/grpc`。`ContentSubtype` 假设输入已小写：完全等于基础类型返回空子类型与 true；若只是前缀匹配但基础类型后的首个字符不是 `+` 或 `;`，返回空串与 false；`+` 或 `;` 之后的所有字符作为子类型返回且视为合法，因此 `application/grpc+` 与 `application/grpc;` 也返回 true 但子类型为空。`ContentType` 在子类型为空时返回基础类型，否则用 `+` 拼接。服务端和客户端都通过该函数判定对端是否在说 gRPC。

### 8. grpc-timeout 编码与单位降级

原文件 `internal/grpcutil/encode_duration.go` L26-62：
```go
const maxTimeoutValue int64 = 100000000 - 1

// div does integer division and round-up the result. Note that this is
// equivalent to (d+r-1)/r but has less chance to overflow.
func div(d, r time.Duration) int64 {
	if d%r > 0 {
		return int64(d/r + 1)
	}
	return int64(d / r)
}

// EncodeDuration encodes the duration to the format grpc-timeout header
// accepts.
//
// https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md#requests
func EncodeDuration(t time.Duration) string {
	if t <= 0 {
		return "0n"
	}
	if d := div(t, time.Nanosecond); d <= maxTimeoutValue {
		return strconv.FormatInt(d, 10) + "n"
	}
	if d := div(t, time.Microsecond); d <= maxTimeoutValue {
		return strconv.FormatInt(d, 10) + "u"
	}
	if d := div(t, time.Millisecond); d <= maxTimeoutValue {
		return strconv.FormatInt(d, 10) + "m"
	}
	if d := div(t, time.Second); d <= maxTimeoutValue {
		return strconv.FormatInt(d, 10) + "S"
	}
	if d := div(t, time.Minute); d <= maxTimeoutValue {
		return strconv.FormatInt(d, 10) + "M"
	}
	// Note that maxTimeoutValue * time.Hour > MaxInt64.
	return strconv.FormatInt(div(t, time.Hour), 10) + "H"
}
```

`maxTimeoutValue` 为 `100000000 - 1`，即协议允许的 8 位十进制数上限。`div` 做向上取整除法避免减法溢出。`EncodeDuration` 对非正时长返回 `0n`；否则依次尝试纳秒、微秒、毫秒、秒、分钟，只要取整后的数值不超过上限就采用该单位；都不满足时使用小时并返回 `div(t, hour)H`。注释说明 `maxTimeoutValue * time.Hour` 本身会超过 `MaxInt64`，而 `time.Duration` 最大只到 `MaxInt64` 纳秒，因此小时分支在 Go 的时长范围内不会产生超过 8 位的数值。

### 9. 内置 gzip 解压的 maxMessageSize+1 限制

原文件 `rpc_util.go` L134-166：
```go
// doWithMaxSize behaves like Do but caps the size of the decompressed
// payload at maxMessageSize+1 bytes. The Decompressor interface does not
// allow extra parameters, so callers inside the package type-assert to
// *gzipDecompressor to invoke this method directly. The +1 byte makes it
// possible for the caller to detect that the limit was exceeded and
// return ResourceExhausted instead of materializing an unbounded payload.
func (d *gzipDecompressor) doWithMaxSize(r io.Reader, maxMessageSize int64) ([]byte, error) {
	var z *gzip.Reader
	switch maybeZ := d.pool.Get().(type) {
	case nil:
		newZ, err := gzip.NewReader(r)
		if err != nil {
			return nil, err
		}
		z = newZ
	case *gzip.Reader:
		z = maybeZ
		if err := z.Reset(r); err != nil {
			d.pool.Put(z)
			return nil, err
		}
	}

	defer func() {
		z.Close()
		d.pool.Put(z)
	}()
	var src io.Reader = z
	if maxMessageSize < math.MaxInt64 {
		src = io.LimitReader(z, maxMessageSize+1)
	}
	return io.ReadAll(src)
}
```

旧式 `gzipDecompressor` 的 `Do` 以 `math.MaxInt64` 调用 `doWithMaxSize`，等价于不设解压上限；包内调用方会类型断言到具体类型并传入 `maxReceiveMessageSize`。`doWithMaxSize` 复用池中的 `gzip.Reader`，重置失败时归还；当上限小于 `MaxInt64` 时用 `io.LimitReader(z, maxMessageSize+1)` 读取，多读 1 字节使调用方能够区分“刚好等于上限”与“超过上限”，从而返回 `ResourceExhausted` 而不是让高度压缩的载荷在内存中膨胀。结束后关闭 reader 并放回池。

### 10. callInfo 字段与默认调用策略

原文件 `rpc_util.go` L173-206：
```go
type callInfo struct {
	compressorName              string
	failFast                    bool
	maxReceiveMessageSize       *int
	maxSendMessageSize          *int
	creds                       credentials.PerRPCCredentials
	contentSubtype              string
	codec                       baseCodec
	maxRetryRPCBufferSize       int
	authority                   string
	acceptedResponseCompressors []string
}

func acceptedCompressorAllows(allowed []string, name string) bool {
	if allowed == nil {
		return true
	}
	if name == "" || name == encoding.Identity {
		return true
	}
	for _, a := range allowed {
		if a == name {
			return true
		}
	}
	return false
}

func defaultCallInfo() *callInfo {
	return &callInfo{
		failFast:              true,
		maxRetryRPCBufferSize: 256 * 1024, // 256KB
	}
}
```

`callInfo` 汇总压缩器名、`failFast`、收/发最大消息大小指针、每 RPC 凭证、内容子类型、编解码器、重试缓冲上限、authority 与可接受响应压缩器。`acceptedCompressorAllows` 在允许列表为 nil 时放行所有算法，空名或 `identity` 总是放行，其余需精确匹配。`defaultCallInfo` 默认 `failFast=true`、`maxRetryRPCBufferSize=256*1024`；两个消息大小字段保持 nil，留给上层按 service config 与客户端默认值计算。`newAcceptedCompressionConfig` 会跳过空名与 `identity`，去重并拒绝未注册的压缩器，返回 `InvalidArgument`。

### 11. CallAuthority 与 MaxCallSendMsgSize 选项

原文件 `rpc_util.go` L426-478：
```go
// CallAuthority returns a CallOption that sets the HTTP/2 :authority header of
// an RPC to the specified value. When using CallAuthority, the credentials in
// use must implement the AuthorityValidator interface.
//
// # Experimental
//
// Notice: This API is EXPERIMENTAL and may be changed or removed in a later
// release.
func CallAuthority(authority string) CallOption {
	return AuthorityOverrideCallOption{Authority: authority}
}

// AuthorityOverrideCallOption is a CallOption that indicates the HTTP/2
// :authority header value to use for the call.
//
// # Experimental
//
// Notice: This type is EXPERIMENTAL and may be changed or removed in a later
// release.
type AuthorityOverrideCallOption struct {
	Authority string
}

func (o AuthorityOverrideCallOption) before(c *callInfo) error {
	c.authority = o.Authority
	return nil
}

func (o AuthorityOverrideCallOption) after(*callInfo, *csAttempt) {}

// MaxCallSendMsgSize returns a CallOption which sets the maximum message size
// in bytes the client can send. If this is not set, gRPC uses the default
// `math.MaxInt32`.
func MaxCallSendMsgSize(bytes int) CallOption {
	return MaxSendMsgSizeCallOption{MaxSendMsgSize: bytes}
}

// MaxSendMsgSizeCallOption is a CallOption that indicates the maximum message
// size in bytes the client can send.
//
// # Experimental
//
// Notice: This type is EXPERIMENTAL and may be changed or removed in a
// later release.
type MaxSendMsgSizeCallOption struct {
	MaxSendMsgSize int
}

func (o MaxSendMsgSizeCallOption) before(c *callInfo) error {
	c.maxSendMessageSize = &o.MaxSendMsgSize
	return nil
}
func (o MaxSendMsgSizeCallOption) after(*callInfo, *csAttempt) {}
```

`CallAuthority` 返回 `AuthorityOverrideCallOption`，其 `before` 只把值写入 `callInfo.authority`，真正的覆盖校验发生在传输层 `NewStream`，且要求当前 `AuthInfo` 实现 `AuthorityValidator`。`MaxCallSendMsgSize` 返回 `MaxSendMsgSizeCallOption`，注释明确未设置时默认上限为 `math.MaxInt32`；`before` 将 `maxSendMessageSize` 指向传入的字节数，发送消息时由上层比较 payload 长度。这两个选项只修改调用配置，不直接执行校验或分配缓冲。

### 12. 消息帧 5 字节头解析与接收上限

原文件 `rpc_util.go` L783-807：
```go
func (p *parser) recvMsg(maxReceiveMessageSize int) (payloadFormat, mem.BufferSlice, error) {
	err := p.r.ReadMessageHeader(p.header[:])
	if err != nil {
		return 0, nil, err
	}

	pf := payloadFormat(p.header[0])
	length := binary.BigEndian.Uint32(p.header[1:])

	if int64(length) > int64(maxInt) {
		return 0, nil, status.Errorf(codes.ResourceExhausted, "grpc: received message larger than max length allowed on current machine (%d vs. %d)", length, maxInt)
	}
	if int(length) > maxReceiveMessageSize {
		return 0, nil, status.Errorf(codes.ResourceExhausted, "grpc: received message larger than max (%d vs. %d)", length, maxReceiveMessageSize)
	}

	data, err := p.r.Read(int(length))
	if err != nil {
		if err == io.EOF {
			err = io.ErrUnexpectedEOF
		}
		return 0, nil, err
	}
	return pf, data, nil
}
```

`parser.recvMsg` 先从流读取 5 字节帧头；首字节为压缩标志与 payload 格式，后 4 字节为大端无符号消息长度。若长度大于当前机器的 `maxInt`，返回 `ResourceExhausted` 与“超过当前机器最大长度”的消息；若大于调用方配置的 `maxReceiveMessageSize`，返回 `ResourceExhausted` 与 `grpc: received message larger than max (%d vs. %d)`，此时尚未读取消息体。检查通过后按长度读取数据；把 `io.EOF` 转为 `io.ErrUnexpectedEOF` 再返回。该检查是解压前对声明长度的第一道大小边界。

### 13. 消息序列化与 uint32 长度边界

原文件 `rpc_util.go` L812-825：
```go
func encode(c baseCodec, msg any) (mem.BufferSlice, error) {
	if msg == nil { // NOTE: typed nils will not be caught by this check
		return nil, nil
	}
	b, err := c.Marshal(msg)
	if err != nil {
		return nil, status.Errorf(codes.Internal, "grpc: error while marshaling: %v", err.Error())
	}
	if bufSize := uint(b.Len()); bufSize > math.MaxUint32 {
		b.Free()
		return nil, status.Errorf(codes.ResourceExhausted, "grpc: message too large (%d bytes)", bufSize)
	}
	return b, nil
}
```

`encode` 对 nil 接口返回空切片（注释提醒 typed nil 不会被该判断捕获）；调用编解码器 `Marshal` 失败时返回 `codes.Internal` 与原始错误文本；若序列化结果长度超过 `math.MaxUint32`，释放缓冲并返回 `ResourceExhausted` 与 `grpc: message too large (%d bytes)`，因为帧头的 4 字节长度字段无法表示。该函数只保证可编码与长度字段可表示，是否超过调用级发送上限由更上层在压缩后检查。

### 14. 5 字节消息头与负载选择

原文件 `rpc_util.go` L869-893：
```go
const (
	payloadLen = 1
	sizeLen    = 4
	headerLen  = payloadLen + sizeLen
)

// msgHeader returns a 5-byte header for the message being transmitted and the
// payload, which is compData if non-nil or data otherwise.
func msgHeader(data, compData mem.BufferSlice, pf payloadFormat) (hdr []byte, payload mem.BufferSlice) {
	hdr = make([]byte, headerLen)
	hdr[0] = byte(pf)

	var length uint32
	if pf.isCompressed() {
		length = uint32(compData.Len())
		payload = compData
	} else {
		length = uint32(data.Len())
		payload = data
	}

	// Write length of payload into buf
	binary.BigEndian.PutUint32(hdr[payloadLen:], length)
	return hdr, payload
}
```

常量定义帧头长度 5（1 字节格式加 4 字节长度）。`msgHeader` 创建 5 字节切片并写入 `payloadFormat`；若格式表示已压缩，长度与负载都取压缩后的 `compData`，否则取原始 `data`。长度以 `binary.BigEndian.PutUint32` 写入后 4 字节。`outPayload` 据此把 `WireLength` 计算为负载长度加 5，并同时保留原始长度与压缩长度，供统计处理器观测。

### 15. 接收压缩标志与解压器缺失的错误码差异

原文件 `rpc_util.go` L906-923：
```go
func checkRecvPayload(pf payloadFormat, recvCompress string, haveCompressor bool, isServer bool) *status.Status {
	switch pf {
	case compressionNone:
	case compressionMade:
		if recvCompress == "" || recvCompress == encoding.Identity {
			return status.New(codes.Internal, "grpc: compressed flag set with identity or empty encoding")
		}
		if !haveCompressor {
			if isServer {
				return status.Newf(codes.Unimplemented, "grpc: Decompressor is not installed for grpc-encoding %q", recvCompress)
			}
			return status.Newf(codes.Internal, "grpc: Decompressor is not installed for grpc-encoding %q", recvCompress)
		}
	default:
		return status.Newf(codes.Internal, "grpc: received unexpected payload format %d", pf)
	}
	return nil
}
```

`checkRecvPayload` 对未压缩格式直接通过；对压缩格式要求 `recvCompress` 非空且不等于 `identity`，否则以 `codes.Internal` 返回“compressed flag set with identity or empty encoding”。若对端声明的算法没有对应解压器（旧式解压器与注册压缩器均为空），服务端返回 `codes.Unimplemented`，客户端返回 `codes.Internal`；这一差异对应文档中“服务端未注册压缩器返回 Unimplemented”的约定。其他未知 payloadFormat 返回 `codes.Internal`。

### 16. 解压路径的优先级、上限与错误码

原文件 `rpc_util.go` L983-1042：
```go
func decompress(compressor encoding.Compressor, d mem.BufferSlice, dc Decompressor, maxReceiveMessageSize int, pool mem.BufferPool) (mem.BufferSlice, error) {
	if dc != nil {
		r := d.Reader()
		// For the built-in gzip decompressor, bound the decompressed output
		// at maxReceiveMessageSize+1 so that a small but highly compressed
		// payload (a "zip bomb") cannot expand to gigabytes in memory before
		// the post-decompression size check below has a chance to fire. The
		// Decompressor interface does not accept an extra size parameter,
		// so we type-assert to invoke a size-aware helper. Third-party
		// Decompressor implementations keep the original Do behavior.
		var uncompressed []byte
		var err error
		if gd, ok := dc.(*gzipDecompressor); ok {
			uncompressed, err = gd.doWithMaxSize(r, int64(maxReceiveMessageSize))
		} else {
			uncompressed, err = dc.Do(r)
		}
		if err != nil {
			r.Close() // ensure buffers are reused
			return nil, status.Errorf(codes.Internal, "grpc: failed to decompress the received message: %v", err)
		}
		if len(uncompressed) > maxReceiveMessageSize {
			r.Close() // ensure buffers are reused
			return nil, status.Errorf(codes.ResourceExhausted, "grpc: message after decompression larger than max (%d vs. %d)", len(uncompressed), maxReceiveMessageSize)
		}
		return mem.BufferSlice{mem.SliceBuffer(uncompressed)}, nil
	}
	if compressor != nil {
		r := d.Reader()
		dcReader, err := compressor.Decompress(r)
		if err != nil {
			r.Close() // ensure buffers are reused
			return nil, status.Errorf(codes.Internal, "grpc: failed to decompress the message: %v", err)
		}
		if closer, ok := dcReader.(io.Closer); ok {
			defer closer.Close()
		}

		// Read at most one byte more than the limit from the decompressor.
		// Unless the limit is MaxInt64, in which case, that's impossible, so
		// apply no limit.
		if limit := int64(maxReceiveMessageSize); limit < math.MaxInt64 {
			dcReader = io.LimitReader(dcReader, limit+1)
		}
		out, err := mem.ReadAll(dcReader, pool)
		if err != nil {
			r.Close() // ensure buffers are reused
			out.Free()
			return nil, status.Errorf(codes.Internal, "grpc: failed to read decompressed data: %v", err)
		}

		if out.Len() > maxReceiveMessageSize {
			r.Close() // ensure buffers are reused
			out.Free()
			return nil, status.Errorf(codes.ResourceExhausted, "grpc: received message after decompression larger than max %d", maxReceiveMessageSize)
		}
		return out, nil
	}
	return nil, status.Errorf(codes.Internal, "grpc: no decompressor available for compressed payload")
}
```

`decompress` 先走旧式 `Decompressor`：存在时优先使用，若具体类型是内置 `*gzipDecompressor` 则调用带 `maxMessageSize+1` 上限的 `doWithMaxSize`，否则第三方实现仍调用无上限的 `Do`，随后才做长度后检查；解压失败返回 `Internal`，解压后长度超限返回 `ResourceExhausted` 与 `message after decompression larger than max (%d vs. %d)`。没有旧式解压器时走注册的 `encoding.Compressor`：调用 `Decompress` 后包装 `io.LimitReader(dcReader, limit+1)`（上限为 `MaxInt64` 时不加限制），读入缓冲后再检查长度，超限返回 `ResourceExhausted` 与 `received message after decompression larger than max %d`。两条路径都未配置时返回 `Internal` 与 `no decompressor available for compressed payload`。

### 17. WithMaxMsgSize 的废弃别名语义

原文件 `dialoptions.go` L264-279：
```go
// WithMaxMsgSize returns a DialOption which sets the maximum message size the
// client can receive.
//
// Deprecated: use WithDefaultCallOptions(MaxCallRecvMsgSize(s)) instead.  Will
// be supported throughout 1.x.
func WithMaxMsgSize(s int) DialOption {
	return WithDefaultCallOptions(MaxCallRecvMsgSize(s))
}

// WithDefaultCallOptions returns a DialOption which sets the default
// CallOptions for calls over the connection.
func WithDefaultCallOptions(cos ...CallOption) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.callOptions = append(o.callOptions, cos...)
	})
}
```

`WithMaxMsgSize` 被注释标记为废弃，等价于 `WithDefaultCallOptions(MaxCallRecvMsgSize(s))`，因此它只设置客户端默认接收大小，并不会限制发送大小；名称中的 MsgSize 容易让调用方误以为双向生效。`WithDefaultCallOptions` 将传入的全部 CallOption 追加到 `dialOptions.callOptions`，最终在每次 RPC 初始化 `callInfo` 时按顺序应用。

### 18. WithPerRPCCredentials 的追加语义

原文件 `dialoptions.go` L446-452：
```go
// WithPerRPCCredentials returns a DialOption which sets credentials and places
// auth state on each outbound RPC.
func WithPerRPCCredentials(creds credentials.PerRPCCredentials) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.copts.PerRPCCredentials = append(o.copts.PerRPCCredentials, creds)
	})
}
```

`WithPerRPCCredentials` 把传入凭证 `append` 到 `copts.PerRPCCredentials` 切片，多次调用会按注册顺序累积，而不是覆盖；与 `WithCredentialsBundle` 组合时 Bundle 提供的 PerRPC 凭证还会被追加到现有列表。每个凭证在新建流时都会参与 `getTrAuthData`/`getCallAuthData` 的元数据收集，并按其 `RequireTransportSecurity` 与认证信息的 `SecurityLevel` 决定是否拒绝不安全连接。

### 19. WithAuthority 的通道级覆盖

原文件 `dialoptions.go` L624-632：
```go
// WithAuthority returns a DialOption that specifies the value to be used as the
// :authority pseudo-header and as the server name in authentication handshake.
// This overrides all other ways of setting authority on the channel, but can be
// overridden per-call by using grpc.CallAuthority.
func WithAuthority(a string) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.authority = a
	})
}
```

`WithAuthority` 把字符串保存到 `dialOptions.authority`，注释说明该值同时作为 `:authority` 伪头与认证握手中的服务端名称，并覆盖通道级其他 authority 设置；单次调用仍可用 `CallAuthority` 覆盖该值（但需要凭证实现 `AuthorityValidator`）。与已废弃的 `OverrideServerName` 相比，这里是推荐的通道级控制入口。

### 20. service config 中 methodConfig 的解析与限制

原文件 `service_config.go` L221-258：
```go
		mc := MethodConfig{
			WaitForReady: m.WaitForReady,
			Timeout:      (*time.Duration)(m.Timeout),
		}
		if mc.RetryPolicy, err = convertRetryPolicy(m.RetryPolicy, maxAttempts); err != nil {
			logger.Warningf("grpc: unmarshalling service config %s: %v", js, err)
			return &serviceconfig.ParseResult{Err: err}
		}
		if m.MaxRequestMessageBytes != nil {
			if *m.MaxRequestMessageBytes > int64(maxInt) {
				mc.MaxReqSize = newInt(maxInt)
			} else {
				mc.MaxReqSize = newInt(int(*m.MaxRequestMessageBytes))
			}
		}
		if m.MaxResponseMessageBytes != nil {
			if *m.MaxResponseMessageBytes > int64(maxInt) {
				mc.MaxRespSize = newInt(maxInt)
			} else {
				mc.MaxRespSize = newInt(int(*m.MaxResponseMessageBytes))
			}
		}
		for i, n := range *m.Name {
			path, err := n.generatePath()
			if err != nil {
				logger.Warningf("grpc: error unmarshalling service config %s due to methodConfig[%d]: %v", js, i, err)
				return &serviceconfig.ParseResult{Err: err}
			}

			if _, ok := paths[path]; ok {
				err = errDuplicatedName
				logger.Warningf("grpc: error unmarshalling service config %s due to methodConfig[%d]: %v", js, i, err)
				return &serviceconfig.ParseResult{Err: err}
			}
			paths[path] = struct{}{}
			sc.Methods[path] = mc
		}
	}
```

`parseServiceConfig` 对每条 `methodConfig` 构造 `MethodConfig`，复制 `WaitForReady`、`Timeout` 并转换 `RetryPolicy`；`MaxRequestMessageBytes` 与 `MaxResponseMessageBytes` 分别写入 `MaxReqSize`/`MaxRespSize`，若超过平台 `maxInt` 则截断为 `maxInt`。每个 `Name` 通过 `generatePath` 生成方法路径；若同一路径重复出现则返回 `errDuplicatedName`，否则写入 `sc.Methods[path]`。`json.Unmarshal`、重试策略、路径生成或重复路径任一步失败都会使整份 service config 解析失败，而不是部分生效。

### 21. 消息大小配置的优先级与最小值合并

原文件 `service_config.go` L311-322：
```go
func getMaxSize(mcMax, doptMax *int, defaultVal int) *int {
	if mcMax == nil && doptMax == nil {
		return &defaultVal
	}
	if mcMax != nil && doptMax != nil {
		return minPointers(mcMax, doptMax)
	}
	if mcMax != nil {
		return mcMax
	}
	return doptMax
}
```

`getMaxSize` 决定 service config 与调用选项两个来源合并后的消息上限：两者都为 nil 时取 `defaultVal`；两者都非 nil 时返回两者较小值（`minPointers`）；仅一个非 nil 时采用该值。客户端在 `newClientStreamWithParams` 中把 `mc.MaxReqSize`/`MaxRespSize`、CallOption 设置值与默认值（接收 4MB、发送 `MaxInt32`）交给该函数，因此 service config 与单次调用选项都不能绕开更小的一侧。

### 22. 重试策略校验与最大尝试次数收敛

原文件 `service_config.go` L271-302：
```go
func isValidRetryPolicy(jrp *jsonRetryPolicy) bool {
	return jrp.MaxAttempts > 1 &&
		jrp.InitialBackoff > 0 &&
		jrp.MaxBackoff > 0 &&
		jrp.BackoffMultiplier > 0 &&
		len(jrp.RetryableStatusCodes) > 0
}

func convertRetryPolicy(jrp *jsonRetryPolicy, maxAttempts int) (p *internalserviceconfig.RetryPolicy, err error) {
	if jrp == nil {
		return nil, nil
	}

	if !isValidRetryPolicy(jrp) {
		return nil, fmt.Errorf("invalid retry policy (%+v): ", jrp)
	}

	if jrp.MaxAttempts < maxAttempts {
		maxAttempts = jrp.MaxAttempts
	}
	rp := &internalserviceconfig.RetryPolicy{
		MaxAttempts:          maxAttempts,
		InitialBackoff:       time.Duration(jrp.InitialBackoff),
		MaxBackoff:           time.Duration(jrp.MaxBackoff),
		BackoffMultiplier:    jrp.BackoffMultiplier,
		RetryableStatusCodes: make(map[codes.Code]bool),
	}
	for _, code := range jrp.RetryableStatusCodes {
		rp.RetryableStatusCodes[code] = true
	}
	return rp, nil
}
```

`isValidRetryPolicy` 要求 `MaxAttempts > 1`、初始退避与最大退避都大于 0、退避倍率大于 0，且可重试状态码列表非空，否则解析失败。`convertRetryPolicy` 在合法后把 `maxAttempts` 收敛为 `jrp.MaxAttempts` 与调用方传入上限（来自 `WithMaxCallAttempts` 的配置）中的较小值，并把状态码列表转成 map。这里没有限制状态码是否在 0～16 的合法范围内，合法性依赖 JSON 反序列化到 `codes.Code` 时的校验；静态阅读未运行验证。

### 23. 客户端 RecvMsg 的重试包装与二进制日志

原文件 `stream.go` L1138-1165：
```go
func (cs *clientStream) RecvMsg(m any) error {
	if len(cs.binlogs) != 0 && !cs.serverHeaderBinlogged {
		// Call Header() to binary log header if it's not already logged.
		cs.Header()
	}
	var recvInfo *payloadInfo
	if len(cs.binlogs) != 0 {
		recvInfo = &payloadInfo{}
		defer recvInfo.free()
	}
	err := cs.withRetry(func(a *csAttempt) error {
		return a.recvMsg(m, recvInfo)
	}, cs.commitAttemptLocked)
	if len(cs.binlogs) != 0 && err == nil {
		sm := &binarylog.ServerMessage{
			OnClientSide: true,
			Message:      recvInfo.uncompressedBytes.Materialize(),
		}
		for _, binlog := range cs.binlogs {
			binlog.Log(cs.ctx, sm)
		}
	}
	if err != nil {
		// err != nil indicates end of stream.
		cs.finish(err)
	}
	return err
}
```

`clientStream.RecvMsg` 若启用了二进制日志且尚未记录服务端头，会先调用 `Header()` 触发头部记录。随后用 `withRetry` 包装 `csAttempt.recvMsg` 并在成功时调用 `commitAttemptLocked`；成功后若启用二进制日志，会把解压后的消息体写入 `ServerMessage`。只要返回非 nil 错误（包括正常流结束的 `io.EOF`）就调用 `cs.finish(err)` 结束流并释放资源。注意客户端 `RecvMsg` 以 `io.EOF` 表示服务端正常结束，调用方需要按 gRPC 语义区分。

### 24. 客户端接收消息：解压器选择、允许列表与 cardinality 检查

原文件 `stream.go` L1282-1342：
```go
func (a *csAttempt) recvMsg(m any, payInfo *payloadInfo) (err error) {
	cs := a.cs
	if a.statsHandler != nil && payInfo == nil {
		payInfo = &payloadInfo{}
		defer payInfo.free()
	}

	if !a.decompressorSet {
		// Block until we receive headers containing received message encoding.
		if ct := a.transportStream.RecvCompress(); ct != "" && ct != encoding.Identity {
			if a.decompressorV0 == nil || a.decompressorV0.Type() != ct {
				// No configured decompressor, or it does not match the incoming
				// message encoding; attempt to find a registered compressor that does.
				a.decompressorV0 = nil
				a.decompressorV1 = encoding.GetCompressor(ct)
			}
			// Validate that the compression method is acceptable for this call.
			if !acceptedCompressorAllows(cs.callInfo.acceptedResponseCompressors, ct) {
				return status.Errorf(codes.Internal, "grpc: peer compressed the response with %q which is not allowed by AcceptCompressors", ct)
			}
		} else {
			// No compression is used; disable our decompressor.
			a.decompressorV0 = nil
		}
		// Only initialize this state once per stream.
		a.decompressorSet = true
	}
	if err := recv(&a.parser, cs.codec, a.transportStream, a.decompressorV0, m, *cs.callInfo.maxReceiveMessageSize, payInfo, a.decompressorV1, false); err != nil {
		if err == io.EOF {
			if statusErr := a.transportStream.Status().Err(); statusErr != nil {
				return statusErr
			}
			// Received no msg and status OK for non-server streaming rpcs.
			if !cs.desc.ServerStreams && !cs.receivedFirstMsg {
				return status.Error(codes.Internal, "cardinality violation: received no response message from non-server-streaming RPC")
			}
			return io.EOF // indicates successful end of stream.
		}

		return toRPCErr(err)
	}
	cs.receivedFirstMsg = true
	if a.trInfo != nil {
		a.mu.Lock()
		if a.trInfo.tr != nil {
			a.trInfo.tr.LazyLog(&payload{sent: false, msg: m}, true)
		}
		a.mu.Unlock()
	}
	if a.statsHandler != nil {
		a.statsHandler.HandleRPC(a.ctx, &stats.InPayload{
			Client:           true,
			RecvTime:         time.Now(),
			Payload:          m,
			WireLength:       payInfo.compressedLength + headerLen,
			CompressedLength: payInfo.compressedLength,
			Length:           payInfo.uncompressedBytes.Len(),
		})
	}
	return nil
}
```

`csAttempt.recvMsg` 首次接收时根据响应流 `RecvCompress` 决定解压器：若有旧式解压器但类型不匹配则改查全局注册压缩器；若调用设置了 `acceptCompressors` 允许列表而响应算法不在其中，返回 `codes.Internal` 与 `peer compressed the response with ... not allowed by AcceptCompressors`；未压缩时清空旧式解压器。随后以 `maxReceiveMessageSize` 调用 `recv`；遇到 `io.EOF` 时优先返回传输层状态错误，若状态为 OK 但非服务端流式 RPC 未收到任何消息，则返回 `codes.Internal` 与 `cardinality violation: received no response message from non-server-streaming RPC`，否则返回 `io.EOF`。成功后置 `receivedFirstMsg` 并上报统计。

### 25. FromError 对 GRPCStatus、包装错误与 nil 状态的处理

原文件 `status/status.go` L96-127：
```go
func FromError(err error) (s *Status, ok bool) {
	if err == nil {
		return nil, true
	}
	type grpcstatus interface{ GRPCStatus() *Status }
	if gs, ok := err.(grpcstatus); ok {
		grpcStatus := gs.GRPCStatus()
		if grpcStatus == nil {
			// Error has status nil, which maps to codes.OK. There
			// is no sensible behavior for this, so we turn it into
			// an error with codes.Unknown and discard the existing
			// status.
			return New(codes.Unknown, err.Error()), false
		}
		return grpcStatus, true
	}
	var gs grpcstatus
	if errors.As(err, &gs) {
		grpcStatus := gs.GRPCStatus()
		if grpcStatus == nil {
			// Error wraps an error that has status nil, which maps
			// to codes.OK.  There is no sensible behavior for this,
			// so we turn it into an error with codes.Unknown and
			// discard the existing status.
			return New(codes.Unknown, err.Error()), false
		}
		p := grpcStatus.Proto()
		p.Message = err.Error()
		return status.FromProto(p), true
	}
	return New(codes.Unknown, err.Error()), false
}
```

`FromError` 对 nil 返回 nil 状态且 ok 为 true；若错误本身实现 `GRPCStatus() *Status`，返回其状态但遇到 `GRPCStatus()` 返回 nil 时改写为 `codes.Unknown` 且 ok 为 false；若通过 `errors.As` 找到包装的状态错误，则复制其 proto 并把 `Message` 覆盖为整个 `err.Error()` 文本后返回 ok 为 true。其他普通错误返回 `codes.Unknown` 与 `err.Error()`，ok 为 false。`Convert` 丢弃 ok 标志，`Code` 对 nil 返回 OK、其他走 `Convert`。

### 26. FromContextError 的上下文错误映射

原文件 `status/status.go` L148-162：
```go
// FromContextError converts a context error or wrapped context error into a
// Status.  It returns a Status with codes.OK if err is nil, or a Status with
// codes.Unknown if err is non-nil and not a context error.
func FromContextError(err error) *Status {
	if err == nil {
		return nil
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return New(codes.DeadlineExceeded, err.Error())
	}
	if errors.Is(err, context.Canceled) {
		return New(codes.Canceled, err.Error())
	}
	return New(codes.Unknown, err.Error())
}
```

`FromContextError` 对 nil 返回 nil；对满足 `errors.Is(err, context.DeadlineExceeded)` 的错误返回 `codes.DeadlineExceeded` 与 `err.Error()`；对 `context.Canceled` 返回 `codes.Canceled`；其他非上下文错误返回 `codes.Unknown`。服务端在 handler 返回非 status 错误时调用该函数（见 `processRPC`），因此应用直接返回 `context.DeadlineExceeded` 或取消错误时能保留正确 gRPC 码，而其他普通错误统一落到 Unknown。

### 27. status-details-bin 与头部状态码一致性校验

原文件 `internal/status/status.go` L49-73：
```go
func NewWithProto(code codes.Code, message string, statusProto []string) *Status {
	if len(statusProto) != 1 {
		// No grpc-status-details bin header, or multiple; just ignore.
		return &Status{s: &spb.Status{Code: int32(code), Message: message}}
	}
	st := &spb.Status{}
	if err := proto.Unmarshal([]byte(statusProto[0]), st); err != nil {
		// Probably not a google.rpc.Status proto; do not provide details.
		return &Status{s: &spb.Status{Code: int32(code), Message: message}}
	}
	if st.Code == int32(code) {
		// The codes match between the grpc-status header and the
		// grpc-status-details-bin header; use the full details proto.
		return &Status{s: st}
	}
	return &Status{
		s: &spb.Status{
			Code: int32(codes.Internal),
			Message: fmt.Sprintf(
				"grpc-status-details-bin mismatch: grpc-status=%v, grpc-message=%q, grpc-status-details-bin=%+v",
				code, message, st,
			),
		},
	}
}
```

`NewWithProto` 仅在 `statusProto` 恰好有 1 个值时才尝试解析 `grpc-status-details-bin`；数量为 0 或多个时忽略 details，直接用传入 code 与 message 构造状态。反序列化失败时同样忽略 details。若反序列化成功但 proto 内的 `code` 与 `grpc-status` 头解析出的 code 不一致，则返回 `codes.Internal` 并构造包含两方数值与完整 proto 文本的 `grpc-status-details-bin mismatch` 消息；只有 code 一致时才采用完整 details proto。该一致性检查避免客户端把头部状态码与服务端附带的 details 错配。

### 28. 状态码字符串表与 JSON 反序列化范围

原文件 `codes/codes.go` L204-250：
```go
var strToCode = map[string]Code{
	`"OK"`: OK,
	`"CANCELLED"`:/* [sic] */ Canceled,
	`"UNKNOWN"`:             Unknown,
	`"INVALID_ARGUMENT"`:    InvalidArgument,
	`"DEADLINE_EXCEEDED"`:   DeadlineExceeded,
	`"NOT_FOUND"`:           NotFound,
	`"ALREADY_EXISTS"`:      AlreadyExists,
	`"PERMISSION_DENIED"`:   PermissionDenied,
	`"RESOURCE_EXHAUSTED"`:  ResourceExhausted,
	`"FAILED_PRECONDITION"`: FailedPrecondition,
	`"ABORTED"`:             Aborted,
	`"OUT_OF_RANGE"`:        OutOfRange,
	`"UNIMPLEMENTED"`:       Unimplemented,
	`"INTERNAL"`:            Internal,
	`"UNAVAILABLE"`:         Unavailable,
	`"DATA_LOSS"`:           DataLoss,
	`"UNAUTHENTICATED"`:     Unauthenticated,
}

// UnmarshalJSON unmarshals b into the Code.
func (c *Code) UnmarshalJSON(b []byte) error {
	// From json.Unmarshaler: By convention, to approximate the behavior of
	// Unmarshal itself, Unmarshalers implement UnmarshalJSON([]byte("null")) as
	// a no-op.
	if string(b) == "null" {
		return nil
	}
	if c == nil {
		return fmt.Errorf("nil receiver passed to UnmarshalJSON")
	}

	if ci, err := strconv.ParseUint(string(b), 10, 32); err == nil {
		if ci >= _maxCode {
			return fmt.Errorf("invalid code: %d", ci)
		}

		*c = Code(ci)
		return nil
	}

	if jc, ok := strToCode[string(b)]; ok {
		*c = jc
		return nil
	}
	return fmt.Errorf("invalid code: %q", string(b))
}
```

`strToCode` 把全部 17 个标准状态码名称映射到枚举值；其中取消码的 JSON 名写作 `"CANCELLED"`，源码以注释 `[sic]` 标明这是刻意保留的历史拼写。`UnmarshalJSON` 对 `null` 不做修改，nil 接收者报错；先尝试按无符号整数解析，数值必须小于 `_maxCode`（17），否则返回 `invalid code: %d`；若整数解析失败再查字符串表，未命中返回 `invalid code: %q`。因此 JSON 中数值 17 及以上或未知拼写都会被拒绝。

## 静态观察与未执行声明

本组节选的共同主题是“输入在进入业务逻辑前被如何约束”：metadata 键值校验与 `-bin` 例外、`grpc-timeout` 的编码与溢出钳制、消息帧 5 字节头与解压前后双重大小上限、service config 与调用选项的上限取最小值、状态码与 details 的一致性检查，以及 `FromError` 对包装错误的处理。两个容易误读之处是：`MD.String` 的脱敏只是防误用而非安全边界，`WithMaxMsgSize` 只影响默认接收上限。所有结论均来自固定提交文本的静态阅读，未安装、未编译、未执行、未实测。
