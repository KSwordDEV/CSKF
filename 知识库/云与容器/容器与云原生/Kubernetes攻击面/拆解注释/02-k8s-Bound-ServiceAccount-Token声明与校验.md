# 02：Bound ServiceAccount Token 声明与校验

- 对应上游：`../上游原文/kubernetes/pkg/serviceaccount/claims.go`（提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`，Apache-2.0）

## 1. 私有声明结构：`privateClaims` 与 `kubernetes`

位于 `claims.go:55-75`：

```go
// claims.go:55-68（节选）
type privateClaims struct {
    Kubernetes kubernetes `json:"kubernetes.io,omitempty"`
}

type kubernetes struct {
    Namespace string `json:"namespace,omitempty"`
    Svcacct   ref    `json:"svcacct,omitempty"`
    Pod       *ref   `json:"pod,omitempty"`
    Secret    *ref   `json:"secret,omitempty"`
    Node      *ref   `json:"node,omitempty"`
    ...
}
```

### 逐项注释
1. **对象绑定字段**：除 `namespace` 与 `svcacct`（包含 `name` 和 `uid`）外，Bound Token 可选绑定 `pod`、`secret`、`node` 或准入 Webhook 配置对象引用（`ref`）。
2. **与旧版 Secret Token 的核心差别**：`Claims()`（`claims.go:76`）在签发时写入标准 JWT 的 `exp`、`nbf`、`iat` 与 `aud` 声明；当通过 projected volume 挂载到 Pod 时，通常将 `pod` 引用一并写入声明。

## 2. 校验阶段的对象存活核对：`(*validator).Validate()`

位于 `claims.go:154`：

```go
// claims.go:154
func (v *validator) Validate(ctx context.Context, _ string, public *jwt.Claims, private *privateClaims) (*apiserverserviceaccount.ServiceAccountInfo, error)
```

### 逐项注释
1. **UID 精确比对**：校验器不仅验证 JWT 签名与有效期，还会向 `ServiceAccountTokenGetter` 查询当前 ServiceAccount 以及绑定对象（Pod/Secret/Node）是否存在、且其 `UID` 是否与 Token 声明完全一致。即使同名重建一个 Pod 或 ServiceAccount，因 UID 变化，旧 Token 仍立即失效。
2. **攻击面含义**：若攻击者从 Pod 内窃取了 Bound ServiceAccount Token，该 Token 的有效窗口受 `exp` 与 Pod 存活期双重约束；但只要 Pod 仍在运行且未过期，攻击者依然可在集群内外（若 API Server 可达且 `aud` 匹配）复放该 Token，因此仍需配合 RBAC 最小权限与 `automountServiceAccountToken: false` 控制暴露面。

## 来源与证据状态

- 来源：`kubernetes/kubernetes` 提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`（Apache-2.0），取得日期 2026-12-21。
- 证据状态：静态源码阅读。
