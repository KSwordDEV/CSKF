# 注释 04：Agent 数据面、Workload API/SDS、本机证明、缓存与同步

固定上游：`spiffe/spire` 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，许可 Apache-2.0。本文为**静态阅读**：未安装、编译或运行上游代码、插件、数据库、CLI 或测试；全部同步、缓存、证明、下发与本机检查行为**未执行、未实测**。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](README.md)、[上游原文说明](../上游原文/README.md)。

本篇共 26 处节选，覆盖 Agent 启动引导、Workload API/SDS v3 端点与中间件、PeerTracker 及 Linux 存活检查、Unix 工作负载证明、同步与缓存、Agent 客户端条目流、xDS bootstrap 校验和本地存储。对应主文第 3、9、10 章。

---

## 1. Agent 启动证明循环：缓存 bundle、证明、重引导降级与退避

原文件 `pkg/agent/agent.go` L226-280：

```go
	for {
		insecureBootstrap := false
		bootstrapTrustBundle, err := sto.LoadBundle()
		if errors.Is(err, storage.ErrNotCached) {
			bootstrapTrustBundle, insecureBootstrap, err = a.c.TrustBundleSources.GetBundle()
		}
		if err == nil {
			as, err = a.attest(ctx, sto, cat, metrics, nodeAttestor, bootstrapTrustBundle, insecureBootstrap)
			if err == nil {
				err = a.c.TrustBundleSources.SetSuccess()
				if err != nil {
					return err
				}
				if a.c.RebootstrapMode != RebootstrapNever {
					_, reattestable, err := sto.LoadSVID()
					if err == nil && !reattestable {
						if a.c.RebootstrapMode == RebootstrapAlways {
							return errors.New("you have requested rebootstrap support but the NodeAttestor plugin or the spire server configuration is not allowing it")
						} else {
							a.c.Log.Warn("you have requested rebootstrap support but the NodeAttestor plugin or the spire server configuration is not allowing it. Disabling")
							a.c.RebootstrapMode = RebootstrapNever
						}
					}
				}
				break
			}

			if x509util.IsUnknownAuthorityError(err) {
				if uaErr := a.handleUnknownAuthority(sto); uaErr != nil {
					return uaErr
				}
			}

			if status.Code(err) == codes.PermissionDenied {
				return err
			}
		}

		nextDuration := attBackoff.NextBackOff()
		if nextDuration == backoff.Stop {
			return err
		}

		a.c.Log.WithFields(logrus.Fields{
			telemetry.Error:         err,
			telemetry.RetryInterval: nextDuration,
		}).Warn("Failed to retrieve attestation result")

		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-attBackoffClock.After(nextDuration):
			continue
		}
	}
```

1. 循环每轮先从本地存储 `sto.LoadBundle()` 取 bundle；返回 `storage.ErrNotCached` 时改用 `TrustBundleSources.GetBundle()`，并得到 `insecureBootstrap` 标记。
2. 若取得 bundle（或外部来源返回无错误）则调用 `a.attest`；成功后调用 `TrustBundleSources.SetSuccess()`，并在 `RebootstrapMode != never` 时读取已存 SVID 的 `reattestable` 标记：若服务端/插件不支持重证明，`always` 模式直接返回错误，`auto` 模式警告并降级为 `never`。
3. 若证明失败且错误是未知证书权威（`IsUnknownAuthorityError`），调用 `handleUnknownAuthority`（本文件后续函数）；若 gRPC 状态是 `PermissionDenied`（例如 Agent 被封禁），立即返回错误，不重试。
4. 其它失败进入 `attBackoff.NextBackOff()`：达到 `backoff.Stop` 返回最后错误，否则记录 `Failed to retrieve attestation result` 警告并在 `attBackoffClock.After(nextDuration)` 或上下文取消间等待后重试。
5. 静态观察：错误日志只包含错误与重试间隔，不含证明数据/Join Token 内容；检测需结合 Server 端 `agent_identity` 告警与 Agent 侧重复证明日志。

## 2. Agent API 端点：gRPC 服务注册、PeerTracker 凭据与 reflection

原文件 `pkg/agent/endpoints/endpoints.go` L120-173：

```go
func (e *Endpoints) ListenAndServe(ctx context.Context) error {
	unaryInterceptor, streamInterceptor := middleware.Interceptors(
		Middleware(e.log, e.metrics),
	)

	server := grpc.NewServer(
		grpc.Creds(peertracker.NewCredentials()),
		grpc.UnaryInterceptor(unaryInterceptor),
		grpc.StreamInterceptor(streamInterceptor),
		grpc.ReadBufferSize(readBufferSize),
	)

	if e.workloadAPIServer != nil {
		workload_pb.RegisterSpiffeWorkloadAPIServer(server, e.workloadAPIServer)
	}
	if e.sdsv3Server != nil {
		secret_v3.RegisterSecretDiscoveryServiceServer(server, e.sdsv3Server)
	}
	grpc_health_v1.RegisterHealthServer(server, e.healthServer)

	reflection.Register(server)

	l, err := e.createListener()
	if err != nil {
		return err
	}
	defer l.Close()

	// Update the listening address with the actual address.
	// If a TCP address was specified with port 0, this will
	// update the address with the actual port that is used
	// to listen.
	e.addr = l.Addr()
	e.log.WithFields(logrus.Fields{
		telemetry.Network: e.addr.Network(),
		telemetry.Address: e.addr,
		apiNamesField:     e.apiNames,
	}).Info("Starting agent APIs")
	e.triggerListeningHook()
	errChan := make(chan error)
	go func() { errChan <- server.Serve(l) }()

	select {
	case err = <-errChan:
	case <-ctx.Done():
		e.log.WithField(apiNamesField, e.apiNames).Info("Stopping agent APIs")
		server.Stop()
		err = <-errChan
		if errors.Is(err, grpc.ErrServerStopped) {
			err = nil
		}
	}
	return err
}
```

1. `ListenAndServe` 创建 gRPC server，使用 `peertracker.NewCredentials()` 作为传输凭据、组合 `Middleware` 的 unary/stream 拦截器，并设置 `readBufferSize`。
2. 按配置注册 Workload API（`SpiffeWorkloadAPIServer`）、SDS v3（`SecretDiscoveryServiceServer`）、gRPC Health，并且**总是**调用 `reflection.Register(server)` 注册 gRPC reflection。
3. 创建/监听端点后记录 `Starting agent APIs`（字段含 network、address、apiNames），触发 listening hook，再在 goroutine 中 `server.Serve(l)`；等待错误或上下文取消。
4. 取消时记录 `Stopping agent APIs` 并调用 `server.Stop()`，把 `grpc.ErrServerStopped` 归一化为 nil。
5. 静态观察：reflection 与 health 对任何能通过 PeerTracker 连接本机 socket 的进程可枚举服务；Workload API 的 security header 约束由中间件施加，而非 gRPC server 选项。

## 3. Agent 中间件：watcher PID 注入、Workload API 安全 header 与指标丢弃

原文件 `pkg/agent/endpoints/middleware.go` L22-57：

```go
func Middleware(log logrus.FieldLogger, metrics telemetry.Metrics) middleware.Middleware {
	return middleware.Chain(
		middleware.WithLogger(log),
		middleware.WithMetrics(metrics),
		withPerServiceConnectionMetrics(metrics),
		middleware.Preprocess(addWatcherPID),
		middleware.Preprocess(verifySecurityHeader),
		middleware.Postprocess(discardAgentCallMetrics),
	)
}

func addWatcherPID(ctx context.Context, _ string, _ any) (context.Context, error) {
	watcher, ok := peertracker.WatcherFromContext(ctx)
	if ok {
		pid := int(watcher.PID())
		ctx = rpccontext.WithLogger(ctx, rpccontext.Logger(ctx).WithField(telemetry.PID, pid))
		ctx = rpccontext.WithCallerPID(ctx, pid)
	}
	return ctx, nil
}

func verifySecurityHeader(ctx context.Context, fullMethod string, _ any) (context.Context, error) {
	if isWorkloadAPIMethod(fullMethod) && !hasSecurityHeader(ctx) {
		return nil, status.Error(codes.InvalidArgument, "security header missing from request")
	}
	return ctx, nil
}

func isWorkloadAPIMethod(fullMethod string) bool {
	return strings.HasPrefix(fullMethod, workloadAPIMethodPrefix)
}

func hasSecurityHeader(ctx context.Context) bool {
	md, ok := metadata.FromIncomingContext(ctx)
	return ok && len(md["workload.spiffe.io"]) == 1 && md["workload.spiffe.io"][0] == "true"
}
```

1. `Middleware` 按顺序链：日志、指标、每服务连接指标、前置 `addWatcherPID`、前置 `verifySecurityHeader`、后置 `discardAgentCallMetrics`。
2. `addWatcherPID` 从上下文取 `peertracker.Watcher`，把 `watcher.PID()` 写入日志字段 `PID` 与 `rpccontext.WithCallerPID`，供后续遥测/日志使用；取不到 watcher 时什么都不做。
3. `verifySecurityHeader` 仅对 `isWorkloadAPIMethod`（根据 `workloadAPIMethodPrefix` 判断）要求 metadata 中 `workload.spiffe.io` 恰好有一个值且为 `"true"`，否则返回 `InvalidArgument("security header missing from request")`。SDS/Health 等非 Workload API 前缀不受这条检查约束。
4. `hasSecurityHeader` 使用 `metadata.FromIncomingContext` 直接取键；静态上它只检查该 metadata，不校验来源进程是否由 PeerTracker 跟踪（由传输层负责）。

## 4. PeerTracker 接口与包级契约

原文件 `pkg/common/peertracker/peertracker.go` L1-39：

