# Entra ID 攻击链

本专题从防御评估视角拆解 Microsoft Entra ID（原 Azure AD）的三类常见攻击面：**ROPC 传统密码认证被用于口令喷洒/凭据验证**、**PIM（Privileged Identity Management）临时角色激活与审批流程被滥用**、**B2B 协作与跨租户访问信任配置被利用**。上游材料归档在 [上游原文/](上游原文/README.md)，包括 ROADtools、entra-docs 与 Sigma 规则。本文仅做公开文档与源码静态阅读，未连接真实租户、未运行认证或喷洒、未激活角色。

## 范围与阅读路径

- 身份认证层：ROPC `grant_type=password` 的客户端实现、租户/账户限制、登录日志中的体现与旧式认证协议。
- 权限层：PIM eligible 与 active 角色的差异、激活、审批、审批超时与非审批人管理权限；PIM API 采集字段。
- 信任边界层：B2B collaboration、B2B direct connect、入站/出站信任设置、MFA 与设备声明信任、跨租户同步。
- 证据层：交互/非交互/服务主体/托管标识登录日志、审计日志、风险检测与 Sigma 规则。
- 相邻材料：[目录信任与身份同步](../企业身份与信任关系/目录信任与身份同步/README.md)、[口令攻击与凭据复用](../口令攻击与凭据复用/README.md)、[凭据重用](../凭据重用/README.md)、[云账户与服务账号滥用-T1078.004.md](../云账户与服务账号滥用-T1078.004.md)。

## 机制与材料拆解

### 1. ROPC：把密码直接换成 token 的接口

entra-docs 的 [v2-oauth-ropc.md](上游原文/entra-docs/docs/identity-platform/v2-oauth-ropc.md) 开头明确警告：“Microsoft recommends you do *not* use the ROPC flow; it's incompatible with multifactor authentication (MFA)”（第 16 行）。其“不适用条件”列出：

- 仅支持 Entra 租户端点（租户专用端点或 `organizations`），不支持个人账户；邀请到租户的个人账户也不能用（第 20–21 行）。
- 没有密码的账户不能使用 ROPC，SMS 登录、FIDO、Authenticator 均不适用（第 22 行）。
- 联合身份（例如 AD FS）不支持，`AllowCloudPasswordValidation=TRUE` 的混合联合场景为例外；直通认证（PTA）支持（第 24–25 行）。
- 带前导/尾随空白密码不支持（第 26 行）。
- MFA 普及后部分 Microsoft API 只接受通过 MFA 颁发的 token，ROPC 客户端会被拒绝或资源端拒绝请求（第 30 行）。

ROADtools 的 [auth.py](上游原文/ROADtools/roadlib/roadtools/roadlib/auth.py) 给出实现：`authenticate_username_password`（第 380 行）分派到 `authenticate_username_password_native`（第 451 行）与 `authenticate_username_password_native_v2`（第 480 行）；前者向 `{authority}/oauth2/token` 提交 `"grant_type": "password"`、`resource`、`username`、`password`，后者改用 `scope` 与 `oauth2/v2.0/token`（第 460、489 行附近）。联邦路径 `get_saml_token_with_username_password`（第 399 行）先走 WS-Trust 再以 SAML grant 换 token。客户端入口在 [roadtx/main.py](上游原文/ROADtools/roadtx/roadtools/roadtx/main.py)，其中 `gettokens/auth`、`gettoken`、`refreshtokento`、`device` 等子命令均围绕“获得并续期 token”组织，是理解认证链的入口。

从评估角度，ROPC 关注点不是“协议能登录”，而是：它绕开交互式条件访问的某些环节、在日志中留下特定 `properties.message` 值、且只对具备密码的未强制 MFA 账户有效。一旦账户启用 MFA 或改用无密码认证，ROPC 会失败，这也是区分“旧应用兼容性”与“恶意喷洒尝试”的关键条件。

### 2. PIM：临时权限的激活、审批与直接分配

entra-docs 的 [pim-how-to-activate-role.md](上游原文/entra-docs/docs/id-governance/privileged-identity-management/pim-how-to-activate-role.md) 描述 eligible 角色需激活为临时 active assignment，激活时可要求 MFA、理由、自定义起始时间；若角色需要审批则请求进入 pending（第 78、136 行）。文档给出 Graph API 查询入口：`GET https://graph.microsoft.com/v1.0/roleManagement/directory/roleEligibilityScheduleRequests/filterByCurrentUser(on='principal')`（第 161 行）与 `POST https://graph.microsoft.com/v1.0/roleManagement/directory/roleAssignmentScheduleRequests`（第 221 行）。

[pim-approval-workflow.md](上游原文/entra-docs/docs/id-governance/privileged-identity-management/pim-approval-workflow.md) 补充审批边界：

