# TLS 1.3 与 QUIC TLS：上游原文归档说明

取得日期：2026-12-24。本目录保存「TLS 1.3 与 QUIC TLS」专题选定的 `quic-go`、`rustls` 源码与许可证，以及 RFC 8446、RFC 9000、RFC 9001、RFC 9002 全文，供离线核对。文件按上游相对路径原样保存，未改写；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `quic-go/` | [quic-go/quic-go](https://github.com/quic-go/quic-go)，标签 `v0.67.0`，提交 `a5535ff8c5dc8ebbd030f62134720f7cbab85353` | MIT（`quic-go/LICENSE`） | 1 许可 + 3 源码 |
| `rustls/` | [rustls/rustls](https://github.com/rustls/rustls)，标签 `v/0.23.49`，提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190` | MIT OR Apache-2.0（`rustls/LICENSE-MIT`、`rustls/LICENSE-APACHE`） | 2 许可 + 2 源码 |
| `RFC8446/` | [RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.txt)，2018-08，Standards Track，TLS 1.3 | IETF Trust 文档条款（BCP 78） | 1 |
| `RFC9000/` | [RFC 9000](https://www.rfc-editor.org/rfc/rfc9000.txt)，2021-05，Standards Track，QUIC 传输协议 | IETF Trust 文档条款（BCP 78） | 1 |
| `RFC9001/` | [RFC 9001](https://www.rfc-editor.org/rfc/rfc9001.txt)，2021-05，Standards Track，QUIC 使用 TLS | IETF Trust 文档条款（BCP 78） | 1 |
| `RFC9002/` | [RFC 9002](https://www.rfc-editor.org/rfc/rfc9002.txt)，2021-05，Standards Track，QUIC 丢失恢复与拥塞控制 | IETF Trust 文档条款（BCP 78） | 1 |

数量不计本说明与 `SHA256SUMS.txt`。`rustls` 的 Apache-2.0 选项与 RFC 文档为非 MIT 许可，独立归档，不并入自写 MIT 内容；`quic-go` 为 MIT，归档保留其 `LICENSE`。

## 文件说明

```text
quic-go/LICENSE
quic-go/internal/handshake/crypto_setup.go
quic-go/internal/handshake/updatable_aead.go
quic-go/internal/handshake/initial_aead.go
rustls/LICENSE-MIT
rustls/LICENSE-APACHE
rustls/rustls/src/quic.rs
rustls/rustls/src/tls13/key_schedule.rs
RFC8446/rfc8446.txt
RFC9000/rfc9000.txt
RFC9001/rfc9001.txt
RFC9002/rfc9002.txt
```

- `crypto_setup.go`：`CryptoSetup` 的 TLS 事件循环、`StartHandshake`、`HandleMessage`、0-RTT 会话票据校验与拒绝、读写密钥安装与丢弃、握手确认。
- `updatable_aead.go`：QUIC 1-RTT 数据包 AEAD、key phase 翻转与密钥更新（`defaultKeyUpdateInterval`、首轮间隔、旧密钥保留与丢弃）。
- `initial_aead.go`：RFC 9001 第 5.2 节 Initial 密钥派生（固定盐、连接 ID、`client in`/`server in`、`quic key`/`quic iv`），以及“Initial 不提供保密性，只做完整性保护”的注释。
- `quic.rs`：rustls 的 QUIC 适配层：`Connection`/`ClientConnection`/`ServerConnection`、`read_hs_in_space`、`write_hs`、`KeyChange`、传输参数扩展、`export_keying_material` 与 0-RTT 接受查询。
- `key_schedule.rs`：TLS 1.3 密钥调度（Early Secret、Handshake Secret、Master Secret、`client_early_traffic_secret`、握手/应用流量密钥、导出密钥、binder key），并在 QUIC 模式下保留 `quic.early_secret`。
- 四份 RFC：TLS 1.3 握手与记录层（8446）、QUIC 传输（9000）、TLS 集成与密钥派生/头部保护（9001）、恢复与拥塞控制（9002）。

## 排除范围与许可差异

- 未复制两个仓库的测试、示例、benchmark、fuzz 目录、Cargo/Go 依赖与文档站点；未复制任何真实 TLS 私钥、会话票据密钥或抓包。
- `rustls` 采用 MIT OR Apache-2.0 双许可，两个 `LICENSE-*` 均保留；`quic-go` 采用 MIT；RFC 为 IETF 文档条款，归档保留版权声明。
- 校验方式：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，逐行比对 12 个文件。
