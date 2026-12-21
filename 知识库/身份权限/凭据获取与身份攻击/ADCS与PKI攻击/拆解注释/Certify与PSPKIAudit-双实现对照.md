# Certify 与 PSPKIAudit：两种 AD CS 审计实现的逐段对照

对应上游文件：[Certify 模板与 CA 类](../上游原文/GhostPack-Certify/README.md)、[PSPKIAudit 审计脚本](../上游原文/GhostPack-PSPKIAudit/README.md) 与 [证书请求枚举脚本](../上游原文/GhostPack-PSPKIAudit/Code/Get-CertRequest.ps1)。Certify 固定提交 `ce9a4d27d2f18d391c141ebdc8cb82fa5f6b88e3`（BSD-3-Clause），PSPKIAudit 固定提交 `ab1c606daf46df2e4bf413ce55d32733ad872c66`（MS-PL）。本文件只做静态逐段阅读，行号对应归档副本。

## 1. Certify：模板属性的两层判定

Certify 的 `CertificateTemplate.FindVulnerabilities()`（[CertificateTemplate.cs:164-181](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L164-L181)）先调用 `CheckVulnerableEsc4(user_sids, out has_enroll_rights)`，随后仅在 `!ManagerApproval && AuthorizedSignatures == 0 && has_enroll_rights` 时检查即时签发类问题。也就是说，**ESC4 先于注册权和审批门槛**，因为 ESC4 的错误权限本身就可用来改变模板；其余问题则要求当前身份已经能注册且不存在审批/签名数门槛。

### 1.1 ESC1 至 ESC3 的枚举细节

“认证 EKU”在 Certify 中不是 textual contains，而是 `ClientAuthentication`、`PKINITClientAuthentication`、`SmartcardLogon`、`AnyPurpose` 的并集；`AnyPurpose` 还覆盖 EKU 为空的情况。

- ESC1（[CertificateTemplate.cs:183-198](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L183-L198)）：有认证 EKU 或 EKU 为空，且 `ENROLLEE_SUPPLIES_SUBJECT`。与 Certipy 在此项上语义一致。
- ESC2（[CertificateTemplate.cs:200-209](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L200-L209)）：仅当不含 `ENROLLEE_SUPPLIES_SUBJECT` 时，才把无 EKU 或含 AnyPurpose 归入 ESC2。**这是与 Certipy 选定版本的差异**：Certipy 的 ESC2 只看 `any_purpose`，因此若同时带 `ENROLLEE_SUPPLIES_SUBJECT`，Certipy 会同时打 ESC1 和 ESC2，Certify 只打 ESC1。不是谁误报，而是分类口径不同；下游应按“该模板最终能作什么”组合解释。
- ESC3（[CertificateTemplate.cs:211-222](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L211-L222)）：检查是否含 `CertificateRequestAgent`；若 EKU 同时含 AnyPurpose，则注释要求 schema v1。这与 EKU 同时表达两种能力、CA 在不同 schema 下处理方式有关，代码里直接有注释链向 SpecterOps 的 “Certificates and Pwnage and Patches”。

### 1.2 ESC4 的 ACE 判定与 ExtendedRight

ESC4 检查分两部分（[CertificateTemplate.cs:224-264](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L224-L264)）：

1. 模板 security descriptor owner 是低权 SID，或低权 SID 的 ACE 含 `GenericAll`、`WriteOwner`、`WriteDacl`、`WriteProperty`；
2. ExtendedRight 可能指向 Enroll GUID `0e10c968-78fb-11d2-90d4-00c04f79dc55`，或全对象 GUID `00000000-0000-0000-0000-000000000000`。

其中把 Enroll ExtendedRight 也作为 `has_enroll_rights` 的来源，再由上层放行 ESC1/2/3 检查；这与 Certipy 的 `can_user_enroll_in_template()` 思路相同，但代码组织不同。审计时应把“能改模板（ESC4）”和“能注册（has_enroll_rights）”分别落成两组权限证据，否则难以区分是权限过宽直接能 enroll，还是权限过宽能改模板后自己开 enroll。

### 1.3 ESC9、ESC13 与 ESC15

