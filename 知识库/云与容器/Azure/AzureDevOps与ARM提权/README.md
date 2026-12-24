# Azure DevOps、ARM/Bicep 与托管身份提权

本文对应 `RED-HANDOFF.md` 的 R-AUDIT-39 行，范围限定为 Azure DevOps 服务连接与代理池权限、流水线变量与资源授权绕过、ARM/Bicep 模板与角色分配、托管身份滥用及其审计观测。全文只做机制拆解与防御核对，示例凭据、租户、主体和范围均使用 `<UPPER>` 占位符，不针对真实第三方租户给出操作步骤。证据状态：**静态摘录**（对照固定 commit 的源码与官方 Markdown 文档逐条摘录，未在本机连接 Azure 租户执行）。

## 1. 范围与上游原文

机制拆解基于以下库内原文副本，完整来源、commit、许可与校验值见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：

- [azure-devops-cli-extension](上游原文/azure-devops-cli-extension/azure-devops/azext_devops/dev/team/service_endpoint.py)、[pipeline_variables.py](上游原文/azure-devops-cli-extension/azure-devops/azext_devops/dev/pipelines/pipeline_variables.py)、[agent_pool_queue.py](上游原文/azure-devops-cli-extension/azure-devops/azext_devops/dev/pipelines/agent_pool_queue.py)、[pipeline_utils.py](上游原文/azure-devops-cli-extension/azure-devops/azext_devops/dev/pipelines/pipeline_utils.py)
- [azure-pipelines-agent](上游原文/azure-pipelines-agent/src/Agent.Sdk/SecretMasking/OssSecretMasker.cs)、[Variables.cs](上游原文/azure-pipelines-agent/src/Agent.Worker/Variables.cs)
- [bicep 语法](上游原文/bicep/docs/grammar.md)、[参数文件语法](上游原文/bicep/docs/params-file-grammar.md)
- [Azure RBAC Bicep 快速入门](上游原文/azure-docs/articles/role-based-access-control/quickstart-role-assignments-bicep.md)、[RBAC 变更活动日志](上游原文/azure-docs/articles/role-based-access-control/change-history-report.md)、[角色分配告警](上游原文/azure-docs/articles/role-based-access-control/role-assignments-alert.md)

## 2. 机制与材料拆解

### 2.1 服务连接：凭据形态与全项目授权

`azext_devops/dev/team/service_endpoint.py` 的 `ServiceEndpointAuthorized.__init__`（第 30–52 行）把 `administratorsGroup`、`readersGroup`、`isShared`、`owner`、`authorization` 一并列为端点对象的可见属性；判断一个服务连接能否被其他流水线使用，不能只看 `name` 和 `type`。

`create_azurerm_service_endpoint`（第 94–153 行）构造 `EndpointAuthorization(parameters={'tenantid': ..., 'serviceprincipalid': ...}, scheme=SERVICE_ENDPOINT_AUTHORIZATION_SERVICE_PRINCIPAL)`，按是否提供证书路径分两条分支：无证书时读取环境变量 `AZURE_DEVOPS_EXT_AZURE_RM_SERVICE_PRINCIPAL_KEY`，写入 `authenticationType='spnKey'` 与 `serviceprincipalkey`；有证书时读取 `.pem` 文件并写入 `authenticationType='spnCertificate'` 与 `servicePrincipalCertificate`。`service_endpoint_data` 含 `subscriptionId`、`subscriptionName`、`environment='AzureCloud'`、`creationMode='Manual'`，端点 `url` 为 `https://management.azure.com/`。`create_github_service_endpoint`（第 156–184 行）则把 `AZ_DEVOPS_GITHUB_PAT_ENVKEY` 环境变量中的 token 放入 `EndpointAuthorization.parameters['accessToken']`，scheme 为 PAT。

`create_service_endpoint`（第 187–205 行）直接从本地 JSON 配置文件加载完整请求体交给 `client.create_service_endpoint`，因此导入的端点可能携带任意 `authorization` 字段和 ACL 组设置。