```go
// Package peertracker handles attestation security for the SPIFFE Workload
// API. It does so in part by implementing the `net.Listener` interface and
// the gRPC credential interface, the functions of which are dependent on the
// underlying platform. Currently, UNIX domain sockets are supported on Linux,
// Darwin and the BSDs. Named pipes is supported on Windows.
//
// To accomplish the attestation security required by SPIFFE and SPIRE, this
// package provides process tracking - namely, exit detection. By using the
// included listener, `net.Conn`s can be cast back into the *peertracker.Conn
// type which allows access to caller information and liveness checks. By
// further utilizing the included gRPC credentials, this information can be
// extracted directly from the context by dependent handlers.
//
// Consumers that wish to use the included PID information for additional
// process interrogation should call IsAlive() following its use to ensure
// that the original caller is still alive and that the PID has not been
// reused.
package peertracker

import (
	"github.com/sirupsen/logrus"
)

type PeerTracker interface {
	Close()
	NewWatcher(CallerInfo) (Watcher, error)
}

type Watcher interface {
	Close()
	IsAlive() error
	PID() int32
}

// NewTracker creates a new platform-specific peer tracker. Close() must
// be called when done to release associated resources.
func NewTracker(log logrus.FieldLogger) (PeerTracker, error) {
	return newTracker(log)
}
```

1. 包注释说明 PeerTracker 的目标：为 SPIFFE Workload API 提供证明安全，通过 `net.Listener` 与 gRPC credentials 接口，在 Linux/Darwin/BSD 支持 Unix domain socket、Windows 支持 named pipe；核心能力是进程跟踪与退出检测。
2. 使用包含的 listener 后，`net.Conn` 可转为 `*peertracker.Conn` 访问调用方信息并做存活检查；经包含的 gRPC credentials，handler 可直接从 context 取这些信息。
3. 注释提醒：若消费者要额外询问 PID 信息，在使用后应调用 `IsAlive()`，确保原始调用方仍存活且 PID 未被复用。
4. 接口定义很精简：`PeerTracker` 有 `Close()` 与 `NewWatcher(CallerInfo) (Watcher, error)`；`Watcher` 有 `Close()`、`IsAlive() error`、`PID() int32`；`NewTracker` 交给平台实现 `newTracker`。

## 5. PeerTracker Listener：按传输类型取调用方、失败即关闭、包装存活检查

原文件 `pkg/common/peertracker/listener.go` L30-73：

```go
func (l *Listener) Accept() (net.Conn, error) {
	for {
		var caller CallerInfo
		var err error

		conn, err := l.l.Accept()
		if err != nil {
			return conn, err
		}

		// Support future Listener types
		switch conn.RemoteAddr().Network() {
		case "unix":
			caller, err = CallerFromUDSConn(conn)
		case "pipe":
			caller, err = CallerFromNamedPipeConn(conn)
		default:
			err = ErrUnsupportedTransport
		}

		if err != nil {
			l.log.WithError(err).Warn("Connection failed during accept")
			conn.Close()
			continue
		}

		watcher, err := l.Tracker.NewWatcher(caller)
		if err != nil {
			l.log.WithError(err).Warn("Connection failed during accept")
			conn.Close()
			continue
		}

		wrappedConn := &Conn{
			Conn: conn,
			Info: AuthInfo{
				Caller:  caller,
				Watcher: closeOnIsAliveErr{Watcher: watcher, conn: conn},
			},
		}

		return wrappedConn, nil
	}
}
```

1. `Accept` 循环接收底层连接，根据 `conn.RemoteAddr().Network()` 分派：`unix` 调 `CallerFromUDSConn`，`pipe` 调 `CallerFromNamedPipeConn`，其它传输返回 `ErrUnsupportedTransport`。
2. 取调用方信息失败时记录 Warn `Connection failed during accept` 并关闭连接，然后继续 accept 下一个连接，不把错误返回给调用方（避免单个坏连接影响服务）。
3. 成功取得 `CallerInfo` 后通过 `Tracker.NewWatcher(caller)` 创建 watcher；创建失败同样 Warn 并关闭连接继续。
4. 成功后返回 `*Conn`，其 `Info.AuthInfo` 含 `Caller` 与包装为 `closeOnIsAliveErr` 的 `Watcher`；该包装在 `IsAlive()` 出错时关闭连接（`listener.go` 后文 L84-94），把进程死亡转换为连接可感知的关闭。

## 6. Linux watcher：用目录 fd 的 ReadDirent 检测进程退出（不含遗留标记行）

原文件 `pkg/common/peertracker/tracker_linux.go` L100-129：

```go
func (l *linuxWatcher) IsAlive() error {
	l.mtx.Lock()
	defer l.mtx.Unlock()

	if l.procfd < 0 {
		l.log.Warn("Caller is no longer being watched")
		return errors.New("caller is no longer being watched")
	}

	// First we will check if we can read from the original directory handle.
	// If the process has exited since we opened it, the read should fail (i.e.
	// the ReadDirent syscall will return -1)
	var buf [8196]byte
	n, err := unix.ReadDirent(l.procfd, buf[:])
	if err != nil {
		l.log.WithError(err).Warn("Caller exit suspected due to failed readdirent")
		return errors.New("caller exit suspected due to failed readdirent")
	}
	if n < 0 {
		l.log.WithField(telemetry.StatusCode, n).Warn("Caller exit suspected due to failed readdirent")
		return fmt.Errorf("caller exit suspected due to failed readdirent: n=%d", n)
	}

	// A successful fd read should indicate that the original process is still alive, however
	// it is not clear if the original inode can be freed by Linux while it is still referenced.
	// This _shouldn't_ happen, but if it does, then there might be room for a reused PID to
	// collide with the original inode making the read successful. As an extra measure, ensure
	// that the current `starttime` matches the one we saw originally.
	//
	// This is probably overkill.
```

1. `IsAlive` 先加锁（互斥），若 `procfd < 0` 说明该 watcher 已失效，记 Warn 并返回 “caller is no longer being watched”。
2. 第一重检查：对最初打开的 `/proc/<pid>` 目录 fd 调 `unix.ReadDirent`；若 syscall 报错或返回长度 `n < 0`，判定进程疑似退出，记录 Warn 并返回错误。注释说明进程退出后对该已打开目录句柄的读取应失败。
3. 注释也指出了一个理论风险：Linux 可能释放原 inode 但 fd 读取仍成功，若 PID 复用形成同 inode 碰撞则可能误判存活；因此还需要后续 starttime 比较。
4. 本段结束于 L129 的注释，L130 为上游遗留标记注释行（按专题约束跳过该行），后续 `starttime` 比较从 L131 开始，见下一节选。

## 7. Linux watcher：starttime 与 UID/GID 校验

原文件 `pkg/common/peertracker/tracker_linux.go` L131-169：

```go
	currentStarttime, err := getStarttime(l.pid)
	if err != nil {
		l.log.WithError(err).Warn("Caller exit suspected due to failure to get starttime")
		return fmt.Errorf("caller exit suspected due to failure to get starttime: %w", err)
	}
	if currentStarttime != l.starttime {
		l.log.WithFields(logrus.Fields{
			telemetry.ExpectStartTime:   l.starttime,
			telemetry.ReceivedStartTime: currentStarttime,
		}).Warn("New process detected: process starttime does not match original caller")
		return fmt.Errorf("new process detected: process starttime %v does not match original caller %v", currentStarttime, l.starttime)
	}

	// Finally, read the UID and GID off the proc directory to determine the owner. If
	// we got beaten by a PID race when opening the proc handle originally, we can at
	// least get to know that the race winner is running as the same user and group as
	// the original caller by comparing it to the received CallerInfo.
	var stat unix.Stat_t
	if err := unix.Stat(l.procPath, &stat); err != nil {
		l.log.WithError(err).Warn("Caller exit suspected due to failed proc stat")
		return errors.New("caller exit suspected due to failed proc stat")
	}
	if stat.Uid != l.uid {
		l.log.WithFields(logrus.Fields{
			telemetry.ExpectUID:   l.uid,
			telemetry.ReceivedUID: stat.Uid,
		}).Warn("New process detected: process uid does not match original caller")
		return fmt.Errorf("new process detected: process uid %v does not match original caller %v", stat.Uid, l.uid)
	}
	if stat.Gid != l.gid {
		l.log.WithFields(logrus.Fields{
			telemetry.ExpectGID:   l.gid,
			telemetry.ReceivedGID: stat.Gid,
		}).Warn("New process detected: process gid does not match original caller")
		return fmt.Errorf("new process detected: process gid %v does not match original caller %v", stat.Gid, l.gid)
	}

	return nil
}
```

1. 第二重检查：调用 `getStarttime(l.pid)` 读取当前进程 starttime；失败则记录 `Caller exit suspected due to failure to get starttime` 并返回错误；与记录值不同则记录 `New process detected: process starttime does not match original caller` 并返回错误。
2. 第三重检查：`unix.Stat(l.procPath, &stat)` 读取 `/proc/<pid>` 目录属性；失败返回 `caller exit suspected due to failed proc stat`。
3. 比较 `stat.Uid` 与 `l.uid`、`stat.Gid` 与 `l.gid`；任一不同则分别记录 “process uid/gid does not match original caller” 并返回错误。注释说明即使最初打开 proc 句柄时被 PID 竞态“抢先”，至少可确认竞态胜者与原调用方同用户同组。
4. 三重检查（目录 fd 可读、starttime 相同、UID/GID 相同）合起来是抗 PID 复用设计；具体取初始 starttime/uid/gid 的实现在本文件更早处，未在本节选内。

## 8. UDS 调用方凭据获取：在原始 fd 上执行 Control

原文件 `pkg/common/peertracker/uds.go` L7-32：

```go
func CallerFromUDSConn(conn net.Conn) (CallerInfo, error) {
	var info CallerInfo

	unixConn, ok := conn.(*net.UnixConn)
	if !ok {
		return info, ErrInvalidConnection
	}

	rawconn, err := unixConn.SyscallConn()
	if err != nil {
		return info, err
	}

	ctrlErr := rawconn.Control(func(fd uintptr) {
		info, err = getCallerInfoFromFileDescriptor(fd)
	})
	if ctrlErr != nil {
		return info, ctrlErr
	}
	if err != nil {
		return info, err
	}

	info.Addr = conn.RemoteAddr()
	return info, nil
}
```

