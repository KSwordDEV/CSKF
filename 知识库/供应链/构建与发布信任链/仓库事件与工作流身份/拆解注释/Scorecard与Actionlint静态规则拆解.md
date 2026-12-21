# OpenSSF Scorecard 与 Actionlint 静态审计源码拆解

对应归档原文：
- `ossf/scorecard`（提交 `315fcf486ec33d15721263037cf7d5394251e386`，Apache-2.0）：
  - [`../上游原文/scorecard/permissions.go`](../上游原文/scorecard/permissions.go) & [`../上游原文/scorecard/raw_permissions.go`](../上游原文/scorecard/raw_permissions.go)
  - [`../上游原文/scorecard/dangerous_workflow.go`](../上游原文/scorecard/dangerous_workflow.go) & [`../上游原文/scorecard/raw_dangerous_workflow.go`](../上游原文/scorecard/raw_dangerous_workflow.go)
  - [`../上游原文/scorecard/branch_protection.go`](../上游原文/scorecard/branch_protection.go)
- `rhysd/actionlint`（提交 `011a6d15e749bb3f2d771eed9c7aa0e7e3e10ee7`，MIT）：
  - [`../上游原文/actionlint/rule_permissions.go`](../上游原文/actionlint/rule_permissions.go)（83 行）
  - [`../上游原文/actionlint/rule_events.go`](../上游原文/actionlint/rule_events.go)（312 行）

## 1. `ossf/scorecard`：供应链安全姿态量化评估
- **Token 最小权限（`permissions.go` L31 `TokenPermissions` + `raw_permissions.go` L52–L463）**：`raw_permissions.go` 通过 `validateTopLevelPermissions`（L267）与 `validatejobLevelPermissions`（L292）分离检查顶层与 Job 级权限声明，并在 L354–L463 针对合法的发布、Pages 部署与 SARIF 上传场景内置精细白名单，避免一刀切误报。
- **危险工作流（`dangerous_workflow.go` L26–L55 + `raw_dangerous_workflow.go` L70–L292）**：组合两类探针——`hasDWWithUntrustedCheckout`（检测 `pull_request_target` L70 / `workflow_run` L71 配合不可信代码检出 `validateUntrustedCodeCheckout` L140）与 `hasDWWithScriptInjection`（检测不可信事件上下文直接插值进 `run:` 脚本 `validateScriptInjection` L228–L292），只要命中任一高危项即直接拉低评分。
- **分支保护（`branch_protection.go` L75 `BranchProtection`）**：评估默认分支与发布分支是否启用强推禁用、删除禁用、最低审批人数、`CODEOWNERS` 强制审查及管理员不可绕过（`EnforceAdmins`）。

## 2. `rhysd/actionlint`：工作流语法与权限/事件约束检查
- **`rule_permissions.go`**：
  - **L5 `allPermissionScopes`**：精确定义 GitHub Actions 支持的全部权限 scope 及合法值集合；例如 **L13 `"id-token": {"write", "none"}`** 明确 `id-token` 不存在 `read` 级别，写错会在编译期直接拦截。
- **`rule_events.go`**：
  - **L30 `VisitWorkflowPre`** 与 **L142–L168 `workflow_run` / `pull_request_target` 校验**：检查 `workflow_run` 是否声明了目标 `workflows` 列表（L144），以及 `branches`/`paths` 过滤器是否仅用在合法事件（`push`/`pull_request`/`pull_request_target`，L162），防止因事件过滤器写错导致工作流意外对所有分支放行。
