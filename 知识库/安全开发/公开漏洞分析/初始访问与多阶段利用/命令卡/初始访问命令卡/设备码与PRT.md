# 设备码流程与 PRT 条件核对（R-IA-18）

- 服务：OAuth 2.0 设备授权 grant、OIDC `id_token` 声明解码、Microsoft Graph 设备/登录/条件访问/审计查询 ｜ 端口：HTTPS 443（测试端点占位符） ｜ 动作：以测试公共客户端发起设备码、轮询 token、确认单次兑换与重放、解码 id_token 声明、查询设备信任类型、登录记录、条件访问策略与目录审计 ｜ 工具：`curl`、`jq`、`base64`、`cut`、`tr`、Microsoft Graph REST ｜ 适用系统与版本：WSL2 Kali GNU/Linux Rolling（curl、jq、coreutils）、Python 3/Flask 3.1 本地 mock；Microsoft Graph v1.0 与 Windows PRT/Windows Hello 文档核对 ｜ 前提：仅在本地 mock 或书面授权的测试租户执行；不注册真实应用、不诱导真实用户、不获取真实 PRT/refresh token/主刷新令牌；Graph 查询需 Device.Read.All、AuditLog.Read.All、Policy.Read.All、SignInLogs 读取等只读权限；Windows 设备加入/注册与 PRT 获取只在本地文档核对，不本机修改 ｜ 占位符：`<DEVICE_CODE_ENDPOINT>`、`<TOKEN_ENDPOINT>`、`<BROKER_CLIENT_ID>`、`<SCOPE>`、`<DEVICE_CODE>`、`<GRAPH_BASE>`、`<ACCESS_TOKEN>` ｜ 证据状态：靶场实测

## 设备码与 token 响应

`curl -s -X POST "<DEVICE_CODE_ENDPOINT>" --data-urlencode "client_id=<BROKER_CLIENT_ID>" --data-urlencode "scope=<SCOPE>" | jq -c '{device_code_present:(.device_code != null), user_code, verification_uri, interval, expires_in}'`
条件：需要在本地 mock 或授权测试租户中模拟测试公共/代理客户端发起设备码时使用；`<BROKER_CLIENT_ID>` 为测试客户端标识，`<SCOPE>` 为最小测试范围。
作用：本机 mock 返回 `device_code`、`user_code`、`verification_uri`、`interval` 与 `expires_in`；真实 Windows 代理客户端是否允许设备码取决于客户端类型和租户策略，不能仅凭字段存在判定可被滥用。
`TOKEN_RESPONSE=$(curl -s -X POST "<TOKEN_ENDPOINT>" --data-urlencode "grant_type=urn:ietf:params:oauth:grant-type:device_code" --data-urlencode "device_code=<DEVICE_CODE>" --data-urlencode "client_id=<BROKER_CLIENT_ID>"); echo "$TOKEN_RESPONSE" | jq -c '{token_type, scope, expires_in, has_access:(.access_token != null), has_refresh:(.refresh_token != null), has_id:(.id_token != null), error}'`
条件：按设备码响应的 `interval` 轮询本地测试令牌端点时使用；把响应仅保存在当前测试 shell 变量或隔离临时内存，`<DEVICE_CODE>` 为测试设备码。
作用：本机 mock 首次返回 `400 authorization_pending`，批准后返回 `Bearer`、access/refresh/id_token；真实环境应核对 `slow_down`、`expired_token`、`access_denied` 与令牌寿命，禁止对真实租户高频轮询。
`curl -s -o /dev/null -w '%{http_code}\n' -X POST "<TOKEN_ENDPOINT>" --data-urlencode "grant_type=urn:ietf:params:oauth:grant-type:device_code" --data-urlencode "device_code=<DEVICE_CODE>" --data-urlencode "client_id=<BROKER_CLIENT_ID>"`
条件：设备码已成功换取 token 后，需要验证本地 mock 的单次兑换与重放分支时使用；不对真实租户重复兑换。
作用：本机 mock 对同一设备码再次提交返回 `400 invalid_grant`；该行为只能说明测试端点执行了单次兑换，不能替代真实租户的令牌重放保护与审计核对。
`echo "$TOKEN_RESPONSE" | jq -r '.id_token' | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | jq -c '{sub, aud, amr, acr, tid, oid}'`
条件：需要在本地 mock 中查看 `id_token` 载荷的 `sub`、`aud`、`amr`、`acr`、`tid`、`oid` 声明时使用；只用测试 token，解码不验证签名，不记录真实令牌。
作用：本机 mock 的 `id_token` 解码出测试 `sub`、`aud`、`amr:["pwd"]` 等声明；它未经过真实签名验证或非对称 keys 校验，不能据此证明 token 可被目标云/Graph 接受。

## 设备、登录与条件访问查询

