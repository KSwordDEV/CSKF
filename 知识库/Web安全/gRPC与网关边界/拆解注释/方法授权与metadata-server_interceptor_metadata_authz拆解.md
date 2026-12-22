# 方法授权与 metadata：server、interceptor、metadata 与 authz 拆解

本篇把「方法路径如何进入授权点」与「metadata 如何成为授权上下文」两条链合并核对，覆盖 `grpc-go/server.go`、`interceptor.go`、`metadata/metadata.go`、`authz/grpc_authz_server_interceptors.go` 与 `grpc-gateway/runtime/context.go`、`mux.go`。行号对应 [上游原文](../上游原文/README.md) 中的固定提交。

## 1. 服务注册与按方法分发

`server.go:781-790` 的 `RegisterService` 校验 handler 实现 `sd.HandlerType`，再调用 `register`。`:792-821` 的 `register` 做三件事：禁止 `Serve` 之后注册（`:796-798`）、禁止重复服务名（`:799-801`）、把一元 `sd.Methods` 统一包装成 `StreamDesc{Handler: s.wrapUnaryHandler(d), ServerStreams: false, ClientStreams: false}`（`:811-819`），与 `sd.Streams` 一起存入 `info.streams`（`:807-810,820`）。因此**一元与流式 RPC 共用同一分发表与拦截器框架**。

`server.go:1540-1626` 的 `handleStream`：
- `:1541-1542` 取 `stream.Context()` 并附加 server；
- `:1595-1601` 以 `srv, knownService := s.services[service]` 与 `srv.streams[method]` 查找目标 `StreamDesc`；
- `:1602-1606` 若设置了 `unknownStreamDesc` 则走该处理器（可用于统一拦截未知方法，但也能成为信息暴露面）；
- `:1607-1626` 否则按 `unknown service %v` 或 `unknown method %v for service %v` 写 `codes.Unimplemented`，其中 `service`/`method` 来自 `:path` 解析结果。

`:1522-1538` 的 `handleMalformedMethodName` 对畸形方法名写 `codes.Unimplemented` 并附原方法名文本。注意：**分发层只决定“有没有这个方法”，不决定“调用者能不能用它”**。

## 2. 拦截器链是方法授权的主落点

`server.go:1209-1228` 的 `chainUnaryServerInterceptors` 将 `opts.unaryInt` 放在 `opts.chainUnaryInts` 之前；`:1246-1264` 对流式同理。`chainUnaryInterceptors`（`:1230-1243`）与 `chainStreamInterceptors`（`:1266-1279`）按注册顺序递归包裹 `finalHandler`，因此执行顺序为注册顺序由外向内：**认证 → 授权 → 业务 handler**。

`server.go:1281-1290` 的 `wrapUnaryHandler` 把一元方法包装进统一 `StreamHandler`，通过 `stream.RecvMsg(v)` 取得请求并调用 `md.Handler(srv, stream.Context(), df, s.opts.unaryInt)`；`:1440-1462` 的 `processRPC` 最终调用 `sd.Handler(server, wrappedStream)` 或 `s.opts.streamInt(server, wrappedStream, info, sd.Handler)`，其中 `info` 为 `&StreamServerInfo{FullMethod: stream.Method(), IsClientStream: sd.ClientStreams, IsServerStream: sd.ServerStreams}`（`:1455-1459`）。`:1463-1519` 统一把应用错误经 `status.FromError` / `status.FromContextError` 转为 gRPC 状态并写 `WriteStatus(appStatus)`，成功写 `statusOK`。

`authz/grpc_authz_server_interceptors.go:46-56` 的 `NewStatic` 解析 RBAC 策略 JSON 并构造 `rbac.ChainEngine`；`:61-73` 的 `UnaryInterceptor` 与 `:78-90` 的 `StreamInterceptor` 分别调用 `i.engines.IsAuthorized(ctx)` / `IsAuthorized(ss.Context())`，拒绝时统一返回 `status.Errorf(codes.PermissionDenied, "authz: unauthorized RPC request rejected")`。两个入口都把 `info` 参数置为 `_` 忽略，说明策略判定依赖 `ctx` 中的身份/属性，而非直接读取传入的 `UnaryServerInfo` / `StreamServerInfo`。本专题未归档 `authz/rbac_translator.go` 与 `internal/xds/rbac/*`，故不对 RBAC 策略语法与路径匹配算法作进一步结论。

