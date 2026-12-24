# 后量子迁移（PQC）

本目录收录后量子标准原语、参数集与迁移时间线，以及 TLS 1.3 混合密钥交换和 X.509 复合证书/算法的机制拆解与配置代码卡。上游标准 PDF、RFC/草案原文与开源实现源码按只读原件归档于 [上游原文/](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 专题入口

| 编号 | 文档 | 核心内容与证据状态 |
| --- | --- | --- |
| R-DEEP-131 | [算法标准与参数集.md](算法标准与参数集.md) | FIPS 203 ML-KEM、FIPS 204 ML-DSA、FIPS 205 SLH-DSA 参数集与密钥/密文/签名尺寸、安全类别与经典比特强度对应；NIST IR 8547 **2026-10 正式版**（2030 废弃 / 2035 禁用、联邦高价值系统 2030/2031 节点）。证据状态：`文档核对` |
| R-DEEP-132 | [混合密钥交换与复合证书.md](混合密钥交换与复合证书.md) | `draft-ietf-tls-hybrid-design`（已出版 RFC 9954）与 `X25519MLKEM768`（RFC 10024，组 ID 4588/`0x11EC`、ML-KEM 在前拼接）；复合 ML-DSA（RFC 10073）与复合 ML-KEM（仍为 `draft-ietf-lamps-pq-composite-kem-24`，已纠偏“RFC 9880”误引）；OpenSSL 3.5、BoringSSL、cert-manager v1.22 `MLDSAPrivateKeys` 门控源码核对。证据状态：`静态摘录` |
| R-DEEP-132 配置 | [代码卡/混合套件配置.md](代码卡/混合套件配置.md) | OpenSSL 3.5 `openssl.cnf` 混合组与 HRR 回退命名档、cert-manager controller/webhook 双门控与 `MLDSA` Certificate YAML 模板、校验与回滚。证据状态：`静态摘录` |

## 使用提醒

- 混合密钥交换（KEX 机密性、抗“先存后解”）与复合/后量子签名证书（身份认证、抗量子伪造）解决不同问题，部署上需要分别验证；纯 ML-DSA 证书不等于 RFC 10073 复合 ML-DSA 证书。
- 上游非 MIT 文件（IETF Trust、Apache-2.0 等）均独立保留许可与哈希，不并入本库自写 MIT 正文。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [混合密钥交换与复合证书.md](混合密钥交换与复合证书.md)
- [算法标准与参数集.md](算法标准与参数集.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
