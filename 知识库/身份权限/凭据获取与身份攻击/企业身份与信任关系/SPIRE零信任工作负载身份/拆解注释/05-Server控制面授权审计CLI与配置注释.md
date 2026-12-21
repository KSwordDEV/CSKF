# 注释 05：Server 控制面、授权审计、委托与 Broker API、CLI 与配置

固定上游：`spiffe/spire` 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，许可 Apache-2.0。本文为**静态阅读**：未安装、编译或运行上游代码、插件、数据库、CLI 或测试；全部授权、审计、发布、配置加载行为**未执行、未实测**。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](README.md)、[上游原文说明](../上游原文/README.md)。

本篇共 28 处节选，覆盖 Agent 侧 SVIDStore/Delegated Identity API/Broker API、Server 启动装配与端点、OPA 授权策略与中间件、审计中间件、spire-server/agent 配置与 CLI、日志告警文档和实验性 YAML 配置文档。对应主文第 11、12、13 章。

---

## 1. SVIDStore deleteSVID：从条目选择器取插件名，InvalidArgument 也视为已处理

原文件 `pkg/agent/svid/store/service.go` L97-132：

```go
// deleteSVID deletes a stored SVID that uses the SVIDStore plugin. It gets the plugin name from entry selectors
func (s *SVIDStoreService) deleteSVID(ctx context.Context, log logrus.FieldLogger, entry *common.RegistrationEntry) bool {
	log = log.WithFields(logrus.Fields{
		telemetry.Entry:    entry.EntryId,
		telemetry.SPIFFEID: entry.SpiffeId,
	})

	storeName, metadata, err := getStoreNameWithMetadata(entry.Selectors)
	if err != nil {
		log.WithError(err).Error("Invalid store name in selectors")
		return false
	}

	log = log.WithField(telemetry.SVIDStore, storeName)
	svidStore, ok := s.cat.GetSVIDStoreNamed(storeName)
	if !ok {
		log.Error("Error deleting SVID: SVIDStore not found")
		return false
	}

	err = svidStore.DeleteX509SVID(ctx, metadata)

	switch status.Code(err) {
	case codes.OK:
		log.Debug("SVID deleted successfully")
		return true

	case codes.InvalidArgument:
		log.WithError(err).Debug("Failed to delete SVID because of malformed selectors")
		return true

	default:
		log.WithError(err).Error("Failed to delete SVID")
		return false
	}
}
```

1. `deleteSVID` 先用 `getStoreNameWithMetadata(entry.Selectors)` 解析存储插件名与 metadata；失败记录 Error `Invalid store name in selectors` 并返回 false（记录未被标记处理）。
2. 按名称从 catalog 取 `SVIDStore` 插件，未找到记录 Error `Error deleting SVID: SVIDStore not found` 并返回 false；随后调用 `DeleteX509SVID(ctx, metadata)`。
3. 结果处理有三分支：`OK` 记 Debug 并返回 true；`InvalidArgument` 记 Debug “Failed to delete SVID because of malformed selectors” 并**返回 true**（视为已处理，避免因坏选择器无限重试）；其它错误记 Error 并返回 false（留待下次重试）。
4. 静态观察：`getStoreNameWithMetadata` 的实现不在本节选，但其名称表明插件名与 metadata 由条目的选择器推导，即 SVIDStore 的“写到哪个后端”与选择器配置强绑定。

## 2. SVIDStore storeSVID：仅在插件成功后推进 revision

原文件 `pkg/agent/svid/store/service.go` L134-172：

```go
// storeSVID creates or updates an SVID using SVIDStore plugin. It get the plugin name from entry selectors
func (s *SVIDStoreService) storeSVID(ctx context.Context, log logrus.FieldLogger, record *storecache.Record) {
	if record.Svid == nil {
		// Svid is not yet provided.
		return
	}
	log = log.WithFields(logrus.Fields{
		telemetry.Entry:    record.Entry.EntryId,
		telemetry.SPIFFEID: record.Entry.SpiffeId,
	})

	storeName, metadata, err := getStoreNameWithMetadata(record.Entry.Selectors)
	if err != nil {
		log.WithError(err).Error("Invalid store name in selectors")
		return
	}

	log = log.WithField(telemetry.SVIDStore, storeName)
	svidStore, ok := s.cat.GetSVIDStoreNamed(storeName)
	if !ok {
		log.Error("Error storing SVID: SVIDStore not found")
		return
	}

	req, err := s.requestFromRecord(record, metadata)
	if err != nil {
		log.WithError(err).Error("Failed to parse record")
		return
	}

	if err := svidStore.PutX509SVID(ctx, req); err != nil {
		log.WithError(err).Error("Failed to put X509-SVID")
		return
	}

	// Set revision, since SVID was updated successfully
	s.cache.HandledRecord(record.Entry, record.Revision)
	log.Debug("SVID stored successfully")
}
```

1. `storeSVID` 首先检查 `record.Svid == nil` 则直接返回（SVID 尚未签发，不标记处理）；随后解析插件名与 metadata，并查找 named SVIDStore 插件。
2. 调用 `requestFromRecord(record, metadata)` 构造 `*svidstore.X509SVID`，失败记录 Error `Failed to parse record` 并返回；再调用 `svidStore.PutX509SVID(ctx, req)`。
3. 只有 `PutX509SVID` 成功后才调用 `s.cache.HandledRecord(record.Entry, record.Revision)` 记录已处理 revision，并记 Debug `SVID stored successfully`；失败只记 Error 并返回，下次同步会重试。
4. 静态观察：日志包含 Entry ID、SPIFFE ID 与 `SVIDStore` 插件名字段，但不含私钥或证书内容；SVIDStore 插件的重试/幂等语义由未归档插件实现决定。

## 3. SVIDStore requestFromRecord：本域根必需、联邦 bundle 按声明过滤

原文件 `pkg/agent/svid/store/service.go` L208-253：

```go
// requestFromRecord parses a cache record to a *svidstore.X509SVID
func (s *SVIDStoreService) requestFromRecord(record *storecache.Record, metadata []string) (*svidstore.X509SVID, error) {
	rootCA, ok := record.Bundles[s.trustDomain]
	if !ok {
		return nil, errors.New("no rootCA found")
	}

	federatedBundles := make(map[string][]*x509.Certificate)
	for _, federatedID := range record.Entry.FederatesWith {
		td, err := spiffeid.TrustDomainFromString(federatedID)
		if err != nil {
			// This is purely defensive since federatedID should be valid
			continue
		}

		// Do not add the agent's trust domain to the federated bundles
		if td == s.trustDomain {
			continue
		}

		bundle, ok := record.Bundles[td]
		if !ok {
			// Federated bundle not found, no action taken
			continue
		}

		federatedBundles[federatedID] = bundle.X509Authorities()
	}

	spiffeID, err := spiffeid.FromString(record.Entry.SpiffeId)
	if err != nil {
		return nil, fmt.Errorf("failed to parse SPIFFE ID: %w", err)
	}

	return &svidstore.X509SVID{
		Metadata: metadata,
		SVID: &svidstore.SVID{
			SPIFFEID:   spiffeID,
			Bundle:     rootCA.X509Authorities(),
			CertChain:  record.Svid.Chain,
			PrivateKey: record.Svid.PrivateKey,
			ExpiresAt:  record.ExpiresAt,
		},
		FederatedBundles: federatedBundles,
	}, nil
}
```

1. 函数先取 `record.Bundles[s.trustDomain]` 作为本域根 bundle，不存在直接返回 `no rootCA found`；这说明没有本域 bundle 时不会向 SVIDStore 写入。
2. 遍历条目的 `FederatesWith`：信任域字符串非法时静默 `continue`（注释称为防御性）；等于 Agent 自身信任域时跳过（不把本域重复放入联邦 bundle）；本地无对应 bundle 时也跳过；存在则把 `bundle.X509Authorities()` 放入 `federatedBundles[federatedID]`。
3. 解析条目 `SpiffeId` 为 SPIFFE ID（失败返回错误）；返回 `svidstore.X509SVID`：`Metadata`、`SVID{SPIFFEID, Bundle: rootCA.X509Authorities(), CertChain: record.Svid.Chain, PrivateKey: record.Svid.PrivateKey, ExpiresAt: record.ExpiresAt}`、`FederatedBundles`。
4. 静态观察：与 Workload API 类似，SVIDStore 也把私钥交给外部插件存储；信任边界依赖插件实现与配置，记录中的 `Bundles` 只来自 Agent 缓存的 bundle。

## 4. Delegated Identity 选择器构造：PID 与选择器二选一

原文件 `pkg/agent/api/delegatedidentity/v1/service.go` L124-158：

```go
func (s *Service) constructValidSelectorsFromReq(ctx context.Context, log logrus.FieldLogger, reqPid int32, reqSelectors []*types.Selector) ([]*common.Selector, error) {
	// If you set
	// - both pid and selector args
	// - neither of them
	// it's an error
	// NOTE: the default value of int32 is naturally 0 in protobuf, which is also a valid PID.
	// However, we will still treat that as an error, as we do not expect to ever be asked to attest
	// pid 0.

	if (len(reqSelectors) != 0 && reqPid != 0) || (len(reqSelectors) == 0 && reqPid == 0) {
		log.Error("Invalid argument; must provide either selectors or non-zero PID, but not both")
		return nil, status.Error(codes.InvalidArgument, "must provide either selectors or non-zero PID, but not both")
	}

	var selectors []*common.Selector
	var err error

	if len(reqSelectors) != 0 {
		// Delegate authorized, if the delegate gives us selectors, we treat them as attested.
		selectors, err = api.SelectorsFromProto(reqSelectors)
		if err != nil {
			log.WithError(err).Error("Invalid argument; could not parse provided selectors")
			return nil, status.Error(codes.InvalidArgument, "could not parse provided selectors")
		}
	} else {
		// Delegate authorized, use PID the delegate gave us to try and attest on-behalf-of
		selectors, err = s.delegateWorkloadAttestor.Attest(ctx, int(reqPid))
		if err != nil {
			log.WithError(err).Error("Workload attestation failed")
			return nil, workloadAttestationFailedError(ctx)
		}
	}

	return selectors, nil
}
```

1. 校验条件：`(len(reqSelectors) != 0 && reqPid != 0) || (len(reqSelectors) == 0 && reqPid == 0)` 时返回 `InvalidArgument`，要求“提供选择器或非零 PID 二者之一”。注释特别说明 protobuf 默认 0 也是合法 PID，但这里把 PID 0 一律视为未提供。
2. 若给出的是选择器：`api.SelectorsFromProto(reqSelectors)` 转换，失败返回 `InvalidArgument`；源码注释写明“Delegate authorized, if the delegate gives us selectors, we treat them as attested.”——即**直接视为已证明**，不再调用工作负载证明器。
3. 若给出的是非零 PID：调用 `s.delegateWorkloadAttestor.Attest(ctx, int(reqPid))` 对 PID 做本机证明；失败记 Error 并返回 `workloadAttestationFailedError`。
4. 静态观察：直接提交选择器路径完全信任已授权的委托方，且选择器没有再次与 PID 绑定验证；二次调用方认证在 `SubscribeToX509SVIDs` 中负责。使用 PID 时本函数不检查 PID 复用，委托方需自行保证请求到响应期间 PID 有效（文档亦有提醒）。

## 5. Delegated Identity SubscribeToX509SVIDs：初始授权与每次更新前复检

原文件 `pkg/agent/api/delegatedidentity/v1/service.go` L172-220：

