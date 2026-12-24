# 政务 CA、电子印章与统一身份联邦认证（R-DEEP-175）

范围：电子政务统一身份认证平台的信任结构、政务 CA 与电子印章机制、X.509 证书链与吊销核对、SAML 2.0 与 OIDC 联邦认证、签名与验签配置拆解，以及 GB/T 22239-2019（等保 2.0）三级身份鉴别要求与安全观测映射。本文衔接 `R-AUDIT-22` 法规与等保合规基线，库内已收录的等保审计日志核对见 [等保2.0日志审计.md](../../../安全治理与合规/检查卡/等保2.0日志审计.md)；SAML 攻击侧的离线断言检查工具与 Python 脚本见 [SAML攻击检测.md](../../../身份权限/凭据获取与身份攻击/检查卡/SAML攻击检测.md)，本文侧重政务 CA/签章与联邦配置本身的验签逻辑与检测映射。

证据状态：**文档核对**（核对库内固定提交的 Keycloak、Apache Santuario 源码与 RFC 5280 全文，并结合公开等保条款编号整理；未在真实政务 CA、政务外网或生产 SSO 门户上做登录、签名或伪造测试）。GB/T 22239-2019 与电子印章行业标准全文原件未归档，相关条款按公开编号核对、不冒充逐字原文，原因见 [上游原文/README.md](上游原文/README.md)。

## 1. 总体架构与信任边界

政务统一身份认证的典型分层（跨部门 federated IdP/SP 或统一门户模式）：

| 层 | 组成 | 信任职责 | 关键失效后果 |
| --- | --- | --- | --- |
| 信任锚层 | 政务根 CA / 政务外网 CA 根证书库、部门 CA、机构 UKey 内私钥与签名证书 | 约束哪些 CA 可为公务人员、机构或系统设备签发身份证书 | 根证书被误替换或信任库混入非政务自签 CA → 任意伪造身份或假签名被接受 |
| 凭证与印章层 | X.509 数字证书（身份认证证书与数字签名证书常分离）、电子印章（印章图样数据 + 制章人/使用单位信息 + 证书与签名封装的签章结构） | 把「人/单位」与「密钥/印章使用权」绑定；签章时对文档摘要与印章信息做签名 | 证书与印章登记主体不一致、印章脱离原文数据单独复制粘贴、私钥口令弱保护导致代签 |
| 协议联邦层 | SAML 2.0（政务 SSO 门户 ↔ 业务系统 SP）、OIDC/OAuth 2.0（统一身份平台 ↔ 移动办公/微服务客户端） | 跨域传递已认证身份断言或 ID Token/Access Token，声明 Issuer、Audience、Recipient、有效期与签名 | 验签未强制、受众/接收方未校验、XSW（XML Signature Wrapping）或重放导致身份冒用 |
| 接入与审计层 | 业务应用、政务网闸/前置接入网关、统一认证日志与电子签章审计系统 | 执行等保 2.0 三级身份鉴别与会话控制，留存认证、签章、验签失败与权限变更日志 | 只记录业务操作不记录签名证书指纹/断言 ID/验签结果，事后无法追责到具体证书与签名事件 |

## 2. 政务 CA 与 X.509 证书链机制

### 2.1 证书层级、密钥用法与双证书体系

- **层级链**：根 CA（自签、离线保存根私钥）→ 政策/运营中间 CA（限制 `BasicConstraints` `cA=TRUE` 与 `PathLen`）→ 最终实体证书（个人、机构、设备或服务器，`BasicConstraints` `cA=FALSE`）。政务体系中常见个人证书、机构证书与设备/网站服务器证书并存。
- **双证书分离**：国内政务 CA 常见「签名证书 + 加密证书」双证书模型——签名证书对应签名私钥（用于不可否认的数字签名/签章，私钥不出卡、不托管恢复），加密证书对应加密公钥/私钥（用于数据加密与密钥协商，其私钥在特定法规与密钥托管制度下可由授权机构备份恢复）。验证签名时若错用加密证书公钥、或签章软件用加密私钥执行数字签名，会造成验签语义混乱（`文档核对`，具体双证书 DN 与密钥用法扩展按现场 CA 规范核对）。`KeyUsage`（数字签名 `digitalSignature` vs 密钥加密 `keyEncipherment`）与非否认/内容承诺位必须分开核对。
- **路径验证依据**：[RFC 5280 全文](上游原文/RFC5280/rfc5280.txt) §6 `Certification Path Validation`（L3945–3968）原文要点：
  - `The basic constraints and policy constraints extensions allow the certification path processing logic to automate the decision making process.`
  - `Valid paths begin with certificates issued by a trust anchor. The algorithm requires the public key of the CA, the CA's name, and any constraints upon the set of paths that may be validated using this key.`
  - `The selection of a trust anchor is a matter of policy: it could be the top CA in a hierarchical PKI, the CA that issued the verifier's own certificate(s), or any other CA in a network PKI.`
  这意味着：客户端/服务端信任库信任的「根」本身就是策略输入，政务系统若信任了操作系统默认全局 CA 而不限定政务 CA 证书指纹或专用 truststore，任何能进入全局信任库的 CA 签发的同名/相似主题证书都可能被纳入候选验证路径。库内更完整的证书链与信任锚运维说明见 [证书身份与运维机制与源码拆解.md](../../../身份权限/证书身份与运维/机制与源码拆解.md)。

