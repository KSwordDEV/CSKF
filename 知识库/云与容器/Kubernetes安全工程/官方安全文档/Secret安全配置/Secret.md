# Secret

[阅读完整上游原文](上游原文/concepts__configuration__secret.md) · [本主题导航](README.md)

正文是 Kubernetes 官方文档的中文原文，保留英文注释、Front matter、代码围栏、链接和 Hugo 指令；本页只补出处和离线阅读入口。

[版本、指令与链接阅读说明](../阅读说明.md)说明了站点变量、未展开的术语提示和完整网站构建范围。

## 本章配套原文

- 配置示例：[secret/basicauth-secret.yaml](../配套原文/content/zh-cn/examples/secret/basicauth-secret.yaml)。
- 配置示例：[secret/bootstrap-token-secret-base64.yaml](../配套原文/content/zh-cn/examples/secret/bootstrap-token-secret-base64.yaml)。
- 配置示例：[secret/bootstrap-token-secret-literal.yaml](../配套原文/content/zh-cn/examples/secret/bootstrap-token-secret-literal.yaml)。
- 配置示例：[secret/dockercfg-secret.yaml](../配套原文/content/zh-cn/examples/secret/dockercfg-secret.yaml)。
- 配置示例：[secret/dotfile-secret.yaml](../配套原文/content/zh-cn/examples/secret/dotfile-secret.yaml)。
- 配置示例：[secret/optional-secret.yaml](../配套原文/content/zh-cn/examples/secret/optional-secret.yaml)。
- 配置示例：[secret/serviceaccount-token-secret.yaml](../配套原文/content/zh-cn/examples/secret/serviceaccount-token-secret.yaml)。
- 配置示例：[secret/ssh-auth-secret.yaml](../配套原文/content/zh-cn/examples/secret/ssh-auth-secret.yaml)。
- 配置示例：[secret/tls-auth-secret.yaml](../配套原文/content/zh-cn/examples/secret/tls-auth-secret.yaml)。

这些文件只保存，没有执行。部分示例刻意包含被拒绝、失败或高权限配置，须结合正文的前提和清理步骤阅读。

## 出处与适用条件

- 发布者与署名：The Kubernetes Authors；Kubernetes 文档中文社区。
- 原始地址：<https://github.com/kubernetes/website/blob/1893a65ee6985d87cf7ac43ddcf58b0e52118aff/content/zh-cn/docs/concepts/configuration/secret.md>。
- 固定提交：`1893a65ee6985d87cf7ac43ddcf58b0e52118aff`，`main` 文档快照。
- 取得时间：2026-12-20T10:40:53+00:00。
- 许可：[CC BY 4.0](../许可与来源证据/LICENSE)；[署名、许可依据与范围](../来源说明.md)。
- 修改说明：上游文件未修改；本页为本库补写的中文阅读入口。
- 原文字节数：72043；SHA-256：`79e5ea057d12ef38d2ffb55d59acf8da2cdd4c3bc2f3202ef613b8185f1c5ab4`，亦见 [SHA256SUMS](../SHA256SUMS)。
- 适用条件：以正文的 Kubernetes 版本、特性门控、操作系统、运行时及插件要求为准。站点配置标示 `v1.38`，不据此认定该提交是稳定发布或所有特性已可用于生产。
