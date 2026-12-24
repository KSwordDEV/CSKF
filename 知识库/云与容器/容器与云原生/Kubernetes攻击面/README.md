# Kubernetes 攻击面

本专题围绕 Kubernetes 控制平面与节点侧核心攻击面展开，拆解 RBAC 提权原语、ServiceAccount Token（从旧版永久 Secret 到 Bound/Projected Token 的演进）、`etcd` 控制面数据存储、`kubelet` API（10250/10255）、准入控制（Webhook、Pod Security Admission 与 CEL `ValidatingAdmissionPolicy`）、`NetworkPolicy` 网络策略盲区以及 Kubernetes Audit 审计体系。

全部内容来自固定提交上游源码（`kubernetes/kubernetes`、`BishopFox/badPods`、`falcosecurity/plugins`、`SigmaHQ/sigma`）与官方文档的静态阅读，未在本机部署集群或执行提权操作。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：RBAC 提权路径、ServiceAccount Token 演进、`etcd` 与 `kubelet` 暴露面、Admission Control / PSA / CEL、`NetworkPolicy` 边界与审计策略盲区 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇源码与配置拆解对应表 |
| [拆解注释/01-k8s-RBAC提权与反提升校验.md](拆解注释/01-k8s-RBAC提权与反提升校验.md) | `pkg/registry/rbac/validation/rule.go` 中 `ConfirmNoEscalation`、`RulesFor`、`VisitRulesFor` 与 `bind`/`escalate` 边界 |
| [拆解注释/02-k8s-Bound-ServiceAccount-Token声明与校验.md](拆解注释/02-k8s-Bound-ServiceAccount-Token声明与校验.md) | `pkg/serviceaccount/claims.go` 中 `privateClaims`、`Claims()` 与 `(*validator).Validate` 对绑定对象 UID 的核验逻辑 |
| [拆解注释/03-k8s-Kubelet认证过滤与调试路由.md](拆解注释/03-k8s-Kubelet认证过滤与调试路由.md) | `pkg/kubelet/server/server.go` 中 `InstallAuthFilter` 与 `/pods`、`/run`、`/exec` 等高危路由入口 |
| [拆解注释/04-k8s-PodSecurityAdmission基线校验与badPods对照.md](拆解注释/04-k8s-PodSecurityAdmission基线校验与badPods对照.md) | `check_privileged.go`、`check_hostNamespaces.go` 与 `BishopFox/badPods` 危险 Pod 清单逐项对照 |
| [检测映射.md](检测映射.md) | Kubernetes Audit Log、Falco `k8saudit`、Sigma 规则与 Tetragon/Hubble 观测面映射、盲区及离线核验清单 |
| [上游原文/README.md](上游原文/README.md) | 4 个上游仓库的地址、固定提交、许可、文件范围与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 17 个归档上游文件的 SHA-256 清单 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Kubernetes攻击面.md) | 已归档来源、仅登记资料、校验结果、未执行声明与已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md)，梳理控制平面 API、身份凭据、节点接口与策略拦截之间的关系。
2. 对照 `拆解注释/` 中 4 篇源码拆解，验证 RBAC 反提升、Token 对象绑定、Kubelet 路由鉴权和 PSA 基线检查的具体实现。
3. 最后读 [检测映射.md](检测映射.md)，结合库内已有 [Kubernetes 官方中文安全工程](../../Kubernetes安全工程/官方安全文档/README.md) 与 [集群审计](../../Kubernetes集群/集群审计/README.md) 完成审计与策略配置核对。

## 证据状态

- 静态来源：`kubernetes/kubernetes`（`5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`）、`BishopFox/badPods`（`107e5d8c23375edb27d723c112a36c93547afef8`）、`falcosecurity/plugins`（`c5f2217646abcf004d0faff6545e5f1c16141ee8`）、`SigmaHQ/sigma`（`5ba74f214919cf937f1f1c37ea0044940913eca0`）共 17 个上游原文文件，SHA-256 全部核验一致。
- 本机实测：无。未启动集群、未应用 `badPods` 清单、未采集实机 Audit 日志。

## 相邻目录

- 相邻专题：[容器逃逸机制](../容器逃逸/README.md)、[云身份与 OAuth 滥用](../云身份与OAuth滥用/README.md)
- 库内既有安全工程：[Kubernetes 安全工程](../../Kubernetes安全工程/官方安全文档/README.md)、[RBAC 最佳实践](../../Kubernetes集群/RBAC最佳实践/README.md)、[Pod 安全准入](../../Kubernetes集群/Pod安全准入/README.md)、[集群审计](../../Kubernetes集群/集群审计/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