### 2.2 吊销检查与有效期核对的配置锚点

[AbstractX509ClientCertificateAuthenticator.java](上游原文/keycloak/services/src/main/java/org/keycloak/authentication/authenticators/x509/AbstractX509ClientCertificateAuthenticator.java)（Keycloak X.509 客户端证书认证器）定义了可对照的吊销控制开关（L61–69 常量名原样摘录）：

- `x509-cert-auth.crl-checking-enabled`（L61 `ENABLE_CRL`）与 `x509-cert-auth.crl-relative-path`（L68 `CRL_RELATIVE_PATH`）：启用 CRL 与 CRL 文件路径；
- `x509-cert-auth.ocsp-checking-enabled`（L62 `ENABLE_OCSP`）与 `x509-cert-auth.crldp-checking-enabled`（L64 `ENABLE_CRLDP`）：OCSP 在线状态查询与证书内嵌 CRL Distribution Point 扩展拉取；
- `x509-cert-auth-crl-abort-if-non-updated`（L69 `CRL_ABORT_IF_NON_UPDATED`）：CRL 过期/未按期更新时是否直接中止验证（L118–122 传入 `Revocation` 配置构造器，含 `crlAbortIfNonUpdated`、`cRLEnabled`、`cRLDPEnabled`、`cRLrelativePath`）。

运维取舍边界：开启 `crlAbortIfNonUpdated=true` 能提高过期 CRL 下的安全性，但 CA/CRL 分发故障时会扩大为认证大面积不可用；若设为 `false` 或干脆关闭 CRL/OCSP，离职公务员证书或泄露 UKey 在吊销生效前仍可登录。核对清单应同时记录「吊销开关状态」与「CRL 最近更新时间（`thisUpdate`/`nextUpdate`）」，单看开关开启不等于吊销真正生效。

## 3. 电子印章机制与验签核对点

电子印章不是一张透明 PNG 图片，而是**印章结构化数据 + 数字签名封装**。按公开通用模型（GB/T 38540《信息安全技术 安全电子签章密码技术规范》等标准体系，版次与具体 ASN.1 结构写卡时核对，`文档核对`）拆解：

1. **印章本体（ESSeal 结构）**：包含印章版本、印章编号、印章名称/图样元数据、印章属主（单位名称、统一社会信用代码等）、印章签发机构、有效起止日期、以及绑定**制章人/单位数字证书**（或其公钥/证书摘要）的信息；印章数据整体由印章签发机构的签名私钥签名形成签名值。验证印章首先要验「印章本身签名」与「印章签发机构证书信任链」，再核对印章有效期与状态（是否被注销/冻结）。
2. **签章结果（SignSeal / SignedDocument）**：对「待签文档摘要（或文档规范化后的字节哈希）+ 印章信息 + 签名证书信息 + 签章时间（可选可信时间戳 TSA 时间戳令牌）」计算电子签名。验签时必须核对：
   - 文档摘要是否匹配（防止「图章没动、正文换页」）；
   - 签章者证书链是否有效、证书主体/单位标识是否与印章登记的属主一致（防止「拿 A 单位有效证书替 B 单位印章结构签名」或伪造印章内嵌证书）；
   - 印章本身签名与有效期是否通过（过期印章、被注销印章在业务上应拒绝）；
   - 签名算法与哈希算法强度（排除 MD5、SHA-1 弱摘要用于新签章，具体禁用基线写卡时按密码行业规范核对）。