1. `CallerFromUDSConn` 要求连接是 `*net.UnixConn`，否则返回 `ErrInvalidConnection`；随后取 `SyscallConn()` 并在 `rawconn.Control` 回调中调用平台实现的 `getCallerInfoFromFileDescriptor(fd)` 读取对端凭据。
2. 任何 `SyscallConn`、`Control` 或 `getCallerInfoFromFileDescriptor` 的错误都会向上返回；最后把 `conn.RemoteAddr()` 写入 `info.Addr` 并返回。
3. 对端凭据（PID/UID/GID 等）完全由内核/平台接口在已建立连接上读取；本函数不解析任何用户提供的数据，这使 Workload API 证明不依赖工作负载自称 PID。
4. 不同平台（Linux/Darwin/Windows）的 `getCallerInfoFromFileDescriptor` 与 named pipe 实现不在归档文件集合中（`uds.go` 本文件不包含平台实现），本专题只能确认这层接口调用边界。

## 9. Workload API：限流豁免 Agent 自身与 FetchJWTSVID 流程

原文件 `pkg/agent/endpoints/workload/handler.go` L86-152：

```go
func (h *Handler) rateLimit(ctx context.Context, fullMethod string, selectors []*common.Selector) error {
	if h.c.RateLimiter == nil {
		return nil
	}
	// Exempt the agent's own calls from rate limiting so that an
	// operator-configured limit can't deny the agent itself (e.g. the health
	// check, which exercises the Workload API) and mark it unhealthy.
	if isAgent(ctx) {
		return nil
	}
	return h.c.RateLimiter.RateLimit(fullMethod, selectors)
}

// FetchJWTSVID processes request for a JWT-SVID. In case of multiple fetched SVIDs with same hint, the SVID that has the oldest
// associated entry will be returned.
func (h *Handler) FetchJWTSVID(ctx context.Context, req *workload.JWTSVIDRequest) (resp *workload.JWTSVIDResponse, err error) {
	start := time.Now()
	log := rpccontext.Logger(ctx)
	if len(req.Audience) == 0 {
		log.Error("Missing required audience parameter")
		return nil, status.Error(codes.InvalidArgument, "audience must be specified")
	}

	if req.SpiffeId != "" {
		if _, err := spiffeid.FromString(req.SpiffeId); err != nil {
			log.WithField(telemetry.SPIFFEID, req.SpiffeId).WithError(err).Error("Invalid requested SPIFFE ID")
			return nil, status.Errorf(codes.InvalidArgument, "invalid requested SPIFFE ID: %v", err)
		}
	}

	selectors, err := h.c.Attestor.Attest(ctx)
	if err != nil {
		loggerWithContextInfo(ctx, log, start, err).Error("Workload attestation failed")
		return nil, workloadAttestationFailedError(ctx)
	}

	if err := h.rateLimit(ctx, MethodFetchJWTSVID, selectors); err != nil {
		return nil, err
	}

	log = log.WithField(telemetry.Registered, true)

	entries := h.c.Manager.MatchingRegistrationEntries(selectors)
	entries = hintsfilter.FilterRegistrations(entries, log)

	resp = new(workload.JWTSVIDResponse)

	for _, entry := range entries {
		if req.SpiffeId != "" && entry.SpiffeId != req.SpiffeId {
			continue
		}
		loopLog := log.WithField(telemetry.SPIFFEID, entry.SpiffeId)
		svid, err := h.fetchJWTSVID(ctx, loopLog, entry, req.Audience, start)
		if err != nil {
			return nil, err
		}

		resp.Svids = append(resp.Svids, svid)
	}

	if len(resp.Svids) == 0 {
		h.logNoIdentityIssued(ctx, log, selectors, start)
		return nil, status.Error(codes.PermissionDenied, "no identity issued")
	}

	return resp, nil
}
```

1. `rateLimit` 在未配置 `RateLimiter` 时直接放行；若 `isAgent(ctx)`（调用方是 Agent 自身 PID，用于 health 等），也直接放行，避免运营配置的限流把 Agent 自己判为不健康；否则调用 `RateLimiter.RateLimit(fullMethod, selectors)`。
2. `FetchJWTSVID` 要求 `audience` 非空，否则 `InvalidArgument`；若请求带 `SpiffeId`，先校验其可解析为 SPIFFE ID，非法则拒绝；随后对调用方做工作负载证明，失败映射为工作负载证明失败错误。
3. 限流后，用 `MatchingRegistrationEntries(selectors)` 匹配条目，再用 `hintsfilter.FilterRegistrations` 处理同 hint 多条目；遍历条目时若请求指定了 SPIFFE ID 则跳过不匹配的条目，调用 `fetchJWTSVID` 逐条获取并写入响应。
4. 若最终没有任何 SVID，调用 `logNoIdentityIssued` 并返回 `PermissionDenied("no identity issued")`；否则返回响应。注意验证请求中的 `SpiffeId` 只看格式，真正是否允许由条目匹配与随后过滤决定。
5. 本节选未包含 `isAgent`/`fetchJWTSVID` 与 hint 过滤器的内部实现；能确认的是限流发生在证明之后，限流键包含完整方法和已证明的选择器集合。

## 10. Workload API：FetchX509SVID 持续流、证明与订阅缓存

原文件 `pkg/agent/endpoints/workload/handler.go` L258-291：

```go
func (h *Handler) FetchX509SVID(_ *workload.X509SVIDRequest, stream workload.SpiffeWorkloadAPI_FetchX509SVIDServer) error {
	ctx := stream.Context()
	start := time.Now()
	log := rpccontext.Logger(ctx)

	selectors, err := h.c.Attestor.Attest(ctx)
	if err != nil {
		loggerWithContextInfo(ctx, log, start, err).Error("Workload attestation failed")
		return workloadAttestationFailedError(ctx)
	}

	if err := h.rateLimit(ctx, MethodFetchX509SVID, selectors); err != nil {
		return err
	}

	subscriber, err := h.c.Manager.SubscribeToX509CacheChanges(ctx, selectors)
	if err != nil {
		loggerWithContextInfo(ctx, log, start, err).Error("Subscribe to cache changes failed")
		return err
	}
	defer subscriber.Finish()

	for {
		select {
		case update := <-subscriber.Updates():
			update.Identities = hintsfilter.FilterIdentities(update.Identities, log)
			if err := h.sendX509SVIDResponse(update, stream, selectors, log, start); err != nil {
				return err
			}
		case <-ctx.Done():
			return nil
		}
	}
}
```

1. `FetchX509SVID` 首先对调用方做工作负载证明（失败记 `Workload attestation failed` 并返回特定错误），然后按 `MethodFetchX509SVID` 与选择器限流。
2. 通过 `Manager.SubscribeToX509CacheChanges(ctx, selectors)` 订阅该选择器集合对应的 X.509 工作负载更新，`defer subscriber.Finish()` 确保流结束释放订阅。
3. 主循环持续读取 `subscriber.Updates()`：每次更新对 `update.Identities` 调用 `hintsfilter.FilterIdentities`，再 `sendX509SVIDResponse` 发送（发送内部会对比去重、写日志等，见本文件后文）；上下文取消则返回 nil。
4. 静态特点：这是一个服务端持续推送流，工作负载一次建流后会收到后续证书轮换/条目变化的新 SVID；限流在流开始时执行一次，而不是每个更新帧重复执行。

## 11. X.509-SVID 响应组装：证书链、PKCS#8 私钥、bundle 与 hint

原文件 `pkg/agent/endpoints/workload/handler.go` L551-582：

```go
func composeX509SVIDResponse(update *cache.X509WorkloadUpdate) (*workload.X509SVIDResponse, error) {
	resp := new(workload.X509SVIDResponse)
	resp.Svids = []*workload.X509SVID{}
	resp.FederatedBundles = make(map[string][]byte)

	bundle := marshalBundle(update.Bundle.X509Authorities())

	for td, federatedBundle := range update.FederatedBundles {
		resp.FederatedBundles[td.IDString()] = marshalBundle(federatedBundle.X509Authorities())
	}

	for _, identity := range update.Identities {
		id := identity.Entry.SpiffeId

		keyData, err := x509.MarshalPKCS8PrivateKey(identity.PrivateKey)
		if err != nil {
			return nil, fmt.Errorf("marshal key for %v: %w", id, err)
		}

		svid := &workload.X509SVID{
			SpiffeId:    id,
			X509Svid:    x509util.DERFromCertificates(identity.SVID),
			X509SvidKey: keyData,
			Bundle:      bundle,
			Hint:        identity.Entry.Hint,
		}

		resp.Svids = append(resp.Svids, svid)
	}

	return resp, nil
}
```

1. `composeX509SVIDResponse` 创建空响应并初始化 `FederatedBundles` map；`marshalBundle(update.Bundle.X509Authorities())` 把当前信任域根证书序列化为 bundle 字节（`marshalBundle` 为同文件辅助函数）。
2. 遍历 `update.FederatedBundles`，按信任域 ID 字符串填入对应根 bundle 字节，因此只有条目声明且缓存中有内容的联邦 bundle 才会被下发。
3. 对每个 identity，用 `x509.MarshalPKCS8PrivateKey(identity.PrivateKey)` 将私钥编码为 PKCS#8（失败时返回带 SPIFFE ID 的错误），再构造 `workload.X509SVID`：`SpiffeId`、`X509Svid`（DER 证书链）、`X509SvidKey`（PKCS#8 私钥）、`Bundle`、`Hint`。
4. 这是明文私钥下发接口（经本机 UDS/TCP 传输）；File 模式在 Agent 内存中持有私钥并直接交给已证明的工作负载进程，保护边界依赖 UDS 权限、PeerTracker 与调用方证明。

## 12. JWT bundle 响应：标准 JWKS、去重与未授权控制

原文件 `pkg/agent/endpoints/workload/handler.go` L685-737：

