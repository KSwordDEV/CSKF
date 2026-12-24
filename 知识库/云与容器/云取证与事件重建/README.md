# 云取证与事件重建

本文对应 `RED-HANDOFF.md` 的 R-AUDIT-42 行，范围包括 CloudTrail / Azure Activity Log / GCP Cloud Audit Logs 等控制面日志、资源删除与保留策略、跨账号与跨服务时间线重建以及证据缺口登记。全文只做取证字段与流程核对，示例账号、资源、日志桶与时间窗均使用 `<UPPER>` 占位符或文档网段，不给出针对第三方部署的日志清除或规避步骤。证据状态：**文档核对**（对照固定 commit 仓库原文与 2026-12-24 抓取的 AWS/GCP 官方文档页面核实字段与保留条件，未在本机接入真实云账号导出日志）。

## 1. 范围与上游原文

机制拆解基于以下库内原文副本，完整来源、commit/tag、许可、原始 URL 与校验值见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：

- [Azure RBAC 变更活动日志](上游原文/azure-docs/articles/role-based-access-control/change-history-report.md)、[角色分配告警](上游原文/azure-docs/articles/role-based-access-control/role-assignments-alert.md)、[RBAC 概述](上游原文/azure-docs/articles/role-based-access-control/overview.md)
- [ForensicArtifacts: cloud_services.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/cloud_services.yaml)、[kubernetes.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/kubernetes.yaml)、[docker.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/docker.yaml)
- 官方 HTML 快照：[AWS CloudTrail 用户指南](上游原文/官方文档/AWS-CloudTrail-用户指南.html)、[AWS 管理事件记录](上游原文/官方文档/AWS-CloudTrail-管理事件记录.html)、[GCP Cloud Audit Logs 概览](上游原文/官方文档/GCP-Cloud-Audit-Logs.html)、[GCP 数据访问日志配置](上游原文/官方文档/GCP-数据访问日志配置.html)

## 2. 机制与材料拆解

### 2.1 AWS CloudTrail：事件历史、跟踪与管理/数据事件

[AWS-CloudTrail-用户指南.html](上游原文/官方文档/AWS-CloudTrail-用户指南.html) 明确 Event history 提供「过去 90 天管理事件」的可查看、可搜索、可下载且不可变记录，按单一属性过滤；同一页面还提到可通过 AWS Organizations 对多账号启用跟踪，并可将已有 S3 桶中的 CloudTrail 日志导入 event data store。

[AWS-CloudTrail-管理事件记录.html](上游原文/官方文档/AWS-CloudTrail-管理事件记录.html) 给出默认行为：「By default, trails log all management events, log events from all event sources, and don't log data events」，并说明 AdvancedEventSelectors 可按读写类型拆分到不同 S3 桶。取证含义：默认配置下 S3 对象读写、Lambda 调用等数据事件不在跟踪中，重建数据面动作必须先核对选择器是否开启；事件历史 90 天窗口过期后，若没有长期跟踪与 S3 桶保留策略，早期控制面证据即不可恢复。

### 2.2 Azure Activity Log：RBAC 变更字段与 90 天窗口

[change-history-report.md](上游原文/azure-docs/articles/role-based-access-control/change-history-report.md) 第 15–24 行说明角色分配/定义变更写入 Azure Activity Log，门户可查看过去 90 天；被记录的操作为 Create role assignment、Delete role assignment、Create or update custom role definition、Delete custom role definition，事件类别为 `Administrative`。第 50–60 行给出关键字段：`authorization:action`（`Microsoft.Authorization/roleAssignments/write|delete`、`roleDefinitions/write|delete`）、`authorization:scope`、`caller`、`eventTimestamp`、`status:value`（`Started`/`Succeeded`/`Failed`）。

第 68–84 行给出 PowerShell 过滤示例：`Get-AzLog -StartTime (Get-Date).AddDays(-7) | Where-Object {$_.Authorization.Action -like 'Microsoft.Authorization/role*'}`。第 88–109 行示例输出还包含 `Properties.statusCode`、`Properties.serviceRequestId`、`Properties.eventCategory`、`Properties.entity`、`Properties.hierarchy` 以及 `Properties.requestbody` 中的 `PrincipalId`、`PrincipalType`、`RoleDefinitionId`、`Scope`。这些字段把「谁、在哪个范围、把什么角色授予了哪个主体」串联起来，是跨账号时间线的核心锚点。[role-assignments-alert.md](上游原文/azure-docs/articles/role-based-access-control/role-assignments-alert.md) 用于建立特权角色分配告警。

### 2.3 GCP Cloud Audit Logs：四类日志与默认关闭面

