# 上游原文归档说明

取得日期：2026-12-20。本目录保存 D7「云身份与 OAuth 滥用」专题选定的公开标准、官方文档与仓库源码片段，供离线核对。仅复制与专题直接相关的文本文件；所有固定提交均可从下面的 GitHub 仓库地址取回。原文版权归各发布者，许可文件随各来源目录保存。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `RFC8628/` | [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628.txt)，2019-08，Standards Track | IETF Trust 文档条款（BCP 78）；代码组件 Simplified BSD License | 1 |
| `RFC9700/` | [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.txt)，2025-01，BCP 240，Updates 6749/6750/6819 | IETF Trust 文档条款（BCP 78）；代码组件 Revised BSD License | 1 |
| `ROADtools/` | [dirkjanm/ROADtools](https://github.com/dirkjanm/ROADtools)，提交 `4932c3fa3e52a15f8c81d7dfeef9e04b6690452c` | MIT（`LICENSE`） | 3 |
| `attack-stix-data/` | [mitre-attack/attack-stix-data](https://github.com/mitre-attack/attack-stix-data)，提交 `a8db2f52eb933c9c99060c123e088b3326d3a607` | MITRE ATT&CK Terms of Use（`LICENSE.txt`，© 2026 MITRE） | 3 |
| `aws-iam-docs/` | [awsdocs/iam-user-guide](https://github.com/awsdocs/iam-user-guide)，内容提交 `e2b8637a825b9f292bb04af61277d067dfcc5676` | 修改版 MIT（`LICENSE`） | 12 |
| `botocore/` | [boto/botocore](https://github.com/boto/botocore)，提交 `083330a70cf05d08b37c62fa960572d569c72787`（包版本 1.45.5） | Apache-2.0（`LICENSE.txt`） | 4 |
| `entra-docs/` | [MicrosoftDocs/entra-docs](https://github.com/MicrosoftDocs/entra-docs)，提交 `b38714994adddaa78114e6550c2adaa5c6c340df` | `LICENSE` 与 `LICENSE-CODE` 正文均为 MIT；仓库 README 法律声明另写文档 CC BY 4.0、代码 MIT（差异见文末） | 14 |
| `msal-python/` | [AzureAD/microsoft-authentication-library-for-python](https://github.com/AzureAD/microsoft-authentication-library-for-python)，提交 `58efb896bd5d332d0afc5c74230a1682187a4087`（含 1.40.0 发布改动） | MIT（`LICENSE`） | 5 |

合计 43 个内容文件、1,085,952 字节，最大单文件 160,177 字节（`msal-python/msal/application.py`）。上表数量只计原文、代码、配置、许可与 README，不计本说明和 `SHA256SUMS.txt`。

## 选取范围

### RFC 8628 与 RFC 9700

- `RFC8628/rfc8628.txt`：从 RFC Editor 获取的全文纯文本，含设备授权请求/响应、终端用户验证、令牌轮询、错误码与安全考虑。
- `RFC9700/rfc9700.txt`：从 RFC Editor 获取的全文纯文本，含 OAuth 2.0 当前安全最佳实践、设备授权与同意/令牌相关建议、RFC 6749/6750/6819 的更新。

### ROADtools（3 个文件）

```text
ROADtools/LICENSE
ROADtools/README.md
ROADtools/roadlib/roadtools/roadlib/auth.py
```

`auth.py` 包含 Entra 交互式与设备码认证实现（`get_authentication`、`get_authentication_v2` 等）；其余仓库、命令行入口和测试未复制。

### MITRE ATT&CK STIX 派生片段（3 个文件）

```text
attack-stix-data/LICENSE.txt
attack-stix-data/README.md
attack-stix-data/enterprise-techniques-subset.json
```

上游完整企业库 `enterprise-attack/enterprise-attack.json` 为 55,277,605 字节，超过本项目单文件 5 MB 上限，未保存。`enterprise-techniques-subset.json` 是从该固定提交的完整 STIX bundle 派生的抽取件：保留 `external_id` 为 `T1078.004`（Valid Accounts: Cloud Accounts）、`T1098.001`（Additional Cloud Credentials）、`T1528`（Steal Application Access Token）、`T1539`（Steal Web Session Cookie）、`T1550.001`（Use Alternate Authentication Material: Application Access Token）、`T1552.005`（Unsecured Credentials: Cloud Instance Metadata API）的 6 个原对象，不修改对象字段；顶层附加 `note`、`selection`、`object_count` 与 `objects`，不是 MITRE 发布的原始 bundle。已用脚本把 6 个对象逐一与固定提交原文比较，6/6 完全相等。许可文本与仓库 README 一并保留。

### AWS IAM 用户指南快照（12 个文件）

```text
aws-iam-docs/LICENSE
aws-iam-docs/README.md
aws-iam-docs/doc_source/id_roles.md
aws-iam-docs/doc_source/id_roles_common-scenarios_aws-accounts.md
aws-iam-docs/doc_source/id_roles_create_for-idp_oidc.md
aws-iam-docs/doc_source/id_roles_use_passrole.md
aws-iam-docs/doc_source/id_roles_use_switch-role-ec2.md
aws-iam-docs/doc_source/id_roles_use_switch-role-ec2_instance-profiles.md
aws-iam-docs/doc_source/id_root-user.md
aws-iam-docs/doc_source/logging-using-cloudtrail.md
aws-iam-docs/doc_source/reference_policies_elements_principal.md
aws-iam-docs/doc_source/reference_policies_evaluation-logic.md
```

说明：取得时该仓库 HEAD 为 `f63d5a275d29d74f56086c09cccf7e02ed285652`，该提交删除了 `doc_source/`。上述 12 个文件从它的父提交 `e2b8637a825b9f292bb04af61277d067dfcc5676` 导出，并逐一与 `e2b8637...:path` 的 Git 对象字节比较一致。仓库 `README.md` 标注内容已归档、可能过时（最后内容提交 2023-06-15），因此这组文件只用作 IAM 机理与术语的固定快照，不代表当前 AWS 控制台或新文档。

### botocore（4 个文件）

```text
botocore/LICENSE.txt
botocore/README.rst
botocore/botocore/credentials.py
botocore/botocore/utils.py
```

`credentials.py` 含容器凭据、SSO、AssumeRole 提供器与常见凭据解析链，`utils.py` 含 IMDS 客户端（含 IMDSv2 token 获取与区域/凭据相关辅助）。这两个文件用于源码级对照；包的其余模块、测试与数据文件未复制，也未安装或执行。

### Microsoft Entra 文档（14 个文件）

```text
entra-docs/LICENSE
entra-docs/LICENSE-CODE
entra-docs/README.md
entra-docs/docs/identity-platform/permissions-consent-overview.md
entra-docs/docs/identity-platform/scenario-desktop-acquire-token-device-code-flow.md
entra-docs/docs/identity-platform/v2-oauth2-device-code.md
entra-docs/docs/identity/conditional-access/concept-authentication-flows.md
entra-docs/docs/identity/conditional-access/policy-block-authentication-flows.md
entra-docs/docs/identity/conditional-access/policy-teams-devices-device-code-flow.md
entra-docs/docs/identity/enterprise-apps/configure-user-consent.md
entra-docs/docs/identity/enterprise-apps/protect-against-consent-phishing.md
entra-docs/docs/identity/enterprise-apps/user-admin-consent-overview.md
entra-docs/docs/identity/managed-identities-azure-resources/how-managed-identities-work-vm.md
entra-docs/docs/identity/managed-identities-azure-resources/how-to-use-vm-token.md
```

覆盖权限与同意模型、设备授权流程与 Entra v2 设备码端点、条件访问认证流过滤与设备码策略、用户同意配置与同意钓鱼防护、托管标识在 VM 上的工作方式与 token 端点。其他身份文档、图片与站点资产未复制；文档中的版本/预览提示为快照时状态。

### MSAL Python（5 个文件）

```text
msal-python/LICENSE
msal-python/README.md
msal-python/msal/application.py
msal-python/msal/oauth2cli/oauth2.py
msal-python/sample/device_flow_sample.py
```

实际保存 `LICENSE`、`README.md`、`msal/application.py`、`msal/oauth2cli/oauth2.py`、`sample/device_flow_sample.py` 共 5 个文件；未保存测试、打包配置、缓存与构建产物。

## 排除范围

- 未复制 `.git`、测试夹具、文档图片、二进制、构建产物与缓存。
- 未整仓复制任何来源，只导出上列路径；单文件均小于 5 MB 上限。
- 许可不明来源未复制正文（本次选定来源均有明确许可文件）；临时探索但未选入的 `amazon-ec2-user-guide` 克隆不在归档中，也没有写入引用。
- 未保存真实凭据或个人数据；文档中的账号 ID、ARN、域名、邮箱均为上游公开示例/占位值。

## 校验方式与结果

在 `上游原文/` 目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

`SHA256SUMS.txt` 为除本文件与自身外的 43 个归档文件记录 SHA-256（相对路径），校验结果为 43 个 `OK`、退出码 0。Git 导出的文件（entra-docs 14、botocore 4、msal-python 5、ROADtools 3、aws-iam-docs 12、attack-stix-data 的许可与 README 2）均与固定提交的 `git show <commit>:<path>` 字节一致；STIX 抽取件按上节说明验证。RFC 文本直接来自 RFC Editor 对应编号文件，无上游 Git 提交可固定，以本目录校验和标识保存版本。

## 版本与许可差异

- Entra 仓库的 `LICENSE` 与 `LICENSE-CODE` 正文均为 MIT；但 `README.md` 的法律声明称文档采用 CC BY 4.0、代码采用 MIT。归档保留该差异，不擅自改写；使用文档正文时按更具体的 `LICENSE` 文件与 README 声明核对，相关说明同步记录在话题来源说明中。
- AWS 仓库为修改版 MIT 归档仓库，内容可能过时，不能代替当前 AWS 官方文档。
- RFC 8628 与 RFC 9700 的正文版权与代码组件许可是不同层，分别见各 RFC 末尾“Intellectual Property”“Copyright Notice”等段落；归档仅保存纯文本全文。

<!-- kb-navigation:start -->

- [RFC8628/](RFC8628/)
- [RFC9700/](RFC9700/)
- [ROADtools/](ROADtools/README.md)
- [attack-stix-data/](attack-stix-data/README.md)
- [aws-iam-docs/](aws-iam-docs/README.md)
- [botocore/](botocore/)
- [entra-docs/](entra-docs/README.md)
- [msal-python/](msal-python/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
