# 使用 seccomp 限制容器的系统调用

[阅读完整上游原文](上游原文/tutorials__security__seccomp.md) · [本主题导航](README.md)

正文是 Kubernetes 官方文档的中文原文，保留英文注释、Front matter、代码围栏、链接和 Hugo 指令；本页只补出处和离线阅读入口。

[版本、指令与链接阅读说明](../阅读说明.md)说明了站点变量、未展开的术语提示和完整网站构建范围。

## 本章配套原文

- 配置示例：[pods/security/seccomp/ga/audit-pod.yaml](../配套原文/content/zh-cn/examples/pods/security/seccomp/ga/audit-pod.yaml)。
- 配置示例：[pods/security/seccomp/ga/default-pod.yaml](../配套原文/content/zh-cn/examples/pods/security/seccomp/ga/default-pod.yaml)。
- 配置示例：[pods/security/seccomp/ga/fine-pod.yaml](../配套原文/content/zh-cn/examples/pods/security/seccomp/ga/fine-pod.yaml)。
- 配置示例：[pods/security/seccomp/ga/violation-pod.yaml](../配套原文/content/zh-cn/examples/pods/security/seccomp/ga/violation-pod.yaml)。
- 配置示例：[pods/security/seccomp/kind.yaml](../配套原文/content/zh-cn/examples/pods/security/seccomp/kind.yaml)。
- 配置示例：[pods/security/seccomp/profiles/audit.json](../配套原文/content/zh-cn/examples/pods/security/seccomp/profiles/audit.json)。
- 配置示例：[pods/security/seccomp/profiles/fine-grained.json](../配套原文/content/zh-cn/examples/pods/security/seccomp/profiles/fine-grained.json)。
- 配置示例：[pods/security/seccomp/profiles/violation.json](../配套原文/content/zh-cn/examples/pods/security/seccomp/profiles/violation.json)。

这些文件只保存，没有执行。部分示例刻意包含被拒绝、失败或高权限配置，须结合正文的前提和清理步骤阅读。

## 出处与适用条件

- 发布者与署名：The Kubernetes Authors；Kubernetes 文档中文社区。
- 原始地址：<https://github.com/kubernetes/website/blob/1893a65ee6985d87cf7ac43ddcf58b0e52118aff/content/zh-cn/docs/tutorials/security/seccomp.md>。
- 固定提交：`1893a65ee6985d87cf7ac43ddcf58b0e52118aff`，`main` 文档快照。
- 取得时间：2026-12-20T10:40:48+00:00。
- 许可：[CC BY 4.0](../许可与来源证据/LICENSE)；[署名、许可依据与范围](../来源说明.md)。
- 修改说明：上游文件未修改；本页为本库补写的中文阅读入口。
- 原文字节数：34328；SHA-256：`e38a3a59902e3d0e4f69d3b7bdbd8a5501d8eaea6ee5fb86e78313c41c93ef62`，亦见 [SHA256SUMS](../SHA256SUMS)。
- 适用条件：以正文的 Kubernetes 版本、特性门控、操作系统、运行时及插件要求为准。站点配置标示 `v1.38`，不据此认定该提交是稳定发布或所有特性已可用于生产。
