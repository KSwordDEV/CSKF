# Zizmor 危险触发、过宽权限与 ArtiPACKED 源码拆解

对应归档原文（`zizmorcore/zizmor`，提交 `e861826137568f6c76fc89d1a5f55e520f47d6bd`，MIT 许可）：
- [`../上游原文/zizmor/dangerous_triggers.rs`](../上游原文/zizmor/dangerous_triggers.rs)（109 行）
- [`../上游原文/zizmor/dangerous_checkout.rs`](../上游原文/zizmor/dangerous_checkout.rs)（131 行）
- [`../上游原文/zizmor/excessive_permissions.rs`](../上游原文/zizmor/excessive_permissions.rs)（247 行）
- [`../上游原文/zizmor/artipacked.rs`](../上游原文/zizmor/artipacked.rs)（460 行）

## 1. `dangerous_triggers.rs`：高危特权事件静态拦截
- **L45 `async fn audit_workflow`**：遍历工作流顶层 `on:` 触发配置。
- **L60–L71 `workflow.pull_request_target()`**：若检测到 `pull_request_target`（且非 L57 注释所述仅含极简安全步骤的豁免场景），即以高危标注 `"pull_request_target is almost always used insecurely"`。
- **L77–L86 `workflow.workflow_run()`**：同理对 `workflow_run` 发出高危告警，提示审计者核查是否消费了上游不可信工作流产出的 Artifact 或提交元数据。

## 2. `dangerous_checkout.rs`：显式危险检出标记审计
- **L25 / L51 / L63 / L86**：针对 GitHub 平台新增的 `actions/checkout` 安全护栏参数 `allow-unsafe-pr-checkout`，一旦在步骤（`audit_step` L116）中发现显式开启该豁免参数，直接报 `Severity::High`，防止开发者为“让报错消失”而手动关闭 Fork PR 检出保护。

## 3. `excessive_permissions.rs`：`GITHUB_TOKEN` 权限分级模型
- **L13–L34 写权限风险表**：将 `id-token`（L24，`Severity::High`）、`contents`、`packages`、`actions`、`deployments`、`pull-requests` 等写权限映射为高危；
- **L68 / L128 `uses write-all permissions`** 与 **L155 `audit_workflow`**：分别在工作流顶层与单 Job 级别校验是否出现 `write-all`、未声明 `permissions` 或不必要的多 Job 共享写权限，倒逼实现“顶层 `permissions: {}` + Job 级最小声明”。

## 4. `artipacked.rs`：凭证随 Artifact 泄露检测
- **L28 / L108 `actions/checkout` 版本识别**：区分 `actions/checkout@v6` 及以上版本（L303）与旧版本在凭证存储路径上的差异；
- **L123–L171 `persist-credentials` 检查**：对未显式声明 `persist-credentials: false`（L171）的检出步骤触发告警，并在 L235–L246 提供自动修复补丁逻辑，消除工作区打包上传时顺带泄露 `.git/config` 内 `GITHUB_TOKEN` 的风险。
