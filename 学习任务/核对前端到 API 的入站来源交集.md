# 核对前端到 API 的入站来源交集

## 问题

怎样让访问 API 的来源同时满足命名空间与 Pod 标签条件？现有 NetworkPolicy 是否还允许了其他来源？

## 输入条件

使用支持 NetworkPolicy 的 CNI，准备目标和来源的标签，以及现有策略清单。

## 需要先了解

理解 Pod 标签与 CNI 的作用。

## 完成标准

- 说明同一 peer 内两个 selector 的交集，与分成两个 peer 时可选来源的差别。
- 结合多条策略的许可并集，核对 TCP 8080 实际允许的入站来源。
- 注明这条策略没有约束的出站方向。

## 阅读材料

- [让 NetworkPolicy 同时匹配来源命名空间和 Pod](../知识库/云与容器/Kubernetes集群/让%20NetworkPolicy%20同时匹配来源命名空间和%20Pod.md)
