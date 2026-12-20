# 把 Kubernetes Role 限定为读取一个 ConfigMap

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: read-app-settings
  namespace: kb-lab
rules:
  # 空 apiGroup 表示核心 API；ConfigMap 的复数资源名为 configmaps。
  - apiGroups: [""]
    resources: ["configmaps"]
    # 名称按实际对象替换；仅授予指定名称的读取。
    resourceNames: ["app-settings"]
    verbs: ["get"]
```

环境为 Kubernetes 1.25+、RBAC 已启用、kb-lab 命名空间存在。此处仅定义 Role；实际授权还要在同命名空间用 RoleBinding 绑定指定主体。它不授予 list/watch、Secrets 读取或写权限。RBAC 权限可由其他绑定叠加，评估主体最终权限时需一起检查。resourceNames 无法将顶层 create 请求约束到一个对象名，故本例仅使用 get。

官方依据：[Kubernetes RBAC — Role、resourceNames](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

Role YAML 草稿用于启用 RBAC 的 Kubernetes 1.25+ 集群，要求 kb-lab 命名空间已存在。RoleBinding 和已有授权需另行审核；本次未向集群提交配置或创建资源。

若通过 RoleBinding 授予主体，预期本 Role 只添加对 kb-lab/app-settings ConfigMap 的 get 权限。

## 本地参考原文

- [Kubernetes角色访问控制：全文](../../参考资料/引用原文/Kubernetes角色访问控制/原文.html)
