# GitHub 官方安全参考文档逐段拆解

对应归档原文（`github/docs`，提交 `92b5c4d58ad626ce9babb7aef4e37f687f76f1ca`，CC-BY-4.0）：
- [`../上游原文/github-docs/securely-using-pull_request_target.md`](../上游原文/github-docs/securely-using-pull_request_target.md)（95 行）
- [`../上游原文/github-docs/oidc.md`](../上游原文/github-docs/oidc.md)（605 行）
- [`../上游原文/github-docs/github_token.md`](../上游原文/github-docs/github_token.md)（42 行）

## 1. `securely-using-pull_request_target.md`：2025–2026 平台侧护栏
- **L16 `Risks of pull_request_target`**：系统解释该事件运行在基础仓库上下文、可访问 Secrets 且可能拥有写权限 Token 的设计原因（为外部 PR 自动打标/评论），以及检出 PR 代码后即演变为任意代码执行的根本成因。
- **L56–L64 `Default policy for pull_request_target`**：明确平台新增默认安全策略（含默认始终加载默认分支工作流文件、缓存隔离及公共仓库默认阻断无策略的高危触发）。
- **L77–L95 `Hardening` 与 `allow-unsafe-pr-checkout`**：强调若必须拆分为两阶段流（`pull_request` 负责不可信构建 + `workflow_run` 负责特权评论/发布），下游不得直接执行上游产物；并指出 `allow-unsafe-pr-checkout` 是高危显式豁免项，应纳入静态审计拦截。

## 2. `oidc.md`：工作负载身份与 2026-07-15 不可变 `sub`
- **L23 `Standard claims`** 与 **L46–L65 `Custom claims`**：详细定义标准 JWT 声明及可用于精细化云端授权的自定义声明（如 `job_workflow_ref` L65，将云端 IAM 角色绑定到具体可复用发布工作流而非整个仓库）。
- **L168–L182 `Immutable subject claims`**：记录 **2026-07-15** 生效的不可变主体格式 `repo:OWNER@OWNER-ID/REPO@REPO-ID:...`，从协议层消除仓库/组织重命名或转移后的 OIDC 信任策略被抢注劫持的隐患。
- **L552–L588 `Required permission`**：明确要求在 Job 级显式声明 `id-token: write`，避免在工作流顶层全局授予 `id-token: write` 导致非发布 Job 也能申请云端身份令牌。

## 3. `github_token.md`：防递归触发机制
- **L13 `About the GITHUB_TOKEN`** 与 **L28 `When GITHUB_TOKEN triggers workflow runs`**：说明使用 `GITHUB_TOKEN` 执行的推代码或创建 PR 操作不会再次触发新的工作流运行（`workflow_dispatch` 与 `repository_dispatch` 除外），这是防止无限循环的保护机制；同时提醒团队不要为此随意改用高权限个人访问令牌（PAT）替代 `GITHUB_TOKEN`，否则会大幅扩大凭据泄露半径。