```go
func (h *Handler) sendJWTBundlesResponse(update *cache.EntriesAndBundlesUpdate, stream workload.SpiffeWorkloadAPI_FetchJWTBundlesServer, selectors []*common.Selector, log logrus.FieldLogger, previousResponse *workload.JWTBundlesResponse, start time.Time) (*workload.JWTBundlesResponse, error) {
	ctx := stream.Context()
	if !h.c.AllowUnauthenticatedVerifiers && !update.HasEntries() {
		h.logNoIdentityIssued(ctx, log, selectors, start)
		return nil, status.Error(codes.PermissionDenied, "no identity issued")
	}

	resp, err := composeJWTBundlesResponse(update)
	if err != nil {
		log.WithError(err).Error("Could not serialize JWT bundle response")
		return nil, status.Errorf(codes.Unavailable, "could not serialize response: %v", err)
	}

	if proto.Equal(resp, previousResponse) {
		return previousResponse, nil
	}

	if err := stream.Send(resp); err != nil {
		loggerWithContextInfo(ctx, log, start, err).Error("Failed to send JWT bundle response")
		return nil, err
	}

	return resp, nil
}

func composeJWTBundlesResponse(update *cache.EntriesAndBundlesUpdate) (*workload.JWTBundlesResponse, error) {
	if update.Bundle == nil {
		// This should be purely defensive since the cache should always supply
		// a bundle.
		return nil, errors.New("bundle not available")
	}

	bundles := make(map[string][]byte)
	jwksBytes, err := bundleutil.MarshalJWTSVIDBundle(update.Bundle, bundleutil.StandardJWKS())
	if err != nil {
		return nil, err
	}
	bundles[update.Bundle.TrustDomain().IDString()] = jwksBytes

	if update.HasEntries() {
		for _, federatedBundle := range update.FederatedBundles {
			jwksBytes, err := bundleutil.MarshalJWTSVIDBundle(federatedBundle, bundleutil.StandardJWKS())
			if err != nil {
				return nil, err
			}
			bundles[federatedBundle.TrustDomain().IDString()] = jwksBytes
		}
	}

	return &workload.JWTBundlesResponse{
		Bundles: bundles,
	}, nil
}
```

1. `sendJWTBundlesResponse` 若 `AllowUnauthenticatedVerifiers` 为假且更新中没有条目（`!update.HasEntries()`），记 `logNoIdentityIssued` 并返回 `PermissionDenied("no identity issued")`。
2. `composeJWTBundlesResponse` 要求 `update.Bundle` 非空；用 `bundleutil.MarshalJWTSVIDBundle(update.Bundle, bundleutil.StandardJWKS())` 序列化本域 JWT bundle，并以 `TrustDomain().IDString()` 为键放入响应 map；若更新含条目，则只对 `update.FederatedBundles` 中已有的联邦 bundle 同样序列化加入。
3. 序列化错误映射为 `Unavailable("could not serialize response: ...")`；响应与 `previousResponse` 用 `proto.Equal` 比较，相同则不重复发送并返回旧响应。
4. 静态观察：本响应用的是 **StandardJWKS**（纯 JWKS，省略 `use`/refresh_hint/sequence），与第 03 篇的 bundle 服务端点输出非标准 bundle 文档不同；若消费方把两者混用，需注意格式差异。

## 13. Unix 工作负载证明插件：进程选择器、可选路径与 SHA-256

原文件 `pkg/agent/plugin/workloadattestor/unix/unix_posix.go` L133-206：

```go
func (p *Plugin) Attest(_ context.Context, req *workloadattestorv1.AttestRequest) (*workloadattestorv1.AttestResponse, error) {
	config, err := p.getConfig()
	if err != nil {
		return nil, err
	}

	proc, err := p.hooks.newProcess(req.Pid)
	if err != nil {
		return nil, status.Errorf(codes.Internal, "failed to get process: %v", err)
	}

	var selectorValues []string

	uid, err := p.getUID(proc)
	if err != nil {
		return nil, err
	}
	selectorValues = append(selectorValues, makeSelectorValue("uid", uid))

	if user, ok := p.getUserName(uid); ok {
		selectorValues = append(selectorValues, makeSelectorValue("user", user))
	}

	gid, err := p.getGID(proc)
	if err != nil {
		return nil, err
	}
	selectorValues = append(selectorValues, makeSelectorValue("gid", gid))

	if group, ok := p.getGroupName(gid); ok {
		selectorValues = append(selectorValues, makeSelectorValue("group", group))
	}

	sgIDs, err := proc.Groups()
	if err != nil {
		return nil, status.Errorf(codes.Internal, "supplementary GIDs lookup: %v", err)
	}

	for _, sgID := range sgIDs {
		selectorValues = append(selectorValues, makeSelectorValue("supplementary_gid", sgID))

		if sGroup, ok := p.getGroupName(sgID); ok {
			selectorValues = append(selectorValues, makeSelectorValue("supplementary_group", sGroup))
		}
	}

	// obtaining the workload process path and digest are behind a config flag
	// since it requires the agent to have permissions that might not be
	// available.
	if config.DiscoverWorkloadPath {
		processPath, err := p.getPath(proc)
		if err != nil {
			return nil, err
		}
		selectorValues = append(selectorValues, makeSelectorValue("path", processPath))

		if config.WorkloadSizeLimit >= 0 {
			exePath, err := p.getNamespacedPath(proc)
			if err != nil {
				return nil, status.Error(codes.Internal, err.Error())
			}

			sha256Digest, err := util.GetSHA256Digest(exePath, config.WorkloadSizeLimit)
			if err != nil {
				return nil, status.Error(codes.Internal, err.Error())
			}
			selectorValues = append(selectorValues, makeSelectorValue("sha256", sha256Digest))
		}
	}

	return &workloadattestorv1.AttestResponse{
		SelectorValues: selectorValues,
	}, nil
}
```

1. `Attest` 读取插件配置，通过 `hooks.newProcess(req.Pid)` 获取进程对象；先取 UID 并生成 `uid` 选择器，能取到用户名时追加 `user`；再取 GID 生成 `gid`，能取到组名时追加 `group`。
2. 通过 `proc.Groups()` 获取补充组 ID 列表，每个 GID 生成 `supplementary_gid`，能解析组名时再追加 `supplementary_group`；这些选择器值最终由插件框架组装为 `unix:uid:...` 等完整 selector（`makeSelectorValue` 只拼接值）。
3. 仅当 `config.DiscoverWorkloadPath` 为真时，才取进程路径生成 `path` 选择器；且仅当 `config.WorkloadSizeLimit >= 0` 时，进一步用 `getNamespacedPath` 取可执行文件路径并计算 `GetSHA256Digest(exePath, config.WorkloadSizeLimit)` 生成 `sha256` 选择器。负数大小上限等价于禁用哈希计算，从而避免对大二进制做哈希的资源消耗。
4. 取进程、取 UID/GID/补充组、路径或哈希失败时返回 `Internal` 错误；因此 `unix` 证明失败可能导致整个选择器集合不完整，外层证明器会丢弃该插件结果。
5. 该节选没有展示 `getUID`（位于同文件 L247-261，按 `uids[1]` 取 effective UID）、`getGID`、`getPath` 等实现。

## 14. synchronize：先更新共享 bundle，再处理 taint 与 X.509/WIT 缓存

原文件 `pkg/agent/manager/sync.go` L111-142：

```go
// synchronize fetches the authorized entries from the server, updates the
// caches, and fetches missing/expiring X509-SVIDs.
func (m *manager) synchronize(ctx context.Context) (err error) {
	cacheUpdate, storeUpdate, tainted, err := m.fetchEntries(ctx)
	if err != nil {
		return err
	}

	// Update the shared bundle cache as soon as the latest bundles are
	// available. This keeps bundle consumers (rotator, broker, bundle
	// observer) in sync even if a later step (e.g. SVID fetching) fails, and
	// avoids a stale bundle view relative to the workload cache, which is
	// updated by updateX509SVIDCache below.
	m.bundleCache.Update(cacheUpdate.Bundles)

	// Process all tainted authorities. The bundle is shared between both caches using regular cache data.
	var errs []error
	errs = append(errs, m.processTaintedAuthorities(ctx, cacheUpdate.Bundles[m.c.TrustDomain], tainted))
	errs = append(errs, m.updateX509SVIDCache(ctx, cacheUpdate, m.c.Log.WithField(telemetry.CacheType, telemetry_agent.CacheTypeWorkload), "", m.x509Cache))
	errs = append(errs, m.updateX509SVIDCache(ctx, storeUpdate, m.c.Log.WithField(telemetry.CacheType, telemetry_agent.CacheTypeSVIDStore), telemetry_agent.CacheTypeSVIDStore, m.svidStoreCache))
	if m.witCache != nil {
		m.updateWITSVIDCacheEntries(cacheUpdate, m.c.Log.WithField(telemetry.CacheType, telemetry_agent.CacheTypeWorkload).WithField(telemetry.SVIDType, telemetry_agent.SVIDTypeWIT))
	}

	if err := errors.Join(errs...); err != nil {
		return err
	}

	// Set last success sync
	m.setLastSync()
	return nil
}
```

1. `synchronize` 先调用 `fetchEntries(ctx)` 取得两个 `cache.UpdateEntries`（普通工作负载与 SVIDStore）和 `taintedAuthorities`；失败直接返回。
2. 注释强调先执行 `m.bundleCache.Update(cacheUpdate.Bundles)`，让 rotator、broker、bundle observer 等消费者即使后续 SVID 获取失败也能看到最新信任 bundle，避免 bundle 视图相对工作负载缓存滞后。
3. 随后依次调用 `processTaintedAuthorities(ctx, cacheUpdate.Bundles[m.c.TrustDomain], tainted)`、对普通 X.509 缓存调用 `updateX509SVIDCache`、对 SVIDStore 缓存调用同名更新；若配置了 `m.witCache`，再调用 `updateWITSVIDCacheEntries`。
4. 所有错误通过 `errors.Join` 合并返回；只有在全部步骤无错时才调用 `m.setLastSync()` 记录最近成功同步时间。
5. 静态观察：taint 处理传入的是当前信任域 bundle（`cacheUpdate.Bundles[m.c.TrustDomain]`），不是所有联邦 bundle；联邦 bundle 的 taint 标志是否被其他路径处理需查完整仓库。

## 15. fetchEntries：SyncUpdates 结果解析、taint 提取与 store_svid 分流

原文件 `pkg/agent/manager/sync.go` L422-485：

