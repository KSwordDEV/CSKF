# SaaS 平台专项：Okta、Salesforce、Atlassian、Snowflake（R-AUDIT-44）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 113 行，覆盖 Okta、Salesforce、Atlassian、Snowflake 四类 SaaS 平台的管理员角色、SAML/SCIM/API 令牌、集成与工作流滥用、审计日志与租户隔离差异。官方文档归档见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**文档核对**。仅对照 2026-12-24 抓取的 Okta、Atlassian、Snowflake 官方文档页面与 Okta System Log 页面数据核对角色、令牌、SCIM/事件接口和字段；未登录任何 SaaS 租户、未调用真实 API、未执行集成/工作流滥用验证。Salesforce 官方帮助页由 JavaScript 渲染，未取得可静态阅读的正文，其条款在文中标「写卡时核对」。所有操作只在隔离测试租户或本地模拟环境中进行。

## 1. 机制与材料拆解

### 1.1 Okta：管理员角色、OAuth 授权服务器、SCIM 与 System Log

- **管理员角色**：[okta-administrator-roles.html](上游原文/okta-administrator-roles.html) 的管理员权限表列出 Super Admin、Org Admin、Group Admin、App Admin、Read-only Admin、Mobile Admin、Help Desk Admin、Report Admin、API Access Management Admin、Group Membership Admin、Access Requests Admin、Access Certifications Admin 等角色，并明确 `Super admins can perform all admin tasks for an org and have full management access.` 权限矩阵中 `API tokens` 是独立可授权对象，需要核对哪些角色可以查看/管理 API token（具体权限列以页面表格为准）。
- **OAuth 与 API 授权**：[okta-api-access-management.html](上游原文/okta-api-access-management.html) 将 OIDC（ID token，传递用户资料）与 OAuth 2.0（access token，保护 API）分开说明，并给出 API 授权步骤：`Create one or more custom authorization servers`、`Define scopes and claims`、`Create policies and rules to determine who can access your API resources`。滥用面在于自定义授权服务器、scope/claim 映射与 access policy 的宽松配置，以及长期 bearer token 被复制到外部工具。
- **SCIM 供应**：[okta-scim.html](上游原文/okta-scim.html) 说明 `SCIM, or the System for Cross-domain Identity Management specification, is an open standard designed to manage user identity information. SCIM provides a defined schema for representing users and groups, and a RESTful API to run CRUD operations on those user and group resources.` 页面列出的 Provisioning 用例包括自动创建下游应用账号、Group Push（创建/更新/删除）与 User import；SCIM 凭据、目标应用映射与 Group Push 规则是权限扩散与离职回收缺口的主要核对点。
- **审计日志**：[okta-system-log-api.html](上游原文/okta-system-log-api.html) 为 Redoc 页面壳，正文由脚本加载；同目录保存了页面数据 [okta-system-log-api-data.json](上游原文/okta-system-log-api-data.json)。页面数据给出 `GET /api/v1/logs`，要求 OAuth 2.0 scope `okta.logs.read`；字段说明包括 `eventType`（`The published event type. Event instances are categorized by action in the event type attribute.`）、`published`（`Timestamp when the event is published`）、`outcome`（`LogOutcome`）、`target` 与 `securityContext`，并提供 `since`/`until` 时间范围查询。

### 1.2 Atlassian：账号 API 令牌、Organization 用户管理与审计事件