`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/devices" | jq -c '.value[] | {displayName, operatingSystem, trustType, isManaged, isCompliant, accountEnabled}'`
条件：需要核对测试租户中设备对象的操作系统、信任类型、受管/合规和启用状态时使用；`<GRAPH_BASE>` 为测试 Graph 基址，`<ACCESS_TOKEN>` 为测试租户只读 token。
作用：本机 mock 返回 Windows 设备、`trustType: AzureAd` 与受管/合规/启用字段；真实环境应进一步核对设备 ID、所有者、Join/Registration 类型、BitLocker/健康证明和是否实际持有 PRT。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/auditLogs/signIns" | jq -c '.value[] | {createdDateTime, userPrincipalName, appDisplayName, conditionalAccessStatus, authenticationRequirement, details: [(.authenticationDetails // [])[] | {authenticationMethod, succeeded}], isCompliant:(.deviceDetail.isCompliant // null), isManaged:(.deviceDetail.isManaged // null)}'`
条件：需要把设备码/PRT 相关的测试登录与认证方式、条件访问结果、设备合规关联时使用；只读查询。
作用：本机 mock 返回单因素密码认证、条件访问 `notApplied` 与设备不合规/不受管字段；真实环境应核对登录结果、MFA 声明、设备合规、条件访问应用策略和异常来源，不能只看单条登录。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/identity/conditionalAccess/policies" | jq -c '.value[] | {displayName, state, conditions, grantControls, sessionControls}'`
条件：需要只读查看测试租户条件访问策略名称、状态、适用条件和授权/会话控制时使用。
作用：本机 mock 返回管理员应用要求合规设备和会话登录频率策略；真实租户的策略可能按用户/应用/设备/位置细分，应结合 include/exclude 与设备平台核对，不能因策略存在就认定已强制生效。
`curl -s -H "Authorization: Bearer <ACCESS_TOKEN>" "<GRAPH_BASE>/v1.0/auditLogs/directoryAudits" | jq -c '.value[] | {activityDisplayName, result, loggedByService, targets: [(.targetResources // [])[].displayName]}'`
条件：需要核对测试租户中设备注册、应用同意、应用更新等目录审计事件时使用；只读查询。
作用：本机 mock 返回同意、应用更新与邮箱规则活动；真实环境应把设备对象、应用注册、grant、登录日志和目录审计按时间线关联，注意审计日志延迟与保留期。

## PRT 与 Windows 代理链路（文档核对）

本机没有加入真实 Entra ID 租户、没有触发 Windows 代理/Web Account Manager 登录、没有导出或重放真实 Primary Refresh Token、没有执行 PRT 窃取或设备冒充；以下内容为文档核对边界：Windows 设备 Join/Registration、PRT 与设备密钥由操作系统代理组件管理，PRT 通常不直接暴露给普通应用；浏览器/Office 等应用通过代理获取 token，条件访问与设备合规会检查设备状态、用户身份与应用要求。评估时应在授权测试租户核对设备对象、`trustType`、`isManaged`/`isCompliant`、登录日志、条件访问和审计日志，不能把本地 mock 的 `id_token` 或设备字段当作真实 PRT 已获取或可重放的证据。

相关阅读：[OAuth同意钓鱼.md](OAuth同意钓鱼.md)、[ConsentFix.md](ConsentFix.md)、[浏览器扩展与会话.md](浏览器扩展与会话.md)、[邮箱规则与OAuth持久化.md](邮箱规则与OAuth持久化.md)。

## 预期输出与失败分支

- 设备码请求返回 `invalid_client`、`unauthorized_client` 或缺少 `device_code` 时，先核对测试客户端类型、租户是否允许设备码、scope 是否已注册；真实代理客户端限制需查租户策略。
- 轮询返回 `authorization_pending` 属正常等待；`slow_down` 需提高轮询间隔，`expired_token` 需重新发起，`access_denied` 表示授权被拒，`invalid_grant` 可能是设备码已兑换、过期或不匹配。
- `id_token` 解码失败可能是 JWT 分段/填充或响应没有 `id_token`；`base64 -d` 忽略填充错误时会在 `jq` 阶段暴露错误。本地 mock 不验证签名，不能把解码成功当作 token 有效。
- Graph 查询返回 `401`/`403` 多为 token/权限不足，`429` 需退避；设备列表或登录日志为空可能受权限、过滤条件、许可和日志延迟影响，不能直接推断设备未注册或无异常登录。
- PRT 相关链路只在文档核对，不在本机执行；本机没有真实设备 Join/PRT/条件访问登录，生产判断需要授权测试租户的设备、登录、条件访问与审计证据。

## 对应检测观测

- 身份提供商登录日志：设备码登录、单因素/多因素认证、失败尝试、条件访问结果、应用显示名、设备合规/受管与来源 IP；关注异常客户端、短时间轮询与设备码诱导。
- 目录审计与设备管理：设备注册/加入/更新、设备所有者变更、应用注册/同意、条件访问策略变更、PRT 相关代理登录行为（由平台日志呈现）。
- 终端与浏览器：Windows 设备 join 状态、WAM/代理错误、浏览器登录会话与设备证书；本地 mock 未产生真实终端遥测，不能当作真实告警。
- 日志关联：把设备码请求、token 兑换、Graph 查询、登录日志和目录审计按时间线对齐，并保护测试 token 与用户码。

## 来源与许可

- 项目自行补写，MIT 许可；在 WSL2 Kali GNU/Linux Rolling 隔离环境使用 Python 3/Flask 3.1 本地 mock、curl、jq、base64/coreutils 验证设备码、单次兑换、id_token 解码与 Graph 设备/登录/条件访问/审计字段（2026-12-23）。
- 协议与平台参考：OAuth 2.0 设备授权 grant（RFC 8628）、OpenID Connect Core `id_token` 声明、Microsoft Graph 设备/登录日志/条件访问/目录审计 API 文档；Windows PRT、Entra ID Join/Registration 与条件访问官方文档（仅文档核对）。
- 卡片不包含真实设备、租户、客户端、用户码、PRT、token 或测试夹具字面值；所有命令仅用于本地 mock 或书面授权测试环境。
