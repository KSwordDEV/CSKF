# 拆解注释 03：拦截器链、流式 RPC 与服务端边界

本篇围绕 grpc-go `v1.86.0` 的客户端/服务端拦截器签名与链式装配、流式 RPC 生命周期、服务端方法分派与错误落盘，从 6 个文件节选 28 处原文并逐段说明。所有行号均对应固定提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`（标签 `v1.86.0`）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 grpc-go、Go 工具链、protoc、测试、服务或任何载荷，结论未执行、未实测。

### 1. 一元客户端拦截器与 UnaryInvoker 签名

原文件 `interceptor.go` L26-44：
```go
type UnaryInvoker func(ctx context.Context, method string, req, reply any, cc *ClientConn, opts ...CallOption) error

// UnaryClientInterceptor intercepts the execution of a unary RPC on the client.
// Unary interceptors can be specified as a DialOption, using
// WithUnaryInterceptor() or WithChainUnaryInterceptor(), when creating a
// ClientConn. When a unary interceptor(s) is set on a ClientConn, gRPC
// delegates all unary RPC invocations to the interceptor, and it is the
// responsibility of the interceptor to call invoker to complete the processing
// of the RPC.
//
// method is the RPC name. req and reply are the corresponding request and
// response messages. cc is the ClientConn on which the RPC was invoked. invoker
// is the handler to complete the RPC and it is the responsibility of the
// interceptor to call it. opts contain all applicable call options, including
// defaults from the ClientConn as well as per-call options.
//
// The returned error must be compatible with the status package.
type UnaryClientInterceptor func(ctx context.Context, method string, req, reply any, cc *ClientConn, invoker UnaryInvoker, opts ...CallOption) error

```

`UnaryInvoker` 是拦截器内部用于真正完成 RPC 的调用函数；`UnaryClientInterceptor` 接收上下文、方法名、请求与响应对象、`ClientConn`、`invoker` 与全部 `CallOption`。注释明确：一旦设置了拦截器，gRPC 把所有一元调用委托给它，拦截器有责任调用 `invoker` 才能完成 RPC；`opts` 已包含通道默认选项与本次调用选项；返回错误必须与 `status` 包兼容。这意味着拦截器可以短路调用、替换参数或伪造响应，也可以不调用 `invoker`，安全审计必须把拦截器视为可信边界的一部分。

### 2. 流式客户端拦截器与 Streamer 签名

原文件 `interceptor.go` L46-64：
```go
type Streamer func(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, opts ...CallOption) (ClientStream, error)

// StreamClientInterceptor intercepts the creation of a ClientStream. Stream
// interceptors can be specified as a DialOption, using WithStreamInterceptor()
// or WithChainStreamInterceptor(), when creating a ClientConn. When a stream
// interceptor(s) is set on the ClientConn, gRPC delegates all stream creations
// to the interceptor, and it is the responsibility of the interceptor to call
// streamer.
//
// desc contains a description of the stream. cc is the ClientConn on which the
// RPC was invoked. streamer is the handler to create a ClientStream and it is
// the responsibility of the interceptor to call it. opts contain all applicable
// call options, including defaults from the ClientConn as well as per-call
// options.
//
// StreamClientInterceptor may return a custom ClientStream to intercept all I/O
// operations. The returned error must be compatible with the status package.
type StreamClientInterceptor func(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, streamer Streamer, opts ...CallOption) (ClientStream, error)

```

`Streamer` 负责创建 `ClientStream`；`StreamClientInterceptor` 接收流描述 `desc`、`ClientConn`、方法名、`streamer` 与调用选项。注释说明拦截器负责调用 `streamer`，并且可以返回自定义 `ClientStream` 来包装后续所有 I/O 操作；返回错误同样必须兼容 `status` 包。与一元拦截不同，流式拦截返回的包装流可以在 `SendMsg`/`RecvMsg`/`CloseSend` 上逐次观察和修改数据，因此更容易引入隐式转换或泄漏。

### 3. 服务端一元与流式拦截器及错误约定

原文件 `interceptor.go` L67-108：
```go
type UnaryServerInfo struct {
	// Server is the service implementation the user provides. This is read-only.
	Server any
	// FullMethod is the full RPC method string, i.e., /package.service/method.
	FullMethod string
}

// UnaryHandler defines the handler invoked by UnaryServerInterceptor to complete the normal
// execution of a unary RPC.
//
// If a UnaryHandler returns an error, it should either be produced by the
// status package, or be one of the context errors. Otherwise, gRPC will use
// codes.Unknown as the status code and err.Error() as the status message of the
// RPC.
type UnaryHandler func(ctx context.Context, req any) (any, error)

// UnaryServerInterceptor provides a hook to intercept the execution of a unary RPC on the server. info
// contains all the information of this RPC the interceptor can operate on. And handler is the wrapper
// of the service method implementation. It is the responsibility of the interceptor to invoke handler
// to complete the RPC.
type UnaryServerInterceptor func(ctx context.Context, req any, info *UnaryServerInfo, handler UnaryHandler) (resp any, err error)

// StreamServerInfo consists of various information about a streaming RPC on
// server side. All per-rpc information may be mutated by the interceptor.
type StreamServerInfo struct {
	// FullMethod is the full RPC method string, i.e., /package.service/method.
	FullMethod string
	// IsClientStream indicates whether the RPC is a client streaming RPC.
	IsClientStream bool
	// IsServerStream indicates whether the RPC is a server streaming RPC.
	IsServerStream bool
}

// StreamServerInterceptor provides a hook to intercept the execution of a
// streaming RPC on the server.
//
// srv is the service implementation on which the RPC was invoked, and needs to
// be passed to handler, and not used otherwise. ss is the server side of the
// stream. info contains all the information of this RPC the interceptor can
// operate on. And handler is the service method implementation. It is the
// responsibility of the interceptor to invoke handler to complete the RPC.
type StreamServerInterceptor func(srv any, ss ServerStream, info *StreamServerInfo, handler StreamHandler) error
```

`UnaryServerInfo` 暴露只读服务实现与完整方法名；`UnaryHandler` 的注释要求 handler 错误应由 `status` 包产生或为上下文错误，否则 gRPC 使用 `codes.Unknown` 与 `err.Error()`。`UnaryServerInterceptor` 负责调用 `handler` 完成 RPC。`StreamServerInfo` 提供完整方法名和是否客户端流/服务端流；`StreamServerInterceptor` 的 `srv` 必须传给 `handler` 而不应另行使用，`ss` 为服务端流对象。两个服务端拦截器同样可以短路、包装或篡改错误码与元数据。

### 4. 客户端拦截器选项与链顺序

原文件 `dialoptions.go` L586-622：
```go
// WithUnaryInterceptor returns a DialOption that specifies the interceptor for
// unary RPCs.
func WithUnaryInterceptor(f UnaryClientInterceptor) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.unaryInt = f
	})
}

// WithChainUnaryInterceptor returns a DialOption that specifies the chained
// interceptor for unary RPCs. The first interceptor will be the outer most,
// while the last interceptor will be the inner most wrapper around the real call.
// All interceptors added by this method will be chained, and the interceptor
// defined by WithUnaryInterceptor will always be prepended to the chain.
func WithChainUnaryInterceptor(interceptors ...UnaryClientInterceptor) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.chainUnaryInts = append(o.chainUnaryInts, interceptors...)
	})
}