- **API 令牌**：[atlassian-api-tokens.html](上游原文/atlassian-api-tokens.html) 说明 Atlassian 账号 API 令牌可用于脚本认证，且令牌带作用域（scopes）：文档示例以 Atlassian API 网关地址（`api.atlassian.com/ex/jira/{cloudId}`、`api.atlassian.com/ex/confluence/{cloudId}`）配合账号邮箱与 API 令牌认证（资料中以 `<ACCOUNT_EMAIL>`、`<API_TOKEN>` 占位，不写真实值）。有效期条款：`After December 15, 2024, we set new API tokens to expire in one year by default.`，创建时可设置 1 天至 1 年；撤销条款：`When you revoke a token it no longer works and we permanently remove it from your account.` 页面还提示令牌值不可恢复、需要安全保存。滥用核对关注未设置过期、作用域过宽、个人账号令牌被用于共享自动化或写入交流群/工单工具。
- **SCIM 用户供应**：[atlassian-scim-users.html](上游原文/atlassian-scim-users.html) 定义 User provisioning REST API 的 SCIM 字段（`displayName`、`emails`、`organization`、`title`、`timezone`、`department` 等）及 `GET/POST` 用户与 `PUT`、`PATCH`、`DEL` 操作；用于核对受管账号属性、目录同步来源、停用/删除流程是否覆盖所有站点。
- **Organization 用户与角色**：[atlassian-org-users.html](上游原文/atlassian-org-users.html) 列出管理员 API 操作：`POST Assign organization-level role`、`POST Grant user access`、`POST Revoke user access`、`POST Suspend user account`、`DELETE` 目录用户等，可对应组织级角色授予和访问回收的审计点。
- **审计事件**：[atlassian-organization-events.html](上游原文/atlassian-organization-events.html) 列出 Organizations REST API 的 `GET /v1/orgs/{orgId}/events`（Query audit log events）、`GET /v1/orgs/{orgId}/events-stream`（Poll audit log events）、`GET` 单个事件与 `Get list of event actions`；具体事件字段名与分页参数以页面/Swagger 为准（字段核对写卡时补齐）。

### 1.3 Snowflake：系统角色、RBAC 与权限边界

- **访问控制模型**：[snowflake-access-control-overview.html](上游原文/snowflake-access-control-overview.html) 说明 Snowflake 组合使用 DAC、RBAC 与 UBAC：`Each object has an owner, who can in turn grant access to that object`；`Access privileges are assigned to roles, which are in turn assigned to users`；仅在 `USE SECONDARY ROLE` 设为 `ALL` 时直接授予用户的权限才生效。角色层次与系统角色定义：
  - `ACCOUNTADMIN`：封装 `SYSADMIN` 与 `SECURITYADMIN`，`It is the top-level role in the system and should be granted only to a limited/controlled number of users in your account.`
  - `SECURITYADMIN`：被授予 `MANAGE GRANTS`，可修改包括撤销在内的任意授权，并创建、监控和管理用户与角色。
  - `USERADMIN`：被授予 `CREATE USER` 与 `CREATE ROLE`，专门管理用户和角色。
  - `SYSADMIN`：可创建仓库、数据库等对象，并可按推荐层次向自定义角色授予对象权限。
- **配置与 future grants**：[snowflake-access-control-configure.html](上游原文/snowflake-access-control-configure.html) 给出 `CREATE ROLE`、`GRANT ROLE ... TO USER` 与 `Assigning future grants on objects`：future grants 为某类型新对象预设初始权限，对象创建后自动授予指定角色；页面并建议对能修改/查看敏感数据的用户强制 MFA，特别是 `ACCOUNTADMIN`。
- **自定义角色隔离**：[snowflake-access-control-considerations.html](上游原文/snowflake-access-control-considerations.html) 强调 `When a custom role is first created, it exists in isolation.`，必须把角色授予使用者及管理该角色所建对象的角色；默认连 `ACCOUNTADMIN` 也不能直接修改/删除自定义角色创建的对象，需把自定义角色沿角色层次授予 `SYSADMIN` 或 `ACCOUNTADMIN`。权限最小集合示例为数据库 `USAGE`、schema `USAGE`、表 `SELECT`。

### 1.4 Salesforce 与租户隔离差异

