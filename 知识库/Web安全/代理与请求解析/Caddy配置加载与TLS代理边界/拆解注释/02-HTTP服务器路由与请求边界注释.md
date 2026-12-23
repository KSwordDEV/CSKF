# 02 HTTP 服务器、路由与请求边界注释

本篇为 Caddy 配置加载与 TLS 代理边界专题的第二篇拆解注释，固定上游标签 `v2.11.9` 与解引用提交 `0d98caea58f794f88e709b1bef2880996a471bca`。本篇围绕 HTTP 服务器的监听默认值、请求校验、头部折叠缓解、SNI 与 Host 强校验、路由与匹配器、自动 HTTPS 编排、请求上下文、可信代理 IP 推导与错误类型，从 8 个归档文件中抽取原文，节选 20 处，行号均相对归档根目录的 1-based 闭区间。全部内容为静态阅读，未安装、未编译、未启动、未执行 Caddy、Go 工具链或任何测试，未做网络探测；所有结论未执行、未实测。

## 一、HTTP 服务器入口、慢速连接与错误处理

### 1. Server 结构中的超时、连接与头部限制字段

原文件 `modules/caddyhttp/server.go` L46-162：
````text
type Server struct {
	// Socket addresses to which to bind listeners. Accepts
	// [network addresses](/docs/conventions#network-addresses)
	// that may include port ranges. Listener addresses must
	// be unique; they cannot be repeated across all defined
	// servers.
	Listen []string `json:"listen,omitempty"`

	// A list of listener wrapper modules, which can modify the behavior
	// of the base listener. They are applied in the given order.
	ListenerWrappersRaw []json.RawMessage `json:"listener_wrappers,omitempty" caddy:"namespace=caddy.listeners inline_key=wrapper"`

	// A list of packet conn wrapper modules, which can modify the behavior
	// of the base packet conn. They are applied in the given order.
	PacketConnWrappersRaw []json.RawMessage `json:"packet_conn_wrappers,omitempty" caddy:"namespace=caddy.packetconns inline_key=wrapper"`

	// How long to allow a read from a client's upload. Setting this
	// to a short, non-zero value can mitigate slowloris attacks, but
	// may also affect legitimately slow clients.
	ReadTimeout caddy.Duration `json:"read_timeout,omitempty"`

	// ReadHeaderTimeout is like ReadTimeout but for request headers.
	// Default is 1 minute.
	ReadHeaderTimeout caddy.Duration `json:"read_header_timeout,omitempty"`

	// How long to allow a read from a client's upload to stall before
	// aborting the connection, reset on every successful read. Unlike
	// ReadTimeout, which bounds the whole transfer with a single
	// deadline, this only fires if the connection actually stalls, so
	// it mitigates slowloris-style attacks without penalizing large
	// uploads from legitimately slow clients. Combine with ReadTimeout
	// for a hard ceiling on top.
	// Default is 1 minute. A negative value disables it, for instance
	// behind a proxy that already buffers request bodies.
	ReadIdleTimeout caddy.Duration `json:"read_idle_timeout,omitempty"`

	// ReadMinRate, if set, requires the client to sustain at least this
	// many bytes/second, averaged from the start of the request body
	// read, or the connection is aborted. Unlike ReadIdleTimeout alone,
	// this also catches a trickle that sends just enough to never go
	// idle, but never accumulates real throughput (a "MinRate" in
	// Apache mod_reqtimeout terms). If zero, no rate is enforced and
	// ReadIdleTimeout resets to a flat window on every read instead.
	ReadMinRate int64 `json:"read_min_rate,omitempty"`

	// WriteTimeout is how long to allow a write to a client. Note
	// that setting this to a small value when serving large files
	// may negatively affect legitimately slow clients.
	WriteTimeout caddy.Duration `json:"write_timeout,omitempty"`

	// How long to allow a write to a client to stall before aborting
	// the connection, reset on every successful write, the same way
	// ReadIdleTimeout works for reads. A handler that streams a large
	// response, or pauses between writes (e.g. SSE), is unaffected as
	// long as each individual write keeps making progress. Combine
	// with WriteTimeout for a hard ceiling on top.
	// Default is 1 minute. A negative value disables it, for instance
	// behind a proxy that already times out slow clients.
	WriteIdleTimeout caddy.Duration `json:"write_idle_timeout,omitempty"`

	// WriteMinRate is like ReadMinRate, but for writes to the client.
	WriteMinRate int64 `json:"write_min_rate,omitempty"`

	// MaxWriteChunk bounds how many bytes a single underlying write
	// operation is allowed to cover, so that WriteIdleTimeout/WriteMinRate
	// can actually apply between chunks of a large response instead of
	// being bounded by one deadline for the whole thing (nginx's
	// sendfile_max_chunk exists for the same reason). Default: 64 KiB.
	MaxWriteChunk int `json:"max_write_chunk,omitempty"`

	// IdleTimeout is the maximum time to wait for the next request
	// when keep-alives are enabled. If zero, a default timeout of
	// 5m is applied to help avoid resource exhaustion.
	IdleTimeout caddy.Duration `json:"idle_timeout,omitempty"`

	// KeepAliveInterval is the interval at which TCP keepalive packets
	// are sent to keep the connection alive at the TCP layer when no other
	// data is being transmitted.
	// If zero, the default is 15s.
	// If negative, keepalive packets are not sent and other keepalive parameters
	// are ignored.
	KeepAliveInterval caddy.Duration `json:"keepalive_interval,omitempty"`

	// KeepAliveIdle is the time that the connection must be idle before
	// the first TCP keep-alive probe is sent when no other data is being
	// transmitted.
	// If zero, the default is 15s.
	// If negative, underlying socket value is unchanged.
	KeepAliveIdle caddy.Duration `json:"keepalive_idle,omitempty"`

	// KeepAliveCount is the maximum number of TCP keep-alive probes that
	// should be sent before dropping a connection.
	// If zero, the default is 9.
	// If negative, underlying socket value is unchanged.
	KeepAliveCount int `json:"keepalive_count,omitempty"`

	// MaxHeaderBytes is the maximum size to parse from a client's
	// HTTP request headers. Default: 16 KiB.
	MaxHeaderBytes int `json:"max_header_bytes,omitempty"`

	// Enable full-duplex communication for HTTP/1 requests.
	// Only has an effect if Caddy was built with Go 1.21 or later.
	//
	// For HTTP/1 requests, the Go HTTP server by default consumes any
	// unread portion of the request body before beginning to write the
	// response, preventing handlers from concurrently reading from the
	// request and writing the response. Enabling this option disables
	// this behavior and permits handlers to continue to read from the
	// request while concurrently writing the response.
	//
	// For HTTP/2 requests, the Go HTTP server always permits concurrent
	// reads and responses, so this option has no effect.
	//
	// Test thoroughly with your HTTP clients, as some older clients may
	// not support full-duplex HTTP/1 which can cause them to deadlock.
	// See https://github.com/golang/go/issues/57786 for more info.
	//
````

`Server` 结构集中定义监听地址、监听器包装器、包连接包装器以及服务器级超时与连接上限。注释给出的默认值为：`ReadHeaderTimeout` 一分钟；`ReadIdleTimeout` 一分钟且负值禁用；`ReadMinRate` 为零时不强制最低速率；`WriteIdleTimeout` 一分钟且负值禁用；`MaxWriteChunk` 默认 64 KiB；`IdleTimeout` 默认五分钟；`KeepAliveInterval` 默认 15 秒；`KeepAliveIdle` 默认 15 秒；`KeepAliveCount` 默认 9；`MaxHeaderBytes` 默认 16 KiB。
注释还解释这些选项的取向：`ReadTimeout` 是对整个上传的硬上限，而 `ReadIdleTimeout` 在每次成功读取后重置，用来缓解慢速请求而不惩罚慢速但持续的客户端；`WriteTimeout` 与 `WriteIdleTimeout` 对响应写出是对称关系；`MaxWriteChunk` 限制单次底层写入字节数，使超时与最低速率能在分块之间生效；`EnableFullDuplex` 仅影响 HTTP/1。`Routes`、`Errors`、`NamedRoutes`、`TLSConnPolicies`、`AutoHTTPS`、`StrictSNIHost`、`TrustedProxiesRaw`、`ClientIPHeaders`、`TrustedProxiesStrict` 等字段也在本段出现，后续章节分别展开。

### 2. ServeHTTP 的 TLS 状态补齐与读写空闲超时包装

原文件 `modules/caddyhttp/server.go` L554-627：
````text
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()

	// If there are listener wrappers that process tls connections but don't return a *tls.Conn, this field will be nil.
	if r.TLS == nil {
		if tlsConnStateFunc, ok := r.Context().Value(tlsConnectionStateFuncCtxKey).(func() *tls.ConnectionState); ok {
			r.TLS = tlsConnStateFunc()
		}
	}

	// enable full-duplex for HTTP/1, ensuring the entire
	// request body gets consumed before writing the response
	if s.EnableFullDuplex && r.ProtoMajor == 1 {
		if err := http.NewResponseController(w).EnableFullDuplex(); err != nil { //nolint:bodyclose
			if c := s.logger.Check(zapcore.WarnLevel, "failed to enable full duplex"); c != nil {
				c.Write(zap.Error(err))
			}
		}
	}

	// guard against slowloris-style attacks by aborting the connection
	// if a read from the request body or a write to the response
	// stalls for longer than the configured timeout; the deadline is
	// reset on every successful read/write, so this doesn't affect
	// legitimately slow clients as long as they keep making progress.
	// hardDeadline, anchored to this handler's start, caps how far
	// that reset can push the deadline out, so an explicitly configured
	// ReadTimeout/WriteTimeout ceiling still applies on top instead of
	// being silently overwritten by the first read/write.
	rc := http.NewResponseController(w)
	var readHardDeadline, writeHardDeadline time.Time
	if s.ReadTimeout > 0 {
		readHardDeadline = start.Add(time.Duration(s.ReadTimeout))
	}
	if s.WriteTimeout > 0 {
		writeHardDeadline = start.Add(time.Duration(s.WriteTimeout))
	}
	var idleReader *IdleTimeoutReader
	var idleWriter *IdleTimeoutWriter
	if s.ReadIdleTimeout > 0 && r.Body != nil {
		idleReader = &IdleTimeoutReader{
			ReadCloser: r.Body,
			Ctrl:       rc,
			Deadline: IdleDeadline{
				Start:        start,
				Timeout:      time.Duration(s.ReadIdleTimeout),
				MinRate:      s.ReadMinRate,
				HardDeadline: readHardDeadline,
			},
			Logger:            s.logger,
			DrainDeadline:     r.ProtoMajor == 1 && r.ContentLength != 0,
			ClearBetweenReads: r.ProtoMajor == 2,
		}
		defer idleReader.HandlerDone()
		r.Body = idleReader
		w = &readDeadlineWriter{ResponseWriterWrapper: ResponseWriterWrapper{ResponseWriter: w}, reader: idleReader}
	}
	if s.WriteIdleTimeout > 0 {
		idleWriter = &IdleTimeoutWriter{
			ResponseWriterWrapper: &ResponseWriterWrapper{ResponseWriter: w},
			Ctrl:                  rc,
			Deadline: IdleDeadline{
				Start:        start,
				Timeout:      time.Duration(s.WriteIdleTimeout),
				MinRate:      s.WriteMinRate,
				HardDeadline: writeHardDeadline,
			},
			MaxChunk:           s.MaxWriteChunk,
			Logger:             s.logger,
			ClearBetweenWrites: r.ProtoMajor == 2,
		}
		defer idleWriter.HandlerDone()
		w = idleWriter
	}
````

`ServeHTTP` 记录起始时间；若 `r.TLS` 为空但上下文中存在 `tlsConnectionStateFuncCtxKey` 的取值函数，则补回 `tls.ConnectionState`，以适配不返回 `*tls.Conn` 的监听器包装器。随后在 `EnableFullDuplex` 且 HTTP/1 时请求底层连接开启全双工。
慢速连接防护以起始时间计算读写硬截止：`ReadTimeout` 与 `WriteTimeout` 大于零时分别形成 `readHardDeadline`、`writeHardDeadline`。当 `ReadIdleTimeout` 大于零且存在请求体时，用 `IdleTimeoutReader` 包装 `r.Body`，携带 `IdleDeadline`（起始时间、空闲超时、最低速率、硬截止），并设置 HTTP/1 有请求体时的排空截止、HTTP/2 在读取间清零；同时用 `readDeadlineWriter` 让写响应前先清除读超时。`WriteIdleTimeout` 大于零时用 `IdleTimeoutWriter` 包装 ResponseWriter，传入 `MaxChunk`。两者的 `HandlerDone` 都被延迟调用。观测上，慢速客户端触发的超时属于传输层 deadline，错误可能表现为写失败或连接中断。

### 3. ACME HTTP 挑战优先与错误路由前的请求恢复

原文件 `modules/caddyhttp/server.go` L700-794：
````text
			if flushErr != nil &&
				!errors.Is(flushErr, http.ErrHijacked) &&
				!errors.Is(flushErr, http.ErrNotSupported) {
				writeErr = flushErr
			}
		}()
	}

	// guarantee ACME HTTP challenges; handle them separately from any user-defined handlers
	if s.tlsApp.HandleHTTPChallenge(w, r) {
		duration = time.Since(start)
		return
	}

	err := s.serveHTTP(w, r)
	duration = time.Since(start)

	if err == nil {
		return
	}

	// restore original request before invoking error handler chain (issue #3717)
	// NOTE: this does not restore original headers if modified (for efficiency)
	origReq, ok := r.Context().Value(OriginalRequestCtxKey).(http.Request)
	if ok {
		r.Method = origReq.Method
		r.RemoteAddr = origReq.RemoteAddr
		r.RequestURI = origReq.RequestURI
		cloneURL(origReq.URL, r.URL)
	}

	// prepare the error log
	errLog = errLog.With(zap.Duration("duration", duration))
	errLoggers := []*zap.Logger{errLog}
	if s.Logs != nil {
		errLoggers = s.Logs.wrapLogger(errLog, r)
	}

	// get the values that will be used to log the error
	errStatus, errMsg, errFields := errLogValues(err)

	// add HTTP error information to request context
	r = s.Errors.WithError(r, err)

	var fields []zapcore.Field
	if s.Errors != nil && len(s.Errors.Routes) > 0 {
		// execute user-defined error handling route
		if err2 := s.errorHandlerChain.ServeHTTP(w, r); err2 == nil {
			// user's error route handled the error response successfully, so now just log the error
			for _, logger := range errLoggers {
				if c := logger.Check(zapcore.DebugLevel, errMsg); c != nil {
					if fields == nil {
						fields = errFields()
					}
					c.Write(fields...)
				}
			}
		} else {
			// well... this is awkward
			for _, logger := range errLoggers {
				if c := logger.Check(zapcore.ErrorLevel, "error handling handler error"); c != nil {
					if fields == nil {
						fields = errFields()
						fields = append([]zapcore.Field{
							zap.String("error", err2.Error()),
							zap.Namespace("first_error"),
							zap.String("msg", errMsg),
						}, fields...)
					}
					c.Write(fields...)
				}
			}
			if handlerErr, ok := err.(HandlerError); ok {
				w.WriteHeader(handlerErr.StatusCode)
			} else {
				w.WriteHeader(http.StatusInternalServerError)
			}
		}
	} else {
		logLevel := zapcore.DebugLevel
		if errStatus >= 500 {
			logLevel = zapcore.ErrorLevel
		}

		for _, logger := range errLoggers {
			if c := logger.Check(logLevel, errMsg); c != nil {
				if fields == nil {
					fields = errFields()
				}
				c.Write(fields...)
			}
		}
		w.WriteHeader(errStatus)
	}
}
````

