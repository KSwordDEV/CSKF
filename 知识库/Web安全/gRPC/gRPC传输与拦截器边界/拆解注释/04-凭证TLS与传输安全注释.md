# 拆解注释 04：凭证接口、TLS 握手、令牌凭证与吊销校验

本篇围绕 grpc-go `v1.86.0` 的传输凭证与每 RPC 凭证实现，节选 `credentials`、`credentials/insecure`、`credentials/oauth`、`credentials/jwt`、`credentials/sts`、`credentials/xds`、`credentials/local` 与 `security/advancedtls` 中节选 28 处原文并逐段说明。所有行号均对应固定提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`（标签 `v1.86.0`）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 grpc-go、Go 工具链、protoc、测试、服务或任何载荷，结论未执行、未实测。

### 1. 每 RPC 凭证接口与元数据注入约定

原文件 `credentials/credentials.go` L36-51：
```go
// PerRPCCredentials defines the common interface for the credentials which need to
// attach security information to every RPC (e.g., oauth2).
type PerRPCCredentials interface {
	// GetRequestMetadata gets the current request metadata, refreshing tokens
	// if required. This should be called by the transport layer on each
	// request, and the data should be populated in headers or other
	// context. If a status code is returned, it will be used as the status for
	// the RPC (restricted to an allowable set of codes as defined by gRFC
	// A54). uri is the URI of the entry point for the request.  When supported
	// by the underlying implementation, ctx can be used for timeout and
	// cancellation. Additionally, RequestInfo data will be available via ctx
	// to this call.
	GetRequestMetadata(ctx context.Context, uri ...string) (map[string]string, error)
	// RequireTransportSecurity indicates whether the credentials requires
	// transport security.
	RequireTransportSecurity() bool
```

`PerRPCCredentials` 只有两个方法：`GetRequestMetadata` 在每次 RPC 时由传输层调用并返回要写入请求头的键值对；`RequireTransportSecurity` 声明该凭证是否要求传输安全。注释说明返回的 status 会作为本次 RPC 的状态，但受 gRFC A54 允许的码表限制；`uri` 是请求入口 URI，`ctx` 中可带超时、取消与 `RequestInfo`。由于接口返回任意字符串映射，自定义实现可以直接注入 `authorization` 等敏感头，因此实现本身属于信任边界；`RequireTransportSecurity` 仅在通道建立时被静态检查，无法约束运行期注入什么。

### 2. 安全级别枚举与零值兼容约定

原文件 `credentials/credentials.go` L54-69：
```go
// SecurityLevel defines the protection level on an established connection.
//
// This API is experimental.
type SecurityLevel int

const (
	// InvalidSecurityLevel indicates an invalid security level.
	// The zero SecurityLevel value is invalid for backward compatibility.
	InvalidSecurityLevel SecurityLevel = iota
	// NoSecurity indicates a connection is insecure.
	NoSecurity
	// IntegrityOnly indicates a connection only provides integrity protection.
	IntegrityOnly
	// PrivacyAndIntegrity indicates a connection provides both privacy and integrity protection.
	PrivacyAndIntegrity
)
```

`SecurityLevel` 依次为 `InvalidSecurityLevel = iota`、`NoSecurity`、`IntegrityOnly`、`PrivacyAndIntegrity`。注释明确零值故意设为无效以保持向后兼容。数值顺序同时是强度顺序，后面的 `CheckSecurityLevel` 直接用 `<` 比较，因此任何新增或自定义级别都必须维持单调性；`String` 对未知值返回 `invalid SecurityLevel: <n>`。

### 3. AuthInfo 与自定义 :authority 校验接口

原文件 `credentials/credentials.go` L128-144：
```go
type AuthInfo interface {
	AuthType() string
}

// AuthorityValidator validates the authority used to override the `:authority`
// header. This is an optional interface that implementations of AuthInfo can
// implement if they support per-RPC authority overrides. It is invoked when the
// application attempts to override the HTTP/2 `:authority` header using the
// CallAuthority call option.
type AuthorityValidator interface {
	// ValidateAuthority checks the authority value used to override the
	// `:authority` header. The authority parameter is the override value
	// provided by the application via the CallAuthority option. This value
	// typically corresponds to the server hostname or endpoint the RPC is
	// targeting. It returns non-nil error if the validation fails.
	ValidateAuthority(authority string) error
}
```

`AuthInfo` 只要求 `AuthType()` 字符串；`AuthorityValidator` 是可选接口，当应用通过 `CallAuthority` 覆盖 HTTP/2 `:authority` 时，传输层会调用 `ValidateAuthority(authority)`，返回非 nil 错误则拒绝。该方法是可选实现，因此未实现它的 `AuthInfo`（例如 `insecure` 与 `local` 的 info）无法阻止任意 authority 覆盖；`TLSInfo` 则用叶证书主机名校验。

### 4. TransportCredentials 握手契约与弃用项

原文件 `credentials/credentials.go` L150-197：
```go
// TransportCredentials defines the common interface for all the live gRPC wire
// protocols and supported transport security protocols (e.g., TLS, SSL).
type TransportCredentials interface {
	// ClientHandshake does the authentication handshake specified by the
	// corresponding authentication protocol on rawConn for clients. It returns
	// the authenticated connection and the corresponding auth information
	// about the connection.  The auth information should embed CommonAuthInfo
	// to return additional information about the credentials. Implementations
	// must use the provided context to implement timely cancellation.  gRPC
	// will try to reconnect if the error returned is a temporary error
	// (io.EOF, context.DeadlineExceeded or err.Temporary() == true).  If the
	// returned error is a wrapper error, implementations should make sure that
	// the error implements Temporary() to have the correct retry behaviors.
	// Additionally, ClientHandshakeInfo data will be available via the context
	// passed to this call.
	//
	// The second argument to this method is the `:authority` header value used
	// while creating new streams on this connection after authentication
	// succeeds. Implementations must use this as the server name during the
	// authentication handshake.
	//
	// If the returned net.Conn is closed, it MUST close the net.Conn provided.
	ClientHandshake(context.Context, string, net.Conn) (net.Conn, AuthInfo, error)
	// ServerHandshake does the authentication handshake for servers. It returns
	// the authenticated connection and the corresponding auth information about
	// the connection. The auth information should embed CommonAuthInfo to return additional information
	// about the credentials.
	//
	// If the returned net.Conn is closed, it MUST close the net.Conn provided.
	ServerHandshake(net.Conn) (net.Conn, AuthInfo, error)
	// Info provides the ProtocolInfo of this TransportCredentials.
	Info() ProtocolInfo
	// Clone makes a copy of this TransportCredentials.
	Clone() TransportCredentials
	// OverrideServerName specifies the value used for the following:
	//
	// - verifying the hostname on the returned certificates
	// - as SNI in the client's handshake to support virtual hosting
	// - as the value for `:authority` header at stream creation time
	//
	// The provided string should be a valid `:authority` header according to
	// [RFC3986](https://datatracker.ietf.org/doc/html/rfc3986#section-3.2).
	//
	// Deprecated: this method is unused by gRPC.  Users should use
	// grpc.WithAuthority to override the authority on a channel instead of
	// configuring the credentials.
	OverrideServerName(string) error
}
```

`TransportCredentials` 定义 `ClientHandshake`、`ServerHandshake`、`Info`、`Clone` 与已弃用的 `OverrideServerName`。注释要求：返回的 `net.Conn` 被关闭时必须关闭底层 `rawConn`；实现必须响应 `ctx` 取消；返回 `io.EOF`、`context.DeadlineExceeded` 或 `err.Temporary()` 为真的错误会触发重连；`ClientHandshake` 第二个参数是握手后用于建流的 `:authority`，实现必须把它当作服务器名。`Info` 返回的 `ServerName` 与 `OverrideServerName` 均已标记弃用，推荐用 `grpc.WithAuthority`。任何自定义 `TransportCredentials` 若谎报安全级别或跳过证书校验，上层 TLS 专属约束都无法补救。

### 5. CheckSecurityLevel 的校验逻辑与兼容旁路

原文件 `credentials/credentials.go` L285-308：
```go
// CheckSecurityLevel checks if a connection's security level is greater than or equal to the specified one.
// It returns success if 1) the condition is satisfied or 2) AuthInfo struct does not implement GetCommonAuthInfo() method
// or 3) CommonAuthInfo.SecurityLevel has an invalid zero value. For 2) and 3), it is for the purpose of backward-compatibility.
//
// This API is experimental.
func CheckSecurityLevel(ai AuthInfo, level SecurityLevel) error {
	type internalInfo interface {
		GetCommonAuthInfo() CommonAuthInfo
	}
	if ai == nil {
		return errors.New("AuthInfo is nil")
	}
	if ci, ok := ai.(internalInfo); ok {
		// CommonAuthInfo.SecurityLevel has an invalid value.
		if ci.GetCommonAuthInfo().SecurityLevel == InvalidSecurityLevel {
			return nil
		}
		if ci.GetCommonAuthInfo().SecurityLevel < level {
			return fmt.Errorf("requires SecurityLevel %v; connection has %v", level, ci.GetCommonAuthInfo().SecurityLevel)
		}
	}
	// The condition is satisfied or AuthInfo struct does not implement GetCommonAuthInfo() method.
	return nil
}
```

`CheckSecurityLevel(ai, level)` 先拒绝 `ai == nil`；若 `AuthInfo` 实现 `GetCommonAuthInfo()`，当 `SecurityLevel` 为 `InvalidSecurityLevel` 时直接返回 nil 以保持向后兼容；否则若级别低于要求返回 `requires SecurityLevel %v; connection has %v`。若 `AuthInfo` 未实现该内部接口，也直接放行。静态上可见两个旁路条件：未嵌入 `CommonAuthInfo` 的自定义 `AuthInfo`，以及保留零值级别的实现，都会让 `PrivacyAndIntegrity` 之类的检查通过。

### 6. TLSInfo 的 authority 校验与渠道安全信息

原文件 `credentials/tls.go` L39-69：
```go
// TLSInfo contains the auth information for a TLS authenticated connection.
// It implements the AuthInfo interface.
type TLSInfo struct {
	State tls.ConnectionState
	CommonAuthInfo
	// This API is experimental.
	SPIFFEID *url.URL
}

// AuthType returns the type of TLSInfo as a string.
func (t TLSInfo) AuthType() string {
	return "tls"
}

// ValidateAuthority validates the provided authority being used to override the
// :authority header by verifying it against the peer certificate. It returns a
// non-nil error if the validation fails.
func (t TLSInfo) ValidateAuthority(authority string) error {
	host, _, err := net.SplitHostPort(authority)
	if err != nil {
		host = authority
	}

	// Verify authority against the leaf certificate.
	if len(t.State.PeerCertificates) == 0 {
		// This is not expected to happen as the TLS handshake has already
		// completed and should have populated PeerCertificates.
		return fmt.Errorf("credentials: no peer certificates found to verify authority %q", host)
	}
	return t.State.PeerCertificates[0].VerifyHostname(host)
}
```

`TLSInfo` 组合 `tls.ConnectionState`、`CommonAuthInfo` 与实验性 `SPIFFEID`；`AuthType()` 固定返回 `tls`。`ValidateAuthority` 先用 `net.SplitHostPort` 去掉端口，解析失败则把整个 `authority` 当主机名；若 `PeerCertificates` 为空返回错误，否则调用叶证书的 `VerifyHostname(host)`。该函数只验证叶证书对 authority 主机名的匹配，证书链验证已在握手阶段完成；用于 `CallAuthority` 覆盖时，它决定同一连接能否为另一个主机名背书。

### 7. TLS 客户端握手、上下文取消与 ALPN 强制

原文件 `credentials/tls.go` L112-166：
```go
func (c *tlsCreds) ClientHandshake(ctx context.Context, authority string, rawConn net.Conn) (_ net.Conn, _ AuthInfo, err error) {
	// use local cfg to avoid clobbering ServerName if using multiple endpoints
	cfg := credinternal.CloneTLSConfig(c.config)

	serverName, _, err := net.SplitHostPort(authority)
	if err != nil {
		// If the authority had no host port or if the authority cannot be parsed, use it as-is.
		serverName = authority
	}
	cfg.ServerName = serverName

	conn := tls.Client(rawConn, cfg)
	errChannel := make(chan error, 1)
	go func() {
		errChannel <- conn.Handshake()
		close(errChannel)
	}()
	select {
	case err := <-errChannel:
		if err != nil {
			conn.Close()
			return nil, nil, err
		}
	case <-ctx.Done():
		conn.Close()
		return nil, nil, ctx.Err()
	}

	// The negotiated protocol can be either of the following:
	// 1. h2: When the server supports ALPN. Only HTTP/2 can be negotiated since
	//    it is the only protocol advertised by the client during the handshake.
	//    The tls library ensures that the server chooses a protocol advertised
	//    by the client.
	// 2. "" (empty string): If the server doesn't support ALPN. ALPN is a requirement
	//    for using HTTP/2 over TLS. We can terminate the connection immediately.
	np := conn.ConnectionState().NegotiatedProtocol
	if np == "" {
		if envconfig.EnforceALPNEnabled {
			conn.Close()
			return nil, nil, fmt.Errorf("credentials: cannot check peer: missing selected ALPN property. %s", alpnFailureHelpMessage)
		}
		logger.Warningf("Allowing TLS connection to server %q with ALPN disabled. TLS connections to servers with ALPN disabled will be disallowed in future grpc-go releases", cfg.ServerName)
	}
	tlsInfo := TLSInfo{
		State: conn.ConnectionState(),
		CommonAuthInfo: CommonAuthInfo{
			SecurityLevel: PrivacyAndIntegrity,
		},
	}
	id := credinternal.SPIFFEIDFromState(conn.ConnectionState())
	if id != nil {
		tlsInfo.SPIFFEID = id
	}
	return credinternal.WrapSyscallConn(rawConn, conn), tlsInfo, nil
}
```

`ClientHandshake` 先克隆配置以免多端点并发时相互覆盖 `ServerName`，从 `authority` 拆出主机名（拆分失败则原样使用），再以 `tls.Client` 启动握手 goroutine 并 `select` 等待结果或 `ctx.Done()`，超时或取消时关闭连接并返回 `ctx.Err()`。握手完成后读取 `NegotiatedProtocol`：若为空，`envconfig.EnforceALPNEnabled` 为真时关闭连接并返回带帮助链接的错误，否则仅记录警告。成功时构造 `TLSInfo`，安全级别固定为 `PrivacyAndIntegrity`，并从连接状态提取 SPIFFE ID，最后用 `WrapSyscallConn` 包装底层连接。

### 8. TLS 服务端握手与 ALPN 检查

原文件 `credentials/tls.go` L168-197：
```go
func (c *tlsCreds) ServerHandshake(rawConn net.Conn) (net.Conn, AuthInfo, error) {
	conn := tls.Server(rawConn, c.config)
	if err := conn.Handshake(); err != nil {
		conn.Close()
		return nil, nil, err
	}
	cs := conn.ConnectionState()
	// The negotiated application protocol can be empty only if the client doesn't
	// support ALPN. In such cases, we can close the connection since ALPN is required
	// for using HTTP/2 over TLS.
	if cs.NegotiatedProtocol == "" {
		if envconfig.EnforceALPNEnabled {
			conn.Close()
			return nil, nil, fmt.Errorf("credentials: cannot check peer: missing selected ALPN property. %s", alpnFailureHelpMessage)
		} else if logger.V(2) {
			logger.Info("Allowing TLS connection from client with ALPN disabled. TLS connections with ALPN disabled will be disallowed in future grpc-go releases")
		}
	}
	tlsInfo := TLSInfo{
		State: cs,
		CommonAuthInfo: CommonAuthInfo{
			SecurityLevel: PrivacyAndIntegrity,
		},
	}
	id := credinternal.SPIFFEIDFromState(conn.ConnectionState())
	if id != nil {
		tlsInfo.SPIFFEID = id
	}
	return credinternal.WrapSyscallConn(rawConn, conn), tlsInfo, nil
}
```

`ServerHandshake` 直接用 `tls.Server` 在 `rawConn` 上同步握手，失败即关闭；成功检查 `NegotiatedProtocol` 是否为空，`EnforceALPNEnabled` 为真时关闭连接并报错，否则仅在 V(2) 日志记录。返回的 `TLSInfo` 同样把安全级别设为 `PrivacyAndIntegrity` 并附带 SPIFFE ID，再用 `WrapSyscallConn` 包装。注意服务端方法不接收 `context`，握手期限依赖调用方在 `rawConn` 上预先设置的 deadline。

### 9. TLS 默认配置：禁用套件、ALPN 与最低版本

原文件 `credentials/tls.go` L208-257：
```go
// The following cipher suites are forbidden for use with HTTP/2 by
// https://datatracker.ietf.org/doc/html/rfc7540#appendix-A
var tls12ForbiddenCipherSuites = map[uint16]struct{}{
	tls.TLS_RSA_WITH_AES_128_CBC_SHA:         {},
	tls.TLS_RSA_WITH_AES_256_CBC_SHA:         {},
	tls.TLS_RSA_WITH_AES_128_GCM_SHA256:      {},
	tls.TLS_RSA_WITH_AES_256_GCM_SHA384:      {},
	tls.TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA: {},
	tls.TLS_ECDHE_ECDSA_WITH_AES_256_CBC_SHA: {},
	tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA:   {},
	tls.TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA:   {},
}

// NewTLS uses c to construct a TransportCredentials based on TLS.
func NewTLS(c *tls.Config) TransportCredentials {
	config := applyDefaults(c)
	if config.GetConfigForClient != nil {
		oldFn := config.GetConfigForClient
		config.GetConfigForClient = func(hello *tls.ClientHelloInfo) (*tls.Config, error) {
			cfgForClient, err := oldFn(hello)
			if err != nil || cfgForClient == nil {
				return cfgForClient, err
			}
			return applyDefaults(cfgForClient), nil
		}
	}
	return &tlsCreds{config: config}
}

func applyDefaults(c *tls.Config) *tls.Config {
	config := credinternal.CloneTLSConfig(c)
	config.NextProtos = credinternal.AppendH2ToNextProtos(config.NextProtos)
	// If the user did not configure a MinVersion and did not configure a
	// MaxVersion < 1.2, use MinVersion=1.2, which is required by
	// https://datatracker.ietf.org/doc/html/rfc7540#section-9.2
	if config.MinVersion == 0 && (config.MaxVersion == 0 || config.MaxVersion >= tls.VersionTLS12) {
		config.MinVersion = tls.VersionTLS12
	}
	// If the user did not configure CipherSuites, use all "secure" cipher
	// suites reported by the TLS package, but remove some explicitly forbidden
	// by https://datatracker.ietf.org/doc/html/rfc7540#appendix-A
	if config.CipherSuites == nil {
		for _, cs := range tls.CipherSuites() {
			if _, ok := tls12ForbiddenCipherSuites[cs.ID]; !ok {
				config.CipherSuites = append(config.CipherSuites, cs.ID)
			}
		}
	}
	return config
}
```

`tls12ForbiddenCipherSuites` 列出 RFC 7540 附录 A 禁止用于 HTTP/2 的 8 个 CBC/RSA 套件。`NewTLS` 调用 `applyDefaults` 克隆配置；`applyDefaults` 用 `AppendH2ToNextProtos` 追加 `h2`，在 `MinVersion` 未设置且 `MaxVersion` 为空或不低于 TLS 1.2 时把最低版本设为 1.2，并在 `CipherSuites` 为 nil 时从 Go 的 `tls.CipherSuites()` 安全列表里剔除禁用套件。若配置了 `GetConfigForClient`，返回的动态配置也会再次套用 `applyDefaults`。若用户显式提供 `CipherSuites` 或设置低于 1.2 的 `MinVersion`，此处不会强制覆盖，属于调用方责任。

### 10. insecure 凭证：无安全级别与无握手

原文件 `credentials/insecure/insecure.go` L30-61：
```go
// NewCredentials returns a credentials which disables transport security.
//
// Note that using this credentials with per-RPC credentials which require
// transport security is incompatible and will cause RPCs to fail.
func NewCredentials() credentials.TransportCredentials {
	return insecureTC{}
}

// insecureTC implements the insecure transport credentials. The handshake
// methods simply return the passed in net.Conn and set the security level to
// NoSecurity.
type insecureTC struct{}

func (insecureTC) ClientHandshake(_ context.Context, _ string, conn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	return conn, info{credentials.CommonAuthInfo{SecurityLevel: credentials.NoSecurity}}, nil
}

func (insecureTC) ServerHandshake(conn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	return conn, info{credentials.CommonAuthInfo{SecurityLevel: credentials.NoSecurity}}, nil
}

func (insecureTC) Info() credentials.ProtocolInfo {
	return credentials.ProtocolInfo{SecurityProtocol: "insecure"}
}

func (insecureTC) Clone() credentials.TransportCredentials {
	return insecureTC{}
}

func (insecureTC) OverrideServerName(string) error {
	return nil
}
```

`NewCredentials` 返回 `insecureTC{}`；其客户端与服务端握手都原样返回连接并附带 `NoSecurity` 级别的 `info`，`Info()` 返回 `SecurityProtocol: "insecure"`，`Clone` 返回新值，`OverrideServerName` 为空操作。注释提醒：与要求传输安全的每 RPC 凭证组合会导致 RPC 失败，这与 `clientconn.go` 中的 `errTransportCredentialsMissing` 校验相呼应。该类型没有任何加密或身份验证能力，只是在 API 上显式声明明文。

### 11. OAuth2 TokenSource 凭证的注入顺序

原文件 `credentials/oauth/oauth.go` L40-58：
```go
// GetRequestMetadata gets the request metadata as a map from a TokenSource.
func (ts TokenSource) GetRequestMetadata(ctx context.Context, _ ...string) (map[string]string, error) {
	token, err := ts.Token()
	if err != nil {
		return nil, err
	}
	ri, _ := credentials.RequestInfoFromContext(ctx)
	if err = credentials.CheckSecurityLevel(ri.AuthInfo, credentials.PrivacyAndIntegrity); err != nil {
		return nil, fmt.Errorf("unable to transfer TokenSource PerRPCCredentials: %v", err)
	}
	return map[string]string{
		"authorization": token.Type() + " " + token.AccessToken,
	}, nil
}

// RequireTransportSecurity indicates whether the credentials requires transport security.
func (ts TokenSource) RequireTransportSecurity() bool {
	return true
}
```

`TokenSource.GetRequestMetadata` 先调用 `ts.Token()` 获取令牌，失败直接返回；随后从上下文读取 `RequestInfo` 并调用 `CheckSecurityLevel(ri.AuthInfo, PrivacyAndIntegrity)`，不足时返回带 `unable to transfer TokenSource PerRPCCredentials` 前缀的错误；成功则返回 `authorization: <tokenType> <accessToken>`，`RequireTransportSecurity` 恒为 true。注意令牌获取发生在安全级别检查之前，若通过其他途径绕过通道级校验，token 源仍可能已被调用。

### 12. 已弃用的 oauthAccess 每 RPC 凭证

原文件 `credentials/oauth/oauth.go` L130-142：
```go
func (oa oauthAccess) GetRequestMetadata(ctx context.Context, _ ...string) (map[string]string, error) {
	ri, _ := credentials.RequestInfoFromContext(ctx)
	if err := credentials.CheckSecurityLevel(ri.AuthInfo, credentials.PrivacyAndIntegrity); err != nil {
		return nil, fmt.Errorf("unable to transfer oauthAccess PerRPCCredentials: %v", err)
	}
	return map[string]string{
		"authorization": oa.token.Type() + " " + oa.token.AccessToken,
	}, nil
}

func (oa oauthAccess) RequireTransportSecurity() bool {
	return true
}
```

`oauthAccess` 在构造时复制一份 `oauth2.Token`，之后不再刷新；`GetRequestMetadata` 先做 `PrivacyAndIntegrity` 检查，再返回 `authorization` 头，`RequireTransportSecurity` 为 true。与 `TokenSource` 不同，它不会触发网络刷新，但同样把令牌内容原样写入每个请求的 metadata；该类型由已弃用的 `NewOauthAccess` 构造（L123-128）。

### 13. JWT 文件凭证的缓存字段与构造约束

原文件 `credentials/jwt/token_file_call_creds.go` L34-66：
```go
const preemptiveRefreshThreshold = time.Minute

// jwtTokenFileCallCreds provides JWT token-based PerRPCCredentials that reads
// tokens from a file.
// This implementation follows the A97 JWT Call Credentials specification.
type jwtTokenFileCallCreds struct {
	fileReader      *jwtFileReader
	backoffStrategy backoff.Strategy

	// cached data protected by mu
	mu               sync.Mutex
	cachedAuthHeader string    // "Bearer " + token
	cachedExpiry     time.Time // Slightly less than actual expiration time
	cachedError      error     // Error from last failed attempt
	retryAttempt     int       // Current retry attempt number
	nextRetryTime    time.Time // When next retry is allowed
	pendingRefresh   bool      // Whether a refresh is currently in progress
}

// NewTokenFileCallCredentials creates PerRPCCredentials that reads JWT tokens
// from the specified file path.
func NewTokenFileCallCredentials(tokenFilePath string) (credentials.PerRPCCredentials, error) {
	if tokenFilePath == "" {
		return nil, fmt.Errorf("tokenFilePath cannot be empty")
	}

	creds := &jwtTokenFileCallCreds{
		fileReader:      &jwtFileReader{tokenFilePath: tokenFilePath},
		backoffStrategy: backoff.DefaultExponential,
	}

	return creds, nil
}
```

`preemptiveRefreshThreshold` 为 1 分钟；`jwtTokenFileCallCreds` 持有文件读取器、指数退避策略、互斥锁以及缓存的 authorization 头、过期时间、上次错误、重试次数、下次重试时间与刷新中标志。`NewTokenFileCallCredentials` 拒绝空路径并默认使用 `backoff.DefaultExponential`，返回的凭证满足 A97 规范。缓存与退避字段都在同一把锁下维护，但文件 I/O 并不总是持锁，后续节选可见其细分。

### 14. JWT 文件凭证的读取、预刷新与退避路径

原文件 `credentials/jwt/token_file_call_creds.go` L68-118：
```go
// GetRequestMetadata gets the current request metadata, refreshing tokens if
// required. This implementation follows the PerRPCCredentials interface.  The
// tokens will get automatically refreshed if they are about to expire or if
// they haven't been loaded successfully yet.
// If it's not possible to extract a token from the file, UNAVAILABLE is
// returned.
// If the token is extracted but invalid, then UNAUTHENTICATED is returned.
// If errors are encountered, a backoff is applied before retrying.
func (c *jwtTokenFileCallCreds) GetRequestMetadata(ctx context.Context, _ ...string) (map[string]string, error) {
	ri, _ := credentials.RequestInfoFromContext(ctx)
	if err := credentials.CheckSecurityLevel(ri.AuthInfo, credentials.PrivacyAndIntegrity); err != nil {
		return nil, fmt.Errorf("cannot send secure credentials on an insecure connection: %v", err)
	}

	c.mu.Lock()
	defer c.mu.Unlock()

	if c.isTokenValidLocked() {
		needsPreemptiveRefresh := time.Until(c.cachedExpiry) < preemptiveRefreshThreshold
		if needsPreemptiveRefresh && !c.pendingRefresh {
			// Start refresh if not pending (handling the prior RPC may have
			// just spawned a goroutine).
			c.pendingRefresh = true
			go c.refreshToken()
		}
		return map[string]string{
			"authorization": c.cachedAuthHeader,
		}, nil
	}

	// If in backoff state, just return the cached error.
	if c.cachedError != nil && time.Now().Before(c.nextRetryTime) {
		return nil, c.cachedError
	}

	// At this point, the token is either invalid or expired and we are no
	// longer backing off from any encountered errors. So refresh it.
	// NB: We are holding the lock while reading the token from file. This will
	// cause other RPCs to block until the read completes (sucecssfully or not)
	// and the cache is updated. Subsequent RPCs will end up using the cache.
	// This is per A97.
	token, expiry, err := c.fileReader.readToken()
	c.updateCacheLocked(token, expiry, err)

	if c.cachedError != nil {
		return nil, c.cachedError
	}
	return map[string]string{
		"authorization": c.cachedAuthHeader,
	}, nil
}
```

`GetRequestMetadata` 先用 `CheckSecurityLevel(PrivacyAndIntegrity)` 拒绝不安全连接；加锁后若缓存有效，则在距过期不足 1 分钟且没有进行中的刷新时置 `pendingRefresh` 并异步 `go c.refreshToken()`，当前 RPC 继续返回旧缓存；若处于退避期直接返回缓存的错误；否则在持锁状态下同步调用 `fileReader.readToken()` 并 `updateCacheLocked`，读取失败返回缓存错误，成功返回 `authorization`。这意味着文件读取失败会阻塞并发 RPC，而预刷新不阻塞当前调用。

### 15. JWT 文件凭证的错误码映射与 30 秒提前过期

原文件 `credentials/jwt/token_file_call_creds.go` L147-180：
```go
// updateCacheLocked updates the cached token, expiry, and error state.
// If an error is provided, it determines whether to set it as an UNAVAILABLE
// or UNAUTHENTICATED error based on the error type.
// NOTE: This method (and its callers) do not queue up a token refresh/retry if
// the expiration is soon / an error was encountered. Instead, this is done when
// handling RPCs. This is as per gRFC A97, which states that it is
// undesirable to retry loading the token if the channel is idle.
// Caller must hold c.mu lock.
func (c *jwtTokenFileCallCreds) updateCacheLocked(token string, expiry time.Time, err error) {
	if err != nil {
		// Convert to gRPC status codes
		if errors.Is(err, errTokenFileAccess) {
			c.cachedError = status.Error(codes.Unavailable, err.Error())
		} else if errors.Is(err, errJWTValidation) {
			c.cachedError = status.Error(codes.Unauthenticated, err.Error())
		} else {
			// Should not happen. Treat unknown errors as UNAUTHENTICATED.
			c.cachedError = status.Error(codes.Unauthenticated, err.Error())
		}
		c.retryAttempt++
		backoffDelay := c.backoffStrategy.Backoff(c.retryAttempt - 1)
		c.nextRetryTime = time.Now().Add(backoffDelay)
		return
	}
	// Success - clear any cached error and update token cache
	c.cachedError = nil
	c.retryAttempt = 0
	c.nextRetryTime = time.Time{}

	c.cachedAuthHeader = "Bearer " + token
	// Per gRFC A97: consider token invalid if it expires within the next 30
	// seconds to accommodate for clock skew and server processing time.
	c.cachedExpiry = expiry.Add(-30 * time.Second)
}
```

`updateCacheLocked` 在失败时区分错误类型：`errTokenFileAccess` 映射为 `codes.Unavailable`，`errJWTValidation` 与其他未知错误映射为 `codes.Unauthenticated`；随后递增 `retryAttempt` 并按 `backoffStrategy.Backoff(retryAttempt-1)` 计算 `nextRetryTime`，注释说明不会在空闲通道主动重试。成功时清空错误与退避状态，缓存 `"Bearer "+token`，并把过期时间设为令牌 `exp` 减去 30 秒以吸收时钟偏差与服务器处理时间。对调用方而言，文件不可读与令牌无效有不同状态码，可用于区分可用性与凭证问题。

### 16. JWT 文件读取与错误分类

原文件 `credentials/jwt/file_reader.go` L47-66：
```go
// readToken reads and parses a JWT token from the configured file.
// Returns the token string, expiration time, and any error encountered.
func (r *jwtFileReader) readToken() (string, time.Time, error) {
	tokenBytes, err := os.ReadFile(r.tokenFilePath)
	if err != nil {
		return "", time.Time{}, fmt.Errorf("%v: %w", err, errTokenFileAccess)
	}

	token := strings.TrimSpace(string(tokenBytes))
	if token == "" {
		return "", time.Time{}, fmt.Errorf("token file %q is empty: %w", r.tokenFilePath, errJWTValidation)
	}

	exp, err := r.extractExpiration(token)
	if err != nil {
		return "", time.Time{}, fmt.Errorf("token file %q: %v: %w", r.tokenFilePath, err, errJWTValidation)
	}

	return token, exp, nil
}
```

`readToken` 用 `os.ReadFile` 读取整个文件，失败时用 `%w` 包装 `errTokenFileAccess`；随后 `strings.TrimSpace` 去掉首尾空白，空文件返回 `errJWTValidation`；再调用 `extractExpiration`，失败同样包装为 `errJWTValidation`。返回值包含令牌原文与过期时间。错误消息包含文件路径，静态可见错误文本可能泄露本地路径到 RPC 状态中；该读取器不记录令牌内容。

### 17. JWT 声明解析、三段结构与签名不校验边界

原文件 `credentials/jwt/file_reader.go` L68-117：
```go
const tokenDelim = "."

// extractClaimsRaw returns the JWT's claims part as raw string. Even though the
// header and signature are not used, it still expects that the input string to
// be well-formed (ie comprised of exactly three parts, separated by a dot
// character).
func extractClaimsRaw(s string) (string, bool) {
	_, s, ok := strings.Cut(s, tokenDelim)
	if !ok { // no period found
		return "", false
	}
	claims, s, ok := strings.Cut(s, tokenDelim)
	if !ok { // only one period found
		return "", false
	}
	_, _, ok = strings.Cut(s, tokenDelim)
	if ok { // three periods found
		return "", false
	}
	return claims, true
}

// extractExpiration parses the JWT token to extract the expiration time.
func (r *jwtFileReader) extractExpiration(token string) (time.Time, error) {
	claimsRaw, ok := extractClaimsRaw(token)
	if !ok {
		return time.Time{}, fmt.Errorf("expected 3 parts in token")
	}
	payloadBytes, err := base64.RawURLEncoding.DecodeString(claimsRaw)
	if err != nil {
		return time.Time{}, fmt.Errorf("decode error: %v", err)
	}

	var claims jwtClaims
	if err := json.Unmarshal(payloadBytes, &claims); err != nil {
		return time.Time{}, fmt.Errorf("unmarshal error: %v", err)
	}

	if claims.Exp == 0 {
		return time.Time{}, fmt.Errorf("no expiration claims")
	}

	expTime := time.Unix(claims.Exp, 0)

	// Check if token is already expired.
	if expTime.Before(time.Now()) {
		return time.Time{}, fmt.Errorf("expired token")
	}

	return expTime, nil
```

`extractClaimsRaw` 通过两次 `strings.Cut` 切分点号，再确认剩余部分不含第三个点，因此只接受恰好三段的字符串；`extractExpiration` 对 claims 段用 `base64.RawURLEncoding` 解码并 JSON 解析到 `jwtClaims{Exp}`，`Exp` 为 0 或缺省报错，`time.Unix(exp, 0)` 早于当前时间报 `expired token`。注释明确 header 与 signature 不被使用，只要求格式良好；代码中没有任何验签、`iss`/`aud` 校验。因此该凭证的正确性依赖令牌文件本身受保护，静态上不能把它当作已验证令牌来源。

### 18. STS 令牌交换的并发、缓存与安全级别检查

原文件 `credentials/sts/sts.go` L150-182：
```go
// GetRequestMetadata returns the cached accessToken, if available and valid, or
// fetches a new one by performing an STS token exchange.
func (c *callCreds) GetRequestMetadata(ctx context.Context, _ ...string) (map[string]string, error) {
	ri, _ := credentials.RequestInfoFromContext(ctx)
	if err := credentials.CheckSecurityLevel(ri.AuthInfo, credentials.PrivacyAndIntegrity); err != nil {
		return nil, fmt.Errorf("unable to transfer STS PerRPCCredentials: %v", err)
	}

	// Holding the lock for the whole duration of the STS request and response
	// processing ensures that concurrent RPCs don't end up in multiple
	// requests being made.
	c.mu.Lock()
	defer c.mu.Unlock()

	if md := c.cachedMetadata(); md != nil {
		return md, nil
	}
	req, err := constructRequest(ctx, c.opts)
	if err != nil {
		return nil, err
	}
	respBody, err := sendRequest(c.client, req)
	if err != nil {
		return nil, err
	}
	ti, err := tokenInfoFromResponse(respBody)
	if err != nil {
		return nil, err
	}
	c.tokenMetadata = map[string]string{"Authorization": fmt.Sprintf("%s %s", ti.tokenType, ti.token)}
	c.tokenExpiry = ti.expiryTime
	return c.tokenMetadata, nil
}
```

`callCreds.GetRequestMetadata` 先做 `PrivacyAndIntegrity` 检查，然后在整个 STS 请求-响应期间持有互斥锁，避免并发 RPC 触发多次交换；`cachedMetadata` 命中时直接返回。未命中时依次 `constructRequest(ctx, opts)`、`sendRequest(c.client, req)`、`tokenInfoFromResponse`，最后缓存 `Authorization: <tokenType> <token>` 与 `expiryTime`。请求上下文用于 HTTP 请求超时/取消，响应过期时间由 `expires_in` 加到当前时间；锁粒度为整次 RPC 的令牌刷新，慢 STS 会串行化所有调用。

### 19. STS HTTP 客户端：拒绝重定向与超时

原文件 `credentials/sts/sts.go` L196-212：
```go
func makeHTTPClient(roots *x509.CertPool) httpDoer {
	return &http.Client{
		// The token exchange request carries the subject token (and an optional
		// actor token) in its body. Following a redirect replays that body to
		// the redirect target, so refuse to follow redirects and let sendRequest
		// surface the 3xx as a non-2xx status instead.
		CheckRedirect: func(*http.Request, []*http.Request) error {
			return http.ErrUseLastResponse
		},
		Timeout: stsRequestTimeout,
		Transport: &http.Transport{
			TLSClientConfig: &tls.Config{
				RootCAs: roots,
			},
		},
	}
}
```

`makeHTTPClient` 设置 `CheckRedirect` 返回 `http.ErrUseLastResponse`，注释解释令牌交换请求体携带 subject token（以及可选 actor token），跟随重定向会把请求体重放到重定向目标，因此直接拒绝并让 3xx 走非 2xx 错误路径；`Timeout` 为 `stsRequestTimeout`（5 秒），`Transport` 使用传入的系统根证书池。该设计避免令牌被重定向外泄，但请求发往 `TokenExchangeServiceURI` 时是否加密取决于该 URI 的 scheme。

### 20. STS 选项校验：scheme 与必填字段

原文件 `credentials/sts/sts.go` L214-237：
```go
// validateOptions performs the following validation checks on opts:
// - tokenExchangeServiceURI is not empty
// - tokenExchangeServiceURI is a valid URI with a http(s) scheme
// - subjectTokenPath and subjectTokenType are not empty.
func validateOptions(opts Options) error {
	if opts.TokenExchangeServiceURI == "" {
		return errors.New("empty token_exchange_service_uri in options")
	}
	u, err := url.Parse(opts.TokenExchangeServiceURI)
	if err != nil {
		return err
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		return fmt.Errorf("scheme is not supported: %q. Only http(s) is supported", u.Scheme)
	}

	if opts.SubjectTokenPath == "" {
		return errors.New("required field SubjectTokenPath is not specified")
	}
	if opts.SubjectTokenType == "" {
		return errors.New("required field SubjectTokenType is not specified")
	}
	return nil
}
```

`validateOptions` 要求 `TokenExchangeServiceURI` 非空、可被 `url.Parse` 解析、scheme 必须是 `http` 或 `https`，并要求 `SubjectTokenPath` 与 `SubjectTokenType` 非空。静态可见它允许明文 `http` 的令牌交换地址，且未检查 `ActorTokenPath` 与 `ActorTokenType` 的配对，也未限制 `Resource`/`Audience`/`Scope` 内容；若部署配置错误，敏感 subject token 可能以明文 HTTP 请求体发送（这是配置层而不是库层强制加密）。

### 21. xDS 凭证选项与回退凭证要求

原文件 `credentials/xds/xds.go` L36-77：
```go
// ClientOptions contains parameters to configure a new client-side xDS
// credentials implementation.
type ClientOptions struct {
	// FallbackCreds specifies the fallback credentials to be used when either
	// the `xds` scheme is not used in the user's dial target or when the
	// management server does not return any security configuration. Attempts to
	// create client credentials without fallback credentials will fail.
	FallbackCreds credentials.TransportCredentials
}

// NewClientCredentials returns a new client-side transport credentials
// implementation which uses xDS APIs to fetch its security configuration.
func NewClientCredentials(opts ClientOptions) (credentials.TransportCredentials, error) {
	if opts.FallbackCreds == nil {
		return nil, errors.New("missing fallback credentials")
	}
	return &credsImpl{
		isClient: true,
		fallback: opts.FallbackCreds,
	}, nil
}

// ServerOptions contains parameters to configure a new server-side xDS
// credentials implementation.
type ServerOptions struct {
	// FallbackCreds specifies the fallback credentials to be used when the
	// management server does not return any security configuration. Attempts to
	// create server credentials without fallback credentials will fail.
	FallbackCreds credentials.TransportCredentials
}

// NewServerCredentials returns a new server-side transport credentials
// implementation which uses xDS APIs to fetch its security configuration.
func NewServerCredentials(opts ServerOptions) (credentials.TransportCredentials, error) {
	if opts.FallbackCreds == nil {
		return nil, errors.New("missing fallback credentials")
	}
	return &credsImpl{
		isClient: false,
		fallback: opts.FallbackCreds,
	}, nil
}
```

`ClientOptions` 与 `ServerOptions` 都只暴露 `FallbackCreds`；`NewClientCredentials` 与 `NewServerCredentials` 在 `FallbackCreds == nil` 时返回 `missing fallback credentials`，否则分别构造 `isClient` 为 true/false 的 `credsImpl`。回退凭证用于 dial target 未使用 `xds` scheme、属性中缺少 HandshakeInfo 或控制面未下发安全配置时；回退凭证自身的安全级别与主机名校验方式将直接决定最终连接的安全属性。

### 22. xDS 客户端握手：属性读取、回退与期限控制

原文件 `credentials/xds/xds.go` L86-156：
```go
// ClientHandshake performs the TLS handshake on the client-side.
//
// It looks for the presence of a HandshakeInfo value in the passed in context
// (added using a call to NewContextWithHandshakeInfo()), and retrieves identity
// and root certificates from there. It also retrieves a list of acceptable SANs
// and uses a custom verification function to validate the certificate presented
// by the peer. It uses fallback credentials if no HandshakeInfo is present in
// the passed in context.
func (c *credsImpl) ClientHandshake(ctx context.Context, authority string, rawConn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	if !c.isClient {
		return nil, nil, errors.New("ClientHandshake() is not supported for server credentials")
	}

	// The clusterimpl balancer constructs a new HandshakeInfo using a call to
	// NewHandshakeInfo(), and then adds it to the attributes field of the
	// resolver.Address when handling calls to NewSubConn(). The transport layer
	// takes care of shipping these attributes in the context to this handshake
	// function. We first read the credentials.ClientHandshakeInfo type from the
	// context, which contains the attributes added by the clusterimpl balancer.
	// We then read the HandshakeInfo from the attributes to get to the actual
	// data that we need here for the handshake.
	chi := credentials.ClientHandshakeInfoFromContext(ctx)
	// If there are no attributes in the received context or the attributes does
	// not contain a HandshakeInfo, it could either mean that the user did not
	// specify an `xds` scheme in their dial target or that the xDS server did
	// not provide any security configuration. In both of these cases, we use
	// the fallback credentials specified by the user.
	if chi.Attributes == nil {
		return c.fallback.ClientHandshake(ctx, authority, rawConn)
	}

	hiPtr := xdsinternal.HandshakeInfoFromAttributes(chi.Attributes)
	hostname := xdsinternal.Hostname(chi.Attributes)
	cfg, useFallback, done, err := xdsinternal.ClientSideTLSConfig(ctx, hiPtr, hostname)
	if err != nil {
		return nil, nil, err
	}
	if useFallback {
		return c.fallback.ClientHandshake(ctx, authority, rawConn)
	}
	defer done()

	// Perform the TLS handshake with the tls.Config that we have. We run the
	// actual Handshake() function in a goroutine because we need to respect the
	// deadline specified on the passed in context, and we need a way to cancel
	// the handshake if the context is cancelled.
	conn := tls.Client(rawConn, cfg)
	errCh := make(chan error, 1)
	go func() {
		errCh <- conn.Handshake()
		close(errCh)
	}()
	select {
	case err := <-errCh:
		if err != nil {
			conn.Close()
			return nil, nil, err
		}
	case <-ctx.Done():
		conn.Close()
		return nil, nil, ctx.Err()
	}
	info := credentials.TLSInfo{
		State: conn.ConnectionState(),
		CommonAuthInfo: credentials.CommonAuthInfo{
			SecurityLevel: credentials.PrivacyAndIntegrity,
		},
		SPIFFEID: credinternal.SPIFFEIDFromState(conn.ConnectionState()),
	}
	return credinternal.WrapSyscallConn(rawConn, conn), info, nil
}
```

`ClientHandshake` 先拒绝在服务端凭证上调用；从上下文取 `ClientHandshakeInfo`，若 `Attributes == nil` 直接委托回退凭证；否则取 `HandshakeInfo` 与 hostname 并调用 `xdsinternal.ClientSideTLSConfig`，返回错误即失败，`useFallback` 为真时也走回退，成功则 defer 释放资源（`done()`）。随后用构造的配置启动 `tls.Client` 握手 goroutine，并 `select` 等待握手结果或 `ctx.Done()`。成功后返回 `TLSInfo`（`PrivacyAndIntegrity`、SPIFFE ID）并包装系统调用连接。xDS 配置内部使用 `InsecureSkipVerify` 配合自定义 `VerifyPeerCertificate` 与 SAN 匹配（见归档的 `internal/credentials/xds/handshake_info.go`），不要把这里的配置误解为标准库默认证书校验。

### 23. xDS 服务端握手：连接属性接口与 deadline 回退

原文件 `credentials/xds/xds.go` L158-215：
```go
// ServerHandshake performs the TLS handshake on the server-side.
func (c *credsImpl) ServerHandshake(rawConn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	if c.isClient {
		return nil, nil, errors.New("ServerHandshake is not supported for client credentials")
	}

	// An xds-enabled gRPC server wraps the underlying raw net.Conn in a type
	// that provides a way to retrieve `HandshakeInfo`, which contains the
	// certificate providers to be used during the handshake. If the net.Conn
	// passed to this function does not implement this interface, or if the
	// `HandshakeInfo` does not contain the information we are looking for, we
	// delegate the handshake to the fallback credentials.
	hiConn, ok := rawConn.(interface {
		XDSHandshakeInfo() (*grpcsync.RefCounted[*xdsinternal.HandshakeInfo], error)
	})
	if !ok {
		return c.fallback.ServerHandshake(rawConn)
	}
	hi, err := hiConn.XDSHandshakeInfo()
	if err != nil {
		return nil, nil, err
	}

	// An xds-enabled gRPC server is expected to wrap the underlying raw
	// net.Conn in a type which provides a way to retrieve the deadline set on
	// it. If we cannot retrieve the deadline here, we fail (by setting deadline
	// to time.Now()), instead of using a default deadline and possibly taking
	// longer to eventually fail.
	deadline := time.Now()
	if dConn, ok := rawConn.(interface{ GetDeadline() time.Time }); ok {
		deadline = dConn.GetDeadline()
	}
	ctx, cancel := context.WithDeadline(context.Background(), deadline)
	defer cancel()

	cfg, useFallback, done, err := xdsinternal.ServerSideTLSConfig(ctx, hi)
	if err != nil {
		return nil, nil, err
	}
	if useFallback {
		return c.fallback.ServerHandshake(rawConn)
	}
	defer done()

	conn := tls.Server(rawConn, cfg)
	if err := conn.Handshake(); err != nil {
		conn.Close()
		return nil, nil, err
	}
	info := credentials.TLSInfo{
		State: conn.ConnectionState(),
		CommonAuthInfo: credentials.CommonAuthInfo{
			SecurityLevel: credentials.PrivacyAndIntegrity,
		},
	}
	info.SPIFFEID = credinternal.SPIFFEIDFromState(conn.ConnectionState())
	return credinternal.WrapSyscallConn(rawConn, conn), info, nil
}
```

`ServerHandshake` 先拒绝在客户端凭证上调用；要求 `rawConn` 实现 `XDSHandshakeInfo() (*grpcsync.RefCounted[*xdsinternal.HandshakeInfo], error)`，不实现则直接走回退凭证；取 HandshakeInfo 失败返回错误。尝试从 `rawConn` 读取 `GetDeadline() time.Time`，读取不到时把 deadline 设为 `time.Now()`，从而让后续建上下文立即过期而不是默认等待更久；随后 `ServerSideTLSConfig` 可能要求回退，否则 `tls.Server` 同步握手；成功返回带 `PrivacyAndIntegrity` 与 SPIFFE ID 的 `TLSInfo`。

### 24. local 凭证的地址判定与安全级别映射

原文件 `credentials/local/local.go` L67-100：
```go
// getSecurityLevel returns the security level for a local connection.
// It returns an error if a connection is not local.
func getSecurityLevel(network, addr string) (credentials.SecurityLevel, error) {
	switch {
	// Local TCP connection
	case strings.HasPrefix(addr, "127."), strings.HasPrefix(addr, "[::1]:"):
		return credentials.NoSecurity, nil
	// Windows named pipe connection
	case network == "pipe" && strings.HasPrefix(addr, `\\.\pipe\`):
		return credentials.NoSecurity, nil
	// UDS connection
	case network == "unix":
		return credentials.PrivacyAndIntegrity, nil
	// Not a local connection and should fail
	default:
		return credentials.InvalidSecurityLevel, fmt.Errorf("local credentials rejected connection to non-local address %q", addr)
	}
}

func (*localTC) ClientHandshake(_ context.Context, _ string, conn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	secLevel, err := getSecurityLevel(conn.RemoteAddr().Network(), conn.RemoteAddr().String())
	if err != nil {
		return nil, nil, err
	}
	return conn, info{credentials.CommonAuthInfo{SecurityLevel: secLevel}}, nil
}

func (*localTC) ServerHandshake(conn net.Conn) (net.Conn, credentials.AuthInfo, error) {
	secLevel, err := getSecurityLevel(conn.RemoteAddr().Network(), conn.RemoteAddr().String())
	if err != nil {
		return nil, nil, err
	}
	return conn, info{credentials.CommonAuthInfo{SecurityLevel: secLevel}}, nil
}
```

`getSecurityLevel` 按 RemoteAddr 的字符串与网络类型判定：`127.` 前缀或 `[::1]:` 前缀的本地 TCP 返回 `NoSecurity`；网络为 `pipe` 且地址以 Windows 命名管道前缀开始时返回 `NoSecurity`；网络为 `unix` 的 UDS 返回 `PrivacyAndIntegrity`；其他地址返回错误 `local credentials rejected connection to non-local address %q`。`ClientHandshake` 与 `ServerHandshake` 都用 `conn.RemoteAddr().Network()` 与 `.String()` 调用该函数，再返回 `local` 类型的 `info`。因此 UDS 被视为同时具备隐私与完整性，而本地回环 TCP 仍为明文级别，要求安全传输的每 RPC 凭证在回环 TCP 上会被拒绝；`unix` 判定未进一步校验对端身份或文件权限，安全性依赖操作系统。

### 25. advancedtls 验证级别枚举

原文件 `security/advancedtls/advancedtls.go` L164-181：
```go
// VerificationType is the enum type that represents different levels of
// verification users could set, both on client side and on server side.
type VerificationType int

const (
	// CertAndHostVerification indicates doing both certificate signature check
	// and hostname check.
	CertAndHostVerification VerificationType = iota
	// CertVerification indicates doing certificate signature check only. Setting
	// this field without proper custom verification check would leave the
	// application susceptible to the MITM attack.
	CertVerification
	// SkipVerification indicates skipping both certificate signature check and
	// hostname check. If setting this field, proper custom verification needs to
	// be implemented in order to complete the authentication. Setting this field
	// with a nil custom verification would raise an error.
	SkipVerification
)
```

`VerificationType` 默认零值为 `CertAndHostVerification`（同时校验证书链与主机名）；`CertVerification` 只校验证书签名而不校主机名，注释警告缺少恰当自定义校验会面临中间人攻击；`SkipVerification` 两者都跳过，若未设置 `AdditionalPeerVerification`，`clientConfig` 在 L253-255 报错，服务端在要求客户端证书时也会在 L339-341 报错。这组枚举决定了 `buildVerifyFunc` 是否调用 `x509.Verify`，以及是否设置 `DNSName`。

### 26. advancedtls 验证回调的构建与执行边界

原文件 `security/advancedtls/advancedtls.go` L549-635：
```go
func buildVerifyFunc(c *advancedTLSCreds,
	serverName string,
	rawConn net.Conn,
	peerVerifiedChains *CertificateChains) (verifyPeerCertificateFunc, verifyConnectionFunc) {
	var (
		chains   CertificateChains
		leafCert *x509.Certificate
		rawCerts [][]byte
	)
	verifyPeerCertFunc := func(rc [][]byte, verifiedChains [][]*x509.Certificate) error {
		if len(rc) == 0 {
			return fmt.Errorf("no peer certificates presented")
		}
		rawCerts = rc
		chains = verifiedChains
		rawCertList := make([]*x509.Certificate, len(rawCerts))
		for i, asn1Data := range rawCerts {
			cert, err := x509.ParseCertificate(asn1Data)
			if err != nil {
				return err
			}
			rawCertList[i] = cert
		}
		if c.verificationType == CertAndHostVerification || c.verificationType == CertVerification {
			// perform possible trust credential reloading and certificate check
			rootCAs := c.config.RootCAs
			if !c.isClient {
				rootCAs = c.config.ClientCAs
			}
			// Reload root CA certs.
			if rootCAs == nil && c.getRootCertificates != nil {
				results, err := c.getRootCertificates(&ConnectionInfo{
					RawConn:  rawConn,
					RawCerts: rawCerts,
				})
				if err != nil {
					return err
				}
				rootCAs = results.TrustCerts
			}
			// Verify peers' certificates against RootCAs and get verifiedChains.
			keyUsages := []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}
			if c.isClient {
				if c.skipServerAuthEKU {
					keyUsages = []x509.ExtKeyUsage{x509.ExtKeyUsageAny}
				} else {
					keyUsages = []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
				}
			}
			opts := x509.VerifyOptions{
				Roots:         rootCAs,
				CurrentTime:   time.Now(),
				Intermediates: x509.NewCertPool(),
				KeyUsages:     keyUsages,
			}
			for _, cert := range rawCertList[1:] {
				opts.Intermediates.AddCert(cert)
			}
			// Perform default hostname check if specified.
			if c.isClient && c.verificationType == CertAndHostVerification && serverName != "" {
				parsedName, _, err := net.SplitHostPort(serverName)
				if err != nil {
					// If the serverName had no host port or if the serverName cannot be
					// parsed, use it as-is.
					parsedName = serverName
				}
				opts.DNSName = parsedName
			}
			var err error
			chains, err = rawCertList[0].Verify(opts)
			if err != nil {
				return err
			}
			leafCert = rawCertList[0]
		}
		// Perform certificate revocation check if specified.
		if c.revocationOptions != nil {
			verifiedChains := chains
			if verifiedChains == nil {
				verifiedChains = CertificateChains{rawCertList}
			}
			if err := checkChainRevocation(verifiedChains, *c.revocationOptions); err != nil {
				return err
			}
		}
		*peerVerifiedChains = chains
		return nil
```

`buildVerifyFunc` 返回 `VerifyPeerCertificate`（并在有自定义校验时再返回 `VerifyConnection`）。闭包先拒绝空证书列表，解析全部证书；若验证类型不是 `SkipVerification`，选择 `RootCAs`（客户端）或 `ClientCAs`（服务端），在证书池为空且设置了 `getRootCertificates` 时按连接重载根证书；客户端 EKU 为 `ServerAuth`（`skipServerAuthEKU` 为真时改为 `ExtKeyUsageAny`），服务端为 `ClientAuth`；把 `rawCertList[1:]` 作为中间证书，客户端且 `CertAndHostVerification` 且 `serverName` 非空时拆分并设置 `DNSName`，随后调用叶证书 `Verify` 并记录 `leafCert`。若配置了 `revocationOptions`，使用验证链（为空则用原始链）调用 `checkChainRevocation`。最后把链写入输出参数 `peerVerifiedChains`；当 `verifyFunc` 非空时 `VerifyConnection` 会携带 `HandshakeVerificationInfo` 调用用户自定义后置校验。整个流程配合 `InsecureSkipVerify: true` 接管了标准库的全部验证职责，任何分支遗漏都会直接放开握手。

### 27. CRL 链级吊销判定：任一未吊销链即放行

原文件 `security/advancedtls/crl.go` L117-142：
```go
// checkChainRevocation checks the verified certificate chain
// for revoked certificates based on RFC5280.
func checkChainRevocation(verifiedChains [][]*x509.Certificate, cfg RevocationOptions) error {
	// Iterate the verified chains looking for one that is RevocationUnrevoked.
	// A single RevocationUnrevoked chain is enough to allow the connection, and a single RevocationRevoked
	// chain does not mean the connection should fail.
	count := make(map[revocationStatus]int)
	for _, chain := range verifiedChains {
		switch checkChain(chain, cfg) {
		case RevocationUnrevoked:
			// If any chain is RevocationUnrevoked then return no error.
			return nil
		case RevocationRevoked:
			// If this chain is revoked, keep looking for another chain.
			count[RevocationRevoked]++
			continue
		case RevocationUndetermined:
			count[RevocationUndetermined]++
			if cfg.DenyUndetermined {
				continue
			}
			return nil
		}
	}
	return fmt.Errorf("no unrevoked chains found: %v", count)
}
```

`checkChainRevocation` 遍历所有已验证链并汇总状态：遇到 `RevocationUnrevoked` 立即返回 nil，注释明确一条未吊销链即可放行，一条被吊销链不代表连接必须失败；遇到 `RevocationRevoked` 计数后继续；遇到 `RevocationUndetermined` 计数后，仅当 `cfg.DenyUndetermined` 为真才继续寻找其他链，否则直接返回 nil；全部链都不可接受时返回 `no unrevoked chains found: <counts>`。由于 `RevocationOptions.DenyUndetermined` 的零值为 false，默认策略对“找不到或无法验证 CRL”是放行的，只有显式开启才转为拒绝。

### 28. CRL 签名校验：限定连接证书链与 KeyUsage

原文件 `security/advancedtls/crl.go` L365-387：
```go
func verifyCRL(crl *CRL, chain []*x509.Certificate) error {
	// RFC5280, 6.3.3 (f) Obtain and validate the certification path for the issuer of the complete CRL
	// We intentionally limit our CRLs to be signed with the same certificate path as the certificate
	// so we can use the chain from the connection.

	for _, c := range chain {
		// Use the key where the subject and KIDs match.
		// This departs from RFC4158, 3.5.12 which states that KIDs
		// cannot eliminate certificates, but RFC5280, 5.2.1 states that
		// "Conforming CRL issuers MUST use the key identifier method, and MUST
		// include this extension in all CRLs issued."
		// So, this is much simpler than RFC4158 and should be compatible.
		if bytes.Equal(c.SubjectKeyId, crl.authorityKeyID) && bytes.Equal(c.RawSubject, crl.rawIssuer) {
			// RFC5280, 6.3.3 (f) Key usage and cRLSign bit.
			if c.KeyUsage != 0 && c.KeyUsage&x509.KeyUsageCRLSign == 0 {
				return fmt.Errorf("verifyCRL: The certificate can't be used for issuing CRLs")
			}
			// RFC5280, 6.3.3 (g) Validate signature.
			return crl.certList.CheckSignatureFrom(c)
		}
	}
	return fmt.Errorf("verifyCRL: No certificates matched CRL issuer (%v)", crl.certList.Issuer)
}
```

`verifyCRL` 有意把 CRL 的签发者限制在连接已验证的证书链内，使用 `c` 同时匹配 CRL 的 `authorityKeyID` 与证书 `SubjectKeyId`，并比较 `c.RawSubject` 与 CRL 原始 issuer；匹配后若证书 `KeyUsage != 0` 且不含 `x509.KeyUsageCRLSign` 返回错误，否则调用 `crl.certList.CheckSignatureFrom(c)` 验证 CRL 签名；没有任何链上证书匹配时返回 `verifyCRL: No certificates matched CRL issuer (%v)`。该设计简化了 RFC 5280 路径获取，但也意味着 CRL 必须由连接链上的某个证书签发；此外 `KeyUsage` 为 0 时跳过 `cRLSign` 检查。CRL 解析侧还拒绝 delta CRL、indirect CRL、只含部分证书类型、带 reason 分区或不支持的关键扩展，并要求存在 AKID（见同文件 L314-363）。

## 静态观察与未执行声明

本组节选展示了凭证层的几道关键边界：`CheckSecurityLevel` 对缺少 `CommonAuthInfo` 或零值级别存在兼容旁路；TLS 握手用 `PrivacyAndIntegrity` 标记连接并校验 ALPN，`TLSInfo.ValidateAuthority` 仅在叶证书层面验证 `CallAuthority`；`insecure` 与 `local` 的回环 TCP 均为 `NoSecurity`，且它们的 `ValidateAuthority` 恒放行；OAuth/JWT/STS 凭证在返回 `authorization` 前都做安全级别检查，JWT 文件读取只解析 `exp` 而不验签，STS 允许配置 `http` 交换地址但拒绝重定向；xDS 凭证依赖回退凭证与自定义校验回调；advancedtls 用自定义验证回调整体替代标准校验，其 CRL 检查默认允许 `RevocationUndetermined`。上述结论均为固定提交源码与相关测试文本的静态阅读，未安装、未编译、未执行、未运行、未实测。
