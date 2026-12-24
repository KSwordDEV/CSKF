# SAML 集成攻击视角

本专题从维基/协议机制层面梳理 SAML 2.0 Web SSO 中四类经典评估问题：**XML 签名包装（XSW）**、**签名剥离/签名要求配置缺失**、**XML 注释与规范化差异**、**断言重放窗口与未请求响应**。对应防御实现以 SimpleSAMLphp `v2.5.6` 与 pysaml2（固定提交）为对照样本，源码副本在 [上游原文/](上游原文/README.md)。本文只做源码静态阅读与协议分析，未运行实现、未构造或发送攻击报文；具体 CVE 与产品版本状态需另行查公告。

## 范围与阅读路径

- XMLDSig 验证侧：签名覆盖范围、`Reference` 约束、规范化方法、变换白名单、证书轮换。
- 消息与断言验证侧：Response/Assertion 至少一个签名、`InResponseTo`、`Destination`、Issuer、Audience、时钟偏斜。
- 消费侧：重复响应、断言 ID 重放缓存、多断言聚合时属性与取值顺序。
- 检测侧：验签失败日志、协议异常（未请求响应、重复断言、多断言）、XML 结构异常特征。
- 相邻材料：[SAML 断言处理与元数据信任](../SAML断言处理与元数据信任/README.md)（上游协议与元数据信任基线）；本页补充攻击机制、实现检查点与核对清单。

## 机制与材料拆解

### 1. XSW 与签名覆盖范围

SAML 的 XML 签名保护的是 `Reference` 指向的元素（`URI="#<ID>"`），而应用层读取的是解析器找到的业务节点。若验证器签名的节点与业务读取的节点不是同一个，或签名覆盖范围可被绕过，就出现 XML Signature Wrapping。防御上应强制：单个 `Reference`、`URI` 为 `#` 加被验证元素的 ID、仅允许 enveloped 签名与安全规范化/变换、拒绝 `<ds:Object>`。

pysaml2 在 [sigver.py](上游原文/pysaml2/src/saml2/sigver.py) 的 `_check_signature`（第 1355 行）集中实现这些约束，代码注释逐条列出：

- “signatures must have a single Reference element”（第 1416 行）；
- “the Reference element must have a URI attribute”（第 1417 行）；
- “the anchor points to the enclosing element's ID attribute”（第 1419 行）；
- `canonicalization_method.algorithm in ALLOWED_CANONICALIZATIONS`（第 1437 行）；
- `ALLOWED_TRANSFORMS` 校验变换集合（第 1446 行）；
- “The `<ds:Object>` element is not defined for use with SAML signatures … verifiers SHOULD reject signatures that contain a `<ds:Object>` element.”（第 1460–1463 行）。

校验通过后再轮换证书逐个验签，并调用 `cert_handler.verify_cert(last_pem_file)` 做证书有效性检查。`correctly_signed_message`（第 1537 行）按 `must` 决定是否强制要求签名；`verify_redirect_signature`（第 556 行）处理 HTTP-Redirect 绑定的查询串签名。

SimpleSAMLphp 的 [Message.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Message.php) 中 `checkSign`（第 141 行）从 IdP 元数据取出签名公钥逐个验证 `SignedElement`，失败抛 `NOTVALIDCERTSIGNATURE`（第 198 行）；`processResponse` 第 672 行分别检查 `$responseSigned = self::checkSign($idpMetadata, $response)`，`processAssertion` 第 753 行再验断言签名。其关键在于**最终的有效性依赖“验过的节点”与“读取的节点”一致**，以及元数据选择不被伪造 issuer 引导。

### 2. 签名剥离与“至少一个签名”策略

“签名剥离”指去掉断言或响应中的签名（或利用实现未要求签名），使未签名数据被接受。两套实现暴露的配置差异：

- SimpleSAMLphp `processAssertion` 第 766–767 行：若断言未通过验签且 `$responseSigned` 为假，抛 `Neither the assertion nor the response was signed.`。也就是说默认策略是“Response 或 Assertion 至少一个有效签名”，只签 Response 时未签名的 Assertion 可被接受（符合 SAML 核心的部分场景），但若部署未配置必须签名 Response，则两层都不签就会失败；相反，若响应被合法签名而其中断言内容被替换会取决于签名覆盖范围，这正是需要同时检查两层的原因。[Message.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Message.php) 中 `$requireSignedResponse = $saml2IntConfig->getOptionalBoolean('response.require_signed', false)`（第 676 行）仅在 SAML2INT 配置开启时强制 Response 签名。
- `validateMessage`（第 228 行）对 Logout/AuthnRequest 可读 `validate.logout`、`validate.authnrequest`；普通消息若带 Signature 或 constructed signed 且未显式禁用则强制检查，否则 `redirect.validate` 默认 `false`（第 235–256 行）。这意味着重定向绑定的请求默认不强制验签，取决于部署配置。
- pysaml2 `response.py` 的 `AuthnResponse.__init__`（第 477 行）默认 `allow_unsolicited=False`、`want_assertions_signed=False`、`want_assertions_or_response_signed=False`、`want_response_signed=False`（第 486–491 行），并把它们映射到 `self.require_signature` 与 `self.require_response_signature`（第 510–512 行）。`_assertion`（第 777 行）在无签名且 `require_signature` 为真时抛 `SignatureError("Signature missing for assertion")`（第 787 行）。因此集成方必须显式开启所需的签名要求，不能依赖默认值。