在进入用户请求链之前，`s.tlsApp.HandleHTTPChallenge(w, r)` 先处理 ACME HTTP 挑战或 ZeroSSL 验证，命中后直接返回，不经过用户路由。随后调用 `s.serveHTTP`；若返回错误，先从 `OriginalRequestCtxKey` 恢复原始请求的方法、远端地址、请求 URI 与 URL（源码注明这是 issue #3717 的修复），再构造错误日志字段。
错误路径取 `errStatus`、`errMsg` 与 `errFields`，并把错误写入 `Errors.WithError` 上下文。若配置了错误路由，`errorHandlerChain` 成功处理则仅按调试级别记录原错误；错误处理链自身出错时，记录 `error handling handler error` 并在首位附加 `first_error` 命名空间与原始错误信息，响应状态优先采用原 `HandlerError.StatusCode`，否则 500。未配置错误路由时，状态码小于 500 用 debug 级别、500 及以上用 error 级别记录，并直接写出 `errStatus`。本段显示 ACME 挑战不走业务链、错误路由能重写响应，以及恢复原始请求字段对错误日志与处理的意义。

### 4. serveHTTP 的方法长度、Host 校验与下划线点号头过滤

原文件 `modules/caddyhttp/server.go` L796-910：
````text
func (s *Server) serveHTTP(w http.ResponseWriter, r *http.Request) error {
	// reject very long methods; probably a mistake or an attack
	if len(r.Method) > 32 {
		if s.shouldLogRequest(r) {
			if c := s.accessLogger.Check(zapcore.DebugLevel, "rejecting request with long method"); c != nil {
				c.Write(
					zap.String("method_trunc", r.Method[:32]),
					zap.String("remote_addr", r.RemoteAddr),
				)
			}
		}
		return HandlerError{StatusCode: http.StatusMethodNotAllowed}
	}

	// RFC 9112 section 3.2: "A server MUST respond with a 400 (Bad Request) status
	// code to any HTTP/1.1 request message that lacks a Host header field and to any
	// request message that contains more than one Host header field line or a Host
	// header field with an invalid field value."
	if r.ProtoMajor == 1 && r.ProtoMinor == 1 && r.Host == "" {
		return HandlerError{
			Err:        errors.New("rfc9112 forbids empty Host"),
			StatusCode: http.StatusBadRequest,
		}
	}

	// the host may be used in a file path (`root /srv/{host}`): HTTP/2 and HTTP/3 don't
	// validate :authority, and Windows trims trailing dots, so "..." can act like ".."
	host, _, err := net.SplitHostPort(r.Host)
	if err != nil {
		host = r.Host
	}
	if !httpguts.ValidHostHeader(r.Host) || (host != "" && strings.Trim(host, ".") == "") {
		return HandlerError{
			Err:        errors.New("invalid host"),
			StatusCode: http.StatusBadRequest,
		}
	}

	// Drop headers whose names contain `_` or `.`: once FastCGI/CGI/FrankenPHP etc.
	// rewrites `-` to `_` (and PHP additionally folds `.` to `_` when registering
	// $_SERVER keys), an underscore or dot alias collides with the legitimate
	// hyphenated header and can bypass `forward_auth copy_headers`
	// (GHSA-f59h-q822-g45g, GHSA-49wc-4hcv-v58q).
	//
	// The two allowlists (ExpectedUnderscoreHeaders, ExpectedDotHeaders) are
	// otherwise independent: each only keeps headers spelled with its own
	// character, and either allowlist actively drops the plain-hyphenated
	// variant of its entries.
	for k := range r.Header {
		hasUnderscore := strings.ContainsRune(k, '_')
		hasDot := strings.ContainsRune(k, '.')

		switch {
		case hasUnderscore && hasDot:
			// A name containing both separators still collides with the
			// hyphenated, underscore-only, and dot-only spellings once a
			// CGI/FastCGI/PHP backend folds them onto the same variable
			// name. A prefix glob can't vet its free-form suffix for an
			// embedded "other" separator, so only an exact allowlist entry
			// for this literal spelling is honored here.
			_, underscoreOK := s.underscoreExactAllow[k]
			_, dotOK := s.dotExactAllow[k]
			if !underscoreOK && !dotOK {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.DebugLevel, "dropping header containing both underscore and dot"); c != nil {
					c.Write(zap.String("header", k))
				}
			} else if n := len(r.Header[k]); n > 1 {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.WarnLevel, "dropping allowlisted underscore/dot header with repeated values (possible spoofing)"); c != nil {
					c.Write(zap.String("header", k), zap.Int("count", n))
				}
			}

		case hasUnderscore:
			if len(s.ExpectedUnderscoreHeaders) == 0 || !s.isAllowedUnderscoreHeader(k) {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.DebugLevel, "dropping header containing underscore"); c != nil {
					c.Write(zap.String("header", k))
				}
			} else if n := len(r.Header[k]); n > 1 {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.WarnLevel, "dropping allowlisted underscore header with repeated values (possible spoofing)"); c != nil {
					c.Write(zap.String("header", k), zap.Int("count", n))
				}
			}

		case hasDot:
			if len(s.ExpectedDotHeaders) == 0 || !s.isAllowedDotHeader(k) {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.DebugLevel, "dropping header containing dot"); c != nil {
					c.Write(zap.String("header", k))
				}
			} else if n := len(r.Header[k]); n > 1 {
				delete(r.Header, k)

				if c := s.logger.Check(zapcore.WarnLevel, "dropping allowlisted dot header with repeated values (possible spoofing)"); c != nil {
					c.Write(zap.String("header", k), zap.Int("count", n))
				}
			}

		case s.isHyphenatedVariant(k):
			delete(r.Header, k)

			if c := s.logger.Check(zapcore.DebugLevel, "dropping hyphenated variant of expected underscore/dot header"); c != nil {
				c.Write(zap.String("header", k))
			}
		}
	}

