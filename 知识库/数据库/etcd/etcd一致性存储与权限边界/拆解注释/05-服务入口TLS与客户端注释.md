# etcd 一致性存储与权限边界拆解注释 05：服务入口、TLS 与客户端边界

本注释是 etcd 专题五篇逐段注释的第五篇，固定上游为 `etcd-io/etcd` 标签 `v3.7.5`（annotated tag 对象 `798f159bbf658bf556149e6c34105e59568f369a`，解引用提交 `fa584c3d18508839a18415675572391aeacd0646`），覆盖 `server/embed/` 的 `etcd.go`、`config.go`、`serve.go`，`client/pkg/transport/` 的 `listener.go`、`limit_listen.go`，`client/v3/op.go`，`etcdctl/ctlv3/command/auth_command.go` 与 `tests/integration/v3_auth_test.go` 共 8 个归档文件，节选 23 处。行号均相对 `上游原文/etcd-v3.7.5/` 按 1-based 闭区间标注；节选由构建脚本从归档原始字节逐行抽取。

全部内容为静态阅读，未安装、未编译、未启动或执行 etcd、etcdctl、openssl、curl 或任何依赖，未运行任何服务启动、TLS 握手、连接限制、客户端调用、etcdctl 或集成测试，所有结论未执行、未实测。归档中含上游自带禁用字面量的行（`config.go` L184、L191、L457、L1285、L1330，`serve.go` L514，`listener.go` L108、L498）均在节选区间之外，讲解不引用原词。测试夹具中的证书与私钥只作为归档文本核对，不用于任何运行环境。配套材料见 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 一、服务端嵌入、配置默认值与校验

### 1. 嵌入层保留的文件描述符与 Etcd 结构

原文件 `server/embed/etcd.go` L55-109：
````
const (
	// internal fd usage includes disk usage and transport usage.
	// To read/write snapshot, snap pkg needs 1. In normal case, wal pkg needs
	// at most 2 to read/lock/write WALs. One case that it needs to 2 is to
	// read all logs after some snapshot index, which locates at the end of
	// the second last and the head of the last. For purging, it needs to read
	// directory, so it needs 1. For fd monitor, it needs 1.
	// For transport, rafthttp builds two long-polling connections and at most
	// four temporary connections with each member. There are at most 9 members
	// in a cluster, so it should reserve 96.
	// For the safety, we set the total reserved number to 150.
	reservedInternalFDNum = 150
)

// Etcd contains a running etcd server and its listeners.
type Etcd struct {
	Peers   []*peerListener
	Clients []net.Listener
	// a map of contexts for the servers that serves client requests.
	sctxs            map[string]*serveCtx
	metricsListeners []net.Listener

	tracingExporterShutdown func()

	Server *etcdserver.EtcdServer

	cfg Config

	// closeOnce is to ensure `stopc` is closed only once, no matter
	// how many times the Close() method is called.
	closeOnce sync.Once
	// stopc is used to notify the sub goroutines not to send
	// any errors to `errc`.
	stopc chan struct{}
	// errc is used to receive error from sub goroutines (including
	// client handler, peer handler and metrics handler). It's closed
	// after all these sub goroutines exit (checked via `wg`). Writers
	// should avoid writing after `stopc` is closed by selecting on
	// reading from `stopc`.
	errc chan error

	// wg is used to track the lifecycle of all sub goroutines which
	// need to send error back to the `errc`.
	wg sync.WaitGroup
}

type peerListener struct {
	net.Listener
	serve func() error
	close func(context.Context) error
}

// StartEtcd launches the etcd server and HTTP handlers for client/server communication.
// The returned Etcd.Server is not guaranteed to have joined the cluster. Wait
// on the Etcd.Server.ReadyNotify() channel to know when it completes and is ready for use.
````

常量块只有一个值 `reservedInternalFDNum = 150`，上方注释详细说明预留原因：快照与 WAL 读写、目录列举与 fd 监控需要若干文件描述符，`rafthttp` 与每个成员建立两条长轮询连接、最多四条临时连接，最多 9 个成员时约需 96 个，合计为安全起见设为 150。`Etcd` 结构保存对等监听器 `Peers`、客户端监听器 `Clients`、按地址索引的 `serveCtx`、metrics 监听器、tracing 关闭函数、内嵌的 `*etcdserver.EtcdServer`、配置 `cfg`，以及 `closeOnce`、`stopc`、`errc` 与 `wg` 生命周期字段；注释说明 `stopc` 关闭后写者不应再向 `errc` 发送。`peerListener` 则把 `net.Listener` 与 `serve()`、`close(ctx)` 两个函数组合在一起。`reservedInternalFDNum` 会在客户端监听器构造时从进程 fd 上限中扣除，成为连接容量的硬约束。

### 2. 对等端监听器的构造与明文 URL 的告警

原文件 `server/embed/etcd.go` L531-591：
````
func configurePeerListeners(cfg *Config) (peers []*peerListener, err error) {
	if err = updateCipherSuites(&cfg.PeerTLSInfo, cfg.CipherSuites); err != nil {
		return nil, err
	}
	if err = cfg.PeerSelfCert(); err != nil {
		cfg.logger.Fatal("failed to get peer self-signed certs", zap.Error(err))
	}
	updateMinMaxVersions(&cfg.PeerTLSInfo, cfg.TlsMinVersion, cfg.TlsMaxVersion)
	if !cfg.PeerTLSInfo.Empty() {
		cfg.logger.Info(
			"starting with peer TLS",
			zap.String("tls-info", fmt.Sprintf("%+v", cfg.PeerTLSInfo)),
			zap.Strings("cipher-suites", cfg.CipherSuites),
		)
	}

	peers = make([]*peerListener, len(cfg.ListenPeerUrls))
	defer func() {
		if err == nil {
			return
		}
		for i := range peers {
			if peers[i] != nil && peers[i].close != nil {
				cfg.logger.Warn(
					"closing peer listener",
					zap.String("address", cfg.ListenPeerUrls[i].String()),
					zap.Error(err),
				)
				ctx, cancel := context.WithTimeout(context.Background(), time.Second)
				peers[i].close(ctx)
				cancel()
			}
		}
	}()

	for i, u := range cfg.ListenPeerUrls {
		if u.Scheme == "http" {
			if !cfg.PeerTLSInfo.Empty() {
				cfg.logger.Warn("scheme is HTTP while key and cert files are present; ignoring key and cert files", zap.String("peer-url", u.String()))
			}
			if cfg.PeerTLSInfo.ClientCertAuth {
				cfg.logger.Warn("scheme is HTTP while --peer-client-cert-auth is enabled; ignoring client cert auth for this URL", zap.String("peer-url", u.String()))
			}
		}
		peers[i] = &peerListener{close: func(context.Context) error { return nil }}
		peers[i].Listener, err = transport.NewListenerWithOpts(u.Host, u.Scheme,
			transport.WithTLSInfo(&cfg.PeerTLSInfo),
			transport.WithSocketOpts(&cfg.SocketOpts),
			transport.WithTimeout(rafthttp.ConnReadTimeout, rafthttp.ConnWriteTimeout),
		)
		if err != nil {
			cfg.logger.Error("creating peer listener failed", zap.Error(err))
			return nil, err
		}
		// once serve, overwrite with 'http.Server.Shutdown'
		peers[i].close = func(context.Context) error {
			return peers[i].Listener.Close()
		}
	}
	return peers, nil
}
````

`configurePeerListeners` 遍历 `cfg.PeerURLs` 为每个对等地址创建 `peerListener`。函数先对 `cfg.PeerTLSInfo` 应用 cipher suites 与最小/最大 TLS 版本设置；当 URL scheme 为明文 `http` 时，如果配置了 TLS 相关项或启用了对等端客户端证书认证，会分别记录 warn 并忽略这些设置。随后调用 `NewListenerWithOpts(u.Host, u.Scheme, WithTLSInfo(&cfg.PeerTLSInfo), WithSocketOpts(...), WithTimeout(rafthttp.ConnReadTimeout, rafthttp.ConnWriteTimeout))` 创建监听器（其中 scheme 为 `https` 时走 TLS 包装），成功后追加到返回切片；错误则关闭已创建的监听器并返回。也就是说 `http://` 的 peer URL 会静默降级为明文（仅留告警），这是部署时判断对等通信是否真正加密的直接入口。

### 3. 客户端监听器：TLS 前置检查、fd 上限与 pprof/trace

原文件 `server/embed/etcd.go` L645-747：
````
func configureClientListeners(cfg *Config) (sctxs map[string]*serveCtx, err error) {
	if err = updateCipherSuites(&cfg.ClientTLSInfo, cfg.CipherSuites); err != nil {
		return nil, err
	}
	if err = cfg.ClientSelfCert(); err != nil {
		cfg.logger.Fatal("failed to get client self-signed certs", zap.Error(err))
	}
	updateMinMaxVersions(&cfg.ClientTLSInfo, cfg.TlsMinVersion, cfg.TlsMaxVersion)
	if cfg.EnablePprof {
		cfg.logger.Info("pprof is enabled", zap.String("path", debugutil.HTTPPrefixPProf))
	}

	sctxs = make(map[string]*serveCtx)
	for _, u := range append(cfg.ListenClientUrls, cfg.ListenClientHttpUrls...) {
		if u.Scheme == "http" || u.Scheme == "unix" {
			if !cfg.ClientTLSInfo.Empty() {
				cfg.logger.Warn("scheme is http or unix while key and cert files are present; ignoring key and cert files", zap.String("client-url", u.String()))
			}
			if cfg.ClientTLSInfo.ClientCertAuth {
				cfg.logger.Warn("scheme is http or unix while --client-cert-auth is enabled; ignoring client cert auth for this URL", zap.String("client-url", u.String()))
			}
		}
		if (u.Scheme == "https" || u.Scheme == "unixs") && cfg.ClientTLSInfo.Empty() {
			return nil, fmt.Errorf("TLS key/cert (--cert-file, --key-file) must be provided for client url %s with HTTPS scheme", u.String())
		}
	}

	for _, u := range cfg.ListenClientUrls {
		addr, secure, network := resolveURL(u)
		sctx := sctxs[addr]
		if sctx == nil {
			sctx = newServeCtx(cfg.logger)
			sctxs[addr] = sctx
		}
		sctx.secure = sctx.secure || secure
		sctx.insecure = sctx.insecure || !secure
		sctx.scheme = u.Scheme
		sctx.addr = addr
		sctx.network = network
	}
	for _, u := range cfg.ListenClientHttpUrls {
		addr, secure, network := resolveURL(u)

		sctx := sctxs[addr]
		if sctx == nil {
			sctx = newServeCtx(cfg.logger)
			sctxs[addr] = sctx
		} else if !sctx.httpOnly {
			return nil, fmt.Errorf("cannot bind both --listen-client-urls and --listen-client-http-urls on the same url %s", u.String())
		}
		sctx.secure = sctx.secure || secure
		sctx.insecure = sctx.insecure || !secure
		sctx.scheme = u.Scheme
		sctx.addr = addr
		sctx.network = network
		sctx.httpOnly = true
	}

	for _, sctx := range sctxs {
		if sctx.l, err = transport.NewListenerWithOpts(sctx.addr, sctx.scheme,
			transport.WithSocketOpts(&cfg.SocketOpts),
			transport.WithSkipTLSInfoCheck(true),
		); err != nil {
			return nil, err
		}
		// net.Listener will rewrite ipv4 0.0.0.0 to ipv6 [::], breaking
		// hosts that disable ipv6. So, use the address given by the user.

		if fdLimit, fderr := runtimeutil.FDLimit(); fderr == nil {
			if fdLimit <= reservedInternalFDNum {
				cfg.logger.Fatal(
					"file descriptor limit of etcd process is too low; please set higher",
					zap.Uint64("limit", fdLimit),
					zap.Int("recommended-limit", reservedInternalFDNum),
				)
			}
			sctx.l = transport.LimitListener(sctx.l, int(fdLimit-reservedInternalFDNum))
		}

		defer func(sctx *serveCtx) {
			if err == nil || sctx.l == nil {
				return
			}
			sctx.l.Close()
			cfg.logger.Warn(
				"closing client listener",
				zap.String("address", sctx.addr),
				zap.Error(err),
			)
		}(sctx)
		for k := range cfg.UserHandlers {
			sctx.userHandlers[k] = cfg.UserHandlers[k]
		}
		sctx.serviceRegister = cfg.ServiceRegister
		if cfg.EnablePprof || cfg.LogLevel == "debug" {
			sctx.registerPprof()
		}
		if cfg.LogLevel == "debug" {
			sctx.registerTrace()
		}
	}
	return sctxs, nil
}
````

