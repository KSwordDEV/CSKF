# gRPC 与网关边界：上游原文清单

本目录归档专题所依赖的 3 个固定版本上游仓库文件，共 **52 个文件 / 986,187 字节**，全部原样保存、未改写、未转换行尾。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源、许可与未运行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/gRPC与网关边界.md)。

| 来源 | 固定版本 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| `grpc/grpc` | `076b1cb980353eed12f4d18daa58ab00345c0119`（分支 `main`，committer 2026-12-22T08:14:07Z） | Apache License 2.0（`LICENSE`） | `grpc/` | 9 | 90,058 |
| `grpc/grpc-go` | `80aaccd1c86767b29ba11a7a2486a4c6a5fba51b`（分支 `main`，committer 2026-12-17T17:45:03Z） | Apache License 2.0（`LICENSE`） | `grpc-go/` | 25 | 423,435 |
| `grpc-ecosystem/grpc-gateway` | `e846e8b5e1159bf9ca5d8be7c4d77ae99485f10e`（分支 `main`，committer 2026-12-22T04:44:48Z） | BSD-3-Clause（`LICENSE`） | `grpc-gateway/` | 18 | 472,694 |
| 合计 | — | — | — | **52** | **986,187** |

## 归档文件与角色

### `grpc/`（9 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 30,191 | Apache License 2.0 全文 |
| `doc/PROTOCOL-HTTP2.md` | 16,105 | gRPC over HTTP/2 线协议规范：方法路径、帧、头与 trailer、状态码映射 |
| `doc/PROTOCOL-WEB.md` | 5,106 | gRPC-Web 草案：HTTP/1.1 兼容封装与 trailers 编码 |
| `doc/http-grpc-status-mapping.md` | 1,416 | HTTP 状态码到 gRPC 状态码的映射 |
| `doc/statuscodes.md` | 8,957 | gRPC 状态码定义与通用处理原则 |
| `doc/server-reflection.md` | 8,263 | 服务端反射机制、v1/v1alpha 设计与反向代理注意事项 |
| `doc/server_side_auth.md` | 4,264 | C-core 服务端认证上下文（AuthContext）与 peer 身份来源 |
| `doc/compression.md` | 6,298 | 消息压缩协商机制 |
| `doc/core/transport_explainer.md` | 9,458 | C-core 传输层概览 |

### `grpc-go/`（25 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 11,358 | Apache License 2.0 全文 |
| `go.mod` | 1,709 | 模块版本 `google.golang.org/grpc`，Go 1.26.0 与依赖 |
| `version.go` | 687 | 源码版本常量 `1.87.0-dev` |
| `server.go` | 65,760 | 服务注册、方法分发、未知服务/方法、拦截器链、消息大小与并发流选项 |
| `stream.go` | 67,753 | 客户端/服务端流接口，消息收发与头部/trailer 写入 |
| `interceptor.go` | 5,493 | 一元/流式服务端拦截器类型定义 |
| `metadata/metadata.go` | 13,023 | metadata 容器、进出站 context、键归一化与二进制值 |
| `Documentation/grpc-metadata.md` | 7,808 | metadata 的使用约定与保留头说明 |
| `Documentation/server-reflection-tutorial.md` | 4,590 | 反射服务启用教程 |
| `Documentation/grpc-auth-support.md` | 3,220 | 认证支持概览与 TLS/mTLS 能力边界 |
| `reflection/serverreflection.go` | 5,813 | 反射服务注册（v1 + v1alpha）、服务信息与解析器选项 |
| `reflection/README.md` | 448 | 反射包说明 |
| `reflection/grpc_reflection_v1/reflection.pb.go` | 29,063 | v1 反射 proto 生成代码：请求 oneof 与五种查询 |
| `reflection/grpc_reflection_v1/reflection_grpc.pb.go` | 6,264 | v1 `ServerReflectionInfo` 双向流方法路径与 ServiceDesc |
| `reflection/grpc_reflection_v1alpha/reflection.pb.go` | 34,581 | v1alpha 反射 proto 生成代码（已废弃标记） |
| `internal/transport/http2_server.go` | 49,939 | HTTP/2 服务端：HEADERS 解析、metadata 装配、并发流上限与 DATA 流控 |
| `internal/transport/http_util.go` | 16,839 | 保留头/白名单头、-bin 编解码、超时与状态码映射 |
| `internal/transport/transport.go` | 28,964 | 传输接口、ServerStream 定义与流状态 |
| `internal/transport/defaults.go` | 2,076 | 默认窗口 65535、头列表上限、keepalive 等常量 |
| `internal/transport/handler_server.go` | 19,979 | net/http Handler 桥接（h2c/反代场景）与请求头解析 |
| `credentials/tls.go` | 11,436 | TLS 凭据构造、TLS 1.2 下限、ALPN 与 ServerName 覆盖 |
| `credentials/credentials.go` | 14,096 | AuthInfo、TLSInfo、CommonAuthInfo 与安全等级接口 |
| `authz/grpc_authz_server_interceptors.go` | 7,607 | 静态/文件热更新 RBAC 拦截器与拒绝路径 |
| `codes/codes.go` | 9,418 | gRPC 状态码枚举 |
| `status/status.go` | 5,511 | status 构造、代码提取与错误转换 |

