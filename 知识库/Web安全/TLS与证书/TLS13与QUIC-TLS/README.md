# TLS 1.3 与 QUIC TLS

本目录对照 RFC 8446/9000/9001/9002 与 quic-go 0.67.0、rustls 0.23.49 固定源码，拆解 TLS 1.3 密钥调度、QUIC 握手空间、Initial/0-RTT/1-RTT 密钥、key update 与传输参数校验。

- [机制与源码拆解.md](机制与源码拆解.md)：TLS 1.3 握手与密钥调度、QUIC TLS 集成、Initial 派生、0-RTT 拒绝路径、key update、检测观测与核对清单。
- [拆解注释/README.md](拆解注释/README.md)：quic-go `cryptoSetup` 与 rustls `key_schedule`/`quic` 的逐段注释。
- [上游原文/README.md](上游原文/README.md)：quic-go、rustls 与四份 RFC 的固定快照与 SHA-256 清单。

相关入口：[TLS 与证书](../README.md)、[rustls 证书验证与握手机制边界](../rustls证书验证与握手机制边界/机制与源码拆解.md)、[mbedTLS 握手与证书校验边界](../mbedTLS握手与证书校验边界/机制与源码拆解.md)、[写作规范](../../../../项目文档/写作规范.md)。

<!-- kb-navigation:start -->

- [机制与源码拆解.md](机制与源码拆解.md)
- [拆解注释/](拆解注释/README.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