```go
func (s *Service) SubscribeToX509SVIDs(req *delegatedidentityv1.SubscribeToX509SVIDsRequest, stream delegatedidentityv1.DelegatedIdentity_SubscribeToX509SVIDsServer) error {
	latency := adminapi.StartFirstX509SVIDUpdateLatency(s.metrics)
	ctx := stream.Context()
	log := rpccontext.Logger(ctx)
	var receivedFirstUpdate bool

	cachedSelectors, err := s.isCallerAuthorized(ctx, log, nil)
	if err != nil {
		return err
	}

	selectors, err := s.constructValidSelectorsFromReq(ctx, log, req.Pid, req.Selectors)
	if err != nil {
		return err
	}

	log.WithFields(logrus.Fields{
		"delegate_selectors": cachedSelectors,
		"request_selectors":  selectors,
	}).Debug("Subscribing to cache changes")

	subscriber, err := s.manager.SubscribeToX509CacheChanges(ctx, selectors)
	if err != nil {
		log.WithError(err).Error("Subscribe to cache changes failed")
		return err
	}
	defer subscriber.Finish()

	for {
		select {
		case update := <-subscriber.Updates():
			if len(update.Identities) > 0 && !receivedFirstUpdate {
				// emit latency metric for first update containing an SVID.
				latency.Measure()
				receivedFirstUpdate = true
			}

			if _, err := s.isCallerAuthorized(ctx, log, cachedSelectors); err != nil {
				return err
			}

			if err := sendX509SVIDResponse(update, stream, log); err != nil {
				return err
			}
		case <-ctx.Done():
			return nil
		}
	}
}
```

1. `SubscribeToX509SVIDs` 先调用 `s.isCallerAuthorized(ctx, log, nil)` 做调用者授权检查并取得 `cachedSelectors`；失败直接返回（具体检查实现在未节选的同文件其它部分）。
2. 随后 `constructValidSelectorsFromReq` 从请求 PID/选择器构造订阅选择器，Debug 日志同时记录 `delegate_selectors` 与 `request_selectors`，并订阅 X.509 缓存变化，`defer subscriber.Finish()`。
3. 每收到一个更新：若首次包含 identity 则测量首更新延迟；**再次调用 `isCallerAuthorized(ctx, log, cachedSelectors)`**，失败立即返回（达到委托授权变化时终止已有流的效果）；通过后调用 `sendX509SVIDResponse(update, stream, log)`。
4. 上下文取消时返回 nil。静态观察：第二次授权传入的是初次授权返回的 `cachedSelectors`，而不是本次更新实时计算的选择器；若 `isCallerAuthorized` 依据调用者身份与缓存快照判断，具体语义需看其未归档实现。

## 6. Delegated Identity 响应组装：跳过 Admin/Downstream，不包含 bundle 内容

原文件 `pkg/agent/api/delegatedidentity/v1/service.go` L253-298：

```go
func composeX509SVIDBySelectors(update *cache.X509WorkloadUpdate) (*delegatedidentityv1.SubscribeToX509SVIDsResponse, error) {
	resp := new(delegatedidentityv1.SubscribeToX509SVIDsResponse)
	resp.X509Svids = []*delegatedidentityv1.X509SVIDWithKey{}

	for td := range update.FederatedBundles {
		resp.FederatesWith = append(resp.FederatesWith, td.IDString())
	}

	// Sort list to give a stable response instead of one dependent on the map
	// iteration order above.
	sort.Strings(resp.FederatesWith)

	for _, identity := range update.Identities {
		// Do not send admin nor downstream SVIDs to the caller
		if identity.Entry.Admin || identity.Entry.Downstream {
			continue
		}

		// check if SVIDs exist for the identity
		if len(identity.SVID) == 0 {
			return nil, errors.New("unable to get SVID from identity")
		}

		id, err := idutil.IDProtoFromString(identity.Entry.SpiffeId)
		if err != nil {
			return nil, fmt.Errorf("error during SPIFFE ID parsing: %w", err)
		}

		keyData, err := x509.MarshalPKCS8PrivateKey(identity.PrivateKey)
		if err != nil {
			return nil, fmt.Errorf("marshal key for %v: %w", id, err)
		}

		svid := &delegatedidentityv1.X509SVIDWithKey{
			X509Svid: &types.X509SVID{
				Id:        id,
				CertChain: x509util.RawCertsFromCertificates(identity.SVID),
				ExpiresAt: identity.SVID[0].NotAfter.Unix(),
				Hint:      identity.Entry.Hint,
			},
			X509SvidKey: keyData,
		}
		resp.X509Svids = append(resp.X509Svids, svid)
	}
	return resp, nil
}
```

1. `composeX509SVIDBySelectors` 先遍历 `update.FederatedBundles` 的信任域，把 `TrustDomain().IDString()` 收集到 `FederatesWith` 并排序（注释说明为保证响应稳定顺序）；注意这里只返回信任域名称列表，不包含 bundle 字节。
2. 遍历 identities 时，若条目 `Admin` 为真或 `Downstream` 为真则 `continue`，明确不把管理员与下游 Server 的 SVID 发给委托方；若 `len(identity.SVID)==0` 返回错误 `unable to get SVID from identity`。
3. 解析条目 SPIFFE ID（`idutil.IDProtoFromString`，失败带错误），用 `x509.MarshalPKCS8PrivateKey` 编码私钥（失败带 SPIFFE ID）；构造 `X509SVIDWithKey`：X.509-SVID（Id、CertChain、ExpiresAt、Hint）与 PKCS#8 私钥。
4. 静态观察：虽然订阅的是 `X509WorkloadUpdate`（其中含 Bundle），响应只把 `FederatesWith` 名称带给委托方，未返回 bundle 内容；若委托方需要验证链，需另取 bundle（或由调用接口另行提供）。

## 7. Broker API：引用类型授权、TCP 限制与未登记调用者分支

原文件 `pkg/agent/broker/api/service.go` L141-195：

```go
func (s *Service) authorizeReferenceType(ctx context.Context, caller spiffeid.ID, ref *anypb.Any) error {
	// Reject malformed requests before the allowlist gates so a missing or
	// empty reference yields InvalidArgument rather than PermissionDenied.
	if ref.GetTypeUrl() == "" {
		return status.Error(codes.InvalidArgument, "workload reference must be provided")
	}

	policy, ok := s.allowedReferenceTypesByCaller[caller]
	if ok {
		access, ok := policy.AccessFor(ref.GetTypeUrl())
		if !ok {
			return status.Errorf(codes.PermissionDenied, "broker %q is not allowed to use reference type %q", caller, ref.GetTypeUrl())
		}
		if isTCPCaller(ctx) && !access.AllowOverTCP {
			return status.Errorf(codes.PermissionDenied, "reference type %q is not allowed over TCP for broker %q", ref.GetTypeUrl(), caller)
		}
		return nil
	}
	if isTCPCaller(ctx) {
		return status.Errorf(codes.PermissionDenied, "reference type %q is not allowed over TCP for broker %q", ref.GetTypeUrl(), caller)
	}
	return nil
}

// isTCPCaller reports whether the incoming gRPC connection is over TCP
// (as opposed to a Unix domain socket).
func isTCPCaller(ctx context.Context) bool {
	p, ok := peer.FromContext(ctx)
	if !ok {
		return false
	}
	_, tcp := p.Addr.(*net.TCPAddr)
	return tcp
}

func (s *Service) getCallerContext(ctx context.Context) (spiffeid.ID, error) {
	// The broker endpoint configures the gRPC server with plain
	// credentials.NewTLS (to keep SessionTicketsDisabled and TLS policy
	// customizations on the *tls.Config). That credentials wrapper exposes
	// the peer SPIFFE ID via credentials.TLSInfo rather than go-spiffe's
	// grpccredentials authInfo, so we extract it ourselves here.
	p, ok := peer.FromContext(ctx)
	if !ok || p.AuthInfo == nil {
		return spiffeid.ID{}, status.Error(codes.Unauthenticated, "unable to determine caller identity")
	}
	tlsInfo, ok := p.AuthInfo.(credentials.TLSInfo)
	if !ok || tlsInfo.SPIFFEID == nil {
		return spiffeid.ID{}, status.Error(codes.Unauthenticated, "unable to determine caller identity")
	}
	id, err := spiffeid.FromString(tlsInfo.SPIFFEID.String())
	if err != nil {
		return spiffeid.ID{}, status.Errorf(codes.Unauthenticated, "invalid caller SPIFFE ID: %v", err)
	}
	return id, nil
}
```

1. `authorizeReferenceType` 先拒绝空 `type_url`（`InvalidArgument("workload reference must be provided")`），保证格式错误先于允许列表检查暴露。
2. 在 `allowedReferenceTypesByCaller[caller]` 查到策略时：`policy.AccessFor(type_url)` 不存在返回 `PermissionDenied`；若调用来自 TCP 且该类型 `AllowOverTCP` 为假，也返回 `PermissionDenied`；否则允许。
3. **未登记调用者**：若 `isTCPCaller(ctx)` 为真返回 `PermissionDenied`（不允许未登记 Broker 走 TCP）；否则（UDS）**返回 nil**，即 `authorizeReferenceType` 本身放行未登记调用者。该分支是否安全依赖 Broker 端点 TLS/鉴权层是否已拒绝未知 Broker（文档如此声明，但归档中未展示该外层代码），属于重要静态观察点。
4. `isTCPCaller` 通过 `peer.FromContext(ctx).Addr` 是否为 `*net.TCPAddr` 判断；取不到 peer 时返回 false（视为非 TCP，需注意此处默认倾向）。
5. `getCallerContext` 从 gRPC `credentials.TLSInfo`（而非 go-spiffe grpc credentials 的 authInfo）读取 `SPIFFEID`；`peer`/`AuthInfo`/`TLSInfo`/`SPIFFEID` 任一缺失都返回 `Unauthenticated("unable to determine caller identity")`，SPIFFE ID 解析失败也返回 `Unauthenticated`。

## 8. Broker SubscribeToX509SVID：授权、引用解析、重证明换订阅

原文件 `pkg/agent/broker/api/service.go` L197-253：

```go
func (s *Service) SubscribeToX509SVID(req *broker.SubscribeToX509SVIDRequest, stream broker.API_SubscribeToX509SVIDServer) error {
	latency := brokertelemetry.StartFirstX509SVIDUpdateLatency(s.metrics)
	ctx := stream.Context()
	log := rpccontext.Logger(ctx)
	var receivedFirstUpdate bool

	peer, err := s.getCallerContext(ctx)
	if err != nil {
		return err
	}
	log = log.WithField("broker_peer", peer.String())

	if err := s.authorizeReferenceType(ctx, peer, req.GetReference().GetReference()); err != nil {
		return err
	}

	selectors, err := s.constructValidSelectorsFromReference(brokercontext.WithCallerID(ctx, peer), log, req.Reference)
	if err != nil {
		return err
	}

	log.WithField(telemetry.Selectors, selectors).Debug("Subscribing to cache changes")

	subscriber, err := s.manager.SubscribeToX509CacheChanges(ctx, selectors)
	if err != nil {
		log.WithError(err).Error("Subscribe to cache changes failed")
		return err
	}
	// Finish through a closure so the subscriber active at return time is
	// finished even after re-attestation swaps it below.
	defer func() { subscriber.Finish() }()

	// The reference can resolve to a different selector set over time (for
	// example, a pod is recreated or its labels change), or stop resolving
	// altogether. Re-attest it periodically and either move the subscription
	// to the new selectors or terminate the stream.
	reattest := func() error {
		newSelectors, err := s.constructValidSelectorsFromReference(brokercontext.WithCallerID(ctx, peer), log, req.Reference)
		if err != nil {
			return err
		}
		if util.EqualsSelectors(selectors, newSelectors) {
			return nil
		}

		log.WithField(telemetry.Selectors, newSelectors).Debug("Workload reference resolved to new selectors; resubscribing")

		newSubscriber, err := s.manager.SubscribeToX509CacheChanges(ctx, newSelectors)
		if err != nil {
			log.WithError(err).Error("Subscribe to cache changes failed")
			return err
		}
		subscriber.Finish()
		subscriber = newSubscriber
		selectors = newSelectors
		return nil
	}
```