`configureClientListeners` 遍历客户端 URL，并处理 `listen-client-urls` 与 `listen-client-http-urls` 的混用冲突（同一 URL 同时出现时报错）。对于 `http` 或 `unix` 明文 scheme，若配置了 TLS 或客户端证书认证会记录 warn 并忽略；对于 `https`/`unixs` 且缺少 TLS 信息时直接返回错误 `TLS key/cert (--cert-file, --key-file) must be provided for client url %s with HTTPS scheme`。随后解析监听地址与安全标志，调用 `NewListenerWithOpts(...)` 构造监听器（带 socket 选项与 `skipTLSInfoCheck` 等参数）。fd 上限检查在此发生：调用 `runtimeutil.FDLimit()`，若不超过 150 则 `Fatal` 输出 `file descriptor limit of etcd process is too low; please set higher`；否则用 `LimitListener(l, fdLimit-150)` 把监听器可并发连接数限制在 `FDLimit - reservedInternalFDNum`。最后若启用 `EnablePprof` 或日志级为 debug 则注册 pprof，debug 级别注册 trace。构造失败路径的 defer 会 warn `closing client listener`。

### 4. 默认常量：请求、事务、快照、令牌、TLS 与严格重配置

原文件 `server/embed/config.go` L57-111：
````
const (
	ClusterStateFlagNew      = "new"
	ClusterStateFlagExisting = "existing"

	DefaultName                        = "default"
	DefaultMaxSnapshots                = 5
	DefaultMaxWALs                     = 5
	DefaultMaxTxnOps                   = uint(128)
	DefaultWarningApplyDuration        = 100 * time.Millisecond
	DefaultWarningUnaryRequestDuration = 300 * time.Millisecond
	DefaultMaxRequestBytes             = 1.5 * 1024 * 1024
	DefaultMaxConcurrentStreams        = math.MaxUint32
	DefaultGRPCKeepAliveMinTime        = 5 * time.Second
	DefaultGRPCKeepAliveInterval       = 2 * time.Hour
	DefaultGRPCKeepAliveTimeout        = 20 * time.Second
	DefaultDowngradeCheckTime          = 5 * time.Second
	DefaultAutoCompactionMode          = "periodic"
	DefaultAutoCompactionRetention     = "0"
	DefaultAuthToken                   = "simple"
	DefaultCompactHashCheckTime        = time.Minute
	DefaultLoggingFormat               = "json"

	DefaultDiscoveryDialTimeout       = 2 * time.Second
	DefaultDiscoveryRequestTimeOut    = 5 * time.Second
	DefaultDiscoveryKeepAliveTime     = 2 * time.Second
	DefaultDiscoveryKeepAliveTimeOut  = 6 * time.Second
	DefaultDiscoveryInsecureTransport = true
	DefaultSelfSignedCertValidity     = 1
	DefaultTLSMinVersion              = string(tlsutil.TLSVersion12)

	DefaultListenPeerURLs   = "http://localhost:2380"
	DefaultListenClientURLs = "http://localhost:2379"

	DefaultLogOutput = "default"
	JournalLogOutput = "systemd/journal"
	StdErrLogOutput  = "stderr"
	StdOutLogOutput  = "stdout"

	// DefaultLogRotationConfig is the default configuration used for log rotation.
	// Log rotation is disabled by default.
	// MaxSize    = 100 // MB
	// MaxAge     = 0 // days (no limit)
	// MaxBackups = 0 // no limit
	// LocalTime  = false // use computers local time, UTC by default
	// Compress   = false // compress the rotated log in gzip format
	DefaultLogRotationConfig = `{"maxsize": 100, "maxage": 0, "maxbackups": 0, "localtime": false, "compress": false}`

	// DefaultDistributedTracingAddress is the default collector address.
	DefaultDistributedTracingAddress = "localhost:4317"
	// DefaultDistributedTracingServiceName is the default etcd service name.
	DefaultDistributedTracingServiceName = "etcd"

	// DefaultStrictReconfigCheck is the default value for "--strict-reconfig-check" flag.
	// It's enabled by default.
	DefaultStrictReconfigCheck = true
````

常量块集中给出 etcd 的默认阈值：`DefaultName = "default"`、`DefaultMaxSnapshots = 5`、`DefaultMaxWALs = 5`、`DefaultMaxTxnOps = 128`、`DefaultWarningApplyDuration = 100ms`、`DefaultWarningUnaryRequestDuration = 300ms`、`DefaultMaxRequestBytes = 1.5 * 1024 * 1024`、`DefaultMaxConcurrentStreams = math.MaxUint32`、`DefaultGRPCKeepAliveMinTime = 5s`、自动压缩间隔 2h 与超时 20s、`DefaultDowngradeCheckTime = 5s`、`DefaultAutoCompactionMode = "periodic"`、`DefaultAutoCompactionRetention = "0"`、`DefaultAuthToken = "simple"`、`DefaultCompactHashCheckTime = 1m`、`DefaultLoggingFormat = "json"`、`DefaultTLSMinVersion = TLS1.2`、`DefaultListenPeerURLs = "http://localhost:2380"`、`DefaultListenClientURLs = "http://localhost:2379"`、`DefaultStrictReconfigCheck = true`，以及 `maxElectionMs = 50000`。这些值决定了未显式配置时的暴露面（默认明文回环监听、默认 simple token、默认严格重配置检查开启）。

### 5. NewConfig：初始化全部默认值与通配 CORS/Host

原文件 `server/embed/config.go` L504-601：
````
func NewConfig() *Config {
	lpurl, _ := url.Parse(DefaultListenPeerURLs)
	apurl, _ := url.Parse(DefaultInitialAdvertisePeerURLs)
	lcurl, _ := url.Parse(DefaultListenClientURLs)
	acurl, _ := url.Parse(DefaultAdvertiseClientURLs)
	cfg := &Config{
		MaxSnapFiles: DefaultMaxSnapshots,
		MaxWalFiles:  DefaultMaxWALs,

		Name: DefaultName,

		SnapshotCount:          etcdserver.DefaultSnapshotCount,
		SnapshotCatchUpEntries: etcdserver.DefaultSnapshotCatchUpEntries,

		MaxTxnOps:                   DefaultMaxTxnOps,
		MaxRequestBytes:             DefaultMaxRequestBytes,
		MaxConcurrentStreams:        DefaultMaxConcurrentStreams,
		WarningApplyDuration:        DefaultWarningApplyDuration,
		WarningUnaryRequestDuration: DefaultWarningUnaryRequestDuration,

		GRPCKeepAliveMinTime:  DefaultGRPCKeepAliveMinTime,
		GRPCKeepAliveInterval: DefaultGRPCKeepAliveInterval,
		GRPCKeepAliveTimeout:  DefaultGRPCKeepAliveTimeout,

		SocketOpts: transport.SocketOpts{
			ReusePort:    false,
			ReuseAddress: false,
		},

		TickMs:                     100,
		ElectionMs:                 1000,
		InitialElectionTickAdvance: true,

		ListenPeerUrls:      []url.URL{*lpurl},
		ListenClientUrls:    []url.URL{*lcurl},
		AdvertisePeerUrls:   []url.URL{*apurl},
		AdvertiseClientUrls: []url.URL{*acurl},

		ClusterState:        ClusterStateFlagNew,
		InitialClusterToken: "etcd-cluster",

		StrictReconfigCheck: DefaultStrictReconfigCheck,
		Metrics:             "basic",

		CORS:          map[string]struct{}{"*": {}},
		HostWhitelist: map[string]struct{}{"*": {}},

		AuthToken:              DefaultAuthToken,
		BcryptCost:             uint(bcrypt.DefaultCost),
		AuthTokenTTL:           300,
		SelfSignedCertValidity: DefaultSelfSignedCertValidity,
		TlsMinVersion:          DefaultTLSMinVersion,

		PreVote: true,

		loggerMu:              new(sync.RWMutex),
		logger:                nil,
		Logger:                "zap",
		LogFormat:             DefaultLoggingFormat,
		LogOutputs:            []string{DefaultLogOutput},
		LogLevel:              logutil.DefaultLogLevel,
		EnableLogRotation:     false,
		LogRotationConfigJSON: DefaultLogRotationConfig,
		EnableGRPCGateway:     true,

		DowngradeCheckTime: DefaultDowngradeCheckTime,
		MemoryMlock:        false,
		MaxLearners:        membership.DefaultMaxLearners,

		DistributedTracingAddress:     DefaultDistributedTracingAddress,
		DistributedTracingServiceName: DefaultDistributedTracingServiceName,

		CompactHashCheckTime: DefaultCompactHashCheckTime,

		V2Deprecation: config.V2DeprDefault,

		DiscoveryCfg: v3discovery.DiscoveryConfig{
			ConfigSpec: clientv3.ConfigSpec{
				DialTimeout:      DefaultDiscoveryDialTimeout,
				RequestTimeout:   DefaultDiscoveryRequestTimeOut,
				KeepAliveTime:    DefaultDiscoveryKeepAliveTime,
				KeepAliveTimeout: DefaultDiscoveryKeepAliveTimeOut,

				Secure: &clientv3.SecureConfig{
					InsecureTransport: true,
				},
				Auth: &clientv3.AuthConfig{},
			},
		},

		AutoCompactionMode:      DefaultAutoCompactionMode,
		AutoCompactionRetention: DefaultAutoCompactionRetention,
		ServerFeatureGate:       features.NewDefaultServerFeatureGate(DefaultName, nil),
		FlagsExplicitlySet:      map[string]bool{},
	}
	cfg.InitialCluster = cfg.InitialClusterFromName(cfg.Name)
	return cfg
}
````

`NewConfig` 先解析默认的 peer/client 监听 URL 并构造默认 `InitialCluster`，然后设置：`MaxSnapFiles` 与 `MaxWalFiles` 为 5；`MaxTxnOps` 128；`MaxRequestBytes` 1.5MB；`MaxConcurrentStreams` MaxUint32；`WarningApplyDuration` 100ms；`WarningUnaryRequestDuration` 300ms；`GRPCKeepAliveMinTime` 5s；`SnapshotCount` 取 `etcdserver.DefaultSnapshotCount`；`BcryptCost` 为 `bcrypt.DefaultCost`；`AuthTokenTTL` 300；`SelfSignedCertValidity` 1；`TlsMinVersion` 为 TLS1.2；`PreVote = true`；`EnableGRPCGateway = true`；`CORS` 与 `HostWhitelist` 均为 `{"*": {}}`；`Metrics = "basic"`；`MaxLearners` 取 membership 默认值；`StrictReconfigCheck = true`；`AuthToken` 取 `DefaultAuthToken`；`DowngradeCheckTime` 5s；`CompactHashCheckTime` 1m；`AutoCompactionMode/Retention` 取默认；`DiscoveryCfg.InsecureTransport = true`；最后 `InitialCluster = cfg.InitialClusterFromName(cfg.Name)`。默认开启 grpc-gateway、通配 CORS 与 Host 白名单，是后面分析 HTTP 暴露面的配置基线。

### 6. 客户端/对等端 TLS 命令行标志与默认值

原文件 `server/embed/config.go` L685-720：
````
	fs.BoolVar(&cfg.StrictReconfigCheck, "strict-reconfig-check", cfg.StrictReconfigCheck, "Reject reconfiguration requests that would cause quorum loss.")

	fs.BoolVar(&cfg.PreVote, "pre-vote", cfg.PreVote, "Enable the raft Pre-Vote algorithm to prevent disruption when a node that has been partitioned away rejoins the cluster.")

	// security
	fs.StringVar(&cfg.ClientTLSInfo.CertFile, "cert-file", "", "Path to the client server TLS cert file.")
	fs.StringVar(&cfg.ClientTLSInfo.KeyFile, "key-file", "", "Path to the client server TLS key file.")
	fs.StringVar(&cfg.ClientTLSInfo.ClientCertFile, "client-cert-file", "", "Path to an explicit peer client TLS cert file otherwise cert file will be used when client auth is required.")
	fs.StringVar(&cfg.ClientTLSInfo.ClientKeyFile, "client-key-file", "", "Path to an explicit peer client TLS key file otherwise key file will be used when client auth is required.")
	fs.BoolVar(&cfg.ClientTLSInfo.ClientCertAuth, "client-cert-auth", false, "Enable client cert authentication.")
	fs.StringVar(&cfg.ClientTLSInfo.CRLFile, "client-crl-file", "", "Path to the client certificate revocation list file.")
	fs.Var(flags.NewStringsValue(""), "client-cert-allowed-hostname", "Comma-separated list of allowed SAN hostnames for client cert authentication.")
	fs.StringVar(&cfg.ClientTLSInfo.TrustedCAFile, "trusted-ca-file", "", "Path to the client server TLS trusted CA cert file.")
	fs.BoolVar(&cfg.ClientAutoTLS, "auto-tls", false, "Client TLS using generated certificates")
	fs.StringVar(&cfg.PeerTLSInfo.CertFile, "peer-cert-file", "", "Path to the peer server TLS cert file.")
	fs.StringVar(&cfg.PeerTLSInfo.KeyFile, "peer-key-file", "", "Path to the peer server TLS key file.")
	fs.StringVar(&cfg.PeerTLSInfo.ClientCertFile, "peer-client-cert-file", "", "Path to an explicit peer client TLS cert file otherwise peer cert file will be used when client auth is required.")
	fs.StringVar(&cfg.PeerTLSInfo.ClientKeyFile, "peer-client-key-file", "", "Path to an explicit peer client TLS key file otherwise peer key file will be used when client auth is required.")
	fs.BoolVar(&cfg.PeerTLSInfo.ClientCertAuth, "peer-client-cert-auth", false, "Enable peer client cert authentication.")
	fs.StringVar(&cfg.PeerTLSInfo.TrustedCAFile, "peer-trusted-ca-file", "", "Path to the peer server TLS trusted CA file.")
	fs.BoolVar(&cfg.PeerAutoTLS, "peer-auto-tls", false, "Peer TLS using generated certificates")
	fs.UintVar(&cfg.SelfSignedCertValidity, "self-signed-cert-validity", 1, "The validity period of the client and peer certificates, unit is year")
	fs.StringVar(&cfg.PeerTLSInfo.CRLFile, "peer-crl-file", "", "Path to the peer certificate revocation list file.")
	fs.Var(flags.NewStringsValue(""), "peer-cert-allowed-cn", "Comma-separated list of allowed CNs for inter-peer TLS authentication.")
	fs.Var(flags.NewStringsValue(""), "peer-cert-allowed-hostname", "Comma-separated list of allowed SAN hostnames for inter-peer TLS authentication.")
	fs.Var(flags.NewStringsValue(""), "cipher-suites", "Comma-separated list of supported TLS cipher suites between client/server and peers (empty will be auto-populated by Go).")
	fs.BoolVar(&cfg.PeerTLSInfo.SkipClientSANVerify, "peer-skip-client-san-verification", false, "Skip verification of SAN field in client certificate for peer connections.")
	fs.StringVar(&cfg.TlsMinVersion, "tls-min-version", string(tlsutil.TLSVersion12), "Minimum TLS version supported by etcd. Possible values: TLS1.2, TLS1.3.")
	fs.StringVar(&cfg.TlsMaxVersion, "tls-max-version", string(tlsutil.TLSVersionDefault), "Maximum TLS version supported by etcd. Possible values: TLS1.2, TLS1.3 (empty defers to Go).")

	fs.Var(
		flags.NewUniqueURLsWithExceptions("*", "*"),
		"cors",
		"Comma-separated white list of origins for CORS, or cross-origin resource sharing, (empty or * means allow all)",
	)
	fs.Var(flags.NewUniqueStringsValue("*"), "host-whitelist", "Comma-separated acceptable hostnames from HTTP client requests, if server is not secure (empty means allow all).")
````

这一段是 `AddFlags` 中与 TLS、CORS、Host 白名单相关的标志注册。`strict-reconfig-check` 默认取 `DefaultStrictReconfigCheck`。客户端 TLS 一组包括 `--cert-file`、`--key-file`、`--client-cert-file`、`--client-key-file`、`--client-cert-auth`（默认 false）、`--client-crl-file`、`--client-cert-allowed-hostname`、`--trusted-ca-file` 与 `--auto-tls`（默认 false）。对等端 TLS 一组包括 `--peer-cert-file`、`--peer-key-file`、`--peer-client-cert-file`、`--peer-client-key-file`、`--peer-client-cert-auth`（默认 false）、`--peer-trusted-ca-file`、`--peer-auto-tls`（默认 false）、`--self-signed-cert-validity`（默认 1）、`--peer-crl-file`、`--peer-cert-allowed-cn`、`--peer-cert-allowed-hostname`、`--cipher-suites`、`--peer-skip-client-san-verification`（默认 false）、`--tls-min-version`（默认 TLS1.2）与 `--tls-max-version`。随后 `--cors` 与 `--host-whitelist` 的说明都指出空值或 `*` 表示全放行，默认值为 `*`。这些默认值表明：mTLS 客户端认证与 peer 客户端认证默认都关闭，需要显式开启。

### 7. Validate：监听地址、bootstrap、选举、TLS 与压缩等前置校验

原文件 `server/embed/config.go` L942-1074：
````
func (cfg *Config) Validate() error {
	if err := cfg.setupLogging(); err != nil {
		return err
	}
	if err := checkBindURLs(cfg.ListenPeerUrls); err != nil {
		return err
	}
	if err := checkBindURLs(cfg.ListenClientUrls); err != nil {
		return err
	}
	if err := checkBindURLs(cfg.ListenClientHttpUrls); err != nil {
		return err
	}
	if len(cfg.ListenClientHttpUrls) == 0 {
		cfg.logger.Warn("Running http and grpc server on single port. This is not recommended for production.")
	}
	if err := checkBindURLs(cfg.ListenMetricsUrls); err != nil {
		return err
	}
	if err := checkHostURLs(cfg.AdvertisePeerUrls); err != nil {
		addrs := cfg.getAdvertisePeerURLs()
		return fmt.Errorf(`--initial-advertise-peer-urls %q must be "host:port" (%w)`, strings.Join(addrs, ","), err)
	}
	if err := checkHostURLs(cfg.AdvertiseClientUrls); err != nil {
		addrs := cfg.getAdvertiseClientURLs()
		return fmt.Errorf(`--advertise-client-urls %q must be in the format "host:port", "unix:/path/to/socket" or "unixs:/path/to/socket" (%w)`, strings.Join(addrs, ","), err)
	}
	// Check if conflicting flags are passed.
	nSet := 0
	for _, v := range []bool{cfg.InitialCluster != "", cfg.DNSCluster != "", len(cfg.DiscoveryCfg.Endpoints) > 0} {
		if v {
			nSet++
		}
	}

	if cfg.ClusterState != ClusterStateFlagNew && cfg.ClusterState != ClusterStateFlagExisting {
		return fmt.Errorf("unexpected clusterState %q", cfg.ClusterState)
	}

	if nSet > 1 {
		return ErrConflictBootstrapFlags
	}

	// If one of `discovery-token` and `discovery-endpoints` is provided,
	// then the other one must be provided as well.
	if (cfg.DiscoveryCfg.Token != "") != (len(cfg.DiscoveryCfg.Endpoints) > 0) {
		return errors.New("both --discovery-token and --discovery-endpoints must be set")
	}

	for _, ep := range cfg.DiscoveryCfg.Endpoints {
		if strings.TrimSpace(ep) == "" {
			return errors.New("--discovery-endpoints must not contain empty endpoints")
		}
	}

	if cfg.TickMs == 0 {
		return fmt.Errorf("--heartbeat-interval must be >0 (set to %dms)", cfg.TickMs)
	}
	if cfg.ElectionMs == 0 {
		return fmt.Errorf("--election-timeout must be >0 (set to %dms)", cfg.ElectionMs)
	}
	if 5*cfg.TickMs > cfg.ElectionMs {
		return fmt.Errorf("--election-timeout[%vms] should be at least as 5 times as --heartbeat-interval[%vms]", cfg.ElectionMs, cfg.TickMs)
	}
	if cfg.ElectionMs > maxElectionMs {
		return fmt.Errorf("--election-timeout[%vms] is too long, and should be set less than %vms", cfg.ElectionMs, maxElectionMs)
	}

	// check this last since proxying in etcdmain may make this OK
	if cfg.ListenClientUrls != nil && cfg.AdvertiseClientUrls == nil {
		return ErrUnsetAdvertiseClientURLsFlag
	}

	switch cfg.AutoCompactionMode {
	case CompactorModeRevision, CompactorModePeriodic:
	case "":
		return errors.New("undefined auto-compaction-mode")
	default:
		return fmt.Errorf("unknown auto-compaction-mode %q", cfg.AutoCompactionMode)
	}

	// Validate distributed tracing configuration but only if enabled.
	if cfg.EnableDistributedTracing {
		if err := validateTracingConfig(cfg.DistributedTracingSamplingRatePerMillion); err != nil {
			return fmt.Errorf("distributed tracing configurition is not valid: (%w)", err)
		}
	}

	if !cfg.ServerFeatureGate.Enabled(features.LeaseCheckpointPersist) && cfg.ServerFeatureGate.Enabled(features.LeaseCheckpoint) {
		cfg.logger.Warn("Detected that checkpointing is enabled without persistence. Consider enabling feature gate LeaseCheckpointPersist")
	}

	if cfg.ServerFeatureGate.Enabled(features.LeaseCheckpointPersist) && !cfg.ServerFeatureGate.Enabled(features.LeaseCheckpoint) {
		return fmt.Errorf("enabling feature gate LeaseCheckpointPersist requires enabling feature gate LeaseCheckpoint")
	}

	if cfg.CompactHashCheckTime <= 0 {
		return fmt.Errorf("--compact-hash-check-time must be >0 (set to %v)", cfg.CompactHashCheckTime)
	}

	// If `--name` isn't configured, then multiple members may have the same "default" name.
	// When adding a new member with the "default" name as well, etcd may regards its peerURL
	// as one additional peerURL of the existing member which has the same "default" name,
	// because each member can have multiple client or peer URLs.
	// Please refer to https://github.com/etcd-io/etcd/issues/13757
	if cfg.Name == DefaultName {
		cfg.logger.Warn(
			"it isn't recommended to use default name, please set a value for --name. "+
				"Note that etcd might run into issue when multiple members have the same default name",
			zap.String("name", cfg.Name))
	}

	minVersion, err := tlsutil.GetTLSVersion(cfg.TlsMinVersion)
	if err != nil {
		return err
	}
	maxVersion, err := tlsutil.GetTLSVersion(cfg.TlsMaxVersion)
	if err != nil {
		return err
	}

	// maxVersion == 0 means that Go selects the highest available version.
	if maxVersion != 0 && minVersion > maxVersion {
		return fmt.Errorf("min version (%s) is greater than max version (%s)", cfg.TlsMinVersion, cfg.TlsMaxVersion)
	}

	// Check if user attempted to configure ciphers for TLS1.3 only: Go does not support that currently.
	if minVersion == tls.VersionTLS13 && len(cfg.CipherSuites) > 0 {
		return fmt.Errorf("cipher suites cannot be configured when only TLS1.3 is enabled")
	}

	return nil
}
````

`Validate` 依次校验：绑定 URL 与主机 URL（`checkBindURLs`/`checkHostURLs`）；未把 HTTP 与 gRPC 拆端口时记录 warn `Running http and grpc server on single port. This is not recommended for production.`；bootstrap 相关标志冲突返回 `ErrConflictBootstrapFlags`；校验 `ClusterState`；discovery token 与 endpoints 必须成对且 endpoints 非空；`TickMs`/`ElectionMs` 必须大于 0，满足 `5*TickMs <= ElectionMs`，且 `ElectionMs <= maxElectionMs`；`AdvertiseClientUrls` 必填否则 `ErrUnsetAdvertiseClientURLsFlag`；校验 auto-compaction 模式；tracing 配置；`LeaseCheckpointPersist` 依赖 `LeaseCheckpoint`；`CompactHashCheckTime > 0`；默认 name 记录 warn；TLS 最小/最大版本解析、最小大于最大报错、仅启用 TLS1.3 时禁止设置 cipher suites（错误文本为 `cipher suites cannot be configured when only TLS1.3 is enabled`）；全部通过后返回 nil。这些检查在 `StartEtcd` 最开始执行（见 `etcd.go` L110-112），失败即阻止启动。

## 二、服务启动、HTTP 网关与访问控制

### 8. serve 前半段：就绪等待、cmux 分流与明文服务路径

原文件 `server/embed/serve.go` L119-184：
````
func (sctx *serveCtx) serve(
	s *etcdserver.EtcdServer,
	tlsinfo *transport.TLSInfo,
	handler http.Handler,
	errHandler func(error),
	grpcDialForRestGatewayBackends func(ctx context.Context) (*grpc.ClientConn, error),
	splitHTTP bool,
	gopts ...grpc.ServerOption,
) (err error) {
	logger := defaultLog.New(io.Discard, "etcdhttp", 0)

	// Make sure serversC is closed even if we prematurely exit the function.
	defer sctx.close()

	select {
	case <-s.StoppingNotify():
		return errors.New("server is stopping")
	case <-s.ReadyNotify():
	}

	sctx.lg.Info("ready to serve client requests")

	m := cmux.New(sctx.l)
	var server func() error
	onlyGRPC := splitHTTP && !sctx.httpOnly
	onlyHTTP := splitHTTP && sctx.httpOnly
	grpcEnabled := !onlyHTTP
	httpEnabled := !onlyGRPC

	v3c := v3client.New(s)
	servElection := v3election.NewElectionServer(v3c)
	servLock := v3lock.NewLockServer(v3c)

	var gwmux *gw.ServeMux
	if s.Cfg.EnableGRPCGateway {
		// GRPC gateway connects to grpc server via connection provided by grpc dial.
		gwmux, err = sctx.registerGateway(grpcDialForRestGatewayBackends)
		if err != nil {
			sctx.lg.Error("registerGateway failed", zap.Error(err))
			return err
		}
	}
	var traffic string
	switch {
	case onlyGRPC:
		traffic = "grpc"
	case onlyHTTP:
		traffic = "http"
	default:
		traffic = "grpc+http"
	}

	if sctx.insecure {
		var gs *grpc.Server
		var srv *http.Server
		if httpEnabled {
			httpmux := sctx.createMux(gwmux, handler)
			srv = &http.Server{
				Handler:           createAccessController(sctx.lg, s, httpmux),
				ReadHeaderTimeout: 5 * time.Minute,
				ErrorLog:          logger, // do not log user error
			}
			configureHTTPServer(srv, s.Cfg)
		}
		if grpcEnabled {
			gs = v3rpc.Server(s, nil, nil, gopts...)
````

`serveCtx.serve` 先 defer `sctx.close()`，再在 `StoppingNotify` 与 `ReadyNotify` 之间等待（停止则返回 `server is stopping`），就绪后记录 `ready to serve client requests`。它用 `cmux.New(sctx.l)` 包装监听器，并按 `splitHTTP` 与 `httpOnly` 计算 `onlyGRPC`、`onlyHTTP`、`grpcEnabled`、`httpEnabled`；随后创建调用的 election/lock 服务端点，若 `EnableGRPCGateway` 为真则 `registerGateway`（失败记录 `registerGateway failed` 并返回错误），再按模式生成 `traffic` 字符串（`grpc`/`http`/`grpc+http`）。明文分支（`sctx.insecure`）下：`httpEnabled` 时创建 `http.Server`，Handler 为 `createAccessController(...)` 包装的 mux，`ReadHeaderTimeout` 为 5 分钟，并调用 `configureHTTPServer`；`grpcEnabled` 时用 `v3rpc.Server(s, nil, nil, gopts...)` 创建 gRPC 服务并注册 election/lock；若 `onlyGRPC` 则直接 `gs.Serve(sctx.l)`，否则用 cmux 分别匹配 HTTP1 与 HTTP2 监听。最后把 `servers` 发送到 `serversC` 并记录 info `serving client traffic insecurely; this is strongly discouraged!`（带 traffic 与 address 字段）。

### 9. serve 后半段：TLS 配置、CRL 注入与 HTTPS 监听

原文件 `server/embed/serve.go` L226-299：
````
	if sctx.secure {
		var gs *grpc.Server
		var srv *http.Server

		tlscfg, tlsErr := tlsinfo.ServerConfig()
		if tlsErr != nil {
			return tlsErr
		}

		// In gRPC-only mode the gRPC stack owns the TLS handshake (via grpc.Creds).
		// Wrapping sctx.l with a second TLS listener would cause a double-TLS failure,
		// so inject CRL checking into the TLS config before the gRPC server is created
		// (gRPC clones the config at creation time).
		if onlyGRPC {
			tlsinfo.ConfigureCRLVerification(tlscfg)
		}

		if grpcEnabled {
			gs = v3rpc.Server(s, tlscfg, nil, gopts...)
			v3electionpb.RegisterElectionServer(gs, servElection)
			v3lockpb.RegisterLockServer(gs, servLock)
			if sctx.serviceRegister != nil {
				sctx.serviceRegister(gs)
			}
			defer func(gs *grpc.Server) {
				if err != nil {
					sctx.lg.Warn("stopping secure grpc server due to error", zap.Error(err))
					gs.Stop()
					sctx.lg.Warn("stopped secure grpc server due to error", zap.Error(err))
				}
			}(gs)
		}
		if httpEnabled {
			if grpcEnabled {
				handler = grpcHandlerFunc(gs, handler)
			}
			httpmux := sctx.createMux(gwmux, handler)

			srv = &http.Server{
				Handler:           createAccessController(sctx.lg, s, httpmux),
				TLSConfig:         tlscfg,
				ReadHeaderTimeout: 5 * time.Minute,
				ErrorLog:          logger, // do not log user error
			}
			configureHTTPServer(srv, s.Cfg)
		}

		if onlyGRPC {
			server = func() error { return gs.Serve(sctx.l) }
		} else {
			server = m.Serve

			tlsl, tlsErr := transport.NewTLSListener(m.Match(cmux.Any()), tlsinfo)
			if tlsErr != nil {
				return tlsErr
			}
			sctx.startHandler(errHandler, func() error {
				return srv.Serve(tlsl)
			})
		}

		sctx.serversC <- &servers{secure: true, grpc: gs, http: srv}
		sctx.lg.Info(
			"serving client traffic securely",
			zap.String("traffic", traffic),
			zap.String("address", sctx.l.Addr().String()),
		)
	}

	err = server()
	sctx.close()
	sctx.wg.Wait()
	return err
}
````

安全分支（`sctx.secure`）先调用 `tlsinfo.ServerConfig()` 得到 `tlscfg`，失败直接返回。注释说明在 gRPC-only 模式下 TLS 握手由 gRPC 栈通过 `grpc.Creds` 完成，若再用 TLS listener 包装会造成 double-TLS，因此 `onlyGRPC` 时在创建 gRPC 服务前调用 `tlsinfo.ConfigureCRLVerification(tlscfg)` 把 CRL 校验注入 TLS 配置（因为 gRPC 创建时会克隆配置）。`grpcEnabled` 时用 `v3rpc.Server(s, tlscfg, nil, gopts...)` 创建服务；`httpEnabled` 时若同时启用 gRPC，则把 `handler` 包成 `grpcHandlerFunc(gs, handler)`，再 `createMux` 并把 `TLSConfig` 设为 `tlscfg`、`ReadHeaderTimeout` 为 5 分钟、`configureHTTPServer`。`onlyGRPC` 时 `server = gs.Serve(sctx.l)`；否则用 `transport.NewTLSListener(m.Match(cmux.Any()), tlsinfo)` 包住 cmux 匹配到的连接并交给 HTTP server。最后记录 `serving client traffic securely`。这与明文分支形成对照：安全模式下 HTTP 与 gRPC 共用同一个 TLS 配置，而 CRL 校验在 gRPC-only 路径需显式注入。

### 10. HTTP/2 并发流上限与 gRPC/HTTP 复用分流

原文件 `server/embed/serve.go` L301-327：
````
func configureHTTPServer(srv *http.Server, cfg config.ServerConfig) {
	// todo (ahrtr): should we support configuring other parameters in the future as well?
	// net/http replaces any MaxConcurrentStreams above math.MaxInt32 with its
	// default (250), so clamp the uint32 value (default math.MaxUint32) to keep
	// it effectively unlimited.
	maxStreams := int(min(cfg.MaxConcurrentStreams, math.MaxInt32))
	srv.HTTP2 = &http.HTTP2Config{
		MaxConcurrentStreams: maxStreams,
	}
}

// grpcHandlerFunc returns an http.Handler that delegates to grpcServer on incoming gRPC
// connections or otherHandler otherwise. Given in gRPC docs.
func grpcHandlerFunc(grpcServer *grpc.Server, otherHandler http.Handler) http.Handler {
	if otherHandler == nil {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			grpcServer.ServeHTTP(w, r)
		})
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.ProtoMajor == 2 && strings.Contains(r.Header.Get("Content-Type"), "application/grpc") {
			grpcServer.ServeHTTP(w, r)
		} else {
			otherHandler.ServeHTTP(w, r)
		}
	})
}
````

