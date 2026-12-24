# AWS 权限求值：上游原文清单

本目录归档「AWS 权限求值」专题所依赖的 AWS 官方数据边界/SCP 策略样例、IAM 策略展开与风险扫描源码、CloudTrail 检测规则及全部许可证原文，所有文件均按固定 Git 提交从 `raw.githubusercontent.com` 拉取，单文件均小于 5 MB，校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 上游仓库 | 固定提交 | 许可 | 归档路径 |
| --- | --- | --- | --- |
| `aws-samples/data-perimeter-policy-examples` | `398e6d19f6961dc151cb90aa7f9eb0d1101377ec` | MIT-0（策略代码） | `data-perimeter-policy-examples/LICENSE-SAMPLECODE`、`identity_perimeter_rcp.json`、`resource_perimeter_scp.json`、`default_endpoint_policy.json` |
| `aws-samples/service-control-policy-examples` | `fa87634990e6c4f8af744e7041520a8ee582011d` | MIT-0 | `service-control-policy-examples/LICENSE`、`Deny-modifications-to-specific-IAM-roles.json`、`Deny-the-root-user-from-performing-actions-except-S3-bucketpolicy-changes.json` |
| `salesforce/cloudsplaining` | `2fd50970007334e86af383f645480ac1d19d3495` | BSD-3-Clause | `cloudsplaining/LICENSE`、`policy_document.py`、`statement_detail.py`、`assume_role_policy_document.py`、`resource_policy_document.py` |
| `salesforce/policy_sentry` | `dd15615eef0aaecb3fe7c78db7b5ecb847225308` | MIT | `policy_sentry/LICENSE`、`analyze.py`、`expand.py`、`template.py` |
| `SigmaHQ/sigma` | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1 | `sigma/LICENSE`、`aws_sts_assumerole_misuse.yml`、`aws_iam_backdoor_users_keys.yml`、`aws_passed_role_to_glue_development_endpoint.yml`、`aws_delete_identity.yml`、`aws_delete_saml_provider.yml` |

合计 22 个文件（含 5 份许可证原文），全部文件均已完成 SHA-256 校验登记。

<!-- kb-navigation:start -->

- [cloudsplaining/](cloudsplaining/)
- [data-perimeter-policy-examples/](data-perimeter-policy-examples/)
- [policy_sentry/](policy_sentry/)
- [service-control-policy-examples/](service-control-policy-examples/)
- [sigma/](sigma/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