1. 先取调用者身份 `getCallerContext`，失败返回 `Unauthenticated`；日志带 `broker_peer` 字段；随后 `authorizeReferenceType` 校验该 Broker 对引用类型的权限。
2. `constructValidSelectorsFromReference` 在带 caller ID 的上下文下解析工作负载引用（实现未在本节选），得到选择器；获取失败返回错误。随后订阅 X.509 缓存变化，并用闭包 `defer func(){ subscriber.Finish() }()` 确保即使后续替换订阅也能结束当前活跃订阅。
3. 本节选只包含 `reattest` 闭包的定义到 L253：闭包重新构造选择器（`constructValidSelectorsFromReference`），若与当前 `selectors` 相等则不动作；否则记录 Debug “Workload reference resolved to new selectors; resubscribing”，创建新订阅、结束旧订阅、替换 `subscriber` 与 `selectors` 并返回 nil。
4. `reattest` 闭包之后的调用循环/定时器（在 L253 之后）未包含在本节选；主文提到按 `reattest_interval` 周期重证明，该调度位于本文件后续代码中，本专题未逐行归档其全部实现，需以静态完整文件为准。

## 9. Server 启动装配：组件初始化顺序与任务列表

原文件 `pkg/server/server.go` L180-275：

```go
		return err
	}
	defer cat.Close()
	bundleCache = bundle.NewCache(cat.DataStore, clock.New())

	bundlePublishingManager, err := s.newBundlePublishingManager(cat.BundlePublishers, cat.DataStore)
	if err != nil {
		return err
	}
	cat.DataStore = ds_pubmanager.WithBundleUpdateCallback(cat.DataStore, bundlePublishingManager.BundleUpdated)

	err = s.validateTrustDomain(ctx, cat.GetDataStore())
	if err != nil {
		return err
	}

	credBuilder, err := s.newCredBuilder(cat)
	if err != nil {
		return err
	}

	credValidator, err := s.newCredValidator()
	if err != nil {
		return err
	}

	serverCA := s.newCA(metrics, credBuilder, credValidator, healthChecker)

	// CA manager needs to be initialized before the rotator, otherwise the
	// server CA plugin won't be able to sign CSRs
	caManager, err := s.newCAManager(ctx, cat, metrics, serverCA, credBuilder, credValidator)
	if err != nil {
		return err
	}
	defer caManager.Close()

	caSync, err := s.newCASync(ctx, healthChecker, caManager)
	if err != nil {
		return err
	}

	svidRotator, err = s.newSVIDRotator(ctx, serverCA, metrics)
	if err != nil {
		return err
	}

	authPolicyEngine, err := authpolicy.NewEngineFromConfigOrDefault(ctx, s.config.Log, s.config.AuthOpaPolicyEngineConfig)
	if err != nil {
		return fmt.Errorf("unable to obtain authpolicy engine: %w", err)
	}

	bundleManager := s.newBundleManager(cat, metrics)

	endpointsServer, err := s.newEndpointsServer(ctx, cat, svidRotator, serverCA, metrics, caManager, authPolicyEngine, bundleManager)
	if err != nil {
		return err
	}

	// Set the identity provider dependencies
	if err := identityProvider.SetDeps(identityprovider.Deps{
		DataStore: cat.GetDataStore(),
		X509IdentityFetcher: identityprovider.X509IdentityFetcherFunc(func(context.Context) (*identityprovider.X509Identity, error) {
			// Return the server identity itself
			state := svidRotator.State()
			return &identityprovider.X509Identity{
				CertChain:  state.SVID,
				PrivateKey: state.Key,
			}, nil
		}),
	}); err != nil {
		return fmt.Errorf("failed setting IdentityProvider deps: %w", err)
	}

	// Set the agent store dependencies
	if err := agentStore.SetDeps(agentstore.Deps{
		DataStore: cat.GetDataStore(),
	}); err != nil {
		return fmt.Errorf("failed setting AgentStore deps: %w", err)
	}

	registrationManager := s.newRegistrationManager(cat, metrics)

	if err := healthChecker.AddCheck("server", s); err != nil {
		return fmt.Errorf("failed adding healthcheck: %w", err)
	}

	tasks := []func(context.Context) error{
		caSync.Run,
		svidRotator.Run,
		endpointsServer.ListenAndServe,
		metrics.ListenAndServe,
		bundleManager.Run,
		registrationManager.Run,
		bundlePublishingManager.Run,
		catalog.ReconfigureTask(s.config.Log.WithField(telemetry.SubsystemName, "reconfigurer"), cat),
	}
```

1. 初始化顺序：关闭插件 catalog（defer）；创建 `bundleCache` 与 bundle 发布管理器；用 `ds_pubmanager.WithBundleUpdateCallback` 包装 DataStore，使 bundle 更新回调触发 `bundlePublishingManager.BundleUpdated`。
2. `validateTrustDomain` 校验数据层中的信任域一致性；随后创建凭据构建器、凭据校验器、Server CA、CA Manager（注释强调必须早于 rotator 初始化，否则 Server CA 插件无法签 CSR）、CA Sync、SVID Rotator。
3. 创建 OPA 授权引擎（`authpolicy.NewEngineFromConfigOrDefault`）、bundle manager、endpoints server；设置 identity provider 依赖（返回当前 Server SVID/私钥）与 agent store 依赖；创建注册条目清理管理器；为 health checker 添加 `server` 健康检查。
4. `tasks` 列表包含 `caSync.Run`、`svidRotator.Run`、`endpointsServer.ListenAndServe`、metrics server、bundleManager.Run、registrationManager.Run、bundlePublishingManager.Run、catalog reconfigure task。
5. 静态观察：bundle 发布回调包装放在 CA Manager 与 endpoints 之前，确保 datastore 上 bundle 变化（包括 CA 轮换）能通知发布插件；`identityProvider` 使用 Server SVID rotator 的当前状态作为 Server 自身身份。

## 10. Server 端点：TCP TLS 会话恢复禁用与 UDS 按审计开关选凭据

原文件 `pkg/server/endpoints/endpoints.go` L307-339：

```go
func (e *Endpoints) createTCPServer(ctx context.Context, unaryInterceptor grpc.UnaryServerInterceptor, streamInterceptor grpc.StreamServerInterceptor) *grpc.Server {
	tlsConfig := &tls.Config{
		GetConfigForClient: e.getTLSConfig(ctx),
		// Disable session ticket resumption so that VerifyPeerCertificate is
		// called on every connection, ensuring the peer certificate chain is
		// always validated against the current trust bundle.
		SessionTicketsDisabled: true,
	}

	return grpc.NewServer(
		grpc.UnaryInterceptor(unaryInterceptor),
		grpc.StreamInterceptor(streamInterceptor),
		grpc.Creds(credentials.NewTLS(tlsConfig)),
		grpc.KeepaliveParams(keepalive.ServerParameters{
			MaxConnectionAge: defaultMaxConnectionAge,
		}),
	)
}

func (e *Endpoints) createUDSServer(unaryInterceptor grpc.UnaryServerInterceptor, streamInterceptor grpc.StreamServerInterceptor) *grpc.Server {
	options := []grpc.ServerOption{
		grpc.UnaryInterceptor(unaryInterceptor),
		grpc.StreamInterceptor(streamInterceptor),
	}

	if e.AuditLogEnabled {
		options = append(options, grpc.Creds(peertracker.NewCredentials()))
	} else {
		options = append(options, grpc.Creds(auth.UntrackedUDSCredentials()))
	}

	return grpc.NewServer(options...)
}
```

1. `createTCPServer` 构造 TLS 配置：`GetConfigForClient: e.getTLSConfig(ctx)` 为每个 ClientHello 动态返回配置；显式设置 `SessionTicketsDisabled: true`，注释说明这样每条连接都会调用 `VerifyPeerCertificate`，确保证书链始终以当前信任 bundle 校验，而不是复用会话恢复时的旧校验结果。
2. 随后创建 gRPC server，装载 unary/stream 拦截器、TLS 凭据与 keepalive 的 `MaxConnectionAge`（默认最大连接寿命，常量在文件前部）。
3. `createUDSServer` 根据 `e.AuditLogEnabled` 选择凭据：开启审计时用 `peertracker.NewCredentials()` 获取并跟踪调用进程；未开启时用 `auth.UntrackedUDSCredentials()`，不跟踪调用方进程。
4. 静态观察：UDS 是否具备 peer 跟踪（进而决定审计中 callers 的 PID/路径等能否取得）取决于 `audit_log_enabled`；关闭审计时本地权限边界更多依赖 socket 权限与 `restrictLocalAddr`。

## 11. Server 本地访问：清理旧 socket、限制地址、启动与优雅关闭

原文件 `pkg/server/endpoints/endpoints.go` L415-453：

```go
func (e *Endpoints) runLocalAccess(ctx context.Context, server *grpc.Server) error {
	os.Remove(e.LocalAddr.String())
	var l net.Listener
	var err error
	if e.AuditLogEnabled {
		l, err = e.listenWithAuditLog()
	} else {
		l, err = e.listen()
	}

	if err != nil {
		return err
	}
	defer l.Close()

	if err := e.restrictLocalAddr(); err != nil {
		return err
	}

	log := e.Log.WithFields(logrus.Fields{
		telemetry.Network: l.Addr().Network(),
		telemetry.Address: l.Addr().String(),
	})

	// Skip use of tomb here so we don't pollute a clean shutdown with errors
	log.Info("Starting Server APIs")
	e.triggerListeningHook()
	errChan := make(chan error)
	go func() { errChan <- server.Serve(l) }()

	select {
	case err := <-errChan:
		log.WithError(err).Error("Server APIs stopped prematurely")
		return err
	case <-ctx.Done():
		e.handleShutdown(server, errChan, log)
		return nil
	}
}
```

1. `runLocalAccess` 启动前调用 `os.Remove(e.LocalAddr.String())` 删除旧 socket 路径（或命名管道路径）；这是本地 IPC 监听前的清理步骤，也意味着启动会无条件移除该路径上的现有文件。
2. 根据 `AuditLogEnabled` 选择 `listenWithAuditLog()` 或 `listen()` 取得 listener，然后调用 `e.restrictLocalAddr()` 限制本地访问地址（实现不在本节选，可能涉及平台权限/ACL）。
3. 记录 `Starting Server APIs`（network、address），触发 listening hook，再在 goroutine 中 `server.Serve(l)`；错误返回时记录 Error `Server APIs stopped prematurely` 并返回错误。
4. 上下文取消时调用 `e.handleShutdown(server, errChan, log)` 并返回 nil；`handleShutdown`（同文件 L455-478）实现优雅停止与超时强制停止，本函数把关闭委托给它。

## 12. Server TLS 配置：动态 SVID/bundle 源、RequestClientCert 与每次握手校验

原文件 `pkg/server/endpoints/endpoints.go` L480-505：

