# 来源说明：云身份与 OAuth 滥用

## 基本信息

- **slug**：云身份与OAuth滥用（专题目录、来源说明与交接目录同名）。
- **专题范围**：D7 云身份与 OAuth 滥用——Entra ID 委派/应用权限、同意与同意钓鱼、OAuth 2.0 设备授权流程（RFC 8628）、OAuth 安全最佳实践（RFC 9700）、MSAL Python 与 ROADtools 的设备码实现、AWS IAM 角色信任、`iam:PassRole` 与 CloudTrail 记录边界、AWS/Azure 实例元数据与托管标识凭据链。只做机理与防御分析。
- **归档目录**：[知识库/红队与对抗/容器与云原生/云身份与OAuth滥用](../../../红队与对抗/容器与云原生/云身份与OAuth滥用/README.md)。
- **取得日期**：全部归档上游文件与 RFC 文本统一为 **2026-12-20**；本说明编写与校验日期为 **2026-12-21**。
- **证据状态**：仅静态阅读与源码分析；未登录 Microsoft Entra/AWS 控制台，未调用 Graph、STS、IMDS、Entra token 端点，未发起设备码流程、同意授权、令牌交换或 AssumeRole，未安装、导入或运行 MSAL Python/ROADtools/botocore，未执行检测规则或任何攻击/测试命令。本机实测为空。
- **归档方式**：公开 GitHub 仓库浅克隆到临时目录，以 `git rev-parse HEAD` 记录提交，再用 `git show <commit>:<path>` 导出选定文件并保留仓库内相对路径与许可文件；RFC 从 RFC Editor 下载纯文本。AWS IAM 文档内容提交与取得时 HEAD 不同，取法见下。临时克隆在交付前删除；不含 `.git`、二进制、图片、构建产物。原文与补写内容分开，补写部分按项目 MIT 许可发布。

## 已归档来源与许可

| 来源 | 发布者 | 仓库/URL | 固定提交或版本 | 取得日期 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- | --- | --- |
| RFC 8628 | RFC Editor / IETF | <https://www.rfc-editor.org/rfc/rfc8628.txt> | RFC 8628，2019-08，Standards Track | 2026-12-20 | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License，见 RFC 末尾声明 | 1 |
| RFC 9700 | RFC Editor / IETF | <https://www.rfc-editor.org/rfc/rfc9700.txt> | RFC 9700，2025-01，BCP 240，Updates 6749/6750/6819 | 2026-12-20 | IETF Trust 文档条款（BCP 78）；代码组件 Revised BSD License，见 RFC 末尾声明 | 1 |
| ROADtools | Dirk-jan Mollema（dirkjanm） | <https://github.com/dirkjanm/ROADtools> | `4932c3fa3e52a15f8c81d7dfeef9e04b6690452c` | 2026-12-20 | MIT，归档 `LICENSE` | 3 |
| MITRE ATT&CK STIX 数据 | The MITRE Corporation | <https://github.com/mitre-attack/attack-stix-data> | `a8db2f52eb933c9c99060c123e088b3326d3a607` | 2026-12-20 | MITRE ATT&CK Terms of Use，归档 `LICENSE.txt`（© 2026 MITRE） | 3 |
| AWS IAM 用户指南快照 | Amazon Web Services（awsdocs） | <https://github.com/awsdocs/iam-user-guide> | 内容提交 `e2b8637a825b9f292bb04af61277d067dfcc5676`；取得时 HEAD 为 `f63d5a275d29d74f56086c09cccf7e02ed285652` | 2026-12-20 | 修改版 MIT，归档 `LICENSE` | 12 |
| botocore | boto/botocore 项目（Amazon Web Services SDK for Python） | <https://github.com/boto/botocore> | `083330a70cf05d08b37c62fa960572d569c72787`（包版本 1.45.5） | 2026-12-20 | Apache-2.0，归档 `LICENSE.txt` | 4 |
| Microsoft Entra 文档 | MicrosoftDocs | <https://github.com/MicrosoftDocs/entra-docs> | `b38714994adddaa78114e6550c2adaa5c6c340df` | 2026-12-20 | `LICENSE` 与 `LICENSE-CODE` 正文均为 MIT；HEAD 的 `README.md` 法律声明称文档 CC BY 4.0、代码 MIT（差异保留） | 14 |
| MSAL Python | Microsoft（AzureAD） | <https://github.com/AzureAD/microsoft-authentication-library-for-python> | `58efb896bd5d332d0afc5c74230a1682187a4087`（含 1.40.0 发布改动） | 2026-12-20 | MIT，归档 `LICENSE` | 5 |

合计 43 个内容文件。数量只计原文、源码、许可与上游 README，不计专题目录下的说明与校验清单。

### 许可与署名要点

