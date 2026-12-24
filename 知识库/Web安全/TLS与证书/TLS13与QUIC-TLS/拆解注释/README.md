# TLS 1.3 与 QUIC TLS 拆解注释

本目录按文件与职责保存带注释的源码摘录，均来自固定提交并保留原行号；注释只解释用途、输入、分支与边界，不改变上游代码。

- [01-quic-go握手与0RTT注释.md](01-quic-go握手与0RTT注释.md)：quic-go `internal/handshake/crypto_setup.go` 的会话票据、0-RTT 接受/拒绝、密钥安装与丢弃路径注释。
- [02-rustls密钥调度与QUIC接口注释.md](02-rustls密钥调度与QUIC接口注释.md)：rustls `tls13/key_schedule.rs` 与 `quic.rs` 的密钥派生、空间对齐与 `KeyChange` 接口注释。

<!-- kb-navigation:start -->

- [01-quic-go握手与0RTT注释.md](01-quic-go握手与0RTT注释.md)
- [02-rustls密钥调度与QUIC接口注释.md](02-rustls密钥调度与QUIC接口注释.md)

<!-- kb-navigation:end -->