````

`serveHTTP` 首先拒绝长度超过 32 的请求方法，返回 405 `HandlerError`，并在调试日志写入截断的方法与远端地址。HTTP/1.1 请求 Host 为空时返回 400，错误文本引用 RFC 9112 禁止空 Host。随后对 Host 做 `net.SplitHostPort`（失败时使用原 Host），若 `httpguts.ValidHostHeader` 失败，或主机去除端口后仅由点号组成且 `strings.Trim(host, ".")` 为空，则返回 400 `invalid host`；注释说明 HTTP/2 与 HTTP/3 不校验 `:authority`，且 Windows 会裁剪结尾点，因此 `...` 这类主机可能被文件路径当成 `..` 使用。
最关键的头部过滤遍历 `r.Header` 的每个键：同时含下划线与点号的键，只有在精确白名单中存在时才保留，否则删除；保留但值重复超过一个时也删除并告警。仅含下划线的键在未配置 `ExpectedUnderscoreHeaders` 或未命中白名单时删除；仅含点号的键同理；命中白名单但值重复同样删除。最后，若键是某个预期下划线或点号头的连字符变体，也直接删除。调试日志分别记录 `dropping header containing underscore`、`dropping header containing dot`、`dropping header containing both underscore and dot`，告警日志记录重复值伪造提示。注释引用 GHSA-f59h-q822-g45g 与 GHSA-49wc-4hcv-v58q，说明这是针对 FastCGI/CGI/PHP 把连字符、点号折叠为下划线造成头碰撞的防护。

### 5. enforcementHandler 的 StrictSNIHost 421 校验

原文件 `modules/caddyhttp/server.go` L925-944：
````text
func (s *Server) enforcementHandler(w http.ResponseWriter, r *http.Request, next Handler) error {
	// enforce strict host matching, which ensures that the SNI
	// value (if any), matches the Host header; essential for
	// servers that rely on TLS ClientAuth sharing a listener
	// with servers that do not; if not enforced, client could
	// bypass by sending benign SNI then restricted Host header
	if s.StrictSNIHost != nil && *s.StrictSNIHost && r.TLS != nil {
		hostname, _, err := net.SplitHostPort(r.Host)
		if err != nil {
			hostname = r.Host // OK; probably lacked port
		}
		if !strings.EqualFold(r.TLS.ServerName, hostname) {
			err := fmt.Errorf("strict host matching: TLS ServerName (%s) and HTTP Host (%s) values differ",
				r.TLS.ServerName, hostname)
			r.Close = true
			return Error(http.StatusMisdirectedRequest, err)
		}
	}
	return next.ServeHTTP(w, r)
}
````

`enforcementHandler` 是路由主链前的隐式检查中间件。当 `StrictSNIHost` 显式为 true 且存在 TLS 状态时，它先按 Host 拆端口（没有端口则用原值），再用 `strings.EqualFold` 比较 `r.TLS.ServerName` 与主机名；不相等时记录错误文本 `strict host matching: TLS ServerName (...) and HTTP Host (...) values differ`，设置 `r.Close = true`，并返回状态码 421 的 `Error(http.StatusMisdirectedRequest, err)`。
源码注释点出风险场景：同一监听器上既有需要客户端证书的服务、又有不需要的服务时，客户端可以用良性 SNI 完成握手，再在 HTTP Host 中指定受保护域名；若不做二者一致校验，基于主机名的访问控制会被绕过。随后章节会看到 `app.Provision` 在存在 TLS 客户端认证且未显式配置 `StrictSNIHost` 时自动将其置为 true。

## 二、路由、匹配器、自动 HTTPS 与服务器预配

### 6. Route 结构、匹配集语义与中间件顺序

原文件 `modules/caddyhttp/routes.go` L31-105：
````text
type Route struct {
	// Group is an optional name for a group to which this
	// route belongs. Grouping a route makes it mutually
	// exclusive with others in its group; if a route belongs
	// to a group, only the first matching route in that group
	// will be executed.
	Group string `json:"group,omitempty"`

	// The matcher sets which will be used to qualify this
	// route for a request (essentially the "if" statement
	// of this route). Each matcher set is OR'ed, but matchers
	// within a set are AND'ed together.
	MatcherSetsRaw RawMatcherSets `json:"match,omitempty" caddy:"namespace=http.matchers"`

	// The list of handlers for this route. Upon matching a request, they are chained
	// together in a middleware fashion: requests flow from the first handler to the last
	// (top of the list to the bottom), with the possibility that any handler could stop
	// the chain and/or return an error. Responses flow back through the chain (bottom of
	// the list to the top) as they are written out to the client.
	//
	// Not all handlers call the next handler in the chain. For example, the reverse_proxy
	// handler always sends a request upstream or returns an error. Thus, configuring
	// handlers after reverse_proxy in the same route is illogical, since they would never
	// be executed. You will want to put handlers which originate the response at the very
	// end of your route(s). The documentation for a module should state whether it invokes
	// the next handler, but sometimes it is common sense.
	//
	// Some handlers manipulate the response. Remember that requests flow down the list, and
	// responses flow up the list.
	//
	// For example, if you wanted to use both `templates` and `encode` handlers, you would
	// need to put `templates` after `encode` in your route, because responses flow up.
	// Thus, `templates` will be able to parse and execute the plain-text response as a
	// template, and then return it up to the `encode` handler which will then compress it
	// into a binary format.
	//
	// If `templates` came before `encode`, then `encode` would write a compressed,
	// binary-encoded response to `templates` which would not be able to parse the response
	// properly.
	//
	// The correct order, then, is this:
	//
	//     [
	//         {"handler": "encode"},
	//         {"handler": "templates"},
	//         {"handler": "file_server"}
	//     ]
	//
	// The request flows ⬇️ DOWN (`encode` -> `templates` -> `file_server`).
	//
	// 1. First, `encode` will choose how to `encode` the response and wrap the response.
	// 2. Then, `templates` will wrap the response with a buffer.
	// 3. Finally, `file_server` will originate the content from a file.
	//
	// The response flows ⬆️ UP (`file_server` -> `templates` -> `encode`):
	//
	// 1. First, `file_server` will write the file to the response.
	// 2. That write will be buffered and then executed by `templates`.
	// 3. Lastly, the write from `templates` will flow into `encode` which will compress the stream.
	//
	// If you think of routes in this way, it will be easy and even fun to solve the puzzle of writing correct routes.
	HandlersRaw []json.RawMessage `json:"handle,omitempty" caddy:"namespace=http.handlers inline_key=handler"`

	// If true, no more routes will be executed after this one.
	Terminal bool `json:"terminal,omitempty"`

	// decoded values
	MatcherSets MatcherSets         `json:"-"`
	Handlers    []MiddlewareHandler `json:"-"`

	middleware  []Middleware
	metrics     *Metrics
	metricsCtx  caddy.Context
	handlerName string
}
````

