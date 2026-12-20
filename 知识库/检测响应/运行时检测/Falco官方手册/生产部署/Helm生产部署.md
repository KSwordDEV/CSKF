# Deploy on Kubernetes with Helm

Learn how to deploy Falco on Kubernetes with Helm

The **[Falco Operator](https://falco.org/docs/setup/operator/)** is now the recommended way to deploy Falco on Kubernetes. It provides a declarative, Kubernetes-native experience with Custom Resources for managing Falco instances, rules, plugins, and configuration. The Helm chart method described on this page remains fully supported.

Falco consumes streams of events and evaluates them against a set of security [rules](../规则语言/规则列表宏基础.md#rules) to detect abnormal behavior. By default, Falco is pre-configured to consume events from the Linux Kernel. This default installation scenario will add Falco to all nodes in your cluster using a [DaemonSet](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/). This scenario requires Falco to be privileged, and depending on the kernel version installed on the node, a [driver](../事件源/内核事件与驱动选择.md) will be installed on the node.

For other installation scenarios, such as consuming cloud events or other data sources using plugins, please refer to the [Plugins](https://falco.org/docs/concepts/plugins/) section.

A well-established method to deploy Falco on a Kubernetes cluster is to use the provided Helm chart. The official Falco charts repository is hosted at:

- [https://falcosecurity.github.io/charts](https://falcosecurity.github.io/charts)

If needed, you can consult the [Installing Helm](https://helm.sh/docs/intro/install/) guide for information about how to download and install Helm. Before deploying Falco on Kubernetes, ensure you can access the targeted cluster running with Linux nodes, either x86_64 or ARM64. Also, you will need to have [kubectl](https://kubernetes.io/docs/tasks/tools/) and [helm](https://helm.sh/docs/intro/install/) installed and configured.

Alternatively, Falco can be installed in Kubernetes without Helm by providing manifest files and deploying them to your cluster. For details, see the [example here](https://github.com/falcosecurity/deploy-kubernetes/tree/main/kubernetes/falco/templates).

## Install

First, add the Helm repository:

```
helm repo add falcosecurity https://falcosecurity.github.io/charts
helm repo update
```





Then install Falco:

```
helm install --replace falco --namespace falco --create-namespace --set tty=true falcosecurity/falco
```





And check that the Falco pods are running:

```
kubectl get pods -n falco
```





Falco pod(s) might need a few seconds to start. Wait until they are ready:

```
kubectl wait pods --for=condition=Ready --all -n falco
```





## Configuration

When deploying Falco via Helm, you will use Helm values to pass the Falco configuration. For further details, see the [Falco Helm Chart documentation](https://github.com/falcosecurity/charts/tree/master/charts/falco#configuration).

## Upgrade

If you wish to upgrade Falco to a new version, you need to find the corresponding version in the [Falco Helm Chart repository](https://github.com/falcosecurity/charts/blob/master/charts/falco) (e.g., `4.8.1` is for Falco `0.38.2`) then run:

```
helm upgrade falco falcosecurity/falco -n falco --version 4.8.1
```





To avoid any possible disruption, before upgrading to a new version, consult the [Falco Helm chart Breaking Changes page](https://github.com/falcosecurity/charts/blob/master/charts/falco/BREAKING-CHANGES.md).

## Uninstall

If you wish to remove Falco from your cluster, you can simply run:

```
helm uninstall falco -n falco
```





Last modified Sep 16, 2026: [docs(setup): add the chart argument to the helm upgrade example (df4392a)](https://github.com/falcosecurity/falco-website/commit/df4392a6465147e53e2d6bc7c650899a6ea0d01b)

---

## 出处与保存说明（本库补写）

- 发布者：The Falco Authors。原文标题：Deploy on Kubernetes with Helm。
- 官方网页：https://falco.org/docs/setup/kubernetes/；[原始网页字节](../上游原件/网页/setup__kubernetes.html)。
- 页面所示文档站版本：v0.45（当前站点标签，不代表所有示例均适用于其他版本）。
- 页面 Last modified 所链接提交：`df4392a6465147e53e2d6bc7c650899a6ea0d01b`。这不是整站构建提交。
- [固定提交 Markdown 原件](../上游原件/源码/content/en/docs/setup/kubernetes.md)；原地址：https://raw.githubusercontent.com/falcosecurity/falco-website/df4392a6465147e53e2d6bc7c650899a6ea0d01b/content/en/docs/setup/kubernetes.md。
- 取得日期：2026-12-20（UTC）。许可：[CC BY 4.0](../LICENSE-CC-BY-4.0.txt)。
- 本文由官方网页正文转换为 Markdown；表格、代码和图件保留，已归档章节与图件改用相对链接；上游源码与网页原件未修改。网页包含生成字段或 Hugo 模板时，以本文和原始网页中的展开内容为准。
- 文中命令、配置、规则与结果均为上游说明；本轮未执行或探测。
