# Kubernetes 攻击面代码拆解注释

本目录对 `../上游原文/` 中选定的 4 组关键源码与清单文件做逐段中文拆解，行号均相对固定提交原文。

| 序号 | 拆解文件 | 对应上游原文 | 拆解重点 |
| --- | --- | --- | --- |
| 01 | [01-k8s-RBAC提权与反提升校验.md](01-k8s-RBAC提权与反提升校验.md) | `kubernetes/pkg/registry/rbac/validation/rule.go` | `ConfirmNoEscalation` 如何遍历并比较调用者与目标角色的权限集合 |
| 02 | [02-k8s-Bound-ServiceAccount-Token声明与校验.md](02-k8s-Bound-ServiceAccount-Token声明与校验.md) | `kubernetes/pkg/serviceaccount/claims.go` | `privateClaims` 结构、`Claims()` 签发与 `Validate()` 绑定对象校验 |
| 03 | [03-k8s-Kubelet认证过滤与调试路由.md](03-k8s-Kubelet认证过滤与调试路由.md) | `kubernetes/pkg/kubelet/server/server.go` | `InstallAuthFilter` 与 `/pods`、`/run`、`/exec` 等高危接口鉴权边界 |
| 04 | [04-k8s-PodSecurityAdmission基线校验与badPods对照.md](04-k8s-PodSecurityAdmission基线校验与badPods对照.md) | `check_privileged.go`、`check_hostNamespaces.go`、`badPods/manifests/...` | PSA `baseline` 策略源码如何拦截 `badPods` 典型危险清单 |

<!-- kb-navigation:start -->

- [01-k8s-RBAC提权与反提升校验.md](01-k8s-RBAC提权与反提升校验.md)
- [02-k8s-Bound-ServiceAccount-Token声明与校验.md](02-k8s-Bound-ServiceAccount-Token声明与校验.md)
- [03-k8s-Kubelet认证过滤与调试路由.md](03-k8s-Kubelet认证过滤与调试路由.md)
- [04-k8s-PodSecurityAdmission基线校验与badPods对照.md](04-k8s-PodSecurityAdmission基线校验与badPods对照.md)

<!-- kb-navigation:end -->