- **RFC 8628 / RFC 9700**：归档为 RFC Editor 发布的纯文本全文，未裁剪、未改写。RFC 8628（2019-08）与 RFC 9700（2025-01）的正文版权与代码组件许可分别按各自文末 Intellectual Property、Copyright Notice 等声明保留；RFC 9700 为 BCP 240 并更新 6749/6750/6819。
- **ROADtools**：`LICENSE` 为 MIT（Copyright (c) 2023 Dirk-jan Mollema）；归档的 `auth.py` 未修改；中文拆解注释为独立文件。
- **MSAL Python**：`LICENSE` 为 MIT（Microsoft）；归档 `application.py`、`oauth2cli/oauth2.py` 与 `sample/device_flow_sample.py` 未修改；注释另存。
- **botocore**：`LICENSE.txt` 为 Apache-2.0；归档 `LICENSE.txt`、`README.rst`、`botocore/` 两个源码文件，未修改源文件。
- **Entra docs**：`LICENSE` 与 `LICENSE-CODE` 正文均是 MIT；但 `README.md` 的 Legal Notices 写文档采用 CC BY 4.0、代码采用 MIT。两种声明不一致，来源说明、上游 README 与主文均照实记录，不擅自合并或改写；归档原文保留原样。文档仓库快照中的预览/版本声明只代表该提交时点。
- **AWS IAM 文档**：`LICENSE` 为修改版 MIT；仓库 `README.md` 标注内容已归档、可能过时（最后内容提交 2023-06-15）。仅作机理与术语快照，不当作当前 AWS 官方文档的等价物。
- **MITRE ATT&CK STIX 数据**：`LICENSE.txt` 为 MITRE ATT&CK Terms of Use（© 2026 MITRE）。完整企业库因超过单文件 5 MB 上限未保存；派生抽取件仅包含 6 个原对象且逐字段相等，附 `note`/`selection` 标记来源与选取条件，不是 MITRE 原始发布文件；`LICENSE.txt` 与 `README.md` 同时保留。

### 选定文件

- **RFC 8628（1）**：`RFC8628/rfc8628.txt`。
- **RFC 9700（1）**：`RFC9700/rfc9700.txt`。
- **ROADtools（3）**：`LICENSE`、`README.md`、`roadlib/roadtools/roadlib/auth.py`。
- **MITRE ATT&CK STIX（3）**：`LICENSE.txt`、`README.md`、`enterprise-techniques-subset.json`（派生抽取件，含 T1078.004、T1098.001、T1528、T1539、T1550.001、T1552.005）。
- **aws-iam-docs（12）**：`LICENSE`、`README.md`、`doc_source/id_roles.md`、`id_roles_common-scenarios_aws-accounts.md`、`id_roles_create_for-idp_oidc.md`、`id_roles_use_passrole.md`、`id_roles_use_switch-role-ec2.md`、`id_roles_use_switch-role-ec2_instance-profiles.md`、`id_root-user.md`、`logging-using-cloudtrail.md`、`reference_policies_elements_principal.md`、`reference_policies_evaluation-logic.md`（均在 `doc_source/` 下，另两份为根文件）。
- **botocore（4）**：`LICENSE.txt`、`README.rst`、`botocore/credentials.py`、`botocore/utils.py`。
- **entra-docs（14）**：`LICENSE`、`LICENSE-CODE`、`README.md`，以及 `docs/identity-platform/` 下的 `permissions-consent-overview.md`、`scenario-desktop-acquire-token-device-code-flow.md`、`v2-oauth2-device-code.md`；`docs/identity/conditional-access/` 下的 `concept-authentication-flows.md`、`policy-block-authentication-flows.md`、`policy-teams-devices-device-code-flow.md`；`docs/identity/enterprise-apps/` 下的 `configure-user-consent.md`、`protect-against-consent-phishing.md`、`user-admin-consent-overview.md`；`docs/identity/managed-identities-azure-resources/` 下的 `how-managed-identities-work-vm.md`、`how-to-use-vm-token.md`。
- **msal-python（5）**：`LICENSE`、`README.md`、`msal/application.py`、`msal/oauth2cli/oauth2.py`、`sample/device_flow_sample.py`。

## 选取与排除范围

