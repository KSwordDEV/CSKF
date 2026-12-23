# 邮箱规则与 OAuth 授权持久化核对（R-IA-15）

- 服务：Microsoft Graph 邮件文件夹/收件规则、OAuth 委托授权 grant、目录审计与登录日志 ｜ 端口：HTTPS 443（测试 Graph 基址占位符） ｜ 动作：只读列出隐藏文件夹与现有收件规则、在本地 mock 中创建/停用/删除测试规则、查询委托授权 grant 与审计/登录日志、核对 Exchange Online PowerShell 分支 ｜ 工具：`curl`、`jq`、Microsoft Graph REST、Exchange Online PowerShell（文档核对） ｜ 适用系统与版本：WSL2 Kali GNU/Linux Rolling（curl、jq）、Python 3/Flask 3.1 本地 mock；Microsoft Graph v1.0 与 Exchange Online PowerShell 模块版本需以测试租户为准 ｜ 前提：仅在本地 mock 或书面授权的测试邮箱/租户执行；Graph 查询需 MailboxSettings.Read、Mail.Read、MailboxSettings.ReadWrite（仅本地 mock 规则写操作）、DelegatedPermissionGrant.Read.All、AuditLog.Read.All 等权限；不修改真实用户邮箱规则、不转发或删除真实邮件、不持久化真实 token ｜ 占位符：`<GRAPH_BASE>`、`<ACCESS_TOKEN>`、`<USER_ID>`、`<RULE_PAYLOAD>`、`<RULE_ID>`、`<USER>` ｜ 证据状态：靶场实测

## 邮箱文件夹与收件规则

`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders" | jq -c '.value[] | {displayName, isHidden:(.isHidden // false), totalItemCount:(.totalItemCount // null)}'`
条件：需要只读查看测试邮箱的可见邮件文件夹与消息计数时使用；`<GRAPH_BASE>` 为测试 Graph 基址，`<ACCESS_TOKEN>` 为测试租户只读 token，`<USER_ID>` 为测试邮箱标识。
作用：本机 mock 返回默认 Inbox 与 Sent Items；真实邮箱可能包含自定义文件夹、隐藏文件夹和子文件夹，需结合 `includeHiddenFolders` 与规则目标核对。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders?includeHiddenFolders=true" | jq -c '.value[] | {displayName, isHidden:(.isHidden // false), totalItemCount:(.totalItemCount // null)}'`
条件：需要在测试邮箱中显示标记为隐藏的文件夹（例如归档、转发目标或规则落入目录）时使用；只读查询，不读取邮件正文。
作用：本机 mock 在默认列表外返回 `isHidden: true` 的文件夹；隐藏文件夹可能由客户端或规则创建或保留，发现后应核对创建时间、所有者与规则目标。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders/inbox/messageRules" | jq -c '.value[] | {id, displayName, isEnabled, conditions, actions}'`
条件：需要只读查看测试邮箱 Inbox 现有收件规则、过滤条件与动作时使用；只做本地 mock 或授权测试租户核对。
作用：本机 mock 返回已有规则，包含 `forwardTo` 目标、`markAsRead`、`stopProcessingRules` 与 `delete` 字段；真实规则还可能包含发件人/主题/域名条件、重定向、移动到文件夹或删除动作，应核对全部条件与目标。
`curl -s -X POST -H "Authorization: Bearer <ACCESS_TOKEN>" -H "Content-Type: application/json" --data '<RULE_PAYLOAD>' "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders/inbox/messageRules" | jq -c '{id, displayName, isEnabled}'`
条件：仅在本地 mock 中验证规则创建与回滚流程时使用；`<RULE_PAYLOAD>` 为测试规则 JSON 字面量，需包含 `displayName`、`conditions`、`actions`，不得在真实邮箱执行。
作用：本机 mock 返回 `201` 与新建测试规则标识；命令中的 JSON 仅作为本地测试负载，真实环境中新增转发/删除/隐藏规则会影响邮箱持久化，必须限定授权与清理。
`curl -s -X PATCH -H "Authorization: Bearer <ACCESS_TOKEN>" -H "Content-Type: application/json" --data '{"isEnabled":false}' "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders/inbox/messageRules/<RULE_ID>" | jq -c '{id, isEnabled}'`
条件：需要验证本地 mock 中测试规则可被停用并记录状态时使用；`<RULE_ID>` 为本地测试规则标识，不对真实规则执行。
作用：本机 mock 返回 `200` 与 `isEnabled: false`；停用规则不等于删除，真实环境中禁用/删除行为还会写入审计日志并可能影响邮件投递。
`curl -s -o /dev/null -w '%{http_code}\n' -X DELETE -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/users/<USER_ID>/mailFolders/inbox/messageRules/<RULE_ID>"`
条件：需要验证本地 mock 中测试规则可被删除并确认 HTTP 状态时使用；只删除本地 mock 创建的测试规则。
作用：本机 mock 返回 `204`；删除后应再次列出规则确认不存在，并把创建、停用、删除测试规则的事件时间与目录审计对应。

## OAuth 授权与日志核对