```go
// getTLSConfig returns a TLS Config hook for the gRPC server
func (e *Endpoints) getTLSConfig(ctx context.Context) func(*tls.ClientHelloInfo) (*tls.Config, error) {
	return func(hello *tls.ClientHelloInfo) (*tls.Config, error) {
		svidSrc := newX509SVIDSource(func() svid.State {
			return e.SVIDObserver.State()
		})
		bundleSrc := newBundleSource(func(td spiffeid.TrustDomain) ([]*x509.Certificate, error) {
			return e.bundleGetter(ctx, td)
		})

		spiffeTLSConfig := tlsconfig.MTLSServerConfig(svidSrc, bundleSrc, nil)
		// provided client certificates will be validated using the custom VerifyPeerCertificate hook
		spiffeTLSConfig.ClientAuth = tls.RequestClientCert
		spiffeTLSConfig.MinVersion = tls.VersionTLS12
		spiffeTLSConfig.NextProtos = []string{http2.NextProtoTLS}
		spiffeTLSConfig.VerifyPeerCertificate = e.serverSpiffeVerificationFunc(bundleSrc)
		spiffeTLSConfig.SessionTicketsDisabled = true

		err := tlspolicy.ApplyPolicy(spiffeTLSConfig, e.TLSPolicy, tlspolicy.WithServerTLSConfig())
		if err != nil {
			return nil, err
		}

		return spiffeTLSConfig, nil
	}
}
```

1. `getTLSConfig` 返回 `GetConfigForClient` 回调：每次握手中通过 `newX509SVIDSource` 读取 `e.SVIDObserver.State()` 的当前 Server SVID，通过 `newBundleSource` 用 `e.bundleGetter(ctx, td)` 按信任域取根证书。
2. 调用 `tlsconfig.MTLSServerConfig(svidSrc, bundleSrc, nil)` 创建基础 mTLS 配置，然后显式设置 `ClientAuth = tls.RequestClientCert`（**请求但不强制**客户端证书）、最低 TLS 1.2、ALPN 仅 `h2`、自定义 `VerifyPeerCertificate = e.serverSpiffeVerificationFunc(bundleSrc)`，并禁 session tickets。
3. 最后应用 `tlspolicy.ApplyPolicy(..., tlspolicy.WithServerTLSConfig())`，策略错误直接返回。静态观察：`RequestClientCert` 与自定义 `VerifyPeerCertificate` 组合意味着“无证书客户端”由回调放行（见第 03 篇 `serverSpiffeVerificationFunc` 对 `rawCerts == nil` 返回 nil），真正的认证与授权依赖后续中间件/调用者上下文。

## 13. OPA 授权策略 Input 与 Result 结构

原文件 `pkg/server/authpolicy/policy.go` L40-62：

```go
type Input struct {
	// Caller is the authenticated identity of the actor making a request.
	Caller string `json:"caller"`

	// CallerFilePath is the file path of a local actor making a request.
	CallerFilePath string `json:"caller_file_path"`

	// FullMethod is the fully-qualified name of the proto rpc service method.
	FullMethod string `json:"full_method"`

	// Req represents data received from the request body. It MUST be a
	// protobuf request object with fields that are serializable as JSON,
	// since they will be used in policy definitions.
	Req any `json:"req"`
}

type Result struct {
	Allow             bool `json:"allow"`
	AllowIfAdmin      bool `json:"allow_if_admin"`
	AllowIfLocal      bool `json:"allow_if_local"`
	AllowIfDownstream bool `json:"allow_if_downstream"`
	AllowIfAgent      bool `json:"allow_if_agent"`
}
```

1. `Input` 的 JSON 字段包括 `caller`（已认证身份）、`caller_file_path`（本地调用方二进制路径）、`full_method`（完整 gRPC 方法名）与 `req`（请求体；注释要求是可序列化为 JSON 的 protobuf 对象）。流式 RPC 的 `req` 可能不可用（文档说明）。
2. `Result` 恰好有五个布尔字段：`allow`、`allow_if_admin`、`allow_if_local`、`allow_if_downstream`、`allow_if_agent`，JSON 键名与字段一致。
3. 这些结构是 Rego 策略与 Go 引擎之间的数据契约：策略输入只能看到调用者身份、文件路径、方法与请求 JSON；输出必须提供这五个布尔字段（下一节 `Eval` 强制检查）。

## 14. 授权引擎构造：默认策略、Rego 文件与可选 JSON 数据

原文件 `pkg/server/authpolicy/policy.go` L64-108：

```go
// NewEngineFromConfigOrDefault returns a new policy engine. Or if no
// config is provided, provides the default policy
func NewEngineFromConfigOrDefault(ctx context.Context, logger logrus.FieldLogger, cfg *OpaEngineConfig) (*Engine, error) {
	if cfg == nil {
		return DefaultAuthPolicy(ctx)
	}
	return newEngine(ctx, cfg)
}

// newEngine returns a new policy engine. Or nil if no
// config is provided.
func newEngine(ctx context.Context, cfg *OpaEngineConfig) (*Engine, error) {
	switch {
	case cfg == nil:
		return nil, errors.New("policy engine configuration is nil")
	case cfg.LocalOpaProvider == nil:
		return nil, errors.New("policy engine configuration must define a provider")
	}

	module, err := os.ReadFile(cfg.LocalOpaProvider.RegoPath)
	if err != nil {
		return nil, err
	}

	var store storage.Store
	// If permissions file is defined use it, else provide empty store
	if cfg.LocalOpaProvider.PolicyDataPath != "" {
		storefile, err := os.Open(cfg.LocalOpaProvider.PolicyDataPath)
		if err != nil {
			return nil, err
		}
		defer storefile.Close()

		d := util.NewJSONDecoder(storefile)
		var data map[string]any
		if err := d.Decode(&data); err != nil {
			return nil, fmt.Errorf("error decoding JSON databindings: %w", err)
		}
		store = inmem.NewFromObject(data)
	} else {
		store = inmem.NewFromObject(map[string]any{})
	}

	return NewEngineFromRego(ctx, string(module), store)
}
```

1. `NewEngineFromConfigOrDefault(ctx, logger, cfg)`：`cfg == nil` 时直接调用 `DefaultAuthPolicy(ctx)`，否则调用 `newEngine(ctx, cfg)`。也就是说未配置 OPA 策略时使用内置默认授权逻辑。
2. `newEngine` 校验配置非空且 `LocalOpaProvider` 非空，然后 `os.ReadFile(cfg.LocalOpaProvider.RegoPath)` 读取 Rego 策略文本。
3. 若 `PolicyDataPath` 非空，则打开文件并用 `util.NewJSONDecoder` 解码为 `map[string]any`，放入 `inmem.NewFromObject(data)` 作为 OPA 数据；否则使用空对象 store。
4. 最后调用 `NewEngineFromRego(ctx, string(module), store)` 构造引擎（该函数与 `validatePolicy` 未在本节选；主文说明了它使用 RegoV1 包 `spire` 查询 `data.spire.result`）。文件读取或 JSON 解码失败会阻止 Server 启动/策略加载。

## 15. 授权策略求值 Eval：结果必须是含五个布尔字段的对象

原文件 `pkg/server/authpolicy/policy.go` L137-183：

```go
// Eval determines whether access should be allowed on a resource.
func (e *Engine) Eval(ctx context.Context, input Input) (result Result, err error) {
	rs, err := e.query.Eval(ctx, rego.EvalInput(input))
	if err != nil {
		return Result{}, err
	}

	if len(rs) == 0 || len(rs[0].Expressions) == 0 {
		return Result{}, errors.New("policy: no matching policies found")
	}

	exp := rs[0].Expressions[0]
	resultMap, ok := exp.Value.(map[string]any)
	if !ok {
		return Result{}, errors.New("unexpected type in evaluating policy result expression")
	}

	getBoolValue := func(name string) (bool, error) {
		value, ok := resultMap[name].(bool)
		if !ok {
			return false, fmt.Errorf("policy: result did not contain %q bool value", name)
		}
		return value, nil
	}

	if result.Allow, err = getBoolValue(allowKey); err != nil {
		return Result{}, err
	}

	if result.AllowIfAdmin, err = getBoolValue(allowIfAdminKey); err != nil {
		return Result{}, err
	}

	if result.AllowIfLocal, err = getBoolValue(allowIfLocalKey); err != nil {
		return Result{}, err
	}

	if result.AllowIfDownstream, err = getBoolValue(allowIfDownstreamKey); err != nil {
		return Result{}, err
	}

	if result.AllowIfAgent, err = getBoolValue(allowIfAgentKey); err != nil {
		return Result{}, err
	}

	return result, nil
}
```

1. `Eval(ctx, input)` 执行 `e.query.Eval(ctx, rego.EvalInput(input))`，查询错误直接返回。
2. 结果必须非空、`rs[0].Expressions` 非空，且首个表达式值是 `map[string]any`，否则返回 `policy: no matching policies found` 或类型错误。
3. 通过 `getBoolValue` 逐个读取 `allow`、`allow_if_admin`、`allow_if_local`、`allow_if_downstream`、`allow_if_agent`，每个键都必须存在且类型为 bool；缺失或非布尔会返回 `policy: result did not contain %q bool value`。
4. 静态观察：Rego 策略必须返回完整的五字段对象，不能只返回 `{"allow": true}`；文档 `authorization_policy_engine.md` 也提醒同一变量的多规则是逻辑或，追加 `allow=false` 不会自动形成拒绝覆盖。

## 16. 授权中间件 Preprocess：调用者字段、请求 ID、OPA 调用与拒绝细节

原文件 `pkg/server/api/middleware/authorization.go` L34-84：

```go
func (m *authorizationMiddleware) Preprocess(ctx context.Context, methodName string, req any) (context.Context, error) {
	ctx, err := callerContextFromContext(ctx)
	if err != nil {
		return nil, err
	}

	fields := make(logrus.Fields)
	if !rpccontext.CallerIsLocal(ctx) {
		fields[telemetry.CallerAddr] = rpccontext.CallerAddr(ctx).String()
	}
	if id, ok := rpccontext.CallerID(ctx); ok {
		fields[telemetry.CallerID] = id.String()
	}
	// Add request ID to logger, it simplifies debugging when calling batch endpoints
	requestID, err := uuid.NewV4()
	if err != nil {
		return nil, status.Errorf(codes.Internal, "failed to create request ID: %v", err)
	}
	fields[telemetry.RequestID] = requestID.String()

	if len(fields) > 0 {
		ctx = rpccontext.WithLogger(ctx, rpccontext.Logger(ctx).WithFields(fields))
	}

	var deniedDetails *types.PermissionDeniedDetails
	authCtx, allow, err := m.opaAuth(ctx, req, methodName)
	if err != nil {
		statusErr := status.Convert(err)
		if statusErr.Code() != codes.PermissionDenied {
			rpccontext.Logger(ctx).WithError(err).Error("Authorization failure from OPA auth")
			return nil, err
		}

		deniedDetails = deniedDetailsFromStatus(statusErr)
	}
	if allow {
		return authCtx, nil
	}

	st := status.Newf(codes.PermissionDenied, "authorization denied for method %s", methodName)
	if deniedDetails != nil {
		st, err = st.WithDetails(deniedDetails)
		if err != nil {
			return nil, status.Errorf(codes.Internal, "failed to add denied details to error: %v", err)
		}
	}

	deniedErr := st.Err()
	rpccontext.Logger(ctx).WithError(deniedErr).Error("Failed to authenticate caller")
	return nil, deniedErr
}
```

