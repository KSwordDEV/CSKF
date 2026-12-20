# Kubernetes基线检查与控制解释

Kubernetes 基线控制、架构、版本对应条件和检查源码。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [LICENSE](上游原文/LICENSE) — 11,358 字节
- [NOTICE](上游原文/NOTICE) — 143 字节
- [README.md](上游原文/README.md) — 4,412 字节
- [cfg/aks-1.8/config.yaml](上游原文/cfg/aks-1.8/config.yaml) — 77 字节
- [cfg/aks-1.8/controlplane.yaml](上游原文/cfg/aks-1.8/controlplane.yaml) — 1,629 字节
- [cfg/aks-1.8/managedservices.yaml](上游原文/cfg/aks-1.8/managedservices.yaml) — 9,089 字节
- [cfg/aks-1.8/master.yaml](上游原文/cfg/aks-1.8/master.yaml) — 87 字节
- [cfg/aks-1.8/node.yaml](上游原文/cfg/aks-1.8/node.yaml) — 11,560 字节
- [cfg/aks-1.8/policies.yaml](上游原文/cfg/aks-1.8/policies.yaml) — 15,942 字节
- [cfg/cis-1.12/config.yaml](上游原文/cfg/cis-1.12/config.yaml) — 77 字节
- [cfg/cis-1.12/controlplane.yaml](上游原文/cfg/cis-1.12/controlplane.yaml) — 2,328 字节
- [cfg/cis-1.12/etcd.yaml](上游原文/cfg/cis-1.12/etcd.yaml) — 4,920 字节
- [cfg/cis-1.12/master.yaml](上游原文/cfg/cis-1.12/master.yaml) — 40,174 字节
- [cfg/cis-1.12/node.yaml](上游原文/cfg/cis-1.12/node.yaml) — 20,994 字节
- [cfg/cis-1.12/policies.yaml](上游原文/cfg/cis-1.12/policies.yaml) — 24,708 字节
- [cfg/cis-2.0/config.yaml](上游原文/cfg/cis-2.0/config.yaml) — 77 字节
- [cfg/cis-2.0/controlplane.yaml](上游原文/cfg/cis-2.0/controlplane.yaml) — 2,810 字节
- [cfg/cis-2.0/etcd.yaml](上游原文/cfg/cis-2.0/etcd.yaml) — 4,919 字节
- [cfg/cis-2.0/master.yaml](上游原文/cfg/cis-2.0/master.yaml) — 40,262 字节
- [cfg/cis-2.0/node.yaml](上游原文/cfg/cis-2.0/node.yaml) — 20,993 字节
- [cfg/cis-2.0/policies.yaml](上游原文/cfg/cis-2.0/policies.yaml) — 24,707 字节
- [cfg/eks-1.8.0/config.yaml](上游原文/cfg/eks-1.8.0/config.yaml) — 369 字节
- [cfg/eks-1.8.0/controlplane.yaml](上游原文/cfg/eks-1.8.0/controlplane.yaml) — 2,456 字节
- [cfg/eks-1.8.0/managedservices.yaml](上游原文/cfg/eks-1.8.0/managedservices.yaml) — 11,809 字节
- [cfg/eks-1.8.0/master.yaml](上游原文/cfg/eks-1.8.0/master.yaml) — 89 字节
- [cfg/eks-1.8.0/node.yaml](上游原文/cfg/eks-1.8.0/node.yaml) — 21,118 字节
- [cfg/eks-1.8.0/policies.yaml](上游原文/cfg/eks-1.8.0/policies.yaml) — 16,612 字节
- [check/check.go](上游原文/check/check.go) — 8,535 字节
- [check/check_test.go](上游原文/check/check_test.go) — 5,756 字节
- [check/controls.go](上游原文/check/controls.go) — 9,336 字节
- [check/controls_test.go](上游原文/check/controls_test.go) — 14,780 字节
- [check/test.go](上游原文/check/test.go) — 10,917 字节
- [check/test_test.go](上游原文/check/test_test.go) — 45,244 字节
- [docs/architecture.md](上游原文/docs/architecture.md) — 3,758 字节
- [docs/asff.md](上游原文/docs/asff.md) — 2,901 字节
- [docs/controls.md](上游原文/docs/controls.md) — 13,821 字节
- [docs/flags-and-commands.md](上游原文/docs/flags-and-commands.md) — 7,007 字节
- [docs/images/asff-example-finding.png](上游原文/docs/images/asff-example-finding.png) — 86,917 字节
- [docs/images/kube-bench-logo-only.png](上游原文/docs/images/kube-bench-logo-only.png) — 66,033 字节
- [docs/images/kube-bench-security-hub.png](上游原文/docs/images/kube-bench-security-hub.png) — 127,222 字节
- [docs/images/kube-bench.jpg](上游原文/docs/images/kube-bench.jpg) — 59,097 字节
- [docs/images/kube-bench.png](上游原文/docs/images/kube-bench.png) — 87,909 字节
- [docs/images/kube-bench.svg](上游原文/docs/images/kube-bench.svg) — 7,191 字节
- [docs/images/output.png](上游原文/docs/images/output.png) — 139,318 字节
- [docs/index.md](上游原文/docs/index.md) — 2,652 字节
- [docs/installation.md](上游原文/docs/installation.md) — 3,986 字节
- [docs/platforms.md](上游原文/docs/platforms.md) — 9,591 字节
- [docs/running.md](上游原文/docs/running.md) — 11,916 字节

## 出处与范围

- 发布者与仓库：[aquasecurity/kube-bench](https://github.com/aquasecurity/kube-bench)。
- 上游固定提交：[`acf34ecbf184fdb9e68be176d9e2e4435bb44f1e`](https://github.com/aquasecurity/kube-bench/tree/acf34ecbf184fdb9e68be176d9e2e4435bb44f1e)。
- 原文件地址：在 `https://github.com/aquasecurity/kube-bench/blob/acf34ecbf184fdb9e68be176d9e2e4435bb44f1e/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：Apache-2.0；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：Kubernetes 基线控制、架构、版本对应条件和检查源码。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
