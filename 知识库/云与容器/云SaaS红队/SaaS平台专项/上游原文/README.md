# 上游原文：SaaS 平台官方文档（Okta / Atlassian / Snowflake）

本目录保存 SaaS 平台管理员角色、身份联合与供应、API 令牌、审计日志与访问控制相关的官方文档页面副本，仅用于固定日期离线核对条款，不对页面内容做修改。各 HTML 页面由 `Invoke-WebRequest` 原样抓取（保存响应正文字符串为 UTF-8），抓取日期均为 **2026-12-24**；这些是官方托管文档，不是 Git 仓库，因此没有 commit/tag，按抓取日期固定。

## 来源与固定信息

| 平台 | 页面（本目录文件） | 原始 URL | 许可/权利说明 |
| --- | --- | --- | --- |
| Okta | `okta-administrator-roles.html` | <https://help.okta.com/en-us/content/topics/security/administrators-admin-comparison.htm> | 官方文档（版权归 Okta；页面未声明开放许可） |
| Okta | `okta-api-access-management.html` | <https://developer.okta.com/docs/concepts/api-access-management/> | 官方文档（版权归 Okta；页面未声明开放许可） |
| Okta | `okta-scim.html` | <https://developer.okta.com/docs/concepts/scim/> | 官方文档（版权归 Okta；页面未声明开放许可） |
| Okta | `okta-system-log-api.html` | <https://developer.okta.com/docs/reference/api/system-log/> | 官方文档（Redoc 页面壳，正文由脚本加载） |
| Okta | `okta-system-log-api-data.json` | <https://developer.okta.com/docs/api/page-data/shared/api-docs-openapi/okta-management/management/tags/systemlog.yaml.json> | 官方文档页面的页面数据（System Log API 字段说明来源） |
| Atlassian | `atlassian-api-tokens.html` | <https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/> | 官方文档（版权归 Atlassian；页面页脚见 CC BY 2.5 Australia 链接） |
| Atlassian | `atlassian-scim-users.html` | <https://developer.atlassian.com/cloud/admin/user-provisioning/rest/api-group-users/> | 官方文档（版权归 Atlassian；页面未声明开放许可） |
| Atlassian | `atlassian-org-users.html` | <https://developer.atlassian.com/cloud/admin/organization/rest/api-group-users/> | 官方文档（版权归 Atlassian；页面未声明开放许可） |
| Atlassian | `atlassian-organization-events.html` | <https://developer.atlassian.com/cloud/admin/organization/rest/api-group-events/> | 官方文档（版权归 Atlassian；页面未声明开放许可） |
| Snowflake | `snowflake-access-control-overview.html` | <https://docs.snowflake.com/en/user-guide/security-access-control-overview> | 官方文档（版权归 Snowflake；页面未声明开放许可） |
| Snowflake | `snowflake-access-control-configure.html` | <https://docs.snowflake.com/en/user-guide/security-access-control-configure> | 官方文档（版权归 Snowflake；页面未声明开放许可） |
| Snowflake | `snowflake-access-control-considerations.html` | <https://docs.snowflake.com/en/user-guide/security-access-control-considerations> | 官方文档（版权归 Snowflake；页面未声明开放许可） |

上述页面均为厂商官方文档，版权归各自发布者，**独立归档，不并入自写 MIT 内容**；本目录只作离线复核与引用，不再分发。页面内示例中的域名、账号与令牌字段仅为文档示意，使用时用占位符替换。

未取得并排除的材料：

- Salesforce 官方帮助页（如 `help.salesforce.com/s/articleView?id=sf.security_overview.htm&type=5`）由 JavaScript 渲染，抓取结果只有通用页面壳，无可核对正文；Salesforce Security Guide PDF（`resources.docs.salesforce.com/252/.../salesforce_security_impl_guide.pdf`）为约 4.85 MB 的二进制 PDF，按「排除二进制、单文件不超过 5 MB」未入库。Salesforce 平台条款在正文中标注「写卡时核对」，不伪造页面内容。
- Okta Management OpenAPI 规范仓库（`okta/okta-management-openapi-spec`）仅用于查证 System Log 字段，仓库根目录未见 `LICENSE`，不复制其源码/规范文件；正文只引用已抓取的官方文档与页面数据。

## 选取范围与用途

| 文件 | 用于核对的条款 |
| --- | --- |
| `okta-administrator-roles.html` | 管理员角色表：Super Admin、Org Admin、Group Admin、App Admin、Read-only Admin、Help Desk Admin、API Access Management Admin 等；"Super admins can perform all admin tasks for an org" 与 API tokens 权限行 |
| `okta-api-access-management.html` | OAuth 2.0/OpenID Connect、自定义授权服务器、scopes/claims、访问策略与规则 |
| `okta-scim.html` | SCIM 用户/组 schema 与 CRUD、Provisioning 用例（自动创建下游账号、Group Push、User import） |
| `okta-system-log-api.html`、`okta-system-log-api-data.json` | System Log API `/api/v1/logs` 的 `eventType`、`published`、`outcome`、`target` 字段与 `okta.logs.read` scope |
| `atlassian-api-tokens.html` | Atlassian 账号 API 令牌创建、作用域（scopes）、有效期、撤销与不可恢复说明 |
| `atlassian-scim-users.html` | User provisioning REST API 的 SCIM 字段映射与 `GET/POST/PUT/PATCH/DELETE` 操作 |
| `atlassian-org-users.html` | Organizations API 的用户、角色授予、撤销访问、暂停与删除等管理操作 |
| `atlassian-organization-events.html` | Organizations REST API 的审计事件查询与轮询端点（`/v1/orgs/{orgId}/events`、`events-stream`、事件动作列表） |
| `snowflake-access-control-overview.html` | DAC/RBAC/UBAC 组合、系统角色 `ACCOUNTADMIN`/`SECURITYADMIN`/`USERADMIN`/`SYSADMIN` 与角色层次 |
| `snowflake-access-control-configure.html` | `CREATE ROLE`、`GRANT ROLE`、future grants、MFA 建议 |
| `snowflake-access-control-considerations.html` | 自定义角色隔离、对象权限最小集合（`USAGE`/`SELECT`）与权限管理要点 |

## 校验

`SHA256SUMS.txt` 为本目录全部 12 个上游文件（不含本 README 与 `SHA256SUMS.txt`）的 SHA-256，路径相对本目录。复验方式（在 `上游原文/` 目录下）：

```text
# Git Bash / Linux
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

生成时间为 2026-12-24；本目录只做静态文档核对，未登录任何 SaaS 租户，未调用真实 API。