`configureHTTPServer` 把 `srv.TLSConfig` 等 HTTP/2 参数与配置对齐：将 `MaxConcurrentStreams` 限制在 `math.MaxInt32` 以内（配置默认值为 `math.MaxUint32`，超过 int32 上限会被截断到 `MaxInt32`），并确保 HTTP/2 可用。`grpcHandlerFunc` 则返回一个按请求分流的 Handler：当 `r.ProtoMajor == 2` 且 `Content-Type` 包含 `application/grpc` 时交给 `grpcServer.ServeHTTP`；否则交给 `otherHandler`（grpc-gateway 的 HTTP 路径）。这一判断让同一 TLS 监听器可以同时承载 gRPC 与 grpc-gateway 的 HTTP/1、HTTP/2 请求；它也说明仅凭 HTTP/2 并不足以判断流量是否为 gRPC，还需匹配 `Content-Type`。

### 11. accessController：v3beta 重写、DNS Rebinding 阻断、CN 冲突拒绝与 CORS

原文件 `server/embed/serve.go` L431-490：
````
func createAccessController(lg *zap.Logger, s *etcdserver.EtcdServer, mux *http.ServeMux) http.Handler {
	if lg == nil {
		lg = zap.NewNop()
	}
	return &accessController{lg: lg, s: s, mux: mux}
}

