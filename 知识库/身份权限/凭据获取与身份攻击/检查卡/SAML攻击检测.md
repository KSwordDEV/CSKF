# SAML 攻击检测（XSW、签名剥离、注释注入与断言重放）

适用系统与版本：SAML 2.0（IdP/SP：Shibboleth、AD FS、Entra ID、Okta、Ping Identity 等）；离线断言解析使用 Python 3.9+ 标准库（`xml.etree.ElementTree`/`xml.parsers.expat`/`base64`/`zlib`） ｜ 权限与前提：只读访问 IdP/SP 的 SAML 协议日志、导出断言副本与 SP 签名校验日志；不执行真实登录伪造、不向生产 IdP/SP 提交构造断言；验证仅在授权隔离环境用自有测试 IdP/SP 与合成断言进行 ｜ 完整命令：见下节，覆盖离线断言结构与签名/注释/时间条件检查、IdP 与 SP 日志字段提取、断言 ID 重放与异常结构统计 ｜ 预期输出或字段样例：断言 `ID`、`InResponseTo`、`Issuer`、`IssueInstant`、`Conditions/NotBefore`/`NotOnOrAfter`、`AudienceRestriction`、`SubjectConfirmationData/Recipient`、`Signature` 数量与位置、XML 注释计数；日志字段 `assertion_id`、`signature_verification`、`issuer`、`sp_entity_id`、`name_id`、`status` ｜ 失败或空结果判据：断言为 Base64+Deflate 编码或已加密（`EncryptedAssertion`）时直接文本检索无结果，需先按授权解码/解密；无签名校验日志时无法仅凭断言 XML 判定签名有效；空日志不等于无异常，需核对采集与留存 ｜ 对应事件与日志字段：IdP/SP 协议日志 `<LOG_PATH>`、Web 应用访问日志 `<APP_LOG_PATH>`；字段 `saml_assertion_id`、`in_response_to`、`issuer`、`audience`、`recipient`、`name_id`、`signature_result`、`certificate_thumbprint`、`not_before`、`not_on_or_after`、`session_index`；具体事件 ID 写卡时核对（不同 IdP 命名差异大） ｜ 来源与许可：OASIS SAML 2.0 Core 与 Bindings 规范、XML Signature（W3C）、OWASP SAML 安全与防御实践、MITRE ATT&CK T1606（Forge Web Credentials）、T1550；库内自写 MIT；取得 2026-12-24；仅用于授权离线断言与隔离验证 ｜ 证据状态：文档核对

## 适用系统与版本

- SAML 2.0 断言以 XML 表达，常见 HTTP POST Binding 下为 Base64 编码（部分场景再经 Deflate）；`EncryptedAssertion` 需 SP 私钥解密，本卡不处理私钥与解密操作。
- 观测对象：
  - XSW（XML Signature Wrapping）：通过移动/复制签名节点与断言节点改变 XML 结构，使签名校验覆盖的片段与 SP 实际读取的片段不一致；可观测信号为多 `Signature` 节点、多 `Assertion` 节点、签名引用 URI 与实际使用断言 ID 不一致、异常嵌套层级。
  - 签名剥离：删除或修改 `<ds:Signature>`，或在未强制签名的配置下提交无签名断言；可观测信号为 `signature_count=0`/`signature_result` 校验失败或跳过。
  - 注释注入：在 `NameID`、属性或签名相关文本中插入 XML 注释 `<!-- -->`，造成不同解析器对文本拼接结果不一致；可观测信号为断言 XML 中出现注释节点且位于认证/授权关键字段内。
  - 断言重放：同一 `ID` 在 `NotOnOrAfter` 内被多次使用、`InResponseTo` 与未决请求不匹配、`Recipient`/`Audience` 与 SP 实体不符、`IssueInstant` 过期或明显超前。
