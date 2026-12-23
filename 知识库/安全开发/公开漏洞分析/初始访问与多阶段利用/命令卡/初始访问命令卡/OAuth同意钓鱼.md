# OAuth 同意与设备码钓鱼核对（R-IA-04）

- 服务：OAuth 2.0/OIDC 设备码与授权码流程、Microsoft Graph 应用/授权/租户策略查询 ｜ 端口：HTTPS 443（测试端点占位符） ｜ 动作：申请设备码并轮询 token、核对授权码回调、提取应用注册与所需资源权限、查询委托授权 grant 与租户同意策略、读取目录审计事件 ｜ 工具：`curl`、`jq`、Microsoft Graph REST、本地 Flask HTTP mock ｜ 适用系统与版本：WSL2 Kali GNU/Linux Rolling（curl、jq）、Python 3/Flask 3.1 本地 mock；Microsoft Graph v1.0 文档核对 ｜ 前提：仅在本地 mock 或书面授权的测试租户执行；设备码流程需测试公共客户端允许该流程，Graph 查询需 Application.Read.All、DelegatedPermissionGrant.Read.All、Policy.Read.All、AuditLog.Read.All 等只读权限；不注册真实应用、不诱导真实用户、不收集真实 token ｜ 占位符：`<DEVICE_CODE_ENDPOINT>`、`<TOKEN_ENDPOINT>`、`<AUTHORIZE_ENDPOINT>`、`<REDIRECT_URI>`、`<AUTH_CODE>`、`<CLIENT_ID>`、`<SCOPE>`、`<STATE>`、`<DEVICE_CODE>`、`<GRAPH_BASE>`、`<ACCESS_TOKEN>` ｜ 证据状态：靶场实测

## 设备码申请与轮询

`curl -s -X POST "<DEVICE_CODE_ENDPOINT>" --data-urlencode "client_id=<CLIENT_ID>" --data-urlencode "scope=<SCOPE>" | jq -c '{device_code_present:(.device_code != null), user_code, verification_uri, interval, expires_in}'`
条件：在本地 mock 或授权测试租户中需要发起设备码流程时使用；`<DEVICE_CODE_ENDPOINT>` 为测试租户设备码端点，`<CLIENT_ID>` 为测试公共客户端标识，`<SCOPE>` 为最小测试范围。
作用：返回待轮询的 device_code、用户输入码、验证地址、轮询间隔与有效期；只记录字段名和占位值，不把真实 device_code、用户码或验证链接写入卡片、截图或仓库。
`curl -s -X POST "<TOKEN_ENDPOINT>" --data-urlencode "grant_type=urn:ietf:params:oauth:grant-type:device_code" --data-urlencode "device_code=<DEVICE_CODE>" --data-urlencode "client_id=<CLIENT_ID>" | jq -c '{token_type, scope, expires_in, has_access:(.access_token != null), error}'`
条件：按设备码响应的 `interval` 轮询测试令牌端点时使用；批准前与批准后的响应不同，不要高频请求或对真实租户重复尝试。
作用：本机 mock 首次返回 `400` 与 `error":"authorization_pending"`，批准后第二次返回 `200` 与 token 字段；真实环境还要观察 `slow_down`、`expired_token`、`access_denied` 等错误并在内存中使用 token。
`curl -s -o /dev/null -w '%{http_code}\n' -X POST "<TOKEN_ENDPOINT>" --data-urlencode "grant_type=urn:ietf:params:oauth:grant-type:device_code" --data-urlencode "device_code=<DEVICE_CODE>" --data-urlencode "client_id=<CLIENT_ID>"`
条件：设备码已成功换票后，需要在本地 mock 核对单次使用与错误分支时使用；不要对真实租户反复重放。
作用：本机 mock 在设备码已兑换后返回 `400`；授权码或设备码的寿命、重放处理和错误码应以本地测试和真实审计日志为准。

## 授权码回调核对

`curl -s -D - -o /dev/null "<AUTHORIZE_ENDPOINT>?client_id=<CLIENT_ID>&response_type=code&redirect_uri=<REDIRECT_URI>&state=<STATE>&scope=<SCOPE>" | grep -i '^Location:' | tr -d '\r'`
条件：需要在本地 mock 或授权测试租户中确认授权码是否经回调地址返回时使用；`<AUTHORIZE_ENDPOINT>` 为测试授权端点，`<REDIRECT_URI>` 必须与测试客户端登记值一致。
作用：本机 mock 返回 `302`，`Location` 指向回调并携带 `code` 与 `state`；真实环境只记录回调路径、state 校验结果和错误分支，不保存真实授权码。
`curl -s -X POST "<TOKEN_ENDPOINT>" --data-urlencode "grant_type=authorization_code" --data-urlencode "code=<AUTH_CODE>" --data-urlencode "redirect_uri=<REDIRECT_URI>" --data-urlencode "client_id=<CLIENT_ID>" | jq -c '{token_type, scope, has_access:(.access_token != null), error}'`
条件：需要验证本地授权码换票及单次兑换分支时使用；`<AUTH_CODE>` 为本地测试产生的短期测试值。
作用：本机 mock 首次返回 `Bearer` 与 scope，重复使用同一授权码返回 `400 invalid_grant`；redirect URI 不完全匹配同样返回错误，真实租户还需核对 PKCE、nonce 与令牌签名。

## 应用、授权与租户策略查询

