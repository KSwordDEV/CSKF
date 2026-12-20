# 按托管身份 principalId 检查目标资源继承的 RBAC

```bash
# Bash；输入来自托管身份属性中的 principalId，对应 Entra 服务主体对象 ID。
# clientId 是应用/客户端标识，不能直接替代本参数。
principal_id='11111111-1111-1111-1111-111111111111'
scope='/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-audit-example/providers/Microsoft.Storage/storageAccounts/examplestorageaudit'
# --scope 选择当前审查资源；不能与全订阅枚举选项 --all 同用。
# --include-inherited 包括资源组、订阅等祖先作用域的角色分配。
# 对象 ID 参数避免按名称解析主体；关闭显示名填充，减少额外 Graph 查询。
az role assignment list --assignee-object-id "$principal_id" --scope "$scope" \
  --include-inherited --fill-principal-name false \
  --query '[].{role:roleDefinitionName,scope:scope,condition:condition,version:conditionVersion}' -o json
```

预期每项带角色名、赋权作用域以及可选 ABAC 条件。优先复核在订阅或资源组授予的宽泛角色，以及作用域虽窄但具有高权限的角色。`condition` 非空时保留原式，不能把角色名直接当作无条件授权。

此命令列出按该主体过滤的角色分配；组成员关系、拒绝分配、PIM 激活状态、应用自身逻辑及资源网络限制需分别审查。空数组也可能源于当前审查账号看不到全部作用域。读取角色分配不会给托管身份新增权限，也不会模拟该身份访问数据。

依据：Microsoft，[List Azure role assignments using Azure CLI](https://learn.microsoft.com/en-us/azure/role-based-access-control/role-assignments-list-cli)，List role assignments for a managed identity / List role assignments at a scope / inherited scope。2026-12-20 在线核对；CC BY 4.0，原创注释。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Bash 和支持 assignee-object-id、fill-principal-name 参数的 Azure CLI 2.x。输入托管身份 principalId 和用于 --scope 的目标 ARM 资源 ID；审查身份需能读取该资源及继承作用域。此资源级 Azure RBAC 查询不同时使用 --all，只读取角色分配，不登录为托管身份或申请其令牌。本次未执行。

预期列出主体在目标资源适用的直接及继承角色与条件；完整有效权限仍需结合其他授权和约束评估。

## 本地参考原文

- [AzureCLI角色分配列表：全文](../../参考资料/引用原文/AzureCLI角色分配列表/原文.html)
