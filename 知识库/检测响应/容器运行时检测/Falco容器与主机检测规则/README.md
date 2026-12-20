# Falco容器与主机检测规则

运行时检测规则、规则成熟度与贡献规范；规则是检测条件，不是攻击实现。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [CONTRIBUTING.md](上游原文/CONTRIBUTING.md) — 12,323 字节
- [LICENSE](上游原文/LICENSE) — 11,348 字节
- [README.md](上游原文/README.md) — 14,200 字节
- [docs/images/announce.png](上游原文/docs/images/announce.png) — 19,324 字节
- [docs/images/arrow.png](上游原文/docs/images/arrow.png) — 6,108 字节
- [docs/images/cross.png](上游原文/docs/images/cross.png) — 16,830 字节
- [docs/images/insight.png](上游原文/docs/images/insight.png) — 11,281 字节
- [docs/images/setting.png](上游原文/docs/images/setting.png) — 18,856 字节
- [docs/images/start.png](上游原文/docs/images/start.png) — 15,607 字节
- [proposals/20230605-rules-adoption-management-maturity-framework.md](上游原文/proposals/20230605-rules-adoption-management-maturity-framework.md) — 25,851 字节
- [rules/falco-incubating_rules.yaml](上游原文/rules/falco-incubating_rules.yaml) — 70,793 字节
- [rules/falco-sandbox_rules.yaml](上游原文/rules/falco-sandbox_rules.yaml) — 100,034 字节
- [rules/falco_rules.yaml](上游原文/rules/falco_rules.yaml) — 64,538 字节

## 出处与范围

- 发布者与仓库：[falcosecurity/rules](https://github.com/falcosecurity/rules)。
- 上游固定提交：[`e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428`](https://github.com/falcosecurity/rules/tree/e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428)。
- 原文件地址：在 `https://github.com/falcosecurity/rules/blob/e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：Apache-2.0；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：运行时检测规则、规则成熟度与贡献规范；规则是检测条件，不是攻击实现。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
