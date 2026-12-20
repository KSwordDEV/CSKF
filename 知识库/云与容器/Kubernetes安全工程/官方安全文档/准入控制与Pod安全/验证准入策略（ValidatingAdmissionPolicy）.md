# 验证准入策略（ValidatingAdmissionPolicy）

[阅读完整上游原文](上游原文/reference__access-authn-authz__validating-admission-policy.md) · [本主题导航](README.md)

正文是 Kubernetes 官方文档的中文原文，保留英文注释、Front matter、代码围栏、链接和 Hugo 指令；本页只补出处和离线阅读入口。

[版本、指令与链接阅读说明](../阅读说明.md)说明了站点变量、未展开的术语提示和完整网站构建范围。

## 本章配套原文

- 配置示例：[access/deployment-replicas-policy.yaml](../配套原文/content/zh-cn/examples/access/deployment-replicas-policy.yaml)。
- 配置示例：[access/image-matches-namespace-environment.policy.yaml](../配套原文/content/zh-cn/examples/access/image-matches-namespace-environment.policy.yaml)。
- 配置示例：[access/validating-admission-policy-audit-annotation.yaml](../配套原文/content/zh-cn/examples/access/validating-admission-policy-audit-annotation.yaml)。
- 配置示例：[access/validating-admission-policy-match-conditions.yaml](../配套原文/content/zh-cn/examples/access/validating-admission-policy-match-conditions.yaml)。
- 配置示例：[validatingadmissionpolicy/basic-example-binding.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/basic-example-binding.yaml)。
- 配置示例：[validatingadmissionpolicy/basic-example-policy.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/basic-example-policy.yaml)。
- 配置示例：[validatingadmissionpolicy/binding-with-param-prod.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/binding-with-param-prod.yaml)。
- 配置示例：[validatingadmissionpolicy/binding-with-param.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/binding-with-param.yaml)。
- 配置示例：[validatingadmissionpolicy/failure-policy-ignore.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/failure-policy-ignore.yaml)。
- 配置示例：[validatingadmissionpolicy/policy-with-param.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/policy-with-param.yaml)。
- 配置示例：[validatingadmissionpolicy/replicalimit-param-prod.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/replicalimit-param-prod.yaml)。
- 配置示例：[validatingadmissionpolicy/replicalimit-param.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/replicalimit-param.yaml)。
- 配置示例：[validatingadmissionpolicy/typechecking-multiple-match.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/typechecking-multiple-match.yaml)。
- 配置示例：[validatingadmissionpolicy/typechecking.yaml](../配套原文/content/zh-cn/examples/validatingadmissionpolicy/typechecking.yaml)。

这些文件只保存，没有执行。部分示例刻意包含被拒绝、失败或高权限配置，须结合正文的前提和清理步骤阅读。

## 出处与适用条件

- 发布者与署名：The Kubernetes Authors；Kubernetes 文档中文社区。
- 原始地址：<https://github.com/kubernetes/website/blob/1893a65ee6985d87cf7ac43ddcf58b0e52118aff/content/zh-cn/docs/reference/access-authn-authz/validating-admission-policy.md>。
- 固定提交：`1893a65ee6985d87cf7ac43ddcf58b0e52118aff`，`main` 文档快照。
- 取得时间：2026-12-20T10:40:47+00:00。
- 许可：[CC BY 4.0](../许可与来源证据/LICENSE)；[署名、许可依据与范围](../来源说明.md)。
- 修改说明：上游文件未修改；本页为本库补写的中文阅读入口。
- 原文字节数：57491；SHA-256：`d989de83f7739a5a31b9741ecca47daa467f79f685d55083c030a84c78f7387a`，亦见 [SHA256SUMS](../SHA256SUMS)。
- 适用条件：以正文的 Kubernetes 版本、特性门控、操作系统、运行时及插件要求为准。站点配置标示 `v1.38`，不据此认定该提交是稳定发布或所有特性已可用于生产。
