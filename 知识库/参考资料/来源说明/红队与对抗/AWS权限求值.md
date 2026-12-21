# AWS 权限求值：来源说明

本说明对应专题 [AWS 权限求值](../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/README.md)。归档与整理日期为 **2026-12-21**。保存内容全部为公开策略样例、开源策略分析源码、公开 CloudTrail Sigma 规则与许可证原文，以及本库补写的中文机制与注释；未保存真实 AWS 账户 ID、凭据或生产 CloudTrail 日志，未在任何 AWS 环境执行策略部署或权限探测。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- |
| AWS Samples (`data-perimeter-policy-examples`) | <https://github.com/aws-samples/data-perimeter-policy-examples> | `398e6d19f6961dc151cb90aa7f9eb0d1101377ec` | MIT-0（策略代码随附 `LICENSE-SAMPLECODE`） | 4 |
| AWS Samples (`service-control-policy-examples`) | <https://github.com/aws-samples/service-control-policy-examples> | `fa87634990e6c4f8af744e7041520a8ee582011d` | MIT-0（随附 `LICENSE`） | 3 |
| Salesforce (`cloudsplaining`) | <https://github.com/salesforce/cloudsplaining> | `2fd50970007334e86af383f645480ac1d19d3495` | BSD-3-Clause（随附 `LICENSE`） | 5 |
| Salesforce (`policy_sentry`) | <https://github.com/salesforce/policy_sentry> | `dd15615eef0aaecb3fe7c78db7b5ecb847225308` | MIT（随附 `LICENSE`） | 4 |
| SigmaHQ (`sigma`) | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（随附 `LICENSE`） | 6 |

合计 22 个文件，均经 `raw.githubusercontent.com` 按固定提交拉取并写入 [SHA256SUMS.txt](../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/SHA256SUMS.txt)，全部文件均小于 5 MB。

## 2. 仅登记、未复制的公开资料

- AWS IAM User Guide — Policy evaluation logic：<https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html> 与 Enforcement code logic：<https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic_policy-eval-denyallow.html>（`awsdocs/iam-user-guide` 仓库已于 2023-06-15 归档并移除 `doc_source/`，故仅登记在线官方文档）。
- AWS Organizations User Guide — Resource control policies (RCPs)：<https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_rcps.html>。
- AWS IAM Access Analyzer Policy Validation Reference：<https://docs.aws.amazon.com/IAM/latest/UserGuide/access-analyzer-reference-policy-checks.html>。

## 3. 未执行声明与已知缺口

- **未执行声明**：未在任何 AWS 组织或账户中创建 RCP/SCP/IAM 策略，未调用 `iam:SimulatePrincipalPolicy` 或 `sts:DecodeAuthorizationMessage` 做实测验证。
- **已知缺口**：`iann0036/iam-dataset` 全量 JSON 定义文件超过 5 MB 单文件归档上限未纳入归档；跨账户多跳链式扮演与 KMS Grant 细粒度实测日志待隔离云环境验证补齐。