3. **可视化层与密码层分离**：PDF/OFD 电子公文或网页签章中，印章图样可以脱离签名独立复制到另一文件；网页显示「已盖章」图片或返回 `hasSealImage=true` 前端标志**不构成验签证据**。后端接口验签日志应记录独立的 `seal_cert_thumbprint`、`doc_digest_match`、`seal_validity_result` 字段（字段命名按现场平台核对）。

## 4. SAML 2.0 与 OIDC 联邦认证机制拆解

### 4.1 SAML 2.0：绑定方式与 XML 签名验证顺序

政务 SSO 常见 SAML 2.0 HTTP POST Binding（Base64 XML 表单自动提交）与 HTTP Redirect Binding（URL 参数 `SAMLRequest`/`SAMLResponse` + `Deflate` 压缩 + `SigAlg`/`Signature` 查询参数签名）：

- **Redirect Binding 裸签名验证**：签的是 URL 编码后的 `SAMLRequest=<...>&RelayState=<...>&SigAlg=<...>` 字符串（参数顺序、URL 编码方式必须与规范一致，解析器先解码再验签会引入规范化歧义）。Keycloak [SignatureUtil.java](上游原文/keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/saml/v2/util/SignatureUtil.java) L118–135 展示直接按公钥算法做 JCA 验签的入口：
  - `String algo = validatingKey.getAlgorithm();`（L128）→ `Signature sig = getSignature(algo);`（L129）→ `sig.initVerify(validatingKey);`（L131）→ `sig.update(signedContent);`（L132）→ `return sig.verify(signatureValue);`（L133）。另有支持显式 `signatureAlgorithm` 参数的重载（L149 起）供 Redirect 绑定按 `SigAlg` 选择摘要算法；验签前必须把 `SigAlg` 限制在允许的白名单（拒绝把 SHA-256 签名请求降级为 MD5 或 `SigAlg` 注入），这一点由调用方配置控制，写卡时核对其 `SigAlg` 白名单实现。
- **POST Binding XML DSig 与 XSW 防御**：XML 数字签名（ enveloped signature ）靠 `<ds:Reference URI="#...">` 引用断言或 Response 的 `ID` 属性；如果应用先按未验证的 XPath 找到第一个 `Assertion` 取用户名，再验另一个 `Signature` 节点，就会受到 XSW 攻击。Keycloak [XMLSignatureUtil.java](上游原文/keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/util/XMLSignatureUtil.java) `validate`（L468–529）给出了强约束参考实现（逐段中文注释见 [验签配置注释.md](拆解注释/验签配置注释.md)）：
  1. 先调用 `propagateIDAttributeSetup`（L472）注册 XML `ID` 属性，再收集全部 `Signature` 节点（L474），无签名返回 `false`；
  2. 遍历每个 `Signature` 节点并调用 `validateSingleNode` 验签，用 `HashSet<Node> signedNodes` 记录实际被签名覆盖的节点集合（L484–491），任一签名失败立即返回 `false`；
  3. 若根文档在 `signedNodes` 中直接返回 `true`（L493–496）；`ArtifactResponse` 仅当只含单个协议负载且该负载被签名时放行（L498–513）；
  4. 否则检查全部 `Assertion` 节点是否**每一个**都在 `signedNodes` 中（L515–527）；只要存在未签名 Assertion 就返回 `false` 并记录 `SAML Response document may contain malicious assertions. Signature validation will fail.`（L521）。
- **断言条件仍需独立校验**：签名有效只证明「这段 XML 是 IdP 私钥签的且未改」，不证明「这段断言是签给本 SP 的、仍在有效期内、未被重放」。必须另外核对 `Issuer`（精确匹配配置的 IdP entityID）、`Conditions/NotBefore` 与 `NotOnOrAfter`（带允许时钟偏差上限）、`AudienceRestriction/Audience`（等于本 SP entityID）、`SubjectConfirmationData` 的 `Recipient` 与 `InResponseTo`（匹配未完成的 AuthnRequest ID）。重放与 XSW 的离线日志字段及 Python 检测样例可复用 [SAML攻击检测.md](../../../身份权限/凭据获取与身份攻击/检查卡/SAML攻击检测.md)。

### 4.2 OIDC 联邦认证与 JWT 验签

