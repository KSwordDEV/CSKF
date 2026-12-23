# SAML 元数据与断言检查（R-WEB-45）

- 服务：SAML 2.0 身份提供方（IdP）元数据、SSO 跳转与断言（Assertion） ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：获取并解析元数据、读取 EntityID/NameIDFormat/SSO 地址与签名证书、解码断言并检查 Subject、有效期、受众、属性与 Signature 位置 ｜ 工具：curl、xmllint、openssl、base64、GNU date ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），libxml2 xmllint、OpenSSL 3.6.5、GNU date ｜ 前提：已获授权的测试 SP/IdP，或已合法保存的元数据与测试断言；只做读取和离线解析，不伪造断言提交到生产 SP ｜ 占位符：`<METADATA_URL>`、`<METADATA_XML>`、`<SAML_RESPONSE_B64>`、`<EXPIRED_SAML_RESPONSE_B64>` ｜ 证据状态：靶场实测

## 元数据获取与解析

`curl -sS "<METADATA_URL>" -o metadata.xml`
条件：需要从授权目标的 SAML 元数据端点获取 XML，并保存供离线解析时使用；若目标只提供本地文件，改用 `<METADATA_XML>` 路径。
作用：把响应保存为 `metadata.xml`；应检查 HTTP 状态、Content-Type 与文件开头是否为 XML，而不是只确认文件存在。
`xmllint --xpath 'string(//*[local-name()="EntityDescriptor"]/@entityID)' metadata.xml`
条件：需要读取元数据声明的 IdP EntityID，核对是否与目标身份域或配置一致时使用。
作用：输出 `EntityDescriptor` 的 `entityID`；本地靶场可读取到测试 IdP 的标识，真实目标应替换为目标实际值并检查是否存在多余路径或错误域名。
`xmllint --xpath 'string((//*[local-name()="NameIDFormat"])[1])' metadata.xml`
条件：需要确认 IdP 支持的 NameID 格式，判断是否使用邮箱、持久标识或临时标识时使用。
作用：输出首个 `NameIDFormat`，本地返回 `urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress`；存在多个格式时应继续列出全部节点。
`xmllint --xpath 'string(//*[local-name()="SingleSignOnService"]/@Location)' metadata.xml`
条件：需要读取 SSO 跳转地址，核对协议绑定与登录域名是否匹配目标时使用。
作用：输出 `SingleSignOnService` 的 `Location`；本地靶场可读取到测试 SSO 地址，真实环境应同时核对 HTTP-Redirect/HTTP-POST 绑定。
`xmllint --xpath 'string(//*[local-name()="X509Certificate"])' metadata.xml | base64 -d | openssl x509 -noout -subject -issuer -dates -fingerprint -sha256`
条件：需要从元数据提取签名证书并核对主题、颁发者、有效期和 SHA-256 指纹时使用；证书节点必须是 Base64 DER 内容。
作用：输出证书 subject、issuer、notBefore/notAfter 与 SHA-256 指纹；本地靶场证书被正确解码；应与目标约定的证书指纹或轮换清单比对，不能只看证书存在。

## 断言解码与字段核对

`base64 -d <SAML_RESPONSE_B64> | xmllint --format - > response.xml`
条件：已经取得合法测试会话返回的 Base64 SAMLResponse，需要离线展开 XML 并格式化查看时使用；不要把真实生产断言写入仓库。
作用：生成格式化后的 `response.xml`；解码或 XML 解析失败时应检查 Base64 填充、URL 编码和是否包含多次编码，不要直接判定断言无效。
`xmllint --xpath 'string(//*[local-name()="Assertion"]/@ID)' response.xml`
条件：需要读取断言 ID，用于与登录事务、重放记录或签名引用核对时使用。
作用：输出断言 ID（不透明标识）；真实环境应记录同一 ID 是否在有效期内重复出现。
`xmllint --xpath 'string(//*[local-name()="NameID"])' response.xml`
条件：需要查看断言 Subject 的 NameID，判断登录身份类型和值是否符合预期时使用。
作用：输出 NameID 文本；本地测试返回测试邮箱值。若出现多个 NameID 或 NameID 格式与元数据不一致，应继续检查 Subject 结构与 SP 接受策略。
`xmllint --xpath 'string(//*[local-name()="StatusCode"]/@Value)' response.xml`
条件：需要确认断言状态是否为成功，排除认证失败或部分成功响应时使用。
作用：成功时输出 `urn:oasis:names:tc:SAML:2.0:status:Success`；其他值应按 SAML 状态码处理，不能仅凭响应中带有 Assertion 节点就认为认证成功。
`xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotBefore)' response.xml`
条件：需要检查断言的生效时间和过期窗口时使用；与 `NotOnOrAfter` 一起判读。
作用：输出 ISO 8601 时间；本地靶场可读出 `NotBefore` 和 `NotOnOrAfter` 的有效窗口，真实值应以目标返回为准。
`xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotOnOrAfter)' response.xml`
条件：需要读取断言失效时间并和目标当前时间比较，检查过期断言是否仍被接受时使用。
作用：输出过期时间；应使用 UTC 时间比较，不能只看日期字符串或忽略时区。
`xmllint --xpath 'string(//*[local-name()="Audience"])' response.xml`
条件：需要核对断言受众是否为目标 SP，检查跨 SP 断言重放条件时使用。
作用：输出 `Audience` 值；本地靶场返回测试 SP 标识，真实环境应确认与目标 SP 的 EntityID 一致。
`xmllint --xpath 'string(//*[local-name()="AttributeValue"])' response.xml`
条件：需要查看断言属性值（如角色、用户名或组信息）时使用；有多个属性时应配合 `Attribute/@Name` 区分。
作用：本地靶场返回 `admin` 等属性值；出现角色属性时应核对 SP 是否按角色做授权，以及属性名与值是否可被客户端控制。
`xmllint --xpath 'count(//*[local-name()="Signature"])' response.xml`
条件：需要确认断言中是否存在 XML Signature 元素，排查签名缺失时使用。
作用：本地未签名测试响应返回 `0`；存在签名时返回数字 `1` 或更多，但数量本身不等于签名有效，必须继续验证签名覆盖的节点和证书。
`xmllint --xpath 'string(//*[local-name()="Signature"]/../@ID)' response.xml`
条件：需要检查 Signature 的直接父节点 ID，发现签名与断言位置是否对应（辅助判断 XML 签名包装）时使用；无 Signature 时输出空值或解析错误。
作用：本地插入测试 Signature 后返回其父 `Assertion` 的 ID；若签名父节点不是预期 Assertion 或 Assertion/ID 与签名引用不一致，应视为高风险并转交授权方验证，不应只凭此命令下漏洞结论。

