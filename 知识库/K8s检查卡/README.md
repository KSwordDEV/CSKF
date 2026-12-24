# K8s检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「二十一、云与容器检测验证（对照 R-CLD2）」中 Kubernetes 侧的防守检查命令卡（`B-CLD2-07`、`B-K8S-01` 至 `B-K8S-05`）。每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态；占位符统一用 `<>`，示例值仅使用占位符或合成值，不含真实集群、节点、凭据或生产日志。云侧检查卡见 [云检查卡](../云检查卡/README.md)，Kubernetes 机制与基线资料见 [Kubernetes安全基线](../云与容器/Kubernetes安全基线/README.md) 与 [防守检查命令卡/Kubernetes.md](../云与容器/防守检查命令卡/Kubernetes.md)。

本批卡片证据状态均为「文档核对」：命令、字段与判据依据 Kubernetes 官方文档、kube-bench/审计日志文档、kubectl 参考与云厂商文档整理，未在真实集群执行，未采集真实审计日志、基线报告或工作负载配置。上线前需在目标集群版本、运行时与托管方式上复核。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-CLD2-07 | [审计日志.md](审计日志.md) | 检查 API server 审计级别与策略、关键动词/对象、匿名与失败请求识别 |
| B-K8S-01 | [基线复核.md](基线复核.md) | 复核 kube-bench 失败/警告项分类、例外登记与修复验证 |
| B-K8S-02 | [RBAC审计.md](RBAC审计.md) | 检查角色绑定、通配符与提权动词、ServiceAccount 令牌与匿名访问 |
| B-K8S-03 | [镜像与运行时.md](镜像与运行时.md) | 检查镜像签名与来源、漏洞扫描分级、特权容器与 capability 配置 |
| B-K8S-04 | [逃逸条件检查.md](逃逸条件检查.md) | 发现特权、hostPath、hostNetwork 与运行时 socket 挂载等逃逸前提 |
| B-K8S-05 | [工作负载检测.md](工作负载检测.md) | 识别异常 Pod 创建、exec 进入、Secrets 读取与节点操作事件 |

## 使用约定

- 所有命令为只读检查：不创建/修改/删除集群资源、RBAC、审计策略、准入 webhook、Namespace 标签或节点配置；不执行 `kubectl exec/port-forward`、不创建 Token/Secret、不读取 Secret `data`、不执行容器逃逸或基线修复。
- 占位符（如 `<NS>`、`<SA>`、`<POD_NAME>`、`<NODE>`、`<AUDIT_LOG_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`）按现场替换；审计事件唯一键使用 `auditID`（UUID），数值事件 ID 不适用。
- 主机、网络与通用云侧规则见 [Linux 防守检查命令卡](../Linux/防守检查命令卡/README.md)、[网络流量防守检查命令卡](../网络流量/防守检查命令卡/README.md) 与 [云检查卡/README.md](../云检查卡/README.md)；协作与证据状态规则见 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)。