`FileWatcherInterceptor`（`:92-151`）支持定时从文件热加载策略（`:153-166`），解析失败时保留旧策略（`:168-193`）；`:200-212` 以原子指针读取当前 `StaticInterceptor`。配置审计需核对策略文件来源、刷新周期与失败语义。

`interceptor.go` 定义 `UnaryServerInterceptor` / `StreamServerInterceptor` 类型；若实现自定义方法级授权，可从 `info.FullMethod` 取完整 `/package.Service/Method` 路径，与 `metadata.FromIncomingContext(ctx)`、`peer.FromContext(ctx)` 联合判断。

## 3. 从 HTTP/2 头到 metadata 上下文

`http_util.go:95-115` 的 `isReservedHeader` 过滤 `:` 伪头与 `content-type`、`user-agent`、`grpc-message-type`、`grpc-encoding`、`grpc-message`、`grpc-status`、`grpc-timeout`、`te`；`isWhitelistedHeader`（`:119-126`）仅放行 `:authority` 与 `user-agent`。`http2_server.go:465-476` 的 `default` 分支执行该过滤，并对 `-bin` 后缀调用 `decodeMetadataHeader`（`http_util.go:149-155` → `decodeBinHeader:134-140`），解码失败生成 `codes.Internal` 头错误。

`http2_server.go:551-554` 将最终 `mdata` 挂到 `metadata.NewIncomingContext`（`metadata/metadata.go:233-237`）；拦截器与业务代码通过 `FromIncomingContext`（`:265-270`）、`ValueFromIncomingContext`（`:284-289`）读取。`metadata/metadata.go:40` 的 `DecodeKeyValue`、`MD.Get/Set/Append/Delete/Join`（`:181-230`）与 `NewOutgoingContext`/`AppendToOutgoingContext`（`:239-265`）说明 metadata 在客户端与服务端是同一套键值容器，键在传输层按 HTTP/2 规则小写化。

关键边界：
- `grpc-timeout` 被保留头过滤，业务不能通过同名 metadata 覆盖超时（`http2_server.go:452-457,466-468`）；
- `authorization` 等**非保留头**会原样进入 metadata，因此“有 `authorization` 元数据”并不等于“已经过认证”；
- `PROTOCOL-HTTP2.md:66` 保留所有未列出的 `grpc-` 前缀头供未来协议使用，应用不应自定义该前缀。

## 4. 网关侧映射：谁能写授权 metadata

`runtime/mux.go:188-204` 的 `DefaultHeaderMatcher` 仅把 IANA 永久头（`isPermanentHTTPHeader`，`runtime/context.go:405-430`，含 `Authorization`、`Cookie`、`Host`、`Origin`、`User-Agent`）映射为 `grpcgateway-` 前缀（`MetadataPrefix`，`context.go:26-28`），其余头不通过此 matcher 映射，`annotateContext` 另有专门处理。`LegacyHeaderMatcher`（`mux.go:206-228`）额外剥离 `Grpc-Metadata-` 前缀转发符合条件的自定义头；`:195-198` 的注释明确指出其风险：HTTP 客户端可设置未保留的自定义 metadata 键，后端无法区分该值来自客户端还是网关/拦截器。`:218-224` 在 legacy 模式下仍拒绝映射到 `grpcgateway-` 命名空间的值，防止 `Grpc-Metadata-grpcgateway-host` 冒名。

