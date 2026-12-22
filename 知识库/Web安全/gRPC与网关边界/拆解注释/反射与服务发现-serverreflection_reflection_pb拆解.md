# 反射与服务发现：serverreflection 与 reflection.pb 拆解

本篇逐段核对 `grpc-go/reflection/serverreflection.go`、`reflection/grpc_reflection_v1/reflection.pb.go`、`reflection_grpc.pb.go`、`reflection/grpc_reflection_v1alpha/reflection.pb.go` 与 `grpc/doc/server-reflection.md`。行号对应 [上游原文](../上游原文/README.md) 中的固定提交；`grpc/grpc` 本提交下 `src/proto/grpc/reflection/` 路径不存在，故 proto 版本以 `grpc-go` 中的生成代码为实证。

## 1. 注册入口：默认同时暴露 v1 与 v1alpha

`reflection/serverreflection.go:19-36` 的包注释给出标准启用方式：`s := grpc.NewServer(); pb.RegisterYourOwnServer(s, &server{}); reflection.Register(s)`。反射**不是默认开启**，必须由服务代码显式注册。

`:60-66` 的 `Register(s GRPCServer)` 做两件事：

```go
svr := NewServerV1(ServerOptions{Services: s})
v1alphareflectiongrpc.RegisterServerReflectionServer(s, asV1Alpha(svr))
v1reflectiongrpc.RegisterServerReflectionServer(s, svr)
```

即一次注册同时挂载 `v1alpha` 与 `v1` 两个服务。`RegisterV1`（`:68-74`）只注册 v1，注释说明很多客户端仍只支持 v1alpha，因此建议至少在客户端升级前保留 `Register` 的兼容行为。`GRPCServer` 接口（`:50-58`）要求 `grpc.ServiceRegistrar` + `ServiceInfoProvider`，`*grpc.Server` 满足该接口。

从授权审计视角看，这意味着**启用反射会新增两条可调用方法路径**，而不是一条；若只对其中一个版本配置拒绝策略，另一个版本仍可枚举服务与描述符。

## 2. proto 版本与生成代码证据

`reflection/grpc_reflection_v1/reflection.pb.go:19-28` 的文件头给出：
- 源定义链接 `https://github.com/grpc/grpc-proto/blob/master/grpc/reflection/v1/reflection.proto`；
- 生成器 `protoc-gen-go v1.36.12`；
- `source: grpc/reflection/v1/reflection.proto`；
- 包名 `grpc_reflection_v1`。

`reflection.pb.go:45-60` 的 `ServerReflectionRequest` 以 `message_request` oneof 提供五类查询：`FileByFilename`、`FileContainingSymbol`、`FileContainingExtension`、`AllExtensionNumbersOfType`、`ListServices`（对应 getter 在 `:109-151`）。

`reflection_grpc.pb.go:20-28` 同样标明源 proto 与生成器；`:43` 定义 `ServerReflection_ServerReflectionInfo_FullMethodName = "/grpc.reflection.v1.ServerReflection/ServerReflectionInfo"`；`:52` 的返回类型是 `grpc.BidiStreamingClient[ServerReflectionRequest, ServerReflectionResponse]`，即**双向流**；`:126-137` 的 `ServerReflection_ServiceDesc` 给出 `ServiceName: "grpc.reflection.v1.ServerReflection"`、`StreamName: "ServerReflectionInfo"` 与 `Metadata: "grpc/reflection/v1/reflection.proto"`。

`reflection/grpc_reflection_v1alpha/reflection.pb.go:19-23` 标明生成器 `protoc-gen-go v1.36.12` 且 `grpc/reflection/v1alpha/reflection.proto is a deprecated file`；`:44` 与后续大量字段注释明确 `Deprecated: The entire proto file ... is marked as deprecated`。

版本审计结论：归档时必须同时记录 **proto 源路径、protoc-gen-go 版本、v1/v1alpha 状态与生成文件路径**，不能只写“启用反射”。

## 3. 暴露范围如何被收窄

`reflection/serverreflection.go:76-90` 定义 `ServiceInfoProvider`：`GetServiceInfo() map[string]grpc.ServiceInfo`，注释说明反射服务“只关心服务名”，定制实现可返回零值 `ServiceInfo`。`server.go:842-862` 的 `(*Server).GetServiceInfo()` 遍历 `s.services` 返回全部已注册服务及方法元信息（一元方法在前、流式在后，保持向后兼容顺序）。

`reflection/serverreflection.go:104-124` 的 `ServerOptions` 提供三个收窄点：
- `Services ServiceInfoProvider`（`:110-117`）：可为包装器，只报告允许被枚举的服务名；未指定时反射报告空列表；
- `DescriptorResolver protodesc.Resolver`（`:118-120`）：默认 `protoregistry.GlobalFiles`；
- `ExtensionResolver ExtensionResolver`（`:121-123`）：默认 `protoregistry.GlobalTypes`。

`NewServer`（`:126-138`）出于向后兼容返回 `v1alpha` 实现；`NewServerV1`（`:140-160`）在未传入解析器时填入 `protoregistry.GlobalFiles` 与 `protoregistry.GlobalTypes`，构造 `internal.ServerReflectionServer{S, DescResolver, ExtResolver}`。因此**只收窄 `Services` 而保留默认 `DescriptorResolver`，仍可通过 `file_containing_symbol` 查询全局已加载的 proto 描述符**，这一点在配置审计中容易漏掉。

## 4. 规范与设计文档对照

`grpc/doc/server-reflection.md:18-35` 讨论“Method reflection”及其开放问题；`:38-54` 讨论“Argument reflection”；`:54-78` 说明 Protobuf descriptors；`:78-95` 提到反向代理遍历（reverse proxy traversal）场景并出现包名 `grpc.reflection.v1alpha`；`:154-165` 列出各语言实现情况。`Documentation/server-reflection-tutorial.md` 给出教程入口（本专题未逐行拆解其示例）。

`grpc-go/reflection/README.md` 与 `serverreflection.go:25-35` 是启用方式的一手证据；`Documentation/grpc-auth-support.md` 提供认证能力概览。

## 5. 反射与授权的正确对应关系

| 视角 | 结论 | 证据 |
| --- | --- | --- |
| 反射是不是认证/授权？ | 否。它是服务/描述符发现接口，本身应被当作受控 RPC 方法 | `reflection_grpc.pb.go:43,126-137`；`serverreflection.go:62-66` |
| 默认暴露哪些服务？ | `GetServiceInfo()` 返回的全部注册服务；描述符默认来自 `protoregistry.GlobalFiles` | `server.go:842-862`；`serverreflection.go:148-160` |
| 启用一次新增几个方法路径？ | 两个：`v1` 与 `v1alpha` 的 `ServerReflectionInfo` | `serverreflection.go:62-66` |
| 能否只开放部分服务枚举？ | 可通过 `ServerOptions.Services` 定制；若要同时收窄描述符需指定 `DescriptorResolver` | `serverreflection.go:110-124,148-160` |
| 与流式预算的关系 | 反射是双向流，单流内可反复发送 `ServerReflectionRequest`，按流数限流不足以约束请求频率 | `reflection_grpc.pb.go:52`；`reflection.pb.go:45-60` |

审计建议（非规范条款）：生产环境优先不注册反射；确需调试时仅对内网或具备 mTLS/高权限身份的监听注册，并同时在拦截器/授权策略中覆盖 `v1` 与 `v1alpha` 两条路径；若通过定制 `Services` 隐藏内部服务，需一并核对 `DescriptorResolver` 是否会绕过隐藏。
