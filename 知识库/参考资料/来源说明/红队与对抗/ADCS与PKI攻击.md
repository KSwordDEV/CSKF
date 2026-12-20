# ADCS 与 PKI 攻击：来源说明

本说明对应专题 [ADCS 与 PKI 攻击](../../../红队与对抗/凭据获取与身份攻击/ADCS与PKI攻击/README.md)。记录该专题归档的来源、固定提交、取得日期、许可依据、选定/排除范围，以及只登记未复制的研究文章。取得日期统一为 **2026-12-20**。

## 一、已归档并复制选定文件的来源

| 上游 / 发布者 | 仓库 URL | 固定提交 | 许可依据 | 归档目录 | 选取与排除 |
| --- | --- | --- | --- | --- | --- |
| ly4k / Certipy（作者 ly4k） | <https://github.com/ly4k/Certipy> | `3ae34426c58d266a1979ff9607514c3d7fe1aa21` | MIT；归档 `Certipy/LICENSE` 为 MIT 全文，版权声明保留。库内 [开源红队工具手册/Certipy](../../../红队与对抗/开源红队工具手册/Certipy/README.md) 为同一来源。 | [上游原文/Certipy](../../../红队与对抗/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/Certipy/README.md) | 选 `README.md`、LICENSE、`commands/{find,ca,relay}.py`、`lib/{req,channel_binding,constants}.py`；排除测试、CI/配置、其余命令、缓存与构建产物。 |
| MicrosoftDocs / windowsserverdocs（Microsoft Learn AD CS 文档） | <https://github.com/MicrosoftDocs/windowsserverdocs> | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | 仓库根 `LICENSE` 为 Creative Commons Attribution 4.0 International（CC BY 4.0）；文档需保留署名与许可。归档 `microsoft-windowsserverdocs/LICENSE` 保留原文。 | [上游原文/microsoft-windowsserverdocs](../../../红队与对抗/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/microsoft-windowsserverdocs/LICENSE) | 仅取 `WindowsServerDocs/identity/ad-cs/` 下 7 篇直接相关 Markdown 与 LICENSE；排除图片、其他页面、历史目录、构建文件。 |
| GhostPack / Certify | <https://github.com/GhostPack/Certify> | `ce9a4d27d2f18d391c141ebdc8cb82fa5f6b88e3` | 3-clause BSD；`LICENSE` 首行为 “Certify is provided under the 3-clause BSD license below.”，归档保留版权声明与条款。 | [上游原文/GhostPack-Certify](../../../红队与对抗/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/GhostPack-Certify/README.md) | 选 `README.md`、LICENSE、模板/CA/Domain 与 Web Enrollment 相关 `.cs`；排除工程文件、构建产物、混淆/二进制发布物、其余命令和图片。 |
| GhostPack / PSPKIAudit | <https://github.com/GhostPack/PSPKIAudit> | `ab1c606daf46df2e4bf413ce55d32733ad872c66` | MS-PL（Microsoft Public License）；归档 `License.md` 保留全文。README 标明 beta，并提示未发现漏洞不保证安全、缓解不保证不中断业务。 | [上游原文/GhostPack-PSPKIAudit](../../../红队与对抗/凭据获取与身份攻击/ADCS与PKI攻击/上游原文/GhostPack-PSPKIAudit/README.md) | 选 `README.md`、`License.md`、`Code/Invoke-PKIAudit.ps1`、`Code/Get-CertRequest.ps1`；排除发行包/构建脚本/其他脚本/图片。 |

固定提交均通过本地克隆后的 `git rev-parse HEAD` 核验。正文与拆解注释中的行号对应这些提交副本。未改动上游源码或文档；补充解释、注释与检测设计写在专题目录，归档原文路径独立。

### 归档数量与体量

| 来源 | 归档文件数（含 LICENSE 与 README） | 说明 |
| --- | --- | --- |
| Certipy | 8 | `find.py` 最大（93,319 字节），`ca.py`、`relay.py`、`req.py` 等为关键读取路径 |
| microsoft-windowsserverdocs | 8（7 篇文档 + LICENSE） | 文档均为 Markdown，最大不足 18 KB |
| GhostPack-Certify | 11 | 源码与 README、LICENSE |
| GhostPack-PSPKIAudit | 4 | 脚本、README、License |
| **合计** | **31 个上游文件** | 全部小于 5 MB；不含 `.git`、二进制、凭据、日志、真实证书 |

另有本专题自行编写的 `上游原文/README.md` 与 `上游原文/SHA256SUMS.txt` 不计入上游 31 个文件。

## 二、只登记、未复制正文的来源（许可不明或未核实）

以下公开研究页面用于问题背景与术语来源；因没有可随附复制的明确许可，**只在来源说明与正文内链接登记 URL，不保存全文/PDF/图片**。正文只使用可独立核实的源码事实与公开概念，不复述文章中大段原文。

1. **Certified Pre-Owned**（SpecterOps 白皮书）：<https://specterops.io/assets/resources/Certified_Pre-Owned.pdf>。发布者 SpecterOps；许可未在页面/PDF 副本中核实。未复制 PDF 或其中的图件、攻击步骤清单。
2. **Certified Pre-Owned**（SpecterOps 博客）：<https://posts.specterops.io/certified-pre-owned-d95910965cd2>。许可不明，未复制正文。
3. **Certificates and Pwnage and Patches, Oh My!**：<https://posts.specterops.io/certificates-and-pwnage-and-patches-oh-my-8ae0f4304c1d>。Certify 源码注释引用了该文（如 `CertificateTemplate.cs:211-222` 对 ESC3 的 schema 说明）；许可未核实。
4. **Black Hat USA 2021 — Certified Pre-Owned: Abusing Active Directory Certificate Services**：<https://www.blackhat.com/us-21/briefings/schedule/#certified-pre-owned-abusing-active-directory-certificate-services-23168>。仅登记议程页，未复制演示文稿或视频。