- **协议参数锚点**：[OIDCLoginProtocol.java](上游原文/keycloak/services/src/main/java/org/keycloak/protocol/oidc/OIDCLoginProtocol.java) 定义核心参数：`SCOPE_PARAM = "scope"`（L90）、`CODE_PARAM = "code"`（L92）、`RESPONSE_TYPE_PARAM = "response_type"`（L93）、`ID_TOKEN_HINT`（L107）、`CODE_CHALLENGE_PARAM = "code_challenge"`（L140）与 `CODE_CHALLENGE_METHOD_PARAM = "code_challenge_method"`（L141）。政务统一身份平台对外提供 OIDC 时，授权码模式（`response_type=code`）配合 PKCE（`code_challenge`/`code_challenge_method=S256`）可降低授权码截获滥用风险；`state` 与 `nonce` 参数用于防 CSRF 与防 ID Token 重放（由客户端实现校验，`文档核对`）。
- **非对称 JWS 验签密钥核对**：[AsymmetricSignatureProvider.java](上游原文/keycloak/services/src/main/java/org/keycloak/crypto/AsymmetricSignatureProvider.java) 中 `verifier(KeyWrapper key)`（L49–51）先调用 `SignatureProvider.checkKeyForVerification(key, algorithm, KeyType.RSA)` 核对密钥类型与算法兼容，再返回验签上下文；`verifier(String kid)`（L44）支持按 JWT 头 `kid` 选密钥。
- **政务 OIDC 验签五项硬约束**：
  1. 固定 `alg` 白名单（如 RS256/PS256/ES256，**显式拒绝 `none`**），严禁把 JWT 头里的 `alg=HS256` 与 RSA 公钥混用造成算法混淆（HMAC 用公钥字符串当密钥）；
  2. 从受信任的 issuer 固定元数据地址拉取 JWKS，或按固定 `kid`→公钥映射配置缓存，`jku`/`x5u` 头不得直接指向未受信任的外部 URL（防 SSRF 与伪造密钥）；
  3. 核对 `iss`（严格等于政务 IdP issuer 字符串，含路径尾部 `/` 差异）、`aud`（含本客户端 `client_id`）、`azp`（多受众时必需）、`exp` 与 `iat`；
  4. 证书链或公钥轮换期须有多 `kid` 并存窗口，旧密钥撤销后及时清除缓存；
  5. Access Token 与 ID Token 不可混用（用 `aud`/`typ` 区分），内省接口（token introspection）用于 opaque token 时须使用机构客户端凭据并核对返回 `active=true`。

## 5. 等保 2.0 三级身份鉴别衔接与核对

依据 GB/T 22239-2019 第三级安全计算环境「身份鉴别」（8.1.4.1，`文档核对`，条款号供查阅定位，不冒充全文原件逐字摘录）的四项要求及本文场景的落地核对：

| 条款 | 公开要求方向 | 政务 CA / 联邦认证场景核对点 | 证据字段与日志 |
| --- | --- | --- | --- |
| 8.1.4.1 a) | 对登录用户进行身份标识和鉴别，身份标识具有唯一性，身份鉴别信息具有复杂度要求并定期更换 | 统一身份账号与人员唯一绑定（禁止部门共用账号；UKey 证书 DN 或 subjectAltName 映射到唯一用户 ID）；口令复杂度与轮换策略；证书身份映射表变更需双人审批 | `user_id`、`cert_subject_dn`、`cert_serial`、`cert_issuer`、`auth_method` |
| 8.1.4.1 b) | 应具有登录失败处理功能，配置并启用结束会话、限制非法登录次数和当登录连接超时自动退出等相关措施 | SSO 登录失败阈值与锁定时长（UKey 卡内 PIN 重试次数耗尽锁卡也要统计）；管理控制台会话空闲超时与强制下线 | `auth_result`、`failure_reason`、`lock_status`、`session_timeout` |
| 8.1.4.1 c) | 当进行远程管理时，应采取必要措施防止鉴别信息在网络传输过程中被窃听 | 管理面与统一身份后台只允许 HTTPS/TLS（禁用 SSLv3/TLS1.0 与弱套件）或运维堡垒机加密通道；口令与证书私钥永不明文上传（验签只用公钥） | TLS 版本/套件日志、堡垒机会话审计 ID、私钥导入告警（私钥文件上传请求体特征） |
| 8.1.4.1 d) | 应采用口令、密码技术、生物技术等两种或两种以上组合的鉴别技术对用户进行身份鉴别，且其中一种鉴别技术至少应使用密码技术来实现 | 典型合规组合：口令（第一因子）+ 政务 CA 数字证书/UKey 挑战签名（密码技术因子）；或 UKey PIN + 硬件密钥签名；仅静态口令或无签名的「证书编号字符串比对」不算密码技术鉴别 | `mfa_factors`（因子类型列表）、`signature_challenge_verified`（布尔）、`mfa_bypass_reason` |

