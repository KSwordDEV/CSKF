# gRPC 与网关边界：来源说明

本说明对应专题 [gRPC 与网关边界](../../../Web安全/gRPC与网关边界/README.md)，归档与整理日期为 **2026-12-22**。本专题只保存公开的 gRPC 协议规范、参考实现与网关源码，以及本库补写的中文机制拆解、源码注释、检测映射与导读；未保存任何真实请求日志、令牌、客户端证书、私有 proto 或生产环境配置。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定版本 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | ---: |
| gRPC（CNCF） | <https://github.com/grpc/grpc> | `076b1cb980353eed12f4d18daa58ab00345c0119`（分支 `main`，2026-12-22T08:14:07Z） | Apache License 2.0（随附 `LICENSE`） | 9 |
| gRPC-Go（CNCF） | <https://github.com/grpc/grpc-go> | `80aaccd1c86767b29ba11a7a2486a4c6a5fba51b`（分支 `main`，2026-12-17T17:45:03Z，`version.go` 常量 `1.87.0-dev`） | Apache License 2.0（随附 `LICENSE`） | 25 |
| gRPC-Gateway（grpc-ecosystem） | <https://github.com/grpc-ecosystem/grpc-gateway> | `e846e8b5e1159bf9ca5d8be7c4d77ae99485f10e`（分支 `main`，2026-12-22T04:44:48Z，模块 `v2`） | BSD-3-Clause（随附 `LICENSE`，Copyright (c) 2015, Gengo, Inc.） | 18 |

合计 **52 个文件、986,187 字节**；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../Web安全/gRPC与网关边界/上游原文/SHA256SUMS.txt)，逐文件字节与角色见 [上游原文清单](../../../Web安全/gRPC与网关边界/上游原文/README.md)。三份许可原文均随上游原样保存。

版本边界：三个仓库各自取固定提交，`grpc-go` 源码版本为 `1.87.0-dev`，而 `grpc-gateway/go.mod` 要求 `google.golang.org/grpc v1.86.0`；本文不把两者当作同一发布版本，涉及具体行为时以所引用文件的固定提交为准。

## 2. 取得方式与校验

- 先用 GitHub REST API 读取三个仓库分支 HEAD，固定 commit SHA；再按该 SHA 用 contents API（`?ref=<sha>`）逐文件下载。本机未克隆完整仓库（全链超时）。
- 每个文件解码后本地计算 git blob SHA-1（`sha1("blob " + 字节数 + "\0" + bytes)`），与 contents API 返回的 blob SHA-1 和字节数核对一致才写入归档；随后对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 归档范围：`grpc` 取协议规范、状态码、反射、服务端认证与压缩文档；`grpc-go` 取服务注册/分发、拦截器、metadata、反射、HTTP/2 传输、TLS 凭据与 authz 拦截器；`grpc-gateway` 取路由、上下文映射、错误码、查询参数、转码生成器、安全文档与示例 proto/生成代码。未取测试、基准、构建脚本与其余语言实现。

## 3. 加工说明与证据状态

- **原文**：原样保存，不改写、不重排、不加注释；所有文件保持上游字节与行尾。文中 `file:line` 引用均对应归档的固定提交文件。
- **自写内容**：专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 下索引与 4 篇逐段拆解（协议帧与传输边界、反射与服务发现、方法授权与 metadata、网关转码与服务身份）。文中“检测映射”“审计建议”“分层授权模型”均标注为审计建议，不冒充规范强制条款。
- **证据状态**：仅为**静态阅读与源码/规范条款核对**。未安装 Go 工具链，未编译或运行 `grpc-go` / `grpc-gateway`，未启动 HTTP/2、h2c 或 gRPC 服务，未构造 proto、未抓包或回放流量，未运行任何检测规则；不含“本机实测”或“来源报告”层。

## 4. 已知缺口与未覆盖范围

- `grpc/grpc` 仓库本提交中 `src/proto/grpc/reflection/` 路径不存在；反射 proto 的版本与字段信息以 `grpc-go/reflection/grpc_reflection_v1/reflection.pb.go`、`reflection_grpc.pb.go` 与 `grpc_reflection_v1alpha/reflection.pb.go` 的生成代码为准（生成自 `grpc/reflection/v1/reflection.proto` 与 `v1alpha/reflection.proto`，`protoc-gen-go v1.36.12`）。
- 未归档 `grpc-go/reflection/internal/serverreflection.go`（`ServerReflectionInfo` 五种查询的具体实现）、`authz/rbac_translator.go` 与 `internal/xds/rbac/*`（RBAC 策略的路径/主体匹配细节），文中对这些部分只给接口与调用链层面的结论，不虚构匹配算法细节。
- 未归档 Envoy、nginx、Traefik 等反向代理的 gRPC 转码/路由实现，也未归档 grpc-web 代理（Envoy grpc_web filter）与 gRPC-Web JS 客户端；`PROTOCOL-WEB.md` 仅作为线协议参考。
- 未归档具体业务 proto 与服务身份配置样例；`a_bit_of_everything.proto` 与生成的 `.pb.gw.go` 只用于说明 `google.api.http` 注解与转码调用链，不代表目标服务版本。
- 未归档 RFC 9113（HTTP/2）原文，HTTP/2 帧与流控语义在本文只依据 `PROTOCOL-HTTP2.md` 与 `grpc-go/internal/transport` 源码描述。
- 未实测反射在大型 proto 集上的枚举耗时、并发流上限与消息大小上限的实际拒绝边界，也未实测网关头匹配器在不同 HTTP 中间件改写头后的行为。