`runtime/context.go:149-272` 的 `annotateContext` 是防冒名的核心：
- `:174-184`：先把 HTTP `Authorization` 按原键 `authorization` 写入，且**先于 header 循环**，避免 map 遍历顺序导致 `Grpc-Metadata-Authorization` 抢先占位；`isValidGRPCMetadataTextValue` 仅逐字节检查可打印 ASCII，空串也能通过（`:136-147`），凭证有效性需由认证逻辑验证；
- `:185-204,226-248`:matcher 不能写入两个转发保留键，但原始 `X-Forwarded-Host` 会优先于 `req.Host` 使用，通过文本检查的 `X-Forwarded-For` 值也会保留在对端地址之前。入口应清洗不可信转发头，按受信代理链识别来源。`：253-272` 中网关注册的 metadata annotator 会替换请求中的同名值。
- `:205-208`：以 `isValidGRPCMetadataKey`（`:113-134`）校验键字符集；
- `:209-215`：`-bin` 后缀在网关侧先解码，避免 gRPC 层二次编码；
- `:154-169`：`DefaultContextTimeout` 可被 `Grpc-Timeout` 覆盖，`0n` 按“已无剩余时间”处理。

`:87-97` 的 `AnnotateContext` 以 `metadata.NewOutgoingContext` 发起后端调用；`:101-111` 的 `AnnotateIncomingContext` 挂为 incoming context 供进程内直接调用 handler。一元调用或流首块写出前，默认处理链按 `runtime/errors.go:52-55` 将 `codes.PermissionDenied` 和 `codes.Unauthenticated` 分别映射为 `403` 和 `401`，因此网关与原生 gRPC 的拒绝信号形态不同（详见 [机制与源码拆解](../机制与源码拆解.md) §5、§7）。

## 5. 授权与 metadata 对应表

| 授权要素 | 原生 gRPC 落点 | 经网关时的落点 | 审计注意 |
| --- | --- | --- | --- |
| 方法路径 | `server.go:1595-1601`；`StreamServerInfo.FullMethod` | `runtime/mux.go:465-496,540-673` 的 REST 路由；`grpc_api_configuration.md:20-28` 可生成未注解方法映射 | 两套路由规则必须核对一致性 |
| 身份凭证 | `http2_server.go:466-475` → `metadata.NewIncomingContext` | `runtime/context.go:174-184` 的 `Authorization` 与 `runtime/mux.go:191-234` 的 matcher | 启用 `LegacyHeaderMatcher` 时需确认后端是否信任客户端可写键 |
| 来源 IP/主机 | `peer.FromContext(ctx)` / `:authority` 白名单 | 核对受信代理清洗策略与网关保留的原始转发头（`runtime/context.go:185-204,226-248`） | 防止跳过网关直连后端绕过来源判定 |
| 拒绝信号 | `codes.PermissionDenied` / `Unauthenticated` 在 trailer，HTTP 仍 `200` | 响应提交前默认映射为 `403` / `401`，流开始后检查 `error` 块（`runtime/handler.go:260-284`） | 仅统计 HTTP 4xx 会漏掉原生 gRPC 拒绝 |
| 未知方法 | `codes.Unimplemented`（`server.go:1608-1617`） | `404` / `501`（`runtime/mux.go:672`、`runtime/errors.go:65`） | 区分存在性与授权，避免枚举 |

审计时先区分注册方式。`RegisterABitOfEverythingServiceHandlerFromEndpoint` 使用 gRPC 连接，调用经过后端配置的拦截器。`RegisterABitOfEverythingServiceHandlerServer` 通过 `local_request_*` 直接调用一元业务实现，不执行 `grpc.Server` 拦截器，且该示例不支持进程内流式调用。应在 `runtime.NewServeMux` 中配置 `runtime.WithMiddlewares` 或在业务 handler 中执行等效认证和授权。使用自定义 `HandlerClient` 时还需确认其实现是否实际经过 gRPC 调用链（`a_bit_of_everything.pb.gw.go:2601-2618,3433-3466`，`runtime/mux.go:128-135`）。原生 HTTP/2 与 h2c 入口需覆盖一元、流式和反射方法。各入口均不得把未经验证的客户端 metadata 作为身份依据。