- 这些字段同时是 SP 强制校验项；检测卡用于核对日志是否记录并留痕，不替代签名验证实现。关联 B-AUDIT-13（Entra ID）与 B-AUDIT-15（Okta）。

## 权限与前提

- 只读读取 IdP/SP 日志与授权导出的断言副本；离线脚本使用 Python 标准库解析 XML，不解析外部实体（`ElementTree` 默认不展开外部实体），不发起网络请求。
- 解析日志前先脱敏 `NameID`、属性中的个人数据与会话标识；正式文档只保留字段名、计数与合成样例。
- 隔离验证需在自有测试 IdP/SP 与合成身份上执行，记录版本、配置、断言结构与校验结果，原始输出留 `work/`，不写入正式检查卡。
- 占位符 `<LOG_PATH>`、`<APP_LOG_PATH>`、`<SAML_ASSERTION_FILE>`、`<ENTITY_ID>`、`<ASSERTION_ID>`、`<START_TIME>`、`<END_TIME>` 按现场替换。

## 完整命令

```bash
# 1) 离线断言结构与异常节点检查（Python 标准库，只读；输入为解码后的 XML 文件）
python3 - <<'PY'
import sys, xml.etree.ElementTree as ET
from xml.parsers import expat
path = sys.argv[1]
raw = open(path, 'rb').read()
comments = []
p = expat.ParserCreate()
p.CommentHandler = lambda data: comments.append(data)
p.Parse(raw, True)  # 仅统计注释，不展开外部实体
root = ET.fromstring(raw)
NS = {'s': 'urn:oasis:names:tc:SAML:2.0:assertion', 'ds': 'http://www.w3.org/2000/09/xmldsig#'}
print('comments:', len(comments))
print('signature_count:', len(root.findall('.//ds:Signature', NS)))
print('assertion_count:', len(root.findall('.//s:Assertion', NS)))
for a in root.findall('.//s:Assertion', NS):
    cond = a.find('s:Conditions', NS)
    subj = a.find('s:Subject', NS)
    scd = subj.find('s:SubjectConfirmation/s:SubjectConfirmationData', NS) if subj is not None else None
    print('assertion_id:', a.get('ID'), 'in_response_to:', scd.get('InResponseTo') if scd is not None else '-')
    print('issue_instant:', a.get('IssueInstant'),
          'not_before:', cond.get('NotBefore') if cond is not None else '-',
          'not_on_or_after:', cond.get('NotOnOrAfter') if cond is not None else '-')
    print('recipient:', scd.get('Recipient') if scd is not None else '-',
          'audience:', [e.text for e in a.findall('.//s:Audience', NS)])
    print('name_id:', [e.text for e in a.findall('.//s:NameID', NS)])
    print('signed_info_refs:', [e.get('URI') for e in a.findall('.//ds:SignedInfo/ds:Reference', NS)])
PY
# 用法：python3 - <SAML_ASSERTION_FILE>

# 2) 日志侧：按断言 ID 统计重复出现（重放候选），并列出签名校验失败
grep -oE 'assertion_id=[A-Za-z0-9_-]+' <LOG_PATH> | sort | uniq -c | sort -rn | head -30
grep -iE 'signature.*(fail|invalid|absent)|xml.*(parse|comment)|assertion.*(replay|expired|inresponseto)' <LOG_PATH> | head -40

# 3) 日志侧：按 Issuer/SP 实体与时间聚合，建立正常基线
awk '{print $1, $2}' <APP_LOG_PATH> | sort | uniq -c | sort -rn | head -30
jq -r '[.timestamp, .issuer, .sp_entity_id, .signature_result // "-", .assertion_id // "-"] | @tsv' <LOG_PATH> 2>/dev/null | head -30
```

```powershell
# Windows 日志：按断言 ID 与签名结果筛选（只读；字段名以实际日志格式核对）
Select-String -LiteralPath '<LOG_PATH>' -Pattern 'signature_result=(FAILED|NONE)|replay|comment_injected' |
  Select-Object -First 40 | ForEach-Object { $_.Line }
```