1. `Preprocess` 首先调用 `callerContextFromContext(ctx)`（未归档的 `rpccontext` 辅助）补全调用者上下文；失败直接返回。随后构造日志字段：非本地调用记录 `caller_addr`，有 `CallerID` 时记录 `caller_id`，并生成 UUIDv4 作为 `request_id`；有字段则附加到 logger。
2. 调用 `m.opaAuth(ctx, req, methodName)` 得到 `authCtx` 与 `allow`。若返回错误：非 `PermissionDenied` 时记 Error `Authorization failure from OPA auth` 并返回原错误；若是 `PermissionDenied`，从 status details 提取 `deniedDetails` 后继续进入统一拒绝路径。
3. 若 `allow` 为真返回 `authCtx`；否则构造 `PermissionDenied("authorization denied for method %s")`，有 `deniedDetails` 时附加 details（附加失败返回 Internal），最后以 Error 级别记录 **“Failed to authenticate caller”**（日志文案与授权拒绝语义不完全一致，属于上游固定文本）并返回 `deniedErr`。
4. 静态观察：`opaAuth` 与 `callerContextFromContext` 的具体实现未归档；本文件只能确认授权检查发生在业务 handler 之前的中间件阶段，且拒绝对外统一为 `PermissionDenied`。

## 17. 审计中间件：本地 tracker 字段、Agent 同步读错误专用与 Postprocess 错误审计

原文件 `pkg/server/api/middleware/audit.go` L32-73：

```go
func (m auditLogMiddleware) Preprocess(ctx context.Context, fullMethod string, _ any) (context.Context, error) {
	log := rpccontext.Logger(ctx)
	if rpccontext.CallerIsLocal(ctx) && m.localTrackerEnabled {
		fields, err := fieldsFromTracker(ctx)
		if err != nil {
			return nil, err
		}

		log = log.WithFields(fields)
	}

	var auditLog audit.Logger
	if m.excludeAgentSync && isAgentSyncRead(fullMethod) {
		auditLog = audit.NewErrorOnly(log)
	} else {
		auditLog = audit.New(log)
	}

	ctx = rpccontext.WithAuditLog(ctx, auditLog)

	return ctx, nil
}

func isAgentSyncRead(fullMethod string) bool {
	switch fullMethod {
	case bundlev1.Bundle_GetBundle_FullMethodName,
		bundlev1.Bundle_GetFederatedBundle_FullMethodName,
		entryv1.Entry_GetAuthorizedEntries_FullMethodName,
		entryv1.Entry_SyncAuthorizedEntries_FullMethodName:
		return true
	default:
		return false
	}
}

func (m auditLogMiddleware) Postprocess(ctx context.Context, _ string, _ bool, rpcErr error) {
	if rpcErr != nil {
		if auditLog, ok := rpccontext.AuditLog(ctx); ok {
			auditLog.AuditWithError(rpcErr)
		}
	}
}
```

1. `Preprocess`：若调用者是本地且 `localTrackerEnabled` 为真，则调用 `fieldsFromTracker(ctx)` 取得进程字段并附加到 logger；出错直接返回（例如 `Internal("failed to get peertracker")`）。非本地或未启用 tracker 时不添加 tracker 字段。
2. 选择审计 logger：当 `excludeAgentSync` 为真且 `isAgentSyncRead(fullMethod)` 为真时使用 `audit.NewErrorOnly(log)`，否则 `audit.New(log)`，再通过 `rpccontext.WithAuditLog` 放入上下文。
3. `isAgentSyncRead` 只对四个 RPC 返回真：`Bundle.GetBundle`、`Bundle.GetFederatedBundle`、`Entry.GetAuthorizedEntries`、`Entry.SyncAuthorizedEntries`；与 `doc/logging.md` 的审计排除说明对应。
4. `Postprocess`：若 `rpcErr != nil` 且上下文有 audit logger，则调用 `auditLog.AuditWithError(rpcErr)` 补记错误审计；成功路径的审计由业务 handler 中的 `AuditRPC`/`AddRPCAuditFields` 调用触发（相关 `pkg/server/api/audit` 未归档）。

## 18. 审计本地调用方字段：PeerTracker Watcher、进程查询与存活复核

原文件 `pkg/server/api/middleware/audit.go` L75-102：

```go
func fieldsFromTracker(ctx context.Context) (logrus.Fields, error) {
	fields := make(logrus.Fields)
	watcher, ok := peertracker.WatcherFromContext(ctx)
	if !ok {
		return nil, status.Error(codes.Internal, "failed to get peertracker")
	}
	pID := watcher.PID()

	p, err := process.NewProcess(pID)
	if err != nil {
		return nil, err
	}

	if err := setFields(p, fields); err != nil {
		return nil, err
	}

	// Addr is expected to fail on k8s when "hostPID" is not provided
	addr, _ := getAddr(p)
	if addr != "" {
		fields[telemetry.CallerPath] = addr
	}

	if err := watcher.IsAlive(); err != nil {
		return nil, status.Errorf(codes.Internal, "peertracker fails: %v", err)
	}
	return fields, nil
}
```

1. `fieldsFromTracker` 从上下文取 `peertracker.Watcher`（缺失返回 `Internal("failed to get peertracker")`），用 `watcher.PID()` 得到 PID，再 `process.NewProcess(pID)`（gopsutil）构造进程对象；失败返回原错误。
2. 调用 `setFields(p, fields)`（同文件辅助，未在本节选）填进程相关字段；`getAddr(p)` 取可执行文件路径（错误忽略），若非空则写 `caller_path`；注释说明 Kubernetes 下未设 `hostPID: true` 时取路径可能失败。
3. 最后必须调用 `watcher.IsAlive()` 复核原调用进程仍存活（防 PID 复用/进程退出后误归属）；失败返回 `Internal("peertracker fails: %v")`。
4. 静态观察：审计进程信息依赖于 UDS 端是否启用了 PeerTracker 跟踪（Server endpoints 在 `audit_log_enabled` 时使用 peertracker creds）；若 `fieldsFromTracker` 的进程查询耗时或失败，会直接影响该次请求处理并可能出现在审计错误中。

## 19. Server 配置结构：审计、TTL、联邦、限流、TLS 与实验项

原文件 `cmd/spire-server/cli/run/run.go` L73-139：

```go
type serverConfig struct {
	AdminIDs                     []string             `hcl:"admin_ids" yaml:"admin_ids"`
	AgentTTL                     string               `hcl:"agent_ttl" yaml:"agent_ttl"`
	AuditLogEnabled              bool                 `hcl:"audit_log_enabled" yaml:"audit_log_enabled"`
	AuditLogExcludeAgentSync     bool                 `hcl:"audit_log_exclude_agent_sync" yaml:"audit_log_exclude_agent_sync"`
	BindAddress                  string               `hcl:"bind_address" yaml:"bind_address"`
	BindPort                     int                  `hcl:"bind_port" yaml:"bind_port"`
	CAKeyType                    string               `hcl:"ca_key_type" yaml:"ca_key_type"`
	CASubject                    *caSubjectConfig     `hcl:"ca_subject" yaml:"ca_subject"`
	CATTL                        string               `hcl:"ca_ttl" yaml:"ca_ttl"`
	DataDir                      string               `hcl:"data_dir" yaml:"data_dir"`
	DefaultX509SVIDTTL           string               `hcl:"default_x509_svid_ttl" yaml:"default_x509_svid_ttl"`
	DefaultJWTSVIDTTL            string               `hcl:"default_jwt_svid_ttl" yaml:"default_jwt_svid_ttl"`
	Experimental                 experimentalConfig   `hcl:"experimental" yaml:"experimental"`
	Federation                   *federationConfig    `hcl:"federation" yaml:"federation"`
	DisableJWTSVIDs              bool                 `hcl:"disable_jwt_svids" yaml:"disable_jwt_svids"`
	JWTIssuer                    string               `hcl:"jwt_issuer" yaml:"jwt_issuer"`
	JWTKeyType                   string               `hcl:"jwt_key_type" yaml:"jwt_key_type"`
	LogFile                      string               `hcl:"log_file" yaml:"log_file"`
	LogFileRotation              *log.RotationConfig  `hcl:"log_file_rotation" yaml:"log_file_rotation"`
	LogLevel                     string               `hcl:"log_level" yaml:"log_level"`
	LogFormat                    string               `hcl:"log_format" yaml:"log_format"`
	LogSourceLocation            bool                 `hcl:"log_source_location" yaml:"log_source_location"`
	PruneAttestedNodesExpiredFor string               `hcl:"prune_attested_nodes_expired_for" yaml:"prune_attested_nodes_expired_for"`
	PruneAttestedNodesBatchSize  int                  `hcl:"prune_attested_nodes_batch_size" yaml:"prune_attested_nodes_batch_size"`
	PruneNonReattestableNodes    bool                 `hcl:"prune_tofu_nodes" yaml:"prune_tofu_nodes"`
	ProxyProtocolTrustedCIDRs    []string             `hcl:"proxy_protocol_trusted_cidrs" yaml:"proxy_protocol_trusted_cidrs"`
	RateLimit                    rateLimitConfig      `hcl:"ratelimit" yaml:"ratelimit"`
	SocketPath                   string               `hcl:"socket_path" yaml:"socket_path"`
	TrustDomain                  string               `hcl:"trust_domain" yaml:"trust_domain"`
	MaxAttestedNodeInfoStaleness *string              `hcl:"max_attested_node_info_staleness" yaml:"max_attested_node_info_staleness"`
	TLSConfig                    *tlspolicy.TLSConfig `hcl:"tls_config" yaml:"tls_config"`
	ConfigPath                   string               `yaml:"-"`
	ExpandEnv                    bool                 `yaml:"-"`

	// Undocumented configurables
	ProfilingEnabled bool     `hcl:"profiling_enabled" yaml:"profiling_enabled"`
	ProfilingPort    int      `hcl:"profiling_port"    yaml:"profiling_port"`
	ProfilingFreq    int      `hcl:"profiling_freq"    yaml:"profiling_freq"`
	ProfilingNames   []string `hcl:"profiling_names"   yaml:"profiling_names"`

	UnusedKeyPositions map[string][]token.Pos `hcl:",unusedKeyPositions" yaml:"-"`
}

type experimentalConfig struct {
	EnableYAMLConfig           bool                        `hcl:"-" yaml:"enable_yaml_config"`
	AgentSpiffeIdAsSelector    bool                        `hcl:"agent_spiffe_id_as_selector" yaml:"agent_spiffe_id_as_selector"`
	AllowNonconformingAgentIDs bool                        `hcl:"allow_nonconforming_agent_ids" yaml:"allow_nonconforming_agent_ids"`
	AuthOpaPolicyEngine        *authpolicy.OpaEngineConfig `hcl:"auth_opa_policy_engine" yaml:"auth_opa_policy_engine"`
	CacheReloadInterval        string                      `hcl:"cache_reload_interval" yaml:"cache_reload_interval"`
	FullCacheReloadInterval    string                      `hcl:"full_cache_reload_interval" yaml:"full_cache_reload_interval"`
	EventsBasedCache           bool                        `hcl:"events_based_cache" yaml:"events_based_cache"`
	PruneEventsOlderThan       string                      `hcl:"prune_events_older_than" yaml:"prune_events_older_than"`
	EventTimeout               string                      `hcl:"event_timeout" yaml:"event_timeout"`
	SQLTransactionTimeout      string                      `hcl:"sql_transaction_timeout" yaml:"sql_transaction_timeout"`
	RequirePQKEM               bool                        `hcl:"require_pq_kem" yaml:"require_pq_kem"`
	EnableWITSVIDs             bool                        `hcl:"enable_wit_svids" yaml:"enable_wit_svids"`
	WITKeyType                 string                      `hcl:"wit_key_type" yaml:"wit_key_type"`
	WITIssuer                  string                      `hcl:"wit_issuer" yaml:"wit_issuer"`
	DefaultWITSVIDTTL          string                      `hcl:"default_wit_svid_ttl" yaml:"default_wit_svid_ttl"`

	Flags fflag.RawConfig `hcl:"feature_flags" yaml:"feature_flags"`

	NamedPipeName string `hcl:"named_pipe_name" yaml:"named_pipe_name"`

	UnusedKeyPositions map[string][]token.Pos `hcl:",unusedKeyPositions" yaml:"-"`
}
```