`update_service_endpoint(enable_for_all=...)`（第 291–312 行）是「允许所有流水线访问」控制的 API 侧入口，调用 `pipeline_utils.set_authorize_resource(authorized=enable_for_all, res_type='endpoint')`，后者构造 `DefinitionResourceReference(authorized=authorized, ...)` 并调用 `client.authorize_project_resources(...)`。一旦资源被设置为 `authorized=True`，新建流水线默认不再触发该服务连接的首次授权审批；这是审批绕过面而非漏洞，审计时应把该布尔值变化视为关键事件。

同文件 `migrate_external_federated_credential(azdo_subject, tenant_id)`（第 208–288 行）显示服务连接从静态密钥向联合凭据（工作负载身份联合）迁移的路径：按 `sc://<organization>/<project>/<serviceConnectionName>` 解析主体，使用 `az login` 的 Entra Bearer token 调用 `_apis/public/serviceendpoint/externalfederatedcredentialmigration?api-version=7.2-preview.1`。审计时需同时关注静态 SPN 密钥端点和已启用联合凭据的端点，不能假设迁移已完成。

### 2.2 代理池与流水线变量

`agent_pool_queue.py` 的 `list_pools`、`show_pool`、`list_agents`、`list_queues`（第 14–111 行）均通过 `get_new_task_agent_client` 读取 `action_filter`，用于筛选调用者具备 `use` 或 `manage` 权限的池/队列；`list_agents` 的 `include_capabilities`、`include_assigned_request` 与 `demands` 参数会暴露代理能力标签与当前任务归属，可用于判断是否存在自托管代理、共享池或高权限构建节点。

`pipeline_variables.py` 的 `pipeline_variable_add`（第 18–71 行）把 `allow_override`（是否允许队列时覆盖）与 `is_secret` 一起写入 `BuildDefinitionVariable`，再调用 `pipeline_client.update_definition`。非 secret 变量未提供 `--value` 时默认设为空串；secret 变量未提供 `--value` 时经 `_get_value_from_env_or_stdin` 从 `AZURE_DEVOPS_EXT_PIPELINE_VAR_<NAME>` 或标准输入读取。`pipeline_variable_update`（第 74–120 行）支持用 `--prompt-value` 改密。变量覆盖风险集中在两处：`allow_override=True` 的非 secret 变量可被队列时输入改写；`is_secret=False` 的变量会出现在 URL/日志可见面。

`azure-pipelines-agent` 侧 `OssSecretMasker.cs` 的 `OssSecretMasker` 构造函数以 `generateCorrelatingIds: true`、`defaultRegexRedactionToken: "***"` 初始化底层 `SecretMasker`；`AddRegex`（第 35–51 行）注明来自 `AgentJobRequestMessage.MaskHints` 的正则由服务端下发，`AddValue`（第 53–56 行）注册字面量，`MaskSecrets`（第 70–80 行）在读锁内脱敏。`Variables.cs` 用 `.Where(x => !x.Secret)` / `.Where(x => x.Secret)` 分流变量并接入 `_hostContext.SecretMasker`。脱敏依赖服务端注册掩码，未标为 secret 的变量或先于注册时机输出的字节不会被掩码覆盖。

### 2.3 ARM/Bicep 模板与角色分配

[bicep 语法](上游原文/bicep/docs/grammar.md) 定义 `param`、`var`、`resource`、`module`、`output` 等顶层声明与 `scope`/`existing` 等资源属性；[params 文件语法](上游原文/bicep/docs/params-file-grammar.md) 定义 `$schema` 与 `parameters` 键值。模板风险不来自语法本身，而来自声明式地把 `Microsoft.Authorization/roleAssignments` 与宽权限角色写进可重复部署的产物。