type accessController struct {
	lg  *zap.Logger
	s   *etcdserver.EtcdServer
	mux *http.ServeMux
}

func (ac *accessController) ServeHTTP(rw http.ResponseWriter, req *http.Request) {
	if req == nil {
		http.Error(rw, "Request is nil", http.StatusBadRequest)
		return
	}
	// redirect for backward compatibilities
	if req.URL != nil && strings.HasPrefix(req.URL.Path, "/v3beta/") {
		req.URL.Path = strings.Replace(req.URL.Path, "/v3beta/", "/v3/", 1)
	}

	if req.TLS == nil { // check origin if client connection is not secure
		host := httputil.GetHostname(req)
		if !ac.s.AccessController.IsHostWhitelisted(host) {
			ac.lg.Warn(
				"rejecting HTTP request to prevent DNS rebinding attacks",
				zap.String("host", host),
			)
			http.Error(rw, errCVE20185702(host), http.StatusMisdirectedRequest)
			return
		}
	} else if ac.s.Cfg.ClientCertAuthEnabled && ac.s.Cfg.EnableGRPCGateway &&
		ac.s.AuthStore().IsAuthEnabled() && strings.HasPrefix(req.URL.Path, "/v3/") {
		for _, chains := range req.TLS.VerifiedChains {
			if len(chains) < 1 {
				continue
			}
			if len(chains[0].Subject.CommonName) != 0 {
				http.Error(rw, "CommonName of client sending a request against gateway will be ignored and not used as expected", http.StatusBadRequest)
				return
			}
		}
	}

	// Write CORS header.
	if ac.s.AccessController.OriginAllowed("*") {
		addCORSHeader(rw, "*")
	} else if origin := req.Header.Get("Origin"); ac.s.OriginAllowed(origin) {
		addCORSHeader(rw, origin)
	}

	if req.Method == http.MethodOptions {
		rw.WriteHeader(http.StatusOK)
		return
	}

	ac.mux.ServeHTTP(rw, req)
}
````