1. `serverConfig` 覆盖主要运行参数：`admin_ids`、`agent_ttl`、`audit_log_enabled`、`audit_log_exclude_agent_sync`、`bind_address`/`bind_port`、`ca_key_type`、`ca_subject`、`ca_ttl`、`data_dir`、`default_x509_svid_ttl`、`default_jwt_svid_ttl`。
2. 其他字段：`experimental`、`federation`、`disable_jwt_svids`、`jwt_issuer`、`jwt_key_type`、日志相关（`log_file`、`log_file_rotation`、`log_level`、`log_format`、`log_source_location`）、节点清理项（`prune_attested_nodes_expired_for`、`prune_attested_nodes_batch_size`、`prune_tofu_nodes`）、`proxy_protocol_trusted_cidrs`、`ratelimit`、`socket_path`、`trust_domain`、`max_attested_node_info_staleness`、`tls_config`。
3. 未文档化项包括 `profiling_enabled`、`profiling_port`、`profiling_freq`、`profiling_names`；HCL 标签与 YAML 标签同时定义（`enable_yaml_config` 仅 YAML 标签）。
4. `experimentalConfig`（L117-139）包含 `enable_yaml_config`、`agent_spiffe_id_as_selector`、`allow_nonconforming_agent_ids`、`auth_opa_policy_engine`、缓存重载（`cache_reload_interval`、`full_cache_reload_interval`、`events_based_cache`、`prune_events_older_than`、`event_timeout`）、`sql_transaction_timeout`、`require_pq_kem`、WIT 相关（`enable_wit_svids`、`wit_key_type`、`wit_issuer`、`default_wit_svid_ttl`）、`feature_flags`、`named_pipe_name`。
5. 检测价值：`admin_ids`、`allow_nonconforming_agent_ids`、`agent_spiffe_id_as_selector`、`proxy_protocol_trusted_cidrs`、`insecure`/bootstrap 等相关配置项直接改变信任边界，是配置审计重点（Agent 侧对应字段见第 21 节）。

## 20. Server 启动 TTL 兼容检查：不兼容时输出 shortened_lifetime 告警

原文件 `cmd/spire-server/cli/run/run.go` L648-719：

```go
	// If the configured TTLs can lead to surprises, then do our best to log an
	// accurate message and guide the user to resolution
	type ttlCheck struct {
		name string
		ttl  time.Duration
	}
	ttlChecks := []ttlCheck{
		{
			name: "default_x509_svid_ttl",
			ttl:  sc.X509SVIDTTL,
		},
		{
			name: "default_jwt_svid_ttl",
			ttl:  sc.JWTSVIDTTL,
		},
		{
			name: "default_wit_svid_ttl",
			ttl:  sc.WITSVIDTTL,
		},
	}
	if sc.AgentTTL != 0 {
		ttlChecks = append(ttlChecks, ttlCheck{
			name: "agent_ttl",
			ttl:  sc.AgentTTL,
		})
	}

	for _, ttlCheck := range ttlChecks {
		if !hasCompatibleTTL(sc.CATTL, ttlCheck.ttl) {
			var message string

			switch {
			case ttlCheck.ttl < ca.MaxSVIDTTL():
				// TTL is smaller than our cap, but the CA TTL
				// is not large enough to accommodate it
				message = fmt.Sprintf("%s is too high for the configured "+
					"ca_ttl value. SVIDs with shorter lifetimes may "+
					"be issued. Please set %s to %v or less, or the ca_ttl "+
					"to %v or more, to guarantee the full %s lifetime "+
					"when CA rotations are scheduled.",
					ttlCheck.name, ttlCheck.name, printMaxSVIDTTL(sc.CATTL), printMinCATTL(ttlCheck.ttl), ttlCheck.name,
				)
			case sc.CATTL < ca.MinCATTLForSVIDTTL(ca.MaxSVIDTTL()):
				// TTL is larger than our cap, it needs to be
				// decreased no matter what. Additionally, the CA TTL is
				// too small to accommodate the maximum SVID TTL.
				message = fmt.Sprintf("%s is too high and "+
					"the ca_ttl is too low. SVIDs with shorter lifetimes "+
					"may be issued. Please set %s to %v or less, and the "+
					"ca_ttl to %v or more, to guarantee the full %s "+
					"lifetime when CA rotations are scheduled.",
					ttlCheck.name, ttlCheck.name, printDuration(ca.MaxSVIDTTL()), printMinCATTL(ca.MaxSVIDTTL()), ttlCheck.name,
				)
			default:
				// TTL is larger than our cap and needs to be
				// decreased.
				message = fmt.Sprintf("%s is too high. SVIDs with shorter "+
					"lifetimes may be issued. Please set %s to %v or less "+
					"to guarantee the full %s lifetime when CA rotations "+
					"are scheduled.",
					ttlCheck.name, ttlCheck.name, printMaxSVIDTTL(sc.CATTL), ttlCheck.name,
				)
			}
			sc.Log.WithFields(logrus.Fields{
				telemetry.Alert:        true,
				telemetry.AlertType:    telemetry.ShortenedLifetimeAlertType,
				telemetry.TTLName:      ttlCheck.name,
				telemetry.RequestedTTL: ttlCheck.ttl.Seconds(),
				telemetry.MaxTTL:       ca.MaxSVIDTTLForCATTL(sc.CATTL).Seconds(),
				telemetry.CATTL:        sc.CATTL.Seconds(),
			}).Warn(message)
		}
```

1. 代码构造 `ttlChecks` 列表，逐项检查 `default_x509_svid_ttl`、`default_jwt_svid_ttl`、`default_wit_svid_ttl`，若 `agent_ttl` 非零也加入；对每个 TTL 调用 `hasCompatibleTTL(sc.CATTL, ttlCheck.ttl)`。
2. 不兼容时根据三类情形选择提示文案：TTL 小于上限但 `ca_ttl` 不足以容纳（建议降低 TTL 或提高 `ca_ttl`）；TTL 大于上限且 `ca_ttl` 也过小；TTL 大于上限只需降低 TTL。文案引用 `ca.MaxSVIDTTL()`、`ca.MinCATTLForSVIDTTL`、`printMaxSVIDTTL` 等（`ca/lifetime` 未归档）。
3. 最终以 `Warn` 输出结构化字段：`alert=true`、`alert_type=shortened_lifetime`、`ttl_name`、`requested_ttl`、`max_ttl`（`ca.MaxSVIDTTLForCATTL(sc.CATTL).Seconds()`）与 `ca_ttl`。
4. 静态观察：这是启动期告警，不阻止 Server 启动；它解释了运行日志中 `shortened_lifetime` 的一种固定来源。检测上可把该告警与随后短寿命证书关联到具体配置的 TTL 名称。

## 21. Agent 配置结构：引导、加入令牌、本地 API、委托与缓存

原文件 `cmd/spire-agent/cli/run/run.go` L77-126：

```go
type agentConfig struct {
	DataDir                       string              `hcl:"data_dir" yaml:"data_dir"`
	AdminSocketPath               string              `hcl:"admin_socket_path" yaml:"admin_socket_path"`
	InsecureBootstrap             bool                `hcl:"insecure_bootstrap" yaml:"insecure_bootstrap"`
	RebootstrapMode               string              `hcl:"rebootstrap_mode" yaml:"rebootstrap_mode"`
	RebootstrapDelay              string              `hcl:"rebootstrap_delay" yaml:"rebootstrap_delay"`
	JoinToken                     string              `hcl:"join_token" yaml:"join_token"`
	JoinTokenFile                 string              `hcl:"join_token_file" yaml:"join_token_file"`
	LogFile                       string              `hcl:"log_file" yaml:"log_file"`
	LogFileRotation               *log.RotationConfig `hcl:"log_file_rotation" yaml:"log_file_rotation"`
	LogFormat                     string              `hcl:"log_format" yaml:"log_format"`
	LogLevel                      string              `hcl:"log_level" yaml:"log_level"`
	LogSelectors                  []string            `hcl:"log_selectors" yaml:"log_selectors"`
	LogSourceLocation             bool                `hcl:"log_source_location" yaml:"log_source_location"`
	SDS                           sdsConfig           `hcl:"sds" yaml:"sds"`
	ServerAddress                 string              `hcl:"server_address" yaml:"server_address"`
	ServerPort                    int                 `hcl:"server_port" yaml:"server_port"`
	SocketPath                    string              `hcl:"socket_path" yaml:"socket_path"`
	DisableWorkloadAPI            bool                `hcl:"disable_workload_api" yaml:"disable_workload_api"`
	DisableSDSAPI                 bool                `hcl:"disable_sds_api" yaml:"disable_sds_api"`
	AgentSVIDKeyType              string              `hcl:"agent_svid_key_type" yaml:"agent_svid_key_type"`
	WorkloadX509SVIDKeyType       string              `hcl:"workload_x509_svid_key_type" yaml:"workload_x509_svid_key_type"`
	TrustBundleFormat             string              `hcl:"trust_bundle_format" yaml:"trust_bundle_format"`
	TrustBundlePath               string              `hcl:"trust_bundle_path" yaml:"trust_bundle_path"`
	TrustBundleSpiffeWorkloadAPI  string              `hcl:"trust_bundle_spiffe_workload_api" yaml:"trust_bundle_spiffe_workload_api"`
	TrustBundleUnixSocket         string              `hcl:"trust_bundle_unix_socket" yaml:"trust_bundle_unix_socket"`
	TrustBundleURL                string              `hcl:"trust_bundle_url" yaml:"trust_bundle_url"`
	TrustDomain                   string              `hcl:"trust_domain" yaml:"trust_domain"`
	AllowUnauthenticatedVerifiers bool                `hcl:"allow_unauthenticated_verifiers" yaml:"allow_unauthenticated_verifiers"`
	AllowedForeignJWTClaims       []string            `hcl:"allowed_foreign_jwt_claims" yaml:"allowed_foreign_jwt_claims"`
	AvailabilityTarget            string              `hcl:"availability_target" yaml:"availability_target"`
	X509SVIDCacheMaxSize          int                 `hcl:"x509_svid_cache_max_size" yaml:"x509_svid_cache_max_size"`
	JWTSVIDCacheMaxSize           int                 `hcl:"jwt_svid_cache_max_size" yaml:"jwt_svid_cache_max_size"`

	AuthorizedDelegates []string `hcl:"authorized_delegates" yaml:"authorized_delegates"`

	TLSConfig *tlspolicy.TLSConfig `hcl:"tls_config" yaml:"tls_config"`

	ConfigPath string `yaml:"-"`
	ExpandEnv  bool   `yaml:"-"`

	// Undocumented configurables
	ProfilingEnabled bool               `hcl:"profiling_enabled" yaml:"profiling_enabled"`
	ProfilingPort    int                `hcl:"profiling_port"    yaml:"profiling_port"`
	ProfilingFreq    int                `hcl:"profiling_freq"    yaml:"profiling_freq"`
	ProfilingNames   []string           `hcl:"profiling_names"   yaml:"profiling_names"`
	Experimental     experimentalConfig `hcl:"experimental"      yaml:"experimental"`

	UnusedKeyPositions map[string][]token.Pos `hcl:",unusedKeyPositions" yaml:"-"`
}
```

