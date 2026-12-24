# gRPC 传输与拦截器边界

本专题以开源 Go 语言 gRPC 实现 grpc-go 仓库（标签 `v1.86.0`，轻量标签直接指向提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`，提交日期 `2026-12-11T14:30:37+05:30`，作者 `Pranjali-2501`，提交主题 `Change version to 1.86.0 (#9646)`，取得日期 2026-12-22）为样本，拆解一条 RPC 从应用层调用到 HTTP/2 线缆的完整机制链路：传输层默认值与帧/头上限、流控与写配额、控制缓冲区节流、metadata 与 `-bin`/`grpc-timeout` 编码、消息 5 字节帧与压缩/解压上限、状态错误映射、客户端与服务端拦截器链装配、服务端方法分派、流式 RPC 与 cardinality 检查、传输凭证与每 RPC 凭证、TLS 与 advancedtls/CRL、健康检查、反射、鉴权、xDS 服务端、二进制日志、HTTP CONNECT 代理、标准库 HTTP 处理器传输以及 gzip 压缩器。重点不在“如何用 gRPC 写一个服务”，而在“当请求、metadata、压缩声明、超时头、控制帧或凭证文件来自不可信对端时，源码里检查了什么、静默放过了什么、哪些边界仍由调用方负责”。

全部内容来自公开仓库固定提交的源码、文档、选定测试与元数据的静态阅读和文本比对。未安装、未编译、未启动或执行 grpc-go、Go 工具链、protoc、任何 Go 依赖、测试、服务或载荷；未运行任何 HTTP/2 帧构造、流控、拦截器、流式 RPC、凭证握手、CRL、反射、健康检查、鉴权、代理或隔离验证；核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、HTTP/2 默认值/帧/头部编码、流控/写配额/控制缓冲区、客户端传输、服务端传输与 keepalive/GOAWAY、消息编码/压缩/大小限制、metadata/方法解析/状态映射、拦截器链与服务端分派、流式 RPC 与 cardinality、凭证接口/TLS/每 RPC 凭证、凭证家族与 advancedtls/CRL、健康检查/反射/鉴权/xDS 服务端/压缩/观测服务、观测点/失败路径/常见误解/已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数（各 28 处，合计 140 处）与去重覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-HTTP2传输与流控注释.md](拆解注释/01-HTTP2传输与流控注释.md) | 传输层默认常量、保留头与白名单、`-bin` base64、`grpc-timeout`、framer/帧上限、DATA 帧读取与 padding、流状态机、消息头/消息读取、`inFlow` 扩容与超限、控制队列节流与 `loopyWriter`、客户端头部组装/authority/响应/keepalive、服务端握手/SETTINGS/请求头校验/PING strike/early abort（28 处节选） |
| [拆解注释/02-metadata消息限额与状态错误注释.md](拆解注释/02-metadata消息限额与状态错误注释.md) | metadata 日志脱敏白名单与 context 挂载、`FromIncomingContext`/`FromOutgoingContext` 复制与小写、metadata 键值校验、方法名/content-type 解析、超时编码、gzip 解压上限、callInfo 与超时/大小选项、服务配置解析与重试策略、消息接收/发送限额、状态与错误码（28 处节选） |
| [拆解注释/03-拦截器链与流式RPC注释.md](拆解注释/03-拦截器链与流式RPC注释.md) | 客户端/服务端拦截器签名、链顺序与递归装配、服务端默认选项与 `RegisterService`、`wrapUnaryHandler`、`processRPC`/`handleStream`、客户端流创建/发送/接收、服务端流发送/接收、cardinality 检查、拦截器链测试（28 处节选） |
| [拆解注释/04-凭证TLS与传输安全注释.md](拆解注释/04-凭证TLS与传输安全注释.md) | `PerRPCCredentials`/`SecurityLevel`/`AuthorityValidator`/`TransportCredentials`/`CheckSecurityLevel` 兼容旁路、`TLSInfo` 与客户端/服务端握手、ALPN 与默认套件、`insecure`、OAuth、JWT 文件凭证与解析、STS、xDS 凭证、`local`、advancedtls 验证类型/自定义校验回调、CRL 链判定与签名校验（28 处节选） |
| [拆解注释/05-健康检查反射与可观测服务注释.md](拆解注释/05-健康检查反射与可观测服务注释.md) | 健康检查 Check/List/Watch/Shutdown/Resume 与客户端状态机、keepalive 客户端/服务端与 EnforcementPolicy、反射注册/默认解析器/依赖遍历/双向流处理、serviceconfig 接口、authz 静态拦截器与文件监视热更新、xDS 服务端构造/Serve/停服、二进制日志 Sink、HTTP CONNECT 代理、标准库 HTTP 处理器传输、gzip 与 keepalive/压缩文档（28 处节选） |
| [检测映射.md](检测映射.md) | 7 个章节：观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v1.86.0`、提交与 Apache-2.0 许可、选取与排除范围、7 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `grpc-go-v1.86.0/AUTHORS`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md) | 已归档来源、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`（轻量标签 `v1.86.0`，作者日期 `2026-12-11T01:00:37-08:00`，提交日期 `2026-12-11T14:30:37+05:30`，主题 `Change version to 1.86.0 (#9646)`），根目录 `LICENSE` 为 Apache-2.0（11,358 字节、202 行）；固定提交共 1,427 个路径，归档 90 个文件共 1,192,033 字节、35,852 行，单文件最大 `internal/transport/transport_test.go`（141,776 字节、4,584 行）；传输层默认 `defaultWindowSize=65535`、`defaultWriteQuota=64KB`、客户端与服务端默认头部列表上限 16MB（实验开关可改 8KB）、客户端/服务端默认接收消息 4MB、发送默认 `MaxInt32`、客户端 keepalive 默认时间 infinity/超时 20s/最大流数 100、服务端 keepalive 默认 2h/超时 20s/`EnforcementPolicy.MinTime=5m`、`MaxStreamID=MaxInt32*3/4`。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-HTTP2传输与流控注释.md)：`isReservedHeader` 排除除 `grpc-previous-rpc-attempts`、`grpc-retry-pushback-ms` 之外的大多数 `grpc-*` 头；`-bin` 用无填充 base64 发送、按长度选择带/无填充解码；`decodeTimeout` 长度 2～9；`newFramer` 帧上限 16,384、HPACK 表 4,096；`readDataFrame` 拒绝流 0 与越界 padding；`inFlow.onData` 超 `limit+delta` 报错，`limit/4` 触发窗口更新；`loopyWriter` 受每流 `writeQuota`、`oiws-bytesOutStanding` 与连接 `sendQuota` 三重约束；对端可控控制帧受 `maxQueuedTransportResponseFrames` 节流，客户端 10 秒超时关闭连接。
3. 读第 5～6 章：客户端 `createHeaderFields` 固定 `:method POST`、`:scheme`、`:path`、`:authority`、`content-type`、`user-agent`、`te: trailers`，deadline 已过直接 `DeadlineExceeded`；`NewStream` 中 authority 优先级为 `CallAuthority` > `ServerName` > `CallHdr.Host`，覆盖要求 `AuthInfo` 实现 `AuthorityValidator`；非 gRPC 响应通过 `HTTPStatusConvTab` 映射并最多采集 1,024 字节响应体。服务端 `NewServerTransport` 发送初始 SETTINGS（`MaxFrameSize=16384` 等），`operateHeaders` 对多值 `:authority`/`host`、`connection`、畸形超时、非法 content-type 等提前拒绝；`writeEarlyAbort` 发送错误响应前也做头部列表上限检查；`handlePing` 超过 2 次 strike 发 GOAWAY `ENHANCE_YOUR_CALM`（debug `too_many_pings`）并关闭连接；`outgoingGoAwayHandler` 分两阶段发送 GOAWAY。
4. 读第 7～8 章，对照 [02 注释](拆解注释/02-metadata消息限额与状态错误注释.md)：消息 5 字节头、`parser.recvMsg` 与 `SendMsg` 的超限 `ResourceExhausted` 文本；内置 gzip 旧式路径以 `LimitReader(limit+1)` 限界，第三方旧式 `Do` 无强制内部上限；标准压缩器路径同样限界；`getMaxSize` 合并服务配置、调用选项与默认值取更严格者；`MD.String` 只是有限白名单脱敏，`%#v` 不脱敏；`ValidateKey` 仅允许小写键与 `[0-9a-z-_.]`，`-bin` 跳过值校验；`ParseMethod` 按最后一个 `/` 拆分且不校验空段；`toRPCErr` 把 EOF、上下文错误、status 错误与普通错误分别映射。
5. 读第 9～10 章，对照 [03 注释](拆解注释/03-拦截器链与流式RPC注释.md)：客户端与服务端拦截器签名允许短路、替换请求/响应或错误；`WithChainUnaryInterceptor` 首项最外层、`WithUnaryInterceptor` 总被前置；`RegisterService` 反射失败、重复注册、`Serve` 后注册均 `Fatalf`；一元方法经 `wrapUnaryHandler` 进入统一流管线；`processRPC` 先执行 xDS `streamWrapper` 再执行压缩器选择与 handler；`ServerStream.RecvMsg` 对非客户端流式 RPC 的 cardinality 检查受实验开关 `EnableUnaryRequestCardinalityCheck` 影响，关闭时一元 RPC 不等待客户端半关闭。
6. 读第 11～12 章，对照 [04 注释](拆解注释/04-凭证TLS与传输安全注释.md)：`CheckSecurityLevel` 对 nil 报错、对 `InvalidSecurityLevel` 或未实现 `GetCommonAuthInfo` 的 `AuthInfo` 放行；`TLSInfo.ValidateAuthority` 只用叶证书 `VerifyHostname`；TLS 默认追加 `h2`、设 MinVersion 1.2 并剔除 RFC 7540 禁用套件，但显式配置不被覆盖；`insecure`/`local` 的 `ValidateAuthority` 恒放行，`local` 对回环 TCP 为 `NoSecurity`、对 UDS 为 `PrivacyAndIntegrity`；OAuth/JWT/STS 均要求 `PrivacyAndIntegrity`；JWT 文件读取只解析三段与 `exp`，不验签、不校验 `iss`/`aud`；STS 拒绝重定向但允许 `http` 交换地址；advancedtls 用 `InsecureSkipVerify: true` 接管验证，CRL 任一未吊销链放行且 `DenyUndetermined` 默认 false。
7. 读第 13 章，对照 [05 注释](拆解注释/05-健康检查反射与可观测服务注释.md)：健康检查 `List` 超过 100 键整体 `ResourceExhausted`，`Watch` 通道容量 1 只保留最新值，`shutdown` 后忽略状态写入；客户端把 `Unimplemented` 视为 `Ready`；反射默认使用 `GlobalFiles`/`GlobalTypes`，`ServerReflectionInfo` 不校验 Host 且把查找错误以 `NotFound` 内嵌返回；authz 拒绝固定文本、详情仅 V(2) 日志、策略热更新失败保留旧策略；xDS 服务端在构造期创建 xDS 客户端、强制 TCP 监听器、过滤器包装器先于用户 handler；二进制日志 `/tmp/grpcgo_binarylog_*.txt`、代理明文 CONNECT 与 Basic 头、`ServeHTTP` 路径 `r.TLS == nil` 时 `AuthInfo` 为 nil、gzip 全局注册与 `SetLevel` 初始化期约束。
8. 读第 14 章与 [检测映射.md](检测映射.md)：先看“静态阅读/未执行”的标注，再用 C1～C9 行为链核对显式拒绝与静默路径；第 6 节只是查询与验证方向的文字草稿，不是可部署规则；第 7 节的隔离验证未执行；最后按已知缺口区分“已核对源码结论”与“未归档依赖/未运行后果”。
9. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `grpc/grpc-go` 标签 `v1.86.0`（轻量标签直接指向提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`，作者日期 `2026-12-11T01:00:37-08:00`，提交日期 `2026-12-11T14:30:37+05:30`）的 90 个选定文件，共 1,192,033 字节、35,852 行，单文件最大 `internal/transport/transport_test.go`（141,776 字节、4,584 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,751 字节，SHA-256 为 `1dd8598734c4cbcf44ac1164fd0f9de11ee7d3bf866d1fb2e52b3a76296b1681`，UTF-8 无 BOM、LF、末尾换行，首行 `627c695f80fdac6412d66e6ad4160a4acb41923ca7ee3fd7e112e105f0ff46b9  grpc-go-v1.86.0/AUTHORS`，末行 `ed40e3262be0d8a1bc1d5b0975e396aab98621e3585f3a91a9271037003ac1b8  grpc-go-v1.86.0/xds/server.go`）。行号均相对 `上游原文/grpc-go-v1.86.0/` 中的固定提交文件。
- 源码分析：机制主文（14 个二级章节）、五篇逐段注释（每篇 28 处、合计 140 处上游原文精确节选，各篇覆盖文件数合计 49、去重后覆盖 47 个文件，代码字符未改动）与检测映射中的调用链、默认值、分支、错误文本与边界均来自上述文件；所有帧、流控、握手、CRL、反射、鉴权与观测语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 grpc-go、Go 工具链、protoc、任何 Go 依赖、测试、服务或载荷，未执行任何 HTTP/2 帧构造、流控、拦截器、流式 RPC、凭证、CRL、健康检查、反射、鉴权、代理或隔离命令；仅从 GitHub 浅克隆固定标签并读取 Git 对象库与本地文本校验。
- 已知缺口：未选的 1,337 个路径（含完整 xDS 客户端/HTTP filter、resolver/balancer 家族、`internal/binarylog`、ALTS 协议完整依赖、x/oauth2 实现、examples/interop/benchmark/stats/channelz/profiling/admin 等）未归档、未逐文件核对；第三方 Go 模块与标准库 `crypto/tls`、`golang.org/x/net/http2` 未归档/未阅读；`http2_server.go`、`http2_client.go`、`server.go` 的完整函数中只有部分区间在注释中逐行核对，其余为同文件静态延伸阅读；JWT 文件凭证不验签、`CheckSecurityLevel` 兼容旁路、CRL 默认允许 `RevocationUndetermined`、`ServeHTTP` 路径 `AuthInfo` 为 nil、authz 热更新失败保留旧策略且 Info 日志含完整策略、STS 允许 `http` 交换地址、代理非 200 响应体进入错误文本、二进制日志落盘 `/tmp` 等均为静态观察，运行后果未复现。详见[机制与源码拆解.md](机制与源码拆解.md) 第 14 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/grpc/grpc-go>，标签 `v1.86.0`（轻量标签，`git cat-file -t v1.86.0` 返回 `commit`），提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`，作者 `Pranjali-2501 <87357388+Pranjali-2501@users.noreply.github.com>`，提交者 `GitHub <noreply@github.com>`，作者日期 `2026-12-11T01:00:37-08:00`，提交日期 `2026-12-11T14:30:37+05:30`，主题 `Change version to 1.86.0 (#9646)`，取得日期 2026-12-22。根目录 `LICENSE` 为 Apache-2.0 许可正文（11,358 字节、202 行）；仓库另含 `NOTICE.txt`（554 字节、13 行）、`AUTHORS`（12 字节、1 行）、`README.md`（3,989 字节、108 行）、`go.mod`（1,803 字节、47 行，模块 `google.golang.org/grpc`，`go 1.26.0`，并 `retract [v1.74.0, v1.74.1]`）。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/grpc-go-v1.86.0/` 共 90 个文件、1,192,033 字节、35,852 行，单文件最大 `internal/transport/transport_test.go`（141,776 字节、4,584 行），全部小于 5 MB。全部通过 `git cat-file blob a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本、未检出 Git 历史；全部为 LF 换行、无 CR、以 LF 结尾。
- 仅登记未复制：1,337 个未选路径（顶层分布以 `internal/` 453、`examples/` 153、`testdata/` 97、`balancer/` 92、`test/` 82、`security/` 81、`credentials/` 52、`interop/` 47、根目录 36、`stats/` 31 等为主）、Go 工具链与第三方依赖（`golang.org/x/net`、`golang.org/x/oauth2`、`google.golang.org/protobuf`、`github.com/cncf/xds/go`、`github.com/spiffe/go-spiffe/v2`、OpenTelemetry 等）、标准库 `crypto/tls` 与检测规则/查询语言；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 Apache-2.0 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)。

## 相邻目录

- 上级导航：[gRPC](../README.md)、[Web安全](../../README.md)、[知识库](../../../README.md)
- 专题内导航：[机制与源码拆解.md](机制与源码拆解.md)、[检测映射.md](检测映射.md)、[拆解注释目录](拆解注释/README.md)、[上游原文说明](上游原文/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