```go
func (m *manager) fetchEntries(ctx context.Context) (_ *cache.UpdateEntries, _ *cache.UpdateEntries, _ *taintedAuthorities, err error) {
	// Put all the CSRs in an array to make just one call with all the CSRs.
	counter := telemetry_agent.StartManagerFetchEntriesUpdatesCall(m.c.Metrics)
	defer counter.Done(&err)

	stats, err := m.client.SyncUpdates(ctx, m.syncedEntries, m.syncedBundles)
	if err != nil {
		return nil, nil, nil, err
	}
	telemetry_agent.SetSyncStats(m.c.Metrics, stats)
	update := &client.Update{
		Entries: m.syncedEntries,
		Bundles: m.syncedBundles,
	}

	bundles, err := parseBundles(update.Bundles)
	if err != nil {
		return nil, nil, nil, err
	}

	// Get all Subject Key IDs and KeyIDs of tainted authorities
	var taintedX509Authorities []string
	taintedJWTAuthorities := make(map[string]struct{})
	if b, ok := update.Bundles[m.c.TrustDomain.IDString()]; ok {
		for _, rootCA := range b.RootCas {
			if rootCA.TaintedKey {
				cert, err := x509.ParseCertificate(rootCA.DerBytes)
				if err != nil {
					return nil, nil, nil, fmt.Errorf("failed to parse tainted x509 authority: %w", err)
				}
				subjectKeyID := x509util.SubjectKeyIDToString(cert.SubjectKeyId)
				taintedX509Authorities = append(taintedX509Authorities, subjectKeyID)
			}
		}
		for _, jwtKey := range b.JwtSigningKeys {
			if jwtKey.TaintedKey {
				taintedJWTAuthorities[jwtKey.Kid] = struct{}{}
			}
		}
	}

	cacheEntries := make(map[string]*common.RegistrationEntry)
	storeEntries := make(map[string]*common.RegistrationEntry)

	for entryID, entry := range update.Entries {
		switch {
		case entry.StoreSvid:
			storeEntries[entryID] = entry
		default:
			cacheEntries[entryID] = entry
		}
	}

	return &cache.UpdateEntries{
		Bundles:             bundles,
		RegistrationEntries: cacheEntries,
	}, &cache.UpdateEntries{
		Bundles:             bundles,
		RegistrationEntries: storeEntries,
	}, &taintedAuthorities{
		X509: taintedX509Authorities,
		JWT:  taintedJWTAuthorities,
	}, nil
}
```

1. `fetchEntries` 调用 `m.client.SyncUpdates(ctx, m.syncedEntries, m.syncedBundles)`，该调用会原地更新两个 map；随后把这些 map 传入 `parseBundles(update.Bundles)` 解析为缓存使用的 bundle 结构。
2. taint 提取只检查本信任域 bundle（键为 `m.c.TrustDomain.IDString()`）：对 `RootCas` 中 `TaintedKey` 的根证书解析并计算 SKID 字符串，加入 `taintedX509Authorities`；对 `JwtSigningKeys` 中 `TaintedKey` 的 key 把 `Kid` 加入 `taintedJWTAuthorities`。解析 tainted 根失败会整体报错。
3. 遍历所有已同步条目，按 `entry.StoreSvid` 分流：为真的放入 `storeEntries`，否则放入 `cacheEntries`；两者都携带同一份 `bundles`。
4. 返回两个 `cache.UpdateEntries`（Bundles + RegistrationEntries）与 `taintedAuthorities{X509, JWT}`；这解释了后续为何有普通缓存和 SVIDStore 缓存两套更新路径。
5. 静态观察：条目分流仅按 `StoreSvid` 布尔值，没有在这里区分条目是否 `Admin`/`Downstream`/`Hint`，这些属性随完整条目对象一起进入缓存。

## 16. manager.FetchJWTSVID：JTI 绕过缓存、缓存回退与错误分支

原文件 `pkg/agent/manager/manager.go` L348-389：

```go
func (m *manager) FetchJWTSVID(ctx context.Context, entry *common.RegistrationEntry, audience []string) (*client.JWTSVID, error) {
	spiffeID, err := spiffeid.FromString(entry.SpiffeId)
	if err != nil {
		return nil, fmt.Errorf("invalid SPIFFE ID: %w", err)
	}

	// When the entry opts into a JTI claim, every request must yield a fresh token,
	// so the JWT-SVID cache is bypassed.
	bypassCache := entry.GetAdditionalAttributes().GetJwtSvidIncludeJti()

	now := m.clk.Now()
	var cachedSVID *client.JWTSVID
	var ok bool
	if !bypassCache {
		cachedSVID, ok = m.jwtCache.GetJWTSVID(spiffeID, audience)
		if ok && !m.c.RotationStrategy.JWTSVIDExpiresSoon(cachedSVID, now) {
			return cachedSVID, nil
		}
	}

	// Determine if an unexpired JWT-SVID exists in the cache to pass
	// to NewJWTSVID method. If this is true, we'll fall back to the
	// cache hit more quickly rather than wait longer for the Server
	isCacheHit := ok && !rotationutil.JWTSVIDExpired(cachedSVID, now)

	newSVID, svidSPIFFEID, err := m.client.NewJWTSVID(ctx, entry.EntryId, audience, isCacheHit)
	switch {
	case err == nil:
	case cachedSVID == nil:
		return nil, err
	case rotationutil.JWTSVIDExpired(cachedSVID, now):
		return nil, fmt.Errorf("unable to renew JWT for %q (err=%w)", spiffeID, err)
	default:
		m.c.Log.WithError(err).WithField(telemetry.SPIFFEID, spiffeID).Warn("Unable to renew JWT; returning cached copy")
		return cachedSVID, nil
	}

	if !bypassCache {
		m.jwtCache.SetJWTSVID(svidSPIFFEID, audience, newSVID)
	}
	return newSVID, nil
}
```

1. 解析条目 SPIFFE ID 后，检查 `entry.GetAdditionalAttributes().GetJwtSvidIncludeJti()` 得到 `bypassCache`；该 protobuf getter 对 nil 安全。
2. 非 bypass 时按 SPIFFE ID + audience 从 `jwtCache` 取缓存：若命中且 `RotationStrategy.JWTSVIDExpiresSoon(cachedSVID, now)` 为假，直接返回缓存副本；否则记录 `ok` 供后续计算 `isCacheHit`。
3. `isCacheHit := ok && !rotationutil.JWTSVIDExpired(cachedSVID, now)` 传给 `client.NewJWTSVID`，用于客户端在缓存仍有效时采用更短超时；调用失败时按回调分支：缓存不存在返回错误；缓存已过期返回包装错误；缓存未过期则 Warn `Unable to renew JWT; returning cached copy` 并返回旧缓存。
4. 只有 `!bypassCache` 时新签发成功后才 `SetJWTSVID` 写回缓存；因此开启 JTI 的条目每次请求都向 Server 申请新 token、不读也不写 Agent JWT 缓存。
5. `NewJWTSVID` 返回的 SVID 带有解析出的 `svidSPIFFEID`，写缓存时使用该返回值而不是请求条目 ID；本函数不额外比对两者是否一致，一致性依赖客户端与 Server 的解析结果。

## 17. LRU 缓存匹配：倒排索引候选 + 条目选择器子集过滤

原文件 `pkg/agent/manager/cache/lru_cache.go` L977-1000：

```go
func (c *LRUCache[SVID, Update]) getRecordsForSelectors(set selectorSet) (lruCacheRecordSet, func()) {
	// Build and dedup a list of candidate entries. Don't check for selector set inclusion yet, since
	// that is a more expensive operation, and we could easily have duplicate
	// entries to check.
	records, recordsDone := allocLRUCacheRecordSet()
	for selector := range set {
		if index := c.getSelectorIndexForRead(selector); index != nil {
			for record := range index.records {
				records[record] = struct{}{}
			}
		}
	}

	// Filter out records whose registration entry selectors are not within
	// inside the selector set.
	for record := range records {
		for _, s := range record.entry.Selectors {
			if !set.In(s) {
				delete(records, record)
			}
		}
	}
	return records, recordsDone
}
```

1. `getRecordsForSelectors` 先创建临时记录集合 `records`，遍历工作负载选择器集合，通过 `getSelectorIndexForRead(selector)` 从倒排索引把相关记录加入候选；注释说明此处故意**不**做选择器集合包含检查，因为更昂贵且候选可能重复。
2. 随后遍历每个候选记录，逐个检查其注册条目的 `entry.Selectors` 是否都在工作负载选择器集合 `set` 中（`set.In(s)`）；只要有一个不在就 `delete(records, record)`。
3. 最终返回命中的记录集合与释放函数；调用方必须 `defer` 调用释放函数以归还池化集合。该算法方向明确：**工作负载选择器集合必须覆盖条目全部选择器**，不是反向。
4. 静态边界：若条目 `Selectors` 为空，则循环不执行，该条目会被保留为匹配（取决于数据层是否允许空选择器条目）；归档代码本身不阻止空选择器进入缓存。

## 18. GatherFederatedBundles：只带出条目声明且本地存在的联邦 bundle

原文件 `pkg/agent/manager/cache/lru_cache.go` L1021-1047：

```go
// GatherFederatedBundles returns the federated trust bundles referenced by the
// FederatesWith declarations of the given entries. Callers must hold the read lock.
func (c *LRUCache[SVID, Update]) GatherFederatedBundles(entries []*common.RegistrationEntry) map[spiffeid.TrustDomain]*spiffebundle.Bundle {
	federatedBundles := make(map[spiffeid.TrustDomain]*spiffebundle.Bundle)
	for _, entry := range entries {
		for _, federatesWith := range entry.FederatesWith {
			td, err := spiffeid.TrustDomainFromString(federatesWith)
			if err != nil {
				c.log.WithFields(logrus.Fields{
					telemetry.TrustDomainID: federatesWith,
					logrus.ErrorKey:         err,
				}).Warn("Invalid federated trust domain")
				continue
			}
			if federatedBundle := c.bundles[td]; federatedBundle != nil {
				federatedBundles[td] = federatedBundle
			} else {
				c.log.WithFields(logrus.Fields{
					telemetry.RegistrationID:  entry.EntryId,
					telemetry.SPIFFEID:        entry.SpiffeId,
					telemetry.FederatedBundle: federatesWith,
				}).Warn("Federated bundle contents missing")
			}
		}
	}
	return federatedBundles
}
```

