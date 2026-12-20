# 审查单个 ConfigMap 的读取授权

## 问题

怎样只增加读取某个 ConfigMap 的权限，并确认没有同时授予集合或 Secret 的读取？

## 输入条件

在 Kubernetes 1.25+ 的条件下，准备 Role 草稿、对象名称、目标主体和现有绑定清单。

## 需要先了解

理解命名空间与 RoleBinding。

## 完成标准

- 核对 `namespace`、`resourceNames` 和 `get` 动词是否对应目标对象。
- 说明 RoleBinding 生效的前提，检查其他绑定带来的叠加权限。
- 明确本 Role 没有授予哪些操作，避免把单条 Role 当作主体的全部有效权限。

## 阅读材料

- [把 Kubernetes Role 限定为读取一个 ConfigMap](../知识库/云与容器/Kubernetes集群/把%20Kubernetes%20Role%20限定为读取一个%20ConfigMap.md)
