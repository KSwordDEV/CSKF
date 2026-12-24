# 政务 CA 与联邦认证专题：上游原文归档说明

取得日期：2026-12-24。本目录保存 R-DEEP-175 选定的 Keycloak（SAML/OIDC 与 X.509 客户端证书认证）、Apache Santuario XML Security（XML DSig 验签与安全验证参数）固定提交源码，以及 IETF RFC 5280 全文，供离线核对联邦认证与证书链/签名校验机制。Git 来源以 `git clone --depth 1 --filter=blob:none --sparse`（keycloak）或 `git clone --depth 1 --filter=blob:none`（santuario）拉取后按固定提交复制，未改写文件字节；单文件均小于 5 MB。

各上游许可均非本项目自写 MIT（Apache-2.0 与 IETF Trust 文档条款），按「独立归档，不并入自写 MIT 内容」处理；保留各自 `LICENSE` / `LICENSE.txt` 文件。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 文件数（不含本说明与清单） |
| --- | --- | --- | --- |
| `keycloak/` | [keycloak/keycloak](https://github.com/keycloak/keycloak)，提交 `ce60841c614732531770409d53d214b48e085335`（默认分支浅克隆 HEAD） | Apache-2.0（[LICENSE.txt](keycloak/LICENSE.txt)）；独立归档，不并入自写 MIT 内容 | 6 |
| `santuario-xml-security-java/` | [apache/santuario-xml-security-java](https://github.com/apache/santuario-xml-security-java)，提交 `c64d2c5eef3b497b7f9a9999b0cba2c3186c266e`（默认分支浅克隆 HEAD） | Apache-2.0（[LICENSE](santuario-xml-security-java/LICENSE)）；独立归档，不并入自写 MIT 内容 | 3 |
| `RFC5280/` | [RFC 5280: Internet X.509 Public Key Infrastructure Certificate and Certificate Revocation List (CRL) Profile](https://www.rfc-editor.org/rfc/rfc5280.txt)，2008-05，Standards Track | IETF Trust 法律条款（BCP 78，2008 年版权声明）及代码组件条款；独立归档，不并入自写 MIT 内容 | 1 |

## 文件说明与选取理由

### keycloak（5 个源码文件 + LICENSE.txt）

- [saml-core/src/main/java/org/keycloak/saml/processing/core/util/XMLSignatureUtil.java](keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/util/XMLSignatureUtil.java)：`validate(Document, KeyLocator)`（L468–529）遍历全部 XML Signature 节点并记录 `signedNodes`，只有当根元素被签名、ArtifactResponse 仅含单一签名协议负载、或全部 `Assertion` 节点均在 `signedNodes` 集合内时才返回 `true`（L527 注释日志 `SAML Response document may contain malicious assertions` 用于拦截 XSW 结构混淆）。
- [saml-core/src/main/java/org/keycloak/saml/processing/core/saml/v2/util/SignatureUtil.java](keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/saml/v2/util/SignatureUtil.java)：`validate(byte[], byte[], PublicKey)`（L118–135）用公钥算法名构造 JCA `Signature` 实例并 `initVerify`/`verify`；重载方法（L149 起）支持显式指定签名算法 URI 的 Redirect Binding 验签方向。
- [services/src/main/java/org/keycloak/authentication/authenticators/x509/AbstractX509ClientCertificateAuthenticator.java](keycloak/services/src/main/java/org/keycloak/authentication/authenticators/x509/AbstractX509ClientCertificateAuthenticator.java)：X.509 客户端证书登录器的吊销与吊销列表配置项常量，含 `x509-cert-auth.crl-checking-enabled`、`x509-cert-auth.ocsp-checking-enabled`、`x509-cert-auth.crldp-checking-enabled`、`x509-cert-auth.crl-relative-path`、`x509-cert-auth-crl-abort-if-non-updated`（L61–69）与构造 `Revocation` 参数（L118–122）。
- [services/src/main/java/org/keycloak/protocol/oidc/OIDCLoginProtocol.java](keycloak/services/src/main/java/org/keycloak/protocol/oidc/OIDCLoginProtocol.java)：OIDC 协议参数常量：`SCOPE_PARAM`、`CODE_PARAM`、`RESPONSE_TYPE_PARAM`、`ID_TOKEN_HINT`、`CODE_CHALLENGE_PARAM`、`CODE_CHALLENGE_METHOD_PARAM`（PKCE）。
- [services/src/main/java/org/keycloak/crypto/AsymmetricSignatureProvider.java](keycloak/services/src/main/java/org/keycloak/crypto/AsymmetricSignatureProvider.java)：非对称 JWS 签名/验签上下文工厂。`verifier(KeyWrapper)`（L49–51）先调用 `SignatureProvider.checkKeyForVerification(key, algorithm, KeyType.RSA)` 核对密钥用途、算法与密钥类型，再构造 `ServerAsymmetricSignatureVerifierContext`。
- [LICENSE.txt](keycloak/LICENSE.txt)：Apache-2.0 全文。

### santuario-xml-security-java（2 个源码文件 + LICENSE）

- [src/main/java/org/apache/xml/security/signature/XMLSignature.java](santuario-xml-security-java/src/main/java/org/apache/xml/security/signature/XMLSignature.java)：经典 DOM XML DSig 实现。含算法 URI 常量（L81–133，含 `ALGO_ID_SIGNATURE_RSA_SHA1`、`ALGO_ID_SIGNATURE_DSA` 等历史算法名）、`secureValidation` 构造器与上下文传递（L546–636，将 `secureValidation` 传入 `SignedInfo`、`KeyInfo`、`XMLUtils.registerIdAttribute`）、`checkSignatureValue(X509Certificate)` / `checkSignatureValue(Key)`（L961–983）。
- [src/main/java/org/apache/xml/security/signature/Reference.java](santuario-xml-security-java/src/main/java/org/apache/xml/security/signature/Reference.java)：`Reference` 变换与摘要校验约束。`MAXIMUM_TRANSFORM_COUNT = 5`（L116），`secureValidation` 开启时限制变换链长度（L253）并拒绝 MD5 摘要（L296）。
- [LICENSE](santuario-xml-security-java/LICENSE)：Apache-2.0 全文。

### RFC5280

- [RFC5280/rfc5280.txt](RFC5280/rfc5280.txt)：RFC 5280 官方纯文本全文，352,580 字节。§6 `Certification Path Validation` 起于 L3945（L3947–3968 说明路径验证校验 subject DN/SAN 与公钥绑定、约束来自路径证书与依赖方输入、有效路径以信任锚证书起始，信任锚选择属于策略问题）。用于核对政务 CA 证书链长度、名称约束、基本约束与信任锚配置语义；具体分节条款以 RFC 内目录为准。

## 未取得的材料与排除范围

- **GB/T 22239-2019《信息安全技术 网络安全等级保护基本要求》与电子印章行业标准全文原件**：未在本目录归档受版权保护的国家标准全文。正文对「等保 2.0 三级身份鉴别」（GB/T 22239-2019 安全计算环境 8.1.4.1）与电子印章体系的说明按公开条款编号与工程通用结构核对，标为 `文档核对`，不冒充标准原文逐字摘录。
- **政务 CA 生产根证书与机构证书**：任何真实政务 CA 私钥、生产证书库、机构令牌 PIN 均未收集；本文只用上游代码与公开 RFC/开源参数说明机制。
- 未复制 Keycloak/Santuario 的测试类、构建脚本、第三方依赖与文档站点整站页面。