上述四项的公开发布日期、PDF 的取得日期与最终许可状态未在本地离线副本中确认，故不写具体“取得日期”或“固定提交”。本专题所述 ESC1–ESC8 主要依据 GhostPack 工具源码、Certipy 源码及 Microsoft Learn 文档；类名/编号来自公开研究社区，但本库不依赖未归档文章的具体断言。

## 三、官方文档要点

以下要点来自归档的 Microsoft Learn 文档，作为正文与检测映射的事实来源；行号对应固定提交副本。

- **模板版本与发布**：只有企业 CA 能按模板签发；模板存 AD DS 供森林内 CA 使用（`certificate-template-concepts.md:21`）。v1 模板仅权限可改、默认安装且不能删除；v2 增加请求/签发/使用控制及自动注册；v3 增加 Suite B（同文件 `23-29`）。
- **模板安全设计**：`Subject Name: Prefer identity information from AD DS`；若允许 `Supply in request`，必须最小化可注册主体并校验身份；`Read`、`Enroll`、`Autoenroll` 按最小权限授予（`manage-certificate-templates.md:60-75`）。
- **CA 级 SAN 标志**：`EDITF_ATTRIBUTESUBJECTALTNAME2` 打开后，任何能提交请求的身份都能提供 SAN，不受模板 `Supply in request` 限制，审计/加固时应确认该标志关闭（`manage-certificate-templates.md:198-204`）。
- **Web Enrollment 与 CEWSP**：Web Enrollment 经 IIS `/certsrv` 提交 PKCS#10，页面要求 SSL/TLS；它是独立角色，不同于 Certificate Enrollment Web Service（`certificate-authority-web-enrollment.md:15-45`、`certificate-enrollment-web-service.md`）。
- **CA 角色分离**：CA 管理员、证书管理器、注册代理、审计员、备份与 KRA 等角色应分开（`secure-delegate-audit-certification-authority.md:35-59`）。
- **审计配置**：对 CA 设 `AuditFilter`（文档示例 127）并重启 `Certsvc`，同时启用 Advanced Audit Policy → Object Access → Audit Certification Services 成功/失败；修改会中断服务，全审计可能延迟重启，应安排在变更窗口（同文件 `104-121`）。事件 4870/4871/4872/4882/4885/4886/4887/4888/4890/4892/4896/4897 的语义见 `127-144`；WEF 基线含 4886–4888，WEF 不开启源端审计也不扩本地日志容量（`146`）；私钥备份与审计分权见 `165-172`。
- **健康监控**：Public Key Services 容器中的 `Enrollment Services`、`Certificate Templates`、`OID`、`NTAuthCertificates`、AIA/CDP、Certification Authorities、KRA 需要周期监控、备份恢复测试与变更控制（`monitor-ad-cs-health-enterprise-pki.md:91-137`）。

## 四、取得方式、校验清单与未执行声明

- **取得方式**：GitHub 仓库用 `git clone --depth 1` 获取临时克隆，`git rev-parse HEAD` 核验固定提交后，只复制选定文本文件；未复制 `.git`、二进制、打包产物或 >5 MB 文件。临时克隆完成后删除，位置与结果见交接文件。
- **校验清单**：`上游原文/SHA256SUMS.txt` 共 31 条（相对 `上游原文/` 路径），覆盖四组来源中的所有复制文件（LICENSE/README 一并纳入）。在 `上游原文/` 目录运行 `sha256sum -c SHA256SUMS.txt`，本次实际结果 31 项全部 `OK`、退出码 0。
- **体量与路径**：最大单文件 `Certipy/certipy/commands/find.py` 为 93,319 字节；专题与来源说明文件均小于 5 MB。路径核对以仓库根为基准。
- **未复制项**：许可不明的四篇研究页面；仓库工程/测试/发布二进制；所有图片、PPT/PDF、`.git` 历史；任何真实证书、私钥、PFX/P12、请求日志或凭据。
- **未执行声明**：本专题只做静态文件阅读、源码文本分析、行号对照与 SHA-256 校验。未编译 Certify/PSPKIAudit，未运行 Certipy、Certify、PSPKIAudit、`certutil` 或任何上游脚本，未向 CA/DC/IIS 发起请求，未运行检测规则或攻击命令。检测映射中的“来源报告 / 预期推理 / 本机实测”已分别标注，“本机实测”为无。

## 五、许可与再利用提示

- MIT、BSD-3-Clause、MS-PL 与 CC BY 4.0 文件分别按其原文条款保留版权/许可声明。转载或再分发本专题引用片段时，保留各来源 `LICENSE`/`License.md`/根 LICENSE 与归属说明。
- CC BY 4.0 文档来自 Microsoft Learn，署名 Microsoft；本库对文档的引用仅为节选与中文说明，未修改归档原文。

## 六、已知缺口

- 四篇 SpecterOps/Black Hat 材料未归档，无法在离线库内逐条核对 ESC9–ESC17 的原始命名/时间线与每个 MITRE ATT&CK 映射；相关扩展项以 Certify/Certipy 源码标签为准。
- Certipy 的 `constants.py` 中部分常量/显示映射未逐条展开；`ca.py` 的 RRP 结构只解析本专题需要的策略模块与安全字段。
- Microsoft Learn 文档没有提供当前 Windows 版本下 ETW provider GUID/事件字段的实测清单；正文将 ETW、Sysmon、Windows 审计字段标为“预期推理”，需隔离环境实测调优。
- PSPKIAudit README 为 beta；其 PowerShell 输出受执行身份、受保护组、语言/本地化和 AD 模块版本影响，本库未实测。
