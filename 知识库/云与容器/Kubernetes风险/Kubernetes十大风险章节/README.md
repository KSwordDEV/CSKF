# Kubernetes十大风险章节

2025 年工作负载配置、授权、策略、网络和日志章节，保留 CC-BY-SA-4.0 许可。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [2025/en/src/K01-Insecure-Workload-Configurations.md](上游原文/2025/en/src/K01-Insecure-Workload-Configurations.md) — 7,832 字节
- [2025/en/src/K02-Overly-Permissive-Authorization-Configurations.md](上游原文/2025/en/src/K02-Overly-Permissive-Authorization-Configurations.md) — 7,358 字节
- [2025/en/src/K03-Secrets-Management-Failures.md](上游原文/2025/en/src/K03-Secrets-Management-Failures.md) — 4,241 字节
- [2025/en/src/K04-Lack-Of-Cluster-Level-Policy-Enforcement.md](上游原文/2025/en/src/K04-Lack-Of-Cluster-Level-Policy-Enforcement.md) — 7,493 字节
- [2025/en/src/K05-Missing-Network-Segmentation-Controls.md](上游原文/2025/en/src/K05-Missing-Network-Segmentation-Controls.md) — 3,520 字节
- [2025/en/src/K06-Overly-Exposed-Kubernetes-Components.md](上游原文/2025/en/src/K06-Overly-Exposed-Kubernetes-Components.md) — 3,891 字节
- [2025/en/src/K07-Misconfigured-And-Vulnerable-Cluster-Components.md](上游原文/2025/en/src/K07-Misconfigured-And-Vulnerable-Cluster-Components.md) — 2,434 字节
- [2025/en/src/K10-Inadequate-Logging-And-Monitoring.md](上游原文/2025/en/src/K10-Inadequate-Logging-And-Monitoring.md) — 6,284 字节
- [LICENSE](上游原文/LICENSE) — 15,518 字节
- [README.md](上游原文/README.md) — 3,762 字节
- [assets/images/kubernetes-auth.png](上游原文/assets/images/kubernetes-auth.png) — 91,896 字节

## 出处与范围

- 发布者与仓库：[OWASP/www-project-kubernetes-top-ten](https://github.com/OWASP/www-project-kubernetes-top-ten)。
- 上游固定提交：[`0c37b0cc638ee0471481a4a736ebeb32d2640788`](https://github.com/OWASP/www-project-kubernetes-top-ten/tree/0c37b0cc638ee0471481a4a736ebeb32d2640788)。
- 原文件地址：在 `https://github.com/OWASP/www-project-kubernetes-top-ten/blob/0c37b0cc638ee0471481a4a736ebeb32d2640788/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：CC-BY-SA-4.0（库内 LICENSE 原件）；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：2025 年工作负载配置、授权、策略、网络和日志章节，保留 CC-BY-SA-4.0 许可。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