// WithStreamInterceptor returns a DialOption that specifies the interceptor for
// streaming RPCs.
func WithStreamInterceptor(f StreamClientInterceptor) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.streamInt = f
	})
}

// WithChainStreamInterceptor returns a DialOption that specifies the chained
// interceptor for streaming RPCs. The first interceptor will be the outer most,
// while the last interceptor will be the inner most wrapper around the real call.
// All interceptors added by this method will be chained, and the interceptor
// defined by WithStreamInterceptor will always be prepended to the chain.
func WithChainStreamInterceptor(interceptors ...StreamClientInterceptor) DialOption {
	return newFuncDialOption(func(o *dialOptions) {
		o.chainStreamInts = append(o.chainStreamInts, interceptors...)
	})
}
```

`WithUnaryInterceptor` 与 `WithStreamInterceptor` 分别保存单个 `unaryInt`/`streamInt` 字段；若多次调用，后者覆盖前者。`WithChainUnaryInterceptor` 把多个拦截器追加到 `chainUnaryInts`，注释明确第一个拦截器是最外层、最后一个是贴近真实调用的内层；`WithUnaryInterceptor` 定义的拦截器总是被前置到链头。`WithChainStreamInterceptor` 对流拦截器采用相同规则。这些注释与 `clientconn.go` 中实际的前置逻辑一致。

### 5. 客户端默认消息大小与缓冲区常量

原文件 `clientconn.go` L138-144：
```go
const (
	defaultClientMaxReceiveMessageSize = 1024 * 1024 * 4
	defaultClientMaxSendMessageSize    = math.MaxInt32
	// http2IOBufSize specifies the buffer size for sending frames.
	defaultWriteBufSize = 32 * 1024
	defaultReadBufSize  = 32 * 1024
)
```

客户端默认最大接收消息为 `1024*1024*4`（4MB），默认最大发送消息为 `math.MaxInt32`，默认读写缓冲均为 `32*1024`。这些常量在后续流创建时与 service config、CallOption 一起由 `getMaxSize` 合并，取更严格者；默认 4MB 接收上限只作用于客户端，服务端另有同值常量但两端的配置彼此独立。

### 6. 客户端传输凭证配置的一致性校验

原文件 `clientconn.go` L480-502：
```go
func (cc *ClientConn) validateTransportCredentials() error {
	if cc.dopts.copts.TransportCredentials == nil && cc.dopts.copts.CredsBundle == nil {
		return errNoTransportSecurity
	}
	if cc.dopts.copts.TransportCredentials != nil && cc.dopts.copts.CredsBundle != nil {
		return errTransportCredsAndBundle
	}
	if cc.dopts.copts.CredsBundle != nil && cc.dopts.copts.CredsBundle.TransportCredentials() == nil {
		return errNoTransportCredsInBundle
	}
	transportCreds := cc.dopts.copts.TransportCredentials
	if transportCreds == nil {
		transportCreds = cc.dopts.copts.CredsBundle.TransportCredentials()
	}
	if transportCreds.Info().SecurityProtocol == "insecure" {
		for _, cd := range cc.dopts.copts.PerRPCCredentials {
			if cd.RequireTransportSecurity() {
				return errTransportCredentialsMissing
			}
		}
	}
	return nil
}
```

`validateTransportCredentials` 要求 `TransportCredentials` 与 `CredsBundle` 至少设置一个，且二者不能同时设置；使用 Bundle 时其 `TransportCredentials()` 不能为 nil。若最终凭证的 `SecurityProtocol` 为 `insecure`，会遍历全部每 RPC 凭证，只要其中任何一个 `RequireTransportSecurity()` 为真就返回 `errTransportCredentialsMissing`，阻止在明文连接上发送要求传输安全的令牌。该校验发生在连接建立前，是凭证降级的第一道静态门禁。

### 7. 一元客户端拦截器链的构造与递归

原文件 `clientconn.go` L517-546：
```go
// chainUnaryClientInterceptors chains all unary client interceptors into one.
func chainUnaryClientInterceptors(cc *ClientConn) {
	interceptors := cc.dopts.chainUnaryInts
	// Prepend dopts.unaryInt to the chaining interceptors if it exists, since unaryInt will
	// be executed before any other chained interceptors.
	if cc.dopts.unaryInt != nil {
		interceptors = append([]UnaryClientInterceptor{cc.dopts.unaryInt}, interceptors...)
	}
	var chainedInt UnaryClientInterceptor
	if len(interceptors) == 0 {
		chainedInt = nil
	} else if len(interceptors) == 1 {
		chainedInt = interceptors[0]
	} else {
		chainedInt = func(ctx context.Context, method string, req, reply any, cc *ClientConn, invoker UnaryInvoker, opts ...CallOption) error {
			return interceptors[0](ctx, method, req, reply, cc, getChainUnaryInvoker(interceptors, 0, invoker), opts...)
		}
	}
	cc.dopts.unaryInt = chainedInt
}

// getChainUnaryInvoker recursively generate the chained unary invoker.
func getChainUnaryInvoker(interceptors []UnaryClientInterceptor, curr int, finalInvoker UnaryInvoker) UnaryInvoker {
	if curr == len(interceptors)-1 {
		return finalInvoker
	}
	return func(ctx context.Context, method string, req, reply any, cc *ClientConn, opts ...CallOption) error {
		return interceptors[curr+1](ctx, method, req, reply, cc, getChainUnaryInvoker(interceptors, curr+1, finalInvoker), opts...)
	}
}
```

`chainUnaryClientInterceptors` 先复制 `chainUnaryInts`，若旧的单拦截器 `unaryInt` 非空则前置到切片头部；零个拦截器时置 nil，一个时直接使用，多个时构造闭包调用 `interceptors[0]` 并把 `getChainUnaryInvoker(interceptors, 0, invoker)` 作为下一层。`getChainUnaryInvoker` 在 `curr == len-1` 时返回最终 `invoker`，否则返回递归调用 `interceptors[curr+1]` 的闭包。因此实际调用顺序是从索引 0 的外层逐层向内，最后到达真实 RPC。

### 8. 流式客户端拦截器链的构造与递归

原文件 `clientconn.go` L548-577：
```go
// chainStreamClientInterceptors chains all stream client interceptors into one.
func chainStreamClientInterceptors(cc *ClientConn) {
	interceptors := cc.dopts.chainStreamInts
	// Prepend dopts.streamInt to the chaining interceptors if it exists, since streamInt will
	// be executed before any other chained interceptors.
	if cc.dopts.streamInt != nil {
		interceptors = append([]StreamClientInterceptor{cc.dopts.streamInt}, interceptors...)
	}
	var chainedInt StreamClientInterceptor
	if len(interceptors) == 0 {
		chainedInt = nil
	} else if len(interceptors) == 1 {
		chainedInt = interceptors[0]
	} else {
		chainedInt = func(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, streamer Streamer, opts ...CallOption) (ClientStream, error) {
			return interceptors[0](ctx, desc, cc, method, getChainStreamer(interceptors, 0, streamer), opts...)
		}
	}
	cc.dopts.streamInt = chainedInt
}