- **Salesforce**：官方 `help.salesforce.com/s/articleView?...` 为 JavaScript 应用壳，`developer.salesforce.com` 返回 403，Security Guide PDF 约 4.85 MB 二进制未入库，因此**上游原文未取得**。正文只保留待核对清单，不虚构条款：管理员 Profile/Permission Set、Connected App/OAuth 授权范围、API 令牌/Session、Flow/Workflow 自动执行、Einstein/集成用户、Audit Trail/Event Monitoring 字段与租户隔离限制均标「写卡时核对」，以授权测试租户和官方 Security Guide 为准。
- **跨平台差异**：Okta 的授权边界在授权服务器/scope/policy 与 System Log `eventType`；Atlassian 以账号级 API token + 组织级角色 + SCIM 动词/Org events 为主；Snowflake 以角色层次、对象所有权与 `MANAGE GRANTS`/future grants 为主；Salesforce 需要额外核对 Profile 与 Permission Set 叠加以及 Flow 的运行身份。租户隔离不能只凭前端可见性判断，应分别核对身份提供方（IdP）会话、SCIM 目录归属、API 令牌绑定主体、审计日志覆盖范围和跨租户集成凭据。

### 1.5 租户隔离与身份联合核对面

- **SAML/OIDC 登录**：核对 IdP 侧应用分配、NameID/属性映射、单点登录强制策略、第三方/访客账号与本地绕过例外；Okta 的 API Access Management 文档分别说明 ID token 与 access token 的用途，不能把两者混同。
- **SCIM 生命周期**：核对入职创建、属性更新、离职停用/删除与 Group Push 是否覆盖所有站点/工作区；注意 SCIM 失败重试与人工补录会造成「目录已删、应用仍有账号」的残留。
- **API 令牌与集成主体**：核对令牌所有者是个人还是服务账号、作用域/过期时间、上次使用时间、轮换与撤销记录；共享服务账号与未轮换令牌会削弱审计归因。
- **租户边界**：分别核对主租户与外部协作者/访客、跨租户 Domain、信任关系、共享对象与导出/下载链接；平台前端是否显示某对象不代表 API 或集成通道不可访问。
- **管理面隔离**：审计查询、SCIM 接管、授权服务器管理与日常业务用户应分权；平台管理员角色与 IdP 超级管理员不应长期绑定同一自然人。

### 1.6 集成与工作流滥用核对

| 平台 | 重点核对对象 | 滥用迹象（测试租户观察） |
| --- | --- | --- |
| Okta | 自定义授权服务器、scope/claim、access policy、Workflow、SCIM 应用与 API token | 宽松 policy、过长 token 生命周期、非预期客户端/重定向 URI、异常授权服务器变更 |
| Atlassian | 账号 API token（作用域/过期）、Organization 角色、组织事件流、SCIM 供应 | 个人账号 token 用于共享自动化、组织级角色扩张、事件轮询中断或轮询凭据权限过大 |
| Snowflake | `ACCOUNTADMIN`/`SECURITYADMIN` 成员、自定义角色层次、future grants、集成与任务 | 角色授予绕开 `SYSADMIN` 层次、future grants 过宽、共享/复制/外部函数集成新增 |
| Salesforce | Connected App、OAuth scope、Flow/Workflow、Profile/Permission Set、Audit Trail | 「写卡时核对」：当前未取得官方原文，不在资料中给出未验证的字段或命令 |

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 管理员角色/权限提升 | Okta System Log `eventType`、`actor`、`target`、`outcome`、`published`（字段名以 System Log 页面数据为准）；Atlassian Org events 的角色授予/撤销/暂停事件；Snowflake 角色授予与 `ACCOUNTADMIN` 成员变化 | 入职/离职自动化、IdP 同步、灾备管理员操作会定期变更角色；需按变更单和 actor 基线排除 | T1098.003（Additional Cloud Roles） |
| API 令牌/客户端凭据创建与使用 | 平台审计中的 token/credential 创建、删除、使用事件；Okta 应用/授权服务器变更；Atlassian API token 过期与撤销状态；Snowflake 密钥对（key-pair）/OAuth 集成（具体字段写卡时核对） | 自动化脚本、监控探针、SIEM 采集会持续使用服务账号令牌；区分预期 IP/UA 与来源 | T1098.001（Additional Cloud Credentials）、T1528（Steal Application Access Token） |
| SCIM 目录同步与集成写入 | Okta/Atlassian SCIM 的 `POST/PUT/PATCH/DELETE` 用户与组操作、Group Push 结果、同步失败记录 | HR/IT 自动化同步与批处理会高频调用；需按集成应用与源目录白名单收敛 | T1078.004（Cloud Accounts） |
| 授权服务器/应用集成变更 | 自定义 authorization server、scope/claim/policy 变更；Atlassian 应用连接/工作区策略；Snowflake 集成与 `MANAGE GRANTS` 事件 | 平台升级、正常应用上线会新增 scope/集成；需比对变更窗口与审批 | 写卡时核对 |
| 审计日志停用/采样缺口 | System Log `outcome` 中的拒绝/失败；Atlassian Org events 轮询中断；Snowflake 登录/对象访问审计缺失 | 日志采集器故障、计划维护、保留期到期会制造正常缺口 | 写卡时核对 |
| 批量数据读取/外传 | 云存储/导出 API、查询历史、下载/共享链接事件；结合 SaaS 审计与出口代理日志 | 正常报表订阅、备份任务、数据工程批量导出会产生同类读取 | T1567.002（Exfiltration to Cloud Storage） |

