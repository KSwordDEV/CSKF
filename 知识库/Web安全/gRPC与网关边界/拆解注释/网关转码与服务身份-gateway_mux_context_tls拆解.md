# 网关转码与服务身份：gateway mux/context 与 credentials/tls 拆解

本篇核对 `grpc-gateway` 的 HTTP↔gRPC 转码链与 `grpc-go` 的 TLS 凭据/服务身份实现，覆盖「保留 proto 与网关版本」及「只检查一个入口会漏掉什么」。行号对应 [上游原文](../上游原文/README.md) 中的固定提交。

## 1. proto 注解与网关版本证据

`grpc-gateway/go.mod:1-14` 给出模块 `github.com/grpc-ecosystem/grpc-gateway/v2`、`go 1.26.0`，并要求 `google.golang.org/grpc v1.86.0` 与 `google.golang.org/protobuf v1.36.12`。`grpc-go/version.go` 的 `Version = "1.87.0-dev"` 与 `go.mod` 的 `go 1.26.0` 属另一仓库 HEAD，二者不视为同一发布版本。

`examples/internal/proto/examplepb/a_bit_of_everything.proto:20` 声明 `option go_package = "github.com/grpc-ecosystem/grpc-gateway/v2/examples/internal/proto/examplepb"`；`:542-615` 的 `service ABitOfEverythingService` 展示 `option (google.api.http)` 的多种转码形态：
- `:559-561` `post: "/v1/example/a_bit_of_everything/{...}/{string_value=strprefix/*}/..."`：路径参数与 `strprefix` 前缀匹配；
- `:562-567` `post: "/v1/example/a_bit_of_everything"` + `body: "*"`：整请求体映射到消息；
- `:578-582` `post: "/v1/{parent=publishers/*}/books"` + `body: "book"`：指定子字段为 body；
- `:590-600` `get: "/v1/example/a_bit_of_everything/{uuid}"` 与 `post: ".../{uuid}:custom"` + `additional_bindings` 的 `get: ".../custom/{optional_string_value}"`：自定义动词与多绑定；
- `:602-615` 含双冒号动词与 `UpdateV2` 的 `body: "abe"`。

对应的 `a_bit_of_everything.pb.gw.go` 是由 `protoc-gen-grpc-gateway/internal/gengateway/generator.go` 与 `template.go` 生成的具体路由/call 代码，是“注解 → 生成代码 → 运行时注册”的实证。`docs/docs/mapping/grpc_api_configuration.md:20-28` 说明 `generate_unbound_methods` 会为**没有 `HttpRule` 注解的方法**生成默认 HTTP 映射：`POST /<fully qualified service name>/<method name>`，body 为序列化 protobuf；`:30-38` 说明 `strict_deep_wildcard` 对 `**` 匹配零段路径的影响；`:40-47,49-80` 说明可用外部 YAML（`type: google.api.Service`, `config_version: 3`, `http.rules`）替代 proto 注解。

版本审计要点：网关暴露的 HTTP 路由集合由 **proto 版本 + 注解/YAML 规则 + 生成参数**共同决定；任一漂移都可能新增或改变入口，因此归档必须同时固定 proto 文件、生成的 `.pb.gw.go` 与网关 `go.mod`。

## 2. ServeMux 运行时路由与转发

`runtime/mux.go:490` 的 `ServeHTTP` 是 HTTP 入口。`:540-597` 先按请求方法与已注册的 `Pattern` 匹配：`:550-572` 处理动词后缀（`:verb`）切分；`:574` 调 `h.pat.matchAndEscape(comps, verb, unescapingMode, s.strictDeepWildcard)`；`:581-593` 对 `ErrNotMatch` 继续下一条，对 `MalformedSequenceError` 返回 `400`；`:595` 命中后调用 `s.handleHandler(h, w, r, pathParams)`。

`:599-673` 处理未命中当前方法的情况：
- `:608-617` 先按 `isPathLengthFallback` 决定候选方法顺序（优先 GET，避免 map 随机顺序导致先报 405）；
- `:652-664` 在路径长度回退条件下允许 `POST → GET`，并注释“避免回退到 DELETE 等危险操作”；
- `:665-667` 同路径存在其他方法时返回 `405`，`:671-672` 完全无匹配返回 `404`。

`runtime/pattern.go` 与 `runtime/query.go` 分别负责模式匹配和把路径/查询参数、body 填充到 proto 消息；`runtime/marshaler_registry.go` 与 `runtime/marshal_jsonpb.go` 处理 `Content-Type`/`Accept` 与 `protojson` 编解码。`runtime/handler.go:150` 的 `ForwardResponseMessage` 转发一元响应，`:21` 的 `ForwardResponseStream` 转发服务端流响应，`:115-133` 处理 server metadata 与 trailer 头。

`runtime/context.go:87-111` 的 `AnnotateContext` / `AnnotateIncomingContext` 与 `runtime/mux.go:191-238` 的 `HeaderMatcher` 完成 HTTP 头 → gRPC metadata 的映射（冒名防护细节见 [方法授权与 metadata 拆解](方法授权与metadata-server_interceptor_metadata_authz拆解.md) §4）。`docs/docs/operations/security_considerations.md` 与 `annotated_context.md` 提供网关部署侧的安全与上下文注入说明。

## 3. gRPC 状态码 → HTTP 状态码

`runtime/errors.go:36-73` 的 `HTTPStatusFromCode` 给出映射表（节选）：

