# Kubernetes RBAC 权限自检（R-LNX-03）

- 服务：Kubernetes API Server（SelfSubjectAccessReview）
- 端口：6443/tcp（或 kubeconfig server 端口）
- 动作：用当前身份检查对具体资源/子资源的授权与全部规则列表
- 工具：`kubectl`
- 适用系统与版本：kubectl 1.30+；靶场实测 kubectl 1.36.4
- 前提：已加载目标 kubeconfig；授权自检会以当前身份向 API 发起 SelfSubjectAccessReview
- 占位符：`<NAMESPACE>`
- 证据状态：靶场实测

## 单项权限检查

```bash
kubectl auth can-i list pods
```
条件：确认当前身份能否在默认命名空间列出 Pod 时使用。
作用：auth can-i 发起 SelfSubjectAccessReview，`list` 是动作，`pods` 是资源。

```bash
kubectl auth can-i delete secrets
```
条件：确认能否删除 Secret 等敏感资源时使用。
作用：检查 `delete` 动词对 `secrets` 资源的授权，返回 yes/no。

```bash
kubectl auth can-i get nodes
```
条件：确认集群级资源权限时使用；节点不是命名空间资源，输出前会有警告。
作用：检查集群级 `get` 对 `nodes` 的授权。

```bash
kubectl auth can-i create pods/exec -n <NAMESPACE>
```
条件：确认能否进入 Pod 执行命令（exec 子资源）时使用。
作用：`-n` 指定目标命名空间，资源名 `pods/exec` 表示子资源。

```bash
kubectl auth can-i create pods --subresource=exec -n <NAMESPACE>
```
条件：与上一条等价的显式子资源语法，便于脚本化时使用。
作用：--subresource=exec 指定子资源，其余同资源+动词+命名空间。

## 全部规则列表

```bash
kubectl auth can-i --list
```
条件：需要一次查看当前身份在所有命名空间上的全部规则表时使用。
作用：--list 输出 Resources、Non-Resource URLs、Resource Names、Verbs 四列规则。

```bash
kubectl auth can-i --list -n <NAMESPACE>
```
条件：需要限定到某个命名空间查看规则时使用。
作用：--list 配合 -n 只显示该命名空间的授权。

## 预期输出与失败分支

- 单项结果：`yes` 或 `no`；集群级资源（nodes）前有 `Warning: resource 'nodes' is not namespace scoped`。
- 规则表：`Resources  Non-Resource URLs  Resource Names  Verbs` 表头；行如 `pods/exec [] [] [create]`、`nodes [] [] [get list]`、`secrets [] [] [list]`。
- 未登录/令牌失效：`error: You must be logged in to the server (Unauthorized)`，`rc=1`。
- 权限不足时单条返回 `no`；`--list` 可能只显示空表。

## 对应检测观测

- API Server 审计中的 `selfsubjectaccessreviews` / `selfsubjectrulesreviews` create 请求与主体名。
- 持有低权限令牌时的资源/子资源权限探测，见 [Kubernetes 攻击面检测映射](../../../云与容器/容器与云原生/Kubernetes攻击面/检测映射.md)。
- 对敏感资源（secrets、pods/exec）的访问尝试，见 [容器逃逸检测映射](../../../云与容器/容器与云原生/容器逃逸/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 kubectl 1.36.4 靶场实测及 `kubectl auth can-i --help`。