### `grpc-gateway/`（18 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,511 | BSD-3-Clause 许可全文 |
| `go.mod` | 474 | 模块 `github.com/grpc-ecosystem/grpc-gateway/v2`，依赖 grpc v1.86.0 |
| `runtime/mux.go` | 29,167 | HTTP 路由、HeaderMatcher、请求分发与 404/405/400 路径 |
| `runtime/handler.go` | 8,581 | 一元与服务端流响应转发、trailer 处理 |
| `runtime/context.go` | 15,665 | HTTP 头 → gRPC metadata 映射、超时、Authorization 与 X-Forwarded-* 防冒名 |
| `runtime/errors.go` | 8,421 | gRPC 状态码 → HTTP 状态码映射与默认错误处理器 |
| `runtime/marshaler_registry.go` | 6,424 | 按 Content-Type / Accept 选择 marshaler |
| `runtime/query.go` | 24,336 | 路径参数、查询参数与 body 填充 proto 消息 |
| `runtime/pattern.go` | 13,235 | google.api.http 路径模式匹配与转义 |
| `runtime/marshal_jsonpb.go` | 17,660 | protojson 序列化与请求体解码 |
| `protoc-gen-grpc-gateway/internal/gengateway/generator.go` | 6,072 | 转码代码生成入口 |
| `protoc-gen-grpc-gateway/internal/gengateway/template.go` | 39,761 | 转码代码模板：调用链、metadata 与流处理生成 |
| `docs/docs/mapping/grpc_api_configuration.md` | 7,940 | 无注解生成与 YAML 外部 HTTP 规则配置 |
| `docs/docs/mapping/customizing_your_gateway.md` | 17,740 | 自定义路径、方法、marshaler 与错误响应 |
| `docs/docs/operations/security_considerations.md` | 7,928 | 网关侧安全注意事项（CORS、后端地址、超时等） |
| `docs/docs/operations/annotated_context.md` | 1,675 | 把网关侧上下文注入 gRPC metadata 的做法 |
| `examples/internal/proto/examplepb/a_bit_of_everything.proto` | 29,319 | 带 `google.api.http` 注解的示例 proto（版本与转码规则实证） |
| `examples/internal/proto/examplepb/a_bit_of_everything.pb.gw.go` | 236,785 | 由示例 proto 生成的网关代码（实际调用路径与 metadata 传递） |

## 取得方式与校验

- 三个仓库均通过 GitHub REST API 读取分支 HEAD 确定固定提交 SHA，再按该 SHA 用 contents API（`?ref=<sha>`）逐文件下载。未克隆完整仓库。
- 每个文件解码后本地计算 `git blob SHA-1`（`sha1("blob " + 字节数 + "\0" + bytes)`），与 contents API 返回的 blob SHA-1 和字节数一致才写入归档；再对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 52 个文件全部按固定提交逐文件下载并校验；`sha256sum -c SHA256SUMS.txt` 在本目录实测 52/52 OK。
- 版本边界：`grpc-go` 源码常量为 `1.87.0-dev`，`grpc-gateway` 的 `go.mod` 依赖 `google.golang.org/grpc v1.86.0`，两者取自各自仓库 HEAD，不混用为同一发布版本的结论。

<!-- kb-navigation:start -->

- [grpc/](grpc/)
- [grpc-gateway/](grpc-gateway/)
- [grpc-go/](grpc-go/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
