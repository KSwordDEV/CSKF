# 拆解注释 01：HTTP/2 传输、流状态与流控

本篇围绕 grpc-go `v1.86.0` 的 HTTP/2 传输实现，从 `internal/transport/` 下 7 个核心文件节选 28 处原文并逐段说明。所有行号均对应固定提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`（标签 `v1.86.0`）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 grpc-go、Go 工具链、protoc、测试、服务或任何载荷，结论未执行、未实测。

### 1. 传输层默认常量与 MaxStreamID

原文件 `internal/transport/defaults.go` L26-56：
```go
const (
	// The default value of flow control window size in HTTP2 spec.
	defaultWindowSize = 65535
	// The initial window size for flow control.
	initialWindowSize             = defaultWindowSize // for an RPC
	infinity                      = time.Duration(math.MaxInt64)
	defaultClientKeepaliveTime    = infinity
	defaultClientKeepaliveTimeout = 20 * time.Second
	defaultMaxStreamsClient       = 100
	defaultMaxConnectionIdle      = infinity
	defaultMaxConnectionAge       = infinity
	defaultMaxConnectionAgeGrace  = infinity
	defaultServerKeepaliveTime    = 2 * time.Hour
	defaultServerKeepaliveTimeout = 20 * time.Second
	defaultKeepalivePolicyMinTime = 5 * time.Minute
	// max window limit set by HTTP2 Specs.
	maxWindowSize = math.MaxInt32
	// defaultWriteQuota is the default value for number of data
	// bytes that each stream can schedule before some of it being
	// flushed out.
	defaultWriteQuota              = 64 * 1024
	defaultClientMaxHeaderListSize = uint32(16 << 20)
	defaultServerMaxHeaderListSize = uint32(16 << 20)
	upcomingDefaultHeaderListSize  = uint32(8 << 10)
)

// MaxStreamID is the upper bound for the stream ID before the current
// transport gracefully closes and new transport is created for subsequent RPCs.
// This is set to 75% of 2^31-1. Streams are identified with an unsigned 31-bit
// integer. It's exported so that tests can override it.
var MaxStreamID = uint32(math.MaxInt32 * 3 / 4)
```

本段集中定义传输层的静态默认值：HTTP/2 默认窗口 `65535`，流初始窗口同值；客户端 keepalive 默认时间为 `MaxInt64`（即不主动发送）、超时 20 秒、默认并发流配额 100；连接空闲/最大寿命/宽限期默认均为 `MaxInt64`；服务端 keepalive 默认 2 小时、超时 20 秒、策略最小间隔 5 分钟；连接窗口上限为 `MaxInt32`；每流默认写配额 64KB；客户端与服务端默认头部列表上限均为 16MB（`16<<20`），并预留 8KB 的后续默认值；`MaxStreamID` 为 `MaxInt32*3/4`，客户端在新建流时若 `nextID` 超过该值会触发优雅关闭并另建连接。这些值都是静态常量或变量，运行效果未验证。

### 2. 保留头与可透出元数据白名单

原文件 `internal/transport/http_util.go` L95-126：
```go
func isReservedHeader(hdr string) bool {
	if hdr != "" && hdr[0] == ':' {
		return true
	}
	switch hdr {
	case "content-type",
		"user-agent",
		"grpc-message-type",
		"grpc-encoding",
		"grpc-message",
		"grpc-status",
		"grpc-timeout",
		// Intentionally exclude grpc-previous-rpc-attempts and
		// grpc-retry-pushback-ms, which are "reserved", but their API
		// intentionally works via metadata.
		"te":
		return true
	default:
		return false
	}
}

// isWhitelistedHeader checks whether hdr should be propagated into metadata
// visible to users, even though it is classified as "reserved", above.
func isWhitelistedHeader(hdr string) bool {
	switch hdr {
	case ":authority", "user-agent":
		return true
	default:
		return false
	}
}
```

`isReservedHeader` 把所有以 `:` 开头的伪头以及 `content-type`、`user-agent`、`grpc-message-type`、`grpc-encoding`、`grpc-message`、`grpc-status`、`grpc-timeout`、`te` 判为保留头；注释特别说明 `grpc-previous-rpc-attempts` 与 `grpc-retry-pushback-ms` 虽然属于协议保留名，但故意不在该函数中排除，因为它们要经由用户可见的 metadata API 传递。`isWhitelistedHeader` 只允许 `:authority` 与 `user-agent` 从保留头进入用户 metadata。该分类决定了后续发送时哪些 metadata 会被静默丢弃、接收时哪些头会进入 `mdata`。

### 3. 二进制 metadata 的 base64 编解码

原文件 `internal/transport/http_util.go` L128-155：
```go
const binHdrSuffix = "-bin"

func encodeBinHeader(v []byte) string {
	return base64.RawStdEncoding.EncodeToString(v)
}

func decodeBinHeader(v string) ([]byte, error) {
	if len(v)%4 == 0 {
		// Input was padded, or padding was not necessary.
		return base64.StdEncoding.DecodeString(v)
	}
	return base64.RawStdEncoding.DecodeString(v)
}

func encodeMetadataHeader(k, v string) string {
	if strings.HasSuffix(k, binHdrSuffix) {
		return encodeBinHeader(([]byte)(v))
	}
	return v
}