- 委派审批人有 24 小时审批窗口，不可配置；超时需重新提交（第 14 行）。
- 审批人不能审批自己的请求，服务主体不允许作为审批人；多步审批暂不支持（第 117 行附近）。
- 审批相关 Graph 端点包含 `roleManagement/directory/roleAssignmentApprovals/<request-ID-GUID>` 与 `/steps`（第 122、153 行）。
- 审批结果邮件通知审批人；Global Administrator 与 Privileged Role Administrator 可移除 active assignment 或取消 pending 请求（文档后段管理章节）。
- Extension/renew 的审批暂不支持 Graph API。

ROADtools 的 [pimgather.py](上游原文/ROADtools/roadrecon/roadtools/roadrecon/pimgather.py) 将 PIM 数据纳入采集：`GATHER_RESOURCE = 'https://api.azrbac.mspim.azure.com'`（第 40 行），对 `429` 限流做等待重试（第 62、152 行），并采集 `roleDefinitions`、`roleSettings`、`roleAssignments`、`roleAssignmentRequests`、`alerts`（第 409–444 行）。[entitytypes_pim.py](上游原文/ROADtools/roadlib/roadtools/roadlib/metadef/entitytypes_pim.py) 中 `PIMgovernanceRoleAssignment`（第 129 行）记录 `isPermanent`、起止时间、`assignmentState`、`status`、`condition`；`PIMgovernanceRoleAssignmentRequest`（第 157 行）记录 `type`、`requestedDateTime`、`reason`、`status`、`schedule`、`ticketNumber`；`PIMgovernanceRoleSetting`（第 188 行）记录 `adminEligibleSettings`/`adminMemberSettings` 等规则。这些字段可用于离线核对：永久分配、绕过审批/激活要求、异常时间窗口、`reason` 为空或模板化。

### 3. 跨租户与 B2B 信任

[cross-tenant-access-overview.md](上游原文/entra-docs/docs/external-id/cross-tenant-access-overview.md) 区分两类跨租户能力：

- **B2B collaboration**：默认启用，内部用户可以邀请外部用户，外部租户也可以邀请你的用户；默认不信任外部 MFA、设备声明（compliant device/hybrid joined）。信任设置（trust settings）按组织单独决定是否信任外部声明。
- **B2B direct connect**：默认对所有租户阻断，需双方配置入站/出站策略互相同意；同样受信任设置影响。
- 组织设置可覆盖默认值；跨租户同步（cross-tenant sync）默认关闭；自动兑换（automatic redemption）与可配置兑换影响邀请与登录体验。

评估时应把“能登录”与“信任了什么”分开：允许 B2B 协作只代表目录间可访问，若未信任外部 MFA/设备声明，外部账户的实际强度无法反映到本地访问决策；direct connect 则要求双方策略同时放行，配置漏项或过宽信任是主要风险。

### 4. 日志与检测语义

[concept-sign-ins.md](上游原文/entra-docs/docs/identity/monitoring-health/concept-sign-ins.md) 将登录日志分为 Interactive user、Non-interactive user、Service principal、Managed identity 四类，另有 Audit、Sign-ups、Provisioning；系统生成的条目不可修改或删除，旧版体验只展示交互登录。[concept-noninteractive-sign-ins.md](上游原文/entra-docs/docs/identity/monitoring-health/concept-noninteractive-sign-ins.md) 说明非交互登录包括 refresh token、授权码换 token、SSO、FOCI 等委托登录；字段包括 `Resource ID`、`Number of grouped sign-ins`，相同应用/用户/IP/状态/Resource ID 的登录会被聚合；**机密客户端发起的非交互登录，其 IP 显示为最初签发 token 的 IP，而非实际兑换发生地**（重要误报/漏报边界）；2025-04-11 起 FIDO2 refresh token 也会进入非交互日志。

Sigma 规则提供可落地的起始条件：

- [azure_app_ropc_authentication.yml](上游原文/sigma/rules/cloud/azure/signin_logs/azure_app_ropc_authentication.yml)：`properties.message: ROPC`（第 22 行）；规则说明指出自动化测试与旧式应用可能触发。
- [azure_legacy_authentication_protocols.yml](上游原文/sigma/rules/cloud/azure/signin_logs/azure_legacy_authentication_protocols.yml)：筛选旧客户端 `ClientApp`（IMAP/POP3/MAPI/SMTP/Exchange ActiveSync/EWS 等）配合 `Username`（第 23 行附近）。
- [azure_pim_activation_approve_deny.yml](上游原文/sigma/rules/cloud/azure/audit_logs/azure_pim_activation_approve_deny.yml)：审计日志 `properties.message: Request Approved/Denied`。
- [azure_pim_role_assigned_outside_of_pim.yml](上游原文/sigma/rules/cloud/azure/privileged_identity_management/azure_pim_role_assigned_outside_of_pim.yml)：风险事件 `riskEventType: 'rolesAssignedOutsidePrivilegedIdentityManagementAlertConfiguration'`。

## 检测观测与核对清单

