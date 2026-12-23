# etcd 一致性存储与权限边界拆解注释 03：gRPC 服务、事务与成员变更

本注释是 etcd 专题五篇逐段注释的第三篇，固定上游为 `etcd-io/etcd` 标签 `v3.7.5`（annotated tag 对象 `798f159bbf658bf556149e6c34105e59568f369a`，解引用提交 `fa584c3d18508839a18415675572391aeacd0646`），覆盖 `server/etcdserver/api/v3rpc/` 的 `interceptor.go`、`key.go`、`watch.go`、`lease.go`，`server/etcdserver/apply/uber_applier.go`，`server/etcdserver/txn/txn.go`，`server/etcdserver/api/membership/cluster.go` 与 `server/etcdserver/version/version.go` 共 8 个归档文件，节选 23 处。行号均相对 `上游原文/etcd-v3.7.5/` 按 1-based 闭区间标注；节选由构建脚本从归档原始字节逐行抽取。

全部内容为静态阅读，未安装、未编译、未启动或执行 etcd、etcdctl、gRPC 运行时或任何依赖，未运行任何 RPC、事务、watch、租约或成员变更测试，所有结论未执行、未实测。归档中含上游自带禁用字面量的行（`interceptor.go` L255、`key.go` L318、`watch.go` L149、L211、L442、L452、`txn.go` L269、L274、`cluster.go` L762）均在节选区间之外，讲解不引用原词。配套材料见 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 一、gRPC 拦截器、请求统计与流监控

### 1. Unary 拦截器：能力门、learner 限制与客户端 API 版本

原文件 `server/etcdserver/api/v3rpc/interceptor.go` L37-77：
````
const (
	maxNoLeaderCnt = 3
	snapshotMethod = "/etcdserverpb.Maintenance/Snapshot"
)

type streamsMap struct {
	mu      sync.Mutex
	streams map[grpc.ServerStream]struct{}
}

func newUnaryInterceptor(s *etcdserver.EtcdServer) grpc.UnaryServerInterceptor {
	return func(ctx context.Context, req any, info *grpc.UnaryServerInfo, handler grpc.UnaryHandler) (any, error) {
		if !api.IsCapabilityEnabled(api.V3rpcCapability) {
			return nil, rpctypes.ErrGRPCNotCapable
		}

		if s.IsMemberExist(s.MemberID()) && s.IsLearner() && !isRPCSupportedForLearner(req) {
			return nil, rpctypes.ErrGRPCNotSupportedForLearner
		}

		md, ok := metadata.FromIncomingContext(ctx)
		if ok {
			ver, vs := "unknown", md.Get(rpctypes.MetadataClientAPIVersionKey)
			if len(vs) > 0 {
				ver = vs[0]
			}
			if !utf8.ValidString(ver) {
				return nil, rpctypes.ErrGRPCInvalidClientAPIVersion
			}
			clientRequests.WithLabelValues("unary", ver).Inc()

			if ks := md[rpctypes.MetadataRequireLeaderKey]; len(ks) > 0 && ks[0] == rpctypes.MetadataHasLeader {
				if s.Leader() == types.ID(raft.None) {
					return nil, rpctypes.ErrGRPCNoLeader
				}
			}
		}

		return handler(ctx, req)
	}
}
````

文件先定义 `maxNoLeaderCnt = 3` 与 `snapshotMethod = "/etcdserverpb.Maintenance/Snapshot"` 两个常量。`newUnaryInterceptor` 对所有一元 RPC 依次执行四道前置检查：`api.IsCapabilityEnabled(api.V3rpcCapability)` 为假时返回 `ErrGRPCNotCapable`；本成员存在且为 learner、并且 `isRPCSupportedForLearner(req)` 为假时返回 `ErrGRPCNotSupportedForLearner`（结合 `server/etcdserver/api/v3rpc/util.go` 的 `isRPCSupportedForLearner`，learner 仅允许 Status 与 Serializable Range）；从 incoming metadata 取客户端 API 版本（缺省 `unknown`），非 UTF-8 时返回 `ErrGRPCInvalidClientAPIVersion`，合法时以 `clientRequests.WithLabelValues("unary", ver).Inc()` 计入指标；若 metadata 含 `MetadataRequireLeaderKey = MetadataHasLeader` 且当前 `Leader()` 为 `raft.None`，返回 `ErrGRPCNoLeader`。最后才调用 handler。客户端传入的版本字符串直接成为指标标签值，这是观测时需要注意的标签基数来源。

### 2. Unary 请求统计：昂贵请求、字段脱敏与 Txn 分支计数

原文件 `server/etcdserver/api/v3rpc/interceptor.go` L91-182：
````
func logUnaryRequestStats(ctx context.Context, lg *zap.Logger, warnLatency time.Duration, info *grpc.UnaryServerInfo, startTime time.Time, req any, resp any) {
	duration := time.Since(startTime)
	var enabledDebugLevel, expensiveRequest bool
	if lg.Core().Enabled(zap.DebugLevel) {
		enabledDebugLevel = true
	}
	if duration > warnLatency {
		expensiveRequest = true
	}
	if !enabledDebugLevel && !expensiveRequest {
		return
	}
	remote := "No remote client info."
	peerInfo, ok := peer.FromContext(ctx)
	if ok {
		remote = peerInfo.Addr.String()
	}
	responseType := info.FullMethod
	var reqCount, respCount int64
	var reqSize, respSize int
	var reqContent string
	switch _resp := resp.(type) {
	case *pb.RangeResponse:
		_req, ok := req.(*pb.RangeRequest)
		if ok {
			reqCount = 0
			reqSize = proto.Size(_req)
			reqContent = _req.String()
		}
		if _resp != nil {
			respCount = _resp.GetCount()
			respSize = proto.Size(_resp)
		}
	case *pb.PutResponse:
		_req, ok := req.(*pb.PutRequest)
		if ok {
			reqCount = 1
			reqSize = proto.Size(_req)
			reqContent = pb.NewLoggablePutRequest(_req).String()
			// redact value field from request content, see PR #9821
		}
		if _resp != nil {
			respCount = 0
			respSize = proto.Size(_resp)
		}
	case *pb.DeleteRangeResponse:
		_req, ok := req.(*pb.DeleteRangeRequest)
		if ok {
			reqCount = 0
			reqSize = proto.Size(_req)
			reqContent = _req.String()
		}
		if _resp != nil {
			respCount = _resp.GetDeleted()
			respSize = proto.Size(_resp)
		}
	case *pb.TxnResponse:
		_req, ok := req.(*pb.TxnRequest)
		if ok && _resp != nil {
			if _resp.GetSucceeded() { // determine the 'actual' count and size of request based on success or failure
				reqCount = int64(len(_req.GetSuccess()))
				reqSize = 0
				for _, r := range _req.GetSuccess() {
					reqSize += proto.Size(r)
				}
			} else {
				reqCount = int64(len(_req.GetFailure()))
				reqSize = 0
				for _, r := range _req.GetFailure() {
					reqSize += proto.Size(r)
				}
			}
			reqContent = pb.NewLoggableTxnRequest(_req).String()
			// redact value field from request content, see PR #9821
		}
		if _resp != nil {
			respCount = 0
			respSize = proto.Size(_resp)
		}
	default:
		reqCount = -1
		reqSize = -1
		respCount = -1
		respSize = -1
	}

	if enabledDebugLevel {
		logGenericRequestStats(lg, startTime, duration, remote, responseType, reqCount, reqSize, respCount, respSize, reqContent)
	} else if expensiveRequest {
		logExpensiveRequestStats(lg, startTime, duration, remote, responseType, reqCount, reqSize, respCount, respSize, reqContent)
	}
}
````

`logUnaryRequestStats` 仅在 debug 日志启用或耗时超过 `warnLatency`（由 `WarningUnaryRequestDuration` 配置，默认 300ms）时工作。remote 从 `peer.FromContext` 取对端地址，缺省为固定文本；`responseType` 直接取 `info.FullMethod`。按响应类型统计请求/响应字段：`RangeResponse` 记录请求消息字节数与响应 `GetCount()`；`PutResponse` 的请求内容经 `pb.NewLoggablePutRequest(_req)` 生成以去掉 value（注释标注 PR #9821 脱敏）；`DeleteRangeResponse` 记录 `GetDeleted()`；`TxnResponse` 根据 `GetSucceeded()` 选择 success 或 failure 分支统计操作数与字节数，并用 `pb.NewLoggableTxnRequest(_req)` 脱敏；其它响应类型计数与大小记为 -1。debug 级别调用 `logGenericRequestStats`，否则调用 `logExpensiveRequestStats`。因此慢请求日志包含方法名、对端、耗时、请求/响应大小与脱敏后的请求文本；对 `Range` 与 `DeleteRange` 的请求文本并未经过专门的 Loggable 包装，键名仍可能出现在日志中。

### 3. Stream 拦截器：learner 仅允许 Snapshot 与 RequireLeader 可取消流

