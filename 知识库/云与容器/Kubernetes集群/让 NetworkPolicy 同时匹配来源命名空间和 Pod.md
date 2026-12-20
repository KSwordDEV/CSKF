# 让 NetworkPolicy 同时匹配来源命名空间和 Pod

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: api-from-frontend
  namespace: kb-lab
spec:
  podSelector:
    matchLabels: {app: api}
  policyTypes: [Ingress]
  ingress:
    - from:
        # 两个 selector 在同一个 peer 对象里，条件同时满足。
        - namespaceSelector:
            matchLabels: {kb-zone: frontend}
          podSelector:
            matchLabels: {app: frontend}
      ports:
        - {protocol: TCP, port: 8080}
```

前提：Kubernetes 1.25+、CNI 实现 NetworkPolicy；管理员管理命名空间上的 kb-zone 标签，应用主体无权任意改该标签。策略选择 kb-lab 内 app=api 的 Pod，对其新增上述入站许可。拆成两个带短横线的 peer 会变成两组可选来源。多个 NetworkPolicy 的许可取并集；此卡不限制出站，节点流量等特殊情况按网络插件实现和官方说明核对。

官方依据：[Kubernetes Network Policies — Behavior of to and from selectors、Policy types](https://kubernetes.io/docs/concepts/services-networking/network-policies/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

草稿用于 Kubernetes 1.25+，CNI 须支持 NetworkPolicy。来源命名空间需有 kb-zone=frontend 标签，实验 Pod 分别使用目标 app=api、来源 app=frontend 标签。应用前需合并检查已有策略，本次未应用。

若无其他策略放宽，预期选中 Pod 的常规入站仅允许两个来源标签条件同时满足的 TCP 8080 连接。本次未测试流量。

## 本地参考原文

- [Kubernetes网络策略：全文](../../参考资料/引用原文/Kubernetes网络策略/原文正文.md)