注意与检测衔接：若平台配置了「免登白名单 IP」「内网信任自动登录」或应用侧开发后门 `skipAuth=true`，双因子组合鉴别在应用入口会被旁路，核对配置时必须同时检查应用网关与 SP 客户端的免认证规则。日志留存与等保审计项对照可复用库内 [等保2.0日志审计.md](../../../安全治理与合规/检查卡/等保2.0日志审计.md)。

## 6. 验签配置拆解入口与检测观测

### 6.1 验签配置拆解索引

上游验签构造参数（Santuario `XMLSignature(element, baseURI, secureValidation)` 如何将 `secureValidation` 传递到 `SignedInfo` 与 `KeyInfo`、`Reference` 如何限制 transform 数与 MD5）以及 Keycloak 的 `validate` 全链路源码块逐段注释，见 [拆解注释/验签配置注释.md](拆解注释/验签配置注释.md)。配置核对的核心原则：

- `secureValidation` 必须开启（true），不能为了兼容老系统 `CanonicalizationMethod` 或老旧变换而全局关闭；
- 允许的对称/非对称算法与摘要白名单要显式排除 RSA-MD5、HMAC-SHA1 弱摘要与不受信任 transform；
- 证书信任锚来自专用 truststore / 显式配置的 IdP 签名证书，而不是把报文里自带的 `<ds:X509Certificate>` 直接当作可信公钥（报文自报证书必须由已配置的 CA 链验过或按指纹白名单固定后才可用于验签）——WSS4J/Santuario 体系下「报文内嵌证书但未校验证书链即信任」是常见配置误区。

### 6.2 检测观测与核对清单

| 观测面 | 信号与日志字段 | 判据方向 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- | --- |
| XML 签名结构与 XSW | `signature_count`、`assertion_count`、`signed_reference_uris`、`verified_node_ids`、日志关键字 `malicious assertions` / `signature_verification=FAILED` | 单 Response 中 `assertion_count > 1` 且只有部分在 `signedNodes`；`Reference URI` 指向非本断言 ID；引用 URI 为空（`#` 或外部 URL） | 合法的 IdP 聚合响应、ArtifactResponse 代理请求（需按具体 Binding 白名单核对，不能一刀切禁多节点） | 断言/令牌伪造参考方向 `T1606`（Forge Web Credentials，子技术与版本写卡时核对）；SAML 重放子项写卡时核对 |
| 证书链与吊销 | `cert_issuer`、`cert_serial`、`cert_thumbprint`、`chain_verify_result`、`revocation_check_result`、`crl_last_update` | 证书链不受信、`crl_check=skipped` 突增、被吊销证书仍登录成功（策略放行）、CRL `nextUpdate` 超期未更新 | 隔离网闸导致 OCSP 超时回落（soft-fail），需区分网络故障与主动关闭吊销 | 写卡时核对 |
| OIDC/SAML 时间窗与受众 | `issuer`、`audience`、`recipient`、`in_response_to`、`not_before`、`not_on_or_after`、`exp`、`kid`、`alg` | `alg=none` 或非白名单 `alg`；`iss`/`aud` 与配置不符；断言 `ID` 在有效期内第二次出现（重放） | IdP/SP 服务器时钟偏差超过允许容差（如 60–180 秒）造成正常登录失败，需先查 NTP 同步状态 | 写卡时核对 |
| 电子印章与报文签章 | `seal_id`、`seal_owner_uscc`、`seal_cert_thumbprint`、`doc_digest_match`、`seal_verify_result`、`tsa_token_valid` | 文档摘要哈希不匹配；印章证书指纹与同单位历史登记不符；非工作时段或同一经办账号在异地 IP 密集发起大额/批量盖章请求 | 公文附件转版（OFD/PDF 重新排版）或合法重签会改变文档哈希，需核对原签章记录链 | 写卡时核对 |
| 等保组合鉴别旁路 | `auth_method`、`mfa_factors`、`mfa_bypass_reason`、`client_ip`、`source_portal` | 生产账号仅记录 `password` 单一因子但成功登录高权限管理功能；管理后台来源 IP 非运维网段 | 应急灾备账号启用本地应急认证（需绑定审批工单与事后审计） | 有效账户滥用方向参考 `T1078`（Valid Accounts，子技术按账号类型写卡时核对） |

