# 云与容器防守检查命令卡

本目录存放 [BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md) 第二节「防守检查命令卡：Linux、网络与云」中云与容器相关条目（B-CHK-40 至 B-CHK-42）的静态检查卡。每张卡给出只读、可复制的检查命令、预期输出样例、失败或空结果判据、对应事件与日志字段、来源与许可及证据状态；占位符统一用尖括号，示例仅用占位值、文档网段或合成值，不写真实账户、凭据或日志敏感数据。

本批卡片证据状态均为「文档核对」：命令、字段与判据对照官方文档与 CLI 参考整理，未在真实 Kubernetes 集群、AWS 账户、Azure 订阅或 GCP 项目执行，未采集实际输出。上线前需按目标版本、托管方式与权限配置复核命令支持、字段与输出差异。

## 卡片索引

| 编号 | 检查卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| B-CHK-40 | [Kubernetes.md](Kubernetes.md) | 上下文与 RBAC、cluster-admin/通配绑定、ServiceAccount 与令牌挂载、特权 Pod/hostPath、审计策略与审计日志、Events | 文档核对 |
| B-CHK-41 | [AWS.md](AWS.md) | IAM 用户/策略/角色信任、Access Analyzer、CloudTrail 配置与事件查询、GuardDuty、S3 日志桶配置检查 | 文档核对 |
| B-CHK-42 | [Azure与GCP.md](Azure与GCP.md) | Azure 角色分配、活动日志、诊断设置、Entra 登录/审核日志、Policy 合规；GCP IAM、服务账号密钥、组织政策、Logging Sink 与审计日志 | 文档核对 |
| B-CHK-43 | [构建环境.md](构建环境.md) | 供应链与构建环境：GitHub Actions/GCM 令牌权限与策略、Runner 组与自托管隔离、依赖锁文件哈希完整性、制品签名与 SLSA 来源证明核验 | 文档核对 |
| B-AUDIT-17 | [IAM提权与信任链检测.md](IAM提权与信任链检测.md) | 云 IAM 角色信任策略与权限扩散面、策略模拟、STS/AssumeRole 与跨账号访问检测方向 | 文档核对 |
| B-AUDIT-18 | [云日志减弱检测.md](云日志减弱检测.md) | StopLogging/DeleteTrail、诊断设置与 Sink 删除、投递状态与静默窗口判据及告警方向 | 文档核对 |
| B-AUDIT-28 | [K8s控制面审计.md](K8s控制面审计.md) | etcd、kubelet、Dashboard 与 API 审计日志字段、控制面异常事件规则与基线 | 文档核对 |

## 使用约定

- 所有命令为只读检查；不创建/修改/删除集群资源、RBAC、IAM、Trail、Detector、诊断设置、日志 Sink 或组织政策，不读取 Secret 内容/对象数据，不生成或下载密钥；按授权范围执行，原始输出不写入正式文档。
- 占位符（如 `<PROFILE>`、`<ACCOUNT_ID>`、`<REGION>`、`<SUBSCRIPTION_ID>`、`<PROJECT_ID>`、`<NS>`、`<SA>`、`<BUCKET>`、`<DETECTOR_ID>`）按现场替换；云凭据通过既有配置/会话提供。
- 主机与网络侧检查见 `知识库/Linux/防守检查命令卡/` 与 `知识库/网络流量/防守检查命令卡/`；通用协作与证据状态规则见 [BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md)。
