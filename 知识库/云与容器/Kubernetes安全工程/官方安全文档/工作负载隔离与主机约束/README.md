# 工作负载隔离与主机约束

围绕安全上下文、内核限制、运行时隔离和资源耗尽防护选材。预留资源、命名空间最小最大约束只作为租户和节点的可用性防护前置，不扩成调度或 Linux 百科。HostProcess 与不安全 sysctl 含高权限配置，只用于理解可信管理工作负载的边界。

[返回官方安全文档](../README.md)

本主题实收 12 个中文章节。以下入口逐章链接未经修改的上游正文、配套文件与出处。

- [为 Pod 或容器配置安全上下文](为 Pod 或容器配置安全上下文.md)
- [使用 AppArmor 限制容器对资源的访问](使用 AppArmor 限制容器对资源的访问.md)
- [使用 seccomp 限制容器的系统调用](使用 seccomp 限制容器的系统调用.md)
- [为 Pod 配置 user 名字空间](为 Pod 配置 user 名字空间.md)
- [用户命名空间](用户命名空间.md)
- [创建 Windows HostProcess Pod](创建 Windows HostProcess Pod.md)
- [在 Kubernetes 集群中使用 sysctl](在 Kubernetes 集群中使用 sysctl.md)
- [容器运行时类（Runtime Class）](容器运行时类（Runtime Class）.md)
- [为系统守护进程预留计算资源](为系统守护进程预留计算资源.md)
- [为命名空间配置 CPU 最小和最大约束](为命名空间配置 CPU 最小和最大约束.md)
- [配置命名空间的最小和最大内存约束](配置命名空间的最小和最大内存约束.md)
- [进程 ID 约束与预留](进程 ID 约束与预留.md)

本导航为本库补写；上游署名、版本与许可见各章入口末尾。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/)
- [为 Pod 或容器配置安全上下文.md](为%20Pod%20或容器配置安全上下文.md)
- [为 Pod 配置 user 名字空间.md](为%20Pod%20配置%20user%20名字空间.md)
- [为命名空间配置 CPU 最小和最大约束.md](为命名空间配置%20CPU%20最小和最大约束.md)
- [为系统守护进程预留计算资源.md](为系统守护进程预留计算资源.md)
- [使用 AppArmor 限制容器对资源的访问.md](使用%20AppArmor%20限制容器对资源的访问.md)
- [使用 seccomp 限制容器的系统调用.md](使用%20seccomp%20限制容器的系统调用.md)
- [创建 Windows HostProcess Pod.md](创建%20Windows%20HostProcess%20Pod.md)
- [在 Kubernetes 集群中使用 sysctl.md](在%20Kubernetes%20集群中使用%20sysctl.md)
- [容器运行时类（Runtime Class）.md](容器运行时类（Runtime%20Class）.md)
- [用户命名空间.md](用户命名空间.md)
- [进程 ID 约束与预留.md](进程%20ID%20约束与预留.md)
- [配置命名空间的最小和最大内存约束.md](配置命名空间的最小和最大内存约束.md)

<!-- kb-navigation:end -->
