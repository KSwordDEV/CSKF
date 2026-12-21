# 01：Kubernetes RBAC 提权与反提升校验

- 对应上游：`../上游原文/kubernetes/pkg/registry/rbac/validation/rule.go`（提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`，Apache-2.0）

## 1. 核心反提升入口：`ConfirmNoEscalation()`

位于 `rule.go:53`：

```go
// rule.go:53
func ConfirmNoEscalation(ctx context.Context, ruleResolver AuthorizationRuleResolver, rules []rbacv1.PolicyRule) error
```

### 逐项注释
1. **设计目的**：Kubernetes 允许拥有 `roles`/`clusterroles` 写权限的用户创建或修改角色，但默认不允许其赋予超出自身现有权限集合的新规则，防止普通管理员通过自建高权限 Role 完成权限提升。
2. **校验流程**：
   - 从 `ctx` 提取当前请求主体（`user.Info`）与目标命名空间。
   - 调用 `ruleResolver.RulesFor(ctx, user, namespace)`（定义于 `rule.go:118`）收集该主体在当前作用域下已拥有的全部 `PolicyRule`。
   - 调用 `Covers(ownerRules, rules)` 逐条比对目标 `rules` 是否完全被调用者已有规则覆盖；若存在未被覆盖的权限条目，返回权限不足错误。
3. **绕过边界（`escalate` / `bind`）**：当调用者显式拥有对 `roles`/`clusterroles` 的 `escalate` 动词，或对角色绑定的 `bind` 动词时，上层 registry 逻辑会跳过 `ConfirmNoEscalation` 检查。因此审计 RBAC 提权面时，除 `cluster-admin` 外，必须单独排查所有包含 `escalate`、`bind` 或通配符 `*` 动词的自定义角色。

## 2. 规则解析与作用域收敛：`VisitRulesFor` 与 `GetRoleReferenceRules`

- **`VisitRulesFor`**（`rule.go:179`）：先遍历所有 `ClusterRoleBinding`，再在指定 `namespace` 非空时遍历该命名空间内的 `RoleBinding`，通过 `appliesTo` 判断主体是否命中。
- **`GetRoleReferenceRules`**（`rule.go:240`）：解析 `RoleRef` 指向的 `Role` 或 `ClusterRole`。需要注意：即便 `RoleBinding` 引用了一个集群级 `ClusterRole`，其权限仍被严格限定在 `RoleBinding` 所在命名空间内；只有 `ClusterRoleBinding` 才赋予跨命名空间或集群级资源权限。

## 来源与证据状态

- 来源：`kubernetes/kubernetes` 提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`（Apache-2.0），取得日期 2026-12-21。
- 证据状态：静态源码阅读。