func decodeMetadataHeader(k, v string) (string, error) {
	if strings.HasSuffix(k, binHdrSuffix) {
		b, err := decodeBinHeader(v)
		return string(b), err
	}
	return v, nil
}
```

键名以 `-bin` 结尾时按二进制头处理：发送使用 `base64.RawStdEncoding` 去掉填充；解码时若长度能被 4 整除则按带填充的 `StdEncoding` 解，否则按无填充格式解。`encodeMetadataHeader`/`decodeMetadataHeader` 仅对 `-bin` 后缀走 base64，其余值原样返回。配合 `internal/metadata` 的键值校验，`-bin` 值可携带任意字节而不再要求可打印 ASCII，这是观测与审计时必须区分的编码路径。

### 4. grpc-timeout 解析与小时溢出钳制

原文件 `internal/transport/http_util.go` L187-211：
```go
func decodeTimeout(s string) (time.Duration, error) {
	size := len(s)
	if size < 2 {
		return 0, fmt.Errorf("transport: timeout string is too short: %q", s)
	}
	if size > 9 {
		// Spec allows for 8 digits plus the unit.
		return 0, fmt.Errorf("transport: timeout string is too long: %q", s)
	}
	unit := timeoutUnit(s[size-1])
	d, ok := timeoutUnitToDuration(unit)
	if !ok {
		return 0, fmt.Errorf("transport: timeout unit is not recognized: %q", s)
	}
	t, err := strconv.ParseUint(s[:size-1], 10, 64)
	if err != nil {
		return 0, err
	}
	const maxHours = math.MaxInt64 / uint64(time.Hour)
	if d == time.Hour && t > maxHours {
		// This timeout would overflow math.MaxInt64; clamp it.
		return time.Duration(math.MaxInt64), nil
	}
	return d * time.Duration(t), nil
}
```

`decodeTimeout` 要求长度在 2 到 9 字节之间（协议允许 8 位数字加 1 位单位），末字节必须是 `H`/`M`/`S`/`m`/`u`/`n` 之一，数字部分用 `ParseUint` 解析。对 `H` 单位若数值超过 `MaxInt64 / time.Hour`，直接钳制返回 `time.Duration(MaxInt64)`，避免乘法溢出；其他单位直接相乘。长度过短/过长、单位无法识别或数字非法都会返回带原文引用的错误，服务端据此走 400 early abort 路径。

### 5. framer 初始化与帧读取上限

原文件 `internal/transport/http_util.go` L437-460：
```go
func newFramer(conn io.ReadWriter, writeBufferSize, readBufferSize int, sharedWriteBuffer bool, maxHeaderListSize uint32, memPool mem.BufferPool) *framer {
	if writeBufferSize < 0 {
		writeBufferSize = 0
	}
	r := bufferedReader(conn, readBufferSize)
	var writePool *imem.SimpleBufferPool
	if sharedWriteBuffer {
		writePool = ioBufferPool(writeBufferSize)
	}
	w := newBufWriter(conn, writeBufferSize, writePool)
	f := &framer{
		writer: w,
		fr:     http2.NewFramer(w, r),
		reader: r,
		pool:   memPool,
	}
	f.fr.SetMaxReadFrameSize(http2MaxFrameLen)
	// Opt-in to Frame reuse API on framer to reduce garbage.
	// Frames aren't safe to read from after a subsequent call to ReadFrame.
	f.fr.SetReuseFrames()
	f.fr.MaxHeaderListSize = maxHeaderListSize
	f.fr.ReadMetaHeaders = hpack.NewDecoder(http2InitHeaderTableSize, nil)
	return f
}
```

`newFramer` 先为读端包装缓冲读取器，按 `sharedWriteBuffer` 决定是否共享写缓冲池；随后设置 `SetMaxReadFrameSize(http2MaxFrameLen)`（默认 16384），开启帧复用 API，写入对端头部列表上限 `MaxHeaderListSize`，并用 `hpack.NewDecoder(4096, nil)` 初始化元数据头解码器。头部列表上限直接约束 HPACK 解码后的字段总量；超过上限时上层 `MetaHeadersFrame.Truncated` 会被置位。

### 6. DATA 帧读取、填充校验与缓冲池

原文件 `internal/transport/http_util.go` L530-596：
```go
func (f *framer) readDataFrame(fh http2.FrameHeader) (err error) {
	if fh.StreamID == 0 {
		// DATA frames MUST be associated with a stream. If a
		// DATA frame is received whose stream identifier
		// field is 0x0, the recipient MUST respond with a
		// connection error (Section 5.4.1) of type
		// PROTOCOL_ERROR.
		f.errDetail = errors.New("DATA frame with stream ID 0")
		return http2.ConnectionError(http2.ErrCodeProtocol)
	}
	// Converting a *[]byte to a mem.SliceBuffer incurs a heap allocation. This
	// conversion is performed by mem.NewBuffer. To avoid the extra allocation
	// a []byte is allocated directly if required and cast to a mem.SliceBuffer.
	var buf []byte
	// poolHandle is the pointer returned by the buffer pool (if it's used.).
	var poolHandle *[]byte
	useBufferPool := !mem.IsBelowBufferPoolingThreshold(int(fh.Length))
	if useBufferPool {
		poolHandle = f.pool.Get(int(fh.Length))
		buf = *poolHandle
		defer func() {
			if err != nil {
				f.pool.Put(poolHandle)
			}
		}()
	} else {
		buf = make([]byte, int(fh.Length))
	}
	if fh.Flags.Has(http2.FlagDataPadded) {
		if fh.Length == 0 {
			return io.ErrUnexpectedEOF
		}
		// This initial 1-byte read can be inefficient for unbuffered readers,
		// but it allows the rest of the payload to be read directly to the
		// start of the destination slice. This makes it easy to return the
		// original slice back to the buffer pool.
		if _, err := io.ReadFull(f.reader, buf[:1]); err != nil {
			return err
		}
		padSize := buf[0]
		buf = buf[:len(buf)-1]
		if int(padSize) > len(buf) {
			// If the length of the padding is greater than the
			// length of the frame payload, the recipient MUST
			// treat this as a connection error.
			// Filed: https://github.com/http2/http2-spec/issues/610
			f.errDetail = errors.New("pad size larger than data payload")
			return http2.ConnectionError(http2.ErrCodeProtocol)
		}
		if _, err := io.ReadFull(f.reader, buf); err != nil {
			return err
		}
		buf = buf[:len(buf)-int(padSize)]
	} else if _, err := io.ReadFull(f.reader, buf); err != nil {
		return err
	}

	f.dataFrame.FrameHeader = fh
	if useBufferPool {
		// Update the handle to point to the (potentially re-sliced) buf.
		*poolHandle = buf
		f.dataFrame.data = mem.NewBuffer(poolHandle, f.pool)
	} else {
		f.dataFrame.data = mem.SliceBuffer(buf)
	}
	return nil
}
```

`readDataFrame` 首先拒绝 `StreamID == 0` 的 DATA 帧并返回连接级 `PROTOCOL_ERROR`；随后按 `mem.IsBelowBufferPoolingThreshold` 选择从内存池取缓冲或直接分配切片。若带 `FlagDataPadded`，先读 1 字节填充长度，若 `padSize` 大于剩余负载长度则记录 `pad size larger than data payload` 并返回连接级 `PROTOCOL_ERROR`，否则读入剩余数据并截掉填充。成功时把帧头和 `mem.Buffer` 填入 `parsedDataFrame`；出错时延迟逻辑归还池缓冲。

### 7. 流状态机与 Stream 结构

原文件 `internal/transport/transport.go` L384-415：
```go
type streamState uint32

const (
	streamActive    streamState = iota
	streamWriteDone             // EndStream sent
	streamReadDone              // EndStream received
	streamDone                  // the entire stream is finished.
)

