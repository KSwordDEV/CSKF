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

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [namespace、cgroup与用户映射](容器隔离与用户映射/README.md)：进程、文件系统、网络和用户隔离分别由什么机制提供；rootless、用户映射和资源限制如何影响边界？
- [运行时接口与宿主挂载](运行时接口与宿主挂载/README.md)：Docker、containerd、CRI接口和宿主路径暴露了哪些管理能力；套接字权限、挂载模式和身份如何配合？
- [Pod权限与安全上下文](Pod权限与安全上下文/README.md)：capability、seccomp、LSM、特权模式和文件系统设置分别限制哪些行为；版本和节点配置怎样影响结果？
- [RBAC与服务账户](RBAC与服务账户生命周期/README.md)：Role、Binding、聚合角色、命名空间和ServiceAccount生命周期怎样影响实际可用权限？
- [Admission与策略执行](Admission与策略执行/README.md)：变更和校验阶段、策略顺序、排除项、超时及失败策略如何影响资源准入；升级如何回归？
- [集群网络与服务连接](集群网络与服务连接/README.md)：NetworkPolicy、CNI、DNS、Ingress、服务网格和出口代理分别控制哪些流量；哪些路径不在策略覆盖内？
- [Secret、配置与运维任务](集群配置与运维权限/README.md)：Secret、ConfigMap、调试会话、临时容器、日志和备份中的数据由谁读取；轮换后工作负载怎样更新？
- [虚拟化与共享设备](虚拟化与共享设备边界/README.md)：虚拟机管理接口、共享目录、设备直通、嵌套虚拟化和快照恢复分别有什么边界；收配置及补丁案例。
- [镜像与仓库](镜像与仓库/README.md)：Dockerfile/构建层、基础镜像、镜像仓库认证、标签/摘要、签名、拉取策略、恶意镜像、镜像扫描与供应链。
- [运行时与 shim](运行时与shim/README.md)：runc/crun、containerd、CRI-O、shim、容器进程、namespace、cgroup、seccomp、AppArmor/SELinux、特权与 capability。
- [Kubernetes 权限提升](Kubernetes权限提升/README.md)：RBAC、RoleBinding、ClusterRole、聚合角色、ServiceAccount、TokenRequest、Projected Token、impersonate、escalate、bind、create pods/exec。
- [Kubernetes 持久化](Kubernetes持久化/README.md)：DaemonSet、CronJob、Deployment、Admission Webhook、MutatingWebhook、ServiceAccount、Secret、ConfigMap、etcd、kubelet 与 static pod。
- [节点与 kubelet](节点与kubelet/README.md)：kubelet API、10250/10255、证书、节点权限、static pods、容器运行时 socket、主机挂载与节点逃逸。
- [etcd、控制面与网络](etcd与控制面/README.md)：etcd 备份/证书、API server、aggregator、CNI、NetworkPolicy、Ingress、Service Mesh、DNS 与 eBPF。
- [容器逃逸与宿主访问](容器逃逸与宿主访问/README.md)：特权容器、挂载 docker.sock/containerd.sock、hostPath、hostPID/hostNetwork、CAP_SYS_ADMIN、cgroup release_agent、/proc/sysrq 与设备。
- [Serverless 容器与沙箱](Serverless容器与沙箱/README.md)：Kata Containers、gVisor、Firecracker、MicroVM、函数计算、容器实例、隔离边界与逃逸面。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