### 3. XML 规范化、注释与解析差异

XMLDSig 对 `SignedInfo` 与被签名元素做规范化（c14n / exclusive c14n），注释是否参与取决于算法（with/without comments）。评估点：

- 验证器把原始字节做规范化验签，而业务层用另一套 XML 解析器/顺序读取节点时，注释、属性顺序、命名空间声明、重复 ID、CDATA/实体编码等差异可能导致“验证的内容”与“读取的内容”不同（经典评论注入/XML 解析差异类问题）。
- 防御检查点：限制 c14n 与 transform 白名单（见 pysaml2 第 1437、1446 行）、校验 `Reference URI` 精确指向被读取元素的 ID、拒绝重复 ID 与额外包装节点、验证后再从未被改写的已验节点读取属性；对多断言响应要明确每个断言各自验签与合并规则。
- SimpleSAMLphp 在消费侧把多个断言的属性 `array_merge`（[ServiceProvider.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Controller/ServiceProvider.php) 第 463 行），而 NameID/SessionIndex/AuthnInstant/AuthnContext 等取 `end($assertions)`（第 471 行）。若签名只覆盖部分断言，或存在未经独立校验的附加断言，合并顺序与签名覆盖边界就成为风险点；核对时要确认“每个参与合并的断言都被验证过”。

### 4. 重放、时间窗口、未请求响应与多断言

- **时钟偏斜**：SimpleSAMLphp `processAssertion` 读取 `assertion.allowed_clock_skew`，默认 180 秒，并被夹在 180–300 之间（[Message.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Message.php) 第 777–778 行）；随后调用 `validateAssertionTimingAndAudience`（第 796 行，定义于第 876 行）核对 `NotOnOrAfter`、`SessionNotOnOrAfter` 与 `Audience`（第 890–922 行）。
- **重放缓存**：SimpleSAMLphp 在 [ServiceProvider.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Controller/ServiceProvider.php) 第 435 行查 `$store->get('saml.AssertionReceived', $aID)`，命中则抛 `Received duplicate assertion.`（第 436 行）；未命中写入 `true`，有效期取断言的 `NotOnOrAfter + 60` 秒，缺失时为当前时间加 24 小时（第 440–447 行）。这说明重放防护依赖持久 store（默认 php session 时会话绑定）与断言 ID；无 `NotOnOrAfter` 时默认缓存 24 小时。
- **请求-响应绑定**：`processResponse` 对 `InResponseTo` 采用硬策略：unsolicited 响应 MUST NOT 包含 `InResponseTo`（第 684–690 行）；solicited 响应 MUST 包含且匹配期望请求 ID（第 697–704 行）；SubjectConfirmationData 内 `InResponseTo` 还须与 Response 一致（第 1029–1073 行）。`Destination` 非空时须等于当前 URL（第 633–637 行）；`expectedIssuer` 非空时严格匹配（第 655–666 行）。
- **未请求响应开关**：SimpleSAMLphp `enable_unsolicited` 默认 `true`（[ServiceProvider.php](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Controller/ServiceProvider.php) 第 357 行）；solicited 的 `loadState($stateId, 'saml:sp:sso')` 失败时会降级为 unsolicited 并记录警告（第 347 行附近），需核对部署是否接受 IdP 发起的登录。pysaml2 `loads`（[response.py](上游原文/pysaml2/src/saml2/response.py) 第 529 行）在 `allow_unsolicited` 为假且 `in_response_to` 不在 `outstanding_queries` 时抛 `UnsolicitedResponse`（第 538、545 行）；源码注释也承认“Should check that I haven't seen this before”（未内置全局重放缓存），需由应用层补齐。
- **多断言与容器校验**：pysaml2 `check_subject_confirmation_in_response_to`（第 521 行）；`authn_statement_ok`（第 555 行）要求 AuthnStatement 数量合规并检查 `session_not_on_or_after`；`condition_ok`（第 575 行）在没有 Conditions 或为空时视为有效、检查 `NotBefore`/`NotOnOrAfter` 与 Audience；[validate.py](上游原文/pysaml2/src/saml2/validate.py) 的 `validate_on_or_after`（第 94 行）与 `validate_before`（第 109 行）做时间比较。`get_subject`（第 725 行）要求 `Subject`，`verify_attesting_entity` 对不合法确认方式报 `No valid attesting address`（第 737 行），`verify_recipient` 报 `No valid recipient`（第 755 行）。`_assertion` 在无签名且要求签名时报错（第 787 行）；Advice 中嵌套断言会被合并属性（第 661–672 行附近），需与主断言分别核对。

