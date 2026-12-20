# 先用 Warn 与 Audit 绑定 hostPath 策略

```yaml
# 草稿；依赖同批卡的 disallow-hostpath.example.com 策略。
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: disallow-hostpath-observe
spec:
  policyName: disallow-hostpath.example.com # 必须与策略 metadata.name 一致。
  validationActions: [Warn, Audit] # 验证失败返回客户端警告并添加审计注解；当前不拒绝。
  matchResources:
    namespaceSelector:
      matchLabels:
        admission.example.com/hostpath-check: "observe" # 命名空间标签，不是 Pod 标签。
```

把计划试运行的 Namespace 配置为相同标签值后，该命名空间的匹配 Pod 请求才会触发此绑定。标签缺失的命名空间不受这个 Binding 约束；谁能改命名空间标签本身需要纳入权限管理。

预期 hostPath Pod 请求得到警告；如果集群审计策略及后端保留相应事件，可看到验证失败的审计注解。没有审计后端就没有持久化保证。确认合法存储需求、豁免路径和控制器错误后，才在评审后的配置中将动作改为 `[Deny, Audit]`。`Deny` 与 `Warn` 不可同时配置；拒绝本身已返回错误。

这里没有 kubectl apply，也没有创建违规 Pod。`Warn` 只能由调用者看到，不保证控制器会把警告呈现给最终用户；需要一并查看控制器事件和审计收集结果。

依据：Kubernetes Authors，[Validating Admission Policy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)，Binding a policy / Validation actions / Matching requests。2026-12-20 核对；CC BY 4.0，原创草稿。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

草稿使用 Kubernetes v1.30+ 的 admissionregistration.k8s.io/v1，依赖配套 disallow-hostpath.example.com 策略，审计后端另配。目标命名空间标签为 admission.example.com/hostpath-check=observe。Warn/Audit 观察模式不拒绝请求，本次未应用配置。

预期目标命名空间的验证失败会产生警告及可供审计的注解；能否持久保存取决于实际审计配置。

## 本地参考原文

- [Kubernetes验证准入策略：全文](../../参考资料/引用原文/Kubernetes验证准入策略/原文正文.md)