`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/applications" | jq -c '.value[] | {appId, displayName, signInAudience, redirectUris: (.web.redirectUris // []), resourceAccess: [(.requiredResourceAccess // [])[] | (.resourceAccess // [])[] | {id, type}]}'`
条件：需要核对测试租户应用注册、回调地址和所需资源权限时使用；`<GRAPH_BASE>` 为图谱测试基址，`<ACCESS_TOKEN>` 为测试租户只读 Graph token。
作用：本机 mock 返回应用标识、受众、回调 URI 与资源权限类型；真实租户应关注 `Mail.ReadWrite`、`offline_access`、`User.Read` 等高权限 scope 与管理员同意状态，不把本地 mock 结果当成真实租户配置。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/oauth2PermissionGrants" | jq -c '.value[] | {clientId, consentType, principalId, resourceId, scope}'`
条件：需要查看测试租户已授予的委托权限 grant 时使用；只读查询，不新增或删除真实授权。
作用：本机 mock 返回 `consentType`、`scope` 与资源标识；真实环境应把 `clientId`/`resourceId` 映射到服务主体，并区分 `AllPrincipals` 管理员同意与 `Principal` 用户同意。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/policies/authorizationPolicy" | jq -c '{allowUserConsentForRiskyApps, defaultUserRolePermissions, permissionGrantPolicyIdsAssignedToDefaultUserRole}'`
条件：需要核对测试租户的用户同意、应用创建和权限授予策略字段时使用；需要对应策略只读权限。
作用：本机 mock 返回 `defaultUserRolePermissions` 与权限授予策略标识；真实租户字段受 Graph 版本与许可影响，不能凭单一字段判断用户是否可同意高风险应用。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/servicePrincipals" | jq -c '.value[] | {id, appId, displayName}'`
条件：需要把 grant 中的资源服务主体标识映射到应用名称时使用；只读查询。
作用：本机 mock 返回服务主体 `id`、`appId` 与显示名；真实环境应结合应用注册与授权 grant 交叉核对，避免只凭显示名判断权限归属。

## 审计与边界

`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/auditLogs/directoryAudits" | jq -c '.value[] | {activityDisplayName, result, loggedByService, targets: [(.targetResources // [])[].displayName]}'`
条件：需要在测试租户中按时间线核对应用同意、应用更新或邮箱规则变更事件时使用；只读查询，需审计日志读取权限。
作用：本机 mock 输出 `Consent to application`、`Update application` 与 `Add mail rule` 等活动和结果；真实环境的审计事件存在延迟、保留期与许可差异，应按时间窗口和主体关联。

本机只在本地 Flask mock 中验证了设备码申请、首次轮询 `400 authorization_pending`、批准后 `200`、重复换票 `400`、授权码单次兑换与重放、应用注册字段、委托授权 grant、租户授权策略、服务主体映射和目录审计字段。没有注册真实应用、连接真实身份提供商或收集真实 token。设备码诱导与同意钓鱼的判断必须结合租户的应用注册、管理员同意、用户同意策略、条件访问、登录日志和审计日志；本地 mock 不能替代真实租户结论。相关阅读：[ConsentFix.md](ConsentFix.md)、[设备码与PRT.md](设备码与PRT.md)、[邮箱规则与OAuth持久化.md](邮箱规则与OAuth持久化.md)。

## 预期输出与失败分支

- 设备码申请成功时应看到 `device_code`、`user_code`、`verification_uri`、`interval`、`expires_in`；缺少字段或返回 `invalid_client`/`unauthorized_client` 时先核对端点、客户端类型与租户。
- 轮询返回 `400 authorization_pending` 属于等待用户批准的正常分支；`slow_down` 应增加间隔，`expired_token` 需重新发起，`access_denied` 表示授权被拒绝，`invalid_grant` 表示设备码已兑换、过期或不匹配。
- 授权码回调缺少 `code`/`state`、state 不一致、redirect URI 尾斜杠或编码差异会导致 `invalid_request`/`invalid_grant`；本地 mock 通过不代表真实租户的 redirect URI 校验或 PKCE 配置。
- Graph 返回 `401`/`403` 表示 token、租户或只读权限不足；`429` 需退避；`value` 为空可能是无应用、无 grant、过滤器不匹配或权限不足，应核对请求 URL、scope 与审计时间线。
- 本地 mock 不校验 JWT 签名、不模拟真实管理员同意页与条件访问；不得把 mock 中的 `allow` 或 token 字段作为真实租户授权依据。

## 对应检测观测

- 身份提供商登录日志：设备码登录、授权码兑换、登录失败、MFA/条件访问结果、应用标识、用户代理与来源 IP 分布；重点核对异常设备码发起、短时间多次轮询与不常见客户端。
- 目录审计日志：应用注册/更新、服务主体新增、管理员同意与委托权限 grant 变更、邮箱规则变更；本地 mock 中的 `Consent to application` 与 `Update application` 可作为字段对照。
- 邮件网关与代理日志：引导用户进入设备码验证页或伪造同意页的邮件、短链接、二维码；对异常域名、下载与登录跳转建立时间线。
- 不得把本地 mock 记录的模拟事件当作真实租户告警；生产环境应按日志保留期和关联字段做取证，并保护测试中产生的 token 与用户码。

## 来源与许可

- 项目自行补写，MIT 许可；在 WSL2 Kali GNU/Linux Rolling 隔离环境使用 Python 3/Flask 3.1 本地 mock、curl、jq 验证设备码、授权码、Graph 查询字段与错误分支（2026-12-23）。
- 协议与平台参考：OAuth 2.0 设备授权 grant（RFC 8628）、OAuth 2.0 授权码流程与 OpenID Connect 公开规范；Microsoft Graph 应用、委托权限 grant、授权策略、服务主体与目录审计 API 文档。
- 卡片不包含真实租户、真实客户端、真实回调地址、真实用户码、真实凭据或 token；所有示例均使用占位符，实际测试仅替换为本地 mock 或书面授权测试环境中的值。
