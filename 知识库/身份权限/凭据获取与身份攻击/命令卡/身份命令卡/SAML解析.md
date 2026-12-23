# SAML 元数据与断言解析（R-IDN-21）

- 服务：HTTP/SAML 2.0 身份提供方（IdP 元数据与 Assertion） ｜ 端口：`<PORT>` ｜ 动作：读取 IdP 元数据与签名证书，解码 SAMLResponse 并提取状态、主体、受众、属性、签名数量与时间窗 ｜ 工具：`curl`、`xmllint`、`openssl`、`base64`、`date` ｜ 适用系统与版本：curl 8.x、xmllint（libxml2）、OpenSSL 3.x、GNU date；本地靶场为自签证书与静态 SAML XML ｜ 前提：获得授权；只分析静态样本或自有测试账号的响应，不处理真实用户断言；仅做解析与时间窗判断 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<METADATA_XML>`、`<IDP_CERT_DER>`、`<ASSERTION_B64>`、`<RESPONSE_XML>` ｜ 证据状态：靶场实测

## 读取 IdP 元数据与签名证书

`curl -sS "http://<TARGET_IP>:<PORT>/metadata.xml" -o <METADATA_XML>`
条件：需要下载已授权 IdP 的 SAML 元数据以核对实体 ID、SSO 地址和签名证书时使用；实际路径以 IdP 公布为准。
作用：把元数据保存为 XML 文件；随后可用 `xmllint` 检查格式和字段，不提交含内部域名的真实元数据。
`xmllint --noout <METADATA_XML>`
条件：在继续解析前检查元数据 XML 是否格式良好时使用。
作用：无输出且退出码为 0 表示 XML 可解析；报 `parser error` 时应检查是否下载到了登录页、截断内容或压缩响应。
`xmllint --xpath 'string(//*[local-name()="EntityDescriptor"]/@entityID)' <METADATA_XML>`
条件：需要核对元数据的实体 ID 与登录流程中的 Issuer 是否一致时使用。
作用：输出 IdP 的 `entityID`；与 SP 配置或响应中的 Issuer 不一致会导致签名信任或受众校验失败。
`xmllint --xpath 'string(//*[local-name()="NameIDFormat"])' <METADATA_XML>`
条件：需要确认 IdP 支持的 NameID 格式（如 emailAddress、persistent 或 transient）时使用。
作用：输出 `urn:oasis:names:tc:SAML:1.1:nameid-format:...` 形式的格式标识；多行结果表示存在多个 NameIDFormat。
`xmllint --xpath 'string(//*[local-name()="SingleSignOnService"]/@Location)' <METADATA_XML>`
条件：需要核对 IdP 的 SSO 端点地址和绑定方式时使用。
作用：输出 SSO 登录地址；还应结合 `Binding` 属性确认使用 HTTP-Redirect 还是 HTTP-POST。
`xmllint --xpath 'string(//*[local-name()="X509Certificate"])' <METADATA_XML> | base64 -d > <IDP_CERT_DER>`
条件：需要把元数据中的签名证书取出为 DER 文件以便核对有效期和指纹时使用。
作用：提取 base64 编码的 X.509 证书并解码为 DER；空白或解码失败说明证书节点缺失、格式异常或选错了 KeyDescriptor。
`openssl x509 -inform DER -in <IDP_CERT_DER> -noout -subject -issuer -dates -fingerprint -sha256`
条件：需要核对 IdP 签名证书主体、签发者、有效起止时间和 SHA-256 指纹时使用。
作用：输出证书的 subject、issuer、notBefore/notAfter 和 SHA-256 指纹；证书已过期、主体不匹配或指纹与预期不一致时，应先排除签名信任链问题。

## 解码断言与字段核对

`base64 -d <ASSERTION_B64> > <RESPONSE_XML>`
条件：已从授权测试的 SAML 响应中取出 base64 编码的 SAMLResponse 并保存为文件时使用；也可直接从 HTTP POST 参数 `SAMLResponse` 提取。
作用：把 base64 还原为 XML；本地样本包含 SAMLResponse、Assertion、Subject、Conditions 和 AttributeStatement。
`xmllint --noout <RESPONSE_XML>`
条件：解码后先确认 XML 结构合法，避免对截断或 HTML 错误页做字段解析时使用。
作用：无输出且退出码为 0 表示格式良好；解析失败时检查 base64 是否重复编码、是否缺少 padding 或响应实际为错误页。
`xmllint --xpath 'string(//*[local-name()="Assertion"]/@ID)' <RESPONSE_XML>`
条件：需要记录断言唯一 ID，供重放检测或与 SP 日志关联时使用。
作用：输出 Assertion 的 ID 属性；同一 ID 在有效时间窗内重复出现是重放判断的关键线索。
`xmllint --xpath 'string(//*[local-name()="Subject"]//*[local-name()="NameID"])' <RESPONSE_XML>`
条件：需要提取被断言的主体标识（用户名、邮箱或持久标识）时使用。
作用：输出 NameID 文本；结合 NameIDFormat 判断是邮箱、persistent 还是 transient，避免把显示名当作用户标识。
`xmllint --xpath 'string(//*[local-name()="StatusCode"]/@Value)' <RESPONSE_XML>`
条件：需要确认响应状态是 Success 还是仅部分成功/失败时使用。
作用：输出 `urn:oasis:names:tc:SAML:2.0:status:...` 状态值；非 Success 不应继续按已认证会话处理。
`xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotBefore)' <RESPONSE_XML>`
条件：需要提取断言生效时间并检查时钟偏差时使用。
作用：输出 ISO 8601 UTC 时间（如 `YYYY-MM-DDTHH:MM:SSZ`）；缺失该属性或时间明显晚于当前时间应记录。
`xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotOnOrAfter)' <RESPONSE_XML>`
条件：需要提取断言失效时间并判断响应是否仍在有效窗口内时使用。
作用：输出 UTC 失效时间；应同时检查 SubjectConfirmationData 的 NotOnOrAfter，取更严格的时间边界。
`xmllint --xpath 'string(//*[local-name()="Audience"])' <RESPONSE_XML>`
条件：需要核对断言是否面向当前 SP（AudienceRestriction）时使用。
作用：输出 Audience 值；与当前 SP 的 entityID 不一致时，即使签名有效也不应接受该断言。
`xmllint --xpath 'string(//*[local-name()="Attribute"][@Name="role"]/*[local-name()="AttributeValue"])' <RESPONSE_XML>`
条件：需要读取角色、租户等自定义属性以核对越权或默认管理员映射时使用；属性名按实际 IdP 配置替换。
作用：输出指定属性的第一个值；本地样本为单一 role 属性，多值属性需改用多个节点或解析脚本逐个输出。
`xmllint --xpath 'count(//*[local-name()="Signature"])' <RESPONSE_XML>`
条件：需要统计响应中的 XMLDSig Signature 节点数量、确认是否存在签名以及签名层级时使用。
作用：本地无签名样本返回 `0`，带一个 Signature 的样本返回 `1`；数量只能说明节点存在，不能证明签名已验证通过。