原文件 `server/etcdserver/api/v3rpc/interceptor.go` L216-254：
````
func newStreamInterceptor(s *etcdserver.EtcdServer) grpc.StreamServerInterceptor {
	smap := monitorLeader(s)

	return func(srv any, ss grpc.ServerStream, info *grpc.StreamServerInfo, handler grpc.StreamHandler) error {
		if !api.IsCapabilityEnabled(api.V3rpcCapability) {
			return rpctypes.ErrGRPCNotCapable
		}

		if s.IsMemberExist(s.MemberID()) && s.IsLearner() && info.FullMethod != snapshotMethod { // learner does not support stream RPC except Snapshot
			return rpctypes.ErrGRPCNotSupportedForLearner
		}

		md, ok := metadata.FromIncomingContext(ss.Context())
		if ok {
			ver, vs := "unknown", md.Get(rpctypes.MetadataClientAPIVersionKey)
			if len(vs) > 0 {
				ver = vs[0]
			}
			if !utf8.ValidString(ver) {
				return rpctypes.ErrGRPCInvalidClientAPIVersion
			}
			clientRequests.WithLabelValues("stream", ver).Inc()

			if ks := md[rpctypes.MetadataRequireLeaderKey]; len(ks) > 0 && ks[0] == rpctypes.MetadataHasLeader {
				if s.Leader() == types.ID(raft.None) {
					return rpctypes.ErrGRPCNoLeader
				}

				ctx := newCancellableContext(ss.Context())
				ss = serverStreamWithCtx{ctx: ctx, ServerStream: ss}

				smap.mu.Lock()
				smap.streams[ss] = struct{}{}
				smap.mu.Unlock()

				defer func() {
					smap.mu.Lock()
					delete(smap.streams, ss)
					smap.mu.Unlock()
````

`newStreamInterceptor` 先调用 `monitorLeader(s)` 拿到流集合。对每个流请求：能力门同样返回 `ErrGRPCNotCapable`；learner 只允许 `info.FullMethod == snapshotMethod`，其它流 RPC 返回 `ErrGRPCNotSupportedForLearner`；metadata 客户端版本校验与 `clientRequests.WithLabelValues("stream", ver).Inc()` 同 unary；若带 RequireLeader 头且当前无 leader，返回 `ErrGRPCNoLeader`；否则用 `newCancellableContext` 包装流上下文、把 `serverStreamWithCtx` 记录到 `streamsMap`，并在 defer 中从 map 删除该流并取消上下文（节选止于 L254，后续收尾行不在此区间）。该逻辑对 Watch、LeaseKeepAlive 等长连接生效：没有 RequireLeader 头的流不会进入可取消集合，只由客户端断开或服务端关闭结束。

### 4. Leader 监控：连续 3 个选举周期无 leader 才取消存量流

原文件 `server/etcdserver/api/v3rpc/interceptor.go` L315-354：
````
func monitorLeader(s *etcdserver.EtcdServer) *streamsMap {
	smap := &streamsMap{
		streams: make(map[grpc.ServerStream]struct{}),
	}

	s.GoAttach(func() {
		election := time.Duration(s.Cfg.TickMs) * time.Duration(s.Cfg.ElectionTicks) * time.Millisecond
		noLeaderCnt := 0

		for {
			select {
			case <-s.StoppingNotify():
				return
			case <-time.After(election):
				if s.Leader() == types.ID(raft.None) {
					noLeaderCnt++
				} else {
					noLeaderCnt = 0
				}

				// We are more conservative on canceling existing streams. Reconnecting streams
				// cost much more than just rejecting new requests. So we wait until the member
				// cannot find a leader for maxNoLeaderCnt election timeouts to cancel existing streams.
				if noLeaderCnt >= maxNoLeaderCnt {
					smap.mu.Lock()
					for ss := range smap.streams {
						if ssWithCtx, ok := ss.(serverStreamWithCtx); ok {
							ssWithCtx.ctx.Cancel(rpctypes.ErrGRPCNoLeader)
							<-ss.Context().Done()
						}
					}
					smap.streams = make(map[grpc.ServerStream]struct{})
					smap.mu.Unlock()
				}
			}
		}
	})

	return smap
}
````

`monitorLeader` 创建 `streamsMap` 并通过 `s.GoAttach` 启动后台 goroutine。每经过一个选举超时（`TickMs * ElectionTicks` 毫秒）检查 `s.Leader()`：为 `raft.None` 时 `noLeaderCnt` 递增，否则清零。注释说明设计取舍：重连流的代价远高于拒绝新请求，所以只有连续 `maxNoLeaderCnt`（3）个选举周期找不到 leader 才取消已有流。达到阈值后加锁遍历 `streams`，对 `serverStreamWithCtx` 调用 `ctx.Cancel(rpctypes.ErrGRPCNoLeader)` 并等待 `<-ss.Context().Done()`，随后清空 map；收到 `StoppingNotify()` 时 goroutine 返回。这意味着 leader 丢失时新流立即被拦截，而存量流有约 3 个 election timeout 的宽限窗口，检测上应把这两种 ErrGRPCNoLeader 分开观察。

## 二、KV、Watch 与 Lease 服务层

### 5. KV 服务结构、Range 与 RangeStream 的头部填充

原文件 `server/etcdserver/api/v3rpc/key.go` L31-60：
````
type kvServer struct {
	hdr header
	kv  etcdserver.RaftKV
	aa  *AuthAdmin
	// maxTxnOps is the max operations per txn.
	// e.g suppose maxTxnOps = 128.
	// Txn.Success can have at most 128 operations,
	// and Txn.Failure can have at most 128 operations.
	maxTxnOps uint
	// we want compile errors if new methods are added
	pb.UnsafeKVServer
}

func NewKVServer(s *etcdserver.EtcdServer) pb.KVServer {
	return &kvServer{hdr: newHeader(s), kv: s, aa: &AuthAdmin{s}, maxTxnOps: s.Cfg.MaxTxnOps}
}

func (s *kvServer) Range(ctx context.Context, r *pb.RangeRequest) (*pb.RangeResponse, error) {
	if err := checkRangeRequest(r); err != nil {
		return nil, err
	}

	resp, err := s.kv.Range(ctx, r)
	if err != nil {
		return nil, togRPCError(err)
	}

	s.hdr.fill(resp.Header)
	return resp, nil
}
````

`kvServer` 组合了 `header`、`etcdserver.RaftKV`、`AuthAdmin` 与 `maxTxnOps`，并嵌入 `pb.UnsafeKVServer` 以在新增方法时获得编译错误；`NewKVServer` 用 `s.Cfg.MaxTxnOps` 初始化它。`Range` 先执行 `checkRangeRequest`（空 key、非法排序选项等拒绝），再调用 `s.kv.Range`，错误经 `togRPCError` 转换，成功则用 `s.hdr.fill(resp.Header)` 填入集群 ID、成员 ID 与 Raft 任期等信息。紧跟的 `RangeStream`（L62-88，未在本节选内）对请求做 `checkRangeStreamRequest` 校验，并通过 `headerFillingRangeStream` 包装流：只在携带 Header 的分块上调用 `fillWithoutRevision`，注释特别说明 Revision 由 handler 固定为读修订号，避免缺失时被静默替换为实时存储修订号。

### 6. Range、Put、Delete 与 Txn 的请求合法性检查

原文件 `server/etcdserver/api/v3rpc/key.go` L153-231：
````
func checkRangeRequest(r *pb.RangeRequest) error {
	if len(r.Key) == 0 {
		return rpctypes.ErrGRPCEmptyKey
	}

	if _, ok := pb.RangeRequest_SortOrder_name[int32(r.SortOrder)]; !ok {
		return rpctypes.ErrGRPCInvalidSortOption
	}

	if _, ok := pb.RangeRequest_SortTarget_name[int32(r.SortTarget)]; !ok {
		return rpctypes.ErrGRPCInvalidSortOption
	}

	return nil
}

func checkRangeStreamRequest(r *pb.RangeRequest) error {
	if err := checkRangeRequest(r); err != nil {
		return err
	}
	if !txn.IsDefaultOrdering(r.SortTarget, r.SortOrder) {
		return status.Errorf(codes.Unimplemented, "RangeStream does not support custom sort orders")
	}
	if txn.HasRevisionFilters(r) {
		return status.Errorf(codes.Unimplemented, "RangeStream does not support revision filters")
	}
	return nil
}

func checkPutRequest(r *pb.PutRequest) error {
	if len(r.Key) == 0 {
		return rpctypes.ErrGRPCEmptyKey
	}
	if r.IgnoreValue && len(r.Value) != 0 {
		return rpctypes.ErrGRPCValueProvided
	}
	if r.IgnoreLease && r.Lease != 0 {
		return rpctypes.ErrGRPCLeaseProvided
	}
	return nil
}

func checkDeleteRequest(r *pb.DeleteRangeRequest) error {
	if len(r.Key) == 0 {
		return rpctypes.ErrGRPCEmptyKey
	}
	return nil
}

func checkTxnRequest(r *pb.TxnRequest, maxTxnOps int) error {
	opc := len(r.Compare)
	if opc < len(r.Success) {
		opc = len(r.Success)
	}
	if opc < len(r.Failure) {
		opc = len(r.Failure)
	}
	if opc > maxTxnOps {
		return rpctypes.ErrGRPCTooManyOps
	}

	for _, c := range r.Compare {
		if len(c.Key) == 0 {
			return rpctypes.ErrGRPCEmptyKey
		}
	}
	for _, u := range r.Success {
		if err := checkRequestOp(u, maxTxnOps-opc); err != nil {
			return err
		}
	}
	for _, u := range r.Failure {
		if err := checkRequestOp(u, maxTxnOps-opc); err != nil {
			return err
		}
	}

	return nil
}
````

本段包含五个校验函数。`checkRangeRequest` 拒绝空 key 与非法 `SortOrder`/`SortTarget`（`ErrGRPCEmptyKey`、`ErrGRPCInvalidSortOption`）；`checkRangeStreamRequest` 对带非默认排序或 min/max 修订过滤的流式 Range 返回 `codes.Unimplemented`；`checkPutRequest` 拒绝空 key、同时设置 `IgnoreValue` 与非空 `Value`（`ErrGRPCValueProvided`）、同时设置 `IgnoreLease` 与非零 `Lease`（`ErrGRPCLeaseProvided`）；`checkDeleteRequest` 拒绝空 key；`checkTxnRequest` 取 `len(Compare)`、`len(Success)`、`len(Failure)` 三者最大值与 `maxTxnOps` 比较，超过即 `ErrGRPCTooManyOps`；再检查每个 Compare 的 key 非空，并递归检查 Success、Failure 中的每个 `RequestOp`，传入剩余配额 `maxTxnOps-opc`。这些检查发生在进入 Raft 与应用层之前，是拒绝畸形请求的第一道门槛，错误码在响应中可见。

### 7. 事务区间冲突检查：重复 key、分支隔离与 put/delete 重叠

原文件 `server/etcdserver/api/v3rpc/key.go` L236-315：
````
func checkIntervals(reqs []*pb.RequestOp) (map[string]struct{}, adt.IntervalTree, error) {
	dels := adt.NewIntervalTree()

	// collect deletes from this level; build first to check lower level overlapped puts
	for _, req := range reqs {
		tv, ok := req.Request.(*pb.RequestOp_RequestDeleteRange)
		if !ok {
			continue
		}
		dreq := tv.RequestDeleteRange
		if dreq == nil {
			continue
		}
		var iv adt.Interval
		if len(dreq.RangeEnd) != 0 {
			iv = adt.NewStringAffineInterval(string(dreq.Key), string(dreq.RangeEnd))
		} else {
			iv = adt.NewStringAffinePoint(string(dreq.Key))
		}
		dels.Insert(iv, struct{}{})
	}

	// collect children puts/deletes
	puts := make(map[string]struct{})
	for _, req := range reqs {
		tv, ok := req.Request.(*pb.RequestOp_RequestTxn)
		if !ok {
			continue
		}
		putsThen, delsThen, err := checkIntervals(tv.RequestTxn.Success)
		if err != nil {
			return nil, dels, err
		}
		putsElse, delsElse, err := checkIntervals(tv.RequestTxn.Failure)
		if err != nil {
			return nil, dels, err
		}
		for k := range putsThen {
			if _, ok := puts[k]; ok {
				return nil, dels, rpctypes.ErrGRPCDuplicateKey
			}
			if dels.Intersects(adt.NewStringAffinePoint(k)) {
				return nil, dels, rpctypes.ErrGRPCDuplicateKey
			}
			puts[k] = struct{}{}
		}
		for k := range putsElse {
			if _, ok := puts[k]; ok {
				// if key is from putsThen, overlap is OK since
				// either then/else are mutually exclusive
				if _, isSafe := putsThen[k]; !isSafe {
					return nil, dels, rpctypes.ErrGRPCDuplicateKey
				}
			}
			if dels.Intersects(adt.NewStringAffinePoint(k)) {
				return nil, dels, rpctypes.ErrGRPCDuplicateKey
			}
			puts[k] = struct{}{}
		}
		dels.Union(delsThen, adt.NewStringAffineInterval("\x00", ""))
		dels.Union(delsElse, adt.NewStringAffineInterval("\x00", ""))
	}

	// collect and check this level's puts
	for _, req := range reqs {
		tv, ok := req.Request.(*pb.RequestOp_RequestPut)
		if !ok || tv.RequestPut == nil {
			continue
		}
		k := string(tv.RequestPut.Key)
		if _, ok := puts[k]; ok {
			return nil, dels, rpctypes.ErrGRPCDuplicateKey
		}
		if dels.Intersects(adt.NewStringAffinePoint(k)) {
			return nil, dels, rpctypes.ErrGRPCDuplicateKey
		}
		puts[k] = struct{}{}
	}
	return puts, dels, nil
}
````

`checkIntervals` 接收一个 `RequestOp` 列表，返回删除键集合 `dels`、已占用区间树与错误。函数用闭包 `checkInterval` 对每个请求的 key 区间（支持范围区间）执行 `intervalTree.Intersects`，命中已占用区间就返回 `ErrGRPCDuplicateKey`。遍历时处理了四类操作：Range 不占用写入区间；Put 检查 key 与删除区间冲突、把 put 区间加入树；DeleteRange 检查其区间是否与已有区间冲突，并把区间并入 `dels` 与树；嵌套 Txn 则分别递归检查 Success 与 Failure 两个分支，同一分支内共享占用集合，但两个分支之间互不冲突（注释指出两分支不会同时执行）。`Txn` 入口（L118-137）在 `checkTxnRequest` 之后对 `Success` 与 `Failure` 分别调用 `checkIntervals`，注释说明放在请求计数检查之后以避免二次方爆炸。重复 key 在进入 Raft 前即被拒绝，这是限制事务放大与写入冲突的重要边界。

### 8. Watch 服务构造：进度间隔下限与最大请求字节

原文件 `server/etcdserver/api/v3rpc/watch.go` L42-88：
````
const minWatchProgressInterval = 100 * time.Millisecond

type watchServer struct {
	lg *zap.Logger

	clusterID int64
	memberID  int64

	maxRequestBytes uint

	sg        apply.RaftStatusGetter
	watchable mvcc.WatchableKV
	ag        AuthGetter

	// we want compile errors if new methods are added
	pb.UnsafeWatchServer
}

// NewWatchServer returns a new watch server.
func NewWatchServer(s *etcdserver.EtcdServer) pb.WatchServer {
	srv := &watchServer{
		lg: s.Cfg.Logger,

		clusterID: int64(s.Cluster().ID()),
		memberID:  int64(s.MemberID()),

		maxRequestBytes: s.Cfg.MaxRequestBytesWithOverhead(),

		sg:        s,
		watchable: s.Watchable(),
		ag:        s,
	}
	if srv.lg == nil {
		srv.lg = zap.NewNop()
	}
	if s.Cfg.WatchProgressNotifyInterval > 0 {
		if s.Cfg.WatchProgressNotifyInterval < minWatchProgressInterval {
			srv.lg.Warn(
				"adjusting watch progress notify interval to minimum period",
				zap.Duration("min-watch-progress-notify-interval", minWatchProgressInterval),
			)
			s.Cfg.WatchProgressNotifyInterval = minWatchProgressInterval
		}
		SetProgressReportInterval(s.Cfg.WatchProgressNotifyInterval)
	}
	return srv
}
````

`minWatchProgressInterval = 100 * time.Millisecond` 是进度通知间隔的最小值。`watchServer` 保存 logger、集群与成员 ID、`maxRequestBytes`、Raft 状态读取器、`WatchableKV` 与 `AuthGetter`，并嵌入 `pb.UnsafeWatchServer`。`NewWatchServer` 用 `s.Cfg.MaxRequestBytesWithOverhead()` 作为单次 WatchResponse 的分片阈值；若配置的 `WatchProgressNotifyInterval` 大于 0 但小于 100ms，记录 warn `adjusting watch progress notify interval to minimum period` 并把配置改到 100ms，然后调用 `SetProgressReportInterval` 写入全局进度间隔。L90-117 的默认进度间隔为 10 分钟并加 1/10 随机抖动，避免大量 watcher 同时收到进度通知。这个上限与抖动策略直接决定 watcher 断线重连后进度语义的时间分辨率。

### 9. Watch 流启动：sendLoop、recvLoop 与取消映射

原文件 `server/etcdserver/api/v3rpc/watch.go` L163-210：
````
func (ws *watchServer) Watch(stream pb.Watch_WatchServer) (err error) {
	sws := serverWatchStream{
		lg: ws.lg,

		clusterID: ws.clusterID,
		memberID:  ws.memberID,

		maxRequestBytes: ws.maxRequestBytes,

		sg:        ws.sg,
		watchable: ws.watchable,
		ag:        ws.ag,

		gRPCStream:  stream,
		watchStream: ws.watchable.NewWatchStream(),
		// chan for sending control response like watcher created and canceled.
		ctrlStream: make(chan *pb.WatchResponse, ctrlStreamBufLen),

		progress: make(map[mvcc.WatchID]bool),
		prevKV:   make(map[mvcc.WatchID]bool),
		fragment: make(map[mvcc.WatchID]bool),

		closec: make(chan struct{}),
	}

	sws.wg.Add(1)
	go func() {
		sws.sendLoop()
		sws.wg.Done()
	}()

	errc := make(chan error, 1)
	// Ideally recvLoop would also use sws.wg to signal its completion
	// but when stream.Context().Done() is closed, the stream's recv
	// may continue to block since it uses a different context, leading to
	// deadlock when calling sws.close().
	go func() {
		if rerr := sws.recvLoop(); rerr != nil {
			if isClientCtxErr(stream.Context().Err(), rerr) {
				sws.lg.Debug("failed to receive watch request from gRPC stream", zap.Error(rerr))
			} else {
				sws.lg.Warn("failed to receive watch request from gRPC stream", zap.Error(rerr))
				streamFailures.WithLabelValues("receive", "watch").Inc()
			}
			errc <- rerr
		}
	}()

````

`watchServer.Watch` 构造 `serverWatchStream`：持有 gRPC 流、`watchable.NewWatchStream()`、容量为 `ctrlStreamBufLen`（16）的控制响应通道，以及 `progress`、`prevKV`、`fragment` 三张按 WatchID 索引的 map 与 `closec`。随后通过 `wg.Add(1)` 启动 `sendLoop` goroutine，并在另一个 goroutine 中执行 `recvLoop`；recv 错误若被 `isClientCtxErr` 判断为客户端上下文错误则以 debug 记录，否则记录 warn `failed to receive watch request from gRPC stream` 并递增 `streamFailures.WithLabelValues("receive", "watch")`，错误写入 `errc`。主 goroutine 在 `errc` 与 `stream.Context().Done()` 之间 select：若返回 `context.Canceled` 则映射为 `rpctypes.ErrGRPCWatchCanceled`，最后 `sws.close()` 并返回错误。本节选止于 L210，后续关于 select 收尾、状态竞争注释与取消映射的代码行未全部包含在摘录中（相关逻辑见 L212-235）。

### 10. watch_recv：权限失败映射为取消原因、区间归一化与过滤器

原文件 `server/etcdserver/api/v3rpc/watch.go` L249-330：
````
func (sws *serverWatchStream) recvLoop() error {
	for {
		req, err := sws.gRPCStream.Recv()
		if errors.Is(err, io.EOF) {
			return nil
		}
		if err != nil {
			return err
		}

		switch uv := req.RequestUnion.(type) {
		case *pb.WatchRequest_CreateRequest:
			if uv.CreateRequest == nil {
				break
			}

			creq := uv.CreateRequest
			if len(creq.Key) == 0 {
				// \x00 is the smallest key
				creq.Key = []byte{0}
			}
			if creq.StartRevision < 0 {
				wr := &pb.WatchResponse{
					Header:       sws.newResponseHeader(sws.watchStream.Rev()),
					WatchId:      clientv3.InvalidWatchID,
					Canceled:     true,
					Created:      true,
					CancelReason: rpctypes.ErrCompacted.Error(),
				}

				select {
				case sws.ctrlStream <- wr:
					continue
				case <-sws.closec:
					return nil
				}
			}

			err := sws.isWatchPermitted(creq)
			if err != nil {
				var cancelReason string
				switch {
				case errors.Is(err, auth.ErrInvalidAuthToken):
					cancelReason = rpctypes.ErrGRPCInvalidAuthToken.Error()
				case errors.Is(err, auth.ErrAuthOldRevision):
					cancelReason = rpctypes.ErrGRPCAuthOldRevision.Error()
				case errors.Is(err, auth.ErrUserEmpty):
					cancelReason = rpctypes.ErrGRPCUserEmpty.Error()
				default:
					if !errors.Is(err, auth.ErrPermissionDenied) {
						sws.lg.Error("unexpected error code", zap.Error(err))
					}
					cancelReason = rpctypes.ErrGRPCPermissionDenied.Error()
				}

				wr := &pb.WatchResponse{
					Header:       sws.newResponseHeader(sws.watchStream.Rev()),
					WatchId:      clientv3.InvalidWatchID,
					Canceled:     true,
					Created:      true,
					CancelReason: cancelReason,
				}

				select {
				case sws.ctrlStream <- wr:
					continue
				case <-sws.closec:
					return nil
				}
			}

			if len(creq.RangeEnd) == 0 {
				// force nil since watchstream.Watch distinguishes
				// between nil and []byte{} for single key / >=
				creq.RangeEnd = nil
			}
			if len(creq.RangeEnd) == 1 && creq.RangeEnd[0] == 0 {
				// support  >= key queries
				creq.RangeEnd = []byte{}
			}

			filters := FiltersFromRequest(creq)
````

`recvLoop` 循环 `Recv()`，EOF 返回 nil。创建 watcher 时：空 key 被改写为 `[]byte{0}`（最小 key）；`StartRevision < 0` 直接构造 `WatchResponse`，`WatchId=InvalidWatchID`、`Canceled=true`、`Created=true`、`CancelReason=ErrCompacted`，经 `ctrlStream` 发送后继续；接着调用 `isWatchPermitted`（内部对 AuthInfo 为空时用空 `AuthInfo{}` 并调用 `IsRangePermitted`），权限错误按类型映射成 `CancelReason`：无效令牌→`ErrGRPCInvalidAuthToken`、旧修订→`ErrGRPCAuthOldRevision`、空用户→`ErrGRPCUserEmpty`、其余（包括 `ErrPermissionDenied`）→`ErrGRPCPermissionDenied`，只有非 `ErrPermissionDenied` 的意外错误才记 error `unexpected error code`，同样以 `InvalidWatchID` + `Canceled=true` + `Created=true` 的响应通知客户端并继续。权限通过后，空 `RangeEnd` 被置为 nil（区分单 key 与 `>= key`），`RangeEnd == []byte{0}` 被改为 `[]byte{}` 以表示 `>= key`；再调用 `FiltersFromRequest` 计算 NOPUT/NODELETE 过滤器。权限失败不关闭整个流，而是以取消单个 watcher 的响应返回，检测上应关注“watch_id=-1 且同时 created/canceled”的响应模式。

### 11. sendLoop：压缩取消、pending 缓冲、分片决策与发送失败区分

原文件 `server/etcdserver/api/v3rpc/watch.go` L459-508：
````
			canceled := wresp.CompactRevision != 0
			wr := &pb.WatchResponse{
				Header:          sws.newResponseHeader(wresp.Revision),
				WatchId:         int64(wresp.WatchID),
				Events:          events,
				CompactRevision: wresp.CompactRevision,
				Canceled:        canceled,
			}

			// Progress notifications can have WatchID -1
			// if they announce on behalf of multiple watchers
			if wresp.WatchID != clientv3.InvalidWatchID {
				if _, okID := ids[wresp.WatchID]; !okID {
					// buffer if id not yet announced
					wrs := append(pending[wresp.WatchID], wr)
					pending[wresp.WatchID] = wrs
					continue
				}
			}

			mvcc.ReportEventReceived(len(evs))

			sws.mu.RLock()
			fragmented, ok := sws.fragment[wresp.WatchID]
			sws.mu.RUnlock()

			var serr error
			// gofail: var beforeSendWatchResponse struct{}
			if !fragmented && !ok {
				serr = sws.gRPCStream.Send(wr)
			} else {
				serr = sendFragments(wr, sws.maxRequestBytes, sws.gRPCStream.Send)
			}

			if serr != nil {
				if isClientCtxErr(sws.gRPCStream.Context().Err(), serr) {
					sws.lg.Debug("failed to send watch response to gRPC stream", zap.Error(serr))
				} else {
					sws.lg.Warn("failed to send watch response to gRPC stream", zap.Error(serr))
					streamFailures.WithLabelValues("send", "watch").Inc()
				}
				return
			}

			sws.mu.Lock()
			if len(evs) > 0 && sws.progress[wresp.WatchID] {
				// elide next progress update if sent a key update
				sws.progress[wresp.WatchID] = false
			}
			sws.mu.Unlock()
````

本段展示 `sendLoop` 构造事件响应的关键分支。`canceled := wresp.CompactRevision != 0` 决定响应是否带取消标志与 `CompactRevision`；若 `WatchID` 不是 `InvalidWatchID` 但尚未在 `ids` 中登记（创建响应还没发出），事件响应被追加到 `pending[WatchID]` 缓冲并 `continue`，避免客户端先收到数据后收到 created。随后上报 `mvcc.ReportEventReceived(len(evs))`，读取该 watcher 的 `fragment` 标志：未分片且 map 中无标记时直接 `gRPCStream.Send(wr)`，否则调用 `sendFragments(wr, sws.maxRequestBytes, ...)`。发送失败时用 `isClientCtxErr` 区分客户端断开（debug）与服务端/网络错误（warn `failed to send watch response to gRPC stream` 并递增 `streamFailures.WithLabelValues("send", "watch")`），然后退出循环；成功且响应含事件时清除 `progress[WatchID]` 以免重复进度通知（L503-508）。紧随其后记录 `watchSendLoopWatchStreamDuration` 与按事件数平均的 `watchSendLoopWatchStreamDurationPerEvent` 指标。

### 12. 创建事件判定与响应分片算法

原文件 `server/etcdserver/api/v3rpc/watch.go` L577-635：
````
func IsCreateEvent(e *mvccpb.Event) bool {
	return e.Type == mvccpb.Event_PUT && e.Kv.CreateRevision == e.Kv.ModRevision
}

func sendFragments(
	wr *pb.WatchResponse,
	maxRequestBytes uint,
	sendFunc func(*pb.WatchResponse) error,
) error {
	// no need to fragment if total request size is smaller
	// than max request limit or response contains only one event
	if uint(proto.Size(wr)) < maxRequestBytes || len(wr.Events) < 2 {
		return sendFunc(wr)
	}

	var idx int
	for {
		// Keep this explicit field copy in sync with pb.WatchResponse.
		// TestWatchResponseProtoFieldCount guards against missing new fields.
		//
		// Header is the same for all fragments from one response, so
		// it is safe to reuse. However, we cannot reuse wr itself.
		// sendFunc can enqueue the response and return immediately,
		// so the actual send may happen later. Reusing wr would let
		// mutations in the next loop iteration corrupt queued fragments.
		//
		// REF: https://github.com/grpc/grpc-go/issues/5857
		cur := &pb.WatchResponse{
			Header:          wr.Header,
			WatchId:         wr.WatchId,
			Created:         wr.Created,
			Canceled:        wr.Canceled,
			CompactRevision: wr.CompactRevision,
			CancelReason:    wr.CancelReason,
			Fragment:        true,
			Events:          make([]*mvccpb.Event, 0),
		}

		for _, ev := range wr.Events[idx:] {
			cur.Events = append(cur.Events, ev)
			if len(cur.Events) > 1 && uint(proto.Size(cur)) >= maxRequestBytes {
				cur.Events = cur.Events[:len(cur.Events)-1]
				break
			}
			idx++
		}
		if idx == len(wr.Events) {
			// last response has no more fragment
			cur.Fragment = false
		}
		if err := sendFunc(cur); err != nil {
			return err
		}
		if !cur.Fragment {
			break
		}
	}
	return nil
}
````

`IsCreateEvent` 的判定是事件类型为 `PUT` 且 `Kv.CreateRevision == Kv.ModRevision`，即首次创建 key 的事件。`sendFragments` 在两种情况下不拆片直接发送：`proto.Size(wr) < maxRequestBytes` 或事件数少于 2（`len(wr.Events) < 2`）。否则进入循环，逐片复制响应固定字段（Header 复用、WatchId、Created、Canceled、CompactRevision、CancelReason 均复制），`Fragment` 先置 true，`Events` 从空切片开始逐条追加；当当前分片事件数大于 1 且 `proto.Size(cur) >= maxRequestBytes` 时撤回最后一条并结束本片，保证每片至少一个事件且不超过阈值；若 `idx == len(wr.Events)` 说明已到末尾，把 `Fragment` 置 false；发送后若 `Fragment` 为 false 则结束循环。注释强调不能复用 `wr` 本身，因为 `sendFunc` 可能入队后立即返回，下一轮修改会破坏已入队分片（引用 grpc-go issue 5857）。这是大响应导致多条 WatchResponse 与 `fragment` 字段的直接来源。

### 13. Lease 流式保活：头部先填、找不到租约归零与失败分类

原文件 `server/etcdserver/api/v3rpc/lease.go` L62-158：
````
func (ls *LeaseServer) LeaseTimeToLive(ctx context.Context, rr *pb.LeaseTimeToLiveRequest) (*pb.LeaseTimeToLiveResponse, error) {
	resp, err := ls.le.LeaseTimeToLive(ctx, rr)
	if err != nil && !errors.Is(err, lease.ErrLeaseNotFound) {
		return nil, togRPCError(err)
	}
	if errors.Is(err, lease.ErrLeaseNotFound) {
		resp = &pb.LeaseTimeToLiveResponse{
			Header: &pb.ResponseHeader{},
			ID:     rr.ID,
			TTL:    -1,
		}
	}
	ls.hdr.fill(resp.Header)
	return resp, nil
}

func (ls *LeaseServer) LeaseLeases(ctx context.Context, rr *pb.LeaseLeasesRequest) (*pb.LeaseLeasesResponse, error) {
	resp, err := ls.le.LeaseLeases(ctx, rr)
	if err != nil && !errors.Is(err, lease.ErrLeaseNotFound) {
		return nil, togRPCError(err)
	}
	if errors.Is(err, lease.ErrLeaseNotFound) {
		resp = &pb.LeaseLeasesResponse{
			Header: &pb.ResponseHeader{},
			Leases: []*pb.LeaseStatus{},
		}
	}
	ls.hdr.fill(resp.Header)
	return resp, nil
}

func (ls *LeaseServer) LeaseKeepAlive(stream pb.Lease_LeaseKeepAliveServer) (err error) {
	errc := make(chan error, 1)
	go func() {
		errc <- ls.leaseKeepAlive(stream)
	}()
	select {
	case err = <-errc:
	case <-stream.Context().Done():
		// We end up here due to:
		// 1. Client cancellation
		// 2. Server cancellation: the client ctx is wrapped with WithRequireLeader,
		//		monitorLeader() detects no leader and thus cancels this stream with ErrGRPCNoLeader.
		// 3. Server cancellation: the server is shutting down.
		err = stream.Context().Err()
	}
	return err
}

func (ls *LeaseServer) leaseKeepAlive(stream pb.Lease_LeaseKeepAliveServer) error {
	for {
		req, err := stream.Recv()
		if errors.Is(err, io.EOF) {
			return nil
		}
		if err != nil {
			if isClientCtxErr(stream.Context().Err(), err) {
				ls.lg.Debug("failed to receive lease keepalive request from gRPC stream", zap.Error(err))
			} else {
				ls.lg.Warn("failed to receive lease keepalive request from gRPC stream", zap.Error(err))
				streamFailures.WithLabelValues("receive", "lease-keepalive").Inc()
			}
			return err
		}

		// Create header before we sent out the renew request.
		// This can make sure that the revision is strictly smaller or equal to
		// when the keepalive happened at the local server (when the local server is the leader)
		// or remote leader.
		// Without this, a lease might be revoked at rev 3 but client can see the keepalive succeeded
		// at rev 4.
		resp := &pb.LeaseKeepAliveResponse{ID: req.ID, Header: &pb.ResponseHeader{}}
		ls.hdr.fill(resp.Header)

		ttl, err := ls.le.LeaseRenew(stream.Context(), lease.LeaseID(req.ID))
		if errors.Is(err, lease.ErrLeaseNotFound) {
			err = nil
			ttl = 0
		}

		if err != nil {
			return togRPCError(err)
		}

		resp.TTL = ttl
		err = stream.Send(resp)
		if err != nil {
			if isClientCtxErr(stream.Context().Err(), err) {
				ls.lg.Debug("failed to send lease keepalive response to gRPC stream", zap.Error(err))
			} else {
				ls.lg.Warn("failed to send lease keepalive response to gRPC stream", zap.Error(err))
				streamFailures.WithLabelValues("send", "lease-keepalive").Inc()
			}
			return err
		}
	}
}
````

本段覆盖 `LeaseTimeToLive`、`LeaseLeases`、`LeaseKeepAlive` 与 `leaseKeepAlive`。前两者在 `le.LeaseTimeToLive`/`LeaseLeases` 返回 `lease.ErrLeaseNotFound` 时不报错，而是构造空响应：TimeToLive 返回 `TTL=-1` 与请求 ID，Leases 返回空列表，随后填充 header。`LeaseKeepAlive` 把实际处理放到 goroutine，主协程在结果通道与 `stream.Context().Done()` 之间 select；注释列出三种上下文结束来源：客户端取消、服务端 RequireLeader + monitorLeader 取消（ErrGRPCNoLeader）、服务端关闭。`leaseKeepAlive` 循环 `Recv`：EOF 返回 nil；接收失败按 `isClientCtxErr` 区分 debug/warn，并在 warn 时递增 `streamFailures.WithLabelValues("receive", "lease-keepalive")`；对每个请求先构造响应并填充 Header（注释说明这样可保证响应 header 修订号不晚于最近一次本地/远端续约，避免在续约成功后看到已删除租约），再调用 `LeaseRenew`；`ErrLeaseNotFound` 被转换为 `err=nil`、`ttl=0` 并正常回复，其它错误经 `togRPCError` 返回；发送失败同样区分 debug/warn 并递增 `streamFailures.WithLabelValues("send", "lease-keepalive")`。因此租约不存在时 keepalive 流收到 TTL 0 而非错误终止。

## 三、apply 链路、事务、成员变更与降级

### 14. Apply 层级、告警恢复包装与 dispatch 的观测框架

原文件 `server/etcdserver/apply/uber_applier.go` L61-128：
````
func newApplierV3(opts ApplierOptions) applierV3 {
	applierBackend := newApplierV3Backend(opts)
	return newAuthApplierV3(
		opts.AuthStore,
		newQuotaApplierV3(opts.Logger, opts.QuotaBackendBytesCfg, opts.Backend, applierBackend),
		opts.Lessor,
	)
}

func (a *uberApplier) restoreAlarms() {
	noSpaceAlarms := len(a.alarmStore.Get(pb.AlarmType_NOSPACE)) > 0
	corruptAlarms := len(a.alarmStore.Get(pb.AlarmType_CORRUPT)) > 0
	a.applyV3 = a.applyV3base
	if noSpaceAlarms {
		a.applyV3 = newApplierV3Capped(a.applyV3)
	}
	if corruptAlarms {
		a.applyV3 = newApplierV3Corrupt(a.applyV3)
	}
}

func (a *uberApplier) Apply(r *InternalRaftRequestWrapper, shouldApplyV3 membership.ShouldApplyV3) *Result {
	// We first execute chain of Apply() calls down the hierarchy:
	// (i.e. CorruptApplier -> CappedApplier -> Auth -> Quota -> Backend),
	// then dispatch() unpacks the request to a specific method (like Put),
	// that gets executed down the hierarchy again:
	// i.e. CorruptApplier.Put(CappedApplier.Put(...(BackendApplier.Put(...)))).
	return a.applyV3.Apply(r, shouldApplyV3, a.dispatch)
}

// dispatch translates the request (r) into appropriate call (like Put) on
// the underlying applyV3 object.
func (a *uberApplier) dispatch(r *InternalRaftRequestWrapper, shouldApplyV3 membership.ShouldApplyV3) *Result {
	op := "unknown"
	ar := &Result{}
	defer func(start time.Time) {
		success := ar.Err == nil || errors.Is(ar.Err, mvcc.ErrCompacted)
		txn.ApplySecObserve("v3", op, success, time.Since(start))
		txn.WarnOfExpensiveRequest(a.lg, a.warningApplyDuration, start, &pb.InternalRaftStringer{Request: r.InternalRaftRequest}, ar.Resp, ar.Err)
		if !success {
			txn.WarnOfFailedRequest(a.lg, start, &pb.InternalRaftStringer{Request: r.InternalRaftRequest}, ar.Resp, ar.Err)
		}
	}(time.Now())

	switch {
	case r.ClusterVersionSet != nil:
		op = "ClusterVersionSet" // Implemented in 3.5.x
		a.applyV3.ClusterVersionSet(r.ClusterVersionSet, shouldApplyV3)
		return ar
	case r.ClusterMemberAttrSet != nil:
		op = "ClusterMemberAttrSet" // Implemented in 3.5.x
		a.applyV3.ClusterMemberAttrSet(r.ClusterMemberAttrSet, shouldApplyV3)
		return ar
	case r.DowngradeInfoSet != nil:
		op = "DowngradeInfoSet" // Implemented in 3.5.x
		a.applyV3.DowngradeInfoSet(r.DowngradeInfoSet, shouldApplyV3)
		return ar
	case r.DowngradeVersionTest != nil:
		op = "DowngradeVersionTest" // Implemented in 3.6 for test only
		// do nothing, we are just to ensure etcdserver don't panic in case
		// users(test cases) intentionally inject DowngradeVersionTestRequest
		// into the WAL files.
		return ar
	default:
	}
	if !shouldApplyV3 {
		return nil
	}
````

`newApplierV3` 按 `Auth(Quota(Backend))` 顺序包装：Backend 先被 `newQuotaApplierV3` 包裹，再被 `newAuthApplierV3` 包裹。`restoreAlarms` 读取 `AlarmType_NOSPACE` 与 `AlarmType_CORRUPT` 告警：先把 `applyV3` 重置为 `applyV3base`，存在 NOSPACE 就包一层 CappedApplier，存在 CORRUPT 再包一层 CorruptApplier。`Apply` 的注释说明两层执行结构：先沿 `CorruptApplier -> CappedApplier -> Auth -> Quota -> Backend` 链执行 Apply，再由最底层 dispatch 把请求解包到具体方法并再次沿链执行（例如 Put）。`dispatch` 的 defer 计算成功判据 `ar.Err == nil || errors.Is(ar.Err, mvcc.ErrCompacted)`，调用 `txn.ApplySecObserve("v3", op, success, 耗时)`、`txn.WarnOfExpensiveRequest`，失败时再调用 `txn.WarnOfFailedRequest`，并传入 `pb.InternalRaftStringer` 作为请求文本。特殊分支先处理 `ClusterVersionSet`、`ClusterMemberAttrSet`、`DowngradeInfoSet`（即使 shouldApplyV3 为假也执行）与仅测试用的 `DowngradeVersionTest`（空操作，避免 WAL 中出现该请求时 panic）；之后若 `!shouldApplyV3` 直接返回 nil。

### 15. dispatch 主分派：全部内部请求类型与未实现 panic

原文件 `server/etcdserver/apply/uber_applier.go` L130-212：
````
	switch {
	case r.Range != nil:
		op = "Range"
		ar.Resp, ar.Trace, ar.Err = a.applyV3.Range(r.Range)
	case r.Put != nil:
		op = "Put"
		ar.Resp, ar.Trace, ar.Err = a.applyV3.Put(r.Put)
	case r.DeleteRange != nil:
		op = "DeleteRange"
		ar.Resp, ar.Trace, ar.Err = a.applyV3.DeleteRange(r.DeleteRange)
	case r.Txn != nil:
		op = "Txn"
		ar.Resp, ar.Trace, ar.Err = a.applyV3.Txn(r.Txn, r.SkipRangeExecution)
	case r.Compaction != nil:
		op = "Compaction"
		ar.Resp, ar.Physc, ar.Trace, ar.Err = a.applyV3.Compaction(r.Compaction)
	case r.LeaseGrant != nil:
		op = "LeaseGrant"
		ar.Resp, ar.Err = a.applyV3.LeaseGrant(r.LeaseGrant)
	case r.LeaseRevoke != nil:
		op = "LeaseRevoke"
		ar.Resp, ar.Err = a.applyV3.LeaseRevoke(r.LeaseRevoke)
	case r.LeaseCheckpoint != nil:
		op = "LeaseCheckpoint"
		ar.Resp, ar.Err = a.applyV3.LeaseCheckpoint(r.LeaseCheckpoint)
	case r.Alarm != nil:
		op = "Alarm"
		ar.Resp, ar.Err = a.Alarm(r.Alarm)
	case r.Authenticate != nil:
		op = "Authenticate"
		ar.Resp, ar.Err = a.applyV3.Authenticate(r.Authenticate)
	case r.AuthEnable != nil:
		op = "AuthEnable"
		ar.Resp, ar.Err = a.applyV3.AuthEnable()
	case r.AuthDisable != nil:
		op = "AuthDisable"
		ar.Resp, ar.Err = a.applyV3.AuthDisable()
	case r.AuthStatus != nil:
		ar.Resp, ar.Err = a.applyV3.AuthStatus()
	case r.AuthUserAdd != nil:
		op = "AuthUserAdd"
		ar.Resp, ar.Err = a.applyV3.UserAdd(r.AuthUserAdd)
	case r.AuthUserDelete != nil:
		op = "AuthUserDelete"
		ar.Resp, ar.Err = a.applyV3.UserDelete(r.AuthUserDelete)
	case r.AuthUserChangePassword != nil:
		op = "AuthUserChangePassword"
		ar.Resp, ar.Err = a.applyV3.UserChangePassword(r.AuthUserChangePassword)
	case r.AuthUserGrantRole != nil:
		op = "AuthUserGrantRole"
		ar.Resp, ar.Err = a.applyV3.UserGrantRole(r.AuthUserGrantRole)
	case r.AuthUserGet != nil:
		op = "AuthUserGet"
		ar.Resp, ar.Err = a.applyV3.UserGet(r.AuthUserGet)
	case r.AuthUserRevokeRole != nil:
		op = "AuthUserRevokeRole"
		ar.Resp, ar.Err = a.applyV3.UserRevokeRole(r.AuthUserRevokeRole)
	case r.AuthRoleAdd != nil:
		op = "AuthRoleAdd"
		ar.Resp, ar.Err = a.applyV3.RoleAdd(r.AuthRoleAdd)
	case r.AuthRoleGrantPermission != nil:
		op = "AuthRoleGrantPermission"
		ar.Resp, ar.Err = a.applyV3.RoleGrantPermission(r.AuthRoleGrantPermission)
	case r.AuthRoleGet != nil:
		op = "AuthRoleGet"
		ar.Resp, ar.Err = a.applyV3.RoleGet(r.AuthRoleGet)
	case r.AuthRoleRevokePermission != nil:
		op = "AuthRoleRevokePermission"
		ar.Resp, ar.Err = a.applyV3.RoleRevokePermission(r.AuthRoleRevokePermission)
	case r.AuthRoleDelete != nil:
		op = "AuthRoleDelete"
		ar.Resp, ar.Err = a.applyV3.RoleDelete(r.AuthRoleDelete)
	case r.AuthUserList != nil:
		op = "AuthUserList"
		ar.Resp, ar.Err = a.applyV3.UserList(r.AuthUserList)
	case r.AuthRoleList != nil:
		op = "AuthRoleList"
		ar.Resp, ar.Err = a.applyV3.RoleList(r.AuthRoleList)
	default:
		a.lg.Panic("not implemented apply", zap.Stringer("raft-request", r))
	}
	return ar
}
````

主 switch 按 `InternalRaftRequest` 字段分派并设置 `op` 名：`Range`、`Put`、`DeleteRange`、`Txn`（带 `r.SkipRangeExecution`）、`Compaction`（同时返回物理删除通道 `Physc`）、`LeaseGrant`、`LeaseRevoke`、`LeaseCheckpoint`、`Alarm`（调用 `a.Alarm` 特殊方法）、`Authenticate`、`AuthEnable`、`AuthDisable`、`AuthStatus`、`AuthUserAdd`、`AuthUserDelete`、`AuthUserChangePassword`、`AuthUserGrantRole`、`AuthUserGet`、`AuthUserRevokeRole`、`AuthRoleAdd`、`AuthRoleGrantPermission`、`AuthRoleGet`、`AuthRoleRevokePermission`、`AuthRoleDelete`、`AuthUserList`、`AuthRoleList`。注意 `AuthStatus` 分支（L167-168）没有给 `op` 赋值，因此该次观测的 op 会保持为 `"unknown"`，这是指标聚合时的一个小细节。未知请求类型落入 default，触发 `a.lg.Panic("not implemented apply", ...)`，即日志复制中出现无法识别的内部请求会导致进程崩溃而不是被忽略。

### 16. Txn 主函数：只读/写模式选择、顺序与响应修订号

原文件 `server/etcdserver/txn/txn.go` L32-79：
````
func Txn(ctx context.Context, lg *zap.Logger, rt *pb.TxnRequest, txnModeWriteWithSharedBuffer bool, kv mvcc.KV, lessor lease.Lessor, skipRangeExecution bool) (txnResp *pb.TxnResponse, trace *traceutil.Trace, err error) {
	ctx, trace = traceutil.EnsureTrace(ctx, lg, "transaction")
	isWrite := !IsTxnReadonly(rt)
	// When the transaction contains write operations, we use ReadTx instead of
	// ConcurrentReadTx to avoid extra overhead of copying buffer.
	var mode mvcc.ReadTxMode
	if isWrite && txnModeWriteWithSharedBuffer /*a.s.Cfg.ServerFeatureGate.Enabled(features.TxnModeWriteWithSharedBuffer)*/ {
		mode = mvcc.SharedBufReadTxMode
	} else {
		mode = mvcc.ConcurrentReadTxMode
	}
	txnRead := kv.Read(mode, trace)
	var txnPath []bool
	trace.StepWithFunction(
		func() {
			txnPath = compareToPath(txnRead, rt)
		},
		"compare",
	)
	if isWrite {
		trace.AddField(traceutil.Field{Key: "read_only", Value: false})
	}
	_, err = checkTxn(trace, txnRead, rt, lessor, txnPath)
	if err != nil {
		txnRead.End()
		return nil, nil, err
	}
	trace.Step("check requests")
	// When executing mutable txnWrite ops, etcd must hold the txnWrite lock so
	// readers do not see any intermediate results. Since writes are
	// serialized on the raft loop, the revision in the read view will
	// be the revision of the write txnWrite.
	var txnWrite mvcc.TxnWrite
	if isWrite {
		txnRead.End()
		txnWrite = kv.Write(trace)
	} else {
		txnWrite = mvcc.NewReadOnlyTxnWrite(txnRead)
	}
	txnResp, err = txn(ctx, lg, txnWrite, rt, isWrite, txnPath, skipRangeExecution)
	txnWrite.End()

	trace.AddField(
		traceutil.Field{Key: "number_of_response", Value: len(txnResp.Responses)},
		traceutil.Field{Key: "response_revision", Value: txnResp.Header.Revision},
	)
	return txnResp, trace, err
}
````

`Txn` 先确保 trace，再以 `IsTxnReadonly(rt)` 取反判断是否写事务。读视图模式的选择：写事务且 `txnModeWriteWithSharedBuffer` 为真时用 `mvcc.SharedBufReadTxMode`，否则用 `ConcurrentReadTxMode`（注释说明写事务用 ReadTx 以避免复制缓冲区开销）。创建读事务后通过 `compareToPath` 计算路径（trace 步骤 `compare`），写事务在 trace 加 `read_only=false` 字段；随后 `checkTxn` 按该路径检查请求，失败时结束读事务并返回错误。通过后，写事务必须结束读视图并取得 `kv.Write(trace)`，注释强调写操作在 Raft 循环串行执行，因此读视图的修订号就是写事务的修订号；只读事务用 `mvcc.NewReadOnlyTxnWrite(txnRead)` 包装。最后调用 `txn(...)` 执行并 `End()`，trace 记录响应数量与 `response_revision`。这一顺序把 Compare 读取、权限/请求检查与写入锁边界清晰分开。

### 17. executeTxn：按路径分支执行 Range、Put、DeleteRange 与嵌套 Txn

原文件 `server/etcdserver/txn/txn.go` L135-199：
````
func executeTxn(ctx context.Context, lg *zap.Logger, txnWrite mvcc.TxnWrite, rt *pb.TxnRequest, txnPath []bool, tresp *pb.TxnResponse, skipRangeExecution bool) (txns int, err error) {
	trace := traceutil.Get(ctx)
	reqs := rt.Success
	if !txnPath[0] {
		reqs = rt.Failure
	}

	for i, req := range reqs {
		respi := tresp.Responses[i].Response
		switch tv := req.Request.(type) {
		case *pb.RequestOp_RequestRange:
			trace.StartSubTrace(
				traceutil.Field{Key: "req_type", Value: "range"},
				traceutil.Field{Key: "range_begin", Value: string(tv.RequestRange.Key)},
				traceutil.Field{Key: "range_end", Value: string(tv.RequestRange.RangeEnd)})
			var resp *pb.RangeResponse
			if skipRangeExecution {
				rev := txnWrite.Rev()
				if len(txnWrite.Changes()) > 0 {
					rev++
				}
				resp = &pb.RangeResponse{
					Header: &pb.ResponseHeader{Revision: rev},
				}
			} else {
				resp, err = executeRange(ctx, lg, txnWrite, tv.RequestRange, true)
				if err != nil {
					return 0, fmt.Errorf("applyTxn: failed Range: %w", err)
				}
			}
			respi.(*pb.ResponseOp_ResponseRange).ResponseRange = resp
			trace.StopSubTrace()
		case *pb.RequestOp_RequestPut:
			trace.StartSubTrace(
				traceutil.Field{Key: "req_type", Value: "put"},
				traceutil.Field{Key: "key", Value: string(tv.RequestPut.Key)},
				traceutil.Field{Key: "req_size", Value: proto.Size(tv.RequestPut)})
			prevKV, err := getPrevKV(trace, txnWrite, tv.RequestPut)
			if err != nil {
				return 0, fmt.Errorf("applyTxn: failed to get prevKV on put: %w", err)
			}
			resp := put(ctx, txnWrite, tv.RequestPut, prevKV)
			respi.(*pb.ResponseOp_ResponsePut).ResponsePut = resp
			trace.StopSubTrace()
		case *pb.RequestOp_RequestDeleteRange:
			resp, err := deleteRange(ctx, txnWrite, tv.RequestDeleteRange)
			if err != nil {
				return 0, fmt.Errorf("applyTxn: failed DeleteRange: %w", err)
			}
			respi.(*pb.ResponseOp_ResponseDeleteRange).ResponseDeleteRange = resp
		case *pb.RequestOp_RequestTxn:
			resp := respi.(*pb.ResponseOp_ResponseTxn).ResponseTxn
			applyTxns, err := executeTxn(ctx, lg, txnWrite, tv.RequestTxn, txnPath[1:], resp, skipRangeExecution)
			if err != nil {
				// don't wrap the error. It's a recursive call and err should be already wrapped
				return 0, err
			}
			txns += applyTxns + 1
			txnPath = txnPath[applyTxns+1:]
		default:
			// empty union
		}
	}
	return txns, nil
}
````

`executeTxn` 根据 `txnPath[0]` 选择 `rt.Success` 或 `rt.Failure`，逐项填充 `tresp.Responses[i].Response`：`RequestRange` 会开启子 trace（记录 range_begin 与 range_end），当 `skipRangeExecution` 为真时只构造带修订号的空 `RangeResponse`（用于不重复读取的优化），否则调用 `executeRange`；`RequestPut` 先 `getPrevKV` 再执行 `put`；`RequestDeleteRange` 调用 `deleteRange`；`RequestTxn` 递归调用自身，传递 `txnPath[1:]`，累加 `txns` 并截断路径。default 分支注释为空 union，不做任何事。返回的 `txns` 计数让上层在嵌套路径中前进正确的步数。由于请求在进入前已经由 `checkTxn` 按成功/失败路径验证，execute 阶段若仍失败会按错误类型决定只读记 error 或写事务 panic（见 L81-102）。

### 18. 单条 Compare 的求值：数值比较与 VALUE 字节比较

原文件 `server/etcdserver/txn/txn.go` L294-336：
````
func compareKV(c *pb.Compare, ckv *mvccpb.KeyValue) bool {
	var result int
	rev := int64(0)
	switch c.Target {
	case pb.Compare_VALUE:
		var v []byte
		if tv, _ := c.TargetUnion.(*pb.Compare_Value); tv != nil {
			v = tv.Value
		}
		result = bytes.Compare(ckv.Value, v)
	case pb.Compare_CREATE:
		if tv, _ := c.TargetUnion.(*pb.Compare_CreateRevision); tv != nil {
			rev = tv.CreateRevision
		}
		result = compareInt64(ckv.CreateRevision, rev)
	case pb.Compare_MOD:
		if tv, _ := c.TargetUnion.(*pb.Compare_ModRevision); tv != nil {
			rev = tv.ModRevision
		}
		result = compareInt64(ckv.ModRevision, rev)
	case pb.Compare_VERSION:
		if tv, _ := c.TargetUnion.(*pb.Compare_Version); tv != nil {
			rev = tv.Version
		}
		result = compareInt64(ckv.Version, rev)
	case pb.Compare_LEASE:
		if tv, _ := c.TargetUnion.(*pb.Compare_Lease); tv != nil {
			rev = tv.Lease
		}
		result = compareInt64(ckv.Lease, rev)
	}
	switch c.Result {
	case pb.Compare_EQUAL:
		return result == 0
	case pb.Compare_NOT_EQUAL:
		return result != 0
	case pb.Compare_GREATER:
		return result > 0
	case pb.Compare_LESS:
		return result < 0
	}
	return true
}
````

`compareKV` 用取得的当前 `KeyValue` 对 `pb.Compare` 求值。`Target` 为 `VERSION`、`CREATE`、`MOD`、`LEASE` 时，取对应的 int64 字段（`Version`、`CreateRevision`、`ModRevision`、`Lease`），先通过 `compareInt64(a, b)` 得到 -1/0/1 结果并与 `c.Result`（`EQUAL`、`GREATER`、`LESS`）比较；`NOT_EQUAL` 则直接要求比较结果非 0。`VALUE` 目标使用 `bytes.Compare` 对结果值与 `ckv.Value` 做字节序比较。若 Compare 指定的 key 不存在（ckv 为 nil），由上层 `applyCompare` 构造空键的键值对再进入本函数，因此数值目标的基准值均为 0、VALUE 目标的基准值为空。`applyCompare` 与 `applyCompares`（L241-292，其中含上游禁用词行，不在本节选内）还负责按 `range_end` 遍历区间内所有 key 并对结果取逻辑组合；`compareKV` 里的 default 分支会 panic，未知目标不会静默通过。

### 19. 成员变更合法性：从已移除 ID、learner 提升到 PeerURL 冲突

原文件 `server/etcdserver/api/membership/cluster.go` L306-389：
````
func (c *RaftCluster) ValidateConfigurationChange(cc *raftpb.ConfChange, shouldApplyV3 ShouldApplyV3) error {
	if !shouldApplyV3 {
		return nil
	}

	membersMap, removedMap := c.be.MustReadMembersFromBackend()

	id := types.ID(cc.GetNodeId())
	if removedMap[id] {
		return ErrIDRemoved
	}
	switch cc.GetType() {
	case raftpb.ConfChangeAddNode, raftpb.ConfChangeAddLearnerNode:
		confChangeContext := new(ConfigChangeContext)
		if err := json.Unmarshal(cc.Context, confChangeContext); err != nil {
			c.lg.Panic("failed to unmarshal confChangeContext", zap.Error(err))
		}

		if confChangeContext.IsPromote { // promoting a learner member to voting member
			if membersMap[id] == nil {
				return ErrIDNotFound
			}
			if !membersMap[id].IsLearner {
				return ErrMemberNotLearner
			}
		} else { // adding a new member
			if membersMap[id] != nil {
				return ErrIDExists
			}

			var members []*Member
			urls := make(map[string]bool)
			for _, m := range membersMap {
				members = append(members, m)
				for _, u := range m.PeerURLs {
					urls[u] = true
				}
			}
			for _, u := range confChangeContext.Member.PeerURLs {
				if urls[u] {
					return ErrPeerURLexists
				}
			}

			if confChangeContext.Member.RaftAttributes.IsLearner && cc.GetType() == raftpb.ConfChangeAddLearnerNode { // the new member is a learner
				scaleUpLearners := true
				if err := ValidateMaxLearnerConfig(c.maxLearners, members, scaleUpLearners); err != nil {
					return err
				}
			}
		}
	case raftpb.ConfChangeRemoveNode:
		if membersMap[id] == nil {
			return ErrIDNotFound
		}

	case raftpb.ConfChangeUpdateNode:
		if membersMap[id] == nil {
			return ErrIDNotFound
		}
		urls := make(map[string]bool)
		for _, m := range membersMap {
			if m.ID == id {
				continue
			}
			for _, u := range m.PeerURLs {
				urls[u] = true
			}
		}
		m := new(Member)
		if err := json.Unmarshal(cc.Context, m); err != nil {
			c.lg.Panic("failed to unmarshal member", zap.Error(err))
		}
		for _, u := range m.PeerURLs {
			if urls[u] {
				return ErrPeerURLexists
			}
		}

	default:
		c.lg.Panic("unknown ConfChange type", zap.String("type", cc.GetType().String()))
	}
	return nil
}
````

`ValidateConfigurationChange` 在 `shouldApplyV3` 为假时直接返回 nil（回放旧日志，不做新变更校验）。否则读取 `MustReadMembersFromBackend` 得到的成员与已移除 ID 映射：若待操作 ID 已在 removedMap 中返回 `ErrIDRemoved`。按 ConfChange 类型分支：`ConfChangeAddNode` 与 `ConfChangeAddLearnerNode` 先反序列化 `ConfigChangeContext`（失败 panic）：若 `IsPromote` 为真，成员必须存在（否则 `ErrIDNotFound`）且为 learner（否则 `ErrMemberNotLearner`）；否则视为新增成员，ID 已存在返回 `ErrIDExists`，PeerURL 与现有成员冲突返回 `ErrPeerURLexists`，新成员为 learner 且 ConfChange 类型为 AddLearnerNode 时调用 `ValidateMaxLearnerConfig(maxLearners, members, true)` 检查上限。`ConfChangeRemoveNode` 要求成员存在；`ConfChangeUpdateNode` 要求成员存在且新 PeerURL 不与其它成员冲突；default 对未知 ConfChange 类型 panic。每个分支都以 `Err*` 返回或 nil，调用方据此拒绝非法成员变更。

### 20. 集群版本写入：日志、降级校验、后端保存与指标

原文件 `server/etcdserver/api/membership/cluster.go` L589-624：
````
func (c *RaftCluster) SetVersion(ver *semver.Version, onSet func(*zap.Logger, *semver.Version), shouldApplyV3 ShouldApplyV3) {
	c.Lock()
	defer c.Unlock()
	if c.version != nil {
		c.lg.Info(
			"updated cluster version",
			zap.String("cluster-id", c.cid.String()),
			zap.String("local-member-id", c.localID.String()),
			zap.String("from", version.Cluster(c.version.String())),
			zap.String("to", version.Cluster(ver.String())),
		)
	} else {
		c.lg.Info(
			"set initial cluster version",
			zap.String("cluster-id", c.cid.String()),
			zap.String("local-member-id", c.localID.String()),
			zap.String("cluster-version", version.Cluster(ver.String())),
		)
	}
	oldVer := c.version
	c.version = ver
	sv := semver.Must(semver.NewVersion(version.Version))
	serverversion.MustDetectDowngrade(c.lg, sv, c.version)

	if shouldApplyV3 {
		c.be.MustSaveClusterVersionToBackend(ver)
	}
	if oldVer != nil {
		ClusterVersionMetrics.With(prometheus.Labels{"cluster_version": version.Cluster(oldVer.String())}).Set(0)
	}
	ClusterVersionMetrics.With(prometheus.Labels{"cluster_version": version.Cluster(ver.String())}).Set(1)
	if c.versionChanged != nil {
		c.versionChanged.Notify()
	}
	onSet(c.lg, ver)
}
````

`SetVersion` 在集群锁下执行：如果此前已有版本，记录 `updated cluster version`（带 cluster-id、local-member-id、旧版本与新版本）；否则记录 `set initial cluster version`。随后保存 `c.version = ver`，并用 `version.Version`（当前二进制版本）调用 `serverversion.MustDetectDowngrade(c.lg, sv, c.version)` 做降级一致性检测。`shouldApplyV3` 为真时调用 `c.be.MustSaveClusterVersionToBackend(ver)` 把集群版本写入后端。之后更新 `ClusterVersionMetrics`：旧版本标签对应指标置 0，新版本标签置 1；若有 `versionChanged` 通知器则 `Notify()`，最后调用 `onSet(c.lg, ver)`。这段代码把集群版本变更的日志、持久化、Prometheus 指标与内部通知串在一起，`updated cluster version` 与 `set initial cluster version` 是判断版本变化的直接日志线索。

### 21. 成员增删提升的 quorum 就绪校验

原文件 `server/etcdserver/api/membership/cluster.go` L626-713：
````
func (c *RaftCluster) IsReadyToAddVotingMember() bool {
	nmembers := 1
	nstarted := 0

	for _, member := range c.VotingMembers() {
		if member.IsStarted() {
			nstarted++
		}
		nmembers++
	}

	if nstarted == 1 && nmembers == 2 {
		// a case of adding a new node to 1-member cluster for restoring cluster data
		// https://github.com/etcd-io/website/blob/main/content/docs/v2/admin_guide.md#restoring-the-cluster
		c.lg.Debug("number of started member is 1; can accept add member request")
		return true
	}

	nquorum := nmembers/2 + 1
	if nstarted < nquorum {
		c.lg.Warn(
			"rejecting member add; started member will be less than quorum",
			zap.Int("number-of-started-member", nstarted),
			zap.Int("quorum", nquorum),
			zap.String("cluster-id", c.cid.String()),
			zap.String("local-member-id", c.localID.String()),
		)
		return false
	}

	return true
}

func (c *RaftCluster) IsReadyToRemoveVotingMember(id uint64) bool {
	nmembers := 0
	nstarted := 0

	for _, member := range c.VotingMembers() {
		if uint64(member.ID) == id {
			continue
		}

		if member.IsStarted() {
			nstarted++
		}
		nmembers++
	}

	nquorum := nmembers/2 + 1
	if nstarted < nquorum {
		c.lg.Warn(
			"rejecting member remove; started member will be less than quorum",
			zap.Int("number-of-started-member", nstarted),
			zap.Int("quorum", nquorum),
			zap.String("cluster-id", c.cid.String()),
			zap.String("local-member-id", c.localID.String()),
		)
		return false
	}

	return true
}

func (c *RaftCluster) IsReadyToPromoteMember(id uint64) bool {
	nmembers := 1 // We count the learner to be promoted for the future quorum
	nstarted := 1 // and we also count it as started.

	for _, member := range c.VotingMembers() {
		if member.IsStarted() {
			nstarted++
		}
		nmembers++
	}

	nquorum := nmembers/2 + 1
	if nstarted < nquorum {
		c.lg.Warn(
			"rejecting member promote; started member will be less than quorum",
			zap.Int("number-of-started-member", nstarted),
			zap.Int("quorum", nquorum),
			zap.String("cluster-id", c.cid.String()),
			zap.String("local-member-id", c.localID.String()),
		)
		return false
	}

	return true
}
````

三个函数决定重配置是否会破坏投票 quorum。`IsReadyToAddVotingMember` 先取当前成员数与已启动成员数；单节点特殊情形 `nstarted == 1 && nmembers == 2` 直接返回 true（允许单节点集群加入第二个成员），其它情况要求增加后已启动成员数仍达到 `quorum = nmembers/2 + 1`，否则记录 warn `rejecting member add; started member will be less than quorum` 并返回 false。`IsReadyToRemoveVotingMember` 计算移除后的 quorum，若不满足记录 warn `rejecting member remove; started member will be less than quorum`；`IsReadyToPromoteMember` 把被提升的 learner 计入已启动投票成员后计算 quorum，不满足记录 warn `rejecting member promote; started member will be less than quorum`。这些 warning 日志是检测“试图在不安全状态下改变成员数/提升 learner”的直接信号，配合 `--strict-reconfig-check` 默认开启决定是否在启动时拒绝。

### 22. Learner 上限校验

原文件 `server/etcdserver/api/membership/cluster.go` L875-894：
````
// ValidateMaxLearnerConfig verifies the existing learner members in the cluster membership and an optional N+1 learner
// scale up are not more than maxLearners.
func ValidateMaxLearnerConfig(maxLearners int, members []*Member, scaleUpLearners bool) error {
	numLearners := 0
	for _, m := range members {
		if m.IsLearner {
			numLearners++
		}
	}
	// Validate config can accommodate scale up.
	if scaleUpLearners {
		numLearners++
	}

	if numLearners > maxLearners {
		return ErrTooManyLearners
	}

	return nil
}
````

`ValidateMaxLearnerConfig` 遍历成员统计 `IsLearner` 数量；当 `scaleUpLearners` 为真时把待新增加 1 计入；若总数超过 `maxLearners` 返回 `ErrTooManyLearners`，否则返回 nil。`maxLearners` 来自集群配置（`server/embed/config.go` 默认取 `membership.DefaultMaxLearners`），`ValidateConfigurationChange` 只在“新增成员且为 learner”的路径上以 `scaleUpLearners=true` 调用它。新增投票成员不走这个上限，但受 quorum 校验约束。该函数本身不写日志，错误通过 gRPC 错误映射返回（对应 ErrGRPCMemberTooManyLearners 一类状态码）；检测上应把新增 learner 被拒与成员总数指标一起观察。

### 23. 降级管理器：线性一致读、目标版本合法性与降级状态

原文件 `server/etcdserver/version/version.go` L38-81：
````
// DowngradeValidate validates if cluster is downloadable to provided target version and returns error if not.
func (m *Manager) DowngradeValidate(ctx context.Context, targetVersion *semver.Version) error {
	// gets leaders commit index and wait for local store to finish applying that index
	// to avoid using stale downgrade information
	err := m.s.LinearizableReadNotify(ctx)
	if err != nil {
		return err
	}
	cv := m.s.GetClusterVersion()
	allowedTargetVersion := allowedDowngradeVersion(cv)
	if !targetVersion.Equal(*allowedTargetVersion) {
		return ErrInvalidDowngradeTargetVersion
	}

	downgradeInfo := m.s.GetDowngradeInfo()
	if downgradeInfo != nil && downgradeInfo.Enabled {
		// Todo: return the downgrade status along with the error msg
		return ErrDowngradeInProcess
	}
	return nil
}

// DowngradeEnable initiates etcd cluster version downgrade process.
func (m *Manager) DowngradeEnable(ctx context.Context, targetVersion *semver.Version) error {
	// validate downgrade capability before starting downgrade
	err := m.DowngradeValidate(ctx, targetVersion)
	if err != nil {
		return err
	}
	return m.s.DowngradeEnable(ctx, targetVersion)
}

// DowngradeCancel cancels ongoing downgrade process.
func (m *Manager) DowngradeCancel(ctx context.Context) error {
	err := m.s.LinearizableReadNotify(ctx)
	if err != nil {
		return err
	}
	downgradeInfo := m.s.GetDowngradeInfo()
	if !downgradeInfo.Enabled {
		return ErrNoInflightDowngrade
	}
	return m.s.DowngradeCancel(ctx)
}
````

`Manager` 负责集群版本降级流程。`DowngradeValidate` 先调用 `m.s.LinearizableReadNotify(ctx)` 等待本节点应用到 leader 的提交索引，避免读到过期的降级信息；再取当前集群版本 `cv`，计算 `allowedDowngradeVersion(cv)`，若目标版本不等于该允许值返回 `ErrInvalidDowngradeTargetVersion`；接着读取 `downgradeInfo`，若 `Enabled` 为真返回 `ErrDowngradeInProcess`（注释说明希望错误信息同时携带降级状态）。`DowngradeEnable` 先 Validate 再调用底层 `DowngradeEnable`；`DowngradeCancel` 同样执行 LinearizableReadNotify，读取降级信息，未处于启用状态时返回 `ErrNoInflightDowngrade`，否则调用底层取消。降级并不是任意版本回退，必须先通过目标版本白名单与“无进行中降级”两条前置检查。