1. 该函数要求调用方持有读锁；遍历给定条目的 `FederatesWith` 列表，解析每个信任域字符串；解析失败记 Warn `Invalid federated trust domain` 并跳过。
2. 若 `c.bundles[td]` 存在则加入返回 map；不存在则记 Warn `Federated bundle contents missing`（带 RegistrationID、SPIFFEID、FederatedBundle 字段）但不报错。
3. 返回 map 的键为信任域对象、值为 bundle；下游 `composeX509SVIDResponse` 会把其中每个 bundle 的 X.509 根打包进响应，从而工作负载只能得到条目显式声明的联邦信任域 bundle。
4. 静态观察：`FederatesWith` 无效字符串与缺失 bundle 只是警告，不会阻止当前条目其他身份/本域 bundle 的签发/下发。

## 19. X.509 缓存 taint 处理：按根删除受影响 SVID

原文件 `pkg/agent/manager/cache/x509_lru_cache.go` L204-234：

```go
func (c *X509SVIDLRUCache) processTaintedSVIDs(entryIDs []string, taintedX509Authorities []*x509.Certificate) {
	counter := telemetry.StartCall(c.LRUCache.metrics, telemetry.CacheManager, agentmetrics.CacheTypeWorkload, telemetry.ProcessTaintedX509SVIDs)
	defer counter.Done(nil)

	taintedSVIDs := 0

	c.LRUCache.mu.Lock()
	defer c.LRUCache.mu.Unlock()

	for _, entryID := range entryIDs {
		svid, exists := c.LRUCache.svids[entryID]
		if !exists || svid == nil {
			continue
		}

		isTainted, err := x509util.IsSignedByRoot(svid.Chain, taintedX509Authorities)
		if err != nil {
			c.LRUCache.log.WithError(err).
				WithField(telemetry.RegistrationID, entryID).
				Error("Failed to check if SVID is signed by tainted authority")
			continue
		}
		if isTainted {
			taintedSVIDs++
			delete(c.LRUCache.svids, entryID)
		}
	}

	agentmetrics.AddCacheManagerTaintedX509SVIDsSample(c.LRUCache.metrics, agentmetrics.CacheTypeWorkload, float32(taintedSVIDs))
	c.LRUCache.log.WithField(telemetry.TaintedX509SVIDs, taintedSVIDs).Info("Tainted X.509 SVIDs")
}
```

1. `processTaintedSVIDs` 在持有缓存互斥锁期间，遍历给定的条目 ID 列表；若对应 SVID 不存在则跳过。
2. 对每个缓存 SVID 调用 `x509util.IsSignedByRoot(svid.Chain, taintedX509Authorities)` 判断链是否由任一 tainted 根签发；判断出错时记录 Error `Failed to check if SVID is signed by tainted authority` 并保留该缓存项（不清除）。
3. 若确认受污染，计数递增并直接从 `c.LRUCache.svids` 映射中删除该条目；最后记录指标样本与 Info `Tainted X.509 SVIDs`（含数量）。
4. 删除后条目在缓存中缺失，下一次 Workload API 订阅/更新会触发按条目重新签发（需 Server 用未污染 CA）；本函数不做重签发。
5. 静态观察：它只删除 `svids` map 项，未同步从 LRU 链表移除（与 `TaintJWTSVIDs` 同时 `lruList.Remove` 不同）；该细节是否由其他方法清理，需结合 LRU 实现完整阅读。

## 20. JWT 缓存 taint 处理：按 token `kid` 删除

原文件 `pkg/agent/manager/cache/jwt_cache.go` L110-149：

```go
func (c *JWTSVIDCache) TaintJWTSVIDs(ctx context.Context, taintedJWTAuthorities map[string]struct{}) {
	defer func() { agent.SetJWTSVIDCacheSize(c.metrics, c.CountJWTSVIDs()) }()

	c.mu.Lock()
	defer c.mu.Unlock()

	counter := telemetry.StartCall(c.metrics, telemetry.CacheManager, agent.CacheTypeWorkload, telemetry.ProcessTaintedJWTSVIDs)
	defer counter.Done(nil)

	removedKeyIDs := make(map[string]int)
	totalCount := 0
	for key, element := range c.svids {
		jwtSvidElement := element.Value.(jwtSvidElement)
		keyID, err := getKeyIDFromSVIDToken(jwtSvidElement.svid.Token)
		if err != nil {
			c.log.WithError(err).Error("Could not get key ID from cached JWT-SVID")
			continue
		}

		if _, tainted := taintedJWTAuthorities[keyID]; tainted {
			delete(c.svids, key)
			c.lruList.Remove(element)

			removedKeyIDs[keyID]++
			totalCount++
		}
		select {
		case <-ctx.Done():
			c.log.WithError(ctx.Err()).Warn("Context cancelled, exiting process of tainting JWT-SVIDs in cache")
			return
		default:
		}
	}
	for keyID, count := range removedKeyIDs {
		c.log.WithField(telemetry.JWTAuthorityKeyIDs, keyID).
			WithField(telemetry.TaintedJWTSVIDs, count).
			Info("JWT-SVIDs were removed from the JWT cache because they were issued by a tainted authority")
	}
	agent.AddCacheManagerTaintedJWTSVIDsSample(c.metrics, agent.CacheTypeWorkload, float32(totalCount))
}
```

1. `TaintJWTSVIDs` 在锁内遍历缓存 map，对每个缓存元素的 token 调用 `getKeyIDFromSVIDToken` 解析 JWT header 的 `kid`；解析失败记 Error 并跳过。
2. 若 `kid` 命中 `taintedJWTAuthorities` 集合，就从 `c.svids` 删除并从 `c.lruList` 移除该元素，同时按 `kid` 计数；每个循环末尾检查 `ctx.Done()`，取消时记录 Warn 并提前返回。
3. 最后对每个被删除的 `kid` 记录 Info `JWT-SVIDs were removed from the JWT cache because they were issued by a tainted authority`，并写缓存大小与 taint 指标。
4. 与 X.509 缓存不同，JWT token 自身带有 `kid` header，因此无需验证签名链即可按 kid 精确删除；未命中 tainted 集合的 token 保留。

## 21. Bundle 缓存更新：拷贝、保留本域 bundle、按内容变化通知

原文件 `pkg/agent/manager/cache/bundle_cache.go` L32-68：

```go
func (c *BundleCache) Update(bundles map[spiffeid.TrustDomain]*Bundle) {
	current := c.Bundles()

	// Copy so we never mutate the caller's map (it is shared with the LRU
	// cache and must not be modified).
	next := copyBundleMap(bundles)

	// The bundle for the agent's own trust domain must never be dropped even if
	// it is absent from the update (which should only happen if there is a bug
	// on the server), since it is required to authenticate the server.
	if _, ok := next[c.trustDomain]; !ok {
		if existing, ok := current[c.trustDomain]; ok {
			if next == nil {
				next = make(map[spiffeid.TrustDomain]*Bundle, 1)
			}
			next[c.trustDomain] = existing
		}
	}

	if bundleMapsEqual(current, next) {
		return
	}
	c.bundles.Update(next)
}

func bundleMapsEqual(a, b map[spiffeid.TrustDomain]*Bundle) bool {
	if len(a) != len(b) {
		return false
	}
	for td, bundleA := range a {
		bundleB, ok := b[td]
		if !ok || !bundleA.Equal(bundleB) {
			return false
		}
	}
	return true
}
```

1. `BundleCache.Update` 先取当前 map，再拷贝传入的 `bundles`（避免修改调用方与 LRU 缓存共享的 map）。
2. 若新 map 缺少 Agent 自身信任域 bundle，则从当前 map 中把旧的本域 bundle 放回；注释说明本域 bundle 是认证 Server 所必需，即使 Server 更新中缺失也不能丢（只在 Server 有 bug 时会缺失）。若 next 为 nil 会先创建 map。
3. `bundleMapsEqual` 先比较 map 长度，再逐信任域用 `bundleA.Equal(bundleB)` 比较内容；相等则 `Update` 直接返回，不通知观察者。
4. 有变化时调用 `c.bundles.Update(next)`（观察者机制在 `BundleCache` 其它代码中），把新 map 原子发布给订阅者；比较函数依赖 `Bundle.Equal` 的语义（可能包含证书/公钥与属性，具体实现未在节选）。

## 22. SDS v3 StreamSecrets：证明、nonce/NACK 处理与版本化推送

原文件 `pkg/agent/endpoints/sdsv3/handler.go` L96-238：