`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/oauth2PermissionGrants" | jq -c '.value[] | {clientId, consentType, principalId, resourceId, scope}'`
条件：需要核对测试租户中委托权限 grant 的同意类型、主体、资源和 scope 时使用；只读查询。
作用：本机 mock 返回 `AllPrincipals`、`User.Read Mail.ReadWrite offline_access` 等字段；真实环境应把客户端/资源标识映射到服务主体，关注 `offline_access`、邮件读写与跨应用授权范围。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/auditLogs/directoryAudits" | jq -c '.value[] | {activityDisplayName, result, loggedByService, targets: [(.targetResources // [])[].displayName]}'`
条件：需要按时间线核对同意、应用更新、邮箱规则新增或变更的目录审计事件时使用；只读查询，需审计日志读取权限。
作用：本机 mock 返回 `Consent to application`、`Add mail rule`、`Update application` 等事件和结果；真实租户可能有日志延迟与保留期限制，应结合用户、应用和目标资源关联。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/auditLogs/signIns" | jq -c '.value[] | {createdDateTime, userPrincipalName, appDisplayName, conditionalAccessStatus, authenticationRequirement, isCompliant:(.deviceDetail.isCompliant // null), isManaged:(.deviceDetail.isManaged // null)}'`
条件：需要把测试租户登录记录与 OAuth 应用、条件访问和设备状态关联时使用；只读查询。
作用：本机 mock 返回单因素登录、条件访问 `notApplied` 和设备合规/受管字段；真实环境应核对失败/成功登录、MFA 声明、设备合规、条件访问策略和异常地理位置。

## Exchange Online PowerShell 分支（文档核对）

`powershell.exe -NoProfile -Command "Get-InboxRule -Mailbox '<USER>' | Select-Object Name,ForwardTo,RedirectTo,DeleteMessage,MarkAsRead"`
条件：本机未安装 Exchange Online 模块，此命令为文档核对分支；仅在已连接书面授权测试租户的管理 PowerShell 中运行，`<USER>` 为测试邮箱标识。
作用：用于只读列出测试邮箱收件规则名称、转发/重定向、删除与已读动作；若实际环境使用 Exchange 管理角色或 New-InboxRule/Set-InboxRule，需按对应模块版本与权限核对，不能把本机缺失模块报错当成目标不存在规则。

## 判读与边界

本机只在 Flask Graph mock 中验证了可见/隐藏文件夹、收件规则列表、规则创建/停用/删除、委托授权 grant、目录审计与登录日志字段。未对真实邮箱创建、停用或删除规则，未发送/转发/读取真实邮件，未导出真实 token。邮箱规则与 OAuth 授权持久化需要把规则条件/动作、隐藏文件夹、授权 grant 的 scope、登录日志、应用注册和目录审计放在同一时间线上核对；mock 中规则写入成功不能证明真实租户可写或已生效。相关阅读：[OAuth同意钓鱼.md](OAuth同意钓鱼.md)、[ConsentFix.md](ConsentFix.md)、[设备码与PRT.md](设备码与PRT.md)、[外部服务入口.md](外部服务入口.md)。

## 预期输出与失败分支

- 文件夹列表为空或缺少隐藏文件夹时，先核对 `<USER_ID>`、MailboxSettings/Mail 读取权限、`includeHiddenFolders` 参数与分页；不要据此断言没有隐藏规则。
- 规则列表返回 `403`/`401` 表示权限或 token 问题，`404` 可能表示用户、Inbox 或路径不匹配；规则存在但无目标文件夹时需核对 `stopProcessingRules`、动作组合与客户端版本。
- 本地 mock 创建规则返回 `201`，缺字段时返回 `400`；停用返回 `200`、删除返回 `204`。真实环境只有在对应用例明确授权时才可执行写操作，并应立即核对审计日志与规则回滚。
- `oauth2PermissionGrants` 为空不代表没有应用授权，可能是无 grant、权限不足或筛选范围不对；`scope` 中出现邮件读写、`offline_access` 或离线访问能力时需要结合客户端与同意类型判断。
- `Get-InboxRule` 报模块不存在或连接失败是测试终端环境问题，不说明目标邮箱没有规则；Exchange Online 分支需在授权的管理 PowerShell 中重新验证。

## 对应检测观测

- 目录审计与邮箱审计：`Consent to application`、`Add mail rule`、`Update application`、规则创建/修改/删除、隐藏文件夹变化及操作主体。
- 登录日志：应用显示名、用户主体、条件访问状态、认证方式、设备合规/受管、来源 IP 与时间分布；关注规则创建前后是否出现异常登录或新应用使用。
- Exchange/邮件网关日志：规则创建者、客户端 IP、规则目标文件夹、转发/重定向/删除动作；对自动转发到外部或隐藏文件夹的目标做重点核对。
- 终端与浏览器：Outlook/网页邮箱会话、插件、新设备登录与会话 Cookie 变更；本地 mock 事件不得当作真实租户告警。

## 来源与许可

- 项目自行补写，MIT 许可；在 WSL2 Kali GNU/Linux Rolling 隔离环境使用 Python 3/Flask 3.1 本地 mock、curl、jq 验证文件夹、规则、OAuth grant 与登录/审计字段（2026-12-23）。
- 协议与平台参考：Microsoft Graph v1.0 邮件文件夹、messageRule、oauth2PermissionGrants、directoryAudits、signIns API 文档；Exchange Online PowerShell `Get-InboxRule` 官方文档（本机未安装模块，仅文档核对）。
- 卡片不包含真实租户、真实邮箱、真实用户、真实规则标识、真实 token 或测试夹具字面值；所有写操作仅用于本地 mock，生产环境需单独授权并保留回滚与审计证据。
