# 03：Kubelet 认证过滤与调试路由

- 对应上游：`../上游原文/kubernetes/pkg/kubelet/server/server.go`（提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`，Apache-2.0）

## 1. 认证与授权过滤链：`InstallAuthFilter()`

位于 `server.go:387`：

```go
// server.go:387
func (s *Server) InstallAuthFilter(ctx context.Context)
```

### 逐项注释
1. **统一前置拦截**：Kubelet HTTPS 服务（默认 `10250`）在路由分发前挂入 `InstallAuthFilter`，依次调用配置的 `AuthenticateRequest` 与 `Authorize` 接口。
2. **配置失守场景**：当节点启动参数将 `--anonymous-auth` 设为 `true` 且 `--authorization-mode` 设为 `AlwaysAllow` 时，认证阶段赋予 `system:anonymous` 身份，授权阶段直接放行，导致下方所有调试与查询接口完全暴露。

## 2. 高危查询与容器执行路由

在 `server.go` 中定义的核心处理器包括：
- **`getPods`**（`server.go:961`）与 **`getRunningPods`**（`server.go:974`）：返回节点上运行的 Pod 列表及规格细节（含容器名、镜像、命名空间与部分环境变量/挂载路径）。
- **`getExec`**（`server.go:1182`）：解析 `getExecRequestParams`（`server.go:1112`）中的 `podNamespace`、`podName`、`containerName` 与 `command`，通过流式协议在目标容器内执行命令。
- **`getRun`**（`server.go:1219`）：直接触发容器内非交互式命令执行（历史上是未授权 Kubelet `10250` 利用最常见的入口）。

### 安全与审计注意
- 上述请求若直接发往节点 `10250` 端口而非经由 `kube-apiserver`，**不会触发 Kubernetes API Server 审计日志**；防御侧除强制 `--anonymous-auth=false` 与 `--authorization-mode=Webhook` 外，还需在网络层仅允许控制平面节点访问 Worker 节点的 `10250` 端口。

## 来源与证据状态

- 来源：`kubernetes/kubernetes` 提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`（Apache-2.0），取得日期 2026-12-21。
- 证据状态：静态源码阅读。
