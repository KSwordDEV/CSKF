# ECH 与 TLS 指纹

本目录说明 Encrypted Client Hello（ECH）对 TLS 1.3 明文 ClientHello 的改变、ECH 自身的填充与 GREASE 行为，以及 JA3、JA4、JARM 和 QUIC Initial 包填充在被动流量分析与主动设施指纹中的机制依据。上游标准文本与开源实现原样归档在 [上游原文/](上游原文/README.md)，逐文件哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 目录入口

- [机制与源码拆解.md](机制与源码拆解.md)：RFC 8446 §4.1.2 ClientHello 明文结构、ECH 规范（`draft-ietf-tls-esni-25` 已出版为 RFC 9849）Outer/Inner 结构与填充公式、uTLS 源码实现、JA3/JA4/JARM 指纹算法与 QUIC Initial 1200 字节填充；证据状态 `静态摘录`。
- [检测映射.md](检测映射.md)：Zeek、Suricata、Wireshark/tshark 与代理网关可观测字段、JA3/JA4/JARM/ECH 组合信号、误报边界与核对清单；证据状态 `文档核对`。

## 与库内其他主题的衔接

- 证书固定配置与 OkHttp/TrustKit 实现：[移动端证书固定代码卡](../../../移动安全/操作命令卡/代码卡/证书固定配置.md)。
- TLS 证书链与库级校验边界：[mbedTLS握手与证书校验边界](../mbedTLS握手与证书校验边界/README.md)、[rustls证书验证与握手机制边界](../rustls证书验证与握手机制边界/README.md)。
- 后量子混合组（如 `X25519MLKEM768`）会改变 ClientHello `key_share` 长度与指纹输入：[混合密钥交换与复合证书](../../../安全开发/密码学基础/后量子迁移/混合密钥交换与复合证书.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
