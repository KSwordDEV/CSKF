# ISO 20022 MX 验签配置拆解注释（R-DEEP-172）

范围：把 ISO 20022 MX 报文的 XML 签名验签拆成可核对的配置项与字段映射，供写卡与实现评审使用；本页给出自写配置模板（占位符用尖括号大写），不含真实证书、密钥、SWIFTNet 参数或可执行的第三方部署步骤。机制背景见 [报文安全.md](../报文安全.md)。

## 1. 上游样例中可核对的字段

[moov-io/iso20022 `valid_pacs_v11.xml`](../上游原文/moov-iso20022/test/testdata/valid_pacs_v11.xml)（L1–8）与 [valid_pain_v11.xml](../上游原文/moov-iso20022/test/testdata/valid_pain_v11.xml)（L1–12）的最小结构为：

```xml
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.002.001.11">
	<FIToFIPmtStsRpt>
		<GrpHdr>
			<MsgId>MsgId</MsgId>
			<CreDtTm>2014-11-12T11:45:26.371</CreDtTm>
		</GrpHdr>
	</FIToFIPmtStsRpt>
</Document>
```

逐点注释：

- `xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.002.001.11"`：命名空间绑定消息类型与版本（命名规则见 [docs/messages.md](../上游原文/moov-iso20022/docs/messages.md) L1–5）。规范化时必须保留该默认命名空间，否则 `Reference` 摘要与签名字节流不一致。
- `GrpHdr/MsgId`：业务唯一标识，应纳入已签名范围并做重放去重；样例值 `MsgId` 仅作占位示意，实际写卡用 `<MSG_ID>`。
- `GrpHdr/CreDtTm`：创建时间，应与接收时间窗一起核对，避免合法旧报文被重放；样例时间不是真实交易时间。
- `pain` 样例中的 `OrgnlGrpInfAndSts/OrgnlMsgId`、`OrgnlMsgNmId`：关联原报文标识，用于冲正/状态报告关联；若签名范围只覆盖新增字段而不覆盖原报文标识，会产生业务层篡改空间。
- 两个样例均**没有 `ds:Signature` 元素**：[moov-io/iso20022 README.md](../上游原文/moov-iso20022/README.md) L30–32 与 L58–75 说明该库处理 XML/JSON 结构读写与校验，不提供 XMLDSig 套件；因此下面验签配置为按 W3C XMLDSig 与 ISO 20022 实践自写的拆解模板，签名算法与位置须写卡时按机构现行 SWIFT 规范核对。

## 2. 验签配置模板（自写注释版）

以下 YAML 仅描述检查项与顺序，不含任何真实端点、密钥材料或证书内容；`<TRUSTED_CA_FILE>`、`<EXPECTED_SUBJECT>`、`<MSG_ID>`、`<MSG_NAMESPACE>` 均为占位符。

```yaml
# ISO 20022 MX 验签配置核对模板（自写，MIT；算法与签名位置写卡时核对）
verification_profile:
  message_namespace: "<MSG_NAMESPACE>"        # 例如 urn:iso:std:iso:20022:tech:xsd:pacs.002.001.11
  required_business_area: ["pacs", "pain", "camt"]  # 与 docs/messages.md 业务域表对齐
  # 1) 结构校验先于密码学校验：拒绝不在白名单的命名空间与未知变体。
  schema_check:
    order: 1
    enforce_root_namespace: true
    reject_unknown_elements: true
  # 2) 规范化与引用：避免序列化器重排属性、空白或前缀导致摘要失配。
  canonicalization:
    algorithm: "写卡时核对（按机构现行 XMLDSig 配置档）"
    preserve_inclusive_namespaces: true
    normalise_line_endings: true
  references:
    require_signed_document: true              # 必须覆盖业务 Document，不允许空引用

    allowed_transforms: ["enveloped-signature", "c14n"]  # 禁用任意 XSLT
  # 3) 签名与证书：只信任本地配置的 CA 与预期主体，不信任报文自带信任锚。
  signature:
    allowed_algorithms: "写卡时核对（按机构现行 SWIFT/XMLDSig 强制套件）"
    require_key_info: true
    trusted_ca_file: "<TRUSTED_CA_FILE>"
    expected_subject: "<EXPECTED_SUBJECT>"
    check_validity_period: true
    check_revocation: true
  # 4) 业务绑定与重放：有效签名仍须绑定到 MsgId、时间戳与授权关系。
  business_bindings:
    signed_fields: ["GrpHdr/MsgId", "GrpHdr/CreDtTm", "GrpHdr/OrgnlGrpInfAndSts/OrgnlMsgId"]
    replay_window: "写卡时核对（按业务 SLA 与时钟偏差）"
    dedupe_key: "<MSG_ID>"                    # 与实际发送方标识组合去重
    rma_relation_required: true                # RMA 控制项编号写卡时核对
  # 5) 失败分类：区分格式、密码学、信任链与业务授权四类失败，不回显敏感明细。
  failure_codes:
    schema_or_namespace_error: "REJECT_FORMAT"
    digest_or_signature_mismatch: "REJECT_SIGNATURE"
    certificate_untrusted_or_expired: "REJECT_CERT"
    duplicate_or_unauthorised_relation: "REJECT_BUSINESS"
```