// getChainStreamer recursively generate the chained client stream constructor.
func getChainStreamer(interceptors []StreamClientInterceptor, curr int, finalStreamer Streamer) Streamer {
	if curr == len(interceptors)-1 {
		return finalStreamer
	}
	return func(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, opts ...CallOption) (ClientStream, error) {
		return interceptors[curr+1](ctx, desc, cc, method, getChainStreamer(interceptors, curr+1, finalStreamer), opts...)
	}
}
```

流式链与一元链同构：`chainStreamClientInterceptors` 把 `streamInt` 前置到 `chainStreamInts`，根据数量选择 nil、单元素或多元素闭包；多元素时外层闭包调用 `interceptors[0]` 并传入 `getChainStreamer(interceptors, 0, streamer)`。`getChainStreamer` 递归到最后一个拦截器时返回最终 `streamer`，否则把 `interceptors[curr+1]` 包进 `Streamer`。这保证多个流拦截器的进入顺序与配置顺序一致，而它们在 `streamer` 返回后的清理逻辑按相反顺序展开。

### 9. 服务端默认选项与并发/缓冲参数

原文件 `server.go` L155-199：
```go
type serverOptions struct {
	creds                 credentials.TransportCredentials
	codec                 baseCodec
	cp                    Compressor
	dc                    Decompressor
	unaryInt              UnaryServerInterceptor
	streamInt             StreamServerInterceptor
	chainUnaryInts        []UnaryServerInterceptor
	chainStreamInts       []StreamServerInterceptor
	binaryLogger          binarylog.Logger
	inTapHandle           tap.ServerInHandle
	statsHandlers         []stats.Handler
	maxConcurrentStreams  uint32
	maxReceiveMessageSize int
	maxSendMessageSize    int
	unknownStreamDesc     *StreamDesc
	keepaliveParams       keepalive.ServerParameters
	keepalivePolicy       keepalive.EnforcementPolicy
	initialWindowSize     int32
	initialConnWindowSize int32
	writeBufferSize       int
	readBufferSize        int
	sharedWriteBuffer     bool
	connectionTimeout     time.Duration
	maxHeaderListSize     *uint32
	headerTableSize       *uint32
	numServerWorkers      uint32
	bufferPool            mem.BufferPool
	waitForHandlers       bool
	staticWindowSize      bool
	streamWrapper         func(ServerStream) (ServerStream, error)
}

func defaultServerOptions() serverOptions {
	return serverOptions{
		maxConcurrentStreams:  math.MaxUint32,
		maxReceiveMessageSize: defaultServerMaxReceiveMessageSize,
		maxSendMessageSize:    defaultServerMaxSendMessageSize,
		connectionTimeout:     120 * time.Second,
		writeBufferSize:       defaultWriteBufSize,
		sharedWriteBuffer:     true,
		readBufferSize:        defaultReadBufSize,
		bufferPool:            mem.DefaultBufferPool(),
	}
}
```

`serverOptions` 汇总凭证、编解码器、压缩器、单/链式拦截器、二进制日志、tap、统计处理器、并发流上限、收发最大消息、keepalive、窗口、缓冲、连接超时、头部列表/表大小、工作协程数、缓冲池与 xDS 流包装器等字段。`defaultServerOptions` 把 `maxConcurrentStreams` 设为 `math.MaxUint32`、收发最大消息设为 4MB 与 `math.MaxInt32`、连接超时设为 120 秒、读写缓冲 32KB、共享写缓冲为 true，并初始化默认缓冲池。未显式设置的字段保持零值，由下层在使用时解释或维持默认行为。

### 10. 服务注册的反射检查与生命周期限制

原文件 `server.go` L781-821：
```go
func (s *Server) RegisterService(sd *ServiceDesc, ss any) {
	if ss != nil {
		ht := reflect.TypeOf(sd.HandlerType).Elem()
		st := reflect.TypeOf(ss)
		if !st.Implements(ht) {
			logger.Fatalf("grpc: Server.RegisterService found the handler of type %v that does not satisfy %v", st, ht)
		}
	}
	s.register(sd, ss)
}

func (s *Server) register(sd *ServiceDesc, ss any) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.printf("RegisterService(%q)", sd.ServiceName)
	if s.serve {
		logger.Fatalf("grpc: Server.RegisterService after Server.Serve for %q", sd.ServiceName)
	}
	if _, ok := s.services[sd.ServiceName]; ok {
		logger.Fatalf("grpc: Server.RegisterService found duplicate service registration for %q", sd.ServiceName)
	}
	info := &serviceInfo{
		serviceImpl: ss,
		streams:     make(map[string]*StreamDesc),
		mdata:       sd.Metadata,
	}
	for i := range sd.Streams {
		d := &sd.Streams[i]
		info.streams[d.StreamName] = d
	}
	for i := range sd.Methods {
		d := &sd.Methods[i]
		info.streams[d.MethodName] = &StreamDesc{
			StreamName:    d.MethodName,
			Handler:       s.wrapUnaryHandler(d),
			ServerStreams: false,
			ClientStreams: false,
		}
	}
	s.services[sd.ServiceName] = info
}
```

`RegisterService` 在 `ss` 非 nil 时用反射确认实现类型实现 `sd.HandlerType` 的接口，失败直接调用 `logger.Fatalf` 终止进程。`register` 在持锁后打印服务名、拒绝在 `Serve` 之后注册、拒绝重复服务名，两种情况同样走 `Fatalf`。随后建立 `serviceInfo`，遍历 `sd.Streams` 原样存入方法描述，遍历 `sd.Methods` 时为每个一元方法包装成 `StreamDesc` 并调用 `wrapUnaryHandler`，因此一元与流式方法最终都进入统一的 `StreamHandler` 处理路径。

### 11. 服务端一元拦截器链的构造

原文件 `server.go` L1210-1243：
```go
func chainUnaryServerInterceptors(s *Server) {
	// Prepend opts.unaryInt to the chaining interceptors if it exists, since unaryInt will
	// be executed before any other chained interceptors.
	interceptors := s.opts.chainUnaryInts
	if s.opts.unaryInt != nil {
		interceptors = append([]UnaryServerInterceptor{s.opts.unaryInt}, s.opts.chainUnaryInts...)
	}

	var chainedInt UnaryServerInterceptor
	if len(interceptors) == 0 {
		chainedInt = nil
	} else if len(interceptors) == 1 {
		chainedInt = interceptors[0]
	} else {
		chainedInt = chainUnaryInterceptors(interceptors)
	}

	s.opts.unaryInt = chainedInt
}

func chainUnaryInterceptors(interceptors []UnaryServerInterceptor) UnaryServerInterceptor {
	return func(ctx context.Context, req any, info *UnaryServerInfo, handler UnaryHandler) (any, error) {
		return interceptors[0](ctx, req, info, getChainUnaryHandler(interceptors, 0, info, handler))
	}
}

