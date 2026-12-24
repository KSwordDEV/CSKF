# 仓库事件与工作流身份

本专题系统拆解 GitHub Actions 等 CI/CD 平台中的**触发事件上下文边界、工作流身份与权限模型**，涵盖 `pull_request` / `pull_request_target` / `workflow_run` / `push` / `issue_comment` / `workflow_dispatch` / `schedule` 七类核心触发事件的仓库上下文、Secrets 访问能力与 `GITHUB_TOKEN` 权限差异；剖析 `permissions` 最小化声明、OIDC 工作负载身份（含 **2026-07-15 生效的不可变 `sub` 格式**）、分支保护/Rulesets 与 Environment 部署审批的生效节点，并逐段拆解 `zizmor`、`OpenSSF Scorecard`、`actionlint` 与 `github/docs` 上游源码。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 触发事件权限矩阵、`GITHUB_TOKEN` 与 OIDC Claims 模型、门禁生效点与七类高频绕过陷阱 |
| [拆解注释索引](拆解注释/README.md) | 三个逐段中文源码与官方文档拆解入口 |
| [Zizmor 危险触发与过宽权限审计拆解](拆解注释/Zizmor危险触发与过宽权限审计拆解.md) | `dangerous_triggers.rs`、`dangerous_checkout.rs`、`excessive_permissions.rs`、`artipacked.rs` 行号注释 |
| [Scorecard 与 Actionlint 静态规则拆解](拆解注释/Scorecard与Actionlint静态规则拆解.md) | `ossf/scorecard` 与 `rhysd/actionlint` 权限、危险工作流与分支保护源码拆解 |
| [GitHub 官方安全参考文档拆解](拆解注释/GitHub官方安全参考文档拆解.md) | `securely-using-pull_request_target.md`、`oidc.md`（2026 不可变 `sub`）与 `github_token.md` 拆解 |
| [检测映射](检测映射.md) | GitHub Audit Log 事件、`zizmor` / `actionlint` / `Scorecard` 静态门禁映射 |
| [上游原文清单](上游原文/README.md) | 18 个固定提交归档文件、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [跨系统身份工程案例](../../../身份权限/凭据获取与身份攻击/企业身份与信任关系/目录信任与身份同步/跨系统身份工程案例/README.md) | 工作流 OIDC 与目录/联合身份、AWS 权限求值汇合的跨专题静态推演案例、练习与证据片段 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/仓库事件与工作流身份.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [GitHub Actions 工作流](../../GitHubActions工作流/README.md)
- [OpenSSF 软件供应链](../../OpenSSF软件供应链/README.md)
- [AWS 权限求值](../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/README.md)

## 证据状态

- **静态阅读与源码/文档核验**：本专题归档的 `zizmorcore/zizmor`、`ossf/scorecard`、`rhysd/actionlint` 与 `github/docs` 原文均按固定 Git 提交拉取并完成 SHA-256 校验，行号与函数名均经静态核验。
- **未执行声明**：未在任何真实仓库运行 GitHub Actions 工作流、未签发 OIDC 令牌、未触发 `pull_request_target` 或部署审批测试。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
