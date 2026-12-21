# IAM 策略展开与风险扫描源码拆解（Cloudsplaining & Policy Sentry）

对应归档原文：
- [`../上游原文/cloudsplaining/policy_document.py`](../上游原文/cloudsplaining/policy_document.py)（274 行，提交 `2fd50970007334e86af383f645480ac1d19d3495`，BSD-3-Clause）
- [`../上游原文/cloudsplaining/statement_detail.py`](../上游原文/cloudsplaining/statement_detail.py)（302 行，同提交）
- [`../上游原文/cloudsplaining/assume_role_policy_document.py`](../上游原文/cloudsplaining/assume_role_policy_document.py)（203 行，同提交）
- [`../上游原文/cloudsplaining/resource_policy_document.py`](../上游原文/cloudsplaining/resource_policy_document.py)（249 行，同提交）
- [`../上游原文/policy_sentry/analyze.py`](../上游原文/policy_sentry/analyze.py)（52 行，提交 `dd15615eef0aaecb3fe7c78db7b5ecb847225308`，MIT）
- [`../上游原文/policy_sentry/expand.py`](../上游原文/policy_sentry/expand.py)（提交同上）

## 1. `policy_sentry`：通配符展开与访问级别分类
- **`expand.py` L17–L54 `expand()`**：AWS 策略中常见 `*` 或 `iam:Pass*` 等通配符，无法直接做静态最小权限审计。`expand()` 读取全量 AWS IAM Action 字典，使用 `fnmatchcase` 将通配符展开为具体 Action 集合，这是所有离线策略审计工具的第一步。
- **`analyze.py` L23–L37 `analyze_by_access_level()` 与 L40–L52 `analyze_statement_by_access_level()`**：在展开后按 AWS 官方五级访问分类（`Read` / `List` / `Tagging` / `Write` / `Permissions management`）过滤出高危语句，直接定位无资源约束的 `Permissions management` 权限。

## 2. `cloudsplaining`：静态策略风险建模
- **`statement_detail.py` L34 `class StatementDetail`**：封装单条策略语句的解析逻辑，通过 **L184 `effect_deny`** 与 **L189 `effect_allow`** 区分允许与拒绝语句，并判断是否存在资源限制与 `Condition` 约束。
- **`policy_document.py` L29 `class PolicyDocument`**：
  - **L73 `all_allowed_actions()`**：聚合文档内所有 `Effect: Allow` 语句展开后的动作并集。
  - **L152 `allows_privilege_escalation()`**：将展开后的允许动作集合与已知 IAM 提权组合（如 `iam:PassRole` + `lambda:CreateFunction`/`ec2:RunInstances`、`iam:PutUserPolicy`、`iam:UpdateAssumeRolePolicy` 等）求交集，自动标出潜在提权路径。
  - **L234 `credentials_exposure()`**：识别可返回长期或临时凭据的危险动作（如 `iam:CreateAccessKey`、`sts:GetFederationToken`、`ec2:GetPasswordData`、`secretsmanager:GetSecretValue`）。
- **`resource_policy_document.py` L37 `class ResourcePolicyDocument` 与 `assume_role_policy_document.py` L27 `class AssumeRolePolicyDocument`**：
  - `resource_policy_document.py` **L57 / L175 `internet_accessible_actions()`**：检查资源策略中 `Principal: "*"` 且未配置有效 `Condition`（如 `aws:PrincipalOrgID` / `aws:SourceIp`）的公开暴露动作。
  - `assume_role_policy_document.py` **L53 / L128 `role_assumable_by_compute_services()`** 与 **L63 / L148 `role_assumable_by_cross_account_principals()`**：专门审计角色信任策略是否允许计算服务（EC2/Lambda/ECS）或跨账户主体扮演，辅助识别横向与跨账户信任扩张面。