| 观测面 | 信号与字段 | 误报边界 | 备注 |
| --- | --- | --- | --- |
| ROPC 登录 | 交互登录日志 `properties.message` 含 `ROPC`；`UserPrincipalName`、`AppDisplayName`、`IPAddress`、`Status.errorCode`、`ClientAppUsed` | 自动化测试、旧应用、遗留脚本；单次成功且无后续异常可能只是兼容 | 检查同一 App 多账户高频失败后成功 |
| 旧式认证 | 非交互登录 `ClientApp` 为 IMAP/POP3/SMTP/MAPI/EWS/Exchange ActiveSync；`UserPrincipalName` | 仍在用的邮件/同步客户端；应由资产清单确认 | 与 MFA/条件访问策略对比 |
| 非交互聚合 | `Resource ID`、`Number of grouped sign-ins`、聚合后的 IP 为签发 token 来源 | 多用户/IP 聚合导致计数与来源不精确 | 需要小时级原始导出或 SIEM 关联 |
| 口令喷洒 | Identity Protection 风险检测 `riskEventType: passwordSpray`；大量账户短时间失败登录后出现 `50053`（账户锁定） | 共享出口 NAT、应用重试、密码过期批量上门 | 结合 `IPAddress` 与 `AppId` 聚合 |
| PIM 激活/审批 | 审计日志 `properties.message` 为 `Request Approved`/`Request Denied`；Graph `roleAssignmentScheduleRequests` 中 `reason`、`schedule`、`status` | 正常运维窗口；但越权激活常表现为非工作时段、短时长重复激活、审批人快速批准 | 核对审批人与申请人关系 |
| PIM 非受控分配 | `rolesAssignedOutsidePrivilegedIdentityManagementAlertConfiguration` 风险事件；角色设置是否允许 permanent active | 带有紧急变更单的直接分配可能是合法例外 | 对照 `PIMgovernanceRoleSetting` 管理员设置 |
| 跨租户访问 | 入站/出站策略变更审计；外部租户 ID 的登录；`AuthenticationRequirement`、`ConditionalAccessStatus` | 合法伙伴租户合作；需维护允许的租户清单 | 信任外部 MFA/设备声明的配置需重点复核 |
| 条件访问 | 登录日志 `ConditionalAccessStatus`（成功/未应用/失败）；策略命中与 grant controls | 策略过渡期、排除组导致的“未应用” | 与变更审计联动 |

核对清单：

1. 确认租户是否仍启用 ROPC 依赖应用，是否所有特权账户均强制 MFA 且禁用密码回退。
2. 导出近 30 天 `ROPC` 登录与 `50053` 锁定事件，按源 IP 与应用聚合，确认是否存在跨账户喷洒节奏。
3. 核对 PIM 角色设置：是否允许永久 active、是否要求审批、审批人是否包含服务主体、审批时间窗口是否被弱审批人放大。
4. 核对跨租户入站/出站策略与信任设置，保留实际业务租户白名单；检查默认目录设置是否被放宽。
5. 检查非交互登录的 IP 语义，避免把“token 签发地 IP”误判为“兑换地 IP”，必要时以原始 token 事件或资源侧日志补证。

ATT&CK 参考：云账户滥用可能对应 T1078.004，口令喷洒对应 T1110.003，多因素认证请求/疲劳相关另见 T1621；具体映射在写正式代码卡时核对 ATT&CK 版本后再固化。

## 来源与许可

| 来源 | 固定版本 | 取得日期 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| dirkjanm/ROADtools（[上游原文/ROADtools/](上游原文/ROADtools/README.md)） | `4932c3fa3e52a15f8c81d7dfeef9e04b6690452c`（2026-12-18） | 2026-12-24 | MIT | 仅静态阅读认证与 PIM 采集逻辑；未运行其客户端 |
| MicrosoftDocs/entra-docs（[上游原文/entra-docs/](上游原文/entra-docs/docs/identity-platform/v2-oauth-ropc.md)） | `5b3ca46fb2802487785c9b34b25b6c37a13bcaba`（2026-12-23） | 2026-12-24 | MIT | 官方文档的约束与默认值以该提交为准；产品行为可能随后更新 |
| SigmaHQ/sigma（[上游原文/sigma/](上游原文/sigma/rules/cloud/azure/signin_logs/azure_app_ropc_authentication.yml)） | `7e5653f48a85fd2e12f79f2ead7451776e49dce0`（2026-12-22） | 2026-12-24 | DRL-1.1 | 规则独立归档、不并入自写 MIT 内容；用于检测设计参考 |

补充说明：Sigma 规则为 DRL-1.1，**独立归档，不并入自写 MIT 内容**；原始许可与文件说明见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本页原创文字采用 MIT。证据状态：**静态摘录**（来源为公开文档与源码的逐条摘录，未做租户实测）。示例中的租户、用户与地址均使用 `<TENANT_ID>`、`<USER>`、`<IP>` 等占位符。
