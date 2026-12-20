# 用 CEL 策略声明禁止新 Pod 的 hostPath 卷

```yaml
# 草稿；Kubernetes v1.30+ 原生稳定 API；策略本体需要配套 Binding 才参与评估。
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: disallow-hostpath.example.com
spec:
  failurePolicy: Fail # CEL 运行错误按失败处理；绑定动作决定失败请求是否被拒绝。
  matchConstraints:
    resourceRules:
    - apiGroups: [""] # core API 组；不把 apps/v1 的 Deployment 当作 Pod 结构读取。
      apiVersions: ["v1"]
      operations: ["CREATE", "UPDATE"]
      resources: ["pods"]
  validations:
  - expression: "!has(object.spec.volumes) || object.spec.volumes.all(v, !has(v.hostPath))"
    message: "hostPath volumes are not allowed in this namespace"
```

`has` 先处理完全未声明 volumes 的 Pod；`all` 要求每个已声明的卷都没有 `hostPath` 字段。空卷列表通过。策略只检查 API 请求中的 Pod，不读取节点文件系统，不扫描已有 Pod，也不展开 PVC 对应的底层存储。

控制器生成的 Pod 在创建时会被检查；Deployment 模板本身不在此匹配范围，可能出现 Deployment 已创建但其 Pod 被拒绝的情况。豁免命名空间和试运行动作由独立 Binding 控制，见[先用 Warn 与 Audit 绑定 hostPath 策略](先用%20Warn%20与%20Audit%20绑定%20hostPath%20策略.md)。此策略与 Pod Security Admission 的集群基线可并存，需统一豁免管理。

依据：Kubernetes Authors，[Validating Admission Policy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)，What is ValidatingAdmissionPolicy / Matching requests / Validation expression。v1.30 stable；2026-12-20 在线核对；CC BY 4.0，原创草稿。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

草稿使用 Kubernetes v1.30+ 的 admissionregistration.k8s.io/v1，要求 API server 启用 ValidatingAdmissionPolicy，并配置相应的 ValidatingAdmissionPolicyBinding。它只匹配主资源 pods 的 CREATE/UPDATE 请求；应用策略本体不会追溯删除已有 Pod。本次未应用配置。

预期未声明 volumes 或卷列表为空时通过；存在任一 hostPath 卷时验证失败。实际处置由 Binding 指定。

## 本地参考原文

- [Kubernetes验证准入策略：全文](../../参考资料/引用原文/Kubernetes验证准入策略/原文正文.md)