1. 基础路径/日志：`data_dir`、`admin_socket_path`、日志相关字段（`log_file`、`log_format`、`log_level`、`log_selectors`、`log_source_location`）。
2. 引导与证明：`insecure_bootstrap`、`rebootstrap_mode`、`rebootstrap_delay`、`join_token`、`join_token_file`、`server_address`、`server_port`、`trust_domain`、`trust_bundle_format`、`trust_bundle_path`、`trust_bundle_spiffe_workload_api`、`trust_bundle_unix_socket`、`trust_bundle_url`。
3. 本机 API 与密钥：`socket_path`、`disable_workload_api`、`disable_sds_api`、`sds`（SDS 配置段）、`agent_svid_key_type`、`workload_x509_svid_key_type`。
4. 身份/委托相关：`allow_unauthenticated_verifiers`、`allowed_foreign_jwt_claims`、`availability_target`、`authorized_delegates`；缓存：`x509_svid_cache_max_size`、`jwt_svid_cache_max_size`。
5. 另有 `tls_config`、未文档化的 `profiling_*` 与 `experimental`（`sync_interval`、`broker`、`ratelimit`、`use_xds` 等，后续结构定义未在本节选）；静态上 `join_token` 直接在配置中可出现，检测需注意配置文件/进程参数暴露。

## 22. `spire-server token generate` CLI：可选 SPIFFE ID 与默认 TTL 600

原文件 `cmd/spire-server/cli/token/generate.go` L44-84：

```go
func (g *generateCommand) Run(ctx context.Context, _ *commoncli.Env, serverClient serverutil.ServerClient) error {
	id, err := getID(g.SpiffeID)
	if err != nil {
		return err
	}
	ttl, err := util.CheckedCast[int32](g.TTL)
	if err != nil {
		return fmt.Errorf("invalid value for TTL: %w", err)
	}

	c := serverClient.NewAgentClient()
	resp, err := c.CreateJoinToken(ctx, &agentv1.CreateJoinTokenRequest{
		AgentId: id,
		Ttl:     ttl,
	})
	if err != nil {
		return err
	}
	return g.printer.PrintProto(resp)
}

func getID(spiffeID string) (*prototypes.SPIFFEID, error) {
	if spiffeID == "" {
		return nil, nil
	}

	id, err := spiffeid.FromString(spiffeID)
	if err != nil {
		return nil, err
	}
	return &prototypes.SPIFFEID{
		TrustDomain: id.TrustDomain().Name(),
		Path:        id.Path(),
	}, nil
}

func (g *generateCommand) AppendFlags(fs *flag.FlagSet) {
	fs.IntVar(&g.TTL, "ttl", 600, "Token TTL in seconds")
	fs.StringVar(&g.SpiffeID, "spiffeID", "", "Additional SPIFFE ID to assign the token owner (optional)")
	cliprinter.AppendFlagWithCustomPretty(&g.printer, fs, g.env, g.prettyPrintGenerate)
}
```

1. `Run` 先通过 `getID(g.SpiffeID)` 把可选 `-spiffeID` 解析为 `SPIFFEID{TrustDomain, Path}`（空字符串返回 nil）；解析失败直接返回错误；TTL 经 `util.CheckedCast[int32]` 转换，溢出/非法返回错误。
2. 调用 `serverClient.NewAgentClient().CreateJoinToken(ctx, &CreateJoinTokenRequest{AgentId: id, Ttl: ttl})`，成功后通过 printer 输出响应（token 与到期时间）。
3. `AppendFlags` 定义 `-ttl` 默认 **600** 秒与 `-spiffeID`（“Additional SPIFFE ID to assign the token owner (optional)”）；命令行未在此处校验 TTL 下限（由 Server API 校验 `Ttl >= 1`）。
4. 静态观察：`getID` 接受任意合法 SPIFFE ID 字符串，未要求路径位于 `/spire/agent/...`；Server 侧随后还会校验信任域与节点证明器路径规则（第 01 篇）。若 CLI 指定了 `-spiffeID`，还会触发自动注册条目创建。

## 23. `entry update` 参数：条目字段、additional attributes 的显式设置标志

原文件 `cmd/spire-server/cli/entry/update.go` L103-140：

```go
func (c *updateCommand) AppendFlags(f *flag.FlagSet) {
	f.StringVar(&c.entryID, "entryID", "", "The Registration Entry ID of the record to update")
	f.StringVar(&c.parentID, "parentID", "", "The SPIFFE ID of this record's parent")
	f.StringVar(&c.spiffeID, "spiffeID", "", "The SPIFFE ID that this record represents")
	f.IntVar(&c.x509SvidTTL, "x509SVIDTTL", 0, "The lifetime, in seconds, for x509-SVIDs issued based on this registration entry.")
	f.IntVar(&c.jwtSvidTTL, "jwtSVIDTTL", 0, "The lifetime, in seconds, for JWT-SVIDs issued based on this registration entry.")
	f.StringVar(&c.path, "data", "", "Path to a file containing registration JSON (optional). If set to '-', read the JSON from stdin.")
	f.Var(&c.selectors, "selector", "A colon-delimited type:value selector. Can be used more than once")
	f.Var(&c.federatesWith, "federatesWith", "SPIFFE ID of a trust domain to federate with. Can be used more than once")
	f.BoolVar(&c.admin, "admin", false, "If set, the SPIFFE ID in this entry will be granted access to the SPIRE Server's management APIs")
	f.BoolVar(&c.downstream, "downstream", false, "A boolean value that, when set, indicates that the entry describes a downstream SPIRE server")
	f.BoolVar(&c.storeSVID, "storeSVID", false, "A boolean value that, when set, indicates that the resulting issued SVID from this entry must be stored through an SVIDStore plugin")
	f.Int64Var(&c.entryExpiry, "entryExpiry", 0, "An expiry, from epoch in seconds, for the resulting registration entry to be pruned")
	f.Var(&c.dnsNames, "dns", "A DNS name that will be included in SVIDs issued based on this entry, where appropriate. Can be used more than once")
	f.StringVar(&c.hint, "hint", "", "The entry hint, used to disambiguate entries with the same SPIFFE ID")
	f.BoolFunc("disableX509SVIDPrefetch", "A boolean value that, when set, disables prefetching X509 SVID for this entry",
		func(s string) error {
			v, err := strconv.ParseBool(s)
			if err != nil {
				return err
			}
			c.disableX509SVIDPrefetchSet = true
			c.disableX509SVIDPrefetch = v
			c.additionalAttributesSet = true
			return nil
		})
	f.BoolFunc("jwtSVIDIncludeJTI", "A boolean value that, when set, includes a unique 'jti' claim in JWT-SVIDs issued for this entry and bypasses the agent JWT-SVID cache",
		func(s string) error {
			v, err := strconv.ParseBool(s)
			if err != nil {
				return err
			}
			c.jwtSVIDIncludeJTISet = true
			c.jwtSVIDIncludeJTI = v
			c.additionalAttributesSet = true
			return nil
		})
	cliprinter.AppendFlagWithCustomPretty(&c.printer, f, c.env, prettyPrintUpdate)
```

1. 基础参数：`-entryID`、`-parentID`、`-spiffeID`、`-x509SVIDTTL`、`-jwtSVIDTTL`、`-data`（JSON 文件或 `-` 从 stdin 读）、`-selector`（可重复）、`-federatesWith`（可重复）、`-admin`、`-downstream`、`-storeSVID`、`-entryExpiry`、`-dns`（可重复）、`-hint`。
2. `-admin` 描述明确“granted access to SPIRE Server's management APIs”，`-downstream` 标识下游 SPIRE server，`-storeSVID` 表示必须通过 SVIDStore 插件存储。
3. 两个自定义 `BoolFunc` 参数 `-disableX509SVIDPrefetch` 与 `-jwtSVIDIncludeJTI` 除了解析布尔值外，还设置 `disableX509SVIDPrefetchSet`/`jwtSVIDIncludeJTISet` 与 `additionalAttributesSet=true`，用于区分“未指定”与“显式设为 false”。
4. 静态观察：这些标志能创建/更新高权限条目（admin、downstream、storeSVID、联邦），应结合审计与 Server 写接口日志观察；参数本身没有本地授权检查，依赖连接 Server 的调用者身份与 OPA 策略。

## 24. `entry update` 合并 AdditionalAttributes：避免部分 CLI 更新清零未指定字段

原文件 `cmd/spire-server/cli/entry/update.go` L161-201：

```go
	// When any AdditionalAttributes flag is supplied via command-line (i.e. not
	// -data), fetch the existing entry to preserve the attributes the user did
	// not specify. The protobuf AdditionalAttributes message has no per-field
	// mask, so without this merge step a partial CLI update would clobber the
	// unspecified attributes with their zero values.
	if c.path == "" && c.additionalAttributesSet {
		existing, err := client.GetEntry(ctx, &entryv1.GetEntryRequest{Id: c.entryID})
		if err != nil {
			return fmt.Errorf("failed to fetch existing entry to merge additional attributes: %w", err)
		}
		mergeAdditionalAttributes(entries[0], existing, c.disableX509SVIDPrefetchSet, c.jwtSVIDIncludeJTISet)
	}

	resp, err := updateEntries(ctx, client, entries)
	if err != nil {
		return err
	}

	return c.printer.PrintProto(resp)
}

// mergeAdditionalAttributes preserves existing AdditionalAttributes by cloning
// them first and then overriding only the fields explicitly set on the command
// line. A nil existing.AdditionalAttributes is treated as zero.
func mergeAdditionalAttributes(e, existing *types.Entry, disablePrefetchSet, includeJTISet bool) {
	requestedAttrs := e.GetAdditionalAttributes()
	existingAttrs := existing.GetAdditionalAttributes()

	if existingAttrs != nil {
		e.AdditionalAttributes = proto.Clone(existingAttrs).(*types.Entry_AdditionalAttributes)
	} else if e.AdditionalAttributes == nil {
		e.AdditionalAttributes = &types.Entry_AdditionalAttributes{}
	}

	if disablePrefetchSet {
		e.AdditionalAttributes.DisableX509SvidPrefetch = requestedAttrs.GetDisableX509SvidPrefetch()
	}
	if includeJTISet {
		e.AdditionalAttributes.JwtSvidIncludeJti = requestedAttrs.GetJwtSvidIncludeJti()
	}
}
```

1. 注释说明：当任一 AdditionalAttributes 参数通过命令行提供（即不是 `-data`），且 protobuf 的 AdditionalAttributes 没有逐字段掩码时，若不先拉取旧条目合并，部分更新会把未指定的属性覆盖为零值。
2. 因此当 `c.path == "" && c.additionalAttributesSet` 时，先调用 `client.GetEntry` 获取现有条目（失败包装为 `failed to fetch existing entry to merge additional attributes`），再调用 `mergeAdditionalAttributes(entries[0], existing, ...)`。
3. `mergeAdditionalAttributes` 先克隆 existing 的 AdditionalAttributes（nil 则创建空消息），然后仅当 `disablePrefetchSet` 为真时覆盖 `DisableX509SvidPrefetch`，仅当 `includeJTISet` 为真时覆盖 `JwtSvidIncludeJti`；未指定字段保持旧值。
4. 静态观察：`GetEntry` 与 `UpdateEntry` 是两次独立 RPC（非原子），并发修改同一 entry 时合并结果可能覆盖他人的并发变更；这是 CLI 侧最终一致窗口，检测证据应结合两个 RPC 的 request_id/时间顺序。

## 25. `spire-agent api fetch x509`：取一次响应并落盘证书/私钥/bundle

原文件 `cmd/spire-agent/cli/api/fetch_x509.go` L66-120：

