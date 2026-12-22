# 协议帧与传输边界：PROTOCOL-HTTP2 与 http2_server 拆解

本篇逐段对照 `grpc/doc/PROTOCOL-HTTP2.md`（固定提交 `076b1cb9…`）与 `grpc-go/internal/transport/http2_server.go`、`http_util.go`、`defaults.go`（固定提交 `80aaccd1…`）的线协议与传输层实现。所有行号均对应 [上游原文](../上游原文/README.md) 中的原样文件。

## 1. 请求语法与 `operateHeaders` 对照

`PROTOCOL-HTTP2.md:17-50` 定义请求由 `Request-Headers`、若干 `Length-Prefixed-Message` 与 `EOS` 组成；`Call-Definition` 包括 `:method POST`、`:scheme`、`:path "/" Service-Name "/" method name`、`:authority`、`te: trailers`、`grpc-timeout`、`content-type: application/grpc[...]`、`grpc-message-type`、`grpc-encoding`、`grpc-accept-encoding`、`user-agent`，后接 `*Custom-Metadata`。`:53` 要求保留头（`:` 开头）先于其他头，Timeout 紧随保留头，Call-Definition 先于 Custom-Metadata；`:55-60` 规定 `:path` 区分大小写。

`http2_server.go:377-477` 的 `operateHeaders` 逐项落地：

| 规范要求 | 实现位置 | 具体行为 |
| --- | --- | --- |
| 奇数且递增的 HTTP/2 流 ID | `http2_server.go:382-387` | `streamID%2 != 1 \|\| streamID <= t.maxStreamID` 直接返回错误；持 `t.maxStreamMu` 全程 |
| 头列表超 `SETTINGS_MAX_HEADER_LIST_SIZE` | `:389-399` | `frame.Truncated` 时投递 `cleanupStream`，以 `RST_STREAM(FRAME_SIZE_ERROR)` 关闭流 |
| `content-type` 必须为 `application/grpc*` | `:426-434` | `grpcutil.ContentSubtype` 校验；成功时置 `isGRPC = true` 并保存 `s.contentSubtype` |
| `grpc-accept-encoding` / `grpc-encoding` | `:436-447` | 支持多值压缩协商，设置 `s.clientAdvertisedCompressors` 与 `s.recvCompress` |
| `:method`、`:path` | `:448-451` | 分别写入 `httpMethod`、`s.method`（后续 `server.go` 按 `/service/method` 解析） |
| `grpc-timeout` | `:452-457` | `decodeTimeout` 解析失败生成 `status.Newf(codes.Internal, "malformed grpc-timeout: %v", err)` |
| `connection` 头非法（HTTP/2） | `:458-464` | 置 `protocolError = true`，注释引用 A41 |
| 自定义头 / 保留头过滤 | `:465-476` | `isReservedHeader && !isWhitelistedHeader` 丢弃；`-bin` 走 `decodeMetadataHeader`；失败生成 `codes.Internal` |

`PROTOCOL-HTTP2.md:64` 规定 `Content-Type` 不以 `application/grpc` 开头时服务器 `SHOULD` 回 HTTP `415`；而实现侧先把头解析完再决定早退路径，`operateHeaders` 末尾的 `isGRPC`/`headerError`/`httpMethod` 等变量（`:410-422`）用于后续写 early abort 状态与 HTTP 状态。因此**检测时不能假定非法 Content-Type 一定返回 415 且无 gRPC 头细节**。

## 2. 头过滤、二进制 metadata 与超时单位

`http_util.go:95-115` 的 `isReservedHeader` 归入保留头的有：`:` 开头伪头、`content-type`、`user-agent`、`grpc-message-type`、`grpc-encoding`、`grpc-message`、`grpc-status`、`grpc-timeout`、`te`。`:107-109` 特别注明 `grpc-previous-rpc-attempts` 与 `grpc-retry-pushback-ms` 虽属协议保留，但故意通过 metadata 通道暴露。`isWhitelistedHeader`（`:119-126`）仅放行 `:authority` 与 `user-agent` 进入用户可见 metadata。

