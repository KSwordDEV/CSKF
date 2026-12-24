# 构建与发布信任链

本目录收录软件供应链 CI/CD 流水线中仓库触发事件、工作流身份（`GITHUB_TOKEN` 与 OIDC）、Runner 隔离、缓存与制品交接及发布审批边界的机制拆解与静态审计资料。

## 已收录专题

| 专题 | 内容重点 |
| --- | --- |
| [仓库事件与工作流身份](仓库事件与工作流身份/README.md) | GitHub Actions 触发事件上下文与权限矩阵、`GITHUB_TOKEN` 与 2026 不可变 OIDC `sub`、门禁生效点及 `zizmor`/`scorecard`/`actionlint` 源码拆解 |

<!-- kb-navigation:start -->

- [Cosign制品签名与验证/](Cosign制品签名与验证/README.md)
- [TUF元数据验证与更新边界/](TUF元数据验证与更新边界/README.md)
- [仓库事件与工作流身份/](仓库事件与工作流身份/README.md)

<!-- kb-navigation:end -->