[GCP-Cloud-Audit-Logs.html](上游原文/官方文档/GCP-Cloud-Audit-Logs.html) 列出每个项目、文件夹与组织提供的四类审计日志：Admin Activity、Data Access、System Event、Policy Denied，并注明 Cloud Audit Logs 写入的日志条目不可变；只读访问 Admin Activity、Policy Denied、System Event 需要 `roles/logging.viewer`。同一页面写明除 BigQuery 外 Data Access 审计日志默认关闭，因为数据量很大。

[GCP-数据访问日志配置.html](上游原文/官方文档/GCP-数据访问日志配置.html) 按权限类型拆分：`ADMIN_READ` 读取配置/元数据，`DATA_READ` 读取用户数据，`DATA_WRITE` 写入用户数据；与写元数据/配置相关的调用产生 Admin Activity 日志，默认开启且不可关闭，而 Data Access 默认关闭，需显式在控制台或通过 API 启用，并默认存入 `_Default` 日志桶。取证含义：若未提前开启 `DATA_READ`/`DATA_WRITE`，对象读取与下载类动作在审计面形成结构性缺口，不能用「无日志」推断「未发生访问」。

### 2.4 主机与容器侧取证补充

ForensicArtifacts 以 YAML 定义采集源路径与类型：[cloud_services.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/cloud_services.yaml) 中的 `CloudStorageClients`、`DropboxClient`、`GoogleDriveClient`、`SkyDriveClient`；[kubernetes.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/kubernetes.yaml) 中的 `KubernetesCertificates`、`KubernetesClusterDatabase`、`KubernetesKubelet`、`KubernetesKubeletPodLogs`、`KubernetesLogs`；[docker.yaml](上游原文/forensicartifacts-artifacts/artifacts/data/docker.yaml) 中的 `DockerContainerConfig`、`DockerRootDirectory`、`GKEDockerContainerLogs`。当控制面日志缺少数据面细节时，这些定义可作为补充采集清单，但须在授权隔离环境按现场路径核对。

### 2.4 保留窗口与证据缺口总览

| 日志源 | 原文明确的默认窗口/开关 | 未覆盖时的直接后果 |
| --- | --- | --- |
| AWS CloudTrail Event history | 过去 90 天管理事件，不可变、可搜索下载 | 超过 90 天且无跟踪归档时，早期控制面事件不可查 |
| AWS CloudTrail trails | 默认记录全部管理事件与全部事件源，不记录数据事件 | 对象读写、函数执行等数据面动作缺失，需核对 `AdvancedEventSelectors` |
| Azure Activity Log | 门户可查看过去 90 天；RBAC 变更属 `Administrative` 类别 | 超过 90 天须依赖诊断设置导出到存储/Log Analytics |
| GCP Admin Activity / System Event / Policy Denied | 随项目/文件夹/组织提供，只读需 `roles/logging.viewer` | 权限不足时只能看到部分审计类别 |
| GCP Data Access | 除部分 BigQuery 服务外默认关闭，需显式启用 | `ADMIN_READ`/`DATA_READ`/`DATA_WRITE` 事件缺失，无法证明数据是否被读取 |

上述窗口来自固定 commit 与 2026-12-24 抓取的页面；云厂商可能调整默认保留期与新增事件类型，生产取证必须以现场审计配置与当版服务文档重新核对。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 审计配置被弱化 | CloudTrail `StopLogging`/`UpdateTrail`/`DeleteTrail`/`PutEventSelectors`；Azure `roleAssignments/delete` 与诊断设置变更；GCP sink/bucket 配置变更 | 例行配置整理会命中；核对变更主体、是否伴随资源删除与失败状态 |
| 角色/权限扩张 | Azure `authorization:action`、`Properties.requestbody.PrincipalId/RoleDefinitionId/Scope`；CloudTrail `AttachRolePolicy`/`CreateAccessKey`；GCP `SetIamPolicy` | IaC 发布产生同类事件；与变更单、主体白名单和 `statusCode` 联合判断 |
| 资源删除与保留策略变化 | 对象/快照/日志桶删除事件、S3 生命周期与对象锁变更、GCP 日志桶保留期与 sink 删除 | 计划内保留清理会命中；优先核对删除是否早于证据导出完成 |
| 数据面不可见 | CloudTrail 默认不含数据事件；GCP `DATA_READ`/`DATA_WRITE` 默认关闭；Azure 仅管理事件 | 必须显式登记「未启用/未导出」，不得写成「无异常活动」 |
| 跨账号/跨服务对齐 | `eventTime`/`eventTimestamp`/`timestamp`、`userIdentity`/`caller`/`principalEmail`、`sourceIPAddress`、`requestParameters`/`Properties.requestbody`、`serviceRequestId`/`requestID`、`entity`/`resourceName` | 跨云时钟漂移与 ID 格式不同；先统一 UTC 与 NTP 基线，再按主键关联 |