## 时间窗与重放边界

`NOW=$(date -u +%s); NB=$(date -u -d "$(xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotBefore)' <RESPONSE_XML>)" +%s); NOA=$(date -u -d "$(xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotOnOrAfter)' <RESPONSE_XML>)" +%s); [ "$NOW" -ge "$NB" ] && [ "$NOW" -lt "$NOA" ] && echo valid || echo expired_or_not_yet`
条件：需要把 Conditions 的 NotBefore/NotOnOrAfter 与当前 UTC 时间比较、快速判断样本是否在有效窗口内时使用；GNU date 可用，BSD/macOS date 需改为 `-j -f`。
作用：本地有效样本输出 `valid`，过期样本输出 `expired_or_not_yet`；该判断仅使用 Conditions，实际 SP 还应核对 SubjectConfirmationData 的 Recipient、NotOnOrAfter 以及时钟偏差。
`xmllint --xpath 'string(//*[local-name()="SubjectConfirmationData"]/@Recipient)' <RESPONSE_XML>`
条件：需要确认 bearer 断言的接收端地址是否与当前 SP 的 ACS URL 一致时使用。
作用：输出 Recipient URL；Host、路径或协议不一致时应拒绝该断言，避免投递到其他接收端。

## 预期输出与失败分支

- 本地元数据可解析，entityID、NameIDFormat、SSO Location 和证书字段可提取；证书显示 subject/issuer、有效起止时间和 SHA-256 指纹；断言可解析出 ID、NameID、Success 状态、Conditions、Audience、role 属性以及 Signature 数量。
- 有效样本的时间窗判断为 `valid`，过期样本为 `expired_or_not_yet`；若 `xmllint` 返回空值，先检查 XML 命名空间前缀与本地名匹配、元素是否位于预期层级、base64 是否完整。
- 证书过期、主体不匹配、Audience 与当前 SP 不一致、Recipient 不匹配或时间窗失效时，应作为断言拒绝条件记录；不要以“能解析字段”代替签名信任结论。
- 本地只完成 XML 解析、证书信息读取和时间窗判断；未安装 `xmlsec1` 等 XMLDSig 验签工具，未执行签名校验、证书链吊销检查和 SP 重放缓存验证。真实响应应在 SP 侧或授权测试环境用 `xmlsec1`、SAML 库完成签名校验，并确认同一 Assertion ID 在有效期内只能使用一次；相关 SP 响应检查见 [SAML检查](../../../../Web安全/操作命令卡/Web命令卡/SAML检查.md)，机制说明见 [SAML集成](../../../../Web安全/SAML集成/README.md)。

## 对应检测观测

- IdP/SP 与反向代理日志出现 `/metadata`、`/sso`、`/acs` 等 SAML 端点请求，以及格式错误、签名验证失败、Audience/Recipient 不匹配和过期的断言错误。
- 相同 Assertion ID、SessionIndex 或 NameID 在短时间重复提交，或同一来源连续尝试不同 Conditions/Recipient 的断言，应结合 SP 的重放缓存日志观察。
- X.509 证书指纹、subject 或有效期异常，元数据被频繁重新下载或证书轮换未同步，可作为配置漂移线索；保留原始 XML 与验签日志用于复核。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl、xmllint、OpenSSL 与 GNU date，对自签证书、IdP 元数据、静态 SAMLResponse 和过期样本进行解析与时间窗判断。
- 工具来源与许可：curl、libxml2/xmllint、OpenSSL 按各自上游许可证；SAML 2.0 结构与 XMLDSig 验签边界按 OASIS 文档核对。卡片不保存真实断言、用户名、证书私钥或测试输出记录。