// Stream represents an RPC in the transport layer.
type Stream struct {
	ctx          context.Context // the associated context of the stream
	method       string          // the associated RPC method of the stream
	recvCompress string
	sendCompress string

	readRequester readRequester

	// contentSubtype is the content-subtype for requests.
	// this must be lowercase or the behavior is undefined.
	contentSubtype string

	trailer metadata.MD // the key-value map of trailer metadata.

	// Non-pointer fields are at the end to optimize GC performance.
	state    streamState
	id       uint32
	buf      recvBuffer
	trReader transportReader
	fc       inFlow
	wq       writeQuota
}
```

`streamState` 只有四态：`streamActive`、`streamWriteDone`（已发送 EndStream）、`streamReadDone`（已收到 EndStream）、`streamDone`；状态通过原子 `Swap`/`CompareAndSwap` 迁移。`Stream` 保存上下文、方法名、收发压缩算法、读取请求器、内容子类型、trailer、接收缓冲 `recvBuffer`、传输读取器 `transportReader`、入站流控 `inFlow` 与写配额 `writeQuota`。`Trailer()` 返回副本且注释要求只在流结束后读取，否则可能得到空值。

### 8. 读取消息头与 EOF 归一化

原文件 `internal/transport/transport.go` L465-488：
```go
func (s *Stream) ReadMessageHeader(header []byte) (err error) {
	// Don't request a read if there was an error earlier
	if er := s.trReader.er; er != nil {
		return er
	}
	s.readRequester.requestRead(len(header))
	bytesRead := 0
	for len(header) != 0 {
		n, err := s.trReader.ReadMessageHeader(header)
		bytesRead += n
		header = header[n:]
		if len(header) == 0 {
			err = nil
		}
		if err != nil {
			if bytesRead > 0 && err == io.EOF {
				err = io.ErrUnexpectedEOF
				s.trReader.er = err
			}
			return err
		}
	}
	return nil
}
```

`ReadMessageHeader` 若此前已记录读取错误则直接返回该错误，避免继续消费流；否则先按需请求 `len(header)` 字节的流控额度，再循环从 `transportReader` 读满目标切片。读到部分字节后遇到 `io.EOF` 会被改写为 `io.ErrUnexpectedEOF` 并记录到 `trReader.er`，保证后续读调用得到同一错误；全部读满时清空局部错误并返回 nil。这里的错误粘滞语义使截断的消息帧不会被误判成正常结束。

### 9. 消息读取的切片容量上限与释放

原文件 `internal/transport/transport.go` L500-536：
```go
func (s *Stream) read(n int) (data mem.BufferSlice, err error) {
	// Don't request a read if there was an error earlier
	if er := s.trReader.er; er != nil {
		return nil, er
	}
	// gRPC Go accepts data frames with a maximum length of 16KB. Larger
	// messages must be split into multiple frames. We pre-allocate the
	// buffer to avoid resizing during the read loop, but cap the initial
	// capacity to 128 frames (2MB) to prevent over-allocation or panics
	// when reading extremely large streams.
	allocCap := min(ceil(n, http2MaxFrameLen), 128)
	data = make(mem.BufferSlice, 0, allocCap)
	s.readRequester.requestRead(n)
	bytesRead := 0
	for n != 0 {
		buf, err := s.trReader.Read(n)
		var bufLen int
		if buf != nil {
			bufLen = buf.Len()
		}
		bytesRead += bufLen
		n -= bufLen
		if n == 0 {
			err = nil
		}
		if err != nil {
			if bytesRead > 0 && err == io.EOF {
				err = io.ErrUnexpectedEOF
				s.trReader.er = err
			}
			data.Free()
			return nil, err
		}
		data = append(data, buf)
	}
	return data, nil
}
```

`Stream.read` 先检查粘滞错误，然后按 `ceil(n, 16384)` 预估 `mem.BufferSlice` 容量并把初始容量封顶在 128 个缓冲（约 2MB），注释说明这是为了避免读取超大流时过度分配或 panic。随后请求 n 字节流控额度，循环读取并累计；若读满则忽略期间遇到的 EOF；若已读到部分字节后 EOF 则转为 `io.ErrUnexpectedEOF`，释放已收集切片并返回 nil 与错误。成功时返回由多个缓冲组成的切片，不复制消息体。

### 10. 入站流控的动态扩容与 2^31-1 上限

原文件 `internal/transport/flowcontrol.go` L138-167：
```go
func (f *inFlow) maybeAdjust(n uint32) uint32 {
	if n > uint32(math.MaxInt32) {
		n = uint32(math.MaxInt32)
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	// estSenderQuota is the receiver's view of the maximum number of bytes the sender
	// can send without a window update.
	estSenderQuota := int32(f.limit - (f.pendingData + f.pendingUpdate))
	// estUntransmittedData is the maximum number of bytes the sends might not have put
	// on the wire yet. A value of 0 or less means that we have already received all or
	// more bytes than the application is requesting to read.
	estUntransmittedData := int32(n - f.pendingData) // Casting into int32 since it could be negative.
	// This implies that unless we send a window update, the sender won't be able to send all the bytes
	// for this message. Therefore we must send an update over the limit since there's an active read
	// request from the application.
	if estUntransmittedData > estSenderQuota {
		// Sender's window shouldn't go more than 2^31 - 1 as specified in the HTTP spec.
		if f.limit+n > maxWindowSize {
			f.delta = maxWindowSize - f.limit
		} else {
			// Send a window update for the whole message and not just the difference between
			// estUntransmittedData and estSenderQuota. This will be helpful in case the message
			// is padded; We will fallback on the current available window(at least a 1/4th of the limit).
			f.delta = n
		}
		return f.delta
	}
	return 0
}
```

`inFlow.maybeAdjust` 在应用请求读取 n 字节时调用：先把 n 钳制到 `math.MaxInt32`，再以 `limit - (pendingData + pendingUpdate)` 估算发送方剩余额度，以 `n - pendingData` 估算尚未发送的数据。若未发送数据大于发送方剩余额度，说明必须超当前窗口补充额度，否则消息无法到达；此时把 `delta` 设为 n，但受 `maxWindowSize`（`MaxInt32`）限制，若 `limit+n` 超过上限则只补到 `maxWindowSize - limit`。返回的 `delta` 会成为下一次 `onData` 允许超出 limit 的余量。

### 11. 入站数据的超限拒绝与 WINDOW_UPDATE 触发

原文件 `internal/transport/flowcontrol.go` L169-207：
```go
// onData is invoked when some data frame is received. It updates pendingData.
func (f *inFlow) onData(n uint32) error {
	f.mu.Lock()
	defer f.mu.Unlock()

	f.pendingData += n
	if f.pendingData+f.pendingUpdate > f.limit+f.delta {
		limit := f.limit
		rcvd := f.pendingData + f.pendingUpdate
		return fmt.Errorf("received %d-bytes data exceeding the limit %d bytes", rcvd, limit)
	}
	return nil
}

// onRead is invoked when the application reads the data. It returns the window size
// to be sent to the peer.
func (f *inFlow) onRead(n uint32) uint32 {
	f.mu.Lock()
	defer f.mu.Unlock()

	if f.pendingData == 0 {
		return 0
	}
	f.pendingData -= n
	if n > f.delta {
		n -= f.delta
		f.delta = 0
	} else {
		f.delta -= n
		n = 0
	}
	f.pendingUpdate += n
	if f.pendingUpdate >= f.limit/4 {
		wu := f.pendingUpdate
		f.pendingUpdate = 0
		return wu
	}
	return 0
}
```

`onData` 在互斥锁下累加 `pendingData`，若 `pendingData + pendingUpdate` 大于 `limit + delta`，返回 `received %d-bytes data exceeding the limit %d bytes` 错误，由上层关闭或重置流；这是在应用尚未读取时限制接收缓存增长的关键边界。`onRead` 在应用读走 n 字节后先抵扣 `delta`，剩余部分累计到 `pendingUpdate`，只有累计达到 `limit/4` 才一次性返回窗口更新量，从而降低控制帧频率；若没有待消费数据则返回 0。

### 12. 控制帧队列的节流判定接口

原文件 `internal/transport/controlbuf.go` L136-152：
```go
var maxQueuedTransportResponseFrames = int(envconfig.ControlBufferThrottleLimit)

type cbItem interface {
	// isTransportResponseFrame reports whether the item counts against the
	// maxQueuedTransportResponseFrames limit, when queued in the
	// controlBuffer of a transport on the given side.
	//
	// Items that the peer can make the transport queue in unbounded
	// numbers, for example by sending PING or SETTINGS frames, must be
	// counted, so that the transport stops reading from a peer that sends
	// such frames without reading what the transport writes. Items whose
	// number grows with the local application's load (for example, one
	// per stream it creates) must not be counted. Otherwise, under high
	// concurrency, both peers could stop reading at the same time and
	// deadlock (see https://github.com/grpc/grpc-go/issues/9330).
	isTransportResponseFrame(s side) bool
}
```

`maxQueuedTransportResponseFrames` 来自环境配置 `ControlBufferThrottleLimit`。`cbItem` 接口的 `isTransportResponseFrame(side)` 决定一个控制项是否计入该上限：对端可以无限触发的帧（例如 PING、SETTINGS 以及服务端由对端复位流触发的清理）必须计数，使传输层在对端持续灌入控制帧而不读取时停止继续读；随本地并发增长的项目不能计数，否则两端同时停止读取会形成死锁（注释引用 issue 9330）。

### 13. 服务端清理与提前中止帧的计数差异

原文件 `internal/transport/controlbuf.go` L199-219：
```go
// isTransportResponseFrame returns true on the server since cleanupStream
// either results in a RST_STREAM frame being sent on the wire or in
// non-trivial work being performed when under a Rapid Reset attack.
//
// It returns false on the client, where a cleanupStream is queued at most once
// per stream, and the number of streams is controlled by the client and not by
// the server. Counting them on the client makes the client stop reading under
// high concurrency, which deadlocks with a server that has also stopped
// reading (see https://github.com/grpc/grpc-go/issues/9330).
func (*cleanupStream) isTransportResponseFrame(s side) bool { return s == serverSide }

type earlyAbortStream struct {
	streamID uint32
	rst      bool
	hf       []hpack.HeaderField // Pre-built header fields
}

// isTransportResponseFrame returns true on the server since earlyAbortStream
// results in a HEADERS frame being sent on the wire, and possibly a RST_STREAM
// frame. It is never queued on the client.
func (*earlyAbortStream) isTransportResponseFrame(s side) bool { return s == serverSide }
```

`cleanupStream` 在服务端返回 true：它要么导致发送 RST_STREAM，要么在 Rapid Reset 类场景下产生不可忽略的工作；在客户端则返回 false，因为每个流最多排入一次清理项且流数量由客户端自身控制，若客户端也计数会在高并发下停止读取并与服务端互相等待。`earlyAbortStream` 只在服务端计数，因为该分支会发送 HEADERS 乃至 RST_STREAM，且客户端不会排入此类项。

### 14. 控制队列节流超时

原文件 `internal/transport/controlbuf.go` L472-489：
```go
// throttleWithTimeout is like throttle, but it stops waiting and returns an
// error if the control buffer is still throttled after the given duration.
func (c *controlBuffer) throttleWithTimeout(timeout time.Duration) error {
	ch := c.trfChan.Load()
	if ch == nil {
		return nil
	}
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	select {
	case <-(*ch):
		return nil
	case <-c.done:
		return nil
	case <-timer.C:
		return fmt.Errorf("still throttled after %v, with at least %d queued frames", timeout, maxQueuedTransportResponseFrames)
	}
}
```

`throttleWithTimeout` 读取 `trfChan`：未节流时直接返回 nil；否则创建定时器，等待节流通道解除、连接结束或超时。超时返回 `still throttled after %v, with at least %d queued frames`。客户端 `reader` 在每轮读帧前调用该函数并传入 10 秒超时，用于在服务端不读取且持续制造响应帧时主动关闭连接，避免内存无界增长。

### 15. HEADERS 与 CONTINUATION 分片写出

原文件 `internal/transport/controlbuf.go` L873-917：
```go
func (l *loopyWriter) writeHeader(streamID uint32, endStream bool, hf []hpack.HeaderField, onWrite func()) error {
	if onWrite != nil {
		onWrite()
	}
	l.hBuf.Reset()
	for _, f := range hf {
		if err := l.hEnc.WriteField(f); err != nil {
			if l.logger.V(logLevel) {
				l.logger.Warningf("Encountered error while encoding headers: %v", err)
			}
		}
	}
	var (
		err               error
		endHeaders, first bool
	)
	first = true
	for !endHeaders {
		size := l.hBuf.Len()
		if size > http2MaxFrameLen {
			size = http2MaxFrameLen
		} else {
			endHeaders = true
		}
		if first {
			first = false
			err = l.framer.fr.WriteHeaders(http2.HeadersFrameParam{
				StreamID:      streamID,
				BlockFragment: l.hBuf.Next(size),
				EndStream:     endStream,
				EndHeaders:    endHeaders,
			})
		} else {
			err = l.framer.fr.WriteContinuation(
				streamID,
				endHeaders,
				l.hBuf.Next(size),
			)
		}
		if err != nil {
			return err
		}
	}
	return nil
}
```

`loopyWriter.writeHeader` 先重置头部缓冲并用 HPACK 编码器写入所有字段；遇到编码错误只记录警告但继续流程。随后循环切片：只要缓冲长度大于 `http2MaxFrameLen`（16384）就先发一个最大长度的片段，首片用 `WriteHeaders`，后续片用 `WriteContinuation`，只有最后一片把 `endHeaders` 置真。任何写帧错误立即返回，由 loopy 循环终止传输；`onWrite` 回调在编码前触发。

### 16. 数据调度、流控扣减与写配额归还

原文件 `internal/transport/controlbuf.go` L1081-1164：
```go
func (l *loopyWriter) processData() (bool, error) {
	if l.sendQuota == 0 {
		return true, nil
	}
	str := l.activeStreams.dequeue() // Remove the first stream.
	if str == nil {
		return true, nil
	}
	reader := &str.reader
	dataItem := str.dataHead // Peek at the first data item this stream.
	if !dataItem.processing {
		dataItem.processing = true
		reader.Reset(dataItem.data)
		dataItem.data.Free()
	}
	// A data item is represented by a dataFrame, since it later translates into
	// multiple HTTP2 data frames.
	// Every dataFrame has two buffers; h that keeps grpc-message header and data
	// that is the actual message. As an optimization to keep wire traffic low, data
	// from data is copied to h to make as big as the maximum possible HTTP2 frame
	// size.

	isEmpty := len(dataItem.h) == 0 && reader.Remaining() == 0
	// Figure out the maximum size we can send
	maxSize := http2MaxFrameLen
	strQuota := int(l.oiws) - str.bytesOutStanding
	if strQuota <= 0 && !isEmpty { // stream-level flow control.
		str.state = waitingOnStreamQuota
		return false, nil
	}
	maxSize = min(maxSize, max(strQuota, 0))
	maxSize = min(maxSize, int(l.sendQuota)) // connection-level flow control.
	// Compute how much of the header and data we can send within quota and max frame length
	hSize := min(maxSize, len(dataItem.h))
	dSize := min(maxSize-hSize, reader.Remaining())
	remainingBytes := len(dataItem.h) + reader.Remaining() - hSize - dSize
	size := hSize + dSize

	l.writeBuf = l.writeBuf[:0]
	if hSize > 0 {
		l.writeBuf = append(l.writeBuf, dataItem.h[:hSize])
	}
	if dSize > 0 {
		var err error
		l.writeBuf, err = reader.Peek(dSize, l.writeBuf)
		if err != nil {
			// This must never happen since the reader must have at least dSize
			// bytes.
			// Log an error to fail tests.
			l.logger.Errorf("unexpected error while reading Data frame payload: %v", err)
			return false, err
		}
	}

	// Now that outgoing flow controls are checked we can replenish str's write quota
	str.wq.replenish(size)
	var endStream bool
	// If this is the last data message on this stream and all of it can be written in this iteration.
	if dataItem.endStream && remainingBytes == 0 {
		endStream = true
	}
	if dataItem.onEachWrite != nil {
		dataItem.onEachWrite()
	}
	err := l.framer.writeData(dataItem.streamID, endStream, l.writeBuf)
	reader.Discard(dSize)
	if cap(l.writeBuf) > maxWriteBufSize {
		l.writeBuf = nil
	} else {
		clear(l.writeBuf)
	}
	if err != nil {
		return false, err
	}
	str.bytesOutStanding += size
	l.sendQuota -= uint32(size)
	dataItem.h = dataItem.h[hSize:]

	if remainingBytes == 0 { // All the data from that message was written out.
		reader.Close()
		str.dequeueData()
	}
	return false, l.updateStreamAfterWrite(str)
}
```

`loopyWriter.processData` 在连接级 `sendQuota` 为 0 时暂停；否则从活跃流队列取出首流，确定待发送的数据项并标记为处理中。单次发送上限同时受 HTTP/2 帧上限 16384、该流 `oiws - bytesOutStanding` 的流级额度与连接级 `sendQuota` 限制；流额度不足时把流置为 `waitingOnStreamQuota` 并放回。计算头部与数据切片后归还流的 `writeQuota`，若为消息末尾且无剩余字节则置 `EndStream`，写出 DATA 帧后扣减 `bytesOutStanding` 与 `sendQuota`；消息写完则关闭 reader 并出队，最后调用 `updateStreamAfterWrite` 决定排入下一段数据或写 trailer。

### 17. 客户端连接窗口与头部列表上限默认值

原文件 `internal/transport/http2_client.go` L329-341：
```go
	icwz := int32(initialWindowSize)
	if opts.InitialConnWindowSize >= defaultWindowSize {
		icwz = opts.InitialConnWindowSize
	}
	writeBufSize := opts.WriteBufferSize
	readBufSize := opts.ReadBufferSize
	// The default header list size is moving from 16MB to 8KB. The 8KB limit
	// is only used if Enable8KBDefaultHeaderListSize is true; otherwise, the
	// old 16MB default is used. User-specified options always take precedence.
	maxHeaderListSize := defaultClientMaxHeaderListSize
	if envconfig.Enable8KBDefaultHeaderListSize {
		maxHeaderListSize = upcomingDefaultHeaderListSize
	}
```

客户端连接初始窗口以 65535 为默认，只有调用方显式设置的 `InitialConnWindowSize` 不小于默认窗口时才采用；头部列表上限默认取 `defaultClientMaxHeaderListSize`（16MB），若实验开关 `Enable8KBDefaultHeaderListSize` 为真则改用 `upcomingDefaultHeaderListSize`（8KB）。后续行若 `opts.MaxHeaderListSize` 非空会覆盖上述结果。该值既用于 HPACK 解码上限，也用于约束发送时的头部列表错误判定。

### 18. 客户端请求头组装、认证数据与元数据过滤

原文件 `internal/transport/http2_client.go` L556-634：
```go
func (t *http2Client) createHeaderFields(ctx context.Context, callHdr *CallHdr) ([]hpack.HeaderField, error) {
	aud := t.createAudience(callHdr)
	ri := credentials.RequestInfo{
		Method:   callHdr.Method,
		AuthInfo: t.authInfo,
	}
	ctxWithRequestInfo := credentials.NewContextWithRequestInfo(ctx, ri)
	authData, err := t.getTrAuthData(ctxWithRequestInfo, aud)
	if err != nil {
		return nil, err
	}
	callAuthData, err := t.getCallAuthData(ctxWithRequestInfo, aud, callHdr)
	if err != nil {
		return nil, err
	}
	// Make the slice of certain predictable size to reduce allocations made by append.
	hfLen := 7 // :method, :scheme, :path, :authority, content-type, user-agent, te
	hfLen += len(authData) + len(callAuthData)
	registeredCompressors := t.registeredCompressors
	if callHdr.AcceptedCompressors != nil {
		registeredCompressors = *callHdr.AcceptedCompressors
	}
	if callHdr.PreviousAttempts > 0 {
		hfLen++
	}
	if callHdr.SendCompress != "" {
		hfLen++
	}
	if registeredCompressors != "" {
		hfLen++
	}
	if _, ok := ctx.Deadline(); ok {
		hfLen++
	}
	// Count the metadata header fields as well so the slice is not reallocated
	// while they are appended below. Reserved headers are dropped when writing,
	// so this may slightly over-count, which is preferable to growing the slice.
	md, added, mdOK := metadataFromOutgoingContextRaw(ctx)
	if mdOK {
		for _, vv := range md {
			hfLen += len(vv)
		}
		for _, vv := range added {
			hfLen += len(vv) / 2
		}
	}
	for _, vv := range t.md {
		hfLen += len(vv)
	}
	headerFields := make([]hpack.HeaderField, 0, hfLen)
	headerFields = append(headerFields, hpack.HeaderField{Name: ":method", Value: "POST"})
	headerFields = append(headerFields, hpack.HeaderField{Name: ":scheme", Value: t.scheme})
	headerFields = append(headerFields, hpack.HeaderField{Name: ":path", Value: callHdr.Method})
	headerFields = append(headerFields, hpack.HeaderField{Name: ":authority", Value: callHdr.Host})
	headerFields = append(headerFields, hpack.HeaderField{Name: "content-type", Value: grpcutil.ContentType(callHdr.ContentSubtype)})
	headerFields = append(headerFields, hpack.HeaderField{Name: "user-agent", Value: t.userAgent})
	headerFields = append(headerFields, hpack.HeaderField{Name: "te", Value: "trailers"})
	if callHdr.PreviousAttempts > 0 {
		headerFields = append(headerFields, hpack.HeaderField{Name: "grpc-previous-rpc-attempts", Value: strconv.Itoa(callHdr.PreviousAttempts)})
	}

	if callHdr.SendCompress != "" {
		headerFields = append(headerFields, hpack.HeaderField{Name: "grpc-encoding", Value: callHdr.SendCompress})
		// Include the outgoing compressor name when compressor is not registered
		// via encoding.RegisterCompressor. This is possible when client uses
		// WithCompressor dial option.
		if !grpcutil.IsCompressorNameRegistered(callHdr.SendCompress) {
			if registeredCompressors != "" {
				registeredCompressors += ","
			}
			registeredCompressors += callHdr.SendCompress
		}
	}

	if registeredCompressors != "" {
		headerFields = append(headerFields, hpack.HeaderField{Name: "grpc-accept-encoding", Value: registeredCompressors})
	}
	if dl, ok := ctx.Deadline(); ok {
		// Send out timeout regardless its value. The server can detect timeout context by itself.
```

`createHeaderFields` 先构造包含方法与 `AuthInfo` 的 `RequestInfo` 上下文，分别获取传输级与每 RPC 凭证数据。固定写入 `:method POST`、`:scheme`、`:path`、`:authority`、`content-type`、`user-agent`、`te: trailers` 七个字段；重试时追加 `grpc-previous-rpc-attempts`；有发送压缩时写入 `grpc-encoding`，若压缩器未通过全局注册表注册还会补入 `grpc-accept-encoding`；存在 deadline 时进入 `grpc-timeout` 分支。随后把认证数据编码为头部，对 outgoing metadata 的 raw 部分与追加部分逐项跳过 `isReservedHeader`，追加项键名先转小写。

### 19. 客户端超时检查、认证头注入与尾部 metadata 校验

原文件 `internal/transport/http2_client.go` L636-685：
```go
		timeout := time.Until(dl)
		if timeout <= 0 {
			return nil, status.Error(codes.DeadlineExceeded, context.DeadlineExceeded.Error())
		}
		headerFields = append(headerFields, hpack.HeaderField{Name: "grpc-timeout", Value: grpcutil.EncodeDuration(timeout)})
	}
	for k, v := range authData {
		headerFields = append(headerFields, hpack.HeaderField{Name: k, Value: encodeMetadataHeader(k, v)})
	}
	for k, v := range callAuthData {
		headerFields = append(headerFields, hpack.HeaderField{Name: k, Value: encodeMetadataHeader(k, v)})
	}

	if mdOK {
		var k string
		for k, vv := range md {
			// HTTP doesn't allow you to set pseudoheaders after non pseudoheaders were set.
			if isReservedHeader(k) {
				continue
			}
			for _, v := range vv {
				headerFields = append(headerFields, hpack.HeaderField{Name: k, Value: encodeMetadataHeader(k, v)})
			}
		}
		for _, vv := range added {
			for i, v := range vv {
				if i%2 == 0 {
					k = strings.ToLower(v)
					continue
				}
				// HTTP doesn't allow you to set pseudoheaders after non pseudoheaders were set.
				if isReservedHeader(k) {
					continue
				}
				headerFields = append(headerFields, hpack.HeaderField{Name: k, Value: encodeMetadataHeader(k, v)})
			}
		}
	}
	for k, vv := range t.md {
		if isReservedHeader(k) {
			continue
		}
		if err := imetadata.ValidatePair(k, vv...); err != nil {
			return nil, status.Error(codes.Internal, err.Error())
		}
		for _, v := range vv {
			headerFields = append(headerFields, hpack.HeaderField{Name: k, Value: encodeMetadataHeader(k, v)})
		}
	}
	return headerFields, nil
```

本段紧接上一段：若 `time.Until(dl)` 不大于 0，直接返回 `codes.DeadlineExceeded`；否则用 `grpcutil.EncodeDuration` 生成 `grpc-timeout` 值。传输级与每 RPC 凭证数据、outgoing metadata 都经 `encodeMetadataHeader` 编码（`-bin` 键自动 base64）。来自连接级 `t.md` 的条目若为保留头则跳过，否则调用 `imetadata.ValidatePair` 校验，校验失败返回 `codes.Internal`。可以看到发送侧对保留头采取静默丢弃策略，而连接级 metadata 的非法键值会直接导致 RPC 在创建流前失败。

### 20. NewStream 的 authority 优先级与凭证校验

原文件 `internal/transport/http2_client.go` L792-823：
```go
func (t *http2Client) NewStream(ctx context.Context, callHdr *CallHdr, handler stats.Handler) (*ClientStream, error) {
	ctx = peer.NewContext(ctx, t.Peer())

	// ServerName field of the resolver returned address takes precedence over
	// Host field of CallHdr to determine the :authority header. This is because,
	// the ServerName field takes precedence for server authentication during
	// TLS handshake, and the :authority header should match the value used
	// for server authentication.
	if t.address.ServerName != "" {
		newCallHdr := *callHdr
		newCallHdr.Host = t.address.ServerName
		callHdr = &newCallHdr
	}

	// The authority specified via the `CallAuthority` CallOption takes the
	// highest precedence when determining the `:authority` header. It overrides
	// any value present in the Host field of CallHdr. Before applying this
	// override, the authority string is validated. If the credentials do not
	// implement the AuthorityValidator interface, or if validation fails, the
	// RPC is failed with a status code of `UNAVAILABLE`.
	if callHdr.Authority != "" {
		auth, ok := t.authInfo.(credentials.AuthorityValidator)
		if !ok {
			return nil, &NewStreamError{Err: status.Errorf(codes.Unavailable, "credentials type %q does not implement the AuthorityValidator interface, but authority override specified with CallAuthority call option", t.authInfo.AuthType())}
		}
		if err := auth.ValidateAuthority(callHdr.Authority); err != nil {
			return nil, &NewStreamError{Err: status.Errorf(codes.Unavailable, "failed to validate authority %q : %v", callHdr.Authority, err)}
		}
		newCallHdr := *callHdr
		newCallHdr.Host = callHdr.Authority
		callHdr = &newCallHdr
	}
```

`NewStream` 先写入 `peer` 到上下文。authority 的优先级分三层：若解析地址的 `ServerName` 非空，用它覆盖 `CallHdr.Host`，原因是 TLS 服务端认证使用的名称应与 `:authority` 一致；若调用方通过 `CallAuthority` 设置了 `Authority`，则优先级最高，但此时 `AuthInfo` 必须实现 `AuthorityValidator`，否则返回 `codes.Unavailable` 并说明凭证类型不支持覆盖；实现存在时调用 `ValidateAuthority`，失败也返回 `Unavailable`。校验通过后才把 `Host` 替换为覆盖值并继续组装头部。

### 21. 客户端响应头首帧、截断与重复 HEADERS 处理

原文件 `internal/transport/http2_client.go` L1509-1531：
```go
func (t *http2Client) operateHeaders(frame *http2.MetaHeadersFrame) {
	s := t.getStream(frame)
	if s == nil {
		return
	}
	endStream := frame.StreamEnded()
	s.bytesReceived.Store(true)
	initialHeader := atomic.LoadUint32(&s.headerChanClosed) == 0

	if !initialHeader && !endStream {
		// As specified by gRPC over HTTP2, a HEADERS frame (and associated CONTINUATION frames) can only appear at the start or end of a stream. Therefore, second HEADERS frame must have EOS bit set.
		st := status.New(codes.Internal, "a HEADERS frame cannot appear in the middle of a stream")
		t.closeStream(s, st.Err(), true, http2.ErrCodeProtocol, st, nil, false)
		return
	}

	// frame.Truncated is set to true when framer detects that the current header
	// list size hits MaxHeaderListSize limit.
	if frame.Truncated {
		se := status.New(codes.Internal, "peer header list size exceeded limit")
		t.closeStream(s, se.Err(), true, http2.ErrCodeFrameSize, se, nil, endStream)
		return
	}
```

`operateHeaders` 找到对应流后，若已经收过初始头且本帧不带 `END_STREAM`，说明流中间出现了第二个普通 HEADERS 帧，按协议不允许，立即以 `codes.Internal` 与 RST `PROTOCOL_ERROR` 关闭流。若 `frame.Truncated` 为真（framer 解码时撞到 `MaxHeaderListSize`），以 `codes.Internal` 和 `peer header list size exceeded limit` 错误、RST `FRAME_SIZE` 关闭流。若正在收集 non-gRPC 响应体且收到带 `END_STREAM` 的尾帧，则完成缓冲并以 `PROTOCOL_ERROR` 关闭。

### 22. 非 gRPC 响应的 HTTP 状态映射与响应体采集

原文件 `internal/transport/http2_client.go` L1602-1651：
```go
	if !isGRPC {
		var grpcErrorCode = codes.Internal
		if httpStatus == "" {
			httpStatusErr = "malformed header: missing HTTP status"
		} else {
			// Parse the status codes (e.g. "200", 404").
			statusCode, err := strconv.Atoi(httpStatus)
			if err != nil {
				se := status.New(grpcErrorCode, fmt.Sprintf("transport: malformed http-status: %v", err))
				t.closeStream(s, se.Err(), true, http2.ErrCodeProtocol, se, nil, endStream)
				return
			}
			if statusCode >= 100 && statusCode < 200 {
				if endStream {
					se := status.New(codes.Internal, fmt.Sprintf(
						"protocol error: informational header with status code %d must not have END_STREAM set", statusCode))
					t.closeStream(s, se.Err(), true, http2.ErrCodeProtocol, se, nil, endStream)
				}
				// In case of informational headers, return.
				return
			}
			httpStatusErr = fmt.Sprintf(
				"unexpected HTTP status code received from server: %d (%s)",
				statusCode,
				http.StatusText(statusCode),
			)
			var ok bool
			grpcErrorCode, ok = HTTPStatusConvTab[statusCode]
			if !ok {
				grpcErrorCode = codes.Unknown
			}
		}
		var errs []string
		if httpStatusErr != "" {
			errs = append(errs, httpStatusErr)
		}

		if contentTypeErr != "" {
			errs = append(errs, contentTypeErr)
		}

		se := status.New(grpcErrorCode, strings.Join(errs, "; "))
		if endStream {
			t.closeStream(s, se.Err(), true, http2.ErrCodeProtocol, se, nil, true)
			return
		}

		s.startNonGRPCDataCollection(se)
		return
	}
```

当响应头没有合法 gRPC `content-type` 时进入非 gRPC 分支：缺少 `:status` 记错误；`strconv.Atoi` 失败以 `codes.Internal` 加 RST 协议错误关闭；1xx 信息头若带 `END_STREAM` 判协议错误，否则直接返回等待最终头。其他状态码生成 `unexpected HTTP status code received from server` 文本，并查 `HTTPStatusConvTab` 决定 gRPC 错误码，未命中回退 `codes.Unknown`；同时合并 `contentTypeErr`。若帧带 `END_STREAM` 立即关闭流；否则调用 `startNonGRPCDataCollection`，后续 DATA 帧最多采集 1024 字节拼入错误消息，避免把对端响应体无界带入内存。

### 23. 客户端读循环的控制队列节流

原文件 `internal/transport/http2_client.go` L1744-1756：
```go
	// Loop to keep reading incoming messages on this transport.
	for {
		// Stop reading while too many items that the server can make
		// the client queue (see cbItem.isTransportResponseFrame) are
		// waiting to be written, to bound the memory that a server
		// can make the client use by flooding it without reading. If
		// reads stay throttled for t.throttleTimeout, close the
		// connection instead of waiting forever.
		if err := t.controlBuf.throttleWithTimeout(t.throttleTimeout); err != nil {
			t.logger.Warningf("Closing connection since the server is not reading: %v", err)
			errClose = connectionErrorf(true, err, "closing connection since the server is not reading: %v", err)
			return
		}
```

`reader` 的主循环在每次读取帧前调用 `t.controlBuf.throttleWithTimeout(t.throttleTimeout)`，该超时字段在文件头部被设为 10 秒。若返回值非空，说明服务端让客户端排入了过多响应类控制帧且持续不读取，客户端记录警告并以临时连接错误关闭连接。随后调用 `readFrame` 并刷新 `lastRead` 供 keepalive 判断读活动。这个机制把对端可控的控制帧队列深度转换为可观测的连接关闭。

### 24. 客户端 keepalive 的状态机与休眠条件

原文件 `internal/transport/http2_client.go` L1812-1895：
```go
func (t *http2Client) keepalive() {
	var err error
	defer func() {
		close(t.keepaliveDone)
		if err != nil {
			t.Close(err)
		}
	}()
	p := &ping{data: [8]byte{}}
	// True iff a ping has been sent, and no data has been received since then.
	outstandingPing := false
	// Amount of time remaining before which we should receive an ACK for the
	// last sent ping.
	timeoutLeft := time.Duration(0)
	// Records the last value of t.lastRead before we go block on the timer.
	// This is required to check for read activity since then.
	prevNano := time.Now().UnixNano()
	timer := time.NewTimer(t.kp.Time)
	for {
		select {
		case <-timer.C:
			lastRead := atomic.LoadInt64(&t.lastRead)
			if lastRead > prevNano {
				// There has been read activity since the last time we were here.
				outstandingPing = false
				// Next timer should fire at kp.Time seconds from lastRead time.
				timer.Reset(time.Duration(lastRead) + t.kp.Time - time.Duration(time.Now().UnixNano()))
				prevNano = lastRead
				continue
			}
			if outstandingPing && timeoutLeft <= 0 {
				err = connectionErrorf(true, nil, "keepalive ping failed to receive ACK within timeout")
				return
			}
			t.mu.Lock()
			if t.state == closing {
				// If the transport is closing, we should exit from the
				// keepalive goroutine here. If not, we could have a race
				// between the call to Signal() from Close() and the call to
				// Wait() here, whereby the keepalive goroutine ends up
				// blocking on the condition variable which will never be
				// signalled again.
				t.mu.Unlock()
				return
			}
			if len(t.activeStreams) < 1 && !t.kp.PermitWithoutStream {
				// If a ping was sent out previously (because there were active
				// streams at that point) which wasn't acked and its timeout
				// hadn't fired, but we got here and are about to go dormant,
				// we should make sure that we unconditionally send a ping once
				// we awaken.
				outstandingPing = false
				t.kpDormant = true
				t.kpDormancyCond.Wait()
			}
			t.kpDormant = false
			t.mu.Unlock()

			// We get here either because we were dormant and a new stream was
			// created which unblocked the Wait() call, or because the
			// keepalive timer expired. In both cases, we need to send a ping.
			if !outstandingPing {
				if channelz.IsOn() {
					t.channelz.SocketMetrics.KeepAlivesSent.Add(1)
				}
				t.controlBuf.put(p)
				timeoutLeft = t.kp.Timeout
				outstandingPing = true
			}
			// The amount of time to sleep here is the minimum of kp.Time and
			// timeoutLeft. This will ensure that we wait only for kp.Time
			// before sending out the next ping (for cases where the ping is
			// acked).
			sleepDuration := min(t.kp.Time, timeoutLeft)
			timeoutLeft -= sleepDuration
			timer.Reset(sleepDuration)
		case <-t.ctx.Done():
			if !timer.Stop() {
				<-timer.C
			}
			return
		}
	}
}
```

`keepalive` 用 `outstandingPing` 与 `timeoutLeft` 跟踪探测：定时器到期若发现 `lastRead` 晚于上次记录，说明有读活动，取消未决标记并按最后活动时间重设定时器；若存在未决 ping 且超时已耗尽，返回失败错误交由 defer 关闭连接。若当前无活跃流且未设置 `PermitWithoutStream`，goroutine 进入 `kpDormancyCond.Wait()` 休眠，等新流创建时由 `initStream` 唤醒。发送 ping 后以 `min(kp.Time, timeoutLeft)` 作为下次等待时间；上下文取消时停止定时器退出。

### 25. 服务端握手、SETTINGS 与头部上限默认值

原文件 `internal/transport/http2_server.go` L151-216：
```go
func NewServerTransport(conn net.Conn, config *ServerConfig) (_ ServerTransport, err error) {
	var authInfo credentials.AuthInfo
	rawConn := conn
	if config.Credentials != nil {
		var err error
		conn, authInfo, err = config.Credentials.ServerHandshake(rawConn)
		if err != nil {
			// ErrConnDispatched means that the connection was dispatched away
			// from gRPC; those connections should be left open. io.EOF means
			// the connection was closed before handshaking completed, which can
			// happen naturally from probers. Return these errors directly.
			if err == credentials.ErrConnDispatched || err == io.EOF {
				return nil, err
			}
			return nil, connectionErrorf(false, err, "ServerHandshake(%q) failed: %v", rawConn.RemoteAddr(), err)
		}
	}
	writeBufSize := config.WriteBufferSize
	readBufSize := config.ReadBufferSize
	// The default header list size is moving from 16MB to 8KB. The 8KB limit
	// is only used if Enable8KBDefaultHeaderListSize is true; otherwise, the
	// old 16MB default is used. User-specified options always take precedence.
	maxHeaderListSize := defaultServerMaxHeaderListSize
	if envconfig.Enable8KBDefaultHeaderListSize {
		maxHeaderListSize = upcomingDefaultHeaderListSize
	}
	if config.MaxHeaderListSize != nil {
		maxHeaderListSize = *config.MaxHeaderListSize
	}
	framer := newFramer(conn, writeBufSize, readBufSize, config.SharedWriteBuffer, maxHeaderListSize, config.BufferPool)
	// Send initial settings as connection preface to client.
	isettings := []http2.Setting{{
		ID:  http2.SettingMaxFrameSize,
		Val: http2MaxFrameLen,
	}}
	if config.MaxStreams != math.MaxUint32 {
		isettings = append(isettings, http2.Setting{
			ID:  http2.SettingMaxConcurrentStreams,
			Val: config.MaxStreams,
		})
	}
	iwz := int32(initialWindowSize)
	if config.InitialWindowSize >= defaultWindowSize {
		iwz = config.InitialWindowSize
	}
	icwz := int32(initialWindowSize)
	if config.InitialConnWindowSize >= defaultWindowSize {
		icwz = config.InitialConnWindowSize
	}
	if iwz != defaultWindowSize {
		isettings = append(isettings, http2.Setting{
			ID:  http2.SettingInitialWindowSize,
			Val: uint32(iwz)})
	}
	if config.MaxHeaderListSize != nil {
		isettings = append(isettings, http2.Setting{
			ID:  http2.SettingMaxHeaderListSize,
			Val: *config.MaxHeaderListSize,
		})
	}
	if config.HeaderTableSize != nil {
		isettings = append(isettings, http2.Setting{
			ID:  http2.SettingHeaderTableSize,
			Val: *config.HeaderTableSize,
		})
	}
```

`NewServerTransport` 先执行 `ServerHandshake`，对 `ErrConnDispatched` 与 `io.EOF` 原样返回以区分连接被外部接管与健康探测关闭，其余握手失败包装为连接错误。头部列表默认上限与服务端一样为 16MB，实验开关开启时改为 8KB，显式配置优先。创建 framer 后发送初始 SETTINGS：始终声明 `MaxFrameSize=16384`；仅当 `MaxStreams != MaxUint32` 时发送 `MaxConcurrentStreams`；初始窗口不等于 65535 时发送 `InitialWindowSize`；配置了 `MaxHeaderListSize` 与 `HeaderTableSize` 时分别发送对应设置。后续代码会按连接窗口差值发送连接级 WINDOW_UPDATE 并应用 keepalive 默认值。

### 26. 服务端请求头校验与 early abort 路径

原文件 `internal/transport/http2_server.go` L448-505：
```go
		case ":method":
			httpMethod = hf.Value
		case ":path":
			s.method = hf.Value
		case "grpc-timeout":
			timeoutSet = true
			var err error
			if timeout, err = decodeTimeout(hf.Value); err != nil {
				headerError = status.Newf(codes.Internal, "malformed grpc-timeout: %v", err)
			}
		// "Transports must consider requests containing the Connection header
		// as malformed." - A41
		case "connection":
			if t.logger.V(logLevel) {
				t.logger.Infof("Received a HEADERS frame with a :connection header which makes the request malformed, as per the HTTP/2 spec")
			}
			protocolError = true
		default:
			if isReservedHeader(hf.Name) && !isWhitelistedHeader(hf.Name) {
				break
			}
			v, err := decodeMetadataHeader(hf.Name, hf.Value)
			if err != nil {
				headerError = status.Newf(codes.Internal, "malformed binary metadata %q in header %q: %v", hf.Value, hf.Name, err)
				t.logger.Warningf("Failed to decode metadata header (%q, %q): %v", hf.Name, hf.Value, err)
				break
			}
			mdata[hf.Name] = append(mdata[hf.Name], v)
		}
	}

	// "If multiple Host headers or multiple :authority headers are present, the
	// request must be rejected with an HTTP status code 400 as required by Host
	// validation in RFC 7230 §5.4, gRPC status code INTERNAL, or RST_STREAM
	// with HTTP/2 error code PROTOCOL_ERROR." - A41. Since this is a HTTP/2
	// error, this takes precedence over a client not speaking gRPC.
	if len(mdata[":authority"]) > 1 || len(mdata["host"]) > 1 {
		errMsg := fmt.Sprintf("num values of :authority: %v, num values of host: %v, both must only have 1 value as per HTTP/2 spec", len(mdata[":authority"]), len(mdata["host"]))
		if t.logger.V(logLevel) {
			t.logger.Infof("Aborting the stream early: %v", errMsg)
		}
		t.writeEarlyAbort(streamID, s.contentSubtype, status.New(codes.Internal, errMsg), http.StatusBadRequest, !frame.StreamEnded())
		return nil
	}

	if protocolError {
		t.controlBuf.put(&cleanupStream{
			streamID: streamID,
			rst:      true,
			rstCode:  http2.ErrCodeProtocol,
			onWrite:  func() {},
		})
		return nil
	}
	if !isGRPC {
		t.writeEarlyAbort(streamID, s.contentSubtype, status.Newf(codes.InvalidArgument, "invalid gRPC request content-type %q", contentType), http.StatusUnsupportedMediaType, !frame.StreamEnded())
		return nil
	}
```

服务端 `operateHeaders` 在字段遍历中记录 `:method`、`:path`、`grpc-timeout`、`grpc-encoding` 与客户端声明的压缩器；若出现 `connection` 头则按 HTTP/2 规范把请求判为 malformed，置 `protocolError`。普通字段先经 `isReservedHeader` 过滤，`-bin` 值解码失败写入 `headerError`。遍历后先检查 `:authority` 或 `host` 多值，超过 1 个立即以 HTTP 400 + gRPC `Internal` 发起 early abort；接着 `protocolError` 发送 RST `PROTOCOL_ERROR`；非 gRPC `content-type` 返回 HTTP 415 + `InvalidArgument`；解析类 `headerError` 返回 HTTP 400。

### 27. 服务端 PING 与 ping strike 处置

原文件 `internal/transport/http2_server.go` L893-940：
```go
func (t *http2Server) handlePing(f *http2.PingFrame) {
	if f.IsAck() {
		if f.Data == goAwayPing.data && t.drainEvent != nil {
			t.drainEvent.Fire()
			return
		}
		// Maybe it's a BDP ping.
		if t.bdpEst != nil {
			t.bdpEst.calculate(f.Data)
		}
		return
	}
	pingAck := &ping{ack: true}
	copy(pingAck.data[:], f.Data[:])
	t.controlBuf.put(pingAck)

	now := time.Now()
	defer func() {
		t.lastPingAt = now
	}()
	// A reset ping strikes means that we don't need to check for policy
	// violation for this ping and the pingStrikes counter should be set
	// to 0.
	if atomic.CompareAndSwapUint32(&t.resetPingStrikes, 1, 0) {
		t.pingStrikes = 0
		return
	}
	t.mu.Lock()
	ns := len(t.activeStreams)
	t.mu.Unlock()
	if ns < 1 && !t.kep.PermitWithoutStream {
		// Keepalive shouldn't be active thus, this new ping should
		// have come after at least defaultPingTimeout.
		if t.lastPingAt.Add(defaultPingTimeout).After(now) {
			t.pingStrikes++
		}
	} else {
		// Check if keepalive policy is respected.
		if t.lastPingAt.Add(t.kep.MinTime).After(now) {
			t.pingStrikes++
		}
	}

	if t.pingStrikes > maxPingStrikes {
		// Send goaway and close the connection.
		t.controlBuf.put(&goAway{code: http2.ErrCodeEnhanceYourCalm, debugData: []byte("too_many_pings"), closeConn: errors.New("got too many pings from the client")})
	}
}
```

收到 PING 时，ACK 帧先检查是否为 goAwayPing 的确认并触发 `drainEvent`，否则交给 BDP 估计器，然后返回。非 ACK 帧会复制载荷入队 ACK，随后更新 `lastPingAt`；若 `resetPingStrikes` 被交换为 1，则清零计数并跳过本次判定。无活跃流且策略不允许无流 ping 时，使用 `defaultPingTimeout`（2 小时）窗口统计违规；否则按 `kep.MinTime` 统计。`pingStrikes` 超过 `maxPingStrikes`（2）后，向控制队列放入 `ENHANCE_YOUR_CALM`、调试信息 `too_many_pings` 且带 `closeConn` 的 GOAWAY，最终关闭连接。

### 28. 服务端 early abort 的头部组装与超限降级

原文件 `internal/transport/http2_server.go` L985-1016：
```go
func (t *http2Server) writeEarlyAbort(streamID uint32, contentSubtype string, stat *status.Status, httpStatus uint32, rst bool) {
	hf := []hpack.HeaderField{
		{Name: ":status", Value: strconv.Itoa(int(httpStatus))},
		{Name: "content-type", Value: grpcutil.ContentType(contentSubtype)},
		{Name: "grpc-status", Value: strconv.Itoa(int(stat.Code()))},
		{Name: "grpc-message", Value: encodeGrpcMessage(stat.Message())},
	}
	if p := istatus.RawStatusProto(stat); len(p.GetDetails()) > 0 {
		stBytes, err := proto.Marshal(p)
		if err != nil {
			t.logger.Errorf("Failed to marshal rpc status: %s, error: %v", pretty.ToJSON(p), err)
		}
		if err == nil {
			hf = append(hf, hpack.HeaderField{Name: grpcStatusDetailsBinHeader, Value: encodeBinHeader(stBytes)})
		}
	}
	success, _ := t.controlBuf.executeAndPut(func() bool {
		return t.checkForHeaderListSize(hf)
	}, &earlyAbortStream{
		streamID: streamID,
		rst:      rst,
		hf:       hf,
	})
	if !success {
		t.controlBuf.put(&cleanupStream{
			streamID: streamID,
			rst:      true,
			rstCode:  http2.ErrCodeInternal,
			onWrite:  func() {},
		})
	}
}
```

`writeEarlyAbort` 在尚未进入正常流处理前构造拒绝响应：固定包含 `:status`、`content-type`、`grpc-status` 与经百分号编码的 `grpc-message`；若状态带 details 则序列化后追加 `grpc-status-details-bin`。随后通过 `controlBuf.executeAndPut` 在入队前用 `checkForHeaderListSize` 校验响应头总量，成功则排入 `earlyAbortStream`（由 `rst` 决定是否随后发送 RST_STREAM）；若头部列表超过对端上限导致校验失败，则降级排入带 `RST_STREAM` 与 `ErrCodeInternal` 的 `cleanupStream`，不再尝试发送超限的 HEADERS。`checkForHeaderListSize` 还会在 8KB 实验默认值未启用时对超过 8KB 的头部打印未来默认限制警告。

## 静态观察与未执行声明

本组节选展示了传输层的四类硬边界：帧与头部大小（16384 字节帧上限、默认 16MB 且实验向 8KB 迁移的头部列表上限）、流控与写配额（`inFlow` 超限错误、`limit/4` 窗口更新阈值、`writeQuota` 与 `sendQuota` 双重约束）、对端可控控制帧的队列节流（`isTransportResponseFrame`、`throttleWithTimeout` 与超时断连），以及 keepalive/PING 的误用防护（客户端休眠条件、服务端 `maxPingStrikes` 与 GOAWAY `ENHANCE_YOUR_CALM`）。所有行为、错误码与默认值均为固定提交源码的静态阅读结果，未安装、未编译、未执行、未运行、未实测；实际触发点、平台差异与并发时序后果需在隔离环境另行验证。
