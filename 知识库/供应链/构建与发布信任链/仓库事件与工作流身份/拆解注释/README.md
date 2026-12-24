# 仓库事件与工作流身份：拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 `zizmor`、`OpenSSF Scorecard`、`actionlint` 静态审计源码及 `github/docs` 官方安全文档进行逐段中文注释，所有行号与函数名均经静态核验。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [Zizmor 危险触发与过宽权限审计拆解](Zizmor危险触发与过宽权限审计拆解.md) | `zizmor/dangerous_triggers.rs`、`dangerous_checkout.rs`、`excessive_permissions.rs`、`artipacked.rs` | `pull_request_target`/`workflow_run` 判定、`allow-unsafe-pr-checkout`、写权限分级与 `persist-credentials` |
| [Scorecard 与 Actionlint 静态规则拆解](Scorecard与Actionlint静态规则拆解.md) | `scorecard/*.go`、`actionlint/rule_permissions.go`、`rule_events.go` | Token 最小权限检查、不可信检出/脚本注入探针、分支保护评分与事件/权限语法约束 |
| [GitHub 官方安全参考文档拆解](GitHub官方安全参考文档拆解.md) | `github-docs/securely-using-pull_request_target.md`、`oidc.md`、`github_token.md` | 2025-12 `pull_request_target` 护栏、2026-07-15 不可变 OIDC `sub` 与 `GITHUB_TOKEN` 防递归机制 |

<!-- kb-navigation:start -->

- [GitHub官方安全参考文档拆解.md](GitHub官方安全参考文档拆解.md)
- [Scorecard与Actionlint静态规则拆解.md](Scorecard与Actionlint静态规则拆解.md)
- [Zizmor危险触发与过宽权限审计拆解.md](Zizmor危险触发与过宽权限审计拆解.md)

<!-- kb-navigation:end -->
