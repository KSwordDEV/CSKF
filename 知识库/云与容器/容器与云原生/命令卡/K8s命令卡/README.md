# K8s 命令卡

本目录收录 R-CLD2-11..15 的 Kubernetes 基线检查、安全扫描、权限验证、镜像检查与逃逸条件命令卡。卡内命令使用占位符，不包含真实集群地址、令牌或运行记录；每张卡在卡头注明证据状态，未在本地模拟端点实测的分支在“来源与许可”中说明。

## 索引

| 编号 | 命令卡 | 工具与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-CLD2-11 | [基线工具.md](基线工具.md) | kube-bench、kube-hunter：节点 CIS 基线与 K8s 组件暴露面扫描 | 靶场实测 |
| R-CLD2-12 | [安全检查工具.md](安全检查工具.md) | kubescape、Trivy k8s、rbac-police：清单配置、Secret、RBAC 与权限组合检查 | 靶场实测 |
| R-CLD2-13 | [权限验证.md](权限验证.md) | kubectl：当前身份、`can-i` 权限枚举、`--as` 身份模拟与 ServiceAccount 令牌 | 靶场实测 |
| R-CLD2-14 | [镜像检查.md](镜像检查.md) | Docker、tar：镜像元数据、构建历史、层与离线镜像 tar 检查 | 靶场实测 |
| R-CLD2-15 | [逃逸条件.md](逃逸条件.md) | kubectl、Pod 内只读检查：特权、capability、hostPath、宿主命名空间与 socket 挂载 | 靶场实测 |
| R-KALI-212 | [kubelet与etcd高价值端点.md](kubelet与etcd高价值端点.md) | kubelet 10250 `/pods`/`/metrics`/`/containerLogs`/`/run` 与 etcd 2379 `get --prefix`/`snapshot save` | 文档核对 |

## 判读要点

- kube-bench 需要可用的 `cfg/` 配置目录，切换到包含 `cfg` 的工作目录并使用 `--config-dir`；配置不完整时会报 `version_mapping` 缺失。kube-hunter `--remote`/`--active` 只在授权范围使用。
- kubescape 在离线或镜像无签名环境可能因 `C-0237` 控制项卡住，可使用 `--exclude-controls C-0237` 或调整超时；Trivy `k8s` 首次运行需预置检查库/漏洞库；rbac-police 需配套 `lib/` 策略库，本地若二进制段错误应重新取得发布包或自行构建。
- kubectl `--as` 依赖调用者的 `impersonate` 权限；`create token` 依赖 `serviceaccounts/token` create 权限且不支持 `--dry-run`。`auth can-i` 只检查授权，不读取对象内容。
- 镜像检查中 `Config.User` 为空通常代表 root 默认用户；`Config.Env` 与镜像层可能包含硬编码密钥，提取结果不要写入仓库或工单。
- 逃逸条件卡只做配置与可见性检查；实际容器逃逸机制、默认能力差异和 Docker socket 利用细节与 R-LNX-02 命令卡对照，且只在隔离靶场执行验证。
- kubelet 10250 的匿名访问与授权模式取决于启动参数；`/run` 会执行容器命令，etcd `snapshot save` 会留下全量键值快照，二者只应在明确授权、限定范围并准备清理的靶场使用。

## 相关目录

- 上级：[云与容器](../../../README.md)、[云工具命令卡](../../../云SaaS红队/命令卡/云工具命令卡/README.md)
- 机制与检测：[Kubernetes 攻击面](../../Kubernetes攻击面/README.md)、[容器逃逸](../../容器逃逸/README.md)、[runc 容器配置与隔离边界](../../runc容器配置与隔离边界/README.md)、[Kubernetes 攻击面检测映射](../../Kubernetes攻击面/检测映射.md)、[容器逃逸检测映射](../../容器逃逸/检测映射.md)
- Linux 场景卡：[Linux 容器命令卡](../../../../Linux/Linux攻击面/命令卡/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；各命令依据对应工具在本地隔离模拟端点、离线清单或帮助输出上的核对结果整理，具体证据状态与上游许可见各卡末尾“来源与许可”。

<!-- kb-navigation:start -->

- [kubelet与etcd高价值端点.md](kubelet与etcd高价值端点.md)
- [基线工具.md](基线工具.md)
- [安全检查工具.md](安全检查工具.md)
- [权限验证.md](权限验证.md)
- [逃逸条件.md](逃逸条件.md)
- [镜像检查.md](镜像检查.md)

<!-- kb-navigation:end -->