| gRPC code | HTTP 状态 | 行号 |
| --- | ---: | --- |
| `OK` | 200 | `:38-39` |
| `InvalidArgument` | 400 | `:44-45` |
| `Unauthenticated` | 401 | `:52-53` |
| `PermissionDenied` | 403 | `:52-53` |
| `NotFound` | 404 | `:48-49` |
| `ResourceExhausted` | 429 | `:56-57` |
| `Unimplemented` | 501 | `:65-66` |
| `Unavailable` | 503 | `:69-70` |
| `DeadlineExceeded` | 504 | `:46-47` |

`:108-136` 的 `DefaultHTTPErrorHandler` 对 `codes.Unauthenticated` 有专门分支；`:220-227` 的路由错误把 HTTP 状态反转为 gRPC 状态（`Internal` / `InvalidArgument` / `Unimplemented` / `NotFound`）。

这构成双入口检测的根本差异：原生 gRPC 的拒绝藏在 HTTP `200` 的 trailer `grpc-status` 中（`PROTOCOL-HTTP2.md:110-118`），网关的拒绝则转成 `401/403/429`。同一套授权策略在两个入口产生不同可观测信号，日志与告警规则必须分别覆盖。

## 4. 服务身份：TLS、ALPN、Authority 与 AuthInfo

`credentials/tls.go:222-235` 的 `NewTLS(c *tls.Config)` 调用 `applyDefaults`；`:237-257` 的 `applyDefaults`：
- 克隆配置（`:238`）；
- `NextProtos = credinternal.AppendH2ToNextProtos(config.NextProtos)`（`:239`）保证 ALPN 含 `h2`；
- 未设 `MinVersion` 且 `MaxVersion` 为 0 或不低于 TLS 1.2 时设 `MinVersion = tls.VersionTLS12`（`:240-245`，注释引用 RFC 7540 §9.2）；
- 未设 `CipherSuites` 时从 `tls.CipherSuites()` 中剔除 `tls12ForbiddenCipherSuites`（`:246-255`，引用 RFC 7540 Appendix A）；
- 若 `GetConfigForClient` 非空，动态返回的配置也套用 `applyDefaults`（`:224-233`）。

`ClientHandshake`（`:112-153`）克隆 `c.config` 以免多端点覆盖 `ServerName`（`:113-121`），`:153` 记录未启用 ALPN 的 TLS 连接告警并说明未来版本将禁止；`ServerHandshake` 在 `:168`，`OverrideServerName` 在 `:203-204`（直接改 `c.config.ServerName`）。`NewClientTLSFromCert`（`:269-270`）只设根证书池与 `serverNameOverride`，若需客户端证书（mTLS）须使用 `NewTLS` 构造完整 `tls.Config`（`:259-263` 注释）；`NewServerTLSFromFile` 在 `:302`。

`credentials/credentials.go:54-89` 定义 `SecurityLevel` 与 `CommonAuthInfo`，`:128-131` 的 `AuthInfo` 接口提供 `AuthType()`；`CheckSecurityLevel`（`:285-303`）检查连接安全等级是否达标，但出于向后兼容对 `InvalidSecurityLevel` 零值放行（`:298-300`）。`credentials/tls.go:49,56-70,87-112` 的 `TLSInfo` 提供 `AuthType()`、`ValidateAuthority(authority)` 与 `GetSecurityValue()`，是 `:authority` 与 TLS 证书身份匹配的关键实现。

语言差异：`doc/server_side_auth.md:4` 明确该文档只适用于 **C-core** 实现，`gRPC Java and Go` 的服务端认证处理不同；`:7-18` 描述 C-core 的 `AuthContext` 多值 auth properties 与 peer identity，并警告不要把其他调用/上下文属性当作认证依据。因此 Go 服务端审计应核对 `peer.FromContext(ctx)`、`credentials.AuthInfo` / `TLSInfo` 与 `CheckSecurityLevel`，不应把 C-core 的 `AuthContext` 结论直接套用。

## 5. 双入口与服务身份一致性审计清单

| 审计项 | 核对对象 | 证据落点 |
| --- | --- | --- |
| proto 与网关版本 | `go_package`、`protoc-gen-go`、`.pb.gw.go`、`go.mod`、YAML/注解 | `a_bit_of_everything.proto:20`；`grpc-gateway/go.mod:1-14`；`reflection.pb.go:20-28`；`grpc_api_configuration.md:20-47` |
| 未注解方法是否意外暴露 HTTP | `generate_unbound_methods` 是否启用 | `grpc_api_configuration.md:20-28` |
| 网关↔后端这一跳身份 | 是否 TLS/mTLS 还是明文 h2c；`handler_server.go` 桥接 | `grpc-go/internal/transport/handler_server.go:80,127-130`；`credentials/tls.go:222-257` |
| 证书与 authority 校验 | `MinVersion`、`NextProtos`、`ServerName`、`ValidateAuthority` | `credentials/tls.go:112-153,203-204,237-257`；`credentials/credentials.go:56-70` |
| 安全等级检查 | `CheckSecurityLevel` 是否实际调用，是否混入 `Insecure` 凭据 | `credentials/credentials.go:285-303` |
| 双入口策略一致 | 原生 gRPC 的 `200 + grpc-status` 与网关的 `401/403/429` 都纳入告警 | `PROTOCOL-HTTP2.md:110-118`；`runtime/errors.go:36-73` |