func getChainUnaryHandler(interceptors []UnaryServerInterceptor, curr int, info *UnaryServerInfo, finalHandler UnaryHandler) UnaryHandler {
	if curr == len(interceptors)-1 {
		return finalHandler
	}
	return func(ctx context.Context, req any) (any, error) {
		return interceptors[curr+1](ctx, req, info, getChainUnaryHandler(interceptors, curr+1, info, finalHandler))
	}
}
```

`chainUnaryServerInterceptors` 把 `opts.unaryInt` 前置到 `chainUnaryInts`，按数量得到 nil、单拦截器或调用 `chainUnaryInterceptors` 的结果，并写回 `s.opts.unaryInt`。`chainUnaryInterceptors` 调用首个拦截器并传入 `getChainUnaryHandler(interceptors, 0, info, handler)`；递归函数在最后一项时返回最终 `handler`，否则返回调用下一项拦截器的闭包。`info` 在所有层之间共享同一个指针，拦截器对 `info` 的修改会被内层和后续处理看到。

### 12. 服务端流式拦截器链的构造

原文件 `server.go` L1245-1279：
```go
// chainStreamServerInterceptors chains all stream server interceptors into one.
func chainStreamServerInterceptors(s *Server) {
	// Prepend opts.streamInt to the chaining interceptors if it exists, since streamInt will
	// be executed before any other chained interceptors.
	interceptors := s.opts.chainStreamInts
	if s.opts.streamInt != nil {
		interceptors = append([]StreamServerInterceptor{s.opts.streamInt}, s.opts.chainStreamInts...)
	}

	var chainedInt StreamServerInterceptor
	if len(interceptors) == 0 {
		chainedInt = nil
	} else if len(interceptors) == 1 {
		chainedInt = interceptors[0]
	} else {
		chainedInt = chainStreamInterceptors(interceptors)
	}

	s.opts.streamInt = chainedInt
}

func chainStreamInterceptors(interceptors []StreamServerInterceptor) StreamServerInterceptor {
	return func(srv any, ss ServerStream, info *StreamServerInfo, handler StreamHandler) error {
		return interceptors[0](srv, ss, info, getChainStreamHandler(interceptors, 0, info, handler))
	}
}

func getChainStreamHandler(interceptors []StreamServerInterceptor, curr int, info *StreamServerInfo, finalHandler StreamHandler) StreamHandler {
	if curr == len(interceptors)-1 {
		return finalHandler
	}
	return func(srv any, stream ServerStream) error {
		return interceptors[curr+1](srv, stream, info, getChainStreamHandler(interceptors, curr+1, info, finalHandler))
	}
}
```

`chainStreamServerInterceptors` 对 `streamInt` 与 `chainStreamInts` 执行同样的前置和合并；`chainStreamInterceptors` 以 `interceptors[0]` 包裹递归生成的 `StreamHandler`，`getChainStreamHandler` 在末项返回最终 handler。与一元链相同，`info` 与 `srv` 在所有层间共享；每一层都拿到的是调用下一层的函数，因此任一拦截器不调用 `handler` 即可阻断 RPC。

### 13. 一元方法描述向流式处理器的适配

原文件 `server.go` L1281-1293：
```go
// wrapUnaryHandler converts a standard Unary Method Descriptor into a
// StreamHandler, allowing Unary RPCs to be processed via the same unified
// pipeline as Streaming RPCs.
func (s *Server) wrapUnaryHandler(md *MethodDesc) StreamHandler {
	return func(srv any, stream ServerStream) error {
		df := func(v any) error { return stream.RecvMsg(v) }
		reply, err := md.Handler(srv, stream.Context(), df, s.opts.unaryInt)
		if err != nil {
			return err
		}
		return stream.SendMsg(reply)
	}
}
```

`wrapUnaryHandler` 接收一元 `MethodDesc`，返回一个 `StreamHandler`：构造读取函数 `df` 直接调用 `stream.RecvMsg(v)`；调用 `md.Handler(srv, stream.Context(), df, s.opts.unaryInt)`，把一元拦截器链作为第四个参数传入；成功后用 `stream.SendMsg(reply)` 回写响应。若 handler 返回错误则直接返回，由上层 `processRPC` 统一转换状态并发送。这解释了为什么服务端一元 RPC 在传输层看来仍是一条流。

### 14. processRPC 中流包装与一元/流式分派

原文件 `server.go` L1441-1462：
```go
	if appErr == nil {
		if trInfo != nil {
			trInfo.tr.LazyLog(&trInfo.firstLine, false)
		}
		var server any
		if info != nil {
			server = info.serviceImpl
		}
		if s.opts.streamInt == nil || (!sd.ClientStreams && !sd.ServerStreams) {
			// If there is no stream interceptor, or if this is a unary RPC, call
			// the handler directly. The wrapped unary handler will call the unary
			// interceptor if it exists.
			appErr = sd.Handler(server, wrappedStream)
		} else {
			info := &StreamServerInfo{
				FullMethod:     stream.Method(),
				IsClientStream: sd.ClientStreams,
				IsServerStream: sd.ServerStreams,
			}
			appErr = s.opts.streamInt(server, wrappedStream, info, sd.Handler)
		}
	}
```

在 `processRPC` 中，若 xDS 流包装器把 `appErr` 置空，先记录 trace 首行并取服务实现 `server`。当 `opts.streamInt` 为 nil 或者方法是纯一元（`ClientStreams` 与 `ServerStreams` 均为 false）时，直接调用 `sd.Handler(server, wrappedStream)`；对于一元方法，`sd.Handler` 就是 `wrapUnaryHandler` 返回的适配器，它会再调用 `unaryInt`。其他流式方法则构造 `StreamServerInfo` 并调用 `s.opts.streamInt(server, wrappedStream, info, sd.Handler)`。因此一元服务端拦截器与流式拦截器不会同时套在同一个一元 RPC 上。

### 15. 服务端应用错误到 gRPC 状态的转换与写回

原文件 `server.go` L1463-1501：
```go
	if appErr != nil {
		appStatus, ok := status.FromError(appErr)
		if !ok {
			// Convert non-status application error to a status error with code
			// Unknown, but handle context errors specifically.
			appStatus = status.FromContextError(appErr)
			appErr = appStatus.Err()
		}
		if trInfo != nil {
			ss.mu.Lock()
			ss.trInfo.tr.LazyLog(stringer(appStatus.Message()), true)
			ss.trInfo.tr.SetError()
			ss.mu.Unlock()
		}
		if len(ss.binlogs) != 0 {
			if !ss.serverHeaderBinlogged {
				if h, _ := ss.s.Header(); h.Len() > 0 {
					sh := &binarylog.ServerHeader{
						Header: h,
					}
					ss.serverHeaderBinlogged = true
					for _, binlog := range ss.binlogs {
						binlog.Log(ctx, sh)
					}
				}
			}
			st := &binarylog.ServerTrailer{
				Trailer: ss.s.Trailer(),
				Err:     appErr,
			}
			for _, binlog := range ss.binlogs {
				binlog.Log(ctx, st)
			}
		}
		if err := ss.s.WriteStatus(appStatus); err != nil {
			channelz.Warningf(logger, s.channelz, "grpc: Server.processRPC failed to write status: %v", err)
		}
		return appErr
	}