## 3. 配置逐项拆解与核对要点

| 配置项 | 作用 | 常见错误与误报边界 |
| --- | --- | --- |
| `schema_check.order: 1` | 先按 XSD 与命名空间校验，再进入密码学流程，减少无效签名运算 | 不同 ISO 20022 版本的元素顺序差异会触发格式拒绝，属配置版本问题而非攻击 |
| `preserve_inclusive_namespaces` | 保证规范化时保留签名所在上下文的命名空间声明 | 网关重排 `xmlns` 前缀或删除未使用声明会造成摘要失配 |
| `allowed_transforms` | 限定允许的转换，避免任意 XSLT 扩大签名覆盖范围或引入处理副作用 | 过窄白名单可能拒绝合法批处理签名档，需与对端约定核对 |
| `trusted_ca_file` / `expected_subject` | 将证书链锚定到本地受信任 CA 与预期主体，防止自签名报文被接受 | 证书轮换期间新旧证书并存会短暂产生 `REJECT_CERT` |
| `check_revocation` | 校验撤销状态，配合有效期与指纹固定 | 离线隔离环境无法实时访问 CRL/OCSP 时须配置离线撤销清单与更新周期 |
| `signed_fields` / `dedupe_key` | 把业务唯一性与时间窗绑定进已签名范围，防止重放 | 合法冲正/补发可能复用 `OrgnlMsgId`，去重键应同时包含发送方与 `MsgId` |
| `rma_relation_required` | 在签名之外核对关系与报文类型权限 | 新增代理行关系未同步到验签侧会误拒合法业务 |

## 4. 检测观测与核对清单

- 日志字段建议：命名空间、消息类型（`pacs`/`pain`/`camt` 与变体版本）、`MsgId`、`CreDtTm`、规范化算法标识、`Reference` 摘要结果、`SignatureValue` 结果、证书主体/指纹/有效期、失败码、RMA 关系核对结果。
- 高价值异常组合：签名有效但 RMA 拒绝；格式合法但 `Reference` 未覆盖 `<Document>`；同一 `MsgId` 短时重复；证书主体与预期发送方不匹配；`xmlns` 与消息类型不一致。
- 误报边界：组件升级导致的序列化重排、证书轮换与批量补发是常见非攻击原因；须与变更记录核对后再升级事件级别。
- ATT&CK 映射：写卡时核对（验签配置本身不直接对应固定技术条目；涉及凭据盗用或交易篡改时按实际行为对照 ATT&CK 现行版本）。

## 5. 来源与许可

- 项目自行补写，MIT 许可；字段与命名口径静态摘录自 [上游原文/moov-iso20022/docs/messages.md](../上游原文/moov-iso20022/docs/messages.md)（commit `05aa282e`，Apache-2.0，独立归档）、[上游原文/moov-iso20022/README.md](../上游原文/moov-iso20022/README.md)、[上游原文/moov-iso20022/test/testdata/valid_pacs_v11.xml](../上游原文/moov-iso20022/test/testdata/valid_pacs_v11.xml)、[上游原文/moov-iso20022/test/testdata/valid_pain_v11.xml](../上游原文/moov-iso20022/test/testdata/valid_pain_v11.xml) 与 [上游原文/iso20022js/src/pain/001/swift-credit-payment-initiation.ts](../上游原文/iso20022js/src/pain/001/swift-credit-payment-initiation.ts)（commit `68ce4fb0`，MIT，独立归档）。
- SWIFT CSP/CSCF/RMA 官方条款：上游原文未取得（官方站点返回 403，会员/许可限制），算法套件与控制项编号写卡时核对。
- 取得时间 2026-12-24；机制见 [报文安全.md](../报文安全.md)；证据状态 `静态摘录`（未接入真实签名网关、未执行 XMLDSig 验签测试）。