- ESC9（[CertificateTemplate.cs:266-291](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L266-L291)）：`NO_SECURITY_EXTENSION` 加认证 EKU/空 EKU。若包含 `SUBJECT_ALT_REQUIRE_UPN`、`SUBJECT_ALT_REQUIRE_SPN` 或 `SUBJECT_ALT_REQUIRE_DNS`，可直接归为 ESC9；否则注释说仅在结合 ESC6 时有用。这比“只看注册模板”的审计更依赖 CA 上的 `EDITF_ATTRIBUTESUBJECTALTNAME2`。
- ESC13（[CertificateTemplate.cs:293-307](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L293-L307)）：认证 EKU（且不是 AnyPurpose）加 IssuancePolicies 中存在 GroupLink。对应 AD DS `msDS-OIDToGroupLink` 的签发策略绑定；需要查 LDAP 策略对象，不能只靠模板本身的 OID 字符串。
- ESC15（[CertificateTemplate.cs:309-313](../上游原文/GhostPack-Certify/Certify/Domain/CertificateTemplate.cs#L309-L313)）：`SchemaVersion == 1` 且 `ENROLLEE_SUPPLIES_SUBJECT`。历史 v1 模板不能设置某些 v2 请求属性，补丁前后行为随 Windows 版本变化；静态审计应标注补丁状态，而非把旧 schema 直接等价成漏洞。

## 2. Certify：CA 对象的检查没有“注册权”这一层

`CertificateAuthorityEnterprise.FindVulnerabilities()`（[CertificateAuthorityEnterprise.cs:109-116](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L109-L116)）顺序检查 ESC6、ESC7、ESC8、ESC11、ESC16。

- **ESC6**（[CertificateAuthorityEnterprise.cs:118-122](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L118-L122)）：只看 `UserSpecifiedSan == "Enabled"`，不做 `can_user_enroll_in_ca()`。它的目标是把配置危险面先报告出来；不代表任意低权用户可提交请求，使用者需再验证 CA 发布与凭据。这与 Certipy 的三条件判定不同，两者结果不一致时应回看 CA `EditFlags` 与 CA ACL。
- **ESC7**（[CertificateAuthorityEnterprise.cs:124-165](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L124-L165)）：从远程注册表 `Security` 二进制值读 CA 安全描述符，判定低权 SID/当前用户为 owner 或 ACE 含 `ManageCA`、`ManageCertificates`。工具能借注册表读取权限拿到配置；在执行/许可之外仅看代码，需注意到这条路径依赖 RPC/远程注册表，不同于 Certipy 的 RRP。
- **ESC8**（[CertificateAuthorityEnterprise.cs:167-176](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L167-L176)）：`HttpUtil.AuthWithChannelBinding(url) && AuthWithoutChannelBinding(url)` 同时成立才报“supports ... without channel binding”。它是双认证结果，不是仅查 HTTP 状态或只测无 binding；其中 `AuthWithoutChannelBinding` 在有些环境下可能先成功，若第二个调用失败则不会报，注意读取函数的具体异常处理。
- **ESC11**（[CertificateAuthorityEnterprise.cs:178-182](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L178-L182)）：`RpcRequestEncryption == "Disabled"`，只看配置。
- **ESC16**（[CertificateAuthorityEnterprise.cs:184-188](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L184-L188)）：`DisabledExtensions` 含 `CommonOids.NtdsCaSecurityExt`，检测 CA 禁用了安全扩展相关扩展。

`GetServerSecurityFromRegistry()`（[CertificateAuthorityEnterprise.cs:190-202](../上游原文/GhostPack-Certify/Certify/Domain/CertificateAuthorityEnterprise.cs#L190-L202)）打开 `SYSTEM\CurrentControlSet\Services\CertSvc\Configuration\{Name}` 名为 `Security` 的值，再把二进制安全描述符设置到 `ActiveDirectorySecurity` 对象。这里 `{Name}` 是 CA 配置名（如 `CA-SERVER-CA`），远程读取失败或权限不足会导致无法判断 ESC7，不能把失败当安全。

## 3. Certify 的 Web Enrollment 提交与结果解析

`WebEnrollment.SubmitRequest()`（[WebEnrollment.cs:21-115](../上游原文/GhostPack-Certify/Certify/Lib/WebEnrollment.cs#L21-L115)）POST `/certsrv/certfnsh.asp`，表单字段包括 `Mode=newreq`、`CertRequest`（URL 编码的 CSR）、`CertAttrib=CertificateTemplate:<name>`、`TargetStoreFlags=0`、`SaveCert=yes`、`ThumbPrint=`。随后：

- 匹配 `certnew\.cer\?ReqID=(\d+)` 认定立即签发且取到 ReqID；
- 匹配 `Your Request Id is (\d+)` 识别 Pending；
- 提取页面 Disposition/message 字段作为失败原因。

提交响应与下载分离：`DownloadCert()`（[WebEnrollment.cs:104-115](../上游原文/GhostPack-Certify/Certify/Lib/WebEnrollment.cs#L104-L115)）GET `/certsrv/certnew.cer?ReqID=N&Enc=b64`。HTTPS 下载回调接受任意证书（[WebEnrollment.cs:117-129](../上游原文/GhostPack-Certify/Certify/Lib/WebEnrollment.cs#L117-L129)），这是工具为了抓取自签/内部 CA 服务器证书而放宽验证；这对检测的意义是：不能只凭 TLS 证书错误就判断不是 AD CS 客户端。

## 4. PSPKIAudit：配置审计而非利用的检查结构

`Invoke-PKIAudit.ps1` 开头声明参数 CAComputerName、CAName、ShowAllVulnerableTemplates（[Invoke-PKIAudit.ps1:15-49](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L15-L49)）；README 标为 beta，且声明“没有发现结果不代表安全，缓解措施可能影响业务”（[PSPKIAudit README](../上游原文/GhostPack-PSPKIAudit/README.md)）。这两条是使用时必须传递的置信度边界。

### 4.1 CA 级输出

主流程对每台 CA：

- `VulnerableACL` → ESC7；
- `AllowsUserSuppliedSans` → ESC6；
- `NTLMEnrollmentEndpoints` → ESC8。

（[Invoke-PKIAudit.ps1:71-94](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L71-L94)）输出为 `Misconfigurations`。它还提示 `Protected Users` 组会令 NTLM 依赖失败（[Invoke-PKIAudit.ps1:100-102](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L100-L102)）：如果运行身份属于该组，ESC8 的实际可利用性与测试结果可能改变。与 Certipy 的 `check_channel_binding` 一样，这类结果应看“测试账户/环境”，而非当绝对配置事实。

枚举端点时，`Get-ADCSEnrollmentEndpoint`（[Invoke-PKIAudit.ps1:238-250](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L238-L250)）抓 Negotiate/NTLM 端点；`Test-URLEndpoint`（[Invoke-PKIAudit.ps1:306](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L306)）探测 URL。这两个函数比 Certipy 的 HTTP 检查覆盖更接近多端点发现，但仍是运行时探测。

### 4.2 模板级输出

`Get-AuditCertificateTemplate`（[Invoke-PKIAudit.ps1:352](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L352)）逐模板条件（[Invoke-PKIAudit.ps1:104-139](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L104-L139)）：

- ESC1：`!CAManagerApproval && IssuanceRequirements` 含 `Authorized signature count: 0`、`LowPrivCanEnroll`、`HasAuthenticationEku`、`EnrolleeSuppliesSubject` 同时成立；
- ESC2：`!CAManagerApproval`、签名数 0、低权可注册、`HasDangerousEku`；
- ESC3：上述审批/签名/注册条件加 `EnrollmentAgentTemplate`；
- ESC4：`VulnerableTemplateACL`。

注意它把“签名数 0”放进 ESC1/2/3 条件，而 Certipy 用 `authorized_signatures_required > 0` 与经理审批合并为 `requires_approval`。两者字符串解析来源不同，可能因本地化显示文本（如 “Authorized signature count: 0” 的语言）导致条件不匹配；这是审计工具在英文界面之外的已知脆弱点，不能当成结论相反就忽略。

当 CA 允许用户提供 SAN 时，脚本只列出认证模板供进一步查看（[Invoke-PKIAudit.ps1:151-157](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L151-L157)），而不是自动推断每个模板都能 ESC6。这与 Certipy 用 `user_specified_san` 直接联动 EKU 判定不同，留给审计者判断哪些模板可被该 CA 发布。

具体检测函数：`Test-IsCertificateTemplateACLVulnerable`（[Invoke-PKIAudit.ps1:504](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L504)）、`Test-IsCertificateAuthorityACLVulnerable`（[Invoke-PKIAudit.ps1:582](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L582)）、`Test-CanLowPrivEnrollInTemplate`（[Invoke-PKIAudit.ps1:620](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L620)）、`Test-UserSpecifiesSAN`（[Invoke-PKIAudit.ps1:654](../上游原文/GhostPack-PSPKIAudit/Code/Invoke-PKIAudit.ps1#L654)）。这些名字说明 PSPKIAudit 走的是 PowerShell/AD 模块对象模型，而 Certipy/Certify 走 LDAP 与协议读取；静态审计证据来源不同，适合交叉校验。

### 4.3 补请求人信息：Get-CertRequest

`Get-CertRequest.ps1` 以查询已有请求为入口（[Get-CertRequest.ps1:1](../上游原文/GhostPack-PSPKIAudit/Code/Get-CertRequest.ps1#L1)）；`Get-IssuedRequest` 过滤字段（`RequesterName`、`SubmittedWhen`、`CertificateTemplateOid`、`RequestID`、`ConfigString`、`RawRequest`）并分页（[Get-CertRequest.ps1:104](../上游原文/GhostPack-PSPKIAudit/Code/Get-CertRequest.ps1#L104)、[Get-CertRequest.ps1:146](../上游原文/GhostPack-PSPKIAudit/Code/Get-CertRequest.ps1#L146)）；`Add-CertRequestInformation` 补充请求人等信息（[Get-CertRequest.ps1:191](../上游原文/GhostPack-PSPKIAudit/Code/Get-CertRequest.ps1#L191)）。这部分不是漏洞判断，而是审计证据链：结合日志中的 Request ID 和请求者，能判断是否存在异常模板签发，而不是只看最终证书。

## 5. 对照结论

| 维度 | Certipy `find` | Certify | PSPKIAudit |
| --- | --- | --- | --- |
| 执行形态 | Python，LDAP/RPC/RRP/Web | .NET/C#，AD 对象与注册表 | PowerShell，AD 模块与端点探测 |
| ESC4 与注册门控 | 独立检查，与 enabled 解耦 | `CheckVulnerableEsc4` 先，后看 `has_enroll_rights` | 输出 `VulnerableTemplateACL` |
| ESC2 条件 | `any_purpose` | 不含 `ENROLLEE_SUPPLIES_SUBJECT` 的 AnyPurpose/空 EKU | `HasDangerousEku` |
| CA 权限 | 配置读取 | 注册表 Security 描述符 | AD 对象与 ACL 函数 |
| 结果读取失败 | 用 Unknown/None 与备注区分 | 取决于异常与控制台输出 | PowerShell 可能静默空结果，需看错误流/日志 |
| 许可 | MIT | BSD-3-Clause | MS-PL |

三者是静态判断与运行时探测的组合，不是“跑一次得到全部真相”。审计报告里应同时保存：所用工具与版本/提交、当前身份与组、CA/模板原始属性、探测 URL 设置（认证方式、是否跟随重定向）、异常与超时。

## 来源与许可

- GhostPack/Certify，BSD-3-Clause，提交 `ce9a4d27d2f18d391c141ebdc8cb82fa5f6b88e3`。
- GhostPack/PSPKIAudit，MS-PL（`License.md`），提交 `ab1c606daf46df2e4bf413ce55d32733ad872c66`。
- 取得日期 2026-12-20。原始许可与文件见 [上游原文/GhostPack-Certify](../上游原文/GhostPack-Certify/LICENSE)、[上游原文/GhostPack-PSPKIAudit](../上游原文/GhostPack-PSPKIAudit/License.md)。