```go
func (h *Handler) StreamSecrets(stream secret_v3.SecretDiscoveryService_StreamSecretsServer) error {
	log := rpccontext.Logger(stream.Context())

	selectors, err := h.c.Attestor.Attest(stream.Context())
	if err != nil {
		log.WithError(err).Error("Failed to attest the workload")
		return workloadAttestationFailedError(stream.Context())
	}

	if err := h.rateLimit(stream.Context(), MethodStreamSecrets, selectors); err != nil {
		return err
	}

	sub, err := h.c.Manager.SubscribeToX509CacheChanges(stream.Context(), selectors)
	if err != nil {
		log.WithError(err).Error("Subscribe to cache changes failed")
		return err
	}
	defer sub.Finish()

	updch := sub.Updates()
	reqch := make(chan *discovery_v3.DiscoveryRequest, 1)
	errch := make(chan error, 1)

	go func() {
		for {
			req, err := stream.Recv()
			if err != nil {
				if status.Code(err) == codes.Canceled || errors.Is(err, io.EOF) {
					err = nil
				}
				errch <- err
				return
			}
			reqch <- req
		}
	}()

	var versionCounter int64
	versionInfo := strconv.FormatInt(versionCounter, 10)
	var lastNonce string
	var lastNode *core_v3.Node
	var upd *cache.X509WorkloadUpdate
	var lastReq *discovery_v3.DiscoveryRequest
	for {
		select {
		case newReq := <-reqch:
			log.WithFields(logrus.Fields{
				telemetry.ResourceNames: newReq.ResourceNames,
				telemetry.VersionInfo:   newReq.VersionInfo,
				telemetry.Nonce:         newReq.ResponseNonce,
			}).Debug("Received StreamSecrets request")
			h.triggerReceivedHook()

			// If there's error detail, always log it
			if newReq.ErrorDetail != nil {
				log.WithFields(logrus.Fields{
					telemetry.ResourceNames: newReq.ResourceNames,
					telemetry.Error:         newReq.ErrorDetail.Message,
				}).Error("Envoy reported errors applying secrets")
			}

			// If we've previously sent a nonce, this must be a reply
			if lastNonce != "" {
				// The nonce should match the last sent nonce, otherwise
				// it's stale and the request should be ignored.
				if lastNonce != newReq.ResponseNonce {
					log.WithFields(logrus.Fields{
						telemetry.Nonce:  newReq.ResponseNonce,
						telemetry.Expect: lastNonce,
					}).Warn("Received unexpected nonce; ignoring request")
					continue
				}

				if newReq.VersionInfo == "" || newReq.VersionInfo != versionInfo {
					// The caller has failed to apply the last update.
					// A NACK might also contain an update to the resource hint, so we need to continue processing.
					log.WithFields(logrus.Fields{
						telemetry.VersionInfo: newReq.VersionInfo,
						telemetry.Expect:      versionInfo,
					}).Error("Client rejected expected version and rolled back")
				}
				// If the current request does not contain node information, use the information from a previous request (if any)
				if newReq.Node == nil {
					newReq.Node = lastNode
				}
			}

			// We need to send updates if the requested resource list has changed
			// either explicitly, or implicitly because this is the first request.
			sendUpdates := lastReq == nil || subListChanged(lastReq.ResourceNames, newReq.ResourceNames)

			// save request so that all future workload updates lead to SDS updates for the last request
			lastReq = newReq

			if !sendUpdates {
				continue
			}

			if upd == nil {
				// Workload update has not been received yet, defer sending updates until then
				continue
			}

		case upd = <-updch:
			versionCounter++
			versionInfo = strconv.FormatInt(versionCounter, 10)
			if lastReq == nil {
				// Nothing has been requested yet.
				continue
			}
		case err := <-errch:
			if err != nil {
				log.WithError(err).Error("Received error from stream secrets server")
			}
			return err
		}

		resp, err := h.buildResponse(versionInfo, lastReq, upd)
		if err != nil {
			log.WithError(err).Error("Error building stream secrets response")
			return err
		}

		log.WithFields(logrus.Fields{
			telemetry.VersionInfo: resp.VersionInfo,
			telemetry.Nonce:       resp.Nonce,
			telemetry.Count:       len(resp.Resources),
		}).Debug("Sending StreamSecrets response")
		if err := stream.Send(resp); err != nil {
			log.WithError(err).Error("Error sending secrets over stream")
			return err
		}

		// remember the last nonce
		lastNonce = resp.Nonce

		// Remember Node info if it exists
		if lastReq.Node != nil {
			lastNode = lastReq.Node
		}
	}
}
```

1. `StreamSecrets` 先对调用方做工作负载证明（失败记 `Failed to attest the workload` 并返回），按 `MethodStreamSecrets` 与选择器限流，再订阅 X.509 缓存变化；`defer sub.Finish()`。
2. 用独立 goroutine 读取 `stream.Recv()` 到 `reqch`/`errch`（`Canceled`/`EOF` 归一化为 nil 错误）；初始 `versionCounter=0`，`versionInfo="0"`，记录 `lastNonce`、`lastNode`、`lastReq`。
3. 收到新的 `DiscoveryRequest` 时记录 Debug 字段（ResourceNames、VersionInfo、ResponseNonce），触发 hook；若带 `ErrorDetail` 记 Error `Envoy reported errors applying secrets`。
4. 若已发过 nonce：`ResponseNonce` 不等于 `lastNonce` 时记 Warn `Received unexpected nonce; ignoring request` 并 `continue`；若 `VersionInfo` 为空或不等于当前 `versionInfo`，记 Error `Client rejected expected version and rolled back`（记录 NACK 但不立即重发）。若请求未带 Node，则沿用 `lastNode`。
5. 仅当首次请求或 `ResourceNames` 列表发生变化（`subListChanged`）才标记 `sendUpdates`；保存 `lastReq`，不发则继续；若尚未收到缓存更新 `upd == nil` 也继续等待。
6. 收到缓存更新 `upd` 时递增 `versionCounter` 并更新 `versionInfo`；若尚无 `lastReq` 继续等待。之后统一调用 `buildResponse(versionInfo, lastReq, upd)`，发送响应并记录 Debug、更新 `lastNonce`，若 `lastReq.Node` 存在则记住它。
7. 静态观察：NACK 路径只记日志，不因 NACK 单独触发重发（需等 `ResourceNames` 改变或下一次缓存更新）；nonce 校验要求客户端回带最近一次响应 nonce，保证流内请求-响应配对。`buildResponse` 与 nonce 生成位于本文件 L295-355/L623-630（`L322` 为上游遗留标记注释行，本专题未节选该行）。

## 23. Agent 客户端 SyncUpdates：同步条目、收集联邦域并拉取 bundle

原文件 `pkg/agent/client/client.go` L176-226：

```go
func (c *client) SyncUpdates(ctx context.Context, cachedEntries map[string]*common.RegistrationEntry, cachedBundles map[string]*common.Bundle) (SyncStats, error) {
	switch {
	case cachedEntries == nil:
		return SyncStats{}, errors.New("non-nil cached entries map is required")
	case cachedBundles == nil:
		return SyncStats{}, errors.New("non-nil cached bundles map is required")
	}

	c.c.RotMtx.RLock()
	defer c.c.RotMtx.RUnlock()

	ctx, cancel := context.WithTimeout(ctx, rpcTimeout)
	defer cancel()

	entriesStats, err := c.syncEntries(ctx, cachedEntries)
	if err != nil {
		return SyncStats{}, err
	}

	federatedTrustDomains := make(stringSet)
	for _, entry := range cachedEntries {
		for _, federatesWith := range entry.FederatesWith {
			federatedTrustDomains.Add(federatesWith)
		}
	}

	protoBundles, err := c.fetchBundles(ctx, federatedTrustDomains.Sorted())
	if err != nil {
		return SyncStats{}, err
	}

	for k := range cachedBundles {
		delete(cachedBundles, k)
	}

	for _, b := range protoBundles {
		bundle, err := bundleutil.CommonBundleFromProto(b)
		if err != nil {
			c.c.Log.WithError(err).Warn("Received malformed bundle from SPIRE server; are the server and agent versions compatible?")
			continue
		}
		cachedBundles[bundle.TrustDomainId] = bundle
	}

	return SyncStats{
		Entries: entriesStats,
		Bundles: SyncBundlesStats{
			Total: len(cachedBundles),
		},
	}, nil
}
```

1. `SyncUpdates` 要求 `cachedEntries` 与 `cachedBundles` 均为非 nil map；在整个同步期间持有 `c.c.RotMtx.RLock()`（与 Agent SVID 轮换/连接重建互斥），并以 `rpcTimeout` 设置 context 超时。
2. 先调用 `syncEntries(ctx, cachedEntries)` 同步授权条目（失败直接返回）；然后从**已更新的** `cachedEntries` 中收集所有 `FederatesWith` 信任域到集合，排序后调用 `fetchBundles(ctx, federatedTrustDomains.Sorted())`。
3. `fetchBundles` 成功后清空 `cachedBundles` 旧内容，再逐条把 proto bundle 用 `CommonBundleFromProto` 转成内部结构写入；转换失败时记 Warn `Received malformed bundle from SPIRE server; are the server and agent versions compatible?` 并跳过该条。
4. 返回 `SyncStats`（Entries 统计与 Bundles.Total）；静态观察：`cachedBundles` 是原地清空/重填，若 `fetchBundles` 已返回成功但某条 bundle 解析失败，该 bundle 会从缓存消失，直到下次同步或由其他路径恢复。

## 24. streamAndSyncEntries：rev、created_at、toRemove 与全文按需请求

原文件 `pkg/agent/client/client.go` L528-635：

```go
func (c *client) streamAndSyncEntries(ctx context.Context, entryClient entryv1.EntryClient, cachedEntries map[string]*common.RegistrationEntry) (stats SyncEntriesStats, err error) {
	// Build a set of all the entries to be removed. This set is initialized
	// with all entries currently known. As entries are synced down from the
	// server, they are removed from this set. If the sync is successful,
	// any entry that was not seen during sync, i.e., still remains a member
	// of this set, is removed from the cached entries.
	toRemove := make(map[string]struct{})
	for _, entry := range cachedEntries {
		toRemove[entry.EntryId] = struct{}{}
	}
	defer func() {
		if err == nil {
			stats.Dropped = len(toRemove)
			for id := range toRemove {
				delete(cachedEntries, id)
			}
			stats.Total = len(cachedEntries)
		}
	}()

	// needFull tracks the entry IDs of entries that are either not cached, or
	// that have been determined to be stale (based on revision number
	// comparison)
	var needFull []string

	// processEntryRevisions determines what needs to be synced down based
	// on entry revisions.
	processEntryRevisions := func(entryRevisions []*entryv1.EntryRevision) {
		for _, entryRevision := range entryRevisions {
			if entryRevision.Id == "" || entryRevision.RevisionNumber < 0 {
				c.c.Log.WithFields(logrus.Fields{
					telemetry.RegistrationID: entryRevision.Id,
					telemetry.RevisionNumber: entryRevision.RevisionNumber,
				}).Warn("Received malformed entry revision from SPIRE server; are the server and agent versions compatible?")
				continue
			}

			// The entry is still authorized for this agent. Don't remove it.
			delete(toRemove, entryRevision.Id)

			// If entry is either not cached or is stale, record the ID so
			// the full entry can be requested after syncing down all
			// entry revisions.
			if cachedEntry, ok := cachedEntries[entryRevision.Id]; !ok || entryIsStale(cachedEntry, entryRevision.GetRevisionNumber(), entryRevision.GetCreatedAt()) {
				needFull = append(needFull, entryRevision.Id)
			}
		}
	}

	// processServerEntries updates the cached entries
	processServerEntries := func(serverEntries []*types.Entry) {
		for _, serverEntry := range serverEntries {
			entry, err := slicedEntryFromProto(serverEntry)
			if err != nil {
				c.c.Log.WithFields(logrus.Fields{
					telemetry.RegistrationID: serverEntry.Id,
					telemetry.RevisionNumber: serverEntry.RevisionNumber,
					telemetry.SPIFFEID:       serverEntry.SpiffeId,
					telemetry.Selectors:      serverEntry.Selectors,
					telemetry.Error:          err.Error(),
				}).Warn("Received malformed entry from SPIRE server; are the server and agent versions compatible?")
				continue
			}

			// The entry is still authorized for this agent. Don't remove it.
			delete(toRemove, entry.EntryId)

			cachedEntry, ok := cachedEntries[entry.EntryId]
			switch {
			case !ok:
				stats.Missing++
			case entryIsStale(cachedEntry, entry.GetRevisionNumber(), entry.GetCreatedAt()):
				stats.Stale++
			}

			// Update the cached entry
			cachedEntries[entry.EntryId] = entry
		}
	}

	ctx, cancel := context.WithCancel(ctx)
	defer cancel()

	stream, err := entryClient.SyncAuthorizedEntries(ctx)
	if err != nil {
		return SyncEntriesStats{}, err
	}

	if err := stream.Send(&entryv1.SyncAuthorizedEntriesRequest{
		OutputMask: entryOutputMask,
	}); err != nil {
		return SyncEntriesStats{}, err
	}

	resp, err := stream.Recv()
	if err != nil {
		return SyncEntriesStats{}, err
	}

	// If the first response does not contain entry revisions then it contains
	// the complete list of authorized entries.
	if len(resp.EntryRevisions) == 0 {
		processServerEntries(resp.Entries)
		return stats, nil
	}

	// Assume that the page size is the size of the revisions in the first
	// response from the server.
```