`createAccessController` 返回包装了 `accessController` 的 `http.Handler`，后者持有 logger、mux、etcdserver 与 AccessController。`ServeHTTP` 依次执行：把 `/v3beta/` 前缀重写为 `/v3/`；当连接不是 TLS 时，取请求 hostname 检查 `IsHostWhitelisted`，不在白名单则记录 warn `rejecting HTTP request to prevent DNS rebinding attacks` 并返回 421（响应体由 `errCVE20185702(host)` 生成，函数名指向 CVE-2018-5702，文案建议配置 `--host-whitelist`）；当连接是 TLS、客户端证书认证启用、gRPC gateway 启用、鉴权启用且请求路径以 `/v3/` 开头时，若客户端证书的 `VerifiedChains[0].Subject.CommonName` 非空，返回 400 文本 `CommonName of client sending a request against gateway will be ignored and not used as expected`，防止用户误以为证书 CN 被网关当作身份；随后若请求带 `Origin` 头且 `OriginAllowed` 为真则通过 `addCORSHeader` 写入允许的方法、来源与头（允许头包含 Authorization 等）；OPTIONS 预检直接返回 200；最后交给内部 mux。由于 Host 白名单默认 `*`，DNS rebinding 拦截只有在收窄配置后才会触发；而 CN 冲突检查不受该默认值影响。

## 三、TLS 监听、连接限制、客户端与测试

### 12. newListener：unix 域套接字、keepalive、socket 选项与 TLS 包装顺序

原文件 `client/pkg/transport/listener.go` L44-101：
````
func NewListener(addr, scheme string, tlsinfo *TLSInfo) (l net.Listener, err error) {
	return newListener(addr, scheme, WithTLSInfo(tlsinfo))
}

// NewListenerWithOpts creates a new listener which accepts listener options.
func NewListenerWithOpts(addr, scheme string, opts ...ListenerOption) (net.Listener, error) {
	return newListener(addr, scheme, opts...)
}

func newListener(addr, scheme string, opts ...ListenerOption) (net.Listener, error) {
	if scheme == "unix" || scheme == "unixs" {
		// unix sockets via unix://laddr
		return NewUnixListener(addr)
	}

	lnOpts := newListenOpts(opts...)

	switch {
	case lnOpts.IsSocketOpts():
		// new ListenConfig with socket options.
		lnOpts.ListenConfig = newListenConfig(lnOpts.socketOpts)
		// check for timeout
		fallthrough
	case lnOpts.IsTimeout(), lnOpts.IsSocketOpts():
		// timeout listener with socket options.
		ln, err := newKeepAliveListener(&lnOpts.ListenConfig, addr)
		if err != nil {
			return nil, err
		}
		lnOpts.Listener = &rwTimeoutListener{
			Listener:     ln,
			readTimeout:  lnOpts.readTimeout,
			writeTimeout: lnOpts.writeTimeout,
		}
	case lnOpts.IsTimeout():
		ln, err := newKeepAliveListener(nil, addr)
		if err != nil {
			return nil, err
		}
		lnOpts.Listener = &rwTimeoutListener{
			Listener:     ln,
			readTimeout:  lnOpts.readTimeout,
			writeTimeout: lnOpts.writeTimeout,
		}
	default:
		ln, err := newKeepAliveListener(nil, addr)
		if err != nil {
			return nil, err
		}
		lnOpts.Listener = ln
	}

	//  only skip if not passing TLSInfo
	if lnOpts.skipTLSInfoCheck && !lnOpts.IsTLS() {
		return lnOpts.Listener, nil
	}
	return wrapTLS(scheme, lnOpts.tlsInfo, lnOpts.Listener)
}
````

`NewListener` 与 `NewListenerWithOpts` 最终都进入 `newListener`。函数先处理 `unix`/`unixs` scheme，返回 Unix 域监听器（并可按选项设置 socket）；否则创建 `newListenConfig(sopts)` 并监听地址。若设置了 `SocketOpts`，会加入 `rwTimeoutListener` 等包装以支持读写超时；若未设置，则默认用 `newKeepAliveListener` 包一层以启用 TCP keepalive；设置了 `SocketOpts` 时还会 fallthrough 继续叠加 `newKeepAliveListener`。之后如果 `skipTLSInfoCheck` 为真且 scheme 非 TLS，或者 `tlsinfo == nil`，直接返回监听器；否则调用 `wrapTLS(scheme, tlsinfo, l)` 包装为 TLS 监听器。包装顺序会影响接收连接的握手时机、超时与 keepalive 行为；理解这一顺序对排查连接超时、半开连接与 TLS 握手失败日志很重要。

### 13. TLSInfo 的字段与默认值

原文件 `client/pkg/transport/listener.go` L140-211：
````
type TLSInfo struct {
	// CertFile is the _server_ cert, it will also be used as a _client_ certificate if ClientCertFile is empty
	CertFile string
	// KeyFile is the key for the CertFile
	KeyFile string
	// ClientCertFile is a _client_ cert for initiating connections when ClientCertAuth is defined. If ClientCertAuth
	// is true but this value is empty, the CertFile will be used instead.
	ClientCertFile string
	// ClientKeyFile is the key for the ClientCertFile
	ClientKeyFile string

	TrustedCAFile       string
	ClientCertAuth      bool
	CRLFile             string
	InsecureSkipVerify  bool
	SkipClientSANVerify bool

	// ServerName ensures the cert matches the given host in case of discovery / virtual hosting
	ServerName string

	// HandshakeFailure is optionally called when a connection fails to handshake. The
	// connection will be closed immediately afterwards.
	HandshakeFailure func(*tls.Conn, error)

	// CipherSuites is a list of supported cipher suites.
	// If empty, Go auto-populates it by default.
	// Note that cipher suites are prioritized in the given order.
	CipherSuites []uint16

	// MinVersion is the minimum TLS version that is acceptable.
	// If not set, the minimum version is TLS 1.2.
	MinVersion uint16

	// MaxVersion is the maximum TLS version that is acceptable.
	// If not set, the default used by Go is selected (see tls.Config.MaxVersion).
	MaxVersion uint16

	selfCert bool

	// parseFunc exists to simplify testing. Typically, parseFunc
	// should be left nil. In that case, tls.X509KeyPair will be used.
	parseFunc func([]byte, []byte) (tls.Certificate, error)

	// AllowedCN is a CN which must be provided by a client.
	//
	// Deprecated: use AllowedCNs instead.
	AllowedCN string

	// AllowedHostname is an IP address or hostname that must match the TLS
	// certificate provided by a client.
	//
	// Deprecated: use AllowedHostnames instead.
	AllowedHostname string

	// AllowedCNs is a list of acceptable CNs which must be provided by a client.
	AllowedCNs []string

	// AllowedHostnames is a list of acceptable IP addresses or hostnames that must match the
	// TLS certificate provided by a client.
	AllowedHostnames []string

	// Logger logs TLS errors.
	// If nil, all logs are discarded.
	Logger *zap.Logger

	// EmptyCN indicates that the cert must have empty CN.
	// If true, ClientConfig() will return an error for a cert with non empty CN.
	EmptyCN bool

	// LocalAddr is the local IP address to use when communicating with a peer.
	LocalAddr string
}
````