[quickstart-role-assignments-bicep.md](上游原文/azure-docs/articles/role-based-access-control/quickstart-role-assignments-bicep.md) 第 23–27 行给出分配角色的两个前提权限 `Microsoft.Authorization/roleAssignments/write` 与 `.../delete`，并明确角色分配三要素为 security principal、role definition、scope；第 33–37 行对应的资源类型为 `Microsoft.Authorization/roleAssignments`；第 46–49 行用 `az deployment group create ... --parameters roleDefinitionID=<ROLE_DEFINITION_ID> principalId=<PRINCIPAL_ID>` 部署。审计关注点：模板中的 `principalId` 是否指向预期主体、`roleDefinitionID` 是否为过宽内置/自定义角色、`scope` 是否从资源组扩大到订阅或管理组、部署主体是否同时具备写与删权限。

### 2.4 托管身份与日志面

托管身份的凭据不落盘为静态密钥，而是由控制面签发用于访问 Azure 资源的令牌；因此「服务连接密钥泄露」类检测无法覆盖托管身份滥用，需要转向资源侧的控制面与数据面日志关联。[change-history-report.md](上游原文/azure-docs/articles/role-based-access-control/change-history-report.md) 第 15–24、50–60 行说明角色分配/角色定义变更写入 Azure Activity Log，可在门户查询过去 90 天，关键字段为 `authorization:action`（`Microsoft.Authorization/roleAssignments/write|delete`、`roleDefinitions/write|delete`）、`authorization:scope`、`caller`、`eventTimestamp`、`status:value`（`Started`/`Succeeded`/`Failed`）。[role-assignments-alert.md](上游原文/azure-docs/articles/role-based-access-control/role-assignments-alert.md) 给出对特权角色分配建立告警的方向。

### 2.5 核对前提与版本边界

- 服务连接与代理池字段来自 `azure-devops-cli-extension` 固定 commit 的 `devops_sdk/v5_0` 调用；组织级 REST API 版本（如 `7.2-preview.1`）随服务更新变化，核对时应以租户实际返回的 `api-version` 为准。
- `OssSecretMasker.cs` 只描述自托管代理的开源掩码实现；微软托管代理与服务端任务运行时的掩码注册时机可能不同，不能把自托管代理行为外推到托管池。
- Bicep 语法文档与 Azure RBAC 快速入门分别固定在不同 commit；`Microsoft.Authorization/roleAssignments` 的 `principalType`、`condition`/`conditionVersion` 等字段是否出现取决于订阅策略与 API 版本，核对模板时逐项对照部署历史而不是只看模板文本。
- 托管身份本身不产生静态密钥，因此第 3 节把它放在资源侧数据面日志与角色分配变更的关联项中；只有控制面日志时须明确标注「无法判断令牌实际使用范围」。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 服务连接授权面放宽 | DevOps 审计 `DefinitionResourceReference.authorized`、`authorize_project_resources` 调用、`ServiceEndpoint.isShared`、`administratorsGroup`/`readersGroup` | 正常 CI 初始化也会授权资源；须与审批策略变更和新建流水线时间窗关联 |
| 端点凭据形态变更 | `EndpointAuthorization.scheme`、`parameters.authenticationType`（`spnKey`/`spnCertificate`/联合凭据）、`externalfederatedcredentialmigration` 调用 | 计划内密钥轮换与迁移会命中；核对操作者身份与变更单 |
| 代理池权限与自托管节点 | `get_agent_pools`/`get_agents` 的 `action_filter`、`include_capabilities`、`pool_type`、`demands` | 只读列举不等于提权；重点核对自托管池的 `manage` 权限授予与任务归属 |
| 流水线变量覆写 | `BuildDefinitionVariable.allow_override`、`is_secret`、`update_definition` 变更记录 | 队列时合法参数传入会命中；只把 `allow_override` 与非 secret 敏感名组合列为复核项 |
| ARM/Bicep 角色分配 | Activity Log `authorization:action`、`authorization:scope`、`caller`、`status:value`；部署历史中的 `roleDefinitionID`/`principalId`/`scope` | IaC 例行部署产生同类事件；用部署主体白名单 + 角色定义基线降噪 |
| 托管身份异常资源访问 | 资源侧数据面日志中的托管身份主体、访问时间、来源 IP、目标操作；与角色分配变更时间线对齐 | 应用正常调用同样是托管身份请求；缺少数据面日志时只能给出控制面变更线索 |

