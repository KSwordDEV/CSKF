# gRPC 与网关边界：拆解注释索引

本目录收录四篇逐段中文源码与规范条款拆解，均对应 [上游原文](../上游原文/README.md) 的固定提交；行号以归档原样文件为准。总览见 [机制与源码拆解](../机制与源码拆解.md)。

| 文档 | 覆盖文件 | 重点 |
| --- | --- | --- |
| [协议帧与传输边界](协议帧与传输边界-PROTOCOL-HTTP2_http2_server拆解.md) | `grpc/doc/PROTOCOL-HTTP2.md`、`grpc-go/internal/transport/http2_server.go`、`http_util.go`、`defaults.go` | 请求/响应语法、`operateHeaders` 逐项对照、保留头与 `-bin` 解码、并发流上限、DATA 两级流控、RST_STREAM 映射 |
| [反射与服务发现](反射与服务发现-serverreflection_reflection_pb拆解.md) | `grpc-go/reflection/serverreflection.go`、`grpc_reflection_v1/reflection.pb.go`、`reflection_grpc.pb.go`、`grpc_reflection_v1alpha/reflection.pb.go`、`grpc/doc/server-reflection.md` | v1/v1alpha 双注册、proto 版本与生成头、五类查询、`Services`/`DescriptorResolver` 收窄、反射双向流与授权 |
| [方法授权与 metadata](方法授权与metadata-server_interceptor_metadata_authz拆解.md) | `grpc-go/server.go`、`interceptor.go`、`metadata/metadata.go`、`authz/grpc_authz_server_interceptors.go`、`grpc-gateway/runtime/mux.go`、`context.go` | 服务注册与分发、拦截器链、RBAC 拒绝路径、metadata 进入 context、Authorization 顺序与 `X-Forwarded-*` 防冒名 |
| [网关转码与服务身份](网关转码与服务身份-gateway_mux_context_tls拆解.md) | `grpc-gateway/runtime/mux.go`、`handler.go`、`errors.go`、`docs/.../grpc_api_configuration.md`、`examples/.../a_bit_of_everything.proto`、`grpc-go/credentials/tls.go`、`credentials.go`、`grpc/doc/server_side_auth.md` | `google.api.http` 与网关版本、ServeMux 路由与回退、状态码映射、TLS 1.2/ALPN/Authority、`AuthInfo` 与 C-core `AuthContext` 差异 |

<!-- kb-navigation:start -->

- [协议帧与传输边界-PROTOCOL-HTTP2_http2_server拆解.md](协议帧与传输边界-PROTOCOL-HTTP2_http2_server拆解.md)
- [反射与服务发现-serverreflection_reflection_pb拆解.md](反射与服务发现-serverreflection_reflection_pb拆解.md)
- [方法授权与metadata-server_interceptor_metadata_authz拆解.md](方法授权与metadata-server_interceptor_metadata_authz拆解.md)
- [网关转码与服务身份-gateway_mux_context_tls拆解.md](网关转码与服务身份-gateway_mux_context_tls拆解.md)

<!-- kb-navigation:end -->
