# 上游原文归档说明（ADCS 与 PKI 攻击）

本目录保存本专题静态分析所引用的四个公开来源的真实文件副本，**仅用于离线核对与引用**。原件版权/许可归各上游；目录内未改写上游源码，中文解释均放在专题正文与 `拆解注释/`。取得日期统一为 **2026-12-20**。所有文件均小于 5 MB，未保存 `.git`、二进制构建产物、PFX/证书、日志或凭据。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 选取范围与排除 |
| --- | --- | --- | --- | --- |
| `Certipy/` | ly4k/Certipy；https://github.com/ly4k/Certipy | `3ae34426c58d266a1979ff9607514c3d7fe1aa21` | MIT（[LICENSE](Certipy/LICENSE)） | 仅选 `README.md`、`certipy/commands/find.py`、`ca.py`、`relay.py`、`certipy/lib/channel_binding.py`、`constants.py`、`req.py`。排除测试、配置样例、打包脚本、其余命令模块与全部 Python 缓存/二进制。与库内 `知识库/参考资料/引用原文/开源红队工具手册/Certipy` 同源同提交。 |
| `microsoft-windowsserverdocs/` | MicrosoftDocs / windowsserverdocs；https://github.com/MicrosoftDocs/windowsserverdocs | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | CC BY 4.0（根 [LICENSE](microsoft-windowsserverdocs/LICENSE)；文件内另注许可与归属） | 仅选 `WindowsServerDocs/identity/ad-cs/` 下 7 篇与模板、CA 权限、Web Enrollment、CEWSP、审计、健康监控直接相关的 Markdown。排除图片、其他 AD CS 页面、历史归档和构建产物。 |
| `GhostPack-Certify/` | GhostPack/Certify；https://github.com/GhostPack/Certify | `ce9a4d27d2f18d391c141ebdc8cb82fa5f6b88e3` | BSD-3-Clause（[LICENSE](GhostPack-Certify/LICENSE)） | 仅选 `README.md` 与 `Certify/Domain/{CertificateTemplate,CertificateAuthorityEnterprise,CertificateAuthority,CertificateAuthorityWebServices,EnrollmentAgentRestriction}.cs`、`Certify/Commands/{EnumTemplates,EnumCas,CertRequest}.cs`、`Certify/Lib/WebEnrollment.cs`。排除 `.csproj`、可执行/压缩包/混淆工程、其他命令、图像。 |
| `GhostPack-PSPKIAudit/` | GhostPack/PSPKIAudit；https://github.com/GhostPack/PSPKIAudit | `ab1c606daf46df2e4bf413ce55d32733ad872c66` | MS-PL（[License.md](GhostPack-PSPKIAudit/License.md)；README 标注 beta） | 仅选 `README.md`、`Code/Invoke-PKIAudit.ps1`、`Code/Get-CertRequest.ps1`。排除构建/发行文件、其他脚本与图片。 |

固定提交以本地克隆的 `git rev-parse HEAD` 核验。仓库地址仅用于出处记录，不表示本目录每次引用都会重新联网。

## 目录清单

### Certipy（8 个文件）

- `Certipy/README.md`、`Certipy/LICENSE`
- `Certipy/certipy/commands/find.py`（模板、CA、OID、Web Enrollment 与 channel binding 发现逻辑）
- `Certipy/certipy/commands/ca.py`（RRP 配置读取与 CA 相关字段；本专题只解析部分常量/方法）
- `Certipy/certipy/commands/relay.py`（HTTP/RPC 中继、模板枚举、请求与取回）
- `Certipy/certipy/lib/req.py`（RPC/DCOM/Web 请求抽象与 `Request` 类）
- `Certipy/certipy/lib/channel_binding.py`（RFC 5929 `tls-server-end-point` 绑定数据）
- `Certipy/certipy/lib/constants.py`（常量/OID 对照；正文仅引用可确认项）

### MicrosoftDocs/windowsserverdocs（8 个文件，含 LICENSE）

- `WindowsServerDocs/identity/ad-cs/active-directory-certificate-services-overview.md`
- `certificate-template-concepts.md`（模板版本、企业 CA、AD DS 发布）
- `manage-certificate-templates.md`（模板设计、主体名称/安全权限、`EDITF_ATTRIBUTESUBJECTALTNAME2`）
- `secure-delegate-audit-certification-authority.md`（角色分离、CA 审计、事件 4870–4897、WEF 与私钥保管）
- `certificate-authority-web-enrollment.md`（`/certsrv` 与 CEWSP 区分）
- `certificate-enrollment-web-service.md`（CEP 认证方式、委托、续期）
- `monitor-ad-cs-health-enterprise-pki.md`（Public Key Services 容器与健康监控）
- `LICENSE`

### GhostPack/Certify（11 个文件）

- `GhostPack-Certify/README.md`、`LICENSE`
- `Certify/Domain/CertificateTemplate.cs`（FindVulnerabilities、ESC1/2/3/4/9/13/15）
- `Certify/Domain/CertificateAuthorityEnterprise.cs`（ESC6/7/8/11/16 与注册表 Security）
- `Certify/Domain/CertificateAuthority.cs`
- `Certify/Domain/CertificateAuthorityWebServices.cs`
- `Certify/Domain/EnrollmentAgentRestriction.cs`
- `Certify/Commands/EnumTemplates.cs`、`EnumCas.cs`、`CertRequest.cs`
- `Certify/Lib/WebEnrollment.cs`（Web Enrollment 提交与取回）

### GhostPack/PSPKIAudit（4 个文件）

- `GhostPack-PSPKIAudit/README.md`、`License.md`
- `Code/Invoke-PKIAudit.ps1`（CA/模板检查主流程与辅助函数）
- `Code/Get-CertRequest.ps1`（Get-IssuedRequest 查询已签发请求并补请求人信息）

## 校验

[SHA256SUMS.txt](SHA256SUMS.txt) 对上述 31 个上游数据/许可文件记录 SHA-256（不包含本 README 与清单自身）。在仓库的 `上游原文` 目录执行：

```sh
cd '知识库/身份权限/凭据获取与身份攻击/ADCS与PKI攻击/上游原文'
sha256sum -c SHA256SUMS.txt
```

预期每行输出 `OK`；任何 `FAILED` 都应视为文件被改动或收集过程不完整。校验方式已实际执行通过（退出码 0）。

## 引用与边界

- 本归档是**静态资料**；未编译、未运行上游脚本、未向真实或仿真 CA 发出请求。
- 公开研究文章（SpecterOps *Certified Pre-Owned* 白皮书/博客、*Certificates and Pwnage and Patches*、Black Hat 2021 演讲页）许可不明，**只登记 URL，不在本目录复制正文**。登记项见专题来源说明。
- 文本中的行号均以各文件在固定提交下的原始行号为准，复制副本未加行号前缀。Markdown 文档的许可须保留上游署名/许可说明；转载或再分发请同时保留各目录 `LICENSE`/`License.md`。

<!-- kb-navigation:start -->

- [Certipy/](Certipy/README.md)
- [GhostPack-Certify/](GhostPack-Certify/README.md)
- [GhostPack-PSPKIAudit/](GhostPack-PSPKIAudit/README.md)
- [microsoft-windowsserverdocs/](microsoft-windowsserverdocs/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