ATT&CK 映射：已确认可回填 `T1078.004`（Valid Accounts: Cloud Accounts，云账号凭据/令牌滥用）、`T1098.001`（Additional Cloud Credentials，新增服务主体/端点凭据）、`T1098.003`（Additional Cloud Roles，角色分配扩张）、`T1552.005`（Cloud Instance Metadata API，托管身份令牌端点读取面）。服务连接审批绕过与代理池横向移动的具体技术编号 **写卡时核对**，不凭猜测补 ID。

核对清单（仅隔离测试租户或自有订阅）：

1. 列出全部服务连接并核对 `type`、`isShared`、授权组、`authenticationType`；标记 `enable_for_all` 打开的端点。
2. 核对自托管代理池的 `manage`/`use` 权限与代理能力标签，确认无跨项目共享高权限节点。
3. 抽查流水线变量 `allow_override` 与 `is_secret`，确认掩码注册发生在变量输出之前。
4. 导出 90 天 Activity Log 中的 `roleAssignments/*` 与 `roleDefinitions/*` 事件，按 `caller` + `authorization:scope` 聚类。
5. 对托管身份相关事件补齐资源侧数据面日志，记录无法取得日志造成的证据缺口。

### 3.1 只读核对片段（不执行写入）

以下片段只读取与比对本地导出的清单，不调用写接口、不输出任何凭据值；`<ORG_URL>`、`<PROJECT>`、`<AUDIT_JSON>` 为占位符。

```bash
# 输入：从授权测试租户只读导出的 Activity Log JSON Lines <AUDIT_JSON>。
# 作用：按操作者与作用范围统计 RBAC 角色分配变更，定位异常扩张的时间窗。
# 注意：只输出聚合字段，不打印 Properties.requestbody 中的完整主体信息。
jq -rs '
  map(select(.authorization.action | startswith("Microsoft.Authorization/roleAssignments/"))) |
  group_by([.caller, .authorization.scope])[] |
  {
    caller: .[0].caller,
    scope: .[0].authorization.scope,
    writes: (map(select(.status.value == "Succeeded")) | length),
    deletes: (map(select(.authorization.action | endswith("/delete"))) | length),
    first: (map(.eventTimestamp) | min),
    last: (map(.eventTimestamp) | max)
  }
' <AUDIT_JSON>
```

条件：`<AUDIT_JSON>` 来自自有测试订阅的 90 天窗口导出；若导出超过 90 天须由长期诊断设置或归档桶提供，不能以事件历史缺失替代。
检测/噪声：固定发布账号在部署窗口内的成批写入属正常；把 `deletes > 0`、非发布账号写入与订阅级 `authorization.scope` 组合列为复核项。

### 3.2 证据缺口登记

| 缺口场景 | 可验证结论 | 不可推断结论 |
| --- | --- | --- |
| 仅取得 DevOps 端点清单，无 Activity Log | 存在哪些服务连接与授权位 | 谁在何时放宽了授权、是否伴随角色分配 |
| 仅取得控制面 RBAC 变更，无资源数据面日志 | 角色被授予给哪个主体与范围 | 托管身份是否实际调用了敏感操作 |
| 掩码注册时间未知 | 变量 `is_secret` 与 `allow_override` 配置 | 日志中是否曾明文输出过 secret 变量值 |

## 4. 来源与许可

- 来源：`azure-devops-cli-extension`（Microsoft）、`azure-pipelines-agent`（Microsoft）、`bicep`（Microsoft）、`azure-docs`（Microsoft），原始地址与固定 commit 见 [上游原文/README.md](上游原文/README.md)；库内相对链接见第 1 节。
- 取得时间：2026-12-24；许可：前三者 MIT，Azure Docs 为 CC BY 4.0；原文与补写分开，原文按各自许可独立保留，不并入自写 MIT 内容。
- 适用条件：正文为库内补写（MIT），用于授权隔离测试租户的防御核对；证据状态为 `静态摘录`，未连接真实 Azure 租户、未执行任何模板部署或凭据调用。上游原文内部跨页链接未展开，版本差异以固定 commit 为准。
