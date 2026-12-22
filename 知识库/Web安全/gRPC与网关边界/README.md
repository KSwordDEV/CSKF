# gRPC 与网关边界

本专题拆解 gRPC 从 HTTP/2 线协议到服务方法分发、反射发现、metadata 上下文、流式调用与服务身份的配置边界，并对照 gRPC-Gateway 的 HTTP/1.1 JSON 转码入口。以 **`grpc/grpc` 的 `PROTOCOL-HTTP2.md`** 为协议基线，逐段对照 **`grpc/grpc-go`（`1.87.0-dev`）** 与 **`grpc-ecosystem/grpc-gateway`（`v2`）** 固定提交源码，聚焦反射、方法授权、metadata、网关转码、流式调用和服务身份怎样对应，以及只检查单一入口会漏掉什么；同时保留 proto 版本与网关版本证据。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 版本基线、HTTP/2 请求到服务方法分发、反射双版本暴露面、拦截器与 RBAC、metadata 与冒名边界、网关转码链、并发流与流控、TLS 服务身份、分层授权模型与审计落点 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文源码与规范条款拆解入口 |
| [协议帧与传输边界：PROTOCOL-HTTP2 与 http2_server 拆解](拆解注释/协议帧与传输边界-PROTOCOL-HTTP2_http2_server拆解.md) | 请求/响应语法、`operateHeaders` 对照、保留头与 `-bin` 解码、并发流上限、DATA 两级流控、RST_STREAM 映射 |
| [反射与服务发现：serverreflection 与 reflection.pb 拆解](拆解注释/反射与服务发现-serverreflection_reflection_pb拆解.md) | v1/v1alpha 双注册、proto 源路径与 `protoc-gen-go v1.36.12`、五类查询、`Services`/`DescriptorResolver` 收窄、双向流授权 |
| [方法授权与 metadata：server、interceptor、metadata 与 authz 拆解](拆解注释/方法授权与metadata-server_interceptor_metadata_authz拆解.md) | 服务注册与分发、拦截器链、RBAC 拒绝路径、metadata 进入 context、`Authorization` 顺序与 `X-Forwarded-*` 防冒名 |
| [网关转码与服务身份：gateway mux/context 与 credentials/tls 拆解](拆解注释/网关转码与服务身份-gateway_mux_context_tls拆解.md) | `google.api.http` 与网关版本、ServeMux 路由与回退、gRPC→HTTP 状态码映射、TLS 1.2/ALPN/Authority、C-core `AuthContext` 差异 |
| [检测映射](检测映射.md) | 原生 HTTP/2 与网关 HTTP/1.1 观测层、协议/反射/授权/metadata/转码/身份判据、检测逻辑骨架与误报治理 |
| [上游原文清单](上游原文/README.md) | 52 个固定版本归档文件（`grpc` 9 个、`grpc-go` 25 个、`grpc-gateway` 18 个）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/gRPC与网关边界.md) | 独立来源登记、固定提交、许可边界、未编译/未运行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [gRPC](../gRPC/README.md)
- [WebSocket连接与消息](../WebSocket连接与消息/README.md)
- [检测响应](../../检测响应/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