```

`processRPC` 在 handler 或流拦截器返回 `appErr` 时先调用 `status.FromError`；若 ok 为 false，则用 `status.FromContextError(appErr)` 把上下文错误映射为 `DeadlineExceeded`/`Canceled`，其他错误映射为 `Unknown`，并以 `appStatus.Err()` 作为最终错误。随后记录 trace、在启用二进制日志时补齐未发送的 ServerHeader 并记录 ServerTrailer，最后调用 `ss.s.WriteStatus(appStatus)`；写状态失败只记警告。若没有应用错误，则记录 OK trace、写 ServerTrailer 并用 `WriteStatus(statusOK)` 结束流。错误路径的正文被强制二元组转换，普通 Go 错误不会绕过状态语义。

### 16. 畸形方法名的 Unimplemented 返回

原文件 `server.go` L1522-1538：
```go
func (s *Server) handleMalformedMethodName(stream *transport.ServerStream, ti *traceInfo) {
	if ti != nil {
		ti.tr.LazyLog(&fmtStringer{"Malformed method name %q", []any{stream.Method()}}, true)
		ti.tr.SetError()
	}
	errDesc := fmt.Sprintf("malformed method name: %q", stream.Method())
	if err := stream.WriteStatus(status.New(codes.Unimplemented, errDesc)); err != nil {
		if ti != nil {
			ti.tr.LazyLog(&fmtStringer{"%v", []any{err}}, true)
			ti.tr.SetError()
		}
		channelz.Warningf(logger, s.channelz, "grpc: Server.handleStream failed to write status: %v", err)
	}
	if ti != nil {
		ti.tr.Finish()
	}
}
```

`handleMalformedMethodName` 在 trace 中记录畸形方法名并设置错误，构造 `malformed method name: %q` 文本，以 `status.New(codes.Unimplemented, errDesc)` 调用 `stream.WriteStatus`。写状态失败时记录警告与 trace；最后结束 trace。该路径由 `handleStream` 中缺少前导 `/` 或去掉前导 `/` 后找不到斜杠分隔符时触发，意味着未知路径不会进入业务 handler，而是以 Unimplemented 关闭流。

### 17. 服务分派、未知服务与未知方法

原文件 `server.go` L1595-1627：
```go
	srv, knownService := s.services[service]
	if knownService {
		if sd, ok := srv.streams[method]; ok {
			s.processRPC(ctx, stream, srv, sd, ti)
			return
		}
	}
	// Unknown service, or known server unknown method.
	if unknownDesc := s.opts.unknownStreamDesc; unknownDesc != nil {
		s.processRPC(ctx, stream, nil, unknownDesc, ti)
		return
	}
	var errDesc string
	if !knownService {
		errDesc = fmt.Sprintf("unknown service %v", service)
	} else {
		errDesc = fmt.Sprintf("unknown method %v for service %v", method, service)
	}
	if ti != nil {
		ti.tr.LazyPrintf("%s", errDesc)
		ti.tr.SetError()
	}
	if err := stream.WriteStatus(status.New(codes.Unimplemented, errDesc)); err != nil {
		if ti != nil {
			ti.tr.LazyLog(&fmtStringer{"%v", []any{err}}, true)
			ti.tr.SetError()
		}
		channelz.Warningf(logger, s.channelz, "grpc: Server.handleStream failed to write status: %v", err)
	}
	if ti != nil {
		ti.tr.Finish()
	}
}
```

`handleStream` 从 `s.services[service]` 查找服务，命中后在该服务的 `streams[method]` 查找方法描述，命中则调用 `processRPC`。若未命中且配置了 `unknownStreamDesc`，则交给未知服务处理器；否则按情况生成 `unknown service %v` 或 `unknown method %v for service %v`，记录 trace 错误并以 `codes.Unimplemented` 写状态，失败仅记警告。查找使用的是前面按最后一个 `/` 拆出的服务名与方法名，不受 `grpcurl` 等客户端展示格式影响。

### 18. ServeHTTP 与标准库 HTTP/2 的独立路径

原文件 `server.go` L1144-1157：
```go
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	st, err := transport.NewServerHandlerTransport(w, r, s.statsHandler, s.opts.bufferPool, s.opts.inTapHandle)
	if err != nil {
		// Errors returned from transport.NewServerHandlerTransport have
		// already been written to w.
		return
	}
	if !s.addConn(listenerAddressForServeHTTP, st) {
		return
	}
	defer s.removeConn(listenerAddressForServeHTTP, st)
	s.serveStreams(r.Context(), st, nil)
}