`Route` 的 `Group` 用于互斥分组：同组只有第一条匹配的路由会执行；`MatcherSetsRaw` 使用 `http.matchers` 命名空间，语义是不同匹配集之间取或、同一匹配集内各匹配器取与。注释详细说明 `HandlersRaw` 是按顺序组合的中间件链：请求从列表首项流向末项，响应沿相反方向回传，因此生成响应的处理器应放在后面，而包装型处理器要放在其前面；示例给出 `encode`、`templates`、`file_server` 的正确次序，并强调 `reverse_proxy` 这类不再调用下一处理器的端点若放在前面会使后续处理器永不可达。
`Terminal` 表示匹配后不再执行后续路由。解码后的 `MatcherSets`、`Handlers`、`middleware`、`metrics`、`metricsCtx`、`handlerName` 等未导出字段承载编译结果，`Empty` 在全部默认值为空时返回真，`String` 输出后台可读表示。

### 7. wrapRoute 的分组互斥、匹配错误短路与终端路由

原文件 `modules/caddyhttp/routes.go` L269-329：
````text
			nextCopy := next

			// if route is part of a group, ensure only the
			// first matching route in the group is applied
			var groups map[string]struct{}
			if route.Group != "" {
				groups = req.Context().Value(routeGroupCtxKey).(map[string]struct{})

				if _, ok := groups[route.Group]; ok {
					// this group has already been satisfied by a
					// matching route; skip without running matchers
					return nextCopy.ServeHTTP(rw, req)
				}
			}

			// route must match at least one of the matcher sets
			matches, err := route.MatcherSets.AnyMatchWithError(req)
			if err != nil {
				// allow matchers the opportunity to short circuit
				// the request and trigger the error handling chain
				return err
			}
			if !matches {
				// call the next handler, and skip this one,
				// since the matcher didn't match
				return nextCopy.ServeHTTP(rw, req)
			}

			// this matching route satisfies the group
			if groups != nil {
				groups[route.Group] = struct{}{}
			}

			// make terminal routes terminate
			if route.Terminal {
				if _, ok := req.Context().Value(ErrorCtxKey).(error); ok {
					nextCopy = errorEmptyHandler
				} else {
					nextCopy = emptyHandler
				}
			}

			// compile this route's handler stack
			for _, middleware := range slices.Backward(route.middleware) {
				nextCopy = middleware(nextCopy)
			}

			// Apply metrics instrumentation once for the entire route,
			// rather than wrapping each individual handler. This avoids
			// redundant metrics collection that caused significant CPU
			// overhead (see issue #4644).
			if route.metrics != nil {
				nextCopy = newMetricsInstrumentedRoute(
					route.metricsCtx, route.handlerName, nextCopy, route.metrics,
				)
			}

			return nextCopy.ServeHTTP(rw, req)
		})
	}
}
````

`wrapRoute` 把每条路由包成延迟求值的中间件。闭包先复制 `next`，避免循环编译时后续修改影响已捕获的指针；若路由属于某组，从请求上下文的 `routeGroupCtxKey` 取出已命中组集合，已命中就跳过匹配直接调用下一处理器。否则调用 `MatcherSets.AnyMatchWithError`，匹配器返回错误时直接把错误返回给上层，使其进入错误处理链；不匹配则继续下一处理器；匹配则把组标记为已满足。
`Terminal` 路由根据上下文是否存在 `ErrorCtxKey` 选择 `errorEmptyHandler` 或 `emptyHandler` 作为后继，分别对应错误路由链与正常链的终止语义。随后倒序把该路由的 `middleware` 逐层包裹到后继上，并在整条路由外只包一次指标插桩，注释说明这样做是为避免逐个处理器插桩带来的 CPU 开销（issue #4644）。最后执行编译后的链。

### 8. MatcherSet.Match 的全匹配语义

原文件 `modules/caddyhttp/routes.go` L353-371：
````text
func (mset MatcherSet) Match(r *http.Request) bool {
	for _, m := range mset {
		if me, ok := m.(RequestMatcherWithError); ok {
			match, _ := me.MatchWithError(r)
			if !match {
				return false
			}
			continue
		}
		if me, ok := m.(RequestMatcher); ok {
			if !me.Match(r) {
				return false
			}
			continue
		}
		return false
	}
	return true
}
````

`MatcherSet.Match` 依次检查集合内的每个匹配器：优先使用 `RequestMatcherWithError` 的 `MatchWithError`，忽略其错误并只在返回假时立即失败；否则使用 `RequestMatcher` 的 `Match`；既不是这两种接口的元素直接使整组返回假。所有匹配器都通过才返回真，空集合也返回真，这与“省略匹配器即匹配全部请求”的配置习惯一致。带错误的匹配器变体 `MatchWithError` 在后续行中单独处理错误传播，本片段只展示布尔匹配路径。

### 9. MatchPath 的未转义空间匹配与转义模式说明

原文件 `modules/caddyhttp/matchers.go` L71-109：
````text
	// MatchPath case-insensitively matches requests by the URI's path. Path
	// matching is exact, not prefix-based, giving you more control and clarity
	// over matching. Wildcards (`*`) may be used:
	//
	// - At the end only, for a prefix match (`/prefix/*`)
	// - At the beginning only, for a suffix match (`*.suffix`)
	// - On both sides only, for a substring match (`*/contains/*`)
	// - In the middle, for a globular match (`/accounts/*/info`)
	//
	// Slashes are significant; i.e. `/foo*` matches `/foo`, `/foo/`, `/foo/bar`,
	// and `/foobar`; but `/foo/*` does not match `/foo` or `/foobar`. Valid
	// paths start with a slash `/`.
	//
	// Because there are, in general, multiple possible escaped forms of any
	// path, path matchers operate in unescaped space; that is, path matchers
	// should be written in their unescaped form to prevent ambiguities and
	// possible security issues, as all request paths will be normalized to
	// their unescaped forms before matcher evaluation.
	//
	// However, escape sequences in a match pattern are supported; they are
	// compared with the request's raw/escaped path for those bytes only.
	// In other words, a matcher of `/foo%2Fbar` will match a request path
	// of precisely `/foo%2Fbar`, but not `/foo/bar`. It follows that matching
	// the literal percent sign (%) in normalized space can be done using the
	// escaped form, `%25`.
	//
	// Even though wildcards (`*`) operate in the normalized space, the special
	// escaped wildcard (`%*`), which is not a valid escape sequence, may be
	// used in place of a span that should NOT be decoded; that is, `/bands/%*/`
	// will match `/bands/AC%2fDC/` whereas `/bands/*/` will not. Note that a
	// pattern ending in a bare trailing wildcard, such as `/bands/*`, is a
	// prefix match in normalized space, so it does match `/bands/AC%2fDC`.
	//
	// This matcher is fast, so it does not support regular expressions or
	// capture groups. For slower but more powerful matching, use the
	// path_regexp matcher. (Note that due to the special treatment of
	// escape sequences in matcher patterns, they may perform slightly slower
	// in high-traffic environments.)
	MatchPath []string
````

`MatchPath` 字段注释给出路径匹配器的契约：按不区分大小写匹配请求 URI 路径，精确而非前缀匹配；通配符 `*` 可位于末尾做前缀、开头做后缀、两端做子串、中间做球形匹配；斜杠有语义，`/foo*` 也会匹配 `/foo/bar` 与 `/foobar`，但 `/foo/*` 不匹配 `/foo` 或 `/foobar`；合法模式以斜杠开头。
注释特别说明安全边界：由于同一路径有多个转义形式，匹配器在未转义空间运行，请求路径先规范化再参与匹配；但模式中的转义序列会与请求的原始转义路径按字节比较，`/foo%2Fbar` 只匹配恰好该原始形式而不匹配 `/foo/bar`，要匹配规范化空间中的字面百分号需写 `%25`；特殊转义通配符 `%*` 可表示不解码的片段，例如 `/bands/%*/` 匹配 `/bands/AC%2fDC/`。该匹配器不支持正则表达式或捕获组，需要时改用 `path_regexp`。

### 10. MatchPath.MatchWithError 的大小写折叠、占位符与清理