## 检测观测与核对清单

| 观测面 | 信号/日志字段 | 误报边界 | 备注 |
| --- | --- | --- | --- |
| 验签失败 | SP 日志中 `NOTVALIDCERTSIGNATURE`、pysaml2 `SignatureError`、`VerificationError` | 证书轮换期、IdP 元数据未同步、时钟漂移会正常报错 | 聚合相同 IdP/证书指纹与来源 IP，核对元数据变更 |
| 签名策略/配置 | 是否设置 `response.require_signed`、`want_assertions_signed`、`want_assertions_or_response_signed`、`want_response_signed`；`enable_unsolicited`、`allow_unsolicited`、`redirect.validate` | 受信 IdP 发起的 IdP-initiated SSO 合法时需要允许 unsolicited | 配置审计与变更记录联动 |
| 请求绑定异常 | `InResponseTo` 缺失/不匹配、`Destination` 不匹配、`expectedIssuer` 不匹配、`UnsolicitedResponse` 异常 | 多标签页并发、负载均衡重写 URL、时钟偏斜 | 需结合 `RelayState` 与请求 ID 生命周期 |
| 重放与重复断言 | `Received duplicate assertion.`、`Duplicate assertion received.`、断言 ID 重复、缓存命中 | 用户刷新页面/重复提交、SP 会话过期后的回退 | 关联同一 Assertion ID、NameID、来源 IP 的时间序列 |
| 多断言/结构异常 | Response 含多个 Assertion、Advice 内嵌 Assertion、签名覆盖节点与读取节点不一致、`ds:Object`、重复 ID、异常 c14n/transform 算法 | 聚合型 IdP 或代理可能合法附带多条断言 | 解析器侧记录断言数量、签名覆盖目标、Reference URI |
| 时间边界 | `NotBefore`/`NotOnOrAfter`/`SessionNotOnOrAfter` 越界、偏斜超过 180–300 秒 | 时钟同步故障、夏令时或 IdP 延迟 | 记录断言时间与服务器时间差 |
| 属性异常 | 同一断言合并出现重复/冲突属性、`NameID` 来源与预期 IdP 不符、Audience 与 SP entityID 不匹配 | 属性映射配置错误、别名账户 | 以 IdP entityID + 断言 ID 为关联键 |

核对清单：

1. 在 SP 配置中强制 Response 或 Assertion 签名要求，明确二者是否至少其一；对 IdP 元数据做固定版本/指纹核对。
2. 若业务不需要 IdP-initiated SSO，关闭 `enable_unsolicited`/`allow_unsolicited`；如必须开启，则严格限制可发起 IdP 与 Audience。
3. 确认断言 ID 重放缓存具备持久/共享存储与至少覆盖 `NotOnOrAfter + skew` 的 TTL，不能只依赖单机 session。
4. 核对 XMLDSig 约束：单一 `Reference`、`URI=#ID`、白名单 transform/c14n、拒绝 `ds:Object` 与重复 ID，验证后从未被改写的节点取值。
5. 对多断言/Advice 场景确认每个断言均独立验签，合并属性不覆盖安全敏感字段，并使用确定性的断言选择策略。
6. 在 WAF/网关、SP 应用日志与 IdP 日志中建立同一断言 ID/请求 ID 的关联查询，保留验签失败与配置变更证据。

ATT&CK 参考：伪造 Web 凭据/会话可能对应 T1606（子技术如 T1606.002 与 SAML 令牌伪造相关），具体版本与条目在写正式检测卡时核对；本页不固化未核实的编号。

## 来源与许可

| 来源 | 固定版本 | 取得日期 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| simplesamlphp/simplesamlphp（[上游原文/simplesamlphp-v2.5.6/](上游原文/simplesamlphp-v2.5.6/modules/saml/src/Message.php)） | 标签 `v2.5.6`（解引用提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，2026-12-15） | 2026-12-24 | GNU LGPL-2.1 | 非 MIT，**独立归档，不并入自写 MIT 内容**；未安装 PHP/Composer、未运行模块 |
| IdentityPython/pysaml2（[上游原文/pysaml2/](上游原文/pysaml2/src/saml2/sigver.py)） | 提交 `2fb5b50ad348e31f4847252c80261b89ccd9f053`（2026-09-29） | 2026-12-24 | Apache-2.0 | 非 MIT，**独立归档，不并入自写 MIT 内容**；未运行，XMLDSig 最终由外部 `xmlsec` 完成 |

许可全文与文件范围见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本页原创文字采用 MIT。证据状态：**静态摘录**。示例中实体、ID、域名均用 `<SP_ENTITY_ID>`、`<IDP_ENTITY_ID>`、`<ASSERTION_ID>` 等占位符。