- **选取原则**：优先选择带明确许可的一手标准、官方文档仓库与实现源码，按互补关系选：协议规范（RFC）、身份提供方文档（Entra）、客户端实现（MSAL、ROADtools）、云角色与凭据实现（IAM 文档、botocore）、攻击技术分类（ATT&CK 6 个技术对象的派生片段）。
- **排除内容**：未整仓复制任何来源；排除 `.git`、测试、打包配置、生成代码、依赖、图片、二进制、构建产物、缓存及选定范围外的文档与源码。单文件均小于 5 MB。
- **AWS IAM 内容提交**：取得时仓库 HEAD `f63d5a2...` 已删除 `doc_source/`；选取的 12 个文件从其父提交 `e2b8637...` 导出，并逐个与 `e2b8637...:path` 的 Git 对象字节比较一致。内容提交日期较早（README 标注最后内容提交 2023-06-15），不反映此后的 AWS IAM 功能或控制台变化。
- **ATT&CK 超限处理**：`enterprise-attack/enterprise-attack.json` 在固定提交为 55,277,605 字节，超过 5 MB 上限，未保存。派生抽取件从该文件按 `external_id` 选取 6 个对象，对象本身不改字段；已用脚本逐对象与固定提交原库比较，6/6 完全相等，且每个技术仅出现一次。
- **未复制来源**：本次未发现许可不明的来源需要仅登记 URL 保存正文；所有选中来源都有随附许可文件。`amazon-ec2-user-guide` 曾为临时探索克隆，未选入、未写入归档或引用。
- **凭据与个人数据**：未保存真实凭据、访问令牌、私钥、账号信息或个人信息；归档中的账号 ID、ARN、域名、邮箱等均为上游文档的公开示例或占位值。

### 未归档的官方入口（仅登记 URL）

以下门户页面用于后续人工核对；其站点再分发条款未逐项核实，因此未复制正文，相关机理叙述以本目录归档的 GitHub 文档快照、RFC 与源码为依据。

| 发布者 | 主题 | 公开 URL |
| --- | --- | --- |
| Microsoft Learn | Entra ID 平台设备代码流（v2） | <https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code> |
| Microsoft Learn | 桌面/设备应用获取令牌的设备码流程 | <https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-acquire-token-device-code-flow> |
| Microsoft Learn | 权限与同意概述 | <https://learn.microsoft.com/en-us/entra/identity-platform/permissions-consent-overview> |
| Microsoft Learn | 防范同意钓鱼 | <https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/protect-against-consent-phishing> |
| Microsoft Learn | 条件访问认证流与设备码跟踪 | <https://learn.microsoft.com/en-us/entra/identity/conditional-access/concept-authentication-flows> |
| Microsoft Learn | VM 托管标识工作方式 | <https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/how-managed-identities-work-vm> |
| AWS | EC2 实例元数据服务（IMDS）配置 | <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html> |
| AWS | 实例元数据与用户数据 | <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-metadata.html> |
| AWS | IAM 角色 PassRole 权限 | <https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html> |
| AWS | 为身份提供方创建角色（含 OIDC 信任） | <https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html> |
| AWS | 用 CloudTrail 记录 IAM 活动 | <https://docs.aws.amazon.com/IAM/latest/UserGuide/logging-using-cloudtrail.html> |
| MITRE ATT&CK | Steal Application Access Token（T1528） | <https://attack.mitre.org/techniques/T1528/> |
| MITRE ATT&CK | Application Access Token（T1550.001） | <https://attack.mitre.org/techniques/T1550/001/> |
| MITRE ATT&CK | Cloud Instance Metadata API（T1552.005） | <https://attack.mitre.org/techniques/T1552/005/> |
| MITRE ATT&CK | Additional Cloud Credentials（T1098.001） | <https://attack.mitre.org/techniques/T1098/001/> |
| MITRE ATT&CK | Steal Web Session Cookie（T1539） | <https://attack.mitre.org/techniques/T1539/> |
| MITRE ATT&CK | Cloud Accounts（T1078.004） | <https://attack.mitre.org/techniques/T1078/004/> |

## 校验清单

- **总计**：43 个上游文件，1,085,952 字节；最大单文件 160,177 字节（`msal-python/msal/application.py`），全部小于 5 MB。
- **上游说明与清单**：[上游原文/README.md](../../../红队与对抗/容器与云原生/云身份与OAuth滥用/上游原文/README.md)、[上游原文/SHA256SUMS.txt](../../../红队与对抗/容器与云原生/云身份与OAuth滥用/上游原文/SHA256SUMS.txt)。
- **校验命令**（在上游原文目录执行）：`sha256sum -c SHA256SUMS.txt`。
- **校验结果**：2026-12-21 执行完成，43 条全部返回 `OK`，退出码 0。SHA 清单覆盖除 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身以外的全部上游内容文件（含各来源 README 与许可）。
- **固定提交比对**：entra-docs 14 个、botocore 4 个、msal-python 5 个、ROADtools 3 个、aws-iam-docs 12 个均与对应固定提交的 Git 对象字节一致；ATT&CK 仓库的 `LICENSE.txt`、`README.md` 与固定提交字节一致；派生 STIX 子集的 6 个对象与固定提交完整 bundle 中同 ID 对象完全相等。
- **RFC 文本**：无上游 Git 提交可固定，直接从 RFC Editor 对应编号文件取得，以本目录 SHA-256 标识保存版本；RFC 8628 全文 1 份、RFC 9700 全文 1 份。
- **未执行项**：未编译、未导入、未运行任何归档代码或 RFC 示例，未执行任何云操作、检测规则或攻击脚本；校验仅为文件完整性与固定提交一致性。