`http_util.go:128-155` 定义 `binHdrSuffix = "-bin"`、`encodeBinHeader`（`base64.RawStdEncoding`）、`decodeBinHeader`（长度 `%4 == 0` 时用 `StdEncoding`，兼容 padding；否则 `RawStdEncoding`），以及 `encodeMetadataHeader` / `decodeMetadataHeader`。`PROTOCOL-HTTP2.md:68` 对应要求实现**必须接受带/不带 padding 的 Base64**，发送时应输出不带 padding 的值。

`http_util.go:157-175` 列出超时单位枚举 `H/M/S/m/u/n`（小时、分钟、秒、毫秒、微秒、纳秒），`PROTOCOL-HTTP2.md:31-39` 补充 TimeoutValue 为最多 8 位 ASCII 正整数；`:62` 规定省略 Timeout 时服务端应视为无限超时。这意味着客户端可以给出极短（如 `1n`）或极长（如 `99999999H`）的超时，服务端若没有上限策略，会影响排队与长连接行为。

`internal/transport/defaults.go:25-43` 给出相关常量：`defaultWindowSize = 65535`、`initialWindowSize = 65535`、`defaultClientMaxHeaderListSize` 与 `defaultServerMaxHeaderListSize` 均为 `16 << 20`（16 MiB）、`upcomingDefaultHeaderListSize = 8 << 10`、`defaultClientMaxStreamsClient = 100`、`defaultServerKeepaliveTime = 2h`、`defaultKeepalivePolicyMinTime = 5m`。`PROTOCOL-HTTP2.md:89-91` 对头列表大小的计算规定：字段名的未压缩长度 + 值长度 + 32，且二进制值按 Base64 后长度计；`:124-125` 建议客户端将响应头/trailer 各自限制在 8 KiB。两处数值不同（16 MiB 是发送端上限配置，8 KiB 是客户端建议接收上限），审计时不可混淆。

## 3. metadata 装配、并发流上限与方法校验

`http2_server.go:479-490` 校验重复 `:authority`/`host`：多于一个值时以 `400 + codes.Internal` 提前终止，注释引用 RFC 7230 §5.4 与 A41，并说明该 HTTP/2 协议错误优先于“客户端不讲 gRPC”。

`http2_server.go:551-554` 在 `len(mdata) > 0` 时执行 `metadata.NewIncomingContext(s.ctx, mdata)`，这是业务侧 `metadata.FromIncomingContext` 可见数据的唯一传输层入口（`metadata/metadata.go:235-237,265-270`）。

`http2_server.go:555-569` 先检查连接处于 `reachable`，再以 `uint32(len(t.activeStreams)) >= t.maxStreams` 拒绝新流：投递 `cleanupStream` 并置 `rstCode: http2.ErrCodeRefusedStream`。`t.maxStreams` 源自 `Server.opts.maxConcurrentStreams`（`server.go:167,190,1036`、`http2_server.go:87,267`），默认 `math.MaxUint32`（`server.go:190`），需通过 `MaxConcurrentStreams` 选项（`server.go:474`）显式收紧。结合 `PROTOCOL-HTTP2.md:231` 的 `REFUSED_STREAM → UNAVAILABLE`，客户端看到的是可重试的 `UNAVAILABLE`，而非 HTTP 429/503。

`http2_server.go:570-575` 随后要求 `:method == POST`，否则早退并记录 `:method` 原值。这与 `PROTOCOL-HTTP2.md:25` 的 `:method POST` 一致。

## 4. DATA 帧与两级流控

`PROTOCOL-HTTP2.md:93-102` 规定 `Length-Prefixed-Message → Compressed-Flag(1B) Message-Length(4B 大端) Message`，压缩上下文不跨消息保持；`:211-212` 明确 DATA 帧边界与消息边界无关，实现不应假设两者对齐；`:102` 规定请求结束用最后一个 DATA 帧的 `END_STREAM`，无数据可发时须发空 DATA 帧带该标志。