现场核对清单：

- [ ] 政务业务 SP 客户端的信任库是否只包含指定政务 CA / IdP 签名证书（指纹核对），未混入个人导入根证书？
- [ ] SAML `Signature` 验证是否同时检查「Response 或所有 Assertion 被签名」以及 `Issuer/Audience/Recipient/NotOnOrAfter/InResponseTo`？
- [ ] OIDC 是否显式拒绝 `alg=none` 与 HMAC/RSA 算法混淆，固定 `iss`/`aud`/`azp`/`exp` 校验？
- [ ] CRL/OCSP 开关、`crlAbortIfNonUpdated` 策略、CRL 缓存更新时间与吊销失败日志是否纳入日常巡检？
- [ ] 电子印章验签接口是否独立校验印章本体签名、印章有效期、印章属主与签章者证书一致性及文档摘要，而非只展示印章图片？
- [ ] 三级系统管理后台与普通用户登录是否真正执行含密码技术因子的双因子组合鉴别，无未审批的 IP 免认证白名单？

## 7. 来源与许可

- **来源 1**：Keycloak，<https://github.com/keycloak/keycloak>，固定提交 `ce60841c614732531770409d53d214b48e085335`，库内归档 [上游原文/keycloak/](上游原文/keycloak/)（[XMLSignatureUtil.java](上游原文/keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/util/XMLSignatureUtil.java)、[SignatureUtil.java](上游原文/keycloak/saml-core/src/main/java/org/keycloak/saml/processing/core/saml/v2/util/SignatureUtil.java)、[AbstractX509ClientCertificateAuthenticator.java](上游原文/keycloak/services/src/main/java/org/keycloak/authentication/authenticators/x509/AbstractX509ClientCertificateAuthenticator.java)、[OIDCLoginProtocol.java](上游原文/keycloak/services/src/main/java/org/keycloak/protocol/oidc/OIDCLoginProtocol.java)、[AsymmetricSignatureProvider.java](上游原文/keycloak/services/src/main/java/org/keycloak/crypto/AsymmetricSignatureProvider.java)）；取得 2026-12-24；许可 Apache-2.0（[LICENSE.txt](上游原文/keycloak/LICENSE.txt)）。
- **来源 2**：Apache Santuario XML Security for Java，<https://github.com/apache/santuario-xml-security-java>，固定提交 `c64d2c5eef3b497b7f9a9999b0cba2c3186c266e`，库内 [XMLSignature.java](上游原文/santuario-xml-security-java/src/main/java/org/apache/xml/security/signature/XMLSignature.java) 与 [Reference.java](上游原文/santuario-xml-security-java/src/main/java/org/apache/xml/security/signature/Reference.java)；取得 2026-12-24；许可 Apache-2.0（[LICENSE](上游原文/santuario-xml-security-java/LICENSE)）。
- **来源 3**：IETF RFC 5280（<https://www.rfc-editor.org/rfc/rfc5280.txt>，2008-05，Cooper 等），库内 [rfc5280.txt](上游原文/RFC5280/rfc5280.txt)；取得 2026-12-24；许可为 IETF Trust 法律条款（BCP 78 下 2008 年版权声明，具体文本见文件末尾版权页）。
- **标准条款引用说明**：GB/T 22239-2019 8.1.4.1 按公开条款编号核对（`文档核对`），标准版权归国家标准化管理委员会发布机构所有，未复制标准全文；电子印章通用结构按公开电子签章体系说明整理。
- **独立归档声明**：上述上游均非 MIT 许可，**独立归档，不并入自写 MIT 内容**。SHA-256 清单见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，各文件字节哈希可复核。
- **适用条件与证据状态**：本文证据状态为 `文档核对`，适用于离线核对配置参数、字段名与验证逻辑方向；未在任何真实政务 CA、电子印章平台或 IdP/SP 上做动态验证。政务专网私有属性命名、地方 CA 证书扩展 OID、印章 ASN.1 字段与等保测评细则的地方实施口径需在具体项目写卡时核对。
- **本库补写部分**：架构分层表、电子印章核对流程、等保映射表、检测观测表与核对清单为本项目补写，采用 MIT。