关联主键优先级：同一云内 `requestID`/`serviceRequestId` 或 `eventID` → 主体标识（`userIdentity`/`caller`/`principalEmail`）+ 五元组 + UTC 时间窗 → 跨云按 UTC 时间窗 + 主体别名/来源 IP 做弱关联并标注置信度。

ATT&CK 映射：已确认 `T1562.008`（Impair Defenses: Disable or Modify Cloud Logs，审计弱化）、`T1490`（Inhibit System Recovery，删除备份/保留策略破坏恢复）、`T1078.004`（Valid Accounts: Cloud Accounts，云主体滥用）。跨账号 pivoting 与具体服务数据事件滥用编号 **写卡时核对**，不凭猜测补 ID。

核对清单（仅自有测试账号与离线导出日志）：

1. 导出三云控制面日志前先记录 trails、selectors、diagnostic settings、log sinks 与日志桶保留期，形成采集前提清单。
2. 按第 3 节主键建立统一 UTC 时间线，标注时钟偏差与缺失主眼的区间。
3. 对角色分配、审计配置变更、资源删除三类事件单独成列，记录 `caller` 与 `status`。
4. 对未开启的数据事件与已过 90 天窗口的事件，逐条写入证据缺口表，避免以空结果作结论。
5. 将离线导出的日志副本与原始 SHA-256 一并归档，只读分析，不修改原件。

### 3.1 时间线重建片段（离线只读）

以下片段对自有测试账号导出的 Azure Activity Log JSON Lines 按 UTC 时间排序，输出角色分配相关事件的最小字段；不调用任何云 API，不打印完整请求体。

```bash
# 输入：<AUDIT_JSON> 为授权测试订阅离线导出的 Activity Log JSON Lines。
# 作用：按 eventTimestamp 排列 RBAC 变更事件，作为跨服务时间线的控制面锚点。
# 注意：只输出状态、主体、动作与范围，不输出 Properties.requestbody 全文。
jq -rs '
  map(select(.authorization.action | startswith("Microsoft.Authorization/role"))) |
  sort_by(.eventTimestamp) |
  map({
    ts: .eventTimestamp,
    caller: .caller,
    action: .authorization.action,
    scope: .authorization.scope,
    status: .status.value,
    request_id: .properties.serviceRequestId
  })
' <AUDIT_JSON>
```

条件：三云日志须先统一到 UTC 并按 NTP 校准；跨账号关联时把 `caller`/`principalEmail`/`userIdentity` 别名映射写进临时映射表，映射结果随案卷归档而非写入规则。
检测/噪声：正常 IaC 部署在短时间内产生多条 `roleAssignments/write`，需以部署主体白名单区分；`Failed` 状态不代表未发生后续成功重试，须连读相邻时间窗。

### 3.2 证据缺口登记模板

| 缺口编号 | 缺失数据源 | 时间窗口 | 影响的问题 | 补偿材料与置信度 |
| --- | --- | --- | --- | --- |
| `<GAP_ID>` | `<LOG_SOURCE>` | `<START_UTC>`–`<END_UTC>` | `<QUESTION>` | `<COMPENSATING_SOURCE>` / `<CONFIDENCE>` |

每条缺口必须写明缺失原因（未启用、已过保留期、权限不足、导出失败或采集丢包），不得以「查询返回空」替代「确认无活动」。

## 4. 来源与许可

- 来源：`MicrosoftDocs/azure-docs`（Microsoft）、`forensicartifacts/artifacts`（ForensicArtifacts 社区）、AWS CloudTrail User Guide（Amazon Web Services）、Google Cloud Logging / Cloud Audit Logs 文档（Google），原始 URL、commit 与页面标题见 [上游原文/README.md](上游原文/README.md)；库内相对链接见第 1 节。
- 取得时间：2026-12-24；许可：Azure Docs 为 CC BY 4.0，ForensicArtifacts 为 Apache-2.0，AWS/GCP 页面按页面标注许可（原文独立归档，不并入自写 MIT 内容）；正文为库内补写（MIT）。
- 适用条件：用于授权自有测试账号的取证流程与字段核对；证据状态为 `文档核对`，未连接真实云账号、未导出真实审计日志、未验证真实误报率。保留天数以各原文固定版本/抓取页面为准，生产环境须按当前服务条款复核。