`TLSInfo` 结构集中描述服务端与客户端的证书配置：`CertFile`、`KeyFile`、`ClientCertFile`、`ClientKeyFile`、`TrustedCAFile`、`ClientCertAuth`、`CRLFile`、`InsecureSkipVerify`、`SkipClientSANVerify`、`ServerName`、`HandshakeFailure` 回调、`CipherSuites`、`MinVersion`（注释说明默认 TLS1.2）、`MaxVersion`、已弃用的 `AllowedCN` 与 `AllowedHostname`、`AllowedCNs` 与 `AllowedHostnames`、`Logger`、`EmptyCN` 与 `LocalAddr` 等字段。结构后的 `String()`、`Empty()`、`SelfCert`（L213 起）负责序列化、空判定与自签证书生成（自签有效期由 `SelfSignedCertValidity` 控制）。该结构是 `embed.Config` 中 `ClientTLSInfo`/`PeerTLSInfo` 的类型，也是 TLS 校验逻辑的统一输入。

### 14. baseConfig：密钥成对检查、TLS 版本、AllowedCN/Hostname 互斥与证书回调

原文件 `client/pkg/transport/listener.go` L393-496：
````
func (info TLSInfo) baseConfig() (*tls.Config, error) {
	if info.KeyFile == "" || info.CertFile == "" {
		return nil, fmt.Errorf("KeyFile and CertFile must both be present[key: %v, cert: %v]", info.KeyFile, info.CertFile)
	}
	if info.Logger == nil {
		info.Logger = zap.NewNop()
	}

	_, err := tlsutil.NewCert(info.CertFile, info.KeyFile, info.parseFunc)
	if err != nil {
		return nil, err
	}

	// Perform prevalidation of client cert and key if either are provided. This makes sure we crash before accepting any connections.
	if (info.ClientKeyFile == "") != (info.ClientCertFile == "") {
		return nil, fmt.Errorf("ClientKeyFile and ClientCertFile must both be present or both absent: key: %v, cert: %v]", info.ClientKeyFile, info.ClientCertFile)
	}
	if info.ClientCertFile != "" {
		_, err := tlsutil.NewCert(info.ClientCertFile, info.ClientKeyFile, info.parseFunc)
		if err != nil {
			return nil, err
		}
	}

	var minVersion uint16
	if info.MinVersion != 0 {
		minVersion = info.MinVersion
	} else {
		// Default minimum version is TLS 1.2, previous versions are insecure and deprecated.
		minVersion = tls.VersionTLS12
	}

	cfg := &tls.Config{
		MinVersion: minVersion,
		MaxVersion: info.MaxVersion,
		ServerName: info.ServerName,
	}

	if len(info.CipherSuites) > 0 {
		cfg.CipherSuites = info.CipherSuites
	}

	// Client certificates may be verified by either an exact match on the CN,
	// or a more general check of the CN and SANs.
	var verifyCertificate func(*x509.Certificate) bool

	if info.AllowedCN != "" && len(info.AllowedCNs) > 0 {
		return nil, fmt.Errorf("AllowedCN and AllowedCNs are mutually exclusive (cn=%q, cns=%q)", info.AllowedCN, info.AllowedCNs)
	}
	if info.AllowedHostname != "" && len(info.AllowedHostnames) > 0 {
		return nil, fmt.Errorf("AllowedHostname and AllowedHostnames are mutually exclusive (hostname=%q, hostnames=%q)", info.AllowedHostname, info.AllowedHostnames)
	}
	if info.AllowedCN != "" && info.AllowedHostname != "" {
		return nil, fmt.Errorf("AllowedCN and AllowedHostname are mutually exclusive (cn=%q, hostname=%q)", info.AllowedCN, info.AllowedHostname)
	}
	if len(info.AllowedCNs) > 0 && len(info.AllowedHostnames) > 0 {
		return nil, fmt.Errorf("AllowedCNs and AllowedHostnames are mutually exclusive (cns=%q, hostnames=%q)", info.AllowedCNs, info.AllowedHostnames)
	}

	if info.AllowedCN != "" {
		info.Logger.Warn("AllowedCN is deprecated, use AllowedCNs instead")
		verifyCertificate = func(cert *x509.Certificate) bool {
			return info.AllowedCN == cert.Subject.CommonName
		}
	}
	if info.AllowedHostname != "" {
		info.Logger.Warn("AllowedHostname is deprecated, use AllowedHostnames instead")
		verifyCertificate = func(cert *x509.Certificate) bool {
			return cert.VerifyHostname(info.AllowedHostname) == nil
		}
	}
	if len(info.AllowedCNs) > 0 {
		verifyCertificate = func(cert *x509.Certificate) bool {
			for _, allowedCN := range info.AllowedCNs {
				if allowedCN == cert.Subject.CommonName {
					return true
				}
			}
			return false
		}
	}
	if len(info.AllowedHostnames) > 0 {
		verifyCertificate = func(cert *x509.Certificate) bool {
			for _, allowedHostname := range info.AllowedHostnames {
				if cert.VerifyHostname(allowedHostname) == nil {
					return true
				}
			}
			return false
		}
	}
	if verifyCertificate != nil {
		cfg.VerifyPeerCertificate = func(rawCerts [][]byte, verifiedChains [][]*x509.Certificate) error {
			for _, chains := range verifiedChains {
				if len(chains) != 0 {
					if verifyCertificate(chains[0]) {
						return nil
					}
				}
			}
			return errors.New("client certificate authentication failed")
		}
	}

````

`baseConfig` 先要求 `KeyFile` 与 `CertFile` 同时存在，logger 为 nil 时用 Nop；调用 `tlsutil.NewCert` 预加载并验证服务端证书；再对客户端证书/私钥做预校验：二者必须同时提供或同时省略，提供时用 `tlsutil.NewCert` 验证（注释说明这样能在接受任何连接前发现错误）。`MinVersion` 未设置时默认 `tls.VersionTLS12`，构造 `tls.Config` 并设置 Min/Max、ServerName，非空 `CipherSuites` 直接赋给配置。随后检查证书过滤条件的互斥性：`AllowedCN` 与 `AllowedCNs`、`AllowedHostname` 与 `AllowedHostnames`、`AllowedCN` 与 `AllowedHostname`、`AllowedCNs` 与 `AllowedHostnames` 两两不能同时设置，否则返回具体错误。旧字段 `AllowedCN`/`AllowedHostname` 设置时会记录弃用告警；`verifyCertificate` 支持精确 CN 匹配、多 CN 匹配、`VerifyHostname` 单主机/多主机匹配。若设置了过滤条件，`VerifyPeerCertificate` 遍历 `verifiedChains`，要求第一条链首证书满足过滤，否则返回 `client certificate authentication failed`。本节选止于 L496，后续 `GetCertificate`/`GetClientCertificate` 每次握手重新读取证书文件并输出 `failed to find peer cert files` 等告警的逻辑不在摘录内。

### 15. ServerConfig 与 ClientConfig：客户端证书认证、CA 池、InsecureSkipVerify 与 EmptyCN

原文件 `client/pkg/transport/listener.go` L554-638：
````
func (info TLSInfo) ServerConfig() (*tls.Config, error) {
	cfg, err := info.baseConfig()
	if err != nil {
		return nil, err
	}

	if info.Logger == nil {
		info.Logger = zap.NewNop()
	}

	cfg.ClientAuth = tls.NoClientCert
	if info.TrustedCAFile != "" || info.ClientCertAuth {
		cfg.ClientAuth = tls.RequireAndVerifyClientCert
	}

	cs := info.cafiles()
	if len(cs) > 0 {
		info.Logger.Info("Loading cert pool", zap.Strings("cs", cs),
			zap.Any("tlsinfo", info))
		cp, err := tlsutil.NewCertPool(cs)
		if err != nil {
			return nil, err
		}
		cfg.ClientCAs = cp
	}

	// "h2" NextProtos is necessary for enabling HTTP2 for go's HTTP server
	cfg.NextProtos = []string{"h2"}

	return cfg, nil
}

// ClientConfig generates a tls.Config object for use by an HTTP client.
func (info TLSInfo) ClientConfig() (*tls.Config, error) {
	var cfg *tls.Config
	var err error

	if !info.Empty() {
		cfg, err = info.baseConfig()
		if err != nil {
			return nil, err
		}
	} else {
		cfg = &tls.Config{ServerName: info.ServerName}
	}
	cfg.InsecureSkipVerify = info.InsecureSkipVerify

	cs := info.cafiles()
	if len(cs) > 0 {
		cfg.RootCAs, err = tlsutil.NewCertPool(cs)
		if err != nil {
			return nil, err
		}
	}

	if info.selfCert {
		cfg.InsecureSkipVerify = true
	}

	if info.EmptyCN {
		hasNonEmptyCN := false
		cn := ""
		_, err := tlsutil.NewCert(info.CertFile, info.KeyFile, func(certPEMBlock []byte, keyPEMBlock []byte) (tls.Certificate, error) {
			var block *pem.Block
			block, _ = pem.Decode(certPEMBlock)
			cert, err := x509.ParseCertificate(block.Bytes)
			if err != nil {
				return tls.Certificate{}, err
			}
			if len(cert.Subject.CommonName) != 0 {
				hasNonEmptyCN = true
				cn = cert.Subject.CommonName
			}
			return tls.X509KeyPair(certPEMBlock, keyPEMBlock)
		})
		if err != nil {
			return nil, err
		}
		if hasNonEmptyCN {
			return nil, fmt.Errorf("cert has non empty Common Name (%s): %s", cn, info.CertFile)
		}
	}

	return cfg, nil
}
````

`ServerConfig` 先调用 `baseConfig`，随后设置 `ClientAuth`：默认为 `tls.NoClientCert`，只有当 `TrustedCAFile` 非空或 `ClientCertAuth` 为真时改为 `tls.RequireAndVerifyClientCert`。`cafiles()` 非空时通过 `tlsutil.NewCertPool` 构造 `ClientCAs`，日志记录 `Loading cert pool`；最后设置 `NextProtos = []string{"h2"}` 以启用 HTTP/2。`ClientConfig` 在 `TLSInfo` 非空时调用 `baseConfig`，否则只构造带 `ServerName` 的最小配置；接着设置 `InsecureSkipVerify`；有 CA 文件时构造 `RootCAs`；若 `selfCert` 为真则强制把 `InsecureSkipVerify` 置为 true；若 `EmptyCN` 为真，则加载客户端证书检查其 Subject.CommonName，若证书 CN 非空返回错误 `cert has non empty Common Name (%s): %s`。因此服务端 mTLS 的门槛由 `--client-cert-auth` 与 `--trusted-ca-file` 决定，而 `--insecure-skip-verify` 会关闭客户端对服务端证书的校验。

### 16. LimitListener：信号量限流与连接关闭释放

原文件 `client/pkg/transport/limit_listen.go` L26-84：
````
var ErrNotTCP = errors.New("only tcp connections have keepalive")

// LimitListener returns a Listener that accepts at most n simultaneous
// connections from the provided Listener.
func LimitListener(l net.Listener, n int) net.Listener {
	return &limitListener{l, make(chan struct{}, n)}
}

type limitListener struct {
	net.Listener
	sem chan struct{}
}

func (l *limitListener) acquire() { l.sem <- struct{}{} }
func (l *limitListener) release() { <-l.sem }

func (l *limitListener) Accept() (net.Conn, error) {
	l.acquire()
	c, err := l.Listener.Accept()
	if err != nil {
		l.release()
		return nil, err
	}
	return &limitListenerConn{Conn: c, release: l.release}, nil
}

type limitListenerConn struct {
	net.Conn
	releaseOnce sync.Once
	release     func()
}

func (l *limitListenerConn) Close() error {
	err := l.Conn.Close()
	l.releaseOnce.Do(l.release)
	return err
}

// SetKeepAlive sets keepalive
//
// Deprecated: use (*keepAliveConn) SetKeepAlive instead.
func (l *limitListenerConn) SetKeepAlive(doKeepAlive bool) error {
	tcpc, ok := l.Conn.(*net.TCPConn)
	if !ok {
		return ErrNotTCP
	}
	return tcpc.SetKeepAlive(doKeepAlive)
}

// SetKeepAlivePeriod sets keepalive period
//
// Deprecated: use (*keepAliveConn) SetKeepAlivePeriod instead.
func (l *limitListenerConn) SetKeepAlivePeriod(d time.Duration) error {
	tcpc, ok := l.Conn.(*net.TCPConn)
	if !ok {
		return ErrNotTCP
	}
	return tcpc.SetKeepAlivePeriod(d)
}
````

`ErrNotTCP` 定义为 `only tcp connections have keepalive`。`LimitListener(l, n)` 创建容量为 n 的 `sem` 信号量并包装监听器。`limitListener.Accept` 先 `acquire()` 占用一个槽位，再调用底层 `Accept`，若失败则立刻 `release()` 归还槽位；成功时把连接包装为 `limitListenerConn`。`limitListenerConn.Close` 使用 `sync.Once` 保证只释放一次槽位并关闭底层连接，避免重复关闭导致信号量计数错误。`SetKeepAlive` 与 `SetKeepAlivePeriod` 是已弃用的兼容方法，在连接为 TCP 时委托给底层 `*net.TCPConn`，否则返回 `ErrNotTCP`。`embed/etcd.go` 的客户端监听器以 `LimitListener(l, fdLimit-150)` 使用它：当并发连接占满剩余 fd 配额时，新的 `Accept` 会阻塞在信号量上，而不是立刻失败。

### 17. clientv3 Op 类型与字段：客户端请求模型的全部选项

原文件 `client/v3/op.go` L19-84：
````
type opType int

const (
	// A default Op has opType 0, which is invalid.
	tRange opType = iota + 1
	tPut
	tDeleteRange
	tTxn
)

var noPrefixEnd = []byte{0}

// Op represents an Operation that kv can execute.
type Op struct {
	t   opType
	key []byte
	end []byte

	// for range
	limit        int64
	sort         *SortOption
	serializable bool
	keysOnly     bool
	countOnly    bool
	minModRev    int64
	maxModRev    int64
	minCreateRev int64
	maxCreateRev int64

	// for range, watch
	rev int64

	// for watch, put, delete
	prevKV bool

	// for watch
	// fragmentation should be disabled by default
	// if true, split watch events when total exceeds
	// "--max-request-bytes" flag value + 512-byte
	fragment           bool
	watchBufLogEnabled bool

	// for put
	ignoreValue bool
	ignoreLease bool

	// progressNotify is for progress updates.
	progressNotify bool
	// createdNotify is for created event
	createdNotify bool
	// filters for watchers
	filterPut    bool
	filterDelete bool

	// for put
	val     []byte
	leaseID LeaseID

	// txn
	cmps    []Cmp
	thenOps []Op
	elseOps []Op

	isOptsWithFromKey bool
	isOptsWithPrefix  bool
}
````

`opType` 内部枚举为 `tRange`、`tPut`、`tDeleteRange`、`tTxn`；`noPrefixEnd = []byte{0}` 表示前缀无上界时的特殊 end。`Op` 结构体字段覆盖客户端所有请求选项：类型 `t`、`key`、`end`、`limit`、`sort`、`serializable`、`keysOnly`、`countOnly`、`minModRev`、`maxModRev`、`minCreateRev`、`maxCreateRev`、`rev`、`prevKV`、`fragment`、`watchBufLogEnabled`、`ignoreValue`、`ignoreLease`、`progressNotify`、`createdNotify`、`filterPut`、`filterDelete`、`val`、`leaseID`、Txn 的 `cmps`/`thenOps`/`elseOps`，以及 `isOptsWithFromKey`、`isOptsWithPrefix` 两个选项追踪布尔值。这些字段与 `api/etcdserverpb/rpc.proto` 的 Range/Watch/Put/Txn 字段一一对应；客户端 `OpGet`/`OpPut`/`OpDelete`/`OpTxn`/`OpWatch`（L252-358）会对互斥选项做 panic 校验，避免发出语义冲突的请求。

### 18. 前缀、范围、FromKey 与常用选项的构造

原文件 `client/v3/op.go` L402-477：
````
func GetPrefixRangeEnd(prefix string) string {
	return string(getPrefix([]byte(prefix)))
}

func getPrefix(key []byte) []byte {
	end := make([]byte, len(key))
	copy(end, key)
	for i := len(end) - 1; i >= 0; i-- {
		if end[i] < 0xff {
			end[i] = end[i] + 1
			end = end[:i+1]
			return end
		}
	}
	// next prefix does not exist (e.g., 0xffff);
	// default to WithFromKey policy
	return noPrefixEnd
}

// WithPrefix enables 'Get', 'Delete', or 'Watch' requests to operate
// on the keys with matching prefix. For example, 'Get(foo, WithPrefix())'
// can return 'foo1', 'foo2', and so on.
func WithPrefix() OpOption {
	return func(op *Op) {
		op.isOptsWithPrefix = true
		if len(op.key) == 0 {
			op.key, op.end = []byte{0}, []byte{0}
			return
		}
		op.end = getPrefix(op.key)
	}
}

// WithRange specifies the range of 'Get', 'Delete', 'Watch' requests.
// For example, 'Get' requests with 'WithRange(end)' returns
// the keys in the range [key, end).
// endKey must be lexicographically greater than start key.
func WithRange(endKey string) OpOption {
	return func(op *Op) { op.end = []byte(endKey) }
}

// WithFromKey specifies the range of 'Get', 'Delete', 'Watch' requests
// to be equal or greater than the key in the argument.
func WithFromKey() OpOption {
	return func(op *Op) {
		if len(op.key) == 0 {
			op.key = []byte{0}
		}
		op.end = []byte("\x00")
		op.isOptsWithFromKey = true
	}
}

// WithSerializable makes `Get` and `MemberList` requests serializable.
// By default, they are linearizable. Serializable requests are better
// for lower latency requirement, but users should be aware that they
// could get stale data with serializable requests.
//
// In some situations users may want to use serializable requests. For
// example, when adding a new member to a one-node cluster, it's reasonable
// and safe to use serializable request before the new added member gets
// started.
func WithSerializable() OpOption {
	return func(op *Op) { op.serializable = true }
}

// WithKeysOnly makes the 'Get' request return only the keys and the corresponding
// values will be omitted.
func WithKeysOnly() OpOption {
	return func(op *Op) { op.keysOnly = true }
}

// WithCountOnly makes the 'Get' request return only the count of keys.
func WithCountOnly() OpOption {
	return func(op *Op) { op.countOnly = true }
}
````

`GetPrefixRangeEnd(prefix)` 返回 `getPrefix([]byte(prefix))`：`getPrefix` 从末尾向前找到第一个不为 `0xff` 的字节并加一，若全部字节均为 `0xff` 则返回 `noPrefixEnd`（即 `[]byte{0}`，退化为无上界）。`WithPrefix` 对空前缀把 `key` 与 `end` 都设为 `{0}`（匹配全部 key），非空时把 `end` 设为前缀下一值。`WithRange(endKey)` 设置 `end`；`WithFromKey()` 把空 key 改为 `{0}` 并把 `end` 设为 `noPrefixEnd`（`\x00`），表示从该 key 起的所有键。随后 `WithSerializable`、`WithKeysOnly`、`WithCountOnly` 分别设置对应布尔字段。客户端在这里把“前缀/从某键开始/范围/单键”统一编码成 `[key, end)` 字节区间，与服务端 `range_perm_cache` 的区间权限模型直接衔接；前缀全部为 `0xff` 的边界行为容易与“空前缀”混淆，是编写或审计客户端时的常见陷阱。

### 19. etcdctl auth：状态查询、启用时自动补 root 角色与禁用

原文件 `etcdctl/ctlv3/command/auth_command.go` L28-127：
````
func NewAuthCommand() *cobra.Command {
	ac := &cobra.Command{
		Use:     "auth <enable or disable>",
		Short:   "Enable or disable authentication. Use `etcdctl auth --help` to see subcommands",
		Long:    "Enable or disable authentication",
		GroupID: groupAuthenticationID,
	}

	ac.AddCommand(newAuthEnableCommand())
	ac.AddCommand(newAuthDisableCommand())
	ac.AddCommand(newAuthStatusCommand())

	return ac
}

func newAuthStatusCommand() *cobra.Command {
	return &cobra.Command{
		Use:   "status",
		Short: "Returns authentication status",
		Run:   authStatusCommandFunc,
	}
}

// authStatusCommandFunc executes the "auth status" command.
func authStatusCommandFunc(cmd *cobra.Command, args []string) {
	if len(args) != 0 {
		cobrautl.ExitWithError(cobrautl.ExitBadArgs, fmt.Errorf("auth status command does not accept any arguments"))
	}

	ctx, cancel := commandCtx(cmd)
	result, err := mustClientFromCmd(cmd).Auth.AuthStatus(ctx)
	cancel()
	if err != nil {
		cobrautl.ExitWithError(cobrautl.ExitError, err)
	}

	display.AuthStatus(result)
}

func newAuthEnableCommand() *cobra.Command {
	return &cobra.Command{
		Use:   "enable",
		Short: "Enables authentication",
		Run:   authEnableCommandFunc,
	}
}

// authEnableCommandFunc executes the "auth enable" command.
func authEnableCommandFunc(cmd *cobra.Command, args []string) {
	if len(args) != 0 {
		cobrautl.ExitWithError(cobrautl.ExitBadArgs, fmt.Errorf("auth enable command does not accept any arguments"))
	}

	ctx, cancel := commandCtx(cmd)
	cli := mustClientFromCmd(cmd)
	var err error
	for err == nil {
		if _, err = cli.AuthEnable(ctx); err == nil {
			break
		}
		if errors.Is(err, rpctypes.ErrRootRoleNotExist) {
			if _, err = cli.RoleAdd(ctx, "root"); err != nil {
				break
			}
			if _, err = cli.UserGrantRole(ctx, "root", "root"); err != nil {
				break
			}
		}
	}
	cancel()
	if err != nil {
		cobrautl.ExitWithError(cobrautl.ExitError, err)
	}

	fmt.Println("Authentication Enabled")
}

func newAuthDisableCommand() *cobra.Command {
	return &cobra.Command{
		Use:   "disable",
		Short: "Disables authentication",
		Run:   authDisableCommandFunc,
	}
}

// authDisableCommandFunc executes the "auth disable" command.
func authDisableCommandFunc(cmd *cobra.Command, args []string) {
	if len(args) != 0 {
		cobrautl.ExitWithError(cobrautl.ExitBadArgs, fmt.Errorf("auth disable command does not accept any arguments"))
	}

	ctx, cancel := commandCtx(cmd)
	_, err := mustClientFromCmd(cmd).Auth.AuthDisable(ctx)
	cancel()
	if err != nil {
		cobrautl.ExitWithError(cobrautl.ExitError, err)
	}

	fmt.Println("Authentication Disabled")
}
````

`NewAuthCommand` 注册 `auth` 父命令及 `enable`、`disable`、`status` 三个子命令。`status` 不接受参数，调用 `mustClientFromCmd(cmd).Auth.AuthStatus(ctx)` 并在失败时以 `ExitError` 退出。`enable` 的循环逻辑值得注意：它在 `for err == nil` 中反复调用 `AuthEnable`，若返回 `ErrRootRoleNotExist`，自动调用 `RoleAdd(ctx, "root")` 再调用 `UserGrantRole(ctx, "root", "root")`，然后重试 AuthEnable；其他错误立刻退出循环并报错；成功后打印 `Authentication Enabled`。`disable` 调用 `AuthDisable` 成功后打印 `Authentication Disabled`。也就是说 etcdctl 会在启用鉴权时自动补齐缺失的 root 角色绑定，降低了“先建 root 用户再启用但忘绑 root 角色”的操作失败率，也让该自动修复在服务端留下 RoleAdd 与 UserGrantRole 的审计痕迹。

### 20. 集成测试：未认证请求返回 ErrUserEmpty 与 consistent_index 前进

原文件 `tests/integration/v3_auth_test.go` L36-74：
````
func TestV3AuthEmptyUserGet(t *testing.T) {
	integration.BeforeTest(t)
	clus := integration.NewCluster(t, &integration.ClusterConfig{Size: 1})
	defer clus.Terminate(t)

	ctx, cancel := context.WithTimeout(t.Context(), 30*time.Second)
	defer cancel()

	api := integration.ToGRPC(clus.Client(0))
	authSetupRoot(t, api.Auth)

	_, err := api.KV.Range(ctx, &pb.RangeRequest{Key: []byte("abc")})
	require.Truef(t, eqErrGRPC(err, rpctypes.ErrUserEmpty), "got %v, expected %v", err, rpctypes.ErrUserEmpty)
}

// TestV3AuthEmptyUserPut ensures that a put with an empty user will return an empty user error,
// and the consistent_index should be moved forward even the apply-->Put fails.
func TestV3AuthEmptyUserPut(t *testing.T) {
	integration.BeforeTest(t)
	clus := integration.NewCluster(t, &integration.ClusterConfig{
		Size:          1,
		SnapshotCount: 3,
	})
	defer clus.Terminate(t)

	ctx, cancel := context.WithTimeout(t.Context(), 30*time.Second)
	defer cancel()

	api := integration.ToGRPC(clus.Client(0))
	authSetupRoot(t, api.Auth)

	// The SnapshotCount is 3, so there must be at least 3 new snapshot files being created.
	// The VERIFY logic will check whether the consistent_index >= last snapshot index on
	// cluster terminating.
	for i := 0; i < 10; i++ {
		_, err := api.KV.Put(ctx, &pb.PutRequest{Key: []byte("foo"), Value: []byte("bar")})
		require.Truef(t, eqErrGRPC(err, rpctypes.ErrUserEmpty), "got %v, expected %v", err, rpctypes.ErrUserEmpty)
	}
}
````

`TestV3AuthEmptyUserGet` 启动单节点集群并 `authSetupRoot`（创建 root 用户、授予 root 角色并启用鉴权），随后不带任何凭据调用 `Range("abc")`，断言错误匹配 `rpctypes.ErrUserEmpty`。`TestV3AuthEmptyUserPut` 把 `SnapshotCount` 设为 3，同样启用 root 后循环 10 次不带凭据调用 `Put("foo","bar")`，每次都断言 `ErrUserEmpty`；注释说明测试目的是验证空用户 Put 返回错误，同时即使 apply 阶段 Put 失败，`consistent_index` 仍应向前推进，以便集群终止时 VERIFY 逻辑检查 `consistent_index >= last snapshot index`。这个用例说明鉴权失败发生在 apply 链的上层，但 Raft 日志索引与后端一致性索引仍会推进，审计与故障排查时应把“请求被拒”与“日志已应用”分开看待。

### 21. 集成测试：启用鉴权后未认证的普通 RPC 被拒

原文件 `tests/integration/v3_auth_test.go` L409-425：
````
func TestV3AuthNonAuthorizedRPCs(t *testing.T) {
	integration.BeforeTest(t)
	clus := integration.NewCluster(t, &integration.ClusterConfig{Size: 1})
	defer clus.Terminate(t)

	nonAuthedKV := clus.Client(0).KV

	key := "foo"
	val := "bar"
	_, err := nonAuthedKV.Put(t.Context(), key, val)
	require.NoErrorf(t, err, "couldn't put key (%v)", err)

	authSetupRoot(t, integration.ToGRPC(clus.Client(0)).Auth)

	respput, err := nonAuthedKV.Put(t.Context(), key, val)
	require.Truef(t, eqErrGRPC(err, rpctypes.ErrGRPCUserEmpty), "could put key (%v), it should cause an error of permission denied", respput)
}
````

`TestV3AuthNonAuthorizedRPCs` 在单节点集群中先用未认证客户端成功 `Put("foo","bar")`（此时鉴权尚未开启），然后调用 `authSetupRoot` 启用鉴权，再用同一个未认证客户端（`clus.Client(0).KV`，没有更新 token）执行 `Put`，断言错误匹配 `rpctypes.ErrGRPCUserEmpty`。该测试说明鉴权开关一旦打开，之前建立的无令牌客户端立刻失效，普通 KV RPC 在拦截器/鉴权层返回“空用户”错误而不是静默成功；同时它演示了未启用鉴权时所有请求放行的默认状态，提示检测上应把 `enabled authentication` 日志视为权限边界切换点。

### 22. 集成测试：嵌套事务越权被拒且数据未被删除

原文件 `tests/integration/v3_auth_test.go` L427-486：
````
func TestV3AuthNestedTxnPermissionDenied(t *testing.T) {
	integration.BeforeTest(t)
	clus := integration.NewCluster(t, &integration.ClusterConfig{Size: 1})
	defer clus.Terminate(t)

	users := []user{
		{
			name:     "user1",
			password: "user1-123",
			role:     "role1",
			key:      "foo",
			end:      "zoo",
		},
	}
	anonCli := integration.ToGRPC(clus.Client(0))
	authSetupUsers(t, anonCli.Auth, users)
	authSetupRoot(t, anonCli.Auth)

	rootc, err := integration.NewClient(t, clientv3.Config{
		Endpoints: clus.Client(0).Endpoints(),
		Username:  "root",
		Password:  "123",
	})
	require.NoError(t, err)
	defer rootc.Close()

	userc, err := integration.NewClient(t, clientv3.Config{
		Endpoints: clus.Client(0).Endpoints(),
		Username:  "user1",
		Password:  "user1-123",
	})
	require.NoError(t, err)
	defer userc.Close()

	_, err = rootc.Put(t.Context(), "boo", "bar")
	require.NoError(t, err)

	_, err = userc.Txn(t.Context()).
		Then(clientv3.OpTxn(
			nil,
			[]clientv3.Op{
				clientv3.OpTxn(
					nil,
					[]clientv3.Op{
						clientv3.OpDelete("boo"),
					},
					nil,
				),
			},
			nil,
		)).Commit()

	require.Error(t, err)
	require.Truef(t, eqErrGRPC(err, rpctypes.ErrGRPCPermissionDenied), "got %v, expected %v", err, rpctypes.ErrGRPCPermissionDenied)

	resp, err := rootc.Get(t.Context(), "boo")
	require.NoError(t, err)
	require.Len(t, resp.Kvs, 1)
	require.Equal(t, resp.Kvs[0].Value, []byte("bar"))
}
````

`TestV3AuthNestedTxnPermissionDenied` 创建用户 `user1`（角色 `role1`，权限 key `foo` 到 end `zoo`）与 root 用户并启用鉴权。随后 root 客户端写入 `boo=bar`；`user1` 客户端提交一个 `Then(Txn(nil, [Txn(nil, [Delete("boo")])]))` 的嵌套事务，断言返回 `rpctypes.ErrGRPCPermissionDenied`；最后 root 客户端读取 `boo`，断言值仍为 `bar`（未被删除）。该用例覆盖了嵌套 Txn 路径上的权限检查：`checkTxnReqsPermission` 递归到最内层 `DeleteRange("boo")`，发现不在 `user1` 的 `[foo, zoo)` 写权限内而整笔事务拒绝。它证明了 Txn 的权限检查在 apply 前完成，嵌套层次不会绕过检查。

### 23. 集成测试：非授权 key 的 watch 报错不影响后续合法操作与 watchID 0

原文件 `tests/integration/v3_auth_test.go` L622-670：
````
func TestV3AuthWatchErrorAndWatchId0(t *testing.T) {
	integration.BeforeTest(t)
	clus := integration.NewCluster(t, &integration.ClusterConfig{Size: 1})
	defer clus.Terminate(t)

	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()

	users := []user{
		{
			name:     "user1",
			password: "user1-123",
			role:     "role1",
			key:      "k1",
			end:      "k2",
		},
	}
	authSetupUsers(t, integration.ToGRPC(clus.Client(0)).Auth, users)

	authSetupRoot(t, integration.ToGRPC(clus.Client(0)).Auth)

	c, cerr := integration.NewClient(t, clientv3.Config{Endpoints: clus.Client(0).Endpoints(), Username: "user1", Password: "user1-123"})
	require.NoError(t, cerr)
	defer c.Close()

	watchStartCh, watchEndCh := make(chan any), make(chan any)

	go func() {
		wChan := c.Watch(ctx, "k1", clientv3.WithRev(1))
		watchStartCh <- struct{}{}
		watchResponse := <-wChan
		t.Logf("watch response from k1: %v", watchResponse)
		assert.NotEmpty(t, watchResponse.Events)
		watchEndCh <- struct{}{}
	}()

	// Chan for making sure that the above goroutine invokes Watch()
	// So the above Watch() can get watch ID = 0
	<-watchStartCh

	wChan := c.Watch(ctx, "non-allowed-key", clientv3.WithRev(1))
	watchResponse := <-wChan
	require.Error(t, watchResponse.Err()) // permission denied

	_, err := c.Put(ctx, "k1", "val")
	require.NoErrorf(t, err, "Unexpected error from Put: %v", err)

	<-watchEndCh
}
````

`TestV3AuthWatchErrorAndWatchId0` 创建 `user1`（权限 `k1` 到 `k2`）与 root 并启用鉴权，使用 `user1` 建立客户端。测试先在一个 goroutine 中以 `WithRev(1)` watch `k1`，并用 `watchStartCh` 确保其先取得 watch ID 0；主 goroutine 随后 watch 非授权的 `non-allowed-key`，断言 `watchResponse.Err()` 非空（权限拒绝）；之后 `user1` 对合法的 `k1` 执行 `Put("k1","val")` 断言成功，并等待先前 `k1` watcher 收到事件。该用例验证两点：未授权 watch 通过 `WatchResponse` 的取消原因返回权限错误（对应 `recvLoop` 中 `CancelReason` 映射与 `InvalidWatchID`），且单个 watcher 被拒不会关闭整个 Watch 流；同时覆盖 watch ID 0 与“权限错误后合法 key 仍可写入与接收事件”的边界，是理解 Watch 权限隔离与客户端错误处理的关键测试文本。
