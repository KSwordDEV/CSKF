# Entra 联合域与 AD FS Hybrid Health Sigma 规则逐段拆解

对应归档原文（`SigmaHQ/sigma`，提交 `5ba74f214919cf937f1f1c37ea0044940913eca0`，DRL-1.1 许可）：
- [`../上游原文/sigma/azure_federation_modified.yml`](../上游原文/sigma/azure_federation_modified.yml)
- [`../上游原文/sigma/azure_aadhybridhealth_adfs_new_server.yml`](../上游原文/sigma/azure_aadhybridhealth_adfs_new_server.yml)
- [`../上游原文/sigma/azure_aadhybridhealth_adfs_service_delete.yml`](../上游原文/sigma/azure_aadhybridhealth_adfs_service_delete.yml)

## 1. `azure_federation_modified.yml`：监测联合域信任配置篡改
- **日志源与逻辑（L16–L22）**：`product: azure`、`service: auditlogs`，直接匹配 `ActivityDisplayName: Set federation settings on domain`。
- **安全意义**：一旦攻击者取得高权限云角色，将受管域改为联合域或替换现有联合域的令牌签名证书与签发方 URL，即可建立绕过密码与 MFA 的持久化后门。在成熟企业环境中，联合域设置变更频率极低（通常仅发生在证书例行轮换窗口），因此该规则信噪比极高，适合配置为高优先级实时告警。

## 2. `azure_aadhybridhealth_adfs_new_server.yml` 与 `azure_aadhybridhealth_adfs_service_delete.yml`
- **日志源与逻辑（均在 L19–L27）**：`product: azure`、`service: activitylogs`，分别监测 Azure Activity Log 中 `AdFederationService` 命名空间下的 `MICROSOFT.ADHYBRIDHEALTHSERVICE/SERVICES/SERVICEMEMBERS/ACTION`（新增或更新 AD FS 节点）与 `.../DELETE`（删除 AD FS 混合健康服务监控）。
- **安全意义**：前者用于捕获未授权接入的新 AD FS 实例，后者用于捕获攻击者试图通过删除 Hybrid Health 遥测服务来掩盖本地 AD FS 异常签发或故障的行为（防御规避）。两者应与本地 AD FS 服务器的 Windows Event Log（`AD FS/Admin`）联合关联，避免仅依赖单一云端或本地视角。