核对清单（全部在隔离测试租户或本地模拟端点执行，不写真实凭据与真实租户地址）：

- [ ] 先固定每个平台的角色清单、管理员成员、SCIM 连接、OAuth 应用/授权服务器、API token 所有者与过期时间；输出只保留脱敏标识。
- [ ] 逐一验证角色分配、token 创建/撤销、SCIM 同步、事件查询是否在审计日志中留痕；记录字段名与保留期，不把「查询成功」当作「可追溯」。
- [ ] 核对审计查询凭据自身的最小权限（如 Okta `okta.logs.read`），避免用 `Super Admin` 长期轮询。
- [ ] 对 Salesforce 逐项补齐官方 Security Guide 条款与审计字段后再落卡；补齐前不给出可操作命令或结论。
- [ ] 所有示例主机只使用 `<TENANT_HOST>`、`<API_TOKEN>` 等占位符；测试日志与令牌不回写资料。

## 3. 来源与许可

- 来源项目/文档与固定版本（取得时间均为 2026-12-24）：
  - Okta 官方文档：管理员角色 <https://help.okta.com/en-us/content/topics/security/administrators-admin-comparison.htm>、API Access Management <https://developer.okta.com/docs/concepts/api-access-management/>、SCIM <https://developer.okta.com/docs/concepts/scim/>、System Log <https://developer.okta.com/docs/reference/api/system-log/> 及其页面数据；库内 [上游原文/](上游原文/README.md)。
  - Atlassian 官方文档：API tokens <https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/>、SCIM User provisioning <https://developer.atlassian.com/cloud/admin/user-provisioning/rest/api-group-users/>、Organizations Users <https://developer.atlassian.com/cloud/admin/organization/rest/api-group-users/>、Organizations Events <https://developer.atlassian.com/cloud/admin/organization/rest/api-group-events/>；库内 [上游原文/](上游原文/README.md)。
  - Snowflake 官方文档：Access control overview <https://docs.snowflake.com/en/user-guide/security-access-control-overview>、Configuring access control <https://docs.snowflake.com/en/user-guide/security-access-control-configure>、Access control considerations <https://docs.snowflake.com/en/user-guide/security-access-control-considerations>；库内 [上游原文/](上游原文/README.md)。
  - Salesforce 官方文档：<https://help.salesforce.com/s/articleView?id=sf.security_overview.htm&type=5> 与 Security Guide PDF 未取得可静态核对正文，原因见上；不作为已归档上游。
- 许可：Okta、Atlassian、Snowflake 页面为官方文档，版权归各自发布者；页面未声明开放许可（Atlassian 支持页页脚可见 CC BY 2.5 Australia 链接，未逐页确认），**独立归档，不并入自写 MIT 内容**，仅作离线核对与引用。本文中文补写为项目原创、采用 MIT 许可。
- 适用条件：仅对授权测试租户或本地模拟端点做只读核对；不提供真实租户凭据、真实令牌、真实域名或绕过租户隔离的操作步骤；未执行任何 SaaS API 调用。
- 证据状态：**文档核对**。