```go
func (c *fetchX509Command) fetchX509SVID(ctx context.Context, client *workloadClient) (*workload.X509SVIDResponse, error) {
	ctx, cancel := client.prepareContext(ctx)
	defer cancel()

	stream, err := client.FetchX509SVID(ctx, &workload.X509SVIDRequest{})
	if err != nil {
		return nil, err
	}

	return stream.Recv()
}

func (c *fetchX509Command) writeResponse(svids []*X509SVID) error {
	for i, svid := range svids {
		svidPath := path.Join(c.writePath, fmt.Sprintf("svid.%v.pem", i))
		keyPath := path.Join(c.writePath, fmt.Sprintf("svid.%v.key", i))
		bundlePath := path.Join(c.writePath, fmt.Sprintf("bundle.%v.pem", i))

		c.env.Printf("Writing SVID #%d to file %s.\n", i, svidPath)
		err := c.writeCerts(svidPath, svid.Certificates)
		if err != nil {
			return err
		}

		c.env.Printf("Writing key #%d to file %s.\n", i, keyPath)
		err = c.writeKey(keyPath, svid.PrivateKey)
		if err != nil {
			return err
		}

		c.env.Printf("Writing bundle #%d to file %s.\n", i, bundlePath)
		err = c.writeCerts(bundlePath, svid.Bundle)
		if err != nil {
			return err
		}

		// sort and write the keys by trust domain so the output is consistent
		federatedDomains := make([]string, 0, len(svid.FederatedBundles))
		for trustDomain := range svid.FederatedBundles {
			federatedDomains = append(federatedDomains, trustDomain)
		}
		sort.Strings(federatedDomains)

		for j, trustDomain := range federatedDomains {
			bundlePath := path.Join(c.writePath, fmt.Sprintf("federated_bundle.%d.%d.pem", i, j))
			c.env.Printf("Writing federated bundle #%d for trust domain %s to file %s.\n", j, trustDomain, bundlePath)
			err = c.writeCerts(bundlePath, svid.FederatedBundles[trustDomain])
			if err != nil {
				return err
			}
		}
	}

	return nil
}
```

1. `fetchX509SVID` 通过 `client.prepareContext(ctx)` 准备带超时的上下文，打开 `FetchX509SVID` 流并只调用一次 `stream.Recv()` 返回首个响应（不作为长期循环客户端）。
2. `writeResponse` 遍历响应中的 SVID：每个 SVID 分别写 `svid.<i>.pem`（证书链）、`svid.<i>.key`（私钥）、`bundle.<i>.pem`（该 SVID 的 bundle），并打印写入路径。
3. 对 `FederatedBundles`，先把信任域名排序（保证输出稳定），再写 `federated_bundle.<i>.<j>.pem`；任何写入失败立即返回错误并停止后续文件。
4. 静态观察：`writeCerts`/`writeKey` 的实际文件权限与格式化在 L122-154（未在本节选；主文说明证书用 `WritePubliclyReadableFile`、私钥用 `WritePrivateFile`）。CLI 会在本地生成明文私钥文件，检测上可通过文件系统事件与文件名模式观察。

## 26. 审计日志字段：type/request_id/status 与 UDS/TLS 调用方字段

原文件 `doc/logging.md` L7-40：

```markdown
SPIRE Server can be configured to emit audit logs through the [audit_log_enabled](spire_server.md#server-configuration-file) configuration. Audit logs are sent to the same output as regular logs.

When audit logging is enabled, [audit_log_exclude_agent_sync](spire_server.md#server-configuration-file) can omit successful `GetBundle`, `GetFederatedBundle`, `GetAuthorizedEntries`, and `SyncAuthorizedEntries` RPC audit records regardless of caller identity. Error audit records are retained.

### Fields

Each entry contains fields related with the provided request to each endpoint. It also contains audit log specific fields that provide additional information.

| Key            | Description                                                                                                                                        | Values           |
|----------------|----------------------------------------------------------------------------------------------------------------------------------------------------|------------------|
| type           | Constant value that is used to identify that the current entry is an audit log.                                                                    | audit            |
| request_id     | A uuid that identifies the current call. It is useful for batch operations that can emit multiple audit logs, one per each operation that is done. |                  |
| status         | Indicates if the call was successful or not.                                                                                                       | [error, success] |
| status_code    | In case of an error, contains the gRPC status code.                                                                                                |                  |
| status_message | In case of an error, contains the error returned to the caller.                                                                                    |                  |

The following fields are provided to identify the caller.

#### Endpoints listening on UDS

> **_NOTE:_**  In order to enable audit log in Kubernetes for calls done on UDS endpoints, `hostPID: true` is required in the SPIRE Server node.

| Key         | Description              |
|-------------|--------------------------|
| caller_uid  | Caller user ID.          |
| caller_gid  | Caller group ID.         |
| caller_path | Caller binary file path. |

#### Endpoints listening on TLS ports

| Key         | Description                                                                   |
|-------------|-------------------------------------------------------------------------------|
| caller_addr | Caller IP address.                                                            |
| caller_id   | SPIFFE ID extracted from the X.509 certificate presented by the caller.       |
```

1. 审计日志由 `audit_log_enabled` 控制，输出到与普通日志相同的位置；`audit_log_exclude_agent_sync` 可忽略成功的 `GetBundle`、`GetFederatedBundle`、`GetAuthorizedEntries`、`SyncAuthorizedEntries` 四个 RPC 的审计，不区分调用者身份，但**错误审计仍保留**（与第 17 节代码一致）。
2. 通用审计字段：`type=audit`、`request_id`（UUID，用于批处理多条审计的关联）、`status`（`error`/`success`）、`status_code`、`status_message`（错误时含 gRPC code 与消息）。
3. 调用方字段按端点类型区分：UDS 端点为 `caller_uid`、`caller_gid`、`caller_path`；文档注明 Kubernetes 中要对 UDS 端点启用审计，SPIRE Server 节点需 `hostPID: true`。
4. TLS 端点为 `caller_addr`（IP）与 `caller_id`（来自所出示 X.509 证书的 SPIFFE ID）；若 TLS 客户端未出示证书（参见 RequestClientCert 与校验回调），`caller_id` 可能缺失或由后续拒绝体现。

## 27. 告警标记字段与五类告警、Agent identity 条件

原文件 `doc/logging.md` L42-74：

```markdown
## Alert markers

Some log records include fields identifying conditions that may require operator action. These markers make the records easier to find and route in log monitoring systems:

| Field | Meaning |
| --- | --- |
| `alert` | Set to `true` on records marked for operator attention. |
| `alert_type` | Identifies the category of the condition. |
| `alert_condition` | Names the specific condition within the category. Only set on some alert types, such as `agent_identity`. |

Filter on `alert=true` to find marked records, and use `alert_type` to distinguish the conditions you want to monitor. The fields are present in both text and JSON output, and normal `log_level` filtering applies.

The following alert types are currently emitted:

| Alert type | Component | Meaning |
| --- | --- | --- |
| `agent_identity` | Agent | A condition affecting the agent's own identity. The `alert_condition` field names which one; see [agent identity conditions](#agent-identity-conditions). |
| `deprecated_config` | Server and Agent | A deprecated configuration setting or behavior is in use. See [upgrade guidance](upgrading.md#configuration-and-behavior-compatibility). |
| `deprecated_service` | Server and Agent | A plugin implements a deprecated service interface. See [plugin interface compatibility](upgrading.md#interface-compatibility). |
| `shortened_lifetime` | Server | Requested credential lifetimes may be shortened, or CA rotation is constrained by usable certificate lifetimes. See [CA and SVID lifetimes](spire_server.md#ca-and-svid-lifetimes). |
| `synchronize` | Agent | The agent has failed to synchronize with the server for at least the maximum sync retry interval (the `max_interval` of [`sync_retry_backoff`](spire_agent.md#sync-retry-backoff)). The record includes `last_sync`, the time of the last successful synchronization. Single failures within that interval are logged without the alert fields. |

### Agent identity conditions

Records with `alert_type=agent_identity` carry one of these `alert_condition` values:

| Alert condition | Meaning |
| --- | --- |
| `svid_expired` | The agent SVID expired and the agent couldn't renew it or re-attest. The agent stops. If the server rejected the renewal with a ban or a re-attest request, the record is `agent_banned` or `reattestation_failed` instead. |
| `agent_banned` | The server reports the agent as banned. The agent removes its SVID and shuts down. |
| `reattestation_required` | The server asked the agent to re-attest while the agent was starting up. The agent removes its SVID and shuts down without attempting re-attestation. |
| `reattestation_failed` | The server asked the running agent to re-attest and re-attestation failed. The agent removes its SVID and shuts down. |
| `rebootstrap` | The agent's trust bundle and the server have disagreed for longer than `rebootstrap_delay`, so the agent is rebootstrapping its trust bundle on its own, as allowed by `rebootstrap_mode`. No action is needed unless this repeats. |
```

1. 告警字段：`alert`（关注记录设为 true）、`alert_type`（类别）、`alert_condition`（类别内具体条件，仅部分类别设置，如 `agent_identity`）。文档说明可按 `alert=true` 过滤并用 `alert_type` 区分监控条件，字段同时出现在 text 与 JSON 输出中，并受 `log_level` 过滤。
2. 五个 `alert_type`：`agent_identity`（Agent 自身身份问题）、`deprecated_config`（配置/行为弃用）、`deprecated_service`（插件实现弃用接口）、`shortened_lifetime`（请求的凭据寿命可能被缩短或 CA 轮换受证书可用寿命约束）、`synchronize`（Agent 与 Server 同步失败达到同步重试最大间隔，带 `last_sync`）。
3. `agent_identity` 的 `alert_condition`：`svid_expired`（SVID 到期且无法续期/重证明，Agent 停止；若 Server 以 ban 或要求重证明拒绝，则分别记 `agent_banned`/`reattestation_failed`）、`agent_banned`（Server 报封禁，删除 SVID 并停止）、`reattestation_required`（启动时 Server 要求重证明，删除 SVID 并停止，不尝试重证明）、`reattestation_failed`（运行中重证明失败后删除 SVID 并停止）、`rebootstrap`（信任 bundle 与 Server 不一致超过 `rebootstrap_delay`，按 `rebootstrap_mode` 自行重新引导，重复出现才需处理）。
4. 检测价值：这些字段是固定源码中的结构化日志契约（比如 `svid_expired`/`synchronize`），但具体字段输出还受日志级别过滤与部署管道影响；文档本身未说明日志是否 JSON 转义或自定义字段被裁剪。

## 28. 实验性 YAML 配置：锚点/别名限制、禁止 null 条目与 `-expandEnv`

原文件 `doc/yaml_configuration.md` L27-31：

```markdown
Anchors, aliases and merge keys (`<<`) can be used. Aliases that refer to themselves, or that expand into an excessively large document, are rejected. A configuration file must contain a single YAML document.

Entries of a map or list that hold options, such as the clusters of `k8s_psat`, must not be null. An entry written without a value (e.g. `prod:`) is rejected; use an empty mapping (`{}`) for an entry without options.

The `-expandEnv` flag is supported for YAML configuration files in the same way as for HCL.
```

1. YAML 支持锚点、别名与合并键（`<<`）；自引用别名或展开后过大的文档会被拒绝，且一个配置文件只能包含单个 YAML 文档。
2. 持有选项的 map/list 条目不能为 null：例如写成 `prod:`（无值）会被拒绝，必须用空映射 `{}` 表示无选项条目；这对 `k8s_psat` 的 clusters 等嵌套结构尤其重要。
3. `-expandEnv` 对 YAML 配置文件与 HCL 的行为一致，即环境变量展开同样适用于 YAML。
4. 静态观察：结合本文档前文，YAML 支持仍是实验特性，需在 `experimental.enable_yaml_config: true` 时才被接受；YAML 解析/展开由未归档的配置加载库实现，本专题只确认文档声明，未执行任何配置解析或加载测试。