`http2_server.go:779-830` 的 `handleData` 体现两级流控：
- `:780-798` 连接级：`t.fc.onData(size)` 返回的增量直接触发 `streamID: 0` 的 `WINDOW_UPDATE`，注释（`:785-792`）说明连接级窗口更新不应依赖应用读取，以免慢流饿死其他活跃流；
- `:799-809` 发送 BDP ping 前先发窗口更新，避免 L7 代理把 ping 判为探测；
- `:811-818` 取流并判 `streamReadDone`，对已结束读的流以 `ErrCodeStreamClosed` 关闭；
- `:819-823` 流级：`s.fc.onData(size)` 失败时以 `ErrCodeFlowControl` 关闭流；
- `:824-830` 对带 padding 的 DATA 帧按 `size - dataLen` 单独回补流级窗口。

`server.go:453-464` 的 `MaxRecvMsgSize` / `MaxSendMsgSize` 是**消息级**上限，与 HTTP/2 帧大小、连接/流级窗口分别生效。审计时应分别核对三项，而非只看其中一项。

## 5. 响应、trailer 与错误映射

`PROTOCOL-HTTP2.md:104-130` 定义响应为 `Response-Headers *Length-Prefixed-Message Trailers` 或 `Trailers-Only`，`:status 200`；即使 `OK` 也必须在 Trailers 中写 `grpc-status`（`:118`）；`grpc-status-details-bin` 是 Base64 编码的 `google.rpc.Status`（`:113`）；`:122` 要求实现在遇到非 200 HTTP 状态或非 gRPC Content-Type 且缺少 Status 时合成状态向上层传播。

`server.go:1497,1516` 对应 `ss.s.WriteStatus(appStatus)` 与 `ss.s.WriteStatus(statusOK)`；`:1522-1538` 的 `handleMalformedMethodName` 以 `codes.Unimplemented` 写入畸形方法名状态。`PROTOCOL-HTTP2.md:214-236` 的 RST_STREAM 映射表中，与资源/安全审计最相关的五项为：`REFUSED_STREAM → UNAVAILABLE`、`CANCEL` 客户端→调用取消/服务端→`CANCELLED`、`ENHANCE_YOUR_CALM → RESOURCE_EXHAUSTED`、`INADEQUATE_SECURITY → PERMISSION_DENIED`、`NO_ERROR(0) → INTERNAL`（本应显式发送 OK）。`:239-241` 要求 HTTP/2 使用 TLS 时至少 TLS 1.2 并支持 SNI，`:243-253` 说明 GOAWAY/PING/连接失败的连接管理语义。

## 6. 规范对照表与审计落点

| 审计问题 | 规范/源码落点 | 可观测信号 |
| --- | --- | --- |
| 非 gRPC 内容类型是否被拒 | `PROTOCOL-HTTP2.md:64`；`http2_server.go:426-434` | HTTP `415` 或 early abort 的 `grpc-status` |
| 头列表/`-bin` 解码是否成为拒绝面 | `PROTOCOL-HTTP2.md:68,89-91`；`http2_server.go:389-399,465-476`；`http_util.go:134-155` | `RST_STREAM(FRAME_SIZE_ERROR)`、`codes.Internal` 头错误 |
| 并发流上限是否配置 | `http2_server.go:560-569`；`server.go:167,190,474` | `RST_STREAM(REFUSED_STREAM)`、`codes.Unavailable` 短时突增 |
| 消息大小与流控是否分层设置 | `server.go:453-464`；`http2_server.go:779-830`；`defaults.go:25-43` | `ResourceExhausted`、流级 `FLOW_CONTROL_ERROR` |
| 超时是否由客户端任意指定 | `PROTOCOL-HTTP2.md:31-39,62`；`http2_server.go:452-457` | `grpc-timeout` 分布、异常极大/极小值、`DeadlineExceeded` |
| 业务拒绝是否被 HTTP 状态码掩盖 | `PROTOCOL-HTTP2.md:110-118`；`server.go:1497,1516` | HTTP `200` 但 trailer `grpc-status != 0` |