1. `toRemove` 初始包含缓存中所有条目 ID；成功返回时（defer 且 `err == nil`）仍留在 `toRemove` 的条目从缓存删除，并记录 `Dropped`/`Total` 统计。失败时缓存不被删条目。
2. `processEntryRevisions` 校验 ID 非空与 revision 非负（非法时 Warn `Received malformed entry revision from SPIRE server...` 并跳过），随后 `delete(toRemove, id)` 并判断缓存中条目是否不存在或 `entryIsStale(cachedEntry, revision, createdAt)`，需要时把 ID 追加到 `needFull`。
3. `processServerEntries` 将服务端完整条目经 `slicedEntryFromProto` 转为缓存条目（失败 Warn 并跳过）；成功后 `delete(toRemove, id)`，按缓存是否存在/是否 stale 统计 `Missing`/`Stale`，然后覆盖写入 `cachedEntries[id]`。
4. 打开 `SyncAuthorizedEntries` 流后发送首请求，`OutputMask` 固定为 `entryOutputMask`（同文件 L46-57）；读取首响应：若 `len(resp.EntryRevisions) == 0`，说明服务端直接返回完整条目列表，调用 `processServerEntries(resp.Entries)` 并返回。
5. 若非空则把首响应视作稀疏 revision 列表，假定页大小等于首响应中 revision 数量（L634 注释），后续循环（L636 起，本节选未包含）负责按页处理 revision 并请求 `needFull` 中的完整条目。

## 25. ValidateXDSBootstrap：必须使用本地或 tls 明文校验通道的 xDS 管理服务器

原文件 `pkg/agent/client/xds.go` L49-92：

```go
// ValidateXDSBootstrap ensures every xDS management server in the gRPC xDS
// bootstrap is either local (unix socket or loopback) or reached over TLS.
// The bootstrap is located the same way gRPC does.
func ValidateXDSBootstrap() error {
	var data []byte
	switch {
	case os.Getenv(xdsBootstrapFileEnv) != "":
		path := os.Getenv(xdsBootstrapFileEnv)
		var err error
		data, err = os.ReadFile(path) //nolint:gosec // operator-supplied path, as read by gRPC
		if err != nil {
			return fmt.Errorf("failed to read xDS bootstrap %q: %w", path, err)
		}
	case os.Getenv(xdsBootstrapConfigEnv) != "":
		data = []byte(os.Getenv(xdsBootstrapConfigEnv))
	default:
		return fmt.Errorf("xDS bootstrap not configured; set %s or %s", xdsBootstrapFileEnv, xdsBootstrapConfigEnv)
	}
	return validateXDSBootstrap(data)
}

func validateXDSBootstrap(data []byte) error {
	var b xdsBootstrap
	if err := json.Unmarshal(data, &b); err != nil {
		return fmt.Errorf("failed to parse xDS bootstrap: %w", err)
	}
	if len(b.XDSServers) == 0 {
		return errors.New("xDS bootstrap has no xds_servers")
	}

	servers := b.XDSServers
	for _, a := range b.Authorities {
		servers = append(servers, a.XDSServers...)
	}
	for _, s := range servers {
		if isLocalXDSServer(s.ServerURI) {
			continue
		}
		if creds := selectedChannelCreds(s); creds != "tls" {
			return fmt.Errorf("xDS server %q is not local and uses %q channel credentials; must use \"tls\"", s.ServerURI, creds)
		}
	}
	return nil
}
```

1. `ValidateXDSBootstrap` 按 gRPC 相同规则定位 bootstrap：优先读环境变量 `GRPC_XDS_BOOTSTRAP` 指向的文件，其次读 `GRPC_XDS_BOOTSTRAP_CONFIG` 内联内容，两者都没有则报错。
2. `validateXDSBootstrap` 将 JSON 解析为 `xdsBootstrap`；要求 `xds_servers` 非空；把顶级 `xds_servers` 与各 `authorities` 下的 `xds_servers` 合并遍历。
3. 每个 server：若 `isLocalXDSServer(s.ServerURI)`（注释说明本地指 unix socket 或 loopback）则跳过；否则要求 `selectedChannelCreds(s)` 返回的凭据类型必须是 `"tls"`，否则报错指出该 server 不是本地且使用其它凭据。
4. 静态边界：本校验只约束“选中的 channel creds 类型为 tls”，未在本函数内检查 TLS 证书根/主机名/SPIFFE ID 校验器配置；实际 TLS 校验依赖 gRPC xDS 配置与未归档的客户端拨号路径。`isLocalXDSServer`/`isLoopbackHost` 在 L104-135。

## 26. 本地存储：SVID、bootstrap 状态与 JSON 字段

原文件 `pkg/agent/storage/storage.go` L94-180：

```go
func (s *storage) LoadSVID() ([]*x509.Certificate, bool, error) {
	s.mtx.RLock()
	defer s.mtx.RUnlock()

	if len(s.data.SVID) == 0 {
		return nil, false, ErrNotCached
	}
	return s.data.SVID, s.data.Reattestable, nil
}

func (s *storage) StoreSVID(svid []*x509.Certificate, reattestable bool) error {
	s.mtx.Lock()
	defer s.mtx.Unlock()

	data := s.data
	data.SVID = svid
	data.Reattestable = reattestable

	if err := storeData(s.dir, data); err != nil {
		return err
	}

	s.data = data
	return nil
}

func (s *storage) DeleteSVID() error {
	s.mtx.Lock()
	defer s.mtx.Unlock()

	data := s.data
	data.SVID = nil
	data.Reattestable = false
	if err := storeData(s.dir, data); err != nil {
		return err
	}

	s.data = data
	return nil
}

func (s *storage) LoadBootstrapState() (use int, start_time time.Time, connectionAttempts int, err error) {
	s.mtx.RLock()
	defer s.mtx.RUnlock()

	return s.data.BootstrapUse, s.data.BootstrapStartTime, s.data.ConnectionAttempts, nil
}
func (s *storage) StoreBootstrapState(use int, start_time time.Time, connectionAttempts int) error {
	s.mtx.Lock()
	defer s.mtx.Unlock()

	data := s.data
	data.BootstrapUse = use
	data.BootstrapStartTime = start_time
	data.ConnectionAttempts = connectionAttempts
	if err := storeData(s.dir, data); err != nil {
		return err
	}

	s.data = data
	return nil
}

func (s *storage) DeleteBootstrapState() error {
	s.mtx.Lock()
	defer s.mtx.Unlock()

	data := s.data
	data.BootstrapUse = 0
	data.BootstrapStartTime = time.Time{}
	data.ConnectionAttempts = 0
	if err := storeData(s.dir, data); err != nil {
		return err
	}

	s.data = data
	return nil
}

type storageJSON struct {
	SVID               [][]byte  `json:"svid"`
	Bundle             [][]byte  `json:"bundle"`
	Reattestable       bool      `json:"reattestable"`
	BootstrapUse       int       `json:"bootstrap_use"`
	BootstrapStartTime time.Time `json:"bootstrap_start_time"`
	ConnectionAttempts int       `json:"connection_attempts"`
}
```

1. `LoadSVID` 读锁下检查 `s.data.SVID` 长度，空则返回 `ErrNotCached`，否则返回证书链与 `Reattestable` 标记；`StoreSVID` 在写锁下更新 SVID 与可重证明标志，调用 `storeData(s.dir, data)` 持久化成功后才更新内存 `s.data`。
2. `DeleteSVID` 将 SVID 清空、`Reattestable=false` 并持久化；`LoadBootstrapState`/`StoreBootstrapState`/`DeleteBootstrapState` 以同样“先写盘成功再替换内存”的模式读写 `BootstrapUse`、`BootstrapStartTime`、`ConnectionAttempts`。
3. `storageJSON` 的 JSON 字段为 `svid`、`bundle`、`reattestable`、`bootstrap_use`、`bootstrap_start_time`、`connection_attempts`；其中 `svid` 与 `bundle` 是 `[][]byte`，序列化前由上层编码。
4. 所有写方法都复制 `data := s.data`，修改副本后写盘，所以写盘失败不会污染内存状态；持久化文件路径（同文件后文 `dataPath = "agent-data.json"`）与 `storeData` 的私有文件写入实现（调用未归档 `diskutil`）不在本节选内，文件权限未实测。