参数就地说明：Python 片段用 `expat.ParserCreate()` 的 `CommentHandler` 统计 XML 注释（检测注释注入），用 `ElementTree` 提取 `Assertion ID`、`InResponseTo`、`Conditions`、`Recipient`、`Audience`、`NameID` 与 `ds:Reference URI`，不展开外部实体；`grep | sort | uniq -c` 统计同一断言 ID 的重放候选；`jq` 解析 JSON 行日志；PowerShell `Select-String` 过滤签名失败与重放关键字。

## 预期输出或字段样例

- 离线断言检查合成输出：

```text
comments: 2
signature_count: 2
assertion_count: 2
assertion_id: _<ASSERTION_ID> in_response_to: _<REQUEST_ID>
issue_instant: 2026-12-24T08:00:00Z not_before: 2026-12-24T07:59:00Z not_on_or_after: 2026-12-24T08:05:00Z
recipient: https://<ENTITY_ID>/saml/acs audience: ['<ENTITY_ID>']
name_id: ['<USER>']
signed_info_refs: ['#_<SIGNED_ID>']
```

判读：`assertion_count=2`、`signature_count=2` 且 `signed_info_refs` 指向的 ID 与 SP 实际消费的 `assertion_id` 不一致，属于 XSW 结构信号；`comments>0` 且注释落在 `NameID`/属性文本中属于注释注入信号；`signature_count=0` 属于签名剥离信号（须确认 SP 是否强制签名）。
- 重放候选合成输出：`   3 assertion_id=_<ASSERTION_ID>`，在 `NotOnOrAfter` 未过期的短时间内出现 3 次，需核对 SP 是否维护断言 ID 去重缓存及日志是否重复投递。
- 日志字段合成样例：

```json
{"timestamp":"2026-12-24T08:00:01Z","issuer":"<IDP_ENTITY_ID>","sp_entity_id":"<ENTITY_ID>","signature_result":"FAILED","assertion_id":"_<ASSERTION_ID>"}
```

## 失败或空结果判据

- Python 解析报错 `ParseError`/`not well-formed`：输入可能仍是 Base64 编码、Deflate 压缩或二进制；按授权先解码（Base64/Deflate），不要解析未知来源 XML 的外部实体。
- 出现 `EncryptedAssertion`：需要 SP 私钥解密才能查看断言内部字段，本卡不执行解密；改从 SP 校验日志获取结果字段。
- `signature_count=0`：可能是未签名响应或签名位于外层 `Response` 而非 `Assertion`；先核对 SAML 绑定与签名位置策略，再结合 `signature_result` 判定。
- `comments>0` 不一定恶意：部分 IdP 会在 XML 中插入格式化注释；重点看注释是否位于 `NameID`、属性或签名引用文本内部，以及 SP 解析结果是否受影响。
- 断言 ID 计数大于 1：可能由负载均衡重复投递日志或 SP 重试导致；先按精确事件类型与请求 ID 去重，再判为重放。
- 日志中无 `signature_result`/`assertion_id` 字段：IdP/SP 未记录该字段或字段名不同，写卡时核对日志模板；空结果不代表签名校验通过。

## 对应事件与日志字段