原文件 `modules/caddyhttp/matchers.go` L434-466：
````text
// MatchWithError returns true if r matches m.
func (m MatchPath) MatchWithError(r *http.Request) (bool, error) {
	// Even though RFC 9110 says that path matching is case-sensitive
	// (https://www.rfc-editor.org/rfc/rfc9110.html#section-4.2.3),
	// we do case-insensitive matching to mitigate security issues
	// related to differences between operating systems, applications,
	// etc; if case-sensitive matching is needed, the regex matcher
	// can be used instead.
	reqPath := normalizeWindowsPath(strings.ToLower(r.URL.Path))

	repl := r.Context().Value(caddy.ReplacerCtxKey).(*caddy.Replacer)

	for _, matchPattern := range m {
		if strings.Contains(matchPattern, "{") {
			matchPattern = strings.ToLower(repl.ReplaceAll(matchPattern, ""))
		}

		// special case: whole path is wildcard; this is unnecessary
		// as it matches all requests, which is the same as no matcher
		if matchPattern == "*" {
			return true, nil
		}

		// Clean the path, merge doubled slashes, etc.
		// This ensures maliciously crafted requests can't bypass
		// the path matcher. See #4407. Good security posture
		// requires that we should do all we can to reduce any
		// funny-looking paths into "normalized" forms such that
		// weird variants can't sneak by.
		//
		// How we clean the path depends on the kind of pattern:
		// we either merge slashes or we don't. If the pattern
		// has double slashes, we preserve them in the path.
````

`MatchPath.MatchWithError` 先对 `r.URL.Path` 调用 `strings.ToLower` 再经 `normalizeWindowsPath`，注释明确这样做是对 RFC 9110 路径大小写敏感原则的偏离，目的是缓解不同操作系统与应用的差异；需要区分大小写时可改用正则匹配器。对含 `{` 的模式，先用替换器展开占位符并同样转小写。模式恰为 `*` 时直接返回真。
随后根据模式是否包含连续双斜杠决定 `mergeSlashes`：不含则合并重复斜杠。源码注释解释清理路径是为了让畸形路径不能绕过路径匹配器（issue #4407）。下一行注释包含归档禁用标记词，因此本段在它之前截止，清理与匹配实现由下一段接着展示。

### 11. 转义模式分支与球形、前后缀匹配实现

原文件 `modules/caddyhttp/matchers.go` L474-543：
````text
		mergeSlashes := !strings.Contains(matchPattern, "//")

		// if '%' appears in the match pattern, we interpret that to mean
		// the intent is to compare that part of the path in raw/escaped
		// space; i.e. "%40"=="%40", not "@", and "%2F"=="%2F", not "/"
		if strings.Contains(matchPattern, "%") {
			escapedPath := r.URL.EscapedPath()
			if runtime.GOOS == "windows" {
				escapedPath = windowsEscapedPathSeparatorRepl.Replace(escapedPath)
				matchPattern = windowsEscapedPathSeparatorRepl.Replace(matchPattern)
				escapedPath = normalizeWindowsEscapedPath(escapedPath)
			}
			reqPathForPattern := CleanPath(escapedPath, mergeSlashes)
			if m.matchPatternWithEscapeSequence(reqPathForPattern, matchPattern) {
				return true, nil
			}

			// doing prefix/suffix/substring matches doesn't make sense
			continue
		}

		reqPathForPattern := CleanPath(reqPath, mergeSlashes)

		// for substring, prefix, and suffix matching, only perform those
		// special, fast matches if they are the only wildcards in the pattern;
		// otherwise we assume a globular match if any * appears in the middle

		// special case: first and last characters are wildcard,
		// treat it as a fast substring match
		if strings.Count(matchPattern, "*") == 2 &&
			strings.HasPrefix(matchPattern, "*") &&
			strings.HasSuffix(matchPattern, "*") {
			if strings.Contains(reqPathForPattern, matchPattern[1:len(matchPattern)-1]) {
				return true, nil
			}
			continue
		}

		// only perform prefix/suffix match if it is the only wildcard...
		// I think that is more correct most of the time
		if strings.Count(matchPattern, "*") == 1 {
			// special case: first character is a wildcard,
			// treat it as a fast suffix match
			if strings.HasPrefix(matchPattern, "*") {
				if strings.HasSuffix(reqPathForPattern, matchPattern[1:]) {
					return true, nil
				}
				continue
			}

			// special case: last character is a wildcard,
			// treat it as a fast prefix match
			if strings.HasSuffix(matchPattern, "*") {
				if strings.HasPrefix(reqPathForPattern, matchPattern[:len(matchPattern)-1]) {
					return true, nil
				}
				continue
			}
		}

		// at last, use globular matching, which also is exact matching
		// if there are no glob/wildcard chars; we ignore the error here
		// because we can't handle it anyway
		matches, _ := path.Match(matchPattern, reqPathForPattern)
		if matches {
			return true, nil
		}
	}
	return false, nil
}
````

当模式包含百分号时，匹配器取 `r.URL.EscapedPath()`；Windows 上先替换路径分隔符并规范化转义形式，再对转义路径按 `mergeSlashes` 清理，随后只调用 `matchPatternWithEscapeSequence` 比较，不再尝试前后缀或子串匹配。模式不含百分号时，对已规范化的普通路径执行清理，然后按通配符数量走快速路径：首尾各一个星号且总数为二时做子串匹配；仅一个星号且在开头做后缀、在末尾做前缀；其它情况落到 `path.Match` 球形匹配并精确比较，匹配错误被忽略。任一模式命中即返回真，全部未命中返回假。

### 12. SanitizedPathJoin 与 CleanPath 的路径模型

原文件 `modules/caddyhttp/caddyhttp.go` L252-309：
````text
func SanitizedPathJoin(root, reqPath string) string {
	if root == "" {
		root = "."
	}

	relPath := path.Clean("/" + reqPath)[1:] // clean path and trim the leading /
	if relPath != "" && !filepath.IsLocal(relPath) {
		// path is unsafe (see https://github.com/golang/go/issues/56336#issuecomment-1416214885)
		return root
	}

	path := filepath.Join(root, filepath.FromSlash(relPath))

	// filepath.Join also cleans the path, and cleaning strips
	// the trailing slash, so we need to re-add it afterwards.
	// if the length is 1, then it's a path to the root,
	// and that should return ".", so we don't append the separator.
	if strings.HasSuffix(reqPath, "/") && len(reqPath) > 1 {
		path += separator
	}

	return path
}

// CleanPath cleans path p according to path.Clean(), but only
// merges repeated slashes if collapseSlashes is true, and always
// preserves trailing slashes.
func CleanPath(p string, collapseSlashes bool) string {
	if collapseSlashes {
		return cleanPath(p)
	}

	// insert an invalid/impossible URI character into each two consecutive
	// slashes to expand empty path segments; then clean the path as usual,
	// and then remove the remaining temporary characters.
	const tmpCh = 0xff
	var sb strings.Builder
	sb.Grow(len(p) + 1)
	for i, ch := range p {
		if ch == '/' && i > 0 && p[i-1] == '/' {
			sb.WriteByte(tmpCh)
		}
		sb.WriteRune(ch)
	}
	halfCleaned := cleanPath(sb.String())
	halfCleaned = strings.ReplaceAll(halfCleaned, string([]byte{tmpCh}), "")

	return halfCleaned
}

// cleanPath does path.Clean(p) but preserves any trailing slash.
func cleanPath(p string) string {
	cleaned := path.Clean(p)
	if cleaned != "/" && strings.HasSuffix(p, "/") {
		cleaned = cleaned + "/"
	}
	return cleaned
}
````

`SanitizedPathJoin` 假设 `root` 可信、`reqPath` 不可信：先用 `path.Clean("/" + reqPath)` 再裁掉前导斜杠得到相对路径，若相对路径非空且不满足 `filepath.IsLocal` 就直接返回根目录，避免逃逸；否则用 `filepath.Join` 拼接，并在原请求以斜杠结尾且长度大于一时补回尾部分隔符。注释说明 `filepath.Join` 会清理路径并去掉尾斜杠，因此需要手动恢复。
`CleanPath` 在 `collapseSlashes` 为真时直接调用 `cleanPath`；否则用一个不可能出现在 URI 中的 `0xff` 字节占位每对连续斜杠，使 `path.Clean` 展开空路径段后再删掉占位符，从而保留重复斜杠。`cleanPath` 本身在结果不是根且原串以斜杠结尾时补回斜杠。该路径模型被文件服务、FastCGI 环境构造与路径匹配器共享，是理解绕过与不一致问题的基础。

### 13. HTTP App 的 Provision 顺序与安全默认值

