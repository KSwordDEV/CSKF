# 为 Linux 容器显式声明受限安全上下文

以下是 Pod spec 的完整字段片段，可放入已审查的 Pod 或 Deployment 的 spec.template.spec。镜像由实验环境预装；输入镜像须能以 UID 10001 运行且无需写根文件系统。

```yaml
# Linux 节点，Kubernetes 1.25+；seccompProfile 在 Pod 层给容器默认值。
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  seccompProfile:
    type: RuntimeDefault
containers:
  - name: app
    image: kb-lab-app:1
    imagePullPolicy: Never  # 只使用节点上预装镜像，避免示例隐式下载。
    securityContext:
      # 该开关默认通常为 true；显式 false 设置 no_new_privs。
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
```

需要写临时文件的应用应另配有容量约束、挂载位置明确的可写卷。RuntimeDefault 的过滤规则由容器运行时提供；它与只读根文件系统分别限制系统调用和根挂载写入。部署前应以应用启动及功能检查确认兼容性。

官方依据：[Configure a Security Context for a Pod or Container](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

配置用于 Kubernetes 1.25+ 的 Linux 节点，运行时须支持 seccomp，节点须预装 kb-lab-app:1 镜像。该 Pod spec 片段要求镜像支持 UID/GID 10001 和只读根挂载；当前仍是未部署的草稿。

满足镜像前提时，预期容器以非 root 用户、运行时默认 seccomp、无附加 capability 的只读根挂载启动。兼容性尚未实测。

## 本地参考原文

- [Kubernetes安全上下文：全文](../../参考资料/引用原文/Kubernetes安全上下文/原文正文.md)