- SAML 断言 XML 字段（OASIS SAML 2.0 命名空间 `urn:oasis:names:tc:SAML:2.0:assertion` 与 `http://www.w3.org/2000/09/xmldsig#`）：`Response/Assertion` 的 `ID`、`Version`、`IssueInstant`、`Issuer`、`ds:Signature`、`ds:SignedInfo/ds:Reference/@URI`、`Subject/NameID`、`SubjectConfirmationData/@InResponseTo`、`@Recipient`、`@NotOnOrAfter`、`Conditions/@NotBefore`、`@NotOnOrAfter`、`AudienceRestriction/Audience`、`AuthnStatement/@SessionIndex`、`AttributeStatement/Attribute`。
- IdP/SP 日志 `<LOG_PATH>` 与 `<APP_LOG_PATH>`：`timestamp`、`event_type`、`issuer`、`sp_entity_id`、`assertion_id`、`in_response_to`、`name_id`、`signature_result`、`certificate_thumbprint`、`not_before`、`not_on_or_after`、`session_index`、`status`、`client_ip`、`error_reason`；具体事件 ID 与字段名随 IdP/SP 实现变化，写卡时核对。
- 关联键：`assertion_id` 与 `in_response_to` 串联 IdP 签发与 SP 消费；`session_index` 关联后续应用会话；跨源时间对齐见 [跨源对齐](../../../检测响应/检测工程与证据/字段与事件/跨源对齐.md)。

## 检测规则方向与误报对照

- 规则方向：
  - 结构异常：断言中 `Assertion`/`Signature` 数量超过基线、`ds:Reference URI` 与实际消费断言 ID 不匹配、签名位置异常或嵌套层级异常（XSW 方向）。
  - 签名校验：`signature_result` 为 `FAILED`/`NONE`/`CERT_MISMATCH`，或证书指纹不在批准清单（签名剥离/替换方向）。
  - 注释与文本差异：关键字段（`<NameID>`、角色属性、`<Issuer>`）内出现 XML 注释节点，或同一断言经不同解析器得到不同主体/角色文本（注释注入方向）。
  - 时间/重放：同一 `assertion_id` 在去重窗口内重复消费、`InResponseTo` 无对应未决请求、`Recipient`/`Audience` 与 SP 实体不符、`NotBefore`/`NotOnOrAfter` 越界或 `IssueInstant` 明显偏移（重放方向）。
  - 组合：结构异常或签名失败 + 异常主体/管理员角色属性 + 后续高权限应用访问，按 `assertion_id`、`session_index` 与时间窗串联。
- 误报来源：IdP 升级导致 XML 格式化与注释变化、多 SP 共用同一 IdP 时的合法 Audience 列表、负载均衡导致的日志重复投递、时钟偏差引起的短时 `NotBefore` 失败、测试环境未签名断言。
- 调优：先确认 SP 强制签名校验、断言 ID 去重与 `Audience`/`Recipient` 严格校验已启用；按 IdP/SP 对建立签名位置与证书指纹基线；对日志重复先按事件类型与请求 ID 去重再计重放；隔离验证用例保存断言结构差异与校验结果，原始输出留 `work/`，不写入正式卡。

## 来源与许可

- 来源：OASIS SAML 2.0 Core 与 HTTP POST Binding 规范（<https://docs.oasis-open.org/security/saml/v2.0/>）；W3C XML Signature Syntax and Processing（<https://www.w3.org/TR/xmldsig-core/>）；OWASP SAML 安全与 XML Signature Wrapping 防御资料（<https://owasp.org/>）；MITRE ATT&CK T1606、T1550（<https://attack.mitre.org/>）。
- 版本：按 2024–2026 年公开规范与实践整理；IdP/SP 日志字段名与事件 ID 因产品和版本差异较大，取得时间 2026-12-24。
- 许可：本卡为库内自写中文说明与只读解析脚本，MIT 许可；OASIS/W3C 规范与 OWASP、MITRE 材料按各自发布者许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名，未复制原文。
- 适用条件：仅用于授权离线断言副本与 IdP/SP 日志只读审计，或自有隔离 IdP/SP 验证；不提交构造断言到生产系统，不处理私钥与真实凭据，不输出真实 `NameID` 与会话标识。

## 证据状态

文档核对。命令、字段与检测方向依据 SAML 2.0 规范与公开资料整理，未在真实 IdP/SP 或靶场执行，示例输出为合成值；写自动规则前需在目标 IdP/SP 版本核对日志模板、签名策略与事件 ID。