## 有效期对照与时间比较

`base64 -d <EXPIRED_SAML_RESPONSE_B64> | xmllint --format - > response_expired.xml`
条件：使用已过期的合法测试响应副本，验证 SP 是否拒绝过期断言的负向测试时使用；本机测试副本与有效响应具有不同的 `NotOnOrAfter`。
作用：生成 `response_expired.xml`；真实环境应确认过期时间早于当前时间，并确保请求来自授权测试账号。
`echo "now=$(date -u +%s) not_after=$(date -u -d "$(xmllint --xpath 'string(//*[local-name()="Conditions"]/@NotOnOrAfter)' response.xml)" +%s)"`
条件：需要把断言失效时间转换为 Unix 时间戳并与当前 UTC 时间比较时使用；GNU date 与 BSD/macOS date 参数不同。
作用：本地有效响应的 `now` 小于 `not_after`；对 `response_expired.xml` 重复比较时应得到 `now` 大于 `not_after`，再结合 SP 的响应状态判断是否真正拒绝过期断言。

## 预期输出与失败分支

- 本地靶场验证了元数据 EntityID、NameIDFormat、SSO Location、证书 subject/issuer/有效期/SHA-256、Base64 断言解码，以及 Assertion ID、NameID、StatusCode、Conditions 时间、Audience、AttributeValue、Signature 计数和 Signature 父节点 ID 的读取；有效与过期响应的 `now`/`not_after` 比较符合预期。
- 常见失败包括元数据 URL 返回 302/401、XPath 命名空间写错导致空结果、证书节点包含换行导致 `base64 -d` 失败、断言为 URL 编码或双重 Base64、`NotOnOrAfter` 时区未按 UTC 处理，以及无 Signature 时父节点 XPath 报错；应逐一记录原始响应和退出码。
- XML Signature 验证、SP 对 Audience/Recipient/InResponseTo 的强制校验、断言重放窗口和签名证书轮换属于应用侧逻辑；本卡只做离线解析与字段核对，具体是否可绕过需结合授权 SP 的测试确认。
- 本机未使用在线 SAML 验证器或专门浏览器扩展；若需要验证签名和 XML 规范化，可在隔离环境使用对应工具并保留原始断言哈希。
- 相关身份侧解析卡：[SAML解析](../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/SAML解析.md)；认证流程背景可按 [OAuth与OIDC](../../OAuth与OIDC/README.md) 与 [JWT安全集成](../../JWT安全集成/README.md) 对照。

## 对应检测观测

- IdP/SP 应用日志中的 SAML 元数据下载、登录跳转、断言解码、签名校验失败、Audience/Recipient 不匹配、过期断言和 NameID 异常，应记录来源地址、请求 ID 与断言 ID。
- 反向代理与 WAF 日志中同一会话短时间重复提交 SAMLResponse、不同 SP 受众、异常 Base64 大小或异常 XML 结构，可作为重放或封装测试的观测点。
- 认证日志中角色属性异常变更、同一 NameID 多地点登录、证书指纹与配置不一致，以及 SP 审计日志中授权失败，应关联到同一断言 ID 和时间窗口。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离靶场使用 curl、xmllint、openssl、base64 和 GNU date 实测元数据解析、证书提取、断言解码、字段读取与有效期比较。
- SAML 2.0 元数据与断言元素命名、XPath 表达式和 XML Signature 语义参考 OASIS SAML 2.0 规范；工具许可按 libxml2、OpenSSL 与 GNU coreutils 各自上游许可证。卡片不包含真实证书、真实断言或生产标识。
