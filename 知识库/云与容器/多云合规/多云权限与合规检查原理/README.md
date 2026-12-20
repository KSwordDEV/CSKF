# 多云权限与合规检查原理

安全检查编写、结果解释与云 IAM、Kubernetes RBAC 的只读检查实现。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [LICENSE](上游原文/LICENSE) — 11,348 字节
- [README.md](上游原文/README.md) — 22,094 字节
- [docs/developer-guide/aws-details.mdx](上游原文/docs/developer-guide/aws-details.mdx) — 12,658 字节
- [docs/developer-guide/azure-details.mdx](上游原文/docs/developer-guide/azure-details.mdx) — 8,808 字节
- [docs/developer-guide/check-metadata-guidelines.mdx](上游原文/docs/developer-guide/check-metadata-guidelines.mdx) — 18,250 字节
- [docs/developer-guide/checks.mdx](上游原文/docs/developer-guide/checks.mdx) — 33,881 字节
- [docs/developer-guide/configurable-checks.mdx](上游原文/docs/developer-guide/configurable-checks.mdx) — 13,259 字节
- [docs/developer-guide/gcp-details.mdx](上游原文/docs/developer-guide/gcp-details.mdx) — 10,632 字节
- [docs/developer-guide/kubernetes-details.mdx](上游原文/docs/developer-guide/kubernetes-details.mdx) — 8,201 字节
- [docs/developer-guide/outputs.mdx](上游原文/docs/developer-guide/outputs.mdx) — 9,487 字节
- [docs/developer-guide/security-compliance-framework.mdx](上游原文/docs/developer-guide/security-compliance-framework.mdx) — 49,059 字节
- [docs/images/products/dashboard.png](上游原文/docs/images/products/dashboard.png) — 320,174 字节
- [docs/images/products/overview.png](上游原文/docs/images/products/overview.png) — 236,259 字节
- [docs/images/products/risk-pipeline.png](上游原文/docs/images/products/risk-pipeline.png) — 706,285 字节
- [docs/images/products/threat-map.png](上游原文/docs/images/products/threat-map.png) — 892,439 字节
- [docs/img/architecture.png](上游原文/docs/img/architecture.png) — 359,685 字节
- [docs/img/prowler-cloud.gif](上游原文/docs/img/prowler-cloud.gif) — 1,436,298 字节
- [docs/img/prowler-logo-black.png](上游原文/docs/img/prowler-logo-black.png) — 21,933 字节
- [docs/img/prowler-logo-white.png](上游原文/docs/img/prowler-logo-white.png) — 22,867 字节
- [docs/img/short-display.png](上游原文/docs/img/short-display.png) — 245,669 字节
- [prowler/providers/aws/services/iam/iam_aws_attached_policy_no_administrative_privileges/iam_aws_attached_policy_no_administrative_privileges.py](上游原文/prowler/providers/aws/services/iam/iam_aws_attached_policy_no_administrative_privileges/iam_aws_attached_policy_no_administrative_privileges.py) — 1,168 字节
- [prowler/providers/aws/services/iam/iam_inline_policy_allows_privilege_escalation/iam_inline_policy_allows_privilege_escalation.py](上游原文/prowler/providers/aws/services/iam/iam_inline_policy_allows_privilege_escalation/iam_inline_policy_allows_privilege_escalation.py) — 1,687 字节
- [prowler/providers/aws/services/iam/iam_no_custom_policy_permissive_role_assumption/iam_no_custom_policy_permissive_role_assumption.py](上游原文/prowler/providers/aws/services/iam/iam_no_custom_policy_permissive_role_assumption/iam_no_custom_policy_permissive_role_assumption.py) — 2,478 字节
- [prowler/providers/kubernetes/services/rbac/lib/role_permissions.py](上游原文/prowler/providers/kubernetes/services/rbac/lib/role_permissions.py) — 1,518 字节
- [prowler/providers/kubernetes/services/rbac/rbac_cluster_admin_usage/rbac_cluster_admin_usage.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_cluster_admin_usage/rbac_cluster_admin_usage.py) — 1,045 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_csr_approval_access/rbac_minimize_csr_approval_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_csr_approval_access/rbac_minimize_csr_approval_access.py) — 2,192 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_node_proxy_subresource_access/rbac_minimize_node_proxy_subresource_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_node_proxy_subresource_access/rbac_minimize_node_proxy_subresource_access.py) — 2,078 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_pod_creation_access/rbac_minimize_pod_creation_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_pod_creation_access/rbac_minimize_pod_creation_access.py) — 1,816 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_pv_creation_access/rbac_minimize_pv_creation_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_pv_creation_access/rbac_minimize_pv_creation_access.py) — 2,053 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_secret_access/rbac_minimize_secret_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_secret_access/rbac_minimize_secret_access.py) — 1,761 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_service_account_token_creation/rbac_minimize_service_account_token_creation.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_service_account_token_creation/rbac_minimize_service_account_token_creation.py) — 2,079 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_webhook_config_access/rbac_minimize_webhook_config_access.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_webhook_config_access/rbac_minimize_webhook_config_access.py) — 2,278 字节
- [prowler/providers/kubernetes/services/rbac/rbac_minimize_wildcard_use_roles/rbac_minimize_wildcard_use_roles.py](上游原文/prowler/providers/kubernetes/services/rbac/rbac_minimize_wildcard_use_roles/rbac_minimize_wildcard_use_roles.py) — 1,841 字节

## 出处与范围

- 发布者与仓库：[prowler-cloud/prowler](https://github.com/prowler-cloud/prowler)。
- 上游固定提交：[`ca143bbf3a6f01f0298d15d56c83663df9fee176`](https://github.com/prowler-cloud/prowler/tree/ca143bbf3a6f01f0298d15d56c83663df9fee176)。
- 原文件地址：在 `https://github.com/prowler-cloud/prowler/blob/ca143bbf3a6f01f0298d15d56c83663df9fee176/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：Apache-2.0；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：安全检查编写、结果解释与云 IAM、Kubernetes RBAC 的只读检查实现。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)

<!-- kb-navigation:end -->
