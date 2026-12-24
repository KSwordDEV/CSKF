# 拆解注释：对应表

本目录是 [机制与源码拆解.md](../机制与源码拆解.md) 的单点深入，共 4 篇。所有行号相对 `上游原文/sliver/`，上游为 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，取得日期 2026-12-20）。每篇中的“中文注”均为自行补写，引用代码为原文节选；全部为静态阅读，未编译、未运行。

## 对应表

| 注释 | 对应主文小节 | 主要源码文件 | 一句话内容 |
| --- | --- | --- | --- |
| [任务模型与Envelope.md](任务模型与Envelope.md) | 第二、三节 | `server/rpc/rpc.go`、`server/core/sessions.go`、`implant/sliver/runner/runner.go`、`protobuf/sliverpb/sliver.proto` | 三层 ID、Envelope 结构、同步 `RequestContext` 配对、异步 beacon 任务入库、session 主循环 |
| [传输层与信封编码.md](传输层与信封编码.md) | 第 3.1–3.2 节、第八节 | `implant/sliver/transports/mtls/mtls.go`、`implant/sliver/transports/httpclient/httpclient.go`、`implant/sliver/transports/session.go` | mTLS 签名头与长度前缀、HTTP 会话密钥/nonce/编码器/profile 头、DNS/WireGuard/命名管道入口 |
| [生成器与Stage构建.md](生成器与Stage构建.md) | 第五、六节 | `server/rpc/rpc-generate.go`、`server/generate/binaries.go`、`server/rpc/rpc-stager.go` | `Generate`/`GenerateStage`、模板化与模块重命名、格式分支、长度前缀/压缩/RC4/AES、TCP stager |
| [扩展机制与Wasm运行时.md](扩展机制与Wasm运行时.md) | 第七节 | `server/rpc/rpc-extensions.go`、`implant/sliver/extension/extension.go`、`implant/sliver/extension/wasm.go`、`implant/sliver/handlers/handlers_extensions.go` | 原生扩展单次加载锁、BOF 输出与能力位、Wasm 注册缓存与 Wazero 执行 |

## 阅读顺序

1. [任务模型与Envelope.md](任务模型与Envelope.md)（先建立“gRPC ↔ Envelope”的两层心智模型）
2. [传输层与信封编码.md](传输层与信封编码.md)（看 Envelope 怎样被各传输装帧）
3. [生成器与Stage构建.md](生成器与Stage构建.md)（看植入体与 stage 怎样被生成）
4. [扩展机制与Wasm运行时.md](扩展机制与Wasm运行时.md)（看运行期的动态代码加载）

## 出处

上游 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0；本目录为自行整理的注释，与主文互为索引。取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行。

<!-- kb-navigation:start -->

- [任务模型与Envelope.md](任务模型与Envelope.md)
- [传输层与信封编码.md](传输层与信封编码.md)
- [扩展机制与Wasm运行时.md](扩展机制与Wasm运行时.md)
- [生成器与Stage构建.md](生成器与Stage构建.md)

<!-- kb-navigation:end -->
