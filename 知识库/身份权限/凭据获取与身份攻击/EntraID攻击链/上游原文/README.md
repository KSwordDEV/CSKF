# 上游原文归档说明（EntraID攻击链）

本目录保存 Entra ID 攻击链专题引用的三个上游仓库文件副本，只用于离线核对与引用。取得日期 **2026-12-24**；未改写上游内容；归档文件均小于 5 MB，未保存 `.git`、构建产物、图片或凭据。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| `ROADtools/` | dirkjanm/ROADtools；https://github.com/dirkjanm/ROADtools | `4932c3fa3e52a15f8c81d7dfeef9e04b6690452c`（2026-12-18） | MIT（[LICENSE](ROADtools/LICENSE)） | `README.md`、`roadlib/roadtools/roadlib/auth.py`、`roadtx/roadtools/roadtx/main.py`、`roadrecon/roadtools/roadrecon/pimgather.py`、`roadlib/roadtools/roadlib/metadef/entitytypes_pim.py`、`LICENSE` |
| `entra-docs/` | MicrosoftDocs/entra-docs；https://github.com/MicrosoftDocs/entra-docs | `5b3ca46fb2802487785c9b34b25b6c37a13bcaba`（2026-12-23） | MIT（[LICENSE](entra-docs/LICENSE)） | `docs/identity-platform/v2-oauth-ropc.md`、`docs/id-governance/privileged-identity-management/pim-how-to-activate-role.md`、`pim-approval-workflow.md`、`docs/external-id/cross-tenant-access-overview.md`、`docs/identity/monitoring-health/concept-sign-ins.md`、`concept-noninteractive-sign-ins.md`、`LICENSE` |
| `sigma/` | SigmaHQ/sigma；https://github.com/SigmaHQ/sigma | `7e5653f48a85fd2e12f79f2ead7451776e49dce0`（2026-12-22） | DRL-1.1（[LICENSE](sigma/LICENSE)） | `rules/cloud/azure/signin_logs/azure_app_ropc_authentication.yml`、`azure_legacy_authentication_protocols.yml`、`rules/cloud/azure/audit_logs/azure_pim_activation_approve_deny.yml`、`rules/cloud/azure/privileged_identity_management/azure_pim_role_assigned_outside_of_pim.yml`、`LICENSE` |

Sigma 规则为 DRL-1.1 非 MIT 上游，**独立归档，不并入自写 MIT 内容**；保留原始 LICENSE 与规则作者信息。ROADtools 与 entra-docs 为 MIT。

## 内容说明

- `ROADtools/roadlib/.../auth.py`：`authenticate_username_password`、`authenticate_username_password_native(_v2)` 的 `grant_type=password`（ROPC）实现，以及联邦 `username/password` 路径与 MFA 限制注释。
- `ROADtools/roadtx/.../main.py`：`gettokens/auth` 与 `device` 等子命令入口；`ROADtools/roadrecon/.../pimgather.py`：PIM 数据采集 API 与速率/429 处理；`entitytypes_pim.py`：`PIMgovernanceRoleAssignment`、`PIMgovernanceRoleAssignmentRequest`、`PIMgovernanceRoleSetting` 等字段模型。
- `entra-docs/.../v2-oauth-ropc.md`：ROPC 协议参数、租户限制、MFA 与联合场景限制；PIM 两篇文档说明 eligible/active 激活、审批窗口与审批人；跨租户文档说明 B2B 协作、B2B direct connect 与入站/出站信任的默认值；sign-in 文档区分交互、非交互与服务主体登录，并说明非交互日志聚合与 IP 字段边界。
- `sigma/` 四个规则分别检测 `properties.message: ROPC`、旧式认证客户端、PIM 审批/拒绝事件、PIM 外部角色分配风险事件。
- entra-docs 文件内的相对链接指向未归档页面，离线阅读时只作引用线索。

## 校验

在 `上游原文` 目录执行 `sha256sum -c SHA256SUMS.txt`，预期每行 `OK`。清单共 18 个文件（含 3 份许可证与 2 份上游 README）。

## 引用与边界

- 仅做公开文档与源码静态阅读；未连接任何真实 Entra 租户、未运行密码喷洒、未激活 PIM 角色、未配置跨租户信任。
- 文档中的 URL、租户路径与 API 示例保留上游写法；本库正文中的示例统一使用 `<TENANT_ID>`、`<USER>`、`<TENANT_DOMAIN>` 等占位符。