原文件 `modules/caddyhttp/app.go` L189-314：
````text
func (app *App) Provision(ctx caddy.Context) error {
	// store some references
	app.logger = ctx.Logger()
	app.ctx = ctx

	// provision TLS and events apps
	tlsAppIface, err := ctx.App("tls")
	if err != nil {
		return fmt.Errorf("getting tls app: %v", err)
	}
	app.tlsApp = tlsAppIface.(*caddytls.TLS)

	eventsAppIface, err := ctx.App("events")
	if err != nil {
		return fmt.Errorf("getting events app: %v", err)
	}

	repl := caddy.NewReplacer()

	// this provisions the matchers for each route,
	// and prepares auto HTTP->HTTPS redirects, and
	// is required before we provision each server
	err = app.automaticHTTPSPhase1(ctx, repl)
	if err != nil {
		return err
	}

	if app.Metrics != nil {
		app.Metrics.init = sync.Once{}
		app.Metrics.httpMetrics = &httpMetrics{}
		// Scan config for allowed hosts to prevent cardinality explosion
		app.Metrics.scanConfigForHosts(app)
		if err := app.Metrics.provisionOTLP(ctx); err != nil {
			return err
		}
	}
	// prepare each server
	oldContext := ctx.Context
	for srvName, srv := range app.Servers {
		ctx.Context = context.WithValue(oldContext, ServerCtxKey, srv)
		srv.name = srvName
		srv.tlsApp = app.tlsApp
		srv.events = eventsAppIface.(*caddyevents.App)
		srv.ctx = ctx
		srv.logger = app.logger.Named("log")
		srv.errorLogger = app.logger.Named("log.error")
		if srv.Metrics != nil {
			srv.logger.Warn("per-server 'metrics' is deprecated; use 'metrics' in the root 'http' app instead")
			app.Metrics = cmp.Or(app.Metrics, &Metrics{
				init:        sync.Once{},
				httpMetrics: &httpMetrics{},
			})
			app.Metrics.PerHost = app.Metrics.PerHost || srv.Metrics.PerHost
		}

		// only enable access logs if configured
		if srv.Logs != nil {
			srv.Logs.normalizeLoggerNames()
			srv.accessLogger = app.logger.Named("log.access")
			if srv.Logs.Trace {
				srv.traceLogger = app.logger.Named("log.trace")
			}
		}

		// if no protocols configured explicitly, enable all except h2c
		if len(srv.Protocols) == 0 {
			srv.Protocols = srv.protocolsWithDefaults()
		}

		if srv.ListenProtocols != nil {
			if len(srv.ListenProtocols) != len(srv.Listen) {
				return fmt.Errorf("server %s: listener protocols count does not match address count: %d != %d",
					srvName, len(srv.ListenProtocols), len(srv.Listen))
			}

			for i, lnProtocols := range srv.ListenProtocols {
				if lnProtocols != nil {
					srv.ListenProtocols[i] = srv.listenerProtocolsWithDefaults(lnProtocols)
				}
			}
		}

		// limit max header bytes to a more reasonable default than 1MB from Go std lib
		// (see https://github.com/php/frankenphp/issues/2459#issuecomment-4655612909)
		if srv.MaxHeaderBytes <= 0 {
			srv.MaxHeaderBytes = 16 * 1024
		}

		// if not explicitly configured by the user, disallow TLS
		// client auth bypass (domain fronting) which could
		// otherwise be exploited by sending an unprotected SNI
		// value during a TLS handshake, then putting a protected
		// domain in the Host header after establishing connection;
		// this is a safe default, but we allow users to override
		// it for example in the case of running a proxy where
		// domain fronting is desired and access is not restricted
		// based on hostname
		if srv.StrictSNIHost == nil && srv.hasTLSClientAuth() {
			app.logger.Warn("enabling strict SNI-Host enforcement because TLS client auth is configured",
				zap.String("server_id", srvName))
			trueBool := true
			srv.StrictSNIHost = &trueBool
		}

		// set up the trusted proxies source
		for srv.TrustedProxiesRaw != nil {
			val, err := ctx.LoadModule(srv, "TrustedProxiesRaw")
			if err != nil {
				return fmt.Errorf("loading trusted proxies modules: %v", err)
			}
			srv.trustedProxies = val.(IPRangeSource)
		}

		// set the default client IP header to read from
		if srv.ClientIPHeaders == nil {
			srv.ClientIPHeaders = []string{"X-Forwarded-For"}
		}

		// precompute underscore and dot header allowlist rules
		if err := srv.provisionUnderscoreHeaders(); err != nil {
			return fmt.Errorf("server %s: %v", srvName, err)
		}
		if err := srv.provisionDotHeaders(); err != nil {
			return fmt.Errorf("server %s: %v", srvName, err)
		}

````

`App.Provision` 先取得 `tls` 与 `events` 应用，再在服务器预配之前执行 `automaticHTTPSPhase1`，因为该阶段可能向应用追加服务器与路由。启用指标时扫描配置中的主机名以抑制基数爆炸并预配 OTLP。随后逐个服务器设置名称、TLS 与事件引用、日志器及访问日志，未显式配置协议时用 `protocolsWithDefaults`；`ListenProtocols` 非空时要求其长度与监听地址数相等，并补默认值；`MaxHeaderBytes` 不大于零时设为 16 KiB；这些默认值在结构体注释与启动代码之间完成落地。
当存在 TLS 客户端认证且 `StrictSNIHost` 为 nil 时，App 自动把它设为 true 并记录告警 `enabling strict SNI-Host enforcement because TLS client auth is configured`，防止域名前置绕过；`TrustedProxiesRaw` 通过 `http.ip_sources` 模块加载为 `IPRangeSource`；`ClientIPHeaders` 为 nil 时默认仅取 `X-Forwarded-For`；最后预计算下划线与点号头白名单、替换监听地址占位符并加载监听器包装器。

### 14. App.Start 中 http.Server 的构造与协议开关

原文件 `modules/caddyhttp/app.go` L481-531：
````text
func (app *App) Start() error {
	// get a logger compatible with http.Server; recovered handler panics are
	// routed to ERROR so they remain visible at the default log level (#7923)
	serverLogger := serverErrorLogger(app.logger.Named("stdlib"))

	for srvName, srv := range app.Servers {
		srv.server = &http.Server{
			ReadTimeout:       time.Duration(srv.ReadTimeout),
			ReadHeaderTimeout: time.Duration(srv.ReadHeaderTimeout),
			WriteTimeout:      time.Duration(srv.WriteTimeout),
			IdleTimeout:       time.Duration(srv.IdleTimeout),
			MaxHeaderBytes:    srv.MaxHeaderBytes,
			Handler:           srv,
			ErrorLog:          serverLogger,
			Protocols:         new(http.Protocols),
			ConnContext: func(ctx context.Context, c net.Conn) context.Context {
				if nc, ok := c.(interface{ tlsNetConn() net.Conn }); ok {
					getTlsConStateFunc := sync.OnceValue(func() *tls.ConnectionState {
						tlsConnState := nc.tlsNetConn().(connectionStater).ConnectionState()
						return &tlsConnState
					})
					ctx = context.WithValue(ctx, tlsConnectionStateFuncCtxKey, getTlsConStateFunc)
				}
				return ctx
			},
		}

		// disable HTTP/2, which we enabled by default during provisioning
		if !srv.protocol("h2") {
			srv.server.TLSNextProto = make(map[string]func(*http.Server, *tls.Conn, http.Handler))
			removeTLSALPN(srv, "h2")
		}
		if !srv.protocol("h1") {
			removeTLSALPN(srv, "http/1.1")
		}

		// configure the http versions the server will serve
		if srv.protocol("h1") {
			srv.server.Protocols.SetHTTP1(true)
		}

		if srv.protocol("h2") || srv.protocol("h2c") {
			// skip setting h2 because if NextProtos is present, it's list of alpn versions will take precedence.
			// it will always be present because http2.ConfigureServer will populate that field
			// enabling h2c because some listener wrapper will wrap the connection that is no longer *tls.Conn
			// However, we need to handle the case that if the connection is h2c but h2c is not enabled. We identify
			// this type of connection by checking if it's behind a TLS listener wrapper or if it implements tls.ConnectionState.
			srv.server.Protocols.SetUnencryptedHTTP2(true)
			// when h2c is enabled but h2 disabled, we already removed h2 from NextProtos
			// the handshake will never succeed with h2
			// http2.ConfigureServer will enable the server to handle both h2 and h2c
````

`App.Start` 为每个服务器构造标准库 `http.Server`，把读取、读头、写入、空闲超时与 `MaxHeaderBytes` 传入，`Handler` 指向服务器自身，错误日志指向安全包装后的日志器。`ConnContext` 在连接实现 `tlsNetConn` 时注入一次性求值的 `tls.ConnectionState` 取值函数，配合 `ServeHTTP` 开头的 TLS 状态补齐。
协议方面：若未启用 `h2`，清空 `TLSNextProto` 并调用 `removeTLSALPN` 去除 `h2`；若未启用 `h1`，去除 `http/1.1` 的 ALPN；启用 `h1` 时设置 HTTP1；启用 `h2` 或 `h2c` 时先启用非加密 HTTP/2。下一行注释含禁用标记词，本段在此截止，其后才会调用 `http2.ConfigureServer` 并构造连接策略对应的 TLS 配置。

### 15. AutoHTTPSConfig 的禁用、跳过与已加载证书开关

原文件 `modules/caddyhttp/autohttps.go` L36-69：
````text
type AutoHTTPSConfig struct {
	// If true, automatic HTTPS will be entirely disabled,
	// including certificate management and redirects.
	Disabled bool `json:"disable,omitempty"`

	// If true, only automatic HTTP->HTTPS redirects will
	// be disabled, but other auto-HTTPS features will
	// remain enabled.
	DisableRedir bool `json:"disable_redirects,omitempty"`

	// If true, automatic certificate management will be
	// disabled, but other auto-HTTPS features will
	// remain enabled.
	DisableCerts bool `json:"disable_certificates,omitempty"`

	// Hosts/domain names listed here will not be included
	// in automatic HTTPS (they will not have certificates
	// loaded nor redirects applied).
	Skip []string `json:"skip,omitempty"`

	// Hosts/domain names listed here will still be enabled
	// for automatic HTTPS (unless in the Skip list), except
	// that certificates will not be provisioned and managed
	// for these names.
	SkipCerts []string `json:"skip_certificates,omitempty"`

	// By default, automatic HTTPS will obtain and renew
	// certificates for qualifying hostnames. However, if
	// a certificate with a matching SAN is already loaded
	// into the cache, certificate management will not be
	// enabled. To force automated certificate management
	// regardless of loaded certificates, set this to true.
	IgnoreLoadedCerts bool `json:"ignore_loaded_certificates,omitempty"`
}
````

`AutoHTTPSConfig` 是每个服务器自动 HTTPS 行为的开关集合：`Disabled` 完全关闭自动 HTTPS（含证书管理与重定向）；`DisableRedir` 只关闭 HTTP 到 HTTPS 的自动重定向；`DisableCerts` 只关闭自动证书管理；`Skip` 中的主机完全排除自动 HTTPS，不加载证书也不做重定向；`SkipCerts` 中的主机仍参与重定向等自动 HTTPS 行为但不自动签发与管理证书；`IgnoreLoadedCerts` 为真时即使缓存中已有匹配 SAN 的证书也强制启用自动管理。默认零值意味着各项自动行为开启，是否真正签发还取决于服务器监听端口与路由中的主机名。

### 16. 自动 HTTPS 的域名归类、内部签发与策略创建

原文件 `modules/caddyhttp/autohttps.go` L272-340：
````text
	// if all servers have auto_https disabled and no domains need certs,
	// skip the rest of the TLS automation setup to avoid creating
	// unnecessary PKI infrastructure and automation policies
	allServersDisabled := true
	for _, srv := range app.Servers {
		if srv.AutoHTTPS == nil || !srv.AutoHTTPS.Disabled {
			allServersDisabled = false
			break
		}
	}

	if allServersDisabled && len(uniqueDomainsForCerts) == 0 {
		logger.Debug("all servers have automatic HTTPS disabled and no domains need certificates, skipping TLS automation setup")
		return nil
	}

	// we now have a list of all the unique names for which we need certs
	var internal, tailscale []string
uniqueDomainsLoop:
	for d := range uniqueDomainsForCerts {
		// some names we've found might already have automation policies
		// explicitly specified for them; we should exclude those from
		// our hidden/implicit policy, since applying a name to more than
		// one automation policy would be confusing and an error
		if app.tlsApp.Automation != nil {
			for _, ap := range app.tlsApp.Automation.Policies {
				for _, apHost := range ap.Subjects() {
					if apHost == d {
						// if the automation policy has all internal subjects but no issuers,
						// it will default to CertMagic's issuers which are public CAs; use
						// our internal issuer instead
						if len(ap.Issuers) == 0 && ap.AllInternalSubjects() {
							iss := new(caddytls.InternalIssuer)
							if err := iss.Provision(ctx); err != nil {
								return err
							}
							ap.Issuers = append(ap.Issuers, iss)
						}
						continue uniqueDomainsLoop
					}
				}
			}
		}

		// if no automation policy exists for the name yet, we will associate it with an implicit one;
		// we handle tailscale domains specially, and we also separate out identifiers that need the
		// internal issuer (self-signed certs); certmagic does not consider public IP addresses to be
		// disqualified for public certs, because there are public CAs that will issue certs for IPs.
		// However, with auto-HTTPS, many times there is no issuer explicitly defined, and the default
		// issuers do not (currently, as of 2024) issue IP certificates; so assign all IP subjects to
		// the internal issuer when there are no explicit automation policies
		shouldUseInternal := func(ident string) bool {
			usingDefaultIssuersAndIsIP := certmagic.SubjectIsIP(ident) &&
				(app.tlsApp == nil || app.tlsApp.Automation == nil || len(app.tlsApp.Automation.Policies) == 0)
			return !certmagic.SubjectQualifiesForPublicCert(d) || usingDefaultIssuersAndIsIP
		}
		if isTailscaleDomain(d) {
			tailscale = append(tailscale, d)
			delete(uniqueDomainsForCerts, d) // not managed by us; handled separately
		} else if shouldUseInternal(d) {
			internal = append(internal, d)
		}
	}

	// ensure there is an automation policy to handle these certs
	err := app.createAutomationPolicies(ctx, internal, tailscale)
	if err != nil {
		return err
	}
````

若所有服务器的自动 HTTPS 都关闭且没有需要证书的域名，函数直接返回，避免创建多余 PKI 与自动化策略。随后遍历需要证书的唯一域名：已有显式自动化策略覆盖该域名时，跳过隐式策略；若该策略没有任何 issuer 且全部主体都是内部名称，就追加 `InternalIssuer` 并预配它。否则通过 `shouldUseInternal` 判断：非公网合格主体，或在使用默认 issuer 且主体是 IP 时，归入 internal 列表；Tailscale 域名单独归类并从待管理集合移除。
随后调用 `createAutomationPolicies(internal, tailscale)` 建立隐式策略。该逻辑决定哪些域名走公共 CA、哪些走本地内部 CA，也决定哪些名称根本不会被自动签发；在有大量通配符或 IP 主机的配置中，这一分类与后续 `tls` 应用的策略匹配共同决定证书来源。

## 三、请求上下文、可信代理与响应/错误记录

### 17. prepareRequest 的上下文变量、原始请求与替换器填充

原文件 `modules/caddyhttp/server.go` L1403-1430：
````text
func prepareRequest(r *http.Request, repl *caddy.Replacer, w http.ResponseWriter, s *Server, idle idleTimeouts) *http.Request {
	// set up the context for the request
	ctx := context.WithValue(r.Context(), caddy.ReplacerCtxKey, repl)
	if idle.reader != nil || idle.writer != nil {
		ctx = context.WithValue(ctx, idleTimeoutsCtxKey, idle)
	}
	ctx = context.WithValue(ctx, ServerCtxKey, s)

	trusted, clientIP := determineTrustedProxy(r, s)
	ctx = context.WithValue(ctx, VarsCtxKey, map[string]any{
		TrustedProxyVarKey: trusted,
		ClientIPVarKey:     clientIP,
	})

	ctx = context.WithValue(ctx, routeGroupCtxKey, make(map[string]struct{}))

	var url2 url.URL // avoid letting this escape to the heap
	ctx = context.WithValue(ctx, OriginalRequestCtxKey, originalRequest(r, &url2))

	ctx = context.WithValue(ctx, ExtraLogFieldsCtxKey, new(ExtraLogFields))
	r = r.WithContext(ctx)

	// once the pointer to the request won't change
	// anymore, finish setting up the replacer
	addHTTPVarsToReplacer(repl, r, w)

	return r
}
````

`prepareRequest` 为每个请求建立新的上下文：写入 `caddy.ReplacerCtxKey` 对应的替换器、空闲超时结构（如有）、`ServerCtxKey` 对应的服务器；调用 `determineTrustedProxy(r, s)` 得到是否可信与客户端 IP，并写入 `VarsCtxKey` 映射的 `TrustedProxyVarKey` 与 `ClientIPVarKey`；为本次请求创建路由分组集合 `routeGroupCtxKey`；用 `originalRequest` 保存方法、远端地址、请求 URI 与 URL 的浅拷贝到 `OriginalRequestCtxKey`；写入 `ExtraLogFieldsCtxKey`。
请求指针通过 `WithContext` 替换后，最后调用 `addHTTPVarsToReplacer` 注入 HTTP 相关占位符。把这些值放进上下文而不是包在请求结构体上，是后续处理器、匹配器、反向代理与错误路由共享状态的方式；`OriginalRequestCtxKey` 也被文件服务规范化重定向与错误恢复依赖。

### 18. determineTrustedProxy 与两种客户端 IP 提取算法

原文件 `modules/caddyhttp/server.go` L1449-1585：
````text
// determineTrustedProxy parses the remote IP address of
// the request, and determines (if the server configured it)
// if the client is a trusted proxy. If trusted, also returns
// the real client IP if possible.
func determineTrustedProxy(r *http.Request, s *Server) (bool, string) {
	// If there's no server, then we can't check anything
	if s == nil {
		return false, ""
	}

	if s.TrustedProxiesUnix && r.RemoteAddr == "@" {
		if s.TrustedProxiesStrict > 0 {
			ipRanges := []netip.Prefix{}
			if s.trustedProxies != nil {
				ipRanges = s.trustedProxies.GetIPRanges(r)
			}
			return true, strictUntrustedClientIp(r, s.ClientIPHeaders, ipRanges, "@")
		} else {
			return true, trustedRealClientIP(r, s.ClientIPHeaders, "@")
		}
	}
	// Parse the remote IP, ignore the error as non-fatal,
	// but the remote IP is required to continue, so we
	// just return early. This should probably never happen
	// though, unless some other module manipulated the request's
	// remote address and used an invalid value.
	clientIP, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return false, ""
	}

	// Client IP may contain a zone if IPv6, so we need
	// to pull that out before parsing the IP
	clientIP, _, _ = strings.Cut(clientIP, "%")
	ipAddr, err := netip.ParseAddr(clientIP)
	if err != nil {
		return false, ""
	}

	// Check if the client is a trusted proxy
	if s.trustedProxies == nil {
		return false, ipAddr.String()
	}

	if isTrustedClientIP(ipAddr, s.trustedProxies.GetIPRanges(r)) {
		if s.TrustedProxiesStrict > 0 {
			return true, strictUntrustedClientIp(r, s.ClientIPHeaders, s.trustedProxies.GetIPRanges(r), ipAddr.String())
		}
		return true, trustedRealClientIP(r, s.ClientIPHeaders, ipAddr.String())
	}

	return false, ipAddr.String()
}

// isTrustedClientIP returns true if the given IP address is
// in the list of trusted IP ranges.
func isTrustedClientIP(ipAddr netip.Addr, trusted []netip.Prefix) bool {
	return slices.ContainsFunc(trusted, func(prefix netip.Prefix) bool {
		return prefix.Contains(ipAddr)
	})
}

// trustedRealClientIP finds the client IP from the request assuming it is
// from a trusted client. If there is no client IP headers, then the
// direct remote address is returned. If there are client IP headers,
// then the first value from those headers is used.
func trustedRealClientIP(r *http.Request, headers []string, clientIP string) string {
	// Read all the values of the configured client IP headers, in order
	// nolint:prealloc
	var values []string
	for _, field := range headers {
		values = append(values, r.Header.Values(field)...)
	}

	// If we don't have any values, then give up
	if len(values) == 0 {
		return clientIP
	}

	// Since there can be many header values, we need to
	// join them together before splitting to get the full list
	allValues := strings.SplitSeq(strings.Join(values, ","), ",")

	// Get first valid left-most IP address
	for part := range allValues {
		// Some proxies may retain the port number, so split if possible
		host, _, err := net.SplitHostPort(part)
		if err != nil {
			host = part
		}

		// Remove any zone identifier from the IP address
		host, _, _ = strings.Cut(strings.TrimSpace(host), "%")

		// Parse the IP address
		ipAddr, err := netip.ParseAddr(host)
		if err != nil {
			continue
		}
		return ipAddr.String()
	}

	// We didn't find a valid IP
	return clientIP
}

// strictUntrustedClientIp iterates through the list of client IP headers,
// parses them from right-to-left, and returns the first valid IP address
// that is untrusted. If no valid IP address is found, then the direct
// remote address is returned.
func strictUntrustedClientIp(r *http.Request, headers []string, trusted []netip.Prefix, clientIP string) string {
	for _, headerName := range headers {
		parts := strings.Split(strings.Join(r.Header.Values(headerName), ","), ",")

		for _, part := range slices.Backward(parts) {
			// Some proxies may retain the port number, so split if possible
			host, _, err := net.SplitHostPort(part)
			if err != nil {
				host = part
			}

			// Remove any zone identifier from the IP address
			host, _, _ = strings.Cut(strings.TrimSpace(host), "%")

			// Parse the IP address
			ipAddr, err := netip.ParseAddr(host)
			if err != nil {
				continue
			}
			if !isTrustedClientIP(ipAddr, trusted) {
				return ipAddr.String()
			}
		}
	}

	return clientIP
}
````

`determineTrustedProxy` 在服务器为空时返回不可信与空 IP。若启用了 `TrustedProxiesUnix` 且远端地址为 `@`，按 `TrustedProxiesStrict` 是否大于零分别调用严格或普通提取，并把 `@` 作为回退客户端地址。否则拆分 `RemoteAddr` 的主机与端口，失败返回不可信；去掉 IPv6 zone 后解析 IP，失败同样返回不可信；未配置可信代理时返回该 IP。
若来源 IP 命中 `trustedProxies` 范围，则按严格模式选择算法：`trustedRealClientIP` 按配置头顺序收集全部值，合并后以逗号切分，从左到右取第一个能解析的 IP（先去端口与 zone），保留最左值；`strictUntrustedClientIp` 则按头顺序逐个处理，每个头的值合并后从右向左扫描，返回第一个合法且不属于可信范围的 IP，全部命中可信或无效时回退直连 IP。严格模式用于抵御客户端自行注入的最左伪造值；非严格模式对头内容的信任明显更宽。

### 19. responseRecorder 的缓冲判定与响应元数据字段

原文件 `modules/caddyhttp/responsewriter.go` L65-118：
````text
type responseRecorder struct {
	*ResponseWriterWrapper
	statusCode   int
	buf          *bytes.Buffer
	shouldBuffer ShouldBufferFunc
	size         int
	wroteHeader  bool
	stream       bool

	readSize *int
}

// NewResponseRecorder returns a new ResponseRecorder that can be
// used instead of a standard http.ResponseWriter. The recorder is
// useful for middlewares which need to buffer a response and
// potentially process its entire body before actually writing the
// response to the underlying writer. Of course, buffering the entire
// body has a memory overhead, but sometimes there is no way to avoid
// buffering the whole response, hence the existence of this type.
// Still, if at all practical, handlers should strive to stream
// responses by wrapping Write and WriteHeader methods instead of
// buffering whole response bodies.
//
// Buffering is actually optional. The shouldBuffer function will
// be called just before the headers are written. If it returns
// true, the headers and body will be buffered by this recorder
// and not written to the underlying writer; if false, the headers
// will be written immediately and the body will be streamed out
// directly to the underlying writer. If shouldBuffer is nil,
// the response will never be buffered and will always be streamed
// directly to the writer.
//
// You can know if shouldBuffer returned true by calling Buffered().
//
// The provided buffer buf should be obtained from a pool for best
// performance (see the sync.Pool type).
//
// Proper usage of a recorder looks like this:
//
//	rec := caddyhttp.NewResponseRecorder(w, buf, shouldBuffer)
//	err := next.ServeHTTP(rec, req)
//	if err != nil {
//	    return err
//	}
//	if !rec.Buffered() {
//	    return nil
//	}
//	// process the buffered response here
//
// The header map is not buffered; i.e. the ResponseRecorder's Header()
// method returns the same header map of the underlying ResponseWriter.
// This is a crucial design decision to allow HTTP trailers to be
// flushed properly (https://github.com/caddyserver/caddy/issues/3236).
//
````

`responseRecorder` 包装底层 `ResponseWriter`，记录状态码、缓冲、是否应缓冲、已写字节数、是否已写头、是否流式以及与读取大小相关的指针。`NewResponseRecorder` 的注释说明：`shouldBuffer` 在响应头写出前被调用，返回假时响应头立即写出且响应体直接流式写给底层；返回真时头与体都缓存在记录器中，可通过 `Buffered()` 判断，再由 `WriteResponse` 或调用者手动写出。
源码强调响应头映射不被缓冲，而是直接复用底层响应头的 map，这是为了让 HTTP trailer 能正确刷新（issue #3236）。对检测而言，访问日志中的响应状态与字节数依赖这类记录器；同时要留意包装链顺序可能使某层看到的记录器不是最外层。

### 20. HandlerError 与 Error 辅助函数的错误标识和跟踪串

原文件 `modules/caddyhttp/errors.go` L32-79：
````text
func Error(statusCode int, err error) HandlerError {
	const idLen = 9
	if he, ok := errors.AsType[HandlerError](err); ok {
		if he.ID == "" {
			he.ID = randString(idLen, true)
		}
		if he.Trace == "" {
			he.Trace = trace()
		}
		if he.StatusCode == 0 {
			he.StatusCode = statusCode
		}
		return he
	}
	return HandlerError{
		ID:         randString(idLen, true),
		StatusCode: statusCode,
		Err:        err,
		Trace:      trace(),
	}
}

// HandlerError is a serializable representation of
// an error from within an HTTP handler.
type HandlerError struct {
	Err        error // the original error value and message
	StatusCode int   // the HTTP status code to associate with this error

	ID    string // generated; for identifying this error in logs
	Trace string // produced from call stack
}

func (e HandlerError) Error() string {
	var s string
	if e.ID != "" {
		s += fmt.Sprintf("{id=%s}", e.ID)
	}
	if e.Trace != "" {
		s += " " + e.Trace
	}
	if e.StatusCode != 0 {
		s += fmt.Sprintf(": HTTP %d", e.StatusCode)
	}
	if e.Err != nil {
		s += ": " + e.Err.Error()
	}
	return strings.TrimSpace(s)
}
````

`Error(statusCode, err)` 是处理器构造错误的便捷入口：若 `err` 已能取出 `HandlerError`，则补齐缺失的 9 字符随机 `ID`、调用栈 `Trace` 与为 0 的状态码后返回；否则新建 `HandlerError`，生成随机 ID、写入状态码、原错误与跟踪串。`HandlerError` 字段包含原 `Err`、`StatusCode`、用于日志识别的 `ID` 与 `Trace`；`Error()` 按 `{id=...} trace: HTTP 400: 原因` 的顺序拼接并裁剪首尾空白，`Unwrap` 暴露原错误。
这些错误在 HTTP 服务器错误路径中被转换为日志字段与响应状态，也会进入错误路由的上下文。`randString` 注释说明它并非密码学安全或均匀分布，仅用于避免混淆字符的短标识；因此错误 ID 不能当作安全令牌，也不适合作为唯一关联主键。