```

`ServeHTTP` 调用 `transport.NewServerHandlerTransport` 把当前 `http.ResponseWriter`/`http.Request` 适配成一次性的 `ServerTransport`；若创建失败则直接返回，因为该函数已把错误写入响应。随后以固定键 `listenerAddressForServeHTTP` 注册连接，defer 移除，并调用 `s.serveStreams`。上方注释强调该入口使用 Go 标准库 HTTP/2 服务端，与 grpc-go 自带 HTTP/2 服务端完全分离，性能和特性可能不同且不支持部分 gRPC 功能，因此审计时不能把普通 gRPC 服务端行为直接套用到该路径。

### 19. 客户端新建流前的 outgoing metadata 校验

原文件 `stream.go` L290-323：
```go
func newClientStream(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, opts ...CallOption) (_ ClientStream, err error) {
	if channelz.IsOn() {
		cc.incrCallsStarted()
	}
	defer func() {
		if err != nil {
			// Ensure cleanup when stream creation fails.
			endOfClientStream(cc, err, opts...)
		}
	}()

	// Start tracking the RPC for idleness purposes. This is where a stream is
	// created for both streaming and unary RPCs, and hence is a good place to
	// track active RPC count.
	cc.idlenessMgr.OnCallBegin()

	// Add a calloption, to decrement the active call count, that gets executed
	// when the RPC completes.
	opts = append([]CallOption{OnFinish(func(error) { cc.idlenessMgr.OnCallEnd() })}, opts...)

	if md, added, ok := metadataFromOutgoingContextRaw(ctx); ok {
		// validate md
		if err := imetadata.Validate(md); err != nil {
			return nil, status.Error(codes.Internal, err.Error())
		}
		// validate added
		for _, kvs := range added {
			for i := 0; i < len(kvs); i += 2 {
				if err := imetadata.ValidatePair(kvs[i], kvs[i+1]); err != nil {
					return nil, status.Error(codes.Internal, err.Error())
				}
			}
		}
	}
```

`newClientStream` 在 channelz 开启时递增调用计数，并通过 defer 在出错时执行 `endOfClientStream` 清理；它先登记空闲管理器的 `OnCallBegin`，并把负责 `OnCallEnd` 的 `OnFinish` 选项前置到所有调用选项之前。随后若 context 中存在 outgoing metadata，先对原 `md` 调用 `imetadata.Validate`，再对每个追加 kv 组逐对调用 `ValidatePair`，任一项非法立即返回 `codes.Internal`。因此非法 metadata 在等待解析器之前就会被拒绝，不会到达传输层。

### 20. 服务配置选择器与每 RPC 拦截器

原文件 `stream.go` L331-370：
```go
	mc := &emptyMethodConfig
	newStream := func(ctx context.Context, opts ...CallOption) (ClientStream, error) {
		return newClientStreamWithParams(ctx, desc, cc, method, mc, nameResolutionDelayed, opts...)
	}

	rpcInfo := iresolver.RPCInfo{Context: ctx, Method: method, Authority: cc.authority}
	rpcConfig, err := cc.safeConfigSelector.SelectConfig(rpcInfo)
	if err != nil {
		if st, ok := status.FromError(err); ok {
			// Restrict the code to the list allowed by gRFC A54.
			if istatus.IsRestrictedControlPlaneCode(st) {
				err = status.Errorf(codes.Internal, "config selector returned illegal status: %v", err)
			}
			return nil, err
		}
		return nil, toRPCErr(err)
	}

	if rpcConfig != nil {
		if rpcConfig.Context != nil {
			ctx = rpcConfig.Context
		}
		mc = &rpcConfig.MethodConfig

		if rpcConfig.Interceptor != nil {
			rpcInfo.Context = nil
			ns := newStream
			if interceptor, ok := rpcConfig.Interceptor.(clientInterceptor); ok {
				newStream = func(ctx context.Context, opts ...CallOption) (ClientStream, error) {
					cs, err := interceptor.NewStream(ctx, rpcInfo, ns, opts...)
					if err != nil {
						return nil, toRPCErr(err)
					}
					return cs, nil
				}
			} else {
				return nil, status.Errorf(codes.Internal, "invalid client interceptor type %T", rpcConfig.Interceptor)
			}
		}
	}
```

`newClientStream` 先等待解析器给出首批地址，然后构造默认 `newStream` 闭包；它用上下文、方法名与通道 authority 调用 `safeConfigSelector.SelectConfig`。若返回状态错误，会用 `istatus.IsRestrictedControlPlaneCode` 检查：A54 受限控制面码（如 InvalidArgument、NotFound 等）会被改写为 `codes.Internal` 与 `config selector returned illegal status`，其余状态原样返回，非状态错误走 `toRPCErr`。若配置带 `Context` 则替换上下文，若带 `Interceptor` 则先包装 `newStream`：必须实现内部 `clientInterceptor` 接口，否则返回 `codes.Internal`。

### 21. 客户端流参数初始化、超时与消息上限

原文件 `stream.go` L379-408：
```go
func newClientStreamWithParams(ctx context.Context, desc *StreamDesc, cc *ClientConn, method string, mc *serviceconfig.MethodConfig, nameResolutionDelayed bool, opts ...CallOption) (_ ClientStream, err error) {
	callInfo := defaultCallInfo()
	if mc.WaitForReady != nil {
		callInfo.failFast = !*mc.WaitForReady
	}

	// Possible context leak:
	// The cancel function for the child context we create will only be called
	// when RecvMsg returns a non-nil error, if the ClientConn is closed, or if
	// an error is generated by SendMsg.
	// https://github.com/grpc/grpc-go/issues/1818.
	var cancel context.CancelFunc
	if mc.Timeout != nil && *mc.Timeout >= 0 {
		ctx, cancel = context.WithTimeout(ctx, *mc.Timeout)
	} else {
		ctx, cancel = context.WithCancel(ctx)
	}
	defer func() {
		if err != nil {
			cancel()
		}
	}()

	for _, o := range opts {
		if err := o.before(callInfo); err != nil {
			return nil, toRPCErr(err)
		}
	}
	callInfo.maxSendMessageSize = getMaxSize(mc.MaxReqSize, callInfo.maxSendMessageSize, defaultClientMaxSendMessageSize)
	callInfo.maxReceiveMessageSize = getMaxSize(mc.MaxRespSize, callInfo.maxReceiveMessageSize, defaultClientMaxReceiveMessageSize)
```

`newClientStreamWithParams` 从 `defaultCallInfo` 开始，service config 的 `WaitForReady` 非空时把 `failFast` 取反写入。若 `mc.Timeout` 非空且非负则创建带超时的子上下文，否则创建可取消子上下文；出错时 defer 调用 cancel。随后依次执行每个 CallOption 的 `before`，任一步失败转为 RPC 错误；再用 `getMaxSize` 合并 `mc.MaxReqSize` 与调用选项的发送上限、默认 `defaultClientMaxSendMessageSize`，接收侧同理合并 `mc.MaxRespSize` 与 `defaultClientMaxReceiveMessageSize`，最后设置编解码器。这里决定了后续 SendMsg/RecvMsg 实际使用的大小与期限。

### 22. 客户端 SendMsg 的发送状态与消息准备

原文件 `stream.go` L1078-1101：
```go
	if cs.sentLast {
		return status.Errorf(codes.Internal, "SendMsg called after CloseSend")
	}
	if !cs.desc.ClientStreams {
		cs.sentLast = true
	}

	// load hdr, payload, data
	hdr, data, payload, pf, err := prepareMsg(m, cs.codec, cs.compressorV0, cs.compressorV1, cs.cc.dopts.copts.BufferPool)
	if err != nil {
		return err
	}

	defer func() {
		data.Free()
		// only free payload if compression was made, and therefore it is a different set
		// of buffers from data.
		if pf.isCompressed() {
			payload.Free()
		}
	}()

	dataLen := data.Len()
	payloadLen := payload.Len()
```

`clientStream.SendMsg` 若已调用过 `CloseSend` 直接返回 `codes.Internal` 与 `SendMsg called after CloseSend`；对非客户端流式 RPC，第一次发送即把 `sentLast` 置真。随后调用 `prepareMsg` 生成帧头、数据、负载与格式，并在 defer 中释放数据缓冲、在压缩时额外释放压缩负载。计算 `dataLen` 与 `payloadLen` 后，紧随其后的源码行比较 `payloadLen` 与 `*callInfo.maxSendMessageSize`，超过则返回 `codes.ResourceExhausted` 与 `trying to send message larger than max (%d vs. %d)`。本段节选止于长度计算，大小检查位于后续两行。

### 23. 客户端 CloseSend 的半关闭与错误吞掉约定

原文件 `stream.go` L1167-1195：
```go
func (cs *clientStream) CloseSend() error {
	if cs.sentLast {
		// Return a nil error on repeated calls to this method.
		return nil
	}
	cs.sentLast = true
	op := func(a *csAttempt) error {
		a.transportStream.Write(nil, nil, &transport.WriteOptions{Last: true})
		// Always return nil; io.EOF is the only error that might make sense
		// instead, but there is no need to signal the client to call RecvMsg
		// as the only use left for the stream after CloseSend is to call
		// RecvMsg.  This also matches historical behavior.
		return nil
	}
	cs.withRetry(op, func() { cs.bufferForRetryLocked(0, op, nil) })
	if len(cs.binlogs) != 0 {
		chc := &binarylog.ClientHalfClose{
			OnClientSide: true,
		}
		for _, binlog := range cs.binlogs {
			binlog.Log(cs.ctx, chc)
		}
	}
	// We don't return an error here as we expect users to read all messages
	// from the stream and get the RPC status from RecvMsg().  Note that
	// SendMsg() must return an error when one occurs so the application
	// knows to stop sending messages, but that does not apply here.
	return nil
}
```

`CloseSend` 若 `sentLast` 已为真则直接返回 nil；否则置真并执行一个 `op`，向传输流写入 nil 头部和数据、`Last: true`，表示客户端半关闭发送方向。注释说明这里故意始终返回 nil：写错误对调用方没有可操作意义，后续错误会通过 `RecvMsg` 返回，这也符合历史行为。若启用二进制日志，会记录 `ClientHalfClose`；最后函数固定返回 nil。因此不能仅凭 `CloseSend` 成功判断服务端已收到半关闭。

### 24. 服务端 SendMsg 前半段：错误兜底与压缩器刷新

原文件 `stream.go` L1855-1905：
```go
func (ss *serverStream) SendMsg(m any) (err error) {
	defer func() {
		if ss.trInfo != nil {
			ss.mu.Lock()
			if ss.trInfo.tr != nil {
				if err == nil {
					ss.trInfo.tr.LazyLog(&payload{sent: true, msg: m}, true)
				} else {
					ss.trInfo.tr.LazyLog(&fmtStringer{"%v", []any{err}}, true)
					ss.trInfo.tr.SetError()
				}
			}
			ss.mu.Unlock()
		}
		if err != nil && err != io.EOF {
			st, _ := status.FromError(toRPCErr(err))
			ss.s.WriteStatus(st)
			// Non-user specified status was sent out. This should be an error
			// case (as a server side Cancel maybe).
			//
			// This is not handled specifically now. User will return a final
			// status from the service handler, we will log that error instead.
			// This behavior is similar to an interceptor.
		}
	}()

	// Server handler could have set new compressor by calling SetSendCompressor.
	// In case it is set, we need to use it for compressing outbound message.
	if sendCompressorsName := ss.s.SendCompress(); sendCompressorsName != ss.sendCompressorName {
		ss.compressorV1 = encoding.GetCompressor(sendCompressorsName)
		ss.sendCompressorName = sendCompressorsName
	}

	// load hdr, payload, data
	hdr, data, payload, pf, err := prepareMsg(m, ss.codec, ss.compressorV0, ss.compressorV1, ss.p.bufferPool)
	if err != nil {
		return err
	}

	defer func() {
		data.Free()
		// only free payload if compression was made, and therefore it is a different set
		// of buffers from data.
		if pf.isCompressed() {
			payload.Free()
		}
	}()

	dataLen := data.Len()
	payloadLen := payload.Len()

```

`serverStream.SendMsg` 的 defer 在出错且不是 `io.EOF` 时把 `toRPCErr(err)` 转为状态并调用 `ss.s.WriteStatus(st)` 兜底发送状态；注释说明非用户指定的状态由该路径发出。若用户通过 `SetSendCompressor` 更改了发送压缩器，函数比较 `ss.s.SendCompress()` 与已缓存名称，不等则重新从 `encoding` 注册表取压缩器并更新缓存。随后 `prepareMsg` 生成帧头与负载并在 defer 中释放缓冲；计算 `dataLen` 与 `payloadLen`。中间隔一行独立源码注释，下一段节选继续长度检查。

### 25. 服务端 SendMsg 后半段：大小检查、写出与日志统计

原文件 `stream.go` L1907-1936：
```go
	if payloadLen > ss.maxSendMessageSize {
		return status.Errorf(codes.ResourceExhausted, "trying to send message larger than max (%d vs. %d)", payloadLen, ss.maxSendMessageSize)
	}
	if err := ss.s.Write(hdr, payload, &transport.WriteOptions{Last: false}); err != nil {
		return toRPCErr(err)
	}

	if len(ss.binlogs) != 0 {
		if !ss.serverHeaderBinlogged {
			h, _ := ss.s.Header()
			sh := &binarylog.ServerHeader{
				Header: h,
			}
			ss.serverHeaderBinlogged = true
			for _, binlog := range ss.binlogs {
				binlog.Log(ss.ctx, sh)
			}
		}
		sm := &binarylog.ServerMessage{
			Message: data.Materialize(),
		}
		for _, binlog := range ss.binlogs {
			binlog.Log(ss.ctx, sm)
		}
	}
	if ss.statsHandler != nil {
		ss.statsHandler.HandleRPC(ss.s.Context(), outPayload(false, m, dataLen, payloadLen, time.Now()))
	}
	return nil
}
```

`payloadLen` 大于 `ss.maxSendMessageSize` 时返回 `codes.ResourceExhausted` 与 `trying to send message larger than max (%d vs. %d)`；否则调用 `ss.s.Write(hdr, payload, &transport.WriteOptions{Last: false})` 写入传输层，失败经 `toRPCErr` 返回。若启用二进制日志，首次发送前补记 ServerHeader，再记录包含原始消息的 ServerMessage；统计处理器存在时上报 `OutPayload`。成功返回 nil。注意 `Last` 恒为 false，真正的流结束状态由 `WriteStatus` 发送。

### 26. 服务端 RecvMsg 的读取、EOF 语义与首消息标记

原文件 `stream.go` L1938-1986：
```go
func (ss *serverStream) RecvMsg(m any) (err error) {
	defer func() {
		if ss.trInfo != nil {
			ss.mu.Lock()
			if ss.trInfo.tr != nil {
				if err == nil {
					ss.trInfo.tr.LazyLog(&payload{sent: false, msg: m}, true)
				} else if err != io.EOF {
					ss.trInfo.tr.LazyLog(&fmtStringer{"%v", []any{err}}, true)
					ss.trInfo.tr.SetError()
				}
			}
			ss.mu.Unlock()
		}
		if err != nil && err != io.EOF {
			st, _ := status.FromError(toRPCErr(err))
			ss.s.WriteStatus(st)
			// Non-user specified status was sent out. This should be an error
			// case (as a server side Cancel maybe).
			//
			// This is not handled specifically now. User will return a final
			// status from the service handler, we will log that error instead.
			// This behavior is similar to an interceptor.
		}
	}()
	var payInfo *payloadInfo
	if ss.statsHandler != nil || len(ss.binlogs) != 0 {
		payInfo = &payloadInfo{}
		defer payInfo.free()
	}
	if err := recv(&ss.p, ss.codec, ss.s, ss.decompressorV0, m, ss.maxReceiveMessageSize, payInfo, ss.decompressorV1, true); err != nil {
		if err == io.EOF {
			if len(ss.binlogs) != 0 {
				chc := &binarylog.ClientHalfClose{}
				for _, binlog := range ss.binlogs {
					binlog.Log(ss.ctx, chc)
				}
			}
			// Received no request msg for non-client streaming rpcs.
			if !ss.desc.ClientStreams && !ss.recvFirstMsg {
				return status.Error(codes.Internal, "cardinality violation: received no request message from non-client-streaming RPC")
			}
			return err
		}
		if err == io.ErrUnexpectedEOF {
			err = status.Error(codes.Internal, io.ErrUnexpectedEOF.Error())
		}
		return toRPCErr(err)
	}
```

`serverStream.RecvMsg` 的 defer 与 SendMsg 相同：非 EOF 错误会兜底写状态。它按需创建 `payloadInfo` 并 defer 释放，然后调用 `recv` 并传入 `maxReceiveMessageSize`、解压上下文与服务端标志。遇到 `io.EOF` 时，如果启用二进制日志会记录 `ClientHalfClose`；若非客户端流式 RPC 尚未收到任何消息，返回 `codes.Internal` 与 `cardinality violation: received no request message from non-client-streaming RPC`，否则返回原 EOF。其他错误中 `io.ErrUnexpectedEOF` 被改写为 `codes.Internal`，再走 `toRPCErr`；成功时置 `recvFirstMsg` 并上报统计与 ClientMessage。

### 27. 服务端一元请求的额外 cardinality 检查

原文件 `stream.go` L2006-2026：
```go
	if ss.desc.ClientStreams {
		// Subsequent messages should be received by subsequent RecvMsg calls.
		return nil
	}

	if !ss.desc.ServerStreams && !envconfig.EnableUnaryRequestCardinalityCheck {
		// Unary RPC with the cardinality check disabled: do not wait for the
		// client to half-close. If it still has not half-closed when the
		// status is written, the transport resets the stream.
		return nil
	}

	// Special handling for non-client-stream rpcs.
	// This recv expects EOF or errors, so we don't collect inPayload.
	if err := recv(&ss.p, ss.codec, ss.s, ss.decompressorV0, m, ss.maxReceiveMessageSize, nil, ss.decompressorV1, true); err == io.EOF {
		return nil
	} else if err != nil {
		return err
	}
	return status.Error(codes.Internal, "cardinality violation: received multiple request messages for non-client-streaming RPC")
}
```

若描述是客户端流式 RPC，`RecvMsg` 直接返回 nil 等待下一次调用。对非客户端流式 RPC（含一元 RPC），若实验开关 `EnableUnaryRequestCardinalityCheck` 为 false 且非服务端流式，则按旧行为直接返回 nil，不等待客户端半关闭；否则再执行一次 `recv` 期望得到 EOF，若得到 `io.EOF` 返回 nil，若得到其他错误返回该错误，若又读到一条消息则返回 `codes.Internal` 与 `cardinality violation: received multiple request messages for non-client-streaming RPC`。因此“一元 RPC 多帧请求是否被判错”取决于该实验开关。

### 28. 拦截器链上下文传播的测试断言

原文件 `test/interceptor_test.go` L87-153：
```go
func (s) TestChainUnaryClientInterceptor_ContextValuePropagation(t *testing.T) {
	errCh := testutils.NewChannel()
	firstInt := func(ctx context.Context, method string, req, reply any, cc *grpc.ClientConn, invoker grpc.UnaryInvoker, opts ...grpc.CallOption) error {
		if got, ok := ctx.Value(parentCtxkey{}).(string); !ok || got != parentCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("first interceptor got %q in context.Val, want %q", got, parentCtxVal))
		}
		if ctx.Value(firstInterceptorCtxkey{}) != nil {
			errCh.SendContext(ctx, fmt.Errorf("first interceptor should not have %T in context", firstInterceptorCtxkey{}))
		}
		if ctx.Value(secondInterceptorCtxkey{}) != nil {
			errCh.SendContext(ctx, fmt.Errorf("first interceptor should not have %T in context", secondInterceptorCtxkey{}))
		}
		firstCtx := context.WithValue(ctx, firstInterceptorCtxkey{}, firstInterceptorCtxVal)
		return invoker(firstCtx, method, req, reply, cc, opts...)
	}

	secondInt := func(ctx context.Context, method string, req, reply any, cc *grpc.ClientConn, invoker grpc.UnaryInvoker, opts ...grpc.CallOption) error {
		if got, ok := ctx.Value(parentCtxkey{}).(string); !ok || got != parentCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("second interceptor got %q in context.Val, want %q", got, parentCtxVal))
		}
		if got, ok := ctx.Value(firstInterceptorCtxkey{}).(string); !ok || got != firstInterceptorCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("second interceptor got %q in context.Val, want %q", got, firstInterceptorCtxVal))
		}
		if ctx.Value(secondInterceptorCtxkey{}) != nil {
			errCh.SendContext(ctx, fmt.Errorf("second interceptor should not have %T in context", secondInterceptorCtxkey{}))
		}
		secondCtx := context.WithValue(ctx, secondInterceptorCtxkey{}, secondInterceptorCtxVal)
		return invoker(secondCtx, method, req, reply, cc, opts...)
	}

	lastInt := func(ctx context.Context, method string, req, reply any, cc *grpc.ClientConn, invoker grpc.UnaryInvoker, opts ...grpc.CallOption) error {
		if got, ok := ctx.Value(parentCtxkey{}).(string); !ok || got != parentCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("last interceptor got %q in context.Val, want %q", got, parentCtxVal))
		}
		if got, ok := ctx.Value(firstInterceptorCtxkey{}).(string); !ok || got != firstInterceptorCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("last interceptor got %q in context.Val, want %q", got, firstInterceptorCtxVal))
		}
		if got, ok := ctx.Value(secondInterceptorCtxkey{}).(string); !ok || got != secondInterceptorCtxVal {
			errCh.SendContext(ctx, fmt.Errorf("last interceptor got %q in context.Val, want %q", got, secondInterceptorCtxVal))
		}
		errCh.SendContext(ctx, nil)
		return invoker(ctx, method, req, reply, cc, opts...)
	}

	// Start a stub server and use the above chain of interceptors while creating
	// a ClientConn to it.
	ss := &stubserver.StubServer{
		EmptyCallF: func(context.Context, *testpb.Empty) (*testpb.Empty, error) { return &testpb.Empty{}, nil },
	}
	if err := ss.Start(nil, grpc.WithChainUnaryInterceptor(firstInt, secondInt, lastInt)); err != nil {
		t.Fatalf("Failed to start stub server: %v", err)
	}
	defer ss.Stop()

	ctx, cancel := context.WithTimeout(context.Background(), defaultTestTimeout)
	defer cancel()
	if _, err := ss.Client.EmptyCall(context.WithValue(ctx, parentCtxkey{}, parentCtxVal), &testpb.Empty{}); err != nil {
		t.Fatalf("ss.Client.EmptyCall() failed: %v", err)
	}
	val, err := errCh.Receive(ctx)
	if err != nil {
		t.Fatalf("timeout when waiting for unary interceptor to be invoked: %v", err)
	}
	if val != nil {
		t.Fatalf("unary interceptor failed: %v", val)
	}
}
```

该测试用 `WithChainUnaryInterceptor(firstInt, secondInt, lastInt)` 注入三层一元客户端拦截器。`firstInt` 断言只能看到父上下文值，并写入第一个 key；`secondInt` 断言能看到父值与第一个 key，尝试调用 `invoker`；`lastInt` 断言能看到前两层写入的两个 key，并把成功信号发回通道。测试随后发起一次带父值的 `EmptyCall` 并等待 `errCh`。静态可见断言验证了外层先进入、内层能读取外层通过上下文传递的值，与 `getChainUnaryInvoker` 的实现一致；测试本身未运行。

## 静态观察与未执行声明

本组节选的关键边界包括：拦截器链一旦装配即接管调用，链中任一环不调用下一层即可短路；`WithUnaryInterceptor`/`WithStreamInterceptor` 总被前置到链头；客户端在新建流前校验 outgoing metadata、在 `SendMsg` 与 `RecvMsg` 处检查消息上限与响应压缩允许列表；服务端把一元方法适配进统一流处理管线，并在 `processRPC` 中把非状态错误转换为 `Unknown`（上下文错误保留对应码）后写回状态；`ServeHTTP` 走独立的标准库 HTTP/2 路径。上述结论均为固定提交源码与测试文本的静态阅读，未安装、未编译、未执行、未运行、未实测。
